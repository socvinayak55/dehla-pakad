"""Legal-move calculation and trick-winner evaluation.

Pure functions operating on Card/Suit values. No I/O, no game state
mutation - callers (round.py) own the state and call into here.
"""

from __future__ import annotations

from typing import List, Optional

from .cards import Card, Suit


class IllegalMoveError(Exception):
    """Raised when a player attempts a move that violates the rules."""


def legal_moves(hand: List[Card], led_suit: Optional[Suit]) -> List[Card]:
    """Cards in `hand` that are legal to play, given the suit led this trick.

    If `led_suit` is None (this player is leading), any card is legal.
    Otherwise, must follow suit if possible; if the player holds no card
    of that suit, any card in hand is legal.
    """
    if led_suit is None:
        return list(hand)
    following = [c for c in hand if c.suit == led_suit]
    return following if following else list(hand)


def is_legal_move(hand: List[Card], led_suit: Optional[Suit], card: Card) -> bool:
    if card not in hand:
        return False
    return card in legal_moves(hand, led_suit)


def trick_winner_index(plays: List[Card], led_suit: Suit, trump: Optional[Suit]) -> int:
    """Given the 4 cards played in a trick (in play order) and the suit led,
    return the index (0-3) of the winning play.

    If any trump cards were played, the highest trump wins. Otherwise the
    highest card of the suit led wins.
    """
    if trump is not None:
        trump_plays = [(i, c) for i, c in enumerate(plays) if c.suit == trump]
        if trump_plays:
            return max(trump_plays, key=lambda ic: ic[1].rank)[0]
    led_plays = [(i, c) for i, c in enumerate(plays) if c.suit == led_suit]
    return max(led_plays, key=lambda ic: ic[1].rank)[0]
