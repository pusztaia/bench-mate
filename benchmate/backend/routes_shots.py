"""The shot routes: the list and one shot, ratings and notes, pins, the archive and its sync, deleting, the insights. (split out of server.py in 1.5.22).

A mixin of the request handler: its methods are routed from the tables at the end of server.py, by name."""
from __future__ import annotations

import history_sync
import pid_log
import shot_favorites
import shot_notes
import shot_pins
import shot_remove
from common import NotFound, _json_file
from history_sync import list_archived_shots, load_archived_shot
from machine_notes import _holds_note, _shot_file_json, fresh_machine_notes, refresh_shot_notes, save_shot_rating, save_shot_ratings_batch
from pathlib import Path
from shot_list import insights_rows, save_insights_scores, shot_profile_ref, shot_score_rows
from urllib.parse import parse_qs, unquote, urlparse


class ShotRoutes:
    def _tests(self):
        """The file names of the shots marked as a test (a test server may have no data folder: none)."""
        data_dir = getattr(self.server, 'data_dir', None)
        return set(shot_favorites.load(data_dir, 'tests')) if data_dir else set()

    def get_shots(self, _):
        rows = shot_score_rows(self.server.shots_dir, self.server.notes_dir, self.server.profiles_dir)
        tests = self._tests()
        for row in rows:
            row.pop('_backflush', None)
            row['test'] = row['file'] in tests
        return rows

    def get_insights(self, _):
        data = insights_rows(self.server.shots_dir, self.server.notes_dir, self.server.profiles_dir, self._tests())
        for row in data['shots']:
            row['firmware'] = self._firmware(row)
        return data

    def _firmware(self, shot):
        """{display, controller} the shot was pulled with (firmware_log.py), None when not known (a test server may have no log)."""
        log = getattr(self.server, 'firmware', None)
        return log.for_shot(shot.get('timestamp_iso_utc'), shot.get('duration_s')) if log else None

    def get_shot(self, rest):
        f = self.server.shots_dir / Path(unquote(rest)).name
        query = parse_qs(urlparse(self.path).query)
        if query.get('raw') == ['1']:
            return _json_file(f)  # the file as stored here (download), no fresh note, no saved rating laid over
        parsed = _json_file(f)
        if query.get('fresh') != ['0']:   # ?fresh=0: a page that reads many shots at once (health check, trends, comparison) does not ask the machine for each note
            parsed = refresh_shot_notes(parsed, self.server.default_gaggimate, self.server.shots_dir, f.name)
        shot = shot_notes.overlay(parsed, self.server.notes_dir)
        profiles_dir = getattr(self.server, 'profiles_dir', None)  # (a test server may have none)
        shot['profile_ref'] = shot_profile_ref(profiles_dir, shot) if profiles_dir else None  # the profile (version) it was pulled with
        data_dir = getattr(self.server, 'data_dir', None)   # (a test server may have none)
        shot['pid'] = pid_log.for_shot(data_dir, (shot.get('shot') or {}).get('timestamp_iso_utc')) if data_dir else None  # the PID in effect and the heat-up before it (tuning data)
        shot['firmware'] = self._firmware(shot.get('shot') or {})
        return shot

    def get_shot_pins(self, _):
        return {'pins': shot_pins.load(self.server.data_dir)}

    def post_shot_pins(self, body):
        # pin or unpin a shot in the Analysis library (kept here; nothing reaches the GaggiMate)
        return {'pins': shot_pins.set_pin(self.server.data_dir, body.get('file'), bool(body.get('pinned')))}

    def get_shot_favorites(self, _):
        return {'favorites': shot_favorites.load(self.server.data_dir)}

    def post_shot_favorites(self, body):
        # mark or unmark a shot as a favourite (kept here; nothing reaches the GaggiMate)
        return {'favorites': shot_favorites.set_favorite(self.server.data_dir, body.get('file'), bool(body.get('favorite')), self.server.shots_dir)}

    def get_shot_tests(self, _):
        return {'tests': shot_favorites.load(self.server.data_dir, 'tests')}

    def post_shot_tests(self, body):
        # mark or unmark a shot as a test (kept here; nothing reaches the GaggiMate): left out of /api/insights and not asked about
        return {'tests': shot_favorites.set_mark(self.server.data_dir, body.get('file'), bool(body.get('test')), self.server.shots_dir, 'tests')}

    def get_saved_rating(self, rest):
        """The rating saved here for a shot (data/notes/<id>.json, with machine_base), as stored."""
        local = shot_notes.load_local(self.server.notes_dir, unquote(rest))
        if local is None:
            raise NotFound('no rating saved here for this shot')
        return local

    def get_archive(self, _):
        return list_archived_shots(self.server.archive_dir)

    def get_archive_progress(self, _):
        return history_sync._archive_job_snapshot(self.server)

    def get_archived_shot(self, rest):
        raw_id = Path(unquote(rest)).name
        if not raw_id.isdigit():
            raise ValueError('invalid shot id')
        host = self.server.default_gaggimate
        parsed = refresh_shot_notes(load_archived_shot(self.server.archive_dir, int(raw_id)), host)
        # the archive keeps the note as it was archived: only a fresh read can show a change
        held = _holds_note(parsed) or _holds_note(_shot_file_json(self.server.shots_dir, int(raw_id)))
        fresh = fresh_machine_notes(host, int(raw_id), expect_note=held) is not None
        return shot_notes.overlay(parsed, self.server.notes_dir, detect_changes=fresh)

    def post_shots_delete(self, body):
        # Shots -> Viewer, a confirmed removal: the shots' files here and the sync's removal list; with `machine` the GaggiMate too
        # (req:history:delete, a write to the machine, only because the confirmation asked for it)
        return shot_remove.remove_shots(self.server, self._host(body), body.get('shots'), bool(body.get('machine')))

    def post_shot_notes(self, body):
        # Rating form: stored locally, dose taken from the coffee library; written to
        # the GaggiMate only when the page asked for it (explicit, confirmed action).
        sid = shot_notes.shot_id(body.get('shot_id'))
        notes = shot_notes.sanitise(shot_notes.with_default_gear(body.get('notes'), getattr(self.server, 'data_dir', None), self.server.notes_dir, sid))
        return save_shot_rating(self.server, self._host(body), sid, body.get('shot_ts'), notes, bool(body.get('write_machine')))

    def post_insights_scores(self, body):
        # the technical scores the Insights page computed (local cache only, nothing reaches the machine)
        return save_insights_scores(self.server.shots_dir, self.server.notes_dir, self.server.profiles_dir, body.get('scores'))

    def post_shot_notes_batch(self, body):
        # several shots rated at once (Viewer): only the fields filled in change, shot by shot
        return save_shot_ratings_batch(self.server, self._host(body), body.get('shots'), body.get('notes'),
                                       bool(body.get('write_machine')))

    def post_archive_sync_start(self, body):
        started, snapshot = history_sync.start_archive_job(self.server, self._host(body), delay_ms=int(body.get('delay_ms') or 200))
        return {'started': started, 'progress': snapshot}, 202 if started else 409

    def _sync_shots(self, body):
        return history_sync.sync_history(self._host(body), self.server.archive_dir, delay_ms=int(body.get('delay_ms') or 200),
                            shots_dir=self.server.shots_dir, profiles_dir=self.server.profiles_dir)

    def post_archive_sync(self, body):
        return self._sync_shots(body)

    def post_sync(self, body):
        shots = self._sync_shots(body)   # reads the machine's profiles first, once
        return {'shots': shots, **shots}
