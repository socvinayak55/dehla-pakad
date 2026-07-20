"""Tracks active WebSocket connections per room/player and handles
broadcasting per-player-filtered state snapshots.

Never trusts or leaks another player's hand: every broadcast calls
room.public_state(player_id) separately for each connected player.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional

from fastapi import WebSocket

logger = logging.getLogger("dehla_pakad.connections")


class ConnectionManager:
    def __init__(self):
        # room_code -> {player_id: websocket}
        self._sockets: Dict[str, Dict[str, WebSocket]] = {}

    def connect(self, room_code: str, player_id: str, websocket: WebSocket) -> None:
        self._sockets.setdefault(room_code, {})[player_id] = websocket

    def disconnect(self, room_code: str, player_id: str) -> None:
        conns = self._sockets.get(room_code)
        if not conns:
            return
        conns.pop(player_id, None)
        if not conns:
            del self._sockets[room_code]

    def is_connected(self, room_code: str, player_id: str) -> bool:
        return player_id in self._sockets.get(room_code, {})

    async def send_state(self, room, player_id: str, event: Optional[dict] = None) -> bool:
        """Send one player their filtered state snapshot. Returns False (and
        cleans up) if the send failed, meaning that socket is dead."""
        ws = self._sockets.get(room.code, {}).get(player_id)
        if ws is None:
            return False
        try:
            await ws.send_json({"type": "state", "event": event, "state": room.public_state(player_id)})
            return True
        except Exception:
            logger.debug("send_state failed for player %s in room %s", player_id, room.code)
            self.disconnect(room.code, player_id)
            return False

    async def broadcast_state(self, room, event: Optional[dict] = None) -> None:
        """Send every connected player in `room` their own filtered state
        snapshot, all sharing the same `event` descriptor (for client-side
        sound/animation triggers)."""
        for player_id in list(self._sockets.get(room.code, {}).keys()):
            await self.send_state(room, player_id, event)

    async def broadcast_raw(self, room_code: str, payload: dict, exclude_player_id: Optional[str] = None) -> None:
        """Fan out an ephemeral message (e.g. an emote) to every connected
        socket in a room as-is, with no per-player state filtering - used
        for transient UI events that aren't part of game state."""
        for player_id, ws in list(self._sockets.get(room_code, {}).items()):
            if player_id == exclude_player_id:
                continue
            try:
                await ws.send_json(payload)
            except Exception:
                logger.debug("broadcast_raw failed for player %s in room %s", player_id, room_code)
                self.disconnect(room_code, player_id)

    async def send_error(self, room_code: str, player_id: str, message: str) -> None:
        ws = self._sockets.get(room_code, {}).get(player_id)
        if ws is None:
            return
        try:
            await ws.send_json({"type": "error", "message": message})
        except Exception:
            logger.debug("send_error failed for player %s in room %s", player_id, room_code)
            self.disconnect(room_code, player_id)


manager = ConnectionManager()
