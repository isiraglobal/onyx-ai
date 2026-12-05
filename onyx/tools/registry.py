"""Central tool registry, schema exporter, and execution dispatcher."""

import json
from typing import Dict, List, Optional, Any
from onyx.tools.base import Tool, ToolResult
from onyx.execution.permissions import PermissionManager, PermissionAction


class ToolRegistry:
    """Manages active tools, schemas for LLMs, and safe invocation."""

    def __init__(self, permissions: Optional[PermissionManager] = None):
        self.tools: Dict[str, Tool] = {}
        self.permissions = permissions or PermissionManager()

    def register(self, tool: Tool) -> None:
        """Register a tool instance."""
        self.tools[tool.name] = tool

    def get(self, name: str) -> Optional[Tool]:
        return self.tools.get(name)

    def list_tools(self) -> List[str]:
        return list(self.tools.keys())

    def get_schemas(self, allowed_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Return list of JSON schemas for LLM tool calling."""
        schemas = []
        for name, tool in self.tools.items():
            if allowed_names is None or name in allowed_names:
                schemas.append(tool.get_schema())
        return schemas

    def get_compact_index(self, allowed_names: Optional[List[str]] = None) -> str:
        """Return a minimal 1-line-per-tool catalog for lazy tool discovery."""
        lines = []
        for name, tool in self.tools.items():
            if allowed_names is None or name in allowed_names:
                summary = (tool.description or "").strip().splitlines()[0]
                if len(summary) > 100:
                    summary = summary[:97] + "..."
                lines.append(f"- {name}: {summary}")
        return "\n".join(lines)

    def describe_tool(self, tool_name: str) -> str:
        """Return full JSON schema for a single tool on demand."""
        tool = self.tools.get(tool_name)
        if not tool:
            return f"Tool not found: '{tool_name}'. Available: {', '.join(self.tools.keys())}"
        return json.dumps(tool.get_schema(), indent=2)

    async def execute(self, tool_name: str, arguments: Dict[str, Any]) -> ToolResult:
        """Execute a tool safely by name."""
        if tool_name not in self.tools:
            return ToolResult(
                success=False,
                output="",
                error=f"Tool not found: '{tool_name}'. Available: {', '.join(self.tools.keys())}",
            )

        tool = self.tools[tool_name]
        try:
            return await tool.execute(**arguments)
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"Exception executing tool '{tool_name}': {str(e)}",
            )
