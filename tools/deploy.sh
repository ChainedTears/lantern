#!/bin/bash
# tools/deploy.sh (Pi 4, ~/wallpanel): put the committed code live and check it.
#
#   tools/deploy.sh          deploy HEAD (refuses uncommitted changes)
#   tools/deploy.sh -f       deploy even with uncommitted changes
#   tools/deploy.sh check    health check only
#
# Restarts only what changed since the last deploy (.deployed), using the passwordless sudo
# rules from tools/install_fixes.sh. board.html / shell.html need no restart: the page reloads
# itself when they change. director.py needs none either: its timer runs it every minute.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
ok=1
say() { printf '%s\n' "$*"; }
bad() { say "  FAIL  $*"; ok=0; }
good() { say "  ok    $*"; }

health() {
  say "health:"
  for u in wallpanel-tv wallpanel-tv-server wallpanel-keyboard wallpanel-director.timer; do
    if systemctl is-active -q "$u"; then good "$u active"; else bad "$u $(systemctl is-active "$u")"; fi
  done
  if curl -sf -m 5 http://127.0.0.1:8100/api/state >/dev/null; then good "view server answers"; else bad "view server not answering on :8100"; fi
  if python3 tv/director.py status >/dev/null; then good "director decides ($(python3 -c 'import json;d=json.load(open("state/view.json"));print(d["power"], d["view"])'))"
  else bad "director.py status failed"; fi
  local r; r=$(systemctl show -p NRestarts --value wallpanel-tv)
  good "kiosk restarts since boot: $r"
  # the board must not animate endlessly: a Pi 4 at 4K throttles at ~180% CPU (it idles near 2%)
  local cpu; cpu=$(python3 - <<'PY'
import os, time
HZ = os.sysconf("SC_CLK_TCK")
def tot():
    s = 0
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            if open(f"/proc/{p}/comm").read().strip() in ("chromium", "cage"):
                f = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split(); s += int(f[11]) + int(f[12])
        except OSError: pass
    return s
a = tot(); time.sleep(15); print(round(100 * (tot() - a) / HZ / 15))
PY
)
  if [ "$cpu" -lt 50 ]; then good "kiosk CPU ${cpu}% (15 s)"; else bad "kiosk CPU ${cpu}% (15 s): something animates nonstop"; fi
  local t; t=$(vcgencmd measure_temp | tr -dc '0-9.'); local th; th=$(vcgencmd get_throttled | cut -d= -f2)
  if [ $(( th & 0xF )) -eq 0 ]; then good "temp ${t}C, not throttled now ($th)"; else bad "temp ${t}C, throttled now ($th)"; fi
  [ "$ok" = 1 ] && say "all good" || { say "PROBLEMS above"; return 1; }
}

if [ "${1:-}" = check ]; then health; exit; fi

if [ "${1:-}" != -f ] && [ -n "$(git status --porcelain)" ]; then
  git status -s; say "uncommitted changes: commit them first, or run tools/deploy.sh -f"; exit 1
fi

say "syntax:"
for f in tv/*.py app/*.py tools/*.py; do python3 -m py_compile "$f" || { say "  FAIL  $f"; exit 1; }; done
good "all .py files compile"

prev=$(cat state/.deployed 2>/dev/null || true)
if [ -n "$prev" ] && git cat-file -e "$prev" 2>/dev/null; then
  changed=$( (git diff --name-only "$prev" HEAD; git diff --name-only HEAD) | sort -u)
else
  changed=$(git ls-files)
fi
has() { grep -qxE "$1" <<<"$changed"; }
restart=()
has 'tv/(server|extras|chat|cards|agentstate|blink|hx_patch)\.py' && restart+=(wallpanel-tv-server)
has 'tv/keyboard\.py' && restart+=(wallpanel-keyboard)
say "restart: ${restart[*]:-nothing}"
for u in "${restart[@]}"; do sudo -n systemctl restart "$u"; done
has 'tv/(board|shell)\.html' && say "  board.html changed: the TV page reloads itself"
[ "${#restart[@]}" -gt 0 ] && sleep 8

mkdir -p state; git rev-parse HEAD > state/.deployed
sleep 20   # let the page settle before measuring
health
