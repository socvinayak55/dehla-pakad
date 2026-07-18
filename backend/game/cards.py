"""Card primitives: suits, ranks, deck construction, serialization.

Pure data model, no networking or game-flow logic here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import List


class Suit(IntEnum):
    CLUBS = 0
    DIAMONDS = 1
    HEARTS = 2
    SPADES = 3

    @property
    def symbol(self) -> str:
        return {
            Suit.CLUBS: "C",
            Suit.DIAMONDS: "D",
            Suit.HEARTS: "H",
            Suit.SPADES: "S",
        }[self]

    @classmethod
    def from_symbol(cls, symbol: str) -> "Suit":
        return {
            "C": Suit.CLUBS,
            "D": Suit.DIAMONDS,
            "H": Suit.HEARTS,
            "S": Suit.SPADES,
        }[symbol]


# Ranks: 2..10 map to their numeric value, J=11 Q=12 K=13 A=14 for easy
# high/low comparison. This is purely an internal ordering value; display
# uses RANK_LABELS.
RANK_LABELS = {
    2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
    10: "10", 11: "J", 12: "Q", 13: "K", 14: "A",
}
ALL_RANKS: List[int] = list(range(2, 15))


@dataclass(frozen=True, order=True)
class Card:
    # Order fields so dataclass(order=True) gives sane default ordering
    # (rank first would be wrong for cross-suit comparisons, so we disable
    # that use and rely on explicit rules.py logic instead; order=True here
    # is just to make Card sortable/hashable-consistent for convenience).
    rank: int
    suit: Suit

    @property
    def label(self) -> str:
        return RANK_LABELS[self.rank]

    @property
    def is_ten(self) -> bool:
        return self.rank == 10

    def code(self) -> str:
        """Short machine code, e.g. '10H', 'AS', '2C'. Used on the wire."""
        return f"{self.label}{self.suit.symbol}"

    @classmethod
    def from_code(cls, code: str) -> "Card":
        """Parse a wire code like '10H' or 'AS'. Raises ValueError on any
        malformed input - callers (the WS layer) must never trust this.
        """
        if not isinstance(code, str) or len(code) < 2:
            raise ValueError(f"malformed card code: {code!r}")
        try:
            suit = Suit.from_symbol(code[-1])
        except KeyError:
            raise ValueError(f"unknown suit in card code: {code!r}")
        label = code[:-1]
        for rank, l in RANK_LABELS.items():
            if l == label:
                return cls(rank=rank, suit=suit)
        raise ValueError(f"unknown rank in card code: {code!r}")

    def to_dict(self) -> dict:
        return {"rank": self.rank, "suit": self.suit.symbol, "label": self.label, "code": self.code()}

    def __str__(self) -> str:  # pragma: no cover - debug convenience
        return self.code()


def build_deck() -> List[Card]:
    """Standard 52-card deck, unshuffled, deterministic order."""
    return [Card(rank=r, suit=s) for s in Suit for r in ALL_RANKS]
