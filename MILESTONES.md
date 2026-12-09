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
| M3 | sound → pygame.mixer | ✅ done | same session as M2 (pygame warm, per PLAN.md) | `sdl_mixer.py`+`music.py` (and the circular import) deleted; `sound_server.load_bag` now inits `pygame.mixer` (44100 Hz, buffer 4096) after quitting pygame's auto-init, keeping `init_supported()`/`is_supported()` probing and the `mixer.Sound`/`mixer.music` attribute contract for `sound_cache`/`music_server` untouched; `sound_data` driver list modernized for SDL2 (Default/PulseAudio/Alsa/OSS(dsp); Arsd/Esd daemons dropped, stale saved values degrade to Default); `Ranger_Song.s3m` converted to OGG via ffmpeg+libopenmpt (4:30, libvorbis) shipped in `music/`, original `.s3m`+COPYRIGHT moved to `docs/music/` for provenance, `config.db` playlist updated; fixed latent bug: `SoundServer.__last_error` only existed on the failure path so `last_error()` raised AttributeError whenever sound *worked*. Gate: headless (SDL dummy audio) — sound_works=1, theme horn/engine/applause clips load+play, extension probing caches `.ogg`=True, MusicServer auto-plays the default playlist on boot and stops on command, sound output save/load round trip, applause plays on the win path; M2 smoke/interact/frames suites still green |
| M4 | pure-Python hint solver | ✅ done | this session (per PLAN.md) | `hint.py` rewritten as a self-contained BFS solver (no `_hint` C extension, no import side effects): `bestmove` = full component walk + reverse sweep from the goal states with early exit; `findlevel` = walk a random `ttraffic.levels` entry's optimal solution to depth depth−target, so every generated Trivial/Easy level has an exactly certified difficulty (suffix optimality). Solver conventions *proven* against the shipped database: a move slides one car any number of squares, the goal is the red car at [2,4,1,2], and bestyoucando counts the final exit move (bands 21..52 ⇔ 20..51 moves; reproduces all 32 difficulty bands exactly, hardest level = 51). `game.py`: dead `hint_enabled` warning + branches removed, `hint()` now no-ops once the red car is out (closed the Alt+I-after-win crash hole). Gate: successor sets identical to a car-level brute force (372 positions), 192 DB levels across all bands match d=20+band, 3206 bestmove calls all legal+optimal, generated levels certified exactly (Trivial/Easy histograms cover the full bands), headless game smoke: hint-solved Trivial+Easy optimally, demo mode won 2 Intermediate levels unattended, save/load round trip. bestmove ~45 ms median (~1 s worst on the largest components). Follow-up: solver made size-independent (`_Solver(N, exit_row)`, enumerated 16/22/29-pattern strip tables; 6x6 behaviour proven unchanged by differential test against the previous module) — see the M4 addendum in MIGRATION.md |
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
