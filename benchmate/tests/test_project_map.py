"""The project map's code graph (project-map/build_map.py -> .code-graph/graph.json, the format of the code-graph skill): the build
runs, the graph has the hand-written descriptions and the new links (calls, machine messages, data files, docs), and the skill's
ask.py, when installed, names the right files. Offline: it only reads this folder."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import pathlib
import subprocess
import sys
import tempfile

APP = pathlib.Path(__file__).resolve().parent.parent
SKILL = pathlib.Path.home() / '.claude' / 'skills' / 'code-graph'


def build():
    """Builds into a temporary folder (--out): the test never rewrites the committed page or the real graph."""
    page = APP / 'project-map' / 'project-map.html'
    before = page.stat().st_mtime if page.exists() else None
    out = pathlib.Path(tempfile.mkdtemp())
    r = subprocess.run([sys.executable, 'project-map/build_map.py', '--out', str(out)], cwd=APP, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    assert r.returncode == 0, r.stderr[-2000:]
    assert (out / 'project-map.html').exists(), 'no page in --out'
    assert (page.stat().st_mtime if page.exists() else None) == before, 'the committed page was rewritten'
    return json.loads((out / 'graph.json').read_text(encoding='utf-8'))


def graph_only_writes_no_page():
    """--graph-only (what the code-graph skill runs) writes the graph and leaves the page alone."""
    out = pathlib.Path(tempfile.mkdtemp())
    r = subprocess.run([sys.executable, 'project-map/build_map.py', '--graph-only', '--out', str(out)], cwd=APP, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    assert r.returncode == 0, r.stderr[-2000:]
    assert (out / 'graph.json').exists() and not (out / 'project-map.html').exists(), sorted(p.name for p in out.iterdir())
    for cfg in (APP / '.code-graph' / 'config.json', APP.parent / '.code-graph' / 'config.json'):
        assert '--graph-only' in json.loads(cfg.read_text(encoding='utf-8'))['build'], cfg


def edge(g, t, a=None, b=None, b_has=None):
    labels = {n['id']: n['label'] for n in g['nodes']}
    return any(e['t'] == t and (a is None or e['a'] == a) and (b is None or e['b'] == b) and (b_has is None or b_has in labels.get(e['b'], ''))
               for e in g['edges'])


def main():
    graph_only_writes_no_page()
    g = build()
    assert g['version'] == 1 and g['builder'] == 'build_map.py', (g.get('version'), g.get('builder'))
    nodes = {n['id']: n for n in g['nodes']}
    assert nodes['py:milk_logo']['kind'] == 'file' and nodes['py:milk_logo']['file'] == 'backend/milk_logo.py'
    assert "milk's logo" in nodes['py:milk_logo']['desc'], nodes['py:milk_logo']['desc']
    assert edge(g, 'call', b='sym:py:common:write_json'), 'no call into common.write_json'
    assert edge(g, 'ws', a='py:machine_control', b='ws:req:profiles:save'), 'no ws edge from machine_control'
    assert edge(g, 'serve', a='api:POST /api/machine/backflush', b='py:routes_machine'), 'the handler file serves its route'
    assert edge(g, 'serve', a='api:POST /api/machine/backflush', b='py:machine_control'), 'what the handler calls serves it too'
    assert edge(g, 'data', b_has='milk-logos.json'), 'no data edge to milk-logos.json'
    data = {n['label'] for n in g['nodes'] if n['kind'] == 'data'}
    assert 'telegram/state.json' in data and 'shot-favorites.json' in data, sorted(data)   # joined to a data folder: the whole path
    assert {'roasters.json', 'last.json'} <= data, sorted(data)   # A_FILE, B_FILE = …; FILES = (…)
    for stray in ('shot-000257.json', 'places.json', 'manifest.json', 'data'):   # a docstring example, web/, inside a zip, a word
        assert stray not in data, (stray, sorted(data))
    assert edge(g, 'doc', a='doc:milk.md', b='py:milk_store'), 'no doc edge milk.md -> milk_store'
    assert edge(g, 'tests', a='test:test_milk_logo.py', b='py:milk_logo'), 'no tests edge'
    assert all('\\' not in (n.get('file') or '') for n in g['nodes'])
    for name in ('GEMINI_API_KEY', 'BENCHMATE_ALLOWED_NETS', 'BENCHMATE_GEMINI_MODEL'):   # read through helpers / constants too
        assert 'env:' + name in nodes, name

    if (SKILL / 'ask.py').exists():
        sys.path.insert(0, str(SKILL))
        import ask
        t = '\n'.join(ask.ask(g, 'milk logo'))
        assert 'backend/milk_logo.py' in t and 'docs/claude/milk.md' in t, t
        t = '\n'.join(ask.ask(g, 'req:profiles:save'))
        assert 'backend/machine_control.py' in t, t
        t = '\n'.join(ask.ask(g, 'write_json'))
        assert 'called by:' in t and 'called by: -' not in t, t
    else:
        print('note: the code-graph skill is not installed here; the ask checks were skipped')
    print('ok')


if __name__ == '__main__':
    main()
