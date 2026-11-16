// pt.529 — Password Progress Board: who has / hasn't set their own password yet, with one-tap reminders (e-mail now; WhatsApp switch for after the store release).
let _ppData = null;
let _ppFilter = { status: 'pending', q: '', branch: '' };

async function renderPasswordProgress(c) {
  c.innerHTML = '<div class="card" data-testid="pp-page"><p style="color:#666">Loading…</p></div>';
  const r = await fetch(API + '/password-progress');
  const d = await r.json();
  if (!r.ok) { c.innerHTML = '<div class="card"><p style="color:#DC2626">' + _ppEsc(d.detail || 'Could not load') + '</p></div>'; return; }
  _ppData = d;
  const s = d.summary, pct = s.total ? Math.round(s.done * 100 / s.total) : 0, ch = d.channels;
  const branches = [...new Set(d.rows.map(r => r.branch).filter(Boolean))].sort();
  c.innerHTML = `
  <div class="card" data-testid="pp-page" style="max-width:1200px">
    <h2 style="margin-top:0">Password Progress</h2>
    <p style="color:#666;font-size:13.5px;margin:0 0 14px">Who has set their own Nishka One password, and who is still on the default / reset one. Tap Remind to nudge them (once a day each).</p>
    <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-bottom:14px">
      <div style="flex:1;min-width:260px">
        <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:700;margin-bottom:6px"><span data-testid="pp-done-count" style="color:#047857">${s.done} of ${s.total} set their own password</span><span data-testid="pp-pct">${pct}%</span></div>
        <div style="height:10px;background:#F3F4F6;border-radius:999px;overflow:hidden"><div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#C04365,#E07A95);border-radius:999px;transition:width .6s ease"></div></div>
      </div>
      <div style="padding:10px 14px;border-radius:10px;background:#FEF2F2;color:#B91C1C;font-weight:800;font-size:13px" data-testid="pp-pending-count">${s.pending} not yet</div>
    </div>
    <div data-testid="pp-channels" style="display:flex;gap:18px;flex-wrap:wrap;align-items:center;padding:10px 14px;border:1px solid #E5E7EB;border-radius:10px;margin-bottom:14px;font-size:13px">
      <b>Send reminders by</b>
      ${_ppSwitch('pp-ch-email', 'E-mail', ch.reminder_email)}
      ${_ppSwitch('pp-ch-whatsapp', 'WhatsApp', ch.reminder_whatsapp)}
      <span style="font-size:11.5px;color:#6B7280">WhatsApp stays off until the app is on the Play Store / App Store — switch it on then.</span>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px">
      <select data-testid="pp-f-status" onchange="_ppFilter.status=this.value;_ppPaint()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px">
        ${[['pending', 'Not yet'], ['done', 'Done'], ['all', 'Everyone']].map(([v, l]) => '<option value="' + v + '"' + (_ppFilter.status === v ? ' selected' : '') + '>' + l + '</option>').join('')}</select>
      <select data-testid="pp-f-branch" onchange="_ppFilter.branch=this.value;_ppPaint()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px">
        <option value="">All branches</option>${branches.map(b => '<option' + (_ppFilter.branch === b ? ' selected' : '') + '>' + _ppEsc(b) + '</option>').join('')}</select>
      <input data-testid="pp-f-q" value="${_ppEsc(_ppFilter.q)}" placeholder="Search name or ID…" oninput="_ppFilter.q=this.value.toLowerCase();_ppPaint()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px;min-width:220px">
      <button class="btn" data-testid="pp-remind-all" onclick="_ppRemindShown()" style="margin-left:auto;background:#C04365;color:#fff;font-weight:700">Remind everyone shown</button>
    </div>
    <div id="pp-msg" data-testid="pp-msg" style="font-size:12.5px;min-height:18px;margin-bottom:6px"></div>
    <div id="pp-table"></div>
  </div>
  <div class="card" data-testid="pp-delivery-card" style="max-width:1200px;margin-top:16px">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0;color:#C04365">Sign-in codes that didn't arrive</h3>
      <select data-testid="pp-delivery-days" onchange="_ppDelivery(+this.value)" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px">
        ${[[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days']].map(([v, l]) => '<option value="' + v + '"' + (v === 7 ? ' selected' : '') + '>' + l + '</option>').join('')}</select></div>
    <p style="color:#666;font-size:12.5px;margin:6px 0 10px">WhatsApp / e-mail sign-in codes that failed — usually a wrong mobile number or e-mail on the profile. Fix the profile so the person is not locked out.</p>
    <div id="pp-delivery" data-testid="pp-delivery"><p style="color:#999">Loading…</p></div>
  </div>`;
  _ppPaint();
  _ppDelivery(7);
}

async function _ppDelivery(days) {
  const box = document.getElementById('pp-delivery');
  if (!box) return;
  box.innerHTML = '<p style="color:#999">Loading…</p>';
  const r = await fetch(API + '/signin-security/delivery-report?days=' + days);
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<p style="color:#DC2626">' + _ppEsc(d.detail || 'Could not load') + '</p>'; return; }
  const s = d.summary;
  const head = '<div data-testid="pp-delivery-summary" style="font-size:12.5px;margin-bottom:8px"><b>' + s.codes_sent + '</b> codes sent · <b style="color:' + (s.not_delivered ? '#B91C1C' : '#047857') + '">' + s.not_delivered + ' not delivered</b> · ' + s.people + ' ' + (s.people === 1 ? 'person' : 'people') + '</div>';
  if (!d.rows.length) { box.innerHTML = head + '<p data-testid="pp-delivery-empty" style="color:#047857;font-weight:700">Every sign-in code reached its WhatsApp / e-mail. 👍</p>'; return; }
  box.innerHTML = head + '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px"><tr style="background:#F9FAFB;text-align:left">'
    + '<th style="padding:8px">Employee</th><th style="padding:8px">Channel</th><th style="padding:8px">Sent to</th><th style="padding:8px">Problem</th><th style="padding:8px">Times · last</th><th style="padding:8px">Signed in after?</th></tr>'
    + d.rows.map((g, i) => '<tr data-testid="pp-delivery-row-' + i + '" style="border-top:1px solid #F3F4F6">'
      + '<td style="padding:8px"><b>' + _ppEsc(g.name) + '</b><div style="font-size:11px;color:#888">' + _ppEsc(g.employee_id || '—') + (g.branch ? ' · ' + _ppEsc(g.branch) : '') + '</div></td>'
      + '<td style="padding:8px">' + _ppEsc(g.channel) + '</td><td style="padding:8px;font-family:monospace;font-size:12px">' + _ppEsc(g.to || '—') + '</td>'
      + '<td style="padding:8px;color:#B91C1C">' + _ppEsc(g.problem) + '</td>'
      + '<td style="padding:8px;font-size:12px">' + g.times + '× · ' + _ppDate(g.last_at) + '</td>'
      + '<td style="padding:8px;font-size:12px">' + (g.signed_in_after ? '<span style="color:#047857;font-weight:700">Yes</span>' : '<span style="color:#B45309;font-weight:700">Not yet</span>') + '</td></tr>').join('')
    + '</table></div>';
}


function _ppSwitch(id, label, on) {
  return `<label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer"><span>${label}</span>
    <span style="position:relative;width:40px;height:22px;display:inline-block"><input type="checkbox" id="${id}" data-testid="${id}" ${on ? 'checked' : ''} onchange="_ppSaveChannels()" style="opacity:0;width:0;height:0">
    <span style="position:absolute;inset:0;border-radius:999px;background:${on ? '#16A34A' : '#D1D5DB'};transition:background-color .2s"></span>
    <span style="position:absolute;top:3px;left:${on ? '21px' : '3px'};width:16px;height:16px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25);transition:left .2s"></span></span>
    <b style="color:${on ? '#16A34A' : '#9CA3AF'};font-size:12px">${on ? 'ON' : 'OFF'}</b></label>`;
}

async function _ppSaveChannels() {
  const body = { reminder_email: document.getElementById('pp-ch-email').checked, reminder_whatsapp: document.getElementById('pp-ch-whatsapp').checked };
  const r = await fetch(API + '/password-progress/channels', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); }
  renderPasswordProgress(document.getElementById('content'));
}

function _ppRows() {
  const f = _ppFilter;
  return (_ppData.rows || []).filter(r => (f.status === 'all' || r.status === f.status) && (!f.branch || r.branch === f.branch)
    && (!f.q || (r.employee_id + ' ' + (r.name || '')).toLowerCase().includes(f.q)));
}

function _ppPaint() {
  const rows = _ppRows();
  const ch = _ppData.channels;
  const reach = r => (ch.reminder_email && r.has_email) || (ch.reminder_whatsapp && r.has_mobile);
  document.getElementById('pp-table').innerHTML = !rows.length ? '<p style="color:#666" data-testid="pp-empty">Nobody here.</p>' :
    '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px"><tr style="background:#F9FAFB;text-align:left">'
    + '<th style="padding:8px">Employee</th><th style="padding:8px">Branch</th><th style="padding:8px">Status</th><th style="padding:8px">Last sign-in</th><th style="padding:8px">Reach</th><th style="padding:8px">Last reminder</th><th style="padding:8px"></th></tr>'
    + rows.map(r => {
      const today = r.last_reminded_at && (Date.now() - new Date(r.last_reminded_at).getTime()) < 20 * 3600 * 1000;
      return '<tr data-testid="pp-row-' + _ppEsc(r.employee_id) + '" style="border-top:1px solid #F3F4F6">'
        + '<td style="padding:8px"><b>' + _ppEsc(r.name || '') + '</b><div style="font-size:11px;color:#888">' + _ppEsc(r.employee_id) + (r.designation ? ' · ' + _ppEsc(r.designation) : '') + '</div></td>'
        + '<td style="padding:8px">' + _ppEsc(r.branch || '—') + '</td>'
        + '<td style="padding:8px">' + (r.status === 'done'
          ? '<span style="color:#047857;font-weight:700">Done</span><div style="font-size:11px;color:#888">' + _ppDate(r.changed_at) + '</div>'
          : '<span style="color:#B91C1C;font-weight:700">Not yet</span>' + (r.must_change ? '<div style="font-size:11px;color:#B45309">Asked at next sign-in</div>' : '')) + '</td>'
        + '<td style="padding:8px">' + (r.last_login ? _ppDate(r.last_login) : '<span style="color:#9CA3AF">Never</span>') + '</td>'
        + '<td style="padding:8px;font-size:11.5px">' + (r.has_email ? 'E-mail' : '<span style="color:#9CA3AF">No e-mail</span>') + ' · ' + (r.has_mobile ? 'WhatsApp' : '<span style="color:#9CA3AF">No mobile</span>') + '</td>'
        + '<td style="padding:8px;font-size:12px">' + (r.last_reminded_at ? _ppDate(r.last_reminded_at) + (r.reminders > 1 ? ' (' + r.reminders + '×)' : '') : '—') + '</td>'
        + '<td style="padding:8px;text-align:right">' + (r.status === 'pending'
          ? (today ? '<span style="font-size:11.5px;color:#047857">Reminded today</span>'
            : reach(r) ? '<button class="btn" data-testid="pp-remind-' + _ppEsc(r.employee_id) + '" onclick="_ppRemind([\'' + _ppEsc(r.employee_id) + '\'])" style="border:1.5px solid #C04365;color:#C04365;font-weight:700">Remind</button>'
            : '<span style="font-size:11.5px;color:#9CA3AF">No way to reach</span>') : '') + '</td></tr>';
    }).join('') + '</table></div>';
}

async function _ppRemind(ids) {
  const msg = document.getElementById('pp-msg');
  msg.innerHTML = '<span style="color:#2563EB">Sending…</span>';
  const r = await fetch(API + '/password-progress/remind', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_ids: ids }) });
  const d = await r.json();
  if (!r.ok) { msg.innerHTML = '<span style="color:#DC2626">' + _ppEsc(d.detail || 'Could not send') + '</span>'; return; }
  const sk = d.skipped || [];
  const why = {};
  sk.forEach(x => { why[x.reason] = (why[x.reason] || 0) + 1; });
  await renderPasswordProgress(document.getElementById('content'));
  document.getElementById('pp-msg').innerHTML = '<span data-testid="pp-result" style="color:#047857;font-weight:700">Reminder sent to ' + d.sent.length + ' ' + (d.sent.length === 1 ? 'person' : 'people') + '.</span>'
    + (sk.length ? ' <span style="color:#6B7280">Skipped ' + sk.length + ': ' + Object.entries(why).map(([k, n]) => n + ' ' + _ppEsc(k)).join(', ') + '.</span>' : '');
}

function _ppRemindShown() {
  const ids = _ppRows().filter(r => r.status === 'pending').map(r => r.employee_id);
  if (!ids.length) { alert('Nobody shown still needs a reminder.'); return; }
  if (!confirm('Send a reminder to ' + ids.length + ' ' + (ids.length === 1 ? 'person' : 'people') + ' who have not set their own password? (People already reminded today are skipped.)')) return;
  _ppRemind(ids);
}

function _ppDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? '—' : String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear();
}
function _ppEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
