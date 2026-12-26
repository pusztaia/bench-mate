// @ts-check
// One pictogram per action on every action button, on every page: the icon in front of the label. Buttons that carry their own icon
// (data-icon, or an <svg>/<img> inside) are left alone; buttons that JS draws later or re-labels are picked up by the observer.
// The pictograms are symbols of icons/ui.svg (24 grid, 1.8 round line, the text colour): P lists their names.
(function () {
  var P = ['save', 'close', 'trash', 'edit', 'download', 'history', 'upload', 'send', 'select', 'refresh', 'add', 'rename', 'copy', 'undo', 'reset', 
    'play', 'stop', 'backflush', 'ai', 'translate', 'read', 'picture', 'folder', 'file', 'json', 'health', 'plug', 'log', 'done', 'remove', 'up', 
    'down', 'rate', 'machineSend', 'machineWrite', 'ask'];
  // [pattern on the label, icon]; the first match wins, so the specific ones come first
  var RULES = [
    [/^(update this profile on the gaggimate|send to gaggimate)/i, 'machineSend'],
    [/^(write to gaggimate|save (&|&amp;) write)/i, 'machineWrite'],
    [/^(select|selecting)/i, 'select'],
    [/^(delete|deleting|clear)/i, 'trash'],
    [/^(remove|out of milk|discard|throw)/i, 'remove'],
    [/^(save a copy|cup = bean|copy)/i, 'copy'],
    [/^(save|saving|apply|use |keep|accept|set amount)/i, 'save'],
    [/^(cancel|close|dismiss|no, not now|not now)/i, 'close'],
    [/^undo/i, 'undo'],
    [/^(reset|restore)/i, 'reset'],
    [/^(edit|add details)/i, 'edit'],
    [/^rename/i, 'rename'],
    [/^(\+ ?)?(new|add|create profile)\b/i, 'add'],
    [/^download/i, 'download'],
    [/^(upload|import)/i, 'upload'],
    [/^open folder/i, 'folder'],
    [/^(open (json )?files?|open json|choose a picture|choose file)/i, 'file'],
    [/^(find a picture|picture)/i, 'picture'],
    [/^(raw json|json)/i, 'json'],
    [/^(sync|refresh|reload|retry)/i, 'refresh'],
    [/^(reconnect|connect)/i, 'plug'],
    [/^(check machine health|check health)/i, 'health'],
    [/^(start|brew)/i, 'play'],
    [/^stop/i, 'stop'],
    [/^(run backflush|backflush)/i, 'backflush'],
    [/^mark as done/i, 'done'],
    [/^rate/i, 'rate'],
    [/^(suggest|create profile|generate)/i, 'ai'],
    [/^(ask|asking|explain|coach)/i, 'ask'],
    [/^translate/i, 'translate'],
    [/^(read|re-read)/i, 'read'],
    [/^(send|sending)/i, 'send'],
    [/^(log|shots)$/i, 'log'],
    [/^load/i, 'refresh'],
    [/^open shot$/i, 'log'],
    [/^(open|show|view)/i, 'select']
  ];
  var SYMBOLS = { '✕': ['close', 'Close'], '×': ['close', 'Remove'], '↑': ['up', 'Move up'], '↓': ['down', 'Move down'] };
  var SKIP = '.ai-btn,.iconBtn,.vw-icon,.chip,.star,.nt-star,.drink,.toggle,.tab,[data-noicon],[role=tab],[role=switch]';

  // the style travels with the script, so it is the same on pages that do not load styles.css
  var style = document.createElement('style');
  style.textContent = '.btn.withIco{display:inline-flex;align-items:center;justify-content:center;gap:8px}'
    + '.gm-icon.btn-ico{width:20px;height:20px}'
    + '.btn .machine-ico{flex:none;width:20px;height:20px}'
    + '.btn.iconOnly{padding-left:0;padding-right:0;min-width:42px}';
  document.head.appendChild(style);

  function svg(name) {
    return '<svg class="gm-icon btn-ico" aria-hidden="true"><use href="icons/ui.svg#' + name + '"/></svg>';
  }
  function decorate(btn) {
    if (!btn || !btn.matches || !btn.matches('button.btn, a.btn, button.dx-btn') || btn.matches(SKIP) || btn.querySelector('svg,img')) return;
    var text = btn.textContent.replace(/\s+/g, ' ').trim();
    if (!text || text.length > 48) return;
    var name = btn.dataset.icon, only = false;
    if (SYMBOLS[text]) {
      name = SYMBOLS[text][0]; only = true;
      if (!btn.getAttribute('aria-label')) btn.setAttribute('aria-label', SYMBOLS[text][1]);
    } else if (!name) {
      for (var i = 0; i < RULES.length; i++) if (/** @type {any} */ (RULES[i][0]).test(text)) { name = RULES[i][1]; break; }
    }
    if (!name || P.indexOf(name) < 0) return;
    btn.classList.add('withIco');
    if (only) { btn.classList.add('iconOnly'); btn.innerHTML = svg(name); return; }
    var first = btn.firstChild;
    if (first && first.nodeType === 3) first.nodeValue = first.nodeValue.replace(/^\s*[+↑↓]\s*/, '');
    btn.insertAdjacentHTML('afterbegin', svg(name));
  }
  function sweep(root) {
    if (!root) return;
    if (root.nodeType !== 1) { if (root.parentElement) decorate(root.parentElement.closest('button')); return; }
    if (root.matches('button')) decorate(root);
    var list = root.querySelectorAll('button.btn, a.btn, button.dx-btn');
    for (var i = 0; i < list.length; i++) decorate(list[i]);
  }
  var queued = new Set(), scheduled = false;
  function flush() {
    scheduled = false;
    queued.forEach(function (n) { sweep(n); });
    queued.clear();
  }
  function start() {
    sweep(document.body);
    new MutationObserver(function (list) {
      for (var i = 0; i < list.length; i++) {
        var m = list[i];
        if (m.type === 'characterData') queued.add(m.target);
        else {
          m.addedNodes.forEach(function (n) { queued.add(n); });
          if (m.target.nodeType === 1) queued.add(m.target);
        }
      }
      if (queued.size && !scheduled) { scheduled = true; requestAnimationFrame(flush); }
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  window.gmBtnIcons = { sweep: sweep, names: P };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
