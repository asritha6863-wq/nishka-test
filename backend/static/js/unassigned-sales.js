// pt.251 — UNASSIGNED sales fix-up: list rows saved with no salesperson and
// re-assign them to the right employee in one tap. Shared by Salesperson
// Linking (inline panel) and Data Upload → Upload History (per-batch modal).
function _uaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _uaDmy(iso) { var m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? (m[3] + '/' + m[2] + '/' + m[1]) : (iso || '—'); }
function _uaMonthLabel(ym) { var m = String(ym || '').match(/^(\d{4})-(\d{2})$/); if (!m) return ym || '—'; return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[2] - 1] + ' ' + m[1]; }
function _uaAed(n) { return 'AED ' + Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

var _uaState = {};
var _uaEmployees = null;

async function _uaLoadEmployees() {
  if (_uaEmployees) return _uaEmployees;
  try {
    var r = await fetch(API + '/users?light=true');
    var d = r.ok ? await r.json() : [];
    var list = Array.isArray(d) ? d : (d.users || []);
    _uaEmployees = list.filter(function (u) { return u.is_active !== false; }).map(function (u) { return { employee_id: u.employee_id, name: u.name || '', branch: u.branch_id || u.branch || '' }; });
  } catch (e) { _uaEmployees = []; }
  return _uaEmployees;
}

/** Render the fix-up UI into `host`. opts: {batch_id, compact, onDone} */
async function uaRenderInto(host, opts) {
  opts = opts || {};
  if (!host) return;
  var key = host.id || ('ua-' + Math.random().toString(36).slice(2));
  if (!host.id) host.id = key;
  var st = _uaState[key] = _uaState[key] || { branch: '', month: '', batch_id: opts.batch_id || '', selected: {}, opts: opts };
  host.innerHTML = '<div style="color:#888;font-size:13px;padding:8px 0" data-testid="ua-loading">Loading unassigned rows…</div>';
  var qs = [];
  if (st.batch_id) qs.push('batch_id=' + encodeURIComponent(st.batch_id));
  if (st.branch) qs.push('branch=' + encodeURIComponent(st.branch));
  if (st.month) qs.push('month=' + encodeURIComponent(st.month));
  var r, d;
  try {
    r = await fetch(API + '/sales/unassigned' + (qs.length ? '?' + qs.join('&') : ''));
    d = await r.json().catch(function () { return {}; });
  } catch (e) { d = {}; }
  if (!r || !r.ok) {
    host.innerHTML = '<div style="color:#B42318;font-size:13px" data-testid="ua-error">' + _uaEsc((d && d.detail) || 'Could not load unassigned rows') + '</div>';
    return;
  }
  st.data = d;
  var emps = await _uaLoadEmployees();
  host.innerHTML = _uaHTML(key, st, emps);
}

function _uaHTML(key, st, emps) {
  var d = st.data || {}; var rows = d.rows || []; var groups = d.groups || [];
  var allCount = groups.reduce(function (a, g) { return a + g.count; }, 0);
  var h = '';
  h += '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">';
  h += '<div style="font-size:13px;color:#475569" data-testid="ua-summary"><b style="color:' + (allCount ? '#B45309' : '#166534') + '">' + allCount + '</b> row' + (allCount === 1 ? '' : 's') + ' saved as <b>UNASSIGNED</b>' + (st.batch_id ? ' in this upload' : '') + (d.allowed_branches ? ' · your branches: ' + _uaEsc(d.allowed_branches.join(', ')) : '') + '</div>';
  h += '<button class="btn" onclick="uaRenderInto(document.getElementById(\'' + key + '\'))" data-testid="ua-refresh" style="padding:4px 10px;font-size:11px;background:#E5E7EB;color:#111"><i class="fas fa-sync-alt" style="margin-right:4px"></i>Refresh</button></div>';
  if (!allCount) {
    h += '<div data-testid="ua-empty" style="padding:14px;text-align:center;color:#166534;background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;font-size:13px"><i class="fas fa-check-circle" style="margin-right:6px"></i>Every sale and return is credited to a salesperson.</div>';
    return h;
  }
  if (!st.batch_id && groups.length > 1) {
    h += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px" data-testid="ua-groups">';
    h += '<button onclick="_uaFilter(\'' + key + '\',\'\',\'\')" data-testid="ua-group-all" style="border-radius:999px;padding:3px 10px;font-size:11px;font-weight:700;border:1.5px solid ' + (!st.branch && !st.month ? '#B45309;background:#B45309;color:#fff' : '#E5E7EB;background:#fff;color:#475569') + ';cursor:pointer">All · ' + allCount + '</button>';
    groups.forEach(function (g, i) {
      var on = st.branch === g.branch && st.month === g.month;
      h += '<button onclick="_uaFilter(\'' + key + '\',\'' + _uaEsc(g.branch) + '\',\'' + _uaEsc(g.month) + '\')" data-testid="ua-group-' + i + '" style="border-radius:999px;padding:3px 10px;font-size:11px;font-weight:600;border:1.5px solid ' + (on ? '#B45309;background:#B45309;color:#fff' : '#E5E7EB;background:#fff;color:#475569') + ';cursor:pointer">' + _uaEsc(g.branch) + ' · ' + _uaEsc(_uaMonthLabel(g.month)) + ' · ' + g.count + '</button>';
    });
    h += '</div>';
  }
  var selCount = Object.keys(st.selected).filter(function (k) { return st.selected[k]; }).length;
  h += '<div style="display:grid;grid-template-columns:auto 1fr auto auto;gap:8px;align-items:end;background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:10px;margin-bottom:10px">';
  h += '<div style="font-size:12px;color:#92400E;font-weight:700;padding-bottom:8px" data-testid="ua-selected-count">' + selCount + ' selected</div>';
  h += '<div><label style="font-size:11px;font-weight:600;color:#92400E;display:block;margin-bottom:3px">Credit to salesperson (ID or name)</label><input id="' + key + '-emp" data-testid="ua-emp" list="' + key + '-emp-list" placeholder="e.g. 050 or Asmita" style="width:100%;padding:7px 9px;border:1px solid #FCD34D;border-radius:6px;font-size:13px"><datalist id="' + key + '-emp-list">'
    + emps.map(function (u) { return '<option value="' + _uaEsc(u.employee_id) + '">' + _uaEsc(u.name) + (u.branch ? ' · ' + _uaEsc(u.branch) : '') + '</option>'; }).join('') + '</datalist></div>';
  h += '<button class="btn" onclick="_uaSelectAll(\'' + key + '\')" data-testid="ua-select-all" style="background:#E5E7EB;color:#111;white-space:nowrap">' + (selCount === rows.length && rows.length ? 'Clear all' : 'Select all') + '</button>';
  h += '<button class="btn" onclick="_uaAssign(\'' + key + '\')" data-testid="ua-assign-btn" ' + (selCount ? '' : 'disabled') + ' style="background:#B45309;color:#fff;white-space:nowrap;' + (selCount ? '' : 'opacity:.5;cursor:not-allowed') + '"><i class="fas fa-user-check" style="margin-right:5px"></i>Assign ' + (selCount ? selCount + ' row' + (selCount === 1 ? '' : 's') : 'selected') + '</button>';
  h += '</div>';
  h += '<div style="max-height:' + (st.opts && st.opts.compact ? '320px' : '460px') + ';overflow:auto;border:1px solid #E5E7EB;border-radius:8px">';
  h += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="ua-table"><thead><tr style="background:#F8FAFC;color:#475569;text-align:left;position:sticky;top:0">'
    + '<th style="padding:7px 8px;width:28px"></th><th style="padding:7px 8px">Invoice</th><th style="padding:7px 8px">Date</th><th style="padding:7px 8px">Branch</th><th style="padding:7px 8px">Item</th><th style="padding:7px 8px;text-align:right">Net (AED)</th><th style="padding:7px 8px">Type</th><th style="padding:7px 8px"></th></tr></thead><tbody>';
  if (!rows.length) {
    h += '<tr><td colspan="8" style="padding:14px;text-align:center;color:#94A3B8">No rows for this filter.</td></tr>';
  }
  rows.forEach(function (r, i) {
    var on = !!st.selected[r.id];
    var invCount = rows.filter(function (x) { return x.invoice_no === r.invoice_no; }).length;
    h += '<tr data-testid="ua-row-' + i + '" style="border-top:1px solid #F1F5F9;background:' + (on ? '#FFF7ED' : '#fff') + '">'
      + '<td style="padding:6px 8px;text-align:center"><input type="checkbox" data-testid="ua-row-cb-' + i + '" ' + (on ? 'checked' : '') + ' onchange="_uaToggle(\'' + key + '\',\'' + _uaEsc(r.id) + '\',this.checked)"></td>'
      + '<td style="padding:6px 8px;font-weight:600;color:#1F2937">' + _uaEsc(r.invoice_no || '—') + '</td>'
      + '<td style="padding:6px 8px;white-space:nowrap">' + _uaEsc(_uaDmy(r.date)) + '</td>'
      + '<td style="padding:6px 8px">' + _uaEsc(r.branch || '—') + '</td>'
      + '<td style="padding:6px 8px;color:#475569">' + _uaEsc(r.product || r.category || '—') + (r.ledger_name ? '<div style="font-size:10px;color:#94A3B8">' + _uaEsc(r.ledger_name) + '</div>' : '') + '</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:' + (r.net_amount < 0 ? '#B91C1C' : '#166534') + '">' + Number(r.net_amount || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '</td>'
      + '<td style="padding:6px 8px">' + (r.is_return ? '<span style="background:#FEE2E2;color:#B91C1C;border-radius:8px;padding:1px 7px;font-weight:700;font-size:10px">RETURN</span>' : '<span style="background:#DCFCE7;color:#166534;border-radius:8px;padding:1px 7px;font-weight:700;font-size:10px">SALE</span>') + '</td>'
      + '<td style="padding:6px 8px;text-align:right;white-space:nowrap">' + (invCount > 1 ? '<button onclick="_uaSelectInvoice(\'' + key + '\',\'' + _uaEsc(r.invoice_no) + '\')" data-testid="ua-invoice-' + i + '" style="border:1px solid #CBD5E1;background:#fff;color:#475569;border-radius:6px;padding:2px 7px;font-size:10px;cursor:pointer">whole invoice (' + invCount + ')</button>' : '') + '</td>'
      + '</tr>';
  });
  h += '</tbody></table></div>';
  if (d.total > rows.length) h += '<div style="font-size:11px;color:#94A3B8;margin-top:6px">Showing ' + rows.length + ' of ' + d.total + ' — assign these first, then refresh.</div>';
  h += '<div id="' + key + '-result" style="margin-top:8px;font-size:12px"></div>';
  return h;
}

function _uaRerender(key) {
  var st = _uaState[key]; var host = document.getElementById(key);
  if (!st || !host) return;
  host.innerHTML = _uaHTML(key, st, _uaEmployees || []);
}
function _uaFilter(key, branch, month) { var st = _uaState[key]; if (!st) return; st.branch = branch; st.month = month; st.selected = {}; uaRenderInto(document.getElementById(key), st.opts); }
function _uaToggle(key, id, on) { var st = _uaState[key]; if (!st) return; st.selected[id] = !!on; _uaRerender(key); }
function _uaSelectAll(key) {
  var st = _uaState[key]; if (!st) return;
  var rows = (st.data && st.data.rows) || [];
  var all = rows.length && rows.every(function (r) { return st.selected[r.id]; });
  st.selected = {};
  if (!all) rows.forEach(function (r) { st.selected[r.id] = true; });
  _uaRerender(key);
}
function _uaSelectInvoice(key, inv) {
  var st = _uaState[key]; if (!st) return;
  ((st.data && st.data.rows) || []).forEach(function (r) { if (r.invoice_no === inv) st.selected[r.id] = true; });
  _uaRerender(key);
}
async function _uaAssign(key) {
  var st = _uaState[key]; if (!st) return;
  var ids = Object.keys(st.selected).filter(function (k) { return st.selected[k]; });
  var eid = ((document.getElementById(key + '-emp') || {}).value || '').trim();
  var out = document.getElementById(key + '-result');
  if (!ids.length) { alert('Tick at least one row first.'); return; }
  if (!eid) { alert('Choose the salesperson to credit (ID or name).'); return; }
  var emp = (_uaEmployees || []).filter(function (u) { return u.employee_id === eid; })[0];
  if (!emp) {
    var byName = (_uaEmployees || []).filter(function (u) { return (u.name || '').toUpperCase().indexOf(eid.toUpperCase()) >= 0; });
    if (byName.length === 1) { emp = byName[0]; eid = emp.employee_id; }
    else { alert(byName.length ? 'Several people match "' + eid + '" — type the employee ID.' : 'No active employee "' + eid + '".'); return; }
  }
  var net = ((st.data && st.data.rows) || []).filter(function (r) { return st.selected[r.id]; }).reduce(function (a, r) { return a + (r.net_amount || 0); }, 0);
  if (!confirm('Credit ' + ids.length + ' row' + (ids.length === 1 ? '' : 's') + ' (' + _uaAed(net) + ') to ' + emp.name + ' (' + eid + ')?\n\nDashboards, targets and incentives will reflect this immediately.')) return;
  if (out) out.innerHTML = '<span style="color:#888">Assigning…</span>';
  var r = await fetch(API + '/sales/unassigned/assign', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ids: ids, assign_to: eid }) });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) { if (out) out.innerHTML = '<span style="color:#B42318" data-testid="ua-assign-error">' + _uaEsc(d.detail || 'Could not assign') + '</span>'; return; }
  st.selected = {};
  await uaRenderInto(document.getElementById(key), st.opts);
  var out2 = document.getElementById(key + '-result');
  if (out2) out2.innerHTML = '<div data-testid="ua-assign-result" style="background:#F0FDF4;border:1px solid #BBF7D0;color:#166534;border-radius:8px;padding:8px 10px"><i class="fas fa-check" style="margin-right:6px"></i>' + d.updated + ' row' + (d.updated === 1 ? '' : 's') + ' credited to <b>' + _uaEsc(d.employee_name) + '</b> (' + _uaEsc(d.employee_id) + ') as "' + _uaEsc(d.sales_person) + '" · ' + _uaAed(d.net_amount) + '</div>';
  if (st.opts && typeof st.opts.onDone === 'function') { try { st.opts.onDone(d); } catch (e) {} }
}

/** Modal wrapper (Upload History → Fix). */
async function uaOpenModal(batchId, fileName) {
  var ex = document.getElementById('ua-modal'); if (ex) ex.remove();
  var m = document.createElement('div');
  m.id = 'ua-modal';
  m.innerHTML = '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:980px;width:100%;max-height:92vh;overflow-y:auto;padding:22px" data-testid="ua-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><h3 style="margin:0;color:#B45309"><i class="fas fa-user-slash" style="margin-right:8px"></i>Fix unassigned sales' + (fileName ? ' <span style="font-size:13px;color:#64748B;font-weight:500">· ' + _uaEsc(fileName) + '</span>' : '') + '</h3><button onclick="document.getElementById(\'ua-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="ua-modal-close">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:12px">These rows had a blank Sales Person in the upload, so nobody is credited for them. Tick the rows (or a whole invoice), choose the salesperson, and assign.</div>'
    + '<div id="ua-modal-host"></div>'
    + '</div></div>';
  document.body.appendChild(m);
  delete _uaState['ua-modal-host'];
  await uaRenderInto(document.getElementById('ua-modal-host'), { batch_id: batchId || '', onDone: function () { if (typeof loadSalesUploadHistory === 'function') loadSalesUploadHistory(); } });
}

/** Inline panel (Salesperson Linking). */
async function uaRenderPanel(hostId) {
  var host = document.getElementById(hostId); if (!host) return;
  delete _uaState[hostId];
  await uaRenderInto(host, { compact: true });
}
