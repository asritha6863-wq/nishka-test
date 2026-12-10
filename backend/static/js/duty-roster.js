// pt.414 — Duty Roster (portal). Store manager plans day-by-day duties → Store Director approves → published.
// Changes to a published roster need a reason per staff and go Store Director → HR / owner. History shows how often each
// staff member's duty was changed. Settings (owner / HR): who plans / approves per store, blocked weekly-off days, reminder time.
var _drMe = null, _drStore = '', _drRoster = null, _drTab = 'plan', _drDirty = {}, _drChangeMode = false;
function _drEid() { return (currentUser && currentUser.employee_id) || ''; }
function _drQ(extra) { return '?employee_id=' + encodeURIComponent(_drEid()) + (extra || ''); }
async function _drGet(path) { var r = await fetch(API + '/duty-roster' + path); if (!r.ok) { var t = await r.text(); throw new Error(_drErr(t)); } return r.json(); }
async function _drSend(method, path, body) { var opts = { method: method, headers: { 'Content-Type': 'application/json' } }; if (method !== 'DELETE') opts.body = JSON.stringify(Object.assign({ employee_id: _drEid() }, body || {})); var r = await fetch(API + '/duty-roster' + path, opts); var d = await r.json().catch(function () { return {}; }); if (!r.ok) { var e = new Error(_drErr(JSON.stringify(d))); e.data = d; throw e; } return d; }
function _drErr(t) { try { var j = JSON.parse(t); var d = j.detail; if (d && d.detail) return d.detail; return typeof d === 'string' ? d : (d ? JSON.stringify(d) : t); } catch (e) { return t; } }
function _drNice(iso) { var d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); }
function _drStatus(s) { var m = { draft: ['#64748b', 'Draft'], pending_director: ['#B45309', 'Awaiting Store Director'], published: ['#047857', 'Published'], rejected: ['#B42318', 'Sent back'], pending_hr: ['#7C3AED', 'Awaiting HR'], approved: ['#047857', 'Approved'] }; var x = m[s] || ['#64748b', s]; return '<span data-testid="dr-status" style="display:inline-block;padding:2px 10px;border-radius:999px;font-size:11px;font-weight:800;color:#fff;background:' + x[0] + '">' + x[1] + '</span>'; }
var _DR_COLORS = { OFF: '#FEE2E2', LEAVE: '#FEF3C7', '': '#fff' };
function _drCellColor(code, i) { if (code in _DR_COLORS) return _DR_COLORS[code]; var pal = ['#DBEAFE', '#DCFCE7', '#EDE9FE', '#FCE7F3', '#E0F2FE', '#F1F5F9']; return pal[i % pal.length]; }
function _drShiftShort(sh) { return (sh.slots || []).map(function (s) { return s.start + '–' + s.end; }).join(' & '); }

async function renderDutyRoster(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading duty roster…</p>';
  try { _drMe = await _drGet('/me' + _drQ()); } catch (e) { c.innerHTML = '<div style="padding:30px;color:#B42318">' + e.message + '</div>'; return; }
  if (!_drStore || _drMe.stores.indexOf(_drStore) < 0) _drStore = _drMe.maker_stores[0] || _drMe.approver_stores[0] || _drMe.stores[0] || '';
  var pend = _drMe.pending || {};
  var inboxTotal = (pend.rosters || 0) + (pend.changes || 0) + (pend.swaps || 0);
  var hasInbox = _drMe.is_owner || _drMe.can_hr_approve || _drMe.maker_stores.length || _drMe.approver_stores.length;
  var badge = function (n) { return n ? ' <b style="background:#B42318;color:#fff;border-radius:999px;padding:0 7px;font-size:11px">' + n + '</b>' : ''; };
  var h = '<div data-testid="duty-roster-page">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px"><div><h3 style="margin:0">Duty Roster</h3><div style="font-size:12px;color:#64748b">' + (_drMe.can_plan ? 'You plan: ' + (_drMe.is_owner || _drMe.is_hr ? 'any store' : _drMe.maker_stores.join(', ')) + '. ' : '') + (_drMe.can_approve ? 'You approve: ' + (_drMe.is_owner || _drMe.is_hr ? 'any store' : _drMe.approver_stores.join(', ')) + '. ' : '') + (!_drMe.can_plan && !_drMe.can_approve && !_drMe.view_all ? 'View only.' : '') + '</div></div>';
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap">';
  (hasInbox ? [['approvals', 'Approvals' + badge(inboxTotal)]] : []).concat([['plan', 'Plan & approve'], ['changes', 'Pending changes' + badge(pend.changes || 0)], ['swaps', 'Shift swaps' + badge(pend.swaps || 0)]]).concat(hasInbox ? [['weeklyoff', 'Weekly offs'], ['fairness', 'Fairness']] : []).concat([['attendance', 'Attendance match'], ['history', 'Change history']]).concat(hasInbox ? [['edits', 'Edits']] : []).concat(_drMe.view_all ? [['settings', 'Settings']] : []).forEach(function (t) {
    h += '<button class="btn ' + (_drTab === t[0] ? 'btn-primary' : 'btn-outline') + '" data-testid="dr-tab-' + t[0] + '" onclick="_drTab=\'' + t[0] + '\';renderDutyRoster(document.getElementById(\'content\'))" style="padding:7px 14px;font-size:13px">' + t[1] + '</button>';
  });
  h += '</div></div>';
  h += '<div id="dr-body"></div></div>';
  c.innerHTML = h;
  var body = document.getElementById('dr-body');
  if (_drTab === 'plan') await _drRenderPlan(body);
  else if (_drTab === 'approvals') await _drRenderApprovals(body);
  else if (_drTab === 'weeklyoff') await _drRenderWeeklyOff(body);
  else if (_drTab === 'fairness') await _drRenderFairness(body);
  else if (_drTab === 'changes') await _drRenderChanges(body);
  else if (_drTab === 'swaps') await _drRenderSwaps(body);
  else if (_drTab === 'attendance') await _drRenderAttendance(body);
  else if (_drTab === 'history') await _drRenderHistory(body);
  else if (_drTab === 'edits') await _drRenderEdits(body);
  else await _drRenderSettings(body);
}

// ───────── pt.445 · edits of published weeks (who changed what, how many times) + Monday digest to HR ─────────
async function _drRenderEdits(body) {
  var weeks = window._drEditWeeks || 4;
  var h = '<div style="display:flex;gap:10px;align-items:center;margin-bottom:10px;flex-wrap:wrap"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select id="dr-edits-store" data-testid="dr-edits-store" onchange="_drStore=this.value;_drRenderEdits(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px"><option value="">All my stores</option>' + _drMe.stores.map(function (b) { return '<option value="' + b + '"' + (b === _drStore ? ' selected' : '') + '>' + b + '</option>'; }).join('') + '</select>';
  h += '<select data-testid="dr-edits-weeks" onchange="window._drEditWeeks=parseInt(this.value,10);_drRenderEdits(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + [1, 4, 8, 12, 26].map(function (w) { return '<option value="' + w + '"' + (w === weeks ? ' selected' : '') + '>Last ' + w + ' week' + (w > 1 ? 's' : '') + '</option>'; }).join('') + '</select>';
  if (_drMe.view_all) h += '<button class="btn btn-outline" data-testid="dr-edits-digest-now" onclick="_drEditDigestNow()" style="padding:7px 12px;font-size:12.5px"><i class="fas fa-paper-plane" style="margin-right:5px"></i>Send digest to HR now</button><span style="font-size:11.5px;color:#64748b">HR + owner get it every Monday 09:30 (WhatsApp · app · e-mail).</span>';
  h += '</div>';
  var d; try { d = await _drGet('/edits' + _drQ('&weeks=' + weeks + (_drStore ? '&branch=' + encodeURIComponent(_drStore) : ''))); } catch (e) { body.innerHTML = h + '<div style="color:#B42318">' + e.message + '</div>'; return; }
  if (!d.rosters.length) { body.innerHTML = h + '<div data-testid="dr-edits-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No published week was edited since ' + _drNice(d.since) + '.</div>'; return; }
  h += '<div data-testid="dr-edits-summary" style="font-size:12.5px;color:#475569;margin-bottom:8px"><b>' + d.total_edits + '</b> edit(s) on <b>' + d.rosters.length + '</b> roster(s) · ' + d.stores.join(', ') + '</div>';
  d.rosters.forEach(function (ro) {
    h += '<div data-testid="dr-edits-roster-' + ro.roster_id + '" style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:12px 14px;margin-bottom:10px">';
    h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px"><div><b>' + ro.branch + '</b> · ' + (ro.date_from ? _drNice(ro.date_from) + ' – ' + _drNice(ro.date_to) : ro.roster_id) + (ro.deleted ? ' <span style="color:#B42318;font-size:11px">(roster since deleted)</span>' : '') + '</div>';
    h += '<span data-testid="dr-edits-count-' + ro.roster_id + '" style="background:#FEF3C7;color:#92400E;font-weight:800;font-size:12px;border-radius:999px;padding:3px 10px">edited ' + ro.edit_count + '×</span></div>';
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:8px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:5px">Edit</th><th style="text-align:left;padding:5px">Changed by</th><th style="text-align:left;padding:5px">Approved by</th><th style="text-align:left;padding:5px">When</th><th style="text-align:left;padding:5px">What changed</th></tr></thead><tbody>';
    ro.edits.forEach(function (e) {
      h += '<tr style="border-top:1px solid #F1F5F9;vertical-align:top"><td style="padding:5px;font-weight:800">#' + e.n + '</td><td style="padding:5px">' + (e.by_name || e.by || '—') + '</td><td style="padding:5px">' + (e.approved_by_name || e.approved_by || '—') + '</td><td style="padding:5px;white-space:nowrap">' + new Date(e.at).toLocaleString('en-GB', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) + '</td>';
      h += '<td style="padding:5px;color:#475569">' + e.cells + ' day(s) · ' + e.people + ' staff' + (e.note && e.note !== 'roster edited' ? ' · <i>' + e.note + '</i>' : '') + '<div style="font-size:11px;color:#64748b">' + e.lines.join('<br>') + (e.cells > e.lines.length ? '<br>… +' + (e.cells - e.lines.length) + ' more' : '') + '</div></td></tr>';
    });
    h += '</tbody></table></div>';
  });
  body.innerHTML = h;
}
async function _drEditDigestNow() { try { var d = await _drSend('POST', '/edits/digest/run-now', { dry_run: false }); alert('Digest sent to ' + d.recipients.join(', ') + (d.emails.length ? ' (+ e-mail to ' + d.emails.length + ')' : '') + ': ' + d.total_edits + ' edit(s).'); } catch (e) { alert(e.message); } }
async function _drWoNudgeNow() { try { var d = await _drSend('POST', '/weekly-off/nudge/run-now', { dry_run: false }); var ks = Object.keys(d.stores || {}); alert(ks.length ? 'Reminder sent for ' + ks.map(function (b) { return b + ' (' + d.stores[b].missing + ' missing → ' + d.sent[b].length + ' manager(s))'; }).join(', ') : 'Every staff member already has a weekly off — nothing to send.'); } catch (e) { alert(e.message); } }

// ───────── plan & approve ─────────
async function _drRenderPlan(body) {
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px">';
  h += '<label style="font-size:12px;font-weight:700;color:#555">Store</label><select id="dr-store" data-testid="dr-store" onchange="_drStore=this.value;_drRoster=null;renderDutyRoster(document.getElementById(\'content\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + _drMe.stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  if (_drMe.is_owner || _drMe.is_hr || _drMe.maker_stores.indexOf(_drStore) >= 0) {
    var nextMon = new Date(); nextMon.setDate(nextMon.getDate() + ((8 - nextMon.getDay()) % 7 || 7));
    h += '<span style="margin-left:auto"></span><label style="font-size:12px;color:#555">From</label><input type="date" id="dr-new-from" data-testid="dr-new-from" value="' + nextMon.toISOString().slice(0, 10) + '" style="padding:7px;border:1px solid #ddd;border-radius:8px">';
    h += '<select id="dr-new-days" data-testid="dr-new-days" style="padding:8px;border:1px solid #ddd;border-radius:8px"><option value="3">3 days</option><option value="5">5 days</option><option value="7" selected>1 week</option><option value="14">2 weeks</option></select>';
    h += '<label style="font-size:12px;color:#555;display:flex;align-items:center;gap:4px"><input type="checkbox" id="dr-new-copy" data-testid="dr-new-copy" checked>copy last roster</label>';
    h += '<button class="btn btn-primary" data-testid="dr-new-btn" onclick="_drCreate()" style="padding:8px 14px;font-size:13px">+ New roster</button>';
  }
  h += '</div><div id="dr-list"></div><div id="dr-grid"></div>';
  body.innerHTML = h;
  await _drRenderList();
  if (_drRoster) await _drOpen(_drRoster.roster_id);
}

async function _drRenderList() {
  var el = document.getElementById('dr-list'); if (!el) return;
  var d; try { d = await _drGet('/rosters' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&limit=12')); } catch (e) { el.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  if (!d.rosters.length) { el.innerHTML = '<div data-testid="dr-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No duty roster yet for ' + _drStore + '. ' + (_drMe.can_plan ? 'Pick the start date and click <b>+ New roster</b>.' : 'The store manager has not planned one yet.') + '</div>'; return; }
  var h = '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">';
  d.rosters.forEach(function (r) {
    var open = _drRoster && _drRoster.roster_id === r.roster_id;
    var canDel = (r.status !== 'published' && (_drMe.is_owner || _drMe.is_hr || _drMe.maker_stores.indexOf(_drStore) >= 0)) || (r.status === 'published' && _drMe.is_owner);
    h += '<div style="position:relative;display:inline-block"><button data-testid="dr-roster-chip-' + r.roster_id + '" onclick="_drOpen(\'' + r.roster_id + '\')" style="text-align:left;background:' + (open ? '#EEF2FF' : '#fff') + ';border:1px solid ' + (open ? '#6366F1' : '#E2E8F0') + ';border-radius:10px;padding:8px ' + (canDel ? '30px' : '12px') + ' 8px 12px;cursor:pointer;min-width:190px"><div style="font-weight:800;font-size:12.5px">' + _drNice(r.date_from) + ' → ' + _drNice(r.date_to) + '</div><div style="margin-top:4px;display:flex;gap:6px;align-items:center;font-size:11px;color:#64748b;flex-wrap:wrap">' + _drStatus(r.status) + (r.revision_status === 'pending_director' ? '<span data-testid="dr-rev-pending-' + r.roster_id + '" style="color:#B45309;font-weight:800">edit awaiting store head</span>' : '') + (r.edit_count ? '<span data-testid="dr-edit-count-' + r.roster_id + '">edited ' + r.edit_count + '×</span>' : '') + '</div></button>' + (canDel ? '<button data-testid="dr-delete-' + r.roster_id + '" title="Delete this roster" onclick="event.stopPropagation();_drDelete(\'' + r.roster_id + '\',\'' + r.status + '\')" style="position:absolute;top:6px;right:6px;border:none;background:transparent;color:#B42318;cursor:pointer;font-size:13px;line-height:1"><i class="fas fa-trash"></i></button>' : '') + '</div>';
  });
  el.innerHTML = h + '</div>';
  if (!_drRoster) { _drRoster = { roster_id: d.rosters[0].roster_id }; await _drOpen(d.rosters[0].roster_id); }
}

// pt.444 — delete a roster (drafts / sent back / waiting: manager, HR, owner · published: owner only). A copy is kept in the trash.
async function _drDelete(id, status) {
  if (!confirm(status === 'published' ? 'Delete this PUBLISHED roster? Staff will no longer see this week in My Duty.' : 'Delete this roster? It can be re-planned at any time.')) return;
  try { await _drSend('DELETE', '/rosters/' + id + _drQ()); if (_drRoster && _drRoster.roster_id === id) { _drRoster = null; var g = document.getElementById('dr-grid'); if (g) g.innerHTML = ''; } _drMe = await _drGet('/me' + _drQ()); await _drRenderList(); }
  catch (e) { alert(e.message); }
}

async function _drCreate() {
  var from = document.getElementById('dr-new-from').value, days = parseInt(document.getElementById('dr-new-days').value, 10), copy = document.getElementById('dr-new-copy').checked;
  if (!from) { alert('Pick a start date'); return; }
  var copyFrom = null;
  if (copy) { try { var l = await _drGet('/rosters' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&status=published&limit=1')); if (l.rosters[0]) copyFrom = l.rosters[0].roster_id; } catch (e) {} }
  try { var d = await _drSend('POST', '/rosters', { branch: _drStore, date_from: from, days: days, copy_from: copyFrom }); _drRoster = d; _drDirty = {}; _drChangeMode = false; await _drRenderList(); await _drOpen(d.roster_id); }
  catch (e) { alert(e.message); }
}

async function _drOpen(id) {
  var el = document.getElementById('dr-grid'); if (!el) return;
  el.innerHTML = '<p style="color:#999;padding:20px">Loading…</p>';
  try { _drRoster = await _drGet('/rosters/' + id + _drQ()); } catch (e) { el.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  _drDirty = {}; _drChangeMode = false;
  _drPaintGrid();
  var l = document.getElementById('dr-list'); if (l) { l.querySelectorAll('button').forEach(function (b) { var on = b.getAttribute('data-testid') === 'dr-roster-chip-' + id; b.style.background = on ? '#EEF2FF' : '#fff'; b.style.borderColor = on ? '#6366F1' : '#E2E8F0'; }); }
}

function _drPaintGrid() {
  var r = _drRoster, el = document.getElementById('dr-grid'); if (!r || !el) return;
  var editable = (r.can.plan && !_drChangeMode) || _drChangeMode;
  var shifts = r.shifts || [], shiftIdx = {}; shifts.forEach(function (s, i) { shiftIdx[s.shift_id] = i; });
  var h = '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:14px" data-testid="dr-grid-card">';
  var rev = r.revision || null, pub = r.status === 'published';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px"><div><b style="font-size:14px">' + r.branch + ' · ' + _drNice(r.date_from) + ' → ' + _drNice(r.date_to) + '</b> ' + _drStatus(r.status) + (r.version > 1 ? ' <span style="font-size:11px;color:#64748b">v' + r.version + '</span>' : '') + (r.edit_count ? ' <span data-testid="dr-edit-count" title="Approved edits after publishing" style="font-size:11px;color:#B45309;font-weight:800">edited ' + r.edit_count + '×</span>' : '') + '<div style="font-size:11.5px;color:#64748b;margin-top:3px">Planned by ' + (r.created_by_name || r.created_by) + (r.approved_by_name ? ' · approved by ' + r.approved_by_name : '') + (r.rejected_reason ? ' · <span style="color:#B42318">sent back: ' + r.rejected_reason + '</span>' : '') + '</div></div>';
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap">';
  if (r.can.plan && !_drChangeMode) { h += '<button class="btn btn-outline" data-testid="dr-save" onclick="_drSave()" style="padding:7px 12px;font-size:12.5px">' + (pub ? 'Save edit' : 'Save draft') + '</button>' + (pub ? '' : '<button class="btn btn-outline" data-testid="dr-suggest" onclick="_drSuggest()" title="Fill the blank duties: thin days first, each person gets the shift they are most under on (this week + last 4 published weeks)" style="padding:7px 12px;font-size:12.5px;border-color:#0E7490;color:#0E7490"><i class="fas fa-magic" style="margin-right:4px"></i>Suggest a plan</button>') + (r.can.submit || !pub ? '<button class="btn btn-primary" data-testid="dr-submit" onclick="_drSubmit()" style="padding:7px 12px;font-size:12.5px">' + (pub ? 'Send for approval' : 'Submit for approval') + '</button>' : '') + (r.can.discard_revision ? '<button class="btn btn-outline" data-testid="dr-discard-rev" onclick="_drDiscardRevision()" style="padding:7px 12px;font-size:12.5px;color:#B42318">Discard edit</button>' : ''); }
  if (r.can.approve) { h += '<button class="btn btn-primary" data-testid="dr-approve" onclick="_drApprove()" style="padding:7px 12px;font-size:12.5px;background:#047857;border-color:#047857">' + (pub ? 'Approve the edit' : 'Approve &amp; publish') + '</button><button class="btn btn-outline" data-testid="dr-reject" onclick="_drReject()" style="padding:7px 12px;font-size:12.5px;color:#B42318;border-color:#B42318">Send back</button>'; }
  if (r.can.delete) { h += '<button class="btn btn-outline" data-testid="dr-delete-open" onclick="_drDelete(\'' + r.roster_id + '\',\'' + r.status + '\')" style="padding:7px 12px;font-size:12.5px;color:#B42318"><i class="fas fa-trash" style="margin-right:4px"></i>Delete</button>'; }
  if (r.can.request_change && !_drChangeMode) { h += '<button class="btn btn-outline" data-testid="dr-change-mode" onclick="_drChangeMode=true;_drDirty={};_drPaintGrid()" style="padding:7px 12px;font-size:12.5px;border-color:#7C3AED;color:#7C3AED">Request change…</button>'; }
  if (_drChangeMode) { h += '<button class="btn btn-primary" data-testid="dr-change-submit" onclick="_drSubmitChanges()" style="padding:7px 12px;font-size:12.5px;background:#7C3AED;border-color:#7C3AED">Send ' + Object.keys(_drDirty).length + ' change(s) for approval</button><button class="btn btn-outline" data-testid="dr-change-cancel" onclick="_drChangeMode=false;_drDirty={};_drPaintGrid()" style="padding:7px 12px;font-size:12.5px">Cancel</button>'; }
  var exq = '/duty-roster/rosters/' + r.roster_id + '/export?employee_id=' + encodeURIComponent(_drEid());
  h += '<a class="btn btn-outline" data-testid="dr-export-xlsx" href="' + API + exq + '&format=xlsx" download style="padding:7px 12px;font-size:12.5px;text-decoration:none"><i class="fas fa-file-excel" style="margin-right:4px;color:#047857"></i>Excel</a>';
  h += '<a class="btn btn-outline" data-testid="dr-export-pdf" href="' + API + exq + '&format=pdf" target="_blank" rel="noopener" style="padding:7px 12px;font-size:12.5px;text-decoration:none"><i class="fas fa-print" style="margin-right:4px;color:#B42318"></i>Print PDF</a>';
  h += '</div></div>';
  if (_drChangeMode) h += '<div style="font-size:12px;background:#F5F3FF;border:1px solid #DDD6FE;border-radius:8px;padding:8px 10px;margin-bottom:8px;color:#5B21B6"><b>Change mode:</b> adjust the cells that must change. You will be asked for a <b>reason per staff member</b>. The change goes to the store head before staff see it.</div>';
  // pt.444 — published week being edited: the live week stays with staff until the store head approves
  if (pub && rev) {
    var diff = rev.diff || [];
    h += '<div data-testid="dr-rev-banner" style="font-size:12px;background:' + (rev.status === 'pending_director' ? '#FFFBEB' : '#EEF2FF') + ';border:1px solid ' + (rev.status === 'pending_director' ? '#FDE68A' : '#C7D2FE') + ';border-radius:8px;padding:8px 10px;margin-bottom:8px;color:#1E293B"><b>' + (rev.status === 'pending_director' ? 'Edit awaiting the store head' : 'Edit in progress') + '</b> · ' + diff.length + ' duty change' + (diff.length === 1 ? '' : 's') + ' by ' + (rev.submitted_by_name || rev.by_name || '') + (rev.rejected_reason ? ' · <span style="color:#B42318">sent back: ' + rev.rejected_reason + '</span>' : '') + '. Staff keep the published week until it is approved. ' + (diff.length ? '<span style="color:#64748b">' + diff.slice(0, 6).map(function (x) { var s = (r.staff || []).filter(function (p) { return p.employee_id === x.employee_id; })[0]; return (s ? s.name.split(' ')[0] : x.employee_id) + ' ' + _drNice(x.date) + ': ' + (x.from_code || '—') + ' → ' + (x.to_code || '—'); }).join(' · ') + (diff.length > 6 ? ' · …' : '') + '</span>' : '') + '</div>';
  } else if (pub && r.can.plan) {
    h += '<div data-testid="dr-pub-edit-hint" style="font-size:12px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:8px 10px;margin-bottom:8px;color:#475569">This week is approved. Store managers can change <b>only today\'s</b> duties: <b>Save edit</b>, then <b>Send for approval</b> with a reason type — the Store Director or HR approves. Other days: emergency cover or a staff shift swap in the app. ' + (r.edit_count ? 'Edited ' + r.edit_count + '× so far.' : 'Not edited yet.') + '</div>';
  }
  // legend
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap;font-size:11px;margin-bottom:8px"><span style="padding:2px 8px;border-radius:6px;background:' + _DR_COLORS.OFF + '">OFF = weekly off</span>' + shifts.map(function (s, i) { return '<span style="padding:2px 8px;border-radius:6px;background:' + _drCellColor(s.shift_id, i) + '">' + s.name + ' · ' + _drShiftShort(s) + '</span>'; }).join('') + '<span style="padding:2px 8px;border-radius:6px;background:' + _DR_COLORS.LEAVE + '">LEAVE</span></div>';
  var blocked = _drMe.off_blocked_days || [];
  h += '<div style="overflow:auto"><table style="border-collapse:collapse;width:100%;font-size:12px" data-testid="dr-grid"><thead><tr><th style="text-align:left;padding:6px;border-bottom:2px solid #E2E8F0;position:sticky;left:0;background:#fff">Staff</th>';
  r.days.forEach(function (d) { var dow = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][new Date(d + 'T00:00:00').getDay()]; h += '<th style="padding:6px;border-bottom:2px solid #E2E8F0;text-align:center;' + (blocked.indexOf(dow) >= 0 ? 'color:#B42318' : '') + '" title="' + (blocked.indexOf(dow) >= 0 ? 'Weekly off not allowed' : '') + '">' + _drNice(d) + (blocked.indexOf(dow) >= 0 ? '<div style="font-size:9px;font-weight:600">no OFF</div>' : '') + '</th>'; });
  h += '<th style="padding:6px;border-bottom:2px solid #E2E8F0">Offs</th></tr></thead><tbody>';
  var leave = (r.validation && r.validation.leave_days) || {};
  var DOWS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];
  (r.staff || []).forEach(function (s) {
    var row = (r.entries || {})[s.employee_id] || {};
    var offs = r.days.filter(function (d) { return (_drVal(s.employee_id, d, row[d])) === 'OFF'; }).length;
    h += '<tr data-testid="dr-row-' + s.employee_id + '"><td style="padding:5px 6px;border-bottom:1px solid #F1F5F9;white-space:nowrap;position:sticky;left:0;background:#fff"><b>' + (s.name || s.employee_id) + '</b><div style="font-size:10.5px;color:#64748b">' + (s.designation || '') + (s.weekly_off ? ' · <span data-testid="dr-wo-' + s.employee_id + '" title="Fixed weekly off (set by ' + (s.weekly_off_set_by || 'store') + ')" style="color:#B42318;font-weight:700">WO ' + s.weekly_off.charAt(0).toUpperCase() + s.weekly_off.slice(1) + '</span>' : ' · <span style="color:#94A3B8">no fixed WO</span>') + '</div></td>';
    r.days.forEach(function (d) {
      var code = _drVal(s.employee_id, d, row[d]);
      var changed = _drDirty[s.employee_id + '|' + d] !== undefined;
      var onLeave = (leave[s.employee_id] || []).indexOf(d) >= 0;
      var isWo = s.weekly_off && DOWS[new Date(d + 'T00:00:00').getDay()] === s.weekly_off;
      var woWorked = isWo && code && code !== 'OFF' && code !== 'LEAVE';
      var bg = _drCellColor(code || '', shiftIdx[code] || 0);
      h += '<td style="padding:3px;border-bottom:1px solid #F1F5F9;text-align:center;background:' + bg + (changed ? ';outline:2px solid #7C3AED' : '') + (woWorked ? ';box-shadow:inset 0 0 0 2px #F59E0B' : '') + '" title="' + (onLeave ? 'Approved leave on this day' : woWorked ? 'On duty on their fixed weekly off' : isWo ? 'Fixed weekly off' : '') + '">';
      if (editable) {
        h += '<select data-testid="dr-cell-' + s.employee_id + '-' + d + '" onchange="_drSet(\'' + s.employee_id + '\',\'' + d + '\',this.value)" style="border:none;background:transparent;font-size:11.5px;width:100%;text-align:center;cursor:pointer"><option value=""' + (!code ? ' selected' : '') + '>—</option><option value="OFF"' + (code === 'OFF' ? ' selected' : '') + '>OFF</option>' + shifts.filter(function (sh) { return !sh.legacy || code === sh.shift_id; }).map(function (sh) { return '<option value="' + sh.shift_id + '"' + (code === sh.shift_id ? ' selected' : '') + '>' + sh.name.replace(/ SHIFT/i, '') + '</option>'; }).join('') + '<option value="LEAVE"' + (code === 'LEAVE' ? ' selected' : '') + '>LEAVE</option></select>';
      } else {
        var sh = shifts[shiftIdx[code]];
        h += '<span style="font-size:11.5px;font-weight:' + (code ? '700' : '400') + '">' + (code === 'OFF' ? 'OFF' : code === 'LEAVE' ? 'LEAVE' : sh ? sh.name : (code || '—')) + '</span>' + (sh ? '<div style="font-size:9.5px;color:#475569">' + _drShiftShort(sh) + '</div>' : '');
      }
      h += (onLeave ? '<div style="font-size:9px;color:#B45309">leave</div>' : woWorked ? '<div data-testid="dr-wo-worked-' + s.employee_id + '-' + d + '" style="font-size:9px;color:#B45309;font-weight:700">wk off worked</div>' : '') + '</td>';
    });
    h += '<td style="text-align:center;border-bottom:1px solid #F1F5F9;font-weight:700;color:' + (offs ? '#047857' : '#B42318') + '">' + offs + '</td></tr>';
  });
  // pt.419 — coverage footer: who is on duty per day, thin days flagged (live, follows unsaved edits)
  var onDuty = {}, busiest = 0;
  r.days.forEach(function (d) { var n = 0; (r.staff || []).forEach(function (s) { var c = _drVal(s.employee_id, d, ((r.entries || {})[s.employee_id] || {})[d]); if (c && c !== 'OFF' && c !== 'LEAVE') n++; }); onDuty[d] = n; if (n > busiest) busiest = n; });
  var minHc = r.min_headcount || 0, thinShare = r.thin_share || 0.6;
  h += '<tr data-testid="dr-coverage-row" style="background:#F8FAFC"><td style="padding:5px 6px;position:sticky;left:0;background:#F8FAFC;font-weight:800;font-size:11.5px">On duty' + (minHc ? '<div style="font-size:9.5px;color:#64748b;font-weight:600">min ' + minHc + '</div>' : '') + '</td>';
  r.days.forEach(function (d) { var n = onDuty[d], thin = (busiest && n < busiest * thinShare) || (minHc && n < minHc); h += '<td data-testid="dr-cov-' + d + '" style="text-align:center;font-weight:800;padding:5px;color:' + (thin ? '#B45309' : '#047857') + (thin ? ';background:#FEF3C7' : '') + '" title="' + (thin ? 'Thin coverage' : '') + '">' + n + (thin ? '<div style="font-size:9px;font-weight:700">thin</div>' : '') + '</td>'; });
  h += '<td></td></tr>';
  // pt.448 — how many of each duty per day (one row per shift + OFF / Leave / not planned), week total at the end
  var mixRows = (r.shifts || []).map(function (s) { return { key: s.shift_id, label: (s.name || s.shift_id).replace(' SHIFT', ''), bg: '#FFFFFF' }; }).concat([{ key: 'OFF', label: 'Weekly off', bg: '#F1F5F9' }, { key: 'LEAVE', label: 'Leave', bg: '#FEF2F2' }, { key: '__blank', label: 'Not planned', bg: '#FFF7ED' }]);
  var mix = {}; r.days.forEach(function (d) { mix[d] = {}; (r.staff || []).forEach(function (s) { var c = _drVal(s.employee_id, d, ((r.entries || {})[s.employee_id] || {})[d]) || '__blank'; mix[d][c] = (mix[d][c] || 0) + 1; }); });
  mixRows.forEach(function (row) {
    var tot = 0; r.days.forEach(function (d) { tot += (mix[d][row.key] || 0); });
    if (!tot) return;
    h += '<tr data-testid="dr-mix-' + row.key + '" style="background:' + row.bg + ';font-size:11.5px;color:#475569"><td style="padding:3px 6px;position:sticky;left:0;background:' + row.bg + ';font-weight:700">' + row.label + '</td>';
    r.days.forEach(function (d) { var n = mix[d][row.key] || 0; h += '<td data-testid="dr-mix-' + row.key + '-' + d + '" style="text-align:center;padding:3px;' + (n ? 'font-weight:700' : 'color:#CBD5E1') + '">' + (n || '–') + '</td>'; });
    h += '<td style="text-align:center;font-weight:800;color:#1E293B;padding:3px 6px" title="whole week">' + tot + '</td></tr>';
  });
  h += '</tbody></table></div>';
  h += '<div id="dr-validation">' + _drValidationHtml(r.validation) + '</div>';
  if (r.changes && r.changes.length) {
    h += '<div style="margin-top:12px"><b style="font-size:13px">Change requests on this roster</b>' + r.changes.map(_drChangeCard).join('') + '</div>';
  }
  h += '</div>';
  el.innerHTML = h;
}
function _drVal(eid, d, cur) { var k = eid + '|' + d; return _drDirty[k] !== undefined ? _drDirty[k] : (cur || ''); }
function _drSet(eid, d, v) {
  var cur = ((_drRoster.entries || {})[eid] || {})[d] || '';
  var before = _drVal(eid, d, cur);
  if (v === cur) delete _drDirty[eid + '|' + d]; else _drDirty[eid + '|' + d] = v;
  if (_drChangeMode) { var b = document.querySelector('[data-testid=dr-change-submit]'); if (b) b.textContent = 'Send ' + Object.keys(_drDirty).length + ' change(s) for approval'; }
  var sc = document.querySelector('[data-testid=dr-grid]'); var x = sc && sc.parentElement ? sc.parentElement.scrollLeft : 0;
  _drPaintGrid(); // live coverage footer + weekly-off flags follow the edit
  var sc2 = document.querySelector('[data-testid=dr-grid]'); if (sc2 && sc2.parentElement) sc2.parentElement.scrollLeft = x;
  if (!_drChangeMode) _drCompOffPrompt(eid, d, v, before);
}
// pt.421 — rostered on the fixed weekly off → offer a replacement off (best-covered days first)
function _drCompOffPrompt(eid, d, v, before) {
  var r = _drRoster, s = (r.staff || []).find(function (x) { return x.employee_id === eid; }); if (!s || !s.weekly_off) return;
  var DOWS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];
  if (DOWS[new Date(d + 'T00:00:00').getDay()] !== s.weekly_off || !v || v === 'OFF' || v === 'LEAVE' || (before && before !== 'OFF')) return;
  var row = (r.entries || {})[eid] || {}, blocked = _drMe.off_blocked_days || [];
  if (r.days.some(function (x) { return x !== d && _drVal(eid, x, row[x]) === 'OFF'; })) return;
  var opts = r.days.filter(function (x) { var c = _drVal(eid, x, row[x]); return x !== d && blocked.indexOf(DOWS[new Date(x + 'T00:00:00').getDay()]) < 0 && c !== 'OFF' && c !== 'LEAVE'; }).map(function (x) { var n = 0; (r.staff || []).forEach(function (st) { var c = _drVal(st.employee_id, x, ((r.entries || {})[st.employee_id] || {})[x]); if (c && c !== 'OFF' && c !== 'LEAVE') n++; }); return { date: x, n: n }; }).sort(function (a, b) { return b.n - a.n; }).slice(0, 3);
  if (!opts.length) return;
  var old = document.getElementById('dr-comp-modal'); if (old) old.remove();
  var h = '<div id="dr-comp-modal" data-testid="dr-compoff-dialog" style="position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999"><div style="background:#fff;border-radius:14px;padding:18px;width:420px;max-width:92vw;font-size:13px"><b style="font-size:15px">Replacement off for ' + (s.name || eid).split(' ')[0] + '?</b><div style="color:#475569;margin-top:6px">' + (s.name || eid) + '\'s weekly off is ' + _drNice(d).slice(0, 3) + ' and they are now on duty that day. Pick another off this week — best-covered days first:</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">';
  opts.forEach(function (o) { h += '<button class="btn btn-primary" data-testid="dr-compoff-' + o.date + '" onclick="_drSet(\'' + eid + '\',\'' + o.date + '\',\'OFF\');document.getElementById(\'dr-comp-modal\').remove()" style="padding:6px 12px;font-size:12.5px;background:#047857;border-color:#047857">' + _drNice(o.date) + ' · ' + o.n + ' on duty</button>'; });
  h += '</div><div style="text-align:right;margin-top:12px"><button class="btn btn-outline" data-testid="dr-compoff-skip" onclick="document.getElementById(\'dr-comp-modal\').remove()" style="padding:6px 12px;font-size:12.5px">No replacement off</button></div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
}
function _drMergedEntries() {
  var e = JSON.parse(JSON.stringify(_drRoster.entries || {}));
  Object.keys(_drDirty).forEach(function (k) { var p = k.split('|'); e[p[0]] = e[p[0]] || {}; if (_drDirty[k]) e[p[0]][p[1]] = _drDirty[k]; else delete e[p[0]][p[1]]; });
  return e;
}
function _drValidationHtml(v) {
  if (!v) return '';
  var h = '';
  if (v.errors && v.errors.length) h += '<div data-testid="dr-errors" style="margin-top:10px;background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:8px 10px;font-size:12px;color:#991B1B"><b>Blocked — fix before saving:</b><ul style="margin:4px 0 0 16px;padding:0">' + v.errors.map(function (x) { return '<li>' + x.msg + '</li>'; }).join('') + '</ul></div>';
  if (v.warnings && v.warnings.length) h += '<div data-testid="dr-warnings" style="margin-top:8px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;font-size:12px;color:#92400E"><b>Check:</b><ul style="margin:4px 0 0 16px;padding:0">' + v.warnings.map(function (x) { return '<li>' + x.msg + '</li>'; }).join('') + '</ul></div>';
  return h;
}
async function _drSave(silent) {
  try { var d = await _drSend('PUT', '/rosters/' + _drRoster.roster_id, { entries: _drMergedEntries() }); _drRoster.entries = _drMergedEntries(); _drDirty = {}; _drRoster.validation = d.validation; _drRoster.status = d.status; if (d.revision) { await _drOpen(_drRoster.roster_id); return true; } _drPaintGrid(); if (!silent) { var v = document.getElementById('dr-validation'); if (v) v.insertAdjacentHTML('afterbegin', '<div data-testid="dr-saved" style="margin-top:8px;color:#047857;font-weight:700;font-size:12px">Draft saved.</div>'); } return true; }
  catch (e) { if (e.data && e.data.detail && e.data.detail.validation) { _drRoster.validation = e.data.detail.validation; _drPaintGrid(); } alert(e.message); return false; }
}
async function _drDiscardRevision() { if (!confirm('Discard the edit? The published week stays as it is.')) return; try { await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/revision/discard', {}); await _drRenderList(); await _drOpen(_drRoster.roster_id); } catch (e) { alert(e.message); } }
async function _drSubmit() {
  var pub = _drRoster.status === 'published';
  if (Object.keys(_drDirty).length && !(await _drSave(true))) return;
  var extra = {};
  if (pub) { extra = await _drPickReasonType(); if (!extra) return; }
  else if (!confirm('Send this roster to the store head for approval?')) return;
  try { var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/submit', extra); alert((pub ? 'Sent — ' + d.changed_cells + ' change(s) await the Store Director or HR' : 'Sent for approval') + (d.notified && d.notified.length ? ' (notified: ' + d.notified.join(', ') + ')' : '')); await _drRenderList(); await _drOpen(_drRoster.roster_id); }
  catch (e) { if (e.data && e.data.detail && e.data.detail.validation) { _drRoster.validation = e.data.detail.validation; _drPaintGrid(); } alert(e.message); }
}
// pt.535 — a change to an approved week needs a reason type (the Store Director or HR approves)
var _DR_REASONS = [['medical', 'Medical'], ['family_emergency', 'Family emergency'], ['approved_leave', 'Approved leave'], ['swap', 'Swap'], ['store_need', 'Store need']];
function _drPickReasonType() {
  return new Promise(function (resolve) {
    var h = '<div id="dr-rt-modal" data-testid="dr-rt-modal" style="position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999"><div style="background:#fff;border-radius:14px;padding:18px;width:460px;max-width:95vw"><h3 style="margin:0 0 6px">Why is today\'s duty changing?</h3><div style="font-size:12px;color:#64748b;margin-bottom:10px">The Store Director or HR approves — whoever acts first decides. Staff keep the current duty until then.</div>';
    h += '<select id="dr-rt-type" data-testid="dr-rt-type" style="width:100%;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">— Reason type (required) —</option>' + _DR_REASONS.map(function (x) { return '<option value="' + x[0] + '">' + x[1] + '</option>'; }).join('') + '</select>';
    h += '<input id="dr-rt-note" data-testid="dr-rt-note" placeholder="Short note (optional)" style="width:100%;margin-top:8px;padding:9px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box">';
    h += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px"><button class="btn btn-outline" data-testid="dr-rt-cancel" id="dr-rt-cancel">Cancel</button><button class="btn btn-primary" data-testid="dr-rt-send" id="dr-rt-send">Send for approval</button></div></div></div>';
    document.body.insertAdjacentHTML('beforeend', h);
    var close = function (v) { var m = document.getElementById('dr-rt-modal'); if (m) m.remove(); resolve(v); };
    document.getElementById('dr-rt-cancel').onclick = function () { close(null); };
    document.getElementById('dr-rt-send').onclick = function () { var t = document.getElementById('dr-rt-type').value; if (!t) { document.getElementById('dr-rt-type').style.borderColor = '#B42318'; return; } close({ reason_type: t, reason: document.getElementById('dr-rt-note').value.trim() }); };
  });
}
async function _drApprove() { var pub = _drRoster.status === 'published'; if (!confirm(pub ? 'Approve the edit? Only the staff whose duty changed are told.' : 'Approve and publish this roster? Every staff member gets their week on WhatsApp and in the app.')) return; try { var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/approve', {}); alert((pub ? 'Edit approved (edited ' + d.edit_count + '× in total) — ' : 'Published — ') + d.staff_notified + ' staff informed.'); _drMe = await _drGet('/me' + _drQ()); await _drRenderList(); await _drOpen(_drRoster.roster_id); } catch (e) { alert(e.message); } }
// pt.420 — suggest a plan: fills the blank cells (nothing saved until "Save draft")
async function _drSuggest() {
  try {
    var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/suggest', {});
    if (!d.filled) { alert('Nothing to fill — every staff member already has a duty on every day.'); return; }
    d.cells.forEach(function (c) { _drDirty[c.employee_id + '|' + c.date] = c.code; });
    _drRoster.validation = d.validation; _drPaintGrid();
    var v = document.getElementById('dr-validation'); if (v) v.insertAdjacentHTML('afterbegin', '<div data-testid="dr-suggested" style="margin-top:8px;color:#0E7490;font-weight:700;font-size:12px">' + d.filled + ' duties suggested (fairness over ' + d.weeks_considered + ' earlier week' + (d.weeks_considered === 1 ? '' : 's') + ' + this one).' + ((d.steered || []).length ? ' <span data-testid="dr-suggest-steered">' + d.steered.map(function (x) { return (x.name || x.employee_id).split(' ')[0]; }).join(', ') + (d.steered.length === 1 ? ' is' : ' are') + ' carrying too many evenings — no evening shift suggested for them.</span>' : '') + ' Review the highlighted cells, then Save draft.</div>');
  } catch (e) { alert(e.message); }
}
async function _drReject() { var pub = _drRoster.status === 'published'; var reason = prompt(pub ? 'What should the store manager change in the edit? (the published week stays)' : 'What should the store manager change?'); if (!reason) return; try { await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/reject', { reason: reason }); _drMe = await _drGet('/me' + _drQ()); await _drRenderList(); await _drOpen(_drRoster.roster_id); } catch (e) { alert(e.message); } }
async function _drSubmitChanges() {
  var keys = Object.keys(_drDirty); if (!keys.length) { alert('Change at least one cell first.'); return; }
  var names = {}; (_drRoster.staff || []).forEach(function (s) { names[s.employee_id] = s.name; });
  var h = '<div id="dr-reason-modal" data-testid="dr-reason-modal" style="position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999"><div style="background:#fff;border-radius:14px;padding:18px;width:560px;max-width:95vw;max-height:90vh;overflow:auto"><h3 style="margin:0 0 6px">Reason for each change</h3><div style="font-size:12px;color:#64748b;margin-bottom:10px">Why can\'t the person do the planned duty? (no staff, purchase trip, health, morning prayer duty…)</div>';
  keys.forEach(function (k, i) { var p = k.split('|'); h += '<div style="margin-bottom:8px"><div style="font-size:12.5px"><b>' + (names[p[0]] || p[0]) + '</b> · ' + _drNice(p[1]) + ' → <b>' + (_drDirty[k] || 'blank') + '</b></div><input data-testid="dr-reason-' + i + '" data-key="' + k + '" class="dr-reason" placeholder="Reason (required)" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:8px;font-size:12.5px"></div>'; });
  h += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px"><button class="btn btn-outline" onclick="document.getElementById(\'dr-reason-modal\').remove()">Cancel</button><button class="btn btn-primary" data-testid="dr-reason-send" onclick="_drSendChanges()" style="background:#7C3AED;border-color:#7C3AED">Send for approval</button></div></div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
}
async function _drSendChanges() {
  var items = [], missing = false;
  document.querySelectorAll('.dr-reason').forEach(function (inp) { var p = inp.dataset.key.split('|'); if (!inp.value.trim()) { missing = true; inp.style.borderColor = '#B42318'; } items.push({ employee_id: p[0], date: p[1], to_code: _drDirty[inp.dataset.key] || '', reason: inp.value.trim() }); });
  if (missing) { alert('Every change needs a reason.'); return; }
  try { var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/changes', { items: items }); document.getElementById('dr-reason-modal').remove(); _drChangeMode = false; _drDirty = {}; alert('Change request sent (' + d.items + ' item' + (d.items === 1 ? '' : 's') + ') — Store Director first, then HR.'); await _drOpen(_drRoster.roster_id); }
  catch (e) { alert(e.message); }
}
function _drChangeCard(ch) {
  var canDir = _drMe.is_owner || (_drMe.approver_stores.indexOf(ch.branch) >= 0), canHr = _drMe.can_hr_approve;
  var act = '';
  if (ch.status === 'pending_director' && canDir) act = '<button class="btn btn-primary" data-testid="dr-ch-approve-' + ch.change_id + '" onclick="_drChangeAct(\'' + ch.change_id + '\',\'approve\')" style="padding:5px 10px;font-size:12px;background:#047857;border-color:#047857">Approve (Store Director)</button> <button class="btn btn-outline" data-testid="dr-ch-reject-' + ch.change_id + '" onclick="_drChangeAct(\'' + ch.change_id + '\',\'reject\')" style="padding:5px 10px;font-size:12px;color:#B42318;border-color:#B42318">Reject</button>';
  if (ch.status === 'pending_hr' && canHr) act = '<button class="btn btn-primary" data-testid="dr-ch-approve-' + ch.change_id + '" onclick="_drChangeAct(\'' + ch.change_id + '\',\'approve\')" style="padding:5px 10px;font-size:12px;background:#7C3AED;border-color:#7C3AED">Final approve (HR)</button> <button class="btn btn-outline" data-testid="dr-ch-reject-' + ch.change_id + '" onclick="_drChangeAct(\'' + ch.change_id + '\',\'reject\')" style="padding:5px 10px;font-size:12px;color:#B42318;border-color:#B42318">Reject</button>';
  return '<div data-testid="dr-change-' + ch.change_id + '" style="margin-top:8px;border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;font-size:12.5px"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center"><div><b>' + ch.branch + '</b> · requested by ' + (ch.requested_by_name || ch.requested_by) + ' · ' + new Date(ch.requested_at).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' ' + _drStatus(ch.status) + (ch.reject_reason ? ' <span style="color:#B42318">' + ch.reject_reason + '</span>' : '') + '</div><div>' + act + '</div></div><ul style="margin:6px 0 0 16px;padding:0">' + (ch.items || []).map(function (it) { return '<li><b>' + (it.name || it.employee_id) + '</b> ' + _drNice(it.date) + ': ' + (it.from_code || '—') + ' → <b>' + (it.to_code || '—') + '</b> — <i>' + it.reason + '</i></li>'; }).join('') + '</ul></div>';
}
async function _drChangeAct(id, act) {
  var reason = '';
  if (act === 'reject') { reason = prompt('Reason for rejecting'); if (!reason) return; }
  try { var d = await _drSend('POST', '/changes/' + id + '/' + act, { reason: reason }); if (d.status === 'approved') alert('Applied — ' + d.staff_notified + ' staff informed.'); if (_drTab === 'plan' && _drRoster) await _drOpen(_drRoster.roster_id); else renderDutyRoster(document.getElementById('content')); }
  catch (e) { alert(e.message); }
}

// ───────── pending changes tab ─────────
async function _drRenderChanges(body) {
  var d; try { d = await _drGet('/changes' + _drQ('&status=pending')); } catch (e) { body.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  body.innerHTML = '<div data-testid="dr-changes-list">' + (d.changes.length ? d.changes.map(_drChangeCard).join('') : '<div style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No change requests waiting.</div>') + '</div>';
}

// ───────── pt.420 · approvals inbox (same list as the app) ─────────
async function _drRenderApprovals(body) {
  var d; try { d = await _drGet('/inbox' + _drQ()); } catch (e) { body.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  var sec = function (title, n) { return '<div style="font-size:12px;font-weight:800;color:#64748b;letter-spacing:.5px;text-transform:uppercase;margin:16px 0 4px">' + title + ' · ' + n + '</div>'; };
  var h = '<div data-testid="dr-inbox"><div style="font-size:12px;color:#64748b">Everything waiting for <b>your</b> decision — rosters (Store Director), change requests (Director → HR / owner) and shift swaps (store manager). <span data-testid="dr-inbox-total" style="font-weight:800;color:' + (d.counts.total ? '#B45309' : '#047857') + '">' + d.counts.total + ' open</span></div>';
  if (!d.counts.total) h += '<div data-testid="dr-inbox-empty" style="margin-top:10px;padding:18px;background:#F0FDF4;border:1px dashed #86EFAC;border-radius:10px;color:#047857;font-size:13px"><i class="fas fa-check-double"></i> All caught up — nothing is waiting for you.</div>';
  if (d.rosters.length) {
    h += sec('Rosters awaiting your approval', d.rosters.length);
    d.rosters.forEach(function (r) {
      h += '<div data-testid="dr-inbox-roster-' + r.roster_id + '" style="margin-top:8px;border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;font-size:12.5px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center"><div><b>' + r.branch + '</b> · ' + _drNice(r.date_from) + ' → ' + _drNice(r.date_to) + ' · ' + r.staff_count + ' staff · planned by ' + (r.created_by_name || r.created_by) + (r.submitted_at ? ' · sent ' + new Date(r.submitted_at).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '') + '</div><div style="display:flex;gap:6px"><button class="btn btn-outline" data-testid="dr-inbox-roster-open-' + r.roster_id + '" onclick="_drStore=\'' + r.branch + '\';_drRoster={roster_id:\'' + r.roster_id + '\'};_drTab=\'plan\';renderDutyRoster(document.getElementById(\'content\'))" style="padding:5px 10px;font-size:12px">Review</button><button class="btn btn-primary" data-testid="dr-inbox-roster-approve-' + r.roster_id + '" onclick="_drInboxRoster(\'' + r.roster_id + '\',\'approve\')" style="padding:5px 10px;font-size:12px;background:#047857;border-color:#047857">Approve &amp; publish</button><button class="btn btn-outline" data-testid="dr-inbox-roster-reject-' + r.roster_id + '" onclick="_drInboxRoster(\'' + r.roster_id + '\',\'reject\')" style="padding:5px 10px;font-size:12px;color:#B42318;border-color:#B42318">Send back</button></div></div>';
    });
  }
  if (d.changes.length) h += sec('Change requests', d.changes.length) + d.changes.map(_drChangeCard).join('');
  if (d.swaps.length) h += sec('Shift swaps to decide', d.swaps.length) + d.swaps.map(_drSwapCard).join('');
  body.innerHTML = h + '</div>';
}
async function _drInboxRoster(id, act) {
  var reason = '';
  if (act === 'reject') { reason = prompt('What should the store manager change?'); if (!reason) return; }
  else if (!confirm('Approve and publish this roster? Every staff member gets their week on WhatsApp and in the app.')) return;
  try { var d = await _drSend('POST', '/rosters/' + id + '/' + act, { reason: reason }); if (act === 'approve') alert('Published — ' + d.staff_notified + ' staff informed.'); renderDutyRoster(document.getElementById('content')); } catch (e) { alert(e.message); }
}

// ───────── pt.420 · fixed weekly offs (manager / director set once, HR changes with a reason) ─────────
async function _drRenderWeeklyOff(body) {
  var stores = _drMe.stores; if (!_drStore || stores.indexOf(_drStore) < 0) _drStore = stores[0] || '';
  var month = window._drWoMonth || new Date().toISOString().slice(0, 7);
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select data-testid="dr-wo-store" onchange="_drStore=this.value;_drRenderWeeklyOff(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  h += '<span style="margin-left:auto"></span><label style="font-size:12px;color:#555">Report month</label><input type="month" data-testid="dr-wo-month" value="' + month + '" onchange="window._drWoMonth=this.value;_drRenderWeeklyOff(document.getElementById(\'dr-body\'))" style="padding:7px;border:1px solid #ddd;border-radius:8px">';
  if (_drMe.view_all) h += '<button class="btn btn-outline" data-testid="dr-wo-digest-preview" onclick="_drWoDigest(true)" title="Monthly digest goes to HR approvers + owner (all stores) and each store manager (own store) on the 1st at 09:00 UAE" style="padding:7px 12px;font-size:12.5px"><i class="fab fa-whatsapp" style="color:#25D366;margin-right:4px"></i>Preview digest</button><button class="btn btn-outline" data-testid="dr-wo-digest-send" onclick="_drWoDigest(false)" style="padding:7px 12px;font-size:12.5px;color:#047857;border-color:#047857">Send digest now</button><button class="btn btn-outline" data-testid="dr-wo-nudge-preview" onclick="_drWoNudge(true)" title="Monday 11:00 nudge to the store managers: replacement offs still open after 2 published weeks (Store Director copied after 4)" style="padding:6px 10px;font-size:12px;color:#B91C1C;border-color:#FCA5A5">Preview Monday nudge</button>';
  h += '</div><div id="dr-wo-digest"></div>';
  var d, rep; try { d = await _drGet('/weekly-off' + _drQ('&branch=' + encodeURIComponent(_drStore))); rep = await _drGet('/weekly-off/report' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&month=' + month)); } catch (e) { body.innerHTML = h + '<div style="color:#B42318">' + e.message + '</div>'; return; }
  var cap = function (x) { return x ? x.charAt(0).toUpperCase() + x.slice(1) : ''; };
  h += '<div style="font-size:12px;color:#64748b;margin-bottom:8px">Each employee has <b>one fixed weekly off</b>. The store manager or Store Director sets it once; after that <b>only HR / owner can change it</b> (a reason is kept in the history). New rosters start with the OFF already placed; the manager may still put the person on duty that week — it is flagged and counted in the report below. <span data-testid="dr-wo-unset" style="font-weight:800;color:' + (d.unset ? '#B45309' : '#047857') + '">' + d.unset + ' without a weekly off</span>' + (d.can.change && d.staff.length - d.unset > 0 ? ' · <button class="btn btn-outline" data-testid="dr-wo-clear-store" onclick="_drWoClearStore()" style="padding:2px 10px;font-size:11.5px;color:#B42318;border-color:#FCA5A5"><i class="fas fa-trash" style="margin-right:4px"></i>Clear all weekly offs of ' + _drStore + '</button>' : '') + (_drMe.view_all ? ' · <button class="btn btn-outline" data-testid="dr-wo-nudge-now" onclick="_drWoNudgeNow()" style="padding:2px 10px;font-size:11.5px"><i class="fas fa-bell" style="margin-right:4px"></i>Remind store managers now</button> <span style="font-size:11px">(automatic every Monday 10:00 until everyone has one)</span>' : '') + '</div>';
  // pt.421 — drag board: drop a name into a day (HTML5 drag & drop; locked names only move for HR)
  var canMove = function (s) { return s.weekly_off ? d.can.change : d.can.set; };
  window._drWoCan = d.can; window._drWoNames = {}; d.staff.forEach(function (s) { window._drWoNames[s.employee_id] = { name: s.name, set_by: s.weekly_off_set_by, dow: s.weekly_off }; });
  var chipHtml = function (s) { var locked = s.weekly_off && !d.can.change; return '<span draggable="true" data-testid="dr-board-chip-' + s.employee_id + '" data-eid="' + s.employee_id + '" data-prev="' + (s.weekly_off || '') + '" ondragstart="event.dataTransfer.setData(\'text/plain\',\'' + s.employee_id + '|' + (s.weekly_off || '') + '\');window._drWoDragging={eid:\'' + s.employee_id + '\',prev:\'' + (s.weekly_off || '') + '\'}" ondragend="window._drWoDragging=null;_drWoPreview(null)" title="' + (s.name || '') + (locked ? ' · only HR can change' : '') + '" style="display:inline-flex;align-items:center;gap:4px;padding:4px 9px;border-radius:999px;border:1px solid #E2E8F0;background:' + (locked ? '#F8FAFC' : '#F1F5F9') + ';font-size:11.5px;font-weight:700;cursor:' + (canMove(s) ? 'grab' : 'not-allowed') + ';max-width:100%"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + (s.name || s.employee_id).replace(/\(TEST\)/i, '').trim().split(/\s+/).slice(0, 2).join(' ') + '</span>' + (locked ? '<i class="fas fa-lock" style="font-size:9px;color:#94A3B8"></i>' : '') + '</span>'; };
  var colHtml = function (key, title, list) { return '<div data-testid="dr-board-col-' + key + '" ondragover="event.preventDefault();this.style.borderColor=\'#6366F1\';_drWoPreview(\'' + key + '\')" ondragleave="this.style.borderColor=\'#E2E8F0\';_drWoPreview(null)" ondrop="event.preventDefault();this.style.borderColor=\'#E2E8F0\';_drWoPreview(null);_drWoDrop(event,\'' + key + '\')" style="flex:1;min-width:120px;min-height:120px;background:#fff;border:1.5px dashed #E2E8F0;border-radius:12px;padding:8px"><div style="font-size:11px;font-weight:800;color:#64748b;text-transform:uppercase;letter-spacing:.4px;margin-bottom:6px">' + title + ' · ' + list.length + '</div><div style="display:flex;flex-wrap:wrap;gap:5px">' + list.map(chipHtml).join('') + '</div></div>'; };
  h += '<div data-testid="dr-board" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">' + colHtml('pool', 'Not set', d.staff.filter(function (s) { return !s.weekly_off; })) + d.allowed_days.map(function (x) { return colHtml(x, cap(x), d.staff.filter(function (s) { return s.weekly_off === x; })); }).join('') + '</div>';
  window._drWoData = d;
  h += '<div id="dr-board-strip-wrap">' + _drWoStrip(d) + '</div><div style="height:8px"></div>';
  h += '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:12px;overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="dr-wo-table"><thead><tr style="color:#64748b"><th style="text-align:left;padding:6px">Staff</th><th style="text-align:left;padding:6px">Weekly off</th><th style="text-align:left;padding:6px">Set by</th><th style="text-align:left;padding:6px">History</th></tr></thead><tbody>';
  d.staff.forEach(function (s) {
    var locked = s.weekly_off && !d.can.change, canEdit = s.weekly_off ? d.can.change : d.can.set;
    var sel = '<select data-testid="dr-wo-sel-' + s.employee_id + '" ' + (canEdit ? '' : 'disabled ') + 'onchange="_drWoSet(\'' + s.employee_id + '\',this.value,\'' + (s.weekly_off || '') + '\',this)" style="padding:5px 8px;border:1px solid #ddd;border-radius:8px;min-width:110px' + (locked ? ';background:#F8FAFC;color:#475569' : '') + '"><option value=""' + (!s.weekly_off ? ' selected' : '') + '>— not set —</option>' + d.allowed_days.map(function (x) { return '<option value="' + x + '"' + (s.weekly_off === x ? ' selected' : '') + '>' + cap(x) + '</option>'; }).join('') + '</select>' + (locked ? ' <i class="fas fa-lock" title="Only HR can change it" style="color:#94A3B8"></i>' : '');
    var hist = (s.weekly_off_history || []).slice().reverse().map(function (x) { return (x.previous ? cap(x.previous) + ' → ' : '') + cap(x.dow || 'cleared') + ' · ' + (x.name || x.by) + ' · ' + new Date(x.at).toLocaleDateString('en-GB') + (x.reason ? ' — <i>' + x.reason + '</i>' : ''); }).join('<br>');
    h += '<tr data-testid="dr-wo-row-' + s.employee_id + '" style="border-top:1px solid #F1F5F9"><td style="padding:6px"><b>' + (s.name || s.employee_id) + '</b><div style="font-size:10.5px;color:#64748b">' + (s.designation || '') + '</div></td><td style="padding:6px">' + sel + (s.weekly_off && d.can.change ? ' <button class="btn btn-outline" data-testid="dr-wo-clear-' + s.employee_id + '" title="Clear this weekly off" onclick="_drWoClear(\'' + s.employee_id + '\',\'' + (s.name || '').replace(/'/g, '') + '\')" style="padding:2px 7px;font-size:10.5px;color:#B42318;border-color:#FCA5A5"><i class="fas fa-trash"></i></button>' : '') + '</td><td style="padding:6px;color:#475569">' + (s.weekly_off_set_by || '—') + (s.weekly_off_set_at ? '<div style="font-size:10.5px;color:#94A3B8">' + new Date(s.weekly_off_set_at).toLocaleDateString('en-GB') + '</div>' : '') + '</td><td style="padding:6px;font-size:11px;color:#64748b">' + (hist || '—') + '</td></tr>';
  });
  h += '</tbody></table></div>';
  // report (pt.422: owed vs given ledger — an extra OFF in a later published week settles the oldest owed off; HR may close one by hand)
  var tot = rep.totals;
  h += '<div style="margin-top:16px"><b style="font-size:13px">Weekly-off report · ' + month + '</b> <span style="font-size:12px;color:#64748b">' + rep.rosters + ' published roster(s) · <span data-testid="dr-wo-rep-total">' + tot.worked_on_weekly_off + '</span> weekly off(s) worked, ' + tot.missed + ' without another off that week</span>';
  h += '<div data-testid="dr-wo-owed-summary" style="display:flex;gap:10px;flex-wrap:wrap;margin:8px 0"><span style="background:' + (tot.owed_open ? '#FEF2F2' : '#F0FDF4') + ';border-radius:999px;padding:4px 12px;font-size:12px;font-weight:800;color:' + (tot.owed_open ? '#B91C1C' : '#047857') + '"><span data-testid="dr-wo-owed-open">' + (tot.owed_open || 0) + '</span> replacement off(s) still owed</span><span style="background:#F0FDF4;border-radius:999px;padding:4px 12px;font-size:12px;font-weight:800;color:#047857"><span data-testid="dr-wo-owed-given">' + (tot.given_later || 0) + '</span> given in a later week</span><span style="background:#F8FAFC;border-radius:999px;padding:4px 12px;font-size:12px;font-weight:800;color:#64748b"><span data-testid="dr-wo-owed-closed">' + (tot.closed_by_hr || 0) + '</span> closed by HR</span><span style="font-size:11.5px;color:#94A3B8;align-self:center">balance carries across months · any extra OFF in a later published week settles the oldest owed day · reopening a closed item re-runs that settlement</span></div>';
  h += '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:12px;overflow:auto;margin-top:6px"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="dr-wo-report"><thead><tr style="color:#64748b"><th style="text-align:left;padding:6px">Staff</th><th style="padding:6px">Weekly off</th><th style="padding:6px">Weeks rostered</th><th style="padding:6px" title="Rostered on a shift on the fixed weekly-off day">Worked on weekly off</th><th style="padding:6px" title="Another OFF / leave was given in the SAME week">Comp. off same week</th><th style="padding:6px" title="Weekly off worked and no other off in the SAME week — may have been settled later (see Owed)">Missed that week</th><th style="padding:6px" title="Replacement offs still owed (all months) — settled by any extra OFF in a later published week, oldest first">Owed</th><th style="padding:6px">Weeks with no off at all</th><th style="text-align:left;padding:6px">Replacement offs</th></tr></thead><tbody>';
  var ledgerHtml = function (x) {
    if (!x.ledger || !x.ledger.length) return (x.dates || []).map(_drNice).join(', ') || '—';
    return x.ledger.map(function (l) {
      var txt = 'worked ' + _drNice(l.owed_date) + ' → ' + (l.status === 'open' ? '<b style="color:#B91C1C">still owed' + (l.weeks_since ? ' · ' + l.weeks_since + ' wk' : '') + '</b>' + (l.overdue ? ' <span data-testid="dr-wo-overdue-' + x.employee_id + '-' + l.owed_date + '" style="background:#FEF2F2;color:#B91C1C;border-radius:999px;padding:0 6px;font-weight:800">overdue' + (l.escalate ? ' · director copied' : '') + '</span>' : '') : l.status === 'given' ? '<span style="color:#047857">off given ' + _drNice(l.given_date) + (l.same_week ? ' (same week)' : '') + '</span>' : '<span style="color:#64748b">closed by ' + ((l.closed || {}).name || 'HR') + ((l.closed || {}).reason ? ' — <i>' + l.closed.reason + '</i>' : '') + '</span>');
      var btn = '';
      if (d.can.change && l.status === 'open') btn = ' <button class="btn btn-outline" data-testid="dr-wo-close-' + x.employee_id + '-' + l.owed_date + '" onclick="_drWoClose(\'' + x.employee_id + '\',\'' + l.owed_date + '\',\'' + (x.name || '').replace(/'/g, '') + '\')" style="padding:1px 8px;font-size:10.5px;color:#B91C1C;border-color:#FCA5A5">Close</button>';
      if (d.can.change && l.status === 'closed') btn = ' <button class="btn btn-outline" data-testid="dr-wo-reopen-' + x.employee_id + '-' + l.owed_date + '" onclick="_drWoReopen(\'' + x.employee_id + '\',\'' + l.owed_date + '\')" style="padding:1px 8px;font-size:10.5px;color:#64748b">Reopen</button>';
      return '<div data-testid="dr-wo-ledger-' + x.employee_id + '-' + l.owed_date + '" style="white-space:nowrap">' + txt + btn + '</div>';
    }).join('');
  };
  rep.rows.forEach(function (x) { h += '<tr data-testid="dr-wo-rep-' + x.employee_id + '" style="border-top:1px solid #F1F5F9;' + (x.missed || x.owed_open ? 'background:#FFFBEB' : '') + '"><td style="padding:6px"><b>' + (x.name || x.employee_id) + '</b></td><td style="padding:6px;text-align:center">' + (cap(x.weekly_off) || '<span style="color:#B45309">not set</span>') + '</td><td style="padding:6px;text-align:center">' + x.weeks + '</td><td style="padding:6px;text-align:center;font-weight:800;color:' + (x.worked_on_weekly_off ? '#B45309' : '#047857') + '">' + x.worked_on_weekly_off + '</td><td style="padding:6px;text-align:center">' + x.comp_off_given + '</td><td style="padding:6px;text-align:center;font-weight:800;color:' + (x.missed ? '#B42318' : '#047857') + '">' + x.missed + '</td><td style="padding:6px;text-align:center;font-weight:800;color:' + (x.owed_open ? '#B91C1C' : '#047857') + '" data-testid="dr-wo-owed-' + x.employee_id + '">' + (x.owed_open || 0) + '</td><td style="padding:6px;text-align:center">' + x.no_off_weeks + '</td><td style="padding:6px;font-size:11px;color:#64748b">' + ledgerHtml(x) + '</td></tr>'; });
  body.innerHTML = h + '</tbody></table></div></div>';
}
// pt.444 — HR / owner: clear weekly offs (copies kept in the trash)
async function _drWoClear(staffId, name) { if (!confirm('Clear ' + name + '\'s fixed weekly off?')) return; try { await _drSend('DELETE', '/weekly-off/' + staffId + _drQ()); await _drRenderWeeklyOff(document.getElementById('dr-body')); } catch (e) { alert(e.message); } }
async function _drWoClearStore() { if (!confirm('Clear EVERY fixed weekly off of ' + _drStore + '? The store manager will set them again.')) return; try { var d = await _drSend('POST', '/weekly-off/clear', { branch: _drStore }); alert(d.cleared + ' weekly off(s) cleared.'); await _drRenderWeeklyOff(document.getElementById('dr-body')); } catch (e) { alert(e.message); } }
// pt.422 — 7-day strip under the board: who is left on the floor each weekday once the weekly offs are placed
function _drWoStrip(d, preview) {
  var W = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'], total = d.staff.length, off = {};
  d.staff.forEach(function (s) { var wo = (preview && preview.eid === s.employee_id) ? (preview.col === 'pool' ? '' : preview.col) : s.weekly_off; if (wo) off[wo] = (off[wo] || 0) + 1; });
  var avail = {}, max = 0; W.forEach(function (x) { avail[x] = total - (off[x] || 0); if (avail[x] > max) max = avail[x]; });
  var minHc = d.min_headcount || 0, share = d.thin_share || 0.6, thin = [];
  var info = {}; W.forEach(function (x) { var on = avail[x], uMin = minHc > 0 && on < minHc, uShare = max > 0 && on < Math.ceil(max * share) && on < max; info[x] = { on: on, thin: total > 0 && (uMin || uShare), why: uMin ? 'under the store minimum of ' + minHc : uShare ? 'under ' + Math.round(share * 100) + '% of the fullest day (' + max + ')' : '' }; if (info[x].thin) thin.push(x); });
  if (!total) return '';
  var cap = function (x) { return x.charAt(0).toUpperCase() + x.slice(1); };
  var bars = W.map(function (x) { var i = info[x], hgt = max ? Math.max(4, Math.round(i.on / max * 34)) : 4; return '<div data-testid="dr-board-strip-' + x + '" style="flex:1;text-align:center"><div style="font-size:10px;font-weight:800;color:' + (i.thin ? '#B45309' : '#475569') + '">' + i.on + '</div><div style="height:' + hgt + 'px;margin:2px auto 0;width:60%;border-radius:3px;background:' + (i.thin ? '#F59E0B' : (off[x] ? '#64748B' : '#CBD5E1')) + '"></div><div style="font-size:9.5px;font-weight:' + (i.thin ? '800' : '700') + ';color:' + (i.thin ? '#B45309' : '#94A3B8') + ';margin-top:2px">' + cap(x) + '</div></div>'; }).join('');
  var mins = Math.min.apply(null, W.map(function (x) { return info[x].on; }));
  var sum = thin.length ? cap(thin[0]) + (thin.length > 1 ? ' +' + (thin.length - 1) : '') + ' thin: ' + info[thin[0]].on + ' of ' + total + ' on the floor — ' + info[thin[0]].why : 'On the floor each day: ' + (mins === max ? max : mins + '–' + max) + ' of ' + total + ' · no thin day';
  var lbl = '';
  if (preview) { var was = _drWoStrip._thin || [], newly = thin.filter(function (x) { return was.indexOf(x) < 0; }); lbl = '<div data-testid="dr-board-strip-preview" style="font-size:11px;font-weight:800;color:' + (newly.length ? '#B45309' : '#6366F1') + ';margin-bottom:6px">If ' + preview.name + ' goes to ' + (preview.col === 'pool' ? 'Not set' : cap(preview.col)) + (newly.length ? ' → ' + newly.map(cap).join(', ') + ' turns thin' : (thin.length ? '' : ' → still no thin day')) + '</div>'; }
  else _drWoStrip._thin = thin;
  return '<div data-testid="dr-board-strip" style="background:#fff;border:1px ' + (preview ? 'dashed #6366F1' : 'solid #E2E8F0') + ';border-radius:12px;padding:10px 12px;max-width:520px">' + lbl + '<div style="display:flex;align-items:flex-end;gap:4px">' + bars + '</div><div data-testid="dr-board-strip-summary" style="font-size:11px;color:#475569;margin-top:6px">' + sum + '</div></div>';
}
// pt.423 — live strip preview while a chip hovers a column
function _drWoPreview(col) {
  var wrap = document.getElementById('dr-board-strip-wrap'), d = window._drWoData, drag = window._drWoDragging;
  if (!wrap || !d) return;
  if (!col || !drag || (drag.prev || 'pool') === col) { wrap.innerHTML = _drWoStrip(d); return; }
  var who = (window._drWoNames || {})[drag.eid] || {};
  wrap.innerHTML = _drWoStrip(d, { eid: drag.eid, col: col, name: ((who.name || drag.eid).replace(/\(TEST\)/i, '').trim().split(/\s+/)[0]) });
}
async function _drWoNudge(dry) {
  var box = document.getElementById('dr-wo-digest'); if (box) box.innerHTML = '<div style="color:#64748b;font-size:12px">Working…</div>';
  try {
    var d = await _drSend('POST', '/weekly-off/owed-nudge', { dry_run: !!dry });
    var stores = Object.keys(d.stores || {});
    var body = stores.length ? stores.map(function (b) { var x = d.stores[b]; return '<div style="margin-top:6px"><b>' + b + '</b> · ' + x.overdue + ' overdue' + (x.escalate ? ' · ' + x.escalate + ' copied to the Store Director' : '') + ' → ' + ((d.sent || {})[b] || []).join(', ') + '<pre style="white-space:pre-wrap;font:12px/1.45 inherit;background:#F8FAFC;border-radius:8px;padding:8px;margin:4px 0 0">' + x.text.replace(/</g, '&lt;') + (x.director_text ? '\n\n— to the Store Director —\n' + x.director_text.replace(/</g, '&lt;') : '') + '</pre></div>'; }).join('') : '<div style="color:#047857;font-weight:700">Nothing overdue — no nudge would go out.</div>';
    if (box) box.innerHTML = '<div data-testid="dr-wo-nudge-box" style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:12px;margin-top:8px;font-size:12.5px"><div style="font-weight:800;color:#B91C1C">Monday nudge · ' + (d.dry_run ? 'preview as of ' + d.date + ' (nothing sent' + (d.next_monday ? ' — next real send Mon ' + d.next_monday : '') + ')' : 'sent ' + d.date) + '</div>' + body + '</div>';
  } catch (e) { if (box) box.innerHTML = '<div style="color:#B42318;font-size:12px">' + e.message + '</div>'; }
}
async function _drWoClose(staffId, owedDate, name) {
  var reason = prompt('Close ' + name + '\'s owed replacement off for ' + _drNice(owedDate) + ' by hand (paid out, waived…)? Reason — required, shown in the report:');
  if (!reason) return;
  try { await _drSend('POST', '/weekly-off/comp-off/close', { staff_id: staffId, owed_date: owedDate, reason: reason }); _drRenderWeeklyOff(document.getElementById('dr-body')); }
  catch (e) { alert(e.message); }
}
async function _drWoReopen(staffId, owedDate) {
  try { await _drSend('POST', '/weekly-off/comp-off/reopen', { staff_id: staffId, owed_date: owedDate }); _drRenderWeeklyOff(document.getElementById('dr-body')); }
  catch (e) { alert(e.message); }
}
async function _drWoSet(staffId, dow, prev, sel) {
  var reason = '';
  if (prev) { reason = prompt(dow ? 'Reason for changing this weekly off (kept in the history)' : 'Reason for clearing this weekly off (kept in the history)'); if (!reason) { if (sel) sel.value = prev; return; } }
  try { var d = await _drSend('POST', '/weekly-off', { staff_id: staffId, dow: dow || null, reason: reason }); if (d.drafts_updated) alert('Saved — ' + d.drafts_updated + ' draft roster(s) updated with the new weekly off.'); _drRenderWeeklyOff(document.getElementById('dr-body')); }
  catch (e) { alert(e.message); if (sel) sel.value = prev; }
}
function _drWoDrop(ev, key) {
  var raw = (ev.dataTransfer && ev.dataTransfer.getData('text/plain')) || ''; if (!raw) return;
  var parts = raw.split('|'), eid = parts[0], prev = parts[1] || '';
  var dow = key === 'pool' ? '' : key;
  if (dow === prev) return;
  var can = window._drWoCan || {}, who = (window._drWoNames || {})[eid] || {};
  if (prev && !can.change) { alert((who.name || eid) + '\'s weekly off is already set to ' + prev.charAt(0).toUpperCase() + prev.slice(1) + (who.set_by ? ' by ' + who.set_by : '') + ' — only HR can change it.'); return; }
  if (!prev && !can.set) { alert('Only the store manager, Store Director or HR can set weekly offs.'); return; }
  _drWoSet(eid, dow, prev, null);
}
// pt.421 — monthly weekly-off digest (WhatsApp + in-app): preview (dry run) or send now — defaults to LAST month like the scheduler
async function _drWoDigest(dry) {
  var pm = new Date(); pm.setDate(1); pm.setMonth(pm.getMonth() - 1);
  var month = window._drWoMonth || (pm.getFullYear() + '-' + String(pm.getMonth() + 1).padStart(2, '0'));
  if (!dry && !confirm('Send the weekly-off digest for ' + month + ' now to HR, the owner and every store manager?')) return;
  var el = document.getElementById('dr-wo-digest'); if (el) el.innerHTML = '<div style="color:#999;font-size:12px">Working…</div>';
  try {
    var d = await _drSend('POST', '/weekly-off/digest', { month: month, dry_run: !!dry });
    var who = Object.keys(d.sent || {}).map(function (k) { return k + ' (' + d.sent[k] + ')'; }).join(', ');
    if (el) el.innerHTML = '<div data-testid="dr-wo-digest-text" style="background:' + (dry ? '#F8FAFC' : '#F0FDF4') + ';border:1px solid ' + (dry ? '#E2E8F0' : '#86EFAC') + ';border-radius:10px;padding:10px 12px;font-size:12px;margin-bottom:10px;white-space:pre-wrap"><b>' + (dry ? 'Preview' : 'Sent') + ' · Weekly-off digest · ' + month + '</b>\n' + d.text + '\n<span style="color:#64748b">Recipients: ' + (who || 'none') + '</span></div>';
  } catch (e) { if (el) el.innerHTML = '<div style="color:#B42318;font-size:12px">' + e.message + '</div>'; }
}

// ───────── pt.422 · fairness leaderboard (who carries the evenings) ─────────
async function _drRenderFairness(body) {
  var stores = _drMe.stores; if (!_drStore || stores.indexOf(_drStore) < 0) _drStore = stores[0] || '';
  var period = window._drFairPeriod || '4w';
  var P = [['4w', 'Last 4 weeks + draft'], ['month', 'This month'], ['8w', 'Last 8 weeks']];
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select data-testid="dr-fair-store" onchange="_drStore=this.value;_drRenderFairness(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  h += '<div style="display:flex;gap:6px">' + P.map(function (p) { return '<button class="btn ' + (period === p[0] ? 'btn-primary' : 'btn-outline') + '" data-testid="dr-fair-period-' + p[0] + '" onclick="window._drFairPeriod=\'' + p[0] + '\';_drRenderFairness(document.getElementById(\'dr-body\'))" style="padding:6px 12px;font-size:12.5px">' + p[1] + '</button>'; }).join('') + '</div></div>';
  var d; try { d = await _drGet('/fairness' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&period=' + period)); } catch (e) { body.innerHTML = h + '<div style="color:#B42318">' + e.message + '</div>'; return; }
  var pct = function (x) { return Math.round(x * 100) + '%'; }, pts = function (x) { return (x > 0 ? '+' : '') + Math.round(x * 100); };
  h += '<div data-testid="dr-fair-summary" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px;font-size:12.5px;color:#475569">' + (d.rosters.length ? d.rosters.length + ' roster(s)' + (d.includes_draft ? ' incl. the current draft' : '') : 'No roster in this period yet') + ' · store evening share <b data-testid="dr-fair-avg">' + pct(d.avg.evening) + '</b> · <span style="color:' + (d.flagged ? '#B91C1C' : '#047857') + ';font-weight:800"><span data-testid="dr-fair-flagged">' + d.flagged + '</span> too many evenings (' + Math.round(d.high_from * 100) + '+ pts)</span> · <span style="color:' + (d.above ? '#B45309' : '#047857') + ';font-weight:800"><span data-testid="dr-fair-above">' + d.above + '</span> above average</span></div>';
  h += '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:12px;overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="dr-fair-table"><thead><tr style="color:#64748b"><th style="padding:6px">#</th><th style="text-align:left;padding:6px">Staff</th><th style="padding:6px">Duties</th><th style="padding:6px">Evening</th><th style="padding:6px">Morning</th><th style="padding:6px">Full day</th><th style="padding:6px">Off</th><th style="text-align:left;padding:6px;min-width:220px">Evening share vs store</th></tr></thead><tbody>';
  var rank = 0;
  d.rows.forEach(function (x) {
    if (!x.duty_days) return; rank += 1;
    var col = x.flag === 'high' ? '#DC2626' : x.flag === 'above' ? '#F59E0B' : '#2563EB';
    var tag = x.flag === 'high' ? '<b style="color:#B91C1C">' + pts(x.evening_diff) + ' pts · too many evenings</b>' : x.flag === 'above' ? '<b style="color:#B45309">' + pts(x.evening_diff) + ' pts above avg</b>' : '<span style="color:#64748b">' + (x.evening_diff < -0.005 ? pts(x.evening_diff) + ' pts' : 'on average') + '</span>';
    h += '<tr data-testid="dr-fair-row-' + x.employee_id + '" style="border-top:1px solid #F1F5F9;' + (x.flag === 'high' ? 'background:#FEF2F2' : x.flag === 'above' ? 'background:#FFFBEB' : '') + '"><td style="padding:6px;text-align:center;color:#94A3B8;font-weight:800">' + rank + '</td><td style="padding:6px"><b>' + (x.name || x.employee_id) + '</b><div style="font-size:10.5px;color:#64748b">' + (x.designation || '') + '</div></td><td style="padding:6px;text-align:center">' + x.duty_days + '</td><td style="padding:6px;text-align:center;font-weight:800">' + x.evening + '</td><td style="padding:6px;text-align:center">' + x.morning + '</td><td style="padding:6px;text-align:center">' + x.full + '</td><td style="padding:6px;text-align:center">' + x.off + (x.leave ? ' +' + x.leave + 'L' : '') + '</td>';
    h += '<td style="padding:6px"><div style="display:flex;align-items:center;gap:8px"><div style="position:relative;flex:1;height:8px;border-radius:4px;background:#F1F5F9"><div style="height:8px;border-radius:4px;width:' + Math.round(x.evening_share * 100) + '%;background:' + col + '"></div><div style="position:absolute;top:-3px;left:' + Math.round(d.avg.evening * 100) + '%;width:2px;height:14px;background:#1E293B;border-radius:1px"></div></div><b data-testid="dr-fair-share-' + x.employee_id + '" style="min-width:36px;text-align:right">' + pct(x.evening_share) + '</b></div><div data-testid="dr-fair-flag-' + x.employee_id + '" style="font-size:11px;margin-top:2px">' + tag + '</div></td></tr>';
  });
  if (!rank) h += '<tr><td colspan="8" style="padding:12px;color:#64748b;text-align:center">Nobody has a duty in this period yet.</td></tr>';
  h += '</tbody></table><div style="font-size:11px;color:#94A3B8;margin-top:8px">Evening = shifts starting 13:00 or later (' + d.shifts.filter(function (s) { return s.kind === 'evening'; }).map(function (s) { return s.name; }).join(', ') + '). Bar = share of the person\'s duties · line = store average. Red from ' + Math.round(d.high_from * 100) + ' points above the average, amber for anyone above it. "Suggest a plan" on the draft evens it out.</div></div>';
  body.innerHTML = h;
}

// ───────── history tab ─────────
async function _drRenderHistory(body) {
  var weeks = window._drHistWeeks || 8;
  var h = '<div style="display:flex;gap:10px;align-items:center;margin-bottom:10px;flex-wrap:wrap"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select id="dr-hist-store" data-testid="dr-hist-store" onchange="_drStore=this.value;_drRenderHistory(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px"><option value="">All my stores</option>' + _drMe.stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  h += '<select data-testid="dr-hist-weeks" onchange="window._drHistWeeks=parseInt(this.value,10);_drRenderHistory(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + [4, 8, 12, 26].map(function (w) { return '<option value="' + w + '"' + (w === weeks ? ' selected' : '') + '>last ' + w + ' weeks</option>'; }).join('') + '</select></div>';
  var d; try { d = await _drGet('/history' + _drQ('&weeks=' + weeks + (_drStore ? '&branch=' + encodeURIComponent(_drStore) : ''))); } catch (e) { body.innerHTML = h + '<div style="color:#B42318">' + e.message + '</div>'; return; }
  if (!d.staff.length) { body.innerHTML = h + '<div data-testid="dr-hist-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No approved duty changes since ' + _drNice(d.since) + '.</div>'; return; }
  h += '<table data-testid="dr-hist-table" style="width:100%;border-collapse:collapse;font-size:12.5px;background:#fff;border:1px solid #E2E8F0;border-radius:10px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:8px">Staff</th><th style="text-align:left;padding:8px">Store</th><th style="text-align:right;padding:8px">Changes</th><th style="text-align:left;padding:8px">Recent reasons</th></tr></thead><tbody>';
  d.staff.forEach(function (p) { h += '<tr style="border-top:1px solid #F1F5F9"><td style="padding:8px"><b>' + (p.name || p.employee_id) + '</b></td><td style="padding:8px">' + p.branch + '</td><td style="padding:8px;text-align:right;font-weight:800;color:' + (p.changes >= 3 ? '#B42318' : '#334155') + '">' + p.changes + '</td><td style="padding:8px;color:#475569">' + p.reasons.join('<br>') + '</td></tr>'; });
  body.innerHTML = h + '</tbody></table>';
}

// ───────── settings tab (owner / HR) ─────────
async function _drRenderSettings(body) {
  var s; try { s = await _drGet('/settings' + _drQ()); } catch (e) { body.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  window._drSettings = s;
  var stores = _drMe.stores.slice(); Object.keys(s.store_roles || {}).forEach(function (b) { if (stores.indexOf(b) < 0) stores.push(b); });
  var cand = s.candidates || [];
  function pick(id, selected, branch) { var opts = cand.filter(function (c) { return !branch || c.branch === branch || c.branch === 'HO' || selected.indexOf(c.employee_id) >= 0; }); return '<select multiple data-testid="' + id + '" id="' + id + '" style="width:100%;min-height:74px;padding:4px;border:1px solid #ddd;border-radius:8px;font-size:12px">' + opts.map(function (c) { return '<option value="' + c.employee_id + '"' + (selected.indexOf(c.employee_id) >= 0 ? ' selected' : '') + '>' + c.name + ' (' + c.employee_id + ') · ' + (c.designation || '') + '</option>'; }).join('') + '</select>'; }
  var h = '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:14px" data-testid="dr-settings"><div style="font-size:12px;color:#64748b;margin-bottom:10px"><b>Who plans</b>: the store\'s manager (Deputy / Assistant Manager, Manager — automatic), HR and the owner (007). <b>Who approves</b>: the store\'s Store Director (automatic), HR and the owner. After publishing, the manager edits the week and <b>resends it to the store head</b> — one approval, no HR step; the roster shows how many times it was edited.<br><span data-testid="dr-settings-pa-hint">Use the lists below only to name <b>extra</b> planners / approvers for a store (e.g. an acting manager). Anyone given <b>Portal Access → Duty Roster</b> can also plan for their portal branches.</span></div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:6px">Store</th><th style="text-align:left;padding:6px">Extra planners (store manager is automatic)</th><th style="text-align:left;padding:6px">Extra approvers (Store Director is automatic)</th><th style="text-align:left;padding:6px" title="Days with fewer staff on duty are flagged as thin">Min on duty / day</th></tr></thead><tbody>';
  stores.forEach(function (b) { var r = (s.store_roles || {})[b] || { makers: [], approvers: [] }; h += '<tr data-testid="dr-set-row-' + b + '" style="border-top:1px solid #F1F5F9"><td style="padding:6px;font-weight:800;vertical-align:top">' + b + '</td><td style="padding:6px">' + pick('dr-mk-' + b, r.makers || [], b) + '</td><td style="padding:6px">' + pick('dr-ap-' + b, r.approvers || [], b) + '</td><td style="padding:6px;vertical-align:top"><input type="number" min="0" max="99" id="dr-minhc-' + b + '" data-testid="dr-minhc-' + b + '" value="' + ((s.min_headcount || {})[b] || '') + '" placeholder="—" style="width:54px;padding:4px"></td></tr>'; });
  h += '</tbody></table><div style="font-size:11px;color:#64748b;margin-top:4px">A day is flagged <b>thin</b> when fewer than 60% of the roster\'s busiest day are on duty, or fewer than the store minimum above.</div>';
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px"><div><label style="font-size:12px;font-weight:700;color:#555">HR (plans and approves for every store, together with 007)</label>' + pick('dr-hr', s.hr_approvers || [], '') + '</div>';
  h += '<div><label style="font-size:12px;font-weight:700;color:#555">Weekly off NOT allowed on</label><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px">' + ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map(function (d) { return '<label style="font-size:12px;display:flex;gap:4px;align-items:center"><input type="checkbox" class="dr-blk" value="' + d + '" data-testid="dr-blk-' + d + '"' + ((s.off_blocked_days || []).indexOf(d) >= 0 ? ' checked' : '') + '>' + d.toUpperCase() + '</label>'; }).join('') + '</div>';
  h += '<div style="margin-top:10px;display:flex;gap:12px;flex-wrap:wrap;font-size:12px"><label>Min weekly offs / week <input type="number" id="dr-minoff" data-testid="dr-minoff" min="0" max="3" value="' + (s.min_weekly_off || 1) + '" style="width:50px;padding:4px"></label><label>Reminder time (UAE) <input type="time" id="dr-remtime" data-testid="dr-remtime" value="' + (s.reminder_time_uae || '20:00') + '" style="padding:4px"></label><label><input type="checkbox" id="dr-remon" data-testid="dr-remon"' + (s.reminder_enabled !== false ? ' checked' : '') + '> Daily reminder of tomorrow\'s duty</label><label><input type="checkbox" id="dr-waon" data-testid="dr-waon"' + (s.notify_whatsapp !== false ? ' checked' : '') + '> WhatsApp on publish / change</label><label><input type="checkbox" id="dr-sugoff" data-testid="dr-sugoff"' + (s.suggest_weekly_off !== false ? ' checked' : '') + '> "Suggest a plan" also gives each person 1 weekly off (on allowed days only)</label></div>';
  h += '<div style="margin-top:10px;display:flex;gap:12px;flex-wrap:wrap;font-size:12px;align-items:center"><b style="color:#334155">Attendance match alerts</b><label><input type="checkbox" id="dr-atton" data-testid="dr-atton"' + (s.attendance_alerts_enabled !== false ? ' checked' : '') + '> WhatsApp store manager + director</label><label>Yesterday\'s summary at <input type="time" id="dr-attam" data-testid="dr-attam" value="' + (s.attendance_alert_morning || '09:00') + '" style="padding:4px"></label><label>Today\'s live check at <input type="time" id="dr-attlive" data-testid="dr-attlive" value="' + (s.attendance_alert_live || '11:00') + '" style="padding:4px"></label><span style="color:#64748b">Late = any minute after the shift start. Sent only when someone is late / missing.</span></div>';
  h += '<div style="margin-top:10px;display:flex;gap:12px;flex-wrap:wrap;font-size:12px;align-items:center"><label>Repeat late-comer = <input type="number" id="dr-latethr" data-testid="dr-latethr" min="1" max="15" value="' + (s.late_repeat_threshold || 3) + '" style="width:46px;padding:4px"> or more lates in the month</label><label>Nudge unanswered swap requests every <input type="number" id="dr-swapnudge" data-testid="dr-swapnudge" min="1" max="168" value="' + (s.swap_nudge_hours || 24) + '" style="width:50px;padding:4px"> h (until answered or the day passes)</label></div></div></div>';
  h += '<div style="display:flex;gap:8px;margin-top:14px;align-items:center"><button class="btn btn-primary" data-testid="dr-settings-save" onclick="_drSaveSettings()" style="padding:8px 16px">Save settings</button><button class="btn btn-outline" data-testid="dr-remind-now" onclick="_drRemindNow()" style="padding:8px 12px;font-size:12.5px">Send tomorrow\'s reminders now</button><span id="dr-settings-msg" style="font-size:12px;color:#047857"></span></div></div>';
  body.innerHTML = h;
}
async function _drSaveSettings() {
  var s = window._drSettings, roles = {};
  var stores = _drMe.stores.slice(); Object.keys(s.store_roles || {}).forEach(function (b) { if (stores.indexOf(b) < 0) stores.push(b); });
  function vals(id) { var el = document.getElementById(id); return el ? Array.from(el.selectedOptions).map(function (o) { return o.value; }) : []; }
  stores.forEach(function (b) { roles[b] = { makers: vals('dr-mk-' + b), approvers: vals('dr-ap-' + b) }; });
  var minhc = {}; stores.forEach(function (b) { var el = document.getElementById('dr-minhc-' + b); var n = el ? parseInt(el.value, 10) : 0; if (n > 0) minhc[b] = n; });
  var body = { store_roles: roles, min_headcount: minhc, hr_approvers: vals('dr-hr'), off_blocked_days: Array.from(document.querySelectorAll('.dr-blk:checked')).map(function (c) { return c.value; }), min_weekly_off: parseInt(document.getElementById('dr-minoff').value, 10) || 0, reminder_time_uae: document.getElementById('dr-remtime').value || '20:00', reminder_enabled: document.getElementById('dr-remon').checked, notify_whatsapp: document.getElementById('dr-waon').checked,
    attendance_alerts_enabled: document.getElementById('dr-atton').checked, attendance_alert_morning: document.getElementById('dr-attam').value || '09:00', attendance_alert_live: document.getElementById('dr-attlive').value || '11:00',
    suggest_weekly_off: document.getElementById('dr-sugoff').checked, late_repeat_threshold: parseInt(document.getElementById('dr-latethr').value, 10) || 3, swap_nudge_hours: parseInt(document.getElementById('dr-swapnudge').value, 10) || 24 };
  try { await _drSend('PUT', '/settings', body); document.getElementById('dr-settings-msg').textContent = 'Saved.'; _drMe = await _drGet('/me' + _drQ()); } catch (e) { alert(e.message); }
}
async function _drRemindNow() { if (!confirm('Send every rostered staff member a WhatsApp with tomorrow\'s duty now?')) return; try { var d = await _drSend('POST', '/reminders/send-now', {}); alert('Sent ' + d.sent + ' reminder(s) for ' + _drNice(d.date)); } catch (e) { alert(e.message); } }

// ───────── pt.416 · shift swaps tab (store manager approves) ─────────
function _drSwapCard(sw) {
  var same = sw.my_date === sw.their_date, lb = sw.labels || {}, lbb = sw.labels_before || {};
  var line = function (key, day) { return '<li>' + _drNice(day) + ': <b>' + sw.requester_name + '</b> ' + ((lbb[key] || {})[sw.requester] || '—') + ' → <b>' + ((lb[key] || {})[sw.requester] || '—') + '</b> · <b>' + sw.colleague_name + '</b> ' + ((lbb[key] || {})[sw.colleague] || '—') + ' → <b>' + ((lb[key] || {})[sw.colleague] || '—') + '</b></li>'; };
  var act = '';
  if (sw.can && sw.can.approve) act = '<button class="btn btn-primary" data-testid="dr-swap-approve-' + sw.swap_id + '" onclick="_drSwapAct(\'' + sw.swap_id + '\',\'approve\')" style="padding:5px 10px;font-size:12px;background:#047857;border-color:#047857">Approve swap</button> <button class="btn btn-outline" data-testid="dr-swap-reject-' + sw.swap_id + '" onclick="_drSwapAct(\'' + sw.swap_id + '\',\'reject\')" style="padding:5px 10px;font-size:12px;color:#B42318;border-color:#B42318">Reject</button>';
  var st = { pending_colleague: ['#B45309', 'Waiting for colleague'], pending_manager: ['#B45309', 'Awaiting store manager'], approved: ['#047857', 'Approved — roster updated'], rejected: ['#B42318', 'Rejected'], declined: ['#64748b', 'Declined by colleague'], cancelled: ['#64748b', 'Withdrawn'], expired: ['#64748b', 'Expired — day passed'] }[sw.status] || ['#64748b', sw.status];
  return '<div data-testid="dr-swap-' + sw.swap_id + '" style="margin-top:8px;border:1px solid #E2E8F0;border-radius:10px;padding:10px 12px;font-size:12.5px"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center"><div><b>' + sw.branch + '</b> · ' + sw.requester_name + ' ↔ ' + sw.colleague_name + ' · ' + new Date(sw.requested_at).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' <span style="color:' + st[0] + ';font-weight:700">' + st[1] + '</span>' + (sw.reject_reason ? ' <span style="color:#B42318">' + sw.reject_reason + '</span>' : '') + (sw.reason ? '<div style="color:#475569">Reason: <i>' + sw.reason + '</i></div>' : '') + '</div><div>' + act + '</div></div><ul style="margin:6px 0 0 16px;padding:0">' + line('my_date', sw.my_date) + (same ? '' : line('their_date', sw.their_date)) + '</ul></div>';
}
async function _drSwapAct(id, act) {
  var reason = '';
  if (act === 'reject') { reason = prompt('Reason for rejecting the swap'); if (!reason) return; }
  else if (!confirm('Approve this swap? Both staff get the updated duty on WhatsApp and in the app.')) return;
  try { await _drSend('POST', '/swaps/' + id + '/' + act, { reason: reason }); renderDutyRoster(document.getElementById('content')); } catch (e) { alert(e.message); }
}
async function _drRenderSwaps(body) {
  var d; try { d = await _drGet('/swaps' + _drQ('&scope=manage&limit=60')); } catch (e) { body.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  var pend = d.swaps.filter(function (s) { return s.status === 'pending_manager'; }), rest = d.swaps.filter(function (s) { return s.status !== 'pending_manager'; });
  var h = '<div data-testid="dr-swaps-list"><div style="font-size:12px;color:#64748b;margin-bottom:8px">Staff propose swaps in the app (My Duty → Swap). Once the colleague accepts, the <b>store manager</b> approves here and the roster updates at once.</div>';
  h += '<b style="font-size:13px">Waiting for your approval (' + pend.length + ')</b>' + (pend.length ? pend.map(_drSwapCard).join('') : '<div style="padding:14px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px;margin-top:6px">No swaps waiting.</div>');
  if (rest.length) h += '<div style="margin-top:16px"><b style="font-size:13px">Recent</b>' + rest.slice(0, 20).map(_drSwapCard).join('') + '</div>';
  body.innerHTML = h + '<div id="dr-swap-summary" style="margin-top:22px"></div></div>';
  _drSwapSummary();
}

// ───────── pt.636 · swap summary: swaps per person in a month, frequent swappers on top (store managers: their stores · HR / owner: all) ─────────
async function _drSwapSummary() {
  var el = document.getElementById('dr-swap-summary'); if (!el) return;
  var m = window._drSumMonth || new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 7), b = window._drSumStore || '';
  var d; try { d = await _drGet('/swap-summary' + _drQ('&month=' + m + (b ? '&branch=' + encodeURIComponent(b) : ''))); } catch (e) { el.innerHTML = ''; return; }
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (ch) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]; }); };
  var inp = 'padding:7px 9px;border:1px solid #ddd;border-radius:8px;font-size:13px';
  var h = '<div data-testid="dr-swap-summary" style="border:1px solid #E2E8F0;border-radius:12px;padding:14px;background:#fff"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><b style="font-size:14px">Swap summary</b>'
    + '<input type="month" data-testid="dr-sum-month" value="' + d.month + '" onchange="window._drSumMonth=this.value;_drSwapSummary()" style="' + inp + '">'
    + '<select data-testid="dr-sum-store" onchange="window._drSumStore=this.value;_drSwapSummary()" style="' + inp + '"><option value="">' + (d.all_stores ? 'All stores' : 'My stores') + '</option>'
    + d.stores.map(function (s) { return '<option value="' + esc(s) + '"' + (s === d.branch ? ' selected' : '') + '>' + esc(s) + '</option>'; }).join('') + '</select>'
    + '<span data-testid="dr-sum-totals" style="font-size:12.5px;color:#64748b"><b>' + d.totals.approved + '</b> approved swap(s) of ' + d.totals.requests + ' asked · <b style="color:' + (d.totals.frequent ? '#B91C1C' : '#64748b') + '">' + d.totals.frequent + '</b> frequent (' + d.frequent_from + ' or more in the month)</span></div>';
  if (!d.people.length) { el.innerHTML = h + '<div data-testid="dr-sum-empty" style="padding:14px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No duty swap was asked for in this month.</div></div>'; return; }
  var th = 'padding:7px 10px;text-align:left;color:#64748b;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px', td = 'padding:8px 10px;border-top:1px solid #F1F5F9;font-size:13px';
  h += '<div style="overflow:auto"><table data-testid="dr-sum-table" style="width:100%;border-collapse:collapse"><tr style="background:#F8FAFC">' + ['Employee', 'Store', 'Swaps', 'Asked', 'Not approved', 'Withdrawn', 'Waiting', 'Last swap'].map(function (t) { return '<th style="' + th + '">' + t + '</th>'; }).join('') + '</tr>';
  d.people.forEach(function (p) {
    h += '<tr data-testid="dr-sum-row-' + esc(p.employee_id) + '"><td style="' + td + '"><b>' + esc(p.name) + '</b> <span style="color:#94A3B8;font-size:11.5px">' + esc(p.employee_id) + '</span>'
      + (p.frequent ? ' <span data-testid="dr-sum-frequent-' + esc(p.employee_id) + '" style="font-size:10.5px;font-weight:800;color:#B91C1C;background:#FEE2E2;border-radius:999px;padding:2px 8px">Frequent</span>' : '') + '</td>'
      + '<td style="' + td + '">' + esc(p.branch) + '</td><td style="' + td + ';font-weight:800;color:' + (p.frequent ? '#B91C1C' : '#1E293B') + '">' + p.swaps + '</td><td style="' + td + '">' + p.asked + '</td><td style="' + td + '">' + (p.not_approved || '—') + '</td>'
      + '<td style="' + td + '">' + (p.withdrawn || '—') + '</td><td style="' + td + '">' + (p.waiting || '—') + '</td><td style="' + td + '">' + (p.last_day ? _drNice(p.last_day) : '—') + '</td></tr>';
  });
  el.innerHTML = h + '</table></div></div>';
}

// ───────── pt.416 · attendance match tab ─────────
async function _drRenderAttendance(body) {
  var yd = new Date(); yd.setDate(yd.getDate() - 1);
  var day = window._drAttDate || yd.toISOString().slice(0, 10);
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select id="dr-att-store" data-testid="dr-att-store" onchange="_drStore=this.value;_drRenderAttendance(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + _drMe.stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  h += '<label style="font-size:12px;font-weight:700;color:#555">Day</label><input type="date" id="dr-att-date" data-testid="dr-att-date" value="' + day + '" onchange="window._drAttDate=this.value;_drRenderAttendance(document.getElementById(\'dr-body\'))" style="padding:7px;border:1px solid #ddd;border-radius:8px">';
  h += '<button class="btn btn-outline" data-testid="dr-att-pattern" onclick="_drRenderLatePattern(document.getElementById(\'dr-body\'))" style="padding:7px 12px;font-size:12.5px;border-color:#B45309;color:#B45309"><i class="fas fa-chart-line" style="margin-right:4px"></i>Month pattern</button>';
  if (_drMe.view_all) h += '<span style="margin-left:auto"></span><button class="btn btn-outline" data-testid="dr-att-send" onclick="_drAttSend()" style="padding:7px 12px;font-size:12.5px">Send alert now…</button>';
  h += '</div><div id="dr-att-body"><p style="color:#999">Loading…</p></div>';
  body.innerHTML = h;
  var el = document.getElementById('dr-att-body'), d;
  try { d = await _drGet('/attendance-match' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&date=' + day)); } catch (e) { el.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  if (d.no_roster) { el.innerHTML = '<div data-testid="dr-att-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No published duty roster covers ' + _drNice(day) + ' for ' + _drStore + '.</div>'; return; }
  var s = d.summary || {};
  var pill = function (n, label, bg, fg) { return '<span style="background:' + bg + ';color:' + fg + ';border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700">' + n + ' ' + label + '</span>'; };
  var hh = '<div data-testid="dr-att-summary" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">' + pill(s.missed || 0, 'missed', '#FEE2E2', '#B42318') + pill(s.not_arrived || 0, 'not arrived', '#FEE2E2', '#B42318') + pill(s.late || 0, 'late', '#FEF3C7', '#92400E') + pill(s.on_time || 0, 'on time', '#DCFCE7', '#047857') + pill(s.not_due || 0, 'not due yet', '#F1F5F9', '#475569') + pill(s.present_on_off || 0, 'worked on OFF day', '#EDE9FE', '#5B21B6') + '<span style="font-size:11px;color:#94A3B8;align-self:center">as of ' + d.as_of + ' UAE</span></div>';
  if (s.sync_warning) hh += '<div data-testid="dr-att-sync" style="background:#FFF7ED;border:1px solid #FDBA74;border-radius:8px;padding:8px 10px;font-size:12px;color:#9A3412;margin-bottom:10px"><b>No punches at all</b> for this store on this day — BioTime sync may be down. Check Attendance → BioTime before chasing staff.</div>';
  var badge = { missed: ['#FEE2E2', '#B42318', 'Missed'], not_arrived: ['#FEE2E2', '#B42318', 'Not arrived'], late: ['#FEF3C7', '#92400E', 'Late'], on_time: ['#DCFCE7', '#047857', 'On time'], not_due: ['#F1F5F9', '#475569', 'Not due'], present_on_off: ['#EDE9FE', '#5B21B6', 'Worked on OFF'], on_leave: ['#FEF3C7', '#92400E', 'On leave'] };
  hh += '<table data-testid="dr-att-table" style="width:100%;border-collapse:collapse;font-size:12.5px;background:#fff;border:1px solid #E2E8F0;border-radius:10px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:8px">Staff</th><th style="text-align:left;padding:8px">Rostered</th><th style="text-align:left;padding:8px">Shift start</th><th style="text-align:left;padding:8px">Check-in</th><th style="text-align:left;padding:8px">Status</th></tr></thead><tbody>';
  var geoLbl = { away_from_store: 'away from store', store_pin_missing: 'store pin missing', other_store: 'other store' };
  (d.rows || []).forEach(function (x) { var b = badge[x.status] || ['#F1F5F9', '#475569', x.status]; var geo = x.geo_flag ? ' <span data-testid="dr-att-geo-' + x.employee_id + '" title="' + (x.geo_distance_m ? x.geo_distance_m + ' m' : '') + '" style="background:#FEF3C7;color:#92400E;border-radius:6px;padding:1px 6px;font-size:10.5px;font-weight:700">📍 ' + (geoLbl[x.geo_status] || x.geo_status) + '</span>' : ''; hh += '<tr data-testid="dr-att-row-' + x.employee_id + '" style="border-top:1px solid #F1F5F9"><td style="padding:8px"><b>' + x.name + '</b><div style="font-size:10.5px;color:#64748b">' + (x.designation || '') + '</div></td><td style="padding:8px">' + x.duty + '</td><td style="padding:8px">' + (x.shift_start || '—') + '</td><td style="padding:8px">' + (x.check_in || '—') + (x.source ? ' <span style="font-size:10px;color:#94A3B8">' + x.source + '</span>' : '') + geo + '</td><td style="padding:8px"><span style="background:' + b[0] + ';color:' + b[1] + ';border-radius:6px;padding:2px 8px;font-weight:700;font-size:11.5px">' + b[2] + (x.status === 'late' ? ' +' + x.late_min + ' min' : '') + '</span></td></tr>'; });
  el.innerHTML = hh + '</tbody></table>';
}
async function _drAttSend() {
  var which = confirm('OK = send YESTERDAY\'s summary to every store manager + director now.\nCancel = send TODAY\'s live check instead.') ? 'yesterday' : 'today';
  try { var d = await _drSend('POST', '/attendance-alerts/send-now', { which: which }); alert((d.stores || []).map(function (s) { return s.branch + ': ' + (s.text ? 'sent to ' + s.sent : (s.note || '')); }).join('\n') || 'No published roster covers that day.'); } catch (e) { alert(e.message); }
}

// ───────── pt.417 · repeat late-comers (month pattern) ─────────
async function _drRenderLatePattern(body) {
  var month = window._drLateMonth || new Date().toISOString().slice(0, 7);
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px"><label style="font-size:12px;font-weight:700;color:#555">Store</label><select data-testid="dr-late-store" onchange="_drStore=this.value;_drRenderLatePattern(document.getElementById(\'dr-body\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + _drMe.stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  h += '<label style="font-size:12px;font-weight:700;color:#555">Month</label><input type="month" data-testid="dr-late-month" value="' + month + '" onchange="window._drLateMonth=this.value;_drRenderLatePattern(document.getElementById(\'dr-body\'))" style="padding:7px;border:1px solid #ddd;border-radius:8px">';
  h += '<button class="btn btn-outline" data-testid="dr-late-back" onclick="_drRenderAttendance(document.getElementById(\'dr-body\'))" style="padding:7px 12px;font-size:12.5px">← Day view</button></div><div id="dr-late-body"><p style="color:#999">Checking every rostered day of the month…</p></div>';
  body.innerHTML = h;
  var el = document.getElementById('dr-late-body'), d;
  try { d = await _drGet('/late-pattern' + _drQ('&branch=' + encodeURIComponent(_drStore) + '&month=' + month)); } catch (e) { el.innerHTML = '<div style="color:#B42318">' + e.message + '</div>'; return; }
  var pill = function (n, label, bg, fg) { return '<span style="background:' + bg + ';color:' + fg + ';border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700">' + n + ' ' + label + '</span>'; };
  var hh = '<div data-testid="dr-late-summary" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">' + pill(d.repeat_count, 'repeat late-comer' + (d.repeat_count === 1 ? '' : 's') + ' (≥ ' + d.threshold + ' lates)', '#FEE2E2', '#B42318') + pill(d.total_lates, 'lates', '#FEF3C7', '#92400E') + pill(d.total_missed, 'missed shifts', '#FEE2E2', '#B42318') + pill(d.days_checked, 'days checked', '#F1F5F9', '#475569') + (d.days_skipped_no_punches ? pill(d.days_skipped_no_punches, 'days without any punches (skipped)', '#FFF7ED', '#9A3412') : '') + '<span style="font-size:11px;color:#94A3B8;align-self:center">' + _drNice(d.from) + ' → ' + _drNice(d.to) + '</span></div>';
  if (d.future) { el.innerHTML = hh + '<div data-testid="dr-late-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">That month has not started yet.</div>'; return; }
  if (!d.staff.length) { el.innerHTML = hh + '<div data-testid="dr-late-empty" style="padding:18px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:10px;color:#64748b;font-size:13px">No published roster days with punches in this month yet.</div>'; return; }
  hh += '<table data-testid="dr-late-table" style="width:100%;border-collapse:collapse;font-size:12.5px;background:#fff;border:1px solid #E2E8F0;border-radius:10px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:8px">Staff</th><th style="text-align:right;padding:8px">Lates</th><th style="text-align:right;padding:8px">Avg / worst</th><th style="text-align:right;padding:8px">Missed</th><th style="text-align:right;padding:8px">On time</th><th style="text-align:left;padding:8px">Late days</th></tr></thead><tbody>';
  d.staff.forEach(function (p) {
    hh += '<tr data-testid="dr-late-row-' + p.employee_id + '" style="border-top:1px solid #F1F5F9;background:' + (p.repeat ? '#FFF1F2' : '#fff') + '"><td style="padding:8px"><b>' + p.name + '</b>' + (p.repeat ? ' <span data-testid="dr-late-repeat-' + p.employee_id + '" style="background:#B42318;color:#fff;border-radius:6px;padding:1px 7px;font-size:10.5px;font-weight:800">REPEAT</span>' : '') + '<div style="font-size:10.5px;color:#64748b">' + (p.designation || '') + '</div></td>';
    hh += '<td style="padding:8px;text-align:right;font-weight:800;color:' + (p.lates ? '#B42318' : '#334155') + '">' + p.lates + '</td><td style="padding:8px;text-align:right">' + (p.lates ? p.avg_late + ' / ' + p.worst_late + ' min' : '—') + '</td><td style="padding:8px;text-align:right;color:' + (p.missed ? '#B42318' : '#334155') + '">' + p.missed + '</td><td style="padding:8px;text-align:right;color:#047857">' + p.on_time + '</td>';
    hh += '<td style="padding:8px;color:#475569;font-size:11.5px">' + p.late_dates.map(function (x) { return _drNice(x.date) + ' +' + x.late_min + 'm'; }).join(', ') + (p.missed_dates.length ? '<div style="color:#B42318">missed: ' + p.missed_dates.map(_drNice).join(', ') + '</div>' : '') + '</td></tr>';
  });
  el.innerHTML = hh + '</tbody></table>';
}
