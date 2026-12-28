"""The GaggiMate's own web interface through BenchMate (1.5.13).

The original interface opens its own websocket to the machine, and the firmware keeps at most three of them (it closes the oldest). BenchMate already holds
one (the shared MachineLink), so a browser tab on the machine's own address pushes BenchMate or another tab out. This module serves the original interface
from a second port of BenchMate instead (default 8764, BENCHMATE_PROXY_PORT / --proxy-port), as a transparent proxy:

  HTTP  every request (the page, /assets, /api/..., uploads such as a firmware update) goes to the saved machine and the answer comes back unchanged.
  /ws   every browser's websocket ends here; all of them share the ONE upstream socket of the MachineLink, however many tabs are open.
        A browser's request keeps its meaning but gets its `rid` prefixed (px<client>.<rid>), so the machine's answer finds its way back to that browser alone;
        events (evt:*) and any message without a rid go to every browser; BenchMate's own answers (its rids) never reach a browser; a new browser first gets
        the machine's merged state, like the firmware's own snapshot. When the machine link drops, the browsers' sockets are closed and their interface
        reconnects by itself.

Two guards (1.5.15). A web page from another site must not drive the machine through it: the websocket and every write (POST, PUT, DELETE...) must come from this
port's own origin (`origin_guard.py`; the browser sends no Origin for a plain navigation, and a script without one is not a page acting for someone). And the proxy
only reaches machine addresses inside the networks it may use (`allowed_nets()`: 192.168.0.0/16 unless BENCHMATE_PROXY_ALLOWED_NETS lists others), so the
saved address cannot be turned into a window onto another host of the home network or the container's own network; the name is resolved once and the checked
address is the one connected to.

Off until it is switched on in Settings (data/settings.json: gaggimate_proxy {enabled}). Nothing here is filtered: the original interface's own actions are
the owner's own explicit clicks. There is no login: whoever reaches the port reaches the machine, like the rest of BenchMate on the home network."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import http.client
import functools
import ipaddress
import json
import os
import queue
import re
import select
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import link_events
import net_guard
import origin_guard
from common import base_url
from machine_ws import _frame_text, _ws_frame, wire_json
from page_fetch import _PinnedHTTPSConnection

GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
RID_RE = re.compile(r'^px(\d+)\.(.*)$', re.S)
HOP_BY_HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer', 'transfer-encoding', 'upgrade'}
MAX_CLIENTS = 16
QUEUE_MAX = 400            # frames waiting for one slow browser: past this it is closed, like the firmware does (setCloseClientOnQueueFull)
MAX_MESSAGE = 1 << 20      # a browser whose websocket message grows past this is cut off
CONNECT_S, READ_S, UPLOAD_S = 6.0, 30.0, 180.0
DEFAULT_NETS = '192.168.0.0/16'
ENV_NETS = 'BENCHMATE_PROXY_ALLOWED_NETS'
RESOLVE_TTL_S = 30.0       # a resolved machine address is reused this long (the original interface loads dozens of files per page)
_resolved, _resolved_lock = {}, threading.Lock()


@functools.lru_cache(maxsize=8)
def nets_from(text):
    """'192.168.0.0/16, 10.1.0.0/24' -> the networks (an entry that is not one is left out); an empty text means DEFAULT_NETS."""
    nets = []
    for part in (text or '').split(','):
        with contextlib.suppress(ValueError):
            if part.strip():
                nets.append(ipaddress.ip_network(part.strip(), strict=False))
    return tuple(nets) or (ipaddress.ip_network(DEFAULT_NETS),)


def allowed_nets():
    """The networks the proxy may connect to. In test mode only loopback (the local mocks), like net_guard."""
    if net_guard.active():
        return (ipaddress.ip_network('127.0.0.0/8'), ipaddress.ip_network('::1/128'))
    return nets_from(os.environ.get(ENV_NETS, ''))


def machine_target(host):
    """(scheme, hostname, port) of a saved machine address, or None when there is none."""
    parsed = urlparse(base_url(host or ''))
    if not parsed.hostname:
        return None
    scheme = parsed.scheme or 'http'
    return scheme, parsed.hostname, parsed.port or (443 if scheme == 'https' else 80)


def resolve_target(host, port):
    """(address to connect to, None) or (None, why): the machine's name resolved, every address of it inside the allowed networks. The answer is kept for
    RESOLVE_TTL_S (per name, port and allowed networks), so a page load, a reconnect and the Settings poll do not each wait for a lookup."""
    nets = allowed_nets()
    key, now = (host, port, nets), time.monotonic()
    with _resolved_lock:
        hit = _resolved.get(key)
    if hit and hit[0] > now:
        return hit[1]
    answer = _resolve(host, port, nets)
    with _resolved_lock:
        if len(_resolved) > 64:
            _resolved.clear()
        _resolved[key] = (now + RESOLVE_TTL_S, answer)
    return answer


def _resolve(host, port, nets):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None, f'the machine address {host} does not resolve'
    ips = []
    for info in infos:
        ip = info[4][0].split('%')[0]
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if not any(addr in net for net in nets):
            return None, (f'the machine address {host} ({ip}) is outside the networks the proxy may reach ({", ".join(str(n) for n in nets)}); '
                          f'set {ENV_NETS} to allow another network')
        ips.append(ip)
    return (ips[0], None) if ips else (None, f'the machine address {host} does not resolve')


class Client:
    """One browser's websocket: a bounded queue of frames and a thread that writes them, so a slow browser never holds up the others."""

    def __init__(self, hub, cid, sock):
        self.hub, self.id, self.sock = hub, cid, sock
        self.q = queue.Queue(QUEUE_MAX)
        self.closed = threading.Event()

    def offer(self, text):
        if self.closed.is_set():
            return
        try:
            self.q.put_nowait((0x1, text))
        except queue.Full:
            self.close()

    def pong(self, payload):
        with contextlib.suppress(queue.Full):
            self.q.put_nowait((0xA, payload))

    def writer(self):
        while not self.closed.is_set():
            try:
                opcode, payload = self.q.get(timeout=1.0)
            except queue.Empty:
                continue
            try:
                self.sock.sendall(_ws_frame(opcode, payload, masked=False))
            except OSError:
                break
        self.close()

    def close(self, code=1001):
        if self.closed.is_set():
            return
        self.closed.set()
        with contextlib.suppress(OSError, ValueError):
            if select.select([], [self.sock], [], 0)[1]:   # never wait here: a browser that does not read would hold the caller, the machine's one reader
                self.sock.sendall(_ws_frame(0x8, code.to_bytes(2, 'big'), masked=False))
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.hub.remove(self)


class Hub:
    """The browsers' sockets and the one upstream link they share. It is a watcher of the link: every message the machine sends passes through on_message."""

    def __init__(self, link):
        self.link = link
        self.lock = threading.Lock()
        self.clients = {}
        self.next_id = 1
        link.watchers.append(self.on_message)
        link.down_watchers.append(self.close_all)   # the machine went away: the browsers' interface reconnects by itself (1012)

    def detach(self):
        with contextlib.suppress(ValueError):
            self.link.watchers.remove(self.on_message)
        with contextlib.suppress(ValueError):
            self.link.down_watchers.remove(self.close_all)
        self.close_all()

    def add(self, sock):
        with self.lock:
            if len(self.clients) >= MAX_CLIENTS:
                return None
            client = Client(self, self.next_id, sock)
            self.next_id += 1
            self.clients[client.id] = client
            return client

    def remove(self, client):
        with self.lock:
            self.clients.pop(client.id, None)

    def count(self):
        with self.lock:
            return len(self.clients)

    def close_all(self, code=1012):
        with self.lock:
            clients = list(self.clients.values())
        for c in clients:
            c.close(code)

    def on_message(self, msg):
        if not self.clients or not isinstance(msg, dict):   # (no browsers: nothing to lock or copy for the machine's ~2 messages a second)
            return
        with self.lock:
            clients = dict(self.clients)
        rid = msg.get('rid')
        if rid is not None:
            m = RID_RE.match(str(rid))
            owner = clients.get(int(m.group(1))) if m else None   # a rid that is not a browser's (BenchMate's own, diag-...) goes nowhere
            if owner:
                owner.offer(wire_json({**msg, 'rid': m.group(2)}))
            return
        text = wire_json(msg)
        for c in clients.values():
            c.offer(text)


class ProxyHandler(BaseHTTPRequestHandler):
    server_version = 'BenchMateProxy'
    sys_version = ''
    protocol_version = 'HTTP/1.0'      # one request per connection, the body streams to the end: simple and enough for the machine's pages
    timeout = 30                       # seconds per socket read, as on the app's port: a silent or stalled client frees its thread

    def log_message(self, *args):
        pass

    def do_GET(self):
        self._route()

    do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = do_GET

    def _route(self):
        why = origin_guard.refuse_client(self.client_address[0], self.headers) or origin_guard.refuse_host(self.headers)   # only the allowed networks; DNS rebinding: a name from the internet as Host
        if why:
            return self._fail(403, why)
        if self.path.split('?', 1)[0] == '/ws' and 'websocket' in self.headers.get('Upgrade', '').lower():
            self._websocket()
        else:
            self._forward()

    def _fail(self, status, text):
        body = (f'<!doctype html><meta charset="utf-8"><title>BenchMate</title><body style="font:16px system-ui;margin:2em;max-width:42em">'
                f'<h1>BenchMate: {status}</h1><p>{text}</p></body>').encode('utf-8')
        self.close_connection = True
        with contextlib.suppress(ValueError, OSError):   # read a small request body first: answering with it unread makes some stacks (Windows) reset the connection
            length = int(self.headers.get('Content-Length') or 0)
            if 0 < length <= 65536:
                self.rfile.read(length)
        with contextlib.suppress(OSError):
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

    # -- HTTP ---------------------------------------------------------------------------------------------------
    def _forward(self):
        owner = self.server.owner
        host = owner.host_fn()
        if not host:
            return self._fail(503, 'No GaggiMate address is saved yet. Set it in BenchMate: Settings, GaggiMate.')
        scheme, mhost, port = machine_target(host) or ('http', host, 80)   # (an address without a host name fails to resolve below, in words)
        link_events.EVENTS.note_request('proxy', self.path)
        why = origin_guard.refuse_write(self.command, self.headers)   # a write must come from this port's own page
        if why:
            return self._fail(403, why)
        if self.headers.get('Transfer-Encoding', '').lower() == 'chunked':
            return self._fail(411, 'A chunked upload is not supported here.')
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            return self._fail(400, 'Bad Content-Length.')
        upload = self.command in ('POST', 'PUT', 'PATCH')
        conn = None
        sent = False
        try:
            net_guard.check(mhost)
            ip, why = resolve_target(mhost, port)
            if why:
                return self._fail(403, why)
            if scheme == 'https':
                conn = _PinnedHTTPSConnection(mhost, ip, port, timeout=CONNECT_S)   # the checked address; the certificate is checked against the name
            else:
                conn = http.client.HTTPConnection(ip, port, timeout=CONNECT_S)   # the address that was checked is the one connected to
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            mauth = mhost if port in (80, 443) else f'{mhost}:{port}'   # the machine's own address as it names itself
            conn.putheader('Host', mauth)
            for k, v in self.headers.items():
                if k.lower() not in HOP_BY_HOP and k.lower() != 'host':
                    conn.putheader(k, v)
            conn.putheader('Connection', 'close')
            conn.endheaders()
            if conn.sock is not None:
                conn.sock.settimeout(UPLOAD_S if upload else READ_S)
            left = length
            while left > 0:
                chunk = self.rfile.read(min(65536, left))
                if not chunk:
                    break
                conn.send(chunk)
                left -= len(chunk)
            resp = conn.getresponse()
            self.close_connection = True
            self.send_response_only(resp.status, resp.reason)
            for k, v in resp.getheaders():
                kl = k.lower()
                if kl in HOP_BY_HOP:
                    continue
                if kl == 'location':
                    v = v.replace(f'//{mauth}', f'//{self.headers.get("Host", mauth)}', 1)   # a redirect to the machine's address stays on the proxy
                self.send_header(k, v)
            self.send_header('X-Frame-Options', 'DENY')   # the machine's page may not be framed by another site (clickjacking)
            self.end_headers()
            sent = True
            if self.command != 'HEAD' and resp.status not in (204, 304):
                while True:
                    data = resp.read(16384)
                    if not data:
                        break
                    self.wfile.write(data)
        except (OSError, http.client.HTTPException) as e:
            if not sent:
                self._fail(502, f'BenchMate could not reach the GaggiMate at {mhost}: {e.__class__.__name__}'
                                f'{(": " + str(e)) if str(e) else ""}. Is the machine switched on, and is its address right (Settings, GaggiMate)?')
        finally:
            if conn is not None:
                with contextlib.suppress(Exception):
                    conn.close()

    # -- websocket ------------------------------------------------------------------------------------------------
    def _websocket(self):
        owner = self.server.owner
        key = self.headers.get('Sec-WebSocket-Key')
        if not key or self.headers.get('Sec-WebSocket-Version') != '13':
            return self._fail(400, 'Not a websocket opening request.')
        why = origin_guard.refuse_cross_site(self.headers)   # a websocket is not bound by the same-origin policy: only this port's own page may open one
        if why:
            return self._fail(403, why)
        target = machine_target(owner.host_fn())
        if not target:
            return self._fail(503, 'No GaggiMate address is saved yet. Set it in BenchMate: Settings, GaggiMate.')
        why = resolve_target(*target[1:])[1]
        if why:
            return self._fail(403, why)
        try:
            owner.link.ensure()   # the shared upstream socket: opened here when it is not up
        except Exception as e:
            return self._fail(503, f'The GaggiMate is not reachable right now ({e.__class__.__name__}); the interface will retry.')
        sock = self.connection
        client = owner.hub.add(sock)
        if client is None:
            return self._fail(503, 'Too many browsers are connected through BenchMate.')
        self.close_connection = True
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode('ascii')).digest()).decode('ascii')
        try:
            sock.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                          f'Sec-WebSocket-Accept: {accept}\r\n\r\n').encode('ascii'))
        except OSError:
            client.close()
            return
        snapshot = dict(owner.link.status)
        if snapshot:
            client.offer(wire_json({'tp': 'evt:status', **snapshot}))   # the state so far, like the firmware's own snapshot
        threading.Thread(target=client.writer, daemon=True, name='proxy-ws-writer').start()
        state = {}
        try:
            while not client.closed.is_set():
                if not select.select([sock], [], [], 1.0)[0]:
                    continue
                sock.settimeout(10)
                text = _frame_text(sock, state, MAX_MESSAGE)
                sock.settimeout(None)
                if text is None:
                    break
                if isinstance(text, tuple):
                    client.pong(text[1])
                    continue
                if text:
                    owner.forward(client, text)
        except Exception:
            pass
        finally:
            client.close(1000)


class ProxyServer:
    """The second port: start / stop it at run time (Settings). Reads only the saved machine address; the link is the shared MachineLink."""

    def __init__(self, link, host_fn, bind, port):
        self.link, self.host_fn, self.bind, self.port = link, host_fn, bind, port
        self.enabled = False
        self.error = None
        self.httpd = None
        self.hub = None
        self.thread = None
        self.lock = threading.Lock()

    def start(self):
        with self.lock:
            if self.httpd is not None:
                return
            try:
                httpd = ThreadingHTTPServer((self.bind, self.port), ProxyHandler)
            except OSError as e:
                self.error = f'port {self.port} is not available ({e.strerror or e})'
                raise
            httpd.daemon_threads = True
            httpd.owner = self
            self.httpd, self.hub, self.error = httpd, Hub(self.link), None
            self.thread = threading.Thread(target=httpd.serve_forever, daemon=True, name='gm-proxy')
            self.thread.start()

    def stop(self):
        with self.lock:
            httpd, hub, thread = self.httpd, self.hub, self.thread
            self.httpd = self.hub = self.thread = None
        if httpd is None:
            return
        httpd.shutdown()
        httpd.server_close()
        hub.detach()
        if thread:
            thread.join(2)

    def set_enabled(self, on):
        self.enabled = bool(on)
        if on:
            with contextlib.suppress(OSError):
                self.start()      # a busy port is reported in status()['error']
        else:
            self.error = None
            self.stop()

    def forward(self, client, text):
        """One browser message to the machine, its rid made the browser's own."""
        try:
            msg = json.loads(text)
        except ValueError:
            return
        if not isinstance(msg, dict) or not isinstance(msg.get('tp'), str):
            return
        if msg.get('rid') is not None:
            msg['rid'] = f'px{client.id}.{msg["rid"]}'
        try:
            self.link.send_raw(msg)
        except Exception:
            client.close(1013)   # the machine is not there: the interface tries again

    def target_error(self):
        """Why the proxy would refuse the saved machine address (None when it is fine or none is saved)."""
        target = machine_target(self.host_fn())
        return resolve_target(*target[1:])[1] if target else None

    def status(self):
        return {'enabled': self.enabled, 'running': self.httpd is not None, 'port': self.port,
                'clients': self.hub.count() if self.hub else 0, 'error': self.error, 'target_error': self.target_error()}
