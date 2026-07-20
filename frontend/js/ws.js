// WebSocket client: connection lifecycle, session persistence (so a page
// refresh or dropped connection can silently rejoin mid-game), and typed
// helpers for every action in the protocol. The server always responds
// to actions by broadcasting a full per-player state snapshot, so this
// client is deliberately dumb - it just relays `state`/`error`/`session`
// messages to whoever subscribes via .on(...).

const SESSION_KEY = "dehla-pakad:session";
const NAME_KEY = "dehla-pakad:name";

export function loadSession() {
  try {
    return JSON.parse(localStorage.getItem(SESSION_KEY));
  } catch {
    return null;
  }
}

export function saveSession(session) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem(SESSION_KEY);
}

export function loadName() {
  return localStorage.getItem(NAME_KEY) || "";
}

export function saveName(name) {
  localStorage.setItem(NAME_KEY, name);
}

const AVATAR_KEY = "dehla-pakad:avatar";
export const DEFAULT_AVATAR = "\u{1F642}";

export function loadAvatar() {
  return localStorage.getItem(AVATAR_KEY) || DEFAULT_AVATAR;
}

export function saveAvatar(avatar) {
  localStorage.setItem(AVATAR_KEY, avatar);
}

const RECONNECT_BASE_MS = 800;
const RECONNECT_MAX_MS = 8000;

export class GameSocket {
  constructor() {
    this.ws = null;
    this._listeners = { open: [], close: [], state: [], error: [], session: [], emote: [] };
    this._pendingFirst = null;
    this._reconnectAttempts = 0;
    this._manualClose = false;
    this._reconnectTimer = null;
  }

  on(event, callback) {
    this._listeners[event].push(callback);
    return () => {
      this._listeners[event] = this._listeners[event].filter((cb) => cb !== callback);
    };
  }

  _emit(event, data) {
    for (const cb of this._listeners[event]) cb(data);
  }

  _wsUrl() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${location.host}/ws`;
  }

  _open(firstMessage) {
    this._manualClose = false;
    this._pendingFirst = firstMessage;
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer);
      this._reconnectTimer = null;
    }

    const ws = new WebSocket(this._wsUrl());
    this.ws = ws;

    ws.addEventListener("open", () => {
      this._reconnectAttempts = 0;
      if (this._pendingFirst) ws.send(JSON.stringify(this._pendingFirst));
      this._emit("open");
    });

    ws.addEventListener("message", (ev) => {
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === "session") {
        saveSession({ room_code: msg.room_code, player_id: msg.player_id, token: msg.token });
        this._emit("session", msg);
      } else if (msg.type === "state") {
        this._emit("state", msg);
      } else if (msg.type === "error") {
        this._emit("error", msg);
      } else if (msg.type === "emote") {
        this._emit("emote", msg);
      }
    });

    ws.addEventListener("close", () => {
      this._emit("close");
      if (!this._manualClose) this._scheduleReconnect();
    });
  }

  createRoom(playerName, roomName, targetScore, avatar) {
    saveName(playerName);
    this._open({ type: "create_room", player_name: playerName, room_name: roomName, target_score: targetScore, avatar });
  }

  joinRoom(playerName, roomCode, avatar) {
    saveName(playerName);
    this._open({ type: "join_room", player_name: playerName, room_code: roomCode, avatar });
  }

  /** Attempt to resume a saved session. Returns false if there was nothing to resume. */
  rejoinSaved() {
    const session = loadSession();
    if (!session) return false;
    this._open({ type: "rejoin", ...session });
    return true;
  }

  _scheduleReconnect() {
    const session = loadSession();
    if (!session) return; // nothing worth silently retrying
    this._reconnectAttempts += 1;
    const delay = Math.min(RECONNECT_BASE_MS * Math.pow(1.6, this._reconnectAttempts - 1), RECONNECT_MAX_MS);
    this._reconnectTimer = setTimeout(() => {
      if (this._manualClose) return;
      this._open({ type: "rejoin", ...session });
    }, delay);
  }

  send(action) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(action));
      return true;
    }
    return false;
  }

  playCard(code) {
    return this.send({ type: "play_card", card: code });
  }
  startGame(targetScore) {
    return this.send({ type: "start_game", target_score: targetScore });
  }
  swapSeat(seat) {
    return this.send({ type: "swap_seat", seat });
  }
  kick(targetPlayerId) {
    return this.send({ type: "kick", target_player_id: targetPlayerId });
  }
  leave() {
    return this.send({ type: "leave" });
  }
  playAgain() {
    return this.send({ type: "play_again" });
  }
  sendEmote(emote) {
    return this.send({ type: "emote", emote });
  }

  close() {
    this._manualClose = true;
    if (this._reconnectTimer) clearTimeout(this._reconnectTimer);
    if (this.ws) this.ws.close();
  }
}
