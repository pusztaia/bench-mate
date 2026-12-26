// The Info page: the list of parts, one part at a time, the three places as a filter, the search in the texts, and the live line of each place.
// Read only, from this server (never directly from the machine). The texts are in info.html: without this script every part is on the page.
const $ = id => document.getElementById(id);
const main = $('main');
const items = [...document.querySelectorAll('.in-item')];
const parts = new Map([...document.querySelectorAll('.in-part')].map(p => [p.dataset.part, p]));
const words = el => el.textContent.toLowerCase().replace(/\s+/g, ' ');
const phone = matchMedia('(max-width:700px)');
const OLD = { privacy: 'data', installation: 'version', knowledge: 'wheel' };   // the addresses of the page before 1.6.27

let show = 'all';        // all | writes | sends: the place that is pressed
let part = 'dashboard';
let cameFromList = false;

const reaches = name => show === 'all' || !!parts.get(name).querySelector(`[data-kind="${show}"]`);
const query = () => $('find').value.trim().toLowerCase();

function draw() {
  const q = query();
  const found = items.filter(a => {
    const p = parts.get(a.dataset.to);
    a.hidden = !(reaches(a.dataset.to) && (!q || words(a.querySelector('b')).includes(q) || words(p).includes(q)));
    return !a.hidden;
  }).map(a => a.dataset.to);
  document.querySelectorAll('.in-group').forEach(g => { g.hidden = !g.querySelector('.in-item:not([hidden])'); });
  if (found.length && !found.includes(part)) part = found[0];
  main.dataset.show = show;
  document.querySelectorAll('.in-place').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.show === show)));
  items.forEach(a => { if (a.dataset.to === part) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
  $('found').hidden = show === 'all' && !q;
  $('foundSay').textContent = `${found.length} ${found.length === 1 ? 'part' : 'parts'} ${q ? 'found' : show === 'writes' ? 'that write to the GaggiMate' : 'that send something out'}`;
  $('none').hidden = found.length > 0;
  $('noneWord').textContent = $('find').value.trim();
  parts.forEach((p, name) => { p.hidden = !found.length || name !== part; });
  narrow(parts.get(part), found.length ? q : '');
}

/** Of the open part only the rows with the searched word stay, with the word marked; a word that is only in its name or first sentence leaves it whole. */
function narrow(p, q) {
  const rows = [...p.querySelectorAll('.in-row')];
  const hit = q ? rows.filter(r => words(r).includes(q)) : [];
  rows.forEach(r => { r.hidden = hit.length > 0 && !hit.includes(r); });
  p.querySelectorAll('.in-sec').forEach(s => { s.hidden = !s.querySelector('.in-row:not([hidden])'); });
  p.querySelectorAll('details').forEach(d => {
    if (q && words(d).includes(q)) { if (!d.open) { d.open = true; d.dataset.found = ''; } }
    else if ('found' in d.dataset) { d.open = false; delete d.dataset.found; }
  });
  $('showAll').hidden = !hit.length || hit.length === rows.length;
  $('showAll').textContent = `Show all of ${p.querySelector('h2').textContent}`;
  if (!globalThis.CSS?.highlights) return;   // an older browser: the rows are still narrowed, only the word is not marked
  const ranges = [];
  if (q) {
    const walk = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const t = n.nodeValue.toLowerCase();
      for (let i = t.indexOf(q); i >= 0; i = t.indexOf(q, i + q.length)) {
        const r = new Range(); r.setStart(n, i); r.setEnd(n, i + q.length); ranges.push(r);
      }
    }
  }
  CSS.highlights.set('info-find', new Highlight(...ranges));
}

function clear() { $('find').value = ''; show = 'all'; draw(); }

/** The address names the part (#beans), so a link, a bookmark and the browser's Back open it. */
function openAddress() {
  const name = decodeURIComponent(location.hash.slice(1));
  const wanted = OLD[name] ?? name;
  if (name === 'writes') { show = 'writes'; main.dataset.view = 'list'; draw(); return; }
  if (!parts.has(wanted)) { main.dataset.view = 'list'; draw(); return; }
  part = wanted;
  if (items.find(a => a.dataset.to === part).hidden || !reaches(part)) { $('find').value = ''; show = 'all'; }
  main.dataset.view = 'part';
  draw();
  const p = parts.get(part);
  if (phone.matches) { scrollTo(0, 0); p.querySelector('h2').focus({ preventScroll: true }); }
  else if (p.getBoundingClientRect().top < 0) p.scrollIntoView({ block: 'start' });
}

document.querySelector('.in-side').addEventListener('click', e => {
  const a = e.target.closest('.in-item');
  if (!a) return;
  cameFromList = true;
  if (location.hash === a.hash) { e.preventDefault(); openAddress(); }   // the same part again: the address does not change
});
addEventListener('hashchange', openAddress);
$('back').addEventListener('click', () => {
  const from = items.find(a => a.dataset.to === part);
  if (cameFromList && location.hash) history.back();
  else history.replaceState(null, '', location.pathname);
  cameFromList = false;
  main.dataset.view = 'list';
  from.focus({ preventScroll: true });
  from.scrollIntoView({ block: 'center' });
});
document.querySelector('.in-flow').addEventListener('click', e => {
  const b = e.target.closest('.in-place');
  if (!b) return;
  show = b.dataset.show === show ? 'all' : b.dataset.show;
  draw();
  if (phone.matches && show !== 'all') document.querySelector('.in-side').scrollIntoView({ block: 'start' });
});
$('find').addEventListener('input', draw);
$('clear').addEventListener('click', () => { clear(); $('find').focus({ preventScroll: true }); });
$('showAll').addEventListener('click', () => { $('find').value = ''; draw(); parts.get(part).querySelector('h2').focus(); });
for (const kind of ['writes', 'sends']) {
  const n = [...parts.values()].filter(p => p.querySelector(`[data-kind="${kind}"]`)).length;
  $(kind === 'writes' ? 'nWrites' : 'nSends').textContent = `${n} parts ${kind === 'writes' ? 'write to it' : 'send something'}`;
}
openAddress();

// ---- the live lines ----
const json = path => fetch(path, { cache: 'no-store' }).then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))));
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const say = (id, text, bad = false) => { $(id).textContent = text; $(id).classList.toggle('bad', bad); };

async function live() {
  let st;
  try { st = await json('/api/status'); } catch {
    say('fHere', 'This server does not answer', true); say('fMachine', 'Not known'); say('fOut', 'Not known');
    return;
  }
  say('fVersion', `Version ${st.version}`);
  $('aboutVersion').textContent = `BenchMate ${st.version}`;
  $('fServer').textContent = `${st.image ? 'BenchMate runs from its container image.' : 'BenchMate was started by hand (python server.py).'} ${st.gaggimate_host ? `The GaggiMate is looked for at ${st.gaggimate_host}.` : 'The address of the GaggiMate is not set yet.'}`;
  json('/api/machine/state').then(m => {
    if (m.reachable) say('fMachine', m.mode_label ? `Connected, in ${m.mode_label} mode` : 'Connected');
    else say('fMachine', st.gaggimate_host ? `Does not answer at ${st.gaggimate_host}` : 'Its address is not set', true);
  }).catch(() => say('fMachine', 'Not known'));

  const [shots, profiles, beans] = (await Promise.allSettled(['/api/shots', '/api/profiles', '/api/beans'].map(json))).map(r => (r.status === 'fulfilled' ? r.value : null));
  const live = shots?.filter(r => !r.deleted), coffees = beans?.filter(b => b.enabled !== false);
  const have = [live?.length && plural(live.length, 'shot'), coffees?.length && plural(coffees.length, 'coffee')].filter(Boolean);
  if (have.length) $('say').textContent = `${have.join(' and ')}, all on this server`;
  const newest = live?.at(-1), day = newest?.timestamp_iso_utc && new Date(newest.timestamp_iso_utc).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const lines = [profiles && `${plural(profiles.length, 'machine profile')} kept`, live && (newest ? `newest shot #${globalThis.gmShotNo?.(newest.id) ?? newest.id}${day ? ` of ${day}` : ''}` : 'no shots yet')].filter(Boolean);
  say('fHere', lines.join(', ') || 'Its data cannot be read', !lines.length);
}
function outside() {
  const bot = json('/api/telegram').then(t => (t.disabled_by_env || (t.configured && !t.on) ? 'Telegram bot off' : !t.configured ? 'Telegram bot not set up'
    : t.state === 'ok' ? 'Telegram bot on' : t.state === 'error' ? 'Telegram bot cannot connect' : 'Telegram bot connecting')).catch(() => null);
  const ai = json('/api/ai').then(a => (a.providers.some(p => p.ready && p.on) ? 'AI set up' : 'no AI set up')).catch(() => null);
  Promise.all([bot, ai]).then(l => say('fOut', l.filter(Boolean).join(', ') || 'Not known'));
}
live();
outside();
