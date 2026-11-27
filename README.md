# ⚽ Penalty Shootout

A free **two-player real-time penalty shootout** for phones and desktops.
The keeper slides the gloves around the goal while the shooter watches and fires
into a gap — no waiting, no locking in. No accounts, no lobby codes: both players
just open the same link.

<p align="center">
  <img src="docs/shooter.png" width="46%" alt="Shooter view: the keeper's gloves move live, tap a gap">
  <img src="docs/keeper.png" width="46%" alt="Keeper view from inside the goal: drag the gloves across the line">
</p>

<p align="center">
  <img src="docs/reveal.png" width="46%" alt="Goal reveal after the countdown">
  <img src="docs/entry.png" width="46%" alt="Entry screen: join as shooter or join as keeper">
</p>

<p align="center">
  <a href="https://raisa.usayeed.com/games/penalty/"><b>▶ Live demo</b></a>
</p>

---

## What it is

- **5 kicks each**, roles swap after every kick, most goals wins (a draw is possible).
- **Real time** — there is no "lock in" step. The keeper slides the gloves around
  while the shooter watches and fires the moment a gap opens — and can still dive
  while the ball is in the air.
- **Role-based views** — the shooter sees a behind-the-ball view and the keeper's
  gloves moving live; the keeper sees a behind-the-goal view and drags both gloves.
- **Server-authoritative** — the shot is settled on the server against the glove
  position at that instant, so the two devices can never disagree.
- **Zero dependencies** — one HTML file and one Python file. Python 3.8+, standard library only.
- **Phone-first** — built for two phones on the couch, but works in any browser.

---

## How to play

### 1. Pick a side
Open the same URL on two devices. On the first screen tap **Join as shooter** or
**Join as keeper** — those are the only two options. You go straight into the
pitch and wait there; the match starts the moment the other player joins.

If somebody already took that side, you'll be told which one is free.

> No code and no sign-up. There is one shared room per server, so anyone who opens
> the page joins the same match. Run one match at a time per server.

### 2. Each kick: 3 · 2 · 1, then it's live
A **3 · 2 · 1** countdown and a whistle open every kick. Then a **5.5 second live
window** starts — the thin bar under the pitch shows how long is left.

### 3. The shooter
Watch the keeper's gloves move across the goal and **tap a gap**. The ball leaves
immediately and the server settles it against wherever the gloves are at that
exact moment. If you don't shoot before the bar empties, the kick is a miss.

### 4. The keeper
You see the pitch from inside the goal, looking at the shooter. **Drag the
gloves** anywhere across the goal — they follow your finger — and keep moving.
You never see where the shot is going, so it's a bluff: cover the side you think
is coming and hope the shooter picks elsewhere.

Sound cues: countdown ticks, whistle, the kick, the save and the goal.

### 5. The reveal
The ball takes about **1.15 seconds** to arrive — and the keeper can keep moving
the gloves the whole way. The result is judged against the glove position at the
moment the ball gets there:

| Result | How it's judged |
| --- | --- |
| **GOAL** ⚽ | Ball is inside the goal and not touching the keeper's gloves |
| **SAVED** 🧤 | Ball is within a glove's reach when it arrives |
| **MISSED** ✗ | Ball lands outside the goal frame, or the clock ran out |

### 6. Repeat
Roles swap every kick. After **10 kicks** (5 each) the player with more goals wins.

**Testing alone?** Open the game in a normal window and in a private/incognito
window — you play both roles.

---

## Run it locally

```bash
python3 server.py
```

Then open <http://localhost:8000>. To play across devices, open
`http://<your-computer-ip>:8000` on both phones (same Wi-Fi).

Change the port with an environment variable:

```bash
PORT=8080 python3 server.py
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | Interface to bind |
| `PORT` | `8000` | TCP port |

> On Windows use `set PORT=8080` (cmd) or `$env:PORT=8080` (PowerShell).

---

## Host it on a VPS

The simplest setup is the bundled systemd unit behind nginx.

```bash
sudo mkdir -p /opt/penalty-shootout
sudo cp -r ./* /opt/penalty-shootout/
sudo cp deploy/penalty-shootout.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now penalty-shootout
```

The unit listens on `127.0.0.1:5003`. Put this in an nginx `server` block:

```nginx
location / {
    proxy_pass http://127.0.0.1:5003;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

Then reload nginx: `sudo nginx -t && sudo systemctl reload nginx`.

No TLS certificate? Use [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
or Caddy in front of nginx. Any reverse proxy works — the game only needs
ordinary HTTP and `fetch()`.

### Docker

```bash
docker build -t penalty-shootout .
docker run -d -p 8000:8000 --name penalty-shootout penalty-shootout
```

---

## How it works

```
Browser (shooter) ─┐
                   ├─ poll state 4×/s (2×/s when idle)
Browser (keeper) ──┘   + glove updates ~14×/s   ─►  server.py  ─►  one in-memory room
                                                        │
                                                        ├─ countdown → live → reveal
                                                        ├─ keeps the live glove position
                                                        └─ judges the shot on arrival
```

- Both clients poll `GET /game-api/penalty/state`; every 250 ms during the
  countdown and the live window, every 600 ms otherwise.
- The keeper's client `POST`s its glove position about 14 times a second while
  dragging, and the shooter's client interpolates those updates so the gloves
  glide rather than jump.
- A kick runs `countdown` (3 s) → `live` (5.5 s) → `flight` (1.15 s) → `reveal`
  (2.4 s) → next kick.
- `POST /penalty/shoot` starts the flight; the result is settled when the ball
  **arrives**, against the glove position at that instant, so a late dive counts.
- Glove saves use the distance to the span between the two gloves, so a shot
  through the keeper's body is covered too.
- Results are stored as a per-player list of `true/false` so the scorecard dots
  (⚽ / ✗) stay in sync.
- The canvas is `640 × 420`. The goal mouth is the rectangle
  `x: 170–470, y: 70–210`; glove saves use a circle test around each glove.

---

## Project structure

```
.
├── index.html                    # the whole client: pitch, gloves, countdown, sounds
├── server.py                     # stdlib HTTP server + authoritative game rules
├── Dockerfile
├── deploy/
│   ├── penalty-shootout.service  # systemd unit for a VPS
│   └── nginx.conf                # reverse-proxy snippet
└── docs/                         # screenshots used by this README
```

### API

| Method | Path | Body / query | Purpose |
| --- | --- | --- | --- |
| `GET` | `/game-api/health` | — | health check |
| `GET` | `/game-api/penalty/state` | `?token=` | full match state for that player |
| `POST` | `/game-api/penalty/join` | `{token?, name?, role?}` | join / reconnect; `role` is `shooter` or `keeper` |
| `POST` | `/game-api/penalty/glove` | `{token, x, y}` | keeper moves the gloves (live) |
| `POST` | `/game-api/penalty/shoot` | `{token, x, y}` | shooter fires; settles the kick at once |
| `POST` | `/game-api/penalty/reset` | `{room, token}` | start a new shootout |
| `POST` | `/game-api/penalty/leave` | `{room, token}` | free your seat |

The client always talks to `/game-api` on the same origin, so nothing needs
configuring.

---

## Customising

Most of the feel lives in a few constants:

| Where | Constant | Default |
| --- | --- | --- |
| `server.py` | `ROUNDS` | `10` (5 kicks each) |
| `server.py` | `COUNTDOWN_SECS`, `LIVE_SECS`, `FLIGHT_SECS`, `REVEAL_SECS` | `3.0`, `5.5`, `1.15`, `2.4` |
| `server.py` | `GLOVE_RADIUS`, `SAVE_MARGIN` | `30`, `4` |
| `server.py` | `GLOVE_OFFSET` | `36` |
| `index.html` | `G` (goal rectangle) | `{l:170,r:470,t:70,b:210}` |
| `index.html` | `LIVE_SECS` | `5.5` (must match the server) |

Give the shooter more time by raising `LIVE_SECS` in **both** files. Give the
keeper more reaction time by raising `FLIGHT_SECS` in **both** files.

Colours and fonts are CSS variables at the top of `index.html` — change the
`--pink` / `--bg` values for a different look.

---

## Limits (by design)

- One shared match per server.
- Rooms are in memory: restarting the service ends the current match.
- No chat, spectators, or persistent score history.
- If a player closes the tab, their seat is freed after a minute of inactivity.

---

## License

MIT — see [LICENSE](LICENSE).
