#!/bin/sh
# tools/install_pi5_root.sh: one-time root setup so the Pi 5 can host the wall board (2026-11-29).
# Run: sudo sh ~/wallpanel/tools/install_pi5_root.sh   then: sudo reboot
#
# Stages only. It does NOT take over the TV: the director (CEC power) and the keyboard station
# are installed but left disabled while the Pi 4 still drives the TV. Cutover enables them.
#
# 1. Packages the Pi 4 kiosk uses: cage, chromium, wlr-randr (tv_mode.py), grim (board snapshots).
# 2. HDMI-A-1 (the micro-HDMI port next to USB-C) forced on with the Vizio's EDID, exactly as on the
#    Pi 4: the kiosk never sees the TV vanish (cage exit 133), and it can be tested before the move.
# 3. Persistent journal (Pi OS defaults to RAM only), capped at 200 MB.
# 4. systemd units from ~/wallpanel/systemd. Enabled now: view server + kiosk. Installed, off: director, keyboard.
#
# Undo 2: cp /boot/firmware/cmdline.txt.bak-wallboard /boot/firmware/cmdline.txt && reboot
# Undo 4: systemctl disable --now wallpanel-tv wallpanel-tv-server; rm /etc/systemd/system/wallpanel-*
set -eu
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
grep -q "Raspberry Pi 5" /proc/device-tree/model || { echo "not the Pi 5"; exit 1; }
WP=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
CMD=/boot/firmware/cmdline.txt
EDID=/usr/lib/firmware/edid/wallpanel-tv.bin

# --- 1. packages ------------------------------------------------------------------------------
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y cage chromium wlr-randr grim fonts-inter

# --- 2. forced HDMI with the TV EDID ----------------------------------------------------------
python3 - "$WP/tools/tv-edid.bin" <<"PY"
import sys
d = open(sys.argv[1], "rb").read()
assert len(d) in (128, 256, 384, 512) and d[:8] == bytes.fromhex("00ffffffffffff00"), "not an EDID"
assert all(sum(d[i:i + 128]) % 256 == 0 for i in range(0, len(d), 128)), "EDID checksum"
print("EDID ok:", len(d), "bytes")
PY
install -D -m 0644 "$WP/tools/tv-edid.bin" "$EDID"
cat > /etc/initramfs-tools/hooks/wallpanel-edid <<"HOOK"
#!/bin/sh
# copy the wall panel TV EDID into the initramfs too, in case drm probes before / is mounted
[ "$1" = prereqs ] && exit 0
. /usr/share/initramfs-tools/hook-functions
mkdir -p "$DESTDIR/usr/lib/firmware/edid"
cp /usr/lib/firmware/edid/wallpanel-tv.bin "$DESTDIR/usr/lib/firmware/edid/"
HOOK
chmod 755 /etc/initramfs-tools/hooks/wallpanel-edid
update-initramfs -u -k all

[ -f "$CMD.bak-wallboard" ] || cp "$CMD" "$CMD.bak-wallboard"
line=$(tr -d "\n" < "$CMD" | sed "s/ *drm.edid_firmware=[^ ]*//; s/ *video=HDMI-A-1:[^ ]*//")
printf "%s drm.edid_firmware=HDMI-A-1:edid/wallpanel-tv.bin video=HDMI-A-1:D\n" "$line" > "$CMD"
echo "cmdline.txt now ends with: ...$(tail -c 90 "$CMD")"

# --- 3. persistent journal --------------------------------------------------------------------
mkdir -p /etc/systemd/journald.conf.d /var/log/journal
cat > /etc/systemd/journald.conf.d/90-wallpanel-persistent.conf <<"J"
# wall board: keep logs across reboots (overrides 40-rpi-volatile-storage.conf)
[Journal]
Storage=persistent
SystemMaxUse=200M
J
systemd-tmpfiles --create --prefix /var/log/journal
systemctl restart systemd-journald
journalctl --flush

# --- 4. units ---------------------------------------------------------------------------------
for u in wallpanel-tv-server.service wallpanel-tv.service wallpanel-keyboard.service \
         wallpanel-director.service wallpanel-director.timer; do
  install -m 0644 "$WP/systemd/$u" /etc/systemd/system/$u
done
install -D -m 0644 "$WP/systemd/wallpanel-tv.service.d/mode.conf" /etc/systemd/system/wallpanel-tv.service.d/mode.conf
systemctl daemon-reload
systemctl enable --now wallpanel-tv-server.service
systemctl enable wallpanel-tv.service          # starts on the reboot, once HDMI-A-1 is forced on
systemctl disable wallpanel-director.timer wallpanel-keyboard.service 2>/dev/null || true

echo
echo "Done. Reboot once for the HDMI change: sudo reboot"
