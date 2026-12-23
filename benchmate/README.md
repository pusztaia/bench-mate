# BenchMate (formerly Tools for GaggiMate)

> **Version 1.6.0, the first public release.** BenchMate is a local web app for the GaggiMate espresso machine: dashboard, shots, profiles, coffee library, diagnose. It is the continuation of a private 1.5.x line; its history is not published. The notes below describe the features.

What changed in each release since 1.5.35 is in [CHANGELOG.md](CHANGELOG.md).

> **Version 1.3 (archived).** 1.3 is 1.2 with `server.py` split into modules and the files sorted into `backend/` and `web/` (no change in behaviour), plus: the **execution score** (a technical score that shows where its points went), a brass-and-copper colour scheme (dark **Copper**, light **Parchment**), and a reworked Dashboard (below): the **Instruments / Machine** view switch with the Machine drawn as an old espresso machine in three looks (**Classic**, **Belle Époque**, **Steampunk**; the water tank and the group head are made of each machine's own metal), sliding switches for the view and the mode, a **Live** switch instead of the Pause button, and a compact layout on a phone held upright. Also: **Explain this shot** can propose changes to the profile's numbers (a button draws the profile now against the proposed one, another opens them as a copy in Profiles, a third updates the profile on the machine after your confirmation), the **Start shot** confirmation shows the profile's curve and turns green when the machine is ready, profiles you change or delete on the GaggiMate are remembered as **versions** so older shots keep the profile they were pulled with, and on wide screens the Dashboard's head is a single row.

BenchMate (called Tools for GaggiMate in 1.3, 1.4 and the 1.5 release candidates before rc31, and earlier GaggiMate Diagnostics) is the app. Since 1.5.69 the repository, the folders, the image, the container, the env variables (`BENCHMATE_*`) and the secrets are named `benchmate` too (before: `tools-for-gaggimate`). The image and the container are `benchmate` (the image tag is `APP_VERSION`); the source is this folder. It runs as a container (Podman) next to the home network, with its data in a mounted volume.

The top bar has seven tabs: Dashboard, Shots, Profiles, Inventory, Library, Diagnose and Info. The main ones:

1. **Dashboard** (`index.html`, formerly Diagnose): the machine live.
   - The GaggiMate address is set in **Settings** (the gear at the top right of every page, which also switches the theme: light, dark or the system's). The server saves it (`data/settings.json`, `GET`/`POST /api/settings`), and every page and server call uses it. The stack's `--gaggimate` value only applies until an address is saved. Settings also holds **Your location**, a country and a city (both suggested; without a city the capital is used), where the routes on the Beans world map start.
   - The top bar shows a **GaggiMate lamp** (a dot and the GaggiMate logo: green when reachable, red when not; the mode and address are in its tooltip) beside the **Telegram lamp** (green: the bot is reading Telegram; amber: connecting or Telegram not reachable; red: the token was refused or another program reads the bot; hidden while the bot is off); hovering a lamp says what it means.
   - The page, from the top:
     - **Live**, sized to fit the first screen (an iPad shows it without scrolling; the temperature gauge goes to 160 °C in Steam mode): the mode buttons and **Start shot** (on a computer or an iPad held sideways the mode buttons are the top of the gauges' card and *Start shot* is its foot; on a phone both are at the bottom of the screen), four gauges (temperature, pressure, flow, weight) and the *Graphs* chart of the last 5 minutes with all of them (targets dashed, shot spans shaded; the legend hides or shows a line). The weight gauge shows the scale's weight (or the machine's estimate without a scale) and the target while the running phase stops on weight.
     - **Machine state** (on a computer or an iPad held sideways: the foot of the gauges' card; Scale, Brew-by-weight, heat-up figures, only the active warnings) and **Profiles on GaggiMate** (below).
   - **Heat-up** (in *Machine state*): when the machine heats to a new target (switched on, out of standby, from steam, or a profile with another temperature), the server measures the **overshoot** past the target in °C (the peak) and the time from that peak until it is **stable at target** (within ±0.5 °C for 30 s; the whole heat-up time is in the cell's tooltip; a shot, standby or a gap interrupts it; the recovery after a shot is not measured). It is measured while Tools watches the machine: the server keeps its link open whenever the machine answers, so only a drop (Wi-Fi, machine off) interrupts it; joined during a heat-up, the time counts from then (shown with ≥). For 10 minutes after it is stable in Brew, a rise above the band reopens the same heat-up: the overshoot is the higher peak and the kept row is replaced. The measurement is kept in memory only (`HeatupWatch` in `live_watch.py`, in `POST /api/live/status` as `heatup`). **Start shot** is green while the temperature is stable: Brew, no shot, within ±0.5 °C of the target for 30 s (`heatup.stable`); otherwise it keeps its usual colour and still works.
   - **Start shot**: in Brew mode, after a confirmation, starts a shot with the profile selected on the machine (`POST /api/machine/shot` → `req:process:activate`). It is refused while the machine is not ready, something runs, or the machine reports an error-level warning (low water…). While anything runs the button is **Stop**, without a confirmation.
   - **Mode buttons**: Standby, Brew, Steam, Hot water. Each switch asks for confirmation (`POST /api/machine/mode` → `req:change-mode`). They are disabled while a shot runs (the machine would stop it) and while the machine is not ready. In Steam mode the machine starts its steam pump by itself near steam temperature, as when steam is switched on at the machine.
   - **Profiles on GaggiMate**: the machine's profiles, with the one selected on the machine marked.
     - Clicking a profile shows its pressure/flow curve by phase, the phase table and the validator.
     - *Select on GaggiMate* (asks for confirmation) makes it the active profile (`POST /api/profiles/select` → `req:profiles:select`). It never starts a brew.
     - *Refresh from GaggiMate* re-reads the list (read-only).
   - `dashboard.html` only redirects here, so old Live links still work.
2. **Diagnose** (`diagnose.html`): the machine's condition (read only), the backflush, and the **PID** section: the PID the machine has, how the heat-ups and shots went under each value, a rule-based suggestion (local) and an AI opinion on request. It only suggests; nothing is written to the machine. Heat-ups, rest ripple and shot heater figures are collected while BenchMate is running, with the raw heater, temperature and flow curves of every shot and heat-up (`data/pid-curves/`) for a more exact PID estimate. A **Model from your heat-ups** card fits the boiler (delay, climb rate, lag) to those heat-up curves and shows the PID it implies next to the one in use. Type your heater's watts in the PID section: the Kff advice then names the value (Kff = 1000 / watts). A **PID simulator** (1.5.5 onwards) lets you move Kp, Ki, Kd and Kff on sliders and see what the heater and the temperature would do in a heat-up, a shot, a target step or one of your own recorded shots; it can search the best values for the scenario shown and pin up to three runs beside the sliders. It is a teaching model: take what it shows as a direction, not a number. A **Pump flow** card (1.5.11) shows the machine's pump flow model (the flow at 1 and 9 bar and the curve), how the scale agreed with it in your recent shots, and a history of the values the machine has had. *Health* also has the **connection log** (1.5.27) and the machine's **crash dump** (1.5.31); **Backup** (1.5.28) saves the machine's profiles, settings and machine profiles before a firmware flash and puts chosen parts back with a confirmed *Restore*.
   - **Machine health**: the health check (samples the machine for 8 s and looks at the recent shots).
   - **Cleaning**: when the machine was last backflushed and descaled, the shots since, the interval and whether it is due. Firmware with a cleaning schedule (GaggiMate 1.10.0, and nightlies after 1.9.0) reports this itself; the 1.9.0 release does not, so the date is the last backflush run or marked done here (`data/cleaning.json`) or a synced shot of the backflush profile, and *due* is unknown (`GET /api/machine/cleaning`).
   - **Run backflush**: asks first (blind basket in), then the machine runs its backflush program: on firmware with a cleaning schedule its own, otherwise the profile chosen in the *Profile* list (every machine profile with "Backflush" in its name; a plain one runs as a shot); the card shows the phase and the seconds, with *Stop*. Run to the end, it is recorded and the card shows *Today*: by the machine where the firmware keeps a cleaning schedule, otherwise here (`data/cleaning.json`; the v1.9.0 release keeps no record and does not put utility runs into the shot history). *Mark as done* (only on such firmware) records a backflush made at the machine. The backflush profile stays selected, so the card offers to select the previous profile again.
3. **Shots**, with three sub-pages (Viewer, Analysis and Insights, described in their own sections below):
   - **Viewer** (`shot-viewer.html`): curves, tables, and the rating/notes editor. Shots → Viewer opens on a sortable table of your shots (cards on a phone); a row opens the shot, with ‹ List and previous / next above it.
     - Rating a new shot starts with the coffee used last and its dose filled in. When the machine's note changed after you saved, *Use GaggiMate's* or *Keep mine* settles it in one click.
     - *JSON* (at the right of the shot title) downloads the shot with its rating, as the page shows it.
   - **Viewer** shows under each shot this app's diagnosis (`shot-diagnosis.js`): technical score with its **Score breakdown** (below), the one change to try next, findings, profile check, repeatability and trends.
   - **Technical score = execution score** (`execution-score.js`): 100 minus deductions from six components in two parts, each by how long the shot spent outside its band. **Machine (70):** pump tracking 25 (a flow ceiling that holds while the pressure stays low counts as right; pressure within 1.0 bar, flow within 0.3 ml/s), brew temperature 20 (within ±2.0 °C after the first 2 s), final weight 15 (0.5 → 3 g from the profile's target), scale / brew-by-weight 10. **Puck (30):** channeling 18 (late against early flow and resistance, the two signs averaged), flow evenness 12 (jitter against a 2 s rolling median). A component with no data takes no points off, says why, and lowers the confidence to *medium*. Utility runs (`[Utility]`, `[Calibration]` profiles) and shots under 10 s are not scored. The tolerances are `EXECUTION_CALIBRATION`, set on the owner's own shots.
   - **Analysis** (`shot-analysis.html`, `analysis-page.js`): the shots synced here in three views, plus the sync. It opens on the same sortable table as the Viewer (cards on a phone), with a Compare tick at the start of each row and the ☆ pin at the end (pins kept on the server, pinned shots at the top under *Pinned*); a row opens the shot full width, with ‹ List and previous / next above it. *Shot*: the Viewer's shot chart (the same module), a table per phase with column presets, and a strip with this app's technical score (as in the Viewer) and the one change to try next. *Compare*: tick two to four shots in the list and press *Compare* in the Shot | Compare | Statistics switch (a fifth tick is refused; once a shot is ticked the shots of other profiles are dimmed): the shots overlaid, with their whole-shot figures and the difference to the first; the curve is chosen with pictogram buttons. *Statistics*: per profile and over a period, with a trend.
4. **Profiles** (`generator.html`): the profile generator.
   - *Send to GaggiMate* (1.4: on a saved profile under *Profiles*, no longer in the generator, which only has *Save*) saves a profile on the machine (asks first; a second question before replacing one with the same name), and then offers to select it.
   - **Profiles on GaggiMate**: *Edit* opens a machine profile in the editor (the list is refreshed first); *Save to GaggiMate* replaces it under its own id after confirmation, *Save a copy here* keeps a copy in Saved profiles. *Delete* removes one (not the selected one, not the built-in flush/descale).
5. **Inventory** (`beans.html` *Beans*: the coffee library; `milk.html` *Milk*: the milk cartons, the drinks made from them, consumption and cost; `gear.html` *Gear*: grinders, baskets, puck screens and scales, one of each in use).
6. **Library** (`flavour-wheel.html`): the SCA flavour wheel, searchable, in English and Hungarian (since 1.5.163 without the WCR lexicon and the varieties catalogue).
7. **Info** (`info.html`): what each page does, what writes to the machine, coffee water, privacy, this installation.
   - **Coffee world map** at the bottom: where your coffees come from. Each origin country is tinted by its number of beans and has a marker (dim when none is in stock); routes start at *Your location* from Settings (a country and a city). Scroll or pinch to zoom, drag to pan, double-click to reset; a click on a country or its chip shows that country's beans. Map data, offline: Natural Earth countries via world-atlas (`world-110m.json`) and cities (`places.json`); see `map-data.LICENSE.txt`.

The sections below describe earlier versions. Where they say `dashboard.html` (the Live page), that view is now the Dashboard (`index.html`); where they say Diagnose (`index.html`), that page is now the Dashboard, and the health check is on the new Diagnose (`diagnose.html`).

### Sharing the machine

These rules keep this app, its Telegram bot and the machine's own web UI from undoing each other's work:

- **One websocket.** The firmware keeps at most 3 websocket clients. Once a second it closes the *oldest* one when there are more. The server therefore keeps **one** shared connection to the saved machine (`MachineLink`). The live view, the health check, profile list/select/send/delete, shot notes and the Telegram bot all use it. The server holds it open for as long as the machine answers and reconnects after a drop (first after 5 s, then waiting up to 60 s while the machine does not answer), so the chart history, the heat-up measurement and the sync after a brew go on without a page open.
- **Notes are merged.** The firmware replaces a shot's whole note file on save. This app reads the current note first and replaces only its own fields.
- **The machine's newer rating wins.** A rating saved here remembers what the machine had at that moment. If the machine's note changes afterwards (the machine's web UI), the machine's value is shown and the panel says *Changed on GaggiMate since you saved*. Opening a shot reads its current note over HTTP, which takes no websocket slot; the answer is cached for 5 s and the synced copy is updated. Every read and every write also updates the synced copy, so when the machine is busy and can't be read (for example right after the Diagnose page's live view), your own saved values are not reported as changed.

### Telegram bot (replaces MATEbot)

BenchMate has its own Telegram bot, written here and modelled on MATEbot, which it **replaces** (MATEbot is retired; this app no longer has its proxy or heartbeat). After a shot the bot messages you and asks the few things you would otherwise forget; from the chat you can also check the machine, wake it, pick a profile and get the diagnosis, an AI explanation, a weekly digest and your coffee stock. It runs inside this server (long polling of Telegram: outbound only, no public address, no open port) and uses the one shared connection to the machine. The text is English.

- **Only your chat.** Commands and button presses count only from the configured chat id; everything else is dropped silently.
- **The questionnaire.** A shot that ends (new in the synced history, at least 10 s, not a backflush, not rated yet) arrives as a summary with the first question: rating ★1–5 → taste (`balanced`, `sour`, `bitter`, `sweet`, `thin`, `dry`) → coffee (the library's coffees in stock, the last used first, or a typed name) → grind (*Same*, −1, +1 or typed) → dose (*Same* or typed; the dose out comes from the machine's weight and is asked only when there is none) → notes → summary with **Save & write to GaggiMate** / **Save in BenchMate only**. The message gets the shot's score and the one change to try next when Node.js is available, and a link *Open in BenchMate* (the Viewer on that shot, `?shot=<id>`) when `BENCHMATE_PUBLIC_URL` is set. Typed values are checked like the Viewer's; the save is the Viewer's save (the coffee's dose is taken from the stock once per shot, the machine's note is merged, never replaced); a rating saved in Viewer meanwhile asks *Overwrite* / *Keep BenchMate's* first. After a poor shot (★1–2, sour or bitter) the reply adds the next step and an *Explain this shot* button; a coffee under 50 g gets one warning line. Shots that end during a questionnaire wait in a queue; no answer for 6 h drops it silently.
- **Commands.**
  - `/status` mode, temperature and target, profile, controller state, reachability. `/doctor` the Diagnose health check (one line when all is fine) plus the bot's own state (Telegram, Node, the AI services, version). `/profile` the selected profile's phases.
  - `/wake` (Brew) and `/sleep` (Standby), `/profiles` (favourites; `/profiles all` every brew profile): each asks *Yes* / *No* first. The *Yes* button works once and for 2 minutes; the machine's refusals (a shot is running, not ready) are passed on in words. After `/wake` the bot says when the machine is ready (stable at its target).
  - `/fix [id]` asks again for the latest (or that, by the number the machine gave it) shot, `/skip` drops the one in progress, `/last` the latest shot and whether it is rated.
  - `/explain [id]` the AI explanation of a shot, asked **only on request** and the same kept answer the Viewer shows; `/digest` the last 7 days (shots, averages, best shot, coffee used, the most common taste issue; no AI); `/bag` the stock, with a warning under 50 g; `/help`.
- **Notifications** (each on or off in Settings → Telegram): the questionnaire, *Ready* after a `/wake` or when the machine wakes by itself (its own schedule, its button), the machine offline for 1 minute and back, the water tank low and the scale battery low (after the machine warns for 30 s, once until it clears), backflush due (at most once a day, after 08:00), new firmware (once per version, with a link to Diagnose → Firmware: the update itself is never started from the chat), the weekly digest (off by default). During the quiet hours (default 22:00–07:00) only the questionnaire, answers to your commands and *Ready* after your `/wake` are sent; the others wait. Telegram unreachable: they are kept for up to 1 hour.
- **Set up.** The token and chat id are Podman secrets on the server, never typed into the app: `benchmate-telegram-bot-token` and `benchmate-telegram-chat-id` (mounted read-only at `/run/secrets/`), or `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` when running `python backend/server.py` on a workstation. Then Settings → Telegram → switch *Telegram bot* on (saved at once), then *Send test message*. `BENCHMATE_TELEGRAM=0` keeps the bot off whatever Settings says. A bot can be read by one program only: with MATEbot still running the lamp is red (409, "another program is reading this bot").
- **What it writes to the GaggiMate** — only after a press in the chat: Wake / Sleep and a profile select after *Yes*, and the shot note after *Save & write to GaggiMate*. Everything else only reads. No Start shot, Stop, backflush or profile send, edit or delete from the chat.
- **Outside the home network.** Telegram itself (`api.telegram.org`: the feature), and the AI service only on `/explain` or the *Explain this shot* button (and *Find a picture* on the Milk page: a website you typed, or the milk's name only to the AI to name the brand's public website). The diagnosis, the score and the explain summary are this app's own page code run by Node.js in the image; without Node those lines say so and everything else works.
- **Kept.** `data/telegram/state.json` (the update offset, a questionnaire in progress, pending confirmations, notification marks); part of the full backup, never the token.

### How the parts connect

```mermaid
flowchart LR
  BR["Browser<br/>BenchMate pages"]
  TG["Telegram"]
  WEB["Roasters'<br/>product pages"]
  subgraph PI["Server (for example a Raspberry Pi) · rootful Podman"]
    direction TB
    TOOLS["BenchMate<br/>container benchmate · :8765"]
    TDATA[("benchmate/data<br/>shots · archive · profiles<br/>beans · notes · settings.json")]
    TSEC[("benchmate/secrets (read-only)<br/>AI keys · Telegram token")]
  end
  GM["GaggiMate<br/>gaggimate.local<br/>/ws: max 3 clients"]
  UI["GaggiMate web UI<br/>(phone / browser)"]

  BR -- "HTTP :8765" --> TOOLS
  TG <-- "bot API: long polling<br/>(the Telegram bot calls out)" --> TOOLS
  WEB <-- "bean import<br/>(public HTTPS only)" --- TOOLS
  TOOLS == "1 shared /ws (MachineLink)<br/>+ HTTP /api/history (index.bin diff)" ==> GM
  GM <-- "/ws" --- UI
  TOOLS --- TDATA
  TOOLS --- TSEC
```

The data directory is a volume mounted into the container.

**Shot sync.** BenchMate reads the machine's shot history over HTTP only (no websocket slot). The machine's `index.bin` is compared with the last run, and only new shots and changed notes are downloaded. Each `.slog` is downloaded once, into the raw archive. After a brew the sync starts by itself (the server keeps the shared connection open). The Shot Viewer checks for new shots when it is opened.

**What writes to the machine.** Everything else only reads.

| From | What | Trigger |
|---|---|---|
| BenchMate · Dashboard | select the active profile (`req:profiles:select`) | *Select on GaggiMate*, confirmed |
| BenchMate · Dashboard | switch the mode: Standby / Brew / Steam / Hot water (`req:change-mode`); refused while a shot runs | mode buttons, confirmed |
| BenchMate · Dashboard | start a shot with the selected profile (`req:process:activate`, Brew mode, ready, idle, no error warning) / stop what runs (`req:process:deactivate`) | *Start shot*, confirmed; *Stop* |
| BenchMate · Diagnose | run the machine's backflush: `req:cleaning:backflush:start` where the firmware has it, else select the chosen backflush profile (a machine profile named *Backflush*), Brew, `req:process:activate` (ready, idle) / stop it; afterwards select the previous profile again | *Run backflush*, confirmed; *Stop*; *Select … again*, confirmed |
| BenchMate · Profiles | save / edit / delete a profile (`req:profiles:save` / `delete`) | *Send to GaggiMate* / *Save to GaggiMate* in the editor / delete, confirmed |
| BenchMate · Shots | shot note and rating, merged into the machine's note (`req:history:notes:save`); one shot or several (*Rate selected*), one after the other | *Save & write to GaggiMate*, confirmed |
| BenchMate · Diagnose | write the backflush guide's four values into the machine's `flush` profile (`req:profiles:save`) | the guide's *Write to GaggiMate*, confirmed |
| BenchMate · Diagnose → Backup | put the chosen profiles, groups of settings, machine profiles and empty shot notes (of the same shot: number and start time) of a backup back on the machine (never the Wi-Fi or passwords) | *Restore*, ticked item by item, confirmed |
| BenchMate · Diagnose → Firmware | the machine's own over-the-air update to the newest version of its channel, downloaded by the machine from GitHub (`req:ota-start`), after a machine backup; refused during a shot or a running update / the update channel, latest or nightly (`req:ota-settings`) | *Update to …*, two questions; the channel, confirmed |
| BenchMate · Shots → Viewer | delete a shot on the machine too (`req:history:delete`) | *Delete* with *Also delete on the GaggiMate* ticked and a second question answered |
| The machine's own web UI through BenchMate (port 8764, off until switched on in Settings → GaggiMate) | whatever that interface does, passed through unfiltered | your own clicks there |
| Telegram bot (this app) | switch the mode: Wake = Brew, Sleep = Standby (`req:change-mode`); refused while a shot runs | `/wake`, `/sleep`, then *Yes* in the chat |
| Telegram bot (this app) | select the active profile (`req:profiles:select`), only an id from the machine's list | `/profiles`, a profile, then *Yes* |
| Telegram bot (this app) | shot note and rating, merged into the machine's note (`req:history:notes:save`) | *Save & write to GaggiMate* at the end of the questionnaire |

#### Running it

The image is built from the `Dockerfile` in this folder (`podman build -t benchmate:<APP_VERSION> .`; the tag is `APP_VERSION`) and run with the data directory mounted and the secrets (AI keys, Telegram token and chat id) as read-only Podman secrets under `/run/secrets/`. How the author deploys it to a Raspberry Pi (build over SSH, a stack manager) is their own setup and not part of this folder.

Local-first diagnostic dashboard for GaggiMate shot logs. The local bridge downloads shot history and reads the **profiles stored in GaggiMate itself**. No separate profile JSON import is required.

## What changed

**The 1.4 look.** Two themes, **Porcelain** (light: cool ceramic white, espresso ink) and **Espresso** (dark), with the pressure gauge's green for actions and the current selection and its red for errors; headings and the live figures in Newsreader (tabular numerals), text and controls in Figtree, both served from `web/fonts/` (SIL OFL, no request leaves the home network). Built for an iPhone 16 Pro Max and an iPad (10th generation), upright and sideways: safe areas, 44 px touch targets, no horizontal scroll. The Machine view's drawing stays brass and copper in a dark frame. Colours live only in `web/theme.css`; `tests/capture_pages.py` checks every page on the four devices.

1.2 has a new look, the machine's instrument panel (1.3 recolours it in brass and copper: a dark **Copper** and a light **Parchment** theme, copper-orange for actions and the current selection; the Machine view's drawing is always dark, in both themes): a dark and a light theme with the pilot lamp kept for actions and the current selection, the Archivo font (`fonts/`, SIL OFL, replacing Barlow), live readouts on the Dashboard and Diagnose drawn as a big figure over a straight scale instead of arc gauges, states shown as small lamps, and the app icons in the same colours.

After a design review of every page, 1.2 also brings:

- **Dashboard:** a readable *Stop* button, a quiet *Live* status (the details on hover), steadier chart scales when idle, phone fixes (the whole profile list, the phase table, gauge labels that no longer collide).
- **Shots → Viewer:** a normal phase end (time or target reached) is no longer red, only a stop by hand (amber) or the safety stop (red); compact phase names above the curves, so the chart fits the first screen; the coffee in the shot list (search finds it too); on a phone the list folds to the open shot. **Explain this shot** (optional, needs a Gemini API key on the server): on request, Google Gemini says in a few sentences what happened, how it links to the taste and what to try next; the answer is kept with the shot (see *Explain this shot* below).
- **Shots → Analysis:** the sync row, the library, the shot, compare and statistics views (see *Analysis* below); on phones the library is a sheet above the shot, the table scrolls sideways inside its box.
- **Shots → Insights:** *Holding high.* instead of *Dipping.* for a still excellent week, both figures in the headline; the recipe one row per coffee; how many shots have a library coffee (the map sees only those); the coffee year from your first shot; tap tooltips. **Coffee spend:** what the coffee of your shots cost and how many grams it was, week by week, stacked by coffee (cost: dose × the coffee's price ÷ its pack size, for the shots whose coffee has a price; how many that is stands above the figures; the grams of the others are grey); a table view.
- **Beans:** the stock first, the facts under *Details*, the last dose (from a rated shot or an older hand entry); old coffee amber, not red; a running-low note; a **default currency** in Settings → Coffee for prices without one. Each coffee with tasting notes shows a small **flavour wheel** in its head; a tap opens the large wheel (zoom into a family, the notes found on it listed with their path, the others as plain tags). The wheel is the SCA Coffee Taster's Flavor Wheel's hierarchy, in **English or Hungarian** (a switch in the wheel's window, kept per device); a note the wheel does not name (mango, bergamot ...) lights its nearest group and says "group"; picking a note shows where it sits, the words roasters write for it and what is inside it. The **Library** page (`flavour-wheel.html`, from the wheel's window and from Info) is the same wheel large, searchable in English and Hungarian words. The wheel is read only. `devtools/build_flavor_data.py` builds `web/flavor-data.js` from the wheel's source file and `devtools/flavour-aliases.json`; the source file is not in the repository. The coffee editor's **Translate to English** (with an AI set up in Settings → AI) turns the tasting notes into English, so the wheel can read them; only the notes' text is sent, and the result is kept only when you press Save.
- **Profiles:** four steps (coffee, flavour, name, *Save or send* with *Save* first and the JSON in a menu), the result at the right, *Profiles* (saved here | on GaggiMate) below one pencil per row; Send, Select, Download, Rename and Delete are in the editor dialog (⋯ menu); the flavour sliders work on phones; the ratio written 1:2.30.
- **Diagnose:** when every check is fine, one line with a lamp per check (details on request); *Mark as done* also when the machine does not answer; the guide's *Write to GaggiMate* is a plain button with a red confirmation; the guide's steps folded.
- **Info:** what writes to the machine right under *This installation*; cards fold on phones.
- **A note the machine does not serve is not "no note"** (also in 1.1): firmware 1.9.0 answers a missing note file with its web page, and another device at the address may answer 404; for a shot known to have a note this now counts as "could not be read", so the synced note and the rating saved here are kept.

### Explain this shot (Google Gemini, optional)

Under each shot's diagnosis, *Explain this shot* sends that shot's summary — the diagnosis, each phase's figures, the curve thinned to a point a second, your rating and notes, the coffee, the profile's phases and the grinder, basket, puck screen and scale in use now (Inventory → Gear, with their notes); no address, no raw samples — to Google Gemini, only when you press it. The answer (a headline, what happened, how it links to the taste, up to three things to try, a caveat) is checked and kept in `data/explanations/<id>.json`; *Ask again* asks once more, and the panel says when your notes changed since. Under the answer you can ask up to 8 follow-up questions about the same shot (*Why?*, *What should I change first?*, *Grind, dose or profile?*, *Explain it simpler*, or your own): each sends the same summary, the explanation and the questions and answers so far, and the conversation is kept with the explanation until *Ask again*. It never writes to the machine.

- **The key:** `GEMINI_API_KEY`, or a file named by `BENCHMATE_GEMINI_KEY_FILE` (as a Podman secret: `benchmate-gemini-api-key`, mounted read-only at `/run/secrets/benchmate-gemini-api-key`; as a secret of your own Podman stack). Without a key nothing is sent and the panel says so.
- **The model:** `BENCHMATE_GEMINI_MODEL` (default `gemini-3.8-flash`). When it is busy (HTTP 503 "high demand" or 429) it is asked again after 2 s and 5 s, then `BENCHMATE_GEMINI_FALLBACK_MODEL` once (default `gemini-3.5-flash-lite`, `none` switches it off); the answer names the model that wrote it.

### AI coach (Shots → Insights, Google Gemini, optional)

Pick a coffee on Insights and the *AI coach* panel asks Google Gemini about it — only when you press *Ask Gemini*:

- **Dial in this bag:** the newest 3–6 shots of the bag in use (the shots its stock was taken by; else the coffee's newest), each with its summary, phase figures and diagnosis. The answer: what changed from shot to shot and what it did to the cup, and a recipe for the next shot with one thing changed (highlighted).
- **Review this coffee:** up to 60 of the coffee's shots, summaries only. The answer: the best recipe so far and the shots it rests on, what hurt the others, what to watch.

The panel says what is sent before you press (no address, no raw samples, no curve); fewer than 3 shots sends nothing. The answer is checked (the recipe's figures in sensible ranges, only shots that were sent) and kept in `data/coaching/<coffee>-<mode>.json`; the panel says when new shots or ratings came in since. The same key and model as *Explain this shot*; the Gemini call for both is `gemini_client.py`. It never writes to the machine.

### Profile suggestion (Profiles, Google Gemini, optional)

Open a library coffee in the generator (Beans → *Create profile*) and the *AI suggestion* panel in step 1 asks Google Gemini for the generator's settings — only when you press *Suggest with Gemini*:

- **No shots yet** (or fewer than 3): the coffee alone — origin, process, roast, the roaster's tasting notes and recipe — with the generator's current settings and its archetype ranking.
- **3 or more shots of the coffee:** also the newest 3–6 (of the bag in use, as the AI coach's *Dial in*), each with its summary, phase figures and diagnosis; the answer adds a grind advice.

The answer — an archetype, ratio, a dose chosen for the coffee and the basket in use (with its reason and the basket's range on its own line), the intended cup and corrections to the bean's estimated flavour (at most ±2 per axis) — is checked and kept in `data/profile-suggestions/<coffee>.json` and shown as the changes against your settings. *Apply* loads it into the steps (the profile is built by the generator as always), *Undo* brings your settings back until you change something by hand. The panel says when new shots, ratings or coffee details came in since. Saving and sending stay step 4's *Save* / *Send*; the suggestion itself never writes to the machine. The same key and model as *Explain this shot* (`gemini_client.py`).

V1.5.0 adds a **coffee library** (`beans.html`, the *Beans* tab): an inventory of the coffees you have, in the spirit of the Library/Beans tab of gaggiuino-local-profiler (independent implementation).

**Rating your coffees and coffee advice (1.3.9, *Inventory* → *Beans*).** Each coffee card has a *My rating* row (1-10; the same number again clears it) and a *Taste details* fold with six optional marks (acidity, body, sweetness, bitterness, aftertaste, balance: how strong you find it, not how good); the list sorts by rating. With three coffees rated, the *Coffee advice* panel above the cards asks the AI of *Settings → AI* what to look for and what to avoid, a list of what to search for (country, region, process, variety, roast, altitude, flavours: to type into any roaster's search yourself, with or without a web search), and, from the roasters you list there (name and website, saved), which products to check (a Google Search; check them on the roaster's page). It sends only the coffees' properties, your marks and the roasters, only when you press *Suggest*, and never anything to the GaggiMate.

**Milk inventory (1.3, the *Inventory* tab → *Milk*).** For the milk of the cappuccinos and cortados: the cartons in the house (name, volume, best-before date, optional price), and a drink logged with one tap. *Cortado* (50 ml) and *Cappuccino* (85 ml) are the presets (editable under *Edit drinks*, up to 8, plus *Other* with any amount). A drink takes its milk from the open carton, then from the sealed carton that expires first; a drink larger than what is left takes the rest and the remainder from the next carton. *Out of milk* closes a carton by hand (what was left is not counted as used); *Undo* takes a drink back (and opens the carton it had emptied again). The page shows the milk used a day (14 days) and a week (12 weeks), the drinks by kind, and the cost (this week, this month, per drink, in all — a carton without a price costs nothing here and is counted as *no price*, never as free; two currencies are shown apart). **Several cartons at once:** the *New carton* form has a *How many* field (up to 24 identical cartons). **Stock** shows each milk type with its cartons drawn as brass bottles: capped and full while sealed, open and filled to what is left once started, faint when empty, with "3 full · 1 started", eight to a crate like a shelf. The **Cartons** list shows identical sealed cartons on one card ("Sealed × 3": *Open* opens one, *Edit* changes them all, *Delete one* / *Delete all*), open cartons on their own and the used-up ones folded away. The price of a carton is a unit price (per carton): with several made at once, each gets it. **A drink on a shot:** in the Shot viewer's *Rating & notes* card a *Milk drink* row (Cortado, Cappuccino, …) tags the shot: a shot is a double, two drinks, so the tag takes the milk of two (2 × Cortado = 100 ml, 2 × Cappuccino = 170 ml; the Milk page counts it as two drinks) from the inventory (the Milk page lists it as "shot #id"), changing or tapping it again gives the milk back. The two drinks are pictures (a cortado glass, a cappuccino cup; other drinks keep their name), and a *Milk* choice beside them takes the milk from one milk name only (*Automatic* is the open carton, then the one that expires first; what that milk cannot give is not counted against another brand). It is kept on this server only and is **not** written to the GaggiMate. The data is `data/milk/<id>.json` (a carton), `data/milk-log.json` (the drinks) and `data/milk-settings.json` (the presets), part of the full backup. A milk can have a **logo** (a carton's dialog): *Choose a picture…*, or *Find a picture* (only on that button). Type the product page in the carton's **Website** field (for example an Oatly or Alpro product page) and Tools reads that public page and offers its product picture and logos, no AI involved; with no website, the milk's name goes to Google Gemini, which names the brand's website, and Tools reads its logo pictures. You pick one; the browser shrinks it before it is saved. Logos are kept by milk name in `data/milk-logos.json` and shown on the cartons and the stock. Apart from that button the milk is never sent anywhere, and nothing is written to the GaggiMate.

- **Import from a roaster's web page.** In *+ New bean* (since 1.5.66; a separate *Import* button before), paste the product page address and press *Read page*; the server reads the page once and fills the fields you left empty (what you typed stays): name, roaster, origin countries (several = blend), region, farm, producer, variety, process, altitude, tasting notes, roast, harvest, pack size, price, image, and the shop's recipe if it has one (dose, ratio, temperature, time). It reads schema.org JSON-LD, attribute tables, `Label: value` text and accordion layouts, in English and Hungarian. Nothing is saved until you check the draft and press *Save*. If a shop blocks automated requests or builds the page with JavaScript, paste the page text instead — the same reader handles it. Only public web addresses are fetched (local/private addresses are refused).
- **Inventory.** Each bean holds bags (roast date, weight, batch/lot, opened date, status). The first open bag is the one in use; a rated shot takes its dose from it (the bean's own dose if set) and opens the next waiting bag when it runs out (the hand-taken *Use 18 g* button was removed in 1.5.130). Cards show the origin, a link to the roaster's product page (if the coffee has one), tasting-note tags, when the coffee was roasted and how many days old it is, a stock bar with the grams left (and, beside "+1 bag waiting", how many days ago each waiting bag was roasted, `?` when it has no date) and a roast-freshness badge (resting / peak / fading / old). The editor's **Roast date** field sets the roast date of the bag in use; a coffee without bags keeps the date itself. The **Brew recommendation** takes the dose, the ratio (written like `1:2.25`) or the yield, the temperature and the time; give the ratio or the yield and the other one is worked out from the dose. Search, *In stock / All / Out of stock / Disabled* views, sorting, and a summary of beans in stock, coffee left, open bags and beans at peak. A bean can be disabled without deleting it.
- **Cost per double shot.** With a price, the card shows what one dose (a double shot) costs: price ÷ pack size (or, without one, the weight of the bag in use; a bag in use with a price of its own: that price over its weight) × the bean's dose (18 g by default), in the bean's currency.
- **Bean → profile.** *Create profile* opens the profile generator with the bean's base process and fermentation, roast level, bean age (from the bag's roast date), dose and ratio, and names the profile after the bean.
- Storage: one JSON file per bean under `data/beans/` (inside the mounted data directory).

V1.5.0 also lets you **rate a shot** — in the Shot Viewer (the shot's card at the top → *Edit*); the note is kept here:

- Stars (1–5), the coffee from the library, ground coffee (g; filled from the bean's recipe when you pick it), yield, taste balance, grind and tasting notes.
- **Save** keeps the rating in `data/notes/<shot id>.json` and shows it over the machine's own note wherever the shot is opened. The ground coffee is taken from the chosen bean's bags (open bag first, then the next one). Each shot is counted once: saving it again, with another dose or another coffee, first gives the earlier amount back.
- **Save & write to GaggiMate** (asks for confirmation) also writes the note to the machine (`req:history:notes:save`). The machine's current note is read first and only the fields filled in here replace it, so notes made in the GaggiMate web UI are kept. The firmware copies the rating into its shot list. Every page writes to the machine saved in Settings (since 1.5.36 a request naming another host is refused). After the write the shot list shows the new rating and yield at once, as the firmware copies them into its index.
- **Several shots at once** (Shot Viewer: *Select* → *Rate selected*, `POST /api/shots/notes/batch`, up to 50 shots): only the fields filled in change on each shot, the rest of its note stays. The dose is taken from stock once per shot. *Save & write to GaggiMate* writes the shots one after the other, after one confirmation; each shot's result is listed.

V1.4.0 was a visual and UX redesign; the server API and diagnostic logic were unchanged from V1.3.9.

- **One design system for every page.** `theme.css` holds the colour tokens (a dark "roast" theme and a light "porcelain" theme), the system font of the device (SF Pro on Apple screens; nothing is downloaded), iOS-style soft 18/12/10 px radii, the shared app bar and the page header. Each page aliases its own CSS variable names onto the `--gm-*` tokens, so colours are defined in one place. Chart series use fixed data colours everywhere: pressure blue, flow teal, scale/weight violet, temperature red; the crema-gold accent is reserved for actions and the current selection.
- **Shared navigation.** A sticky app bar (Diagnose, Live, Shots, Profiles, theme toggle; V1.5.0 adds Beans) replaces the per-page link cards; on phones it is a menu at the top right, with Info and Settings. `shell.js` is the single theme-toggle implementation and broadcasts `gm-theme-changed` so SVG charts re-render.
- **Diagnose (`index.html`):** controls grouped into *Machine* and *Shot to analyse*; the six summary cards became one instrument-style readout strip with large condensed numerals; sentence-case labels throughout.
- **Live (`dashboard.html`):** both gauges share one instrument panel and now have scale ticks and labels, a target marker and large readouts; the dials are drawn immediately, before the first reading arrives; a pulsing dot shows the live connection.
- **Shots (`shot-viewer.html`):** quieter shot list, phase badges readable in both themes, temperature drawn in the temperature colour instead of the UI accent. The shot chart is larger and no longer crowded: the plot area has its own height (`data-plot-h`) and the phase/stop badges stack above it instead of eating into it (main plot ≈440 px instead of ≈260 px at desktop width). Charts are drawn at their real pixel width, so labels stay readable on phones, and they redraw when the window or fullscreen size changes.
- **Profiles (`generator.html`):** numbered steps, display-style metrics, a radar with distinct colours (bean teal, intended cup gold, archetype dashed, prediction violet) and side labels no longer clipped; restyled saved/machine profile lists and editor dialog. The saved-profile editor shows a live pressure/flow chart of the profile being edited, with phase boundaries and names.
- Layout fixes: no horizontal page scroll on phones (grid tracks use `minmax(0,1fr)`), visible keyboard focus, `prefers-reduced-motion` respected.

**GaggiMate firmware 1.9.0 compatibility** (checked against firmware 1.9.0):

- `.slog` **v8** (what 1.9.0 records) is parsed; it is the v7 30-byte record plus new system-info bits (`process_is_brew`, `target_is_volumetric`, `phase_has_volumetric`, `active_scale_connected`). The legacy hardware-scale v6 (26-byte records with a 16-bit tick) is parsed too. Exit reasons 8 (`hold_released`) and 9 (`target_ratio`) are named.
- **Hardware scale:** the shot diagnosis and Machine Health scale checks use the source-neutral `active_scale_connected` (falling back to the Bluetooth bit for older shots), so a hardware scale is no longer reported as a missing or unstable scale. The Live page shows the active scale source (`scaleSource`: hardware / Bluetooth / flow estimate) and its weight, and keeps the old Bluetooth display on older firmware.
- **Ratio stop targets** (`{"type":"ratio","value":2}` = stop at yield / profile `dose`): understood by the profile validator (counted as a weight stop; warns when the profile has no dose), by the final-weight target (ratio × dose), by Machine Health, by the Live profile table and by the profile editor. Generated profiles now include the `dose`.
- **Profile writes:** sending requires a profile `type` (the firmware would otherwise save an empty profile), the built-in `flush` / `descale` profiles cannot be deleted, and the editor keeps "simple" pump phases (`"pump": 80`, pump power %) as a number instead of turning them into a pressure/flow object.

V1.3.9 was a straight copy of V1.3.8 (no application changes, only version strings bumped). The Podman deployment (`rpi4-podman/stacks/gaggimate-diagnostics/`, tag in `gaggimate-diagnostics.env`) builds the newest directory (now V1.5.0) as `gaggimate-diagnostics:1.5.0` (see `rpi4-podman/README.md` section 2); it is the only deployment.

V1.3.8 adds support for GaggiMate firmware **1.9.0**'s expanded `evt:status`/OTA protocol: Machine Health and the Dashboard now surface the `warn` array (active machine warnings: water/flush/switch/scale/temperature, with configured severity) and the `sys` object (display system state — starting/waiting/ready/updating/autotuning/mismatch/error — plus its message and controller error code). Machine Health scores active, non-ignored warnings as part of its passive assessment. The server also decodes the new `evt:ota-progress` event (`phase` 0–5, `progress` percent; `phase === 5` means the OTA failed and the device kept its current firmware), exposed the same way as the existing `res:ota-settings` snapshot. The Shot Viewer now plots the cumulative water-pumped series (`water_pumped_ml`, already parsed from v7 `.slog` files since V1.3.4, but not previously shown).

V1.3.6 adds a **Dashboard** page (`dashboard.html`, linked from the main navigation): a live view of the machine similar to GaggiMate's own screen, showing current vs. target temperature and pressure, machine mode and active brew phase, Bluetooth scale status, and the full detail of whichever profile is currently selected on the machine (matched by the live `puid` against the cached profiles this server already reads via `/api/profiles`). It polls a new passive endpoint, `POST /api/live/status`, roughly every 2 seconds; the backend (`fetch_live_status` in `machine_ws.py`) opens a brief WebSocket connection to `/ws`, listens for `evt:status` for ~1.5s, and merges every message received into one snapshot — this transparently supports both the 1.8.x firmware line (a single combined `evt:status` message) and 1.9.0 / `gaggimate-master` (which splits the same fields across two `evt:status` messages) without any firmware-version branching. Like Machine Health, this never sends any command to the machine — read-only telemetry only. See "Dashboard" below.

V1.3.5 adds a **Shot Viewer** page (`shot-viewer.html`, linked from the main dashboard): a visual shot viewer (written from scratch in 1.4). On open, it automatically loads every shot already parsed by this diagnostics server (`GET /api/shots` + `/api/shots/<file>`, the same `data/shots/` cache the main dashboard uses) — no separate import step needed for shots already synced or imported. You can also load additional `shot-<id>.json` files via drag-and-drop, a file picker, or an entire folder. Browse synced pressure/flow/temperature/weight charts with phase and stop-reason badges, shot playback, a per-series legend, and a per-phase stats table (Standard / System Info views, Start-End / Avg / Min-Max aggregation). It reuses the existing `/api/shots*` endpoints read-only and shares no code or state with `app.js`'s diagnostic engine. See "Shot Viewer" below.

V1.3.4 adds `.slog` **v6/v7 shot-log support**: `parse_slog` now dispatches on the header's version byte across v5-v7 rather than hard-requiring v5. v6+ store elapsed sample time as milliseconds directly (u32) instead of a sample-index tick, and v7 appends a cumulative water-pumped field (`water_pumped_ml` in the parsed sample, 0.1 ml resolution). Older v5 archives still parse unchanged; a version outside v5-v7 still raises a clear `unsupported slog version` error instead of misreading bytes.

V1.3.3 adds a **Profile Generator** page (`generator.html`): given bean roast/process/fermentation and an intended cup flavour, it builds a full GaggiMate extraction profile (phases, pressure/flow/temperature curve) using the same engine as the standalone `gaggimate-profile-gen` tool (vendored here as `profile-engine.js`, unmodified). Generated profiles can be downloaded, copied, or saved to this server's `data/profiles/generated/` directory. Since V1.3.9, profile JSON files can also be uploaded into that list. Generated or saved profiles can be sent to the physical GaggiMate, and profiles can be deleted from the machine. Every one of these machine writes is an explicit, confirmed action. See "Profile Generator" below.

V1.3.2 adds a **Trends** panel: technical score, temperature-offset stability, flow-tracking MAE and weight-vs-target are plotted across recent shot history (not just shots from the same profile), with a simple improving/declining/stable read on each metric. It reuses the existing per-shot diagnosis (`diagnoseShot`) — no new scoring logic, no backend changes.

V1.3 added a **raw shot-log archive** on top of the Machine Health and shot diagnostic modules. The archive keeps the original GaggiMate `.slog` bytes unchanged so a shot can be reopened and analyzed later, even when the espresso machine is offline. Machine Health remains passive and does not start the pump, heater, autotune or any brew process.

Profiles are still sourced from the machine through GaggiMate's documented WebSocket API:

```text
ws://<gaggimate>/ws
req:profiles:list
res:profiles:list
```

The dashboard caches those machine profiles locally under `data/profiles/`, then automatically matches each shot by `profile_id`; if that is unavailable, it falls back to an exact profile-label match.

The profile selector remains available only as a manual override among **profiles fetched from the GaggiMate**.

## Machine Health

Click **Machine Health** to run a passive check. The score only includes tests that are actually measurable in the current state; a test marked **Not tested** is excluded rather than treated as a fault.

Machine Health checks:

- live GaggiMate WebSocket connectivity
- brew-temperature stability, target MAE and offset from recent shots
- pressure-sensor idle zero offset and noise, only when the machine appears idle
- pump/flow target tracking from recent flow-limited shot segments
- Bluetooth scale connection stability across recent shots
- brew-by-weight activation rate for machine profiles with volumetric targets
- display/controller firmware versions and update availability via `req:ota-settings`

The live WebSocket `fl` value is sanity-checked and is not used for scoring if it looks invalid. Flow health is primarily derived from shot-history telemetry to avoid false machine faults.

## Raw shot-log archive

Click **Sync from GaggiMate** on Shots → Analysis to make a local, read-only archive of every currently available, non-deleted shot on the GaggiMate. This is intentionally different from the parsed JSON cache: the archive preserves the original binary log for future re-analysis.

Archive layout:

```text
data/shot-archive/
├── index.bin              # latest original GaggiMate history index
├── manifest.json          # searchable metadata + SHA-256 hashes
├── shots/
│   ├── 000001.slog        # original bytes, unchanged
│   └── 000002.slog
└── notes/
    ├── 000001.json        # original notes payload, when available
    └── 000002.json
```

The archive sync is deliberately gentle:

- requests are sequential; no parallel shot downloads
- already archived `.slog` files are skipped
- default pause is 200 ms after a newly downloaded shot
- the normal HTTP retry/backoff logic is retained
- nothing is deleted or modified on the GaggiMate
- the archive does not depend on the current parser version; future `.slog` versions are still stored if they carry the GaggiMate SHOT magic
- SHA-256 and byte size are recorded in `manifest.json` for integrity checking

Use the **Local shot-log archive** selector and **Open archived shot** button to parse and analyze an archived shot later. Parsing happens on open; the raw `.slog` remains unchanged. If a future GaggiMate firmware changes the log version, the file remains safely archived even if the current analyzer needs a parser update before it can open it.

Deleted shots that are already gone from GaggiMate storage cannot be recovered; the manifest reports deleted index entries separately.

## Trends

Click **Load trend history** to pull recent shots (10 / 20 / 40 / all, selectable) and plot them across time, regardless of which profile each shot used:

- technical score
- brew temperature stability (standard deviation)
- pump-flow target-tracking MAE
- final weight vs profile target

Each metric gets a simple **improving / declining / stable** read by comparing the first third of the loaded history against the last third. This is a coarse signal meant to flag slow drift (e.g. a machine or grinder change) between deliberate Machine Health checks — it does not replace Machine Health or the per-shot diagnosis, both of which remain the source of truth for a single shot.

## Profile Generator

Open `generator.html` (linked from the main dashboard) to build a new GaggiMate extraction profile from bean and cup characteristics, instead of just diagnosing existing shots:

- pick roast, bean age, base process and fermentation; the tool computes a bean flavour baseline and lets you drag an "intended cup" flavour target on a 10-axis radar
- pick (or accept the recommended) brew ratio and extraction archetype (Traditional Italian, Modern Sweet, Lever Style, Nordic Clarity, Turbo Shot, Syrupy Body, Cafe Allrounder, Adaptive Dynamic, Bloom & Decline — wetting, low-pressure saturation, a pump-off bloom, then a declining finish; recommended first for light washed and carbonic coffees)
- the generated phases, pressure/flow curve and raw GaggiMate JSON update live as you adjust any input

The generator uses the same `profile-engine.js` as the standalone [`gaggimate-profile-gen`](../gaggimate-profile-gen) tool — vendored here unmodified, so a bug fix to the extraction model needs to be applied in both places until/unless they're unified.

The generated profile can be downloaded as JSON, copied to the clipboard, or saved to this server's `data/profiles/generated/` directory via the **Save** button (called *Save to diagnostics data* before 1.5.0) (`POST /api/profiles/generated`, listed via `GET /api/profiles/generated`). The "Saved generated profiles" list below the generator lets you **download** (`GET /api/profiles/generated/<file>`), **rename** (`POST /api/profiles/generated/rename`) or **delete** (`DELETE /api/profiles/generated/<file>`) any previously saved file.

**Send to GaggiMate** (1.4: a saved profile's button under *Profiles*; `POST /api/profiles/send`, `send_profile_to_machine` in `machine_control.py`) writes the generated profile onto the physical machine via the `/ws` API's `req:profiles:save`. It is the only path in this app that writes to the GaggiMate, and it runs only after the user confirms. Before saving, it fetches the machine's profile list. If a profile with the same label already exists, nothing is written and the endpoint answers `409` with the existing id; the page then asks whether to overwrite, and only a second request carrying that `overwrite_id` replaces it. A new profile is sent without an `id` so the firmware assigns its own short id. The profile is saved, not selected or brewed. After a successful send, the server refreshes the local `data/profiles/` cache.

**Upload JSON file…** (above the saved list) reads one or more profile `.json` files in the browser. It checks that each has a `label`, a non-empty `phases` array and a numeric `temperature` (60–110 °C), then stores it through the same `POST /api/profiles/generated` as a generated profile. If a file with the same name already exists, you are asked before it is overwritten. Each saved or uploaded row has an **Edit** button. It opens a modal editor for the name, base temperature, description and every phase: name, phase type, duration, temperature, pump target, pressure, flow, transition type and duration. Stop targets are entered as comma-separated `type>=value` / `type<=value`. Phases can be added, reordered or removed. A **Raw JSON** toggle edits the whole file directly. Above the form, a live pressure/flow chart (computed by the engine's `buildCurveFromJsonPhases`, the same as the generator's own curve) redraws on every change — durations, pump values, transitions, added/moved/removed phases, and Raw JSON edits — with phase boundaries and names marked; its maximum time is the sum of phase durations, since stop targets can end phases earlier. Fields the form doesn't show (e.g. `valve`, `adaptive`) are kept unchanged. **Save** overwrites the same file under `data/profiles/generated/`, and **Save & send to GaggiMate** saves and then runs the send flow below. Each row also has a **Send** button that goes through exactly the same confirmed send flow as above. `id`, `selected` and `favorite` from an exported machine profile are never sent back.

**Profiles on GaggiMate** lists the cached machine profiles (`GET /api/profiles`). **↻ Refresh from GaggiMate** re-reads them (`POST /api/sync/profiles`). **Edit** opens one in the profile editor (the list is refreshed first): *Save to GaggiMate* replaces it on the machine under its own id after confirmation (`POST /api/profiles/send` with `edit_id`; it may be renamed, but not to another machine profile's name; the built-in flush/descale profiles are not edited here), *Save a copy here* keeps a copy in Saved profiles. If it is the selected profile, the next shot uses the new version. **Delete** removes one from the machine after confirmation (`POST /api/profiles/machine/delete`, `{id}` → `req:profiles:delete`). The server re-checks that the id still exists, and refuses to delete the profile the machine reports as `selected`. The cache is refreshed afterwards.

Every other feature of this app stays read-only against the machine.

## Shot Viewer

Open `shot-viewer.html` (linked from the main dashboard) for a purely visual, standalone way to browse shot logs — as opposed to the main dashboard, which pairs telemetry with the diagnostic engine's findings and recommendations:

- **on open, it shows every shot this server already has at once** (`GET /api/shots`, `data/shots/`), **then checks the GaggiMate for new and changed shots in the background** and refreshes the list when something changed. **Sync with GaggiMate** does the same on demand. If the page is opened standalone (e.g. via `file://`, with no server behind it), this fails silently and the page falls back to manual loading only.
- **Select** → pick several shots → **Rate selected**: one form for all of them. Only the fields you fill in change on each shot; the ground coffee is taken from the chosen coffee once per shot. *Save & write to GaggiMate* writes them one after the other, after a confirmation.
- Shots deleted on the machine stay here with a *deleted* tag.
- **Rating:** the shot's card (1.4: one card above the chart, with the profile name, the coffee, the PID, the numbers and the rating row) shows it as a star with the number in it (an empty star: not rated); give it in *Add details* / *Edit*. The editor also records the **basket** and the **puck screen** the shot was pulled with (from Inventory -> Gear; the ones in use now are offered for a shot you rate for the first time, an older rated shot stays empty until you choose); they are written to the machine's note like the grinder RPM and *Explain this shot* uses them. **Write to GaggiMate** on the card writes the saved rating and notes to the machine, after a confirmation. *Add details* / *Edit* opens the full form.
- **Unrated** next to the shot count shows only the shots without a rating. ↑/↓ (or k/j) move through the list. On a phone, tapping a shot scrolls to it.
- If you haven't picked a shot yourself, a new shot from the sync is opened.
- open one or more *additional* `shot-<id>.json` files via file picker, drag-and-drop, or an entire folder
- a searchable, sortable list of the shots (a table, or cards on a phone; since 1.5.56 instead of the sidebar)
- synced multi-panel SVG charts (pressure/flow/weight, and a separate temperature panel) with a crosshair tooltip, phase-boundary bands, and phase-name/stop-reason badges
- a legend with per-series show/hide toggles and utility toggles for phase names and stop badges
- shot playback (animates the crosshair across the full shot duration) and fullscreen
- a per-phase stats table with Standard and System Info views, and Start/End, Avg, or Min/Max aggregation modes, with click-to-jump phase navigation

This page has no external dependencies and does all parsing in the browser — files you open manually are never uploaded anywhere; only its own `GET /api/shots*` calls to this same server are read-only network requests. It shares no code or state with `app.js`; it only expects the same shot JSON shape (`{shot, samples, phase_transitions, index_entry, notes}`) already used throughout this app.

## Dashboard

The live view is the top of the Dashboard now (`index.html`; `dashboard.html` only redirects there), similar to GaggiMate's own screen:

- **live temperature, pressure, flow and weight**: current vs. target readouts on four gauges, plus the temperature/pressure history of the last 5 minutes, refreshed about once a second while the page is open — one request at a time, so a slow answer never overwrites a newer reading; each dial has a pointer that glides to the new value (polling pauses automatically when the browser tab is hidden and resumes when it's visible again)
- **Instruments** (the Dashboard's live panel; the *Machine* view of the 1.5 line was removed in 1.5.125):
  - It is the four round gauges (a ring with the figure inside and the target as a mark) and four smaller round meters (pump, heater, puck flow, water; the water ring shows the cup's weight in full colour and what the puck holds lighter), with small motions: the pump and water rings glow while water moves, the heater ring breathes above 60 % duty, steam rises over the temperature in Steam mode, and the status lamp pulses faster during a shot.
- **Switches** (Apple-style, the same on every screen): the mode (Standby, Brew, Steam, Hot water) is a sliding segmented control, one thumb moves under the current choice (no thumb while the mode is unknown); the status line shows *Live* while the page polls the machine (since 1.5.52 there is no Live/Pause switch: the page polls while its tab is visible). Changing the machine's mode still asks for confirmation.
- **Phone, held upright** (up to 700 px wide): a compact first screen so the *Graphs* card shows under the controls: the mode buttons and *Start shot* at the bottom of the screen, the four round gauges in one row (smaller rings; the target's mark stays on the ring), the four small meters in one row without their units; (on every screen) while a shot runs the *Live* line and the state banner are hidden (the gauges and the chart get about 100 px more; a lost connection or an error banner stays), and they are back when the shot ends, a shorter chart. Tablets keep their layout. (Since 1.5.143 the state stands in the temperature gauge and the live light is a dot beside its name; the banner shows only for Offline and Not ready, and on a phone held sideways.)
- **machine/process state**: mode, the active brew phase name and elapsed time (when a shot is running), Bluetooth scale connection and current weight, and whether brew-by-weight (volumetric) is available/active for the selected profile
- **selected profile detail**: the profile currently selected on the machine (matched by its live `puid` against this server's cached `/api/profiles`) rendered as a full phase table — name, type (preinfusion/brew), duration, temperature, pump target and value, and any stop conditions — the same profile data already used elsewhere in this app, not a new data source. If the live profile isn't in the local cache yet, the page shows a clear hint to sync profiles from the main dashboard first, rather than a blank panel.

Backend: `POST /api/live/status` (body `{sample_seconds?}`) reads the shared `MachineLink` when it is open (with the heat-up figures), else calls `fetch_live_status()` in `machine_ws.py`, which briefly connects to `ws://<gaggimate>/ws`, listens for `evt:status` for the requested window (the Live page asks for 0.8 s; GaggiMate sends telemetry every 500 ms), and merges every message it receives into one snapshot. This is what makes it work unmodified across both supported firmware lines: 1.8.x sends one combined `evt:status` message with everything in it, while 1.9.0 / `gaggimate-master` splits the same fields across two separate `evt:status` messages — merging whatever arrives during the sample window reassembles either shape into the same result. Exactly like Machine Health, this is passive: it only listens, and never sends a command that changes machine state.

## Analysis (Shots → Analysis)

Tools' own analysis of the shots synced to this server (it reads this server's routes only; *Sync with GaggiMate* is the only thing that contacts the machine, read only). It opens on the list (`#view=list`); one shot, Compare and Statistics are the other views (the switch Shot | Compare | Statistics in the head row since 1.5.59; *Shot* goes to the list). The view, the open shot and the compared shots are in the address (`#view=shot&shot=…`, `#view=compare&cmp=…`), so a reload or a shared link keeps them.

- **List:** the Viewer's table (search by profile, coffee or `#id`; the *All profiles* and *All coffees* menus with their counts; *Unrated*; a heading sorts, a second click reverses; cards and a sort menu on a phone), with a Compare tick at the start of each row and ☆ at the end, which pins a shot to the top under *Pinned*, kept on the server so the phone and the tablet agree.
- **Shot:** a row opens it full width, with *‹ List* (back to the list at the same place), its name and ‹ › (the previous and next shot of the list; ← → and Esc on a keyboard): the strip with the technical score and the change to try next, the Viewer's shot chart (curves with their targets, phase names and stops, a separate temperature chart, zoom, phase stepping, replay; each curve has its own pictogram, and a card beside the pointer shows the time, the phase, why it ends and the figures with their pictograms), and a table per phase and for the whole shot (time, pressure, pump and puck flow, temperature and how far off target, weight gained, water pumped, puck resistance) with the column presets Overview, Pressure, Flow, Temperature and All figures.
- **Compare:** tick two to four shots in the list, then *Compare* in the switch at the top (with fewer than two ticked it asks for them; a fifth tick is refused with *Compare takes at most 4 shots.*; once a shot is ticked the shots made with another profile are dimmed, not hidden); Back returns to the list with the ticks kept; one curve of each (pressure, pump flow, temperature or weight, chosen with pictogram buttons) on one time axis, and a table of the whole-shot figures with the difference to the first (the reference).
- **Statistics:** per profile (by profile id) and over 30 days, 90 days, a year or all time: how many shots, and the average with its spread of time, yield, ratio, score and rating; a trend of one figure over time. Backflush runs and shots deleted on the machine are left out; an unrated shot is not an average of zero stars.
- Not in it: video or picture export, importing files, anything that writes to the GaggiMate. Ratings and notes are edited in the Viewer; this app's diagnosis and next-shot advice are under the shot there.

## What works and favourites

The **heart** in the Shot Viewer's rating row (and the **♥ Favourite** button of the Telegram questionnaire's summary) marks a shot you liked. It is a mark kept in BenchMate only (`data/shot-favorites.json`): it is not part of the shot's note and nothing is written to the GaggiMate. On Inventory → Beans, a coffee's details have a folded **What works** card built from your own shots of that coffee: the lowest to the highest dose, yield, ratio, time and grind of your favourites (from five favourites the middle half of them) with the latest shot marked inside or outside, and, in 7-day windows since the roast date, the mean execution score and how many favourites there are; a best window is named only when it leads the weakest by 5 points over at least three windows of three scored shots. With too little data the card says so in words. The execution score is how well the machine did what the profile asked, not how the coffee tasted: read it with the favourites.

## How a shot is scored

Every shot gets a number from 0 to 100, the **execution score**: how well the machine and the puck did what the profile asked. It says nothing about taste, and the rating you give a shot does not change it. The Shot Viewer shows where the points went (a *Score breakdown* block) and the Analysis strip shows the two halves, for example `82 · Machine 60/70 · Puck 22/30`.

The score is 100 minus what the parts take off, in seven parts. Each part looks at the **share of the shot spent out of its band** (or at one measured number) and deducts between 0 and its maximum: nothing up to a lower limit, the full maximum from an upper limit, and a straight line in between. The total is taken over the parts that could be measured (100 × (1 − deducted / their maximum)), so a shot that had no scale or no weight target is not scored higher for it.

**Machine (up to 70 points lost)**

| Part | Max | What is checked | 0 lost up to | Full loss from |
|---|---|---|---|---|
| Pressure and flow tracking | 25 | the pump against the profile's pressure and flow targets; a sample out of band counts by how far out it is | weighted share of the samples 2 % | 30 % |
| Temperature stability | 14 | boiler temperature around the shot's own level (its median distance from the target), after the first 2 s | more than 1.0 °C from that level for 5 % of the samples | 50 % |
| Temperature offset | 6 | the shot's steady distance from the target (the median of temperature − target): a setting of the machine, not an unstable shot | 1.0 °C | 3.0 °C |
| Final weight | 15 | final weight against the profile's final weight target | 0.5 g off | 3.0 g off |
| Scale / brew by weight | 10 | brew-by-weight started when the profile needs it, and the scale stayed connected | connected 98 % of the shot | 90 % (or brew-by-weight did not start: all 10) |

**Puck (up to 30 points lost)**

| Part | Max | What is checked |
|---|---|---|
| Channeling | 18 | the main extraction, early third against late third: the flow rising (late/early above 1.10, full at 1.50) and the puck resistance falling (late/early below 0.90, full at 0.60). Each signal alone can take at most 9, both together 18 |
| Evenness | 12 | short-term jitter of the scale flow around its 2 s rolling median: 0.04 (4 %) loses nothing, 0.12 (12 %) loses all 12. A profile's own slow rise in flow is not counted |

**Not scored, or not fully evaluated**

- A shot under 10 s is *too short*. Backflush and calibration runs (profile label starting with `[Utility]` or `[Calibration]`, a profile marked utility by the firmware, or the built-in backflush) are *not scored*.
- A part without enough data (no scale, no weight target, too few samples) loses nothing, is marked *not evaluable* with the reason in the breakdown, is left out of the total and lowers the confidence of the result; the Analysis strip then says `5 of 7 checks`.

The tolerances were set on real shots (73 shots from one machine) and live in `EXECUTION_CALIBRATION` (`web/execution-score.js`); the design and the calibration notes are in `docs/superpowers/specs/2026-10-24-execution-score-design.md`. Scores of older shots change when a version that changes the formula first runs. 1.5.32 split the temperature part in two (a steady offset of the boiler is no longer counted as an unstable shot: on the owner's 154 shots the average score of the earliest 60 rose from 81 to 89 while the later ones stayed where they were) and took the total over the measured parts.

## Shot diagnostics

- shot integrity and phase timing
- Bluetooth scale connectivity and brew-by-weight activation
- volumetric stop risk
- pump-stop to final-weight coast
- brew temperature stability and target offset
- pump-flow target tracking
- pressure + flow interaction
- beverage-flow stability
- possible channeling / puck-degradation risk (probabilistic, not proof)
- current GaggiMate profile structure, transitions, stop targets and OR stop semantics
- repeatability across multiple shots from the same profile
- one prioritized next-shot recommendation, with confidence and a falsification check

## Run

Python 3 only; no third-party packages are required.

The Python code is in `backend/`, the pages and everything they load in `web/` (the only folder the server serves); `data/` is created next to them.

```bash
cd benchmate
python3 backend/server.py
```

Open:

```text
http://127.0.0.1:8765
```

The default GaggiMate address is `gaggimate.local`.

```bash
python3 backend/server.py --gaggimate gaggimate.local
```

To make the dashboard reachable from another device on the home LAN:

```bash
python3 backend/server.py --bind 0.0.0.0 --port 8765
```

### Which networks may reach it

Only the networks listed in `BENCHMATE_ALLOWED_NETS` (comma-separated CIDRs, e.g. `192.168.1.0/24,10.8.0.0/24`) reach the app and the proxy port; unset or empty means every private network, `any` means no limit. Behind a reverse proxy, name it in `BENCHMATE_TRUSTED_PROXIES` (comma-separated CIDRs, none by default), so the client address it forwards is the one checked.

## Machine profile sync

On startup the browser asks the local bridge to read the profiles from GaggiMate. Clicking **Sync GaggiMate** refreshes both profiles and shot history.

**How shots are synced.** *Sync from GaggiMate* (Analysis), the Shot Viewer and the automatic sync all run the same incremental sync:
- The machine's `index.bin` (one small file) is compared with the copy from the last run. Only the difference is downloaded:
  - a new shot: its `.slog` and its note;
  - a shot whose rating or weight changed (the machine's web UI): only its note;
  - a shot that was still recording at the last run: its `.slog` again.
- Each `.slog` is downloaded once, into the raw archive (`data/shot-archive/`). The parsed shots in `data/shots/` are made from that copy.
- A sync with nothing new is a single small HTTP request and needs no websocket slot.
- Shots deleted on the machine are marked, never deleted here.
- **Automatic:** while the shared machine connection is open (the server keeps it open whenever the machine answers), a finished brew starts the sync 20 s later, and again at 45, 90 and 150 s until the new shot is in.
- The first sync after this update downloads every `.slog` once into the archive, if it is not there yet.

Profile transport:

```text
/ws
req:profiles:list
```

Shot-history transport:

```text
/api/history/index.bin
/api/history/000123.slog
/api/history/000123.json
```

The server deliberately implements the small WebSocket client it needs with the Python standard library, so `pip install` is not required.

## Automatic profile matching

For a loaded shot the dashboard tries, in order:

1. exact `shot.profile_id` == machine `profile.id`
2. exact normalized `shot.profile_name` == machine `profile.label`
3. telemetry-only analysis if no safe match exists

It does **not** silently choose a similar-looking profile name.

## Manual shot mode

You can still use **Import shot JSON**. If `server.py` is running, the imported shot is also auto-matched against the current machine-profile cache. There is no separate profile-import button anymore.

## Diagnostic philosophy

1. Fix data/scale/stop failures before changing grind or flavour variables.
2. Separate hydraulic execution from sensory outcome.
3. Interpret pressure and flow together.
4. Time is a diagnostic guardrail when a reliable Bluetooth scale is available.
5. Use one primary recipe change at a time.
6. Require 2–3 repeatable shots before converting a one-off observation into a global coefficient or stop correction.

## V1.3 limitations

- The actual GaggiMate must be reachable from the computer running `server.py` for a fresh profile sync.
- Cached machine profiles can still be used when the machine is temporarily unreachable.
- Channeling is a risk classification from telemetry; it cannot prove what the naked-portafilter stream looked like.
- Direct shot analysis decodes GaggiMate `.slog` versions 5–8 (covering the 1.8.x firmware line, 1.9.0 and 1.10.0). Raw archiving itself is version-independent and keeps future logs unchanged.
- Machine Health is intentionally passive. A true pump dead-head test, blind-filter pressure test, heater stress test or calibration procedure would require explicit machine actuation and is not run automatically.
- Pressure zero/noise is only scored if the sampled live telemetry looks idle; otherwise it is reported as **Not tested**.
- Flow/pump scoring uses unambiguous flow-limited segments from recent shots and excludes ambiguous pressure-limited segments.

## Tests

```bash
python3 tests/run_all.py   # everything below in one go; tests run in test mode and only ever reach local mocks
node tests/run-tests.mjs
python3 tests/test_server_parser.py
python3 tests/test_machine_profiles.py
python3 tests/test_machine_health.py
python3 tests/test_shot_archive.py
python3 tests/test_generated_profiles.py
python3 tests/test_send_profile.py
python3 tests/test_live_status.py
python3 tests/test_bean_import.py
python3 tests/test_history_sync.py # one incremental shot sync, deleted marks, brew-end sync, batch rating
python3 tests/test_shot_notes.py   # rating: local notes, library usage once per shot, notes write against a mock /ws
python3 tests/test_analysis_page.py   # Shots → Analysis: the page contract, no frame, 44 px targets
node tests/run-analysis-engine.mjs   # the Analysis figures: phase metrics, compare, statistics, the charts
python3 tests/test_shot_pins.py      # pinned shots
python3 tests/test_shot_explain.py # Explain this shot against a mock Gemini: the request, the key, retries and the fallback model, the kept answer
python3 tests/test_gemini_client.py # the one Gemini call: the key, the response schema, busy -> fallback model
python3 tests/test_shot_coach.py # AI coach against a mock Gemini: the answer checked and kept per coffee and mode, errors
python3 tests/test_profile_suggest.py # profile suggestion against a mock Gemini: the answer checked (archetype, ranges, axes, ±2) and kept per coffee, errors
python3 tests/test_js_engines.py # Node engines for the server: the same diagnosis, score, explain summary and health as the browser's on the fixture shot
python3 tests/test_telegram_api.py # Telegram Bot API client against a local mock: requests, buttons, errors in words
python3 tests/test_bot_state.py # the bot's state file: atomic save, a restart reads it back
python3 tests/test_telegram_bot.py # bot core: only your chat, one-time confirmations, the outbox, quiet hours, a kept offset
python3 tests/test_bot_questionnaire.py # the post-shot questionnaire: steps, typed values, both saves, queue, /fix, /skip, expiry, a Viewer conflict
python3 tests/test_bot_commands.py # /status, /doctor, /profiles, /wake and /sleep only after Yes
python3 tests/test_bot_analysis.py # /explain on request only, the 7-day digest, /bag
python3 tests/test_bot_notify.py # notifications: new shots, ready, offline, backflush due, firmware, digest
python3 tests/test_telegram_server.py # the bot inside the server: /api/telegram never shows the token or chat id, the save through the mock machine
(cd backend && python3 -m py_compile *.py)
```

## Live archive progress

**Sync from GaggiMate** shows live percentage, current shot, and New / Existing / Errors counters while preserving the sequential gentle download loop.

## Licence

BenchMate (Tools for GaggiMate) is licensed under **CC BY-NC-SA 4.0** (attribution, non-commercial, share alike): see `LICENSE`. Copyright (c) 2026 pusztaia. Third-party material (fonts, map data) keeps its own licence: see `NOTICE`. The app talks to the [GaggiMate](https://github.com/jniebuhr/gaggimate) firmware's interfaces; this folder contains none of the firmware's code.

**The machine's own web interface through BenchMate (1.5.13).** The GaggiMate keeps at most three websocket clients, so a browser tab on the machine's own address can push BenchMate out. With *Open it through BenchMate* switched on (Settings -> GaggiMate; off until then) BenchMate serves that original interface from a second port (8764; the Pi stack must publish it) and every browser's websocket shares the ONE connection BenchMate already holds. The original interface passes through unchanged, so whatever you do there is your own action on the machine; there is no login on that port. A link appears on Diagnose while it is on. A web page from another site cannot use it or BenchMate's own buttons: a write or a websocket must come from the page's own address (behind a reverse proxy it must keep the `Host` header; `BENCHMATE_ALLOWED_ORIGINS` lists other names), and the proxy only reaches machine addresses in 192.168.0.0/16 (`BENCHMATE_PROXY_ALLOWED_NETS` for another network).

**The project map (developer tool).** `project-map/build_map.py` writes `project-map/project-map.html`, an interactive map of the files, their functions, the API routes and the rules (`python project-map/build_map.py`). It also writes `.code-graph/graph.json` (gitignored) for the `code-graph` skill: the same graph plus the calls between functions, the machine messages, the `data/` files, the environment variables, the page events, the tests and the `docs/claude/*.md` areas, so `python ~/.claude/skills/code-graph/ask.py "<what you change>"` names the files a change touches (`tests/test_project_map.py`).
