import datetime
import os
import uuid
from typing import Annotated, Literal

import jwt
from dotenv import load_dotenv
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from games.rps import Game as RpsGame
from pydantic import BaseModel, Field, TypeAdapter

app = FastAPI(title="Stacked API")

lobbies = {}

GAME_REGISTRY = {"rps": RpsGame}

load_dotenv()

KEY = os.getenv("SECRET_KEY")

security = HTTPBearer()


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, dict[str, WebSocket]] = {}

    async def dispatch_events(self, lobby_id: str, events: list[dict]):
        if lobby_id not in self.active_connections:
            return

        for event in events:
            msg = event.copy()
            recipient = msg.pop("recipient", "all")

            if recipient == "all":
                await self.broadcast_to_lobby(lobby_id, msg)
            elif isinstance(recipient, list):
                for pid in recipient:
                    ws = self.active_connections[lobby_id].get(pid)
                    if ws:
                        await ws.send_json(msg)

    async def connect(self, websocket: WebSocket, lobby_id: str, player_id: str):
        await websocket.accept()
        if lobby_id not in self.active_connections:
            self.active_connections[lobby_id] = {}
        self.active_connections[lobby_id][player_id] = websocket

    def disconnect(self, lobby_id: str, player_id: str):
        if lobby_id in self.active_connections:
            self.active_connections[lobby_id].pop(player_id, None)

    async def broadcast_to_lobby(self, lobby_id: str, message: dict):
        if lobby_id in self.active_connections:
            for connection in self.active_connections[lobby_id].values():
                await connection.send_json(message)


manager = ConnectionManager()


class LobbyEntry(BaseModel):
    name: str


class PlayerJoin(BaseModel):
    name: str


class GameStart(BaseModel):
    game: str


class GamePayload(BaseModel):
    game: Literal["rps"]
    type: Literal["game"] = "game"
    choice: str


class ChatPayload(BaseModel):
    type: Literal["chat"]
    message: str = Field(min_length=1, max_length=300)


ClientMessage = Annotated[ChatPayload | GamePayload, Field(discriminator="type")]
message_adapter = TypeAdapter(ClientMessage)


def get_current_player(
    creds: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> dict:
    try:
        return jwt.decode(creds.credentials, KEY, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        )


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


@app.get("/me")
def get_player(token_data: Annotated[dict, Depends(get_current_player)]):
    player_id = token_data.get("sub")
    lobby_id = token_data.get("lobby_id")

    if not player_id:
        raise HTTPException(status_code=404, detail="Player not found")
    if lobby_id not in lobbies:
        raise HTTPException(status_code=404, detail="Lobby does not exist anymore")

    lobby = lobbies[lobby_id]

    if player_id not in lobby["entries"]:
        raise HTTPException(
            status_code=404, detail="Player is not in this lobby anymore"
        )
    return {
        "player_id": player_id,
        "lobby": {
            "name": lobby["name"],
            "lobby_id": lobby["id"],
            "status": lobby["status"],
            "players": lobby["entries"],
            "game_active": lobby["game_instance"] is not None,
        },
    }


@app.post("/lobbies", status_code=status.HTTP_201_CREATED)
def create_lobby(entry: LobbyEntry):
    lobby_id = str(uuid.uuid4())
    final = {
        "created_at": datetime.datetime.now(datetime.UTC),
        "entries": {},
        "name": entry.name,
        "id": lobby_id,
        "game_instance": None,
        "status": "waiting",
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
    return {
        **final,
        "access_token": create_player_token(player_id, lobby_id),
        "token_type": "bearer",
    }


@app.get("/lobbies/{lobby_id}")
def get_lobby(lobby_id: str):
    if lobby_id in lobbies:
        return lobbies[lobby_id]
    raise HTTPException(status_code=404, detail="Lobby not found")


@app.post("/lobbies/{lobby_id}/start")
async def start_game(
    lobby_id: str,
    req: GameStart,
    token_data: Annotated[dict, Depends(get_current_player)],
):
    if lobby_id not in lobbies:
        raise HTTPException(status_code=404, detail="Lobby not found")

    lobby = lobbies[lobby_id]
    player_ids = list(lobby["entries"].keys())

    if len(player_ids) != 2:
        raise HTTPException(status_code=400, detail="RPS requires exactly 2 players")

    game_class = GAME_REGISTRY[req.game]
    game_instance = game_class(lobby_id=lobby_id, player_ids=player_ids)
    lobby["game_instance"] = game_instance

    events = game_instance.start()
    await manager.dispatch_events(lobby_id, events)

    return {"status": "started", "game": req.game}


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
def remove_entry(
    lobby_id: str,
    player_id: str,
    token_data: Annotated[dict, Depends(get_current_player)],
):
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
    if token_data["sub"] != player_id or token_data["lobby_id"] != lobby_id:
        raise HTTPException(status_code=403, detail="Not allowed")
    lobbies[lobby_id]["entries"].pop(player_id)


@app.websocket("/ws/{lobby_id}")
async def websocket_endpoint(
    websocket: WebSocket, lobby_id: str, token: Annotated[str, Query()]
):
    try:
        payload = jwt.decode(token, KEY, algorithms=["HS256"])
        player_id = payload["sub"]
        if payload.get("lobby_id") != lobby_id:
            raise jwt.InvalidTokenError()
    except jwt.InvalidTokenError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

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

            if isinstance(data, ChatPayload):
                await manager.broadcast_to_lobby(
                    lobby_id,
                    {
                        "event": "chat_message",
                        "player_id": player_id,
                        "name": player_name,
                        "message": data.message,
                    },
                )
                continue

            game_instance = lobbies[lobby_id].get("game_instance")
            if not game_instance:
                continue

            events = game_instance.handle_action(player_id, data.model_dump())
            await manager.dispatch_events(lobby_id, events)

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


def create_player_token(player_id: str, lobby_id: str):
    payload = {
        "sub": player_id,
        "lobby_id": lobby_id,
        "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=4),
    }
    return jwt.encode(payload, key=KEY, algorithm="HS256")
