#!/bin/sh
# tools/restore_boot.sh: run once with sudo after the Wi-Fi rescue of 2026-10-26.
#   1. takes the two systemd.mask= words back out of /boot/firmware/cmdline.txt (backup kept)
#   2. lets Ctrl+Alt+F2 leave the kiosk from now on (cage -s)
#   3. starts the TV and the keyboard station again, no reboot needed
set -eu
CMD=/boot/firmware/cmdline.txt
cp "$CMD" "$CMD.bak"
sed -i 's/ *systemd\.mask=wallpanel-tv\.service//; s/ *systemd\.mask=wallpanel-keyboard\.service//' "$CMD"
echo "cmdline.txt now ends with: ...$(tail -c 60 "$CMD")"
sed -i 's#ExecStart=/usr/bin/cage -- #ExecStart=/usr/bin/cage -s -- #' /etc/systemd/system/wallpanel-tv.service
systemctl unmask --runtime wallpanel-tv.service wallpanel-keyboard.service
systemctl daemon-reload
systemctl restart wallpanel-keyboard.service wallpanel-tv.service
systemctl is-active wallpanel-tv.service wallpanel-keyboard.service
