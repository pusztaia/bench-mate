// @ts-check
// The phase table card in the browser: the Standard / System info switch, the Start-End / Avg / Min-Max switch and the table itself.
// The figures come from phases.js (tested); this file only draws them.
import { phaseTable, VIEWS, AGGREGATIONS } from './phases.js';
import { esc } from '../util.js';


/** els: { view (select), aggregation (button group), table, hint, compact, comfortable, wrap } @param {any} els @param {any} [opts] */
export function createTableView(els, { remembered = k => null, remember = () => {} } = {}) {
  const state = { shot: null, view: remembered('vw-view') || 'standard', aggregation: remembered('vw-agg') || 'startEnd', dense: remembered('vw-dense') ?? false };
  els.view.replaceChildren(...VIEWS.map(v => new Option(v.label, v.key)));
  els.aggregation.innerHTML = AGGREGATIONS.map(a => `<button type="button" data-agg="${a.key}">${esc(a.label)}</button>`).join('');

  function render() {
    els.view.value = state.view;
    for (const b of els.aggregation.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.agg === state.aggregation));
    els.aggregation.hidden = state.view === 'system';          // the flags do not depend on the aggregation
    els.wrap.classList.toggle('dense', state.dense);
    if (!state.shot) { els.table.innerHTML = ''; return; }
    const t = phaseTable(state.shot, { view: state.view, aggregation: state.aggregation });
    els.hint.textContent = t.hint;
    if (!t.rows.length) { els.table.innerHTML = '<tbody><tr><td class="vw-empty">This shot has too few samples for a phase table.</td></tr></tbody>'; return; }
    const row = (r, total) => `<tr${total ? ' class="total"' : ''}><td>${esc(r.number)}</td><th scope="row">${esc(r.name)}${r.badge ? ` <small class="why">via ${esc(r.badge)}</small>` : ''}${r.tag ? ` <small class="tag">${esc(r.tag)}</small>` : ''}</th>`
      + r.cells.map(c => `<td>${esc(c.text)}${c.note ? `<small class="note">${esc(c.note)}</small>` : ''}</td>`).join('') + '</tr>';
    els.table.innerHTML = `<thead><tr>${t.columns.map(c => `<th scope="col">${esc(c.label)}</th>`).join('')}</tr></thead><tbody>${t.rows.map(r => row(r)).join('')}${t.total ? row(t.total, true) : ''}</tbody>`;
  }
  els.view.addEventListener('change', () => { state.view = els.view.value; remember('vw-view', state.view); render(); });
  els.aggregation.addEventListener('click', e => { const b = e.target.closest('[data-agg]'); if (b) { state.aggregation = b.dataset.agg; remember('vw-agg', state.aggregation); render(); } });
  els.compact.addEventListener('click', () => { state.dense = true; remember('vw-dense', true); render(); });
  els.comfortable.addEventListener('click', () => { state.dense = false; remember('vw-dense', false); render(); });
  render();
  return { show(shot) { state.shot = shot; render(); }, state, render };
}
