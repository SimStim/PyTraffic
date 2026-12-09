import os
import sys
os.environ['LANG']='C'
import gtk
from . import game as Game
Game.Game()
gtk.main()
