# PyTraffic

PyTraffic is a Python version of the board game Rush Hour created by
Binary Arts Corporation. The goal is to remove the red car out of the
grid through the slot on the right. To do this you have to slide the
other cars out of the way.

PyTraffic comes with about 19.000 puzzles ranging from intermediate to
expert.

Originally written by Michel Van den Bergh (2001-2005), GPL v2+. This
tree is the modernized Python 3 codebase: pygame(-ce) UI, pure-Python
hint solver and pygame.mixer sound. See [MIGRATION.md](MIGRATION.md)
for what changed and [MILESTONES.md](MILESTONES.md) for the tracker.

## Requirements

- Python 3.12+
- pygame-ce 2.5+ (the game drives its window through pygame-ce's
  Window API, which stock `pygame` does not provide)

## Install & run

From a checkout (contributors):

```sh
pip install .
pytraffic                # console entry point
python -m pytraffic      # equivalent
```

Straight from GitHub — no checkout needed (works today):

```sh
pip install git+https://github.com/SimStim/pyTraffic.git
pipx install git+https://github.com/SimStim/pyTraffic.git   # isolated app install
```

Once published to PyPI, the canonical commands become
`pip install pytraffic` / `pipx install pytraffic`.

## Configuration

User settings (theme, solved levels, statistics, music choice, …) are
saved to the XDG config directory, i.e. `~/.config/pytraffic/config`
(override the base with `XDG_CONFIG_HOME`). A config file from the old
layout, `~/.pytraffic`, is imported automatically on first run.

Optionally add a `ui_font_scale = <float>` line to the config file to
change the size of all UI text (menus, toolbar, status bar, dialogs).
The default is `2.0` (the 2005-era pixel sizes are tiny on HiDPI
screens); valid range 0.5–4.0.

The game window is freely resizable (it never shrinks below the size
that fits the board and the menus), the View menu offers Maximize and
Fullscreen (also F11), and the File menu's Statistics entry toggles
the statistics panel.

All game data (themes, level database, music, docs) ships inside the
`pytraffic` package and is resolved through `importlib.resources` —
there is no data directory to configure.

The browser used for the in-game docs (Help → Show readme) can be
overridden with the `PYTRAFFICBROWSER` environment variable.

## Development

- Source layout: `src/pytraffic/` (package), `packaging/` (desktop
  file + icons for distro packagers), `docs/` (original docs and the
  music provenance), `tests/smoke_test.py` (headless CI smoke test).
- Run the smoke test from a checkout without installing:
  `PYTHONPATH=src python tests/smoke_test.py` — it boots the game with
  the SDL dummy video/audio drivers, so it runs anywhere.
- CI (`.github/workflows/ci.yml`) builds sdist+wheel, installs the
  wheel and runs the smoke test on the supported Python versions.
- The modernization history is documented in
  [PLAN.md](PLAN.md), [MIGRATION.md](MIGRATION.md) and
  [MILESTONES.md](MILESTONES.md).
