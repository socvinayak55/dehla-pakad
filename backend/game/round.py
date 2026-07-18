"""A single 13-trick round of Dehla Pakad.

Handles: dealing all 13 cards to each seat, auto-reveal trump on the
first off-suit play, trick resolution with immediate capture into the
winning team's pile, and per-team scoring at round end (including the
clean-sweep / Kot override).

Seats are 0-3 in fixed turn order 0->1->2->3->0. Seats 0 & 2 are team 0,
seats 1 & 3 are team 1 (partners sit opposite each other).
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

from .cards import Card, Suit, build_deck
from .rules import IllegalMoveError, is_legal_move, legal_moves, trick_winner_index


def team_of(seat: int) -> int:
    return seat % 2


class Round:
    def __init__(self, dealer: int, rng: Optional[random.Random] = None):
        self.dealer = dealer
        self.leader = (dealer + 1) % 4
        self.current_turn = self.leader

        self.trump: Optional[Suit] = None
        self.trump_revealed_seat: Optional[int] = None

        self.hands: Dict[int, List[Card]] = {}
        self.current_trick: List[Tuple[int, Card]] = []  # (seat, card), in play order
        self.captured: Dict[int, List[Card]] = {0: [], 1: []}  # team -> captured cards
        self.tricks_won: Dict[int, int] = {0: 0, 1: 0}
        self.tricks_played = 0

        self.complete = False
        self.result: Optional[dict] = None

        self._deal(rng)

    def _deal(self, rng: Optional[random.Random]) -> None:
        deck = build_deck()
        r = rng if rng is not None else random.Random()
        r.shuffle(deck)
        for seat in range(4):
            hand = deck[seat * 13:(seat + 1) * 13]
            hand.sort(key=lambda c: (c.suit, c.rank))
            self.hands[seat] = hand

    def led_suit(self) -> Optional[Suit]:
        return self.current_trick[0][1].suit if self.current_trick else None

    def legal_moves_for(self, seat: int) -> List[Card]:
        return legal_moves(self.hands[seat], self.led_suit())

    def play_card(self, seat: int, card: Card) -> dict:
        """Attempt to play `card` for `seat`. Raises IllegalMoveError on any
        rule violation (wrong turn, card not in hand, must-follow-suit
        violation). Returns a result dict describing what happened, for the
        caller to translate into a network event.
        """
        if self.complete:
            raise IllegalMoveError("round is already complete")
        if seat != self.current_turn:
            raise IllegalMoveError("not this seat's turn")

        hand = self.hands[seat]
        led = self.led_suit()
        if not is_legal_move(hand, led, card):
            raise IllegalMoveError("must follow suit" if led is not None else "card not in hand")

        hand.remove(card)
        self.current_trick.append((seat, card))

        trump_revealed = False
        if led is not None and card.suit != led and self.trump is None:
            self.trump = card.suit
            self.trump_revealed_seat = seat
            trump_revealed = True

        result: dict = {
            "trump_revealed": trump_revealed,
            "trump": self.trump.symbol if self.trump else None,
            "trick_complete": False,
            "round_complete": False,
        }

        if len(self.current_trick) == 4:
            self._resolve_trick(result)
        else:
            self.current_turn = (seat + 1) % 4

        return result

    def _resolve_trick(self, result: dict) -> None:
        led_suit = self.current_trick[0][1].suit
        seats_order = [s for s, _ in self.current_trick]
        plays = [c for _, c in self.current_trick]

        winner_idx = trick_winner_index(plays, led_suit, self.trump)
        winner_seat = seats_order[winner_idx]
        winner_team = team_of(winner_seat)

        self.captured[winner_team].extend(plays)
        self.tricks_won[winner_team] += 1
        self.tricks_played += 1

        result["trick_complete"] = True
        result["trick_winner_seat"] = winner_seat
        result["trick_cards"] = [{"seat": s, "card": c.to_dict()} for s, c in self.current_trick]

        self.current_trick = []
        self.leader = winner_seat
        self.current_turn = winner_seat

        if self.tricks_played == 13:
            self.complete = True
            self.result = self._score()
            result["round_complete"] = True
            result["scoring"] = self.result

    def _score(self) -> dict:
        tens_by_team = {t: sum(1 for c in self.captured[t] if c.is_ten) for t in (0, 1)}
        clean_sweep_team = 0 if self.tricks_won[0] == 13 else (1 if self.tricks_won[1] == 13 else None)

        scores: Dict[int, int] = {}
        for team in (0, 1):
            if clean_sweep_team is not None:
                scores[team] = 50 if team == clean_sweep_team else 0
            else:
                scores[team] = self.tricks_won[team] * 1 + tens_by_team[team] * 10

        if clean_sweep_team is not None:
            round_winner = clean_sweep_team
        elif tens_by_team[0] != tens_by_team[1]:
            round_winner = 0 if tens_by_team[0] > tens_by_team[1] else 1
        else:
            round_winner = 0 if self.tricks_won[0] > self.tricks_won[1] else 1

        return {
            "scores": scores,
            "tricks_won": dict(self.tricks_won),
            "tens_captured": tens_by_team,
            "clean_sweep": clean_sweep_team,
            "round_winner": round_winner,
            "trump": self.trump.symbol if self.trump else None,
        }

    def public_state(self, viewer_seat: Optional[int] = None) -> dict:
        """A snapshot safe to send to `viewer_seat` (or a fully-public
        snapshot if viewer_seat is None, e.g. for spectators/debug) -
        other players' hands are reduced to a card count.
        """
        hands_out: Dict[str, object] = {}
        for seat in range(4):
            if viewer_seat is not None and seat == viewer_seat:
                hands_out[str(seat)] = [c.to_dict() for c in self.hands[seat]]
            else:
                hands_out[str(seat)] = len(self.hands[seat])

        return {
            "dealer": self.dealer,
            "leader": self.leader,
            "current_turn": self.current_turn,
            "trump": self.trump.symbol if self.trump else None,
            "trump_revealed_seat": self.trump_revealed_seat,
            "current_trick": [{"seat": s, "card": c.to_dict()} for s, c in self.current_trick],
            "tricks_won": dict(self.tricks_won),
            "tricks_played": self.tricks_played,
            # Live (updates trick-by-trick, not just at round end) so the
            # scoreboard can show running progress during play.
            "tens_captured_live": {
                team: [c.to_dict() for c in self.captured[team] if c.is_ten] for team in (0, 1)
            },
            "hands": hands_out,
            "complete": self.complete,
            "result": self.result,
        }
