"""Commands to the machine, each only after a confirmed user action: profiles (send, edit, delete, select, sync), modes, Start shot / Stop, backflush (guide, run, watch), cleaning status, reachability."""
from __future__ import annotations

import hashlib
import json
import socket
import time
from pathlib import Path
from urllib.parse import urlparse

import machine_settings
import net_guard
import profile_versions
from common import NotFound, _atomic_write, write_json, base_url, iso, looks_unreachable, unreachable_message, utc_now
from machine_ws import _same_host, _ws_request
from profile_cache import BACKFLUSH_PROFILE_ID, is_backflush_profile
from shot_list import shot_list_rows

# the machine's warnings (`warn[].k`) in its own words (firmware, WarningManager.cpp; web/util.js has the same list): `scaleConnected` means that the scale is NOT connected
MACHINE_WARNINGS = {'water': 'Water tank low', 'flush': 'Flush recommended', 'switch': 'Steam switch is on', 'scaleConnected': 'Scale not connected',
                    'scaleBattery': 'Scale battery low', 'temperature': 'Temperature not stable', 'backflush': 'Backflush due', 'descaling': 'Descaling due'}


def _warning_words(warnings):
    return ', '.join(MACHINE_WARNINGS.get(w.get('k'), str(w.get('k'))) for w in warnings)


def fetch_machine_profiles(host, timeout=8):
    """Fetch the complete profile list through GaggiMate's documented /ws API."""
    msg = _ws_request(host, {'tp': 'req:profiles:list'}, 'res:profiles:list', timeout=timeout)
    profiles = msg.get('profiles') or []
    if not isinstance(profiles, list):
        raise RuntimeError('GaggiMate profile response has invalid profiles payload')
    return profiles


def _validate_profile_for_machine(profile):
    if not isinstance(profile, dict):
        raise ValueError('profile is required')
    label = profile.get('label')
    if not isinstance(label, str) or not label.strip():
        raise ValueError('profile label is required')
    # GaggiMate's req:profiles:save ignores a failed parse and would store an empty profile.
    if not isinstance(profile.get('type'), str) or not profile['type'].strip():
        raise ValueError('profile type is required (e.g. "pro")')
    phases = profile.get('phases')
    if not isinstance(phases, list) or not phases or not all(isinstance(p, dict) for p in phases):
        raise ValueError('profile must contain at least one phase')
    temperature = profile.get('temperature')
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 60 <= temperature <= 110:
        raise ValueError('profile temperature must be a number between 60 and 110 C')
    # The rest follows the firmware's parser (src/display/models/profile.h, schema/profile.json): what it would silently
    # turn into something else (an unknown operator becomes lte, a float pump an empty object, a typo a flow pump) is refused here.
    if profile['type'] not in ('standard', 'pro'):
        raise ValueError('profile type must be "standard" or "pro"')
    dose = profile.get('dose')
    if dose is not None and (_not_number(dose) or not (dose == 0 or 1 <= dose <= 100)):
        raise ValueError('profile dose must be 0 (none) or 1-100 g')
    for number, phase in enumerate(phases, 1):
        _validate_phase(phase, f'phase {number}')


def _not_number(value):
    return isinstance(value, bool) or not isinstance(value, (int, float)) or value != value


def _validate_phase(phase, where):
    if phase.get('valve') not in (0, 1) or isinstance(phase.get('valve'), bool):
        raise ValueError(f'{where}: valve must be 0 or 1')   # (missing: the firmware reads 0, a closed valve)
    if phase.get('phase', 'brew') not in ('preinfusion', 'brew'):
        raise ValueError(f'{where}: phase must be "preinfusion" or "brew"')   # (anything else becomes brew)
    duration = phase.get('duration')
    if _not_number(duration) or not 0 < duration <= 300:
        raise ValueError(f'{where}: duration must be a number above 0 and at most 300 s')   # (300 s: the firmware's cap per phase)
    phase_temperature = phase.get('temperature', 0)
    if _not_number(phase_temperature) or not 0 <= phase_temperature <= 160:
        raise ValueError(f'{where}: temperature must be 0 (the profile\'s) or at most 160 C')
    pump = phase.get('pump')
    if isinstance(pump, bool) or isinstance(pump, float):
        raise ValueError(f'{where}: a pump written as a decimal (100.0) is read as an empty object; send a whole number 0-100 or an object')
    if isinstance(pump, int):
        if not 0 <= pump <= 100:
            raise ValueError(f'{where}: pump power must be 0-100')
    elif isinstance(pump, dict):
        if pump.get('target') not in ('pressure', 'flow'):
            raise ValueError(f'{where}: pump target must be "pressure" or "flow" (anything else becomes flow)')
        for key, top in (('pressure', 12), ('flow', 15)):   # -1 = hold the value measured at the phase's start
            value = pump.get(key)
            if _not_number(value) or not (value == -1 or 0 <= value <= top):
                raise ValueError(f'{where}: pump {key} must be -1 or 0-{top}')
    else:
        raise ValueError(f'{where}: pump must be a whole number 0-100 or {{target, pressure, flow}}')
    transition = phase.get('transition')
    if transition is not None:
        if not isinstance(transition, dict) or transition.get('type', 'instant') not in ('instant', 'linear', 'ease-in', 'ease-out', 'ease-in-out'):
            raise ValueError(f'{where}: transition type must be instant, linear, ease-in, ease-out or ease-in-out')
        if _not_number(transition.get('duration', 0)) or transition.get('duration', 0) < 0 or not isinstance(transition.get('adaptive', False), bool):
            raise ValueError(f'{where}: transition needs a duration of 0 or more and adaptive true or false')
    targets = phase.get('targets', [])
    if not isinstance(targets, list):
        raise ValueError(f'{where}: targets must be a list')
    for target in targets:
        if not isinstance(target, dict) or target.get('type') not in ('volumetric', 'ratio', 'pressure', 'flow', 'pumped'):
            raise ValueError(f'{where}: a stop condition type must be volumetric, ratio, pressure, flow or pumped (anything else is dropped)')
        if target.get('operator', 'gte') not in ('gte', 'lte'):
            raise ValueError(f'{where}: a stop condition operator must be "gte" or "lte" (anything else is read as lte)')
        if _not_number(target.get('value')) or target['value'] < 0:
            raise ValueError(f'{where}: a stop condition needs a value of 0 or more')


def send_profile_to_machine(host, profile, overwrite_id=None, timeout=8, edit_id=None):
    """Write a generated profile onto the physical GaggiMate via `req:profiles:save`.

    Only reached from an explicit, confirmed user action in generator.html. If a machine profile with the
    same label already exists and `overwrite_id` isn't given, nothing is written and a
    `conflict` result carrying the existing id is returned so the UI can ask first.
    A new profile is sent without an `id` so the firmware assigns its own short id.
    `edit_id` saves an edited machine profile under its own id (the label may change, but not to
    another profile's label; the built-in flush/descale are refused). Selected and favourite are machine
    settings, not profile fields, so they stay as they were.
    """
    _validate_profile_for_machine(profile)
    label = profile['label'].strip()
    if edit_id is not None and (not isinstance(edit_id, str) or not edit_id.strip()):
        raise ValueError('edit_id must be a machine profile id')
    if edit_id in SYSTEM_PROFILE_IDS:
        raise ValueError(f'"{edit_id}" is a built-in GaggiMate system profile and is not edited here')
    machine = [p for p in fetch_machine_profiles(host, timeout=timeout) if isinstance(p, dict)]
    existing = [p for p in machine if str(p.get('label', '')).strip() == label]
    # Machine-state flags from an exported GaggiMate profile are never written back.
    out = {k: v for k, v in profile.items() if k not in ('id', 'selected', 'favorite')}
    if edit_id:
        if not any(p.get('id') == edit_id for p in machine):
            raise NotFound(f'profile {edit_id} is no longer on the GaggiMate')
        other = next((p for p in existing if p.get('id') != edit_id), None)
        if other:
            return {'ok': False, 'conflict': True, 'label': label, 'existing_id': other.get('id'), 'edit': True}
        out['id'] = edit_id
    elif overwrite_id:
        if not any(p.get('id') == overwrite_id for p in existing):
            raise ValueError('overwrite_id does not match a machine profile with the same label')
        out['id'] = overwrite_id
    elif existing:
        return {'ok': False, 'conflict': True, 'label': label, 'existing_id': existing[0].get('id')}
    msg = _ws_request(host, {'tp': 'req:profiles:save', 'profile': out}, 'res:profiles:save', timeout=timeout)
    saved = msg.get('profile') if isinstance(msg.get('profile'), dict) else {}
    return {'ok': True, 'id': saved.get('id') or out.get('id'), 'label': label, 'overwritten': bool(overwrite_id or edit_id),
            'edited': bool(edit_id), 'host': base_url(host).rstrip('/')}


def _profile_file_name(profile, index):
    raw_id = str(profile.get('id') or '').strip()
    if raw_id:
        safe = ''.join(c for c in raw_id if c.isalnum() or c in ('-', '_', '.'))[:80]
        if safe:
            return f'machine-{safe}.json'
    raw = json.dumps(profile, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    digest = hashlib.sha1(raw).hexdigest()[:16]
    return f'machine-{index:03d}-{digest}.json'


def sync_profiles(host, profiles_dir, via='sync'):
    profiles_dir.mkdir(parents=True, exist_ok=True)
    profiles = fetch_machine_profiles(host)
    versions_error = None
    try:  # every content the profiles have had, kept before the cache is rewritten (a failed fetch above changes nothing)
        profile_versions.record(profiles_dir, profiles, utc_now(), via=via)
    except OSError as err:
        versions_error = str(err) or type(err).__name__
    rows = []
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            continue
        file_name = _profile_file_name(profile, index)
        write_json(profiles_dir / file_name, profile)
        rows.append({'file': file_name, 'id': profile.get('id'), 'label': profile.get('label', file_name), 'description': profile.get('description', '')})
    manifest = {
        'source': {'gaggimate': base_url(host).rstrip('/'), 'transport': 'websocket', 'endpoint': '/ws', 'request': 'req:profiles:list', 'downloaded_at_utc': utc_now()},
        'count': len(rows),
        'profiles': rows,
    }
    write_json(profiles_dir / 'machine-profiles.json', manifest)
    keep = {r['file'] for r in rows} | {'machine-profiles.json'}
    for old in profiles_dir.glob('machine-*.json'):   # only now: a reader never sees an empty cache
        if old.name not in keep:
            old.unlink(missing_ok=True)
    result = {'count': len(rows), 'host': base_url(host).rstrip('/'), 'transport': 'websocket'}
    if versions_error:
        result['versions_error'] = versions_error
    return result


# Built-in utility profiles the firmware re-creates and refuses to delete (ProfileManager.h).
SYSTEM_PROFILE_IDS = ('flush', 'descale')


def delete_machine_profile(host, profile_id, timeout=8):
    """Delete one profile from the physical GaggiMate via `req:profiles:delete`.

    Only reached from an explicit, confirmed user action in generator.html. The id must
    exist in the machine's current list, and the profile the machine reports as
    `selected` is refused, so the active brew profile can't be removed from under it.
    """
    profile_id = str(profile_id or '').strip()
    if not profile_id:
        raise ValueError('profile id is required')
    if profile_id in SYSTEM_PROFILE_IDS:
        raise ValueError(f'"{profile_id}" is a built-in GaggiMate system profile and cannot be deleted')
    match = next((p for p in fetch_machine_profiles(host, timeout=timeout)
                  if isinstance(p, dict) and p.get('id') == profile_id), None)
    if match is None:
        raise FileNotFoundError(f'profile {profile_id} not found on GaggiMate')
    if match.get('selected'):
        raise ValueError('this profile is currently selected on the GaggiMate; select another profile first')
    _ws_request(host, {'tp': 'req:profiles:delete', 'id': profile_id}, 'res:profiles:delete', timeout=timeout)
    return {'ok': True, 'id': profile_id, 'label': match.get('label', ''), 'host': base_url(host).rstrip('/')}


def select_machine_profile(host, profile_id, timeout=8):
    """Make a profile the active one on the physical GaggiMate (`req:profiles:select`).

    Only reached from the explicit, confirmed "Select on GaggiMate" action on the Diagnose page.
    It never starts a brew. The id must be in the machine's current profile list.
    """
    profile_id = str(profile_id or '').strip()
    if not profile_id:
        raise ValueError('profile id is required')
    match = next((p for p in fetch_machine_profiles(host, timeout=timeout)
                  if isinstance(p, dict) and p.get('id') == profile_id), None)
    if match is None:
        raise FileNotFoundError(f'profile {profile_id} not found on GaggiMate')
    _ws_request(host, {'tp': 'req:profiles:select', 'id': profile_id}, 'res:profiles:select', timeout=timeout)
    return {'ok': True, 'id': profile_id, 'label': match.get('label', ''), 'host': base_url(host).rstrip('/')}


# The machine's modes (firmware constants.h MODE_*). Grind (4) is left out: it only does something
# with a grinder on the alt relay.
MACHINE_MODES = {0: 'Standby', 1: 'Brew', 2: 'Steam', 3: 'Water'}


def _wait_status(link, done, timeout):
    """Wait until done(merged status) is true or the timeout passes; the merged status at the end."""
    deadline = time.monotonic() + timeout
    with link.cond:
        while not done(link.status) and link.sock is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            link.cond.wait(left)
        link.last_used = time.monotonic()
        return dict(link.status)


def _process_running(status):
    process = status.get('process') if isinstance(status.get('process'), dict) else {}
    return bool(process.get('a'))


def control_shot(link, action, timeout=5.0):
    """Start a shot (`req:process:activate`) or stop the running process (`req:process:deactivate`).

    Only reached from the Diagnose page's Start shot button, after the user confirms (Stop needs no
    confirmation: stopping is always the safe direction). A shot starts only in Brew mode, with the
    machine ready and idle, and with the profile selected on the machine. The firmware turns a start
    into a confirmation on its own screen when an error-level warning is active (low water…), so such a
    start is refused here instead. The firmware sends no answer: the result is read from evt:status.
    """
    if action not in ('start', 'stop'):
        raise ValueError("action must be 'start' or 'stop'")
    live = link.live_status(sample_seconds=0.3, timeout=3)
    if not live['connected']:
        raise RuntimeError('no live status from GaggiMate')
    status = live['status']
    if action == 'stop':
        if _process_running(status):
            link._send({'tp': 'req:process:deactivate'})
            status = _wait_status(link, lambda st: not _process_running(st), timeout)
        return {'ok': not _process_running(status), 'running': _process_running(status)}
    if status.get('m') != 1:
        raise MachineBusy('switch the machine to Brew first')
    if status.get('puid') == 'manual':  # the firmware silently ignores a remote start of its Manual Shot
        raise MachineBusy('Manual Shot is selected: it starts only on the machine')
    if _process_running(status):
        raise MachineBusy('something is already running on the machine')
    system = status.get('sys') if isinstance(status.get('sys'), dict) else {}
    if system.get('s') not in (None, 'ready'):
        raise MachineBusy(f"the machine is not ready ({system.get('s')})")
    errors = [w for w in status.get('warn') or [] if isinstance(w, dict) and w.get('a') and int(w.get('l') or 0) >= 2]
    if errors:
        raise MachineBusy(f'the machine reports: {_warning_words(errors)}. Fix it on the machine first')
    link._send({'tp': 'req:process:activate', 'ignoreWarnings': False})
    status = _wait_status(link, _process_running, timeout)
    return {'ok': _process_running(status), 'running': _process_running(status), 'profile': status.get('p')}


def backflush_profiles(link, timeout=5.0):
    """The machine's backflush profiles for the Diagnose picker: [{id, label, utility, selected}], 'flush' first."""
    profiles = link.request({'tp': 'req:profiles:list'}, 'res:profiles:list', timeout=timeout).get('profiles') or []
    rows = [{'id': x.get('id'), 'label': x.get('label') or x.get('id'), 'utility': bool(x.get('utility')), 'selected': bool(x.get('selected'))}
            for x in profiles if is_backflush_profile(x) and x.get('id')]
    return sorted(rows, key=lambda r: (r['id'] != BACKFLUSH_PROFILE_ID, str(r['label']).lower()))


# Diagnose -> Cleaning: a cycle of pressurising and releasing, edited there by four values (saved in
# data/backflush-profile.json) and written over the built-in backflush profile. The default is 5 x (5 s + 10 s).
BACKFLUSH_GUIDE_FILE = 'backflush-profile.json'
BACKFLUSH_GUIDE_DEFAULTS = {'pressurize_s': 5, 'depressurize_s': 10, 'cycles': 5, 'temperature': 93}
BACKFLUSH_GUIDE_LIMITS = {'pressurize_s': (1, 30), 'depressurize_s': (1, 60), 'cycles': (1, 10), 'temperature': (80, 100)}


def validate_backflush_params(params):
    """The guide's four values as numbers within BACKFLUSH_GUIDE_LIMITS (cycles a whole number); ValueError otherwise."""
    if not isinstance(params, dict):
        raise ValueError('params must be an object')
    out = {}
    for key, (lo, hi) in BACKFLUSH_GUIDE_LIMITS.items():
        v = params.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            raise ValueError(f'{key} must be a number')
        if key == 'cycles' and int(v) != v:
            raise ValueError('cycles must be a whole number')
        if not lo <= v <= hi:
            raise ValueError(f'{key} must be between {lo} and {hi}')
        out[key] = int(v) if int(v) == v else round(float(v), 1)
    return out


def load_backflush_params(data_dir):
    """The saved guide values (data/backflush-profile.json), else the defaults; an unreadable file reads as none."""
    path = Path(data_dir) / BACKFLUSH_GUIDE_FILE
    try:
        return validate_backflush_params(json.loads(path.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return dict(BACKFLUSH_GUIDE_DEFAULTS)


def save_backflush_params(data_dir, params):
    """Save the guide values here (nothing is sent to the machine); None goes back to the defaults."""
    path = Path(data_dir) / BACKFLUSH_GUIDE_FILE
    if params is None:
        path.unlink(missing_ok=True)
        return dict(BACKFLUSH_GUIDE_DEFAULTS)
    clean = validate_backflush_params(params)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, clean, ensure_ascii=True)
    return clean


def build_backflush_profile(params):
    """The machine profile for the guide values: `cycles` x (Pressurize: pump 100 %, valve closed;
    Depressurize: pump off, valve open), the same shape as the firmware's own backflush profile."""
    params = validate_backflush_params(params)

    def phase(name, valve, seconds, pump):
        return {'name': name, 'phase': 'brew', 'valve': valve, 'duration': seconds, 'temperature': 0,
                'transition': {'type': 'instant', 'duration': 0, 'adaptive': False}, 'pump': pump}

    phases = []
    for _ in range(params['cycles']):
        phases += [phase('Pressurize', 1, params['pressurize_s'], 100), phase('Depressurize', 0, params['depressurize_s'], 0)]
    return {'label': '[Utility] Backflush', 'type': 'standard', 'description': '', 'temperature': params['temperature'],
            'utility': True, 'phases': phases}


def backflush_guide(data_dir):
    """GET /api/backflush/guide: the saved values, whether they are the defaults, the limits and the profile they make."""
    params = load_backflush_params(data_dir)
    return {'params': params, 'defaults': dict(BACKFLUSH_GUIDE_DEFAULTS), 'is_default': params == BACKFLUSH_GUIDE_DEFAULTS,
            'limits': {k: list(v) for k, v in BACKFLUSH_GUIDE_LIMITS.items()}, 'profile': build_backflush_profile(params)}


def install_backflush_profile(link, profile, timeout=8.0):
    """Write the guide's backflush profile over the machine's built-in one (id 'flush').

    Only reached from the explicit, confirmed *Write to GaggiMate* of Diagnose -> Cleaning. The one
    exception to the system profiles being left alone (SYSTEM_PROFILE_IDS): the profile is always built
    here from the saved guide values (`build_backflush_profile`), never taken from a request body. Saved
    under 'flush', the machine's own backflush start, its cleaning reminder and *Run backflush* all run
    this cycle, and there is no second profile of the same name. The firmware refuses to delete 'flush',
    so going back means writing the default values again. Refused while anything runs (the running
    profile would change under it).
    """
    _validate_profile_for_machine(profile)
    live = link.live_status(sample_seconds=0.3, timeout=3)
    if not live['connected']:
        raise RuntimeError('no live status from GaggiMate')
    if _process_running(live['status']):
        raise MachineBusy('something is running on the machine; wait until it has finished')
    profiles = link.request({'tp': 'req:profiles:list'}, 'res:profiles:list', timeout=timeout).get('profiles') or []
    before = next((x for x in profiles if isinstance(x, dict) and x.get('id') == BACKFLUSH_PROFILE_ID), None)
    out = {k: v for k, v in profile.items() if k not in ('id', 'selected', 'favorite')}
    out.update(id=BACKFLUSH_PROFILE_ID, utility=True)
    msg = link.request({'tp': 'req:profiles:save', 'profile': out}, 'res:profiles:save', timeout=timeout)
    if msg.get('error'):
        raise RuntimeError(f"GaggiMate profile API error: {msg['error']}")
    saved = msg.get('profile') if isinstance(msg.get('profile'), dict) else {}
    return {'ok': True, 'id': saved.get('id') or BACKFLUSH_PROFILE_ID, 'label': out['label'],
            'replaced': before.get('label') if before else None}


def start_backflush(link, timeout=5.0, legacy=False, on_finished=None, profile_id=None):
    """Run the machine's backflush program.

    Only reached from the Diagnose page's *Run backflush* button, after the user confirms (blind basket
    and detergent in place). Firmware with the cleaning schedule gets `req:cleaning:backflush:start`: it
    selects its built-in backflush profile, switches to Brew and starts it, and records a finished run
    itself. Without it (`legacy`, e.g. the v1.9.0 release) the same steps are sent one by one:
    `req:profiles:select` of a backflush profile (`profile_id`, one of `backflush_profiles`; without it 'flush',
    or the only one there is), `req:change-mode` Brew, `req:process:activate`; that firmware records nothing (utility runs are not in the shot history), so a
    `BackflushWatch` on the link calls `on_finished()` when the run reached its end. Refused while
    anything runs, when the machine is not ready, or with an error-level warning other than the
    backflush reminder (the firmware would ask on its own screen). The profile selected before is
    returned, so the page can offer to select it again: the backflush profile stays selected; `seconds`
    is the backflush profile's planned length (None when unknown), for the page's countdown.
    """
    live = link.live_status(sample_seconds=0.3, timeout=3)
    if not live['connected']:
        raise RuntimeError('no live status from GaggiMate')
    status = live['status']
    if _process_running(status):
        raise MachineBusy('something is running on the machine; wait until it has finished')
    system = status.get('sys') if isinstance(status.get('sys'), dict) else {}
    if system.get('s') not in (None, 'ready'):
        raise MachineBusy(f"the machine is not ready ({system.get('s')})")
    errors = [w for w in status.get('warn') or []
              if isinstance(w, dict) and w.get('a') and int(w.get('l') or 0) >= 2 and w.get('k') != 'backflush']
    if errors:
        raise MachineBusy(f'the machine reports: {_warning_words(errors)}. Fix it on the machine first')
    profiles = link.request({'tp': 'req:profiles:list'}, 'res:profiles:list', timeout=timeout).get('profiles') or []
    selected = next((x for x in profiles if isinstance(x, dict) and x.get('selected')), None)
    previous = ({'id': selected.get('id'), 'label': selected.get('label')}
                if selected and not is_backflush_profile(selected) else None)
    if legacy:
        candidates = [x for x in profiles if is_backflush_profile(x) and x.get('id')]
        if profile_id is not None:
            flush = next((x for x in candidates if x.get('id') == profile_id), None)
            if flush is None:
                raise ValueError('that is not a backflush profile on the GaggiMate (its name must contain "Backflush")')
        else:
            flush = next((x for x in candidates if x.get('id') == BACKFLUSH_PROFILE_ID), None) or (candidates[0] if len(candidates) == 1 else None)
            if flush is None:
                raise MachineBusy('choose the backflush profile to run' if candidates
                                  else 'there is no backflush profile on the GaggiMate (a profile with "Backflush" in its name)')
        link.request({'tp': 'req:profiles:select', 'id': flush['id']}, 'res:profiles:select', timeout=timeout)
        if status.get('m') != 1:
            link._send({'tp': 'req:change-mode', 'mode': 1})
            if _wait_status(link, lambda st: st.get('m') == 1, timeout).get('m') != 1:
                raise MachineBusy('the GaggiMate did not switch to Brew')
        seconds = _profile_seconds(link, flush, timeout)
        watch = BackflushWatch(link, seconds, on_finished)
        with link.cond:
            link.listeners.append(watch)
        link._send({'tp': 'req:process:activate', 'ignoreWarnings': False})
    else:
        builtin = next((x for x in profiles if isinstance(x, dict) and x.get('id') == BACKFLUSH_PROFILE_ID), None)
        try:  # only for the page's countdown: an unreadable length is no reason not to start
            seconds = _profile_seconds(link, builtin, timeout) if builtin else None
        except RuntimeError:
            seconds = None
        msg = link.request({'tp': 'req:cleaning:backflush:start'}, 'res:cleaning:backflush:start', timeout=timeout)
        if not msg.get('success'):
            raise MachineBusy('the GaggiMate did not start the backflush (is something running?)')
    status = _wait_status(link, _process_running, timeout)
    if legacy and not _process_running(status):
        watch.stop()
    return {'ok': _process_running(status), 'running': _process_running(status), 'previous_profile': previous,
            'profile': {'id': flush['id'], 'label': flush.get('label')} if legacy else None, 'seconds': seconds or None}


def _profile_seconds(link, profile, timeout):
    """Planned length of a profile in seconds (the list may leave the phases out: then it is loaded)."""
    phases = profile.get('phases')
    if not isinstance(phases, list):
        loaded = link.request({'tp': 'req:profiles:load', 'id': profile.get('id')}, 'res:profiles:load', timeout=timeout)
        phases = (loaded.get('profile') or {}).get('phases') or []
    return sum(float(ph.get('duration') or 0) for ph in phases if isinstance(ph, dict))


class BackflushWatch:
    """A link listener (it keeps the link open) for one backflush started on firmware that records nothing.

    The firmware clears a finished utility run at once, exactly like a stopped one, so the run counts as
    finished when its elapsed time (`process.e`) came within END_SLACK_S of the profile's length. A backflush
    profile that is not a utility one runs as a shot and stays in the status when it ends: its phase label
    then says "Finished" (a stopped one keeps its phase name). It removes itself when the run ends, or after
    the profile's length plus MAX_EXTRA_S.
    """

    END_SLACK_S = 2.5
    MAX_EXTRA_S = 120.0

    def __init__(self, link, planned_s, on_finished):
        self.link, self.planned_s, self.on_finished = link, planned_s, on_finished
        self.seen_ms, self.started, self.done = 0, False, False
        self.deadline = time.monotonic() + planned_s + self.MAX_EXTRA_S

    def stop(self):
        self.done = True
        with self.link.cond:
            if self in self.link.listeners:
                self.link.listeners.remove(self)

    def __call__(self, msg):
        if self.done or msg.get('tp') != 'evt:status':
            return
        if time.monotonic() > self.deadline:
            self.stop()
            return
        process = msg.get('process') if isinstance(msg.get('process'), dict) else None
        if process and process.get('a'):
            self.started = True
            self.seen_ms = max(self.seen_ms, int(process.get('e') or 0))
        elif self.started and 'process' in msg:
            self.stop()
            reached = self.planned_s > 0 and self.seen_ms >= (self.planned_s - self.END_SLACK_S) * 1000
            if (reached or (process or {}).get('l') == 'Finished') and self.on_finished:
                try:
                    self.on_finished()
                except Exception as e:
                    print(f'[backflush] could not record the backflush: {e}', flush=True)


def record_backflush(path, when=None):
    """Remember a finished backflush here (firmware that records none itself): data/cleaning.json."""
    path = Path(path)
    data = _cleaning_record(path)
    data['backflush'] = {'last_utc': when or utc_now(), 'source': 'benchmate'}
    _atomic_write(path, json.dumps(data, indent=2).encode('utf-8'))
    return data['backflush']


def _cleaning_record(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def cleaning_status(host, shots_dir, notes_dir, record_file=None):
    """When the machine was last backflushed (and descaled), for the Diagnose page. Read only.

    Firmware with the cleaning schedule (1.9.0) keeps the dates and the shots since in its settings
    (GET /api/settings; only these fields are taken, nothing else of the machine's settings is passed
    on). Older firmware has none of them: then the newest synced shot of the backflush profile (id
    'flush') is the last backflush, and the shots after it are counted.
    """
    out = {'host': base_url(host).rstrip('/'), 'source': None, 'backflush': None, 'descaling': None, 'machine_error': None}
    data = None
    try:
        data = machine_settings.read(host)
    except Exception as e:
        out['machine_error'] = unreachable_message(host) if looks_unreachable(e) else str(e)
    if isinstance(data, dict) and 'lastBackflushTime' in data:
        now = time.time()

        def item(last_key, since_key, days, shots):
            last = int(data.get(last_key) or 0)
            since = int(data.get(since_key) or 0)
            due = bool((shots > 0 and since >= shots) or (days > 0 and last > 0 and now - last >= days * 86400))
            return {'last_utc': iso(last) if last >= 1_700_000_000 else None, 'shots_since': since,
                    'interval_days': days or None, 'interval_shots': shots or None, 'due': due}

        out['source'] = 'machine'
        out['backflush'] = item('lastBackflushTime', 'shotsSinceBackflush', int(data.get('backflushIntervalDays') or 0),
                                int(data.get('backflushIntervalShots') or 0))
        out['descaling'] = item('lastDescalingTime', 'shotsSinceDescaling', int(data.get('descalingIntervalWeeks') or 0) * 7,
                                int(data.get('descalingIntervalShots') or 0))
        return out
    rows = [r for r in shot_list_rows(shots_dir, notes_dir) if not r.get('deleted') and r.get('timestamp_iso_utc')]

    def is_flush(r):
        return r.get('profile_id') == BACKFLUSH_PROFILE_ID or 'backflush' in str(r.get('profile_name') or '').lower()

    flushes = sorted((r for r in rows if is_flush(r)), key=lambda r: r['timestamp_iso_utc'])
    last = flushes[-1]['timestamp_iso_utc'] if flushes else None
    # a backflush run from here (or marked done here): that firmware does not log utility runs
    recorded = _cleaning_record(record_file).get('backflush') if record_file else None
    recorded = recorded.get('last_utc') if isinstance(recorded, dict) else None
    if isinstance(recorded, str) and (last is None or recorded > last):
        last = recorded
    out['source'] = 'history'
    out['backflush'] = {'last_utc': last, 'shots_since': sum(1 for r in rows if not is_flush(r) and (last is None or r['timestamp_iso_utc'] > last)),
                        'interval_days': None, 'interval_shots': None, 'due': None, 'counted_shots': len(rows)}
    return out


MODE_NAMES = {**MACHINE_MODES, 4: 'Grind'}
_REACHABLE = {}  # host -> (monotonic time, reachable)


def machine_reachable(host, max_age=10.0):
    """A cheap check that the machine answers: a TCP connect to its web port (1.5 s), cached briefly."""
    now, hit = time.monotonic(), _REACHABLE.get(str(host))
    if hit and now - hit[0] < max_age:
        return hit[1]
    parsed = urlparse(base_url(host))
    try:
        net_guard.check(parsed.hostname)
        with socket.create_connection((parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)), timeout=1.5):
            ok = True
    except (OSError, ValueError):
        ok = False
    _REACHABLE[str(host)] = (now, ok)
    return ok


def machine_state(link, host):
    """For the top-bar lamp: reachable, and the mode when the shared link is open (no slot is taken)."""
    if link is not None and _same_host(host, link.host_fn()):
        with link.cond:
            if link.sock is not None and _same_host(link.host, host):  # not a link still open to an old address
                mode = link.status.get('m')
                return {'host': base_url(host).rstrip('/'), 'reachable': True, 'mode': mode,
                        'mode_label': MODE_NAMES.get(mode), 'source': 'link'}
    return {'host': base_url(host).rstrip('/'), 'reachable': machine_reachable(host), 'mode': None,
            'mode_label': None, 'source': 'tcp'}


class MachineBusy(Exception):
    """The machine can't take the command now: a process is running, or it isn't ready (409)."""


def change_machine_mode(link, mode, timeout=4.0):
    """Switch the GaggiMate's mode (`req:change-mode`) over the shared link.

    Only reached from the explicit, confirmed mode buttons on the Diagnose page. The firmware first
    stops and clears any running process: stopping steam, hot water or a flush is the normal way out of
    them, but a running shot is refused here. In Steam mode the firmware itself starts the steam
    process (the pump at a low flow, valve closed) once the boiler is near steam temperature, exactly
    as when steam is switched on at the machine. It ignores the request while the controller isn't
    ready and sends no answer: the result is read from the following evt:status frames.
    """
    if isinstance(mode, bool) or not isinstance(mode, int) or mode not in MACHINE_MODES:
        raise ValueError(f'mode must be one of {sorted(MACHINE_MODES)}')
    live = link.live_status(sample_seconds=0.3, timeout=3)
    if not live['connected']:
        raise RuntimeError('no live status from GaggiMate')
    status = live['status']
    process = status.get('process') if isinstance(status.get('process'), dict) else {}
    if process.get('a') and process.get('s') in ('brew', 'infusion') and process.get('u') != 1:
        raise MachineBusy('a shot is running on the machine; switching the mode would stop it')
    system = status.get('sys') if isinstance(status.get('sys'), dict) else {}
    if system.get('s') not in (None, 'ready'):
        raise MachineBusy(f"the machine is not ready ({system.get('s')})")
    previous = status.get('m')
    if previous != mode:
        link._send({'tp': 'req:change-mode', 'mode': mode})
        deadline = time.monotonic() + timeout
        with link.cond:
            while link.status.get('m') != mode and link.sock is not None:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                link.cond.wait(left)
            link.last_used = time.monotonic()
    with link.cond:
        reported = link.status.get('m')
    return {'ok': reported == mode, 'mode': mode, 'label': MACHINE_MODES[mode], 'previous': previous,
            'machine_mode': reported, 'host': base_url(link.host or link.host_fn()).rstrip('/')}
