import { GameSocket, loadSession, saveName, loadName, clearSession, loadAvatar, saveAvatar } from "./ws.js";
import { getLanRooms, getServerInfo } from "./api.js";
import { getCardFaceSrc, getCardBackSrc, warmCardCache } from "./cards.js";
import { renderQrToCanvas } from "./qrcode.js";
import { burstConfetti } from "./confetti.js";
import { getStats, recordMatchResult, resetStats } from "./stats.js";
import * as sound from "./sound.js";

const POSITIONS = ["south", "west", "north", "east"];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Must match backend/game/room.py ALLOWED_AVATARS exactly.
const AVATAR_CHOICES = ["\u{1F642}", "\u{1F60E}", "\u{1F920}", "\u{1F984}", "\u{1F98A}", "\u{1F431}", "\u{1F436}", "\u{1F43C}", "\u{1F438}", "\u{1F47B}", "\u{1F916}", "\u{1F9D9}"];
// Must match backend/server.py ALLOWED_EMOTES exactly.
const EMOTES = ["\u{1F44D}", "\u{1F44F}", "\u{1F602}", "\u{1F62E}", "\u{1F624}", "\u{1F614}", "\u{1F3C6}", "\u{1F631}"];

const THEME_KEY = "dehla-pakad:theme";
const MOTION_KEY = "dehla-pakad:motion";

const socket = new GameSocket();
let currentState = null;
let attemptingRejoin = false;
let pendingJoinCode = null;
let lanPollTimer = null;
let processingChain = Promise.resolve();
let selectedAvatar = loadAvatar();
let lastCompletedTrick = null; // { cards, winnerSeat } - for the "last trick" recall overlay
let lastScores = null; // [teamAScore, teamBScore] - for the scoreboard count-up bump
let systemThemeQuery = null;

// ------------------------------------------------------------- utilities
function $(id) {
  return document.getElementById(id);
}
function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}
function initials(name) {
  return (
    (name || "?")
      .trim()
      .split(/\s+/)
      .map((w) => w[0])
      .slice(0, 2)
      .join("")
      .toUpperCase() || "?"
  );
}
function teamLabel(team) {
  return team === 0 ? "Team A" : "Team B";
}
function suitDisplay(letter) {
  return { S: "Spades ♠", H: "Hearts ♥", D: "Diamonds ♦", C: "Clubs ♣" }[letter] || letter;
}
function showScreen(name) {
  document.querySelectorAll(".screen").forEach((el) => el.classList.toggle("active", el.dataset.screen === name));
  if (name !== "table") $("last-trick-btn").classList.add("hidden");
  else updateLastTrickButton();
}
function showToast(message, isError = false) {
  const region = $("toast-region");
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = message;
  region.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}
function computeLegalMoves(hand, ledSuit) {
  if (!ledSuit) return hand;
  const following = hand.filter((c) => c.suit === ledSuit);
  return following.length ? following : hand;
}

// ---------------------------------------------------------------- socket
socket.on("session", () => {
  attemptingRejoin = false;
});

socket.on("error", (msg) => {
  showToast(msg.message, true);
  sound.sfxError();
  if (attemptingRejoin) {
    attemptingRejoin = false;
    clearSession();
    currentState = null;
    showScreen(loadName() ? "menu" : "name");
  }
});

socket.on("close", () => {
  if (currentState) showToast("Connection lost — trying to reconnect…", true);
});

socket.on("state", (msg) => {
  processingChain = processingChain.then(() => processStateMessage(msg)).catch((err) => console.error(err));
});

socket.on("emote", (msg) => {
  const mySeat = currentState?.your_seat;
  if (mySeat === null || mySeat === undefined || msg.seat === null || msg.seat === undefined) return;
  showEmoteBubble(msg.seat, mySeat, msg.emote);
});

function connectAndRejoin() {
  attemptingRejoin = true;
  const started = socket.rejoinSaved();
  if (!started) {
    attemptingRejoin = false;
    showScreen(loadName() ? "menu" : "name");
  }
}

// ----------------------------------------------------------- state -> UI
async function processStateMessage(msg) {
  const prevState = currentState;
  const newState = msg.state;
  const event = msg.event;
  const mySeat = newState.your_seat ?? prevState?.your_seat;

  if (event?.type === "game_started") {
    currentState = newState;
    lastCompletedTrick = null;
    lastScores = null;
    updateLastTrickButton();
    showScreen("table");
    await showDealOverlay();
    render(newState);
    announceTurnIfNeeded(prevState, newState);
    return;
  }

  if (event?.type === "trick_won" || event?.type === "round_complete") {
    if (mySeat !== null && mySeat !== undefined && event.trick_cards) {
      renderTrickArea(event.trick_cards, mySeat);
      lastCompletedTrick = { cards: event.trick_cards, winnerSeat: event.trick_winner_seat };
      updateLastTrickButton();
      sound.sfxCardPlay();
      if (event.trump_revealed) sound.sfxTrumpReveal();
      await sleep(450);
      sound.sfxTrickWon();
      animateTrickCollect(mySeat, event.trick_winner_seat);
      await sleep(500);
    }
    currentState = newState;
    if (event.type === "round_complete" && event.scoring) {
      render(newState);
      const isSweep = event.scoring.clean_sweep !== null && event.scoring.clean_sweep !== undefined;
      if (isSweep) burstConfetti($("confetti-layer"));
      await showRoundEndOverlay(event.scoring);
      if (event.match_complete) {
        sound.sfxMatchWin();
        burstConfetti($("confetti-layer"), { count: 160, durationMs: 3400 });
        if (mySeat !== null && mySeat !== undefined) {
          const myTeam = mySeat % 2;
          recordMatchResult(event.match_winner === myTeam, isSweep && event.scoring.clean_sweep === myTeam);
        }
      }
      render(newState);
      return;
    }
    render(newState);
    announceTurnIfNeeded(prevState, newState);
    return;
  }

  currentState = newState;
  render(newState);

  if (event?.type === "card_played") sound.sfxCardPlay();
  if (event?.type === "trump_revealed" || event?.trump_revealed) {
    sound.sfxTrumpReveal();
    const el = $("trump-value");
    el.classList.remove("set");
    void el.offsetWidth;
    el.classList.add("set");
  }
  announceTurnIfNeeded(prevState, newState);
}

function announceTurnIfNeeded(prevState, newState) {
  if (!newState || newState.status !== "playing" || !newState.match?.round) return;
  const mySeat = newState.your_seat;
  const newTurn = newState.match.round.current_turn;
  const prevTurn = prevState?.match?.round?.current_turn;
  if (newTurn === mySeat && newTurn !== prevTurn) sound.sfxYourTurn();
}

function render(state) {
  if (!state) return;
  if (state.status === "lobby") {
    renderLobby(state);
    showScreen("lobby");
  } else if (state.status === "playing") {
    renderTable(state);
    showScreen("table");
  } else if (state.status === "finished") {
    renderSummary(state);
    showScreen("summary");
  }
}

// -------------------------------------------------------------- overlays
function showDealOverlay() {
  return new Promise((resolve) => {
    const overlay = $("deal-overlay");
    overlay.classList.remove("hidden");
    for (let i = 0; i < 6; i++) setTimeout(() => sound.sfxCardPlay(), i * 90);
    setTimeout(() => {
      overlay.classList.add("hidden");
      resolve();
    }, 900);
  });
}

function showRoundEndOverlay(scoring) {
  return new Promise((resolve) => {
    const overlay = $("round-end-overlay");
    const title = $("round-end-title");
    const banner = $("clean-sweep-banner");
    const grid = $("tally-grid");
    const continueBtn = $("round-end-continue");
    const isSweep = scoring.clean_sweep !== null && scoring.clean_sweep !== undefined;

    title.textContent = isSweep ? "Clean Sweep!" : "Round Complete";
    banner.classList.toggle("hidden", !isSweep);

    grid.innerHTML = [0, 1]
      .map(
        (team) => `
      <div class="tally-team team-${team}">
        <h3>${teamLabel(team)}</h3>
        <div class="tally-line"><span>Tricks</span><span>${scoring.tricks_won[team]}</span></div>
        <div class="tally-line"><span>Tens</span><span>${scoring.tens_captured[team]}</span></div>
        <div class="tally-score">${scoring.scores[team]}</div>
      </div>`
      )
      .join("");

    overlay.classList.remove("hidden");
    if (isSweep) sound.sfxCleanSweep();
    else sound.sfxRoundTally();

    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      overlay.classList.add("hidden");
      continueBtn.removeEventListener("click", finish);
      resolve();
    };
    continueBtn.addEventListener("click", finish);
    setTimeout(finish, 5000);
  });
}

function animateTrickCollect(mySeat, winnerSeat) {
  const pos = POSITIONS[(winnerSeat - mySeat + 4) % 4];
  const vector = { south: [0, 120], north: [0, -120], west: [-160, 0], east: [160, 0] }[pos];
  document.querySelectorAll(".trick-card").forEach((el) => {
    el.style.setProperty("--cx", vector[0] + "px");
    el.style.setProperty("--cy", vector[1] + "px");
    el.classList.add("collecting");
  });
}

// ------------------------------------------------------------- last trick
function updateLastTrickButton() {
  $("last-trick-btn").classList.toggle("hidden", !lastCompletedTrick);
}

function showLastTrickOverlay() {
  if (!lastCompletedTrick || !currentState) return;
  const mySeat = currentState.your_seat;
  if (mySeat === null || mySeat === undefined) return;
  renderTrickArea(lastCompletedTrick.cards, mySeat, "last-trick-area");
  const winner = currentState.players.find((p) => p.seat === lastCompletedTrick.winnerSeat);
  $("last-trick-winner").textContent = winner ? `Won by ${winner.name} (${teamLabel(lastCompletedTrick.winnerSeat % 2)})` : "";
  $("last-trick-overlay").classList.remove("hidden");
}

// ------------------------------------------------------------------ emotes
function buildEmoteBar() {
  const bar = $("emote-bar");
  bar.innerHTML = "";
  for (const emote of EMOTES) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "emote-btn";
    btn.textContent = emote;
    btn.setAttribute("aria-label", "Send reaction");
    btn.addEventListener("click", () => socket.sendEmote(emote));
    bar.appendChild(btn);
  }
}

function showEmoteBubble(fromSeat, mySeat, emote) {
  const pos = POSITIONS[(fromSeat - mySeat + 4) % 4];
  const layer = $("emote-layer");
  if (!layer) return;
  const bubble = document.createElement("span");
  bubble.className = `emote-bubble emote-anchor-${pos}`;
  bubble.textContent = emote;
  layer.appendChild(bubble);
  setTimeout(() => bubble.remove(), 2000);
}

// ------------------------------------------------------------------ avatars
function buildAvatarPicker() {
  const picker = $("avatar-picker");
  picker.innerHTML = "";
  for (const avatar of AVATAR_CHOICES) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "avatar-option";
    btn.textContent = avatar;
    btn.setAttribute("role", "radio");
    btn.setAttribute("aria-checked", String(avatar === selectedAvatar));
    btn.addEventListener("click", () => {
      selectedAvatar = avatar;
      saveAvatar(avatar);
      picker.querySelectorAll(".avatar-option").forEach((el) => el.setAttribute("aria-checked", String(el.textContent === avatar)));
    });
    picker.appendChild(btn);
  }
}

// ------------------------------------------------------------------ theme & motion
function applySettings() {
  const theme = localStorage.getItem(THEME_KEY) || "auto";
  const motion = localStorage.getItem(MOTION_KEY) || "auto";
  $("settings-theme").value = theme;
  $("settings-motion").value = motion;
  applyTheme(theme);
  applyMotion(motion);
}

function applyTheme(value) {
  localStorage.setItem(THEME_KEY, value);
  if (systemThemeQuery) {
    systemThemeQuery.onchange = null;
    systemThemeQuery = null;
  }
  if (value === "light") {
    document.documentElement.dataset.theme = "light";
  } else if (value === "dark") {
    document.documentElement.dataset.theme = "dark";
  } else {
    systemThemeQuery = window.matchMedia("(prefers-color-scheme: light)");
    const sync = () => {
      document.documentElement.dataset.theme = systemThemeQuery.matches ? "light" : "dark";
    };
    systemThemeQuery.onchange = sync;
    sync();
  }
}

function applyMotion(value) {
  localStorage.setItem(MOTION_KEY, value);
  if (value === "auto") delete document.documentElement.dataset.motion;
  else document.documentElement.dataset.motion = value;
}

// -------------------------------------------------------------------- stats
function renderStats() {
  const stats = getStats();
  const panel = $("stats-panel");
  if (stats.played === 0) {
    panel.innerHTML = '<p class="stats-empty">No matches finished on this device yet - go win one.</p>';
    return;
  }
  const winRate = Math.round((stats.won / stats.played) * 100);
  panel.innerHTML = `
    <div class="stats-row"><span class="stats-label">Matches played</span><span class="stats-value">${stats.played}</span></div>
    <div class="stats-row"><span class="stats-label">Matches won</span><span class="stats-value">${stats.won}</span></div>
    <div class="stats-row"><span class="stats-label">Win rate</span><span class="stats-value">${winRate}%</span></div>
    <div class="stats-row"><span class="stats-label">Clean sweeps won</span><span class="stats-value">${stats.cleanSweepsWon}</span></div>
  `;
}

// ---------------------------------------------------------------- lobby
function renderLobby(state) {
  $("lobby-room-name").textContent = state.room_name;
  $("lobby-room-code").textContent = state.room_code;
  const me = state.players.find((p) => p.player_id === state.your_player_id);
  const isHost = !!me?.is_host;

  const seatsEl = $("lobby-seats");
  seatsEl.innerHTML = "";
  for (let seat = 0; seat < 4; seat++) {
    const player = state.players.find((p) => p.seat === seat);
    const team = seat % 2;
    const card = document.createElement("div");
    card.className = `seat-card ${player ? "team-" + team : "empty"}`;
    if (player) {
      card.innerHTML = `
        <div class="seat-name"><span class="dot team-${team}"></span>${escapeHtml(player.avatar || "")} ${escapeHtml(player.name)}
          ${player.is_host ? '<span class="seat-tag host">host</span>' : ""}
          ${!player.connected ? '<span class="seat-tag disconnected">offline</span>' : ""}
        </div>
        <div class="seat-meta">Seat ${seat + 1} · ${teamLabel(team)}</div>
        ${isHost && player.player_id !== state.your_player_id ? `<div class="seat-actions"><button class="link-btn" data-kick="${player.player_id}">remove</button></div>` : ""}
      `;
    } else {
      card.innerHTML = `<div class="seat-name">Empty seat</div><div class="seat-meta">Seat ${seat + 1} · ${teamLabel(team)} · tap to sit</div>`;
    }
    if (!player || player.player_id !== state.your_player_id) {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("[data-kick]")) return;
        socket.swapSeat(seat);
      });
    }
    seatsEl.appendChild(card);
  }
  seatsEl.querySelectorAll("[data-kick]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      socket.kick(btn.dataset.kick);
    });
  });

  const targetInput = $("lobby-target-score");
  const targetReadonly = $("lobby-target-score-readonly");
  if (isHost) {
    targetInput.classList.remove("hidden");
    targetReadonly.classList.add("hidden");
    if (document.activeElement !== targetInput) targetInput.value = state.target_score;
  } else {
    targetInput.classList.add("hidden");
    targetReadonly.classList.remove("hidden");
    targetReadonly.textContent = state.target_score;
  }

  const seatedCount = state.players.filter((p) => p.seat !== null).length;
  $("start-game-btn").disabled = !(isHost && seatedCount === 4);
  $("lobby-hint").textContent = isHost
    ? seatedCount === 4
      ? "Ready when you are."
      : `Waiting for ${4 - seatedCount} more player(s)…`
    : seatedCount === 4
      ? "Waiting for the host to start…"
      : `Waiting for ${4 - seatedCount} more player(s)…`;
}

// ---------------------------------------------------------------- table
function renderTable(state) {
  const match = state.match;
  if (!match || !match.round) return;
  const round = match.round;
  const mySeat = state.your_seat;
  if (mySeat === null || mySeat === undefined) return;

  renderScoreboard(match, round);
  renderTrumpIndicator(round);
  renderSeats(state, round, mySeat);
  renderTrickArea(round.current_trick, mySeat);
  renderYourHand(round, mySeat);
  renderTurnBanner(state, round, mySeat);
}

const SUIT_SYMBOL = { S: "♠", H: "♥", D: "♦", C: "♣" };

function tensIconsHtml(cards) {
  if (!cards || !cards.length) return '<span class="ten-icon-none">none yet</span>';
  return cards
    .map((c) => {
      const red = c.suit === "H" || c.suit === "D";
      return `<span class="ten-icon ${red ? "red" : "black"}">${SUIT_SYMBOL[c.suit] || c.suit}</span>`;
    })
    .join("");
}

function renderScoreboard(match, round) {
  const tens = round.tens_captured_live || { 0: [], 1: [] };
  const bumped = [
    lastScores !== null && match.scores[0] !== lastScores[0],
    lastScores !== null && match.scores[1] !== lastScores[1],
  ];
  lastScores = [match.scores[0], match.scores[1]];
  $("scoreboard").innerHTML = `
    <div class="score-pill team-0">
      <span class="dot team-0"></span>
      <div class="score-pill-text">
        <div class="score-pill-main">Team A <span class="score-num${bumped[0] ? " bump" : ""}">${match.scores[0]}</span></div>
        <div class="score-pill-sub">Tricks ${round.tricks_won[0]} &middot; 10s ${tensIconsHtml(tens[0])}</div>
      </div>
    </div>
    <div class="score-target">first to ${match.target_score}</div>
    <div class="score-pill team-1">
      <div class="score-pill-text score-pill-text-right">
        <div class="score-pill-main">Team B <span class="score-num${bumped[1] ? " bump" : ""}">${match.scores[1]}</span></div>
        <div class="score-pill-sub">Tricks ${round.tricks_won[1]} &middot; 10s ${tensIconsHtml(tens[1])}</div>
      </div>
      <span class="dot team-1"></span>
    </div>
  `;
}

function renderTrumpIndicator(round) {
  $("trump-value").textContent = round.trump ? suitDisplay(round.trump) : "not yet revealed";
}

function renderSeats(state, round, mySeat) {
  for (let rel = 0; rel < 4; rel++) {
    const seat = (mySeat + rel) % 4;
    const pos = POSITIONS[rel];
    const container = $(`seat-pos-${pos}`);
    container.innerHTML = "";
    const player = state.players.find((p) => p.seat === seat);
    const team = seat % 2;
    const isActive = round.current_turn === seat && !round.complete;

    if (rel !== 0) {
      // Your own seat (south) isn't given a plaque - the hand fan below it
      // already reads as "you", and a plaque there would collide with it.
      // Opponents just get a name plaque with a card-count badge - no
      // face-down fan (it added visual noise without conveying more).
      const raw = round.hands[seat];
      const count = typeof raw === "number" ? raw : raw?.length ?? 0;
      const plaque = document.createElement("div");
      plaque.className = `seat-plaque team-${team}${isActive ? " active-turn" : ""}${player && !player.connected ? " disconnected" : ""}`;
      plaque.innerHTML = `<span class="seat-avatar team-${team}">${player?.avatar ? escapeHtml(player.avatar) : initials(player?.name)}</span>${escapeHtml(player?.name || "Empty seat")}<span class="card-count-badge">${count}</span>`;
      container.appendChild(plaque);
    }
  }
}

function renderTrickArea(currentTrick, mySeat, targetId = "trick-area") {
  const el = $(targetId);
  el.innerHTML = "";
  for (const play of currentTrick) {
    const pos = POSITIONS[(play.seat - mySeat + 4) % 4];
    const img = document.createElement("img");
    img.className = `trick-card trick-pos-${pos}`;
    img.src = getCardFaceSrc(play.card.code);
    img.alt = play.card.code;
    el.appendChild(img);
  }
}

function renderYourHand(round, mySeat) {
  const el = $("your-hand");
  el.innerHTML = "";
  const handData = round.hands[mySeat];
  if (!Array.isArray(handData)) return;
  const ledSuit = round.current_trick.length ? round.current_trick[0].card.suit : null;
  const isMyTurn = round.current_turn === mySeat && !round.complete;
  const legalCodes = new Set((isMyTurn ? computeLegalMoves(handData, ledSuit) : []).map((c) => c.code));

  for (const card of handData) {
    const img = document.createElement("img");
    img.className = "hand-card";
    img.src = getCardFaceSrc(card.code);
    img.alt = card.code;
    const isPlayable = isMyTurn && legalCodes.has(card.code);
    if (!isPlayable) {
      img.classList.add("disabled");
      img.tabIndex = -1;
    } else {
      img.classList.add("playable");
      img.tabIndex = 0;
    }
    img.addEventListener("focus", () => img.classList.add("kbd-focus"));
    img.addEventListener("blur", () => img.classList.remove("kbd-focus"));
    img.addEventListener("click", () => {
      if (!isMyTurn || !legalCodes.has(card.code)) {
        sound.sfxError();
        showToast(isMyTurn ? "You must follow suit" : "It's not your turn", true);
        return;
      }
      img.classList.add("playing");
      socket.playCard(card.code);
    });
    el.appendChild(img);
  }
}

function wireHandKeyboardNav() {
  $("your-hand").addEventListener("keydown", (ev) => {
    if (!["ArrowLeft", "ArrowRight", "Enter", " "].includes(ev.key)) return;
    const playable = Array.from($("your-hand").querySelectorAll("img.hand-card.playable"));
    if (!playable.length) return;
    const focused = document.activeElement;
    if (ev.key === "Enter" || ev.key === " ") {
      if (playable.includes(focused)) {
        ev.preventDefault();
        focused.click();
      }
      return;
    }
    ev.preventDefault();
    const idx = playable.indexOf(focused);
    let next;
    if (idx === -1) next = ev.key === "ArrowRight" ? 0 : playable.length - 1;
    else next = (idx + (ev.key === "ArrowRight" ? 1 : -1) + playable.length) % playable.length;
    playable[next].focus();
  });
}

function renderTurnBanner(state, round, mySeat) {
  const el = $("turn-banner");
  if (round.complete) {
    el.textContent = "";
    return;
  }
  if (round.current_turn === mySeat) {
    el.textContent = "Your turn";
  } else {
    const p = state.players.find((pl) => pl.seat === round.current_turn);
    el.textContent = p ? `${p.name}'s turn` : "";
  }
}

// -------------------------------------------------------------- summary
function renderSummary(state) {
  const match = state.match;
  const winnerTeam = match.winner;
  $("summary-winner").textContent = winnerTeam !== null && winnerTeam !== undefined ? `${teamLabel(winnerTeam)} wins!` : "Match complete";
  $("summary-scores").innerHTML = `
    <div class="tally-team team-0"><h3>Team A</h3><div class="tally-score">${match.scores[0]}</div></div>
    <div class="tally-team team-1"><h3>Team B</h3><div class="tally-score">${match.scores[1]}</div></div>
  `;
  $("summary-history").innerHTML = match.rounds_history
    .map(
      (r) => `
    <div class="summary-history-row">
      <span>Round ${r.round_number}${r.clean_sweep !== null && r.clean_sweep !== undefined ? " · Kot" : ""}</span>
      <span>A ${r.scores[0]} — B ${r.scores[1]}</span>
    </div>`
    )
    .join("");
  const me = state.players.find((p) => p.player_id === state.your_player_id);
  $("play-again-btn").classList.toggle("hidden", !me?.is_host);
}

// ---------------------------------------------------------- LAN browse
function startLanPolling() {
  refreshLanRooms();
  lanPollTimer = setInterval(refreshLanRooms, 2000);
}
function stopLanPolling() {
  if (lanPollTimer) clearInterval(lanPollTimer);
  lanPollTimer = null;
}
async function refreshLanRooms() {
  try {
    renderLanRooms(await getLanRooms());
  } catch {
    /* transient network hiccup - next poll will retry */
  }
}
function renderLanRooms(rooms) {
  const list = $("lan-room-list");
  const empty = $("lan-empty-state");
  list.innerHTML = "";
  if (!rooms.length) {
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  for (const r of rooms) {
    const card = document.createElement("div");
    card.className = "lan-room-card";
    const statusLabel = r.status === "lobby" ? "in lobby" : r.status === "playing" ? "in progress" : "finished";
    card.innerHTML = `
      <div class="lan-room-info">
        <h3>${escapeHtml(r.name)}</h3>
        <p>${r.player_count}/4 players · ${statusLabel}</p>
      </div>
      <button class="btn btn-secondary" type="button">Join</button>
    `;
    card.querySelector("button").addEventListener("click", () => {
      window.location.href = `http://${r.host_ip}:${r.host_port}/?join=${r.code}`;
    });
    list.appendChild(card);
  }
}

async function buildJoinLink(code) {
  try {
    const info = await getServerInfo();
    return `http://${info.ip}:${info.port}/?join=${code}`;
  } catch {
    return `${location.origin}/?join=${code}`;
  }
}

// ------------------------------------------------------------- controls
function wireStaticHandlers() {
  $("mute-toggle").setAttribute("aria-pressed", sound.isMuted() ? "true" : "false");
  $("mute-toggle").addEventListener("click", () => {
    const nowMuted = sound.toggleMuted();
    $("mute-toggle").setAttribute("aria-pressed", nowMuted ? "true" : "false");
  });

  $("name-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const name = $("name-input").value.trim();
    if (!name) return;
    sound.primeAudio();
    saveName(name);
    $("menu-player-name").textContent = name;
    if (pendingJoinCode) {
      const code = pendingJoinCode;
      pendingJoinCode = null;
      socket.joinRoom(name, code, selectedAvatar);
    } else {
      showScreen("menu");
    }
  });

  $("change-name-btn").addEventListener("click", () => {
    $("name-input").value = loadName();
    showScreen("name");
  });

  $("menu-host-btn").addEventListener("click", () => showScreen("host"));
  $("menu-join-btn").addEventListener("click", () => showScreen("join"));
  $("menu-browse-btn").addEventListener("click", () => {
    showScreen("browse");
    startLanPolling();
  });

  document.querySelectorAll("[data-back]").forEach((btn) => {
    btn.addEventListener("click", () => {
      stopLanPolling();
      showScreen(btn.dataset.back);
    });
  });

  $("host-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    sound.primeAudio();
    const roomName = $("host-room-name").value.trim();
    const targetScore = parseInt($("host-target-score").value, 10) || 100;
    socket.createRoom(loadName(), roomName, targetScore, selectedAvatar);
  });

  const joinCodeInput = $("join-code");
  joinCodeInput.addEventListener("input", () => {
    joinCodeInput.value = joinCodeInput.value.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 5);
  });
  $("join-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    sound.primeAudio();
    const code = joinCodeInput.value.trim();
    if (code.length !== 5) {
      showToast("Enter the 5-letter table code", true);
      return;
    }
    socket.joinRoom(loadName(), code, selectedAvatar);
  });

  $("copy-code-btn").addEventListener("click", async () => {
    if (!currentState) return;
    try {
      await navigator.clipboard.writeText(currentState.room_code);
      showToast("Code copied");
    } catch {
      showToast("Could not copy", true);
    }
  });
  $("copy-link-btn").addEventListener("click", async () => {
    if (!currentState) return;
    const link = await buildJoinLink(currentState.room_code);
    try {
      await navigator.clipboard.writeText(link);
      showToast("Join link copied");
    } catch {
      showToast("Could not copy", true);
    }
  });
  $("show-qr-btn").addEventListener("click", async () => {
    if (!currentState) return;
    const panel = $("qr-panel");
    const willShow = panel.classList.contains("hidden");
    if (willShow) {
      const link = await buildJoinLink(currentState.room_code);
      renderQrToCanvas($("qr-canvas"), link);
    }
    panel.classList.toggle("hidden", !willShow);
  });

  $("menu-stats-btn").addEventListener("click", () => {
    renderStats();
    showScreen("stats");
  });
  $("stats-reset-btn").addEventListener("click", () => {
    resetStats();
    renderStats();
  });

  $("settings-toggle").addEventListener("click", () => $("settings-overlay").classList.remove("hidden"));
  $("settings-close").addEventListener("click", () => $("settings-overlay").classList.add("hidden"));
  $("settings-theme").addEventListener("change", (ev) => applyTheme(ev.target.value));
  $("settings-motion").addEventListener("change", (ev) => applyMotion(ev.target.value));

  $("last-trick-btn").addEventListener("click", showLastTrickOverlay);
  $("last-trick-close").addEventListener("click", () => $("last-trick-overlay").classList.add("hidden"));

  wireHandKeyboardNav();

  $("start-game-btn").addEventListener("click", () => {
    const val = parseInt($("lobby-target-score").value, 10);
    socket.startGame(Number.isFinite(val) && val > 0 ? val : undefined);
  });

  $("leave-lobby-btn").addEventListener("click", () => {
    socket.leave();
    socket.close();
    clearSession();
    currentState = null;
    showScreen("menu");
  });

  $("play-again-btn").addEventListener("click", () => socket.playAgain());
  $("back-to-menu-btn").addEventListener("click", () => {
    socket.close();
    clearSession();
    currentState = null;
    showScreen("menu");
  });
}

// ------------------------------------------------------------------ boot
function boot() {
  warmCardCache();
  wireStaticHandlers();
  buildAvatarPicker();
  buildEmoteBar();
  applySettings();

  const params = new URLSearchParams(location.search);
  pendingJoinCode = params.get("join")?.trim().toUpperCase() || null;

  const savedName = loadName();
  if (savedName) {
    $("name-input").value = savedName;
    $("menu-player-name").textContent = savedName;
  }

  const savedSession = loadSession();
  if (savedSession) {
    connectAndRejoin();
    showScreen(savedName ? "menu" : "name");
  } else if (pendingJoinCode && savedName) {
    const code = pendingJoinCode;
    pendingJoinCode = null;
    socket.joinRoom(savedName, code, selectedAvatar);
  } else if (savedName) {
    showScreen("menu");
  } else {
    showScreen("name");
  }
}

boot();
