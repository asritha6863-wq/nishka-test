// ========== ZERO-MAKING INCENTIVE EXEMPT BARCODES ==========
// Manage the barcodes whose making + stone cost is EXCLUDED from the SALESMAN's
// incentive GP (below-cost "zero making" promotional offers), and a Promotion
// Expense report showing how much GP the company absorbed on those pieces.
// Backed by /api/incentive-exemptions/* — RBAC: SuperAdmin / HR / Directors.

let _exBarcodes = [];
let _exReport = null;
let _exThreshold = 90;
let _exLog = [];
let _exLastAllTime = false;

function _exMoney(v){ return (Number(v)||0).toLocaleString('en-AE',{minimumFractionDigits:2,maximumFractionDigits:2}); }
function _exNum(v){ return (Number(v)||0).toLocaleString('en-AE'); }
function _exWt(v){ return (Number(v)||0).toLocaleString('en-AE',{minimumFractionDigits:3,maximumFractionDigits:3}); }
function _exPct(v){ return (v==null) ? 'n/a' : (Number(v)||0).toLocaleString('en-AE',{minimumFractionDigits:2,maximumFractionDigits:2}) + '%'; }
function _exNegBadge(){ return ' <span style="display:inline-block;background:#fde2e2;color:#c0392b;font-size:10px;font-weight:700;padding:1px 6px;border-radius:8px;margin-left:6px" data-testid="ex-neg-gp-flag" title="This branch is running a negative store GP for the period">NEGATIVE GP</span>'; }
function _exEsc(s){ return String(s==null?'':s).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

async function renderIncentiveExemptions(c){
  c.innerHTML = '<div class="card"><p>Loading zero-making exemptions…</p></div>';
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id));
    if(!res.ok){ const e = await res.json().catch(()=>({})); throw new Error(e.detail || ('HTTP '+res.status)); }
    const data = await res.json();
    _exBarcodes = data.barcodes || [];
    try {
      const cRes = await fetch(API + '/incentive-exemptions/config?employee_id=' + encodeURIComponent(currentUser.employee_id));
      if(cRes.ok){ const cData = await cRes.json(); if(cData.zero_making_threshold_pct != null) _exThreshold = cData.zero_making_threshold_pct; }
    } catch(_){}
    try {
      const lRes = await fetch(API + '/incentive-exemptions/log?employee_id=' + encodeURIComponent(currentUser.employee_id) + '&limit=100');
      if(lRes.ok){ const lData = await lRes.json(); _exLog = lData.log || []; }
    } catch(_){}
    _renderExUI(c);
  } catch(e){
    c.innerHTML = '<div class="card"><h3 style="color:#C62828">Error</h3><p>'+_exEsc(e.message)+'</p>'
      + '<p style="color:#666;font-size:13px">Zero-Making Exemptions is restricted to SuperAdmin / HR / Directors.</p></div>';
  }
}

function _renderExUI(c){
  const now = new Date();
  const MN = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  let monthOpts = '', yearOpts = '';
  for(let m=1;m<=12;m++){ monthOpts += '<option value="'+m+'"'+(m===(now.getMonth()+1)?' selected':'')+'>'+MN[m-1]+'</option>'; }
  for(let y=now.getFullYear(); y>=now.getFullYear()-3; y--){ yearOpts += '<option value="'+y+'"'+(y===now.getFullYear()?' selected':'')+'>'+y+'</option>'; }

  const active = _exBarcodes.filter(b => b.active !== false);
  let html = '';

  // ---- Intro ----
  html += '<div class="card" data-testid="ex-intro">';
  html += '<h3 style="margin:0 0 6px;color:#2d6a4f">Zero-Making Exempt Barcodes</h3>';
  html += '<p style="margin:0;color:#666;font-size:13px">Barcodes added here are treated as <b>making cost = 0</b> and <b>stone cost = 0</b> in the '
        + '<b>salesman&rsquo;s incentive GP</b> only (Payout Sheet, Incentive Slips, Performance Review, Set-Targets and the staff My-Performance tile), '
        + 'so a below-cost promotional sale no longer unfairly reduces the salesman&rsquo;s incentive. The <b>true store GP on the Sales Dashboard is unaffected</b>. '
        + 'The cost the company absorbs is tracked below as <b>Promotion Expense</b>.</p>';
  html += '</div>';

  // ---- Auto-detect threshold ----
  html += '<div class="card" data-testid="ex-threshold-card">';
  html += '<h4 style="margin:0 0 6px;color:#B45309">Auto-detect zero-making (making discount %)</h4>';
  html += '<p style="margin:0 0 10px;color:#666;font-size:13px">Any <b>gold</b> piece whose making discount is at or above this % is auto-flagged as a zero-making candidate in the Promotion Expense report below. This is for <b>visibility only</b> &mdash; it does <b>not</b> protect the salesman&rsquo;s incentive GP until you add the barcode to the exempt list.</p>';
  html += '<label style="font-size:12px;color:#555">Threshold %</label> ';
  html += '<input id="ex-threshold-input" data-testid="ex-threshold-input" type="number" min="0" max="100" step="1" value="'+_exEsc(_exThreshold)+'" style="width:90px;padding:7px;border:1px solid #ddd;border-radius:6px;margin:0 8px">';
  html += '<button class="btn btn-primary" data-testid="ex-threshold-save" onclick="_exSaveThreshold()">Save threshold</button>';
  html += '<span id="ex-threshold-msg" style="margin-left:12px;font-size:13px"></span>';
  html += '</div>';

  // ---- Add barcodes ----
  html += '<div class="card" data-testid="ex-add-card">';
  html += '<h4 style="margin:0 0 10px">Add exempt barcode(s)</h4>';
  html += '<label style="font-size:12px;color:#555">Barcode(s) — one per line, or comma separated</label>';
  html += '<textarea id="ex-add-input" data-testid="ex-add-input" rows="3" placeholder="e.g. NK00002278, AN00000464" '
        + 'style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;margin:4px 0 10px;font-family:monospace"></textarea>';
  html += '<label style="font-size:12px;color:#555">Note (optional — reason / campaign)</label>';
  html += '<input id="ex-add-note" data-testid="ex-add-note" type="text" placeholder="e.g. Ramadan zero-making offer" '
        + 'style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;margin:4px 0 12px">';
  html += '<button class="btn btn-primary" data-testid="ex-add-btn" onclick="_exAdd()">Add to exempt list</button>';
  html += '<span id="ex-add-msg" style="margin-left:12px;font-size:13px"></span>';
  html += '</div>';

  // ---- Current list ----
  html += '<div class="card" data-testid="ex-list-card">';
  html += '<h4 style="margin:0 0 10px">Current exempt barcodes <span style="color:#2d6a4f">('+active.length+')</span></h4>';
  if(!active.length){
    html += '<p style="color:#888;font-size:13px">No exempt barcodes yet. Add a barcode above to exclude its making/stone cost from salesmen&rsquo;s incentive GP.</p>';
  } else {
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ex-list-table">';
    html += '<thead><tr style="background:#f6f6f6;text-align:left">'
          + '<th style="padding:8px">Barcode</th><th style="padding:8px">Note</th>'
          + '<th style="padding:8px">Added by</th><th style="padding:8px">On</th><th style="padding:8px"></th></tr></thead><tbody>';
    active.forEach(b => {
      html += '<tr style="border-top:1px solid #eee">'
        + '<td style="padding:8px;font-family:monospace;font-weight:600">'+_exEsc(b.barcode)+'</td>'
        + '<td style="padding:8px;color:#555">'+_exEsc(b.note||'—')+'</td>'
        + '<td style="padding:8px;color:#555">'+_exEsc(b.added_by_name||b.added_by||'—')+'</td>'
        + '<td style="padding:8px;color:#888">'+(b.created_at?_exEsc(fmtDate(b.created_at)):'—')+'</td>'
        + '<td style="padding:8px"><button class="btn btn-danger" style="padding:4px 10px;font-size:12px" '
        + 'data-testid="ex-remove-'+_exEsc(b.barcode)+'" onclick="_exRemove(\''+_exEsc(b.barcode)+'\')">Remove</button></td>'
        + '</tr>';
    });
    html += '</tbody></table>';
  }
  html += '</div>';

  // ---- Change log (who added / removed & when) ----
  html += '<div class="card" data-testid="ex-log-card">';
  html += '<h4 style="margin:0 0 4px;color:#334155">Exemption change log</h4>';
  html += '<p style="margin:0 0 10px;color:#666;font-size:13px">Full audit trail of every barcode added to or removed from the exempt list &mdash; who did it and when.</p>';
  if(!_exLog.length){
    html += '<p style="color:#888;font-size:13px" data-testid="ex-log-empty">No changes recorded yet.</p>';
  } else {
    const _activeSet = new Set((_exBarcodes||[]).map(b => (b.barcode||'')));
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ex-log-table">';
    html += '<thead><tr style="background:#f6f6f6;text-align:left">'
          + '<th style="padding:8px">When</th><th style="padding:8px">Action</th>'
          + '<th style="padding:8px">Barcode</th><th style="padding:8px">By</th><th style="padding:8px">Note</th><th style="padding:8px">Undo</th></tr></thead><tbody>';
    _exLog.forEach(l => {
      const removed = l.action === 'removed';
      const badge = '<span style="display:inline-block;background:'+(removed?'#FEE2E2':'#DCFCE7')+';color:'+(removed?'#B91C1C':'#166534')+';font-size:11px;font-weight:700;padding:2px 8px;border-radius:8px">'
        + (removed?'Removed':'Added') + '</span>';
      const canRestore = removed && !_activeSet.has(l.barcode);
      const undoCell = canRestore
        ? '<button class="btn" style="background:#166534;color:#fff;padding:3px 10px;font-size:12px;border:none;border-radius:6px;cursor:pointer" '
          + 'data-testid="ex-restore-'+_exEsc(l.barcode)+'" onclick="_exRestore(\''+_exEsc(l.barcode)+'\')">Restore</button>'
        : (removed ? '<span style="color:#94A3B8;font-size:11px">re-added</span>' : '—');
      html += '<tr style="border-top:1px solid #eee" data-testid="ex-log-row-'+_exEsc(l.barcode)+'-'+_exEsc(l.action)+'">'
        + '<td style="padding:8px;color:#888;white-space:nowrap">'+(l.at?_exEsc(fmtDate(l.at)):'—')+'</td>'
        + '<td style="padding:8px">'+badge+'</td>'
        + '<td style="padding:8px;font-family:monospace;font-weight:600">'+_exEsc(l.barcode)+'</td>'
        + '<td style="padding:8px;color:#555">'+_exEsc(l.by_name||l.by||'—')+'</td>'
        + '<td style="padding:8px;color:#888">'+_exEsc(l.note||'—')+'</td>'
        + '<td style="padding:8px">'+undoCell+'</td>'
        + '</tr>';
    });
    html += '</tbody></table>';
  }
  html += '</div>';
  html += '<div class="card" data-testid="ex-report-card">';
  html += '<h4 style="margin:0 0 4px;color:#C04365">Promotion Expenses (zero-making products)</h4>';
  html += '<p style="margin:0 0 12px;color:#666;font-size:13px">Total GP the company absorbed on exempt pieces = &Sigma; (making cost + stone cost). Shows how many products were given at zero-making and the detail per product.</p>';
  html += '<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:12px">';
  html += '<div><label style="font-size:12px;color:#555;display:block">Month</label>'
        + '<select id="ex-rep-month" data-testid="ex-rep-month" style="padding:7px;border:1px solid #ddd;border-radius:6px">'+monthOpts+'</select></div>';
  html += '<div><label style="font-size:12px;color:#555;display:block">Year</label>'
        + '<select id="ex-rep-year" data-testid="ex-rep-year" style="padding:7px;border:1px solid #ddd;border-radius:6px">'+yearOpts+'</select></div>';
  html += '<div><label style="font-size:12px;color:#555;display:block">Branch (optional)</label>'
        + '<input id="ex-rep-branch" data-testid="ex-rep-branch" type="text" placeholder="All branches" style="padding:7px;border:1px solid #ddd;border-radius:6px"></div>';
  html += '<label title="Include exempt pieces\' sales-return lines so a returned promo piece subtracts its give-away back out" '
        + 'style="font-size:12px;color:#555;display:flex;align-items:center;gap:6px;padding-bottom:8px;cursor:pointer">'
        + '<input id="ex-rep-net" data-testid="ex-rep-net" type="checkbox" onchange="_exLoadReport(_exLastAllTime)"> Net of returns</label>';
  html += '<button class="btn btn-primary" data-testid="ex-rep-load" onclick="_exLoadReport()">Load report</button>';
  html += '<button class="btn" data-testid="ex-rep-alltime" onclick="_exLoadReport(true)" style="background:#eee">All-time</button>';
  html += '</div>';
  html += '<div id="ex-report-out" data-testid="ex-report-out"></div>';
  html += '</div>';

  c.innerHTML = html;
}

async function _exAdd(){
  const inp = document.getElementById('ex-add-input');
  const note = document.getElementById('ex-add-note');
  const msg = document.getElementById('ex-add-msg');
  const val = (inp.value||'').trim();
  if(!val){ msg.innerHTML = '<span style="color:#C62828">Enter at least one barcode.</span>'; return; }
  msg.innerHTML = '<span style="color:#888">Adding…</span>';
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ barcodes: val, note: (note.value||'').trim() })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    msg.innerHTML = '<span style="color:#2d6a4f">Added '+(data.added||[]).length+' · skipped '+(data.skipped_already_present||[]).length+' already present.</span>';
    inp.value=''; note.value='';
    await renderIncentiveExemptions(document.getElementById('content'));
  } catch(e){ msg.innerHTML = '<span style="color:#C62828">'+_exEsc(e.message)+'</span>'; }
}

async function _exRemove(bc){
  if(!confirm('Remove '+bc+' from the exempt list? Its making/stone cost will penalise the salesman GP again.')) return;
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes/' + encodeURIComponent(bc) + '?employee_id=' + encodeURIComponent(currentUser.employee_id), { method:'DELETE' });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    await renderIncentiveExemptions(document.getElementById('content'));
  } catch(e){ alert('Remove failed: '+e.message); }
}

async function _exRestore(bc){
  if(!confirm('Restore '+bc+' to the exempt list? Its making/stone cost will be protected (added back to the salesman GP) again.')) return;
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ barcodes: bc, note: 'Restored from change log' })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    await renderIncentiveExemptions(document.getElementById('content'));
  } catch(e){ alert('Restore failed: '+e.message); }
}

async function _exLoadReport(allTime){
  _exLastAllTime = !!allTime;
  const out = document.getElementById('ex-report-out');
  out.innerHTML = '<p style="color:#888">Loading…</p>';
  let url = API + '/incentive-exemptions/promotion-expenses?employee_id=' + encodeURIComponent(currentUser.employee_id);
  if(!allTime){
    const m = document.getElementById('ex-rep-month').value;
    const y = document.getElementById('ex-rep-year').value;
    url += '&year='+y+'&month='+m;
  }
  const br = (document.getElementById('ex-rep-branch').value||'').trim();
  if(br) url += '&branch=' + encodeURIComponent(br);
  const netEl = document.getElementById('ex-rep-net');
  if(netEl && netEl.checked) url += '&net_of_returns=true';
  try {
    const res = await fetch(url);
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    _exReport = data;
    _renderExReport(out, data);
  } catch(e){ out.innerHTML = '<p style="color:#C62828">'+_exEsc(e.message)+'</p>'; }
}

function _renderExReport(out, d){
  const t = d.totals || {};
  const det = d.detected || {};
  const thr = d.threshold_pct != null ? d.threshold_pct : (_exThreshold||90);
  let html = '';
  html += '<div style="margin-bottom:8px;color:#555;font-size:13px">Period: <b>'+_exEsc(d.period_label)+'</b> · '+ (d.exempt_barcode_count||0) +' exempt barcode(s) configured · auto-detect threshold <b>'+_exNum(thr)+'%</b></div>';

  // ===== CONFIRMED (manual exempt list — protects incentive GP) =====
  html += '<h5 style="margin:10px 0 2px;color:#2d6a4f">Confirmed exempt (protects incentive GP)</h5>';
  if(d.net_of_returns){
    html += '<p style="margin:0 0 8px;color:#B45309;font-size:12px"><b>Net of returns</b> — exempt pieces&rsquo; sales-return lines are <b>included</b>, so a returned promo piece subtracts its give-away back out. Totals are the <b>net-of-returns</b> company cost.</p>';
  } else {
    html += '<p style="margin:0 0 8px;color:#888;font-size:12px"><b>Gross give-away</b> — sale lines only; sales-return lines are excluded. Tick <b>&ldquo;Net of returns&rdquo;</b> above to subtract returned promo pieces.</p>';
  }
  const kpis = [
    ['Promotion Expense (AED)', _exMoney(t.promotion_expense), '#C04365'],
    ['Products (lines)', _exNum(t.lines), '#2d6a4f'],
    ['Pieces', _exNum(t.pieces), '#2d6a4f'],
    ['Bills', _exNum(t.bills), '#2d6a4f'],
    ['Making cost (AED)', _exMoney(t.making_cost), '#555'],
    ['Stone cost (AED)', _exMoney(t.stone_cost), '#555'],
    ['Gross Wt sold (gm)', _exWt(t.gross_wt), '#555'],
  ];
  html += '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">';
  kpis.forEach(k => {
    html += '<div style="flex:1;min-width:140px;border:1px solid #eee;border-radius:8px;padding:10px 12px;background:#fafafa">'
      + '<div style="font-size:11px;color:#888;text-transform:uppercase;letter-spacing:.4px">'+k[0]+'</div>'
      + '<div style="font-size:18px;font-weight:700;color:'+k[2]+';margin-top:4px">'+k[1]+'</div></div>';
  });
  html += '</div>';

  if(!(d.detail||[]).length){
    html += '<p style="color:#888;font-size:13px">No confirmed exempt-barcode sales for this period / branch scope.</p>';
  } else {
    // By branch
    html += '<h6 style="margin:6px 0 6px;color:#555">By branch — promo cost vs branch GP</h6>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ex-rep-branch-table"><thead><tr style="background:#f6f6f6;text-align:left">'
      + '<th style="padding:6px 8px">Branch</th><th style="padding:6px 8px;text-align:right">Products</th>'
      + '<th style="padding:6px 8px;text-align:right">Pieces</th><th style="padding:6px 8px;text-align:right">Promotion Expense (AED)</th>'
      + '<th style="padding:6px 8px;text-align:right">Branch GP (AED)</th><th style="padding:6px 8px;text-align:right">% of GP</th></tr></thead><tbody>';
    (d.by_branch||[]).forEach(b => {
      var neg = (b.branch_gp!=null && b.branch_gp<=0);
      html += '<tr style="border-top:1px solid #eee'+(neg?';background:#fff5f5':'')+'"><td style="padding:6px 8px">'+_exEsc(b.branch)+(neg?_exNegBadge():'')+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.lines)+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.pieces)+'</td>'
        + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exMoney(b.promotion_expense)+'</td>'
        + '<td style="padding:6px 8px;text-align:right'+(neg?';color:#c0392b;font-weight:700':'')+'">'+_exMoney(b.branch_gp)+'</td>'
        + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#B45309">'+_exPct(b.promo_pct_of_gp)+'</td></tr>';
    });
    html += '</tbody></table>';

    // Detail
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin:16px 0 6px">';
    html += '<h6 style="margin:0;color:#555">Product detail ('+(d.detail||[]).length+')</h6>';
    html += '<button class="btn" style="background:#2d6a4f;color:#fff;padding:5px 12px;font-size:12px" data-testid="ex-rep-csv" onclick="_exExportCsv()">Export CSV</button>';
    html += '</div>';
    html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="ex-rep-detail-table"><thead><tr style="background:#f6f6f6;text-align:left">'
      + '<th style="padding:6px 8px">Barcode</th><th style="padding:6px 8px">Product</th><th style="padding:6px 8px">Type</th>'
      + '<th style="padding:6px 8px">Branch</th><th style="padding:6px 8px">Salesperson</th><th style="padding:6px 8px">Date</th>'
      + '<th style="padding:6px 8px;text-align:right">Gross Wt (gm)</th>'
      + '<th style="padding:6px 8px">Invoice</th><th style="padding:6px 8px;text-align:right">Net (AED)</th>'
      + '<th style="padding:6px 8px;text-align:right">Making cost (AED)</th><th style="padding:6px 8px;text-align:right">Stone cost (AED)</th>'
      + '<th style="padding:6px 8px;text-align:right">Promo Exp. (AED)</th></tr></thead><tbody>';
    (d.detail||[]).forEach(r => {
      html += '<tr style="border-top:1px solid #eee">'
        + '<td style="padding:6px 8px;font-family:monospace">'+_exEsc(r.barcode)+'</td>'
        + '<td style="padding:6px 8px">'+_exEsc(r.product)+'</td>'
        + '<td style="padding:6px 8px">'+_exEsc(r.article_type)+'</td>'
        + '<td style="padding:6px 8px">'+_exEsc(r.branch)+'</td>'
        + '<td style="padding:6px 8px">'+_exEsc(r.sales_person)+'</td>'
        + '<td style="padding:6px 8px">'+(r.date?_exEsc(fmtDate(r.date)):'—')+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exWt(r.gross_wt)+'</td>'
        + '<td style="padding:6px 8px">'+_exEsc(r.invoice_no||'—')+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.net_amount)+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.making_cost)+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.stone_cost)+'</td>'
        + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exMoney(r.promotion_expense)+'</td></tr>';
    });
    html += '</tbody></table></div>';
  }

  // ===== DETECTED (auto-flagged by making-discount threshold) =====
  html += _exDetectedHtml(det, thr);

  out.innerHTML = html;
}

function _exDetectedHtml(det, thr){
  const dt = det.totals || {};
  const rows = det.detail || [];
  let html = '';
  html += '<h5 style="margin:22px 0 4px;color:#B45309" data-testid="ex-det-heading">Detected zero-making candidates &middot; &ge; '+_exNum(thr)+'% making discount</h5>';
  html += '<p style="margin:0 0 10px;color:#666;font-size:13px">Auto-flagged from the making discount &mdash; <b>not yet protecting</b> incentive GP. Review and add to the exempt list to protect the salesman.</p>';
  if(!rows.length){
    html += '<p style="color:#888;font-size:13px" data-testid="ex-det-empty">No pieces at or above '+_exNum(thr)+'% making discount in this period / scope.</p>';
    return html;
  }
  html += '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px">';
  [['Total cost incurred (AED)', _exMoney(dt.promotion_expense), '#B45309'],
   ['Making cost (AED)', _exMoney(dt.making_cost), '#555'],
   ['Stone cost (AED)', _exMoney(dt.stone_cost), '#555'],
   ['Gross Wt sold (gm)', _exWt(dt.gross_wt), '#555'],
   ['Candidates', _exNum(det.count!=null?det.count:dt.lines), '#B45309'],
   ['Pieces', _exNum(dt.pieces), '#555'],
   ['Bills', _exNum(dt.bills), '#555']].forEach(k => {
    html += '<div style="flex:1;min-width:130px;border:1px solid #f2e6d0;border-radius:8px;padding:10px 12px;background:#fffaf2">'
      + '<div style="font-size:11px;color:#a06a2a;text-transform:uppercase;letter-spacing:.4px">'+k[0]+'</div>'
      + '<div style="font-size:18px;font-weight:700;color:'+k[2]+';margin-top:4px">'+k[1]+'</div></div>';
  });
  html += '</div>';
  // By-branch detected promo cost vs that branch's TRUE store GP
  if((det.by_branch||[]).length){
    html += '<h6 style="margin:12px 0 6px;color:#555" data-testid="ex-det-branch-heading">By branch — detected promo cost vs branch GP</h6>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ex-det-branch-table"><thead><tr style="background:#fdf6ec;text-align:left">'
      + '<th style="padding:6px 8px">Branch</th><th style="padding:6px 8px;text-align:right">Candidates</th>'
      + '<th style="padding:6px 8px;text-align:right">Pieces</th><th style="padding:6px 8px;text-align:right">Detected cost (AED)</th>'
      + '<th style="padding:6px 8px;text-align:right">Branch GP (AED)</th><th style="padding:6px 8px;text-align:right">% of GP</th></tr></thead><tbody>';
    (det.by_branch||[]).forEach(b => {
      var neg = (b.branch_gp!=null && b.branch_gp<=0);
      html += '<tr style="border-top:1px solid #f3e9d8'+(neg?';background:#fff5f5':'')+'"><td style="padding:6px 8px">'+_exEsc(b.branch)+(neg?_exNegBadge():'')+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.lines)+'</td>'
        + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.pieces)+'</td>'
        + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#B45309">'+_exMoney(b.promotion_expense)+'</td>'
        + '<td style="padding:6px 8px;text-align:right'+(neg?';color:#c0392b;font-weight:700':'')+'">'+_exMoney(b.branch_gp)+'</td>'
        + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exPct(b.promo_pct_of_gp)+'</td></tr>';
    });
    html += '</tbody></table>';
  }
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin:8px 0 6px">';
  html += '<span style="font-size:13px;color:#555">'+rows.length+' candidate(s)</span><span>';
  html += '<button class="btn" style="background:#eee;padding:5px 12px;font-size:12px;margin-right:6px" data-testid="ex-det-csv" onclick="_exExportDetectedCsv()">Export CSV</button>';
  html += '<button class="btn btn-primary" style="padding:5px 12px;font-size:12px" data-testid="ex-det-addall" onclick="_exAddAllDetected()">Add all '+rows.length+' to exempt list</button>';
  html += '</span></div>';
  html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="ex-det-table"><thead><tr style="background:#fdf6ec;text-align:left">'
    + '<th style="padding:6px 8px">Barcode</th><th style="padding:6px 8px">Product</th><th style="padding:6px 8px">Branch</th>'
    + '<th style="padding:6px 8px">Salesperson</th><th style="padding:6px 8px">Date</th>'
    + '<th style="padding:6px 8px;text-align:right">Gross Wt (gm)</th>'
    + '<th style="padding:6px 8px;text-align:right">Making disc%</th>'
    + '<th style="padding:6px 8px;text-align:right">Making cost (AED)</th><th style="padding:6px 8px;text-align:right">Stone cost (AED)</th>'
    + '<th style="padding:6px 8px;text-align:right">Promo cost (AED)</th>'
    + '<th style="padding:6px 8px"></th></tr></thead><tbody>';
  rows.forEach(r => {
    html += '<tr style="border-top:1px solid #f3e9d8">'
      + '<td style="padding:6px 8px;font-family:monospace">'+_exEsc(r.barcode)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.product||r.article_type)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.branch)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.sales_person)+'</td>'
      + '<td style="padding:6px 8px">'+(r.date?_exEsc(fmtDate(r.date)):'—')+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exWt(r.gross_wt)+'</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#B45309">'+_exNum(r.making_discount_pct)+'%</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.making_cost)+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.stone_cost)+'</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exMoney(r.promotion_expense)+'</td>'
      + '<td style="padding:6px 8px"><button class="btn btn-primary" style="padding:3px 9px;font-size:11px" data-testid="ex-det-add-'+_exEsc(r.barcode)+'" onclick="_exAddDetected(\''+_exEsc(r.barcode)+'\')">Add</button></td>'
      + '</tr>';
  });
  html += '</tbody></table></div>';
  return html;
}

async function _exSaveThreshold(){
  const inp = document.getElementById('ex-threshold-input');
  const msg = document.getElementById('ex-threshold-msg');
  const val = parseFloat(inp.value);
  if(isNaN(val) || val < 0 || val > 100){ msg.innerHTML = '<span style="color:#C62828">Enter 0–100.</span>'; return; }
  msg.innerHTML = '<span style="color:#888">Saving…</span>';
  try {
    const res = await fetch(API + '/incentive-exemptions/config?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method:'PUT', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ zero_making_threshold_pct: val })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    _exThreshold = data.zero_making_threshold_pct;
    msg.innerHTML = '<span style="color:#2d6a4f">Saved (' + _exNum(_exThreshold) + '%).</span>';
    if(_exReport) _exLoadReport(_exReport.period_label === 'All time');
  } catch(e){ msg.innerHTML = '<span style="color:#C62828">'+_exEsc(e.message)+'</span>'; }
}

async function _exAddDetected(bc){
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ barcode: bc, note: 'Auto-detected zero-making (≥'+_exNum(_exThreshold||90)+'% making discount)' })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    if(_exReport) _exLoadReport(_exReport.period_label === 'All time');
  } catch(e){ alert('Add failed: '+e.message); }
}

async function _exAddAllDetected(){
  const rows = (_exReport && _exReport.detected && _exReport.detected.detail) || [];
  if(!rows.length){ alert('Load a report first.'); return; }
  const codes = rows.map(r => r.barcode).filter(Boolean);
  if(!codes.length) return;
  if(!confirm('Add all '+codes.length+' detected candidate(s) to the exempt list? Their making/stone cost will be excluded from the salesman incentive GP.')) return;
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id), {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ barcodes: codes, note: 'Auto-detected zero-making (≥'+_exNum(_exThreshold||90)+'% making discount)' })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || ('HTTP '+res.status));
    alert('Added '+(data.added||[]).length+' · skipped '+(data.skipped_already_present||[]).length+' already present.');
    if(_exReport) _exLoadReport(_exReport.period_label === 'All time');
  } catch(e){ alert('Add all failed: '+e.message); }
}

function _exExportDetectedCsv(){
  const rows = (_exReport && _exReport.detected && _exReport.detected.detail) || [];
  if(!rows.length){ alert('Load a report first.'); return; }
  const cols = ['barcode','product','article_type','branch','sales_person','date','invoice_no','net_amount','making_amount','collected_making','making_discount_pct','gross_wt','making_cost','stone_cost','pieces','promotion_expense'];
  let csv = cols.join(',') + '\n';
  rows.forEach(r => { csv += cols.map(k => { const v = r[k]==null?'':String(r[k]); return '"'+v.replace(/"/g,'""')+'"'; }).join(',') + '\n'; });
  const blob = new Blob([csv], {type:'text/csv'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'zero_making_detected_'+((_exReport.period_label||'report').replace(/\s+/g,'_'))+'.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}

function _exExportCsv(){
  if(!_exReport || !(_exReport.detail||[]).length){ alert('Load a report first.'); return; }
  const cols = ['barcode','product','article_type','branch','sales_person','date','invoice_no','net_amount','making_cost','stone_cost','collected_making','stone_collected','pieces','gross_wt','promotion_expense'];
  let csv = cols.join(',') + '\n';
  _exReport.detail.forEach(r => {
    csv += cols.map(k => { const v = r[k]==null?'':String(r[k]); return '"'+v.replace(/"/g,'""')+'"'; }).join(',') + '\n';
  });
  const blob = new Blob([csv], {type:'text/csv'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'promotion_expenses_'+(_exReport.period_label||'report').replace(/\s+/g,'_')+'.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}
