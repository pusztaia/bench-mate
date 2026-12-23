<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img alt="BenchMate (formerly Tools for GaggiMate)" src="docs/logo.png" width="520">
  </picture>
</p>

# BenchMate (formerly Tools for GaggiMate)

**1.5 is the main version** (`APP_VERSION` in `backend/common.py`) (the app was named Tools for GaggiMate up to 1.4): a redesigned interface for the phone, the iPad and the computer, the warm light palette, and the same machine rules as before. It lives in `benchmate/` (its README documents the features); 1.4 and 1.3 are archived (the tags `v1.4` and `v1.3`, their GitHub releases).

**New in 1.5:** a Dashboard with the machine's state in the temperature gauge, a *Shot finished* card and, on a phone, a control dock at the bottom and the pages in a menu at the top right; round gauges; Shots as a full-width list (a table, or cards on a phone) and a shot view with a result card and tabs for the details; Profiles in three panes (coffee, flavour, result) with your saved and machine profiles in a pop-up; Beans as cards or as a list; Milk with light stock tiles and carton states; Diagnose that runs its read-only health check when you open it; a Library tab with the flavour wheel; touch targets of 44 px; the warm light palette; and the name BenchMate with a new logo.

A local web app for a [GaggiMate](https://github.com/jniebuhr/gaggimate)-equipped espresso machine: a live dashboard, a machine health check and backflush, a shot viewer with ratings, a profile generator that also edits the machine's own profiles, a coffee library with a world map of where your beans come from, and a Telegram bot for the shot questionnaire, the machine's state and notifications.

It runs next to the machine on your home network (here on a Raspberry Pi 4 with Podman). Nothing leaves your network except the coffee and milk pages you choose to read, what you send to an AI service with an *AI* button (Google Gemini, or Groq / OmniRoute; only with a key set up on the server), and, when the Telegram bot is on, its messages to your Telegram chat.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/dashboard-dark.png">
  <img alt="Dashboard: mode buttons, live readouts and the Graphs chart" src="docs/screenshots/dashboard.png">
</picture>

## What it does

| Page | |
|---|---|
| **Dashboard** | Live round gauges for temperature, pressure, flow and weight, four smaller ones for pump, heater, puck flow and water, and a 5-minute *Graphs* chart that follows a running shot. Mode buttons (Standby, Brew, Steam, Hot water), *Start shot* / *Stop* (with the profile's curve in the confirmation), and the machine's profiles: view one, select it on the machine. |
| **Diagnose** | A read-only health check (8 s of samples plus your recent shots), the cleaning status (last backflush and descale, shots since, due or not) and *Run backflush*; the PID card with a simulator; the connection log and the machine's crash dump; *Backup*: the machine's profiles and settings saved before a firmware flash, and chosen parts put back (*Restore*, confirmed); *Firmware*: the versions, the update channel and the machine's own update, after a backup; a logo link to the machine's own interface through BenchMate. |
| **Shots** | Every shot from the machine, synced incrementally. *Viewer*: curves per phase, a phase table, rating and notes written back to the machine, and under each shot this app's diagnosis (the one change to try next, findings, profile check, repeatability, trends, and an *execution score* that shows where its points went) and, optionally, an AI explanation on request with follow-up questions. *Analysis*: one shot's phase figures, a comparison of up to four ticked shots and statistics over the synced shots, with pins. Both open on a list of the shots (a table, or cards on a phone). *Insights*: scores over time, recipes per coffee, the coffee year, a world map of the shots' coffees, and what the coffee cost and how many grams it was, week by week. |
| **Profiles** | A profile generator (bean, roast, flavour radar, extraction style) that sends profiles to the machine, with an optional *AI suggestion* from a coffee's shots (it also proposes the grinder's grind and RPM for the basket and burrs in use, and puts them into the profile's description), and, under *On GaggiMate*, an editor for the profiles already on the machine and a *Select* button that makes one the active profile. |
| **Inventory** | *Beans*: a coffee library with bags, stock and roast age, *+ New bean* reads a roaster's web page or its pasted text (or a JSON file), and a world map of your coffees' origins. *Milk*: cartons, drinks and presets; a drink on a shot takes its milk from the open carton. *Gear*: the grinder, baskets, puck screens and scales with their properties and a note for the AI; one of each kind is *in use* and goes to the profile suggestion and to *Explain this shot*; a Bluetooth scale in use switches the generator's *Bluetooth scale available* on. |
| **Info** | What the app can do, page by page; what writes to the machine; how syncing and the one machine connection work; the version, the machine's and the Telegram bot's state and what is stored here; coffee water recipes. The full backup is in Settings → Data. |
| **Library** | The SCA flavour wheel, searchable, in English and Hungarian. |
| **Telegram bot** | After each shot a short questionnaire (rating, taste, coffee, grind, dose, notes); `/status`, `/doctor`, `/profile`, `/profiles`, `/wake`, `/sleep`, `/explain`, `/digest`, `/bag`; notifications (ready after `/wake`, offline, backflush due, new firmware, the weekly digest) with quiet hours. Set up in Settings → Telegram. |

**Settings**, the gear at the top right, has seven parts in a side bar, in four groups: *Machine* (the GaggiMate's address and its own web interface through BenchMate; the default currency of coffee prices), *Services* (the AI services: their order, on or off, models, a *Test*, and how many shots go with a profile suggestion; the Telegram bot: on or off, each notification, quiet hours, a test message), *This device* (the theme; your location, for the maps) and *This server* (*Data*: the full backup). There is no Save button: every change is saved as you make it.

| | |
|---|---|
| ![Shot viewer with pressure, flow, weight and temperature curves and the phase table](docs/screenshots/shots.png) | ![Diagnose: the read-only machine health check, all checks fine](docs/screenshots/diagnose.png) |
| ![Profile generator with the flavour radar](docs/screenshots/profiles.png) | ![Coffee library](docs/screenshots/beans.png) |
| ![Gear: grinder, baskets and puck screens, one of each in use](docs/screenshots/gear.png) | ![Milk inventory: drinks, cartons and bottles](docs/screenshots/milk.png) |

![Coffee world map: origins tinted by number of beans, your country marked](docs/screenshots/worldmap.png)

<img alt="Settings on its AI part: a side bar of seven parts in four groups" src="docs/screenshots/settings.png" width="640">

*The pictures show 1.5 (the Porcelain light theme in its warm off-white form and the Espresso dark theme, gauge-green for actions, Newsreader and Figtree) against a local mock machine and invented sample data, made by `benchmate/tests/capture_pages.py OUT_DIR --docs` (Dashboard, Diagnose, Profiles, Shots, Settings) and `benchmate/tests/capture_readme.py OUT_DIR` (Beans, Gear, Milk, the world map). None of them is made from real data.*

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
```

- **One websocket to the machine.** The GaggiMate firmware keeps at most 3 websocket clients and drops the oldest. Every part of the app shares a single connection, which leaves room for the machine's own web UI; switched on in Settings → GaggiMate, that UI is also served through BenchMate on a second port (8764) and shares the same connection.
- **The Telegram bot runs inside the app.** It uses the same machine connection, coffee library and ratings as the pages, and opens no port: it polls Telegram. It replaced MATEbot (a separate bot that reached the machine through this app).
- **Shot history over HTTP.** New shots and changed notes are found by comparing the machine's `index.bin` with the last run; each shot log is downloaded once into a raw archive.
- **Notes are merged, never replaced.** Ratings and notes written to the machine keep fields that other tools (the machine's own UI) wrote.

## It only writes to the machine when you ask

Everything is read-only, except these actions, each behind a confirmation:

- select a profile, switch the mode, *Start shot* / *Stop* (Dashboard);
- *Run backflush*, and the backflush guide's *Write to GaggiMate* (Diagnose);
- send, edit or delete a profile (Profiles);
- *Restore* of a machine backup, item by item (Diagnose → Backup);
- the firmware update (after a backup) and the update channel (Diagnose → Firmware);
- *Save & write to GaggiMate* for a shot's rating and notes (Shots); *Delete* of a shot (Shots → Viewer) removes it from this app and, only if you tick *Also delete on the GaggiMate* and answer a second question, from the machine's own history too;
- in the machine's own web UI served through BenchMate (off until switched on), its own buttons, as your own clicks there;
- in the Telegram bot: `/wake`, `/sleep` and selecting a profile after *Yes*, and the questionnaire's *Save & write to GaggiMate*.

The AI features (optional: *Explain this shot* and its follow-up questions, the Insights coach, the profile suggestion, reading a coffee on Beans, the coffee advice, the tasting notes' translation, the PID *Ask AI*, the milk picture search) never write to the machine: they only read a summary and suggest.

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
| `benchmate/` | **The app (1.5, the main version, named BenchMate; the exact version is `APP_VERSION` in `backend/common.py`)**; its [README](benchmate/README.md) documents the features and `docs/ux-redesign/` the design. |
| ~~`tools-for-gaggimate-v1.3/`~~ | **Archived** (the folder was removed on 2026-11-15; the tag `v1.3` and its GitHub release keep it): the earlier stable version (1.3; documents every feature in detail; earlier versions are in git history): 1.2 with `server.py` split into modules, the execution score, the Copper and Parchment colour scheme, and a reworked Dashboard (the Machine view as an old espresso machine in three looks, sliding switches, a Live switch, a compact phone layout). |
| `benchmate/scripts/` | **Local only, gitignored**: the owner's install scripts (the image build for the Pi, its offline test and README). Not on GitHub. |
| `docs/screenshots/` | The images above. |
| `CLAUDE.md` | Notes for working on the code with Claude Code. |

The world map uses Natural Earth data via [world-atlas](https://github.com/topojson/world-atlas); see `benchmate/web/map-data.LICENSE.txt`.
