import datetime
import os
import uuid
from json import JSONDecodeError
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
from games.ttt import Game as TttGame
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

app = FastAPI(title="Stacked API")

lobbies = {}
users = {}

GAME_REGISTRY = {"rps": RpsGame, "ttt": TttGame}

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
        if self.active_connections.get(lobby_id) and self.active_connections[
            lobby_id
        ].get(player_id):
            await websocket.close(code=1008)
            return False

        await websocket.accept()
        if lobby_id not in self.active_connections:
            self.active_connections[lobby_id] = {}
        self.active_connections[lobby_id][player_id] = websocket

        return True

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


class CreatePlayer(BaseModel):
    username: str


class GameStart(BaseModel):
    game: str


class GamePayload(BaseModel):
    game: Literal["rps", "ttt"]
    type: Literal["game"] = "game"
    choice: str


class ChatPayload(BaseModel):
    type: Literal["chat"]
    message: str = Field(min_length=1, max_length=300)


ClientMessage = Annotated[ChatPayload | GamePayload, Field(discriminator="type")]
message_adapter = TypeAdapter(ClientMessage)


def get_from_token(token: str):
    try:
        payload = jwt.decode(token, KEY, algorithms=["HS256"])
        user_id: str | None = payload.get("sub")

        if not user_id or user_id not in users:
            raise HTTPException(status_code=401, detail="User not found")

        return users[user_id]

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
):
    return get_from_token(credentials.credentials)


@app.get("/")
def read_root():
    return {
        "name": "Stacked API",
        "version": "0.0.2",
        "status": "online",
        "docs_url": "/docs",
    }


@app.get("/lobbies")
def list_lobbies():
    return {"lobbies": lobbies}


@app.get("/me")
def get_player(current_player: Annotated[dict, Depends(get_current_user)]):
    user_id = current_player.get("user_id")
    lobby_id = current_player.get("lobby")

    if lobby_id and lobbies.get(lobby_id) and user_id in lobbies[lobby_id]["entries"]:
        lobby = lobbies[lobby_id]

        return {
            "user_id": user_id,
            "username": users[user_id]["username"],
            "lobby": {
                "name": lobby["name"],
                "lobby_id": lobby["id"],
                "status": lobby["status"],
                "players": lobby["entries"],
                "game_active": lobby["game_instance"] is not None,
                "host_id": lobby["host_id"],
            },
        }
    else:
        users[user_id]["lobby"] = None

        return {
            "user_id": user_id,
            "username": users[user_id]["username"],
            "lobby": None,
        }


@app.post("/lobbies", status_code=status.HTTP_201_CREATED)
def create_lobby(
    entry: LobbyEntry, current_player: Annotated[dict, Depends(get_current_user)]
):
    if current_player.get("lobby"):
        raise HTTPException(status_code=409, detail="User is already in a lobby")
    lobby_id = str(uuid.uuid4())
    final = {
        "created_at": datetime.datetime.now(datetime.UTC),
        "entries": {},
        "name": entry.name,
        "id": lobby_id,
        "game_instance": None,
        "status": "waiting",
        "host_id": current_player["user_id"],
    }
    lobbies[lobby_id] = final
    _join_lobby(lobby_id, current_player)

    return lobbies[lobby_id]


@app.post("/lobbies/{lobby_id}/players", status_code=status.HTTP_201_CREATED)
def join_lobby(lobby_id: str, current_user: Annotated[dict, Depends(get_current_user)]):
    return _join_lobby(lobby_id, current_user)


def _join_lobby(lobby_id: str, current_user):
    user_id = current_user["user_id"]

    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lobby not found"
        )

    if current_user["lobby"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="User already is in a lobby"
        )

    final = {
        "joined_at": datetime.datetime.now(datetime.UTC),
        "user_id": user_id,
        "name": current_user["username"],
    }
    lobbies[lobby_id]["entries"][user_id] = final
    users[user_id]["lobby"] = lobby_id

    return final


@app.get("/lobbies/{lobby_id}")
def get_lobby(lobby_id: str):
    if lobby_id in lobbies:
        return lobbies[lobby_id]
    raise HTTPException(status_code=404, detail="Lobby not found")


@app.post("/users", status_code=201)
def add_user(player: CreatePlayer):
    username = player.username.lower()
    if any(u["username"] == username for u in users.values()):
        raise HTTPException(status_code=409, detail="Username already exists")

    user_id = str(uuid.uuid4())

    payload = {
        "sub": user_id,
        "username": username,
        "iat": datetime.datetime.now(datetime.UTC),
        "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=4),
    }
    token_data = jwt.encode(payload, key=KEY, algorithm="HS256")
    users[user_id] = {
        "username": username,
        "user_id": user_id,
        "created_at": datetime.datetime.now(datetime.UTC),
        "lobby": None,
    }

    return {**users[user_id], "access_token": token_data, "token_type": "Bearer"}


@app.post("/lobbies/{lobby_id}/start")
async def start_game(
    lobby_id: str,
    req: GameStart,
    current_player: Annotated[dict, Depends(get_current_user)],
):
    if lobby_id not in lobbies:
        raise HTTPException(status_code=404, detail="Lobby not found")

    if current_player["lobby"] != lobby_id:
        raise HTTPException(status_code=403, detail="User is not in this lobby")

    if current_player["user_id"] not in lobbies[lobby_id]["entries"]:
        raise HTTPException(status_code=403, detail="User is not in this lobby")

    if current_player["user_id"] != lobbies[lobby_id]["host_id"]:
        raise HTTPException(status_code=403, detail="User is not host of this lobby")

    if req.game not in GAME_REGISTRY:
        raise HTTPException(status_code=404, detail="Game does not exist")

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
def delete_lobby(
    lobby_id: str, current_user: Annotated[dict, Depends(get_current_user)]
):
    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lobby not found",
        )
    if current_user["user_id"] not in lobbies[lobby_id]["entries"]:
        raise HTTPException(status_code=403, detail="Not user in this lobby")

    if current_user["user_id"] != lobbies[lobby_id]["host_id"]:
        raise HTTPException(status_code=403, detail="User is not host of this lobby")

    for user_id in lobbies[lobby_id]["entries"]:
        users[user_id]["lobby"] = None

    lobbies.pop(lobby_id)


@app.delete("/lobbies/{lobby_id}/users/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave_lobby(
    lobby_id: str,
    current_user: Annotated[dict, Depends(get_current_user)],
):
    await _leave_lobby(lobby_id, current_user)


async def _leave_lobby(lobby_id, current_user):
    user_id = current_user["user_id"]
    if lobby_id not in lobbies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lobby not found",
        )
    if user_id not in lobbies[lobby_id]["entries"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if current_user["lobby"] != lobby_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    lobby = lobbies[lobby_id]
    if lobby.get("game_instance"):
        events = lobby["game_instance"].on_player_disconnect(user_id)
        await manager.dispatch_events(lobby_id, events)
        lobby["game_instance"] = None

    lobbies[lobby_id]["entries"].pop(user_id)
    lobby = lobbies[lobby_id]
    users[user_id]["lobby"] = None

    if not lobby["entries"]:
        lobbies.pop(lobby_id)

    elif user_id == lobby["host_id"]:
        lobby["host_id"] = next(iter(lobby["entries"]))

        await manager.broadcast_to_lobby(
            lobby_id, {"event": "host_changed", "host_id": lobby["host_id"]}
        )


@app.websocket("/ws/{lobby_id}")
async def websocket_endpoint(
    websocket: WebSocket, lobby_id: str, token: Annotated[str, Query()]
):
    try:
        token_data = get_from_token(token)
    except HTTPException:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    user_id = token_data["user_id"]

    if (
        lobby_id not in lobbies
        or user_id not in lobbies[lobby_id]["entries"]
        or token_data["lobby"] != lobby_id
    ):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if not await manager.connect(websocket, lobby_id, user_id):
        return
    player_name = lobbies[lobby_id]["entries"][user_id]["name"]

    await manager.broadcast_to_lobby(
        lobby_id,
        {
            "event": "player_connected",
            "user_id": user_id,
            "name": player_name,
        },
    )

    try:
        while True:
            try:
                raw_data = await websocket.receive_json()
            except JSONDecodeError:
                await websocket.send_json({"event": "error", "detail": "Invalid JSON"})
                continue

            if (
                lobby_id not in lobbies
                or user_id not in lobbies[lobby_id]["entries"]
                or token_data["lobby"] != lobby_id
            ):
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            try:
                data = message_adapter.validate_python(raw_data)
            except ValidationError:
                await websocket.send_json(
                    {"event": "error", "detail": "Invalid payload"}
                )
                continue

            if isinstance(data, ChatPayload):
                await manager.broadcast_to_lobby(
                    lobby_id,
                    {
                        "event": "chat_message",
                        "user_id": user_id,
                        "name": player_name,
                        "message": data.message,
                    },
                )
                continue

            game_instance = lobbies[lobby_id].get("game_instance")
            if not game_instance:
                continue

            events = game_instance.handle_action(user_id, data.model_dump())
            await manager.dispatch_events(lobby_id, events)

            if any(e.get("event") == "round_ended" for e in events):
                lobbies[lobby_id]["game_instance"] = None

    except WebSocketDisconnect:
        pass

    finally:
        manager.disconnect(lobby_id, user_id)

        if lobby_id in lobbies and user_id in lobbies[lobby_id]["entries"]:
            game_instance = lobbies[lobby_id].get("game_instance")
            if game_instance:
                events = game_instance.on_player_disconnect(user_id)
                await manager.dispatch_events(lobby_id, events)

                lobbies[lobby_id]["game_instance"] = None

            if token_data["lobby"] == lobby_id:
                await _leave_lobby(lobby_id, token_data)

        await manager.broadcast_to_lobby(
            lobby_id,
            {
                "event": "player_disconnected",
                "user_id": user_id,
                "name": player_name,
            },
        )
