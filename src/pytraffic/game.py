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

## pygame rewrite (M2).  The gtk item-factory menus, toolbar, glade
## dialogs and gtk main loop are replaced by the pygame widget kit
## (widgets.py) and the event loop below.  All the game logic --
## difficulty switching, demo mode, hints, easter egg, config
## save/load, GUI updates -- is ported unchanged from the original
## Game.py.
##
## The main loop is event-driven/idle-blocking: it sleeps between
## events until the next timer is due (at most 100 ms so window
## manager events keep flowing) instead of running a busy 60 FPS loop.

import pygame
import os, time
from . import property_bag as PropertyBag
from . import sound_data as SoundData, sound_server as SoundServer, \
     music_server as MusicServer
from . import arena as Arena, misc as Misc
from . import bottom_bar as BottomBar
from . import timer as Timer
from . import game_state as GameState
from . import cond_message_box as CondMessageBox
from . import statistics as Statistics
from . import artwork as ArtWork
from . import show_html as ShowHTML
from . import theme_engine as ThemeEngine
from . import music_chooser as MusicChooser
from . import widgets

import xml.etree.ElementTree as ElementTree

np=Misc.normalize_path

# SDL2 window-state events.  pygame-ce posts them as top-level event
# types (stock pygame nests them under WINDOWEVENT, which stays
# unhandled -- the project declares pygame-ce).
_WINDOW_REPAINT_EVENTS=tuple(filter(None,(
    getattr(pygame,"WINDOWEXPOSED",None),
    getattr(pygame,"WINDOWRESIZED",None),
    getattr(pygame,"WINDOWSIZECHANGED",None),
    getattr(pygame,"WINDOWRESTORED",None),
    getattr(pygame,"WINDOWSHOWN",None),
    getattr(pygame,"WINDOWFOCUSGAINED",None))))
_WINDOW_RESET_EVENTS=tuple(filter(None,(
    getattr(pygame,"WINDOWMINIMIZED",None),
    getattr(pygame,"WINDOWFOCUSLOST",None))))
_WINDOW_LEAVE_EVENT=getattr(pygame,"WINDOWLEAVE",None)
_WINDOW_CLOSE_EVENT=getattr(pygame,"WINDOWCLOSE",None)


class AboutDialog(widgets.Dialog):
    """The libglade AboutDialog.glade content, redrawn as a pygame
    dialog.  The texts are read from the original glade file so the
    dialog content has a single source."""

    def __init__(self,about_data,version_string,logo):
        widgets.Dialog.__init__(self,"About PyTraffic")
        self.data=about_data
        self.version_string=version_string
        try:
            self.logo=pygame.image.load(logo)
        except (pygame.error,OSError):
            self.logo=None
        self.add_button("Close",self._close,default=True)
# wide enough that the longest line (typically the website URL) fits
# on one body line with the 40 px side margins; capped so the box
# never dominates a small window -- layout() clamps to the screen and
# wrap_text() hard-breaks whatever still does not fit
        longest=max((self.small_font.size(line)[0]
                     for key in ("copyright","comments","website","authors")
                     for line in self.data.get(key,"").split("\n")),
                    default=0)
        self.rect.w=min(640,max(520,longest+44))

    def _close(self,button):
        self.close(True)

    def _about_lines(self,width):
        """The wrapped body lines, shared by content_height() and
        draw_content() so the dialog is sized to exactly what it
        draws."""
        lines=[]
        for key in ("copyright","comments","website","authors"):
            lines+=widgets.wrap_text(self.data.get(key,""),
                                     self.small_font,width)
        return lines

    def content_height(self,width):
# mirrors draw_content() exactly (same wrap width, same pitches),
# measured from below the title strip -- layout() adds that strip and
# the button band itself; the +6 bottom pad plus layout()'s 12 px
# separator keep the body clear of the buttons
        height=2
        if self.logo is not None:
            height+=self.logo.get_height()+8
        height+=self.font_obj.get_linesize()+10      # version line
        height+=len(self._about_lines(width-40))*\
                self.small_font.get_linesize()
        return height+6

    def draw_content(self,surface,box):
        y=box.y+self.title_height()+2
        cx=box.centerx
        if self.logo is not None:
            surface.blit(self.logo,
                         self.logo.get_rect(midtop=(cx,y)))
            y+=self.logo.get_height()+8
        title=self.font_obj.render("PyTraffic "+self.version_string,
                                   True,widgets.WIDGET_BLACK)
        surface.blit(title,title.get_rect(midtop=(cx,y)))
        y+=self.font_obj.get_linesize()+10
        for line in self._about_lines(box.w-40):
            text=self.small_font.render(line,True,widgets.WIDGET_BLACK)
            surface.blit(text,text.get_rect(midtop=(cx,y)))
            y+=self.small_font.get_linesize()


class Game:
    def __init__(self):
        self.callbacks_enabled=0
        self.running=1
        self.dirty=1
        self.modal_stack=[]
        pygame.init()
        self._apply_font_scale()
# The window is created through the SDL2 Window API (pygame-ce): the
# legacy pygame.display surface layer cannot switch fullscreen without
# destroying and re-creating the window (it warns "re-creating window
# in toggle_fullscreen") and its Window bridge is deprecated.
# self.window is the drawing surface (get_surface() keeps returning
# the same object and follows window resizes), self._window is the
# window handle used for maximize/fullscreen/minimum-size.
        self._fullscreen=0
        # provisional size; the exact size follows from the theme's
        # background once the board is set up (see resize_window).
        # RESIZABLE: the user may resize/maximize the window freely.
        self._window=pygame.Window("PyTraffic",size=(700,560),
                                   resizable=True)
        self.window=self._window.get_surface()
        try:
            icon=pygame.image.load(np("libglade/carNred64x64.png"))
            self._window.set_icon(icon)
        except pygame.error:
            pass
        sound_menu=self.construct_sound_menu()
        self.theme_engine=ThemeEngine.ThemeEngine()
        self.create_theme_data()
        theme_menu=self.construct_theme_menu()
        self.menu_items=(
            ("/_File",None,None,0,"<Branch>"),
            ( "/File/_New","<control>N",self.new,0,None),
            ( "/File/S_tatistics","<alt>T",self.show_statistics,0,None),
            ( "/File/_Quit","<alt>Q",self.quit,0,None),
            ("/_Edit",None,None,0,"<Branch>"),
            ("/Edit/_First","<control>B",self.restart,0,None),
            ("/Edit/_Undo","<control>Z",self.undo,0,None),
            ("/Edit/_Redo","<control>R",self.redo,0,None),
            ("/Edit/_End","<control>E",self.gotoend,0,None),
            ("/_Settings",None,None,0,"<Branch>"),
            ("/Settings/_Difficulty",None,None,0,"<Branch>" ),
            ("/Settings/Difficulty/_Trivial",None,self.settype,0,"<RadioItem>"),
            ("/Settings/Difficulty/_Easy",None,self.settype,1,
                                          "/Settings/Difficulty/Trivial"),
            ("/Settings/Difficulty/_Intermediate",None,self.settype,2,
                                          "/Settings/Difficulty/Trivial"),
            ("/Settings/Difficulty/_Advanced",None,self.settype,3,
                                          "/Settings/Difficulty/Trivial"),
            ("/Settings/Difficulty/_Expert",None,self.settype,4,
                                          "/Settings/Difficulty/Trivial"),
            ("/Settings/Dummy",None,None,0,"<Separator>"),
            ("/Settings/_Warnings",None,self.setwarningsmode,0,"<CheckItem>"),
# the forced column break: difficulty + warnings stay in the left
# column, the theme and sound/music options fill the right one
            ("/Settings/Dummy",None,None,0,"<ColumnBreak>"))\
            + theme_menu +\
            (("/Settings/_Sound",None,self.setsound,0,"<CheckItem>"),
            ("/Settings/_Music",None,self.setmusic,0,"<CheckItem>"),
             ("/Settings/_Choose Music",None,self.choosemusic,0,None))\
            + sound_menu +\
            (("/_View",None,None,0,"<Branch>"),
            ("/View/_Maximize",None,self.maximize,0,None),
            ("/View/_Fullscreen","<f11>",self.toggle_fullscreen,0,None),
            ("/_Help",None,None,0,"<Branch>"),
            ("/Help/H_int","<alt>I",self.hint,0,None),
            ("/Help/_Demo","<control>D",self.setdemomode,0,"<CheckItem>"),
            ("/Help/_Show readme",None,self.readme,0,None),
            ("/Help/_About","<control>H",self.about,0,None)
            )
        self.menubar=widgets.MenuBar(self.menu_items)
        self.extract_theme_menu_items()
        self.extract_sound_menu_items()
        self.new_=self.menubar.get_item("/File/New")
        self.restart_=self.menubar.get_item("/Edit/First")
        self.undo_=self.menubar.get_item("/Edit/Undo")
        self.redo_=self.menubar.get_item("/Edit/Redo")
        self.end_=self.menubar.get_item("/Edit/End")
        self.trivial_=self.menubar.get_item("/Settings/Difficulty/Trivial")
        self.easy_=self.menubar.get_item("/Settings/Difficulty/Easy")
        self.intermediate_=self.menubar.get_item(\
                                       "/Settings/Difficulty/Intermediate")
        self.advanced_=self.menubar.get_item("/Settings/Difficulty/Advanced")
        self.expert_=self.menubar.get_item("/Settings/Difficulty/Expert")
        self.warningsmode_=self.menubar.get_item("/Settings/Warnings")
        self.sound_=self.menubar.get_item("/Settings/Sound")
        self.music_=self.menubar.get_item("/Settings/Music")
        self.choose_music_=self.menubar.get_item("/Settings/Choose Music")
        self.demo_=self.menubar.get_item("/Help/Demo")
        self.hint_=self.menubar.get_item("/Help/Hint")
        self.readme_=self.menubar.get_item("/Help/Show readme")
        self.soundabout_=self.menubar.get_item(
            "/Settings/Sound output/What is this about?")

        self.toolbar=widgets.Toolbar()
        self.new_button=self.toolbar.add_button("New",self.new,"New level")
        self.restart_button=self.toolbar.add_button("First",self.restart,
                                                    "Restart level")
        self.undo_button=self.toolbar.add_button("Undo",self.undo,
                                                 "Undo last move")
        self.redo_button=self.toolbar.add_button("Redo",self.redo,
                                                 "Redo last move")
        self.end_button=self.toolbar.add_button("End",self.gotoend,
                                                "Goto end of history")
        self.hint_button=self.toolbar.add_button("Hint",self.hint,
                                                 "Ask for hint")

        self.statusbar=BottomBar.BottomBar()
        self.type_label=self.statusbar.add(" Intermediate ")
        self.finished=self.statusbar.add(" Unsolved ")
        self.hints=self.statusbar.add(" Hint : 100 ")
        self.moves=self.statusbar.add(" 0/100 ")
        self.time_label=self.statusbar.empty
        self.time_label.set_text("")
        self.time_label.set_anchor('e')

        self.sound_server=SoundServer.SoundServer(self.theme_engine)
        self.music_server=MusicServer.MusicServer(self.sound_server)
        self.music_server.connect("status",self.music_status_change)
        self.music_server.connect("no_files_loaded",self.no_files_loaded)
        self.step=0.01
        self.al=0.5
        self.music_server.connect("progress",self.music_progress)
        self.music_chooser=MusicChooser.MusicChooser(self.theme_engine,
                                                     self.music_server,
                                                     self)
        self.statisticsdialog=Statistics.StatisticsDialog(self.window)
        self.artwork=ArtWork.ArtWork(self)
        self.gamestate=GameState.GameState()
        self.propertybag=PropertyBag.PropertyBag(
                configfile=Misc.default_configfile,
                comment="This is a generated file!")

        self.arena=Arena.Arena(self)
        self.arena.connect("button_press_event",self.stop_demo)
        self.on=1
        self.clock()
        self.timer=Timer.Timer(interval=1000)
        self.timer.connect("tick",self.clock)
        self.timer.set_running(1)
        self.demo_timer=Timer.Timer(interval=1500)
        self.demo_timer.connect("tick",self.demo_step)
        self.load_about_data()
        self.callbacks_enabled=1
        self.newgame()

    # ------------------------------------------------------- about data

    def _apply_font_scale(self):
        """Honour an optional 'ui_font_scale' line in the user's config
        file (default: widgets.font_scale).  Must run before the first
        widget -- and therefore the first font -- is constructed."""
        scale=widgets.font_scale
        try:
            bag=PropertyBag.PropertyBag(
                configfile=Misc.default_configfile)
            bag.load(all=True)
            scale=bag.get("ui_font_scale",widgets.font_scale)
        except Exception:
            scale=widgets.font_scale
        widgets.set_font_scale(scale)

    def load_about_data(self):
        try:
            tree=ElementTree.parse(np("libglade/AboutDialog.glade"))
            widget=tree.find(".//widget[@class='GtkAboutDialog']")
            self.about_data={}
            for prop in widget.findall("property"):
                self.about_data[prop.get("name")]=(prop.text or "").strip("\n")
        except (OSError,ElementTree.ParseError) as e:
            self.about_data={}
        config_db=PropertyBag.PropertyBag(configfile=np(Misc.default_config_db))
        config_db.load(all=True)
        self.about_version="%s-%s" % (config_db["version"],
                                      config_db["release"])

    # ------------------------------------------------------ music hooks

    def music_status_change(self,*args):
        if self.music_server.get_status()==MusicServer.BUSY:
            self.time_label.set_anchor()
            self.time_label.set_text("finding music")
        else:
            self.clock()
        self.dirty=1

    def music_progress(self,*args):
        if self.al>=1.0 or self.al<=0.0:
            self.step=-self.step
        self.al+=self.step
        self.time_label.set_alignment(self.al,1.0)
        self.dirty=1

    def stop_demo_key(self,widget=None,event=None,*args):
        self.demomode=0
        self.updateGUI()

    def stop_demo(self,widget,event,*args):
        self.demomode=0
        self.updateGUI()

    def create_theme_data(self):
        self.theme_data=[]
        for theme in self.theme_engine.getavailable_themes():
            self.theme_data.append({'id':theme,
                                    'menu_label':theme,
                                    'action':None,
                                    'menu_item':None})
    def construct_theme_menu(self):
        prefix="/Settings/Theme"
        theme_menu=[(prefix,None,None,0,"<Branch>")]
        action=0
        first_menu_path=""
        menu_path=""
        for data in self.theme_data:
            data['action']=action
            if action==0:
                first_menu_path=prefix+"/%(menu_label)s" % data
                menu_path="<RadioItem>"
            else:
                menu_path=first_menu_path
            theme_menu.append(
                      (prefix+"/%(menu_label)s" % data,
                        None,
                        self.settheme,
                        action,
                        menu_path)
                      )
            action=action+1
        return tuple(theme_menu)


    def extract_theme_menu_items(self):
        prefix="/Settings/Theme"
        for data in self.theme_data:
            data['menu_item']=self.menubar.get_item(\
                                   prefix+"/%(menu_label)s" % data)

    def construct_sound_menu(self):
        prefix="/Settings/Sound output"
        sound_menu=[]
        first_menu_path=""
        menu_path=""
        if os.name!='nt':
            sound_menu=[(prefix,None,None,0,"<Branch>")]
            action=0
            for data in SoundData.sound_data:
                data['action']=action
                if action==0:
                    first_menu_path=prefix+"/%(menu_label)s" % data
                    menu_path="<RadioItem>"
                else:
                    menu_path=first_menu_path
                sound_menu.append(
                       (prefix+"/%(menu_label)s" % data,
                        None,
                        self.setsoundoutput,
                        action,
                        menu_path)
                      )
                action=action+1
            sound_menu.append((prefix+"/Dummy",
                               None,
                               None,
                               0,
                               "<Separator>")
                              )
            sound_menu.append((prefix+"/What is this about?",
                               None,
                               self.showsounddoc,
                               0,
                               None)
                              )
        return tuple(sound_menu)


    def extract_sound_menu_items(self):
        prefix="/Settings/Sound output"
        if os.name!='nt':
            for data in SoundData.sound_data:
                data['menu_item']=self.menubar.get_item(\
                         prefix+"/%(menu_label)s" % data)
            self.soundabout_=self.menubar.get_item(\
                         prefix+"/What is this about?")


    def readme(self,*args):
        ShowHTML.showhtml("doc/readme.htm")

    def showsounddoc(self,*args):
        ShowHTML.showhtml("doc/sound.htm")

    def demo_step(self,timer):
        if self.gamestate.redcarout():
                self.new()
        else:
                self.hint()
                if self.gamestate.redcarout():
                        self.doredcarout()


    def enable_easteregg(self,*args):
        print("Enabling easter egg")
        self.gamestate.easteregg=1

    def show_statistics(self,*args):
        if self.callbacks_enabled:
            if self.statisticsdialog.visible:
                self.statisticsdialog.hide()
            else:
                self.statisticsdialog.show()
            self.updateGUI()

    def setwarningsmode(self,action,menu):
        if self.callbacks_enabled:
            if menu.get_active()==True:
                self.expertmode=0
            else:
                self.expertmode=1

    def setsound(self,action,menu):
        if self.callbacks_enabled:
            if menu.get_active()==True:
                self.sound_server.enable_sound()
            else:
                self.sound_server.disable_sound()

    def setsoundoutput(self,soundoutput,menu):
        if self.callbacks_enabled:
            if os.name!='nt':
                for data in SoundData.sound_data:
                    if data['action']==soundoutput:
                        if self.sound_server.getsoundoutput()!=data['id']:
                            self.sound_server.setsoundoutput(data['id'])
                            CondMessageBox.showwarning(
                                message="This change will only take effect after you restart PyTraffic.",
                                window=self)


    def setmusic(self,*args):
        if self.callbacks_enabled:
            if self.music_.get_active()==True:
                self.music_server.set_playing(1)
            else:
                self.music_server.set_playing(0)

    # --------------------------------------------------------- window

    def _sdl_window(self):
        return self._window

    def maximize(self,*args):
        try:
            self._window.maximize()
        except pygame.error:
            pass
        self.dirty=1

    def toggle_fullscreen(self,*args):
# The SDL2 window API switches the existing window in place.  The
# fullscreen state is tracked in _fullscreen because pygame-ce does
# not expose the window flags; a window manager that toggles
# fullscreen behind our back desyncs the flag once -- the next press
# is then a harmless no-op that re-syncs it.
        try:
            if self._fullscreen:
                self._window.set_windowed()
            else:
                self._window.set_fullscreen(desktop=True)
            self._fullscreen=not self._fullscreen
        except pygame.error:
# the dummy video driver (headless runs) has no fullscreen support
            pass
        self.dirty=1

    def no_files_loaded(self,*arg):
            CondMessageBox.showwarning(
                   message="""\
You have selected no playable music.
Reverting to previous selection.

Note: wav, ogg and mod are usually
supported. Because of license issues
it is often not possible to play mp3
files.
""",
                   window=self)

    def choosemusic(self,*args):
        self.music_chooser.run()

    def settheme(self,theme,menu):
        if self.callbacks_enabled:
            for data in self.theme_data:
                if data['action']==theme:
                    if data['id']!=self.theme_engine.gettheme():
                        self.theme_engine.settheme(data['id'])
                        self.artwork.theme_change()
                        self.arena.setupboard()
            self.updateGUI()

    def setdemomode(self,action,menu):
        if self.callbacks_enabled:
            if menu.get_active()==True:
                self.demomode=1
            else:
                self.demomode=0
            self.updateGUI()

    def clock(self,*args):
        if self.music_server.get_status()==MusicServer.FREE:
            self.time_label.set_anchor('e')
# both branches were already identical in the imported 2005 source
# ("%H:%M" twice); the on-toggle looks like vestigial scaffolding,
# perhaps for a blinking separator that was never finished.  Kept
# verbatim -- set_text() only re-renders on a change, so it costs
# nothing but a per-second timer tick.
            if self.on:
                format="%H:%M"
            else:
                format="%H:%M"
            self.on=not(self.on)
            strtime=time.strftime(format,time.localtime(time.time()))
            self.time_label.set_text(strtime)
        self.dirty=1

    def about_dialog_close(self,*args):
        self.about_dialog=None

    def about(self,*args):
        self.about_dialog=AboutDialog(getattr(self,"about_data",{}),
                                      self.about_version,
                                      np("libglade/carNred64x64.png"))
        widgets.run_modal(self.about_dialog,self)
        self.about_dialog_close()
        return True

    def new(self,action=None,menu=None):
            if self.demomode:
                self.gamestate.new(existing=1)
                self.arena.setupboard()
                self.updateGUI()
                return
            reply=0
            if not(self.gamestate.youvewon):
                reply=CondMessageBox.askyesno(
                    message="Do you want to abandon the current level?",
                    window=self,
                    disable=self.expertmode or self.demomode)
            if self.gamestate.youvewon or reply:
                availableslots=self.gamestate.offsetsavailable(\
                                         self.gamestate.type)
                existing=0
                if not(availableslots):
                    resetpermission=CondMessageBox.askyesno(
                          message="No more unsolved levels of the requested \
type! Do you want to reset these levels?",
                          window=self,
                          disable=0)
                    if resetpermission:
                        self.gamestate.resetsolvedlevels(self.gamestate.type)
                    else:
                        existing=1
                self.gamestate.new(existing)
                self.arena.setupboard()
                self.updateGUI()

    def newgame(self):
        Misc.migrate_legacy_configfile()
        something_bad_happened=0
        try:
            self.default_all()
            self.propertybag.load()
            self.load_all()
        except Exception as e:
            something_bad_happened=1
            last_error=str(e)
            print(("Exception in newgame",last_error))
        if something_bad_happened:
            Misc.save_configfile()
            self.default_all()
            self.load_all()
            CondMessageBox.showwarning(
                   message="""There was a fatal error in the savefile: %s.
It will be replaced by an empty one.
I have tried to save a copy as: %s.
The error was: %s. """ % (Misc.default_configfile,Misc.backup_configfile,last_error),
                   window=self)

        if (not self.sound_server.sound_works()) and self.sound_server.sound_has_worked():
            CondMessageBox.showwarning(
                message="""There was an error while initializing the sound. Please consult the readme file (via the Help menu)
The error was: """+self.sound_server.last_error(),
                window=self)
        if not ShowHTML.can_display_html():
            CondMessageBox.showwarning(
                message="""I don't seem to know how to display html on your system. Please point the environment variable PYTRAFFICBROWSER to your favorite browser.
PyTraffic reported: """+ShowHTML.last_error(),
                window=self)

    def hint(self,*args):
        if self.gamestate.redcarout():
            return
        self.arena.setanimation(True)
        confirmation=0
        if not(self.gamestate.youvewon) and not(self.gamestate.dontinsert):
            confirmation=CondMessageBox.askokcancel(
                    message="If you use a hint now the level can no longer be recorded as solved!",
                    window=self,
                    disable=self.expertmode or self.demomode)
        else:
            confirmation=1
        if confirmation:
            if not(self.gamestate.youvewon):
                self.gamestate.dontinsert=1
# count the hint even when the level is already won: youvewon survives
# a restart, and the old code skipped the increment -- so a replay
# driven by hints was congratulated with "you found the shortest
# possible solution"
            self.gamestate.hint=self.gamestate.hint+1
            index,row,col=self.gamestate.findbestmove()
            self.arena.domove(index,row,col)
            self.arena.carlist[index].move(row,col)
            if self.gamestate.redcarout():
                self.doredcarout()
        self.arena.setanimation(False)

    def doredcarout(self):
# The scoring (statistics, solved levels) happens exactly once per
# level, but the congratulations fire on every solve -- also on a
# re-solve after undoing and finding a better solution.  (The 2005
# original wrapped the messages in the same guard as the scoring, so
# a re-solve stayed silent.)
#
# The status cell keeps the colour earned by the LATEST solve (green
# without hints, orange with): it is derived from this marker and not
# from the live hint counter, because restart() zeroes the counter
# and the cell must not change state until the next solution is found.
        self.gamestate.solvedwithhints=self.gamestate.hint>0
        if self.demomode:
            self.gamestate.won()
        else:
            if not self.gamestate.youvewon:
                self.sound_server.play(self.artwork.getapplause())
                self.gamestate.won()
            elif self.gamestate.nrofmovestaken()<\
                 self.gamestate.solvedinnrofmoves:
# a better re-solve: keep the record (status bar + save file).  The
# scoring itself still happens only once.
                self.gamestate.solvedinnrofmoves=\
                    self.gamestate.nrofmovestaken()
            if self.gamestate.hint==0 and \
             self.gamestate.bestyoucando-1==self.gamestate.nrofmovestaken():
                CondMessageBox.showinfo(
                         message="Congratulations...you found the shortest possible solution to this level!",
                         window=self,
                         disable=self.expertmode)
            elif self.gamestate.hint==0:
                CondMessageBox.showinfo(
                         message="Congratulations...you solved this level!",
                         window=self,
                         disable=self.expertmode)
            else:
                CondMessageBox.showinfo(
                       message="You solved this level...now next time try to do it all by yourself:-)",
                       window=self,
                       disable=self.expertmode)
        self.save_all()
        self.updateGUI()

    def settype(self,type,menu):
      if self.callbacks_enabled:
        type_dict={0: "Trivial", 1: "Easy", 2: "Intermediate", 3: "Advanced",
                   4: "Expert"}
        type=type_dict[type]
        if type!=self.gamestate.type:
            if self.demomode:
                    self.gamestate.type=type
                    self.gamestate.new(existing=1)
                    self.arena.setupboard()
                    self.updateGUI()
                    return
            reply=0
            if  not(self.gamestate.youvewon):
                reply=CondMessageBox.askyesno(
                       message="Do you want to abandon the current level?",
                       window=self,
                       disable=self.expertmode or self.demomode)
            if reply or self.gamestate.youvewon:
                availableslots=self.gamestate.offsetsavailable(type)
                existing=0
                if not(availableslots):
                    resetpermission=CondMessageBox.askyesno(
                             message="No more unsolved levels of the requested type! Do you want to reset these levels?",
                             window=self,
                             disable=0)
                    if resetpermission:
                        self.gamestate.resetsolvedlevels(type)
                    else:
                        existing=1
                self.gamestate.type=type
                self.gamestate.new(existing)
                self.arena.setupboard()
        self.updateGUI()

    def restart(self,*args):
        self.arena.restart()

    def gotoend(self,*args):
        self.arena.gotoend()

    def redo(self,*args):
        if not self.gamestate.endofhistory():
                self.arena.redo()

    def undo(self,*args):
        if not self.gamestate.startofhistory():
            self.arena.undo()

    def updateGUI(self):
        self.callbacks_enabled=0
        if self.expertmode:
            self.warningsmode_.set_active(False)
        else:
            self.warningsmode_.set_active(True)
        for data in self.theme_data:
            if data['id']==self.theme_engine.gettheme():
                data['menu_item'].set_active(True)
        self.moves.set_text("%d/%d" % (self.gamestate.nrofmovestaken(),
                                  self.gamestate.bestyoucando-1))
        type_dict={"Trivial" : self.trivial_, "Easy": self.easy_ ,
                   "Intermediate": self.intermediate_,
                   "Advanced" : self.advanced_,
                   "Expert": self.expert_}
        type_dict[self.gamestate.type].set_active(True)
        self.type_label.set_text(self.gamestate.type)
        if not self.gamestate.youvewon:
            self.finished.set_text("Unsolved")
            self.finished.modify_bg("red")
        elif self.gamestate.solvedwithhints:
            self.finished.set_text("Solved: %d" % \
                            self.gamestate.solvedinnrofmoves)
            self.finished.modify_bg("Orange")
        else:
            self.finished.set_text("Solved: %d" % \
                            self.gamestate.solvedinnrofmoves)
            self.finished.modify_bg("Green")
        self.statisticsdialog.update_statistics(self.gamestate.statistics)
        if os.name!='nt':
            for data in SoundData.sound_data:
                if data['id']==self.sound_server.getsoundoutput():
                    data['menu_item'].set_active(True)
        if self.sound_server.sound_enabled():
            self.sound_.set_active(True)
        else:
            self.sound_.set_active(False)
        if self.music_server.get_playing():
            self.music_.set_active(True)
        else:
            self.music_.set_active(False)

        if self.theme_engine.theme_has_sound():
            self.sound_.set_sensitive(True)
        else:
            self.sound_.set_sensitive(False)
            self.sound_.set_active(False)

        if not self.sound_server.sound_works():
            self.sound_.set_sensitive(False)
            self.music_.set_sensitive(False)
            self.choose_music_.set_sensitive(False)
        if not ShowHTML.can_display_html():
            self.readme_.set_sensitive(False)
            if os.name!='nt':
                self.soundabout_.set_sensitive(False)
        if self.demomode:
                self.demo_.set_active(True)
                self.hint_button.set_sensitive(False)
                self.hint_.set_sensitive(False)
                self.arena.disable()
                self.undo_button.set_sensitive(False)
                self.undo_.set_sensitive(False)
                self.restart_button.set_sensitive(False)
                self.restart_.set_sensitive(False)
                self.redo_button.set_sensitive(False)
                self.redo_.set_sensitive(False)
                self.end_button.set_sensitive(False)
                self.end_.set_sensitive(False)
                self.new_button.set_sensitive(False)
                self.new_.set_sensitive(False)
                self.hints.set_text("Demo"),
                self.hints.modify_bg("yellow")
                self.demo_timer.set_running(1)
        else:
            self.demo_.set_active(False)
            self.new_.set_sensitive(True)
            self.new_button.set_sensitive(True)
            if self.gamestate.redcarout():
                 self.arena.disable()
            else:
                self.arena.enable()
            if self.gamestate.redcarout():
                self.hint_button.set_sensitive(False)
                self.hint_.set_sensitive(False)
            else:
                self.hint_button.set_sensitive(True)
                self.hint_.set_sensitive(True)
            if self.gamestate.startofhistory():
                self.undo_button.set_sensitive(False)
                self.undo_.set_sensitive(False)
                self.restart_button.set_sensitive(False)
                self.restart_.set_sensitive(False)
            else:
                self.restart_button.set_sensitive(True)
                self.restart_.set_sensitive(True)
                self.undo_button.set_sensitive(True)
                self.undo_.set_sensitive(True)
            if self.gamestate.endofhistory():
                self.redo_button.set_sensitive(False)
                self.redo_.set_sensitive(False)
                self.end_button.set_sensitive(False)
                self.end_.set_sensitive(False)
            else:
                self.redo_button.set_sensitive(True)
                self.redo_.set_sensitive(True)
                self.end_button.set_sensitive(True)
                self.end_.set_sensitive(True)
            self.hints.set_text("Hint: %d" % self.gamestate.hint)
            if self.gamestate.hint:
                self.hints.modify_bg("Orange")
            else:
                self.hints.reset_bg()
            self.demo_timer.set_running(0)
        self.arena.update_cursors()
        self.callbacks_enabled=1
        self.resize_window()
        self.dirty=1

    def quit(self,*args):
        self.save_all()
        self.running=0

    def save_all(self):
        self.artwork.save_bag(self.propertybag)
        self.theme_engine.save_bag(self.propertybag)
        self.gamestate.save_bag(self.propertybag)
        self.statisticsdialog.save_bag(self.propertybag)
        self.sound_server.save_bag(self.propertybag)
        self.music_server.save_bag(self.propertybag)
        self.arena.save_bag(self.propertybag)
        self.propertybag['expertmode']=self.expertmode
        self.propertybag.save()

    def default_all(self):
        self.theme_engine.default_bag(self.propertybag)
        self.sound_server.default_bag(self.propertybag)
        self.music_server.default_bag(self.propertybag)
        self.artwork.default_bag(self.propertybag)
        self.gamestate.default_bag(self.propertybag)
        self.statisticsdialog.default_bag(self.propertybag)
        self.arena.default_bag(self.propertybag)
        self.propertybag['expertmode']=0
        self.propertybag['demomode']=0

    def load_all(self):
        self.callbacks_enabled=0
        self.theme_engine.load_bag(self.propertybag)
        self.sound_server.load_bag(self.propertybag)
        self.music_server.load_bag(self.propertybag)
        self.artwork.load_bag(self.propertybag)
        self.gamestate.load_bag(self.propertybag)
        self.arena.load_bag(self.propertybag)
        self.arena.setupboard()
        self.expertmode=self.propertybag['expertmode']
        self.statisticsdialog.load_bag(self.propertybag)
        self.demomode=0
        self.callbacks_enabled=1
        self.updateGUI()

    # ------------------------------------------------- pygame main loop

    def run(self):
        while self.running:
            self.pump()

    def canvas_origin(self):
        x,y=0,self.menubar.top_height()+self.toolbar.rect.h
        window_w,window_h=self.window.get_size()
        arena_w,arena_h=self.arena.size
# centre the canvas in the space the chrome leaves over
        if arena_w<window_w:
            x=(window_w-arena_w)//2
        spare=window_h-y-self.statusbar.height()
        if arena_h<spare:
            y+=(spare-arena_h)//2
        return (x,y)

    def resize_window(self):
        canvas_w,canvas_h=self.arena.size
        toolbar_min=sum(b.rect.w+4 for b in self.toolbar.buttons)+8
        width=max(canvas_w,toolbar_min,self.statusbar.min_width(),340)
        height=(self.menubar.top_height()+self.toolbar.rect.h+
                canvas_h+self.statusbar.height())
# the window is freely resizable (RESIZABLE); grow it when the board
# or the chrome need more room, never shrink -- the user's resize wins
        current=self.window.get_size()
        wanted=(max(width,current[0]),max(height,current[1]))
        if wanted!=current:
            self._window.size=wanted
# and SDL refuses to shrink it below board + menus in the first place
        window=self._sdl_window()
        if window is not None:
            try:
                window.minimum_size=(width,height)
            except (pygame.error,AttributeError):
                pass
        self.toolbar.layout(0,self.menubar.top_height(),
                            self.window.get_width())
        self.menubar.max_menu_height=(self.window.get_height()-
                                      self.menubar.top_height()-8)
        self.dirty=1

    def _in_canvas(self,pos):
        x,y=self.canvas_origin()
        width,height=self.arena.size
        return 0<=pos[0]-x<width and 0<=pos[1]-y<height

    def _canvas_pos(self,pos):
        x,y=self.canvas_origin()
        return (pos[0]-x,pos[1]-y)

    def run_modal(self,widget):
        self.modal_stack.append(widget)
# a freshly opened dialog must be painted immediately: the click that
# opened it is consumed before the outer handler sets dirty, and the
# idle loop skips unpainted redraws -- without this the first paint
# waited for the next unrelated dirty event (the 1-second clock tick),
# which showed up as a random delay of up to a second before the
# "abandon the current level?" dialog
        self.dirty=1
        try:
            while widget.active and self.running:
                self.pump()
        finally:
            self.modal_stack.pop()
            self.dirty=1
        return widget.result

    def pump(self,block_ms=None):
        """One iteration: process pygame events, dispatch due timers,
        redraw when something changed.  Called by run(), and by modal
        dialogs (through widgets.run_modal)."""
        events=pygame.event.get()
        if not events and block_ms is None:
            next_ms=Timer.seconds_until_next_event()
            if next_ms is None:
                delay=100
            else:
                delay=min(int(next_ms*1000)+1,100)
            if delay>0:
                pygame.time.wait(delay)
            events=pygame.event.get()
        for event in events:
            self.handle_event(event)
        Timer.pump()
        self.redraw()

    def handle_event(self,event):
        if event.type==pygame.QUIT:
            self.quit()
            return
        if _WINDOW_CLOSE_EVENT is not None and \
           event.type==_WINDOW_CLOSE_EVENT:
            self.quit()
            return
        if event.type in _WINDOW_RESET_EVENTS:
# focus stolen / window minimized: any half-finished drag would
# otherwise stick (its button-up may never arrive), and the open
# menu would swallow all clicks
            self.reset_input()
            return
        if _WINDOW_LEAVE_EVENT is not None and \
           event.type==_WINDOW_LEAVE_EVENT:
# the pointer left the window: release a drag in progress (its
# button-up may be lost), but keep menus open -- that is the
# intuitive behaviour
            self.abort_drag()
            return
        if event.type in _WINDOW_REPAINT_EVENTS:
# the framebuffer is not guaranteed to survive a minimize/restore or
# a WM resize; repaint, and pick up the new size if any
            self.dirty=1
            self.resize_window()
            return
        if self.modal_stack:
            self.modal_stack[-1].handle_event(event)
            self.dirty=1
            return
        if event.type==pygame.KEYDOWN:
            self.handle_key(event)
            self.dirty=1
            return
        if event.type==pygame.MOUSEMOTION:
            if self.menubar.handle_event(event):
                self.dirty=1
            if self._in_canvas(event.pos):
                self.arena.motion(*self._canvas_pos(event.pos))
            else:
                self.arena.pointer_left()
            return
        if event.type==pygame.MOUSEBUTTONDOWN:
            pos=event.pos
            # the open menu and the statistics panel sit on top of
            # everything else
            if self.menubar.handle_event(event):
                self.dirty=1
                return
            if self.statisticsdialog.visible and \
               self.statisticsdialog.rect.collidepoint(pos):
                self.statisticsdialog.handle_event(event)
                self.dirty=1
                return
            if self.toolbar.handle_event(event):
                self.dirty=1
                return
            if self._in_canvas(pos):
                x,y=self._canvas_pos(pos)
                self.arena.button_press(x,y,event.button)
                self.dirty=1
                return
            if self.menubar.open_item:
                self.menubar.close()
                self.dirty=1
        elif event.type==pygame.MOUSEBUTTONUP:
            if self.statisticsdialog.visible and \
               self.statisticsdialog.rect.collidepoint(event.pos):
# the panel's Close button needs both the press and the release,
# otherwise it never fires (and could stay pressed)
                self.statisticsdialog.handle_event(event)
                self.dirty=1
                return
            if self.toolbar.handle_event(event):
                self.dirty=1
                return
            if self._in_canvas(event.pos):
                x,y=self._canvas_pos(event.pos)
                self.arena.button_release(x,y,event.button)
                self.dirty=1
            else:
# the release happened outside the board (menu bar, toolbar, status
# bar): still deliver it, so a drag in progress cannot stick to the
# pointer just because its button-up landed off-board
                self.arena.release_selection()
                self.dirty=1

    def reset_input(self):
        """Abort any half-finished interaction (lost button-up, stuck
        menu highlight) and force a repaint."""
        if self.menubar.open_item:
            self.menubar.close()
        self.abort_drag()

    def abort_drag(self):
        """Release a drag in progress and un-press toolbar buttons,
        but leave menus alone (used when the pointer leaves the
        window)."""
        for button in self.toolbar.buttons:
            button.pressed=False
        self.arena.release_selection()
        self.dirty=1

    def handle_key(self,event):
        key=event.key
        mods=event.mod
        if key==pygame.K_ESCAPE and \
           not(mods & (pygame.KMOD_CTRL|pygame.KMOD_ALT)):
            if self.statisticsdialog.visible:
                self.statisticsdialog.hide()
            else:
                self.stop_demo_key()
            self.dirty=1
            return
        if key==pygame.K_F11 and not mods:
            self.toggle_fullscreen()
            return
        if mods & pygame.KMOD_CTRL:
            if key==pygame.K_n:
                self.new()
            elif key==pygame.K_z:
                self.undo()
            elif key==pygame.K_r:
                self.redo()
            elif key==pygame.K_b:
                self.restart()
            elif key==pygame.K_e:
                self.gotoend()
            elif key==pygame.K_d:
                self.toggle_demo()
            elif key==pygame.K_h:
                self.about()
        elif mods & pygame.KMOD_ALT:
            if key==pygame.K_i:
                self.hint()
            elif key==pygame.K_t:
                self.show_statistics()
            elif key==pygame.K_q:
                self.quit()

    def toggle_demo(self,*args):
        if self.callbacks_enabled:
            self.demo_.set_active(not self.demo_.get_active())
            self.demomode=1 if self.demo_.get_active() else 0
            self.updateGUI()

    def redraw(self):
        if not (self.dirty or self.arena.dirty or self.statusbar.dirty):
            return
        window=self.window
        width=window.get_width()
        self.menubar.rect.w=width
        self.toolbar.layout(0,self.menubar.top_height(),width)
        self.menubar.max_menu_height=(window.get_height()-
                                      self.menubar.top_height()-8)
        window.fill(widgets.WIDGET_BG)
        self.arena.draw()
        window.blit(self.arena.surface,self.canvas_origin())
        # the chrome is drawn before the menu bar so that an open
        # dropdown overlays it instead of being clipped by it
        self.toolbar.draw(window,pygame.mouse.get_pos())
        statusbar_y=window.get_height()-self.statusbar.height()
        self.statusbar.draw(window,0,statusbar_y,
                            width=window.get_width())
        self.menubar.draw(window,pygame.mouse.get_pos())
        if self.statisticsdialog.visible:
            self.statisticsdialog.draw(window)
        if self.modal_stack:
            self.modal_stack[-1].draw(window)
        self._window.flip()
        self.dirty=0
        self.statusbar.dirty=0


if __name__=='__main__':
    game=Game()
    game.run()
