# BenchMate user guide

For the person who uses BenchMate at the machine, and for whoever sets it up. The guide has these parts:

| Part | What is in it |
|---|---|
| This page | What BenchMate is, a short install, the first start, the screen, safety rules, common problems. |
| [install.md](install.md) | The installation in detail: Python or a container, the data folder, starting it by itself, secrets, a reverse proxy, who can reach it, update, backup and restore, moving, removing. |
| [pages.md](pages.md) | Every page and every function on it, page by page. |
| [how-to.md](how-to.md) | Step-by-step jobs: rate a shot, add a coffee, make and send a profile, log milk, clean the machine, back up. |
| [integrations.md](integrations.md) | The Telegram bot, the AI services and what each AI button sends, the machine's own interface through BenchMate. |
| [reference.md](reference.md) | Lists: command line, ports, environment variables, Settings, the data folder, refused requests, API routes, tests. |

The feature descriptions, scoring tables and diagrams are in [the app README](../../benchmate/README.md).

Contents

1. [What BenchMate is, and what it never does](#1-what-benchmate-is-and-what-it-never-does)
2. [Install](#2-install)
3. [First start](#3-first-start)
4. [The screen](#4-the-screen)
5. [The pages in one paragraph each](#5-the-pages-in-one-paragraph-each)
6. [Safety rules](#6-safety-rules)
7. [Problems](#7-problems)

## 1. What BenchMate is, and what it never does

BenchMate is a web app that runs on a computer in your home (a Raspberry Pi, a NAS, a PC) and talks to your [GaggiMate](https://github.com/jniebuhr/gaggimate) over the home network. You open it in a browser on a phone, tablet or computer. It shows the machine live, keeps every shot, scores it, stores your ratings, beans, milk and gear, builds profiles and, if you want, has a Telegram bot.

It does **not**:

- change anything on the machine unless you press a button and confirm (the full list is in the app README, *What writes to the machine*);
- send anything off your network unless you press an AI, import or picture-search button, switch the Telegram bot on or connect Google Drive for backups;
- need an account, a cloud service or an internet connection to work. Fonts and map data are served by the app itself.

## 2. Install

(The long version is [install.md](install.md).) You need Python 3.14 (the version the project is tested with) and a computer that stays on and can reach the machine. No package has to be installed.

**Straight from the folder** (good for trying it):

```bash
cd benchmate
python3 backend/server.py                          # http://127.0.0.1:8765
python3 backend/server.py --gaggimate 192.168.1.50 # your machine's address or name
python3 backend/server.py --bind 0.0.0.0           # reachable from the other devices of the house
```

`--bind 0.0.0.0` opens the app to the home network; by default only private networks (10.x, 172.16–31.x, 192.168.x, local IPv6) are let in (see `BENCHMATE_ALLOWED_NETS` in the reference).

**As a container** (good for a Pi, always on): the folder has a `Dockerfile`.

```bash
podman build -t benchmate benchmate/
podman run -d --name benchmate -p 8765:8765 -p 8764:8764 \
  -v /path/to/benchmate-data:/app/data benchmate
```

- `/app/data` is the only folder the app writes to; mount it, or every shot is fetched again after a restart.
- Port 8765 is the app. Port 8764 is the machine's own web interface *through* BenchMate; publish it only if you want that (it stays off until you switch it on in Settings).
- Keys for the AI services and the Telegram bot are read from secret files (default folder `/app/secrets/`, see the reference) or environment variables, never typed into the app.
- Run **one** copy only. A second copy would open a second websocket to the machine, and the firmware drops the oldest of its three.

Node.js is optional: the image has it, and only the Telegram bot's score lines need it.

## 3. First start

1. Open `http://<computer>:8765`. The top bar's **GaggiMate lamp** is red until the machine is found.
2. **Settings** (the gear, top right; on a phone in the menu) → *GaggiMate*: type the machine's address (`gaggimate.local` or its IP). The change is saved at once, and the lamp turns green when the machine answers.
3. Optional, same place: *BenchMate* (light, dark or like your device, the default currency for prices, your country and city for the world map), *AI* and *Telegram* (they need keys on the server, see [integrations.md](integrations.md)).
4. Open **Shots**. The first sync downloads the whole history from the machine, gently, one shot at a time, with a progress bar; later syncs fetch only what is new. A brew that ends while BenchMate runs is picked up by itself.
5. Take a first full backup: Settings → *BenchMate*. Do it before you ever restore or update anything.

## 4. The screen

- **Top bar:** seven tabs (Dashboard, Shots, Profiles, Inventory, Knowledge, Diagnose, Info), the GaggiMate lamp, the Telegram lamp (hidden while the bot is off) and the gear. On a phone the tabs are in the menu.
- **Settings** has no Save button; every change is kept as you make it.
- **Confirmations:** everything that writes to the machine or deletes something asks first, in a window with a clear title. Esc or *Cancel* does nothing.
- **Buttons** that wait for the machine or an AI service show a small spinner and are disabled until the answer comes.
- Works on a phone (iPhone 13 mini up to 16 Pro Max), an iPad and a computer, upright and sideways, in a light theme (Porcelain) and a dark one (Espresso).

## 5. The pages in one paragraph each

| Page | What you do there |
|---|---|
| **Dashboard** | Watch the machine live (gauges, five-minute graphs); switch Standby / Brew / Steam / Hot water; *Start shot* / *Stop*; see the machine's profiles and select one. |
| **Shots** | *Viewer:* every shot, its curves, phases, score, your rating and notes. *Analysis:* up to four shots side by side against the usual, averages per profile. *Insights:* scores over time, the recipe per coffee, the coffee year, a world map, the optional AI coach. *Usage:* how much coffee and milk you used, week by week, and what they cost. |
| **Profiles** | See every profile with its curve and the shots pulled with it, find where to set the grinder for a coffee, grinder, basket and puck screen, make a new one for a coffee, edit saved and machine profiles phase by phase, send one to the machine. |
| **Inventory** | *Beans:* the coffee library with bags, stock, rating, cost and a flavour wheel per coffee. *Milk:* cartons and drinks. *Gear:* grinders, baskets, puck screens, scales. |
| **Knowledge** | *Flavour wheel:* your coffees on the coffee flavour wheel, searchable, English and Hungarian. *Coffee water:* a calculator for four recipes from distilled water and two salts. |
| **Diagnose** | *Health:* the machine check, what is worth doing, the connection log, the display uptime. *Cleaning:* backflush. *PID:* heat-ups, advice, simulator, pump flow. *Update and backup:* the machine's own settings saved and put back, the firmware. |
| **Info** | What each part does, what it writes to the machine and what leaves your home. |
| **Settings** | The machine's address, the machine's own interface through BenchMate, currency, AI services, Telegram, theme, location, full backup, the daily backup to your Google Drive. |

More detail for each: the app README, *The pages*.

## 6. Safety rules

- BenchMate holds **one** websocket to the machine. The browser, the Telegram bot and the machine's own interface (when opened through BenchMate) all share it.
- A shot's note is written by **merging**: BenchMate reads the machine's note and replaces only its own fields, because the firmware replaces the whole file.
- The machine's own value wins if its note changed after you saved yours; the panel says so.
- Deleting a shot removes it from BenchMate only. It is deleted on the machine too only when you tick *Also delete on the GaggiMate* and answer a second question.
- There is no login. Keep the app on your home network; limit it further with `BENCHMATE_ALLOWED_NETS` if the house has guests or other networks. Do not forward the ports to the internet.
- The AI services get only what the button says it sends. No key is ever shown or stored by the app.

## 7. Problems

| What you see | What to do |
|---|---|
| GaggiMate lamp stays red | Check the address in Settings → GaggiMate; the machine must be on and on the same network; try its IP instead of `gaggimate.local`. The message on the pages names the address that failed. |
| The page says it cannot be reached from another device | The container needs `--bind 0.0.0.0` (the image has it) and the port published; the device's network must be in `BENCHMATE_ALLOWED_NETS` (default: private networks only). Behind a reverse proxy, set `BENCHMATE_TRUSTED_PROXIES`. |
| Shots do not appear | *Sync with GaggiMate* in the Viewer. Check the lamp first; a brew that ended while the server was off is fetched at the next sync. |
| The machine's own interface through BenchMate does not open | It is off until switched on in Settings → GaggiMate, and port 8764 must be published. A page from another site is refused by design. |
| An AI button says nothing is set up | The key is missing on the server: see [integrations.md](integrations.md). Without a key nothing is sent. |
| Telegram lamp red | Red means the token was refused, or another program is reading the same bot (only one may). Amber means connecting or Telegram unreachable. |
| A rating shows another value than you saved | The machine's note changed afterwards (its own web interface); the panel says *Changed on GaggiMate since you saved*; use *Keep mine* or *Use GaggiMate's*. |
| The Dashboard's heat-up shows *Not measured yet* after a restart | The heat-up figures are kept in memory only and are measured while the server watches the machine. |
