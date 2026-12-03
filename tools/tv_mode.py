#!/usr/bin/env python3
"""tools/tv_mode.py — put the TV on its largest mode (4K), at the best refresh it offers there.

Run by wallpanel-tv.service (ExecStartPost) once cage is up. Arthur wants 4K (3840x2160@30 on
this Vizio input) rather than the 2560x1440@60 this used to pick (changed 2026-11-23). The board
no longer animates continuously, so 30 Hz costs nothing visible. If the TV later offers 4K60
(Full UHD Color on its input), this picks that.
"""
import json, os, subprocess, sys, time

ENV = dict(os.environ, XDG_RUNTIME_DIR="/run/wallpanel-tv", WAYLAND_DISPLAY="wayland-0")

for _ in range(40):                                   # cage needs a moment to create its socket
    if os.path.exists("/run/wallpanel-tv/wayland-0"):
        break
    time.sleep(0.5)
time.sleep(1)

outs = json.loads(subprocess.run(["wlr-randr", "--json"], env=ENV, capture_output=True,
                                 text=True, check=True).stdout)
for o in outs:
    if not o.get("enabled"):
        continue
    modes = o["modes"]
    if not modes:
        continue
    # 16:9 first: the TV also lists 4096x2160 (cinema 4K), which it would scale or crop
    best = max(modes, key=lambda m: (m["width"] * 9 == m["height"] * 16, m["width"] * m["height"], m["refresh"]))
    cur = next((m for m in o["modes"] if m.get("current")), None)
    if cur and (cur["width"], cur["height"], round(cur["refresh"], 2)) == (best["width"], best["height"], round(best["refresh"], 2)):
        print(o["name"], "already at", best)
        continue
    mode = f'{best["width"]}x{best["height"]}@{best["refresh"]:.3f}Hz'
    subprocess.run(["wlr-randr", "--output", o["name"], "--mode", mode], env=ENV, check=True)
    print(o["name"], "->", mode)
