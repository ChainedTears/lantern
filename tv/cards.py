"""tv/cards.py — the reply format Hermes answers in, and its validator.

A reply is JSON:
    {"say": "one or two short sentences", "cards": [ ...up to 3 cards... ]}

Every card has "type" and an optional "title" (<= 40 chars). The TV draws each type in the
board's design language. Limits keep replies readable from across the room.
See tv/data/CARDS.md for examples of every type.
"""
import datetime

T = lambda n: ("str", n)            # string up to n characters
N = ("num", None)                   # number
B = ("bool", None)

TYPES = {
    "text":       {"text": T(400)},
    "list":       {"items": ([T(80)], 8)},
    "steps":      {"items": ([{"title": T(50), "detail?": T(100)}], 6)},
    "checklist":  {"items": ([{"text": T(70), "done?": B}], 8)},
    "table":      {"columns": ([T(20)], 5), "rows": ([([T(30)], 5)], 8)},
    "stat":       {"value": T(16), "label": T(40), "delta?": T(16), "note?": T(80)},
    "stats":      {"items": ([{"value": T(16), "label": T(30), "delta?": T(16)}], 4)},
    "bars":       {"items": ([{"label": T(20), "value": N}], 8), "unit?": T(10)},
    "line":       {"points": ([{"label": T(12), "value": N}], 24), "unit?": T(10)},
    "donut":      {"items": ([{"label": T(24), "value": N}], 5), "center?": T(12)},
    "progress":   {"items": ([{"label": T(30), "value": N, "max": N}], 5)},
    "timeline":   {"items": ([{"at": T(12), "label": T(50), "detail?": T(80)}], 6)},
    "agenda":     {"items": ([{"time": T(13), "title": T(50), "where?": T(30)}], 6)},
    "compare":    {"columns": ([{"title": T(24), "points": ([T(60)], 5)}], 3)},
    "quote":      {"text": T(240), "by?": T(40)},
    "definition": {"term": T(30), "reading?": T(40), "meaning": T(200)},
    "countdown":  {"to": ("iso", None), "label": T(40)},
    "keyvalue":   {"items": ([{"key": T(24), "value": T(50)}], 8)},
    "callout":    {"tone": ("enum", ("note", "warn", "good")), "text": T(200)},
    "code":       {"text": T(600), "lang?": T(16)},
}
MAX_CARDS, SAY = 3, 200

def _check(v, spec, where, errs):
    if isinstance(spec, dict):
        if not isinstance(v, dict):
            errs.append(f"{where} must be an object"); return
        for k, sub in spec.items():
            opt = k.endswith("?")
            key = k.rstrip("?")
            if key not in v:
                if not opt:
                    errs.append(f"{where}.{key} is missing")
                continue
            _check(v[key], sub, f"{where}.{key}", errs)
        extra = set(v) - {k.rstrip("?") for k in spec} - {"type", "title"}
        if extra:
            errs.append(f"{where} has unknown fields {sorted(extra)}")
    elif isinstance(spec, tuple) and isinstance(spec[0], list):
        item, most = spec
        if not isinstance(v, list) or not v:
            errs.append(f"{where} must be a non-empty list"); return
        if len(v) > most:
            errs.append(f"{where} has {len(v)} entries, max {most}")
        for i, x in enumerate(v):
            _check(x, item[0], f"{where}[{i}]", errs)
    else:
        kind, arg = spec
        if kind == "str":
            if not isinstance(v, str):
                errs.append(f"{where} must be a string")
            elif len(v) > arg:
                errs.append(f"{where} is {len(v)} characters, max {arg}")
        elif kind == "num":
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                errs.append(f"{where} must be a number")
        elif kind == "bool":
            if not isinstance(v, bool):
                errs.append(f"{where} must be true or false")
        elif kind == "enum":
            if v not in arg:
                errs.append(f"{where} must be one of {list(arg)}")
        elif kind == "iso":
            try:
                if datetime.datetime.fromisoformat(v).tzinfo is None:
                    errs.append(f"{where} needs a UTC offset")
            except Exception:
                errs.append(f"{where} must be an ISO 8601 time")

def validate(r):
    """[] if the reply is good, else a list of what to fix."""
    errs = []
    if not isinstance(r, dict):
        return ["the reply must be a JSON object"]
    say = r.get("say")
    if not isinstance(say, str) or not say.strip():
        errs.append('"say" is required: one or two short sentences')
    elif len(say) > SAY:
        errs.append(f'"say" is {len(say)} characters, max {SAY}')
    cards = r.get("cards", [])
    if not isinstance(cards, list):
        return errs + ['"cards" must be a list']
    if len(cards) > MAX_CARDS:
        errs.append(f'"cards" has {len(cards)} entries, max {MAX_CARDS}')
    for i, c in enumerate(cards):
        where = f"cards[{i}]"
        if not isinstance(c, dict) or c.get("type") not in TYPES:
            errs.append(f"{where}.type must be one of {sorted(TYPES)}"); continue
        if "title" in c and (not isinstance(c["title"], str) or len(c["title"]) > 40):
            errs.append(f"{where}.title must be a string of at most 40 characters")
        _check(c, TYPES[c["type"]], where, errs)
        if c["type"] == "table":
            n = len(c.get("columns") or [])
            for j, row in enumerate(c.get("rows") or []):
                if isinstance(row, list) and len(row) != n:
                    errs.append(f"{where}.rows[{j}] has {len(row)} cells, the table has {n} columns")
    extra = set(r) - {"say", "cards"}
    if extra:
        errs.append(f"unknown top-level fields {sorted(extra)}")
    return errs
