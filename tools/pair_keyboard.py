#!/usr/bin/env python3
"""tools/pair_keyboard.py — pair the Keychron with the Pi once.  Run with sudo.

Put the keyboard in pairing mode first: switch it to Bluetooth, then hold Fn+1 (or Fn+2 /
Fn+3, whichever slot you want for the Pi) for about 4 seconds until the light blinks fast.

This drives bluetoothctl: scans for a device whose name contains NAME (default "Keychron"),
pairs it (if the keyboard asks for a passkey, it prints the digits: type them on the Keychron
and press Enter), marks it trusted so it reconnects by itself, and connects.

    sudo python3 ~/wallpanel/tools/pair_keyboard.py [NAME]
"""
import os, re, select, subprocess, sys, time

NAME = (sys.argv[1] if len(sys.argv) > 1 else "Keychron").lower()
DEV = re.compile(r"Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2}) (.+)")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")

bt = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT, text=True, bufsize=1)

def send(cmd):
    bt.stdin.write(cmd + "\n")
    bt.stdin.flush()

def lines(timeout):
    """Yield bluetoothctl output lines for up to `timeout` seconds."""
    end = time.time() + timeout
    buf = ""
    while time.time() < end:
        r, _, _ = select.select([bt.stdout], [], [], 0.3)
        if not r:
            continue
        chunk = os.read(bt.stdout.fileno(), 4096).decode(errors="replace")
        if not chunk:
            return
        buf += ANSI.sub("", chunk)
        *done, buf = re.split(r"[\r\n]+", buf)
        for l in done:
            if l.strip():
                yield l.strip()
        if buf.strip() and ("passkey" in buf.lower() or "(yes/no)" in buf.lower()):
            yield buf.strip()
            buf = ""

def wait_for(patterns, timeout, show=False):
    for l in lines(timeout):
        if show:
            print("  " + l)
        for p in patterns:
            if re.search(p, l, re.I):
                return l
    return None

send("power on")
send("agent KeyboardDisplay")
send("default-agent")
send("pairable on")
print(f"Scanning for a device named like '{NAME}' (keyboard in pairing mode?) ...")
send("scan on")
mac, name = None, None
for l in lines(45):
    m = DEV.search(l)
    if m and NAME in m.group(2).lower():
        mac, name = m.group(1), m.group(2).strip()
        break
send("scan off")
if not mac:
    sys.exit("No keyboard found. Put it in pairing mode (hold Fn+1 for ~4 s) and run this again.")
print(f"Found {name} ({mac}). Pairing ...")
send(f"pair {mac}")
while True:
    l = wait_for([r"passkey", r"Pairing successful", r"Failed to pair", r"AlreadyExists",
                  r"\(yes/no\)", r"org\.bluez\.Error"], 60)
    if not l:
        sys.exit("Pairing timed out. Put the keyboard back in pairing mode and run this again.")
    if "(yes/no)" in l.lower():
        send("yes")
        continue
    if "passkey" in l.lower():
        code = re.findall(r"\d{4,6}", l)
        if code:
            print(f"\n   Type  {code[-1]}  on the Keychron, then press Enter.\n")
        continue
    if "successful" in l.lower() or "alreadyexists" in l.lower():
        break
    sys.exit("Pairing failed: " + l)
send(f"trust {mac}")
wait_for([r"trust succeeded", r"Trusted: yes"], 10)
send(f"connect {mac}")
ok = wait_for([r"Connection successful", r"Connected: yes"], 20)
send("quit")
print(f"{name} is paired and trusted" + (" and connected." if ok else "; it will connect when you press a key."))
print("From now on, pressing any key on it reconnects it to the Pi.")
