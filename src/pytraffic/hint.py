## PyTraffic -- A python simulation of the game Rush Hour invented by
## Nob Yoshigahara and commercialized by Binary Arts Corporation.
##
## Copyright (C) 2001-2005 Michel Van den Bergh <michel.vandenbergh@uhasselt.be>
##
## This program is free software; you can redistribute it and/or modify
## it under the terms of the GNU General Public License as published by
## the Free Software Foundation; either version 2 of the License, or
## (at your option) any later version.
##
## This program is distributed in the hope that it will be useful,
## but WITHOUT ANY WARRANTY; without even the implied warranty of
## MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
## GNU General Public License for more details.
##
## You should have received a copy of the GNU General Public License
## along with this program; see the file COPYING.
## If not, write to the Free Software Foundation, Inc.,
## 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.
##

"""Pure-Python replacement for the old _hint C extension (milestone M4).

The original hint.py was a thin wrapper around a SWIG-bound C
extension, which was dropped with the Python 2 codebase.  This module
reimplements both of its entry points with the same semantics:

    bestmove(packedboard)  -> (rows, cols) of the position after the
                              best move
    findlevel(start, end)  -> (bestyoucando, rows, cols) of a random
                              level with bestyoucando in [start, end)
    hint_enabled           -> always 1 now (there is nothing left that
                              could fail to load)
    last_error()           -> '' (kept for API compatibility)

The conventions were verified against the shipped ttraffic.levels
database, which encodes the exact output of the old solver's
generator:

  * a move slides one car any number of squares (the classic Rush Hour
    metric -- the game counts a dragged slide as one move the same
    way);
  * the goal position is the red car at [2,4,1,2]; by construction the
    red car is the unique horizontal car on row 2, the exit row;
  * bestyoucando counts one move more than the number of moves needed
    to reach the goal position, i.e. it includes the move by which the
    red car finally leaves the grid.  This is exactly how the level
    database's directory is organised (bands 21..52 for positions
    needing 20..51 moves) and why the game displays
    "moves/bestyoucando-1".

There are no import side effects: nothing is printed, no files are
opened, and no search is performed before one of the entry points is
called.
"""

import random
import struct
from collections import deque

hint_enabled=1

# ---------------------------------------------------------------------------
# Board encoding.
#
# A packed board is a pair (rows, cols) of 24 bit integers, six 4 bit
# strip numbers each.  Strips 0-5 encode the horizontal cars of rows
# 0-5, strips 6-11 the vertical cars of columns 0-5 (a car crossing a
# row is recorded in its column's strip only).  The table below must
# stay identical to board.gtrafficstrips and to the table in
# doc/levels.htm -- it is the level file format itself.
#
# Internally a position is handled as a single integer,
# rows | cols << 24.
# ---------------------------------------------------------------------------

gtrafficstrips= (
  ( (0, 0), (0, 0) ),
  ( (0, 2), (0, 0) ),
  ( (1, 2), (0, 0) ),
  ( (2, 2), (0, 0) ),
  ( (3, 2), (0, 0) ),
  ( (4, 2), (0, 0) ),
  ( (0, 3), (0, 0) ),
  ( (1, 3), (0, 0) ),
  ( (2, 3), (0, 0) ),
  ( (3, 3), (0, 0) ),
  ( (0, 2), (2, 2) ),
  ( (0, 2), (3, 2) ),
  ( (0, 2), (4, 2) ),
  ( (1, 2), (3, 2) ),
  ( (1, 2), (4, 2) ),
  ( (2, 2), (4, 2) )
)

_ROW_MASK=0xFFFFFF

# strip number of a sorted, (0,0)-padded tuple of (position,length)
# segments
_SEG_TO_NIB={}
for _i,_strip in enumerate(gtrafficstrips):
    _real=tuple(s for s in _strip if s[1])
    _SEG_TO_NIB[_real+((0, 0),)*(2-len(_real))]=_i
del _i,_strip,_real

def _encode_strip(segments):
    real=tuple(sorted(s for s in segments if s[1]))
    return _SEG_TO_NIB[real+((0, 0),)*(2-len(real))]

_NIB_CARS=[]      # nibble -> tuple of (position, length) of its cars
_NIB_MASK=[]      # nibble -> 6 bit mask of the cells its cars cover
for _strip in gtrafficstrips:
    _cars=tuple(s for s in _strip if s[1])
    _mask=0
    for _pos,_len in _cars:
        _mask |= ((1<<_len)-1) << _pos
    _NIB_CARS.append(_cars)
    _NIB_MASK.append(_mask)
del _strip,_cars,_mask,_pos,_len

# Per strip bit positions in the packed key.
_SHIFT=[(4*i if i<6 else 24+4*(i-6)) for i in range(12)]
_CLEAR=[~(0xF << s) for s in _SHIFT]

# _SLIDES[nibble] = tuple over its cars of
#       (own_mask, left_options, right_options)
# where the options are (sweep_mask, new_nibble) pairs, ordered from
# the nearest target square to the farthest.  The swept cells grow
# monotonically, so one "blocked" test can stop each scan.  The tables
# only encode what is legal *within* the strip; blocking by crossing
# traffic is checked at run time.
_SLIDES=[]
for _strip in gtrafficstrips:
    _nib=_SEG_TO_NIB[_strip]
    _percar=[]
    for _pos,_len in _NIB_CARS[_nib]:
        _own=((1<<_len)-1) << _pos
        _others=tuple(s for s in _NIB_CARS[_nib] if s != (_pos,_len))
        _lefts=[]
        for _p in range(_pos-1,-1,-1):
            _sweep=((1<<(_pos-_p))-1) << _p
            try:
                _newnib=_encode_strip(_others+((_p,_len),))
            except KeyError:
                break
            _lefts.append((_sweep,_newnib))
        _rights=[]
        for _p in range(_pos+1,6-_len+1):
            _sweep=((1<<(_p-_pos))-1) << (_pos+_len)
            try:
                _newnib=_encode_strip(_others+((_p,_len),))
            except KeyError:
                break
            _rights.append((_sweep,_newnib))
        _percar.append((_own,tuple(_lefts),tuple(_rights)))
    _SLIDES.append(tuple(_percar))
del _strip,_nib,_percar,_pos,_len,_own,_others,_p,_sweep,_newnib,_lefts,_rights

# Bit spread tables for the crossing traffic.  _SPREAD_COL[c][mask]
# spreads the occupancy mask of column c into a row-major 36 bit
# matrix (bit 6*r+c), _SPREAD_ROW[r][mask] spreads the mask of row r
# into a column-major matrix (bit 6*c+r).  Six table lookups then
# yield all crossing masks of one orientation at once.
_SPREAD_COL=[[sum(((v>>r)&1) << (6*r+c) for r in range(6))
              for v in range(64)] for c in range(6)]
_SPREAD_ROW=[[sum(((v>>c)&1) << (6*c+r) for c in range(6))
              for v in range(64)] for r in range(6)]


def _successors(key):
    """All positions reachable from key in one move."""
    out=[]
    ap=out.append
    rownib=[]
    colnib=[]
    r=key & _ROW_MASK
    c=key >> 24
    for i in range(6):
        rownib.append(r & 0xF)
        colnib.append(c & 0xF)
        r=r >> 4
        c=c >> 4
    occrow=[_NIB_MASK[n] for n in rownib]
    occcol=[_NIB_MASK[n] for n in colnib]
    vrow=0
    for i in range(6):
        vrow |= _SPREAD_COL[i][occcol[i]]
    hcol=0
    for i in range(6):
        hcol |= _SPREAD_ROW[i][occrow[i]]
    for si in range(6):
        full=occrow[si] | ((vrow >> (6*si)) & 0x3F)
        base=key & _CLEAR[si]
        shift=_SHIFT[si]
        for own,lefts,rights in _SLIDES[rownib[si]]:
            blocked=full & ~own
            for sweep,newnib in lefts:
                if blocked & sweep:
                    break
                ap(base | (newnib << shift))
            for sweep,newnib in rights:
                if blocked & sweep:
                    break
                ap(base | (newnib << shift))
    for ci in range(6):
        full=occcol[ci] | ((hcol >> (6*ci)) & 0x3F)
        base=key & _CLEAR[6+ci]
        shift=_SHIFT[6+ci]
        for own,lefts,rights in _SLIDES[colnib[ci]]:
            blocked=full & ~own
            for sweep,newnib in lefts:
                if blocked & sweep:
                    break
                ap(base | (newnib << shift))
            for sweep,newnib in rights:
                if blocked & sweep:
                    break
                ap(base | (newnib << shift))
    return out


def _is_win(key):
    """True if the red car stands at [2,4,1,2] (row 2, strip number 5)."""
    return (key >> 8) & 0xF == 5


def _bestmove_key(key):
    """The position after the best move, as a key.

    The reachable component of key is walked once (recording each
    state's moves); the found goal states then seed a reverse sweep
    which stops as soon as key itself is reached -- at that moment all
    of its optimal successors carry distance dist(key)-1 and any one of
    them is a best move.  Returns None for an unsolvable position.
    """
    if _is_win(key):
        raise ValueError("the red car is already out")
    succ_of={}
    seen={key}
    wins=[]
    frontier=[key]
    while frontier:
        nxt=[]
        for s in frontier:
            succ=tuple(_successors(s))
            succ_of[s]=succ
            for t in succ:
                if t not in seen:
                    seen.add(t)
                    if _is_win(t):
                        wins.append(t)
                    nxt.append(t)
        frontier=nxt
    if not wins:
        return None
    dist={}
    queue=deque()
    for w in wins:
        dist[w]=0
        queue.append(w)
    while queue:
        s=queue.popleft()
        d1=dist[s]+1
        for t in succ_of[s]:
            if t not in dist:
                dist[t]=d1
                if t==key:
                    for u in succ_of[key]:
                        if dist.get(u)==d1-1:
                            return u
                    raise RuntimeError("internal error: no optimal move")
                queue.append(t)
    return None


def _optimal_path(key):
    """A shortest sequence of positions from key to a goal state.

    Breadth first search with parent tracking, stopping at the first
    goal state; returns the list of positions from key to that goal
    (so index i is i moves away from key), or None when key cannot be
    solved.  Every suffix of a shortest path is itself a shortest
    path, which is what findlevel builds on.
    """
    if _is_win(key):
        return [key]
    parent={key: None}
    frontier=[key]
    while frontier:
        nxt=[]
        for s in frontier:
            for t in _successors(s):
                if t not in parent:
                    parent[t]=s
                    if _is_win(t):
                        path=[t]
                        while parent[path[-1]] is not None:
                            path.append(parent[path[-1]])
                        path.reverse()
                        return path
                    nxt.append(t)
        frontier=nxt
    return None


# The level database: every position in it needs 20 to 51 moves, so a
# walk of index = depth - target steps along a solution of a random
# entry ends at a position which needs exactly `target` moves (suffix
# optimality).  That is how the Trivial and Easy levels are generated,
# and their exact difficulty comes for free.  The database is read on
# first use, not at import time.
_level_data=None

def _levels():
    """(data, offset of the first level, number of levels)."""
    global _level_data
    if _level_data is None:
        from . import misc
        with open(misc.normalize_path("ttraffic.levels"),"rb") as fp:
            data=fp.read()
        minmoves=struct.unpack_from("<I",data,0)[0]
        mostcomplex=struct.unpack_from("<I",data,4)[0]
        # directory: the two difficulty bounds plus one offset per
        # difficulty step (see doc/levels.htm)
        first=(mostcomplex-minmoves+4)*4
        _level_data=(data,first,(len(data)-first)//8)
    return _level_data


def findlevel(start,end):
    """A random level with bestyoucando in [start,end).

    Returns (bestyoucando, rows, cols).  A random database entry is
    solved breadth first and the walk stops index = depth - target
    steps into its shortest solution, where target is drawn from the
    requested band; the stop needs exactly `target` moves from there,
    so bestyoucando = target + 1 is certified, not guessed.
    """
    dmin=start-1
    dmax=end-2
    if dmax<dmin:
        raise ValueError("empty difficulty range")
    data,first,nlevels=_levels()
    while True:
        target=random.randrange(dmin,dmax+1)
        offset=first+8*random.randrange(nlevels)
        rows,cols=struct.unpack_from("<II",data,offset)
        path=_optimal_path(rows | (cols << 24))
        if path is None:
            continue
        index=len(path)-1-target
        if index<1:
            continue
        key=path[index]
        return (target+1, key & _ROW_MASK, key >> 24)


def bestmove(packedboard):
    """The position after the best move, as a packed board.

    bestmove(packedboard) -> (rows, cols).  Raises ValueError when the
    red car is already out (there is nothing left to hint at) or when
    the position cannot be solved at all; the game never asks for
    either.
    """
    rows,cols=packedboard
    newkey=_bestmove_key(rows | (cols << 24))
    if newkey is None:
        raise ValueError("this position cannot be solved")
    return (newkey & _ROW_MASK, newkey >> 24)


def last_error():
    return ''
