"""Test helper (1.5.22): the request handler's source as one text. The routes' methods are in backend/routes_*.py (mixins of the Handler in server.py), so the tests
that check what a route does by reading the source read all of them."""
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / 'backend'


def read():
    return (BACKEND / 'server.py').read_text(encoding='utf-8') + ''.join(p.read_text(encoding='utf-8') for p in sorted(BACKEND.glob('routes_*.py')))
