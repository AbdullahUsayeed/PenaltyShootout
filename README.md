# ⚽ Penalty Shootout

A free **two-player real-time penalty shootout** for phones and desktops.
One player creates a room and shares the 4-letter code; the other joins it.
Then the keeper slides the gloves around the goal while the shooter watches and
fires into a gap — and the keeper can still dive while the ball is in the air.

No accounts, no installs, no app store.

<p align="center">
  <img src="docs/entry.png" width="46%" alt="Entry screen: create a room or join with a code">
  <img src="docs/room.png" width="46%" alt="Waiting in a room with the invite code">
</p>

<p align="center">
  <img src="docs/shooter.png" width="46%" alt="Shooter view: the keeper's gloves move live, tap a gap">
  <img src="docs/keeper.png" width="46%" alt="Keeper view from inside the goal: drag the gloves across the line">
</p>

<p align="center">
  <img src="docs/reveal.png" width="64%" alt="Goal reveal with the ball in the corner">
</p>

---

## What it is

- **Private rooms.** Tap **Create a room**, send the code (or the invite link)
  to your opponent, and the match starts when they join.
- **Real time.** There is no "lock in" step. The keeper drags the gloves while
  the shooter watches and fires whenever a gap opens.
- **Late dives count.** The ball takes ~1.15 s to arrive and the keeper can keep
  moving the gloves the whole way; the save is judged on arrival.
- **Role-based views.** The shooter sees the goal from behind the ball and the
  keeper's gloves moving live. The keeper sees the pitch from inside the goal.
- **Server-authoritative.** The shot, the gloves and the save decision all happen
  on the server, so the two phones can never disagree.
- **Stadium presentation.** A floodlit night stadium on the joining screen with
  the tournament anthem, then real crowd noise for the match.
- **Zero dependencies.** One HTML file and one Python file. Python 3.8+,
  standard library only.
- **Phone-first.** Built for two phones on the couch, but works in any browser.

---

## How to play

### 1. Create or join a room
Open the site on both phones.

- **Phone A:** tap **Create a room**. You get a 4-letter code, e.g. `KLR6`.
- **Phone B:** type that code and tap **Join** — or open the invite link
  (the **Copy invite link** button builds `...?room=KLR6`, which joins directly).

A room holds exactly two players. A third person gets *"This room is full."*

### 2. Each kick: 3 · 2 · 1, then it's live
A **3 · 2 · 1** countdown and a whistle open every kick, then a **5.5 second
live window** starts. The thin bar under the pitch shows how long is left.

### 3. The shooter
Watch the keeper's gloves move across the goal and **tap a gap**. The ball
leaves immediately. If the bar empties without a shot, the kick is a miss.

### 4. The keeper
You see the pitch from inside the goal, looking at the shooter. **Drag the
gloves** anywhere across the goal — they follow your finger — and keep moving.
You never see where the shot is going before it is struck, so it's a bluff:
cover the side you think is coming.

When the ball is struck you *can* see it travelling, so a late dive is allowed.

### 5. The result
The ball takes about **1.15 seconds** to arrive. The result is judged against
the glove position at the moment it gets there:

| Result | How it's judged |
| --- | --- |
| **GOAL** ⚽ | Ball is inside the goal and not touching the keeper's gloves |
| **SAVED** 🧤 | Ball is within a glove's reach when it arrives |
| **MISSED** ✗ | Ball lands outside the goal frame, or the clock ran out |

Saves use the span **between** the two gloves, so the keeper's body is covered
too — no free goals through the middle.

### 6. Repeat
Roles swap every kick. After **10 kicks** (5 each) the player with more goals
wins. **Play again** resets the same room.

**Testing alone?** Open the site in a normal window and in a private/incognito
window, create a room in one and join it in the other.

---

## Run it locally

```bash
python3 server.py
```

Then open <http://localhost:8000>. To play across devices, open
`http://<your-computer-ip>:8000` on both phones (same Wi-Fi).

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | Interface to bind |
| `PORT` | `8000` | TCP port |

```bash
PORT=8080 python3 server.py
```

> On Windows use `set PORT=8080` (cmd) or `$env:PORT=8080` (PowerShell).

---

## Put it on the internet

### 1. The game on the VPS

```bash
git clone https://github.com/AbdullahUsayeed/PenaltyShootout.git /opt/penalty-shootout
sudo cp /opt/penalty-shootout/deploy/penalty-shootout.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now penalty-shootout
```

The unit runs `server.py` on `127.0.0.1:5101` (edit `Environment=PORT=` if you
want another port). Then a minimal nginx vhost:

```nginx
server {
    listen 127.0.0.1:8092;
    server_name penalty.example.com;

    location / {
        proxy_pass http://127.0.0.1:5101;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

`sudo nginx -t && sudo systemctl reload nginx`.

### 2. Cloudflare — the minimum you need

If the box already runs a **Cloudflare Tunnel** (the `cloudflared` systemd
service), you do **not** need to open ports, touch the firewall, or install a
certificate. Everything happens in the dashboard:

1. **Zero Trust → Networks → Tunnels** → pick the tunnel that is *Healthy*.
2. Open **Public Hostname** → **Add a public hostname**:
   - **Subdomain:** `penalty`
   - **Domain:** `usayeed.com`
   - **Path:** *(leave empty)*
   - **Service type:** `HTTP`
   - **URL:** `127.0.0.1:8092`
3. **Save**.

That is the whole configuration. Cloudflare will:

- create the proxied DNS record for `penalty.usayeed.com` automatically,
- terminate TLS at the edge (no certificate on the server),
- reach your machine through the outbound tunnel.

Keep the zone's **SSL/TLS mode** on *Full* (or *Full (strict)*). No cache rules
are needed: the page is served with `Cache-Control: no-cache` and every API
response with `no-store`, so Cloudflare leaves them alone.

> The tunnel is token-managed, so there is no local `config.yml` to edit. If you
> ever see a `cloudflared` config on disk, it is not being used by the service.

### Docker alternative

```bash
docker build -t penalty-shootout .
docker run -d -p 8000:8000 --name penalty-shootout penalty-shootout
```

---

## How it works

```
Browser A (host) ─┐
                  ├─ poll state ~4×/s (while playing)
Browser B (guest)─┘   + glove updates ~14×/s   ─►  server.py  ─►  one room per code
                                                       │
                                                       ├─ countdown → live → flight → reveal
                                                       ├─ keeps the live glove position
                                                       └─ judges the shot on arrival
```

- Every match is a room in memory, keyed by a 4-letter code
  (`ABCDEFGHJKLMNPQRSTUVWXYZ23456789` — no `I`, `O`, `0`, `1`).
- The creator takes seat 0 and shoots the first kick; the guest takes seat 1.
- Both clients poll `GET /penalty/state?room=CODE`; every 250 ms during the
  countdown, live window and flight, every 600 ms otherwise.
- The keeper's client `POST`s its glove position ~14 times a second while
  dragging; the shooter's client interpolates those updates so the gloves glide.
- A kick runs `countdown` (3 s) → `live` (5.5 s) → `flight` (1.15 s) →
  `reveal` (2.4 s) → next kick.
- `POST /penalty/shoot` starts the flight; the result is settled when the ball
  **arrives**, against the glove position at that instant.
- Rooms are forgotten after 6 hours of inactivity, and the server keeps at most
  500 of them.
- The canvas is `640 × 420`. The goal mouth is `x: 170–470, y: 70–210`.

---

## Project structure

```
.
├── index.html                    # the whole client: stadium, pitch, gloves, rooms
├── server.py                     # stdlib HTTP server + rooms + game rules
├── assets/
│   ├── waka.mp3                  # joining-screen theme
│   └── crowd.mp3                 # match ambience
├── Dockerfile
├── deploy/
│   ├── penalty-shootout.service  # systemd unit for a VPS
│   └── nginx.conf                # reverse-proxy snippet
└── docs/                         # screenshots used by this README
```

### Sound

Nothing plays until the first tap — that is the browser's autoplay rule, not a
bug. After that:

- the **joining screen** loops the theme track,
- the **match** switches to a crowd bed (the synth falls back automatically if
  the MP3 is missing),
- the speaker button (top-right) mutes everything and remembers the choice.

Replace the two files in `assets/` to change the music; no code changes needed.

### API

| Method | Path | Body / query | Purpose |
| --- | --- | --- | --- |
| `GET` | `/game-api/health` | — | health check |
| `GET` | `/game-api/penalty/state` | `?room=CODE&token=` | full match state |
| `POST` | `/game-api/penalty/create` | `{name?}` | create a room, returns its code |
| `POST` | `/game-api/penalty/join` | `{room, token?, name?}` | join / reconnect |
| `POST` | `/game-api/penalty/glove` | `{room, token, x, y}` | keeper moves the gloves |
| `POST` | `/game-api/penalty/shoot` | `{room, token, x, y}` | shooter fires |
| `POST` | `/game-api/penalty/reset` | `{room, token}` | start a new shootout |
| `POST` | `/game-api/penalty/leave` | `{room, token}` | free your seat |

The client always talks to `/game-api` on the same origin, so nothing needs
configuring.

---

## Customising

| Where | Constant | Default |
| --- | --- | --- |
| `server.py` | `ROUNDS` | `10` (5 kicks each) |
| `server.py` | `COUNTDOWN_SECS`, `LIVE_SECS`, `FLIGHT_SECS`, `REVEAL_SECS` | `3.0`, `5.5`, `1.15`, `2.4` |
| `server.py` | `GLOVE_RADIUS`, `SAVE_MARGIN` | `30`, `4` |
| `server.py` | `GLOVE_OFFSET` | `36` |
| `server.py` | `ROOM_TTL`, `MAX_ROOMS` | `6h`, `500` |
| `index.html` | `G` (goal rectangle) | `{l:170,r:470,t:70,b:210}` |
| `index.html` | `LIVE_SECS`, `FLIGHT_SECS`, `REVEAL_SECS` | must match the server |

Colours and fonts are CSS variables at the top of `index.html` — change the
`--pink` / `--bg` values for a different look.

---

## Limits (by design)

- Two players per room; no spectators.
- Rooms live in memory: restarting the service ends every match.
- No chat, no persistent scores, no accounts.
- If a player closes the tab, their seat frees up after a minute.

---

## License

MIT — see [LICENSE](LICENSE).
