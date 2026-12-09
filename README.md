# PyTraffic

PyTraffic is a Python version of the board game Rush Hour created by
Binary Arts Corporation. The goal is to remove the red car out of the
grid through the slot on the right. To do this you have to slide the
other cars out of the way.

PyTraffic comes with about 19.000 puzzles ranging from intermediate to
expert.

Originally written by Michel Van den Bergh (2001-2005), GPL v2+.

## Status

The Python 2 -> 3 port (M1), the pygame UI rewrite (M2), the
pygame.mixer sound rewrite (M3) and the pure-Python hint solver (M4)
are done: the game runs on Python 3 with pygame(-ce), is fully
playable with sound and music (the original S3M track is shipped as
OGG), all six original themes, working hints and demo mode, and
on-the-fly generated Trivial/Easy levels with exactly certified
difficulty. See [MILESTONES.md](MILESTONES.md) for the tracker; the
game is started with `python -m pytraffic` (a polished installed
launcher is M5 scope).
