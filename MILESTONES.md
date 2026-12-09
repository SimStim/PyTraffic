# Milestone Tracker

Status of the Python modernization. Any session resuming work MUST
read [PLAN.md](PLAN.md) and [MIGRATION.md](MIGRATION.md) first, then
update this file when a milestone completes.

| # | Milestone | Status | Session guidance | Notes / commits |
| --- | --- | --- | --- | --- |
| 0 | Repo init + RPM import | ✅ done | — | `59838cf`, `efcc4aa` |
| 0 | Restructure to package layout | ✅ done | — | `3cdd6c6` — snake_case files, data in package, config.db updated |
| 0 | Fix obvious flaws | ✅ done | — | `6d67883` — dead SimpleTestApp removed, TestApp → ThemeEngine, shared mutable default fixed |
| — | Plan + tracker documented | ✅ done | — | this commit |
| M1 | Python 3 syntax port | 🚀 in progress | current session OK (mechanical) | |
| M2 | pygame UI rewrite | ⬜ todo | **fresh session required** | |
| M3 | sound → pygame.mixer | ⬜ todo | after M2 (same or fresh session) | s3m→OGG conversion |
| M4 | pure-Python hint solver | ⬜ todo | fresh session; possible any time after M1 | |
| M5 | packaging & housekeeping | ⬜ todo | fresh session, last | pyproject, XDG config, CI smoke test |

## Session-hygiene rules

- A fresh session is needed when the codebase's **shape** changed
  (imports, structure, framework) — i.e. mandatory before M2,
  recommended for M4/M5.
- Within a session, re-read any file before editing if it was last
  touched before an intervening refactor.
- Each milestone lands as its own commit (or few), and this tracker is
  updated **in the same commit** as the milestone it closes.

## Resume protocol

1. `git log --oneline | head` — see where the last session stopped.
2. Read PLAN.md, MILESTONES.md, MIGRATION.md.
3. `python3 -m py_compile src/pytraffic/*.py` — M1 gate; after M2 the
   smoke test from M5 applies.
4. Pick the first ⬜ row, work it, update the table, commit, push.
