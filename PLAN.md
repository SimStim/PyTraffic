# Modernization Plan (Python)

This plan covers the pure-Python modernization of PyTraffic only.
The Android/Kotlin application is a **separate future project** and
imposes **no constraints** on this plan (battery, APK size, package
layout, render-loop style are all free choices here).

Context for the decisions: [MIGRATION.md](MIGRATION.md) — layout,
path-resolution contract, rename map, fixed flaws.

## Locked decisions

| Topic | Decision |
| --- | --- |
| Desktop UI framework | pygame(-ce) — faithful sprite-canvas rewrite; GTK code is rewritten once, not ported |
| Hint solver | pure Python (replaces the `_hint.so` C extension) |
| Music | `.s3m` track converted to OGG (pygame wheels cannot play S3M); original stays in `docs/` |
| Android | full native Kotlin rewrite, separate project; this repo is the spec/reference, code bases are not kept in sync |
| Naming | modules snake_case (already done in restructure); classes keep original PascalCase names |
| Target runtime | Python 3.12+ (repo developed on 3.15) |

## Milestones

### M1 — Python 3 syntax port (no behavior change)

Scope:

- All `src/pytraffic/*.py`: `print` statements, old `except`/`raise`
  syntax, stdlib renames (`ConfigParser`→`configparser`,
  `urlparse`→`urllib.parse`, …), `map`/`filter` iterator traps
  (`list()` where sequences are required — e.g.
  `theme_engine.getavailable_themes()` sorts `dict.keys()` in place),
  `has_key`, `xrange`, `reduce`, etc.
- Intra-package imports: the old implicit top-level imports
  (`import Board`) cannot resolve on Python 3. Rewritten to explicit
  relative imports (`from . import board as Board`) so all use sites
  keep compiling under the old capital-letter names; normalization to
  modern idiom happens per-file in M2 as modules are touched.
- `misc.normalize_path()` resolves against the package directory
  (`Path(__file__).parent`) instead of `sys.argv[0]` — the documented
  path contract of the restructure.
- `extra_path.py` deleted (config-driven `sys.path` injection for the
  RPM-era C extensions; superseded by packaging).

Acceptance: every module byte-compiles under `python3 -m py_compile`;
the modules that do not transitively import GTK import cleanly.

### M2 — pygame UI rewrite

Scope: `canvas`, `artwork`, `smart_label`, `bottom_bar`, `game`
(menus/orchestration), the four libglade dialogs → pygame windows,
event loop, sprites, affine transforms. Reuses `affine_2d`,
`image_cache`, `theme_engine`, `sound_*`, `timer`.

Acceptance: game playable end to end with all six themes.

### M3 — Sound via pygame.mixer

Scope: replace `sdl_mixer.py`'s `_sdl_mixer.so` binding with
`pygame.mixer`/`pygame.mixer.music`; wire `sound_cache`, `sound_data`,
`sound_server`; ship converted OGG track.

### M4 — Pure-Python hint solver

Scope: BFS solver for the 6×6 Rush Hour board in Python; API parity
with the old `_hint` (`bestmove`, `findlevel`). Feature becomes
enabled again.

### M5 — Packaging & housekeeping

Scope: `pyproject.toml`, console entry point + `python -m pytraffic`,
`importlib.resources` for package data, user config to XDG
(`~/.config/pytraffic/`), README, headless CI smoke test (parse
levels, solve one board, one offscreen frame).

## Session hygiene (answer to "separate sessions?")

Not every milestone needs its own session — the rule is: **a fresh
session whenever the milestone changes the codebase's shape**, because
that is when an agent's memory of file contents starts contradicting
reality.

| Milestone | Session |
| --- | --- |
| M1 syntax port | current session is fine — mechanical edits, context is current |
| M2 pygame rewrite | **fresh session strongly recommended** — the largest change; GTK-era context becomes stale noise |
| M3 sound | same session as M2 if it flows (pygame is warm), otherwise fresh |
| M4 solver | fresh session (self-contained algorithm work; can run any time after M1) |
| M5 packaging | fresh session, last |

Any session, old or new, must start by reading this file,
[MILESTONES.md](MILESTONES.md) and [MIGRATION.md](MIGRATION.md) before
touching code.

## Risks / known traps

- Modules sharing their name with a class (`Board`, `Game`, `Canvas`,
  …): import rewrites cannot be blind search-and-replace — module
  reference vs. class instantiation must be disambiguated (the
  `from . import board as Board` alias strategy in M1 sidesteps this;
  M2 normalizes).
- `map()`/`filter()` laziness: iterate-twice bugs where old code
  assumed lists.
- `eval()`-parsed theme files (`transform`, `basepoints`): plain data,
  keep as-is.
- `.s3m` playback: pygame wheels lack S3M support → conversion (M3).
- 2005-era UI details (item-factory menus, glade dialogs) have no 1:1
  pygame equivalent — accept redesign (touch-friendly anyway later).
