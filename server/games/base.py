from abc import ABC, abstractmethod
from typing import Any


class BaseGame(ABC):
    def __init__(self, lobby_id: str, player_ids: list[str]):
        self.lobby_id = lobby_id
        self.player_ids = player_ids

    @abstractmethod
    def start(self) -> list[dict[str, Any]]:
        pass

    @abstractmethod
    def handle_action(
        self, player_id: str, payload: dict[str, Any]
    ) -> list[dict[str, Any]]:
        pass

    @abstractmethod
    def on_player_disconnect(self, player_id: str) -> list[dict[str, Any]]:
        pass
