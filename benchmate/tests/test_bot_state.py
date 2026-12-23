"""The bot's state file (bot_state.py): defaults, atomic save, a restart reads it back, a broken file starts fresh."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from bot_state import BotState

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'telegram' / 'state.json'
    s = BotState(path)
    assert s['offset'] == 0 and s['q'] is None and s['queue'] == [] and s['confirm'] == {}
    s['offset'] = 7
    s.update(q={'sid': 262, 'step': 'taste'}, queue=[263])
    assert not path.with_suffix('.json.part').exists()
    again = BotState(path)  # a restart
    assert again['offset'] == 7 and again['q'] == {'sid': 262, 'step': 'taste'} and again['queue'] == [263]
    assert again['marks'] == {}  # a key added later gets its default
    path.write_text('{broken', encoding='utf-8')
    assert BotState(path)['offset'] == 0
print('bot state ok')
