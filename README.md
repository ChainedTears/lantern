# 灯笼 · Lantern

A dashboard for the TV in my bedroom, running on a Raspberry Pi 5. 灯笼 (dēnglong) is Chinese for lantern.

![The board in the afternoon](docs/board.png)

## Why

Homework was on Canvas, plans were on Google Calendar, and everything else was in email or phone notifications. Stuff got missed, usually something due at 8 AM that was supposed to be due at midnight. The TV was off most of the day anyway, so now it shows all of that in one place.

## What it does

- Shows upcoming Google Calendar events, recent emails, phone notifications, weather and air quality, what's playing on Spotify (with lyrics), and a few stock prices.
- An AI agent ([Hermes](https://github.com/NousResearch/hermes-agent)) updates the board a few times a day and writes a short note at the top, like "Physics lab first, it's due tonight."
- `tv/director.py` turns the TV on and off over HDMI-CEC based on the school schedule and whether my phone is on the Wi-Fi.
- Typing on the Bluetooth keyboard switches the TV to a chat with the agent. Replies can include cards like checklists, tables and charts (formats in `tv/data/CARDS.md`).
- An old Android phone running [Termux](https://termux.dev) forwards notifications to the Pi (`relay/`). They clear from the board once they're read.
- `wake/` is an alarm for school mornings. It turns the TV on, turns the volume up and plays a sound until it's stopped, and skips days off.

![Chatting from the keyboard](docs/chat.png)

## How it fits together

```
 phone (Termux) ──notify.py──▶ relay/notifications.py ──┐
 Google Calendar, Gmail ──▶ hermes/collect_facts.py ────┤
                                                        ▼
                     AI agent (cron) ──▶ hermes/push_board.py ──▶ tv/data/board.json
                                                                        │
 Bluetooth keyboard ──▶ tv/keyboard.py ──▶ tv/server.py (127.0.0.1:8100, SSE) ──▶ Chromium in cage ──▶ TV
                                              ▲      │
                     hermes/chat_bridge.py ───┘      └── tv/extras.py: weather, Spotify, lyrics, quotes
 tv/director.py (every minute) ──HDMI-CEC──▶ TV power and input
```

| Path | What's there |
|---|---|
| `tv/` | view server, board pages, director, keyboard station, chat |
| `tv/data/` | board format (`CONTRACT.md`), card formats (`CARDS.md`), demo data |
| `hermes/` | agent side: collecting facts, pushing the board, chat bridge |
| `relay/` | Android notification relay and the receiver on the Pi |
| `wake/` | wake-up alarm |
| `systemd/` | services (system units for kiosk, server, director, keyboard; user units for the rest) |
| `tools/` | install scripts, 4K mode, keyboard pairing, Blink login, deploy checks |

## Hardware

- Raspberry Pi 5. Use **HDMI1** (`HDMI-A-2`, CEC on `/dev/cec1`); HDMI0 didn't detect my TV.
- A TV with HDMI-CEC. Mine is a 43" 4K Vizio at 3840×2160 @ 30 Hz.
- A Bluetooth keyboard (Keychron K3).
- Optional: a spare Android phone for notifications, a Blink camera for presence.

## Running it yourself

It's built for one room and one schedule, so expect to change things.

1. Install the services in `systemd/` using the scripts in `tools/`. The kiosk, CEC and keyboard parts need root.
2. Edit `WEEK` and `ON_SCHOOL` in `tv/director.py`, and set the phone that counts as "home" with `director.py phone <mac-or-router-name>`.
3. Set `BOARD_LAT` / `BOARD_LON` (defaults to Dublin, CA).
4. Write `tv/data/board.json` following `CONTRACT.md`. Any script works, it doesn't have to be an AI agent.
5. Optional logins are stored in local files that aren't committed: Spotify (`tv/spotify_auth.py`), Blink (`tools/blink_login.py`), notification relay token (`~/.hermes/notify.env`).

`hermes/collect_facts.py` depends on a private school dashboard, so it's more of an example. Paths assume user `arthur` and the repo at `~/wallpanel`.

## License

MIT. Fonts in `tv/fonts/` are under SIL OFL.

Built with help from Claude Code and Hermes.
