"""Central ONYX intelligence orchestrator linking all subsystems."""

import asyncio
from pathlib import Path
import time
from typing import AsyncIterator, Dict, List, Optional, Any
from onyx.config import OnyxConfig, load_config
from onyx.core.identity import IdentityEngine
from onyx.core.context import ContextManager
from onyx.core.icm import ICMStageRunner, ICMRunResult
from onyx.core.role_context import RoleContextResolver
from onyx.core.router import TaskRouter, RouteDecision
from onyx.core.workflow import WorkflowEngine
from onyx.models.registry import ModelRegistry
from onyx.models.base import ModelAdapter, GenerationChunk
from onyx.memory.manager import MemoryManager
from onyx.memory.categories import MemoryCategory
from onyx.memory.postgres_store import PostgresMemoryStore
from onyx.tools.registry import ToolRegistry
from onyx.tools.terminal import TerminalTool
from onyx.tools.filesystem import FileReadTool, FileWriteTool, FileListTool
from onyx.tools.browser import WebPageReadTool
from onyx.tools.web_search import WebSearchTool
from onyx.tools.http_client import HttpRequestTool, WebDownloadTool
from onyx.tools.code_exec import PythonExecTool
from onyx.tools.git_tools import GitOperationsTool
from onyx.tools.document import DocumentExtractTool
from onyx.tools.scheduler import ScheduledTaskTool
from onyx.tools.github_importer import GitHubToolImporter, load_external_arms
from onyx.tools.qla_tools import (
    QLADealFlowTool,
    QLAFinancialAnalysisTool,
    QLADreamTeamTool,
    QLAFinancingTool,
    QLANegotiationTool,
    QLAExecutionTool,
)
from onyx.execution.sandbox import WorkspaceSandbox
from onyx.execution.permissions import PermissionManager
from onyx.agents.pool import AgentPool
from onyx.agents.base import AgentTask, TaskStatus
from onyx.self_improvement.tracker import OutcomeTracker


class OnyxCore:
    """The central intelligence and orchestration layer of ONYX."""

    def __init__(self, config: Optional[OnyxConfig] = None):
        self.config = config or load_config()
        self.identity = IdentityEngine(
            system_name=self.config.identity.role,
            owner=self.config.identity.owner,
            operating_principles=self.config.identity.operating_principles,
        )
        self.permissions = PermissionManager()
        self.sandbox = WorkspaceSandbox(
            workspace_id="main",
            base_dir=self.config.execution.sandbox_root,
            permissions=self.permissions,
        )

        # Initialize tools
        self.scheduler = ScheduledTaskTool(jobs_file=self.config.daemon.jobs_file)
        self.tools = ToolRegistry(permissions=self.permissions)
        self._register_default_tools()

        # Initialize memory (SQLite or PostgreSQL + pgvector)
        if self.config.memory.backend == "postgres":
            pg_store = PostgresMemoryStore(
                pg_url=self.config.memory.pg_url,
                dimension=self.config.memory.vector_dimension,
            )
            self.memory = MemoryManager(store=pg_store, db_path=self.config.memory.sqlite_path)
        else:
            self.memory = MemoryManager(db_path=self.config.memory.sqlite_path)

        # Initialize models (local + cloud)
        self.model_registry = ModelRegistry(config=self.config.models.__dict__)

        # Will be instantiated after model auto-configure in initialize()
        self.agent_pool: Optional[AgentPool] = None
        self.context = ContextManager(max_context_tokens=self.config.models.context_window)
        self.icm = ICMStageRunner(
            workspace_root=self.sandbox.root,
            max_tokens=self.config.models.context_window,
        )
        self.role_resolver = RoleContextResolver(
            workspaces_root=Path(self.config.execution.sandbox_root),
        )
        self.router = TaskRouter()
        self.tracker = OutcomeTracker(log_path="data/learning/experiments/task_outcomes.jsonl")
        self.pending_approvals: Dict[str, Dict[str, Any]] = {}
        self.is_initialized = False

    def _register_default_tools(self) -> None:
        allow_net = self.config.execution.allow_network
        self.tools.register(TerminalTool(sandbox=self.sandbox))
        self.tools.register(FileReadTool(sandbox=self.sandbox))
        self.tools.register(FileWriteTool(sandbox=self.sandbox))
        self.tools.register(FileListTool(sandbox=self.sandbox))
        self.tools.register(WebPageReadTool(permissions=self.permissions, allow_network=allow_net))
        self.tools.register(WebSearchTool(permissions=self.permissions, allow_network=allow_net))
        self.tools.register(HttpRequestTool(permissions=self.permissions, allow_network=allow_net))
        self.tools.register(WebDownloadTool(sandbox=self.sandbox, permissions=self.permissions, allow_network=allow_net))
        self.tools.register(PythonExecTool(sandbox=self.sandbox))
        self.tools.register(GitOperationsTool(sandbox=self.sandbox))
        self.tools.register(DocumentExtractTool())
        self.tools.register(self.scheduler)
        self.tools.register(GitHubToolImporter(sandbox=self.sandbox, registry=self.tools))
        load_external_arms(sandbox=self.sandbox, registry=self.tools)
        self.tools.register(QLADealFlowTool())
        self.tools.register(QLAFinancialAnalysisTool())
        self.tools.register(QLADreamTeamTool())
        self.tools.register(QLAFinancingTool())
        self.tools.register(QLANegotiationTool())
        self.tools.register(QLAExecutionTool())

    async def initialize(self) -> None:
        """Bootstrap database schema, verify hardware, and initialize active model and agents."""
        if self.is_initialized:
            return

        # 1. Initialize Memory
        await self.memory.initialize()

        # 2. Store default identity and principles if empty
        principles = await self.memory.store.filter_metadata(category=MemoryCategory.OPERATING_PRINCIPLES)
        if not principles:
            for p in self.identity.operating_principles:
                await self.memory.remember(
                    content=p,
                    category=MemoryCategory.OPERATING_PRINCIPLES,
                    source="system_bootstrap",
                )

        # 3. Auto-configure Model Engine
        active_model = await self.model_registry.auto_configure()

        # 4. Initialize Agent Pool
        self.agent_pool = AgentPool(model=active_model, tools=self.tools, memory=self.memory)
        self.is_initialized = True

    def icm_status(self) -> str:
        """Return the deterministic ICM walk-test status table."""
        return self.icm.format_status_table()

    async def run_icm_stage(
        self,
        stage_name: str,
        instruction: str = "",
        extra_inputs: Optional[List[str]] = None,
        auto_write: bool = False,
    ) -> ICMRunResult:
        """Run a single ICM stage with deterministic locks and hard-gate validation."""
        if not self.is_initialized:
            await self.initialize()
        adapter = await self.model_registry.get_or_fallback()
        return await self.icm.run_stage(
            stage_name=stage_name,
            model=adapter,
            instruction=instruction,
            extra_inputs=extra_inputs,
            auto_write=auto_write,
        )

    async def process_message(
        self,
        message: str,
        user_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        business_id: Optional[str] = None,
    ) -> str:
        """Process an incoming user message through role/workspace/business resolution, classification, agent execution, and memory persistence."""
        if not self.is_initialized:
            await self.initialize()

        task_context: Dict[str, Any] = {}
        active_icm = self.icm
        if user_id or workspace_id or business_id:
            resolved = self.role_resolver.resolve(
                user_id=user_id,
                workspace_id=workspace_id,
                business_id=business_id,
            )
            if not resolved.ok:
                return resolved.error or "MISSING_INPUT: Unable to resolve user or workspace context."
            if resolved.prompt_block:
                task_context["role_context_block"] = resolved.prompt_block
            if resolved.allowed_tools is not None:
                task_context["allowed_tools"] = resolved.allowed_tools
            if resolved.workspace is not None:
                active_icm = ICMStageRunner(
                    workspace_root=resolved.workspace.path,
                    max_tokens=self.config.models.context_window,
                )

        stripped = message.strip()
        if stripped.lower() in ("status", "/status", "icm status"):
            return active_icm.format_status_table()

        if stripped.lower().startswith("/stage "):
            parts = stripped.split(maxsplit=2)
            stage_name = parts[1] if len(parts) > 1 else ""
            instruction = parts[2] if len(parts) > 2 else ""
            adapter = await self.model_registry.get_or_fallback()
            res = await active_icm.run_stage(
                stage_name=stage_name,
                model=adapter,
                instruction=instruction,
            )
            header = f"[ICM {res.stage_name}: {res.status}]"
            if res.reasons:
                header += f" ({'; '.join(res.reasons)})"
            return f"{header}\n\n{res.content}"

        if stripped.lower().startswith("approve ") or stripped.lower().startswith("deny "):
            action, approval_id = stripped.split(maxsplit=1)
            return await self.resolve_approval(approval_id.strip(), approve=(action.lower() == "approve"))

        start_time = time.perf_counter()
        self.context.add_turn(role="user", content=message)

        # Route task
        route: RouteDecision = self.router.route_task(message)

        # Dispatch via supervisor or assigned agent
        supervisor = self.agent_pool.get_agent("supervisor")
        target_agent = self.agent_pool.get_agent(route.target_agent) or supervisor

        task = AgentTask(goal=message, assigned_agent=target_agent.name, context=task_context)
        res_task = await target_agent.execute_task(task)

        elapsed = time.perf_counter() - start_time
        success = (res_task.status == TaskStatus.COMPLETED)
        response_text = res_task.result or res_task.error or "Task processed."

        # Record turn in context
        self.context.add_turn(role="assistant", content=response_text)

        # Record episodic memory
        await self.memory.remember(
            content=f"User: {message}\nONYX: {response_text[:300]}",
            category=MemoryCategory.EPISODIC,
            metadata={"agent": target_agent.name, "success": success},
            source="conversation",
        )

        # Log telemetry for self-improvement
        self.tracker.record_outcome(
            task_id=task.id,
            agent_name=target_agent.name,
            goal=message,
            success=success,
            duration_seconds=elapsed,
            error=res_task.error,
        )

        return response_text

    def request_approval(self, tool_name: str, arguments: Dict[str, Any], reason: str) -> str:
        """Queue a sensitive tool/CLI action for explicit human approval."""
        import uuid
        approval_id = str(uuid.uuid4())[:8]
        self.pending_approvals[approval_id] = {
            "tool": tool_name,
            "arguments": arguments,
            "reason": reason,
        }
        return approval_id

    async def resolve_approval(self, approval_id: str, approve: bool = True) -> str:
        """Execute or cancel a queued permission-gated action."""
        item = self.pending_approvals.pop(approval_id, None)
        if not item:
            return f"Approval ID '{approval_id}' not found."
        if not approve:
            return f"Denied action '{item['tool']}' ({approval_id})."
        args = dict(item["arguments"])
        args["approved"] = True
        res = await self.tools.execute(item["tool"], args)
        if res.success:
            return f"Approved and executed '{item['tool']}' ({approval_id}):\n{res.output}"
        return f"Approved '{item['tool']}' ({approval_id}) but execution failed: {res.error}"

    async def stream_message(
        self,
        message: str,
        user_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        business_id: Optional[str] = None,
    ) -> AsyncIterator[GenerationChunk]:
        """Stream conversational response."""
        if not self.is_initialized:
            await self.initialize()

        full_response = await self.process_message(
            message,
            user_id=user_id,
            workspace_id=workspace_id,
            business_id=business_id,
        )
        words = full_response.split(" ")
        for i, word in enumerate(words):
            chunk = word + (" " if i < len(words) - 1 else "")
            await asyncio.sleep(0.005)
            yield GenerationChunk(delta=chunk, is_finished=(i == len(words) - 1))
