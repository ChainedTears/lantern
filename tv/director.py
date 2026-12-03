#!/usr/bin/env python3
"""tv/director.py — decides whether the TV is on and what it shows, and makes it so.

  director.py apply                 run once (the systemd timer does this every minute)
  director.py status                print the decision as JSON
  director.py tv on|off [MIN]       panel override: power until the next schedule change
                                    (or for MIN minutes)
  director.py view brief|board [MIN]
  director.py clear                 drop panel overrides
  director.py phone <mac>|<name>|off   the phone that means "home": its MAC, or the name the
                                    router knows it by (e.g. OPPO-Find-X9-Ultra); off: stop
  director.py presence              look for the phone now and print what was seen
  director.py --at 2026-10-28T08:00 status   what the schedule says at another time

Inputs, highest priority first:
  1. panel override       state/override.json   (written by `tv` / `view` above)
  2. Hermes               tv/data/schedule.json (away ranges, no-school days)
  3. presence             state/presence.json   (phone on the home Wi-Fi, or motion on the Blink
                                                 camera in Arthur's room, both count as a sighting)
  4. the week             WEEK below

Presence only holds back the after-school and daytime "on" states: the TV waits until the
phone is seen, and turns off once it has been gone HOME_GRACE minutes. The morning brief is
never held back (a sleeping phone can stay quiet on Wi-Fi for a long time).

The director only acts when its decision changes, so turning the TV on with the
remote during school hours is left alone until the next scheduled change.
Power goes over HDMI-CEC (/dev/cec1, video group; the Pi is HDMI input 3.0.0.0).
"""
import datetime, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(os.path.dirname(ROOT), "state")
SCHEDULE_JSON = os.path.join(ROOT, "data", "schedule.json")
OVERRIDE = os.path.join(STATE, "override.json")
APPLIED = os.path.join(STATE, "applied.json")
VIEW_JSON = os.path.join(STATE, "view.json")          # read by server.py
KIOSK_ENV = os.path.join(STATE, "kiosk.env")          # EnvironmentFile of wallpanel-tv
PHONE_JSON = os.path.join(STATE, "phone.json")
PRESENCE_JSON = os.path.join(STATE, "presence.json")
BLINK_JSON = os.path.join(STATE, "blink.json")
NAMES_JSON = os.path.join(STATE, "names.json")        # router name per MAC, cached
HOME_GRACE = 10                                       # minutes unseen before "away"
CEC = ["cec-ctl", "-d", "/dev/cec1"]
PHYS = "3.0.0.0"

BOARD_URL = "http://127.0.0.1:8100/"
BRIEF_URL = "https://claude.ai/artifact/1xo5vxQj9xBxhDJYR2xKwk"

T = lambda s: datetime.time(*map(int, s.split(":")))
# weekday -> school hours (TV off between them); None = no school
WEEK = {0: ("07:10", "15:25"), 1: ("07:10", "15:25"), 2: ("09:00", "15:25"),
        3: ("07:10", "14:45"), 4: ("07:10", "15:25"), 5: None, 6: None}
ON_SCHOOL = {2: T("08:00")}                           # Wednesday; other school days 06:30
ON_FREE, OFF = T("10:00"), T("22:00")
BRIEF_MIN = 20  # first 20 min after the board turns on show the Claude brief artifact fullscreen

def load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default

def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)

def parse(s):
    d = datetime.datetime.fromisoformat(s)
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d

def scheduled(now, hermes):
    """(power, view, why) from the week and Hermes, ignoring panel overrides.
    A why starting with "hermes:" means Hermes caused it."""
    for a in hermes.get("away") or []:
        try:
            if parse(a["from"]) <= now < parse(a["until"]):
                return "off", "off", "hermes: " + (a.get("note") or "away")
        except Exception:
            continue
    day = now.date()
    school = WEEK[now.weekday()]
    if day.isoformat() in (hermes.get("no_school") or []):
        school = None
        if now.time() < ON_FREE and school is None and WEEK[now.weekday()]:
            return "off", "off", "hermes: no school today"
    on = ON_SCHOOL.get(now.weekday(), T("06:30")) if school else ON_FREE
    t = now.time()
    if t < on or t >= OFF:
        return "off", "off", "night"
    if school and T(school[0]) <= t < T(school[1]):
        return "off", "off", "school"
    brief_end = (datetime.datetime.combine(day, on) + datetime.timedelta(minutes=BRIEF_MIN)).time()
    if t < brief_end:
        return "on", "brief", "morning brief"
    return "on", "board", "after school" if school and t >= T(school[1]) else "home"

def next_change(now, hermes):
    """When the scheduled decision next differs from now's (scans a day ahead)."""
    cur = scheduled(now, hermes)[:2]
    t = now.replace(second=0, microsecond=0)
    for _ in range(36 * 60):
        t += datetime.timedelta(minutes=1)
        if scheduled(t, hermes)[:2] != cur:
            return t
    return t

def resolve(now, hermes, ov, home=None):
    """Schedule, presence and panel overrides: (power, view, why). home=None: no phone set up."""
    power, view, why = scheduled(now, hermes)
    if home is False and power == "on" and why in ("after school", "home"):
        power, view, why = "off", "off", "not home"
    for key in ("power", "view"):
        o = ov.get(key)
        if o and now < parse(o["until"]):
            if key == "power":
                power = o["value"]
                if power == "on" and view == "off":
                    view = "board"
                if power == "off":
                    view = "off"
            else:
                view = o["value"]
            why = "panel"
    return power, view, why

def power_next(now, hermes, ov, home=None):
    """The next time the TV turns on or off, and who decided it — shown on the board."""
    cur = resolve(now, hermes, ov, home)[0]
    t = now.replace(second=0, microsecond=0)
    for _ in range(36 * 60):
        t += datetime.timedelta(minutes=1)
        p, _, why = resolve(t, hermes, ov, home)
        if p != cur:
            src = "hermes" if why.startswith("hermes:") else "panel" if why == "panel" else "schedule"
            return {"at": t.isoformat(timespec="minutes"), "to": p, "source": src,
                    "why": why.split(": ", 1)[1] if src == "hermes" else why}
    return None

def decide(now=None):
    now = now or datetime.datetime.now()
    hermes, ov = load(SCHEDULE_JSON, {}), load(OVERRIDE, {})
    # presence counts only once the phone has really been seen, so a wrong MAC can't hold the TV off
    pres = load(PRESENCE_JSON, {})
    cfg = load(PHONE_JSON, {})
    home = pres.get("home") if (cfg.get("mac") or cfg.get("name")) and pres.get("last_seen") else None
    power, view, why = resolve(now, hermes, ov, home)
    return {"power": power, "view": view, "why": why, "at": now.isoformat(timespec="seconds"),
            "next_change": next_change(now, hermes).isoformat(timespec="minutes"),
            "power_next": power_next(now, hermes, ov, home), "home": home}

# ---- presence -------------------------------------------------------------

def neighbours():
    """MAC addresses answering on the home /24. A UDP packet to every address makes the
    kernel ARP for it (no root needed); /proc/net/arp then lists who answered."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.0.0.1", 9))
        me = s.getsockname()[0]
        net = me.rsplit(".", 1)[0]
        for i in range(1, 255):
            try:
                s.sendto(b"", (f"{net}.{i}", 9))
            except OSError:
                pass
    finally:
        s.close()
    time.sleep(2.5)
    seen = {}
    for line in open("/proc/net/arp").read().splitlines()[1:]:
        ip, _, flags, mac = line.split()[:4]
        if flags == "0x2" and mac != "00:00:00:00:00:00":
            seen[mac.lower()] = ip
    return seen

def router_name(ip, server="10.0.0.1"):
    """The name the router's DNS gives an address (Xfinity gateways answer PTR for DHCP clients)."""
    import random, socket, struct
    q = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    pkt = (struct.pack(">HHHHHH", random.randint(0, 65535), 0x0100, 1, 0, 0, 0)
           + b"".join(bytes([len(p)]) + p.encode() for p in q.split(".")) + b"\0" + struct.pack(">HH", 12, 1))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(1.5)
    try:
        s.sendto(pkt, (server, 53))
        data = s.recvfrom(2048)[0]
    except OSError:
        return None
    finally:
        s.close()
    if struct.unpack(">H", data[6:8])[0] == 0:
        return None
    def name_at(i):
        out = []
        while data[i]:
            if data[i] & 0xC0 == 0xC0:
                return out + name_at(((data[i] & 0x3F) << 8) | data[i + 1])
            out.append(data[i + 1:i + 1 + data[i]].decode(errors="replace"))
            i += data[i] + 1
        return out
    i = 12
    while data[i]:
        i += data[i] + 1
    i += 5                                            # end of question
    i += 2 if data[i] & 0xC0 == 0xC0 else len(b"".join(bytes([len(x)]) + x.encode() for x in name_at(i))) + 1
    i += 10                                           # type, class, ttl, rdlength
    labels = name_at(i)
    return labels[0] if labels else None

def names_for(seen, refresh_hours=6):
    """{mac: router name} for the devices seen, from a cache refreshed every few hours."""
    cache, now = load(NAMES_JSON, {}), time.time()
    for mac, ip in seen.items():
        c = cache.get(mac)
        if not c or now - c[1] > refresh_hours * 3600:
            cache[mac] = [router_name(ip), now]
    save(NAMES_JSON, cache)
    return {m: cache[m][0] for m in seen if cache.get(m) and cache[m][0]}

def update_presence(now=None):
    """Look for the phone; keep last_seen and the home/away verdict in state/presence.json.
    The phone matches by MAC, or by the name the router knows it by (phones randomise MACs)."""
    cfg = load(PHONE_JSON, {})
    mac, name = (cfg.get("mac") or "").lower(), (cfg.get("name") or "").lower()
    if not mac and not name:
        return None
    now = now or datetime.datetime.now()
    p = load(PRESENCE_JSON, {})
    seen = neighbours()
    hit = mac if mac in seen else None
    if not hit and name:
        hit = next((m for m, n in names_for(seen).items() if n.lower() == name), None)
    if hit:
        p["last_seen"], p["ip"], p["mac"] = now.isoformat(timespec="seconds"), seen[hit], hit
    # motion recorded by the Blink camera in his room is a sighting too (tv/blink.py, state/blink.json)
    for cam in load(BLINK_JSON, {}).get("cameras") or []:
        if cam.get("last"):
            t = parse(cam["last"])
            if t <= now and (not p.get("last_seen") or t > parse(p["last_seen"])):
                p["last_seen"], p["by"] = t.isoformat(timespec="seconds"), "blink:" + cam.get("name", "")
    if hit and p.get("last_seen") == now.isoformat(timespec="seconds"):
        p["by"] = "phone"
    last = parse(p["last_seen"]) if p.get("last_seen") else None
    home = bool(last and (now - last).total_seconds() < HOME_GRACE * 60)
    if home != p.get("home"):
        p["changed"] = now.isoformat(timespec="seconds")
        print("presence ->", "home" if home else "away", flush=True)
    p["home"] = home
    save(PRESENCE_JSON, p)
    return p

# ---- effects --------------------------------------------------------------

def cec(*args):
    return subprocess.run(CEC + list(args), capture_output=True, text=True, timeout=20)

def tv_power(on):
    cec("--playback", "--osd-name", "WallPanel")
    if on:
        cec("--to", "0", "--image-view-on")
        time.sleep(2)
        cec("--to", "0", "--active-source", "phys-addr=" + PHYS)
    else:
        # Send standby, then ask the TV for its power state and retry (up to 3 sends).
        for attempt in (1, 2, 3):
            cec("--to", "0", "--standby")
            time.sleep(6)
            if not tv_is_on():
                print(f"tv standby confirmed (attempt {attempt})", flush=True)
                return True
            print(f"tv standby: TV still reports on after attempt {attempt}", flush=True)
        print("tv standby FAILED: TV still on after 3 attempts", flush=True)
        return False
    return True

def tv_is_on():
    r = cec("--to", "0", "--give-device-power-status")
    return "pwr-state: on" in r.stdout

def set_kiosk(view):
    url = BRIEF_URL if view == "brief" else BOARD_URL
    line = f"WALL_URL={url}\n"
    try:
        if open(KIOSK_ENV).read() == line:
            return False
    except OSError:
        pass
    os.makedirs(STATE, exist_ok=True)
    with open(KIOSK_ENV, "w") as f:
        f.write(line)
    subprocess.run(["systemctl", "restart", "wallpanel-tv.service"], timeout=60)
    return True

def apply():
    try:
        update_presence()
    except Exception as e:
        print("presence:", e, flush=True)
    d = decide()
    last = load(APPLIED, {})
    save(VIEW_JSON, {"view": d["view"], "why": d["why"], "power": d["power"], "power_next": d["power_next"]})
    if d["view"] != "off":
        if set_kiosk(d["view"]):
            print("kiosk ->", d["view"], flush=True)
    if d["power"] != last.get("power"):
        tv_power(d["power"] == "on")
        print("tv ->", d["power"], "(" + d["why"] + ")", flush=True)
    save(APPLIED, {"power": d["power"], "view": d["view"], "at": d["at"]})
    return d

def override(key, value, minutes=None):
    now = datetime.datetime.now()
    if minutes:
        until = now + datetime.timedelta(minutes=minutes)
    else:
        until = next_change(now, load(SCHEDULE_JSON, {}))
    ov = load(OVERRIDE, {})
    ov[key] = {"value": value, "until": until.isoformat(timespec="minutes")}
    if key == "power" and value == "off":
        ov.pop("view", None)
    save(OVERRIDE, ov)

def main(argv):
    at = None
    if len(argv) > 2 and argv[1] == "--at":
        at = parse(argv[2])
        argv = argv[:1] + argv[3:]
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "status":
        print(json.dumps(decide(at), indent=1))
    elif cmd == "apply":
        print(json.dumps(apply()))
    elif cmd == "tv" and argv[2:3] and argv[2] in ("on", "off"):
        override("power", argv[2], int(argv[3]) if argv[3:4] else None)
        print(json.dumps(apply()))
    elif cmd == "view" and argv[2:3] and argv[2] in ("brief", "board"):
        override("view", argv[2], int(argv[3]) if argv[3:4] else None)
        print(json.dumps(apply()))
    elif cmd == "clear":
        save(OVERRIDE, {})
        print(json.dumps(apply()))
    elif cmd == "phone" and argv[2:3]:
        mac = argv[2].lower().replace("-", ":")
        if mac == "off":
            for f in (PHONE_JSON, PRESENCE_JSON):
                if os.path.exists(f):
                    os.remove(f)
            print("presence off: the TV follows the schedule only")
            return 0
        cfg = load(PHONE_JSON, {})
        parts = mac.split(":")
        if len(parts) == 6 and all(len(x) == 2 and all(c in "0123456789abcdef" for c in x) for x in parts):
            if mac in ("aa:bb:cc:dd:ee:ff", "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
                print("that is the example address, not your phone's; nothing changed")
                return 2
            cfg["mac"] = mac
        elif ":" in argv[2] or len(argv[2]) < 3:
            print("expected a MAC like 12:34:56:78:9a:bc, or the phone's name on the router")
            return 2
        else:
            cfg["name"] = argv[2]                    # keep the case for display; matched case-insensitively
        save(PHONE_JSON, cfg)
        if os.path.exists(PRESENCE_JSON):
            os.remove(PRESENCE_JSON)
        p = update_presence()
        if p and p.get("last_seen"):
            print(f"phone seen at {p.get('ip')}: presence is on")
        else:
            print("phone not seen on the network right now. Presence stays inactive until it is seen "
                  "once, so a wrong MAC or name can't keep the TV off. Run `director.py presence` to "
                  "list what the network sees (with router names) and look again.")
    elif cmd == "presence":
        seen = neighbours()
        cfg = load(PHONE_JSON, {})
        mac, name = (cfg.get("mac") or "").lower(), (cfg.get("name") or "").lower()
        names = names_for(seen)
        phone = [m for m in seen if m == mac or (name and (names.get(m) or "").lower() == name)]
        print(f"{len(seen)} devices answered; phone (mac {mac or '-'}, name {cfg.get('name') or '-'}):",
              ("seen at " + seen[phone[0]]) if phone else "not seen")
        for m, ip in sorted(seen.items(), key=lambda x: tuple(map(int, x[1].split(".")))):
            print(f"  {ip:15} {m}  {names.get(m, '')}" + ("   <- phone" if m in phone else ""))
    elif cmd == "is-on":
        print("on" if tv_is_on() else "off")
    else:
        print(__doc__)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
