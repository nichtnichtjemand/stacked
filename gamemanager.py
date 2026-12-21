import importlib
import sys


def main():
    while True:
        game = input("What game do you want to play? ")
        if game == "exit":
            sys.exit()
        run_game(game)


def run_game(name):
    try:
        game = importlib.import_module(f"games.{name}")
        game.run()
    except ModuleNotFoundError:
        print("This game doesn't exist!")
