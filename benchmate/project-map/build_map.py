"""Builds project-map.html: an interactive map of BenchMate's files, their symbols, the API routes and the rules that bind them.

Run it from anywhere:  python project-map/build_map.py   (it reads backend/, web/ and tests/ of the app folder above it and writes
project-map.html next to itself; no network, no dependencies). It stops with a message when a file on disk has no description below,
so the map cannot silently fall behind the code.

What it reads from the code (nothing is guessed from names alone):
  - imports      : Python `import` / `from`, JavaScript `import ... from './x.js'`, the scripts and styles a page loads;
  - symbols      : Python top-level functions and classes (ast), JavaScript exported functions, consts and classes, each with its line,
                   signature and first doc line, and which other files import it by name;
  - API routes   : the route tables of backend/server.py, the handler of each, the modules the handler calls, and every page or script
                   that calls the route (GET unless the call says POST / DELETE);
  - tests        : which test files mention a file, a route or a module.
The descriptions, the pairs and the rules below are written by hand."""
import ast
import json
import pathlib
import os
import re
import sys
import warnings

warnings.filterwarnings('ignore', category=SyntaxWarning)   # the map only reads the files: a test's "\s" in a plain string is not its business
here = pathlib.Path(__file__).resolve().parent
root = here.parent
# --out DIR writes project-map.html and graph.json there instead (the test's way: it never rewrites the committed page)
OUT = pathlib.Path(sys.argv[sys.argv.index('--out') + 1]).resolve() if '--out' in sys.argv else None
web, be, tests = root / 'web', root / 'backend', root / 'tests'

# ---------- descriptions ----------
PY = {
 'machine_ws': ('Machine link', "The machine's websocket: frames, connecting, the shared MachineLink (_LINK) and the live samples. The ONLY websocket to the machine."),
 'machine_control': ('Machine link', 'Commands to the machine, each after a confirmed user action: profile send / edit / delete / select, modes, Start / Stop, backflush, cleaning.'),
 'machine_notes': ('Machine link', "Shot notes and ratings: reading the machine's note files, the local copy, the confirmed, merged write-back."),
 'history_sync': ('Machine link', 'The one shot sync (index.bin diff), BrewEndSync and the background archive job. Tests swap its calls.'),
 'live_watch': ('Machine link', "HeatupWatch (overshoot, time to settle), FlushWatch (recovery after a flush), ShotHeaterWatch and LiveHistory (the Dashboard chart's last 5 minutes)."),
 'netio': ('Machine link', 'HTTP GET with retries behind net_guard. Tests replace netio.http_get.'),
 'net_guard': ('Machine link', 'Test mode: in tests every connection may only go to loopback. Runs before every outgoing call.'),
 'shot_remove': ('Machine link', "Deleting shots: the local files, the deleted list (so the sync does not bring them back) and, ON REQUEST, the machine's req:history:delete."),
 'shot_log': ('Data stores', "The machine's binary shot log (.slog) and index.bin: byte layouts and readers."),
 'shot_notes': ('Data stores', 'Local shot notes (data/notes/<id>.json, grinder RPM among the fields), coffee-stock usage, layering over the machine note.'),
 'shot_list': ('Data stores', "The shot list's rows (cached by file mtime / size) and Insights' rows with the technical score."),
 'shot_pins': ('Data stores', 'Shots pinned in the Analysis library (data/shot-pins.json), so the phone and the tablet agree.'),
 'shot_favorites': ('Data stores', 'Marks the owner puts on shots, lists of shot file names: favourites (data/shot-favorites.json, the signal for a good shot in Beans -> What works; 1.5.32) and tests (data/shot-tests.json, left out of /api/insights and not asked about; 1.5.71); never written to the machine.'),
 'profile_cache': ('Data stores', "Cache of the machine's profiles (data/profiles): listing, matching a shot to its profile, recognising the backflush profile."),
 'profile_versions': ('Data stores', "Profile versions: every content the machine's profiles had and which was in force from when."),
 'profile_library': ('Data stores', "The Profiles page's list in one answer: the machine's, the saved and the gone profiles with their phases (disk only)."),
 'generated_profiles': ('Data stores', "The generator's profiles (data/profiles/generated): list, save, rename, delete (disk only)."),
 'equipment_store': ('Data stores', 'Gear: grinders, baskets, puck screens, scales and which is in use (data/equipment.json).'),
 'milk_store': ('Data stores', 'Milk stock: cartons and which one is opened next, the drinks logged to them, presets, consumption, cost.'),
 'pid_log': ('Data stores', "PID tuning data: which PID value the machine had and how each heat-up went. Only reads the machine."),
 'pid_curves': ('Data stores', 'The raw curves behind the PID, per shot and per heat-up (heater, temperature, pump, flow, pressure).'),
 'pump_model': ('Data stores', "The machine's pump flow model (pumpModelCoeffs, 1.5.11): reads that one field of its settings and nothing else, writes nothing to the machine; keeps data/pump-history.json (every value seen, a new line only on a change) with PumpWatch. Used by the Diagnose -> PID card and the simulator."),
 'origin_guard': ('Server', "Cross-site request checks (1.5.15): a POST / DELETE of BenchMate and the proxy's websocket and writes must come from the page's own origin (Origin == Host, a reverse proxy that keeps Host passes, BENCHMATE_ALLOWED_ORIGINS lists others), and a body must be JSON. No Origin (curl, the bot) passes. Also the Host check (1.5.36) and the network limit: only BENCHMATE_ALLOWED_NETS reach the app and the proxy port (1.5.35; empty = the default, 1.5.44; the client address behind trusted reverse proxies, 1.5.45)."),
 'shot_renumber': ('Machine link', "Moves the shots saved since the machine started counting again to the new numbering, with their ratings, marks, coffee and milk use; keeps a copy of every changed file in data/renumber-backup-<offset>/ (1.5.89)."),
 'shot_epoch': ('Machine link', "BenchMate's own shot numbers (machine number + offset) after the machine started counting again; the offset is set by the owner's Start a new numbering button (1.5.29); data/shot-numbering.json."),
 'support_dump': ('Machine link', "The machine's crash dump (GET /api/core-dump, read only): fetch, keep a copy in data/support/, list, download, delete (1.5.31)."),
 'machine_backup': ('Machine link', "Back up the machine's profiles, settings and machine profiles (with a copy of the shot archive) before a firmware flash, compare a backup with the machine and put the chosen parts back (the only writes: confirmed Restore). 1.5.28."),
 'firmware_update': ('Machine link', "Diagnose -> Update and backup: the machine's versions and update channel, the confirmed channel switch and the confirmed over-the-air update (a machine backup first; refused during a process, a running update or when nothing is behind), over the shared link."),
 'routes_backup': ('Server', 'Handler mixin: the machine backup routes (list, create, plan, restore with confirm, download, delete); 1.5.28.'),
 'link_events': ('Machine link', "The connection log (1.5.27): silences of the machine of 3 s or more, stale reconnects, a reader that stopped, BenchMate's own hold-ups, with the requests of those seconds; data/link-events.json."),
 'uptime_log': ('Machine link', 'When the display was powered on: a link watcher keeping the sessions in data/uptime.json, short silences joined and the display\'s own uptime counter filling what BenchMate missed. Read only.'),
 'firmware_log': ('Machine link', 'Which firmware each shot was pulled with: a link watcher keeping when each version of the display and the controller was seen in data/firmware.json; asked after every shot sync. Read only.'),
 'machine_settings': ('Machine link', "The machine's settings (GET /api/settings) read once per 10 s for every caller (PID value, pump flow model, cleaning schedule): fewer requests to an ESP32 whose websocket a burst can leave silent (1.5.16). Read only."),
 'gm_proxy': ('Machine link', "The GaggiMate's own web interface through BenchMate (1.5.13): a second port (8764) that proxies its HTTP and shares the ONE MachineLink socket among every browser websocket (rids kept apart, events to all). Off until switched on in Settings; no login; writes and the websocket must be same-origin, and it only reaches the allowed networks (192.168.0.0/16 by default)."),
 'app_settings': ('Data stores', "data/settings.json: the machine's address, your location, currency, the order of the AIs."),
 'backup': ('Data stores', 'Full backup: every file under data/ in one ZIP, for the Download button and the Google Drive backup.'),
 'gemini_client': ('AI and outside world', "The app's ONE AI call: Gemini / Groq / OmniRoute in the order of Settings, the first to answer wins."),
 'bean_import': ('AI and outside world', "The coffee library (check, save, list, delete, import files); still offers every name the import used to, from the two modules below."),
 'bean_parse': ('AI and outside world', "Reading coffee details out of a roaster's page or pasted text: the label reader, the text parsers, the list of coffee countries (split out of bean_import in 1.5.22)."),
 'page_fetch': ('AI and outside world', 'Fetching one public web page or picture with the SSRF guards: public address only, pinned connection, checked redirects, size cap (split out of bean_import in 1.5.22).'),
 'bean_ai': ('AI and outside world', 'Read / Re-read with AI: a roaster page or a saved coffee read by Gemini, on a button press.'),
 'coffee_advice': ('AI and outside world', 'Coffee advice: what to buy from your ratings and the properties of your coffees (button press only).'),
 'shot_explain': ('AI and outside world', 'Explain this shot: a few sentences from the AI on why the shot turned out as it did and what to try; follow-up questions (8 a shot, kept with the explanation, one lock per shot; 1.5.53).'),
 'shot_coach': ('AI and outside world', 'AI coach (Insights): an opinion on several shots of one coffee.'),
 'profile_suggest': ('AI and outside world', "The generator's settings suggestion for a coffee (Suggest with Gemini)."),
 'grind_start': ('AI and outside world', "The AI's grinder setting for a coffee, profile and gear (Ask AI for a setting on Profiles)."),
 'pid_advice': ('AI and outside world', 'PID advice from the AI on the Diagnose -> PID card, only from the figures the page sends.'),
 'milk_logo': ('AI and outside world', "Finding a milk's logo with the AI or from the carton's website, on request."),
 'gdrive': ('Data stores', 'The full backup to the owner\'s Google Drive: device sign-in, the daily upload, the newest 10 kept. The token stays in data/gdrive.json.'),
 'telegram_api': ('Telegram bot', 'The Telegram Bot API methods with the standard library. The token is only in the URL path.'),
 'telegram_bot': ('Telegram bot', "The bot's core: long polling on its own thread, only the configured chat, commands, buttons, one-time confirmations, the outbox."),
 'bot_app': ('Telegram bot', 'BotApp: every bot module knows it; the bot is started / restarted under one lock.'),
 'bot_commands': ('Telegram bot', '/status, /doctor, /profile read; /wake, /sleep and profile selection only after Yes.'),
 'bot_notify': ('Telegram bot', 'Notifications: a new shot (the questionnaire starts), Ready after Wake, machine offline.'),
 'bot_questionnaire': ('Telegram bot', 'The questionnaire after a shot: rating, taste, coffee, grind, dose, note, then saving.'),
 'bot_analysis': ('Telegram bot', '/explain, /digest (7 days, no AI) and /bag (coffee stock).'),
 'bot_state': ('Telegram bot', "The bot's state (data/telegram/state.json): offset, questionnaire, confirmations, outbox; atomic save."),
 'server': ('Server', 'The local server: the request handler (static pages, the system routes), the route tables of all /api routes and the wiring of the modules.'),
 'routes_machine': ('Server', 'Handler mixin: the machine routes (state, mode, shot, profiles, backflush, cleaning, live sample, proxy switch, pump model); split out of server.py in 1.5.22.'),
 'routes_shots': ('Server', 'Handler mixin: the shot routes (list, one shot, ratings and notes, pins, archive and sync, delete, insights); split out of server.py in 1.5.22.'),
 'routes_pid': ('Server', 'Handler mixin: the PID routes (the PID and its history, curves, settings, the AI opinion); split out of server.py in 1.5.22.'),
 'routes_library': ('Server', 'Handler mixin: the library routes (coffees, milk, gear, generated profiles); split out of server.py in 1.5.22.'),
 'routes_ai': ('Server', 'Handler mixin: the AI routes (Explain this shot and its follow-ups, the coach, the profile suggestion, the coffee advice, the settings test); split out of server.py in 1.5.22.'),
 'common': ('Server', 'Shared helpers: APP_VERSION, time and text helpers, atomic write, NotFound, the machine-unreachable message.'),
 'js_engines': ('Server', "Runs the pages' JS engines with Node.js for the bot: the same diagnosis and score as on the pages."),
}
JS = {
 'shell': ('Shared shell', "Every page's header: theme (light / dark), the Settings dialog, navigation; it loads btn-icons.js. A theme change sends gm-theme-changed."),
 'btn-icons': ('Shared shell', 'The same pictogram on every action button on every page: it picks a symbol of icons/ui.svg by the label and recognises buttons drawn later (loaded by shell.js).'),
 'url-shot': ('Shared shell', "Reads the ?shot=<id> link (the bot's 'Open in BenchMate' button)."),
 'backup-page': ('Dashboard and machine', 'Diagnose -> Update and backup: back up now, list, plan and the confirmed Restore of a machine backup; 1.5.28.'),
 'machine-backup-card': ('Dashboard and machine', 'The texts and markup of the machine backup tab (list, restore plan, selection, confirmation, results); pure functions.'),
 'support-dump': ('Dashboard and machine', 'Diagnose -> Health: the crash dump card (fetch the core dump of the machine, keep, download, delete); 1.5.31.'),
 'health-view': ('Dashboard and machine', 'Diagnose -> Health: the markup (pure): the verdict, the parts in the order of the water, worth doing, and the week dots of Cleaning.'),
 'link-events-card': ('Dashboard and machine', 'Diagnose -> Health: the connection log card (when the link went quiet, whose it was, what was asked then); reads /api/link/events.'),
 'uptime-card': ('Dashboard and machine', 'Diagnose -> Health: how long the display was powered on per day, week or month; reads /api/uptime.'),
 'util': ('Shared shell', 'esc (HTML-safe text) and api / post (a request to this server), shared by the page modules instead of a copy in each; icon(name) writes a symbol of icons/ui.svg.'),
 'ui-specimen': ('Shared shell', "The developer page's (ui-specimen.html) logic: theme, palette, density, colour swatches with contrast, demo dialogs. It talks to neither server nor machine."),
 'ui/shell-bar': ('Shared shell', 'The app bar and the area switches of every page from ONE list (1.5): a page carries only an empty header, this fills it; shell.js adds the behaviour.'),
 'live-view': ('Dashboard and machine', "The Dashboard's live view without DOM: sample, 5-minute window, axes, numbers, the water gauge."),
 'dash-last': ('Dashboard and machine', "The Dashboard's Last shot panel (figures, chart, the next change) and the Recent shots tiles; reads this server's own copies only."),
 'dash-lanes': ('Dashboard and machine', 'The Dashboard chart in three lanes on one time axis.'),
 'dash-state': ('Dashboard and machine', "The Dashboard's state model (1.5): what the machine is doing in one word and one line, the last shot as a small card; only computes, sends and reads nothing."),
 'gauges': ('Dashboard and machine', 'Live displays: the ring and bar of the Dashboard, the straight scale of the backflush run.'),
 'machine': ('Dashboard and machine', "Diagnose machine-state panel (live /ws sample + the latest shots)."),
 'machine-health-engine': ('Dashboard and machine', "Scoring the machine's health (with calibration). The bot runs it too."),
 'charts/core': ('Shot engines', "The chart kit's pure core (1.5): numbers, round ticks, linear scale, the polyline of samples, nearest sample, phase spans, a plain-words summary of a curve for screen readers. No DOM."),
 'charts/timeseries': ('Dashboard and machine', "The chart kit's lane chart (1.5): several lanes under one time axis, live number, a hide button, a crosshair for pointer and finger, redraws on resize."),
 'shot-parser': ('Shot engines', 'Normalising a shot and splitting it into phases. Almost every analyser depends on it.'),
 'execution-score': ('Shot engines', 'Execution score: the Machine (-70) and Puck (-30) parts; temperature stability and offset apart; the total over the measured parts.'),
 'diagnostic-engine': ('Shot engines', "One shot's diagnosis: technical score, the next change, findings. The bot runs it too."),
 'trend-engine': ('Shot engines', 'Trends over several shots from the diagnosis.'),
 'tech-scores': ('Shot engines', "The shots' technical score computed in the browser, stored by the server (score_key)."),
 'gear-engine': ('Shot engines', 'Gear without DOM: the shots with a basket or puck screen, doses against its range, where the coffees landed on the grinder, the weight stops.'),
 'insights-engine': ('Shot engines', 'Insights without DOM: filtering, header, trend, average recipe, series.'),
 'bean-working': ('Shot engines', "Beans -> What works without DOM: the favourites' recipe window and the execution score by the age of the beans; 1.5.32."),
 'shot-diagnosis': ('Shot engines', "The Viewer's diagnosis card: score, suggestion, profile check, repeatability."),
 'shot-explain': ('Shot engines', "The 'Explain this shot' summary that goes to the AI, and the follow-up conversation's HTML and request body (1.5.53). The bot runs it too."),
 'coach-context': ('Shot engines', 'Which shots and what goes to the AI coach.'),
 'readout-card': ('Shot engines', 'The card floating beside the chart: time, phase, numbers.'),
 'score-strip': ('Shot engines', 'The strip that tells how a shot went: technical score, machine / puck sub-scores, the one change to try next. Shared by Analysis and Viewer; pure (returns text).'),
 'trend-filter': ('Shot engines', "The Diagnosis tab's Trends card choices: Last 10/20/40/All order, profiles with their shot counts, what the trend shows and what Load history loads; a pure module."),
 'analysis-engine': ('Analysis', 'Phase metrics, a shot made small for comparing, what differed (figures and a sentence), the averages per profile.'),
 'analysis-chart': ('Analysis', "The Analysis page's drawings as SVG, with pure functions."),
 'analysis-page': ('Analysis', "The Analysis page's controller: Compare (up to four shots against the usual of their profile or coffee), Shots (the table with search and pins), Profiles, and the sync."),
 'pid-advice': ('PID', 'Rule-based PID advice: at most one small step, with a reason.'),
 'pid-context': ('PID', "What goes into the AI's 'Ask AI' PID question (numbers only)."),
 'pid-figures': ('PID', "A shot's PID-related numbers: water that flowed, temperature holding."),
 'pid-model': ('PID', "Fitting a boiler model to the heat-ups and the PID that follows from it."),
 'pid-model-card': ('PID', "HTML of the 'Model from your heat-ups' card."),
 'pid-flushes-card': ('PID', "The 'Last 20 flushes' card on Diagnose -> PID: a row per flush or backflush with its PID, the dip, the time back to the target, the overshoot and the full-power seconds. Reads only."),
 'pid-heatups-card': ('PID', "The 'Last 20 heat-ups' card on Diagnose -> PID: a row per settled heat-up with its PID and figures; a row opens its temperature and heater curve. Reads only."),
 'pid-sim': ('PID', "The PID simulator's engine (1.5.5): the boiler model (dead time, lag, heating rate) and the controller (P, I, D, Kff, 1 Hz), scenarios (heat-up, shot, step, recorded shot), metrics and the search for the best Ks. Pure, no network."),
 'pid-sim-card': ('PID', "The 'PID simulator' card on Diagnose -> PID: four sliders, four scenarios, chart, pinned runs, presets. Reads only; never writes to the machine."),
 'pump-model': ('PID', "The pump flow model's maths (1.5.11): the machine's '10.205,5.521' or 'a,b,c,d' value, the most the pump gives at a pressure, the scale-against-model comparison of recent shots. Pure."),
 'pump-model-card': ('PID', "HTML of the 'Pump flow' card on Diagnose -> PID: values at 1 and 9 bar, the 0-12 bar curve, what the shots show. Reads only."),
 'pid-overview': ('PID', 'Diagnose -> PID, the top (pure): the last heat-up now beside one under another PID, a row per PID.'),
 'pid-page': ('PID', "Diagnose -> PID: the machine's PID, heat-ups, the rule suggestion, boiler model, Pump flow card, PID simulator and the AI opinion. Reads only."),
 'profile-engine': ('Profiles', 'The shared profile engine (the single source for the browser and the JSX generator). Pure model code.'),
 'profile-analyzer': ('Profiles', 'Reading profile phases and targets, validation.'),
 'profile-diff': ('Profiles', 'What an AI profile changes: the current and the suggested on one chart.'),
 'profile-library': ('Profiles', 'Profiles without DOM: which shots belong to which profile, a plan as a curve and in words, what the shots say.'),
 'profile-view': ('Profiles', 'Your profiles: the list with curves, the chosen profile with its real shots, its buttons, and the two views of the page.'),
 'profile-proposal': ('Profiles', "Applying AI-suggested profile changes to a COPY of the profile."),
 'profile-ref': ('Profiles', "A shot's profile_ref: which profile version it was made with."),
 'grind-start': ('Profiles', 'Where to set the grinder for a profile, coffee, grinder, basket and puck screen: from your shots, and from the AI on request.'),
 'profile-suggest': ('Profiles', "What goes to the AI for the generator's suggestion."),
 'profile-page': ('Profiles', "The Profiles page's logic: the new profile, the editor and every write; a classic script after profile-engine.js and profile-library.js."),
 'flavor-data': ('Coffee and flavour', "The flavour taxonomy (generated): the wheel's 9 categories, 28 groups, 85 notes in English and Hungarian, the aliases and the number of the CoffeeWheel group and note colours (the colours are in theme.css)."),
 'flavor-match': ('Coffee and flavour', 'Matching free-text flavour notes to the taxonomy: English and Hungarian names, aliases, accent- and plural-insensitive; the match tells its level (note, group, family).'),
 'flavor-wheel': ('Coffee and flavour', "The flavour wheel's SVG: every segment in its own colour (the CoffeeWheel colours), a thick outer ring, every name in white on its segment (a long name in two lines or along the arc); matches and the selected path stay coloured, the rest recedes (Beans, Lexicon), or the small wheel's spotlight. English or Hungarian labels."),
 'flavor-card': ('Coffee and flavour', "The detail card of one flavour (name in both languages, path, level, other spellings, the flavours inside it); pure, returns HTML."),
 'flavour-wheel-page': ('Coffee and flavour', 'The Flavour wheel page: the library\'s coffees on the wheel, search in English and Hungarian, the card of a coffee, a family or a flavour; read only.'),
 'flavor-coffees': ('Coffee and flavour', 'The library\'s coffees on the wheel: which notes land where, how many coffees have a flavour, the families in order and the sentences in both languages; pure.'),
 'info-page': ('Shared shell', 'The Info page: the list of parts, one part at a time by its address, the places as a filter, the search in the texts, the live lines; read only.'),
 'coffee-water-page': ('Coffee and flavour', 'The Coffee water page: the calculator (recipe, litres, a step of KH), the steps with the same grams, the water each coffee suits; read only.'),
 'inventory': ('Coffee and flavour', 'Coffee-stock rules: bags, what is left, the bag in use, dose, freshness, recipe ratio.'),
 'bean-merge': ('Coffee and flavour', "Field-level merging of the rule-based and the Gemini reading."),
 'coffee-advice': ('Coffee and flavour', 'The Coffee advice panel: what to look for and what to buy.'),
 'water-recipes': ('Coffee and flavour', 'Coffee water: four recipes from distilled water and two salts, the grams for any amount (mix), the rule for the suggestion.'),
 'world-map': ('Coffee and flavour', 'The coffee world map with the origin countries.'),
 'flags': ('Coffee and flavour', "Country flags as small inline SVG for the map's tooltip."),
 'gear-strip': ('Coffee and flavour', "The gear in use as one readable line (the Shot Viewer's header, the Profiles page's scale step); only reads /api/equipment."),
 'viewer/main': ('Shot Viewer', "The Viewer's controller: the list view and the shot view (?shot=, ‹ List, previous / next; 1.5.56); ties the store, the library, the chart, the table, the files and the sync together."),
 'shots/navigator': ('Shot Viewer', "The Viewer's bar above the shot list (search, sort, filters, count, chips) and the Shots pages' head actions (Sync icon, ⋯ menu); pure strings plus the mount."),
 'shots/shot-table': ('Shot Viewer', "The Viewer's shot list with a small curve per shot, how rows sort (also Analysis' table), a shot's name and figures (also the Dashboard's), the bar above one shot; pure (tests/run-shot-table.mjs)."),
 'viewer/store': ('Shot Viewer', "The Viewer's state: synced and file-read shots, which one is open. No DOM."),
 'viewer/library': ('Shot Viewer', "Which shots are listed (search, filters, sort: pure) and the list (from shots/shot-table.js)."),
 'viewer/chart': ('Shot Viewer', 'Time-series charts as SVG, phase bands, zoom maths.'),
 'viewer/chartview': ('Shot Viewer', 'The chart card in the browser: legend, zoom, readout, replay.'),
 'viewer/replay': ('Shot Viewer', 'The replay clock: time is always a parameter, there is no timer.'),
 'viewer/phases': ('Shot Viewer', 'Per-phase numbers and the phase table rows.'),
 'viewer/tableview': ('Shot Viewer', "The phase table card with its toggles."),
 'viewer/tabs': ('Shot Viewer', "Tabs of the Viewer's details (Phases, Diagnosis, PID): WAI-ARIA tabs, arrows, Home / End, the last tab remembered; the key rules are pure code."),
 'viewer/coffee-picker': ('Shot Viewer', "The shot editor's coffee sheet: the last used first, used-up ones folded, roaster / process / roast age / grams left in each row."),
'viewer/notes': ('Shot Viewer', "Rating and notes: the card's numbers and the Saved mark, the pencil editor (JSON download, Delete, Grinder RPM field), the bulk editor. Writes to the machine only when confirmed."),
 'viewer/milk': ('Shot Viewer', "The shot's milk row: drink chips, milk choice, the new-carton question."),
 'viewer/pid': ('Shot Viewer', 'The PID icon on a shot: the PID in force and the heat-up.'),
 'viewer/remove': ('Shot Viewer', 'Deleting shots: always asks; from the machine only after the mark and a second question.'),
 'viewer/sync': ('Shot Viewer', 'Sync with the machine (read only): profiles, then shots.'),
 'viewer/files': ('Shot Viewer', 'Shot files from the machine: drag, picker, folder.'),
 'viewer/icons': ('Shot Viewer', 'Which symbol of icons/ui.svg shows why a shot stopped and which curve is which.'),
 'viewer/shortcuts': ('Shot Viewer', 'Keyboard shortcuts and the help sheet.'),
 'bean-working-card': ('Inventory -> Beans', "The What works card of a coffee's details (markup, mount, scoring of the coffee's unscored shots); 1.5.32."),
 'beans-page': ('Inventory -> Beans', "The Beans page's logic (a classic script, moved out of beans.html in 1.5.21): library, editor (a new bean read from a roaster's page or pasted text, Open JSON file; 1.5.66), stock, usage, water, advice."),
 'dashboard-page': ('Dashboard', "The Dashboard's logic (a module, moved out of index.html in 1.5.21): live view, chart lanes, mode and profile controls, Start / Stop shot."),
 'firmware-page': ('Diagnose', "Diagnose -> Update and backup: the machine's versions, its update channel (one question) and its own over-the-air update (two questions, a backup first), polled until the machine runs the new version."),
 'diagnose-page': ('Diagnose', "The Diagnose page's logic (a module, moved out of diagnose.html in 1.5.21): tabs, cleaning, backflush guide, proxy link."),
 'insights-page': ('Shots -> Insights', "The Insights page's logic (a module, moved out of shot-insights.html in 1.5.21): rows, filters, trends, AI coach, map."),
 'usage-page': ('Shots -> Usage', "The Usage page's logic: the coffee and the milk of the same weeks, one range for both, what they cost."),
 'generator-page': ('Profiles generator', "The generator page's logic (modules, moved out of generator.html in 1.5.21): the editor, saved profiles, the send to the machine."),
 'generator-page-3': ('Profiles generator', "The generator page's third module (moved out of generator.html in 1.5.21)."),
 'milk-page': ('Inventory -> Milk', "The Milk page's logic (a classic script, moved out of milk.html in 1.5.21)."),
 'gear-page': ('Inventory -> Gear', "The Gear page: the four parts in use as drawings, what the shots say about the picked one, its data and the forms."),
}
PAGES = {
 'index': ('Dashboard', 'Live view: chart, gauges, machine mode and profile choice, Start / Stop shot.'),
 'dashboard': ('Dashboard (redirect)', 'The old address: forwards to index.html.'),
 'diagnose': ('Diagnose', 'Machine health, backflush, cleaning and the PID card.'),
 'gear': ('Inventory -> Gear', 'Grinders, baskets, puck screens, scales.'),
 'generator': ('Profiles generator', 'The profile generator: coffee -> flavour -> name and save; AI suggestion; the saved and machine profiles open as the Profiles pop-up in the middle (1.5.61); a row has only a pencil, everything else (send, download, rename, delete, select) is in the editor dialog. On a phone the save bar appears only when something changed.'),
 'info': ('Info', 'The help page: the machine, this server and the outside world as a filter, a list of parts, and one part at a time with what it does, writes and sends.'),
 'milk': ('Inventory -> Milk', 'The open carton and its drink buttons, the shelf, the drinks by day.'),
 'knowledge': ('Knowledge -> Flavour wheel', 'The Knowledge tab: the coffees of the library on the flavour wheel, searchable in English and Hungarian, with a card per coffee, family and flavour; the switch to Coffee water.'),
 'coffee-water': ('Knowledge -> Coffee water', 'Coffee water: a calculator for four recipes from distilled water and two salts, making it, which coffee it suits, the machine-protection caution.'),
 'flavour-wheel': ('Flavour wheel (redirect)', 'The old address: forwards to knowledge.html.'),
 'beans': ('Inventory -> Beans', "The coffee library: + New bean reads a roaster's page (no Import dialog since 1.5.66), editor, stock, the list of coffees beside the chosen one with its freshness lane and last shots, the flavour wheel (the dialog always opens in English, with the Lexicon's wheel), water advisor, advice."),
 'shot-analysis': ('Shots -> Analysis', 'Up to four shots side by side against the usual of their profile or coffee, the table to pick them from, and the averages per profile.'),
 'shot-insights': ('Shots -> Insights', 'Trends, AI coach, coffee year, map.'),
 'shot-usage': ('Shots -> Usage', 'How much coffee and milk was used, week by week, and what they cost.'),
 'shot-viewer': ('Shots -> Viewer', "A full-width list view (table / phone cards) and a shot view (1.5.56). One shot on one card: name, numbers (Grinder RPM too), the Saved mark (BenchMate / GaggiMate), the PID button and the pencil in the rating row; chart, phase table, diagnosis, Explain this shot with follow-up questions."),
 'ui-specimen': ('UI specimen', 'Developer sample page: colours, contrast, palette comparison, demo dialogs.'),
}
CSS = {
    'sheet': ('Shot Viewer', 'The choice sheet: the button that opens it and its rows.'),
 'theme': ('Shared shell', 'All colour and font tokens (--gm-*), dark and light values. The ONLY place for colour literals.'),
 'styles': ('Shared shell', 'Shared styles for every page (cards, buttons, grid).'),
 'ui': ('Shared shell', 'The 1.5 shared components (ui.css): buttons, tags, cards, dialogs; tokens only.'),
 'beans': ('Inventory -> Beans', "The Beans page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'dashboard': ('Dashboard', "The Dashboard page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'diagnose': ('Diagnose', "The Diagnose page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'shot-analysis': ('Shots -> Analysis', "The Analysis page's own styles (.an-*); colours only as tokens."),
 'shot-insights': ('Shots -> Insights', "The Insights page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'shot-usage': ('Shots -> Usage', "The Usage page's own styles, on top of shot-insights.css; colours only as tokens."),
 'generator': ('Profiles generator', "The generator page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'milk': ('Inventory -> Milk', "The Milk page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'gear': ('Inventory -> Gear', "The Gear page's own styles (moved out of its html in 1.5.21); colours only as tokens."),
 'info': ('Shared shell', "The Info page's own styles (.in-*); colours only as tokens."),
 'knowledge': ('Knowledge', "The two Knowledge pages' own styles (.kn-*); colours only as tokens."),
 'theme-warm': ('Shared shell', 'The proposal for a warmer light theme (Porcelain Warm), tried on the ui-specimen page.'),
 'shot-diagnosis': ('Shot engines', "Styles of the Viewer's diagnosis card."),
 'flavor-wheel': ('Coffee and flavour', "Styles of the flavour wheel."),
 'world-map': ('Coffee and flavour', 'Styles of the coffee world map.'),
 'shots/figures': ('Shot Viewer', "A shot's figures and its small curve: the Dashboard's last shot and recent shots, the Viewer's list and head."),
 'shots/navigator': ('Shot Viewer', "The bar above the Viewer's shot list (.nv-*)."),
 'shots/shots': ('Shot Viewer', "The Shots pages' head row, the Viewer's shot list and the shot bar (.st-*); tokens only."),
 'viewer/chart-card': ('Shot Viewer', 'The shot chart card (.vw-*) of the Viewer.'),
}
# a route's prefix -> the modules that serve it, used only when the handler's own code names none
ROUTE_TO_PY = [
 ('/api/status', ['machine_control', 'machine_ws']), ('/api/live', ['live_watch', 'machine_ws']),
 ('/api/machine/notes', ['machine_notes']), ('/api/machine/pump-model', ['pump_model']), ('/api/machine', ['machine_control']),
 ('/api/backflush', ['machine_control']), ('/api/profiles/library', ['profile_library']), ('/api/profiles/generated', ['generated_profiles']),
 ('/api/profiles/machine', ['machine_control', 'profile_cache']), ('/api/profiles/select', ['machine_control']),
 ('/api/profiles/send', ['machine_control']), ('/api/profiles', ['profile_cache', 'profile_versions']),
 ('/api/sync', ['history_sync']), ('/api/archive', ['history_sync']),
 ('/api/shots/explain', ['shot_explain']), ('/api/shots/notes', ['shot_notes', 'machine_notes']),
 ('/api/shots/delete', ['shot_remove']), ('/api/shots/pins', ['shot_pins']), ('/api/shots/favorites', ['shot_favorites']), ('/api/shots/tests', ['shot_favorites']), ('/api/shots', ['shot_list', 'shot_log']),
 ('/api/insights', ['shot_list']), ('/api/notes', ['shot_notes']),
 ('/api/beans/reread', ['bean_ai']), ('/api/beans/notes-english', ['gemini_client']),
 ('/api/beans', ['bean_import', 'shot_notes']), ('/api/coffee-advice', ['coffee_advice']),
 ('/api/milk/logo', ['milk_logo']), ('/api/milk', ['milk_store']), ('/api/equipment', ['equipment_store']),
 ('/api/pid/advice', ['pid_advice']), ('/api/pid', ['pid_log', 'pid_curves']),
 ('/api/coach', ['shot_coach']), ('/api/profile-suggest', ['profile_suggest']), ('/api/grind-start', ['grind_start']),
 ('/api/explain', ['gemini_client']), ('/api/ai', ['gemini_client']),
 ('/api/proxy', ['gm_proxy']), ('/api/telegram', ['bot_app']), ('/api/settings', ['app_settings']), ('/api/backup', ['backup']),
]
PAIRS = [  # the same job on both sides of the wire
 ('js:shot-explain', 'py:shot_explain'), ('js:coach-context', 'py:shot_coach'), ('js:profile-suggest', 'py:profile_suggest'), ('js:grind-start', 'py:grind_start'),
 ('js:pid-context', 'py:pid_advice'), ('js:coffee-advice', 'py:coffee_advice'), ('js:bean-merge', 'py:bean_ai'),
 ('js:tech-scores', 'py:shot_list'), ('js:viewer/store', 'py:shot_list'), ('js:viewer/sync', 'py:history_sync'),
 ('js:viewer/notes', 'py:machine_notes'), ('js:viewer/notes', 'py:shot_notes'), ('js:viewer/remove', 'py:shot_remove'),
 ('js:viewer/milk', 'py:milk_store'), ('js:viewer/pid', 'py:pid_log'), ('js:pid-page', 'py:pid_log'), ('js:pid-page', 'py:pid_curves'),
 ('js:live-view', 'py:live_watch'), ('js:profile-ref', 'py:profile_versions'), ('js:inventory', 'py:shot_notes'),
 ('js:diagnostic-engine', 'py:js_engines'), ('js:tech-scores', 'py:js_engines'), ('js:shot-explain', 'py:js_engines'),
 ('js:machine-health-engine', 'py:js_engines'), ('js:profile-engine', 'py:generated_profiles'),
 ('js:shell', 'py:gm_proxy'), ('js:pump-model-card', 'py:pump_model'), ('js:pid-page', 'py:pump_model'),
 ('js:viewer/files', 'py:shot_log'), ('js:machine', 'py:machine_ws'),
]
RULES = [
 ('one-ws', 'One websocket to the machine', 'The machine keeps at most 3 websocket clients and drops the oldest. Only the shared MachineLink connects; the bot uses it too. Never open a second one.', ['py:machine_ws', 'py:machine_control', 'py:bot_app']),
 ('merge-notes', 'Writing a note: merge', "The machine replaces the whole note file. Read the current note, replace only BenchMate's own fields, write it back. Never send a partial note.", ['py:machine_notes', 'py:shot_notes', 'js:viewer/notes']),
 ('confirmed-writes', 'The machine is only written to when confirmed', 'Profile send / delete / select, modes, Start / Stop, backflush, note write-back, deleting on the machine, the Restore of a machine backup: only on an explicit, confirmed user action. Everything else only reads.', ['py:machine_control', 'py:machine_notes', 'py:shot_remove', 'py:machine_backup', 'py:bot_commands']),
 ('test-isolation', 'Tests never reach the real machine', 'net_guard lets only loopback through in test mode. Every host (machine, Pi, Telegram, Gemini, Groq) is a local mock. The first line of a new test file: import testmode.', ['py:net_guard', 'py:netio', 'py:telegram_api', 'py:gemini_client']),
 ('outbound-on-request', 'Outgoing network only on request', 'Data goes out to the internet only on a button press (AI, roaster page, milk logo), plus the Telegram bot\'s outgoing connection. No names, notes, dates or addresses go with the PID questions.', ['py:gemini_client', 'py:bean_import', 'py:milk_logo', 'py:telegram_api', 'py:pid_advice']),
 ('no-secrets', 'No secrets in the repository', 'The keys are Podman secrets on the Pi (/run/secrets), environment variables locally. Tests point at mocks.', ['py:gemini_client', 'py:telegram_api', 'py:app_settings']),
 ('colour-tokens', 'Colours only as tokens', 'A colour literal may only be in theme.css (--gm-* tokens: dark in the bare :root, light in data-theme="light"). test_no_hardcoded_colours.py checks it; inline <svg> artwork is the exception.', ['css:theme', 'css:styles', 'js:flavor-wheel']),
 ('pure-engines', 'The engines are pure', 'The *-engine.js files and their kin touch no DOM, network or storage: they are testable in Node (tests/run-*.mjs). The DOM part is in a separate file.', ['js:shot-parser', 'js:diagnostic-engine', 'js:execution-score', 'js:analysis-engine', 'js:insights-engine', 'js:pid-model', 'js:pid-sim', 'js:pump-model', 'js:flavor-match']),
 ('one-engine-two-places', 'One engine, two places', "The page and the Telegram bot run the same JS engine (node/engines.mjs through js_engines.py). When an engine's output changes, the bot changes too.", ['py:js_engines', 'js:diagnostic-engine', 'js:tech-scores', 'js:shot-explain', 'js:machine-health-engine']),
 ('version-tag', 'A new version tag with every release', 'APP_VERSION (backend/common.py) and the README line "Version 1.5.N," rise together, the release is tagged v1.5.N (v1.5 and master on the same commit), so the Pi builds a new image.', ['py:common']),
]
QUALITY = [  # the generic test nodes get their counts from the folder
 ('test:server', 'test_*.py', r'test_.*\.py', 'Server and page tests, each in its own process in test mode (local mocks only). The file starts with import testmode.'),
 ('test:engines', 'run-*.mjs', r'run-.*\.mjs', 'Node tests for the pure engines (no DOM, no network).'),
 ('test:checks', 'check_*.py', r'check_.*\.py', 'Playwright scripts for developer use (capture_pages.Rig: a temporary copy + a mock machine). They are not in the full run.'),
]

nodes, edges, seen = [], [], set()


def add(id_, label, sup, group, desc, kind, **kw):
    nodes.append(dict(id=id_, label=label, sup=sup, group=group, desc=desc, kind=kind, lines=kw.get('lines', 0), bytes=kw.get('bytes', 0),
                      file=kw.get('file', ''), head=kw.get('head', ''), line=kw.get('line', 0), sig=kw.get('sig', ''), doc=kw.get('doc', ''), parent=kw.get('parent', '')))


def read(p):
    return p.read_text(encoding='utf-8', errors='replace')


def squash(s, n=420):
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def head_of(p, kind, text):
    """The file's own opening words: a Python docstring, the leading comment of a JS / CSS file, an HTML title."""
    if kind == 'py':
        try:
            return squash(ast.get_docstring(ast.parse(text)) or '')
        except SyntaxError:
            return ''
    if kind == 'js':
        out = []
        for line in text.split('\n'):
            m = re.match(r'\s*//\s?(.*)', line)
            if not m:
                if out or line.strip() and not line.startswith("'use strict'"):
                    break
                continue
            out.append(m.group(1))
        return squash(' '.join(out))
    if kind == 'css':
        m = re.match(r'\s*/\*(.*?)\*/', text, re.S)
        return squash(m.group(1)) if m else ''
    if kind == 'page':
        m = re.search(r'<title>([^<]*)', text)
        return squash(m.group(1)) if m else ''
    return ''


def line_count(text):
    return text.count('\n') + 1


# ---------- files ----------
texts = {}
for n, (g, d) in PY.items():
    p = be / (n + '.py'); assert p.exists(), n
    t = read(p); texts['py:' + n] = t
    add('py:' + n, n + '.py', 'Backend', g, d, 'py', lines=line_count(t), bytes=len(t.encode()), file='backend/' + n + '.py', head=head_of(p, 'py', t))
for n, (g, d) in JS.items():
    p = web / (n + '.js'); assert p.exists(), n
    t = read(p); texts['js:' + n] = t
    add('js:' + n, n + '.js', 'Frontend', g, d, 'js', lines=line_count(t), bytes=len(t.encode()), file='web/' + n + '.js', head=head_of(p, 'js', t))
for n, (g, d) in PAGES.items():
    p = web / (n + '.html'); assert p.exists(), n
    t = read(p); texts['page:' + n] = t
    add('page:' + n, n + '.html', 'Frontend', 'Pages', g + ' – ' + d, 'page', lines=line_count(t), bytes=len(t.encode()), file='web/' + n + '.html', head=head_of(p, 'page', t))
for n, (g, d) in CSS.items():
    p = web / (n + '.css'); assert p.exists(), n
    t = read(p); texts['css:' + n] = t
    add('css:' + n, n + '.css', 'Frontend', g, d, 'css', lines=line_count(t), bytes=len(t.encode()), file='web/' + n + '.css', head=head_of(p, 'css', t))

# every file on disk is in the map
for p in be.glob('*.py'):
    assert p.stem in PY, f'backend/{p.name} has no description in build_map.py'
for p in web.glob('*.js'):
    assert p.stem in JS, f'web/{p.name} has no description in build_map.py'
for d in ('viewer', 'ui', 'charts', 'shots'):
    for p in (web / d).glob('*.js'):
        assert d + '/' + p.stem in JS, f'web/{d}/{p.name} has no description in build_map.py'
for p in web.glob('*.css'):
    assert p.stem in CSS, f'web/{p.name} has no description in build_map.py'
for d in ('viewer', 'ui', 'charts', 'shots'):
    for p in (web / d).glob('*.css'):
        assert d + '/' + p.stem in CSS, f'web/{d}/{p.name} has no description in build_map.py'
for p in web.glob('*.html'):
    assert p.stem in PAGES, f'web/{p.name} has no description in build_map.py'

ids = {n['id'] for n in nodes}


def edge(a, b, t):
    if a in ids and b in ids and a != b and (a, b, t) not in seen:
        seen.add((a, b, t)); edges.append(dict(a=a, b=b, t=t))


# ---------- symbols ----------
symbols = {}   # file id -> {name: sym id}


def add_symbol(fid, name, kind, line, sig, doc):
    sid = f'sym:{fid}:{name}'
    f = next(n for n in nodes if n['id'] == fid)
    add(sid, name, f['sup'], f['group'], doc or sig, 'sym', file=f['file'], line=line, sig=sig, doc=doc, parent=fid)
    ids.add(sid)
    symbols.setdefault(fid, {})[name] = sid


def doc1(s):
    s = (s or '').strip().split('\n\n')[0]
    return squash(s, 200)


for n in PY:
    fid = 'py:' + n
    try:
        tree = ast.parse(texts[fid])
    except SyntaxError:
        continue
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith('_'):
            if isinstance(node, ast.ClassDef):
                sig = 'class ' + node.name + ('(' + ', '.join(ast.unparse(b) for b in node.bases) + ')' if node.bases else '')
            else:
                sig = ('async def ' if isinstance(node, ast.AsyncFunctionDef) else 'def ') + node.name + '(' + ast.unparse(node.args) + ')'
            add_symbol(fid, node.name, 'class' if isinstance(node, ast.ClassDef) else 'fn', node.lineno, squash(sig, 110), doc1(ast.get_docstring(node)))

EXPORT = re.compile(r'^export\s+(?:async\s+)?(?:(function)\s*\*?\s+(\w+)\s*\(([^)]*)\)|(const|let|class)\s+(\w+))', re.M)
TOPFN = re.compile(r'^(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)', re.M)
for n in JS:
    fid = 'js:' + n
    t = texts[fid]
    lines = t.split('\n')

    def doc_above(i):
        out = []
        j = i - 1
        while j >= 0 and lines[j].strip().startswith(('//', '*', '/**', '*/')):  # noqa: B023 (used within this iteration)
            out.insert(0, re.sub(r'^\s*(//|/\*\*|\*/|\*)\s?', '', lines[j]).strip()); j -= 1  # noqa: B023 (used within this iteration)
        return squash(' '.join(x for x in out if x), 200)
    found = list(EXPORT.finditer(t))
    for m in found:
        i = t.count('\n', 0, m.start())
        if m.group(1):
            add_symbol(fid, m.group(2), 'fn', i + 1, squash(f'function {m.group(2)}({m.group(3).strip()})', 110), doc_above(i))
        else:
            add_symbol(fid, m.group(5), 'class' if m.group(4) == 'class' else 'const', i + 1, f'{m.group(4)} {m.group(5)}', doc_above(i))
    if not found:   # a classic script: its top-level functions
        for m in TOPFN.finditer(t):
            i = t.count('\n', 0, m.start())
            add_symbol(fid, m.group(1), 'fn', i + 1, squash(f'function {m.group(1)}({m.group(2).strip()})', 110), doc_above(i))
ids = {n['id'] for n in nodes}

# ---------- imports (file -> file, file -> symbol) ----------
JS_IMPORT = re.compile(r"import\s*(?:\{([^}]*)\}|[\w*\s,]+?)\s*from\s*'(\./|\.\./)([\w\-/]+)\.js'")


def js_key(n, m):
    base = n.rsplit('/', 1)[0] + '/' if '/' in n else ''
    prefix, tgt = m.group(2), m.group(3)
    if prefix == '../':
        return tgt
    key = (base + tgt) if '/' not in tgt else tgt
    if base and 'js:' + base + tgt not in ids:
        key = tgt
    return key


def js_edges(src_id, text, n):
    for m in JS_IMPORT.finditer(text):
        key = js_key(n, m)
        edge(src_id, 'js:' + key, 'imp')
        for name in (m.group(1) or '').split(','):
            name = name.strip().split(' as ')[0].strip()
            if name and name in symbols.get('js:' + key, {}):
                edge(src_id, symbols['js:' + key][name], 'sym')


for n in JS:
    js_edges('js:' + n, texts['js:' + n], n)
for n in PAGES:
    fid = 'page:' + n
    s = texts[fid]
    for m in set(re.findall(r"""(?:src=["']|from\s+['"]|import\(['"])\.?/?([\w\-/]+)\.js""", s)):
        edge(fid, 'js:' + m, 'imp')
    edge(fid, 'css:theme', 'imp'); edge(fid, 'css:styles', 'imp')
    for m in set(re.findall(r"""href=["']([\w\-]+)\.css""", s)):
        edge(fid, 'css:' + m, 'imp')
    for m in re.finditer(r"""<script[^>]*type="module"[^>]*>(.*?)</script>""", s, re.S):   # inline modules import by name too
        js_edges(fid, m.group(1), '')

for n in PY:
    fid = 'py:' + n
    s = texts[fid]
    for m in re.finditer(r'^\s*(?:from|import)\s+(?:backend\.)?([a-z_]+)', s, re.M):
        edge(fid, 'py:' + m.group(1), 'imp')
    for m in re.finditer(r'^\s*from\s+([a-z_]+)\s+import\s+(\([^)]*\)|[^\n]*)', s, re.M):
        for name in re.split(r'[,\s()]+', m.group(2)):
            if name and name in symbols.get('py:' + m.group(1), {}):
                edge(fid, symbols['py:' + m.group(1)][name], 'sym')
    for mod in PY:
        if mod != n and re.search(r'^\s*import\s+' + mod + r'\b', s, re.M):
            for name in set(re.findall(r'\b' + mod + r'\.(\w+)', s)):
                if name in symbols.get('py:' + mod, {}):
                    edge(fid, symbols['py:' + mod][name], 'sym')

# ---------- API routes: the tables of server.py, the handler of each, who calls it ----------
srv = texts['py:server']   # (the route tables are here; the handlers are in server.py and in the routes_*.py mixins)
handlers = {}   # handler name -> (file, line, doc, body)
imported = {}   # a name imported into server.py or a routes_*.py -> its module
for hfile in ['server'] + sorted(n for n in PY if n.startswith('routes_')):
    text = texts['py:' + hfile]
    for m in re.finditer(r'^    def (\w+)\(self[^)]*\):\n((?:(?!    def ).*\n?)*)', text, re.M):
        body = m.group(2)
        doc = re.match(r'\s+"""(.*?)"""', body, re.S)
        handlers[m.group(1)] = (hfile, text.count('\n', 0, m.start()) + 1, doc1(doc.group(1)) if doc else '', body)
    for m in re.finditer(r'^from\s+([a-z_]+)\s+import\s+(\([^)]*\)|[^\n]*)', text, re.M):
        for name in re.split(r'[,\s()]+', m.group(2)):
            if name and m.group(1) in PY:
                imported[name] = m.group(1)
routes = []     # (method, path, id)
for m in re.finditer(r"\('(/api/[^']*)',\s*'(get|post|delete|put)_(\w+)'\)", srv):
    path, method, hname = m.group(1), m.group(2).upper(), m.group(2) + '_' + m.group(3)
    hfile, line, doc, body = handlers.get(hname, ('server', 0, '', ''))
    rid = f'api:{method} {path}'
    if rid in ids:
        continue
    add(rid, f'{method} {path}', 'Backend', 'API routes', doc or f'Handled by {hname}() in {hfile}.py.', 'api', file=f'backend/{hfile}.py', line=line, sig=f'{hname}()', doc=doc)
    ids.add(rid); routes.append((method, path, rid))
    mods = {mod for mod in PY if mod not in ('server', 'common') and re.search(r'\b' + mod + r'\.', body)} | {imported[w] for w in set(re.findall(r'\b\w+\b', body)) if w in imported}
    mods.discard('server')
    if not mods:
        for pre, ms in ROUTE_TO_PY:
            if path.startswith(pre):
                mods = set(ms); break
    if hfile != 'server':
        mods.add(hfile)   # the routes_*.py mixin holding the handler serves it too (server.py would make every route one hub)
    for mod in sorted(mods):
        edge(rid, 'py:' + mod, 'serve')

CALL = re.compile(r"""['"`](/api/[\w/\-]*)""")


def route_for(path, method):
    cands = [r for r in routes if r[0] == method and (r[1] == path or (r[1].endswith('/') and path.startswith(r[1])))]
    if not cands:
        cands = [r for r in routes if r[1] == path or (r[1].endswith('/') and path.startswith(r[1]))]
    cands.sort(key=lambda r: -len(r[1]))
    return cands[0][2] if cands else None


for fid in [i for i in ids if i.startswith(('js:', 'page:'))]:
    s = texts.get(fid, '')
    for m in CALL.finditer(s):
        around = s[m.end():m.end() + 160]
        before = s[max(0, m.start() - 40):m.start()]
        method = 'GET'
        mm = re.search(r"""method:\s*['"](POST|DELETE|PUT)""", around)
        if mm:
            method = mm.group(1)
        elif re.search(r'(post|send|put)\w*\(\s*$', before, re.I):
            method = 'POST'
        elif re.search(r'(delete|remove)\w*\(\s*$', before, re.I):
            method = 'DELETE'
        rid = route_for(m.group(1), method)
        if rid:
            edge(fid, rid, 'api')

for a, b in PAIRS:
    edge(a, b, 'pair')
for rid, title, desc, mods in RULES:
    add('rule:' + rid, title, 'Quality', 'Rules', desc, 'rule'); ids.add('rule:' + rid)
    for m in mods:
        edge('rule:' + rid, m, 'rule')

# ---------- tests ----------
tfiles = [p for p in tests.iterdir() if p.suffix in ('.py', '.mjs')]
ttexts = {p.name: read(p) for p in tfiles}


def tests_for(n):
    k = n['kind']
    if k == 'py':
        pat = r'\b' + re.escape(n['label'][:-3]) + r'\b'
    elif k == 'js':
        stem = n['label'][:-3]
        pat = re.escape(stem) if '/' in stem else r'(?<![\w\-/])' + re.escape(stem) + r'\b'
    elif k in ('page', 'css'):
        pat = re.escape(n['label'])
    elif k == 'api':
        pat = re.escape(n['label'].split(' ', 1)[1].rstrip('/'))
    else:
        return []
    if n['id'] in ('py:common', 'py:server'):
        return []
    return sorted(name for name, v in ttexts.items() if re.search(pat, v))


for n in nodes:
    n['tests'] = tests_for(n)
for nid, label, pat, desc in QUALITY:
    c = sum(1 for p in tfiles if re.fullmatch(pat, p.name))
    add(nid, label, 'Quality', 'Tests', f'{c} files. {desc}', 'test')
add('test:all', 'run_all.py', 'Quality', 'Tests', 'Runs everything with one command: python tests/run_all.py (about 2 minutes). Filter it with a part of a name.', 'test')
for n in nodes:
    n.setdefault('tests', [])

# ---------- calls (function -> function): Python by ast (exact), JS by name inside each top-level function ----------
for n in PY:
    fid = 'py:' + n
    try:
        tree = ast.parse(texts[fid])
    except SyntaxError:
        continue
    own = symbols.get(fid, {})
    names, mods = {}, {}   # a name imported from a module -> (module, name); an imported module's name -> module
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split('.')[-1] in PY:
            for a in node.names:
                names[a.asname or a.name] = (node.module.split('.')[-1], a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split('.')[-1] in PY:
                    mods[a.asname or a.name.split('.')[-1]] = a.name.split('.')[-1]
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        caller = own.get(node.name, fid)   # a private function's calls count for its file
        for c in ast.walk(node):
            if not isinstance(c, ast.Call):
                continue
            f, tgt = c.func, None
            if isinstance(f, ast.Name):
                tgt = own.get(f.id) or (symbols.get('py:' + names[f.id][0], {}).get(names[f.id][1]) if f.id in names else None)
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mods:
                tgt = symbols.get('py:' + mods[f.value.id], {}).get(f.attr)
            if tgt:
                edge(caller, tgt, 'call')
JS_NAMES = re.compile(r"import\s*\{([^}]*)\}\s*from\s*'(\./|\.\./)([\w\-/]+)\.js'")
for n in JS:
    fid, t = 'js:' + n, texts['js:' + n]
    known = dict(symbols.get(fid, {}))
    for m in JS_NAMES.finditer(t):
        key = js_key(n, m)
        for part in m.group(1).split(','):
            bits = part.strip().split(' as ')
            if bits[0].strip() in symbols.get('js:' + key, {}):
                known[bits[-1].strip()] = symbols['js:' + key][bits[0].strip()]
    if not known:
        continue
    starts = sorted((x['line'], x['label']) for x in nodes if x.get('parent') == fid)
    offs = [0]
    for line in t.split('\n'):
        offs.append(offs[-1] + len(line) + 1)
    call_re = re.compile(r'(?<![\w$.])(' + '|'.join(re.escape(k) for k in sorted(known, key=len, reverse=True)) + r')\s*\(')
    spans = [(0, fid)] + [(offs[ln - 1], symbols[fid][name]) for ln, name in starts]
    for i, (start, caller) in enumerate(spans):
        end = spans[i + 1][0] if i + 1 < len(spans) else len(t)
        for c in call_re.finditer(t, start, end):
            if known[c.group(1)] != caller:
                edge(caller, known[c.group(1)], 'call')

# ---------- links only the agent's graph carries: machine messages, data files, environment, page events, docs, test files ----------
DOCS = {   # docs/claude/<file> -> the groups and files it covers (plus every file name it mentions)
    'backend.md': ['Machine link', 'Server', 'AI and outside world'], 'frontend.md': ['Shared shell', 'Shot engines', 'Analysis'],
    'viewer.md': ['Shot Viewer'], 'live-view.md': ['Dashboard and machine', 'Dashboard', 'Coffee and flavour'],
    'insights.md': ['Shots -> Insights', 'Shots -> Usage'], 'milk.md': ['Inventory -> Milk', 'py:milk_store', 'py:milk_logo'],
    'beans.md': ['Inventory -> Beans', 'py:bean_import', 'py:bean_parse', 'py:bean_ai', 'py:coffee_advice'], 'backup.md': ['py:backup'],
    'telegram.md': ['Telegram bot'], 'data-dirs.md': ['Data stores', 'Diagnose'], 'pid.md': ['PID'],
    'generator.md': ['Profiles', 'Profiles generator'], 'ui-system.md': ['css:ui', 'css:theme', 'page:ui-specimen', 'js:ui-specimen'],
    'publishable.md': [],
}
xnodes, xedges = [], []
xseen = set()


def xnode(id_, kind, label, file='', desc=''):
    if id_ not in xseen:
        xseen.add(id_); xnodes.append(dict(id=id_, kind=kind, label=label, file=file, line=0, desc=desc))
    return id_


def xedge(a, b, t):
    xedges.append(dict(a=a, b=b, t=t))


WS = re.compile(r"""['"`]((?:req|res|evt):[\w:\-]+)['"`]""")
# a data path is a name joined to a data folder variable (data_dir / 'telegram' / 'state.json', shots_dir / 'index.json') or a
# module's ..._FILE constant; a bare '*.json' string (a docstring's example, a name inside a zip, web/places.json) is not one
DATA_JOIN = re.compile(r"""\b(data_dir|[a-z]+_dir|DATA_DIR)\)?((?:\s*/\s*['"][\w\-.]+['"])+)""")
DATA_CONST = re.compile(r"""^[A-Z_, ]*FILES?\s*=\s*(\(?\s*['"].*)$""", re.M)   # A_FILE = 'x', A_FILE, B_FILE = 'x', 'y', FILES = ('x', …)


def data_paths(t):
    out = set()
    for var, chain in DATA_JOIN.findall(t):
        parts = re.findall(r"""['"]([\w\-.]+)['"]""", chain)
        prefix = '' if var in ('data_dir', 'DATA_DIR') else var[:-4] + '/'   # shots_dir -> shots/ (its folder under data/)
        out.add(prefix + '/'.join(parts))
    for rhs in DATA_CONST.findall(t):
        out |= set(re.findall(r"""['"]([\w\-.]+\.\w+)['"]""", rhs))
    return {p for p in out if not p.endswith(('.part', '.tmp', '.bad'))}
ENV = re.compile(r"""(?:os\.environ(?:\.get)?\(|os\.environ\[|os\.getenv\()\s*['"]([A-Z][A-Z0-9_]{2,})['"]""")
ENV_LIT = re.compile(r"""['"]((?:BENCHMATE_[A-Z0-9_]+)|[A-Z][A-Z0-9]*_(?:API_KEY|BOT_TOKEN|CHAT_ID))['"]""")
EVENT = re.compile(r"""(?:CustomEvent|addEventListener|removeEventListener)\(\s*['"](gm-[\w\-]+)['"]""")
for fid, t in texts.items():
    for msg in set(WS.findall(t)):
        xedge(fid, xnode('ws:' + msg, 'ws', msg, desc='GaggiMate websocket message'), 'ws')
    if fid.startswith('py:'):
        for name in data_paths(t):
            xedge(fid, xnode('data:' + name, 'data', name, desc='under data/'), 'data')
        for name in set(ENV.findall(t)) | set(ENV_LIT.findall(t)):   # also names read through a helper or kept in a constant
            xedge(fid, xnode('env:' + name, 'env', name), 'env')
    for name in set(EVENT.findall(t)):
        xedge(fid, xnode('event:' + name, 'event', name, desc='page event'), 'event')
docs_dir = root.parent / 'docs' / 'claude'
file_nodes = [x for x in nodes if x['kind'] in ('py', 'js', 'page', 'css')]
for p in sorted(docs_dir.glob('*.md')) if docs_dir.is_dir() else []:
    did = xnode('doc:' + p.name, 'doc', p.name, '../docs/claude/' + p.name, 'Claude detail doc: ' + p.stem)
    covers = DOCS.get(p.name, [])
    dt = read(p)
    for x in file_nodes:
        if x['group'] in covers or x['id'] in covers or x['label'] in dt:
            xedge(did, x['id'], 'doc')
for p in sorted(tfiles):
    xnode('test:' + p.name, 'test', p.name, 'tests/' + p.name, head_of(p, 'py' if p.suffix == '.py' else 'js', ttexts[p.name])[:200])
for x in nodes:
    for name in x.get('tests', []):
        if x['kind'] in ('py', 'js', 'page', 'css', 'api'):
            xedge('test:' + name, x['id'], 'tests')

# ---------- the agent's graph: .code-graph/graph.json in the format of the code-graph skill (~/.claude/skills/code-graph) ----------
KIND = {'py': 'file', 'js': 'file', 'page': 'file', 'css': 'file', 'api': 'route'}
gnodes = [dict(id=x['id'], kind=KIND.get(x['kind'], x['kind']), label=x['label'], file=x['file'] if x['kind'] != 'api' else '',
               line=x['line'], desc=x['desc'] if x['kind'] != 'sym' else (x['doc'] or x['sig'])) for x in nodes if x['id'] not in xseen]
graph = dict(version=1, built=__import__('datetime').datetime.now().isoformat(timespec='seconds'), root=str(root), builder='build_map.py',
             nodes=gnodes + xnodes, edges=edges + xedges)
data = dict(nodes=nodes, edges=edges, built=dict(files=sum(1 for n in nodes if n['kind'] in ('py', 'js', 'page', 'css')), symbols=sum(1 for n in nodes if n['kind'] == 'sym'),
                                                 routes=len(routes), tests=len(tfiles)))
tpl = (here / 'map_template.html').read_text(encoding='utf-8')
blob = json.dumps(data, ensure_ascii=False).replace('</', '<\\/').replace(chr(0x2028), '\\u2028').replace(chr(0x2029), '\\u2029')   # a head that quotes </script> must not end the script
page_dir, graph_dir = (OUT, OUT) if OUT else (here, root / '.code-graph')
page_dir.mkdir(parents=True, exist_ok=True); graph_dir.mkdir(exist_ok=True)
if '--graph-only' not in sys.argv:   # the code-graph skill's rebuilds: only the graph, so a question never dirties the committed page
    (page_dir / 'project-map.html').write_text(tpl.replace('/*DATA*/null', blob), encoding='utf-8')
tmp = graph_dir / f'graph.json.{os.getpid()}.tmp'   # last and in one step: ask.py rebuilds when a source (the page too) is newer
tmp.write_text(json.dumps(graph, ensure_ascii=False), encoding='utf-8')
os.replace(tmp, graph_dir / 'graph.json')
print(len(nodes), 'nodes', len(edges), 'edges', {t: sum(1 for e in edges if e['t'] == t) for t in ('imp', 'api', 'serve', 'sym', 'pair', 'rule')},
      '|', data['built'])
