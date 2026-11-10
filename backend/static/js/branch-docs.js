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
  if (page) page.innerHTML = `<div class="card" style="padding:16px 18px;border:1px solid #E5E7EB;border-radius:12px;background:#fff">${_bdCalHtml(_bd.data, true)}</div>`;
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
  const clip = doc.has_file ? ` <a href="#" onclick="_bdViewFile('${id}','${k}');return false" data-testid="bd-file-${id}-${k}" title="${_bdEsc(doc.file_name || 'copy')}" style="color:#C04365;font-size:10px;font-weight:700;text-decoration:underline;margin-left:4px"><i class="fas fa-paperclip" style="margin-right:2px"></i>view copy</a>` : '';
  return `<td data-testid="bd-cell-${id}-${k}" style="padding:8px 10px;vertical-align:top">
    <div style="font-weight:700;font-size:12px;color:#1E1B2E">${_bdEsc(doc.number || '—')}${clip}</div>
    <div style="font-size:11px;color:#6B7280;margin:2px 0">${doc.expiry_date ? 'expires ' + _bdDate(doc.expiry_date) : ''}</div>${_bdPill(doc)}</td>`;
}

function _bdRow(b) {
  const id = _bdEsc(b.branch_id);
  return `<tr data-testid="bd-row-${id}" style="border-top:1px solid #F1F5F9">
    <td style="padding:8px 10px;vertical-align:top"><div style="font-weight:800;font-size:13px;color:#1E1B2E">${_bdEsc(b.name)}</div>
      <div style="font-size:11px;color:#6B7280">${_bdEsc(b.email || 'no e-mail')}<br>${b.phone ? '☎ ' + _bdEsc(b.phone) : 'no phone'}</div></td>
    ${_BD_KINDS.map(k => _bdCell(b, k)).join('')}
    <td style="padding:8px 10px;vertical-align:top;text-align:right"><button onclick="_bdOpenEdit('${id}')" data-testid="bd-edit-${id}" style="${_BD_BTN};background:#fff;color:#C04365;border:1px solid #C04365"><i class="fas fa-pen" style="margin-right:4px"></i>Edit</button></td></tr>`;
}

function _bdCardHtml(d) {
  const c = d.counts, th = 'position:static;padding:6px 10px;background:none;border:none;color:#64748b;font-size:11px;text-transform:uppercase';
  const chip = (n, label, bg, fg, tid) => `<span data-testid="${tid}" style="background:${bg};color:${fg};border-radius:999px;padding:3px 10px;font-size:11px;font-weight:800">${n} ${label}</span>`;
  return `<div class="card" style="padding:16px 18px;border:1px solid #E5E7EB;border-radius:12px;background:#fff">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap">
      <div><h3 style="margin:0;font-size:16px;font-weight:800;color:#1E1B2E"><i class="fas fa-file-contract" style="color:#C04365;margin-right:6px"></i>Licences &amp; renewals</h3>
        <div style="font-size:12px;color:#6B7280;margin-top:3px;max-width:640px">Renew at least <b>2 months before expiry</b>. 007, HR and the store's directors get WhatsApp, e-mail and app alerts at 60, 30, 14 and 7 days, on the day, then weekly until the new date is entered.</div></div>
      <div style="display:flex;align-items:flex-end;gap:6px"><label style="font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600">Company TRN (all stores)
        <input id="bd-trn" data-testid="bd-trn" value="${_bdEsc(d.trn)}" maxlength="18" style="display:block;margin-top:4px;padding:7px 10px;border:1px solid #D1D5DB;border-radius:8px;font-size:13px;width:170px"></label>
        <button onclick="_bdSaveTrn()" data-testid="bd-trn-save" style="${_BD_BTN};background:#C04365;color:#fff;border:none">Save</button><span id="bd-trn-status" data-testid="bd-trn-status" style="font-size:11px;min-width:40px"></span></div>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 8px">${chip(c.expired, 'expired', '#FEE2E2', '#991B1B', 'bd-count-expired')}${chip(c.due, 'due within 60 days', '#FEF3C7', '#92400E', 'bd-count-due')}${chip(c.missing, 'not entered', '#F3F4F6', '#6B7280', 'bd-count-missing')}${chip(c.ok, 'up to date', '#DCFCE7', '#166534', 'bd-count-ok')}</div>
    <div style="display:inline-flex;border:1px solid #E5E7EB;border-radius:999px;padding:2px;margin-bottom:8px">${[['table', 'Table', 'fa-table'], ['cal', 'Calendar', 'fa-calendar-alt']].map(([v, l, ic]) => `<button onclick="_bdSetView('${v}')" data-testid="bd-view-${v}" style="${_BD_BTN};padding:5px 14px;border:none;${_bd.view === v ? 'background:#C04365;color:#fff' : 'background:transparent;color:#374151'}"><i class="fas ${ic}" style="margin-right:5px"></i>${l}</button>`).join('')}</div>
    ${_bd.view === 'cal' ? _bdCalHtml(d, false) : `<div style="overflow-x:auto"><table data-testid="bd-table" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="text-align:left">
      <th style="${th}">Store</th><th style="${th}">Trade licence</th><th style="${th}">Ejari</th><th style="${th}">Labour card</th><th style="${th}"></th></tr></thead>
      <tbody>${d.branches.map(_bdRow).join('')}</tbody></table></div>`}
    <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
      <button onclick="_bdPreview()" data-testid="bd-preview-btn" style="${_BD_BTN};background:#fff;color:#1E1B2E;border:1px solid #D1D5DB"><i class="fas fa-eye" style="margin-right:4px"></i>Who gets an alert today?</button>
      <button onclick="_bdRunNow()" data-testid="bd-run-btn" style="${_BD_BTN};background:#fff;color:#92400E;border:1px solid #F59E0B"><i class="fas fa-paper-plane" style="margin-right:4px"></i>Send today's alerts now</button></div>
    <div id="bd-preview" data-testid="bd-preview" style="margin-top:10px;font-size:12px"></div></div>`;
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
    <div style="margin-top:8px;font-size:11px;color:#6B7280;display:flex;align-items:center;gap:8px;flex-wrap:wrap">${cur}<input type="file" id="bd-f-${k}-file" data-testid="bd-f-${k}-file" accept="application/pdf,image/jpeg,image/png,image/webp" style="font-size:11px"></div></fieldset>`;
}

function _bdOpenEdit(branchId) {
  const b = ((_bd.data || {}).branches || []).find(x => x.branch_id === branchId);
  if (!b) return;
  const id = _bdEsc(b.branch_id);
  document.getElementById('bd-modal-host').innerHTML = `<div onclick="if(event.target===this)_bdClose()" style="position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:9999;display:flex;align-items:center;justify-content:center">
    <div data-testid="bd-modal" style="background:#fff;border-radius:12px;width:660px;max-width:94vw;max-height:92vh;overflow-y:auto;padding:22px;box-shadow:0 12px 32px rgba(0,0,0,0.2)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px"><h3 style="margin:0;font-size:18px;font-weight:800;color:#1E1B2E">Licences · ${_bdEsc(b.name)}</h3>
        <button onclick="_bdClose()" data-testid="bd-close" style="background:none;border:none;font-size:20px;cursor:pointer;color:#6B7280">&times;</button></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px">${_bdInput('Store e-mail', 'bd-f-email', b.email, 'email')}${_bdInput('Store phone', 'bd-f-phone', b.phone, 'text')}</div>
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
    const r = await fetch(API + '/branch-docs/' + encodeURIComponent(branchId), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: val('bd-f-email'), phone: val('bd-f-phone'), docs }) });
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
      <div style="font-size:11px;color:#6B7280">${doc.number ? _bdEsc(doc.number) + ' · ' : ''}${doc.status === 'expired' ? 'expired ' + _bdDate(doc.expiry_date) : 'renew from ' + _bdDate(_bdRenewFrom(doc.expiry_date))}</div></div>${_bdPill(doc)}</div>`;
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
