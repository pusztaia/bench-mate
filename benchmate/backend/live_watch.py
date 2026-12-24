"""Link watchers for the Dashboard: HeatupWatch (overshoot and time to stable after a heat-up), FlushWatch (the recovery after a flush) and LiveHistory (the chart's last 5 minutes)."""
from __future__ import annotations

import collections
import math
import threading
import time

from common import log_failure, utc_now

CURVE_COLUMNS = ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr']   # a curve row: seconds from the start, temperature, target, heater %, pump %, flow ml/s, bar


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v, 2) if math.isfinite(v) else None


def _curve_row(t_s, status):
    """One row of a raw curve from a status message (None for what it does not carry)."""
    return [round(t_s, 2), _num(status.get('ct')), _num(status.get('tt')), _num(status.get('hp')), _num(status.get('pw')), _num(status.get('fl')), _num(status.get('pr'))]


class HeatupWatch:
    """How the boiler reaches a new target: the overshoot past it (°C) and when it is stable there.

    A link *watcher* like BrewEndSync: it only looks while the link is open (the server's
    keep_open() keeps it open). A measurement starts when the target `tt` changes, or when the
    temperature `ct` is far from it (a heat-up from cold or standby; not right after a shot, whose
    recovery is not measured). Overshoot: the largest distance past the target once it was reached,
    in the direction of approach (the peak). Stable: the first moment after which `ct` stays within
    BAND_C of the target for HOLD_S; `settle_s` counts from the peak to it, `total_s` from the start. For WATCH_S after that, a rise
    above the band in Brew reopens the same heat-up (the boiler can climb again after a quiet start). A shot, standby or a gap
    in the status stream interrupts the measurement. Kept in memory only.
    """

    BAND_C = 0.5
    HOLD_S = 30.0
    WATCH_S = 600.0       # after a heat-up settles in Brew, a rise above the band this long still belongs to it
    TARGET_STEP_C = 1.0   # a target change this large starts a new measurement
    FAR_C = 5.0           # ...and so does a temperature this far from the target
    AFTER_SHOT_S = 120.0  # no "far from target" start this soon after a shot
    GAP_S = 15.0          # no status for this long: the measurement is interrupted
    CURVE_STEP_S = 1.0    # the raw curve of a heat-up (and of its rest window) keeps one status about every second
    CURVE_MAX = 1800      # ... and at most this many rows (30 minutes)
    REST_S = 60.0         # after a heat-up settles in Brew, this long the temperature at rest is measured (ripple)
    REST_MIN_N = 20       # fewer statuses than this in the window: no report
    HP_FULL = 95.0        # heater power (0-100 %) at or above this counts as full power
    HEAT_MODES = (1, 2, 3)  # brew, steam, hot water (0 = standby: the heater is off)

    def __init__(self, link=None):
        self.link = link
        self.lock = threading.Lock()
        self.cur = None    # the measurement in progress
        self.last = None   # the last finished (or interrupted) one
        self.watch = None  # the settled heat-up that a later rise still reopens, until watch_until
        self.watch_until = 0.0
        self.gen = None
        self.last_seen = None
        self.last_shot = None
        self.seen_target = None  # the target of the last status in a heating mode
        self.band_since = None   # since when `ct` has been within BAND_C of the target (Brew, no shot): 'stable'
        self.rest = None         # the rest window in progress (after a settled heat-up)
        self.on_rest = None      # callable(rest) when a window ran its full time: {started_at_utc, sd, p2p, mean_error, hp_avg, n}
        self.on_rest_curve = None  # callable({started_at_utc, curve}) when the idle after the rest window ended: its whole curve (up to CURVE_MAX rows)
        self.on_curve = None     # callable(record) for every heat-up that settled: its raw curve {kind, started_at_utc, target_c, interval_s, columns, samples}
        self.on_settled = None   # callable(public measurement) for every heat-up that settled (the PID data keeps them)
        self._pending = []       # (callback, argument) queued under the lock, called after it is released (they write files)

    def __call__(self, msg):
        if msg.get('tp') != 'evt:status' or self.link is None:
            return
        with self.link.cond:
            status, gen = dict(self.link.status), self.link.gen
        self.observe(status, time.monotonic(), gen, utc_now())

    def observe(self, status, now, gen=None, wall=None):
        self._observe(status, now, gen, wall)
        self._flush()

    def _flush(self):
        """Call the queued callbacks without the lock: a slow disk must not hold up the link's thread or a Dashboard snapshot, and a callback may
        read the watch (snapshot) without deadlocking. A failing callback is only logged: they are bonuses, the Dashboard's figures never depend on them."""
        with self.lock:
            pending, self._pending = self._pending, []
        for fn, arg in pending:
            try:
                fn(arg)
            except Exception as e:
                log_failure('live-watch', e)

    def _observe(self, status, now, gen=None, wall=None):
        try:
            ct, tt = float(status.get('ct')), float(status.get('tt'))
        except (TypeError, ValueError):
            return
        if not (math.isfinite(ct) and math.isfinite(tt)):
            return
        mode = status.get('m')
        process = status.get('process') if isinstance(status.get('process'), dict) else {}
        shot = process.get('a') == 1
        with self.lock:
            fresh_link = gen != self.gen or self.last_seen is None or now - self.last_seen > self.GAP_S
            if fresh_link and self.cur:
                self._finish('interrupted', 'the machine was not watched for a while')
            self.gen, self.last_seen = gen, now
            # stable for the Start shot button: in Brew, no shot, within the band for HOLD_S (any time, not only after a heat-up)
            if mode == 1 and not shot and abs(ct - tt) <= self.BAND_C:
                if fresh_link or self.band_since is None:
                    self.band_since = now
            else:
                self.band_since = None
            self._rest_step(ct, tt, mode, shot, fresh_link, status.get('hp'), now, status)
            self._watch_step(ct, tt, mode, shot, fresh_link, now, status)
            if shot:
                self.last_shot = now
                if self.cur:
                    self._finish('interrupted', 'a shot started before it was stable')
                return
            if mode not in self.HEAT_MODES:
                if self.cur:
                    self._finish('interrupted', 'the machine went to standby')
                return
            target_changed = self.seen_target is not None and abs(tt - self.seen_target) >= self.TARGET_STEP_C
            self.seen_target = tt
            cur = self.cur
            if cur and abs(tt - cur['target_c']) >= self.TARGET_STEP_C:
                self._finish('interrupted', 'the target changed')
                cur = None
            if cur is None:
                after_shot = self.last_shot is not None and now - self.last_shot < self.AFTER_SHOT_S
                far = abs(ct - tt) > self.FAR_C and not after_shot
                if not (far or (target_changed and abs(ct - tt) > self.BAND_C)):
                    return
                self._end_rest()
                self.watch = None
                cur = self.cur = {
                    'target_c': round(tt, 1), 'mode': mode, 'start_c': round(ct, 1), 't0': now,
                    'started_at_utc': wall, 'direction': 1 if tt >= ct else -1,
                    # the link opened while it was already heating: the start is when BenchMate began to watch
                    'from_start': not fresh_link or target_changed,
                    'reached': False, 'overshoot_c': 0.0, 'peak_c': round(ct, 1), 'in_band_since': None,
                    'hp_sum': 0.0, 'hp_t': 0.0, 'hp_max': None, 'hp_full_s': 0.0, 'hp_last_t': None, 'curve': [], 'curve_t': None,
                }
            self._heater(cur, status.get('hp'), now)
            self._curve(cur, now, status)
            past = cur['direction'] * (ct - tt)  # > 0: beyond the target in the direction of approach
            if past >= 0 and not cur['reached']:
                cur['reached'], cur['peak_t'] = True, now   # no overshoot: the peak is where it reached the target
            if cur['reached'] and past > cur['overshoot_c']:
                cur['overshoot_c'], cur['peak_c'], cur['peak_t'] = past, round(ct, 1), now
            if abs(ct - tt) <= self.BAND_C:
                if cur['in_band_since'] is None:
                    cur['in_band_since'] = now
                if now - cur['in_band_since'] >= self.HOLD_S:
                    # stable from the peak (an overshoot inside the band can peak after it entered the band: 0);
                    # settled in the band without reaching the target: from entering the band
                    peak_t = cur.get('peak_t', cur['in_band_since'])
                    cur['settle_s'] = max(0.0, cur['in_band_since'] - peak_t)
                    cur['total_s'] = cur['in_band_since'] - cur['t0']
                    started_at, target_c = cur['started_at_utc'], cur['target_c']
                    cur['now'] = now
                    self._finish('settled')
                    if mode == 1 and not cur.get('reopened'):
                        self.watch, self.watch_until = cur, now + self.WATCH_S
                    if mode == 1:   # Brew: the next REST_S seconds show how steadily the PID holds the target
                        self.rest = {'started_at_utc': started_at, 'target_c': target_c, 't0': now, 'n': 0, 'sum': 0.0, 'sum2': 0.0,
                                     'lo': None, 'hi': None, 'hp_sum': 0.0, 'hp_n': 0, 'curve': [], 'curve_t': None}
            else:
                cur['in_band_since'] = None
            cur['now'] = now

    def _curve(self, cur, now, status):
        if (cur['curve_t'] is None or now - cur['curve_t'] >= self.CURVE_STEP_S) and len(cur['curve']) < self.CURVE_MAX:
            cur['curve'].append(_curve_row(now - cur['t0'], status))
            cur['curve_t'] = now

    def _watch_step(self, ct, tt, mode, shot, fresh_link, now, status):
        """After a settled heat-up: a rise above the band makes it the current measurement again."""
        w = self.watch
        if w is None or self.cur:
            return
        if fresh_link or shot or mode != 1 or now > self.watch_until or abs(tt - w['target_c']) >= self.TARGET_STEP_C:
            self.watch = None
            return
        self._curve(w, now, status)
        # a cool-down's overshoot is below the target, so a rise says nothing about it
        if w['direction'] == 1 and ct - tt > self.BAND_C:
            self._end_rest()
            w.update(reopened=True, in_band_since=None, settle_s=None, total_s=None, hp_last_t=None)
            self.cur = w

    def _rest_step(self, ct, tt, mode, shot, fresh_link, hp, now, status):
        """One status of the rest window: it is dropped (no half record) by a shot, another mode, a new target or a gap in the stream."""
        r = self.rest
        if r is None:
            return
        if fresh_link or shot or mode != 1 or abs(tt - r['target_c']) >= self.TARGET_STEP_C:
            self._end_rest()
            return
        if r['curve_t'] is None or now - r['curve_t'] >= self.CURVE_STEP_S:
            r['curve'].append(_curve_row(now - r['t0'], status))
            r['curve_t'] = now
        if r.get('reported'):   # the ripple of the first REST_S is out; the curve goes on while the machine idles, up to CURVE_MAX rows
            if len(r['curve']) >= self.CURVE_MAX:
                self._end_rest()
            return
        e = ct - tt
        r['n'] += 1
        r['sum'] += e
        r['sum2'] += e * e
        r['lo'] = e if r['lo'] is None else min(r['lo'], e)
        r['hi'] = e if r['hi'] is None else max(r['hi'], e)
        try:
            hp = float(hp)
        except (TypeError, ValueError):
            hp = None
        if hp is not None and math.isfinite(hp):
            r['hp_sum'] += hp
            r['hp_n'] += 1
        if now - r['t0'] < self.REST_S:
            return
        if r['n'] < self.REST_MIN_N or not self.on_rest:
            self.rest = None
            return
        r['reported'] = True
        mean = r['sum'] / r['n']
        out = {'started_at_utc': r['started_at_utc'], 'n': r['n'], 'mean_error': round(mean, 2),
               'sd': round(math.sqrt(max(0.0, r['sum2'] / r['n'] - mean * mean)), 2), 'p2p': round(r['hi'] - r['lo'], 2),
               'hp_avg': round(r['hp_sum'] / r['hp_n'], 1) if r['hp_n'] else None, 'curve': r['curve']}
        self._pending.append((self.on_rest, out))   # a bonus, as on_settled: the rest window is lost if it fails, nothing else

    def _end_rest(self):
        """The rest window is over (a shot, another mode, a new target, a gap or the row limit): after its ripple was reported, its whole curve is handed over."""
        r, self.rest = self.rest, None
        if r and r.get('reported') and self.on_rest_curve:
            self._pending.append((self.on_rest_curve, {'started_at_utc': r['started_at_utc'], 'curve': r['curve']}))

    def _heater(self, cur, hp, now):
        """The heater power (`hp`, 0-100 %) of this status, weighted by the time since the last one with a power: the average, the maximum
        and the seconds at full power of a heat-up. A status without a number (an older firmware) adds nothing."""
        try:
            hp = float(hp)
        except (TypeError, ValueError):
            return
        if not math.isfinite(hp):
            return
        if cur['hp_last_t'] is not None:
            dt = max(0.0, now - cur['hp_last_t'])
            cur['hp_sum'] += hp * dt
            cur['hp_t'] += dt
            if hp >= self.HP_FULL:
                cur['hp_full_s'] += dt
        cur['hp_last_t'] = now
        cur['hp_max'] = hp if cur['hp_max'] is None else max(cur['hp_max'], hp)

    def _finish(self, state, reason=''):
        cur, self.cur = self.cur, None
        cur['state'], cur['reason'] = state, reason
        cur['elapsed_s'] = (cur.get('now') or cur['t0']) - cur['t0']
        self.last = cur
        # a reopened heat-up is already kept: an interruption still hands over its larger overshoot (without a settle time)
        keep = state == 'settled' or cur.get('reopened')
        if keep and self.on_curve:   # queued, in this order: the curve, then the measurement, then (a minute later) the rest window
            self._pending.append((self.on_curve, {'kind': 'heatup', 'started_at_utc': cur.get('started_at_utc'), 'target_c': cur['target_c'], 'start_c': cur['start_c'],
                                                   'mode': cur['mode'], 'interval_s': self.CURVE_STEP_S, 'columns': CURVE_COLUMNS, 'samples': cur['curve'],
                                                   'from_start': cur.get('from_start')}))
        if keep and self.on_settled:
            self._pending.append((self.on_settled, {**self._public(cur, cur.get('now') or cur['t0']), 'state': 'settled'}))

    @staticmethod
    def _public(m, now):
        out = {k: m.get(k) for k in ('state', 'reason', 'target_c', 'mode', 'start_c', 'peak_c', 'started_at_utc', 'from_start')}
        out['reached'] = m['reached']
        # settled within the band without touching the target: no overshoot; still on the way: not known yet
        out['overshoot_c'] = round(m['overshoot_c'], 1) if m['reached'] or m.get('state') == 'settled' else None
        out['settle_s'] = round(m['settle_s']) if m.get('settle_s') is not None else None  # from the peak
        out['total_s'] = round(m['total_s']) if m.get('total_s') is not None else None     # from the start
        out['since_peak_s'] = round(now - m['peak_t']) if m.get('peak_t') is not None and m.get('state') == 'settling' else None
        out['elapsed_s'] = round(m['elapsed_s'] if 'elapsed_s' in m else now - m['t0'])
        known = m.get('hp_t', 0) > 0   # the heater power was seen for some time (an older firmware sends none)
        out['hp_avg'] = round(m['hp_sum'] / m['hp_t'], 1) if known else None
        out['hp_max'] = round(m['hp_max'], 1) if known and m.get('hp_max') is not None else None
        out['hp_saturated_s'] = round(m['hp_full_s']) if known else None
        return out

    def snapshot(self, now=None):
        """{'current': the measurement in progress or None, 'last': the last finished one or None,
        'stable': Brew, no shot, within band_c of the target for hold_s (no heat-up in progress), 'stable_s',
        'band_c', 'hold_s'}; times in seconds, temperatures in °C."""
        now = time.monotonic() if now is None else now
        with self.lock:
            cur = dict(self.cur, state='settling', reason='') if self.cur else None
            last = dict(self.last) if self.last else None
            watched = self.last_seen is not None and now - self.last_seen <= self.GAP_S
            stable_s = now - self.band_since if watched and self.band_since is not None else None
        return {'current': self._public(cur, now) if cur else None, 'last': self._public(last, now) if last else None,
                'stable': stable_s is not None and stable_s >= self.HOLD_S and cur is None,
                'stable_s': round(stable_s) if stable_s is not None else None,
                'band_c': self.BAND_C, 'hold_s': self.HOLD_S}


class ShotHeaterWatch:
    """The heater during a shot (tuning data): the average, the maximum and the seconds at full power of `hp`, and the power at the
    coldest moment (`hp_at_min_temp`, `min_ct`). A link *watcher* on the one shared status stream. A shot is what BrewEndSync calls one
    (`process.a == 1`, Brew, not `process.u`), so a flush or backflush is not recorded; one shorter than MIN_S is not kept, and a gap in
    the stream drops the record (no half record). `on_shot(record)` gets {started_at_utc, duration_s, hp_avg, hp_max, hp_saturated_s,
    hp_at_min_temp, min_ct}; the `hp_*` figures are None when the status carries no heater power (an older firmware)."""

    HP_FULL = HeatupWatch.HP_FULL
    MIN_S = 5.0
    GAP_S = HeatupWatch.GAP_S

    def __init__(self, link=None):
        self.link = link
        self.lock = threading.Lock()
        self.cur = None
        self.gen = None
        self.last_seen = None
        self.skipping = False   # a shot that was already running when the stream (re)appeared: its start is not known, so it is not recorded
        self.on_shot = None

    def __call__(self, msg):
        if msg.get('tp') != 'evt:status' or self.link is None:
            return
        with self.link.cond:
            status, gen = dict(self.link.status), self.link.gen
        self.observe(status, time.monotonic(), gen, utc_now())

    def observe(self, status, now, gen=None, wall=None):
        process = status.get('process') if isinstance(status.get('process'), dict) else {}
        shot = process.get('a') == 1 and status.get('m') == 1 and process.get('u') != 1
        with self.lock:
            fresh_link = gen != self.gen or self.last_seen is None or now - self.last_seen > self.GAP_S
            self.gen, self.last_seen = gen, now
            if fresh_link:
                self.cur = None   # the stream stopped: what was running is not known any more
                self.skipping = shot
            cur = self.cur
            if not shot or self.skipping:
                self.skipping = self.skipping and shot
                self.cur = None
                if cur and now - cur['t0'] >= self.MIN_S:
                    self._finish(cur, now)
                return
            if cur is None:
                cur = self.cur = {'started_at_utc': wall, 't0': now, 'hp_sum': 0.0, 'hp_t': 0.0, 'hp_max': None, 'hp_full_s': 0.0,
                                  'hp_last_t': None, 'min_ct': None, 'hp_at_min': None, 'curve': []}
            try:
                hp = float(status.get('hp'))
            except (TypeError, ValueError):
                hp = None
            if hp is not None and not math.isfinite(hp):
                hp = None
            if hp is not None:
                if cur['hp_last_t'] is not None:
                    dt = max(0.0, now - cur['hp_last_t'])
                    cur['hp_sum'] += hp * dt
                    cur['hp_t'] += dt
                    if hp >= self.HP_FULL:
                        cur['hp_full_s'] += dt
                cur['hp_last_t'] = now
                cur['hp_max'] = hp if cur['hp_max'] is None else max(cur['hp_max'], hp)
            try:
                ct = float(status.get('ct'))
            except (TypeError, ValueError):
                ct = None
            if ct is not None and math.isfinite(ct) and (cur['min_ct'] is None or ct < cur['min_ct']):
                cur['min_ct'], cur['hp_at_min'] = ct, hp
            if len(cur['curve']) < 3600:   # an hour at 1 row/s: a stuck brew flag must not grow memory for ever
                cur['curve'].append(_curve_row(now - cur['t0'], status))
            cur['now'] = now

    def _finish(self, cur, now):
        known = cur['hp_t'] > 0
        record = {'started_at_utc': cur['started_at_utc'], 'duration_s': round(cur.get('now', now) - cur['t0'], 1),
                  'hp_avg': round(cur['hp_sum'] / cur['hp_t'], 1) if known else None,
                  'hp_max': round(cur['hp_max'], 1) if known else None,
                  'hp_saturated_s': round(cur['hp_full_s']) if known else None,
                  'hp_at_min_temp': round(cur['hp_at_min'], 1) if cur['hp_at_min'] is not None else None,
                  'min_ct': round(cur['min_ct'], 1) if cur['min_ct'] is not None else None,
                  'interval_s': 0.5, 'columns': CURVE_COLUMNS, 'curve': cur['curve']}
        if self.on_shot:
            try:
                self.on_shot(record)
            except Exception as e:
                log_failure('live-watch', e)   # a bonus: the machine is never affected


class FlushWatch:
    """How the boiler recovers after a flush or a backflush (tuning data): the dip under the target, the seconds until `ct` is back within
    RECOVER_BAND_C of it, the overshoot in the OVERSHOOT_S after that, and the heater's work meanwhile. A link *watcher* on the one shared
    status stream. A flush is a Brew process the firmware calls a utility one (`process.a == 1` and `process.u == 1`: the flush profile and the
    backflush), so it is not a shot (ShotHeaterWatch and BrewEndSync skip it). One shorter than MIN_S is not kept. Interrupted (a shot, another
    mode, a new target, a gap in the stream, no recovery within GIVE_UP_S, a new flush) before the temperature was back: not kept; interrupted
    after it, the overshoot seen so far is kept. `on_flush(record)` gets {started_at_utc, duration_s, target_c, pre_c, min_c, drop_c,
    recover_s, settle_s, overshoot_c, hp_avg, hp_saturated_s}; `recover_s` is the first time `ct` is within RECOVER_BAND_C of the target (from below),
    `settle_s` the time after which it stays within the band (None when it never settled in the window: it shot above the band and stayed); the `hp_*` figures are None when the status carries no heater power."""

    RECOVER_BAND_C = 1.0   # "back": within this of the target (the PID advice's rule)
    OVERSHOOT_S = 120.0    # after it was back, the highest `ct` over the target is looked for this long
    GIVE_UP_S = 300.0      # no recovery by then: the measurement is dropped
    MIN_S = 3.0
    TARGET_STEP_C = HeatupWatch.TARGET_STEP_C
    HP_FULL = HeatupWatch.HP_FULL
    GAP_S = HeatupWatch.GAP_S

    def __init__(self, link=None):
        self.link = link
        self.lock = threading.Lock()
        self.cur = None
        self.gen = None
        self.last_seen = None
        self.idle_c = None      # the last temperature seen in Brew with no process running: what the flush starts from
        self.skipping = False   # a flush already running when the stream (re)appeared: its start is not known
        self.on_flush = None

    def __call__(self, msg):
        if msg.get('tp') != 'evt:status' or self.link is None:
            return
        with self.link.cond:
            status, gen = dict(self.link.status), self.link.gen
        self.observe(status, time.monotonic(), gen, utc_now())

    @staticmethod
    def _f(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) else None

    def observe(self, status, now, gen=None, wall=None):
        done = None
        with self.lock:
            done = self._observe(status, now, gen, wall)
        if done and self.on_flush:
            try:
                self.on_flush(done)
            except Exception as e:
                log_failure('live-watch', e)   # a bonus: the machine is never affected

    def _observe(self, status, now, gen, wall):
        ct, tt, hp = self._f(status.get('ct')), self._f(status.get('tt')), self._f(status.get('hp'))
        process = status.get('process') if isinstance(status.get('process'), dict) else {}
        brew = status.get('m') == 1
        running = process.get('a') == 1
        flush = brew and running and process.get('u') == 1
        shot = running and process.get('u') != 1
        fresh_link = gen != self.gen or self.last_seen is None or now - self.last_seen > self.GAP_S
        self.gen, self.last_seen = gen, now
        if fresh_link:
            self.cur = None   # the stream stopped: what was running is not known any more
            self.idle_c = None
            self.skipping = flush
        if ct is None or tt is None:
            return None
        cur = self.cur
        if self.skipping:
            self.skipping = flush
            return None
        if not brew or shot or (cur and abs(tt - cur['target_c']) >= self.TARGET_STEP_C):
            self.cur = None
            self.idle_c = None
            return self._close(cur, now) if cur else None
        if flush:
            if cur is None or cur['flush_end'] is not None:   # a new flush (also one that began while the last one recovered)
                pre = cur['pre_c'] if cur else self.idle_c
                done = self._close(cur, now) if cur else None
                self.cur = cur = {'started_at_utc': wall, 't0': now, 'target_c': tt, 'pre_c': pre, 'min_c': ct, 'flush_end': None,
                                  'back_at': None, 'settled_at': None, 'peak_c': None, 'hp_sum': 0.0, 'hp_t': 0.0, 'hp_full_s': 0.0, 'hp_last': None, 'now': now}
                if done:
                    return done
            cur['duration_end'] = now
        elif cur is None:
            if not running:
                self.idle_c = ct
            return None
        elif cur['flush_end'] is None:
            cur['flush_end'] = now
        cur['now'] = now
        cur['min_c'] = min(cur['min_c'], ct)
        if hp is not None:
            if cur['hp_last'] is not None:
                dt = max(0.0, now - cur['hp_last'])
                cur['hp_sum'] += hp * dt
                cur['hp_t'] += dt
                if hp >= self.HP_FULL:
                    cur['hp_full_s'] += dt
            cur['hp_last'] = now
        if cur['flush_end'] is None:
            return None
        if cur['back_at'] is None:
            if ct >= tt - self.RECOVER_BAND_C:
                cur['back_at'] = now
            elif now - cur['flush_end'] > self.GIVE_UP_S:
                self.cur = None
                return None
        if cur['back_at'] is not None:
            cur['peak_c'] = ct if cur['peak_c'] is None else max(cur['peak_c'], ct)
            if abs(ct - tt) <= self.RECOVER_BAND_C:   # settled = inside the band and staying there (an overshoot above it resets)
                if cur['settled_at'] is None:
                    cur['settled_at'] = now
            else:
                cur['settled_at'] = None
            if now - cur['back_at'] >= self.OVERSHOOT_S:
                return self._close(cur, now)
        return None

    def _close(self, cur, now):
        """The record of a measurement that ended (None when it was too short or the temperature never came back)."""
        self.cur = None
        flush_s = (cur.get('duration_end') or cur['t0']) - cur['t0']
        if cur['back_at'] is None or flush_s < self.MIN_S:
            return None
        known = cur['hp_t'] > 0
        return {'started_at_utc': cur['started_at_utc'], 'duration_s': round(flush_s, 1), 'target_c': round(cur['target_c'], 1),
                'pre_c': round(cur['pre_c'], 1) if cur['pre_c'] is not None else None, 'min_c': round(cur['min_c'], 1),
                'drop_c': round(max(0.0, cur['target_c'] - cur['min_c']), 1),
                'recover_s': round(cur['back_at'] - cur['flush_end']),
                'settle_s': round(cur['settled_at'] - cur['flush_end']) if cur['settled_at'] is not None else None,
                'overshoot_c': round(max(0.0, (cur['peak_c'] or cur['target_c']) - cur['target_c']), 1),
                'hp_avg': round(cur['hp_sum'] / cur['hp_t'], 1) if known else None,
                'hp_saturated_s': round(cur['hp_full_s']) if known else None}


class LiveHistory:
    """The Dashboard chart's last 5 minutes, kept on the server: the page draws what arrived while it was hidden
    or another page was open (GET /api/live/history). A link *watcher* like HeatupWatch: it only records while the
    link is open (kept open while the machine answers, keep_open). One sample per STEP_S of the merged status, with the
    wall-clock time in ms; a new machine address starts it over. Kept in memory only.
    """

    WINDOW_S = 5 * 60.0
    STEP_S = 0.5  # GaggiMate 1.9.0 pushes telemetry every 500 ms
    FIELDS = ('ct', 'tt', 'pr', 'pt', 'fl', 'tf', 'cw', 'bw', 'bc', 'scaleSource', 'm')   # bc and scaleSource: whether `cw` is a live weight

    def __init__(self, link=None):
        self.link = link
        self.lock = threading.Lock()
        self.samples = collections.deque()
        self.host = None

    def __call__(self, msg):
        if msg.get('tp') != 'evt:status' or self.link is None:
            return
        with self.link.cond:
            status, host = dict(self.link.status), self.link.host
        self.observe(status, time.time(), host)

    def observe(self, status, wall, host=None):
        process = status.get('process') if isinstance(status.get('process'), dict) else {}
        sample = {k: status.get(k) for k in self.FIELDS if status.get(k) is not None}
        sample['process'] = {'a': 1 if process.get('a') else 0}
        sample['t'] = round(wall * 1000)
        with self.lock:
            if host != self.host:
                self.samples.clear()
                self.host = host
            if self.samples and wall * 1000 - self.samples[-1]['t'] < self.STEP_S * 1000:
                self.samples[-1] = {**sample, 't': self.samples[-1]['t']}  # the newest values, one per step
            else:
                self.samples.append(sample)
            cutoff = (wall - self.WINDOW_S) * 1000
            while self.samples and self.samples[0]['t'] < cutoff:
                self.samples.popleft()

    def snapshot(self, wall=None):
        """{'now': server time in ms, 'samples': [status subset + 't' in ms], oldest first}."""
        wall = time.time() if wall is None else wall
        cutoff = (wall - self.WINDOW_S) * 1000
        with self.lock:
            samples = [dict(s) for s in self.samples if s['t'] >= cutoff]
        return {'now': round(wall * 1000), 'samples': samples}
