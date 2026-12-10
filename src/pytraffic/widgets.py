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

## pygame rewrite (M2): the gtk widget set used by the old game.py and
## the libglade dialogs (menu bar with radio/check items, toolbar,
## buttons, check buttons, entries, lists, modal dialogs) is replaced by
## this small pure-pygame widget kit.  Widgets draw themselves onto a
## target surface and consume pygame events; a modal dialog pumps its
## host application (anything exposing a pump() method, i.e. Game)
## until it is closed.

import pygame

# classic gtk-ish palette
WIDGET_BG=(212,208,200)
WIDGET_LIGHT=(255,255,255)
WIDGET_DARK=(64,64,64)
WIDGET_BLACK=(0,0,0)
WIDGET_GRAY=(128,128,128)
TITLE_BG=(80,80,120)
DIALOG_BG=(236,233,216)
SELECT_BG=(49,106,197)
SHADOW=(0,0,0)

# UI text scale.  The 2005-era pixel sizes are tiny on HiDPI screens;
# every font request goes through font(), so this single multiplier
# scales the menu bar, toolbar, status bar and dialogs coherently.
# It can be overridden per user with a "ui_font_scale = <float>" line
# in the config file (picked up by Game._apply_font_scale).
font_scale=2.0

_fonts={}

# Text is positioned with rendered-rect anchors (get_rect(midleft=...,
# midtop=..., center=...)) and lines stack by get_linesize(): pygame 2
# renders each string into a surface of its own bounding box, which is
# get_linesize() tall but differs from get_height()/size()[1] -- manual
# arithmetic on those makes text sit low and lines overlap.

def font(size=14,bold=False):
    key=(size,bold)
    f=_fonts.get(key)
    if f is None:
        f=pygame.font.Font(None,max(1,int(round(size*font_scale))))
        f.set_bold(bold)
        _fonts[key]=f
    return f

def set_font_scale(scale):
    """Change the UI text scale (fonts are cached, so the cache must
    go).  Call before widgets are built, e.g. at game startup."""
    global font_scale
    font_scale=max(0.5,min(float(scale),4.0))
    _fonts.clear()

def wrap_text(text,font_obj,maxwidth):
    """Word-wrap text to a given pixel width. Returns a list of lines.
    A single word wider than maxwidth (a long URL or path) is
    hard-broken at the pixel that fits, so it can never overflow the
    widget it is drawn into."""
    lines=[]
    for raw in text.split("\n"):
        if not raw:
            lines.append("")
            continue
        current=""
        for word in raw.split(" "):
            if word and font_obj.size(word)[0]>maxwidth:
# unbreakable word: flush the pending line, then slice the word into
# maxwidth-sized chunks (binary search for the longest fitting prefix)
                if current:
                    lines.append(current)
                    current=""
                while font_obj.size(word)[0]>maxwidth:
                    lo,hi=1,len(word)
                    while lo<hi:
                        mid=(lo+hi+1)//2
                        if font_obj.size(word[:mid])[0]<=maxwidth:
                            lo=mid
                        else:
                            hi=mid-1
                    lines.append(word[:lo])
                    word=word[lo:]
                current=word
                continue
            candidate=word if not current else current+" "+word
            if font_obj.size(candidate)[0]<=maxwidth or not current:
                current=candidate
            else:
                lines.append(current)
                current=word
        lines.append(current)
    return lines


def render_button_face(surface,rect,pressed=False,flat=False):
    """Paint a classic bevelled widget face onto surface at rect."""
    surface.fill(WIDGET_BG,rect)
    if flat:
        return
    if pressed:
        light,dark=WIDGET_DARK,WIDGET_LIGHT
    else:
        light,dark=WIDGET_LIGHT,WIDGET_DARK
    pygame.draw.line(surface,light,rect.topleft,(rect.right-1,rect.top))
    pygame.draw.line(surface,light,rect.topleft,(rect.left,rect.bottom-1))
    pygame.draw.line(surface,dark,(rect.left,rect.bottom-1),(rect.right-1,rect.bottom-1))
    pygame.draw.line(surface,dark,(rect.right-1,rect.top),(rect.right-1,rect.bottom-1))


class Widget:
    def __init__(self):
        self.rect=pygame.Rect(0,0,0,0)
        self.sensitive=True
        self.visible=True

    def set_sensitive(self,value):
        self.sensitive=bool(value)

    def draw(self,surface):
        pass

    def handle_event(self,event):
        return False


class Button(Widget):
    def __init__(self,label,callback,padding=10,size=14,default=False):
        Widget.__init__(self)
        self.label=label
        self.callback=callback
        self.font_obj=font(size)
        w,h=self.font_obj.size(label)
        self.rect.w=w+2*padding
# a font-metric height, not per-label glyph height: buttons in one row
# keep equal heights whatever the label contains
        self.rect.h=self.font_obj.get_linesize()+8
        self.default=default   # activated by Enter in the dialog
        self.pressed=False

    def draw(self,surface):
        if not self.visible:
            return
        render_button_face(surface,self.rect,pressed=self.pressed)
        if self.default and self.sensitive:
# the classic gtk default-button ring: a dark line just inside the
# bevel
            pygame.draw.rect(surface,WIDGET_BLACK,
                             self.rect.inflate(-6,-6),1)
        color=WIDGET_GRAY if not self.sensitive else WIDGET_BLACK
        text=self.font_obj.render(self.label,True,color)
        surface.blit(text,text.get_rect(center=self.rect.center))

    def handle_event(self,event):
        if not (self.visible and self.sensitive):
            return False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            inside=self.rect.collidepoint(event.pos)
            self.pressed=inside
            return inside
        if event.type==pygame.MOUSEBUTTONUP and event.button==1:
            inside=self.rect.collidepoint(event.pos)
            was=self.pressed
            self.pressed=False
            if was and inside:
                self.callback(self)
                return True
        return False


class CheckButton(Widget):
    """Checkable button (gtk GtkCheckButton equivalent used in the
    music dialog)."""

    def __init__(self,label,checked=False,size=14):
        Widget.__init__(self)
        self.label=label
        self.font_obj=font(size)
        self.checked=checked
        w,h=self.font_obj.size(label)
        self.rect.w=w+36
        self.rect.h=self.font_obj.get_linesize()+6

    def get_active(self):
        return self.checked

    def set_active(self,value):
        self.checked=bool(value)

    def draw(self,surface):
        if not self.visible:
            return
        color=WIDGET_GRAY if not self.sensitive else WIDGET_BLACK
        box=pygame.Rect(self.rect.x+4,self.rect.centery-7,14,14)
        surface.fill((255,255,255),box)
        pygame.draw.rect(surface,WIDGET_DARK,box,1)
        if self.checked:
            pygame.draw.line(surface,WIDGET_BLACK,
                             (box.x+3,box.y+7),(box.x+6,box.y+11),2)
            pygame.draw.line(surface,WIDGET_BLACK,
                             (box.x+6,box.y+11),(box.x+12,box.y+3),2)
        text=self.font_obj.render(self.label,True,color)
        surface.blit(text,text.get_rect(midleft=(self.rect.x+26,
                                                 self.rect.centery)))

    def handle_event(self,event):
        if not (self.visible and self.sensitive):
            return False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 \
           and self.rect.collidepoint(event.pos):
            self.checked=not self.checked
            return True
        return False


class Entry(Widget):
    """Single line text entry (gtk GtkEntry equivalent): a caret that
    can be moved with Left/Right/Home/End (or placed by clicking),
    insertion at the caret, Backspace/Delete.  When the text overflows
    the field the view follows the caret."""

    def __init__(self,text="",width=300,on_activate=None,size=14):
        Widget.__init__(self)
        self.text=text
        self.font_obj=font(size)
        self.caret=len(text)    # insertion position within self.text
        self.on_activate=on_activate
        self.focused=False
        self.rect.w=width
        self.rect.h=self.font_obj.get_linesize()+8
        self._start=0           # first visible character (set in draw)

    def get_text(self):
        return self.text

    def set_text(self,text):
        self.text=text
        self.caret=len(text)

    def draw(self,surface):
        if not self.visible:
            return
        surface.fill((255,255,255),self.rect)
        pygame.draw.rect(surface,WIDGET_DARK,self.rect,1)
# keep the caret in view: drop characters from the front while the
# text before the caret overflows (the 2005 widget always showed the
# tail; now the view follows the caret)
        maxw=self.rect.w-12
        start=0
        while start<self.caret and \
              self.font_obj.size(self.text[start:self.caret])[0]>maxw:
            start+=1
        self._start=start
        shown=self.text[start:]
        text=self.font_obj.render(shown,True,WIDGET_BLACK)
        clip=surface.get_clip()
        surface.set_clip(self.rect)
        tr=text.get_rect(midleft=(self.rect.x+5,self.rect.centery))
        surface.blit(text,tr)
        if self.focused and pygame.time.get_ticks()%800<400:
            cx=self.rect.x+5+self.font_obj.size(shown[:self.caret-start])[0]
            pygame.draw.line(surface,WIDGET_BLACK,
                             (cx,tr.top+1),(cx,tr.bottom-1),2)
        surface.set_clip(clip)

    def handle_event(self,event):
        if not (self.visible and self.sensitive):
            return False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            self.focused=self.rect.collidepoint(event.pos)
            if self.focused:
# place the caret at the clicked character boundary
                rel=event.pos[0]-self.rect.x-5
                caret=self._start
                while caret<len(self.text) and \
                      self.font_obj.size(
                          self.text[self._start:caret+1])[0]<rel:
                    caret+=1
                self.caret=caret
            return self.focused
        if event.type==pygame.KEYDOWN and self.focused:
            if event.key==pygame.K_RETURN:
                if self.on_activate:
                    self.on_activate(self)
                return True
            if event.key==pygame.K_BACKSPACE:
                if self.caret>0:
                    self.text=self.text[:self.caret-1]+self.text[self.caret:]
                    self.caret-=1
                return True
            if event.key==pygame.K_DELETE:
                if self.caret<len(self.text):
                    self.text=self.text[:self.caret]+self.text[self.caret+1:]
                return True
            if event.key==pygame.K_ESCAPE:
                self.focused=False
                return True
            if event.key==pygame.K_LEFT:
                self.caret=max(0,self.caret-1)
                return True
            if event.key==pygame.K_RIGHT:
                self.caret=min(len(self.text),self.caret+1)
                return True
            if event.key==pygame.K_HOME:
                self.caret=0
                return True
            if event.key==pygame.K_END:
                self.caret=len(self.text)
                return True
            if event.unicode and event.unicode.isprintable():
                self.text=self.text[:self.caret]+event.unicode+\
                          self.text[self.caret:]
                self.caret+=1
                return True
        return False


class ListBox(Widget):
    """Simple file list with keyboard/mouse selection (music browser)."""

    def __init__(self,on_activate=None,size=14):
        Widget.__init__(self)
        self.font_obj=font(size)
        self.entries=[]
        self.selected=-1
        self.on_activate=on_activate
        self.rect.w=340
        self.rect.h=220
        self._row_height=self.font_obj.get_linesize()+4

    def set_entries(self,entries):
        self.entries=list(entries)
        self.selected=-1

    def get_selected(self):
        if 0<=self.selected<len(self.entries):
            return self.entries[self.selected]
        return None

    def _first_visible(self):
        visible=self.rect.h//self._row_height
        if self.selected<0:
            return 0
        return max(0,min(self.selected-visible+1,len(self.entries)-visible))

    def draw(self,surface):
        if not self.visible:
            return
        surface.fill((255,255,255),self.rect)
        pygame.draw.rect(surface,WIDGET_DARK,self.rect,1)
        visible=self.rect.h//self._row_height
        first=self._first_visible()
        y=self.rect.y+2
        for i,entry in enumerate(self.entries[first:first+visible]):
            row_rect=pygame.Rect(self.rect.x+2,y,self.rect.w-4,self._row_height)
            if first+i==self.selected:
                pygame.draw.rect(surface,SELECT_BG,row_rect)
                color=(255,255,255)
            else:
                color=WIDGET_BLACK
            text=self.font_obj.render(entry,True,color)
            surface.blit(text,text.get_rect(midleft=(self.rect.x+8,
                                                      row_rect.centery)))
            y+=self._row_height

    def _row_at(self,pos):
        first=self._first_visible()
        index=(pos[1]-self.rect.y-2)//self._row_height+first
        if 0<=index<len(self.entries):
            return index
        return None

    def handle_event(self,event):
        if not (self.visible and self.sensitive):
            return False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 \
           and self.rect.collidepoint(event.pos):
            index=self._row_at(event.pos)
            if index is not None:
                self.selected=index
                if self.on_activate:
                    self.on_activate(self)
                return True
        if event.type==pygame.KEYDOWN:
            if event.key==pygame.K_UP:
                self.selected=max(0,self.selected-1)
                return True
            if event.key==pygame.K_DOWN:
                self.selected=min(len(self.entries)-1,self.selected+1)
                return True
            if event.key==pygame.K_RETURN and self.on_activate \
               and self.selected>=0:
                self.on_activate(self)
                return True
        return False


# ---------------------------------------------------------------- menubar

def strip_mnemonic(label):
    return label.replace("_","")

def accel_name(accel):
    """"<control>N" -> "Ctrl+N" for display."""
    if not accel:
        return ""
    name=""
    for token in accel.strip("<>").split(">"):
        if token=="control":
            name+="Ctrl+"
        elif token=="alt":
            name+="Alt+"
        elif token=="shift":
            name+="Shift+"
        elif token:
# keypad names etc. are conventionally upper case ("F11")
            name+=token.upper()
    return name


class MenuItem:
    """One entry of the menu bar.  The old code stored item factory
    widgets and called set_active/get_active/set_sensitive on them;
    those methods live here now."""

    def __init__(self,path,label,callback,action,kind,accel=None):
        self.path=path
        self.label=label
        self.callback=callback
        self.action=action
        self.kind=kind        # branch/item/radio/check/separator
        self.accel=accel
        self.radio_group=None
        self.active=False
        self.sensitive=True
        self.children=[]      # flattened contents of the dropdown
        self.indent=0
        self.bar=None         # set by MenuBar._register

    def get_active(self):
        return self.active

    def set_active(self,value):
        value=bool(value)
        # radio items switch off the other members of their group,
        # like gtk radio menu items
        if self.kind=="radio" and value and self.bar is not None:
            group=self.radio_group or self
            for other in self.bar.items:
                if other is not self and other.radio_group is group:
                    other.active=False
        self.active=value

    def set_sensitive(self,value):
        self.sensitive=bool(value)

    def __repr__(self):
        return "<MenuItem %s>" % self.path


class MenuBar(Widget):
    """Menu bar built from the old item-factory tuple format
    (path, accelerator, callback, action, type).

    Nested branches are rendered as indented sections inside their
    parent dropdown (touch-friendlier than submenus)."""

    def __init__(self,items,size=15):
        Widget.__init__(self)
        self.size=size
        self.font_obj=font(size)
        self.items=[]
        self._by_path={}
        self._top=[]
        self._build(items)
        self.open_item=None
        self.max_menu_height=None   # set by the owner window
        self.rect.h=self.font_obj.get_linesize()+8
        self.rect.w=max(self.font_obj.size(i.label)[0]+24 for i in self._top)

    def _attach(self,item,depth):
        """Attach to the (depth-1)-th branch on the stack, or top."""
        self._register(item)
        if depth==0:
            self._top.append(item)
        else:
            item.indent=depth
            self._top[-1].children.append(item)

    def _build(self,items):
        for path,accel,callback,action,kind in items:
            depth=path.count("/")-1
            if kind=="<Branch>":
                item=MenuItem(path,strip_mnemonic(path.rsplit("/",1)[1]),
                              None,None,"branch",accel)
                self._attach(item,depth)
                continue
            label=strip_mnemonic(path.rsplit("/",1)[1])
            if kind=="<Separator>":
                item=MenuItem(path,"",None,None,"separator")
            elif kind=="<ColumnBreak>":
                # the dropdown continues in a new column here
                item=MenuItem(path,"",None,None,"columnbreak")
            elif kind=="<RadioItem>":
                item=MenuItem(path,label,callback,action,"radio",accel)
                item.radio_group=item
            elif kind=="<CheckItem>":
                item=MenuItem(path,label,callback,action,"check",accel)
            elif kind is not None:
                # joins the radio group started at the path in `kind`
                item=MenuItem(path,label,callback,action,"radio",accel)
                item.radio_group=self._by_path.get(kind)
            else:
                item=MenuItem(path,label,callback,action,"item",accel)
            self._attach(item,depth)

    def _register(self,item):
        item.bar=self
        self.items.append(item)
        # the old item factory indexed widgets by the mnemonic-stripped
        # path ("/Settings/Warnings" for the tuple path
        # "/Settings/_Warnings")
        self._by_path[item.path.replace("_","")]=item

    def get_item(self,path):
        return self._by_path.get(path)

    # -- geometry -------------------------------------------------------
    def _label_rect(self,index):
        x=6
        for item in self._top[:index]:
            x+=self.font_obj.size(item.label)[0]+24
        w=self.font_obj.size(self._top[index].label)[0]+20
        return pygame.Rect(x,0,w,self.rect.h)

    def top_height(self):
        return self.rect.h

    def _row_height(self,item):
        if item.kind=="separator":
            return 9
        if item.kind=="columnbreak":
            return 0
        return self.font_obj.get_linesize()+8

    # The dropdown is split into side-by-side columns when it would be
    # taller than the window (the Settings menu holds 28 rows).  A
    # <ColumnBreak> item forces the split at its position.
    def _columns(self):
        available=self.max_menu_height or 100000
        columns=[]
        current=[]
        height=0
        for child in self.open_item.children:
            row_h=self._row_height(child)
            if child.kind=="columnbreak":
                if current:
                    columns.append(current)
                current=[]
                height=0
                continue
            if current and height+row_h>available:
                columns.append(current)
                current=[]
                height=0
            current.append(child)
            height+=row_h
        if current:
            columns.append(current)
        return columns

    def _column_width(self,children):
        w=140
        for c in children:
            if c.kind!="separator":
                row=self.font_obj.size(c.label)[0]+46+14*c.indent
# leave room for the keyboard-shortcut hint drawn on the right
                name=accel_name(c.accel)
                if name:
                    row+=self.font_obj.size(name)[0]+16
                w=max(w,row)
        return w

    def menu_rect(self):
        item=self.open_item
        if not item:
            return pygame.Rect(0,0,0,0)
        lr=self._label_rect(self._top.index(item))
        columns=self._columns()
        widths=[self._column_width(c) for c in columns]
        w=sum(widths)+8*(len(columns)-1)+4
        h=max(sum(self._row_height(c) for c in col)+6 for col in columns)
        return pygame.Rect(min(max(0,lr.x),max(0,self.rect.w-w)),
                           self.rect.h,w,h)

    # -- drawing ---------------------------------------------------------
    def draw(self,surface,mouse_pos=None):
        render_button_face(surface,self.rect,flat=True)
        for index,item in enumerate(self._top):
            r=self._label_rect(index)
            if item is self.open_item:
                pygame.draw.rect(surface,(168,168,188),r)
            elif mouse_pos and r.collidepoint(mouse_pos) and self.open_item:
                pygame.draw.rect(surface,(200,200,220),r)
            text=self.font_obj.render(item.label,True,WIDGET_BLACK)
            surface.blit(text,text.get_rect(center=r.center))
        if self.open_item:
            self._draw_menu(surface)

    def _draw_menu(self,surface):
        mrect=self.menu_rect()
        pygame.draw.rect(surface,(254,254,254),mrect)
        pygame.draw.rect(surface,WIDGET_DARK,mrect,1)
        columns=self._columns()
        x=mrect.x+2
        for col in columns:
            y=mrect.y+3
            colw=self._column_width(col)
            for child in col:
                h=self._row_height(child)
                if child.kind=="separator":
                    pygame.draw.line(surface,(160,160,160),
                                     (x+2,y+4),(x+colw-2,y+4))
                elif child.kind=="columnbreak":
                    pass
                elif child.kind=="branch":
                    text=self.font_obj.render(child.label,True,(100,100,100))
                    surface.blit(text,text.get_rect(
                        midleft=(x+6+14*child.indent,y+h//2)))
                else:
# the label column: 10 px after the radio/checkbox glyph, uniform for
# every row; plain items align with the labelled rows
                    color=WIDGET_GRAY if not child.sensitive else WIDGET_BLACK
                    text=self.font_obj.render(child.label,True,color)
                    surface.blit(text,text.get_rect(
                        midleft=(x+26+14*child.indent,y+h//2)))
# the glyph follows the row's indent, like the label: the gap between
# the radio/checkbox and its label is then uniform for every row
# (the glyph used to stay at the column edge while the label moved
# with the indent, which read as inconsistent spacing)
                    center=(x+10+14*child.indent,y+h//2)
                    if child.kind=="radio":
                        pygame.draw.circle(surface,color,center,6,1)
                        if child.active:
                            pygame.draw.circle(surface,color,center,3)
                    elif child.kind=="check":
                        box=pygame.Rect(center[0]-6,center[1]-6,12,12)
                        pygame.draw.rect(surface,WIDGET_DARK,box,1)
                        if child.active:
                            pygame.draw.line(surface,color,
                                             (box.x+2,box.y+6),
                                             (box.x+5,box.y+9),2)
                            pygame.draw.line(surface,color,
                                             (box.x+5,box.y+9),
                                             (box.x+10,box.y+2),2)
                    name=accel_name(child.accel)
                    if name:
                        hint=self.font_obj.render(name,True,(170,170,170))
                        surface.blit(hint,hint.get_rect(
                            midright=(x+colw-8,y+h//2)))
                y+=h
            x+=colw+8

    # -- events -----------------------------------------------------------
    def _row_at(self,pos):
        mrect=self.menu_rect()
        if not mrect.collidepoint(pos):
            return None
        columns=self._columns()
        x=mrect.x+2
        for col in columns:
            colw=self._column_width(col)
            if x<=pos[0]<x+colw+8:
                y=mrect.y+3
                for child in col:
                    h=self._row_height(child)
                    if y<=pos[1]<y+h:
                        return child
                    y+=h
                return None
            x+=colw+8
        return None

    def handle_event(self,event):
        if not self.visible:
            return False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            for index,item in enumerate(self._top):
                if self._label_rect(index).collidepoint(event.pos):
                    self.open_item=None if self.open_item is item else item
                    return True
            if self.open_item:
                row=self._row_at(event.pos)
                if row is not None and row.kind not in ("separator","branch"):
                    self._activate(row)
                elif row is None:
                    self.open_item=None
                return True
        return False

    def _activate(self,item):
        if not item.sensitive:
            return
        if item.kind=="radio":
            item.set_active(True)
        elif item.kind=="check":
            item.active=not item.active
        if item.kind not in ("radio","check"):
# plain actions (New, Choose Music, Show readme, ...) close the menu;
# radio and check items keep it open, so the user sees the check mark
# move and can toggle several settings without reopening the menu
            self.open_item=None
        if item.callback:
            item.callback(item.action,item)

    def close(self):
        self.open_item=None


# ---------------------------------------------------------------- toolbar

class Toolbar(Widget):
    def __init__(self):
        Widget.__init__(self)
        self.buttons=[]
        self.rect.h=0

    def add_button(self,label,callback,tip=None):
        b=Button(label,callback,padding=8,size=14)
        self.buttons.append(b)
        self.rect.h=b.rect.h+6
        return b

    def layout(self,x,y,width):
        self.rect.topleft=(x,y)
        bx=x+4
        for b in self.buttons:
            b.rect.topleft=(bx,y+3)
            bx+=b.rect.w+4
        self.rect.w=width
        self.rect.h=max([b.rect.h for b in self.buttons]+[0])+6

    def draw(self,surface,mouse_pos=None):
        render_button_face(surface,self.rect,flat=True)
        for b in self.buttons:
            b.draw(surface)

    def handle_event(self,event):
        handled=False
        for b in self.buttons:
            if b.handle_event(event):
                handled=True
        return handled


# --------------------------------------------------------------- dialogs

class Dialog:
    """Base class of the modal pygame windows that replace the four
    libglade dialogs and the gtk MessageDialogs."""

    def __init__(self,title):
        self.active=True
        self.result=None
        self.title=title
        self.font_obj=font(15)
        self.small_font=font(14)
        self.buttons=[]
        self.children=[]        # body widgets that take events
        self.default_button=None
        self.rect=pygame.Rect(0,0,300,200)

    def close(self,result):
        self.result=result
        self.active=False

    def show(self):
        """Show the dialog again after it was closed.  A dialog's
        active/result state is one-shot (set in the constructor and
        cleared by close()); re-usable dialogs -- the music chooser is
        opened from the menu any number of times -- must call this
        before running the modal loop, or the loop would return
        immediately."""
        self.active=True
        self.result=None

    def add_button(self,label,callback,padding=14,default=False):
        b=Button(label,callback,padding=padding,size=15,default=default)
        self.buttons.append(b)
        if default:
            self.default_button=b
        return b

    def add_child(self,widget):
        """Register a body widget (entry, check button, list box) so
        that it receives events while the dialog is up.  The body
        widgets draw themselves in draw_content(); without this they
        would be visible but dead to input."""
        self.children.append(widget)
        return widget

    def title_height(self):
        """Height of the title strip.  draw() and every draw_content()
        offset their body below it, so the number lives here once."""
        return self.font_obj.get_height()+8

    def content_height(self,width):
        """Override: height needed by the dialog body when drawn into
        a box of the given width -- the same box draw_content() will
        receive.  It must mirror draw_content() exactly and derive the
        vertical layout from font metrics (get_linesize()), so the
        dialog is sized to what it draws and text cannot run into the
        button row."""
        return 0

    def draw_content(self,surface,box):
        """Override: draw the dialog body inside `box`."""

    def layout(self,screen_size):
        self.rect.w=min(self.rect.w,screen_size[0]-16)
        title_h=self.title_height()
        self.rect.h=title_h+self.content_height(self.rect.w)+\
                    self._button_height()+12
        self.rect.h=min(self.rect.h,screen_size[1]-16)
        self.rect.topleft=(max(4,(screen_size[0]-self.rect.w)//2),
                           max(4,(screen_size[1]-self.rect.h)//2))
# the button band occupies the bottom _button_height() pixels (the
# +10 in _button_height splits into a 4 px top and a 6 px bottom
# margin): aligning the buttons by their bottoms would let the row
# eat button-height pixels of the content area above
        y=self.rect.bottom-6
        x=self.rect.right-8
# Button order: the GNOME HIG places the affirmative/default button at
# the far right and "Cancel" immediately left of it, with remaining
# buttons to the left -- which is exactly what the original author's
# glade files declare (GtkButtonBox END rows: [gtk-cancel, gtk-ok]).
# KDE/Qt differs (its KdeLayout puts the affirmative left); the review
# resolved this in favour of the author's/GNOME placement.
        if self.default_button is not None:
            ordered=[b for b in self.buttons
                     if b is not self.default_button and b.label!="Cancel"]
            for b in self.buttons:
                if b.label=="Cancel" or b is self.default_button:
                    ordered.append(b)
        else:
            ordered=list(self.buttons)
        for b in reversed(ordered):
            b.rect.bottomright=(x,y)
            x-=b.rect.w+8

    def _button_height(self):
        return max([b.rect.h for b in self.buttons]+[0])+10

    def draw(self,surface):
        screen=surface.get_size()
        self.layout(screen)
        overlay=pygame.Surface(screen)
        overlay.set_alpha(120)
        overlay.fill(SHADOW)
        surface.blit(overlay,(0,0))
        box=self.rect
        pygame.draw.rect(surface,DIALOG_BG,box)
        pygame.draw.rect(surface,WIDGET_DARK,box,1)
        pygame.draw.line(surface,WIDGET_LIGHT,box.topleft,(box.right-1,box.top))
        pygame.draw.line(surface,WIDGET_LIGHT,box.topleft,(box.left,box.bottom-1))
        title_rect=pygame.Rect(box.x,box.y,box.w,self.title_height())
        pygame.draw.rect(surface,TITLE_BG,title_rect)
        title=self.font_obj.render(self.title,True,(255,255,255))
        surface.blit(title,title.get_rect(midleft=(box.x+8,title_rect.centery)))
        self.draw_content(surface,box)
        for b in self.buttons:
            b.draw(surface)

    def handle_event(self,event):
        if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            self.close(False)
            return True
# body widgets first: a focused entry consumes Enter (it confirms via
# its own on_activate), the list box consumes the navigation keys
        for child in self.children:
            if child.handle_event(event):
                return True
        if event.type==pygame.KEYDOWN and \
           event.key in (pygame.K_RETURN,pygame.K_KP_ENTER):
# Enter activates the default button, as the gtk dialogs did (the
# glade files declare has_default on the affirmative button)
            default=self.default_button
            if default is not None and default.sensitive and \
               default.visible:
                default.callback(default)
                return True
        for b in self.buttons:
            if b.handle_event(event):
                return True
        return False


def run_modal(widget,window=None):
    """Run `widget` modally.  When `window` exposes a pump() (the Game
    object) the host loop keeps running (timers tick, screen updates);
    otherwise we fall back to a bare local loop -- which needs a
    legacy display surface (the game creates its window through the
    SDL2 Window API, so it always provides a pump())."""
    if hasattr(window,"pump"):
        return window.run_modal(widget)
    screen=pygame.display.get_surface()
    if screen is None:
        raise RuntimeError("run_modal needs a pump()-capable window "
                           "(e.g. the Game object)")
    while widget.active:
        for event in pygame.event.get():
            widget.handle_event(event)
        widget.draw(screen)
        pygame.display.flip()
        pygame.time.wait(20)
    return widget.result
