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

## pygame rewrite (M2): the old gobject.GObject based timers are replaced
## by a small pure-Python scheduler.  Timers do not run on their own; the
## main loop (game.py, or a modal loop via widgets.run_modal) calls
## timer.pump() once per iteration, which
##
##   - fires "tick" on every running Timer whose interval has elapsed,
##   - fires "tick" on every running Idler (once per iteration),
##   - runs one-shot/repeating timeouts created with timeout_add()
##     (the callback keeps being rescheduled while it returns True --
##     the gobject.timeout_add convention used by Car.move_a_bit_inner).
##
## This keeps the render loop event-driven/idle-blocking: pump() returns
## the number of seconds until the next timer is due (None when nothing
## is scheduled), so the caller can block in pygame.time.wait() instead
## of burning CPU.

import time

_monotonic=time.monotonic


class _TimerBase:

    def __init__(self):
        self.event_handlers={}
        self.running=0

    def connect(self,event_type,function):
        if event_type not in self.event_handlers:
            self.event_handlers[event_type]=[function]
        else:
            self.event_handlers[event_type].append(function)

    def _fire(self):
        for handler in self.event_handlers.get("tick",[]):
            handler(self)

    def set_running(self,value):
        if value and not self.running:
            self._start()
        elif not value and self.running:
            self._stop()

    def get_running(self):
        return self.running


class Timer(_TimerBase):
    """Fires "tick" every `interval` milliseconds while running."""

    def __init__(self, interval=1000):
        _TimerBase.__init__(self)
        self.interval=interval
        self._next_due=0.0
        _scheduler.timers.append(self)

    def _start(self):
        self.running=1
        self._next_due=_monotonic()+self.interval/1000.0

    def _stop(self):
        self.running=0

    def _pump(self,now):
        # returns seconds until due, None when not running
        if not self.running:
            return None
        if now>=self._next_due:
            self._next_due=now+self.interval/1000.0
            self._fire()
            now=_monotonic()
            if now>=self._next_due:
                # fell badly behind (modal stalls): resync instead of
                # firing a burst of catch-up ticks
                self._next_due=now+self.interval/1000.0
        return max(0.0,self._next_due-now)


class Idler(_TimerBase):
    """Fires "tick" once per main-loop iteration while running."""

    def __init__(self):
        _TimerBase.__init__(self)
        _scheduler.idlers.append(self)

    def _start(self):
        self.running=1

    def _stop(self):
        self.running=0


class _Timeout:
    """Repeating/one-shot timeout with the gobject.timeout_add
    convention: the callback is rescheduled as long as it returns
    True (or a truthy value)."""

    def __init__(self,interval,function):
        self.interval=interval/1000.0
        self.function=function
        self._next_due=_monotonic()+self.interval
        _scheduler.timeouts.append(self)

    def cancel(self):
        try:
            _scheduler.timeouts.remove(self)
        except ValueError:
            pass

    def _pump(self,now):
        if now<self._next_due:
            return max(0.0,self._next_due-now)
        keep=self.function()
        if keep:
            self._next_due=_monotonic()+self.interval
            return self.interval
        # the chain ended: remove ourselves from the scheduler, or we
        # would be re-fired on every pump (zombie timer) and keep
        # scheduling new timeouts forever
        self.cancel()
        return None


def timeout_add(interval,function):
    """Schedule `function` every `interval` ms; stop when it returns
    False/None. Returns a handle with cancel()."""
    return _Timeout(interval,function)


class _Scheduler:

    def __init__(self):
        self.timers=[]
        self.idlers=[]
        self.timeouts=[]

    def pump(self):
        now=_monotonic()
        next_due=None
        for timeout in list(self.timeouts):
            due=timeout._pump(now)
            if due is not None and (next_due is None or due<next_due):
                next_due=due
            now=_monotonic()
        for timer in list(self.timers):
            due=timer._pump(now)
            if due is not None and (next_due is None or due<next_due):
                next_due=due
        for idler in list(self.idlers):
            if idler.running:
                idler._fire()
        return next_due


_scheduler=_Scheduler()


def pump():
    """Called once per main-loop iteration; returns seconds until the
    next timer event (None when idle)."""
    return _scheduler.pump()


def seconds_until_next_event():
    now=_monotonic()
    next_due=None
    for timeout in list(_scheduler.timeouts):
        due=max(0.0,timeout._next_due-now)
        if next_due is None or due<next_due:
            next_due=due
    for timer in list(_scheduler.timers):
        if timer.running:
            due=max(0.0,timer._next_due-now)
            if next_due is None or due<next_due:
                next_due=due
    return next_due


if __name__=='__main__':
    ticks=[]
    t=Timer(interval=100)
    t.connect("tick",lambda timer: ticks.append(1))
    t.set_running(1)
    start=time.monotonic()
    while time.monotonic()-start<0.55:
        pump()
        time.sleep(0.02)
    t.set_running(0)
    assert 3<=len(ticks)<=7, ticks
    to=timeout_add(50,lambda: False)   # one shot
    fired=[]
    def repeat():
        fired.append(1)
        return len(fired)<3
    to2=timeout_add(30,repeat)
    start=time.monotonic()
    while time.monotonic()-start<0.4:
        pump()
        time.sleep(0.01)
    assert len(fired)==3, fired
    assert len(ticks)>=3
    # finished timeout chains must leave the scheduler (regression:
    # dead timeouts used to stay in the list, were re-fired on every
    # pump and kept scheduling new timeouts)
    assert len(_scheduler.timeouts)==0, _scheduler.timeouts
    print("timer smoke test ok")
