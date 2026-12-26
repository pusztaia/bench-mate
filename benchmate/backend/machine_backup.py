"""Back up the GaggiMate's own data before a firmware upgrade, and put it back afterwards (1.5.28).

A firmware flash that erases the machine takes its profiles, its settings and its shot history with it. A backup is one ZIP in data/machine-backups/:

  manifest.json             what it holds, when, from which machine, the machine's next shot number
  settings.json             GET /api/settings (without the Wi-Fi, the access point, the machine's name and the Home Assistant password: never saved, never restored)
  profiles/<id>.json        every profile of the machine (req:profiles:list)
  machine-profiles/<id>.json  the imported machine profiles of firmware 1.10 (/api/machine-profiles), when the machine has them
  shots/*.slog, notes/*.json, index.bin, manifest.json   the shot archive BenchMate already keeps (it is copied, the machine is not asked for the shots again)

Making a backup only READS the machine. Putting one back WRITES to the machine, so it happens only from the confirmed Restore action of Diagnose -> Update and backup, item
by item as chosen there: profiles (req:profiles:save, the same path as the profile generator), settings (POST /api/settings, only the keys of the groups below), machine
profiles (POST /api/machine-profiles) and the note of a shot whose note on the machine is empty (req:history:notes:save). The shot logs themselves cannot be written
back (the machine has no upload); they stay in BenchMate's archive."""
from __future__ import annotations

import json
import re
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urljoin

import machine_settings
import netio
import shot_epoch
from common import APP_VERSION, NotFound, base_url, utc_now
from machine_control import SYSTEM_PROFILE_IDS, MachineBusy, _process_running, fetch_machine_profiles, send_profile_to_machine
from machine_notes import _ws_request
from shot_log import SHOT_HEADER_BASE, SHOT_LOG_MAGIC, parse_index

FORMAT = 1
BACKUP_DIR = 'machine-backups'
NAME_RE = re.compile(r'machine-backup-\d{8}-\d{6}(?:-\d+)?\.zip')   # used with fullmatch: $ would let a trailing newline through
MAX_BACKUPS = 10   # each one holds the whole shot archive: 50 of them filled the SSD

# Never in a backup file, never written back: the way into the machine's network and its integrations' passwords.
NEVER = ('wifiSsid', 'wifiPassword', 'apPassword', 'mdnsName', 'haPassword')

# What a restore can write back, in groups the owner chooses from. Everything else in settings.json is kept for reading only (the machine's hardware setup,
# counters such as the last backflush, the paired scale, the setup state): the machine's own setup wizard and its own bookkeeping own those.
GROUPS = (
    ('tuning', 'PID and pump', 'The temperature PID, the steam PID, the pump flow model and slip, the heater hand-over and the pump motor gains.',
     ('pid', 'steamPid', 'pumpModelCoeffs', 'pumpSlipCoeffs', 'heaterCoordinationEnabled', 'heaterHandoverMs', 'commutationGain', 'convergenceGain', 'integralGain', 'maxPumpPower',
      'minPumpPower')),  # minPumpPower: the nightly after v1.10.0; an older firmware ignores it
    ('calibration', 'Calibration', 'Temperature and pressure offsets, the pressure scaling, the scale factors, the tank distances and the hardware scale filter.',
     ('temperatureOffset', 'pressureOffset', 'pressureScaling', 'scaleFactor1', 'scaleFactor2', 'emptyTankDistance', 'fullTankDistance', 'hardwareScaleSampleRateSps',
      'hardwareScaleIdleAlpha', 'hardwareScaleActiveAlpha', 'preferredScaleSource')),
    ('brewing', 'Brewing and steam', 'Target temperatures, startup mode and profile, the brew and grind delay, steam pump, flush time, boiler fill, momentary buttons, smart dose.',
     ('targetSteamTemp', 'targetWaterTemp', 'defaultSteamMode', 'startupMode', 'startupProfile', 'brewDelay', 'grindDelay', 'delayAdjust', 'steamPumpPercentage',
      'steamPumpCutoff', 'flushDuration', 'momentaryButtons', 'boilerFillActive', 'startupFillTime', 'steamFillTime', 'smartDoseActive', 'smartDoseAutomagic',
      'smartDoseMode', 'smartDoseScale', 'manualDoseScale', 'dosingCupEnabled', 'portafilterEnabled', 'portafilterScale', 'buttonBehavior', 'altRelayFunction')),
    ('cleaning', 'Cleaning schedule and warnings', 'The backflush and descaling intervals and the warnings the machine shows.',
     ('backflushIntervalDays', 'backflushIntervalShots', 'descalingIntervalWeeks', 'descalingIntervalShots', 'warnWaterLevel', 'warnFlush', 'warnSteamSwitch',
      'warnScaleConnected', 'warnScaleBattery', 'warnTemperature', 'warnBackflush', 'warnDescaling')),
    ('display', 'Display and lights', 'Theme, clock, time zone, brightness, standby and the LED behaviour.',
     ('themeMode', 'statusDisplayMode', 'clock24hFormat', 'timezone', 'standbyTimeout', 'mainBrightness', 'standbyBrightness', 'standbyBrightnessTimeout',
      'systemLedFunction', 'baristaLedFunction', 'systemLedBrightness', 'systemLedMinBrightness', 'systemLedCycleTimeMs', 'baristaLedBrightness',
      'baristaLedMinBrightness', 'baristaLedCycleTimeMs', 'sunriseIdle', 'sunriseActive', 'sunriseFinished', 'sunriseError', 'sunriseExtBrightness')),
    ('integrations', 'Integrations', 'HomeKit, Home Assistant (without its password) and the grinder add-ons.',
     ('homekit', 'homeAssistant', 'haUser', 'haIP', 'haPort', 'haTopic', 'smartGrindActive', 'smartGrindIp', 'smartGrindMode', 'mahlkonigActive')),
)
GROUP_KEYS = {gid: keys for gid, _label, _desc, keys in GROUPS}
WRITABLE = {k for keys in GROUP_KEYS.values() for k in keys}
assert not WRITABLE & set(NEVER), 'a never-written key is in a group'


def groups_info():
    return [{'id': gid, 'label': label, 'description': desc, 'keys': list(keys)} for gid, label, desc, keys in GROUPS]


# -- the folder ------------------------------------------------------------------------------
def backups_dir(data_dir):
    return Path(data_dir) / BACKUP_DIR


def _age_key(name):
    """Sort key of a backup name: its time, then the number a same-second backup got (`-2`): the order of making them (plain name order would put `...183901-2.zip` before `...183901.zip`)."""
    m = re.match(r'^machine-backup-(\d{8}-\d{6})(?:-(\d+))?\.zip$', name)
    return (m.group(1), int(m.group(2) or 1)) if m else ('', 0)


def safe_path(data_dir, name):
    """The ZIP of a backup by its name; ValueError for a name this module did not make, NotFound for one that is gone."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ValueError('not a backup name')
    path = backups_dir(data_dir) / name
    if not path.is_file():
        raise NotFound(f'backup {name} not found')
    return path


def _read_zip_json(zf, member, default=None):
    try:
        return json.loads(zf.read(member).decode('utf-8'))
    except (KeyError, ValueError, UnicodeDecodeError):
        return default


def list_backups(data_dir):
    """The backups, newest first, each with its manifest facts."""
    rows = []
    folder = backups_dir(data_dir)
    for path in sorted(folder.glob('machine-backup-*.zip'), key=lambda p: _age_key(p.name), reverse=True) if folder.is_dir() else []:
        if not NAME_RE.fullmatch(path.name):
            continue
        try:
            with zipfile.ZipFile(path) as zf:
                manifest = _read_zip_json(zf, 'manifest.json', {})
        except (OSError, zipfile.BadZipFile):
            manifest = {'broken': True}
        rows.append({'name': path.name, 'size_bytes': path.stat().st_size, **{k: manifest.get(k) for k in ('created_at_utc', 'app_version', 'machine', 'counts', 'next_shot_id', 'warnings')},
                     'broken': bool(manifest.get('broken'))})
    return rows


def delete_backup(data_dir, name):
    safe_path(data_dir, name).unlink()
    return {'ok': True, 'name': name}


# -- reading the machine ---------------------------------------------------------------------
def clean_settings(data):
    return {k: v for k, v in (data or {}).items() if k not in NEVER}


def fetch_machine_profile_files(host):
    """The imported machine profiles (firmware 1.10): [{id, name, profile}]; [] when the machine does not have the endpoint."""
    base = base_url(host)
    try:
        listing = json.loads(netio.http_get(urljoin(base, 'api/machine-profiles'), timeout=8, retries=1, allow_404=True) or b'[]')
    except (RuntimeError, ValueError):
        return []
    out = []
    for item in listing if isinstance(listing, list) else []:
        if not isinstance(item, dict) or 'settingKeys' not in item or not item.get('id'):   # the built-in ones carry no settingKeys: the firmware has them itself
            continue
        try:
            full = json.loads(netio.http_get(urljoin(base, 'api/machine-profiles?id=' + quote(str(item['id']), safe='')), timeout=8, retries=1))
        except (RuntimeError, ValueError):
            continue
        if isinstance(full, dict):
            out.append({'id': str(item['id']), 'name': item.get('name') or str(item['id']), 'profile': full})
    return out


def machine_index(host):
    """(header facts, [entries]) of the machine's shot index: the next shot number and the shots it holds now."""
    return parse_index(netio.http_get(urljoin(base_url(host), 'api/history/index.bin'), timeout=15, retries=2))


def _safe_member(text):
    return ''.join(c for c in str(text) if c.isalnum() or c in '-_.')[:80] or 'x'


def _unique_name(folder, stamp):
    taken = [_age_key(p.name)[1] for p in folder.glob(f'machine-backup-{stamp}*.zip') if NAME_RE.fullmatch(p.name)]
    n = max(taken) + 1 if taken else 1   # above every number of this second: a new backup is never listed or pruned as the oldest
    return f'machine-backup-{stamp}.zip' if n == 1 else f'machine-backup-{stamp}-{n}.zip'


def create_backup(host, data_dir, archive_dir):
    """Read the machine and write one backup ZIP. Raises when the machine does not answer (nothing is written then)."""
    warnings = []
    settings = machine_settings.read(host, timeout=10, max_age=0)
    profiles = [p for p in fetch_machine_profiles(host) if isinstance(p, dict)]
    machine_profiles = fetch_machine_profile_files(host)
    try:
        header, entries = machine_index(host)
        next_id, machine_shots = header.get('next_id'), len([e for e in entries if not e.deleted])
    except (RuntimeError, OSError, ValueError) as err:
        next_id, machine_shots = None, None
        warnings.append(f'The machine\'s shot index could not be read ({err}).')
    folder = backups_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    name = _unique_name(folder, datetime.now(UTC).strftime('%Y%m%d-%H%M%S'))
    tmp = folder / (name + '.part')
    shots = notes = 0
    archive = Path(archive_dir) if archive_dir else None
    try:
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('settings.json', json.dumps(clean_settings(settings), ensure_ascii=False, indent=2))
            for p in profiles:
                zf.writestr(f'profiles/{_safe_member(p.get("id") or p.get("label"))}.json', json.dumps(p, ensure_ascii=False, indent=2))
            for mp in machine_profiles:
                zf.writestr(f'machine-profiles/{_safe_member(mp["id"])}.json', json.dumps(mp, ensure_ascii=False, indent=2))
            if archive is not None and archive.is_dir():
                for sub, pattern in (('shots', '*.slog'), ('notes', '*.json')):
                    for f in sorted((archive / sub).glob(pattern)) if (archive / sub).is_dir() else []:
                        zf.write(f, f'shots/{sub}/{f.name}')
                        shots += sub == 'shots'
                        notes += sub == 'notes'
                for extra in ('index.bin', 'manifest.json'):
                    if (archive / extra).is_file():
                        zf.write(archive / extra, f'shots/{extra}')
            else:
                warnings.append('BenchMate has no shot archive yet: sync the shots first (Shots -> Viewer -> Sync) to have them in the backup.')
            manifest = {
                'format': FORMAT, 'created_at_utc': utc_now(), 'app_version': APP_VERSION, 'machine': base_url(host).rstrip('/'),
                'next_shot_id': next_id, 'machine_shots': machine_shots, 'shot_offset': shot_epoch.offset(),
                'counts': {'profiles': len(profiles), 'machine_profiles': len(machine_profiles), 'settings': len(clean_settings(settings)), 'shots': shots, 'notes': notes},
                'never_saved': list(NEVER), 'warnings': warnings,
            }
            zf.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        tmp.replace(folder / name)
    finally:
        tmp.unlink(missing_ok=True)
    old = sorted(folder.glob('machine-backup-*.zip'), key=lambda p: _age_key(p.name))
    for path in old[:-MAX_BACKUPS]:
        path.unlink(missing_ok=True)
    return {'ok': True, 'name': name, 'size_bytes': (folder / name).stat().st_size, **manifest}


def read_backup(data_dir, name):
    """The backup's parts: manifest, settings (dict), profiles, machine_profiles and the archived notes by shot id."""
    path = safe_path(data_dir, name)
    with zipfile.ZipFile(path) as zf:
        manifest = _read_zip_json(zf, 'manifest.json', None)
        if not isinstance(manifest, dict) or manifest.get('format') != FORMAT:
            raise ValueError('this is not a BenchMate machine backup this version can read')
        parts = {'manifest': manifest, 'settings': _read_zip_json(zf, 'settings.json', {}), 'profiles': [], 'machine_profiles': [], 'notes': {}, 'started': {}}
        for member in zf.namelist():
            if member.startswith('profiles/') and member.endswith('.json'):
                p = _read_zip_json(zf, member)
                if isinstance(p, dict):
                    parts['profiles'].append(p)
            elif member.startswith('machine-profiles/') and member.endswith('.json'):
                p = _read_zip_json(zf, member)
                if isinstance(p, dict) and isinstance(p.get('profile'), dict):
                    parts['machine_profiles'].append(p)
            elif member.startswith('shots/shots/') and member.endswith('.slog') and member[len('shots/shots/'):-5].isdigit():
                with zf.open(member) as log:
                    parts['started'][int(member[len('shots/shots/'):-5])] = _log_start(log.read(SHOT_HEADER_BASE.size))
            elif member.startswith('shots/notes/') and member.endswith('.json') and member[len('shots/notes/'):-5].isdigit():
                note = _read_zip_json(zf, member)
                if isinstance(note, dict) and note:
                    parts['notes'][int(member[len('shots/notes/'):-5])] = note
    return parts


def _log_start(head):
    """The start time in a shot log's header, or None."""
    if len(head) < SHOT_HEADER_BASE.size:
        return None
    fields = SHOT_HEADER_BASE.unpack(head[:SHOT_HEADER_BASE.size])
    return fields[9] if fields[0] == SHOT_LOG_MAGIC else None


def _notes_on_machine(parts, entries):
    """The backup's notes whose shot is still on the machine: the same number AND the same start time (after a reset a number is another shot).
    The ids are BenchMate's of the backup's day: the machine's own is `id - shot_offset`."""
    then = int(parts['manifest'].get('shot_offset') or 0)
    started = {e.id: e.timestamp for e in entries if not e.deleted}
    return sorted(i for i in parts['notes'] if parts['started'].get(i) and started.get(i - then) == parts['started'][i])


# -- comparing a backup with the machine ------------------------------------------------------
def _profile_body(p):
    return json.dumps({k: v for k, v in p.items() if k not in ('id', 'selected', 'favorite')}, sort_keys=True, ensure_ascii=False)


def _norm(value):
    """A settings value as a comparable text (the machine answers numbers, booleans and strings; a backup and a form carry them as they are)."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return '' if value is None else str(value)


def plan_restore(host, data_dir, name):
    """What putting the backup back would change: reads the machine (and the backup), writes nothing."""
    parts = read_backup(data_dir, name)
    machine_settings_now = machine_settings.read(host, timeout=10, max_age=0)
    now_profiles = [p for p in fetch_machine_profiles(host) if isinstance(p, dict)]
    now_by_label = {str(p.get('label', '')).strip(): p for p in now_profiles}
    profiles = []
    for p in parts['profiles']:
        label = str(p.get('label', '')).strip()
        if p.get('id') in SYSTEM_PROFILE_IDS:
            continue   # the firmware re-creates its own flush and descale profiles
        current = now_by_label.get(label)
        status = 'new' if current is None else ('same' if _profile_body(current) == _profile_body(p) else 'different')
        profiles.append({'id': p.get('id'), 'label': label, 'status': status, 'existing_id': current.get('id') if current else None})
    saved = parts['settings'] if isinstance(parts['settings'], dict) else {}
    groups = []
    for gid, label, desc, keys in GROUPS:
        # a key the machine does not answer is a setting this firmware does not have (a newer firmware's backup): not a change
        changes = [{'key': k, 'backup': saved[k], 'now': machine_settings_now[k]} for k in keys
                   if k in saved and k in machine_settings_now and _norm(saved[k]) != _norm(machine_settings_now[k])]
        present = [k for k in keys if k in saved]
        groups.append({'id': gid, 'label': label, 'description': desc, 'in_backup': len(present), 'changes': changes})
    current_machine_profiles = {x['id']: x for x in fetch_machine_profile_files(host)}
    machine_profiles = []
    for mp in parts['machine_profiles']:
        cur = current_machine_profiles.get(mp['id'])
        machine_profiles.append({'id': mp['id'], 'name': mp.get('name') or mp['id'],
                                 'status': 'new' if cur is None else ('same' if json.dumps(cur['profile'], sort_keys=True) == json.dumps(mp['profile'], sort_keys=True) else 'different')})
    try:
        header, entries = machine_index(host)
        next_id = header.get('next_id')
    except (RuntimeError, OSError, ValueError):
        entries, next_id = [], None
    manifest = parts['manifest']
    on_machine = [e for e in entries if not e.deleted]
    notes = _notes_on_machine(parts, entries)
    return {'name': name, 'manifest': {k: manifest.get(k) for k in ('created_at_utc', 'app_version', 'machine', 'counts', 'next_shot_id', 'machine_shots', 'warnings')},
            'profiles': profiles, 'groups': groups, 'machine_profiles': machine_profiles,
            'notes': {'in_backup': len(parts['notes']), 'on_machine': len(notes), 'ids': notes},
            'shots': {'archived': (manifest.get('counts') or {}).get('shots', 0), 'machine_now': len(on_machine), 'machine_next_id': next_id, 'backup_next_id': manifest.get('next_shot_id')}}


# -- writing the machine (only from the confirmed Restore) ------------------------------------
def _form_value(value):
    return _norm(value)


def write_machine_settings(host, values, timeout=12):
    """POST the given settings (a dict of key -> value; only keys of the restore groups) to the machine; returns the machine's answer."""
    bad = [k for k in values if k not in WRITABLE]
    if bad:
        raise ValueError(f'not a restorable setting: {", ".join(sorted(bad))}')
    return netio.http_post_form(urljoin(base_url(host), 'api/settings'), {k: _form_value(v) for k, v in values.items()}, timeout=timeout)


def write_machine_profile(host, profile, replace, timeout=12):
    raw = json.dumps(profile, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > 3500:
        raise ValueError('the machine profile is too large for the machine to accept (3500 characters)')
    return netio.http_post_form(urljoin(base_url(host), 'api/machine-profiles'), {'profile': raw, 'replace': '1' if replace else '0'}, timeout=timeout)


def _note_is_empty(note):
    if isinstance(note, str):
        try:
            note = json.loads(note)
        except ValueError:
            return not note.strip()
    if not isinstance(note, dict):
        return True
    return not any(v not in (None, '', 0, [], {}) for k, v in note.items() if k != 'id')


def restore(host, data_dir, name, selection, link=None, pause_s=0.15):
    """Write the chosen parts of the backup to the machine. `selection`: {profiles: [ids], overwrite: [ids], groups: [ids], machine_profiles: [ids], notes: bool}.
    Returns {results: [{part, item, ok, message}]}; one item failing does not stop the others."""
    if link is not None and _process_running(getattr(link, 'status', None) or {}):
        raise MachineBusy('The machine is running a process: stop it first')
    parts = read_backup(data_dir, name)
    then = int(parts['manifest'].get('shot_offset') or 0)
    sel = selection if isinstance(selection, dict) else {}
    results = []

    def add(part, item, ok, message=''):
        results.append({'part': part, 'item': item, 'ok': bool(ok), 'message': message})

    by_id = {p.get('id'): p for p in parts['profiles']}
    overwrite = set(sel.get('overwrite') or [])
    for pid in sel.get('profiles') or []:
        p = by_id.get(pid)
        label = (p or {}).get('label') or str(pid)
        if p is None or pid in SYSTEM_PROFILE_IDS:
            add('profile', label, False, 'not in the backup, or a built-in profile')
            continue
        try:
            existing = next((m for m in fetch_machine_profiles(host) if isinstance(m, dict) and str(m.get('label', '')).strip() == label.strip()), None)
            res = send_profile_to_machine(host, p, overwrite_id=existing.get('id') if existing and pid in overwrite else None)
            if res.get('conflict'):
                add('profile', label, False, 'a profile with this name is already on the machine (it was left as it is)')
            else:
                add('profile', label, True, 'overwritten' if res.get('overwritten') else 'written')
        except Exception as err:  # noqa: BLE001  (one profile failing is reported, the rest go on)
            add('profile', label, False, str(err) or type(err).__name__)
        time.sleep(pause_s)
    saved = parts['settings'] if isinstance(parts['settings'], dict) else {}
    for gid in sel.get('groups') or []:
        keys = GROUP_KEYS.get(gid)
        if keys is None:
            add('settings', str(gid), False, 'unknown group')
            continue
        values = {k: saved[k] for k in keys if k in saved}
        label = next(g[1] for g in GROUPS if g[0] == gid)
        if not values:
            add('settings', label, False, 'nothing of this group in the backup')
            continue
        try:
            write_machine_settings(host, values)
            back = machine_settings.read(host, timeout=10, max_age=0)
            missing = sorted(k for k in values if k not in back)   # this firmware does not have them (it ignores them): not a failure
            off = sorted(k for k, v in values.items() if k in back and _norm(back[k]) != _norm(v))
            add('settings', label, not off, f'{len(values) - len(off) - len(missing)} of {len(values) - len(missing)} settings now match'
                + (f'; the machine kept its own value for: {", ".join(off)}' if off else '')
                + (f'; not on this firmware: {", ".join(missing)}' if missing else ''))
        except Exception as err:  # noqa: BLE001
            add('settings', label, False, str(err) or type(err).__name__)
        time.sleep(pause_s)
    mp_by_id = {m['id']: m for m in parts['machine_profiles']}
    for mid in sel.get('machine_profiles') or []:
        m = mp_by_id.get(mid)
        if m is None:
            add('machine profile', str(mid), False, 'not in the backup')
            continue
        try:
            write_machine_profile(host, m['profile'], replace=True)
            add('machine profile', m.get('name') or mid, True, 'written')
        except Exception as err:  # noqa: BLE001
            add('machine profile', m.get('name') or mid, False, str(err) or type(err).__name__)
        time.sleep(pause_s)
    if sel.get('notes'):
        try:
            _, entries = machine_index(host)
        except (RuntimeError, OSError, ValueError) as err:
            entries = []
            add('notes', 'shot index', False, f'the machine\'s shot index could not be read ({err})')
        written = skipped = failed = 0
        then = int(parts['manifest'].get('shot_offset') or 0)
        for sid in _notes_on_machine(parts, entries):
            mid = sid - then   # the machine's own number of that shot
            try:
                current = _ws_request(host, {'tp': 'req:history:notes:get', 'id': str(mid)}, 'res:history:notes:get', timeout=8).get('notes')
                if not _note_is_empty(current):
                    skipped += 1   # the machine's own note is never replaced
                    continue
                _ws_request(host, {'tp': 'req:history:notes:save', 'id': str(mid), 'notes': parts['notes'][sid]}, 'res:history:notes:save', timeout=8)
                written += 1
            except Exception:  # noqa: BLE001
                failed += 1
            time.sleep(pause_s)
        add('notes', 'shot notes', failed == 0, f'{written} written, {skipped} left (the machine already had a note), {failed} failed')
    return {'ok': all(r['ok'] for r in results) if results else True, 'results': results, 'host': base_url(host).rstrip('/')}
