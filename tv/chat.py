"""tv/chat.py — the conversation shown on the TV when the keyboard is in use.

State lives here (inside server.py) and goes to the board page in every snapshot; CHANGED is
notified on every edit so the SSE stream sends keystrokes immediately instead of polling.

Events come from tv/keyboard.py (POST /api/chat): connected, disconnected, draft, send, close.
Sent lines wait for Hermes: a bridge takes them with GET /api/chat/next (long poll) and
answers with POST /api/chat/reply {"for": id, "reply": {...}}. A line nobody answers within
REPLY_TIMEOUT seconds is marked unanswered so the TV doesn't spin forever.
The last MAX_LOG messages persist in state/chat/log.json across restarts.
"""
import json, os, threading, time

ROOT = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(os.path.dirname(ROOT), "state", "chat")
LOG = os.path.join(DIR, "log.json")
MAX_LOG, SHOWN, REPLY_TIMEOUT = 50, 8, 120

CHANGED = threading.Condition()
LOCK = threading.Lock()
S = {"open": False, "keyboard": None, "draft": {"text": "", "cursor": 0}, "messages": [], "seq": 0}

def _load():
    try:
        d = json.load(open(LOG))
        S["messages"], S["seq"] = d.get("messages", [])[-MAX_LOG:], d.get("seq", 0)
    except Exception:
        pass
_load()

def _save():
    os.makedirs(DIR, exist_ok=True)
    tmp = LOG + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"messages": S["messages"][-MAX_LOG:], "seq": S["seq"]}, f)
    os.replace(tmp, LOG)

def _changed():
    with CHANGED:
        CHANGED.notify_all()

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")

def event(e):
    """An event from the keyboard service. Returns the new view."""
    t = e.get("type")
    with LOCK:
        if t == "connected":
            S["keyboard"], S["open"] = e.get("name") or "keyboard", True
        elif t == "disconnected":
            S["keyboard"], S["open"] = None, False
            S["draft"] = {"text": "", "cursor": 0}
        elif t == "draft":
            text = str(e.get("text", ""))[:500]
            S["draft"] = {"text": text, "cursor": max(0, min(len(text), int(e.get("cursor", len(text)))))}
            S["open"] = True
        elif t == "send" and str(e.get("text", "")).strip():
            S["seq"] += 1
            uid = S["seq"]
            S["seq"] += 1
            S["messages"] += [{"id": uid, "role": "user", "text": str(e["text"]).strip()[:500], "at": _now()},
                              {"id": S["seq"], "role": "hermes", "for": uid, "status": "waiting",
                               "at": _now(), "since": time.time()}]
            S["messages"] = S["messages"][-MAX_LOG:]
            S["draft"], S["open"] = {"text": "", "cursor": 0}, True
            _save()
        elif t == "close":
            S["open"] = False
        elif t == "perf":                       # frame rate the page measured during a transition
            print(f"perf: {e.get('what')} {e.get('fps')} fps, worst frame {e.get('worst')} ms", flush=True)
            return {"ok": True}
        else:
            return None
    _changed()
    return view()

def _expire():
    for m in S["messages"]:
        if m.get("status") == "waiting" and time.time() - m.get("since", 0) > REPLY_TIMEOUT:
            m["status"] = "timeout"

def view():
    """What the TV needs: open/closed, keyboard, the draft and the last few messages."""
    with LOCK:
        _expire()
        msgs = [{k: v for k, v in m.items() if k != "since"} for m in S["messages"][-SHOWN:]]
        return {"open": S["open"], "keyboard": S["keyboard"], "draft": dict(S["draft"]), "messages": msgs,
                "waiting": any(m.get("status") == "waiting" for m in msgs)}

# ---- the Hermes side --------------------------------------------------------

def next_question(wait=25):
    """Long poll for the oldest question nobody has taken yet; marks it taken."""
    end = time.time() + wait
    while True:
        with LOCK:
            _expire()
            for m in S["messages"]:
                if m["role"] == "hermes" and m.get("status") == "waiting" and not m.get("taken"):
                    m["taken"] = True
                    q = next(x for x in S["messages"] if x["id"] == m["for"])
                    history = [{"role": x["role"], "text": x.get("text") or (x.get("reply") or {}).get("say", "")}
                               for x in S["messages"] if x["id"] < q["id"] and x.get("status") != "timeout"][-6:]
                    return {"id": q["id"], "text": q["text"], "at": q["at"], "history": history}
        left = end - time.time()
        if left <= 0:
            return None
        with CHANGED:
            CHANGED.wait(min(left, 5))

def reply(for_id, rep):
    """Hermes's answer to question for_id: {"say": "...", "cards": [...]}."""
    with LOCK:
        m = next((x for x in S["messages"] if x["role"] == "hermes" and x.get("for") == for_id), None)
        if not m:
            return False
        m.update({"status": "done", "reply": rep, "at": _now()})
        m.pop("taken", None)
        _save()
    _changed()
    return True
