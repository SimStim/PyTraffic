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

import random
from . import misc as Misc, board as Board
np=Misc.normalize_path

class LevelFileParser:
    def __init__(self,file=np("ttraffic.levels")):
        self.file=file
        self.readdirectory()

    def readdirectory(self):
# the whole database is 152 KB: read it once and close the file, so
# no handle is held for the game's lifetime (and level loads stop
# seeking in a file).  The 2005 version kept self.fp open forever.
        with open(self.file,"rb") as fp:
            self.data=fp.read()
        self.directory={}
        self.minmovestosolution=self._word_at(0)
        self.mostcomplexsolution=self._word_at(4)
        self.directory[0]=self.minmovestosolution
        self.directory[1]=self.mostcomplexsolution
        self.entriesindirectory=self.mostcomplexsolution\
                                 -self.minmovestosolution+2
        for  i in range(1,self.entriesindirectory+1):
            self.directory[i+1]=self._word_at(4*(i+1))

    def _word_at(self,byte_offset):
        # little-endian 32-bit word; make sure we don't get bitten by
        # endianness.
        r=self.data[byte_offset:byte_offset+4]
        return (r[3]<<24)+(r[2]<<16)+(r[1]<<8)+r[0]

    def getboard(self,offset):
        rows=self._word_at(offset)
        columns=self._word_at(offset+4)
        return Board.Board((rows,columns))






