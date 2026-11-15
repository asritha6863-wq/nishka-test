// pt.523 — Monthly Attendance Sheet (salary): employees × days, codes from punches / leave / week offs / holidays, HR edits, lock, Excel
window._as = window._as || { month: '', branch: '', q: '', code: '', day: '', data: null, edit: null };
const _AS_COLORS = { P: '#DCFCE7', HD: '#FEF9C3', A: '#FEE2E2', WO: '#E0E7FF', H: '#F3E8FF', AL: '#CFFAFE', SL: '#FFEDD5', UL: '#FECACA', OL: '#E0F2FE', '-': '#F9FAFB', '': '#FFFFFF' };
const _AS_TOT = ['P', 'A', 'WO', 'H', 'AL', 'SL', 'UL', 'HD', 'OL'];
function _asEsc(x) { return String(x == null ? '' : x).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function _asThisMonth() { const d = new Date(Date.now() + 4 * 3600e3); return d.toISOString().slice(0, 7); }

async function renderAttendanceSheet(container) {
  const st = window._as;
  st.month = st.month || _asThisMonth();
  const inp = 'padding:7px 10px;border:1px solid #d1d5db;border-radius:8px;font-size:13px';
  container.innerHTML = `<div style="padding:24px" data-testid="attendance-sheet-page">
    <h2 style="margin-bottom:4px">Monthly Attendance Sheet</h2>
    <p style="color:#666;margin-bottom:16px;font-size:13px">Every day of the month for every employee — filled from machine / app punches, approved leave, duty-roster week offs and the Holiday Master. Click a day to change it (HR, Super Admin, 007). Payroll Processing uses these totals.</p>
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px">
      <input type="month" id="as-month" data-testid="as-month" value="${st.month}" style="${inp}" onchange="window._as.month=this.value;asLoad()">
      <select id="as-branch" data-testid="as-branch" style="${inp}" onchange="window._as.branch=this.value;asLoad()"><option value="">All branches</option></select>
      <input id="as-search" data-testid="as-search" placeholder="Search name, ID or Punch ID" value="${_asEsc(st.q)}" style="${inp};min-width:220px" oninput="window._as.q=this.value;asRender()">
      <select id="as-code" data-testid="as-code" style="${inp}" onchange="window._as.code=this.value;asRender()"><option value="">Any status</option></select>
      <select id="as-day" data-testid="as-day" style="${inp}" onchange="window._as.day=this.value;asRender()"><option value="">on any day</option></select>
      ${(((currentUser && currentUser.held_actions) || {}).attendance_sheet || []).includes('export') ? `<button data-testid="as-export" onclick="asExport()" style="${inp};background:#166534;color:#fff;border-color:#166534;cursor:pointer">Download to Excel</button>` : ''}
      <button data-testid="as-late-rules" onclick="asLateRules()" style="${inp};background:#fff;cursor:pointer">Late rules</button>
      <span id="as-lock-area"></span>
    </div>
    <div id="as-legend" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;font-size:12px"></div>
    <div id="as-body"><p style="color:#666">Loading…</p></div>
    <div id="as-editor"></div>
  </div>`;
  await asLoad();
}

async function asLoad() {
  const st = window._as, body = document.getElementById('as-body');
  if (!body) return;
  body.innerHTML = '<p style="color:#666">Loading…</p>';
  try {
    const r = await fetch(`/api/attendance-sheet?month=${encodeURIComponent(st.month)}${st.branch ? '&branch=' + encodeURIComponent(st.branch) : ''}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    st.data = d;
    document.getElementById('as-branch').innerHTML = '<option value="">All branches</option>' + d.branches.map(b => `<option ${b === st.branch ? 'selected' : ''}>${_asEsc(b)}</option>`).join('');
    document.getElementById('as-code').innerHTML = '<option value="">Any status</option>' + Object.entries(d.codes).map(([k, v]) => `<option value="${k}" ${k === st.code ? 'selected' : ''}>${k} · ${_asEsc(v)}</option>`).join('');
    if (st.day && !d.days.includes(st.day)) st.day = '';
    document.getElementById('as-day').innerHTML = '<option value="">on any day</option>' + d.days.map(x => `<option value="${x}" ${x === st.day ? 'selected' : ''}>on ${x.slice(8)}/${x.slice(5, 7)}</option>`).join('');
    document.getElementById('as-legend').innerHTML = Object.entries(d.codes).map(([k, v]) => `<span style="background:${_AS_COLORS[k]};border:1px solid #e5e7eb;border-radius:6px;padding:2px 8px"><b>${k}</b> ${_asEsc(v)}</span>`).join('') +
      '<span style="color:#6b7280;padding:2px 4px">· purple dot = changed by HR · orange corner = late check-in · hover a day for times</span>';
    asLockArea();
    asRender();
  } catch (e) { body.innerHTML = '<p style="color:#b91c1c" data-testid="as-error">Could not load the sheet: ' + _asEsc(e.message) + '</p>'; }
}

function asLockArea() {
  const d = window._as.data, a = document.getElementById('as-lock-area');
  if (!a || !d) return;
  const L = d.lock || {};
  const btn = 'padding:7px 12px;border-radius:8px;font-size:13px;cursor:pointer;border:1px solid ';
  a.innerHTML = L.locked
    ? `<span data-testid="as-locked" style="background:#FEF2F2;color:#991B1B;border:1px solid #FECACA;border-radius:8px;padding:6px 10px;font-size:13px">🔒 Locked by ${_asEsc(L.by_name || '')}</span>` +
      (d.can_unlock ? ` <button data-testid="as-unlock" onclick="asLock(false)" style="${btn}#d1d5db;background:#fff">Unlock</button>` : '')
    : (d.can_lock ? `<button data-testid="as-lock" onclick="asLock(true)" style="${btn}#991B1B;background:#991B1B;color:#fff">Lock month (salary done)</button>` : '');
}

async function asLock(locked) {
  const st = window._as;
  if (locked && !confirm(`Lock ${st.month}? Nobody can change its days until Super Admin or 007 unlocks it.`)) return;
  const note = locked ? '' : prompt('Reason for unlocking (optional):');
  if (note === null) return;
  const r = await fetch('/api/attendance-sheet/lock', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ month: st.month, locked, note }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not change the lock'); return; }
  st.data.lock = d;
  asLockArea(); asRender();
}

function asRows() {
  const st = window._as, d = st.data, q = (st.q || '').trim().toLowerCase();
  return d.rows.filter(r => {
    if (q && ![r.employee_id, r.name, r.punch_id, r.designation].some(v => String(v || '').toLowerCase().includes(q))) return false;
    if (st.code) return st.day ? (r.cells[st.day] || {}).c === st.code : Object.values(r.cells).some(c => c.c === st.code);
    return true;
  });
}

function _asTip(c) {
  const t = [];
  if (c.i || c.o) t.push(`${c.i || '--'} – ${c.o || '--'}${c.h ? ' · ' + c.h + 'h' : ''}`);
  if (c.l) t.push(`Late ${c.l} min (start ${c.s})${c.lc ? '' : ' — within the monthly allowance'}`);
  if (c.w) t.push(c.w);
  if (c.e) t.push(`Changed by ${c.by || 'HR'} (automatic: ${c.a || 'blank'})${c.n ? ' — ' + c.n : ''}`);
  return t.join('\n');
}

function asRender() {
  const st = window._as, d = st.data, body = document.getElementById('as-body');
  if (!body || !d) return;
  const rows = asRows(), locked = (d.lock || {}).locked, edit = d.can_edit && !locked;
  const th = 'position:sticky;top:0;background:#f9fafb;z-index:2;padding:6px 4px;border-bottom:2px solid #e5e7eb;font-size:11px;white-space:nowrap';
  const s1 = 'position:sticky;left:0;background:#fff;z-index:1', s2 = 'position:sticky;left:52px;background:#fff;z-index:1';
  const dows = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
  const absentees = rows.filter(r => r.totals.A > 0).length, noPunch = rows.filter(r => r.no_punch).length;
  let h = `<div style="display:flex;gap:14px;flex-wrap:wrap;font-size:13px;margin-bottom:8px" data-testid="as-count"><span><b>${rows.length}</b> employees${rows.length !== d.rows.length ? ` (of ${d.rows.length})` : ''}</span>
    ${absentees ? `<span style="color:#991B1B" data-testid="as-absent-count"><b>${absentees}</b> with absences — review before salary</span>` : ''}
    ${noPunch ? `<span style="color:#B45309" data-testid="as-nopunch-count">⚠ <b>${noPunch}</b> with no punch at all this month — check their Punch ID</span>` : ''}</div>`;
  h += '<div style="overflow:auto;max-height:70vh;border:1px solid #e5e7eb;border-radius:10px"><table style="border-collapse:separate;border-spacing:0;font-size:12px" data-testid="as-table"><thead><tr>';
  h += `<th style="${th};${s1};z-index:3;min-width:52px;text-align:left">ID</th><th style="${th};${s2};z-index:3;min-width:190px;text-align:left">Name · Punch ID · Branch</th>`;
  for (const x of d.days) { const wd = new Date(x + 'T00:00:00Z').getUTCDay(); h += `<th style="${th};min-width:30px;${wd === 0 ? 'color:#b91c1c' : ''}">${+x.slice(8)}<div style="font-weight:400;color:#9ca3af">${dows[wd]}</div></th>`; }
  for (const k of _AS_TOT) h += `<th style="${th};min-width:30px;background:#f3f4f6">${k}</th>`;
  h += `<th style="${th};background:#DCFCE7">Paid</th><th style="${th};background:#FEE2E2">Unpaid</th><th style="${th};background:#FFEDD5" title="Late check-ins (counted after the monthly allowance)">Late</th><th style="${th};background:#FFEDD5">Late min</th></tr></thead><tbody>`;
  for (const r of rows) {
    h += `<tr data-testid="as-row-${_asEsc(r.employee_id)}"><td style="${s1};padding:4px 6px;border-bottom:1px solid #f3f4f6;font-weight:600">${_asEsc(r.employee_id)}</td>
      <td style="${s2};padding:4px 6px;border-bottom:1px solid #f3f4f6;white-space:nowrap">${_asEsc(r.name)}${r.no_punch ? ' <span title="No punch at all this month — check the Punch ID" style="color:#B45309">⚠</span>' : ''}${d.can_edit ? ` <button data-testid="as-exempt-${_asEsc(r.employee_id)}" onclick="asExempt('${_asEsc(r.employee_id)}', ${!r.exempt})" title="${r.exempt ? 'No punch needed — click to require punching again' : 'Mark as no punch needed (owner / partner)'}" style="font-size:9px;padding:0 5px;border-radius:9px;cursor:pointer;border:1px solid ${r.exempt ? '#7C3AED;background:#F5F3FF;color:#6D28D9' : '#e5e7eb;background:#fff;color:#9ca3af'}">${r.exempt ? 'no punch needed' : 'punch'}</button>` : ''}<div style="font-size:10px;color:#9ca3af">${r.punch_id && r.punch_id !== r.employee_id ? 'Punch ' + _asEsc(r.punch_id) + ' · ' : ''}${_asEsc(r.branch)}</div></td>`;
    for (const x of d.days) {
      const c = r.cells[x] || { c: '' };
      const dot = (c.e ? '<span style="position:absolute;top:1px;right:2px;width:5px;height:5px;border-radius:50%;background:#7C3AED"></span>' : '') +
        (c.l ? `<span style="position:absolute;left:0;bottom:0;border-left:7px solid ${c.lc ? '#EA580C' : '#FDBA74'};border-top:7px solid transparent"></span>` : '');
      h += `<td data-testid="as-cell-${_asEsc(r.employee_id)}-${x}" title="${_asEsc(_asTip(c))}" ${edit && c.c !== '-' ? `onclick="asOpen('${_asEsc(r.employee_id)}','${x}')"` : ''}
        style="position:relative;text-align:center;padding:4px 2px;border-bottom:1px solid #f3f4f6;border-left:1px solid #f9fafb;background:${_AS_COLORS[c.c] || '#fff'};${edit && c.c !== '-' ? 'cursor:pointer' : ''};font-weight:${c.c === 'A' ? 700 : 500}">${_asEsc(c.c)}${dot}</td>`;
    }
    for (const k of _AS_TOT) h += `<td style="text-align:center;border-bottom:1px solid #f3f4f6;background:#fafafa" data-testid="as-tot-${_asEsc(r.employee_id)}-${k}">${r.totals[k] || ''}</td>`;
    h += `<td style="text-align:center;border-bottom:1px solid #f3f4f6;font-weight:700;color:#166534" data-testid="as-paid-${_asEsc(r.employee_id)}">${r.totals.paid_days}</td><td style="text-align:center;border-bottom:1px solid #f3f4f6;font-weight:700;color:#991B1B" data-testid="as-unpaid-${_asEsc(r.employee_id)}">${r.totals.unpaid_days}</td>
      <td style="text-align:center;border-bottom:1px solid #f3f4f6;color:#C2410C;font-weight:600" data-testid="as-late-${_asEsc(r.employee_id)}" title="${r.totals.late_days} late check-ins, ${r.totals.late_counted} counted">${r.totals.late_counted || ''}</td>
      <td style="text-align:center;border-bottom:1px solid #f3f4f6;color:#9A3412" data-testid="as-latemin-${_asEsc(r.employee_id)}">${r.totals.late_min || ''}</td></tr>`;
  }
  h += `<tr><td style="${s1};padding:4px 6px;font-weight:700;background:#f9fafb" colspan="1"></td><td style="${s2};padding:4px 6px;font-weight:700;background:#f9fafb">Present that day</td>`;
  for (const x of d.days) h += `<td style="text-align:center;background:#f9fafb;font-weight:700;color:#166534" data-testid="as-present-${x}">${rows.filter(r => ['P', 'HD'].includes((r.cells[x] || {}).c)).length || ''}</td>`;
  h += `<td colspan="${_AS_TOT.length + 4}" style="background:#f9fafb"></td></tr></tbody></table></div>`;
  if (!rows.length) h += '<p style="color:#666;padding:16px" data-testid="as-empty">No employees match.</p>';
  body.innerHTML = h;
}

function asOpen(eid, day) {
  const d = window._as.data, r = d.rows.find(x => x.employee_id === eid), c = r.cells[day];
  window._as.edit = { eid, day };
  const ed = document.getElementById('as-editor');
  ed.innerHTML = `<div data-testid="as-editor" style="position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:50;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)asClose()">
    <div style="background:#fff;border-radius:12px;padding:20px;width:380px;max-width:92vw">
      <h3 style="margin:0 0 4px">${_asEsc(r.name)} · ${day.slice(8)}/${day.slice(5, 7)}/${day.slice(0, 4)}</h3>
      <p style="font-size:12px;color:#6b7280;margin:0 0 12px;white-space:pre-line">${_asEsc(_asTip(c) || 'No punches')}${c.e ? '' : '\nAutomatic: ' + (c.a || 'blank')}</p>
      <label style="font-size:12px;color:#374151">Status</label>
      <select id="as-ed-code" data-testid="as-editor-code" style="width:100%;padding:8px;border:1px solid #d1d5db;border-radius:8px;margin:4px 0 10px">
        <option value="">Automatic (${_asEsc(c.a || 'blank')})</option>${Object.entries(d.codes).map(([k, v]) => `<option value="${k}" ${c.e && c.c === k ? 'selected' : ''}>${k} · ${_asEsc(v)}</option>`).join('')}
      </select>
      <label style="font-size:12px;color:#374151">Reason / note</label>
      <input id="as-ed-note" data-testid="as-editor-note" value="${_asEsc(c.n || '')}" placeholder="e.g. forgot to punch, approved by store manager" style="width:100%;padding:8px;border:1px solid #d1d5db;border-radius:8px;margin:4px 0 14px;box-sizing:border-box">
      <div style="display:flex;gap:8px;justify-content:flex-end">
        <button data-testid="as-editor-cancel" onclick="asClose()" style="padding:8px 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;cursor:pointer">Cancel</button>
        <button data-testid="as-editor-save" onclick="asSave()" style="padding:8px 14px;border:none;border-radius:8px;background:#7C3AED;color:#fff;cursor:pointer">Save</button>
      </div></div></div>`;
}
function asClose() { document.getElementById('as-editor').innerHTML = ''; window._as.edit = null; }

async function asSave() {
  const st = window._as, e = st.edit;
  if (!e) return;
  const code = document.getElementById('as-ed-code').value, note = document.getElementById('as-ed-note').value;
  const r = await fetch('/api/attendance-sheet/cell', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: e.eid, date: e.day, code, note }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  const row = st.data.rows.find(x => x.employee_id === e.eid);
  row.cells[e.day] = d.cell; row.totals = d.totals;
  asClose(); asRender();
}

async function asExport() {
  const st = window._as;
  const p = new URLSearchParams({ month: st.month });
  if (st.branch) p.set('branch', st.branch);
  if (st.q) p.set('q', st.q);
  if (st.code) p.set('code', st.code);
  if (st.day) p.set('day', st.day);
  const r = await fetch('/api/attendance-sheet/export?' + p.toString());
  if (!r.ok) { alert('Could not download: HTTP ' + r.status); return; }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(await r.blob());
  a.download = `attendance-${st.month}${st.branch ? '-' + st.branch.replace(/\s+/g, '-').toLowerCase() : ''}.xlsx`;
  document.body.appendChild(a); a.click(); a.remove();
}

async function asExempt(eid, exempt) {
  const r = await fetch('/api/attendance-sheet/exempt', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, exempt }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not change'); return; }
  await asLoad();
}

function asLateRules() {
  const d = window._as.data, L = (d && d.late_settings) || {};
  const inp = 'width:100%;padding:7px;border:1px solid #d1d5db;border-radius:8px;box-sizing:border-box';
  const pairs = (o) => Object.entries(o || {}).map(([k, v]) => `${k} = ${v}`).join('\n');
  document.getElementById('as-editor').innerHTML = `<div data-testid="as-late-modal" style="position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:50;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)asClose()">
    <div style="background:#fff;border-radius:12px;padding:20px;width:460px;max-width:94vw;max-height:90vh;overflow:auto">
      <h3 style="margin:0 0 4px">Late check-in rules</h3>
      <p style="font-size:12px;color:#6b7280;margin:0 0 12px">A check-in after the start time is late from the first minute. Start time = the person's own time, else their roster shift, else their department's time, else HO / store default.</p>
      <div style="display:flex;gap:10px"><label style="flex:1;font-size:12px">HO start<input id="lr-ho" data-testid="lr-ho" type="time" value="${L.ho_start || '09:00'}" style="${inp}"></label>
      <label style="flex:1;font-size:12px">Store start (no roster shift)<input id="lr-store" data-testid="lr-store" type="time" value="${L.store_start || '10:00'}" style="${inp}"></label></div>
      <label style="display:block;font-size:12px;margin-top:10px">Department start times — one per line, e.g. HUMAN RESOURCES = 08:45<textarea id="lr-dept" data-testid="lr-dept" rows="3" style="${inp}">${_asEsc(pairs(L.dept_starts))}</textarea></label>
      <label style="display:block;font-size:12px;margin-top:10px">Person start times — one per line, e.g. 110 = 08:45<textarea id="lr-emp" data-testid="lr-emp" rows="3" style="${inp}">${_asEsc(pairs(L.employee_starts))}</textarea></label>
      <label style="display:block;font-size:12px;margin-top:10px">Monthly late allowance (total minutes forgiven per person per month)<input id="lr-allow" data-testid="lr-allow" type="number" min="0" value="${L.monthly_allowance_min || 0}" style="${inp}"></label>
      <label style="display:flex;gap:8px;align-items:center;font-size:13px;margin-top:12px"><input id="lr-hd" data-testid="lr-hd" type="checkbox" ${L.half_day_on ? 'checked' : ''}> Every <input id="lr-every" data-testid="lr-every" type="number" min="1" max="31" value="${L.half_day_every || 3}" style="width:56px;padding:5px;border:1px solid #d1d5db;border-radius:6px"> counted lates in a month = half day (affects salary)</label>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px">
        <button data-testid="lr-cancel" onclick="asClose()" style="padding:8px 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;cursor:pointer">Cancel</button>
        ${d && d.can_edit ? '<button data-testid="lr-save" onclick="asSaveLate()" style="padding:8px 14px;border:none;border-radius:8px;background:#7C3AED;color:#fff;cursor:pointer">Save</button>' : ''}
      </div></div></div>`;
}

async function asSaveLate() {
  const parse = (id) => Object.fromEntries(document.getElementById(id).value.split('\n').map(l => l.split('=')).filter(p => p.length === 2 && p[0].trim() && p[1].trim()).map(p => [p[0].trim(), p[1].trim()]));
  const body = { ho_start: document.getElementById('lr-ho').value, store_start: document.getElementById('lr-store').value, dept_starts: parse('lr-dept'), employee_starts: parse('lr-emp'),
                 monthly_allowance_min: parseInt(document.getElementById('lr-allow').value || '0', 10), half_day_on: document.getElementById('lr-hd').checked, half_day_every: parseInt(document.getElementById('lr-every').value || '3', 10) };
  const r = await fetch('/api/attendance-sheet/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  asClose();
  await asLoad();
}
