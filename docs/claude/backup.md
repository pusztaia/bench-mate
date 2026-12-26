# Backup (split from CLAUDE.md)

### Full backup: `backup.py` (1.2; now in Settings → BenchMate)

*Download full backup* (1.2: on Info; 1.4: Settings; since the four-part Settings under *BenchMate*; the files count and size load when the dialog opens) is a plain link (`<a download>`) to `GET /api/backup/download` (`Handler._send_backup`, dispatched in `do_GET` before the JSON route table): every file under `data/` (`backup_files`: caches included; `*.tmp`/`*.part` and links left out) packed as `data/…` (`make_zip`, ZIP_DEFLATED) into a temp file in the system temp directory while `_SYNC_LOCK` is held (waited for up to `SYNC_WAIT_S`, 10 min, then packed anyway), then sent with `Content-Length`, `Content-Disposition: attachment; filename="benchmate-backup-YYYYMMDD-HHMMSS.zip"` (local time), `X-Backup-Files` (and `X-Backup-Skipped` when a file could not be read) and streamed in 1 MiB pieces (the 256 MB container never holds it in memory); the temp file is deleted afterwards. `GET /api/backup/status` → `summary`: `{files, bytes}` uncompressed, for the card's figures. While packing, the page says so and the link is off for 15 s. Nothing leaves the home network; no restore in the app (by hand, `benchmate/scripts/README.md` *Restoring a full backup*, a local file). Tests: `tests/test_backup.py`.

## 1.5 (BenchMate)

In `benchmate/` the app is named BenchMate on the pages; the backup file names are the same. Since 1.5.39 `backup_files` leaves `data/machine-backups/` (the machine backups of Diagnose -> Update and backup, each holding the whole shot archive) and `data/support/` (the machine's crash dumps) out of the ZIP (`backup.EXCLUDE_DIRS`; `tests/test_backup.py`).
