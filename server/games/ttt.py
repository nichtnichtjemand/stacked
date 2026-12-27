from typing import Any

from base import BaseGame


class Game(BaseGame):
    def __init__(self, lobby_id: str, player_ids: list[str]):
        self.lobby_id = lobby_id
        self.player_ids = player_ids

    def start(self) -> list[dict[str, Any]]:
        self.board: list[str | None] = [None] * 9
        self.current_player = 0

        return [
            {
                "event": "message",
                "recipient": "all",
                "game": "ttt",
                "text": "Tic tac toe starts!\nWrite your move with a number between 1 and 9:\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n\nplayer_1, it's your turn!",
            }
        ]

    def handle_action(
        self, player_id: str, payload: dict[str, Any]
    ) -> list[dict[str, Any]]:
        if player_id != self.player_ids[self.current_player]:
            return [
                {"event": "error", "recipient": player_id, "detail": "not_your_turn"}
            ]

        if self.board[payload["field"] - 1]:
            return [
                {"event": "error", "recipient": player_id, "detail": "already_taken"}
            ]
        self.board[payload["field"] - 1] = player_id

        return []

    def _check_for_win(self) -> None | str:

        COMBINATIONS = [
            [0, 1, 2],
            [3, 4, 5],
            [6, 7, 8],
            [0, 3, 6],
            [1, 4, 7],
            [2, 5, 8],
            [0, 4, 8],
            [2, 4, 6],
        ]
        for combination in COMBINATIONS:
            if not self.board[combination[0]]:
                continue

            player = self.board[combination[0]]
            for value in combination:
                if not self.board[value]:
                    break
                if player != self.board[value]:
                    break
            else:
                return self.board[combination[0]]

        if None not in self.board:
            return "draw"
