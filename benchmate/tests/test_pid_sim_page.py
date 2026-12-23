"""The PID simulator (1.5.5): the Diagnose PID section draws the card, it has the four sliders, the three scenarios, the presets and the chart
containers, nothing in it sends to the machine, and the card's colours are tokens. The behaviour of the model: tests/run-pid-sim.mjs."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
read = shellbar.read_source

page, card, engine, html = read('pid-page.js'), read('pid-sim-card.js'), read('pid-sim.js'), read('diagnose.html')
assert "from './pid-sim-card.js'" in page and 'simCardHtml(simCtx())' in page and 'mountSim(root, simCtx())' in page
for key in ('kp', 'ki', 'kd', 'kff'):
    assert f"key: '{key}'" in card, key
for scenario in ('heatup', 'shot', 'step', 'recorded'):
    assert f"id: '{scenario}'" in card, scenario
for needle in ('data-preset="now"', 'data-preset="model"', 'data-preset="p"', 'data-act="best"', 'data-act="pin"', 'id="pidSimPins"', 'data-pin-use', 'data-pin-del', 'optimizeK', 'data-preset="advice"', 'pidSimShot', '/api/pid/curves?kind=shot', 'id="pidSimChart"', 'id="pidSimRead"', 'The model assumes' if False else 'What the model assumes'):
    assert needle in card, needle
# read-only: no request leaves the card or the engine
assert not re.search(r'XMLHttpRequest|WebSocket|sendBeacon|method:\s*[\'"]P|POST', card + engine), 'the simulator never writes: reads only'
assert not re.search(r'fetch\(', engine), 'the engine is pure'
assert card.count('fetch(') == 1 and "api = async path => { const r = await fetch(path)" in card, 'the card has one read (GET), for the recorded curves'
assert 'pid-sim' in html and '.pid-sim-chart .temp{stroke:var(--gm-temp)' in html
css = html[html.index('/* 1.5.5: the PID simulator'):]
css = css[:css.index('</style>')]
assert not re.search(r'#[0-9a-fA-F]{3,6}\b', css), 'the simulator takes tokens, no colour literal'
# 1.5.9: its own line colours (no categorical tokens), the radio keys, the described chart, the touch rules
assert '--gm-sim-ff:' in read('theme.css') and read('theme.css').count('--gm-sim-p:') == 2, 'the lines have their own colours in both themes'
assert 'var(--gm-cat-' not in css, 'the simulator takes its own tokens for the lines'
assert "'ArrowRight'" in card and 'tabindex="${S.name === s.id ? 0 : -1}"' in card, 'the scenario switch is a radio group with the arrows'
assert 'aria-describedby="pidSimRead"' in card
assert '@media(pointer:coarse){\n    .pid-sim-scen button{min-height:44px' in html
assert 'pid-sim-actions' in card and 'pid-sim-preset-grid' in card and 'pid-sim-vals' in card, 'the actions block and the compact pins table'
# 1.5.11: the pump flow card and the simulator's pump limit: both read only
pump_card, pump_js = read('pump-model-card.js'), read('pump-model.js')
assert "from './pump-model-card.js'" in page and 'pumpCardHtml({ ...state.pump, shots: state.norm, history: state.pumpHist })' in page and "api('/api/pump/history')" in page and 'loadPumpShots' in page and "api('/api/machine/pump-model')" in page
assert not re.search(r'fetch\(|XMLHttpRequest|WebSocket|POST', pump_card + pump_js), 'the pump model files are pure: they read nothing and write nothing'
assert "from './pump-model.js'" in card and 'id="pidSimBar"' in card and 'ctx.pump' in card and card.count('fetch(') == 1
assert '.pid-pump-chart .curve{stroke:var(--gm-flow)' in html and not re.search(r'#[0-9a-fA-F]{3,6}\b', html[html.index('.pid-pump-chart'):html.index('.pid-model-chart path')])
print('the PID simulator is wired in and read only')
