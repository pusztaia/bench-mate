"""The firmware of each shot (firmware_log.py): seen right after the shot, the same before and after it, or not known; the routes carry it."""
import testmode  # noqa: F401
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import firmware_log
import routes_shots

T0 = 1_790_000_000
now = [T0]


def iso(t):
    return datetime.fromtimestamp(T0 + t, UTC).isoformat().replace('+00:00', 'Z')


def ota(display, controller='v1'):
    return {'tp': 'res:ota-settings', 'displayVersion': display, 'controllerVersion': controller}


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'firmware.json'
    log = firmware_log.FirmwareLog(path, clock=lambda: now[0])

    def at(t, msg):
        now[0] = T0 + t
        log(msg)

    def of(t, duration=30):
        found = log.for_shot(iso(t), duration)
        return found and found['display']

    assert of(0) is None and not path.exists()
    at(1000, ota('v1'))
    assert of(960) == 'v1', 'seen right after the shot'
    assert of(500) is None, 'a shot long before the first time a version was seen'
    assert of(2000) is None, 'not yet: nothing was seen after it'
    at(9000, ota('v1'))
    assert of(2000) == 'v1', 'the same version before and after (BenchMate was away)'
    at(20000, ota('v2'))                       # updated between 9000 and 20000
    assert of(12000) is None, 'another version before than after: not known'
    assert of(19960) == 'v2', 'the first shot after an update'
    assert of(8990) == 'v1'
    at(30000, ota('v2', 'v2'))                 # only the controller changed
    assert log.for_shot(iso(29950), 30) == {'display': 'v2', 'controller': 'v2'}
    at(40000, ota('v2', None))
    assert log.for_shot(iso(39950), 30) == {'display': 'v2', 'controller': None}
    kept = path.read_text(encoding='utf-8')
    for bad in ({'tp': 'evt:status'}, {'tp': 'res:ota-settings'}, ota(''), ota(5)):
        at(50000, bad)
    assert path.read_text(encoding='utf-8') == kept
    for bad in ((None, 30), ('x', 30), (iso(960), 'x')):
        assert log.for_shot(*bad) is None
    again = firmware_log.FirmwareLog(path)
    assert again.rows == log.rows and len(log.rows) == 4, 'saved and read back'

    # the two routes the pages read
    shots = Path(tmp) / 'shots'
    shots.mkdir()
    (shots / 'shot-000001.json').write_text(json.dumps({'shot': {'id': 1, 'timestamp_iso_utc': iso(960), 'duration_s': 30}, 'samples': [], 'notes': {}}), encoding='utf-8')
    handler = routes_shots.ShotRoutes()
    handler.path = '/api/shots/shot-000001.json?fresh=0'
    handler.server = SimpleNamespace(shots_dir=shots, notes_dir=Path(tmp) / 'notes', profiles_dir=Path(tmp) / 'profiles', firmware=log)
    want = {'display': 'v1', 'controller': 'v1'}
    assert handler.get_shot('shot-000001.json')['firmware'] == want
    assert [r['firmware'] for r in handler.get_insights('')['shots']] == [want]
    del handler.server.firmware                # a test server without the log
    assert handler.get_shot('shot-000001.json')['firmware'] is None

    path.write_text('{"not": "a list"}', encoding='utf-8')
    assert firmware_log.FirmwareLog(path).rows == [] and (Path(tmp) / 'firmware.json.bad').exists(), 'an unreadable file is kept aside'

# the server asks for the versions after every shot sync, and the log watches the answers
server = (Path(__file__).resolve().parents[1] / 'backend' / 'server.py').read_text(encoding='utf-8')
assert 'watchers.append(server.firmware)' in server and 'server.sync_listeners = [lambda result: ask_version(),' in server

print('ok')
