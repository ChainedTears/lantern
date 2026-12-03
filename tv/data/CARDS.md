# TV reply cards

Hermes answers the keyboard station with one JSON object:

    {"say": "one or two short sentences (max 200 characters)", "cards": [ up to 3 cards ]}

Every card has `type` and may have `title` (≤40). `field?` means optional. Limits are enforced:
a reply that breaks them is refused with a list of what to fix. One card spans the reading
column; two or three sit side by side across the TV. Everything is drawn in the board's style
(hairlines, small caps, serif numbers, one clay accent) and animates in on its own.

Choosing: a chart for numbers over time (line) or between things (bars), donut for parts of a
whole, steps for a plan, checklist for to-dos, table for comparisons with columns, compare for
two or three options, stat/stats for headline numbers, countdown for a deadline, agenda or
timeline for times, definition for a word or phrase, callout for one warning or confirmation.
No cards at all when one sentence answers it.

## text

    text: string ≤400

    {"type": "text", "text": "Newton's second law: the net force on an object equals its mass times its acceleration."}

## list

    items: up to 8 × string ≤80

    {"type": "list", "title": "Remember", "items": ["F = ma", "Units: newtons", "Direction matters"]}

## steps

    items: up to 6 × {title: string ≤50, detail?: string ≤100}

    {"type": "steps", "title": "Tonight", "items": [{"title": "Email Ms. Lee", "detail": "Ask if the hex panel can still go in late."}, {"title": "Vertical Hang Time lab", "detail": "About 40 minutes; the data is already collected."}, {"title": "Forces Observations", "detail": "After dinner."}]}

## checklist

    items: up to 8 × {text: string ≤70, done?: true/false}

    {"type": "checklist", "title": "Before bed", "items": [{"text": "Pack Unit 0 notes", "done": true}, {"text": "Charge laptop"}, {"text": "Email Ms. Lee"}]}

## table

    columns: up to 5 × string ≤20; rows: up to 8 × list of up to 5 short strings

    {"type": "table", "columns": ["Item", "Course", "Due"], "rows": [["Hex panel", "Psych", "overdue"], ["Vertical Hang Time", "Physics", "Wed"], ["P1.2 Loops", "CSP", "23:59"]]}

## stat

    value: string ≤16; label: string ≤40; delta?: string ≤16; note?: string ≤80

    {"type": "stat", "value": "10/10", "label": "P1.1.9 Algorithms & Art", "note": "Posted today"}

## stats

    items: up to 4 × {value: string ≤16, label: string ≤30, delta?: string ≤16}

    {"type": "stats", "items": [{"value": "92.40%", "label": "Honors Physics", "delta": "+0.80"}, {"value": "88.10%", "label": "AP Psych"}, {"value": "2", "label": "Missing labs"}]}

## bars

    items: up to 8 × {label: string ≤20, value: number}; unit?: string ≤10

    {"type": "bars", "title": "Physics, last 5 labs", "unit": "%", "items": [{"label": "Friction", "value": 95}, {"label": "Ramps", "value": 88}, {"label": "Ball lab", "value": 74}, {"label": "Hang time", "value": 0}, {"label": "Forces", "value": 0}]}

## line

    points: up to 24 × {label: string ≤12, value: number}; unit?: string ≤10

    {"type": "line", "title": "Semester grade", "unit": "%", "points": [{"label": "Sep", "value": 94}, {"label": "Oct 1", "value": 93}, {"label": "Oct 15", "value": 92.1}, {"label": "Oct 26", "value": 89.8}]}

## donut

    items: up to 5 × {label: string ≤24, value: number}; center?: string ≤12

    {"type": "donut", "title": "Homework hours", "center": "11 h", "items": [{"label": "Physics", "value": 4}, {"label": "Psych", "value": 3}, {"label": "CSP", "value": 2.5}, {"label": "English", "value": 1.5}]}

## progress

    items: up to 5 × {label: string ≤30, value: number, max: number}

    {"type": "progress", "title": "This week", "items": [{"label": "Coding reps", "value": 1, "max": 5}, {"label": "Sleep goal", "value": 3, "max": 7}, {"label": "Labs done", "value": 3, "max": 5}]}

## timeline

    items: up to 6 × {at: string ≤12, label: string ≤50, detail?: string ≤80}

    {"type": "timeline", "title": "Today", "items": [{"at": "15:25", "label": "Home"}, {"at": "16:00", "label": "Email Ms. Lee", "detail": "Hex panel"}, {"at": "18:00", "label": "Dinner"}]}

## agenda

    items: up to 6 × {time: string ≤13, title: string ≤50, where?: string ≤30}

    {"type": "agenda", "title": "Tomorrow", "items": [{"time": "07:15", "title": "Zero period", "where": "Gym"}, {"time": "09:28", "title": "Psych", "where": "Room 12"}, {"time": "15:25", "title": "Home"}]}

## compare

    columns: up to 3 × {title: string ≤24, points: up to 5 × string ≤60}

    {"type": "compare", "columns": [{"title": "Bike to school", "points": ["20 minutes", "Free", "Rain is a problem"]}, {"title": "Take the bus", "points": ["35 minutes", "$1.25 each way", "Works in any weather"]}]}

## quote

    text: string ≤240; by?: string ≤40

    {"type": "quote", "text": "The best time to plant a tree was twenty years ago. The second best time is now.", "by": "Proverb"}

## definition

    term: string ≤30; reading?: string ≤40; meaning: string ≤200

    {"type": "definition", "term": "亡羊补牢", "reading": "wáng yáng bǔ láo", "meaning": "Mend the pen after a sheep is lost: it is never too late to fix a mistake."}

## countdown

    to: ISO time with offset; label: string ≤40

    {"type": "countdown", "title": "Bedtime", "to": "2026-10-26T23:00:00-07:00", "label": "In bed by 23:00"}

## keyvalue

    items: up to 8 × {key: string ≤24, value: string ≤50}

    {"type": "keyvalue", "items": [{"key": "Origin", "value": "Warring States"}, {"key": "Use", "value": "Encouragement after a mistake"}]}

## callout

    tone: note | warn | good; text: string ≤200

    {"type": "callout", "tone": "warn", "text": "You can only contribute what you earned this year."}

## code

    text: string ≤600; lang?: string ≤16

    {"type": "code", "lang": "python", "text": "for i in range(5):\n    print(i * i)"}
