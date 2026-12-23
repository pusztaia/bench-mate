"""GET /api/live/stream: the Dashboard's readings as server-sent events (mock /ws): one event per new evt:status, a failure sent as {error} and the stream ended."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import machine_ws
import server
from mock_machine import ModeMachine

machine = ModeMachine()
host = [machine.host]
machine_ws._LINK = link = server.MachineLink(lambda: host[0])
httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
httpd.default_gaggimate = machine.host
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def open_stream():
    return urllib.request.urlopen(f'http://127.0.0.1:{httpd.server_address[1]}/api/live/stream', timeout=15)


def events(resp):
    for line in resp:
        if line.startswith(b'data: '):
            yield json.loads(line[6:])


with open_stream() as resp:
    assert resp.headers['Content-Type'] == 'text/event-stream' and resp.headers['X-Accel-Buffering'] == 'no'
    assert resp.readline() == b'retry: 5000\n'
    stream = events(resp)
    got = [next(stream) for _ in range(3)]
    assert all(e['connected'] and e['status']['m'] == 0 and e['message_count'] > 0 for e in got), got
    assert got[0]['seq'] < got[1]['seq'] < got[2]['seq'], got   # never the same reading twice
    machine.state['m'] = 2
    assert any(next(stream)['status']['m'] == 2 for _ in range(10))

# the machine is away: one event saying so, then the end of the stream (the browser asks again)
link.close()
host[0] = httpd.default_gaggimate = '127.0.0.1:1'
with open_stream() as resp:
    got = list(events(resp))
assert len(got) == 1 and got[0]['error_kind'] == 'unreachable', got

link.close()
httpd.shutdown()
httpd.server_close()
print('live stream test passed')
