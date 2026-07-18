# Dehla Pakad

A locally-hosted, browser-playable implementation of **Dehla Pakad**, the
classic 4-player Indian trick-taking card game. Python backend (game
engine + WebSocket server), plain HTML/CSS/JS frontend with no build
step. Runs entirely on your local network — no internet required at
runtime, no external assets, no database.

## Requirements

- Python 3.9+
- 4 players on the same local network (Wi-Fi/LAN), each with a browser

## Running it

### Option A: install/start/stop scripts (recommended)

These create an isolated virtual environment at `.venv/` and run the
server in the background, writing its PID to `run/server.pid` and its
output to `logs/`.

**Windows (PowerShell):**

```powershell
scripts\windows\install.ps1     # one-time setup
scripts\windows\start.ps1       # start the server in the background
scripts\windows\stop.ps1        # stop it
```

If PowerShell blocks the scripts with an execution-policy error, run them as:
`powershell -ExecutionPolicy Bypass -File scripts\windows\start.ps1`

Optional args: `scripts\windows\start.ps1 -Port 8000 -BindHost 0.0.0.0`

**Linux:**

```bash
chmod +x scripts/linux/*.sh    # first time only
scripts/linux/install.sh        # one-time setup
scripts/linux/start.sh          # start the server in the background
scripts/linux/stop.sh           # stop it
```

Optional args: `scripts/linux/start.sh [port] [bind-host]` (defaults: `8000` `0.0.0.0`)

`start` refuses to launch a second copy if one is already running (per
the PID file); `stop` is safe to run even if nothing is running.

### Option B: run it directly

```bash
pip install -r backend/requirements.txt
python backend/server.py
```

This starts the server in the foreground (Ctrl+C to stop) and prints the
URL to open, e.g.:

```
Dehla Pakad starting - open http://192.168.1.42:8000 on this LAN (or http://localhost:8000 locally)
```

---

Open that URL on the host machine, and have the other three players open
the same `http://<host-ip>:8000` address in their own browsers (phones,
laptops, tablets — anything with a modern browser).

Optional flags:

```bash
python backend/server.py --port 8000 --host 0.0.0.0
```

## Two ways to get everyone to the same table

1. **One host, shared IP.** One person runs the server; everyone else
   just opens `http://<host-ip>:8000` and either creates or joins a
   table by its 5-letter code.
2. **Everyone runs their own instance, no IP-sharing needed.** Each
   player runs `python backend/server.py` on their own machine, then
   uses **"Browse LAN tables"** on the main menu to discover tables
   hosted by others on the same network and join with one click — no
   typing an IP or code.

Discovery works by every running instance broadcasting a small UDP
packet on port `37020` a few times a second, describing itself (LAN IP,
HTTP port, rooms it's hosting). Each instance also listens for those
broadcasts from others and exposes what it's found via
`GET /api/lan-rooms`, which the frontend polls. If a discovered table is
on a different machine, clicking "Join" just navigates your browser to
that machine's URL with `?join=<code>` — the app finishes the join
automatically once it loads there.

## Firewall notes

Your OS firewall may prompt you (or silently block) the first time you
run this. You need to allow, for the Python process:

- **Inbound TCP** on the HTTP port (default `8000`) — so other players'
  browsers can reach the game server.
- **Inbound and outbound UDP** on port `37020` — so LAN table discovery
  can broadcast and receive.

If "Browse LAN tables" isn't finding anything, direct join-by-code still
works fine as long as the HTTP port is reachable — LAN discovery is a
convenience layer, not a requirement.

## Playing

- Enter a display name (saved locally so you don't have to retype it).
- Host a table (pick a name and a target score, default 100) or join one
  by code / by browsing.
- In the lobby, tap any seat to sit there or swap seats; the host can
  remove players and starts the game once all 4 seats are filled.
- Seats across the table from each other are partners — matching colors
  (Team A / Team B) make this obvious throughout.
- Play by clicking a card in your hand; illegal moves are rejected with
  a clear message (you must follow the suit led if you can).
- The match plays to the target score across as many rounds as it takes,
  with a full scoring recap after each round and a final summary (with a
  "Play again" option for the host) once a team wins.
- Refreshing the page or a dropped connection won't lose your seat — the
  app silently rejoins your session.
- Use the speaker icon (top-right) to mute/unmute; the setting is saved
  locally.

## Project layout

```
dehla-pakad/
  scripts/
    windows/                # install.ps1, start.ps1, stop.ps1
    linux/                    # install.sh, start.sh, stop.sh
  backend/
    requirements.txt
    server.py             # FastAPI app, REST + WebSocket routes, entrypoint
    discovery.py           # UDP LAN broadcast/listen
    connection_manager.py  # tracks sockets per room/player, broadcast helper
    game/
      cards.py
      rules.py
      round.py
      match.py
      room.py
    tests/
      test_sim.py          # randomized full-match simulation w/ invariants
      test_room.py          # lobby/reconnect/game-flow tests
  frontend/
    index.html
    css/style.css
    js/
      app.js                # screen routing + all rendering
      ws.js                  # WebSocket client, reconnect/session handling
      api.js                  # REST helpers (lan-rooms, server-info)
      cards.js                 # maps card codes to the bundled SVG assets
      sound.js                  # synthesized SFX (Web Audio API)
    assets/cards/            # 52 card-face SVGs + back.svg (MIT-licensed,
                              # bundled locally - see CONTEXT.md)
  README.md
  CONTEXT.md               # architecture/decisions reference for future dev
```

## Rules implemented

Standard 52-card deck, 4 players in fixed partnerships (seats 0 & 2 vs.
seats 1 & 3, opposite seats are partners). Every round the dealer deals
all 13 cards at once; there is no trump until a player can't follow the
suit led and plays off-suit for the first time in the round — that suit
becomes trump for the rest of the round (and can still take effect
within the very trick it's revealed in). Whoever wins a trick collects
it immediately and leads next. A round's score for each team is
`tricks won × 1 + tens captured × 10`, computed independently for both
teams every round (they are **not** competing for a single score) —
except a clean sweep (one team wins all 13 tricks), which is worth a
flat 50 for that team and 0 for the other. The deal passes one seat to
the right after every round regardless of who won. The match ends the
moment a team's cumulative score reaches the target.

## Running the tests

If you used the install scripts, use the venv's Python (adjust the path
for your OS: `.venv\Scripts\python.exe` on Windows, `.venv/bin/python`
on Linux):

```bash
.venv/bin/python -m pip install pytest
cd backend
../.venv/bin/python -m pytest tests/ -v
```

Otherwise, plain:

```bash
pip install -r backend/requirements.txt pytest
cd backend
python -m pytest tests/ -v
```

The test suite plays out thousands of randomized-but-legal rounds and
hundreds of full matches, asserting card conservation, tens-sum-to-4,
round-score-sums-to-53 (or 50/0 on a clean sweep), dealer rotation, and
match termination — plus lobby/reconnect/seating/permission tests at the
room layer.
