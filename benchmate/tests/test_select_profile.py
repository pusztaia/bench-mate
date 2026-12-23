"""Select a profile on the GaggiMate (Diagnose page): only an id from the machine's list, via req:profiles:select."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import server
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame

MACHINE = [{'id': 'p9bar', 'label': '9 Bar Espresso', 'selected': True}, {'id': 'lever01', 'label': 'Lever Decline'}]


def mock(listener, connections, received):
    for _ in range(connections):
        conn, _ = listener.accept()
        with conn:
            header = bytearray()
            while not header.endswith(b'\r\n\r\n'):
                header.extend(recv_exact(conn, 1))
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            req = json.loads(read_client_text_frame(conn))
            received.append(req)
            reply = {'tp': 'res:' + req['tp'][4:], 'rid': req['rid']}
            if req['tp'] == 'req:profiles:list':
                reply['profiles'] = MACHINE
            send_server_text_frame(conn, json.dumps(reply))


def run(profile_id, connections):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    received = []
    thread = threading.Thread(target=mock, args=(listener, connections, received), daemon=True)
    thread.start()
    try:
        result = server.select_machine_profile(f'127.0.0.1:{listener.getsockname()[1]}', profile_id, timeout=3)
    except Exception as e:
        result = e
    finally:
        thread.join(timeout=2)
        listener.close()
    return result, received


result, received = run('lever01', 2)
assert result['ok'] and result['id'] == 'lever01' and result['label'] == 'Lever Decline'
assert [r['tp'] for r in received] == ['req:profiles:list', 'req:profiles:select'] and received[1]['id'] == 'lever01'

result, received = run('nope', 1)  # not on the machine: nothing is selected
assert isinstance(result, FileNotFoundError) and [r['tp'] for r in received] == ['req:profiles:list']

result, received = run('  ', 0)
assert isinstance(result, ValueError) and received == []

print('Select profile on GaggiMate test passed.')
