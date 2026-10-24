// pt.414 — Duty Roster (portal). Store manager plans day-by-day duties → Store Director approves → published.
// Changes to a published roster need a reason per staff and go Store Director → HR / owner. History shows how often each
// staff member's duty was changed. Settings (owner / HR): who plans / approves per store, blocked weekly-off days, reminder time.
var _drMe = null, _drStore = '', _drRoster = null, _drTab = 'plan', _drDirty = {}, _drChangeMode = false;
function _drEid() { return (currentUser && currentUser.employee_id) || ''; }
function _drQ(extra) { return '?employee_id=' + encodeURIComponent(_drEid()) + (extra || ''); }
async function _drGet(path) { var r = await fetch(API + '/duty-roster' + path); if (!r.ok) { var t = await r.text(); throw new Error(_drErr(t)); } return r.json(); }
async function _drSend(method, path, body) { var r = await fetch(API + '/duty-roster' + path, { method: method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ employee_id: _drEid() }, body || {})) }); var d = await r.json().catch(function () { return {}; }); if (!r.ok) { var e = new Error(_drErr(JSON.stringify(d))); e.data = d; throw e; } return d; }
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
  var h = '<div data-testid="duty-roster-page">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px"><div><h3 style="margin:0">Duty Roster</h3><div style="font-size:12px;color:#64748b">' + (_drMe.can_plan ? 'You plan: ' + (_drMe.is_owner ? 'any store' : _drMe.maker_stores.join(', ')) + '. ' : '') + (_drMe.approver_stores.length ? 'You approve: ' + _drMe.approver_stores.join(', ') + '. ' : '') + (_drMe.is_hr ? 'HR final approval for changes. ' : '') + (!_drMe.can_plan && !_drMe.can_approve && !_drMe.view_all ? 'View only.' : '') + '</div></div>';
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap">';
  [['plan', 'Plan & approve'], ['changes', 'Pending changes' + ((pend.changes || 0) ? ' <b style="background:#B42318;color:#fff;border-radius:999px;padding:0 7px;font-size:11px">' + pend.changes + '</b>' : '')], ['history', 'Change history']].concat(_drMe.view_all ? [['settings', 'Settings']] : []).forEach(function (t) {
    h += '<button class="btn ' + (_drTab === t[0] ? 'btn-primary' : 'btn-outline') + '" data-testid="dr-tab-' + t[0] + '" onclick="_drTab=\'' + t[0] + '\';renderDutyRoster(document.getElementById(\'content\'))" style="padding:7px 14px;font-size:13px">' + t[1] + '</button>';
  });
  h += '</div></div>';
  h += '<div id="dr-body"></div></div>';
  c.innerHTML = h;
  var body = document.getElementById('dr-body');
  if (_drTab === 'plan') await _drRenderPlan(body);
  else if (_drTab === 'changes') await _drRenderChanges(body);
  else if (_drTab === 'history') await _drRenderHistory(body);
  else await _drRenderSettings(body);
}

// ───────── plan & approve ─────────
async function _drRenderPlan(body) {
  var h = '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px">';
  h += '<label style="font-size:12px;font-weight:700;color:#555">Store</label><select id="dr-store" data-testid="dr-store" onchange="_drStore=this.value;_drRoster=null;renderDutyRoster(document.getElementById(\'content\'))" style="padding:8px;border:1px solid #ddd;border-radius:8px">' + _drMe.stores.map(function (s) { return '<option value="' + s + '"' + (s === _drStore ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>';
  if (_drMe.is_owner || _drMe.maker_stores.indexOf(_drStore) >= 0) {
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
    h += '<button data-testid="dr-roster-chip-' + r.roster_id + '" onclick="_drOpen(\'' + r.roster_id + '\')" style="text-align:left;background:' + (open ? '#EEF2FF' : '#fff') + ';border:1px solid ' + (open ? '#6366F1' : '#E2E8F0') + ';border-radius:10px;padding:8px 12px;cursor:pointer;min-width:190px"><div style="font-weight:800;font-size:12.5px">' + _drNice(r.date_from) + ' → ' + _drNice(r.date_to) + '</div><div style="margin-top:4px;display:flex;gap:6px;align-items:center;font-size:11px;color:#64748b">' + _drStatus(r.status) + (r.change_count ? '<span>' + r.change_count + ' change' + (r.change_count === 1 ? '' : 's') + '</span>' : '') + '</div></button>';
  });
  el.innerHTML = h + '</div>';
  if (!_drRoster) { _drRoster = { roster_id: d.rosters[0].roster_id }; await _drOpen(d.rosters[0].roster_id); }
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
  h += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px"><div><b style="font-size:14px">' + r.branch + ' · ' + _drNice(r.date_from) + ' → ' + _drNice(r.date_to) + '</b> ' + _drStatus(r.status) + (r.version > 1 ? ' <span style="font-size:11px;color:#64748b">v' + r.version + '</span>' : '') + '<div style="font-size:11.5px;color:#64748b;margin-top:3px">Planned by ' + (r.created_by_name || r.created_by) + (r.approved_by_name ? ' · approved by ' + r.approved_by_name : '') + (r.rejected_reason ? ' · <span style="color:#B42318">sent back: ' + r.rejected_reason + '</span>' : '') + '</div></div>';
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap">';
  if (r.can.plan && !_drChangeMode) { h += '<button class="btn btn-outline" data-testid="dr-save" onclick="_drSave()" style="padding:7px 12px;font-size:12.5px">Save draft</button><button class="btn btn-primary" data-testid="dr-submit" onclick="_drSubmit()" style="padding:7px 12px;font-size:12.5px">Submit for approval</button>'; }
  if (r.can.approve) { h += '<button class="btn btn-primary" data-testid="dr-approve" onclick="_drApprove()" style="padding:7px 12px;font-size:12.5px;background:#047857;border-color:#047857">Approve &amp; publish</button><button class="btn btn-outline" data-testid="dr-reject" onclick="_drReject()" style="padding:7px 12px;font-size:12.5px;color:#B42318;border-color:#B42318">Send back</button>'; }
  if (r.can.request_change && !_drChangeMode) { h += '<button class="btn btn-outline" data-testid="dr-change-mode" onclick="_drChangeMode=true;_drDirty={};_drPaintGrid()" style="padding:7px 12px;font-size:12.5px;border-color:#7C3AED;color:#7C3AED">Request change…</button>'; }
  if (_drChangeMode) { h += '<button class="btn btn-primary" data-testid="dr-change-submit" onclick="_drSubmitChanges()" style="padding:7px 12px;font-size:12.5px;background:#7C3AED;border-color:#7C3AED">Send ' + Object.keys(_drDirty).length + ' change(s) for approval</button><button class="btn btn-outline" data-testid="dr-change-cancel" onclick="_drChangeMode=false;_drDirty={};_drPaintGrid()" style="padding:7px 12px;font-size:12.5px">Cancel</button>'; }
  h += '</div></div>';
  if (_drChangeMode) h += '<div style="font-size:12px;background:#F5F3FF;border:1px solid #DDD6FE;border-radius:8px;padding:8px 10px;margin-bottom:8px;color:#5B21B6"><b>Change mode:</b> adjust the cells that must change. You will be asked for a <b>reason per staff member</b> (no staff, purchase trip, health, prayer duty…). The change goes to the Store Director, then HR, before staff see it.</div>';
  // legend
  h += '<div style="display:flex;gap:6px;flex-wrap:wrap;font-size:11px;margin-bottom:8px"><span style="padding:2px 8px;border-radius:6px;background:' + _DR_COLORS.OFF + '">OFF = weekly off</span>' + shifts.map(function (s, i) { return '<span style="padding:2px 8px;border-radius:6px;background:' + _drCellColor(s.shift_id, i) + '">' + s.name + ' · ' + _drShiftShort(s) + '</span>'; }).join('') + '<span style="padding:2px 8px;border-radius:6px;background:' + _DR_COLORS.LEAVE + '">LEAVE</span></div>';
  var blocked = _drMe.off_blocked_days || [];
  h += '<div style="overflow:auto"><table style="border-collapse:collapse;width:100%;font-size:12px" data-testid="dr-grid"><thead><tr><th style="text-align:left;padding:6px;border-bottom:2px solid #E2E8F0;position:sticky;left:0;background:#fff">Staff</th>';
  r.days.forEach(function (d) { var dow = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][new Date(d + 'T00:00:00').getDay()]; h += '<th style="padding:6px;border-bottom:2px solid #E2E8F0;text-align:center;' + (blocked.indexOf(dow) >= 0 ? 'color:#B42318' : '') + '" title="' + (blocked.indexOf(dow) >= 0 ? 'Weekly off not allowed' : '') + '">' + _drNice(d) + (blocked.indexOf(dow) >= 0 ? '<div style="font-size:9px;font-weight:600">no OFF</div>' : '') + '</th>'; });
  h += '<th style="padding:6px;border-bottom:2px solid #E2E8F0">Offs</th></tr></thead><tbody>';
  var leave = (r.validation && r.validation.leave_days) || {};
  (r.staff || []).forEach(function (s) {
    var row = (r.entries || {})[s.employee_id] || {};
    var offs = r.days.filter(function (d) { return (_drVal(s.employee_id, d, row[d])) === 'OFF'; }).length;
    h += '<tr data-testid="dr-row-' + s.employee_id + '"><td style="padding:5px 6px;border-bottom:1px solid #F1F5F9;white-space:nowrap;position:sticky;left:0;background:#fff"><b>' + (s.name || s.employee_id) + '</b><div style="font-size:10.5px;color:#64748b">' + (s.designation || '') + '</div></td>';
    r.days.forEach(function (d) {
      var code = _drVal(s.employee_id, d, row[d]);
      var changed = _drDirty[s.employee_id + '|' + d] !== undefined;
      var onLeave = (leave[s.employee_id] || []).indexOf(d) >= 0;
      var bg = _drCellColor(code || '', shiftIdx[code] || 0);
      h += '<td style="padding:3px;border-bottom:1px solid #F1F5F9;text-align:center;background:' + bg + (changed ? ';outline:2px solid #7C3AED' : '') + '" title="' + (onLeave ? 'Approved leave on this day' : '') + '">';
      if (editable) {
        h += '<select data-testid="dr-cell-' + s.employee_id + '-' + d + '" onchange="_drSet(\'' + s.employee_id + '\',\'' + d + '\',this.value)" style="border:none;background:transparent;font-size:11.5px;width:100%;text-align:center;cursor:pointer"><option value=""' + (!code ? ' selected' : '') + '>—</option><option value="OFF"' + (code === 'OFF' ? ' selected' : '') + '>OFF</option>' + shifts.map(function (sh) { return '<option value="' + sh.shift_id + '"' + (code === sh.shift_id ? ' selected' : '') + '>' + sh.name.replace(/ SHIFT/i, '') + '</option>'; }).join('') + '<option value="LEAVE"' + (code === 'LEAVE' ? ' selected' : '') + '>LEAVE</option></select>';
      } else {
        var sh = shifts[shiftIdx[code]];
        h += '<span style="font-size:11.5px;font-weight:' + (code ? '700' : '400') + '">' + (code === 'OFF' ? 'OFF' : code === 'LEAVE' ? 'LEAVE' : sh ? sh.name : (code || '—')) + '</span>' + (sh ? '<div style="font-size:9.5px;color:#475569">' + _drShiftShort(sh) + '</div>' : '');
      }
      h += (onLeave ? '<div style="font-size:9px;color:#B45309">leave</div>' : '') + '</td>';
    });
    h += '<td style="text-align:center;border-bottom:1px solid #F1F5F9;font-weight:700;color:' + (offs ? '#047857' : '#B42318') + '">' + offs + '</td></tr>';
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
  if (v === cur) delete _drDirty[eid + '|' + d]; else _drDirty[eid + '|' + d] = v;
  if (_drChangeMode) { var b = document.querySelector('[data-testid=dr-change-submit]'); if (b) b.textContent = 'Send ' + Object.keys(_drDirty).length + ' change(s) for approval'; }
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
  try { var d = await _drSend('PUT', '/rosters/' + _drRoster.roster_id, { entries: _drMergedEntries() }); _drRoster.entries = _drMergedEntries(); _drDirty = {}; _drRoster.validation = d.validation; _drRoster.status = d.status; _drPaintGrid(); if (!silent) { var v = document.getElementById('dr-validation'); if (v) v.insertAdjacentHTML('afterbegin', '<div data-testid="dr-saved" style="margin-top:8px;color:#047857;font-weight:700;font-size:12px">Draft saved.</div>'); } return true; }
  catch (e) { if (e.data && e.data.detail && e.data.detail.validation) { _drRoster.validation = e.data.detail.validation; _drPaintGrid(); } alert(e.message); return false; }
}
async function _drSubmit() {
  if (Object.keys(_drDirty).length && !(await _drSave(true))) return;
  if (!confirm('Send this roster to the Store Director for approval?')) return;
  try { var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/submit', {}); alert('Sent for approval' + (d.notified && d.notified.length ? ' (notified: ' + d.notified.join(', ') + ')' : ' — no Store Director is set for this store yet; ask HR / owner to set one in Duty Roster → Settings')); await _drRenderList(); await _drOpen(_drRoster.roster_id); }
  catch (e) { if (e.data && e.data.detail && e.data.detail.validation) { _drRoster.validation = e.data.detail.validation; _drPaintGrid(); } alert(e.message); }
}
async function _drApprove() { if (!confirm('Approve and publish this roster? Every staff member gets their week on WhatsApp and in the app.')) return; try { var d = await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/approve', {}); alert('Published — ' + d.staff_notified + ' staff informed.'); await _drRenderList(); await _drOpen(_drRoster.roster_id); } catch (e) { alert(e.message); } }
async function _drReject() { var reason = prompt('What should the store manager change?'); if (!reason) return; try { await _drSend('POST', '/rosters/' + _drRoster.roster_id + '/reject', { reason: reason }); await _drRenderList(); await _drOpen(_drRoster.roster_id); } catch (e) { alert(e.message); } }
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
  var h = '<div style="background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:14px" data-testid="dr-settings"><div style="font-size:12px;color:#64748b;margin-bottom:10px">Who <b>plans</b> (store manager) and who <b>approves</b> (store director) for each store. Hold Ctrl / Cmd to pick several.<br><span data-testid="dr-settings-pa-hint">Anyone given <b>Portal Access → Duty Roster</b> can also plan for their portal branches (or own store) — no need to list them here.</span></div>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="color:#64748b"><th style="text-align:left;padding:6px">Store</th><th style="text-align:left;padding:6px">Plans the roster</th><th style="text-align:left;padding:6px">Approves (Store Director)</th></tr></thead><tbody>';
  stores.forEach(function (b) { var r = (s.store_roles || {})[b] || { makers: [], approvers: [] }; h += '<tr data-testid="dr-set-row-' + b + '" style="border-top:1px solid #F1F5F9"><td style="padding:6px;font-weight:800;vertical-align:top">' + b + '</td><td style="padding:6px">' + pick('dr-mk-' + b, r.makers || [], b) + '</td><td style="padding:6px">' + pick('dr-ap-' + b, r.approvers || [], b) + '</td></tr>'; });
  h += '</tbody></table>';
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px"><div><label style="font-size:12px;font-weight:700;color:#555">HR / owner final approval for changes</label>' + pick('dr-hr', s.hr_approvers || [], '') + '</div>';
  h += '<div><label style="font-size:12px;font-weight:700;color:#555">Weekly off NOT allowed on</label><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px">' + ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map(function (d) { return '<label style="font-size:12px;display:flex;gap:4px;align-items:center"><input type="checkbox" class="dr-blk" value="' + d + '" data-testid="dr-blk-' + d + '"' + ((s.off_blocked_days || []).indexOf(d) >= 0 ? ' checked' : '') + '>' + d.toUpperCase() + '</label>'; }).join('') + '</div>';
  h += '<div style="margin-top:10px;display:flex;gap:12px;flex-wrap:wrap;font-size:12px"><label>Min weekly offs / week <input type="number" id="dr-minoff" data-testid="dr-minoff" min="0" max="3" value="' + (s.min_weekly_off || 1) + '" style="width:50px;padding:4px"></label><label>Reminder time (UAE) <input type="time" id="dr-remtime" data-testid="dr-remtime" value="' + (s.reminder_time_uae || '20:00') + '" style="padding:4px"></label><label><input type="checkbox" id="dr-remon" data-testid="dr-remon"' + (s.reminder_enabled !== false ? ' checked' : '') + '> Daily reminder of tomorrow\'s duty</label><label><input type="checkbox" id="dr-waon" data-testid="dr-waon"' + (s.notify_whatsapp !== false ? ' checked' : '') + '> WhatsApp on publish / change</label></div></div></div>';
  h += '<div style="display:flex;gap:8px;margin-top:14px;align-items:center"><button class="btn btn-primary" data-testid="dr-settings-save" onclick="_drSaveSettings()" style="padding:8px 16px">Save settings</button><button class="btn btn-outline" data-testid="dr-remind-now" onclick="_drRemindNow()" style="padding:8px 12px;font-size:12.5px">Send tomorrow\'s reminders now</button><span id="dr-settings-msg" style="font-size:12px;color:#047857"></span></div></div>';
  body.innerHTML = h;
}
async function _drSaveSettings() {
  var s = window._drSettings, roles = {};
  var stores = _drMe.stores.slice(); Object.keys(s.store_roles || {}).forEach(function (b) { if (stores.indexOf(b) < 0) stores.push(b); });
  function vals(id) { var el = document.getElementById(id); return el ? Array.from(el.selectedOptions).map(function (o) { return o.value; }) : []; }
  stores.forEach(function (b) { roles[b] = { makers: vals('dr-mk-' + b), approvers: vals('dr-ap-' + b) }; });
  var body = { store_roles: roles, hr_approvers: vals('dr-hr'), off_blocked_days: Array.from(document.querySelectorAll('.dr-blk:checked')).map(function (c) { return c.value; }), min_weekly_off: parseInt(document.getElementById('dr-minoff').value, 10) || 0, reminder_time_uae: document.getElementById('dr-remtime').value || '20:00', reminder_enabled: document.getElementById('dr-remon').checked, notify_whatsapp: document.getElementById('dr-waon').checked };
  try { await _drSend('PUT', '/settings', body); document.getElementById('dr-settings-msg').textContent = 'Saved.'; _drMe = await _drGet('/me' + _drQ()); } catch (e) { alert(e.message); }
}
async function _drRemindNow() { if (!confirm('Send every rostered staff member a WhatsApp with tomorrow\'s duty now?')) return; try { var d = await _drSend('POST', '/reminders/send-now', {}); alert('Sent ' + d.sent + ' reminder(s) for ' + _drNice(d.date)); } catch (e) { alert(e.message); } }
