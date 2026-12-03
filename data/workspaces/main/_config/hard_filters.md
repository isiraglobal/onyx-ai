# Factory Rules: Hard Filters (`_config/hard_filters.md`)

Single source of truth for hard pass/fail filters. Populate project-specific thresholds via `setup/questionnaire.md`.

## Universal Hard Filters
1. **No Unsourced Claims**: Any claim lacking a file/URL citation fails `## Check`.
2. **No Mental Math**: Any financial, pricing, or count calculation not produced by `_tools/calc.py` or a verified script fails `## Check`.
3. **Fail Closed on Missing Inputs**: If any file in `## Inputs` is missing or empty, emit `MISSING_INPUT: <path>` and halt.
4. **Human Gate Between Stages**: Never auto-advance to Stage N+1 without human approval of Stage N `output/`.
