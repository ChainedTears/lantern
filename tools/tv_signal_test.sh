#!/bin/bash
# tools/tv_signal_test.sh: find a mode the TV locks onto from the Pi 5 (2026-11-29).
# Run: sudo bash ~/wallpanel/tools/tv_signal_test.sh   and watch the TV. Answers go to state/tv_signal_test.log
set -u
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
LOG=/home/arthur/wallpanel/state/tv_signal_test.log
ENV="XDG_RUNTIME_DIR=/run/wallpanel-tv WAYLAND_DISPLAY=wayland-0"
exec > >(tee "$LOG") 2>&1
date
ask() {  # ask "what was tried" -> returns 0 on a picture
  local a
  read -r -p ">>> $1 -- picture on the TV now? [y/n] " a </dev/tty
  echo "answer: $a"
  [ "$a" = y ]
}
wait_cage() { for _ in $(seq 40); do [ -S /run/wallpanel-tv/wayland-0 ] && return; sleep 0.5; done; }
mode() { env $ENV wlr-randr --output HDMI-A-1 --mode "$1" && echo "set $1"; sleep 6; }

echo "== director paused so it does not restart the kiosk mid-test"
systemctl stop wallpanel-director.timer
echo "== 1. restart the kiosk (fresh modeset, 4K30)"
systemctl restart wallpanel-tv.service; wait_cage; sleep 8
env $ENV wlr-randr
if ask "kiosk restarted at 3840x2160@30"; then ok=4k30; else
  echo "== 2. 1920x1080@60"
  mode 1920x1080@60.000Hz
  if ask "1920x1080@60"; then ok=1080p60; else
    echo "== 3. 1920x1080@30"
    mode 1920x1080@30.000Hz
    if ask "1920x1080@30"; then ok=1080p30; else
      echo "== 4. output off and on again at 4K30"
      env $ENV wlr-randr --output HDMI-A-1 --off; sleep 3
      env $ENV wlr-randr --output HDMI-A-1 --on --mode 3840x2160@30.000Hz; sleep 8
      if ask "output toggled off/on at 4K30"; then ok=toggle; else ok=none; fi
    fi
  fi
fi
echo "RESULT: $ok"
echo "== kernel and HDMI state"
for c in /sys/class/drm/card1-HDMI-A-*; do echo "$c $(cat $c/status) $(cat $c/enabled) $(cat $c/dpms)"; done
grep -iE "hdmi|hpd|scrambl|clock|mode" /sys/kernel/debug/dri/1/state 2>/dev/null | head -40
ls /sys/kernel/debug/dri/1/ 2>/dev/null | grep -i hdmi
cat /sys/kernel/debug/dri/1/hdmi0_regs 2>/dev/null | head -40
dmesg | grep -iE "hdmi|vc4" | tail -15
systemctl start wallpanel-director.timer
echo "director back on. Log: $LOG"
