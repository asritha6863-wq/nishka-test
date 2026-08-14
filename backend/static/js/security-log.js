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
  // Config + repeat offenders (best-effort — don't block the table if they fail)
  try { var cr = await fetch(API + '/security/config'); window._secCfg = cr.ok ? await cr.json() : {}; } catch (e) { window._secCfg = {}; }
  try { var orr = await fetch(API + '/security/repeat-offenders?employee_id=' + encodeURIComponent(eid)); window._secOff = orr.ok ? await orr.json() : { offenders: [] }; } catch (e) { window._secOff = { offenders: [] }; }
  c.innerHTML = secLogHtml(d);
}

function secLogIsAdmin() {
  try { return !!(currentUser && (currentUser.is_admin || currentUser.role === 'superadmin' || currentUser.role === 'admin')); } catch (e) { return false; }
}
function secLogOffendersHtml() {
  var o = window._secOff || {}; var list = o.offenders || [];
  if (!list.length) return '';
  var h = '<div class="card" data-testid="sec-log-offenders" style="margin-bottom:14px;background:#FEF2F2;border:1px solid #FCA5A5;border-left:4px solid #DC2626">';
  h += '<div style="font-weight:800;color:#B91C1C;font-size:13px;margin-bottom:6px"><i class="fas fa-user-shield" style="margin-right:6px"></i>Repeat offenders <span style="font-weight:500;color:#991B1B">(&ge; ' + o.threshold + ' attempts in ' + o.window_days + ' day(s))</span></div>';
  h += '<div style="display:flex;flex-wrap:wrap;gap:8px">';
  list.forEach(function (r) { h += '<span style="background:#fff;border:1px solid #FCA5A5;border-radius:999px;padding:4px 10px;font-size:12px;color:#7F1D1D"><b>' + secLogEsc(r.name || r.employee_id) + '</b> · ' + r.count + ' attempts</span>'; });
  h += '</div><div style="font-size:11px;color:#B91C1C;margin-top:8px">Oversight has been emailed. (Excludes "possible-capture" focus-loss events.)</div></div>';
  return h;
}
function secLogSettingsHtml() {
  if (!secLogIsAdmin()) return '';
  var cfg = window._secCfg || {};
  var op = (typeof cfg.watermark_opacity === 'number') ? cfg.watermark_opacity : 0.11;
  var th = cfg.repeat_offender_threshold || 3;
  var wd = cfg.repeat_offender_window_days || 7;
  var on = cfg.screenshot_protection_enabled !== false;
  var h = '<div class="card" data-testid="sec-log-settings" style="margin-bottom:14px;border-left:4px solid #6366F1">';
  h += '<div style="font-weight:800;color:#4338CA;font-size:13px;margin-bottom:10px"><i class="fas fa-sliders" style="margin-right:6px"></i>Protection Settings <span style="font-weight:500;color:#94A3B8">(admin)</span></div>';
  h += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#444;margin-bottom:12px"><input type="checkbox" id="sec-cfg-enabled" data-testid="sec-cfg-enabled" ' + (on ? 'checked' : '') + '> Screenshot protection ON (detect, blur, warn, log)</label>';
  h += '<div style="margin-bottom:12px"><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:4px">Watermark strength: <span id="sec-cfg-op-val" style="color:#4338CA">' + Math.round(op * 100) + '%</span></label>';
  h += '<input type="range" id="sec-cfg-opacity" data-testid="sec-cfg-opacity" min="3" max="40" value="' + Math.round(op * 100) + '" style="width:260px" oninput="document.getElementById(\'sec-cfg-op-val\').textContent=this.value+\'%\'"></div>';
  h += '<div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-bottom:12px">';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Alert after (attempts)</label><input type="number" id="sec-cfg-threshold" data-testid="sec-cfg-threshold" value="' + th + '" min="1" max="50" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Within (days)</label><input type="number" id="sec-cfg-window" data-testid="sec-cfg-window" value="' + wd + '" min="1" max="90" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '</div>';
  h += '<button class="btn btn-primary" data-testid="sec-cfg-save" onclick="secSaveConfig()">Save protection settings</button>';
  h += '<span id="sec-cfg-msg" style="font-size:12px;margin-left:10px"></span>';
  h += '</div>';
  return h;
}
async function secSaveConfig() {
  var eid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  var body = {
    employee_id: eid,
    enabled: (document.getElementById('sec-cfg-enabled') || {}).checked,
    watermark_opacity: (parseInt((document.getElementById('sec-cfg-opacity') || {}).value, 10) || 11) / 100,
    repeat_offender_threshold: parseInt((document.getElementById('sec-cfg-threshold') || {}).value, 10) || 3,
    repeat_offender_window_days: parseInt((document.getElementById('sec-cfg-window') || {}).value, 10) || 7
  };
  var msg = document.getElementById('sec-cfg-msg');
  try {
    var res = await fetch(API + '/security/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await res.json();
    if (!res.ok) { if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Error: ' + (d.detail || 'Failed'); } return; }
    if (msg) { msg.style.color = '#10B981'; msg.textContent = 'Saved. Watermark updates on next page load.'; }
    window._secCfg = d;
  } catch (e) { if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Error: ' + e.message; } }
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
  var h = secLogOffendersHtml() + secLogSettingsHtml() + '<div class="card" data-testid="security-log-page" style="border-left:4px solid #EF4444">';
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
