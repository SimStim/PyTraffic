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
| M1 | Python 3 syntax port | ✅ done | this session (per PLAN.md) | `2to3`-class fixes via fissix + manual; imports → explicit relative with old-name aliases; `normalize_path` → package dir; `extra_path.py` deleted. Two real py3 bugs fixed: `ord()` on bytes indexing (level_file_parser), `randrange(0, x/8)` float (level_selector). Leading tabs expanded to spaces (py2 8-col rule) in 16 files. Gate: all 31 modules compile; import smoke: 14 fail on `gtk` (M2 scope), 2 on `_sdl_mixer` (M3 scope), rest clean; logic smoke (config/themes/levels/board/affine) passes |
| M2 | pygame UI rewrite | ✅ done | fresh session (per PLAN.md) | gtk canvas/sprites → pygame (`canvas`, `arena` drag+animation, `artwork` bugfixes, `smart_label`, `bottom_bar`, `game`, `main`, `__main__`); four glade dialogs + MessageDialogs → pygame overlays (`cond_message_box`, `statistics`, `music_chooser`+browser, About parsed from the .glade); new `widgets.py` (menubar w/ radio+check items in multi-column dropdowns, toolbar, buttons/entry/listbox, modal dialog base); `timer.py` → pure-Python scheduler (Timer/Idler/`timeout_add`) replacing gobject; `image_cache` → pygame surfaces; `music_server` de-gobjected (connect()/emit kept). Idle-blocking event loop (no busy 60 FPS loop). Extra py3 bug found & fixed: `offsetstotal` float division showed "17851.0" totals (py2 `/` floored). Gate: headless smoke — game boots, drag-move/undo/redo via real handlers, all 6 themes render with correct window sizes, menu-click theme switch, keyboard accelerators, animation settles on grid, save/load round trip, modal box interaction; rendered frames inspected for all themes + all dialogs |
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
