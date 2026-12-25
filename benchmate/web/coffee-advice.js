// @ts-check
// Coffee advice panel (Inventory -> Beans): what to look for next and which products to buy, from the owner's ratings.
// The pure helpers are tested in tests/run-tests.mjs; mount() draws the folded panel and talks to /api/coffee-advice.
// No colours of its own: the page's --gm-* tokens.

import { esc } from './util.js';
const MIN_RATED = 3;
const mark = v => Number.isInteger(v) && v >= 1 && v <= 10;

export const ratedCount = beans => (beans || []).filter(b => mark(b.my_rating)).length;

/** The same string the server keeps in last.ratings_key (backend/coffee_advice.py ratings_key). */
export function ratingsKey(beans) {
  const rows = (beans || []).filter(b => mark(b.my_rating)).map(b => {
    const asp = Object.fromEntries(Object.entries(b.my_aspects || {}).filter(([, v]) => mark(v)).sort(([a], [z]) => (a < z ? -1 : a > z ? 1 : 0)));
    return [b.id || b.name, b.my_rating, asp];
  }).sort((a, z) => (String(a[0]) < String(z[0]) ? -1 : String(a[0]) > String(z[0]) ? 1 : 0));
  return JSON.stringify(rows);
}

export const isOutdated = (last, beans) => !!last && last.ratings_key !== ratingsKey(beans);

/** The roasters of the owner's coffees that are not on the list yet (one-tap suggestions). */
export function suggestedRoasters(beans, roasters) {
  const have = new Set((roasters || []).map(r => r.name.toLowerCase()));
  const out = [], seen = new Set();
  for (const b of beans || []) {
    const n = (b.roaster || '').trim();
    if (n && !have.has(n.toLowerCase()) && !seen.has(n.toLowerCase())) { seen.add(n.toLowerCase()); out.push({ name: n, url: '' }); }
  }
  return out;
}

/** What goes out, said before the first press. */
export function sendsLine(roasters) {
  const names = (roasters || []).map(r => r.name);
  return `Sends to the AI of Settings → AI (Gemini with Google Search, or Groq / OmniRoute): the properties of your coffees (origin, process, roast, notes, the roaster's own score), your ratings and taste marks${names.length ? `, and the roasters you listed (${names.join(', ')}) with their websites` : ''}. Not sent: price, pack size, bags, usage, shots, anything about your machine. Only when you press the button.`;
}

/** The mark under a product whose link is not known to be on the roaster's own website (server: site 'ok' | 'other' | 'unchecked'). */
export function siteNote(p) {
  if (p?.site === 'other') return "not on the roaster's website";
  if (p?.site === 'unchecked') return "link not checked: add the roaster's website above";
  return '';
}

const SEARCH_FIELDS = [['countries', 'Country'], ['regions', 'Region'], ['processes', 'Process'], ['fermentations', 'Fermentation'],
  ['varieties', 'Variety'], ['roasts', 'Roast'], ['altitude', 'Altitude'], ['notes', 'Flavour notes'], ['avoid', 'Avoid']];
/** What to type into a roaster's search, as labelled rows in a fixed order (only the filled ones). */
export function searchRows(sf) {
  const o = sf && typeof sf === 'object' ? sf : {};
  return SEARCH_FIELDS.map(([key, label]) => ({ key, label, values: [].concat(o[key] ?? []).filter(v => typeof v === 'string' && v), avoid: key === 'avoid' }))
    .filter(r => r.values.length);
}

const SERVICES = { gemini: 'Gemini', groq: 'Groq', omniroute: 'OmniRoute' };
/** Why there are no products: no roaster listed, or the answering service cannot search the web (only Gemini can). */
export function productsNote(rec) {
  if (rec?.answer?.products?.length) return '';
  if (rec?.roasters_listed === false) return 'List a roaster above to get products.';
  if (rec?.roasters_listed === true && rec.searched === false) return `Products need Gemini with its web search; this answer came from ${SERVICES[rec.service] || 'another service'}.`;
  return '';
}

const section = (title, items) => items?.length
  ? `<h4>${esc(title)}</h4><ul class="ca-list">${items.map(i => `<li><b>${esc(i.trait)}</b>${i.why ? ` <span>${esc(i.why)}</span>` : ''}</li>`).join('')}</ul>` : '';

function answerHtml(rec, outdated) {
  const a = rec.answer || {};
  const when = rec.created_at ? new Date(rec.created_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return `<div class="ca-answer">
    ${a.headline ? `<div class="ca-headline">${esc(a.headline)}</div>` : ''}${a.summary ? `<p>${esc(a.summary)}</p>` : ''}
    ${searchRows(a.search_for).length ? `<h4>Search for</h4><dl class="ca-search">${searchRows(a.search_for).map(r => `<div class="ca-sr${r.avoid ? ' avoid' : ''}"><dt>${esc(r.label)}</dt><dd>${r.values.map(v => `<span class="ca-chip">${esc(v)}</span>`).join('')}</dd></div>`).join('')}</dl>` : ''}
    ${section('Look for', a.look_for)}${section('Avoid', a.avoid)}
    ${a.products?.length ? `<h4>Products to check</h4><ul class="ca-list">${a.products.map(p => `<li><a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer"><b>${esc(p.name)}</b></a> · ${esc(p.roaster)}${p.why ? ` <span>${esc(p.why)}</span>` : ''}${siteNote(p) ? ` <span class="ca-flag ${p.site}">${esc(siteNote(p))}</span>` : ''}</li>`).join('')}</ul>` : ''}
    ${productsNote(rec) ? `<p class="ca-caveat">${esc(productsNote(rec))}</p>` : ''}
    ${a.caveat ? `<p class="ca-caveat">${esc(a.caveat)}</p>` : ''}
    ${outdated ? '<p class="ca-stale">Your ratings changed since this was written: ask again for an up-to-date answer.</p>' : ''}
    <p class="ca-meta">${esc(rec.model || 'AI')}${when ? ` · ${esc(when)}` : ''}${a.confidence ? ` · ${esc(a.confidence)} confidence` : ''} · a suggestion; stock and prices change, check the roaster's page</p></div>`;
}

export function mount({ host, getBeans, api, aiEnabled }) {
  const st = { roasters: [], last: null, busy: false, error: '', open: false };
  const post = (path, body) => api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

  function draw() {
    const beans = getBeans(), n = ratedCount(beans), can = aiEnabled() && n >= MIN_RATED && !st.busy;
    const why = !aiEnabled() ? 'Not set up: an AI is to be set up in Settings → AI. Nothing is sent without it.'
      : n < MIN_RATED ? `Rate ${MIN_RATED - n} more coffee${MIN_RATED - n === 1 ? '' : 's'} first (${n} rated).` : '';
    const sugg = suggestedRoasters(beans, st.roasters);
    host.innerHTML = `<details class="ca" ${st.open ? 'open' : ''}><summary>Coffee advice <span class="ca-count">${n} rated</span></summary>
      <div class="ca-body">
        ${st.last ? answerHtml(st.last, isOutdated(st.last, beans)) : ''}
        <p class="ca-sends">${esc(sendsLine(st.roasters))}</p>
        <div class="ca-roasters"><h4>Roasters to choose products from</h4>
          ${st.roasters.map((r, i) => `<div class="ca-r"><input data-ri="${i}" data-f="name" value="${esc(r.name)}" aria-label="Roaster name" maxlength="60"><input data-ri="${i}" data-f="url" value="${esc(r.url)}" placeholder="https://…" aria-label="Roaster website"><button type="button" class="btn ghost" data-rdel="${i}" aria-label="Remove ${esc(r.name)}">×</button></div>`).join('')}
          <div class="ca-r"><input id="caNewName" placeholder="Roaster" aria-label="New roaster" maxlength="60"><input id="caNewUrl" placeholder="https://…" aria-label="New roaster website"><button type="button" class="btn" id="caAdd">Add</button></div>
          ${sugg.length ? `<div class="ca-sugg">From your coffees: ${sugg.map((s, i) => `<button type="button" class="filter-chip" data-sugg="${i}">+ ${esc(s.name)}</button>`).join(' ')}</div>` : ''}
        </div>
        <div class="ca-actions"><button type="button" class="btn primary ai-btn" id="caAsk" ${can ? '' : 'disabled'}>${st.busy ? 'Asking AI…' : st.last ? 'Ask again' : 'Suggest'}</button>${why ? `<span class="ca-why">${esc(why)}</span>` : ''}</div>
        ${st.error ? `<p class="ca-error" role="status">${esc(st.error)}</p>` : ''}
      </div></details>`;
    host.querySelector('details').addEventListener('toggle', e => { st.open = e.target.open; });
  }

  async function saveRoasters() {
    try { st.roasters = (await post('/api/coffee-advice/roasters', { roasters: st.roasters })).roasters; st.error = ''; }
    catch (err) { st.error = `Not saved: ${err.message}`; }
    drawUnlessTyping();
  }
  // a redraw replaces the fields: not while one of them has the focus (the name was saved, the URL is being typed)
  function drawUnlessTyping() {
    const a = document.activeElement;
    if (!(a && host.contains(a) && /^(INPUT|TEXTAREA)$/.test(a.tagName))) draw();
  }
  host.addEventListener('change', e => {
    const i = e.target.dataset?.ri;
    if (i == null) return;
    st.roasters[Number(i)] = { ...st.roasters[Number(i)], [e.target.dataset.f]: e.target.value };
    saveRoasters();
  });
  host.addEventListener('click', async e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.id === 'caAdd') {
      const name = host.querySelector('#caNewName').value.trim();
      if (!name) return;
      st.roasters = [...st.roasters, { name, url: host.querySelector('#caNewUrl').value.trim() }];
      await saveRoasters();
    } else if (t.dataset.rdel != null) {
      st.roasters = st.roasters.filter((_, i) => i !== Number(t.dataset.rdel));
      await saveRoasters();
    } else if (t.dataset.sugg != null) {
      st.roasters = [...st.roasters, suggestedRoasters(getBeans(), st.roasters)[Number(t.dataset.sugg)]];
      await saveRoasters();
    } else if (t.id === 'caAsk' && !st.busy) {
      st.busy = true; st.error = ''; draw();
      try { st.last = await post('/api/coffee-advice', {}); }
      catch (err) { st.error = err.message; }
      st.busy = false; draw();
    }
  });
  async function refresh() {
    try { const r = await api('/api/coffee-advice'); st.roasters = r.roasters; st.last = r.last; st.open ||= !!r.last && matchMedia('(min-width:961px)').matches; } catch { /* the panel still works */ }
    draw();
  }
  document.addEventListener('gm-beans-changed', drawUnlessTyping);
  refresh();
  return { refresh };
}
