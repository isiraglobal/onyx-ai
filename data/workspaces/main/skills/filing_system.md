# ONYX Business Filing System & Folder Checklist

Grounded in `adeola4/business-filing-system` + ONYX ICM discipline. One folder per business; chat history is ephemeral, folders are permanent.

## Folder Layout
```
data/
  users/<user_id>.md              # Who is asking (role, allowed_workspaces, allowed_tools, voice)
  businesses/
    INDEX.md                      # Lightweight catalog of all business folders
    _template/                    # Blank business.md + out/ (copy this for new businesses)
    <business_id>/
      business.md                 # The model, why it works, unbendable rule, where, next job
      out/                        # Deliverables land here with plain filenames
  workspaces/<workspace_id>/
    CONTEXT.md                    # Active workspace task routing & rules
    _tools/INDEX.md               # Lazy tool catalog (<40 lines)
```

## Non-Negotiable Checklist (Every Request)
1. **Index First**: Read `data/businesses/INDEX.md` (for business tasks) or `CONTEXT.md` + `_tools/INDEX.md` (for workspace tasks) before acting.
2. **Read Before Acting**: Read `<business>/business.md` completely. Never improvise business facts, prices, or rules from memory or chat history.
3. **No Folder, No Guessing**: If `<business>` has no folder, scaffold it from `data/businesses/_template/` using `python3 data/workspaces/main/_tools/filing.py init <business_id> --execute` (or report `MISSING_INPUT:`).
4. **Write Deliverables to `out/`**: Save every deliverable to `<business>/out/<plain-filename>.md` (or stage `output/`) and report the exact file path in one line.
5. **Never Delete**: Never delete a file or folder unless the user names the exact path twice in two separate messages.
6. **Maintain the Index**: After adding or updating a business folder, run `python3 data/workspaces/main/_tools/filing.py index --execute` so `data/businesses/INDEX.md` stays accurate.
7. **Error Beats Invention**: `"Not found"` or `MISSING_INPUT:` is a valid answer; a guessed number is never valid.
