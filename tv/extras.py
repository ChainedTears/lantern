"""tv/extras.py — weather and Spotify "now playing" for the TV board.

Both run as background threads inside server.py and keep their latest result in memory;
snapshot() hands it to the pages over SSE.

Weather: Open-Meteo (no key), Dublin CA, Celsius, every 5 minutes: conditions, a 15-minute
rain nowcast for the next two hours, sunrise/sunset, and US AQI (only flagged when it matters).
Health: the Pi's CPU temperature and throttling, every 30 s.
Lyrics: synced lyrics for the playing track from LRCLIB (lrclib.net, free, no key), fetched
once per track and cached.
Market: Yahoo Finance chart quotes for the holdings in state/portfolio.json, every 2 minutes
while US markets are open (every 30 minutes otherwise).
Spotify: the currently-playing endpoint every 5 s while the TV is on (60 s while it is off),
using the refresh token that tv/spotify_auth.py saved to state/spotify.json. Without that
file the Spotify thread does nothing.
"""
import base64, datetime, json, os, subprocess, threading, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(os.path.dirname(ROOT), "state")
SPOTIFY_JSON = os.path.join(STATE, "spotify.json")
VIEW_JSON = os.path.join(STATE, "view.json")
LAT = float(os.environ.get("BOARD_LAT", "37.7022"))   # weather location (default: Dublin, CA)
LON = float(os.environ.get("BOARD_LON", "-121.9358"))

PORTFOLIO_JSON = os.path.join(STATE, "portfolio.json")

LOCK = threading.Lock()
DATA = {"weather": None, "music": None, "health": None, "market": None, "lyrics": None, "blink": None}

def get():
    with LOCK:
        return dict(DATA)

def _put(key, value):
    with LOCK:
        DATA[key] = value

def _json(req, timeout=10):
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)

# ---- weather ---------------------------------------------------------------

WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "fog",
       51: "drizzle", 53: "drizzle", 55: "drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
       71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow", 80: "showers", 81: "showers",
       82: "heavy showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorms",
       96: "thunderstorms", 99: "thunderstorms"}

def weather_once():
    q = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "timezone": "America/Los_Angeles",
        "current": "temperature_2m,weather_code,is_day",
        "hourly": "temperature_2m,precipitation_probability,weather_code", "forecast_hours": 12,
        "minutely_15": "precipitation", "forecast_minutely_15": 8,
        "daily": "sunrise,sunset", "forecast_days": 1})
    _, d = _json("https://api.open-meteo.com/v1/forecast?" + q)
    cur, hr = d["current"], d["hourly"]
    w = {"temp": round(cur["temperature_2m"]), "text": WMO.get(cur["weather_code"], ""),
         "code": cur["weather_code"], "day": bool(cur.get("is_day", 1)),
         # hours (local "HH:00") where rain is likely, for the strokes on the terrain
         "rain_hours": [t[11:16] for t, p in zip(hr["time"], hr["precipitation_probability"]) if p is not None and p >= 50],
         "note": None, "at": datetime.datetime.now().isoformat(timespec="minutes"),
         "sunrise": d["daily"]["sunrise"][0], "sunset": d["daily"]["sunset"][0], "aqi": None}
    # nowcast: the next two hours in 15-minute steps beat the hourly forecast for "when"
    now = datetime.datetime.now()
    for t, mm in zip(d["minutely_15"]["time"], d["minutely_15"]["precipitation"]):
        if mm is not None and mm >= 0.1:
            mins = int((datetime.datetime.fromisoformat(t) - now).total_seconds() // 60)
            w["note"] = "raining" if mins <= 0 else f"rain in {mins} min"
            break
    # one line of warning when it matters: rain coming, or a big drop or rise
    for t, p in zip(hr["time"], hr["precipitation_probability"]):
        if w["note"]:
            break
        if p is not None and p >= 50:
            w["note"] = ("rain from " + t[11:16]) if t[11:16] != cur["time"][11:16] else "rain now"
            break
    if not w["note"]:
        temps = [x for x in hr["temperature_2m"] if x is not None]
        if temps and min(temps) <= cur["temperature_2m"] - 8:
            w["note"] = "down to %d° later" % round(min(temps))
        elif temps and max(temps) >= cur["temperature_2m"] + 8:
            w["note"] = "up to %d° later" % round(max(temps))
    try:                                   # air quality: only shown when it is worth knowing
        q = urllib.parse.urlencode({"latitude": LAT, "longitude": LON, "current": "us_aqi"})
        _, a = _json("https://air-quality-api.open-meteo.com/v1/air-quality?" + q)
        w["aqi"] = a["current"]["us_aqi"]
    except Exception as e:
        print("aqi:", e, flush=True)
    return w

def weather_loop():
    # A failed fetch is retried soon (30 s, 60 s, 2 min, then every 5 min) instead of leaving the
    # board 5 minutes stale; the last good forecast stays up meanwhile. Logs once per outage.
    fails = 0
    while True:
        try:
            _put("weather", weather_once())
            if fails:
                print(f"weather: back after {fails} failed tries", flush=True)
            fails = 0
        except Exception as e:
            fails += 1
            if fails == 1:
                print("weather:", e, "(keeping the last forecast, retrying)", flush=True)
        time.sleep(min(30 * 2 ** (fails - 1), 300) if fails else 5 * 60)

# ---- spotify ---------------------------------------------------------------

class Spotify:
    def __init__(self, path=SPOTIFY_JSON):
        self.path, self.token, self.expires = path, None, 0

    def creds(self):
        try:
            return json.load(open(self.path))
        except Exception:
            return None

    def refresh(self, c):
        basic = base64.b64encode(f'{c["client_id"]}:{c["client_secret"]}'.encode()).decode()
        body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": c["refresh_token"]}).encode()
        req = urllib.request.Request("https://accounts.spotify.com/api/token", data=body,
                                     headers={"Authorization": "Basic " + basic,
                                              "Content-Type": "application/x-www-form-urlencoded"})
        _, d = _json(req)
        self.token, self.expires = d["access_token"], time.time() + d.get("expires_in", 3600) - 60
        if d.get("refresh_token") and d["refresh_token"] != c["refresh_token"]:
            c["refresh_token"] = d["refresh_token"]          # Spotify may rotate it
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(c, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)

    def now_playing(self):
        c = self.creds()
        if not c:
            return None
        if not self.token or time.time() > self.expires:
            self.refresh(c)
        req = urllib.request.Request("https://api.spotify.com/v1/me/player/currently-playing?additional_types=episode",
                                     headers={"Authorization": "Bearer " + self.token})
        try:
            status, d = _json(req)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.token = None
            raise
        if status == 204 or not d or not d.get("item") or not d.get("is_playing"):
            return {"playing": False}
        item = d["item"]
        by = ", ".join(a["name"] for a in item.get("artists", [])) or (item.get("show") or {}).get("name", "")
        imgs = (item.get("album") or {}).get("images") or (item.get("show") or {}).get("images") or []
        art = min((i for i in imgs if (i.get("width") or 0) >= 120), key=lambda i: i.get("width") or 0, default=None) \
              or (imgs[0] if imgs else None)      # the smallest cover that is still sharp at 2x
        return {"playing": True, "track": item.get("name", ""), "artist": by, "art": art and art.get("url"),
                "progress": d.get("progress_ms"), "duration": item.get("duration_ms"), "t": time.time()}

# ---- lyrics ------------------------------------------------------------------

LRC_LINE = __import__("re").compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
_lyrics_cache = {}

def parse_lrc(text):
    """'[01:02.34] words' -> [[62340, 'words'], ...] sorted; one line can carry several stamps."""
    out = []
    for raw in (text or "").splitlines():
        stamps = LRC_LINE.findall(raw)
        words = LRC_LINE.sub("", raw).strip()
        for m, sec in stamps:
            out.append([int((int(m) * 60 + float(sec)) * 1000), words])
    return sorted(out)

def lrclib(track, artist, duration_ms):
    """Synced lines for a track, matched on title, artist and duration (search as a fallback)."""
    ua = {"User-Agent": "wallpanel (personal wall display)"}
    secs = round((duration_ms or 0) / 1000)
    try:
        q = urllib.parse.urlencode({"track_name": track, "artist_name": artist.split(",")[0].strip(), "duration": secs})
        _, d = _json(urllib.request.Request("https://lrclib.net/api/get?" + q, headers=ua))
        if d and d.get("syncedLyrics"):
            return parse_lrc(d["syncedLyrics"]), bool(d.get("instrumental"))
    except Exception:
        pass
    q = urllib.parse.urlencode({"track_name": track, "artist_name": artist.split(",")[0].strip()})
    _, hits = _json(urllib.request.Request("https://lrclib.net/api/search?" + q, headers=ua))
    for h in hits or []:
        if h.get("syncedLyrics") and (not secs or abs((h.get("duration") or secs) - secs) <= 4):
            return parse_lrc(h["syncedLyrics"]), False
    return [], any(h.get("instrumental") for h in hits or [])

def deezer_bpm(track, artist, duration_ms=None):
    """Tempo for the music visualiser, from Deezer's free API (Spotify no longer gives apps the beat).
    Returns BPM or None. The board finds the beat's phase itself from the lyric timestamps."""
    first = artist.split(",")[0].strip()
    secs = round((duration_ms or 0) / 1000)
    for q in (f'artist:"{first}" track:"{track}"', f"{first} {track}"):
        _, d = _json(urllib.request.Request("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": q, "limit": 5})))
        for h in (d or {}).get("data") or []:
            if secs and abs((h.get("duration") or secs) - secs) > 6:
                continue
            _, t = _json(urllib.request.Request(f"https://api.deezer.com/track/{h['id']}"))
            bpm = (t or {}).get("bpm") or 0
            if 50 <= bpm <= 220:
                return round(bpm, 2)
    return None

def fetch_lyrics(m):
    key = m["track"] + "|" + m["artist"]
    if key not in _lyrics_cache:
        try:
            lines, instrumental = lrclib(m["track"], m["artist"], m.get("duration"))
        except Exception as e:
            print("lyrics:", e, flush=True)
            return                                   # try again on the next poll
        try:
            bpm = deezer_bpm(m["track"], m["artist"], m.get("duration"))
        except Exception as e:
            print("bpm:", e, flush=True)
            bpm = None
        _lyrics_cache[key] = {"key": key, "lines": lines, "instrumental": instrumental, "bpm": bpm}
        if len(_lyrics_cache) > 200:
            _lyrics_cache.pop(next(iter(_lyrics_cache)))
    _put("lyrics", _lyrics_cache[key])

def tv_on():
    try:
        return json.load(open(VIEW_JSON)).get("power", "on") != "off"
    except Exception:
        return True

def spotify_loop():
    sp = Spotify()
    while True:
        try:
            m = sp.now_playing()
            _put("music", m)
            if m and m.get("playing"):
                key = m["track"] + "|" + m["artist"]
                cur = get()["lyrics"]
                if not cur or cur["key"] != key:
                    threading.Thread(target=fetch_lyrics, args=(m,), daemon=True).start()
        except Exception as e:
            print("spotify:", e, flush=True)
            _put("music", None)
            time.sleep(30)
        time.sleep(5 if tv_on() else 60)

# ---- the Pi itself -----------------------------------------------------------

def health_loop():
    while True:
        try:
            temp = int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000
            thr = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True).stdout
            flags = int(thr.strip().split("=")[1], 16) if "=" in thr else 0
            _put("health", {"temp": round(temp, 1), "throttled": bool(flags & 0x4),   # bit 2: throttled now
                            "hot": bool(flags & 0x8) or temp >= 80})              # bit 3: soft temp limit
        except Exception as e:
            print("health:", e, flush=True)
        time.sleep(30)

# ---- market ------------------------------------------------------------------

def quote(sym):
    req = urllib.request.Request(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=5m",
                                 headers={"User-Agent": "Mozilla/5.0"})
    _, d = _json(req)
    m = d["chart"]["result"][0]["meta"]
    reg = m.get("currentTradingPeriod", {}).get("regular", {})
    return m["regularMarketPrice"], m.get("chartPreviousClose") or m.get("previousClose"), reg

def market_loop():
    while True:
        open_now = False
        try:
            pf = json.load(open(PORTFOLIO_JSON))
            items, total, prev_total = [], pf.get("cash", 0.0), pf.get("cash", 0.0)
            for sym, shares in pf.get("holdings", {}).items():
                try:
                    price, prev, reg = quote(sym)
                except Exception:
                    continue                       # a symbol Yahoo doesn't know is left out, not fatal
                open_now = open_now or (reg.get("start", 0) <= time.time() < reg.get("end", 0))
                total += shares * price
                prev_total += shares * (prev or price)
                items.append({"sym": sym, "price": round(price, 2),
                              "pct": round(100 * (price - prev) / prev, 2) if prev else 0})
            ch = total - prev_total
            _put("market", {"total": round(total, 2), "change": round(ch, 2),
                            "pct": round(100 * ch / prev_total, 2) if prev_total else 0,
                            "items": items, "open": open_now,
                            "at": datetime.datetime.now().isoformat(timespec="minutes")})
        except FileNotFoundError:
            _put("market", None)
        except Exception as e:
            print("market:", e, flush=True)
        time.sleep(120 if open_now else 1800)

# ---- Blink motion -------------------------------------------------------------

BLINK_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".venv-blink", "bin", "python")
BLINK_AUTH = os.path.join(STATE, "blink_auth.json")
BLINK_JSON = os.path.join(STATE, "blink.json")     # for the director (presence)

def blink_loop():
    """tv/blink.py runs in its own venv and prints a line a minute; this keeps it running."""
    while True:
        if not (os.path.exists(BLINK_PY) and os.path.exists(BLINK_AUTH)):
            time.sleep(60); continue               # not signed in yet
        p = subprocess.Popen([BLINK_PY, os.path.join(os.path.dirname(os.path.abspath(__file__)), "blink.py")],
                             stdout=subprocess.PIPE, text=True)
        for line in p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            _put("blink", d)
            try:
                with open(BLINK_JSON + ".tmp", "w") as f:
                    json.dump(d, f)
                os.replace(BLINK_JSON + ".tmp", BLINK_JSON)
            except OSError as e:
                print("blink:", e, flush=True)
        code = p.wait()
        if code == 2:
            _put("blink", {"login": True})         # the board asks for tools/blink_login.py
            print("blink: needs a new login (tools/blink_login.py)", flush=True)
            time.sleep(600)
        else:
            time.sleep(60)

def start():
    threading.Thread(target=blink_loop, daemon=True).start()
    threading.Thread(target=weather_loop, daemon=True).start()
    threading.Thread(target=spotify_loop, daemon=True).start()
    threading.Thread(target=health_loop, daemon=True).start()
    threading.Thread(target=market_loop, daemon=True).start()
