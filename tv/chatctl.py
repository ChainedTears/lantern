#!/usr/bin/env python3
"""tv/chatctl.py — how Hermes talks to the keyboard station.  Runs on the Pi 4, over ssh.

    chatctl.py listen              stream questions as JSON lines, one per question, forever
    chatctl.py next [SECONDS]      wait for one question (default 25 s); prints it, exit 1 if none
    chatctl.py reply ID [FILE|-]   answer question ID with a reply JSON (from FILE or stdin)
    chatctl.py check [FILE|-]      validate a reply without sending it
    chatctl.py cards               print the card types and their fields

A question looks like
    {"id": 7, "text": "what should I do first tonight?", "at": "...", "history": [...]}
and a reply like
    {"say": "Email Ms. Lee first.", "cards": [{"type": "steps", "items": [...]}]}
(format and examples: ~/wallpanel/tv/data/CARDS.md). A reply that breaks the format is
refused with a list of what to fix (exit 1); nothing reaches the TV until it is right.

From the Pi 5:
    ssh -i ~/.ssh/wallpanel_ed25519 arthur@<pi4> python3 wallpanel/tv/chatctl.py listen
"""
import json, os, sys, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cards

API = os.environ.get("WALL_API", "http://127.0.0.1:8100")

def get_next(wait):
    try:
        with urllib.request.urlopen(f"{API}/api/chat/next?wait={wait}", timeout=wait + 10) as r:
            return json.load(r) if r.status == 200 else None
    except urllib.error.HTTPError:
        return None

def read(arg):
    raw = sys.stdin.read() if arg in (None, "-") else open(arg).read()
    return json.loads(raw)

def main(a):
    cmd = a[1] if len(a) > 1 else ""
    if cmd == "listen":
        while True:
            q = get_next(25)
            if q:
                print(json.dumps(q), flush=True)
    elif cmd == "next":
        q = get_next(float(a[2]) if len(a) > 2 else 25)
        if not q:
            return 1
        print(json.dumps(q))
    elif cmd in ("reply", "check"):
        args = a[2:]
        qid = int(args.pop(0)) if cmd == "reply" else None
        try:
            rep = read(args[0] if args else None)
        except Exception as e:
            print("not JSON:", e, file=sys.stderr)
            return 1
        errs = cards.validate(rep)
        if errs:
            print("reply refused, fix:\n  " + "\n  ".join(errs), file=sys.stderr)
            return 1
        if cmd == "check":
            print("ok")
            return 0
        req = urllib.request.Request(f"{API}/api/chat/reply", data=json.dumps({"for": qid, "reply": rep}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                print("shown on the TV")
        except urllib.error.HTTPError as e:
            print(f"no question {qid} waiting (it may have timed out)", file=sys.stderr)
            return 1
    elif cmd == "cards":
        for name, spec in cards.TYPES.items():
            print(f"{name:11} {', '.join(spec)}")
    else:
        print(__doc__)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
