// pt.550 — the day's gold rates (24K / 22K / 18K / 14K, AED per gram) on the Sales Analysis upload.
// After every sales upload the box opens until today's rates are saved (Skip is allowed — it comes back on the next upload).
// A banner on the Sales Analysis page shows today's status. On Monday the first save sends the stock report to management.
(function () {
  const K = ['24', '22', '18', '14'];
  let _gr = null;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const dmy = (iso) => (iso ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : '—');
  const num = (v) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  async function load() {
    const r = await fetch(API + '/gold-rates/today');
    if (!r.ok) return null;
    _gr = await r.json();
    return _gr;
  }

  function reportLine(s) {
    const m = s.monday_report;
    if (m && m.sent) return 'Monday stock report sent to management' + (m.mode === 'trial' ? ' (trial — only the trial person)' : '') + '.';
    return s.is_monday ? 'Saving today sends the Monday stock report to management.' : '';
  }

  function banner() {
    const el = document.getElementById('gold-rates-banner');
    if (!el || !_gr || !_gr.can_enter) { if (el) el.innerHTML = ''; return; }
    const s = _gr;
    if (s.entered_today) {
      el.innerHTML = '<div data-testid="gold-rates-banner" style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:10px;padding:10px 14px;margin-bottom:14px;font-size:13px;color:#065f46">'
        + '<b><i class="fa fa-check-circle"></i> Today\'s gold rates saved</b><span data-testid="gold-rates-banner-values">' + K.map((k) => k + 'K ' + num(s.rates[k])).join(' · ') + ' AED/g</span>'
        + '<span style="color:#047857">' + esc(reportLine(s)) + '</span>'
        + '<button onclick="goldRatesOpen()" data-testid="gold-rates-edit" style="margin-left:auto;background:#fff;border:1px solid #a7f3d0;color:#065f46;border-radius:6px;padding:4px 10px;cursor:pointer;font-weight:600">Change</button></div>';
    } else {
      el.innerHTML = '<div data-testid="gold-rates-banner" style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;background:#fffbeb;border:1px solid #fcd34d;border-radius:10px;padding:10px 14px;margin-bottom:14px;font-size:13px;color:#92400e">'
        + '<b><i class="fa fa-exclamation-triangle"></i> Today\'s gold rates are not entered yet</b>'
        + '<span>24K · 22K · 18K · 14K — used for the gold stock value' + (s.is_monday ? ' and the Monday stock report to management' : '') + '.</span>'
        + '<button onclick="goldRatesOpen()" data-testid="gold-rates-enter" style="margin-left:auto;background:#D4A017;border:none;color:#fff;border-radius:6px;padding:6px 14px;cursor:pointer;font-weight:700">Enter today\'s rates</button></div>';
    }
  }

  function close() { const m = document.getElementById('gold-rates-modal'); if (m) m.remove(); }

  window.goldRatesOpen = function () {
    const s = _gr;
    if (!s || !s.can_enter) return;
    close();
    const v = s.rates || {};
    const box = document.createElement('div');
    box.id = 'gold-rates-modal';
    box.setAttribute('data-testid', 'gold-rates-modal');
    box.style.cssText = 'position:fixed;inset:0;z-index:9999;background:rgba(17,24,39,.45);display:flex;align-items:center;justify-content:center;padding:16px';
    box.innerHTML = '<div style="background:#fff;border-radius:14px;max-width:440px;width:100%;padding:22px;box-shadow:0 20px 50px rgba(0,0,0,.25)">'
      + '<div style="font-size:17px;font-weight:800;color:#1a1a2e;margin-bottom:4px">Today\'s gold rates · ' + dmy(s.date) + '</div>'
      + '<div style="font-size:12.5px;color:#666;margin-bottom:14px">AED per gram. Used to value the gold stock (grams × that karat\'s rate) on WhatsApp, in the app and in the weekly report.</div>'
      + (s.is_monday && !(s.monday_report && s.monday_report.sent) ? '<div data-testid="gold-rates-monday-note" style="background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;border-radius:8px;padding:8px 10px;font-size:12.5px;margin-bottom:12px"><b>Monday:</b> saving sends the stock report to management on WhatsApp.</div>' : '')
      + '<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">'
      + K.map((k) => '<label style="font-size:12px;font-weight:700;color:#374151">' + k + 'K<input type="number" step="0.01" min="0" id="gr-' + k + '" data-testid="gold-rate-' + k + '" value="' + (v[k] != null ? esc(v[k]) : '') + '" style="display:block;width:100%;margin-top:4px;padding:9px 10px;border:1px solid #d1d5db;border-radius:8px;font-size:15px;font-weight:600"></label>').join('')
      + '</div>'
      + (s.last ? '<div style="font-size:11.5px;color:#9ca3af;margin-top:8px" data-testid="gold-rates-last">Last saved ' + dmy(s.last.date) + (s.last.by_name ? ' by ' + esc(s.last.by_name) : '') + '</div>' : '')
      + '<div id="gr-error" data-testid="gold-rates-error" style="color:#b91c1c;font-size:12.5px;font-weight:600;margin-top:8px"></div>'
      + '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">'
      + '<button onclick="goldRatesSkip()" data-testid="gold-rates-skip" style="background:#fff;border:1px solid #d1d5db;color:#374151;border-radius:8px;padding:8px 14px;cursor:pointer;font-weight:600">Skip for now</button>'
      + '<button onclick="goldRatesSave()" id="gr-save" data-testid="gold-rates-save" style="background:#D4A017;border:none;color:#fff;border-radius:8px;padding:8px 18px;cursor:pointer;font-weight:800">Save rates</button></div></div>';
    document.body.appendChild(box);
    const f = document.getElementById('gr-24'); if (f) f.focus();
  };

  window.goldRatesSkip = function () { close(); banner(); };

  window.goldRatesSave = async function () {
    const body = {}; K.forEach((k) => { body['r' + k] = Number((document.getElementById('gr-' + k) || {}).value || 0); });
    const err = document.getElementById('gr-error'), btn = document.getElementById('gr-save');
    err.textContent = ''; btn.disabled = true; btn.textContent = 'Saving…';
    try {
      const r = await fetch(API + '/gold-rates/today', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { err.textContent = (d && d.detail) || 'Could not save the rates'; return; }
      _gr = d;
      close(); banner();
      const rep = d.report;
      if (typeof showToast === 'function') showToast(rep && rep.status === 'sending' ? 'Rates saved — the Monday stock report is going to management' + (rep.mode === 'trial' ? ' (trial: only ' + (rep.trial_to || '007') + ')' : '') : 'Gold rates saved', 'success');
    } catch (e) { err.textContent = 'Could not save the rates'; } finally { if (btn) { btn.disabled = false; btn.textContent = 'Save rates'; } }
  };

  // Sales Analysis page render → banner; after each successful upload → the box (until today's rates are saved)
  window.goldRatesBanner = async function () { await load(); banner(); };
  window.goldRatesAfterUpload = async function () { const s = await load(); banner(); if (s && s.can_enter && !s.entered_today) goldRatesOpen(); };
})();
