"""The post-shot questionnaire on Telegram: rating, taste, coffee, grind, dose (dose out only without a measured
weight), notes, then a summary with Save & write to GaggiMate / Save in BenchMate only. Saves go through the same
save_shot_rating as the Shot Viewer (the coffee's stock taken once per shot; the machine note merged). One
questionnaire at a time; shots ending meanwhile wait in a queue. The state lives in the bot's state file."""
import copy
import threading
from datetime import datetime

import shot_epoch
import shot_notes

MIN_SHOT_S = 10       # CALIBRATION.minEvaluableShotS: shorter shots are not asked about
EXPIRE_S = 6 * 3600   # no answer for this long: dropped silently
UNDELIVERED_S = 3900  # a first question that never got a message id this long ago was lost with Telegram's outbox (kept 1 h): ask once more
LOW_G = 50            # a coffee under this many grams after a save: one warning line
MAX_COFFEES = 6
STEPS = ('rating', 'taste', 'coffee', 'grind', 'dose', 'dose_out', 'notes', 'summary')
POOR_BALANCE = ('sour', 'bitter')
STEP_OF = {'r': 'rating', 't': 'taste', 'c': 'coffee', 'g': 'grind', 'd': 'dose', 'o': 'dose_out', 'n': 'notes',
           's': 'summary', 'x': 'summary'}  # a button belongs to one step: a press from an earlier message is ignored


def _num(text):
    try:
        return float(str(text).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _g(value):
    n = _num(value)
    return f'{n:g} g' if n is not None else ''


def _local_time(iso):
    try:
        return datetime.fromisoformat(str(iso).replace('Z', '+00:00')).astimezone().strftime('%H:%M')
    except ValueError:
        return ''


def summary_text(shot, diagnosis, link, dose_in=None):
    s = shot.get('shot') or {}
    samples = shot.get('samples') or []
    pressures = [p.get('pressure_bar') for p in samples if isinstance(p.get('pressure_bar'), (int, float))]
    temps = [p.get('temperature_c') for p in samples if isinstance(p.get('temperature_c'), (int, float))]
    head = f"☕ Shot #{shot_epoch.number(s.get('id'))} · {_local_time(s.get('timestamp_iso_utc'))}" + (f" · {s['profile_name']}" if s.get('profile_name') else '')
    parts = [f"{s['duration_s']:.1f} s"] if isinstance(s.get('duration_s'), (int, float)) else []
    weight = s.get('final_weight_g')
    if isinstance(weight, (int, float)):
        dose = _num(dose_in)
        parts.append(f'{dose:g} g → {weight:g} g (1:{weight / dose:.2f})' if dose else f'→ {weight:g} g')
    if pressures:
        parts.append(f'peak {max(pressures):.1f} bar')
    if temps:
        parts.append(f'{sum(temps) / len(temps):.1f} °C')
    lines = [head, ' · '.join(parts)]
    if diagnosis and diagnosis.get('action'):
        score = diagnosis.get('score')
        lines.append(f"Execution {score if score is not None else '–'} · Next: {diagnosis['action']}")
    if link:
        lines.append(f'Open in BenchMate: {link}')
    return '\n'.join(line for line in lines if line)


class Questionnaire:
    def __init__(self, bot, app):
        self.bot, self.app, self.state = bot, app, bot.state
        self._offer_lock = threading.RLock()  # every hand-over (offer, done, /fix, Rate it) through start()'s store: one at a time
        bot.on_callback('q', self.on_callback)
        bot.register('fix', self.cmd_fix, 'redo the questionnaire for the last shot (or e.g. /fix 258)')
        bot.register('skip', lambda _a: self.skip(), 'drop the questionnaire in progress, go to the next shot')
        bot.register('last', self.cmd_last, 'the latest shot and whether it is rated')
        bot.text_handler = self.on_text
        bot.tickers.append(self.tick)

    # -- starting ---------------------------------------------------------------------------------------------
    def _skip_reason(self, shot):
        """Why this shot is not asked about, or '' when it is."""
        s = shot.get('shot') or {}
        if self.app.is_utility(shot):
            return 'a utility run (backflush, flush)'
        if s.get('id') is not None and self.app.is_test(s['id']):
            return 'marked as a test'
        if not isinstance(s.get('duration_s'), (int, float)) or s['duration_s'] < MIN_SHOT_S:
            return f'shorter than {MIN_SHOT_S} s'
        if int((shot.get('notes') or {}).get('rating') or 0):
            return 'already rated'
        return ''

    def _askable(self, shot):
        return not self._skip_reason(shot)

    def _stale(self, shot):
        """The shot ended more than EXPIRE_S ago by the bot's clock: it is not offered (e.g. the bot was off for days)."""
        try:
            ended = datetime.fromisoformat(str((shot.get('shot') or {}).get('timestamp_iso_utc')).replace('Z', '+00:00'))
            if ended.tzinfo is None:
                return False
            return (self.bot.now() - ended.astimezone().replace(tzinfo=None)).total_seconds() > EXPIRE_S
        except (ValueError, OverflowError, OSError):
            return False

    def offer(self, sid):
        return self.offer_why(sid)[0]

    def offer_why(self, sid):
        """(offered, why): offered is True when the shot was started or queued; `why` is a short sentence for the log, or 'missing' when
        the shot file cannot be read (yet): the caller tries that shot again later."""
        shot = self.app.shot(sid)
        if shot is None:
            return False, 'missing'
        why = self._skip_reason(shot)
        if why:
            return False, why
        if self._stale(shot):
            return False, f'ended more than {EXPIRE_S // 3600} h ago'
        with self._offer_lock:
            with self.state.lock:
                q = self.state['q']
                if q is not None and sid != q['sid'] and self._untouched(q):
                    # nobody has answered the open question yet: the newer shot is asked now, the open one waits at the end of the queue
                    self.state['queue'] = [s for s in self.state['queue'] if s not in (q['sid'], sid)] + [q['sid']]
                    q = None
                elif q is not None:
                    if sid != q['sid'] and sid not in self.state['queue']:
                        self.state['queue'] = self.state['queue'] + [sid]
                    return True, f"queued behind #{shot_epoch.number(q['sid'])}"
            self.start(sid)
        return True, 'asked'

    @staticmethod
    def _untouched(q):
        """An open questionnaire nobody has answered a single step of (and not one the user asked for with /fix or Rate it)."""
        return q['step'] == 'rating' and not q['answers'] and not q.get('typing') and not q.get('fix')

    def start(self, sid, fix=False, retried=False):
        shot = self.app.shot(sid)
        if shot is None:
            return self.bot.send(f'Shot #{shot_epoch.number(sid)} is not here (yet) — /last shows the latest one.')
        notes = shot.get('notes') or {}
        defaults = dict(notes) if fix else self.app.last_rated_notes()
        saved = self.app.saved_rating(sid) or {}
        q = {'sid': sid, 'ts': (shot.get('shot') or {}).get('timestamp_iso_utc') or '', 'step': 'rating',
             'answers': {}, 'mid': None, 'started': self.bot.clock(), 'typing': None, 'defaults': defaults,
             'coffees': [], 'saved_at_start': saved.get('saved_at'), 'fix': fix, 'retried': retried,
             'weight': (shot.get('shot') or {}).get('final_weight_g'), 'favorite': self.app.is_favorite(sid)}
        header = summary_text(shot, self.app.diagnose(shot), self.app.viewer_link(sid), defaults.get('doseIn'))
        q['header'] = header
        mid = self.bot.send(header + '\n\nHow was it?', self._rating_buttons(), kind='shot')
        q['mid'] = mid
        self.state['q'] = q
        return mid

    def _open_over(self, sid):
        """Starting `sid` while another questionnaire is open: the open one goes to the front of the queue."""
        with self.state.lock:
            q = self.state['q']
            if q is not None and q['sid'] != sid:
                self.state['queue'] = [q['sid']] + [s for s in self.state['queue'] if s not in (q['sid'], sid)]

    # -- the steps --------------------------------------------------------------------------------------------
    @staticmethod
    def _rating_buttons():
        return [[(f'★{i}', f'q:r:{i}') for i in range(1, 6)] + [('Skip', 'q:r:skip')], [('🧪 Test shot', 'q:r:test')]]

    def _show(self, q):
        step, d = q['step'], q['defaults']
        if step == 'rating':
            text, buttons = 'How was it?', self._rating_buttons()
        elif step == 'taste':
            values = list(shot_notes.BALANCE_VALUES)
            text = 'Taste?'
            buttons = [[(v, f'q:t:{v}') for v in values[:3]], [(v, f'q:t:{v}') for v in values[3:]] + [('No idea', 'q:t:none')]]
        elif step == 'coffee':
            q['coffees'] = [{'id': c['id'], 'name': c['name']} for c in self._coffee_order(d)]
            text = 'Coffee?'
            buttons = [[(c['name'][:30], f'q:c:{i}')] for i, c in enumerate(q['coffees'])] + [[('Other…', 'q:c:other')]]
        elif step == 'grind':
            same = str(d.get('grindSetting') or '')
            text = 'Grind?'
            buttons = [[(f'Same: {same}' if same else 'Same', 'q:g:same'), ('−1', 'q:g:-1'), ('+1', 'q:g:+1'), ('Type…', 'q:g:type')]]
        elif step == 'dose':
            text = 'Dose in?'
            buttons = [[(f"Same: {_g(d.get('doseIn'))}" if d.get('doseIn') else 'Same', 'q:d:same'), ('Type…', 'q:d:type')]]
        elif step == 'dose_out':
            text, buttons = 'Dose out? (no weight was measured)', [[('Type…', 'q:o:type')]]
        elif step == 'notes':
            text, buttons = 'Notes?', [[('None', 'q:n:none'), ('Type…', 'q:n:type')]]
        else:
            fav = '♥ Favourite ✓' if q.get('favorite') else '♥ Favourite'
            text, buttons = self._summary(q), [[('Save & write to GaggiMate', 'q:s:machine'), ('Save in BenchMate only', 'q:s:tools')],
                                              [(fav, 'q:s:fav')],
                                              [('Back', 'q:s:back'), ('Cancel', 'q:s:cancel')]]
        if q.get('typing'):
            buttons = []
            text += '\nType it:'
        head = '' if step == 'summary' else q['header'] + '\n\n'
        q['mid'] = self.bot.edit(q['mid'], head + text, buttons)
        self.state['q'] = q

    def _coffee_order(self, defaults):
        coffees = self.app.coffees(limit=MAX_COFFEES)
        last = defaults.get('bean_id')
        return sorted(coffees, key=lambda c: c['id'] != last)[:MAX_COFFEES]

    def _next(self, q):
        order = [s for s in STEPS if s != 'dose_out' or not isinstance(q.get('weight'), (int, float))]
        q['step'] = order[order.index(q['step']) + 1]
        q['typing'] = None
        self._show(q)

    def _back(self, q):
        order = [s for s in STEPS if s != 'dose_out' or not isinstance(q.get('weight'), (int, float))]
        q['step'] = order[max(0, order.index(q['step']) - 1)]
        q['typing'] = None
        self._show(q)

    def _form(self, q):
        a, d = q['answers'], q['defaults']
        weight = q.get('weight')
        return {'rating': a.get('rating', 0), 'balanceTaste': a.get('balanceTaste', ''),
                'bean_id': a.get('bean_id', ''), 'beanType': a.get('beanType', ''),
                'grindSetting': a.get('grindSetting', d.get('grindSetting', '')),
                'doseIn': a.get('doseIn', d.get('doseIn', '')),
                'doseOut': a.get('doseOut') or (f'{weight:g}' if isinstance(weight, (int, float)) else ''),
                'notes': a.get('notes', '')}

    def _summary(self, q):
        f = self._form(q)
        coffee = self.app.bean(f['bean_id']) if f['bean_id'] else None
        name = f"{coffee['name']} ({coffee['roaster']})" if coffee and coffee.get('roaster') else (coffee['name'] if coffee else f['beanType'])
        parts = [f"★{f['rating']}" if f['rating'] else 'not rated', f['balanceTaste'], name,
                 f"grind {f['grindSetting']}" if f['grindSetting'] else '',
                 ' → '.join(x for x in (_g(f['doseIn']), _g(f['doseOut'])) if x)]
        lines = [f"Shot #{shot_epoch.number(q['sid'])} — " + ' · '.join(p for p in parts if p)]
        if f['notes']:
            lines.append(f"Notes: {f['notes']}")
        dose = _num(f['doseIn'])
        if coffee and dose:
            lines.append(f"Stock: {dose:g} g from {coffee['name']} → {round(coffee['left_g'] - dose, 1):g} g left")
        return '\n'.join(lines)

    # -- answers ----------------------------------------------------------------------------------------------
    def on_callback(self, payload, message_id):
        if payload.startswith('start:'):
            sid = int(payload[6:])
            with self._offer_lock:
                self._open_over(sid)
                return self.start(sid, fix=False)
        q = copy.deepcopy(self.state['q'])  # worked on as a copy: stored only whole, by the state's setter
        if q is None or (message_id and q.get('mid') and message_id != q['mid']):
            return self.bot.ack('This questionnaire is over — /last or /fix to rate a shot.')  # a toast: the message stays
        kind, _, value = payload.partition(':')
        if STEP_OF.get(kind) != q['step']:
            return None
        self.bot.ack()
        q['started'] = self.bot.clock()
        a, d = q['answers'], q['defaults']
        if kind == 'r':
            if value == 'skip':
                return self.skip()
            if value == 'test':   # a test, not coffee: marked in BenchMate (out of Insights), nothing asked or saved
                try:
                    self.app.set_test(q['sid'], True)
                except Exception as e:   # the shot is gone, the file cannot be written: nothing changed
                    return self.bot.send(f'⚠️ Not marked: {e}')
                self.bot.edit(q['mid'], f"Shot #{shot_epoch.number(q['sid'])}: marked as a test — left out of Insights, nothing asked or saved.")
                return self._done()
            a['rating'] = int(value)
        elif kind == 't':
            a['balanceTaste'] = '' if value == 'none' else value
        elif kind == 'c':
            if value == 'other':
                q['typing'] = 'coffee'
                return self._show(q)
            coffee = q['coffees'][int(value)]
            a['bean_id'], a['beanType'] = coffee['id'], coffee['name']
        elif kind == 'g':
            same = str(d.get('grindSetting') or '')
            if value == 'type':
                q['typing'] = 'grind'
                return self._show(q)
            if value in ('-1', '+1') and _num(same) is not None:
                a['grindSetting'] = f'{_num(same) + int(value):g}'
            else:
                a['grindSetting'] = same
        elif kind == 'd':
            if value == 'type':
                q['typing'] = 'dose'
                return self._show(q)
            a['doseIn'] = str(d.get('doseIn') or '')
        elif kind == 'o':
            q['typing'] = 'dose_out'
            return self._show(q)
        elif kind == 'n':
            if value == 'type':
                q['typing'] = 'notes'
                return self._show(q)
            a['notes'] = ''
        elif kind == 's':
            if value == 'fav':
                want = not q.get('favorite')
                try:
                    self.app.set_favorite(q['sid'], want)
                except Exception as e:   # the shot is gone, the file cannot be written: nothing changed
                    return self.bot.send(f'⚠️ Not marked: {e}')
                q['favorite'] = want
                return self._show(q)
            if value == 'back':
                return self._back(q)
            if value == 'cancel':
                self.bot.edit(q['mid'], f"Shot #{shot_epoch.number(q['sid'])}: cancelled, nothing saved.")
                return self._done()
            return self._save(q, write_machine=value == 'machine')
        elif kind == 'x':
            if value == 'keep':
                self.bot.edit(q['mid'], f"Shot #{shot_epoch.number(q['sid'])}: Kept the rating saved in BenchMate.")
                return self._done()
            return self._save(q, write_machine=q.get('write_machine', False), force=True)
        return self._next(q)

    def on_text(self, text):
        q = copy.deepcopy(self.state['q'])
        if q is None or not q.get('typing'):
            return False
        q['started'] = self.bot.clock()
        field = q['typing']
        a = q['answers']
        try:
            if field == 'coffee':
                bean = self.app.find_bean(text)
                a['bean_id'], a['beanType'] = (bean['id'], bean['name']) if bean else ('', text[:80])
            elif field == 'grind':
                a['grindSetting'] = shot_notes.sanitise({'grindSetting': text})['grindSetting']
            elif field in ('dose', 'dose_out'):
                key = 'doseIn' if field == 'dose' else 'doseOut'
                value = shot_notes.sanitise({key: text})[key]
                if not value:
                    raise shot_notes.NotesError('type a number of grams')
                a[key] = value
            elif field == 'notes':
                a['notes'] = shot_notes.sanitise({'notes': text})['notes']
        except shot_notes.NotesError as e:
            reason = str(e)
            self.bot.send(f'{reason[:1].upper()}{reason[1:]} — type it again.')
            return True
        self._next(q)
        return True

    # -- saving -----------------------------------------------------------------------------------------------
    def _save(self, q, write_machine, force=False):
        saved = self.app.saved_rating(q['sid']) or {}
        if not force and saved.get('saved_at') and saved['saved_at'] != q.get('saved_at_start'):
            q['write_machine'] = write_machine
            when = _local_time(saved['saved_at'])
            q['mid'] = self.bot.edit(q['mid'], f"Shot #{shot_epoch.number(q['sid'])}: Rated in BenchMate at {when} — overwrite?",
                                     [[('Overwrite', 'q:x:over'), ("Keep BenchMate's", 'q:x:keep')]])
            self.state['q'] = q
            return None
        try:
            result = self.app.save_rating(q['sid'], q['ts'], self._form(q), write_machine)
        except shot_notes.NotesError as e:
            return self.bot.send(f'⚠️ Not saved: {e}')
        lines = [self._summary(q).split('\n')[0]]
        if write_machine:
            lines.append('Saved · written to GaggiMate' if result.get('machine') else
                         f"Saved in BenchMate · not written to GaggiMate: {result.get('machine_error') or 'no answer'}")
        else:
            lines.append('Saved in BenchMate')
        inv = result.get('inventory') or {}
        if inv.get('bean_name') and isinstance(inv.get('left_g'), (int, float)) and inv['left_g'] < LOW_G:
            lines.append(f"⚠ {inv['bean_name']}: {inv['left_g']:g} g left")
        self.bot.edit(q['mid'], '\n'.join(lines))
        form = self._form(q)
        if (form['rating'] and form['rating'] <= 2) or form['balanceTaste'] in POOR_BALANCE:
            diagnosis = self.app.diagnose(self.app.shot(q['sid'])) or {}
            if diagnosis.get('action'):
                self.bot.send(f"Next: {diagnosis['action']}", [[('Explain this shot', f"e:{q['sid']}")]])
        return self._done()

    def _done(self):
        with self._offer_lock:
            with self.state.lock:
                queue = list(self.state['queue'])
                self.state.update(q=None, queue=[])
            for i, sid in enumerate(queue):
                shot = self.app.shot(sid)
                if shot is not None and self._askable(shot) and not self._stale(shot):  # not rated in the Viewer meanwhile
                    with self.state.lock:
                        self.state['queue'] = queue[i + 1:]
                    self.start(sid)
                    return

    # -- commands ---------------------------------------------------------------------------------------------
    def skip(self):
        q = self.state['q']
        if q is None:
            return self.bot.send('No questionnaire in progress.')
        self.bot.send(f"Skipped shot #{shot_epoch.number(q['sid'])}.")
        return self._done()

    def cmd_fix(self, args):
        rows = [r for r in self.app.shot_rows() if not r.get('deleted')]
        if args.strip():
            try:
                asked = int(args.strip().lstrip('#'))
            except ValueError:
                return self.bot.send('Usage: /fix or /fix 258')
            sid = shot_epoch.local_of(rows, asked)
            if sid is None:
                return self.bot.send(f'Shot #{asked} is not here — /last shows the latest one.')
        elif rows:
            sid = rows[-1]['id']
        else:
            return self.bot.send('No shots here yet.')
        with self._offer_lock:
            self._open_over(sid)
            return self.start(sid, fix=True)

    def cmd_last(self, _args):
        rows = [r for r in self.app.shot_rows() if not r.get('deleted')]
        if not rows:
            return self.bot.send('No shots here yet.')
        shot = self.app.shot(rows[-1]['id'])
        rating = int((shot.get('notes') or {}).get('rating') or 0)
        text = summary_text(shot, self.app.diagnose(shot), self.app.viewer_link(rows[-1]['id']), (shot.get('notes') or {}).get('doseIn'))
        if rating:
            return self.bot.send(f'{text}\nRated ★{rating}.')
        return self.bot.send(f'{text}\nNot rated yet.', [[('Rate it', f"q:start:{rows[-1]['id']}")]])

    def tick(self):
        q = self.state['q']
        if q is None:
            return
        age = self.bot.clock() - q['started']
        if age > EXPIRE_S:
            self._done()
        elif q.get('mid') is None and q['step'] == 'rating' and not q['answers'] and age > UNDELIVERED_S:
            self._redeliver(q)

    def _redeliver(self, q):
        """The question never reached the chat (Telegram was down for longer than the outbox keeps it) and nobody has answered, so the
        questionnaire would block every later shot. Ask once more; if that is not answered either, move on to the next shot."""
        sid = q['sid']
        with self._offer_lock:
            if self.state['q'] is None or self.state['q']['sid'] != sid:
                return
            shot = self.app.shot(sid)
            if q.get('retried') or q.get('fix') or shot is None or not self._askable(shot) or self._stale(shot):
                print(f'[telegram] shot #{sid}: the question was never answered; moving on to the next shot')
                self._done()
                return
            print(f'[telegram] shot #{sid}: the question did not reach the chat; asking again')
            self.start(sid, retried=True)
