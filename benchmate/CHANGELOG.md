# Changelog

BenchMate, newest first: one paragraph per release, added in the release commit.

Since 1.6.17 the Dashboard and the Shot Viewer have a new look. *Dashboard:* the temperature is a large ring with pressure, flow and weight as smaller ones (numbers beside it on a phone) and heater, pump, puck flow and water as thin bars; while no shot runs your last shot stands beside them with its score, chart and the change to try next, the shots before it are tiles, and *Live graphs* brings the graphs, which always show while a shot runs. *Viewer:* every shot in the list has its own small curve and stands under the coffee and profile it shares with its neighbours; on an iPad, a computer and a phone sideways the list stays beside the open shot; the coffee is the heading, and the ground coffee, tools, taste and notes are under *Recipe and tools*. In the shot chart (also on Analysis) the weight has its own scale under pressure and flow, and every line ends with its value. The first opening after the update takes a few seconds longer, once: the shots are read again for the small curves. The pictures in the README and the how-to are made again.

Since 1.6.16 the PID advice notices a boiler that keeps swinging after flushes: when at least half of the kept flushes left the 1 °C band again and did not settle within two minutes (the *Settled* column shows a dash), it suggests a lower Kp, and says how many flushes did not settle.

Since 1.6.15 two layout slips are fixed: on a phone the Shot Viewer's *Drink* button is as wide as the drink's name, so the name no longer runs over the heart beside it, and on an iPad (upright and sideways) the settings gear in the top bar stays on the screen when the Telegram lamp is lit.

Since 1.6.14 the look is refreshed: on a laptop the Dashboard's temperature is a large ring across the readout card with pressure, flow and weight in a row under it, the readouts' unit and target text is larger, *Start shot* while the temperature settles is crema to ember instead of yellow to pink, drop-down lists have their own arrow, buttons give way a little when pressed, the flavour radar's axis names are readable, wide tables show a soft edge where they scroll, and the folds on the Beans cards are chips. The pictures in the README and the how-to are made again.

Since 1.6.13 every confirmation window (switching the mode, deleting, restoring, updating the firmware, ...) has a new look: a round icon beside the title (the mode's own icon when you switch to Brew, Steam, Hot water or Standby; a bin for a delete, a warning sign for a warning), tinted amber or red when the question is a warning or a danger, a softly blurred background, a short rise-in and two equally wide buttons.

Since 1.6.12 the Dashboard shows its readouts in one order in every view: Temperature, Pressure, Flow, Weight, then Heater, Pump, Puck flow, Water, and an upright iPad shows the four main ones in a single row during a shot. The *Last 20 flushes* card on Diagnose → PID now also tells when the temperature settled (*Settled*: within 1 °C of the target and staying there, empty when it overshot the band and had not settled in 2 minutes), not only when it first came back, and the PID advice uses it; a flush now counts from 3 s instead of 5 s.

Since 1.6.11 the *Last 20 heat-ups* table on Diagnose → PID looks right again after the tick column was added: the time column keeps its left edge, and the cool-down mark sits beside the time button instead of over it.

Since 1.6.10 the heat-ups on Diagnose → PID can be compared: tick two to four rows of the *Last 20 heat-ups* card and press *Compare*, and their temperature (each with its target, dashed) and heater power are drawn on one chart, each from its own start, with a legend.

Since 1.6.9 the drink of a shot in the Shot Viewer is chosen from a list instead of three round buttons: one *Drink* button opens the same kind of list as the milk brand (*No drink*, then each drink with its pictogram and the milk of two drinks at the right). BenchMate also keeps a log of how the boiler recovers after a flush or a backflush (the dip under the target, the seconds until it is back within 1 °C, the overshoot after it, the seconds at full power) in a new *Last 20 flushes* card on Diagnose → PID, and the PID advice and the *Ask AI* question use it: a strong overshoot after a flush suggests a lower Ki, a slow recovery says the heater is at its limit or suggests a higher Kp.

Since 1.6.8 the container image is built with the newer versions of the GitHub actions it uses (login, QEMU, Buildx, build and push); nothing changes in the app.

Since 1.6.7 every link to the machine (Diagnose head and Firmware card, Settings) looks exactly like the GaggiMate lamp in the top bar: the same rounded pill with the lamp dot and the logo.

Since 1.6.6 the GaggiMate lamp in the top bar is also the way to the machine: a click opens the machine's own web interface (through BenchMate's proxy port when it is switched on in Settings, else straight from the machine), and every other link to the machine (Diagnose head and Firmware card, Settings) is the same GaggiMate icon with a lamp dot, always shown, green while the machine can be reached and red when not.

Since 1.6.5 the Dashboard's Graphs can be zoomed with the mouse wheel: the wheel over the chart zooms the time axis around the pointer, a drag moves the zoomed range, a double click shows the whole five minutes again, and the range line above the chart says *zoomed*. A shot starting or ending shows its own window again. A phone or an iPad has no wheel and is unchanged.

Since 1.6.4 a stack that follows the image tag `latest` (so that the stack manager can offer newer releases) shows the app's own version on the Info page instead of the word "latest".

Since 1.6.3 the flavour wheel's credit lines are gone: the Knowledge and Beans pages, the Info card and its footer no longer name the wheel's source, the Beans score field is called *Cupping score*, and the licence notice no longer lists the wheel. The Hungarian names are still marked as an unofficial translation.

Since 1.6.2 the container image is built on GitHub: pushing a release tag runs a workflow that builds it for the Raspberry Pi (arm64) and for PCs (amd64) and publishes it as `ghcr.io/pusztaia/bench-mate:<version>` and `:latest`, so a stack can pull it instead of building it on the machine. The user guide has a long installation chapter, a page for every screen and a chapter on the Telegram bot, the AI services and the machine's own interface. The app itself is unchanged.

Since 1.6.1 the top-bar tab **Library** is called **Knowledge** and has two pages with a switch: **Flavour wheel** (the same wheel as before, now at `knowledge.html`) and **Coffee water** (`coffee-water.html`), the four coffee-water recipes that used to be a folded part of the Info page; the water link on a coffee card goes there. The old `flavour-wheel.html` address forwards. There is now a user guide in `docs/manual/` (install, first start, how-to, reference), linked first in the READMEs, and the README pictures show the current app.

Since 1.6.0 BenchMate is public: this is the first release in its own repository, the continuation of the private 1.5.x line (last 1.5 release: 1.5.164). The flavour wheel is the Library; no World Coffee Research texts are in the app; the home network addresses and the internal planning notes are not part of it.
