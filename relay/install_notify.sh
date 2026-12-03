#!/usr/bin/env bash
# install_notify.sh — run once with sudo, in the morning, after reading NOTIFICATIONS.md.
set -eu
APP=/home/arthur/wallpanel-push

cat > /etc/systemd/system/board-notify.service <<UNIT
[Unit]
Description=Wall board notification receiver
After=network-online.target

[Service]
Type=simple
User=arthur
WorkingDirectory=$APP
EnvironmentFile=/home/arthur/.hermes/notify.env
ExecStart=/usr/bin/python3 $APP/notifications.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now board-notify.service
sleep 1
systemctl --no-pager --lines=4 status board-notify.service | head -6
echo
curl -s http://127.0.0.1:8098/health || true
echo
echo "Next:  sudo systemctl enable --now tailscaled && sudo tailscale up"
echo "Then put this in Termux's ~/.board_notify.conf:"
echo "  URL=http://\$(tailscale ip -4):8098/hook"
echo "  TOKEN=\$(grep BOARD_NOTIFY_TOKEN /home/arthur/.hermes/notify.env | cut -d= -f2)"
