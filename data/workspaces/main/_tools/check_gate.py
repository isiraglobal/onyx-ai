#!/usr/bin/env python3
"""Deterministic ICM gate checker and workspace status auditor.

Usage:
  python3 _tools/check_gate.py status
  python3 _tools/check_gate.py check stages/01-research/output/research_brief.md
"""

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any, List, Tuple

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


def _latest_output_file(output_dir: Path) -> Path | None:
    if not output_dir.exists():
        return None
    files = [p for p in output_dir.iterdir() if p.is_file() and not p.name.startswith(".")]
    if not files:
        return None
    return max(files, key=lambda p: p.stat().st_mtime)


def validate_output_file(file_path: Path) -> Tuple[bool, List[str]]:
    """Verify an output artifact is non-empty, has citations, and has no unresolved MISSING_INPUT."""
    reasons: List[str] = []
    if not file_path.exists():
        return False, [f"File not found: {file_path}"]

    text = file_path.read_text(encoding="utf-8").strip()
    if not text:
        return False, ["Output file is empty"]

    if "MISSING_INPUT:" in text:
        reasons.append("Contains unresolved MISSING_INPUT marker")

    if "## Uncertainties" not in text:
        reasons.append("Missing required '## Uncertainties' section")

    # Require at least one file path or URL citation
    has_citation = bool(re.search(r"(https?://\S+|`[^`]+\.(md|py|json|yaml|txt|csv)`|\S+/\S+\.\w+)", text))
    if not has_citation:
        reasons.append("No file path or URL citation detected")

    return len(reasons) == 0, reasons


def cmd_status(root: Path, as_json: bool = False) -> int:
    """Scan stages/*/output/ and print the ICM walk-test status table."""
    stages_dir = root / "stages"
    if not stages_dir.exists():
        if as_json:
            print(json.dumps({"tool": "check_gate", "cmd": "status", "error": "MISSING_INPUT: stages/ directory not found"}))
        else:
            print("MISSING_INPUT: stages/ directory not found", file=sys.stderr)
        return 1

    stage_dirs = sorted(p for p in stages_dir.iterdir() if p.is_dir())
    rows = []
    for stage in stage_dirs:
        latest = _latest_output_file(stage / "output")
        if latest is None:
            rows.append({
                "stage": stage.name,
                "latest_output": None,
                "status": "MISSING",
                "reasons": [],
                "next_action": f"Run {stage.name} and review output/",
            })
            continue
        ok, reasons = validate_output_file(latest)
        rel = str(latest.relative_to(root))
        rows.append({
            "stage": stage.name,
            "latest_output": rel,
            "status": "PASS" if ok else "FAIL",
            "reasons": reasons,
            "next_action": f"Review {rel} and approve next stage" if ok else f"Fix {rel} before advancing",
        })

    if as_json:
        print(json.dumps({"tool": "check_gate", "cmd": "status", "stages": rows}))
        return 0

    print("Stage | Latest Output File | Check Status | Next Human Action Needed")
    print("--- | --- | --- | ---")
    for r in rows:
        latest_col = r["latest_output"] or "(none)"
        status_col = r["status"] if not r["reasons"] else f"{r['status']} ({'; '.join(r['reasons'])})"
        print(f"{r['stage']} | {latest_col} | {status_col} | {r['next_action']}")
    return 0


def cmd_check(target: str, as_json: bool = False) -> int:
    path = Path(target)
    if not path.is_absolute():
        path = WORKSPACE_ROOT / path
    ok, reasons = validate_output_file(path)
    if as_json:
        print(json.dumps({
            "tool": "check_gate",
            "cmd": "check",
            "target": str(path),
            "pass": ok,
            "reasons": reasons,
        }))
        return 0 if ok else 1
    if ok:
        print(f"PASS: {path}")
        return 0
    print(f"FAIL: {path} -> {'; '.join(reasons)}", file=sys.stderr)
    return 1


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="ONYX ICM hard-gate validator.")
    parser.add_argument("--json", action="store_true", help="Emit strict JSON to stdout")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="Audit all stages/*/output/ directories")
    p_check = sub.add_parser("check", help="Validate a stage output artifact")
    p_check.add_argument("target", help="Path to stage output file")

    args = parser.parse_args(argv)
    if args.cmd == "status":
        return cmd_status(WORKSPACE_ROOT, as_json=args.json)
    return cmd_check(args.target, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
