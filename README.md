# ⚽ Penalty Shootout

A free **two-player online penalty shootout** for phones and desktops.
The shooter secretly picks a corner, the keeper secretly positions the gloves,
and a synced **3 · 2 · 1** countdown reveals the kick. No accounts, no lobby
codes — both players just open the same link.

<p align="center">
  <img src="docs/shooter.png" width="46%" alt="Shooter view: tap a target inside the goal">
  <img src="docs/keeper.png" width="46%" alt="Keeper view: drag the gloves, then lock">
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
- **Hidden choices** — neither player can see the other's pick before the reveal.
- **Role-based views** — the shooter sees a behind-the-ball view and aims at the goal;
  the keeper sees a behind-the-goal view and moves both gloves.
- **Server-authoritative** — the server stores the shot and glove positions and
  decides goal / save / miss, so the two devices can never disagree.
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

### 2. Kick 1 — the shooter
Tap anywhere inside the goal. Your target locks instantly and stays hidden from
the keeper. You'll see **“Locked in. Waiting for the other player…”**.

### 3. Kick 1 — the keeper
You see the pitch from inside the goal, looking at the shooter. **Drag the
gloves** anywhere across the goal — they follow your finger — then tap
**Lock gloves**. Your position stays hidden from the shooter.

Every kick opens with a **3 · 2 · 1** countdown and a whistle, with sound cues
for the kick, the save and the goal.

### 4. The reveal
When **both** players have locked, the ball flies and the server reveals the
result it already decided:

| Result | How it's judged |
| --- | --- |
| **GOAL** ⚽ | Ball is inside the goal and not touching a glove |
| **SAVED** 🧤 | Ball is within a glove's reach |
| **MISSED** ✗ | Ball lands outside the goal frame |

### 5. Repeat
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
                   ├─ HTTP polling every 500 ms ─►  server.py  ─►  one in-memory room
Browser (keeper) ──┘                                   │
                                                       ├─ owns shot + glove positions
                                                       ├─ judges goal / save / miss
                                                       └─ runs the round clock
```

- Both clients poll `GET /game-api/penalty/state` twice a second.
- A choice is echoed back **only to the player who made it**, after they lock.
- When both are locked the room enters `countdown` for 3 seconds, then `reveal`
  for 2.8 seconds, then the next kick (or `done`).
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
| `POST` | `/game-api/penalty/lock` | `{room, token, x, y}` | lock a shot or glove position |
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
| `server.py` | `GLOVE_RADIUS`, `SAVE_MARGIN` | `30`, `4` |
| `server.py` | `GLOVE_OFFSET` | `36` |
| `index.html` | `G` (goal rectangle) | `{l:170,r:470,t:70,b:210}` |
| `index.html` | `COL` (player colours) | red / blue |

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
