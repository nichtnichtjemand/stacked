import asyncio
import json
import queue
import threading

import httpx
import websockets

API_URL = "https://stacked.nichtnichtjemand.hackclub.app"
WS_URL = "wss://stacked.nichtnichtjemand.hackclub.app"


class GameClient:
    def __init__(self):
        self.lobby_id: str | None = None
        self.user_id: str | None = None
        self.username = None
        self.incoming_messages = queue.Queue()
        self._outgoing_queue = None
        self._loop = None
        self.is_host = False
        self.token = None
        self.created_at = None
        self.current_game = None
        self._ws = None

    def list_lobbies(self) -> dict:
        res = httpx.get(f"{API_URL}/lobbies")
        res.raise_for_status()
        return res.json()["lobbies"]

    def create_lobby(self, name: str) -> str:
        res = httpx.post(
            f"{API_URL}/lobbies",
            json={"name": name},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        res.raise_for_status()
        self.is_host = True

        self.lobby_id = res.json()["id"]
        assert self.lobby_id
        self._start_ws_thread()

        return self.lobby_id

    def register_user(self, username):
        response = httpx.post(f"{API_URL}/users", json={"username": username})
        response.raise_for_status()
        content = response.json()
        self.username = content["username"]
        self.created_at = content["created_at"]
        self.user_id = content["user_id"]
        self.token = content["access_token"]

    def join_lobby(self, lobby_id: str):
        res = httpx.post(
            f"{API_URL}/lobbies/{lobby_id}/players",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        res.raise_for_status()
        self.lobby_id = lobby_id
        self.is_host = False

        self._start_ws_thread()

    def _start_ws_thread(self):
        thread = threading.Thread(target=self._run_async_loop, daemon=True)
        thread.start()

    def _run_async_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._outgoing_queue = asyncio.Queue()

        try:
            self._loop.run_until_complete(self._ws_handler())
        finally:
            self._loop.close()
            self._loop = None
            self._outgoing_queue = None

    async def _ws_handler(self):
        uri = f"{WS_URL}/ws/{self.lobby_id}?token={self.token}"

        async with websockets.connect(uri) as ws:
            self._ws = ws

            receive_task = asyncio.create_task(self._receive_loop(ws))
            send_task = asyncio.create_task(self._send_loop(ws))

            tasks = [receive_task, send_task]

            try:
                await asyncio.wait(
                    tasks,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                for task in tasks:
                    task.cancel()

                await asyncio.gather(*tasks, return_exceptions=True)
                self._ws = None

    async def _receive_loop(self, ws):
        async for raw_msg in ws:
            self.incoming_messages.put(json.loads(raw_msg))

    async def _send_loop(self, ws):
        if self._outgoing_queue is None:
            return
        while True:
            data = await self._outgoing_queue.get()
            await ws.send(json.dumps(data))

    def send(self, payload: dict):
        if self._loop and self._outgoing_queue:
            self._loop.call_soon_threadsafe(self._outgoing_queue.put_nowait, payload)

    def start_game(self, name):
        response = httpx.post(
            f"{API_URL}/lobbies/{self.lobby_id}/start",
            json={"game": name},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        response.raise_for_status()

        self.current_game = response.json()["game"]

    def leave_lobby(self):
        response = httpx.delete(
            f"{API_URL}/lobbies/{self.lobby_id}/users/me",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        response.raise_for_status()
        self.disconnect()

        self.lobby_id = None
        self.is_host = False
        self.current_game = None

    def disconnect(self):
        if self._loop and self._ws:
            future = asyncio.run_coroutine_threadsafe(
                self._ws.close(),
                self._loop,
            )
            future.result(timeout=5)
