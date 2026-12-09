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

## pygame rewrite (M2): images are pygame Surfaces instead of gtk
## Images/pixbufs.  The old PixmapCache (render_pixmap_and_mask, used to
## build clip masks for gdk blits) has no pygame equivalent and is gone:
## ScreenImageItem blits with per-pixel alpha directly.

import pygame
from . import cache as Cache

class ImageCache(Cache.Cache):
    def __init__(self):
        Cache.Cache.__init__(self,self.__factory)

    def __factory(self,filename):
        image=pygame.image.load(filename)
        if image.get_alpha() is not None:
            image=image.convert_alpha()
        else:
            image=image.convert()
        return image

    def getimage(self,filename):
        return self.getitem(filename)
