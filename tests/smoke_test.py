#!/usr/bin/env python3
# PyTraffic -- headless smoke test (the M5 CI gate).
#
#     python tests/smoke_test.py
#
# Works from a source checkout (PYTHONPATH=src is set up automatically)
# and from an installed package.  Covers the acceptance bar of the
# modernization milestones in miniature:
#
#   1. every module imports (M1);
#   2. the shipped level database parses and its directory is
#      consistent (M1);
#   3. the pure-Python solver solves a database level along a full
#      optimal solution and generates exactly certified Trivial/Easy
#      levels (M4);
#   4. the real game boots headless (SDL dummy video+audio), renders a
#      non-trivial frame, all six themes' data files resolve through
#      importlib.resources, a move+undo round trip works through the
#      real handlers, and the user config round-trips through the XDG
#      location (M2/M3/M5).
#
# No pytest dependency: the exit code is the verdict.

import os
import sys

# Headless: SDL never opens a window or audio device.  The browser
# override prevents the "I don't seem to know how to display html"
# modal at boot (a bare CI runner has no browser; `true` always exists
# on PATH, so can_display_html() succeeds).
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYTRAFFICBROWSER", "true")

# A source checkout works without installation.
_src=os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"src")
if os.path.isdir(_src):
    sys.path.insert(0,_src)

import random
import signal
import importlib
import pkgutil
import warnings

_failures=[]

def check(name,condition,detail=""):
    print("%-58s %s %s" % (name,"ok" if condition else "FAIL",detail))
    if not condition:
        _failures.append(name)

# A stuck modal dialog must fail the run, not hang CI.
if hasattr(signal,"alarm"):
    signal.alarm(300)

import pytraffic
from pytraffic import misc as Misc
from pytraffic import board as Board
from pytraffic import hint as Hint
from pytraffic import level_file_parser as LevelFileParser
from pytraffic import level_selector as LevelSelector
from pytraffic import property_bag as PropertyBag

random.seed(20051209)

# ------------------------------------------------------------- 1. imports

def test_imports():
    names=[]
    for mod in pkgutil.iter_modules(pytraffic.__path__):
        # importing __main__ would start the game
        if mod.name!="__main__":
            names.append("pytraffic."+mod.name)
    ok=True
    for name in sorted(names):
        try:
            importlib.import_module(name)
        except Exception as e:
            ok=False
            print("      import failed: %s (%r)" % (name,e))
    check("all %d modules import" % len(names),ok)

# ------------------------------------------------------ 2. level database

def test_level_database():
    lfp=LevelFileParser.LevelFileParser()
    check("directory bounds 21..52",
          lfp.minmovestosolution==21 and lfp.mostcomplexsolution==52)

    offsets=[lfp.directory[i] for i in sorted(lfp.directory)
             if i>=2 and i<=lfp.entriesindirectory+1]
    check("directory offsets strictly increasing",
          all(b>a for a,b in zip(offsets,offsets[1:])))

    size=os.path.getsize(Misc.normalize_path("ttraffic.levels"))
    levels=(size-4*(2+lfp.entriesindirectory))//8
    check("file size math: 18985 levels",levels==18985,"(%d)" % levels)

    selector=LevelSelector.LevelSelector()
    # the 52-move band's levels sit between its start offset and EOF
    size=os.path.getsize(Misc.normalize_path("ttraffic.levels"))
    band52=(size-selector.tooffset(52))//8
    check("offsetstotal covers all non-52 levels",
          selector.offsetstotal(21,52)==levels-band52,
          "(%d+%d)" % (selector.offsetstotal(21,52),band52))

    board=selector.getboard(offsets[0])
    ttrafficboard=board.getttrafficboard()
    red=[c for c in ttrafficboard
         if c[0]==2 and c[2]]  # unique horizontal car on row 2
    check("database level parses (red car on exit row)",
          len(red)==1 and len(ttrafficboard)>=2)
    return selector,offsets

# --------------------------------------------------------------- 3. solver

def _solve(board):
    """Play board to the goal with bestmove; return the move count."""
    moves=0
    while not board.redcarout():
        index,row,col=board.findbestmove()
        if not board.testlegality(index,row,col):
            return None
        board.domove(index,row,col)
        moves+=1
        if moves>1000:
            return None
    return moves

def test_solver(selector,offsets):
    # full optimal solution of a database level: the move count must
    # equal bestyoucando-1 (the solver counts the final exit move)
    offset,bestyoucando,board=selector.randomlevel(21,24,0)
    moves=_solve(board)
    check("database level solved optimally (%d moves)" % moves,
          moves==bestyoucando-1,
          "(bestyoucando=%d)" % bestyoucando)

    # generated levels must be exactly certified (M4); findlevel's
    # band is end-exclusive: bestyoucando in [start,end)
    for name,(b,e) in (("Trivial",(2,8)),("Easy",(8,21))):
        byc,rows,cols=Hint.findlevel(b,e)
        moves=_solve(Board.Board((rows,cols)))
        check("%s level certified (bestyoucando=%d, solved in %d)"
              % (name,byc,moves),
              moves==byc-1 and b<=byc<e)

# ----------------------------------------------------- 4. headless game UI

def test_game():
    import pygame
    import shutil
    import tempfile
    from pytraffic import game as Game
    from pytraffic import theme_engine as ThemeEngine
    from pytraffic import widgets

    # the test boots with the real user config (deliberate, see the
    # M5+ notes) and the game saves on exit: back up the config files
    # so the run leaves no test state behind -- e.g. the music path
    # would otherwise be saved pointing into this source tree, and the
    # user's next session would show it in the music dialog
    backup_dir=tempfile.mkdtemp(prefix="pytraffic-smoke-config-")
    for name in (Misc.default_configfile,Misc.backup_configfile):
        if os.path.isfile(name):
            shutil.copy2(name,backup_dir)

    game=Game.Game()

    # all theme data resolves through importlib.resources
    engine=game.theme_engine
    themes=engine.getavailable_themes()
    ok=len(themes)==6
    for theme in themes:
        engine.settheme(theme)
        for path in (engine.find_background("background"),
                     engine.find_car_image(1,0,"red")):
            if not os.path.exists(path):
                ok=False
                print("      missing data file for %s: %s" % (theme,path))
    engine.settheme(themes[0])
    game.arena.setupboard()
    game.updateGUI()
    check("all 6 themes' data files resolve",ok)

    # the theme-derived window fits the board
    w,h=game.window.get_size()
    check("window fits the board (%dx%d)" % (w,h),
          w>=Misc.jamwidth and h>=Misc.jamheight)

    # one offscreen frame with real content (not a flat fill)
    game.dirty=1
    game.redraw()
    surface=game.window
    colors=set()
    for x in range(0,surface.get_width(),13):
        for y in range(0,surface.get_height(),13):
            colors.add(tuple(surface.get_at((x,y)))[:3])
    check("frame renders (%d distinct colours)" % len(colors),
          len(colors)>=10)

    # a move and its undo through the real handlers.  Reset to a fresh
    # level first: the test boots with the real user config, so a
    # saved game (history, solved levels) would otherwise make these
    # checks stateful across runs.
    game.gamestate.levelselector.resetsolvedlevels(0,1<<30)
    game.gamestate.new()
    game.arena.setupboard()
    # getttrafficboard() returns the live list of car records: copy it
    before=[list(car) for car in game.gamestate.getttrafficboard()]
    index,row,col=game.gamestate.findbestmove()
    check("bestmove is legal",
          game.gamestate.testlegality(index,row,col))
    game.arena.domove(index,row,col)
    game.arena.carlist[index].move(row,col)
    check("move registered",
          game.gamestate.nrofmovestaken()==1 and
          game.gamestate.getttrafficboard()!=before)
    game.arena.undo()
    check("undo restores the position",
          game.gamestate.nrofmovestaken()==0 and
          game.gamestate.getttrafficboard()==before)

    # a full drag through the real event path whose button-up lands
    # OUTSIDE the board: the release must still drop the car
    # (regression guard for drags sticking after a lost button-up)
    origin=game.canvas_origin()
    car=None
    for candidate in game.arena.carlist:
        if candidate.horizontal and candidate.row==2:
            continue    # the red car: dragging it out ends the level
        top,bottom,left,right=game.gamestate.play_area(candidate.id)
        if (top!=bottom) or (left!=right):
            car=candidate
            break
    check("found a movable car for the drag test",car is not None)
    if car is not None:
        bbox=car.im.bbox
        pos=(origin[0]+bbox.x+bbox.width//2,
             origin[1]+bbox.y+bbox.height//2)
        # drag exactly one cell in a free direction, computed in world
        # coordinates (the DeLuxe3D transforms are non-uniform, so a
        # fixed pixel delta would not map to a full cell)
        top,bottom,left,right=game.gamestate.play_area(car.id)
        if car.horizontal:
            dx=+Misc.cellwidth if right>car.col else -Misc.cellwidth
            dy=0
        else:
            dx=0
            dy=+Misc.cellheight if bottom>car.row else -Misc.cellheight
# the canvas helpers speak canvas coordinates, the events window
# coordinates: convert through canvas_origin()
        wx,wy=game.arena.convert_to_world_coordinates(
            pos[0]-origin[0],pos[1]-origin[1])
        sx,sy=game.arena.convert_to_screen_coordinates(wx+dx,wy+dy)
        target=(origin[0]+int(sx),origin[1]+int(sy))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                             pos=pos,button=1))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION,
                                        pos=target,buttons=(1,0,0)))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP,
                                             pos=(2,2),button=1))
        game.pump()
        check("drag with off-board release drops the car",
              game.arena.selection is None and
              car.dragging==0 and
              game.gamestate.nrofmovestaken()==1)

    # a focus loss must abort any half-finished interaction
    game.menubar.open_item=game.menubar._top[0]
    for button in game.toolbar.buttons:
        button.pressed=True
    if pygame.WINDOWFOCUSLOST is not None:
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        game.pump()
        check("focus loss resets input state",
              game.menubar.open_item is None and
              game.arena.selection is None and
              not any(b.pressed for b in game.toolbar.buttons))
    else:
        game.reset_input()
        game.menubar.open_item=None
        check("reset_input clears stuck state",
              game.arena.selection is None)

    # the UI font scale is applied (default 2.0; at 1x the menu bar
    # would be ~18 px, at 2x ~28 px)
    check("ui font scale applied (%.1f)" % widgets.font_scale,
          widgets.font_scale>=2.0 and
          game.menubar.top_height()>=24)

    # the board sits on a white canvas border (the theme transforms
    # scale a world-space shift, so allow a small tolerance)
    border=game.arena.BORDER
    bbox=game.arena.background_id.get_bbox()
    check("canvas border around the board (%d px)" % border,
          bbox.x>=border-4 and bbox.y>=border-4 and
          game.arena.size[0]>=bbox.x+bbox.width+border-2 and
          game.arena.size[1]>=bbox.y+bbox.height+border-2,
          "(bbox=(%d,%d,%d,%d) size=%s)" % (bbox.x,bbox.y,bbox.width,
                                            bbox.height,game.arena.size))

    # the canvas centres when the window is larger than needed
    old_origin=game.canvas_origin()
    game._window.size=(game.window.get_width()+100,
                       game.window.get_height()+80)
    game.resize_window()
    new_origin=game.canvas_origin()
    check("canvas centres in a larger window",
          new_origin[0]>old_origin[0] and new_origin[1]>old_origin[1])

    # the window is created through the SDL2 Window API: a fullscreen
    # toggle (and any resize it triggers) must not emit pygame
    # warnings -- the legacy display layer had to re-create windows
    # ("re-creating window in toggle_fullscreen") and deprecated its
    # Window bridge ("Please use Window.get_surface ...")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        game.toggle_fullscreen()
        game.pump()
        game.toggle_fullscreen()
        game.pump()
    bad=[str(w.message) for w in caught
         if "re-creating window" in str(w.message) or
            "Please use Window.get_surface" in str(w.message)]
    check("fullscreen toggles emit no pygame warnings",not bad,
          "(%s)" % "; ".join(bad[:3]))

    # the settings dropdown fits into the window
    game.menubar.open_item=game.menubar.get_item('/Settings')
    game.dirty=1
    game.redraw()
    menu_bottom=game.menubar.menu_rect().bottom
    game.menubar.open_item=None
    check("settings dropdown fits the window",
          menu_bottom<=game.window.get_height())

    # ... and is split at the forced column break: difficulty and
    # warnings on the left, theme and sound/music on the right
    game.menubar.open_item=game.menubar.get_item('/Settings')
    columns=game.menubar._columns()
    game.menubar.open_item=None
    check("settings dropdown has two columns, second starts with Theme",
          len(columns)==2 and
          len(columns[0])>0 and len(columns[1])>0 and
          columns[1][0].label=="Theme")
    labels0=[c.label for c in columns[0]]
    labels1=[c.label for c in columns[1]]
    check("difficulty/warnings left, theme and sound right",
          "Warnings" in labels0 and "Intermediate" in labels0 and
          "Theme" not in labels0 and
          all(t in labels1 for t in themes) and
          "Sound" in labels1 and "Music" in labels1 and
          "Default" in labels1)

    # the radio/checkbox glyph must keep a uniform gap to its label in
    # every row, whatever the row's indent (the glyph used to stay at
    # the column edge while the label followed the indent, so deeper
    # rows showed a much wider gap)
    def glyph_label_metrics(label):
        """(glyph left edge, glyph-to-label gap) of a menu row,
        measured from the rendered Settings dropdown."""
        game.menubar.open_item=game.menubar.get_item('/Settings')
        game.dirty=1; game.redraw()
        mrect=game.menubar.menu_rect()
        x=mrect.x+2
        result=None
        for col in game.menubar._columns():
            colw=game.menubar._column_width(col)
            y=mrect.y+3
            for child in col:
                h=game.menubar._row_height(child)
                if child.label==label:
                    band=game.window.subsurface(
                        (x,y+1,colw-4,max(1,h-2)))
                    glyph_left=None; text_left=None
                    for px in range(band.get_width()):
                        dark=sum(1 for py in range(band.get_height())
                                 if sum(band.get_at((px,py))[:3])<384)
                        if dark==0:
                            continue
                        if glyph_left is None:
                            glyph_left=px
                        if px>=glyph_left+14 and dark>=4:
                            text_left=px
                            break
                    if glyph_left is not None and text_left is not None:
                        result=(glyph_left,text_left-glyph_left)
                y+=h
            x+=colw+8
        game.menubar.open_item=None
        return result
    g_check,d_check=glyph_label_metrics("Warnings")   # check box
    g_radio,d_radio=glyph_label_metrics("Blocks")     # radio button
    check("menu glyph columns align across rows",
          g_check is not None and g_check==g_radio,
          "(%s vs %s)" % (g_check,g_radio))
    check("radio/check glyph spacing is uniform",
          d_check is not None and d_radio is not None and
          abs(d_check-d_radio)<=1,
          "(%s px vs %s px)" % (d_check,d_radio))

    # radio and check items keep the menu open after a click (the user
    # sees the check mark move and can toggle several settings); plain
    # action items close it
    game.menubar.open_item=game.menubar.get_item('/Settings')
    snd=game.menubar.get_item('/Settings/Music')
    before=snd.get_active()
    game.menubar._activate(snd)
    check("toggling a check item keeps the menu open",
          game.menubar.open_item is not None and
          snd.get_active()!=before)
    game.menubar._activate(snd)             # toggle back
    theme_item=game.menubar.get_item('/Settings/Theme/'
                                     +game.theme_engine.gettheme())
    game.menubar._activate(theme_item)
    check("clicking a radio item keeps the menu open",
          game.menubar.open_item is not None and theme_item.get_active())
    stats_item=game.menubar.get_item('/File/Statistics')
    vis=game.statisticsdialog.visible
    game.menubar._activate(stats_item)
    check("activating an action item closes the menu",
          game.menubar.open_item is None and
          game.statisticsdialog.visible!=vis)
    game.statisticsdialog.hide()

    # an open menu survives the pointer leaving the window (only a
    # drag in progress is released)
    game.menubar.open_item=game.menubar.get_item('/File')
    if pygame.WINDOWLEAVE is not None:
        pygame.event.post(pygame.event.Event(pygame.WINDOWLEAVE))
        game.pump()
    check("menu stays open when the pointer leaves",
          game.menubar.open_item is not None)
    game.menubar.close()

    # the statistics panel opens, toggles and closes (its Close
    # button needs the UP event -- it used to never fire, leaving
    # the panel open forever and restoring it on every restart)
    game.statisticsdialog.hide()
    game.show_statistics()
    check("statistics opens",game.statisticsdialog.visible)
    game.pump()   # one frame: layout()/draw() positions the button
    button=game.statisticsdialog.close_button.rect
    center=(button.centerx,button.centery)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                         pos=center,button=1))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP,
                                         pos=center,button=1))
    game.pump()
    check("statistics closes via its Close button",
          not game.statisticsdialog.visible and
          not game.statisticsdialog.close_button.pressed)
    game.show_statistics()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN,
                                         key=pygame.K_ESCAPE,mod=0))
    game.pump()
    check("statistics closes via ESC",
          not game.statisticsdialog.visible)

    # dialog text layout (the play-testing backlog item): text must be
    # positioned with rendered-rect anchors and stack by get_linesize,
    # so nothing a dialog draws may reach into its button row, centred
    # lines must sit exactly on the dialog axis, and left-aligned
    # lines must clear the status icon
    import pytraffic.cond_message_box as CondMessageBox
    from pytraffic import music_chooser as MusicChooser
    class SpySurface(pygame.Surface):
        def __init__(self,size):
            pygame.Surface.__init__(self,size)
            self.blits=[]
        def blit(self,src,dst,area=None,special_flags=0):
            r=pygame.Surface.blit(self,src,dst,area,special_flags)
            self.blits.append(r)
            return r

    def dialog_blits(dialog):
        dialog.layout(game.window.get_size())
        spy=SpySurface(game.window.get_size())
        dialog.draw(spy)
        box=dialog.rect
        button_top=min(b.rect.top for b in dialog.buttons)
        title_bottom=box.y+dialog.title_height()
        blits=[r for r in spy.blits
               if r.top>=title_bottom and r.top<button_top]
        return box,button_top,blits

    about=Game.AboutDialog(getattr(game,"about_data",{}),
                           getattr(game,"about_version",""),
                           Misc.normalize_path("libglade/carNred64x64.png"))
    box,button_top,blits=dialog_blits(about)
    check("about dialog renders body text",len(blits)>=3)
    check("about text stays above the button row",
          max(r.bottom for r in blits)<=button_top)
    check("about text is centred on the dialog axis",
          all(r.centerx==box.centerx for r in blits if r.width>0))
    check("about text stays inside the dialog horizontally",
          all(r.left>=box.left and r.right<=box.right for r in blits))
    # the body lines are drawn last (the button labels start at or
    # below button_top and are filtered out); empty wrapped lines
    # render as zero-size surfaces but still advance the stack by
    # get_linesize, so pitch is checked in draw order
    body=about._about_lines(about.rect.w-40)
    line_h=about.small_font.get_linesize()
    rows=blits[-len(body):]
    check("about body matches the wrapped line count (%d lines)"
          % len(body),
          len(rows)==len(body) and
          all(r.width==0 or r.height==line_h for r in rows))
    check("about lines stack by get_linesize",
          len(rows)>=2 and
          all(b.top-a.top==line_h for a,b in zip(rows,rows[1:])))

    for message in ("Congratulations...you found the shortest possible "
                    "solution to this level!",
                    "You have selected no playable music.\n"
                    "Reverting to previous selection.\n\nNote: wav, ogg "
                    "and mod are usually supported. Because of license "
                    "issues it is often not possible to play mp3 files."):
        mbox=CondMessageBox.MessageBox(message,buttons=("OK","Cancel"))
        box,button_top,blits=dialog_blits(mbox)
        icon_size=mbox._icon_size()
        icons=[r for r in blits
               if r.width==icon_size and r.height==icon_size]
        lines=[r for r in blits
               if r.height==mbox.font_obj.get_linesize() and r.width>0]
        check("message box text stays above the button row (%d lines)"
              % len(lines),
              len(lines)>=1 and len(icons)==1 and
              max(r.bottom for r in blits)<=button_top)
        check("message box lines left-align clear of the icon",
              len({r.left for r in lines})==1 and
              not any(icons[0].colliderect(r) for r in lines))
        check("message box fits its text inside its max width",
              300<=box.width<=mbox.max_width and
              all(r.width<=box.w-mbox._text_inset() for r in lines) and
              all(r.left>=box.left and r.right<=box.right for r in blits))

    # the status icon scales with the font scale (at the larger scale
    # the glyph used to grow out of the fixed 32 px circle and was
    # clipped by it)
    icon=mbox._icon_surface()
    check("message box icon scales with the font scale",
          icon.get_width()==int(32*widgets.font_scale) and
          widgets.font(24,bold=True).render("i",True,(0,0,0)).get_height()
          <=icon.get_height(),
          "(icon %d px at scale %.1f)" % (icon.get_width(),
                                          widgets.font_scale))

    # Enter activates the default button, as the gtk dialogs did
    # (mirroring the has_default declarations in the glade files)
    mbox=CondMessageBox.MessageBox("Abandon the current level?",
                                   kind=CondMessageBox.QUESTION,
                                   buttons=("Yes","No"))
    mbox.layout(game.window.get_size())
    handled=mbox.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                               key=pygame.K_RETURN,mod=0))
    check("enter activates the affirmative button in a message box",
          handled and mbox.result==0 and not mbox.active)
    mbox=CondMessageBox.MessageBox("Just information",buttons=("OK",))
    mbox.layout(game.window.get_size())
    mbox.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                         key=pygame.K_ESCAPE,mod=0))
    check("escape still cancels a message box",
          mbox.result is False and not mbox.active)
    about_d=Game.AboutDialog(getattr(game,"about_data",{}),
                             getattr(game,"about_version",""),
                             Misc.normalize_path("libglade/carNred64x64.png"))
    about_d.layout(game.window.get_size())
    handled=about_d.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                                    key=pygame.K_RETURN,
                                                    mod=0))
    check("enter closes the about dialog",
          handled and about_d.result is True and not about_d.active)

    # the dialog body widgets receive events: in the M2 rewrite the
    # music dialog's entry/check boxes and the browser's list box
    # never got any (Dialog.handle_event only fed the buttons)
    mc=game.music_chooser
    mc.shuffle_button.set_active(False)
    dialog_blits(mc)              # positions the body widgets
    before=mc.shuffle_button.get_active()
    handled=mc.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                             pos=mc.shuffle_button.rect.center,button=1))
    check("music dialog check buttons receive clicks",
          handled and mc.shuffle_button.get_active()!=before)
    ok_calls=[]
    load_calls=[]
    real_ok=mc._ok
    real_load=game.music_server.load
    mc._ok=lambda *a: (ok_calls.append(1),real_ok(*a))
# the real load() must be stubbed: it starts an async scan whose
# empty-result warning would open a nested modal no test can answer
    game.music_server.load=lambda paths: load_calls.append(list(paths))
    try:
        mc.chosen_location.set_text("x")
        mc.chosen_location.focused=True
        mc.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                           key=pygame.K_RETURN,mod=0))
    finally:
        mc._ok=real_ok
        game.music_server.load=real_load
    check("enter in the music entry confirms exactly once",
          len(ok_calls)==1 and load_calls==[["x"]] and not mc.active)
    browser=MusicChooser.MusicBrowserDialog()
    browser.select_filename(Misc.normalize_path(""))
    browser.layout(game.window.get_size())
    handled=browser.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                             pos=(browser.listbox.rect.centerx,
                                  browser.listbox.rect.y+4),button=1))
    check("music browser list receives clicks",handled)
    handled=browser.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                                    key=pygame.K_RETURN,
                                                    mod=0))
    check("enter activates the default Select in the browser",handled)

    # dialogs must be re-usable: the music chooser is opened from the
    # menu any number of times and Browse opens the browser dialog
    # repeatedly (in the M2 rewrite a closed dialog stayed closed, and
    # only a restart recovered -- the reported "cannot be opened
    # again" bug)
    class _ClosedDialog:
        active=False
        result=None
    game.dirty=0
    game.run_modal(_ClosedDialog())
    check("opening a modal forces a repaint",game.dirty==1)
    mc.show()
    check("music chooser reopens",mc.active)
    mc.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                       key=pygame.K_ESCAPE,mod=0))
    check("music chooser closes again",not mc.active)
    mc.result="stale"     # run() must reset it: proves re-entry
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN,
                                         key=pygame.K_ESCAPE,mod=0))
    mc.run()
    check("music chooser reopens from run()",
          mc.result is False and not mc.active)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN,
                                         key=pygame.K_ESCAPE,mod=0))
    mc._browse()
    check("music browser closes via ESC",
          not mc.browser.active and mc.browser.result is False)
    mc.browser.result="stale"
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN,
                                         key=pygame.K_ESCAPE,mod=0))
    mc._browse()
    check("music browser reopens from Browse",
          mc.browser.result is False and not mc.browser.active)

    # the path entry is a real caret editor (arrows, insertion at the
    # caret, Backspace/Delete) -- it used to append at the end only,
    # which read as "not editable"
    e=mc.chosen_location
    e.set_text("abc"); e.focused=True
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_LEFT,mod=0))
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_LEFT,mod=0))
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_x,
                                      unicode="x",mod=0))
    check("entry inserts at the caret",e.text=="axbc" and e.caret==2)
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                      key=pygame.K_BACKSPACE,mod=0))
    check("entry backspace deletes before the caret",e.text=="abc")
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_DELETE,mod=0))
    check("entry delete removes the caret character",e.text=="ac")
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_END,mod=0))
    e.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_1,
                                      unicode="1",mod=0))
    check("entry typing continues at the caret",e.text=="ac1")

    # wrap_text must hard-break unbreakable words: the About dialog's
    # long URL used to be drawn 75 px outside the dialog box
    url="http://alpha.uhasselt.be/Research/Algebra/Members/pytraffic/"
    for width in (60,100,300,480):
        parts=widgets.wrap_text(url,widgets.font(14),width)
        check("wrap_text hard-breaks a long URL (w=%d)" % width,
              len(parts)>=2 and
              all(widgets.font(14).size(p)[0]<=width for p in parts) and
              "".join(parts)==url)

    game.music_chooser.chosen_location.set_text("/tmp")
    box,button_top,blits=dialog_blits(game.music_chooser)
    check("music chooser content stays above the button row",
          bool(blits) and max(r.bottom for r in blits)<=button_top)
    check("music chooser content stays inside the dialog horizontally",
          all(r.left>=box.left and r.right<=box.right for r in blits))

    # the browser's 380 px list used to hang 94 px outside its 300 px
    # dialog frame
    browser=MusicChooser.MusicBrowserDialog()
    browser.select_filename(Misc.normalize_path(""))
    box,button_top,blits=dialog_blits(browser)
    lb=browser.listbox.rect
    check("music browser list stays inside its dialog",
          lb.left>=box.left and lb.right<=box.right and
          lb.top>=box.y+browser.title_height() and lb.bottom<=button_top)

    game.statisticsdialog.visible=1
    game.statisticsdialog.layout(game.window.get_size())
    spy=SpySurface(game.window.get_size())
    game.statisticsdialog.draw(spy)
    cb=game.statisticsdialog.close_button.rect
    rows=[r for r in spy.blits if r.top>=game.statisticsdialog.rect.y
          and r.top<cb.top and r.width<game.statisticsdialog.rect.w]
    check("statistics rows stay above the Close button",
          bool(rows) and max(r.bottom for r in rows)<=cb.top)
    game.statisticsdialog.visible=0

    # re-solving a level shows the congratulations again: first solve
    # (wasted moves -> non-optimal), then restart and play the
    # optimum.  The 2005 original suppressed the messages on a
    # re-solve; the scoring must still happen exactly once.
    import pytraffic.cond_message_box as CondMessageBox
    shown=[]
    real_showinfo=CondMessageBox.showinfo
    CondMessageBox.showinfo=lambda message,window=None,disable=0: \
        shown.append(message)
    try:
        gs=game.gamestate
        gs.levelselector.resetsolvedlevels(0,1<<30)
        # a database level (Intermediate): generated Trivial/Easy
        # levels are never scored (dontinsert) by original design
        type_before=gs.type
        gs.type='Intermediate'
        gs.new()
        game.arena.setupboard()
        solved_before=gs.statistics[gs.type]['Solved']
        # waste two moves: slide any movable car out and back
        for i,car in enumerate(gs.getttrafficboard()):
            r0,c0,h,l=car
            top,bottom,left,right=gs.play_area(i)
            if h and right>c0: r,c=r0,c0+1; break
            if h and left<c0: r,c=r0,c0-1; break
            if (not h) and bottom>r0: r,c=r0+1,c0; break
            if (not h) and top<r0: r,c=r0-1,c0; break
        game.arena.domove(i,r,c)
        game.arena.carlist[i].move(r,c)
        game.arena.domove(i,r0,c0)
        game.arena.carlist[i].move(r0,c0)
        # then play optimally to the end (non-optimal total)
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("first (non-optimal) solve shows one message",
              len(shown)==1 and "shortest" not in shown[0])
        check("scoring counted the first solve once",
              gs.statistics[gs.type]['Solved']==solved_before+1)
        # re-solve: restart and play the optimal solution
        game.arena.restart()
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("re-solve shows the optimal-solution message",
              len(shown)==2 and "shortest" in shown[1],
              "(%d moves, optimum %d)" % (gs.nrofmovestaken(),
                                          gs.bestyoucando-1))
        check("scoring did not count the re-solve again",
              gs.statistics[gs.type]['Solved']==solved_before+1)
        check("the record keeps the best solve (%d)" %
              gs.solvedinnrofmoves,
              gs.solvedinnrofmoves==gs.nrofmovestaken())
        # a hint used in an abandoned attempt must not stick to a
        # replay: "First" starts a fresh attempt (the 2005 original
        # kept the counter, so the "try to do it all by yourself"
        # message never cleared after a reset -- reported after the
        # 2.5.4-3+epsilon release)
        gs.hint=1
        game.arena.restart()
        check("restart clears the hint counter",gs.hint==0)
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("a clean replay after a restart is congratulated",
              shown and "by yourself" not in shown[-1],
              "(%r)" % shown[-1][:60])
        gs.hint=1
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("a hinted solve still suggests doing it by yourself",
              shown and "by yourself" in shown[-1],
              "(%r)" % shown[-1][:60])
        # a hint used AFTER a win (win -> First -> hint -> replay) must
        # count too: youvewon survives the restart, and the 2005 code
        # skipped the increment in that state, so a hinted replay was
        # congratulated with "shortest possible solution" (reported
        # post-release)
        game.arena.restart()
        check("restart after a win re-enables the board",
              not gs.redcarout())
        game.hint()      # no confirmation dialog: the level is already won
        check("a hint after a win increments the counter",gs.hint==1)
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("a hinted replay after a win is not called 'shortest'",
              shown and "shortest" not in shown[-1]
              and "by yourself" in shown[-1],
              "(%r)" % shown[-1][:60])
        # the status cell keeps the colour earned by the latest solve
        # and must not flip when the board is reset (the hint counter
        # is zeroed by the reset, but the cell derives from its own
        # marker)
        check("the status cell shows the hinted solve in orange",
              game.finished.bg==pygame.Color("orange") and
              game.finished.get_text()==
              "Solved: %d" % gs.solvedinnrofmoves)
        game.arena.restart()
        check("a reset keeps the solved cell state",
              gs.solvedwithhints==1 and
              game.finished.bg==pygame.Color("orange"))
        for _ in range(1000):
            if gs.redcarout():
                break
            i,r,c=gs.findbestmove()
            game.arena.domove(i,r,c)
            game.arena.carlist[i].move(r,c)
        game.doredcarout()
        check("a clean re-solve turns the status cell green",
              gs.solvedwithhints==0 and
              game.finished.bg==pygame.Color("green"))
    finally:
        gs.type=type_before
        CondMessageBox.showinfo=real_showinfo

    # Help->Show readme and the sound doc must resolve to real files,
    # and the browser must receive the file URL as an argument: the
    # dead mozilla -remote protocol made the "running browser" test
    # spuriously succeed (wrapper scripts exit 0), launching firefox
    # with no document -- it just showed its start page
    import pytraffic.show_html as ShowHTML
    import tempfile
    import time
    for name in ("doc/readme.htm","doc/sound.htm"):
        check("%s ships with the package" % name,
              os.path.isfile(Misc.normalize_path(name)))
    tmpdir=tempfile.mkdtemp(prefix="pytraffic-smoke-")
    stub=os.path.join(tmpdir,"fake-browser")
    argsfile=os.path.join(tmpdir,"args")
    with open(stub,"w") as fh:
        fh.write("#!/bin/sh\nprintf '%%s\\n' \"$@\" >> \"%s\"\n" % argsfile)
    os.chmod(stub,0o755)
    os.environ["PYTRAFFICBROWSER"]=stub
    ShowHTML.init_showhtml()
    for name in ("doc/readme.htm","doc/sound.htm"):
        if os.path.exists(argsfile):
            os.unlink(argsfile)
        ShowHTML.showhtml(name)
        for _ in range(40):     # the stub runs detached; poll briefly
            if os.path.exists(argsfile):
                break
            time.sleep(0.05)
        args=[l for l in open(argsfile).read().split("\n") if l] \
             if os.path.exists(argsfile) else []
        expected="file://"+os.path.abspath(Misc.normalize_path(name))
        check("browser receives the %s file URL" % os.path.basename(name),
              args==[expected])
    os.environ["PYTRAFFICBROWSER"]="true"
    ShowHTML.init_showhtml()

    # user config round-trips through the XDG location
    game.quit()
    check("config dir is %s" % Misc.configdir,
          os.path.isdir(Misc.configdir))
    check("config file written",os.path.isfile(Misc.default_configfile))
    bag=PropertyBag.PropertyBag(configfile=Misc.default_configfile)
    bag.load(all=True)
    check("config reloads (current_theme=%r)" % bag.get("current_theme"),
          bag.get("current_theme") in themes)

    # restore the user config exactly as it was before the run
    for name in (Misc.default_configfile,Misc.backup_configfile):
        saved=os.path.join(backup_dir,os.path.basename(name))
        if os.path.isfile(saved):
            shutil.copy2(saved,name)
        elif os.path.isfile(name):
            os.unlink(name)

    pygame.quit()

def main():
    print("pytraffic %s from %s" % (pytraffic.__version__,
                                    os.path.dirname(pytraffic.__file__)))
    test_imports()
    selector,offsets=test_level_database()
    test_solver(selector,offsets)
    test_game()
    if _failures:
        print("\nFAILED: %s" % ", ".join(_failures))
        return 1
    print("\nAll checks passed.")
    return 0

if __name__=="__main__":
    sys.exit(main())
