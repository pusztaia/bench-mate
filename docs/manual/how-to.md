# How to

Step-by-step jobs. The first start is in [README.md](README.md), the installation in [install.md](install.md), every screen in [pages.md](pages.md), the optional services in [integrations.md](integrations.md); names of settings, variables and files are in [reference.md](reference.md).

Contents

- [Rate a shot](#rate-a-shot)
- [Rate many shots at once](#rate-many-shots-at-once)
- [Compare shots](#compare-shots)
- [Add a coffee and track its stock](#add-a-coffee-and-track-its-stock)
- [Make a profile for a coffee](#make-a-profile-for-a-coffee)
- [Find the grinder setting for a coffee and a profile](#find-the-grinder-setting-for-a-coffee-and-a-profile)
- [Send, select, edit and delete profiles on the machine](#send-select-edit-and-delete-profiles-on-the-machine)
- [Start and stop a shot from the Dashboard](#start-and-stop-a-shot-from-the-dashboard)
- [Log milk](#log-milk)
- [Keep your gear in the app](#keep-your-gear-in-the-app)
- [Check the machine and clean it](#check-the-machine-and-clean-it)
- [Look at the PID](#look-at-the-pid)
- [Back up and restore](#back-up-and-restore)
- [Update the machine's firmware](#update-the-machines-firmware)
- [Set up the AI services, the Telegram bot and the machine's own interface](#set-up-the-ai-services-the-telegram-bot-and-the-machines-own-interface)
- [Limit who can reach the app, run behind a proxy, update, back up, move](#limit-who-can-reach-the-app-run-behind-a-proxy-update-back-up-move)

## Rate a shot

![The Viewer's rating row under the chart: the star, heart and flask buttons, the drink button and the edit button](../screenshots/howto-rate-shot.png)

1. **Shots → Viewer**, tap the shot (search by profile, coffee or `#id`; *Unrated* filters).
2. Give 1–5 stars, choose the coffee from the library, and fill in what you know: ground coffee (dose), yield, taste balance, grind, tasting notes, the basket and puck screen used, a milk drink. A new shot starts with the coffee you used last.
3. **Save** keeps it in BenchMate (`data/notes/<id>.json`). **Save & write to GaggiMate** asks first and also writes the note to the machine, merged into the machine's note.
4. The dose is taken from the coffee's open bag, once per shot. Saving again with another dose or coffee first gives the earlier amount back.
5. The heart marks a favourite (BenchMate only). *JSON* downloads the shot with its rating.

If the machine's note changed after you saved, the panel offers *Use GaggiMate's* or *Keep mine*.

## Rate many shots at once

Viewer → *Select* → tick up to 50 shots → *Rate selected*. Only the fields you fill in are changed.

## Compare shots

**Shots → Analysis** opens on the newest two shots of the last used profile. Choose a profile or a coffee and tap up to four of its shots; the page says what differed most, draws pressure, pump flow, coffee in the cup and temperature over one time axis with the usual shots behind them, and lists the figures and the phases side by side. With one shot picked you see it against the usual. In *Shots* you can search and sort, and the ☆ at the end of a row pins a shot to the top on every device. The address keeps the view, so a link can be shared or reloaded. Analysis never writes to the machine.

## Add a coffee and track its stock

![The New bean window: the roaster page address, the JSON file and the coffee form](../screenshots/howto-add-coffee.png)

1. **Inventory → Beans → *+ New bean*.**
2. Paste the roaster's product page address and press *Read page* (or paste its text, or load a JSON file). Only empty fields are filled; check the draft. *Read with AI* is optional and needs an AI service.
3. Add **bags**: roast date, weight, batch, opened date, status. The first open bag is in use; a rated shot takes its dose from it and opens the next waiting bag when one runs out.
4. Fill in the **brew recommendation** (dose, ratio or yield, temperature, time), pack size and price for the cost per double shot.
5. Rate the coffee 1–10 and set the taste marks; with three rated coffees *Coffee advice* becomes available.
6. **Save.** A coffee can be hidden instead of deleted.

The coffee shows its freshness on a lane with the peak marked, the grams left and, once you have rated shots, the last six of them and a folded *What works* box built from your own favourites.

## Make a profile for a coffee

1. **Inventory → Beans →** *Create profile* on the coffee (or **Profiles → New profile**, *From your beans*).
2. Check the process, fermentation, roast, age, dose and ratio, choose the shape, and drag the points of the radar to the cup you want.
3. Watch the phases and the pressure/flow curve update.
4. **Save** keeps it in BenchMate (`data/profiles/generated/`), nothing is on the machine yet; **Save and send to GaggiMate** also sends it, after a question.
5. Optional: *Suggest with AI* proposes the settings for the coffee; *Apply* loads them, *Undo* brings yours back. Under the suggestion you can ask about it or ask for a change in your own words; a changed suggestion also loads only on *Apply*.

## Find the grinder setting for a coffee and a profile

1. **Profiles → Your profiles →** tap the profile.
2. Under *Where to set the grinder* choose the coffee, the grinder, the basket and the puck screen.
3. Brewed before: set the grinder to the number shown (your last setting). Not brewed yet, or you want a second opinion: *Ask AI for a setting*. Save the grind with your first shot; from then on your own setting stands on top.

## Send, select, edit and delete profiles on the machine

All on **Profiles → Your profiles**: tap the profile, the buttons are under it. Every write to the machine asks first.

- **Send to GaggiMate** from a saved profile. If a profile of that name is already on the machine it asks a second time before replacing it; a new one is sent without an id so the firmware assigns its own. Sending does not select it; afterwards the page offers to.
- **Edit** a profile on the machine (the list is refreshed first); *Save to GaggiMate* replaces it under its own id; *Save a copy here* keeps a copy in BenchMate, also of a profile the machine no longer has.
- **Select** makes a profile the active one; it never starts a brew. (The Dashboard has the same button.)
- **Delete** removes a machine profile, but never the selected one and never the built-in flush and descale profiles.

## Start and stop a shot from the Dashboard

![The confirmation window before a shot, with the Cancel and Start shot buttons](../screenshots/howto-start-shot.png)

1. The machine must be on, in Brew mode, ready, with the profile you want selected, and no error-level warning (such as low water).
2. Portafilter in, cup and scale in place. Press **Start shot**. The confirmation shows the profile's curve; the button is green while the temperature has been within ±0.5 °C of the target for 30 s.
3. While anything runs the button reads **Stop** (no confirmation, since stopping is the safe direction). The mode buttons are disabled while a shot runs.

Switching Standby / Brew / Steam / Hot water asks every time.

## Log milk

1. **Inventory → Milk → New carton**: name, volume, best-before date, optional price; *How many* adds up to 24 identical cartons.
2. Tap a drink (*Cortado* 50 ml, *Cappuccino* 85 ml by default; change them under *Edit drinks*, up to 8, or type an amount and *Log other*). It takes milk from the open carton, then from a sealed one of the same milk, then from the one that expires first. An expired carton is never opened by itself.
3. *Undo* takes a drink back; *Out of milk* closes a carton by hand.
4. On a shot, the Viewer's *Drink* button opens a list (*No drink*, *Cortado*, *Cappuccino*, …, each with the milk of two drinks) and tags the shot (a shot is a double, so two drinks of milk).

Milk is never written to the machine. A carton can have a logo: *Choose a picture…* or *Find a picture* (with a website typed in the carton it reads that public page; otherwise the milk's name goes to Gemini).

## Keep your gear in the app

**Inventory → Gear**: add grinders, baskets, puck screens and scales with their properties and a note for the AI. One of each kind is *in use*; it goes into the profile suggestion and *Explain this shot*. A Bluetooth scale in use switches the generator's *Stop by a Bluetooth scale* on.

## Check the machine and clean it

On Diagnose → *Health* press *Check machine health* (about 8 s of live samples plus your recent shots). Each result stands at the part it measures, from the pump to the scale; press a part for its details. What cannot be measured is listed under *Not measured* with the reason; it is not a fault. *Worth doing* names a due backflush, a missing backup or a newer firmware. The check never starts the pump, heater or a brew.

- **Cleaning** shows when the machine was last backflushed and descaled and whether it is due. On firmware with a cleaning schedule the machine reports it; otherwise BenchMate uses the last backflush run, a synced backflush shot, or *Mark as done*, and "due" is unknown.
- **Run backflush** (blind basket in; asks first) starts the machine's own program, or the backflush profile you pick. The card shows the phase and seconds, with *Stop*.
- **The cycle** and **Step by step** show how it goes; *Change the cycle* has four values (*Pressure*, *Release*, *Times*, *Temperature*), and *Write to GaggiMate* puts them into the machine's `flush` profile after a confirmation.

## Look at the PID

![Diagnose, PID: the PID values, a heat-up now and under an earlier PID, and the advice](../screenshots/howto-pid.png)

Diagnose → *PID*: the values the machine has, its last heat-up beside one under an earlier PID (press a row of *Every PID so far* to choose it), how heat-ups and shots went under each, a rule-based suggestion, and *Ask AI* on request. Type your heater's watts and the *Kff* advice names the value (Kff = 1000 ÷ watts). The *PID simulator* is a teaching model: move Kp, Ki, Kd and Kff and watch a heat-up, a shot or one of your recorded shots. Nothing is written to the machine.

## Back up and restore

![Diagnose, Update and backup: the Back up now button](../screenshots/howto-backup.png)

- **Full backup of BenchMate:** Settings → *BenchMate*: a ZIP of everything under `data/` (never a key). Keep one before every update.
- **Daily backup to your Google Drive:** Settings → *Google Drive*. The same ZIP goes to the folder *BenchMate backups* in your own Drive once a day when something changed, and on *Back up now*. The newest 10 are kept, older ones go to Drive's trash. The ZIP is **not encrypted**. To restore, download it from Drive and follow [install.md](install.md), section 11.
  1. Once, in the Google Cloud console: make a project, enable the *Google Drive API*, set up the consent screen and **publish it to production** (in testing the sign-in ends after 7 days), then make an OAuth client of the type *TVs and Limited Input devices*.
  2. Give its ID and secret to the server ([install.md](install.md), section 6).
  3. Press *Connect* and type the code shown at google.com/device. *Disconnect* makes BenchMate forget the sign-in; the files in your Drive stay.
- **The machine's own settings:** Diagnose → *Update and backup* saves the machine's profiles, settings and machine profiles. *Restore* lets you tick items one by one, then confirms; the Wi-Fi and the passwords are never saved or restored.

## Update the machine's firmware

Diagnose → *Update and backup*: see the versions and the update channel (latest or nightly; switching is confirmed). *Update* asks two questions, makes a machine backup first, and is refused during a shot. The machine downloads the new version from GitHub itself.

## Set up the AI services, the Telegram bot and the machine's own interface

These have their own guide with every step: [integrations.md](integrations.md) (getting a key, where the server finds it, Settings → AI, what each AI button sends; BotFather, the chat id, every command and notification; the machine's interface on port 8764).

## Limit who can reach the app, run behind a proxy, update, back up, move

See [install.md](install.md): sections 7 (reverse proxy), 8 (who can reach it), 10 (update), 11 (back up and restore), 12 (move to another computer).
