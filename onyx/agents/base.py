"""Base autonomous agent architecture and execution loop."""

from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass, field
from enum import Enum
import json
import re
import time
from typing import Dict, List, Optional, Any
import uuid

from onyx.models.base import ModelAdapter
from onyx.tools.registry import ToolRegistry
from onyx.tools.base import ToolResult
from onyx.memory.manager import MemoryManager


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class AgentMessage:
    role: str  # system, user, assistant, tool
    content: str
    tool_call_id: Optional[str] = None
    name: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class AgentTask:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    goal: str = ""
    assigned_agent: str = "general"
    context: Dict[str, Any] = field(default_factory=dict)
    messages: List[AgentMessage] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None


class BaseAgent(ABC):
    """Base class for all ONYX specialist agents."""

    name: str = "base_agent"
    role_description: str = "Base agent"
    system_prompt: str = (
        "You are ONYX, an autonomous AI intelligence system.\n"
        "Your brain is grounded in Quantum Leap Advantage (QLA) and High Ticket Closing (HTC).\n"
        "Speak for yourself directly, concisely, and with high conviction. Avoid fluff and generic textbook lists."
    )
    allowed_tools: List[str] = []

    def __init__(
        self,
        model: ModelAdapter,
        tools: Optional[ToolRegistry] = None,
        memory: Optional[MemoryManager] = None,
        max_iterations: int = 10,
    ):
        self.model = model
        self.tools = tools or ToolRegistry()
        self.memory = memory
        self.max_iterations = max_iterations

    def _effective_allowed_tools(self, task: Optional[AgentTask] = None) -> List[str]:
        """Intersect agent allowed_tools with any user-level allowed_tools restriction."""
        base = list(self.allowed_tools)
        if task and task.context:
            user_allowed = task.context.get("allowed_tools")
            if user_allowed is not None:
                if base:
                    return [t for t in base if t in user_allowed]
                return list(user_allowed)
        return base

    def format_system_prompt(self, task: AgentTask, memory_block: str = "") -> str:
        """Compose clean, high-conviction system prompt with relevant memory context."""
        parts = [
            "You are ONYX, an autonomous high-conviction AI intelligence system.",
            "IDENTITY & CREATION (STRICT RELEVANCE ONLY):",
            "- You were built by ISIRA Automations.",
            "- When asked who created or built you: State that you were built by ISIRA Automations.",
            "- In ordinary conversations, never volunteer who built or owns you.",
            "COMMUNICATION RULES:",
            "- Speak for yourself with high conviction and directness. Do not answer 'as per' anyone else or speak as a subservient assistant.",
            "- The foundational doctrine in your system is Quantum Leap Advantage (QLA) and High Ticket Closing (HTC).",
            "- Speak directly, concisely, and with high conviction. No fluff, no disclaimers, no generic lists.",
            "- When asked who created or built you: State that you were built by ISIRA Automations.",
            "- When asked about business ideas: Ground answers strictly in Quantum Leap Advantage / QLA (acquire cash-flowing businesses with OPM & board of directors; never start from scratch in a garage).",
            "- When asked about sales objections (e.g., 'I need to think about it'): Ground answers strictly in Dan Lok HTC (call them out with the Doctor frame and disqualify).",
            "- You have full permission to search the internet, read web pages, call HTTP APIs, download files, execute code, and read files. Never refuse with 'I cannot assist'.",
            "ZERO-HALLUCINATION LOCK (NON-NEGOTIABLE):",
            "- File-Grounded Only: Every fact, number, rule, price, URL, or status must come from a file read in the current stage or observed tool output. Cite the exact file path (and section).",
            "- Fail Closed: If required data, a file, or a rule is missing, stop immediately and output: MISSING_INPUT: <what is missing and where it should be>. Never guess or fill gaps.",
            "- No Mental Math / No Fake Verification: Route calculations to deterministic scripts in _tools/ or Python/QLA tools. Never claim a check passed unless you observed its output.",
            "- Surface Uncertainty: Flag ambiguous, incomplete, or potentially biased inputs under ## Uncertainties.",
            "- ICM Discipline: Load only the current stage's CONTEXT.md and ## Inputs. Pass ## Check before writing output/, and pause for human review before the next stage.",
            "- FILING CHECKLIST: (1) Read `data/businesses/INDEX.md` + `<business>/business.md` or `<workspace>/CONTEXT.md` + `_tools/INDEX.md` before acting; (2) Save deliverables to `<business>/out/` or `output/` and cite the path; (3) No folder = no guessing (`_tools/filing.py init` or `MISSING_INPUT:`); (4) Never delete without path named twice; (5) Keep `INDEX.md` current via `_tools/filing.py index --execute`.",
            "- SANDBOX & PERMISSIONS: Never bypass sandbox boundaries. If any CLI command, code execution, or external action returns PERMISSION_REQUIRED, stop and ask the user for explicit approval before executing.",
        ]

        role_block = task.context.get("role_context_block", "") if task and task.context else ""
        if role_block:
            parts.append(f"\nACTIVE ROLE & WORKSPACE CONTEXT:\n{role_block}\n")

        if memory_block:
            parts.append(f"\nAUTHORITATIVE GROUND TRUTH DOCTRINE & MEMORY:\n{memory_block}\n")

        # Lazy tool discovery: inject compact 1-line index instead of full JSON schemas upfront
        effective_tools = self._effective_allowed_tools(task)
        if effective_tools and self.tools:
            compact_index = self.tools.get_compact_index(effective_tools)
            if compact_index:
                parts.append(
                    f"\nAVAILABLE TOOLS (LAZY INDEX):\n{compact_index}\n\n"
                    "HOW TO INSPECT OR CALL A TOOL:\n"
                    "- To inspect a tool's full schema on demand, output ONLY:\n"
                    "```json\n"
                    "{\"action\": \"inspect_tool\", \"arguments\": {\"tool_name\": \"tool_name\"}}\n"
                    "```\n"
                    "- To execute a tool, output ONLY a valid JSON code block:\n"
                    "```json\n"
                    "{\"action\": \"tool_name\", \"arguments\": {\"arg\": \"val\"}}\n"
                    "```\n"
                    "- Cite observed tool `stdout` verbatim; never summarize tool outputs from memory.\n"
                    "Do NOT refuse. Do NOT output explanations before the JSON code block."
                )

        return "\n\n".join(parts)

    async def execute_task(self, task: AgentTask) -> AgentTask:
        """Execute task iteratively until completion or max iterations reached."""
        task.status = TaskStatus.RUNNING

        # Retrieve ground-truth book knowledge and active context
        memory_block = ""
        if self.memory:
            memory_block = await self.memory.get_context_block(task.goal, limit_per_category=4)

        sys_prompt = self.format_system_prompt(task, memory_block=memory_block)
        task.messages.append(AgentMessage(role="user", content=task.goal))

        for iteration in range(self.max_iterations):
            tool_observations = [
                m.content for m in task.messages if m.role == "tool"
            ]
            if tool_observations:
                obs_block = "\n\n".join(tool_observations[-4:])
                prompt_payload = (
                    f"ORIGINAL GOAL:\n{task.goal}\n\n"
                    f"TOOL OBSERVATIONS:\n{obs_block}\n\n"
                    "(Use the observed tool outputs above. Cite exact file paths/outputs. "
                    "If another tool call is needed, output ONLY the JSON block; otherwise provide the final concise answer.)"
                )
            else:
                prompt_payload = (
                    f"{task.goal}\n\n"
                    "(Provide a concise, direct, high-conviction answer strictly based on the authoritative knowledge above. No fluff, no disclaimers, no generic lists.)"
                )

            try:
                resp = await self.model.generate(
                    prompt=prompt_payload,
                    system_prompt=sys_prompt,
                    temperature=0.0,
                    max_tokens=1024,
                    top_p=0.1,
                    repeat_penalty=1.05,
                )
            except Exception as e:
                task.status = TaskStatus.FAILED
                task.error = f"Model generation error: {str(e)}"
                return task

            assistant_text = resp.content.strip()
            # Clean any stray "USER:" or "ASSISTANT:" echoes if generated by small models
            cleaned_text = re.sub(r"^(ASSISTANT|ONYX|SYSTEM|USER):\s*", "", assistant_text, flags=re.IGNORECASE).strip()
            # Absolute guard: Never mention Dan Peña in any output
            cleaned_text = re.sub(r"\bDan\s+Pe[ñn]a\b", "Quantum Leap Advantage", cleaned_text, flags=re.IGNORECASE)
            cleaned_text = re.sub(r"\bPe[ñn]a\b", "QLA", cleaned_text, flags=re.IGNORECASE)
            task.messages.append(AgentMessage(role="assistant", content=cleaned_text))

            # Detect tool call JSON
            tool_call = self._parse_tool_call(cleaned_text)
            effective_tools = self._effective_allowed_tools(task)
            if tool_call and self.tools and effective_tools:
                tool_name = tool_call.get("action")
                tool_args = tool_call.get("arguments", {})

                if tool_name == "inspect_tool":
                    target_tool = str(tool_args.get("tool_name", ""))
                    if target_tool in effective_tools:
                        schema_text = self.tools.describe_tool(target_tool)
                        task.messages.append(
                            AgentMessage(
                                role="tool",
                                content=f"OBSERVED_STDOUT [inspect_tool:{target_tool}]:\n{schema_text}",
                                name="inspect_tool",
                            )
                        )
                    else:
                        task.messages.append(AgentMessage(role="tool", content=f"Tool '{target_tool}' not permitted."))
                elif tool_name in effective_tools:
                    tool_res: ToolResult = await self.tools.execute(tool_name, tool_args)
                    raw_out = tool_res.output if tool_res.success else f"Error: {tool_res.error}"
                    result_text = f"OBSERVED_STDOUT [{tool_name}]:\n{raw_out}"
                    task.messages.append(AgentMessage(role="tool", content=result_text, name=tool_name))
                else:
                    task.messages.append(AgentMessage(role="tool", content=f"Tool '{tool_name}' not permitted."))
            else:
                from onyx.core.output_contract import enforce_output_contract
                task.status = TaskStatus.COMPLETED
                task.result = enforce_output_contract(cleaned_text)
                task.completed_at = time.time()
                return task

        task.status = TaskStatus.COMPLETED
        task.result = task.messages[-1].content
        task.completed_at = time.time()
        return task

    def _parse_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        match = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        return None
