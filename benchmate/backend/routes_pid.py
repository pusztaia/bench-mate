"""The PID routes: the machine PID and its history, the heat-up and shot curves, the settings and the AI opinion. (split out of server.py in 1.5.22).

A mixin of the request handler: its methods are routed from the tables at the end of server.py, by name."""
from __future__ import annotations

import pid_advice
import pid_curves
import pid_log
import profile_versions
from common import NotFound
from shot_list import shot_list_rows
from urllib.parse import parse_qs, unquote, urlparse


class PidRoutes:
    def get_pid_shots(self, _):
        """The newest shots here with the PID in effect, whether a PID change was seen while it ran, and the heater record of it (?limit=,
        10 by default, 50 at most). Reads the shot list and the PID files only: no shot file is opened and the machine is not asked."""
        try:
            limit = int(parse_qs(urlparse(self.path).query).get('limit', ['10'])[0])
        except ValueError:
            limit = 10
        limit = limit if 1 <= limit <= 50 else (50 if limit > 50 else 10)
        data_dir = self.server.data_dir
        rows = [r for r in shot_list_rows(self.server.shots_dir, self.server.notes_dir) if not r.get('deleted') and r.get('timestamp_iso_utc')]
        rows.sort(key=lambda r: r['timestamp_iso_utc'], reverse=True)
        out = []
        for r in rows[:limit]:
            start = r['timestamp_iso_utc']
            found = pid_log.pid_at(data_dir, start)
            out.append({'file': r['file'], 'id': r.get('id'), 'timestamp_iso_utc': start, 'duration_s': r.get('duration_s'),
                        'pid': found['pid'] if found else None,
                        'pid_changed': pid_log.pid_changed_between(data_dir, start, profile_versions.shot_end_iso(start, r.get('duration_s'))),
                        'heater': pid_log.heater_for_shot(data_dir, start)})
        return out

    def get_pid_curves(self, rest):
        """The raw heater / temperature / flow curves kept for the PID (data/pid-curves/): the list (?kind=shot|heatup&limit=), or one file by its name."""
        data_dir = self.server.data_dir
        if rest:
            name = unquote(rest)
            if not pid_curves.FILE_RE.match(name):
                raise ValueError('not a curve file name')
            rec = pid_curves.load_file(data_dir, name)
            if rec is None:
                raise NotFound('no such curve')
            return rec
        query = parse_qs(urlparse(self.path).query)
        kind = (query.get('kind') or [''])[0]
        try:
            limit = int((query.get('limit') or ['0'])[0])
        except ValueError:
            limit = 0
        return pid_curves.listing(data_dir, kind if kind in pid_curves.KINDS else None, limit if limit > 0 else None)

    def get_pid_settings(self, _):
        return pid_log.load_settings(self.server.data_dir)

    def post_pid_settings(self, body):
        # the heater's watts for the Kff advice: BenchMate's own file, nothing reaches the GaggiMate
        return pid_log.save_settings(self.server.data_dir, body)

    def get_pid_advice(self, _):
        """The last AI opinion on the PID kept here (data/pid-advice/last.json)."""
        rec = pid_advice.load(self.server.pid_advice_dir)
        if rec is None:
            raise NotFound('no PID opinion kept yet')
        return rec

    def get_pid(self, _):
        """Everything collected for PID tuning: the PID history and the settled heat-ups (read only)."""
        return pid_log.overview(self.server.data_dir)

    def post_pid_advice(self, body):
        # PID advice, the AI opinion (Diagnose -> PID, on request): the page's figures (no names, notes, coffee, dates) to the AI of
        # Settings -> AI, the checked answer kept here. Advice only: nothing reaches the GaggiMate.
        return pid_advice.ask(self.server.pid_advice_dir, body.get('context'), body.get('context_key') or '')
