import datetime
import uuid
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, TypeAdapter

app = FastAPI(title="Stacked API")

lobbies = {}


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, dict[str, WebSocket]] = {}

    async def connect(self, websocket: WebSocket, lobby_id: str, player_id: str):
        await websocket.accept()
        if lobby_id not in self.active_connections:
            self.active_connections[lobby_id] = {}
        self.active_connections[lobby_id][player_id] = websocket

    def disconnect(self, lobby_id: str, player_id: str):
        if lobby_id in self.active_connections:
            self.active_connections[lobby_id].pop(player_id, None)

    async def broadcast_to_lobby(self, lobby_id: str, message: dict):
        """Sendet ein JSON-Objekt an alle verbundenen Spieler einer Lobby."""
        if lobby_id in self.active_connections:
            for connection in self.active_connections[lobby_id].values():
                await connection.send_json(message)


manager = ConnectionManager()


class LobbyEntry(BaseModel):
    name: str


class PlayerJoin(BaseModel):
    name: str


class RockpaperscissorsPayload(BaseModel):
    game: Literal["rps"]
    choice: Literal["rock", "paper", "scissors"]


GameMessage = RockpaperscissorsPayload
message_adapter = TypeAdapter(GameMessage)


@app.get("/")
def read_root():
    return {
        "name": "Stacked API",
        "version": "0.0.1",
        "status": "online",
        "docs_url": "/docs",
    }


@app.get("/lobbies")
def list_lobbies():
    return {"lobbies": lobbies}


@app.post("/lobbies", status_code=status.HTTP_201_CREATED)
def create_lobby(entry: LobbyEntry):
    lobby_id = str(uuid.uuid4())
    final = {
        "created_at": datetime.datetime.now(datetime.UTC),
        "entries": {},
        "name": entry.name,
        "id": lobby_id,
    }
    lobbies[lobby_id] = final
    return lobbies[lobby_id]


@app.post("/lobbies/{lobby_id}/players", status_code=status.HTTP_201_CREATED)
def join_lobby(entry: PlayerJoin, lobby_id: str):
    player_id = str(uuid.uuid4())

    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lobby not found",
        )
    final = {
        "joined_at": datetime.datetime.now(datetime.UTC),
        "name": entry.name,
        "id": player_id,
    }
    lobbies[lobby_id]["entries"][player_id] = final
    return final


@app.delete("/lobbies/{lobby_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lobby(lobby_id: str):
    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lobby not found",
        )
    lobbies.pop(lobby_id)


@app.delete(
    "/lobbies/{lobby_id}/players/{player_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_entry(lobby_id: str, player_id: str):
    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lobby not found",
        )
    if player_id not in lobbies[lobby_id]["entries"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found",
        )
    lobbies[lobby_id]["entries"].pop(player_id)


@app.websocket("/ws/{lobby_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, lobby_id: str, player_id: str):
    if lobby_id not in lobbies or player_id not in lobbies[lobby_id]["entries"]:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(websocket, lobby_id, player_id)
    player_name = lobbies[lobby_id]["entries"][player_id]["name"]

    await manager.broadcast_to_lobby(
        lobby_id,
        {
            "event": "player_connected",
            "player_id": player_id,
            "name": player_name,
        },
    )

    try:
        while True:
            raw_data = await websocket.receive_json()

            data = message_adapter.validate_python(raw_data)

            await manager.broadcast_to_lobby(
                lobby_id,
                {
                    "event": "game_action",
                    "player_id": player_id,
                    "payload": data.model_dump(),
                },
            )

    except WebSocketDisconnect:
        manager.disconnect(lobby_id, player_id)
        lobbies[lobby_id]["entries"].pop(player_id, None)

        await manager.broadcast_to_lobby(
            lobby_id,
            {
                "event": "player_disconnected",
                "player_id": player_id,
                "name": player_name,
            },
        )
