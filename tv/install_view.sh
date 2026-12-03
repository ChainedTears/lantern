#!/usr/bin/env bash
echo "install_view.sh is superseded by install_director.sh (the director now owns the TV schedule)" >&2; exit 1
set -eu
# No --window-size / --force-device-scale-factor: cage fullscreens the toplevel itself, and a
# fractional forced DSF makes Chromium-on-Wayland present a quarter-size (1920x1080) surface
# on the 3840x2160 output. Pages size with vw/vh instead.
APP=/home/arthur/wallpanel/tv
install -m 755 "$APP/view.sh" /usr/local/bin/wallpanel-view

cat > /etc/systemd/system/wallpanel-tv.service <<UNIT
[Unit]
Description=Wall panel TV kiosk
After=wallpanel-tv-server.service
Conflicts=getty@tty1.service

[Service]
Type=simple
User=root
Environment=XDG_RUNTIME_DIR=/run/wallpanel-tv
Environment=HOME=/root
EnvironmentFile=-/etc/wallpanel-view
ExecStartPre=-/bin/mkdir -p /run/wallpanel-tv
ExecStartPre=-/bin/chmod 700 /run/wallpanel-tv
ExecStart=/usr/bin/cage -s -- /usr/bin/chromium --no-sandbox --kiosk \\
  --ozone-platform=wayland \\
  --noerrdialogs --disable-infobars --no-first-run --password-store=basic \\
  --app=\${WALL_URL}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/wallpanel-view.timer <<UNIT
[Unit]
Description=Refresh the wall panel view

[Timer]
OnBootSec=45
OnUnitActiveSec=5min
AccuracySec=20s

[Install]
WantedBy=timers.target
UNIT

cat > /etc/systemd/system/wallpanel-view.service <<UNIT
[Unit]
Description=Pick the wall panel view

[Service]
Type=oneshot
ExecStart=/usr/local/bin/wallpanel-view auto
UNIT

rm -rf /etc/systemd/system/wallpanel-tv.service.d   # drop the old artifact-only override
systemctl daemon-reload
systemctl disable getty@tty1.service 2>/dev/null || true
systemctl enable wallpanel-tv.service wallpanel-view.timer
/usr/local/bin/wallpanel-view auto || true
systemctl start wallpanel-view.timer
systemctl restart wallpanel-tv.service
sleep 4
systemctl --no-pager --lines=4 status wallpanel-tv.service | head -8
cat /etc/wallpanel-view
