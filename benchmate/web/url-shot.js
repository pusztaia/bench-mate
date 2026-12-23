// @ts-check
// The shot a link names (?shot=<id>, the Telegram bot's "Open in BenchMate"): a whole number >= 0, else null.
// A classic script (the Viewer's main script is one): sets globalThis.GaggiMateUrlShot.
(function (root) {
  function shotFromSearch(search) {
    const raw = new URLSearchParams(search || '').get('shot');
    if (raw === null || !/^\d{1,6}$/.test(raw)) return null;
    return Number(raw);
  }
  root.GaggiMateUrlShot = { shotFromSearch };
})(globalThis);
