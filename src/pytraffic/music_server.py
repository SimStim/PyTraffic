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

## pygame rewrite (M2): the gobject.GObject property/signal machinery
## is replaced by a plain object with a connect() registry.  The
## service boundary is unchanged: MusicServer takes the SoundServer
## instance as a constructor argument and talks to it through
## sound_works() and its mixer.  (The mixer itself is still the
## _sdl_mixer binding until M3 replaces it with pygame.mixer.)

from . import timer as Timer, chooser as Chooser
from . import misc as Misc
from . import property_bag as PropertyBag

FREE=0
BUSY=1

np=Misc.normalize_path

class MusicServer:
    def __init__(self,sound_server):
        self.event_handlers={}
        self._playing=0
        self._status=FREE
        self._strategy=Chooser.REPEAT
        self._recursive=False
        self._use_extensions=True
        self._idler=Timer.Idler()
        self._idler.connect("tick",self._make_some_progress)
        self._music_watcher=Timer.Timer(interval=1000)
        self._music_watcher.connect("tick",self._check_music)
        self._sound_server=sound_server
        config_db=PropertyBag.PropertyBag(configfile=np(Misc.default_config_db))
        config_db.load(all=True)
        self._default_music_path=list(map(np,config_db["default_music_path"]))
        self._music_path=self._default_music_path
        self._old_music_path=self._default_music_path
        self._default_available_music=\
                           Chooser.Chooser(list(map(np,config_db["default_playlist"])))
        self._available_music=self._default_available_music

    def connect(self,event_type,function):
        if event_type not in self.event_handlers:
            self.event_handlers[event_type]=[function]
        else:
            self.event_handlers[event_type].append(function)

    def _emit(self,event_type,*args):
        for handler in self.event_handlers.get(event_type,[]):
            handler(*args)

    def set_playing(self,value):
        if self._sound_server.sound_works():
            self._playing=value
            if value:
                self._music_watcher.set_running(1)
            else:
                self._music_watcher.set_running(0)
                self._sound_server.mixer.music.stop()

    def get_playing(self):
        return self._playing

    def set_strategy(self,value):
        self._strategy=value
        self._available_music.set_strategy(value)

    def get_strategy(self):
        return self._strategy

    def set_recursive(self,value):
        self._recursive=value

    def get_recursive(self):
        return self._recursive

    def set_use_extensions(self,value):
        self._use_extensions=value

    def get_use_extensions(self):
        return self._use_extensions

    def _set_status(self,value):
        if value!=self._status:
            self._status=value
            self._emit("status")

    def get_status(self):
        return self._status

    def _check_music(self,*args):
            if not self._sound_server.mixer.music.get_busy() \
                   and self.get_status()==FREE:
# To be safe we limit our tries to 10.
                checks=0
                while(1):
                    music_file=self._available_music.get()
                    try:
                        self._sound_server.mixer.music.load(music_file)
                        self._sound_server.mixer.music.play()
#                        print "Playing %s " % music_file
                        break
                    except:
#                        print "%s has an unsupported format" % music_file
                        pass
                    checks+=1
                    if checks>10:
# We should never get here but it is possible if the user installs
# many files which seem supported but are not.
# We go back to the default setting here. We should emit a signal
# accordingly.
                            print("Can't find suitable music... Reverting to default.")
                            self._music_path=\
                                          self._default_music_path
                            self._available_music=\
                                          self._default_available_music
                            break

    def get_music_path(self):
        return self._music_path[0]

    def reset(self):
        if self.get_playing():
            self.set_playing(0)
            self.set_playing(1)


    def load(self,music_path):
        if self._sound_server.sound_works():
            if type(music_path)!=type([]):
                raise Exception("Music path is not a list")
            if self.get_status()!=BUSY:
                self._old_music_path=self._music_path
            self._music_path=music_path
            self._set_status(BUSY)
            if self.get_recursive():
                self._file_list_generator=\
                        Misc.walk(music_path,recursion_depth=None)
            else:
                self._file_list_generator=\
                        Misc.walk(music_path,1)
            self._partial_list=[]
            self._idler.set_running(1)

    def _make_some_progress(self,*args):
        try:
            file_name=next(self._file_list_generator)
            self._emit("progress")
            if self._sound_server.is_supported(file_name,self.get_use_extensions()):
                self._partial_list.append(file_name)
            else:
                pass
        except StopIteration:
            self._set_status(FREE)
            self._idler.set_running(0)
            if self._partial_list==[]:
                self._emit("no_files_loaded")
                self._music_path=self._old_music_path
            else:
                self._available_music=Chooser.Chooser(self._partial_list)
                self._available_music.set_strategy(self.get_strategy())
                self.reset()

    def default_bag(self,propertybag):
        propertybag['music_playing']=1
        propertybag['music_path']=self._sound_server.theme_engine.\
                                   default_music_path()
        propertybag['music_strategy']=Chooser.REPEAT
        propertybag['music_recursive']=False
        propertybag['music_use_extensions']=True

    def load_bag(self,propertybag):
        self.set_recursive(propertybag['music_recursive'])
        self.set_use_extensions(propertybag['music_use_extensions'])
        self.set_strategy(propertybag['music_strategy'])
        self.load(propertybag['music_path'])
        self.set_playing(propertybag['music_playing'])


    def save_bag(self,propertybag):
        propertybag['music_playing']=self.get_playing()
        if self.get_status()==BUSY:
                propertybag['music_path']=self._old_music_path
        else:
                propertybag['music_path']=self._music_path
        propertybag['music_strategy']=self.get_strategy()
        propertybag['music_recursive']=self.get_recursive()
        propertybag['music_use_extensions']=self.get_use_extensions()
