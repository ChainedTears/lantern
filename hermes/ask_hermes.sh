#!/usr/bin/env bash
# ask_hermes.sh <prompt-file> — the ASK_CMD for chat_bridge.py.
# Runs Hermes once on the bridge's prompt, prefixed with the current time and the last
# pushed wall board, so most questions are answered without tool calls (TV gives up at 120 s).
set -u
p="$1"
dir="$(cd "$(dirname "$0")" && pwd)"
full="$(mktemp --suffix=.txt)"
trap 'rm -f "$full"' EXIT
{
  echo "Now: $(date '+%A %Y-%m-%d %H:%M %Z (%:z)')."
  echo "Speed matters: the TV gives up after 120 s. Answer from what you already know and the"
  echo "board below whenever you can; use at most one or two quick tool calls, and only when the"
  echo "question really needs fresh data (weather, a calendar lookup, a fact you don't have)."
  echo "Units: temperatures in Celsius only (never Fahrenheit), times in 24-hour format."
  echo
  if [ -f "$dir/board.json" ]; then
    echo "Last wall-board snapshot (board.json, see its 'updated' time):"
    head -c 6000 "$dir/board.json"
    echo; echo
  fi
  cat "$p"
} > "$full"
exec /home/arthur/.local/bin/hermes chat --query-file "$full" -Q --source tool \
  --reasoning low --run-budget 60 --max-turns 6 \
  -t "${ASK_TOOLSETS:-web,terminal,file,session_search,memory}"
