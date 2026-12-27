import asyncio
import queue

from network import GameClient

client = GameClient()


async def main():
    choose_lobby()
    await play()


def choose_lobby():
    player_name = input("Your username: ")
    client.register_user(player_name)
    lobbies = client.list_lobbies()

    names = []
    for lobby in lobbies:
        names.append(lobbies[lobby]["name"])
    print(f"Available lobbies: {names}")

    if input("Do you want to create a new one? (y/n) ").lower() == "y":
        client.create_lobby(input("Name: "))
        return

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

    client.join_lobby(lobby_id=lobby_id)


async def play():
    if client.is_host:
        print("You are the host! Waiting for another player...")
        print("Type '/start game_name' when you're ready (rps, ttt).")
    else:
        print("Waiting for the host to start the game...")

    stop_event = asyncio.Event()
    listener_task = asyncio.create_task(listen_to_server(stop_event))
    input_task = asyncio.create_task(handle_user_input(stop_event))

    _, pending = await asyncio.wait(
        [listener_task, input_task],
        return_when=asyncio.FIRST_COMPLETED,
    )
    stop_event.set()
    for task in pending:
        task.cancel()


async def handle_user_input(stop_event: asyncio.Event):
    while not stop_event.is_set():
        user_input = await asyncio.to_thread(input)
        cmd = user_input.strip().lower()
        if not cmd:
            continue

        if cmd.startswith("/start ") and client.is_host:
            game = cmd.split(" ", 1)[1]
            try:
                await asyncio.to_thread(client.start_game, game)
            except Exception as e:  # noqa: BLE001
                print(f"Error while starting the game: {e}")

        elif cmd.startswith("/"):
            print(f"Unknown command: {cmd}, type '/help' for a list of commands")

        elif client.current_game == "rps" and cmd in ("rock", "paper", "scissors"):
            client.send({"game": "rps", "choice": cmd, "type": "game"})

        elif client.current_game == "ttt" and cmd in map(str, range(1, 10)):
            client.send({"game": "ttt", "choice": cmd, "type": "game"})

        elif cmd == "quit":
            await asyncio.to_thread(client.leave_lobby)
            break

        else:
            client.send({"type": "chat", "message": user_input.strip()})


async def listen_to_server(stop_event: asyncio.Event):
    while not stop_event.is_set():
        try:
            data = await asyncio.to_thread(client.incoming_messages.get, True, 0.2)
        except queue.Empty:
            continue

        event = data.get("event")

        match event:
            case "player_connected":
                print(f"[+] {data['name']} entered the lobby!")
            case "player_disconnected":
                print(f"[-] {data['name']} left the lobby.")
            case "game_start":
                print("\nGame started!")
            case "game_end":
                print("Game ended!")
                client.current_game = None
            case "message":
                print(f"{data['text']}")
            case "chat_message":
                if data["user_id"] != client.user_id:
                    print(f"{data['name']}: {data['message']}")
            case "host_changed":
                client.is_host = client.user_id == data["host_id"]
                if client.user_id == data["host_id"]:
                    print("You are the host now!")
                else:
                    print(f"The new host is {data['host_id']}")

            case "round_ended":
                score = f"{data['f_scores'][0]} | {data['f_scores'][1]}"
                print(f"\nCurrent score: {score}")
                client.current_game = None

            case "error":
                print(f"\nError: {data.get('detail')}")

            case _:
                print(f"Unknown event:{data}")
