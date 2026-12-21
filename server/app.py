from fastapi import FastAPI, status
from pydantic import BaseModel

app = FastAPI()


import datetime

app = FastAPI(title="Stacked API")

lobby = []


class LobbyEntry(BaseModel):
    name: str


@app.get("/")
def read_root():
    return {"message": "Stacked endpoint"}


@app.get("/lobby/list")
def get_lobby():
    return {"lobby": lobby}


@app.post("/lobby/add", status_code=status.HTTP_201_CREATED)
def add_lobby(entry: LobbyEntry):
    final = {"name": entry.name, "created_ad": datetime.datetime.now()}
    lobby.append(final)
    return lobby[-1]
