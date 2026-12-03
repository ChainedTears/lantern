#!/bin/bash
python3 - <<PY || exit 0
import json,datetime,sys
d=json.load(open("/home/arthur/wallpanel/tv/data/schedule.json"))
t=datetime.date.today().isoformat()
sys.exit(1 if t in d.get("no_school",[]) or t in d.get("away",[]) else 0)
PY
exec ~/wake/wake.sh
