# Stage 02 — Strategy (`stages/02-strategy/CONTEXT.md`)

## Inputs
| File & Section | Why |
| :--- | :--- |
| `_config/voice_and_rules.md` | QLA/HTC voice & zero-hallucination rules |
| `_config/hard_filters.md` | Universal & business-line pass/fail filters |
| `stages/01-research/output/research_brief.md` | Human-approved Stage 01 research output |
| `stages/02-strategy/references/qla_htc_rules.md` | Stage-specific QLA & HTC structuring rules |

## Process
1. Confirm `stages/01-research/output/research_brief.md` exists and passed Stage 01; otherwise output `MISSING_INPUT` and halt.
2. Apply QLA (acquisition/OPM/Board) or HTC (Doctor frame/disqualification) per `_config/voice_and_rules.md`.
3. Route any financial or margin math to `_tools/calc.py`.
4. Document any gaps or assumptions under `## Uncertainties`.
5. Run `python3 _tools/check_gate.py check stages/02-strategy/output/strategy_brief.md`.

## Outputs
- `stages/02-strategy/output/strategy_brief.md` (decision-ready strategy brief with citations and `## Uncertainties`).

## Check
- [ ] Grounded strictly in Stage 01 `research_brief.md` and `_config/` rules.
- [ ] All numbers computed via `_tools/calc.py` or cited from Stage 01.
- [ ] `_tools/check_gate.py check` exits `0` (`PASS`).
- [ ] Paused for human review before Stage 03.
