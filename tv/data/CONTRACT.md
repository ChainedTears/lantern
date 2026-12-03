# What Hermes sends the wall panel (v2)

Two files, both pushed to the Pi 4 with `push_board.py` (it validates first, then writes
`~/wallpanel/tv/data/<file>` atomically). The screens keep the last good copy of each.

    python3 ~/wallpanel-push/push_board.py board.json
    python3 ~/wallpanel-push/push_board.py schedule.json --schedule

## board.json — what the TV board shows

```json
{
  "updated":  "2026-10-26T15:40:00-07:00",
  "headline": "One sentence about right now. Specific, personal, actionable.",
  "terrain": {
    "from": 15, "to": 22,
    "blocks": [
      {"from": "15:30", "to": "18:00", "label": "Now – 6 PM", "text": "P1.2 loops lab, about 90 minutes.", "busy": true},
      {"from": "18:00", "to": "19:30", "label": "6 – 7:30 PM", "text": "Dinner."},
      {"from": "19:30", "to": "22:00", "label": "Tonight",    "text": "Free. Reply to Sam about Saturday."}
    ],
    "marks": [{"at": "23:59", "kind": "flag", "label": "P1.2 due"}, {"at": "18:00", "kind": "dot"}]
  },
  "focus":    [{"title": "Start P1.2 Loops lab", "detail": "Why it matters now, in one or two sentences."}],
  "due":      [{"title": "P1.2 Loops lab", "course": "AP CSP", "due": "2026-10-26T23:59:00-07:00", "submitted": false, "note": "optional"}],
  "grades":   [{"course": "AP CSP", "item": "P1.1.9 Algorithms & Art", "score": "10/10", "note": "posted today"}],
  "personal": [{"title": "Short title", "detail": "One or two sentences."}]
}
```

- **headline** — the big line under the clock. What matters right now, in plain words.
- **terrain** — the rest of the day, drawn as a sketch. `from`/`to` are whole hours (the
  sketch spans them); `blocks` are up to 3 time blocks shown under it (`busy: true` draws a
  hill); `marks` are flags (`kind: "flag"`, deadlines) or dots. Times are `"HH:MM"` today or
  full ISO. The board draws a live NOW marker itself.
- **focus** — "Right now", the biggest column. At most 3, most important first.
- **due** — real due times from Canvas. Include `submitted`; submitted items are hidden, and
  anything due within 3 hours turns clay with a countdown. At most 4 are shown.
- **grades** — changes only (new grades, missing work). Leave empty when nothing changed.
- **personal** — "For you": anything personal and relevant. At most 4.
- All times ISO 8601 with offset (America/Los_Angeles). `"sample": true` marks placeholder data.

## schedule.json — when the TV is on

The Pi 4 runs a fixed week (TV on 06:30, Wednesday 08:00, weekends and no-school days
10:00; off for school Mon/Tue/Fri 07:10–15:25, Wed 09:00–15:25, Thu 07:10–14:45; off at
22:00). Hermes can change that with:

```json
{
  "no_school": ["2026-11-11"],
  "away": [{"from": "2026-10-31T13:00:00-07:00", "until": "2026-10-31T20:00:00-07:00", "note": "out with friends"}]
}
```

- **no_school** — dates (YYYY-MM-DD) with no school: the weekend schedule applies.
- **away** — the TV stays off for the range. The board shows the next power change and
  says when Hermes caused it ("Hermes · TV off at 1:00 pm · out with friends"), so
  give every range a short `note`.
- Push the whole file each time (it replaces the previous one); drop past entries.
