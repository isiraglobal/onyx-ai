#!/usr/bin/env python3
"""Deterministic Business Filing System CLI for ONYX (adeola4/business-filing-system).

Read-only (`list`) or `--dry-run` by default for mutating commands (`init`, `index`).
Pass `--execute` to write changes to disk and `--json` for strict JSON stdout.

Usage:
  python3 _tools/filing.py --json list
  python3 _tools/filing.py --json init 01-acme --name "Acme Corp" --execute
  python3 _tools/filing.py --json index --execute
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
from typing import Any, Dict, List, Optional

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
DEFAULT_BUSINESSES_ROOT = Path(__file__).resolve().parents[3] / "businesses"


def _extract_summary(business_md: Path) -> str:
    text = business_md.read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("**The model.**"):
            val = stripped.replace("**The model.**", "", 1).strip()
            if val and not val.startswith("How money comes in"):
                return val[:80]
        if stripped.startswith("**Name.**"):
            val = stripped.replace("**Name.**", "", 1).strip()
            if val:
                return val[:80]
    return "(draft)"


def scan_businesses(businesses_root: Path) -> List[Dict[str, Any]]:
    if not businesses_root.exists():
        return []
    rows: List[Dict[str, Any]] = []
    for entry in sorted(p for p in businesses_root.iterdir() if p.is_dir() and not p.name.startswith("_") and not p.name.startswith(".")):
        biz_md = entry / "business.md"
        out_dir = entry / "out"
        out_count = len([f for f in out_dir.iterdir() if f.is_file() and not f.name.startswith(".")]) if out_dir.is_dir() else 0
        rows.append({
            "business_id": entry.name,
            "path": f"businesses/{entry.name}",
            "status": "READY" if biz_md.is_file() else "MISSING_BUSINESS_MD",
            "out_files": out_count,
            "summary": _extract_summary(biz_md) if biz_md.is_file() else "Missing business.md",
        })
    return rows


def render_index(rows: List[Dict[str, Any]]) -> str:
    lines = [
        "# `businesses/INDEX.md` — Business Filing Index",
        "",
        "One folder per business. Read `<business>/business.md` before acting. Write deliverables to `<business>/out/`.",
        "",
        "| business_id | path | status | summary |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        lines.append(f"| `{r['business_id']}` | `{r['path']}` | {r['status']} | {r['summary']} |")
    return "\n".join(lines) + "\n"


def main(argv: Any = None, businesses_root: Optional[Path] = None) -> int:
    root = businesses_root or DEFAULT_BUSINESSES_ROOT
    parser = argparse.ArgumentParser(description="ONYX Business Filing System CLI.")
    parser.add_argument("--json", action="store_true", help="Emit strict JSON to stdout")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List all business folders and their status")

    p_init = sub.add_parser("init", help="Scaffold a new business folder from _template/")
    p_init.add_argument("business_id", help="Folder name, e.g. 01-acme")
    p_init.add_argument("--name", default="", help="Optional business name")
    p_init.add_argument("--execute", action="store_true", help="Create folder (default is dry-run)")

    p_idx = sub.add_parser("index", help="Regenerate businesses/INDEX.md")
    p_idx.add_argument("--execute", action="store_true", help="Write INDEX.md (default is dry-run)")

    args = parser.parse_args(argv)

    if args.cmd == "list":
        rows = scan_businesses(root)
        if args.json:
            print(json.dumps({"tool": "filing", "cmd": "list", "businesses": rows}))
        else:
            for r in rows:
                print(f"{r['business_id']} | {r['status']} | out={r['out_files']} | {r['summary']}")
        return 0

    if args.cmd == "init":
        if not _SAFE_ID_RE.match(args.business_id):
            err = f"Invalid business_id: {args.business_id!r}"
            print(json.dumps({"tool": "filing", "cmd": "init", "status": "BLOCKED", "error": err}) if args.json else err)
            return 1

        target = root / args.business_id
        template_dir = root / "_template"
        if target.exists():
            err = f"Business folder already exists: {target}"
            print(json.dumps({"tool": "filing", "cmd": "init", "status": "BLOCKED", "error": err}) if args.json else err)
            return 1
        if not template_dir.is_dir():
            err = f"MISSING_INPUT: Template folder not found at {template_dir}"
            print(json.dumps({"tool": "filing", "cmd": "init", "status": "BLOCKED", "error": err}) if args.json else err)
            return 1

        if not args.execute:
            out = {"tool": "filing", "cmd": "init", "mode": "dry_run", "status": "DRY_RUN_OK", "target": str(target), "executed": False}
            print(json.dumps(out) if args.json else f"DRY_RUN_OK: would create {target}")
            return 0

        shutil.copytree(template_dir, target)
        (target / "out").mkdir(exist_ok=True)
        if args.name:
            biz_md = target / "business.md"
            text = biz_md.read_text(encoding="utf-8").replace("**Name.**", f"**Name.** {args.name}", 1)
            biz_md.write_text(text, encoding="utf-8")

        rows = scan_businesses(root)
        (root / "INDEX.md").write_text(render_index(rows), encoding="utf-8")
        out = {"tool": "filing", "cmd": "init", "mode": "execute", "status": "EXECUTED", "target": str(target), "executed": True}
        print(json.dumps(out) if args.json else f"EXECUTED: created {target}")
        return 0

    if args.cmd == "index":
        rows = scan_businesses(root)
        rendered = render_index(rows)
        index_path = root / "INDEX.md"
        if not args.execute:
            out = {"tool": "filing", "cmd": "index", "mode": "dry_run", "status": "DRY_RUN_OK", "count": len(rows), "executed": False}
            print(json.dumps(out) if args.json else f"DRY_RUN_OK: {len(rows)} businesses indexed")
            return 0
        index_path.write_text(rendered, encoding="utf-8")
        out = {"tool": "filing", "cmd": "index", "mode": "execute", "status": "EXECUTED", "path": str(index_path), "count": len(rows), "executed": True}
        print(json.dumps(out) if args.json else f"EXECUTED: wrote {index_path} ({len(rows)} businesses)")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
