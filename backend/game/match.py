"""A full match: a sequence of rounds with running per-team scores,
dealer rotation, and target-score termination.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional

from .cards import Card
from .rules import IllegalMoveError
from .round import Round


class Match:
    def __init__(self, target_score: int = 100, starting_dealer: int = 0,
                 rng: Optional[random.Random] = None):
        self.target_score = target_score
        self.dealer = starting_dealer
        self.rng = rng

        self.scores: Dict[int, int] = {0: 0, 1: 0}
        self.round_number = 0
        self.rounds_history: List[dict] = []
        self.current_round: Optional[Round] = None

        self.complete = False
        self.winner: Optional[int] = None

        self._start_new_round()

    def _start_new_round(self) -> None:
        self.round_number += 1
        self.current_round = Round(dealer=self.dealer, rng=self.rng)

    def play_card(self, seat: int, card: Card) -> dict:
        if self.complete:
            raise IllegalMoveError("match is already complete")
        result = self.current_round.play_card(seat, card)
        if result.get("round_complete"):
            self._finish_round(result["scoring"])
            result["match_scores"] = dict(self.scores)
            result["match_complete"] = self.complete
            result["match_winner"] = self.winner
        return result

    def _finish_round(self, scoring: dict) -> None:
        for team in (0, 1):
            self.scores[team] += scoring["scores"][team]

        self.rounds_history.append({
            "round_number": self.round_number,
            "dealer": self.dealer,
            **scoring,
        })

        # Deal passes one seat to the right regardless of who won the round.
        self.dealer = (self.dealer + 1) % 4

        leader = max(self.scores, key=lambda t: self.scores[t])
        if self.scores[leader] >= self.target_score and self.scores[0] != self.scores[1]:
            self.complete = True
            self.winner = leader
        else:
            # Either nobody has reached the target yet, or both teams are
            # tied at/above it (round scores summing to 53 keeps this rare)
            # - either way, keep playing until there's a clear winner.
            self._start_new_round()

    def legal_moves_for(self, seat: int) -> List[Card]:
        if self.current_round is None:
            return []
        return self.current_round.legal_moves_for(seat)

    def public_state(self, viewer_seat: Optional[int] = None) -> dict:
        return {
            "target_score": self.target_score,
            "scores": dict(self.scores),
            "round_number": self.round_number,
            "dealer": self.dealer,
            "complete": self.complete,
            "winner": self.winner,
            "round": self.current_round.public_state(viewer_seat) if self.current_round else None,
            "rounds_history": self.rounds_history,
        }
