#!/usr/bin/env bash
# install_director.sh — hand the TV's schedule and power to tv/director.py.  Run with sudo.
#
# - state/ holds the director's decisions; the kiosk reads its URL from state/kiosk.env
# - wallpanel-director.timer runs `director.py apply` every minute
# - the old 5-minute switcher (wallpanel-view.timer) is turned off
set -eu
APP=/home/arthur/wallpanel
STATE=$APP/state

install -d -o arthur -g arthur "$STATE"
[ -f "$STATE/kiosk.env" ] || echo "WALL_URL=http://127.0.0.1:8100/" > "$STATE/kiosk.env"

# the kiosk takes its URL from the director instead of /etc/wallpanel-view
sed -i "s#^EnvironmentFile=.*#EnvironmentFile=-$STATE/kiosk.env#" /etc/systemd/system/wallpanel-tv.service

cat > /etc/systemd/system/wallpanel-director.service <<UNIT
[Unit]
Description=Wall panel director (TV power and view)
After=wallpanel-tv-server.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $APP/tv/director.py apply
UNIT

cat > /etc/systemd/system/wallpanel-director.timer <<UNIT
[Unit]
Description=Run the wall panel director every minute

[Timer]
OnBootSec=30
OnCalendar=*-*-* *:*:05
AccuracySec=1s

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl disable --now wallpanel-view.timer 2>/dev/null || true
systemctl enable --now wallpanel-director.timer
systemctl restart wallpanel-tv-server.service wallpanel.service
systemctl start wallpanel-director.service
systemctl --no-pager --lines=3 status wallpanel-director.service | head -8
cat "$STATE/view.json"
