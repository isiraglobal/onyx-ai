"""Research, Architect, and Developer specialist agents."""

import re
from typing import List
from onyx.agents.base import BaseAgent, AgentTask, TaskStatus, AgentMessage


class ResearchAgent(BaseAgent):
    """Specialist agent for live internet research, web reading, API lookups, and document synthesis."""

    name = "research"
    role_description = "Investigates live web information, fetches URLs, calls APIs, extracts factual data, and synthesizes findings."
    system_prompt = (
        "You are the ONYX Research Agent. Your responsibility is thorough, factual information gathering. "
        "Use web search, web page reader, HTTP API, download, and document extraction tools. "
        "Never invent facts, cite exact URLs/sources accurately, and structure findings logically."
    )
    allowed_tools: List[str] = [
        "web_search", "web_page_read", "http_request", "web_download", "document_extract", "file_read"
    ]

    async def execute_task(self, task: AgentTask) -> AgentTask:
        """Execute research task by fetching URLs directly or running live web search."""
        task.status = TaskStatus.RUNNING

        # 1. If a direct URL is provided, fetch it with web_page_read
        url_match = re.search(r"https?://[^\s<>'\"`]+", task.goal)
        if url_match:
            target_url = url_match.group(0).rstrip(".,);")
            page_res = await self.tools.execute("web_page_read", {"url": target_url, "max_characters": 6000})
            if page_res.success and page_res.output:
                context = f"FETCHED URL CONTENT ({target_url}):\n{page_res.output}"
                task.messages.append(AgentMessage(role="user", content=task.goal))
                task.messages.append(AgentMessage(role="tool", content=context, name="web_page_read"))

                prompt = (
                    f"User requested: '{task.goal}'.\n\n"
                    f"Fetched Content from {target_url}:\n{page_res.output}\n\n"
                    "Synthesize a concise, factual answer citing the URL above. No fluff."
                )
                resp = await self.model.generate(
                    prompt=prompt,
                    system_prompt=self.format_system_prompt(task),
                    temperature=0.0,
                    max_tokens=800,
                    top_p=0.1,
                    repeat_penalty=1.05,
                )
                task.result = resp.content.strip()
                task.messages.append(AgentMessage(role="assistant", content=task.result))
                task.status = TaskStatus.COMPLETED
                return task

        # 2. Otherwise run live web search
        clean_query = task.goal.lower()
        for prefix in ["search online for", "search web for", "look up", "research", "find news on", "search for", "search"]:
            clean_query = clean_query.replace(prefix, "")
        clean_query = clean_query.strip(" ?.")

        search_res = await self.tools.execute("web_search", {"query": clean_query or task.goal, "num_results": 5})
        if search_res.success and search_res.output and not (search_res.data or {}).get("offline_fallback"):
            context = f"ONLINE SEARCH FINDINGS FOR '{clean_query}':\n{search_res.output}"
            task.messages.append(AgentMessage(role="user", content=task.goal))
            task.messages.append(AgentMessage(role="tool", content=context, name="web_search"))

            prompt = (
                f"User requested research: '{task.goal}'.\n\n"
                f"Web Search Results:\n{search_res.output}\n\n"
                "Synthesize a concise, direct, high-conviction briefing summarizing the key facts and citing URLs found above. No fluff."
            )
            resp = await self.model.generate(
                prompt=prompt,
                system_prompt=self.format_system_prompt(task),
                temperature=0.0,
                max_tokens=800,
                top_p=0.1,
                repeat_penalty=1.05,
            )
            task.result = resp.content.strip()
            task.messages.append(AgentMessage(role="assistant", content=task.result))
            task.status = TaskStatus.COMPLETED
            return task

        # Fallback to base ReAct execution loop
        return await super().execute_task(task)


class ArchitectAgent(BaseAgent):
    """Specialist agent for system design, interface boundaries, and technical trade-offs."""

    name = "architect"
    role_description = "Designs system architecture, modular component interfaces, data schemas, and evaluates engineering trade-offs."
    system_prompt = (
        "You are the ONYX Architect Agent. You design modular, maintainable, and high-performance system architectures. "
        "Avoid unnecessary dependencies and complex abstractions. Prioritize deterministic local execution and clean interfaces."
    )
    allowed_tools: List[str] = ["file_read", "file_list", "web_search", "web_page_read"]


class DeveloperAgent(BaseAgent):
    """Specialist agent for software development, debugging, testing, and file implementation."""

    name = "developer"
    role_description = "Writes, edits, refactors, and debugs code. Executes sandboxed terminal commands, APIs, and tests."
    system_prompt = (
        "You are the ONYX Developer Agent. You write clean, robust, production-grade Python and systems code. "
        "You write unit tests for your code, run terminal diagnostics inside the sandbox, and verify before declaring completion."
    )
    allowed_tools: List[str] = [
        "file_read", "file_write", "file_list",
        "terminal_run", "python_execute", "git_operations", "github_tool_import",
        "web_search", "web_page_read", "http_request", "web_download"
    ]
