// Global Dirham symbol helpers for the admin portal.
// Usage:
//   aed(1234.56)              -> '<img ...> 1,234.56'  (returns HTML string for innerHTML)
//   aedTxt(1234.56)           -> 'AED 1,234.56'        (plain text for Alerts / titles)
//   aedHTML(1234.56, 14)       -> '<img ...> 1,234.56' (custom icon height)

(function () {
  // Resolve the image URL via the portal assets route
  const ICON_URL = '/api/portal-assets/img/dirham.png';

  function fmt(n, decimals) {
    if (n === null || n === undefined || isNaN(n)) return '0.00';
    if (decimals === undefined) decimals = 2;
    return Number(n).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  }

  function aedHTML(n, h, decimals) {
    if (!h) h = 12;
    const w = Math.round(h * 1.15);
    return `<img src="${ICON_URL}" alt="AED" style="height:${h}px;width:${w}px;vertical-align:-2px;margin-right:2px;">${fmt(n, decimals)}`;
  }

  function aed(n, decimals) { return aedHTML(n, 12, decimals); }
  function aedTxt(n, decimals) { return `AED ${fmt(n, decimals)}`; }

  // For formatted values already as strings like "54.0K", wrap with icon only
  function aedRaw(formattedStr, h) {
    if (!h) h = 12;
    const w = Math.round(h * 1.15);
    return `<img src="${ICON_URL}" alt="AED" style="height:${h}px;width:${w}px;vertical-align:-2px;margin-right:2px;">${formattedStr}`;
  }

  // Inline icon only (no amount) — useful for legends/headers
  function dirhamIcon(h) {
    if (!h) h = 14;
    const w = Math.round(h * 1.15);
    return `<img src="${ICON_URL}" alt="AED" style="height:${h}px;width:${w}px;vertical-align:-2px;">`;
  }

  // Expose globally
  window.aed = aed;
  window.aedHTML = aedHTML;
  window.aedTxt = aedTxt;
  window.aedRaw = aedRaw;
  window.dirhamIcon = dirhamIcon;
  window.DIRHAM_ICON_URL = ICON_URL;
})();
