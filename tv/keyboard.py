#!/usr/bin/env python3
"""tv/keyboard.py — the keyboard station: a Bluetooth keyboard types straight onto the TV.

Runs as wallpanel-keyboard.service. Only Bluetooth keyboards are taken: a keyboard plugged in
by USB is left alone, so it always reaches the console for fixing the Pi by hand.
When a keyboard appears (pressing a key on the sleeping
Keychron makes it reconnect), it is grabbed exclusively, the TV is woken and switched to the
board, and chat mode opens. Everything typed is edited here and sent to tv/server.py, which
shows it live on the TV over SSE; Enter sends the line to Hermes.

Keys: letters/numbers/punctuation (US layout), Backspace (Ctrl: word), Delete, Left/Right
(Ctrl: word), Home/End, Up (recall the last message when the line is empty), Ctrl+U (clear),
Enter (send), Esc (close chat; typing opens it again).

    python3 keyboard.py              run (as the service does)
    python3 keyboard.py --list       show input devices and which one would be used
"""
import fcntl, json, os, select, struct, subprocess, sys, threading, time, urllib.request

API = "http://127.0.0.1:8100"
DIRECTOR = ["/usr/bin/python3", os.path.join(os.path.dirname(os.path.abspath(__file__)), "director.py")]
EVIOCGRAB = 0x40044590
FMT = "llHHi"
SIZE = struct.calcsize(FMT)
EV_KEY = 1
MAX_LEN = 500
NOT_KEYBOARDS = ("ADS7846", "vc4-hdmi")          # the panel's touchscreen, HDMI CEC remotes

# US layout: code -> (plain, shifted)
KEYS = {2: "1!", 3: "2@", 4: "3#", 5: "4$", 6: "5%", 7: "6^", 8: "7&", 9: "8*", 10: "9(", 11: "0)",
        12: "-_", 13: "=+", 16: "qQ", 17: "wW", 18: "eE", 19: "rR", 20: "tT", 21: "yY", 22: "uU",
        23: "iI", 24: "oO", 25: "pP", 26: "[{", 27: "]}", 30: "aA", 31: "sS", 32: "dD", 33: "fF",
        34: "gG", 35: "hH", 36: "jJ", 37: "kK", 38: "lL", 39: ";:", 40: "'\"", 41: "`~", 43: "\\|",
        44: "zZ", 45: "xX", 46: "cC", 47: "vV", 48: "bB", 49: "nN", 50: "mM", 51: ",<", 52: ".>",
        53: "/?", 57: "  "}
SHIFT, CTRL, CAPS = {42, 54}, {29, 97}, 58
ESC, BACKSPACE, ENTER, KP_ENTER, DELETE = 1, 14, 28, 96, 111
LEFT, RIGHT, UP, HOME, END = 105, 106, 103, 102, 107
KEY_U = 22

def post(body):
    try:
        req = urllib.request.Request(API + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=2) as r:
            return json.load(r)
    except Exception as e:
        print("server:", e, flush=True)
        return None

def keyboards():
    """[(event node, name)] for Bluetooth input devices that look like real keyboards."""
    out = []
    for block in open("/proc/bus/input/devices").read().split("\n\n"):
        name = next((l.split("=", 1)[1].strip('"') for l in block.splitlines() if l.startswith("N: Name=")), "")
        handlers = next((l for l in block.splitlines() if l.startswith("H: Handlers=")), "")
        ev = next((t for t in handlers.split() if t.startswith("event")), None)
        bus = next((l for l in block.splitlines() if l.startswith("I: Bus=")), "")
        if not bus.startswith("I: Bus=0005"):            # 0005 = Bluetooth; USB keyboards stay with the console
            continue
        if ev and "kbd" in handlers.split() and not name.startswith(NOT_KEYBOARDS):
            keybits = next((l.split("=", 1)[1] for l in block.splitlines() if l.startswith("B: KEY=")), "")
            words = keybits.split()
            # KEY_A (30) is bit 30 of the last word: real keyboards have letters, media remotes don't
            if words and int(words[-1], 16) & (1 << 30):
                out.append(("/dev/input/" + ev, name))
    return out

def wake_tv():
    """Typing should never land on a dark TV or on the claude.ai brief page."""
    try:
        with urllib.request.urlopen(API + "/api/state", timeout=2) as r:
            s = json.load(r)
        if s.get("power") == "off":
            subprocess.run(DIRECTOR + ["tv", "on"], timeout=90, capture_output=True)
        elif s.get("view") == "brief":
            subprocess.run(DIRECTOR + ["view", "board"], timeout=90, capture_output=True)
    except Exception as e:
        print("wake:", e, flush=True)

class Line:
    def __init__(self):
        self.text, self.cur, self.last = "", 0, ""

    def key(self, code, shift, ctrl):
        """Apply one key press; returns 'send', 'close', 'changed' or None."""
        t, c = self.text, self.cur
        if code in (ENTER, KP_ENTER):
            return "send" if t.strip() else None
        if code == ESC:
            return "close"
        if ctrl and code == KEY_U:
            self.text, self.cur = "", 0
        elif code == BACKSPACE and c:
            n = c - self._word_left(c) if ctrl else 1
            self.text, self.cur = t[:c - n] + t[c:], c - n
        elif code == DELETE and c < len(t):
            self.text = t[:c] + t[c + 1:]
        elif code == LEFT:
            self.cur = self._word_left(c) if ctrl else max(0, c - 1)
        elif code == RIGHT:
            self.cur = self._word_right(c) if ctrl else min(len(t), c + 1)
        elif code == HOME:
            self.cur = 0
        elif code == END:
            self.cur = len(t)
        elif code == UP and not t and self.last:
            self.text, self.cur = self.last, len(self.last)
        elif code in KEYS and not ctrl and len(t) < MAX_LEN:
            ch = KEYS[code][1 if shift else 0]
            self.text, self.cur = t[:c] + ch + t[c:], c + 1
        else:
            return None
        return "changed"

    def _word_left(self, c):
        t = self.text
        while c and t[c - 1] == " ":
            c -= 1
        while c and t[c - 1] != " ":
            c -= 1
        return c

    def _word_right(self, c):
        t, n = self.text, len(self.text)
        while c < n and t[c] == " ":
            c += 1
        while c < n and t[c] != " ":
            c += 1
        return c

def run():
    line = Line()
    devs = {}                                   # fd -> (path, name)
    held, caps = set(), False
    while True:
        # pick up newly connected keyboards
        open_paths = {p for p, _ in devs.values()}
        for path, name in keyboards():
            if path in open_paths:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                fcntl.ioctl(fd, EVIOCGRAB, 1)
            except OSError as e:
                print("open", path, e, flush=True)
                continue
            devs[fd] = (path, name)
            print("connected:", name, path, flush=True)
            post({"type": "connected", "name": name})
            threading.Thread(target=wake_tv, daemon=True).start()
        if not devs:
            time.sleep(1)
            continue
        ready, _, _ = select.select(list(devs), [], [], 1.0)
        for fd in ready:
            try:
                data = os.read(fd, SIZE * 64)
            except OSError:
                data = b""
            if not data:                        # keyboard went to sleep / disconnected
                path, name = devs.pop(fd)
                os.close(fd)
                held.clear()
                print("disconnected:", name, flush=True)
                if not devs:
                    post({"type": "disconnected", "name": name})
                continue
            for i in range(0, len(data) - SIZE + 1, SIZE):
                _, _, typ, code, val = struct.unpack(FMT, data[i:i + SIZE])
                if typ != EV_KEY:
                    continue
                if val == 0:
                    held.discard(code)
                    continue
                if val == 1:
                    held.add(code)
                    if code == CAPS:
                        caps = not caps
                        continue
                shift = bool(held & SHIFT)
                if code in KEYS and KEYS[code][0].isalpha() and caps:
                    shift = not shift
                what = line.key(code, shift, bool(held & CTRL))
                if what == "changed":
                    post({"type": "draft", "text": line.text, "cursor": line.cur})
                elif what == "send":
                    text = line.text.strip()
                    line.last, line.text, line.cur = text, "", 0
                    post({"type": "send", "text": text})
                elif what == "close":
                    post({"type": "close"})

if __name__ == "__main__":
    if "--list" in sys.argv:
        found = keyboards()
        print(open("/proc/bus/input/devices").read().count("N: Name="), "input devices;",
              "keyboards:", found or "none")
        sys.exit(0)
    run()
