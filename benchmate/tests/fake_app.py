"""An in-memory stand-in for server.BotApp (the bot's unit tests): shots, coffees, saves and machine calls are
recorded; every method of the BotApp interface is here, with the same names."""
from datetime import UTC, datetime, timedelta


def make_shot(sid, minutes_ago=1, duration=28.4, weight=36.6, profile='Classic 9 bar', notes=None, utility=False):
    when = (datetime.now(UTC) - timedelta(minutes=minutes_ago)).replace(microsecond=0)
    return {'shot': {'id': sid, 'timestamp_iso_utc': when.isoformat().replace('+00:00', 'Z'), 'duration_s': duration,
                     'final_weight_g': weight, 'profile_name': profile, 'profile_id': 'flush' if utility else 'p9'},
            'notes': dict(notes or {}),
            'samples': [{'time_s': t, 'pressure_bar': 9.1 if t > 5 else 2.0, 'temperature_c': 93.0} for t in range(0, 29)]}


class FakeApp:
    version = '1.2'
    host = '127.0.0.1:9'

    def __init__(self):
        self.shots, self.local = {}, {}
        self.favorites = set()
        self.tests = set()
        self.coffee_list = [{'id': 'guji', 'name': 'Ethiopia Guji', 'roaster': 'Roaster X', 'left_g': 232.0},
                            {'id': 'cerrado', 'name': 'Brazil Cerrado', 'roaster': 'Y', 'left_g': 40.0}]
        self.saves, self.modes, self.selects, self.explains = [], [], [], []
        self.diagnosis = {'score': 84, 'too_short': False, 'confidence': 'medium', 'action': 'Grind 1 step finer',
                          'detail': 'The main phase ran fast.', 'findings': []}
        self.live_status = {'connected': True, 'status': {'m': 0, 'ct': 93.0, 'tt': 93.0, 'sys': {'s': 'ready'}}}
        self.up = True
        self.busy = None  # an exception set_mode raises
        self.profiles = [{'id': 'p9', 'label': 'Classic 9 bar', 'selected': True, 'favorite': True},
                         {'id': 'bloom', 'label': 'Bloom', 'selected': False, 'favorite': False},
                         {'id': 'flush', 'label': '[Utility] Backflush', 'selected': False, 'utility': True}]
        self.health_report = {'score': 95, 'items': [{'label': 'Temperature', 'score': 100, 'severity': 'good', 'status': 'Stable'}]}
        self.heat = {'stable': False, 'last': None}
        self.pid = {'pid': None, 'heatup': None, 'shot': None}  # what pid_info() returns: the PID in effect, the last settled heat-up, the last shot's heater record
        self.clean = {'backflush': {'due': False, 'shots_since': 3}}
        self.ota_info = {'latestVersion': '1.9.0', 'displayVersion': '1.9.0', 'displayUpdateAvailable': False, 'controllerUpdateAvailable': False}
        self.ai = {'enabled': True, 'providers': ['gemini'], 'model': 'gemini-test'}
        self.kept = None  # the explanation record explain() returns
        self.rows = None  # insights rows

    # shots
    def add(self, shot):
        self.shots[shot['shot']['id']] = shot
        return shot

    def shot(self, sid):
        return self.shots.get(sid)

    def shot_rows(self):
        return [{'file': f'shot-{i:06d}.json', 'id': i, 'timestamp_iso_utc': s['shot']['timestamp_iso_utc'],
                 'profile_name': s['shot']['profile_name'], 'duration_s': s['shot']['duration_s'],
                 'final_weight_g': s['shot']['final_weight_g'], 'rating': int(s['notes'].get('rating') or 0), 'deleted': False}
                for i, s in sorted(self.shots.items(), key=lambda x: (x[1]['shot']['timestamp_iso_utc'], x[0]))]   # as shot_list_rows: by start time

    def is_utility(self, shot):
        return shot['shot'].get('profile_id') == 'flush'

    def profile_for(self, shot):
        return None

    def diagnose(self, shot):
        return self.diagnosis

    def saved_rating(self, sid):
        return self.local.get(sid)

    def is_favorite(self, sid):
        return sid in self.favorites

    def is_test(self, sid):
        return sid in self.tests

    def set_test(self, sid, on):
        if sid not in self.shots:
            raise RuntimeError('no such shot')
        (self.tests.add if on else self.tests.discard)(sid)

    def set_favorite(self, sid, on):
        if sid not in self.shots:
            raise RuntimeError('no such shot')
        (self.favorites.add if on else self.favorites.discard)(sid)

    def last_rated_notes(self):
        rated = [s for s in self.shots.values() if int(s['notes'].get('rating') or 0)]
        return dict(rated[-1]['notes']) if rated else {}

    def coffees(self, limit=6):
        return [c for c in self.coffee_list if c['left_g'] > 0][:limit]

    def find_bean(self, text):
        return next((c for c in self.coffee_list if text.lower() in c['name'].lower()), None)

    def bean(self, bean_id):
        return next((c for c in self.coffee_list if c['id'] == bean_id), None)

    def beans(self):
        return [{'id': c['id'], 'name': c['name'], 'roaster': c['roaster'], 'roast_date': '2026-10-01',
                 'bags': [{'status': 'open', 'weight_g': c['left_g'], 'usage': [], 'roast_date': '2026-10-01'}]} for c in self.coffee_list]

    def save_rating(self, sid, shot_ts, form, write_machine):
        import shot_notes
        notes = shot_notes.sanitise(form)
        self.saves.append((sid, notes, write_machine))
        self.local[sid] = {**notes, 'saved_at': datetime.now(UTC).isoformat()}
        self.shots[sid]['notes'].update(notes)
        coffee = self.bean(notes['bean_id'])
        if coffee and notes['doseIn']:
            coffee['left_g'] = round(coffee['left_g'] - float(notes['doseIn']), 1)
        return {'ok': True, 'inventory': {'bean_name': coffee['name'] if coffee else '', 'taken_g': float(notes['doseIn'] or 0),
                                          'left_g': coffee['left_g'] if coffee else None},
                'machine': {'ok': True} if write_machine else None}

    def viewer_link(self, sid):
        return f'http://tools.test/shot-viewer.html?shot={sid}'

    def page_link(self, page):
        return f'http://tools.test/{page}'

    # machine
    def live(self):
        return self.live_status

    def machine_status(self):
        return self.live_status.get('status') if self.up else None

    def link_up(self):
        return self.up

    def set_mode(self, mode):
        if self.busy:
            raise self.busy
        self.modes.append(mode)
        return {'ok': getattr(self, 'mode_ok', True), 'mode': mode}

    def machine_profiles(self):
        return self.profiles

    def select_profile(self, profile_id):
        self.selects.append(profile_id)
        return {'ok': True, 'id': profile_id}

    def selected_profile(self):
        return {'label': 'Classic 9 bar', 'phases': [{'name': 'Bloom', 'duration': 8}, {'name': 'Extraction', 'duration': 25}]}

    def health(self):
        return self.health_report

    def ota(self):
        return self.ota_info

    def cleaning(self):
        return self.clean

    def heatup(self):
        return self.heat

    def pid_info(self):
        return self.pid

    def ai_status(self):
        return self.ai

    def explain(self, sid, force=False):
        self.explains.append((sid, force))
        return self.kept or {'record': None, 'stale': False, 'asked': False}

    def insights_rows(self):
        return self.rows or []
