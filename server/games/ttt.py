from typing import Any

from games.base import BaseGame


class Game(BaseGame):
    def __init__(self, lobby_id: str, player_ids: list[str]):
        self.lobby_id = lobby_id
        self.player_ids = player_ids

    def start(self) -> list[dict[str, Any]]:
        self.board: list[str | None] = [None] * 9
        self.current_player = 0

        return [
            {
                "event": "game_start",
                "recipient": "all",
                "f_scores": [0, 0],
                "scores": {self.player_ids[0]: 0, self.player_ids[1]: 0},
                "game": "ttt",
            },
            {
                "event": "message",
                "recipient": "all",
                "game": "ttt",
                "text": "Tic tac toe starts!\nWrite your move with a number between 1 and 9:\n1 | 2 | 3\n4 | 5 | 6\n7 | 8 | 9\n\nplayer_1, it's your turn!",
            },
        ]

    def handle_action(
        self, player_id: str, payload: dict[str, Any]
    ) -> list[dict[str, Any]]:

        try:
            payload["choice"] = int(payload["choice"])
            if not (1 <= payload["choice"] <= 9):
                raise ValueError
        except KeyError, ValueError, TypeError:
            return [
                {
                    "event": "error",
                    "recipient": [player_id],
                    "detail": "invalid_field_number",
                }
            ]

        if player_id != self.player_ids[self.current_player]:
            return [
                {"event": "error", "recipient": [player_id], "detail": "not_your_turn"}
            ]

        if self.board[payload["choice"] - 1]:
            return [
                {"event": "error", "recipient": [player_id], "detail": "already_taken"}
            ]

        self.board[payload["choice"] - 1] = player_id
        self.current_player = 1 if not self.current_player else 0

        state = self._check_for_win()

        if state == "draw":
            return [
                {
                    "event": "message",
                    "recipient": "all",
                    "game": "ttt",
                    "text": "The board is full. It's a draw!",
                },
                {
                    "event": "round_ended",
                    "recipient": "all",
                    "game": "ttt",
                    "f_scores": [0, 0],
                    "scores": {self.player_ids[0]: 0, self.player_ids[1]: 0},
                },
            ]
        if not state:
            return [
                {
                    "event": "message",
                    "recipient": [self.player_ids[self.current_player]],
                    "game": "ttt",
                    "text": f"player_1 chose field {payload['choice']}"
                    if self.current_player
                    else f"player_2 chose field {payload['choice']}",
                }
            ]
        return [
            {
                "event": "message",
                "recipient": "all",
                "game": "ttt",
                "text": f"player_1 won with choosing {payload['choice']}!"
                if self.current_player
                else f"player_2 won with choosing {payload['choice']}!",
            },
            {
                "event": "round_ended",
                "recipient": "all",
                "game": "ttt",
                "scores": {self.player_ids[0]: 1, self.player_ids[1]: 0}
                if self.current_player
                else {self.player_ids[0]: 0, self.player_ids[1]: 1},
                "f_scores": [1, 0] if self.current_player else [0, 1],
            },
        ]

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

    def on_player_disconnect(self, player_id: str) -> list[dict[str, Any]]:
        return [
            {
                "event": "message",
                "recipient": "all",
                "game": "ttt",
                "text": f"{{playerid_{player_id}}} left the game, so they lose!",
            },
            {
                "event": "round_ended",
                "recipient": "all",
                "game": "ttt",
                "scores": {pid: int(pid != player_id) for pid in self.player_ids},
                "f_scores": [1, 0] if self.player_ids[1] == player_id else [0, 1],
            },
        ]
