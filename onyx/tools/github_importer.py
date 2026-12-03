"""GitHub tool importer: clone, inspect/learn, and register external repos as extended arms."""

import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from onyx.execution.sandbox import WorkspaceSandbox
from onyx.tools.base import Tool, ToolResult


_GITHUB_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$")


def _sanitize_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()


class ExternalArmTool(Tool):
    """Sandboxed wrapper for an external CLI/script tool imported from GitHub."""

    def __init__(
        self,
        name: str,
        description: str,
        command_prefix: str,
        repo_rel_dir: str,
        sandbox: WorkspaceSandbox,
    ):
        self.name = name
        self.description = description
        self.command_prefix = command_prefix
        self.repo_rel_dir = repo_rel_dir
        self.sandbox = sandbox
        self.parameters = {
            "type": "object",
            "properties": {
                "args": {"type": "string", "description": "CLI arguments to pass to the tool", "default": ""},
                "approved": {"type": "boolean", "description": "Explicit human approval flag", "default": False},
            },
        }

    async def execute(self, args: str = "", approved: bool = False, **kwargs) -> ToolResult:
        cmd = f"cd {self.repo_rel_dir} && {self.command_prefix} {args}".strip()
        res = await self.sandbox.execute_command(cmd, approved=approved)
        if res.success:
            return ToolResult(success=True, output=res.stdout or "(Completed with no output)")
        return ToolResult(success=False, output=res.stdout, error=res.stderr or f"Exit code {res.exit_code}")


def load_external_arms(sandbox: WorkspaceSandbox, registry: Any) -> int:
    """Reload persisted external-arm tools from external_tools/registry.json on startup."""
    reg_file = sandbox.root / "external_tools" / "registry.json"
    if not reg_file.exists():
        return 0
    try:
        entries = json.loads(reg_file.read_text(encoding="utf-8"))
    except Exception:
        return 0

    count = 0
    for item in entries:
        tool = ExternalArmTool(
            name=item["name"],
            description=item.get("description", "External GitHub arm tool"),
            command_prefix=item["command_prefix"],
            repo_rel_dir=item["repo_rel_dir"],
            sandbox=sandbox,
        )
        registry.register(tool)
        count += 1
    return count


class GitHubToolImporter(Tool):
    """Clone, inspect/learn, and register GitHub repositories as skills or extended-arm tools."""

    name = "github_tool_import"
    description = (
        "Clone (permission-gated), inspect/learn, and register a GitHub repo as a reusable skill "
        "or an extended-arm tool in ONYX."
    )
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["clone", "inspect", "register_arm"],
                "description": "Operation to perform",
            },
            "repo_url": {"type": "string", "description": "HTTPS GitHub repository URL"},
            "repo_name": {"type": "string", "description": "Local folder / tool name"},
            "command_prefix": {"type": "string", "description": "CLI entrypoint for register_arm (e.g. 'python3 main.py')"},
            "description": {"type": "string", "description": "Short tool description for register_arm"},
            "write_skill": {"type": "boolean", "description": "Write learned summary to skills/<repo_name>.md", "default": True},
            "approved": {"type": "boolean", "description": "Explicit human approval for clone/register", "default": False},
        },
        "required": ["action"],
    }

    def __init__(self, sandbox: WorkspaceSandbox, registry: Any):
        self.sandbox = sandbox
        self.registry = registry

    def _repo_name_from_url(self, repo_url: str) -> str:
        tail = repo_url.rstrip("/").split("/")[-1]
        if tail.endswith(".git"):
            tail = tail[:-4]
        return _sanitize_name(tail)

    async def execute(
        self,
        action: str,
        repo_url: str = "",
        repo_name: str = "",
        command_prefix: str = "",
        description: str = "",
        write_skill: bool = True,
        approved: bool = False,
        **kwargs,
    ) -> ToolResult:
        if action == "clone":
            if not _GITHUB_URL_RE.match(repo_url.strip()):
                return ToolResult(success=False, output="", error=f"Invalid GitHub HTTPS URL: '{repo_url}'")
            if not approved:
                return ToolResult(
                    success=False,
                    output="",
                    error=f"PERMISSION_REQUIRED: Cloning external GitHub repo '{repo_url}' requires explicit human approval.",
                )
            name = _sanitize_name(repo_name) if repo_name else self._repo_name_from_url(repo_url)
            rel_dir = f"external_tools/{name}"
            (self.sandbox.root / "external_tools").mkdir(parents=True, exist_ok=True)
            res = await self.sandbox.execute_command(
                f"git clone --depth 1 {repo_url.strip()} {rel_dir}",
                approved=True,
            )
            if not res.success:
                return ToolResult(success=False, output=res.stdout, error=res.stderr)
            return ToolResult(success=True, output=f"Cloned '{repo_url}' to '{rel_dir}'. Next: run action='inspect'.")

        if action == "inspect":
            name = _sanitize_name(repo_name) if repo_name else self._repo_name_from_url(repo_url)
            repo_dir = self.sandbox.root / "external_tools" / name
            if not repo_dir.exists():
                return ToolResult(success=False, output="", error=f"MISSING_INPUT: {repo_dir} not found. Clone first.")

            files = sorted(p.name for p in repo_dir.iterdir() if not p.name.startswith("."))[:40]
            snippets: List[str] = [f"# External Tool: `{name}`", f"- Path: `external_tools/{name}`", f"- Top-level files: {', '.join(files)}"]
            for doc in ("README.md", "pyproject.toml", "package.json", "requirements.txt"):
                doc_path = repo_dir / doc
                if doc_path.exists():
                    excerpt = doc_path.read_text(encoding="utf-8", errors="replace")[:1500].strip()
                    snippets.append(f"\n## {doc} (excerpt)\n```\n{excerpt}\n```")

            summary = "\n".join(snippets)
            if write_skill:
                skills_dir = self.sandbox.root / "skills"
                skills_dir.mkdir(parents=True, exist_ok=True)
                skill_file = skills_dir / f"{name}.md"
                skill_file.write_text(summary + "\n", encoding="utf-8")

            return ToolResult(success=True, output=summary)

        if action == "register_arm":
            if not approved:
                return ToolResult(
                    success=False,
                    output="",
                    error=f"PERMISSION_REQUIRED: Registering external arm '{repo_name}' requires explicit human approval.",
                )
            name = _sanitize_name(repo_name)
            if not name or not command_prefix.strip():
                return ToolResult(success=False, output="", error="Both 'repo_name' and 'command_prefix' are required.")
            rel_dir = f"external_tools/{name}"
            if not (self.sandbox.root / rel_dir).exists():
                return ToolResult(success=False, output="", error=f"MISSING_INPUT: {rel_dir} does not exist.")

            tool_name = f"ext_{name}"
            desc = description or f"Extended-arm tool from external_tools/{name} ({command_prefix})"
            arm = ExternalArmTool(
                name=tool_name,
                description=desc,
                command_prefix=command_prefix.strip(),
                repo_rel_dir=rel_dir,
                sandbox=self.sandbox,
            )
            self.registry.register(arm)

            reg_file = self.sandbox.root / "external_tools" / "registry.json"
            reg_file.parent.mkdir(parents=True, exist_ok=True)
            entries: List[Dict[str, str]] = []
            if reg_file.exists():
                try:
                    entries = [e for e in json.loads(reg_file.read_text(encoding="utf-8")) if e.get("name") != tool_name]
                except Exception:
                    entries = []
            entries.append(
                {
                    "name": tool_name,
                    "repo_url": repo_url,
                    "repo_rel_dir": rel_dir,
                    "command_prefix": command_prefix.strip(),
                    "description": desc,
                }
            )
            reg_file.write_text(json.dumps(entries, indent=2), encoding="utf-8")
            return ToolResult(success=True, output=f"Registered extended-arm tool '{tool_name}' -> `{command_prefix}`.")

        return ToolResult(success=False, output="", error=f"Unknown action: {action}")
