import asyncio
import json

import websockets

from network import GameClient

client = GameClient()


async def main():
    choose_lobby()
    await play()


def choose_lobby():
    player_name = input("Your username: ")
    lobbies = client.list_lobbies()

    names = []
    for lobby in lobbies:
        names.append(lobbies[lobby]["name"])
    print(f"Available lobbies: {names}")

    if input("Do you want to create a new one? (y/n) ").lower() == "y":
        lobby_id = client.create_lobby(name=input("What should it be named? "))
        client.join_lobby(lobby_id=lobby_id, player_name=player_name)
        return lobby_id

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


async def play():
    if client.is_host:
        print("You are the host! Waiting for another player...")
        print("Type 'start rps' when you're ready.")
    else:
        print("Waiting for the host to start the game...")

    await game_loop(str(client.lobby_id), str(client.player_id))


async def game_loop(lobby_id: str, player_id: str):
    uri = f"wss://stacked.nichtnichtjemand.hackclub.app/ws/{lobby_id}/{player_id}"

    async with websockets.connect(uri) as ws:
        listener_task = asyncio.create_task(listen_to_server(ws))
        input_task = asyncio.create_task(handle_user_input(ws))

        done, pending = await asyncio.wait(
            [listener_task, input_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()


async def handle_user_input(ws):
    while True:
        user_input = await asyncio.to_thread(input, "> ")
        cmd = user_input.strip().lower()

        if cmd.startswith("start ") and client.is_host:
            game = cmd.split(" ", 1)[1]
            try:
                await asyncio.to_thread(client.start_game, game)
            except Exception as e:  # noqa: BLE001
                print(f"Error while starting the game: {e}")

        elif cmd in ("rock", "paper", "scissors"):
            payload = {"game": "rps", "choice": cmd}
            await ws.send(json.dumps(payload))

        elif cmd == "quit":
            break


async def listen_to_server(ws):
    try:
        async for raw_msg in ws:
            data = json.loads(raw_msg)
            event = data.get("event")

            if event == "player_connected":
                print(f"\n[+] {data['name']} entered the lobby!")
            elif event == "player_disconnected":
                print(f"\n[-] {data['name']} left the lobby.")
            elif event == "game_start":
                print("\nGame started! Your move (rock/paper/scissors):")
            elif event == "message":
                print(f"\n{data['text']}")
            elif event == "round_ended":
                print(f"\nCurrent score: {data['scores']}")
                print("Next round! Your turn (rock/paper/scissors):")
            elif event == "error":
                print(f"\nError: {data.get('detail')}")
    except websockets.ConnectionClosed:
        print("\nConnection closed.")
