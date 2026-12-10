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

## pygame rewrite (M2): the libglade MusicDialog and MusicBrowser
## become two overlay dialogs.  The gtk file browser is replaced by a
## simple list-based browser (directories first, ".." to go up).

import os
from . import misc as Misc
import pygame
from . import widgets
from . import chooser as Chooser


class MusicBrowserDialog(widgets.Dialog):
    """Replaces the glade MusicBrowser window."""

    def __init__(self):
        widgets.Dialog.__init__(self,"Select a music file or directory")
        self.listbox=widgets.ListBox(self._activate)
        self.add_child(self.listbox)
        self.listbox.rect.w=380
        self.listbox.rect.h=260
        self.add_button("Cancel",self._cancel)
        self.add_button("Select",self._select,default=True)
        self.path=None
# the dialog must be at least as wide as its list plus the side margins
        self.rect.w=self.listbox.rect.w+28

    def select_filename(self,path):
        path=os.path.abspath(path)
        if os.path.isfile(path):
            self.current=os.path.dirname(path)
        else:
            self.current=path
        self._fill()

    def _fill(self):
        entries=[".."]
        try:
            names=sorted(os.listdir(self.current),key=str.lower)
        except OSError:
            names=[]
        for name in names:
            full=os.path.join(self.current,name)
            if name.startswith("."):
                continue
            if os.path.isdir(full):
                entries.append(name+"/")
            else:
                entries.append(name)
        self.listbox.set_entries(entries)

    def _activate(self,listbox):
        selection=listbox.get_selected()
        if not selection:
            return
        if selection=="..":
            self.current=os.path.dirname(self.current)
        else:
            candidate=os.path.join(self.current,selection)
            if os.path.isdir(candidate):
                self.current=candidate
            else:
                self.path=candidate
                self.close(True)
                return
        self._fill()

    def _cancel(self,button):
        self.close(False)

    def _select(self,button):
        selection=self.listbox.get_selected()
        if selection:
            if selection=="..":
                self.current=os.path.dirname(self.current)
                self._fill()
            else:
                self.path=os.path.join(self.current,selection)
                self.close(True)

    def content_height(self,width):
        return self.listbox.rect.h+8+6     # 8 px top pad, 6 px bottom

    def draw_content(self,surface,box):
        self.listbox.rect.topleft=(box.x+14,box.y+self.title_height()+8)
        self.listbox.draw(surface)


class MusicChooser(widgets.Dialog):
    """Replaces the glade MusicDialog window."""

    def __init__(self,theme_engine,music_server,game=None):
        widgets.Dialog.__init__(self,"Choose music")
        self.theme_engine=theme_engine
        self.music_server=music_server
        self.game=game
        self.chosen_location=widgets.Entry(width=360,
                                           on_activate=self._ok_entry)
        self.advanced_button=None
        self.shuffle_button=widgets.CheckButton("Shuffle")
        self.recursive_button=widgets.CheckButton("Recursive")
        self.use_extensions_button=widgets.CheckButton(" Cache extensions")
# the body widgets must be registered to receive events (the glade
# default button is the OK stock button)
        self.add_child(self.chosen_location)
        self.add_child(self.shuffle_button)
        self.add_child(self.recursive_button)
        self.add_child(self.use_extensions_button)
        self.add_button("Cancel",self._cancel)
        self.add_button("OK",self._ok,default=True)
        self.add_button("Default",self._default)
        self.add_button("Browse",self._browse)
# wide enough for the hint line (its text sits 14 px from each side)
        self.rect.w=max(440,self.small_font.size(
            "Select either a single file or a single directory.")[0]+28)
        self.browser=MusicBrowserDialog()

    def run(self):
        self.show()      # the dialog is re-usable: reset the one-shot
                         # active/result state closed by the last run
        self.chosen_location.set_text(
            os.path.abspath(self.music_server.get_music_path()))
        self.chosen_location.focused=True
        self.shuffle_button.set_active(
            self.music_server.get_strategy()==Chooser.RANDOM)
        self.recursive_button.set_active(
            self.music_server.get_recursive())
        self.use_extensions_button.set_active(
            self.music_server.get_use_extensions())
        widgets.run_modal(self,self.game)
        self.chosen_location.focused=False

    def _browse(self,*args):
        self.chosen_location.focused=False
        self.browser.show()      # re-usable, like the chooser itself
        self.browser.path=None
        self.browser.select_filename(self.chosen_location.get_text())
        result=widgets.run_modal(self.browser,self.game)
        if result and self.browser.path:
            self.chosen_location.set_text(os.path.abspath(self.browser.path))

    def _default(self,*args):
        self.chosen_location.set_text(
            os.path.abspath(self.theme_engine.default_music_path()[0]))
        self.use_extensions_button.set_active(True)
        self.music_server.set_use_extensions(True)

    def _cancel(self,*args):
        self.close(False)

    def _ok_entry(self,entry):
        self._ok()

    def _ok(self,*args):
        if self.shuffle_button.get_active():
            self.music_server.set_strategy(Chooser.RANDOM)
        else:
            self.music_server.set_strategy(Chooser.REPEAT)
        if self.recursive_button.get_active():
            self.music_server.set_recursive(True)
        else:
            self.music_server.set_recursive(False)
        if self.use_extensions_button.get_active():
            self.music_server.set_use_extensions(True)
        else:
            self.music_server.set_use_extensions(False)
        path=self.chosen_location.get_text()
        self.music_server.load([path])
        self.close(True)

    def content_height(self,width):
        # mirrors draw_content(): hint line, entry, the three check
        # buttons (the last without its trailing gap), plus the 6 px
        # bottom pad; layout() adds the button band below
        buttons=(self.shuffle_button,self.recursive_button,
                 self.use_extensions_button)
        drawn=(10+self.small_font.get_linesize()+6+
               self.chosen_location.rect.h+8+
               sum(b.rect.h+6 for b in buttons)-6)
        return drawn+6

    def draw_content(self,surface,box):
        y=box.y+self.title_height()+10
        hint=self.small_font.render(
            "Select either a single file or a single directory.",
            True,(90,90,90))
        surface.blit(hint,hint.get_rect(topleft=(box.x+14,y)))
        y+=self.small_font.get_linesize()+6
        self.chosen_location.rect.topleft=(box.x+14,y)
        self.chosen_location.draw(surface)
        y+=self.chosen_location.rect.h+8
        for button in (self.shuffle_button,self.recursive_button,
                       self.use_extensions_button):
            button.rect.topleft=(box.x+14,y)
            button.draw(surface)
            y+=button.rect.h+6
