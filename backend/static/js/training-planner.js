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
    + '</div>';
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
