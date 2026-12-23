"""Developer script (not a test: run_all.py skips it): a report for the touch screens (1.5, phase 9). Every page on a phone (440x956) and an iPad (820x1180), light and dark, against a temporary
copy of the app with the owner's coffees, milk and gear from data_real/ (copies; the originals are only read) when it is there, else the sample data (capture_pages.py's Rig).
It changes nothing and fails nothing: it lists what it finds.

    python tests/audit_touch.py            # the report on the screen

Finds: horizontal overflow of the page; visible controls smaller than 44 px on the short side (links in running text excepted); text under 12 px; controls that overlap another control; console errors."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

REAL = Path(__file__).resolve().parents[1] / 'data_real'
DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True)]
PAGES = [p for p in c.PAGES]
JS = r'''
() => {
  const out = {small: [], tiny: [], overlap: []};
  const vis = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && el.getClientRects().length; };
  const sel = 'button, a[href], input:not([type=hidden]), select, textarea, summary, [role=button], [role=tab]';
  const els = [...document.querySelectorAll(sel)].filter(el => vis(el) && !el.closest('svg'));   // (the wheel's wedges and the map's countries are artwork: the lists beside them are the touch way in)
  const name = el => (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '') + ' "' + (el.innerText || el.getAttribute('aria-label') || el.title || el.value || '').trim().slice(0, 24) + '"';
  for (const el of els) {
    const r = el.getBoundingClientRect();
    if (el.tagName === 'A' && el.closest('p, li, .hint, .footer, .var-credit, .lex-credit, dd, .note')) continue;   // a link inside running text
    if (el.type === 'checkbox' || el.type === 'radio') { const l = el.closest('label'); if (l && l.getBoundingClientRect().height >= 43.5) continue; }
    if (Math.min(r.width, r.height) < 43.5) out.small.push(name(el) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  while (walker.nextNode()) {
    const n = walker.currentNode; if (!n.nodeValue.trim()) continue;
    const el = n.parentElement; if (!el || seen.has(el) || !vis(el) || el.closest('svg, script, style')) continue;
    seen.add(el);
    const fs = parseFloat(getComputedStyle(el).fontSize);
    if (fs < 11.5) out.tiny.push(name(el) + ' ' + fs + 'px');
  }
  for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
    const a = els[i], b = els[j]; if (a.contains(b) || b.contains(a)) continue;
    const r = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    const w = Math.min(r.right, q.right) - Math.max(r.left, q.left), h = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
    if (w > 4 && h > 4) out.overlap.push(name(a) + ' x ' + name(b));
  }
  out.overflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  return out;
}
'''

with c.Rig() as rig, sync_playwright() as p:
    if REAL.is_dir():
        d = rig.copy / 'data'
        for name in ('beans', 'milk', 'milk-log.json', 'milk-logos.json', 'milk-settings.json', 'equipment.json'):
            src = REAL / name
            if src.is_dir():
                shutil.copytree(src, d / name, dirs_exist_ok=True)
            elif src.exists():
                shutil.copy(src, d / name)
    browser = p.chromium.launch()
    report = {}
    for theme in ('light', 'dark'):
        for dev, w, h, touch in DEVICES:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=True, has_touch=True)
            ctx.add_init_script(c.theme_script(theme))
            for page in PAGES:
                pg = ctx.new_page()
                errors = []
                pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
                pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                url = rig.url(page) + ('?shot=257' if page == 'shot-viewer' else '')
                try:
                    pg.goto(url)
                    pg.wait_for_timeout(2500)
                    r = pg.evaluate(JS)
                except Exception as e:  # noqa: BLE001
                    r = {'small': [], 'tiny': [], 'overlap': [], 'overflow': -1, 'error': str(e)[:80]}
                for kind in ('small', 'tiny', 'overlap'):
                    for item in r[kind]:
                        report.setdefault((page, dev, kind, item), set()).add(theme)
                if r['overflow'] > 1:
                    report.setdefault((page, dev, 'overflow', f'{r["overflow"]} px'), set()).add(theme)
                for e in errors:
                    report.setdefault((page, dev, 'console', e[:90]), set()).add(theme)
                pg.close()
            ctx.close()
    browser.close()
rows = sorted(report.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3]))
print(json.dumps([{'page': k[0], 'device': k[1], 'kind': k[2], 'what': k[3], 'themes': sorted(v)} for k, v in rows], ensure_ascii=True, indent=0))
