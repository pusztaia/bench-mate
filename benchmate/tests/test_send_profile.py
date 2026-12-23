import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import server
import machine_control
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame

MACHINE = [
    {'id': 'abc123', 'label': 'Existing Shot', 'temperature': 93, 'phases': [{'name': 'Brew'}]},
    {'id': 'sel001', 'label': 'Active Shot', 'temperature': 93, 'phases': [{'name': 'Brew'}], 'selected': True},
]
PROFILE = {'label': 'New Shot', 'type': 'pro', 'description': '', 'temperature': 93.5, 'utility': False, 'phases': [{'name': 'Brew', 'phase': 'brew', 'valve': 1, 'duration': 30, 'pump': {'target': 'pressure', 'pressure': 9, 'flow': 0}}]}


def mock_gaggimate(listener, connections, received):
    """Answer `connections` sequential WebSocket requests like the GaggiMate /ws API."""
    for _ in range(connections):
        conn, _ = listener.accept()
        with conn:
            header = bytearray()
            while not header.endswith(b'\r\n\r\n'):
                header.extend(recv_exact(conn, 1))
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            req = json.loads(read_client_text_frame(conn))
            received.append(req)
            if req['tp'] == 'req:profiles:list':
                send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:list', 'rid': req['rid'], 'profiles': MACHINE}))
            elif req['tp'] == 'req:profiles:save':
                saved = {**req['profile'], 'id': req['profile'].get('id') or 'fw0001'}
                send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:save', 'rid': req['rid'], 'profile': saved}))
            elif req['tp'] == 'req:profiles:delete':
                send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:delete', 'rid': req['rid']}))


def with_mock(connections, call):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    received = []
    thread = threading.Thread(target=mock_gaggimate, args=(listener, connections, received), daemon=True)
    thread.start()
    try:
        result = call(f'127.0.0.1:{listener.getsockname()[1]}')
    finally:
        thread.join(timeout=2)
        listener.close()
    return result, received


def run(profile, connections, overwrite_id=None):
    return with_mock(connections, lambda host: server.send_profile_to_machine(host, profile, overwrite_id=overwrite_id, timeout=3))


def run_delete(profile_id, connections):
    return with_mock(connections, lambda host: server.delete_machine_profile(host, profile_id, timeout=3))


# New label: list, then save without an id so the firmware assigns one.
result, received = run({**PROFILE, 'id': 'long-local-slug'}, 2)
assert result['ok'] and result['id'] == 'fw0001' and not result['overwritten']
assert [r['tp'] for r in received] == ['req:profiles:list', 'req:profiles:save']
assert 'id' not in received[1]['profile']
assert received[1]['profile']['label'] == 'New Shot'

# Same label already on the machine: nothing is written, conflict is reported.
result, received = run({**PROFILE, 'label': 'Existing Shot'}, 1)
assert result == {'ok': False, 'conflict': True, 'label': 'Existing Shot', 'existing_id': 'abc123'}
assert [r['tp'] for r in received] == ['req:profiles:list']

# Explicit overwrite keeps the machine's id.
result, received = run({**PROFILE, 'label': 'Existing Shot'}, 2, overwrite_id='abc123')
assert result['ok'] and result['id'] == 'abc123' and result['overwritten']
assert received[1]['profile']['id'] == 'abc123'

# Overwrite id must belong to a same-label machine profile.
try:
    run(PROFILE, 1, overwrite_id='abc123')
    raise AssertionError('expected ValueError')
except ValueError:
    pass

# Edit a machine profile: saved under its own id, also renamed and also the selected one; flags not sent.
def run_edit(profile, connections, edit_id):
    return with_mock(connections, lambda host: server.send_profile_to_machine(host, profile, edit_id=edit_id, timeout=3))


result, received = run_edit({**PROFILE, 'label': 'Existing Shot v2', 'id': 'abc123', 'favorite': True}, 2, 'abc123')
assert result['ok'] and result['edited'] and result['id'] == 'abc123' and result['label'] == 'Existing Shot v2', result
assert [r['tp'] for r in received] == ['req:profiles:list', 'req:profiles:save']
assert received[1]['profile']['id'] == 'abc123' and 'favorite' not in received[1]['profile']
result, received = run_edit({**PROFILE, 'label': 'Active Shot', 'selected': True}, 2, 'sel001')
assert result['ok'] and received[1]['profile']['id'] == 'sel001' and 'selected' not in received[1]['profile']
# renamed to another machine profile's name: nothing is written
result, received = run_edit({**PROFILE, 'label': 'Active Shot'}, 1, 'abc123')
assert result == {'ok': False, 'conflict': True, 'label': 'Active Shot', 'existing_id': 'sel001', 'edit': True}, result
assert [r['tp'] for r in received] == ['req:profiles:list']
# gone from the machine since the list was cached: nothing is written
try:
    run_edit(PROFILE, 1, 'gone01')
    raise AssertionError('edited a missing profile')
except server.NotFound:
    pass
# the built-in profiles and a bad id are refused before any connection
for bad in ('flush', 'descale', '  ', 5):
    try:
        server.send_profile_to_machine('127.0.0.1:1', PROFILE, edit_id=bad)
        raise AssertionError(f'accepted edit_id {bad!r}')
    except ValueError:
        pass

# Invalid payloads never open a connection.
no_type = {k: v for k, v in PROFILE.items() if k != 'type'}
for bad in (None, {**PROFILE, 'label': ' '}, {**PROFILE, 'phases': []}, {**PROFILE, 'temperature': 'hot'}, {**PROFILE, 'temperature': 200}, no_type):
    try:
        server.send_profile_to_machine('127.0.0.1:1', bad)
        raise AssertionError(f'expected ValueError for {bad!r}')
    except ValueError:
        pass

# What the firmware would silently change is refused before any connection (profile.h: unknown operator -> lte, a decimal pump -> empty object, a typo -> flow).
def phase_with(**over):
    return {**PROFILE, 'phases': [{**PROFILE['phases'][0], **over}]}


for bad in (phase_with(valve=None), phase_with(valve=2), phase_with(pump=100.0), phase_with(pump=None), phase_with(pump=101),
            phase_with(pump={'target': 'pressur', 'pressure': 9, 'flow': 0}), phase_with(pump={'target': 'flow', 'pressure': 13, 'flow': 2}),
            phase_with(pump={'target': 'flow', 'pressure': 9}), phase_with(duration=0), phase_with(duration=301), phase_with(phase='main'),
            phase_with(transition={'type': 'cubic', 'duration': 0, 'adaptive': False}), phase_with(transition={'type': 'linear', 'duration': 1, 'adaptive': 1}),
            phase_with(targets=[{'type': 'weight', 'operator': 'gte', 'value': 36}]), phase_with(targets=[{'type': 'volumetric', 'operator': 'gt', 'value': 36}]),
            phase_with(targets=[{'type': 'volumetric', 'operator': 'GTE', 'value': 36}]), phase_with(targets=[{'type': 'volumetric', 'value': -1}]),
            {**PROFILE, 'type': 'turbo'}, {**PROFILE, 'dose': 150}, {**PROFILE, 'dose': -2}):
    try:
        server.send_profile_to_machine('127.0.0.1:1', bad)
        raise AssertionError(f'expected ValueError for {bad!r}')
    except ValueError:
        pass
# ... while the shapes the firmware itself writes pass: the -1 sentinel, a plain pump percent, ramps, an operator left out (gte), dose 0.
for good in (phase_with(pump={'target': 'pressure', 'pressure': -1, 'flow': -1}), phase_with(pump=0), phase_with(pump=100, valve=0),
             phase_with(transition={'type': 'ease-in-out', 'duration': 3, 'adaptive': True}, temperature=0),
             phase_with(targets=[{'type': 'pressure', 'value': 6}, {'type': 'ratio', 'operator': 'lte', 'value': 2}]), {**PROFILE, 'dose': 0}, {**PROFILE, 'type': 'standard', 'dose': 18}):
    machine_control._validate_profile_for_machine(good)

# Delete: id must exist, selected profile is refused, otherwise req:profiles:delete is sent.
result, received = run_delete('abc123', 2)
assert result['ok'] and result['id'] == 'abc123' and result['label'] == 'Existing Shot'
assert [r['tp'] for r in received] == ['req:profiles:list', 'req:profiles:delete']
assert received[1]['id'] == 'abc123'

for bad_id, err in (('missing', FileNotFoundError), ('sel001', ValueError)):
    try:
        run_delete(bad_id, 1)
        raise AssertionError(f'expected {err.__name__} for {bad_id}')
    except err:
        pass

# Built-in system profiles are refused before any connection (firmware would answer "Delete failed").
for system_id in ('flush', 'descale'):
    try:
        server.delete_machine_profile('127.0.0.1:1', system_id)
        raise AssertionError(f'expected ValueError for {system_id}')
    except ValueError as e:
        assert 'system profile' in str(e)

try:
    server.delete_machine_profile('127.0.0.1:1', '  ')
    raise AssertionError('expected ValueError for empty id')
except ValueError:
    pass

print('Send/delete profile on GaggiMate test passed.')
