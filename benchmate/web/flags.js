// @ts-check
// Flags of the coffee countries (bean_import.COFFEE_COUNTRIES codes), drawn here as small inline SVG for the
// world map's tooltip: stripes, crosses, stars and discs as they are; coats of arms and emblems simplified to
// a plain shape (they are a few pixels at this size). One 3:2 box (30 x 20) for every flag; nothing is fetched.

const W = 30, H = 20;

// A five-pointed star, point up.
function star(cx, cy, r, fill) {
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? r * 0.382 : r;
    pts.push(`${(cx + rr * Math.cos(a)).toFixed(2)},${(cy + rr * Math.sin(a)).toFixed(2)}`);
  }
  return `<polygon points="${pts.join(' ')}" fill="${fill}"/>`;
}
const rect = (x, y, w, h, fill) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}"/>`;
const poly = (pts, fill) => `<polygon points="${pts}" fill="${fill}"/>`;
const circle = (cx, cy, r, fill, extra = '') => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}"${extra}/>`;
// Stripes across (h) or down (v), with relative widths.
function stripes(dir, colors, weights = colors.map(() => 1)) {
  const total = weights.reduce((a, b) => a + b, 0), size = dir === 'h' ? H : W;
  let at = 0;
  return colors.map((c, i) => {
    const len = weights[i] / total * size, out = dir === 'h' ? rect(0, at, W, len, c) : rect(at, 0, len, H, c);
    at += len;
    return out;
  }).join('');
}
const h = (colors, weights) => stripes('h', colors, weights);
const v = (colors, weights) => stripes('v', colors, weights);
// A diagonal band from bottom left to top right, edged (Tanzania, DR Congo).
const band = (edge, inner) => poly('0,20 0,15.5 23,0 30,0 30,4.5 7,20', edge) + poly('0,20 0,17 25.5,0 30,0 30,3 4.5,20', inner);
const saltire = (color, width) => `<path d="M0,0L30,20M30,0L0,20" stroke="${color}" stroke-width="${width}"/>`;

const FLAGS = {
  BO: () => h(['#D52B1E', '#F9E300', '#007934']),
  BR: () => rect(0, 0, W, H, '#009C3B') + poly('3,10 15,2 27,10 15,18', '#FFDF00') + circle(15, 10, 4.6, '#002776')
    + '<path d="M10.6,9.3Q15,7.7 19.5,10.7" fill="none" stroke="#fff" stroke-width=".8"/>',
  BI: () => rect(0, 0, W, H, '#CE1126') + poly('0,0 15,10 0,20', '#1EB53A') + poly('30,0 15,10 30,20', '#1EB53A')
    + saltire('#fff', 3) + circle(15, 10, 4.6, '#fff') + star(15, 8, 1.2, '#CE1126') + star(13.3, 11, 1.2, '#CE1126') + star(16.7, 11, 1.2, '#CE1126'),
  CM: () => v(['#007A5E', '#CE1126', '#FCD116']) + star(15, 10, 3, '#FCD116'),
  CN: () => rect(0, 0, W, H, '#EE1C25') + star(5, 5, 3, '#FFFF00') + star(10, 2, 1, '#FFFF00') + star(12, 4, 1, '#FFFF00')
    + star(12, 7, 1, '#FFFF00') + star(10, 9, 1, '#FFFF00'),
  CO: () => h(['#FCD116', '#003893', '#CE1126'], [2, 1, 1]),
  CR: () => h(['#002B7F', '#fff', '#CE1126', '#fff', '#002B7F'], [1, 1, 2, 1, 1]),
  CU: () => h(['#002A8F', '#fff', '#002A8F', '#fff', '#002A8F']) + poly('0,0 13,10 0,20', '#CF142B') + star(4.5, 10, 2.6, '#fff'),
  CD: () => rect(0, 0, W, H, '#007FFF') + band('#F7D618', '#CE1021') + star(5, 5, 3, '#F7D618'),
  DO: () => rect(0, 0, W, H, '#fff') + rect(0, 0, 13.5, 8.5, '#002D62') + rect(16.5, 0, 13.5, 8.5, '#CE1126')
    + rect(0, 11.5, 13.5, 8.5, '#CE1126') + rect(16.5, 11.5, 13.5, 8.5, '#002D62') + circle(15, 10, 1.1, '#2E7D32'),
  EC: () => h(['#FFD100', '#0072CE', '#EF3340'], [2, 1, 1]) + circle(15, 9.5, 2.6, '#6F9BD1', ' stroke="#8A6D3B" stroke-width=".6"'),
  SV: () => h(['#0F47AF', '#fff', '#0F47AF']) + circle(15, 10, 1.9, 'none', ' stroke="#C8A400" stroke-width=".6"') + poly('13.8,10.9 15,8.8 16.2,10.9', '#2E8B57'),
  ET: () => h(['#078930', '#FCDD09', '#DA121A']) + circle(15, 10, 5, '#0F47AF') + star(15, 10.3, 3.6, '#FCDD09'),
  GT: () => v(['#4997D0', '#fff', '#4997D0']) + circle(15, 10, 2.6, 'none', ' stroke="#3A7D44" stroke-width=".8"'),
  HT: () => h(['#00209F', '#D21034']) + rect(11, 6.5, 8, 7, '#fff') + rect(14.5, 8, 1, 4, '#3A7D44'),
  HN: () => h(['#00BCE4', '#fff', '#00BCE4']) + [[15, 10], [11.5, 8.4], [11.5, 11.6], [18.5, 8.4], [18.5, 11.6]].map(([x, y]) => star(x, y, 0.95, '#00BCE4')).join(''),
  IN: () => h(['#FF9933', '#fff', '#138808']) + circle(15, 10, 2.5, 'none', ' stroke="#000080" stroke-width=".6"') + circle(15, 10, 0.6, '#000080'),
  ID: () => h(['#CE1126', '#fff']),
  JM: () => rect(0, 0, W, H, '#009B3A') + poly('0,0 15,10 0,20', '#000') + poly('30,0 15,10 30,20', '#000') + saltire('#FED100', 3),
  KE: () => h(['#000', '#fff', '#BB0000', '#fff', '#006600'], [6, 1, 6, 1, 6]) + '<ellipse cx="15" cy="10" rx="2.8" ry="6.5" fill="#BB0000" stroke="#000" stroke-width=".7"/>'
    + rect(14.6, 4.5, 0.8, 11, '#fff'),
  LA: () => h(['#CE1126', '#002868', '#CE1126'], [1, 2, 1]) + circle(15, 10, 4, '#fff'),
  MW: () => h(['#000', '#CE1126', '#339E35']) + '<path d="M10.5,6.67A4.5,4.5 0 0 1 19.5,6.67Z" fill="#CE1126"/>',
  MX: () => v(['#006847', '#fff', '#CE1126']) + circle(15, 10, 2.3, '#8C5A2B'),
  MM: () => h(['#FECB00', '#34B233', '#EA2839']) + star(15, 10.8, 7, '#fff'),
  NP: () => '<polygon points="1.5,1 19,10.3 7.5,10.3 19,19 1.5,19" fill="#DC143C" stroke="#003893" stroke-width="1.2" stroke-linejoin="round"/>'
    + circle(6, 7.2, 1.6, '#fff') + star(6, 14.5, 2, '#fff'),
  NI: () => h(['#0067C6', '#fff', '#0067C6']) + '<polygon points="13.6,11.3 15,8.7 16.4,11.3" fill="none" stroke="#3A7D44" stroke-width=".6"/>',
  PA: () => rect(0, 0, W, H, '#fff') + rect(15, 0, 15, 10, '#DA121A') + rect(0, 10, 15, 10, '#072357') + star(7.5, 5, 2.4, '#072357') + star(22.5, 15, 2.4, '#DA121A'),
  PG: () => poly('0,0 30,0 30,20', '#CE1126') + poly('0,0 30,20 0,20', '#000') + '<ellipse cx="21" cy="6" rx="3.2" ry="1.6" fill="#FCD116"/>'
    + [[6, 9], [4, 13], [8.5, 13], [6, 17], [7, 15]].map(([x, y], i) => star(x, y, i === 4 ? 0.6 : 1.1, '#fff')).join(''),
  PE: () => v(['#D91023', '#fff', '#D91023']),
  PH: () => h(['#0038A8', '#CE1126']) + poly('0,0 17.3,10 0,20', '#fff') + circle(5.5, 10, 2.2, '#FCD116')
    + star(1.8, 2.4, 0.9, '#FCD116') + star(1.8, 17.6, 0.9, '#FCD116') + star(14.2, 10, 0.9, '#FCD116'),
  RW: () => h(['#00A1DE', '#FAD201', '#20603D'], [2, 1, 1]) + circle(24, 4.8, 2.6, '#E5BE01'),
  TW: () => rect(0, 0, W, H, '#FE0000') + rect(0, 0, 15, 10, '#000095') + circle(7.5, 5, 3, '#fff') + circle(7.5, 5, 2.1, '#000095') + circle(7.5, 5, 1.7, '#fff'),
  TZ: () => poly('0,0 30,0 0,20', '#1EB53A') + poly('30,0 30,20 0,20', '#00A3DD') + band('#FCD116', '#000'),
  TH: () => h(['#A51931', '#fff', '#2D2A4A', '#fff', '#A51931'], [1, 1, 2, 1, 1]),
  TL: () => rect(0, 0, W, H, '#DC241F') + poly('0,0 15,10 0,20', '#FFC72C') + poly('0,0 10,10 0,20', '#000') + star(3.6, 10, 2.2, '#fff'),
  UG: () => h(['#000', '#FCDC04', '#D90000', '#000', '#FCDC04', '#D90000']) + circle(15, 10, 3.6, '#fff') + circle(15, 10, 1.2, '#9E9E9E'),
  US: () => h(['#B22234', '#fff', '#B22234', '#fff', '#B22234', '#fff', '#B22234', '#fff', '#B22234', '#fff', '#B22234', '#fff', '#B22234'])
    + rect(0, 0, 12, 10.8, '#3C3B6E') + [1.8, 4.3, 6.8, 9.3].flatMap(y => [2, 4.7, 7.4, 10.1].map(x => circle(x, y + (x === 4.7 || x === 10.1 ? 0.6 : 0), 0.55, '#fff'))).join(''),
  VE: () => h(['#FFCC00', '#00247D', '#CF142B']) + Array.from({ length: 8 }, (_, i) => {  // eight stars in an arc
    const a = Math.PI * (1.15 + i * 0.7 / 7);
    return star(15 + 6.5 * Math.cos(a), 15.6 + 6.5 * Math.sin(a), 0.8, '#fff');
  }).join(''),
  VN: () => rect(0, 0, W, H, '#DA251D') + star(15, 10.6, 6, '#FFFF00'),
  YE: () => h(['#CE1126', '#fff', '#000']),
  ZM: () => rect(0, 0, W, H, '#198A00') + rect(19, 8, 3.67, 12, '#DE2010') + rect(22.67, 8, 3.67, 12, '#000') + rect(26.33, 8, 3.67, 12, '#EF7D00')
    + '<ellipse cx="25" cy="4" rx="2.6" ry="1.3" fill="#EF7D00"/>',
  ZW: () => h(['#319208', '#FFD200', '#DE2010', '#000', '#DE2010', '#FFD200', '#319208'])
    + '<polygon points="0,0 11,10 0,20" fill="#fff" stroke="#000" stroke-width=".8"/>' + star(4, 10, 2.4, '#DE2010'),
};

export const FLAG_CODES = Object.keys(FLAGS);

// The flag of an ISO alpha-2 code as an inline SVG string ('' for a country without one here).
export function flagSvg(code, width = 24) {
  const draw = FLAGS[String(code || '').toUpperCase()];
  if (!draw) return '';
  return `<svg class="wm-flag" viewBox="0 0 ${W} ${H}" width="${width}" height="${(width * H / W).toFixed(1)}" aria-hidden="true">${draw()}</svg>`;
}
