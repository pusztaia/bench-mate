# Every page, every function

A page-by-page guide to what each screen shows and what each control does. The step-by-step jobs are in [how-to.md](how-to.md), the optional services in [integrations.md](integrations.md), the scoring tables and diagrams in [the app README](../../benchmate/README.md). Names in *italics* are the labels you see on screen.

Contents

- [Everywhere: the top bar, lamps and common controls](#everywhere-the-top-bar-lamps-and-common-controls)
- [Dashboard](#dashboard)
- [Shots → Viewer](#shots--viewer)
- [Shots → Analysis](#shots--analysis)
- [Shots → Insights](#shots--insights)
- [Shots → Usage](#shots--usage)
- [Profiles](#profiles)
- [Inventory → Beans](#inventory--beans)
- [Inventory → Milk](#inventory--milk)
- [Inventory → Gear](#inventory--gear)
- [Knowledge](#knowledge)
- [Diagnose](#diagnose)
- [Info](#info)
- [Settings](#settings)
- [What writes to the machine, in one table](#what-writes-to-the-machine-in-one-table)

## Everywhere: the top bar, lamps and common controls

- **Tabs:** Dashboard, Shots, Profiles, Inventory, Knowledge, Diagnose, Info. The tab you are in is marked. On a phone the tabs, *Settings* and the pages' own switches are behind the menu button at the top right (it works upright and sideways; Esc or a tap outside closes it).
- **Sub-switches** next to a page's title: Shots (*Viewer | Analysis | Insights | Usage*), Inventory (*Beans | Milk | Gear*), Knowledge (*Flavour wheel | Coffee water*).
- **GaggiMate lamp:** green with the machine's mode (for example *GaggiMate · Brew*) when it answers, red when it cannot be reached. A tooltip says why (switched off, not on the network). **A click on it opens the machine's own web interface** (BenchMate's proxy port when *Open it through BenchMate* is on, else the machine's own address). The same GaggiMate icon with a lamp dot is the link to the machine on Diagnose (Update and backup) and in Settings, so each of them shows whether the machine can be reached.
- **Telegram lamp:** only while the bot is on; see [integrations.md](integrations.md).
- **Gear icon:** Settings (see below).
- **Confirmations:** every write to the machine and every delete asks first, in a window that names the action. *Esc* or *Cancel* does nothing.
- **Windows** close with the round **✕** at the top; their action buttons are at the right of the foot.
- **Waiting:** a button that waits for the machine or an AI service shows a spinner and is disabled.
- **Theme:** light, dark, or like your device; set in Settings → BenchMate.
- **Unreachable machine:** pages that need it say "The GaggiMate at … cannot be reached. Is it switched on and on the same network?". Cached shots, profiles and everything BenchMate keeps itself stay usable.

## Dashboard

The machine, live. The page is kept up to date by a stream from the server; it works the same on a phone, an iPad and a computer.

**Gauges**

- **Temperature** as a large ring, **Pressure**, **Flow** and **Weight** as smaller ones (on a phone as numbers beside it). The figure is inside the ring and the target is a mark on it. The temperature gauge shows the machine's state in words (*Ready*, *Settling*, *Heating*, *Offline*, *Not ready*, and so on) and goes up to 160 °C in Steam mode. The weight gauge shows the scale's weight, or the machine's estimate without a scale, and the target when the running phase stops on weight.
- Four small bars: **Heater**, **Pump**, **Puck flow**, **Water**. The pump and water bars pulse while water moves, the heater bar above 60 % duty.
- In standby the heater duty reads 0.

**Last shot**

- While no shot runs, *Last shot* on the graphs shows your last shot in their place: its score, time, yield, ratio and grind, its chart, and the change to try next. *Open shot* opens it in the Viewer. *Live graphs* brings the graphs back.
- **Recent shots** under it: the shape of the shots before, with their time and score; a click opens one.

**Graphs** (what the page opens with, and always shown while a shot runs)

- The last five minutes of all four values, with targets dashed and shot phases shaded. The legend turns a line on or off. The server keeps this history, so it is there when you open the page, even if you were on another page.
- While a shot runs the chart shows only that shot, with its phase, the time left and the puck resistance.
- **Zoom (with a mouse):** the wheel over the graphs zooms the time axis; a zoomed chart goes on following the newest reading. A drag moves the zoomed range: dragged back in time it stays there (the wheel then zooms around the pointer), dragged to the end it follows again, a double click shows the whole window again. The range line above the chart then says *zoomed*. A shot starting or ending shows its own window again. A phone or an iPad has no wheel: the chart is not zoomable there.
- On the temperature chart a grey band shows the stable range (±0.5 °C around the target).

**Mode buttons and shot control**

- *Standby*, *Brew*, *Steam*, *Hot water*: each switch asks for confirmation. They are disabled while a shot runs, while the machine is not ready, or without a live connection. Stopping steam, hot water or a flush this way is allowed.
- **Start shot:** works in Brew mode with the profile selected on the machine. Its confirmation shows the profile's name and a small pressure/flow picture, and asks "Portafilter locked in, cup in place?". The button turns **green** while the temperature has been within ±0.5 °C of the target for 30 seconds. It is refused when the machine is not ready, when something already runs, or when the machine reports an error-level warning (low water and the like). With the machine's own *Manual Shot* selected (firmware nightly v1.10.0-53 or newer) it says that such a shot starts only on the machine.
- While anything runs the button reads **Stop** with the time (for example *Stop · 12.3 s*), and a press stops at once, without a question.

**Machine state:** only what matters: the scale (connected or not), brew-by-weight (available or not), the **heat-up** figures (how far the temperature went past the target and how long it took from that peak to be stable within ±0.5 °C for 30 s; *Not measured yet* until one has been watched), and any active warnings or system state. The heat-up is measured while the server watches the machine; a shot, standby or a gap interrupts it; the figures live in memory only.

**Profiles on GaggiMate:** the machine's profiles with the selected one marked. A click shows the pressure/flow curve by phase, the phase table and the profile checker. *Select on GaggiMate* (confirmed) makes it the active profile; it never starts a brew. *Refresh from GaggiMate* re-reads the list.

**On a phone upright:** a compact first screen with the mode buttons and *Start shot* in a dock at the bottom, the gauges, and the graphs under them (*Last shot* swaps them). **Sideways** the numbers stand beside the shot or the graphs, in one screen.

## Shots → Viewer

Every shot, synced from the machine (see *How shots are synced* in the app README).

**The list.** Newest first, under the coffee and profile they share: each shot with its small curve (yield filled, pressure as a line), time, yield, date, grind, ratio, the execution score and your stars. The menu beside the search sorts by something else. Search by profile, coffee or `#id`; filters for profile and coffee (with their counts); *Unrated*; a *Tests* filter. On an iPad, a computer and a phone sideways the list stands beside the shot, and a click on a row changes the shot; on a phone upright a row opens the shot with *‹ List* and previous / next above it. On a keyboard ← → step through the shots. New shots arrive by themselves; the circular-arrows button (*Sync with GaggiMate*) fetches on demand and shows progress (percentage, current shot, new / existing / error counts). The **⋯ menu** opens shot files or a folder from your computer (parsed in your browser, never uploaded).

**The shot:** the coffee as the heading, the profile, number and date under it, then the score, time, yield, ratio and grind, the chart, and the change to try next. *Recipe and tools* unfolds the ground coffee, grinder RPM, basket, puck screen, taste, notes, how the shot stopped and the machine's firmware at that time (*not known* for a shot pulled before BenchMate 1.6.53, or while BenchMate was away around an update). The rating row:

- **Stars** 1–5.
- **♥ Favourite** (kept in BenchMate only).
- **Flask: test shot** (a blind basket or trial: left out of Insights, no coffee or rating asked; kept in BenchMate only).
- **Drink:** a list (*No drink*, then each drink; see Milk).
- **Edit** (the pencil): the coffee from the library, ground coffee (dose), yield, taste balance, grind, tasting notes, the basket and puck screen used. A new shot starts with the coffee used last.
- **Save** keeps the rating in BenchMate. **Save & write to GaggiMate** (confirmed) also writes the note to the machine, merged into the machine's own note. If the machine's note changed after you saved, the panel says so and offers *Use GaggiMate's* or *Keep mine*.
- **JSON** downloads the shot with its rating. **Delete** removes it from BenchMate; only with *Also delete on the GaggiMate* ticked and a second question answered is it deleted on the machine too. A shot deleted on the machine stays here with a *deleted* tag.
- **Select → Rate selected:** rate up to 50 shots at once; only the fields you fill in change.

**The dose** is taken from the coffee's open bag when a rated shot is saved, once per shot. Saving again with another dose or coffee first gives the earlier amount back.

**The chart:** pressure and flow, the weight under them on its own scale, and a separate temperature panel, with targets and the value at the end of each line; phase boundaries as bands with the phase names and how each ended (only a stop by hand or a safety stop is marked); a crosshair with a card beside the pointer; legend buttons with a pictogram for each curve; zoom (− +), fit (↔), **replay** (▶ ⏹) and fullscreen (⛶). Puck and scale flow are available as curves.

**The phase table:** *Standard* and *System Info* views; *Start/End*, *Avg* or *Min/Max* columns.

**Tabs under the chart:** *Phases*, *Diagnosis* (the execution score and its breakdown, the one change to try next, findings, the profile check, repeatability and trends), *PID* (the PID in force for the shot, the heat-up before it and the machine's firmware).

**Explain this shot** (optional AI): see [integrations.md](integrations.md).

## Shots → Analysis

Three views, switched in the head row; the view, the group and the picked shots are in the address, so a reload or a shared link keeps them. Analysis never writes to the machine. Backflush runs, shots marked as a test and shots deleted on the machine are left out.

- **Compare:** the shots of one profile or one coffee (or every shot) stand in a list; the newest two are picked, a tap adds or removes one, four at most, and *Newest two*, *Best and weakest* and *Last four* pick at once. A sentence says what differed most between the first two. Pressure, pump flow, coffee in the cup and temperature are drawn over one time axis (on a phone one at a time), with the middle half of the group's shots as a grey band behind them; point at or touch a chart to read every curve at the same second. *What differed* lists the figures, the most different first, with every shot of the group as a dot; tap one to see it shot by shot. *Phase by phase* compares the phases. With a single shot picked everything is held against the usual shot of its group. A shot's name opens it in the Viewer. When the shots were pulled with different firmware, the line under the sentence says so.
- **Shots:** the table to pick from: search, profile or coffee, period and *Unrated*; a tap on a heading sorts, a tap on a row picks the shot, the **☆** at its end pins it to the top (kept on the server, so a phone and a tablet agree; on a wider screen than a phone), and *Compare … shots* opens the comparison.
- **Profiles:** each profile with its number of shots, its average execution score, time, yield and rating, how much they vary (±) and a dot per shot; over 30 days, 90 days, a year or all time. Tap one to compare its shots.
- The sync button is also in the head row.

## Shots → Insights

How your shots go over time.

- **Range and filter:** 7, 30, 90 days or all; coffee, origin or profile in the search box.
- **Your shots over time:** every shot is a dot by its execution score, in its coffee's colour, with the 7-day average as a line. The weakest shots are named; press a dot to see its shot and open it in the Viewer. Beside the chart: the average of your stars and of the execution score, and your last week against the rest (*Improving*, *Steady*, *Holding high*, *Dipping*).
- **A lane per coffee** under the chart, on the same time axis: when you brewed it, how many shots, its rating and execution. Pick a lane and the whole page is about that coffee; pick it again, or *All coffees*, to go back. A coffee has the same colour everywhere on the page.
- **Your recipes:** time, grind (the setting used most), dose, yield and ratio on average, one row per coffee. For a picked coffee also their range and its grind shot by shot (a filled dot is a five-star shot).
- **Coffee year** from your first shot: a square a day, bigger with more shots, in the colour of the coffee you brewed most; press a day for its coffees. Streaks, the busiest day, the 5-star shots.
- **Where they come from:** a world map of the coffees of your shots (it says how many have a coffee from the library); press a country to filter by it.
- **AI coach** (optional): see [integrations.md](integrations.md).
- The execution score is worked out once per shot in your browser and kept here.

## Shots → Usage

How much coffee and milk you used, and what they cost. The range (7 d, 30 d, 90 d, All) applies to both panels, in whole weeks from Monday (at least four) and the same weeks for both.

- **Coffee spend:** what the coffee of your shots cost (*Money*) or how many grams it was (*Grams*), week by week, stacked by coffee; press a week for its details, against your weekly average. Cost = dose × the price of a gram (the bag's own price over its weight when it has one, else the coffee's price ÷ pack size; a rated shot by the bags it was taken from, an unrated one by the bag open on its day). Shots without a priced coffee are counted under the chart and shown grey in *Grams*. The numbers are also in a table.
- **Milk and cost:** the milk of the drinks you logged, week by week in ml; what it cost in all, a week and a drink, how much milk it was, and the drinks by kind. Press a week for its details. Milk from a carton without a price is counted apart, never as free; two currencies are not added up.

## Profiles

Two views: **Your profiles** and **New profile**.

**Your profiles** lists, each with its curve:

- **On the GaggiMate**: the machine's own profiles, the selected one first. *Refresh* reads them again.
- **Saved in BenchMate**: the ones kept here; those without a shot are folded under *Not brewed yet*.
- **Used before, now gone**: profiles of older shots that the machine no longer has.

Tap one to see it (on a phone it opens as its own screen, *All profiles* or Back returns). It shows the plan: a solid line is what the pump holds in a phase, a dotted one only a limit; and over it the real pressure of your last 12 shots with that profile, the newest strongest. Under it: what your shots say, their average rating and execution, and the phases in words.

**Where to set the grinder** stands above the chart. Choose the coffee, the grinder, the basket and the puck screen (*None* for none); the coffee brewed last and the gear in use are chosen for you:

- *This coffee with this profile:* your last setting, the rpm and the dose, a shot with the same basket and puck screen first, and a line of every setting used so far. When that shot tasted sour it says to go one small step finer, bitter one coarser.
- *This coffee, only with other profiles:* its last setting with one of the same kind (an espresso never goes by a filter shot), so expect to move about a step.
- *A coffee without a shot:* only the range of your other coffees.
- *A grinder that is not in use on Gear:* no setting of your own. A shot does not record its grinder, so your shots count for the one in use.

*Ask AI for a setting* gives an estimate for the same choice, for any coffee (see [integrations.md](integrations.md)). If you have brewed the coffee with other profiles, it starts from those settings. It stands under your own setting, marked *AI estimate*.

It is a starting point and promises no shot time. The basket and the puck screen change which of your shots it goes by, and the basket the dose it checks; your own number is not recalculated. After a new grinder the older shots still count, with the old one's numbers. Nothing is written to the machine.

The buttons:

- *Select on GaggiMate* makes it the active profile (asked first; nothing is brewed).
- *Send to GaggiMate* (a saved one) asks first. If a profile of the same name is already on the machine it asks a second time before replacing it; a new profile is sent without an id so the firmware gives it one. Afterwards the page offers to select it.
- *Edit* opens the **editor**: the name, base temperature, description and every phase (name, type, duration, temperature, pump target, pressure, flow, transition; stop targets such as `volumetric>=36`; add, reorder or remove phases; a *Raw JSON* toggle), with a live pressure/flow chart. Fields the form does not show are kept. *Save to GaggiMate* replaces a machine profile under its own id after confirmation (renaming is allowed, but not to another machine profile's name). A machine profile's `id`, `selected` and `favorite` are never sent back. *Rename* (the file) is in its ⋯ menu.
- *Save a copy here* keeps a copy of a machine profile in BenchMate, or brings back one that is gone from the machine, when BenchMate kept its phases.
- *Download* and *Delete*. On the machine the selected profile and the built-in Flush and Descale cannot be deleted.

*Upload JSON* adds profile files (a `label`, a `type`, a non-empty `phases` list and a temperature of 60–110 °C are checked).

**New profile**:

1. **The coffee:** choose one of your beans, or set the process, fermentation, roast and bean age by hand; then the dose and the ratio. A suggested ratio is shown when yours is another one. *Stop by a Bluetooth scale* follows the scale in use on Inventory → Gear.
2. **The shape:** the three styles that fit the coffee best, or all nine: *Traditional Italian*, *Modern Sweet*, *Lever Style*, *Nordic Clarity*, *Turbo Shot*, *Syrupy Body*, *Cafe Allrounder*, *Adaptive Dynamic*, *Bloom & Decline*.
3. **The taste:** drag a point of the radar to the cup you want, or use the sliders under *Set by number*; the profile follows.
4. **Save**, or **Save and send to GaggiMate**, which asks before it sends.

The figures, the curve and the phases update as you go; they are worked out from your settings, not measured. *Suggest with AI* (and the questions you can ask about its answer) and *Show the prompt* are described in [integrations.md](integrations.md).

**Ratio stop targets** (stop at yield ÷ the profile's dose, for example `ratio 2`) are understood everywhere: the checker, the health check, the Dashboard table and the editor. Sending requires a profile `type`.

**From a bean:** *Create profile* on a Beans card opens the generator with that coffee's process, fermentation, roast, age (from the bag's roast date), dose and ratio, and names the profile after the coffee.

## Inventory → Beans

The coffee library.

**The page:** one sentence with the coffee left, how many double shots that is and how many coffees are at their peak; *+ New bean*; the list of your coffees with a search (name, roaster, origin, note), and the chosen coffee beside it. On a phone, upright or sideways, a coffee opens as its own screen; *‹ All coffees* or Back returns to the list. Below: a **world map** of where your coffees come from and the **Coffee advice** panel (see below).

**The list** has groups: *Open now*, *Waiting, unopened*, *No bags tracked*, *Finished, best first* (by your rating) and the folded *Hidden from stock*. A coffee in stock shows the grams left and a **freshness lane**: the days since roast on a scale that is the same for every coffee, with the peak (day 7 to 35) in green.

**A coffee** shows: the origin countries (with shares for a blend), the name, the roaster and a link to their page (*Buy it again* once it is finished), the freshness lane with what it means (*At peak for 6 more days*), the grams left, how many shots that is, the cost of a double shot, your rating, the recipe, the facts and bags, the tasting notes and your taste marks, and the **last six shots** with their curve, dose, yield, time, grind and execution score (a click opens the shot in the Viewer). Folded parts: *Water* (the water recipe that suits the coffee, with a link to Coffee water), *Taste details* (your taste marks), *What works*. Buttons: *Create profile*, edit (pencil), hide or show.

**+ New bean:** paste a roaster's web page address and press *Read page*, or paste the page's text, or load a JSON file of coffees saved by this app (new ones are added, existing ones kept). It reads structured data, attribute tables, `Label: value` text and accordion layouts, in English and Hungarian, and fills only the fields you left empty. Check the draft, then *Save*. Only public web addresses are fetched; local and private ones are refused. *Read with AI* is optional (see [integrations.md](integrations.md)).

**The editor** holds the name, roaster, website, origin countries (several = a blend), region, farm, producer, variety (free text with a list of common names), process, fermentation, altitude, tasting notes (*Translate to English* is optional AI), roast level, harvest, pack size, price and currency, an image, the brew recommendation and the **bags**.

**Bags:** each has a roast date, weight, batch or lot, an opened date and a status (*unopened*, *open*, *empty*). The first open bag is the one in use; a rated shot takes its dose from it and opens the next waiting bag when it runs out. A bag can carry its own price.

**Brew recommendation:** dose, ratio (written like `1:2.25`) or yield, temperature and time. Give the ratio or the yield and the other is worked out from the dose. This is the roaster's advice; what you use is **My dose (g)**, which *One double shot*, *Enough for* and the number of double shots in stock count with (left empty: the last logged dose, else 18 g).

**Cost per double shot:** price ÷ pack size × the dose (18 g by default), in the coffee's currency; Settings → BenchMate sets the default currency.

**My rating (1–10)** and six optional **taste marks** (acidity, body, sweetness, bitterness, aftertaste, balance: how strong you find it, not how good it is). A tap on the same number clears the rating. With **three** coffees rated, the **Coffee advice** panel can ask the AI what to look for, what to avoid, what to search for at a roaster, and which products of your listed roasters to check.

**What works:** a folded card built from your own shots of the coffee, using the favourites (♥ in the Viewer): the lowest to highest dose, yield, ratio, time and grind, with the latest shot marked inside or outside, and, in 7-day windows since the roast date, the mean execution score and the number of favourites. It needs at least 3 favourites and a roast date, and says so in words when there is too little.

**Flavour wheel:** each coffee with tasting notes has a small wheel beside its notes; a tap opens the large wheel. A note the wheel does not name (mango, bergamot…) lights its nearest group.

**World map:** each origin country is tinted by its number of beans and has a marker (dim when none is in stock); your own country is marked from the home in Settings → BenchMate. Scroll or pinch to zoom, drag to pan, double-click to reset; a click on a country shows its beans. The map data is offline.

Each coffee is one file under `data/beans/`. Nothing is sent anywhere unless you press an AI or *Read page* button.

## Inventory → Milk

For the milk of cappuccinos and cortados.

- **Cartons:** name, volume, best-before date, optional price. *How many* makes up to 24 identical cartons at once. The top line says how much milk there is and how many days it lasts at your pace; the open carton is drawn with its level.
- **One tap per drink:** *Cortado* (50 ml) and *Cappuccino* (85 ml) by default; the pencil on a drink logs another amount just this once, *Log other* takes any amount, and *Edit drinks* changes the drinks (up to 8). A drink takes its milk from the open carton, then from a sealed one of the same milk, then from the one that expires first; an expired carton is never opened by itself. A drink larger than what is left takes the rest and the remainder from the next carton.
- **Undo** takes a drink back. **Out of milk** closes a carton by hand. **Seal again** closes a carton opened by mistake (only while unused).
- **On the shelf:** one row per milk with a small carton for each one. Tap a row for its buttons (*Open one*, *Out of milk*, *Edit*, *Delete one*, *Delete all*). An expired milk is first, in red, with *Throw it out* (marks it empty; its milk is not counted as used). *Used up* holds the finished cartons.
- **Drinks:** day by day, with the shot each was made from; the last five days in view.
- **What a brew cost:** the Viewer shows *Cost* beside a shot's figures: its coffee (the dose × the price of the bag or coffee) plus the milk of its drink; press it for the two parts. A part without a price is named, never counted as free.
- **A drink on a shot:** the Viewer's *Drink* button tags the shot (a shot is a double, so it takes the milk of two drinks); changing it or choosing *No drink* gives the milk back. A *Milk* choice takes the milk from one milk name only. Nothing is written to the machine.
- **Logos:** *Choose a picture…*, or *Find a picture* (see [integrations.md](integrations.md)).
- Data: `data/milk/`, `milk-log.json`, `milk-settings.json`, `milk-logos.json`.

## Inventory → Gear

Grinders, baskets, puck screens and scales, and what your shots say about them.

- **Items:** a name and the properties of each kind (a grinder: burrs, grind scale, espresso range; a basket: diameter and dose range; a scale: connection, capacity, resolution, response time; a puck screen: size and material) and *Notes for the AI*.
- **In use:** one of each kind is marked *in use*; the first of a kind starts in use, and deleting the one in use clears it. Those four stand at the top (*In use now*) in the order the coffee meets them; press one to see its figures below. *Use this* puts another in its place.
- **Baskets:** each with its dose range and the doses you used on one gram scale, its shots, rating and execution score. The shots over its largest dose are counted.
- **Grinder:** the coffee ground so far (the doses you noted), where each coffee landed on the grind scale, and the grinding speeds.
- **Puck screen:** its shots, and the baskets it was used with.
- **Scale:** for the shots that stopped by weight, how far the cup was from the weight the profile asked for (the version it had then).
- A shot names its basket and puck screen in its rating, so a renamed item leaves its older shots behind. A shot does not say which grinder or scale it used: with two grinders the figures are from both.
- **Import JSON** adds the items of a file; the same kind and name as one already here is skipped.
- **Where it goes:** the setup in use, with its notes, is part of what *Explain this shot* and the generator's AI suggestion send to the AI, only when you ask for one. A Bluetooth scale in use switches the generator's *Stop by a Bluetooth scale* on. The basket and puck screen in use are what a new shot's rating row offers. Nothing is written to the machine.

## Knowledge

Two pages behind one tab, with a switch.

- **Flavour wheel:** the coffee flavour wheel in English and Hungarian (nine families, 28 groups, 85 notes) with your own coffees on it. The sentence on top says what they taste of most and which families none of them has yet. *Your coffees* lists them with the roasters' notes, those with an open bag first: press one and only its flavours stay in colour (press it again to put the wheel back). A number on the rim is how many of your coffees have that flavour. Pick a wedge, a family or a search result (*raspberry*, *málna*) to see which of your coffees have it, the other ways the word is written and the flavours inside and next to it; the links above the name go back up. A coffee's card has *Water that suits it*. On a phone the wheel has no names: a tap opens the family. The switch *EN | HU* changes the language. Read only. The Hungarian names are an unofficial translation.
- **Coffee water:** what to weigh for distilled water. Choose *Clarity* (GH 70, KH 30), *Juicy* (75/35), *Balanced* (70/40) or *Round* (70/50) and how much water you have (1, 2, 5 l or *Other*, 0.5 to 20 l): the grams of Epsom salt (GH) and baking soda (KH) follow, and it warns when there is too little soda to weigh well. It starts with the water of a coffee that is open now. *Too sharp* and *Flat, dull* move the KH by 5 ppm (25 to 55), *Back to the recipe* undoes it. The line shows where the recipes and your coffees stand. Below: the steps with the same grams, when to change the water, which water suits each coffee (press one to see it), and a caution that protects the machine (these waters set only GH and KH, so they are a taste experiment). Nothing is saved.

## Diagnose

Four views: *Health*, *Cleaning*, *PID* (not on a phone) and *Update and backup*. Read only, except where it says otherwise. The view you were in is remembered; `diagnose.html#cleaning` and the like open one directly.

**Health**

- **Machine health:** *Check machine health* samples the machine for 8 seconds and looks at your recent shots: the live connection, brew-temperature stability, the pressure sensor's idle zero and noise (only when the machine looks idle), pump and flow target tracking, the Bluetooth scale, brew-by-weight, the active warnings, the controller link, the machine's own storage and firmware tasks (firmware 1.10.0), and the firmware versions with update availability. The answer is a score with one sentence, and the way of the water: *Pump*, *Pressure sensor*, *Boiler*, *Group* and *Scale*, each with its figure and state. Press a part for its details (the boiler shows how far the lowest temperature of each recent shot fell under its target). What cannot be measured is listed under *Not measured* with the reason and is left out of the score, not treated as a fault. It never starts the pump, heater, autotune or a brew.
- **Display uptime:** how long the machine was powered on, split into awake and standby mode (what BenchMate did not see itself, and what was recorded before the split, is marked *not known*): the last 14 days, 12 weeks or 12 months, counted while BenchMate is connected. With a firmware that reports the display's uptime, the time BenchMate was away is filled in while the machine stayed on; without it, more than 5 minutes without data reads as switched off.
- **Worth doing:** a due backflush or descale (without a cleaning schedule on the machine: two weeks since the last backflush), a missing machine backup and a newer firmware, each with a button to its view.
- **Connection log:** every time the machine was silent for 3 seconds or more: how long, whether BenchMate itself was held up, what was being asked, and (firmware 1.10.0) the controller link's signal, delay and resent frames.
- **Crash dump:** when the firmware has crashed it keeps a core dump; *Fetch the crash dump* reads it (nothing is written to the machine) and keeps a copy to download for a bug report.

**Cleaning**

- **Since the last backflush:** the shots since, a dot each by week, when it was, the machine's interval and whether it is due. Firmware with a cleaning schedule reports this itself; otherwise the date is the last backflush run here, a synced backflush shot, or *Mark as done*, and "due" is unknown.
- **Run backflush** (asks first; blind basket in): the machine's own program on firmware with a cleaning schedule, otherwise the machine profile you pick (one with "Backflush" in its name). The card shows the phase and the seconds with *Stop*; the previous profile can be selected again afterwards. *Mark as done* records one made at the machine.
- **The cycle:** a pump on/off chart with the cycle in one sentence, and under *Change the cycle* four values you can edit (*Pressure* 1–30 s, *Release* 1–60 s, *Times* 1–10, *Temperature* 80–100 °C) that update both. *Write to GaggiMate* (confirmed) writes the profile they make over the machine's `flush` profile; *Reset to 5 × 5 s / 10 s* restores the defaults (93 °C).
- **Step by step:** the steps with detergent, and the rinse after it.

**PID**

- **How the boiler heats up:** the PID the machine has, and its last heat-up drawn beside one under an earlier PID, both from 12 °C under the target. *Every PID so far* has a row for the newest four (overshoot and time to settle; press one to compare it) and *All figures* the rest. How its heat-ups and shots went under each value (heat-ups, rest ripple and shot heater figures are collected while BenchMate runs, with raw curves kept in `data/pid-curves/`); a rule-based suggestion; *Ask AI* on request; a *Last 20 heat-ups* card (a row opens its curve; tick two to four rows and *Compare* draws their temperature, targets and heater power on one chart, each from its own start); a *Last 20 flushes* card (how the boiler recovers after a flush or backflush: dip, time back, overshoot, full-power seconds); cold-start columns. Type your heater's watts and the Kff advice names the value (Kff = 1000 ÷ watts; 0 switches it off). **Model from your heat-ups:** the boiler's delay, climb rate and lag worked out from the kept heat-up curves, with the PID that implies. It never writes a PID to the machine.
- **PID simulator:** sliders for Kp, Ki, Kd and Kff; it shows what the heater and temperature would do in a heat-up, a shot, a target step or one of your own recorded shots; it can search the best values and pin up to three runs. A teaching model: a direction, not a number.
- **Pump flow:** the machine's pump flow model (flow at 1 and 9 bar and the curve), how the scale agreed with it in your recent shots, and a history of the values the machine has had.

**Update and backup**

- **Backup:** *Back up now* saves the machine's profiles, settings and machine profiles to a ZIP here, before a firmware flash. *Restore* shows what it would change and lets you tick items one by one (chosen profiles, chosen groups of settings, machine profiles, and the note of a shot whose note on the machine is empty), then confirms. The Wi-Fi and passwords are never saved or restored. The server refuses a restore without confirmation.
- **Shot numbering:** after a machine reset the shot numbers can restart and clash with older ones; this card says so and offers *Start a new numbering*, which gives the shots from after the reset their own numbers here.
- **Firmware:** the step after the backup: the versions, the update channel (*latest* or *nightly*; switching is confirmed) and the machine's own over-the-air update (two questions, a machine backup first, never during a shot; the machine downloads the new version from GitHub itself). The display's uptime, last restart reason and addresses are shown when the machine sends them. A link opens the machine's own interface through BenchMate while that is on.

## Info

What each part of BenchMate does, what it writes to the machine and what leaves your home. On top three places: the **GaggiMate** (connected or not, its mode), **BenchMate** (the version, the machine profiles kept, the newest shot) and **Outside your home** (the Telegram bot and the AI). Press the GaggiMate to see only the parts that write to it, or *Outside your home* for those that send something out; *Show all* brings the rest back.

Choose a part from the list: its texts stand beside it, with a button that opens the page. What it writes to the GaggiMate and what it sends out stand in their own boxes. On a phone the list comes first and *Back* returns to it. Type a word in *Find* (for example *backflush*) and only the lines with it stay, with the word marked. *About BenchMate* at the end of the list has how it works, your data (with the backup and the AI keys), and the version and licence.

## Settings

The gear (on a phone, in the menu). Five parts, saved as you change them (there is no Save button). The list says how each part stands, for example *In Brew mode* or *6 of 7 messages*; the last part you opened is remembered in this browser. On a phone the list comes first; press a part to open it, *Back* returns.

| Part | What you do |
|---|---|
| **GaggiMate** | Type the machine's address (name or IP). Switch *Open it through BenchMate* on or off (the machine's own interface on port 8764; see [integrations.md](integrations.md)). |
| **AI** | Switch each AI on or off and set the order they are asked in with the arrows; *Edit* opens the model, OmniRoute's address and how long to wait for it; *Test* sends one small request. An AI without a key or an address says that it is skipped. Choose how many shots go with a profile suggestion. Keys are never shown. |
| **Telegram** | The bot on or off, the quiet hours (drawn on a line of the day), each message, the day of the weekly digest, *Send test message*, *Reconnect*. |
| **BenchMate** | The look: light, dark, or like your device (kept in this browser). The currency for prices without one. Your country and city, marked on the world map. *Download full backup*: a ZIP of everything under `data/`, never a key. Restoring is by hand (see [install.md](install.md)). |
| **Google Drive** | The daily copy of that ZIP in your own Drive: *Connect* (type the code at google.com/device), *Back up now*, *Disconnect*. The list says when the last backup was made, or that the upload failed. Setup: [how-to.md](how-to.md), *Back up and restore*. |

## What writes to the machine, in one table

BenchMate reads freely and writes only on a clear press, almost always with a confirmation.

| Where | What is written | How you trigger it |
|---|---|---|
| Dashboard | Mode (Standby, Brew, Steam, Hot water) | The mode buttons, confirmed |
| Dashboard | Start or stop a shot | *Start shot* (confirmed), *Stop* |
| Dashboard, Profiles | The selected profile (never starts a brew) | *Select on GaggiMate*, confirmed |
| Profiles | Send, replace, edit or delete a machine profile | *Send to GaggiMate*, *Save to GaggiMate*, *Delete*, each confirmed; a name clash asks again |
| Shots → Viewer | A shot's note and rating (merged into the machine's note) | *Save & write to GaggiMate*, confirmed |
| Shots → Viewer | Delete a shot on the machine | *Delete* with *Also delete on the GaggiMate* ticked and a second question |
| Shots → Viewer | Update a profile after an AI proposal | The proposal's button, confirmed |
| Diagnose | Run a backflush | *Run backflush*, confirmed |
| Diagnose | The `flush` profile (four backflush values) | *Write to GaggiMate*, confirmed |
| Diagnose | Restore profiles, settings and notes | *Restore*, ticked item by item, then confirmed |
| Diagnose | Firmware update, update channel | Two questions and a backup first; the switch is confirmed |
| The machine's own interface (port 8764) | Whatever you do there | Your own clicks; nothing is filtered |
| Telegram bot | Wake / Sleep, select a profile, a shot's note | After *Yes* in the chat |

Everything else only reads: Analysis, Insights, Usage, Beans, Milk, Gear, Knowledge, Info, the PID pages, the health check.
