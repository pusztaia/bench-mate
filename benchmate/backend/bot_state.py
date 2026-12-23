"""The Telegram bot's state in data/telegram/state.json: the update offset, the questionnaire and its queue, pending
confirmations, notification marks and the outbox. Saved atomically after every change, so a restart goes on where
it stopped (no update handled twice, an open questionnaire continues). No token or chat id is kept here."""
import copy
import json
import threading
from pathlib import Path
from common import write_json

DEFAULTS = {'offset': 0, 'last_shot_id': None, 'last_shot_ts': None, 'q': None, 'queue': [], 'confirm': {}, 'marks': {}, 'outbox': [],
            'explain_note_shown': False, 'wake_requested': None, 'wake_auto': False, 'profiles_offer': []}


class BotState:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        try:
            stored = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            stored = {}
        self.data = {**copy.deepcopy(DEFAULTS), **(stored if isinstance(stored, dict) else {})}

    def __getitem__(self, key):
        with self.lock:
            return self.data[key]

    def __setitem__(self, key, value):
        self.update(**{key: value})

    def update(self, **values):
        with self.lock:
            self.data.update(values)
            self.save()

    def save(self):
        with self.lock:
            write_json(self.path, self.data, indent=1)
