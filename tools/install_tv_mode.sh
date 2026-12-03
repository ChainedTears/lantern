#!/usr/bin/env bash
# install_tv_mode.sh — run the TV at its largest 60 Hz mode instead of 4K@30.  Run with sudo.
set -eu
command -v wlr-randr >/dev/null || apt-get install -y wlr-randr
install -d /etc/systemd/system/wallpanel-tv.service.d
cat > /etc/systemd/system/wallpanel-tv.service.d/mode.conf <<'UNIT'
[Service]
# after cage starts, switch to the largest mode at >= 60 Hz (see tools/tv_mode.py)
ExecStartPost=-/usr/bin/python3 /home/arthur/wallpanel/tools/tv_mode.py
UNIT
systemctl daemon-reload
systemctl restart wallpanel-tv
sleep 8
journalctl -u wallpanel-tv -n 40 --no-pager -o cat | grep -E "HDMI-A-1 ->|already at|no mode" || true
echo done
