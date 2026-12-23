import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import socket
import struct
import tempfile
import threading

from machine_control import fetch_machine_profiles
from server import sync_profiles


def recv_exact(conn, n):
    data = bytearray()
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise RuntimeError('client disconnected')
        data.extend(chunk)
    return bytes(data)


def read_client_text_frame(conn):
    b1, b2 = recv_exact(conn, 2)
    opcode = b1 & 0x0F
    assert opcode == 1
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack('!H', recv_exact(conn, 2))[0]
    elif length == 127:
        length = struct.unpack('!Q', recv_exact(conn, 8))[0]
    assert b2 & 0x80
    mask = recv_exact(conn, 4)
    payload = recv_exact(conn, length)
    raw = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return raw.decode('utf-8')


def send_server_text_frame(conn, payload):
    raw = payload.encode('utf-8')
    head = bytearray([0x81])
    if len(raw) < 126:
        head.append(len(raw))
    elif len(raw) <= 0xFFFF:
        head.extend([126])
        head.extend(struct.pack('!H', len(raw)))
    else:
        head.extend([127])
        head.extend(struct.pack('!Q', len(raw)))
    conn.sendall(bytes(head) + raw)


def mock_server(listener):
    conn, _ = listener.accept()
    with conn:
        header = bytearray()
        while not header.endswith(b'\r\n\r\n'):
            header.extend(recv_exact(conn, 1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        req = json.loads(read_client_text_frame(conn))
        assert req['tp'] == 'req:profiles:list'
        response = {
            'tp': 'res:profiles:list',
            'rid': req['rid'],
            'profiles': [
                {'id': 'abc-123', 'label': 'Burundi Fruity', 'description': 'Test', 'temperature': 94, 'phases': []},
                {'id': 'xyz-789', 'label': 'Nordic Clarity', 'description': '', 'temperature': 93, 'phases': []},
            ],
        }
        send_server_text_frame(conn, json.dumps(response))


listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
listener.bind(('127.0.0.1', 0))
listener.listen(1)
port = listener.getsockname()[1]
thread = threading.Thread(target=mock_server, args=(listener,), daemon=True)
thread.start()

profiles = fetch_machine_profiles(f'127.0.0.1:{port}', timeout=3)
assert len(profiles) == 2
assert profiles[0]['id'] == 'abc-123'
thread.join(timeout=1)
listener.close()

listener2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
listener2.bind(('127.0.0.1', 0))
listener2.listen(1)
port2 = listener2.getsockname()[1]
thread2 = threading.Thread(target=mock_server, args=(listener2,), daemon=True)
thread2.start()
with tempfile.TemporaryDirectory() as td:
    result = sync_profiles(f'127.0.0.1:{port2}', Path(td))
    assert result['count'] == 2
    saved = sorted(Path(td).glob('machine-*.json'))
    assert any(p.name == 'machine-abc-123.json' for p in saved)
    assert any(p.name == 'machine-xyz-789.json' for p in saved)
    manifest = json.loads((Path(td) / 'machine-profiles.json').read_text())
    assert manifest['count'] == 2
thread2.join(timeout=1)
listener2.close()

print('Machine profile WebSocket sync test passed.')
