"""MachineLink: live status, health sampling and requests share ONE websocket to the GaggiMate
(the firmware keeps 3 clients and closes the oldest - that was MATEbot's connection)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import machine_ws
import machine_control
import server
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame


class MockMachine:
    def __init__(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(4)
        self.host = f'127.0.0.1:{self.listener.getsockname()[1]}'
        self.connections = 0
        self.open = 0
        self.requests = []
        self.conns = []
        self.silent = False  # True: sends nothing but keeps every connection open (the machine rebooted / Wi-Fi gone)
        threading.Thread(target=self.accept, daemon=True).start()

    def drop(self):
        """The machine closes every client (Wi-Fi drop, or the firmware's oldest-client cleanup)."""
        for conn in list(self.conns):
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        header = bytearray()
        while not header.endswith(b'\r\n\r\n'):
            header.extend(recv_exact(conn, 1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        self.connections += 1
        self.open += 1
        self.conns.append(conn)
        lock, alive = threading.Lock(), {'on': True}

        def telemetry():
            n = 0
            send(json.dumps({'tp': 'evt:status', 'm': 0, 'p': '9 Bar', 'puid': 'p9bar'}))  # slow state frame
            while alive['on']:
                n += 1
                if self.silent:
                    time.sleep(0.05)
                    continue
                if not send(json.dumps({'tp': 'evt:status', 'ct': 92.0 + n / 100, 'tt': 93.0, 'pr': 0.1, 'pt': 0, 'process': None})):
                    return
                time.sleep(0.1)

        def send(text):
            try:
                with lock:
                    send_server_text_frame(conn, text)
                return True
            except OSError:
                return False

        threading.Thread(target=telemetry, daemon=True).start()
        try:
            while True:
                try:
                    raw = read_client_text_frame(conn)
                except Exception:
                    break
                if not raw:
                    break
                req = json.loads(raw)
                self.requests.append(req)
                reply = {'tp': 'res:' + req['tp'][4:]}
                if req.get('rid'):
                    reply['rid'] = req['rid']
                if req['tp'] == 'req:profiles:list':
                    reply['profiles'] = [{'id': 'p9bar', 'label': '9 Bar'}]
                if req['tp'] == 'req:ota-settings':
                    reply.update({'displayVersion': 'v1.9.0', 'latestVersion': 'v1.9.0', 'updating': False})
                send(json.dumps(reply))
        finally:
            alive['on'] = False
            self.open -= 1
            if conn in self.conns:
                self.conns.remove(conn)
            conn.close()


def wait_for(cond, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


machine = MockMachine()
current = {'host': machine.host}
link = server.MachineLink(lambda: current['host'])
heatup = server.HeatupWatch(link)
link.watchers.append(heatup)  # as in main(): it sees every status frame on the shared link

live = link.live_status(sample_seconds=0.3)
assert live['connected'] and live['message_count'] >= 1 and live['shared_connection']
assert live['status']['puid'] == 'p9bar' and live['status']['ct'] > 92  # slow + fast frames merged
assert heatup.last_seen is not None and heatup.seen_target is None  # frames seen; standby (m 0): nothing measured
assert heatup.snapshot()['current'] is None
for _ in range(5):
    assert link.live_status(sample_seconds=0.2)['connected']
health = link.health_sample(sample_seconds=1.0, timeout=4)
assert len(health['status_samples']) >= 4 and health['ota']['displayVersion'] == 'v1.9.0'
assert link.request({'tp': 'req:profiles:list'}, 'res:profiles:list')['profiles'][0]['id'] == 'p9bar'

# _ws_request to the saved machine goes over the link too
machine_ws._LINK = link
try:
    assert machine_control.fetch_machine_profiles(machine.host)[0]['label'] == '9 Bar'
finally:
    machine_ws._LINK = None
assert machine.connections == 1, f'expected one shared websocket, the machine saw {machine.connections}'

# a request without an answer times out cleanly and leaves the link usable
try:
    link.request({'tp': 'req:unknown'}, 'res:never', timeout=0.5)
    raise AssertionError('expected a timeout')
except RuntimeError as e:
    assert 'Timed out' in str(e)
assert link.live_status(sample_seconds=0.2)['connected'] and machine.connections == 1

# a new saved address: the old connection is closed, a new one opened
other = MockMachine()
current['host'] = other.host
assert link.live_status(sample_seconds=0.2)['connected']
assert other.connections == 1 and wait_for(lambda: machine.open == 0)

# idle: the slot is given back, and taken again on the next use
link.IDLE_S = 0.5
assert wait_for(lambda: other.open == 0, 5), 'idle link should close'
assert link.live_status(sample_seconds=0.2)['connected'] and other.connections == 2
link.close()
assert wait_for(lambda: other.open == 0)

# keep_open (as main() does): open without any use, never idles out, reconnects after a drop,
# follows a new address, and tries an unreachable machine again - always one connection
kept_machine = MockMachine()
kept = {'host': kept_machine.host}
keeper = server.MachineLink(lambda: kept['host'])
keeper.IDLE_S, keeper.KEEP_CHECK_S, keeper.KEEP_RETRY_S = 0.3, 0.1, (0.2, 0.4)
seen = []
keeper.watchers.append(seen.append)
ups = []
keeper.on_up = lambda: ups.append(time.monotonic())   # told the moment a connection is open (the bot's "back online")
assert server.MachineLink.KEEP_RETRY_S[1] <= 10, 'an unreachable machine is tried again at least every 10 s'
keeper.keep_open()
keeper.keep_open()  # a second call starts no second keeper
assert wait_for(lambda: kept_machine.open == 1 and seen), 'keep_open should connect by itself'
time.sleep(1.0)  # well past IDLE_S without any use
assert kept_machine.open == 1 and kept_machine.connections == 1, 'a kept link must not idle out'
assert len(ups) == 1, f'on_up once for the first connection: {ups}'
kept_machine.drop()
assert wait_for(lambda: kept_machine.connections == 2 and kept_machine.open == 1), 'should reconnect after a drop'
assert wait_for(lambda: len(ups) == 2, 2), f'on_up again after the reconnect: {ups}'
keeper.on_up = lambda: 1 / 0   # a failing callback never breaks the link
kept_machine.drop()
assert wait_for(lambda: kept_machine.connections == 3 and kept_machine.open == 1), 'a failing on_up must not stop the reconnect'
assert wait_for(keeper.fresh, 2), 'a reconnected link with messages is fresh'   # the mock counts the connection open at its 101 reply, a moment before the link's own socket is set (a race that failed in full runs)
keeper.on_up = None
assert keeper.live_status(sample_seconds=0.2)['connected'] and kept_machine.connections == 3
assert keeper.fresh()

# a silent link (the socket stays open, but nothing arrives: the machine rebooted or its Wi-Fi dropped without
# closing the connection) is not "up": after STALE_S without a message it is closed and opened again
keeper.STALE_S = 0.5
# the not-fresh moment lasts only until the keeper reconnects (a few ms), too short to poll for; so ask fresh()
# at the moment the keeper gives the silent socket up, while it is still open
at_close = []
real_close = keeper.close
def close_and_note():
    with keeper.cond:
        is_open = keeper.sock is not None
    at_close.append((is_open, keeper.fresh()))
    real_close()
keeper.close = close_and_note
kept_machine.silent = True
assert wait_for(lambda: at_close, 2) and at_close[0] == (True, False),     f'a link without messages must not count as fresh (open, fresh at the close: {at_close[:1]})'
del keeper.close
assert wait_for(lambda: kept_machine.connections >= 4, 3), 'a silent link should be closed and reconnected'
kept_machine.silent = False
assert wait_for(lambda: keeper.fresh(), 2) and keeper.live_status(sample_seconds=0.2)['connected']
settled = kept_machine.connections
time.sleep(1.0)  # well past STALE_S while messages arrive: no more reconnects
assert kept_machine.connections == settled and kept_machine.open == 1, 'a talking link must stay'
keeper.STALE_S = server.MachineLink.STALE_S

second = MockMachine()
kept['host'] = second.host  # a new saved address, no page using the link
assert wait_for(lambda: second.open == 1 and kept_machine.open == 0), 'should follow the saved address'

gone = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
gone.bind(('127.0.0.1', 0))  # bound, not listening: connections are refused
kept['host'] = f'127.0.0.1:{gone.getsockname()[1]}'
assert wait_for(lambda: second.open == 0)
time.sleep(1.0)  # a few refused attempts, with the back-off
kept['host'] = second.host
assert wait_for(lambda: second.open == 1 and second.connections == 2), 'should connect again once the machine answers'
gone.close()

keeper.stop_keeping()
keeper.close()
assert wait_for(lambda: second.open == 0)
time.sleep(0.5)
assert second.open == 0 and second.connections == 2, 'stopped: no reconnect'

print('Machine link (one shared websocket) test passed.')
