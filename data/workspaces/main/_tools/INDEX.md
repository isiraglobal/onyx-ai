# `_tools/INDEX.md` — Lazy Tool Catalog

Read this file only when a task requires deterministic execution. Run `<path> --help` for arguments or pass `--json` for strict JSON `stdout`. All mutating tools default to `--dry-run` unless a `## Check` gate passes.

| tool_name | path | description |
| :--- | :--- | :--- |
| `calc` | `_tools/calc.py` | Deterministic arithmetic, sums, and gross margin math (`eval`, `sum`, `margin`). |
| `check_gate` | `_tools/check_gate.py` | ICM `stages/*/output/` status auditor and `## Check` artifact validator. |
| `gate_exec` | `_tools/gate_exec.py` | Dry-run-by-default execution guard; blocks mutations unless `--check-file` passes `check_gate`. |
| `filing` | `_tools/filing.py` | Business filing manager (`list`, `init`, `index`); scaffolds from `_template/` and updates `INDEX.md`. |
