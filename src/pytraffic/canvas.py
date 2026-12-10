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

## pygame rewrite (M2).  The old gtk.gdk.DrawingArea canvas becomes a
## plain surface with a sprite list; the event model (stringly typed
## events, item handler registries, mouse-over tracking, world/screen
## coordinate transforms, alpha-channel hit testing) is preserved from
## the original code.  Differences forced by pygame:
##
## - there are no expose/invalid-rect callbacks; refresh() just marks
##   the canvas dirty and the owner redraws it once per loop iteration,
## - there is no notion of an offscreen size request; pack() normalizes
##   the world-to-screen transform so that all bounding boxes have
##   non-negative coordinates and sizes the canvas surface exactly,
## - cursors are pygame system cursors.

import ast
import pygame
from . import affine_2d as Affine2D
from . import theme_engine as ThemeEngine
from . import timer as Timer

DUMMY=0
IMAGE=1

# event type constants (replacing the gtk.gdk.* constants)
BUTTON_PRESS=1
MOTION_NOTIFY=2
ENTER_NOTIFY=3
LEAVE_NOTIFY=4
BUTTON_RELEASE=5

CURSOR_HAND=pygame.SYSTEM_CURSOR_HAND
CURSOR_ARROW=pygame.SYSTEM_CURSOR_ARROW


class FakeEvent:
    """A synthetic event: the item handlers receive these, just like
    the old gtk events."""
    type=None
    x=0.0
    y=0.0
    button=0
    state=0


class SmartRectangle:
    """Replacement of gtk.gdk.Rectangle.  Coordinates are integers;
    union/intersect follow the gdk rectangle semantics (an empty
    rectangle at (0,0) extends the union to the origin, which is why
    pack() may need to shift the transform)."""

    def __init__(self,x=0,y=0,width=0,height=0):
        x=int(x+0.5)
        y=int(y+0.5)
        self.x=x
        self.y=y
        self.width=int(width)
        self.height=int(height)

    def translate(self,s,t):
        self.x=self.x+s
        self.y=self.y+t
        return self

    def copy(self):
        return SmartRectangle(self.x,self.y,self.width,self.height)

    def union(self,rectangle):
        x=min(self.x,rectangle.x)
        y=min(self.y,rectangle.y)
        right=max(self.x+self.width,rectangle.x+rectangle.width)
        bottom=max(self.y+self.height,rectangle.y+rectangle.height)
        return SmartRectangle(x,y,max(0,right-x),max(0,bottom-y))

    def intersect(self,rectangle):
        x=max(self.x,rectangle.x)
        y=max(self.y,rectangle.y)
        right=min(self.x+self.width,rectangle.x+rectangle.width)
        bottom=min(self.y+self.height,rectangle.y+rectangle.height)
        if right<=x or bottom<=y:
            return SmartRectangle(0,0,0,0)
        return SmartRectangle(x,y,right-x,bottom-y)

    def contains(self,x,y):
        return self.x <= x and x < self.x+self.width and \
               self.y <= y and y < self.y+self.height

    def is_empty(self):
        return self.x==0 and self.y==0 and self.width==0 and self.height==0

    def __str__(self):
        return "(%s,%s,%s,%s)" % (self.x,self.y,self.width,self.height)


empty=SmartRectangle(0,0,0,0)

# Some conventions.
# Screen coordinates are always non-negative. Things with strictly negative
# coordinates are ignored. In other words there is no notion of a viewport.
# Bounding boxes are always in screen coordinates.
# Other coordinates are normally world coordinates unless otherwise
# specified.
# Mouse pointers (in events) are screen coordinates.


class CanvasItem:

    def __init__(self):
        self.type=DUMMY
        self.bbox=empty.copy()
        self.event_handlers={}
        self.canvas=None
        self.cursor=None

    def _add(self,canvas,x,y,tag):
        self.canvas=canvas
        self.x=x
        self.y=y
        self.tag=tag

    def set_coords(self,x,y):
#       self.basepointx_rel_screen and self.basepointy_rel_screen
#       give the relative position of the base point with respect to the
#       origin of the bounding box in screen coordinates. They should be
#       defined in a subclass. It seems we cannot compute them on the fly
#       using the current basepoint and bounding box since this would
#       accumulate rounding errors.

        if not self.bbox.is_empty():
            bbox_orig=self.bbox.copy()
            x_screen, y_screen=self.canvas.convert_to_screen_coordinates(\
                                              x,y)
            self.bbox=SmartRectangle(x_screen-self.basepointx_rel_screen,
                                     y_screen-self.basepointy_rel_screen,
                                     self.bbox.width,
                                     self.bbox.height)
            clip_rectangle=bbox_orig.union(self.bbox)
        else:
            clip_rectangle=empty
        self.canvas.refresh(clip_rectangle)
        self.canvas.handle_mouse_over()
        self.x=x
        self.y=y


    def move(self,s,t):
        self.set_coords(self.x+s,self.y+t)

    def get_coords(self):
        return (self.x,self.y)

    def draw(self,clip_rectangle):
        pass

# for debugging purposes
    def draw_bbox(self):
        pygame.draw.rect(self.canvas.surface,(255,0,0),
                         (self.bbox.x,self.bbox.y,
                          self.bbox.width,self.bbox.height),4)

    def get_bbox(self):
        return self.bbox

    def get_type(self):
        return self.type

# should be overridden
# note the use of screen coordinates
    def contains(self,x_screen,y_screen):
        return False

    def connect(self,event_type,function):
        if event_type not in self.event_handlers:
            self.event_handlers[event_type]=[function]
        else:
            self.event_handlers[event_type].append(function)

    def handle_event(self,event_type,event):
        if event_type=="enter_notify_event":
            self.canvas.set_cursor(self.cursor)
        elif  event_type=="leave_notify_event":
            self.canvas.set_cursor(None)

        if event_type not in self.event_handlers:
            return False
        else:
            handled=False
            for handler in self.event_handlers[event_type]:
                handled=handler(self,event)
                if handled==True:
                    break
            return handled

    def set_cursor(self,cursor):
        self.cursor=cursor
        if self.canvas and self.canvas.under_mouse is self:
            self.canvas.set_cursor(cursor)


# Specifies an image on screen.  No coordinate transform is applied to
# it: the specified image should be pregenerated (the themes ship
# pre-rotated/perspectified car images together with basepoints).
# Note that generally coordinates are still world coordinates.

class ScreenImageItem(CanvasItem):

# base point is specified in screen coordinates!
# image is a pygame surface.

    def __init__(self,image,basepointx=0,basepointy=0):
        CanvasItem.__init__(self)
        self.type=IMAGE
        self.image=image
        self.bbox.width=image.get_width()
        self.bbox.height=image.get_height()
        self.basepointx=basepointx
        self.basepointy=basepointy
        self.basepointx_rel_screen=basepointx
        self.basepointy_rel_screen=basepointy

# (x_screen,y_screen) are specified in screen coordinates!

    def _hitmask(self):
        mask=getattr(self,"_mask",None)
        if mask is None:
            mask=pygame.mask.from_surface(self.image,127)
            self._mask=mask
        return mask

# (x,y) is specified in world coordinates!

    def _add(self,canvas,x,y,tag):
        self.canvas=canvas
        self.x=x
        self.y=y
        self.tag=tag
        x_screen,y_screen=self.canvas.convert_to_screen_coordinates(x,y)
        x_screen=int(x_screen+0.5)
        y_screen=int(y_screen+0.5)
        self.bbox.x=x_screen-self.basepointx
        self.bbox.y=y_screen-self.basepointy


    def draw(self,clip_rectangle):
        self.canvas.surface.blit(self.image,
                                 (self.bbox.x,self.bbox.y))

# here we use screen coordinates.
    def contains(self,x_screen,y_screen):
# sanity check!
        x_screen,y_screen=int(x_screen+0.5),int(y_screen+0.5)
        x_screen,y_screen=x_screen-self.bbox.x,y_screen-self.bbox.y
        if x_screen>=0 and x_screen<self.bbox.width and \
           y_screen>=0 and y_screen<self.bbox.height:
            try:
                if self.image.get_alpha() is not None:
                    alpha=self.image.get_at((x_screen,y_screen))[3]
                else:
                    alpha=255
            except IndexError:
                alpha=0
            if alpha!=0:
                return True
        return False


# This contains a lot of overlap with the constructor.
# Originally the common code was refactored but then it was
# hard to read.

    def set_image(self,image,basepointx=None,basepointy=None):
        if basepointx==None:
            basepointx=self.basepointx
        if basepointy==None:
            basepointy=self.basepointy
        old_bbox=self.bbox.copy()
        self.image=image
        self._mask=None
        self.bbox.width=image.get_width()
        self.bbox.height=image.get_height()
        self.bbox.x=old_bbox.x+self.basepointx-basepointx
        self.bbox.y=old_bbox.y+self.basepointy-basepointy
        self.basepointx=basepointx
        self.basepointy=basepointy
        self.basepointx_rel_screen=basepointx
        self.basepointy_rel_screen=basepointy
        if self.canvas!=None:
            self.canvas.refresh(self.bbox.union(old_bbox))


class Canvas:
    def __init__(self):
        self.objects=[]
        self.selection=None
        self.under_mouse=None
        self._pointer_cache=None
        self.event_handlers={}
        self.mb=SmartRectangle(0,0,0,0)
        self.surface=None
        self.size=(0,0)
        self.dirty=True
        # white margin around the content (Canvas.draw fills white);
        # the arena sets this so the board gets a frame
        self.padding=0
        self.set_world_to_screen_transform(Affine2D.identity_affine)

    def refresh(self,clip_rectangle=None):
        self.dirty=True

# Note the nature of the old "set_size_request".
# As stated above we ignore things with negative coordinates -- pack()
# shifts the transform so that this never bites us.

    def add(self,x,y,object,tag=None):
        object._add(self,x,y,tag)
        self.objects.append(object)
        self._update_mb()
        self.handle_mouse_over()
        self.refresh(object.get_bbox())

    def _update_mb(self):
        mb=SmartRectangle(0,0,0,0)
        for object in self.objects:
            mb=mb.union(object.get_bbox())
        self.mb=mb
        width=max(0,mb.x+mb.width)+self.padding
        height=max(0,mb.y+mb.height)+self.padding
        if self.surface is None or (width,height)!=self.size:
            self.size=(width,height)
            self.surface=pygame.Surface((max(1,width),max(1,height)))
        self.dirty=True

# This makes the size of the canvas as small as possible, in such a way
# that the bounding boxes of all objects are visible. Note that
# we ignore things with negative coordinates: when the union of the
# bounding boxes starts before the origin (a theme whose transformed
# background lands a few pixels left of the transform origin) the
# world-to-screen transform is shifted so that everything fits.

    def pack(self):
        mb=SmartRectangle(0,0,0,0)
        for object in self.objects:
            mb=mb.union(object.get_bbox())
        shift_x=-mb.x if mb.x<0 else 0
        shift_y=-mb.y if mb.y<0 else 0
        if shift_x or shift_y:
            self.set_world_to_screen_transform(\
                Affine2D.multiply_affine(
                    Affine2D.translation_affine((shift_x,shift_y)),
                    self.world_to_screen))
            for object in self.objects:
                object._add(self,object.x,object.y,object.tag)
        self._update_mb()

    def remove(self,object):
        clip_rectangle=object.get_bbox()
        self.objects.remove(object)
        if object==self.selection:
            self.selection=None
        self.handle_mouse_over()
        self.refresh(clip_rectangle)

    def lift(self,object):
        clip_rectangle=object.get_bbox()
        self.objects.remove(object)
        self.objects.append(object)
        self.handle_mouse_over()
        self.refresh(clip_rectangle)

    def draw(self):
        surface=self.surface
        surface.fill((255,255,255))
        for object in self.objects:
            object.draw(None)
        self.dirty=False

# (x_screen,y_screen) are screen coordinates
    def find_object(self,x_screen,y_screen):
        count=len(self.objects)
        for i in range(0,count):
            object=self.objects[count-1-i]
            if object.contains(x_screen,y_screen):
                return object
        return None

    def connect(self,event_type,function):
        if event_type not in self.event_handlers:
            self.event_handlers[event_type]=[function]
        else:
            self.event_handlers[event_type].append(function)

    def handle_event(self,event_type,event):
        if event_type not in self.event_handlers:
            return False
        else:
            handled=False
            for handler in self.event_handlers[event_type]:
                handled=handler(self,event)
                if handled==True:
                    break
            return handled

# the following are called by the widget that owns the mouse

    def button_press(self,x,y,button):
        e=FakeEvent()
        e.type=BUTTON_PRESS
        e.x=x
        e.y=y
        e.button=button
        self._pointer_cache=(x,y)
        object=self.find_object(x,y)
        if not object:
            handled=False
        else:
            self.selection=object
# this does not handle double clicks entirely correctly
# too difficult to change!
            handled=object.handle_event("button_press_event",e)
        if handled==False:
            return self.handle_event("button_press_event",e)
        return True

    def button_release(self,x,y,button):
        e=FakeEvent()
        e.type=BUTTON_RELEASE
        e.x=x
        e.y=y
        e.button=button
        if not self.selection:
            handled=False
        else:
            handled=self.selection.handle_event("button_release_event",e)
            self.selection=None
        if handled==False:
            return self.handle_event("button_release_event",e)
        return True

    def release_selection(self):
        """Drop the current selection as if its button were released.

        Called when a button-up may have been lost (the pointer left
        the window, or focus was stolen mid-drag): without this a
        half-finished drag sticks to the pointer and the board feels
        dead.  The release handler snaps the car to the nearest grid
        point, so the interaction ends cleanly."""
        if self.selection is None:
            return False
        e=FakeEvent()
        e.type=BUTTON_RELEASE
        e.x=0
        e.y=0
        e.button=0
        selection=self.selection
        self.selection=None
        return selection.handle_event("button_release_event",e)

    def motion(self,x,y):
        e=FakeEvent()
        e.type=MOTION_NOTIFY
        e.x=float(x)
        e.y=float(y)
        self._pointer_cache=(x,y)
        self.handle_mouse_over()
        if not self.selection:
            handled=False
        else:
            handled=self.selection.handle_event("motion_notify_event",e)
        if handled==False:
            return self.handle_event("motion_notify_event",e)
        return True

    def pointer_left(self):
        self._pointer_cache=None
        if self.under_mouse:
            self.under_mouse.handle_event("leave_notify_event",None)
            self.under_mouse=None
            self.set_cursor(CURSOR_ARROW)

    def handle_mouse_over(self):
        if not self._pointer_cache:
            return
        else:
            x,y=self._pointer_cache
        object=self.find_object(x,y)
        e=FakeEvent()
        e.x=x
        e.y=y
        handled_leave=False
        handled_enter=False
        if object!=self.under_mouse:
            if self.under_mouse:
                e.type=LEAVE_NOTIFY
                handled_leave=self.under_mouse.handle_event(\
                    "leave_notify_event",e)
            if object:
                e.type=ENTER_NOTIFY
                handled_enter=object.handle_event(\
                    "enter_notify_event",e)
            self.under_mouse=object
            return handled_leave or handled_enter
        return False

    def get_under_mouse(self):
        return self.under_mouse

    def set_cursor(self,cursor):
        try:
            if cursor:
                pygame.mouse.set_cursor(cursor)
            else:
                pygame.mouse.set_cursor(CURSOR_ARROW)
        except (pygame.error,TypeError):
            pass

    def set_world_to_screen_transform(self,transform):
        self.world_to_screen=transform
        self.screen_to_world=Affine2D.inverse_affine(transform)

    def convert_to_screen_coordinates(self,x,y):
        return Affine2D.multiply_affine_vector(self.world_to_screen,(x,y))

    def convert_to_world_coordinates(self,x_screen,y_screen):
        return Affine2D.multiply_affine_vector(self.screen_to_world,
                                               (x_screen,y_screen))


class TestApp:
    """Small debug harness: shows the DeLuxe3D background and two
    cars; the red car can be dragged around.  Run with
    `python -m pytraffic.canvas` from a python console."""

    def __init__(self):
        pygame.init()
        self.canvas=Canvas()
        themefind=ThemeEngine.ThemeEngine()
        themefind.settheme('DeLuxe3D')
        f=open(themefind.find_transform())
        worldtoscreen=ast.literal_eval(f.read())
        f.close()
        image=pygame.image.load(\
            themefind.find_background('background'))
        f=open(themefind.find_background_basepoints(),"r")
        bpx,bpy=ast.literal_eval(f.read())['background.png']
        f.close()
        self.canvas.set_world_to_screen_transform(worldtoscreen)
        image_object=ScreenImageItem(image,bpx,bpy)
        self.canvas.add(0,0,image_object)
        image_car2=pygame.image.load(\
            themefind.find_car_image(True,True,'3'))
        f=open(themefind.find_car_basepoints(),"r")
        basepoints=ast.literal_eval(f.read())
        bpx,bpy=basepoints['carHTN3.png']
        f.close()
        self.image_object_car2=ScreenImageItem(image_car2,bpx,bpy)
        self.image_object_car2.set_cursor(CURSOR_HAND)
        image_car=pygame.image.load(\
            themefind.find_car_image(0,0,'red'))
        bpx,bpy=basepoints['carNred.png']
        self.image_object_car=ScreenImageItem(image_car,bpx,bpy)
        self.image_object_car2.connect("button_press_event",self.startdrag)
        self.image_object_car2.connect("motion_notify_event",self.drag)
        self.image_object_car2.connect("button_release_event",self.enddrag)
        self.canvas.add(210,10,self.image_object_car)
        self.canvas.add(110,210,self.image_object_car2)
        self.canvas.pack()
        window=pygame.display.set_mode(self.canvas.size)
        pygame.display.set_caption("PyTraffic canvas test")
        self.window=window
        self._render()

    def _render(self):
        self.canvas.draw()
        self.window.blit(self.canvas.surface,(0,0))
        pygame.display.flip()

    def pump(self):
        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                pygame.quit()
                raise SystemExit
            elif event.type==pygame.MOUSEBUTTONDOWN:
                self.canvas.button_press(*event.pos,event.button)
            elif event.type==pygame.MOUSEBUTTONUP:
                self.canvas.button_release(*event.pos,event.button)
            elif event.type==pygame.MOUSEMOTION:
                self.canvas.motion(*event.pos)
        self.canvas.draw()
        self.window.blit(self.canvas.surface,(0,0))
        pygame.display.flip()

    def startdrag(self,widget,event):
        self.xorg, self.yorg=\
                 self.canvas.convert_to_world_coordinates(event.x,event.y)
        return True

    def drag(self,widget,event):
        x,y=self.canvas.convert_to_world_coordinates(event.x,event.y)
        widget.move(x-self.xorg,y-self.yorg)
        self.xorg=x
        self.yorg=y
        return True

    def enddrag(self,widget,event):
        print("Well done!")
        return True


if __name__=='__main__':
    a=TestApp()
    while True:
        a.pump()
        pygame.time.wait(20)
