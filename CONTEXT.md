# Context for future development

**Keep this file up to date.** Whenever you change architecture, the wire
protocol, the scoring/rules logic, the card asset source, or the file
layout, update the relevant section here in the same change. This file
exists so a future session (human or Claude) can get oriented without
re-reading every file first.

## What this is

Dehla Pakad, a 4-player Indian trick-taking card game, playable over a
local network. Python/FastAPI backend (game engine + WebSocket server),
plain HTML/CSS/JS frontend (no build step, no framework, ES modules
loaded directly by the browser). No database - everything is in-memory
and resets when the server restarts. No internet access needed at
runtime (LAN-only), though see "Card art" below for one caveat about
*build-time* internet use.

Full rules are specified in the original build brief; the short version
is in `README.md` under "Rules implemented" - keep both in sync if the
rules ever change.

## Directory layout

```
dehla-pakad/
  scripts/
    windows/               # install.ps1 / start.ps1 / stop.ps1 (see "Install/start/stop scripts")
    linux/                  # install.sh / start.sh / stop.sh - same behavior, mirrored logic
  backend/
    server.py            # FastAPI app: REST + /ws WebSocket endpoint, entrypoint
    discovery.py          # UDP LAN broadcast/listen for "browse LAN tables"
    connection_manager.py # tracks sockets per room/player, broadcasts filtered state
    game/                 # pure game logic, no networking, fully unit-testable
      cards.py             # Card/Suit, deck construction, wire-code (de)serialization
      rules.py              # legal-move calculation, trick-winner evaluation
      round.py               # one 13-trick round: dealing, trump auto-reveal, scoring
      match.py                 # sequence of rounds, running scores, dealer rotation
      room.py                   # lobby/seats/teams/reconnection, wraps Match for the WS layer
    tests/
      test_sim.py           # randomized simulation tests (thousands of rounds/matches)
      test_room.py           # lobby/reconnect/permission tests
      conftest.py             # adds backend/ to sys.path so `import game...` works
  frontend/
    index.html             # all screens live in this one file, shown/hidden by app.js
    css/style.css           # the whole visual identity ("Baithak": felt green + brass gold)
    js/
      app.js                 # screen routing, all rendering, all game-event orchestration
      ws.js                   # WebSocket client: connect/reconnect, session persistence
      api.js                   # REST helpers (GET /api/lan-rooms, /api/server-info)
      cards.js                  # maps card codes -> asset URLs (see "Card art" below)
      sound.js                   # Web Audio API synthesized SFX, mute toggle
    assets/cards/             # 52 card-face SVGs + back.svg + LICENSE (see below)
  README.md                 # user-facing setup/run instructions
  CONTEXT.md               # this file
```

## Running it

Preferred: `scripts/windows/{install,start,stop}.ps1` or
`scripts/linux/{install,start,stop}.sh` - see "Install/start/stop
scripts" below. Manual equivalent:

```bash
pip install -r backend/requirements.txt
python backend/server.py --port 8000
```

Tests:

```bash
cd backend
python -m pytest tests/ -v
```

## Install/start/stop scripts

`scripts/windows/*.ps1` and `scripts/linux/*.sh` are deliberately kept in
lockstep - same three-script shape, same behavior, same defaults. If you
change one platform's behavior, mirror it in the other.

- **install**: creates a venv at `<root>/.venv` (idempotent - reuses it
  if it already exists) and installs `backend/requirements.txt` into it.
  A venv created on one OS is **not** portable to the other (different
  internal layout: `.venv/Scripts/python.exe` on Windows vs.
  `.venv/bin/python` on Linux) - if you're testing both platforms
  against the same checkout (e.g. Windows + WSL sharing a mounted
  filesystem), delete `.venv` between runs or they'll collide.
- **start**: launches `backend/server.py` via the venv's Python, in the
  background, writing its PID to `<root>/run/server.pid` and stdout/
  stderr to `<root>/logs/server.{out,err}.log`. Refuses to start a
  second instance if the PID file points at a still-running process.
  Accepts a port and bind host (Windows: `-Port`/`-BindHost` named
  params; Linux: positional `$1`/`$2`) - both default to `8000` /
  `0.0.0.0`, matching `server.py`'s own argparse defaults.
- **stop**: reads the PID file, kills that process (Linux: `TERM` then
  `KILL` after ~2.5s if it won't die), removes the PID file. Safe to run
  when nothing is running (prints a message, exits 0) and cleans up
  stale PID files pointing at dead processes.
- Neither `run/` nor `logs/` nor `.venv/` are meant to be committed -
  they're created on demand by these scripts.

These were tested end-to-end during development: the Windows scripts
directly (install -> start -> verified via `Invoke-WebRequest` against
`/api/server-info` -> confirmed "already running" guard -> stop ->
confirmed the port stopped responding -> confirmed "already stopped" is
handled gracefully); the Linux scripts via WSL Ubuntu (`bash -n` syntax
check on all three, plus a real `install.sh` run that correctly
surfaced a genuine environment issue - missing `python3.10-venv` on that
WSL image - with the exact right remediation command, which validated
the error-handling path even though a full clean run wasn't completed
due to no passwordless sudo in that sandbox).

Frontend has no build step and no package.json - `node --check <file>.js`
is enough to catch syntax errors; there's no linter configured.

## Card art

**As of the latest change, card faces/back are NOT procedurally
generated.** They're bundled static SVG files from the MIT-licensed
[MattCain/svg-playing-cards](https://github.com/MattCain/svg-playing-cards)
repo, copied into `frontend/assets/cards/`. The license file is included
there as `LICENSE-svg-playing-cards.txt` - keep it if you ever touch
that directory, per the MIT license terms.

`frontend/js/cards.js` is now just a thin mapping layer: it turns a wire
code like `"10H"` or `"AS"` into a filename like
`10_of_hearts.svg` / `ace_of_spades.svg` under `assets/cards/`, and
exposes the same small API the rest of the frontend depends on:
`getCardFaceSrc(code)`, `getCardBackSrc()`, `warmCardCache()`,
`ALL_CARD_CODES`. If you ever swap the art source again, **keep that API
surface identical** - `app.js` only calls those three functions and
doesn't care how the URLs are produced.

Filename convention in the asset pack: `{rank}_of_{suit}.svg` where rank
is `2`..`10`, `jack`, `queen`, `king`, `ace`, and suit is
`spades`/`hearts`/`diamonds`/`clubs`. Back is just `back.svg`.

These are served as plain static files (FastAPI's `StaticFiles` mount
already covers all of `frontend/`, so nothing else needed changing) -
this preserves the "zero internet access at runtime" requirement, since
the files are fetched from `localhost` like any other static asset. The
one-time *download* of these files during development did require
internet access (there's no `git` binary in this environment; they were
fetched as a GitHub zip archive via `Invoke-WebRequest` and extracted).

Earlier in this project's history, cards were 100% procedurally
generated in JS (SVG paths for pips, hand-rolled corner indices, etc.).
That code is gone now, replaced per explicit user request ("I still
don't like the cards look, use this repo ... for svg for rendering the
cards"). If a future request asks for a *different* visual style again,
either find another asset pack (check the license) or resurrect
procedural generation - don't assume the current classic-card look is
permanent.

## Key architecture decisions

### Card / seat / team model
- Cards: rank `2`..`14` (`11`=J, `12`=Q, `13`=K, `14`=A - Ace is high),
  suit one of `S`/`H`/`D`/`C`. Wire code is `f"{label}{suit}"`, e.g.
  `"10H"`, `"AS"`, `"2C"`. `Card.from_code()` in `cards.py` is
  deliberately defensive (raises `ValueError` on anything malformed) -
  the server never trusts client input, including card codes.
- Seats are `0..3` in fixed turn order `0->1->2->3->0`. Seats `0`&`2` are
  team 0 ("Team A" in the UI), seats `1`&`3` are team 1 ("Team B").
  `team_of(seat) = seat % 2`.
- The frontend rotates the visual table so *your own seat* always
  appears at the bottom ("south"). See `POSITIONS` and the `rel`
  computation in `app.js`'s `renderSeats`/`renderTrickArea`: `rel =
  (seat - mySeat + 4) % 4`, mapped to `["south","west","north","east"]`.
  This means your partner (seat+2) always lands at "north" - directly
  across the table, matching how a real table looks.

### Networking / protocol
- Single `/ws` endpoint. First message is `create_room` / `join_room` /
  `rejoin`; subsequent messages are actions (`start_game`, `swap_seat`,
  `kick`, `play_card`, `leave`, `play_again`).
- After every action, the server broadcasts a **full, per-player-filtered
  state snapshot** to everyone in the room (`room.public_state(player_id)`
  called separately per socket) - never a diff. The frontend is designed
  to always be able to fully re-render from `state` alone; the small
  `event` field alongside it (`card_played`, `trump_revealed`,
  `trick_won`, `round_complete`, ...) exists purely so the client knows
  which sound/animation to trigger, and includes extra data
  (`trick_cards`, `trick_winner_seat`, `scoring`) that the state snapshot
  alone doesn't carry once a trick has already been cleared server-side
  by the time of broadcast.
- `round.public_state(viewer_seat)` hides other players' hands (returns
  just a card *count* for anyone who isn't `viewer_seat`) - this is the
  one place where the snapshot differs per recipient.
- Live scoreboard data: `round.public_state()` includes
  `tricks_won` (always did) and `tens_captured_live` (added later - a
  dict of `{team: [captured ten cards]}` that updates trick-by-trick, not
  just at round end). If you add more "live" stats, add them here, not
  as a separate message type.
- Session persistence: `ws.js` saves `{room_code, player_id, token}` to
  `localStorage` on the `session` message, and silently attempts
  `rejoin` with it on page load / reconnect. **Gotcha for local
  multi-tab testing**: `localStorage` is shared across all tabs of the
  same browser profile/origin. If you open 4 tabs in one browser to
  simulate 4 players, the last player to (re)join overwrites the shared
  session, and if any tab reloads afterward it will silently rejoin as
  the *wrong* player. This is invisible to real users (different
  devices/browsers = independent storage) but has bitten testing in this
  project before - assume it's happening if a multi-tab test starts
  showing inconsistent identities after a reload.

### Useful debugging technique: WebSocket bot clients
For fast, deterministic testing without clicking through the UI 50
times, spin up plain Python `websockets` clients that join a room and
play random-but-legal moves automatically, leaving only the one seat
you actually want to inspect as a real browser tab. This was used
repeatedly during development (see git-less history in this session) -
there's no permanent script for it since it's throwaway, but the pattern
is: connect, send `join_room`, on each `state` message check if
`round.current_turn == your_seat` and if so pick a random card from
`legal_moves(hand, led_suit)` and send `play_card`. A room's target
score can also just be set very low (e.g. `10`) to reach match-end fast
when testing the summary screen.

Similarly, to inspect the *exact* JSON a browser tab is receiving over
the WebSocket (rather than guessing from screenshots), monkey-patch
`JSON.parse` in that tab via the browser automation JS-exec tool:
```js
window.__cap = [];
const orig = JSON.parse;
JSON.parse = function(...a) { const r = orig.apply(this, a); if (r?.type === 'state') window.__cap.push(r); return r; };
```
then read `window.__cap` after triggering an action. This caught a
"bug" that turned out to be a stale (not-yet-restarted) server process
during one debugging session - **always restart the Python server after
editing any file under `backend/game/` or `backend/*.py`**; there's no
hot reload.

### Match/round scoring
- A round's score for each team is computed independently every round:
  `tricks_won * 1 + tens_captured * 10`, **except** a clean sweep (one
  team wins all 13 tricks) which is a flat 50/0 override. See
  `Round._score()` in `round.py` - this is the single source of truth,
  don't recompute scoring anywhere else.
- Dealer rotates one seat right after every round regardless of who won.
- Match ends the instant a team's cumulative score is `>=` target *and*
  strictly higher than the other team's. If both teams are `>=` target
  and tied (rare, since round scores sum to 53 normally), the match
  keeps playing extra rounds until there's a clear winner - see
  `Match._finish_round()`.

### Frontend rendering/animation orchestration
- `app.js`'s `processStateMessage` is the heart of the client. It's
  intentionally more than a dumb re-render: for `trick_won` /
  `round_complete` events it manually sequences animations (show the
  final trick card via `event.trick_cards` since the state's
  `current_trick` has *already* been cleared server-side by broadcast
  time, play a collect animation, `await sleep(...)`, *then* apply
  `currentState = newState` and do a full re-render). If you add new
  event types that need bespoke animation, follow this pattern rather
  than trying to infer "what just changed" by diffing state.
- Trick-card fly-in direction is derived from seat position
  (`trick-pos-north/south/west/east` CSS animations), not hardcoded -
  see `style.css` `@keyframes play-in-from-*`.
- The scoreboard, trump indicator, and player plaques are all rebuilt
  from scratch (`innerHTML = ...`) on every render - there's no virtual
  DOM or diffing. This is fine at this app's update frequency; don't
  over-engineer it unless a real perf problem shows up.

## Known non-goals / limitations
- No persistence across server restarts (by design - "casual local
  game").
- No spectator mode - exactly 4 players per room, no more no fewer to
  start.
- LAN discovery only surfaces *other* server instances, never rooms
  hosted by the instance you're currently connected to (by design - you
  already know your own room's code).
- No automated end-to-end browser test suite committed to the repo (the
  bot-script + Chrome-automation approach above was used ad hoc during
  development, not saved as a runnable test file). If you want a
  permanent E2E test, that would be a good addition - just be mindful of
  the shared-localStorage caveat above if it uses multiple tabs.

## Testing checklist before calling a change done
1. `cd backend && python -m pytest tests/ -v` - all pass.
2. `node --check` every edited `frontend/js/*.js` file - no syntax errors.
3. Restart the Python server (no hot reload) before any live check.
4. If you touched rendering/animation, do at least one live check in a
   real browser (Chrome automation tools) - engine tests don't catch
   frontend rendering bugs.
