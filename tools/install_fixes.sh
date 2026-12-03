#!/usr/bin/env bash
# install_fixes.sh — one-time root setup for the wall panel.  Run with: sudo bash install_fixes.sh
#
# 1. sudo rules: arthur may restart the wall panel services and screenshot the TV without a
#    password. Nothing else changes; every other sudo still asks.
# 2. TV screenshot helper: /usr/local/sbin/wallpanel-shot writes a PNG of the TV to stdout.
#    It takes no arguments, so it cannot be used to write files as root.
# 3. The panel's touchscreen is hidden from cage (the TV), so taps on the panel no longer
#    click on the TV page or show a cursor there. The panel app reads it directly and is
#    unaffected.
# 4. git, so ~/wallpanel can be version-controlled (Claude sets up the repo afterwards).
set -eu

# --- 2. screenshot helper -------------------------------------------------------------
cat > /usr/local/sbin/wallpanel-shot <<'SH'
#!/bin/sh
# PNG of what the TV shows, to stdout. No arguments by design.
exec env XDG_RUNTIME_DIR=/run/wallpanel-tv WAYLAND_DISPLAY=wayland-0 /usr/bin/grim -
SH
chown root:root /usr/local/sbin/wallpanel-shot
chmod 755 /usr/local/sbin/wallpanel-shot

# --- 1. sudo rules (validated before they are installed) -----------------------------------
tmp=$(mktemp)
cat > "$tmp" <<'SUDO'
# wall panel: routine restarts and TV screenshots without a password
arthur ALL=(root) NOPASSWD: \
    /usr/bin/systemctl restart wallpanel, \
    /usr/bin/systemctl restart wallpanel-tv, \
    /usr/bin/systemctl restart wallpanel-tv-server, \
    /usr/bin/systemctl start wallpanel-director, \
    /usr/bin/systemctl daemon-reload, \
    /usr/local/sbin/wallpanel-shot
SUDO
visudo -cf "$tmp"
install -m 0440 -o root -g root "$tmp" /etc/sudoers.d/wallpanel
rm -f "$tmp"

# --- 3. keep the panel's touchscreen away from the TV ---------------------------------------
cat > /etc/udev/rules.d/99-wallpanel-touch.rules <<'UDEV'
# The 3.5" panel's touchscreen belongs to the panel app, not to cage on the TV.
ACTION=="add|change", KERNEL=="event*", ATTRS{name}=="ADS7846 Touchscreen", ENV{LIBINPUT_IGNORE_DEVICE}="1"
UDEV
udevadm control --reload
udevadm trigger --subsystem-match=input --action=change
systemctl restart wallpanel-tv          # cage re-enumerates input without the touchscreen

# --- 4. git --------------------------------------------------------------------------------
command -v git >/dev/null || apt-get install -y git

echo "done:"
ls -l /etc/sudoers.d/wallpanel /usr/local/sbin/wallpanel-shot /etc/udev/rules.d/99-wallpanel-touch.rules
