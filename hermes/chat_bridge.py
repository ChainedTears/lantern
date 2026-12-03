#!/usr/bin/env python3
"""hermes/chat_bridge.py — answers the TV keyboard station.  Runs on the Pi 5, always on.

Keeps an ssh connection to the Pi 4 open (`chatctl.py listen`). For every question typed on
the keyboard it builds a prompt (the question, recent conversation, the card catalogue and
its limits), runs Hermes once with ASK_CMD, takes the JSON reply out of Hermes's answer,
checks it with cards.py, and sends it to the TV with `chatctl.py reply`. If the reply breaks
the format it asks Hermes once more with the exact errors; if that fails too, the text goes
to the TV as a plain answer so the screen never waits forever.

Setup (once):
    mkdir -p ~/wallpanel-push
    scp -i ~/.ssh/wallpanel_ed25519 arthur@10.0.0.180:'wallpanel/hermes/chat_bridge.py wallpanel/tv/cards.py wallpanel/tv/data/CARDS.md' ~/wallpanel-push/
Run:
    ASK_CMD='<your one-shot command; {prompt} is replaced by the prompt file path>' python3 ~/wallpanel-push/chat_bridge.py
Example ASK_CMD shapes (use whatever Hermes really accepts):
    hermes chat -q "$(cat {prompt})"
    hermes -p {prompt}
Stdlib only, plus cards.py next to this file.
"""
import json, os, re, shlex, subprocess, sys, tempfile, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cards

HOSTS = os.environ.get("BRIDGE_HOSTS", "rpi4.local 10.0.0.180").split()
KEY = os.path.expanduser(os.environ.get("BRIDGE_KEY", "~/.ssh/wallpanel_ed25519"))
SSH = ["ssh", "-i", KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-o", "ServerAliveInterval=20",
       "-o", "StrictHostKeyChecking=accept-new"] + shlex.split(os.environ.get("BRIDGE_SSH_OPTS", ""))
ASK_CMD = os.environ.get("ASK_CMD", "")
CARDS_MD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CARDS.md")

def guide():
    try:
        return open(CARDS_MD).read()
    except OSError:
        return "Card types: " + ", ".join(f"{k}({', '.join(v)})" for k, v in cards.TYPES.items())

def prompt_for(q, errors=None):
    hist = "\n".join(f"{h['role']}: {h['text']}" for h in q.get("history", [])) or "(none)"
    p = f"""Arthur typed this on the keyboard in his room; your answer appears on the TV wall board.
Answer as yourself (Hermes), using what you know about him, his calendar, school and plans.

Recent conversation:
{hist}

Arthur: {q['text']}

Reply with ONLY a JSON object, no prose before or after it:
{{"say": "<one or two short sentences, max 200 characters>", "cards": [<0 to 3 cards>]}}
Pick the cards that make the answer clearest on a TV seen from across the room (a chart for
numbers over time, steps for a plan, a table for comparisons, a countdown for a deadline...).
Use none when a sentence is enough. All times 24-hour. Card catalogue and limits:

{guide()}"""
    if errors:
        p += "\n\nYour previous reply was refused by the TV. Fix exactly these problems:\n- " + "\n- ".join(errors)
    return p

def ask(prompt):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(prompt)
        path = f.name
    try:
        cmd = ASK_CMD.replace("{prompt}", shlex.quote(path))
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=110)
        return r.stdout
    finally:
        os.unlink(path)

def extract(text):
    """The first JSON object in Hermes's answer (it may wrap it in prose or a code fence)."""
    for m in re.finditer(r"\{", text):
        depth = 0
        for j in range(m.start(), len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                try:
                    return json.loads(text[m.start():j + 1])
                except ValueError:
                    break
    return None

def send(host, qid, reply):
    r = subprocess.run(SSH + [f"arthur@{host}", f"python3 wallpanel/tv/chatctl.py reply {qid} -"],
                       input=json.dumps(reply), capture_output=True, text=True, timeout=30)
    print(f"[{qid}] ->", (r.stdout or r.stderr).strip(), flush=True)

def handle(host, q):
    t0 = time.time()
    out = ask(prompt_for(q))
    rep = extract(out)
    errs = cards.validate(rep) if rep is not None else ["the answer contained no JSON object"]
    if errs:
        out = ask(prompt_for(q, errs))
        rep = extract(out)
        errs = cards.validate(rep) if rep is not None else ["no JSON object"]
    if errs:                                   # last resort: plain text so the TV isn't left waiting
        text = re.sub(r"\s+", " ", (rep or {}).get("say") or out or "I couldn't answer that just now.").strip()
        rep = {"say": text[:197] + "..." if len(text) > 200 else text, "cards": []}
    send(host, q["id"], rep)
    print(f"[{q['id']}] answered in {time.time() - t0:.1f}s", flush=True)

def main():
    if not ASK_CMD:
        sys.exit("set ASK_CMD to the command that runs Hermes once on a prompt file ({prompt})")
    while True:
        for host in HOSTS:
            print("listening on", host, flush=True)
            p = subprocess.Popen(SSH + [f"arthur@{host}", "python3 wallpanel/tv/chatctl.py listen"],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            for line in p.stdout:
                try:
                    q = json.loads(line)
                except ValueError:
                    continue
                print(f"[{q['id']}] {q['text']}", flush=True)
                threading.Thread(target=handle, args=(host, q), daemon=True).start()
            p.wait()
            time.sleep(3)                      # connection dropped: try the next address

if __name__ == "__main__":
    main()
