"""Status and machine control on Telegram. Reading: /status, /doctor, /profile. Writing — only after a press on
Yes (telegram_bot.Bot.ask_confirm, 2 minutes, once): /wake (Brew), /sleep (Standby) and a profile picked from
/profiles. The machine's own refusals (a shot running, not ready) come back in words, as on the BenchMate pages.
/menu: buttons for the commands that only read. /heatup and /pid: what BenchMate has collected (the heat-up in progress or the last one,
the PID in effect, the last shot's heater); read only, no AI, nothing asked of the machine."""
import zlib
from datetime import UTC, datetime

import js_engines
import shot_epoch
from bot_notify import _minsec

MODE_NAMES = {0: 'Standby', 1: 'Brew', 2: 'Steam', 3: 'Water', 4: 'Grind'}


def _deg(value):
    return f'{value:.1f} °C' if isinstance(value, (int, float)) else '–'


def status_text(app):
    live = app.live() if app.link_up() else {'connected': False}
    if not live.get('connected'):
        return f'🔴 GaggiMate not reachable at {app.host}.'
    st = live.get('status') or {}
    profile = app.selected_profile() or {}
    system = (st.get('sys') or {}).get('s') if isinstance(st.get('sys'), dict) else None
    lines = [f"☕ GaggiMate · {MODE_NAMES.get(st.get('m'), 'unknown mode')}",
             f"{_deg(st.get('ct'))} (target {_deg(st.get('tt'))})"]
    if profile.get('label'):
        lines.append(f"Profile: {profile['label']}")
    if system:
        lines.append(f'Controller: {system}')
    rows = [r for r in app.shot_rows() if not r.get('deleted')]
    if rows:
        lines.append(f"Last shot: #{shot_epoch.number(rows[-1]['id'])}")
    return '\n'.join(lines)


# the menu: label, command. Only commands that read: Wake and Sleep (and a profile) stay commands with their confirmation
MENU = (('☕ Status', 'status'), ('🩺 Doctor', 'doctor'), ('⏱️ Last shot', 'last'), ('📋 Profiles', 'profiles'), ('🫘 Coffee left', 'bag'), ('📊 This week', 'digest'),
        ('🎛️ PID', 'pid'), ('🌡️ Heat-up', 'heatup'))


# the icons of the commands you type (the ones on the menu carry theirs in MENU); any other command gets the plain one
TYPED_ICONS = {'wake': '☀️', 'sleep': '💤', 'explain': '💡', 'fix': '✏️', 'skip': '⏭️', 'profile': '🎯'}
PLAIN_ICON = '🔹'


def menu_text(help_entries):
    """The menu message: an icon, a name and a short description for every button, then the commands you type. The descriptions are the texts the commands
    were registered with (help_entries: [(name, text)]), so they are written once."""
    texts = dict(help_entries)
    lines = ['Menu']
    for label, command in MENU:
        if texts.get(command):
            lines.append(f'{label} — {texts[command][:1].upper()}{texts[command][1:]}')
    typed = [(name, text) for name, text in help_entries if name not in {c for _, c in MENU} and name not in ('menu', 'help', 'start')]
    if typed:
        lines += ['', 'Type:'] + [f"{TYPED_ICONS.get(name, PLAIN_ICON)} /{name} — {text[:1].upper()}{text[1:]}" for name, text in typed]
    return '\n'.join(lines)


def _offer_token(offer):
    """A short token of the offered profile ids: a button of an old /profiles list is told apart from the current one."""
    return format(zlib.crc32('|'.join(str(o['id']) for o in offer).encode('utf-8')) & 0xffff, '04x')


def _when(iso):
    try:
        moment = datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
    except ValueError:
        return None
    moment = (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone()
    return f'{moment.day} {moment:%b %H:%M}'


def _num(value, digits=1):
    return f'{value:.{digits}f}' if isinstance(value, (int, float)) else None


def _heatup_line(m):
    """'Last heat-up: 25.0 → 93.0 °C in 6 min 40 s · overshoot 0.8 °C · settled 40 s after the peak'; what is not known is left out."""
    line = f"Last heat-up: {_num(m.get('start_c'))} → {_num(m.get('target_c'))} °C"
    if m.get('total_s') is not None:
        line += f" in {_minsec(m['total_s'])}"
    if _num(m.get('overshoot_c')):
        line += f" · overshoot {_num(m['overshoot_c'])} °C"
    if m.get('settle_s') is not None:
        line += f" · settled {m['settle_s']} s after the peak"
    return line


def _heater_line(m, label='Heater'):
    if not isinstance(m.get('hp_avg'), (int, float)):
        return None
    line = f"{label}: avg {m['hp_avg']:.0f} %"
    if isinstance(m.get('hp_max'), (int, float)):
        line += f" · max {m['hp_max']:.0f} %"
    if m.get('hp_saturated_s') is not None:
        line += f" · {m['hp_saturated_s']} s at full power"
    return line


def heatup_text(snap):
    snap = snap or {}
    cur, last, lines = snap.get('current'), snap.get('last'), []
    if cur:
        lines.append(f"Heating up: {_num(cur.get('start_c'))} → {_num(cur.get('target_c'))} °C · {_minsec(cur.get('elapsed_s'))}")
        if cur.get('reached') and _num(cur.get('peak_c')):
            lines.append(f"Peak {_num(cur['peak_c'])} °C (+{_num(cur.get('overshoot_c')) or '0.0'} °C)" + (f", settling for {cur['since_peak_s']} s" if cur.get('since_peak_s') is not None else ''))
        else:
            lines.append('Not at the target yet.')
    elif snap.get('stable') and snap.get('stable_s') is not None:
        lines.append(f"Stable at the target for {_minsec(snap['stable_s'])}.")
    if last:
        if last.get('state') == 'settled':
            lines.append(_heatup_line(last))
            if _heater_line(last):
                lines.append(_heater_line(last))
        else:
            lines.append(f"Last heat-up was interrupted ({last.get('reason') or 'no reason given'}).")
    if not lines:
        return 'No heat-up seen yet. BenchMate measures one whenever the machine heats up while it is connected.'
    return '\n'.join(lines)


def pid_text(info, link=None):
    info = info or {}
    found, heat, shot = info.get('pid'), info.get('heatup'), info.get('shot')
    values = (found or {}).get('values') or {}
    if values:
        line = 'PID: ' + ' · '.join(f"{name} {values.get(key, 0):g}" for name, key in (('Kp', 'kp'), ('Ki', 'ki'), ('Kd', 'kd'), ('Kff', 'kf')))
        seen = _when(found.get('seen_since_utc'))
        lines = [line + (f' · seen since {seen}' if seen else '')]
    else:
        lines = ['PID: not seen yet — BenchMate reads it from the machine while it is connected.']
    if heat:
        line = _heatup_line(heat)
        ripple = _num((heat.get('rest') or {}).get('p2p'))
        lines.append(line + (f' · rest ripple {ripple} °C' if ripple else ''))
    else:
        lines.append('No settled heat-up kept yet.')
    if shot:
        heater = shot.get('heater')
        if heater and _heater_line(heater):
            lines.append(f"Last shot #{shot_epoch.number(shot.get('id'))}: " + _heater_line(heater, 'heater').replace('heater: ', 'heater ', 1))
            if _num(heater.get('min_ct')) and isinstance(heater.get('hp_at_min_temp'), (int, float)):
                lines.append(f"Coldest {_num(heater['min_ct'])} °C with the heater at {heater['hp_at_min_temp']:.0f} %")
        else:
            lines.append(f"Last shot #{shot_epoch.number(shot.get('id'))}: no heater record.")
        if shot.get('pid_changed'):
            lines.append('The PID changed while it ran.')
    if link:
        lines.append(f'Details: {link}')
    return '\n'.join(lines)


def install(bot, app, on_wake=None):
    def cmd_status(_args):
        bot.send(status_text(app))

    def cmd_doctor(_args):
        lines = []
        try:
            report = app.health()
            items = report.get('items') or []
            bad = [i for i in items if i.get('score') is not None and i.get('severity') != 'good']
            scored = [i for i in items if i.get('score') is not None]
            if not bad:
                lines.append(f'All {len(scored)} checks fine')
            else:
                lines.append(f"Health {report.get('score', '–')}")
                lines += [f"{i['label']} — {i.get('status')} ({i['score']})" for i in bad]
                link = app.page_link('diagnose.html')
                if link:
                    lines.append(f'Details: {link}')
        except Exception as e:
            lines.append(f'⚠️ Health check failed: {e}')
        if lines and not lines[0].startswith('⚠️'):
            lines[0] = '🩺 ' + lines[0]
        ai = app.ai_status()
        lines += ['', 'Node.js: ' + ('ok' if js_engines.available() else 'missing (no diagnosis)'),
                  'AI: ' + (ai.get('model') if ai.get('enabled') else 'not set up'),
                  f'BenchMate {app.version} · GaggiMate {app.host}']
        bot.send('\n'.join(lines))

    def cmd_profile(_args):
        p = app.selected_profile()
        if not p:
            return bot.send('No selected profile known yet (sync the profiles in BenchMate).')
        phases = ', '.join(f"{ph.get('name')} {ph.get('duration'):g} s" if isinstance(ph.get('duration'), (int, float)) else str(ph.get('name'))
                           for ph in p.get('phases') or [])
        extra = f"\nDose: {p['dose']:g} g" if isinstance(p.get('dose'), (int, float)) else ''
        return bot.send(f"{p.get('label')}\n{phases}{extra}")

    def cmd_profiles(args):
        try:
            profiles = [p for p in app.machine_profiles() if not p.get('utility') and str(p.get('id')) not in ('flush', 'descale')]
        except Exception as e:
            return bot.send(f'🔴 GaggiMate not reachable: {e}')
        if args.strip().lower() != 'all':
            profiles = [p for p in profiles if p.get('favorite')]
        if not profiles:
            return bot.send('No favourite profiles — /profiles all lists every one.')
        bot.state['profiles_offer'] = [{'id': p['id'], 'label': p.get('label') or p['id']} for p in profiles]
        token = _offer_token(bot.state['profiles_offer'])
        rows = [[(('● ' if p.get('selected') else '') + (p.get('label') or p['id'])[:40], f'p:{token}.{i}')] for i, p in enumerate(profiles)]
        return bot.send('Pick a profile:', rows)

    def on_profile(payload, _mid):
        offer = bot.state['profiles_offer']
        token, _, index = payload.partition('.')
        try:
            if token != _offer_token(offer):   # a button of an older list, whose numbers now mean other profiles
                raise ValueError
            p = offer[int(index)]
        except (ValueError, IndexError):
            return bot.send('That list is old — send /profiles again.')
        return bot.ask_confirm('select', p, f"Select {p['label']}?")

    def do_select(arg):
        try:
            app.select_profile(arg['id'])
        except Exception as e:
            return f'⚠️ Not selected: {e}'
        return f"{arg['label']} is selected."

    def do_mode(arg):
        try:
            result = app.set_mode(arg['mode'])
        except Exception as e:
            if type(e).__name__ == 'MachineBusy':
                return f'⚠️ Not now — {e}.'
            return f'⚠️ Not switched: {e}'
        switched = result.get('ok', True)
        if arg['mode'] == 1 and on_wake and switched:   # the ready watch only for a machine that did switch
            on_wake()
            return "Brew mode — I'll tell you when it is ready."
        return f"{arg['label']} mode." if switched else f"⚠️ The machine did not switch to {arg['label']}."

    bot.register('status', cmd_status, 'mode, temperature, connectivity')
    bot.register('doctor', cmd_doctor, 'the health check and the bot itself')
    bot.register('profile', cmd_profile, 'the selected profile')
    bot.register('profiles', cmd_profiles, 'select a favourite profile (or /profiles all)')
    def cmd_heatup(_args):
        bot.send('🌡️ ' + heatup_text(app.heatup()))

    def cmd_pid(_args):
        bot.send('🎛️ ' + pid_text(app.pid_info(), app.page_link('diagnose.html')))

    def cmd_menu(_args):
        bot.send(menu_text(bot.help), [[(label, f'm:{command}') for label, command in MENU[i:i + 2]] for i in range(0, len(MENU), 2)])

    def on_menu(payload, _mid):
        # looked up when pressed (the other modules register their commands after this one); only what the menu offers runs
        if payload not in {command for _, command in MENU} or payload not in bot.commands:
            return bot.send('That is not on the menu — /menu shows the buttons.')
        return bot.commands[payload]('')

    bot.register('menu', cmd_menu, 'buttons for the commands')
    bot.register('start', cmd_menu, None)  # /start and /help open the menu (with a line of description for every entry)
    bot.register('help', cmd_menu, None)
    bot.register('pid', cmd_pid, "the PID in effect, the last heat-up and the last shot's heater")
    bot.register('heatup', cmd_heatup, 'the heat-up in progress, or the last one')
    bot.on_callback('m', on_menu)
    bot.register('wake', lambda _a: bot.ask_confirm('mode', {'mode': 1, 'label': 'Brew'}, 'Switch GaggiMate to Brew?'),
                 "turn the machine on (Brew); I'll tell you when it is ready")
    bot.register('sleep', lambda _a: bot.ask_confirm('mode', {'mode': 0, 'label': 'Standby'}, 'Switch GaggiMate to Standby?'),
                 'back to standby')
    bot.on_callback('p', on_profile)
    bot.action('mode', do_mode)
    bot.action('select', do_select)
