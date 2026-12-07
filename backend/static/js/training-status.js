// pt.617 — Training Status: one page for the admins — attendance still to mark, the trainings to come with their day-before
// reminders (sent / still to come / not sent), tickets waiting for a plan, and the reminders sent in the last two weeks.
function _tsEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _tsWhen(s) { var d = s ? new Date(s) : null; return d && !isNaN(d) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Dubai' }) : '—'; }
function _tsDay(iso) { var m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/); if (!m) return iso || '—'; var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getUTCDay()] + ' ' + m[3] + '/' + m[2] + '/' + m[1]; }

async function renderTrainingStatus(c) {
  c.innerHTML = '<div class="card" data-testid="ts-page"><p style="color:#666">Loading…</p></div>';
  try {
    var r = await fetch(API + '/training-admin/status');
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    c.innerHTML = _tsHtml(d);
  } catch (e) {
    c.innerHTML = '<div class="card" data-testid="ts-page"><h3>Training Status</h3><p style="color:#B91C1C" data-testid="ts-error">' + _tsEsc(e.message) + '</p></div>';
  }
}

function _tsChip(r) {
  var look = { sent: ['#ECFDF5', '#047857', 'sent ' + _tsWhen(r.sent_at) + (r.told != null ? ' · ' + r.told + ' told' : '')], scheduled: ['#EFF6FF', '#1D4ED8', 'goes out ' + _tsWhen(r.due_at)],
    due: ['#FFFBEB', '#B45309', 'going out now'], skipped: ['#F3F4F6', '#6B7280', 'not sent — planned after this time'], missed: ['#FEF2F2', '#B91C1C', 'not sent'] }[r.state] || ['#F3F4F6', '#6B7280', r.state];
  return '<div data-testid="ts-reminder-' + r.slot + '" data-state="' + r.state + '" style="display:inline-block;background:' + look[0] + ';color:' + look[1] + ';border-radius:8px;padding:3px 8px;font-size:11.5px;font-weight:600;margin:0 4px 4px 0"><b>'
    + _tsEsc(r.label.slice(0, 5)) + '</b> · ' + _tsEsc(look[2]) + '</div>';
}

function _tsTable(id, heads, rows, empty) {
  if (!rows.length) return '<p data-testid="' + id + '-empty" style="color:#888;margin:0">' + empty + '</p>';
  var td = 'padding:8px 10px;border-bottom:1px solid #F3F4F6;text-align:left;vertical-align:top';
  return '<div style="overflow:auto"><table data-testid="' + id + '" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#6B7280;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px">'
    + heads.map(function (h) { return '<th style="' + td + '">' + h + '</th>'; }).join('') + '</tr></thead><tbody>'
    + rows.map(function (cells, i) { return '<tr data-testid="' + id + '-row-' + i + '">' + cells.map(function (x) { return '<td style="' + td + '">' + x + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>';
}

function _tsWhat(x) { return '<b>' + _tsEsc(x.title) + '</b><div style="font-size:11.5px;color:#64748B">' + _tsEsc(x.ticket_id) + ' · ' + _tsEsc([x.requester, x.store].filter(Boolean).join(' · ')) + '</div>'; }

function _tsHtml(d) {
  var s = d.summary, k = d.clock;
  var tile = function (n, label, id, color) { return '<div style="flex:1;min-width:180px;border:1px solid #F0D4DB;border-radius:14px;padding:14px 16px;background:#fff"><div data-testid="' + id + '" style="font-size:28px;font-weight:800;color:' + color + '">' + n + '</div><div style="font-size:12.5px;color:#64748B">' + label + '</div></div>'; };
  var card = function (title, note, body, id) { return '<div class="card" data-testid="' + id + '" style="max-width:1250px;margin-top:16px"><h3 style="margin:0 0 2px">' + title + '</h3><p style="color:#666;font-size:12.5px;margin:0 0 10px">' + note + '</p>' + body + '</div>'; };
  var h = '<div class="card" data-testid="ts-page" style="max-width:1250px">'
    + '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h2 style="margin:0">Training Status</h2>'
    + '<button class="btn btn-outline" data-testid="ts-refresh" onclick="renderTrainingStatus(document.querySelector(\'[data-testid=ts-page]\').parentNode)" style="margin-left:auto">Refresh</button></div>'
    + '<p style="color:#666;font-size:13.5px;margin:4px 0 14px">Trainings to come, the reminders that went out, and attendance that is still to be marked.' + (d.qa ? ' <b>Test account — only test trainings are shown.</b>' : '') + '</p>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap">' + tile(s.upcoming, 'trainings to come', 'ts-count-upcoming', '#1D4ED8') + tile(s.reminders_sent, 'reminders sent · last 14 days', 'ts-count-sent', '#047857')
    + tile(s.attendance_pending, 'attendance still to mark', 'ts-count-pending', s.attendance_pending ? '#B91C1C' : '#1E1B2E') + tile(s.waiting_plan, 'tickets waiting for a plan', 'ts-count-waiting', s.waiting_plan ? '#B45309' : '#1E1B2E') + '</div>'
    + '<p data-testid="ts-clock" style="font-size:12.5px;color:#475569;margin:12px 0 0">Reminders go out the day before a training at <b>' + k.slots.join('</b> and <b>') + '</b> (UAE) to the requester, the staff, the trainer and everyone in the loop. '
    + (k.running ? '<span style="color:#047857;font-weight:700">The reminder clock is running</span> · last check ' + _tsWhen(k.last_tick) + '.'
      : k.preview ? '<span data-testid="ts-clock-preview" style="color:#64748B;font-weight:700">This preview copy sends no reminders — the live system does.</span>' : '<span style="color:#B45309;font-weight:700">The reminder clock has not checked in the last 5 minutes</span>' + (k.last_tick ? ' · last check ' + _tsWhen(k.last_tick) + '.' : '.'))
    + (s.next_reminder ? ' Next reminder: <b>' + _tsWhen(s.next_reminder) + '</b>.' : '') + '</p></div>';
  h += card('Attendance still to mark', 'The training day has come and the planner has not saved who attended.', _tsTable('ts-pending', ['Training day', 'Training', 'Planner', 'Staff', 'Waiting'],
    d.pending.map(function (x) { return [_tsEsc(_tsDay(x.date)) + (x.time ? '<div style="font-size:11.5px;color:#64748B">' + _tsEsc(x.time) + '</div>' : ''), _tsWhat(x), _tsEsc(x.planner_name), x.staff,
      x.days ? '<b style="color:#B91C1C">' + x.days + ' day' + (x.days === 1 ? '' : 's') + '</b>' : '<b style="color:#B45309">today</b>']; }), 'Nothing is waiting — every past training has its attendance.'), 'ts-pending-card');
  h += card('Trainings to come', 'With the two reminders of the day before.', _tsTable('ts-upcoming', ['Training day', 'Training', 'Place · trainer', 'Planner', 'Staff', 'Reminders'],
    d.upcoming.map(function (x) { return [_tsEsc(_tsDay(x.date)) + '<div style="font-size:11.5px;color:#64748B">' + _tsEsc(x.time || 'whole day') + ' · in ' + x.days + ' day' + (x.days === 1 ? '' : 's') + '</div>', _tsWhat(x),
      _tsEsc(x.place || '—') + '<div style="font-size:11.5px;color:#64748B">' + _tsEsc(x.trainer_name || '') + '</div>', _tsEsc(x.planner_name), x.staff, x.reminders.map(_tsChip).join('')]; }), 'No training is planned for the coming days.'), 'ts-upcoming-card');
  h += card('Waiting for a plan', 'Escalated to the planner, no date yet.', _tsTable('ts-waiting', ['Since', 'Training', 'Planner', 'Waiting'],
    d.waiting.map(function (x) { return [_tsEsc(_tsWhen(x.escalated_at)), _tsWhat(x), _tsEsc(x.planner_name), x.days != null ? x.days + ' day' + (x.days === 1 ? '' : 's') : '—']; }), 'No ticket is waiting for a plan.'), 'ts-waiting-card');
  h += card('Reminders sent', 'The last 14 days of training days.', _tsTable('ts-sent', ['Sent (UAE)', 'Training', 'Training day', 'Reminder', 'People told'],
    d.sent.map(function (x) { return [_tsEsc(_tsWhen(x.sent_at)), _tsWhat(x), _tsEsc(_tsDay(x.date)), _tsEsc(x.label), x.told != null ? x.told : '—']; }), 'No reminder went out in this period.'), 'ts-sent-card');
  return h;
}
window.renderTrainingStatus = renderTrainingStatus;
