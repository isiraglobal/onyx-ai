# ONYX VPS Workflow Prompts (`skills/prompts.md`)

## A. `status` & Walk-Test Prompt
> Run `status` on the workspace (`python3 _tools/check_gate.py status`). Scan only `AGENTS.md`, `CONTEXT.md`, and each `stages/*/output/` directory.
> Report in a table: `Stage | Latest Output File | Check Status (PASS/FAIL/MISSING) | Next Human Action Needed`.
> Do not load L3 reference files unless a stage check failed. If you cannot determine status from the files alone, report which file is unclear.

## B. Ingest ReWIND Scrapes (`report.md` / `transcripts.md`) into ICM
> Read the latest ReWIND run folder (`transcripts.md` and `report.md`) as a **Stage 01 (`01-research`)** input.
> 1. Extract only verified facts, quotes, URLs, and OCR text—cite the exact Reel/post URL for every point.
> 2. Flag any unverified marketing claims vs. documented facts under `## Uncertainties`.
> 3. Write the structured brief to `stages/01-research/output/research_brief.md` and run `python3 _tools/check_gate.py check stages/01-research/output/research_brief.md`.
> 4. Stop and wait for human edits before Stage 02.

## C. Weekly Business Pipeline Prompt (e.g., CVS Toolkit / Newark Funnels / Marketplace)
> Execute **one stage only** (`stages/<NN-name>/CONTEXT.md`).
> 1. Read only the files/sections listed in `## Inputs`.
> 2. Run any deterministic `_tools/` scripts listed in `## Process`.
> 3. Write the exact artifact defined in `## Outputs`.
> 4. Evaluate every item in `## Check` (`PASS` / `FAIL`) via `_tools/check_gate.py`. If all pass, pause and ask for human approval before the next stage.
