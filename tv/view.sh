#!/usr/bin/env bash
# view.sh [auto|brief|board|off] — decide what the TV shows and restart the kiosk if it changed.
set -eu
STATE=/etc/wallpanel-view
ARTIFACT="https://claude.ai/artifact/1xo5vxQj9xBxhDJYR2xKwk"
BOARD="http://127.0.0.1:8100/"
OFF="http://127.0.0.1:8100/off.html"

now_min=$(date +%H%M)
auto() {
  if [ "$now_min" -ge 0630 ] && [ "$now_min" -lt 0700 ]; then echo brief
  elif [ "$now_min" -ge 0700 ] && [ "$now_min" -lt 1525 ]; then echo off
  else echo board; fi
}

mode="${1:-auto}"
# optional manual hold: view.sh brief 480  -> hold that view for 480 minutes
if [ "$#" -ge 2 ]; then
  printf '%s' "$mode" > /etc/wallpanel-view-mode
  echo $(( $(date +%s) + $2 * 60 )) > /etc/wallpanel-view-hold
fi
if [ "$mode" = auto ] && [ -f /etc/wallpanel-view-hold ]; then
  until=$(cat /etc/wallpanel-view-hold)
  if [ "$(date +%s)" -lt "$until" ]; then
    mode=$(cat /etc/wallpanel-view-mode 2>/dev/null || echo board)
  fi
fi
[ "$mode" = auto ] && mode=$(auto)

case "$mode" in
  brief) url="$ARTIFACT" ;;
  board) url="$BOARD" ;;
  off)   url="$OFF" ;;
  *) echo "unknown mode $mode"; exit 2 ;;
esac

current=$(cat "$STATE" 2>/dev/null || true)
if [ "$current" = "WALL_URL=$url" ]; then
  exit 0
fi
printf 'WALL_URL=%s\n' "$url" > "$STATE"
systemctl restart wallpanel-tv.service
echo "view -> $mode ($url)"
