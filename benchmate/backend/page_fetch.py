"""Fetching one public web page for the bean import (split out of bean_import.py in 1.5.22).

Standard library only. `fetch_page` / `fetch_resource` download one public page or picture with the SSRF guards: the host is resolved and checked to be a
public address, the connection is pinned to that address, redirects are followed and checked again, the size is capped. Nothing here knows what a bean is."""
from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import zlib
from urllib.parse import urljoin, urlsplit

import net_guard


MAX_PAGE_BYTES = 3 * 1024 * 1024


FETCH_TIMEOUT_S = 12.0


MAX_REDIRECTS = 5


USER_AGENT = 'Mozilla/5.0 (compatible; GaggiMateDiagnostics/1.5; coffee bean import)'


class BeanImportError(Exception):
    """The page could not be fetched or read; the message is shown to the user."""


# --------------------------------------------------------------------------- fetching

def _check_public_host(host, port):
    """Resolve host and refuse anything that is not a public (global) address."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BeanImportError(f'cannot resolve {host}: {exc.strerror or exc}') from exc
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%', 1)[0])
        if not ip.is_global or ip.is_multicast:
            raise BeanImportError(f'{host} points to a local or private address ({ip}); only public web pages can be imported')
        addresses.append(str(ip))
    if not addresses:
        raise BeanImportError(f'cannot resolve {host}')
    return addresses[0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """Connects to an address checked in advance, so DNS cannot change between check and use."""

    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        net_guard.check(self._ip)
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        net_guard.check(self._ip)
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _decode(body, content_type):
    m = re.search(r'charset=([\w-]+)', content_type or '', re.I)
    charset = m.group(1) if m else None
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', body[:4096], re.I)
        charset = m.group(1).decode('ascii', 'ignore') if m else 'utf-8'
    try:
        return body.decode(charset, errors='replace')
    except LookupError:
        return body.decode('utf-8', errors='replace')


def _inflate(body, encoding, max_bytes, too_big):
    """The body of a gzip / deflate answer, at most 4 x max_bytes: a small gzip may expand to gigabytes."""
    if encoding not in ('gzip', 'deflate'):
        return body
    d = zlib.decompressobj(31 if encoding == 'gzip' else 15)
    try:
        out = d.decompress(body, max_bytes * 4)
    except zlib.error:
        if encoding == 'gzip':
            raise
        d = zlib.decompressobj(-15)   # a raw deflate stream
        out = d.decompress(body, max_bytes * 4)
    if d.unconsumed_tail:
        raise BeanImportError(too_big)
    return out


def fetch_resource(url, *, accept, max_bytes, type_ok, not_ok, too_big, timeout=FETCH_TIMEOUT_S):
    """Download one public web resource (SSRF guards, pinned address, redirects followed). Returns (final_url, body, content_type).
    `type_ok(content_type)` says whether the answer is the kind wanted; `not_ok(content_type)` is the message when it is not,
    `too_big` the message over `max_bytes`. Raises BeanImportError."""
    url = (url or '').strip()
    if not re.match(r'^https?://', url, re.I):
        url = 'https://' + url if url and '://' not in url else url
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise BeanImportError('enter a web address starting with http:// or https://')
        if parts.username or parts.password:
            raise BeanImportError('web addresses with a user name or password are not supported')
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        ip = _check_public_host(parts.hostname, port)
        conn_cls = _PinnedHTTPSConnection if parts.scheme == 'https' else _PinnedHTTPConnection
        conn = conn_cls(parts.hostname, ip, port, timeout)
        path = (parts.path or '/') + (f'?{parts.query}' if parts.query else '')
        try:
            conn.request('GET', path, headers={
                'Host': parts.netloc.rsplit('@', 1)[-1],
                'User-Agent': USER_AGENT,
                'Accept': accept,
                'Accept-Language': 'en,hu;q=0.8',
                'Accept-Encoding': 'gzip, deflate',
            })
            resp = conn.getresponse()
            if resp.status in (301, 302, 303, 307, 308):
                location = resp.getheader('Location')
                if not location:
                    raise BeanImportError(f'redirect without a target (HTTP {resp.status})')
                url = urljoin(url, location)
                continue
            if resp.status >= 400:
                raise BeanImportError(f'the page answered HTTP {resp.status}' + (
                    ' (the shop may block automated requests; paste the page text instead)'
                    if resp.status in (401, 403, 429, 503) else ''))
            body = resp.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise BeanImportError(too_big)
            encoding = (resp.getheader('Content-Encoding') or '').lower()
            body = _inflate(body, encoding, max_bytes, too_big)
            content_type = resp.getheader('Content-Type') or ''
            if content_type and not type_ok(content_type):
                raise BeanImportError(not_ok(content_type))
            return url, body, content_type
        except (OSError, http.client.HTTPException, zlib.error) as exc:
            if isinstance(exc, BeanImportError):
                raise
            raise BeanImportError(f'download failed: {exc}') from exc
        finally:
            conn.close()
    raise BeanImportError('too many redirects')


def fetch_page(url, timeout=FETCH_TIMEOUT_S):
    """Download one public HTML page. Returns (final_url, html). Raises BeanImportError."""
    final, body, content_type = fetch_resource(
        url, accept='text/html,application/xhtml+xml;q=0.9,*/*;q=0.5', max_bytes=MAX_PAGE_BYTES, timeout=timeout,
        type_ok=lambda ct: bool(re.search(r'html|xml|text/plain', ct, re.I)),
        not_ok=lambda ct: f'not a web page ({ct.split(";")[0]})', too_big='the page is larger than 3 MB')
    return final, _decode(body[: MAX_PAGE_BYTES * 4], content_type)
