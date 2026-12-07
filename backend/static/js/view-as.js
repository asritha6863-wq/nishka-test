// pt.617 — View As Staff: Super Admin and 007 open the admin portal or the staff app exactly as another person sees it, view only,
// without that person's password. The viewer stays signed in as himself; nothing is saved or sent while he looks, the person is
// not told, and every view is kept in the Security Log (this page lists them too).
var _va = { timer: null, access: null };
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
    + '<input data-testid="va-search" id="va-search" placeholder="Type a name or employee ID…" autocomplete="off" oninput="_vaSearch(this.value)" style="width:100%;max-width:520px;box-sizing:border-box;padding:11px 14px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:14px;outline:none">'
    + '<div id="va-results" data-testid="va-results" style="margin-top:12px"></div>'
    + '<p id="va-msg" data-testid="va-msg" style="font-size:13px;font-weight:600;min-height:18px;margin:10px 0 0"></p></div>'
    + '<div class="card" data-testid="va-history-card" style="max-width:1100px;margin-top:16px"><div style="display:flex;align-items:center;gap:10px"><h3 style="margin:0">Who viewed as whom</h3>'
    + '<select data-testid="va-history-days" onchange="_vaHistory(+this.value)" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px"><option value="7">Last 7 days</option><option value="30" selected>Last 30 days</option><option value="90">Last 90 days</option></select></div>'
    + '<div id="va-history" data-testid="va-history" style="margin-top:10px"><p style="color:#999">Loading…</p></div></div>';
  try { var note = sessionStorage.getItem('view_as_note'); if (note) { sessionStorage.removeItem('view_as_note'); _vaMsg(note, true); } } catch (e) {}
  _vaHistory(30);
}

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
  _vaMsg('Opening…');
  try {
    var r = await fetch(API + '/view-as/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, surface: 'portal' }) });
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

function _vaOpenApp(eid) {
  window.open(((_va.access && _va.access.app_url) || location.origin) + '/view-as?eid=' + encodeURIComponent(eid), '_blank');
  _vaMsg('The staff app opened in a new tab. If it asks, sign in there as yourself — it then opens as this person.');
}

async function _vaHistory(days) {
  var box = document.getElementById('va-history');
  if (!box) return;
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
    + ['When (UAE)', 'Who looked', 'Looked as', 'Where', 'For', 'Pages opened', 'State', 'From'].map(function (h) { return '<th style="' + td + '">' + h + '</th>'; }).join('') + '</tr></thead><tbody>'
    + rows.map(function (v, i) {
      return '<tr data-testid="va-history-row-' + i + '"><td style="' + td + ';white-space:nowrap">' + _vaEsc(_vaWhen(v.at)) + '</td>'
        + '<td style="' + td + '"><b>' + _vaEsc(v.name) + '</b> <span style="color:#967E84">#' + _vaEsc(v.employee_id) + '</span></td>'
        + '<td style="' + td + '"><b>' + _vaEsc(v.target_name) + '</b> <span style="color:#967E84">#' + _vaEsc(v.target_id) + '</span><div style="font-size:11.5px;color:#64748B">' + _vaEsc(String(v.target_role || '').toUpperCase()) + '</div></td>'
        + '<td style="' + td + '">' + (v.surface === 'portal' ? 'Admin portal' : 'Staff app') + '</td>'
        + '<td style="' + td + ';white-space:nowrap">' + (v.minutes != null ? v.minutes + ' min' : '—') + '</td>'
        + '<td style="' + td + '">' + (v.requests || 0) + '</td>'
        + '<td style="' + td + '">' + (v.open ? '<span style="color:#B45309;font-weight:700">Open now</span>' : '<span style="color:#047857">Ended</span>') + '</td>'
        + '<td style="' + td + ';font-size:12px;color:#64748B">' + _vaEsc(v.device_label || '') + '<div>' + _vaEsc(v.ip || '') + '</div></td></tr>';
    }).join('') + '</tbody></table></div>';
}
window.renderViewAs = renderViewAs;
