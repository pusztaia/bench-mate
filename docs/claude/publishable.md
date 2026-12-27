# Publishable (split from CLAUDE.md)

## Publishable 1.4 (2026-11-05)

The app is kept free of firmware-derived code, which is what let it be published as a new repository with 1.6.0 (the private one's history still holds the firmware bundle). Licence **CC BY-NC-SA 4.0**, `Copyright (c) 2026 pusztaia` (`LICENSE`, `NOTICE`, the README's Licence section, the Info page footer). The Deep Dive (the firmware's web UI built into `web/deepdive/`) is gone, replaced by the Analysis page; `shot_log.py` is a clean rewrite guarded by `tests/test_slog_golden.py` (a golden record of the old output); `profile-gen/`'s Preact files (written for the firmware's UI) were removed; the Shot Viewer was rewritten from scratch (see its section) so that no code of another author's tool remains. Still open: where `profile-engine.js` (README: vendored unmodified from `gaggimate-profile-gen`) comes from. `tests/test_publishable.py` fails on a Deep Dive path, a path into a firmware checkout, the firmware parser's name, the author's home addresses, the Pi's storage path, the private deploy tool's name or an e-mail address. Never read the firmware source (`gaggimate-nightly/`, earlier `gaggimate-1.10.0/` and `gaggimate-1.9.0/`) while writing 1.4 code that replaces something firmware-derived (clean room).

**Third-party texts (2026-11-09 and 2026-11-10; removed 1.5.163).** The WCR *Sensory Lexicon 2.0* text (`web/wcr-lexicon.json`) and the WCR *Coffee Varieties Catalog* code and data handling were taken out of the app in 1.5.163 (the old git history still holds them; cleaning it is a separate decision). The Hungarian names are an unofficial translation.

## 1.5 (BenchMate)

`benchmate/data_real/` (the owner's own data, used as copies by the developer browser scripts) is git-ignored (`.gitignore`) and `tests/test_publishable.py` skips it like `data/`; it must never be committed. The same clean-room and licence rules apply to the new name and logo (the logo is drawn for this project).
