"""Diagnose -> Update and backup (1.5.73): the GaggiMate's own over-the-air update, started from BenchMate.

The machine downloads its own releases from GitHub over HTTPS (channel `latest` or `nightly`, only a newer version; it has no upload of a
file) when it gets `req:ota-start` {cp: controller | display | both}; `req:ota-settings` reads the versions and, with {update: true, channel},
stores the channel on the machine. Everything goes over the one shared link (machine_ws.MachineLink), never a second websocket.

Reading is free. The two writes need the page's `confirm`: the channel switch, and the update, which is also refused while a process runs
(the firmware itself would start it mid-shot), while an update already runs, when nothing is behind, and when the machine backup made first
(machine_backup.create_backup, as Diagnose -> Update and backup) fails. The Telegram bot never calls this."""
from __future__ import annotations

import threading

from machine_backup import create_backup
from machine_control import MachineBusy, _process_running
from machine_ws import _ota_settings

CHANNELS = ('latest', 'nightly')
RUNNING_PHASES = (1, 2, 3)   # evt:ota-progress: 1 display fw, 2 display fs, 3 controller fw; 4 finished, 5 failed
_STARTING = threading.Lock()   # one update being prepared at a time: a second tab gets MachineBusy, never a second backup and start


def _ota(link):
    return _ota_settings(link.request({'tp': 'req:ota-settings'}, 'res:ota-settings', timeout=6))


def status(link):
    """{versions: {display, controller, latest}, behind: {display, controller}, channel, updating, progress: {phase, progress} | None}."""
    ota = _ota(link)
    latest = ota.get('latestVersion')
    return {
        'versions': {'display': ota.get('displayVersion'), 'controller': ota.get('controllerVersion'), 'latest': latest},
        # an answer without the newest version (older firmware) offers nothing
        'behind': {'display': bool(latest and ota.get('displayUpdateAvailable')), 'controller': bool(latest and ota.get('controllerUpdateAvailable'))},
        # only what the machine sent (a nightly after 1.10.0-20): uptime in seconds, the reason code of the last restart, the addresses
        'display_info': {k: ota[m] for k, m in (('uptime_s', 'displayUptime'), ('reset_reason', 'displayResetReason'), ('ip', 'displayIPAddress'), ('ap', 'displayAPAddress')) if ota.get(m) not in (None, '')},
        'channel': ota.get('channel'),
        'updating': bool(ota.get('updating')),
        'progress': getattr(link, 'ota_progress', None),
    }


def set_channel(link, channel, confirm):
    """Switch the machine's update channel (a write: only with `confirm`); the same channel again writes nothing. Returns the status."""
    if channel not in CHANNELS:
        raise ValueError(f'the channel is one of {", ".join(CHANNELS)}')
    if confirm is not True:
        raise ValueError('switching the channel writes to the GaggiMate: confirm it first')
    if status(link)['channel'] != channel:
        link.request({'tp': 'req:ota-settings', 'update': True, 'channel': channel}, 'res:ota-settings', timeout=10)
    return status(link)


def start_update(link, host, data_dir, archive_dir, confirm, backup=None):
    """Start the machine's update of what is behind: a machine backup first, then `req:ota-start`. Returns {component, latest, backup}."""
    if confirm is not True:
        raise ValueError('a firmware update writes to the GaggiMate: confirm it first')
    if not _STARTING.acquire(blocking=False):
        raise MachineBusy('an update is already being started')
    try:
        return _start_update(link, host, data_dir, archive_dir, backup)
    finally:
        _STARTING.release()


def _idle(link):
    live = link.live_status(sample_seconds=0.3, timeout=3)
    if not live.get('connected'):
        raise RuntimeError('no live status from GaggiMate')
    if _process_running(live['status']):
        raise MachineBusy('something is running on the machine; wait until it has finished')


def _start_update(link, host, data_dir, archive_dir, backup):
    s = status(link)
    if s['updating'] or (s['progress'] or {}).get('phase') in RUNNING_PHASES:
        raise MachineBusy('an update is already running on the GaggiMate')
    behind = s['behind']
    if not (behind['display'] or behind['controller']):
        raise ValueError('the GaggiMate is up to date: nothing to update')
    _idle(link)
    made = (backup or create_backup)(host, data_dir, archive_dir)   # raises when the machine does not answer: then nothing is started
    _idle(link)   # the backup takes a while: a shot started meanwhile must not be cut by the restart
    component = 'both' if behind['display'] and behind['controller'] else 'display' if behind['display'] else 'controller'
    with link.cond:
        link.ota_progress = None   # this run's progress only
    link.send_raw({'tp': 'req:ota-start', 'cp': component})
    return {'component': component, 'latest': s['versions']['latest'], 'backup': (made or {}).get('name')}
