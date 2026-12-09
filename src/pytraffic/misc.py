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

import os, sys, shutil

#Taken from the pysol source.

def gethomedir():
    default_home = os.curdir
    if os.name == "nt": default_home = "c:\\"
    home = os.environ.get("HOME", "").strip()
    if not home or not os.path.isdir(home):
        if os.name == "nt":
            home = os.environ.get("HOMEDRIVE", "")\
                   + os.environ.get("HOMEPATH","")
    if not home or not os.path.isdir(home):
        home = default_home
    return os.path.abspath(home)

# Runtime root: the directory holding this package's data (see
# MIGRATION.md). Data files (config.db, themes/, music/, ...) sit
# next to the modules. Resolved through importlib.resources so an
# installed distribution finds its data wherever pip unpacked it;
# the __file__ fallback keeps source checkouts (PYTHONPATH=src)
# working.

def _package_dir():
    try:
        from importlib.resources import files
        root=str(files(__package__))
        if os.path.isdir(root):
            return root
    except Exception:
        pass
    return os.path.split(os.path.abspath(__file__))[0]

_package_dir=_package_dir()

def normalize_path(path):
    return os.path.join(_package_dir,path)

# User configuration lives under XDG_CONFIG_HOME (default ~/.config),
# in a per-application directory. The pre-XDG files (~/.pytraffic and
# ~/.pytraffic_save) are imported once by migrate_legacy_configfile()
# (called from Game.newgame before the config is loaded).

def _config_dir():
    base=os.environ.get("XDG_CONFIG_HOME") or \
         os.path.join(gethomedir(),".config")
    return os.path.join(base,"pytraffic")

configdir=_config_dir()
default_configfile=os.path.join(configdir,"config")
backup_configfile=os.path.join(configdir,"config.save")

# legacy (pre-XDG) locations, read-only after the migration
legacy_configfile=os.path.join(gethomedir(),r".pytraffic")
legacy_backup_configfile=os.path.join(gethomedir(),r".pytraffic_save")

def ensure_configdir():
    try:
        os.makedirs(configdir,exist_ok=True)
    except OSError:
        pass

def migrate_legacy_configfile():
    try:
        if os.access(legacy_configfile,os.F_OK) and \
           not os.access(default_configfile,os.F_OK):
            ensure_configdir()
            shutil.copyfile(legacy_configfile,default_configfile)
        if os.access(legacy_backup_configfile,os.F_OK) and \
           not os.access(backup_configfile,os.F_OK):
            ensure_configdir()
            shutil.copyfile(legacy_backup_configfile,backup_configfile)
    except OSError:
        pass

default_config_db="config.db"

def save_configfile():
    try:
        ensure_configdir()
        if os.access(default_configfile,os.F_OK):
            shutil.copyfile(default_configfile,backup_configfile)
    except OSError:
        print("Renaming configfile failed.")
    
cellheight=50
cellwidth=50
borderwidth=10
gridwidth=2
extraroomonright=cellwidth
bordercolor=0

boardheight=6*cellheight
boardwidth=6*cellwidth
jamheight=boardheight+2*borderwidth
jamwidth=boardwidth+2*borderwidth
totaljamwidth=jamwidth+extraroomonright
jamoriginx=borderwidth
jamoriginy=borderwidth

# returns the nearest gridpoint  for a given point x,y in canvas coordinates
# the returned point maybe outside board

def nearestgridpoint (x, y):
    roundy=round((y-jamoriginy+0.0)/cellheight)*cellheight+jamoriginy
    roundx=round ((x-jamoriginx+0.0)/cellwidth)*cellwidth+jamoriginx
    return (roundx,roundy)

#converts x,y coordinates on grid to row col pairs

def torowcol (x, y,rounding=1):
    rowfrac=(y-jamoriginy+0.0)/cellheight
    columnfrac=(x-jamoriginx+0.0)/cellwidth
    if rounding:
        row=round(rowfrac)
        column=round(columnfrac)
    else:
        row=int(rowfrac)
        column=int(columnfrac)
    
    return (row,column)

#converts row, col pair to grid coordinates

def togridpoint (row,col):
    x=col*cellwidth +jamoriginx
    y=row*cellwidth +jamoriginx
    return (x,y)

# works on cygwin 2.3 and 2.4

def isCygwin():
        return sys.version.lower().find('cyg')!=-1	


def walk(file_list,recursion_depth=None):
    for f in file_list:
#	print f
        if not os.path.exists(f):
            continue
        elif os.path.isfile(f):
            yield f
        elif os.path.isdir(f) and not os.path.islink(f) and \
            (recursion_depth==None or recursion_depth>0):
            l=None
            try:
                l=os.listdir(f)
            except:
                pass
            if l:
                l=[os.path.join(f,x) for x in l]
                if recursion_depth:
                    recursion_depth=recursion_depth-1
                for ff in walk(l,recursion_depth):
                    yield ff
            else:
                yield f
        else:
            yield f


#g=walk(['.'])
#
#while(1):
#    print g.next()



