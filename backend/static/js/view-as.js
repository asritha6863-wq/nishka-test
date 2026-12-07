// pt.617 — View As Staff: Super Admin and 007 open the admin portal or the staff app exactly as another person sees it, view only,
// without that person's password. The viewer stays signed in as himself; nothing is saved or sent while he looks, the person is
// not told, and every view is kept in the Security Log (this page lists them too).
var _va = { timer: null, access: null, reason: '', days: 30 };
function _vaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _vaWhen(s) { var d = s ? new Date(s) : null; return d && !isNaN(d) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Dubai' }) : '—'; }

async function renderViewAs(c) {
  c.innerHTML = '<div class="card" data-testid="va-page"><p style="color:#666">Loading…</p></div>';
  var a = { allowed: false };
  try { a = await (await fetch(API + '/view-as/access')).json(); } catch (e) {}
  if (!a.allowed || (typeof _VIEW_AS !== 'undefined' && _VIEW_AS)) {
    c.innerHTML = '<div class="card" data-testid="va-denied"><p style="color:#B91C1C;margin:0">View As Staff is only for Super Admin and 007.</p></div>';
    return;
  }
  _va.access = a;
  c.innerHTML = '<div class="card" data-testid="va-page" style="max-width:1100px">'
    + '<h2 style="margin:0 0 4px">View As Staff</h2>'
    + '<p style="color:#666;font-size:13.5px;margin:0 0 6px;max-width:820px">See the admin portal or the staff app exactly as another person sees it — no password needed. You only look: nothing can be saved, approved or sent while you view, and the person is not told. Every view is kept in the Security Log.</p>'
    + '<p style="color:#92400E;background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:8px 12px;font-size:12.5px;margin:0 0 16px;max-width:820px" data-testid="va-rule">A view ends by itself after ' + (a.minutes || 60) + ' minutes, or as soon as you press <b>Exit view</b>.</p>'
    + '<div id="va-reason-box" data-testid="va-reason-box" style="border:1.5px solid #E5E7EB;border-radius:14px;padding:12px 14px;margin:0 0 16px;max-width:820px;box-sizing:border-box">'   // pt.619
    + '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px"><div style="font-weight:700;font-size:13.5px">1. Why are you viewing? <span style="color:#B91C1C">*</span></div>'
    + '<button type="button" id="va-reasons-edit" data-testid="va-reasons-edit" onclick="_vaEdOpen()" style="margin-left:auto;border:none;background:none;color:#1D4ED8;font-size:12.5px;font-weight:700;cursor:pointer;padding:0"><i class="fas fa-pen" style="margin-right:5px"></i>Edit the ready reasons</button></div>'
    + '<div id="va-reasons" style="display:flex;gap:8px;flex-wrap:wrap">' + _vaChips(a.reasons) + '</div>'
    + '<input data-testid="va-reason-own" id="va-reason-own" maxlength="200" placeholder="Or type your own reason…" autocomplete="off" oninput="_vaReasonTyped(this.value)" style="width:100%;max-width:520px;box-sizing:border-box;margin-top:10px;padding:9px 13px;border:1.5px solid #E5E7EB;border-radius:10px;font-size:13.5px;outline:none;text-transform:none">'
    + '<div style="font-size:12px;color:#64748B;margin-top:6px">Kept with the view in the Security Log.</div>'
    + '<div id="va-reasons-editor" data-testid="va-reasons-editor" style="display:none"></div></div>'
    + '<div style="font-weight:700;font-size:13.5px;margin-bottom:8px">2. Who?</div>'
    + '<input data-testid="va-search" id="va-search" placeholder="Type a name or employee ID…" autocomplete="off" oninput="_vaSearch(this.value)" style="width:100%;max-width:520px;box-sizing:border-box;padding:11px 14px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:14px;outline:none">'
    + '<div id="va-results" data-testid="va-results" style="margin-top:12px"></div>'
    + '<p id="va-msg" data-testid="va-msg" style="font-size:13px;font-weight:600;min-height:18px;margin:10px 0 0"></p></div>'
    + '<div class="card" data-testid="va-history-card" style="max-width:1100px;margin-top:16px"><div style="display:flex;align-items:center;gap:10px"><h3 style="margin:0">Who viewed as whom</h3>'
    + '<select data-testid="va-history-days" onchange="_vaHistory(+this.value)" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px"><option value="7">Last 7 days</option><option value="30" selected>Last 30 days</option><option value="90">Last 90 days</option></select></div>'
    + '<div id="va-history" data-testid="va-history" style="margin-top:10px"><p style="color:#999">Loading…</p></div></div>';
  try { var note = sessionStorage.getItem('view_as_note'); if (note) { sessionStorage.removeItem('view_as_note'); _vaMsg(note, true); } } catch (e) {}
  _va.reason = '';
  _vaHistory(30);
}

function _vaChips(list) {
  if (!(list || []).length) return '<span data-testid="va-reasons-none" style="color:#64748B;font-size:13px">No ready reasons — type your own below.</span>';
  return list.map(function (r, i) {
    return '<button type="button" data-testid="va-reason-' + i + '" onclick="_vaPickReason(' + i + ')" style="border:1.5px solid #E5E7EB;background:#fff;color:#1E1B2E;border-radius:999px;padding:7px 14px;font-size:13px;font-weight:600;cursor:pointer">' + _vaEsc(r) + '</button>';
  }).join('');
}

// pt.620 — the ready reasons are the admins' own list: add one, change the wording, remove one. Views already in the Security Log
// keep the reason they were given.
var _vaEd = null;
async function _vaEdOpen() {
  var ed = document.getElementById('va-reasons-editor');
  document.getElementById('va-reasons-edit').style.display = 'none';
  ed.style.display = 'block';
  ed.innerHTML = '<p style="color:#666;font-size:13px;margin:12px 0 0">Loading…</p>';
  try {
    var r = await fetch(API + '/view-as/reasons');
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _vaEd = { list: (d.reasons || []).slice(), standard: d.standard || [], max: d.max || 12, by: d.changed_by_name || d.changed_by || '', at: d.changed_at || '' };
    _vaEdPaint();
  } catch (e) { _vaEdClose(); _vaMsg('Could not open the list: ' + e.message, true); }
}
function _vaEdRead() { document.querySelectorAll('#va-reasons-editor input[data-i]').forEach(function (el) { _vaEd.list[+el.dataset.i] = el.value; }); }
function _vaEdPaint(msg, bad) {
  var btn = 'border:1.5px solid #E5E7EB;background:#fff;color:#1E1B2E;border-radius:8px;padding:7px 13px;font-size:12.5px;font-weight:700;cursor:pointer';
  var full = _vaEd.list.length >= _vaEd.max;
  document.getElementById('va-reasons-editor').innerHTML = '<div style="border-top:1px dashed #D1D5DB;margin-top:14px;padding-top:12px">'
    + '<div style="font-weight:700;font-size:13px;margin-bottom:3px">Ready reasons</div>'
    + '<div style="font-size:12px;color:#64748B;margin-bottom:10px;max-width:640px">Everyone who uses View As Staff picks from this list, in the portal and in the staff app. Change the wording, remove a reason or add your own (up to ' + _vaEd.max + '). Views already in the Security Log keep the reason they were given.</div>'
    + (_vaEd.list.length ? _vaEd.list.map(function (r, i) {
      return '<div style="display:flex;gap:8px;align-items:center;margin-bottom:6px"><span style="width:18px;color:#94A3B8;font-size:12px;text-align:right">' + (i + 1) + '.</span>'
        + '<input data-i="' + i + '" data-keep-case="1" data-testid="va-reason-edit-' + i + '" maxlength="80" value="' + _vaEsc(r) + '" placeholder="Type the reason" autocomplete="off" style="flex:1;max-width:460px;box-sizing:border-box;padding:8px 11px;border:1.5px solid #E5E7EB;border-radius:8px;font-size:13px;outline:none;text-transform:none">'
        + '<button type="button" data-testid="va-reason-remove-' + i + '" onclick="_vaEdRemove(' + i + ')" title="Remove this reason" style="' + btn + ';color:#B91C1C;border-color:#FCA5A5"><i class="fas fa-trash" style="margin-right:5px"></i>Remove</button></div>';
    }).join('') : '<p data-testid="va-reasons-edit-empty" style="color:#64748B;font-size:13px;margin:0 0 8px">No ready reasons — everyone types their own reason.</p>')
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">'
    + '<button type="button" data-testid="va-reason-add" onclick="_vaEdAdd()"' + (full ? ' disabled title="The list is full"' : '') + ' style="' + btn + (full ? ';opacity:.5;cursor:not-allowed' : '') + '"><i class="fas fa-plus" style="margin-right:5px"></i>Add a reason</button>'
    + '<button type="button" data-testid="va-reasons-save" onclick="_vaEdSave()" style="' + btn + ';background:#1E1B2E;color:#fff;border-color:#1E1B2E">Save the list</button>'
    + '<button type="button" data-testid="va-reasons-cancel" onclick="_vaEdClose()" style="' + btn + '">Cancel</button>'
    + '<button type="button" data-testid="va-reasons-standard" onclick="_vaEdStandard()" style="' + btn + ';margin-left:auto;border-style:dashed;color:#475569">Put back the standard list</button></div>'
    + '<p data-testid="va-reasons-msg" style="font-size:12.5px;font-weight:600;min-height:17px;margin:8px 0 0;color:' + (bad ? '#B91C1C' : '#047857') + '">' + _vaEsc(msg || '') + '</p>'
    + (_vaEd.at ? '<div data-testid="va-reasons-changed" style="font-size:11.5px;color:#94A3B8">Last changed by ' + _vaEsc(_vaEd.by || 'an admin') + ' on ' + _vaEsc(_vaWhen(_vaEd.at)) + '</div>' : '') + '</div>';
}
function _vaEdAdd() {
  _vaEdRead();
  if (_vaEd.list.length >= _vaEd.max) return;
  _vaEd.list.push('');
  _vaEdPaint();
  var last = document.querySelector('#va-reasons-editor input[data-i="' + (_vaEd.list.length - 1) + '"]');
  if (last) last.focus();
}
function _vaEdRemove(i) { _vaEdRead(); _vaEd.list.splice(i, 1); _vaEdPaint(); }
function _vaEdStandard() { _vaEd.list = _vaEd.standard.slice(); _vaEdPaint('The standard list is back — press Save the list to keep it.'); }
function _vaEdClose() {
  _vaEd = null;
  var ed = document.getElementById('va-reasons-editor'), link = document.getElementById('va-reasons-edit');
  if (ed) { ed.style.display = 'none'; ed.innerHTML = ''; }
  if (link) link.style.display = '';
}
async function _vaEdSave() {
  _vaEdRead();
  try {
    var r = await fetch(API + '/view-as/reasons', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reasons: _vaEd.list }) });
    var d = await r.json().catch(function () { return {}; });
    if (!r.ok) return _vaEdPaint(typeof d.detail === 'string' ? d.detail : 'Could not save the list', true);
    _va.access.reasons = d.reasons || [];
    document.getElementById('va-reasons').innerHTML = _vaChips(_va.access.reasons);
    _vaReasonClear();
    _vaEdClose();
    _vaMsg('The ready reasons are saved — ' + (_va.access.reasons.length ? _va.access.reasons.length + ' in the list.' : 'the list is empty, everyone types their own.'));
  } catch (e) { _vaEdPaint('Could not save the list: ' + e.message, true); }
}

// pt.619 — a view cannot start without a reason: a ready one, or the viewer's own words
function _vaPaintReasons(on) {
  document.querySelectorAll('#va-reasons button').forEach(function (b, i) {
    b.style.background = i === on ? '#1E1B2E' : '#fff'; b.style.color = i === on ? '#fff' : '#1E1B2E'; b.style.borderColor = i === on ? '#1E1B2E' : '#E5E7EB';
    b.setAttribute('aria-pressed', i === on ? 'true' : 'false');
  });
  var box = document.getElementById('va-reason-box');
  if (box) box.style.borderColor = '#E5E7EB';
}
function _vaPickReason(i) {
  _va.reason = ((_va.access && _va.access.reasons) || [])[i] || '';
  var own = document.getElementById('va-reason-own');
  if (own) own.value = '';
  _vaPaintReasons(i);
  _vaMsg('');
}
function _vaReasonTyped(v) { _va.reason = (v || '').trim(); _vaPaintReasons(-1); }
function _vaReason() {
  if ((_va.reason || '').length >= 3) return _va.reason;
  var box = document.getElementById('va-reason-box');
  if (box) { box.style.borderColor = '#B91C1C'; box.scrollIntoView({ block: 'center' }); }
  _vaMsg('Say why you are viewing first — pick a reason or type your own.', true);
  return '';
}
function _vaReasonClear() { _va.reason = ''; var own = document.getElementById('va-reason-own'); if (own) own.value = ''; _vaPaintReasons(-1); }

function _vaSearch(q) {
  clearTimeout(_va.timer);
  var box = document.getElementById('va-results');
  if ((q || '').trim().length < 2) { box.innerHTML = ''; return; }
  _va.timer = setTimeout(async function () {
    var r = await fetch(API + '/view-as/people?q=' + encodeURIComponent(q.trim()));
    var d = await r.json().catch(function () { return {}; });
    if (!r.ok) { box.innerHTML = '<p style="color:#B91C1C">' + _vaEsc(d.detail || 'Could not search') + '</p>'; return; }
    box.innerHTML = (d.people || []).length ? d.people.map(function (p) {
      var id = _vaEsc(p.employee_id);
      return '<div data-testid="va-person-' + id + '" style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 12px;border:1px solid #F0D4DB;border-radius:12px;margin-bottom:8px;background:#fff">'
        + '<div style="flex:1;min-width:240px"><b>' + _vaEsc(p.name) + '</b> <span style="color:#967E84">#' + id + '</span>'
        + '<div style="font-size:12.5px;color:#64748B">' + _vaEsc([p.designation, String(p.role || '').toUpperCase(), p.branch_id].filter(Boolean).join(' · ')) + '</div></div>'
        + '<button class="btn btn-primary" data-testid="va-open-portal-' + id + '" onclick="_vaOpenPortal(\'' + id + '\')">See the portal as this person</button>'
        + '<button class="btn btn-outline" data-testid="va-open-app-' + id + '" onclick="_vaOpenApp(\'' + id + '\')">See the staff app as this person</button></div>';
    }).join('') : '<p data-testid="va-no-results" style="color:#888">Nobody matches “' + _vaEsc(q) + '”.</p>';
  }, 250);
}

function _vaMsg(text, bad) { var m = document.getElementById('va-msg'); if (m) { m.textContent = text || ''; m.style.color = bad ? '#B91C1C' : '#047857'; } }

async function _vaOpenPortal(eid) {
  var why = _vaReason();
  if (!why) return;
  _vaMsg('Opening…');
  try {
    var r = await fetch(API + '/view-as/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, surface: 'portal', reason: why }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (!canAccessPortal(d.user)) {   // this person has no admin portal — there is nothing to look at here
      fetch(API + '/view-as/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ grant: d.grant }) }).then(function () { _vaHistory(30); }).catch(function () {});
      return _vaMsg(d.user.name + ' cannot open the admin portal — use “See the staff app as this person”.', true);
    }
    sessionStorage.setItem('view_as', JSON.stringify({ grant: d.grant, vid: d.vid, expires_at: d.expires_at, by: d.by, target: { employee_id: d.user.employee_id, name: d.user.name } }));
    sessionStorage.setItem('view_as_user', JSON.stringify(d.user));
    location.replace(location.pathname);
  } catch (e) { _vaMsg('Could not open: ' + e.message, true); }
}

// pt.619 — one click: the staff app opens in a new tab as the person, with no second sign-in. The link works once, for 60 seconds,
// and that tab can only look as this one person (it is never a sign-in of yours).
async function _vaOpenApp(eid) {
  var why = _vaReason();
  if (!why) return;
  var tab = null;
  try { tab = (typeof _rawOpenRef === 'function' ? _rawOpenRef : window.open)('about:blank', '_blank'); } catch (e) {}   // opened on the click itself, or the browser blocks it
  _vaMsg('Opening the staff app…');
  try {
    var r = await fetch(API + '/view-as/handoff', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, reason: why }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var url = (d.app_url || location.origin) + '/view-as?code=' + encodeURIComponent(d.code);
    if (tab && !tab.closed) {
      tab.location.href = url;
      _vaMsg('The staff app opened in a new tab as this person — view only. Press Exit view there (or close the tab) when you are done.');
    } else {
      var m = document.getElementById('va-msg');
      m.style.color = '#B45309';
      m.innerHTML = 'Your browser stopped the new tab. <a data-testid="va-open-link" href="' + _vaEsc(url) + '" target="_blank" rel="noopener" style="color:#1D4ED8;font-weight:700">Open the staff app as this person</a> — the link works once, for ' + (d.seconds || 60) + ' seconds.';
    }
    _vaReasonClear();
    setTimeout(function () { _vaHistory(_va.days); }, 2500);
  } catch (e) {
    if (tab) { try { tab.close(); } catch (x) {} }
    _vaMsg('Could not open: ' + e.message, true);
  }
}

async function _vaHistory(days) {
  var box = document.getElementById('va-history');
  if (!box) return;
  _va.days = days || 30;
  try {
    var r = await fetch(API + '/security/view-as?days=' + (days || 30));
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    box.innerHTML = _vaHistoryHtml(d.views || []);
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C">' + _vaEsc(e.message) + '</p>'; }
}

function _vaHistoryHtml(rows) {
  if (!rows.length) return '<p data-testid="va-history-empty" style="color:#888;margin:0">Nobody has used View As Staff in this period.</p>';
  var td = 'padding:8px 10px;border-bottom:1px solid #F3F4F6;text-align:left;vertical-align:top';
  return '<div style="overflow:auto"><table data-testid="va-history-table" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#6B7280;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px">'
    + ['When (UAE)', 'Who looked', 'Looked as', 'Why', 'Where', 'For', 'Pages opened', 'State', 'From'].map(function (h) { return '<th style="' + td + '">' + h + '</th>'; }).join('') + '</tr></thead><tbody>'
    + rows.map(function (v, i) {
      return '<tr data-testid="va-history-row-' + i + '"><td style="' + td + ';white-space:nowrap">' + _vaEsc(_vaWhen(v.at)) + '</td>'
        + '<td style="' + td + '"><b>' + _vaEsc(v.name) + '</b> <span style="color:#967E84">#' + _vaEsc(v.employee_id) + '</span></td>'
        + '<td style="' + td + '"><b>' + _vaEsc(v.target_name) + '</b> <span style="color:#967E84">#' + _vaEsc(v.target_id) + '</span><div style="font-size:11.5px;color:#64748B">' + _vaEsc(String(v.target_role || '').toUpperCase()) + '</div></td>'
        + '<td data-testid="va-history-why-' + i + '" style="' + td + ';max-width:240px">' + (v.reason ? _vaEsc(v.reason) : '<span style="color:#94A3B8">—</span>') + '</td>'
        + '<td style="' + td + '">' + (v.surface === 'portal' ? 'Admin portal' : 'Staff app') + (v.one_click ? '<div style="font-size:11.5px;color:#64748B">one click from the portal</div>' : '') + '</td>'
        + '<td style="' + td + ';white-space:nowrap">' + (v.minutes != null ? v.minutes + ' min' : '—') + '</td>'
        + '<td style="' + td + '">' + (v.requests || 0) + '</td>'
        + '<td style="' + td + '">' + (v.state === 'not_opened' ? '<span style="color:#64748B">Not opened</span>' : v.open ? '<span style="color:#B45309;font-weight:700">Open now</span>' : '<span style="color:#047857">Ended</span>') + '</td>'
        + '<td style="' + td + ';font-size:12px;color:#64748B">' + _vaEsc(v.device_label || '') + '<div>' + _vaEsc(v.ip || '') + '</div></td></tr>';
    }).join('') + '</tbody></table></div>';
}
window.renderViewAs = renderViewAs;
