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
    <div id="pp-noemail-jump" data-testid="pp-noemail-jump" style="font-size:13px;margin:-6px 0 12px"></div>
    <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-bottom:14px">
      <div style="flex:1;min-width:260px">
        <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:700;margin-bottom:6px"><span data-testid="pp-done-count" style="color:#047857">${s.done} of ${s.total} set their own password</span><span data-testid="pp-pct">${pct}%</span></div>
        <div style="height:10px;background:#F3F4F6;border-radius:999px;overflow:hidden"><div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#C04365,#E07A95);border-radius:999px;transition:width .6s ease"></div></div>
      </div>
      <div style="padding:10px 14px;border-radius:10px;background:#FEF2F2;color:#B91C1C;font-weight:800;font-size:13px" data-testid="pp-pending-count">${s.pending} not yet</div>
    </div>
    ${_ppLaunchCard(d.launch || {})}
    <div data-testid="pp-channels" style="display:flex;gap:18px;flex-wrap:wrap;align-items:center;padding:10px 14px;border:1px solid #E5E7EB;border-radius:10px;margin-bottom:14px;font-size:13px">
      <b>Send reminders by</b>
      ${_ppSwitch('pp-ch-email', 'E-mail', ch.reminder_email)}
      ${_ppSwitch('pp-ch-whatsapp', 'WhatsApp', ch.reminder_whatsapp)}
      <span style="font-size:11.5px;color:#6B7280">${(d.launch || {}).app_launched ? 'App launched — WhatsApp reminders also go out automatically every 2 days to who is still pending.' : 'WhatsApp switches on by itself when you flip “App launched”.'}</span>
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
  ${(d.launch || {}).app_launched ? _ppRaceCard(d.race || []) : ''}
  <div class="card" data-testid="pp-delivery-card" style="max-width:1200px;margin-top:16px">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0;color:#C04365">Sign-in codes that didn't arrive</h3>
      <select data-testid="pp-delivery-days" onchange="_ppDelivery(+this.value)" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px">
        ${[[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days']].map(([v, l]) => '<option value="' + v + '"' + (v === 7 ? ' selected' : '') + '>' + l + '</option>').join('')}</select></div>
    <p style="color:#666;font-size:12.5px;margin:6px 0 10px">WhatsApp / e-mail sign-in codes that failed — usually a wrong mobile number or e-mail on the profile. Fix the profile so the person is not locked out.</p>
    <div id="pp-delivery" data-testid="pp-delivery"><p style="color:#999">Loading…</p></div>
  </div>
  <div class="card" data-testid="pp-noemail-card" style="max-width:1200px;margin-top:16px">
    <h3 style="margin:0;color:#C04365">Staff without an e-mail <span id="pp-noemail-count" data-testid="pp-noemail-count" style="font-size:13px;color:#6B7280;font-weight:600"></span></h3>
    <p style="color:#666;font-size:12.5px;margin:6px 0 10px">Sign-in codes go by e-mail. These people have no e-mail on their profile, so their codes still go by WhatsApp. Type the address and press Save — from then on their codes go by e-mail and no WhatsApp message is used.</p>
    <div id="pp-noemail-msg" data-testid="pp-noemail-msg" style="font-size:12.5px;min-height:18px;margin-bottom:4px"></div>
    <div id="pp-noemail" data-testid="pp-noemail"><p style="color:#999">Loading…</p></div>
  </div>`;
  _ppPaint();
  _ppDelivery(7);
  _ppNoEmail();
}

/* pt.637 — staff with no e-mail on file: HR adds one here and their sign-in codes stop going by WhatsApp */
let _ppNoEmailRows = [];
async function _ppNoEmail() {
  const box = document.getElementById('pp-noemail');
  if (!box) return;
  const r = await fetch(API + '/signin-security/no-email');
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<p style="color:#DC2626">' + _ppEsc(d.detail || 'Could not load') + '</p>'; return; }
  _ppNoEmailRows = d.rows;
  const jump = document.getElementById('pp-noemail-jump'), card = document.querySelector('[data-testid=pp-noemail-card]');
  if (jump) jump.innerHTML = d.count ? '<a href="#" data-testid="pp-noemail-jump-link" onclick="document.querySelector(\'[data-testid=pp-noemail-card]\').scrollIntoView({behavior:\'smooth\'});return false" style="color:#92400E;font-weight:700">'
    + d.count + ' staff ' + (d.count === 1 ? 'has' : 'have') + ' no e-mail on file — their sign-in codes still go by WhatsApp. Show them ↓</a>' : '';
  if (window._ppGoNoEmail && card) { window._ppGoNoEmail = false; card.scrollIntoView(); }
  document.getElementById('pp-noemail-count').textContent = d.count ? '· ' + d.count + (d.count === 1 ? ' person' : ' people') + (d.no_mobile ? ' (' + d.no_mobile + ' with no mobile either)' : '') : '';
  if (!d.rows.length) { box.innerHTML = '<p data-testid="pp-noemail-empty" style="color:#047857;font-weight:700">Everyone has an e-mail on file — no sign-in code goes by WhatsApp.</p>'; return; }
  const th = 'padding:8px;text-align:left;font-size:11.5px;color:#6B7280;text-transform:uppercase', td = 'padding:8px;border-top:1px solid #F3F4F6;font-size:13px;vertical-align:middle';
  box.innerHTML = (d.email_first ? '' : '<p data-testid="pp-noemail-off" style="color:#92400E;font-size:12.5px">“E-mail only” is switched off in Settings → sign-in codes, so codes currently go to WhatsApp and e-mail at once for everyone.</p>')
    + '<div style="overflow:auto"><table data-testid="pp-noemail-table" style="width:100%;border-collapse:collapse"><tr style="background:#F9FAFB">'
    + ['Employee', 'Store / department', 'Sign-in codes go to', 'E-mail to add'].map(t => '<th style="' + th + '">' + t + '</th>').join('') + '</tr>'
    + d.rows.map((x, i) => '<tr data-testid="pp-noemail-row-' + _ppEsc(x.employee_id) + '"><td style="' + td + '"><b>' + _ppEsc(x.name) + '</b> <span style="color:#9CA3AF;font-size:11.5px">' + _ppEsc(x.employee_id) + '</span>'
      + (x.designation ? '<br><span style="color:#6B7280;font-size:11.5px">' + _ppEsc(x.designation) + '</span>' : '') + '</td>'
      + '<td style="' + td + '">' + _ppEsc(x.branch || '—') + (x.department ? '<br><span style="color:#6B7280;font-size:11.5px">' + _ppEsc(x.department) + '</span>' : '') + '</td>'
      + '<td style="' + td + '" data-testid="pp-noemail-to-' + _ppEsc(x.employee_id) + '">' + (x.mobile ? 'WhatsApp ' + _ppEsc(x.mobile) : '<b style="color:#B91C1C">No mobile either — cannot get a code</b>')
      + (x.mistyped ? '<br><span data-testid="pp-noemail-typo-' + _ppEsc(x.employee_id) + '" style="color:#92400E;font-size:11.5px">E-mail on file looks mistyped: ' + _ppEsc(x.mistyped) + '</span>' : '') + '</td>'
      + '<td style="' + td + ';white-space:nowrap"><input id="pp-noemail-input-' + i + '" data-testid="pp-noemail-input-' + _ppEsc(x.employee_id) + '" data-keep-case="1" type="email" value="' + _ppEsc(x.mistyped || '') + '" placeholder="name@example.com" style="padding:6px 9px;border:1px solid #ccc;border-radius:8px;min-width:230px">'
      + ' <button class="btn" data-testid="pp-noemail-save-' + _ppEsc(x.employee_id) + '" onclick="_ppNoEmailSave(' + i + ')" style="background:#C04365;color:#fff;font-weight:700">Save</button></td></tr>').join('')
    + '</table></div>';
}
async function _ppNoEmailSave(i) {
  const x = _ppNoEmailRows[i], v = document.getElementById('pp-noemail-input-' + i).value.trim(), msg = document.getElementById('pp-noemail-msg');
  if (!v) { msg.innerHTML = '<span style="color:#DC2626">Type the e-mail address first</span>'; return; }
  const r = await fetch(API + '/signin-security/contact/' + encodeURIComponent(x.employee_id), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: v }) });
  const d = await r.json();
  if (!r.ok) { msg.innerHTML = '<span style="color:#DC2626">' + _ppEsc(d.detail || 'Could not save') + '</span>'; return; }
  await _ppNoEmail();
  msg.innerHTML = d.email_used ? '<span data-testid="pp-noemail-saved" style="color:#047857;font-weight:700">Saved ✓ ' + _ppEsc(x.name) + '’s sign-in codes now go by e-mail to ' + _ppEsc(d.email_used) + '</span>'
    : '<span data-testid="pp-noemail-typo-msg" style="color:#B91C1C;font-weight:700">Saved, but this address looks mistyped — please check it, the codes still go by WhatsApp</span>';
}

async function _ppDelivery(days) {
  const box = document.getElementById('pp-delivery');
  if (!box) return;
  box.innerHTML = '<p style="color:#999">Loading…</p>';
  const r = await fetch(API + '/signin-security/delivery-report?days=' + days);
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<p style="color:#DC2626">' + _ppEsc(d.detail || 'Could not load') + '</p>'; return; }
  const s = d.summary;
  const head = '<div data-testid="pp-delivery-summary" style="font-size:12.5px;margin-bottom:8px"><b>' + s.codes_sent + '</b> codes sent · <b style="color:' + (s.not_delivered ? '#B91C1C' : '#047857') + '">' + s.not_delivered + ' ' + (s.not_delivered === 1 ? 'person' : 'people') + ' not reached</b>'
    + (s.fixed ? ' · <span style="color:#047857">' + s.fixed + ' fixed</span>' : '')
    + (s.old_numbers_skipped ? ' · <span data-testid="pp-delivery-old" style="color:#6B7280" title="Codes that failed on a number / e-mail the person no longer uses — the code now goes to the new one">' + s.old_numbers_skipped + ' old number' + (s.old_numbers_skipped === 1 ? '' : 's') + ' ignored</span>' : '') + '</div>';
  if (!d.rows.length) { box.innerHTML = head + '<p data-testid="pp-delivery-empty" style="color:#047857;font-weight:700">Every sign-in code reached its WhatsApp / e-mail. 👍</p>'; return; }
  box.innerHTML = head + '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px"><tr style="background:#F9FAFB;text-align:left">'
    + '<th style="padding:8px">Employee</th><th style="padding:8px">Channel</th><th style="padding:8px">Sent to</th><th style="padding:8px">Problem</th><th style="padding:8px">Times · last</th><th style="padding:8px">Signed in after?</th><th style="padding:8px"></th></tr>'
    + d.rows.map((g, i) => '<tr data-testid="pp-delivery-row-' + i + '" style="border-top:1px solid #F3F4F6">'
      + '<td style="padding:8px"><b>' + _ppEsc(g.name) + '</b><div style="font-size:11px;color:#888">' + _ppEsc(g.employee_id || '—') + (g.branch ? ' · ' + _ppEsc(g.branch) : '') + '</div></td>'
      + '<td style="padding:8px">' + _ppEsc(g.channel) + '</td><td style="padding:8px;font-family:monospace;font-size:12px">' + _ppEsc(g.to || '—') + '</td>'
      + '<td style="padding:8px;color:#B91C1C">' + _ppEsc(g.problem) + '</td>'
      + '<td style="padding:8px;font-size:12px">' + g.times + '× · ' + _ppDate(g.last_at) + '</td>'
      + '<td style="padding:8px;font-size:12px">' + (g.signed_in_after ? '<span style="color:#047857;font-weight:700">Yes</span>' : '<span style="color:#B45309;font-weight:700">Not yet</span>') + '</td>'
      + '<td style="padding:8px;text-align:right;white-space:nowrap">' + (g.fixed ? '<span data-testid="pp-delivery-fixed-' + i + '" style="color:#047857;font-weight:700;font-size:12px">Fixed ✓ now ' + _ppEsc(g.now_goes_to) + '</span> ' : '')
      + (g.employee_id ? '<button class="btn" data-testid="pp-delivery-fix-' + i + '" onclick="_ppFixOpen(' + i + ')" style="border:1.5px solid #C04365;color:#C04365;font-weight:700;font-size:12px">' + (g.fixed ? 'Edit' : 'Fix') + '</button>' : '') + '</td></tr>'
      + '<tr id="pp-fix-' + i + '" style="display:none"><td colspan="7" style="padding:0 8px 10px"></td></tr>').join('')
    + '</table></div>';
  _ppDeliveryRows = d.rows;
}

let _ppDeliveryRows = [];

/* pt.531 — fix the mobile / e-mail the sign-in code goes to, straight from the card */
async function _ppFixOpen(i) {
  const g = _ppDeliveryRows[i], row = document.getElementById('pp-fix-' + i), cell = row.firstElementChild;
  if (row.style.display !== 'none') { row.style.display = 'none'; return; }
  row.style.display = ''; cell.innerHTML = '<span style="color:#999;font-size:12px">Loading…</span>';
  const r = await fetch(API + '/signin-security/contact/' + encodeURIComponent(g.employee_id));
  const c = await r.json();
  if (!r.ok) { cell.innerHTML = '<span style="color:#DC2626">' + _ppEsc(c.detail || 'Could not load') + '</span>'; return; }
  const isMail = g.channel === 'E-mail';
  const cur = isMail ? (c.email_used || c.work_email || c.personal_email || '') : (c.code_goes_to || c.mobile_raw || '');
  cell.innerHTML = '<div data-testid="pp-fix-box-' + i + '" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:#FFF7F9;border:1px solid #F9D2DC;border-radius:10px;padding:10px 12px">'
    + '<b style="font-size:12.5px">' + (isMail ? 'E-mail for sign-in codes' : 'Mobile for sign-in codes (with country code)') + '</b>'
    + '<input id="pp-fix-input-' + i + '" data-testid="pp-fix-input-' + i + '" data-keep-case="1" value="' + _ppEsc(cur) + '" placeholder="' + (isMail ? 'name@example.com' : '+971501234567') + '" style="padding:6px 9px;border:1px solid #ccc;border-radius:8px;min-width:230px;font-family:monospace">'
    + '<button class="btn" data-testid="pp-fix-save-' + i + '" onclick="_ppFixSave(' + i + ')" style="background:#C04365;color:#fff;font-weight:700">Save</button>'
    + '<span style="font-size:11.5px;color:#6B7280">' + (isMail ? '' : 'On file: ' + _ppEsc(c.mobile_raw || '—') + ' (' + _ppEsc(c.mobile_field) + ')' + (c.nationality ? ' · ' + _ppEsc(c.nationality) : '')) + '</span>'
    + '<span id="pp-fix-msg-' + i + '" data-testid="pp-fix-msg-' + i + '" style="font-size:12px"></span></div>';
}

async function _ppFixSave(i) {
  const g = _ppDeliveryRows[i], v = document.getElementById('pp-fix-input-' + i).value.trim(), msg = document.getElementById('pp-fix-msg-' + i);
  const body = g.channel === 'E-mail' ? { email: v } : { mobile: v };
  const r = await fetch(API + '/signin-security/contact/' + encodeURIComponent(g.employee_id), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) { msg.innerHTML = '<span style="color:#DC2626">' + _ppEsc(d.detail || 'Could not save') + '</span>'; return; }
  msg.innerHTML = '<span style="color:#047857;font-weight:700">Saved ✓ codes now go to ' + _ppEsc(g.channel === 'E-mail' ? d.email_used : d.code_goes_to) + '</span>';
  setTimeout(() => _ppDelivery(+document.querySelector('[data-testid=pp-delivery-days]').value || 7), 1200);
}

/* pt.531 — "App launched" switch + Branch Password Race */
function _ppLaunchCard(l) {
  const on = !!l.app_launched;
  return '<div data-testid="pp-launch" style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;padding:12px 14px;border-radius:12px;margin-bottom:14px;font-size:13px;'
    + (on ? 'background:#ECFDF5;border:1.5px solid #6EE7B7' : 'background:#FFF7ED;border:1.5px dashed #FDBA74') + '">'
    + '<div style="font-size:22px">' + (on ? '🚀' : '📱') + '</div><div style="flex:1;min-width:240px"><b style="font-size:14px">' + (on ? 'App launched' : 'App not launched yet') + '</b>'
    + '<div style="font-size:12px;color:#6B7280;margin-top:2px">' + (on ? 'Since ' + _ppDate(l.launched_at) + (l.launched_by ? ' · by ' + _ppEsc(l.launched_by) : '') + ' — WhatsApp password reminders, the Branch Password Race below and a daily race update to every store manager are on.'
      : 'Flip this once the app is on the Play Store / App Store: it turns on WhatsApp password reminders, the Branch Password Race board and a daily race update to store managers.') + '</div></div>'
    + '<button class="btn" data-testid="pp-launch-toggle" onclick="_ppLaunch(' + (!on) + ')" style="font-weight:800;' + (on ? 'border:1.5px solid #9CA3AF;color:#374151' : 'background:#C04365;color:#fff') + '">' + (on ? 'Undo launch' : 'App launched') + '</button></div>';
}

async function _ppLaunch(on) {
  if (!confirm(on ? 'Turn on WhatsApp password reminders, the Branch Password Race and the daily race update to store managers? Real WhatsApp messages will go to staff.' : 'Stop the WhatsApp password reminders, the race board and the daily race update?')) return;
  const r = await fetch(API + '/password-progress/launch', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ app_launched: on }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  renderPasswordProgress(document.getElementById('content'));
}

function _ppRaceCard(race) {
  const medal = n => n === 1 ? '🥇' : n === 2 ? '🥈' : n === 3 ? '🥉' : '#' + n;
  return '<div class="card" data-testid="pp-race-card" style="max-width:1200px;margin-top:16px"><h3 style="margin:0 0 4px;color:#C04365">🏁 Branch Password Race</h3>'
    + '<p style="color:#666;font-size:12.5px;margin:0 0 12px">Stores ranked by the share of staff who set their own password. Store managers get their rank and who is pending every morning at 10:15.</p>'
    + race.map((b, i) => '<div data-testid="pp-race-row-' + i + '" style="display:grid;grid-template-columns:46px 150px 1fr 120px;gap:12px;align-items:center;padding:8px 4px;border-top:1px solid #F3F4F6">'
      + '<div style="font-size:' + (b.rank <= 3 ? '20px' : '13px') + ';font-weight:800;text-align:center">' + medal(b.rank) + '</div>'
      + '<div><b>' + _ppEsc(b.branch) + '</b><div style="font-size:11px;color:#888">' + b.done + ' / ' + b.total + ' done</div></div>'
      + '<div><div style="height:10px;background:#F3F4F6;border-radius:999px;overflow:hidden"><div style="height:100%;width:' + b.pct + '%;background:' + (b.pct === 100 ? '#16A34A' : 'linear-gradient(90deg,#C04365,#E07A95)') + ';border-radius:999px;transition:width .6s ease"></div></div>'
      + (b.pending_count ? '<div style="font-size:11px;color:#6B7280;margin-top:4px">Pending: ' + b.pending.map(_ppEsc).join(', ') + (b.pending_count > b.pending.length ? ' +' + (b.pending_count - b.pending.length) + ' more' : '') + '</div>' : '<div style="font-size:11px;color:#047857;margin-top:4px;font-weight:700">Everyone done 🎉</div>') + '</div>'
      + '<div style="text-align:right;font-weight:800;font-size:16px;color:' + (b.pct === 100 ? '#047857' : '#111827') + '">' + b.pct + '%</div></div>').join('')
    + '</div>';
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
