import datetime
import uuid

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

app = FastAPI(title="Stacked API")

lobbies = {}


class LobbyEntry(BaseModel):
    name: str


class PlayerJoin(BaseModel):
    name: str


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
