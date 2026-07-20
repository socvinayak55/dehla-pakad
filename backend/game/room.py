"""Lobby/room state: seats, teams, player connect/disconnect, reconnection
tokens, and the glue between a Room and its Match/Round. This is the layer
the WebSocket handler talks to - it never touches sockets itself.
"""

from __future__ import annotations

import random
import string
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .cards import Card
from .match import Match
from .rules import IllegalMoveError

# Letters only, excluding I/O which are easy to mis-read/mis-type next to 1/0.
ROOM_CODE_ALPHABET = "".join(c for c in string.ascii_uppercase if c not in "IO")
ROOM_CODE_LENGTH = 5


def _generate_room_code(existing: set) -> str:
    while True:
        code = "".join(random.choices(ROOM_CODE_ALPHABET, k=ROOM_CODE_LENGTH))
        if code not in existing:
            return code


class RoomError(ValueError):
    """User-facing room/lobby error (full room, not host, bad seat, etc.)."""


DEFAULT_AVATAR = "\U0001F642"  # slightly smiling face
ALLOWED_AVATARS = {
    DEFAULT_AVATAR, "\U0001F60E", "\U0001F920", "\U0001F984", "\U0001F98A",
    "\U0001F431", "\U0001F436", "\U0001F43C", "\U0001F438", "\U0001F47B",
    "\U0001F916", "\U0001F9D9",
}


@dataclass
class Player:
    player_id: str
    token: str
    name: str
    seat: Optional[int] = None
    connected: bool = True
    is_host: bool = False
    joined_at: float = field(default_factory=time.time)
    avatar: str = DEFAULT_AVATAR

    def public_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "seat": self.seat,
            "team": (self.seat % 2) if self.seat is not None else None,
            "connected": self.connected,
            "is_host": self.is_host,
            "avatar": self.avatar,
        }


class Room:
    def __init__(self, code: str, name: str, target_score: int = 100):
        self.code = code
        self.name = name
        self.target_score = target_score
        self.players: Dict[str, Player] = {}
        self.status = "lobby"  # lobby | playing | finished
        self.match: Optional[Match] = None
        self.created_at = time.time()

    # ---------------------------------------------------------------- seats
    def seated_players(self) -> List[Player]:
        return [p for p in self.players.values() if p.seat is not None]

    def open_seats(self) -> List[int]:
        taken = {p.seat for p in self.seated_players()}
        return [s for s in range(4) if s not in taken]

    def player_at_seat(self, seat: int) -> Optional[Player]:
        for p in self.players.values():
            if p.seat == seat:
                return p
        return None

    # ------------------------------------------------------------ membership
    def add_player(self, name: str, avatar: Optional[str] = None) -> Player:
        if self.status != "lobby":
            raise RoomError("this table has already started playing")
        if len(self.seated_players()) >= 4:
            raise RoomError("room is full")
        name = (name or "Player").strip()[:24] or "Player"
        if avatar not in ALLOWED_AVATARS:
            avatar = DEFAULT_AVATAR

        player = Player(
            player_id=uuid.uuid4().hex,
            token=uuid.uuid4().hex,
            name=name,
            seat=self.open_seats()[0],
            is_host=len(self.players) == 0,
            avatar=avatar,
        )
        self.players[player.player_id] = player
        return player

    def rejoin(self, player_id: str, token: str) -> Player:
        player = self.players.get(player_id)
        if player is None or player.token != token:
            raise RoomError("invalid or expired session")
        player.connected = True
        return player

    def mark_disconnected(self, player_id: str) -> None:
        player = self.players.get(player_id)
        if player is None:
            return
        player.connected = False
        if player.is_host:
            self._transfer_host()

    def leave(self, player_id: str) -> None:
        """Explicit leave. In the lobby this frees the seat entirely; mid-game
        it's treated like a disconnect so the player can still rejoin."""
        if self.status == "lobby":
            self.remove_player(player_id)
        else:
            self.mark_disconnected(player_id)

    def remove_player(self, player_id: str) -> None:
        player = self.players.pop(player_id, None)
        if player and player.is_host:
            self._transfer_host()

    def _transfer_host(self) -> None:
        current = next((p for p in self.players.values() if p.is_host), None)
        if current:
            current.is_host = False
        candidate = next((p for p in self.players.values() if p.connected), None)
        if candidate:
            candidate.is_host = True

    def swap_seat(self, player_id: str, new_seat: int) -> None:
        if self.status != "lobby":
            raise RoomError("cannot change seats after the game has started")
        if new_seat not in range(4):
            raise RoomError("invalid seat")
        player = self.players.get(player_id)
        if player is None:
            raise RoomError("unknown player")
        occupant = self.player_at_seat(new_seat)
        if occupant is not None and occupant.player_id != player_id:
            occupant.seat, player.seat = player.seat, occupant.seat
        else:
            player.seat = new_seat

    def kick(self, requester_id: str, target_id: str) -> None:
        requester = self.players.get(requester_id)
        if requester is None or not requester.is_host:
            raise RoomError("only the host can remove players")
        if target_id == requester_id:
            raise RoomError("cannot remove yourself - use leave instead")
        if target_id not in self.players:
            raise RoomError("unknown player")
        self.remove_player(target_id)

    # ----------------------------------------------------------- game flow
    def start_game(self, requester_id: str, target_score: Optional[int] = None) -> None:
        requester = self.players.get(requester_id)
        if requester is None or not requester.is_host:
            raise RoomError("only the host can start the game")
        if self.status != "lobby":
            raise RoomError("the game has already started")
        if len(self.seated_players()) != 4:
            raise RoomError("need exactly 4 seated players to start")
        if target_score is not None:
            if not isinstance(target_score, int) or not (10 <= target_score <= 1000):
                raise RoomError("target score must be between 10 and 1000")
            self.target_score = target_score

        self.status = "playing"
        self.match = Match(target_score=self.target_score, starting_dealer=0)

    def play_card(self, player_id: str, card_code: str) -> dict:
        if self.status != "playing" or self.match is None:
            raise RoomError("the game is not in progress")
        player = self.players.get(player_id)
        if player is None or player.seat is None:
            raise RoomError("you are not seated at this table")
        if not player.connected:
            raise RoomError("reconnect before playing")

        try:
            card = Card.from_code(card_code)
        except ValueError as exc:
            raise RoomError(str(exc)) from exc

        try:
            result = self.match.play_card(player.seat, card)
        except IllegalMoveError as exc:
            raise RoomError(str(exc)) from exc

        if self.match.complete:
            self.status = "finished"
        return result

    def play_again(self, requester_id: str) -> None:
        """Host starts a fresh match with the same seats after one finishes."""
        requester = self.players.get(requester_id)
        if requester is None or not requester.is_host:
            raise RoomError("only the host can start a new match")
        if self.status != "finished":
            raise RoomError("current match hasn't finished yet")
        self.status = "lobby"
        self.match = None

    # ---------------------------------------------------------- serialization
    def public_state(self, viewer_player_id: Optional[str] = None) -> dict:
        viewer = self.players.get(viewer_player_id) if viewer_player_id else None
        viewer_seat = viewer.seat if viewer else None
        return {
            "room_code": self.code,
            "room_name": self.name,
            "status": self.status,
            "target_score": self.target_score,
            "players": [p.public_dict() for p in self.players.values()],
            "your_player_id": viewer_player_id,
            "your_seat": viewer_seat,
            "match": self.match.public_state(viewer_seat) if self.match else None,
        }

    def lan_summary(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "player_count": len(self.seated_players()),
            "status": self.status,
        }

    def is_empty(self) -> bool:
        return len(self.players) == 0


class RoomRegistry:
    """Process-wide registry of every room this backend instance is hosting."""

    def __init__(self):
        self.rooms: Dict[str, Room] = {}

    def create_room(self, name: str, target_score: int = 100) -> Room:
        code = _generate_room_code(set(self.rooms.keys()))
        room = Room(code=code, name=(name or "").strip()[:32] or f"Table {code}", target_score=target_score)
        self.rooms[code] = room
        return room

    def get(self, code: str) -> Optional[Room]:
        if not code:
            return None
        return self.rooms.get(code.strip().upper())

    def prune_empty(self) -> None:
        for code in [c for c, r in self.rooms.items() if r.is_empty()]:
            del self.rooms[code]

    def lan_summaries(self) -> List[dict]:
        return [r.lan_summary() for r in self.rooms.values()]
