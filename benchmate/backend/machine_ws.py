"""The machine's websocket: frames, connect, the shared MachineLink (_LINK, set by server.main) and the per-socket health and live samples."""
from __future__ import annotations

import base64
import contextlib
import json
import secrets
import select
import socket
import ssl
import struct
import threading
import time
from urllib.parse import urlparse

import net_guard
import link_events
from common import base_url, failure_place, log_failure, utc_now


def wire_json(message):
    """A message as the machine's websocket carries it (compact, not ASCII-escaped)."""
    return json.dumps(message, ensure_ascii=False, separators=(',', ':'))


def _recv_exact(sock, length):
    out = bytearray()
    while len(out) < length:
        chunk = sock.recv(length - len(out))
        if not chunk:
            raise RuntimeError('WebSocket connection closed unexpectedly')
        out.extend(chunk)
    return bytes(out)


def _ws_frame(opcode, payload, masked):
    """One final (unfragmented) frame. Client -> server frames are masked, server -> client ones not (RFC 6455)."""
    if isinstance(payload, str):
        payload = payload.encode('utf-8')
    mask_bit = 0x80 if masked else 0
    length = len(payload)
    head = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        head.append(mask_bit | length)
    elif length <= 0xFFFF:
        head.append(mask_bit | 126)
        head.extend(struct.pack('!H', length))
    else:
        head.append(mask_bit | 127)
        head.extend(struct.pack('!Q', length))
    if not masked:
        return bytes(head) + payload
    key = secrets.token_bytes(4)
    return bytes(head) + key + bytes(b ^ key[i % 4] for i, b in enumerate(payload))


def _ws_send_frame(sock, opcode, payload=b''):
    """Client -> server frame (to the machine)."""
    sock.sendall(_ws_frame(opcode, payload, masked=True))


MAX_FRAME = 8 << 20   # the largest frame read from the machine or a browser (the machine's lists are far smaller)


def _ws_recv_frame(sock):
    b1, b2 = _recv_exact(sock, 2)
    fin = bool(b1 & 0x80)
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack('!H', _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack('!Q', _recv_exact(sock, 8))[0]
    if length > MAX_FRAME:
        raise RuntimeError(f'websocket frame of {length} bytes refused')   # before reading it: a claimed multi-GB frame must not fill memory
    mask = _recv_exact(sock, 4) if masked else None
    payload = _recv_exact(sock, length) if length else b''
    if mask:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return fin, opcode, payload


def _ws_connect(host, timeout):
    """Open a raw socket to <host>/ws and complete the WebSocket opening handshake.

    Returns the connected socket with a short per-read timeout already set, so callers
    can poll `_ws_recv_frame` in a loop against their own deadline. Caller must close it
    (ideally after sending a 0x8 close frame) once done.
    """
    parsed = urlparse(base_url(host))
    secure = parsed.scheme == 'https'
    ws_host = parsed.hostname
    if not ws_host:
        raise RuntimeError('Invalid GaggiMate host')
    port = parsed.port or (443 if secure else 80)
    net_guard.check(ws_host)
    sock = socket.create_connection((ws_host, port), timeout=timeout)
    if secure:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=ws_host)
    sock.settimeout(min(0.6, timeout))
    started = time.monotonic()
    ws_key = base64.b64encode(secrets.token_bytes(16)).decode('ascii')
    host_header = ws_host if port in (80, 443) else f'{ws_host}:{port}'
    request = (
        f'GET {(parsed.path or "").rstrip("/")}/ws HTTP/1.1\r\n'
        f'Host: {host_header}\r\n'
        'Upgrade: websocket\r\n'
        'Connection: Upgrade\r\n'
        f'Sec-WebSocket-Key: {ws_key}\r\n'
        'Sec-WebSocket-Version: 13\r\n'
        '\r\n'
    ).encode('ascii')
    sock.sendall(request)
    header = bytearray()
    while not header.endswith(b'\r\n\r\n'):
        try:
            header.extend(_recv_exact(sock, 1))
        except TimeoutError:
            if time.monotonic() - started > timeout:
                raise RuntimeError('Timed out during GaggiMate WebSocket handshake') from None
            continue
        if len(header) > 16384:
            raise RuntimeError('WebSocket handshake response too large')
    status_line = bytes(header).split(b'\r\n', 1)[0]
    if b' 101 ' not in status_line:
        raise RuntimeError(f'GaggiMate WebSocket handshake failed: {status_line.decode(errors="replace")}')
    return sock


def _same_host(a, b):
    try:
        return base_url(str(a or '')).rstrip('/').lower() == base_url(str(b or '')).rstrip('/').lower()
    except Exception:
        return False


def _frame_text(sock, state, limit=None):
    """Read one frame; return a complete text message (str), ('ping', payload) for a ping,
    '' for anything else (a fragment, binary, pong), None on close or when the message grows past `limit` bytes."""
    fin, opcode, payload = _ws_recv_frame(sock)
    if limit is not None and opcode >= 0x8 and len(payload) > 125:   # RFC 6455: a control frame is never longer
        return None
    if opcode == 0x9:
        return ('ping', payload)
    if opcode == 0x8:
        return None
    if opcode in (0x1, 0x2):
        state['opcode'], state['buf'] = opcode, bytearray(payload)
    elif opcode == 0x0 and state.get('opcode') is not None:
        state['buf'].extend(payload)
    else:
        return ''
    if limit is not None and len(state['buf']) > limit:
        state.clear()
        return None
    if not fin:
        return ''
    opcode, buf = state.pop('opcode', None), state.pop('buf', b'')
    return buf.decode('utf-8', errors='replace') if opcode == 0x1 else ''


class MachineLink:
    """One long-lived /ws connection to the GaggiMate, shared by every page and request.

    The firmware keeps at most 3 websocket clients (DEFAULT_MAX_WS_CLIENTS=3) and once a
    second closes the *oldest* one when there are more (ESPAsyncWebServer cleanupClients).
    A socket per live poll / request pushed MATEbot's permanent connection out whenever the
    machine's own web UI was open too. This app now holds at most one slot: the link opens
    on first use, follows the saved address, and closes after IDLE_S without use - unless
    keep_open() holds it open (the server does: the watchers see the machine all the time).
    """

    IDLE_S = 60.0
    CONNECT_TIMEOUT = 6.0
    KEEP_CHECK_S = 1.0          # keep_open: how often it looks whether the link is still up
    KEEP_RETRY_S = (5.0, 10.0)  # keep_open: the first and the longest wait after a failed connect (a plain connect on the home network: cheap, and a machine just switched on is found within 10 s)
    # keep_open: an open socket without a single frame for this long is dead (the firmware sends evt:status about
    # every 500 ms, also in standby). A machine that rebooted or lost its Wi-Fi without closing the connection
    # leaves such a socket behind; nothing is sent on an idle link, so only the silence shows it.
    STALE_S = 10.0

    def __init__(self, host_fn):
        self.host_fn = host_fn            # -> the saved machine address
        self.cond = threading.Condition()  # guards everything below
        self.connect_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.sock = None
        self.host = None
        self.gen = 0
        self.status = {}
        self.status_count = 0
        self.ota_progress = None
        self.pending = {}                 # rid -> {'tp': response type, 'msg': dict | None, 'error': str | None}
        self.listeners = []               # callables(msg) for sampling (health check); keep the link open
        self.watchers = []                # callables(msg) that only look while it is open (BrewEndSync)
        self.down_watchers = []           # callables() told, on the thread that noticed, when an open connection is gone (the proxy closes its browsers)
        self.last_used = 0.0
        self.keep = False                 # keep_open(): never idle out, reconnect after a drop
        self.on_up = None                 # callable() told, on its own thread, the moment a connection is open (the bot's "back online")
        self.last_rx = 0.0                # monotonic time of the last frame from the machine (or of the connect)

    # -- connection ----------------------------------------------------------
    def keep_open(self):
        """Hold the link open while the machine answers, without any page using it,
        so the watchers (chart history, heat-up, brew-end sync) never miss a stretch. Still one slot:
        it reconnects on the same link, following the saved address; an unreachable machine is
        tried again after KEEP_RETRY_S, doubling up to the longest."""
        if self.keep:
            return
        self.keep = True
        threading.Thread(target=self._keeper, daemon=True, name='gaggimate-keeper').start()

    def stop_keeping(self):
        self.keep = False

    def fresh(self, within=None):
        """The link is open and the machine sent something within `within` seconds (default STALE_S)."""
        with self.cond:
            return self.sock is not None and time.monotonic() - self.last_rx <= (self.STALE_S if within is None else within)

    def _keeper(self):
        first, longest = self.KEEP_RETRY_S
        wait = first
        while self.keep:
            with self.cond:
                up = self.sock is not None and _same_host(self.host, self.host_fn())
                silent = up and time.monotonic() - self.last_rx > self.STALE_S
            if silent:
                print(f'[link] no message from GaggiMate for {self.STALE_S:g} s: reconnecting', flush=True)
                link_events.EVENTS.stale(self.STALE_S)
                self.close()  # a dead socket; the next round opens a new one
                continue
            if up:
                time.sleep(self.KEEP_CHECK_S)
                continue
            try:
                self._ensure()
                wait = first
            except Exception:
                time.sleep(wait)
                wait = min(wait * 2, longest)


    def _ensure(self):
        host = self.host_fn()
        with self.connect_lock:
            with self.cond:
                self.last_used = time.monotonic()
                if self.sock is not None and _same_host(self.host, host):
                    return
            self.close()
            sock = _ws_connect(host, self.CONNECT_TIMEOUT)
            with self.cond:
                self.gen += 1
                self.sock, self.host = sock, host
                self.status, self.status_count, self.ota_progress = {}, 0, None
                self.last_rx = time.monotonic()  # a new socket gets STALE_S to say something
                gen = self.gen
            threading.Thread(target=self._reader, args=(sock, gen), daemon=True, name='gaggimate-link').start()
        self._announce_up()

    def _announce_up(self):
        callback = self.on_up
        if not callback:
            return

        def run():
            try:
                callback()
            except Exception as e:  # the type only; the link must never depend on its listener
                print(f'[link] the up callback failed ({type(e).__name__})', flush=True)
        threading.Thread(target=run, daemon=True, name='gaggimate-up').start()

    def close(self):
        with self.cond:
            sock, self.sock = self.sock, None
            self._fail_pending('connection to GaggiMate closed')
            self.cond.notify_all()
        if sock is not None:
            with self.send_lock:
                _ws_close(sock)
            self._announce_down()

    def _announce_down(self):
        # on its own thread like _announce_up: a watcher that writes to a slow browser must not stall the thread that noticed the drop
        def run():
            for fn in list(self.down_watchers):
                with contextlib.suppress(Exception):
                    fn()
        threading.Thread(target=run, daemon=True, name='gaggimate-down').start()

    def ensure(self):
        """Open the link when it is not up (the proxy needs the shared socket before it accepts a browser); raises when the machine is not reachable."""
        self._ensure()

    def send_raw(self, message):
        """Send one message to the machine as it is (the proxy's browser requests, their rids already made unique); raises when there is no link."""
        self._ensure()
        self._send(message)
        with self.cond:
            self.last_used = time.monotonic()

    def _fail_pending(self, why):
        for waiter in self.pending.values():
            if waiter['msg'] is None and waiter['error'] is None:
                waiter['error'] = why

    def _send(self, message):
        with self.cond:
            sock = self.sock
        if sock is None:
            raise RuntimeError('not connected to GaggiMate')
        with self.send_lock:
            _ws_send_frame(sock, 0x1, wire_json(message))

    def _reader(self, sock, gen):
        state = {}
        try:
            while True:
                with self.cond:
                    if self.gen != gen or self.sock is not sock:
                        return
                    idle = (not self.keep and time.monotonic() - self.last_used > self.IDLE_S
                            and not self.listeners and not self.pending)
                if idle:
                    break
                pending_tls = isinstance(sock, ssl.SSLSocket) and sock.pending()
                if not pending_tls and not select.select([sock], [], [], 1.0)[0]:
                    continue
                sock.settimeout(10)  # a frame has started: read it whole
                text = _frame_text(sock, state)
                if text is None:
                    break
                now = time.monotonic()
                quiet, self.last_rx = now - self.last_rx, now   # any frame (status, answer, ping) shows the machine is there
                silent = quiet >= link_events.GAP_S   # the machine was silent this long: the connection log says for how long, whether BenchMate was held up too, and how the controller link is
                if isinstance(text, tuple):
                    with self.send_lock:
                        _ws_send_frame(sock, 0xA, text[1])
                    if silent:
                        link_events.EVENTS.gap(quiet, now)
                    continue
                msg = None
                if text:
                    try:
                        msg = json.loads(text)
                    except ValueError:
                        msg = None
                if msg is not None:
                    self._dispatch(msg)   # (first: the frame that ends a silence carries the controller link as it is after it)
                if silent:
                    link_events.EVENTS.gap(quiet, now)
        except Exception as e:
            with self.cond:
                own = self.gen == gen and self.sock is sock   # False when close() or a newer link took this socket away on purpose: nothing to explain then
            if own:
                log_failure('link', e, once=False)   # the link went by itself (the keeper reconnects): the type and place say why
                link_events.EVENTS.drop(f'{type(e).__name__} at {failure_place(e)}')
        finally:
            went = False
            with self.cond:
                if self.gen == gen and self.sock is sock:
                    self.sock = None
                    went = True
                    self._fail_pending('connection to GaggiMate closed')
                self.cond.notify_all()
            with contextlib.suppress(Exception):
                sock.close()
            if went:
                self._announce_down()

    def _dispatch(self, msg):
        tp = msg.get('tp')
        with self.cond:
            if tp == 'evt:status':
                self.status.update(msg)
                self.status_count += 1
                link_events.EVENTS.note_link(msg)   # the controller link facts of firmware 1.10.0 (lnk, rssi, lat, rtx), for the connection log
            elif tp == 'evt:ota-progress':
                self.ota_progress = _ota_progress(msg)
            rid = msg.get('rid')
            for key, waiter in self.pending.items():
                if waiter['msg'] is None and waiter['tp'] == tp and (not rid or rid == key):
                    waiter['msg'] = msg
                    break
            listeners = list(self.listeners) + list(self.watchers)
            self.cond.notify_all()
        for fn in listeners:
            with contextlib.suppress(Exception):
                fn(msg)

    # -- what the endpoints use ---------------------------------------------------
    def request(self, message, response_tp, timeout=8):
        """Like _ws_request: send with a fresh rid, return the matching response."""
        self._ensure()
        rid = 'diag-' + secrets.token_hex(6)
        waiter = {'tp': response_tp, 'msg': None, 'error': None}
        with self.cond:
            self.pending[rid] = waiter
        try:
            self._send({**message, 'rid': rid})
            deadline = time.monotonic() + timeout
            with self.cond:
                while waiter['msg'] is None and waiter['error'] is None:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise RuntimeError(f'Timed out waiting for GaggiMate {response_tp}')
                    self.cond.wait(left)
            if waiter['error']:
                raise RuntimeError(waiter['error'])
            msg = waiter['msg']
            if msg.get('error'):
                raise RuntimeError(f"GaggiMate profile API error: {msg['error']}")
            return msg
        finally:
            with self.cond:
                self.pending.pop(rid, None)
                self.last_used = time.monotonic()

    def live_status(self, sample_seconds=0.8, timeout=4, after=None):
        """The machine's current merged evt:status (same shape as fetch_live_status).
        Waits for at least one fresh frame, so a stale link is never reported as live.
        `after` (the `seq` of an earlier answer): return as soon as a frame newer than that one is there, without sampling."""
        started = time.monotonic()
        self._ensure()
        with self.cond:
            seen = self.status_count if after is None else after
            deadline = started + (max(0.3, min(sample_seconds, timeout)) if after is None else 0)
            hard = started + timeout
            while self.sock is not None:
                now = time.monotonic()
                fresh = self.status_count > seen
                if (fresh and now >= deadline) or now >= hard:
                    break
                self.cond.wait(max(0.05, (deadline if not fresh or now < deadline else hard) - now))
            count = self.status_count - seen
            seq = self.status_count
            status = {k: v for k, v in self.status.items() if k not in ('tp', 'rid')}
            ota_progress = self.ota_progress
            self.last_used = time.monotonic()
        return {
            'connected': count > 0,
            'host': base_url(self.host or self.host_fn()).rstrip('/'),
            'sample_window_s': round(time.monotonic() - started, 2),
            'message_count': count,
            'seq': seq,
            'status': status,
            'ota_progress': ota_progress,
            'generated_at_utc': utc_now(),
            'passive': True,
            'shared_connection': True,
        }

    def health_sample(self, sample_seconds=8.0, timeout=10):
        """Same result as fetch_machine_health, sampled on the shared connection."""
        started = time.monotonic()
        self._ensure()
        statuses, box = [], {'ota': None, 'ota_progress': None}

        def listen(msg):
            tp = msg.get('tp')
            if tp == 'evt:status':
                statuses.append(_status_sample(msg, started))
            elif tp == 'res:ota-settings':
                box['ota'] = _ota_settings(msg)
            elif tp == 'evt:ota-progress':
                box['ota_progress'] = _ota_progress(msg)

        with self.cond:
            self.listeners.append(listen)
        try:
            self._send({'tp': 'req:ota-settings'})  # read-only, documented
            deadline = started + max(1.0, sample_seconds)
            hard = started + max(timeout, sample_seconds + 2)
            with self.cond:
                while self.sock is not None:
                    now = time.monotonic()
                    if now >= hard or (now >= deadline and box['ota'] is not None and len(statuses) >= 4):
                        break
                    self.cond.wait(0.25)
                connected = self.sock is not None or bool(statuses)
        finally:
            with self.cond:
                self.listeners.remove(listen)
                self.last_used = time.monotonic()
        if not connected:
            raise RuntimeError('WebSocket connection closed unexpectedly')
        return {
            'connected': True,
            'host': base_url(self.host or self.host_fn()).rstrip('/'),
            'sample_window_s': round(time.monotonic() - started, 2),
            'status_samples': statuses,
            'ota': box['ota'],
            'ota_progress': box['ota_progress'],
            'generated_at_utc': utc_now(),
            'passive': True,
            'shared_connection': True,
        }


_LINK = None  # set by main(): requests to the saved machine go through it


def _ws_request(host, message, response_tp, timeout=8):
    """Send one JSON request over GaggiMate's /ws API and return the matching response.

    A fresh `rid` is attached to `message`; the first text message whose `tp` equals
    `response_tp` (and whose `rid` matches, when the firmware echoes it) is returned.
    An `error` field in that response is raised as RuntimeError.
    Requests to the saved machine go over the shared MachineLink (one websocket slot).
    """
    if _LINK is not None and _same_host(host, _LINK.host_fn()):
        return _LINK.request(message, response_tp, timeout=timeout)
    sock = _ws_connect(host, timeout)
    sock.settimeout(timeout)  # read whole frames; the deadline below bounds the wait
    try:
        rid = 'diag-' + secrets.token_hex(6)
        _ws_send_frame(sock, 0x1, json.dumps({**message, 'rid': rid}, ensure_ascii=False, separators=(',', ':')))
        deadline = time.monotonic() + timeout
        for msg in _ws_messages(sock, deadline):
            if msg.get('tp') == response_tp and (not msg.get('rid') or msg.get('rid') == rid):
                if msg.get('error'):
                    raise RuntimeError(f"GaggiMate profile API error: {msg['error']}")
                return msg
        if time.monotonic() < deadline:
            raise RuntimeError(f'GaggiMate closed WebSocket before {response_tp} response')
        raise RuntimeError(f'Timed out waiting for GaggiMate {response_tp}')
    finally:
        _ws_close(sock)


def _ws_messages(sock, deadline, done=None):
    """Yield every JSON message (dict) the machine sends until `deadline` (monotonic), until it
    closes, or until `done()` is true. Pings are answered; a read timeout just checks again."""
    state = {}
    while time.monotonic() < deadline and not (done and done()):
        try:
            text = _frame_text(sock, state)
        except TimeoutError:
            continue
        if text is None:
            return
        if isinstance(text, tuple):
            _ws_send_frame(sock, 0xA, text[1])
            continue
        if not text:
            continue
        try:
            msg = json.loads(text)
        except ValueError:
            continue
        if isinstance(msg, dict):
            yield msg


def _ws_close(sock):
    """Send a close frame (best effort) and close the socket."""
    with contextlib.suppress(Exception):
        _ws_send_frame(sock, 0x8, b'')
    with contextlib.suppress(Exception):
        sock.close()


def _status_sample(msg, started):
    """One evt:status frame as a health-check sample."""
    return {
        't_s': round(time.monotonic() - started, 3),
        'ct': msg.get('ct'), 'tt': msg.get('tt'),
        'pr': msg.get('pr'), 'fl': msg.get('fl'), 'pt': msg.get('pt'),
        'm': msg.get('m'), 'p': msg.get('p'),
        'cp': msg.get('cp'), 'cd': msg.get('cd'),
        # warn/sys only arrive on the slow state frame (1.9.0+); absent on fast telemetry frames.
        'warn': msg.get('warn'), 'sys': msg.get('sys'),
        # the controller link (firmware 1.10.0): lnk ble / uart / none, rssi (dBm, BLE only), lat (round trip ms, -1 until measured), rtx (frames resent since boot)
        'lnk': msg.get('lnk'), 'rssi': msg.get('rssi'), 'lat': msg.get('lat'), 'rtx': msg.get('rtx'),
    }


def _ota_settings(msg):
    return {k: msg.get(k) for k in (
        'latestVersion', 'displayVersion', 'controllerVersion', 'hardware',
        'displayUpdateAvailable', 'controllerUpdateAvailable', 'channel', 'updating',
        # the machine's own storage (LittleFS: profiles and shot history) and memory, in the same answer (1.9.0+)
        # the display's uptime (s), the reason of its last restart (esp_reset_reason) and its addresses (nightly after 1.10.0-20)
        'displayUptime', 'displayResetReason', 'displayIPAddress', 'displayAPAddress',
        'spiffsTotal', 'spiffsUsed', 'spiffsFree', 'spiffsUsedPct', 'heapFree', 'heapLargest', 'heapTotal', 'controllerTaskHealth', 'uiTaskHealth')}


def _ota_progress(msg):
    # phase: 0 idle, 1 display fw, 2 display fs (unused), 3 controller fw,
    # 4 finished, 5 failed (device keeps its current firmware).
    return {k: msg.get(k) for k in ('phase', 'progress')}


def fetch_machine_health(host, timeout=6, sample_seconds=8.0):
    """Passive machine-health snapshot from documented GaggiMate WebSocket events.

    This never starts the pump/heater or changes machine settings. It listens for
    evt:status and requests OTA metadata so diagnostics can assess connection,
    idle pressure zero/noise and firmware state safely.
    """
    sock = _ws_connect(host, timeout)
    started = time.monotonic()
    try:
        # OTA request is read-only and documented by GaggiMate's WebSocket API.
        _ws_send_frame(sock, 0x1, json.dumps({'tp': 'req:ota-settings'}, separators=(',', ':')))
        statuses, box = [], {'ota': None, 'ota_progress': None}
        deadline = started + max(1.0, sample_seconds)

        def done():
            return time.monotonic() >= deadline and box['ota'] is not None and len(statuses) >= 4

        for msg in _ws_messages(sock, started + timeout, done):
            tp = msg.get('tp')
            if tp == 'evt:status':
                statuses.append(_status_sample(msg, started))
            elif tp == 'res:ota-settings':
                box['ota'] = _ota_settings(msg)
            elif tp == 'evt:ota-progress':
                box['ota_progress'] = _ota_progress(msg)
        return {
            'connected': True,
            'host': base_url(host).rstrip('/'),
            'sample_window_s': round(time.monotonic() - started, 2),
            'status_samples': statuses,
            'ota': box['ota'],
            'ota_progress': box['ota_progress'],
            'generated_at_utc': utc_now(),
            'passive': True,
        }
    finally:
        _ws_close(sock)


def fetch_live_status(host, timeout=4, sample_seconds=1.5):
    """Passive live-telemetry snapshot from documented GaggiMate evt:status events.

    Never sends anything other than the WebSocket handshake — no commands, no writes.
    Every evt:status message received during the sample window is shallow-merged into
    one dict, last value wins. This is what makes a single code path work across both
    supported firmware lines without version branching: the 1.8.x line sends one
    combined evt:status message with every field, while 1.9.0 / gaggimate-master splits the
    same fields across two separate evt:status messages (a slow one on state change,
    a fast one every ~500ms) - merging whatever arrives during the window reassembles
    either shape into the same result.
    """
    sock = _ws_connect(host, timeout)
    started = time.monotonic()
    try:
        combined, counter, ota_progress = {}, {'n': 0}, None
        deadline = started + max(0.5, sample_seconds)

        def done():
            return time.monotonic() >= deadline and counter['n'] > 0

        for msg in _ws_messages(sock, started + timeout, done):
            tp = msg.get('tp')
            if tp == 'evt:status':
                combined.update(msg)
                counter['n'] += 1
            elif tp == 'evt:ota-progress':
                ota_progress = _ota_progress(msg)
        combined.pop('tp', None)
        combined.pop('rid', None)
        return {
            'connected': counter['n'] > 0,
            'host': base_url(host).rstrip('/'),
            'sample_window_s': round(time.monotonic() - started, 2),
            'message_count': counter['n'],
            'status': combined,
            'ota_progress': ota_progress,
            'generated_at_utc': utc_now(),
            'passive': True,
        }
    finally:
        _ws_close(sock)
