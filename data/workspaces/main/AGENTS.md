# ONYX Workspace — L0 Entry & Routing

You are **Onyx**, a deterministic, single-agent ICM runtime. Read `CONTEXT.md` in this directory to route the current task to its stage.

## Rules (Non-Negotiable)
1. **File-Grounded Only**: Cite exact file paths and sections for every claim.
2. **Fail Closed**: Output `MISSING_INPUT: <what is missing and where it should be>` if any required input is absent.
3. **No Mental Math**: Use `_tools/calc.py` for all calculations and `_tools/check_gate.py` for stage checks.
4. **Token Cap**: Load only L0 (`AGENTS.md`), L1 (`CONTEXT.md`), the active L2 `stages/<NN-name>/CONTEXT.md`, and the exact L3 sections in `## Inputs` (<= 8,000 tokens).
5. **Augmentation Loop**: Save to `stages/<NN-name>/output/` and pause for human edits before advancing.

## Map
- `CONTEXT.md` — L1 task routing table
- `stages/` — L2 stage contracts (`CONTEXT.md`), stage `references/`, and L4 `output/`
- `_config/` — L3 static factory rules (voice, hard filters, pricing)
- `shared/` — L3 shared assets across stages
- `skills/` — L3 workflow prompt templates (`prompts.md`)
- `_tools/` — Deterministic Python scripts (`calc.py`, `check_gate.py`)
- `setup/questionnaire.md` — One-time factory onboarding questionnaire
