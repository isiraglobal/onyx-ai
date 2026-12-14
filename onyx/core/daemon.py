"""24/7 autonomous background daemon for scheduled jobs, model health watchdog, and memory hygiene."""

import asyncio
import time
from typing import Any, Dict, Optional

from onyx.channels.gateway import ChannelManager
from onyx.tools.scheduler import ScheduledJob


class OnyxDaemon:
    """Runs ONYX background loops continuously for 24/7 cloud and VPS deployments."""

    def __init__(
        self,
        core: Any,
        channel_manager: Optional[ChannelManager] = None,
        scheduler_poll_seconds: int = 15,
        health_check_seconds: int = 60,
        memory_cleanup_minutes: int = 60,
    ):
        self.core = core
        self.channel_manager = channel_manager
        self.scheduler_poll_seconds = max(1, int(scheduler_poll_seconds))
        self.health_check_seconds = max(5, int(health_check_seconds))
        self.memory_cleanup_seconds = max(60, int(memory_cleanup_minutes) * 60)

        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._running_jobs: set[str] = set()

        self.started_at: Optional[float] = None
        self.jobs_executed: int = 0
        self.health_checks_run: int = 0
        self.cleanups_run: int = 0
        self.last_health_check: Optional[float] = None
        self.last_cleanup: Optional[float] = None
        self.last_error: Optional[str] = None

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.started_at = time.time()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def run_job_now(self, job: ScheduledJob) -> Dict[str, Any]:
        """Execute a single scheduled job immediately and persist its outcome."""
        job_id = job.job_id
        self._running_jobs.add(job_id)
        try:
            prompt = job.prompt or job.description
            result = await self.core.process_message(prompt)
            job.last_run = time.time()
            job.run_count += 1
            job.last_status = "completed"
            job.last_result = result[:500]
            self.jobs_executed += 1

            if job.notify and self.channel_manager:
                await self.channel_manager.notify(f"[Scheduled Job: {job_id}]\n{result}")

            return {"job_id": job_id, "status": "completed", "result": result}
        except Exception as exc:
            job.last_run = time.time()
            job.run_count += 1
            job.last_status = f"failed: {exc}"
            job.last_result = str(exc)[:500]
            self.last_error = f"Job {job_id}: {exc}"
            return {"job_id": job_id, "status": "failed", "error": str(exc)}
        finally:
            self._running_jobs.discard(job_id)
            if hasattr(self.core, "scheduler"):
                self.core.scheduler.save_jobs()

    async def tick(self) -> None:
        """Perform one deterministic daemon maintenance & scheduling pass."""
        now = time.time()

        # 1. Execute due scheduled jobs concurrently
        scheduler = getattr(self.core, "scheduler", None)
        if scheduler:
            for job in scheduler.get_due_jobs(now=now):
                if job.job_id not in self._running_jobs:
                    asyncio.create_task(self.run_job_now(job))

        # 2. Model backend health watchdog & automatic failover
        if self.last_health_check is None or (now - self.last_health_check) >= self.health_check_seconds:
            try:
                adapter = await self.core.model_registry.get_or_fallback()
                if self.core.agent_pool and self.core.agent_pool.model is not adapter:
                    for agent in self.core.agent_pool.agents.values():
                        agent.model = adapter
                    self.core.agent_pool.model = adapter
                self.health_checks_run += 1
                self.last_health_check = now
            except Exception as exc:
                self.last_error = f"Health watchdog: {exc}"

        # 3. Periodic expired memory cleanup
        if self.last_cleanup is None or (now - self.last_cleanup) >= self.memory_cleanup_seconds:
            try:
                await self.core.memory.purge_expired()
                self.cleanups_run += 1
                self.last_cleanup = now
            except Exception as exc:
                self.last_error = f"Memory cleanup: {exc}"

    async def _run_loop(self) -> None:
        while self._running:
            try:
                await self.tick()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.last_error = str(exc)
            await asyncio.sleep(self.scheduler_poll_seconds)

    def status(self) -> Dict[str, Any]:
        uptime = round(time.time() - self.started_at, 2) if self.started_at and self._running else 0.0
        scheduler = getattr(self.core, "scheduler", None)
        return {
            "running": self._running,
            "uptime_seconds": uptime,
            "jobs_count": len(scheduler.jobs) if scheduler else 0,
            "running_jobs": sorted(self._running_jobs),
            "jobs_executed": self.jobs_executed,
            "health_checks_run": self.health_checks_run,
            "cleanups_run": self.cleanups_run,
            "last_health_check": self.last_health_check,
            "last_cleanup": self.last_cleanup,
            "last_error": self.last_error,
        }
