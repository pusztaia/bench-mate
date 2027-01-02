"""The Info page (1.6.27): every page and part of BenchMate is in the list and has its texts, what it writes to the GaggiMate and what leaves the home stand in the part itself,
the list says the same as the parts, and the old addresses still open their part."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
html = (WEB / 'info.html').read_text(encoding='utf-8')
js = (WEB / 'info-page.js').read_text(encoding='utf-8')
css = (WEB / 'info.css').read_text(encoding='utf-8')

parts = dict(re.findall(r'<section class="in-part" data-part="(\w+)">(.*?)</section>', html, re.S))
names = {k: re.search(r'<h2 tabindex="-1">([^<]+)</h2>', p).group(1) for k, p in parts.items()}
assert list(names.values()) == ['Dashboard', 'Viewer', 'Analysis', 'Insights', 'Usage', 'Profiles', 'Beans', 'Milk', 'Gear', 'Flavour wheel', 'Coffee water', 'Diagnose',
                                'Telegram bot', "The machine's own interface", 'How it works', 'Your data', 'Version and licence'], names
# every page of the bar and of its switches is opened from its part
opens = set(re.findall(r'<a class="in-btn" href="([\w-]+\.html)">Open ', html))
bar = (WEB / 'ui' / 'shell-bar.js').read_text(encoding='utf-8')
pages = set(re.findall(r'"href": "([\w-]+\.html)', bar)) - {'info.html'}
assert len(pages) >= 11 and pages <= opens, pages - opens
assert all((WEB / f).is_file() for f in opens)

# the list: the parts in their order, and the line under a name is what the part holds
rows = re.findall(r'<a class="in-item" href="#(\w+)" data-to="(\w+)">.*?<b>([^<]+)</b>(?:<small>([^<]+)</small>)?</a>', html)
assert [(h, t, n) for h, t, n, _ in rows] == [(k, k, n) for k, n in names.items()]
for key, _, _, line in rows:
    w, s = ('data-kind="writes"' in parts[key]), ('data-kind="sends"' in parts[key])
    assert line == ('Writes to the machine, sends out' if w and s else 'Writes to the machine' if w else 'Sends out' if s else ''), (key, line)


def box(part, kind):
    return parts[part][parts[part].index(f'data-kind="{kind}"'):]


# what writes to the machine: only these, and the words that matter are there
assert [k for k in parts if 'data-kind="writes"' in parts[k]] == ['dashboard', 'viewer', 'profiles', 'diagnose', 'telegram', 'machine']
for part, words in {'dashboard': ('Start shot / Stop', 'Select on GaggiMate'), 'viewer': ('Write to GaggiMate', 'Also delete on the GaggiMate'), 'profiles': ('Send to GaggiMate',),
                    'diagnose': ('Restore', 'Run backflush', 'makes a backup first', 'never writes a PID'), 'telegram': ('Yes',), 'machine': ('no login',)}.items():
    for w in words:
        assert w in re.sub('<[^>]+>', '', box(part, 'writes')), (part, w)
assert all(('after you confirm' in box(k, 'writes')) == (k != 'machine') for k in parts if 'data-kind="writes"' in parts[k]), 'every write asks first, only the original interface does not'
# what leaves the home: one row per button, in the part that has the button
assert [k for k in parts if 'data-kind="sends"' in parts[k]] == ['viewer', 'insights', 'profiles', 'beans', 'milk', 'diagnose', 'telegram', 'data']
for part, buttons in {'viewer': ('Explain this shot',), 'insights': ('Ask AI',), 'profiles': ('Suggest with AI', 'Ask AI for a setting'), 'beans': ('Read with AI', 'Suggest', 'Translate to English', "A roaster's page"),
                      'milk': ('Find a picture',), 'diagnose': ('Ask AI about the PID',), 'telegram': ('Its messages', '/explain'), 'data': ('Google Drive backup',)}.items():
    assert re.findall(r'<div class="in-row"><b>([^<]+)</b>', box(part, 'sends')) == list(buttons), part
assert 'never prices, bags, usage or shots' in box('beans', 'sends') and 'api.telegram.org' in box('telegram', 'sends')
assert 'benchmate-gemini-api-key' in parts['data'] and 'chown -R 1000:1000 data' in parts['data']

# the addresses from before 1.6.27 go somewhere, a filter is a pressed button, and no id is an anchor the browser would jump to
old = dict(re.findall(r"(\w+): '(\w+)'", js[js.index('const OLD'):js.index('};')]))
assert old == {'privacy': 'data', 'installation': 'version', 'knowledge': 'wheel'} and set(old.values()) <= set(parts) and "name === 'writes'" in js
ids = re.findall(r'\sid="([^"]+)"', html)
assert len(ids) == len(set(ids)) and not set(ids) & (set(parts) | set(old) | {'writes'}), ids
assert set(re.findall(r"(?:\$|say)\('(\w+)'", js)) <= set(ids), set(re.findall(r"(?:\$|say)\('(\w+)'", js)) - set(ids)
assert html.count('aria-pressed=') == 3 and "setAttribute('aria-pressed'" in js
# read only, and what comes from the server is written as text
assert 'innerHTML' not in js and 'method' not in js and 'fold.js' not in html
assert not re.search(r'#[0-9a-fA-F]{3,8}\b', re.sub(r'/\*.*?\*/|#[a-z][\w-]*', '', css, flags=re.S)), 'colours are tokens'
print('Info page test passed.')
