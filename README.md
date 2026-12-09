# PyTraffic

PyTraffic is a Python version of the board game Rush Hour created by
Binary Arts Corporation. The goal is to remove the red car out of the
grid through the slot on the right. To do this you have to slide the
other cars out of the way.

PyTraffic comes with about 19.000 puzzles ranging from intermediate to
expert.

Originally written by Michel Van den Bergh (2001-2005), GPL v2+.

## Status

The Python 2 -> 3 port (M1) and the pygame UI rewrite (M2) are done:
the game runs on Python 3 with pygame(-ce), is fully playable, and
ships all six original themes. Sound/music still uses the old
`_sdl_mixer` C extension binding and is therefore disabled until M3
replaces it with `pygame.mixer`; the hint/demo features are disabled
until the pure-Python solver lands in M4. See
[MILESTONES.md](MILESTONES.md) for the tracker.
