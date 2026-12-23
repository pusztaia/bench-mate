# How to

Step-by-step jobs. The first start and the install are in [README.md](README.md); names of settings, variables and files are in [reference.md](reference.md).

Contents

- [Rate a shot](#rate-a-shot)
- [Rate many shots at once](#rate-many-shots-at-once)
- [Compare shots](#compare-shots)
- [Add a coffee and track its stock](#add-a-coffee-and-track-its-stock)
- [Make a profile for a coffee](#make-a-profile-for-a-coffee)
- [Send, select, edit and delete profiles on the machine](#send-select-edit-and-delete-profiles-on-the-machine)
- [Start and stop a shot from the Dashboard](#start-and-stop-a-shot-from-the-dashboard)
- [Log milk](#log-milk)
- [Keep your gear in the app](#keep-your-gear-in-the-app)
- [Check the machine and clean it](#check-the-machine-and-clean-it)
- [Look at the PID](#look-at-the-pid)
- [Back up and restore](#back-up-and-restore)
- [Update the machine's firmware](#update-the-machines-firmware)
- [Set up the AI services](#set-up-the-ai-services)
- [Set up the Telegram bot](#set-up-the-telegram-bot)
- [Open the machine's own web interface through BenchMate](#open-the-machines-own-web-interface-through-benchmate)
- [Limit who can reach the app](#limit-who-can-reach-the-app)
- [Update BenchMate](#update-benchmate)

## Rate a shot

1. **Shots → Viewer**, tap the shot (search by profile, coffee or `#id`; *Unrated* filters).
2. Give 1–5 stars, choose the coffee from the library, and fill in what you know: ground coffee (dose), yield, taste balance, grind, tasting notes, the basket and puck screen used, a milk drink. A new shot starts with the coffee you used last.
3. **Save** keeps it in BenchMate (`data/notes/<id>.json`). **Save & write to GaggiMate** asks first and also writes the note to the machine, merged into the machine's note.
4. The dose is taken from the coffee's open bag, once per shot. Saving again with another dose or coffee first gives the earlier amount back.
5. The heart marks a favourite (BenchMate only). *JSON* downloads the shot with its rating.

If the machine's note changed after you saved, the panel offers *Use GaggiMate's* or *Keep mine*.

## Rate many shots at once

Viewer → *Select* → tick up to 50 shots → *Rate selected*. Only the fields you fill in are changed.

## Compare shots

**Shots → Analysis**: tick *Compare* on two to four shots (a fifth is refused; once one is ticked, shots of other profiles are dimmed). You get one curve per shot on one time axis (pressure, pump flow, temperature or weight) and a table of whole-shot figures with the difference to the first. The ☆ at the end of a row pins a shot to the top of the list on every device. The address keeps the view, so a link can be shared or reloaded. Analysis never writes to the machine.

## Add a coffee and track its stock

1. **Inventory → Beans → New bean.**
2. Paste the roaster's product page address and press *Read page* (or paste its text, or load a JSON file). Only empty fields are filled; check the draft. *Read with AI* is optional and needs an AI service.
3. Add **bags**: roast date, weight, batch, opened date, status. The first open bag is in use; a rated shot takes its dose from it and opens the next waiting bag when one runs out.
4. Fill in the **brew recommendation** (dose, ratio or yield, temperature, time), pack size and price for the cost per double shot.
5. Rate the coffee 1–10 and set the taste marks; with three rated coffees *Coffee advice* becomes available.
6. **Save.** A bean can be disabled instead of deleted.

The card shows freshness (resting, peak, fading, old), the grams left and, once you have rated shots, a folded *What works* box built from your own favourites.

## Make a profile for a coffee

1. **Inventory → Beans →** *Create profile* on the coffee (or **Profiles** directly).
2. Check the roast, age, process and fermentation, drag the intended cup on the 10-axis radar, pick the ratio and the extraction archetype.
3. Watch the phases and the pressure/flow curve update.
4. **Save** keeps it in BenchMate (`data/profiles/generated/`). Nothing is on the machine yet.
5. Optional: *AI suggestion* proposes the settings for the coffee; *Apply* loads them, *Undo* brings yours back.

## Send, select, edit and delete profiles on the machine

All on **Profiles**, and every one asks first.

- **Send to GaggiMate** from a saved profile. If a profile of that name is already on the machine it asks a second time before replacing it; a new one is sent without an id so the firmware assigns its own. Sending does not select it; afterwards the page offers to.
- **On GaggiMate → Edit** a machine profile (the list is refreshed first); *Save to GaggiMate* replaces it under its own id; *Save a copy here* keeps a copy in BenchMate.
- **Select** makes a profile the active one; it never starts a brew. (The Dashboard has the same button.)
- **Delete** removes a machine profile, but never the selected one and never the built-in flush and descale profiles.

## Start and stop a shot from the Dashboard

1. The machine must be on, in Brew mode, ready, with the profile you want selected, and no error-level warning (such as low water).
2. Portafilter in, cup and scale in place. Press **Start shot**. The confirmation shows the profile's curve; the button is green while the temperature has been within ±0.5 °C of the target for 30 s.
3. While anything runs the button reads **Stop** (no confirmation, since stopping is the safe direction). The mode buttons are disabled while a shot runs.

Switching Standby / Brew / Steam / Hot water asks every time.

## Log milk

1. **Inventory → Milk → New carton**: name, volume, best-before date, optional price; *How many* adds up to 24 identical cartons.
2. Tap a drink (*Cortado* 50 ml, *Cappuccino* 85 ml by default; change them under *Edit drinks*, up to 8, or use *Other*). It takes milk from the open carton, then from the sealed carton that expires first.
3. *Undo* takes a drink back; *Out of milk* closes a carton by hand.
4. On a shot, the Viewer's *Milk drink* row tags it (a shot is a double, so two drinks of milk).

Milk is never written to the machine. A carton can have a logo: *Choose a picture…* or *Find a picture* (with a website typed in the carton it reads that public page; otherwise the milk's name goes to Gemini).

## Keep your gear in the app

**Inventory → Gear**: add grinders, baskets, puck screens and scales with their properties and a note for the AI. One of each kind is *in use*; it goes into the profile suggestion and *Explain this shot*. A Bluetooth scale in use switches the generator's *Bluetooth scale available* on.

## Check the machine and clean it

**Diagnose** runs the health check by itself when the machine answers (about 8 s of live samples plus your recent shots). Tests that cannot be measured say *Not tested*; they are not faults. The check never starts the pump, heater or a brew.

- **Cleaning** shows when the machine was last backflushed and descaled and whether it is due. On firmware with a cleaning schedule the machine reports it; otherwise BenchMate uses the last backflush run, a synced backflush shot, or *Mark as done*, and "due" is unknown.
- **Run backflush** (blind basket in; asks first) starts the machine's own program, or the backflush profile you pick. The card shows the phase and seconds, with *Stop*.
- **Backflush guide** shows the steps and writes four values (pressurize, depressurize, cycles, temperature) into the machine's `flush` profile after a confirmation.

## Look at the PID

Diagnose → *PID*: the values the machine has, how heat-ups and shots went under each, a rule-based suggestion, and *Ask AI* on request. Type your heater's watts and the *Kff* advice names the value (Kff = 1000 ÷ watts). The *PID simulator* is a teaching model: move Kp, Ki, Kd and Kff and watch a heat-up, a shot or one of your recorded shots. Nothing is written to the machine.

## Back up and restore

- **Full backup of BenchMate:** Settings → *Data*: a ZIP of everything under `data/` (never a key). Keep one before every update.
- **The machine's own settings:** Diagnose → *Backup* saves the machine's profiles, settings and machine profiles. *Restore* lets you tick items one by one, then confirms; the Wi-Fi and the passwords are never saved or restored.

## Update the machine's firmware

Diagnose → *Firmware*: see the versions and the update channel (latest or nightly; switching is confirmed). *Update* asks two questions, makes a machine backup first, and is refused during a shot. The machine downloads the new version from GitHub itself.

## Set up the AI services

AI features are optional and run only when you press their button. Give the server a key for at least one service:

| Service | Key as an environment variable | or a file (default path in the image) |
|---|---|---|
| Gemini | `GEMINI_API_KEY` | `/app/secrets/gemini-api-key`, or the path in `BENCHMATE_GEMINI_KEY_FILE` |
| Groq | `GROQ_API_KEY` | `/app/secrets/groq-api-key`, or `BENCHMATE_GROQ_KEY_FILE` |
| OmniRoute | `OMNIROUTE_API_KEY` (optional) | `/app/secrets/omniroute-api-key`, or `BENCHMATE_OMNIROUTE_KEY_FILE` |

With Podman, mount each secret read-only at that path (or anywhere, and point the variable at it).

Then **Settings → AI**: set the order (the first service that answers wins), switch each on or off, choose models, press *Test*. OmniRoute needs an address (`http://<host>:20128/v1`) and a model; it stays off until both are set. The keys themselves are never typed into the app and never shown by it. The exact file paths the image looks at are in [reference.md](reference.md).

## Set up the Telegram bot

1. Make a bot with Telegram's BotFather, note the token, and find your chat id.
2. Give them to the server: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or as files (default `/app/secrets/telegram-bot-token` and `/app/secrets/telegram-chat-id`; `BENCHMATE_TELEGRAM_TOKEN_FILE` and `BENCHMATE_TELEGRAM_CHAT_ID_FILE` name others).
3. **Settings → Telegram:** switch *Telegram bot* on, choose which notifications you want and the quiet hours, press *Send test message*.
4. The lamp in the top bar turns green when the bot is reading Telegram.

Only your chat id can use it. A bot can be read by only one program; a second one turns the lamp red. `BENCHMATE_TELEGRAM=0` keeps the bot off whatever Settings says. The commands and notifications are listed in the app README, *Telegram bot*.

## Open the machine's own web interface through BenchMate

Why: its websocket shares BenchMate's one connection, so BenchMate and the machine's page do not push each other off.

1. Publish port 8764 (container) and switch it on in **Settings → GaggiMate** (*Open it through BenchMate*).
2. Open `http://<computer>:8764`. What you click there is your own action on the machine; there is no login on that port.
3. Another site's page cannot use it. Behind a reverse proxy keep the `Host` header, or list the names in `BENCHMATE_ALLOWED_ORIGINS`.

## Limit who can reach the app

Set `BENCHMATE_ALLOWED_NETS` to a comma-separated list of networks, e.g. `192.168.1.0/24,10.8.0.0/24`. Unset or empty means every private network; `any` lifts the limit (not advised). Behind a reverse proxy, name its network in `BENCHMATE_TRUSTED_PROXIES` so the forwarded client address is the one checked. The proxy port only reaches machine addresses in `192.168.0.0/16` (`BENCHMATE_PROXY_ALLOWED_NETS` for another range).

## Update BenchMate

1. Take a full backup (Settings → *Data*).
2. Container: pull the repository, rebuild the image, start it with the same data mount (the image tag is the version). Plain run: stop the server, pull, start it again.
3. Open the app; the version shows under the logo and in Settings. Rolling back is an older image or checkout with the same `data/`.
