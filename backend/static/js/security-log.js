// pt.153 — Security Log: review blocked screenshot / capture attempts
// (who / when / page / method / platform) with filters. Admins + directors.
// Data comes from the security_events collection via
// GET /api/security/screenshot-attempts.
var _secLog = { q: '', method: '', platform: '', date_from: '', date_to: '', branch: '' };
var _secTab = 'screenshots'; // 'screenshots' | 'blocked'
var _secBlocked = { q: '', days: 30 };

async function renderSecurityLog(c) {
  c.innerHTML = '<div class="card"><h3 style="color:#EF4444;margin:0 0 4px"><i class="fas fa-shield-halved" style="margin-right:6px"></i>Security Log</h3><p style="color:#888;font-size:13px;margin:0">Loading…</p></div>';
  if (_secTab === 'blocked') await secBlockedLoad(c); else if (_secTab === 'viewas') await secViewAsLoad(c); else await secLogLoad(c);
}

// pt.617 — View As Staff: who looked at the portal / the app as whom (Super Admin and 007 only may do it; the person is not told)
var _secViewAsDays = 30;
async function secViewAsLoad(c) {
  var d;
  try {
    var res = await fetch(API + '/security/view-as?days=' + _secViewAsDays);
    if (res.status === 403) { c.innerHTML = '<div class="card"><h3 style="color:#EF4444">Security Log</h3><p style="color:#B91C1C">You do not have access to security events.</p></div>'; return; }
    d = await res.json();
  } catch (e) { c.innerHTML = '<div class="card"><p style="color:red">Error: ' + secLogEsc(e.message) + '</p></div>'; return; }
  var rows = d.views || [], td = 'padding:8px 10px;border-bottom:1px solid #F3F4F6;text-align:left;vertical-align:top';
  var h = '<div class="card" data-testid="sec-viewas-page" style="border-left:4px solid #EF4444">' + secTabsHtml()
    + '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px"><div><h3 style="color:#EF4444;margin:0 0 2px"><i class="fas fa-eye" style="margin-right:6px"></i>View As Staff</h3>'
    + '<div style="font-size:12px;color:#888">Every time Super Admin or 007 looked at the admin portal or the staff app as another person. View only — nothing can be changed while viewing. <b data-testid="sec-viewas-total">' + rows.length + '</b> in this period.</div></div>'
    + '<select data-testid="sec-viewas-days" onchange="_secViewAsDays=+this.value;renderSecurityLog(document.getElementById(\'content\'))" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px">'
    + [[7, 'Last 7 days'], [30, 'Last 30 days'], [90, 'Last 90 days'], [365, 'Last 12 months']].map(function (x) { return '<option value="' + x[0] + '"' + (x[0] === _secViewAsDays ? ' selected' : '') + '>' + x[1] + '</option>'; }).join('') + '</select></div>';
  if (!rows.length) h += '<p data-testid="sec-viewas-empty" style="color:#888">Nobody used View As Staff in this period.</p>';
  else {
    h += '<div style="overflow:auto"><table data-testid="sec-viewas-table" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#6B7280;font-size:11.5px;text-transform:uppercase">'
      + ['When (UAE)', 'Who looked', 'Looked as', 'Why', 'Where', 'For', 'Pages opened', 'State', 'From'].map(function (x) { return '<th style="' + td + '">' + x + '</th>'; }).join('') + '</tr></thead><tbody>'
      + rows.map(function (v, i) {
        return '<tr data-testid="sec-viewas-row-' + i + '"><td style="' + td + ';white-space:nowrap">' + secGstFmt(v.at) + '</td>'
          + '<td style="' + td + '"><b>' + secLogEsc(v.name) + '</b> #' + secLogEsc(v.employee_id) + '</td>'
          + '<td style="' + td + '"><b>' + secLogEsc(v.target_name) + '</b> #' + secLogEsc(v.target_id) + '<div style="font-size:11.5px;color:#64748B">' + secLogEsc(String(v.target_role || '').toUpperCase()) + '</div></td>'
          + '<td data-testid="sec-viewas-why-' + i + '" style="' + td + ';max-width:240px">' + (v.reason ? secLogEsc(v.reason) : '<span style="color:#94A3B8">—</span>') + '</td>'
          + '<td style="' + td + '">' + (v.surface === 'portal' ? 'Admin portal' : 'Staff app') + (v.one_click ? '<div style="font-size:11.5px;color:#64748B">one click from the portal</div>' : '') + '</td><td style="' + td + '">' + (v.minutes != null ? v.minutes + ' min' : '—') + '</td><td style="' + td + '">' + (v.requests || 0) + '</td>'
          + '<td style="' + td + '">' + (v.state === 'not_opened' ? '<span style="color:#64748B">Not opened</span>' : v.open ? '<b style="color:#B45309">Open now</b>' : '<span style="color:#047857">Ended</span>') + '</td>'
          + '<td style="' + td + ';font-size:12px;color:#64748B">' + secLogEsc(v.device_label || '') + '<div>' + secLogEsc(v.ip || '') + '</div></td></tr>';
      }).join('') + '</tbody></table></div>';
  }
  c.innerHTML = h + '</div>';
}

// ── Tabs: Screenshot Attempts | Blocked Attempts (identity gate) ──────────
function secTabsHtml() {
  var n = (window._secBlockedSummary && window._secBlockedSummary.last_24h) || 0;
  var tab = function (key, label, testid, badge) {
    var on = _secTab === key;
    return '<button data-testid="' + testid + '" onclick="secSwitchTab(\'' + key + '\')" style="border:none;cursor:pointer;padding:9px 16px;border-radius:8px 8px 0 0;font-weight:700;font-size:13px;' + (on ? 'background:#fff;color:#B91C1C;border:1px solid #FCA5A5;border-bottom:none' : 'background:transparent;color:#64748B') + '">' + label + (badge ? ' <span style="background:#EF4444;color:#fff;border-radius:999px;font-size:10px;padding:1px 7px;margin-left:4px" data-testid="sec-blocked-tab-badge">' + badge + '</span>' : '') + '</button>';
  };
  return '<div style="display:flex;gap:4px;border-bottom:1px solid #FCA5A5;margin-bottom:14px;padding:0 6px" data-testid="sec-tabs">'
    + tab('screenshots', '<i class="fas fa-camera" style="margin-right:6px"></i>Screenshot Attempts', 'sec-tab-screenshots', 0)
    + tab('blocked', '<i class="fas fa-user-secret" style="margin-right:6px"></i>Blocked Attempts', 'sec-tab-blocked', n)
    + tab('viewas', '<i class="fas fa-eye" style="margin-right:6px"></i>View As Staff', 'sec-tab-viewas', 0)
    + '</div>';
}
function secSwitchTab(key) {
  _secTab = key;
  renderSecurityLog(document.getElementById('content'));
}
async function secBlockedSummary() {
  try { var r = await fetch(API + '/security/blocked-attempts/summary'); window._secBlockedSummary = r.ok ? await r.json() : null; } catch (e) { window._secBlockedSummary = null; }
}

async function secBlockedLoad(c) {
  var params = new URLSearchParams();
  params.set('limit', '500');
  params.set('days', String(_secBlocked.days || 30));
  if (_secBlocked.q) params.set('q', _secBlocked.q);
  var d;
  try {
    var res = await fetch(API + '/security/blocked-attempts?' + params.toString());
    if (res.status === 403) { c.innerHTML = '<div class="card"><h3 style="color:#EF4444">Security Log</h3><p style="color:#B91C1C">You do not have access to security events.</p></div>'; return; }
    d = await res.json();
  } catch (e) { c.innerHTML = '<div class="card"><p style="color:red">Error: ' + secLogEsc(e.message) + '</p></div>'; return; }
  window._secBlockedSummary = { last_24h: d.last_24h || 0, total_all: d.total_all || 0 };
  try { var lr = await fetch(API + '/security/auto-locks?days=' + (_secBlocked.days || 30)); window._secLocks = lr.ok ? await lr.json() : null; } catch (e) { window._secLocks = null; }
  c.innerHTML = secBlockedHtml(d);
}

// ── Auto-locks + new-device sign-ins + weekly digest controls ─────────────
function secLocksHtml() {
  var L = window._secLocks || {};
  var cur = L.current || [];
  var hist = L.history || [];
  var devs = L.new_devices || [];
  var st = L.settings || {};
  var admin = secLogIsAdmin();
  var geos = L.geo_flags || [];
  var h = '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:12px 0" data-testid="sec-locks-panel">';
  // auto-locks
  h += '<div style="background:#FFF7ED;border:1px solid #FDBA74;border-radius:10px;padding:12px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center"><b style="color:#9A3412"><i class="fas fa-lock" style="margin-right:6px"></i>Auto-locked accounts</b><span style="font-size:11px;color:#9A3412">rule: ' + (st.impersonation_max_attempts || 10) + ' blocked in ' + (st.impersonation_window_minutes || 60) + ' min → ' + (st.impersonation_lock_minutes || 30) + ' min lock + HR notified</span></div>';
  if (!cur.length) {
    h += '<div style="font-size:12px;color:#9A3412;margin-top:8px" data-testid="sec-locks-none">No account is auto-locked right now.' + (hist.length ? ' <span style="color:#B45309">' + hist.length + ' lock(s) in this period.</span>' : '') + '</div>';
  } else {
    cur.forEach(function (u, i) {
      h += '<div data-testid="sec-lock-row-' + i + '" style="display:flex;justify-content:space-between;align-items:center;gap:8px;background:#fff;border:1px solid #FED7AA;border-radius:8px;padding:8px 10px;margin-top:8px;font-size:13px">'
        + '<div><b>' + secLogEsc(u.name || 'Unknown') + '</b> <span style="color:#64748B">' + secLogEsc(u.employee_id) + (u.role ? ' · ' + secLogEsc(u.role) : '') + '</span><div style="font-size:11px;color:#9A3412">' + (u.lock_attempt_count || '?') + ' blocked attempts · locked until ' + secGstFmt(u.locked_until) + '</div></div>'
        + (admin ? '<button class="btn" onclick="secUnlock(\'' + secLogEsc(u.employee_id) + '\')" data-testid="sec-unlock-' + secLogEsc(u.employee_id) + '" style="background:#16A34A;color:#fff;padding:5px 10px;font-size:12px"><i class="fas fa-unlock" style="margin-right:4px"></i>Unlock now</button>' : '')
        + '</div>';
    });
  }
  h += '</div>';
  // new devices
  h += '<div style="background:#F0F9FF;border:1px solid #7DD3FC;border-radius:10px;padding:12px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center"><b style="color:#075985"><i class="fas fa-mobile-screen" style="margin-right:6px"></i>New-device sign-ins</b><span style="font-size:11px;color:#075985">' + devs.length + ' in period · owner e-mailed</span></div>';
  if (!devs.length) {
    h += '<div style="font-size:12px;color:#075985;margin-top:8px" data-testid="sec-newdev-none">No sign-ins from previously unseen devices.</div>';
  } else {
    h += '<div style="max-height:170px;overflow-y:auto;margin-top:8px" data-testid="sec-newdev-list">';
    devs.slice(0, 40).forEach(function (d, i) {
      var st = (d.email && d.email !== '\u2014') ? d.email : d.whatsapp; var lbl = (d.email && d.email !== '\u2014') ? 'Email' : 'WA';
      var wa = st === 'sent' ? '<span style="color:#15803D">' + lbl + ' sent' + (d.email_kind ? ' (' + secLogEsc(d.email_kind) + ')' : '') + '</span>' : st === 'suppressed' ? '<span style="color:#B45309">' + lbl + ' suppressed (preview)</span>' : '<span style="color:#B91C1C">' + secLogEsc(st || '') + '</span>';
      h += '<div data-testid="sec-newdev-row-' + i + '" style="font-size:12px;padding:5px 0;border-top:1px solid #E0F2FE"><b>' + secLogEsc(d.name || 'Unknown') + '</b> <span style="color:#64748B">' + secLogEsc(d.employee_id) + '</span> · ' + secLogEsc(d.device_label || '—') + ' · ' + secLogEsc(d.ip || '—') + ' · ' + secGstFmt(d.at) + ' · ' + wa + '</div>';
    });
    h += '</div>';
  }
  h += '</div>';
  // location flags
  h += '<div style="background:#F0FDFA;border:1px solid #5EEAD4;border-radius:10px;padding:12px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap"><b style="color:#0F766E"><i class="fas fa-location-dot" style="margin-right:6px"></i>Location flags</b><span style="font-size:11px;color:#0F766E">' + geos.length + ' in period</span>'
    + '<button class="btn" onclick="secTravelModal()" data-testid="sec-travel-btn" style="background:#0F766E;color:#fff;padding:3px 9px;font-size:11px"><i class="fas fa-plane" style="margin-right:4px"></i>Travel whitelist</button></div>';
  if (!geos.length) {
    h += '<div style="font-size:12px;color:#0F766E;margin-top:8px" data-testid="sec-geo-none">All sign-ins came from known UAE locations.</div>';
  } else {
    h += '<div style="max-height:170px;overflow-y:auto;margin-top:8px" data-testid="sec-geo-list">';
    geos.slice(0, 40).forEach(function (g, i) {
      var out = (g.geo_flags || []).indexOf('outside_uae') >= 0;
      var geo = g.geo || {};
      var place = [geo.city, geo.country].filter(function (x) { return x && x !== 'Unknown' && x !== 'Local'; }).join(', ') || 'unknown place';
      var rt = g.recent_travel || null;
      var rtPill = rt ? '<span data-testid="sec-geo-recent-travel-' + i + '" title="Declared travel ended ' + secLogEsc(secTravelDmy(rt.to_date)) + (rt.country ? ' · ' + secLogEsc(rt.country) : '') + '" style="background:#F0FDFA;color:#0F766E;border:1px solid #99F6E4;border-radius:8px;padding:1px 7px;font-weight:700;font-size:10px;margin-right:6px"><i class="fas fa-plane" style="margin-right:3px"></i>RECENTLY TRAVELLING · until ' + secLogEsc(secTravelDmy(rt.to_date).slice(0, 5)) + '</span>' : '';
      h += '<div data-testid="sec-geo-row-' + i + '" style="font-size:12px;padding:5px 0;border-top:1px solid #CCFBF1"><span style="background:' + (out ? '#FEE2E2;color:#B91C1C' : '#E0F2FE;color:#075985') + ';border-radius:8px;padding:1px 7px;font-weight:700;font-size:10px;margin-right:6px">' + (out ? 'OUTSIDE UAE' : 'NEW CITY') + '</span>' + rtPill + '<b>' + secLogEsc(g.name || 'Unknown') + '</b> <span style="color:#64748B">' + secLogEsc(g.employee_id) + '</span> · ' + secLogEsc(place) + ' · ' + secLogEsc(g.device_label || '—') + ' · ' + secGstFmt(g.at) + '</div>';
    });
    h += '</div>';
  }
  h += '</div></div>';
  return h;
}
async function secUnlock(eid) {
  if (!confirm('Unlock ' + eid + ' now? They will be able to sign in again immediately.')) return;
  var res = await fetch(API + '/unlock-account/' + encodeURIComponent(eid), { method: 'POST' });
  var d = await res.json().catch(function () { return {}; });
  if (!res.ok) { alert(d.detail || 'Could not unlock'); return; }
  secBlockedLoad(document.getElementById('content'));
}
async function secDigestPreview() {
  var res = await fetch(API + '/security-digest/preview');
  var d = await res.json().catch(function () { return {}; });
  if (!res.ok) { alert(d.detail || 'Could not build the digest'); return; }
  var ex = document.getElementById('sec-digest-modal'); if (ex) ex.remove();
  var m = document.createElement('div');
  m.id = 'sec-digest-modal';
  var sched = d.schedule || {};
  var days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var when = (sched.days_of_week || [0]).map(function (x) { return days[x] || x; }).join('/') + ' ' + (sched.fire_time_uae || '09:00') + ' GST' + (sched.enabled ? '' : ' (disabled)');
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:820px;width:100%;max-height:92vh;display:flex;flex-direction:column;overflow:hidden" data-testid="sec-digest-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;padding:14px 18px;border-bottom:1px solid #E5E7EB"><div><b style="color:#0F172A">Weekly Security Digest — preview</b><div style="font-size:12px;color:#64748B">Sends ' + secLogEsc(when) + ' to: ' + secLogEsc((d.recipients || []).join(', ') || '(no recipients — set HR emails / escalation recipients in Email Settings)') + '</div></div><button onclick="document.getElementById(\'sec-digest-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="sec-digest-close">&times;</button></div>'
    + '<iframe data-testid="sec-digest-frame" style="flex:1;border:none;min-height:520px;background:#F3F4F6"></iframe>'
    + '<div style="display:flex;justify-content:flex-end;gap:8px;padding:12px 18px;border-top:1px solid #E5E7EB"><button class="btn" style="background:#E5E7EB" onclick="document.getElementById(\'sec-digest-modal\').remove()">Close</button><button class="btn" style="background:#0F172A;color:#fff" onclick="secDigestSend()" data-testid="sec-digest-send"><i class="fas fa-paper-plane" style="margin-right:6px"></i>Email digest now</button></div>'
    + '</div></div>';
  document.body.appendChild(m);
  m.querySelector('iframe').srcdoc = d.html || '';
}
async function secDigestSend() {
  if (!confirm('Email the weekly security digest to the admin/HR recipients now?')) return;
  var res = await fetch(API + '/security-digest/run-now', { method: 'POST' });
  var d = await res.json().catch(function () { return {}; });
  if (!res.ok) { alert(d.detail || 'Could not send'); return; }
  if (d.suppressed) alert('Preview pod (SAFETY_MODE): the digest was built for ' + (d.recipients || []).length + ' recipient(s) but email sending is suppressed here. It will send normally on the live server.');
  else if (d.sent) alert('Digest emailed to ' + d.sent + ' recipient(s).');
  else alert('Digest not sent: ' + (d.error || d.reason || 'unknown error'));
}

function secBlockedHtml(d) {
  var rows = d.attempts || [];
  var offenders = d.offenders || [];
  var h = '<div class="card" data-testid="sec-blocked-page" style="border-left:4px solid #EF4444">' + secTabsHtml();
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:6px">';
  h += '<div><h3 style="color:#EF4444;margin:0 0 2px"><i class="fas fa-user-secret" style="margin-right:6px"></i>Blocked Impersonation Attempts</h3><div style="font-size:12px;color:#888">Requests the session gate refused because the caller claimed <b>someone else\'s identity</b> (requested_by / employee_id ≠ signed-in user). <b>' + (d.total_all || 0) + '</b> total · <b style="color:#EF4444">' + (d.last_24h || 0) + '</b> in last 24h.</div></div>';
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
  if (secLogIsAdmin() || /^(hr|coo|chairman|md)$/i.test(String((currentUser || {}).role || ''))) {
    h += '<button class="btn" onclick="secDigestPreview()" data-testid="sec-digest-preview" style="background:#0F172A;color:#fff"><i class="fas fa-envelope-open-text" style="margin-right:5px"></i>Weekly digest</button>';
    h += '<button class="btn" onclick="secMonthlyModal()" data-testid="sec-monthly-btn" style="background:#8B1A3A;color:#fff"><i class="fas fa-file-pdf" style="margin-right:5px"></i>Monthly PDF</button>';
    h += '<button class="btn" onclick="secDailyModal()" data-testid="sec-daily-btn" style="background:#1D4ED8;color:#fff"><i class="fas fa-sun" style="margin-right:5px"></i>Daily sign-in digest</button>';
  }
  h += '<button class="btn" onclick="secBlockedExport()" data-testid="sec-blocked-export" style="background:#334155;color:#fff"><i class="fas fa-download" style="margin-right:5px"></i>Export CSV</button>';
  h += '</div></div>';
  h += secLocksHtml();
  // per-person counts
  if (offenders.length) {
    h += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0" data-testid="sec-blocked-offenders">';
    offenders.slice(0, 12).forEach(function (o, i) {
      var hot = o.count >= 5;
      h += '<span data-testid="sec-blocked-offender-' + i + '" onclick="secBlockedFilterPerson(\'' + secLogEsc(o.employee_id) + '\')" title="Filter to this person" style="cursor:pointer;display:inline-flex;align-items:center;gap:6px;background:' + (hot ? '#FEE2E2' : '#F8FAFC') + ';border:1px solid ' + (hot ? '#FCA5A5' : '#E2E8F0') + ';border-radius:999px;padding:5px 12px;font-size:12px">'
        + '<b style="color:#0F172A">' + secLogEsc(o.name || 'Unknown') + '</b><span style="color:#64748B">' + secLogEsc(o.employee_id) + (o.role ? ' · ' + secLogEsc(o.role) : '') + '</span>'
        + '<span style="background:#EF4444;color:#fff;border-radius:999px;font-size:11px;font-weight:800;padding:1px 8px">' + o.count + '</span></span>';
    });
    h += '</div>';
  }
  // filters
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin:12px 0;padding:12px;background:#F8FAFC;border-radius:8px">';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Search (staff / ID / URL / claimed ID)</label><input id="sec-blocked-q" data-testid="sec-blocked-q" value="' + secLogEsc(_secBlocked.q) + '" placeholder="Name, ID or path…" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px;width:240px"></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Period</label><select id="sec-blocked-days" data-testid="sec-blocked-days" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + [1, 7, 30, 90, 365].map(function (n) { return '<option value="' + n + '"' + (String(_secBlocked.days) === String(n) ? ' selected' : '') + '>Last ' + (n === 1 ? '24 hours' : n + ' days') + '</option>'; }).join('') + '</select></div>';
  h += '<button class="btn btn-primary" onclick="secBlockedApply()" data-testid="sec-blocked-apply">Apply</button>';
  h += '<button class="btn" onclick="secBlockedClear()" data-testid="sec-blocked-clear" style="background:#E2E8F0">Clear</button>';
  h += '</div>';
  // table
  h += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="sec-blocked-table">';
  h += '<thead><tr style="background:#FEF2F2;color:#991B1B;text-align:left"><th style="padding:8px 10px">When (GST)</th><th style="padding:8px 10px">Who</th><th style="padding:8px 10px">Tried to act as</th><th style="padding:8px 10px">Request</th><th style="padding:8px 10px">Device</th><th style="padding:8px 10px">IP</th></tr></thead><tbody>';
  if (!rows.length) {
    h += '<tr><td colspan="6" style="padding:20px;text-align:center;color:#94A3B8" data-testid="sec-blocked-empty">No blocked impersonation attempts in this period.</td></tr>';
  } else {
    rows.forEach(function (r, i) {
      var claimed = r.claimed_value ? ('<b>' + secLogEsc(r.claimed_value) + '</b>' + (r.claimed_name ? ' <span style="color:#64748B">' + secLogEsc(r.claimed_name) + (r.claimed_role ? ' · ' + secLogEsc(r.claimed_role) : '') + '</span>' : '') + '<div style="font-size:11px;color:#94A3B8">via <code>' + secLogEsc(r.claimed_key || '') + '</code></div>') : '<span style="color:#94A3B8">' + secLogEsc(r.reason || '—') + '</span>';
      h += '<tr data-testid="sec-blocked-row-' + i + '" style="border-top:1px solid #F1F5F9">';
      h += '<td style="padding:8px 10px;white-space:nowrap">' + secGstFmt(r.at) + '</td>';
      h += '<td style="padding:8px 10px"><b>' + secLogEsc(r.name || 'Unknown') + '</b><div style="font-size:11px;color:#64748B">' + secLogEsc(r.employee_id || '—') + (r.role ? ' · ' + secLogEsc(r.role) : '') + '</div></td>';
      h += '<td style="padding:8px 10px">' + claimed + '</td>';
      h += '<td style="padding:8px 10px;font-size:12px;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + secLogEsc((r.method || '') + ' ' + (r.path || '') + (r.query ? '?' + r.query : '')) + '"><span style="background:#F1F5F9;border-radius:4px;padding:1px 6px;font-weight:700;font-size:11px;margin-right:6px">' + secLogEsc(r.method || '') + '</span>' + secLogEsc(r.path || '') + '</td>';
      h += '<td style="padding:8px 10px;color:#475569;font-size:12px">' + secLogEsc(r.device_label || r.platform || '—') + '</td>';
      h += '<td style="padding:8px 10px;color:#64748B;font-size:12px">' + secLogEsc(r.ip || '—') + '</td>';
      h += '</tr>';
    });
  }
  h += '</tbody></table></div>';
  h += '<div style="font-size:11px;color:#94A3B8;margin-top:10px">Showing ' + rows.length + ' event(s). Every request must carry a signed session; when the identity in the request (e.g. <code>employee_id</code>) is not the signed-in user and the caller does not outrank that person, the request is refused with 403 and logged here. A handful from one person can be a stale tab; a stream from one account is worth a conversation.</div>';
  h += '</div>';
  window._secBlockedRows = rows;
  return h;
}
function secBlockedApply() {
  _secBlocked.q = (document.getElementById('sec-blocked-q') || {}).value || '';
  _secBlocked.days = parseInt((document.getElementById('sec-blocked-days') || {}).value || '30', 10) || 30;
  secBlockedLoad(document.getElementById('content'));
}
function secBlockedClear() { _secBlocked = { q: '', days: 30 }; secBlockedLoad(document.getElementById('content')); }
function secBlockedFilterPerson(eid) { _secBlocked.q = eid; secBlockedLoad(document.getElementById('content')); }
function secBlockedExport() {
  var rows = window._secBlockedRows || [];
  if (!rows.length) { alert('Nothing to export.'); return; }
  var headers = ['When (GST)', 'Staff', 'Employee ID', 'Role', 'Claimed ID', 'Claimed Name', 'Via param', 'Method', 'Path', 'Query', 'Device', 'IP'];
  var esc = function (v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; };
  var lines = [headers.join(',')].concat(rows.map(function (r) { return [esc(secGstFmt(r.at)), esc(r.name), esc(r.employee_id), esc(r.role), esc(r.claimed_value), esc(r.claimed_name), esc(r.claimed_key), esc(r.method), esc(r.path), esc(r.query), esc(r.device_label || r.platform), esc(r.ip)].join(','); }));
  var blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  var url = URL.createObjectURL(blob);
  var a = document.createElement('a');
  a.href = url; a.download = 'blocked-attempts-' + new Date().toISOString().slice(0, 10) + '.csv';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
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
  if (_secLog.branch) params.set('branch', _secLog.branch);
  var d;
  try {
    var res = await fetch(API + '/security/screenshot-attempts?' + params.toString());
    if (res.status === 403) { c.innerHTML = '<div class="card"><h3 style="color:#EF4444">Security Log</h3><p style="color:#B91C1C">You do not have access to security events.</p></div>'; return; }
    d = await res.json();
  } catch (e) { c.innerHTML = '<div class="card"><p style="color:red">Error: ' + secLogEsc(e.message) + '</p></div>'; return; }
  // Config + repeat offenders (best-effort — don't block the table if they fail)
  try { var cr = await fetch(API + '/security/config'); window._secCfg = cr.ok ? await cr.json() : {}; } catch (e) { window._secCfg = {}; }
  try { var orr = await fetch(API + '/security/repeat-offenders?employee_id=' + encodeURIComponent(eid)); window._secOff = orr.ok ? await orr.json() : { offenders: [] }; } catch (e) { window._secOff = { offenders: [] }; }
  try { var tr = await fetch(API + '/security/attempt-trends?employee_id=' + encodeURIComponent(eid) + '&weeks=6'); window._secTrends = tr.ok ? await tr.json() : null; } catch (e) { window._secTrends = null; }
  await secBlockedSummary();
  c.innerHTML = secTabsHtml() + secLogHtml(d);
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
  var presets = [{ k: 'Subtle', v: 0.06 }, { k: 'Balanced', v: 0.12 }, { k: 'Bold', v: 0.22 }];
  h += '<div style="margin-bottom:12px"><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:6px">Watermark strength <span style="color:#94A3B8;font-weight:500">(one tap — saves instantly)</span></label>';
  h += '<div style="display:flex;gap:8px" data-testid="sec-wm-presets">';
  presets.forEach(function (p) {
    var active = Math.abs(op - p.v) < 0.03;
    h += '<button data-testid="sec-wm-preset-' + p.k.toLowerCase() + '" onclick="secSetWatermarkPreset(' + p.v + ')" style="flex:1;padding:9px 6px;border-radius:8px;border:2px solid ' + (active ? '#6366F1' : '#E2E8F0') + ';background:' + (active ? '#EEF2FF' : '#fff') + ';color:' + (active ? '#4338CA' : '#475569') + ';font-weight:' + (active ? '800' : '600') + ';font-size:13px;cursor:pointer">' + p.k + '</button>';
  });
  h += '</div><div style="font-size:11px;color:#94A3B8;margin-top:5px">Subtle = barely visible · Balanced = recommended · Bold = strong deterrent. Current: ' + Math.round(op * 100) + '%.</div></div>';
  h += '<div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-bottom:12px">';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Alert after (attempts)</label><input type="number" id="sec-cfg-threshold" data-testid="sec-cfg-threshold" value="' + th + '" min="1" max="50" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Within (days)</label><input type="number" id="sec-cfg-window" data-testid="sec-cfg-window" value="' + wd + '" min="1" max="90" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '</div>';
  var spOn = cfg.spike_alert_enabled !== false;
  var spMin = cfg.spike_min_attempts || 5;
  var spMul = cfg.spike_multiplier || 3;
  h += '<div style="border-top:1px dashed #E2E8F0;margin:6px 0 12px;padding-top:12px">';
  h += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#444;margin-bottom:10px"><input type="checkbox" id="sec-cfg-spike-enabled" data-testid="sec-cfg-spike-enabled" ' + (spOn ? 'checked' : '') + '> Alert admins when a store&rsquo;s weekly attempts spike</label>';
  h += '<div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end">';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Spike floor (min/week)</label><input type="number" id="sec-cfg-spike-min" data-testid="sec-cfg-spike-min" value="' + spMin + '" min="1" max="500" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '<div><label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:3px">Jump vs baseline (&times;)</label><input type="number" id="sec-cfg-spike-mult" data-testid="sec-cfg-spike-mult" value="' + spMul + '" min="1.5" max="50" step="0.5" style="width:90px;padding:7px;border:1px solid #CBD5E1;border-radius:6px;text-align:center"></div>';
  h += '</div><div style="font-size:11px;color:#94A3B8;margin-top:6px">Alerts when a store&rsquo;s attempts this week clear the floor AND are &ge; this multiple of its recent weekly average.</div></div>';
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
    repeat_offender_threshold: parseInt((document.getElementById('sec-cfg-threshold') || {}).value, 10) || 3,
    repeat_offender_window_days: parseInt((document.getElementById('sec-cfg-window') || {}).value, 10) || 7,
    spike_alert_enabled: (document.getElementById('sec-cfg-spike-enabled') || {}).checked,
    spike_min_attempts: parseInt((document.getElementById('sec-cfg-spike-min') || {}).value, 10) || 5,
    spike_multiplier: parseFloat((document.getElementById('sec-cfg-spike-mult') || {}).value) || 3
  };
  var msg = document.getElementById('sec-cfg-msg');
  try {
    var res = await fetch(API + '/security/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await res.json();
    if (!res.ok) { if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Error: ' + (d.detail || 'Failed'); } return; }
    if (msg) { msg.style.color = '#10B981'; msg.textContent = 'Saved.'; }
    window._secCfg = d;
  } catch (e) { if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Error: ' + e.message; } }
}
async function secSetWatermarkPreset(op) {
  var eid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  try {
    var res = await fetch(API + '/security/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, watermark_opacity: op }) });
    var d = await res.json();
    if (res.ok) { window._secCfg = d; renderSecurityLog(document.getElementById('content')); }
    else { alert('Error: ' + (d.detail || 'Failed')); }
  } catch (e) { alert('Error: ' + e.message); }
}
function secLogTrendsHtml() {
  var t = window._secTrends;
  if (!t || !(t.total > 0)) return '';
  var maxW = Math.max.apply(null, (t.week_totals || []).concat([1]));
  var h = '<div class="card" data-testid="sec-log-trends" style="margin-bottom:14px;border-left:4px solid #6366F1">';
  h += '<div style="font-weight:800;color:#334155;font-size:13px;margin-bottom:2px"><i class="fas fa-chart-column" style="margin-right:6px;color:#6366F1"></i>Attempt Trends <span style="font-weight:500;color:#94A3B8">(last ' + t.weeks + ' weeks · ' + t.total + ' events)</span></div>';
  h += '<div style="font-size:11px;color:#94A3B8;margin-bottom:10px">Confirmed screenshot / capture attempts per week (excludes focus-loss). Spot spikes and risky branches.</div>';
  h += '<div style="display:flex;align-items:flex-end;gap:10px;height:110px;padding:0 4px 4px">';
  for (var i = 0; i < t.weeks; i++) {
    var val = t.week_totals[i]; var ph = Math.max(3, Math.round((val / maxW) * 88));
    h += '<div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%">';
    h += '<div style="font-size:11px;font-weight:700;color:#4338CA;margin-bottom:2px">' + val + '</div>';
    h += '<div title="' + val + ' attempts" style="width:100%;max-width:44px;height:' + ph + 'px;background:linear-gradient(180deg,#818CF8,#4F46E5);border-radius:6px 6px 0 0"></div>';
    h += '<div style="font-size:10px;color:#94A3B8;margin-top:4px">' + t.labels[i] + '</div></div>';
  }
  h += '</div>';
  var spikes = t.spikes || [];
  var spikeSet = {}; spikes.forEach(function (s) { spikeSet[s.branch] = s; });
  if (spikes.length) {
    h += '<div data-testid="sec-log-spikes" style="background:#FEF2F2;border:1px solid #FCA5A5;border-radius:8px;padding:8px 10px;margin:6px 0 4px;font-size:12px;color:#B91C1C"><b><i class="fas fa-arrow-trend-up" style="margin-right:6px"></i>Spike alert:</b> ';
    h += spikes.map(function (s) { return secLogEsc(s.branch) + ' (' + s.current + ' this week vs ~' + s.baseline + ' avg)'; }).join(', ');
    h += ' — oversight has been notified.</div>';
  }
  var top = (t.branches || []).slice(0, 6);
  var maxB = Math.max.apply(null, top.map(function (b) { return b.total; }).concat([1]));
  if (top.length) {
    h += '<div style="font-size:12px;font-weight:700;color:#334155;margin:12px 0 6px">By store <span style="font-weight:500;color:#94A3B8">(tap to see who &amp; when)</span></div>';
    top.forEach(function (b) {
      var bw = Math.round((b.total / maxB) * 100);
      var isSpike = !!spikeSet[b.branch];
      h += '<div data-testid="sec-log-branch-' + secLogEsc(b.branch) + '" onclick="secLogDrillBranch(\'' + String(b.branch).replace(/'/g, "\\'") + '\')" style="display:flex;align-items:center;gap:8px;margin-bottom:5px;cursor:pointer;padding:2px;border-radius:6px" onmouseover="this.style.background=\'#F1F5F9\'" onmouseout="this.style.background=\'transparent\'">';
      h += '<div style="width:130px;font-size:12px;color:' + (isSpike ? '#B91C1C' : '#475569') + ';font-weight:' + (isSpike ? '700' : '400') + ';white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + (isSpike ? '\u25B2 ' : '') + secLogEsc(b.branch) + '</div>';
      h += '<div style="flex:1;background:#EEF2F7;border-radius:6px;height:14px;overflow:hidden"><div style="width:' + bw + '%;height:100%;background:' + (isSpike ? '#DC2626' : '#6366F1') + '"></div></div>';
      h += '<div style="width:34px;text-align:right;font-size:12px;font-weight:700;color:' + (isSpike ? '#B91C1C' : '#4338CA') + '">' + b.total + '</div></div>';
    });
  }
  h += '</div>';
  return h;
}

function secLogDrillBranch(branch) {
  _secLog.branch = branch;
  secLogLoad(document.getElementById('content'));
}
function secLogClearBranch() {
  _secLog.branch = '';
  secLogLoad(document.getElementById('content'));
}

function secLogEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m]; }); }
function secLogFmt(at) {
  if (!at) return '—';
  var m = String(at).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return secLogEsc(at);
  return m[3] + '/' + m[2] + '/' + m[1] + ' ' + m[4] + ':' + m[5];
}

// UTC ISO (with offset) → DD/MM/YYYY HH:mm in Gulf time; naive strings fall back to secLogFmt.
function secGstFmt(at) {
  if (!at) return '—';
  var str = String(at);
  if (!/[+-]\d{2}:\d{2}$|Z$/.test(str)) return secLogFmt(str);
  var d = new Date(str);
  if (isNaN(d.getTime())) return secLogFmt(str);
  var parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(d);
  var g = {}; parts.forEach(function (p) { g[p.type] = p.value; });
  return g.day + '/' + g.month + '/' + g.year + ' ' + g.hour + ':' + g.minute;
}

function secLogHtml(d) {
  var rows = d.attempts || [];
  var methodOpts = ['<option value="">All methods</option>'].concat((d.methods || []).map(function (m) { return '<option value="' + secLogEsc(m) + '"' + (_secLog.method === m ? ' selected' : '') + '>' + secLogEsc(m) + '</option>'; })).join('');
  var platOpts = ['<option value="">All platforms</option>'].concat((d.platforms || []).map(function (p) { return '<option value="' + secLogEsc(p) + '"' + (_secLog.platform === p ? ' selected' : '') + '>' + secLogEsc(p) + '</option>'; })).join('');
  var h = secLogOffendersHtml() + secLogSettingsHtml() + secLogTrendsHtml() + '<div class="card" data-testid="security-log-page" style="border-left:4px solid #EF4444">';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:6px">';
  h += '<div><h3 style="color:#EF4444;margin:0 0 2px"><i class="fas fa-shield-halved" style="margin-right:6px"></i>Security Log</h3><div style="font-size:12px;color:#888">Blocked screenshot / capture attempts · <b>' + (d.total_all || 0) + '</b> total · <b style="color:#EF4444">' + (d.last_24h || 0) + '</b> in last 24h.</div></div>';
  h += '<button class="btn" onclick="secLogExport()" data-testid="sec-log-export" style="background:#334155;color:#fff"><i class="fas fa-download" style="margin-right:5px"></i>Export CSV</button>';
  h += '</div>';
  // filters
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin:12px 0;padding:12px;background:#F8FAFC;border-radius:8px">';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Search (staff / page)</label><input id="sec-log-q" data-testid="sec-log-q" value="' + secLogEsc(_secLog.q) + '" placeholder="Name or ID…" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px;width:180px"></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Method</label><select id="sec-log-method" data-testid="sec-log-method" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + methodOpts + '</select></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">Platform</label><select id="sec-log-platform" data-testid="sec-log-platform" style="padding:7px 10px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + platOpts + '</select></div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">From</label>' + dmyDate('sec-log-from', _secLog.date_from, {testid:'sec-log-from', style:'padding:7px 10px;padding-right:32px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px'}) + '</div>';
  h += '<div><label style="display:block;font-size:11px;color:#666;font-weight:600;margin-bottom:3px">To</label>' + dmyDate('sec-log-to', _secLog.date_to, {testid:'sec-log-to', style:'padding:7px 10px;padding-right:32px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px'}) + '</div>';
  h += '<button class="btn btn-primary" onclick="secLogApply()" data-testid="sec-log-apply">Apply</button>';
  h += '<button class="btn" onclick="secLogClear()" data-testid="sec-log-clear" style="background:#E2E8F0">Clear</button>';
  h += '</div>';
  if (_secLog.branch) {
    h += '<div data-testid="sec-log-branch-chip" style="margin:10px 0;font-size:13px"><span style="background:#EEF2FF;color:#4338CA;border:1px solid #C7D2FE;border-radius:999px;padding:5px 12px;font-weight:700">Store: ' + secLogEsc(_secLog.branch) + ' <span onclick="secLogClearBranch()" data-testid="sec-log-branch-clear" style="cursor:pointer;margin-left:6px;color:#6366F1">&times; clear</span></span></div>';
  }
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
  _secLog.date_from = dateISO('sec-log-from');
  _secLog.date_to = dateISO('sec-log-to');
  secLogLoad(document.getElementById('content'));
}
function secLogClear() {
  _secLog = { q: '', method: '', platform: '', date_from: '', date_to: '', branch: '' };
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


// ── Travel whitelist: HR marks a person as travelling so foreign sign-ins don't flag ──
async function secTravelModal(prefillEid, prefillName) {
  var ex = document.getElementById('sec-travel-modal'); if (ex) ex.remove();
  var m = document.createElement('div');
  m.id = 'sec-travel-modal';
  var today = new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 10);
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:820px;width:100%;max-height:92vh;overflow-y:auto;padding:22px" data-testid="sec-travel-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><h3 style="margin:0;color:#0F766E"><i class="fas fa-plane" style="margin-right:8px"></i>Travel whitelist</h3><button onclick="document.getElementById(\'sec-travel-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="sec-travel-close">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:12px">While a person is marked as travelling, sign-ins from outside the UAE or from a new city do <b>not</b> raise a flag or alert e-mail (new-device alerts still apply).</div>'
    + '<div id="sec-travel-form" style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr auto;gap:8px;align-items:end;background:#F0FDFA;border:1px solid #99F6E4;border-radius:10px;padding:12px;margin-bottom:12px">'
    + '<div><label style="font-size:11px;font-weight:600;color:#115E59;display:block;margin-bottom:3px">Employee (ID or name)</label><input id="sec-travel-emp" data-testid="sec-travel-emp" list="sec-travel-emp-list" placeholder="e.g. 181" value="' + secLogEsc(prefillEid || '') + '" style="width:100%;padding:7px 9px;border:1px solid #5EEAD4;border-radius:6px;font-size:13px"><datalist id="sec-travel-emp-list"></datalist></div>'
    + '<div><label style="font-size:11px;font-weight:600;color:#115E59;display:block;margin-bottom:3px">From</label><input type="date" id="sec-travel-from" data-testid="sec-travel-from" value="' + today + '" style="width:100%;padding:7px 9px;border:1px solid #5EEAD4;border-radius:6px;font-size:13px"></div>'
    + '<div><label style="font-size:11px;font-weight:600;color:#115E59;display:block;margin-bottom:3px">To</label><input type="date" id="sec-travel-to" data-testid="sec-travel-to" value="' + today + '" style="width:100%;padding:7px 9px;border:1px solid #5EEAD4;border-radius:6px;font-size:13px"></div>'
    + '<div><label style="font-size:11px;font-weight:600;color:#115E59;display:block;margin-bottom:3px">Country / note</label><input id="sec-travel-country" data-testid="sec-travel-country" placeholder="India · annual leave" style="width:100%;padding:7px 9px;border:1px solid #5EEAD4;border-radius:6px;font-size:13px"></div>'
    + '<button class="btn" onclick="secTravelAdd()" data-testid="sec-travel-add" style="background:#0F766E;color:#fff;white-space:nowrap"><i class="fas fa-plus" style="margin-right:4px"></i>Mark travelling</button>'
    + '</div>'
    + '<div id="sec-travel-list" style="font-size:13px;color:#888">Loading…</div>'
    + '</div></div>';
  document.body.appendChild(m);
  if (prefillName && !prefillEid) { document.getElementById('sec-travel-emp').value = prefillName; }
  try {
    var ur = await fetch(API + '/users?light=true');
    var users = ur.ok ? await ur.json() : [];
    var dl = document.getElementById('sec-travel-emp-list');
    if (dl) dl.innerHTML = (Array.isArray(users) ? users : (users.users || [])).filter(function (u) { return u.is_active !== false; }).map(function (u) { return '<option value="' + secLogEsc(u.employee_id) + '">' + secLogEsc(u.name || '') + '</option>'; }).join('');
  } catch (e) {}
  await secTravelLoad();
}
async function secTravelLoad() {
  var box = document.getElementById('sec-travel-list'); if (!box) return;
  try {
    var r = await fetch(API + '/security/travel');
    var d = await r.json().catch(function () { return {}; });
    if (!r.ok) { box.innerHTML = '<div style="color:#B42318">' + secLogEsc(d.detail || 'Could not load') + '</div>'; return; }
    var rows = d.travel || [];
    var canManage = !!d.can_manage;
    var f = document.getElementById('sec-travel-form'); if (f && !canManage) f.style.display = 'none';
    if (!rows.length) { box.innerHTML = '<div data-testid="sec-travel-empty" style="padding:16px;text-align:center;color:#94A3B8;background:#F8FAFC;border-radius:8px">Nobody is marked as travelling.</div>'; return; }
    var h = (d.ending_today ? '<div data-testid="sec-travel-ending-note" style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;border-radius:8px;padding:8px 10px;margin-bottom:10px;font-size:12px"><span><i class="fas fa-hourglass-end" style="margin-right:6px"></i><b>' + d.ending_today + '</b> travel window' + (d.ending_today === 1 ? '' : 's') + ' end' + (d.ending_today === 1 ? 's' : '') + ' today — foreign sign-ins flag again from tomorrow. HR is nudged at 09:00 GST.</span>' + (canManage ? '<button class="btn" onclick="secTravelNudgeNow()" data-testid="sec-travel-nudge" style="background:#B45309;color:#fff;padding:3px 9px;font-size:11px;white-space:nowrap"><i class="fas fa-bell" style="margin-right:4px"></i>Nudge HR now</button>' : '') + '</div>' : '')
      + '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="sec-travel-table"><thead><tr style="background:#F0FDFA;color:#115E59;text-align:left"><th style="padding:8px 10px">Employee</th><th style="padding:8px 10px">From</th><th style="padding:8px 10px">To</th><th style="padding:8px 10px">Country / note</th><th style="padding:8px 10px">Status</th><th></th></tr></thead><tbody>';
    rows.forEach(function (t, i) {
      var st = t.status === 'ending' ? '<span data-testid="sec-travel-status-ending-' + i + '" style="background:#FEF3C7;color:#92400E;border-radius:8px;padding:2px 8px;font-weight:700;font-size:11px">ENDS TODAY</span>'
        : t.status === 'active' ? '<span style="background:#DCFCE7;color:#166534;border-radius:8px;padding:2px 8px;font-weight:700;font-size:11px">TRAVELLING</span>'
        : t.status === 'upcoming' ? '<span style="background:#E0F2FE;color:#075985;border-radius:8px;padding:2px 8px;font-weight:700;font-size:11px">UPCOMING</span>'
        : t.status === 'ended' ? '<span style="background:#F1F5F9;color:#475569;border-radius:8px;padding:2px 8px;font-weight:700;font-size:11px" title="Ended in the last 3 days — foreign sign-ins are flagged as recently travelling">ENDED</span>'
        : '<span style="color:#94A3B8">past</span>';
      h += '<tr data-testid="sec-travel-row-' + i + '" style="border-top:1px solid #F1F5F9' + (t.status === 'ending' ? ';background:#FFFBEB' : '') + '"><td style="padding:8px 10px"><b>' + secLogEsc(t.name || '') + '</b> <span style="color:#64748B">' + secLogEsc(t.employee_id) + '</span></td>'
        + '<td style="padding:8px 10px">' + secLogEsc(secTravelDmy(t.from_date)) + '</td><td style="padding:8px 10px">' + secLogEsc(secTravelDmy(t.to_date)) + (t.extensions ? ' <span style="font-size:10px;color:#94A3B8" title="extended ' + t.extensions + '×">+' + t.extensions + '</span>' : '') + '</td>'
        + '<td style="padding:8px 10px;color:#475569">' + secLogEsc([t.country, t.note].filter(Boolean).join(' · ') || '—') + '</td><td style="padding:8px 10px">' + st + '</td>'
        + '<td style="padding:8px 10px;text-align:right;white-space:nowrap">' + (canManage ? '<button class="btn" onclick="secTravelExtend(\'' + secLogEsc(t.id) + '\',\'' + secLogEsc(t.name || t.employee_id) + '\')" data-testid="sec-travel-extend-' + i + '" style="padding:3px 8px;font-size:11px;border:1.5px solid #0F766E;background:' + (t.status === 'ending' || t.status === 'ended' ? '#0F766E;color:#fff' : '#fff;color:#0F766E') + ';margin-right:6px"><i class="fas fa-plus" style="margin-right:3px"></i>Extend 7 days</button><button class="btn" onclick="secTravelCancel(\'' + secLogEsc(t.id) + '\')" data-testid="sec-travel-cancel-' + i + '" style="padding:3px 8px;font-size:11px;border:1.5px solid #DC2626;background:#fff;color:#DC2626">Remove</button>' : '') + '</td></tr>';
    });
    h += '</tbody></table>';
    box.innerHTML = h;
  } catch (e) { box.innerHTML = '<div style="color:#B42318">Could not load travel windows.</div>'; }
}
function secTravelDmy(iso) { var m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})$/); return m ? (m[3] + '/' + m[2] + '/' + m[1]) : (iso || '—'); }
async function secTravelAdd() {
  var eid = ((document.getElementById('sec-travel-emp') || {}).value || '').trim();
  var body = { employee_id: eid, from_date: (document.getElementById('sec-travel-from') || {}).value, to_date: (document.getElementById('sec-travel-to') || {}).value, country: ((document.getElementById('sec-travel-country') || {}).value || '').trim() };
  if (!body.employee_id || !body.from_date || !body.to_date) { alert('Employee, From and To are required.'); return; }
  var r = await fetch(API + '/security/travel', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  document.getElementById('sec-travel-country').value = '';
  await secTravelLoad();
}
async function secTravelCancel(id) {
  if (!confirm('Remove this travel window? Foreign sign-ins will be flagged again.')) return;
  var r = await fetch(API + '/security/travel/' + encodeURIComponent(id) + '/cancel', { method: 'POST' });
  if (!r.ok) { var d = await r.json().catch(function () { return {}; }); alert(d.detail || 'Could not remove'); return; }
  await secTravelLoad();
}
async function secTravelExtend(id, name) {
  var r = await fetch(API + '/security/travel/' + encodeURIComponent(id) + '/extend', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ days: 7 }) });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { alert(d.detail || 'Could not extend'); return; }
  await secTravelLoad();
  var box = document.getElementById('sec-travel-list');
  if (box) { var n = document.createElement('div'); n.setAttribute('data-testid', 'sec-travel-extended-note'); n.style.cssText = 'margin-top:8px;font-size:12px;color:#166534;background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;padding:6px 10px'; n.innerHTML = '<i class="fas fa-check" style="margin-right:6px"></i>' + secLogEsc(name) + ' now travelling until <b>' + secLogEsc(secTravelDmy(d.to_date)) + '</b>.'; box.appendChild(n); }
}
async function secTravelNudgeNow() {
  if (!confirm('Send the "travel window ends today" nudge to HR now (in-app + e-mail + WhatsApp)?')) return;
  var r = await fetch(API + '/security/travel/nudge/run-now?force=true', { method: 'POST' });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { alert(d.detail || 'Could not send'); return; }
  var wa = (d.whatsapp || []).map(function (w) { return w.status; });
  alert('Nudged ' + (d.notified || []).length + ' traveller(s) → HR in-app' + (d.email ? ' · Email: ' + d.email.status : '') + (wa.length ? ' · WhatsApp: ' + wa.join(', ') : '') + (d.skipped ? ' · ' + d.skipped : ''));
}

// ── Monthly Security Report (PDF) ──────────────────────────────────────────
function secMonthlyModal() {
  var ex = document.getElementById('sec-monthly-modal'); if (ex) ex.remove();
  var now = new Date(Date.now() + 4 * 3600 * 1000);
  var opts = '';
  for (var i = 0; i < 12; i++) {
    var d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1));
    var v = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0');
    var lab = d.toLocaleString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });
    opts += '<option value="' + v + '"' + (i === 1 ? ' selected' : '') + '>' + lab + (i === 0 ? ' (month to date)' : '') + '</option>';
  }
  var m = document.createElement('div');
  m.id = 'sec-monthly-modal';
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:560px;width:100%;padding:22px" data-testid="sec-monthly-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><h3 style="margin:0;color:#8B1A3A"><i class="fas fa-file-pdf" style="margin-right:8px"></i>Monthly Security Report</h3><button onclick="document.getElementById(\'sec-monthly-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="sec-monthly-close">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:12px">Branded month-end PDF for the Chairman &amp; COO — blocked impersonation attempts, new devices, location flags, force sign-outs and auto-locks. Sent automatically on the 1st at 09:00 GST (Email Settings → Monthly Security Report).</div>'
    + '<label style="font-size:11px;font-weight:600;color:#666;display:block;margin-bottom:4px">Month</label><select id="sec-monthly-month" data-testid="sec-monthly-month" style="width:100%;padding:8px;border:1px solid #CBD5E1;border-radius:6px;font-size:13px">' + opts + '</select>'
    + '<div id="sec-monthly-info" style="font-size:12px;color:#64748B;margin-top:10px">Loading recipients…</div>'
    + '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">'
    + '<button class="btn" style="background:#E5E7EB" onclick="document.getElementById(\'sec-monthly-modal\').remove()">Close</button>'
    + '<button class="btn" style="background:#8B1A3A;color:#fff" onclick="secMonthlyDownload()" data-testid="sec-monthly-download"><i class="fas fa-download" style="margin-right:6px"></i>Download PDF</button>'
    + '<button class="btn" style="background:#0F172A;color:#fff" onclick="secMonthlySend()" data-testid="sec-monthly-send"><i class="fas fa-paper-plane" style="margin-right:6px"></i>Email to Chairman &amp; COO now</button>'
    + '</div></div></div>';
  document.body.appendChild(m);
  secMonthlyInfo();
  document.getElementById('sec-monthly-month').addEventListener('change', secMonthlyInfo);
}
async function secMonthlyInfo() {
  var month = (document.getElementById('sec-monthly-month') || {}).value;
  var box = document.getElementById('sec-monthly-info'); if (!box) return;
  try {
    var r = await fetch(API + '/security-digest/monthly/preview?month=' + encodeURIComponent(month));
    var d = await r.json();
    if (!r.ok) { box.textContent = d.detail || 'Could not load'; return; }
    var st = d.stats || {};
    box.innerHTML = '<b>' + secLogEsc(d.label) + '</b>: ' + (st.blocked_total || 0) + ' blocked · ' + (st.new_devices_total || 0) + ' new devices · ' + (st.geo_flags_total || 0) + ' location flags · ' + (st.force_total || 0) + ' force sign-outs · ' + (st.auto_locks_total || 0) + ' auto-locks · ' + (st.logins_total || 0) + ' sign-ins'
      + '<div style="margin-top:6px" data-testid="sec-monthly-recipients">Recipients: ' + secLogEsc((d.recipients || []).join(', ') || '(none — set Chairman/COO emails or recipients in Email Settings)') + '</div>';
  } catch (e) { box.textContent = 'Could not load'; }
}
function secMonthlyDownload() {
  var month = (document.getElementById('sec-monthly-month') || {}).value;
  window.open(API + '/security-digest/monthly-pdf?month=' + encodeURIComponent(month), '_blank');
}
async function secMonthlySend() {
  var month = (document.getElementById('sec-monthly-month') || {}).value;
  if (!confirm('Email the ' + month + ' security report PDF to the Chairman & COO recipients now?')) return;
  var r = await fetch(API + '/security-digest/monthly/send-now?month=' + encodeURIComponent(month), { method: 'POST' });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { alert(d.detail || 'Could not send'); return; }
  if (d.suppressed) alert('Preview pod (SAFETY_MODE): the PDF (' + Math.round((d.pdf_bytes || 0) / 1024) + ' KB) was built for ' + (d.recipients || []).length + ' recipient(s) but email sending is suppressed here. It will send normally on the live server.');
  else if (d.sent) alert('Report emailed to ' + d.sent + ' recipient(s).');
  else alert('Not sent: ' + (d.error || d.reason || 'unknown error'));
}


// ── pt.254 — Daily Sign-in Digest (COO): preview yesterday's sign-ins, send now ──
function secDailyModal() {
  var ex = document.getElementById('sec-daily-modal'); if (ex) ex.remove();
  var y = new Date(Date.now() + 4 * 3600 * 1000 - 86400000);
  var def = y.getUTCFullYear() + '-' + String(y.getUTCMonth() + 1).padStart(2, '0') + '-' + String(y.getUTCDate()).padStart(2, '0');
  var m = document.createElement('div');
  m.id = 'sec-daily-modal';
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:900px;width:100%;max-height:92vh;overflow-y:auto;padding:22px" data-testid="sec-daily-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><h3 style="margin:0;color:#1D4ED8"><i class="fas fa-sun" style="margin-right:8px"></i>Daily sign-in digest</h3><button onclick="document.getElementById(\'sec-daily-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="sec-daily-close">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:12px">Every morning the COO gets one e-mail listing the previous day\'s sign-ins (app + Admin Portal) by person, device, browser and location, plus failed password attempts. Recipients and time are editable in <b>Email Settings → Daily Sign-in Digest</b>.</div>'
    + '<div style="display:flex;gap:10px;align-items:end;flex-wrap:wrap;margin-bottom:12px">'
    + '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:3px">Day</label><input type="date" id="sec-daily-day" data-testid="sec-daily-day" value="' + def + '" onchange="secDailyLoad()" style="padding:7px 9px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>'
    + '<button class="btn" onclick="secDailySend()" data-testid="sec-daily-send" style="background:#1D4ED8;color:#fff"><i class="fas fa-paper-plane" style="margin-right:5px"></i>Send now</button>'
    + '<div id="sec-daily-info" data-testid="sec-daily-info" style="font-size:12px;color:#555;flex:1">Loading…</div></div>'
    + '<div id="sec-daily-preview" data-testid="sec-daily-preview" style="border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;background:#F9FAFB;padding:8px"></div>'
    + '</div></div>';
  document.body.appendChild(m);
  secDailyLoad();
}
async function secDailyLoad() {
  var day = (document.getElementById('sec-daily-day') || {}).value || '';
  var info = document.getElementById('sec-daily-info'); var prev = document.getElementById('sec-daily-preview');
  if (info) info.textContent = 'Loading…';
  var r = await fetch(API + '/security-digest/daily/preview?day=' + encodeURIComponent(day));
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { if (info) info.innerHTML = '<span style="color:#B42318">' + secLogEsc(d.detail || 'Could not load') + '</span>'; return; }
  var st = d.stats || {};
  if (info) info.innerHTML = (st.anomalies ? '<span data-testid="sec-daily-anomalies" style="background:#FEF3C7;color:#92400E;border-radius:999px;padding:1px 8px;font-weight:700;margin-right:6px">&#9888; ' + st.anomalies + ' worth a look</span>' : '') + '<b>' + st.logins + '</b> sign-ins · <b>' + st.people + '</b> people · <b>' + st.new_devices + '</b> new devices · <b>' + st.outside_uae + '</b> outside UAE · <b>' + st.failed_attempts + '</b> failed · to: ' + secLogEsc((d.recipients || []).join(', ') || '—') + ' · ' + (d.schedule && d.schedule.enabled ? 'daily at ' + secLogEsc(d.schedule.fire_time_uae) + ' GST' : '<span style="color:#B45309">scheduler disabled</span>');
  if (prev) prev.innerHTML = d.html || '';
}
async function secDailySend() {
  var day = (document.getElementById('sec-daily-day') || {}).value || '';
  if (!confirm('E-mail the sign-in digest for ' + secTravelDmy(day) + ' to the configured recipients now?')) return;
  var info = document.getElementById('sec-daily-info');
  if (info) info.textContent = 'Sending…';
  var r = await fetch(API + '/security-digest/daily/send-now?day=' + encodeURIComponent(day), { method: 'POST' });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { if (info) info.innerHTML = '<span style="color:#B42318">' + secLogEsc(d.detail || 'Could not send') + '</span>'; return; }
  if (info) info.innerHTML = '<span data-testid="sec-daily-sent" style="color:' + (d.status === 'ok' ? '#15803D' : '#B45309') + '">' + (d.status === 'ok' ? 'Sent to ' + secLogEsc((d.recipients || []).join(', ')) : d.status === 'suppressed' ? 'Suppressed on preview (would go to ' + secLogEsc((d.recipients || []).join(', ')) + ')' : secLogEsc(d.reason || d.error || d.status || 'not sent')) + '</span>';
}

// ── pt.256 — Tap-to-lock: confirm dialog opened from the digest link (?lock=<id>) ──
async function secLockAccountModal(eid) {
  var ex = document.getElementById('sec-lock-modal'); if (ex) ex.remove();
  var m = document.createElement('div');
  m.id = 'sec-lock-modal';
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3100;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:560px;width:100%;max-height:92vh;overflow-y:auto;padding:22px" data-testid="sec-lock-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><h3 style="margin:0;color:#B91C1C"><i class="fas fa-lock" style="margin-right:8px"></i>Lock this account</h3><button onclick="document.getElementById(\'sec-lock-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="sec-lock-close">&times;</button></div>'
    + '<div id="sec-lock-body" style="font-size:13px;color:#555">Loading…</div>'
    + '</div></div>';
  document.body.appendChild(m);
  var body = document.getElementById('sec-lock-body');
  var r = await fetch(API + '/security/lock-account/' + encodeURIComponent(eid));
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { body.innerHTML = '<span style="color:#B42318" data-testid="sec-lock-error">' + secLogEsc(d.detail || 'Could not load') + '</span>'; return; }
  var ll = d.last_login || {}; var d24 = d.last_24h || {};
  var flags = (ll.flags || []).filter(function (f) { return f !== 'travel_ok'; }).map(function (f) { return '<span style="background:#FEF3C7;color:#92400E;border-radius:8px;padding:1px 7px;font-size:10px;font-weight:700;margin-left:4px">' + secLogEsc(f.replace('_', ' ')) + '</span>'; }).join('');
  var h = '<div style="background:#F8FAFC;border:1px solid #E5E7EB;border-radius:10px;padding:12px;margin-bottom:12px" data-testid="sec-lock-summary">'
    + '<div style="font-size:16px;font-weight:800;color:#1F2937">' + secLogEsc(d.name || eid) + ' <span style="color:#64748B;font-weight:500;font-size:13px">' + secLogEsc(eid) + (d.role ? ' · ' + secLogEsc(String(d.role).toUpperCase()) : '') + (d.branch ? ' · ' + secLogEsc(d.branch) : '') + '</span></div>'
    + '<div style="margin-top:6px;font-size:12px;color:#475569">Last sign-in: ' + (ll.at ? '<b>' + secLogEsc(ll.at) + '</b> GST · ' + secLogEsc(ll.device || '—') + ' · ' + secLogEsc(ll.place || '—') + ' · ' + secLogEsc(ll.ip || '') + flags : '—') + '</div>'
    + '<div style="margin-top:4px;font-size:12px;color:#475569">Last 24h: <b>' + (d24.logins || 0) + '</b> sign-ins · <b>' + (d24.new_devices || 0) + '</b> new devices · countries: <b>' + secLogEsc((d24.countries || []).join(', ') || '—') + '</b> · active sessions now: <b>' + (d.active_sessions || 0) + '</b></div>'
    + (d.currently_locked ? '<div data-testid="sec-lock-already" style="margin-top:8px;background:#FEE2E2;color:#991B1B;border-radius:8px;padding:6px 10px;font-size:12px"><i class="fas fa-lock" style="margin-right:5px"></i>Already locked' + (d.lock_reason === 'manual' ? ' by ' + secLogEsc(d.locked_by || 'HR') : ' (auto)') + ' — until ' + secLogEsc(secGstFmt(d.locked_until)) + '. <button onclick="secLockUnlock(\'' + secLogEsc(eid) + '\')" data-testid="sec-lock-unlock" style="margin-left:6px;border:1px solid #991B1B;background:#fff;color:#991B1B;border-radius:6px;padding:2px 8px;font-size:11px;cursor:pointer">Unlock</button></div>' : '')
    + '</div>';
  if (!d.can_lock) {
    h += '<div data-testid="sec-lock-forbidden" style="color:#B45309;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;font-size:12px">' + (d.protected ? 'SuperAdmin-equivalent accounts cannot be locked here.' : 'Only HR or SuperAdmin can lock accounts.') + '</div>';
  } else {
    h += '<div style="font-size:12px;color:#475569;margin-bottom:8px">Locking <b>blocks sign-in</b> and <b>signs the person out on every device</b> immediately. HR and admins are notified; unlock any time from Security Log → Auto-locked accounts or Password Management.</div>';
    h += '<label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:3px">Lock for</label>';
    h += '<select id="sec-lock-minutes" data-testid="sec-lock-minutes" style="padding:7px 9px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:100%;margin-bottom:8px">'
      + '<option value="120">2 hours</option><option value="1440">24 hours</option><option value="0" selected>Until HR unlocks</option><option value="30">30 minutes</option></select>';
    h += '<label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:3px">Reason (shown to HR)</label>';
    h += '<input id="sec-lock-reason" data-testid="sec-lock-reason" placeholder="e.g. signed in from 2 countries on 10/09 — verify with employee" style="width:100%;padding:7px 9px;border:1px solid #ddd;border-radius:6px;font-size:13px;margin-bottom:12px">';
    h += '<div style="display:flex;gap:8px;justify-content:flex-end"><button class="btn" onclick="document.getElementById(\'sec-lock-modal\').remove()" style="background:#E5E7EB;color:#111">Cancel</button>'
      + '<button class="btn" onclick="secLockConfirm(\'' + secLogEsc(eid) + '\')" data-testid="sec-lock-confirm" style="background:#B91C1C;color:#fff"><i class="fas fa-lock" style="margin-right:5px"></i>Lock &amp; sign out everywhere</button></div>';
  }
  h += '<div id="sec-lock-result" style="margin-top:10px;font-size:12px"></div>';
  body.innerHTML = h;
}
async function secLockConfirm(eid) {
  var minutes = (document.getElementById('sec-lock-minutes') || {}).value || '0';
  var reason = ((document.getElementById('sec-lock-reason') || {}).value || '').trim();
  if (!confirm('Lock ' + eid + ' now and sign them out on every device?')) return;
  var out = document.getElementById('sec-lock-result');
  if (out) out.innerHTML = '<span style="color:#888">Locking…</span>';
  var r = await fetch(API + '/security/lock-account/' + encodeURIComponent(eid), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ minutes: parseInt(minutes, 10), reason: reason }) });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { if (out) out.innerHTML = '<span style="color:#B42318" data-testid="sec-lock-error">' + secLogEsc(d.detail || 'Could not lock') + '</span>'; return; }
  if (out) out.innerHTML = '<div data-testid="sec-lock-done" style="background:#FEE2E2;color:#991B1B;border-radius:8px;padding:8px 10px"><i class="fas fa-lock" style="margin-right:6px"></i><b>' + secLogEsc(d.name || eid) + '</b> locked ' + secLogEsc(d.label || '') + ' · signed out everywhere · HR notified (' + secLogEsc((d.hr_notified || []).join(', ')) + ')' + (d.email ? ' · HR e-mail ' + secLogEsc(d.email) : '') + (d.person_email ? ' · employee e-mailed: ' + secLogEsc(d.person_email.status || '') + (d.person_email.to ? ' → ' + secLogEsc(d.person_email.to) : '') : '') + '</div>';
  var cb = document.querySelector('[data-testid="sec-lock-confirm"]'); if (cb) cb.disabled = true;
  if (typeof secBlockedLoad === 'function' && document.querySelector('[data-testid="sec-locks-panel"]')) { try { secBlockedLoad(document.getElementById('content')); } catch (e) {} }
}
async function secLockUnlock(eid) {
  if (!confirm('Unlock ' + eid + '?')) return;
  var r = await fetch(API + '/unlock-account/' + encodeURIComponent(eid), { method: 'POST' });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { alert(d.detail || 'Could not unlock'); return; }
  await secLockAccountModal(eid);
  var out = document.getElementById('sec-lock-result');
  if (out) out.innerHTML = '<div data-testid="sec-lock-unlocked" style="background:#F0FDF4;color:#166534;border:1px solid #BBF7D0;border-radius:8px;padding:8px 10px"><i class="fas fa-unlock" style="margin-right:6px"></i>Unlocked' + (d.person_email ? ' · employee e-mailed: ' + secLogEsc(d.person_email.status || '') + (d.person_email.to ? ' → ' + secLogEsc(d.person_email.to) : '') : '') + '</div>';
}
