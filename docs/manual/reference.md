# Reference

Lists, not explanations. The explanations are in [README.md](README.md) and [how-to.md](how-to.md). Checked against the code at 1.6.30.

Contents

- [Command line](#command-line)
- [Ports](#ports)
- [Environment variables](#environment-variables)
- [Settings, part by part](#settings-part-by-part)
- [The data folder](#the-data-folder)
- [Which requests are refused](#which-requests-are-refused)
- [JSON API](#json-api)
- [Tests](#tests)

## Command line

`python3 backend/server.py [options]`, from the `benchmate/` folder.

| Option | Default | Meaning |
|---|---|---|
| `--bind` | `127.0.0.1` | Address to listen on. `0.0.0.0` = every interface (the container uses it). |
| `--port` | `8765` | The app's port. |
| `--gaggimate` | `gaggimate.local` | The machine's address, only until one is saved in Settings. |
| `--proxy-port` | `8764` (or `BENCHMATE_PROXY_PORT`) | Port of the machine's own interface through BenchMate; it answers only after Settings switches it on. |
| `--shots` | `data/shots` | Folder of the parsed shots. |
| `--archive` | `data/shot-archive` | Folder of the raw archive. |

## Ports

| Port | What | Notes |
|---|---|---|
| 8765 | The app and its JSON API | The container's health check asks `/api/status` here. |
| 8764 | The machine's own web interface through BenchMate | Off until switched on in Settings → GaggiMate; no login; machine addresses limited to `192.168.0.0/16` unless `BENCHMATE_PROXY_ALLOWED_NETS` says otherwise. |

## Environment variables

None is required. Keys are only ever read from the environment or from files; the app never stores, shows or returns one.

**Access and network**

| Variable | Default | Meaning |
|---|---|---|
| `BENCHMATE_ALLOWED_NETS` | every private network (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`, `fe80::/10`) | Comma-separated CIDRs that may reach the app and the proxy port. Empty = default; `any` = no limit. |
| `BENCHMATE_TRUSTED_PROXIES` | none | CIDRs of reverse proxies whose forwarded client address (`X-Real-IP` / `X-Forwarded-For`) counts. |
| `BENCHMATE_ALLOWED_HOSTS` | none | Extra names the `Host` header may carry (see below). |
| `BENCHMATE_ALLOWED_ORIGINS` | none | Extra origins that may write or open a websocket (a page from another name of this server, e.g. behind a reverse proxy). |
| `BENCHMATE_PROXY_PORT` | `8764` | The machine-interface port (same as `--proxy-port`). |
| `BENCHMATE_PROXY_ALLOWED_NETS` | `192.168.0.0/16` | Machine addresses the proxy may reach. |
| `BENCHMATE_PUBLIC_URL` | none | The app's address as your phone sees it; the Telegram questionnaire adds *Open in BenchMate* when set. |

**AI services** (a key is read from the variable, else from the file; a service without a key is skipped)

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` / `BENCHMATE_GEMINI_KEY_FILE` | file `/app/secrets/gemini-api-key` | Google Gemini key. |
| `BENCHMATE_GEMINI_MODEL` | `gemini-3.8-flash` | Used when Settings names no model. |
| `BENCHMATE_GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | Asked once when the main model stays busy; `none` switches it off. |
| `BENCHMATE_GEMINI_URL` | Google's API | For tests (a local mock). |
| `GROQ_API_KEY` / `BENCHMATE_GROQ_KEY_FILE` | file `/app/secrets/groq-api-key` | Groq key. |
| `BENCHMATE_GROQ_MODEL` | `openai/gpt-oss-120b` | Used when Settings names no model. |
| `BENCHMATE_GROQ_URL` | Groq's API | For tests. |
| `OMNIROUTE_API_KEY` / `BENCHMATE_OMNIROUTE_KEY_FILE` | file `/app/secrets/omniroute-api-key` | Optional key of your OmniRoute gateway. |
| `BENCHMATE_OMNIROUTE_URL` | none | Gateway address (`http://<host>:20128/v1`); Settings can set it too. |
| `BENCHMATE_OMNIROUTE_MODEL` | none | Model name; with the address it switches the service on. |
| `BENCHMATE_<SERVICE>_TIMEOUT` | Gemini and Groq 60 s, OmniRoute 300 s | Seconds to wait (10–600); `<SERVICE>` is `GEMINI`, `GROQ` or `OMNIROUTE`. Settings → AI also sets OmniRoute's. |

**Google Drive backup**

| Variable | Default | Meaning |
|---|---|---|
| `GDRIVE_CLIENT_ID` / `BENCHMATE_GDRIVE_CLIENT_ID_FILE` | file `/app/secrets/gdrive-client-id` | The OAuth client's ID. |
| `GDRIVE_CLIENT_SECRET` / `BENCHMATE_GDRIVE_CLIENT_SECRET_FILE` | file `/app/secrets/gdrive-client-secret` | The OAuth client's secret. |
| `BENCHMATE_GDRIVE_URL` | Google's API | For tests. |

**Telegram**

| Variable | Default | Meaning |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` / `BENCHMATE_TELEGRAM_TOKEN_FILE` | file `/app/secrets/telegram-bot-token` | The bot's token. |
| `TELEGRAM_CHAT_ID` / `BENCHMATE_TELEGRAM_CHAT_ID_FILE` | file `/app/secrets/telegram-chat-id` | The one chat that may use it. |
| `BENCHMATE_TELEGRAM` | `1` | `0` keeps the bot off whatever Settings says. |
| `BENCHMATE_TELEGRAM_URL` | Telegram's API | For tests. |

**Other**

| Variable | Default | Meaning |
|---|---|---|
| `BENCHMATE_VERSION` | the app's own version | The image tag; shown as the version and marks the app as running as an image. `latest` shows the app's own version instead. |
| `BENCHMATE_NODE` | `node` on the path | Node.js used for the bot's score lines. Without it those lines say so. |
| `BENCHMATE_TEST_MODE` | unset | `1` makes the app refuse every connection except to this computer (used by the tests; never set it in use). |

## Settings, part by part

The gear in the top bar (a menu entry on a phone). Five parts; saved as you change them.

| Part | What it holds |
|---|---|
| **GaggiMate** | The machine's address; *Open it through BenchMate* (switches on the proxy port). |
| **AI** | The order of asking (Gemini, Groq, OmniRoute by default), each service on or off, the models, OmniRoute's address, model and wait (10–600 s), *Test* per service, how many shots go with a profile suggestion. Shows whether a key file was found; never a key. |
| **Telegram** | Bot on or off (off by default), each notification on or off (questionnaire, ready, offline, warnings such as low water or scale battery, backflush due, new firmware; the weekly digest, which is off by default and goes out on Sunday at 20:00 unless changed), quiet hours (default 22:00–07:00), *Send test message*. |
| **BenchMate** | The look: light, dark or like your device, kept in this browser. The default currency of coffee prices. A country and a city, marked on the world map. The full backup (a ZIP of everything under `data/`, never a key). |
| **Google Drive** | *Connect*, *Back up now*, *Disconnect*; the daily upload of the full backup (the newest 10 are kept, not encrypted). |

## The data folder

`data/` is next to `backend/` (`/app/data` in the image) and holds everything the app keeps. It is part of the full backup, except where noted. Nothing in it is ever sent anywhere by itself.

| Path | Holds |
|---|---|
| `settings.json` | Machine address, home location, currency, the AI order, models and OmniRoute address (`ai`), the proxy switch (`gaggimate_proxy`). The Telegram choices (`telegram`: on, which notifications, quiet hours, the digest's day). |
| `shot-archive/` | The raw `.slog` files exactly as the machine made them, `index.bin`, `manifest.json` (SHA-256 and size of each), the original notes. `removed.json` lists shots that must not be fetched again. |
| `shots/` | The parsed shots made from the archive; a rebuildable cache. |
| `notes/<id>.json` | Your rating and notes per shot. |
| `shot-favorites.json`, `shot-pins.json`, `shot-tests.json` | Favourites, pinned shots, test marks. |
| `explanations/`, `coaching/`, `profile-suggestions/`, `grind-starts.json`, `coffee-advice/` | Kept AI answers, until asked again. |
| `profiles/` | Cache of the machine's profiles (with `machine-profiles.json`, its list); `profiles/versions/<slug>/` every version a machine profile has had; `profiles/generated/` your saved and uploaded profiles. |
| `beans/<id>.json` | The coffee library, one file per coffee. |
| `milk/<id>.json`, `milk-log.json`, `milk-settings.json`, `milk-logos.json` | Milk cartons, drinks, drink presets, logos. |
| `equipment.json` | Grinders, baskets, puck screens, scales and which is in use. |
| `cleaning.json`, `backflush-profile.json` | Backflush records and the cycle's four values. |
| `pid-history.json`, `pid-settings.json`, `heatups.json`, `flushes.json`, `shot-heater.json`, `pump-history.json`, `pid-curves/` | PID and pump data collected while the server runs. |
| `gdrive.json` | The Google sign-in and the last upload's state. **Not** in the full backup. |
| `link-events.json` | The connection log. |
| `firmware.json` | Which firmware the machine had and when: the firmware of each shot (Viewer, Analysis). |
| `uptime.json` | When the machine was powered on, awake or in standby (Diagnose → Health → Display uptime). |
| `machine-backups/` | The ZIPs of Diagnose → Update and backup (`machine-backup-*.zip`). |
| `shot-numbering.json` | Shot numbering state. |
| `telegram/state.json` | The bot's update offset, a questionnaire in progress, pending confirmations (never the token). |
| `varieties*.json` | Unused leftovers of an old version; safe to delete. |

## Which requests are refused

- **Network:** a client outside `BENCHMATE_ALLOWED_NETS` gets a refusal.
- **Host name:** the `Host` header must be an IP address or a home-network name (`.local`, `.lan`, `.home.arpa`, `.internal`, `.localdomain`), or a name listed in `BENCHMATE_ALLOWED_HOSTS`. A custom domain in front of a reverse proxy needs to be listed there.
- **Cross-site writes:** a POST or DELETE (and the proxy's websocket) must come from the page's own address, with JSON bodies. A page from another site gets 403. Other names of this server go in `BENCHMATE_ALLOWED_ORIGINS`.
- **Machine writes** need a confirmed action in the page; restore additionally needs `confirm: true` in the request.
- **Fetching web pages** (the bean import): only public addresses; local and private addresses are refused.

## JSON API

The app's pages use it; it is not a public, stable interface, and it has no login (it is reachable only from the allowed networks). Routes match by prefix, longest listed first. A failure returns JSON `{"error": …}`; an unreachable machine returns 502 with `error_kind: "unreachable"`. The tables in `backend/server.py` (`_GET`, `_POST`, `_DELETE`) are the source of truth; this is their grouping.

**Status, settings, live**

- `GET /api/status`, `/api/settings`, `/api/ai`, `/api/telegram`, `/api/proxy`
- `POST /api/settings`, `/api/proxy`, `/api/ai/test`, `/api/telegram`, `/api/telegram/test`, `/api/telegram/reconnect`
- `GET /api/live/history`, `/api/live/stream` (server-sent events), `/api/link/events`; `POST /api/live/status`, `/api/health/live`

**Shots and sync**

- `GET /api/shots`, `/api/shots/<file>`, `/api/archive`, `/api/archive/<id>`, `/api/archive/progress`, `/api/notes/<id>`, `/api/insights`, `/api/shot-numbering`, `/api/shots/pins`, `/api/shots/favorites`, `/api/shots/tests`
- `POST /api/sync`, `/api/sync/profiles`, `/api/archive/sync`, `/api/archive/sync/start`, `/api/shots/notes`, `/api/shots/notes/batch`, `/api/shots/delete`, `/api/shots/pins`, `/api/shots/favorites`, `/api/shots/tests`, `/api/insights/scores`, `/api/shot-numbering/start`

**Machine control (each a confirmed action in the UI)**

- `POST /api/machine/mode`, `/api/machine/shot`, `/api/machine/backflush`, `/api/machine/backflush/done`, `/api/machine/backflush/profile`, `/api/backflush/guide`, `/api/machine/firmware/channel`, `/api/machine/firmware/update`, `/api/machine/core-dump`
- `GET /api/machine/state`, `/api/machine/cleaning`, `/api/machine/pump-model`, `/api/machine/firmware`, `/api/machine/core-dumps`, `/api/machine/backflush/profiles`, `/api/machine/notes/<id>`, `/api/backflush/guide`, `/api/pump/history`

**Profiles**

- `GET /api/profiles`, `/api/profiles/library`, `/api/profiles/<id>`, `/api/profiles/generated`, `/api/profiles/generated/<name>`
- `POST /api/profiles/generated`, `/api/profiles/generated/rename`, `/api/profiles/send`, `/api/profiles/select`, `/api/profiles/machine/delete`; `DELETE /api/profiles/generated/<name>`

**Beans, milk, gear**

- `GET /api/beans`, `/api/beans/<id>`, `/api/beans/meta`, `/api/coffee-advice`, `/api/milk`, `/api/milk/shots`, `/api/equipment`
- `POST /api/beans`, `/api/beans/import`, `/api/beans/import-json`, `/api/beans/reread`, `/api/beans/notes-english`, `/api/coffee-advice`, `/api/coffee-advice/roasters`
- `POST /api/milk/cartons` (+ `/open`, `/seal`, `/empty`, `/left`), `/api/milk/consume`, `/api/milk/presets`, `/api/milk/shot`, `/api/milk/logo`, `/api/milk/logo/find`
- `POST /api/equipment/items`, `/api/equipment/active`, `/api/equipment/import`
- `DELETE /api/beans/<id>`, `/api/milk/cartons/<id>`, `/api/milk/log/<id>`, `/api/milk/logo/<name>`, `/api/equipment/items/<id>`

**AI**

- `GET /api/explain/status`, `/api/shots/explain/<id>`, `/api/coach` (the kept answers, one line each), `/api/coach/<bean>`, `/api/profile-suggest/<bean>`, `/api/profile-suggest/prompt`, `/api/grind-start`, `/api/pid/advice`
- `POST /api/shots/explain`, `/api/shots/explain/followup`, `/api/coach`, `/api/profile-suggest`, `/api/profile-suggest/followup`, `/api/grind-start`, `/api/pid/advice`

**PID**

- `GET /api/pid`, `/api/pid/shots`, `/api/pid/advice`, `/api/pid/curves`, `/api/pid/curves/<id>`, `/api/pid/settings`; `POST /api/pid/settings`

**Backup**

- `GET /api/backup/status`, `/api/backup/download` (the ZIP), `/api/machine-backup`, `/api/gdrive`
- `POST /api/gdrive/connect`, `/api/gdrive/backup`, `/api/gdrive/disconnect`
- `POST /api/machine-backup` (make), `/api/machine-backup/plan`, `/api/machine-backup/restore` (needs `confirm: true`); `DELETE /api/machine-backup/<name>`, `/api/machine/core-dumps/<name>`

## Tests

From `benchmate/`:

```bash
python3 tests/run_all.py          # every server test (test mode, local mocks only) and the front-end engines
python tests/changed.py           # only the tests that belong to files you changed
python tests/run_browser.py word  # the browser checks of a page (Playwright; not part of run_all)
python tests/capture_pages.py --quick   # layout on the 8 target phone and iPad sizes (+ laptop and 4K), light theme
```

A test never reaches a real machine, AI service or Telegram: every address points at a local mock, and the test mode refuses any other connection.
