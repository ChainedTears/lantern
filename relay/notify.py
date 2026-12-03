#!/data/data/com.termux/files/usr/bin/python3
"""notify.py — run this inside Termux on the phone.

Every 45 s it reads the notification shade with termux-api and POSTs anything new from
the allowed apps to Hermes. First run marks "now" as the baseline, so it does not
replay your whole history.

Setup (one time, in Termux):
    pkg update && pkg install -y python termux-api
    mkdir -p ~/.config && nano ~/.board_notify.conf   # two lines: URL and TOKEN
    python ~/notify.py

In Android: Settings -> Notifications -> Device & app notifications -> allow Termux:API.
Also give Termux "unrestricted" battery use and keep `termux-wake-lock` on.
"""
import json, os, subprocess, sys, time, urllib.request

CONF = os.path.expanduser("~/.board_notify.conf")
STATE = os.path.expanduser("~/.board_notify_state.json")
ALLOW = {
    "com.google.android.apps.messaging": "Messages",
    "com.discord": "Discord",
    "com.instagram.android": "Instagram",
    "com.whatsapp": "WhatsApp",
    "org.telegram.messenger": "Telegram",
    "com.snapchat.android": "Snapchat",
    "com.zhiliaoapp.musically": "TikTok",
}

def conf():
    url = token = None
    for line in open(CONF):
        line = line.strip()
        if line.startswith("URL="):
            url = line.split("=", 1)[1].strip()
        elif line.startswith("TOKEN="):
            token = line.split("=", 1)[1].strip()
    if not url or not token:
        sys.exit("~/.board_notify.conf needs URL= and TOKEN=")
    return url, token

def pt_of(n):
    """Post time as epoch seconds. termux-notification-list gives "when": "YYYY-MM-DD HH:MM:SS"."""
    if n.get("postTime"):
        return n["postTime"]
    w = n.get("when")
    if isinstance(w, (int, float)):
        return w
    try:
        return int(time.mktime(time.strptime(str(w), "%Y-%m-%d %H:%M:%S")))
    except Exception:
        return 0

def shade():
    out = subprocess.run(["termux-notification-list"], capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("termux-notification-list failed: " + out.stderr.strip())
    try:
        return json.loads(out.stdout or "[]")
    except Exception:
        return []

def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}

def save_state(s):
    json.dump(s, open(STATE, "w"))

def post(url, token, item):
    body = json.dumps(item).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Board-Token": token})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status

def sent_sms(url, token):
    """Post newly sent SMS so the board can see that he answered."""
    try:
        out = subprocess.run(["termux-sms-list", "-t", "sent", "-l", "10"],
                             capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            return
        msgs = json.loads(out.stdout or "[]")
    except Exception:
        return
    if not isinstance(msgs, list):          # no SMS permission / no SIM -> error object
        return
    for m in msgs[-3:]:
        ts = m.get("received", "") or ""
        if ts <= load_state().get("__sms_sent", ""):
            continue
        try:
            post(url, token, {"package": "com.google.android.apps.messaging",
                              "app": "Messages", "kind": "sent",
                              "title": m.get("number", "") or "sent",
                              "text": (m.get("body", "") or "")[:200],
                              "posted_at": ts})
            st = load_state(); st["__sms_sent"] = ts; save_state(st)
        except Exception:
            pass

def main():
    url, token = conf()
    state = load_state()
    live = {}                     # key -> (package, title) currently on the shade
    first = not state
    if first:                                   # baseline: ignore everything already there
        for n in shade():
            pkg = n.get("packageName")
            if pkg:
                state[pkg] = pt_of(n)
        save_state(state)
        print("baseline set; logging new notifications only", flush=True)
    while True:
        try:
            seen_now = {}
            base = dict(state)        # compare against the state at the start of this pass
            for n in shade():
                pkg = n.get("packageName")
                if pkg not in ALLOW:
                    continue
                pt = pt_of(n)
                # Record what is still on the shade BEFORE skipping ones already sent: skipping first
                # made every sent notification look "gone" on the next pass, so all of them were
                # marked resolved ~45-90 s after arriving, read or not (fixed 2026-11-23).
                seen_now[(pkg, (n.get("title") or "")[:60])] = True
                if pt <= base.get(pkg, 0):
                    continue
                item = {"package": pkg, "app": ALLOW[pkg],
                        "title": n.get("title", "") or "",
                        "text": n.get("content", "") or "",
                        "posted_at": time.strftime("%Y-%m-%dT%H:%M:%S%z",
                                                   time.localtime(pt / 1000 if pt > 1e11 else pt))}
                try:
                    if post(url, token, item) in (200, 202):
                        state[pkg] = max(state.get(pkg, 0), pt)
                        save_state(state)
                except Exception as e:
                    print("post failed:", e, flush=True)
            # anything we posted earlier that is gone now was replied to or dismissed
            for key in list(live):
                if key not in seen_now:
                    pkg, title = key
                    try:
                        post(url.replace("/hook", "/resolved"), token,
                             {"package": pkg, "title": title})
                    except Exception as e:
                        print("resolve failed:", e, flush=True)
                    live.pop(key, None)
            for key in seen_now:
                live.setdefault(key, True)
            sent_sms(url, token)
        except Exception as e:
            print("loop error:", e, flush=True)
        time.sleep(45)

if __name__ == "__main__":
    main()
