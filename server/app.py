from fastapi import FastAPI, status
from pydantic import BaseModel

app = FastAPI()

from fastapi import FastAPI

app = FastAPI(title="Stacked API")

lobby = []


class LobbyEntry(BaseModel):
    name: str


@app.get("/")
def read_root():
    return {"message": "Stacked endpoint"}


@app.get("/lobby/get")
def get_lobby():
    return {"lobby": lobby}


@app.post("/lobby/add", status_code=status.HTTP_201_CREATED)
def add_lobby(entry: LobbyEntry):
    lobby.append(entry)
    return lobby[-1]
