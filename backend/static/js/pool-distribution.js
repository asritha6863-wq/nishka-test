// ========== INCENTIVE POOL DISTRIBUTION ==========
// Editable 3-way split of each salesperson's GROSS incentive:
//   • Direct %      -> paid to the salesperson
//   • Store Pool %  -> that store's support staff (managers/cashiers/guest relations)
//   • HO Pool %     -> company-wide Head-Office pool
// Recipient %s follow the "enter % for some, split remainder equally" rule.
// Backed by GET/PUT /api/incentive-pool/config (SuperAdmin / HR only).

let _poolCfg = null;          // last-fetched config
let _poolBranches = [];       // ordered list of store branch names

async function renderPoolDistribution(c) {
  c.innerHTML = '<div class="card"><p>Loading pool distribution config…</p></div>';
  try {
    const res = await fetch(API + '/incentive-pool/config?employee_id=' + encodeURIComponent(currentUser.employee_id));
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || ('HTTP ' + res.status));
    }
    _poolCfg = await res.json();
    _poolBranches = Object.keys(_poolCfg.store_candidates || {}).sort();
    _renderPoolUI(c);
  } catch (e) {
    c.innerHTML = '<div class="card"><h3 style="color:#C62828">Error</h3><p>' + e.message + '</p>'
      + '<p style="color:#666;font-size:13px">Pool Distribution is restricted to SuperAdmin / HR roles.</p></div>';
  }
}

// Build a quick lookup of saved recipient %s so the form pre-fills.
function _poolSavedStorePct(branch, empId) {
  const list = (_poolCfg.store_recipients || {})[branch] || [];
  const hit = list.find(r => r.employee_id === empId);
  return hit ? (hit.pct == null ? '' : hit.pct) : null; // null = not selected
}
function _poolSavedHoPct(empId) {
  const list = _poolCfg.ho_recipients || [];
  const hit = list.find(r => r.employee_id === empId);
  return hit ? (hit.pct == null ? '' : hit.pct) : null;
}

function _renderPoolUI(c) {
  const sp = _poolCfg.split || {};
  let html = '';

  // ---- Intro ----
  html += '<div class="card" data-testid="pool-intro">';
  html += '<h3 style="margin:0 0 6px;color:#2d6a4f">Incentive Pool Distribution</h3>';
  html += '<p style="margin:0;color:#666;font-size:13px">Each eligible salesperson\'s <b>gross</b> incentive is split three ways. '
        + 'The <b>Direct %</b> is paid to the salesperson. The <b>Store Pool %</b> is shared by that store\'s support staff. '
        + 'The <b>HO Pool %</b> goes to a company-wide Head-Office pool.</p>';
  if (_poolCfg.updated_at) {
    html += '<p style="margin:8px 0 0;color:#999;font-size:12px">Last saved: ' + fmtDate(_poolCfg.updated_at)
          + (_poolCfg.updated_by ? ' by ' + _poolCfg.updated_by : '') + '</p>';
  }
  html += '</div>';

  // ---- Monthly Payout Sheet export ----
  const _now = new Date();
  let monthOpts = '';
  const MN = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  for (let m = 1; m <= 12; m++) monthOpts += '<option value="' + m + '"' + (m === _now.getMonth() + 1 ? ' selected' : '') + '>' + MN[m - 1] + '</option>';
  let yearOpts = '';
  for (let y = _now.getFullYear(); y >= _now.getFullYear() - 2; y--) yearOpts += '<option value="' + y + '">' + y + '</option>';
  html += '<div class="card" data-testid="pool-payout-card" style="border-left:4px solid #2d6a4f">';
  html += '<h3 style="margin:0 0 4px;color:#2d6a4f">Monthly Incentive Payout Sheet</h3>';
  html += '<p style="margin:0 0 12px;color:#666;font-size:12px">Generate a store-wise &amp; employee-wise payout document for a chosen month — '
        + 'gross incentive, ' + (sp.split_direct_pct || 75) + '% take-home, and the pool split distributed to each store + Head-Office recipient.</p>';
  html += '<div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">';
  html += '<div class="form-group" style="max-width:140px"><label>Month</label><select id="payout-month" data-testid="payout-month">' + monthOpts + '</select></div>';
  html += '<div class="form-group" style="max-width:110px"><label>Year</label><select id="payout-year" data-testid="payout-year">' + yearOpts + '</select></div>';
  html += '<button class="btn btn-outline btn-sm" onclick="previewPayoutSheet()" data-testid="payout-preview-btn">Preview</button>';
  html += '<button class="btn btn-success btn-sm" onclick="downloadPayoutSheet(\'excel\')" data-testid="payout-excel-btn">Download Excel</button>';
  html += '<button class="btn btn-info btn-sm" onclick="downloadPayoutSheet(\'pdf\')" data-testid="payout-pdf-btn">Download PDF</button>';
  html += '<span id="payout-status" data-testid="payout-status" style="font-size:12px;color:#666"></span>';
  html += '</div>';
  // Email-to-Accounts row
  const _emails = (_poolCfg.payout_email_recipients || []).join(', ');
  html += '<div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap;margin-top:12px;padding-top:12px;border-top:1px dashed #F0D4DB">';
  html += '<div class="form-group" style="flex:1;min-width:260px"><label>Email payout sheet to Accounts (comma-separated)</label>'
        + '<input type="text" id="payout-emails" data-testid="payout-emails" placeholder="accounts@nishkajewellery.com, hr@…" value="' + _poolAttr(_emails) + '" style="text-transform:none"></div>';
  html += '<button class="btn btn-primary btn-sm" onclick="emailPayoutSheet()" data-testid="payout-email-btn">Email to Accounts</button>';
  html += '<span id="payout-email-status" data-testid="payout-email-status" style="font-size:12px;color:#666"></span>';
  html += '</div>';
  // pt.360 — Books closed through <month> (Finance / HR / executives)
  html += '<div id="payout-books" data-testid="payout-books" style="margin-top:12px;padding-top:12px;border-top:1px dashed #F0D4DB;font-size:12px;color:#666">Loading books status…</div>';
  html += '<div id="payout-preview" data-testid="payout-preview" style="margin-top:14px"></div>';
  html += '</div>';

  // ---- Pool Recipient Lookup ----
  html += '<div class="card" data-testid="pool-recipient-search-card" style="border-left:4px solid #6D28D9">';
  html += '<h3 style="margin:0 0 4px;color:#6D28D9">Pool Recipient Lookup</h3>';
  html += '<p style="margin:0 0 10px;color:#666;font-size:12px">Type a staff name or employee ID to see which store / Head-Office pools they draw from and their '
        + '<b>total monthly pool share</b> — for the <b>Month/Year selected above</b>.</p>';
  html += '<div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">';
  html += '<div class="form-group" style="flex:1;min-width:240px"><label>Staff name or employee ID</label>'
        + '<input type="text" id="pool-recipient-search" data-testid="pool-recipient-search-input" placeholder="e.g. Lakshmanan or 133" oninput="poolRecipientSearch(false)" style="text-transform:none"></div>';
  html += '<button class="btn btn-outline btn-sm" onclick="poolRecipientSearch(true)" data-testid="pool-recipient-search-btn">Search</button>';
  html += '</div>';
  html += '<div id="pool-recipient-results" data-testid="pool-recipient-results" style="margin-top:12px"></div>';
  html += '</div>';

  // ---- Per-staff incentive slips card ----
  html += '<div class="card" data-testid="pool-slips-card" style="border-left:4px solid #C04365">';
  html += '<h3 style="margin:0 0 4px;color:#C04365">Per-Staff Incentive Slips</h3>';
  html += '<p style="margin:0 0 12px;color:#666;font-size:12px">One private PDF slip per salesperson showing ONLY their own 75% take-home breakdown — hand out at month-end. Uses the <b>Month/Year selected above</b>.</p>';
  html += '<div class="form-row" style="align-items:flex-end;gap:10px;flex-wrap:wrap">';
  html += '<div class="form-group" style="max-width:170px"><label>Branch (optional)</label><input type="text" id="slips-branch" data-testid="slips-branch" placeholder="All stores"></div>';
  html += '<button class="btn btn-primary btn-sm" onclick="downloadStaffSlips()" data-testid="slips-all-btn">Download all staff slips (PDF)</button>';
  html += '<button class="btn btn-success btn-sm" onclick="emailAllSlips()" data-testid="slips-email-all-btn">✉ Email all slips to staff</button>';
  html += '</div>';
  html += '<div class="form-row" style="align-items:flex-end;gap:10px;flex-wrap:wrap;margin-top:6px">';
  html += '<div class="form-group" style="max-width:170px"><label>Single employee ID</label><input type="text" id="slip-emp-id" data-testid="slip-emp-id" placeholder="e.g. 043"></div>';
  html += '<button class="btn btn-outline btn-sm" onclick="downloadOneSlip()" data-testid="slip-one-btn">Download this slip</button>';
  html += '<span id="slips-status" data-testid="slips-status" style="font-size:12px;color:#666"></span>';
  html += '</div>';
  html += '</div>';

  // ---- Split % card ----
  html += '<div class="card" data-testid="pool-split-card">';
  html += '<h3 style="margin:0 0 12px;color:#C04365">Split Percentages</h3>';
  html += '<div class="form-row">';
  html += _poolPctField('pool-direct', 'Direct (salesperson)', sp.split_direct_pct);
  html += _poolPctField('pool-store', 'Store Pool', sp.split_store_pool_pct);
  html += _poolPctField('pool-ho', 'HO Pool', sp.split_ho_pool_pct);
  html += '</div>';
  html += '<div id="pool-split-total" data-testid="pool-split-total" style="font-size:13px;font-weight:700;margin-top:4px"></div>';
  html += '</div>';

  // ---- Store pool recipients ----
  html += '<div class="card" data-testid="pool-store-card">';
  html += '<h3 style="margin:0 0 4px;color:#C04365">Store Pool Recipients (per store)</h3>';
  html += '<p style="margin:0 0 12px;color:#666;font-size:12px">Pick who shares each store\'s pool. '
        + 'Leave a recipient\'s % blank to split the remainder equally among the blanks. Suggested support roles are tagged.</p>';
  if (_poolBranches.length === 0) {
    html += '<p style="color:#999">No active stores found.</p>';
  }
  html += _poolGuestRelationsNote();   // pt.647 — Guest Relations staff who are not on their store's pool list
  _poolBranches.forEach((br, i) => {
    const cands = _poolCfg.store_candidates[br] || [];
    const selectedCount = ((_poolCfg.store_recipients || {})[br] || []).length;
    html += '<div style="border:1px solid #F0D4DB;border-radius:8px;margin-bottom:10px;overflow:hidden">';
    html += '<div onclick="_poolToggleBranch(' + i + ')" data-testid="pool-branch-header-' + i + '" '
          + 'style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#FAFAFA;cursor:pointer">';
    html += '<span style="font-weight:600;color:#333">' + br
          + ' <span style="color:#999;font-weight:400">(' + cands.length + ' staff)</span></span>';
    html += '<span><span class="pool-branch-count" data-testid="pool-branch-count-' + i + '" '
          + 'style="font-size:12px;color:#2d6a4f;font-weight:700;margin-right:10px">' + selectedCount + ' selected</span>'
          + '<span class="arrow" id="pool-arrow-' + i + '" style="font-size:11px;color:#999">&#9656;</span></span>';
    html += '</div>';
    html += '<div id="pool-branch-body-' + i + '" style="display:none;padding:10px 14px">';
    if (cands.length === 0) {
      html += '<p style="color:#999;font-size:13px;margin:0">No active staff at this store.</p>';
    } else {
      html += '<div style="margin-bottom:8px"><button class="btn btn-outline btn-sm" '
            + 'onclick="_poolSelectSuggested(' + i + ')" data-testid="pool-select-suggested-' + i + '">Auto-select suggested</button></div>';
      cands.forEach(p => {
        const saved = _poolSavedStorePct(br, p.employee_id);
        html += _poolRecipientRow('store', i, br, p, saved);
      });
      html += '<div class="pool-group-note" id="pool-store-note-' + i + '" style="font-size:11px;color:#666;margin-top:6px"></div>';
    }
    html += '</div></div>';
  });
  html += '</div>';

  // ---- HO pool recipients ----
  const ho = _poolCfg.ho_candidates || [];
  html += '<div class="card" data-testid="pool-ho-card">';
  html += '<h3 style="margin:0 0 4px;color:#C04365">Head-Office Pool Recipients</h3>';
  html += '<p style="margin:0 0 12px;color:#666;font-size:12px">Company-wide pool shared by selected HO staff. Same blank = equal-remainder rule.</p>';
  if (ho.length === 0) {
    html += '<p style="color:#999;font-size:13px">No active Head-Office staff found.</p>';
  } else {
    ho.forEach(p => {
      const saved = _poolSavedHoPct(p.employee_id);
      html += _poolRecipientRow('ho', 'ho', 'HO', p, saved);
    });
    html += '<div class="pool-group-note" id="pool-ho-note" style="font-size:11px;color:#666;margin-top:6px"></div>';
  }
  html += '</div>';

  // ---- Save bar ----
  html += '<div class="card" style="display:flex;justify-content:space-between;align-items:center">';
  html += '<div id="pool-save-result" class="result"></div>';
  html += _poolCfg.can_edit === false
    ? '<p data-testid="pool-readonly-note" style="font-size:12px;color:#92400E;margin:0">Read-only — split and recipients are changed by HR / SuperAdmin. You can use the Payout Sheet, ledger and adjustments above.</p>'
    : '<button class="btn btn-success" onclick="savePoolConfig()" data-testid="pool-save-btn">Save Pool Distribution</button>';
  html += '</div>';

  c.innerHTML = html;
  _poolUpdateSplitTotal();
  _poolBranches.forEach((br, i) => _poolRecalcGroup('store', i));
  _poolRecalcGroup('ho', 'ho');
  _payoutBooksRender();
}

// ── pt.360 — Books closed through <month> ───────────────────────────────────
var _booksClosed = null;
var _booksCanEditFlag = null;
function _booksCanEdit() {
  if (_booksCanEditFlag !== null) return _booksCanEditFlag;
  const r = String((currentUser && currentUser.role) || '').toLowerCase();
  return !!(currentUser && (currentUser.is_admin || ['superadmin', 'hr', 'coo', 'md', 'chairman'].includes(r)));
}
async function _payoutBooksRender() {
  const box = document.getElementById('payout-books');
  if (!box) return;
  try {
    const r = await fetch(API + '/incentive-pool/books-closed?employee_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    _booksClosed = d.closed_through || null;
    _booksCanEditFlag = !!d.can_edit;
  } catch (e) { box.innerHTML = '<span style="color:#C62828">Books status: ' + e.message + '</span>'; return; }
  const MN = ['', 'January','February','March','April','May','June','July','August','September','October','November','December'];
  const ct = _booksClosed;
  let h = '<div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">';
  h += '<div style="flex:1;min-width:260px"><div style="font-size:12px;font-weight:800;color:' + (ct ? '#065F46' : '#92400E') + '" data-testid="payout-books-status">'
    + (ct ? '🔒 Books closed through ' + MN[ct.month] + ' ' + ct.year : '🔓 Books open — no paid-through cutoff set') + '</div>'
    + '<div style="font-size:11px;color:#666;margin-top:2px">' + (ct
      ? 'Every month up to ' + MN[ct.month] + ' ' + ct.year + ' is fully paid: audit top-ups read nil, the Payout Sheet shows "paid via payroll", employees see "Final — paid", and nothing can be settled or notified for those months.' + (ct.note ? ' Note: ' + _poolAttr(ct.note) + '.' : '') + (ct.set_by_name ? ' Set by ' + _poolAttr(ct.set_by_name) + (ct.set_at ? ' on ' + new Date(ct.set_at).toLocaleDateString('en-GB') : '') + '.' : '')
      : 'Set the last month that was paid in full via payroll so earlier calculation corrections are not shown as owed.') + '</div></div>';
  if (_booksCanEdit()) {
    const now = new Date();
    let mo = '', yo = '';
    for (let m = 1; m <= 12; m++) mo += '<option value="' + m + '"' + (m === (ct ? ct.month : now.getMonth() || 12) ? ' selected' : '') + '>' + MN[m] + '</option>';
    for (let y = now.getFullYear(); y >= now.getFullYear() - 2; y--) yo += '<option value="' + y + '"' + (y === (ct ? ct.year : (now.getMonth() ? now.getFullYear() : now.getFullYear() - 1)) ? ' selected' : '') + '>' + y + '</option>';
    h += '<div class="form-group" style="max-width:130px;margin:0"><label style="font-size:11px">Closed through</label><select id="books-month" data-testid="books-month">' + mo + '</select></div>'
      + '<div class="form-group" style="max-width:100px;margin:0"><label style="font-size:11px">Year</label><select id="books-year" data-testid="books-year">' + yo + '</select></div>'
      + '<button class="btn btn-primary btn-sm" data-testid="books-save" onclick="payoutBooksSave()">' + (ct ? 'Update' : 'Close books') + '</button>'
      + (ct ? '<button class="btn btn-outline btn-sm" data-testid="books-reopen" onclick="payoutBooksSave(true)">Reopen all</button>' : '')
      + '<span id="books-status" data-testid="books-save-status" style="font-size:12px;color:#666"></span>';
  }
  box.innerHTML = h + '</div>';
}
async function payoutBooksSave(reopen) {
  const MN = ['', 'January','February','March','April','May','June','July','August','September','October','November','December'];
  const st = document.getElementById('books-status');
  const y = reopen ? null : Number(document.getElementById('books-year').value);
  const m = reopen ? null : Number(document.getElementById('books-month').value);
  const html = reopen
    ? '<div>Reopen <b>all</b> months? Earlier calculation corrections will show as owed again in the Incentive Audit and Payout Sheet.</div>'
    : '<div>Close incentive books through <b>' + MN[m] + ' ' + y + '</b>?</div><div style="margin-top:8px;font-size:12.5px;color:#374151">Every month up to then is treated as fully paid via payroll: audit top-ups read nil, the Payout Sheet shows "paid via payroll", employees see "Final — paid", and nothing can be settled or notified for those months.</div>';
  if (!await confirmHTML(html, { title: reopen ? 'Reopen books' : 'Close books', okLabel: reopen ? 'Reopen' : 'Close books' })) return;
  st.style.color = '#666'; st.textContent = 'Saving…';
  try {
    const r = await fetch(API + '/incentive-pool/books-closed', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: currentUser.employee_id, year: y, month: m }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    st.style.color = '#2d6a4f'; st.textContent = reopen ? '✓ Books reopened' : '✓ Closed through ' + d.label;
    await _payoutBooksRender();
    if (document.querySelector('[data-testid="payout-outstanding-banner"], [data-testid="payout-closed-banner"], #payout-reconcile')) previewPayoutSheet();
  } catch (e) { st.style.color = '#C62828'; st.textContent = e.message; }
}

function _poolPctField(id, label, val) {
  return '<div class="form-group"><label>' + label + ' (%)</label>'
    + '<input type="number" id="' + id + '-pct" data-testid="' + id + '-pct" min="0" max="100" step="0.5" '
    + 'value="' + (val == null ? '' : val) + '" oninput="_poolUpdateSplitTotal()"></div>';
}

// One recipient row: checkbox + name/designation + optional % input + effective %.
function _poolRecipientRow(group, gid, branch, p, saved) {
  const checked = saved !== null;
  const pctVal = (saved === null || saved === '') ? '' : saved;
  const badge = p.suggested
    ? '<span style="background:#DCFCE7;color:#166534;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;margin-left:6px">support</span>'
    : '';
  return '<div class="pool-recipient-row" data-group="' + group + '" data-gid="' + gid + '" '
    + 'data-branch="' + _poolAttr(branch) + '" data-emp="' + p.employee_id + '" '
    + 'style="display:flex;align-items:center;gap:10px;padding:6px 0;border-bottom:1px solid #f5f5f5">'
    + '<input type="checkbox" class="pool-chk" ' + (checked ? 'checked' : '') + ' '
    + 'data-testid="pool-chk-' + group + '-' + gid + '-' + p.employee_id + '" '
    + 'onchange="_poolRecalcGroup(\'' + group + '\',\'' + gid + '\')" style="width:16px;height:16px;flex-shrink:0">'
    + '<div style="flex:1;min-width:0"><span style="font-size:13px;color:#333">' + (p.name || '—')
    + ' <span style="color:#999;font-size:11px">(' + p.employee_id + ')</span>' + badge + '</span>'
    + '<div style="font-size:11px;color:#999">' + (p.designation || '') + '</div></div>'
    + '<div style="display:flex;align-items:center;gap:4px;flex-shrink:0">'
    + '<input type="number" class="pool-pct" min="0" max="100" step="0.5" placeholder="auto" value="' + pctVal + '" '
    + 'data-testid="pool-pct-' + group + '-' + gid + '-' + p.employee_id + '" '
    + 'oninput="_poolRecalcGroup(\'' + group + '\',\'' + gid + '\')" '
    + 'style="width:70px;padding:6px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;text-align:right">'
    + '<span style="font-size:12px;color:#999">%</span>'
    + '<span class="pool-eff" style="font-size:11px;color:#2d6a4f;font-weight:700;width:54px;text-align:right">—</span>'
    + '</div></div>';
}

// Escape double-quotes for safe HTML attribute embedding.
function _poolAttr(s) { return (s || '').replace(/"/g, '&quot;'); }

// pt.647 — Guest Relations staff earn on their own target AND may share the store pool: the ones not on their store's list yet,
// each with an Add button (ticks them in that store — HR types the % and presses Save; nobody's share changes before that).
const _poolEsc = v => String(v == null ? '' : v).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
function _poolGuestRelationsNote() {
  const miss = _poolCfg.guest_relations_missing || {};
  const rows = [];
  _poolBranches.forEach((br, i) => (miss[br] || []).forEach(p => rows.push({br, i, p})));
  if (!rows.length) return '';
  const esc = _poolEsc;
  let h = '<div data-testid="pool-gr-missing" style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:10px 14px;margin-bottom:12px">'
    + '<div style="font-size:13px;font-weight:700;color:#92400E">Guest Relations not in the store pool · ' + rows.length + '</div>'
    + '<div style="font-size:12px;color:#78716C;margin:2px 0 8px">They earn incentive on their own target. To give them a share of their store\'s pool as well, press Add, type the % and Save — nobody\'s share changes until you save.</div>';
  rows.forEach(r => {
    h += '<div id="pool-gr-row-' + esc(r.p.employee_id) + '" data-testid="pool-gr-row-' + esc(r.p.employee_id) + '" style="display:flex;align-items:center;gap:10px;padding:5px 0;border-top:1px solid #FEF3C7">'
      + '<div style="flex:1;min-width:0;font-size:13px;color:#333"><b>' + esc(r.p.name) + '</b> <span style="color:#999;font-size:11px">(' + esc(r.p.employee_id) + ')</span>'
      + '<span style="color:#78716C;font-size:12px"> · ' + esc(r.p.designation) + ' · ' + esc(r.br) + '</span></div>'
      + (_poolCfg.can_edit === false ? '' : '<button class="btn btn-outline btn-sm" onclick="_poolAddGuestRelations(' + r.i + ', \'' + esc(r.p.employee_id) + '\')" data-testid="pool-gr-add-' + esc(r.p.employee_id) + '">Add to ' + esc(r.br) + ' pool</button>')
      + '</div>';
  });
  return h + '</div>';
}

function _poolAddGuestRelations(i, empId) {
  const row = _poolGroupRows('store', i).find(r => r.dataset.emp === String(empId));
  if (!row) return;
  const body = document.getElementById('pool-branch-body-' + i);
  if (body && body.style.display === 'none') _poolToggleBranch(i);
  const chk = row.querySelector('.pool-chk'), pct = row.querySelector('.pool-pct');
  if (chk) chk.checked = true;
  _poolRecalcGroup('store', i);
  row.style.background = '#FFFBEB';
  if (row.scrollIntoView) row.scrollIntoView({block: 'center'});
  if (pct) pct.focus();
  const note = document.getElementById('pool-gr-row-' + empId);
  const p = ((_poolCfg.guest_relations_missing || {})[_poolBranches[i]] || []).find(x => String(x.employee_id) === String(empId)) || {};
  if (note) note.innerHTML = '<div style="font-size:12.5px;color:#166534;font-weight:700" data-testid="pool-gr-added-' + _poolEsc(empId) + '">' + _poolEsc(p.name || empId) + ' is ticked in ' + _poolEsc(_poolBranches[i]) + ' — type the % and press “Save Pool Distribution”.</div>';
}

function _poolToggleBranch(i) {
  const body = document.getElementById('pool-branch-body-' + i);
  const arrow = document.getElementById('pool-arrow-' + i);
  if (!body) return;
  const open = body.style.display !== 'none';
  body.style.display = open ? 'none' : 'block';
  if (arrow) arrow.innerHTML = open ? '&#9656;' : '&#9662;';
}

function _poolSelectSuggested(i) {
  const rows = _poolGroupRows('store', i);
  rows.forEach(row => {
    const cands = _poolCfg.store_candidates[_poolBranches[i]] || [];
    const emp = row.dataset.emp;
    const cand = cands.find(p => p.employee_id === emp);
    if (cand && cand.suggested) {
      const chk = row.querySelector('.pool-chk');
      if (chk) chk.checked = true;
    }
  });
  _poolRecalcGroup('store', i);
}

function _poolGroupRows(group, gid) {
  return Array.from(document.querySelectorAll(
    '.pool-recipient-row[data-group="' + group + '"][data-gid="' + gid + '"]'
  ));
}

// Recompute effective % within one pool group + selected-count badge + note.
function _poolRecalcGroup(group, gid) {
  const rows = _poolGroupRows(group, gid);
  const selected = rows.filter(r => r.querySelector('.pool-chk').checked);
  // explicit = checked rows with a numeric pct
  let sumExplicit = 0, blanks = 0;
  selected.forEach(r => {
    const v = r.querySelector('.pool-pct').value.trim();
    if (v === '') blanks++;
    else sumExplicit += parseFloat(v) || 0;
  });
  const remainderEach = blanks > 0 ? Math.max(0, (100 - sumExplicit)) / blanks : 0;

  rows.forEach(r => {
    const chk = r.querySelector('.pool-chk');
    const pctInput = r.querySelector('.pool-pct');
    const eff = r.querySelector('.pool-eff');
    pctInput.disabled = !chk.checked;
    r.style.opacity = chk.checked ? '1' : '0.55';
    if (!chk.checked) { eff.textContent = '—'; return; }
    const v = pctInput.value.trim();
    const e = v === '' ? remainderEach : (parseFloat(v) || 0);
    eff.textContent = e.toFixed(1) + '%';
  });

  // selected-count badge (store groups only)
  if (group === 'store') {
    const badge = document.querySelector('.pool-branch-count[data-testid="pool-branch-count-' + gid + '"]');
    if (badge) badge.textContent = selected.length + ' selected';
  }

  // note / warning
  const note = document.getElementById(group === 'ho' ? 'pool-ho-note' : 'pool-store-note-' + gid);
  if (note) {
    if (selected.length === 0) {
      note.textContent = 'No recipients selected — this pool will not be distributed.';
      note.style.color = '#999';
    } else if (sumExplicit > 100.01) {
      note.textContent = '⚠ Explicit %s total ' + sumExplicit.toFixed(1) + '% (over 100%). Reduce before saving.';
      note.style.color = '#C62828';
    } else {
      note.textContent = selected.length + ' recipient(s) · explicit ' + sumExplicit.toFixed(1) + '%'
        + (blanks > 0 ? ' · ' + blanks + ' auto @ ' + remainderEach.toFixed(1) + '% each' : '');
      note.style.color = '#2d6a4f';
    }
  }
}

function _poolUpdateSplitTotal() {
  const d = parseFloat(document.getElementById('pool-direct-pct').value) || 0;
  const s = parseFloat(document.getElementById('pool-store-pct').value) || 0;
  const h = parseFloat(document.getElementById('pool-ho-pct').value) || 0;
  const total = d + s + h;
  const el = document.getElementById('pool-split-total');
  if (!el) return;
  const ok = Math.abs(total - 100) < 0.01;
  el.textContent = 'Total: ' + total.toFixed(1) + '%' + (ok ? ' ✓' : ' — must equal 100%');
  el.style.color = ok ? '#2d6a4f' : '#C62828';
}

function _poolCollectGroup(group, gid) {
  const rows = _poolGroupRows(group, gid);
  const out = [];
  rows.forEach(r => {
    if (!r.querySelector('.pool-chk').checked) return;
    const v = r.querySelector('.pool-pct').value.trim();
    const item = { employee_id: r.dataset.emp };
    if (v !== '') item.pct = parseFloat(v) || 0;
    out.push(item);
  });
  return out;
}

async function savePoolConfig() {
  const result = document.getElementById('pool-save-result');
  const d = parseFloat(document.getElementById('pool-direct-pct').value) || 0;
  const s = parseFloat(document.getElementById('pool-store-pct').value) || 0;
  const h = parseFloat(document.getElementById('pool-ho-pct').value) || 0;

  const show = (msg, ok) => {
    result.textContent = msg;
    result.className = 'result show ' + (ok ? 'success' : 'error');
  };

  if (Math.abs((d + s + h) - 100) > 0.01) {
    show('Split percentages must total 100% (currently ' + (d + s + h).toFixed(1) + '%).', false);
    return;
  }

  const store_recipients = {};
  _poolBranches.forEach((br, i) => {
    const items = _poolCollectGroup('store', i);
    if (items.length > 0) store_recipients[br] = items;
  });
  const ho_recipients = _poolCollectGroup('ho', 'ho');

  const payload = {
    split: { split_direct_pct: d, split_store_pool_pct: s, split_ho_pool_pct: h },
    store_recipients,
    ho_recipients,
  };

  show('Saving…', true);
  try {
    const res = await fetch(API + '/incentive-pool/config?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    show('Pool distribution saved successfully.', true);
    _poolSearchCache = {};  // recipients changed → invalidate the lookup cache
    // refresh so saved state + last-saved timestamp reflect immediately
    await renderPoolDistribution(document.getElementById('content'));
  } catch (e) {
    show('Error: ' + e.message, false);
  }
}

// ========== PAYOUT SHEET (export + preview) ==========
function _payoutPeriod() {
  return {
    y: document.getElementById('payout-year').value,
    m: document.getElementById('payout-month').value,
  };
}

// ---- Pool Recipient Lookup: which pools does a person draw from + total share ----
let _poolSearchCache = {};   // key "y-m" -> payout-sheet JSON
let _poolSearchTimer = null;

async function poolRecipientSearch(immediate) {
  const input = document.getElementById('pool-recipient-search');
  const results = document.getElementById('pool-recipient-results');
  if (!input || !results) return;
  const raw = (input.value || '').trim();
  const q = raw.toLowerCase();
  const aed = v => window.aedHTML(Number(v || 0));

  const run = async () => {
    if (q.length < 2) { results.innerHTML = '<p style="color:#999;font-size:12px">Type at least 2 characters…</p>'; return; }
    const { y, m } = _payoutPeriod();
    const key = y + '-' + m;
    results.innerHTML = '<p style="color:#666;font-size:12px">Searching ' + key + '…</p>';
    try {
      if (!_poolSearchCache[key]) {
        const res = await fetch(API + '/incentive-pool/payout-sheet?year=' + y + '&month=' + m
          + '&employee_id=' + encodeURIComponent(currentUser.employee_id) + '&format=json');
        if (!res.ok) throw new Error('HTTP ' + res.status);
        _poolSearchCache[key] = await res.json();
      }
      const d = _poolSearchCache[key];
      const byId = {};
      const add = (r, poolLabel) => {
        const id = String(r.employee_id || '');
        if (!id) return;
        if (!byId[id]) byId[id] = { id, name: r.name || id, designation: r.designation || '', memberships: [], total: 0 };
        byId[id].memberships.push({ pool: poolLabel, pct: r.pct, amount: r.amount || 0 });
        byId[id].total += (r.amount || 0);
      };
      (d.stores || []).forEach(s => (s.recipients || []).forEach(r => add(r, s.branch + ' store pool')));
      ((d.ho_pool || {}).recipients || []).forEach(r => add(r, 'Head-Office pool'));

      const matches = Object.values(byId).filter(p =>
        p.name.toLowerCase().includes(q) || p.id.toLowerCase().includes(q) || (p.designation || '').toLowerCase().includes(q));
      if (!matches.length) {
        results.innerHTML = '<p style="color:#C62828;font-size:13px">No pool recipient matches "<b>' + _poolAttr(raw)
          + '</b>" for ' + key + '. They may not be a configured pool recipient for this month.</p>';
        return;
      }
      matches.sort((a, b) => b.total - a.total);
      let h = '';
      matches.forEach(m2 => {
        h += '<div data-testid="pool-recipient-result-' + m2.id + '" style="border:1px solid #E4D4F0;border-radius:8px;margin-bottom:10px;overflow:hidden">';
        h += '<div style="background:#F3ECFB;padding:7px 10px;font-weight:700;color:#5B21B6;font-size:13px">' + m2.name
           + ' <span style="color:#999;font-weight:500">(' + m2.id + ')</span>'
           + (m2.designation ? ' — <span style="font-weight:500;color:#666">' + m2.designation + '</span>' : '') + '</div>';
        h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
        h += '<tr style="background:#FBFBFB"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Pool</th>'
           + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Share %</th>'
           + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Amount</th></tr>';
        m2.memberships.forEach(x => {
          h += '<tr><td style="padding:6px 8px;border:1px solid #eee">' + x.pool + '</td>'
             + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + x.pct + '%</td>'
             + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:600">' + aed(x.amount) + '</td></tr>';
        });
        h += '<tr style="background:#F3ECFB;font-weight:800"><td colspan="2" style="padding:6px 8px;border:1px solid #eee">Total monthly pool share</td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#2d6a4f">' + aed(m2.total) + '</td></tr>';
        h += '</table></div>';
      });
      results.innerHTML = h;
    } catch (e) {
      results.innerHTML = '<p style="color:#C62828;font-size:12px">Error: ' + e.message + '</p>';
    }
  };

  if (_poolSearchTimer) clearTimeout(_poolSearchTimer);
  if (immediate) run();
  else _poolSearchTimer = setTimeout(run, 350);
}

async function downloadPayoutSheet(fmt) {
  const { y, m } = _payoutPeriod();
  const status = document.getElementById('payout-status');
  status.style.color = '#666';
  status.textContent = 'Generating ' + fmt.toUpperCase() + ' for ' + m + '/' + y + '…';
  try {
    const url = API + '/incentive-pool/payout-sheet?year=' + y + '&month=' + m
      + '&employee_id=' + encodeURIComponent(currentUser.employee_id) + '&format=' + fmt;
    const res = await fetch(url);
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.detail || ('HTTP ' + res.status));
    }
    const blob = await res.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'incentive_payout_' + y + '-' + String(m).padStart(2, '0') + '.' + (fmt === 'excel' ? 'xlsx' : 'pdf');
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    status.style.color = '#2d6a4f';
    status.textContent = 'Downloaded ' + a.download;
  } catch (e) {
    status.style.color = '#C62828';
    status.textContent = 'Error: ' + e.message;
  }
}

async function downloadStaffSlips() {
  const { y, m } = _payoutPeriod();
  const br = ((document.getElementById('slips-branch') || {}).value || '').trim();
  const status = document.getElementById('slips-status');
  status.style.color = '#666';
  status.textContent = 'Generating slips for ' + m + '/' + y + '…';
  try {
    let url = API + '/incentive-pool/incentive-slips?year=' + y + '&month=' + m
      + '&requester_id=' + encodeURIComponent(currentUser.employee_id) + '&format=pdf';
    if (br) url += '&branch=' + encodeURIComponent(br);
    const res = await fetch(url);
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + res.status)); }
    const blob = await res.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'incentive_slips_' + (br || 'all') + '_' + y + '-' + String(m).padStart(2, '0') + '.pdf';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    status.style.color = '#2d6a4f'; status.textContent = 'Downloaded ' + a.download;
  } catch (e) { status.style.color = '#C62828'; status.textContent = 'Error: ' + e.message; }
}

async function emailAllSlips() {
  const { y, m } = _payoutPeriod();
  const br = ((document.getElementById('slips-branch') || {}).value || '').trim();
  const status = document.getElementById('slips-status');
  if (!confirm('Email each ' + (br ? br + ' ' : '') + 'salesperson their OWN incentive slip for ' + m + '/' + y + '?\n\nEach person receives only their private figures at their email on file.')) return;
  status.style.color = '#666';
  status.textContent = 'Dispatching slips for ' + m + '/' + y + '… this can take a moment.';
  try {
    const res = await fetch(API + '/incentive-pool/incentive-slips/email-all?requester_id=' + encodeURIComponent(currentUser.employee_id), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ year: Number(y), month: Number(m), branch: br || null }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    status.style.color = d.suppressed ? '#B45309' : '#2d6a4f';
    status.textContent = d.message || ('Sent ' + d.sent + ' slip(s).');
  } catch (e) { status.style.color = '#C62828'; status.textContent = 'Error: ' + e.message; }
}


async function downloadOneSlip() {
  const { y, m } = _payoutPeriod();
  const eid = ((document.getElementById('slip-emp-id') || {}).value || '').trim();
  const status = document.getElementById('slips-status');
  if (!eid) { status.style.color = '#C62828'; status.textContent = 'Enter an Employee ID.'; return; }
  status.style.color = '#666'; status.textContent = 'Generating slip for ' + eid + '…';
  try {
    const url = API + '/incentive-pool/incentive-slip/' + encodeURIComponent(eid)
      + '?year=' + y + '&month=' + m + '&requester_id=' + encodeURIComponent(currentUser.employee_id) + '&format=pdf';
    const res = await fetch(url);
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + res.status)); }
    const blob = await res.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'incentive_slip_' + eid + '_' + y + '-' + String(m).padStart(2, '0') + '.pdf';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    status.style.color = '#2d6a4f'; status.textContent = 'Downloaded ' + a.download;
  } catch (e) { status.style.color = '#C62828'; status.textContent = 'Error: ' + e.message; }
}

async function previewPayoutSheet() {
  const { y, m } = _payoutPeriod();
  const box = document.getElementById('payout-preview');
  const status = document.getElementById('payout-status');
  status.style.color = '#666';
  status.textContent = 'Loading preview…';
  box.innerHTML = '';
  try {
    const res = await fetch(API + '/incentive-pool/payout-sheet?year=' + y + '&month=' + m
      + '&employee_id=' + encodeURIComponent(currentUser.employee_id) + '&format=json');
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.detail || ('HTTP ' + res.status));
    }
    const d = await res.json();
    status.textContent = '';
    const t = d.totals;
    const aed = v => window.aedHTML(Number(v || 0));

    // Settlement ("Mark as PAID") status for this month (kind=payout).
    let settledMap = {}, canSettle = false, settledSummary = { settled_count: 0, settled_amount: 0 };
    try {
      const sr = await fetch(API + '/incentive-settlements/status?kind=payout&year=' + y + '&month=' + m
        + '&employee_id=' + encodeURIComponent(currentUser.employee_id));
      if (sr.ok) { const sd = await sr.json(); settledMap = sd.settled || {}; canSettle = !!sd.can_settle; settledSummary = sd.summary || settledSummary; }
    } catch (e) { /* non-fatal */ }
    // pt.360 — books closed through <month>: paid via payroll, nothing to settle
    const closed = d.books_closed || null;
    if (closed) canSettle = false;
    // Store settlement context for the settle helpers (store-level payout).
    _payoutCtx = {
      y: y, m: m,
      stores: d.stores.map(s => ({ branch: s.branch, amount: (s.direct || 0) + (s.store_pool || 0) })),
      employees: (d.employees || []).map(e => ({ employee_id: e.employee_id, name: e.name, branch: e.branch, direct: e.direct || 0 })),
    };

    // ---- Reconcile alert: month has payouts not yet marked PAID ----
    const _mn = ['', 'January','February','March','April','May','June','July','August','September','October','November','December'][m] || '';
    const outstanding = closed ? [] : d.stores.filter(s => ((s.direct || 0) + (s.store_pool || 0)) > 0.5 && !settledMap['branch:' + s.branch]);
    const outAmt = outstanding.reduce((a, s) => a + (s.direct || 0) + (s.store_pool || 0), 0);
    let h = '';
    if (closed) {
      h += '<div data-testid="payout-closed-banner" style="border:1px solid #6EE7B7;background:#ECFDF5;border-radius:8px;padding:10px 14px;margin-bottom:12px;display:flex;align-items:center;gap:10px">'
        + '<span style="font-size:18px">🔒</span>'
        + '<div style="flex:1"><div style="font-size:13px;font-weight:800;color:#065F46">' + _mn + ' ' + y + ' is closed · paid via payroll</div>'
        + '<div style="font-size:11px;color:#047857;margin-top:2px">' + closed.message + (closed.note ? ' · ' + closed.note : '') + (closed.set_by_name ? ' — closed by ' + closed.set_by_name : '') + '</div></div></div>';
    } else if (outstanding.length) {
      h += '<div data-testid="payout-outstanding-banner" style="border:1px solid #FCA5A5;background:#FEF2F2;border-radius:8px;padding:10px 14px;margin-bottom:12px;display:flex;align-items:center;gap:10px">'
        + '<span style="font-size:18px">⛔</span>'
        + '<div style="flex:1"><div style="font-size:13px;font-weight:800;color:#991B1B">' + outstanding.length + ' store(s) not yet marked PAID for ' + _mn + ' — ' + aed(outAmt) + ' outstanding</div>'
        + '<div style="font-size:11px;color:#B91C1C;margin-top:2px">' + outstanding.map(s => s.branch).join(', ') + '</div></div>'
        + '<button class="btn btn-outline btn-sm" data-testid="payout-outstanding-reconcile-btn" onclick="payoutReconcilePayments()">Review</button>'
        + '</div>';
    }

    h += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px">';
    const kpi = (label, val) => '<div style="background:#F8E8EC;border-radius:8px;padding:8px 14px;min-width:110px">'
      + '<div style="font-size:11px;color:#999">' + label + '</div>'
      + '<div style="font-size:15px;font-weight:700;color:#C04365">' + val + '</div></div>';
    h += kpi('Employees', t.employees_count);
    h += kpi('Eligible', t.eligible_count);
    h += kpi('Gross', aed(t.gross));
    h += kpi('Direct (' + d.split.split_direct_pct + '%)', aed(t.direct));
    h += kpi('Store Pool (' + d.split.split_store_pool_pct + '%)', aed(t.store_pool));
    h += kpi('HO Pool (' + d.split.split_ho_pool_pct + '%)', aed(t.ho_pool));
    h += '</div>';

    // Settlement bar
    const _paidPill = closed ? '<span data-testid="payout-paid-payroll" style="display:inline-block;background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px" title="' + _poolAttr(closed.message) + '">✔ PAID · payroll</span>' : null;
    h += '<div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:8px;padding:8px 12px;margin-bottom:12px">'
      + '<div style="flex:1;min-width:160px"><div style="font-size:12px;font-weight:800;color:#065F46">💵 ' + (closed ? 'Closed · paid via payroll (books closed through ' + closed.through_label + ')' : 'Settled: ' + aed(settledSummary.settled_amount) + ' <span style="font-weight:600;color:#047857">(' + settledSummary.settled_count + ' store(s))</span>') + '</div></div>'
      + '<button class="btn btn-outline btn-sm" data-testid="payout-reconcile-payments-btn" onclick="payoutReconcilePayments()">Reconcile Payments</button>'
      + '<button class="btn btn-primary btn-sm" data-testid="payout-reconcile-now-btn" onclick="payoutAttributionReview()">⇄ Reconcile now (3-way)</button>'
      + '<button class="btn btn-outline btn-sm" data-testid="payout-history-btn" onclick="payoutHistory()">History</button>'
      + '<button class="btn btn-outline btn-sm" data-testid="payout-export-settlements-btn" onclick="exportSettlements()">⬇ Export settlements</button>'
      + (canSettle ? '<button class="btn btn-success btn-sm" data-testid="payout-settle-month" onclick="payoutSettleMonth()">Mark month PAID</button>' : '')
      + (!closed && _booksCanEdit() && (Number(y) * 100 + Number(m)) < (new Date().getFullYear() * 100 + new Date().getMonth() + 1)
          ? '<button class="btn btn-outline btn-sm" data-testid="payout-close-month" style="border-color:#065F46;color:#065F46" onclick="payoutCloseMonth()" title="Books closed through ' + _mn + ' ' + y + ' — audit top-ups read nil, employees see Final — paid">🔒 Close this month</button>' : '')
      + '</div>';
    h += '<div id="payout-reconcile" style="margin-bottom:12px"></div>';
    h += _payoutAdjHtml(d.prior_adjustments, y, m);
    const adj = d.prior_adjustments && d.prior_adjustments.applied ? d.prior_adjustments : null;
    if (adj) {
      _payoutCtx.stores = d.stores.map(s => ({ branch: s.branch, amount: (s.direct || 0) + (s.store_pool || 0) + (s.adjustment || 0) }));
      _payoutCtx.employees = (d.employees || []).map(e => ({ employee_id: e.employee_id, name: e.name, branch: e.branch, direct: (e.direct || 0) + (e.adjustment || 0) }));
    }
    const _adjCell = v => '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:700;color:' + (v > 0 ? '#B45309' : v < 0 ? '#DC2626' : '#999') + '">' + (v ? (v > 0 ? '+' : '−') + aed(Math.abs(v)) : '—') + '</td>';

    // Store pool table (+ settlement column)
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:12px">';
    h += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Store</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Sales</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">GP</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Incentive (75%)</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Store Pool</th>'
       + (adj ? '<th style="padding:6px 8px;text-align:right;border:1px solid #eee" title="Applied prior-month adjustment">Adj. (prior)</th><th style="padding:6px 8px;text-align:right;border:1px solid #eee">Net payable</th>' : '')
       + '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Recipients</th>'
       + '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Payment</th></tr>';
    d.stores.forEach(s => {
      const warn = s.recipients.length === 0 && s.store_pool > 0;
      const skey = 'branch:' + s.branch;
      const st = settledMap[skey];
      let payCell;
      if (_paidPill && !st) {
        payCell = _paidPill;
      } else if (st) {
        const dt = st.settled_at ? new Date(st.settled_at).toLocaleDateString('en-GB') : '';
        payCell = '<span style="display:inline-block;background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">✔ PAID ' + dt + '</span>'
          + (canSettle ? ' <a href="#" style="font-size:10px;color:#B45309" onclick="payoutUnsettle(\'' + _poolAttr(skey) + '\');return false;">undo</a>' : '');
      } else if (canSettle) {
        payCell = '<button class="btn btn-success btn-sm" data-testid="payout-settle-store" style="padding:2px 8px;font-size:11px" onclick="payoutSettleStore(\'' + _poolAttr(s.branch) + '\')">Mark PAID</button>';
      } else {
        payCell = '<span style="color:#999;font-size:11px">—</span>';
      }
      h += '<tr' + (st ? ' style="background:#F0FDF4"' : '') + '><td style="padding:6px 8px;border:1px solid #eee;font-weight:600">' + s.branch + '</td>'
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed(s.total_sales) + '</td>'
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed(s.total_gp) + '</td>'
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#16A34A;font-weight:700">' + aed(s.direct) + '</td>'
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#2d6a4f;font-weight:600">' + aed(s.store_pool) + '</td>'
         + (adj ? _adjCell(s.adjustment || 0) + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:800">' + aed((s.direct || 0) + (s.store_pool || 0) + (s.adjustment || 0)) + '</td>' : '')
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:center">'
         + (warn ? '<span style="color:#C62828">⚠ none</span>' : s.recipients.length) + '</td>'
         + '<td style="padding:6px 8px;border:1px solid #eee;text-align:center">' + payCell + '</td></tr>';
    });
    h += '<tr style="background:#FCE7EE;font-weight:700"><td style="padding:6px 8px;border:1px solid #eee">TOTAL</td>'
       + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed(t.gross > 0 ? d.stores.reduce((a,s)=>a+s.total_sales,0) : 0) + '</td>'
       + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed(d.stores.reduce((a,s)=>a+s.total_gp,0)) + '</td>'
       + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#16A34A">' + aed(t.direct) + '</td>'
       + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#2d6a4f">' + aed(t.store_pool) + '</td>'
       + (adj ? _adjCell(t.adjustment || 0) + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed((t.direct || 0) + (t.store_pool || 0) + (t.adjustment || 0)) + '</td>' : '')
       + '<td style="padding:6px 8px;border:1px solid #eee"></td><td style="padding:6px 8px;border:1px solid #eee"></td></tr>';
    h += '</table>';

    // ---- Store Pool Recipients (per store) — full per-person breakdown ----
    // Mirrors the Head-Office Pool section below so each store's pool is shown
    // split among its configured recipients (name / designation / share % /
    // FULL monthly amount they receive from the store pool).
    h += '<div style="font-size:13px;font-weight:700;color:#C04365;margin:16px 0 4px" data-testid="payout-store-recipients-title">Store Pool Recipients (per store)</div>';
    h += '<p style="font-size:11px;color:#666;margin:0 0 8px">Each store\'s pool is split among its configured recipients below — this is the <b>full amount</b> each person receives from the store pool for the month.</p>';
    const _storesWithPool = d.stores.filter(s => (s.store_pool || 0) > 0 || (s.recipients || []).length);
    if (!_storesWithPool.length) {
      h += '<p style="font-size:12px;color:#999">No store recipients configured.</p>';
    } else {
      _storesWithPool.forEach(s => {
        h += '<div data-testid="payout-store-recipients-' + s.branch + '" style="margin-bottom:10px;border:1px solid #F0D4DB;border-radius:8px;overflow:hidden">';
        h += '<div style="background:#F8E8EC;padding:6px 10px;font-weight:700;color:#8a2c47;font-size:12px">' + s.branch
           + ' — Store Pool ' + aed(s.store_pool) + ' · ' + (s.recipients || []).length + ' recipient(s)</div>';
        if ((s.recipients || []).length) {
          h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
          h += '<tr style="background:#FBFBFB"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Recipient</th>'
             + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Designation</th>'
             + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Share %</th>'
             + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Amount</th></tr>';
          s.recipients.forEach(r => {
            h += '<tr><td style="padding:6px 8px;border:1px solid #eee">' + r.name + ' <span style="color:#999">(' + r.employee_id + ')</span></td>'
               + '<td style="padding:6px 8px;border:1px solid #eee;color:#666">' + (r.designation || '') + '</td>'
               + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + r.pct + '%</td>'
               + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:600;color:#2d6a4f">' + aed(r.amount) + '</td></tr>';
          });
          h += '</table>';
        } else {
          h += '<p style="font-size:12px;color:#C62828;padding:6px 10px;margin:0">⚠ No recipients configured — this pool is unallocated.</p>';
        }
        h += '</div>';
      });
    }
    const _emps = (d.employees || []).filter(e => e.employee_id && ((e.direct || 0) > 0.5 || Math.abs(e.adjustment || 0) >= 0.5))
      .slice().sort((a, b) => ((b.direct || 0) + (b.adjustment || 0)) - ((a.direct || 0) + (a.adjustment || 0)));
    if (_emps.length) {
      h += '<details data-testid="payout-employees-details" style="margin-bottom:14px;border:1px solid #F0D4DB;border-radius:8px;padding:8px 12px">';
      h += '<summary style="cursor:pointer;font-weight:700;color:#C04365;font-size:13px">Employee-wise payments — mark individuals PAID (' + _emps.length + ')</summary>';
      h += '<p style="font-size:11px;color:#666;margin:6px 0 10px">Pay a single employee\'s <b>direct 75%</b> on its own (e.g. a leaver or a correction) instead of the whole store. '
        + 'The store\'s <b>pool</b> is still settled at store level above — use one approach per store to avoid double-counting.</p>';
      h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
      h += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Employee</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Store</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Direct (75%)</th>'
         + (adj ? '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Adj. (prior)</th><th style="padding:6px 8px;text-align:right;border:1px solid #eee">Net payable</th>' : '')
         + '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Payment</th></tr>';
      _emps.forEach(e => {
        const ekey = 'emp:' + e.employee_id;
        const est = settledMap[ekey];
        let cell;
        if (_paidPill && !est) {
          cell = _paidPill;
        } else if (est) {
          const dt = est.settled_at ? new Date(est.settled_at).toLocaleDateString('en-GB') : '';
          cell = '<span style="display:inline-block;background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">✔ PAID ' + dt + '</span>'
            + (canSettle ? ' <a href="#" style="font-size:10px;color:#B45309" onclick="payoutUnsettle(\'' + _poolAttr(ekey) + '\');return false;">undo</a>' : '');
        } else if (canSettle) {
          cell = '<button class="btn btn-success btn-sm" data-testid="payout-settle-employee" style="padding:2px 8px;font-size:11px" onclick="payoutSettleEmployee(\'' + _poolAttr(e.employee_id) + '\')">Mark PAID</button>';
        } else {
          cell = '<span style="color:#999;font-size:11px">—</span>';
        }
        cell += ' <a href="#" data-testid="payout-employee-history-link" style="font-size:10px;color:#C04365;margin-left:6px" onclick="payoutEmployeeHistory(\'' + _poolAttr(e.employee_id) + '\');return false;">📋 history</a>';
        h += '<tr' + (est ? ' style="background:#F0FDF4"' : '') + '><td style="padding:6px 8px;border:1px solid #eee;font-weight:600">' + e.name
           + ' <span style="color:#999">(' + e.employee_id + ')</span></td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;color:#666">' + (e.branch || '') + '</td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;color:#16A34A;font-weight:700">' + aed(e.direct) + '</td>'
           + (adj ? _adjCell(e.adjustment || 0) + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:800">' + aed((e.direct || 0) + (e.adjustment || 0)) + '</td>' : '')
           + '<td style="padding:6px 8px;border:1px solid #eee;text-align:center">' + cell + '</td></tr>';
      });
      h += '</table></details>';
    }

    // HO pool recipients
    h += '<div style="font-size:13px;font-weight:700;color:#C04365;margin-bottom:4px">Head-Office Pool — ' + aed(d.ho_pool.amount) + '</div>';
    if (d.ho_pool.recipients.length) {
      h += '<table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:8px">';
      h += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Recipient</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Designation</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Share %</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Amount</th></tr>';
      d.ho_pool.recipients.forEach(r => {
        h += '<tr><td style="padding:6px 8px;border:1px solid #eee">' + r.name + ' <span style="color:#999">(' + r.employee_id + ')</span></td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;color:#666">' + (r.designation || '') + '</td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + r.pct + '%</td>'
           + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:600">' + aed(r.amount) + '</td></tr>';
      });
      h += '</table>';
    } else {
      h += '<p style="font-size:12px;color:#999">No HO recipients configured — pool unallocated.</p>';
    }
    h += '<p style="font-size:11px;color:#999">Use <b>Download Excel</b> / <b>Download PDF</b> for the full employee-wise + store-wise sheet.</p>';

    // ---- Pool recipients below the 30% direct target (leadership review) ----
    const bt = d.below_target_recipients || [];
    if (bt.length) {
      const btAmt = bt.reduce((a, r) => a + (r.amount || 0), 0);
      h += '<div data-testid="payout-below-target" style="margin-top:14px;border:1px solid #FCD34D;background:#FFFBEB;border-radius:8px;padding:12px">';
      h += '<div style="font-size:13px;font-weight:800;color:#92400E;margin-bottom:2px">⚠ Pool recipients below the 30% target — ' + bt.length + ' · ' + aed(btAmt) + '</div>';
      h += '<p style="margin:0 0 10px;font-size:11px;color:#92400E">These employees receive a common-pool share this month even though they did NOT meet the direct 30% eligibility (or have no direct sales). Review before marking PAID.</p>';
      h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
      h += '<tr style="background:#FEF3C7"><th style="padding:6px 8px;text-align:left;border:1px solid #FDE68A">Recipient</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #FDE68A">Scope</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #FDE68A">Pool</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #FDE68A">GP Achievement</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #FDE68A">Pool Amount</th></tr>';
      bt.forEach(r => {
        const achCell = r.category === 'no_sales'
          ? '<span style="color:#B45309;font-weight:700">No direct sales</span>'
          : '<span style="color:#DC2626;font-weight:700">' + Math.round(r.achievement_pct || 0) + '%</span>';
        h += '<tr><td style="padding:6px 8px;border:1px solid #FDE68A;font-weight:600">' + r.name
           + ' <span style="color:#999">(' + (r.employee_id || '—') + ')</span></td>'
           + '<td style="padding:6px 8px;border:1px solid #FDE68A">' + r.scope + '</td>'
           + '<td style="padding:6px 8px;border:1px solid #FDE68A">' + (r.pool_type === 'ho' ? 'HO' : 'Store') + '</td>'
           + '<td style="padding:6px 8px;border:1px solid #FDE68A;text-align:right">' + achCell + '</td>'
           + '<td style="padding:6px 8px;border:1px solid #FDE68A;text-align:right;color:#92400E;font-weight:700">' + aed(r.amount) + '</td></tr>';
      });
      h += '</table></div>';
    }

    box.innerHTML = h;
  } catch (e) {
    status.style.color = '#C62828';
    status.textContent = 'Error: ' + e.message;
  }
}

async function emailPayoutSheet() {
  const { y, m } = _payoutPeriod();
  const status = document.getElementById('payout-email-status');
  const emails = (document.getElementById('payout-emails').value || '').trim();
  if (!emails || emails.indexOf('@') === -1) {
    status.style.color = '#C62828';
    status.textContent = 'Enter at least one valid email address.';
    return;
  }
  status.style.color = '#666';
  status.textContent = 'Sending payout sheet…';
  try {
    const res = await fetch(API + '/incentive-pool/payout-sheet/email?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ year: Number(y), month: Number(m), recipients: emails }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    status.style.color = data.suppressed ? '#92400E' : '#2d6a4f';
    status.textContent = data.message || 'Sent.';
  } catch (e) {
    status.style.color = '#C62828';
    status.textContent = 'Error: ' + e.message;
  }
}


// ── Payout settlement ("Mark as PAID") — store-level + whole-month ──────────
var _payoutCtx = { y: null, m: null, stores: [] };

async function _payoutSettleEntries(entries, scope, branch) {
  try {
    const res = await fetch(API + '/incentive-settlements/settle', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind: 'payout', year: Number(_payoutCtx.y), month: Number(_payoutCtx.m),
        actor_employee_id: currentUser.employee_id, scope: scope, branch: branch || null, entries: entries,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    await previewPayoutSheet();
  } catch (e) {
    alert('Could not mark as paid: ' + e.message);
  }
}

// pt.359 — confirm with the Dirham glyph + thousands separator (confirmHTML from _dirham.js)
function _payoutConfirm(lead, amount, tail, chk) {
  var note = chk ? '<div style="margin-top:12px;padding:8px 10px;border-radius:8px;font-size:12px;line-height:1.5;background:' + (chk.ok ? '#ECFDF5;color:#065F46' : '#FFFBEB;color:#78350F') + '">' + chk.text + '</div>' : '';
  var html = '<div>' + lead + '</div><div data-testid="confirm-modal-amount" style="font-size:24px;font-weight:800;color:#36121B;margin:10px 0">' + aed(amount) + '</div>' + (tail ? '<div>' + tail + '</div>' : '') + note;
  return confirmHTML(html, { title: 'Mark PAID?', okLabel: chk && !chk.ok ? 'Mark PAID anyway' : 'Mark PAID' });
}

async function payoutSettleStore(branch) {
  const s = (_payoutCtx.stores || []).find(x => x.branch === branch);
  if (!s) return;
  const chk = await _payoutPreCheck('payout-settle-store');
  if (!await _payoutConfirm('Confirm you have PAID <b>' + branch + '</b> for this month:', s.amount, '', chk)) return;
  _payoutSettleEntries([{ settle_key: 'branch:' + branch, name: branch + ' store payout', branch: branch, amount: s.amount }], 'branch', branch);
}

async function payoutSettleEmployee(empId) {
  const e = (_payoutCtx.employees || []).find(x => String(x.employee_id) === String(empId));
  if (!e) return;
  if (!await _payoutConfirm('Confirm you have PAID <b>' + e.name + '</b> (' + empId + ') direct incentive for this month:', e.direct, '', null)) return;
  _payoutSettleEntries([{ settle_key: 'emp:' + empId, name: e.name + ' (direct payout)', branch: e.branch || null, amount: e.direct }], 'employee', e.branch || null);
}

async function payoutSettleMonth() {
  const stores = _payoutCtx.stores || [];
  if (!stores.length) return;
  const total = stores.reduce((a, s) => a + (s.amount || 0), 0);
  const chk = await _payoutPreCheck('payout-settle-month');
  if (!await _payoutConfirm('Mark the <b>WHOLE month</b> PAID across ' + stores.length + ' store(s):', total, '', chk)) return;
  const entries = stores.map(s => ({ settle_key: 'branch:' + s.branch, name: s.branch + ' store payout', branch: s.branch, amount: s.amount }));
  _payoutSettleEntries(entries, 'company', null);
}

async function payoutUnsettle(settleKey) {
  if (!confirm('Undo this settlement (mark as NOT paid)?')) return;
  try {
    const res = await fetch(API + '/incentive-settlements/unsettle', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind: 'payout', year: Number(_payoutCtx.y), month: Number(_payoutCtx.m),
        actor_employee_id: currentUser.employee_id, settle_keys: [settleKey],
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    await previewPayoutSheet();
  } catch (e) {
    alert('Could not undo: ' + e.message);
  }
}

function exportSettlements() {
  const { y, m } = _payoutPeriod();
  const url = API + '/incentive-settlements/export?year=' + y + '&month=' + m
    + '&requester_id=' + encodeURIComponent(currentUser.employee_id) + '&format=excel';
  window.open(url, '_blank');
}

// ── pt.361 — Prior-month adjustments (Finance / HR / 007 / SuperAdmin) ──────
function _payoutAdjHtml(pa, y, m) {
  if (!pa) return '';
  const aed = v => window.aedHTML(Number(v || 0));
  const signed = v => '<span style="font-weight:800;color:' + (v > 0 ? '#B45309' : v < 0 ? '#DC2626' : '#065F46') + '">' + (v > 0 ? '+' : v < 0 ? '−' : '') + aed(Math.abs(v)) + '</span>';
  const months = (pa.months || []).map(x => x.label.replace(' ' + x.year, '')).join(', ') + (pa.months && pa.months.length ? ' ' + pa.months[pa.months.length - 1].year : '');
  const rows = pa.rows || [];
  let h = '<details data-testid="payout-adjustments" ' + (pa.applied ? '' : 'open ') + 'style="margin-bottom:12px;border:1px solid ' + (pa.applied ? '#A7F3D0' : '#FCD34D') + ';background:' + (pa.applied ? '#F0FDF4' : '#FFFBEB') + ';border-radius:8px;padding:8px 12px">';
  h += '<summary style="cursor:pointer;font-weight:800;color:' + (pa.applied ? '#065F46' : '#92400E') + ';font-size:13px" data-testid="payout-adjustments-summary">'
    + (pa.applied ? '✔ Prior-month adjustments applied' : '⚖ Adjustments from closed months — not yet applied') + ' · net ' + signed(pa.total || 0) + ' across ' + rows.length + ' people</summary>';
  h += '<div style="font-size:11px;color:#555;margin:6px 0 8px">Closed months <b>' + _poolAttr(months) + '</b> compared <b>Paid</b> (incentive as originally calculated + top-ups HR marked PAID) with <b>Recalculated now</b>. '
    + '<span style="color:#B45309;font-weight:700">+ still due</span> is added to, <span style="color:#DC2626;font-weight:700">− overpaid</span> deducted from this month\'s payable'
    + (pa.applied ? ' — applied on ' + (pa.applied_at ? new Date(pa.applied_at).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '') + ' by ' + _poolAttr(pa.applied_by_name || pa.applied_by || '') + '. Only Finance / HR / 007 / SuperAdmin see this block.'
      : ' <b>only after you tap Apply</b>. Until then the payable below is unchanged. Only Finance / HR / 007 / SuperAdmin see this block.') + '</div>';
  h += '<div style="display:flex;gap:10px;flex-wrap:wrap;font-size:12px;margin-bottom:8px">'
    + '<span data-testid="payout-adj-due">Still due: ' + signed(pa.due_total || 0) + '</span>'
    + '<span data-testid="payout-adj-over">Overpaid: ' + signed(-(pa.overpaid_total || 0)) + '</span>'
    + '<span data-testid="payout-adj-net">Net: ' + signed(pa.total || 0) + '</span>'
    + '<span style="flex:1"></span>'
    + (pa.applied
      ? '<button class="btn btn-outline btn-sm" data-testid="payout-adj-undo" style="padding:2px 10px;font-size:11px;border-color:#B45309;color:#B45309" onclick="payoutAdjApply(true)">Undo apply</button>'
      : '<button class="btn btn-outline btn-sm" data-testid="payout-adj-refresh" style="padding:2px 10px;font-size:11px" onclick="payoutAdjRefresh()">↻ Recompute</button>'
        + (rows.length ? '<button class="btn btn-primary btn-sm" data-testid="payout-adj-apply" style="padding:2px 10px;font-size:11px;background:#92400E;border-color:#92400E" onclick="payoutAdjApply(false)">Apply to this month\'s payable</button>' : ''))
    + '</div>';
  if (!rows.length) { h += '<p data-testid="payout-adj-empty" style="font-size:12px;color:#065F46;margin:0">No differences ≥ 0.50 — the closed months reconcile with what was paid.</p></details>'; return h; }
  h += '<table style="width:100%;border-collapse:collapse;font-size:12px;background:#fff">';
  h += '<tr style="background:#F3F4F6"><th style="padding:5px 8px;text-align:left;border:1px solid #E5E7EB">Employee</th><th style="padding:5px 8px;text-align:left;border:1px solid #E5E7EB">Store</th>'
    + '<th style="padding:5px 8px;text-align:right;border:1px solid #E5E7EB">Paid (closed months)</th><th style="padding:5px 8px;text-align:right;border:1px solid #E5E7EB">Recalculated</th>'
    + '<th style="padding:5px 8px;text-align:right;border:1px solid #E5E7EB">Adjustment</th><th style="padding:5px 8px;text-align:left;border:1px solid #E5E7EB">By month</th></tr>';
  rows.forEach((r, i) => {
    h += '<tr data-testid="payout-adj-row-' + i + '"><td style="padding:5px 8px;border:1px solid #E5E7EB;font-weight:600">' + _poolAttr(r.name || r.employee_id) + ' <span style="color:#999">(' + r.employee_id + ')</span></td>'
      + '<td style="padding:5px 8px;border:1px solid #E5E7EB;color:#666">' + _poolAttr(r.branch || '') + '</td>'
      + '<td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:right">' + aed(r.paid_total) + '</td>'
      + '<td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:right">' + aed(r.now_total) + '</td>'
      + '<td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:right">' + signed(r.amount) + '</td>'
      + '<td style="padding:5px 8px;border:1px solid #E5E7EB;font-size:10.5px;color:#666">' + (r.breakdown || []).map(b => b.label.split(' ')[0].slice(0, 3) + ' ' + (b.difference > 0 ? '+' : '−') + Math.abs(b.difference).toFixed(2)).join(' · ') + '</td></tr>';
  });
  h += '</table></details>';
  return h;
}
async function payoutAdjRefresh() {
  const box = document.querySelector('[data-testid="payout-adjustments"]');
  if (box) box.querySelector('summary').textContent = 'Recomputing closed-month ledgers…';
  try {
    const r = await fetch(API + '/incentive-pool/prior-adjustments?year=' + _payoutCtx.y + '&month=' + _payoutCtx.m + '&employee_id=' + encodeURIComponent(currentUser.employee_id) + '&refresh=true');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    if (box) box.outerHTML = _payoutAdjHtml(d.prior_adjustments, _payoutCtx.y, _payoutCtx.m);
  } catch (e) { alert('Could not recompute: ' + e.message); }
}
async function payoutAdjApply(undo) {
  const mn = ['', 'January','February','March','April','May','June','July','August','September','October','November','December'][Number(_payoutCtx.m)] + ' ' + _payoutCtx.y;
  const html = undo
    ? '<div>Undo the prior-month adjustments applied to <b>' + mn + '</b>? The payable goes back to this month\'s own incentive only; the differences become pending again.</div>'
    : '<div>Apply the closed-month differences to <b>' + mn + '</b>?</div><div style="margin-top:8px;font-size:12.5px;color:#374151">Each person\'s <b>+ still due</b> is added to and <b>− overpaid</b> deducted from their payable this month. Store totals, Mark PAID amounts and the Excel sheet will include the adjustment. This is logged and can be undone before the month is marked PAID.</div>';
  if (!await confirmHTML(html, { title: undo ? 'Undo adjustments' : 'Apply adjustments', okLabel: undo ? 'Undo' : 'Apply' })) return;
  try {
    const r = await fetch(API + '/incentive-pool/prior-adjustments/' + (undo ? 'undo' : 'apply'), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: currentUser.employee_id, year: _payoutCtx.y, month: _payoutCtx.m }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    previewPayoutSheet();
  } catch (e) { alert((undo ? 'Undo' : 'Apply') + ' failed: ' + e.message); }
}

// pt.361 — one-tap "Close this month" (books closed through the month being viewed)
async function payoutCloseMonth() {
  const MN = ['', 'January','February','March','April','May','June','July','August','September','October','November','December'];
  const y = Number(_payoutCtx.y), m = Number(_payoutCtx.m);
  const html = '<div>Close incentive books through <b>' + MN[m] + ' ' + y + '</b>?</div><div style="margin-top:8px;font-size:12.5px;color:#374151">Every month up to then is treated as fully paid via payroll: audit top-ups read nil, this Payout Sheet shows "paid via payroll", employees see "Final — paid", and nothing can be settled or notified for those months. Finance / HR keep the Paid · Recalculated · Difference ledger.</div>';
  if (!await confirmHTML(html, { title: 'Close ' + MN[m] + ' ' + y, okLabel: 'Close this month' })) return;
  try {
    const r = await fetch(API + '/incentive-pool/books-closed', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: currentUser.employee_id, year: y, month: m, note: 'Closed from the Payout Sheet' }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    await _payoutBooksRender();
    previewPayoutSheet();
  } catch (e) { alert('Could not close the month: ' + e.message); }
}

// pt.361 — settlement history as Excel (same columns as the list)
async function payoutHistoryExcel() {
  const st = document.getElementById('payout-history-xlsx-status');
  if (st) st.textContent = 'Generating…';
  try {
    const res = await fetch(API + '/incentive-settlements/history.xlsx?kind=payout&year=' + _payoutCtx.y + '&month=' + _payoutCtx.m);
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + res.status)); }
    const blob = await res.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'settlement_history_' + _payoutCtx.y + '-' + String(_payoutCtx.m).padStart(2, '0') + '.xlsx';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    if (st) st.textContent = '✓ Downloaded';
  } catch (e) { if (st) st.textContent = e.message; }
}

async function payoutHistory() {
  const box = document.getElementById('payout-reconcile');
  if (!box) return;
  box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  box.innerHTML = '<div style="font-size:12px;color:#666">Loading settlement history…</div>';
  const aed = v => window.aedHTML(Number(v || 0));
  const when = iso => iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
  const mn = ['', 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][Number(_payoutCtx.m)] + ' ' + _payoutCtx.y;
  try {
    const res = await fetch(API + '/incentive-settlements/history?kind=payout&year=' + _payoutCtx.y + '&month=' + _payoutCtx.m);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    const ev = data.events || [];
    let h = '<div data-testid="payout-history" style="border:1px solid #E2C9D2;background:#FFF7FA;border-radius:8px;padding:12px">';
    h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><div style="font-size:13px;font-weight:800;color:#C04365">🕘 Settlement history — ' + mn + '</div>'
      + '<div style="display:flex;gap:6px;align-items:center"><span id="payout-history-xlsx-status" data-testid="payout-history-xlsx-status" style="font-size:11px;color:#666"></span>'
      + '<button class="btn btn-outline btn-sm" data-testid="payout-history-xlsx" style="padding:2px 8px;font-size:11px" onclick="payoutHistoryExcel()">⬇ Excel</button>'
      + '<button class="btn btn-outline btn-sm" data-testid="payout-history-close" style="padding:2px 8px;font-size:11px" onclick="previewPayoutSheet()">✕ Close</button></div></div>';
    if (!ev.length) { box.innerHTML = h + '<p data-testid="payout-history-empty" style="margin:8px 0 0;font-size:12px;color:#666">No settlements recorded yet for this month.</p></div>'; return; }
    const paid = ev.filter(e => e.action === 'settle').reduce((a, e) => a + (e.total_amount || 0), 0);
    const undone = ev.filter(e => e.action !== 'settle').reduce((a, e) => a + (e.total_amount || 0), 0);
    h += '<p style="margin:6px 0 10px;font-size:11px;color:#666">' + ev.length + ' event(s) · marked PAID <b>' + aed(paid) + '</b>' + (undone ? ' · undone <b>' + aed(undone) + '</b>' : '') + '</p>';
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    h += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">When (UAE)</th>'
       + '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Action</th>'
       + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Scope</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Amount</th>'
       + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">By</th></tr>';
    ev.forEach((e, i) => {
      const settle = e.action === 'settle';
      const pill = settle
        ? '<span style="background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">✔ PAID</span>'
        : '<span style="background:#F3F4F6;border:1px solid #D1D5DB;color:#6B7280;font-weight:700;border-radius:999px;padding:2px 8px;font-size:11px">↩ Undone</span>';
      const unit = e.scope === 'employee' ? 'person' : 'store';
      const scope = (e.scope === 'company' ? 'Whole month' : e.scope === 'branch' ? 'Store' : e.scope === 'employee' ? 'Individual' : 'Manual')
        + ' · ' + (e.count || 0) + ' ' + unit + ((e.count || 0) === 1 ? '' : 's') + (e.branch ? '<div style="font-size:10.5px;color:#6B7280">' + e.branch + '</div>' : '');
      h += '<tr data-testid="payout-history-row-' + i + '"' + (settle ? '' : ' style="opacity:.7"') + '><td style="padding:6px 8px;border:1px solid #eee;white-space:nowrap">' + when(e.at) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;text-align:center">' + pill + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee">' + scope + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right;font-weight:700">' + aed(e.total_amount) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;color:#444">' + (e.actor_name || e.actor || '') + (e.actor && e.actor_name ? ' <span style="color:#999">(' + e.actor + ')</span>' : '') + (e.note ? '<div style="font-size:10.5px;color:#6B7280">' + e.note + '</div>' : '') + '</td></tr>';
    });
    h += '</table></div>';
    box.innerHTML = h;
  } catch (e) {
    box.innerHTML = '<div data-testid="payout-history-error" style="color:#C62828;font-size:12px">Could not load history: ' + e.message + '</div>';
  }
}


// ── Reconciliation: Payout Sheet vs amounts marked PAID ─────────────────────
async function payoutReconcilePayments() {
  const { y, m } = _payoutPeriod();
  const box = document.getElementById('payout-reconcile');
  if (!box) return;
  box.innerHTML = '<div style="font-size:12px;color:#666">Reconciling payments…</div>';
  const aed = v => window.aedHTML(Number(v || 0));
  try {
    const res = await fetch(API + '/incentive-pool/settlement-reconciliation?year=' + y + '&month=' + m
      + '&employee_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    const ok = d.reconciled;
    let h = '<div data-testid="payout-reconcile-payments" style="border:1px solid ' + (ok ? '#A7F3D0' : '#FCD34D')
      + ';background:' + (ok ? '#ECFDF5' : '#FFFBEB') + ';border-radius:8px;padding:12px">';
    h += '<div style="font-size:13px;font-weight:800;color:' + (ok ? '#065F46' : '#92400E') + ';margin-bottom:2px">'
      + (ok ? '✓ Payments reconciled — every store paid matches the sheet'
            : '⚠ Payment reconciliation — ' + d.outstanding_count + ' outstanding'
              + (d.over_count ? ', ' + d.over_count + ' over-paid' : '')) + '</div>';
    h += '<p style="margin:0 0 10px;font-size:11px;color:#666">Sheet total (Direct + Store Pool): <b>' + aed(d.sheet_total)
      + '</b> · Paid: <b>' + aed(d.paid_total) + '</b> · Outstanding: <b>' + aed(d.outstanding_total)
      + '</b>.<br>HO Pool ' + aed(d.ho_pool_amount) + ' is distributed via the Head-Office process (not part of store settlements).</p>';
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    h += '<tr style="background:#F1F5F9"><th style="padding:6px 8px;text-align:left;border:1px solid #E2E8F0">Store</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #E2E8F0">Sheet</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #E2E8F0">Paid</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #E2E8F0">Outstanding</th>'
       + '<th style="padding:6px 8px;text-align:center;border:1px solid #E2E8F0">Status</th></tr>';
    const pill = (r) => {
      if (r.status === 'paid') return '<span style="background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">✔ Paid</span>';
      if (r.status === 'over') return '<span style="background:#FEE2E2;border:1px solid #FCA5A5;color:#991B1B;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">⛔ Over-paid</span>';
      if (r.status === 'partial') return '<span style="background:#FEF3C7;border:1px solid #FCD34D;color:#92400E;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">◑ Partial</span>';
      return '<span style="background:#FEF3C7;border:1px solid #FCD34D;color:#92400E;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">⏳ Outstanding</span>';
    };
    d.rows.forEach(r => {
      h += '<tr><td style="padding:6px 8px;border:1px solid #E2E8F0;font-weight:600">' + r.branch + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #E2E8F0;text-align:right">' + aed(r.expected) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #E2E8F0;text-align:right">' + aed(r.paid) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #E2E8F0;text-align:right;color:' + (r.outstanding > 0.5 ? '#B45309' : '#666') + '">' + aed(r.outstanding) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #E2E8F0;text-align:center">' + pill(r) + '</td></tr>';
    });
    h += '</table></div>';
    box.innerHTML = h;
  } catch (e) {
    box.innerHTML = '<div style="color:#C62828;font-size:12px">Error: ' + e.message + '</div>';
  }
}


// ── pt.358 Reconcile now: 3-way Staff Card ↔ Incentive Audit ↔ Payout Sheet (warn-only) ─
const _RECON_SRC = { staff_card: 'Staff Card', audit: 'Audit', payout: 'Payout Sheet' };
async function payoutAttributionReview() {
  const { y, m } = _payoutPeriod();
  const box = document.getElementById('payout-reconcile');
  if (!box) return;
  box.innerHTML = '<div data-testid="payout-reconcile-busy" style="font-size:12px;color:#666">⇄ Recomputing Staff Cards, Incentive Audit and Payout Sheet — about 15 seconds…</div>';
  const aed = v => (window.aedHTML ? window.aedHTML(Number(v || 0)) : 'AED ' + Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const td = (txt, extra) => '<td style="padding:6px 8px;border:1px solid #E5E7EB;' + (extra || '') + '">' + txt + '</td>';
  try {
    const res = await fetch(API + '/incentive-pool/reconciliation?year=' + y + '&month=' + m
      + '&employee_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    if (d.books_closed) {
      box.innerHTML = '<div data-testid="payout-reconcile-closed" style="border:1px solid #A7F3D0;background:#ECFDF5;border-radius:8px;padding:12px">'
        + '<div data-testid="payout-reconcile-headline" style="font-size:13px;font-weight:800;color:#065F46">🔒 ' + d.period_label + ' is closed — paid via payroll</div>'
        + '<p style="margin:4px 0 0;font-size:11px;color:#047857">' + d.books_closed.message + ' The 3-way check is informational for closed months; nothing is left to release.</p></div>';
      return;
    }
    const ok = d.mismatch_count === 0;
    let h = '<div data-testid="payout-reconcile-3way" style="border:1px solid ' + (ok ? '#A7F3D0' : '#FCD34D') + ';background:' + (ok ? '#ECFDF5' : '#FFFBEB') + ';border-radius:8px;padding:12px">';
    h += '<div data-testid="payout-reconcile-headline" style="font-size:13px;font-weight:800;color:' + (ok ? '#065F46' : '#92400E') + '">'
      + (ok ? '✓ Reconciled — ' + d.checked_count + ' sellers match on Staff Card, Incentive Audit and Payout Sheet'
            : '⚠ ' + d.mismatch_count + ' mismatch' + (d.mismatch_count === 1 ? '' : 'es') + ' across Staff Card / Audit / Payout — review before releasing (warn only, nothing is blocked)') + '</div>';
    h += '<p style="margin:4px 0 10px;font-size:11px;color:#666">' + d.period_label + ' · matched direct (75%) totals — Staff Card <b>' + aed(d.card_matched_direct_total)
      + '</b> · Audit <b>' + aed(d.audit_matched_direct_total) + '</b> · Payout <b>' + aed(d.payout_matched_direct_total)
      + '</b> · tolerance ' + aed(d.tolerance_aed) + ' / ' + d.tolerance_pct_points + ' pp</p>';
    if (!ok) {
      h += '<table style="width:100%;border-collapse:collapse;font-size:12px;background:#fff">';
      h += '<tr style="background:#FEF3C7"><th style="padding:6px 8px;text-align:left;border:1px solid #E5E7EB">Employee</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #E5E7EB">Branch</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #E5E7EB">Differs on</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #E5E7EB">Card</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #E5E7EB">Audit</th>'
         + '<th style="padding:6px 8px;text-align:right;border:1px solid #E5E7EB">Payout</th></tr>';
      d.mismatches.forEach(mm => {
        const gp = mm.issues.includes('gp') ? '<div style="font-size:10px;color:#6B7280">GP ' + aed(mm.card_gp) + ' / ' + aed(mm.audit_gp) + ' / ' + aed(mm.payout_gp) + '</div>' : '';
        const ach = mm.issues.includes('achievement') ? '<div style="font-size:10px;color:#6B7280">Ach ' + mm.card_ach + '% / ' + mm.audit_ach + '% / ' + mm.payout_ach + '%</div>' : '';
        h += '<tr data-testid="payout-reconcile-mismatch-' + (mm.employee_id || '') + '">'
          + td('<b>' + mm.name + '</b> <span style="color:#999">(' + (mm.employee_id || '—') + ')</span>' + gp + ach)
          + td(mm.branch || '') + td(mm.issues.join(', '), 'color:#92400E;font-weight:700')
          + td(aed(mm.card_direct), 'text-align:right') + td(aed(mm.audit_direct), 'text-align:right') + td(aed(mm.payout_direct), 'text-align:right') + '</tr>';
      });
      h += '</table>';
    }
    const cb = d.open_capped_bills || { count: 0 };
    if (cb.count > 0) {
      const perBranch = Object.keys(cb.by_branch || {}).map(b => b + ' ' + cb.by_branch[b].count).join(', ');
      h += '<div data-testid="payout-reconcile-capped" style="margin-top:10px;background:#fff;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;font-size:12px;color:#78350F">'
        + '⚠ <b>' + cb.count + ' capped bill' + (cb.count === 1 ? '' : 's') + ' still under review</b> — ' + aed(cb.excluded_gp) + ' GP not counted on any surface (' + perBranch + '). '
        + 'Review in <a href="#" onclick="navigate(\'sales-analysis\');return false;" style="color:#7A1E38;font-weight:700">Sales Analysis → Profit warnings</a> before payout.</div>';
    }
    if ((d.missing || []).length) {
      h += '<details data-testid="payout-reconcile-missing" style="margin-top:10px;font-size:11px;color:#4B5563"><summary style="cursor:pointer;font-weight:700">ℹ ' + d.missing.length + ' present in only some sources (info — usually no login / unlinked spelling)</summary><ul style="margin:6px 0 0 16px;padding:0">'
        + d.missing.map(x => '<li>' + x.name + ' (' + x.employee_id + ') · ' + (x.branch || '') + ' — not in ' + x.missing_from.map(k => _RECON_SRC[k] || k).join(', ') + '</li>').join('') + '</ul></details>';
    }
    // ---- Unlinked salespeople — one-tap "Link now" (feeds Salesperson Linking) ----
    h += '<div id="attr-unlinked" data-testid="payout-unlinked" style="margin-top:12px;font-size:12px;color:#666">Checking for unlinked sales names…</div>';
    h += '</div>';
    box.innerHTML = h;
    _renderUnlinkedSalespeople();
    return d;
  } catch (e) {
    box.innerHTML = '<div data-testid="payout-reconcile-error" style="color:#C62828;font-size:12px">Error: ' + e.message + '</div>';
    return null;
  }
}

// pt.359 — "Reconcile before pay": run the 3-way check, then build the confirm text (warn-only — never blocks).
async function _payoutPreCheck(btnTestId) {
  const btns = document.querySelectorAll('[data-testid="' + btnTestId + '"], [data-testid="payout-settle-month"], [data-testid="payout-settle-store"]');
  btns.forEach(b => { b.disabled = true; b.dataset.label = b.textContent; b.textContent = 'Checking…'; });
  const box = document.getElementById('payout-reconcile');
  if (box && box.scrollIntoView) box.scrollIntoView({ block: 'nearest' });
  let d = null;
  try { d = await payoutAttributionReview(); } finally { btns.forEach(b => { b.disabled = false; b.textContent = b.dataset.label || b.textContent; }); }
  if (!d) return { ok: false, text: 'The 3-way check could not run — you can still mark PAID, but please re-check afterwards.' };
  const capped = (d.open_capped_bills || {}).count || 0;
  const parts = [];
  if (d.mismatch_count > 0) parts.push(d.mismatch_count + ' seller(s) differ between Staff Card / Audit / Payout');
  if (capped > 0) parts.push(capped + ' capped bill(s) still under review (GP not counted anywhere)');
  if (!parts.length) return { ok: true, text: '✓ 3-way check clean — ' + d.checked_count + ' sellers match on Staff Card, Audit and Payout.' };
  return { ok: false, text: '⚠ ' + parts.join(' · ') + '. Nothing is blocked — details are shown above the table.' };
}

async function _renderUnlinkedSalespeople() {
  const el = document.getElementById('attr-unlinked');
  if (!el) return;
  try {
    const res = await fetch(API + '/salesperson-aliases');
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    const unmatched = (d.unmatched || []).filter(u => u.suggestion);
    const noSug = (d.unmatched || []).filter(u => !u.suggestion).length;
    const highCount = (d.summary || {}).high_confidence || 0;
    if (!unmatched.length && !noSug) {
      el.innerHTML = '<div style="color:#065F46;font-weight:700">✓ Every sales name is linked to an employee.</div>';
      return;
    }
    let h = '<div style="border-top:1px dashed #BFDBFE;padding-top:10px">';
    h += '<div style="font-size:13px;font-weight:800;color:#1E40AF;margin-bottom:2px;display:flex;align-items:center;gap:10px;flex-wrap:wrap">🔗 Unlinked sales names — link to fix attribution (' + (unmatched.length + noSug) + ')'
      + (highCount > 0 ? '<button class="btn btn-success btn-sm" data-testid="payout-auto-link-btn" style="padding:2px 10px;font-size:11px" onclick="payoutAutoLinkHighConfidence()">⚡ Auto-link ' + highCount + ' high-confidence</button>' : '')
      + '</div>';
    h += '<p style="margin:0 0 8px;font-size:11px;color:#666">These POS names don\'t resolve to any employee, so their sales/incentive can\'t be attributed. '
      + (highCount > 0 ? 'Tap <b>Auto-link</b> for the safe high-confidence ones, or ' : 'Tap ')
      + '<b>Link</b> per row, or open <b>Salesperson Linking</b> for the rest.</p>';
    if (unmatched.length) {
      h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
      h += '<tr style="background:#DBEAFE"><th style="padding:6px 8px;text-align:left;border:1px solid #BFDBFE">Sales name</th>'
         + '<th style="padding:6px 8px;text-align:left;border:1px solid #BFDBFE">Suggested employee</th>'
         + '<th style="padding:6px 8px;text-align:center;border:1px solid #BFDBFE">Action</th></tr>';
      unmatched.slice(0, 30).forEach((u, i) => {
        const badge = u.confidence === 'high'
          ? ' <span style="background:#DCFCE7;border:1px solid #86EFAC;color:#166534;font-size:10px;font-weight:700;border-radius:999px;padding:1px 6px">high</span>'
          : ' <span style="background:#FEF3C7;border:1px solid #FCD34D;color:#92400E;font-size:10px;font-weight:600;border-radius:999px;padding:1px 6px">review</span>';
        h += '<tr id="unlinked-row-' + i + '"><td style="padding:6px 8px;border:1px solid #BFDBFE;font-weight:600">' + u.sales_name + '</td>'
          + '<td style="padding:6px 8px;border:1px solid #BFDBFE">' + u.suggestion.name + ' <span style="color:#999">(' + u.suggestion.employee_id + ')</span>' + badge + '</td>'
          + '<td style="padding:6px 8px;border:1px solid #BFDBFE;text-align:center">'
          + '<button class="btn btn-success btn-sm" data-testid="link-now-' + i + '" style="padding:2px 10px;font-size:11px" '
          + 'onclick="linkSalespersonNow(\'' + _poolAttr(u.sales_name) + '\',\'' + _poolAttr(u.suggestion.employee_id) + '\',\'' + _poolAttr(u.suggestion.name) + '\',' + i + ')">Link</button></td></tr>';
      });
      h += '</table>';
    }
    if (noSug) {
      h += '<p style="margin:8px 0 0;font-size:11px;color:#92400E">' + noSug + ' more name(s) have no clear match — resolve them in <b>Salesperson Linking</b>.</p>';
    }
    h += '</div>';
    el.innerHTML = h;
  } catch (e) {
    el.innerHTML = '<div style="color:#C62828;font-size:12px">Could not load unlinked names: ' + e.message + '</div>';
  }
}

async function linkSalespersonNow(salesName, empId, empName, rowIdx) {
  if (!confirm('Link sales name "' + salesName + '" → ' + empName + ' (' + empId + ')?')) return;
  try {
    const res = await fetch(API + '/salesperson-aliases', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sales_name: salesName, employee_id: empId, requester_id: currentUser.employee_id }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    const row = document.getElementById('unlinked-row-' + rowIdx);
    if (row) row.innerHTML = '<td colspan="3" style="padding:6px 8px;border:1px solid #BFDBFE;color:#065F46;font-weight:700">✓ Linked "' + salesName + '" → ' + empName + '. Re-run Attribution Review to refresh.</td>';
  } catch (e) {
    alert('Could not link: ' + e.message);
  }
}

async function payoutAutoLinkHighConfidence() {
  if (!confirm('Auto-link all HIGH-confidence sales names (unique match, same first name, ≥2 matching parts)? You can Unlink any afterwards in Salesperson Linking.')) return;
  const el = document.getElementById('attr-unlinked');
  try {
    const res = await fetch(API + '/salesperson-aliases/auto-link', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ requester_id: currentUser.employee_id }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    if (el) el.innerHTML = '<div style="color:#065F46;font-weight:700;font-size:13px">✓ Auto-linked ' + d.linked_count + ' name(s): '
      + (d.linked || []).map(x => x.sales_name + ' → ' + x.employee_name).join('; ')
      + '. Re-run Attribution Review to refresh.</div>';
  } catch (e) {
    if (el) el.innerHTML = '<div style="color:#C62828;font-size:12px">Auto-link failed: ' + e.message + '</div>';
  }
}

async function payoutEmployeeHistory(empId) {
  const e = (_payoutCtx.employees || []).find(x => String(x.employee_id) === String(empId));
  const box = document.getElementById('payout-reconcile');
  if (!box) return;
  box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  box.innerHTML = '<div style="font-size:12px;color:#666">Loading payment history…</div>';
  const aed = v => window.aedHTML(Number(v || 0));
  try {
    const res = await fetch(API + '/incentive-settlements/employee-history?employee_id=' + encodeURIComponent(empId)
      + '&requester_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    let h = '<div data-testid="payout-employee-history" style="border:1px solid #E2C9D2;background:#FFF7FA;border-radius:8px;padding:12px">';
    h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><div style="font-size:13px;font-weight:800;color:#C04365">📋 Payment history — ' + (d.name || empId) + ' <span style="color:#999">(' + empId + ')</span></div>'
      + '<button class="btn btn-outline btn-sm" style="padding:2px 8px;font-size:11px" onclick="previewPayoutSheet()">✕ Close</button></div>';
    if (!d.records || !d.records.length) {
      h += '<p style="margin:8px 0 0;font-size:12px;color:#666">No individual payments recorded yet for this employee. When you mark them PAID (individually) it will appear here.</p></div>';
      box.innerHTML = h; return;
    }
    h += '<p style="margin:6px 0 10px;font-size:11px;color:#666">Total settled (active): <b>' + aed(d.total_paid) + '</b> across ' + d.count + ' record(s).</p>';
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    h += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Period</th>'
       + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Type</th>'
       + '<th style="padding:6px 8px;text-align:right;border:1px solid #eee">Amount</th>'
       + '<th style="padding:6px 8px;text-align:left;border:1px solid #eee">Marked by</th>'
       + '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Status</th></tr>';
    d.records.forEach(r => {
      const when = r.settled_at ? new Date(r.settled_at).toLocaleDateString('en-GB') : '';
      const kindLabel = r.kind === 'payout' ? 'Monthly payout' : (r.kind === 'audit_topup' ? 'Audit top-up' : r.kind);
      const status = r.active
        ? '<span style="background:#D1FAE5;border:1px solid #6EE7B7;color:#065F46;font-weight:800;border-radius:999px;padding:2px 8px;font-size:11px">✔ PAID</span>'
        : '<span style="background:#F3F4F6;border:1px solid #D1D5DB;color:#6B7280;font-weight:700;border-radius:999px;padding:2px 8px;font-size:11px">↩ Undone</span>';
      h += '<tr' + (r.active ? '' : ' style="opacity:.6"') + '><td style="padding:6px 8px;border:1px solid #eee;font-weight:600">' + r.period_label + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee">' + kindLabel + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;text-align:right">' + aed(r.amount) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;color:#666">' + (r.settled_by_name || '') + (when ? ' · ' + when : '') + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #eee;text-align:center">' + status + '</td></tr>';
    });
    h += '</table></div>';
    box.innerHTML = h;
  } catch (e) {
    box.innerHTML = '<div style="color:#C62828;font-size:12px">Error: ' + e.message + '</div>';
  }
}
