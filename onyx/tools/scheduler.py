"""Persistent task scheduling and 24/7 interval job runner tool."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Dict, List, Optional, Any
from onyx.tools.base import Tool, ToolResult


@dataclass
class ScheduledJob:
    job_id: str
    description: str
    interval_seconds: int
    prompt: str = ""
    notify: bool = False
    last_run: float = 0.0
    run_count: int = 0
    is_active: bool = True
    last_status: str = "pending"
    last_result: str = ""

    def is_due(self, now: Optional[float] = None) -> bool:
        if not self.is_active or self.interval_seconds <= 0:
            return False
        t = now if now is not None else time.time()
        return (t - self.last_run) >= self.interval_seconds


class ScheduledTaskTool(Tool):
    """Manages persistent scheduled recurring tasks and background 24/7 jobs."""

    name = "task_scheduler"
    description = "Schedule, list, pause, resume, run, or cancel persistent 24/7 recurring tasks."
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["schedule", "list", "cancel", "pause", "resume"],
                "description": "Action to perform",
            },
            "job_id": {"type": "string", "description": "Unique job identifier"},
            "description": {"type": "string", "description": "Task description"},
            "prompt": {"type": "string", "description": "Prompt/goal to execute on schedule (defaults to description)"},
            "interval_seconds": {"type": "integer", "description": "Interval between runs in seconds", "default": 3600},
            "notify": {"type": "boolean", "description": "Push output to configured webhooks/channels", "default": False},
        },
        "required": ["action"],
    }

    def __init__(self, jobs_file: Optional[str] = None):
        self.jobs_file = Path(jobs_file) if jobs_file else None
        self.jobs: Dict[str, ScheduledJob] = {}
        if self.jobs_file:
            self._load_jobs()

    def _load_jobs(self) -> None:
        if not self.jobs_file or not self.jobs_file.exists():
            return
        try:
            raw = json.loads(self.jobs_file.read_text(encoding="utf-8"))
            for item in raw:
                job = ScheduledJob(**item)
                self.jobs[job.job_id] = job
        except Exception:
            pass

    def save_jobs(self) -> None:
        if not self.jobs_file:
            return
        self.jobs_file.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(j) for j in self.jobs.values()]
        self.jobs_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list_jobs(self) -> List[Dict[str, Any]]:
        return [asdict(j) for j in self.jobs.values()]

    def get_due_jobs(self, now: Optional[float] = None) -> List[ScheduledJob]:
        t = now if now is not None else time.time()
        return [j for j in self.jobs.values() if j.is_due(t)]

    async def execute(
        self,
        action: str,
        job_id: Optional[str] = None,
        description: Optional[str] = None,
        prompt: Optional[str] = None,
        interval_seconds: int = 3600,
        notify: bool = False,
        **kwargs,
    ) -> ToolResult:
        if action == "schedule":
            if not job_id:
                return ToolResult(success=False, output="", error="job_id is required to schedule a task.")
            if interval_seconds < 5:
                return ToolResult(success=False, output="", error="interval_seconds must be at least 5 seconds.")
            desc = description or prompt or "Scheduled recurring task"
            self.jobs[job_id] = ScheduledJob(
                job_id=job_id,
                description=desc,
                prompt=prompt or desc,
                interval_seconds=interval_seconds,
                notify=notify,
                last_run=time.time(),
            )
            self.save_jobs()
            return ToolResult(
                success=True,
                output=f"Task '{job_id}' scheduled to run every {interval_seconds}s.",
                data={"job_id": job_id, "interval": interval_seconds, "notify": notify},
            )

        elif action == "list":
            if not self.jobs:
                return ToolResult(success=True, output="No scheduled tasks active.", data={"count": 0, "jobs": []})
            lines = [
                f"- [{j.job_id}] {'ACTIVE' if j.is_active else 'PAUSED'} | {j.description} (every {j.interval_seconds}s, ran {j.run_count} times, last={j.last_status})"
                for j in self.jobs.values()
            ]
            return ToolResult(success=True, output="\n".join(lines), data={"count": len(self.jobs), "jobs": self.list_jobs()})

        elif action == "pause":
            if not job_id or job_id not in self.jobs:
                return ToolResult(success=False, output="", error=f"Job not found: {job_id}")
            self.jobs[job_id].is_active = False
            self.save_jobs()
            return ToolResult(success=True, output=f"Task '{job_id}' paused.", data={"job_id": job_id})

        elif action == "resume":
            if not job_id or job_id not in self.jobs:
                return ToolResult(success=False, output="", error=f"Job not found: {job_id}")
            self.jobs[job_id].is_active = True
            self.save_jobs()
            return ToolResult(success=True, output=f"Task '{job_id}' resumed.", data={"job_id": job_id})

        elif action == "cancel":
            if not job_id or job_id not in self.jobs:
                return ToolResult(success=False, output="", error=f"Job not found: {job_id}")
            del self.jobs[job_id]
            self.save_jobs()
            return ToolResult(success=True, output=f"Task '{job_id}' cancelled.", data={"job_id": job_id})

        return ToolResult(success=False, output="", error=f"Unknown action: {action}")
