# 灯笼 · Lantern

灯笼 (dēnglong) means "lantern" in Chinese: a small, warm light that's always on in the room.

灯笼 turns a TV into an always-on, ambient dashboard for one room. A Raspberry Pi 5 drives the TV at 4K, decides on its own when the TV should be on and what it should show, and lets you talk to an AI agent by typing on a Bluetooth keyboard in front of it. It was built for my bedroom TV and runs there every day.

## What it does

- **A 4K board.** It shows what's coming up from Google Calendar, recent email, your phone's notifications, the weather with a rain nowcast and air quality, what's playing on Spotify with synced lyrics and a beat-matched visualiser, stock quotes, and Blink camera status.
- **An AI agent writes the headline.** An agent ([Hermes](https://github.com/NousResearch/hermes-agent)) gathers the day's facts a few times a day and writes the board's headline, focus list and evening blocks into `tv/data/board.json` (the format is in `tv/data/CONTRACT.md`).
- **The TV runs itself.** `tv/director.py` runs every minute. It follows the school week, the agent's notes (away days, days off) and presence, meaning the phone on the home Wi-Fi or motion on a camera. It turns the TV on and off and switches inputs over **HDMI-CEC**, so nobody touches the remote.
- **Keyboard chat.** Wake the Bluetooth keyboard and the TV switches to a chat view. Whatever you type shows live on screen, and Enter sends it to the agent. Answers can include cards (checklists, tables, charts, timelines; see `tv/data/CARDS.md`) that render on the TV.
- **Phone notifications without an app.** An old Android phone running [Termux](https://termux.dev) reads its notification shade and posts new items to a small receiver on the Pi (`relay/`). Notifications clear from the board once you've read them on the phone.
- **A wake-up alarm.** On school mornings `wake/` turns the TV on, raises the volume over CEC, flashes a wake page and plays an alarm until you stop it. It skips days off.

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
| `tv/` | the view server, the board and brief pages, the director, keyboard station and chat |
| `tv/data/` | the board contract (`CONTRACT.md`), the card formats (`CARDS.md`) and a demo |
| `hermes/` | the agent side: fact collection, pushing the board, the keyboard chat bridge |
| `relay/` | the Android notification relay and its receiver |
| `wake/` | the wake-up alarm |
| `systemd/` | the units (system units for the kiosk, server, director and keyboard; user units for the rest) |
| `tools/` | install scripts, 4K mode selection, keyboard pairing, Blink login, deploy checks |

## Hardware

- A Raspberry Pi 5. On the Pi 5, the TV has to be on **HDMI1** (`HDMI-A-2`, CEC device `/dev/cec1`); on my unit HDMI0 never saw the TV's hotplug.
- Any TV with HDMI-CEC. Mine is a 43" 4K Vizio, run at 3840×2160 @ 30 Hz.
- A Bluetooth keyboard (I use a Keychron K3).
- Optional: a spare Android phone for notifications, and a Blink camera for presence.

## Running it yourself

This is a personal project, so it's built around one room and one schedule rather than being a finished product. To adapt it:

1. Install the units in `systemd/` with the scripts in `tools/` (they need root for the kiosk, CEC and keyboard pieces).
2. Edit the week in `tv/director.py` (`WEEK`, `ON_SCHOOL`) and set the presence phone with `director.py phone <mac-or-router-name>`.
3. Set `BOARD_LAT` / `BOARD_LON` for the weather.
4. Feed `tv/data/board.json` from anything that follows `CONTRACT.md`. I use an AI agent, but a cron script works too.
5. Optional pieces read their credentials from local files that are never committed: Spotify (`tv/spotify_auth.py`), Blink (`tools/blink_login.py`), and the notification relay token (`~/.hermes/notify.env`).

`hermes/collect_facts.py` is glue for my own accounts (it imports a private school-dashboard project), so treat it as an example rather than something to run as is. Paths assume the user `arthur` and the repo at `~/wallpanel`.

## License

MIT, see `LICENSE`. The fonts in `tv/fonts/` are under their own open licenses (SIL OFL).

Built with help from Claude Code and Hermes.
