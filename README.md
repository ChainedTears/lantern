# 灯笼 · Lantern

灯笼 (dēnglong) means "lantern" in Chinese. I named it that because it's basically a little light that's always on in my room, just a very overengineered one.

![The board in the afternoon](docs/board.png)

## Why I made this

I have a TV in my bedroom that was sitting there doing nothing for most of the day. At the same time, I kept forgetting things, like homework I swore was due Friday, or something due at 8 AM instead of midnight. Checking Canvas, my calendar, my email and my phone every single day just wasn't happening. So I figured, why not make the TV tell me instead?

Lantern runs on a Raspberry Pi 5 plugged into that TV. It shows my day at 4K, turns the TV on and off by itself, and lets me talk to an AI agent just by typing on a keyboard in front of it. It's been running in my room every day since October.

## What it does

The board shows what's coming up on my Google Calendar, recent emails, notifications from my phone, the weather (with a rain nowcast and the air quality), what's playing on Spotify with synced lyrics, and a few stock prices. The big line under the clock is written by an AI agent ([Hermes](https://github.com/NousResearch/hermes-agent)) a few times a day, and it's usually the one thing I actually need to hear, like "Physics lab first, it's due tonight."

The TV also runs itself. `tv/director.py` checks every minute what it should be doing based on my school schedule, days off, and whether I'm even home (it looks for my phone on the Wi-Fi). Then it turns the TV on or off and switches the input over HDMI-CEC, so the remote basically never gets touched.

![Asking it something from the keyboard](docs/chat.png)

There's also a Bluetooth keyboard on my desk. The moment I press a key, the TV switches to a chat view, everything I type shows up live on the screen, and Enter sends it to the agent. Answers can come back as cards — checklists, tables, charts, timelines (all the formats are in `tv/data/CARDS.md`) — instead of just a wall of text.

A couple of other things ended up in here too:

- **Phone notifications without any app.** I had an old Android phone lying around, so now it sits at home running [Termux](https://termux.dev), reads its own notification shade, and sends anything new to the Pi (`relay/`). Once I read something on my phone, it clears off the board as well.
- **A wake-up alarm.** On school mornings `wake/` turns the TV on, turns the volume up over CEC, flashes a wake-up page and plays an alarm until I stop it. It skips days off, so no getting woken up at 6:30 on a holiday.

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

- A Raspberry Pi 5. Heads up: on the Pi 5 the TV has to be on **HDMI1** (`HDMI-A-2`, CEC device `/dev/cec1`). On mine, HDMI0 just never noticed the TV was plugged in at all.
- Any TV with HDMI-CEC. Mine is a 43" 4K Vizio running at 3840×2160 @ 30 Hz, and yes, it has to be 4K.
- A Bluetooth keyboard (I use a Keychron K3).
- Optional: a spare Android phone for the notifications, and a Blink camera as a second way of telling whether I'm home.

## Running it yourself

Fair warning: this was built around one room and one schedule (mine), so it's not exactly plug and play. If you want to try it anyway:

1. Install the services in `systemd/` with the scripts in `tools/`. The kiosk, CEC and keyboard parts need root.
2. Change the week in `tv/director.py` (`WEEK`, `ON_SCHOOL`) to your own schedule, and tell it which phone means "home" with `director.py phone <mac-or-router-name>`.
3. Set `BOARD_LAT` / `BOARD_LON` so the weather is for where you actually live, and not Dublin, CA.
4. Feed `tv/data/board.json` from anything that follows `CONTRACT.md`. I use an AI agent, but a plain cron script would work too.
5. The optional parts read their logins from local files that never get committed: Spotify (`tv/spotify_auth.py`), Blink (`tools/blink_login.py`), and the notification relay token (`~/.hermes/notify.env`).

`hermes/collect_facts.py` is glue for my own accounts (it pulls from a private school dashboard project of mine), so treat it as an example of how I did it rather than something you can run as is. The paths also assume the user `arthur` and the repo at `~/wallpanel`, since that's what it's called on my Pi.

## License

MIT, see `LICENSE`. The fonts in `tv/fonts/` have their own open licenses (SIL OFL).

Built with help from Claude Code and Hermes.
