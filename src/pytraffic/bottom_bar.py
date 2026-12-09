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

## pygame rewrite (M2): the gtk.HBox of framed SmartLabels becomes a
## status bar that divides its width between the labelled cells and
## leaves the empty cell (right) for the clock.

from . import smart_label as SmartLabel
import pygame


class BottomBarItem(SmartLabel.SmartLabel):
    def __init__(self,text=""):
        SmartLabel.SmartLabel.__init__(self,text)
        self.width=0   # laid out by the bar

    def min_width(self):
        return max(60,SmartLabel.SmartLabel.min_width(self))


class BottomBar:
    def __init__(self):
        self.items=[]
        self.empty=BottomBarItem()
        self.rect=(0,0,0,0)
        self.dirty=True

    def add(self,text=""):
        item=BottomBarItem(text)
        self.items.append(item)
        self.dirty=True
        return item

    def height(self):
        return self.empty.min_height()+6

    def min_width(self):
        total=self.empty.min_width()
        for item in self.items:
            total+=item.min_width()
        return total

    def layout(self,width):
        self.rect=(0,0,width,self.height())
        if not self.items:
            self.empty.width=width
            self.dirty=False
            return
        shared=sum(item.min_width() for item in self.items)
        # give every labelled cell an equal share of the width left
        # over by the empty cell, never smaller than its content
        share=max((width-self.empty.min_width())//len(self.items),0)
        extra=width-self.empty.min_width()-shared*len(self.items)
        if extra<0:
            share=max(0,share+extra//len(self.items))
            extra=0
        x=0
        for item in self.items:
            w=max(share,item.min_width())
            item.rect=pygame.Rect(x,0,w,self.height()-4)
            item.width=w
            x+=w
        self.empty.rect=pygame.Rect(x,0,width-x-1,self.height()-4)
        self.empty.width=width-x-1
        self.dirty=False

    def draw(self,surface,x=0,y=0,width=None):
        self.layout(width if width is not None else self.rect[2])
        bg=self.empty.default_bg
        pygame.draw.rect(surface,bg,(x,y,self.rect[2],self.rect[3]))
        for item in self.items:
            item.draw(surface,item.rect.move((x,y+2)),border=True)
        self.empty.draw(surface,self.empty.rect.move((x,y+2)),border=True)
