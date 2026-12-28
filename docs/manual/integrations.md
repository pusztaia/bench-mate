# Integrations: Telegram, AI services and the machine's own interface

Optional parts of BenchMate, each switched on separately. Nothing here is needed to use the app. For where keys live on the server, see section 6 of [install.md](install.md); for every variable and its default, [reference.md](reference.md).

Contents

1. [The Telegram bot](#1-the-telegram-bot)
2. [AI services](#2-ai-services)
3. [The AI features, one by one](#3-the-ai-features-one-by-one)
4. [The machine's own web interface through BenchMate](#4-the-machines-own-web-interface-through-benchmate)
5. [What leaves your network](#5-what-leaves-your-network)

## 1. The Telegram bot

BenchMate has its own bot. After a shot it asks the few things you would forget (rating, taste, coffee, grind, dose, notes) and saves the answers like the Shot Viewer does; from the chat you can also check the machine, wake it, pick a profile, get the explanation of a shot, a weekly digest and your coffee stock. It runs inside the server: it asks Telegram for news (outbound only), so no address and no open port are needed. The text is English.

### 1.1 Set it up

1. **Make a bot.** In Telegram, open a chat with `@BotFather`, send `/newbot` and answer its two questions (a name and a user name ending in `bot`). It gives you a **token**: a long text like `123456:ABC…`. Keep it secret: whoever has it controls the bot.
2. **Find your chat id.** Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser (with your token in place of `<TOKEN>`): the answer contains `"chat":{"id":…}`; that number is your chat id. (Bots such as `@userinfobot` show your id too.) This is general Telegram practice, not something BenchMate does.
3. **Give both to the server** (never type them into the app):
   - environment variables `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or
   - files, by default `/app/secrets/telegram-bot-token` and `/app/secrets/telegram-chat-id` (other paths with `BENCHMATE_TELEGRAM_TOKEN_FILE` and `BENCHMATE_TELEGRAM_CHAT_ID_FILE`).
   Restart the app after adding them.
4. **Switch it on:** Settings → Telegram → *Telegram bot* on (it is off by default).
5. **Test:** press *Send test message*. The message arrives in your chat.
6. **Look at the lamp** in the top bar (it is hidden while the bot is off or has no credentials):
   - **green:** the bot is reading Telegram;
   - **amber:** connecting, or Telegram cannot be reached (the tooltip says which);
   - **red:** Telegram refused the token, or another program is reading the same bot (a bot can be read by only one program at a time; the tooltip carries the reason). Settings → Telegram has a *Reconnect* for it.

`BENCHMATE_TELEGRAM=0` keeps the bot off whatever Settings says.

### 1.2 Who may use it

Only the chat whose id you configured. Commands and button presses from any other chat are dropped without an answer. The token and the chat id are never shown by the app or returned by its API.

### 1.3 The questionnaire after a shot

A shot that ends (new in the synced history, at least 10 seconds long, not a backflush, not yet rated) arrives as a message with a summary and the first question. The steps:

1. **Rating** ★1–5.
2. **Taste:** `balanced`, `sour`, `bitter`, `sweet`, `thin`, `dry`.
3. **Coffee:** the coffees of your library that are in stock (the last one used first), or a name you type.
4. **Grind:** *Same*, −1, +1, or a typed value.
5. **Dose:** *Same* or a typed value. The dose out comes from the machine's weight; it is asked only when the machine had none.
6. **Notes:** free text.
7. A **summary** with **Save & write to GaggiMate** (also writes the note to the machine, merged into the machine's own note), **Save in BenchMate only**, and **♥ Favourite** (marks the shot at once; nothing is written to the machine).

Good to know:

- The message carries the shot's execution score and the one change to try next when Node.js is available (the container has it); without Node those lines say so.
- With *Open in BenchMate*: set `BENCHMATE_PUBLIC_URL` to the address your phone uses (for example `http://192.168.1.30:8765`) and the message gets a link to the shot.
- Typed values are checked like the Viewer's. If you rated the same shot in the Viewer meanwhile, the bot asks *Overwrite* or *Keep BenchMate's* first.
- After a poor shot (★1–2, sour or bitter) the reply adds a next step and an *Explain this shot* button; a coffee under 50 g gets one warning line.
- Shots that end during a questionnaire wait in a queue. A questionnaire with no answer for 6 hours is dropped silently.
- `/skip` drops the current one, `/fix` (or `/fix 258`) asks again about the latest (or that) shot, `/last` shows the latest shot.

### 1.4 Commands

| Command | What it does |
|---|---|
| `/status` | Mode, temperature and its target, the profile, the controller state, whether the machine is reachable. |
| `/doctor` | The health check: one line when all is fine, plus the bot's own state. |
| `/profile` | The selected profile and its phases. |
| `/wake` | Asks *Yes / No*, then puts the machine in Brew mode; the bot tells you when it is ready. |
| `/sleep` | Asks *Yes / No*, then puts the machine in Standby. |
| `/profiles` | Your favourite profiles as buttons (`/profiles all` for every one); a press asks *Yes / No* before it selects the profile on the machine. |
| `/explain [id]` | The AI explanation of the latest (or that) shot. Asked **only on request**; it is the same kept answer the Viewer shows. |
| `/digest` | The last 7 days in figures. No AI. |
| `/bag` | Your coffee stock, with a warning under 50 g. |
| `/menu` | The commands as buttons (never Wake or Sleep). |
| `/heatup` | The last heat-up figures. |
| `/pid` | The PID the machine has, from the collected data. |
| `/skip`, `/fix`, `/last` | See 1.3. |
| `/help` | The list. |

A *Yes* button works once and for 2 minutes. The machine's refusals (not ready, busy) are passed on in words.

### 1.5 Notifications

Each one can be switched on or off in Settings → Telegram:

| Notification | When |
|---|---|
| Questionnaire | After a new shot (see 1.3). |
| Ready | After `/wake`, or when the machine wakes by itself. |
| Offline | The machine has been silent for 1 minute, and again when it is back. |
| Warnings | Water tank low, scale battery low (once while they last). |
| Backflush due | At most once a day, after 08:00. |
| New firmware | Once per version. The update itself is never started from the chat. |
| Weekly digest | **Off by default**; sent on Sunday at 20:00 unless the day and time are changed. |

**Quiet hours** (default 22:00–07:00, set in Settings): only the questionnaire, answers to your own commands and *Ready* after your `/wake` are sent; the others wait. When Telegram cannot be reached, messages are kept for up to an hour.

### 1.6 What the bot writes to the machine

Only after a press in the chat: Wake / Sleep and a profile select after *Yes*, and the shot note after *Save & write to GaggiMate*. **No** Start shot, Stop, backflush, profile send, edit or delete from the chat.

### 1.7 Where it keeps state

`data/telegram/state.json` (the update offset, a questionnaire in progress, pending confirmations, notification marks). It is part of the full backup and never holds the token.

### 1.8 Troubleshooting

| Problem | Likely cause |
|---|---|
| No lamp in the top bar | The bot is off in Settings, there are no credentials, or `BENCHMATE_TELEGRAM=0`. |
| Red lamp | Wrong token, or a second program reads the same bot (a bot can be read by one program only; stop the other one, for example an old copy). |
| Amber lamp | Telegram or the internet is not reachable from the server; messages queue for an hour. |
| Test message does not arrive | The chat id is wrong, or you never wrote to the bot first (a bot cannot start a chat). |
| No questionnaire after a shot | The shot was shorter than 10 s, was a backflush, was already rated, or the *Questionnaire* switch is off. Only shots that are new to BenchMate start one. |
| No score line in messages | Node.js is missing (the image has it; for plain Python install Node or set `BENCHMATE_NODE`). |

## 2. AI services

All AI features are optional, need a service set up on the server, and run only when you press their button. None of them writes to the machine.

### 2.1 The three services

| Service | Where | Special |
|---|---|---|
| **OmniRoute** | A gateway on your own network (OpenAI-compatible, `http://<host>:20128/v1`) | Routes to whatever models you set up there. No default address or model: both must be set, then it is on. Key optional. Waits up to 5 minutes (10–600 s in Settings). |
| **Google Gemini** | Cloud | The only service with **web search**, which the Beans readings use for a coffee's origin details. A busy model is asked again after 2 s and 5 s, then a fallback model once. |
| **Groq** | Cloud (OpenAI-compatible) | Default model `openai/gpt-oss-120b`, which keeps to a strict JSON schema. No web search. |

The order the services are asked in is set in Settings → AI; the built-in order is Gemini, Groq, OmniRoute. The first that answers wins. The next one gets the same request when one is busy, refuses, cannot be reached, gives no answer, or returns text that fails the feature's own check (a profile with figures out of range, a shot id that was not sent). A service that is off in Settings, or has no key, is skipped. The answer names the model that wrote it; one from Groq or OmniRoute ends in *(Groq)* or *(OmniRoute)*.

### 2.2 Get a key and give it to the server

1. **Gemini:** create an API key in Google AI Studio. Put it in `GEMINI_API_KEY`, or in a file at `/app/secrets/gemini-api-key` (or the file named by `BENCHMATE_GEMINI_KEY_FILE`).
2. **Groq:** create a key in the Groq console. `GROQ_API_KEY`, or `/app/secrets/groq-api-key` (`BENCHMATE_GROQ_KEY_FILE`).
3. **OmniRoute:** install and run your gateway; if it wants a key, `OMNIROUTE_API_KEY`, or `/app/secrets/omniroute-api-key` (`BENCHMATE_OMNIROUTE_KEY_FILE`). Its address and model: Settings → AI, or `BENCHMATE_OMNIROUTE_URL` and `BENCHMATE_OMNIROUTE_MODEL`.
4. Restart the app after setting keys.

Keys are only ever read from the environment or from files: never typed into Settings, never stored in `data/`, never returned by an API, never shown.

### 2.3 Settings → AI

The services that are on stand in the order they are asked, each with:

- its **number** and the **arrows** that move it earlier or later;
- its model, and *searches the web* on Gemini; or why it is skipped (*no key on the server*, *it needs an address and a model*);
- **Edit**: the **model** (empty uses the default: Gemini `gemini-3.8-flash`, Groq `openai/gpt-oss-120b`; OmniRoute has no default), and for OmniRoute the **address** and how long to wait for its answer (10–600 seconds, default 300);
- **Test**: sends one small request and tells you whether it worked and which model answered;
- an **on/off switch**. Those that are off stand under *Not asked*.

A last setting is how many shots go with a profile suggestion.

Without any working service the panels say so and nothing is sent.

## 3. The AI features, one by one

Every feature says what it sends before you press it. In summary:

| Feature | Where | What is sent | What comes back, and where it is kept |
|---|---|---|---|
| **Explain this shot** | Shots → Viewer, under a shot | That shot's summary: the diagnosis, each phase's figures, the curve thinned to a point a second, your rating and notes, the coffee, the profile's phases, and the grinder, basket, puck screen and scale in use now. No address, no raw samples. | A headline, what happened, how it links to the taste, up to three things to try, a caveat. Kept in `data/explanations/<id>.json`. *Ask again* asks once more; it says when your notes changed since. |
| **Follow-up questions** | Under the explanation | The same summary, the explanation and the questions and answers so far. Up to 8 questions (*Why?*, *What should I change first?*, *Grind, dose or profile?*, *Explain it simpler*, or your own). | Kept until *Ask again*. When the data supports it, the answer can propose changes to the profile's numbers: *Show the difference* draws the profile against the proposed one, another button opens the proposal as a copy in Profiles, a third updates the profile on the machine **after your confirmation**. |
| **AI coach** | Shots → Insights | *This bag*: the newest 3–6 shots of the bag in use with phase figures and diagnosis. *This coffee*: up to 60 shots' summaries. Fewer than 3 shots sends nothing. | What changed from shot to shot and what it did to the cup, with a recipe for the next shot with one thing changed, or the best recipe so far. Checked (figures in sensible ranges, only shots that were sent). Kept in `data/coaching/`. |
| **Profile suggestion** | Profiles → a library coffee → *Suggest with AI* | The coffee (origin, process, roast, notes, the roaster's recipe), the generator's settings, the gear in use, and with 3+ shots the newest 3–6. | An archetype, ratio, a dose for the coffee and basket in use, the intended cup, corrections of at most ±2 per axis, grind advice. *Apply* loads it into the steps, *Undo* brings yours back. Kept in `data/profile-suggestions/`. Saving and sending stay with *Save* and *Send*. |
| **Follow-up on a suggestion** | Under the suggestion, *Ask* (at most 8 questions) | The same summary, the suggestion, the questions and answers so far and your question. | A short answer and, when you asked for a change, a new suggestion that only *Apply* loads. |
| **Show the prompt** | Generator | Nothing | The exact instruction and coffee summary the suggestion would send, with a *Copy* button, so you can use any chat of your own. |
| **Ask AI for a setting** | Profiles → Your profiles, *Where to set the grinder* | The coffee's facts, the profile, the chosen grinder, basket and puck screen with their notes, the last setting of this coffee with up to five of your other profiles (the profile's phases, how many shots, grind, rpm, dose, ratio, basket, puck screen), and the last setting of each of your other coffees (grind, rpm, dose, ratio, profile, roast); for a grinder that is not in use on Gear, without those settings. Not your shots of this coffee with this very profile, no taste, dates, ratings, prices or address. | A grind setting on your grinder's scale, rpm and dose, with the reason, marked *AI estimate*. Kept in `data/grind-starts.json`; your own last setting stands above it. |
| **Read with AI / Re-read with AI** | Beans → New bean / a coffee's editor | A roaster page's visible text (and, for a re-read, a saved coffee's details; never your notes or stock) | The AI's reading in English, shown beside the app's own field by field; where they differ you pick. Nothing is saved until you press *Save*. Only Gemini searches the web for origin details. |
| **Translate to English** | Beans editor | The tasting notes' text only | The English text, kept only when you press *Save*. |
| **Coffee advice** | Beans, with 3+ rated coffees | The properties of your coffees, your 1–10 ratings and taste marks, the roasters you listed (name and website). Never prices, bags, usage or shots. | What to look for and avoid, a list to search for, and which of the listed roasters' products to check. Kept in `data/coffee-advice/`. |
| **PID Ask AI** | Diagnose → PID | The PID values, heat-ups, rest ripple, flush and backflush recovery and shot heater figures with times as "seconds ago", and your heater's watts. No names, ratings, notes, coffee, milk, dates or addresses. | An opinion; advice only, nothing is written to the machine. |
| **Find a picture** | Milk carton | With a website typed on the carton: nothing to an AI (that public page is read for its picture and logo). Without one: the milk's name to Gemini with Google Search, then the brand's public website is read. | You pick one; the browser shrinks it before saving. |

## 4. The machine's own web interface through BenchMate

The GaggiMate has a web interface of its own. Opened directly, it uses one of the machine's three websocket slots. BenchMate can serve it itself, so that every browser shares the one connection BenchMate already holds.

1. Publish port **8764** (container: `-p 8764:8764`; plain Python: it listens on it by itself, `--proxy-port` changes it).
2. **Settings → GaggiMate → *Open it through BenchMate***: switch it on. It is off until you do.
3. Open `http://<computer>:8764`. The GaggiMate logo in Diagnose → Update and backup and in Settings links to it.

What to know:

- It passes the original interface's own actions through unchanged: whatever you click there is your own action on the machine, with no extra confirmation from BenchMate.
- There is **no login** on that port. The same network rule as the app applies (`BENCHMATE_ALLOWED_NETS`); keep it off the internet.
- A page from another site cannot use it or BenchMate's buttons: a write or a websocket must come from the page's own address. Behind a reverse proxy keep the `Host` header, or list the names in `BENCHMATE_ALLOWED_ORIGINS`.
- It reaches only machine addresses in `192.168.0.0/16` (`BENCHMATE_PROXY_ALLOWED_NETS` for another range).
- If you change the port variable after the container exists, recreate the container.

## 5. What leaves your network

Only on your action:

- A roaster's page you ask BenchMate to read, and for *Read with AI* that page's text or a coffee's details to an AI service.
- What you send with an AI button (section 3), and only to a service you set up.
- The milk picture search.
- With the Telegram bot on: its messages to `api.telegram.org` (an outbound connection; nothing connects in).

Everything else (fonts, map data, the app itself) is served by BenchMate. No page makes a request to a CDN. The test suite refuses any connection that leaves the computer.
