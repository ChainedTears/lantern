#!/usr/bin/env python3
"""One-shot LAN server: serves a Termux setup script once (it embeds the relay token), then exits.
Listens on 10.0.0.244:8099 for up to 20 minutes."""
import os, time
from http.server import BaseHTTPRequestHandler, HTTPServer
HOME = os.path.expanduser("~")
tok = [l.split("=", 1)[1].strip() for l in open(f"{HOME}/.hermes/notify.env") if l.startswith("BOARD_NOTIFY_TOKEN=")][0]
notify = open(f"{HOME}/wallpanel-push/notify.py").read()
script = f"""#!/data/data/com.termux/files/usr/bin/bash
set -e
pkg install -y python termux-api >/dev/null
cat > ~/notify.py <<'PYEOF'
{notify}
PYEOF
printf 'URL=http://10.0.0.244:8098/hook\\nTOKEN={tok}\\n' > ~/.board_notify.conf
chmod 600 ~/.board_notify.conf
termux-wake-lock
nohup python ~/notify.py > ~/notify.log 2>&1 &
echo "relay started; log: ~/notify.log"
"""
done = []

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path != "/s" or done:
            self.send_response(404)
            self.end_headers()
            return
        b = script.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
        done.append(1)

s = HTTPServer(("10.0.0.244", 8099), H)
s.timeout = 5
end = time.time() + 1200
while not done and time.time() < end:
    s.handle_request()
print("served" if done else "expired", flush=True)
