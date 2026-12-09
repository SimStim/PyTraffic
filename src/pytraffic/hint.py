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

The solver is size independent: the _Solver class is parameterised by
the board size N and the exit row, and derives everything else from
them -- the strip pattern table (16 patterns for 6-cell strips, 22 for
7-cell, 29 for 8-cell), the packed layout (rows in the low N*bits
bits, columns above that) and the move tables.  The game itself plays
on the (N=6, exit row 2) geometry: its solver instance is checked
against the canonical gtrafficstrips table when it is created, and the
optional n/exit_row arguments of bestmove/findlevel default to it.
findlevel solves a random database entry for that geometry; other
geometries have no database and generate levels by certified sampling
instead.

There are no import side effects: nothing is printed, no files are
opened, and no search is performed before one of the entry points is
called.
"""

import random
import struct
from collections import deque

hint_enabled=1

# ---------------------------------------------------------------------------
# The canonical 6x6 strip table (doc/levels.htm, board.gtrafficstrips --
# it is the level file format itself).  The _Solver for the game
# geometry regenerates this table from its parameters and refuses to
# run if the two disagree.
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


class _Solver:
    """Exhaustive BFS solver for an N x N Rush Hour board.

    A position is one integer: the N row strips in the low N*bits bits
    (least significant strip first), the N column strips above them,
    `bits` bits each.  `bits` is the width of a strip number, i.e. 4
    for the 16 patterns of a 6-cell strip, 5 for the 22/29 patterns of
    7/8-cell strips.  Each strip pattern holds at most two cars: one
    of length 2 or 3, or two of length 2 (a truck never shares its
    strip with another car).

    The goal position has the red car -- by construction the unique
    horizontal car on the exit row -- at column N-2, and bestyoucando
    counts one move more than the distance to it (the final move by
    which the red car leaves the grid).

    Every move is reversible (a slide can always be slid back), so the
    move graph is undirected; the reverse sweeps in _bestmove_key rely
    on that.
    """

    def __init__(self,n,exit_row=None):
        if n<4:
            raise ValueError("boards smaller than 4x4 are not supported")
        if exit_row is None:
            exit_row=(n-1)//2
        if not 0<=exit_row<n:
            raise ValueError("exit row outside the board")
        self.n=n
        self.exit_row=exit_row
        # Strip pattern table in canonical order: empty, single
        # length-2 cars left to right, single length-3 cars, then the
        # pairs of length-2 cars.  For n=6 this is exactly
        # gtrafficstrips.
        patterns=[((0,0),(0,0))]
        for p in range(n-1):
            patterns.append(((p,2),(0,0)))
        for p in range(n-2):
            patterns.append(((p,3),(0,0)))
        for p1 in range(n-3):
            for p2 in range(p1+2,n-1):
                patterns.append(((p1,2),(p2,2)))
        if n==6 and exit_row==2 and tuple(patterns)!=gtrafficstrips:
            raise RuntimeError("the regenerated 6x6 strip table does "
                               "not match gtrafficstrips")
        self._patterns=patterns
        bits=(len(patterns)-1).bit_length()
        self._bits=bits
        self._patmask=(1<<bits)-1
        self._cell_mask=(1<<n)-1
        self._row_mask=(1<<(n*bits))-1
        self._row_shift=n*bits
        seg_to_nib={}
        for i,pattern in enumerate(patterns):
            real=tuple(s for s in pattern if s[1])
            seg_to_nib[real+((0,0),)*(2-len(real))]=i
        self._seg_to_nib=seg_to_nib
        # the goal strip: a single length-2 car at column n-2
        self._win_nib=seg_to_nib[((n-2,2),(0,0))]
        self._win_shift=bits*exit_row
        nib_cars=[]
        nib_mask=[]
        for pattern in patterns:
            cars=tuple(s for s in pattern if s[1])
            mask=0
            for pos,length in cars:
                mask |= ((1<<length)-1) << pos
            nib_cars.append(cars)
            nib_mask.append(mask)
        self._nib_cars=nib_cars
        self._nib_mask=nib_mask
        # Per strip bit positions in the packed key.
        self._shift=[bits*i for i in range(n)]+ \
                    [n*bits+bits*i for i in range(n)]
        self._clear=[~(self._patmask << s) for s in self._shift]
        # _slides[nibble] = tuple over its cars of
        #       (own_mask, left_options, right_options)
        # where the options are (sweep_mask, new_nibble) pairs, ordered
        # from the nearest target square to the farthest.  The swept
        # cells grow monotonically, so one "blocked" test can stop each
        # scan.  The tables only encode what is legal *within* the
        # strip; blocking by crossing traffic is checked at run time.
        slides=[]
        for nib in range(len(patterns)):
            percar=[]
            for pos,length in nib_cars[nib]:
                own=((1<<length)-1) << pos
                others=tuple(s for s in nib_cars[nib] if s!=(pos,length))
                lefts=[]
                for p in range(pos-1,-1,-1):
                    sweep=((1<<(pos-p))-1) << p
                    try:
                        newnib=self._encode_strip(others+((p,length),))
                    except KeyError:
                        break
                    lefts.append((sweep,newnib))
                rights=[]
                for p in range(pos+1,n-length+1):
                    sweep=((1<<(p-pos))-1) << (pos+length)
                    try:
                        newnib=self._encode_strip(others+((p,length),))
                    except KeyError:
                        break
                    rights.append((sweep,newnib))
                percar.append((own,tuple(lefts),tuple(rights)))
            slides.append(tuple(percar))
        self._slides=slides
        # Bit spread tables for the crossing traffic.
        # _spread_col[c][mask] spreads the occupancy mask of column c
        # into a row-major n**2 bit matrix (bit n*r+c), _spread_row[r]
        # [mask] spreads the mask of row r into a column-major matrix
        # (bit n*c+r).  N table lookups then yield all crossing masks
        # of one orientation at once.
        self._spread_col=[[sum(((v>>r)&1) << (n*r+c) for r in range(n))
                           for v in range(1<<n)] for c in range(n)]
        self._spread_row=[[sum(((v>>c)&1) << (n*c+r) for c in range(n))
                           for v in range(1<<n)] for r in range(n)]

    def _encode_strip(self,segments):
        """Strip number of a sorted, (0,0)-padded segment tuple."""
        real=tuple(sorted(s for s in segments if s[1]))
        return self._seg_to_nib[real+((0,0),)*(2-len(real))]

    def _successors(self,key):
        """All positions reachable from key in one move."""
        out=[]
        ap=out.append
        n=self.n
        bits=self._bits
        patmask=self._patmask
        cell_mask=self._cell_mask
        nib_mask=self._nib_mask
        slides=self._slides
        spread_col=self._spread_col
        spread_row=self._spread_row
        shift_tab=self._shift
        clear_tab=self._clear
        rownib=[]
        colnib=[]
        r=key & self._row_mask
        c=key >> self._row_shift
        for i in range(n):
            rownib.append(r & patmask)
            colnib.append(c & patmask)
            r=r >> bits
            c=c >> bits
        occrow=[nib_mask[v] for v in rownib]
        occcol=[nib_mask[v] for v in colnib]
        vrow=0
        for i in range(n):
            vrow |= spread_col[i][occcol[i]]
        hcol=0
        for i in range(n):
            hcol |= spread_row[i][occrow[i]]
        for si in range(n):
            full=occrow[si] | ((vrow >> (n*si)) & cell_mask)
            base=key & clear_tab[si]
            shift=shift_tab[si]
            for own,lefts,rights in slides[rownib[si]]:
                blocked=full & ~own
                for sweep,newnib in lefts:
                    if blocked & sweep:
                        break
                    ap(base | (newnib << shift))
                for sweep,newnib in rights:
                    if blocked & sweep:
                        break
                    ap(base | (newnib << shift))
        for ci in range(n):
            full=occcol[ci] | ((hcol >> (n*ci)) & cell_mask)
            base=key & clear_tab[n+ci]
            shift=shift_tab[n+ci]
            for own,lefts,rights in slides[colnib[ci]]:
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

    def _is_win(self,key):
        """True if the red car stands at the goal position."""
        return (key >> self._win_shift) & self._patmask == self._win_nib

    def _bestmove_key(self,key):
        """The position after the best move, as a key.

        The reachable component of key is walked once (recording each
        state's moves); the found goal states then seed a reverse sweep
        which stops as soon as key itself is reached -- at that moment
        all of its optimal successors carry distance dist(key)-1 and
        any one of them is a best move.  Returns None for an
        unsolvable position.
        """
        if self._is_win(key):
            raise ValueError("the red car is already out")
        succ_of={}
        seen={key}
        wins=[]
        frontier=[key]
        while frontier:
            nxt=[]
            for s in frontier:
                succ=tuple(self._successors(s))
                succ_of[s]=succ
                for t in succ:
                    if t not in seen:
                        seen.add(t)
                        if self._is_win(t):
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

    def _optimal_path(self,key):
        """A shortest sequence of positions from key to a goal state.

        Breadth first search with parent tracking, stopping at the
        first goal state; returns the list of positions from key to
        that goal (so index i is i moves away from key), or None when
        key cannot be solved.  Every suffix of a shortest path is
        itself a shortest path, which is what findlevel builds on.
        """
        if self._is_win(key):
            return [key]
        parent={key: None}
        frontier=[key]
        while frontier:
            nxt=[]
            for s in frontier:
                for t in self._successors(s):
                    if t not in parent:
                        parent[t]=s
                        if self._is_win(t):
                            path=[t]
                            while parent[path[-1]] is not None:
                                path.append(parent[path[-1]])
                            path.reverse()
                            return path
                        nxt.append(t)
            frontier=nxt
        return None

    def _first_goal_distance(self,key,limit):
        """Moves needed to reach the goal position from key.

        Returns None when that takes more than limit moves or is
        impossible.  A breadth limited search with an early exit at
        the first goal state, cheap enough for level generation.
        """
        if self._is_win(key):
            return 0
        seen={key}
        frontier=[key]
        d=0
        while frontier and d<limit:
            d=d+1
            nxt=[]
            for s in frontier:
                for t in self._successors(s):
                    if t not in seen:
                        seen.add(t)
                        if self._is_win(t):
                            return d
                        nxt.append(t)
            frontier=nxt
        return None

    # ------------------------------------------------------------------
    # Level generation.  The shipped database covers the game geometry
    # only; other geometries sample random positions and keep only
    # those whose exact difficulty a breadth first search certifies.
    # ------------------------------------------------------------------

    def _random_position(self,ncars,nblockers):
        """A random valid position with the red car, nblockers cars
        crossing the exit row ahead of it, and ncars further random
        cars.

        The red car is placed on the exit row (the only horizontal car
        allowed there), never at the goal column -- such a position is
        already won and useless as a level.  The blockers standing on
        the exit lane guarantee a minimum difficulty: every one of
        them has to move before the red car can reach the goal, so the
        goal is at least nblockers+1 moves away.  The remaining cars
        are dropped at random free spots; placements that would not
        fit the strip table (a truck sharing its row/column with
        another car) are simply skipped.  Returns a packed key, or
        None when hardly anything could be placed.
        """
        n=self.n
        exit_row=self.exit_row
        bits=self._bits
        occ=[[0]*n for i in range(n)]
        segments=[[] for i in range(2*n)]
        col=random.randrange(0,n-2)
        segments[exit_row]=[(col,2)]
        occ[exit_row][col]=1
        occ[exit_row][col+1]=1
        placed=0
        ahead=[c for c in range(col+2,n)]
        random.shuffle(ahead)
        for column in ahead[:nblockers]:
            length=3 if random.random()<0.5 else 2
            top=random.randrange(max(0,exit_row+1-length),exit_row+1)
            cells=[(top+i,column) for i in range(length)]
            free=1
            for cell in cells:
                if occ[cell[0]][cell[1]]:
                    free=0
                    break
            if not free:
                continue
            segments[n+column]=[(top,length)]
            for cell in cells:
                occ[cell[0]][cell[1]]=1
            placed=placed+1
        attempts=0
        while placed<ncars and attempts<4*ncars+8:
            attempts=attempts+1
            length=3 if random.random()<0.3 else 2
            if random.random()<0.5:
                row=random.randrange(n)
                if row==exit_row:
                    continue
                si=row
                pos=random.randrange(0,n-length+1)
                cells=[(row,pos+i) for i in range(length)]
            else:
                column=random.randrange(n)
                si=n+column
                pos=random.randrange(0,n-length+1)
                cells=[(pos+i,column) for i in range(length)]
            free=1
            for cell in cells:
                if occ[cell[0]][cell[1]]:
                    free=0
                    break
            if not free:
                continue
            newsegments=segments[si]+[(pos,length)]
            try:
                self._encode_strip(newsegments)
            except KeyError:
                continue
            segments[si]=newsegments
            for cell in cells:
                occ[cell[0]][cell[1]]=1
            placed=placed+1
        if placed==0:
            return None
        key=0
        for i in range(n):
            key |= self._encode_strip(segments[i]) << (bits*i)
            key |= self._encode_strip(segments[n+i]) << (n*bits+bits*i)
        return key

    # The difficulty of a random position grows with the number of cars
    # on it and with the number of blockers seeded on the exit lane
    # (which imposes the hard floor d >= nblockers+1).
    def _cars_guess(self,target):
        return max(1,min(4+target,(self.n*self.n-2)//2))

    def _findlevel_database(self,dmin,dmax):
        """A random level from the database, walked to the requested
        difficulty (see findlevel)."""
        data,first,nlevels=_levels()
        row_shift=self._row_shift
        while True:
            target=random.randrange(dmin,dmax+1)
            offset=first+8*random.randrange(nlevels)
            rows,cols=struct.unpack_from("<II",data,offset)
            path=self._optimal_path(rows | (cols << 24))
            if path is None:
                continue
            index=len(path)-1-target
            if index<1:
                continue
            key=path[index]
            return (target+1, key & self._row_mask, key >> row_shift)

    def _findlevel_random(self,dmin,dmax):
        """A random level of a geometry without a database.

        Every candidate draws a target from the band, seeds that many
        minus one blockers on the exit lane (each blocker forces at
        least one move) plus a heuristic number of random cars, and is
        kept when its certified difficulty lands inside the band; the
        car count is nudged up or down when candidates keep coming out
        too easy or too hard.
        """
        ncars=self._cars_guess((dmin+dmax)//2)
        maxcars=(self.n*self.n-2)//2
        row_shift=self._row_shift
        while True:
            target=random.randrange(dmin,dmax+1)
            key=self._random_position(ncars,min(target-1,self.n-2))
            if key is None:
                continue
            d=self._first_goal_distance(key,dmax)
            if d is not None and dmin<=d<=dmax:
                return (d+1, key & self._row_mask, key >> row_shift)
            if d is None or d>dmax:
                if ncars>1:
                    ncars=ncars-1
            else:
                if ncars<maxcars:
                    ncars=ncars+1

    def findlevel(self,start,end):
        """A random level with bestyoucando in [start,end).

        Returns (bestyoucando, rows, cols).  For the game geometry a
        random database entry is solved breadth first and the walk
        stops index = depth - target steps into its shortest solution,
        where target is drawn from the requested band; the stop needs
        exactly `target` moves from there, so bestyoucando = target + 1
        is certified, not guessed.
        """
        dmin=start-1
        dmax=end-2
        if dmax<dmin:
            raise ValueError("empty difficulty range")
        if self.n==6 and self.exit_row==2:
            return self._findlevel_database(dmin,dmax)
        return self._findlevel_random(dmin,dmax)

    def bestmove(self,packedboard):
        """The position after the best move, as a packed board.

        bestmove(packedboard) -> (rows, cols).  Raises ValueError when
        the red car is already out (there is nothing left to hint at)
        or when the position cannot be solved at all; the game never
        asks for either.
        """
        rows,cols=packedboard
        newkey=self._bestmove_key(rows | (cols << self._row_shift))
        if newkey is None:
            raise ValueError("this position cannot be solved")
        return (newkey & self._row_mask, newkey >> self._row_shift)


# The level database: every position in it needs 20 to 51 moves, so a
# walk of index = depth - target steps along a solution of a random
# entry ends at a position which needs exactly `target` moves (suffix
# optimality).  The database is read on first use, not at import time.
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


_default=_Solver(6,2)
_solvers={(6,2):_default}

def _solver_for(n,exit_row):
    if exit_row is None:
        exit_row=(n-1)//2
    solver=_solvers.get((n,exit_row))
    if solver is None:
        solver=_Solver(n,exit_row)
        _solvers[(n,exit_row)]=solver
    return solver


def bestmove(packedboard,n=6,exit_row=None):
    """The position after the best move, as a packed board.

    bestmove(packedboard) -> (rows, cols).  The optional n/exit_row
    arguments select the board geometry (default: the game's 6x6 board
    with the exit on row 2); the packed board must follow that
    geometry's layout.
    """
    return _solver_for(n,exit_row).bestmove(packedboard)


def findlevel(start,end,n=6,exit_row=None):
    """A random level with bestyoucando in [start,end).

    Returns (bestyoucando, rows, cols).  The optional n/exit_row
    arguments select the board geometry (default: the game's 6x6 board
    with the exit on row 2).
    """
    return _solver_for(n,exit_row).findlevel(start,end)


def last_error():
    return ''
