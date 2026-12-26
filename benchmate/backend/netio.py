"""HTTP GET with retries behind net_guard. Every caller writes netio.http_get(...): the tests replace it there."""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import link_events
import net_guard
from common import APP_VERSION


def http_get(url, timeout=15, retries=3, allow_404=False):
    net_guard.check(urlparse(url).hostname)  # before the loop: a refused destination is not retried
    link_events.EVENTS.note_request('out', urlparse(url).path)   # (what BenchMate asks the machine: the connection log shows it next to a silence)
    last = None
    for attempt in range(retries):
        try:
            req = Request(url, headers={'User-Agent': f'benchmate/{APP_VERSION}', 'Accept': '*/*', 'Cache-Control': 'no-cache'})
            with urlopen(req, timeout=timeout) as r:
                return r.read()
        except HTTPError as e:
            if e.code == 404 and allow_404:
                return None
            last = e
            if 400 <= e.code < 500:
                break
        except (URLError, TimeoutError, ConnectionError) as e:
            last = e
        if attempt + 1 < retries:
            time.sleep(min(.5 * (attempt + 1), 2))
    raise RuntimeError(f'HTTP download failed: {url} ({last})')


def http_post_form(url, fields, timeout=15):
    """One form POST (application/x-www-form-urlencoded, as the machine's web interface sends it); the answer as parsed JSON (or its text).
    Only reached from the confirmed Restore of Diagnose -> Update and backup (machine_backup.py). A refusal of the machine ({"error": ...}, 4xx) raises with its words; nothing is retried:
    a write that may have gone through must not be sent twice."""
    net_guard.check(urlparse(url).hostname)
    link_events.EVENTS.note_request('out', urlparse(url).path)
    req = Request(url, data=urlencode(fields).encode('utf-8'), method='POST',
                  headers={'User-Agent': f'benchmate/{APP_VERSION}', 'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urlopen(req, timeout=timeout) as r:
            body = r.read()
    except HTTPError as e:
        body = e.read()
        try:
            message = json.loads(body.decode('utf-8')).get('error')
        except (ValueError, AttributeError, UnicodeDecodeError):
            message = None
        raise RuntimeError(message or f'the machine answered {e.code}') from None
    except (URLError, TimeoutError, ConnectionError) as e:
        raise RuntimeError(f'the machine could not be reached ({e})') from None
    try:
        return json.loads(body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return body.decode('utf-8', 'replace')
