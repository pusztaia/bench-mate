"""Cross-site request checks (1.5.15): a web page from another site must not be able to make a visitor's browser act on BenchMate or on the machine.

BenchMate has no login (a home-network tool), so the browser's own rules are what keep a page you happened to open on the internet from using it: a
cross-site POST with a `text/plain` body is a CORS "simple request" that needs no preflight and is sent anyway, and a WebSocket is not subject to the
same-origin policy at all. Both carry an `Origin` header (and `Sec-Fetch-Site`), which this module checks:

  - `refuse_cross_site(headers)`: a reason when the request comes from another origin. No Origin (curl, a script, the Telegram bot) passes: those are not a
    browser acting for a web page. The origin must name the host and port the request was addressed to (the `Host` header; a reverse proxy such as
    nginx-proxy-manager keeps it as `$host`, and a port left out means 80 / 443 by the origin's scheme), or be listed in BENCHMATE_ALLOWED_ORIGINS
    (comma separated, e.g. `https://benchmate.example`).
  - `refuse_body_type(headers)`: a reason when a request with a body is not `application/json` (every POST of this app is JSON).

  - `refuse_host(headers)` (1.5.18): a reason when the `Host` is a name from the internet. DNS rebinding makes a page from `evil.example` (whose name then
    resolves to this computer) talk to BenchMate as same-origin, and Origin == Host cannot see it; but the browser still sends the attacker's name as
    Host. So only an IP address, `localhost`, a name without a dot (a container or LAN host name) and the home-network endings (.local .lan .home.arpa
    .internal .localdomain) pass; any other name, such as the one nginx-proxy-manager forwards, must be listed in BENCHMATE_ALLOWED_HOSTS
    (comma separated; `benchmate.box`, or a leading dot for every name under it: `.box`)."""
from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlparse

DEFAULT_PORT = {'http': 80, 'https': 443, 'ws': 80, 'wss': 443}
ENV_ALLOWED = 'BENCHMATE_ALLOWED_ORIGINS'
ENV_HOSTS = 'BENCHMATE_ALLOWED_HOSTS'
ENV_NETS = 'BENCHMATE_ALLOWED_NETS'
ENV_PROXIES = 'BENCHMATE_TRUSTED_PROXIES'   # reverse proxies (CIDRs) whose X-Real-IP / X-Forwarded-For names the client
DEFAULT_NETS = '10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7,fe80::/10'   # private networks; narrow it with the variable (e.g. one LAN and a VPN)
HOME_ENDINGS = ('.local', '.lan', '.home.arpa', '.internal', '.localdomain')


def allowed_origins():
    return {o.strip().rstrip('/').lower() for o in os.environ.get(ENV_ALLOWED, '').split(',') if o.strip()}


def refuse_cross_site(headers):
    """None when the request may go on, else a short reason (answer 403)."""
    origin = headers.get('Origin')
    if origin is not None:
        origin = origin.strip()
        if origin.rstrip('/').lower() in allowed_origins():
            return None
        try:
            o = urlparse(origin)
            host, port = o.hostname, o.port
            scheme = o.scheme.lower()
            req = urlparse('//' + (headers.get('Host') or '').strip())
            req_host, req_port = req.hostname, req.port
        except ValueError:
            return 'cross-site request refused (unreadable Origin)'
        if scheme not in DEFAULT_PORT or not host:
            return 'cross-site request refused (Origin is not a web page)'
        port = port or DEFAULT_PORT[scheme]
        req_port = req_port or DEFAULT_PORT[scheme]
        if not req_host or host.lower().rstrip('.') != req_host.lower().rstrip('.') or port != req_port:
            return 'cross-site request refused (the page is from another address)'
    site = (headers.get('Sec-Fetch-Site') or '').strip().lower()
    if site not in ('', 'same-origin', 'none'):
        return 'cross-site request refused (Sec-Fetch-Site: ' + site[:20] + ')'
    return None


def allowed_hosts():
    return {o.strip().lower().rstrip('.') for o in os.environ.get(ENV_HOSTS, '').split(',') if o.strip()}


def refuse_host(headers):
    """None when the Host names this computer by an address or a home-network name (or is absent, as in an old HTTP/1.0 client), else a reason (answer 403)."""
    raw = (headers.get('Host') or '').strip()
    if not raw:
        return None
    try:
        name = urlparse('//' + raw).hostname
    except ValueError:
        return 'host name refused (unreadable Host)'
    name = (name or '').lower().rstrip('.')
    if not name:
        return 'host name refused (unreadable Host)'
    try:
        ipaddress.ip_address(name)
        return None
    except ValueError:
        pass
    if name == 'localhost' or '.' not in name or name.endswith(HOME_ENDINGS):
        return None
    for entry in allowed_hosts():
        if name == entry or (entry.startswith('.') and name.endswith(entry)):
            return None
    return f'host name refused: {name[:60]} is not listed in {ENV_HOSTS}'


def allowed_nets():
    """The networks that may reach the app: BENCHMATE_ALLOWED_NETS (comma separated CIDRs; `any` lifts the limit), else DEFAULT_NETS. None = no limit."""
    raw = os.environ.get(ENV_NETS) or DEFAULT_NETS   # empty (a compose default) is unset: an empty list would refuse everyone
    if raw.strip().lower() == 'any':
        return None
    return _parse_nets(raw)


def _parse_nets(raw):
    nets = []
    for part in raw.split(','):
        try:
            nets.append(ipaddress.ip_network(part.strip(), strict=False))
        except ValueError:
            pass   # a bad entry only narrows the list
    return nets


def real_client(address, headers):
    """The peer address; when the peer is a trusted proxy (BENCHMATE_TRUSTED_PROXIES) the client address it says it saw. nginx replaces X-Real-IP and
    appends the address it saw to X-Forwarded-For, so a client cannot fake either one past it; from any other peer both headers are ignored."""
    proxies = _parse_nets(os.environ.get(ENV_PROXIES) or '')
    try:
        ip = ipaddress.ip_address(address.split('%')[0])
    except ValueError:
        return address
    if headers is None or not any(ip in n for n in proxies):
        return address
    return (headers.get('X-Real-IP') or '').strip() or (headers.get('X-Forwarded-For') or '').split(',')[-1].strip() or address


def refuse_client(address, headers=None):
    """None when the client (the peer, or behind a trusted proxy the address it reports) is on an allowed network or is this computer, else a reason (answer 403)."""
    nets = allowed_nets()
    if nets is None:
        return None
    address = real_client(address, headers)
    try:
        ip = ipaddress.ip_address(address.split('%')[0])
    except ValueError:
        return 'client address refused (unreadable)'
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    if ip.is_loopback or any(ip in n for n in nets):
        return None
    return f'client {ip} refused: not in {ENV_NETS}'


READ_ONLY = ('GET', 'HEAD', 'OPTIONS')   # the methods that change nothing: no same-origin check


def refuse_write(command, headers):
    """`refuse_cross_site` for every method but the read-only ones (the proxy forwards any method)."""
    return None if command in READ_ONLY else refuse_cross_site(headers)


def refuse_body_type(headers):
    """None, or a reason (answer 415) when a body is not JSON."""
    try:
        length = int(headers.get('Content-Length') or 0)
    except ValueError:
        return None
    if length > 0 and headers.get_content_type() != 'application/json':
        return 'send the body as application/json'
    return None
