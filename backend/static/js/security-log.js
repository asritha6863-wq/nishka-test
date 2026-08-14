// pt.153 — Security Log: review blocked screenshot / capture attempts
// (who / when / page / method / platform) with filters. Admins + directors.
// Data comes from the security_events collection via
// GET /api/security/screenshot-attempts.
var _secLog = { q: '', method: '', platform: '', date_from: '', date_to: '' };

async function renderSecurityLog(c) {
  c.innerHTML = '<div class="card"><h3 style="color:#EF4444;margin:0 0 4px"><i class="fas fa-shield-halved" style="margin-right:6px"></i>Security Log</h3><p style="color:#888;font-size:13px;margin:0">Loading screenshot attempts…</p></div>';
  await secLogLoad(c);
}

async function secLogLoad(c) {
  var eid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  var params = new URLSearchParams();
  params.set('employee_id', eid);
  params.set('limit', '500');
  if (_secLog.q) params.set('q', _secLog.q);
  if (_secLog.method) params.set('method', _secLog.method);
  if (_secLog.platform) params.set('platform', _secLog.platform);
  if (_secLog.date_from) params.set('date_from', _secLog.date_from);
  if (_secLog.date_to) params.set('date_to', _secLog.date_to);
  var d;
  try {
    var res = await fetch(API + '/security/screenshot-attempts?' + params.toString());
    if (res.status === 403) { c.innerHTML = '<div class="card"><h3 style="color:#EF4444">Security Log</h3><p style="color:#B91C1C">You do not have access to security events.</p></div>'; return; }
    d = await res.json();
  } catch (e) { c.innerHTML = '<div class="card"><p style="color:red">Error: ' + secLogEsc(e.message) + '</p></div>'; return; }
  c.innerHTML = secLogHtml(d);
}

function secLogEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m]; }); }
function secLogFmt(at) {
  if (!at) return '—';
  var m = String(at).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return secLogEsc(at);
  return m[3] + '/' + m[2] + '/' + m[1] + ' ' + m[4] + ':' + m[5];
}

function secLogHtml(d) {
  var rows = d.attempts || [];
  var methodOpts = ['<option value="">All methods</option>'].concat((d.methods || []).map(function (m) { return '<option value="' + secLogEsc(m) + '"' + (_secLog.method === m ? ' selected' : '') + '>' + secLogEsc(m) + '</option>'; })).join('');
  var platOpts = ['<option value="">All platforms</option>'].concat((d.platforms || []).map(function (p) { return '<option value="' + secLogEsc(p) + '"' + (_secLog.platform === p ? ' selected' : '') + '>' + secLogEsc(p) + '</option>'; })).join('');
  var h = '<div class="card" data-testid="security-log-page" style="border-left:4px solid #EF4444">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:6px">';
  h += '<div><h3 style="color:#EF4444;margin:0 0 2px"><i class="fas fa-shield-halved" style="margin-right:6px"></i>Security Log</h3><div style="font-size:12px;color:#888">Blocked screenshot / capture attempts · <b>' + (d.total_all || 0) + '</b> total · <b style="color:#EF4444">' + (d.last_24h || 0) + '</b> in last 24h.</div></div>';
  h += '<button class="btn" onclick="secLogExport()" data-testid="sec-log-export" style="background:#334155;color:#fff"><i class="fas fa-download" style="margin-right:5px"></i>Export CSV</button>';
  h += '</div>';
  // filters
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin:12px 0;padding:12px;background:#F8FAFC;border-radius:8px">';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Search (staff / page)</label><input id="sec-log-q" data-testid="sec-log-q" value="' + secLogEsc(_secLog.q) + '" placeholder="Name or ID…" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px;width:180px"></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Method</label><select id="sec-log-method" data-testid="sec-log-method" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + methodOpts + '</select></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Platform</label><select id="sec-log-platform" data-testid="sec-log-platform" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + platOpts + '</select></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">From</label><input type="date" id="sec-log-from" data-testid="sec-log-from" value="' + secLogEsc(_secLog.date_from) + '" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px"></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">To</label><input type="date" id="sec-log-to" data-testid="sec-log-to" value="' + secLogEsc(_secLog.date_to) + '" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px"></div>';
  h += '<button class="btn btn-primary" onclick="secLogApply()" data-testid="sec-log-apply">Apply</button>';
  h += '<button class="btn" onclick="secLogClear()" data-testid="sec-log-clear" style="background:#E2E8F0">Clear</button>';
  h += '</div>';
  // table
  h += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="sec-log-table">';
  h += '<thead><tr style="background:#FEF2F2;color:#991B1B;text-align:left"><th style="padding:8px 10px">When (GST)</th><th style="padding:8px 10px">Staff</th><th style="padding:8px 10px">ID</th><th style="padding:8px 10px">Method</th><th style="padding:8px 10px">Platform</th><th style="padding:8px 10px">Page</th></tr></thead><tbody>';
  if (!rows.length) {
    h += '<tr><td colspan="6" style="padding:20px;text-align:center;color:#94A3B8">No screenshot attempts match these filters.</td></tr>';
  } else {
    rows.forEach(function (r, i) {
      h += '<tr data-testid="sec-log-row-' + i + '" style="border-top:1px solid #F1F5F9">';
      h += '<td style="padding:8px 10px;white-space:nowrap">' + secLogFmt(r.at) + '</td>';
      h += '<td style="padding:8px 10px;font-weight:600">' + secLogEsc(r.name || 'Unknown') + '</td>';
      h += '<td style="padding:8px 10px;color:#64748B">' + secLogEsc(r.employee_id || '—') + '</td>';
      var _pc = (r.method === 'possible-capture');
      var _pill = _pc ? 'background:#FEF3C7;color:#B45309' : 'background:#FEE2E2;color:#B91C1C';
      h += '<td style="padding:8px 10px"><span style="' + _pill + ';border-radius:6px;padding:2px 8px;font-size:11px;font-weight:700">' + secLogEsc(r.method || 'unknown') + '</span></td>';
      h += '<td style="padding:8px 10px;color:#475569">' + secLogEsc(r.platform || '—') + '</td>';
      h += '<td style="padding:8px 10px;color:#64748B;font-size:12px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + secLogEsc(r.page || '—') + '</td>';
      h += '</tr>';
    });
  }
  h += '</tbody></table></div>';
  h += '<div style="font-size:11px;color:#94A3B8;margin-top:10px">Showing ' + rows.length + ' event(s). Web/OS screenshots cannot be fully blocked — these are detected attempts (PrintScreen, print/save, right-click, native capture) that were warned + logged. <b>possible-capture</b> (amber) = the window lost focus — a likely snip / OS screenshot — so we log <b>who was on screen</b> even though the capture itself can\'t be blocked.</div>';
  h += '</div>';
  window._secLogRows = rows;
  return h;
}

function secLogApply() {
  _secLog.q = (document.getElementById('sec-log-q') || {}).value || '';
  _secLog.method = (document.getElementById('sec-log-method') || {}).value || '';
  _secLog.platform = (document.getElementById('sec-log-platform') || {}).value || '';
  _secLog.date_from = (document.getElementById('sec-log-from') || {}).value || '';
  _secLog.date_to = (document.getElementById('sec-log-to') || {}).value || '';
  secLogLoad(document.getElementById('content'));
}
function secLogClear() {
  _secLog = { q: '', method: '', platform: '', date_from: '', date_to: '' };
  secLogLoad(document.getElementById('content'));
}
function secLogExport() {
  var rows = window._secLogRows || [];
  if (!rows.length) { alert('Nothing to export.'); return; }
  var headers = ['When (GST)', 'Staff', 'Employee ID', 'Method', 'Platform', 'Page', 'IP'];
  var esc = function (v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; };
  var lines = [headers.join(',')].concat(rows.map(function (r) { return [esc(secLogFmt(r.at)), esc(r.name), esc(r.employee_id), esc(r.method), esc(r.platform), esc(r.page), esc(r.ip)].join(','); }));
  var blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  var url = URL.createObjectURL(blob);
  var a = document.createElement('a');
  a.href = url; a.download = 'security-log-' + new Date().toISOString().slice(0, 10) + '.csv';
  a.click(); URL.revokeObjectURL(url);
}
