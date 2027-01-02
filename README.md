<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img alt="BenchMate" src="docs/logo.png" width="520">
  </picture>
</p>

# BenchMate

**New here? Start with the [user guide](docs/manual/README.md)** (install, first start, how-to, reference).

**Version 1.6.37.** BenchMate is a local web app for a [GaggiMate](https://github.com/jniebuhr/gaggimate)-equipped espresso machine, made for the phone, the iPad and the computer, in a light and a dark theme. The app is in `benchmate/`; its [README](benchmate/README.md) documents every feature.

It brings a live dashboard, a machine health check and backflush, a shot viewer with ratings and an execution score, a profile generator that also edits the machine's own profiles, a coffee library with a world map of where your beans come from, a milk and gear inventory, a flavour wheel, and a Telegram bot for the shot questionnaire, the machine's state and notifications.

It runs next to the machine on your home network (for example on a Raspberry Pi, in a container). Nothing leaves your network except the full backup to your own Google Drive (only once you connect it), the coffee and milk pages you choose to read, what you send to an AI service with an *AI* button (Google Gemini, Groq, or an OmniRoute gateway on your own network; only with a service set up on the server), and, when the Telegram bot is on, its messages to your Telegram chat.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dashboard-dark.png">
  <img alt="Dashboard: mode buttons, live gauges, the last shot with its chart and the recent shots" src="docs/screenshots/dashboard.png">
</picture>

## What it does

| Page | |
|---|---|
| **Dashboard** | Live gauges for temperature, pressure, flow and weight, small bars for heater, pump, puck flow and water, a 5-minute *Graphs* chart that follows a running shot, your last shot with its chart, score and the change to try next at a press, and the recent shots. Mode buttons (Standby, Brew, Steam, Hot water), *Start shot* / *Stop* (with the profile's curve in the confirmation), and the machine's profiles: view one, select it on the machine. |
| **Diagnose** | *Health*: a read-only check on a button (8 s of samples plus your recent shots), each result at the part it measures (pump, pressure sensor, boiler, group, scale), what is worth doing, the connection log, the display uptime and the machine's crash dump; *Cleaning*: the shots since the last backflush, *Run backflush* and the guide; *PID*: how the boiler heats up under each PID, a rule-based suggestion and a simulator; *Update and backup*: back up the machine's profiles and settings, update the firmware, put chosen parts back (*Restore*, confirmed); a logo link to the machine's own interface through BenchMate. |
| **Shots** | Every shot from the machine, synced incrementally. *Viewer*: curves per phase, a phase table, rating and notes written back to the machine, and under each shot this app's diagnosis (the one change to try next, findings, profile check, repeatability, trends, and an *execution score* that shows where its points went) and, optionally, an AI explanation on request with follow-up questions. The Viewer lists every shot with its small curve, beside the open shot on a wide screen. *Analysis*: up to four shots side by side against the usual of their profile or coffee, a sortable table with pins to pick them from, and averages per profile. *Insights*: scores over time, recipes per coffee, the coffee year, and a world map of the shots' coffees. *Usage*: how much coffee and milk you used, week by week, and what they cost. |
| **Profiles** | *Your profiles*: every profile on the machine, saved here or used before, with its curve, the real pressure of your last shots over the plan, what the shots say, and where to set the grinder for a coffee, grinder, basket and puck screen, with an AI estimate on request; *Select*, *Send*, *Edit*, copy, download and delete from there. *New profile*: one of your beans, a shape and a taste radar make the profile, with an optional *AI suggestion* from a coffee's shots (it also proposes the grinder's grind and RPM for the basket and burrs in use, and puts them into the profile's description). |
| **Inventory** | *Beans*: a coffee library with bags, stock and roast age, *+ New bean* reads a roaster's web page or its pasted text (or a JSON file), and a world map of your coffees' origins. *Milk*: cartons, drinks and presets; a drink on a shot takes its milk from the open carton. *Gear*: the grinder, baskets, puck screens and scales with their properties and a note for the AI; one of each kind is *in use* and goes to the profile suggestion and to *Explain this shot*; a Bluetooth scale in use switches the generator's *Stop by a Bluetooth scale* on. |
| **Info** | What each part of BenchMate does, one at a time from a list with a search; what writes to the machine and what leaves your home; the version, the machine's, the Telegram bot's and the AI's state. The full backup is in Settings → BenchMate. |
| **Knowledge** | The flavour wheel with your own coffees on it, in English and Hungarian, and Coffee water: a calculator for four recipes from distilled water and two salts. |
| **Telegram bot** | After each shot a short questionnaire (rating, taste, coffee, grind, dose, notes); `/status`, `/doctor`, `/profile`, `/profiles`, `/wake`, `/sleep`, `/explain`, `/digest`, `/bag`; notifications (ready after `/wake`, offline, backflush due, new firmware, the weekly digest) with quiet hours. Set up in Settings → Telegram. |

**Settings**, the gear at the top right, has five parts, each with its state in the list: *GaggiMate* (its address and its own web interface through BenchMate), *AI* (which services are asked, in what order, their models, a *Test*, and how many shots go with a profile suggestion), *Telegram* (the bot on or off, each message, the quiet hours, a test message) and *BenchMate* (light or dark, the default currency, your country and city for the maps, the full backup) and *Google Drive* (the daily copy of the backup there). There is no Save button: every change is saved as you make it.

| | |
|---|---|
| ![Shot viewer: the list of shots beside a shot with its pressure, flow, weight and temperature curves](docs/screenshots/shots.png) | ![Diagnose: the read-only machine health check, all checks fine](docs/screenshots/diagnose.png) |
| ![Analysis: two shots side by side over the usual of their profile, and what differed](docs/screenshots/analysis.png) | ![Your profiles with the real shots over the plan](docs/screenshots/profiles.png) |
| ![Coffee library](docs/screenshots/beans.png) | ![Gear: the grinder, basket, puck screen and scale in use, and the doses used in each basket](docs/screenshots/gear.png) |
| ![Milk inventory: the open carton, the shelf and the drinks](docs/screenshots/milk.png) | ![Insights: every shot as a dot by its execution score, with a lane per coffee under it](docs/screenshots/insights.png) |
| ![Flavour wheel: the coffees of the library on the wheel, with the number of coffees per flavour on its rim](docs/screenshots/knowledge.png) | ![Coffee water: the recipe, the litres and the grams of the two salts to weigh](docs/screenshots/coffee-water.png) |

![Coffee world map: origins tinted by number of beans, your country marked](docs/screenshots/worldmap.png)

<img alt="Settings on its AI part: the services in the order they are asked" src="docs/screenshots/settings.png" width="640">

*The pictures show the light and the dark theme, against a local mock machine and invented sample data, made by `benchmate/tests/capture_pages.py OUT_DIR --docs` (Dashboard, Diagnose, Profiles, Shots, Insights, Settings) and `benchmate/tests/capture_readme.py OUT_DIR` (Beans, Gear, Milk, the world map). None of them is made from real data.*

**AI integration (optional).** *Explain this shot* (with follow-up questions), the Insights *AI coach*, the generator's *AI suggestion*, the first grinder setting for a new coffee, reading a coffee on Beans, the coffee advice, the tasting notes' translation, the PID *Ask AI* and the milk picture search use one shared AI call. Settings → AI sets the order of the services, switches each on or off, names the models and tests them: **[OmniRoute](https://github.com/cheaper-inference/OmniRoute)**, an OpenAI-compatible gateway you run on your own network, **[Google Gemini](https://ai.google.dev/gemini-api/docs)** and **[Groq](https://console.groq.com/docs)** (the built-in order is Gemini, Groq, OmniRoute; put OmniRoute first to try it first). Keys are server-side secrets, never typed into the app; every call happens only when you press its button, and none of them writes to the machine.

## How it fits together

```mermaid
flowchart LR
  BR["Browser"] -- "HTTP :8765" --> TOOLS["BenchMate"]
  TOOLS -- "Telegram bot (optional)<br/>long polling, outbound only" --> TG["Telegram"]
  TOOLS == "one shared websocket<br/>+ HTTP shot history" ==> GM["GaggiMate"]
  BR -- "HTTP :8764 (optional)" --> PROXY["the machine's own web UI<br/>through BenchMate"]
  PROXY --- TOOLS
  UI["GaggiMate web UI"] -- "/ws" --> GM
  TOOLS --- DATA[("data/<br/>shots · archive · profiles<br/>beans · notes · settings")]
  TOOLS -. "AI calls on a button press,<br/>in the order of Settings → AI" .-> OMNI["OmniRoute gateway<br/>(your own network, optional)"]
  TOOLS -. "optional" .-> CLOUD["Google Gemini · Groq<br/>(cloud, optional)"]
```

- **One websocket to the machine.** The GaggiMate firmware keeps at most 3 websocket clients and drops the oldest. Every part of the app shares a single connection, which leaves room for the machine's own web UI; switched on in Settings → GaggiMate, that UI is also served through BenchMate on a second port (8764) and shares the same connection.
- **The Telegram bot runs inside the app.** It uses the same machine connection, coffee library and ratings as the pages, and opens no port: it polls Telegram.
- **Shot history over HTTP.** New shots and changed notes are found by comparing the machine's `index.bin` with the last run; each shot log is downloaded once into a raw archive.
- **Notes are merged, never replaced.** Ratings and notes written to the machine keep fields that other tools (the machine's own UI) wrote.

## It only writes to the machine when you ask

Everything is read-only, except these actions, each behind a confirmation:

- select a profile, switch the mode, *Start shot* / *Stop* (Dashboard);
- *Run backflush*, and the backflush cycle's *Write to GaggiMate* (Diagnose → Cleaning);
- send, edit or delete a profile (Profiles);
- *Restore* of a machine backup, item by item (Diagnose → Update and backup);
- the firmware update (after a backup) and the update channel (Diagnose → Update and backup);
- *Save & write to GaggiMate* for a shot's rating and notes (Shots); *Delete* of a shot (Shots → Viewer) removes it from this app and, only if you tick *Also delete on the GaggiMate* and answer a second question, from the machine's own history too;
- in the machine's own web UI served through BenchMate (off until switched on), its own buttons, as your own clicks there;
- in the Telegram bot: `/wake`, `/sleep` and selecting a profile after *Yes*, and the questionnaire's *Save & write to GaggiMate*.

The AI features (optional: *Explain this shot* and its follow-up questions, the Insights coach, the profile suggestion, the first grinder setting, reading a coffee on Beans, the coffee advice, the tasting notes' translation, the PID *Ask AI*, the milk picture search) never write to the machine: they only read a summary and suggest.

## Run it

No build step and no dependencies: a Python standard-library server and plain ES modules.

```bash
cd benchmate
python3 backend/server.py --gaggimate <machine-address> --port 8765
# open http://127.0.0.1:8765 (add --bind 0.0.0.0 to reach it from other devices)
```

The Python modules are in `backend/`, everything the browser loads in `web/` (the only folder the server serves). Data is kept in `benchmate/data/` (shots, raw archive, profiles, beans, notes, settings). Only private networks can reach it by default; `BENCHMATE_ALLOWED_NETS` (comma-separated CIDRs, `any` for no limit) narrows or lifts that.

## Run it in a container

A `Dockerfile` is in `benchmate/`. Build and run it with Podman or Docker (the data folder is the only thing to keep):

```bash
cd benchmate
podman build -t benchmate .
podman run -d --name benchmate -p 8765:8765 -v ./data:/app/data benchmate
```

Or use the ready-made image of each release, `ghcr.io/pusztaia/bench-mate:latest` (arm64 and amd64), in place of the build.

The machine's address is set in the app (Settings). Only private networks can reach the app by default; `BENCHMATE_ALLOWED_NETS` narrows or widens that.

## Tests

```bash
cd benchmate
python3 tests/run_all.py   # every server test (test mode: only local mocks) + the front-end engines
```

Tests never talk to a real machine: every host points at a local mock.

## Compatibility

Built for GaggiMate firmware **1.10.0** (the shot sync starts on its *shot saved* event) and 1.9.0 (shot logs `.slog` v5–v8).
- **Firmware with a cleaning schedule** (1.10.0, and nightlies after 1.9.0): the cleaning status and backflush come from the machine itself.
- **The 1.9.0 release:** the app runs one of your *Backflush* profiles and keeps its own backflush record.

## Repository layout

| Path | |
|---|---|
| `benchmate/` | **The app** (the version is `APP_VERSION` in `backend/common.py`): `backend/` (Python), `web/` (everything the browser loads), `tests/`, `profile-gen/`, `devtools/`, `project-map/`; its [README](benchmate/README.md) documents the features and [CHANGELOG](benchmate/CHANGELOG.md) the releases. |
| `docs/claude/` | Detailed notes for working on the code, area by area. |
| `docs/screenshots/` | The images above. |
| `CLAUDE.md` | Notes for working on the code with Claude Code. |
| `.github/workflows/` | The tests, and the container image built on a release tag. |

## References

- [GaggiMate](https://github.com/jniebuhr/gaggimate): the machine controller and firmware BenchMate talks to (its websocket messages, HTTP routes and shot-log format; none of its code is in this repository).
- [OmniRoute](https://github.com/cheaper-inference/OmniRoute) ([omniroute.online](https://omniroute.online)): the self-hosted, OpenAI-compatible AI gateway BenchMate can use (default endpoint `http://<host>:20128/v1`).
- [Google Gemini API](https://ai.google.dev/gemini-api/docs) and [Groq](https://console.groq.com/docs): the cloud AI services.
- [Telegram Bot API](https://core.telegram.org/bots/api): the bot's interface (long polling).
- [Podman](https://podman.io/): the container engine the author runs it with (Docker works too).
- [Natural Earth](https://www.naturalearthdata.com/) and [world-atlas](https://github.com/topojson/world-atlas): the offline map data of the coffee world map (`benchmate/web/map-data.LICENSE.txt`).
- Fonts: [Newsreader](https://fonts.google.com/specimen/Newsreader) and [Figtree](https://fonts.google.com/specimen/Figtree) (SIL Open Font License 1.1), served by BenchMate itself.

## Licence

BenchMate is licensed under **CC BY-NC-SA 4.0** (attribution, non-commercial, share alike): see `LICENSE`. Copyright (c) 2026 pusztaia. Third-party material (fonts, map data) keeps its own licence: see `benchmate/NOTICE`.
