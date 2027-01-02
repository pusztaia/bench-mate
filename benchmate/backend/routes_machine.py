"""The machine routes: its state, mode, shot, profiles, backflush and cleaning, the live sample, the proxy switch and the pump model. (split out of server.py in 1.5.22).

A mixin of the request handler: its methods are routed from the tables at the end of server.py, by name."""
from __future__ import annotations

import firmware_update
import link_events
import machine_ws
import pump_model
import re
import time
from app_settings import save_proxy
from common import NotFound, _json_file
from machine_control import (
    backflush_guide,
    backflush_profiles,
    build_backflush_profile,
    change_machine_mode,
    cleaning_status,
    control_shot,
    delete_machine_profile,
    install_backflush_profile,
    load_backflush_params,
    machine_state,
    record_backflush,
    save_backflush_params,
    select_machine_profile,
    send_profile_to_machine,
    start_backflush,
    sync_profiles,
)
from machine_notes import read_machine_note
from machine_ws import _same_host, fetch_live_status, fetch_machine_health
from pathlib import Path
from profile_cache import list_machine_profiles
from urllib.parse import parse_qs, unquote, urlparse


class MachineRoutes:
    def get_machine_note(self, rest):
        # the machine's note of a shot right now (?raw=1: only the note, as the machine's file)
        try:
            res = read_machine_note(self.server.default_gaggimate, unquote(rest), getattr(self.server, 'shots_dir', None))
        except RuntimeError as e:
            return {'error': str(e)}, 502
        return res['notes'] if parse_qs(urlparse(self.path).query).get('raw') == ['1'] else res

    def get_machine_state(self, _):
        return machine_state(machine_ws._LINK, self.server.default_gaggimate)

    def get_machine_cleaning(self, _):
        return cleaning_status(self.server.default_gaggimate, self.server.shots_dir, self.server.notes_dir, self._cleaning_file())

    def get_machine_pump_model(self, _):
        # the pump flow model the machine uses (read only; one field of its settings); a value seen here goes into the history too
        out = pump_model.pump_model(self.server.default_gaggimate)
        if out['coeffs'] and getattr(self.server, 'data_dir', None):
            pump_model.record(self.server.data_dir, out['coeffs'])
        return out

    def get_proxy(self, _):
        """The GaggiMate's own interface through BenchMate: {enabled, running, port, clients, error}."""
        proxy = getattr(self.server, 'gm_proxy', None)
        return proxy.status() if proxy else {'enabled': False, 'running': False, 'port': None, 'clients': 0, 'error': None, 'target_error': None}

    def get_pump_history(self, _):
        return pump_model.history(self.server.data_dir)

    def get_uptime(self, _):
        """When the display was powered on (uptime_log.py): [[start_s, end_s, state], ...], oldest first; state 1 awake, 0 standby, null not known. Read only."""
        log = getattr(self.server, 'uptime', None)
        return {'sessions': log.sessions() if log else []}

    def get_link_events(self, _):
        """The connection log (link_events.py): the newest events first, and the counts of the last 24 hours. Read only."""
        query = parse_qs(urlparse(self.path).query)
        try:
            limit = int((query.get('limit') or ['40'])[0])
        except ValueError:
            limit = 40
        return {'events': link_events.EVENTS.recent(limit), 'summary': link_events.EVENTS.summary(24), 'gap_s': link_events.GAP_S, 'lag_s': link_events.LAG_S}

    def post_machine_backflush(self, body):
        # explicit Run backflush button on the Diagnose page (confirmed)
        link = self._shared_link(self._host(body))
        if link is None:
            raise ValueError('the backflush can only be started on the saved GaggiMate')
        cleaning = self.get_machine_cleaning(None)
        if cleaning['machine_error']:
            raise RuntimeError(cleaning['machine_error'])
        record = self._cleaning_file()
        return start_backflush(link, legacy=cleaning['source'] != 'machine', on_finished=lambda: record_backflush(record),
                               profile_id=body.get('profile_id'))

    def _firmware_link(self, host):
        link = self._shared_link(host)
        if link is None:
            raise ValueError('only on the saved GaggiMate')
        return link

    def get_machine_firmware(self, _):
        # Diagnose -> Update and backup: the versions, the channel, what is behind and the progress of a running update (a read)
        return firmware_update.status(self._firmware_link(self.server.default_gaggimate))

    def post_machine_firmware_channel(self, body):
        # the confirmed channel switch (latest / nightly): a write to the machine's settings
        return firmware_update.set_channel(self._firmware_link(self._host(body)), body.get('channel'), body.get('confirm'))

    def post_machine_firmware_update(self, body):
        # the confirmed firmware update: a machine backup first, then the machine's own update (firmware_update.start_update)
        host = self._host(body)
        return firmware_update.start_update(self._firmware_link(host), host, self.server.data_dir, self.server.archive_dir, body.get('confirm'))

    def get_backflush_profiles(self, _):
        # the Diagnose picker on firmware without the cleaning schedule: the machine's profiles named Backflush
        link = self._shared_link(self.server.default_gaggimate)
        if link is None:
            raise ValueError('only on the saved GaggiMate')
        return {'profiles': backflush_profiles(link)}

    def post_backflush_profile(self, body):
        # explicit, confirmed Write to GaggiMate of Diagnose -> Cleaning; only the saved machine
        link = self._shared_link(self._host(body))
        if link is None:
            raise ValueError('the backflush profile can only be written to the saved GaggiMate')
        profile = build_backflush_profile(load_backflush_params(self.server.data_dir))
        return self._with_profiles_cache(install_backflush_profile(link, profile), self._host(body))

    def get_backflush_guide(self, _):
        return backflush_guide(self.server.data_dir)

    def post_backflush_guide(self, body):
        # Diagnose -> Cleaning: Save (the four values) or Reset; kept here only, nothing is sent
        save_backflush_params(self.server.data_dir, None if body.get('reset') else body.get('params'))
        return backflush_guide(self.server.data_dir)

    def post_backflush_done(self, _body):
        # *Mark as done* on Diagnose (firmware without the cleaning schedule): recorded here only, nothing is sent
        return {'ok': True, 'backflush': record_backflush(self._cleaning_file())}

    def _cleaning_file(self):
        return Path(self.server.data_dir) / 'cleaning.json'

    def get_profiles(self, _):
        return list_machine_profiles(self.server.profiles_dir)

    def get_machine_profile(self, rest):
        rel = unquote(rest)
        if re.fullmatch(r'versions/[A-Za-z0-9_-]+/[0-9a-f]{12}\.json', rel):  # a kept version of a profile (profile_versions.py)
            return _json_file(self.server.profiles_dir / rel)
        name = Path(rel).name
        if name != rel or not name.startswith('machine-') or name == 'machine-profiles.json':
            raise NotFound('not found')
        return _json_file(self.server.profiles_dir / name)

    def get_live_history(self, _):
        history = getattr(self.server, 'live_history', None)
        return history.snapshot() if history else {'now': round(time.time() * 1000), 'samples': []}

    def post_proxy(self, body):
        # the Settings switch: starts or stops the second port (the proxy passes the original interface's own actions through; it is off until switched on)
        proxy = getattr(self.server, 'gm_proxy', None)
        if proxy is None:
            raise ValueError('the proxy is not available on this server')
        proxy.set_enabled(save_proxy(self.server.data_dir, body.get('enabled')))
        return proxy.status()

    def post_profile_select(self, body):
        # explicit, confirmed "Select on GaggiMate" on the Diagnose page; then refresh the cache
        host = self._host(body)
        return self._with_profiles_cache(select_machine_profile(host, body.get('id')), host)

    def post_profile_delete(self, body):
        host = self._host(body)
        return self._with_profiles_cache(delete_machine_profile(host, body.get('id')), host)

    def post_profile_send(self, body):
        host = self._host(body)
        result = send_profile_to_machine(host, body.get('profile'), overwrite_id=body.get('overwrite_id'), edit_id=body.get('edit_id'))
        if result.get('conflict'):
            return result, 409
        return self._with_profiles_cache(result, host)

    def post_machine_mode(self, body):
        # explicit, confirmed mode button on the Diagnose page; only the saved machine (its shared link)
        link = self._shared_link(self._host(body))
        if link is None:
            raise ValueError('the mode can only be switched on the saved GaggiMate')
        return change_machine_mode(link, body.get('mode'))

    def post_machine_shot(self, body):
        # explicit Start shot button on the Diagnose page (confirmed), or its Stop
        link = self._shared_link(self._host(body))
        if link is None:
            raise ValueError('a shot can only be started on the saved GaggiMate')
        return control_shot(link, body.get('action'))

    def _shared_link(self, host):
        return machine_ws._LINK if machine_ws._LINK is not None and _same_host(host, self.server.default_gaggimate) else None

    def post_health_live(self, body):
        host = self._host(body)
        seconds = max(1.0, min(float(body.get('sample_seconds') or 8.0), 8.0))
        timeout = max(5.0, seconds + 2.0)
        link = self._shared_link(host)
        if link:
            return link.health_sample(sample_seconds=seconds, timeout=timeout)
        return fetch_machine_health(host, timeout=timeout, sample_seconds=seconds)

    def post_live_status(self, body):
        host = self._host(body)
        seconds = max(0.3, min(float(body.get('sample_seconds') or 1.5), 4.0))
        return self._live(host, seconds, max(3.0, seconds + 2.0))

    def _live(self, host, seconds, timeout, after=None):
        link = self._shared_link(host)
        if link:
            result = link.live_status(sample_seconds=seconds, timeout=timeout, after=after)
            if getattr(self.server, 'heatup', None):
                result['heatup'] = self.server.heatup.snapshot()
            return result
        return fetch_live_status(host, timeout=timeout, sample_seconds=seconds)

    def post_sync_profiles(self, body):
        return {'profiles': sync_profiles(self._host(body), self.server.profiles_dir)}
