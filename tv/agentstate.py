"""tv/agentstate.py — what Hermes is doing right now, for the "Hermes at work" card on the board.

Fed by the tv-status plugin on the Pi 5 (POST /api/agent/event, /api/agent/shot). Pure
bookkeeping: no AI, no network. view() returns a small dict that rides in every snapshot; it
only changes when an event arrives or the card should appear/disappear, so the page does not
redraw the board for it.
"""
import os, threading, time

ROOT = os.path.dirname(os.path.abspath(__file__))
SHOT = os.path.join(ROOT, "data", "agent_shot.png")

LOCK = threading.Lock()
RUN = {}            # call id -> running tool event
LOG = []            # finished lines, newest last
TURNS = {}          # session id -> last turn heartbeat time
CUR = {"src": "chat", "t": 0.0}
SHOTV = {"v": 0, "id": None}
MAXLOG = 5
TURN_TTL = 20       # no end-of-turn hook on every provider, so a quiet turn counts as over after this long
TOOL_TTL = 900
LINGER = {"chat": 10.0, "telegram": 10.0, "cron": 5.0}


def _linger(src):
    return LINGER.get(src, 20.0)


def event(e):
    now = time.time()
    ev = e.get("ev")
    src = e.get("src") or "chat"
    sid = e.get("sid") or ""
    with LOCK:
        if ev == "turn":
            TURNS[sid] = (now, src)
        elif ev == "turn_end":
            TURNS.pop(sid, None)
        elif ev == "start":
            TURNS[sid] = (now, src)
            RUN[e["id"]] = {"id": e["id"], "kind": e.get("kind"), "label": e.get("label", ""), "url": e.get("url"),
                            "src": src, "sid": sid, "started": now, "private": bool(e.get("private"))}
            # a new browser step starts without the previous step's screenshot
        elif ev == "end":
            r = RUN.pop(e.get("id"), None)
            if r is None:
                return
            LOG.append({"kind": r["kind"], "label": r["label"], "url": r.get("url"), "ok": bool(e.get("ok", True)),
                        "ms": int(e.get("ms") or int((now - r["started"]) * 1000)), "out": e.get("out") or [],
                        "code": e.get("code"), "shot": bool(e.get("shot")), "src": src, "at": now})
            del LOG[:-MAXLOG]
            TURNS[sid] = (now, src)
        else:
            return
        CUR["src"] = src
        CUR["t"] = now


def set_shot(id_, data):
    with LOCK:
        with open(SHOT + ".tmp", "wb") as f:
            f.write(data)
        os.replace(SHOT + ".tmp", SHOT)
        SHOTV["v"] += 1
        SHOTV["id"] = id_


def view():
    now = time.time()
    with LOCK:
        for k in [k for k, r in RUN.items() if now - r["started"] > TOOL_TTL]:
            RUN.pop(k, None)
        for k in [k for k, (t, _) in TURNS.items() if now - t > TURN_TTL]:
            TURNS.pop(k, None)
        running = sorted(RUN.values(), key=lambda r: r["started"])
        busy = bool(RUN) or bool(TURNS)
        src = CUR["src"]
        if running:
            src = running[-1]["src"]
        elif TURNS:
            src = max(TURNS.values())[1]
        show = busy or (CUR["t"] and now - CUR["t"] < _linger(src))
        if not show:
            return {"on": False}
        last = LOG[-1] if LOG else None
        out = {
            "on": True,
            "src": "cron" if src == "cron" else "chat",
            "busy": busy,
            "run": [{"kind": r["kind"], "label": r["label"], "url": r.get("url"), "started": r["started"]}
                    for r in running[-2:]],
            "log": [{"kind": l["kind"], "label": l["label"], "ok": l["ok"]} for l in LOG[-4:]],
            "last": ({"kind": last["kind"], "label": last["label"], "ok": last["ok"], "out": last["out"],
                      "code": last["code"], "url": last["url"]} if last else None),
            "shot": SHOTV["v"] if (SHOTV["v"] and (last and last.get("shot") or any(r["kind"] == "browser" for r in running))) else 0,
        }
        return out
