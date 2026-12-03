# 灯笼 · Lantern

灯笼 (dēnglong) means "lantern" in Chinese, a small light that stays on in a room and quietly shows you the way. That is exactly what I wanted this project to be for mine.

![The board in the afternoon](docs/board.png)

## Why I made this

The TV in my bedroom spent most of the day doing nothing, while I spent most of the day trying to keep track of everything at once: assignments on Canvas, events on my calendar, emails, and the constant stream of notifications on my phone. Checking all of them every day simply wasn't realistic, and the things I forgot were usually the ones that mattered, like an assignment due at 8 AM that I was certain was due at midnight. The solution seemed obvious once I thought about it. If the information was already scattered across all of these places, the TV could gather it and put it in front of me without me having to go looking for it.

Lantern is the result of that idea. A Raspberry Pi 5 connected to the TV shows my day at 4K, decides on its own when the TV should be on, and lets me talk to an AI agent by typing on a keyboard in front of it. It has been running in my room every day since October.

## What it does

The board brings together what's coming up on my Google Calendar, recent emails, notifications from my phone, the weather (including a rain nowcast and the air quality), what's playing on Spotify with synced lyrics, and a few stock prices. The most important part, however, is the large line under the clock. An AI agent ([Hermes](https://github.com/NousResearch/hermes-agent)) reads through all of that information a few times a day and writes the one sentence I actually need to hear, such as "Physics lab first, it's due tonight." Everything else on the board exists to support that line.

The TV also runs itself. Every minute, `tv/director.py` decides what the TV should be doing based on my school schedule, days off, and whether I'm home at all, which it figures out by looking for my phone on the Wi-Fi. It then turns the TV on or off and switches the input over HDMI-CEC, so the remote has become almost unnecessary.

![Asking it something from the keyboard](docs/chat.png)

The keyboard on my desk is the other half of the project. The moment I press a key, the TV switches to a chat view, everything I type appears on the screen as I type it, and pressing Enter sends it to the agent. Instead of answering with a wall of text, the agent can reply with cards, such as checklists, tables, charts and timelines (all of the formats are in `tv/data/CARDS.md`), which are far easier to read from across the room.

Two smaller pieces ended up in here as well:

- **Phone notifications without an app.** An old Android phone that would otherwise be sitting in a drawer now stays at home running [Termux](https://termux.dev). It reads its own notification shade and sends anything new to the Pi (`relay/`), and once I read something on my actual phone, it disappears from the board too.
- **A wake-up alarm.** On school mornings, `wake/` turns the TV on, raises the volume over CEC, flashes a wake-up page and plays an alarm until I stop it. Because it reads the same schedule as the director, it skips days off on its own.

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
| `tv/` | the view server, the board pages, the director, the keyboard station and the chat |
| `tv/data/` | what the board expects (`CONTRACT.md`), the card formats (`CARDS.md`) and a demo |
| `hermes/` | the agent side: gathering the facts, pushing the board, the keyboard chat bridge |
| `relay/` | the Android notification relay and the receiver on the Pi |
| `wake/` | the wake-up alarm |
| `systemd/` | the services (system ones for the kiosk, server, director and keyboard, user ones for the rest) |
| `tools/` | install scripts, picking the 4K mode, pairing the keyboard, Blink login, deploy checks |

## Hardware

- A Raspberry Pi 5. On the Pi 5, the TV needs to be on **HDMI1** (`HDMI-A-2`, CEC device `/dev/cec1`), because on mine HDMI0 never detected the TV at all.
- Any TV with HDMI-CEC. Mine is a 43" 4K Vizio running at 3840×2160 @ 30 Hz.
- A Bluetooth keyboard (I use a Keychron K3).
- Optional: a spare Android phone for the notifications, and a Blink camera as a second way of telling whether I'm home.

## Running it yourself

Since this was built around one room and one schedule (mine), it isn't plug and play. If you would like to adapt it anyway:

1. Install the services in `systemd/` with the scripts in `tools/`. The kiosk, CEC and keyboard parts need root.
2. Change the week in `tv/director.py` (`WEEK`, `ON_SCHOOL`) to your own schedule, and tell it which phone means "home" with `director.py phone <mac-or-router-name>`.
3. Set `BOARD_LAT` / `BOARD_LON` to your own location (the default is Dublin, CA).
4. Feed `tv/data/board.json` from anything that follows `CONTRACT.md`. I use an AI agent, but a simple cron script would work just as well.
5. The optional parts read their logins from local files that never get committed: Spotify (`tv/spotify_auth.py`), Blink (`tools/blink_login.py`), and the notification relay token (`~/.hermes/notify.env`).

`hermes/collect_facts.py` is glue for my own accounts (it pulls from a private school dashboard project of mine), so treat it as an example of how I did it rather than something you can run as is. The paths also assume the user `arthur` and the repo at `~/wallpanel`, since that's what it's called on my Pi.

## License

MIT, see `LICENSE`. The fonts in `tv/fonts/` have their own open licenses (SIL OFL).

Built with help from Claude Code and Hermes.
