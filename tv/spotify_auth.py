#!/usr/bin/env python3
"""spotify_auth.py — one-time Spotify login for the TV board's "now playing" line.

Before running: create an app at https://developer.spotify.com/dashboard (any name), add the
redirect URI  http://127.0.0.1:8888/callback  under its settings, and select "Web API".

    python3 ~/wallpanel/tv/spotify_auth.py

It asks for the app's Client ID and Client Secret, prints a link to open on any computer,
and after you approve, your browser lands on a 127.0.0.1 page that fails to load. That is
expected: copy the whole address from the address bar and paste it here. The refresh token
is saved to ~/wallpanel/state/spotify.json (readable only by you and root); the view server
picks it up within a few seconds.
"""
import base64, getpass, json, os, secrets, sys, urllib.parse, urllib.request

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "spotify.json")
REDIRECT = "http://127.0.0.1:8888/callback"
SCOPES = "user-read-currently-playing user-read-playback-state"

def main():
    cid = input("Client ID: ").strip()
    secret = getpass.getpass("Client Secret (hidden): ").strip()
    state = secrets.token_urlsafe(12)
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(
        {"client_id": cid, "response_type": "code", "redirect_uri": REDIRECT, "scope": SCOPES, "state": state})
    print("\nOpen this link, log in and approve:\n\n" + url + "\n")
    back = input("Paste the address your browser ended up on: ").strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)
    if q.get("state", [""])[0] != state:
        sys.exit("That address does not match this login (state mismatch). Run me again.")
    if "error" in q:
        sys.exit("Spotify said: " + q["error"][0])
    basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": q["code"][0],
                                   "redirect_uri": REDIRECT}).encode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token", data=body,
                                 headers={"Authorization": "Basic " + basic,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        tok = json.load(r)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"client_id": cid, "client_secret": secret, "refresh_token": tok["refresh_token"]}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, PATH)
    print("Saved. Play something on Spotify; the TV board shows it within a few seconds.")

if __name__ == "__main__":
    main()
