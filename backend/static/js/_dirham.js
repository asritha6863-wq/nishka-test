// Global Dirham symbol helpers for the admin portal.
// The glyph is the ONE official UAE Dirham sign (static/img/dirham_official.png → dirham.png).
// Sizing rule (pt.351): the sign is a touch taller than the digits beside it (0.78em — pt.488, never reads smaller) and sits on the baseline.
// Usage:
//   aed(1234.56)              -> '<img ...> 1,234.56'  (returns HTML string for innerHTML)
//   aedTxt(1234.56)           -> 'AED 1,234.56'        (plain text for Alerts / titles)
//   aedHTML(1234.56)          -> '<img ...> 1,234.56'
//   aedRaw('54.0K')           -> '<img ...> 54.0K'     (pre-formatted value)
//   dirhamIcon()              -> '<img ...>'           (glyph only — legends / headers)

(function () {
  // Resolve the image URL via the portal assets route
  const ICON_URL = '/api/portal-assets/img/dirham.png';
  // height = digit height of the surrounding font; width keeps the glyph's true 1.153 aspect; currentColor mask → follows the text colour
  const STYLE = `display:inline-block;height:.78em;width:.9em;vertical-align:baseline;background-color:currentColor;-webkit-mask:url(${ICON_URL}) center/contain no-repeat;mask:url(${ICON_URL}) center/contain no-repeat;`;

  function fmt(n, decimals) {
    if (n === null || n === undefined || isNaN(n)) return '0.00';
    if (decimals === undefined) decimals = 2;
    return Number(n).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  }

  function icon(gap) {
    return `<span class="dirham-glyph" role="img" aria-label="AED" style="${STYLE}${gap ? 'margin-right:.18em;' : ''}"></span>`;
  }

  // `h` (legacy pixel height) is accepted but ignored — the glyph always follows the text size.
  function aedHTML(n, h, decimals) { return `${icon(true)}${fmt(n, decimals)}`; }
  function aed(n, decimals) { return aedHTML(n, undefined, decimals); }
  function aedTxt(n, decimals) { return `AED ${fmt(n, decimals)}`; }
  function aedRaw(formattedStr) { return `${icon(true)}${formattedStr}`; }
  function dirhamIcon() { return icon(false); }

  // Promise-based confirm that renders HTML (so `aed()` glyphs show) — window.confirm is text-only.
  // confirmHTML('<b>Pay?</b> ' + aed(1234.5), { title, okLabel, cancelLabel }) -> Promise<boolean>
  function confirmHTML(html, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var wrap = document.createElement('div');
      wrap.setAttribute('data-testid', 'confirm-modal');
      wrap.style.cssText = 'position:fixed;inset:0;z-index:99999;background:rgba(17,24,39,.55);display:flex;align-items:center;justify-content:center;padding:20px';
      wrap.innerHTML = '<div role="dialog" aria-modal="true" style="width:100%;max-width:440px;background:#fff;border-radius:14px;padding:22px;box-shadow:0 20px 50px rgba(0,0,0,.25);font-family:inherit">'
        + (opts.title ? '<div data-testid="confirm-modal-title" style="font-size:17px;font-weight:800;color:#36121B;margin-bottom:10px">' + opts.title + '</div>' : '')
        + '<div data-testid="confirm-modal-body" style="font-size:14px;color:#374151;line-height:1.5">' + html + '</div>'
        + '<div style="display:flex;justify-content:flex-end;gap:10px;margin-top:18px">'
        + '<button type="button" data-testid="confirm-modal-cancel" style="padding:9px 16px;border:none;border-radius:8px;background:#F3F4F6;color:#111827;font-weight:600;font-size:13px;cursor:pointer;min-width:100px">' + (opts.cancelLabel || 'Cancel') + '</button>'
        + '<button type="button" data-testid="confirm-modal-ok" style="padding:9px 16px;border:none;border-radius:8px;background:#92400E;color:#fff;font-weight:700;font-size:13px;cursor:pointer;min-width:100px">' + (opts.okLabel || 'OK') + '</button>'
        + '</div></div>';
      function done(v) { document.removeEventListener('keydown', onKey); wrap.remove(); resolve(v); }
      function onKey(e) { if (e.key === 'Escape') done(false); else if (e.key === 'Enter') done(true); }
      wrap.querySelector('[data-testid="confirm-modal-cancel"]').onclick = function () { done(false); };
      wrap.querySelector('[data-testid="confirm-modal-ok"]').onclick = function () { done(true); };
      wrap.addEventListener('click', function (e) { if (e.target === wrap) done(false); });
      document.addEventListener('keydown', onKey);
      document.body.appendChild(wrap);
      wrap.querySelector('[data-testid="confirm-modal-ok"]').focus();
    });
  }

  // Expose globally
  window.aed = aed;
  window.aedHTML = aedHTML;
  window.aedTxt = aedTxt;
  window.aedRaw = aedRaw;
  window.dirhamIcon = dirhamIcon;
  window.confirmHTML = confirmHTML;
  window.DIRHAM_ICON_URL = ICON_URL;
})();
