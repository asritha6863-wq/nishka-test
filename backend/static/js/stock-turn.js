// ============ STOCK TURN ============
// Product- and category-level stock turn (inventory velocity), branch-wise.
// Stock Turn = ((net sales qty / days) * 365) / average stock, on WEIGHT (g)
// and PIECES. Average / Proposal stock are uploaded via an Excel template.
// Scope: server-side via currentUser.employee_id (directors see own branch).

let _st_data = null;
let _st_unit = 'wt';           // 'wt' | 'pcs'
let _st_branch = 'all';
let _st_from = '';
let _st_to = '';
let _st_open = {};             // branch::category -> bool
let _st_alerts = false;        // alerts-only view
let _st_compare = false;       // branch-compare view
let _st_cmp_cat = '';          // selected category for compare
let _st_slow = 2;              // slow if turn < this
let _st_over = 0;              // overstock if avg > proposal by this %
let _st_prev = {};             // branch::category -> previous-period turn {wt, pcs}
// pt.126 — Value/Weight Stock Turn from daily current-stock uploads
let _st_valueMode = false;     // true → show the new daily-stock value/weight turn
let _st_trend = false;         // pt.149 — month-vs-month rotation trends view
let _st_uploadStatus = null;   // pt.149 — per-branch upload staleness (reminder)
let _stv_data = null;          // value-report payload
let _stv_snaps = [];           // uploaded daily snapshots
let _stv_snaps_total_files = 0;
let _st_uploads = [];          // pt.126.16 — upload history (shared by both views)
let _st_uploads_total_files = 0;
let _st_can_delete = false;    // pt.127 — caller may delete a snapshot (server-decided)
// pt.166 — Upload History is collapsed by default (long list) + paginated.
let _stUploadsOpen = { std: false, val: false };
let _stUploadsShowAll = { std: false, val: false };
// pt.167 — quick find within Upload History (branch + date).
let _stUploadsFilter = { std: { branch: '', date: '' }, val: { branch: '', date: '' } };
const _ST_UPLOADS_LIMIT = 12;
let _st_audit = [];            // pt.128 — upload/delete change log events
let _st_audit_counts = { upload: 0, delete: 0 };
let _stv_branches = [];        // branch list for the upload picker
let _stv_branch = '';          // selected branch for upload
let _st_annualised = false;    // pt.130 — value view: show turn as a full-year projection
let _st_inception = '';        // pt.130 — earliest daily-stock date in scope (for 'Till Date')
let _stv_date = '';            // selected date for upload (YYYY-MM-DD)
// pt.158.2 — Upload Preview (confirm before save), Missing-Day Alert, Scrap panel
let _stv_pending = null;       // { mode:'single'|'bulk', files:[File], branch, date, resp }
let _stv_gapPending = null;    // pt.159 — {branch,date} to prep upload after switching to Value view
let _st_missing = null;        // missing-days payload (gap detection)
let _st_settings = null;       // pt.160.1 — turn settings (branch_targets, diff thresholds)
let _stv_expanded = {};        // pt.162 — expanded product-type drill-downs, keyed "branch|code"
let _stv_type_expanded = {};   // pt.227 — expanded karat drill-downs, keyed "branch|code|type"
let _st_gapSort = 'none';      // pt.268 — product-table GAP % sort: none | over (overstocked first) | short (short first)

// pt.268 — GAP % = (proposal − avg) / proposal. Negative → holding MORE than
// proposed (overstocked); positive → short of the proposal. null when no proposal.
function _stGapPct(p, wt) {
  const prop = wt ? p.proposal_stock_wt : p.proposal_stock_pcs;
  const avg = wt ? p.avg_stock_wt : p.avg_stock_pcs;
  return prop > 0 ? ((prop - avg) / prop) * 100 : null;
}
function _stGapCell(g) {
  if (g === null || g === undefined) return '<span style="color:#94A3B8">—</span>';
  const color = g <= -5 ? '#B42318' : (g >= 5 ? '#C2620E' : '#64748B');
  return '<span style="color:' + color + ';font-weight:800">' + (g >= 0 ? '▼' : '▲') + ' ' + Math.abs(Math.round(g)) + '%</span>';
}
function _stGapSorted(products, wt) {
  if (_st_gapSort === 'none') return products.map((p, i) => [p, i]);
  const rows = products.map((p, i) => [p, i, _stGapPct(p, wt)]);
  const nulls = rows.filter(r => r[2] === null), vals = rows.filter(r => r[2] !== null);
  vals.sort((a, b) => _st_gapSort === 'over' ? a[2] - b[2] : b[2] - a[2]);
  return vals.concat(nulls);
}
function _stGapSortCycle() {
  _st_gapSort = _st_gapSort === 'none' ? 'over' : (_st_gapSort === 'over' ? 'short' : 'none');
  _stRender();
}
let _stv_scrap = null;         // scrap/dust snapshots payload
let _stv_purity = null;        // pt.196 — purity data-quality audit (name karat ≠ typed)
let _stv_scrap_wa = null;      // pt.167 — per-store old-gold WhatsApp send data
function _stTrend(cur, prev) {
  if (cur === null || cur === undefined || prev === null || prev === undefined) return '';
  const d = cur - prev;
  if (Math.abs(d) < 0.05) return `<span style="display:inline-flex;align-items:center;gap:2px;background:#F1F5F9;color:#94A3B8;font-size:10px;font-weight:800;border-radius:999px;padding:2px 7px;margin-right:6px"><i class="fas fa-minus"></i>flat</span>`;
  const up = d > 0;
  return `<span style="display:inline-flex;align-items:center;gap:2px;background:${up ? '#DCFCE7' : '#FEE2E2'};color:${up ? '#15803D' : '#B91C1C'};font-size:10px;font-weight:800;border-radius:999px;padding:2px 7px;margin-right:6px"><i class="fas fa-arrow-${up ? 'up' : 'down'}"></i>${up ? '+' : ''}${d.toFixed(2)}×</span>`;
}
const _ST_PUR_ORDER = { '24K': 0, '22K': 1, '18K': 2, '14K': 3 };
const _stPurRank = p => (p in _ST_PUR_ORDER ? _ST_PUR_ORDER[p] : 90);

const _ST_FLAG_META = {
  dead: { label: 'DEAD', bg: '#FEE2E2', fg: '#B91C1C' },
  slow: { label: 'SLOW', bg: '#FEF9C3', fg: '#A16207' },
  overstock: { label: 'OVERSTOCK', bg: '#E0E7FF', fg: '#4338CA' },
};

// Flag a product for the active unit: DEAD = stock but no sales; SLOW = turn
// below threshold; OVERSTOCK = holding more than the proposed stock.
function _stFlags(p, wt, slow, overMargin) {
  const avg = wt ? p.avg_stock_wt : p.avg_stock_pcs;
  const sold = wt ? p.sales_wt : p.sales_pcs;
  const turn = wt ? p.stock_turn_wt : p.stock_turn_pcs;
  const prop = wt ? p.proposal_stock_wt : p.proposal_stock_pcs;
  const flags = [];
  if (avg > 0) {
    if (sold <= 0) flags.push('dead');
    else if (turn !== null && turn !== undefined && turn < slow) flags.push('slow');
  }
  if (prop > 0 && avg > prop * (1 + (overMargin || 0) / 100)) flags.push('overstock');
  return flags;
}

function _stEid() {
  return (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) ? currentUser.employee_id : '';
}
function _stPad(n) { return String(n).padStart(2, '0'); }
function _stISO(d) { return d.getFullYear() + '-' + _stPad(d.getMonth() + 1) + '-' + _stPad(d.getDate()); }
function _stDisplay(iso) { if (!iso || iso.length < 10) return iso || ''; const p = iso.substring(0, 10).split('-'); return p[2] + '/' + p[1] + '/' + p[0]; }
// pt.164 — uniform DD/MM/YYYY date fields. Native <input type=date> renders in the
// BROWSER's locale (e.g. MM/DD/YYYY on en-US machines), breaking the app's DD/MM/YYYY
// standard. We show a text box that always displays DD/MM/YYYY and a hidden native
// picker (calendar icon) to keep the click-to-pick UX. The JS vars stay ISO (YYYY-MM-DD).
function _stISOfromDMY(s) {
  const m = String(s || '').match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
  if (!m) return '';
  const dd = +m[1], mm = +m[2], yy = +m[3];
  if (mm < 1 || mm > 12 || dd < 1 || dd > 31) return '';
  const dt = new Date(yy, mm - 1, dd);
  if (dt.getFullYear() !== yy || dt.getMonth() !== mm - 1 || dt.getDate() !== dd) return '';
  return m[3] + '-' + m[2] + '-' + m[1];
}
function _stDateSet(id, iso) {
  if (id === 'st-from') _st_from = iso;
  else if (id === 'st-to') _st_to = iso;
  else if (id === 'stv-date') _stv_date = iso;
}
function _stDateMask(inp) {
  let v = inp.value.replace(/[^0-9]/g, '').slice(0, 8);
  let out = v;
  if (v.length > 4) out = v.slice(0, 2) + '/' + v.slice(2, 4) + '/' + v.slice(4);
  else if (v.length > 2) out = v.slice(0, 2) + '/' + v.slice(2);
  inp.value = out;
  const iso = _stISOfromDMY(out);
  const pk = document.getElementById(inp.id + '_pick');
  if (pk) pk.value = iso;
  if (iso) _stDateSet(inp.id, iso);
}
function _stDatePickSync(pk) {
  const id = pk.id.replace(/_pick$/, '');
  const txt = document.getElementById(id);
  const m = String(pk.value || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m && txt) { txt.value = m[3] + '/' + m[2] + '/' + m[1]; _stDateSet(id, pk.value); }
}
function _stDateField(id, iso) {
  const disp = _stDisplay(iso || '');
  return '<div style="position:relative;display:inline-block;margin-top:3px">'
    + '<input type="text" id="' + id + '" data-testid="' + id + '" value="' + (disp || '') + '" placeholder="DD/MM/YYYY" maxlength="10" inputmode="numeric" autocomplete="off" oninput="_stDateMask(this)" style="padding:7px 34px 7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;width:132px;box-sizing:border-box">'
    + '<span style="position:absolute;right:9px;top:50%;transform:translateY(-50%);pointer-events:none;display:flex"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#4338CA" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg></span>'
    + '<input type="date" id="' + id + '_pick" data-testid="' + id + '-pick" value="' + (iso || '') + '" onchange="_stDatePickSync(this)" onclick="try{this.showPicker()}catch(e){}" title="Pick date" style="position:absolute;right:0;top:0;width:34px;height:100%;opacity:0;cursor:pointer;border:0;padding:0;margin:0">'
    + '</div>';
}

function _stFmtWt(n) { return Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' g'; }
// Diamond Jewellery is measured in carats (ct); everything else in grams (g).
function _stFmtW(n, u) { return Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + (u === 'ct' ? 'ct' : 'g'); }
function _stCatUnit(cat) { return String(cat || '').toUpperCase() === 'DIAMOND JEWELLERY' ? 'ct' : 'g'; }
function _stFmtTurn(t) { return (t === null || t === undefined) ? '—' : Number(t).toFixed(2) + '×'; }
// pt.126.12 — AED (cost) formatter for studded value columns.
function _stFmtAED(n) { return 'AED ' + Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 }); }
// Turn colour is GOAL-relative (pt.106): healthy at/above the category's goal,
// warning at half-goal, slow/dead below. Diamonds carry a lower goal than gold.
function _stTurnColor(t, goal) {
  goal = goal || 4;
  if (t === null || t === undefined) return { bg: '#F1F5F9', fg: '#64748B' };
  if (t >= goal) return { bg: '#DCFCE7', fg: '#15803D' };
  if (t >= goal * 0.5) return { bg: '#FEF9C3', fg: '#A16207' };
  return { bg: '#FEE2E2', fg: '#B91C1C' };
}
// Resolve a category's configured turn goal from the loaded report settings.
function _stCatGoal(catName) {
  const g = (_st_data && _st_data.turn_goals) || {};
  const u = String(catName || '').toUpperCase();
  if (u === 'GOLD COINS & BARS') return g.coins_turn || 6;
  if (u === 'DIAMOND JEWELLERY') return g.diamond_turn || 2;
  return g.jewellery_turn || 4;
}
// pt.106 — diamond stock valuation note (avg carats × realised AED/carat).
function _stStoneNote(cat, rate) {
  if (String(cat.category || '').toUpperCase() !== 'DIAMOND JEWELLERY') return '';
  rate = rate || 0;
  if (rate <= 0 || !(cat.avg_stock_wt > 0)) return '';
  const val = Math.round(cat.avg_stock_wt * rate);
  return `<div data-testid="st-diamond-note-${cat.category}" style="display:flex;align-items:center;gap:5px;padding:6px 12px;background:#F5F3FF;border-left:3px solid #7C3AED;font-size:11px;font-weight:700;color:#6D28D9"><i class="fas fa-gem"></i>Diamond stock ≈ AED ${val.toLocaleString()} · ${Number(cat.avg_stock_wt).toLocaleString(undefined, { maximumFractionDigits: 2 })} ct @ AED ${Number(rate).toLocaleString(undefined, { maximumFractionDigits: 0 })}/ct</div>`;
}
// pt.365 — server-decided (Permission Center "Set targets" on Stock Turn, or SuperAdmin). Role alone no longer qualifies;
// the role list is only a fallback while the flag has not been fetched yet.
let _st_can_set_targets = null;
function _stIsGoalAdmin() {
  if (_st_can_set_targets !== null) return _st_can_set_targets === true;
  return typeof currentUser !== 'undefined' && currentUser && ['superadmin', 'coo', 'chairman', 'md', 'hr'].includes(String(currentUser.role || '').toLowerCase());
}
async function _stLoadGoalAdmin() {
  if (_st_can_set_targets !== null) return;
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/settings?employee_id=' + encodeURIComponent(_stEid()));
    if (r.ok) { const d = await r.json(); _st_can_set_targets = d.can_edit_targets === true; }
  } catch (e) { /* keep the role fallback */ }
}
// pt.367 — shown in place of the Goals button for users without "Set targets": explains the grant + one-tap ask.
function _stTargetsHintHtml(prefix) {
  return `<span data-testid="${prefix}-targets-hint" title="Setting targets is a Permission Center grant — an admin opens Permission Center → Stock Turn and ticks 'Set targets' for you. Everything else here stays available." style="display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border:1px dashed #C7D2FE;border-radius:6px;background:#F5F7FF;color:#4338CA;font-size:11.5px;font-weight:600"><i class="fas fa-lock" style="font-size:10px"></i>Targets are view-only for you<button onclick="_stAskTargetsAccess(this)" data-testid="${prefix}-targets-ask" style="padding:3px 9px;border:1px solid #4338CA;border-radius:999px;background:#fff;color:#4338CA;font-size:11px;font-weight:800;cursor:pointer">Ask an admin</button></span>`;
}
async function _stAskTargetsAccess(btn) {
  if (btn) { btn.disabled = true; btn.textContent = 'Asking…'; }
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/targets/request-access?employee_id=' + encodeURIComponent(_stEid()), { method: 'POST' });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    alert(d.message || 'Request sent.');
    if (btn) btn.textContent = d.already ? 'Already granted' : 'Asked ✓';
  } catch (e) {
    alert('Could not send the request: ' + e.message);
    if (btn) { btn.disabled = false; btn.textContent = 'Ask an admin'; }
  }
}
// pt.160.1 — Value-Turn category codes ↔ labels (for the target grid & diff %).
const _STV_CATS = [['GJW', 'Gold Jewellery'], ['GCGB', 'Gold Coins & Bars'], ['DJW', 'Diamond'], ['PRJW', 'Precious'], ['UDJW', 'Uncut'], ['PTJW', 'Platinum']];
// pt.171 — studded lines that also carry an AED value proposal.
const _STV_VAL_CATS = [['DJW', 'Diamond'], ['PRJW', 'Precious'], ['UDJW', 'Uncut'], ['PTJW', 'Platinum']];
// pt.171 — weight/carat unit per category (Diamond = ct, everything else = g).
function _stPropUnit(code) { return code === 'DJW' ? 'ct' : 'g'; }
// pt.162 — product types for the per-store×category×type targets editor.
const _STV_PTYPES = [['CHAIN', 'Chain'], ['BANGLE', 'Bangle'], ['RING', 'Ring'], ['EARRING', 'Earring'], ['PENDANT', 'Pendant'], ['NECKLACE', 'Necklace'], ['BRACELET', 'Bracelet'], ['SET', 'Set'], ['COINBAR', 'Coin / Bar']];
// pt.347 — product types come from the backend (built-ins + admin-defined); fixed karat boxes per category.
const _STV_FIXED_KARATS_FALLBACK = { GJW: ['22K', '18K', '14K'], DJW: ['22K', '18K', '14K'], PRJW: ['22K', '18K', '14K'], UDJW: ['22K', '18K', '14K'], GCGB: ['24K', '22K'] };
let _stPtypeDraft = null;   // [{label, keywords[]}] custom types being edited in the Turn Goals window
function _stProductTypes() {
  const src = (_stv_data && _stv_data.product_types) || (_st_settings && _st_settings.product_types) || null;
  if (src && src.length) return src.map(function (t) { return { code: t.code, label: t.label, builtin: !!t.builtin, keywords: t.keywords || [] }; });
  return _STV_PTYPES.map(function (p) { return { code: p[0], label: p[1], builtin: true, keywords: [] }; });
}
function _stPtypesForCategory(code) {
  const all = _stProductTypes();
  if (code === 'GCGB' || code === 'SCSB') return all.filter(function (t) { return t.code === 'COINBAR' || t.code === 'OTHER'; });
  return all.filter(function (t) { return t.code !== 'COINBAR'; });
}
function _stFixedKarats(code) {
  const fk = (_stv_data && _stv_data.fixed_karats) || (_st_settings && _st_settings.fixed_karats) || _STV_FIXED_KARATS_FALLBACK;
  return (fk && fk[code]) ? fk[code].slice() : [];
}
let _stTypeDraft = {};         // pt.162 — draft {BRANCH:{CODE:{TYPE:val}}} in the dialog
let _stTypeKaratDraft = {};    // pt.227 — draft {BRANCH:{CODE:{TYPE:{KARAT:val}}}} in the dialog
function _stAllBranches() {
  const set = {};
  (((_stv_data && _stv_data.branches) || [])).forEach(b => { if (b && b.branch) set[b.branch] = 1; });
  (((_st_data && _st_data.branches) || [])).forEach(b => { if (b && b.branch) set[b.branch] = 1; });
  Object.keys(((_st_settings && _st_settings.branch_targets) || {})).forEach(b => { set[b] = 1; });
  return Object.keys(set).sort();
}
// Gold Coins & Bars is intentionally IN Stock Turn (bullion velocity) — flag it
// so directors see at a glance it's counted alongside jewellery.
function _stBullionTag(cat) {
  return cat === 'GOLD COINS & BARS'
    ? `<span data-testid="st-bullion-${cat}" style="display:inline-flex;align-items:center;gap:3px;background:#FEF3C7;border:1px solid #FBBF24;color:#92400E;font-size:9px;font-weight:800;letter-spacing:.3px;border-radius:999px;padding:1px 7px;margin-left:8px;vertical-align:middle"><i class="fas fa-coins"></i>BULLION</span>`
    : '';
}
// Bullion turns faster than jewellery — one-line velocity + stock-level insight.
function _stBullionNote(cat, wt) {
  if (cat.category !== 'GOLD COINS & BARS') return '';
  const turn = wt ? cat.stock_turn_wt : cat.stock_turn_pcs;
  if (turn === null || turn === undefined) return '';
  const avg = wt ? cat.avg_stock_wt : cat.avg_stock_pcs;
  const prop = wt ? cat.proposal_stock_wt : cat.proposal_stock_pcs;
  let verdict, color;
  if (turn >= 6) { verdict = 'moving fast'; color = '#15803D'; }
  else if (turn >= 3) { verdict = 'turning steadily'; color = '#A16207'; }
  else { verdict = 'moving slowly'; color = '#B91C1C'; }
  let stock = '';
  if (prop > 0) {
    if (avg > prop * 1.1) stock = ' · overstocked, ease orders';
    else if (avg < prop * 0.9) stock = ' · understocked, top up';
    else stock = ' · stock level healthy';
  }
  return `<div data-testid="st-bullion-note-${cat.category}" style="display:flex;align-items:center;gap:5px;padding:6px 12px;background:#FFFBEB;border-left:3px solid ${color};font-size:11px;font-weight:700;color:${color}"><i class="fas fa-coins"></i>Coins ${verdict} — ${Number(turn).toFixed(2)}× turn${stock}</div>`;
}

async function renderStockTurn(c) {
  if (!c) return;
  await _stLoadGoalAdmin();
  if (!_st_from || !_st_to) {
    const n = new Date();
    const s = new Date(n.getFullYear(), n.getMonth() - 1, 1);
    const e = new Date(n.getFullYear(), n.getMonth(), 0);
    _st_from = _stISO(s); _st_to = _stISO(e);
  }
  c.innerHTML = `
    <div style="padding:22px;max-width:1320px;margin:0 auto">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px">
        <div>
          <h2 style="margin:0;color:#1A1A2E;font-size:22px">Stock Turn</h2>
          <p style="color:#64748B;margin:4px 0 0;font-size:12px">Inventory velocity by category &amp; product. Stock Turn = ((net sales ÷ days) × 365) ÷ average stock — on weight (g) and pieces. Directors see their own branch(es).</p>
        </div>
      </div>

      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:14px;background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px 14px">
        <label style="font-size:11px;font-weight:700;color:#475569;display:block">From
          ${_stDateField('st-from', _st_from)}
        </label>
        <label style="font-size:11px;font-weight:700;color:#475569;display:block">To
          ${_stDateField('st-to', _st_to)}
        </label>
        <button onclick="_stLoad()" data-testid="st-apply" style="padding:8px 16px;border:none;border-radius:6px;background:#C04365;color:#fff;font-size:13px;font-weight:700;cursor:pointer"><i class="fas fa-search" style="margin-right:5px"></i>Apply</button>
        <div style="flex:1"></div>
        <button onclick="_stTemplate()" data-testid="st-template" style="padding:8px 14px;border:1px solid #C04365;border-radius:6px;background:#fff;color:#C04365;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-download" style="margin-right:5px"></i>Template</button>
        <button onclick="_stUploadPick()" data-testid="st-upload-btn" style="padding:8px 14px;border:1px solid #C04365;border-radius:6px;background:#fff;color:#C04365;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-upload" style="margin-right:5px"></i>Upload</button>
        <button onclick="_stExport('xlsx')" data-testid="st-export" style="padding:8px 14px;border:1px solid #16A34A;border-radius:6px;background:#F0FDF4;color:#15803D;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-excel" style="margin-right:5px"></i>Export Excel</button>
        <button onclick="_stExport('pdf')" data-testid="st-export-pdf" style="padding:8px 14px;border:1px solid #DC2626;border-radius:6px;background:#FEF2F2;color:#B91C1C;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-pdf" style="margin-right:5px"></i>Export PDF</button>
        <button onclick="_st_alerts=!_st_alerts;_st_compare=false;_stRender()" data-testid="st-alerts-toggle" id="st-alerts-toggle" style="padding:8px 14px;border:1px solid #FDE68A;border-radius:6px;background:#FEF3C7;color:#B45309;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-triangle-exclamation" style="margin-right:5px"></i>Alerts</button>
        <button onclick="_st_compare=!_st_compare;_st_alerts=false;_stRender()" data-testid="st-compare-toggle" id="st-compare-toggle" style="padding:8px 14px;border:1px solid #99F6E4;border-radius:6px;background:#CCFBF1;color:#0D9488;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-code-compare" style="margin-right:5px"></i>Compare</button>
        <button onclick="_stvToggle()" data-testid="stv-toggle" id="stv-toggle" style="padding:8px 14px;border:1px solid #C7D2FE;border-radius:6px;background:${_st_valueMode ? '#4338CA' : '#EEF2FF'};color:${_st_valueMode ? '#fff' : '#4338CA'};font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-coins" style="margin-right:5px"></i>Value Turn</button>
        <button onclick="_stTrendToggle()" data-testid="st-trend-toggle" id="st-trend-toggle" style="padding:8px 14px;border:1px solid #E9D5FF;border-radius:6px;background:${_st_trend ? '#7E22CE' : '#FaF5FF'};color:${_st_trend ? '#fff' : '#7E22CE'};font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-arrow-trend-up" style="margin-right:5px"></i>Trends</button>
        ${_stIsGoalAdmin() ? `<button onclick="_stOpenGoals()" data-testid="st-goals-btn" title="One window for every goal: global turn goals, health colours, per-store targets, product-type & karat targets, proposed stock" style="padding:8px 14px;border:1px solid #C7D2FE;border-radius:6px;background:#E0E7FF;color:#4338CA;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-bullseye" style="margin-right:5px"></i>Turn Goals &amp; Targets</button>` : _stTargetsHintHtml('st')}
        <input type="file" id="st-file" accept=".xlsx" style="display:none" onchange="_stUpload(this)">
      </div>

      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px">
        <div style="display:inline-flex;background:#EEE3E7;border-radius:999px;padding:3px">
          <button onclick="_st_unit='wt';_stRender()" data-testid="st-unit-wt" id="st-unit-wt" style="padding:6px 14px;border:none;border-radius:999px;font-size:12px;font-weight:700;cursor:pointer;background:${_st_unit === 'wt' ? '#fff' : 'transparent'};color:${_st_unit === 'wt' ? '#C04365' : '#8A6B75'}">Weight (g)</button>
          <button onclick="_st_unit='pcs';_stRender()" data-testid="st-unit-pcs" id="st-unit-pcs" style="padding:6px 14px;border:none;border-radius:999px;font-size:12px;font-weight:700;cursor:pointer;background:${_st_unit === 'pcs' ? '#fff' : 'transparent'};color:${_st_unit === 'pcs' ? '#C04365' : '#8A6B75'}">Pieces</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center" data-testid="st-quick-ranges">
          <span style="font-size:11px;color:#64748B;font-weight:700">Quick:</span>
          <button data-testid="st-range-till-date" onclick="_stQuickRange('till-date')" style="padding:6px 12px;border:1px solid #4338CA;border-radius:999px;background:#EEF2FF;color:#4338CA;font-size:11px;font-weight:800;cursor:pointer">Till Date</button>
          <button data-testid="st-range-ytd" onclick="_stQuickRange('ytd')" style="padding:6px 12px;border:1px solid #D1D5DB;border-radius:999px;background:#fff;color:#475569;font-size:11px;font-weight:700;cursor:pointer">This Year</button>
          <button data-testid="st-range-this-month" onclick="_stQuickRange('this-month')" style="padding:6px 12px;border:1px solid #D1D5DB;border-radius:999px;background:#fff;color:#475569;font-size:11px;font-weight:700;cursor:pointer">This Month</button>
          <button data-testid="st-range-last-month" onclick="_stQuickRange('last-month')" style="padding:6px 12px;border:1px solid #D1D5DB;border-radius:999px;background:#fff;color:#475569;font-size:11px;font-weight:700;cursor:pointer">Last Month</button>
        </div>
        <select data-testid="st-branch" onchange="_st_branch=this.value;_stRender()" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px"><option value="all">All Branches</option></select>
        <span id="st-upload-msg" data-testid="st-upload-msg" style="font-size:12px;color:#15803D"></span>
      </div>

      <div id="st-summary" style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px"></div>
      <div id="st-body" data-testid="st-body"><div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div></div>
      <div id="stv-wrap" data-testid="stv-wrap" style="display:none"></div>
    </div>
  `;
  if (_st_valueMode) { _stvEnter(); } else { _stLoad(); }
}

// pt.130 — quick date ranges incl. 'Till Date' (inception → today).
async function _stQuickRange(kind) {
  const n = new Date();
  const today = _stISO(n);
  if (kind === 'this-month') { _st_from = _stISO(new Date(n.getFullYear(), n.getMonth(), 1)); _st_to = today; }
  else if (kind === 'last-month') { _st_from = _stISO(new Date(n.getFullYear(), n.getMonth() - 1, 1)); _st_to = _stISO(new Date(n.getFullYear(), n.getMonth(), 0)); }
  else if (kind === 'ytd') { _st_from = _stISO(new Date(n.getFullYear(), 0, 1)); _st_to = today; }
  else if (kind === 'till-date') {
    if (!_st_inception) {
      try {
        const r = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/range?employee_id=' + encodeURIComponent(_stEid()));
        const j = await r.json();
        _st_inception = j.first_date || '';
      } catch (e) { /* ignore */ }
    }
    _st_from = _st_inception || _stISO(new Date(n.getFullYear(), 0, 1));
    _st_to = today;
  }
  const fi = document.querySelector('[data-testid="st-from"]'); if (fi) fi.value = _stDisplay(_st_from);
  const fp = document.getElementById('st-from_pick'); if (fp) fp.value = _st_from;
  const ti = document.querySelector('[data-testid="st-to"]'); if (ti) ti.value = _stDisplay(_st_to);
  const tp = document.getElementById('st-to_pick'); if (tp) tp.value = _st_to;
  if (_st_valueMode) { await _stvLoad(); } else { await _stLoad(); }
}

// pt.149 — Upload reminder banner: nudge branches behind on daily-stock uploads.
function _stUploadReminderHtml() {
  var us = _st_uploadStatus;
  if (!us || !us.stale_count) return '';
  var chips = (us.stale_branches || []).map(function(r) {
    var lbl = r.never ? 'never uploaded' : (r.days_since + 'd ago');
    return '<span data-testid="st-upload-stale-' + r.branch + '" style="background:#fff;border:1px solid #FCA5A5;color:#B91C1C;border-radius:999px;padding:3px 10px;font-size:11px;font-weight:700;margin:2px">' + r.branch + ' · ' + lbl + '</span>';
  }).join('');
  return '<div data-testid="st-upload-reminder" style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #EF4444;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
    + '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;color:#B91C1C;font-weight:800;font-size:13px"><i class="fas fa-bell"></i>Upload reminder — ' + us.stale_count + ' branch' + (us.stale_count === 1 ? '' : 'es') + ' behind</div>'
    + '<div style="font-size:12px;color:#7F1D1D;margin-bottom:6px">No daily current-stock file in over ' + us.stale_days + ' days. Nudge them so the average-stock &amp; turn stay accurate.</div>'
    + '<div style="display:flex;flex-wrap:wrap">' + chips + '</div></div>';
}

// ============ pt.149 — Month-vs-Month rotation trends ========================
async function _stTrendToggle() {
  _st_trend = !_st_trend; _st_alerts = false; _st_compare = false;
  const btn = document.getElementById('st-trend-toggle');
  if (btn) { btn.style.background = _st_trend ? '#7E22CE' : '#FaF5FF'; btn.style.color = _st_trend ? '#fff' : '#7E22CE'; }
  const sum = document.getElementById('st-summary'); if (sum && _st_trend) sum.innerHTML = '';
  if (_st_trend) { await _stTrendRender(); } else { _stRender(); }
}
function _stML(m) { if (!m) return ''; var p = m.split('-'); var n = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']; return (n[parseInt(p[1], 10) - 1] || '') + ' ' + p[0]; }
async function _stTrendRender() {
  const body = document.getElementById('st-body'); if (!body) return;
  const sum = document.getElementById('st-summary'); if (sum) sum.innerHTML = '';
  body.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div>';
  try {
    const p = new URLSearchParams({ employee_id: _stEid() });
    if (_st_branch && _st_branch !== 'all') p.set('branch', _st_branch);
    const res = await fetch(API + '/sales-dashboard/stock-turn/month-compare?' + p.toString());
    const d = await res.json();
    if (!_st_trend) return;  // toggled off while in-flight — don't clobber the standard view
    const cats = d.categories || [];
    let h = '<div style="display:flex;gap:8px;align-items:center;background:#FaF5FF;border:1px solid #E9D5FF;border-radius:10px;padding:12px;margin-bottom:14px;color:#6B21A8;font-size:12px" data-testid="st-trend-banner"><i class="fas fa-arrow-trend-up"></i> Rotation <b>this month (' + _stML(d.this_month) + ', till date)</b> vs <b>last month (' + _stML(d.last_month) + ')</b> — annualised turn per category. Biggest swings first.</div>';
    if (!cats.length) { body.innerHTML = h + '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px" data-testid="st-trend-empty">No category data to compare yet. Upload daily current stock so rotation can be computed.</div>'; return; }
    h += '<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden"><table style="width:100%;border-collapse:collapse;font-size:13px">';
    h += '<thead><tr style="background:#F8FAFC;border-bottom:1px solid #E5E7EB"><th style="text-align:left;padding:9px 12px;font-size:11px;color:#64748B">CATEGORY</th><th style="text-align:right;padding:9px 12px;font-size:11px;color:#64748B">LAST</th><th style="text-align:right;padding:9px 12px;font-size:11px;color:#64748B">THIS</th><th style="text-align:right;padding:9px 12px;font-size:11px;color:#64748B">TREND</th></tr></thead><tbody>';
    cats.forEach(function(c) {
      var meta = c.trend === 'up' ? { ic: 'fa-arrow-up', col: '#15803D', bg: '#DCFCE7' } : (c.trend === 'down' ? { ic: 'fa-arrow-down', col: '#B91C1C', bg: '#FEE2E2' } : { ic: 'fa-minus', col: '#64748B', bg: '#F1F5F9' });
      var unit = c.is_value_cat ? 'value turn' : (c.unit === 'ct' ? 'carat turn' : 'weight turn');
      var ft = function(v) { return (v === null || v === undefined) ? '—' : Number(v).toFixed(2) + '×'; };
      var dl = c.delta === null ? '—' : ((c.delta > 0 ? '+' : '') + Number(c.delta).toFixed(2));
      h += '<tr data-testid="st-trend-row-' + c.category + '" style="border-bottom:1px solid #F1F5F9">';
      h += '<td style="padding:10px 12px"><div style="font-weight:700;color:#1A1A2E">' + c.category + '</div><div style="font-size:10px;color:#94A3B8">' + unit + '</div></td>';
      h += '<td style="padding:10px 12px;text-align:right;color:#475569">' + ft(c.last_turn) + '</td>';
      h += '<td style="padding:10px 12px;text-align:right;font-weight:800;color:#1A1A2E">' + ft(c.this_turn) + '</td>';
      h += '<td style="padding:10px 12px;text-align:right"><span style="background:' + meta.bg + ';color:' + meta.col + ';border-radius:999px;padding:3px 9px;font-size:11px;font-weight:800"><i class="fas ' + meta.ic + '" style="margin-right:3px"></i>' + dl + '</span></td>';
      h += '</tr>';
    });
    h += '</tbody></table></div>';
    body.innerHTML = h;
  } catch (e) { body.innerHTML = '<div style="color:#EF4444;padding:20px;font-size:13px">Failed to load trends: ' + e.message + '</div>'; }
}

// ============ pt.126 — Value / Weight Stock Turn (daily current stock) =======
function _stvToggle() {
  _st_valueMode = !_st_valueMode;
  const btn = document.getElementById('stv-toggle');
  if (btn) { btn.style.background = _st_valueMode ? '#4338CA' : '#EEF2FF'; btn.style.color = _st_valueMode ? '#fff' : '#4338CA'; }
  if (_st_valueMode) { _stvEnter(); } else { _stvExit(); }
}
function _stvExit() {
  const wrap = document.getElementById('stv-wrap'); if (wrap) wrap.style.display = 'none';
  const body = document.getElementById('st-body'); if (body) body.style.display = '';
  const sum = document.getElementById('st-summary'); if (sum) sum.style.display = '';
  _stLoad();
}
async function _stvEnter() {
  const body = document.getElementById('st-body'); if (body) body.style.display = 'none';
  const sum = document.getElementById('st-summary'); if (sum) sum.style.display = 'none';
  const wrap = document.getElementById('stv-wrap'); if (!wrap) return;
  wrap.style.display = '';
  wrap.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div>';
  if (!_stv_branches.length) {
    try {
      const br = await fetch(API + '/branches'); const list = await br.json();
      _stv_branches = (Array.isArray(list) ? list : []).map(b => b.branch_id || b.name).filter(Boolean);
    } catch (e) { _stv_branches = []; }
  }
  if (!_stv_date) _stv_date = _st_to || _stISO(new Date());
  if (!_stv_branch && _stv_branches.length) _stv_branch = _stv_branches[0];
  await _stvLoad();
}
async function _stvLoad() {
  // pt.183 — fetch all sections IN PARALLEL (was ~9 sequential GETs / 14-16s,
  // which left the spinner up long enough to look "stuck"). _stvRender() is
  // guaranteed to run at the end regardless of any single call failing.
  const eid = _stEid();
  const rangeQs = new URLSearchParams({ employee_id: eid, from_date: _st_from, to_date: _st_to }).toString();
  const listQs = new URLSearchParams({ employee_id: eid }).toString();
  const missQs = new URLSearchParams({ employee_id: eid, from_date: _st_from || '', to_date: _st_to || '', days: '90' }).toString();
  const _getJson = async (url) => { try { const r = await fetch(url); return r.ok ? await r.json() : null; } catch (e) { return null; } };
  const [vr, ls, ms, sc, wa, pa] = await Promise.all([
    _getJson(API + '/sales-dashboard/stock-turn/value-report?' + rangeQs),
    _getJson(API + '/sales-dashboard/stock-turn/daily-stock/list?' + listQs),
    _getJson(API + '/sales-dashboard/stock-turn/daily-stock/missing-days?' + missQs),
    _getJson(API + '/sales-dashboard/stock-turn/daily-stock/scrap?' + rangeQs),
    _getJson(API + '/sales-dashboard/stock-turn/scrap/whatsapp?' + rangeQs),
    _getJson(API + '/sales-dashboard/stock-turn/purity-audit?' + rangeQs),
    _stLoadAudit('val').catch(() => {}),   // audit in-parallel (sets globals itself)
  ]);
  _stv_data = vr || { branches: [] };
  _st_settings = (_stv_data && _stv_data.settings) || _st_settings;
  if (ls) { _stv_snaps = ls.snapshots || []; _stv_snaps_total_files = ls.total_files || 0; _st_can_delete = ls.can_delete === true; }
  else { _stv_snaps = []; _stv_snaps_total_files = 0; _st_can_delete = false; }
  _st_missing = ms;            // Missing-Day gaps (best-effort)
  _stv_scrap = sc;             // Scrap/Dust snapshots (best-effort)
  _stv_scrap_wa = wa;          // Old-Gold WhatsApp payload (best-effort)
  _stv_purity = pa;            // pt.196 — purity data-quality audit (best-effort)
  _stvRender();
}
function _stvFmtVal(n) { return Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 }); }
function _stvFmtWt(n) { return Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' g'; }
// pt.169 — Dirham logo (from _dirham.js) instead of the text "AED".
function _stvAED(n) { return (typeof aedRaw === 'function') ? aedRaw(_stvFmtVal(n)) : ('AED ' + _stvFmtVal(n)); }
function _stvVal(cat, n) { return (cat && cat.basis === 'value') ? _stvAED(n) : _stvFmtWt(n); }
// pt.171 — grams/carat formatter (Diamond weight proposal is in ct).
function _stvFmtWtU(n, unit) { return Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' ' + (unit === 'ct' ? 'ct' : 'g'); }
// pt.171 — Proposed Stock cell: studded shows AED value (primary) + a small
// weight/carat line; gold shows grams.
function _stvProposedCell(cat) {
  const dash = '<span style="color:#CBD5E1">—</span>';
  if (cat.basis === 'value') {
    const pv = (cat.proposal_val && cat.proposal_val > 0) ? _stvAED(cat.proposal_val) : dash;
    const pw = (cat.proposal_wt && cat.proposal_wt > 0)
      ? '<div style="font-size:10px;color:#94A3B8;margin-top:2px">' + _stvFmtWtU(cat.proposal_wt, cat.proposal_wt_unit) + '</div>' : '';
    return pv + pw;
  }
  return (cat.proposal_wt && cat.proposal_wt > 0) ? _stvFmtWt(cat.proposal_wt) : dash;
}
// pt.171 — Difference cell: primary % (value for studded, weight for gold),
// an OVERSTOCK badge when average is far above proposal, and a small
// weight/carat % line for studded.
function _stvDiffPill(pct, testid, title) {
  const pos = pct >= 0;
  return '<span data-testid="' + testid + '" style="font-weight:800;color:' + (pos ? '#15803D' : '#B91C1C') + '" title="' + title + '">' + (pos ? '+' : '') + Number(pct).toFixed(1) + '%</span>';
}
function _stvDiffCell(branch, cat) {
  const isVal = cat.basis === 'value';
  const primary = isVal ? cat.val_diff_pct : cat.wt_diff_pct;
  const avgShown = isVal ? _stvAED(cat.val_avg_stock) : _stvFmtWt(cat.wt_avg_stock);
  const propShown = isVal ? _stvAED(cat.proposal_val) : _stvFmtWt(cat.proposal_wt);
  let html = (primary === null || primary === undefined)
    ? '<span style="color:#CBD5E1">—</span>'
    : _stvDiffPill(primary, 'stv-diffpct-' + branch + '-' + cat.code, 'Average ' + avgShown + ' vs proposed ' + propShown);
  if (cat.overstock) {
    html += ' <span data-testid="stv-overstock-' + branch + '-' + cat.code + '" style="font-size:9px;font-weight:800;color:#9A3412;background:#FFEDD5;border:1px solid #FDBA74;border-radius:5px;padding:1px 5px;white-space:nowrap" title="Average stock is more than ' + (cat.overstock_pct || 25) + '% above proposal — idle stock, ease orders"><i class="fas fa-arrow-up" style="font-size:8px;margin-right:2px"></i>OVERSTOCK</span>';
  }
  if (isVal && cat.wt_diff_pct !== null && cat.wt_diff_pct !== undefined) {
    const pos = cat.wt_diff_pct >= 0;
    html += '<div data-testid="stv-diffpct-wt-' + branch + '-' + cat.code + '" style="font-size:10px;margin-top:2px;color:' + (pos ? '#15803D' : '#B91C1C') + '">' + (pos ? '+' : '') + Number(cat.wt_diff_pct).toFixed(1) + '% <span style="color:#94A3B8">' + (cat.proposal_wt_unit === 'ct' ? 'ct' : 'wt') + '</span></div>';
  }
  return html;
}
// pt.126.1 — Turn Health colours (admin cutoffs come from the report payload).
const _STV_HEALTH = {
  green: { bg: '#DCFCE7', fg: '#15803D', label: 'Healthy' },
  amber: { bg: '#FEF9C3', fg: '#A16207', label: 'Watch' },
  red: { bg: '#FEE2E2', fg: '#B91C1C', label: 'Slow' },
};
function _stvHealth(h) { return _STV_HEALTH[h] || { bg: '#F1F5F9', fg: '#64748B', label: '' }; }
// pt.347 — "vs Target" note under a turn pill: target value + how far we trail (−%) or lead (+%).
function _stvTargetNote(row, testId, annF, annSuffix, fs) {
  if (row.target === null || row.target === undefined) return '';
  const tgt = Number(row.target * (annF || 1)).toFixed(2) + (annSuffix || '×');
  const noTurn = (row.turn === null || row.turn === undefined);
  const gap = (row.gap_pct === null || row.gap_pct === undefined) ? null : Number(row.gap_pct);
  const trailing = !noTurn && gap !== null && gap < 0;
  const col = noTurn ? '#94A3B8' : (trailing ? '#B91C1C' : '#15803D');
  const gapTxt = noTurn ? ' · no turn yet' : (gap === null ? '' : ' · ' + (gap > 0 ? '+' : (gap < 0 ? '−' : '')) + Math.abs(gap) + '%' + (trailing ? ' trailing' : ' <i class="fas fa-check"></i>'));
  return '<div data-testid="' + testId + '" data-gap="' + (gap === null ? '' : gap) + '" style="font-size:' + (fs || 10) + 'px;margin-top:3px;font-weight:800;color:' + col + '" title="Target ' + tgt + (noTurn ? ' — no stock / sales yet to measure against' : (trailing ? ' — turning ' + Math.abs(gap) + '% below target' : ' — at or above target')) + '"><i class="fas fa-bullseye" style="margin-right:3px"></i>Target ' + tgt + gapTxt + '</div>';
}
function _stvExport(fmt) {
  const kd = document.getElementById('stv-karat-detail');
  const p = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to, format: fmt, karat_detail: (kd && !kd.checked) ? 'false' : 'true' });
  if (_st_branch && _st_branch !== 'all') p.set('branch', _st_branch);   // pt.349
  window.open(API + '/sales-dashboard/stock-turn/value-report/export?' + p.toString(), '_blank');
}
function _stvRender() {
  const wrap = document.getElementById('stv-wrap'); if (!wrap) return;
  const d = _stv_data || { branches: [] };
  const annF = (_st_annualised && d.calendar_days) ? (365 / d.calendar_days) : 1;
  const annSuffix = _st_annualised ? '×/yr' : '×';
  const brOpts = _stv_branches.map(b => `<option value="${b}" ${b === _stv_branch ? 'selected' : ''}>${b}</option>`).join('');
  let html = `
    <div style="background:#EEF2FF;border:1px solid #C7D2FE;border-radius:10px;padding:12px 14px;margin-bottom:14px;color:#3730A3;font-size:12px">
      <b>New model (daily current stock):</b> Studded (Diamond / Precious / Uncut / Platinum) = <b>Cost of Sale ÷ Average Stock Value</b>. Gold (Jewellery, Coins &amp; Bars) = <b>Sale Gross Wt ÷ Average Stock Gross Wt</b>. Average Stock = sum of your uploaded daily snapshots ÷ <b>the number of days you uploaded</b> for that category (${d.from_display || ''} → ${d.to_display || ''}). Upload more days for a truer average. Raw ratio, not annualised.<br><b>Diamond, Precious &amp; Uncut</b> also show a second <b>weight rotation</b> beside their value turn — Diamond in <b>carats</b>, Precious &amp; Uncut in <b>grams</b> = Sale weight ÷ Average stock weight.
    </div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px 14px;margin-bottom:14px">
      <div style="font-size:13px;font-weight:800;color:#1A1A2E;width:100%">Upload Daily Current Stock</div>
      <label style="font-size:11px;font-weight:700;color:#475569">Branch
        <select data-testid="stv-branch-select" onchange="_stv_branch=this.value" style="display:block;margin-top:3px;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;min-width:160px">${brOpts || '<option value="">No branches</option>'}</select>
      </label>
      <label style="font-size:11px;font-weight:700;color:#475569">Stock Date
        ${_stDateField('stv-date', _stv_date)}
      </label>
      <button onclick="_stvUploadPick()" data-testid="stv-upload-btn" style="padding:8px 16px;border:none;border-radius:6px;background:#4338CA;color:#fff;font-size:13px;font-weight:700;cursor:pointer"><i class="fas fa-upload" style="margin-right:5px"></i>Upload Stock File</button>
      <input type="file" id="stv-file" accept=".xlsx" style="display:none" onchange="_stvUpload(this)">
      <button onclick="_stvBulkPick()" data-testid="stv-bulk-upload-btn" style="padding:8px 16px;border:1px solid #C7D2FE;border-radius:6px;background:#EEF2FF;color:#4338CA;font-size:13px;font-weight:700;cursor:pointer"><i class="fas fa-layer-group" style="margin-right:5px"></i>Bulk Upload (many files/days)</button>
      <input type="file" id="stv-bulk-file" accept=".xlsx" multiple style="display:none" onchange="_stvBulkUpload(this)">
      <button onclick="_stvCoverageOpen()" data-testid="stv-coverage-btn" title="Per-day grid showing which branches still miss a Gold or Diamond file" style="padding:8px 16px;border:1px solid #A7F3D0;border-radius:6px;background:#ECFDF5;color:#047857;font-size:13px;font-weight:700;cursor:pointer"><i class="fas fa-table-cells" style="margin-right:5px"></i>Coverage</button>
      <span id="stv-msg" data-testid="stv-msg" style="font-size:12px;color:#15803D"></span>
      <div style="width:100%;font-size:11px;color:#64748B;margin-top:2px"><b>Smart upload:</b> both Single &amp; Bulk auto-read the <b>branch</b> and <b>stock date</b> from <b>inside each file</b> (the report's own header — branch address + "Report From :- date"), falling back to the filename and then the Branch/Stock&nbsp;Date pickers above. The Diamond/Gold type is read from the file's contents. Drop a day's Diamond + Gold files, or a whole week, at once — the preview shows the detected branch &amp; date (marked <b>auto</b>) so you can confirm before saving.</div>
    </div>
    <div id="stv-preview" data-testid="stv-preview"></div>
    <div id="stv-coverage" data-testid="stv-coverage"></div>
  `;
  html += _stMissingDaysHtml();
  html += _stvTargetMissHtml((_stv_data && _stv_data.target_misses) || [], false);

  const branches = d.branches || [];
  html += _stvSlippingHtml(branches, annF, annSuffix);
  if (!branches.length) {
    html += '<div style="background:#FEF9C3;border:1px solid #FDE68A;border-radius:10px;padding:14px;color:#854D0E;font-size:13px" data-testid="stv-empty">No value-turn data yet for this period. Upload a Daily Current Stock file (above) for the branch &amp; date, then it will appear here.</div>';
  } else {
    html += `<div style="display:flex;gap:8px;justify-content:flex-end;align-items:center;margin-bottom:10px" data-testid="stv-export-bar">
      <span style="font-size:11px;color:#64748B;margin-right:auto">🟢 Healthy · 🟡 Watch · 🔴 Slow (cutoffs: value ≥${(d.health_thresholds&&d.health_thresholds.value.green)||'—'}× / weight ≥${(d.health_thresholds&&d.health_thresholds.weight.green)||'—'}×)</span>
      <button onclick="_st_annualised=!_st_annualised;_stvRender()" data-testid="stv-annualise-toggle" id="stv-annualise-toggle" title="Project the turn to a full-year equivalent: (sold ÷ days in range) × 365 ÷ average stock. Lets you compare periods of different lengths." style="padding:7px 14px;border:1px solid #C7D2FE;border-radius:6px;background:${_st_annualised ? '#4338CA' : '#EEF2FF'};color:${_st_annualised ? '#fff' : '#4338CA'};font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-calendar-day" style="margin-right:5px"></i>Annualised /yr ${_st_annualised ? 'ON' : 'OFF'}</button>
      ${_stIsGoalAdmin() ? `<button onclick="_stOpenGoals('types')" data-testid="stv-goals-btn" title="Same window as the top button — opens straight at the per-store product-type & karat targets" style="padding:7px 14px;border:1px solid #C7D2FE;border-radius:6px;background:#E0E7FF;color:#4338CA;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-bullseye" style="margin-right:5px"></i>Turn Goals &amp; Targets</button>` : _stTargetsHintHtml('stv')}
      <button onclick="_stvExport('xlsx')" data-testid="stv-export-xlsx" style="padding:7px 14px;border:1px solid #16A34A;border-radius:6px;background:#F0FDF4;color:#15803D;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-excel" style="margin-right:5px"></i>Export Excel</button>
      <label data-testid="stv-karat-detail-label" title="Include an indented 18K / 22K / 14K row under each product type so buyers can review purity offline" style="display:flex;align-items:center;gap:5px;font-size:11px;font-weight:700;color:#475569;cursor:pointer;border:1px solid #E2E8F0;border-radius:6px;padding:6px 10px;background:#fff"><input type="checkbox" id="stv-karat-detail" data-testid="stv-karat-detail" checked style="cursor:pointer">Karat detail</label>
      <button onclick="_stvExport('pdf')" data-testid="stv-export-pdf" style="padding:7px 14px;border:1px solid #DC2626;border-radius:6px;background:#FEF2F2;color:#B91C1C;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-pdf" style="margin-right:5px"></i>Export PDF</button>
    </div>`;
  }
  if ((d.dead_stock_count || 0) > 0) {
    const items = (d.dead_stock_items || []).map(it => `${it.branch} · ${it.category}`).join(', ');
    html += '<div data-testid="stv-dead-summary" style="background:#FEF2F2;border:1px solid #FCA5A5;border-radius:10px;padding:12px 14px;margin-bottom:14px;color:#991B1B;font-size:12px">'
      + '<b><i class="fas fa-triangle-exclamation" style="margin-right:6px"></i>Dead stock — ' + d.dead_stock_count + ' categor' + (d.dead_stock_count === 1 ? 'y' : 'ies') + ' holding stock with zero sales this period.</b> '
      + items + '</div>';
  }
  branches.forEach(b => {
    html += `<div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;margin-bottom:14px" data-testid="stv-branch-card-${b.branch}">
      <div style="background:#1A1A2E;color:#fff;padding:10px 14px;font-size:13px;font-weight:800">${b.branch}</div>
      <table style="width:100%;border-collapse:collapse;font-size:12px">
        <thead><tr style="background:#F8FAFC;color:#475569">
          <th style="padding:8px 12px;text-align:left">Category</th>
          <th style="padding:8px 12px;text-align:right">Sale (period)</th>
          <th style="padding:8px 12px;text-align:right">Proposed Stock</th>
          <th style="padding:8px 12px;text-align:right">Current Stock</th>
          <th style="padding:8px 12px;text-align:right">Average Stock</th>
          <th style="padding:8px 12px;text-align:right">Difference</th>
          <th style="padding:8px 12px;text-align:right">Stock Turn</th>
          <th style="padding:8px 12px;text-align:right">Carat / Wt&nbsp;Turn</th>
        </tr></thead><tbody>`;
    (b.categories || []).forEach(cat => {
      const isVal = cat.basis === 'value';
      const sale = _stvVal(cat, cat.sale_metric);
      const current = _stvVal(cat, cat.current_stock);
      const proposed = _stvProposedCell(cat);
      const avgStock = _stvVal(cat, cat.avg_stock) + (cat.snapshot_days ? ` <span style="color:#94A3B8;font-size:10px" title="Average is over the days you uploaded">· ${cat.snapshot_days}d</span>` : '');
      // pt.170/171 — Difference vs Proposed (value for studded, weight for gold);
      // OVERSTOCK badge + a small weight/carat diff line for studded.
      const diffCell = _stvDiffCell(b.branch, cat);
      const turn = (cat.turn === null || cat.turn === undefined)
        ? '<span style="color:#9CA3AF" title="No stock uploaded for this category in the range">—</span>'
        : (() => { const h = _stvHealth(cat.health); return '<span data-health="' + (cat.health || '') + '" style="display:inline-block;background:' + h.bg + ';color:' + h.fg + ';font-weight:800;border-radius:999px;padding:3px 10px">' + Number(cat.turn * annF).toFixed(2) + annSuffix + '</span>'; })();
      const targetNote = _stvTargetNote(cat, 'stv-target-' + b.branch + '-' + cat.code, annF, annSuffix, 10);
      let prevNote = '';
      if (cat.prev_turn !== null && cat.prev_turn !== undefined) {
        const ct = (cat.turn === null || cat.turn === undefined) ? null : cat.turn;
        const up = (ct !== null) && ct > cat.prev_turn, down = (ct !== null) && ct < cat.prev_turn;
        const col = ct === null ? '#94A3B8' : (down ? '#B91C1C' : (up ? '#15803D' : '#64748B'));
        const ico = ct === null ? '' : (down ? '<i class="fas fa-arrow-down" style="font-size:8px;margin-right:2px"></i>' : (up ? '<i class="fas fa-arrow-up" style="font-size:8px;margin-right:2px"></i>' : ''));
        prevNote = '<div data-testid="stv-prev-' + b.branch + '-' + cat.code + '" style="font-size:9px;margin-top:2px;color:' + col + '" title="Turn last calendar month">' + ico + 'vs ' + (cat.prev_label || 'last mo') + ' ' + Number(cat.prev_turn * annF).toFixed(2) + annSuffix + (down ? ' · slipping' : '') + '</div>';
      }
      const noStock = !cat.has_stock ? ' <span style="font-size:10px;color:#B45309;background:#FEF3C7;border-radius:4px;padding:1px 5px">no stock</span>' : '';
      const deadPill = cat.dead_stock ? ' <span data-testid="stv-dead-' + b.branch + '-' + cat.code + '" style="font-size:10px;font-weight:800;color:#B91C1C;background:#FEE2E2;border:1px solid #FCA5A5;border-radius:4px;padding:1px 6px" title="Holding stock but zero sales this period">DEAD STOCK</span>' : '';
      const ekey = b.branch + '|' + cat.code;
      const nTypes = (cat.types || []).length;
      const expanded = !!_stv_expanded[ekey];
      const caret = nTypes ? '<span data-testid="stv-expand-' + b.branch + '-' + cat.code + '" onclick="_stvToggleTypes(\'' + b.branch + '\',\'' + cat.code + '\')" title="Show product types (Chain, Bangle, Ring…)" style="cursor:pointer;color:#4338CA;margin-right:6px;font-size:11px;user-select:none"><i class="fas fa-chevron-' + (expanded ? 'down' : 'right') + '"></i></span>' : '';
      const wt2 = cat.has_weight_turn
        ? ((cat.weight_turn === null || cat.weight_turn === undefined)
            ? '<span style="color:#9CA3AF" title="No ' + (cat.weight_unit === 'ct' ? 'carat' : 'weight') + ' stock uploaded for this category in the range">—</span>'
            : (() => { const h = _stvHealth(cat.weight_health); return '<span data-health="' + (cat.weight_health || '') + '" style="display:inline-block;background:' + h.bg + ';color:' + h.fg + ';font-weight:800;border-radius:999px;padding:3px 10px" title="Sold ' + _stvFmtWt(cat.weight_sale) + ' ' + cat.weight_unit + ' · avg stock ' + _stvFmtWt(cat.weight_avg_stock) + ' ' + cat.weight_unit + '">' + Number(cat.weight_turn * annF).toFixed(2) + annSuffix + ' <span style="font-weight:600;font-size:10px;opacity:.8">' + cat.weight_unit + '</span></span>'; })())
        : '<span style="color:#CBD5E1">—</span>';
      html += `<tr style="border-top:1px solid #F1F5F9;text-align:right" data-testid="stv-row-${b.branch}-${cat.code}">
        <td style="padding:8px 12px;text-align:left;font-weight:700;color:#1A1A2E">${caret}${cat.category}${deadPill}${noStock}</td>
        <td style="padding:8px 12px">${sale}</td>
        <td style="padding:8px 12px;color:#64748B" data-testid="stv-proposed-${b.branch}-${cat.code}">${proposed}</td>
        <td style="padding:8px 12px;font-weight:700;color:#1A1A2E" data-testid="stv-current-${b.branch}-${cat.code}">${current}</td>
        <td style="padding:8px 12px;color:#64748B" data-testid="stv-avg-${b.branch}-${cat.code}">${avgStock}${_stvSparkline(cat, b.branch)}</td>
        <td style="padding:8px 12px" data-testid="stv-diff-${b.branch}-${cat.code}">${diffCell}</td>
        <td style="padding:8px 12px" data-testid="stv-turn-${b.branch}-${cat.code}">${turn}${targetNote}${prevNote}</td>
        <td style="padding:8px 12px" data-testid="stv-wtturn-${b.branch}-${cat.code}">${wt2}</td>
      </tr>`;
      if (expanded && nTypes) html += _stvTypeRows(b.branch, cat, annF, annSuffix);
    });
    html += '</tbody></table></div>';
  });

  html += _stvScrapPanelHtml(_stv_scrap);
  html += _stvPurityAuditHtml(_stv_purity);
  html += _stUploadsPanelHtml(_stv_snaps, _stv_snaps_total_files, 'val', _st_can_delete);
  html += _stAuditPanelHtml(_st_audit, _st_audit_counts, 'val');
  wrap.innerHTML = html;
  // pt.159 — if a missing-day chip requested an upload, prep the picker now.
  if (_stv_gapPending) { const g = _stv_gapPending; _stv_gapPending = null; _stvApplyGap(g.branch, g.date, false); }
}
// pt.162 — expand/collapse a category's product-type drill-down.
function _stvToggleTypes(branch, code) {
  const k = branch + '|' + code;
  _stv_expanded[k] = !_stv_expanded[k];
  _stvRender();
}
// pt.227 — expand/collapse a product-type's karat drill-down.
function _stvToggleTypeKarats(branch, code, type) {
  const k = branch + '|' + code + '|' + type;
  _stv_type_expanded[k] = !_stv_type_expanded[k];
  _stvRender();
}
function _stvKaratRow(branch, cat, k, annF, annSuffix, type) {
  const isVal = cat.basis === 'value';
  const sale = isVal ? _stvAED(k.sale_metric) : _stvFmtWt(k.sale_metric);
  const avg = isVal ? _stvAED(k.avg_stock) : _stvFmtWt(k.avg_stock);
  const turn = (k.turn === null || k.turn === undefined)
    ? '<span style="color:#9CA3AF">—</span>'
    : (function () { const h = _stvHealth(k.health); return '<span data-health="' + (k.health || '') + '" style="display:inline-block;background:' + h.bg + ';color:' + h.fg + ';font-weight:800;border-radius:999px;padding:1px 8px;font-size:10px">' + Number(k.turn * annF).toFixed(2) + annSuffix + '</span>'; })();
  const tnote = _stvTargetNote(k, 'stv-karat-target-' + branch + '-' + cat.code + '-' + (type || '') + '-' + k.karat, annF, annSuffix, 8.5);
  const empty = !k.has_stock && !k.has_sales;
  const noStock = !k.has_stock ? ' <span style="font-size:8.5px;color:#B45309;background:#FEF3C7;border-radius:4px;padding:0 4px;font-weight:700">no stock</span>' : '';
  return '<tr style="background:#fcfcff;text-align:right' + (empty ? ';opacity:.7' : '') + '" data-testid="stv-karat-row-' + branch + '-' + cat.code + '-' + (type || '') + '-' + k.karat + '">'
    + '<td style="padding:4px 12px 4px 54px;text-align:left;color:' + (empty ? '#94A3B8' : '#64748B') + ';font-weight:700;font-size:11px"><i class="fas fa-gem" style="color:#DDD6FE;margin-right:6px;font-size:8px"></i>' + k.karat + noStock + '</td>'
    + '<td style="padding:4px 12px;font-size:11px;color:#64748B">' + sale + '</td>'
    + '<td></td>'
    + '<td></td>'
    + '<td style="padding:4px 12px;font-size:11px;color:#94A3B8">' + avg + (k.snapshot_days ? ' <span style="color:#94A3B8;font-size:9px">· ' + k.snapshot_days + 'd</span>' : '') + '</td>'
    + '<td></td>'
    + '<td style="padding:4px 12px">' + turn + tnote + '</td>'
    + '<td></td></tr>';
}
function _stvTypeRows(branch, cat, annF, annSuffix) {
  const isVal = cat.basis === 'value';
  return (cat.types || []).map(function (t) {
    const sale = isVal ? _stvAED(t.sale_metric) : _stvFmtWt(t.sale_metric);
    const avg = isVal ? _stvAED(t.avg_stock) : _stvFmtWt(t.avg_stock);
    const turn = (t.turn === null || t.turn === undefined)
      ? '<span style="color:#9CA3AF">—</span>'
      : (function () { const h = _stvHealth(t.health); return '<span data-health="' + (t.health || '') + '" style="display:inline-block;background:' + h.bg + ';color:' + h.fg + ';font-weight:800;border-radius:999px;padding:2px 9px;font-size:11px">' + Number(t.turn * annF).toFixed(2) + annSuffix + '</span>'; })();
    const tnote = _stvTargetNote(t, 'stv-type-target-' + branch + '-' + cat.code + '-' + t.type, annF, annSuffix, 9);
    const tEmpty = !t.has_stock && !t.has_sales;
    const tNoStock = !t.has_stock ? ' <span style="font-size:9px;color:#B45309;background:#FEF3C7;border-radius:4px;padding:0 4px;font-weight:700">no stock</span>' : '';
    const karats = t.karats || [];
    const kKey = branch + '|' + cat.code + '|' + t.type;
    const kExpanded = !!_stv_type_expanded[kKey];
    const kCaret = karats.length
      ? '<span data-testid="stv-karat-expand-' + branch + '-' + cat.code + '-' + t.type + '" onclick="_stvToggleTypeKarats(\'' + branch + '\',\'' + cat.code + '\',\'' + t.type + '\')" title="Show karats (18K, 22K…)" style="cursor:pointer;color:#7C3AED;margin-right:5px;font-size:10px;user-select:none"><i class="fas fa-chevron-' + (kExpanded ? 'down' : 'right') + '"></i></span>'
      : '';
    let row = '<tr style="background:#FafBff;text-align:right' + (tEmpty ? ';opacity:.75' : '') + '" data-testid="stv-type-row-' + branch + '-' + cat.code + '-' + t.type + '">'
      + '<td style="padding:5px 12px 5px 34px;text-align:left;color:' + (tEmpty ? '#94A3B8' : '#475569') + ';font-weight:600;font-size:12px">' + kCaret + '<i class="fas fa-turn-up fa-rotate-90" style="color:#C7D2FE;margin-right:6px;font-size:9px"></i>' + t.label + tNoStock
      + ' <span data-testid="stv-type-trend-btn-' + branch + '-' + cat.code + '-' + t.type + '" onclick="_stvTypeTrend(\'' + branch + '\',\'' + cat.code + '\',\'' + t.type + '\',\'' + t.label + '\')" title="Turn trend over time" style="cursor:pointer;color:#7C3AED;margin-left:5px;font-size:11px"><i class="fas fa-chart-line"></i></span></td>'
      + '<td style="padding:5px 12px;font-size:12px;color:#475569">' + sale + '</td>'
      + '<td></td>'
      + '<td></td>'
      + '<td style="padding:5px 12px;font-size:12px;color:#64748B">' + avg + (t.snapshot_days ? ' <span style="color:#94A3B8;font-size:9px">· ' + t.snapshot_days + 'd</span>' : '') + '</td>'
      + '<td></td>'
      + '<td style="padding:5px 12px">' + turn + tnote + '</td>'
      + '<td></td></tr>';
    if (kExpanded && karats.length) {
      row += karats.map(function (k) { return _stvKaratRow(branch, cat, k, annF, annSuffix, t.type); }).join('');
    }
    return row;
  }).join('');
}
// pt.163 — Type Trend: month-by-month turn chart for one store×category×type.
function _stvCloseTrend() { const w = document.getElementById('stv-trend-overlay'); if (w) w.remove(); }
async function _stvTypeTrend(branch, code, type, label) {
  _stvCloseTrend();
  const wrap = document.createElement('div');
  wrap.id = 'stv-trend-overlay';
  wrap.setAttribute('data-testid', 'stv-trend-modal');
  wrap.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999;padding:20px';
  wrap.onclick = function (e) { if (e.target === wrap) _stvCloseTrend(); };
  wrap.innerHTML = '<div style="background:#fff;border-radius:16px;padding:22px;width:100%;max-width:640px;box-sizing:border-box"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><h3 style="margin:0;font-size:16px;color:#1A1A2E"><i class="fas fa-chart-line" style="color:#7C3AED;margin-right:7px"></i>' + branch + ' · ' + label + ' — turn trend</h3><button onclick="_stvCloseTrend()" style="border:none;background:none;font-size:22px;cursor:pointer;color:#64748B">&times;</button></div><div id="stv-trend-body" style="min-height:180px;display:flex;align-items:center;justify-content:center;color:#64748B"><div class="spinner"></div></div></div>';
  document.body.appendChild(wrap);
  try {
    const p = new URLSearchParams({ employee_id: _stEid(), branch: branch, code: code, type: type });
    const res = await fetch(API + '/sales-dashboard/stock-turn/type-trend?' + p.toString());
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    document.getElementById('stv-trend-body').outerHTML = '<div id="stv-trend-body" data-testid="stv-trend-body">' + _stvTrendChartHtml(d) + '</div>';
  } catch (e) {
    const b = document.getElementById('stv-trend-body'); if (b) b.innerHTML = '<span style="color:#B91C1C">Could not load trend: ' + e.message + '</span>';
  }
}
function _stvTrendChartHtml(d) {
  const series = (d.series || []).filter(function (s) { return s.turn !== null && s.turn !== undefined; });
  if (series.length < 1) return '<div style="padding:24px;text-align:center;color:#94A3B8">No turn history yet — needs both sales and daily-stock uploads for this type.</div>';
  const max = Math.max.apply(null, series.map(function (s) { return s.turn || 0; })) || 1;
  const W = 580, H = 200, padL = 34, padB = 30, padT = 10, n = series.length;
  const step = (W - padL - 10) / n, bw = Math.max(6, Math.min(46, step - 10));
  let bars = '', first = series[0].turn, last = series[series.length - 1].turn;
  series.forEach(function (s, i) {
    const h = Math.max(2, Math.round(((s.turn || 0) / max) * (H - padB - padT)));
    const x = padL + i * step + (step - bw) / 2, y = H - padB - h;
    bars += '<rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + bw.toFixed(1) + '" height="' + h + '" rx="3" fill="' + (i === n - 1 ? '#7C3AED' : '#C4B5FD') + '"><title>' + s.label + ': ' + Number(s.turn).toFixed(2) + '×</title></rect>';
    bars += '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (y - 3) + '" font-size="9" fill="#6D28D9" text-anchor="middle" font-weight="700">' + Number(s.turn).toFixed(2) + '</text>';
    bars += '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (H - padB + 14) + '" font-size="9" fill="#94A3B8" text-anchor="middle">' + s.label + '</text>';
  });
  const dir = last > first ? '<span style="color:#15803D;font-weight:800"><i class="fas fa-arrow-trend-up"></i> improving</span>' : (last < first ? '<span style="color:#B91C1C;font-weight:800"><i class="fas fa-arrow-trend-down"></i> slipping</span>' : '<span style="color:#64748B">flat</span>');
  return '<div style="padding:4px 2px"><div style="font-size:12px;color:#475569;margin-bottom:6px">' + series.length + ' month' + (series.length === 1 ? '' : 's') + ' with data · ' + dir + ' <span style="color:#94A3B8">(each bar = that month\'s turn)</span></div>'
    + '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;height:' + H + 'px"><line x1="' + padL + '" y1="' + (H - padB) + '" x2="' + (W - 6) + '" y2="' + (H - padB) + '" stroke="#E5E7EB"/>' + bars + '</svg></div>';
}
// pt.159 — One-Click Fill Gaps: tap a missing date → jump into uploading it.
function _stvFillGap(branch, date) {
  if (_st_valueMode) { _stvApplyGap(branch, date, true); }
  else { _stv_gapPending = { branch: branch, date: date }; _stvToggle(); }  // switch → apply on render
}
function _stvApplyGap(branch, date, openPicker) {
  _stv_branch = branch; _stv_date = date;
  const bs = document.querySelector('[data-testid="stv-branch-select"]');
  if (bs) { if (![].some.call(bs.options, o => o.value === branch)) { const o = document.createElement('option'); o.value = branch; o.text = branch; bs.add(o); } bs.value = branch; }
  const ds = document.querySelector('[data-testid="stv-date"]'); if (ds) ds.value = _stDisplay(date);
  const dp = document.getElementById('stv-date_pick'); if (dp) dp.value = date;
  const card = document.getElementById('stv-preview') ? document.getElementById('stv-preview').previousElementSibling : null;
  const host = (bs ? bs.closest('div[style*="display:flex"]') : null) || (document.getElementById('stv-upload-btn') ? document.getElementById('stv-upload-btn').closest('div') : null);
  if (host) {
    host.scrollIntoView({ block: 'center', behavior: 'smooth' });
    host.style.transition = 'box-shadow .2s'; host.style.boxShadow = '0 0 0 3px #C7D2FE';
    setTimeout(() => { host.style.boxShadow = 'none'; }, 1600);
  }
  const msg = document.getElementById('stv-msg');
  if (msg) { msg.style.color = '#4338CA'; msg.innerHTML = '<i class="fas fa-circle-arrow-up" style="margin-right:5px"></i>Ready to upload <b>' + branch + ' ' + _stDisplay(date) + '</b> — choose the file.'; }
  if (openPicker) { const f = document.getElementById('stv-file'); if (f) f.click(); }
}
function _stvUploadPick() {
  if (!_stv_branch) { alert('Pick a branch first.'); return; }
  if (!_stv_date) { alert('Pick the stock date first.'); return; }
  const f = document.getElementById('stv-file'); if (f) f.click();
}
// pt.178 — client-side date/branch detection from a filename, so a SINGLE
// upload auto-fills the Branch + Stock-Date pickers (user can still correct).
function _stDetectDateFromName(name) {
  const s = name || '';
  let m = s.match(/(20\d{2})[-_.\/](\d{1,2})[-_.\/](\d{1,2})/);
  if (m) { const y = +m[1], mo = +m[2], d = +m[3]; if (mo >= 1 && mo <= 12 && d >= 1 && d <= 31) return y + '-' + String(mo).padStart(2, '0') + '-' + String(d).padStart(2, '0'); }
  m = s.match(/(\d{1,2})[-_.\/](\d{1,2})[-_.\/](20\d{2})/);
  if (m) { const d = +m[1], mo = +m[2], y = +m[3]; if (mo >= 1 && mo <= 12 && d >= 1 && d <= 31) return y + '-' + String(mo).padStart(2, '0') + '-' + String(d).padStart(2, '0'); }
  return '';
}
function _stDetectBranchFromName(name) {
  const toks = new Set((name || '').toUpperCase().split(/[^A-Z0-9]+/).filter(Boolean));
  if (!toks.size) return '';
  const kw = {};
  const add = (k, orig) => { k = (k || '').toUpperCase(); if (k.length < 2) return; (kw[k] = kw[k] || new Set()).add(orig); };
  (_stv_branches || []).forEach(function (bn) {
    const c = String(bn || '').toUpperCase(); if (!c) return;
    add(c.replace(/\s+/g, ''), bn);
    c.split(/[^A-Z0-9]+/).forEach(function (p) { if (p && p !== 'AL') add(p, bn); });
    const first = c.split(/[^A-Z0-9]+/)[0] || '';
    if (first.length >= 3) add(first.slice(0, 3), bn);
  });
  const hits = new Set();
  toks.forEach(function (t) { const s = kw[t]; if (s && s.size === 1) hits.add(Array.from(s)[0]); });
  return hits.size === 1 ? Array.from(hits)[0] : '';
}
function _stApplyDetected(branch, iso) {
  if (branch) {
    const match = (_stv_branches || []).find(function (b) { return String(b).toUpperCase() === String(branch).toUpperCase(); });
    if (match) {
      _stv_branch = match;
      const bs = document.querySelector('[data-testid="stv-branch-select"]'); if (bs) bs.value = match;
    }
  }
  if (iso) {
    _stv_date = iso;
    const ds = document.querySelector('[data-testid="stv-date"]'); if (ds) ds.value = (typeof _stDisplay === 'function' ? _stDisplay(iso) : iso);
    const dp = document.getElementById('stv-date_pick'); if (dp) dp.value = iso;
    if (typeof _stDateSet === 'function') _stDateSet('stv-date', iso);
  }
}
// pt.158.2 — SINGLE upload → preview first (parse, no save), then confirm.
async function _stvUpload(input) {
  const file = input.files && input.files[0]; input.value = '';
  if (!file) return;
  // pt.178 — auto-detect branch + date from the filename and pre-fill the pickers.
  _stApplyDetected(_stDetectBranchFromName(file.name), _stDetectDateFromName(file.name));
  await _stvRunPreview([file], 'single', _stv_branch, _stv_date);
}
function _stvBulkPick() {
  // pt.178 — branch + date are auto-detected from each filename; the pickers are only a fallback.
  const f = document.getElementById('stv-bulk-file'); if (f) f.click();
}
// pt.158.2 — BULK upload → preview each file (parse, no save), then confirm.
async function _stvBulkUpload(input) {
  const files = input.files ? Array.from(input.files) : []; input.value = '';
  if (!files.length) return;
  await _stvRunPreview(files, 'bulk', _stv_branch, _stv_date);
}
// Build the multipart body for either mode. `preview` toggles dry-run vs save.
function _stvUploadForm(mode, files, branch, date, preview) {
  const fd = new FormData();
  fd.append('employee_id', _stEid());
  fd.append('branch', branch);
  if (preview) fd.append('preview', 'true');
  if (mode === 'single') {
    fd.append('file', files[0]);
    fd.append('date', date);
  } else {
    files.forEach(f => fd.append('files', f));
    if (date) fd.append('date', date);
  }
  return fd;
}
function _stvUploadUrl(mode) {
  return API + '/sales-dashboard/stock-turn/daily-stock/' + (mode === 'single' ? 'upload' : 'bulk-upload');
}
async function _stvRunPreview(files, mode, branch, date) {
  const msg = document.getElementById('stv-msg');
  if (msg) { msg.style.color = '#64748B'; msg.textContent = 'Reading ' + files.length + ' file(s)…'; }
  try {
    const res = await fetch(_stvUploadUrl(mode), { method: 'POST', body: _stvUploadForm(mode, files, branch, date, true) });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    _stv_pending = { mode, files, branch, date, resp: data };
    // pt.181 — align the Stock Date to the first file's own detected date so the
    // "wrong date" guard flags only genuine outliers (not the default period-end).
    try {
      const rows = _stvPreviewRows(_stv_pending);
      const firstDated = rows.find(function (r) { return r.ok && r.date_detected && r.date; });
      if (firstDated && firstDated.date !== _stv_date) _stApplyDetected('', firstDated.date);
    } catch (e) {}
    if (msg) { msg.style.color = '#64748B'; msg.textContent = 'Review the preview below, then confirm to save.'; }
    _stvRenderPreview();
  } catch (e) {
    _stv_pending = null;
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Could not read file: ' + e.message; }
    const box = document.getElementById('stv-preview'); if (box) box.innerHTML = '';
  }
}
// Normalise single + bulk preview responses to one list of file rows.
function _stvPreviewRows(p) {
  if (!p) return [];
  const d = p.resp;
  if (p.mode === 'single') {
    return [{ file: d.file, ok: true, branch: d.branch, branch_detected: d.branch_detected, exists: d.exists, date: d.date, date_display: d.date_display, date_detected: d.date_detected, layout: d.layout,
      categories_detail: d.categories, scrap: d.scrap, no_purity_count: d.no_purity_count, warnings: d.warnings }];
  }
  return (d.results || []).map(r => ({ file: r.file, ok: r.ok, error: r.error, branch: r.branch, branch_detected: r.branch_detected, exists: r.exists, date: r.date, date_display: r.date_display, date_detected: r.date_detected,
    layout: r.layout, categories_detail: r.categories_detail || [], scrap: r.scrap,
    no_purity_count: r.no_purity_count, warnings: r.warnings }));
}
function _stDaysBetween(isoA, isoB) {
  try {
    const a = new Date(isoA + 'T00:00:00'), b = new Date(isoB + 'T00:00:00');
    return Math.round((a - b) / 86400000);
  } catch (e) { return 0; }
}
async function _stvCoverageOpen() {
  const el = document.getElementById('stv-coverage');
  if (!el) return;
  el.innerHTML = '<div style="text-align:center;color:#64748B;font-size:12px;padding:14px">Loading coverage…</div>';
  try {
    const p = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from || '', to_date: _st_to || '', days: '31' });
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/coverage?' + p.toString());
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    el.innerHTML = _stvCoverageHtml(data);
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) {
    el.innerHTML = '<div style="color:#B91C1C;font-size:12px;padding:10px">Could not load coverage: ' + (e.message || e) + '</div>';
  }
}
function _stvCoverageClose() {
  const el = document.getElementById('stv-coverage'); if (el) el.innerHTML = '';
}
function _stvCovDot(status, letter) {
  let bg = '#E2E8F0', fg = '#94A3B8', title = 'not expected';
  if (status === 'ok') { bg = '#DCFCE7'; fg = '#15803D'; title = 'uploaded'; }
  else if (status === 'missing') { bg = '#FEE2E2'; fg = '#B91C1C'; title = 'missing'; }
  return '<span title="' + letter + ' — ' + title + '" style="display:inline-block;min-width:18px;text-align:center;font-size:10px;font-weight:800;border-radius:4px;padding:1px 4px;margin:0 1px;background:' + bg + ';color:' + fg + '">' + letter + '</span>';
}
function _stvCoverageHtml(data) {
  const branches = data.branches || [];
  const rows = data.rows || [];
  if (!branches.length || !rows.length) {
    return '<div data-testid="stv-coverage-panel" style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:14px;margin-bottom:14px;font-size:12px;color:#64748B"><b style="color:#1A1A2E">Upload coverage</b> · No uploaded data in this period yet. <button onclick="_stvCoverageClose()" data-testid="stv-coverage-close" style="float:right;border:none;background:none;color:#64748B;cursor:pointer;font-size:14px">✕</button></div>';
  }
  let head = '<th style="position:sticky;left:0;background:#F8FAFC;text-align:left;padding:6px 8px;font-size:11px;color:#475569;border-bottom:1px solid #E5E7EB">Date</th>';
  branches.forEach(function (b) {
    head += '<th style="padding:6px 8px;font-size:11px;color:#1A1A2E;border-bottom:1px solid #E5E7EB;white-space:nowrap" title="G = Gold, D = Diamond">' + b.branch + '</th>';
  });
  let body = '';
  rows.forEach(function (r) {
    let tds = '<td style="position:sticky;left:0;background:#fff;padding:5px 8px;font-size:11px;font-weight:700;color:#334155;border-bottom:1px solid #F1F5F9;white-space:nowrap">' + r.display + '</td>';
    branches.forEach(function (b) {
      const c = (r.cells || {})[b.branch] || { gold: 'na', studded: 'na' };
      tds += '<td data-testid="stv-cov-' + b.branch + '-' + r.date + '" style="text-align:center;padding:4px 6px;border-bottom:1px solid #F1F5F9;white-space:nowrap">' + _stvCovDot(c.gold, 'G') + _stvCovDot(c.studded, 'D') + '</td>';
    });
    body += '<tr>' + tds + '</tr>';
  });
  const legend = '<span style="margin-right:12px">' + _stvCovDot('ok', 'G') + _stvCovDot('ok', 'D') + ' uploaded</span>'
    + '<span style="margin-right:12px">' + _stvCovDot('missing', 'G') + ' missing</span>'
    + '<span>' + _stvCovDot('na', 'G') + ' not expected</span>';
  return '<div data-testid="stv-coverage-panel" style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
    + '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">'
    + '<div style="font-size:13px;font-weight:800;color:#1A1A2E"><i class="fas fa-table-cells" style="margin-right:6px;color:#047857"></i>Upload coverage · ' + (data.from_display || '') + ' → ' + (data.to_display || '') + '</div>'
    + '<div style="font-size:12px;color:' + (data.total_missing ? '#B91C1C' : '#15803D') + ';font-weight:700">' + (data.total_missing ? (data.total_missing + ' cell(s) missing (' + data.gold_missing + ' Gold, ' + data.studded_missing + ' Diamond)') : 'All expected files present') + '</div>'
    + '<button onclick="_stvCoverageClose()" data-testid="stv-coverage-close" style="margin-left:auto;border:none;background:none;color:#64748B;cursor:pointer;font-size:16px">✕</button>'
    + '</div>'
    + '<div style="font-size:11px;color:#64748B;margin-bottom:8px">' + legend + '</div>'
    + '<div style="overflow:auto;max-height:460px;border:1px solid #F1F5F9;border-radius:8px"><table style="border-collapse:collapse;width:100%"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table></div>'
    + '</div>';
}
function _stvLayoutBadge(layout) {
  const isGold = layout === 'gold_summary';
  const bg = isGold ? '#FEF3C7' : '#EDE9FE', fg = isGold ? '#92400E' : '#5B21B6';
  const label = isGold ? 'Gold Stock Summary' : 'Current Stock';
  return '<span style="font-size:10px;font-weight:800;border-radius:999px;padding:2px 8px;background:' + bg + ';color:' + fg + '">' + label + '</span>';
}
function _stvCatChip(c) {
  const isVal = c.basis === 'value';
  const amt = isVal ? ('AED ' + _stvFmtVal(c.purchase_amount)) : _stvFmtWt(c.gross_wt);
  // pt.159 — Preview Diff: delta vs the previous uploaded day for this category.
  const cur = isVal ? (c.purchase_amount || 0) : (c.gross_wt || 0);
  const hasPrev = isVal ? (c.prev_purchase_amount !== undefined) : (c.prev_gross_wt !== undefined);
  let diff = '';
  if (hasPrev) {
    const prev = isVal ? (c.prev_purchase_amount || 0) : (c.prev_gross_wt || 0);
    const d = cur - prev;
    const pct = prev ? (d / prev) * 100 : (cur ? 100 : 0);
    const thr = (_st_settings && ((_st_settings.diff_thresholds || {})[c.code] || _st_settings.diff_amber_pct)) || 10;
    const big = Math.abs(pct) >= thr;                    // flag jumps ≥ threshold%
    const meta = Math.abs(pct) < 0.5 ? { c: '#64748B', i: 'fa-minus' } : (d > 0 ? { c: big ? '#B45309' : '#15803D', i: 'fa-arrow-up' } : { c: big ? '#B45309' : '#B91C1C', i: 'fa-arrow-down' });
    const dv = isVal ? ('AED ' + _stvFmtVal(Math.abs(d))) : (_stvFmtWt(Math.abs(d)));
    const pctTxt = prev ? (' ' + (d > 0 ? '+' : '−') + Math.abs(pct).toFixed(0) + '%') : '';
    diff = '<span title="vs ' + (c.prev_date_display || 'previous day') + '" style="margin-left:5px;color:' + meta.c + ';font-weight:800"><i class="fas ' + meta.i + '" style="font-size:9px;margin-right:2px"></i>' + dv + pctTxt + '</span>';
  } else {
    diff = '<span style="margin-left:5px;color:#0D9488;font-weight:700;font-size:10px">NEW</span>';
  }
  return '<span data-testid="stv-preview-cat-' + (c.code || '') + '" style="display:inline-block;font-size:11px;font-weight:700;border-radius:6px;padding:2px 8px;margin:2px 6px 2px 0;background:#F1F5F9;color:#1A1A2E">' + (c.category || c.code) + ' · ' + amt + diff + '</span>';
}
function _stvRenderPreview() {
  const box = document.getElementById('stv-preview'); if (!box) return;
  const p = _stv_pending;
  if (!p) { box.innerHTML = ''; return; }
  const rows = _stvPreviewRows(p);
  const okRows = rows.filter(r => r.ok);
  const badRows = rows.filter(r => !r.ok);
  const totalWarn = okRows.reduce((n, r) => n + (r.no_purity_count || 0), 0);
  let h = '<div data-testid="stv-preview-card" style="background:#fff;border:2px solid #4338CA;border-radius:12px;overflow:hidden;margin:4px 0 14px">'
    + '<div style="background:#EEF2FF;padding:10px 14px;font-size:13px;font-weight:800;color:#3730A3;display:flex;align-items:center;gap:8px"><i class="fas fa-magnifying-glass-chart"></i>Preview — nothing is saved yet. Confirm the totals below.</div>'
    + '<div style="padding:6px 14px 12px">';
  rows.forEach((r, i) => {
    if (!r.ok) {
      h += '<div data-testid="stv-preview-bad-' + i + '" style="border-top:1px solid #F1F5F9;padding:10px 0;color:#B91C1C;font-size:12px"><i class="fas fa-circle-xmark" style="margin-right:6px"></i><b>' + (r.file || 'file') + '</b> — ' + (r.error || 'could not read') + '</div>';
      return;
    }
    const cats = (r.categories_detail || []).map(_stvCatChip).join('') || '<span style="color:#94A3B8;font-size:11px">no categories</span>';
    const scrap = r.scrap ? '<span data-testid="stv-preview-scrap-' + i + '" title="Tracked separately — never part of any turn" style="display:inline-block;font-size:11px;font-weight:700;border-radius:6px;padding:2px 8px;margin:2px 4px 2px 0;background:#FEF2F2;color:#9A3412;border:1px solid #FED7AA"><i class="fas fa-recycle" style="margin-right:4px"></i>Scrap/Dust ' + _stvFmtWt(r.scrap.gross_wt) + ' · ' + r.scrap.qty + ' pcs (excluded)</span>' : '';
    const warn = r.no_purity_count ? '<span style="font-size:11px;color:#B45309;margin-left:6px"><i class="fas fa-triangle-exclamation"></i> ' + r.no_purity_count + ' line(s) need purity</span>' : '';
    const brName = r.branch || p.branch || '—';
    const brTag = r.branch_detected ? '<span title="Branch read from the file" style="font-size:9px;font-weight:800;border-radius:999px;padding:1px 6px;margin-left:5px;background:#DCFCE7;color:#166534"><i class="fas fa-wand-magic-sparkles" style="margin-right:3px"></i>auto</span>' : '';
    const dtTag = r.date_detected ? '<span title="Date read from the file" style="font-size:9px;font-weight:800;border-radius:999px;padding:1px 6px;margin-left:4px;background:#DCFCE7;color:#166534"><i class="fas fa-wand-magic-sparkles" style="margin-right:3px"></i>auto</span>' : '';
    let dateWarn = '';
    if (r.date && _stv_date && r.date !== _stv_date) {
      const dd = Math.abs(_stDaysBetween(r.date, _stv_date));
      if (dd > 7) dateWarn = '<div data-testid="stv-preview-datewarn-' + i + '" style="margin-top:4px;font-size:11px;color:#B45309;background:#FFFBEB;border:1px solid #FDE68A;border-radius:6px;padding:4px 8px"><i class="fas fa-triangle-exclamation" style="margin-right:5px"></i>This file is dated <b>' + (r.date_display || r.date) + '</b> — <b>' + dd + ' days</b> from the Stock Date you set (<b>' + (typeof _stDisplay === 'function' ? _stDisplay(_stv_date) : _stv_date) + '</b>). Make sure it\'s the right file before saving.</div>';
    }
    const existsWarn = r.exists ? '<div data-testid="stv-preview-exists-' + i + '" style="margin-top:4px;font-size:11px;color:#92400E;background:#FEF3C7;border:1px solid #FDE68A;border-radius:6px;padding:4px 8px"><i class="fas fa-clock-rotate-left" style="margin-right:5px"></i><b>' + brName + '</b> already has a <b>' + (r.layout === 'gold_summary' ? 'Gold' : 'Diamond') + '</b> file saved for <b>' + (r.date_display || 'this date') + '</b> — saving will <b>replace</b> it.</div>' : '';
    h += '<div data-testid="stv-preview-file-' + i + '" style="border-top:1px solid #F1F5F9;padding:10px 0">'
      + '<div style="font-size:12px;color:#334155;margin-bottom:4px"><b>' + (r.file || '(file)') + '</b> · <b style="color:#4338CA" data-testid="stv-preview-branch-' + i + '">' + brName + '</b>' + brTag + ' · <b data-testid="stv-preview-date-' + i + '">' + (r.date_display || '') + '</b>' + dtTag + ' &nbsp;' + _stvLayoutBadge(r.layout) + warn + '</div>'
      + dateWarn + existsWarn
      + '<div>' + cats + scrap + '</div></div>';
  });
  h += '</div>';
  h += '<div style="display:flex;gap:10px;align-items:center;padding:10px 14px;background:#F8FAFC;border-top:1px solid #E5E7EB">'
    + '<button onclick="_stvConfirmSave()" data-testid="stv-preview-confirm" ' + (okRows.length ? '' : 'disabled ')
    + 'style="padding:8px 18px;border:none;border-radius:6px;background:' + (okRows.length ? '#16A34A' : '#CBD5E1') + ';color:#fff;font-size:13px;font-weight:800;cursor:' + (okRows.length ? 'pointer' : 'not-allowed') + '"><i class="fas fa-check" style="margin-right:6px"></i>Confirm &amp; Save ' + okRows.length + ' file' + (okRows.length === 1 ? '' : 's') + '</button>'
    + '<button onclick="_stvCancelPreview()" data-testid="stv-preview-cancel" style="padding:8px 16px;border:1px solid #CBD5E1;border-radius:6px;background:#fff;color:#475569;font-size:13px;font-weight:700;cursor:pointer">Cancel</button>'
    + (badRows.length ? '<span style="font-size:11px;color:#B91C1C;margin-left:auto">' + badRows.length + ' file(s) will be skipped</span>' : (totalWarn ? '<span style="font-size:11px;color:#B45309;margin-left:auto">' + totalWarn + ' purity warning(s) — safe to save</span>' : ''))
    + '</div></div>';
  box.innerHTML = h;
}
function _stvCancelPreview() {
  _stv_pending = null;
  const box = document.getElementById('stv-preview'); if (box) box.innerHTML = '';
  const msg = document.getElementById('stv-msg'); if (msg) { msg.style.color = '#64748B'; msg.textContent = 'Upload cancelled.'; }
}
async function _stvConfirmSave() {
  const p = _stv_pending; if (!p) return;
  const msg = document.getElementById('stv-msg');
  if (msg) { msg.style.color = '#64748B'; msg.textContent = 'Saving…'; }
  const box = document.getElementById('stv-preview'); if (box) box.innerHTML = '<div style="padding:12px;color:#64748B;font-size:12px"><div class="spinner"></div> Saving…</div>';
  try {
    const res = await fetch(_stvUploadUrl(p.mode), { method: 'POST', body: _stvUploadForm(p.mode, p.files, p.branch, p.date, false) });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
    if (p.mode === 'single') {
      const cats = (data.categories || []).map(c => c.code).join(', ');
      const unmapped = Object.keys(data.unmapped || {}).length;
      if (msg) { msg.style.color = data.no_purity_count ? '#B45309' : '#15803D';
        msg.innerHTML = `Saved ${data.branch} ${data.date_display}: ${data.rows_used} rows (${cats})` + (unmapped ? ` · ${unmapped} unmapped code(s) skipped` : '') + _stNoPurityMsg(data.warnings); }
    } else {
      const results = data.results || [];
      const ok = results.filter(r => r.ok);
      const bad = results.filter(r => !r.ok);
      const allWarn = [].concat.apply([], ok.map(r => (r.warnings || []).map(w => { w = Object.assign({}, w); w.on = r.date_display; return w; })));
      // pt.180 — clear bulk summary: "X of Y saved", dates per branch, skipped list.
      const byBranch = {};
      ok.forEach(r => { (byBranch[r.branch] = byBranch[r.branch] || []).push(r.date_display); });
      const brLines = Object.keys(byBranch).map(b => '<div style="font-size:11px;color:#166534;margin-top:2px">• <b>' + b + '</b>: ' + byBranch[b].join(', ') + '</div>').join('');
      const skipLines = bad.length ? '<div style="margin-top:5px;font-size:11px;color:#B91C1C"><b>' + bad.length + ' skipped:</b>' + bad.map(r => '<div style="margin-top:1px">• ' + (r.file || 'file') + ' — ' + (r.error || 'could not read') + '</div>').join('') + '</div>' : '';
      const allOk = bad.length === 0;
      const head = '<div style="display:flex;align-items:center;gap:8px;font-weight:800;font-size:13px;color:' + (allOk ? '#15803D' : '#B45309') + '"><i class="fas ' + (allOk ? 'fa-circle-check' : 'fa-triangle-exclamation') + '"></i>Saved ' + data.saved + ' of ' + data.files + ' file' + (data.files === 1 ? '' : 's') + (allOk ? '' : ' · ' + bad.length + ' skipped') + '</div>';
      if (msg) {
        msg.style.color = '#334155';
        msg.innerHTML = '<div data-testid="stv-bulk-summary" style="background:' + (allOk ? '#F0FDF4' : '#FFFBEB') + ';border:1px solid ' + (allOk ? '#BBF7D0' : '#FDE68A') + ';border-radius:8px;padding:8px 12px;margin-top:6px">' + head + brLines + skipLines + '</div>' + _stNoPurityMsg(allWarn);
      }
    }
    _stv_pending = null;
    await _stvLoad();
  } catch (e) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
    _stvRenderPreview();
  }
}
// pt.126.17 — entry-level "no purity" warning shown right after upload. Lines
// with no purity go into an OTHER bucket and won't match sales, so we prompt the
// uploader to fix the purity in the source file and re-upload.
function _stNoPurityMsg(warnings) {
  if (!warnings || !warnings.length) return '';
  const items = warnings.slice(0, 10).map(w => {
    const bits = [];
    if (w.gross_wt) bits.push(_stvFmtWt(w.gross_wt) + ' g');
    if (w.qty) bits.push(w.qty + ' pcs');
    if (w.purchase_amount) bits.push('AED ' + _stvFmtVal(w.purchase_amount));
    return '<li style="margin:2px 0"><b>' + (w.category || '') + '</b> — "' + (w.product || '(unnamed)') + '"' + (w.on ? ' <span style="color:#B45309">(' + w.on + ')</span>' : '') + (bits.length ? ' · ' + bits.join(' · ') : '') + '</li>';
  }).join('');
  const more = warnings.length > 10 ? '<li>…and ' + (warnings.length - 10) + ' more</li>' : '';
  return '<div data-testid="st-no-purity-warning" style="margin-top:8px;background:#FFFBEB;border:1px solid #FCD34D;border-radius:8px;padding:10px 12px;color:#92400E;font-size:12px;line-height:1.5">'
    + '<b><i class="fas fa-triangle-exclamation" style="margin-right:6px"></i>' + warnings.length + ' stock line' + (warnings.length === 1 ? '' : 's') + ' have NO purity</b> — they went into an "OTHER" bucket and won\'t match sales. Add the purity (22K / 18K / …) to these lines in your Excel and re-upload:'
    + '<ul style="margin:6px 0 0 18px;padding:0">' + items + more + '</ul></div>';
}

// pt.158.2 — Missing-Day Alert: specific calendar dates each branch skipped in
// the last 30 days, so no day silently drops out of Stock Turn.
// pt.162 — Target Miss Alert: store×category (and product-type) below target.
function _stvTargetMissHtml(misses, compact) {
  if (!misses || !misses.length) return '';
  const shown = misses.slice(0, compact ? 6 : 40);
  const rows = shown.map(function (m) {
    const unit = m.basis === 'value' ? '×' : '×';
    const name = m.level === 'karat' ? (m.category + ' › ' + m.type_label + ' · ' + m.karat) : (m.level === 'type' ? (m.category + ' › ' + m.type_label) : m.category);
    const bar = Math.max(4, Math.min(100, Math.round((m.turn / m.target) * 100)));
    return '<div data-testid="stv-miss-' + m.branch + '-' + m.code + (m.type ? '-' + m.type : '') + (m.karat ? '-' + m.karat : '') + '" style="display:flex;align-items:center;gap:8px;padding:5px 0;border-top:1px solid #FEE2E2">'
      + '<div style="min-width:150px;font-size:12px;font-weight:800;color:#7F1D1D">' + m.branch + '</div>'
      + '<div style="flex:1;font-size:12px;color:#7F1D1D">' + name + (m.level === 'type' || m.level === 'karat' ? ' <span style="font-size:9px;color:#B45309;background:#FEF3C7;border-radius:4px;padding:0 5px">' + m.level + '</span>' : '') + '</div>'
      + '<div style="width:120px;background:#FEE2E2;border-radius:999px;height:8px;overflow:hidden"><div style="width:' + bar + '%;height:100%;background:#EF4444"></div></div>'
      + '<div style="min-width:150px;text-align:right;font-size:12px;font-weight:800;color:#B91C1C">' + Number(m.turn).toFixed(2) + unit + ' <span style="color:#94A3B8;font-weight:600">/ ' + Number(m.target).toFixed(2) + unit + '</span> <span style="color:#DC2626">−' + m.shortfall_pct + '%</span></div>'
      + '</div>';
  }).join('');
  const more = misses.length > shown.length ? '<div style="font-size:11px;color:#B91C1C;margin-top:6px">+' + (misses.length - shown.length) + ' more below target</div>' : '';
  return '<div data-testid="stv-target-miss" style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #EF4444;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
    + '<div style="display:flex;align-items:center;gap:8px;color:#B91C1C;font-weight:800;font-size:13px"><i class="fas fa-bullseye"></i>Below target — ' + misses.length + ' store' + (misses.length === 1 ? '' : 's') + ' × line' + (misses.length === 1 ? '' : 's') + '</div>'
    + '<div style="font-size:12px;color:#7F1D1D;margin:2px 0 8px">These store lines are turning below their set target. Worst gap first.</div>'
    + rows + more + '</div>';
}

// pt.165 — Slipping Spotlight: stores whose turn dropped vs last calendar month.
// Uses the backend `slipping` flag (turn < prev_turn, both present) per category.
function _stvSlippingHtml(branches, annF, annSuffix) {
  const items = [];
  (branches || []).forEach(function (b) {
    (b.categories || []).forEach(function (cat) {
      if (cat.slipping && cat.turn !== null && cat.turn !== undefined && cat.prev_turn !== null && cat.prev_turn !== undefined) {
        items.push({
          branch: b.branch, category: cat.category, code: cat.code,
          turn: cat.turn, prev_turn: cat.prev_turn, prev_label: cat.prev_label || 'last mo',
          drop: cat.prev_turn - cat.turn,
          drop_pct: cat.prev_turn > 0 ? Math.round(((cat.prev_turn - cat.turn) / cat.prev_turn) * 100) : 0
        });
      }
    });
  });
  if (!items.length) return '';
  items.sort(function (a, b) { return b.drop - a.drop; });
  const suf = annSuffix || '×';
  const f = annF || 1;
  const rows = items.map(function (it) {
    return '<div data-testid="stv-slipping-' + it.branch + '-' + it.code + '" style="display:flex;align-items:center;gap:8px;padding:5px 0;border-top:1px solid #FECACA">'
      + '<div style="min-width:150px;font-size:12px;font-weight:800;color:#7F1D1D">' + it.branch + '</div>'
      + '<div style="flex:1;font-size:12px;color:#7F1D1D">' + it.category + '</div>'
      + '<div style="min-width:210px;text-align:right;font-size:12px;font-weight:800;color:#B91C1C"><i class="fas fa-arrow-down" style="font-size:9px;margin-right:3px"></i>' + Number(it.turn * f).toFixed(2) + suf + ' <span style="color:#94A3B8;font-weight:600">from ' + Number(it.prev_turn * f).toFixed(2) + suf + ' · ' + it.prev_label + '</span> <span style="color:#DC2626">−' + it.drop_pct + '%</span></div>'
      + '</div>';
  }).join('');
  return '<div data-testid="stv-slipping" style="background:#FEF2F2;border:1px solid #FCA5A5;border-left:4px solid #DC2626;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
    + '<div style="display:flex;align-items:center;gap:8px;color:#B91C1C;font-weight:800;font-size:13px"><i class="fas fa-arrow-trend-down"></i>Slipping vs last month — ' + items.length + ' store line' + (items.length === 1 ? '' : 's') + ' turning slower</div>'
    + '<div style="font-size:12px;color:#7F1D1D;margin:2px 0 8px">These lines rotate slower this period than last calendar month. Biggest drop first — chase these first.</div>'
    + rows + '</div>';
}


function _stMissingDaysHtml() {
  const m = _st_missing;
  if (!m || !m.gap_branch_count) return '';
  const _typePill = function (label) {
    if (!label) return '';
    const isBoth = label.indexOf('+') >= 0;
    const bg = isBoth ? '#FEE2E2' : (label === 'Gold' ? '#FEF3C7' : '#EDE9FE');
    const fg = isBoth ? '#991B1B' : (label === 'Gold' ? '#92400E' : '#5B21B6');
    return '<span style="font-size:9px;font-weight:800;border-radius:999px;padding:1px 6px;margin-left:4px;background:' + bg + ';color:' + fg + '">' + label + '</span>';
  };
  const cards = (m.gap_branches || []).map(function (b) {
    const items = b.missing_items || (b.missing || []).map(function (d, i) { return { date: d, display: (b.missing_display || [])[i] || d, label: '' }; });
    const N = Math.min(items.length, 20);
    let chips = '';
    for (let i = 0; i < N; i++) {
      const it = items[i], d = it.display, di = it.date;
      const lbl = it.label ? ' (' + it.label + ')' : '';
      chips += '<span data-testid="st-missing-chip-' + b.branch + '-' + di + '" onclick="_stvFillGap(\'' + b.branch + '\',\'' + di + '\')" title="Click to upload ' + b.branch + ' ' + d + (it.label ? ' — missing ' + it.label : '') + '" style="cursor:pointer;background:#fff;border:1px solid #FCA5A5;color:#B91C1C;border-radius:6px;padding:2px 7px;font-size:11px;font-weight:700;margin:2px;transition:background-color .15s,color .15s" onmouseover="this.style.background=\'#B91C1C\';this.style.color=\'#fff\'" onmouseout="this.style.background=\'#fff\';this.style.color=\'#B91C1C\'"><i class="fas fa-upload" style="margin-right:4px;font-size:9px"></i>' + d + '</span>' + _typePill(it.label);
    }
    const more = b.missing_count > N ? '<span style="font-size:11px;color:#B91C1C;margin-left:4px">+' + (b.missing_count - N) + ' more</span>' : '';
    return '<div data-testid="st-missing-branch-' + b.branch + '" style="margin-top:8px">'
      + '<div style="font-size:12px;font-weight:800;color:#7F1D1D;margin-bottom:2px">' + b.branch + ' · <span style="color:#B91C1C">' + b.missing_count + ' day' + (b.missing_count === 1 ? '' : 's') + ' missing</span> <span style="font-weight:600;color:#94A3B8">(since ' + b.first_display + ')</span></div>'
      + '<div style="display:flex;flex-wrap:wrap;align-items:center">' + chips + more + '</div></div>';
  }).join('');
  return '<div data-testid="st-missing-days" style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #EF4444;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
    + '<div style="display:flex;align-items:center;gap:8px;color:#B91C1C;font-weight:800;font-size:13px"><i class="fas fa-calendar-xmark"></i>Missing daily uploads — ' + m.gap_branch_count + ' branch' + (m.gap_branch_count === 1 ? '' : 'es') + ' · ' + m.total_missing + ' day' + (m.total_missing === 1 ? '' : 's') + '</div>'
    + '<div style="font-size:12px;color:#7F1D1D;margin-top:2px">These days in the viewed period (' + m.from_display + ' → ' + m.to_display + ') are missing a <b>Diamond</b> or <b>Gold</b> file — <b>tap a date to upload it</b> so Average Stock &amp; turn stay accurate. The tag shows which file is missing.</div>'
    + cards + '</div>';
}

// pt.185 — Proposal-vs-Actual sparkline: a tiny inline SVG plotting the daily
// closing stock across the month (line) against the flat proposal (dashed).
// Green when the latest actual sits at/above proposal, red when below.
function _stvSparkline(cat, branch) {
  const s = (cat && cat.series) || [];
  if (s.length < 2) return '';
  const isVal = cat.basis === 'value';
  const prop = isVal ? (cat.proposal_val || 0) : (cat.proposal_wt || 0);
  const prevAvg = (cat.prev_avg != null && cat.prev_avg > 0) ? cat.prev_avg : 0;
  const vals = s.map(function (p) { return p.v; });
  const W = 96, H = 26, PAD = 3;
  let lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  if (prop > 0) { lo = Math.min(lo, prop); hi = Math.max(hi, prop); }
  if (prevAvg > 0) { lo = Math.min(lo, prevAvg); hi = Math.max(hi, prevAvg); }
  if (hi === lo) { hi = lo + 1; }
  const x = function (i) { return PAD + (i * (W - 2 * PAD) / (s.length - 1)); };
  const y = function (v) { return H - PAD - ((v - lo) / (hi - lo)) * (H - 2 * PAD); };
  const pts = s.map(function (p, i) { return x(i).toFixed(1) + ',' + y(p.v).toFixed(1); }).join(' ');
  const last = vals[vals.length - 1];
  const above = prop > 0 && last >= prop;
  const lineCol = prop > 0 ? (above ? '#15803D' : '#B91C1C') : '#64748B';
  let svg = '<svg width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" style="display:block;margin-top:3px" data-testid="stv-spark-' + (branch || '') + '-' + cat.code + '">';
  // pt.186 — faint LAST-MONTH average line (blue, thin dots) for quick trend read
  if (prevAvg > 0) {
    const qy = y(prevAvg).toFixed(1);
    svg += '<line x1="' + PAD + '" y1="' + qy + '" x2="' + (W - PAD) + '" y2="' + qy + '" stroke="#93C5FD" stroke-width="1" stroke-dasharray="1,2"/>';
  }
  if (prop > 0) {
    const py = y(prop).toFixed(1);
    svg += '<line x1="' + PAD + '" y1="' + py + '" x2="' + (W - PAD) + '" y2="' + py + '" stroke="#94A3B8" stroke-width="1" stroke-dasharray="3,2"/>';
  }
  svg += '<polyline points="' + pts + '" fill="none" stroke="' + lineCol + '" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>';
  svg += '<circle cx="' + x(s.length - 1).toFixed(1) + '" cy="' + y(last).toFixed(1) + '" r="1.8" fill="' + lineCol + '"/></svg>';
  const parts = ['Daily stock trend'];
  if (prop > 0) parts.push('· proposed ' + (isVal ? _stvAED(prop) : _stvFmtWt(prop)) + ' (grey dash)');
  if (prevAvg > 0) parts.push('· ' + (cat.prev_label || 'last mo') + ' avg ' + (isVal ? _stvAED(prevAvg) : _stvFmtWt(prevAvg)) + ' (blue dots)');
  return '<div title="' + parts.join(' ').replace(/"/g, '&quot;') + '" style="display:inline-block">' + svg + '</div>';
}

function _stvScrapPanelHtml(scrap) {
  const latest = (scrap && scrap.latest) || [];
  const oldJ = (scrap && scrap.old_jewellery) || [];
  if (!latest.length && !oldJ.length) return '';
  // pt.212 — rate editing is admin-only (matches backend _can_delete_stock_upload):
  // real admin roles OR a named stock deleter/uploader (e.g. Tharique 107).
  const isAdmin = ((typeof currentUser !== 'undefined' && currentUser && ['superadmin', 'coo', 'chairman', 'md', 'hr'].indexOf((currentUser.role || '').toLowerCase()) >= 0) || !!_st_can_delete);
  const byBranch = (scrap && scrap.gold_rate_by_branch) || {};
  const globalRate = (scrap && scrap.gold_rate_24k) || 0;
  const rows = latest.map(function (r) {
    const prodCount = (r.products || []).length;
    const prodTip = (r.products || []).map(function (p) { return p.product + ': ' + _stvFmtWt(p.gross_wt); }).join(' · ');
    return '<tr data-testid="stv-scrap-row-' + r.branch + '" style="border-top:1px solid #F1F5F9">'
      + '<td style="padding:8px 12px;font-weight:700;color:#1A1A2E">' + r.branch + _stvScrapTrendBadge(r) + '</td>'
      + '<td style="padding:8px 12px;color:#64748B">' + r.date_display + '</td>'
      + '<td style="padding:8px 12px;text-align:right;font-weight:800;color:#9A3412">' + _stvFmtWt(r.gross_wt) + '</td>'
      + '<td data-testid="stv-scrap-fine-' + r.branch + '" style="padding:8px 12px;text-align:right;font-weight:700;color:#047857" title="Estimated pure gold (24K equivalent) = gross weight x karat/24. Net weight from the ERP is unreliable for scrap, so yield is estimated from the karat mix.">'
      + (r.fine_gold_est ? ('&#8776; ' + _stvFmtWt(r.fine_gold_est)) : '<span style="color:#CBD5E1">&mdash;</span>')
      + (r.fine_gold_value_aed ? ('<div style="font-size:10px;color:#B45309;font-weight:700">&#8776; AED ' + Number(r.fine_gold_value_aed).toLocaleString() + '</div>') : '')
      + (r.unclassified_gross ? ('<div style="font-size:10px;color:#94A3B8;font-weight:400">+' + _stvFmtWt(r.unclassified_gross) + ' unmarked</div>') : '')
      + '</td>'
      + _stvScrapRateCell(r, byBranch, globalRate, isAdmin)
      + '<td style="padding:8px 12px;text-align:right;color:#475569">' + r.qty + ' pcs</td>'
      + '<td style="padding:8px 12px;color:#94A3B8;font-size:11px" title="' + prodTip.replace(/"/g, '') + '">' + prodCount + ' line' + (prodCount === 1 ? '' : 's') + '</td>'
      + '<td style="padding:8px 12px;text-align:right;white-space:nowrap">' + _stvScrapWa(r.branch)
      + (_st_can_delete ? ' <button onclick="_stvScrapClear(\'' + r.branch + '\')" data-testid="stv-scrap-clear-' + r.branch + '" title="Clear this store&#39;s old gold (e.g. after it was melted). It returns only when a new gold file with scrap is uploaded." style="margin-left:6px;padding:5px 9px;border:1px solid #FCA5A5;border-radius:6px;background:#fff;color:#B91C1C;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-trash-can" style="margin-right:3px"></i>Clear</button>' : '')
      + '</td>'
      + '</tr>';
  }).join('');
  const growing = latest.filter(function (r) { return r.growing; });
  const growBanner = growing.length
    ? '<div data-testid="stv-scrap-growing-banner" style="padding:8px 14px;background:#FEF2F2;border-bottom:1px solid #FECACA;color:#B91C1C;font-size:12px;font-weight:700"><i class="fas fa-arrow-trend-up" style="margin-right:6px"></i>' + growing.length + ' store' + (growing.length === 1 ? '' : 's') + ' building up old gold vs last week — ' + growing.map(function (g) { return g.branch; }).join(', ') + '. Push these for melting.</div>'
    : '';
  const waCount = (_stv_scrap_wa && _stv_scrap_wa.count) || latest.length;
  return '<div data-testid="stv-scrap-panel" style="background:#fff;border:1px solid #FED7AA;border-radius:10px;overflow:hidden;margin-bottom:14px">'
    + '<div style="padding:10px 14px;font-size:13px;font-weight:800;color:#9A3412;border-bottom:1px solid #FFEDD5;background:#FFF7ED;display:flex;align-items:center;gap:7px;flex-wrap:wrap"><i class="fas fa-recycle"></i>Scrap &amp; Dust <span style="font-weight:600;color:#C2703E;font-size:11px">— old gold on hand · tracked separately · tap <b>Send</b> to WhatsApp each store to push for melting</span>'
    + '<span style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;align-items:center">'
    + (isAdmin ? ('<span style="display:inline-flex;align-items:center;gap:4px;font-size:11px;color:#9A3412;font-weight:700" title="Default shop rate of the day for 24K gold (AED per gram). Each store can override it with its own rate in the table below.">Default 24K AED/g:<input id="stv-gold-rate" data-testid="stv-gold-rate-input" type="number" min="0" step="0.01" value="' + (scrap.gold_rate_24k || '') + '" style="width:80px;padding:4px 6px;border:1px solid #FDBA74;border-radius:6px;font-size:11px" /><button onclick="_stvSaveGoldRate()" data-testid="stv-gold-rate-save" style="padding:5px 9px;border:0;border-radius:6px;background:#B45309;color:#fff;font-size:11px;font-weight:700;cursor:pointer">Set</button>' + (scrap.gold_rate_global_updated_at ? ('<span data-testid="stv-gold-rate-updated" style="font-size:9px;color:#C2703E;font-weight:600;margin-left:2px">upd ' + _stvFmtDate(scrap.gold_rate_global_updated_at) + (scrap.gold_rate_global_updated_by ? ' \u00b7 ' + scrap.gold_rate_global_updated_by : '') + '</span>') : '') + '<button onclick="_stvShowRateLog()" data-testid="stv-rate-log-btn" title="See who changed the 24K rate and when" style="padding:5px 9px;border:1px solid #FED7AA;border-radius:6px;background:#FFF7ED;color:#9A3412;font-size:10px;font-weight:700;cursor:pointer">Rate log</button></span>') : '')
    + '<button onclick="_stvScrapSendAll()" data-testid="stv-scrap-sendall" style="padding:5px 12px;border:0;border-radius:6px;background:#25D366;color:#fff;font-size:11px;font-weight:800;cursor:pointer">Send All' + (waCount ? (' (' + waCount + ')') : '') + '</button>'
    + (isAdmin ? '<button onclick="_stvScrapNumbers()" data-testid="stv-scrap-numbers" style="padding:5px 10px;border:1px solid #FDBA74;border-radius:6px;background:#fff;color:#9A3412;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-address-book" style="margin-right:4px"></i>Numbers</button>' : '')
    + '<button onclick="_stvScrapExport(\'xlsx\')" data-testid="stv-scrap-export-xlsx" style="padding:5px 10px;border:1px solid #FDBA74;border-radius:6px;background:#fff;color:#9A3412;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-file-excel" style="margin-right:4px"></i>Excel</button>'
    + '<button onclick="_stvScrapExport(\'pdf\')" data-testid="stv-scrap-export-pdf" style="padding:5px 10px;border:1px solid #FDBA74;border-radius:6px;background:#fff;color:#9A3412;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-file-pdf" style="margin-right:4px"></i>PDF</button>'
    + (_st_can_delete ? '<button onclick="_stvScrapClearAll()" data-testid="stv-scrap-clearall" title="Clear the tracked old-gold for EVERY store at once (with one combined Undo)" style="padding:5px 10px;border:1px solid #FCA5A5;border-radius:6px;background:#FEF2F2;color:#B91C1C;font-size:11px;font-weight:800;cursor:pointer"><i class="fas fa-trash-can" style="margin-right:4px"></i>Clear all</button>' : '')
    + '</span></div>'
    + growBanner
    + (latest.length ? ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;min-width:660px"><thead><tr style="background:#FFF7ED;color:#9A3412;text-align:left">'
    + '<th style="padding:8px 12px">Branch</th><th style="padding:8px 12px">Latest Date</th><th style="padding:8px 12px;text-align:right">Closing Gross Wt</th><th style="padding:8px 12px;text-align:right">Est. Fine Gold 24K</th><th style="padding:8px 12px;text-align:right" title="24K rate (AED/g) used to value this store\'s scrap — the store override if set, else the default rate">24K Rate (AED/g)</th><th style="padding:8px 12px;text-align:right">Pieces</th><th style="padding:8px 12px">Detail</th><th style="padding:8px 12px;text-align:right">Old-Gold Alert</th></tr></thead><tbody>'
    + rows + '</tbody></table></div>'
    + _stvScrapTrendHtml(scrap)) : '')
    + _stvOldJewelleryHtml(scrap)
    + '</div>';
}

// pt.212 — DD/MM/YYYY from an ISO date/datetime string (uniform date format).
function _stvFmtDate(iso) {
  if (!iso) return '';
  const p = String(iso).slice(0, 10).split('-');
  return p.length === 3 ? (p[2] + '/' + p[1] + '/' + p[0]) : String(iso);
}

// pt.212 — a scrap row's 24K rate cell: shows the effective rate + whether it's
// the store's own override or the default, plus (for admins) an inline editor.
function _stvScrapRateCell(r, byBranch, globalRate, isAdmin) {
  const ov = byBranch[r.branch];
  const eff = r.gold_rate_used || 0;
  const src = r.gold_rate_source; // 'branch' | 'global' | null
  const srcTxt = src === 'branch' ? '<span style="color:#047857;font-weight:700">store</span>'
    : (src === 'global' ? '<span style="color:#64748B">default</span>' : '<span style="color:#CBD5E1">not set</span>');
  const effTxt = eff ? ('AED ' + Number(eff).toLocaleString() + '/g') : '&mdash;';
  const updTxt = ov ? ('<div style="font-size:9px;color:#94A3B8">upd ' + _stvFmtDate(ov.updated_at) + (ov.updated_by ? ' \u00b7 ' + ov.updated_by : '') + '</div>') : '';
  if (!isAdmin) {
    return '<td data-testid="stv-scrap-rate-' + r.branch + '" style="padding:8px 12px;text-align:right;font-size:11px;color:#475569;white-space:nowrap">' + effTxt + ' <span style="font-size:9px">(' + (src === 'branch' ? 'store' : (src === 'global' ? 'default' : 'not set')) + ')</span>' + updTxt + '</td>';
  }
  return '<td data-testid="stv-scrap-rate-' + r.branch + '" style="padding:8px 12px;text-align:right;white-space:nowrap">'
    + '<span style="display:inline-flex;align-items:center;gap:3px;justify-content:flex-end">'
    + '<input data-testid="stv-scrap-rate-input-' + r.branch + '" type="number" min="0" step="0.01" value="' + (ov ? ov.rate_24k_aed_per_g : '') + '" placeholder="' + (globalRate ? Number(globalRate).toLocaleString() : 'default') + '" title="This store\u2019s own 24K AED/g. Blank/0 = use the default rate." style="width:66px;padding:4px 6px;border:1px solid #FDBA74;border-radius:6px;font-size:11px;text-align:right" />'
    + '<button onclick="_stvSaveStoreGoldRate(\'' + r.branch + '\')" data-testid="stv-scrap-rate-save-' + r.branch + '" style="padding:4px 8px;border:0;border-radius:6px;background:#B45309;color:#fff;font-size:10px;font-weight:700;cursor:pointer">Set</button>'
    + '</span>'
    + '<div style="font-size:9px;color:#64748B;margin-top:2px">eff ' + effTxt + ' \u00b7 ' + srcTxt + '</div>'
    + updTxt
    + '</td>';
}

// pt.212 — set ONE store's 24K rate override (blank/0 clears it → uses default).
async function _stvSaveStoreGoldRate(branch) {
  const el = document.querySelector('[data-testid="stv-scrap-rate-input-' + branch + '"]');
  if (!el) return;
  const raw = (el.value || '').trim();
  const rate = raw === '' ? 0 : (parseFloat(raw) || 0);
  const uid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/gold-rate?rate_24k_aed_per_g=' + encodeURIComponent(rate) + '&updated_by=' + encodeURIComponent(uid) + '&branch=' + encodeURIComponent(branch), { method: 'PUT' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    if (typeof _stvLoad === 'function') { await _stvLoad(); }
  } catch (e) {
    alert('Could not save ' + branch + ' gold rate: ' + e.message);
  }
}

// pt.213 — DD/MM/YYYY HH:MM from an ISO datetime string (rate change log).
function _stvFmtDateTime(iso) {
  if (!iso) return '';
  const d = String(iso).slice(0, 10).split('-');
  const t = String(iso).slice(11, 16);
  return d.length === 3 ? (d[2] + '/' + d[1] + '/' + d[0] + (t ? ' ' + t : '')) : String(iso);
}

// pt.213 — 24K rate change log modal (who changed which store's rate & when).
async function _stvShowRateLog() {
  let rows = [];
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/gold-rate/history?limit=100');
    if (r.ok) { const j = await r.json(); rows = j.history || []; }
  } catch (e) { /* non-blocking */ }
  const old = document.getElementById('stv-rate-log-dialog');
  if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'stv-rate-log-dialog';
  ov.setAttribute('data-testid', 'stv-rate-log-dialog');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:100000;display:flex;align-items:center;justify-content:center;padding:16px';
  const body = rows.length ? rows.map(function (h) {
    const scope = h.scope === 'branch' ? (h.branch || '') : 'Default (all stores)';
    const prev = h.prev_rate_24k_aed_per_g ? ('AED ' + Number(h.prev_rate_24k_aed_per_g).toLocaleString()) : '\u2014';
    const nw = h.rate_24k_aed_per_g ? ('AED ' + Number(h.rate_24k_aed_per_g).toLocaleString()) : 'cleared';
    return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:6px 10px;font-weight:700;color:#1A1A2E">' + scope + '</td><td style="padding:6px 10px;color:#64748B">' + prev + ' &rarr; <b style="color:#B45309">' + nw + '</b>/g</td><td style="padding:6px 10px;color:#64748B">' + _stvFmtDateTime(h.updated_at) + '</td><td style="padding:6px 10px;color:#64748B">' + (h.updated_by_name || h.updated_by || '') + '</td></tr>';
  }).join('') : '<tr><td colspan="4" style="padding:16px;text-align:center;color:#94A3B8">No rate changes logged yet.</td></tr>';
  ov.innerHTML = '<div style="background:#fff;border-radius:14px;max-width:640px;width:100%;max-height:80vh;overflow:auto;padding:20px;box-sizing:border-box">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0;font-size:16px;color:#1A1A2E"><i class="fa fa-clock-rotate-left" style="color:#B45309"></i> 24K rate change log</h3><button onclick="document.getElementById(\'stv-rate-log-dialog\').remove()" data-testid="stv-rate-log-close" style="border:0;background:#F1F5F9;border-radius:8px;padding:6px 12px;cursor:pointer;font-weight:600;color:#475569">Close</button></div>'
    + '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="stv-rate-log-table"><thead><tr style="background:#FFF7ED;color:#9A3412;text-align:left"><th style="padding:6px 10px">Scope</th><th style="padding:6px 10px">Change</th><th style="padding:6px 10px">When</th><th style="padding:6px 10px">By</th></tr></thead><tbody>' + body + '</tbody></table></div>';
  ov.addEventListener('click', function (e) { if (e.target === ov) ov.remove(); });
  document.body.appendChild(ov);
}

// pt.212 — set the shop 'rate of the day' (24K AED/g) used to value scrap fine gold.
async function _stvSaveGoldRate() {
  const el = document.getElementById('stv-gold-rate');
  if (!el) return;
  const rate = parseFloat(el.value || '0') || 0;
  const uid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/gold-rate?rate_24k_aed_per_g=' + encodeURIComponent(rate) + '&updated_by=' + encodeURIComponent(uid), { method: 'PUT' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    if (typeof _stvLoad === 'function') { await _stvLoad(); }
  } catch (e) {
    alert('Could not save the gold rate: ' + e.message);
  }
}

// pt.194 — Old / exchanged jewellery (product name has the word OLD) is pulled
// OUT of every Stock-Turn velocity view and shown HERE, inside the Scrap &
// Dust / Old-Gold panel, per store. Fed by scrap.old_jewellery from the backend.
function _stvOldJewelleryHtml(scrap) {
  const oj = (scrap && scrap.old_jewellery) || [];
  if (!oj.length) return '';
  const money = function (v) { return v ? ('AED ' + Math.round(v).toLocaleString()) : '—'; };
  const staleTotal = oj.reduce(function (s, o) { return s + (o.stale_count || 0); }, 0);
  const oldDays = (scrap && scrap.old_stock_days) || 90;
  let body = '';
  oj.forEach(function (o) {
    const items = (o.items || []).map(function (it) {
      const st = it.stale;
      const ageTxt = (it.age_days != null) ? ('held ' + it.age_days + 'd') : '—';
      const ageCell = st
        ? '<span style="color:#b91c1c;font-weight:800" title="First seen ' + (it.first_seen_display || '?') + '">' + ageTxt + ' ⚠</span>'
        : '<span style="color:#78716c" title="First seen ' + (it.first_seen_display || '?') + '">' + ageTxt + '</span>';
      return '<tr style="border-top:1px solid #FDE68A;' + (st ? 'background:#FEF2F2' : '') + '">'
        + '<td style="padding:6px 12px;color:#1A1A2E">' + it.product + '</td>'
        + '<td style="padding:6px 12px;color:#64748B;font-size:11px">' + (it.category || '') + '</td>'
        + '<td style="padding:6px 12px;text-align:right;color:#7C2D12;font-weight:700">' + _stvFmtWt(it.gross_wt) + '</td>'
        + '<td style="padding:6px 12px;text-align:right;color:#475569">' + (it.qty || 0) + ' pcs</td>'
        + '<td style="padding:6px 12px;text-align:right;color:#475569">' + money(it.value) + '</td>'
        + '<td style="padding:6px 12px;text-align:right">' + ageCell + '</td>'
        + '</tr>';
    }).join('');
    const bStale = o.stale_count ? (' <span style="color:#b91c1c;font-weight:800">· ' + o.stale_count + ' held >' + oldDays + 'd</span>') : '';
    const nudgeBtn = o.stale_count ? ('<button data-testid="stv-nudge-' + o.branch + '" onclick="_stvNudgeOldStock(\'' + String(o.branch).replace(/'/g, '') + '\')" style="background:#166534;color:#fff;border:none;padding:4px 11px;border-radius:6px;cursor:pointer;font-size:11px;font-weight:700"><i class="fab fa-whatsapp" style="margin-right:4px"></i>Nudge manager</button>') : '';
    body += '<tr data-testid="stv-old-branch-' + o.branch + '" style="background:#FEF9C3"><td colspan="6" style="padding:7px 12px;font-weight:800;color:#92400E"><div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap"><span>'
      + o.branch + ' <span style="font-weight:600;color:#B45309;font-size:11px">— as of ' + o.date_display + ' · ' + _stvFmtWt(o.total_gross_wt) + (o.total_value ? (' · ' + money(o.total_value)) : '') + '</span>' + bStale + '</span>' + nudgeBtn + '</div></td></tr>'
      + items;
  });
  const hdrBadge = staleTotal
    ? '<span data-testid="stv-old-stale-badge" style="margin-left:8px;background:#b91c1c;color:#fff;border-radius:10px;padding:1px 8px;font-size:11px;font-weight:800">' + staleTotal + ' held >' + oldDays + 'd — chase to melt/sell</span>'
    : '';
  return '<div data-testid="stv-old-jewellery" style="border-top:1px solid #FDE68A">'
    + '<div style="padding:9px 14px;font-size:12px;font-weight:800;color:#92400E;background:#FEF9C3;display:flex;align-items:center;gap:7px;flex-wrap:wrap"><i class="fas fa-clock-rotate-left"></i>Old / Exchanged Jewellery <span style="font-weight:600;color:#A16207;font-size:11px">— pulled out of Stock Turn (not sellable new stock); held per store</span>' + hdrBadge + '</div>'
    + '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;min-width:620px"><thead><tr style="background:#FEF9C3;color:#92400E;text-align:left">'
    + '<th style="padding:7px 12px">Old Item</th><th style="padding:7px 12px">Category</th><th style="padding:7px 12px;text-align:right">Gross Wt</th><th style="padding:7px 12px;text-align:right">Pieces</th><th style="padding:7px 12px;text-align:right">Stock Value</th><th style="padding:7px 12px;text-align:right">Age</th></tr></thead><tbody>'
    + body + '</tbody></table></div></div>';
}

// pt.196 — Data-Quality: source rows whose typed karat disagrees with the karat
// in the product NAME (e.g. a "22 KARAT NOSEPIN" tagged 14K). Lets the team fix
// the bad rows at source.
function _stvPurityAuditHtml(pa) {
  const rows = (pa && pa.mismatches) || [];
  if (!rows.length) return '';
  const erp = (pa && pa.erp_invoice_url) || '';
  const hasErp = erp && erp.indexOf('{invoice_no}') >= 0;
  const invLink = function (no) {
    if (!no) return '<span style="color:#94a3b8">—</span>';
    if (hasErp) {
      const url = erp.replace('{invoice_no}', encodeURIComponent(no));
      return '<a href="' + url + '" target="_blank" rel="noopener" data-testid="stv-erp-link" style="color:#1d4ed8;font-weight:700;text-decoration:underline">' + no + ' <i class="fas fa-arrow-up-right-from-square" style="font-size:9px"></i></a>';
    }
    return '<span style="font-weight:700;color:#0f172a">' + no + '</span>';
  };
  const body = rows.map(function (m, i) {
    const invs = (m.invoices || []);
    let det;
    if (m.source === 'sales' && invs.length) {
      det = '<table style="width:100%;border-collapse:collapse;font-size:11px"><thead><tr style="background:#FFF1F1;color:#991B1B;text-align:left"><th style="padding:4px 12px">Invoice</th><th style="padding:4px 12px">Date</th><th style="padding:4px 12px">Salesperson</th><th style="padding:4px 12px">Barcode</th></tr></thead><tbody>'
        + invs.map(function (v) {
          return '<tr style="border-top:1px solid #FEE2E2">'
            + '<td style="padding:4px 12px">' + invLink(v.invoice_no) + '</td>'
            + '<td style="padding:4px 12px;color:#475569">' + (v.date_display || '') + '</td>'
            + '<td style="padding:4px 12px;color:#475569">' + (v.sales_person || '—') + '</td>'
            + '<td style="padding:4px 12px;color:#94a3b8">' + (v.barcode || '—') + '</td>'
            + '</tr>';
        }).join('') + '</tbody></table>';
    } else if (invs.length) {
      det = '<div style="padding:6px 12px;color:#64748B;font-size:11px">Seen in stock snapshots on: ' + invs.map(function (v) { return v.date_display; }).filter(Boolean).join(', ') + '</div>';
    } else {
      det = '<div style="padding:6px 12px;color:#94a3b8;font-size:11px">No source rows captured.</div>';
    }
    return '<tr data-testid="stv-purity-row-' + i + '" onclick="_stvTogglePurity(' + i + ')" style="border-top:1px solid #FEE2E2;cursor:pointer">'
      + '<td style="padding:6px 12px;color:#1A1A2E"><i class="fas fa-caret-right" id="stv-pa-caret-' + i + '" style="margin-right:6px;color:#b91c1c"></i>' + m.product + '</td>'
      + '<td style="padding:6px 12px;color:#64748B;font-size:11px">' + m.branch + ' · ' + m.category + '</td>'
      + '<td style="padding:6px 12px;text-align:center;color:#166534;font-weight:800">' + m.name_karat + '</td>'
      + '<td style="padding:6px 12px;text-align:center;color:#b91c1c;font-weight:800">' + m.typed_purity + '</td>'
      + '<td style="padding:6px 12px;text-align:center;color:#64748B;font-size:11px">' + m.source + ' ×' + m.count + '</td>'
      + '<td style="padding:6px 12px;text-align:right;color:#64748B;font-size:11px">' + (m.last_display || '') + '</td>'
      + '</tr>'
      + '<tr id="stv-pa-det-' + i + '" data-testid="stv-purity-det-' + i + '" style="display:none"><td colspan="6" style="padding:0;background:#FFFAFA">' + det + '</td></tr>';
  }).join('');
  const hint = hasErp ? ' — tap a row, then click an invoice to open it in your ERP' : ' — tap a row to see the exact invoices to fix at source';
  return '<div data-testid="stv-purity-audit" style="margin-top:14px;border:1px solid #FCA5A5;border-radius:12px;overflow:hidden">'
    + '<div style="padding:9px 14px;font-size:12px;font-weight:800;color:#991B1B;background:#FEF2F2;display:flex;align-items:center;gap:7px;flex-wrap:wrap"><i class="fas fa-triangle-exclamation"></i>Data Quality — Purity mismatches <span data-testid="stv-purity-count" style="background:#b91c1c;color:#fff;border-radius:10px;padding:1px 8px;font-size:11px;font-weight:800">' + rows.length + '</span><span style="font-weight:600;color:#b45309;font-size:11px">— typed karat ≠ product name' + hint + '</span></div>'
    + '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;min-width:620px"><thead><tr style="background:#FEF2F2;color:#991B1B;text-align:left">'
    + '<th style="padding:7px 12px">Product</th><th style="padding:7px 12px">Branch · Category</th><th style="padding:7px 12px;text-align:center">Name Karat</th><th style="padding:7px 12px;text-align:center">Typed</th><th style="padding:7px 12px;text-align:center">Source</th><th style="padding:7px 12px;text-align:right">Last Seen</th></tr></thead><tbody>'
    + body + '</tbody></table></div></div>';
}

function _stvTogglePurity(i) {
  const el = document.getElementById('stv-pa-det-' + i);
  const c = document.getElementById('stv-pa-caret-' + i);
  if (!el) return;
  const show = el.style.display === 'none';
  el.style.display = show ? '' : 'none';
  if (c) c.className = 'fas fa-caret-' + (show ? 'down' : 'right') + '';
  if (c) c.style.color = '#b91c1c';
}

async function _stvNudgeOldStock(branch) {
  if (!confirm('Send ' + branch + '\u2019s overdue old-stock list to its store manager on WhatsApp?')) return;
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/old-stock-nudge', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: _stEid(), branch: branch }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Could not send nudge.'); return; }
    if (j.suppressed) alert('Preview mode: WhatsApp is suppressed here.\nOn the live app this would message ' + (j.recipient_name || 'the manager') + ' (' + (j.recipient_phone_masked || '') + ') with ' + j.count + ' old item(s).');
    else if (j.sent) alert('Sent to ' + (j.recipient_name || 'manager') + ' (' + (j.recipient_phone_masked || '') + ') — ' + j.count + ' old item(s) to chase.');
    else alert('Nudge not sent: ' + (j.error || 'unknown error'));
  } catch (e) { alert('Error: ' + e.message); }
}

// pt.167 — Old-Gold Trend Alert: badge a store whose pile grew (or shrank) vs
// ~a week earlier, from the backend week-over-week fields on each latest entry.
function _stvScrapTrendBadge(r) {
  if (r && r.growing) {
    const d = (r.wow_delta != null) ? (' +' + _stvFmtWt(r.wow_delta)) : '';
    return '<div data-testid="stv-scrap-growing-' + r.branch + '" title="Old-gold pile grew vs ' + (r.prev_display || 'last week') + ' — push for melting" style="display:inline-flex;align-items:center;gap:3px;margin-top:3px;font-size:10px;font-weight:800;color:#B91C1C;background:#FEF2F2;border:1px solid #FCA5A5;border-radius:999px;padding:1px 7px"><i class="fas fa-arrow-trend-up"></i>building up' + d + '</div>';
  }
  if (r && r.shrinking) {
    return '<div data-testid="stv-scrap-melting-' + r.branch + '" title="Old-gold pile shrank vs ' + (r.prev_display || 'last week') + ' — good, being melted" style="display:inline-flex;align-items:center;gap:3px;margin-top:3px;font-size:10px;font-weight:800;color:#047857;background:#ECFDF5;border:1px solid #6EE7B7;border-radius:999px;padding:1px 7px"><i class="fas fa-arrow-trend-down"></i>melting</div>';
  }
  return '';
}

// pt.167 — Old-Gold WhatsApp: a click-to-send button per store. Opens wa.me
// pre-filled with the store's latest scrap holding so a manager taps Send.
// No integration — the number is resolved from the branch Manager/Director.
function _stvScrapWa(branch) {
  const list = (_stv_scrap_wa && _stv_scrap_wa.stores) || [];
  const wa = list.find(function (s) { return s.branch === branch; });
  if (!wa) return '<span style="color:#CBD5E1;font-size:11px">—</span>';
  const num = wa.wa_number || '';
  const url = 'https://wa.me/' + num + '?text=' + encodeURIComponent(wa.message || '');
  const WA_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" style="flex:none"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.71.306 1.263.489 1.694.625.712.227 1.36.195 1.872.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>';
  const tip = wa.has_phone ? ((wa.contact_role || 'Contact') + ': ' + (wa.contact_name || '') + ' · ' + (wa.phone || '')) : 'No number on file — WhatsApp opens so you can pick the contact';
  return '<a href="' + url + '" target="_blank" rel="noopener" data-testid="stv-scrap-wa-' + branch + '" title="' + tip.replace(/"/g, '&quot;') + '" style="display:inline-flex;align-items:center;gap:5px;padding:5px 12px;border-radius:999px;background:#25D366;color:#fff;font-size:11px;font-weight:800;text-decoration:none;white-space:nowrap">' + WA_SVG + 'Send</a>'
    + (wa.has_phone ? '' : '<div style="font-size:9px;color:#B45309;margin-top:2px" data-testid="stv-scrap-wa-nonum-' + branch + '">no number on file</div>');
}

// pt.167 — Send All: walk through every store with old gold. WhatsApp opens one
// chat at a time, so this modal lists each store's Send link (turns ✓ on tap) +
// a "Copy all messages" fallback for a broadcast list.
function _stvScrapSendAll() {
  const list = (_stv_scrap_wa && _stv_scrap_wa.stores) || [];
  const old = document.getElementById('stv-sendall-modal'); if (old) old.remove();
  if (!list.length) { if (typeof showToast === 'function') showToast('No stores with old gold right now.'); return; }
  const items = list.map(function (s) {
    const num = s.wa_number || '';
    const url = 'https://wa.me/' + num + '?text=' + encodeURIComponent(s.message || '');
    const sub = _stvFmtWt(s.gross_wt) + ' · ' + s.qty + ' pcs · ' + (s.has_phone ? ('+' + num + (s.contact_role ? (' (' + s.contact_role + ')') : '')) : 'no number — WhatsApp opens to pick a contact');
    const grow = s.growing ? '<span style="margin-left:6px;font-size:10px;font-weight:800;color:#B91C1C;background:#FEF2F2;border:1px solid #FCA5A5;border-radius:999px;padding:1px 6px">building up</span>' : '';
    return '<div style="display:flex;align-items:center;gap:10px;padding:10px 0;border-top:1px solid #F1F5F9">'
      + '<div style="flex:1"><div style="font-weight:800;color:#1A1A2E">' + s.branch + grow + '</div><div style="font-size:11px;color:#64748B">' + sub + '</div></div>'
      + '<a href="' + url + '" target="_blank" rel="noopener" data-testid="stv-sendall-item-' + s.branch + '" onclick="this.style.background=\'#0E9F6E\';this.innerHTML=\'&#10003; Sent\';" style="display:inline-flex;align-items:center;gap:5px;padding:6px 14px;border-radius:999px;background:#25D366;color:#fff;font-size:12px;font-weight:800;text-decoration:none;white-space:nowrap">Send</a>'
      + '</div>';
  }).join('');
  const html = '<div id="stv-sendall-modal" data-testid="stv-sendall-modal" style="position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:99999;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)_stvScrapSendAllClose()">'
    + '<div style="background:#fff;border-radius:14px;max-width:560px;width:100%;max-height:82vh;overflow:auto;box-shadow:0 20px 60px rgba(0,0,0,.3)">'
    + '<div style="padding:16px 18px;border-bottom:1px solid #F1F5F9;display:flex;align-items:center;justify-content:space-between"><div style="font-size:15px;font-weight:800;color:#9A3412"><i class="fas fa-recycle" style="margin-right:7px"></i>Send Old-Gold to all ' + list.length + ' store' + (list.length === 1 ? '' : 's') + '</div><button onclick="_stvScrapSendAllClose()" data-testid="stv-sendall-close" style="border:0;background:#F1F5F9;border-radius:8px;width:30px;height:30px;cursor:pointer;font-size:18px;color:#64748B">×</button></div>'
    + '<div style="padding:8px 18px 4px;font-size:12px;color:#64748B">WhatsApp opens one chat at a time — tap <b>Send</b> for each store (each turns ✓ once opened). <a onclick="_stvScrapCopyAll()" data-testid="stv-sendall-copy" style="color:#4338CA;cursor:pointer;font-weight:700">Copy all messages</a></div>'
    + '<div style="padding:4px 18px 18px">' + items + '</div>'
    + '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}
function _stvScrapSendAllClose() { const m = document.getElementById('stv-sendall-modal'); if (m) m.remove(); }function _stvScrapCopyAll() {
  const list = (_stv_scrap_wa && _stv_scrap_wa.stores) || [];
  const txt = list.map(function (s) { return s.message; }).join('\n\n----------\n\n');
  try { if (navigator.clipboard) navigator.clipboard.writeText(txt); } catch (e) { }
  if (typeof showToast === 'function') showToast('All ' + list.length + ' messages copied.');
}
// pt.184 — one-tap "clear old-gold for this store" (admin). Removes the store's
// tracked Scrap/Dust holding; it returns only when a new gold file with scrap
// is uploaded. POST (Safety-Mode friendly).
async function _stvScrapClear(branch) {
  if (!window.confirm('Clear all old-gold (Scrap & Dust) for ' + branch + '?\n\nThis removes its tracked scrap holding. It will reappear only when a new gold file containing scrap is uploaded.')) return;
  try {
    const p = new URLSearchParams({ employee_id: _stEid(), branch: branch });
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/scrap/clear?' + p.toString(), { method: 'POST' });
    const j = await res.json().catch(function () { return {}; });
    if (!res.ok || !j.success) { if (typeof showToast === 'function') showToast(j.detail || 'Could not clear old-gold.'); return; }
    _stvLoad();
    _stvScrapShowUndo(branch, j.removed || [], j.deleted || 0);
  } catch (e) { if (typeof showToast === 'function') showToast('Could not clear old-gold.'); }
}
// pt.185 — Undo snackbar: a store's cleared old-gold can be restored in one tap
// (auto-dismisses after 9s). Re-inserts the exact docs the clear call returned.
function _stvScrapShowUndo(branch, removed, deleted) {
  const old = document.getElementById('stv-undo-bar'); if (old) old.remove();
  const n = deleted || (removed || []).length;
  const bar = document.createElement('div');
  bar.id = 'stv-undo-bar';
  bar.setAttribute('data-testid', 'stv-scrap-undo');
  bar.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:100000;background:#1A1A2E;color:#fff;border-radius:10px;padding:11px 14px;display:flex;align-items:center;gap:12px;box-shadow:0 12px 34px rgba(0,0,0,.32);font-size:13px;max-width:92vw';
  bar.innerHTML = '<span><i class="fas fa-recycle" style="margin-right:8px;color:#FDBA74"></i>Cleared old-gold for <b>' + branch + '</b> (' + n + ' record' + (n === 1 ? '' : 's') + ').</span>'
    + '<button data-testid="stv-scrap-undo-btn" style="background:#FDBA74;color:#7C2D12;border:0;border-radius:7px;padding:7px 14px;font-weight:800;cursor:pointer"><i class="fas fa-rotate-left" style="margin-right:5px"></i>Undo</button>'
    + '<button data-testid="stv-scrap-undo-dismiss" title="Dismiss" style="background:transparent;border:0;color:#94A3B8;cursor:pointer;font-size:18px;line-height:1">&times;</button>';
  document.body.appendChild(bar);
  const close = function () { clearTimeout(tm); const el = document.getElementById('stv-undo-bar'); if (el) el.remove(); };
  const tm = setTimeout(close, 9000);
  bar.querySelector('[data-testid="stv-scrap-undo-btn"]').onclick = function () { close(); _stvScrapUndo(branch, removed); };
  bar.querySelector('[data-testid="stv-scrap-undo-dismiss"]').onclick = close;
}
// pt.186 — Bulk "Clear all old-gold": clear every store's tracked scrap in one
// action, with ONE combined Undo (restores them all).
async function _stvScrapClearAll() {
  const latest = (_stv_scrap && _stv_scrap.latest) || [];
  const names = latest.map(function (r) { return r.branch; });
  if (!names.length) { if (typeof showToast === 'function') showToast('No old-gold to clear right now.'); return; }
  if (!window.confirm('Clear old-gold (Scrap & Dust) for ALL ' + names.length + ' store' + (names.length === 1 ? '' : 's') + '?\n\n' + names.join(', ') + '\n\nYou can Undo this in one tap right after.')) return;
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/scrap/clear-all?employee_id=' + encodeURIComponent(_stEid()), { method: 'POST' });
    const j = await res.json().catch(function () { return {}; });
    if (!res.ok || !j.success) { if (typeof showToast === 'function') showToast(j.detail || 'Could not clear old-gold.'); return; }
    _stvLoad();
    _stvScrapShowUndo('all stores', j.removed || [], j.deleted || 0);
  } catch (e) { if (typeof showToast === 'function') showToast('Could not clear old-gold.'); }
}
async function _stvScrapUndo(branch, removed) {
  if (!removed || !removed.length) { if (typeof showToast === 'function') showToast('Nothing to restore for ' + branch + '.'); _stvLoad(); return; }
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/scrap/restore?employee_id=' + encodeURIComponent(_stEid()), {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ docs: removed }),
    });
    const j = await res.json().catch(function () { return {}; });
    if (!res.ok || !j.success) { if (typeof showToast === 'function') showToast(j.detail || 'Could not undo.'); return; }
    if (typeof showToast === 'function') showToast('Restored old-gold for ' + branch + ' (' + (j.restored || 0) + ' record' + (j.restored === 1 ? '' : 's') + ').');
    _stvLoad();
  } catch (e) { if (typeof showToast === 'function') showToast('Could not undo.'); }
}

// pt.167 — per-branch WhatsApp numbers (admin). Overrides the auto Manager/
// Director number so the Send button never falls back to "pick a contact".
async function _stvScrapNumbers() {
  const old = document.getElementById('stv-numbers-modal'); if (old) old.remove();
  let branches = []; let saved = {};
  try {
    const [br, st] = await Promise.all([fetch(API + '/branches'), fetch(API + '/sales-dashboard/stock-turn/settings')]);
    const bl = br.ok ? await br.json() : [];
    branches = (Array.isArray(bl) ? bl : []).map(function (b) { return b.branch_id || b.name; }).filter(Boolean).sort();
    const stt = st.ok ? await st.json() : {};
    saved = (stt && stt.branch_whatsapp) || {};
  } catch (e) { }
  const rows = branches.map(function (b) {
    const v = (saved[b] || '').replace(/"/g, '&quot;');
    return '<div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-top:1px solid #F1F5F9"><div style="width:150px;font-weight:800;color:#1A1A2E">' + b + '</div>'
      + '<input data-testid="stv-num-input-' + b + '" id="stv-num-' + b + '" value="' + v + '" placeholder="+9715XXXXXXXX" inputmode="tel" style="flex:1;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px"></div>';
  }).join('');
  const html = '<div id="stv-numbers-modal" data-testid="stv-numbers-modal" style="position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:99999;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)_stvScrapNumbersClose()">'
    + '<div style="background:#fff;border-radius:14px;max-width:520px;width:100%;max-height:82vh;overflow:auto;box-shadow:0 20px 60px rgba(0,0,0,.3)">'
    + '<div style="padding:16px 18px;border-bottom:1px solid #F1F5F9;display:flex;align-items:center;justify-content:space-between"><div style="font-size:15px;font-weight:800;color:#1A1A2E">Store WhatsApp Numbers</div><button onclick="_stvScrapNumbersClose()" data-testid="stv-numbers-close" style="border:0;background:#F1F5F9;border-radius:8px;width:30px;height:30px;cursor:pointer;font-size:18px;color:#64748B">×</button></div>'
    + '<div style="padding:8px 18px;font-size:12px;color:#64748B">Set the WhatsApp number each store gets its Old-Gold alert on. Leave blank to use the branch Manager\'s number.</div>'
    + '<div style="padding:4px 18px">' + (rows || '<div style="padding:12px;color:#94A3B8">No branches found.</div>') + '</div>'
    + '<div style="padding:14px 18px;border-top:1px solid #F1F5F9;display:flex;justify-content:flex-end;gap:8px"><button onclick="_stvScrapNumbersClose()" style="padding:8px 16px;border:1px solid #E5E7EB;border-radius:8px;background:#fff;color:#475569;font-weight:700;cursor:pointer">Cancel</button><button onclick="_stvScrapNumbersSave()" data-testid="stv-numbers-save" style="padding:8px 18px;border:0;border-radius:8px;background:#25D366;color:#fff;font-weight:800;cursor:pointer">Save Numbers</button></div>'
    + '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  _stvScrapNumbers._branches = branches;
}
function _stvScrapNumbersClose() { const m = document.getElementById('stv-numbers-modal'); if (m) m.remove(); }
async function _stvScrapNumbersSave() {
  const branches = _stvScrapNumbers._branches || [];
  const payload = { branch_whatsapp: {} };
  branches.forEach(function (b) { const el = document.getElementById('stv-num-' + b); if (el) payload.branch_whatsapp[b] = el.value.trim(); });
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/settings/whatsapp?employee_id=' + encodeURIComponent(_stEid()), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    if (!r.ok) { const e = await r.json().catch(function () { return {}; }); throw new Error(e.detail || ('HTTP ' + r.status)); }
    _stvScrapNumbersClose();
    if (typeof showToast === 'function') showToast('WhatsApp numbers saved.');
    try {
      const wp = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to });
      const wres = await fetch(API + '/sales-dashboard/stock-turn/scrap/whatsapp?' + wp.toString());
      _stv_scrap_wa = wres.ok ? await wres.json() : _stv_scrap_wa;
    } catch (e) { }
    _stvRender();
  } catch (e) { if (typeof showToast === 'function') showToast('Save failed: ' + e.message); else alert('Save failed: ' + e.message); }
}

// pt.159 — Scrap Trend: per-branch bar chart of scrap/dust closing gross weight
// over time, so melting build-up is visible at a glance. Pure inline SVG.
function _stvScrapTrendHtml(scrap) {
  const snaps = (scrap && scrap.snapshots) || [];
  if (snaps.length < 2) return '';
  const byBranch = {};
  snaps.forEach(function (s) { (byBranch[s.branch] = byBranch[s.branch] || []).push(s); });
  let out = '';
  Object.keys(byBranch).sort().forEach(function (br) {
    const series = byBranch[br].slice().sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    if (series.length < 2) return;
    const max = Math.max.apply(null, series.map(function (s) { return s.gross_wt || 0; })) || 1;
    const W = 640, H = 90, pad = 6, n = series.length;
    const bw = Math.max(3, Math.min(26, (W - pad * 2) / n - 3));
    const step = (W - pad * 2) / n;
    let bars = '';
    series.forEach(function (s, i) {
      const h = Math.max(1, Math.round(((s.gross_wt || 0) / max) * (H - 22)));
      const x = pad + i * step + (step - bw) / 2;
      const y = H - 16 - h;
      const last = i === n - 1;
      bars += '<rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + bw.toFixed(1) + '" height="' + h + '" rx="2" fill="' + (last ? '#EA580C' : '#FDBA74') + '"><title>' + s.date_display + ' · ' + _stvFmtWt(s.gross_wt) + ' · ' + s.qty + ' pcs</title></rect>';
      if (n <= 16 || i % Math.ceil(n / 16) === 0 || last) {
        const lbl = (s.date_display || '').slice(0, 5);  // dd/mm
        bars += '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (H - 4) + '" font-size="8" fill="#9CA3AF" text-anchor="middle">' + lbl + '</text>';
      }
    });
    out += '<div data-testid="stv-scrap-trend-' + br + '" style="padding:8px 14px;border-top:1px dashed #FFEDD5">'
      + '<div style="font-size:11px;font-weight:800;color:#9A3412;margin-bottom:2px">' + br + ' <span style="font-weight:600;color:#C2703E">· scrap gross wt trend (' + series.length + ' days · peak ' + _stvFmtWt(max) + ')</span></div>'
      + '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" style="width:100%;height:' + H + 'px;display:block">' + bars + '</svg></div>';
  });
  if (!out) return '';
  return '<div style="background:#FFFBF5">' + out + '</div>';
}
// pt.160.1 — download the Scrap/Dust old-gold review (summary + history + chart).
function _stvScrapExport(fmt) {
  const p = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to, format: fmt || 'xlsx' });
  window.open(API + '/sales-dashboard/stock-turn/daily-stock/scrap/export?' + p.toString(), '_blank');
}


async function _stvDeleteSnap(branch, date) {
  if (!confirm('Delete the ' + branch + ' stock snapshot for ' + _stDisplay(date) + '?')) return;
  try {
    const p = new URLSearchParams({ employee_id: _stEid(), branch: branch, date: date });
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock?' + p.toString(), { method: 'DELETE' });
    if (!res.ok) { const e = await res.json(); throw new Error(e.detail || res.status); }
    if (_st_valueMode) { await _stvLoad(); } else { await _stLoad(); }
  } catch (e) { alert('Delete failed: ' + e.message); }
}
// pt.172 — bulk delete every upload matching the current "Find a day" filter.
// No filter = full wipe (guarded by typing DELETE). Admin/named-deleter only.
async function _stvBulkDelete(scope) {
  const snaps = scope === 'val' ? _stv_snaps : _st_uploads;
  const flt = _stUploadsFilter[scope] || { branch: '', date: '' };
  const hasFilter = !!(flt.branch || flt.date);
  const target = (snaps || []).filter(function (s) { return (!flt.branch || s.branch === flt.branch) && (!flt.date || s.date === flt.date); });
  if (!target.length) { alert('Nothing to delete for this filter.'); return; }
  const fileCount = target.reduce(function (n, s) { return n + (s.file_count || (s.files ? s.files.length : 1)); }, 0);
  const dayCount = target.length;
  let scopeDesc;
  if (flt.branch && flt.date) scopeDesc = flt.branch + ' on ' + ((target[0] && target[0].date_display) || flt.date);
  else if (flt.branch) scopeDesc = 'ALL dates for ' + flt.branch;
  else if (flt.date) scopeDesc = 'ALL branches on ' + ((target[0] && target[0].date_display) || flt.date);
  else scopeDesc = 'the ENTIRE upload history (all branches, all dates)';
  const msg = 'This will permanently delete ' + fileCount + ' file' + (fileCount === 1 ? '' : 's') + ' across ' + dayCount + ' day-entr' + (dayCount === 1 ? 'y' : 'ies') + ' — ' + scopeDesc + '.\n\nThis changes Average Stock & Stock Turn and cannot be undone.';
  if (!hasFilter) {
    const typed = prompt(msg + '\n\nTo confirm a FULL wipe, type DELETE (in capitals):');
    if (typed !== 'DELETE') { if (typed !== null) alert('Cancelled — you did not type DELETE.'); return; }
  } else {
    if (!confirm(msg + '\n\nProceed?')) return;
  }
  try {
    const p = new URLSearchParams({ employee_id: _stEid() });
    if (flt.branch) p.set('branch', flt.branch);
    if (flt.date) p.set('date', flt.date);
    if (!hasFilter) p.set('confirm_all', 'true');
    const res = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/bulk?' + p.toString(), { method: 'DELETE' });
    if (!res.ok) { const e = await res.json().catch(function () { return {}; }); throw new Error(e.detail || res.status); }
    const j = await res.json();
    const de = j.day_entries || 0;
    alert('Deleted ' + (j.files || 0) + ' file' + ((j.files || 0) === 1 ? '' : 's') + ' across ' + de + ' day-entr' + (de === 1 ? 'y' : 'ies') + '.');
    _stUploadsFilter[scope] = { branch: '', date: '' };
    if (_st_valueMode) { await _stvLoad(); } else { await _stLoad(); }
  } catch (e) { alert('Bulk delete failed: ' + e.message); }
}

// pt.126.16 — shared "Upload History" panel: how many files, which branch, which
// date, and whether each was a Gold or Diamond file. Rendered in BOTH the
// standard and Value Turn views.
function _stTypeBadge(t) {
  const isGold = /gold/i.test(t);
  const bg = isGold ? '#FEF3C7' : '#EDE9FE', fg = isGold ? '#92400E' : '#5B21B6', bd = isGold ? '#FDE68A' : '#DDD6FE';
  return '<span style="display:inline-block;font-size:10px;font-weight:800;padding:1px 7px;border-radius:999px;background:' + bg + ';color:' + fg + ';border:1px solid ' + bd + ';margin:1px 3px 1px 0">' + t + '</span>';
}
function _stUploadsPanelHtml(snaps, totalFiles, scope, canDelete) {
  snaps = snaps || [];
  scope = scope || 'std';
  canDelete = canDelete === true;
  const days = snaps.length;
  const files = totalFiles != null ? totalFiles : snaps.reduce((n, s) => n + (s.file_count || (s.files ? s.files.length : 1)), 0);
  if (!days) {
    return '<div style="background:#fff;border:1px dashed #E5E7EB;border-radius:10px;padding:14px;margin-bottom:14px;color:#94A3B8;font-size:12px" data-testid="st-uploads-empty-' + scope + '"><i class="fas fa-inbox" style="margin-right:6px"></i>No daily stock files uploaded for this period yet. Use <b>Upload</b> in the Value Turn view to add a Gold or Diamond current-stock file (branch &amp; date).</div>';
  }
  const isOpen = !!_stUploadsOpen[scope];
  const showAll = !!_stUploadsShowAll[scope];
  const flt = _stUploadsFilter[scope] || { branch: '', date: '' };
  const hasFilter = !!(flt.branch || flt.date);
  const matches = snaps.filter(s => (!flt.branch || s.branch === flt.branch) && (!flt.date || s.date === flt.date));
  const shown = hasFilter ? matches : (showAll ? snaps : snaps.slice(0, _ST_UPLOADS_LIMIT));
  const countBadge = '<span data-testid="st-uploads-count-' + scope + '" style="font-size:11px;font-weight:700;color:#64748B;background:#F1F5F9;border-radius:999px;padding:3px 10px">' + files + ' file' + (files === 1 ? '' : 's') + ' · ' + days + ' day' + (days === 1 ? '' : 's') + '</span>';
  let h = '<details id="st-uploads-wrap-' + scope + '"' + (isOpen ? ' open' : '') + ' ontoggle="if(typeof _stUploadsOpen!==\'undefined\')_stUploadsOpen[\'' + scope + '\']=this.open" data-testid="st-uploads-panel-' + scope + '" style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;margin-bottom:14px">';
  h += '<summary data-testid="st-uploads-toggle-' + scope + '" style="padding:10px 14px;font-size:13px;font-weight:800;color:#1A1A2E;cursor:pointer;list-style:none;display:flex;align-items:center;justify-content:space-between;gap:10px">'
    + '<span><i class="fas fa-chevron-' + (isOpen ? 'down' : 'right') + '" style="margin-right:9px;color:#C04365;font-size:11px;transition:transform .15s"></i><i class="fas fa-file-arrow-up" style="margin-right:7px;color:#C04365"></i>Upload History <span style="font-weight:600;color:#94A3B8;font-size:11px">— tap to ' + (isOpen ? 'hide' : 'view') + ' each day\'s files</span></span>'
    + countBadge + '</summary>';
  // pt.167 — quick find bar (branch + date).
  const branches = Array.from(new Set(snaps.map(s => s.branch))).sort();
  const dateMap = {}; snaps.forEach(s => { dateMap[s.date] = s.date_display; });
  const dates = Object.keys(dateMap).sort().reverse();
  const brOpts = '<option value="">All branches</option>' + branches.map(b => '<option value="' + b + '"' + (flt.branch === b ? ' selected' : '') + '>' + b + '</option>').join('');
  const dtOpts = '<option value="">All dates</option>' + dates.map(d => '<option value="' + d + '"' + (flt.date === d ? ' selected' : '') + '>' + (dateMap[d] || d) + '</option>').join('');
  const selStyle = 'padding:6px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px;background:#fff;color:#334155;cursor:pointer';
  h += '<div style="padding:8px 14px;border-top:1px solid #F1F5F9;display:flex;gap:8px;flex-wrap:wrap;align-items:center;background:#FAFBFF">'
    + '<span style="font-size:11px;font-weight:800;color:#64748B"><i class="fas fa-magnifying-glass" style="margin-right:5px;color:#C04365"></i>Find a day:</span>'
    + '<select data-testid="st-uploads-branch-' + scope + '" onchange="_stUploadsSetFilter(\'' + scope + '\',\'branch\',this.value)" style="' + selStyle + '">' + brOpts + '</select>'
    + '<select data-testid="st-uploads-date-' + scope + '" onchange="_stUploadsSetFilter(\'' + scope + '\',\'date\',this.value)" style="' + selStyle + '">' + dtOpts + '</select>'
    + (hasFilter ? '<button onclick="_stUploadsClearFilter(\'' + scope + '\')" data-testid="st-uploads-clear-' + scope + '" style="padding:6px 12px;border:1px solid #FCA5A5;border-radius:999px;background:#FEF2F2;color:#DC2626;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-xmark" style="margin-right:4px"></i>Clear</button>'
      + '<span data-testid="st-uploads-match-' + scope + '" style="font-size:11px;font-weight:700;color:#4338CA">' + matches.length + ' of ' + days + ' day' + (days === 1 ? '' : 's') + '</span>' : '')
    + (canDelete ? '<button onclick="_stvBulkDelete(\'' + scope + '\')" data-testid="st-uploads-bulkdel-' + scope + '" title="Delete every upload matching the current filter (no filter = full wipe)" style="margin-left:auto;padding:6px 12px;border:1px solid #DC2626;border-radius:999px;background:#DC2626;color:#fff;font-size:11px;font-weight:800;cursor:pointer"><i class="fas fa-trash-can" style="margin-right:5px"></i>' + (hasFilter ? ('Delete these ' + matches.length) : ('Delete all ' + days)) + '</button>' : '')
    + '</div>';
  h += '<div style="overflow-x:auto;border-top:1px solid #F1F5F9"><table style="width:100%;border-collapse:collapse;font-size:12px;min-width:760px"><thead><tr style="background:#F8FAFC;color:#475569;text-align:left">'
    + '<th style="padding:8px 12px">Branch</th><th style="padding:8px 12px">Date</th><th style="padding:8px 12px">Type</th><th style="padding:8px 12px">File(s)</th><th style="padding:8px 12px;text-align:right">Total Value</th><th style="padding:8px 12px;text-align:right">Total Gross Wt</th>' + (canDelete ? '<th style="padding:8px 12px"></th>' : '') + '</tr></thead><tbody>';
  if (!shown.length) {
    h += '<tr><td colspan="' + (canDelete ? 7 : 6) + '" style="padding:16px;text-align:center;color:#94A3B8" data-testid="st-uploads-noresult-' + scope + '">No uploads match this branch/date. <a onclick="_stUploadsClearFilter(\'' + scope + '\')" style="color:#4338CA;cursor:pointer;font-weight:700">Clear filter</a></td></tr>';
  }
  shown.forEach(s => {
    const typeBadges = (s.types && s.types.length)
      ? (s.type_label || '').split(' + ').map(_stTypeBadge).join('')
      : (s.categories || []).map(c => c.code).join(', ');
    const fileList = (s.files && s.files.length)
      ? s.files.map(f => '<div style="margin:3px 0"><span style="color:#334155">' + (f.name || '(unnamed)') + '</span> ' + _stTypeBadge(f.type || '') + '<div style="font-size:10px;color:#94A3B8;margin-top:1px" data-testid="st-upload-by-' + scope + '-' + s.branch + '-' + s.date + '"><i class="fas fa-user" style="margin-right:3px"></i>' + (f.uploaded_by_name || '—') + (f.uploaded_at_display ? ' · ' + f.uploaded_at_display : '') + '</div></div>').join('')
      : '<span style="color:#94A3B8">' + (s.source_file || '—') + '</span>';
    h += '<tr style="border-top:1px solid #F1F5F9" data-testid="st-upload-row-' + scope + '-' + s.branch + '-' + s.date + '">'
      + '<td style="padding:8px 12px;font-weight:700;color:#1A1A2E">' + s.branch + '</td>'
      + '<td style="padding:8px 12px">' + s.date_display + '</td>'
      + '<td style="padding:8px 12px" data-testid="st-upload-type-' + scope + '-' + s.branch + '-' + s.date + '">' + typeBadges + '</td>'
      + '<td style="padding:8px 12px;color:#64748B">' + fileList + '</td>'
      + '<td style="padding:8px 12px;text-align:right">AED ' + _stvFmtVal(s.total_value) + '</td>'
      + '<td style="padding:8px 12px;text-align:right">' + _stvFmtWt(s.total_gross_wt) + '</td>'
      + (canDelete ? '<td style="padding:8px 12px;text-align:right"><button onclick="_stvDeleteSnap(\'' + s.branch + '\',\'' + s.date + '\')" data-testid="stv-del-' + scope + '-' + s.branch + '-' + s.date + '" style="padding:4px 10px;border:1px solid #FCA5A5;border-radius:6px;background:#FEF2F2;color:#DC2626;font-size:11px;font-weight:700;cursor:pointer">Delete</button></td>' : '')
      + '</tr>';
  });
  h += '</tbody></table></div>';
  if (!hasFilter && days > _ST_UPLOADS_LIMIT) {
    if (!showAll) {
      h += '<div style="padding:10px 14px;border-top:1px solid #F1F5F9;text-align:center"><button onclick="_stUploadsToggleAll(\'' + scope + '\')" data-testid="st-uploads-showall-' + scope + '" style="padding:7px 16px;border:1px solid #C7D2FE;border-radius:999px;background:#EEF2FF;color:#4338CA;font-size:12px;font-weight:700;cursor:pointer">Show all ' + days + ' days <i class="fas fa-chevron-down" style="margin-left:4px"></i></button> <span style="font-size:11px;color:#94A3B8">showing latest ' + _ST_UPLOADS_LIMIT + '</span></div>';
    } else {
      h += '<div style="padding:10px 14px;border-top:1px solid #F1F5F9;text-align:center"><button onclick="_stUploadsToggleAll(\'' + scope + '\')" data-testid="st-uploads-showless-' + scope + '" style="padding:7px 16px;border:1px solid #E5E7EB;border-radius:999px;background:#F8FAFC;color:#475569;font-size:12px;font-weight:700;cursor:pointer">Show less <i class="fas fa-chevron-up" style="margin-left:4px"></i></button></div>';
    }
  }
  h += '</details>';
  return h;
}
// pt.166/167 — re-render the panel in place (keeps <details> open state + filter).
function _stUploadsRerender(scope) {
  const wrap = document.getElementById('st-uploads-wrap-' + scope);
  if (!wrap) return;
  const snaps = scope === 'val' ? _stv_snaps : _st_uploads;
  const total = scope === 'val' ? _stv_snaps_total_files : _st_uploads_total_files;
  wrap.outerHTML = _stUploadsPanelHtml(snaps, total, scope, _st_can_delete);
}
// pt.166 — expand/collapse the full upload-history list (in place).
function _stUploadsToggleAll(scope) {
  _stUploadsShowAll[scope] = !_stUploadsShowAll[scope];
  _stUploadsOpen[scope] = true;
  _stUploadsRerender(scope);
}
// pt.167 — quick find within Upload History (branch + date).
function _stUploadsSetFilter(scope, key, val) {
  if (!_stUploadsFilter[scope]) _stUploadsFilter[scope] = { branch: '', date: '' };
  _stUploadsFilter[scope][key] = val;
  _stUploadsOpen[scope] = true;
  _stUploadsRerender(scope);
}
function _stUploadsClearFilter(scope) {
  _stUploadsFilter[scope] = { branch: '', date: '' };
  _stUploadsOpen[scope] = true;
  _stUploadsRerender(scope);
}

// pt.128 — Audit Trail: a chronological change log (uploads + deletes) so
// finance can trace who uploaded and who deleted each stock file. Collapsible
// (native <details>) so it stays out of the way until opened.
function _stAuditPanelHtml(events, counts, scope) {
  events = events || [];
  counts = counts || {};
  scope = scope || 'std';
  if (!events.length) return '';
  const rows = events.map(e => {
    const isDel = e.action === 'delete';
    const c = isDel
      ? { bg: '#FEE2E2', fg: '#B91C1C', ic: 'trash-can', label: 'Deleted' }
      : { bg: '#DCFCE7', fg: '#15803D', ic: 'file-arrow-up', label: 'Uploaded' };
    const files = (e.files || []).join(', ');
    return '<tr style="border-top:1px solid #F1F5F9" data-testid="st-audit-row-' + scope + '-' + e.action + '-' + e.branch + '-' + e.date + '">'
      + '<td style="padding:7px 12px"><span style="display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:800;border-radius:999px;padding:2px 9px;background:' + c.bg + ';color:' + c.fg + '"><i class="fas fa-' + c.ic + '"></i>' + c.label + '</span></td>'
      + '<td style="padding:7px 12px;font-weight:700;color:#1A1A2E">' + e.branch + '</td>'
      + '<td style="padding:7px 12px">' + (e.date_display || '') + '</td>'
      + '<td style="padding:7px 12px">' + (e.type_label || '—') + '</td>'
      + '<td style="padding:7px 12px;color:#475569">' + (files || '—') + '</td>'
      + '<td style="padding:7px 12px;color:#1A1A2E;font-weight:600">' + (e.by_name || '—') + '</td>'
      + '<td style="padding:7px 12px;color:#64748B;white-space:nowrap">' + (e.at_display || '') + '</td></tr>';
  }).join('');
  const nu = counts.upload || 0, nd = counts.delete || 0;
  return '<details data-testid="st-audit-panel-' + scope + '" style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;margin-bottom:14px">'
    + '<summary style="padding:10px 14px;font-size:13px;font-weight:800;color:#1A1A2E;cursor:pointer;display:flex;align-items:center;justify-content:space-between">'
    + '<span><i class="fas fa-clock-rotate-left" style="margin-right:7px;color:#C04365"></i>Audit Trail <span style="font-weight:600;color:#94A3B8;font-size:11px">— who uploaded / deleted each file</span></span>'
    + '<span data-testid="st-audit-count-' + scope + '" style="font-size:11px;font-weight:700;color:#64748B;background:#F1F5F9;border-radius:999px;padding:3px 10px">' + nu + ' upload' + (nu === 1 ? '' : 's') + ' · ' + nd + ' delete' + (nd === 1 ? '' : 's') + '</span></summary>'
    + '<div style="overflow-x:auto;border-top:1px solid #F1F5F9"><table style="width:100%;border-collapse:collapse;font-size:12px;min-width:840px"><thead><tr style="background:#F8FAFC;color:#475569;text-align:left">'
    + '<th style="padding:8px 12px">Change</th><th style="padding:8px 12px">Branch</th><th style="padding:8px 12px">Stock Date</th><th style="padding:8px 12px">Type</th><th style="padding:8px 12px">File(s)</th><th style="padding:8px 12px">By</th><th style="padding:8px 12px">When (UAE)</th></tr></thead><tbody>'
    + rows + '</tbody></table></div></details>';
}

async function _stLoadAudit(scope) {
  // Fetch the change log for the current window/branch. scope 'std' honours the
  // date range + branch picker; 'val' matches the value view's all-time list.
  try {
    const ap = new URLSearchParams({ employee_id: _stEid() });
    if (scope === 'std') {
      ap.set('from_date', _st_from); ap.set('to_date', _st_to);
      if (_st_branch && _st_branch !== 'all') ap.set('branch', _st_branch);
    }
    const ares = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/audit?' + ap.toString());
    if (ares.ok) {
      const aj = await ares.json();
      _st_audit = aj.events || [];
      _st_audit_counts = { upload: aj.upload_count || 0, delete: aj.delete_count || 0 };
    } else { _st_audit = []; _st_audit_counts = { upload: 0, delete: 0 }; }
  } catch (e) { _st_audit = []; _st_audit_counts = { upload: 0, delete: 0 }; }
}


// ---------------------------------------------------------------------------
// pt.279 — Procurement shortcuts on category rows: "Raise PR" (New Requisition
// prefilled with the stock-turn figures) + "Hold reorders" (a note per store +
// category, shown on the row and flagged on any PR raised for it). Only the
// procurement team / admins can act; everyone else just sees an existing hold.
// ---------------------------------------------------------------------------
let _st_proc = null;   // { can_manage, holds: [] }
async function _stProcLoad() {
  try { const r = await fetch(API + '/procurement/reorder-holds'); _st_proc = r.ok ? await r.json() : { can_manage: false, holds: [] }; }
  catch (e) { _st_proc = { can_manage: false, holds: [] }; }
}
function _stHoldFor(branch, category) {
  return ((_st_proc && _st_proc.holds) || []).find(h => h.branch === String(branch).toUpperCase() && h.category === String(category).toUpperCase());
}
function _stCatFlags(cat, wt, goal) {
  const turn = wt ? cat.stock_turn_wt : cat.stock_turn_pcs;
  const avg = wt ? cat.avg_stock_wt : cat.avg_stock_pcs;
  const prop = wt ? cat.proposal_stock_wt : cat.proposal_stock_pcs;
  const slow = turn !== null && turn !== undefined && turn < (goal || 4) * 0.5;
  const overstock = !!prop && prop > 0 && !!avg && avg > prop;
  return { turn, avg, prop, slow, overstock, status: slow && overstock ? 'Slow + overstocked' : slow ? 'Slow' : overstock ? 'Overstocked' : 'On hold' };
}
function _stEsc(v) { return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
function _stJsArg(v) { return "'" + String(v == null ? '' : v).replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'"; }
function _stReorderHtml(branch, cat, wt, goal) {
  const hold = _stHoldFor(branch, cat.category);
  const can = !!(_st_proc && _st_proc.can_manage);
  const f = _stCatFlags(cat, wt, goal);
  if (!hold && !(can && (f.slow || f.overstock))) return '';
  const tid = _stEsc(branch + '-' + cat.category);
  const title = hold
    ? 'Reorders on hold · ' + _stEsc(hold.by_name || hold.by) + ' · ' + _stDisplay(String(hold.at || '').slice(0, 10)) + (hold.until ? ' · <span data-testid="st-hold-until-' + tid + '" style="color:#B45309">till ' + _stDisplay(hold.until) + '</span>' : '')
    : f.status + ' — procurement action';
  let btns = '';
  if (can) {
    btns += '<button onclick="event.stopPropagation();_stRaisePR(' + _stJsArg(branch) + ',' + _stJsArg(cat.category) + ',' + (wt ? 'true' : 'false') + ',' + Number(goal || 4) + ')" data-testid="st-raise-pr-' + tid + '" style="padding:3px 10px;border-radius:999px;border:1px solid #BFDBFE;background:#fff;color:#0F6E9E;font-size:11px;font-weight:800;cursor:pointer"><i class="fas fa-cart-plus" style="margin-right:4px"></i>Raise PR</button>';
    btns += hold
      ? '<button onclick="event.stopPropagation();_stRelease(' + _stJsArg(hold.hold_id) + ',' + _stJsArg(cat.category) + ',' + _stJsArg(branch) + ')" data-testid="st-release-hold-' + tid + '" style="padding:3px 10px;border-radius:999px;border:1px solid #FDE68A;background:#fff;color:#92400E;font-size:11px;font-weight:800;cursor:pointer"><i class="fas fa-play-circle" style="margin-right:4px"></i>Release</button>'
      : '<button onclick="event.stopPropagation();_stHold(' + _stJsArg(branch) + ',' + _stJsArg(cat.category) + ')" data-testid="st-hold-' + tid + '" style="padding:3px 10px;border-radius:999px;border:1px solid #FDE68A;background:#fff;color:#92400E;font-size:11px;font-weight:800;cursor:pointer"><i class="fas fa-pause-circle" style="margin-right:4px"></i>Hold reorders</button>';
  }
  return '<div data-testid="st-reorder-' + tid + '" style="display:flex;align-items:center;gap:8px;padding:6px 12px;background:' + (hold ? '#FFFBEB' : '#EFF6FF') + ';border-top:1px solid ' + (hold ? '#FDE68A' : '#DBEAFE') + '">' +
    '<i class="fas ' + (hold ? 'fa-pause-circle' : 'fa-cart-shopping') + '" style="color:' + (hold ? '#B45309' : '#0F6E9E') + ';font-size:12px"></i>' +
    '<div style="flex:1;min-width:0"><div data-testid="st-reorder-status-' + tid + '" style="font-size:11px;font-weight:700;color:' + (hold ? '#92400E' : '#1E40AF') + '">' + title + '</div>' +
    (hold && hold.note ? '<div data-testid="st-hold-note-' + tid + '" style="font-size:11px;color:#92400E;font-style:italic">“' + _stEsc(hold.note) + '”</div>' : '') + '</div>' +
    '<div style="display:flex;gap:6px">' + btns + '</div></div>';
}
function _stRaisePR(branch, category, wt, goal) {
  const d = _st_data || {};
  const b = (d.branches || []).find(x => x.branch === branch) || {};
  const cat = (b.categories || []).find(c => c.category === category) || {};
  const f = _stCatFlags(cat, wt, goal);
  const u = cat.unit || (wt ? 'g' : 'pcs');
  const num = (v, dd) => (v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: dd == null ? 1 : dd }));
  const just = 'Stock Turn ' + _stDisplay(d.from_date) + '–' + _stDisplay(d.to_date) + ' · ' + category + ' @ ' + branch + ': turn ' + num(f.turn, 2) + '× vs goal ' + num(goal, 1) + '× (' + f.status.toLowerCase() + '); avg stock ' + num(f.avg) + ' ' + u + ' vs proposal ' + num(f.prop) + ' ' + u + '; sold ' + num(wt ? cat.sales_wt : cat.sales_pcs) + ' ' + u + '.';
  const qs = new URLSearchParams({ branch: branch, stock_category: category, line: 'Stock review – ' + category, justification: just,
    turn: f.turn == null ? '' : String(f.turn), goal: String(goal || ''), avg_stock: f.avg == null ? '' : String(f.avg), proposal: f.prop == null ? '' : String(f.prop),
    unit: u, from: d.from_date || '', to: d.to_date || '', status: f.status });
  if (typeof navigateProcurement === 'function') navigateProcurement('/requisitions/new?' + qs.toString());
  else window.location.href = '/api/portal?page=procurement&route=' + encodeURIComponent('/requisitions/new?' + qs.toString());
}
async function _stHold(branch, category) {
  const note = window.prompt('Hold reorders for ' + category + ' at ' + branch + '.\nWhy? (shown on the row and on any PR raised for this category)', '');
  if (note === null) return;
  let until = window.prompt('Hold until (DD/MM/YYYY) — leave blank to hold until someone releases it. The hold lifts itself the day after and the procurement team is told.', '');
  if (until === null) return;
  until = until.trim();
  let untilISO = null;
  if (until) {
    const m = until.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/);
    if (!m) { alert('Please enter the date as DD/MM/YYYY'); return; }
    untilISO = m[3] + '-' + m[2].padStart(2, '0') + '-' + m[1].padStart(2, '0');
  }
  try {
    const r = await fetch(API + '/procurement/reorder-holds', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ branch: branch, category: category, note: note, until: untilISO }) });
    if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + r.status)); }
    await _stProcLoad(); _stRender();
  } catch (e) { alert('Could not set the hold: ' + e.message); }
}
async function _stRelease(holdId, category, branch) {
  if (!window.confirm('Release the hold on ' + category + ' at ' + branch + '? Reorders will be allowed again.')) return;
  try {
    const r = await fetch(API + '/procurement/reorder-holds/' + encodeURIComponent(holdId), { method: 'DELETE' });
    if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + r.status)); }
    await _stProcLoad(); _stRender();
  } catch (e) { alert('Could not release the hold: ' + e.message); }
}

async function _stLoad() {
  const body = document.getElementById('st-body');
  if (body) body.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div>';
  try {
    const params = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to });
    const res = await fetch(API + '/sales-dashboard/stock-turn/report?' + params.toString());
    if (!res.ok) throw new Error('HTTP ' + res.status);
    _st_data = await res.json();
    _st_settings = (_st_data && _st_data.turn_goals) || _st_settings;
    // Previous equal-length window (for the trend arrow).
    _st_prev = {};
    try {
      const d1 = new Date(_st_from), d2 = new Date(_st_to);
      const len = Math.round((d2 - d1) / 86400000) + 1;
      const pTo = new Date(d1); pTo.setDate(pTo.getDate() - 1);
      const pFrom = new Date(pTo); pFrom.setDate(pFrom.getDate() - (len - 1));
      const pp = new URLSearchParams({ employee_id: _stEid(), from_date: _stISO(pFrom), to_date: _stISO(pTo) });
      const pres = await fetch(API + '/sales-dashboard/stock-turn/report?' + pp.toString());
      if (pres.ok) {
        const pdata = await pres.json();
        (pdata.branches || []).forEach(b => (b.categories || []).forEach(c => {
          _st_prev[b.branch + '::' + c.category] = { wt: c.stock_turn_wt, pcs: c.stock_turn_pcs };
        }));
      }
    } catch (e) { /* trend is best-effort */ }
    const sel = document.querySelector('[data-testid="st-branch"]');
    if (sel) {
      const branches = (_st_data.branches || []).map(b => b.branch);
      sel.innerHTML = '<option value="all">All Branches</option>' + branches.map(b => `<option value="${b}" ${b === _st_branch ? 'selected' : ''}>${b}</option>`).join('');
    }
    // pt.126.16 — load the upload history so the standard view can show it too.
    try {
      const lp = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to });
      if (_st_branch && _st_branch !== 'all') lp.set('branch', _st_branch);
      const lres = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/list?' + lp.toString());
      if (lres.ok) { const lj = await lres.json(); _st_uploads = lj.snapshots || []; _st_uploads_total_files = lj.total_files || 0; _st_can_delete = lj.can_delete === true; }
      else { _st_uploads = []; _st_uploads_total_files = 0; _st_can_delete = false; }
    } catch (e) { _st_uploads = []; _st_uploads_total_files = 0; _st_can_delete = false; }
    try {
      const usres = await fetch(API + '/sales-dashboard/stock-turn/upload-status?employee_id=' + encodeURIComponent(_stEid()));
      _st_uploadStatus = usres.ok ? await usres.json() : null;
    } catch (e) { _st_uploadStatus = null; }
    try {
      const _mp = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from || '', to_date: _st_to || '', days: '90' });
      const mres = await fetch(API + '/sales-dashboard/stock-turn/daily-stock/missing-days?' + _mp.toString());
      _st_missing = mres.ok ? await mres.json() : null;
    } catch (e) { _st_missing = null; }
    await _stLoadAudit('std');
    await _stProcLoad();
    _stRender();
    _stScheduleSilentRefresh();
  } catch (e) {
    if (body) body.innerHTML = '<div style="color:#EF4444;padding:20px;font-size:13px">Failed to load stock turn: ' + e.message + '</div>';
  }
}

// pt.270 — while a background recompute is running (cache_meta.refreshing), poll
// quietly and swap the numbers in once the fresh figures land (no spinner).
let _st_refreshTimer = null;
function _stScheduleSilentRefresh() {
  if (_st_refreshTimer) { clearTimeout(_st_refreshTimer); _st_refreshTimer = null; }
  const cm = _st_data && _st_data.cache_meta;
  if (!cm || !cm.refreshing) return;
  const wantFrom = _st_from, wantTo = _st_to, prevTs = cm.computed_ts;
  _st_refreshTimer = setTimeout(async function () {
    _st_refreshTimer = null;
    if (_st_from !== wantFrom || _st_to !== wantTo || !document.getElementById('st-summary')) return;
    try {
      const params = new URLSearchParams({ employee_id: _stEid(), from_date: _st_from, to_date: _st_to });
      const res = await fetch(API + '/sales-dashboard/stock-turn/report?' + params.toString());
      if (!res.ok) return;
      const fresh = await res.json();
      const fcm = fresh.cache_meta || {};
      if (fcm.computed_ts && fcm.computed_ts !== prevTs) {
        _st_data = fresh;
        _st_settings = (_st_data && _st_data.turn_goals) || _st_settings;
        _stRender();
      }
      if (fcm.refreshing) _stScheduleSilentRefresh();
    } catch (e) { /* silent */ }
  }, 30000);
}

function _stRender() {
  const body = document.getElementById('st-body');
  if (!body || !_st_data) return;
  if (_st_trend) { _stTrendRender(); return; }
  const d = _st_data;
  const wt = _st_unit === 'wt';
  const hasStock = !!(d.has_inventory || d.has_daily_stock);

  // Summary chips
  let sw = 0, swS = 0, sp = 0, aw = 0, awS = 0, sv = 0;
  (d.branches || []).forEach(b => { sw += b.sales_wt; swS += (b.sales_wt_stone || 0); sp += b.sales_pcs; aw += b.avg_stock_wt; awS += (b.avg_stock_wt_stone || 0); sv += (b.studded_stock_value || 0); });
  const chip = (label, val, sub, color, testid) => `<div ${testid ? 'data-testid="' + testid + '"' : ''} style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid ${color};border-radius:10px;padding:10px 16px;min-width:150px"><div style="font-size:10px;color:#94A3B8;font-weight:700;letter-spacing:.5px">${label}</div><div style="font-size:16px;font-weight:800;color:#1A1A2E;margin-top:2px">${val}</div><div style="font-size:10px;color:#94A3B8;margin-top:1px">${sub}</div></div>`;
  const sum = document.getElementById('st-summary');
  const cm = d.cache_meta || null;
  const cacheNote = cm
    ? ' · <span data-testid="st-cache-chip" data-refreshing="' + (cm.refreshing ? '1' : '0') + '" title="' + (cm.served_from === 'live' ? 'Computed just now' : 'Served from the ' + cm.served_from + ' cache') + '" style="color:' + (cm.refreshing ? '#B45309' : '#94A3B8') + '">figures as of ' + cm.computed_hhmm + (cm.refreshing ? ' · <i class="fas fa-sync-alt fa-spin"></i> refreshing…' : '') + '</span>'
    : '';
  if (sum) sum.innerHTML =
    chip('PERIOD', _stDisplay(d.from_date) + ' → ' + _stDisplay(d.to_date), d.days + ' days' + cacheNote, '#0D9488', 'st-card-period') +
    chip('NET SALES', _stFmtWt(sw), sp.toLocaleString() + ' pcs' + (swS > 0 ? ' · ' + swS.toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' ct' : ''), '#4361ee', 'st-card-netsales') +
    chip('AVG STOCK', _stFmtWt(aw) + (awS > 0 ? ' · ' + awS.toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' ct' : ''), hasStock ? (d.has_inventory ? 'uploaded' : 'from daily uploads') : 'not set', '#D4A017', 'st-card-avgstock') +
    chip('STUDDED STOCK', _stFmtAED(sv), 'avg value · Diamond/Precious/Uncut/Platinum', '#7C3AED', 'st-card-studded-value');

  let branches = d.branches || [];
  if (_st_branch !== 'all') branches = branches.filter(b => b.branch === _st_branch);

  if (!branches.length) {
    // pt.127 — still surface the Upload History even with no branch sales, so
    // cross-branch monitors (e.g. Bimal at HO) can see what's been uploaded.
    body.innerHTML = _stUploadsPanelHtml(_st_uploads, _st_uploads_total_files, 'std', _st_can_delete)
      + _stAuditPanelHtml(_st_audit, _st_audit_counts, 'std')
      + '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px" data-testid="st-empty">No sales data in this range for your branches.</div>';
    return;
  }

  // Flag products (dead / slow / overstock) across the shown branches.
  const flaggedRows = [];
  branches.forEach(b => (b.categories || []).forEach(cat => (cat.purities || []).forEach(pu => (pu.products || []).forEach(p => {
    const fl = _stFlags(p, wt, _st_slow, _st_over);
    if (fl.length) flaggedRows.push({ branch: b.branch, category: cat.category, purity: pu.purity, p, flags: fl });
  }))));
  const _rank = f => (f.includes('dead') ? 0 : f.includes('slow') ? 1 : 2);
  flaggedRows.sort((a, z) => { const r = _rank(a.flags) - _rank(z.flags); if (r) return r; const at = (wt ? a.p.stock_turn_wt : a.p.stock_turn_pcs) || 0; const zt = (wt ? z.p.stock_turn_wt : z.p.stock_turn_pcs) || 0; return at - zt; });
  let cDead = 0, cSlow = 0, cOver = 0;
  flaggedRows.forEach(r => { if (r.flags.includes('dead')) cDead++; if (r.flags.includes('slow')) cSlow++; if (r.flags.includes('overstock')) cOver++; });

  const abtn = document.getElementById('st-alerts-toggle');
  if (abtn) {
    abtn.innerHTML = '<i class="fas fa-triangle-exclamation" style="margin-right:5px"></i>Alerts' + (flaggedRows.length ? ' (' + flaggedRows.length + ')' : '');
    abtn.style.background = _st_alerts ? '#B45309' : '#FEF3C7';
    abtn.style.color = _st_alerts ? '#fff' : '#B45309';
    abtn.style.borderColor = _st_alerts ? '#B45309' : '#FDE68A';
  }
  const cbtn = document.getElementById('st-compare-toggle');
  if (cbtn) {
    cbtn.style.background = _st_compare ? '#0D9488' : '#CCFBF1';
    cbtn.style.color = _st_compare ? '#fff' : '#0D9488';
    cbtn.style.borderColor = _st_compare ? '#0D9488' : '#99F6E4';
  }

  if (_st_compare) { _stRenderCompare(body, branches, wt); return; }

  const _abadge = (n, label, m) => `<span style="background:${m.bg};color:${m.fg};font-weight:800;font-size:11px;border-radius:999px;padding:4px 10px">${n} ${label}</span>`;
  let alertBar = '';
  if (d.has_inventory) {
    alertBar = '<div data-testid="st-alert-summary" style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:12px">' +
      _abadge(cDead, 'dead', _ST_FLAG_META.dead) + _abadge(cSlow, 'slow', _ST_FLAG_META.slow) + _abadge(cOver, 'overstocked', _ST_FLAG_META.overstock);
    if (_st_alerts) {
      alertBar += '<span style="font-size:10px;color:#94A3B8;margin-left:6px">Slow if turn &lt;</span>' +
        [1, 2, 3].map(s => `<button onclick="_st_slow=${s};_stRender()" data-testid="st-slow-${s}" style="padding:3px 9px;border-radius:999px;border:1px solid ${_st_slow === s ? '#C04365' : '#D1D5DB'};background:${_st_slow === s ? '#C04365' : '#fff'};color:${_st_slow === s ? '#fff' : '#64748B'};font-size:11px;font-weight:700;cursor:pointer">${s}×</button>`).join('') +
        '<span style="font-size:10px;color:#94A3B8;margin-left:8px">Overstock &gt;</span>' +
        [0, 10, 25, 50].map(o => `<button onclick="_st_over=${o};_stRender()" data-testid="st-over-${o}" style="padding:3px 9px;border-radius:999px;border:1px solid ${_st_over === o ? '#C04365' : '#D1D5DB'};background:${_st_over === o ? '#C04365' : '#fff'};color:${_st_over === o ? '#fff' : '#64748B'};font-size:11px;font-weight:700;cursor:pointer">${o === 0 ? 'any' : '+' + o + '%'}</button>`).join('');
    }
    alertBar += '</div>';
  }

  if (_st_alerts) {
    if (!flaggedRows.length) {
      body.innerHTML = alertBar + '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px" data-testid="st-alerts-empty">No stock alerts — nothing dead, slow, or overstocked in range. Upload Average Stock to enable alerts.</div>';
      return;
    }
    const arows = flaggedRows.map((r, i) => {
      const u = _stCatUnit(r.category);
      const sold = wt ? _stFmtW(r.p.sales_wt, u) : r.p.sales_pcs.toLocaleString() + ' pcs';
      const avg = wt ? _stFmtW(r.p.avg_stock_wt, u) : r.p.avg_stock_pcs.toLocaleString() + ' pcs';
      const turn = wt ? r.p.stock_turn_wt : r.p.stock_turn_pcs;
      const badges = r.flags.map(f => `<span style="background:${_ST_FLAG_META[f].bg};color:${_ST_FLAG_META[f].fg};font-weight:800;font-size:9px;border-radius:999px;padding:2px 7px;margin-right:4px">${_ST_FLAG_META[f].label}</span>`).join('');
      const tc = _stTurnColor(turn, _stCatGoal(r.category));
      return `<tr data-testid="st-alert-${i}" style="border-bottom:1px solid #F1F5F9">
        <td style="padding:9px 12px"><div style="margin-bottom:3px">${badges}</div><div style="font-size:13px;font-weight:700;color:#1A1A2E">${r.p.product}</div><div style="font-size:10px;color:#94A3B8">${r.branch} · ${r.category} · ${r.purity} · sold ${sold} · avg ${avg}</div></td>
        <td style="padding:9px 12px;text-align:right;font-size:15px;font-weight:800;color:${tc.fg};white-space:nowrap">${_stFmtTurn(turn)}</td>
      </tr>`;
    }).join('');
    body.innerHTML = alertBar + `<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden"><table style="width:100%;border-collapse:collapse">${arows}</table></div>`;
    return;
  }

  let html = alertBar + _stUploadReminderHtml() + _stMissingDaysHtml();
  if (!hasStock) {
    html += '<div style="display:flex;gap:8px;align-items:center;background:#FEF9C3;border:1px solid #FDE68A;border-radius:10px;padding:12px;margin-bottom:14px;color:#854D0E;font-size:12px" data-testid="st-no-stock-banner"><i class="fas fa-info-circle"></i> No stock uploaded yet — Stock Turn shows “—”. Upload a daily current-stock file (use the <b>Value Turn</b> view) or the Average Stock template.</div>';
  } else if (!d.has_inventory) {
    html += '<div style="display:flex;gap:8px;align-items:center;background:#EFF6FF;border:1px solid #BFDBFE;border-radius:10px;padding:12px;margin-bottom:14px;color:#1E40AF;font-size:12px" data-testid="st-daily-stock-banner"><i class="fas fa-circle-info"></i> Category &amp; branch <b>Average Stock is auto-filled from your daily current-stock uploads</b> (÷ the days you uploaded). Diamond weight is in carats (not in the daily file) so its weight-turn still needs the template; per-product/purity detail also comes from the template.</div>';
  }

  // pt.126.16 — Upload History (how many files, which branch/date, Gold vs Diamond).
  html += _stUploadsPanelHtml(_st_uploads, _st_uploads_total_files, 'std', _st_can_delete);
  html += _stAuditPanelHtml(_st_audit, _st_audit_counts, 'std');

  branches.forEach(b => {
    const _gGoals = d.turn_goals || {};
    const _gPill = (t, goal) => { const c = _stTurnColor(t, goal); return `<span style="background:${c.bg};color:${c.fg};font-weight:800;font-size:13px;border-radius:999px;padding:4px 12px">`; };
    let bPills;
    if (wt) {
      bPills = _gPill(b.stock_turn_wt, _gGoals.jewellery_turn) + 'g ' + _stFmtTurn(b.stock_turn_wt) + '</span>' +
        (b.has_stone ? (_gPill(b.stock_turn_wt_stone, _gGoals.diamond_turn) + 'ct ' + _stFmtTurn(b.stock_turn_wt_stone) + '</span>') : '');
    } else {
      bPills = _gPill(b.stock_turn_pcs, _gGoals.jewellery_turn) + 'Turn ' + _stFmtTurn(b.stock_turn_pcs) + '</span>';
    }
    const bSub = wt
      ? (_stFmtWt(b.sales_wt) + (b.has_stone ? ' · ' + Number(b.sales_wt_stone || 0).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' ct' : ''))
      : b.sales_pcs.toLocaleString() + ' pcs';
    // pt.174 — per-branch studded (Diamond/Precious/Uncut/Platinum) avg stock value.
    const bStud = (b.studded_stock_value && b.studded_stock_value > 0)
      ? `<span data-testid="st-branch-studded-${b.branch}" title="Average studded stock value (Diamond/Precious/Uncut/Platinum)" style="font-size:11px;font-weight:700;color:#7C3AED;margin-left:8px"><i class="fas fa-gem" style="font-size:9px;margin-right:3px"></i>${_stFmtAED(b.studded_stock_value)}</span>`
      : '';
    html += `<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px;margin-bottom:14px" data-testid="st-branch-card-${b.branch}">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <div><span style="font-size:17px;font-weight:800;color:#1A1A2E">${b.branch}</span>
        <span style="font-size:11px;color:#94A3B8;margin-left:8px">${bSub} sold · ${b.categories.length} categories</span>${bStud}</div>
        <div style="display:flex;gap:6px">${bPills}</div>
      </div>`;
    if (b.no_data) {
      html += `<div data-testid="st-branch-nodata-${b.branch}" style="padding:12px 14px;border:1px dashed #CBD5E1;border-radius:10px;background:#F8FAFC;color:#64748B;font-size:12.5px"><i class="fas fa-cloud-upload-alt" style="margin-right:6px;color:#94A3B8"></i>No sales or daily-stock file for <b>${b.branch}</b> in this period yet — this store was added in Branch Management and will fill in with its first upload.</div>`;
    }

    b.categories.forEach(cat => {
      const key = b.branch + '::' + cat.category;
      const open = !!_st_open[key];
      const _catGoal = cat.turn_goal || _stCatGoal(cat.category);
      const ctc = _stTurnColor(wt ? cat.stock_turn_wt : cat.stock_turn_pcs, _catGoal);
      html += `<div style="border:1px solid #F1E7EB;border-radius:10px;margin-bottom:8px;overflow:hidden">
        <div onclick="_stToggle('${key.replace(/'/g, "\\'")}')" data-testid="st-cat-${b.branch}-${cat.category}" style="display:flex;align-items:center;gap:8px;padding:10px 12px;background:#FBF6F8;cursor:pointer">
          <i class="fas fa-chevron-${open ? 'down' : 'right'}" style="color:#94A3B8;font-size:12px;width:12px"></i>
          <div style="flex:1"><div style="font-size:13px;font-weight:700;color:#1A1A2E">${cat.category}${_stBullionTag(cat.category)}</div>
          <div style="font-size:10px;color:#94A3B8">${wt ? _stFmtW(cat.sales_wt, cat.unit) : cat.sales_pcs.toLocaleString() + ' pcs'} · ${cat.purity_count || (cat.purities || []).length} purities · ${cat.product_count} products${cat.is_value_cat ? ' · <span style="color:#7C3AED;font-weight:700">Stock ' + _stFmtAED(cat.avg_stock_cost) + '</span>' : ''}</div></div>
          ${_stTrend(wt ? cat.stock_turn_wt : cat.stock_turn_pcs, (_st_prev[key] || {})[wt ? 'wt' : 'pcs'])}
          <span style="background:${ctc.bg};color:${ctc.fg};font-weight:800;font-size:12px;border-radius:999px;padding:3px 10px">${_stFmtTurn(wt ? cat.stock_turn_wt : cat.stock_turn_pcs)}</span>
          ${cat.is_value_cat ? '<span data-testid="st-cat-valueturn-' + b.branch + '-' + cat.category + '" style="background:#F3E8FF;color:#7C3AED;font-weight:800;font-size:11px;border-radius:999px;padding:3px 9px;margin-left:6px" title="Value Turn (raw): Cost of Sale ÷ Average Stock Value">' + _stFmtTurn(cat.value_turn) + ' val</span>' : ''}
        </div>`;
      html += _stReorderHtml(b.branch, cat, wt, _catGoal);
      html += _stBullionNote(cat, wt);
      html += _stStoneNote(cat, d.diamond_aed_per_ct);
      if (open) {
        (cat.purities || []).forEach(pu => {
          const pkey = b.branch + '::' + cat.category + '::' + pu.purity;
          const popen = !!_st_open[pkey];
          const ptc = _stTurnColor(wt ? pu.stock_turn_wt : pu.stock_turn_pcs, _catGoal);
          html += `<div style="border-top:1px solid #F4EEF0">
            <div onclick="_stToggle('${pkey.replace(/'/g, "\\'")}')" data-testid="st-purity-${b.branch}-${cat.category}-${pu.purity}" style="display:flex;align-items:center;gap:8px;padding:8px 12px 8px 22px;background:${ptc.bg};border-left:4px solid ${ptc.fg};cursor:pointer">
              <i class="fas fa-chevron-${popen ? 'down' : 'right'}" style="font-size:11px;width:11px;color:${ptc.fg}"></i>
              <span style="font-size:12px;font-weight:800;color:${ptc.fg};min-width:42px">${pu.purity}</span>
              <span style="font-size:10px;color:#94A3B8;flex:1">${wt ? _stFmtW(pu.sales_wt, cat.unit) : pu.sales_pcs.toLocaleString() + ' pcs'} · ${pu.product_count} products${pu.is_value_cat ? ' · <span style="color:#7C3AED;font-weight:700">Stock ' + _stFmtAED(pu.avg_stock_cost) + '</span>' : ''}</span>
              <span style="background:${ptc.bg};color:${ptc.fg};font-weight:800;font-size:12px;border-radius:999px;padding:3px 10px">${_stFmtTurn(wt ? pu.stock_turn_wt : pu.stock_turn_pcs)}</span>
              ${pu.is_value_cat ? '<span style="background:#F3E8FF;color:#7C3AED;font-weight:800;font-size:11px;border-radius:999px;padding:3px 9px;margin-left:6px" title="Value Turn (raw)">' + _stFmtTurn(pu.value_turn) + ' val</span>' : ''}
            </div>`;
          if (popen) {
            const valueCols = !!cat.is_value_cat;
            const rows = _stGapSorted(pu.products, wt).map(([p, i]) => {
              const prtc = _stTurnColor(wt ? p.stock_turn_wt : p.stock_turn_pcs, _catGoal);
              const sold = wt ? _stFmtW(p.sales_wt, cat.unit) : p.sales_pcs.toLocaleString();
              const avg = wt ? _stFmtW(p.avg_stock_wt, cat.unit) : p.avg_stock_pcs.toLocaleString();
              const prop = wt ? _stFmtW(p.proposal_stock_wt, cat.unit) : p.proposal_stock_pcs.toLocaleString();
              const ann = wt ? _stFmtW(p.annualized_wt, cat.unit) : Number(p.annualized_pcs).toLocaleString(undefined, { maximumFractionDigits: 0 });
              const gap = _stGapPct(p, wt);
              const valTds = valueCols
                ? `<td style="padding:8px 10px;font-size:12px;color:#1A1A2E;text-align:right;white-space:nowrap;border-left:1px dashed #E9D5DF">${_stFmtAED(p.sold_cost)}</td>
                   <td style="padding:8px 10px;font-size:12px;color:#64748B;text-align:right;white-space:nowrap">${_stFmtAED(p.avg_stock_cost)}</td>
                   <td style="padding:8px 10px;font-size:13px;font-weight:800;color:#7C3AED;text-align:right;white-space:nowrap">${_stFmtTurn(p.value_turn)}</td>`
                : '';
              return `<tr data-testid="st-prod-${b.branch}-${cat.category}-${pu.purity}-${i}" style="border-bottom:1px solid #F8FAFC">
                <td style="padding:8px 10px 8px 34px;font-size:12px;color:#475569">${p.product}</td>
                <td style="padding:8px 10px;font-size:12px;color:#1A1A2E;text-align:right;white-space:nowrap">${sold}</td>
                <td style="padding:8px 10px;font-size:12px;color:#64748B;text-align:right;white-space:nowrap">${avg}</td>
                <td style="padding:8px 10px;font-size:12px;color:#64748B;text-align:right;white-space:nowrap">${prop}</td>
                <td data-testid="st-gap-${b.branch}-${cat.category}-${pu.purity}-${i}" style="padding:8px 10px;font-size:12px;text-align:right;white-space:nowrap">${_stGapCell(gap)}</td>
                <td style="padding:8px 10px;font-size:12px;color:#94A3B8;text-align:right;white-space:nowrap">${ann}</td>
                <td style="padding:8px 10px;font-size:13px;font-weight:800;color:${prtc.fg};text-align:right;white-space:nowrap">${_stFmtTurn(wt ? p.stock_turn_wt : p.stock_turn_pcs)}</td>
                ${valTds}
              </tr>`;
            }).join('');
            const gapHead = _st_gapSort === 'over' ? 'GAP % ▲ over' : (_st_gapSort === 'short' ? 'GAP % ▼ short' : 'GAP % ⇅');
            const gapTitle = _st_gapSort === 'over' ? 'Sorted: most OVERSTOCKED first (avg above proposal). Click for short-first.'
              : (_st_gapSort === 'short' ? 'Sorted: most SHORT first (avg below proposal). Click to reset.' : 'Click to sort — overstocked lines float to the top. (proposal − avg) ÷ proposal');
            const valTh = valueCols
              ? `<th style="padding:8px 10px;font-size:9px;font-weight:800;color:#7C3AED;letter-spacing:.4px;text-align:right;border-left:1px dashed #E9D5DF" title="Cost of sale (net amount − profit)">SOLD COST</th>
                 <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#7C3AED;letter-spacing:.4px;text-align:right" title="Average stock value from daily uploads">AVG STOCK COST</th>
                 <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#7C3AED;letter-spacing:.4px;text-align:right" title="Cost of Sale ÷ Average Stock Value (raw)">VALUE TURN</th>`
              : '';
            html += `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;min-width:${valueCols ? 1020 : 720}px">
              <thead><tr style="text-align:left">
                <th style="padding:8px 10px 8px 34px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px">PRODUCT</th>
                <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px;text-align:right">${wt ? ('SOLD (' + (cat.unit === 'ct' ? 'ct' : 'g') + ')') : 'SOLD (pcs)'}</th>
                <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px;text-align:right">AVG STOCK</th>
                <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px;text-align:right">PROPOSAL</th>
                <th onclick="_stGapSortCycle()" data-testid="st-gap-sort" data-sort="${_st_gapSort}" title="${gapTitle}" style="padding:8px 10px;font-size:9px;font-weight:800;color:${_st_gapSort === 'none' ? '#94A3B8' : '#4338CA'};letter-spacing:.4px;text-align:right;cursor:pointer;user-select:none;white-space:nowrap;text-decoration:underline dotted">${gapHead}</th>
                <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px;text-align:right">ANNUALIZED</th>
                <th style="padding:8px 10px;font-size:9px;font-weight:800;color:#94A3B8;letter-spacing:.4px;text-align:right">TURN</th>
                ${valTh}
              </tr></thead><tbody>${rows}</tbody></table></div>`;
          }
          html += `</div>`;
        });
      }
      html += `</div>`;
    });
    html += `</div>`;
  });
  body.innerHTML = html;
}

function _stToggle(key) { _st_open[key] = !_st_open[key]; _stRender(); }

// Branch Compare — one category's turn side-by-side across all in-scope branches.
function _stRenderCompare(body, branches, wt) {
  const catTotals = new Map();
  branches.forEach(b => (b.categories || []).forEach(c => catTotals.set(c.category, (catTotals.get(c.category) || 0) + c.sales_wt)));
  const categoryList = [...catTotals.entries()].sort((a, z) => z[1] - a[1]).map(e => e[0]);
  if (!categoryList.length) {
    body.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px" data-testid="st-compare-empty">No data to compare.</div>';
    return;
  }
  const activeCat = (_st_cmp_cat && categoryList.includes(_st_cmp_cat)) ? _st_cmp_cat : categoryList[0];
  const purSet = new Set();
  branches.forEach(b => { const c = (b.categories || []).find(x => x.category === activeCat); if (c) (c.purities || []).forEach(pu => purSet.add(pu.purity)); });
  const purities = [...purSet].sort((a, z) => _stPurRank(a) - _stPurRank(z) || a.localeCompare(z));

  const chips = categoryList.map(cat => `<button onclick="_st_cmp_cat='${cat.replace(/'/g, "\\'")}';_stRender()" data-testid="st-cmp-cat-${cat}" style="padding:6px 12px;border-radius:999px;border:1px solid ${activeCat === cat ? '#0D9488' : '#D1D5DB'};background:${activeCat === cat ? '#0D9488' : '#fff'};color:${activeCat === cat ? '#fff' : '#64748B'};font-size:12px;font-weight:700;cursor:pointer">${cat}</button>`).join('');

  const cell = (turn) => { const tc = _stTurnColor(turn, _stCatGoal(activeCat)); return `<td style="padding:4px"><div style="background:${tc.bg};color:${tc.fg};font-weight:800;font-size:13px;border-radius:6px;padding:10px 6px;text-align:center;min-width:70px">${_stFmtTurn(turn)}</div></td>`; };
  const head = ['<th style="padding:10px 12px;font-size:10px;font-weight:800;color:#64748B;text-align:left">BRANCH</th>']
    .concat(purities.map(pu => `<th style="padding:10px 6px;font-size:10px;font-weight:800;color:#64748B;text-align:center">${pu}</th>`))
    .concat(['<th style="padding:10px 6px;font-size:10px;font-weight:800;color:#64748B;text-align:center">TOTAL</th>']).join('');
  const rows = branches.map(b => {
    const c = (b.categories || []).find(x => x.category === activeCat);
    const cells = purities.map(pu => {
      const pr = c ? (c.purities || []).find(x => x.purity === pu) : null;
      return cell(pr ? (wt ? pr.stock_turn_wt : pr.stock_turn_pcs) : null);
    }).join('');
    const totTurn = c ? (wt ? c.stock_turn_wt : c.stock_turn_pcs) : null;
    return `<tr data-testid="st-cmp-row-${b.branch}" style="border-top:1px solid #F1F5F9"><td style="padding:10px 12px;font-size:12px;font-weight:700;color:#1A1A2E;white-space:nowrap">${b.branch}</td>${cells}${cell(totTurn)}</tr>`;
  }).join('');

  body.innerHTML =
    '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px">' + chips +
    `<button onclick="_stCompareExport('${activeCat.replace(/'/g, "\\'")}')" data-testid="st-compare-export" style="margin-left:auto;padding:7px 14px;border:1px solid #C04365;border-radius:6px;background:#fff;color:#C04365;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-excel" style="margin-right:5px"></i>Export Matrix</button></div>` +
    `<div style="font-size:11px;color:#94A3B8;margin-bottom:10px">Turn of <b>${activeCat}</b> across your branches — spot where stock is mis-allocated.</div>` +
    `<div style="overflow-x:auto;background:#fff;border:1px solid #E5E7EB;border-radius:12px" data-testid="st-compare-table"><table style="width:100%;border-collapse:collapse"><thead><tr style="background:#FBF6F8">${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function _stCompareExport(cat) {
  const url = API + '/sales-dashboard/stock-turn/compare/export?employee_id=' + encodeURIComponent(_stEid()) +
    '&from_date=' + _st_from + '&to_date=' + _st_to + '&category=' + encodeURIComponent(cat) + '&unit=' + _st_unit;
  window.open(url, '_blank');
}

// pt.349 — exports honour the store dropdown (was: always every branch)
function _stBranchQs() { return (_st_branch && _st_branch !== 'all') ? '&branch=' + encodeURIComponent(_st_branch) : ''; }
function _stTemplate() {
  const url = API + '/sales-dashboard/stock-turn/template?employee_id=' + encodeURIComponent(_stEid()) + '&from_date=' + _st_from + '&to_date=' + _st_to + _stBranchQs();
  window.open(url, '_blank');
}
function _stExport(fmt) {
  const f = (fmt === 'pdf') ? 'pdf' : 'xlsx';
  const url = API + '/sales-dashboard/stock-turn/report/export?employee_id=' + encodeURIComponent(_stEid()) + '&from_date=' + _st_from + '&to_date=' + _st_to + '&format=' + f + _stBranchQs()
    + (_st_gapSort !== 'none' ? '&gap_sort=' + _st_gapSort : '');   // pt.269 — carry the GAP % header sort into the file
  window.open(url, '_blank');
}
function _stUploadPick() { const f = document.getElementById('st-file'); if (f) f.click(); }
async function _stUpload(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  const msg = document.getElementById('st-upload-msg');
  if (msg) { msg.style.color = '#B45309'; msg.textContent = 'Uploading…'; }
  try {
    const fd = new FormData();
    fd.append('file', file);
    if (_stEid()) fd.append('employee_id', _stEid());
    const r = await fetch(API + '/sales-dashboard/stock-turn/upload', { method: 'POST', body: fd });
    const j = await r.json();
    if (r.ok) {
      if (msg) { msg.style.color = '#15803D'; msg.textContent = `Saved ${j.rows_processed} rows (${j.inserted} new, ${j.updated} updated)` + (j.skipped_out_of_scope ? `, ${j.skipped_out_of_scope} skipped (out of scope)` : '') + '.'; }
      if (msg && j.ai_summary_ref && window.aiUploadSummaryBox) aiUploadSummaryBox(msg, 'stock_turn', j.ai_summary_ref);  // pt.460
      _stLoad();
    } else {
      if (msg) { msg.style.color = '#B91C1C'; msg.textContent = 'Upload failed: ' + (j.detail || r.status); }
    }
  } catch (e) {
    if (msg) { msg.style.color = '#B91C1C'; msg.textContent = 'Upload error: ' + e.message; }
  }
  input.value = '';
}

// ── pt.106 — Turn Goals editor (admin only) ────────────────────────────────
function _stGoalField(label, id, val, ph) {
  const v = (val === '' || val === null || val === undefined) ? '' : val;
  return `<div style="margin-bottom:12px"><div style="font-size:10px;font-weight:800;color:#94A3B8;letter-spacing:.5px;margin-bottom:4px">${label}</div><input id="${id}" data-testid="${id}" type="number" step="0.1" min="0" value="${v}" placeholder="${ph}" style="width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #E2E8F0;border-radius:10px;font-size:15px;font-weight:700;color:#1A1A2E;background:#F8FAFC"></div>`;
}
function _stOpenGoals(section) {
  const g = (_st_data && _st_data.turn_goals) || _st_settings || { jewellery_turn: 4, coins_turn: 6, diamond_turn: 2, value_turn_green: 0.15, value_turn_amber: 0.05, weight_turn_green: 1.0, weight_turn_amber: 0.4 };
  const ov = (_st_data && _st_data.diamond_aed_per_ct_override) || 0;
  const auto = (_st_data && _st_data.diamond_aed_per_ct_auto) || 0;
  const st = _st_settings || g;
  const bt = (st && st.branch_targets) || {};
  const bp = (st && st.branch_proposal) || {};  // pt.169 proposed stock (grams/ct)
  const bpv = (st && st.branch_proposal_val) || {};  // pt.171 proposed value (AED)
  const overPct = (st && st.overstock_pct) || 25;    // pt.171 overstock threshold %
  const dth = (st && st.diff_thresholds) || {};
  _stTypeDraft = JSON.parse(JSON.stringify((st && st.branch_type_targets) || {}));  // pt.162 draft
  _stTypeKaratDraft = JSON.parse(JSON.stringify((st && st.branch_type_karat_targets) || {}));  // pt.227 draft
  _stPtypeDraft = JSON.parse(JSON.stringify((st && st.custom_product_types) || []));  // pt.347 draft
  const diffG = (st && st.diff_amber_pct) || 10;
  _stCloseGoals();
  const wrap = document.createElement('div');
  wrap.id = 'st-goals-overlay';
  wrap.setAttribute('data-testid', 'st-goals-modal');
  wrap.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.45);display:flex;align-items:center;justify-content:center;z-index:9999;padding:20px';
  wrap.onclick = (e) => { if (e.target === wrap) _stCloseGoals(); };
  // per-category diff-threshold inputs
  const diffCells = _STV_CATS.map(function (c) {
    return '<div style="flex:1;min-width:96px"><div style="font-size:9px;font-weight:800;color:#94A3B8;margin-bottom:3px">' + c[1].toUpperCase() + '</div><input class="st-diff-input" data-code="' + c[0] + '" type="number" step="1" min="0" value="' + (dth[c[0]] !== undefined ? dth[c[0]] : '') + '" placeholder="' + diffG + '" style="width:100%;box-sizing:border-box;padding:7px 8px;border:1px solid #E2E8F0;border-radius:8px;font-size:13px;font-weight:700;color:#1A1A2E;background:#F8FAFC"></div>';
  }).join('');
  // per-store × category target grid
  const branches = _stAllBranches();
  const headCells = _STV_CATS.map(function (c) { return '<th style="padding:6px 8px;font-size:9px;color:#4338CA;text-align:center;white-space:nowrap">' + c[1] + '</th>'; }).join('');
  const gridRows = branches.length ? branches.map(function (br) {
    const cells = _STV_CATS.map(function (c) {
      const v = (bt[br] && bt[br][c[0]] !== undefined) ? bt[br][c[0]] : '';
      return '<td style="padding:3px 4px"><input class="st-tgt-input" data-testid="st-tgt-' + br + '-' + c[0] + '" data-branch="' + br + '" data-code="' + c[0] + '" type="number" step="0.1" min="0" value="' + v + '" style="width:64px;box-sizing:border-box;padding:6px 6px;border:1px solid #E2E8F0;border-radius:7px;font-size:12px;font-weight:700;color:#1A1A2E;background:#F8FAFC;text-align:right"></td>';
    }).join('');
    return '<tr><td style="padding:4px 8px;font-size:11px;font-weight:800;color:#1A1A2E;white-space:nowrap;position:sticky;left:0;background:#fff">' + br + '</td>' + cells + '</tr>';
  }).join('') : '<tr><td colspan="7" style="padding:10px;color:#94A3B8;font-size:12px">No branches with data yet — upload stock first.</td></tr>';
  // pt.169/171 — proposed-stock: a weight/carat grid (all lines) + an AED value
  // grid (studded), each with quick bulk-fill ("Set Proposals").
  const propWtBlock = _stPropBlockHtml({
    branches: branches, cats: _STV_CATS, bp: bp, inputCls: 'st-prop-input',
    testPrefix: 'st-prop', setallCls: 'st-prop-setall', fromId: 'st-prop-copy-from',
    headColor: '#9A3412', headBg: '#FFF7ED', border: '#FED7AA',
    inputBg: '#FFF7ED', inputBorder: '#FED7AA', inputColor: '#9A3412',
    unitFn: _stPropUnit, valueMode: false,
  });
  const propValBlock = _stPropBlockHtml({
    branches: branches, cats: _STV_VAL_CATS, bp: bpv, inputCls: 'st-propval-input',
    testPrefix: 'st-propval', setallCls: 'st-propval-setall', fromId: 'st-propval-copy-from',
    headColor: '#0369A1', headBg: '#EFF6FF', border: '#BAE6FD',
    inputBg: '#F0F9FF', inputBorder: '#BAE6FD', inputColor: '#075985',
    unitFn: function () { return 'AED'; }, valueMode: true,
  });
  wrap.innerHTML = `<div style="background:#fff;border-radius:16px;padding:22px;width:100%;max-width:760px;max-height:90vh;overflow:auto;box-sizing:border-box">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><h3 style="margin:0;font-size:18px;color:#1A1A2E">Turn Goals &amp; Targets</h3><button onclick="_stCloseGoals()" data-testid="st-goals-close" style="border:none;background:none;font-size:22px;line-height:1;cursor:pointer;color:#64748B">&times;</button></div>
    <p style="font-size:12px;color:#64748B;margin:0 0 14px;line-height:1.5">Healthy-turn targets per line. They drive the colour bands, alerts and template prefill. Diamonds move slower than gold; coins faster.</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap">
      <div style="flex:1;min-width:150px">${_stGoalField('GOLD / OTHER JEWELLERY (×)', 'st-goal-jewellery', g.jewellery_turn, '4')}</div>
      <div style="flex:1;min-width:150px">${_stGoalField('GOLD COINS & BARS (×)', 'st-goal-coins', g.coins_turn, '6')}</div>
      <div style="flex:1;min-width:150px">${_stGoalField('DIAMOND JEWELLERY (×)', 'st-goal-diamond', g.diamond_turn, '2')}</div>
    </div>
    ${_stGoalField('DIAMOND VALUE (AED / carat)', 'st-goal-diarate', ov || '', auto ? ('Auto: ' + Number(auto).toLocaleString(undefined, { maximumFractionDigits: 0 })) : 'Auto (from sales history)')}
    <div style="font-size:10.5px;color:#94A3B8;margin:-8px 0 14px;line-height:1.5">Leave the diamond value blank (or 0) to auto-derive from sales history${auto ? ' (currently ≈ AED ' + Number(auto).toLocaleString(undefined, { maximumFractionDigits: 0 }) + '/ct)' : ''}.</div>
    <div style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px"><div style="font-size:12px;font-weight:800;color:#3730A3;margin-bottom:2px">Value Turn — global Health colours</div><p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Fallback cutoffs when a store has no specific target below. 🟢 turn ≥ green · 🟡 amber–green · 🔴 below amber.</p>
    <div style="display:flex;gap:10px">
      <div style="flex:1">${_stGoalField('STUDDED green (×)', 'st-goal-vgreen', g.value_turn_green, '0.15')}</div>
      <div style="flex:1">${_stGoalField('STUDDED amber (×)', 'st-goal-vamber', g.value_turn_amber, '0.05')}</div>
      <div style="flex:1">${_stGoalField('GOLD green (×)', 'st-goal-wgreen', g.weight_turn_green, '1.0')}</div>
      <div style="flex:1">${_stGoalField('GOLD amber (×)', 'st-goal-wamber', g.weight_turn_amber, '0.4')}</div>
    </div></div>
    <div style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px"><div style="font-size:12px;font-weight:800;color:#92400E;margin-bottom:2px"><i class="fas fa-clock-rotate-left" style="margin-right:5px"></i>Old-Stock Alert — held too long</div><p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Old / exchanged pieces (product name has the word OLD) held longer than this many days are flagged so directors can chase them to melt or sell.</p>
    <div style="width:170px">${_stGoalField('Flag after (days)', 'st-old-days', g.old_stock_days || 90, '90')}</div></div>
    <div style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px"><div style="font-size:12px;font-weight:800;color:#B45309;margin-bottom:2px"><i class="fas fa-code-compare" style="margin-right:5px"></i>Preview Diff — amber jump %</div><p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">In the upload preview, a category total that changes by at least this % vs the previous day is flagged amber. Set a global %, or override per category (blank = use global).</p>
    <div style="display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap">
      <div style="width:120px">${_stGoalField('GLOBAL (%)', 'st-diff-global', diffG, '10')}</div>
      <div style="flex:1;display:flex;gap:8px;flex-wrap:wrap">${diffCells}</div>
    </div></div>
    <div style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px"><div style="font-size:12px;font-weight:800;color:#0F766E;margin-bottom:2px"><i class="fas fa-store" style="margin-right:5px"></i>Per-store turn targets (Value Turn)</div><p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Give each store its own target turn per category (in the raw turn shown with Annualised OFF). A store's cell turns 🟢 at/above its target, 🟡 at half, 🔴 below. <b>Blank = use the global colours above.</b></p>
    <div style="overflow:auto;max-height:240px;border:1px solid #E5E7EB;border-radius:10px"><table style="border-collapse:collapse;font-size:12px"><thead><tr style="background:#EEF2FF"><th style="padding:6px 8px;position:sticky;left:0;background:#EEF2FF;font-size:9px;color:#4338CA;text-align:left">STORE</th>${headCells}</tr></thead><tbody>${gridRows}</tbody></table></div>
    ${branches.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:11px;color:#475569">
      <i class="fas fa-copy" style="color:#0F766E"></i><b>Copy targets:</b>
      <select id="st-copy-from" data-testid="st-copy-from" style="padding:5px 8px;border:1px solid #E2E8F0;border-radius:6px;font-size:11px">${branches.map(x => '<option value="' + x + '">' + x + '</option>').join('')}</select>
      <span>➜</span>
      <select id="st-copy-to" data-testid="st-copy-to" style="padding:5px 8px;border:1px solid #E2E8F0;border-radius:6px;font-size:11px">${branches.map(x => '<option value="' + x + '">' + x + '</option>').join('')}</select>
      <button type="button" onclick="_stCopyTargets()" data-testid="st-copy-btn" style="padding:5px 10px;border:1px solid #0F766E;border-radius:6px;background:#fff;color:#0F766E;font-weight:700;font-size:11px;cursor:pointer">Copy</button>
      <button type="button" onclick="_stCopyTargetsAll()" data-testid="st-copy-all-btn" style="padding:5px 10px;border:1px solid #0F766E;border-radius:6px;background:#F0FDFA;color:#0F766E;font-weight:700;font-size:11px;cursor:pointer">Copy source ➜ all stores</button>
      <span style="width:100%;height:0"></span>
      <span>Copy one category</span>
      <select id="st-copy-cat" data-testid="st-copy-cat" style="padding:5px 8px;border:1px solid #E2E8F0;border-radius:6px;font-size:11px">${_STV_CATS.map(cc => '<option value="' + cc[0] + '">' + cc[1] + '</option>').join('')}</select>
      <span>from source ➜ all stores</span>
      <button type="button" onclick="_stCopyCategoryAcross()" data-testid="st-copy-cat-btn" style="padding:5px 10px;border:1px solid #0F766E;border-radius:6px;background:#fff;color:#0F766E;font-weight:700;font-size:11px;cursor:pointer">Apply</button>
      <span style="width:100%;height:0"></span>
      <b style="color:#0F766E"><i class="fas fa-wand-magic-sparkles" style="margin-right:4px"></i>Set every store</b>
      ${_STV_CATS.map(cc => '<span style="display:inline-flex;flex-direction:column;font-size:8px;color:#0F766E;font-weight:700"><span>' + cc[1].toUpperCase() + '</span><input class="st-setall-input" data-testid="st-setall-' + cc[0] + '" data-code="' + cc[0] + '" type="number" step="0.1" min="0" style="width:58px;padding:5px;border:1px solid #A7F3D0;border-radius:6px;font-size:11px;background:#F0FDFA"></span>').join('')}
      <button type="button" onclick="_stSetAllStores()" data-testid="st-setall-btn" style="padding:5px 10px;border:none;border-radius:6px;background:#0F766E;color:#fff;font-weight:800;font-size:11px;cursor:pointer">Apply to all</button>
    </div>` : ''}</div>
    <div id="st-types-section" data-testid="st-types-section" style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px"><div style="font-size:12px;font-weight:800;color:#7C3AED;margin-bottom:2px"><i class="fas fa-diagram-project" style="margin-right:5px"></i>Product-type &amp; karat targets (Chain / Bangle / Ring …)</div><p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Finer goals inside a category. Pick a store + category, then set a target per product type (blank = no type target). Every type always shows its karat boxes — <b>jewellery 22K · 18K · 14K</b>, <b>coins &amp; bars 24K · 22K</b> — whether that store holds stock or not. A karat with no target falls back to the type target, then the category target. The Value Turn drill-down shows every type and karat with its <b>Target … · −% trailing</b> note.</p>
    ${_stPtypesEditorHtml()}
    <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
      <select id="st-type-store" data-testid="st-type-store" onchange="_stRenderTypeEditor()" style="padding:6px 10px;border:1px solid #E2E8F0;border-radius:7px;font-size:12px">${branches.length ? branches.map(x => '<option value="' + x + '">' + x + '</option>').join('') : '<option value="">(no stores)</option>'}</select>
      <select id="st-type-cat" data-testid="st-type-cat" onchange="_stRenderTypeEditor()" style="padding:6px 10px;border:1px solid #E2E8F0;border-radius:7px;font-size:12px">${_STV_CATS.map(cc => '<option value="' + cc[0] + '">' + cc[1] + '</option>').join('')}</select>
      ${branches.length ? '<button type="button" onclick="_stTypeApplyAll()" data-testid="st-type-applyall" style="padding:6px 10px;border:1px solid #7C3AED;border-radius:7px;background:#FAF5FF;color:#7C3AED;font-weight:700;font-size:11px;cursor:pointer"><i class="fas fa-wand-magic-sparkles" style="margin-right:4px"></i>Apply to all stores</button>' : ''}
    </div>
    <div id="st-type-editor" data-testid="st-type-editor" style="display:flex;gap:8px;flex-wrap:wrap"></div></div>
    <div style="border-top:1px solid #EEF2F7;margin:2px 0 12px;padding-top:12px">
      <div style="font-size:12px;font-weight:800;color:#9A3412;margin-bottom:2px"><i class="fas fa-scale-balanced" style="margin-right:5px"></i>Proposed Stock per store</div>
      <p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Recommended stock level per store &times; category. Shown in the Value Turn as <b>Proposed</b> with the <b>Difference %</b> vs actual average (🟢 at/above, 🔴 below). Studded lines carry <b>both</b> an AED value and a weight/carat proposal. An amber <b>OVERSTOCK</b> badge appears when average sits far above proposal.</p>
      ${branches.length ? `<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:2px 0 12px;padding:9px 12px;background:#F5F3FF;border:1px solid #DDD6FE;border-radius:9px;font-size:11px;color:#4C1D95">
        <i class="fas fa-wand-magic-sparkles" style="color:#7C3AED"></i><b>Copy one store to EVERY branch</b>
        <select id="st-prop-both-from" data-testid="st-prop-both-from" style="padding:5px 8px;border:1px solid #C4B5FD;border-radius:6px;font-size:11px;background:#fff">${branches.map(x => '<option value="' + x + '">' + x + '</option>').join('')}</select>
        <span>➜ all branches</span>
        <button type="button" onclick="_stPropCopyAllBoth('st-prop-both-from')" data-testid="st-prop-both-btn" style="padding:5px 12px;border:none;border-radius:6px;background:#7C3AED;color:#fff;font-weight:800;font-size:11px;cursor:pointer"><i class="fas fa-copy" style="margin-right:4px"></i>Copy weight &amp; value</button>
        <span style="width:100%;height:0"></span>
        <span style="font-size:10px;color:#7C3AED">Copies the source store's <b>full</b> proposal set — <b>both</b> the weight/carat grid and the AED value grid below — onto every other branch in one click. Review, then <b>Save</b>.</span>
      </div>` : ''}
      <div style="font-size:11px;font-weight:800;color:#9A3412;margin:6px 0 6px"><i class="fas fa-weight-hanging" style="margin-right:4px"></i>Weight / Carat (grams · Diamond in ct)</div>
      ${propWtBlock}
      <div style="font-size:11px;font-weight:800;color:#0369A1;margin:16px 0 6px"><i class="fas fa-coins" style="margin-right:4px"></i>Value (AED) — Diamond / Precious / Uncut / Platinum</div>
      ${propValBlock}
      <div style="display:flex;gap:10px;align-items:flex-end;margin-top:16px">
        <div style="width:170px">${_stGoalField('OVERSTOCK when avg &gt; proposal by (%)', 'st-overstock-pct', overPct, '25')}</div>
        <div style="font-size:11px;color:#64748B;line-height:1.5;padding-bottom:14px">A store whose average stock exceeds its proposal by more than this % is flagged <b style="color:#9A3412">OVERSTOCK</b> (idle stock) in the Value Turn.</div>
      </div>
    </div>
    ${_stDigestBlockHtml(st)}
    <div data-testid="st-history-block" style="border-top:1px solid #EEF2F7;margin:2px 0 14px;padding-top:12px">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><div style="font-size:12px;font-weight:800;color:#334155"><i class="fas fa-clock-rotate-left" style="margin-right:5px"></i>Target history</div>
      <button type="button" data-testid="st-history-toggle" onclick="_stHistoryToggle()" style="padding:5px 10px;border:1px solid #CBD5E1;border-radius:6px;background:#fff;color:#334155;font-weight:700;font-size:11px;cursor:pointer">Show changes</button>
      <span style="font-size:11px;color:#64748B">Who changed which goal / target and when. <b>Restore</b> puts every goal and target back to how it was <i>before</i> that change — one tap.</span></div>
      <div id="st-history-list" data-testid="st-history-list" style="margin-top:8px"></div>
    </div>
    <button onclick="_stSaveGoals()" data-testid="st-goals-save" id="st-goals-save-btn" style="width:100%;padding:12px;border:none;border-radius:12px;background:#4338CA;color:#fff;font-size:14px;font-weight:800;cursor:pointer">Save goals &amp; targets</button>
    <div id="st-goals-err" data-testid="st-goals-err" style="color:#B91C1C;font-size:12px;margin-top:8px"></div>
  </div>`;
  document.body.appendChild(wrap);
  _stRenderTypeEditor();
  _stLoadPtypePreview();   // pt.348 — real product names per type (async)
  _stLoadDigestStatus();   // pt.348 — recipients + last sent
  if (section === 'types') {
    const sec = document.getElementById('st-types-section');
    if (sec) { setTimeout(function () { sec.scrollIntoView({ block: 'start', behavior: 'smooth' }); sec.style.transition = 'box-shadow .3s'; sec.style.boxShadow = 'inset 0 0 0 2px #C4B5FD'; sec.style.borderRadius = '10px'; setTimeout(function () { sec.style.boxShadow = 'none'; }, 1800); }, 60); }
  }
}
// pt.349 — Target history list + one-tap restore.
let _stHistoryOpen = false;
async function _stHistoryToggle() {
  const list = document.getElementById('st-history-list'); const btn = document.querySelector('[data-testid="st-history-toggle"]');
  _stHistoryOpen = !_stHistoryOpen;
  if (btn) btn.textContent = _stHistoryOpen ? 'Hide changes' : 'Show changes';
  if (!_stHistoryOpen) { if (list) list.innerHTML = ''; return; }
  await _stHistoryLoad();
}
async function _stHistoryLoad() {
  const list = document.getElementById('st-history-list'); if (!list) return;
  list.innerHTML = '<div style="font-size:11px;color:#94A3B8">Loading…</div>';
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/settings/history?employee_id=' + encodeURIComponent(_stEid()) + '&limit=40');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    const rows = d.rows || [];
    if (!rows.length) { list.innerHTML = '<div data-testid="st-history-empty" style="font-size:11px;color:#94A3B8">No changes recorded yet — the log starts with the next save.</div>'; return; }
    list.innerHTML = rows.map(function (h, i) {
      const ch = h.changes || [];
      const shown = ch.slice(0, 6).map(function (c) { return '<div style="font-size:10.5px;color:#475569">' + _stEsc(c) + '</div>'; }).join('') + (ch.length > 6 ? '<div style="font-size:10px;color:#94A3B8">+' + (ch.length - 6) + ' more</div>' : '');
      const src = h.source === 'app' ? 'app' : (h.source === 'restore' ? 'restore' : 'portal');
      return '<div data-testid="st-history-row-' + i + '" style="display:flex;gap:10px;align-items:flex-start;padding:7px 10px;border:1px solid #E2E8F0;border-radius:8px;margin-bottom:6px;background:' + (src === 'restore' ? '#F0FDF4' : '#fff') + '">'
        + '<div style="flex:none;width:118px"><div style="font-size:11px;font-weight:800;color:#1A1A2E">' + _stDdmmyyyyHm(h.at) + '</div><div style="font-size:10px;color:#64748B">' + _stEsc((h.by_name || h.by || '').split(' ')[0]) + ' · ' + src + '</div></div>'
        + '<div style="flex:1;min-width:0">' + (h.note ? '<div style="font-size:10.5px;color:#15803D;font-weight:700">' + _stEsc(h.note) + '</div>' : '') + shown + (!ch.length && !h.note ? '<div style="font-size:10.5px;color:#94A3B8">No visible change</div>' : '') + '</div>'
        + '<button type="button" data-testid="st-history-restore-' + i + '" onclick="_stHistoryRestore(\'' + h.history_id + '\', \'' + _stDdmmyyyyHm(h.at) + '\')" title="Put every goal & target back to how it was before this change" style="flex:none;padding:5px 9px;border:1px solid #CBD5E1;border-radius:6px;background:#F8FAFC;color:#334155;font-weight:700;font-size:10.5px;cursor:pointer"><i class="fas fa-rotate-left" style="margin-right:3px"></i>Restore to before</button>'
        + '</div>';
    }).join('');
  } catch (e) { list.innerHTML = '<div style="font-size:11px;color:#B91C1C">Could not load history: ' + _stEsc(e.message) + '</div>'; }
}
function _stDdmmyyyyHm(iso) { if (!iso) return ''; const d = new Date(iso); if (isNaN(d)) return String(iso).slice(0, 16); return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }
async function _stHistoryRestore(id, when) {
  if (!confirm('Restore every turn goal and target to how it was BEFORE the change of ' + when + '?\n\nThis replaces the current set (the current set is itself logged, so you can come back).')) return;
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/settings/history/' + encodeURIComponent(id) + '/restore?employee_id=' + encodeURIComponent(_stEid()) + '&to=before', { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    _st_settings = d.settings || _st_settings;
    _stCloseGoals();
    if (_st_valueMode) { _stvLoad(); } else { _stLoad(); }
    setTimeout(function () { _stOpenGoals(); setTimeout(function () { _stHistoryOpen = false; _stHistoryToggle(); }, 200); }, 400);
  } catch (e) { alert('Could not restore: ' + e.message); }
}
// pt.348 — Monday trailing digest settings (WhatsApp + in-app + e-mail to store Directors; extra IDs get the chain).
function _stDigestBlockHtml(st) {
  const d = (st && st.trailing_digest) || {};
  const on = d.enabled !== false;
  const hh = String(d.hour_uae === undefined ? 10 : d.hour_uae).padStart(2, '0'), mm = String(d.minute_uae === undefined ? 30 : d.minute_uae).padStart(2, '0');
  const last = d.last_sent ? ('Last sent ' + _stDdmmyyyy(d.last_sent.at) + ' · ' + d.last_sent.count + ' recipient' + (d.last_sent.count === 1 ? '' : 's') + ' · ' + d.last_sent.lines + ' line' + (d.last_sent.lines === 1 ? '' : 's')) : 'Not sent yet';
  return '<div data-testid="st-digest-block" style="border-top:1px solid #EEF2F7;margin:2px 0 14px;padding-top:12px">'
    + '<div style="font-size:12px;font-weight:800;color:#B91C1C;margin-bottom:2px"><i class="fab fa-whatsapp" style="margin-right:5px"></i>Monday trailing digest</div>'
    + '<p style="font-size:11px;color:#64748B;margin:0 0 10px;line-height:1.5">Every Monday each <b>store Director</b> (role Director / Zonal Director) gets a WhatsApp + in-app note listing <b>their</b> stores\u2019 lines — category, product type and karat — whose turn trails its target by more than the % below (last 30 days, worst first, capped per store). The extra recipients get the <b>chain-wide</b> version.</p>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">'
    + '<label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;color:#1A1A2E;padding-bottom:14px;cursor:pointer"><input type="checkbox" id="st-digest-enabled" data-testid="st-digest-enabled" ' + (on ? 'checked' : '') + '>Send every Monday</label>'
    + '<div style="width:120px">' + _stGoalField('TRAILING BY MORE THAN (%)', 'st-digest-pct', d.pct === undefined ? 25 : d.pct, '25') + '</div>'
    + '<div style="width:120px;margin-bottom:12px"><div style="font-size:10px;font-weight:800;color:#94A3B8;letter-spacing:.5px;margin-bottom:4px">TIME (UAE)</div><input id="st-digest-time" data-testid="st-digest-time" type="time" value="' + hh + ':' + mm + '" style="width:100%;box-sizing:border-box;padding:9px 10px;border:1px solid #E2E8F0;border-radius:10px;font-size:14px;font-weight:700;color:#1A1A2E;background:#F8FAFC"></div>'
    + '<div style="width:110px">' + _stGoalField('WORST N PER STORE', 'st-digest-topn', d.top_n === undefined ? 10 : d.top_n, '10') + '</div>'
    + '<div style="flex:1;min-width:220px;margin-bottom:12px"><div style="font-size:10px;font-weight:800;color:#94A3B8;letter-spacing:.5px;margin-bottom:4px">EXTRA RECIPIENTS — EMPLOYEE IDs (chain-wide copy)</div><input id="st-digest-extra" data-testid="st-digest-extra" value="' + _stEsc((d.extra_ids || []).join(', ')) + '" placeholder="e.g. 007, 114" style="width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #E2E8F0;border-radius:10px;font-size:13px;font-weight:700;color:#1A1A2E;background:#F8FAFC"></div>'
    + '</div>'
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:11px;color:#64748B">'
    + '<button type="button" data-testid="st-digest-preview" onclick="_stDigestPreview()" style="padding:6px 12px;border:1px solid #FCA5A5;border-radius:6px;background:#FEF2F2;color:#B91C1C;font-weight:700;font-size:11px;cursor:pointer"><i class="fas fa-eye" style="margin-right:4px"></i>Preview this week\u2019s digest</button>'
    + '<button type="button" data-testid="st-digest-test" onclick="_stDigestSendMe()" style="padding:6px 12px;border:1px solid #FCA5A5;border-radius:6px;background:#fff;color:#B91C1C;font-weight:700;font-size:11px;cursor:pointer"><i class="fab fa-whatsapp" style="margin-right:4px"></i>Send me a test now</button>'
    + '<span data-testid="st-digest-last">' + last + '</span>'
    + '<span id="st-digest-recipients" data-testid="st-digest-recipients" style="width:100%"></span>'
    + '</div>'
    + '<div id="st-digest-preview-box" data-testid="st-digest-preview-box"></div>'
    + '</div>';
}
function _stDdmmyyyy(iso) { if (!iso) return ''; const d = new Date(iso); if (isNaN(d)) return String(iso).slice(0, 10); return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear(); }
async function _stLoadDigestStatus() {
  const el = document.getElementById('st-digest-recipients'); if (!el) return;
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/trailing-digest/status?employee_id=' + encodeURIComponent(_stEid()));
    if (!r.ok) return;
    const d = await r.json();
    const rec = d.recipients || [];
    el.innerHTML = 'Goes to <b>' + rec.length + '</b>: ' + rec.map(function (p) { return '<span title="' + (p.branches === 'all' ? 'all stores' : (p.branches || []).join(', ')) + '" style="display:inline-block;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:999px;padding:0 7px;margin:1px 2px;font-weight:700;color:#334155">' + _stEsc(p.name.split(' ')[0]) + ' <span style="color:#94A3B8;font-weight:600">' + (p.branches === 'all' ? 'all' : (p.branches || []).join(' · ')) + (p.has_mobile ? '' : ' · no mobile') + '</span></span>'; }).join('');
  } catch (e) { /* optional */ }
}
function _stDigestCollect() {
  const t = ((document.getElementById('st-digest-time') || {}).value || '10:30').split(':');
  const pct = parseFloat((document.getElementById('st-digest-pct') || {}).value || '25');
  const topn = parseInt((document.getElementById('st-digest-topn') || {}).value || '10', 10);
  return { enabled: !!((document.getElementById('st-digest-enabled') || {}).checked), pct: isNaN(pct) ? 25 : pct, hour_uae: parseInt(t[0], 10) || 0, minute_uae: parseInt(t[1], 10) || 0, top_n: isNaN(topn) ? 10 : topn,
    extra_ids: ((document.getElementById('st-digest-extra') || {}).value || '').split(',').map(function (x) { return x.trim(); }).filter(Boolean) };
}
async function _stDigestPreview() {
  const box = document.getElementById('st-digest-preview-box'); if (!box) return;
  box.innerHTML = '<div style="font-size:11px;color:#94A3B8;margin-top:8px">Building the preview (30-day Value Turn)…</div>';
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/trailing-digest/run?employee_id=' + encodeURIComponent(_stEid()) + '&dry_run=true', { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    const stores = Object.keys(d.stores || {});
    box.innerHTML = '<div style="margin-top:8px;padding:9px 12px;background:#FEF2F2;border:1px solid #FECACA;border-radius:9px;font-size:11px;color:#7F1D1D">'
      + '<div style="font-weight:800;margin-bottom:4px">' + _stDdmmyyyy(d.from) + ' – ' + _stDdmmyyyy(d.to) + ' · ' + d.total_lines + ' line' + (d.total_lines === 1 ? '' : 's') + ' trailing by more than ' + d.pct + '% in ' + stores.length + ' store' + (stores.length === 1 ? '' : 's') + '</div>'
      + (stores.length ? stores.map(function (b) { const sdata = d.stores[b]; return '<div data-testid="st-digest-preview-store-' + b + '" style="margin-top:4px"><b>' + b + '</b> (' + sdata.total + '): ' + sdata.lines.map(function (l) { return _stEsc(l.label) + ' <b style="color:#B91C1C">' + l.gap_pct + '%</b> (' + (l.turn === null ? '—' : Number(l.turn).toFixed(2) + '×') + ' vs ' + Number(l.target).toFixed(2) + '×)'; }).join(' · ') + '</div>'; }).join('') : '<div>No line is trailing — every recipient gets the short “all good” note.</div>')
      + '<div style="margin-top:6px;color:#991B1B">Recipients: ' + (d.would_notify || []).map(function (p) { return _stEsc(p.name.split(' ')[0]) + ' (' + (p.branches === 'all' ? 'all' : p.branches.join(', ')) + ')'; }).join(' · ') + '</div>'
      + '</div>';
  } catch (e) { box.innerHTML = '<div style="font-size:11px;color:#B91C1C;margin-top:8px">Preview failed: ' + _stEsc(e.message) + '</div>'; }
}
async function _stDigestSendMe() {
  const box = document.getElementById('st-digest-preview-box'); if (!box) return;
  box.innerHTML = '<div style="font-size:11px;color:#94A3B8;margin-top:8px">Sending the chain-wide digest to you…</div>';
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/trailing-digest/run?employee_id=' + encodeURIComponent(_stEid()) + '&dry_run=false&only_me=true', { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    const rec = (d.recipients || [])[0] || {};
    box.innerHTML = '<div data-testid="st-digest-test-result" style="font-size:11px;color:#15803D;margin-top:8px"><i class="fas fa-check" style="margin-right:3px"></i>Sent to you — ' + d.total_lines + ' trailing line' + (d.total_lines === 1 ? '' : 's') + (rec.whatsapp === false || rec.wa === false ? ' (WhatsApp not delivered — check your mobile number)' : '') + '. Check WhatsApp / the bell.</div>';
  } catch (e) { box.innerHTML = '<div style="font-size:11px;color:#B91C1C;margin-top:8px">Could not send: ' + _stEsc(e.message) + '</div>'; }
}
// pt.347 — Product types editor: built-in chips + admin-defined types (name + keywords found in product names).
let _stPtypePreview = null;   // pt.348 — {types:[{code,label,count,wt_g,names:[...]}], names:[...]} from /product-type-preview
async function _stLoadPtypePreview() {
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/product-type-preview?employee_id=' + encodeURIComponent(_stEid()));
    if (!r.ok) return;
    _stPtypePreview = await r.json();
    _stPtypeChipsRefresh();
    _stPtypesRenderRows();
  } catch (e) { /* preview is optional */ }
}
function _stPtypeChipsRefresh() {
  if (!_stPtypePreview) return;
  const byCode = {};
  (_stPtypePreview.types || []).forEach(function (t) { byCode[t.code] = t; });
  document.querySelectorAll('[data-testid^="st-ptype-chip-"]').forEach(function (el) {
    const t = byCode[el.getAttribute('data-code')];
    const cnt = el.querySelector('.st-ptype-chip-count');
    if (t && cnt) cnt.textContent = ' ' + t.count;
    if (t && t.code === 'OTHER' && t.count) { el.style.background = '#FEF3C7'; el.style.borderColor = '#FCD34D'; el.style.color = '#92400E'; }
  });
}
// pt.348 — same whole-word rule as the backend (optional plural S) for the live custom-type preview
function _stMatchKeywords(name, keywords) {
  const n = String(name || '').toUpperCase();
  return (keywords || []).some(function (kw) {
    const k = String(kw || '').trim().toUpperCase(); if (k.length < 2) return false;
    return new RegExp('(?<![A-Z0-9])' + k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + 'S?(?![A-Z0-9])').test(n);
  });
}
function _stPtypeShowNames(code) {
  const panel = document.getElementById('st-ptype-preview-panel'); if (!panel) return;
  if (!_stPtypePreview) { panel.innerHTML = '<span style="font-size:10.5px;color:#94A3B8">Loading product names…</span>'; return; }
  const t = (_stPtypePreview.types || []).find(function (x) { return x.code === code; });
  if (!t) return;
  if (panel.getAttribute('data-code') === code && panel.innerHTML) { panel.innerHTML = ''; panel.removeAttribute('data-code'); return; }
  panel.setAttribute('data-code', code);
  const rows = (t.names || []).map(function (n) { return '<span data-testid="st-ptype-name" title="' + n.category + ' · ' + n.karat + ' · ' + n.stores + ' store(s)" style="display:inline-block;background:#fff;border:1px solid ' + (code === 'OTHER' ? '#FCD34D' : '#E9D5FF') + ';border-radius:6px;padding:1px 7px;margin:2px;font-size:10.5px;color:#1E293B">' + _stEsc(n.name) + ' <span style="color:#64748B;font-weight:700">' + Number(n.wt_g).toLocaleString(undefined, { maximumFractionDigits: 0 }) + ' g</span></span>'; }).join('');
  panel.innerHTML = '<div data-testid="st-ptype-preview-' + code + '" style="margin-top:6px;padding:7px 9px;background:' + (code === 'OTHER' ? '#FFFBEB' : '#fff') + ';border:1px dashed ' + (code === 'OTHER' ? '#FCD34D' : '#C4B5FD') + ';border-radius:8px">'
    + '<div style="font-size:10.5px;font-weight:800;color:' + (code === 'OTHER' ? '#92400E' : '#5B21B6') + ';margin-bottom:3px">' + _stEsc(t.label) + ' — ' + t.count + ' product name' + (t.count === 1 ? '' : 's') + ' · ' + Number(t.wt_g).toLocaleString(undefined, { maximumFractionDigits: 0 }) + ' g in the latest uploads' + (code === 'OTHER' ? ' · <i>nothing catches these — add a type below with one of these words to pull them out</i>' : '') + '</div>'
    + (rows || '<span style="font-size:10.5px;color:#94A3B8">No product in the latest uploads lands here' + (code === 'OTHER' ? ' — every name is typed.' : '.') + '</span>') + '</div>';
}
function _stPtypesEditorHtml() {
  const all = _stProductTypes();
  const builtins = all.filter(function (t) { return t.builtin && t.code !== 'OTHER'; });
  const chip = function (t, other) {
    return '<span data-testid="st-ptype-chip-' + t.code + '" data-code="' + t.code + '" onclick="_stPtypeShowNames(\'' + t.code + '\')" title="' + (other ? 'Product names no type catches' : 'Words: ' + (t.keywords || []).join(', ') + ' — click to see the real product names it catches') + '" style="display:inline-block;background:#fff;border:1px solid #E9D5FF;border-radius:999px;padding:0 7px;font-weight:700;color:#5B21B6;margin:1px 2px;cursor:pointer">' + t.label + '<span class="st-ptype-chip-count" style="font-weight:600;color:#94A3B8"></span></span>';
  };
  return '<div data-testid="st-ptypes-editor" style="margin:0 0 12px;padding:9px 12px;background:#FAF5FF;border:1px solid #E9D5FF;border-radius:9px">'
    + '<div style="font-size:11px;font-weight:800;color:#6D28D9;margin-bottom:4px"><i class="fas fa-tags" style="margin-right:4px"></i>Product types</div>'
    + '<div style="font-size:10.5px;color:#64748B;line-height:1.5;margin-bottom:6px">A piece is typed by words in its product name. Click a type to see the real product names it catches (latest upload per store, grams). Built-in: ' + builtins.map(function (t) { return chip(t, false); }).join('') + ' · anything else lands in ' + chip({ code: 'OTHER', label: 'Other' }, true) + '. Need Anklet-style extras not covered? Add a type below with the words that appear in those product names (e.g. <i>Mogappu</i> → MOGAPPU, MUGAPPU) — the matches preview live as you type.</div>'
    + '<div id="st-ptype-preview-panel"></div>'
    + '<div id="st-ptypes-rows"></div>'
    + '<button type="button" onclick="_stPtypeAdd()" data-testid="st-ptype-add" style="margin-top:4px;padding:5px 10px;border:1px dashed #A78BFA;border-radius:6px;background:#fff;color:#6D28D9;font-weight:700;font-size:11px;cursor:pointer"><i class="fas fa-plus" style="margin-right:4px"></i>Add a product type</button>'
    + '</div>';
}
function _stPtypesRenderRows() {
  const box = document.getElementById('st-ptypes-rows'); if (!box) return;
  box.innerHTML = (_stPtypeDraft || []).map(function (t, i) {
    return '<div style="display:flex;gap:6px;align-items:center;margin-top:4px" data-testid="st-ptype-row-' + i + '">'
      + '<input data-testid="st-ptype-label-' + i + '" value="' + _stEsc(t.label || '') + '" placeholder="Type name (e.g. Anklet)" oninput="_stPtypeDraft[' + i + '].label=this.value" style="width:150px;padding:6px 8px;border:1px solid #DDD6FE;border-radius:6px;font-size:12px;font-weight:700;color:#1A1A2E;background:#fff">'
      + '<input data-testid="st-ptype-keywords-' + i + '" value="' + _stEsc((t.keywords || []).join(', ')) + '" placeholder="Words in the product name, comma-separated (ANKLET, PAYAL)" oninput="_stPtypeDraft[' + i + '].keywords=this.value.split(\',\').map(function(x){return x.trim();}).filter(Boolean);_stPtypeLiveRefresh(' + i + ')" style="flex:1;padding:6px 8px;border:1px solid #DDD6FE;border-radius:6px;font-size:12px;color:#1A1A2E;background:#fff">'
      + '<button type="button" data-testid="st-ptype-remove-' + i + '" onclick="_stPtypeRemove(' + i + ')" title="Remove this type" style="border:1px solid #FECACA;background:#FEF2F2;color:#B91C1C;border-radius:6px;padding:5px 8px;cursor:pointer;font-size:11px"><i class="fas fa-trash"></i></button>'
      + '</div>' + _stPtypeLivePreview(t, i);
  }).join('');
}
function _stPtypeLivePreview(t, i) {
  if (!_stPtypePreview || !(t.keywords || []).length) return '<div data-testid="st-ptype-live-' + i + '" style="font-size:10px;color:#94A3B8;margin:2px 0 0 4px">' + (_stPtypePreview ? 'Type one or more words to see which product names this will catch.' : '') + '</div>';
  const hits = (_stPtypePreview.names || []).filter(function (n) { return _stMatchKeywords(n.name, t.keywords); });
  const builtinHits = hits.filter(function (n) { return n.type !== 'OTHER'; });
  return '<div data-testid="st-ptype-live-' + i + '" style="font-size:10px;margin:2px 0 0 4px;color:' + (hits.length ? '#15803D' : '#B45309') + '">'
    + (hits.length ? '<i class="fas fa-check" style="margin-right:3px"></i>Catches ' + hits.length + ' product name' + (hits.length === 1 ? '' : 's') + ': ' + hits.slice(0, 12).map(function (n) { return '<b>' + _stEsc(n.name) + '</b>' + (n.type !== 'OTHER' ? ' <i style="color:#B45309">(now ' + _stEsc(((_stProductTypes().find(function (x) { return x.code === n.type; }) || {}).label || n.type)) + ')</i>' : ''); }).join(', ') + (hits.length > 12 ? ' …' : '') + (builtinHits.length ? ' — custom types win over built-ins, so those move here.' : '')
      : '<i class="fas fa-triangle-exclamation" style="margin-right:3px"></i>No product name in the latest uploads contains these words — check the spelling against the names under <b>Other</b>.')
    + '</div>';
}
function _stEsc(v) { return String(v).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'); }
function _stPtypeLiveRefresh(i) {
  const el = document.querySelector('[data-testid="st-ptype-live-' + i + '"]'); if (!el) return;
  const tmp = document.createElement('div'); tmp.innerHTML = _stPtypeLivePreview(_stPtypeDraft[i] || {}, i);
  el.replaceWith(tmp.firstChild);
}
function _stPtypeAdd() { _stPtypeDraft = _stPtypeDraft || []; if (_stPtypeDraft.length >= 20) return; _stPtypeDraft.push({ label: '', keywords: [] }); _stPtypesRenderRows(); const el = document.querySelector('[data-testid="st-ptype-label-' + (_stPtypeDraft.length - 1) + '"]'); if (el) el.focus(); }
function _stPtypeRemove(i) { _stPtypeDraft.splice(i, 1); _stPtypesRenderRows(); }
// pt.162 — Copy Targets helpers (operate on the grid .st-tgt-input cells).
function _stTgtInput(branch, code) { return document.querySelector('.st-tgt-input[data-branch="' + branch + '"][data-code="' + code + '"]'); }
function _stCopyTargets() {
  const from = (document.getElementById('st-copy-from') || {}).value, to = (document.getElementById('st-copy-to') || {}).value;
  if (!from || !to || from === to) return;
  _STV_CATS.forEach(function (c) { const s = _stTgtInput(from, c[0]), d = _stTgtInput(to, c[0]); if (s && d) d.value = s.value; });
}
function _stCopyTargetsAll() {
  const from = (document.getElementById('st-copy-from') || {}).value; if (!from) return;
  document.querySelectorAll('.st-tgt-input').forEach(function (d) {
    const s = _stTgtInput(from, d.getAttribute('data-code'));
    if (s && d.getAttribute('data-branch') !== from) d.value = s.value;
  });
}
function _stCopyCategoryAcross() {
  const from = (document.getElementById('st-copy-from') || {}).value, code = (document.getElementById('st-copy-cat') || {}).value;
  if (!from || !code) return;
  const s = _stTgtInput(from, code); if (!s) return;
  document.querySelectorAll('.st-tgt-input[data-code="' + code + '"]').forEach(function (d) { if (d.getAttribute('data-branch') !== from) d.value = s.value; });
}
// pt.163 — Set All Stores: fill a company-wide target per category across all stores.
function _stSetAllStores() {
  document.querySelectorAll('.st-setall-input').forEach(function (src) {
    const v = (src.value || '').trim(); if (v === '') return;
    const code = src.getAttribute('data-code');
    document.querySelectorAll('.st-tgt-input[data-code="' + code + '"]').forEach(function (d) { d.value = v; });
  });
}
// pt.171 — Proposed Stock grid builder (grid + "Set Proposals" bulk-fill tools).
function _stPropBlockHtml(cfg) {
  const step = cfg.valueMode ? '1' : '0.1';
  const head = cfg.cats.map(function (c) {
    return '<th style="padding:6px 8px;font-size:9px;color:' + cfg.headColor + ';text-align:center;white-space:nowrap">' + c[1] + ' <span style="color:#94A3B8;font-weight:600">(' + cfg.unitFn(c[0]) + ')</span></th>';
  }).join('');
  const rows = cfg.branches.length ? cfg.branches.map(function (br) {
    const cells = cfg.cats.map(function (c) {
      const v = (cfg.bp[br] && cfg.bp[br][c[0]] !== undefined) ? cfg.bp[br][c[0]] : '';
      return '<td style="padding:3px 4px"><input class="' + cfg.inputCls + '" data-testid="' + cfg.testPrefix + '-' + br + '-' + c[0] + '" data-branch="' + br + '" data-code="' + c[0] + '" type="number" step="' + step + '" min="0" value="' + v + '" style="width:88px;box-sizing:border-box;padding:6px 6px;border:1px solid ' + cfg.inputBorder + ';border-radius:7px;font-size:12px;font-weight:700;color:' + cfg.inputColor + ';background:' + cfg.inputBg + ';text-align:right"></td>';
    }).join('');
    return '<tr><td style="padding:4px 8px;font-size:11px;font-weight:800;color:#1A1A2E;white-space:nowrap;position:sticky;left:0;background:#fff">' + br + '</td>' + cells + '</tr>';
  }).join('') : '<tr><td colspan="' + (cfg.cats.length + 1) + '" style="padding:10px;color:#94A3B8;font-size:12px">No branches with data yet — upload stock first.</td></tr>';
  const grid = '<div style="overflow:auto;max-height:200px;border:1px solid ' + cfg.border + ';border-radius:10px"><table style="border-collapse:collapse;font-size:12px"><thead><tr style="background:' + cfg.headBg + '"><th style="padding:6px 8px;position:sticky;left:0;background:' + cfg.headBg + ';font-size:9px;color:' + cfg.headColor + ';text-align:left">STORE</th>' + head + '</tr></thead><tbody>' + rows + '</tbody></table></div>';
  if (!cfg.branches.length) return grid;
  const setall = cfg.cats.map(function (c) {
    return '<span style="display:inline-flex;flex-direction:column;font-size:8px;color:' + cfg.headColor + ';font-weight:700"><span>' + c[1].toUpperCase() + ' (' + cfg.unitFn(c[0]) + ')</span><input class="' + cfg.setallCls + '" data-testid="' + cfg.setallCls + '-' + c[0] + '" data-code="' + c[0] + '" type="number" step="' + step + '" min="0" style="width:74px;padding:5px;border:1px solid ' + cfg.inputBorder + ';border-radius:6px;font-size:11px;background:' + cfg.inputBg + '"></span>';
  }).join('');
  const tools = '<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:11px;color:#475569">'
    + '<b style="color:' + cfg.headColor + '"><i class="fas fa-wand-magic-sparkles" style="margin-right:4px"></i>Set every store</b>'
    + setall
    + '<button type="button" onclick="_stPropSetAll(\'' + cfg.inputCls + '\',\'' + cfg.setallCls + '\')" data-testid="' + cfg.setallCls + '-btn" style="padding:5px 10px;border:none;border-radius:6px;background:' + cfg.headColor + ';color:#fff;font-weight:800;font-size:11px;cursor:pointer">Apply to all</button>'
    + '<span style="width:100%;height:0"></span>'
    + '<i class="fas fa-copy" style="color:' + cfg.headColor + '"></i><b>Copy</b>'
    + '<select id="' + cfg.fromId + '" data-testid="' + cfg.fromId + '" style="padding:5px 8px;border:1px solid #E2E8F0;border-radius:6px;font-size:11px">' + cfg.branches.map(function (x) { return '<option value="' + x + '">' + x + '</option>'; }).join('') + '</select>'
    + '<span>➜ all stores</span>'
    + '<button type="button" onclick="_stPropCopyAll(\'' + cfg.inputCls + '\',\'' + cfg.fromId + '\')" data-testid="' + cfg.fromId + '-btn" style="padding:5px 10px;border:1px solid ' + cfg.headColor + ';border-radius:6px;background:#fff;color:' + cfg.headColor + ';font-weight:700;font-size:11px;cursor:pointer">Copy source ➜ all</button>'
    + '</div>';
  return grid + tools;
}
// pt.171 — bulk-fill a proposal per category across every store.
function _stPropSetAll(inputCls, setallCls) {
  document.querySelectorAll('.' + setallCls).forEach(function (src) {
    const v = (src.value || '').trim(); if (v === '') return;
    const code = src.getAttribute('data-code');
    document.querySelectorAll('.' + inputCls + '[data-code="' + code + '"]').forEach(function (d) { d.value = v; });
  });
}
// pt.171 — copy one store's whole proposal row to every other store.
function _stPropCopyAll(inputCls, fromSelId) {
  const from = (document.getElementById(fromSelId) || {}).value; if (!from) return;
  document.querySelectorAll('.' + inputCls).forEach(function (d) {
    if (d.getAttribute('data-branch') === from) return;
    const code = d.getAttribute('data-code');
    const s = document.querySelector('.' + inputCls + '[data-branch="' + from + '"][data-code="' + code + '"]');
    if (s) d.value = s.value;
  });
}
// pt.184 — Proposal Copy Everywhere: copy one store's FULL proposal set across
// BOTH grids (weight/carat + AED value) to every other branch in one click.
function _stPropCopyAllBoth(fromSelId) {
  const from = (document.getElementById(fromSelId) || {}).value; if (!from) return;
  let n = 0;
  ['st-prop-input', 'st-propval-input'].forEach(function (cls) {
    document.querySelectorAll('.' + cls).forEach(function (d) {
      if (d.getAttribute('data-branch') === from) return;
      const code = d.getAttribute('data-code');
      const s = document.querySelector('.' + cls + '[data-branch="' + from + '"][data-code="' + code + '"]');
      if (s) { d.value = s.value; n++; }
    });
  });
  if (typeof showToast === 'function') showToast("Copied " + from + "'s proposals (weight + value) to every branch — review, then Save.");
}
// pt.163 — apply the current store's product-type targets to every store.
function _stTypeApplyAll() {
  const br = (document.getElementById('st-type-store') || {}).value;
  const code = (document.getElementById('st-type-cat') || {}).value;
  if (!br || !code) return;
  const src = JSON.parse(JSON.stringify(((_stTypeDraft[br] || {})[code]) || {}));
  const srcK = JSON.parse(JSON.stringify(((_stTypeKaratDraft[br] || {})[code]) || {}));  // pt.227
  _stAllBranches().forEach(function (b2) {
    _stTypeDraft[b2] = _stTypeDraft[b2] || {};
    _stTypeDraft[b2][code] = JSON.parse(JSON.stringify(src));
    _stTypeKaratDraft[b2] = _stTypeKaratDraft[b2] || {};
    _stTypeKaratDraft[b2][code] = JSON.parse(JSON.stringify(srcK));
  });
  _stRenderTypeEditor();
}
// pt.162 — Product-type target editor (backed by _stTypeDraft).
function _stRenderTypeEditor() {
  const box = document.getElementById('st-type-editor'); if (!box) return;
  const br = (document.getElementById('st-type-store') || {}).value;
  const code = (document.getElementById('st-type-cat') || {}).value;
  if (!br || !code) { box.innerHTML = '<span style="font-size:11px;color:#94A3B8">No store.</span>'; return; }
  const cur = ((_stTypeDraft[br] || {})[code]) || {};
  const karCur = ((_stTypeKaratDraft[br] || {})[code]) || {};  // pt.227
  _stPtypesRenderRows();  // pt.347
  box.innerHTML = _stKaratPresetHtml(code) + _stPtypesForCategory(code).map(function (t) { return [t.code, t.label]; }).map(function (p) {
    const v = (cur[p[0]] !== undefined && cur[p[0]] !== null) ? cur[p[0]] : '';
    // pt.227 — data-driven karats for this store×category×type (∪ any already-set)
    const karats = _stvKaratsFor(br, code, p[0], karCur[p[0]] || {});
    const karInputs = karats.map(function (kar) {
      const kobj = karCur[p[0]] || {};
      const kv = (kobj[kar] !== undefined && kobj[kar] !== null) ? kobj[kar] : '';
      return '<div style="display:flex;align-items:center;gap:5px;margin-top:3px"><span style="font-size:9px;font-weight:800;color:#0369A1;width:36px;flex:none">' + kar + '</span><input class="st-typekarat-input" data-testid="st-typekarat-input-' + p[0] + '-' + kar + '" data-type="' + p[0] + '" data-karat="' + kar + '" oninput="_stTypeKaratDraftSet(this)" type="number" step="0.1" min="0" value="' + kv + '" placeholder="—" style="width:100%;box-sizing:border-box;padding:4px 6px;border:1px solid #BAE6FD;border-radius:6px;font-size:11px;font-weight:700;color:#075985;background:#F0F9FF"><button type="button" data-testid="st-typekarat-all-' + p[0] + '-' + kar + '" onclick="_stTypeKaratApplyAll(\'' + p[0] + '\',\'' + kar + '\')" title="Apply this ' + kar + ' ' + p[1] + ' target to EVERY store (same category)" style="flex:none;padding:4px 6px;border:1px solid #BAE6FD;border-radius:6px;background:#E0F2FE;color:#0369A1;font-size:9px;font-weight:800;cursor:pointer"><i class="fas fa-arrows-turn-to-dots"></i></button></div>';
    }).join('');
    const karBlock = karats.length
      ? '<div style="margin-top:6px;padding-top:6px;border-top:1px dashed #E9D5FF"><div style="font-size:8px;font-weight:800;color:#0369A1;letter-spacing:.3px;margin-bottom:2px">BY KARAT</div>' + karInputs + '</div>'
      : '<div style="margin-top:6px;font-size:8.5px;color:#CBD5E1">No karat for this line</div>';
    return '<div style="width:132px;border:1px solid #F1E9FF;border-radius:9px;padding:8px;background:#FCFAFF"><div style="font-size:9px;font-weight:800;color:#7C3AED;margin-bottom:3px">' + p[1].toUpperCase() + '</div><input class="st-type-input" data-testid="st-type-input-' + p[0] + '" data-type="' + p[0] + '" oninput="_stTypeDraftSet(this)" type="number" step="0.1" min="0" value="' + v + '" placeholder="type target" style="width:100%;box-sizing:border-box;padding:6px 7px;border:1px solid #E2E8F0;border-radius:7px;font-size:12px;font-weight:700;color:#1A1A2E;background:#FAF5FF">' + karBlock + '</div>';
  }).join('');
}
// pt.348 — Karat Target Presets: one 22K/18K/14K (coins 24K/22K) set → every type × every store of the selected category.
let _stKaratPreset = {};          // {karat: value} typed in the preset row
let _stKaratPresetOverwrite = false;
function _stKaratPresetHtml(code) {
  const ks = _stFixedKarats(code);
  if (!ks.length) return '';
  const catLabel = ((_STV_CATS.find(function (c) { return c[0] === code; }) || [])[1]) || code;
  return '<div data-testid="st-karat-preset" style="width:100%;display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:9px 12px;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:9px;font-size:11px;color:#075985;margin-bottom:4px">'
    + '<b><i class="fas fa-wand-magic-sparkles" style="margin-right:4px"></i>Karat preset for ' + catLabel + '</b>'
    + ks.map(function (k) { const v = (_stKaratPreset[k] !== undefined && _stKaratPreset[k] !== null) ? _stKaratPreset[k] : ''; return '<span style="display:inline-flex;align-items:center;gap:4px"><span style="font-weight:800">' + k + '</span><input data-testid="st-karat-preset-' + k + '" type="number" step="0.1" min="0" value="' + v + '" placeholder="—" oninput="_stKaratPreset[\'' + k + '\']=this.value" style="width:62px;padding:5px 6px;border:1px solid #BAE6FD;border-radius:6px;font-size:11px;font-weight:700;color:#075985;background:#fff"></span>'; }).join('')
    + '<label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;margin-left:4px"><input type="checkbox" data-testid="st-karat-preset-overwrite" ' + (_stKaratPresetOverwrite ? 'checked' : '') + ' onchange="_stKaratPresetOverwrite=this.checked">Overwrite boxes that already have a value</label>'
    + '<button type="button" data-testid="st-karat-preset-apply" onclick="_stKaratPresetApply()" style="padding:6px 12px;border:none;border-radius:6px;background:#0369A1;color:#fff;font-weight:800;font-size:11px;cursor:pointer"><i class="fas fa-arrows-turn-to-dots" style="margin-right:4px"></i>Apply to every type &amp; every store</button>'
    + '<span data-testid="st-karat-preset-note" style="font-size:10px;color:#0369A1;width:100%">Type the ' + ks.join(' / ') + ' targets once → every product type in ' + catLabel + ' at every store. Unticked = only blank boxes are filled (what you already typed stays). Then <b>Save</b>.</span>'
    + '</div>';
}
function _stKaratPresetApply() {
  const code = (document.getElementById('st-type-cat') || {}).value;
  if (!code) return;
  const vals = {};
  _stFixedKarats(code).forEach(function (k) { const n = parseFloat(_stKaratPreset[k]); if (!isNaN(n) && n > 0) vals[k] = n; });
  const note = document.querySelector('[data-testid="st-karat-preset-note"]');
  if (!Object.keys(vals).length) { if (note) { note.textContent = 'Type at least one karat target first.'; note.style.color = '#B91C1C'; } return; }
  const types = _stPtypesForCategory(code).map(function (t) { return t.code; });
  const stores = _stAllBranches();
  let filled = 0, kept = 0;
  stores.forEach(function (b) {
    _stTypeKaratDraft[b] = _stTypeKaratDraft[b] || {};
    _stTypeKaratDraft[b][code] = _stTypeKaratDraft[b][code] || {};
    types.forEach(function (t) {
      _stTypeKaratDraft[b][code][t] = _stTypeKaratDraft[b][code][t] || {};
      Object.keys(vals).forEach(function (k) {
        const has = _stTypeKaratDraft[b][code][t][k] !== undefined && _stTypeKaratDraft[b][code][t][k] !== null;
        if (has && !_stKaratPresetOverwrite) { kept++; return; }
        _stTypeKaratDraft[b][code][t][k] = vals[k]; filled++;
      });
    });
  });
  _stRenderTypeEditor();
  const n2 = document.querySelector('[data-testid="st-karat-preset-note"]');
  if (n2) { n2.innerHTML = '<i class="fas fa-check" style="margin-right:3px"></i>Filled <b>' + filled + '</b> karat box' + (filled === 1 ? '' : 'es') + ' across ' + types.length + ' types × ' + stores.length + ' store' + (stores.length === 1 ? '' : 's') + (kept ? ' — ' + kept + ' already-set box' + (kept === 1 ? '' : 'es') + ' kept' : '') + '. Review, then <b>Save goals &amp; targets</b>.'; n2.style.color = '#15803D'; }
}
// pt.227 — karats present (with stock/sales) for a store×category×type, unioned
// with any karats already set in the draft, sorted 24K→9K then PT950/OTHER.
function _stvKaratsFor(branch, code, type, existing) {
  const set = {};
  // pt.347 — fixed boxes per category (jewellery 22K/18K/14K · coins 24K/22K), stock or not; Platinum stays data-driven
  const fixed = _stFixedKarats(code);
  fixed.forEach(function (k) { set[k] = 1; });
  const brs = fixed.length ? [] : ((_stv_data && _stv_data.branches) || []);
  const b = brs.find(function (x) { return x.branch === branch; });
  if (b) {
    (b.categories || []).forEach(function (c) {
      if (c.code !== code) return;
      (c.types || []).forEach(function (t) {
        if (t.type !== type) return;
        (t.karats || []).forEach(function (k) { if (k.karat) set[k.karat] = 1; });
      });
    });
  }
  Object.keys(existing || {}).forEach(function (k) { set[k] = 1; });
  return Object.keys(set).sort(_stKaratSort);
}
function _stKaratSort(a, b) {
  const ma = /^(\d+)K$/.exec(a), mb = /^(\d+)K$/.exec(b);
  if (ma && mb) return parseInt(mb[1], 10) - parseInt(ma[1], 10);
  if (ma) return -1;
  if (mb) return 1;
  return a < b ? -1 : (a > b ? 1 : 0);
}
function _stTypeKaratDraftSet(el) {
  const br = (document.getElementById('st-type-store') || {}).value;
  const code = (document.getElementById('st-type-cat') || {}).value;
  const type = el.getAttribute('data-type');
  const kar = el.getAttribute('data-karat');
  if (!br || !code || !type || !kar) return;
  const v = (el.value || '').trim();
  _stTypeKaratDraft[br] = _stTypeKaratDraft[br] || {};
  _stTypeKaratDraft[br][code] = _stTypeKaratDraft[br][code] || {};
  _stTypeKaratDraft[br][code][type] = _stTypeKaratDraft[br][code][type] || {};
  if (v === '' || parseFloat(v) <= 0 || isNaN(parseFloat(v))) { delete _stTypeKaratDraft[br][code][type][kar]; }
  else { _stTypeKaratDraft[br][code][type][kar] = parseFloat(v); }
}
// pt.227 — Karat Bulk-Fill: push one karat's target to EVERY store (same cat+type).
function _stTypeKaratApplyAll(type, karat) {
  const br = (document.getElementById('st-type-store') || {}).value;
  const code = (document.getElementById('st-type-cat') || {}).value;
  if (!br || !code || !type || !karat) return;
  const v = (((_stTypeKaratDraft[br] || {})[code] || {})[type] || {})[karat];
  _stAllBranches().forEach(function (b2) {
    _stTypeKaratDraft[b2] = _stTypeKaratDraft[b2] || {};
    _stTypeKaratDraft[b2][code] = _stTypeKaratDraft[b2][code] || {};
    _stTypeKaratDraft[b2][code][type] = _stTypeKaratDraft[b2][code][type] || {};
    if (v === undefined || v === null || v === '') { delete _stTypeKaratDraft[b2][code][type][karat]; }
    else { _stTypeKaratDraft[b2][code][type][karat] = v; }
  });
  _stRenderTypeEditor();
  const el = document.getElementById('st-type-editor');
  if (el) {
    const note = document.createElement('div');
    note.setAttribute('data-testid', 'st-typekarat-all-note');
    note.style.cssText = 'font-size:10px;font-weight:800;color:#0369A1;margin-top:6px';
    note.textContent = (v === undefined || v === null || v === '' ? 'Cleared' : 'Applied ' + v + '×') + ' — ' + karat + ' ' + type + ' target across all stores.';
    el.parentNode.insertBefore(note, el.nextSibling);
    setTimeout(function () { if (note && note.parentNode) note.parentNode.removeChild(note); }, 3500);
  }
}
function _stTypeDraftSet(el) {
  const br = (document.getElementById('st-type-store') || {}).value;
  const code = (document.getElementById('st-type-cat') || {}).value;
  const type = el.getAttribute('data-type');
  if (!br || !code || !type) return;
  const v = (el.value || '').trim();
  _stTypeDraft[br] = _stTypeDraft[br] || {};
  _stTypeDraft[br][code] = _stTypeDraft[br][code] || {};
  if (v === '' || parseFloat(v) <= 0 || isNaN(parseFloat(v))) { delete _stTypeDraft[br][code][type]; }
  else { _stTypeDraft[br][code][type] = parseFloat(v); }
}
function _stCloseGoals() { const w = document.getElementById('st-goals-overlay'); if (w) w.remove(); }
async function _stSaveGoals() {
  const j = parseFloat((document.getElementById('st-goal-jewellery') || {}).value);
  const c = parseFloat((document.getElementById('st-goal-coins') || {}).value);
  const dm = parseFloat((document.getElementById('st-goal-diamond') || {}).value);
  const raw = ((document.getElementById('st-goal-diarate') || {}).value || '').trim();
  const dr = raw === '' ? 0 : parseFloat(raw);
  const vg = parseFloat((document.getElementById('st-goal-vgreen') || {}).value);
  const va = parseFloat((document.getElementById('st-goal-vamber') || {}).value);
  const wg = parseFloat((document.getElementById('st-goal-wgreen') || {}).value);
  const wa = parseFloat((document.getElementById('st-goal-wamber') || {}).value);
  const err = document.getElementById('st-goals-err');
  for (const v of [j, c, dm]) { if (isNaN(v) || v <= 0 || v > 100) { if (err) err.textContent = 'Each turn goal must be a number between 0 and 100.'; return; } }
  for (const v of [vg, va, wg, wa]) { if (isNaN(v) || v <= 0) { if (err) err.textContent = 'Each health cutoff must be a positive number.'; return; } }
  if (va >= vg) { if (err) err.textContent = 'Studded amber must be below green.'; return; }
  if (wa >= wg) { if (err) err.textContent = 'Gold amber must be below green.'; return; }
  if (raw !== '' && (isNaN(dr) || dr < 0)) { if (err) err.textContent = 'Diamond value must be 0 (auto) or a positive number.'; return; }
  // collect per-store targets + diff thresholds
  const branch_targets = {};
  document.querySelectorAll('.st-tgt-input').forEach(function (el) {
    const v = (el.value || '').trim();
    if (v === '') return;
    const num = parseFloat(v); if (isNaN(num) || num <= 0) return;
    const br = el.getAttribute('data-branch'), code = el.getAttribute('data-code');
    (branch_targets[br] = branch_targets[br] || {})[code] = num;
  });
  const diff_thresholds = {};
  document.querySelectorAll('.st-diff-input').forEach(function (el) {
    const v = (el.value || '').trim(); if (v === '') return;
    const num = parseFloat(v); if (isNaN(num) || num <= 0) return;
    diff_thresholds[el.getAttribute('data-code')] = num;
  });
  // pt.169 — per-store proposed stock (grams / carat)
  const branch_proposal = {};
  document.querySelectorAll('.st-prop-input').forEach(function (el) {
    const v = (el.value || '').trim(); if (v === '') return;
    const num = parseFloat(v); if (isNaN(num) || num <= 0) return;
    const br = el.getAttribute('data-branch'), code = el.getAttribute('data-code');
    (branch_proposal[br] = branch_proposal[br] || {})[code] = num;
  });
  // pt.171 — per-store proposed stock VALUE (AED, studded lines)
  const branch_proposal_val = {};
  document.querySelectorAll('.st-propval-input').forEach(function (el) {
    const v = (el.value || '').trim(); if (v === '') return;
    const num = parseFloat(v); if (isNaN(num) || num <= 0) return;
    const br = el.getAttribute('data-branch'), code = el.getAttribute('data-code');
    (branch_proposal_val[br] = branch_proposal_val[br] || {})[code] = num;
  });
  const overRaw = ((document.getElementById('st-overstock-pct') || {}).value || '').trim();
  const overstock_pct = overRaw === '' ? 25 : parseFloat(overRaw);
  if (isNaN(overstock_pct) || overstock_pct <= 0) { if (err) err.textContent = 'Overstock % must be a positive number.'; return; }
  const diffGlobalRaw = ((document.getElementById('st-diff-global') || {}).value || '').trim();
  const diff_amber_pct = diffGlobalRaw === '' ? 10 : parseFloat(diffGlobalRaw);
  if (isNaN(diff_amber_pct) || diff_amber_pct <= 0) { if (err) err.textContent = 'Global diff % must be a positive number.'; return; }
  const oldDaysRaw = ((document.getElementById('st-old-days') || {}).value || '').trim();
  const old_stock_days = oldDaysRaw === '' ? 90 : parseFloat(oldDaysRaw);
  if (isNaN(old_stock_days) || old_stock_days < 1) { if (err) err.textContent = 'Old-stock days must be at least 1.'; return; }
  const btn = document.getElementById('st-goals-save-btn');
  if (btn) { btn.disabled = true; btn.textContent = 'Saving…'; }
  try {
    const saveId = 'sv-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8);   // pt.349 — one history entry per save
    const params = new URLSearchParams({ employee_id: _stEid(), jewellery_turn: j, coins_turn: c, diamond_turn: dm, diamond_aed_per_ct: dr, value_turn_green: vg, value_turn_amber: va, weight_turn_green: wg, weight_turn_amber: wa, old_stock_days: old_stock_days, save_id: saveId });
    const r = await fetch(API + '/sales-dashboard/stock-turn/settings?' + params.toString(), { method: 'PUT' });
    if (!r.ok) { const jd = await r.json().catch(() => ({})); throw new Error(jd.detail || ('HTTP ' + r.status)); }
    const r2 = await fetch(API + '/sales-dashboard/stock-turn/settings/targets?employee_id=' + encodeURIComponent(_stEid()), {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ branch_targets: branch_targets, branch_type_targets: _stTypeDraft, branch_type_karat_targets: _stTypeKaratDraft, custom_product_types: (_stPtypeDraft || []).filter(function (t) { return (t.label || '').trim() || (t.keywords || []).length; }), trailing_digest: _stDigestCollect(), save_id: saveId, source: 'portal', diff_amber_pct: diff_amber_pct, diff_thresholds: diff_thresholds, branch_proposal: branch_proposal, branch_proposal_val: branch_proposal_val, overstock_pct: overstock_pct }),
    });
    if (!r2.ok) { const jd = await r2.json().catch(() => ({})); throw new Error(jd.detail || ('HTTP ' + r2.status)); }
    _st_settings = await r2.json();
    _stCloseGoals();
    if (_st_valueMode) { _stvLoad(); } else { _stLoad(); }
  } catch (e) {
    if (err) err.textContent = 'Could not save: ' + e.message;
    if (btn) { btn.disabled = false; btn.textContent = 'Save goals & targets'; }
  }
}
