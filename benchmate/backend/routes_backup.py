"""The machine backup routes (Diagnose -> Update and backup) and the crash dump routes (Diagnose -> Health): back up the GaggiMate's profiles, settings and machine profiles, list and download the backups, see what a restore would
change, and put a backup back (split out as a mixin of the request handler, 1.5.28; its methods are routed from the tables at the end of server.py, by name).

Only `post_machine_backup_restore` writes to the machine, and only with `confirm: true` in the body (the page's confirmed Restore button); everything else here reads."""
from __future__ import annotations

import shutil
from urllib.parse import unquote

import history_sync
import machine_backup
import support_dump
from common import NotFound


class BackupRoutes:
    # Settings -> BenchMate -> Google Drive (gdrive.py): every route answers the card's status
    def get_gdrive(self, _):
        return self.server.gdrive.status()

    def post_gdrive_connect(self, _body):
        return self.server.gdrive.connect()

    def post_gdrive_backup(self, _body):
        return self.server.gdrive.backup_now()

    def post_gdrive_disconnect(self, _body):
        return self.server.gdrive.disconnect()

    def get_machine_backups(self, _):
        """The backups (newest first), the restore groups and what BenchMate's shot archive holds now."""
        archive = self.server.archive_dir
        shots = len(list((archive / 'shots').glob('*.slog'))) if (archive / 'shots').is_dir() else 0
        return {'backups': machine_backup.list_backups(self.server.data_dir), 'groups': machine_backup.groups_info(), 'never_saved': list(machine_backup.NEVER),
                'archive_shots': shots, 'max_backups': machine_backup.MAX_BACKUPS}

    def post_machine_backup(self, body):
        """Make one backup: reads the machine (settings, profiles, machine profiles, the shot index) and copies the shot archive. Writes nothing to the machine."""
        return machine_backup.create_backup(self._host(body), self.server.data_dir, self.server.archive_dir)

    def post_machine_backup_plan(self, body):
        """What putting a backup back would change on the machine now. Reads the machine; writes nothing."""
        return machine_backup.plan_restore(self._host(body), self.server.data_dir, str(body.get('name') or ''))

    def post_machine_backup_restore(self, body):
        """WRITES to the machine: the chosen parts of a backup, from the confirmed Restore button (`confirm: true`)."""
        if body.get('confirm') is not True:
            raise ValueError('a restore writes to the machine and needs confirm: true')
        host = self._host(body)
        return machine_backup.restore(host, self.server.data_dir, str(body.get('name') or ''), body.get('selection') or {}, link=self._shared_link(host))

    def get_shot_numbering(self, _):
        """Did the machine's shot numbering restart, and which numbers does BenchMate keep the machine's shots under? Reads the machine's shot index (one file); writes nothing."""
        return history_sync.numbering_status(self.server.default_gaggimate, self.server.archive_dir, getattr(self.server, 'shots_dir', None))

    def post_shot_numbering_start(self, body):
        """The owner's button: start a new numbering (shot_epoch.py). Only with `confirm: true`; only when the numbering really restarted; touches no archived shot."""
        if body.get('confirm') is not True:
            raise ValueError('starting a new numbering needs confirm: true')
        return history_sync.start_new_numbering(self.server.default_gaggimate, self.server.archive_dir, getattr(self.server, 'shots_dir', None), self.server)

    def delete_machine_backup(self, rest):
        return machine_backup.delete_backup(self.server.data_dir, unquote(rest))

    def get_core_dumps(self, _):
        """The crash dumps BenchMate keeps (data/support/), newest first."""
        return {'dumps': support_dump.list_dumps(self.server.data_dir)}

    def post_core_dump(self, body):
        """Read the machine's crash dump (GET /api/core-dump: read only) and keep a copy; `available: false` when the machine has none."""
        return support_dump.fetch_dump(self._host(body), self.server.data_dir)

    def delete_core_dump(self, rest):
        return support_dump.delete_dump(self.server.data_dir, unquote(rest))

    def _send_core_dump(self, name):
        """GET /api/machine/core-dumps/download/<name>: a kept dump as a download."""
        self._send_kept_file(support_dump.safe_path, name, 'application/octet-stream')

    def _send_machine_backup(self, name):
        """GET /api/machine-backup/download/<name>: the ZIP as a download."""
        self._send_kept_file(machine_backup.safe_path, name, 'application/zip')

    def _send_kept_file(self, safe_path, name, content_type):
        try:
            path = safe_path(self.server.data_dir, unquote(name))
        except ValueError as e:
            return self.json_response({'error': str(e)}, 400)
        except NotFound as e:
            return self.json_response({'error': str(e)}, 404)
        try:
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(path.stat().st_size))
            self.send_header('Content-Disposition', f'attachment; filename="{path.name}"')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            with open(path, 'rb') as f:
                shutil.copyfileobj(f, self.wfile, 1024 * 1024)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser cancelled the download
