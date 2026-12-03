# L1 Task Routing (`CONTEXT.md`)

Route each incoming task to **exactly one** stage or command below. Do not load other stage folders.

| Command / Task Type | Target Path | Purpose |
| :--- | :--- | :--- |
| `status` | `python3 _tools/check_gate.py status` | Audit all `stages/*/output/` and report `PASS/FAIL/MISSING` |
| `setup` | `setup/questionnaire.md` | One-time interview to populate `_config/` factory files |
| Research / ReWIND ingest | `stages/01-research/CONTEXT.md` | Extract verified facts, quotes, URLs into `research_brief.md` |
| Strategy / QLA & HTC deal brief | `stages/02-strategy/CONTEXT.md` | Produce decision-ready strategy or deal/closing brief |
| Execution / Pipeline deliverable | `stages/03-execution/CONTEXT.md` | Generate final human-editable deliverable & pass `## Check` |
