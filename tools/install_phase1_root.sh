#!/bin/sh
# tools/install_phase1_root.sh: one-time root setup (2026-11-23). Run: sudo sh tools/install_phase1_root.sh
#
# 1. The TV stays "connected" when it powers off or switches input. cage/Chromium exited (status
#    133) every time HDMI-A-1 dropped: 21 kiosk crashes in a week. The kernel now uses the EDID
#    captured from this Vizio VQD43M (tools/tv-edid.bin) and keeps the port forced on, so the
#    modes, the CEC address and the fb numbering never change.
# 2. The journal is kept across reboots (capped at 200 MB), so the next outage can be diagnosed.
#    Raspberry Pi OS defaults to a RAM-only journal.
#
# Undo 1: cp /boot/firmware/cmdline.txt.bak-phase1 /boot/firmware/cmdline.txt && reboot
# Undo 2: rm /etc/systemd/journald.conf.d/90-wallpanel-persistent.conf && systemctl restart systemd-journald
set -eu
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
[ -f /boot/firmware/cmdline.txt ] && grep -q "Raspberry Pi" /proc/device-tree/model || { echo "not the Pi 4"; exit 1; }
HERE=$(dirname "$(readlink -f "$0")")
CMD=/boot/firmware/cmdline.txt
EDID_SRC="$HERE/tv-edid.bin"
EDID=/usr/lib/firmware/edid/wallpanel-tv.bin

# --- 1. forced HDMI with the TV EDID ----------------------------------------------------------
python3 - "$EDID_SRC" <<"PY"
import sys
d = open(sys.argv[1], "rb").read()
assert len(d) in (128, 256, 384, 512) and d[:8] == bytes.fromhex("00ffffffffffff00"), "not an EDID"
assert all(sum(d[i:i + 128]) % 256 == 0 for i in range(0, len(d), 128)), "EDID checksum"
print("EDID ok:", len(d), "bytes")
PY
install -D -m 0644 "$EDID_SRC" "$EDID"
cat > /etc/initramfs-tools/hooks/wallpanel-edid <<"HOOK"
#!/bin/sh
# copy the wall panel TV EDID into the initramfs too, in case drm probes before / is mounted
[ "$1" = prereqs ] && exit 0
. /usr/share/initramfs-tools/hook-functions
mkdir -p "$DESTDIR/usr/lib/firmware/edid"
cp /usr/lib/firmware/edid/wallpanel-tv.bin "$DESTDIR/usr/lib/firmware/edid/"
HOOK
chmod 755 /etc/initramfs-tools/hooks/wallpanel-edid
update-initramfs -u

[ -f "$CMD.bak-phase1" ] || cp "$CMD" "$CMD.bak-phase1"
line=$(tr -d "\n" < "$CMD" | sed "s/ *drm.edid_firmware=[^ ]*//; s/ *video=HDMI-A-1:[^ ]*//")
printf "%s drm.edid_firmware=HDMI-A-1:edid/wallpanel-tv.bin video=HDMI-A-1:D\n" "$line" > "$CMD"
echo "cmdline.txt now ends with: ...$(tail -c 90 "$CMD")"

# --- 2. persistent journal ----------------------------------------------------------------------
mkdir -p /etc/systemd/journald.conf.d /var/log/journal
cat > /etc/systemd/journald.conf.d/90-wallpanel-persistent.conf <<"J"
# wall panel: keep logs across reboots (overrides 40-rpi-volatile-storage.conf)
[Journal]
Storage=persistent
SystemMaxUse=200M
J
systemd-tmpfiles --create --prefix /var/log/journal
systemctl restart systemd-journald
journalctl --flush
journalctl --disk-usage

echo
echo "Done. Reboot once for the HDMI change: sudo reboot"
