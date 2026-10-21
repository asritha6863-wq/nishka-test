/* global API, currentUser, fmtDate, fmtDateTime */
/* ===================================================================
   pt.390 — Scheme Customers (Admin Portal module)
   Own module like Sales Analysis / CRM: the POS Installment Report upload lives
   HERE (not in Data Upload), with "when was the scheme data last uploaded",
   upload history, and the full customer list sortable by paid / due.
   =================================================================== */

var _scu = { state: 'open', branch: '', seller: '', q: '', sort: 'due', limit: 100, offset: 0, rows: [], data: null, histOpen: false };
var _SCU_SORTS = [
  ['due', 'Most overdue first'], ['months_missed', 'Months missed (high → low)'], ['amount_due', 'Amount due (high → low)'],
  ['paid_desc', 'Instalments paid (high → low)'], ['paid_asc', 'Instalments paid (low → high)'], ['paid_amount', 'Paid amount (high → low)'],
  ['balance', 'Balance (high → low)'], ['next_due', 'Next due date (soonest)'], ['customer', 'Customer A → Z'], ['joined', 'Joined (newest)'], ['seller', 'Seller A → Z']
];
var _SCU_STATE_COLORS = { overdue: '#B42318', due_soon: '#B45309', pending: '#6D28D9', lapsed: '#7F1D1D', active: '#166534', completed: '#0369A1', transferred: '#475569', withdrawn: '#6B7280' };
var _SCU_STATE_ORDER = ['open', 'overdue', 'due_soon', 'pending', 'lapsed', 'active', 'completed', 'transferred', 'withdrawn', 'all'];

function _scuEsc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function _scuNum(v, d) { return Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: d == null ? 0 : d, maximumFractionDigits: d == null ? 0 : d }); }
function _scuAgo(iso) {
  if (!iso) return '';
  var d = (Date.now() - new Date(iso).getTime()) / 86400000;
  if (d < 1) return 'today'; if (d < 2) return 'yesterday'; return Math.floor(d) + ' days ago';
}
function _scuDate(s) { return s ? (typeof fmtDate === 'function' ? fmtDate(String(s).slice(0, 10)) : String(s).slice(0, 10)) : '—'; }
function _scuDT(s) { return s ? (typeof fmtDateTime === 'function' ? fmtDateTime(s) : new Date(s).toLocaleString('en-GB')) : '—'; }
function _scuEid() { return (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || ''; }

async function renderSchemeCustomers(c) {
  c.innerHTML = '<div class="card"><h3>Loading Scheme Customers…</h3></div>';
  _scu.offset = 0; _scu.rows = [];
  var d = await _scuFetch();
  if (!d) return;
  c.innerHTML =
    '<div id="scu-fresh" data-testid="scu-fresh"></div>' +
    '<div id="scu-upload-wrap"></div>' +
    '<div class="card" style="padding:16px 18px" data-testid="scu-summary"><div id="scu-totals"></div><div id="scu-chips" style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px"></div></div>' +
    '<div class="card" style="padding:16px 18px">' +
      '<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center" data-testid="scu-filters">' +
        '<select id="scu-branch" data-testid="scu-branch" onchange="_scuSet(\'branch\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px"></select>' +
        '<input id="scu-seller" data-testid="scu-seller" placeholder="Seller name / ID" value="' + _scuEsc(_scu.seller) + '" onkeydown="if(event.key===\'Enter\')_scuSet(\'seller\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;width:170px">' +
        '<input id="scu-q" data-testid="scu-search" placeholder="Search customer / mobile / invoice / scheme" value="' + _scuEsc(_scu.q) + '" onkeydown="if(event.key===\'Enter\')_scuSet(\'q\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;flex:1;min-width:220px">' +
        '<label style="font-size:12px;color:#475569">Sort <select id="scu-sort" data-testid="scu-sort" onchange="_scuSet(\'sort\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px">' +
          _SCU_SORTS.map(function (s) { return '<option value="' + s[0] + '"' + (s[0] === _scu.sort ? ' selected' : '') + '>' + s[1] + '</option>'; }).join('') + '</select></label>' +
        '<button onclick="_scuExport()" data-testid="scu-export" title="Exports every customer matching the current filters" style="background:#fff;color:#1A1A2E;border:1.5px solid #e2e8f0;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Export CSV</button>' +
      '</div>' +
      '<div id="scu-table" style="margin-top:12px"></div>' +
    '</div>';
  _scuRender(d);
}

async function _scuFetch() {
  var p = new URLSearchParams({ limit: _scu.limit, offset: _scu.offset, sort: _scu.sort, with_upload: 'true' });
  if (_scu.state && _scu.state !== 'all') p.set('state', _scu.state);
  if (_scu.branch) p.set('branch', _scu.branch);
  if (_scu.seller) p.set('seller', _scu.seller);
  if (_scu.q) p.set('q', _scu.q);
  try {
    var res = await fetch(API + '/scheme-customers?' + p.toString());
    if (!res.ok) {
      var e = await res.json().catch(function () { return {}; });
      _scuError(e.detail || ('HTTP ' + res.status), res.status === 403);
      return null;
    }
    var d = await res.json();
    _scu.data = d;
    _scu.rows = _scu.offset ? _scu.rows.concat(d.rows || []) : (d.rows || []);
    return d;
  } catch (err) { _scuError('Could not reach the server — check your connection and retry.', false); return null; }
}

function _scuError(msg, fatal) {
  var t = document.getElementById('scu-table');
  if (t && !fatal) {
    t.style.opacity = '1';
    t.innerHTML = '<div data-testid="scu-error" style="background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:10px 14px;color:#991B1B;font-size:13px">' + _scuEsc(msg) + ' <button onclick="_scuReload()" style="margin-left:8px;background:#fff;color:#991B1B;border:1px solid #FECACA;padding:3px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Retry</button></div>';
    return;
  }
  var c = document.getElementById('content') || document.body;
  c.innerHTML = '<div class="card" data-testid="scu-error"><h3 style="color:#B42318">Scheme Customers</h3><p style="color:#475569">' + _scuEsc(msg) + '</p>' + (fatal ? '' : '<button onclick="renderSchemeCustomers(document.getElementById(\'content\'))" style="background:#9D174D;color:#fff;border:0;padding:7px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Retry</button>') + '</div>';
}

function _scuSet(k, v) {
  _scu[k] = v; _scu.offset = 0;
  _scuReload();
}

async function _scuReload() {
  var t = document.getElementById('scu-table'); if (t) t.style.opacity = '0.5';
  var d = await _scuFetch();
  if (d) _scuRender(d);
}

async function _scuMore() {
  var prev = _scu.offset;
  _scu.offset += _scu.limit;
  var d = await _scuFetch();
  if (d) _scuRenderTable(d); else _scu.offset = prev;
}

function _scuRender(d) {
  var ss = document.getElementById('scu-sort'); if (ss && ss.value !== _scu.sort) ss.value = _scu.sort;
  _scuRenderFresh(d.upload, d.can_upload);
  _scuRenderUpload(d.upload, d.can_upload);
  _scuRenderSummary(d);
  var sel = document.getElementById('scu-branch');
  if (sel) sel.innerHTML = '<option value="">All stores</option>' + (d.branches || []).filter(function (b) { return b && b !== '—'; }).map(function (b) { return '<option value="' + _scuEsc(b) + '"' + (b === _scu.branch ? ' selected' : '') + '>' + _scuEsc(b) + '</option>'; }).join('');
  _scuRenderTable(d);
}

function _scuRenderFresh(up, canUpload) {
  var el = document.getElementById('scu-fresh'); if (!el) return;
  if (!up || !up.last) {
    el.innerHTML = '<div class="card" style="border-left:4px solid #B45309;background:#FFFBEB;padding:12px 16px;font-size:13px;color:#7C2D12" data-testid="scu-fresh-none"><b>No scheme report uploaded yet.</b> Upload the POS Installment Report below — it feeds scheme targets, the Monday payout sheet and this list.</div>';
    return;
  }
  var days = up.days_since_last, stale = up.stale;
  var col = stale ? '#B42318' : days >= 4 ? '#B45309' : '#166534', bg = stale ? '#FEF2F2' : days >= 4 ? '#FFFBEB' : '#F0FDF4';
  var l = up.last;
  el.innerHTML = '<div class="card" style="border-left:4px solid ' + col + ';background:' + bg + ';padding:12px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between" data-testid="scu-fresh-banner">' +
    '<div style="font-size:13px;color:#1A1A2E"><i class="fas fa-cloud-arrow-up" style="color:' + col + ';margin-right:6px"></i><b>Scheme data last uploaded:</b> <span data-testid="scu-last-at" style="color:' + col + ';font-weight:700">' + _scuDT(l.uploaded_at) + ' (' + _scuAgo(l.uploaded_at) + ')</span>' +
      ' — report as of <b>' + _scuDate(l.report_as_of) + '</b> · ' + _scuNum(l.rows) + ' rows · by ' + _scuEsc(l.uploaded_by_name || l.uploaded_by || '') + (l.filename ? ' · <span style="color:#64748b">' + _scuEsc(l.filename) + '</span>' : '') +
      (stale ? '<div style="margin-top:4px;color:#B42318;font-weight:700" data-testid="scu-stale-msg">Stale — ' + days + ' days since the last upload (expected weekly, before the Monday payout). Overdue days and amounts below are only as good as the last report.</div>' : '') +
    '</div>' +
    (stale && canUpload ? '<button onclick="document.getElementById(\'scu-upload-card\').scrollIntoView({behavior:\'smooth\',block:\'center\'});document.getElementById(\'scu-file\').click()" data-testid="scu-upload-now" style="background:#9D174D;color:#fff;border:0;padding:8px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Upload this week\'s report</button>' : '') +
    '</div>';
}

function _scuRenderUpload(up, canUpload) {
  var el = document.getElementById('scu-upload-wrap'); if (!el) return;
  if (!canUpload) { el.innerHTML = ''; return; }
  var hist = (up && up.recent) || [];
  var rows = hist.map(function (b) {
    return '<tr><td style="padding:4px 8px;white-space:nowrap">' + _scuDT(b.uploaded_at) + '</td><td style="padding:4px 8px">' + _scuEsc(b.uploaded_by_name || b.uploaded_by || '') + '</td><td style="padding:4px 8px;color:#64748b">' + _scuEsc(b.filename || '') + '</td>' +
      '<td style="padding:4px 8px;text-align:right">' + _scuNum(b.rows) + '</td><td style="padding:4px 8px;text-align:right">' + _scuNum(b.added) + ' / ' + _scuNum(b.updated) + '</td><td style="padding:4px 8px;white-space:nowrap">' + _scuDate(b.report_as_of) + '</td>' +
      '<td style="padding:4px 8px;color:#B45309">' + (b.unmatched_count ? b.unmatched_count + ' seller(s) not linked' : '') + '</td></tr>';
  }).join('');
  el.innerHTML = '<div class="card" id="scu-upload-card" data-testid="scu-upload-card" style="border:2px solid #9D174D;background:linear-gradient(135deg,#FDF2F8,#fff)">' +
    '<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">' +
      '<div style="flex:1;min-width:300px"><h3 style="color:#9D174D;margin:0 0 6px">Upload Scheme Installment Report (POS export)</h3>' +
        '<p style="color:#666;font-size:13px;margin:0 0 10px">Upload the POS <b>INSTALLMENT REPORT</b> exactly as exported — for <b>all running schemes</b> (every status) — every week before the Monday payout. Rows are matched by Invoice No., so re-uploads simply refresh instalments paid, next due date and status.</p>' +
        '<div class="file-drop" id="scu-drop" data-testid="scu-drop" onclick="document.getElementById(\'scu-file\').click()">Click to select the Installment Report Excel</div>' +
        '<input type="file" id="scu-file" data-testid="scu-file" accept=".xlsx,.xls,.xlsm" style="display:none" onchange="_scuPick(this)">' +
        '<button class="btn btn-primary" id="scu-upload-btn" data-testid="scu-upload-btn" onclick="_scuUpload()" disabled style="background:#9D174D">Upload Installment Report</button>' +
        '<div class="result" id="scu-result" data-testid="scu-result"></div></div>' +
      '<div style="flex:1;min-width:320px"><div style="font-size:11px;color:#475569;letter-spacing:1px;font-weight:700;text-transform:uppercase;margin-bottom:6px">Upload history</div>' +
        '<div style="overflow:auto"><table data-testid="scu-upload-history" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:4px 8px">Uploaded</th><th style="padding:4px 8px">By</th><th style="padding:4px 8px">File</th><th style="padding:4px 8px;text-align:right">Rows</th><th style="padding:4px 8px;text-align:right">New / refreshed</th><th style="padding:4px 8px">Report as of</th><th></th></tr></thead>' +
        '<tbody id="scu-hist-body">' + (rows || '<tr><td colspan="7" style="padding:8px;color:#94A3B8">No uploads yet</td></tr>') + '</tbody></table></div>' +
        (hist.length >= 5 ? '<button onclick="_scuMoreHistory()" data-testid="scu-hist-more" style="margin-top:6px;background:#fff;color:#475569;border:1.5px solid #e2e8f0;padding:4px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Show more</button>' : '') +
      '</div></div></div>';
}

async function _scuMoreHistory() {
  try {
    var res = await fetch(API + '/scheme-customers/upload-history?limit=40');
    if (!res.ok) return;
    var d = await res.json();
    var body = document.getElementById('scu-hist-body'); if (!body) return;
    body.innerHTML = (d.recent || []).map(function (b) {
      return '<tr><td style="padding:4px 8px;white-space:nowrap">' + _scuDT(b.uploaded_at) + '</td><td style="padding:4px 8px">' + _scuEsc(b.uploaded_by_name || b.uploaded_by || '') + '</td><td style="padding:4px 8px;color:#64748b">' + _scuEsc(b.filename || '') + '</td>' +
        '<td style="padding:4px 8px;text-align:right">' + _scuNum(b.rows) + '</td><td style="padding:4px 8px;text-align:right">' + _scuNum(b.added) + ' / ' + _scuNum(b.updated) + '</td><td style="padding:4px 8px;white-space:nowrap">' + _scuDate(b.report_as_of) + '</td>' +
        '<td style="padding:4px 8px;color:#B45309">' + (b.unmatched_count ? b.unmatched_count + ' seller(s) not linked' : '') + '</td></tr>';
    }).join('');
    var btn = document.querySelector('[data-testid="scu-hist-more"]'); if (btn) btn.remove();
  } catch (e) { /* ignore */ }
}

function _scuPick(inp) {
  var drop = document.getElementById('scu-drop'), btn = document.getElementById('scu-upload-btn');
  if (inp.files && inp.files.length) { drop.textContent = inp.files[0].name; drop.classList.add('has-file'); btn.disabled = false; }
}

async function _scuUpload() {
  var input = document.getElementById('scu-file'), result = document.getElementById('scu-result'), btn = document.getElementById('scu-upload-btn');
  if (!input.files.length) return;
  btn.disabled = true; btn.innerHTML = '<span class="loading"></span> Uploading...';
  var fd = new FormData(); fd.append('file', input.files[0]);
  try {
    var res = await fetch(API + '/scheme-enrolments/upload?uploaded_by=' + encodeURIComponent(_scuEid()), { method: 'POST', body: fd });
    var d = await res.json();
    if (res.ok && d.success) {
      var txt = 'Success: ' + d.rows + ' rows · added ' + d.added + ' · updated ' + d.updated + ' · pending ' + d.pending + ' · fund withdraw ' + d.withdrawn +
        (d.closed ? ' · fund transfer (closed) ' + d.closed : '') + (d.completed ? ' · completed ' + d.completed : '') +
        (d.joining_from ? ' · joined ' + _scuDate(d.joining_from) + ' → ' + _scuDate(d.joining_to) : '') + ' · overdue now ' + (d.overdue || 0) + (d.overdue_three_months_plus ? ' (' + d.overdue_three_months_plus + ' unpaid 3+ months)' : '');
      if (d.unmatched && d.unmatched.length) txt += ' · ⚠ ' + d.unmatched.length + ' seller name(s) not linked: ' + d.unmatched.slice(0, 5).map(function (u) { return u.name; }).join(', ') + (d.unmatched.length > 5 ? '…' : '') + ' — fix in Salesperson Linking and re-upload';
      if (d.queued) txt += ' · ⏳ large report: ' + (d.changed + d.added) + ' changed rows are still being written in the background (about ' + (d.eta_seconds || 60) + ' s)';
      result.className = 'result show success'; result.textContent = txt;
      _scu.offset = 0;
      var fresh = await _scuFetch();
      if (fresh) { _scuRenderFresh(fresh.upload, fresh.can_upload); _scuRenderSummary(fresh); _scuRenderTable(fresh); var body = document.getElementById('scu-hist-body'); if (body && fresh.upload) { _scuRenderUpload(fresh.upload, fresh.can_upload); var r2 = document.getElementById('scu-result'); if (r2) { r2.className = 'result show success'; r2.textContent = txt; } } }
    } else { result.className = 'result show error'; result.textContent = 'Error: ' + (d.detail || d.message || 'Upload failed'); }
  } catch (e) { result.className = 'result show error'; result.textContent = 'Error: ' + e.message; }
  var b2 = document.getElementById('scu-upload-btn'); if (b2) { b2.disabled = true; b2.textContent = 'Upload Installment Report'; }
  var i2 = document.getElementById('scu-file'); if (i2) i2.value = '';
  var drop = document.getElementById('scu-drop'); if (drop) { drop.textContent = 'Click to select the Installment Report Excel'; drop.classList.remove('has-file'); }
}

function _scuRenderSummary(d) {
  var t = d.totals || {}, c = d.counts || {}, L = d.state_labels || {};
  var tot = document.getElementById('scu-totals');
  if (tot) {
    var kpi = function (label, val, col, tid) { return '<div style="flex:1;min-width:150px;background:#fff;border:1px solid #E5E7EB;border-left:4px solid ' + col + ';border-radius:10px;padding:10px 12px" data-testid="' + tid + '"><div style="font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:1px;font-weight:700">' + label + '</div><div style="font-size:16px;font-weight:800;color:#1a1a2e;margin-top:2px">' + val + '</div></div>'; };
    tot.innerHTML = '<div style="display:flex;flex-wrap:wrap;gap:10px">' +
      kpi('Scheme customers', _scuNum(d.all) + ' <span style="font-size:11px;color:#6B7280;font-weight:600">· ' + _scuNum(t.open) + ' running</span>', '#9D174D', 'scu-kpi-total') +
      kpi('Overdue · stopped', _scuNum((c.overdue || 0) + (c.lapsed || 0)) + ' <span style="font-size:11px;color:#B42318;font-weight:600">AED ' + _scuNum(t.overdue_amount) + ' due</span>', '#B42318', 'scu-kpi-overdue') +
      kpi('Amount due (all running)', 'AED ' + _scuNum(t.amount_due), '#B45309', 'scu-kpi-due') +
      kpi('Paid so far', 'AED ' + _scuNum(t.paid_amount), '#166534', 'scu-kpi-paid') +
      kpi('Balance to collect', 'AED ' + _scuNum(t.balance), '#0369A1', 'scu-kpi-balance') + '</div>';
  }
  var chips = document.getElementById('scu-chips');
  if (chips) {
    chips.innerHTML = _SCU_STATE_ORDER.map(function (k) {
      var n = k === 'all' ? d.all : k === 'open' ? t.open : (c[k] || 0);
      var label = k === 'all' ? 'All' : k === 'open' ? 'Running' : (L[k] || k);
      var on = _scu.state === k, col = _SCU_STATE_COLORS[k] || '#1A1A2E';
      return '<button onclick="_scuSet(\'state\',\'' + k + '\')" data-testid="scu-chip-' + k + '" style="border:1.5px solid ' + (on ? col : '#e2e8f0') + ';background:' + (on ? col : '#fff') + ';color:' + (on ? '#fff' : '#1A1A2E') + ';padding:4px 11px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">' + _scuEsc(label) + ' <span style="opacity:.8;font-weight:600">' + _scuNum(n) + '</span></button>';
    }).join('');
  }
}

function _scuTh(label, sortKey, align) {
  var on = _scu.sort === sortKey;
  return '<th data-testid="scu-th-' + (sortKey || label.toLowerCase().replace(/[^a-z]+/g, '-')) + '" ' + (sortKey ? 'onclick="_scuSet(\'sort\',\'' + sortKey + '\')" title="Sort by ' + _scuEsc(label) + '"' : '') + ' style="padding:8px;border-bottom:2px solid #E5E7EB;text-align:' + (align || 'left') + ';font-size:11px;color:' + (on ? '#9D174D' : '#475569') + ';text-transform:uppercase;letter-spacing:.5px;white-space:nowrap;' + (sortKey ? 'cursor:pointer;' : '') + '">' + _scuEsc(label) + (on ? ' ▾' : '') + '</th>';
}

function _scuRenderTable(d) {
  var el = document.getElementById('scu-table'); if (!el) return;
  el.style.opacity = '1';
  var L = d.state_labels || {};
  var rows = _scu.rows;
  if (!rows.length) { el.innerHTML = '<p style="color:#94A3B8;text-align:center;padding:24px" data-testid="scu-empty">No scheme customers match these filters.</p>'; return; }
  var h = '<div style="overflow:auto"><table data-testid="scu-table" style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr>' +
    _scuTh('Customer', 'customer') + _scuTh('Scheme', null) + _scuTh('Store', null) + _scuTh('Seller', 'seller') + _scuTh('Joined', 'joined') +
    _scuTh('Paid', 'paid_desc', 'right') + _scuTh('Paid AED', 'paid_amount', 'right') + _scuTh('Balance', 'balance', 'right') + _scuTh('Next due', 'next_due') +
    _scuTh('Months missed', 'months_missed', 'right') + _scuTh('Amount due', 'amount_due', 'right') + _scuTh('Status', 'due') + '</tr></thead><tbody>';
  rows.forEach(function (r) {
    var col = _SCU_STATE_COLORS[r.state] || '#475569';
    var paidPct = r.total_n ? Math.min(100, Math.round((r.paid_n / r.total_n) * 100)) : 0;
    h += '<tr data-testid="scu-row-' + _scuEsc(r.invoice_number) + '" style="border-bottom:1px solid #F1F5F9">' +
      '<td style="padding:7px 8px"><div style="font-weight:700;color:#1A1A2E">' + _scuEsc(r.customer || '') + '</div><div style="font-size:11px;color:#64748b">' + _scuEsc(r.mobile || '—') + ' · ' + _scuEsc(r.invoice_number) + '</div></td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuEsc(r.scheme_type || '') + '<div style="font-size:11px;color:#64748b">AED ' + _scuNum(r.inst_amount) + ' / month</div></td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuEsc(r.branch || '—') + '</td>' +
      '<td style="padding:7px 8px">' + _scuEsc(r.seller || '—') + (r.seller_id ? ' <span style="color:#94A3B8;font-size:11px">(' + _scuEsc(r.seller_id) + ')</span>' : '') + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuDate(r.joined) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap"><b>' + r.paid_n + '</b>' + (r.total_n ? ' / ' + r.total_n : '') + '<div style="background:#F1F5F9;border-radius:3px;height:4px;margin-top:3px;overflow:hidden"><div style="width:' + paidPct + '%;height:100%;background:#166534"></div></div></td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap">' + _scuNum(r.paid_amount) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap">' + _scuNum(r.balance) + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuDate(r.next_payment_date) + (r.days_overdue > 0 ? '<div style="font-size:11px;color:#B42318">' + r.days_overdue + ' d overdue</div>' : '') + '</td>' +
      '<td style="padding:7px 8px;text-align:right;font-weight:700;color:' + (r.months_missed > 0 ? '#B42318' : '#1A1A2E') + '">' + (r.months_missed || 0) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap;font-weight:700;color:' + (r.amount_due > 0 ? '#B42318' : '#1A1A2E') + '">' + (r.amount_due > 0 ? 'AED ' + _scuNum(r.amount_due) : '—') + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap"><span style="display:inline-block;background:' + col + '1A;color:' + col + ';border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700">' + _scuEsc(L[r.state] || r.state || r.status || '') + '</span>' +
        (r.streak ? '<div style="font-size:10.5px;color:#166534;margin-top:2px">' + r.streak + '-month streak</div>' : '') + '</td></tr>';
  });
  h += '</tbody></table></div>';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12px;color:#64748b"><span data-testid="scu-count">Showing ' + _scuNum(rows.length) + ' of ' + _scuNum(d.total) + '</span>' +
    (rows.length < d.total ? '<button onclick="_scuMore()" data-testid="scu-more" style="background:#1A1A2E;color:#fff;border:0;padding:6px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Show more</button>' : '') + '</div>';
  el.innerHTML = h;
}

async function _scuExport() {
  var btn = document.querySelector('[data-testid="scu-export"]');
  if (btn) { btn.disabled = true; btn.textContent = 'Preparing…'; }
  var all = [], off = 0, total = (_scu.data && _scu.data.total) || 0;
  try {
    while (off < total && off < 20000) {
      var p = new URLSearchParams({ limit: 500, offset: off, sort: _scu.sort });
      if (_scu.state && _scu.state !== 'all') p.set('state', _scu.state);
      if (_scu.branch) p.set('branch', _scu.branch);
      if (_scu.seller) p.set('seller', _scu.seller);
      if (_scu.q) p.set('q', _scu.q);
      var res = await fetch(API + '/scheme-customers?' + p.toString());
      if (!res.ok) break;
      var d = await res.json();
      all = all.concat(d.rows || []); total = d.total || total;
      if (!(d.rows || []).length) break;
      off += 500;
    }
  } catch (e) { /* export what we have */ }
  if (!all.length) all = _scu.rows;
  if (btn) { btn.disabled = false; btn.textContent = 'Export CSV'; }
  var L = (_scu.data && _scu.data.state_labels) || {};
  var head = ['Customer', 'Mobile', 'Invoice', 'Scheme', 'Store', 'Seller', 'Seller ID', 'Joined', 'Instalments paid', 'Total instalments', 'Paid AED', 'Balance', 'Next due', 'Days overdue', 'Months missed', 'Amount due', 'Status'];
  var lines = [head.join(',')].concat(all.map(function (r) {
    return [r.customer, r.mobile, r.invoice_number, r.scheme_type, r.branch, r.seller, r.seller_id, r.joined, r.paid_n, r.total_n, r.paid_amount, r.balance, r.next_payment_date, r.days_overdue, r.months_missed, r.amount_due, L[r.state] || r.state]
      .map(function (v) { v = v == null ? '' : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(',');
  }));
  var blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
  var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'scheme-customers-' + (_scu.state || 'all') + '-' + new Date().toISOString().slice(0, 10) + '.csv'; a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
}

window.renderSchemeCustomers = renderSchemeCustomers;
