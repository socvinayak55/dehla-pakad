"""LAN discovery over UDP broadcast.

Browsers can't send raw UDP, so discovery is backend-to-backend: every
running server instance periodically broadcasts a small JSON packet
describing itself (LAN IP, HTTP port, hosted rooms) on a fixed UDP port,
and listens for the same broadcasts from other instances. The result is
exposed to the frontend via a REST endpoint (see server.py's
GET /api/lan-rooms) that polls this cache.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import time
import uuid
from typing import Callable, Dict, List, Optional

logger = logging.getLogger("dehla_pakad.discovery")

DISCOVERY_PORT = 37020
BROADCAST_INTERVAL_SECONDS = 0.5
ENTRY_TTL_SECONDS = 3.0  # a few missed broadcast cycles


def get_lan_ip() -> str:
    """Best-effort local LAN IP. Opens a UDP socket to a public address but
    sends nothing (UDP connect() is just a local route lookup)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _make_broadcast_socket(port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind(("0.0.0.0", port))
    sock.setblocking(False)
    return sock


class _DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_message: Callable[[dict, tuple], None]):
        self._on_message = on_message

    def datagram_received(self, data: bytes, addr) -> None:
        try:
            msg = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if isinstance(msg, dict):
            self._on_message(msg, addr)

    def error_received(self, exc: Exception) -> None:
        logger.debug("discovery socket error: %s", exc)


class LanDiscovery:
    """Owns the UDP broadcast/listen socket for LAN room discovery."""

    def __init__(self, http_port: int, get_rooms: Callable[[], List[dict]], port: int = DISCOVERY_PORT):
        self.http_port = http_port
        self.get_rooms = get_rooms
        self.port = port
        self.instance_id = uuid.uuid4().hex[:12]
        self.lan_ip = get_lan_ip()

        self._cache: Dict[str, dict] = {}
        self._transport: Optional[asyncio.DatagramTransport] = None
        self._broadcast_task: Optional[asyncio.Task] = None
        self.enabled = False

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        try:
            sock = _make_broadcast_socket(self.port)
            self._transport, _protocol = await loop.create_datagram_endpoint(
                lambda: _DiscoveryProtocol(self._on_message), sock=sock,
            )
        except OSError as exc:
            logger.warning(
                "LAN discovery disabled: could not bind UDP port %d (%s). "
                "Direct join-by-code still works fine.", self.port, exc,
            )
            self.enabled = False
            return

        self.enabled = True
        self._broadcast_task = asyncio.create_task(self._broadcast_loop())
        logger.info("LAN discovery active on %s:%d (UDP %d)", self.lan_ip, self.http_port, self.port)

    async def stop(self) -> None:
        if self._broadcast_task:
            self._broadcast_task.cancel()
            try:
                await self._broadcast_task
            except (asyncio.CancelledError, Exception):
                pass
        if self._transport:
            self._transport.close()

    def _on_message(self, msg: dict, addr) -> None:
        instance_id = msg.get("instance_id")
        if not instance_id or instance_id == self.instance_id:
            return  # ignore malformed packets and our own broadcasts
        self._cache[instance_id] = {
            "ip": msg.get("ip") or addr[0],
            "port": msg.get("port"),
            "rooms": msg.get("rooms") or [],
            "last_seen": time.monotonic(),
        }

    async def _broadcast_loop(self) -> None:
        while True:
            try:
                self._send_announcement()
            except OSError as exc:
                logger.debug("broadcast send failed: %s", exc)
            await asyncio.sleep(BROADCAST_INTERVAL_SECONDS)

    def _send_announcement(self) -> None:
        if not self._transport:
            return
        payload = {
            "instance_id": self.instance_id,
            "ip": self.lan_ip,
            "port": self.http_port,
            "rooms": self.get_rooms(),
        }
        self._transport.sendto(json.dumps(payload).encode("utf-8"), ("255.255.255.255", self.port))

    def active_rooms(self) -> List[dict]:
        """Rooms discovered from *other* instances on the LAN, each annotated
        with the host address needed to join it. Stale entries (missed a
        few broadcast cycles) are dropped first."""
        now = time.monotonic()
        for instance_id in [iid for iid, e in self._cache.items() if now - e["last_seen"] > ENTRY_TTL_SECONDS]:
            del self._cache[instance_id]

        out: List[dict] = []
        for entry in self._cache.values():
            for room in entry["rooms"]:
                out.append({**room, "host_ip": entry["ip"], "host_port": entry["port"]})
        return out
