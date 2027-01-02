# BenchMate

**New here? Start with the [user guide](../docs/manual/README.md)** (install, first start, how-to, reference).

> **Version 1.6.55.** BenchMate is a local web app for a [GaggiMate](https://github.com/jniebuhr/gaggimate)-equipped espresso machine: a live dashboard, a machine health check, a shot viewer with ratings and an execution score, a profile generator and editor, a coffee and milk inventory, and a Telegram bot. This document describes everything it does. The notes for people working on the code are in [`../CLAUDE.md`](../CLAUDE.md) and `../docs/claude/`; what each release changed is in [CHANGELOG.md](CHANGELOG.md).

BenchMate runs next to your machine on the home network, for example as a container (Podman or Docker) on a Raspberry Pi, with its data in a mounted folder. There is no build step and no third-party package: a Python standard-library server and plain ES modules in the browser. It is made for the phone (iPhone 13 mini up to 16 Pro Max), the iPad and the computer, upright and sideways, in a light theme (**Porcelain**) and a dark one (**Espresso**).

The top bar has seven tabs: **Dashboard**, **Shots**, **Profiles**, **Inventory**, **Knowledge**, **Diagnose** and **Info**. **Settings** (the gear at the top right; on a phone in the menu) holds the machine's address, the theme, the AI services, the Telegram bot and the full backup.

## The pages

### Dashboard (`index.html`)

The machine, live, similar to the GaggiMate's own screen.

- **Gauges:** the temperature as a large ring, pressure, flow and weight as smaller ones (on a phone numbers beside it), each with the figure inside and the target as a mark, and four thin bars (heater, pump, puck flow, water). The pump and water bars pulse while water moves, the heater bar above 60 % duty. The temperature gauge goes to 160 °C in Steam mode and shows the machine's state (ready, heating, offline, not ready). The weight gauge shows the scale's weight, or the machine's estimate without a scale, and the target while the running phase stops on weight.
- **Graphs:** the last five minutes of all four values (targets dashed, shot phases shaded; the legend hides or shows a line). The server keeps this history, so it is there when you open the page. While no shot runs, *Last shot* shows the newest shot in its place (score, figures, chart, the change to try next), *Live graphs* brings the graphs back, and the shots before it stand under them as tiles.
- **Mode buttons** (Standby, Brew, Steam, Hot water; each switch asks for confirmation) and **Start shot** / **Stop**. *Start shot* works in Brew mode with the profile selected on the machine, shows the profile's curve in its confirmation and turns green while the temperature is stable (within ±0.5 °C of the target for 30 s). It is refused while the machine is not ready, something runs, or the machine reports an error-level warning (low water and the like). While anything runs the button is *Stop*, without a confirmation. The mode buttons are disabled while a shot runs.
- **Machine state:** the scale, brew-by-weight, the heat-up figures and the active warnings only.
- **Heat-up:** when the machine heats to a new target (switched on, out of standby, from steam, or a profile with another temperature) the server measures the **overshoot** past the target in °C and the time from that peak until it is **stable at target** (within ±0.5 °C for 30 s). It is measured while BenchMate watches the machine (the server keeps its link open whenever the machine answers); a shot, standby or a gap interrupts it. The figures are kept in memory only.
- **Shot finished card** and **Profiles on GaggiMate:** the machine's profiles with the selected one marked; a click shows the pressure/flow curve by phase, the phase table and the validator; *Select on GaggiMate* (confirmed) makes it the active profile, it never starts a brew; *Refresh from GaggiMate* re-reads the list.
- **Phone, upright:** a compact first screen: the mode buttons and *Start shot* in a dock at the bottom, the gauges, then the *Graphs* card. Sideways the numbers stand beside it in one screen.

### Shots

A *Viewer | Analysis | Insights | Usage* switch at the top of the four pages. Every shot is synced from the machine (see *How shots are synced*).

**Viewer** (`shot-viewer.html`)

- Opens on a sortable, searchable list of the shots, each with its small curve, under the coffee and profile they share (search by profile, coffee or `#id`; filters for profile and coffee with their counts; *Unrated*). From 761 px the list stands beside the open shot; on a phone upright a row opens the shot, with *‹ List* and previous / next above it.
- The shot: the coffee, the profile and the numbers, the curves (pressure and flow, the weight under them, and a separate temperature panel with the targets, phase-boundary bands, phase names and stop reasons, a crosshair tooltip, legend toggles, zoom, replay, fullscreen), the result and the rating row (star, favourite, test, drink, PID, edit), the folded *Recipe and tools* and a per-phase table (Standard and System Info views; Start/End, Avg or Min/Max).
- **Rating and notes:** stars 1–5, the coffee from the library (the dose is taken from the coffee's bags, once per shot: saving again with another dose or coffee first gives the earlier amount back), ground coffee, yield, taste balance, grind, tasting notes, the **basket** and **puck screen** used (from Inventory → Gear), and a **Milk drink** (see *Milk*). A new shot starts with the coffee used last. **Save** keeps the rating in BenchMate (`data/notes/<id>.json`); **Save & write to GaggiMate** (confirmed) also writes the note to the machine, merged into the machine's own note. If the machine's note changed after you saved, *Use GaggiMate's* or *Keep mine* settles it in one click. **Select → Rate selected** rates up to 50 shots at once (only the fields you fill in change).
- **Favourites:** the heart marks a shot you liked. It is kept in BenchMate only (`data/shot-favorites.json`); nothing is written to the machine.
- **Delete:** removes the shot from BenchMate; only with *Also delete on the GaggiMate* ticked and a second question answered is it deleted on the machine too. A shot deleted on the machine stays here with a *deleted* tag.
- **Diagnosis** under each shot: the execution score with its breakdown, the one change to try next, findings, profile check, repeatability and trends (see *How a shot is scored* and *Shot diagnostics*), and **Explain this shot** (optional AI, see below). *JSON* downloads the shot with its rating.
- Other `shot-<id>.json` files can be opened with the file picker, by drag-and-drop or as a folder; they are parsed in the browser and never uploaded.

**Analysis** (`shot-analysis.html`): three views, switched in the head row; the view, the group and the picked shots are in the address, so a reload or a shared link keeps them. Analysis never writes to the machine. Backflush runs, shots marked as a test and shots deleted on the machine are left out.

- **Compare:** the shots of one profile or one coffee (or every shot) stand in a list; the newest two are picked, a tap adds or removes one, four at most, and *Newest two*, *Best and weakest* and *Last four* pick at once. A sentence says what differed most between the first two. Pressure, pump flow, coffee in the cup and temperature are drawn over one time axis (on a phone one at a time), with the middle half of the group's shots as a grey band behind them; point at or touch a chart to read every curve at the same second. *What differed* lists the figures, the most different first, with every shot of the group as a dot; tap one to see it shot by shot. *Phase by phase* compares the phases. With a single shot picked everything is held against the usual shot of its group. A shot's name opens it in the Viewer.
- **Shots:** the table to pick from: search, profile or coffee, period and *Unrated*; a tap on a heading sorts, a tap on a row picks the shot, the **☆** at its end pins it to the top (kept on the server, so a phone and a tablet agree; on a wider screen than a phone), and *Compare … shots* opens the comparison.
- **Profiles:** each profile with its number of shots, its average execution score, time, yield and rating, how much they vary (±) and a dot per shot; over 30 days, 90 days, a year or all time. Tap one to compare its shots.

**Insights** (`shot-insights.html`): every shot over time by its execution score, a lane per coffee under it (pick one and the whole page is about that coffee), the recipe per coffee with its grind shot by shot, the coffee year and a world map of the coffees of your shots. An optional **AI coach** (see below).

**Usage** (`shot-usage.html`): the coffee and the milk you used over the same weeks (7 / 30 / 90 days or all). **Coffee spend**: what the coffee of your shots cost and how many grams it was, week by week, stacked by coffee, in money or grams (cost = dose × the coffee's price ÷ its pack size, for the shots whose coffee has a price; a table view). **Milk and cost**: the milk of the logged drinks week by week, what it cost (in all, a week, a drink) and the drinks by kind; a carton without a price is counted apart, never as free, and two currencies are not added up.

### Profiles (`generator.html`)

- **Your profiles:** every profile on the machine, saved here or used before, with its curve and the real pressure of the shots pulled with it; select, send, edit, copy, download and delete from there.
- **Where to set the grinder** (in the chosen profile): choose the coffee, the grinder, the basket and the puck screen; your last setting of the coffee with this profile, else the coffee's last one with another profile of the same kind, with rpm and dose. *Ask AI for a setting* gives an estimate for the same choice, for any coffee, on request.
- **New profile:** choose one of your beans or set the roast, bean age, base process and fermentation; the tool computes a flavour baseline for the bean and you drag an "intended cup" target on a 10-axis radar. Pick (or accept the recommended) brew ratio and extraction archetype: Traditional Italian, Modern Sweet, Lever Style, Nordic Clarity, Turbo Shot, Syrupy Body, Cafe Allrounder, Adaptive Dynamic, Bloom & Decline. The figures, the phases and the pressure/flow curve update live. The engine is `web/profile-engine.js` (also used by the standalone `profile-gen/index.html`).
- **Saved profiles** (`data/profiles/generated/`): download, rename, delete, upload JSON files (a `label`, a non-empty `phases` array and a numeric `temperature` of 60–110 °C are checked), and **Edit** in a dialog: name, base temperature, description and every phase (name, type, duration, temperature, pump target, pressure, flow, transition; stop targets as `type>=value`; add, reorder or remove phases; a *Raw JSON* toggle). A live pressure/flow chart redraws on every change. Fields the form does not show are kept.
- **Send to GaggiMate** saves a profile on the machine (it asks first; with a profile of the same name already there it asks a second time before replacing it, and only then is it written under the existing id; a new profile is sent without an id so the firmware assigns its own). Sending saves, it does not select or brew; afterwards the page offers to select it. In the editor *Send to GaggiMate* saves first.
- **On the GaggiMate:** the machine's own profiles. *Edit* opens one (the list is refreshed first); *Save to GaggiMate* replaces it under its own id after confirmation (renaming is allowed, but not to another machine profile's name); *Save a copy here* keeps a copy. *Delete* removes one after confirmation, but never the selected one and never the built-in flush and descale profiles. *Select* makes one the active profile. An exported machine profile's `id`, `selected` and `favorite` are never sent back.
- **Bean → profile:** *Create profile* on a coffee of Beans opens the generator with the bean's process, fermentation, roast, age (from the bag's roast date), dose and ratio, and names the profile after the bean.
- **Ratio stop targets** (`{"type":"ratio","value":2}`, stop at yield / profile `dose`) are understood by the validator, the final-weight target, the health check, the Dashboard's profile table and the editor; generated profiles carry the `dose`. Sending requires a profile `type`.
- Optional **AI suggestion** (see below).

### Inventory

**Beans** (`beans.html`): the coffee library.

- *+ New bean* reads a roaster's **web page** (paste its address and press *Read page*) or its pasted text, or a JSON file: name, roaster, origin countries (several = a blend), region, farm, producer, variety, process, altitude, tasting notes, roast, harvest, pack size, price, image and the shop's recipe if it has one. It reads schema.org JSON-LD, attribute tables, `Label: value` text and accordion layouts, in English and Hungarian. Only the fields you left empty are filled; nothing is saved until you check the draft and press *Save*. Only public web addresses are fetched (local and private addresses are refused). *Read with AI* / *Re-read with AI* (optional) uses an AI service to read what the reader cannot. The variety field is free text with a list of common variety names to pick from.
- **Stock:** each bean holds bags (roast date, weight, batch/lot, opened date, status). The first open bag is the one in use; a rated shot takes the dose in its note from it and opens the next waiting bag when it runs out. The coffees stand in a list, grouped: open now, waiting, no bags tracked, finished (best rated first), hidden. Each one in stock has a freshness lane on the same scale: days after roast, with the peak (day 7 to 35) marked. The chosen coffee is beside the list (on a phone it opens as its own screen): how long it stays at its peak, the grams left and how many shots that is, its facts and bags, a link to the roaster's page, and its last six shots with their curve and execution score. One sentence sums up the stock; a search covers name, roaster, origin and notes. A bean can be hidden without deleting it.
- **Brew recommendation:** the dose, the ratio (written like `1:2.25`) or the yield, the temperature and the time; give the ratio or the yield and the other is worked out from the dose. It is the roaster's advice; what you use is **My dose (g)**. **Cost per double shot:** price ÷ pack size × your dose (empty: the last logged dose, else 18 g), in the bean's currency; a default currency is set in Settings.
- **My rating** (1–10) and six optional **taste marks** (acidity, body, sweetness, bitterness, aftertaste, balance: how strong you find it, not how good); the finished coffees are listed by it. With three coffees rated, the **Coffee advice** panel asks the AI service of Settings what to look for and what to avoid, a list of what to search for (country, region, process, variety, roast, altitude, flavours) and, from the roasters you list there (name and website), which products to check. It sends only the coffees' properties, your marks and the roasters, only when you press *Suggest*.
- **What works:** a folded card built from your own shots of the coffee: the lowest to the highest dose, yield, ratio, time and grind of your favourites, with the latest shot marked inside or outside, and, in 7-day windows since the roast date, the mean execution score and the number of favourites. With too little data it says so in words.
- **Flavour wheel:** each coffee with tasting notes has a small wheel beside its notes; a tap opens the large wheel (the notes found on it are listed with their path; the others are plain tags). A note the wheel does not name (mango, bergamot…) lights its nearest group. *Translate to English* in the editor turns the tasting notes into English with the AI service (only their text is sent, and the result is kept only when you press *Save*).
- **World map:** where your coffees come from. Each origin country is tinted by its number of beans and has a marker (dim when none is in stock); your own country is marked from *home* in Settings → BenchMate (a country and a city). Scroll or pinch to zoom, drag to pan, double-click to reset; a click on a country shows its beans. Map data is offline (Natural Earth via world-atlas).
- Storage: one JSON file per bean under `data/beans/`.

**Milk** (`milk.html`): for the milk of cappuccinos and cortados.

- The cartons in the house (name, volume, best-before date, optional price; *How many* makes up to 24 identical cartons at once) and a drink logged with one tap. *Cortado* (50 ml) and *Cappuccino* (85 ml) are presets (editable under *Edit drinks*, up to 8, plus *Other* with any amount). A drink takes its milk from the open carton, then from a sealed one of the same milk, then from the one that expires first; an expired carton is never opened by itself. A drink larger than what is left takes the rest and the remainder from the next carton. *Out of milk* closes a carton by hand; *Undo* takes a drink back.
- The top line says how much milk there is and how many days it lasts at your pace. The **open carton** is drawn with its level, with the drink buttons under it and the carton that is opened next. **On the shelf** has one row per milk with a small carton for each one; a row opens to its buttons (*Open one*, *Out of milk*, *Edit*, *Delete one*, *Delete all*), an expired milk stands first in red with *Throw it out*, and the used-up cartons are folded away. **Drinks** lists them day by day. What the milk costs is on *Shots → Usage*.
- **What a brew cost:** the Viewer shows *Cost* beside a shot's figures: its coffee (the dose × the price of the bag or coffee) plus the milk of its drink; a press on it shows the two parts.
- **A drink on a shot:** the Viewer's *Drink* button opens a list (*No drink*, then each drink with the milk of two drinks) and tags the shot; a shot is a double, so the tag takes the milk of two drinks; changing the choice or choosing *No drink* gives the milk back. A *Milk* choice takes the milk from one milk name only. It is kept in BenchMate and is **not** written to the machine.
- **Logos:** a carton can have a logo: *Choose a picture…*, or *Find a picture*: with a website typed in the carton's *Website* field BenchMate reads that public page for its product picture and logos (no AI); without one, the milk's name goes to Google Gemini, which names the brand's website. You pick one; the browser shrinks it before it is saved.
- Data: `data/milk/<id>.json` (a carton), `data/milk-log.json`, `data/milk-settings.json`, `data/milk-logos.json`; all part of the full backup.

**Gear** (`gear.html`): grinders, baskets, puck screens and scales with their properties and a note for the AI; one of each kind is *in use* and goes to the profile suggestion and to *Explain this shot*. A Bluetooth scale in use switches the generator's *Stop by a Bluetooth scale* on. The four in use stand at the top as drawings; a press on one shows what the shots say about it: a basket's doses against its range, where each coffee landed on the grinder, how close the cup came to the profile's weight.

### Knowledge (`knowledge.html`, `coffee-water.html`)

Two pages behind one tab, with a switch between them.

**Flavour wheel:** a coffee flavour wheel in English and Hungarian (nine families, 28 groups, 85 notes) with the coffees of your library on it. A sentence says what they taste of most and which families none of them has; a number on the rim is how many of your coffees have that flavour. Pick a coffee and only its flavours stay in colour; pick a wedge, a family or a search result and the card shows which of your coffees have it, the other ways the word is written and what is inside and next to it. On a phone a tap opens the family. The page only reads your library. The Hungarian names are an unofficial translation.

**Coffee water:** a calculator for distilled water with Epsom salt (GH) and baking soda (KH): four recipes, 1, 2, 5 or any other litres (0.5 to 20), and the grams to weigh. *Too sharp* and *Flat, dull* move the KH by 5 ppm. Below: how to make it, when to change the water, which water suits each of your coffees, and what protects the machine. A taste suggestion, not a machine specification. A coffee on Beans suggests one of the four and links here.

### Diagnose (`diagnose.html`)

Four views: *Health* (with the connection log, the display uptime and the crash dump), *Cleaning*, *PID* (with the pump flow; not on a phone) and *Update and backup*. Read only, except where it says otherwise.

- **Machine health:** a passive check on a button (8 s of live samples plus your recent shots). Each result stands at the part it measures, from the pump to the scale. Only the tests that are measurable count; the others are listed under *Not measured* and left out, not treated as a fault. *Worth doing* names a due backflush, a missing backup or a newer firmware. It checks the live connection, the brew-temperature stability (target error and offset), the pressure sensor's idle zero offset and noise (only when the machine looks idle), pump/flow target tracking (from unambiguous flow-limited segments of recent shots), the Bluetooth scale's stability, the brew-by-weight activation rate, the active warnings and the firmware versions and update availability. It never starts the pump, heater, autotune or a brew.
- **Cleaning:** when the machine was last backflushed and descaled, the shots since, the interval and whether it is due. Firmware with a cleaning schedule reports this itself; otherwise the date is the last backflush run or marked done here (`data/cleaning.json`) or a synced shot of the backflush profile, and *due* is unknown.
- **Run backflush** (asks first, blind basket in): on firmware with a cleaning schedule the machine's own program, otherwise the profile chosen in the *Profile* list (a machine profile with "Backflush" in its name); the card shows the phase and the seconds, with *Stop*; the previous profile can be selected again afterwards. *Mark as done* records a backflush made at the machine. *Change the cycle* writes four values into the machine's `flush` profile after a confirmation.
- **PID:** the PID the machine has, how the heat-ups, the recovery after each flush or backflush and the shots went under each value (heat-ups, rest ripple, flush recovery and shot heater figures are collected while BenchMate runs, with the raw heater, temperature and flow curves in `data/pid-curves/`), a *Last 20 heat-ups* table whose rows can be ticked and compared on one chart, a *Last 20 flushes* table, a rule-based local suggestion and an AI opinion on request. Type your heater's watts and the Kff advice names the value (Kff = 1000 / watts). A **Model from your heat-ups** card fits the boiler (delay, climb rate, lag) and shows the PID it implies next to the one in use. A **PID simulator** lets you move Kp, Ki, Kd and Kff on sliders and see what the heater and the temperature would do in a heat-up, a shot, a target step or one of your own recorded shots; it can search the best values and pin up to three runs. It is a teaching model: a direction, not a number. It only suggests; nothing is written to the machine.
- **Pump flow:** the machine's pump flow model (the flow at 1 and 9 bar and the curve), how the scale agreed with it in your recent shots, and a history of the values the machine has had.
- **Connection log** and the machine's **crash dump**.
- **Display uptime**: how long the machine was powered on, awake and in standby, per day, week or month.
- **Backup:** the machine's profiles, settings and machine profiles saved before a firmware flash, and chosen parts put back (*Restore*: ticked item by item, then confirmed; the Wi-Fi and the passwords are never saved or restored; the server refuses it without confirmation).
- **Firmware:** the versions, the update channel (latest or nightly; the switch is confirmed) and the machine's own over-the-air update (two questions, a machine backup first, never during a shot; the machine downloads the new version from GitHub itself).
- A link to the machine's own web interface through BenchMate, while that is on (see *Sharing the machine*).

### Info (`info.html`)

What each part of BenchMate does, one at a time from a list with a search. Three places on top, the GaggiMate, BenchMate and *Outside your home*, show how they stand (the connection and the mode, the version, the shots, coffees and machine profiles kept, the Telegram bot and the AI) and filter the list: which parts write to the machine, and which send something out. How syncing and the one machine connection work, your data and the licence are at the end of the list. The full backup (a ZIP of everything under `data/`; never a key) is in Settings → BenchMate.

### Settings

Five parts, saved as you change them (there is no Save button), and the list says how each one stands: *GaggiMate* (the machine's address and its own web interface through BenchMate), *AI* (the services in the order they are asked, on or off, models, a *Test*, and how many shots go with a profile suggestion), *Telegram* (the bot on or off, each message, quiet hours, a test message) and *BenchMate* (the look: light, dark or like your device; the default currency of coffee prices; your country and city, marked on the world map; the full backup) and *Google Drive* (the daily copy there). On a phone the list comes first. The top bar shows a **GaggiMate lamp** (green when reachable, red when not) and a **Telegram lamp** (green: the bot is reading Telegram; amber: connecting or Telegram unreachable; red: the token was refused or another program reads the bot; hidden while the bot is off).

### Google Drive backup

Settings → *Google Drive* uploads the full-backup ZIP to your own Drive (folder *BenchMate backups*) once a day when something changed, and on *Back up now*. The newest 10 are kept. The ZIP is not encrypted. To restore, download it from Drive and restore it by hand.

Set up once in the Google Cloud console: a project, the *Google Drive API* enabled, the consent screen **published to production** (in testing the sign-in ends after 7 days), an OAuth client of the type *TVs and Limited Input devices*. Its two values are the Podman secrets `benchmate-gdrive-client-id` and `benchmate-gdrive-client-secret` (set `BENCHMATE_GDRIVE_CLIENT_ID_FILE` / `BENCHMATE_GDRIVE_CLIENT_SECRET_FILE` to where they are mounted), or `GDRIVE_CLIENT_ID` / `GDRIVE_CLIENT_SECRET` when started by hand. Then *Connect* and type the code at google.com/device. BenchMate sees only the files it made. The first sign-in pins the backups to that Google account (its address is shown on the card; *Disconnect* keeps the pin): to change accounts, delete `data/gdrive.json` on the server, then *Connect*.

## How a shot is scored

Every shot gets a number from 0 to 100, the **execution score**: how well the machine and the puck did what the profile asked. It says nothing about taste, and the rating you give does not change it. The Viewer shows where the points went (a *Score breakdown* block) and the line under its chart shows the two halves, for example `82 · Machine 60/70 · Puck 22/30`.

The score is 100 minus what the parts take off, in seven parts. Each looks at the **share of the shot spent out of its band** (or at one measured number) and deducts between 0 and its maximum: nothing up to a lower limit, the full maximum from an upper limit, a straight line in between. The total is taken over the parts that could be measured (100 × (1 − deducted / their maximum)), so a shot with no scale or no weight target is not scored higher for it.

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
| Channeling | 18 | the main extraction once its flow has settled (from the end of the first drips' climb to the pump stop), early third against late third: the flow rising (late/early above 1.10, full at 1.50) and the puck resistance falling (late/early below 0.90, full at 0.60). Each signal alone can take at most 9, both together 18. While the pump holds its flow target (within 0.3 ml/s) a rising flow counts only as far as the resistance falls too: alone it is the puck filling with water |
| Evenness | 12 | short-term jitter of the scale flow around its 2 s rolling median: 0.04 (4 %) loses nothing, 0.12 (12 %) loses all 12. A profile's own slow rise in flow is not counted |

When the scale or the cup is knocked during the shot (the weight falls, which coffee in the cup cannot do), the 2.5 seconds before and after it are left out of both parts.

**Not scored, or not fully evaluated**

- A shot under 10 s is *too short*. Backflush and calibration runs (profile label starting with `[Utility]` or `[Calibration]`, a profile marked utility by the firmware, or the built-in backflush) are *not scored*.
- A part without enough data (no scale, no weight target, too few samples) loses nothing, is marked *not evaluable* with the reason in the breakdown, is left out of the total and lowers the confidence of the result; that line then says `5 of 7 checks`.

The tolerances were set on real shots (73 shots from one machine) and live in `EXECUTION_CALIBRATION` (`web/execution-score.js`).

## Shot diagnostics

The diagnosis under each shot covers: shot integrity and phase timing; Bluetooth scale connectivity and brew-by-weight activation; volumetric stop risk; pump-stop to final-weight coast; brew temperature stability and target offset; pump-flow target tracking; pressure and flow interaction; beverage-flow stability; possible channeling or puck degradation (a probability, not proof); the profile's structure, transitions, stop targets and OR stop semantics; repeatability across shots of the same profile; and **one prioritised next-shot recommendation**, with its confidence and a falsification check.

Principles: fix data, scale and stop failures before changing grind or flavour; separate hydraulic execution from sensory outcome; read pressure and flow together; time is a guardrail when a reliable scale is available; change one thing at a time; ask for two or three repeatable shots before turning a one-off into a global correction.

**Profile matching.** A shot is matched to a machine profile by `profile_id`, else by the exactly normalised profile name; with no safe match only the telemetry is analysed. A similar-looking name is never chosen silently. The machine's profiles are read over its websocket and cached in `data/profiles/`; profiles you change or delete on the machine are remembered as **versions**, so an older shot keeps the profile it was pulled with.

## Optional AI features

All of them are optional, need a service set up on the server, and only run when you press their button. None of them writes to the machine.

### AI services

One call (`backend/gemini_client.py`) serves every AI feature. It asks the services in the order set in **Settings → AI** (the built-in order is Gemini, Groq, OmniRoute; moving OmniRoute to the top makes your own gateway the first to be asked); the first that answers wins, and the next is asked when one is busy, refused, unreachable, gives no answer, or returns text that fails the feature's own check (a profile with figures out of range, a shot id that was not sent). A service is skipped when it is switched off in Settings or not set up. The answer names the model that wrote it (a model from Groq or OmniRoute ends in *(Groq)* or *(OmniRoute)*).

- **[OmniRoute](https://github.com/cheaper-inference/OmniRoute)** (an AI gateway on your own network, OpenAI-compatible, `http://<host>:20128/v1`): lets BenchMate use whatever models the gateway routes to (what it forwards, and where, is the gateway's business). Its address and model are set in Settings → AI (or `BENCHMATE_OMNIROUTE_URL` and `BENCHMATE_OMNIROUTE_MODEL`); it has no default and stays off until both are set. A key is optional and the gateway's own (`OMNIROUTE_API_KEY` or `BENCHMATE_OMNIROUTE_KEY_FILE`, secret `benchmate-omniroute-api-key`). Its models answer slowly, so it waits up to five minutes (set it from 10 to 600 s in Settings → AI).
- **[Google Gemini](https://ai.google.dev/gemini-api/docs)** (cloud): the only service with web search (Google Search), which the Beans readings use for a coffee's origin details; its sources come back with the answer. A busy model is asked again after 2 s and 5 s, then a fallback model once. Key: `GEMINI_API_KEY`, or the file named by `BENCHMATE_GEMINI_KEY_FILE` (a Podman secret `benchmate-gemini-api-key`). Model: Settings, else `BENCHMATE_GEMINI_MODEL` (default `gemini-3.8-flash`); the fallback `BENCHMATE_GEMINI_FALLBACK_MODEL` (default `gemini-3.5-flash-lite`, `none` switches it off).
- **[Groq](https://console.groq.com/docs)** (cloud, OpenAI-compatible): asked when the services before it in the order cannot answer. Key: `GROQ_API_KEY` or `BENCHMATE_GROQ_KEY_FILE` (`benchmate-groq-api-key`). Model: Settings, else `BENCHMATE_GROQ_MODEL` (default `openai/gpt-oss-120b`, which keeps to a strict JSON schema).

Keys are only ever read from the server's environment or secret files: never typed into Settings, never stored in `data/`, never returned by an API. Groq and OmniRoute have no web search, so the readings of the Beans page then work from the page's text alone. Settings → AI also has a *Test* for each service and sets how many shots go with a profile suggestion. Without a service nothing is sent and the panel says so. What each feature sends is listed with the feature below, and in *What leaves the home network*.

The features:

- **Explain this shot:** sends that shot's summary (the diagnosis, each phase's figures, the curve thinned to a point a second, your rating and notes, the coffee, the profile's phases and the grinder, basket, puck screen and scale in use now; no address, no raw samples). The answer (a headline, what happened, how it links to the taste, up to three things to try, a caveat) is checked and kept in `data/explanations/<id>.json`; *Ask again* asks once more, and the panel says when your notes changed since. Up to 8 follow-up questions can be asked about the same shot (*Why?*, *What should I change first?*, *Grind, dose or profile?*, *Explain it simpler*, or your own); each sends the same summary, the explanation and the questions and answers so far. It can propose changes to the profile's numbers: a button draws the profile against the proposed one, another opens them as a copy in Profiles, a third updates the profile on the machine after your confirmation.
- **AI coach** (Shots → Insights): pick a coffee. *This bag* sends the newest 3–6 shots of the bag in use and answers what changed from shot to shot and what it did to the cup, with a recipe for the next shot with one thing changed. *This coffee* sends up to 60 shots' summaries and answers with the best recipe so far, what hurt the others and what to watch. The panel says what is sent before you press; fewer than 3 shots sends nothing. The answer is checked (the recipe's figures in sensible ranges, only shots that were sent) and kept in `data/coaching/`.
- **Profile suggestion** (Profiles → *New profile*, one of your beans → *Suggest with AI*): the coffee alone (origin, process, roast, the roaster's notes and recipe) with the generator's current settings, or, with three or more shots, also the newest 3–6 shots. The answer (an archetype, ratio, a dose for the coffee and the basket in use, the intended cup, corrections to the bean's estimated flavour of at most ±2 per axis, and a grind advice from shots) is checked and kept in `data/profile-suggestions/`. *Apply* loads it into the steps, *Undo* brings your settings back. Saving and sending stay with *Save* / *Send*. Under the answer you can ask about it, or ask for a change, in your own words (at most 8 questions): each sends the summary again with the suggestion and the conversation, and a changed suggestion also loads only on *Apply*.
- **Where to set the grinder** (Profiles → *Your profiles*): *Ask AI for a setting* sends the coffee's facts, the profile, the chosen grinder, basket and puck screen with their notes, your last setting of this coffee with your other profiles, and the last setting of each of your other coffees (not your shots with this very profile; no dates, ratings, prices or address). The answer (a grind setting on your grinder's scale, rpm, dose, the reason) is checked, marked *AI estimate* and kept in `data/grind-starts.json`.
- **Beans:** *Read with AI* / *Re-read with AI*, *Translate to English* for tasting notes and *Coffee advice* (above); the PID *Ask AI* (the PID value and the heat-up, rest-ripple, flush-recovery and shot figures; no names, notes or addresses); *Find a picture* for a milk.
- **Test mode:** tests point the services at local mocks (`BENCHMATE_GEMINI_URL`, `BENCHMATE_GROQ_URL`); no test reaches a real AI service.

## Sharing the machine

These rules keep BenchMate, its Telegram bot and the machine's own web interface from undoing each other's work.

- **One websocket.** The firmware keeps at most 3 websocket clients and, once a second, closes the *oldest* one when there are more. The server therefore keeps **one** shared connection to the saved machine (`MachineLink`). The live view, the health check, profile list/select/send/delete, shot notes and the Telegram bot all use it. The server holds it open for as long as the machine answers and reconnects after a drop (first after 5 s, then every 10 s while the machine does not answer), so the chart history, the heat-up measurement and the sync after a brew go on without a page open.
- **Notes are merged.** The firmware replaces a shot's whole note file on save. BenchMate reads the current note first and replaces only its own fields.
- **The machine's newer rating wins.** A rating saved here remembers what the machine had at that moment. If the machine's note changes afterwards (its web interface), the machine's value is shown and the panel says *Changed on GaggiMate since you saved*. Opening a shot reads its current note over HTTP, which takes no websocket slot (cached for 5 s).
- **The machine's own web interface through BenchMate** (Settings → GaggiMate, *Open it through BenchMate*; off until then). BenchMate serves that original interface from a second port (8764; a container must publish it) and every browser's websocket shares the ONE connection it already holds. The interface passes through unchanged, so whatever you do there is your own action on the machine; there is no login on that port. A web page from another site cannot use it or BenchMate's own buttons: a write or a websocket must come from the page's own address (behind a reverse proxy it must keep the `Host` header; `BENCHMATE_ALLOWED_ORIGINS` lists other names), and the proxy only reaches machine addresses in 192.168.0.0/16 (`BENCHMATE_PROXY_ALLOWED_NETS` for another network).
- **Which networks may reach it.** Only the networks listed in `BENCHMATE_ALLOWED_NETS` (comma-separated CIDRs, e.g. `192.168.1.0/24,10.8.0.0/24`) reach the app and the proxy port; unset or empty means every private network, `any` means no limit. Behind a reverse proxy, name it in `BENCHMATE_TRUSTED_PROXIES` so the client address it forwards is the one checked: give the proxy's own address (`/32`), not its whole network, and use a proxy that overwrites `X-Real-IP` (nginx-proxy-manager does), since whoever is trusted there can name any client address. Settings refuses a machine address that is, or right then resolves to, a public internet address (a name that does not resolve is saved).

### How shots are synced

BenchMate reads the machine's shot history over HTTP only (no websocket slot). The machine's `index.bin` (one small file) is compared with the copy from the last run, and only the difference is downloaded: a new shot's `.slog` and note; only the note of a shot whose rating or weight changed in the machine's web interface; the `.slog` again of a shot that was still recording at the last run. Each `.slog` is downloaded once into the **raw archive** (`data/shot-archive/`: the original bytes unchanged, `index.bin`, `manifest.json` with SHA-256 hashes and sizes, the original notes), and the parsed shots in `data/shots/` are made from that copy. A sync with nothing new is one small request. The downloads are sequential and gentle (a pause of 200 ms after a new shot, the usual retry and back-off), and the sync shows its progress (percentage, current shot, new / existing / error counts). Shots deleted on the machine are marked here, never deleted; the archive keeps future log versions too, as long as they carry the GaggiMate `SHOT` magic, even if the analyzer needs an update before it can open them. While the shared connection is open, a finished brew starts the sync as soon as the machine says the shot is saved (firmware 1.10.0), else 20 s later and again at 45, 90 and 150 s until the new shot is in; the Viewer also checks when it is opened, and *Sync with GaggiMate* does it on demand. Nothing is deleted or modified on the machine.

## Telegram bot

BenchMate has its own Telegram bot (via the [Telegram Bot API](https://core.telegram.org/bots/api)). After a shot it messages you and asks the few things you would otherwise forget; from the chat you can also check the machine, wake it, pick a profile and get the diagnosis, an AI explanation, a weekly digest and your coffee stock. It runs inside the server (long polling of Telegram: outbound only, no public address, no open port) and uses the one shared connection to the machine. The text is English.

- **Only your chat.** Commands and button presses count only from the configured chat id; everything else is dropped silently.
- **The questionnaire.** A shot that ends (new in the synced history, at least 10 s, not a backflush, not rated yet) arrives as a summary with the first question: rating ★1–5 → taste (`balanced`, `sour`, `bitter`, `sweet`, `thin`, `dry`) → coffee (the library's coffees in stock, the last used first, or a typed name) → grind (*Same*, −1, +1 or typed) → dose (*Same* or typed; the dose out comes from the machine's weight and is asked only when there is none) → notes → a summary with **Save & write to GaggiMate** / **Save in BenchMate only** (and **♥ Favourite**). The message carries the shot's score and the one change to try next when Node.js is available, and a link *Open in BenchMate* when `BENCHMATE_PUBLIC_URL` is set. Typed values are checked like the Viewer's; the save is the Viewer's save; a rating saved in the Viewer meanwhile asks *Overwrite* / *Keep BenchMate's* first. After a poor shot (★1–2, sour or bitter) the reply adds the next step and an *Explain this shot* button; a coffee under 50 g gets one warning line. Shots that end during a questionnaire wait in a queue; no answer for 6 h drops it silently.
- **Commands.** `/status` (mode, temperature and target, profile, controller state, reachability), `/doctor` (the health check, one line when all is fine, plus the bot's own state), `/profile` (the selected profile's phases), `/wake` (Brew) and `/sleep` (Standby) and `/profiles` (favourites; `/profiles all`), each asking *Yes* / *No* first (the *Yes* button works once and for 2 minutes; the machine's refusals are passed on in words; after `/wake` the bot says when the machine is ready), `/fix [id]` (ask again for the latest or that shot), `/skip`, `/last`, `/explain [id]` (the AI explanation, asked **only on request**, the same kept answer the Viewer shows), `/digest` (the last 7 days, no AI), `/bag` (the stock, with a warning under 50 g), `/menu`, `/heatup`, `/pid`, `/help`.
- **Notifications** (each on or off in Settings → Telegram): the questionnaire, *Ready* after a `/wake` or when the machine wakes by itself, the machine offline for 1 minute and back, the water tank low and the scale battery low, backflush due (at most once a day, after 08:00), new firmware (once per version; the update itself is never started from the chat), the weekly digest (off by default). During the quiet hours (default 22:00–07:00) only the questionnaire, answers to your commands and *Ready* after your `/wake` are sent; the others wait. With Telegram unreachable they are kept for up to 1 hour.
- **Set up.** The token and chat id are Podman secrets on the server, never typed into the app: `benchmate-telegram-bot-token` and `benchmate-telegram-chat-id` (mounted read-only at `/run/secrets/`), or `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` when running `python backend/server.py` on a workstation. Then Settings → Telegram → switch *Telegram bot* on, then *Send test message*. `BENCHMATE_TELEGRAM=0` keeps the bot off whatever Settings says. A bot can be read by one program only: when another program reads it the lamp is red (409).
- **What it writes to the machine:** only after a press in the chat: Wake / Sleep and a profile select after *Yes*, and the shot note after *Save & write to GaggiMate*. No Start shot, Stop, backflush or profile send, edit or delete from the chat. The diagnosis, score and explain summary are the app's own page code run by Node.js in the image; without Node those lines say so and everything else works.
- **Kept:** `data/telegram/state.json` (the update offset, a questionnaire in progress, pending confirmations, notification marks); part of the full backup, never the token.

## How the parts connect

```mermaid
flowchart LR
  BR["Browser<br/>BenchMate pages"]
  TG["Telegram"]
  WEB["Roasters'<br/>product pages"]
  subgraph HOST["Server (for example a Raspberry Pi) · container"]
    direction TB
    APP["BenchMate<br/>:8765"]
    DATA[("benchmate/data<br/>shots · archive · profiles<br/>beans · notes · settings.json")]
    SEC[("secrets (read-only)<br/>AI keys · Telegram token")]
  end
  GM["GaggiMate<br/>gaggimate.local<br/>/ws: max 3 clients"]
  UI["GaggiMate web UI<br/>(phone / browser)"]

  BR -- "HTTP :8765" --> APP
  TG <-- "bot API: long polling<br/>(the bot calls out)" --> APP
  WEB <-- "bean import<br/>(public HTTPS only)" --- APP
  APP == "1 shared /ws (MachineLink)<br/>+ HTTP /api/history (index.bin diff)" ==> GM
  GM <-- "/ws" --- UI
  APP --- DATA
  APP --- SEC
  OMNI["OmniRoute gateway<br/>(your own network, optional)"]
  CLOUD["Google Gemini · Groq<br/>(cloud, optional)"]
  APP -. "AI calls on a button press,<br/>in the order of Settings → AI" .-> OMNI
  APP -. "optional" .-> CLOUD
```

The data folder is a volume mounted into the container.

### What writes to the machine

Everything else only reads.

| From | What | Trigger |
|---|---|---|
| Dashboard | select the active profile (`req:profiles:select`) | *Select on GaggiMate*, confirmed |
| Dashboard | switch the mode: Standby / Brew / Steam / Hot water (`req:change-mode`); refused while a shot runs | mode buttons, confirmed |
| Dashboard | start a shot with the selected profile (`req:process:activate`, Brew mode, ready, idle, no error warning) / stop what runs (`req:process:deactivate`) | *Start shot*, confirmed; *Stop* |
| Diagnose | run the machine's backflush: `req:cleaning:backflush:start` where the firmware has it, else select the chosen backflush profile, Brew, `req:process:activate` (ready, idle) / stop it; afterwards select the previous profile again | *Run backflush*, confirmed; *Stop*; *Select … again*, confirmed |
| Profiles | save / edit / delete a profile (`req:profiles:save` / `delete`) | *Send to GaggiMate* / *Save to GaggiMate* / delete, confirmed |
| Shots | shot note and rating, merged into the machine's note (`req:history:notes:save`); one shot or several, one after the other | *Save & write to GaggiMate*, confirmed |
| Diagnose | the backflush cycle's four values into the machine's `flush` profile (`req:profiles:save`) | *Write to GaggiMate* (Cleaning), confirmed |
| Diagnose → Update and backup | the chosen profiles, groups of settings, machine profiles and empty shot notes of a backup (never the Wi-Fi or passwords) | *Restore*, ticked item by item, confirmed |
| Diagnose → Update and backup | the machine's own over-the-air update (`req:ota-start`), after a machine backup; refused during a shot or a running update / the update channel (`req:ota-settings`) | *Update to …*, two questions; the channel, confirmed |
| Shots → Viewer | delete a shot on the machine too (`req:history:delete`) | *Delete* with *Also delete on the GaggiMate* ticked and a second question answered |
| The machine's own web UI through BenchMate (port 8764, off until switched on) | whatever that interface does, passed through unfiltered | your own clicks there |
| Telegram bot | Wake = Brew, Sleep = Standby (`req:change-mode`); refused while a shot runs | `/wake`, `/sleep`, then *Yes* |
| Telegram bot | select the active profile, only an id from the machine's list | `/profiles`, a profile, then *Yes* |
| Telegram bot | shot note and rating, merged into the machine's note | *Save & write to GaggiMate* at the end of the questionnaire |

### What leaves the home network

Only on your action: a roaster's page you ask BenchMate to read (and, for *Read with AI*, the page's text or a coffee's details to an AI service), what you send with an AI button (above; only with a key set up on the server), the milk picture search, and, when the Telegram bot is on, its messages to `api.telegram.org`. Fonts and map data are served by BenchMate itself; no request is made to a CDN.

## Run it

Python 3 only; no third-party package is required.

```bash
cd benchmate
python3 backend/server.py                          # http://127.0.0.1:8765, the machine at gaggimate.local
python3 backend/server.py --gaggimate gaggimate.local
python3 backend/server.py --bind 0.0.0.0 --port 8765   # reachable from other devices on the home network
```

The Python code is in `backend/`, the pages and everything they load in `web/` (the only folder the server serves), and `data/` is created next to them. The machine's address is saved by the server (`data/settings.json`, set in Settings) and every page and call uses it; `--gaggimate` only applies until one is saved.

As a container, with the `Dockerfile` in this folder (`podman build -t benchmate .`), the data folder mounted at `/app/data` and the keys (AI, Telegram) as read-only secrets under `/run/secrets/`, see the repository's README.

The server speaks WebSocket with a small client of its own, written with the standard library.

## Compatibility

Built for GaggiMate firmware **1.10.0** and 1.9.0. Shot logs (`.slog` versions 5–8: the 1.8.x line, 1.9.0 and 1.10.0, including the legacy hardware-scale layout) are parsed; the raw archive is version-independent. The 1.9.0 `warn` and `sys` status fields and the `evt:ota-progress` event are decoded (active warnings count in the health check; an OTA phase 5 means the update failed and the device kept its firmware). A hardware scale is recognised as well as a Bluetooth one. Firmware with a cleaning schedule (1.10.0 and the nightlies after 1.9.0) reports its cleaning status itself; with the 1.9.0 release BenchMate keeps its own backflush record. The firmware's source is not part of this repository.

Limits: the machine must be reachable from the computer running the server for a fresh profile sync (cached profiles are used while it is not); channeling is a risk classification from telemetry, not proof; the health check is passive on purpose (a dead-head test, a blind-filter pressure test, a heater stress test or a calibration would need explicit actuation and are never run automatically); pressure zero and noise are scored only if the sampled telemetry looks idle, otherwise *Not tested*; pump scoring uses only unambiguous flow-limited segments.

## Tests

```bash
python3 tests/run_all.py     # every server test (test mode: only local mocks) + the front-end engines
python tests/changed.py      # only the tests and checks that belong to the changed files
python tests/run_browser.py  # the browser checks (Playwright), against a temporary copy and a mock machine
```

Tests never talk to a real machine or an AI service: every host points at a local mock, and in test mode the app refuses any connection off the computer. `ruff check .` and `tsc -p jsconfig.json` check the code. The list of tests is in `../CLAUDE.md`.

## Developer tools

`project-map/build_map.py` writes `project-map/project-map.html`, an interactive map of the files, their functions, the API routes and the rules, and `.code-graph/graph.json` (git-ignored) for a code-graph tool: the same graph plus the calls between functions, the machine messages, the `data/` files, the environment variables, the page events, the tests and the `docs/claude/*.md` areas.

## References

- [GaggiMate](https://github.com/jniebuhr/gaggimate): the machine controller and firmware BenchMate talks to (its websocket messages, HTTP routes and shot-log format; none of its code is in this repository).
- [OmniRoute](https://github.com/cheaper-inference/OmniRoute) ([omniroute.online](https://omniroute.online)): the self-hosted, OpenAI-compatible AI gateway BenchMate can use (default endpoint `http://<host>:20128/v1`).
- [Google Gemini API](https://ai.google.dev/gemini-api/docs) and [Groq](https://console.groq.com/docs): the cloud AI services.
- [Telegram Bot API](https://core.telegram.org/bots/api): the bot's interface (long polling).
- [Podman](https://podman.io/): the container engine the author runs it with (Docker works too).
- [Natural Earth](https://www.naturalearthdata.com/) and [world-atlas](https://github.com/topojson/world-atlas): the offline map data of the coffee world map (`web/map-data.LICENSE.txt`).
- Fonts: [Newsreader](https://fonts.google.com/specimen/Newsreader) and [Figtree](https://fonts.google.com/specimen/Figtree) (SIL Open Font License 1.1), served by BenchMate itself.

## Licence

BenchMate is licensed under **CC BY-NC-SA 4.0** (attribution, non-commercial, share alike): see `LICENSE`. Copyright (c) 2026 pusztaia. Third-party material (fonts, map data) keeps its own licence: see `NOTICE`. The app talks to the [GaggiMate](https://github.com/jniebuhr/gaggimate) firmware's interfaces; this repository contains none of the firmware's code.
