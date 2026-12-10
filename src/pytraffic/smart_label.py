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

## pygame rewrite (M2): the gtk.EventBox+Label pair becomes a plain
## label that can paint itself onto a given cell rectangle.  The API
## used by game.py is kept: set_text, set_anchor, set_sensitive,
## modify_bg/reset_bg, plus set_alignment (used by the music-progress
## animation that used to swing the clock label around).

import pygame
from . import widgets

PADX=4
PADY=2

class SmartLabel:
    def __init__(self,text="",size=14):
        self.font_obj=widgets.font(size)
        self.text=text
        self.default_bg=widgets.WIDGET_BG
        self.bg=None
        self.sensitive=True
        self.anchor=0.5          # 0.0=w, 0.5=center, 1.0=e
        self.alignment=(0.5,1.0)  # music-progress wobble target
        self._align_override=False
        self._text_surface=self._render_text()

    def _render_text(self):
        if self.text:
            return self.font_obj.render(self.text,True,self._text_color())
        return None

    def _text_color(self):
        if not self.sensitive:
            return widgets.WIDGET_GRAY
        return widgets.WIDGET_BLACK

    def set_text(self,text):
        if text!=self.text:
            self.text=text
            self._text_surface=self._render_text()

    def get_text(self):
        return self.text

    def modify_bg(self,color):
        self.bg=pygame.Color(str(color).lower())

    def reset_bg(self):
        self.bg=None

    def set_anchor(self,s=''):
        if s=='e':
            self.anchor=1.0
        elif s=='w':
            self.anchor=0.0
        else:
            self.anchor=0.5
        self._align_override=False

    def set_alignment(self,x,y):
        self.alignment=(x,y)
        self._align_override=True

    def set_sensitive(self,value):
        self.sensitive=bool(value)
        self._text_surface=self._render_text()

    def min_width(self):
        if self._text_surface is None:
            return 2*PADX
        return self._text_surface.get_width()+2*PADX

    def min_height(self):
        return self.font_obj.get_linesize()+2*PADY

    def draw(self,surface,rect,border=False):
        pygame.draw.rect(surface,self.bg or self.default_bg,rect)
        if border:
            pygame.draw.rect(surface,widgets.WIDGET_DARK,
                             (rect.x,rect.y,rect.w-1,rect.h-1),1)
            pygame.draw.rect(surface,widgets.WIDGET_LIGHT,
                             (rect.x+1,rect.y+1,rect.w-3,rect.h-3),1)
        if self._text_surface is None:
            return
        fraction=self.anchor
        if self._align_override:
            fraction=self.alignment[0]
        x=rect.x+PADX+int((rect.w-2*PADX-self._text_surface.get_width())
                          *fraction)
        y=rect.y+(rect.h-self._text_surface.get_height())//2
        surface.blit(self._text_surface,(x,y))
