// Small REST helpers for the LAN discovery endpoints. Everything else
// (room/game state) goes over the WebSocket - see ws.js.

export async function getServerInfo() {
  const res = await fetch("/api/server-info");
  if (!res.ok) throw new Error("failed to fetch server info");
  return res.json();
}

export async function getLanRooms() {
  const res = await fetch("/api/lan-rooms");
  if (!res.ok) throw new Error("failed to fetch LAN rooms");
  const data = await res.json();
  return data.rooms || [];
}
