import importlib
import sys

from network import GameClient

client = GameClient()


def main():
    lobby_id = choose_lobby()
    while True:
        run_game(input("What game do you want to play? "), lobby_id)


def run_game(name, lobby_id):
    try:
        game = importlib.import_module(f"games.{name}")
        game.run()
    except ModuleNotFoundError:
        print("This game doesn't exist!")


def choose_lobby():
    player_name = input("Your username: ")
    lobbies = client.list_lobbies()

    if not lobbies:
        if (
            input("No lobbies found, do you want to create a new one? (y/n) ").lower()
            == "y"
        ):
            lobby_id = client.create_lobby(name=input("What should it be named? "))
            client.join_lobby(lobby_id=lobby_id, player_name=player_name)
            return lobby_id

        else:
            sys.exit()

    names = []
    for lobby in lobbies:
        names.append(lobbies[lobby]["name"])
    print(f"Available lobbies: {names}")

    while True:
        choice = input("Which one do you want to join? ")
        if choice not in names:
            print("This lobby does not exist!")
            continue
        break

    lobby_id = None

    for lobby in lobbies:
        if lobbies[lobby]["name"] == choice:
            lobby_id = lobby

    assert lobby_id

    client.join_lobby(lobby_id=lobby_id, player_name=player_name)
    print(client.list_lobbies())
