#!/usr/bin/env python3
"""ambient.py — the always-true parts of the wall board: countdowns, goal lines and
semester grades sitting near a letter boundary. No AI involved; everything is computed
from files on this Pi and merged into board.json under the "ambient" key.

  python3 ambient.py show            print what would go on the board
  python3 ambient.py refresh         merge it into ~/wallpanel/tv/data/board.json now
  python3 ambient.py rep [DATE]      log one coding rep (default today), then refresh
  python3 ambient.py unrep [DATE]    remove one logged rep for that date, then refresh

Sources:
  ~/wallpanel/state/countdowns.json   [{"label": "Tahoe trip", "date": "2026-12-19"}] (hand-kept)
  ~/wallpanel/tv/data/schedule.json   school breaks (runs of 3+ no-school weekdays)
  ~/wallpanel/state/ambient_facts.json  written by collect_facts.py: all-day calendar events
                                        (birthdays, trips, hackathons) and latest semester grades
  ~/wallpanel/state/goals.json        {"coding": {"target": 3, "reps": ["2026-11-30", ...]}}
  ~/.hermes/fall-line/state.json      Fall Line milestones

push_board.py calls merge() on every push; board.html computes "in N days" itself, so the
numbers stay right between pushes. Stdlib only.
"""
import datetime as dt, json, os, re, sys

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, "wallpanel", "state")
DATA = os.path.join(HOME, "wallpanel", "tv", "data")
COUNTDOWNS = os.path.join(STATE, "countdowns.json")
FACTS = os.path.join(STATE, "ambient_facts.json")
GOALS = os.path.join(STATE, "goals.json")
SCHEDULE = os.path.join(DATA, "schedule.json")
BOARD = os.path.join(DATA, "board.json")
FALL_LINE = os.path.join(HOME, ".hermes", "fall-line", "state.json")

MAX_COUNTDOWNS = 3
HORIZON_DAYS = 90          # countdowns further out than this are not shown
NEAR = 1.0                 # grade points from a letter line that count as "near"
LINES = [(90, "A"), (80, "B"), (70, "C"), (60, "D")]
COURSE_SHORT = [("AP Psychology", "AP Psych"), ("Honors Physics", "Physics"), ("AP Calculus", "AP Calc"),
                ("AP Comp Sci", "AP CSP"), ("AP Computer Science", "AP CSP"), ("AP English", "AP Lang"),
                ("AP Lang", "AP Lang"), ("US History", "US History"), ("U.S. History", "US History"),
                ("Team Sports", "PE")]
SKIP_EVENTS = re.compile(r"钢琴|piano|check ?up|dentist|doctor|stay at", re.I)

def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default

def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)

def _date(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except Exception:
        return None

# ---- countdowns ------------------------------------------------------------------------

BREAK_NAMES = {11: "Thanksgiving break", 12: "Winter break", 1: "Winter break", 2: "February break",
               3: "Spring break", 4: "Spring break", 6: "Summer"}

def breaks(today):
    """Runs of 3+ no-school weekdays (weekends bridge them). Dated from the first day off,
    including the weekend before a break that starts on a Monday."""
    days = sorted(d for d in (_date(x) for x in _load(SCHEDULE, {}).get("no_school", [])) if d)
    runs, cur = [], []
    for d in days:
        if cur:
            gap = [cur[-1] + dt.timedelta(n) for n in range(1, (d - cur[-1]).days)]
            if any(g.weekday() < 5 for g in gap):
                runs.append(cur)
                cur = []
        cur.append(d)
    if cur:
        runs.append(cur)
    out = []
    for r in runs:
        if len(r) < 3:
            continue
        start = r[0]
        while (start - dt.timedelta(1)).weekday() >= 5:
            start -= dt.timedelta(1)
        if start > today:
            out.append({"label": BREAK_NAMES.get(start.month, "Break"), "date": start.isoformat(), "kind": "break"})
    return out

def countdowns(today=None):
    today = today or dt.date.today()
    items = breaks(today)
    for c in _load(COUNTDOWNS, []):
        if _date(c.get("date")):
            items.append({"label": c["label"], "date": c["date"][:10], "kind": c.get("kind", "event")})
    for e in _load(FACTS, {}).get("events", []):
        if e.get("all_day") and not SKIP_EVENTS.search(e.get("title", "")):
            items.append({"label": e["title"].replace("'s Birthday", "'s birthday"), "date": e["start"][:10],
                          "kind": "birthday" if "birthday" in e["title"].lower() else "event"})
    seen, merged = {}, []
    for c in sorted(items, key=lambda c: c["date"]):
        d = _date(c["date"])
        # within a week the calendar already puts it under "Coming up"
        if not d or (d - today).days < 7 or (d - today).days > HORIZON_DAYS:
            continue
        key = c["label"].lower()
        if key in seen:
            continue
        seen[key] = True
        if merged and merged[-1]["date"] == c["date"]:       # same day: one row, both names
            if len(merged[-1]["label"]) + len(c["label"]) <= 28:
                merged[-1]["label"] += " · " + c["label"]
            continue
        merged.append({"label": c["label"][:32], "date": c["date"], "kind": c["kind"]})
    return merged[:MAX_COUNTDOWNS]

# ---- goals -----------------------------------------------------------------------------

def week_start(d):
    return d - dt.timedelta(d.weekday())          # Monday

def goals(today=None):
    today = today or dt.date.today()
    out = []
    g = _load(GOALS, {}).get("coding")
    if g:
        ws = week_start(today)
        n = sum(1 for r in g.get("reps", []) if ws <= (_date(r) or dt.date.min) <= today)
        out.append({"title": "Coding reps", "done": n, "of": g.get("target", 3), "unit": "this week",
                    "week": ws.isoformat()})
    fl = _load(FALL_LINE, None)
    if fl and fl.get("milestones"):
        ms = fl["milestones"]
        done = sum(1 for m in ms if m.get("done"))
        nxt = next((m for m in ms if not m.get("done")), None)
        name = re.split(r"\s*[(,]", nxt["name"])[0] if nxt else "all milestones done"
        out.append({"title": "Fall Line", "done": done, "of": len(ms), "unit": "milestones",
                    "next": ("Next: " + name)[:40]})
    return out

def log_rep(day, remove=False):
    g = _load(GOALS, {})
    c = g.setdefault("coding", {"target": 3, "reps": []})
    if remove:
        if day in c["reps"]:
            c["reps"].remove(day)
    else:
        c["reps"].append(day)
    c["reps"] = sorted(c["reps"])[-200:]
    _write(GOALS, g)

# ---- grades near a letter line ---------------------------------------------------------

def short_course(name):
    for k, v in COURSE_SHORT:
        if name.startswith(k):
            return v
    return name[:16]

def near_lines():
    out = []
    for course, g in (_load(FACTS, {}).get("semester") or {}).items():
        try:
            pct = float(g["pct"])
        except Exception:
            continue
        for line, letter in LINES:
            d = pct - line
            if -NEAR <= d < 0:
                out.append({"item": short_course(course), "score": f"{pct:.2f}%",
                            "note": f"{-d:.2f} under a {letter}", "kind": "under", "gap": round(-d, 2)})
            elif 0 <= d <= NEAR:
                out.append({"item": short_course(course), "score": f"{pct:.2f}%",
                            "note": f"{d:.2f} over the {letter} line", "kind": "over", "gap": round(d, 2)})
    return sorted(out, key=lambda x: x["gap"])[:2]

# ---- board -----------------------------------------------------------------------------

def build(today=None):
    return {"countdowns": countdowns(today), "goals": goals(today), "near": near_lines(),
            "built": dt.datetime.now().astimezone().isoformat(timespec="minutes")}

def merge(board):
    """Return board with a fresh "ambient" block; never raises (the board matters more)."""
    try:
        board["ambient"] = build()
    except Exception as e:
        print("ambient: skipped:", e, file=sys.stderr)
    return board

def refresh():
    b = _load(BOARD, None)
    if not isinstance(b, dict):
        print("no board.json to refresh", file=sys.stderr)
        return 2
    _write(BOARD, merge(b))
    print("ambient merged into", BOARD)
    return 0

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    day = sys.argv[2] if len(sys.argv) > 2 else dt.date.today().isoformat()
    if cmd == "show":
        print(json.dumps(build(), ensure_ascii=False, indent=1))
    elif cmd == "refresh":
        sys.exit(refresh())
    elif cmd in ("rep", "unrep"):
        log_rep(day, remove=cmd == "unrep")
        sys.exit(refresh())
    else:
        print(__doc__)
        sys.exit(1)
