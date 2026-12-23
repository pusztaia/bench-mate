"""Only the listed networks (default: the private ones) may reach the app (origin_guard.refuse_client); this computer always may."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import origin_guard as og

os.environ.pop(og.ENV_NETS, None)
for ok in ('192.168.1.5', '10.8.0.2', '172.20.1.1', 'fe80::1', '::ffff:192.168.1.9'):
    assert og.refuse_client(ok) is None, ok
for bad in ('8.8.8.8', '172.32.0.1', '::ffff:8.8.8.8', 'junk'):
    assert og.refuse_client(bad), bad
os.environ[og.ENV_NETS] = '192.168.1.0/24,10.8.0.0/24'
for ok in ('192.168.1.7', '10.8.0.2', '127.0.0.1', '::1', '::ffff:192.168.1.9'):
    assert og.refuse_client(ok) is None, ok
for bad in ('192.168.2.7', '10.8.1.2', '10.0.2.2', '8.8.8.8'):
    assert og.refuse_client(bad), bad

os.environ[og.ENV_NETS] = '172.16.0.0/12, nonsense'
assert og.refuse_client('172.20.1.1') is None and og.refuse_client('192.168.1.7'), 'the variable replaces the default; a bad entry is ignored'
os.environ[og.ENV_NETS] = ''
assert og.refuse_client('192.168.1.5') is None and og.refuse_client('8.8.8.8'), 'an empty value is the default, not an empty list'
os.environ[og.ENV_NETS] = 'any'
assert og.refuse_client('8.8.8.8') is None, 'any lifts the limit'
# behind a reverse proxy (nginx-proxy-manager on the podman network): the client it reports counts, only from a trusted proxy
from email.message import Message
def hdr(**f):
    m = Message()
    for k, v in f.items():
        m[k.replace('_', '-')] = v
    return m
os.environ[og.ENV_NETS] = '192.168.1.0/24,10.8.0.0/24'
os.environ[og.ENV_PROXIES] = '10.89.0.0/24'
assert og.refuse_client('10.89.0.1', hdr(X_Real_IP='192.168.1.9')) is None, 'a LAN client through the proxy'
assert og.refuse_client('10.89.0.1', hdr(X_Real_IP='8.8.8.8')), 'an outside client through the proxy'
assert og.refuse_client('10.89.0.1', hdr(X_Forwarded_For='8.8.8.8, 192.168.1.9')) is None, 'the last X-Forwarded-For entry is the one the proxy saw'
assert og.refuse_client('10.89.0.1', hdr(X_Forwarded_For='192.168.1.9, 8.8.8.8')), 'a faked first entry does not help'
assert og.refuse_client('10.89.0.1', hdr()), 'a proxy without a client header: the proxy itself is not on the list'
assert og.refuse_client('8.8.8.8', hdr(X_Real_IP='192.168.1.9')), 'an untrusted peer cannot name its address'
assert og.refuse_client('192.168.1.9', hdr(X_Real_IP='8.8.8.8')) is None, 'a direct LAN client: the headers are ignored'
os.environ.pop(og.ENV_PROXIES)
assert og.refuse_client('10.89.0.1', hdr(X_Real_IP='192.168.1.9')), 'no trusted proxy set: the proxy address counts'
print('ok')
