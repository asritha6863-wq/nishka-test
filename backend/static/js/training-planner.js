// pt.613 — Training Planner: who plans the trainings (Learning & Development). Admins pick the person here, e.g. while the usual
// planner is away. Unfinished training tickets move to the new planner; the former planner keeps seeing them.
var _tp = null, _tpUsers = [];
function _tpEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _tpWhen(s) { var d = s ? new Date(s) : null; return d && !isNaN(d) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }) : ''; }

async function renderTrainingPlanner(c) {
  c.innerHTML = '<div class="card" data-testid="tp-page"><p style="color:#666">Loading…</p></div>';
  try {
    var res = await Promise.all([fetch(API + '/tickets/training/planner'), fetch(API + '/users?light=true')]);
    var d = await res[0].json();
    if (!res[0].ok) throw new Error(d.detail || 'HTTP ' + res[0].status);
    var users = res[1].ok ? await res[1].json() : [];
    _tp = d;
    _tpUsers = (Array.isArray(users) ? users : (users.users || [])).filter(function (u) { return u.is_active !== false && !!u.is_test_account === !!d.qa; });
    _tpRender(c);
  } catch (e) {
    c.innerHTML = '<div class="card" data-testid="tp-page"><h3>Training Planner</h3><p style="color:#B91C1C" data-testid="tp-error">' + _tpEsc(e.message) + '</p></div>';
  }
}

function _tpRender(c, msg, bad) {
  var p = _tp.planner, n = _tp.unfinished || 0;
  var who = p ? '<b style="font-size:17px" data-testid="tp-current-name">' + _tpEsc(p.name) + '</b> <span style="color:#967E84">#' + _tpEsc(p.employee_id) + '</span>'
    + '<div style="font-size:13px;color:#475569;margin-top:2px">' + _tpEsc(p.department || '') + (_tp.is_default ? ' · the usual planner' : '') + '</div>'
    : '<b data-testid="tp-current-name" style="color:#B45309">Nobody yet</b>';
  var changes = (_tp.changes || []).map(function (x) {
    return '<tr><td style="padding:6px 10px 6px 0;white-space:nowrap">' + _tpEsc(_tpWhen(x.at)) + '</td><td style="padding:6px 10px 6px 0">' + _tpEsc(x.from_name || '—') + ' → <b>' + _tpEsc(x.to_name) + '</b></td>'
      + '<td style="padding:6px 10px 6px 0">' + _tpEsc(x.by_name || x.by) + '</td><td style="padding:6px 0">' + (x.moved || 0) + ' moved</td></tr>';
  }).join('');
  c.innerHTML = '<div class="card" data-testid="tp-page" style="max-width:760px">'
    + '<h3 style="margin-bottom:4px">Training Planner</h3>'
    + '<p style="font-size:13px;color:#666;margin-bottom:16px">Training tickets are escalated to this person, who sets the date, the plan and the staff and marks the attendance.' + (_tp.qa ? ' <b>Test account — this only changes the test stand-in.</b>' : '') + '</p>'
    + '<div data-testid="tp-current" style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:12px;padding:14px 16px;margin-bottom:18px">'
    + '<div style="font-size:11px;font-weight:700;color:#92400E;letter-spacing:.5px;text-transform:uppercase;margin-bottom:4px">Plans the trainings now</div>' + who
    + '<div style="font-size:13px;color:#78350F;margin-top:8px" data-testid="tp-unfinished">' + (n ? n + ' unfinished training ticket' + (n === 1 ? ' is' : 's are') + ' with ' + _tpEsc(p ? p.name.split(' ')[0] : 'the planner') + '.' : 'No unfinished training tickets.') + '</div></div>'
    + '<label style="font-size:13px;font-weight:600;display:block;margin-bottom:6px">Choose another planner</label>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">'
    + '<input list="tp-people" id="tp-pick" data-testid="tp-pick" placeholder="Type a name or employee ID" autocomplete="off" style="flex:1;min-width:260px;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px">'
    + '<datalist id="tp-people">' + _tpUsers.map(function (u) { return '<option value="' + _tpEsc(u.employee_id + ' — ' + u.name) + '"></option>'; }).join('') + '</datalist>'
    + '<button class="btn btn-primary" onclick="_tpSave()" data-testid="tp-save">Make this person the planner</button></div>'
    + '<p style="font-size:12.5px;color:#64748B;margin-top:8px">Unfinished training tickets move to the new planner, who is told at once. The former planner keeps seeing them. Finished trainings stay as they are.</p>'
    + '<p id="tp-msg" data-testid="tp-msg" style="font-size:13px;font-weight:600;margin-top:10px;min-height:18px;color:' + (bad ? '#B91C1C' : '#047857') + '">' + _tpEsc(msg || '') + '</p>'
    + (changes ? '<h4 style="margin:18px 0 6px;font-size:14px">Recent changes</h4><table data-testid="tp-changes" style="font-size:13px;border-collapse:collapse">' + changes + '</table>' : '')
    + '</div>' + _tcCard();
  _tcLoad();
}

// pt.629 / 630 — Certificate signatures: who signs the training certificates. Each box carries the signature the person already keeps
// on the profile (the purchase-order one); a picture uploaded here is used on certificates instead.
function _tcCard() {
  return '<div class="card" data-testid="tc-card" style="max-width:760px;margin-top:16px">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0">Certificate signatures</h3>'
    + '<button class="btn btn-outline" onclick="window.open(authUrl(API + \'/tickets/training/certificate/sample.pdf\'))" data-testid="tc-sample">Open a sample certificate</button></div>'
    + '<p style="font-size:13px;color:#666;margin:6px 0 12px">Staff marked as attended get a Certificate of Attendance (Training tile of the app, and by WhatsApp); the trainer gets a Certificate of Conducting. '
    + 'They are signed by the trainer of that training, the Operations Head and the Chairman with <b>the signature each of them already keeps on the profile</b> — the one used on purchase orders. '
    + 'Nothing has to be uploaded here. Upload a picture only when a different signature should appear on certificates.</p>'
    + '<div id="tc-body" data-testid="tc-body" style="font-size:13px;color:#666">Loading…</div>'
    + '<p id="tc-msg" data-testid="tc-msg" style="font-size:13px;font-weight:600;margin-top:10px;min-height:18px"></p></div>';
}

async function _tcLoad() {
  var el = document.getElementById('tc-body');
  if (!el) return;
  try {
    var r = await fetch(API + '/tickets/training/certificate/signers');
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tcShow(d);
  } catch (e) { el.innerHTML = '<span style="color:#B91C1C" data-testid="tc-error">' + _tpEsc(e.message) + '</span>'; }
}

function _tcShow(d, msg) {
  var base = API + '/tickets/training/certificate/signers/';
  document.getElementById('tc-body').innerHTML = d.signers.map(function (s) {
    var id = _tpEsc(s.employee_id);
    var state = s.shows === 'uploaded'
      ? '<span style="color:#047857;font-weight:600" data-testid="tc-sign-status-' + id + '">Uploaded for certificates</span> <span style="color:#64748B">· ' + _tpEsc(_tpWhen(s.at)) + ' by ' + _tpEsc(s.by_name || '')
        + (s.profile ? ' · used instead of the profile signature' : '') + '</span>'
      : s.shows === 'profile'
        ? '<span style="color:#047857;font-weight:600" data-testid="tc-sign-status-' + id + '">Uses the profile signature</span> <span style="color:#64748B">· the one on purchase orders</span>'
        : '<span style="color:#B45309;font-weight:600" data-testid="tc-sign-status-' + id + '">No signature yet</span> <span style="color:#64748B">· the certificate shows the name only, until this person signs once in the app (Profile → Signature) or a picture is uploaded here</span>';
    return '<div data-testid="tc-sign-row-' + id + '" style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;padding:12px 0;border-top:1px solid #F1E9EC">'
      + '<div style="flex:1;min-width:230px"><div style="font-size:11px;font-weight:700;color:#92400E;letter-spacing:.5px;text-transform:uppercase">' + _tpEsc(s.label) + '</div>'
      + '<b style="font-size:14.5px;color:#1E1B2E">' + _tpEsc(s.name) + '</b> <span style="color:#967E84">#' + id + '</span><div style="margin-top:2px">' + state + '</div></div>'
      + (s.shows ? '<img data-testid="tc-sign-img-' + id + '" src="' + _tpEsc(authUrl(base + encodeURIComponent(s.employee_id) + '/signature?v=' + encodeURIComponent(s.shows + (s.at || '')))) + '" alt="signature" '
        + 'style="height:44px;max-width:150px;object-fit:contain;background:#fff;border:1px solid #eee;border-radius:6px;padding:2px">' : '')
      + '<div style="display:flex;gap:8px;flex-wrap:wrap">'
      + '<input type="file" accept="image/*" id="tc-file-' + id + '" data-testid="tc-sign-file-' + id + '" style="display:none" onchange="_tcUpload(\'' + id + '\', this)">'
      + '<button class="btn btn-primary" onclick="document.getElementById(\'tc-file-' + id + '\').click()" data-testid="tc-sign-upload-' + id + '">' + (s.has ? 'Replace' : s.profile ? 'Upload a different one' : 'Upload a signature') + '</button>'
      + (s.has ? '<button class="btn btn-outline" onclick="_tcRemove(\'' + id + '\')" data-testid="tc-sign-remove-' + id + '">' + (s.profile ? 'Back to the profile signature' : 'Remove') + '</button>' : '')
      + '</div></div>';
  }).join('') || '<span data-testid="tc-empty">Nobody signs yet — choose the training planner first.</span>';
  var m = document.getElementById('tc-msg');
  m.textContent = msg || '';
  m.style.color = '#047857';
}

function _tcUpload(id, input) {
  var f = input.files && input.files[0];
  if (!f) return;
  var fd = new FormData();
  fd.append('file', f);
  _tcSend(id, 'signature', { method: 'POST', body: fd }, 'Signature saved — certificates carry this one from now on.');
}

function _tcRemove(id) {
  if (confirm('Remove the picture uploaded for certificates? The certificates go back to the signature on the profile (or the name only).')) _tcSend(id, 'remove', { method: 'POST' }, 'Signature removed.');
}

async function _tcSend(id, what, opts, done) {
  var m = document.getElementById('tc-msg');
  m.textContent = 'Saving…';
  m.style.color = '#475569';
  try {
    var r = await fetch(API + '/tickets/training/certificate/signers/' + encodeURIComponent(id) + '/' + what, opts);
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tcShow(d, done);
  } catch (e) { m.textContent = 'Not saved: ' + e.message; m.style.color = '#B91C1C'; }
}

async function _tpSave() {
  var page = document.querySelector('[data-testid="tp-page"]'), c = page.parentNode;
  var raw = document.getElementById('tp-pick').value.trim();
  var id = raw.split(' — ')[0].trim();
  var u = _tpUsers.find(function (x) { return x.employee_id === id; });
  if (!u) return _tpRender(c, 'Pick a person from the list.', true);
  var n = _tp.unfinished || 0, old = _tp.planner ? _tp.planner.name : '';
  if (!confirm('Make ' + u.name + ' the training planner?' + (n ? '\n\n' + n + ' unfinished training ticket' + (n === 1 ? '' : 's') + ' will move from ' + old + ' to ' + u.name + '.' : ''))) return;
  var msg = document.getElementById('tp-msg'); msg.textContent = 'Saving…'; msg.style.color = '#475569';
  try {
    var r = await fetch(API + '/tickets/training/planner', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ planner_id: id }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tp = d;
    _tpRender(c, u.name + ' now plans the trainings' + (d.moved ? ' — ' + d.moved + ' ticket' + (d.moved === 1 ? '' : 's') + ' moved over.' : '.'));
  } catch (e) { _tpRender(c, 'Not saved: ' + e.message, true); }
}
window.renderTrainingPlanner = renderTrainingPlanner;
