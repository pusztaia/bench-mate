// @ts-check
// ui-specimen.html: the toggles (theme, light palette, density, frame width), the colour swatches with their contrast against --gm-surface, the palette comparison, and the demo dialogs.
// Developer page: nothing here talks to the server or the machine.
const $ = s => document.querySelector(s);
const root = document.documentElement;
const KEY = 'gm-specimen';
const state = { palette: 'current', density: 'auto', width: 'fit' };
try { Object.assign(state, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch { /* defaults */ }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* not kept */ } };

const TOKENS = {
  Surfaces: ['--gm-bg', '--gm-surface', '--gm-surface-2', '--gm-sunken', '--gm-popover'],
  'Text and lines': ['--gm-text', '--gm-muted', '--gm-faint', '--gm-line', '--gm-line-strong', '--gm-line-focus'],
  Action: ['--gm-accent', '--gm-accent-strong', '--gm-on-accent', '--gm-accent-soft'],
  'Data series (fixed)': ['--gm-pressure', '--gm-flow', '--gm-temp', '--gm-weight'],
  Status: ['--gm-good', '--gm-warn', '--gm-crit', '--gm-info', '--gm-neutral', '--gm-good-soft', '--gm-warn-soft', '--gm-crit-soft', '--gm-info-soft', '--gm-neutral-soft'],
  'Brand and machine context': ['--gm-coffee', '--gm-crema', '--gm-foam'],
};
const TEXT_ON_SURFACE = new Set(['--gm-text', '--gm-muted', '--gm-faint', '--gm-accent', '--gm-accent-strong', '--gm-good', '--gm-warn', '--gm-crit', '--gm-info', '--gm-pressure', '--gm-flow', '--gm-temp', '--gm-weight']);

function toRGB(css) { const m = /rgba?\((\d+)[ ,]+(\d+)[ ,]+(\d+)/.exec(css); return m ? [+m[1], +m[2], +m[3]] : null; }
function lum([r, g, b]) { const c = [r, g, b].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; }
function ratio(a, b) { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + .05) / (lo + .05); }

function resolved(token) {                       // the computed colour of a token (color-mix results included), through a probe element
  const probe = document.createElement('i');
  probe.style.cssText = `position:absolute;visibility:hidden;color:var(${token})`;
  document.body.appendChild(probe);
  const v = getComputedStyle(probe).color;
  probe.remove();
  return v;
}

function swatches() {
  const host = $('#swatches');
  const surface = toRGB(resolved('--gm-surface'));
  host.innerHTML = '';
  for (const [group, list] of Object.entries(TOKENS)) {
    const h = document.createElement('div');
    h.style.cssText = 'grid-column:1/-1;font-size:var(--gm-fs-small);font-weight:600;margin-top:var(--gm-space-2)';
    h.textContent = group;
    host.appendChild(h);
    for (const t of list) {
      const el = document.createElement('div');
      el.className = 'sp-sw';
      const col = resolved(t), c = toRGB(col);
      let aa = '';
      if (TEXT_ON_SURFACE.has(t) && c && surface) { const r = ratio(c, surface); aa = ` · <b class="sp-aa"${r < 4.5 ? ' data-fail' : ''}>${r.toFixed(2)}${r < 4.5 ? ' ✕' : ' ✓'}</b>`; }
      el.innerHTML = `<i style="--sp-c:var(${t})"></i><code>${t}</code><span>${col.replace(/\s+/g, ' ')}${aa}</span>`;
      host.appendChild(el);
    }
  }
}

function compare() {
  const tpl = $('#cmpTpl');
  for (const id of ['#cmpCurrent', '#cmpWarm']) {
    const host = $(id);
    host.querySelector('.gm-card')?.remove();
    host.appendChild(tpl.content.cloneNode(true));
  }
}

function apply() {
  const theme = (() => { try { return localStorage.getItem('gm-theme'); } catch { return null; } })();
  root.dataset.theme = theme || (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
  if (state.palette === 'warm') root.dataset.palette = 'warm'; else delete root.dataset.palette;
  if (state.density === 'comfortable' || state.density === 'compact') root.dataset.density = state.density; else delete root.dataset.density;
  $('#frame').style.setProperty('--sp-w', state.width === 'fit' ? 'none' : `${state.width}px`);
  const current = { theme: theme || 'system', palette: state.palette, density: state.density, width: state.width };
  document.querySelectorAll('#spControls [data-set]').forEach(b => b.setAttribute('aria-pressed', String(current[b.dataset.set] === b.dataset.v)));
  swatches();
}

$('#spControls').addEventListener('click', e => {
  const b = e.target.closest('[data-set]');
  if (!b) return;
  const { set, v } = b.dataset;
  if (set === 'theme') {
    try { if (v === 'system') localStorage.removeItem('gm-theme'); else localStorage.setItem('gm-theme', v); } catch { /* not kept */ }
  } else { state[set] = v; save(); }
  apply();
});

// demo dialogs and drawer
document.querySelectorAll('[data-open]').forEach(b => b.addEventListener('click', () => document.getElementById(b.dataset.open).showModal()));
const drawer = $('#drawer');
const setDrawer = open => { drawer.dataset.open = String(open); $('#drawerBtn').setAttribute('aria-expanded', String(open)); };
$('#drawerBtn').addEventListener('click', () => setDrawer(drawer.dataset.open !== 'true'));
$('#drawerClose').addEventListener('click', () => setDrawer(false));
$('#scrim').addEventListener('click', () => setDrawer(false));
document.addEventListener('keydown', e => { if (e.key === 'Escape') setDrawer(false); });
// view tabs and the rating are demos: one selected at a time
document.querySelectorAll('[role="tablist"]').forEach(l => l.addEventListener('click', e => { const t = e.target.closest('[role="tab"]'); if (t) l.querySelectorAll('[role="tab"]').forEach(x => x.setAttribute('aria-selected', String(x === t))); }));
document.querySelectorAll('.gm-rating').forEach(l => l.addEventListener('click', e => { const t = e.target.closest('[role="radio"]'); if (t) l.querySelectorAll('[role="radio"]').forEach(x => x.setAttribute('aria-checked', String(x === t))); }));
document.querySelectorAll('.gm-chip[aria-pressed]').forEach(c => c.addEventListener('click', () => c.setAttribute('aria-pressed', String(c.getAttribute('aria-pressed') !== 'true'))));

compare();
apply();
matchMedia('(prefers-color-scheme: light)').addEventListener?.('change', apply);
