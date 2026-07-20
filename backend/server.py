"""Dehla Pakad server: FastAPI app serving the frontend, REST endpoints for
LAN room discovery, and a single /ws WebSocket endpoint for all game
traffic. Entrypoint: `python server.py [--port 8000]`.
"""

from __future__ import annotations

import argparse
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional, Tuple

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from connection_manager import manager
from discovery import LanDiscovery, get_lan_ip
from game.room import Room, RoomError, RoomRegistry

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("dehla_pakad.server")

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = (BASE_DIR.parent / "frontend").resolve()

HTTP_PORT = 8000  # overridden by --port before uvicorn.run() below

registry = RoomRegistry()
discovery: Optional[LanDiscovery] = None

# Quick reactions are a closed set (not free text) so the relay can stay a
# dumb, unvalidated-content-free fan-out with no moderation surface.
ALLOWED_EMOTES = {"\U0001F44D", "\U0001F44F", "\U0001F602", "\U0001F62E", "\U0001F624", "\U0001F614", "\U0001F3C6", "\U0001F631"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global discovery
    discovery = LanDiscovery(http_port=HTTP_PORT, get_rooms=registry.lan_summaries)
    await discovery.start()
    try:
        yield
    finally:
        if discovery:
            await discovery.stop()


app = FastAPI(title="Dehla Pakad", lifespan=lifespan)


# --------------------------------------------------------------------- REST

@app.get("/api/server-info")
async def server_info():
    return {
        "ip": discovery.lan_ip if discovery else get_lan_ip(),
        "port": HTTP_PORT,
        "discovery_enabled": discovery.enabled if discovery else False,
    }


@app.get("/api/lan-rooms")
async def lan_rooms():
    return {"rooms": discovery.active_rooms() if discovery else []}


# ------------------------------------------------------------------ WebSocket

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    room: Optional[Room] = None
    player_id: Optional[str] = None

    try:
        first = await websocket.receive_json()
        room, player_id = await _handle_first_message(websocket, first)
        if room is None or player_id is None:
            await websocket.close()
            return

        manager.connect(room.code, player_id, websocket)
        await websocket.send_json({
            "type": "session",
            "room_code": room.code,
            "player_id": player_id,
            "token": room.players[player_id].token,
        })
        await manager.broadcast_state(room, event={"type": "player_joined", "player_id": player_id})

        while True:
            msg = await websocket.receive_json()
            await _handle_action(room, player_id, msg)

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("unhandled error on /ws")
    finally:
        if room is not None and player_id is not None:
            manager.disconnect(room.code, player_id)
            # Disconnect (refresh, dropped wifi, closed tab) always keeps the
            # seat - only an explicit "leave" action frees it in the lobby.
            room.mark_disconnected(player_id)
            registry.prune_empty()
            if not room.is_empty():
                await manager.broadcast_state(
                    room, event={"type": "player_disconnected", "player_id": player_id}
                )


async def _handle_first_message(websocket: WebSocket, msg: dict) -> Tuple[Optional[Room], Optional[str]]:
    msg_type = msg.get("type")
    try:
        if msg_type == "create_room":
            target_score = msg.get("target_score", 100)
            room = registry.create_room(msg.get("room_name", ""), target_score=int(target_score))
            player = room.add_player(msg.get("player_name", ""), avatar=msg.get("avatar"))
            return room, player.player_id

        if msg_type == "join_room":
            room = registry.get(msg.get("room_code", ""))
            if room is None:
                await websocket.send_json({"type": "error", "message": "room not found"})
                return None, None
            player = room.add_player(msg.get("player_name", ""), avatar=msg.get("avatar"))
            return room, player.player_id

        if msg_type == "rejoin":
            room = registry.get(msg.get("room_code", ""))
            if room is None:
                await websocket.send_json({"type": "error", "message": "room not found"})
                return None, None
            player = room.rejoin(msg.get("player_id", ""), msg.get("token", ""))
            return room, player.player_id

        await websocket.send_json({"type": "error", "message": f"unknown message type: {msg_type!r}"})
        return None, None

    except RoomError as exc:
        await websocket.send_json({"type": "error", "message": str(exc)})
        return None, None
    except (TypeError, ValueError):
        await websocket.send_json({"type": "error", "message": "malformed request"})
        return None, None


async def _handle_action(room: Room, player_id: str, msg: dict) -> None:
    msg_type = msg.get("type")
    try:
        if msg_type == "start_game":
            target = msg.get("target_score")
            room.start_game(player_id, target_score=int(target) if target is not None else None)
            await manager.broadcast_state(room, event={"type": "game_started"})

        elif msg_type == "swap_seat":
            room.swap_seat(player_id, int(msg.get("seat")))
            await manager.broadcast_state(room, event={"type": "seat_changed"})

        elif msg_type == "kick":
            room.kick(player_id, msg.get("target_player_id", ""))
            await manager.broadcast_state(room, event={"type": "player_kicked"})

        elif msg_type == "play_card":
            result = room.play_card(player_id, msg.get("card", ""))
            await manager.broadcast_state(room, event=_play_event(result))

        elif msg_type == "play_again":
            room.play_again(player_id)
            await manager.broadcast_state(room, event={"type": "lobby_reset"})

        elif msg_type == "leave":
            room.leave(player_id)
            await manager.broadcast_state(room, event={"type": "player_left"})

        elif msg_type == "emote":
            emote = msg.get("emote", "")
            if emote not in ALLOWED_EMOTES:
                raise RoomError("unknown reaction")
            player = room.players.get(player_id)
            if player is None:
                raise RoomError("unknown player")
            await manager.broadcast_raw(
                room.code,
                {"type": "emote", "player_id": player_id, "seat": player.seat, "emote": emote},
            )

        else:
            await manager.send_error(room.code, player_id, f"unknown action: {msg_type!r}")

    except RoomError as exc:
        await manager.send_error(room.code, player_id, str(exc))
    except (TypeError, ValueError):
        await manager.send_error(room.code, player_id, "malformed action")


def _play_event(result: dict) -> dict:
    """Translate a Room.play_card result into the small `event` descriptor
    the frontend uses to pick a sound/animation. The frontend can always
    fully re-render from `state` alone - this is just a hint."""
    # Trump can be revealed on the very card that also completes a trick
    # (or a round) - carry that flag along regardless of which branch
    # below fires, so the client doesn't silently miss the reveal moment.
    trump_extra = {"trump_revealed": result.get("trump_revealed", False), "trump": result.get("trump")}

    if result.get("round_complete"):
        return {
            "type": "round_complete",
            "trick_cards": result.get("trick_cards"),
            "trick_winner_seat": result.get("trick_winner_seat"),
            "scoring": result.get("scoring"),
            "match_complete": result.get("match_complete"),
            "match_winner": result.get("match_winner"),
            **trump_extra,
        }
    if result.get("trick_complete"):
        return {
            "type": "trick_won",
            "trick_cards": result.get("trick_cards"),
            "trick_winner_seat": result.get("trick_winner_seat"),
            **trump_extra,
        }
    if result.get("trump_revealed"):
        return {"type": "trump_revealed", **trump_extra}
    return {"type": "card_played"}


# ------------------------------------------------------------- static assets
# Registered last so it doesn't shadow the /api and /ws routes above.
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


def main() -> None:
    import uvicorn

    global HTTP_PORT
    parser = argparse.ArgumentParser(description="Dehla Pakad local-network game server")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port to serve on (default 8000)")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to (default 0.0.0.0)")
    args = parser.parse_args()
    HTTP_PORT = args.port

    lan_ip = get_lan_ip()
    print(f"Dehla Pakad starting - open http://{lan_ip}:{HTTP_PORT} on this LAN (or http://localhost:{HTTP_PORT} locally)")
    uvicorn.run(app, host=args.host, port=HTTP_PORT)


if __name__ == "__main__":
    main()
