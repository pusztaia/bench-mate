// @ts-check
// The card of one wheel node (the Beans wheel dialog and the Library page): its name in both languages, where it sits on the wheel, the words roasters write that land on it,
// and what is inside it. Pure: it returns a string. Everything comes from flavor-data.js (the SCA wheel's hierarchy, the Hungarian names, the aliases); nothing is fetched.
import { esc } from './util.js';

const LEVEL = { en: ['Category', 'Group', 'Note'], hu: ['Kategória', 'Csoport', 'Íz'] };
const T = {
  en: { none: 'Pick a part of the wheel.', also: 'Also written as', inside: 'Inside it' },
  hu: { none: 'Válassz egy részt a kerékről.', also: 'Így is írják', inside: 'Benne' },
};

/** @param {{ node: any, path?: string, lang?: 'en' | 'hu', tone?: string }} o */
export function cardHtml({ node, path = '', lang = 'en', tone = '' }) {
  const hu = lang === 'hu', t = T[hu ? 'hu' : 'en'];
  if (!node) return `<p class="hint">${esc(t.none)}</p>`;
  const main = (hu && node.nameHu) || node.name, sub = hu ? (node.nameHu ? node.name : '') : node.nameHu;
  const swatch = /^--gm-(flavor|fn)-\d{1,3}$/.test(tone) ? `<span class="fc-swatch" style="--c:var(${tone})" aria-hidden="true"></span>` : '';
  const aliases = (node.aliases || []).map(a => `<span class="fc-alias">${esc(a)}</span>`).join('');
  const kids = (node.children || []).map(k => `<li><button type="button" class="fc-kid" data-focus="${esc(k.id)}">${esc((hu && k.nameHu) || k.name)}</button></li>`).join('');
  return `<div class="fc-head">${swatch}<div><h4 class="fc-name">${esc(main)}</h4>${sub ? `<p class="fc-sub">${esc(sub)}</p>` : ''}</div></div>`
    + (path && path !== main ? `<p class="fc-path">${esc(path)}</p>` : '')
    + `<div class="fc-badges"><span class="fc-badge cat">${esc(LEVEL[hu ? 'hu' : 'en'][node.level - 1] || '')}</span></div>`
    + (aliases ? `<h5 class="fc-title">${esc(t.also)}</h5><p class="fc-aliases">${aliases}</p>` : '')
    + (kids ? `<h5 class="fc-title">${esc(t.inside)}</h5><ul class="fc-kids">${kids}</ul>` : '');
}
