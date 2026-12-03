# Stage 03 — Execution (`stages/03-execution/CONTEXT.md`)

## Inputs
| File & Section | Why |
| :--- | :--- |
| `_config/voice_and_rules.md` | Final output tone & grounding rules |
| `_config/hard_filters.md` | Final pass/fail filters |
| `stages/02-strategy/output/strategy_brief.md` | Human-approved Stage 02 strategy output |
| `stages/03-execution/references/execution_rules.md` | Deliverable formatting & sign-off rules |

## Process
1. Confirm `stages/02-strategy/output/strategy_brief.md` exists and is human-approved; otherwise output `MISSING_INPUT` and halt.
2. Produce the final actionable deliverable (outreach script, deal memo, or pipeline artifact) strictly from Stage 02.
3. Verify all totals/prices with `_tools/calc.py`.
4. List any remaining open risks under `## Uncertainties`.
5. Run `python3 _tools/check_gate.py check stages/03-execution/output/deliverable.md`.

## Outputs
- `stages/03-execution/output/deliverable.md` (final human-editable deliverable).

## Check
- [ ] Every action, price, and claim traces to Stage 02 `strategy_brief.md` or `_config/`.
- [ ] `_tools/check_gate.py check` exits `0` (`PASS`).
- [ ] Human sign-off requested before external send/publish.
