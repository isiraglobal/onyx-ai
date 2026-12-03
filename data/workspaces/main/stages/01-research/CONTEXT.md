# Stage 01 — Research (`stages/01-research/CONTEXT.md`)

## Inputs
| File & Section | Why |
| :--- | :--- |
| `_config/voice_and_rules.md` | Grounding & citation rules |
| `stages/01-research/references/rewind_ingest_rules.md` | Rules for extracting verified facts, quotes, URLs |
| `shared/` (latest ReWIND `transcripts.md` and `report.md`) | Raw source data for research brief |

## Process
1. Verify required ReWIND `transcripts.md` and `report.md` exist; if missing, output `MISSING_INPUT: <path>` and halt.
2. Extract only verified facts, quotes, URLs, and OCR text—cite the exact Reel/post URL or file path for every point.
3. Offload any counts or numbers to `_tools/calc.py`.
4. Separate unverified marketing claims from documented facts under `## Uncertainties`.
5. Run `python3 _tools/check_gate.py check stages/01-research/output/research_brief.md`.

## Outputs
- `stages/01-research/output/research_brief.md` (structured markdown brief with citations and `## Uncertainties`).

## Check
- [ ] Every claim cites a file path or exact Reel/post URL.
- [ ] `## Uncertainties` section is present and explicit.
- [ ] `_tools/check_gate.py check` exits `0` (`PASS`).
- [ ] Paused for human review before Stage 02.
