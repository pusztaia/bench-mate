// @ts-check
// The app bar and the area switches of every page, rendered from ONE list (1.5, phase 2b; docs/ux-redesign/06-component-architecture.md §1.3).
// A page carries only <header class="gm-bar" data-area="shots"></header><script src="ui/shell-bar.js"></script>; this classic script fills the header at once
// (no flash: it runs where it stands) and, after parsing, every <nav data-subnav="shots|inventory" data-current="viewer|beans|...">.
// The markup is exactly what the pages used to carry; shell.js adds the behaviour (theme, Settings, lamps) as before.
// Pure parts (gmShell.barHtml / subnavHtml) are tested in Node (tests/run-shell-bar.mjs) by evaluating this file.
(function (root) {
  var DATA = {
 "brand": "<a class=\"gm-brand\" href=\"index.html\" aria-label=\"BenchMate home\"><img class=\"gm-brand-logo\" src=\"icons/icon.svg\" width=\"30\" height=\"30\" alt=\"\"><span class=\"gm-brand-text\"><span class=\"gm-brand-name\">Bench<span>Mate</span></span><span class=\"gm-brand-ver\"></span></span></a>",
 "areas": [
  {
   "id": "dashboard",
   "href": "index.html",
   "label": "Dashboard",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-dashboard\"/></svg>",
   "wide": false
  },
  {
   "id": "shots",
   "href": "shot-viewer.html",
   "label": "Shots",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-shots\"/></svg>",
   "wide": false
  },
  {
   "id": "profiles",
   "href": "generator.html",
   "label": "Profiles",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-profiles\"/></svg>",
   "wide": false
  },
  {
   "id": "inventory",
   "href": "beans.html",
   "label": "Inventory",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-inventory\"/></svg>",
   "wide": false
  },
  {
   "id": "knowledge",
   "href": "knowledge.html",
   "label": "Knowledge",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-library\"/></svg>",
   "wide": false
  },
  {
   "id": "diagnose",
   "href": "diagnose.html",
   "label": "Diagnose",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-diagnose\"/></svg>",
   "wide": false
  },
  {
   "id": "info",
   "href": "info.html",
   "label": "Info",
   "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#area-info\"/></svg>",
   "wide": false
  }
 ],
 "menu": "<button type=\"button\" class=\"gm-icon-btn gm-menu-btn\" aria-label=\"Menu\" aria-expanded=\"false\"><svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#menu\"/></svg></button>",
 "gear": "<button type=\"button\" class=\"gm-menu-settings\"><svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#settings\"/></svg><span>Settings</span></button>",
 "settings": "<button id=\"settingsBtn\" class=\"gm-icon-btn\" type=\"button\" aria-label=\"Settings\" title=\"Settings\"></button>",
 "subs": {
  "shots": {
   "label": "Shots",
   "items": [
    {
     "id": "viewer",
     "href": "shot-viewer.html",
     "label": "Viewer",
     "wide": false
    },
    {
     "id": "analysis",
     "href": "shot-analysis.html",
     "label": "Analysis",
     "wide": true
    },
    {
     "id": "insights",
     "href": "shot-insights.html",
     "label": "Insights",
     "wide": false
    },
    {
     "id": "usage",
     "href": "shot-usage.html",
     "label": "Usage",
     "wide": false
    }
   ]
  },
  "knowledge": {
   "label": "Knowledge",
   "items": [
    {
     "id": "wheel",
     "href": "knowledge.html",
     "label": "Flavour wheel",
     "wide": false
    },
    {
     "id": "water",
     "href": "coffee-water.html",
     "label": "Coffee water",
     "wide": false
    }
   ]
  },
  "inventory": {
   "label": "Inventory",
   "items": [
    {
     "id": "beans",
     "href": "beans.html",
     "label": "Beans",
     "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#bean\"/></svg>",
     "wide": false
    },
    {
     "id": "milk",
     "href": "milk.html",
     "label": "Milk",
     "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#milk\"/></svg>",
     "wide": false
    },
    {
     "id": "gear",
     "href": "gear.html",
     "label": "Gear",
     "svg": "<svg class=\"gm-icon\" aria-hidden=\"true\"><use href=\"icons/ui.svg#gear\"/></svg>",
     "wide": true
    }
   ]
  }
 }
};
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;'); }
  function cur(on) { return on ? ' aria-current="page"' : ''; }
  /* the inner markup of <header class="gm-bar"> for an area: dashboard | shots | profiles | inventory | knowledge | diagnose | info */
  function barHtml(area) {
    var links = DATA.areas.map(function (a) {
      return '<a href="' + a.href + '"' + (a.wide ? ' class="gm-wide-only"' : '') + cur(a.id === area) + '>' + a.svg + '<span>' + a.label + '</span></a>';
    }).join('\n      ');
    return '\n  <div class="gm-bar-inner">\n    ' + DATA.brand + '\n    <nav class="gm-nav" aria-label="Sections">\n      ' + links + '\n      ' + DATA.gear + '\n    </nav>\n    <div class="gm-bar-end">\n      ' + DATA.settings + '\n      ' + DATA.menu + '\n    </div>\n  </div>\n';
  }
  /* the links of a switch inside an area: group shots | knowledge | inventory; `current` is the page's id (viewer, beans, wheel ...) */
  function subnavHtml(group, current) {
    var g = DATA.subs[group];
    if (!g) return '';
    return g.items.map(function (i) {
      return '<a href="' + i.href + '"' + (i.wide ? ' class="gm-wide-only"' : '') + cur(i.id === current) + '>' + (i.svg || '') + i.label + '</a>';
    }).join('\n      ');
  }
  root.gmShell = { areas: DATA.areas.map(function (a) { return a.id; }), barHtml: barHtml, subnavHtml: subnavHtml, subnavLabel: function (g) { return DATA.subs[g] ? DATA.subs[g].label : ''; } };
  var me = root.document && root.document.currentScript;
  var header = me && me.previousElementSibling;
  if (header && header.getAttribute && header.getAttribute('data-area')) {
    header.innerHTML = barHtml(header.getAttribute('data-area'));
    header.insertAdjacentHTML('beforebegin', '<a class="gm-skip" href="#main">Skip to main content</a>');   // keyboard users: past the bar to the page (every page's <main> has id="main")
  }
  /* a phone's menu: the same list of areas, under the button; a tap outside it or Escape closes it */
  function menu(open) {
    var bar = root.document.querySelector('.gm-bar'), btn = bar && bar.querySelector('.gm-menu-btn');
    if (!btn) return;
    if (open) bar.setAttribute('data-menu', 'open'); else bar.removeAttribute('data-menu');
    btn.setAttribute('aria-expanded', String(!!open));
  }
  function onClick(e) {
    var t = e.target;
    if (!t || !t.closest) return;
    if (t.closest('.gm-menu-btn')) return menu(!root.document.querySelector('.gm-bar[data-menu]'));
    if (t.closest('.gm-menu-settings')) { menu(false); root.document.querySelector('.gm-menu-btn').focus(); return root.document.getElementById('settingsBtn').click(); }   // closing Settings gives the focus back to the button
    if (!t.closest('.gm-nav')) menu(false);
  }
  function onKey(e) {
    if (e.key !== 'Escape' || !root.document.querySelector('.gm-bar[data-menu]')) return;
    menu(false); root.document.querySelector('.gm-menu-btn').focus();
  }
  function fill() {
    root.document.querySelectorAll('nav[data-subnav]').forEach(function (n) {
      n.innerHTML = '\n      ' + subnavHtml(n.getAttribute('data-subnav'), n.getAttribute('data-current')) + '\n    ';
    });
  }
  if (root.document) {
    if (root.document.addEventListener) { root.document.addEventListener('click', onClick); root.document.addEventListener('keydown', onKey); }
    if (root.document.readyState === 'loading') root.document.addEventListener('DOMContentLoaded', fill); else fill();
  }
})(typeof window !== 'undefined' ? window : globalThis);
