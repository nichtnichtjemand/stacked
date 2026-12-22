from typing import Any

from games.base import BaseGame

RULES = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


class Game(BaseGame):
    def __init__(self, lobby_id: str, player_ids: list[str]):
        super().__init__(lobby_id, player_ids)
        self.moves: dict[str, str] = {}
        self.scores: dict[str, int] = {pid: 0 for pid in player_ids}

    def start(self) -> list[dict[str, Any]]:
        self.moves.clear()
        return [
            {
                "event": "game_start",
                "scores": self.scores,
                "game": "rps",
                "recipient": "all",
            }
        ]

    def handle_action(
        self, player_id: str, payload: dict[str, Any]
    ) -> list[dict[str, Any]]:
        choice = payload.get("choice")

        if (choice not in RULES) or (player_id in self.moves):
            return []

        self.moves[player_id] = choice

        if len(self.moves) == 2:
            return self.validate()

        return [
            {
                "event": "message",
                "recipient": [self.player_ids[1]]
                if self.player_ids[0] in self.moves
                else [self.player_ids[0]],
                "text": "The other player has made their move!",
            }
        ]

    def validate(self):
        p1_move = self.moves[self.player_ids[0]]
        p2_move = self.moves[self.player_ids[1]]

        self.moves.clear()

        if RULES[p1_move] == p2_move:
            self.scores[self.player_ids[0]] += 1
            return [
                {
                    "event": "message",
                    "recipient": "all",
                    "game": "rps",
                    "scores": self.scores,
                    "text": f"player_1 won with {p1_move} against {p2_move}!",
                },
                {
                    "event": "round_ended",
                    "scores": self.scores,
                    "game": "rps",
                    "recipient": "all",
                },
            ]
        elif RULES[p2_move] == p1_move:
            self.scores[self.player_ids[1]] += 1
            return [
                {
                    "event": "message",
                    "recipient": "all",
                    "game": "rps",
                    "scores": self.scores,
                    "text": f"player_2 won with {p2_move} against {p1_move}!",
                },
                {
                    "event": "round_ended",
                    "scores": self.scores,
                    "game": "rps",
                    "recipient": "all",
                },
            ]
        else:
            return [
                {
                    "event": "message",
                    "recipient": "all",
                    "game": "rps",
                    "scores": self.scores,
                    "text": f"Both players chose {p1_move}!",
                },
                {
                    "event": "round_ended",
                    "scores": self.scores,
                    "game": "rps",
                    "recipient": "all",
                },
            ]

    def on_player_disconnect(self, player_id: str) -> list[dict[str, Any]]:
        return super().on_player_disconnect(player_id)
