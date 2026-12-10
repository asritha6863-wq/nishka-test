// pt.635 — Leave Documents: every leave request with its documents (medical certificate, ticket, return ticket). Open or download each
// one, all documents of the list in one ZIP, the list itself as Excel. HR can ask for a return ticket here (never mandatory).
// Opens for whoever holds 'Leave Documents Report' in the Permission Center (HR by default; Super Admin / 007 always).
let _ldState = { date_from: '', date_to: '', leave_type: '', status: '', branch: '', docs: 'all', q: '', data: null, timer: null };
const _LD_STATUS = { pending: ['#92400E', '#FEF3C7'], approved: ['#047857', '#D1FAE5'], rejected: ['#B91C1C', '#FEE2E2'], cancelled: ['#475569', '#F1F5F9'] };

function _ldEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (ch) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]; }); }
function _ldDmy(iso) { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || '')); return m ? m[3] + '/' + m[2] + '/' + m[1] : ''; }
function _ldKb(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round((n || 0) / 1024)) + ' KB'; }
function _ldQuery() {
  const p = new URLSearchParams();
  ['date_from', 'date_to', 'leave_type', 'status', 'branch', 'docs', 'q'].forEach(function (k) { if (_ldState[k] && !(k === 'docs' && _ldState[k] === 'all')) p.set(k, _ldState[k]); });
  return p.toString();
}
function _ldMsg(text, bad) { const m = document.getElementById('ld-msg'); if (m) { m.style.color = bad ? '#B91C1C' : '#047857'; m.textContent = text || ''; } }
function _ldSet(k, v) { _ldState[k] = v; _ldLoad(); }
function _ldSearch(v) { clearTimeout(_ldState.timer); _ldState.timer = setTimeout(function () { _ldSet('q', v.trim()); }, 350); }

async function renderLeaveDocuments(c) {
  const inp = 'padding:9px 11px;border:1.5px solid #E5E7EB;border-radius:10px;font-size:13px;background:#fff';
  const opt = function (list, cur) { return list.map(function (o) { return '<option value="' + o[0] + '"' + (o[0] === cur ? ' selected' : '') + '>' + o[1] + '</option>'; }).join(''); };
  c.innerHTML = `
  <div class="card" data-testid="ld-page" style="max-width:1500px">
    <h2 style="margin-top:0">Leave Documents</h2>
    <p style="color:#666;font-size:13.5px;margin:0 0 14px">Every leave request with its documents — medical certificate, ticket and the return ticket when HR asked for one. Open or download a document, take all documents of the list in one ZIP, or the list itself as Excel.</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">
      <label style="font-size:11.5px;color:#64748b">Leave from<br><input type="date" data-testid="ld-from" value="${_ldEsc(_ldState.date_from)}" onchange="_ldSet('date_from', this.value)" style="${inp}"></label>
      <label style="font-size:11.5px;color:#64748b">to<br><input type="date" data-testid="ld-to" value="${_ldEsc(_ldState.date_to)}" onchange="_ldSet('date_to', this.value)" style="${inp}"></label>
      <label style="font-size:11.5px;color:#64748b">Leave type<br><select data-testid="ld-type" onchange="_ldSet('leave_type', this.value)" style="${inp}">${opt([['', 'All types'], ['annual', 'Annual'], ['sick', 'Sick'], ['emergency', 'Emergency'], ['unpaid', 'Unpaid']], _ldState.leave_type)}</select></label>
      <label style="font-size:11.5px;color:#64748b">Status<br><select data-testid="ld-status" onchange="_ldSet('status', this.value)" style="${inp}">${opt([['', 'All'], ['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['cancelled', 'Cancelled']], _ldState.status)}</select></label>
      <label style="font-size:11.5px;color:#64748b">Store<br><select data-testid="ld-branch" id="ld-branch" onchange="_ldSet('branch', this.value)" style="${inp}"><option value="">All stores</option></select></label>
      <label style="font-size:11.5px;color:#64748b">Documents<br><select data-testid="ld-docs" onchange="_ldSet('docs', this.value)" style="${inp}">${opt([['all', 'All requests'], ['with', 'With documents'], ['missing', 'Pending — document missing'], ['none', 'No document'], ['return_ticket', 'Return ticket asked']], _ldState.docs)}</select></label>
      <label style="font-size:11.5px;color:#64748b;flex:1;min-width:200px">Search<br><input data-testid="ld-search" value="${_ldEsc(_ldState.q)}" placeholder="Name, employee ID or leave ID…" oninput="_ldSearch(this.value)" style="${inp};width:100%;box-sizing:border-box"></label>
      <span id="ld-export"></span>
    </div>
    <div id="ld-msg" data-testid="ld-msg" style="font-size:13px;min-height:18px;margin-top:8px"></div>
    <div id="ld-body" data-testid="ld-body" style="margin-top:6px"><p style="color:#999">Loading…</p></div>
  </div>`;
  await _ldLoad();
}

async function _ldLoad() {
  const body = document.getElementById('ld-body');
  if (!body) return;
  let d;
  try {
    const r = await fetch(API + '/leave/documents-report?' + _ldQuery());
    d = await r.json();
    if (r.status === 403) { body.innerHTML = '<p data-testid="ld-denied" style="color:#B91C1C">' + _ldEsc(d.detail) + '</p>'; return; }
    if (!r.ok) throw new Error(d.detail || 'Could not load the report');
  } catch (e) { body.innerHTML = '<p data-testid="ld-error" style="color:#B91C1C">' + _ldEsc(e.message) + '</p>'; return; }
  _ldState.data = d;
  const sel = document.getElementById('ld-branch');
  if (sel) sel.innerHTML = '<option value="">All stores</option>' + d.branches.map(function (b) { return '<option value="' + _ldEsc(b) + '"' + (b === _ldState.branch ? ' selected' : '') + '>' + _ldEsc(b) + '</option>'; }).join('');
  const ex = document.getElementById('ld-export');
  if (ex) ex.innerHTML = d.can_export
    ? '<button class="btn btn-outline" data-testid="ld-excel" onclick="_ldExport(\'xlsx\')" style="margin-right:8px">Excel list</button><button class="btn btn-primary" data-testid="ld-zip" onclick="_ldExport(\'zip\')">All documents (ZIP)</button>'
    : '';
  const s = d.summary;
  const chip = function (id, label, n, col) { return '<span data-testid="ld-sum-' + id + '" style="display:inline-block;margin:0 8px 8px 0;padding:6px 12px;border-radius:999px;background:#F8FAFC;border:1px solid #E2E8F0;font-size:12.5px"><b style="color:' + col + '">' + n + '</b> ' + label + '</span>'; };
  let h = '<div data-testid="ld-summary">' + chip('leaves', 'leave requests', s.leaves, '#1E293B') + chip('with', 'with documents', s.with_documents, '#047857') + chip('files', 'files', s.files, '#1D4ED8')
    + chip('missing', 'pending without their document', s.missing_pending, '#B91C1C') + chip('rt', 'return tickets awaited', s.return_ticket_waiting, '#92400E') + '</div>';
  if (!d.rows.length) { body.innerHTML = h + '<p data-testid="ld-empty" style="color:#94A3B8;padding:18px 0">No leave request matches these filters.</p>'; return; }
  const th = 'padding:8px 10px;text-align:left;color:#64748b;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px';
  h += '<div style="overflow:auto"><table data-testid="ld-table" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#F8FAFC">'
    + ['Employee', 'Leave', 'Status', 'Documents', 'Return ticket', 'Reminders'].map(function (t) { return '<th style="' + th + '">' + t + '</th>'; }).join('') + '</tr></thead><tbody>';
  d.rows.forEach(function (r) { h += _ldRow(r); });
  h += '</tbody></table></div>';
  if (d.total > d.rows.length) h += '<p data-testid="ld-more" style="color:#64748b;font-size:12.5px">Showing the first ' + d.rows.length + ' of ' + d.total + ' requests — narrow the filters to see the rest (the Excel list and the ZIP hold all of them).</p>';
  body.innerHTML = h;
}

function _ldRow(r) {
  const td = 'padding:10px;vertical-align:top;border-top:1px solid #F1F5F9';
  const st = _LD_STATUS[r.status] || ['#475569', '#F1F5F9'];
  let docs = r.attachments.map(function (f) {
    return '<div data-testid="ld-file-' + f.file_id + '" style="display:flex;align-items:center;gap:8px;margin-bottom:5px">'
      + '<span style="font-size:10px;font-weight:800;color:#fff;background:' + (f.content_type === 'application/pdf' ? '#B91C1C' : '#1D4ED8') + ';border-radius:4px;padding:2px 5px">' + (f.content_type === 'application/pdf' ? 'PDF' : 'IMG') + '</span>'
      + '<span style="max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + _ldEsc(f.name) + '">' + (f.kind === 'return_ticket' ? '<b style="color:#92400E">Return ticket · </b>' : '') + _ldEsc(f.name) + '</span>'
      + '<span style="color:#94A3B8;font-size:11.5px">' + _ldKb(f.size) + '</span>'
      + '<a href="#" data-testid="ld-open-' + f.file_id + '" onclick="_ldFile(\'' + f.file_id + '\', false);return false" style="color:#C04365;font-weight:700;font-size:12px">Open</a>'
      + '<a href="#" data-testid="ld-download-' + f.file_id + '" onclick="_ldFile(\'' + f.file_id + '\', true);return false" style="color:#475569;font-weight:700;font-size:12px">Download</a></div>';
  }).join('');
  if (!r.attachments.some(function (f) { return f.kind !== 'return_ticket'; })) {
    docs += r.document.missing && r.status === 'pending'
      ? '<span data-testid="ld-missing-' + r.leave_id + '" style="color:#B91C1C;font-weight:700">Missing — ' + _ldEsc(r.document.label.toLowerCase()) + '</span>'
      : '<span style="color:#94A3B8">' + (r.document.need === 'none' ? 'Not needed' : 'No document') + '</span>';
  }
  const rt = r.return_ticket;
  let rtc = '<span style="color:#CBD5E1">—</span>';
  if (rt.asked) {
    rtc = '<span data-testid="ld-rt-' + r.leave_id + '">Asked ' + _ldDmy(rt.asked_at) + ' by ' + _ldEsc(rt.asked_by_name || 'HR') + '<br><b style="color:' + (rt.uploaded ? '#047857' : '#92400E') + '">' + (rt.uploaded ? 'Uploaded' : 'Not uploaded yet') + '</b>'
      + '<span style="color:#94A3B8;font-size:11.5px"> · ' + (rt.remind ? 'reminded daily' : 'asked once') + ' · not mandatory</span></span>';
  } else if (rt.can_ask) {
    rtc = '<button class="btn btn-outline btn-sm" data-testid="ld-ask-remind-' + r.leave_id + '" onclick="_ldAsk(\'' + r.leave_id + '\', true)" title="The employee gets a WhatsApp and an app note now, and a reminder every day until it is uploaded or the leave is decided">Ask + remind daily</button> '
      + '<button class="btn btn-outline btn-sm" data-testid="ld-ask-once-' + r.leave_id + '" onclick="_ldAsk(\'' + r.leave_id + '\', false)" title="The employee gets one WhatsApp and one app note">Ask once</button>';
  }
  return '<tr data-testid="ld-row-' + r.leave_id + '">'
    + '<td style="' + td + '"><b>' + _ldEsc(r.employee_name) + '</b><br><span style="color:#64748b;font-size:12px">' + _ldEsc(r.employee_id) + (r.branch ? ' · ' + _ldEsc(r.branch) : '') + '</span></td>'
    + '<td style="' + td + '"><b>' + _ldEsc(r.leave_name) + '</b> · ' + (r.days_count || '') + ' day' + (r.days_count === 1 ? '' : 's') + '<br><span style="color:#64748b;font-size:12px">' + _ldDmy(r.start_date) + ' → ' + _ldDmy(r.end_date) + ' · ' + _ldEsc(r.leave_id) + '</span></td>'
    + '<td style="' + td + '"><span data-testid="ld-status-' + r.leave_id + '" style="font-size:11px;font-weight:800;color:' + st[0] + ';background:' + st[1] + ';border-radius:999px;padding:3px 9px;text-transform:uppercase">' + _ldEsc(r.status) + '</span>'
    + (r.approver_name ? '<br><span style="color:#94A3B8;font-size:11.5px">Approver: ' + _ldEsc(r.approver_name) + '</span>' : '') + '</td>'
    + '<td style="' + td + '">' + docs + '</td><td style="' + td + '">' + rtc + '</td>'
    + '<td style="' + td + ';color:#64748b" data-testid="ld-rem-' + r.leave_id + '">' + (r.reminders.count ? r.reminders.count + ' sent<br><span style="font-size:11.5px">last ' + _ldDmy(r.reminders.last_day) + '</span>' : '—') + '</td></tr>';
}

async function _ldBlob(url, fallbackName) {
  const r = await fetch(url);
  if (!r.ok) { let d = {}; try { d = await r.json(); } catch (e) { /* not JSON */ } throw new Error(d.detail || d.message || 'Could not download (HTTP ' + r.status + ')'); }
  const m = /filename="?([^";]+)"?/i.exec(r.headers.get('content-disposition') || '');
  return { blob: await r.blob(), name: (m && m[1]) || fallbackName };
}
function _ldSave(blob, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
}
async function _ldFile(fileId, download) {
  _ldMsg('');
  try {
    const f = await _ldBlob(API + '/leave/files/' + fileId, 'document');
    if (download) _ldSave(f.blob, f.name); else window.open(URL.createObjectURL(f.blob), '_blank');
  } catch (e) { _ldMsg(e.message, true); }
}
async function _ldExport(kind) {
  _ldMsg(kind === 'zip' ? 'Collecting the documents…' : 'Preparing the Excel list…');
  try {
    const f = await _ldBlob(API + '/leave/documents-report/export.' + kind + '?' + _ldQuery(), 'leave-documents.' + kind);
    _ldSave(f.blob, f.name);
    _ldMsg('Downloaded ' + f.name);
  } catch (e) { _ldMsg(e.message, true); }
}
async function _ldAsk(leaveId, remind) {
  _ldMsg('');
  try {
    const r = await fetch(API + '/leave/' + encodeURIComponent(leaveId) + '/return-ticket', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ remind: remind }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'Could not ask');
    await _ldLoad();
    _ldMsg('The employee was asked for the return ticket' + (remind ? ' and will be reminded every day.' : ' (once).'));
  } catch (e) { _ldMsg(e.message, true); }
}
