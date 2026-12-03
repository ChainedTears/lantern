#!/usr/bin/env python3
"""push_board.py — send board.json or schedule.json from Hermes to the wall board (both on the Pi 5).

  python3 push_board.py board.json               validate, then push the board
  python3 push_board.py schedule.json --schedule validate, then push TV power plans
  python3 push_board.py board.json --check       validate only
  ... | python3 push_board.py -                  read from stdin

Validates against ~/wallpanel/tv/data/CONTRACT.md on the Pi 4 before sending, so a bad
file never reaches the screens. Tries each Pi 4 address in turn (the Pi 5 has no mDNS and
sometimes no IPv4 route) and writes via a temp file + rename so readers never see half a
file. Exit status: 0 pushed, 1 invalid, 2 no host reachable. Stdlib only.
"""
import argparse, datetime, json, os, subprocess, sys

HOSTS = ["local"]      # the board runs on this Pi 5 since 2026-11-29 (--host still pushes over ssh)
KEY = os.path.expanduser("~/.ssh/wallpanel_ed25519")
REMOTE = ("cat > ~/wallpanel/tv/data/{0}.tmp && "
          "mv ~/wallpanel/tv/data/{0}.tmp ~/wallpanel/tv/data/{0}")

def iso(v, where, errs, required=True):
    if v is None and not required:
        return
    try:
        d = datetime.datetime.fromisoformat(v)
        if d.tzinfo is None:
            errs.append(f"{where}: {v!r} has no UTC offset")
    except Exception:
        errs.append(f"{where}: {v!r} is not ISO 8601")

def items(b, name, need, errs, times=()):
    v = b.get(name, [])
    if not isinstance(v, list):
        errs.append(f"{name} must be a list")
        return []
    for i, e in enumerate(v):
        if not isinstance(e, dict) or any(k not in e for k in need):
            errs.append(f"{name}[{i}] needs {', '.join(need)}")
            continue
        for k in times:
            if k in e:
                iso(e[k], f"{name}[{i}].{k}", errs)
    return v

def hhmm_or_iso(v, where, errs):
    if isinstance(v, str) and len(v) <= 5 and ":" in v:
        try:
            h, m = map(int, v.split(":"))
            if 0 <= h < 24 and 0 <= m < 60:
                return
        except ValueError:
            pass
    iso(v, where, errs)

def validate(b):
    errs = []
    if not isinstance(b, dict):
        return ["top level must be an object"]
    iso(b.get("updated"), "updated", errs)
    if not isinstance(b.get("headline", ""), str):
        errs.append("headline must be a string")
    t = b.get("terrain")
    if t is not None:
        if not isinstance(t, dict):
            errs.append("terrain must be an object")
        else:
            for i, bl in enumerate(items(t, "blocks", ("from", "to", "label"), errs)):
                for k in ("from", "to"):
                    if isinstance(bl, dict) and k in bl:
                        hhmm_or_iso(bl[k], f"terrain.blocks[{i}].{k}", errs)
            for i, m in enumerate(items(t, "marks", ("at",), errs)):
                if isinstance(m, dict) and "at" in m:
                    hhmm_or_iso(m["at"], f"terrain.marks[{i}].at", errs)
    items(b, "focus", ("title",), errs)
    items(b, "due", ("title", "due"), errs, times=("due",))
    items(b, "grades", ("item",), errs)
    items(b, "personal", ("title",), errs)
    a = b.get("alert")
    if a is not None:
        if not isinstance(a, dict) or not isinstance(a.get("text"), str) or not a["text"].strip():
            errs.append("alert must be an object with a non-empty text, or left out")
        else:
            if len(a["text"]) > 48:
                errs.append(f"alert.text is {len(a['text'])} characters, max 48: {a['text'][:50]!r}")
            if a.get("until") is not None:
                iso(a.get("until"), "alert.until", errs)
            if a.get("level") not in (None, "red", "amber"):
                errs.append("alert.level must be red or amber")
    limits(b, errs)
    return errs

# The TV is read from across the room: every field has a hard length, and lists a hard count.
# Anything longer is rejected (not trimmed) so the writer rewrites it short.
LIMITS = {
    "headline": 70,
    "focus": (3, {"title": 40, "detail": 90}),
    "due": (6, {"title": 32, "course": 16, "note": 30}),
    "grades": (3, {"item": 32, "course": 16, "score": 12, "note": 30}),
    "personal": (2, {"title": 32, "detail": 80}),
    "terrain.blocks": (3, {"label": 16, "text": 40}),
}

def limits(b, errs):
    def check(where, v, n):
        if isinstance(v, str) and len(v) > n:
            errs.append(f"{where} is {len(v)} characters, max {n}: {v[:50]!r}...")
    check("headline", b.get("headline"), LIMITS["headline"])
    for name, (count, fields) in ((k, v) for k, v in LIMITS.items() if k != "headline"):
        src = (b.get("terrain") or {}).get("blocks") if name == "terrain.blocks" else b.get(name)
        if not isinstance(src, list):
            continue
        if len(src) > count:
            errs.append(f"{name} has {len(src)} entries, max {count}")
        for i, e in enumerate(src):
            if isinstance(e, dict):
                for f, n in fields.items():
                    check(f"{name}[{i}].{f}", e.get(f), n)

def validate_schedule(s):
    errs = []
    if not isinstance(s, dict):
        return ["top level must be an object"]
    for d in s.get("no_school", []):
        try:
            datetime.date.fromisoformat(d)
        except Exception:
            errs.append(f"no_school: {d!r} is not YYYY-MM-DD")
    items(s, "away", ("from", "until"), errs, times=("from", "until"))
    return errs

LOCAL_DATA = os.path.expanduser("~/wallpanel/tv/data")

def push_local(payload, name):
    """The board runs on this Pi (since the 2026-11 move to the Pi 5): write it in place."""
    tmp = os.path.join(LOCAL_DATA, name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(payload)
    os.replace(tmp, os.path.join(LOCAL_DATA, name))
    print(f"pushed {len(payload)} bytes to local")
    return True

def push(payload, hosts, opts, key=KEY, name="board.json"):
    for host in hosts:
        if host == "local":
            try:
                return push_local(payload, name)
            except OSError as e:
                print(f"local: {e}", file=sys.stderr)
                continue
        target = f"arthur@{host}"            # ssh takes bare IPv6 here; brackets are only for scp
        cmd = ["ssh", "-i", key, "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", *opts, target, REMOTE.format(name)]
        try:
            r = subprocess.run(cmd, input=payload, capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            print(f"{host}: timed out", file=sys.stderr)
            continue
        if r.returncode == 0:
            print(f"pushed {len(payload)} bytes to {host}")
            return True
        print(f"{host}: {r.stderr.decode(errors='replace').strip()}", file=sys.stderr)
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", help="board.json, or - for stdin")
    ap.add_argument("--check", action="store_true", help="validate only")
    ap.add_argument("--schedule", action="store_true", help="the file is schedule.json (TV power plans)")
    ap.add_argument("--host", action="append", help="Pi 4 address to try (repeatable; replaces the defaults)")
    ap.add_argument("--key", default=KEY, help="ssh identity (default ~/.ssh/wallpanel_ed25519)")
    ap.add_argument("--ssh-option", action="append", default=[], help="extra ssh -o option (repeatable)")
    a = ap.parse_args()
    raw = sys.stdin.read() if a.file == "-" else open(a.file).read()
    try:
        board = json.loads(raw)
    except Exception as e:
        print("not JSON:", e, file=sys.stderr)
        return 1
    errs = validate_schedule(board) if a.schedule else validate(board)
    if errs:
        print("invalid " + ("schedule.json" if a.schedule else "board.json") + ":\n  " + "\n  ".join(errs), file=sys.stderr)
        return 1
    board.pop("sample", None)
    if not a.schedule:                 # countdowns, goal lines, near-boundary grades (no AI)
        try:
            sys.path.insert(0, os.path.expanduser("~/wallpanel/hermes"))
            import ambient
            board = ambient.merge(board)
        except Exception as e:
            print("ambient skipped:", e, file=sys.stderr)
    if a.check:
        print("ok")
        return 0
    payload = (json.dumps(board, ensure_ascii=False, indent=1) + "\n").encode()
    opts = [x for o in a.ssh_option for x in ("-o", o)]
    name = "schedule.json" if a.schedule else "board.json"
    return 0 if push(payload, a.host or HOSTS, opts, os.path.expanduser(a.key), name) else 2

if __name__ == "__main__":
    sys.exit(main())
