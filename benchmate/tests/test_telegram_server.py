"""The bot inside the server: /api/telegram (never the token or chat id), settings saved and applied, the test
message, BotApp against the mock machine (/ws) and a temporary data directory: shot with its note, coffees with
stock, the save through save_shot_rating, the mode only on the shared link, and the brew-end hook."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

import bean_import
import machine_ws
import bot_app
import server
from mock_telegram import CHAT, TOKEN, MockTelegram
from mock_machine import ModeMachine

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
os.environ['TELEGRAM_BOT_TOKEN'] = TOKEN
os.environ['TELEGRAM_CHAT_ID'] = str(CHAT)
os.environ['BENCHMATE_PUBLIC_URL'] = 'http://tools.test:8765'


def call(port, path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


machine = ModeMachine()
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    for name, sub in (('shots_dir', 'shots'), ('archive_dir', 'shot-archive'), ('profiles_dir', 'profiles'), ('beans_dir', 'beans'),
                      ('notes_dir', 'notes'), ('explain_dir', 'explanations'), ('coach_dir', 'coaching'), ('suggest_dir', 'profile-suggestions')):
        setattr(srv, name, data / sub)
        (data / sub).mkdir(parents=True, exist_ok=True)
    srv.data_dir, srv.generated_profiles_dir = data, data / 'profiles' / 'generated'
    srv.default_gaggimate, srv.clients = machine.host, {}
    srv.archive_job_lock, srv.archive_job = threading.Lock(), {'state': 'idle'}
    machine_ws._LINK = server.MachineLink(lambda: srv.default_gaggimate)
    srv.heatup = server.HeatupWatch(machine_ws._LINK)
    fixture = json.loads((APP / 'tests' / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))
    (srv.shots_dir / 'shot-000257.json').write_text(json.dumps(fixture), encoding='utf-8')
    bean = bean_import.save_bean(srv.beans_dir, {'name': 'Ethiopia Guji', 'roaster': 'R', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    # off by default; the overview names no secret
    srv.telegram = None
    status, body = call(port, '/api/telegram')
    assert status == 200 and body['configured'] is True and body['on'] is False and body['state'] == 'off'
    assert TOKEN not in json.dumps(body) and str(CHAT) not in json.dumps(body)

    # switched on in Settings: saved, the bot starts and polls the mock
    status, body = call(port, '/api/telegram', {'on': True, 'notify': {'digest': True}})
    assert status == 200 and body['on'] is True and body['notify']['digest'] is True
    assert server.load_settings(data)['telegram']['on'] is True and srv.telegram is not None
    status, body = call(port, '/api/telegram/test', {})
    assert status == 200 and body['ok'] and mock.sent()[-1]['text'] == 'Test message from BenchMate'
    # the environment switch wins
    os.environ['BENCHMATE_TELEGRAM'] = '0'
    status, body = call(port, '/api/telegram/reconnect', {})
    assert body['state'] == 'off' and body['disabled_by_env'] is True
    del os.environ['BENCHMATE_TELEGRAM']

    # BotApp on real files and the mock machine
    app = bot_app.BotApp(srv, machine_ws._LINK)
    shot = app.shot(257)
    assert shot['shot']['id'] == 257 and isinstance(shot['notes'], dict)
    assert app.viewer_link(257) == 'http://tools.test:8765/shot-viewer.html?shot=257'
    assert [c['name'] for c in app.coffees()] == ['Ethiopia Guji'] and app.find_bean('guji')['id'] == bean['id']
    result = app.save_rating(257, shot['shot']['timestamp_iso_utc'], {'rating': 4, 'balanceTaste': 'sour', 'bean_id': bean['id'],
                                                                      'doseIn': '18', 'doseOut': '36', 'grindSetting': '12', 'notes': ''}, False)
    assert result['ok'] and result['inventory']['taken_g'] == 18 and app.saved_rating(257)['rating'] == 4
    assert app.shot(257)['notes']['rating'] == 4 and app.last_rated_notes()['grindSetting'] == '12'
    assert app.set_mode(1)['mode'] == 1 and machine.state['m'] == 1
    assert {p['id'] for p in app.machine_profiles()} >= {'p9bar'}
    assert app.link_up() is True
    ids = [r['id'] for r in app.shot_rows()]
    assert ids == sorted(ids), 'shot_rows is oldest first by id (the bot takes [-1] as the newest)'

    # the brew-end hook: BrewEndSync calls on_synced after a sync with new shots
    seen = []
    sync = server.BrewEndSync(srv, machine_ws._LINK)
    sync.on_synced.append(seen.append)
    sync._notify({'created': 1})
    assert seen == [{'created': 1}]
    assert srv.telegram is None  # the environment switch stopped it
    status, body = call(port, '/api/telegram/reconnect', {})
    assert body['state'] != 'off' and srv.telegram is not None
    # two reconnects at once: exactly one bot polls, it is the stored one, the earlier one is stopped
    earlier = srv.telegram
    made, real_bot = [], server.telegram_bot.Bot

    def recording_bot(*a, **k):
        made.append(real_bot(*a, **k))
        return made[-1]
    server.telegram_bot.Bot = recording_bot
    results = []
    racers = [threading.Thread(target=lambda: results.append(call(port, '/api/telegram/reconnect', {}))) for _ in range(4)]
    for t in racers:
        t.start()
    for t in racers:
        t.join()
    server.telegram_bot.Bot = real_bot
    assert len(results) == 4 and all(r[0] == 200 for r in results) and len(made) == 4
    running = [b for b in made if not b.stopping.is_set()]
    assert running == [srv.telegram], 'exactly one bot left running, the stored one'
    assert earlier.stopping.is_set()
    srv.telegram.stop()
mock.close()
print('telegram server ok')
