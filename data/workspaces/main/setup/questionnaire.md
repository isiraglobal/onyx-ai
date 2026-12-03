# Setup Questionnaire (`setup/questionnaire.md`)

Run once per repeating business line (e.g., CVS weekly pipeline, Newark lead pipeline, Marketplace selling pipeline) and bake answers into `_config/voice_and_rules.md` and `_config/hard_filters.md`.

1. **Repeating Unit**: What is the single repeating job this workspace runs?
2. **Stage Pauses**: Where do you stop and review/edit between steps?
3. **Factory Constants**: What prices, margins, ICP criteria, or hard filters stay the same every run?
4. **Source Inputs**: Where do raw inputs land (e.g., ReWIND `transcripts.md` / `report.md`, CSVs, deal sheets)?
5. **Final Deliverable**: What exact file leaves the system at the end of Stage 03?
