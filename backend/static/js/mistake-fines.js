// pt.595 — Ticketing Dashboard · Mistake fines: free warnings for good, then fines off the month's incentive (the rest carries
// to next month) · settings · waive one mistake · Excel · the Tuesday 10:00 e-mail + WhatsApp to every store head (preview / send me a sample)
// · pt.605 fines report (store-wise / employee-wise, a range of months, Excel).
const _MF_KIND = {warning: ['Warning', '#92400E', '#FEF3C7'], fine: ['Fine', '#B91C1C', '#FEE2E2'], before_fines: ['Before fines started', '#475569', '#F1F5F9'],
  waived: ['Waived', '#047857', '#D1FAE5'], not_counted: ['Not counted', '#64748B', '#F1F5F9'], no_confirm: ['Not confirmed', '#B91C1C', '#FEE2E2'],
  same_mistake: ['Same mistake — counted once', '#475569', '#E0E7FF']};
function _mfAed(v) { return v == null ? '—' : 'AED ' + Number(v).toLocaleString('en-US', {maximumFractionDigits: 2}); }
function _mfDd(s) { return s ? String(s).slice(8, 10) + '/' + String(s).slice(5, 7) + '/' + String(s).slice(0, 4) : ''; }
function _mfQ() {
  const v = (document.getElementById('tk-fine-month') || {}).value || '';
  return v ? '?year=' + v.slice(0, 4) + '&month=' + parseInt(v.slice(5, 7), 10) : '';
}
function _mfMsg(text, ok) {
  const m = document.getElementById('tk-fine-msg'); if (!m) return;
  m.style.display = text ? '' : 'none';
  m.style.cssText += ';padding:8px 12px;border-radius:8px;font-size:12.5px;font-weight:600;margin-bottom:10px;background:' + (ok ? '#ECFDF5;color:#065F46' : '#FEF2F2;color:#B91C1C');
  m.textContent = text || '';
}

async function tkFines() {
  const card = document.getElementById('tk-fine-card'), out = document.getElementById('tk-fine');
  if (!card || !out) return;
  try {
    const [r, rs] = await Promise.all([fetch(API + '/mistake-fines/month' + _mfQ(), {cache: 'no-store'}), fetch(API + '/mistake-fines/settings', {cache: 'no-store'})]);
    if (r.status === 403) { card.remove(); return; }
    const d = await r.json().catch(() => ({})), s = rs.ok ? await rs.json() : {};
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    card.style.display = '';
    const mi = document.getElementById('tk-fine-month'); if (mi && !mi.value) mi.value = d.month;
    out.innerHTML = _mfHtml(d, s);
  } catch (e) { card.style.display = ''; out.innerHTML = '<p style="color:#B91C1C" data-testid="tk-fine-error">' + _ebEsc(e.message) + '</p>'; }
}

function _mfHtml(d, s) {
  const t = d.totals || {}, rows = d.rows || [];
  let h = '<div id="tk-fine-msg" data-testid="tk-fine-msg" style="display:none"></div>';
  h += '<p data-testid="tk-fine-policy" style="font-size:12.5px;color:#4B5563;margin:0 0 12px">' + _ebEsc(d.policy) + (s.fines_from ? ' Fines count from ' + _mfDd(s.fines_from) + '.' : '') + (s.enabled === false ? ' <b style="color:#B91C1C">Fines are switched off.</b>' : '') + '</p>';
  h += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:14px">';
  [['People with mistakes', rows.length, '#C04365', '#FDF2F5', 'people'], ['Fines due', _mfAed(t.fines), '#B91C1C', '#FEF2F2', 'fines'], ['Taken from incentives', _mfAed(t.deducted), '#047857', '#ECFDF5', 'deducted'], ['Carried to next month', _mfAed(t.carried_out), '#B45309', '#FFFBEB', 'carried']].forEach(([l, v, c, bg, k]) => {
    h += '<div style="padding:12px 14px;background:' + bg + ';border-radius:10px" data-testid="tk-fine-stat-' + k + '"><div style="font-size:18px;font-weight:800;color:' + c + '">' + v + '</div><div style="font-size:11.5px;color:#6B7280">' + l + '</div></div>';
  });
  h += '</div>';
  if (!rows.length) h += '<p data-testid="tk-fine-empty" style="color:#888;font-size:13px">No mistakes and nothing carried in ' + _ebEsc(d.month) + '.</p>';
  else {
    h += '<div style="overflow:auto"><table data-testid="tk-fine-table" style="width:100%;font-size:12.5px"><tr><th>Staff</th><th>Store</th><th>Mistakes<br><span style="font-weight:400">month / all</span></th><th>Warnings left</th><th>Fines</th><th>Carried in</th><th>Incentive</th><th>Taken</th><th>Carries on</th><th>Net</th><th>This month\'s tickets</th></tr>';
    rows.forEach(r => {
      const chips = (r.month_entries || []).map(e => {
        const [l, c, bg] = _MF_KIND[e.kind] || _MF_KIND.not_counted;
        const ref = e.ref || e.ticket_id;
        const act = d.can_edit ? (e.kind === 'waived' ? ' <a href="#" data-testid="tk-fine-unwaive-' + _ebEsc(ref) + '" onclick="tkFineUnwaive(' + _catArg(ref) + ');return false;" style="color:#1D4ED8">undo</a>' : ' <a href="#" data-testid="tk-fine-waive-' + _ebEsc(ref) + '" onclick="tkFineWaive(' + _catArg(ref) + ');return false;" style="color:#1D4ED8">waive</a>') : '';
        return '<div style="white-space:nowrap;margin:2px 0"><a href="#" onclick="tkOpen(' + _catArg(e.ticket_id) + ');return false;" style="color:#C04365;font-weight:700">' + _ebEsc(e.ticket_id) + '</a> <span style="background:' + bg + ';color:' + c + ';border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700"' + (e.same_as ? ' title="Same wrong Cash / Card entry as ' + _ebEsc(e.same_as) + '"' : '') + '>' + (e.kind === 'fine' ? _mfAed(e.amount) : e.kind === 'no_confirm' ? 'Not confirmed ' + _mfAed(e.amount) : l + (e.kind === 'warning' ? ' ' + e.n : '') + (e.same_as ? ' (' + _ebEsc(e.same_as) + ')' : '')) + '</span>' + act + '</div>';
      }).join('');
      h += '<tr data-testid="tk-fine-row-' + _ebEsc(r.employee_id) + '"><td><b>' + _ebEsc(r.name) + '</b> <span style="color:#9CA3AF">(' + _ebEsc(r.employee_id) + ')</span><div style="font-size:11px;color:#6B7280">' + _ebEsc(r.designation || '') + '</div></td><td>' + _ebEsc(r.store) + '</td>'
        + '<td>' + r.month_mistakes + ' / ' + r.mistakes + '</td><td style="color:' + (r.warnings_left ? '#92400E' : '#B91C1C') + ';font-weight:700">' + r.warnings_left + '</td>'
        + '<td>' + _mfAed(r.b_fines) + '</td><td>' + (r.b_carried_in ? _mfAed(r.b_carried_in) : '—') + '</td><td>' + _mfAed(r.b_incentive) + '</td><td style="color:#047857;font-weight:700">' + _mfAed(r.b_deducted) + '</td>'
        + '<td style="color:' + (r.b_carried_out ? '#B45309' : '#9CA3AF') + ';font-weight:700">' + _mfAed(r.b_carried_out) + '</td><td>' + _mfAed(r.b_net) + '</td><td>' + chips + '</td></tr>';
    });
    h += '</table></div>';
  }
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px"><button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="tkFineExcel()" data-testid="tk-fine-excel">⬇ Excel for payroll</button>';
  if (d.can_edit) h += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="tkFineMailPreview()" data-testid="tk-fine-mail-preview">✉ Tuesday 10:00 store e-mails — preview</button>'
    + '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="tkFineSummaryPreview()" data-testid="tk-fine-summary-preview">✉ All-stores e-mail (Monday 10:00) — preview</button>';
  h += '</div>';
  if (d.can_edit) h += '<div id="tk-fine-mail" data-testid="tk-fine-mail" style="margin-top:10px"></div>' + _mfSettingsHtml(s);
  return h;
}

function _mfSettingsHtml(s) {
  const lbl = (l, x) => '<label style="display:flex;flex-direction:column;gap:3px;font-size:11.5px;color:#475569;font-weight:600">' + l + x + '</label>';
  const inp = (id, v, type, extra) => '<input id="' + id + '" data-testid="' + id + '" type="' + type + '" value="' + _ebEsc(v == null ? '' : v) + '" ' + (extra || '') + ' style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12.5px;width:140px">';
  const chk = (id, on, l) => '<label style="font-size:12px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="' + id + '" data-testid="' + id + '"' + (on ? ' checked' : '') + '> ' + l + '</label>';
  let h = '<details style="margin-top:14px;border-top:1px dashed #E2E8F0;padding-top:10px" data-testid="tk-fine-settings"><summary style="cursor:pointer;font-weight:700;color:#C04365;font-size:13px">Fine settings</summary>';
  h += '<div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-top:10px">';
  h += chk('mf-enabled', s.enabled !== false, 'Fines on');
  h += lbl('Free warnings (for good)', inp('mf-free', s.free_warnings, 'number', 'min="0" max="20"'));
  h += lbl('Fine type', '<select id="mf-mode" data-testid="mf-mode" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12.5px"><option value="increasing"' + (s.mode === 'increasing' ? ' selected' : '') + '>Goes up each time</option><option value="flat"' + (s.mode === 'flat' ? ' selected' : '') + '>Same every time</option></select>');
  h += lbl('First fine (AED)', inp('mf-first', s.first_fine, 'number', 'min="0" max="10000"'));
  h += lbl('Goes up by (AED)', inp('mf-step', s.step, 'number', 'min="0" max="10000"'));
  h += lbl('Highest fine (AED, 0 = no cap)', inp('mf-max', s.max_fine, 'number', 'min="0" max="10000"'));
  h += lbl('Fines count from', inp('mf-fines-from', s.fines_from, 'date'));
  h += lbl('Ignore mistakes before (blank = all)', inp('mf-count-from', s.count_from, 'date'));
  h += '</div><div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-top:12px">';
  h += chk('mf-weekly', s.weekly_email !== false, 'Tuesday e-mail + WhatsApp to every store head');
  h += lbl('Send from (UAE hour, Tuesday)', inp('mf-hour', s.weekly_hour_uae, 'number', 'min="6" max="20"'));
  h += chk('mf-zero', s.weekly_send_when_zero !== false, 'Also send when a store had no mistakes');
  h += chk('mf-to-store', s.weekly_to_store !== false, 'Also to the store mailbox');
  h += '</div><div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-top:12px">';
  h += lbl('All stores together — people (employee IDs)', '<input id="mf-summary" data-testid="mf-summary" data-keep-case="1" value="' + _ebEsc((s.summary_ids || []).join(', ')) + '" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12.5px;width:240px;text-transform:none"><span style="font-weight:400;color:#64748B">' + _ebEsc((s.summary_people || []).map(p => p.name.split(' ')[0]).join(', ')) + '</span>');
  h += lbl('…sent at (UAE hour, Monday)', inp('mf-summary-hour', s.summary_hour_uae, 'number', 'min="6" max="20"'));
  h += '</div><div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin-top:12px">';
  h += chk('mf-alert-staff', s.alert_staff !== false, 'WhatsApp + app message to the staff member on every mistake (n of the allowed, no amounts)');
  h += chk('mf-alert-head', s.alert_head !== false, 'WhatsApp + bell to the store head (warning / fine)');
  h += lbl('…for mistakes from', inp('mf-alert-from', s.alert_from, 'date'));
  h += '</div><div style="margin-top:12px;display:flex;gap:10px;align-items:center"><button class="btn btn-primary" style="font-size:12.5px;padding:7px 16px" onclick="tkFineSave()" data-testid="mf-save">Save fine settings</button>'
    + '<span style="font-size:11.5px;color:#94A3B8">' + (s.updated_by_name ? 'Last changed by ' + _ebEsc(s.updated_by_name) + ' · ' + fmtDate(s.updated_at) : '') + (s.weekly_last_week ? ' · store e-mails last sent for ' + _ebEsc(s.weekly_last_week) : '') + (s.summary_last_week ? ' · all-stores e-mail for ' + _ebEsc(s.summary_last_week) : '') + '</span></div></details>';
  return h;
}

async function tkFineSave() {
  const v = id => (document.getElementById(id) || {}).value;
  const c = id => !!(document.getElementById(id) || {}).checked;
  const body = {enabled: c('mf-enabled'), free_warnings: parseInt(v('mf-free'), 10), mode: v('mf-mode'), first_fine: parseFloat(v('mf-first')), step: parseFloat(v('mf-step')) || 0,
    max_fine: parseFloat(v('mf-max')) || 0, fines_from: v('mf-fines-from') || null, count_from: v('mf-count-from') || null,
    weekly_email: c('mf-weekly'), weekly_hour_uae: parseInt(v('mf-hour'), 10), weekly_send_when_zero: c('mf-zero'), weekly_to_store: c('mf-to-store'),
    summary_ids: (v('mf-summary') || '').split(',').map(x => x.trim().split(/[\s-]/)[0]).filter(Boolean), summary_hour_uae: parseInt(v('mf-summary-hour'), 10),
    alert_staff: c('mf-alert-staff'), alert_head: c('mf-alert-head'), alert_from: v('mf-alert-from') || null};
  try {
    const r = await fetch(API + '/mistake-fines/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkFines(); _mfMsg('✓ Fine settings saved — ' + d.policy, true);
  } catch (e) { _mfMsg('Not saved: ' + e.message, false); }
}

async function tkFineWaive(id) {
  const reason = prompt('Waive ' + id + '? It will no longer count for warnings or fines. Reason (required):');
  if (!reason || !reason.trim()) return;
  try {
    const r = await fetch(API + '/mistake-fines/waive/' + encodeURIComponent(id), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({reason: reason.trim()})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkFines(); _mfMsg(d.message, true);
  } catch (e) { _mfMsg('Not waived: ' + e.message, false); }
}

async function tkFineUnwaive(id) {
  if (!confirm('Undo the waiver on ' + id + '? The mistake counts again.')) return;
  try {
    const r = await fetch(API + '/mistake-fines/unwaive/' + encodeURIComponent(id), {method: 'POST'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkFines(); _mfMsg(d.message, true);
  } catch (e) { _mfMsg('Not changed: ' + e.message, false); }
}

async function tkFineExcel() {
  try {
    const r = await fetch(API + '/mistake-fines/month.xlsx' + _mfQ());
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const blob = await r.blob();
    const name = ((r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/) || [])[1] || 'mistake-fines.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { _mfMsg('Excel download failed: ' + e.message, false); }
}

async function tkFineMailPreview() {
  const box = document.getElementById('tk-fine-mail'); if (!box) return;
  box.innerHTML = '<p style="color:#888;font-size:12.5px">Working…</p>';
  try {
    const r = await fetch(API + '/mistake-fines/weekly/run-now', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({dry_run: true})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div style="font-size:12px;color:#475569;margin-bottom:6px">Preview for ' + _ebEsc(d.week) + ' (last Monday – Sunday, sent Tuesday 10:00 by e-mail + WhatsApp to the head) — nothing was sent.</div><table data-testid="tk-fine-mail-table" style="width:100%;font-size:12.5px"><tr><th>Store</th><th>Store head</th><th>Goes to (store + head)</th><th>Mistakes</th><th>E-mail</th><th>WhatsApp</th><th></th></tr>';
    (d.rows || []).forEach(x => {
      h += '<tr data-testid="tk-fine-mail-row-' + _ebEsc(x.store) + '"><td><b>' + _ebEsc(x.store) + '</b></td><td>' + _ebEsc(x.head || '—') + '</td><td>' + _ebEsc(x.to || '—') + '</td><td>' + x.mistakes + '</td><td style="color:' + (x.status === 'would send' ? '#047857' : '#B45309') + '">' + _ebEsc(x.status) + '</td><td>' + _ebEsc(x.whatsapp || '—') + '</td>'
        + '<td style="white-space:nowrap"><a href="#" onclick="tkFineMailView(' + _catArg(x.store) + ');return false;" data-testid="tk-fine-mail-view-' + _ebEsc(x.store) + '">View</a> · <a href="#" onclick="tkFineMailMe(' + _catArg(x.store) + ');return false;" data-testid="tk-fine-mail-me-' + _ebEsc(x.store) + '">Send me this</a></td></tr>';
    });
    box.innerHTML = h + '</table><div id="tk-fine-mail-view" style="margin-top:8px"></div>';
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C;font-size:12.5px">' + _ebEsc(e.message) + '</p>'; }
}

async function tkFineMailView(store) {
  const v = document.getElementById('tk-fine-mail-view'); if (!v) return;
  try {
    const r = await fetch(API + '/mistake-fines/weekly/preview/' + encodeURIComponent(store), {cache: 'no-store'});
    const html = await r.text();
    if (!r.ok) throw new Error('HTTP ' + r.status);
    v.innerHTML = '';
    const f = document.createElement('iframe'); f.setAttribute('data-testid', 'tk-fine-mail-frame');
    f.style.cssText = 'width:100%;height:420px;border:1px solid #E5E7EB;border-radius:8px;background:#fff'; f.srcdoc = html; v.appendChild(f);
  } catch (e) { v.innerHTML = '<p style="color:#B91C1C;font-size:12.5px">' + _ebEsc(e.message) + '</p>'; }
}

async function tkFineMailMe(store) {
  if (!confirm('Send ' + store + '\'s Tuesday e-mail to your own e-mail now (the store head does not get it)?')) return;
  try {
    const r = await fetch(API + '/mistake-fines/weekly/run-now', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({dry_run: false, to_me: true, store})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    const x = (d.rows || [])[0] || {};
    _mfMsg(store + ' e-mail → ' + (x.to || '—') + ' · ' + (x.status === 'suppressed' ? 'suppressed (preview server sends no e-mail)' : x.status), x.status === 'sent' || x.status === 'suppressed');
  } catch (e) { _mfMsg('Not sent: ' + e.message, false); }
}

async function tkFineSummaryPreview() {
  const box = document.getElementById('tk-fine-mail'); if (!box) return;
  box.innerHTML = '<p style="color:#888;font-size:12.5px">Working…</p>';
  try {
    const r = await fetch(API + '/mistake-fines/weekly/run-now', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({dry_run: true, summary: true})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div style="font-size:12px;color:#475569;margin-bottom:6px">All stores together for ' + _ebEsc(d.week) + ' · ' + d.mistakes + ' mistakes — a separate e-mail to each person, Monday 10:00. Nothing was sent.</div><table data-testid="tk-fine-summary-table" style="width:100%;font-size:12.5px"><tr><th>Person</th><th>Official e-mail</th><th>Status</th></tr>';
    (d.rows || []).forEach(x => { h += '<tr data-testid="tk-fine-summary-row-' + _ebEsc(x.employee_id) + '"><td><b>' + _ebEsc(x.name) + '</b> (' + _ebEsc(x.employee_id) + ')</td><td>' + _ebEsc(x.to || '—') + '</td><td style="color:' + (x.status === 'would send' ? '#047857' : '#B45309') + '">' + _ebEsc(x.status) + '</td></tr>'; });
    box.innerHTML = h + '</table><div style="margin-top:6px"><a href="#" onclick="tkFineMailView(\'_ALL\');return false;" data-testid="tk-fine-summary-view">View the all-stores e-mail</a></div><div id="tk-fine-mail-view" style="margin-top:8px"></div>';
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C;font-size:12.5px">' + _ebEsc(e.message) + '</p>'; }
}

// pt.605 — Fines report: store-wise and employee-wise over a range of months (fines, taken from incentives, still to recover) + Excel.
function _frQ() {
  const g = (id) => (document.getElementById(id) || {}).value || '';
  return '?from_month=' + encodeURIComponent(g('tk-frep-from')) + '&to_month=' + encodeURIComponent(g('tk-frep-to')) + '&store=' + encodeURIComponent(g('tk-frep-store'));
}
async function tkFineReport() {
  const card = document.getElementById('tk-frep-card'), out = document.getElementById('tk-frep');
  if (!card || !out) return;
  try {
    const r = await fetch(API + '/mistake-fines/report' + _frQ(), {cache: 'no-store'});
    if (r.status === 403) { card.remove(); return; }
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    card.style.display = '';
    const f = document.getElementById('tk-frep-from'), t = document.getElementById('tk-frep-to'), sel = document.getElementById('tk-frep-store');
    if (f && !f.value) f.value = d.from_month;
    if (t && !t.value) t.value = d.to_month;
    if (sel) {
      const keep = sel.value;
      sel.innerHTML = '<option value="">All stores</option>' + (d.stores || []).map(s => '<option value="' + _ebEsc(s) + '"' + (s === keep ? ' selected' : '') + '>' + _ebEsc(s) + '</option>').join('');
    }
    out.innerHTML = _frHtml(d);
  } catch (e) { card.style.display = ''; out.innerHTML = '<p style="color:#B91C1C" data-testid="tk-frep-error">' + _ebEsc(e.message) + '</p>'; }
}
function _frHtml(d) {
  const t = d.totals || {};
  let h = '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:14px">';
  [['Mistakes', t.mistakes, '#C04365', '#FDF2F5', 'mistakes'], ['Fines', t.fines_count, '#B91C1C', '#FEF2F2', 'count'], ['Fines total', _mfAed(t.fines), '#B91C1C', '#FEF2F2', 'fines'],
   ['Taken from incentives', _mfAed(t.collected), '#047857', '#ECFDF5', 'collected'], ['Still to recover', _mfAed(t.outstanding), '#B45309', '#FFFBEB', 'outstanding']].forEach(([l, v, c, bg, k]) => {
    h += '<div style="padding:12px 14px;background:' + bg + ';border-radius:10px" data-testid="tk-frep-stat-' + k + '"><div style="font-size:18px;font-weight:800;color:' + c + '">' + v + '</div><div style="font-size:11.5px;color:#6B7280">' + l + '</div></div>';
  });
  h += '</div>';
  const bs = d.by_store || [], be = d.by_employee || [];
  if (!be.length) return h + '<p data-testid="tk-frep-empty" style="color:#888;font-size:13px">No mistakes or fines from ' + _ebEsc(d.from_month) + ' to ' + _ebEsc(d.to_month) + '.</p>' + _frBtn();
  h += '<h4 style="margin:4px 0 6px;color:#9F1239">Store-wise</h4><div style="overflow:auto"><table data-testid="tk-frep-stores" style="width:100%;font-size:12.5px"><tr><th>Store</th><th>Staff with mistakes</th><th>Staff fined</th><th>Mistakes</th><th>Fines</th><th>Fines total</th><th>Taken from incentives</th><th>Still to recover</th></tr>';
  bs.forEach(b => { h += '<tr data-testid="tk-frep-store-' + _ebEsc(b.store) + '"><td><b>' + _ebEsc(b.store) + '</b></td><td>' + b.people + '</td><td>' + b.people_fined + '</td><td>' + b.mistakes + '</td><td>' + b.fines_count + '</td><td style="font-weight:700;color:#B91C1C">' + _mfAed(b.fines) + '</td><td style="color:#047857;font-weight:700">' + _mfAed(b.collected) + '</td><td style="color:#B45309;font-weight:700">' + _mfAed(b.outstanding) + '</td></tr>'; });
  h += '<tr style="background:#F8FAFC;font-weight:800" data-testid="tk-frep-store-total"><td>Total</td><td>' + bs.reduce((a, b) => a + b.people, 0) + '</td><td>' + bs.reduce((a, b) => a + b.people_fined, 0) + '</td><td>' + t.mistakes + '</td><td>' + t.fines_count + '</td><td>' + _mfAed(t.fines) + '</td><td>' + _mfAed(t.collected) + '</td><td>' + _mfAed(t.outstanding) + '</td></tr></table></div>';
  h += '<h4 style="margin:14px 0 6px;color:#9F1239">Employee-wise</h4><div style="overflow:auto"><table data-testid="tk-frep-emps" style="width:100%;font-size:12.5px"><tr><th>Staff</th><th>Store</th><th>Mistakes</th><th>Within allowed</th><th>Fines</th><th>Fines total</th><th>Taken from incentives</th><th>Still to recover</th><th>Waived</th></tr>';
  be.forEach(r => { h += '<tr data-testid="tk-frep-emp-' + _ebEsc(r.employee_id) + '"><td><b>' + _ebEsc(r.name) + '</b> <span style="color:#9CA3AF">(' + _ebEsc(r.employee_id) + ')</span><div style="font-size:11px;color:#6B7280">' + _ebEsc(r.designation || '') + '</div></td><td>' + _ebEsc(r.store) + '</td><td>' + r.mistakes + '</td><td>' + r.warnings + '</td><td>' + r.fines_count + '</td><td style="font-weight:700;color:#B91C1C">' + _mfAed(r.fines) + '</td><td style="color:#047857;font-weight:700">' + _mfAed(r.collected) + '</td><td style="color:' + (r.outstanding ? '#B45309' : '#9CA3AF') + ';font-weight:700">' + _mfAed(r.outstanding) + '</td><td>' + (r.waived || '—') + '</td></tr>'; });
  return h + '</table></div>' + _frBtn();
}
function _frBtn() {
  return '<div style="margin-top:12px"><button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="tkFineReportExcel()" data-testid="tk-frep-excel">⬇ Excel — store-wise, employee-wise, every fine</button></div>';
}
async function tkFineReportExcel() {
  try {
    const r = await fetch(API + '/mistake-fines/report.xlsx' + _frQ());
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const blob = await r.blob();
    const name = ((r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/) || [])[1] || 'fines-report.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { alert('Excel download failed: ' + e.message); }
}
