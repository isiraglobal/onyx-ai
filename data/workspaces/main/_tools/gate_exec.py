#!/usr/bin/env python3
"""Strict Execution & Output Lock for ONYX _tools/.

Read-only / --dry-run by default. Mutating actions (--execute) fail closed
unless --check-file passes check_gate.validate_output_file().

Usage:
  python3 _tools/gate_exec.py write-note --target stages/01-research/output/note.md --content "..."
  python3 _tools/gate_exec.py write-note --target ... --content "..." --execute --check-file stages/01-research/output/research_brief.md
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = _TOOLS_DIR.parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from check_gate import validate_output_file  # noqa: E402


def _resolve_within_workspace(rel_or_abs: str, root: Path) -> Path:
    candidate = Path(rel_or_abs)
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"Path escapes workspace root: {rel_or_abs}")
    return resolved


def main(argv: Any = None, workspace_root: Path | None = None) -> int:
    root = workspace_root or WORKSPACE_ROOT
    parser = argparse.ArgumentParser(
        description="Dry-run-by-default execution guard for ONYX workspace mutations."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_write = sub.add_parser("write-note", help="Write or preview writing a workspace artifact")
    p_write.add_argument("--target", required=True, help="Relative path inside workspace")
    p_write.add_argument("--content", required=True, help="Content to write")
    p_write.add_argument(
        "--execute",
        action="store_true",
        help="Perform the mutation (default is --dry-run)",
    )
    p_write.add_argument(
        "--check-file",
        default=None,
        help="Stage output artifact that must pass ## Check before --execute is allowed",
    )

    args = parser.parse_args(argv)
    try:
        target_path = _resolve_within_workspace(args.target, root)
    except ValueError as exc:
        print(json.dumps({"tool": "gate_exec", "status": "BLOCKED", "error": str(exc)}))
        return 1

    if not args.execute:
        print(json.dumps({
            "tool": "gate_exec",
            "mode": "dry_run",
            "status": "DRY_RUN_OK",
            "target": str(target_path),
            "bytes": len(args.content.encode("utf-8")),
            "executed": False,
        }))
        return 0

    if not args.check_file:
        print(json.dumps({
            "tool": "gate_exec",
            "mode": "execute",
            "status": "BLOCKED",
            "error": "MISSING_CHECK_GATE: --execute requires --check-file passing check_gate",
            "executed": False,
        }))
        return 1

    try:
        check_path = _resolve_within_workspace(args.check_file, root)
    except ValueError as exc:
        print(json.dumps({"tool": "gate_exec", "status": "BLOCKED", "error": str(exc), "executed": False}))
        return 1

    ok, reasons = validate_output_file(check_path)
    if not ok:
        print(json.dumps({
            "tool": "gate_exec",
            "mode": "execute",
            "status": "BLOCKED",
            "check_file": str(check_path),
            "reasons": reasons,
            "executed": False,
        }))
        return 1

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(args.content, encoding="utf-8")
    print(json.dumps({
        "tool": "gate_exec",
        "mode": "execute",
        "status": "EXECUTED",
        "target": str(target_path),
        "bytes": len(args.content.encode("utf-8")),
        "check_file": str(check_path),
        "executed": True,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
