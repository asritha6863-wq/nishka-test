// pt.505 — Staff attendance board: every person's punch-in / out (punch machine or app, which store), hours, late vs the
// published duty roster, not in yet / absent / leave / weekly off, any past day + Excel. Owner, HR, Bushra: all stores;
// store managers / directors: their own stores (decided by GET /api/attendance/board/access).
var _abDate = '', _abStore = '', _abFilter = '', _abSearch = '', _abData = null, _abTimer = null;
var _AB_PILL = {
  not_in: ['#FEE2E2', '#B42318'], absent: ['#FEE2E2', '#B42318'], late: ['#FEF3C7', '#92400E'], no_punch_in: ['#FFEDD5', '#C2410C'],
  on_time: ['#DCFCE7', '#047857'], present: ['#DCFCE7', '#047857'], worked_on_off: ['#EDE9FE', '#5B21B6'], not_due: ['#F1F5F9', '#475569'],
  on_leave: ['#E0F2FE', '#0369A1'], weekly_off: ['#F1F5F9', '#475569'], holiday: ['#F1F5F9', '#475569']
};
var _AB_TILES = [
  ['in', 'Punched in', '#047857', ['late', 'on_time', 'present', 'worked_on_off']], ['late', 'Late', '#B45309', ['late']],
  ['not_in', 'Not in yet', '#B42318', ['not_in']], ['absent', 'Absent', '#B42318', ['absent']], ['no_punch_in', 'Out only (no punch-in)', '#C2410C', ['no_punch_in']],
  ['on_leave', 'On leave', '#0369A1', ['on_leave']], ['weekly_off', 'Weekly off', '#475569', ['weekly_off', 'holiday']], ['not_due', 'Shift not started', '#475569', ['not_due']]
];
function _abEid() { return (currentUser && currentUser.employee_id) || ''; }
function _abToday() { var d = new Date(Date.now() + 4 * 3600 * 1000); return d.toISOString().slice(0, 10); }
function _abEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
function _abQ() { return '?employee_id=' + encodeURIComponent(_abEid()) + '&date=' + _abDate + (_abStore ? '&branch=' + encodeURIComponent(_abStore) : ''); }

async function _loadAttBoardNav() {
  var slot = document.getElementById('nav-att-board-slot');
  if (!slot || !_abEid()) return;
  try {
    var r = await fetch(API + '/attendance/board/access?employee_id=' + encodeURIComponent(_abEid()));
    var d = r.ok ? await r.json() : {};
    slot.innerHTML = d.allowed ? '<div class="nav-item" data-nav="attendance-board" data-testid="nav-attendance-board" onclick="navigate(\'attendance-board\')" style="font-weight:700;color:#047857">Staff Attendance</div>' : '';
    var sq = document.getElementById('sidebar-search');   // pt.570 — loaded late: honour a module search already typed
    if (sq && sq.value.trim() && typeof filterSidebarItems === 'function') filterSidebarItems(sq.value);
  } catch (e) { slot.innerHTML = ''; }
}

async function renderAttendanceBoard(c) {
  if (!_abDate) _abDate = _abToday();
  var h = '<div data-testid="attendance-board-page">';
  h += '<div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:12px;margin-bottom:14px"><div><h3 style="margin:0">Staff attendance</h3><div id="ab-sub" data-testid="ab-sub" style="font-size:12px;color:#64748b;margin-top:3px">Punch machine + app punches, earliest in / latest out.</div></div>';
  h += '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">';
  h += '<input type="date" id="ab-date" data-testid="ab-date" max="' + _abToday() + '" value="' + _abDate + '" onchange="_abDate=this.value||_abToday();_abLoad()" style="padding:7px;border:1px solid #ddd;border-radius:8px">';
  h += '<button class="btn btn-outline" data-testid="ab-today" onclick="_abDate=_abToday();document.getElementById(\'ab-date\').value=_abDate;_abLoad()" style="padding:7px 12px;font-size:12.5px">Today</button>';
  h += '<select id="ab-store" data-testid="ab-store" onchange="_abStore=this.value;_abLoad()" style="padding:8px;border:1px solid #ddd;border-radius:8px"><option value="">All my stores</option></select>';
  h += '<input id="ab-search" data-testid="ab-search" placeholder="Search name or ID" value="' + _abEsc(_abSearch) + '" oninput="_abSearch=this.value;_abRender()" style="padding:8px;border:1px solid #ddd;border-radius:8px;width:170px">';
  h += '<button class="btn btn-outline" data-testid="ab-refresh" onclick="_abLoad()" style="padding:7px 12px;font-size:12.5px"><i class="fas fa-rotate" style="margin-right:4px"></i>Refresh</button>';
  h += '<a class="btn btn-outline" id="ab-excel" data-testid="ab-excel" href="#" download style="padding:7px 12px;font-size:12.5px;text-decoration:none"><i class="fas fa-file-excel" style="margin-right:4px;color:#047857"></i>Excel</a>';
  h += '</div></div><div id="ab-tiles" data-testid="ab-tiles"></div><div id="ab-body"><p style="color:#999">Loading…</p></div></div>';
  c.innerHTML = h;
  await _abLoad();
}

async function _abLoad() {
  var body = document.getElementById('ab-body');
  if (!body) return;
  clearTimeout(_abTimer);
  try {
    var r = await fetch(API + '/attendance/board' + _abQ());
    var d = await r.json().catch(function () { return {}; });
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Could not load attendance');
    _abData = d;
  } catch (e) { body.innerHTML = '<div data-testid="ab-error" style="padding:20px;color:#B42318">' + _abEsc(e.message) + '</div>'; return; }
  var sel = document.getElementById('ab-store');
  if (sel) sel.innerHTML = '<option value="">' + (_abData.view_all ? 'All stores' : 'All my stores') + '</option>' + _abData.branches.map(function (b) { return '<option value="' + _abEsc(b) + '"' + (b === _abStore ? ' selected' : '') + '>' + _abEsc(b) + '</option>'; }).join('');
  var ms = _abData.machine_sync || {};
  document.getElementById('ab-sub').innerHTML = (_abData.is_today ? 'Live · as of ' + _abData.as_of + ' UAE' : 'Day view') + ' · punch machine last read ' + (ms.at || 'never') + (ms.status && ms.status !== 'success' ? ' <b style="color:#B42318">(' + _abEsc(ms.status) + ')</b>' : '') + (_abData.holiday ? ' · <b>' + _abEsc(_abData.holiday) + '</b>' : '') + ' · earliest in / latest out of machine + app.';
  _abRender();
  if (_abData.is_today) _abTimer = setTimeout(function () { if (currentPage === 'attendance-board') _abLoad(); }, 120000);
}

function _abTileCount(t) { var s = _abData.summary; return t[3].reduce(function (n, k) { return n + (s[k] || 0); }, 0); }

function _abRender() {
  if (!_abData) return;
  var tiles = '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px">';
  tiles += '<div data-testid="ab-tile-total" onclick="_abFilter=\'\';_abRender()" style="cursor:pointer;padding:10px 14px;border-radius:12px;border:2px solid ' + (!_abFilter ? '#1E293B' : '#E2E8F0') + ';background:#fff;min-width:96px"><div style="font-size:22px;font-weight:800;color:#1E293B">' + _abData.summary.total + '</div><div style="font-size:11.5px;color:#64748b">Staff</div></div>';
  _AB_TILES.forEach(function (t) {
    var n = _abTileCount(t);
    if (!n && t[0] !== 'in' && t[0] !== 'late' && t[0] !== (_abData.is_today ? 'not_in' : 'absent')) return;
    var on = _abFilter === t[0];
    tiles += '<div data-testid="ab-tile-' + t[0] + '" onclick="_abFilter=(_abFilter===\'' + t[0] + '\'?\'\':\'' + t[0] + '\');_abRender()" style="cursor:pointer;padding:10px 14px;border-radius:12px;border:2px solid ' + (on ? t[2] : '#E2E8F0') + ';background:' + (on ? '#F8FAFC' : '#fff') + ';min-width:96px"><div data-testid="ab-count-' + t[0] + '" style="font-size:22px;font-weight:800;color:' + t[2] + '">' + n + '</div><div style="font-size:11.5px;color:#64748b">' + t[1] + '</div></div>';
  });
  var s = _abData.summary;
  tiles += '<div style="align-self:center;font-size:11.5px;color:#64748b;margin-left:4px" data-testid="ab-split">' + s.machine + ' by punch machine · ' + s.app + ' by app' + (_abData.is_today ? ' · ' + s.still_in + ' still in · ' + s.checked_out + ' punched out' : '') + '</div></div>';
  document.getElementById('ab-tiles').innerHTML = tiles;
  var keysF = _abFilter ? (_AB_TILES.filter(function (t) { return t[0] === _abFilter; })[0] || [0, 0, 0, []])[3] : [];
  var xl = document.getElementById('ab-excel');
  if (xl) xl.setAttribute('href', API + '/attendance/board/export' + _abQ() + (keysF.length ? '&status=' + keysF.join(',') : ''));
  if (xl && _abData.excel) { xl.setAttribute('data-dl-ok', ''); xl.removeAttribute('data-dl-hidden'); xl.style.removeProperty('display'); }   // pt.616 — the server says who gets the Excel
  else if (xl) { xl.removeAttribute('data-dl-ok'); if (typeof _hideDownloadButtons === 'function') _hideDownloadButtons(xl.parentNode); }
  var keys = _abFilter ? (_AB_TILES.filter(function (t) { return t[0] === _abFilter; })[0] || [0, 0, 0, []])[3] : null;
  var q = (_abSearch || '').trim().toLowerCase();
  var rows = _abData.rows.filter(function (x) { return (!keys || keys.indexOf(x.status) >= 0) && (!q || x.name.toLowerCase().indexOf(q) >= 0 || x.employee_id.indexOf(q) >= 0); });
  var body = document.getElementById('ab-body');
  if (!rows.length) { body.innerHTML = '<div data-testid="ab-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">Nobody matches this filter.</div>'; return; }
  var by = {}, order = [];
  rows.forEach(function (x) { if (!by[x.branch]) { by[x.branch] = []; order.push(x.branch); } by[x.branch].push(x); });
  var stores = {}; (_abData.stores || []).forEach(function (st) { stores[st.branch] = st; });
  body.innerHTML = order.map(function (b) { return _abStoreHtml(b, by[b], stores[b] || {}); }).join('');
}

function _abSrc(src, place) {
  if (!src) return '';
  var m = src === 'machine';
  return '<span style="display:inline-block;margin-left:5px;padding:1px 6px;border-radius:6px;font-size:10.5px;font-weight:700;background:' + (m ? '#E0F2FE' : '#FCE7F3') + ';color:' + (m ? '#0369A1' : '#BE185D') + '"><i class="fas ' + (m ? 'fa-fingerprint' : 'fa-mobile-screen') + '" style="margin-right:3px"></i>' + (m ? 'Machine' : 'App') + (place ? ' · ' + _abEsc(place) : '') + '</span>';
}

function _abStoreHtml(b, rows, st) {
  var key = b.replace(/[^A-Za-z0-9]/g, '');
  var h = '<div data-testid="ab-store-' + key + '" style="background:#fff;border:1px solid #E2E8F0;border-radius:14px;margin-bottom:14px;overflow:hidden">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;padding:10px 14px;background:#F8FAFC;border-bottom:1px solid #E2E8F0"><div style="font-weight:800;color:#1E293B">' + _abEsc(b) + ' <span style="font-weight:600;color:#64748b;font-size:12px">· ' + (st.in || 0) + ' of ' + (st.total || rows.length) + ' in' + (st.late ? ' · <span style="color:#B45309">' + st.late + ' late</span>' : '') + (st.not_in ? ' · <span style="color:#B42318">' + st.not_in + ' not in yet</span>' : '') + (st.absent ? ' · <span style="color:#B42318">' + st.absent + ' absent</span>' : '') + '</span></div>';
  if (!st.rostered && b !== 'HO') h += '<div data-testid="ab-noroster-' + key + '" style="font-size:11px;color:#92400E;background:#FFF7ED;border-radius:6px;padding:2px 8px">No published duty roster for this day — lateness not checked</div>';
  h += '</div><table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:8px 14px">Staff</th><th style="padding:8px">Duty</th><th style="padding:8px">Punch in</th><th style="padding:8px">Punch out</th><th style="padding:8px">Hours</th><th style="padding:8px">Status</th></tr></thead><tbody>';
  rows.forEach(function (x) {
    var p = _AB_PILL[x.status] || ['#F1F5F9', '#475569'];
    var extra = x.status === 'late' ? ' +' + x.late_min + ' min' : (x.status === 'not_in' && x.late_min ? ' · ' + x.late_min + ' min after shift start' : '');
    var hours = x.hours_text ? _abEsc(x.hours_text) : (x.still_in ? '<span style="color:#047857">on duty ' + _abEsc(x.hours_so_far_text || '') + '</span>' : '—');
    h += '<tr data-testid="ab-row-' + x.employee_id + '" style="border-top:1px solid #F1F5F9">';
    h += '<td style="padding:8px 14px"><b>' + _abEsc(x.name) + '</b><div style="font-size:10.5px;color:#64748b">' + _abEsc(x.employee_id) + (x.designation ? ' · ' + _abEsc(x.designation) : '') + '</div></td>';
    h += '<td style="padding:8px">' + (x.duty ? _abEsc(x.duty) : '<span style="color:#94A3B8">—</span>') + '</td>';
    h += '<td style="padding:8px" data-testid="ab-in-' + x.employee_id + '">' + (x.check_in ? '<b>' + x.check_in + '</b>' + _abSrc(x.in_source, x.in_place) : '—') + (x.geo_flag ? '<div style="font-size:10.5px;color:#92400E">📍 ' + _abEsc(x.geo_flag) + '</div>' : '') + '</td>';
    h += '<td style="padding:8px" data-testid="ab-out-' + x.employee_id + '">' + (x.check_out ? '<b>' + x.check_out + '</b>' + _abSrc(x.out_source, x.out_place) : '—') + '</td>';
    h += '<td style="padding:8px" data-testid="ab-hours-' + x.employee_id + '">' + hours + '</td>';
    h += '<td style="padding:8px"><span data-testid="ab-status-' + x.employee_id + '" style="background:' + p[0] + ';color:' + p[1] + ';border-radius:6px;padding:2px 8px;font-weight:700;font-size:11.5px;white-space:nowrap">' + _abEsc(x.status_label) + extra + '</span>' + (x.note ? '<div style="font-size:10.5px;color:#64748b;margin-top:2px">' + _abEsc(x.note) + '</div>' : '') + '</td></tr>';
  });
  return h + '</tbody></table></div>';
}
