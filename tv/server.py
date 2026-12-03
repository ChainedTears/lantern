#!/usr/bin/env python3
"""tv/server.py — the TV side of the wall panel.

Serves the TV pages. Which view is up, and when the TV next turns off or on, is decided
by tv/director.py (week, Hermes, panel) and read from state/view.json; POST /api/view
with a hold still overrides the view briefly. Pages pick changes up over SSE (/events).

Weather and Spotify "now playing" come from tv/extras.py and ride along in every snapshot.
The keyboard station's conversation comes from tv/chat.py; its changes are pushed at once.

Board data is data/board.json, pushed by Hermes (see data/CONTRACT.md). It is re-read
whenever its mtime changes; a malformed push keeps the last good copy.
"""
import json, os, subprocess, threading, time, datetime, http.server, socketserver
import extras, chat, agentstate

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "board.json")
PORT = int(os.environ.get("WALL_PORT", 8100))
LOCK = threading.Lock()
STATE = {"view": "board", "manual_until": 0}

VIEW_JSON = os.path.join(os.path.dirname(ROOT), "state", "view.json")
PRESENCE_JSON = os.path.join(os.path.dirname(ROOT), "state", "presence.json")

def home():
    """True/False once the director has seen the phone; None when presence isn't set up."""
    try:
        p = json.load(open(PRESENCE_JSON))
        return p.get("home") if p.get("last_seen") else None
    except Exception:
        return None
SNAP_LOCK = threading.Lock()

def director():
    """The director's last decision (view, power, next power change); {} before it runs."""
    try:
        return json.load(open(VIEW_JSON))
    except Exception:
        return {}

def scheduled_view():
    return director().get("view") or "board"

def current_view():
    with LOCK:
        if time.time() < STATE["manual_until"]:
            return STATE["view"]
    return scheduled_view()

_board = {"mtime": None, "data": {}}

def board():
    """Last good copy of data/board.json, reloaded when the file changes."""
    try:
        m = os.stat(DATA).st_mtime
    except OSError:
        return _board["data"], _board["mtime"]
    if m != _board["mtime"]:
        try:
            _board["data"] = json.load(open(DATA))
        except Exception as e:
            print("bad board.json, keeping last good copy:", e, flush=True)
        _board["mtime"] = m
    return _board["data"], _board["mtime"]

def snapshot():
    """Everything a page or the panel needs to know, in one object."""
    _, mtime = board()
    x = extras.get()
    try:                    # pages reload themselves when this changes, so updates reach the TV
        page = int(max(os.stat(os.path.join(ROOT, f)).st_mtime for f in ("board.html", "shell.html")))
    except OSError:
        page = 0
    return {"view": current_view(), "board_mtime": mtime, "page": page, "power": director().get("power", "on"),
            "power_next": director().get("power_next"), "weather": x["weather"], "music": x["music"], "lyrics": x["lyrics"], "home": home(),
            "health": x["health"], "market": x["market"], "blink": x["blink"],
            "chat": chat.view(), "agent": agentstate.view()}

PAGES = {"brief": "brief.html", "board": "board.html", "off": "off.html"}
ARTIFACT_URL = "https://claude.ai/artifact/1xo5vxQj9xBxhDJYR2xKwk"

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj), "application/json")

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            self._send(200, open(os.path.join(ROOT, "shell.html"), "rb").read())
        elif path == "/view":
            v = current_view()
            if v == "artifact":
                url = ARTIFACT_URL
                self._send(200, f"<!doctype html><script>location.replace({url!r})</script>")
                return
            name = PAGES.get(v, "board.html")
            fp = os.path.join(ROOT, name)
            body = open(fp, "rb").read() if os.path.exists(fp) else b"<h1>missing " + name.encode() + b"</h1>"
            self._send(200, body)
        elif path == "/api/view":
            self._json({"view": current_view()})
        elif path == "/api/state":
            self._json(snapshot())
        elif path == "/api/snapshot.png":       # small capture of the TV, blurred by the page once
            with SNAP_LOCK:
                r = subprocess.run(["grim", "-s", "0.25", "-l", "1", "-"], capture_output=True, timeout=10,
                                   env=dict(os.environ, XDG_RUNTIME_DIR="/run/wallpanel-tv", WAYLAND_DISPLAY="wayland-0"))
            if r.returncode == 0:
                self._send(200, r.stdout, "image/png")
            else:
                self._send(503, r.stderr[-200:])
        elif path == "/agent_shot.png":
            try:
                self._send(200, open(agentstate.SHOT, "rb").read(), "image/png")
            except OSError:
                self._send(404, "no shot")
        elif path == "/api/chat/next":          # the Hermes bridge, long poll
            q = chat.next_question(wait=float((self.path.split("wait=")[1:] or ["25"])[0]))
            self._json(q or {}, 200 if q else 204)
        elif path == "/api/board":
            data, mtime = board()
            self._json(dict(data, _mtime=mtime))
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            last = None
            try:
                while True:
                    s = json.dumps(snapshot())
                    if s != last:
                        self.wfile.write(f"data: {s}\n\n".encode())
                        self.wfile.flush()
                        last = s
                    with chat.CHANGED:          # wakes at once on a keystroke, else every 0.25 s
                        chat.CHANGED.wait(0.25)
            except (BrokenPipeError, ConnectionResetError):
                return
        else:
            fp = os.path.join(ROOT, path.lstrip("/"))
            if os.path.isfile(fp):
                ctype = "text/html; charset=utf-8"
                if fp.endswith(".css"):
                    ctype = "text/css"
                elif fp.endswith(".js"):
                    ctype = "application/javascript"
                elif fp.endswith(".png"):
                    ctype = "image/png"
                elif fp.endswith(".json"):
                    ctype = "application/json"
                elif fp.endswith(".woff2"):              # fonts need their real type or the kiosk drops them
                    ctype = "font/woff2"
                elif fp.endswith(".ttf"):
                    ctype = "font/ttf"
                elif fp.endswith(".svg"):
                    ctype = "image/svg+xml"
                self._send(200, open(fp, "rb").read(), ctype)
            else:
                self._send(404, "not found")

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/view":
            body = self._body()
            view = body.get("view", "board")
            hold = float(body.get("hold", 0))
            with LOCK:
                STATE["view"] = view
                STATE["manual_until"] = time.time() + hold
            self._json({"ok": True, "view": view})
        elif path == "/api/agent/event":        # the tv-status plugin on the Pi 5
            try:
                agentstate.event(self._body())
            except Exception as e:
                print("agent event:", e, flush=True)
            self._json({"ok": True})
        elif path == "/api/agent/shot":
            n = int(self.headers.get("Content-Length") or 0)
            if 0 < n < 4_000_000:
                agentstate.set_shot(self.path.split("id=")[-1][:40], self.rfile.read(n))
            self._json({"ok": True})
        elif path == "/api/chat":               # tv/keyboard.py
            v = chat.event(self._body())
            self._json(v or {"error": "unknown event"}, 200 if v else 400)
        elif path == "/api/chat/reply":         # the Hermes bridge
            b = self._body()
            ok = chat.reply(b.get("for"), b.get("reply") or {})
            self._json({"ok": ok}, 200 if ok else 404)
        else:
            self._send(404, "not found")

class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

if __name__ == "__main__":
    print(f"tv server on :{PORT}, view={current_view()}", flush=True)
    extras.start()
    Server(("127.0.0.1", PORT), Handler).serve_forever()
