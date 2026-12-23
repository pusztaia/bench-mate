"""Test mode: no connection off this computer.

While BENCHMATE_TEST_MODE=1 (tests/testmode.py sets it), every connection this app opens must go to a
loopback address (a local mock), never to a real GaggiMate, the Pi or the internet. `check` runs before each
socket is opened (netio.http_get, machine_ws._ws_connect, machine_control.machine_reachable, the AI calls in
gemini_client, the Telegram calls in telegram_api, bean_import's pinned connection), so a blocked destination gets
no packet at all. Outside test mode it does nothing.
"""
from __future__ import annotations

import ipaddress
import os
import sys

ENV = 'BENCHMATE_TEST_MODE'
blocked: list[str] = []  # every destination refused in this process; tests/testmode.py fails the run if any


class TestModeBlocked(ConnectionRefusedError):
    """A connection off this computer while testing (an OSError, so callers treat it like an unreachable host)."""


def active() -> bool:
    return os.environ.get(ENV) == '1'


def is_loopback(host) -> bool:
    name = str(host or '').strip().strip('[]').lower()
    if name == 'localhost':
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False  # a name other than localhost: resolving it could already leave this computer


def check(host) -> None:
    if not active() or is_loopback(host):
        return
    blocked.append(str(host))
    print(f'net_guard: test mode refused a connection to {host} (only 127.0.0.1 / localhost; point it at a mock)',
          file=sys.stderr, flush=True)
    raise TestModeBlocked(f'test mode: no connection to {host}; tests only reach local mocks')
