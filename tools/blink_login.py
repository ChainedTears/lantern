#!/usr/bin/env python3
"""tools/blink_login.py — sign in to Blink once, so the wall panel can watch for motion.

Run it yourself on the Pi (it asks for your Blink email, password and the 2FA code Blink sends):
    ~/wallpanel/.venv-blink/bin/python ~/wallpanel/tools/blink_login.py

Only the access and refresh tokens are kept (state/blink_auth.json, readable by you and root
only); the password is never written anywhere. Run it again if the board says Blink needs a login.
"""
import asyncio, getpass, json, os, sys
from aiohttp import ClientSession
from blinkpy.auth import Auth, BlinkTwoFARequiredError
from blinkpy.blinkpy import Blink

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "blink_auth.json")

def watch_signin(session):
    """Print where Blink says it sent the 2FA code (from its sign-in reply; no secrets in it)."""
    post = session.post
    async def wrapped(url, *a, **k):
        r = await post(url, *a, **k)
        if "signin" in str(url) and r.status in (202, 412):
            try:
                body = json.loads(await r.text())
            except ValueError:
                body = {}
            keep = {k: v for k, v in body.items() if k not in ("csrf-token", "token")}
            print(f"Blink asked for a code (HTTP {r.status}): {json.dumps(keep)}")
        return r
    session.post = wrapped

async def main():
    email = input("Blink email: ").strip()
    password = getpass.getpass("Blink password (not shown): ")
    async with ClientSession() as session:
        watch_signin(session)
        blink = Blink(session=session)
        blink.auth = Auth({"username": email, "password": password}, no_prompt=True, session=session)
        try:
            ok = await blink.start()
        except BlinkTwoFARequiredError:
            print("Blink sends the code by text or email, or shows it in the Blink app; it can take a minute.")
            ok = await blink.send_2fa_code(input("Code from Blink: ").strip())
        if not ok:
            sys.exit("Blink refused the login. Check the email and password and try again.")
        data = dict(blink.auth.login_attributes)
        data.pop("password", None)
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        fd = os.open(OUT + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(OUT + ".tmp", OUT)      # replaces it even if the poller (root) wrote the last copy
        print("Signed in. Cameras:")
        for name, cam in blink.cameras.items():
            print(f"  {name}  ({cam.product_type}, {'armed' if cam.sync.arm else 'disarmed'})")
        print("The board picks this up within a minute.")

asyncio.run(main())
