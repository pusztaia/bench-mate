"""The bot's notifications. New shots (after the brew-end sync) start the questionnaire — the first start only
marks the newest shot, so the old ones are never asked about; Ready after a Wake from the bot (HeatupWatch: stable
at the target), also when the machine woke by itself (Standby -> Brew on the link); GaggiMate offline after 1 minute and back; backflush due (once a day, after 08:00); the machine's water tank and scale battery warnings (after 30 s, once while they last); new firmware
(once per version, with a link to Diagnose -> Update and backup); the weekly digest. Each kind can be switched off in Settings -> Telegram; quiet hours are
the bot's (telegram_bot.Bot.send)."""
import logging
import threading

from bot_analysis import digest_text
from telegram_bot import in_quiet

log = logging.getLogger('telegram')

OFFLINE_S = 60   # a short Wi-Fi drop or a restart passes; longer is worth a message (5 minutes until 1.5.81)
READY_GIVE_UP_S = 1800
MISSING_TRIES = 20   # syncs a shot whose file cannot be read is tried before the later shots are offered anyway
BACKFLUSH_HOUR = 8
WARN_HOLD_S = 30   # a warning must last this long before it is sent (a tank refilled at once never pings)
# The machine's warnings (evt:status 'warn', firmware 1.9+) worth a message. Not 'temperature' (active during every heat-up), 'scaleConnected'
# (whenever the scale is off), 'flush' / 'switch' (part of making coffee), 'backflush' / 'descaling' (their own schedule).
WARNINGS = {'water': '💧 Water tank low — refill it.', 'scaleBattery': '🪫 Scale battery low — charge it.'}


def _minsec(seconds):
    seconds = int(round(seconds or 0))
    return f'{seconds // 60} min {seconds % 60} s' if seconds >= 60 else f'{seconds} s'


class Notifier:
    def __init__(self, bot, app, questionnaire):
        self.bot, self.app, self.q = bot, app, questionnaire
        self._lock = threading.RLock()  # the tick and the link's own thread both look at the offline marks
        self._missing = {}   # shot id -> syncs in which its file could not be read
        self._mode = None    # the machine mode at the last tick (None: not known, e.g. right after a start)
        self._warn_since = {}  # warning key -> clock when it was first seen active
        bot.tickers.append(self.tick)

    def _on(self, kind):
        return self.bot.settings['notify'].get(kind, False)

    def _mark(self, key, value=None):
        """Read a mark (value None) or set it: a new dict under the state's lock, saved (never mutate in place)."""
        if value is None:
            return self.bot.state['marks'].get(key)
        with self.bot.state.lock:
            self.bot.state['marks'] = {**self.bot.state['marks'], key: value}
        return value

    # -- new shots --------------------------------------------------------------------------------------------
    def on_synced(self, result=None):
        # the newest shot is the latest start time, not the highest number: the numbers start again after the machine is reset
        order = {r['id']: (r.get('timestamp_iso_utc') or '', r['id']) for r in self.app.shot_rows()
                 if not r.get('deleted') and isinstance(r.get('id'), int)}
        if not order:
            return
        last, ts = self.bot.state['last_shot_id'], self.bot.state['last_shot_ts']
        mark = (ts, last) if ts else order.get(last)  # a state without a time (up to 1.5.86): the marked shot's own
        if mark is None:
            self._seen(order, max(order, key=order.get))  # the first start, or the marked shot is not here: nothing old is asked about
            return
        new = sorted((i for i in order if order[i] > mark), key=order.get)
        if not new:
            return
        if not self._on('shot'):
            self._seen(order, new[-1])
            print(f'[telegram] new shot(s) {", ".join("#" + str(i) for i in new)}: not offered, the shot notification is off')
            return
        # a shot is marked as dealt with only after the offer was made (or was ruled out for good); a shot file that cannot be read
        # yet, or an unexpected error, stops here and is tried again at the next sync (the later shots wait behind it)
        for sid in new:
            try:
                offered, why = self.q.offer_why(sid)
            except Exception as e:
                print(f'[telegram] shot #{sid}: the offer failed ({type(e).__name__}); it is tried again at the next sync')
                return
            if why == 'missing':
                tries = self._missing[sid] = self._missing.get(sid, 0) + 1
                if tries < MISSING_TRIES:
                    print(f'[telegram] shot #{sid}: its file cannot be read yet; it is tried again at the next sync')
                    return
                print(f'[telegram] shot #{sid}: its file could not be read in {tries} syncs; given up so the later shots are offered')
            self._seen(order, sid)
            print(f'[telegram] shot #{sid}: {"offered (" + why + ")" if offered else "not offered: " + why}')

    def _seen(self, order, sid):
        self.bot.state.update(last_shot_id=sid, last_shot_ts=order[sid][0])

    # -- ready ------------------------------------------------------------------------------------------------
    def expect_ready(self):
        self.bot.state['wake_requested'] = self.bot.clock()
        self.bot.state['wake_auto'] = False

    def _woke(self):
        """Standby -> Brew seen on the link (the machine's own schedule, its button, the web UI): await Ready as after a /wake."""
        mode = (self.app.machine_status() or {}).get('m')
        prev, self._mode = self._mode, mode
        if prev == 0 and mode == 1 and self.bot.state['wake_requested'] is None:
            self.bot.state['wake_requested'] = self.bot.clock()
            self.bot.state['wake_auto'] = True
        elif prev == 1 and mode not in (1, None) and self.bot.state['wake_requested'] is not None:
            self.bot.state['wake_requested'] = None   # back to Standby or Steam before it settled: nothing to report, no "not stable" warning

    def _ready(self):
        since = self.bot.state['wake_requested']
        if since is None:
            return
        snap = self.app.heatup() or {}
        # a wake-up you did not ask for never rings in quiet hours, neither Ready nor the give-up (and both are stale by morning)
        say = self._on('ready') and not (self.bot.state['wake_auto'] and in_quiet(self.bot.settings, self.bot.now()))
        if snap.get('stable'):
            last = snap.get('last') or {}
            target = last.get('target_c')
            took = f", stable ({_minsec(last['total_s'])})" if last.get('total_s') else ', stable'
            if say:
                self.bot.send(f"🔥 Ready — {target:.1f} °C{took}" if isinstance(target, (int, float)) else f'🔥 Ready{took}', kind='ready')
            self.bot.state['wake_requested'] = None
        elif self.bot.clock() - since > READY_GIVE_UP_S:
            if say:
                self.bot.send('⚠️ GaggiMate is not stable after 30 min — I stopped waiting.', kind='ready')
            self.bot.state['wake_requested'] = None

    # -- offline ----------------------------------------------------------------------------------------------
    def link_came_up(self):
        """The machine link tells it the moment a connection is open: 'back online' goes out at once, not at the next tick."""
        if self.bot.stopping.is_set():
            return
        self._offline()

    def _offline(self):
        with self._lock:
            self._offline_check()

    def _offline_check(self):
        now = self.bot.clock()
        if self.app.link_up():
            if self._mark('offline_sent'):
                if self._on('offline'):
                    self.bot.send('🟢 GaggiMate is back online.', kind='offline')
            if self._mark('down_since') or self._mark('offline_sent'):
                self._mark('down_since', 0)
                self._mark('offline_sent', False)
            return
        down = self._mark('down_since')
        if not down:
            down = self._mark('down_since', now)
            self._mark('down_at', self.bot.now().strftime('%H:%M'))  # the wall time for the message
        if not self._mark('offline_sent') and now - down >= OFFLINE_S:
            self._mark('offline_sent', True)
            if self._on('offline'):
                self.bot.send(f"🔴 GaggiMate not reachable since {self._mark('down_at')} ({self.app.host}).", kind='offline')

    # -- machine warnings ------------------------------------------------------------------------------------
    def _warnings(self):
        status = self.app.machine_status()
        if status is None or not isinstance(status.get('warn'), list):
            return  # not known now (or an older firmware): the marks stay as they are
        active = {w.get('k') for w in status['warn'] if isinstance(w, dict) and w.get('a') is True
                  and isinstance(w.get('l'), int) and w['l'] >= 1 and w.get('k') in WARNINGS}
        now, sent = self.bot.clock(), list(self._mark('warn_sent') or [])
        for key in list(self._warn_since):
            if key not in active:
                del self._warn_since[key]
        cleared = [k for k in sent if k not in active]
        sent = [k for k in sent if k in active]
        for key in sorted(active):
            since = self._warn_since.setdefault(key, now)
            if key not in sent and now - since >= WARN_HOLD_S:
                sent.append(key)  # kept even when switched off: it is sent again only after it clears
                if self._on('warn'):
                    self.bot.send(WARNINGS[key], kind='warn')
        if cleared or sent != list(self._mark('warn_sent') or []):
            self._mark('warn_sent', sent)

    # -- backflush, firmware ----------------------------------------------------------------------------------
    def _hourly(self, key):
        """True at most once per local wall-clock hour, and only from BACKFLUSH_HOUR on (keeps machine reads rare)."""
        now = self.bot.now()
        if now.hour < BACKFLUSH_HOUR:
            return False
        stamp = now.strftime('%Y-%m-%d %H')
        if self._mark(key) == stamp:
            return False
        self._mark(key, stamp)
        return True

    def _backflush(self):
        if not self._on('backflush') or self._mark('bf_sent') == self.bot.now().date().isoformat():
            return
        if not self._hourly('bf_checked'):
            return
        bf = (self.app.cleaning() or {}).get('backflush') or {}
        if bf.get('due'):
            self._mark('bf_sent', self.bot.now().date().isoformat())  # the day is used up only by a sent message
            self.bot.send(f"🧽 Backflush due — {bf.get('shots_since', '?')} shots since the last one.", kind='backflush')

    def _firmware(self):
        if not self._on('firmware') or not self._hourly('fw_checked'):
            return
        ota = self.app.ota() or {}
        latest = ota.get('latestVersion')
        if latest and (ota.get('displayUpdateAvailable') or ota.get('controllerUpdateAvailable')) and self._mark('firmware') != latest:
            self._mark('firmware', latest)
            link = self.app.page_link('diagnose.html#update')
            more = f'\nUpdate it on Diagnose → Update and backup: {link}' if link else ''  # the update itself is only there, never from the chat
            self.bot.send(f"⬆️ New GaggiMate firmware: {latest} (you have {ota.get('displayVersion') or '?'}).{more}", kind='firmware')

    # -- weekly digest ----------------------------------------------------------------------------------------
    def _weekly(self):
        if not self._on('digest'):
            return
        now, day = self.bot.now(), self.bot.settings['digest_day']
        week = '%d-W%02d' % now.isocalendar()[:2]
        if now.weekday() != day['weekday'] or now.strftime('%H:%M') < day['time'] or self._mark('digest') == week:
            return
        self._mark('digest', week)
        self.bot.send(digest_text(self.app.insights_rows(), now), kind='digest')

    def tick(self):
        for part in (self._woke, self._ready, self._offline, self._warnings, self._backflush, self._firmware, self._weekly):
            try:
                part()
            except Exception as e:  # the type only: a message may hold a URL or a token
                log.error('telegram: notification %s failed (%s)', part.__name__, type(e).__name__)
