#!/usr/bin/env python3
"""tv/blink.py — Blink motion, one JSON line a minute.  Started and restarted by tv/extras.py.

Runs in ~/wallpanel/.venv-blink (blinkpy). Uses the tokens tools/blink_login.py saved and keeps
them fresh. Each line:
    {"at": "...", "cameras": [{"name", "armed", "motion", "last", "battery", "temp"}]}
"last" is the newest motion clip (Blink only records while the system is armed).
Exit 2 means Blink wants a new login: run tools/blink_login.py.
"""
import asyncio, datetime, json, os, sys, time
from aiohttp import ClientSession
from blinkpy.auth import Auth, BlinkTwoFARequiredError
from blinkpy.blinkpy import Blink

AUTH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "blink_auth.json")
EVERY = 60          # Blink throttles hard polling; a minute is the usual floor

def save(auth):
    data = dict(auth.login_attributes)
    data.pop("password", None)
    tmp = AUTH + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    st = os.stat(AUTH)                       # keep it owned by whoever signed in, so a new login can overwrite it
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, AUTH)

async def main():
    async with ClientSession() as session:
        blink = Blink(session=session, motion_interval=2)
        blink.auth = Auth(json.load(open(AUTH)), no_prompt=True, session=session)
        try:
            if not await blink.start():
                return 2
        except BlinkTwoFARequiredError:
            return 2
        token = None
        hs = blink.homescreen or {}
        for k in ("networks", "owls", "hawks", "cameras"):          # once, to the journal: what Blink reports
            for x in hs.get(k) or []:
                print("blink:", k, {kk: x.get(kk) for kk in ("name", "type", "enabled", "armed", "status")},
                      file=sys.stderr, flush=True)
        while True:
            await blink.refresh(force=True)
            hs = blink.homescreen or hs
            # the newest clip per camera, straight from the clip list (works for Minis too)
            newest = {}
            try:
                for v in await blink.get_videos_metadata(since=time.strftime("%Y/%m/%d %H:%M:%S", time.localtime(time.time() - 7200)), stop=2) or []:
                    n, t = v.get("device_name"), v.get("created_at")
                    if n and t and (n not in newest or t > newest[n]):
                        newest[n] = t
            except Exception as e:
                print("blink: clips:", e, file=sys.stderr, flush=True)
            armed = {x.get("id"): x.get("armed") for x in hs.get("networks") or []}
            if blink.auth.refresh_token != token:          # tokens rotate: keep the newest on disk
                token = blink.auth.refresh_token
                save(blink.auth)
            cams = []
            for name, c in blink.cameras.items():
                a = c.attributes
                arm = armed.get(c.sync.network_id, c.sync.arm)
                cams.append({"name": name, "armed": bool(arm), "motion": bool(c.motion_detected),
                             "last": newest.get(name) or a.get("last_record"), "battery": a.get("battery"),
                             "temp": a.get("temperature_c")})
            print(json.dumps({"at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                              "cameras": cams}), flush=True)
            await asyncio.sleep(EVERY)

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
