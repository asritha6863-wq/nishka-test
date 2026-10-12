// Global Dirham symbol helpers for the admin portal.
// The glyph is the ONE official UAE Dirham sign (static/img/dirham_official.png → dirham.png).
// Sizing rule (pt.351): the sign is exactly as tall as the digits beside it (0.72em) and sits on the baseline.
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
  const STYLE = `display:inline-block;height:.72em;width:.83em;vertical-align:baseline;background-color:currentColor;-webkit-mask:url(${ICON_URL}) center/contain no-repeat;mask:url(${ICON_URL}) center/contain no-repeat;`;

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

  // Expose globally
  window.aed = aed;
  window.aedHTML = aedHTML;
  window.aedTxt = aedTxt;
  window.aedRaw = aedRaw;
  window.dirhamIcon = dirhamIcon;
  window.DIRHAM_ICON_URL = ICON_URL;
})();
