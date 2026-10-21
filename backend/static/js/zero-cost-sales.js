// pt.252 — Zero-cost report: gold sale rows that collected a making/stone charge
// but recorded ZERO cost (profit overstated). Finance filters per branch/month,
// exports CSV, or enters the missing cost inline — GP recalculates immediately.
function _zcEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _zcDmy(iso) { var m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? (m[3] + '/' + m[2] + '/' + m[1]) : (iso || '—'); }
function _zcMon(ym) { var m = String(ym || '').match(/^(\d{4})-(\d{2})$/); if (!m) return ym || '—'; return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[2] - 1] + ' ' + m[1]; }
function _zcNum(n) { return Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
// pt.387 — weights are keyed to 3 decimals in Jewelsteps; a 0.005 g stone must read 0.005, never 0.01 / 0.00
function _zcWt(n) { return Number(n || 0).toFixed(3); }

// pt.387 — re-check every past "stone charge without stone weight" alert with the 3-dp rule
async function _zcRescanStoneAlerts() {
  var box = document.getElementById('zc-rescan-result'); if (box) box.innerHTML = '<span style="color:#64748B">Re-checking past alerts…</span>';
  var r, d;
  try { r = await fetch(API + '/sales/zero-cost/rescan-stone-alerts', { method: 'POST' }); d = await r.json().catch(function () { return {}; }); } catch (e) { d = {}; }
  if (!box) return;
  if (!r || !r.ok) { box.innerHTML = '<span style="color:#B42318">' + _zcEsc((d && d.detail) || 'Could not re-check') + '</span>'; return; }
  var lines = (d.details || []).map(function (x) {
    var tag = x.status === 'cleared' ? '<span style="color:#166534;font-weight:700">cleared</span>' : x.status === 'batch_removed' ? '<span style="color:#64748B">rows no longer in system</span>' : '<span style="color:#B45309;font-weight:700">' + x.now + ' still without stone wt</span>';
    return '<div>' + _zcEsc(x.file_name || x.batch_id) + ' — was ' + x.was + ' → ' + tag + '</div>';
  }).join('');
  _zcState.rescanHtml = '<div data-testid="zc-rescan-summary" style="font-weight:700;color:#1F2937">' + d.checked + ' past alert' + (d.checked === 1 ? '' : 's') + ' re-checked · ' + d.cleared + ' cleared · ' + d.still_anomalies + ' still open · ' + d.rows_cleared + ' row' + (d.rows_cleared === 1 ? '' : 's') + ' had real 3rd-decimal stone weight</div>' + lines;
  _zcLoad();  // re-renders the list (greyed rows that now have stone weight move to the editable list)
}

var _zcState = { branch: '', month: '', data: null, host: null };

async function zcRenderPanel(hostId) {
  var host = document.getElementById(hostId); if (!host) return;
  _zcState.host = hostId;
  host.innerHTML = '<div class="card" data-testid="zc-card"><h3 style="margin:0 0 4px;color:#7C2D12"><i class="fas fa-coins" style="margin-right:8px"></i>Cost-missing gold rows</h3>'
    + '<p style="color:#666;font-size:13px;margin:0 0 10px">Gold sale rows that collected a making or stone charge but recorded <b>zero cost</b> — their profit is overstated until Finance enters the purchase cost. Type the cost and press Save; GP updates immediately across dashboards. A stone cost is only asked when the item has <b>stone weight</b> (Gross − Net); rows with a stone charge but no stone weight are greyed as <i>no stone wt</i> for review.</p>'
    + '<div id="zc-body"><div style="color:#888;font-size:13px" data-testid="zc-loading">Loading…</div></div></div>';
  await _zcLoad();
}

async function _zcLoad() {
  var body = document.getElementById('zc-body'); if (!body) return;
  var qs = [];
  if (_zcState.branch) qs.push('branch=' + encodeURIComponent(_zcState.branch));
  if (_zcState.month) qs.push('month=' + encodeURIComponent(_zcState.month));
  var r, d;
  try { r = await fetch(API + '/sales/zero-cost' + (qs.length ? '?' + qs.join('&') : '')); d = await r.json().catch(function () { return {}; }); } catch (e) { d = {}; }
  if (!r || !r.ok) { body.innerHTML = '<div style="color:#B42318;font-size:13px" data-testid="zc-error">' + _zcEsc((d && d.detail) || 'Could not load') + '</div>'; return; }
  _zcState.data = d;
  body.innerHTML = _zcHTML(d);
}

function _zcHTML(d) {
  var rows = d.rows || []; var groups = d.groups || [];
  var all = d.total_all || 0;
  var overstated = groups.reduce(function (a, g) { return a + (g.overstated || 0); }, 0);
  var h = '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">';
  var anom = d.total_anomaly || 0;
  h += '<div style="font-size:13px;color:#475569" data-testid="zc-summary"><b style="color:' + (all ? '#B45309' : '#166534') + '">' + all + '</b> row' + (all === 1 ? '' : 's') + ' missing cost' + (all ? ' · GP currently overstated by up to <b>' + aed(overstated) + '</b>' : '') + (anom ? ' · <span data-testid="zc-anomaly-count" title="Stone charge collected but gross = net (no stone weight) — a stone cost cannot apply; shown greyed for review" style="color:#64748B"><b>' + anom + '</b> stone charge' + (anom === 1 ? '' : 's') + ' without stone wt (greyed)</span>' : '') + (d.allowed_branches ? ' · your branches: ' + _zcEsc(d.allowed_branches.join(', ')) : '') + '</div>';
  h += '<div style="display:flex;gap:6px">';
  if (d.ingot_missing) h += '<button class="btn" onclick="_zcBulkIngots()" data-testid="zc-bulk-ingots" title="Apply one per-gram making cost to every cost-missing 24K INGOT row in the selected month" style="padding:4px 10px;font-size:11px;background:#B45309;color:#fff"><i class="fas fa-coins" style="margin-right:4px"></i>Bulk fill 24K ingots (' + d.ingot_missing + ')</button>';
  h += '<button class="btn" onclick="_zcExport()" data-testid="zc-export" style="padding:4px 10px;font-size:11px;background:#1F2937;color:#fff"><i class="fas fa-file-csv" style="margin-right:4px"></i>Export CSV' + ((_zcState.branch || _zcState.month) ? ' (filtered)' : '') + '</button>';
  h += '<button class="btn" onclick="_zcRescanStoneAlerts()" data-testid="zc-rescan-stone" title="Re-check every past \'stone charge without stone weight\' alert — rows whose Gross − Net is a real 3rd-decimal stone weight (e.g. 1.434 − 1.429 = 0.005 g) are cleared" style="padding:4px 10px;font-size:11px;background:#FFF7ED;color:#7C2D12;border:1px solid #FDBA74"><i class="fas fa-redo" style="margin-right:4px"></i>Re-check past alerts</button>';
  h += '<button class="btn" onclick="_zcLoad()" data-testid="zc-refresh" style="padding:4px 10px;font-size:11px;background:#E5E7EB;color:#111"><i class="fas fa-sync-alt" style="margin-right:4px"></i>Refresh</button></div></div>';
  h += '<div id="zc-rescan-result" data-testid="zc-rescan-result" style="font-size:11px;margin:0 0 8px">' + (_zcState.rescanHtml || '') + '</div>';
  if (!all && !anom) { h += '<div data-testid="zc-empty" style="padding:14px;text-align:center;color:#166534;background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;font-size:13px"><i class="fas fa-check-circle" style="margin-right:6px"></i>Every gold sale row has its purchase cost recorded.</div>'; return h; }
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px" data-testid="zc-groups">';
  h += '<button onclick="_zcFilter(\'\',\'\')" data-testid="zc-group-all" style="border-radius:999px;padding:3px 10px;font-size:11px;font-weight:700;border:1.5px solid ' + (!_zcState.branch && !_zcState.month ? '#7C2D12;background:#7C2D12;color:#fff' : '#E5E7EB;background:#fff;color:#475569') + ';cursor:pointer">All · ' + all + (anom ? ' <span style="opacity:.7">(+' + anom + ')</span>' : '') + '</button>';
  groups.forEach(function (g, i) {
    var on = _zcState.branch === g.branch && _zcState.month === g.month;
    h += '<button onclick="_zcFilter(\'' + _zcEsc(g.branch) + '\',\'' + _zcEsc(g.month) + '\')" data-testid="zc-group-' + i + '" title="Overstated GP ≈ Dh ' + _zcNum(g.overstated) + '" style="border-radius:999px;padding:3px 10px;font-size:11px;font-weight:600;border:1.5px solid ' + (on ? '#7C2D12;background:#7C2D12;color:#fff' : '#E5E7EB;background:#fff;color:#475569') + ';cursor:pointer">' + _zcEsc(g.branch) + ' · ' + _zcEsc(_zcMon(g.month)) + ' · ' + g.count + '</button>';
  });
  h += '</div>';
  h += '<div style="max-height:480px;overflow:auto;border:1px solid #E5E7EB;border-radius:8px"><table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="zc-table"><thead><tr style="background:#FFF7ED;color:#7C2D12;text-align:left;position:sticky;top:0">'
    + '<th style="padding:7px 8px">Date</th><th style="padding:7px 8px">Branch</th><th style="padding:7px 8px">Invoice / item</th><th style="padding:7px 8px">Salesperson</th><th style="padding:7px 8px;text-align:right">Net</th>'
    + '<th style="padding:7px 8px;text-align:right">Making coll.</th><th style="padding:7px 8px">Making cost</th><th style="padding:7px 8px;text-align:right" title="Stone weight = explicit Stone Wt, else Gross − Net. Gross = Net means no stone.">Stone wt</th><th style="padding:7px 8px;text-align:right">Stone coll.</th><th style="padding:7px 8px">Stone cost</th><th style="padding:7px 8px"></th></tr></thead><tbody>';
  if (!rows.length) h += '<tr><td colspan="11" style="padding:14px;text-align:center;color:#94A3B8">No rows for this filter.</td></tr>';
  rows.forEach(function (r, i) {
    var mkMissing = r.issue === 'making' || r.issue === 'both';
    var stMissing = r.issue === 'stone' || r.issue === 'both';
    var anomalyOnly = r.issue === 'none';  // pt.262 — stone charge without stone weight, nothing to fix
    var inp = function (fld, missing, val, tid) {
      return '<input type="number" step="0.01" min="0" id="zc-' + fld + '-' + i + '" data-testid="' + tid + '" value="' + (missing ? '' : _zcEsc(val)) + '" placeholder="' + (missing ? 'enter' : '—') + '" ' + (missing ? '' : 'disabled') + ' style="width:92px;padding:4px 6px;border:1px solid ' + (missing ? '#F59E0B' : '#E5E7EB') + ';border-radius:5px;font-size:12px;background:' + (missing ? '#FFFBEB' : '#F8FAFC') + '">';
    };
    h += '<tr data-testid="zc-row-' + i + '"' + (anomalyOnly ? ' data-anomaly="1"' : '') + ' style="border-top:1px solid #F1F5F9' + (anomalyOnly ? ';background:#F8FAFC;color:#94A3B8' : '') + '">'
      + '<td style="padding:6px 8px;white-space:nowrap">' + _zcEsc(_zcDmy(r.date)) + '</td>'
      + '<td style="padding:6px 8px">' + _zcEsc(r.branch || '—') + '</td>'
      + '<td style="padding:6px 8px"><b>' + _zcEsc(r.invoice_no || '—') + '</b><div style="font-size:10px;color:#64748B">' + _zcEsc(r.product || '') + (r.barcode ? ' · ' + _zcEsc(r.barcode) : '') + (r.purity ? ' · ' + _zcEsc(r.purity) : '') + '</div></td>'
      + '<td style="padding:6px 8px;color:#475569">' + _zcEsc(r.sales_person || '—') + '</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600">' + _zcNum(r.net_amount) + '</td>'
      + '<td style="padding:6px 8px;text-align:right">' + _zcNum(r.collected_making) + '</td>'
      + '<td style="padding:6px 8px">' + inp('mk', mkMissing, r.making_cost, 'zc-making-' + i) + '</td>'
      + '<td style="padding:6px 8px;text-align:right;color:' + (r.has_stone ? '#475569' : '#94A3B8') + '" data-testid="zc-stone-wt-' + i + '" title="Gross ' + _zcWt(r.gross_wt) + ' g − Net ' + _zcWt(r.net_wt) + ' g = ' + _zcWt(r.stone_wt) + ' g stone' + (r.has_stone ? '' : ' (no stone weight)') + '"><b>' + _zcWt(r.stone_wt) + '</b> g<div style="font-size:9px;color:#94A3B8;font-weight:400">G ' + _zcWt(r.gross_wt) + ' · N ' + _zcWt(r.net_wt) + '</div></td>'
      + '<td style="padding:6px 8px;text-align:right">' + _zcNum(r.stone_collected) + '</td>'
      + '<td style="padding:6px 8px">' + (r.stone_anomaly
          ? '<span data-testid="zc-stone-nowt-' + i + '" title="Stone charge collected but gross = net — no stone weight, so no stone cost can be entered. Check the item in Jewelsteps." style="display:inline-block;padding:3px 8px;border-radius:999px;font-size:10px;font-weight:700;background:#F1F5F9;color:#64748B;border:1px dashed #CBD5E1;white-space:nowrap">no stone wt</span>'
          : inp('st', stMissing, r.stone_cost, 'zc-stone-' + i)) + '</td>'
      + '<td style="padding:6px 8px;white-space:nowrap">' + (anomalyOnly
          ? '<span data-testid="zc-review-' + i + '" style="font-size:10px;color:#94A3B8">review only</span>'
          : '<button class="btn" onclick="_zcSave(' + i + ')" data-testid="zc-save-' + i + '" style="padding:4px 10px;font-size:11px;background:#7C2D12;color:#fff">Save</button>') + '<div id="zc-msg-' + i + '" style="font-size:10px;margin-top:3px"></div></td>'
      + '</tr>';
  });
  h += '</tbody></table></div>';
  if (d.total > rows.length) h += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Showing ' + rows.length + ' of ' + d.total + '.</div>';
  return h;
}

function _zcFilter(branch, month) { _zcState.branch = branch; _zcState.month = month; _zcLoad(); }

function _zcExport() {
  var qs = [];
  if (_zcState.branch) qs.push('branch=' + encodeURIComponent(_zcState.branch));
  if (_zcState.month) qs.push('month=' + encodeURIComponent(_zcState.month));
  var u = API + '/sales/zero-cost/export.csv' + (qs.length ? '?' + qs.join('&') : '');
  window.open(typeof authUrl === 'function' ? authUrl(u) : u, '_blank');
}

async function _zcSave(i) {
  var r = (_zcState.data && _zcState.data.rows || [])[i]; if (!r) return;
  var mk = document.getElementById('zc-mk-' + i); var st = document.getElementById('zc-st-' + i);
  var body = { id: r.id };
  if (mk && !mk.disabled && mk.value !== '') body.making_cost = mk.value;
  if (st && !st.disabled && st.value !== '') body.stone_cost = st.value;
  var msg = document.getElementById('zc-msg-' + i);
  if (body.making_cost === undefined && body.stone_cost === undefined) { if (msg) msg.innerHTML = '<span style="color:#B42318">Enter the missing cost first</span>'; return; }
  if (msg) msg.innerHTML = '<span style="color:#888">Saving…</span>';
  var res = await fetch(API + '/sales/zero-cost/fix', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  var d = await res.json().catch(function () { return {}; });
  if (!res.ok) { if (msg) msg.innerHTML = '<span style="color:#B42318" data-testid="zc-save-error-' + i + '">' + _zcEsc(d.detail || 'Could not save') + '</span>'; return; }
  if (msg) msg.innerHTML = '<span style="color:#166534" data-testid="zc-save-ok-' + i + '">Saved · GP ' + _zcNum(d.gp_before) + ' → <b>' + _zcNum(d.gp_after) + '</b>' + (d.still_missing ? ' · ' + d.still_missing + ' cost still missing' : '') + '</span>';
  setTimeout(_zcLoad, 1400);
}

// pt.264 — Bulk fill: one Dh/g making cost for every cost-missing 24K INGOT row in a month.
async function _zcBulkIngots() {
  var month = _zcState.month;
  if (!month) {
    var months = Array.from(new Set(((_zcState.data || {}).groups || []).map(function (g) { return g.month; }))).filter(Boolean).sort().reverse();
    month = prompt('Which month? Enter YYYY-MM' + (months.length ? ' (e.g. ' + months.slice(0, 3).join(', ') + ')' : ''), months[0] || '');
    if (!month) return;
    month = month.trim();
  }
  if (!/^\d{4}-\d{2}$/.test(month)) { alert('Month must be YYYY-MM.'); return; }
  var pg = prompt('Making cost per gram (Dh/g) to apply to every cost-missing 24K INGOT row in ' + month + (_zcState.branch ? ' · ' + _zcState.branch : '') + ':', '1.75');
  if (pg === null) return;
  var perGram = Number(String(pg).replace(/[^0-9.]/g, ''));
  if (!(perGram > 0)) { alert('Enter a per-gram cost greater than 0.'); return; }
  try {
    var q = '?month=' + encodeURIComponent(month) + '&branch=' + encodeURIComponent(_zcState.branch || '') + '&per_gram=' + encodeURIComponent(perGram);
    var pr = await fetch(API + '/sales/zero-cost/bulk-preview' + q);
    var pv = await pr.json();
    if (!pr.ok) throw new Error(pv.detail || 'HTTP ' + pr.status);
    if (!pv.count) { alert('No cost-missing 24K ingot rows in ' + month + (pv.skipped && pv.skipped.length ? ' can take Dh ' + perGram + '/g (' + pv.skipped.length + ' would exceed 3× the collected making).' : '.')); return; }
    var msg = '<div>Apply <b>' + aed(perGram) + '/g</b> making cost to <b>' + pv.count + ' INGOT row' + (pv.count === 1 ? '' : 's') + '</b> in ' + _zcEsc(month) + (_zcState.branch ? ' · ' + _zcEsc(_zcState.branch) : '') + '?</div>'
      + '<div style="margin-top:10px;font-size:13px">Total weight: <b>' + _zcNum(pv.total_net_wt) + ' g</b></div><div style="font-size:13px">Cost to be recorded: <b>' + aed(pv.total_cost) + '</b> <span style="color:#6B7280">(GP reduces by the same amount)</span></div>'
      + (pv.skipped && pv.skipped.length ? '<div style="margin-top:8px;font-size:12px;color:#92400E">' + pv.skipped.length + ' row(s) will be skipped (cost would exceed 3× the collected making).</div>' : '')
      + '<div style="margin-top:10px;font-size:11.5px;color:#6B7280">This is logged in the finance audit trail.</div>';
    if (!await confirmHTML(msg, { title: 'Bulk fill 24K ingots', okLabel: 'Apply cost' })) return;
    var r = await fetch(API + '/sales/zero-cost/bulk-making-cost', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ month: month, branch: _zcState.branch || '', per_gram: perGram }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    alert('Done — ' + d.updated + ' ingot row(s) now carry Dh ' + perGram.toFixed(2) + '/g making cost (Dh ' + _zcNum(d.total_cost) + ' total).' + (d.skipped ? ' ' + d.skipped + ' skipped.' : ''));
    _zcLoad();
  } catch (e) { alert('Bulk fill failed: ' + e.message); }
}
