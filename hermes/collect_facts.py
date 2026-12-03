#!/usr/bin/env python3
"""collect_facts.py — gather the raw material for the wall board.

Prints a compact JSON blob on stdout: recent grade
activity from Infinite Campus, and the next 48 h of calendar events. No prose, no
judgement — that is the agent's job.
"""
import datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.expanduser("~/school-dashboard"))

def cfg():
    out = {}
    for line in open(os.path.expanduser("~/school-dashboard/config.env")):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k] = v.strip().strip('"').strip("'")
    return out

def canvas(days=10):
    import requests
    c = cfg()
    base, hdr = c["CANVAS_URL"].rstrip("/"), {"Authorization": f"Bearer {c['CANVAS_TOKEN']}"}
    now = dt.datetime.now().astimezone()
    horizon = now + dt.timedelta(days=days)
    out = []
    courses = requests.get(f"{base}/api/v1/courses?per_page=100", headers=hdr, timeout=25).json()
    for course in courses:
        if not isinstance(course, dict) or "id" not in course:
            continue
        name = re.sub(r"\s*\((HP|P|\d+ per\.)\)", "", course.get("name", "")).strip()
        name = re.sub(r"^\d{2}-\d{2}\s*", "", name)
        try:
            items = requests.get(
                f"{base}/api/v1/courses/{course['id']}/assignments"
                f"?include[]=submission&per_page=100", headers=hdr, timeout=25).json()
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for a in items:
            due = a.get("due_at")
            if not due:
                continue
            d = dt.datetime.fromisoformat(due.replace("Z", "+00:00")).astimezone()
            if not (now - dt.timedelta(days=2) < d <= horizon):
                continue
            sub = a.get("submission") or {}
            out.append({
                "title": a.get("name", "").strip(),
                "course": name,
                "due": d.isoformat(timespec="minutes"),
                "submitted": bool(sub.get("submitted_at") or sub.get("workflow_state") in ("submitted", "graded")),
                "score": sub.get("score"),
                "points": a.get("points_possible"),
                "missing": bool(sub.get("missing")),
                "late": bool(sub.get("late")),
            })
    out.sort(key=lambda x: x["due"])
    return out

def grades():
    try:
        import ic_client, ic_data
        s = ic_client.load_session()
        notifs = ic_client.get(s, "/campus/prism?x=notifications.Notification-retrieve&limitCount=60&urlFilter=portal").json()
        rows = ic_data.extract_notifications(notifs, ic_data.first_name(), limit=40)
        try:
            save_semester(rows)
        except Exception as e:
            print("semester grades not saved:", e, file=sys.stderr)
        cutoff = dt.datetime.now().astimezone() - dt.timedelta(days=2)
        keep = []
        for r in rows:
            ts = r.get("ts") or r.get("timestamp")      # ic_data names it "ts"
            if isinstance(ts, dt.datetime):
                ts = ts.astimezone()
                if ts < cutoff:
                    continue
                r = dict(r)
                r["timestamp"] = ts.isoformat(timespec="minutes")
            keep.append({k: r.get(k) for k in ("type", "course", "text", "timestamp") if r.get(k)})
        return keep[:12]
    except Exception as e:
        return [{"error": str(e)[:120]}]

AMBIENT_FACTS = os.path.expanduser("~/wallpanel/state/ambient_facts.json")
SEM_RE = re.compile(r"updated grade of (\S+) \(([\d.]+)%\) in (.+?) \([^)]*\): Semester Grade")

def _ambient_update(**kw):
    """ambient_facts.json feeds ambient.py (countdowns, near-boundary grades) on the board."""
    try:
        d = json.load(open(AMBIENT_FACTS))
    except Exception:
        d = {}
    d.update(kw)
    tmp = AMBIENT_FACTS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, AMBIENT_FACTS)

def save_semester(rows):
    """Latest semester grade per course from ALL fetched IC notifications (not just 2 days),
    kept across runs so a grade does not vanish when its notification ages out."""
    try:
        sem = json.load(open(AMBIENT_FACTS)).get("semester") or {}
    except Exception:
        sem = {}
    for r in rows:
        m = SEM_RE.search(r.get("text") or "")
        if not m:
            continue
        ts = r.get("ts") or r.get("timestamp")
        ts = ts.astimezone().isoformat(timespec="minutes") if isinstance(ts, dt.datetime) else str(ts or "")
        letter, pct, course = m.groups()
        if course not in sem or ts > sem[course].get("ts", ""):
            sem[course] = {"letter": letter, "pct": float(pct), "ts": ts}
    _ambient_update(semester=sem)

def long_events(days=90):
    """All-day events (birthdays, trips, hackathons) for the board's countdowns."""
    sys.path.insert(0, os.path.expanduser("~/.hermes/skills/productivity/google-workspace/scripts"))
    from google_api import build_service
    svc = build_service("calendar", "v3")
    now = dt.datetime.now().astimezone()
    out = []
    for cal in svc.calendarList().list().execute().get("items", []):
        if cal.get("summary") in ("Bell Schedule", "School"):
            continue
        items = svc.events().list(calendarId=cal["id"], timeMin=now.isoformat(),
                                  timeMax=(now + dt.timedelta(days=days)).isoformat(), maxResults=250,
                                  singleEvents=True, orderBy="startTime").execute().get("items", [])
        for e in items:
            s = e["start"]
            if "date" in s:
                out.append({"title": e.get("summary", ""), "start": s["date"], "all_day": True,
                            "cal": cal.get("summary")})
    out.sort(key=lambda x: x["start"])
    _ambient_update(events=out, events_at=now.isoformat(timespec="minutes"))

def calendar(hours=168):
    sys.path.insert(0, os.path.expanduser("~/.hermes/skills/productivity/google-workspace/scripts"))
    try:
        from google_api import build_service
        svc = build_service("calendar", "v3")
    except Exception as e:
        return [{"error": str(e)[:120]}]
    now = dt.datetime.now().astimezone()
    out = []
    for cal in svc.calendarList().list().execute().get("items", []):
        if cal.get("summary") in ("Bell Schedule", "School"):
            continue
        try:
            items = svc.events().list(calendarId=cal["id"], timeMin=now.isoformat(),
                                      timeMax=(now + dt.timedelta(hours=hours)).isoformat(),
                                      singleEvents=True, orderBy="startTime").execute().get("items", [])
        except Exception:
            continue
        for e in items:
            s = e["start"]
            start = s.get("dateTime") or s.get("date")
            out.append({"title": e.get("summary", ""), "start": start, "all_day": "date" in s,
                        "where": e.get("location", ""), "cal": cal.get("summary")})
    out.sort(key=lambda x: x["start"])
    return out

def gmail(days=2, limit=30):
    """Inbox mail in the Primary and Updates categories (no Promotions/Social/Forums), deduped.
    Snippets are cleaned and have links and long digit runs (login codes) masked."""
    import html
    sys.path.insert(0, os.path.expanduser("~/.hermes/skills/productivity/google-workspace/scripts"))
    try:
        from google_api import build_service
        svc = build_service("gmail", "v1")
        q = f"in:inbox (category:primary OR category:updates) newer_than:{days}d"
        ids = svc.users().messages().list(userId="me", q=q, maxResults=60).execute().get("messages", [])
    except Exception as e:
        return [{"error": str(e)[:120]}]
    out, seen = [], set()
    for m in ids:
        try:
            x = svc.users().messages().get(userId="me", id=m["id"], format="metadata",
                                           metadataHeaders=["From", "Subject", "Date"]).execute()
        except Exception:
            continue
        h = {a["name"]: a["value"] for a in x.get("payload", {}).get("headers", [])}
        frm = re.sub(r"\s*<[^>]*>", "", h.get("From", "")).strip(' "')[:40]
        subj = " ".join(h.get("Subject", "").split())[:100]
        key = (frm, subj)
        if key in seen:
            continue
        seen.add(key)
        snip = html.unescape(x.get("snippet", ""))
        snip = re.sub(r"[\u200b-\u200f\u2060\ufeff\u034f\u00ad]", "", snip)
        snip = re.sub(r"https?://\S+", "<link>", snip)
        snip = re.sub(r"\b\d{5,}\b", "<num>", snip)
        snip = " ".join(snip.split())[:160]
        labels = x.get("labelIds", [])
        ts = dt.datetime.fromtimestamp(int(x["internalDate"]) / 1000).astimezone().isoformat(timespec="minutes")
        out.append({"from": frm, "subject": subj, "snippet": snip, "received": ts,
                    "unread": "UNREAD" in labels,
                    "category": "updates" if "CATEGORY_UPDATES" in labels else "primary"})
        if len(out) >= limit:
            break
    return out

def messages(hours=12, limit=24):
    """Recent phone notifications from the relay's SQLite store (empty if it is not running).
    Notifications the spare phone saw cleared (read/replied on the main phone) are left out."""
    if os.path.exists(os.path.expanduser("~/wallpanel-push/notifications.paused")):
        return []
    import sqlite3
    db = os.path.expanduser("~/wallpanel-push/notifications.db")
    if not os.path.exists(db):
        return []
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
        rows = c.execute("SELECT ts, app, title, text, resolved, kind FROM notes WHERE ts >= ? "
                         "AND (resolved IS NULL OR kind = 'sent') ORDER BY ts DESC LIMIT ?", (cutoff, limit)).fetchall()
        c.close()
        return [{"ts": r[0], "app": r[1], "from": r[2], "text": r[3], "kind": r[5]} for r in rows]
    except Exception as e:
        return [{"error": str(e)[:100]}]

CALC_SHEET = "1bt98eVrYR03vSYB2f8r4Ycl2M846FFzB4D6up5Y1aXE"

def calc_homework(days=5):
    """AP Calc homework from the teacher's assignment sheet (Calc is not on Canvas, and IC
    only shows it once graded). Rows from today through the next `days` days, skipping
    rows with no lesson (block Thursdays) and holiday rows."""
    sys.path.insert(0, os.path.expanduser("~/.hermes/skills/productivity/google-workspace/scripts"))
    try:
        from google_api import build_service
        sh = build_service("sheets", "v4")
        today = dt.date.today()
        tab = "Fall Semester" if today.month >= 7 else "Spring Semester"
        rows = sh.spreadsheets().values().get(spreadsheetId=CALC_SHEET,
                                              range=f"'{tab}'!A:H").execute().get("values", [])
    except Exception as e:
        return [{"error": str(e)[:120]}]
    out = []
    for r in rows[1:]:
        r = r + [""] * (8 - len(r))
        if not r[1] or "/" not in r[1] or not r[2].strip():
            continue
        try:
            m, d = (int(x) for x in r[1].split("/")[:2])
            y = today.year if (m >= 7) == (today.month >= 7) else (today.year + 1 if today.month >= 7 else today.year - 1)
            day = dt.date(y, m, d)
        except ValueError:
            continue
        if today <= day <= today + dt.timedelta(days=days):
            out.append({"date": day.isoformat(), "lesson": r[2].strip(), "topic": r[3].strip(),
                        "homework": r[4].strip(), "classwork": r[5].strip()})
    return out

def standing_notes():
    """User-stated facts that override the raw data (standing_notes.json; expired ones dropped)."""
    path = os.path.expanduser("~/wallpanel-push/standing_notes.json")
    try:
        today = dt.date.today().isoformat()
        return [n["note"] for n in json.load(open(path))
                if not n.get("until") or n["until"] > today]
    except Exception as e:
        return [f"(standing_notes.json unreadable: {str(e)[:80]})"]

def main():
    try:
        long_events()
    except Exception as e:
        print("countdown events not saved:", str(e)[:120], file=sys.stderr)
    print(json.dumps({
        "now": dt.datetime.now().astimezone().isoformat(timespec="minutes"),
        "standing_notes": standing_notes(),
        "grades": grades(),
        "calendar": calendar(),
        "calc_homework": calc_homework(),
        "gmail": gmail(),
        "messages": messages(),
    }, indent=1, ensure_ascii=False))

if __name__ == "__main__":
    main()
