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

## pygame rewrite (M2): the libglade StatisticsWindow becomes a
## non-modal overlay panel on the main window (pygame has no separate
## top-level windows).  The statistics *data* still lives in
## GameState; this dialog only shows it and remembers whether it was
## visible across sessions.

import pygame
from . import widgets


class StatisticsDialog:
    def __init__(self,parent=None):
        self.visible=0
        self._visible=0
        self.statistics=None
        self.font_obj=widgets.font(15)
        self.title_font=widgets.font(16,bold=True)
        self.rect=pygame.Rect(0,0,0,0)
        self.close_button=widgets.Button("Close",self._on_close)
        self.dirty=True

    def _on_close(self,button):
        self.hide()

    def layout(self,screen):
        rows=[(t,self.statistics[t]) for t in
              ("Intermediate","Advanced","Expert")] \
             if self.statistics else []
        w=max([self.title_font.size("Statistics")[0]]+
              [self.font_obj.size("%s  Solved: %s / Total: %s" %
               (t,s['Solved'],s['Total']))[0] for t,s in rows]+[220])+40
        w=min(w,screen[0]-16)
        row_h=self.font_obj.get_linesize()+10
        h=(10+self.title_font.get_linesize()+8+
           len(rows)*row_h+self.close_button.rect.h+16)
        h=min(h,screen[1]-16)
        self.rect=pygame.Rect(max(4,(screen[0]-w)//2),max(4,(screen[1]-h)//2),
                              w,h)
        self.close_button.rect.bottomright=(self.rect.right-8,
                                            self.rect.bottom-8)

    def show(self):
        self.visible=1
        self._visible=1
        self.dirty=True

    def hide(self,*args):
        self.visible=0
        self._visible=0
        self.dirty=True
        return True

    def save_bag(self,propertybag):
        propertybag['statistics']=self._visible

    def default_bag(self,propertybag):
        propertybag['statistics']=0

    def load_bag(self,propertybag):
        self.visible=propertybag['statistics']
        if self.visible:
            self.show()
        else:
            self.hide()

    def update_statistics(self,statistics):
        self.statistics=statistics
        self.dirty=True

    def draw(self,surface):
        if not self.visible:
            return
        screen=surface.get_size()
        self.layout(screen)
        pygame.draw.rect(surface,widgets.DIALOG_BG,self.rect)
        pygame.draw.rect(surface,widgets.WIDGET_DARK,self.rect,1)
        pygame.draw.line(surface,widgets.WIDGET_LIGHT,self.rect.topleft,
                         (self.rect.right-1,self.rect.top))
        pygame.draw.line(surface,widgets.WIDGET_LIGHT,self.rect.topleft,
                         (self.rect.left,self.rect.bottom-1))
        title=self.title_font.render("Statistics",True,widgets.WIDGET_BLACK)
        surface.blit(title,title.get_rect(
            midleft=(self.rect.x+12,
                     self.rect.y+10+self.title_font.get_linesize()//2)))
        row_h=self.font_obj.get_linesize()+10
        y=self.rect.y+10+self.title_font.get_linesize()+8
        if self.statistics:
            for type,stats in (("Intermediate",self.statistics["Intermediate"]),
                               ("Advanced",self.statistics["Advanced"]),
                               ("Expert",self.statistics["Expert"])):
                text=self.font_obj.render(
                    "%s  Solved: %s / Total: %s" %
                    (type,stats['Solved'],stats['Total']),
                    True,widgets.WIDGET_BLACK)
                surface.blit(text,text.get_rect(midleft=(self.rect.x+24,
                                                          y+row_h//2)))
                y+=row_h
        self.close_button.draw(surface)

    def handle_event(self,event):
        """Consume events inside the panel; clicks outside are left to
        the game (the panel is non-modal)."""
        if not self.visible:
            return False
        if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            self.hide()
            return True
        if event.type in (pygame.MOUSEBUTTONDOWN,pygame.MOUSEBUTTONUP) \
           and self.rect.collidepoint(event.pos):
            self.close_button.handle_event(event)
            return True
        return False
