/* global API, currentUser, fmtDate, fmtDateTime */
/* ===================================================================
   pt.390 — Scheme Customers (Admin Portal module)
   Own module like Sales Analysis / CRM: the POS Installment Report upload lives
   HERE (not in Data Upload), with "when was the scheme data last uploaded",
   upload history, and the full customer list sortable by paid / due.
   =================================================================== */

var _scu = { state: 'open', branch: '', seller: '', q: '', sort: 'due', fu: '', limit: 100, offset: 0, rows: [], data: null, histOpen: false, boardOpen: true, board: null, trend: null, trendChart: null, uploaders: null };
// pt.395 — store heads (view-only) only ever see a FILTERED list: the "Running" / "All" chips are hidden for them
var _SCU_DUE_CHIPS = [['due_today', 'Due today', '#B45309'], ['due_24h', 'Due in 24 h', '#B45309'], ['due_7d', 'Due in 7 days', '#B45309']];
function _scuStoreHead() { return !!(_scu.data && _scu.data.store_head); }
function _scuFirst(n) { n = String(n || '').trim().split(/\s+/)[0] || ''; return n.charAt(0).toUpperCase() + n.slice(1).toLowerCase(); }
var _SCU_SORTS = [
  ['due', 'Pending 1st payment, then most overdue'], ['months_missed', 'Months missed (high → low)'], ['amount_due', 'Amount due (high → low)'],
  ['paid_desc', 'Instalments paid (high → low)'], ['paid_asc', 'Instalments paid (low → high)'], ['paid_amount', 'Paid amount (high → low)'],
  ['balance', 'Balance (high → low)'], ['next_due', 'Next due date (soonest)'], ['customer', 'Customer A → Z'], ['joined', 'Joined (newest)'], ['seller', 'Seller A → Z'], ['promise', 'Promise date (soonest)']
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
function _scuIsOwner() { var u = (typeof currentUser !== 'undefined' && currentUser) || {}; var r = String(u.role || '').toLowerCase(); return !!(u.is_admin || u.employee_id === '007' || r === 'superadmin' || r === 'coo'); }
// pt.449 — upload history housekeeping: delete one upload, clean repeats, full wipe (owner)
async function _scuReloadUploads() { _scu.offset = 0; var fresh = await _scuFetch(); if (fresh) { _scuRenderFresh(fresh.upload, fresh.can_upload); _scuRenderSummary(fresh); _scuRenderTable(fresh); _scuRenderUpload(fresh.upload, fresh.can_upload); } }
async function _scuDeleteBatch(id, name) {
  if (!confirm('Delete the upload "' + name + '" from the history?\n\nCustomers that no later report contains are removed with it (a copy is kept). Customers of the current report are never removed here.')) return;
  try {
    var res = await fetch(API + '/scheme-enrolments/batches/' + encodeURIComponent(id) + '?remove_customers=true', { method: 'DELETE' });
    var d = await res.json(); if (!res.ok) throw new Error(d.detail || 'Delete failed');
    alert('Upload removed' + (d.customers_removed ? ' · ' + d.customers_removed + ' customer(s) that only this upload had were removed' : '') + (d.note ? '\n' + d.note : ''));
    await _scuReloadUploads();
  } catch (e) { alert('Error: ' + e.message); }
}
async function _scuCleanRepeats() {
  try {
    var pre = await fetch(API + '/scheme-enrolments/batches/clean-repeats', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _scuEid(), dry_run: true }) });
    var p = await pre.json(); if (!pre.ok) throw new Error(p.detail || 'Failed');
    if (!p.repeats.length) { alert('No repeated uploads — every entry in the history is the first load of its report.'); return; }
    if (!confirm(p.repeats.length + ' repeated upload(s) will be removed from the history:\n' + p.repeats.map(function (r) { return _scuDT(r.uploaded_at) + ' · ' + r.filename + ' (' + _scuNum(r.rows) + ' rows)'; }).join('\n') + '\n\nNo customer is removed — these uploads only re-loaded a report already in the list.')) return;
    var res = await fetch(API + '/scheme-enrolments/batches/clean-repeats', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _scuEid(), dry_run: false }) });
    var d = await res.json(); if (!res.ok) throw new Error(d.detail || 'Failed');
    alert(d.removed + ' repeated upload(s) removed · ' + d.remaining + ' left in the history.');
    await _scuReloadUploads();
  } catch (e) { alert('Error: ' + e.message); }
}
async function _scuWipe() {
  var typed = prompt('This removes EVERY upload and EVERY scheme customer (follow-up notes too). Staff payout runs are kept. You then upload the latest POS report once.\n\nType WIPE to continue:');
  if (typed === null) return;
  try {
    var res = await fetch(API + '/scheme-enrolments/wipe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _scuEid(), confirm: typed }) });
    var d = await res.json(); if (!res.ok) throw new Error(d.detail || 'Failed');
    alert('Scheme data wiped: ' + Object.keys(d.counts).map(function (k) { return k.replace('scheme_', '') + ' ' + d.counts[k]; }).join(' · ') + '\nUpload the latest POS Installment Report now.');
    await _scuReloadUploads();
  } catch (e) { alert('Error: ' + e.message); }
}

async function renderSchemeCustomers(c) {
  if (window._scuDeepLink) {  // pt.396 — one-tap link from the store-head digest (?page=scheme-customers&fu=due_today / &state=overdue)
    var dl = window._scuDeepLink; window._scuDeepLink = null;
    if (dl.fu) { _scu.fu = dl.fu; _scu.state = 'open'; }
    if (dl.state) { _scu.state = dl.state; }
    _scu.offset = 0;
  }
  c.innerHTML = '<div class="card"><h3>Loading Scheme Customers…</h3></div>';
  _scu.offset = 0; _scu.rows = [];
  var d = await _scuFetch();
  if (!d) return;
  if (d.upload_only) {  // pt.489 — Accounts uploaders: the upload box + history only, no customer data
    c.innerHTML = '<div data-testid="scu-upload-only-banner" style="display:flex;align-items:center;gap:8px;background:#0F172A;color:#fff;border-radius:10px;padding:9px 14px;margin-bottom:12px;font-size:12.5px"><i class="fas fa-file-arrow-up" style="color:#F59E0B"></i><b>Upload access</b><span style="opacity:.85">You upload the weekly POS Installment Report here. Customer details stay with the stores and head office.</span></div>' +
      '<div id="scu-fresh" data-testid="scu-fresh"></div><div id="scu-upload-wrap"></div>';
    _scuRenderFresh(d.upload, true);
    _scuRenderUpload(d.upload, true);
    return;
  }
  c.innerHTML =
    (d.store_head ? '<div data-testid="scu-store-head-banner" style="display:flex;align-items:center;flex-wrap:wrap;gap:8px;background:#1A1A2E;color:#fff;border-radius:10px;padding:9px 14px;margin-bottom:12px;font-size:12.5px"><i class="fas fa-store" style="color:#F59E0B"></i><b>Store head view — ' + _scuEsc((d.store_branches || []).join(', ') || 'your store') + '</b><span style="opacity:.85">View-only: pick a filter below (Overdue · Due today · Due in 7 days · Paid since last report · Promise missed …) or search to list your customers. Export downloads only the filtered rows. Report uploads are done by head office.</span></div>' : '') +
    '<div id="scu-fresh" data-testid="scu-fresh"></div>' +
    '<div id="scu-upload-wrap"></div>' +
    (d.can_auto ? '<div id="scu-auto"></div>' : '') +
    '<div class="card" style="padding:16px 18px" data-testid="scu-summary"><div id="scu-totals"></div><div id="scu-chips" style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px"></div>' +
      '<div id="scu-fu-chips" data-testid="scu-fu-chips" style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;align-items:center"></div></div>' +
    '<div class="card" style="padding:14px 18px" data-testid="scu-trend-card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">' +
      '<div><div style="font-size:11px;color:#475569;letter-spacing:1px;font-weight:700;text-transform:uppercase"><i class="fas fa-chart-column" style="color:#9D174D;margin-right:5px"></i>Collections trend</div>' +
      '<div style="font-size:12px;color:#64748b">Overdue amount recovered per store, report by report (a customer counts as recovered when they were overdue in the previous report and are paying again now). A point is added with every weekly upload.</div></div></div>' +
      '<div id="scu-trend" style="margin-top:10px"></div></div>' +
    '<div class="card" style="padding:14px 18px" data-testid="scu-leaderboard-card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">' +
      '<div><div style="font-size:11px;color:#475569;letter-spacing:1px;font-weight:700;text-transform:uppercase"><i class="fas fa-ranking-star" style="color:#9D174D;margin-right:5px"></i>Seller leaderboard</div>' +
      '<div style="font-size:12px;color:#64748b">On-time = running schemes paid up to date ÷ (up to date + overdue / stopped); sellers with fewer than 5 rated schemes are listed after the rest. Click a seller to see only their customers.</div></div>' +
      '<button onclick="_scuToggleBoard()" data-testid="scu-board-toggle" style="background:#fff;color:#475569;border:1.5px solid #e2e8f0;padding:4px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">' + (_scu.boardOpen ? 'Hide' : 'Show') + '</button></div>' +
      '<div id="scu-board" style="margin-top:10px;' + (_scu.boardOpen ? '' : 'display:none') + '"></div></div>' +
    '<div id="scu-ho"></div>' +
    '<div class="card" style="padding:16px 18px">' +
      '<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center" data-testid="scu-filters">' +
        '<select id="scu-branch" data-testid="scu-branch" onchange="_scuSet(\'branch\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px"></select>' +
        '<input id="scu-seller" data-testid="scu-seller" placeholder="Seller name / ID" value="' + _scuEsc(_scu.seller) + '" onkeydown="if(event.key===\'Enter\')_scuSet(\'seller\', this.value)" oninput="_scuType(\'seller\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;width:170px">' +
        '<input id="scu-q" data-testid="scu-search" placeholder="Search customer / mobile / invoice / scheme" value="' + _scuEsc(_scu.q) + '" onkeydown="if(event.key===\'Enter\')_scuSet(\'q\', this.value)" oninput="_scuType(\'q\', this.value)" type="search" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;flex:1;min-width:220px">' +
        '<label style="font-size:12px;color:#475569">Sort <select id="scu-sort" data-testid="scu-sort" onchange="_scuSet(\'sort\', this.value)" style="padding:7px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px">' +
          _SCU_SORTS.map(function (s) { return '<option value="' + s[0] + '"' + (s[0] === _scu.sort ? ' selected' : '') + '>' + s[1] + '</option>'; }).join('') + '</select></label>' +
        '<button onclick="_scuExport()" data-testid="scu-export" title="Exports every customer matching the current filters" style="background:#fff;color:#1A1A2E;border:1.5px solid #e2e8f0;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Export CSV</button>' +
        (d.can_log_followup ? '<button onclick="_scuRemindAll()" data-testid="scu-remind-all" title="Sends the WhatsApp payment reminder from Nishka\'s number to every overdue customer in this list (customers reminded in the last 7 days are skipped)" style="background:#25D366;color:#fff;border:0;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700"><i class="fab fa-whatsapp"></i> Remind all overdue</button>' : '') +
      '</div>' +
      '<div id="scu-table" style="margin-top:12px"></div>' +
    '</div>';
  _scuRender(d);
}

async function _scuFetch() {
  var seq = (_scu._seq = (_scu._seq || 0) + 1);  // pt.458 — two quick filter changes: only the latest response may paint
  var p = new URLSearchParams({ limit: _scu.limit, offset: _scu.offset, sort: _scu.sort, with_upload: 'true' });
  if (_scu.state && _scu.state !== 'all') p.set('state', _scu.state);
  if (_scu.branch) p.set('branch', _scu.branch);
  if (_scu.seller) p.set('seller', _scu.seller);
  if (_scu.q) p.set('q', _scu.q);
  if (_scu.fu) p.set('fu', _scu.fu);
  try {
    var res = await fetch(API + '/scheme-customers?' + p.toString());
    if (seq !== _scu._seq) return null;
    if (!res.ok) {
      var e = await res.json().catch(function () { return {}; });
      if (res.status === 403 && (_scu.branch || _scu.seller) && !_scu._scopeRetried) {  // pt.397 — a stale store/seller filter outside the user's scope: clear it and retry once
        _scu._scopeRetried = true; _scu.branch = ''; _scu.seller = ''; _scu.offset = 0;
        return _scuFetch();
      }
      _scuError(e.detail || ('HTTP ' + res.status), res.status === 403);
      return null;
    }
    var d = await res.json();
    _scu._scopeRetried = false;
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
  c.innerHTML = '<div class="card" data-testid="scu-error"><h3 style="color:#B42318">Scheme Customers</h3><p style="color:#475569">' + _scuEsc(msg) + (fatal ? ' <span style="color:#94A3B8">— if this just started after an update, retry once or log out and back in.</span>' : '') + '</p><button onclick="_scu.branch=\'\';_scu.seller=\'\';_scu.offset=0;renderSchemeCustomers(document.getElementById(\'content\'))" data-testid="scu-error-retry" style="background:#9D174D;color:#fff;border:0;padding:7px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Retry</button></div>';
}

function _scuSet(k, v) {
  // pt.490 — what is in the boxes is what applies (typing then changing the sort no longer keeps an old search)
  clearTimeout(_scu._typeT);
  var qi = document.getElementById('scu-q'), si = document.getElementById('scu-seller');
  if (qi) _scu.q = qi.value.trim();
  if (si) _scu.seller = si.value.trim();
  _scu[k] = (typeof v === 'string' && (k === 'q' || k === 'seller')) ? v.trim() : v; _scu.offset = 0;
  _scuReload();
}
// pt.490 — live search: results refresh as you type and when the box is cleared; the last 3+ digits of a mobile work too
function _scuType(k, v) {
  clearTimeout(_scu._typeT);
  var t = String(v || '').trim();
  if (t === (_scu[k] || '') || (t && t.length < 2)) return;
  _scu._typeT = setTimeout(function () { _scuSet(k, t); }, 450);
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
  _scuLoadBoard();
  _scuLoadTrend();
  _scuRenderFresh(d.upload, d.can_upload);
  _scuRenderUpload(d.upload, d.can_upload);
  _scuRenderSummary(d);
  if (d.can_auto && !_scu.autoLoaded) _scuLoadAuto();
  var sel = document.getElementById('scu-branch');
  if (sel) sel.innerHTML = '<option value="">All stores</option>' + (d.branches || []).filter(function (b) { return b && b !== '—'; }).map(function (b) { return '<option value="' + _scuEsc(b) + '"' + (b === _scu.branch ? ' selected' : '') + '>' + _scuEsc(b) + '</option>'; }).join('');
  _scuRenderTable(d);
}

function _scuToggleBoard() {
  _scu.boardOpen = !_scu.boardOpen;
  var b = document.getElementById('scu-board'), t = document.querySelector('[data-testid="scu-board-toggle"]');
  if (b) b.style.display = _scu.boardOpen ? '' : 'none';
  if (t) t.textContent = _scu.boardOpen ? 'Hide' : 'Show';
  if (_scu.boardOpen && !_scu.board) _scuLoadBoard();
}

async function _scuLoadBoard() {
  var el = document.getElementById('scu-board'); if (!el) return;
  if (!_scu.board || _scu.boardBranch !== _scu.branch) {
    try {
      var res = await fetch(API + '/scheme-customers/sellers' + (_scu.branch ? '?branch=' + encodeURIComponent(_scu.branch) : ''));
      if (!res.ok) { el.innerHTML = ''; return; }
      _scu.board = await res.json(); _scu.boardBranch = _scu.branch;
    } catch (e) { el.innerHTML = ''; return; }
  }
  var rows = _scu.board.rows || [], t = _scu.board.totals || {};
  if (!rows.length) { el.innerHTML = '<p style="color:#94A3B8;font-size:12px">No sellers yet.</p>'; return; }
  var pc = function (v) { if (v == null) return '<span style="color:#94A3B8">—</span>'; var c = v >= 80 ? '#166534' : v >= 60 ? '#B45309' : '#B42318'; return '<span style="font-weight:800;color:' + c + '">' + v.toFixed(0) + '%</span>'; };
  var h = '<div style="overflow:auto;max-height:360px"><table data-testid="scu-board-table" style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="position:sticky;top:0;background:#fff">' +
    ['#', 'Seller', 'Store', 'Running', 'Up to date', 'Overdue / stopped', 'On-time', 'Amount due', 'Paid so far', 'Pending', 'Completed'].map(function (hd, i) { return '<th style="padding:6px 8px;border-bottom:2px solid #E5E7EB;text-align:' + (i < 3 ? 'left' : 'right') + ';font-size:11px;color:#475569;text-transform:uppercase;letter-spacing:.5px;white-space:nowrap">' + hd + '</th>'; }).join('') + '</tr></thead><tbody>';
  rows.forEach(function (r) {
    var on = _scu.seller && (_scu.seller === r.seller_id || _scu.seller.toUpperCase() === String(r.seller || '').toUpperCase());
    var medal = r.rank === 1 ? '🥇' : r.rank === 2 ? '🥈' : r.rank === 3 ? '🥉' : r.rank;
    h += '<tr data-testid="scu-board-row-' + _scuEsc(r.seller_id || (r.unknown ? 'direct' : r.seller)) + '" onclick="_scuPickSeller(\'' + _scuEsc(r.seller_id || (r.unknown ? 'direct' : r.seller)) + '\')" style="cursor:pointer;border-bottom:1px solid #F1F5F9;background:' + (on ? '#FDF2F8' : 'transparent') + '">' +
      '<td style="padding:6px 8px;font-weight:700;color:#475569">' + (r.unknown ? '?' : medal) + '</td>' +
      '<td style="padding:6px 8px;font-weight:700;color:' + (r.unknown ? '#92400E' : '#1A1A2E') + '">' + _scuEsc(r.seller) + (r.seller_id ? ' <span style="color:#94A3B8;font-weight:400;font-size:11px">(' + _scuEsc(r.seller_id) + ')</span>' : '') + (r.unknown ? ' <span style="color:#94A3B8;font-weight:400;font-size:11px">click to list &amp; assign</span>' : '') + '</td>' +
      '<td style="padding:6px 8px;white-space:nowrap">' + _scuEsc(r.branch || '—') + '</td>' +
      '<td style="padding:6px 8px;text-align:right;font-weight:700">' + r.running + '</td>' +
      '<td style="padding:6px 8px;text-align:right;color:#166534">' + r.on_time + '</td>' +
      '<td style="padding:6px 8px;text-align:right;color:' + (r.overdue ? '#B42318' : '#475569') + '">' + r.overdue + '</td>' +
      '<td style="padding:6px 8px;text-align:right;white-space:nowrap">' + pc(r.on_time_pct) + (r.small_sample ? ' <span title="fewer than ' + (_scu.board.min_rated || 5) + ' rated schemes — ranked below" style="color:#94A3B8;font-size:10px">(' + r.rated + ' rated)</span>' : '') + '</td>' +
      '<td style="padding:6px 8px;text-align:right;white-space:nowrap;color:' + (r.amount_due > 0 ? '#B42318' : '#475569') + '">' + (r.amount_due > 0 ? 'AED ' + _scuNum(r.amount_due) : '—') + '</td>' +
      '<td style="padding:6px 8px;text-align:right;white-space:nowrap">' + _scuNum(r.paid_amount) + '</td>' +
      '<td style="padding:6px 8px;text-align:right;color:#6D28D9">' + r.pending + '</td>' +
      '<td style="padding:6px 8px;text-align:right;color:#0369A1">' + r.completed + '</td></tr>';
  });
  h += '</tbody><tfoot><tr style="background:#F8FAFC;font-weight:700"><td style="padding:6px 8px"></td><td style="padding:6px 8px">All sellers (' + rows.length + ')</td><td></td><td style="padding:6px 8px;text-align:right">' + _scuNum(t.running) + '</td><td style="padding:6px 8px;text-align:right;color:#166534">' + _scuNum(t.on_time) + '</td><td style="padding:6px 8px;text-align:right;color:#B42318">' + _scuNum(t.overdue) + '</td><td style="padding:6px 8px;text-align:right">' + pc(t.on_time_pct) + '</td><td style="padding:6px 8px;text-align:right;white-space:nowrap">AED ' + _scuNum(t.amount_due) + '</td><td colspan="3"></td></tr></tfoot></table></div>' +
    (_scu.seller ? '<div style="margin-top:6px;font-size:12px;color:#475569">Showing customers of <b>' + _scuEsc(_scu.seller) + '</b> <button onclick="_scuPickSeller(\'\')" data-testid="scu-board-clear" style="margin-left:6px;background:#fff;color:#B42318;border:1px solid #FECACA;padding:2px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Clear</button></div>' : '');
  el.innerHTML = h;
}

function _scuPickSeller(id) {
  _scu.seller = id || '';
  var inp = document.getElementById('scu-seller'); if (inp) inp.value = _scu.seller;
  _scu.offset = 0;
  _scuReload();
}

// pt.391/392 — Call / WhatsApp straight from the row, then pick what happened (reached · no answer · promised to pay on <date> · will close · paid).
var _SCU_OUTCOMES = [['reached', 'Reached', '#166534'], ['no_answer', 'No answer', '#6B7280'], ['promised', 'Promised to pay on…', '#B45309'], ['will_close', 'Will close', '#7F1D1D'], ['paid', 'Paid', '#0369A1']];
function _scuContact(inv, channel, href) {
  if (href) window.open(href, '_blank', 'noopener');
  var d = _scu.data || {};
  if (!d.can_log_followup) return;
  var cell = document.getElementById('scu-fu-' + inv); if (!cell) return;
  var tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  cell.innerHTML = '<div data-testid="scu-outcome-' + _scuEsc(inv) + '" style="margin-top:4px;padding:6px;border:1px solid #E2E8F0;border-radius:8px;background:#F8FAFC;min-width:200px">' +
    '<div style="font-size:10.5px;color:#475569;font-weight:700;margin-bottom:4px">' + (channel === 'whatsapp' ? 'WhatsApp sent — ' : 'Call — ') + 'what happened?</div>' +
    '<div style="display:flex;flex-wrap:wrap;gap:4px">' + _SCU_OUTCOMES.filter(function (o) { return o[0] !== 'promised'; }).map(function (o) {
      return '<button onclick="_scuLogOutcome(\'' + _scuEsc(inv) + '\',\'' + channel + '\',\'' + o[0] + '\',null)" data-testid="scu-outcome-' + o[0] + '-' + _scuEsc(inv) + '" style="background:#fff;color:' + o[2] + ';border:1px solid ' + o[2] + '55;padding:2px 8px;border-radius:999px;cursor:pointer;font-size:10.5px;font-weight:700">' + o[1] + '</button>';
    }).join('') + '</div>' +
    '<div style="display:flex;gap:4px;align-items:center;margin-top:5px"><span style="font-size:10.5px;color:#B45309;font-weight:700">Promised to pay on</span>' +
      '<input type="date" id="scu-promise-' + _scuEsc(inv) + '" data-testid="scu-promise-date-' + _scuEsc(inv) + '" value="' + tomorrow + '" min="' + new Date().toISOString().slice(0, 10) + '" style="font-size:10.5px;border:1px solid #E2E8F0;border-radius:6px;padding:2px 4px">' +
      '<button onclick="_scuLogOutcome(\'' + _scuEsc(inv) + '\',\'' + channel + '\',\'promised\',document.getElementById(\'scu-promise-' + _scuEsc(inv) + '\').value)" data-testid="scu-outcome-promised-' + _scuEsc(inv) + '" style="background:#B45309;color:#fff;border:0;padding:2px 9px;border-radius:999px;cursor:pointer;font-size:10.5px;font-weight:700">Save</button></div>' +
    '<button onclick="_scuCancelOutcome(\'' + _scuEsc(inv) + '\')" data-testid="scu-outcome-skip-' + _scuEsc(inv) + '" style="margin-top:4px;background:transparent;border:0;color:#94A3B8;cursor:pointer;font-size:10px">skip</button></div>';
}

function _scuCancelOutcome(inv) {
  var r = _scu.rows.find(function (x) { return x.invoice_number === inv; });
  var cell = document.getElementById('scu-fu-' + inv);
  if (cell && r) cell.innerHTML = _scuFuText(r);
}

// pt.489 — one-click WhatsApp payment reminder from Nishka's number (e& Nexus template) + "Remind all overdue"
function _scuRecent(iso) { return !!iso && (Date.now() - new Date(iso).getTime()) < 7 * 86400000; }
async function _scuWaSend(inv, force) {
  var r = _scu.rows.find(function (x) { return x.invoice_number === inv; });
  var btn = document.querySelector('[data-testid="scu-wa-' + inv + '"]');
  if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Sending'; }
  var reset = function () { if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fab fa-whatsapp"></i> ' + (r && _scuRecent(r.wa_reminder_at) ? 'Sent ✓' : 'WhatsApp'); } };
  try {
    var res = await fetch(API + '/scheme-reminders/' + encodeURIComponent(inv) + '/send', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force: !!force }) });
    var d = await res.json().catch(function () { return {}; });
    if (res.ok) {
      if (r) {
        r.wa_reminder_at = d.sent_at; r.followup = r.followup || {};
        r.followup.count = (r.followup.count || 0) + 1; r.followup.last_at = d.sent_at; r.followup.channel = 'whatsapp'; r.followup.outcome = 'reminder_sent';
        r.followup.by_name = (typeof currentUser !== 'undefined' && currentUser && currentUser.name) || 'you';
        var cell = document.getElementById('scu-fu-' + inv); if (cell) cell.innerHTML = _scuFuText(r);
      }
      reset(); return;
    }
    reset();
    var det = d.detail || {};
    if (res.status === 409 && det.code === 'recent') { if (confirm(det.message + '\n\nSend it again now?')) _scuWaSend(inv, true); return; }
    if (res.status === 409 && (det.code === 'template' || det.code === 'phone')) { if (r && r.wa_link && confirm(det.message + '\n\nOpen your own WhatsApp with the reminder instead?')) _scuContact(inv, 'whatsapp', r.wa_link); else if (!(r && r.wa_link)) alert(det.message); return; }
    alert(typeof det === 'string' ? det : (det.message || 'The reminder was not sent'));
  } catch (e) { reset(); alert('Could not reach the server — try again.'); }
}
// pt.490 — Remind all overdue: a panel with every store (tick one, several or all); each message names the customer's own store
var _scuRem = null;
function _scuRemPost(b) { return fetch(API + '/scheme-reminders/bulk', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); }
async function _scuRemindAll() {
  try {
    var res = await _scuRemPost({ seller: _scu.seller || '', q: _scu.q || '', dry_run: true }); var d = await res.json().catch(function () { return {}; });
    if (!res.ok) { alert((d.detail && (d.detail.message || d.detail)) || 'Could not check the list'); return; }
    _scuRem = d;
    var ageDays = d.report_as_of ? Math.floor((Date.now() - new Date(d.report_as_of).getTime()) / 86400000) : null;
    var tplOk = d.template_status === 'approved' || d.overdue_with_phone === 'approved';
    var h = '<div id="scu-remind-modal" data-testid="scu-remind-modal" onclick="if(event.target===this)_scuRemClose()" style="position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:9999;display:flex;align-items:center;justify-content:center">' +
      '<div style="background:#fff;border-radius:14px;width:520px;max-width:95vw;max-height:88vh;overflow:auto;padding:22px">' +
      '<h3 style="margin:0 0 4px;color:#128C7E"><i class="fab fa-whatsapp"></i> Remind overdue customers</h3>' +
      '<div style="font-size:12px;color:#64748B;margin-bottom:10px">Sent from Nishka\'s WhatsApp number. Each customer\'s message names their own store' + (d.overdue_with_phone === 'approved' ? ' and its phone number' : '') + '. Customers reminded in the last 7 days are skipped.' + (_scu.q || _scu.seller ? ' Only customers matching your current search / seller filter are counted.' : '') + '</div>' +
      (ageDays != null && ageDays >= 7 ? '<div style="background:#FEF3C7;color:#92400E;border-radius:8px;padding:8px 10px;font-size:12px;margin-bottom:10px">⚠ The last Installment Report is from ' + _scuDate(d.report_as_of) + ' (' + ageDays + ' days old) — customers who paid since then will get it too.</div>' : '') +
      (!tplOk ? '<div style="background:#FEF2F2;color:#991B1B;border-radius:8px;padding:8px 10px;font-size:12px;margin-bottom:10px">The reminder message is still waiting for Meta approval — sending starts once it is approved.</div>' : '') +
      '<label style="display:flex;align-items:center;gap:8px;font-weight:800;font-size:13px;padding:6px 0;border-bottom:1px solid #E5E7EB"><input type="checkbox" id="scu-rem-all" data-testid="scu-rem-all" onchange="_scuRemAll(this.checked)"> All stores</label>' +
      (d.stores || []).map(function (s, i) {
        var on = _scu.branch ? s.store === _scu.branch : true;
        return '<label style="display:flex;align-items:center;gap:8px;font-size:13px;padding:6px 0;border-bottom:1px solid #F1F5F9' + (s.eligible ? '' : ';opacity:.55') + '">' +
          '<input type="checkbox" class="scu-rem-store" data-store="' + _scuEsc(s.store) + '" data-n="' + s.eligible + '" data-testid="scu-rem-store-' + i + '"' + (on && s.eligible ? ' checked' : '') + (s.eligible ? '' : ' disabled') + ' onchange="_scuRemCount()">' +
          '<span style="flex:1"><b>' + _scuEsc(s.store) + '</b> <span style="color:#64748B;font-size:11.5px">' + s.eligible + ' to remind' + (s.recent ? ' · ' + s.recent + ' reminded this week' : '') + '</span></span>' +
          '<span style="font-size:11px;color:' + (s.phone ? '#166534' : '#B45309') + '">' + (s.phone ? '☎ ' + _scuEsc(s.phone) : 'no store phone yet') + '</span></label>';
      }).join('') +
      '<div style="display:flex;align-items:center;gap:8px;margin-top:14px"><span id="scu-rem-total" data-testid="scu-rem-total" style="flex:1;font-size:13px;font-weight:700"></span>' +
      '<button onclick="_scuRemClose()" style="background:#fff;border:1px solid #E5E7EB;padding:8px 14px;border-radius:999px;cursor:pointer;font-size:12px">Cancel</button>' +
      '<button id="scu-rem-send" data-testid="scu-rem-send" onclick="_scuRemSend()"' + (tplOk ? '' : ' disabled') + ' style="background:#25D366;color:#fff;border:0;padding:8px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:800"><i class="fab fa-whatsapp"></i> Send reminders</button></div>' +
      '</div></div>';
    document.body.insertAdjacentHTML('beforeend', h);
    _scuRemCount();
  } catch (e) { alert('Could not reach the server — try again.'); }
}
function _scuRemClose() { var m = document.getElementById('scu-remind-modal'); if (m) m.remove(); }
function _scuRemAll(on) { document.querySelectorAll('.scu-rem-store').forEach(function (c) { if (!c.disabled) c.checked = on; }); _scuRemCount(); }
function _scuRemPicked() { return Array.from(document.querySelectorAll('.scu-rem-store')).filter(function (c) { return c.checked; }); }
function _scuRemCount() {
  var picked = _scuRemPicked(), boxes = Array.from(document.querySelectorAll('.scu-rem-store')).filter(function (c) { return !c.disabled; });
  var n = picked.reduce(function (a, c) { return a + parseInt(c.dataset.n || '0', 10); }, 0);
  var all = document.getElementById('scu-rem-all'); if (all) all.checked = boxes.length > 0 && picked.length === boxes.length;
  var t = document.getElementById('scu-rem-total'); if (t) t.textContent = n ? n + ' customer' + (n === 1 ? '' : 's') + ' in ' + picked.length + ' store' + (picked.length === 1 ? '' : 's') : 'Tick at least one store';
  var b = document.getElementById('scu-rem-send'); if (b && _scuRem && (_scuRem.template_status === 'approved' || _scuRem.overdue_with_phone === 'approved')) b.disabled = !n;
}
async function _scuRemSend() {
  var picked = _scuRemPicked().map(function (c) { return c.dataset.store; });
  var n = _scuRemPicked().reduce(function (a, c) { return a + parseInt(c.dataset.n || '0', 10); }, 0);
  if (!picked.length || !n) return;
  if (!confirm('Send the WhatsApp payment reminder to ' + n + ' overdue customer' + (n === 1 ? '' : 's') + ' at ' + picked.join(', ') + '?')) return;
  var res = await _scuRemPost({ branches: picked, seller: _scu.seller || '', q: _scu.q || '', dry_run: false }); var d = await res.json().catch(function () { return {}; });
  if (!res.ok) { alert((d.detail && (d.detail.message || d.detail)) || 'Reminders were not sent'); return; }
  _scuRemClose();
  var btn = document.querySelector('[data-testid="scu-remind-all"]');
  if (btn) btn.disabled = true;
  var started = Date.now();
  var poll = async function () {
    var j = await (await fetch(API + '/scheme-reminders/jobs/' + d.job_id)).json().catch(function () { return {}; });
    if (btn) btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> ' + ((j.sent || 0) + (j.failed || 0)) + ' / ' + (j.total || d.queued);
    if (j.status === 'done' || j.status === 'interrupted' || Date.now() - started > 30 * 60000) {
      if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fab fa-whatsapp"></i> Remind all overdue'; }
      var errs = Object.keys(j.errors || {}).map(function (k) { return '· ' + k + ' (' + j.errors[k] + ')'; }).join('\n');
      alert('WhatsApp reminders: ' + (j.sent || 0) + ' sent' + (j.failed ? ', ' + j.failed + ' not sent\n' + errs : '') + '.' +
        (j.status !== 'done' ? '\nSending stopped before the end — click Remind all overdue again to continue (customers already reminded are skipped).' : ''));
      _scuReload(); return;
    }
    setTimeout(poll, 3000);
  };
  poll();
}

async function _scuLogOutcome(inv, channel, outcome, promised) {
  if (outcome === 'promised' && !promised) return;
  var cell = document.getElementById('scu-fu-' + inv);
  if (cell) cell.innerHTML = '<span style="color:#94A3B8">saving…</span>';
  try {
    var body = { channel: channel, outcome: outcome, note: 'from Scheme Customers (portal)' };
    if (promised) body.promised_date = promised;
    var res = await fetch(API + '/scheme-followup/' + encodeURIComponent(inv) + '/log', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await res.json().catch(function () { return {}; });
    var r = _scu.rows.find(function (x) { return x.invoice_number === inv; });
    if (res.ok && r) {
      r.followup = r.followup || {};
      r.followup.count = (r.followup.count || 0) + 1; r.followup.last_at = new Date().toISOString(); r.followup.channel = channel; r.followup.outcome = outcome;
      r.followup.promised_date = promised || null; r.followup.promise_missed = false;
      r.followup.by_name = (typeof currentUser !== 'undefined' && currentUser && currentUser.name) || 'you';
      if (cell) cell.innerHTML = _scuFuText(r);
      var row = document.querySelector('[data-testid="scu-row-' + inv + '"]'); if (row) row.style.background = '';
    } else if (cell) {
      cell.innerHTML = '<span style="color:#B42318">' + _scuEsc(d.detail || 'Could not save') + '</span>';
    }
  } catch (e) { if (cell) cell.innerHTML = '<span style="color:#B42318">Could not save</span>'; }
}

function _scuFuText(r) {
  var fu = r.followup || {};
  if (!fu.count) return '<span style="color:#94A3B8">not contacted</span>';
  var days = fu.last_at ? Math.floor((Date.now() - new Date(fu.last_at).getTime()) / 86400000) : null;
  var oc = { reached: 'reached', no_answer: 'no answer', promised: 'promised', will_close: 'will close', paid: 'paid', wrong_number: 'wrong number', reminder_sent: 'reminder sent' }[fu.outcome] || '';
  var ocCol = fu.outcome === 'no_answer' ? '#6B7280' : fu.outcome === 'will_close' ? '#7F1D1D' : fu.outcome === 'paid' ? '#0369A1' : '#166534';
  var line = '<span style="color:' + (days != null && days < 7 ? '#166534' : '#475569') + '">' + (fu.channel === 'whatsapp' ? 'WhatsApp' : fu.channel === 'visit' ? 'Visit' : 'Call') + ' ' + (days == null ? '' : days === 0 ? 'today' : days === 1 ? 'yesterday' : days + ' d ago') + (fu.by_name ? ' · ' + _scuEsc(fu.by_name) : '') + ' · ' + fu.count + '×</span>' +
    (oc && fu.outcome !== 'promised' ? ' <span style="color:' + ocCol + ';font-weight:700">· ' + oc + '</span>' : '');
  if (fu.promised_date) {
    line += fu.promise_missed
      ? '<div data-testid="scu-promise-missed-' + _scuEsc(r.invoice_number) + '" style="color:#B42318;font-weight:800"><i class="fas fa-triangle-exclamation"></i> promise missed — was due ' + _scuDate(fu.promised_date) + '</div>'
      : '<div data-testid="scu-promise-' + _scuEsc(r.invoice_number) + '" style="color:#B45309;font-weight:700">promised to pay ' + _scuDate(fu.promised_date) + '</div>';
  }
  return line;
}

// pt.392 — Collections trend: recovered overdue AED per store, point per report upload
async function _scuLoadTrend() {
  var el = document.getElementById('scu-trend'); if (!el) return;
  if (!_scu.trend) {
    try {
      var res = await fetch(API + '/scheme-trend?weeks=26');
      if (!res.ok) { el.innerHTML = '<p style="color:#94A3B8;font-size:12px">Trend not available for your role.</p>'; return; }
      _scu.trend = await res.json();
    } catch (e) { el.innerHTML = ''; return; }
  }
  var t = _scu.trend, series = t.series || [];
  if (!series.length) { el.innerHTML = '<p style="color:#94A3B8;font-size:12px">No trend points yet — the first point is taken with the next report upload.</p>'; return; }
  var dates = []; series.forEach(function (sr) { sr.points.forEach(function (p) { if (dates.indexOf(p.as_of) < 0) dates.push(p.as_of); }); }); dates.sort();
  var palette = ['#9D174D', '#1D4ED8', '#047857', '#B45309', '#6D28D9', '#0E7490', '#BE123C'];
  var html = '<div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start">' +
    '<div style="flex:2;min-width:360px;height:220px;position:relative"><canvas id="scu-trend-canvas" data-testid="scu-trend-canvas"></canvas></div>' +
    '<div style="flex:1;min-width:300px"><table data-testid="scu-trend-table" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#64748b;text-align:left"><th style="position:static;padding:4px 6px">Store</th><th style="position:static;padding:4px 6px;text-align:right">Overdue now</th><th style="position:static;padding:4px 6px;text-align:right">Recovered (last report)</th><th style="position:static;padding:4px 6px;text-align:right">Overdue AED vs previous</th></tr></thead><tbody>';
  series.forEach(function (sr) {
    var pts = sr.points, l = pts[pts.length - 1], prev = pts.length > 1 ? pts[pts.length - 2] : null;
    var delta = prev ? l.overdue_amount - prev.overdue_amount : null;
    html += '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 6px;font-weight:700">' + _scuEsc(sr.branch) + '</td><td style="padding:4px 6px;text-align:right">' + _scuNum(l.overdue) + ' · AED ' + _scuNum(l.overdue_amount) + '</td>' +
      '<td style="padding:4px 6px;text-align:right;color:#166534;font-weight:700">' + (l.recovered ? _scuNum(l.recovered) + ' · AED ' + _scuNum(l.recovered_amount) : '—') + '</td>' +
      '<td style="padding:4px 6px;text-align:right;color:' + (delta == null ? '#94A3B8' : delta > 0 ? '#B42318' : '#166534') + ';font-weight:700">' + (delta == null ? 'first point' : (delta > 0 ? '+' : '−') + 'AED ' + _scuNum(Math.abs(delta))) + '</td></tr>';
  });
  html += '</tbody></table>' + (dates.length < 2 ? '<div style="font-size:11px;color:#64748b;margin-top:6px" data-testid="scu-trend-note">Only one point so far (' + _scuDate(dates[0]) + ') — recovery shows from the next weekly upload onwards.</div>' : '') + '</div></div>';
  el.innerHTML = html;
  if (typeof Chart === 'undefined') return;
  var ctx = document.getElementById('scu-trend-canvas'); if (!ctx) return;
  if (_scu.trendChart) { try { _scu.trendChart.destroy(); } catch (e) { /* ignore */ } }
  var totals = dates.map(function (dt) { var sum = 0; series.forEach(function (sr) { sr.points.forEach(function (p) { if (p.as_of === dt) sum += p.overdue_amount || 0; }); }); return Math.round(sum); });
  var ds = series.map(function (sr, i) {
    return { type: 'bar', label: sr.branch + ' recovered', backgroundColor: palette[i % palette.length], data: dates.map(function (dt) { var p = sr.points.find(function (x) { return x.as_of === dt; }); return p ? Math.round(p.recovered_amount || 0) : 0; }), yAxisID: 'y', borderRadius: 3 };
  });
  ds.push({ type: 'line', label: 'Total overdue AED', data: totals, borderColor: '#1A1A2E', backgroundColor: '#1A1A2E', borderWidth: 2, pointRadius: 3, tension: 0.25, yAxisID: 'y1' });
  _scu.trendChart = new Chart(ctx, { data: { labels: dates.map(function (d) { return _scuDate(d); }), datasets: ds },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } }, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': AED ' + Number(c.raw).toLocaleString(); } } } },
      scales: { y: { beginAtZero: true, suggestedMax: 1000, title: { display: true, text: 'Recovered AED', font: { size: 10 } }, ticks: { font: { size: 10 }, precision: 0 } }, y1: { position: 'right', beginAtZero: true, grid: { drawOnChartArea: false }, title: { display: true, text: 'Overdue AED', font: { size: 10 } }, ticks: { font: { size: 10 } } }, x: { ticks: { font: { size: 10 } } } } } });
}

async function _scuRenderWeekly() {
  var el = document.getElementById('scu-weekly'); if (!el) return;
  try {
    var res = await fetch(API + '/excel-upload/pending-alert/scheme-weekly/status');
    if (!res.ok) { el.innerHTML = ''; return; }
    var w = await res.json();
    var who = (w.recipients || []).map(function (r) { return _scuEsc(r.name || r.employee_id) + ' (' + _scuEsc(r.employee_id) + ')'; }).join(', ') || 'nobody';
    var lr = w.last_run && !w.last_run.dry_run ? w.last_run : null;
    el.innerHTML = '<i class="fab fa-whatsapp" style="color:#25D366;margin-right:4px"></i><b>Monday 14:00 reminder</b>' + (w.enabled ? '' : ' <span style="color:#B42318;font-weight:700">(OFF)</span>') +
      ' — if this week\'s report is still not uploaded, ' + who + ' get a WhatsApp + in-app nudge (recipients are managed on Sales Analysis). ' +
      (w.check && w.check.uploaded_this_week ? '<span style="color:#166534;font-weight:700">This week\'s report is in — no reminder needed.</span>' : '<span style="color:#B42318;font-weight:700">Not uploaded yet this week — the reminder would go out Monday 14:00.</span>') +
      (lr ? ' <span style="color:#64748b" data-testid="scu-weekly-last">· last run ' + _scuDT(lr.at) + (lr.skipped ? ' — ' + _scuEsc(lr.skipped) : ' — sent to ' + (lr.recipients || []).length) + '</span>' : '') +
      ' <button onclick="_scuWeeklyPreview()" data-testid="scu-weekly-preview" style="margin-left:6px;background:#fff;color:#166534;border:1.5px solid #86efac;padding:2px 10px;border-radius:999px;cursor:pointer;font-size:10px;font-weight:700">Preview message</button>' +
      '<div id="scu-weekly-box" data-testid="scu-weekly-box"></div>';
  } catch (e) { el.innerHTML = ''; }
}

async function _scuWeeklyPreview() {
  var box = document.getElementById('scu-weekly-box'); if (!box) return;
  box.innerHTML = '<span style="color:#64748b;font-size:11px">Preparing…</span>';
  try {
    var res = await fetch(API + '/excel-upload/pending-alert/scheme-weekly/run?dry_run=true', { method: 'POST' });
    var d = await res.json();
    if (!res.ok) { box.innerHTML = '<span style="color:#B42318;font-size:11px">' + _scuEsc(d.detail || 'Could not preview') + '</span>'; return; }
    box.innerHTML = d.message ? '<pre data-testid="scu-weekly-message" style="white-space:pre-wrap;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px 10px;font-size:11.5px;margin:6px 0 0;font-family:inherit">' + _scuEsc(d.message) + '</pre>' : '<span style="color:#166534;font-size:11px">' + _scuEsc(d.skipped || 'Nothing to send') + '</span>';
  } catch (e) { box.innerHTML = ''; }
}

function _scuRenderFresh(up, canUpload) {
  var el = document.getElementById('scu-fresh'); if (!el) return;
  if (!up || !up.last) {
    el.innerHTML = '<div class="card" style="border-left:4px solid #B45309;background:#FFFBEB;padding:12px 16px;font-size:13px;color:#7C2D12" data-testid="scu-fresh-none"><b>No scheme report uploaded yet.</b> ' + (canUpload ? 'Upload the POS Installment Report below — it feeds scheme targets, the Monday payout sheet and this list.' : 'Head office uploads the POS Installment Report weekly.') + '<div id="scu-uploaders" style="font-size:11.5px;color:#64748b;margin-top:4px"></div></div>';
    _scuRenderUploaders();
    return;
  }
  var days = up.days_since_last, stale = up.stale;
  var col = stale ? '#B42318' : days >= 4 ? '#B45309' : '#166534', bg = stale ? '#FEF2F2' : days >= 4 ? '#FFFBEB' : '#F0FDF4';
  var l = up.last;
  el.innerHTML = '<div class="card" style="border-left:4px solid ' + col + ';background:' + bg + ';padding:12px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between" data-testid="scu-fresh-banner">' +
    '<div style="font-size:13px;color:#1A1A2E"><i class="fas fa-cloud-arrow-up" style="color:' + col + ';margin-right:6px"></i><b>Scheme data last uploaded:</b> <span data-testid="scu-last-at" style="color:' + col + ';font-weight:700">' + _scuDT(l.uploaded_at) + ' (' + _scuAgo(l.uploaded_at) + ')' + (l.writing ? ' · ⏳ still writing' : '') + (l.failed ? ' · ✗ write failed — upload again' : '') + '</span>' +
      ' — report as of <b>' + _scuDate(l.report_as_of) + '</b> · ' + _scuNum(l.rows) + ' rows · by ' + _scuEsc(l.uploaded_by_name || l.uploaded_by || '') + (l.filename ? ' · <span style="color:#64748b">' + _scuEsc(l.filename) + '</span>' : '') +
      (stale ? '<div style="margin-top:4px;color:#B42318;font-weight:700" data-testid="scu-stale-msg">Stale — ' + days + ' days since the last upload (expected weekly, before the Monday payout). Overdue days and amounts below are only as good as the last report.</div>' : '') +
    '</div>' +
    (stale && canUpload ? '<button onclick="document.getElementById(\'scu-upload-card\').scrollIntoView({behavior:\'smooth\',block:\'center\'});document.getElementById(\'scu-file\').click()" data-testid="scu-upload-now" style="background:#9D174D;color:#fff;border:0;padding:8px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Upload this week\'s report</button>' : '') +
    '<div id="scu-uploaders" style="flex-basis:100%;font-size:11.5px;color:#64748b"></div>' +
    (canUpload ? '<div id="scu-weekly" data-testid="scu-weekly" style="flex-basis:100%;font-size:11.5px;color:#475569;border-top:1px dashed #E2E8F0;padding-top:6px;margin-top:2px"></div>' : '') +
    '</div>';
  if (canUpload) _scuRenderWeekly();
  _scuRenderUploaders();
}

// pt.395 — who may load customer data (this report + the CRM customer import); admins can change the list
async function _scuRenderUploaders() {
  var el = document.getElementById('scu-uploaders'); if (!el) return;
  try {
    var r = await fetch(API + '/customer-data/uploaders'); if (!r.ok) return;
    var d = await r.json(); _scu.uploaders = d;
    if (d.can_review) _scuRenderHO();
    var names = (d.uploaders || []).map(function (u) { return _scuEsc(_scuFirst(u.name) || u.employee_id) + ' (' + _scuEsc(u.employee_id) + ')'; }).join(', ');
    el.innerHTML = '<span data-testid="scu-uploaders"><i class="fas fa-user-lock" style="margin-right:4px;color:#9D174D"></i>Customer-data uploads (this report + CRM import) are done by <b>' + (names || 'admins only') + '</b>' +
      (d.can_manage ? ' · <button onclick="_scuManageUploaders()" data-testid="scu-uploaders-manage" style="background:#fff;color:#9D174D;border:1px solid #9D174D;padding:1px 9px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Manage</button>' : '') + '</span>';
  } catch (e) { /* optional strip */ }
}
// pt.396 — HO review: store-level access trail + the two automatic nudges (store-head digest 10:30, uploader reminder)
var _scuHoOpen = false;
function _scuToggleHO() { _scuHoOpen = !_scuHoOpen; var b = document.getElementById('scu-ho-body'); if (b) b.style.display = _scuHoOpen ? '' : 'none'; var t = document.querySelector('[data-testid="scu-ho-toggle"]'); if (t) t.textContent = _scuHoOpen ? 'Hide' : 'Show'; if (_scuHoOpen && !_scu.hoLoaded) _scuLoadHO(); }
function _scuRenderHO() {
  var el = document.getElementById('scu-ho'); if (!el || el.innerHTML) return;
  el.innerHTML = '<div class="card" style="padding:14px 18px" data-testid="scu-ho-card"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">' +
    '<div><div style="font-weight:800;color:#1A1A2E"><i class="fas fa-user-shield" style="color:#9D174D;margin-right:6px"></i>Store-level access &amp; automatic nudges <span style="font-size:11px;color:#94A3B8;font-weight:600">(head office)</span></div>' +
    '<div style="font-size:12px;color:#64748b">Who viewed or exported which filtered customer list (store heads &amp; store-scoped staff, last 30 days) · 10:30 store-head digest · CRM uploader reminder.</div></div>' +
    '<button onclick="_scuToggleHO()" data-testid="scu-ho-toggle" style="background:#fff;color:#475569;border:1.5px solid #e2e8f0;padding:4px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Show</button></div>' +
    '<div id="scu-ho-body" style="margin-top:10px;display:none"></div></div>';
}
function _scuWhen(iso) { if (!iso) return '—'; var d = new Date(iso); return isNaN(d) ? String(iso).slice(0, 16) : d.toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }); }
async function _scuLoadHO() {
  var b = document.getElementById('scu-ho-body'); if (!b) return;
  b.innerHTML = '<div style="color:#94A3B8;font-size:12px">Loading…</div>';
  try {
    var rs = await Promise.all([fetch(API + '/customer-data/access-log?days=30&limit=60'), fetch(API + '/customer-data/store-head-digest/status'), fetch(API + '/customer-data/uploader-reminder/status')]);
    var log = rs[0].ok ? await rs[0].json() : { rows: [], summary: [] }, dg = rs[1].ok ? await rs[1].json() : null, ur = rs[2].ok ? await rs[2].json() : null;
    _scu.hoLoaded = true;
    var h = '';
    h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">';
    // digest
    h += '<div data-testid="scu-ho-digest" style="border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;font-size:12px"><div style="font-weight:800;color:#1A1A2E;margin-bottom:4px"><i class="fab fa-whatsapp" style="color:#25D366;margin-right:5px"></i>Store-head digest · 10:30 UAE daily</div>';
    if (dg) {
      var recs = (dg.preview && dg.preview.recipients) || [];
      h += '<div style="color:#475569">' + recs.length + ' store head' + (recs.length === 1 ? '' : 's') + ' · sent today: ' + ((dg.sent_today || []).length ? dg.sent_today.join(', ') : 'none yet') + '</div>';
      h += recs.map(function (r) { var c = r.counts || {}; return '<div style="margin-top:4px;color:#334155">• <b>' + _scuEsc(_scuFirst(r.name)) + '</b> (' + _scuEsc(r.employee_id) + ') ' + _scuEsc((r.stores || []).join(' + ')) + ' — due today ' + ((c.due_today || {}).n || 0) + ' · overdue ' + ((c.overdue || {}).n || 0) + ' (AED ' + _scuNum((c.overdue || {}).amount) + ') · missed ' + ((c.missed || {}).n || 0) + (r.whatsapp && r.whatsapp !== 'dry run' ? ' <span style="color:#94A3B8">· ' + _scuEsc(r.whatsapp) + '</span>' : '') + (r.mobile ? '' : ' <span style="color:#B42318">· no mobile</span>') + '</div>'; }).join('');
      h += '<button onclick="_scuDigestNow()" data-testid="scu-ho-digest-now" style="margin-top:8px;background:#1A1A2E;color:#fff;border:0;padding:5px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Send now (today\'s digest)</button>';
    } else h += '<div style="color:#94A3B8">Not available</div>';
    h += '</div>';
    // uploader reminder
    h += '<div data-testid="scu-ho-uploader" style="border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;font-size:12px"><div style="font-weight:800;color:#1A1A2E;margin-bottom:4px"><i class="fas fa-file-import" style="color:#9D174D;margin-right:5px"></i>CRM customer-file reminder · daily check, one nudge per 7 days</div>';
    if (ur) {
      var stale = (ur.status && ur.status.stale) || [];
      h += '<div style="color:#475569">To: ' + ((ur.recipients || []).map(function (p) { return _scuEsc(_scuFirst(p.name)) + ' (' + _scuEsc(p.employee_id) + ')'; }).join(', ') || 'nobody configured') + (ur.nudged_recently ? ' · nudged in the last 7 days' : '') + '</div>';
      h += ((ur.status && ur.status.stores) || []).map(function (x) { return '<div style="margin-top:3px;color:' + (x.stale ? '#B42318' : '#334155') + '">• ' + _scuEsc(x.store) + ': ' + (x.last_file ? 'last file ' + _scuWhen(x.last_file).slice(0, 5) + ' (' + x.days + 'd ago)' : 'no file yet') + ' · ' + _scuNum(x.customers) + ' customers' + (x.stale ? ' · <b>stale</b>' : '') + '</div>'; }).join('');
      h += '<div style="margin-top:6px;color:#64748b">' + (ur.would_send ? stale.length + ' store' + (stale.length === 1 ? '' : 's') + ' would be nudged' : 'Nothing to send — every store has a file within 7 days') + '</div>';
    } else h += '<div style="color:#94A3B8">Not available</div>';
    h += '</div></div>';
    // access trail
    h += '<div style="font-weight:800;color:#1A1A2E;margin-bottom:6px;font-size:13px">Access trail — last 30 days <span style="font-weight:600;color:#94A3B8;font-size:11px">(' + _scuNum(log.total) + ' entries)</span></div>';
    if (!(log.summary || []).length) h += '<div data-testid="scu-ho-log-empty" style="color:#94A3B8;font-size:12px">No store-level views or exports recorded yet.</div>';
    else {
      h += '<div style="overflow-x:auto"><table data-testid="scu-ho-log-summary" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:5px 8px">Person</th><th style="padding:5px 8px">Stores</th><th style="padding:5px 8px;text-align:right">Views</th><th style="padding:5px 8px;text-align:right">Exports</th><th style="padding:5px 8px;text-align:right">Rows exported</th><th style="padding:5px 8px">Last</th></tr></thead><tbody>' +
        log.summary.map(function (r) { return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:5px 8px"><b>' + _scuEsc(r.name || r.employee_id) + '</b> <span style="color:#94A3B8">' + _scuEsc(r.employee_id) + (r.store_head ? ' · store head' : '') + '</span></td><td style="padding:5px 8px">' + _scuEsc((r.stores || []).join(', ')) + '</td><td style="padding:5px 8px;text-align:right">' + _scuNum(r.views) + '</td><td style="padding:5px 8px;text-align:right;color:' + (r.exports ? '#B45309' : '#334155') + ';font-weight:' + (r.exports ? '800' : '500') + '">' + _scuNum(r.exports) + '</td><td style="padding:5px 8px;text-align:right">' + _scuNum(r.rows_exported) + '</td><td style="padding:5px 8px;color:#64748b">' + _scuWhen(r.last) + '</td></tr>'; }).join('') + '</tbody></table></div>';
      h += '<details style="margin-top:8px"><summary data-testid="scu-ho-log-recent-toggle" style="cursor:pointer;font-size:12px;color:#475569;font-weight:700">Recent entries (' + (log.rows || []).length + ')</summary><div style="overflow-x:auto;margin-top:6px"><table data-testid="scu-ho-log-recent" style="width:100%;border-collapse:collapse;font-size:11.5px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:4px 8px">When (UAE)</th><th style="padding:4px 8px">Who</th><th style="padding:4px 8px">Module</th><th style="padding:4px 8px">Action</th><th style="padding:4px 8px">Store</th><th style="padding:4px 8px">Filter</th><th style="padding:4px 8px;text-align:right">Rows</th></tr></thead><tbody>' +
        (log.rows || []).map(function (r) { var f = Object.keys(r.filters || {}).map(function (k) { return k + '=' + r.filters[k]; }).join(' · '); return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 8px;color:#64748b">' + _scuWhen(r.at) + '</td><td style="padding:4px 8px">' + _scuEsc(r.name || r.employee_id) + '</td><td style="padding:4px 8px">' + (r.module === 'crm' ? 'CRM' : 'Scheme') + '</td><td style="padding:4px 8px;font-weight:800;color:' + (r.action === 'export' ? '#B45309' : '#334155') + '">' + _scuEsc(r.action) + '</td><td style="padding:4px 8px">' + _scuEsc((r.stores || []).join(', ')) + '</td><td style="padding:4px 8px;color:#475569">' + _scuEsc(f || '—') + '</td><td style="padding:4px 8px;text-align:right">' + _scuNum(r.rows) + (r.total && r.total !== r.rows ? ' <span style="color:#94A3B8">/ ' + _scuNum(r.total) + '</span>' : '') + '</td></tr>'; }).join('') + '</tbody></table></div></details>';
    }
    b.innerHTML = h;
  } catch (e) { b.innerHTML = '<div style="color:#B42318;font-size:12px">Could not load: ' + _scuEsc(e.message) + '</div>'; }
}
async function _scuDigestNow() {
  if (!confirm('Send today\'s scheme digest to every store head now (WhatsApp + in-app)? Heads who already received it today are skipped.')) return;
  try {
    var r = await fetch(API + '/customer-data/store-head-digest/run-now?dry_run=false', { method: 'POST' });
    var d = await r.json();
    if (!r.ok) { alert('Error: ' + (d.detail || 'failed')); return; }
    alert('Digest: ' + (d.recipients || []).map(function (x) { return _scuFirst(x.name) + ' — ' + x.whatsapp; }).join('\n'));
    _scu.hoLoaded = false; _scuLoadHO();
  } catch (e) { alert('Error: ' + e.message); }
}
async function _scuManageUploaders() {
  var cur = ((_scu.uploaders || {}).uploaders || []).map(function (u) { return u.employee_id; }).join(', ');
  var v = prompt('Employee IDs allowed to upload customer data (CRM import + scheme report), comma-separated.\nAdmins can always upload; store heads (view-only) cannot be added.', cur);
  if (v == null) return;
  var ids = v.split(/[,\s]+/).map(function (x) { return x.trim(); }).filter(Boolean);
  try {
    var r = await fetch(API + '/customer-data/uploaders', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ids: ids }) });
    var d = await r.json();
    if (!r.ok) { alert('Error: ' + (d.detail || 'Could not save')); return; }
    _scuRenderUploaders();
  } catch (e) { alert('Error: ' + e.message); }
}

function _scuRenderUpload(up, canUpload) {
  var el = document.getElementById('scu-upload-wrap'); if (!el) return;
  if (!canUpload) { el.innerHTML = ''; return; }
  var hist = (up && up.recent) || [];
  var rows = hist.map(function (b) {
    return '<tr><td style="padding:4px 8px;white-space:nowrap">' + _scuDT(b.uploaded_at) + '</td><td style="padding:4px 8px">' + _scuEsc(b.uploaded_by_name || b.uploaded_by || '') + '</td><td style="padding:4px 8px;color:#64748b">' + _scuEsc(b.filename || '') + '</td>' +
      '<td style="padding:4px 8px;text-align:right">' + _scuNum(b.rows) + '</td><td style="padding:4px 8px;text-align:right">' + _scuNum(b.added) + ' / ' + _scuNum(b.updated) + '</td><td style="padding:4px 8px;white-space:nowrap">' + _scuDate(b.report_as_of) + '</td>' +
      '<td style="padding:4px 8px;color:#B45309;white-space:nowrap">' + (b.unmatched_count ? b.unmatched_count + ' seller(s) not linked' : '') + ' <button title="Delete this upload from the history" data-testid="scu-hist-del-' + b.batch_id + '" onclick="_scuDeleteBatch(\'' + b.batch_id + '\',\'' + _scuEsc(b.filename || '').replace(/'/g, '') + '\')" style="background:none;border:1px solid #FCA5A5;color:#B91C1C;border-radius:6px;padding:1px 6px;cursor:pointer;font-size:11px;margin-left:6px"><i class="fas fa-trash"></i></button></td></tr>';
  }).join('');
  el.innerHTML = '<div class="card" id="scu-upload-card" data-testid="scu-upload-card" style="border:2px solid #9D174D;background:linear-gradient(135deg,#FDF2F8,#fff)">' +
    '<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">' +
      '<div style="flex:1;min-width:300px"><h3 style="color:#9D174D;margin:0 0 6px">Upload Scheme Installment Report (POS export)</h3>' +
        '<p style="color:#666;font-size:13px;margin:0 0 10px" data-testid="scu-upload-merge-note">Upload the POS <b>INSTALLMENT REPORT</b> exactly as exported — for <b>all running schemes</b> (every status) — every week before the Monday payout. <b>Every upload is merged</b>: rows are matched by Invoice No., so new scheme customers are added and existing ones get their instalments paid, paid amount, next due date and status refreshed — a customer who was 3 months overdue and pays today moves back to <i>Active</i> on the next upload. Nothing is ever removed, and every payment step is kept (see <b>Paid since last report</b>).</p>' +
        '<div class="file-drop" id="scu-drop" data-testid="scu-drop" onclick="document.getElementById(\'scu-file\').click()">Click to select the Installment Report Excel</div>' +
        '<input type="file" id="scu-file" data-testid="scu-file" accept=".xlsx,.xls,.xlsm" style="display:none" onchange="_scuPick(this)">' +
        '<button class="btn btn-primary" id="scu-upload-btn" data-testid="scu-upload-btn" onclick="_scuUpload()" disabled style="background:#9D174D">Upload Installment Report</button>' +
        '<div class="result" id="scu-result" data-testid="scu-result"></div></div>' +
      '<div style="flex:1;min-width:320px"><div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px"><div style="font-size:11px;color:#475569;letter-spacing:1px;font-weight:700;text-transform:uppercase">Upload history</div>' +
        '<button onclick="_scuCleanRepeats()" data-testid="scu-clean-repeats" title="Remove uploads that only re-loaded a report already in the history" style="margin-left:auto;background:#fff;color:#475569;border:1.5px solid #e2e8f0;padding:3px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fas fa-broom" style="margin-right:4px"></i>Clean repeats</button>' +
        (false && _scuIsOwner() ? '<button onclick="_scuWipe()" data-testid="scu-wipe" title="Remove every upload and every scheme customer — start again with one fresh report" style="background:#fff;color:#B91C1C;border:1.5px solid #FCA5A5;padding:3px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fas fa-radiation" style="margin-right:4px"></i>Wipe everything</button>' : '') + '</div>' +
        '<div style="font-size:11px;color:#64748b;margin:-2px 0 6px" data-testid="scu-dup-note">The same file cannot be uploaded twice — the upload is refused with the date it was first loaded.</div>' +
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
        '<td style="padding:4px 8px;color:#B45309;white-space:nowrap">' + (b.writing ? '<span data-testid="scu-hist-writing-' + b.batch_id + '">⏳ writing…</span> ' : '') + (b.failed ? '<span style="color:#B91C1C" title="' + _scuEsc(b.failed) + '">✗ failed — upload again</span> ' : '') + (b.unmatched_count ? b.unmatched_count + ' seller(s) not linked' : '') + ' <button title="Delete this upload from the history" data-testid="scu-hist-del-' + b.batch_id + '" onclick="_scuDeleteBatch(\'' + b.batch_id + '\',\'' + _scuEsc(b.filename || '').replace(/'/g, '') + '\')" style="background:none;border:1px solid #FCA5A5;color:#B91C1C;border-radius:6px;padding:1px 6px;cursor:pointer;font-size:11px;margin-left:6px"><i class="fas fa-trash"></i></button></td></tr>';
    }).join('');
    var btn = document.querySelector('[data-testid="scu-hist-more"]'); if (btn) btn.remove();
  } catch (e) { /* ignore */ }
}

function _scuPick(inp) {
  var drop = document.getElementById('scu-drop'), btn = document.getElementById('scu-upload-btn');
  if (inp.files && inp.files.length) { drop.textContent = inp.files[0].name; drop.classList.add('has-file'); btn.disabled = false; btn.textContent = 'Upload Installment Report'; }
  var r = document.getElementById('scu-result'); if (r) { r.className = 'result'; r.innerHTML = ''; }   // pt.599 — a new file is always checked first
}

// pt.599 — the file is checked first (newest paid date, saved-as-of date, counts); nothing is saved until Save report
async function _scuUpload() {
  var input = document.getElementById('scu-file'), result = document.getElementById('scu-result'), btn = document.getElementById('scu-upload-btn');
  if (!input.files.length) return;
  btn.disabled = true; btn.innerHTML = '<span class="loading"></span> Checking...';
  var fd = new FormData(); fd.append('file', input.files[0]);
  try {
    var res = await fetch(API + '/scheme-enrolments/upload?preview=true&uploaded_by=' + encodeURIComponent(_scuEid()), { method: 'POST', body: fd });
    var d = await res.json();
    if (res.ok && d.preview) {
      result.className = 'result show'; result.innerHTML = schemeCheckHtml(d, '_scuSave()', '_scuCancel()', 'scu-check');
      btn.textContent = 'Checked — Save or Cancel below';
      return;
    }
    result.className = 'result show error'; result.textContent = 'Error: ' + (d.detail || d.message || 'Could not read the file');
  } catch (e) { result.className = 'result show error'; result.textContent = 'Error: ' + e.message; }
  _scuCancel(true);
}

function _scuCancel(keepResult) {
  var r = document.getElementById('scu-result'); if (r && !keepResult) { r.className = 'result'; r.innerHTML = ''; }
  var b2 = document.getElementById('scu-upload-btn'); if (b2) { b2.disabled = true; b2.textContent = 'Upload Installment Report'; }
  var i2 = document.getElementById('scu-file'); if (i2) i2.value = '';
  var drop = document.getElementById('scu-drop'); if (drop) { drop.textContent = 'Click to select the Installment Report Excel'; drop.classList.remove('has-file'); }
}

async function _scuSave() {
  var input = document.getElementById('scu-file'), result = document.getElementById('scu-result'), btn = document.getElementById('scu-upload-btn');
  if (!input.files.length) return;
  btn.disabled = true; btn.innerHTML = '<span class="loading"></span> Saving...';
  result.className = 'result show'; result.textContent = 'Saving the report…';
  var fd = new FormData(); fd.append('file', input.files[0]);
  try {
    var res = await fetch(API + '/scheme-enrolments/upload?uploaded_by=' + encodeURIComponent(_scuEid()), { method: 'POST', body: fd });
    var d = await res.json();
    if (res.ok && d.success) {
      var txt = 'Merged ' + d.rows + ' rows: ' + d.added + ' new scheme customer' + (d.added === 1 ? '' : 's') + ' · ' + (d.changed || 0) + ' existing refreshed (' + (d.paid_progress || 0) + ' paid since the last report' + (d.paid_progress_amount ? ', AED ' + _scuNum(d.paid_progress_amount) : '') + (d.recovered_from_overdue ? ', ' + d.recovered_from_overdue + ' were overdue' : '') + ') · ' + (d.unchanged || 0) + ' unchanged' + (d.not_in_file ? ' · ' + d.not_in_file + ' customers not in this file were kept' : '') + ' · pending ' + d.pending + ' · fund withdraw ' + d.withdrawn +
        (d.closed ? ' · fund transfer (closed) ' + d.closed : '') + (d.completed ? ' · completed ' + d.completed : '') +
        (d.joining_from ? ' · joined ' + _scuDate(d.joining_from) + ' → ' + _scuDate(d.joining_to) : '') + ' · overdue now ' + (d.overdue || 0) + (d.overdue_three_months_plus ? ' (' + d.overdue_three_months_plus + ' unpaid 3+ months)' : '');
      if (d.unmatched && d.unmatched.length) txt += ' · ⚠ ' + d.unmatched.length + ' seller name(s) not linked: ' + d.unmatched.slice(0, 5).map(function (u) { return u.name; }).join(', ') + (d.unmatched.length > 5 ? '…' : '') + ' — fix in Salesperson Linking and re-upload';
      if (d.filtered_export && d.warning) txt = '⚠ ' + d.warning + ' — ' + txt;  // pt.486 — Overdue-only export
      if (d.queued) txt += ' · ⏳ large report: ' + (d.changed + d.added) + ' changed rows are still being written in the background (about ' + (d.eta_seconds || 60) + ' s) — this page refreshes itself when that is done';
      result.className = 'result show ' + (d.filtered_export ? 'error' : 'success'); result.textContent = txt;
      if (window.aiUploadSummaryBox) aiUploadSummaryBox(result, 'scheme_report', d.batch_id);  // pt.460 — Claude's plain-English note
      _scu.offset = 0;
      // pt.455 — a queued (large) upload is not in the list / header / KPIs yet: poll until its history row stops
      // "writing", showing the countdown, then redraw everything. Before, the page redrew at once and looked stale.
      var fresh = await _scuFetch();
      if (d.queued) {
        var waited = 0, eta = d.eta_seconds || 60;
        while (waited < 180) {
          var last = fresh && fresh.upload && fresh.upload.last;
          if (last && last.batch_id === d.batch_id && !last.writing) break;
          if (last && last.batch_id === d.batch_id && last.failed) break;
          result.textContent = txt.replace(/ — this page refreshes itself.*$/, '') + ' — writing… ' + Math.max(0, eta - waited) + ' s left';
          await new Promise(function (r) { setTimeout(r, 3000); }); waited += 3;
          fresh = await _scuFetch();
        }
        var fin = fresh && fresh.upload && fresh.upload.last;
        if (fin && fin.batch_id === d.batch_id && fin.failed) { result.className = 'result show error'; txt = 'The upload could not be written: ' + fin.failed + ' — please upload the file again.'; }
        else if (fin && fin.batch_id === d.batch_id) { txt = txt.replace(/ · ⏳ large report:.*$/, '') + ' · ✓ all rows written — list, totals and history are up to date'; }
        result.textContent = txt;
      }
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
      kpi('Paid since last report' + (d.latest_report && d.latest_report.as_of ? ' <span style="font-weight:600;text-transform:none;letter-spacing:0">(' + _scuDate(d.latest_report.as_of) + ')</span>' : ''), _scuNum((d.fu_counts || {}).paid_recent || 0) + ' <span style="font-size:11px;color:#6B7280;font-weight:600">customer' + (((d.fu_counts || {}).paid_recent || 0) === 1 ? '' : 's') + (d.latest_report && d.latest_report.paid_progress_amount ? ' · AED ' + _scuNum(d.latest_report.paid_progress_amount) : '') + (d.latest_report && d.latest_report.recovered_from_overdue ? ' · ' + d.latest_report.recovered_from_overdue + ' back from overdue' : '') + '</span>', '#0F766E', 'scu-kpi-paid-recent') +
      kpi('Balance to collect', 'AED ' + _scuNum(t.balance), '#0369A1', 'scu-kpi-balance') + '</div>';
  }
  var fuEl = document.getElementById('scu-fu-chips');
  if (fuEl) {
    var fc = d.fu_counts || {};
    var defs = [['paid_recent', 'Paid since last report', '#0F766E'], ['part_paid', 'Part payments', '#B45309'], ['missed', 'Promise missed', '#B42318'], ['promised', 'Promised to pay', '#B45309'], ['no_answer', 'No answer', '#6B7280'], ['uncontacted', 'Overdue · not contacted', '#7F1D1D']];
    var chip = function (x) {
      var on = _scu.fu === x[0];
      return '<button onclick="_scuSet(\'fu\', _scu.fu === \'' + x[0] + '\' ? \'\' : \'' + x[0] + '\')" data-testid="scu-fu-chip-' + x[0] + '" style="border:1.5px dashed ' + (on ? x[2] : '#e2e8f0') + ';background:' + (on ? x[2] : '#fff') + ';color:' + (on ? '#fff' : '#1A1A2E') + ';padding:3px 10px;border-radius:999px;cursor:pointer;font-size:11.5px;font-weight:700">' + x[1] + ' <span style="opacity:.8;font-weight:600">' + _scuNum(fc[x[0]] || 0) + '</span></button>';
    };
    fuEl.innerHTML = '<span style="font-size:11px;color:#64748b;font-weight:700;margin-right:2px">Due dates:</span>' + _SCU_DUE_CHIPS.map(chip).join('') +
      '<span style="font-size:11px;color:#64748b;font-weight:700;margin:0 2px 0 10px">Payments &amp; follow-up:</span>' + defs.map(chip).join('') +
      (_scu.fu ? '<button onclick="_scuSet(\'fu\', \'\')" data-testid="scu-fu-clear" style="background:transparent;border:0;color:#B42318;cursor:pointer;font-size:11px;font-weight:700">× clear</button>' : '') +
      (d.can_assign_seller || (d.direct_count || 0) > 0 ? '<span style="font-size:11px;color:#64748b;font-weight:700;margin:0 2px 0 10px">Seller:</span>' +
        '<button onclick="_scuPickSeller(_scu.seller === \'direct\' ? \'\' : \'direct\')" data-testid="scu-direct-chip" title="Schemes whose POS invoice has no salesperson — credited to the store, not a seller' + (d.can_assign_seller ? '. Open to assign them' : '') + '" style="border:1.5px dashed ' + (_scu.seller === 'direct' ? '#92400E' : '#FCD34D') + ';background:' + (_scu.seller === 'direct' ? '#92400E' : '#FFFBEB') + ';color:' + (_scu.seller === 'direct' ? '#fff' : '#92400E') + ';padding:3px 10px;border-radius:999px;cursor:pointer;font-size:11.5px;font-weight:700">Direct · no salesperson <span style="opacity:.8;font-weight:600">' + _scuNum(d.direct_count || 0) + '</span></button>' : '');
  }
  var chips = document.getElementById('scu-chips');
  if (chips) {
    chips.innerHTML = _SCU_STATE_ORDER.filter(function (k) { return !(d.store_head && (k === 'open' || k === 'all')); }).map(function (k) {
      var n = k === 'all' ? d.all : k === 'open' ? t.open : (c[k] || 0);
      var label = k === 'all' ? 'All' : k === 'open' ? 'Running' : (L[k] || k);
      var on = _scu.state === k, col = _SCU_STATE_COLORS[k] || '#1A1A2E';
      return '<button onclick="_scuSet(\'state\',\'' + k + '\')" data-testid="scu-chip-' + k + '" style="border:1.5px solid ' + (on ? col : '#e2e8f0') + ';background:' + (on ? col : '#fff') + ';color:' + (on ? '#fff' : '#1A1A2E') + ';padding:4px 11px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">' + _scuEsc(label) + ' <span style="opacity:.8;font-weight:600">' + _scuNum(n) + '</span></button>';
    }).join('');
  }
}

// pt.492 — part payment: not a whole number of instalments (full ones counted, the extra carried forward), staff review
function _scuPartHtml(r, can) {
  var p = r && r.part_payment; if (!p) return '';
  var inv = _scuEsc(r.invoice_number);
  return '<div data-testid="scu-part-' + inv + '" title="AED ' + _scuNum(r.paid_amount) + ' paid on a AED ' + _scuNum(r.inst_amount) + ' instalment — only full instalments are counted" style="display:inline-block;margin-top:3px;background:#FEF3C7;color:#92400E;border-radius:6px;padding:2px 7px;font-size:10px;font-weight:800;white-space:normal;text-align:left;max-width:180px">Part payment · ' + p.times + '× instalment' +
    '<div style="font-weight:600">' + p.full + ' counted + AED ' + _scuNum(p.extra) + ' carried forward</div>' +
    (p.reviewed ? '<div data-testid="scu-part-reviewed-' + inv + '" style="color:#166534;font-weight:700"' + (p.note ? ' title="' + _scuEsc(p.note) + '"' : '') + '><i class="fas fa-check"></i> reviewed by ' + _scuEsc(p.reviewed_by || '') + '</div>'
      : can ? '<button onclick="_scuPartReview(\'' + inv + '\')" data-testid="scu-part-review-' + inv + '" style="margin-top:2px;background:#fff;color:#92400E;border:1px solid #F59E0B;padding:1px 8px;border-radius:999px;cursor:pointer;font-size:10px;font-weight:700">Mark reviewed</button>'
      : '<div style="color:#B45309;font-weight:600">waiting for staff review</div>') + '</div>';
}
async function _scuPartReview(inv) {
  var note = prompt('You checked this part payment with the store / customer. Add a short note (optional):', '');
  if (note === null) return;
  try {
    var res = await fetch(API + '/scheme-part-payments/' + encodeURIComponent(inv) + '/review', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ note: note }) });
    var d = await res.json().catch(function () { return {}; });
    if (!res.ok) { alert(d.detail || 'Could not save the review'); return; }
    var r = _scu.rows.find(function (x) { return x.invoice_number === inv; });
    if (r) r.part_payment = d.part_payment;
    var w = document.getElementById('scu-part-wrap-' + inv); if (w) w.innerHTML = _scuPartHtml(r, true);
  } catch (e) { alert('Could not save the review: ' + e.message); }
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
  if (d.filter_required) { el.innerHTML = '<div data-testid="scu-filter-required" style="text-align:center;padding:26px 16px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#475569"><i class="fas fa-filter" style="color:#9D174D;margin-right:6px"></i><b>Choose a filter to see your store\'s scheme customers</b><div style="font-size:12px;color:#64748b;margin-top:4px">Overdue · Due today · Due in 24 h · Due in 7 days · Stopped · Paid since last report · Promise missed · No answer — or search a customer / mobile / seller. Only the filtered list is shown and exported (' + _scuNum(d.all) + ' customers on record).</div></div>'; return; }
  if (!rows.length) { el.innerHTML = '<p style="color:#94A3B8;text-align:center;padding:24px" data-testid="scu-empty">No scheme customers match these filters.</p>'; return; }
  var h = '<div style="overflow:auto"><table data-testid="scu-table" style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr>' +
    _scuTh('Customer', 'customer') + _scuTh('Scheme', null) + _scuTh('Store', null) + _scuTh('Seller', 'seller') + _scuTh('Joined', 'joined') +
    _scuTh('Paid', 'paid_desc', 'right') + _scuTh('Paid AED', 'paid_amount', 'right') + _scuTh('Balance', 'balance', 'right') + _scuTh('Next due', 'next_due') +
    _scuTh('Months missed', 'months_missed', 'right') + _scuTh('Amount due', 'amount_due', 'right') + _scuTh('Status', 'due') + _scuTh('Contact', null) + '</tr></thead><tbody>';
  rows.forEach(function (r) {
    var col = _SCU_STATE_COLORS[r.state] || '#475569';
    var paidPct = r.total_n ? Math.min(100, Math.round((r.paid_n / r.total_n) * 100)) : 0;
    var missed = r.followup && r.followup.promise_missed;
    h += '<tr data-testid="scu-row-' + _scuEsc(r.invoice_number) + '" style="border-bottom:1px solid #F1F5F9;' + (missed ? 'background:#FEF2F2' : '') + '">' +
      '<td style="padding:7px 8px"><div style="font-weight:700;color:#1A1A2E">' + _scuEsc(r.customer || '') + '</div><div style="font-size:11px;color:#64748b">' + _scuEsc(r.mobile || '—') + ' · ' + _scuEsc(r.invoice_number) + '</div></td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuEsc(r.scheme_type || '') + '<div style="font-size:11px;color:#64748b">AED ' + _scuNum(r.inst_amount) + ' / month</div></td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuEsc(r.branch || '—') + '</td>' +
      '<td style="padding:7px 8px">' + (r.direct
        ? '<span data-testid="scu-direct-' + _scuEsc(r.invoice_number) + '" style="display:inline-block;background:#FEF3C7;color:#92400E;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700">Direct</span><div style="font-size:10.5px;color:#94A3B8">no salesperson on invoice</div>'
        : _scuEsc(r.seller || '—') + (r.seller_id ? ' <span style="color:#94A3B8;font-size:11px">(' + _scuEsc(r.seller_id) + ')</span>' : '') + (r.seller_assigned ? '<div style="font-size:10.5px;color:#0F766E">assigned by manager</div>' : '')) +
        (d.can_assign_seller ? '<div><button onclick="_scuAssignOpen(\'' + _scuEsc(r.invoice_number) + '\')" data-testid="scu-assign-' + _scuEsc(r.invoice_number) + '" style="margin-top:3px;background:#fff;color:#7E22CE;border:1px solid #D8B4FE;padding:2px 9px;border-radius:999px;cursor:pointer;font-size:10.5px;font-weight:700">' + (r.direct ? 'Assign salesperson' : 'Change') + '</button></div>' : '') + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuDate(r.joined) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap"><b>' + r.paid_n + '</b>' + (r.total_n ? ' / ' + r.total_n : '') + '<div style="background:#F1F5F9;border-radius:3px;height:4px;margin-top:3px;overflow:hidden"><div style="width:' + paidPct + '%;height:100%;background:#166534"></div></div>' +
        (r.paid_recent ? '<div data-testid="scu-paid-recent-' + _scuEsc(r.invoice_number) + '" title="Instalments ' + r.paid_recent.from + ' → ' + r.paid_recent.to + ' in the report of ' + _scuDate(r.paid_recent.report_as_of) + '" style="display:inline-block;margin-top:3px;background:#CCFBF1;color:#0F766E;border-radius:999px;padding:1px 7px;font-size:10px;font-weight:800">+' + Math.max(1, (r.paid_recent.to || 0) - (r.paid_recent.from || 0)) + ' paid' + (r.paid_recent.amount ? ' · AED ' + _scuNum(r.paid_recent.amount) : '') + (r.paid_recent.was_overdue ? ' · was overdue' : '') + '</div>' : '') +
        '<div id="scu-part-wrap-' + _scuEsc(r.invoice_number) + '">' + _scuPartHtml(r, d.can_log_followup) + '</div></td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap">' + _scuNum(r.paid_amount) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap">' + _scuNum(r.balance) + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + _scuDate(r.next_payment_date) + (r.days_overdue > 0 ? '<div style="font-size:11px;color:#B42318">' + r.days_overdue + ' d overdue</div>' : '') + '</td>' +
      '<td style="padding:7px 8px;text-align:right;font-weight:700;color:' + (r.months_missed > 0 ? '#B42318' : '#1A1A2E') + '">' + (r.months_missed || 0) + '</td>' +
      '<td style="padding:7px 8px;text-align:right;white-space:nowrap;font-weight:700;color:' + (r.amount_due > 0 ? '#B42318' : '#1A1A2E') + '">' + (r.amount_due > 0 ? 'AED ' + _scuNum(r.amount_due) : '—') + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap"><span style="display:inline-block;background:' + col + '1A;color:' + col + ';border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700">' + _scuEsc(L[r.state] || r.state || r.status || '') + '</span>' +
        (r.streak ? '<div style="font-size:10.5px;color:#166534;margin-top:2px">' + r.streak + '-month streak</div>' : '') + '</td>' +
      '<td style="padding:7px 8px;white-space:nowrap">' + (r.tel || r.wa_link
        ? '<div style="display:flex;gap:4px">' +
          (r.tel ? '<button onclick="_scuContact(\'' + _scuEsc(r.invoice_number) + '\',\'call\',\'' + _scuEsc(r.tel) + '\')" data-testid="scu-call-' + _scuEsc(r.invoice_number) + '" title="Call ' + _scuEsc(r.mobile || '') + '" style="background:#1A1A2E;color:#fff;border:0;padding:4px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fas fa-phone"></i> Call</button>' : '') +
          (r.can_remind ? '<button onclick="_scuWaSend(\'' + _scuEsc(r.invoice_number) + '\', false)" data-testid="scu-wa-' + _scuEsc(r.invoice_number) + '" title="Send the payment reminder from Nishka\'s WhatsApp number in one click" style="background:#25D366;color:#fff;border:0;padding:4px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fab fa-whatsapp"></i> ' + (_scuRecent(r.wa_reminder_at) ? 'Sent ✓' : 'WhatsApp') + '</button>'
            : r.wa_link ? '<button onclick="_scuContact(\'' + _scuEsc(r.invoice_number) + '\',\'whatsapp\',\'' + _scuEsc(r.wa_link) + '\')" data-testid="scu-wa-' + _scuEsc(r.invoice_number) + '" title="WhatsApp the instalment reminder" style="background:#25D366;color:#fff;border:0;padding:4px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fab fa-whatsapp"></i> WhatsApp</button>' : '') + '</div>'
        : '<span style="color:#94A3B8;font-size:11px">no mobile</span>') +
        '<div id="scu-fu-' + _scuEsc(r.invoice_number) + '" data-testid="scu-fu-' + _scuEsc(r.invoice_number) + '" style="font-size:10.5px;margin-top:3px">' + _scuFuText(r) + '</div>' +
        (d.can_log_followup && r.mobile ? '<button onclick="_scuWaHistory(\'' + _scuEsc(r.invoice_number) + '\')" data-testid="scu-wahist-' + _scuEsc(r.invoice_number) + '" title="Every WhatsApp Nishka sent this customer — by hand and automatic" style="margin-top:3px;background:transparent;border:0;color:#128C7E;cursor:pointer;font-size:10.5px;font-weight:700;padding:0"><i class="fas fa-clock-rotate-left"></i> WhatsApp history</button>' : '') + '</td></tr>';
  });
  h += '</tbody></table></div>';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12px;color:#64748b"><span data-testid="scu-count">Showing ' + _scuNum(rows.length) + ' of ' + _scuNum(d.total) + '</span>' +
    (rows.length < d.total ? '<button onclick="_scuMore()" data-testid="scu-more" style="background:#1A1A2E;color:#fff;border:0;padding:6px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Show more</button>' : '') + '</div>';
  el.innerHTML = h;
}

async function _scuExport() {
  if (_scu.data && _scu.data.filter_required) { alert('Pick a filter first (Overdue, Due today, Due in 7 days, Paid since last report …) or search — only the filtered customers are exported.'); return; }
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
      if (_scu.fu) p.set('fu', _scu.fu);
      if (off === 0) p.set('export', 'true');  // pt.396 — audit trail: one "export" entry per download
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
  var head = ['Customer', 'Mobile', 'Invoice', 'Scheme', 'Store', 'Seller', 'Seller ID', 'Joined', 'Instalments paid', 'Total instalments', 'Paid AED', 'Balance', 'Next due', 'Days overdue', 'Months missed', 'Amount due', 'Status', 'Paid since last report', 'Last contact', 'Outcome', 'Promised date'];
  var lines = [head.join(',')].concat(all.map(function (r) {
    var pr = r.paid_recent ? '+' + Math.max(1, (r.paid_recent.to || 0) - (r.paid_recent.from || 0)) + (r.paid_recent.amount ? ' (AED ' + r.paid_recent.amount + ')' : '') : '';
    var fu = r.followup || {};
    return [r.customer, r.mobile, r.invoice_number, r.scheme_type, r.branch, r.seller, r.seller_id, r.joined, r.paid_n, r.total_n, r.paid_amount, r.balance, r.next_payment_date, r.days_overdue, r.months_missed, r.amount_due, L[r.state] || r.state, pr, fu.last_at ? String(fu.last_at).slice(0, 10) : '', fu.outcome || '', fu.promised_date || '']
      .map(function (v) { v = v == null ? '' : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(',');
  }));
  var blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
  var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'scheme-customers-' + (_scu.state || 'all') + (_scu.fu ? '-' + _scu.fu : '') + '-' + new Date().toISOString().slice(0, 10) + '.csv'; a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
}

// pt.458 — credit a Direct (no salesperson) scheme to one of the store's staff; kept on every future upload
async function _scuAssignOpen(inv) {
  var r = (_scu.rows || []).find(function (x) { return x.invoice_number === inv; });
  if (!r) return;
  var old = document.getElementById('scu-assign-modal'); if (old) old.remove();
  var ov = document.createElement('div');
  ov.id = 'scu-assign-modal'; ov.setAttribute('data-testid', 'scu-assign-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(520px,100%);padding:18px 20px">' +
    '<div style="font-weight:800;color:#7E22CE;font-size:15px">Assign salesperson</div>' +
    '<div style="font-size:12.5px;color:#475569;margin-top:4px"><b>' + _scuEsc(r.customer || '') + '</b> · ' + _scuEsc(r.scheme_type || '') + ' · ' + _scuEsc(r.branch || '') + ' · ' + _scuEsc(inv) + '<br>Now: <b>' + _scuEsc(r.direct ? 'Direct — no salesperson on the POS invoice' : r.seller) + '</b></div>' +
    '<div style="margin-top:12px"><label style="font-size:11px;color:#64748b;font-weight:700">Credit this scheme to</label><select id="scu-assign-pick" data-testid="scu-assign-pick" style="width:100%;margin-top:4px;padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px"><option value="">Loading staff of ' + _scuEsc(r.branch || '') + '…</option></select></div>' +
    '<div style="font-size:11px;color:#94A3B8;margin-top:8px">The assignment stays when the POS report is uploaded again, and the scheme counts for that seller in the leaderboard, targets and incentive sheet.</div>' +
    '<div id="scu-assign-msg" data-testid="scu-assign-msg" style="font-size:12px;color:#B42318;margin-top:8px;min-height:16px"></div>' +
    '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">' +
      (r.seller_assigned ? '<button onclick="_scuAssignSave(\'' + _scuEsc(inv) + '\', \'\', true)" data-testid="scu-assign-clear" style="margin-right:auto;background:#fff;color:#B42318;border:1px solid #FECACA;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Back to POS value</button>' : '') +
      '<button onclick="document.getElementById(\'scu-assign-modal\').remove()" data-testid="scu-assign-cancel" style="background:#F3F4F6;color:#333;border:0;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Cancel</button>' +
      '<button onclick="_scuAssignSave(\'' + _scuEsc(inv) + '\', document.getElementById(\'scu-assign-pick\').value)" data-testid="scu-assign-save" style="background:#7E22CE;color:#fff;border:0;padding:7px 16px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Assign</button></div></div>';
  document.body.appendChild(ov);
  try {
    var res = await fetch(API + '/scheme-customers/assignable-sellers?branch=' + encodeURIComponent(r.branch || ''));
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP ' + res.status);
    var sel = document.getElementById('scu-assign-pick'); if (!sel) return;
    sel.innerHTML = '<option value="">— pick a salesperson —</option>' + (d.rows || []).map(function (u) { return '<option value="' + _scuEsc(u.employee_id) + '"' + (u.employee_id === r.seller_id ? ' selected' : '') + '>' + _scuEsc(u.name) + ' (' + _scuEsc(u.employee_id) + ')' + (u.designation ? ' · ' + _scuEsc(u.designation) : '') + '</option>'; }).join('');
    if (!(d.rows || []).length) document.getElementById('scu-assign-msg').textContent = 'No active staff found for ' + (r.branch || 'this store') + '.';
  } catch (e) { var m = document.getElementById('scu-assign-msg'); if (m) m.textContent = e.message; }
}
async function _scuAssignSave(inv, eid, clear) {
  var m = document.getElementById('scu-assign-msg');
  if (!clear && !eid) { if (m) { m.style.color = '#B42318'; m.textContent = 'Pick a salesperson first.'; } return; }
  if (clear && !confirm('Set this scheme back to the POS value (Direct if the invoice has no salesperson)?')) return;
  if (m) { m.style.color = '#475569'; m.textContent = 'Saving…'; }
  try {
    var res = await fetch(API + '/scheme-customers/' + encodeURIComponent(inv) + '/assign-seller', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: clear ? '' : eid }) });
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP ' + res.status);
    var md = document.getElementById('scu-assign-modal'); if (md) md.remove();
    _scu.board = null;  // leaderboard counts changed
    await _scuReload();
  } catch (e) { if (m) { m.style.color = '#B42318'; m.textContent = e.message; } }
}

// pt.491 — WhatsApp history of one customer (shared with CRM: waHistoryOpen)
function _scuWaHistory(inv) {
  var r = (_scu.rows || []).find(function (x) { return x.invoice_number === inv; }) || {};
  waHistoryOpen('/customer-wa-history?invoice=' + encodeURIComponent(inv), (r.customer || inv) + (r.scheme_type ? ' · ' + r.scheme_type : ''));
}
var _WA_HIST_COL = { sent: '#166534', failed: '#B42318', logged: '#475569' };
async function waHistoryOpen(path, title) {
  var old = document.getElementById('wa-hist-modal'); if (old) old.remove();
  var ov = document.createElement('div');
  ov.id = 'wa-hist-modal'; ov.setAttribute('data-testid', 'wa-hist-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10002;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  ov.innerHTML = '<div style="background:#fff;border-radius:14px;width:min(560px,100%);max-height:86vh;overflow:auto;padding:20px 22px">' +
    '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px"><div><div style="font-weight:800;color:#128C7E;font-size:15px"><i class="fab fa-whatsapp"></i> WhatsApp history</div>' +
    '<div style="font-size:12.5px;color:#475569;margin-top:2px">' + _scuEsc(title || '') + '</div></div>' +
    '<button onclick="document.getElementById(\'wa-hist-modal\').remove()" data-testid="wa-hist-close" style="background:#F3F4F6;border:0;border-radius:999px;width:28px;height:28px;cursor:pointer;font-size:13px">✕</button></div>' +
    '<div id="wa-hist-body" data-testid="wa-hist-body" style="margin-top:12px;font-size:12.5px;color:#94A3B8">Loading…</div></div>';
  document.body.appendChild(ov);
  var body = document.getElementById('wa-hist-body');
  try {
    var res = await fetch(API + path); var d = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    if (!(d.items || []).length) { body.innerHTML = '<div data-testid="wa-hist-empty" style="padding:18px;text-align:center;background:#F8FAFC;border-radius:10px;color:#64748b">No WhatsApp sent to ' + _scuEsc(d.phone_masked || 'this customer') + ' from Nishka\'s number yet.</div>'; return; }
    body.innerHTML = '<div data-testid="wa-hist-summary" style="color:#475569;margin-bottom:8px">' + _scuEsc(d.phone_masked || '') + ' · <b>' + d.count + '</b> message' + (d.count === 1 ? '' : 's') + ' · <b>' + (d.sent_last_7_days || 0) + '</b> in the last 7 days</div>' +
      d.items.map(function (it, i) {
        var col = _WA_HIST_COL[it.status] || '#B45309';
        return '<div data-testid="wa-hist-item-' + i + '" style="border-left:3px solid ' + col + ';background:#F8FAFC;border-radius:8px;padding:8px 10px;margin-bottom:8px">' +
          '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b style="color:#1A1A2E">' + _scuEsc(it.label) + '</b><span style="color:#64748b;font-size:11.5px">' + _scuWhen(it.at) + '</span></div>' +
          '<div style="font-size:11.5px;margin-top:2px"><span style="color:' + col + ';font-weight:800">' + _scuEsc(it.status) + '</span> · by ' + _scuEsc(it.by_name || '—') + (it.error ? ' · <span style="color:#B42318">' + _scuEsc(it.error) + '</span>' : '') + '</div>' +
          (it.text ? '<div style="white-space:pre-wrap;color:#334155;font-size:12px;margin-top:4px">' + _scuEsc(it.text) + '</div>' : '') + '</div>';
      }).join('');
  } catch (e) { body.innerHTML = '<div style="color:#B42318">Could not load: ' + _scuEsc(e.message) + '</div>'; }
}

// pt.491 — Automatic reminders (head office): the switch, the rules, today's list and the monthly director summary
async function _scuLoadAuto() {
  var el = document.getElementById('scu-auto'); if (!el) return;
  _scu.autoLoaded = true;
  try {
    var res = await fetch(API + '/scheme-auto/settings'); var a = await res.json().catch(function () { return {}; });
    if (!res.ok) { el.innerHTML = ''; return; }
    _scu.auto = a; _scuRenderAuto();
  } catch (e) { el.innerHTML = ''; }
}
function _scuSwitch(on, testid, onclick) {
  return '<button onclick="' + onclick + '" data-testid="' + testid + '" role="switch" aria-checked="' + (on ? 'true' : 'false') + '" style="display:inline-flex;align-items:center;gap:8px;background:' + (on ? '#166534' : '#E5E7EB') + ';color:' + (on ? '#fff' : '#334155') + ';border:0;padding:5px 12px 5px 5px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:800;transition:background-color .2s">' +
    '<span style="width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);display:inline-block;transition:transform .2s;transform:translateX(' + (on ? '2px' : '0') + ')"></span>' + (on ? 'ON' : 'OFF') + '</button>';
}
function _scuSel(id, val, opts) { return '<select id="' + id + '" data-testid="' + id + '" style="padding:3px 6px;border:1px solid #e2e8f0;border-radius:6px;font-size:12px;font-weight:700">' + opts.map(function (o) { return '<option value="' + o[0] + '"' + (String(o[0]) === String(val) ? ' selected' : '') + '>' + o[1] + '</option>'; }).join('') + '</select>'; }
function _scuRange(a, b, f) { var o = []; for (var i = a; i <= b; i++) o.push([i, f(i)]); return o; }
function _scuRenderAuto() {
  var el = document.getElementById('scu-auto'), a = _scu.auto; if (!el || !a) return;
  var r = a.rules || {}, lr = a.last_run, ml = a.monthly_last, up = a.upload || {};
  var missing = (a.store_phones || []).filter(function (s) { return !s.phone; });
  var ok = function (t) { return '<div style="display:flex;gap:6px;align-items:flex-start"><i class="fas fa-check" style="color:#166534;margin-top:3px"></i><span>' + t + '</span></div>'; };
  el.innerHTML = '<div class="card" data-testid="scu-auto-card" style="padding:16px 18px;border-left:4px solid ' + (a.enabled ? '#166534' : '#94A3B8') + '">' +
    '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">' +
      '<div><div style="font-weight:800;color:#1A1A2E;font-size:15px"><i class="fab fa-whatsapp" style="color:#25D366;margin-right:6px"></i>Automatic WhatsApp reminders <span style="font-size:11px;color:#94A3B8;font-weight:600">(head office)</span></div>' +
      '<div data-testid="scu-auto-state" style="font-size:12px;color:' + (a.enabled ? '#166534' : '#64748b') + ';margin-top:2px">' + (a.enabled ? 'ON — customers get at most two automatic messages per instalment; after that you follow up by hand from this page.' : 'OFF — nothing goes automatically. Check the list below, then switch it on.') + (a.updated_by_name ? ' · changed by ' + _scuEsc(_scuFirst(a.updated_by_name)) + ' ' + _scuWhen(a.updated_at) : '') + '</div></div>' +
      _scuSwitch(a.enabled, 'scu-auto-switch', '_scuAutoToggle()') + '</div>' +
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-top:12px">' +
      '<div style="background:#F8FAFC;border-radius:10px;padding:10px 12px;font-size:12.5px;color:#334155"><div style="font-size:10.5px;letter-spacing:1px;font-weight:800;color:#64748b;text-transform:uppercase">1 · Before the due date</div>' +
        '<div style="margin-top:6px">' + _scuSel('scu-auto-before', a.days_before, _scuRange(1, 7, function (i) { return i + ' day' + (i === 1 ? '' : 's') + ' before'; })) + '</div><div style="margin-top:4px;color:#64748b">Due ' + r.example_due + ' → goes <b data-testid="scu-auto-ex-before">' + r.before + '</b> ("due on…")</div></div>' +
      '<div style="background:#F8FAFC;border-radius:10px;padding:10px 12px;font-size:12.5px;color:#334155"><div style="font-size:10.5px;letter-spacing:1px;font-weight:800;color:#64748b;text-transform:uppercase">2 · Still unpaid after it</div>' +
        '<div style="margin-top:6px">' + _scuSel('scu-auto-after', a.days_after, _scuRange(1, 10, function (i) { return 'on day ' + i + ' after'; })) + '</div><div style="margin-top:4px;color:#64748b">Due ' + r.example_due + ' → goes <b data-testid="scu-auto-ex-after">' + r.after + '</b> ("was due on…") if not paid</div></div>' +
      '<div style="background:#F8FAFC;border-radius:10px;padding:10px 12px;font-size:12.5px;color:#334155"><div style="font-size:10.5px;letter-spacing:1px;font-weight:800;color:#64748b;text-transform:uppercase">Time (UAE)</div>' +
        '<div style="margin-top:6px">' + _scuSel('scu-auto-hour', a.hour_uae, _scuRange(16, 22, function (i) { return (i > 12 ? i - 12 : i) + ' pm'; })) + '</div><div style="margin-top:4px;color:#64748b">Only once that day\'s Installment Report is uploaded — later upload → right after it; no upload → nothing that day.</div></div>' +
    '</div>' +
    '<div style="display:flex;align-items:center;gap:8px;margin-top:8px"><button onclick="_scuAutoSaveRules()" data-testid="scu-auto-save" style="background:#1A1A2E;color:#fff;border:0;padding:6px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Save timing</button><span id="scu-auto-msg" data-testid="scu-auto-msg" style="font-size:12px;color:#64748b"></span></div>' +
    '<div style="display:grid;gap:4px;margin-top:10px;font-size:12px;color:#334155">' +
      ok('Only <b>Active</b> and <b>Overdue</b> schemes — Closed, Fund Transfer, Withdrawn, Completed and Pending schemes never get a message.') +
      ok('Each instalment gets the "before" message once and the "still unpaid" message once. Customers you reminded by hand in the last 3 days are skipped.') +
      ok('Missed evenings are caught up for ' + (a.catch_up_days || 2) + ' days only, at most ' + (a.cap || 400) + ' messages an evening; Overdue-only report exports are never used.') + '</div>' +
    (missing.length ? '<div data-testid="scu-auto-phones-missing" style="margin-top:10px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;border-radius:8px;padding:8px 10px;font-size:12px"><i class="fas fa-phone-slash" style="margin-right:5px"></i><b>Store phone missing for ' + missing.map(function (s) { return _scuEsc(s.store); }).join(', ') + '.</b> The "before the due date" message tells the customer which number to call, so it cannot go for these stores until the phone is added in <b>Branch Management</b> (the "still unpaid" message goes without it).</div>' : '<div data-testid="scu-auto-phones-ok" style="margin-top:10px;font-size:12px;color:#166534"><i class="fas fa-phone"></i> Every store has a phone number for the messages.</div>') +
    '<div data-testid="scu-auto-status" style="margin-top:10px;font-size:12px;color:#475569;border-top:1px dashed #E2E8F0;padding-top:8px">' +
      (a.uploaded_today ? '<span style="color:#166534;font-weight:700">Today\'s report is in</span> (' + _scuWhen(up.uploaded_at) + (up.filtered_export ? ' — <span style="color:#B42318">Overdue-only export, reminders wait for the full report</span>' : '') + ')' : '<span style="color:#B45309;font-weight:700">Today\'s report is not uploaded yet</span> — reminders wait for it') +
      (lr ? ' · last run ' + _scuEsc(lr.date || '') + ': <b>' + (lr.sent || 0) + '</b> sent' + (lr.failed ? ', ' + lr.failed + ' not sent' : '') + (lr.status === 'running' ? ' (running…)' : '') : ' · never run yet') + '</div>' +
    '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px"><button onclick="_scuAutoPreview()" data-testid="scu-auto-preview" style="background:#fff;color:#128C7E;border:1.5px solid #86EFAC;padding:6px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:800"><i class="fas fa-list-check"></i> Preview today\'s list</button></div>' +
    '<div id="scu-auto-list" data-testid="scu-auto-list" style="margin-top:10px"></div>' +
    '<div data-testid="scu-monthly-card" style="margin-top:14px;border-top:1px solid #E5E7EB;padding-top:12px">' +
      '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><div><div style="font-weight:800;color:#1A1A2E"><i class="fas fa-chart-pie" style="color:#9D174D;margin-right:6px"></i>Monthly collection summary to store directors</div>' +
      '<div style="font-size:12px;color:#64748b;margin-top:2px">Each Store Director gets one WhatsApp + in-app note for their stores: instalments due, collected, unpaid and new schemes — the evening the month-end report is uploaded (e.g. 1 December for November).' + (ml ? ' <span data-testid="scu-monthly-last" style="color:#166534">Last: ' + _scuEsc(ml.month) + ' — ' + (ml.status === 'sending' ? 'sending…' : (ml.directors || 0) + ' directors, ' + (ml.whatsapp || 0) + ' WhatsApp') + '</span>' : '') + '</div></div>' +
      _scuSwitch(a.monthly_enabled, 'scu-monthly-switch', '_scuMonthlyToggle()') + '</div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px"><button onclick="_scuMonthlyPreview()" data-testid="scu-monthly-preview" style="background:#fff;color:#9D174D;border:1.5px solid #F9A8D4;padding:5px 12px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:800">Preview last month</button>' +
      '<button onclick="_scuMonthlySendMe()" data-testid="scu-monthly-send-me" style="background:#fff;color:#475569;border:1.5px solid #E2E8F0;padding:5px 12px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:700">Send it to me (test)</button></div>' +
      '<div id="scu-monthly-box" data-testid="scu-monthly-box" style="margin-top:8px"></div></div>' +
  '</div>';
}
async function _scuAutoPut(body) {
  var res = await fetch(API + '/scheme-auto/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  var d = await res.json().catch(function () { return {}; });
  if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
  _scu.auto = d; _scuRenderAuto(); return d;
}
async function _scuAutoToggle() {
  var a = _scu.auto || {};
  if (!a.enabled) {
    var p = null;
    try { var res = await fetch(API + '/scheme-auto/preview'); p = res.ok ? await res.json() : null; } catch (e) { p = null; }
    var msg = 'Switch ON the automatic WhatsApp reminders?\n\nFrom the next evening the report is uploaded (' + (a.rules || {}).hour + ' UAE), Active / Overdue customers get:\n• a reminder ' + a.days_before + ' day(s) before the due date\n• a "still unpaid" reminder on day ' + a.days_after + ' after it\n\nAt most two automatic messages per instalment.' +
      (p ? '\n\nToday that would be ' + p.total + ' customer(s) (' + p.pre + ' before, ' + p.post + ' still unpaid)' + (p.skipped && p.skipped['store phone missing'] ? ' — ' + p.skipped['store phone missing'] + ' wait for a store phone' : '') + '.' : '');
    if (!confirm(msg)) return;
  } else if (!confirm('Switch OFF the automatic reminders? Nothing more goes automatically until you switch it back on.')) return;
  try { await _scuAutoPut({ enabled: !a.enabled }); } catch (e) { alert('Error: ' + e.message); }
}
async function _scuAutoSaveRules() {
  var m = document.getElementById('scu-auto-msg');
  try {
    await _scuAutoPut({ days_before: +document.getElementById('scu-auto-before').value, days_after: +document.getElementById('scu-auto-after').value, hour_uae: +document.getElementById('scu-auto-hour').value });
    m = document.getElementById('scu-auto-msg'); if (m) { m.style.color = '#166534'; m.textContent = 'Saved.'; }
  } catch (e) { if (m) { m.style.color = '#B42318'; m.textContent = e.message; } }
}
async function _scuMonthlyToggle() {
  var a = _scu.auto || {};
  if (!confirm((a.monthly_enabled ? 'Switch OFF' : 'Switch ON') + ' the monthly collection summary to store directors?')) return;
  try { await _scuAutoPut({ monthly_enabled: !a.monthly_enabled }); } catch (e) { alert('Error: ' + e.message); }
}
async function _scuAutoPreview() {
  var box = document.getElementById('scu-auto-list'); if (!box) return;
  box.innerHTML = '<div style="color:#94A3B8;font-size:12px"><i class="fas fa-spinner fa-spin"></i> Checking today\'s customers…</div>';
  try {
    var res = await fetch(API + '/scheme-auto/preview'); var p = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(p.detail || ('HTTP ' + res.status));
    var sk = Object.keys(p.skipped || {}).map(function (k) { return _scuEsc(k) + ' <b>' + p.skipped[k] + '</b>'; }).join(' · ');
    var ex = Object.keys(p.excluded_status || {}).map(function (k) { return _scuEsc(k) + ' <b>' + p.excluded_status[k] + '</b>'; }).join(' · ');
    var h = '<div data-testid="scu-auto-preview-summary" style="font-size:12.5px;color:#1A1A2E"><b>' + p.total + '</b> customer' + (p.total === 1 ? '' : 's') + ' would get an automatic message today: <b>' + p.pre + '</b> before the due date (due ' + _scuDate(p.pre_window[0]) + ' – ' + _scuDate(p.pre_window[1]) + ') · <b>' + p.post + '</b> still unpaid (' + p.post_days[0] + '–' + p.post_days[1] + ' days late)</div>' +
      '<div style="font-size:11.5px;color:#64748b;margin-top:3px">' + (p.by_store || []).map(function (s) { return _scuEsc(s.store) + ' ' + s.pre + ' + ' + s.post; }).join(' · ') + '</div>' +
      (sk ? '<div data-testid="scu-auto-preview-skipped" style="font-size:11.5px;color:#B45309;margin-top:3px">Not sent: ' + sk + '</div>' : '') +
      '<div data-testid="scu-auto-preview-excluded" style="font-size:11.5px;color:#166534;margin-top:3px"><i class="fas fa-shield-halved"></i> Never messaged (closed / fund transfer / completed / pending in the same dates): ' + (ex || 'none') + '</div>';
    if (p.sample_pre || p.sample_post) h += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;margin-top:8px">' + [['Before the due date', p.sample_pre], ['Still unpaid', p.sample_post]].filter(function (x) { return x[1]; }).map(function (x) { return '<div style="background:#ECFDF5;border-radius:10px;padding:8px 10px;font-size:11.5px;white-space:pre-wrap;color:#14532D"><b>' + x[0] + ' — sample</b>\n' + _scuEsc(x[1]) + '</div>'; }).join('') + '</div>';
    if ((p.items || []).length) {
      h += '<div style="overflow:auto;max-height:320px;margin-top:8px"><table data-testid="scu-auto-preview-table" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#64748b;text-align:left;position:sticky;top:0;background:#fff"><th style="padding:4px 6px">Customer</th><th style="padding:4px 6px">Store</th><th style="padding:4px 6px">POS status</th><th style="padding:4px 6px">Message</th><th style="padding:4px 6px">Due</th><th style="padding:4px 6px;text-align:right">AED</th></tr></thead><tbody>' +
        p.items.map(function (it) { return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 6px"><b>' + _scuEsc(it.customer || '') + '</b> <span style="color:#94A3B8">' + _scuEsc(it.invoice_number) + ' · ' + _scuEsc(it.mobile) + '</span></td><td style="padding:4px 6px">' + _scuEsc(it.store) + '</td><td style="padding:4px 6px">' + _scuEsc(it.status || '') + '</td><td style="padding:4px 6px;color:' + (it.kind === 'pre' ? '#B45309' : '#B42318') + ';font-weight:700">' + (it.kind === 'pre' ? 'due in ' + it.days + ' d' : 'still unpaid · ' + it.days + ' d late') + '</td><td style="padding:4px 6px">' + _scuDate(it.due) + '</td><td style="padding:4px 6px;text-align:right">' + _scuNum(it.amount) + '</td></tr>'; }).join('') + '</tbody></table></div>' +
        (p.total > (p.items || []).length ? '<div style="font-size:11px;color:#94A3B8">First ' + p.items.length + ' of ' + p.total + ' shown.</div>' : '');
    }
    box.innerHTML = h;
  } catch (e) { box.innerHTML = '<div style="color:#B42318;font-size:12px">Could not check: ' + _scuEsc(e.message) + '</div>'; }
}
function _scuMonthlyRender(d, sentToMe) {
  var s = d.summary || {}, t = s.total || {};
  return '<div style="font-size:12.5px;color:#1A1A2E"><b>' + _scuEsc(d.label || '') + '</b>' + (d.report_as_of ? ' · report of ' + _scuDate(d.report_as_of) : '') + ' — all stores: collected <b>AED ' + _scuNum(t.paid_aed) + '</b> of AED ' + _scuNum(t.due_aed) + (t.rate_pct != null ? ' (' + t.rate_pct + '%)' : '') + ' · unpaid ' + _scuNum(t.unpaid_n) + ' (AED ' + _scuNum(t.unpaid_aed) + ') · new ' + _scuNum(t.new_n) + '</div>' +
    '<table data-testid="scu-monthly-table" style="width:100%;border-collapse:collapse;font-size:12px;margin-top:6px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:4px 6px">Store</th><th style="padding:4px 6px;text-align:right">Due</th><th style="padding:4px 6px;text-align:right">Collected</th><th style="padding:4px 6px;text-align:right">%</th><th style="padding:4px 6px;text-align:right">Unpaid</th><th style="padding:4px 6px;text-align:right">New</th></tr></thead><tbody>' +
    (s.stores || []).map(function (x) { return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 6px;font-weight:700">' + _scuEsc(x.store) + '</td><td style="padding:4px 6px;text-align:right">' + x.due_n + ' · AED ' + _scuNum(x.due_aed) + '</td><td style="padding:4px 6px;text-align:right;color:#166534">' + x.paid_n + ' · AED ' + _scuNum(x.paid_aed) + '</td><td style="padding:4px 6px;text-align:right;font-weight:800">' + (x.rate_pct == null ? '—' : x.rate_pct + '%') + '</td><td style="padding:4px 6px;text-align:right;color:#B42318">' + x.unpaid_n + ' · AED ' + _scuNum(x.unpaid_aed) + '</td><td style="padding:4px 6px;text-align:right">' + x.new_n + '</td></tr>'; }).join('') + '</tbody></table>' +
    (sentToMe ? '<div data-testid="scu-monthly-sent-me" style="margin-top:6px;font-size:12px;color:#166534">Sent to you (in-app' + ((d.whatsapp_sent || []).length ? ' + WhatsApp' : '') + ').</div>' :
      '<div style="margin-top:8px;font-size:12px;color:#475569"><b>Who gets it:</b></div>' + (d.messages || []).map(function (m) { return '<div data-testid="scu-monthly-msg-' + _scuEsc(m.employee_id) + '" style="margin-top:4px;background:#FDF2F8;border-radius:8px;padding:6px 9px;font-size:11.5px;color:#334155"><b>' + _scuEsc(_scuFirst(m.name)) + ' (' + _scuEsc(m.employee_id) + ')</b> · ' + _scuEsc((m.stores || []).join(', ')) + (m.has_mobile ? '' : ' · <span style="color:#B42318">no WhatsApp number</span>') + '<div style="margin-top:3px;white-space:pre-wrap">' + _scuEsc((m.texts || []).join('\n\n')) + '</div></div>'; }).join('') +
      ((d.no_director || []).length ? '<div style="margin-top:4px;font-size:11.5px;color:#B45309">No Store Director found for ' + _scuEsc(d.no_director.join(', ')) + '.</div>' : ''));
}
async function _scuMonthlyPreview() {
  var box = document.getElementById('scu-monthly-box'); if (!box) return;
  box.innerHTML = '<div style="color:#94A3B8;font-size:12px"><i class="fas fa-spinner fa-spin"></i> Working out last month\'s collection per store…</div>';
  try {
    var res = await fetch(API + '/scheme-auto/monthly/preview'); var d = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    box.innerHTML = _scuMonthlyRender(d, false);
  } catch (e) { box.innerHTML = '<div style="color:#B42318;font-size:12px">Could not load: ' + _scuEsc(e.message) + '</div>'; }
}
async function _scuMonthlySendMe() {
  if (!confirm('Send last month\'s company-wide collection summary to YOU only (in-app + WhatsApp)? Store directors get nothing.')) return;
  var box = document.getElementById('scu-monthly-box'); if (box) box.innerHTML = '<div style="color:#94A3B8;font-size:12px"><i class="fas fa-spinner fa-spin"></i> Sending to you…</div>';
  try {
    var res = await fetch(API + '/scheme-auto/monthly/send-me', { method: 'POST' }); var d = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    if (box) box.innerHTML = _scuMonthlyRender(d, true);
  } catch (e) { if (box) box.innerHTML = '<div style="color:#B42318;font-size:12px">Not sent: ' + _scuEsc(e.message) + '</div>'; }
}

window.renderSchemeCustomers = renderSchemeCustomers;
