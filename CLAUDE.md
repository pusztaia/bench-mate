# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

- `benchmate/` is the app and the only version in the tree (**BenchMate**; `APP_VERSION` in `backend/common.py`): `backend/` (the Python modules and `node/engines.mjs`), `web/` (all the browser loads; only this folder is served), `data/` (git-ignored), `tests/`, `profile-gen/`, `project-map/`. No build step, no `node_modules` in the app, no `pip install`: plain ES modules served by a standard-library HTTP server.
- **Branches and releases:** work on `main`. A release is one commit that raises `APP_VERSION` and the README's "Version" line and adds a "Since X.Y.Z" paragraph on top of `benchmate/CHANGELOG.md`, tagged `vX.Y.Z`, with a GitHub release. The private 1.5.x line is the developer's archive; this repository starts at 1.6.0.
- **Deployment:** the `Dockerfile` in `benchmate/` builds the image (see the README). Pushing a release tag `vX.Y.Z` runs `.github/workflows/image.yml`, which (also every Monday, for the newest tag, so the base image gets Debian's fixes; `.github/dependabot.yml` proposes base-image and action updates) builds it for arm64 and amd64 and publishes `ghcr.io/pusztaia/bench-mate:<X.Y.Z>` and `:latest` (the tag must equal `APP_VERSION`; the package has to be made public once on GitHub). Never run a second copy of the app beside the running one: it would open a second websocket to the machine.
- `gaggimate-nightly/`: the firmware source (its own clone, git-ignored), a **read-only reference**: read it to check formats and behaviour, never edit or build it; `python benchmate/devtools/update_nightly.py` brings it to the newest nightly.
- More (history, renames, page order, what 1.10.0 changed): `docs/claude/layout.md`.

## Commands

Run from `benchmate/`:

```bash
# start the local server (serves the dashboard + JSON API, bridges to the real GaggiMate)
python3 backend/server.py
python3 backend/server.py --gaggimate 192.168.1.50        # override machine address (default shown)
python3 backend/server.py --bind 0.0.0.0 --port 8765        # expose on LAN

# open the dashboard
# http://127.0.0.1:8765

# run all tests: every tests/test_*.py in its own process (test mode) + run-tests.mjs; exit 0 only when all pass
python3 tests/run_all.py
python3 tests/run_all.py notes link    # only the files whose name contains a word; --no-node skips run-tests.mjs
python tests/changed.py                    # the cheap check after a change: only the tests, browser checks and page sizes that belong to the changed files (git status), four lines out; --list says what would run; the full run_all.py only before a release
python tests/run_browser.py                # the browser checks (tests/check_*.py, Playwright, ~10 s each, temporary copy + mock machine); not in run_all; CI runs them all in its own job only on a pull request, on Sundays, by hand or when a pushed commit message has [browser] (the free plan has 2000 Actions minutes a month; the job takes about 16): before a release run the changed pages' checks locally, `python tests/changed.py`: run those of a page you changed (a word selects: run_browser.py diagnose)
python tests/test_web_syntax.py           # every web/**/*.js parses (also in run_all): a syntax error silently kills a page's buttons
python scripts/test_build_benchmate.py   # the image build script (scripts/: local only, gitignored), offline; absent on GitHub
# or one by one:
node tests/run-tests.mjs              # front-end engines: diagnosis on the real fixture shot and odd input, stock, readouts, live view
node tests/run-profile-engine.mjs     # profile-gen/tests/profile-engine.test.js (Vitest-style) with Node alone: 'vitest' -> tests/vitest-shim.mjs
python3 tests/test_net_guard.py       # test mode: no connection off this computer (net_guard.py), a local mock still answers
python3 tests/test_pid_log.py         # PID tuning data: PID history, kept heat-ups, the PID of a shot, the settings watcher
python3 tests/test_pid_api.py         # /api/pid, /api/pid/shots, /api/pid/settings and the `pid` field of a shot
python3 tests/test_heatup.py          # HeatupWatch (overshoot, heater power, the 60 s rest window, curves) and ShotHeaterWatch
python3 tests/test_pid_curves.py      # the raw heater/temperature/flow curves (data/pid-curves/) and /api/pid/curves
python3 tests/test_pid_advice_api.py  # the PID AI opinion against a local Gemini mock
python3 tests/test_flush_watch.py     # FlushWatch: the recovery after a flush or backflush (dip, time back, overshoot, heater) from simulated status streams, and data/flushes.json
node tests/run-pid-flushes.mjs        # the Last 20 flushes card, the flush rules of the PID advice and the flushes in the AI summary; run-pid-heatups-card.mjs also covers comparing heat-ups
python3 tests/test_pid_page.py        # the Diagnose PID section's static contract
python3 tests/test_firmware_log.py  # which firmware each shot was pulled with (firmware_log.py: seen right after it, the same before and after, or not known) and its two routes
python3 tests/test_uptime_log.py    # the display uptime record (uptime_log.py: awake / standby / not known, short silences, the uptime counter); run-uptime.mjs is its card
node tests/run-pid-sim.mjs            # the PID simulator's engine (boiler model, controller, scenarios, the recorded shot, the optimizer); test_pid_sim_page.py is its page contract
node tests/run-pump-model.mjs         # the pump flow model's maths, the scale comparison, the history periods and the cards; test_pump_model.py is its route, history and watcher
python3 tests/test_origin_guard.py    # cross-site requests (origin_guard.py): POST / DELETE of the app and the proxy's websocket and writes must be same-origin, bodies JSON
python3 tests/test_gm_proxy.py        # the machine's own interface through BenchMate (backend/gm_proxy.py): HTTP pass-through and ONE upstream websocket for several browsers, against tests/mock_gaggimate_web.py
python project-map/build_map.py       # rebuilds project-map/project-map.html and .code-graph/graph.json (developer tools); --graph-only: the graph alone
python tests/test_project_map.py     # the graph: build, the links (calls, ws, data, docs), and the code-graph skill's answers
python ~/.claude/skills/code-graph/ask.py "milk logo"   # which files a change touches (--depth 2, --all)
node tests/run-coffee-picker.mjs        # the choice sheet (web/viewer/coffee-picker.js): order, rows, facts; the sheets themselves are in check_viewer_card / check_beans_* / check_bag_table
node tests/run-pid-figures.mjs        # per-shot holding figures; also run-pid-advice.mjs (the rules, Kff), run-pid-context.mjs (what the AI gets)
python3 tests/test_live_stream.py     # GET /api/live/stream: one event per new evt:status, a failure sent as {error} and the stream ended (mock /ws)
python3 tests/test_live_history.py    # LiveHistory: the Dashboard chart's 5 minutes kept on the server (/api/live/history)
python3 tests/test_insights.py        # Shots -> Insights: rows (note overlay, no backflush/deleted), execution score cache and its key
python3 tests/test_milk_logo.py      # Milk logos: stored by milk name (checked by the picture's first bytes, size, count), the AI finder against a mock Gemini and a mock shop, nothing leaves the computer
python3 tests/test_milk_store.py     # Milk inventory rules: carton choice, spill-over, manual empty, undo, presets, sums and cost (with/without price, two currencies), concurrent taps
python3 tests/test_milk.py           # the /api/milk routes against a temporary data folder (400 on bad input, 404 on an unknown id)
python3 tests/test_inventory_nav.py  # the Inventory tab on every page, the Beans · Milk sub-navigation
python3 tests/test_inventory_cases.py # a rated shot's dose (shot_notes.record_usage) by the same cases as the Beans page's takeDose (tests/fixtures/inventory-cases.json)
python3 tests/test_analysis_page.py      # Shots → Analysis page contract
node tests/run-analysis-engine.mjs      # Analysis: figures, what differed, drawings (also run by run_all.py)
python3 tests/test_shot_pins.py         # pinned shots
python3 tests/test_slog_golden.py       # the .slog parser against a golden record
python3 tests/test_server_parser.py
python3 tests/test_machine_profiles.py
python3 tests/test_machine_health.py
python3 tests/test_shot_archive.py
python3 tests/test_generated_profiles.py
python3 tests/test_send_profile.py
python3 tests/test_live_status.py
python3 tests/test_bean_import.py   # coffee library: page reader, fetch guard, store (offline)
python3 tests/test_machine_notes.py   # GET /api/machine/notes/<id> (HTTP first, websocket fallback)
python3 tests/test_machine_link.py    # one shared websocket: live, health, requests; address change; idle close; a silent socket reconnected after STALE_S
python3 tests/test_select_profile.py  # Select on GaggiMate: only ids from the machine's list (mock /ws)
python3 tests/test_machine_mode.py    # mode buttons, Start shot / Stop, Run backflush over the link; refused during a shot / not ready (mock /ws)
python3 tests/test_firmware_update.py # Diagnose -> Update and backup: status, channel and update (confirm, backup first, refused during a shot / a running update) against the mock machine
python3 tests/test_atomic_writes.py  # every data/ JSON write goes through common.write_json / _atomic_write (no shared temp file), two writers of one shot file
python3 tests/test_generator_prompt.py # the generator's Show the prompt button: the dialog, the one summary builder, nothing sent to an AI
python3 tests/test_firmware_page.py  # the Update and backup view's page contract (two questions before the update, one before the channel)
python3 tests/test_cleaning.py      # Diagnose -> Cleaning: machine schedule (1.9.0) or synced backflush shots; no other setting leaks
python3 tests/test_backflush_profile.py  # Diagnose -> Cleaning: the four values (limits, saved, reset), the profile they make, written over 'flush' (fake link)
python3 tests/test_settings.py      # Settings: machine address + your location (country + city from places.json)
python3 tests/test_routes.py        # route tables: lookup order, 400/404/413 error mapping (offline)
python3 tests/test_history_sync.py  # one incremental sync (index.bin diff), deleted marks, brew-end sync, batch rating
python3 tests/test_shot_notes.py    # shot rating: notes store/overlay, library usage once per shot, notes write (mock /ws)
python3 tests/test_shot_explain.py  # Explain this shot: the summary to a mock Gemini (generateContent), the key from file/env, the answer checked and kept, errors; follow-up questions (checks, 8 at most, kept, both of two at once, Ask again clears)
python3 tests/test_gemini_client.py # the one AI call (gemini_client.py): no key nothing sent, the response schema passed on, busy -> fallback model, thought parts left out; Groq when Gemini fails
python3 tests/test_ai_client_extras.py # gemini_client's extras (against an OmniRoute mock): the first JSON object out of a text, a timeout per service (OmniRoute 300 s), a low temperature, one repeat with the reason when an answer fails the check, two busy repeats, 413 with its status, the log line per call, the shots-per-suggestion setting
python3 tests/test_ai_settings.py   # Settings -> AI: order, on/off, models, OmniRoute (mock), Test, never a key
python3 tests/test_shot_coach.py    # AI coach: a coffee's summary to a mock Gemini, the answer checked (recipe ranges, only sent shot ids) and kept per coffee and mode, errors
python3 tests/test_backup.py         # Full backup: the ZIP (every file under data/, no *.tmp), its download headers, the temp file removed, the summary
python3 tests/test_gdrive.py         # Google Drive backup against a local mock: device sign-in, upload without the token, newest 10 kept, daily only on a change, failures, routes
python3 tests/test_bean_ai.py        # Re-read with Gemini (Beans): only the visible text (and a saved coffee's details, never notes or stock) sent with the schema, the answer checked (countries, enums, ranges) into a draft marked 'gemini', an unreadable page falls back to translating, no key nothing sent (mock Gemini)
python3 tests/test_profile_suggest.py # profile suggestion: a coffee and the generator's settings to a mock Gemini, the answer checked (archetype, ranges, axes, ±2) and kept per coffee, errors
python3 tests/test_grind_start.py # the AI's grinder setting: a mock Gemini, the answer checked and kept per coffee, profile, grinder, basket and puck screen, no price sent
python3 tests/test_js_engines.py     # Node engines for the server: diagnosis, score, explain summary and health on the fixture shot equal the browser's; Node missing / timeout -> EngineError in words
python3 tests/test_telegram_api.py   # Telegram Bot API client against a local mock: requests, keyboards, 401 / 409 / network errors in words, net_guard in test mode
python3 tests/test_bot_state.py      # the bot's state file (data/telegram/state.json): defaults, atomic save, a restart reads it back, a broken file starts fresh
python3 tests/test_telegram_bot.py   # bot core: only the configured chat, commands and buttons, one-time confirmations (2 min), the outbox (Telegram down, quiet hours), polling with a kept offset
python3 tests/test_bot_questionnaire.py # post-shot questionnaire (fake app + mock Telegram): skipped shots, steps, typed values checked, both saves, stock line, queue, /skip, /fix, /last, expiry, restart, Viewer conflict
python3 tests/test_bot_commands.py   # /status, /doctor, /profile, /profiles, /wake and /sleep only after Yes, refusals in words, the ready watch after Wake
python3 tests/test_bot_menu.py       # /menu (buttons, never Wake or Sleep), /heatup and /pid texts
python3 tests/test_bot_pid_info.py   # BotApp.pid_info from the collected PID data
python3 tests/test_bean_rating.py   # the owner's 1-10 rating and taste marks on a bean (cleaning, round trip, never re-read)
python3 tests/test_coffee_advice.py  # coffee advice: context without prices/bags/usage, answer check, routes, mock Gemini
python3 tests/test_bot_analysis.py   # /explain on request only (kept answer reused, Ask again, not set up), the 7-day digest's figures, /bag
python3 tests/test_bot_notify.py     # notifications: new shots start the questionnaire (never the old ones), ready after Wake, offline / back, backflush due, firmware, weekly digest, each switchable
python3 tests/test_telegram_server.py # the bot inside the server: /api/telegram (never the token or chat id), settings applied, test message, BotApp on the mock machine, the brew-end hook
python3 tests/test_bean_notes_english.py # the Beans editor's Translate to English: only the tasting notes go to the AI (mock), the answer checked; test_beans_translate_notes.py is its button's page contract
python3 tests/test_equipment.py      # Inventory -> Gear: the /api/equipment routes and the store behind them, an unreadable file kept aside
python3 tests/test_profile_library.py  # Profiles: GET /api/profiles/library (machine, saved and gone profiles with their phases, the phase keys)
python3 tests/test_profile_versions.py # the machine's profile versions (record, version_for_shot)
python3 tests/test_shot_remove.py    # Shots -> Viewer's delete: the files of a shot go, the removal list keeps the sync from fetching it again
python3 tests/test_log_failure.py    # common.log_failure: tag, type and place, never an error's text; a repeat prints once
python3 tests/test_bot_final_fixes.py # the Telegram bot's review fixes (a shot synced by anyone reaches the questionnaire, stale shots not offered); test_bot_undelivered.py: a questionnaire that never reached the chat does not block later shots
python3 tests/test_busy_spinner.py   # the waiting picture on a disabled button / a status line ending in an ellipsis (shell.js)
python3 tests/test_dash_lanes_page.py # the Dashboard chart in three lanes; test_dashboard_look.py, test_inventory_pages.py, test_shots_pages.py, test_editor_dialog.py, test_water_pages.py: the pages' look and contracts (tokens, one scroll bar, the water card)
(cd backend && python3 -m py_compile *.py)   # every module compiles (they are in backend/ since 1.3)
ruff check .                          # Python bugs only (ruff.toml: E9, F, B, PLE); CI runs it
npx -y -p typescript@5.9.3 tsc -p jsconfig.json   # every web/**/*.js; CI runs it
```

Static checks (no formatter): `ruff.toml` and `jsconfig.json` (`types/globals.d.ts` declares what the classic scripts put on `window`). Every `web/**/*.js` file is checked (`checkJs`) and starts with `// @ts-check`; where TypeScript infers a wrong type, a `/** @type {any} */` cast or `@param {any}` says so (never `@ts-ignore` inside a template literal). `package.json` only declares `"test": "node tests/run-tests.mjs"`. `tests/run-tests.mjs` is a single flat script using `node:assert/strict` — not a test framework; add new assertions there rather than introducing a runner. Python tests are similarly standalone scripts (no pytest), each run directly with `python3`; `tests/run_all.py` runs them all. **Every test file starts with `import testmode`** (`tests/testmode.py`): it sets `BENCHMATE_TEST_MODE=1`, in which `net_guard.check` (called before every socket the app opens: `http_get`, `_ws_connect`, `machine_reachable`, the bean import's pinned connection) refuses any host but 127.0.0.1 / localhost / ::1 without opening a socket, and an atexit hook fails the process if anything was refused, even when the app swallowed the error. `run_all.py` refuses a test file without that import. A new outbound connection in the app must call `net_guard.check` first.

## Design rules

`web/theme.css` is the only place colours are defined (`--gm-*` tokens, dark **Espresso** and light **Porcelain**, WCAG AA in both: `test_theme_contrast.py`, `test_no_hardcoded_colours.py`); data colours are fixed and `--gm-accent` is never a data series. Fonts are served from `web/fonts/` (no request leaves the home network). Labels are sentence case; every text button is framed; a window closes with the round `.gm-close`; a choice of named things is the choice sheet (`web/viewer/coffee-picker.js`). Icons: every interface icon is a symbol in `web/icons/ui.svg` (24 grid, width 1.8, sizes 16 / 20 / 24 with `.gm-icon`); reuse one before drawing a new one (`test_icons.py`). The whole system and the icons: `docs/claude/ui-system.md`.

## Target devices

The UI is used on an **iPhone 13 mini** (375x812 portrait, 812x375 landscape), an **iPhone 15 Pro** (393x852, 852x393), an **iPhone 16 Pro Max** (440x956, 956x440) and an **iPad 10th generation** (820x1180, 1180x820); the narrowest screen is 375 px (nothing is made for 320 px), and a phone sideways is only 375-440 px high: mind the head, floating buttons, dialogs and pickers (the global `CLAUDE.md`). Every page has `viewport-fit=cover`; on a coarse pointer links, buttons and switches are at least 44 px high (the pages' own small controls are handled in their own `@media (pointer:coarse)` blocks); phones have no tab bar: the pages, Info and Settings are in the menu at the top right (upright and sideways). **After a UI change run `python tests/capture_pages.py --quick`** (about 70 s, one line of output: the eight sizes and the laptop and 4K desktops, the light theme, four pages, no pictures; `--pages a,b` and `--sizes word,word` narrow it, `--shots` writes the pictures; a failing page always leaves its picture). `python tests/capture_pages.py OUT_DIR` is the full run (about 6 minutes: every page, both themes, pictures; overflow, console errors, 44 px targets on the top bar and the Dashboard); `--docs` makes the README pictures (with `python tests/capture_readme.py OUT_DIR` for Beans, Gear, Milk and the world map, and `python tests/capture_howto.py OUT_DIR` for the five pictures of `docs/manual/how-to.md`; copy them to `docs/screenshots/` after a visible change). Look at a picture only for a failing page or a new layout. Real safe-area insets can only be confirmed on a device. A **4K monitor** (the owner's, at 150 % scaling: a 2560x1440 window; 100 % is 3840x2160) gets a wider page: `--gm-max` (the content width, `theme.css`) is 1440 px, 2000 px from a 2000 px window and 2240 px from 2400 px; `tests/check_dashboard.py` checks 2560 and 3840 px.

## Detail files (read on demand, in `docs/claude/`)

**Before a change, ask the code graph:** `python ~/.claude/skills/code-graph/ask.py "<what you change>"` (words, a file, a function, a route, a `req:` message or an env variable; from the repository or the app folder) lists the files the change touches with the reason for each, plus the tests, the `docs/claude/*.md` and the rules; read those, then what you find is needed, instead of searching the tree. It answers from `benchmate/.code-graph/graph.json`, which `project-map/build_map.py` writes (rebuilt by `ask.py` with `--graph-only` when a source file is newer, so a question never rewrites the committed page: refresh `project-map.html` by hand; gitignored; `.code-graph/config.json` points at the builder, and a changed build command must be trusted again with `ask.py --trust`). A new file needs its description in `build_map.py` first.

**Keep them current:** read the detail file of the area before changing it, and with every change (a feature, a fix, a new setting, a removed module) update that file in the same commit, and this file when a rule, a command or an environment variable changes. **At every 10th release** (1.6.20, 1.6.30, …) review all of them, this file, the workspace's `CLAUDE.md` and the project map (`python project-map/build_map.py`) against the releases since the last review, by content, and fix what is wrong or missing (last full review: 1.6.50).

The files grew release by release: the text above a section "1.5 (BenchMate)" is 1.3/1.4, the 1.5 and 1.6 entries follow it, and where two entries disagree the later one holds. `docs/ux-redesign/` in them means `benchmate/docs/ux-redesign/`; most `docs/superpowers/` specs they name are design notes kept on the developer's computer, not in this repository. `ui-system.md` starts at 1.5.

- `docs/claude/layout.md` — repository history, pages, deployment, firmware notes
- `docs/claude/backend.md` — server.py and its modules, JSON API, GaggiMate protocol client, MachineLink, profile & shot matching, machine writes
- `docs/claude/frontend.md` — static ES modules: gauges, live-view, machine.js, analysis, logo, AI buttons/calls, Explain this shot, diagnosis, engines
- `docs/claude/generator.md` — generator.html + profile-engine.js, AI suggestion
- `docs/claude/viewer.md` — Shot Viewer (shot-viewer.html, web/viewer/)
- `docs/claude/live-view.md` — Dashboard / live view, page names, phone view, lanes, flavour wheel, PID model fit, machine warnings
- `docs/claude/insights.md` — Shots -> Insights and Shots -> Usage (coffee spend, milk and cost), AI coach
- `docs/claude/milk.md` — Milk inventory (milk.html, milk_store.py)
- `docs/claude/beans.md` — Coffee library, import, Read with AI, rating and advice
- `docs/claude/backup.md` — Full backup (backup.py)
- `docs/claude/telegram.md` — Telegram bot modules, confirmation rule, configuration, Node engines
- `docs/claude/data-dirs.md` — data/ layout, machine writes list, MachineLink rules, mode buttons, Diagnose, Settings, lamps, notes sync
- `docs/claude/pid.md` — PID tuning data and PID advice (1.4)
- `docs/claude/ui-system.md` — 1.5 design foundations: foundation tokens, warm light palette, `ui.css` components, the specimen page, its tests
- `docs/claude/publishable.md` — Publishable 1.4: licence and clean-room rules
