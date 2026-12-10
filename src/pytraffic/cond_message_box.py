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

## pygame rewrite (M2): the gtk.MessageDialog family becomes a modal
## overlay box on the main window.  The `window` argument may be the
## Game object (preferred: it keeps pumping timers and redrawing) or
## anything else, in which case a bare local loop is used.

import pygame
from . import widgets

INFO=1
WARNING=2
QUESTION=3


class MessageBox(widgets.Dialog):

    def __init__(self,message,kind=INFO,buttons=("OK",),size=15):
        widgets.Dialog.__init__(self,"PyTraffic")
        self.font_obj=widgets.font(size)
        self.message=message
        self.kind=kind
        self.max_width=440
        self._lines=None
        self._lines_width=None
        for index,label in enumerate(buttons):
# the first button is the affirmative response (OK/Yes), as with the
# gtk message dialogs, and is the default (Enter activates it)
            self.add_button(label,self._on_button,default=index==0)
# size the box to the message, as the gtk message dialog auto-sized:
# wide enough for the longest explicit line and the button row, up to
# max_width (anything wider wraps; unbreakable words hard-break)
        longest=max((self.font_obj.size(line)[0]
                     for line in message.split("\n")),default=0)
        row=sum(b.rect.w for b in self.buttons)+8*(len(self.buttons)-1)+24
        self.rect.w=min(self.max_width,
                        max(self.rect.w,longest+self._text_inset(),row))

    def _icon_size(self):
# scales with the UI text scale: at the 2005 scale 1 the 32 px icon
# sat next to 15 pt text, and the glyph rendered inside it; at a
# larger font scale the glyph grew out of the fixed circle and was
# clipped by it
        return int(32*widgets.font_scale)

    def _text_inset(self):
# the body text starts after the left margin, the icon and a gap, and
# keeps a right margin
        return 24+self._icon_size()+32

    def _wrap(self,width):
        if self._lines is None or self._lines_width!=width:
            self._lines=widgets.wrap_text(self.message,self.font_obj,width)
            self._lines_width=width
        return self._lines

    def content_height(self,width):
        lines=self._wrap(width-self._text_inset())
# mirrors draw_content(): 12 px top pad, the taller of text block and
# icon, 6 px bottom pad (layout() adds the button band and a 12 px
# separator below)
        return 12+max(len(lines)*self.font_obj.get_linesize(),
                      self._icon_size())+6

    def _on_button(self,button):
        # index of the pressed button; the first button is the
        # affirmative response (OK/Yes), as with the gtk dialogs
        index=self.buttons.index(button)
        self.close(index)

    def draw_content(self,surface,box):
        y=box.y+self.title_height()+12
        icon=self._icon_surface()
        x=box.x+24
        lines=self._wrap(box.w-self._text_inset())
        if icon is not None:
            surface.blit(icon,(x,y))
            x+=icon.get_width()+16
        # a short message is centred against the icon, as the gtk
        # message dialog did
        text_h=len(lines)*self.font_obj.get_linesize()
        if icon is not None and text_h<icon.get_height():
            y+=(icon.get_height()-text_h)//2
        for line in lines:
            text=self.font_obj.render(line,True,widgets.WIDGET_BLACK)
            surface.blit(text,text.get_rect(topleft=(x,y)))
            y+=self.font_obj.get_linesize()

    def _icon_surface(self):
        size=self._icon_size()
        s=pygame.Surface((size,size),pygame.SRCALPHA)
        if self.kind==INFO:
            color=(60,60,200)
            glyph="i"
        elif self.kind==WARNING:
            color=(200,140,0)
            glyph="!"
        else:
            color=(60,140,60)
            glyph="?"
        pygame.draw.circle(s,color,(size//2,size//2),size//2-1)
        pygame.draw.circle(s,(255,255,255),(size//2,size//2),size//2-3,1)
        f=widgets.font(24,bold=True)
        text=f.render(glyph,True,(255,255,255))
        s.blit(text,text.get_rect(center=s.get_rect().center))
        return s


def _run(box,window):
    result=widgets.run_modal(box,window)
    return result


def askokcancel(message,window=None,disable=0):
    if not disable:
        box=MessageBox(message,kind=QUESTION,buttons=("OK","Cancel"))
        result=_run(box,window)
        if result==0:
            return 1
        else:
            return 0
    else:
        return 1

def askyesno(message,window=None,disable=0):
    if not disable:
        box=MessageBox(message,kind=QUESTION,buttons=("Yes","No"))
        result=_run(box,window)
        if result==0:
            return 1
        else:
            return 0
    else:
        return 1

def showinfo(message,window=None,disable=0):
    if not disable:
        box=MessageBox(message,kind=INFO,buttons=("OK",))
        _run(box,window)

def showwarning(message,window=None,disable=0):
    if not disable:
        box=MessageBox(message,kind=WARNING,buttons=("OK",))
        _run(box,window)
