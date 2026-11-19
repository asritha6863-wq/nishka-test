// ==================== STORE LICENCES & RENEWALS (pt.493) ====================
// One company TRN for every store + each store's e-mail, phone, Trade licence, Ejari and labour card
// (number · issue date · expiry date · scanned copy). Renewal alerts start 60 days before expiry and repeat
// at 30 / 14 / 7 days, on the day, then weekly until the new expiry date is entered.

const _bd = { data: null, view: 'table', months: 12 };
const _BD_KINDS = ['trade_licence', 'ejari', 'labour_card'];
const _BD_BTN = 'padding:7px 14px;border-radius:999px;cursor:pointer;font-weight:700;font-size:12px;transition:background-color .15s,transform .15s';

function _bdEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function _bdDate(iso) { if (!iso) return '—'; const p = String(iso).split('-'); return p[2] + '/' + p[1] + '/' + p[0]; }
function _bdErr(msg) { return `<span style="color:#B91C1C">${_bdEsc(msg)}</span>`; }

async function renderBranchDocsCard() { await _bdReload(); }

// pt.494 — own sidebar page: the same renewals as a month-by-month calendar
async function renderLicenceCalendarPage(c) {
  c.innerHTML = `<div style="padding:24px;max-width:1400px">
    <h2 style="margin:0 0 4px;font-size:22px;font-weight:800;color:#1E1B2E"><i class="fas fa-calendar-alt" style="color:#C04365;margin-right:8px"></i>Licence Calendar</h2>
    <p style="margin:0 0 16px;color:#6B7280;font-size:13px">Trade licence, Ejari and labour card expiry dates of every store. Renew at least 2 months before — click a document to update it after renewal.</p>
    <div id="lc-cal" data-testid="lc-cal"></div></div><div id="bd-modal-host"></div>`;
  _bd.view = 'cal';
  await _bdReload();
}

function _bdHost() { return document.getElementById('br-docs-card') || document.getElementById('lc-cal'); }

async function _bdReload() {
  const host = _bdHost();
  if (!host) return;
  host.innerHTML = '<div class="card" style="padding:14px;color:#6B7280">Loading licences…</div>';
  try {
    const r = await fetch(API + '/branch-docs');
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { host.innerHTML = r.status === 403 && host.id === 'br-docs-card' ? '' : `<div class="card" style="padding:14px">${_bdErr(d.detail || 'Could not load licences')}</div>`; return; }
    _bd.data = d;
    _bdRender();
  } catch (e) { host.innerHTML = `<div class="card" style="padding:14px">${_bdErr('Could not load licences: ' + e.message)}</div>`; }
}

function _bdRender() {
  const card = document.getElementById('br-docs-card'), page = document.getElementById('lc-cal');
  if (card) card.innerHTML = _bdCardHtml(_bd.data);
  if (page) page.innerHTML = _bdCardHtml(_bd.data);
}

function _bdSetView(v) { _bd.view = v; _bdRender(); }
function _bdSetMonths(n) { _bd.months = n; _bdRender(); }

function _bdPill(doc) {
  const col = { expired: ['#FEE2E2', '#991B1B'], due: ['#FEF3C7', '#92400E'], ok: ['#DCFCE7', '#166534'], missing: ['#F3F4F6', '#6B7280'] }[doc.status];
  const n = doc.days_left;
  const txt = doc.status === 'missing' ? 'not entered' : n < 0 ? `expired ${-n} d ago` : n === 0 ? 'expires today' : doc.status === 'due' ? `${n} days left — renew` : `${n} days`;
  return `<span style="background:${col[0]};color:${col[1]};border-radius:999px;padding:1px 8px;font-size:10px;font-weight:800;white-space:nowrap">${txt}</span>`;
}

function _bdCell(b, k) {
  const doc = b.docs[k], id = _bdEsc(b.branch_id);
  const clip = doc.has_file && _bd.data.can.edit ? ` <a href="#" onclick="_bdViewFile('${id}','${k}');return false" data-testid="bd-file-${id}-${k}" title="${_bdEsc(doc.file_name || 'copy')}" style="color:#C04365;font-size:10px;font-weight:700;text-decoration:underline;margin-left:4px"><i class="fas fa-paperclip" style="margin-right:2px"></i>view copy</a>` : '';
  const steps = doc.expiry_date && doc.steps_done ? `<div data-testid="bd-cell-steps-${id}-${k}" style="font-size:10px;color:${doc.submitted ? '#166534' : '#6B7280'};font-weight:700;margin-top:3px">${doc.submitted ? '<i class="fas fa-check" style="margin-right:3px"></i>application submitted' : doc.steps_done + '/3 renewal steps done'}</div>` : '';
  return `<td data-testid="bd-cell-${id}-${k}" style="padding:8px 10px;vertical-align:top">
    <div style="font-weight:700;font-size:12px;color:#1E1B2E">${_bdEsc(doc.number || '—')}${clip}</div>
    <div style="font-size:11px;color:#6B7280;margin:2px 0">${doc.expiry_date ? 'expires ' + _bdDate(doc.expiry_date) : ''}</div>${_bdPill(doc)}${steps}</td>`;
}

// pt.495 — renewal checklist (documents prepared · fees paid · application submitted) for the current expiry date
function _bdStepsHtml(b, k) {
  const doc = b.docs[k];
  if (!doc.expiry_date) return '';
  const can = _bd.data.can.edit, id = _bdEsc(b.branch_id), short = { docs_ready: 'Documents', fees_paid: 'Fees paid', submitted: 'Submitted' };
  return `<div data-testid="bd-steps-${id}-${k}" style="display:flex;gap:4px;flex-wrap:wrap;margin-top:5px">${Object.entries(_bd.data.steps).map(([s, label]) => {
    const v = doc.steps[s];
    const tip = v ? `${label} — ${v.by_name || ''} · ${_bdDate((v.at || '').slice(0, 10))}` : label + (can ? ' — click to tick' : '');
    const style = `border-radius:999px;padding:1px 8px;font-size:10px;font-weight:700;border:1px solid ${v ? '#16A34A' : '#D1D5DB'};background:${v ? '#DCFCE7' : '#fff'};color:${v ? '#166534' : '#6B7280'};cursor:${can ? 'pointer' : 'default'};transition:background-color .15s`;
    return `<button type="button" ${can ? `onclick="event.stopPropagation();_bdToggleStep('${id}','${k}','${s}',${!v})"` : 'disabled'} data-testid="bd-step-${id}-${k}-${s}" data-done="${v ? 1 : 0}" title="${_bdEsc(tip)}" style="${style}">${v ? '<i class="fas fa-check" style="margin-right:3px"></i>' : ''}${short[s]}</button>`;
  }).join('')}</div>`;
}

async function _bdToggleStep(branchId, k, step, done) {
  try {
    const r = await fetch(API + '/branch-docs/' + encodeURIComponent(branchId) + '/' + k + '/step', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ step, done }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { alert(d.detail || 'Could not save the step'); return; }
    const i = _bd.data.branches.findIndex(x => x.branch_id === branchId);
    if (i >= 0) _bd.data.branches[i] = d.branch;
    _bdRender();
    const ms = document.getElementById('bd-msteps-' + k);
    if (ms) ms.innerHTML = _bdStepsHtml(d.branch, k);
  } catch (e) { alert('Could not save the step: ' + e.message); }
}

function _bdRow(b) {
  const id = _bdEsc(b.branch_id);
  return `<tr data-testid="bd-row-${id}" style="border-top:1px solid #F1F5F9">
    <td style="padding:8px 10px;vertical-align:top"><div style="font-weight:800;font-size:13px;color:#1E1B2E">${_bdEsc(b.name)}</div>
      <div style="font-size:11px;color:#6B7280">${_bdEsc(b.email || 'no e-mail')}<br>${b.phone ? '☎ ' + _bdEsc(b.phone) : 'no phone'}${b.address ? '<br>' + _bdEsc(b.address) : ''}${b.map_url ? `<br><a href="${_bdEsc(b.map_url)}" target="_blank" rel="noopener" data-testid="bd-map-${_bdEsc(b.branch_id)}" style="color:#C04365;font-weight:700"><i class="fas fa-map-marker-alt"></i> Map</a>` : ''}</div></td>
    ${_BD_KINDS.map(k => _bdCell(b, k)).join('')}
    <td style="padding:8px 10px;vertical-align:top;text-align:right">${_bd.data.can.edit ? `<button onclick="_bdOpenEdit('${id}')" data-testid="bd-edit-${id}" style="${_BD_BTN};background:#fff;color:#C04365;border:1px solid #C04365"><i class="fas fa-pen" style="margin-right:4px"></i>Edit</button>` : ''}</td></tr>`;
}

function _bdTopRight(d) {
  if (!d.can.admin) return `<div data-testid="bd-trn-readonly" style="font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600">Company TRN (all stores)<div style="font-size:14px;color:#1E1B2E;font-weight:800;text-transform:none;margin-top:4px">${_bdEsc(d.trn)}</div></div>`;
  return `<div style="display:flex;align-items:flex-end;gap:6px"><label style="font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600">Company TRN (all stores)
      <input id="bd-trn" data-testid="bd-trn" value="${_bdEsc(d.trn)}" maxlength="18" style="display:block;margin-top:4px;padding:7px 10px;border:1px solid #D1D5DB;border-radius:8px;font-size:13px;width:170px"></label>
      <button onclick="_bdSaveTrn()" data-testid="bd-trn-save" style="${_BD_BTN};background:#C04365;color:#fff;border:none">Save</button><span id="bd-trn-status" data-testid="bd-trn-status" style="font-size:11px;min-width:40px"></span></div>`;
}

function _bdTeamHtml(d) {
  const s = d.settings, names = s.team.map(t => _bdEsc((t.name || t.employee_id) + ' (' + t.employee_id + ')')).join(', ') || 'nobody yet';
  const pause = d.can.admin
    ? `<label data-testid="bd-pause-wrap" style="display:inline-flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" data-testid="bd-pause" ${s.pause_after_submit ? 'checked' : ''} onchange="_bdSaveSettings({pause_after_submit: this.checked})"> Pause reminders once the application is submitted <span style="color:#9CA3AF">(they start again if the expiry date passes)</span></label>`
    : `<span data-testid="bd-pause-readonly">${s.pause_after_submit ? 'Reminders pause once the application is submitted (they start again if the expiry date passes)' : 'Reminders continue until the new expiry date is entered'}</span>`;
  return `<div data-testid="bd-team" style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;font-size:12px;color:#374151;background:#FAFAFA;border:1px solid #F1F5F9;border-radius:10px;padding:8px 12px;margin-bottom:10px">
    <span><i class="fas fa-user-check" style="color:#C04365;margin-right:5px"></i>Renewal team: <b data-testid="bd-team-names">${names}</b>${d.can.admin ? ` <a href="#" onclick="_bdEditTeam();return false" data-testid="bd-team-change" style="color:#C04365;font-weight:700;margin-left:4px">change</a>` : ''}</span>${pause}</div>`;
}

function _bdToolsHtml(d) {
  const b = (label, icon, fn, tid, color) => `<button onclick="${fn}" data-testid="${tid}" style="${_BD_BTN};background:#fff;color:${color || '#1E1B2E'};border:1px solid #D1D5DB"><i class="fas ${icon}" style="margin-right:4px"></i>${label}</button>`;
  return `<div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap;align-items:center">
    ${b(`Calendar Excel (${_bd.months} months)`, 'fa-file-excel', "_bdDownload('xlsx')", 'bd-dl-xlsx', '#166534')}${b(`Calendar PDF (${_bd.months} months)`, 'fa-file-pdf', "_bdDownload('pdf')", 'bd-dl-pdf', '#B91C1C')}
    ${d.can.edit ? b('Fill-in sheet', 'fa-download', "_bdDownload('template')", 'bd-dl-template') + b('Upload filled sheet', 'fa-upload', "document.getElementById('bd-import-file').click()", 'bd-import-btn') + `<input type="file" id="bd-import-file" data-testid="bd-import-file" accept=".xlsx" style="display:none" onchange="_bd.importFile=this.files[0];_bd.importMode='update';_bd.importAdd=false;this.value='';_bdImport(false)">` : ''}
    ${d.can.admin ? b('Who gets an alert today?', 'fa-eye', '_bdPreview()', 'bd-preview-btn') + b("Send today's alerts now", 'fa-paper-plane', '_bdRunNow()', 'bd-run-btn', '#92400E') : ''}</div>
    <div id="bd-preview" data-testid="bd-preview" style="margin-top:10px;font-size:12px"></div>`;
}

function _bdCardHtml(d) {
  const c = d.counts, th = 'position:static;padding:6px 10px;background:none;border:none;color:#64748b;font-size:11px;text-transform:uppercase';
  const chip = (n, label, bg, fg, tid) => `<span data-testid="${tid}" style="background:${bg};color:${fg};border-radius:999px;padding:3px 10px;font-size:11px;font-weight:800">${n} ${label}</span>`;
  return `<div class="card" style="padding:16px 18px;border:1px solid #E5E7EB;border-radius:12px;background:#fff">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap">
      <div><h3 style="margin:0;font-size:16px;font-weight:800;color:#1E1B2E"><i class="fas fa-file-contract" style="color:#C04365;margin-right:6px"></i>Licences &amp; renewals</h3>
        <div style="font-size:12px;color:#6B7280;margin-top:3px;max-width:640px">Renew at least <b>2 months before expiry</b>. 007, HR, the renewal team and the store's directors get WhatsApp, e-mail and app alerts at 60, 30, 14 and 7 days, on the day, then weekly until the new date is entered.</div></div>
      ${_bdTopRight(d)}
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 8px">${chip(c.expired, 'expired', '#FEE2E2', '#991B1B', 'bd-count-expired')}${chip(c.due, 'due within 60 days', '#FEF3C7', '#92400E', 'bd-count-due')}${chip(c.missing, 'not entered', '#F3F4F6', '#6B7280', 'bd-count-missing')}${chip(c.ok, 'up to date', '#DCFCE7', '#166534', 'bd-count-ok')}</div>
    ${_bdTeamHtml(d)}
    <div style="display:inline-flex;border:1px solid #E5E7EB;border-radius:999px;padding:2px;margin-bottom:8px">${[['table', 'Table', 'fa-table'], ['cal', 'Calendar', 'fa-calendar-alt']].map(([v, l, ic]) => `<button onclick="_bdSetView('${v}')" data-testid="bd-view-${v}" style="${_BD_BTN};padding:5px 14px;border:none;${_bd.view === v ? 'background:#C04365;color:#fff' : 'background:transparent;color:#374151'}"><i class="fas ${ic}" style="margin-right:5px"></i>${l}</button>`).join('')}</div>
    ${_bd.view === 'cal' ? _bdCalHtml(d, false) : `<div style="overflow-x:auto"><table data-testid="bd-table" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="text-align:left">
      <th style="${th}">Store</th><th style="${th}">Trade licence</th><th style="${th}">Ejari</th><th style="${th}">Labour card</th><th style="${th}"></th></tr></thead>
      <tbody>${d.branches.map(_bdRow).join('')}</tbody></table></div>`}
    ${_bdToolsHtml(d)}</div>`;
}

async function _bdSaveTrn() {
  const st = document.getElementById('bd-trn-status');
  st.innerHTML = '<span style="color:#6B7280">Saving…</span>';
  try {
    const r = await fetch(API + '/branch-docs/company', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ trn: document.getElementById('bd-trn').value }) });
    const d = await r.json().catch(() => ({}));
    st.innerHTML = r.ok ? '<span style="color:#166534;font-weight:700">Saved</span>' : _bdErr(d.detail || 'Could not save');
    if (r.ok) document.getElementById('bd-trn').value = d.trn;
  } catch (e) { st.innerHTML = _bdErr(e.message); }
}

function _bdInput(label, id, val, type) {
  return `<label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600">${label}<input id="${id}" data-testid="${id}" type="${type}" value="${_bdEsc(val)}" style="display:block;width:100%;box-sizing:border-box;margin-top:4px;padding:8px 10px;border:1px solid #D1D5DB;border-radius:8px;font-size:13px"></label>`;
}

function _bdSection(b, k) {
  const doc = b.docs[k], id = _bdEsc(b.branch_id);
  const cur = doc.has_file ? `<a href="#" onclick="_bdViewFile('${id}','${k}');return false" data-testid="bd-f-${k}-view" style="color:#C04365;font-weight:700"><i class="fas fa-paperclip"></i> ${_bdEsc(doc.file_name || 'View copy')}</a> · replace with:` : 'Copy (PDF or photo, under 10 MB):';
  return `<fieldset data-testid="bd-sec-${k}" style="border:1px solid #E5E7EB;border-radius:10px;padding:10px 12px;margin:0 0 10px"><legend style="font-weight:800;font-size:12px;color:#C04365;padding:0 6px">${doc.label}</legend>
    <div style="display:grid;grid-template-columns:1.3fr 1fr 1fr;gap:8px">${_bdInput('Number', `bd-f-${k}-number`, doc.number || '', 'text')}${_bdInput('Issue date', `bd-f-${k}-issue`, doc.issue_date || '', 'date')}${_bdInput('Expiry date', `bd-f-${k}-expiry`, doc.expiry_date || '', 'date')}</div>
    ${doc.expiry_date ? `<div style="margin-top:8px;font-size:11px;color:#6B7280">Renewal steps for the ${_bdDate(doc.expiry_date)} expiry:<div id="bd-msteps-${k}">${_bdStepsHtml(b, k)}</div></div>` : ''}
    <div style="margin-top:8px;font-size:11px;color:#6B7280;display:flex;align-items:center;gap:8px;flex-wrap:wrap">${cur}<input type="file" id="bd-f-${k}-file" data-testid="bd-f-${k}-file" accept="application/pdf,image/jpeg,image/png,image/webp" style="font-size:11px"></div></fieldset>`;
}

function _bdOpenEdit(branchId) {
  const b = ((_bd.data || {}).branches || []).find(x => x.branch_id === branchId);
  if (!b || !_bd.data.can.edit) return;
  const id = _bdEsc(b.branch_id);
  document.getElementById('bd-modal-host').innerHTML = `<div onclick="if(event.target===this)_bdClose()" style="position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:9999;display:flex;align-items:center;justify-content:center">
    <div data-testid="bd-modal" style="background:#fff;border-radius:12px;width:660px;max-width:94vw;max-height:92vh;overflow-y:auto;padding:22px;box-shadow:0 12px 32px rgba(0,0,0,0.2)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px"><h3 style="margin:0;font-size:18px;font-weight:800;color:#1E1B2E">Licences · ${_bdEsc(b.name)}</h3>
        <button onclick="_bdClose()" data-testid="bd-close" style="background:none;border:none;font-size:20px;cursor:pointer;color:#6B7280">&times;</button></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">${_bdInput('Store e-mail', 'bd-f-email', b.email, 'email')}${_bdInput('Store phone', 'bd-f-phone', b.phone, 'text')}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px">${_bdInput('Store address', 'bd-f-address', b.address || '', 'text')}${_bdInput('Map location (Google Maps link)', 'bd-f-map', b.map_url || '', 'text')}</div>
      ${_BD_KINDS.map(k => _bdSection(b, k)).join('')}
      <div id="bd-modal-status" data-testid="bd-modal-status" style="font-size:12px;min-height:16px;margin:6px 0"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px"><button onclick="_bdClose()" data-testid="bd-cancel" style="${_BD_BTN};background:#fff;color:#374151;border:1px solid #D1D5DB">Cancel</button>
        <button onclick="_bdSave('${id}')" data-testid="bd-save" style="${_BD_BTN};background:#C04365;color:#fff;border:none">Save</button></div></div></div>`;
}

function _bdClose() { document.getElementById('bd-modal-host').innerHTML = ''; }

async function _bdUpload(branchId, k, f, st) {
  if (f.size > 10 * 1024 * 1024) throw new Error(f.name + ' is over 10 MB');
  st.innerHTML = `<span style="color:#6B7280">Uploading ${_bdEsc(f.name)}…</span>`;
  const fd = new FormData();
  fd.append('file', f);
  const r = await fetch(API + '/branch-docs/' + encodeURIComponent(branchId) + '/' + k + '/file', { method: 'POST', body: fd });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Upload failed');
}

async function _bdSave(branchId) {
  const st = document.getElementById('bd-modal-status'), val = id => document.getElementById(id).value.trim();
  const docs = {};
  _BD_KINDS.forEach(k => { docs[k] = { number: val(`bd-f-${k}-number`), issue_date: val(`bd-f-${k}-issue`), expiry_date: val(`bd-f-${k}-expiry`) }; });
  st.innerHTML = '<span style="color:#6B7280">Saving…</span>';
  try {
    const r = await fetch(API + '/branch-docs/' + encodeURIComponent(branchId), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: val('bd-f-email'), phone: val('bd-f-phone'), address: val('bd-f-address'), map_url: val('bd-f-map'), docs }) });
    if (!r.ok) { st.innerHTML = _bdErr((await r.json().catch(() => ({}))).detail || 'Could not save'); return; }
    for (const k of _BD_KINDS) {
      const f = document.getElementById(`bd-f-${k}-file`).files[0];
      if (f) await _bdUpload(branchId, k, f, st);
    }
    _bdClose();
    _bdReload();
  } catch (e) { st.innerHTML = _bdErr(e.message); }
}

async function _bdViewFile(branchId, k) {
  try {
    const r = await fetch(API + '/branch-docs/' + encodeURIComponent(branchId) + '/' + k + '/file');
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Could not open the copy');
    window.open(URL.createObjectURL(await r.blob()), '_blank');
  } catch (e) { alert(e.message); }
}

function _bdPlanHtml(d, sentNote) {
  if (!d.items.length) return `<div data-testid="bd-preview-empty" style="color:#166534">${sentNote || 'Nothing to send today'} — no document has reached a reminder date.</div>`;
  const people = d.messages.map(m => `<li data-testid="bd-preview-person-${_bdEsc(m.employee_id)}"><b>${_bdEsc(m.name || m.employee_id)}</b> · ${m.all_stores ? 'all stores' : _bdEsc(m.stores.join(', '))} · ${m.count} item${m.count > 1 ? 's' : ''} · ${[m.mobile ? 'WhatsApp' : '', m.email ? 'e-mail' : '', 'app'].filter(Boolean).join(' + ')}</li>`).join('');
  const items = d.items.map(i => `<li>${_bdEsc(i.store)} · ${_bdEsc(i.label)} ${_bdEsc(i.number || '')} — ${i.days_left < 0 ? 'expired ' + (-i.days_left) + ' d ago' : i.days_left === 0 ? 'expires today' : i.days_left + ' days left'}</li>`).join('');
  return `<div data-testid="bd-preview-summary" style="font-weight:700;color:#92400E">${sentNote ? sentNote + ' · ' : ''}${d.items.length} document${d.items.length > 1 ? 's' : ''} → ${d.messages.length} people</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:6px"><ul style="margin:0;padding-left:18px">${items}</ul><ul style="margin:0;padding-left:18px">${people}</ul></div>`;
}

async function _bdPreview() {
  const host = document.getElementById('bd-preview');
  host.innerHTML = '<span style="color:#6B7280">Checking…</span>';
  try {
    const r = await fetch(API + '/branch-docs/alerts/preview');
    const d = await r.json().catch(() => ({}));
    host.innerHTML = r.ok ? _bdPlanHtml(d) : _bdErr(d.detail || 'Could not check');
  } catch (e) { host.innerHTML = _bdErr(e.message); }
}

async function _bdRunNow() {
  if (!confirm("Send today's licence renewal alerts now to 007, HR and the store directors (WhatsApp + e-mail + app)?")) return;
  const host = document.getElementById('bd-preview');
  host.innerHTML = '<span style="color:#6B7280">Sending…</span>';
  try {
    const r = await fetch(API + '/branch-docs/alerts/run', { method: 'POST' });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { host.innerHTML = _bdErr(d.detail || 'Could not send'); return; }
    host.innerHTML = d.skipped ? `<div data-testid="bd-run-skipped" style="color:#6B7280">Not sent: ${_bdEsc(d.reason)}</div>` + (d.items ? _bdPlanHtml(d) : '') : _bdPlanHtml(d, d.sent ? 'Sent' : 'Nobody could be reached');
  } catch (e) { host.innerHTML = _bdErr(e.message); }
}


// ── pt.494 calendar ──────────────────────────────────────────────────────────────────────────────
const _BD_MON = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

function _bdMonthKeys(today, n) {
  const [y, m] = today.split('-').map(Number), out = [];
  for (let i = 0; i < n; i++) out.push(`${y + Math.floor((m - 1 + i) / 12)}-${String((m - 1 + i) % 12 + 1).padStart(2, '0')}`);
  return out;
}

function _bdEvents(d) {
  const ev = [];
  d.branches.forEach(b => _BD_KINDS.forEach(k => { if (b.docs[k].expiry_date) ev.push({ b, k, doc: b.docs[k] }); }));
  return ev.sort((x, y) => (x.doc.expiry_date < y.doc.expiry_date ? -1 : 1));
}

function _bdRenewFrom(iso) {
  const t = new Date(iso + 'T00:00:00Z');
  t.setUTCDate(t.getUTCDate() - 60);
  return t.toISOString().slice(0, 10);
}

function _bdEventHtml(e) {
  const id = _bdEsc(e.b.branch_id), doc = e.doc;
  return `<div data-testid="lc-ev-${id}-${e.k}" onclick="_bdOpenEdit('${id}')" title="Click to update after renewal" style="display:flex;gap:8px;align-items:center;padding:6px 8px;border-radius:8px;cursor:pointer;background:#FAFAFA;margin-bottom:4px;transition:background-color .15s" onmouseover="this.style.background='#F8E8EC'" onmouseout="this.style.background='#FAFAFA'">
    <div style="font-weight:800;font-size:17px;color:#C04365;min-width:26px;text-align:center">${doc.expiry_date.slice(8, 10)}</div>
    <div style="flex:1;min-width:0"><div style="font-weight:700;font-size:12px;color:#1E1B2E">${_bdEsc(e.b.name)} · ${_bdEsc(doc.label)}</div>
      <div style="font-size:11px;color:#6B7280">${doc.number ? _bdEsc(doc.number) + ' · ' : ''}${doc.status === 'expired' ? 'expired ' + _bdDate(doc.expiry_date) : 'renew from ' + _bdDate(_bdRenewFrom(doc.expiry_date))}</div>${_bdStepsHtml(e.b, e.k)}</div>${_bdPill(doc)}</div>`;
}

function _bdMonthHtml(mk, ev) {
  const list = ev.filter(e => e.doc.status !== 'expired' && e.doc.expiry_date.slice(0, 7) === mk), [y, m] = mk.split('-');
  return `<div data-testid="lc-month-${mk}" style="border:1px solid #E5E7EB;border-radius:10px;padding:10px;background:#fff;min-height:84px">
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px"><b style="font-size:13px;color:#1E1B2E">${_BD_MON[+m - 1]} ${y}</b>
      <span data-testid="lc-month-count-${mk}" style="font-size:11px;font-weight:700;color:${list.length ? '#92400E' : '#9CA3AF'}">${list.length ? list.length + ' due' : 'nothing due'}</span></div>${list.map(_bdEventHtml).join('')}</div>`;
}

function _bdCalHtml(d, standalone) {
  const months = _bdMonthKeys(d.today, _bd.months), ev = _bdEvents(d), last = months[months.length - 1];
  const overdue = ev.filter(e => e.doc.status === 'expired'), later = ev.filter(e => e.doc.expiry_date.slice(0, 7) > last).length;
  const toggle = [6, 12].map(n => `<button onclick="_bdSetMonths(${n})" data-testid="lc-months-${n}" style="${_BD_BTN};padding:5px 14px;border:none;${_bd.months === n ? 'background:#1E1B2E;color:#fff' : 'background:transparent;color:#374151'}">${n} months</button>`).join('');
  const nm = d.counts.missing;
  const missing = nm ? ` · <b data-testid="lc-missing">${nm}</b> document${nm > 1 ? 's have' : ' has'} no expiry date yet${standalone ? ` — <a href="#" onclick="navigate('branches-admin');return false" data-testid="lc-go-branches" style="color:#C04365;font-weight:700">add them in Branches</a>` : ''}` : '';
  return `<div data-testid="lc-calendar">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
      <div style="font-size:12px;color:#6B7280">Expiry dates for the next ${_bd.months} months${later ? ` · ${later} later` : ''}${missing}</div>
      <div style="display:inline-flex;border:1px solid #E5E7EB;border-radius:999px;padding:2px">${toggle}</div></div>
    ${overdue.length ? `<div data-testid="lc-overdue" style="border:1px solid #FCA5A5;background:#FEF2F2;border-radius:10px;padding:10px;margin-bottom:10px">
      <b style="color:#991B1B;font-size:13px"><i class="fas fa-exclamation-triangle" style="margin-right:6px"></i>Overdue — expired, renew now (${overdue.length})</b>
      <div style="margin-top:6px;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:4px">${overdue.map(_bdEventHtml).join('')}</div></div>` : ''}
    <div data-testid="lc-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px">${months.map(mk => _bdMonthHtml(mk, ev)).join('')}</div></div>`;
}


// ── pt.495 downloads · fill-in sheet · settings ──────────────────────────────────────────────────
async function _bdDownload(kind) {
  const path = kind === 'template' ? '/branch-docs/template.xlsx' : `/branch-docs/calendar.${kind}?months=${_bd.months}`;
  try {
    const r = await fetch(API + path);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Download failed');
    const m = (r.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob());
    a.download = m ? m[1] : 'licence-renewals.' + (kind === 'pdf' ? 'pdf' : 'xlsx');
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (e) { alert(e.message); }
}

function _bdImportModeHtml(d) {
  const radio = (v, label, hint) => `<label data-testid="bd-import-mode-${v === 'update' ? 'update' : 'fill'}" style="display:inline-flex;gap:5px;align-items:flex-start;cursor:pointer;margin-right:14px">
    <input type="radio" name="bd-import-mode" ${(_bd.importMode || 'update') === v ? 'checked' : ''} onchange="_bd.importMode='${v}';_bdImport(false)"><span><b>${label}</b> <span style="color:#6B7280">${hint}</span></span></label>`;
  const add = d.can_add_stores ? `<label data-testid="bd-import-add-stores" style="display:inline-flex;gap:5px;align-items:center;cursor:pointer;margin-top:6px">
    <input type="checkbox" ${_bd.importAdd ? 'checked' : ''} onchange="_bd.importAdd=this.checked;_bdImport(false)"><b>Add new stores from the sheet</b> <span style="color:#6B7280">— rows with a Branch ID that is not a store yet</span></label>` : '';
  return `<div data-testid="bd-import-modes" style="background:#FAFAFA;border:1px solid #F1F5F9;border-radius:8px;padding:8px 10px;margin-bottom:8px">
    ${radio('update', 'Update what is saved', '— the sheet replaces saved details')}${radio('fill_empty', 'Only fill empty boxes', '— saved details stay as they are')}<div>${add}</div></div>`;
}

function _bdImportHtml(d) {
  const modes = d.applied ? '' : _bdImportModeHtml(d);
  const keptNote = d.kept ? `<div data-testid="bd-import-kept" style="color:#6B7280;margin-top:4px">${d.kept} box${d.kept === 1 ? '' : 'es'} in the sheet already have a saved value — kept as saved.</div>` : '';
  if (!d.rows.length) return `<div data-testid="bd-import-preview" style="border:1px solid #E5E7EB;border-radius:10px;padding:10px">${modes}<div data-testid="bd-import-nochange" style="color:#166534">No changes found — ${d.stores} stores read, everything already matches.</div>${keptNote}</div>`;
  const fmt = v => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? _bdDate(v) : _bdEsc(v || '—'));
  const tag = r => r.new_store && !r.error ? ` <span data-testid="bd-import-new-${_bdEsc(r.branch_id)}" style="background:#DCFCE7;color:#166534;border-radius:999px;padding:1px 8px;font-size:10px;font-weight:800">${d.applied ? 'NEW STORE ADDED' : 'NEW STORE'}</span>` : '';
  const rows = d.rows.map(r => `<tr data-testid="bd-import-row-${_bdEsc(r.branch_id)}" style="border-top:1px solid #F1F5F9"><td style="padding:5px 8px;font-weight:700;vertical-align:top">${_bdEsc(r.store)}${tag(r)}<div style="color:#9CA3AF;font-weight:400">${_bdEsc(r.branch_id)}</div></td>
    <td style="padding:5px 8px">${r.error ? _bdErr(r.error) : (r.changes.length ? r.changes.map(c => `<div>${_bdEsc(c.field)}: <span style="color:#9CA3AF;text-decoration:line-through">${fmt(c.old)}</span> → <b>${fmt(c.new)}</b></div>`).join('') : '<span style="color:#6B7280">Store only — no details in the sheet yet</span>')}${r.kept ? `<div style="color:#9CA3AF">${r.kept} filled box${r.kept === 1 ? '' : 'es'} kept</div>` : ''}</td></tr>`).join('');
  const what = `${d.new_stores ? `${d.new_stores} new store${d.new_stores === 1 ? '' : 's'} · ` : ''}${d.fields} change${d.fields === 1 ? '' : 's'} for ${d.changed} store${d.changed === 1 ? '' : 's'}`;
  const foot = d.applied
    ? `<div data-testid="bd-import-done" style="color:#166534;font-weight:700;margin-top:6px"><i class="fas fa-check" style="margin-right:4px"></i>Saved ${what}${d.errors ? ` · ${d.errors} row${d.errors === 1 ? '' : 's'} skipped — fix and upload again` : ''}</div>`
    : `<div style="display:flex;gap:8px;margin-top:8px">${d.changed ? `<button onclick="_bdImport(true)" data-testid="bd-import-apply" style="${_BD_BTN};background:#C04365;color:#fff;border:none">Save ${what}</button>` : ''}
        <button onclick="document.getElementById('bd-preview').innerHTML=''" data-testid="bd-import-cancel" style="${_BD_BTN};background:#fff;color:#374151;border:1px solid #D1D5DB">Cancel</button></div>`;
  return `<div data-testid="bd-import-preview" style="border:1px solid #E5E7EB;border-radius:10px;padding:10px">${modes}
    <b style="font-size:13px">${d.applied ? 'Fill-in sheet saved' : 'Check these changes before saving'}</b>${d.errors ? ` <span data-testid="bd-import-errors" style="color:#B91C1C">· ${d.errors} row${d.errors === 1 ? '' : 's'} with a problem (not saved)</span>` : ''}
    <table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:6px">${rows}</table>${keptNote}${foot}</div>`;
}

async function _bdImport(apply) {
  const f = _bd.importFile;
  if (!f) return;
  let host = document.getElementById('bd-preview');
  host.innerHTML = `<span style="color:#6B7280">${apply ? 'Saving…' : 'Reading the sheet…'}</span>`;
  const fd = new FormData();
  fd.append('file', f);
  const q = `apply=${apply ? 'true' : 'false'}&mode=${_bd.importMode || 'update'}&add_stores=${_bd.importAdd ? 'true' : 'false'}`;
  try {
    const r = await fetch(API + '/branch-docs/import?' + q, { method: 'POST', body: fd });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { host.innerHTML = _bdErr(d.detail || 'Could not read the sheet'); return; }
    if (apply) { _bd.importFile = null; await _bdReload(); host = document.getElementById('bd-preview'); }
    if (host) host.innerHTML = _bdImportHtml(d);
  } catch (e) { host.innerHTML = _bdErr(e.message); }
}

async function _bdSaveSettings(patch) {
  try {
    const r = await fetch(API + '/branch-docs/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { alert(d.detail || 'Could not save'); }
    await _bdReload();
  } catch (e) { alert(e.message); }
}

function _bdEditTeam() {
  const cur = _bd.data.settings.team.map(t => t.employee_id).join(', ');
  const v = prompt('Renewal team — employee IDs, separated by commas (they can tick renewal steps and edit store details):', cur);
  if (v === null) return;
  _bdSaveSettings({ team_ids: v.split(',').map(s => s.trim()).filter(Boolean) });
}
