#!/usr/bin/env python3
"""Penalty Shootout - a tiny authoritative game server.

Python 3.8+, standard library only. It serves the game page and a small JSON
API, and it owns the rules: the shot, the gloves and the save decision all
happen on the server, so the two phones can never disagree.

Run:
    python3 server.py
    # open http://localhost:8000 on two devices (or two browser tabs)

Environment:
    HOST   interface to bind   (default 0.0.0.0)
    PORT   TCP port            (default 8000)
"""
from __future__ import annotations

import json
import math
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))
ROOT = os.path.dirname(os.path.abspath(__file__))

ONLINE_WINDOW = 15      # seconds before a player is shown as offline
IDLE_TAKEOVER = 60      # seconds before an idle seat can be replaced
ROOM = "PENALTY"
ROUNDS = 10             # 5 kicks each
ROUNDS_PER_SIDE = ROUNDS // 2

COUNTDOWN_SECS = 3.0    # 3-2-1 before each kick
LIVE_SECS = 5.5         # the shooter may fire at any moment during this window
FLIGHT_SECS = 1.15      # ball travel time - the keeper can still dive during this
REVEAL_SECS = 2.4       # result banner

# Goal + glove geometry in canvas coordinates (canvas is 640 x 420).
GOAL = {"l": 170, "r": 470, "t": 70, "b": 210}
GLOVE_OFFSET = 36       # each glove sits this far from the keeper's centre
GLOVE_RADIUS = 30
SAVE_MARGIN = 4         # tolerance so a fingertip save still counts

ROOMS = {}
LOCK = threading.RLock()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}


def now():
    return time.time()


def cleanup():
    stale = [code for code, room in ROOMS.items() if now() - room["updated"] > 12 * 3600]
    for code in stale:
        ROOMS.pop(code, None)


def clean_name(name, fallback):
    name = " ".join(str(name or "").split())[:20]
    return name or fallback


def seat_of(room, token):
    if not token:
        return -1
    token = str(token)
    for i, player in enumerate(room["players"]):
        if player and secrets.compare_digest(player["token"], token):
            return i
    return -1


def new_room(name, role=None):
    cleanup()
    token = secrets.token_urlsafe(24)
    seat = 1 if role == "keeper" else 0
    players = [None, None]
    players[seat] = {
        "name": clean_name(name, "Player %d" % (seat + 1)),
        "token": token,
        "last_seen": now(),
    }
    room = {
        "code": ROOM,
        "created": now(),
        "updated": now(),
        "version": 1,
        "round": 0,
        "score": [0, 0],
        "log": [[], []],
        "phase": "countdown",
        "glove": [320.0, 170.0],
        "last": None,
        "countdown_until": now() + COUNTDOWN_SECS,
        "live_until": 0,
        "reveal_until": 0,
        "winner": None,
        "messages": ["New shootout. 5 kicks each. Roles swap after every kick."],
        "players": players,
    }
    ROOMS[ROOM] = room
    return room, token, seat


def reset(room, note="New shootout. 5 kicks each. Roles swap after every kick."):
    room.update({
        "round": 0,
        "score": [0, 0],
        "log": [[], []],
        "winner": None,
        "messages": [note],
    })
    start_kick(room)
    room["version"] += 1
    room["updated"] = now()


def start_kick(room):
    """Begin one kick: reset the glove, arm the 3-2-1, clear the last result."""
    room["phase"] = "countdown"
    room["countdown_until"] = now() + COUNTDOWN_SECS
    room["live_until"] = 0
    room["flight_until"] = 0
    room["reveal_until"] = 0
    room["shot"] = None
    room["glove"] = [320.0, 170.0]
    room["last"] = None
    room["version"] += 1
    room["updated"] = now()


def point_span(px, py, ax, ay, bx, by):
    """Distance from a point to the span between the keeper's gloves."""
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    length2 = vx * vx + vy * vy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / length2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def judge(shot, glove):
    """Return 'goal', 'saved' or 'miss' for a shot against a glove centre."""
    if not shot or not glove:
        return "miss"
    x, y = shot
    gx, gy = glove
    inside = (GOAL["l"] + 5 <= x <= GOAL["r"] - 5 and
              GOAL["t"] + 5 <= y <= GOAL["b"] - 5)
    if not inside:
        return "miss"
    near = point_span(x, y, gx - GLOVE_OFFSET, gy, gx + GLOVE_OFFSET, gy)
    return "saved" if near <= GLOVE_RADIUS + SAVE_MARGIN else "goal"


def resolve(room):
    """Settle the kick using the shot and the glove position at this instant."""
    shooter = room["round"] % 2
    keeper = 1 - shooter
    shot = room["shot"]
    glove = [round(room["glove"][0], 1), round(room["glove"][1], 1)]
    result = judge(shot, glove)
    if result == "goal":
        room["score"][shooter] += 1
    room["log"][shooter].append(result == "goal")
    room["last"] = {
        "round": room["round"],
        "shooter": shooter,
        "keeper": keeper,
        "shot": shot,
        "glove": glove,
        "result": result,
    }
    room["phase"] = "reveal"
    room["reveal_until"] = now() + REVEAL_SECS
    room["live_until"] = 0
    room["flight_until"] = 0
    room["version"] += 1
    room["updated"] = now()


def advance(room):
    """Move the kick along: countdown -> live -> flight -> reveal -> next kick."""
    if not all(room["players"]):
        return
    t = now()
    if room["phase"] == "countdown" and t >= room["countdown_until"]:
        room["phase"] = "live"
        room["live_until"] = t + LIVE_SECS
        room["version"] += 1
        room["updated"] = t
    if room["phase"] == "live" and t >= room["live_until"]:
        resolve(room)                      # no shot in time -> miss
    if room["phase"] == "flight" and t >= room["flight_until"]:
        resolve(room)                      # ball arrives -> glove decides
    if room["phase"] == "reveal" and t >= room["reveal_until"]:
        if room["round"] >= ROUNDS - 1:
            a, b = room["score"]
            room["winner"] = 0 if a > b else (1 if b > a else None)
            room["phase"] = "done"
            room["version"] += 1
            room["updated"] = t
        else:
            room["round"] += 1
            start_kick(room)


def public(room, token=None):
    me = seat_of(room, token)
    if me >= 0:
        room["players"][me]["last_seen"] = now()

    advance(room)

    players = []
    for player in room["players"]:
        if not player:
            players.append(None)
        else:
            players.append({
                "name": player["name"],
                "connected": now() - player["last_seen"] < ONLINE_WINDOW,
            })

    shooter = room["round"] % 2
    countdown_ms = 0
    if room["phase"] == "countdown":
        countdown_ms = max(0, int((room["countdown_until"] - now()) * 1000))
    live_ms = 0
    if room["phase"] == "live":
        live_ms = max(0, int((room["live_until"] - now()) * 1000))
    flight_ms = 0
    if room["phase"] == "flight":
        flight_ms = max(0, int((room["flight_until"] - now()) * 1000))
    reveal_ms = 0
    if room["phase"] == "reveal":
        reveal_ms = max(0, int((room["reveal_until"] - now()) * 1000))

    return {
        "game": "penalty",
        "room": room["code"],
        "players": players,
        "both": all(p is not None for p in room["players"]),
        "you": me,
        "round": room["round"],
        "total": ROUNDS,
        "kicks_each": ROUNDS_PER_SIDE,
        "score": list(room["score"]),
        "log": [list(x) for x in room["log"]],
        "phase": room["phase"],
        # The keeper's gloves are public: that is the real-time part.
        "glove": [round(room["glove"][0], 1), round(room["glove"][1], 1)],
        # The shot is public from the moment it leaves the boot: the keeper
        # needs to see the ball to dive at it.
        "shot": room["shot"] if room["phase"] in ("flight", "reveal", "done") else None,
        "last": room["last"] if room["phase"] in ("reveal", "done") else None,
        "winner": room["winner"],
        "shooter": shooter,
        "keeper": 1 - shooter,
        "countdown_ms": countdown_ms,
        "live_ms": live_ms,
        "flight_ms": flight_ms,
        "reveal_ms": reveal_ms,
        "messages": room["messages"][-6:],
        "version": room["version"],
        "server_time": int(now()),
    }


def move_glove(room, me, x, y):
    """Live glove update from the keeper, a dozen times a second."""
    if not all(room["players"]):
        return "Waiting for the second player."
    if room["phase"] not in ("countdown", "live", "flight"):
        return "Wait for the next kick."
    if me != 1 - (room["round"] % 2):
        return "You are the shooter."
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return "Invalid position."
    x = min(max(x, GOAL["l"] + GLOVE_OFFSET), GOAL["r"] - GLOVE_OFFSET)
    y = min(max(y, GOAL["t"] + 10), GOAL["b"] - 14)
    room["glove"] = [round(x, 1), round(y, 1)]
    room["updated"] = now()
    return None


def shoot(room, me, x, y):
    """Fire the kick. The ball flies for FLIGHT_SECS; the keeper can still dive."""
    if not all(room["players"]):
        return "Waiting for the second player."
    if room["phase"] != "live":
        return "Wait for the whistle."
    if me != room["round"] % 2:
        return "You are the keeper."
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return "Invalid position."
    if not (GOAL["l"] + 5 <= x <= GOAL["r"] - 5 and
            GOAL["t"] + 5 <= y <= GOAL["b"] - 5):
        return "Aim inside the goal."
    room["shot"] = [round(x, 1), round(y, 1)]
    room["phase"] = "flight"
    room["flight_until"] = now() + FLIGHT_SECS
    room["live_until"] = 0
    room["version"] += 1
    room["updated"] = now()
    return None


def join(token, name, role=None):
    cleanup()
    room = ROOMS.get(ROOM)
    if not room:
        return new_room(name, role) + (None,)

    me = seat_of(room, token)
    if me >= 0:
        if name:
            room["players"][me]["name"] = clean_name(name, room["players"][me]["name"])
        room["players"][me]["last_seen"] = now()
        room["updated"] = now()
        room["version"] += 1
        room["messages"].append(f"{room['players'][me]['name']} reconnected.")
        return room, room["players"][me]["token"], me, None

    # Free any seat that has been idle long enough.
    for i, player in enumerate(room["players"]):
        if player and now() - player["last_seen"] > IDLE_TAKEOVER:
            room["players"][i] = None

    taken = ("Both seats are taken. If the other device is closed, "
             "wait a minute and try again.")

    if role in ("shooter", "keeper"):
        seat = 1 if role == "keeper" else 0
        other = 1 - seat
        other_role = "keeper" if other == 1 else "shooter"
        if room["players"][seat] is not None:
            if room["players"][other] is None:
                return None, None, None, (f"The {role} seat is taken. Join as {other_role}.")
            return None, None, None, taken
    else:
        seat = 0 if room["players"][0] is None else 1
        if room["players"][seat] is not None:
            return None, None, None, taken

    tok = secrets.token_urlsafe(24)
    room["players"][seat] = {
        "name": clean_name(name, f"Player {seat + 1}"),
        "token": tok,
        "last_seen": now(),
    }
    reset(room)
    room["messages"].append(f"Player {seat + 1} joined.")
    room["version"] += 1
    room["updated"] = now()
    return room, tok, seat, None


def leave(room, me):
    name = room["players"][me]["name"]
    room["players"][me] = None
    room["version"] += 1
    room["updated"] = now()
    room["messages"].append(f"{name} left. Waiting for a player.")
    if all(player is None for player in room["players"]):
        ROOMS.pop(room["code"], None)


class Handler(BaseHTTPRequestHandler):
    server_version = "PenaltyShootout/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers ----------
    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 10000:
            return {}
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8", "ignore"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _static(self, path):
        path = unquote(path)
        if path in ("", "/"):
            path = "/index.html"
        target = os.path.realpath(os.path.join(ROOT, path.lstrip("/")))
        if not (target == ROOT or target.startswith(ROOT + os.sep)):
            return self._json(404, {"error": "Not found."})
        if not os.path.isfile(target):
            # Single-page app fallback.
            target = os.path.join(ROOT, "index.html")
            if not os.path.isfile(target):
                return self._json(404, {"error": "Not found."})
        ext = os.path.splitext(target)[1].lower()
        try:
            with open(target, "rb") as fh:
                body = fh.read()
        except OSError:
            return self._json(404, {"error": "Not found."})
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    # ---------- routes ----------
    def do_GET(self):
        u = urlparse(self.path)
        if not u.path.startswith("/game-api"):
            return self._static(u.path)

        q = parse_qs(u.query)
        rest = u.path[len("/game-api"):]
        if rest == "/health":
            return self._json(200, {"ok": True, "rooms": len(ROOMS), "time": int(now())})
        if rest == "/penalty/state":
            token = (q.get("token") or [""])[0]
            with LOCK:
                room = ROOMS.get(ROOM)
                if not room:
                    return self._json(404, {"error": "Room not found."})
                return self._json(200, {"state": public(room, token)})
        return self._json(404, {"error": "Not found."})

    def do_POST(self):
        u = urlparse(self.path)
        if not u.path.startswith("/game-api"):
            return self._json(404, {"error": "Not found."})
        rest = u.path[len("/game-api"):]
        data = self._body()

        with LOCK:
            if rest == "/penalty/join":
                room, token, me, err = join(data.get("token"), data.get("name"), data.get("role"))
                if err:
                    status = 409 if ("full" in err.lower() or "taken" in err.lower()) else 404
                    return self._json(status, {"error": err})
                return self._json(200, {
                    "room": room["code"], "token": token, "player": me,
                    "state": public(room, token),
                })
            if rest == "/penalty/glove":
                room = ROOMS.get(ROOM)
                if not room:
                    return self._json(404, {"error": "Room not found."})
                me = seat_of(room, data.get("token"))
                if me < 0:
                    return self._json(403, {"error": "You are not in this room."})
                err = move_glove(room, me, data.get("x"), data.get("y"))
                if err:
                    return self._json(409, {"error": err})
                return self._json(200, {"ok": True})
            if rest == "/penalty/shoot":
                room = ROOMS.get(ROOM)
                if not room:
                    return self._json(404, {"error": "Room not found."})
                me = seat_of(room, data.get("token"))
                if me < 0:
                    return self._json(403, {"error": "You are not in this room."})
                err = shoot(room, me, data.get("x"), data.get("y"))
                if err:
                    return self._json(409, {"error": err})
                return self._json(200, {"state": public(room, data.get("token"))})
            if rest == "/penalty/reset":
                room = ROOMS.get(ROOM)
                if not room:
                    return self._json(404, {"error": "Room not found."})
                me = seat_of(room, data.get("token"))
                if me < 0:
                    return self._json(403, {"error": "You are not in this room."})
                reset(room)
                room["version"] += 1
                return self._json(200, {"state": public(room, data.get("token"))})
            if rest == "/penalty/leave":
                room = ROOMS.get(ROOM)
                if not room:
                    return self._json(404, {"error": "Room not found."})
                me = seat_of(room, data.get("token"))
                if me < 0:
                    return self._json(403, {"error": "You are not in this room."})
                leave(room, me)
                return self._json(200, {"ok": True})
        return self._json(404, {"error": "Not found."})


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    shown = "localhost" if HOST in ("0.0.0.0", "127.0.0.1") else HOST
    print(f"Penalty Shootout listening on http://{shown}:{PORT}", flush=True)
    print("Open that URL on two devices, or in two browser tabs.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
