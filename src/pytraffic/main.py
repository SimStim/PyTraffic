import os
import sys
os.environ['LANG']='C'
import pygame
from . import game as Game

def main():
    game=Game.Game()
    game.run()

if __name__=='__main__':
    main()
