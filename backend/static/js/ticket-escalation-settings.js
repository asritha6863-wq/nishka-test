// pt.507 — Store Ticket Escalation: which departments use the store approval chain (store manager → store director →
// department), who gets the first e-mail + WhatsApp per department, the escalation steps (after N days → people) and
// whether Sundays count. Everyone allowed on the helpdesk board can view; admins + Javeed (007) can change.
var _tes = null, _tesWork = null, _tesUsers = [], _tesOpen = {};   // pt.589 — _tesOpen: which steps show the per-department picks
function _tesEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _tesName(eid) {
  var u = _tesUsers.find(function (x) { return x.employee_id === eid; });
  return (u && u.name) || (_tes && _tes.names[eid]) || eid;
}
function _tesCatName(id) {
  var c = (_tes.categories || []).find(function (x) { return x.category_id === id; });
  return c ? c.name : id;
}

async function renderTicketEscalationSettings(c) {
  c.innerHTML = '<div class="card" data-testid="tes-page"><p style="color:#666">Loading…</p></div>';
  try {
    var res = await Promise.all([fetch(API + '/tickets/escalation/store-flow/settings'), fetch(API + '/users?light=true')]);
    var d = await res[0].json();
    if (!res[0].ok) throw new Error(d.detail || 'HTTP ' + res[0].status);
    var users = res[1].ok ? await res[1].json() : [];
    _tesUsers = (Array.isArray(users) ? users : (users.users || [])).filter(function (u) { return u.is_active !== false && !u.is_test_account; });
    _tesSet(d);
    _tesRender(c);
  } catch (e) {
    c.innerHTML = '<div class="card" data-testid="tes-page"><h3>Store Ticket Escalation</h3><p style="color:#B91C1C" data-testid="tes-error">' + _tesEsc(e.message) + '</p></div>';
  }
}

function _tesSet(d) {
  _tes = d;
  _tesWork = JSON.parse(JSON.stringify(d.settings));
}

function _tesChips(scope, key, ids, emptyText) {
  var edit = _tes.can_edit;
  var h = (ids || []).map(function (eid) {
    return '<span data-testid="tes-chip-' + scope + '-' + key + '-' + eid + '" style="display:inline-flex;align-items:center;gap:6px;background:#FDF2F5;border:1px solid #F3C3D0;color:#7A1F3A;border-radius:999px;padding:4px 10px;font-size:12.5px;font-weight:600">'
      + _tesEsc(_tesName(eid)) + ' <span style="color:#967E84;font-weight:500">#' + _tesEsc(eid) + '</span>'
      + (edit ? '<button onclick="_tesRemove(\'' + scope + '\',\'' + key + '\',\'' + eid + '\')" data-testid="tes-chip-remove-' + scope + '-' + key + '-' + eid + '" style="border:0;background:none;color:#C04365;cursor:pointer;font-size:14px;line-height:1;padding:0">×</button>' : '') + '</span>';
  }).join(' ');
  if (!ids || !ids.length) h = emptyText ? '<span style="font-size:12.5px;color:#64748B">' + emptyText + '</span>' : '<span style="font-size:12.5px;color:#B45309">Nobody yet</span>';
  if (edit) h += ' <input list="tes-people" placeholder="+ add person" data-testid="tes-add-' + scope + '-' + key + '" onchange="_tesAdd(\'' + scope + '\',\'' + key + '\',this)" style="padding:5px 8px;border:1px solid #ddd;border-radius:999px;font-size:12.5px;min-width:200px">';
  return '<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">' + h + '</div>';
}

function _tesCatsHtml() {
  var dis = _tes.can_edit ? '' : ' disabled';
  return '<div style="display:flex;flex-wrap:wrap;gap:8px">' + _tes.categories.map(function (cat) {
    var on = _tesWork.categories.indexOf(cat.category_id) >= 0;
    return '<label data-testid="tes-cat-label-' + cat.category_id + '" style="display:flex;align-items:center;gap:6px;padding:7px 12px;border-radius:999px;border:1px solid ' + (on ? '#C04365' : '#E5E7EB') + ';background:' + (on ? '#FDF2F5' : '#fff') + ';font-size:13px;cursor:pointer">'
      + '<input type="checkbox" data-testid="tes-cat-' + cat.category_id + '"' + (on ? ' checked' : '') + dis + ' onchange="_tesToggleCat(\'' + cat.category_id + '\',this.checked)">' + _tesEsc(cat.name) + '</label>';
  }).join('') + '</div>';
}

function _tesFirstHtml() {
  if (!_tesWork.categories.length) return '<p style="font-size:13px;color:#666" data-testid="tes-first-empty">No department uses the store chain — store tickets follow the normal Ticket Routing.</p>';
  return _tesWork.categories.map(function (cat) {
    return '<div data-testid="tes-first-row-' + cat + '" style="display:grid;grid-template-columns:180px 1fr;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid #F1F5F9">'
      + '<b style="font-size:13px">' + _tesEsc(_tesCatName(cat)) + '</b>' + _tesChips('first', cat, _tesWork.arrival_ids[cat] || []) + '</div>';
  }).join('');
}

function _tesEscHtml() {
  var edit = _tes.can_edit, h = '';
  _tesWork.escalation.forEach(function (r, i) {
    h += '<div data-testid="tes-esc-row-' + i + '" style="display:grid;grid-template-columns:220px 1fr auto;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid #F1F5F9">'
      + '<label style="font-size:13px;font-weight:600">Still open after <input type="number" min="1" max="30" value="' + r.after_days + '" data-testid="tes-esc-days-' + i + '"' + (edit ? '' : ' disabled') + ' onchange="_tesDays(' + i + ',this.value)" style="width:60px;padding:5px;border:1px solid #ddd;border-radius:6px"> days →</label>'
      + _tesChips('esc', String(i), r.ids)
      + (edit ? '<button class="btn btn-outline" data-testid="tes-esc-remove-' + i + '" onclick="_tesRemoveStep(' + i + ')" style="padding:5px 10px;font-size:12px;color:#B91C1C">Remove</button>' : '<span></span>') + '</div>';
    h += _tesByCatHtml(r, i);
  });
  if (!_tesWork.escalation.length) h += '<p style="font-size:13px;color:#B45309" data-testid="tes-esc-empty">No escalation — open tickets stay with the department.</p>';
  if (edit && _tesWork.escalation.length < 4) h += '<button class="btn btn-outline" data-testid="tes-esc-add" onclick="_tesAddStep()" style="margin-top:10px;padding:6px 14px;font-size:12.5px">+ Add escalation step</button>';
  return h;
}

// pt.589 — under each step: a different person per department (blank → the step's people above)
function _tesOwn(r, cat) { return ((r.by_category || {})[cat] || []); }
function _tesByCatHtml(r, i) {
  if (!_tesWork.categories.length) return '';
  var set = _tesWork.categories.filter(function (c) { return _tesOwn(r, c).length; }).length;
  var open = _tesOpen[i] !== undefined ? _tesOpen[i] : set > 0;
  var shared = r.ids.map(_tesName).join(', ') || 'nobody';
  var h = '<div data-testid="tes-bycat-' + i + '" style="padding:4px 0 10px 18px;border-bottom:1px solid #F1F5F9">';
  h += '<button class="btn btn-outline" data-testid="tes-bycat-toggle-' + i + '" onclick="_tesOpen[' + i + ']=' + (!open) + ';_tesRefresh()" style="padding:4px 12px;font-size:12px">'
    + (open ? '▾' : '▸') + ' Different person per department' + (set ? ' (' + set + ' set)' : '') + '</button>';
  if (open) {
    h += '<div style="font-size:12px;color:#666;margin:6px 0 2px">Leave a department blank to use ' + _tesEsc(shared) + '.</div>';
    h += _tesWork.categories.map(function (cat) {
      return '<div data-testid="tes-bycat-row-' + i + '-' + cat + '" style="display:grid;grid-template-columns:180px 1fr;gap:12px;align-items:center;padding:6px 0">'
        + '<span style="font-size:12.5px;font-weight:600">' + _tesEsc(_tesCatName(cat)) + '</span>'
        + _tesChips('bycat', i + '~' + cat, _tesOwn(r, cat), 'Same as above — ' + _tesEsc(shared)) + '</div>';
    }).join('');
  }
  return h + '</div>';
}

function _tesPreview() {
  var rules = _tesWork.escalation.slice().sort(function (a, b) { return a.after_days - b.after_days; });
  return _tesWork.categories.map(function (cat) {
    var steps = rules.map(function (r) {
      var ids = _tesOwn(r, cat).length ? _tesOwn(r, cat) : r.ids;
      return 'day ' + r.after_days + ' → ' + (ids.map(_tesName).join(', ') || '—');
    });
    var first = (_tesWork.arrival_ids[cat] || []).map(_tesName).join(', ') || 'nobody';
    return '<div data-testid="tes-preview-' + cat + '">• <b>' + _tesEsc(_tesCatName(cat)) + '</b>: store manager → store director → ' + _tesEsc(first) + (steps.length ? ' · ' + _tesEsc(steps.join(' · ')) : '') + '</div>';
  }).join('') + '<div style="color:#666;margin-top:4px">Days are counted from the director\'s approval' + (_tesWork.skip_sundays ? ', Sundays not counted.' : ', Sundays counted.') + '</div>';
}

function _tesRender(c) {
  c = c || document.getElementById('content-area') || document.querySelector('[data-testid="tes-page"]').parentNode;
  var m = _tes.meta || {};
  var h = '<div class="card" data-testid="tes-page"><h3 style="margin-bottom:4px">Store ticket approvals &amp; escalation</h3>';
  h += '<p style="color:#666;font-size:13px;margin:0 0 14px">Store staff → Store manager → Store director (no director → cluster director) → department. Every approver gets one-tap <b>Approve / Reject</b> links on WhatsApp (single use, 7 days; reject needs a reason). Updates go only to the person who raised the ticket. Changes apply straight away.</p>';
  if (!_tes.can_edit) h += '<div data-testid="tes-readonly" style="font-size:12.5px;background:#F1F5F9;border-radius:8px;padding:8px 12px;margin-bottom:14px;color:#475569">View only — only admins and Javeed can change these settings.</div>';
  h += '<h4 style="margin:16px 0 8px">1 · Departments that use the store approval chain</h4><div id="tes-cats">' + _tesCatsHtml() + '</div>';
  h += '<h4 style="margin:20px 0 4px">2 · First contact when the ticket reaches the department</h4><div style="font-size:12px;color:#666;margin-bottom:4px">E-mail + WhatsApp. The ticket itself is assigned to Level 1 in Ticket Routing.</div><div id="tes-first">' + _tesFirstHtml() + '</div>';
  h += '<h4 style="margin:20px 0 4px">3 · Escalation if still open</h4><div style="font-size:12px;color:#666;margin-bottom:4px">E-mail + WhatsApp + app; the ticket is marked Escalated. Replaces Level 2 / 3 of Ticket Routing for store tickets.</div><div id="tes-esc">' + _tesEscHtml() + '</div>';
  h += '<h4 style="margin:20px 0 8px">4 · Counting days</h4><label style="font-size:13px;display:flex;align-items:center;gap:8px"><input type="checkbox" data-testid="tes-skip-sundays"' + (_tesWork.skip_sundays ? ' checked' : '') + (_tes.can_edit ? '' : ' disabled') + ' onchange="_tesWork.skip_sundays=this.checked;_tesRefresh()"> Don\'t count Sundays</label>';
  h += '<div data-testid="tes-preview" id="tes-preview" style="margin-top:18px;padding:12px;background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;font-size:13px;line-height:1.7">' + _tesPreview() + '</div>';
  if (_tes.can_edit) h += '<div style="display:flex;gap:10px;align-items:center;margin-top:16px"><button class="btn btn-primary" data-testid="tes-save" onclick="_tesSave()" style="padding:9px 22px">Save</button><button class="btn btn-outline" data-testid="tes-reset" onclick="_tesWork=JSON.parse(JSON.stringify(_tes.settings));_tesRefresh()" style="padding:9px 16px">Undo changes</button><span id="tes-msg" data-testid="tes-msg" style="font-size:13px"></span></div>';
  h += '<div data-testid="tes-meta" style="font-size:12px;color:#94A3B8;margin-top:10px">' + (m.updated_at ? 'Last changed by ' + _tesEsc(m.updated_by_name || m.updated_by) + ' on ' + _tesEsc(new Date(m.updated_at).toLocaleString('en-GB', { timeZone: 'Asia/Dubai' })) : 'Using the standard settings (never changed).') + '</div>';
  h += '<datalist id="tes-people">' + _tesUsers.map(function (u) { return '<option value="' + _tesEsc(u.employee_id + ' - ' + (u.name || '')) + '"></option>'; }).join('') + '</datalist></div>';
  c.innerHTML = h + '<div id="scm-box" data-testid="scm-box"></div>';
  _scmLoad();
}

// pt.593/596 — store confirmation: 3 days with the store, 3 days with the store head, then fines + Javeed / picked people — open until they confirm
var _scm = null;
async function _scmLoad() {
  var box = document.getElementById('scm-box'); if (!box) return;
  try {
    var r = await fetch(API + '/ticket-confirm/settings'); var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _scm = d; _scmRender();
  } catch (e) { box.innerHTML = '<div class="card"><p style="color:#B91C1C" data-testid="scm-error">' + _tesEsc(e.message) + '</p></div>'; }
}
function _scmRender() {
  var d = _scm, dis = d.can_edit ? '' : ' disabled';
  var h = '<div class="card" style="margin-top:16px" data-testid="scm-card"><h3 style="margin-bottom:4px">Store confirmation e-mails</h3>'
    + '<p style="color:#666;font-size:13px;margin:0 0 12px">When IT finishes a ticket, the <b>store mailbox</b> gets a bold “please confirm” e-mail (copy: the store manager) and a reminder every day; then the <b>store head</b> gets one every day. One button opens a page with <b>1–5 stars</b> — confirming closes the ticket; “Not fixed” sends it back to IT. HO tickets and stores without a mailbox → the person who raised it.</p>'
    + '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#F8FAFC"><th style="text-align:left;padding:6px 8px">Store</th><th style="text-align:left;padding:6px 8px">Store e-mail (To)</th><th style="text-align:left;padding:6px 8px">Store head (after the store days)</th></tr></thead><tbody>'
    + d.stores.map(function (st) {
      return '<tr style="border-bottom:1px solid #F1F5F9"><td style="padding:6px 8px;font-weight:700">' + _tesEsc(st.branch_id) + '</td><td style="padding:6px 8px"><input type="email" data-scm-store="' + _tesEsc(st.branch_id) + '" data-testid="scm-email-' + _tesEsc(st.branch_id).replace(/\s+/g, '-') + '" value="' + _tesEsc(st.email) + '" placeholder="' + (st.branch_id === 'HO' ? 'not needed — goes to the person who raised it' : 'store@nishkajewellery.com') + '"' + dis + ' style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:8px"></td><td style="padding:6px 8px;color:#475569">' + (st.branch_id === 'HO' ? '—' : '<div style="font-size:12px;margin-bottom:3px">' + _tesEsc(st.head || 'no store head set') + '</div><input type="email" data-scm-head="' + _tesEsc(st.branch_id) + '" data-on-record="' + _tesEsc(st.head_email_on_record) + '" data-testid="scm-head-' + _tesEsc(st.branch_id).replace(/\s+/g, '-') + '" value="' + _tesEsc(st.head_email) + '" placeholder="no e-mail on record — type one"' + dis + ' style="width:100%;padding:6px 8px;border:1px solid ' + (st.head_email ? '#ddd' : '#FCA5A5') + ';border-radius:8px">' + (st.head_email ? '' : '<div data-testid="scm-head-missing-' + _tesEsc(st.branch_id).replace(/\s+/g, '-') + '" style="font-size:11.5px;color:#B91C1C;margin-top:2px">Not copied until an e-mail is added</div>')) + '</td></tr>';
    }).join('') + '</tbody></table>'
    + '<div style="display:flex;gap:18px;flex-wrap:wrap;align-items:center;margin-top:12px;font-size:13px">'
    + '<label>Store gets a reminder every day for <input type="number" id="scm-store-days" data-testid="scm-store-days" min="1" max="10" value="' + d.store_days + '"' + dis + ' style="width:56px;padding:5px"> days</label>'
    + '<label>then the store head for <input type="number" id="scm-head-days" data-testid="scm-head-days" min="1" max="10" value="' + d.head_days + '"' + dis + ' style="width:56px;padding:5px"> days</label>'
    + '<label>then fine the store manager and the store head <input type="number" id="scm-fine" data-testid="scm-fine" min="0" max="10000" value="' + d.no_confirm_fine + '"' + dis + ' style="width:70px;padding:5px"> AED each</label>'
    + '<label><input type="checkbox" id="scm-fine-on" data-testid="scm-fine-on"' + (d.no_confirm_fine_on ? ' checked' : '') + dis + '> Fines on</label></div>'
    + '<div style="display:flex;gap:18px;flex-wrap:wrap;align-items:center;margin-top:10px;font-size:13px">'
    + '<label style="flex:1;min-width:320px">and send it to <b>' + _tesEsc(d.javeed_name) + '</b> + <input id="scm-esc" data-testid="scm-esc" list="tes-people" placeholder="more people: employee IDs, comma-separated" value="' + _tesEsc((d.escalate_extra_ids || []).join(', ')) + '"' + dis + ' style="width:60%;padding:5px;text-transform:none" data-keep-case="1"></label>'
    + '<span style="color:#475569">— reminded daily; it stays open until one of them confirms (the store can no longer close it)</span>'
    + '<label><input type="checkbox" id="scm-enabled" data-testid="scm-enabled"' + (d.enabled ? ' checked' : '') + dis + '> Send these e-mails</label></div>'
    + '<div data-testid="scm-ladder" style="margin-top:8px;font-size:12.5px;color:#475569">Now: ' + d.store_days + ' days store → ' + d.head_days + ' days store head → fines + ' + (d.escalate_people || []).map(function (p) { return _tesEsc(p.name); }).join(', ') + ' → stays open until one of them confirms.</div>';
  if (d.can_edit) h += '<div style="display:flex;gap:10px;align-items:center;margin-top:12px"><button class="btn btn-primary" data-testid="scm-save" onclick="_scmSave()">Save e-mails</button><span id="scm-msg" data-testid="scm-msg" style="font-size:13px"></span></div>';
  h += '<div style="font-size:12px;color:#94A3B8;margin-top:8px" data-testid="scm-meta">' + (d.meta && d.meta.updated_at ? 'Last changed by ' + _tesEsc(d.meta.updated_by_name || d.meta.updated_by) + ' on ' + _tesEsc(new Date(d.meta.updated_at).toLocaleString('en-GB', { timeZone: 'Asia/Dubai' })) : 'Using the store list given on 24/11/2026 (never changed).') + '</div></div>';
  document.getElementById('scm-box').innerHTML = h;
}
async function _scmSave() {
  var msg = document.getElementById('scm-msg'); msg.textContent = 'Saving…'; msg.style.color = '#475569';
  var emails = {};
  document.querySelectorAll('[data-scm-store]').forEach(function (el) { if (el.value.trim()) emails[el.getAttribute('data-scm-store')] = el.value.trim(); });
  var heads = {};   // only when different from the e-mail on the head's employee record
  document.querySelectorAll('[data-scm-head]').forEach(function (el) { var v = el.value.trim(); if (v && v.toLowerCase() !== (el.getAttribute('data-on-record') || '').toLowerCase()) heads[el.getAttribute('data-scm-head')] = v; });
  try {
    var r = await fetch(API + '/ticket-confirm/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ store_emails: emails, head_emails: heads, enabled: document.getElementById('scm-enabled').checked, store_days: +document.getElementById('scm-store-days').value, head_days: +document.getElementById('scm-head-days').value, no_confirm_fine: +document.getElementById('scm-fine').value, no_confirm_fine_on: document.getElementById('scm-fine-on').checked, escalate_extra_ids: document.getElementById('scm-esc').value.split(',').map(function (x) { return x.trim().split(/[\s-]/)[0]; }).filter(Boolean) }) });
    var d = await r.json(); if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _scm = d; _scmRender();
    var m2 = document.getElementById('scm-msg'); if (m2) { m2.textContent = 'Saved.'; m2.style.color = '#047857'; }
  } catch (e) { msg.textContent = 'Not saved: ' + e.message; msg.style.color = '#B91C1C'; }
}

function _tesRefresh() {  // only the edited sections — the Save row must survive an input's blur → change → refresh
  var sec = { 'tes-cats': _tesCatsHtml, 'tes-first': _tesFirstHtml, 'tes-esc': _tesEscHtml, 'tes-preview': _tesPreview };
  if (!document.getElementById('tes-cats')) { var page = document.querySelector('[data-testid="tes-page"]'); if (page) _tesRender(page.parentNode); return; }
  Object.keys(sec).forEach(function (id) { var el = document.getElementById(id); if (el) el.innerHTML = sec[id](); });
  var sun = document.querySelector('[data-testid="tes-skip-sundays"]');
  if (sun) sun.checked = !!_tesWork.skip_sundays;
}
function _tesToggleCat(id, on) {
  var i = _tesWork.categories.indexOf(id);
  if (on && i < 0) { _tesWork.categories.push(id); if (!_tesWork.arrival_ids[id]) _tesWork.arrival_ids[id] = []; }
  if (!on && i >= 0) _tesWork.categories.splice(i, 1);
  _tesRefresh();
}
function _tesList(scope, key) {
  if (scope === 'first') return (_tesWork.arrival_ids[key] = _tesWork.arrival_ids[key] || []);
  if (scope === 'bycat') {
    var p = key.split('~'), r = _tesWork.escalation[+p[0]];
    r.by_category = r.by_category || {};
    return (r.by_category[p[1]] = r.by_category[p[1]] || []);
  }
  return _tesWork.escalation[+key].ids;
}
function _tesAdd(scope, key, el) {
  var raw = (el.value || '').trim(), eid = raw.split(' - ')[0].trim();
  var u = _tesUsers.find(function (x) { return x.employee_id === eid; }) || _tesUsers.find(function (x) { return (x.name || '').toLowerCase() === raw.toLowerCase(); });
  el.value = '';
  if (!u) { _tesMsg('Pick a person from the list', true); return; }
  var list = _tesList(scope, key);
  if (list.indexOf(u.employee_id) < 0) {
    if (list.length >= 5) { _tesMsg('At most 5 people per step', true); return; }
    list.push(u.employee_id);
  }
  _tesRefresh();
}
function _tesRemove(scope, key, eid) {
  var list = _tesList(scope, key), i = list.indexOf(eid);
  if (i >= 0) list.splice(i, 1);
  _tesRefresh();
}
function _tesDays(i, v) { _tesWork.escalation[i].after_days = parseInt(v, 10) || 1; _tesRefresh(); }
function _tesAddStep() {
  var last = _tesWork.escalation.reduce(function (m, r) { return Math.max(m, r.after_days); }, 0);
  _tesWork.escalation.push({ after_days: Math.min(last + 2, 30), ids: [] });
  _tesRefresh();
}
function _tesRemoveStep(i) { _tesWork.escalation.splice(i, 1); _tesOpen = {}; _tesRefresh(); }
function _tesMsg(t, bad) {
  var el = document.getElementById('tes-msg');
  if (el) { el.textContent = t; el.style.color = bad ? '#B91C1C' : '#047857'; }
}

async function _tesSave() {
  _tesMsg('Saving…');
  try {
    var body = JSON.parse(JSON.stringify(_tesWork));
    var r = await fetch(API + '/tickets/escalation/store-flow/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tesSet(d);
    var page = document.querySelector('[data-testid="tes-page"]');
    if (page) _tesRender(page.parentNode);
    _tesMsg('Saved — new tickets and the hourly escalation check use these settings now.');
  } catch (e) { _tesMsg('Not saved: ' + e.message, true); }
}
window.renderTicketEscalationSettings = renderTicketEscalationSettings;
