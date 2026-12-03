#!/usr/bin/env python3
"""notifications.py — receive Android notifications from Arthur's phone.

POST /hook    X-Board-Token: <secret>, JSON {app, package, title, text, posted_at}
GET  /recent  local only: ?hours=12&limit=50
GET  /health  no auth, returns counts only

Design rules:
  - Only apps on the allowlist are stored; everything else is acknowledged and dropped.
  - Verification codes are redacted before they touch disk.
  - Seven-day retention, deduped on (package, title, text, minute).
  - Binds to localhost (or the tailnet address); never to a public interface.
"""
import hashlib, json, os, re, sqlite3, sys, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
DB = os.path.join(HOME, "wallpanel-push", "notifications.db")
ENV = os.path.join(HOME, ".hermes", "notify.env")

def _env():
    vals = {}
    try:
        for line in open(ENV):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return vals

_E = _env()
PORT = int(os.environ.get("BOARD_NOTIFY_PORT") or _E.get("BOARD_NOTIFY_PORT", "8098"))
BIND = os.environ.get("BOARD_NOTIFY_BIND") or _E.get("BOARD_NOTIFY_BIND", "127.0.0.1")

ALLOW = {
    "com.google.android.apps.messaging": "Messages",
    "com.discord": "Discord",
    "com.instagram.android": "Instagram",
    "com.whatsapp": "WhatsApp",
    "org.telegram.messenger": "Telegram",
    "com.snapchat.android": "Snapchat",
    "com.zhiliaoapp.musically": "TikTok",
}
CODE_RE = re.compile(r"\b\d{4,8}\b")

def token():
    if "BOARD_NOTIFY_TOKEN" in os.environ:
        return os.environ["BOARD_NOTIFY_TOKEN"]
    try:
        for line in open(ENV):
            if line.startswith("BOARD_NOTIFY_TOKEN="):
                return line.split("=", 1)[1].strip()
    except FileNotFoundError:
        pass
    return ""

def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS notes(
        id INTEGER PRIMARY KEY, ts TEXT, package TEXT, app TEXT,
        title TEXT, text TEXT, h TEXT UNIQUE, resolved TEXT, kind TEXT DEFAULT 'in')""")
    cols = {r[1] for r in c.execute("PRAGMA table_info(notes)")}
    for col, ddl in (("resolved", "ALTER TABLE notes ADD COLUMN resolved TEXT"),
                     ("kind", "ALTER TABLE notes ADD COLUMN kind TEXT DEFAULT 'in'")):
        if col not in cols:
            c.execute(ddl)
    c.execute("CREATE INDEX IF NOT EXISTS idx_ts ON notes(ts)")
    return c

def redact(text):
    if not text:
        return ""
    low = text.lower()
    if any(k in low for k in ("code", "otp", "verification", "verify", "2fa")):
        text = CODE_RE.sub("••••", text)
    return text[:400]

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, qs = self.path.partition("?")
        q = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
        if path == "/health":
            c = db()
            n = c.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
            last = c.execute("SELECT MAX(ts) FROM notes").fetchone()[0]
            c.close()
            return self._json(200, {"ok": True, "stored": n, "last": last})
        if path == "/recent":
            hours = int(q.get("hours", 12))
            limit = int(q.get("limit", 50))
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
            c = db()
            rows = c.execute("SELECT ts, app, title, text, resolved, kind FROM notes "
                             "WHERE ts >= ? ORDER BY ts DESC LIMIT ?", (cutoff, limit)).fetchall()
            c.close()
            return self._json(200, [{"ts": r[0], "app": r[1], "from": r[2], "text": r[3],
                                     "resolved": r[4], "kind": r[5]} for r in rows])
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] == "/resolved":
            if self.headers.get("X-Board-Token", "") != token():
                return self._json(403, {"error": "bad token"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                d = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._json(400, {"error": "bad json"})
            c = db()
            c.execute("UPDATE notes SET resolved = ? WHERE package = ? AND title = ? AND resolved IS NULL",
                      (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       str(d.get("package", "")), str(d.get("title", ""))))
            c.commit()
            c.close()
            return self._json(200, {"ok": True})
        if self.path.split("?")[0] != "/hook":
            return self._json(404, {"error": "not found"})
        if self.headers.get("X-Board-Token", "") != token():
            return self._json(403, {"error": "bad token"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json(400, {"error": "bad json"})
        pkg = str(data.get("package", ""))
        kind = str(data.get("kind", "in"))
        if pkg not in ALLOW:
            return self._json(202, {"ok": True, "ignored": pkg})
        title = redact(str(data.get("title", "")))
        text = redact(str(data.get("text", "")))
        if not (title or text):
            return self._json(202, {"ok": True, "ignored": "empty"})
        ts = str(data.get("posted_at") or datetime.now(timezone.utc).isoformat())
        try:                                   # normalise to UTC so ordering is honest
            d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            ts = d.astimezone(timezone.utc).isoformat(timespec="seconds")
        except Exception:
            ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        h = hashlib.sha1(f"{pkg}|{title}|{text}|{ts[:16]}".encode()).hexdigest()
        c = db()
        try:
            c.execute("INSERT OR IGNORE INTO notes(ts, package, app, title, text, h, kind) VALUES (?,?,?,?,?,?,?)",
                      (ts, pkg, ALLOW[pkg], title, text, h, kind))
            c.commit()
        finally:
            old = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
            c.execute("DELETE FROM notes WHERE ts < ?", (old,))
            c.commit()
            c.close()
        return self._json(200, {"ok": True})

def main():
    if not token():
        print("no BOARD_NOTIFY_TOKEN in ~/.hermes/notify.env", file=sys.stderr)
        return 1
    srv = ThreadingHTTPServer((BIND, PORT), H)
    print(f"notifications on {BIND}:{PORT}, db={DB}", flush=True)
    srv.serve_forever()

if __name__ == "__main__":
    sys.exit(main())
