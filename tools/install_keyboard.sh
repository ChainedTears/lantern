#!/usr/bin/env bash
# install_keyboard.sh — one-time root setup for the Bluetooth keyboard station.  Run with sudo.
#
# 1. Bluetooth on: unblock it (it was soft-blocked), power on at every boot (AutoEnable), and
#    FastConnectable so a sleeping keyboard reconnects quickly when a key is pressed.
# 2. Keyboards are hidden from cage, so typing never reaches the browser directly; the
#    keyboard service reads them and the TV page shows what is typed.
# 3. wallpanel-keyboard.service: runs tv/keyboard.py at boot.
# 4. sudo rule: arthur may restart that service without a password.
# Then it runs the pairing helper. Keyboard in pairing mode first (hold Fn+1 for ~4 s).
set -eu
APP=/home/arthur/wallpanel

# --- 1. bluetooth ---------------------------------------------------------------------------
rfkill unblock bluetooth
python3 - <<'PY'
import re
p = "/etc/bluetooth/main.conf"
s = open(p).read()
open(p + ".wallpanel.bak", "w").write(s)
def setkey(s, section, key, value):
    pat = re.compile(r"(?ms)^\[" + section + r"\]\n(.*?)(?=^\[|\Z)")
    m = pat.search(s)
    body = m.group(1)
    line = re.compile(r"(?m)^#?\s*" + key + r"\s*=.*$")
    body = line.sub(f"{key} = {value}", body, count=1) if line.search(body) else f"{key} = {value}\n" + body
    return s[:m.start(1)] + body + s[m.end(1):]
s = setkey(s, "General", "FastConnectable", "true")
s = setkey(s, "Policy", "AutoEnable", "true")
open(p, "w").write(s)
PY
systemctl restart bluetooth
sleep 2
bluetoothctl power on

# --- 2. keep keyboards away from cage ------------------------------------------------------
cat > /etc/udev/rules.d/99-wallpanel-keyboard.rules <<'UDEV'
# Bluetooth keyboards belong to the wall panel's keyboard service, not to cage on the TV.
ACTION=="add|change", KERNEL=="event*", SUBSYSTEMS=="input", ATTRS{name}=="*Keychron*", ENV{LIBINPUT_IGNORE_DEVICE}="1"
UDEV
udevadm control --reload

# --- 3. the keyboard service -----------------------------------------------------------------
cat > /etc/systemd/system/wallpanel-keyboard.service <<UNIT
[Unit]
Description=Wall panel keyboard station (Bluetooth keyboard -> TV chat)
After=bluetooth.service wallpanel-tv-server.service

[Service]
ExecStart=/usr/bin/python3 $APP/tv/keyboard.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now wallpanel-keyboard.service

# --- 4. password-free restart of it ---------------------------------------------------------
tmp=$(mktemp)
cat > "$tmp" <<'SUDO'
arthur ALL=(root) NOPASSWD: /usr/bin/systemctl restart wallpanel-keyboard
SUDO
visudo -cf "$tmp"
install -m 0440 -o root -g root "$tmp" /etc/sudoers.d/wallpanel-keyboard
rm -f "$tmp"

echo
bluetoothctl show | grep -E "Powered|Name"
echo
python3 $APP/tools/pair_keyboard.py "${1:-Keychron}"
