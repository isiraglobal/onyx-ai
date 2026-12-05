"""Single-model role-switching via User + Workspace folder context (ICM pattern)."""

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import List, Optional

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")


def _validate_id(value: str, kind: str) -> str:
    cleaned = value.strip()
    if not _SAFE_ID_RE.match(cleaned):
        raise ValueError(f"Invalid {kind} identifier: {value!r}")
    return cleaned


def _parse_csv_field(raw: str) -> List[str]:
    items = [part.strip().strip("`") for part in raw.split(",")]
    return [item for item in items if item]


@dataclass
class UserProfile:
    user_id: str
    role: str = "Operator"
    allowed_workspaces: List[str] = field(default_factory=lambda: ["*"])
    allowed_tools: List[str] = field(default_factory=lambda: ["*"])
    voice: str = ""
    source_path: str = ""
    raw_text: str = ""


@dataclass
class WorkspaceContext:
    workspace_id: str
    path: Path
    context_text: str
    tools_index_text: str = ""
    source_path: str = ""
    tools_index_path: str = ""


@dataclass
class BusinessContext:
    business_id: str
    path: Path
    business_md_text: str
    source_path: str = ""
    out_dir: str = ""


@dataclass
class ResolvedRoleContext:
    ok: bool
    error: Optional[str] = None
    user: Optional[UserProfile] = None
    workspace: Optional[WorkspaceContext] = None
    business: Optional[BusinessContext] = None
    allowed_tools: Optional[List[str]] = None
    prompt_block: str = ""
    loaded_files: List[str] = field(default_factory=list)


class RoleContextResolver:
    """Loads per-request user profile, active workspace, and business folder context for a single ONYX model."""

    def __init__(
        self,
        workspaces_root: Path,
        users_root: Optional[Path] = None,
        businesses_root: Optional[Path] = None,
    ):
        self.workspaces_root = Path(workspaces_root)
        self.users_root = Path(users_root) if users_root else (self.workspaces_root.parent / "users")
        self.businesses_root = Path(businesses_root) if businesses_root else (self.workspaces_root.parent / "businesses")

    def _find_user_file(self, user_id: str) -> Optional[Path]:
        candidates = [
            self.users_root / f"{user_id}.md",
            self.workspaces_root / "users" / f"{user_id}.md",
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def load_user(self, user_id: str) -> Optional[UserProfile]:
        safe_id = _validate_id(user_id, "user_id")
        path = self._find_user_file(safe_id)
        if not path:
            return None

        raw = path.read_text(encoding="utf-8").strip()
        role = "Operator"
        allowed_workspaces = ["*"]
        allowed_tools = ["*"]
        voice = ""

        for line in raw.splitlines():
            stripped = line.strip().lstrip("-* ").strip()
            lower = stripped.lower()
            if lower.startswith("role:"):
                role = stripped.split(":", 1)[1].strip() or role
            elif lower.startswith("allowed workspaces:") or lower.startswith("allowed_workspaces:"):
                parsed = _parse_csv_field(stripped.split(":", 1)[1])
                if parsed:
                    allowed_workspaces = parsed
            elif lower.startswith("allowed tools:") or lower.startswith("allowed_tools:"):
                parsed = _parse_csv_field(stripped.split(":", 1)[1])
                if parsed:
                    allowed_tools = parsed
            elif lower.startswith("voice:") or lower.startswith("preferences:"):
                voice = stripped.split(":", 1)[1].strip()

        return UserProfile(
            user_id=safe_id,
            role=role,
            allowed_workspaces=allowed_workspaces,
            allowed_tools=allowed_tools,
            voice=voice,
            source_path=str(path),
            raw_text=raw,
        )

    def load_workspace(self, workspace_id: str) -> Optional[WorkspaceContext]:
        safe_ws = _validate_id(workspace_id, "workspace_id")
        ws_dir = self.workspaces_root / safe_ws
        ctx_path = ws_dir / "CONTEXT.md"
        if not ctx_path.is_file():
            return None

        tools_idx = ws_dir / "_tools" / "INDEX.md"
        tools_text = tools_idx.read_text(encoding="utf-8").strip() if tools_idx.is_file() else ""
        return WorkspaceContext(
            workspace_id=safe_ws,
            path=ws_dir,
            context_text=ctx_path.read_text(encoding="utf-8").strip(),
            tools_index_text=tools_text,
            source_path=str(ctx_path),
            tools_index_path=str(tools_idx) if tools_idx.is_file() else "",
        )

    def load_business(self, business_id: str) -> Optional[BusinessContext]:
        safe_biz = _validate_id(business_id, "business_id")
        biz_dir = self.businesses_root / safe_biz
        biz_md = biz_dir / "business.md"
        if not biz_md.is_file():
            return None
        return BusinessContext(
            business_id=safe_biz,
            path=biz_dir,
            business_md_text=biz_md.read_text(encoding="utf-8").strip(),
            source_path=str(biz_md),
            out_dir=str(biz_dir / "out"),
        )

    def resolve(
        self,
        user_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        business_id: Optional[str] = None,
        max_chars: int = 8000,
    ) -> ResolvedRoleContext:
        loaded_files: List[str] = []
        sections: List[str] = []
        user: Optional[UserProfile] = None
        workspace: Optional[WorkspaceContext] = None
        business: Optional[BusinessContext] = None
        allowed_tools: Optional[List[str]] = None

        if user_id:
            try:
                user = self.load_user(user_id)
            except ValueError as exc:
                return ResolvedRoleContext(ok=False, error=f"PERMISSION_DENIED: {exc}")
            if user is None:
                return ResolvedRoleContext(
                    ok=False,
                    error=f"MISSING_INPUT: User profile not found at {self.users_root / f'{user_id}.md'}",
                )
            loaded_files.append(user.source_path)
            if user.allowed_tools != ["*"]:
                allowed_tools = list(user.allowed_tools)
            sections.append(
                f"ACTIVE USER (`{user.source_path}`):\n"
                f"- user_id: {user.user_id}\n"
                f"- role: {user.role}\n"
                f"- allowed_workspaces: {', '.join(user.allowed_workspaces)}\n"
                + (f"- voice: {user.voice}\n" if user.voice else "")
            )

        if workspace_id:
            try:
                safe_ws = _validate_id(workspace_id, "workspace_id")
            except ValueError as exc:
                return ResolvedRoleContext(ok=False, error=f"PERMISSION_DENIED: {exc}")

            if user and "*" not in user.allowed_workspaces and safe_ws not in user.allowed_workspaces:
                return ResolvedRoleContext(
                    ok=False,
                    error=(
                        f"PERMISSION_DENIED: User '{user.user_id}' is not authorized for "
                        f"workspace '{safe_ws}' (allowed: {', '.join(user.allowed_workspaces)})."
                    ),
                )

            workspace = self.load_workspace(safe_ws)
            if workspace is None:
                return ResolvedRoleContext(
                    ok=False,
                    error=f"MISSING_INPUT: Workspace context not found at {self.workspaces_root / safe_ws / 'CONTEXT.md'}",
                )
            loaded_files.append(workspace.source_path)
            sections.append(
                f"ACTIVE WORKSPACE (`{workspace.source_path}`):\n{workspace.context_text}"
            )
            if workspace.tools_index_text:
                loaded_files.append(workspace.tools_index_path)
                sections.append(
                    f"LAZY WORKSPACE TOOLS (`{workspace.tools_index_path}`):\n{workspace.tools_index_text}"
                )

        if business_id:
            try:
                safe_biz = _validate_id(business_id, "business_id")
            except ValueError as exc:
                return ResolvedRoleContext(ok=False, error=f"PERMISSION_DENIED: {exc}")

            business = self.load_business(safe_biz)
            if business is None:
                return ResolvedRoleContext(
                    ok=False,
                    error=(
                        f"MISSING_INPUT: Business folder not found at {self.businesses_root / safe_biz / 'business.md'}. "
                        f"Scaffold from {self.businesses_root / '_template'}."
                    ),
                )
            loaded_files.append(business.source_path)
            sections.append(
                f"ACTIVE BUSINESS (`{business.source_path}` | deliverables -> `{business.out_dir}`):\n"
                f"{business.business_md_text}"
            )

        combined = "\n\n".join(sections)
        if len(combined) > max_chars:
            combined = combined[:max_chars] + "\n\n[TRUNCATED]"

        return ResolvedRoleContext(
            ok=True,
            user=user,
            workspace=workspace,
            business=business,
            allowed_tools=allowed_tools,
            prompt_block=combined,
            loaded_files=loaded_files,
        )
