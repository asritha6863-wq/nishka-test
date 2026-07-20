// ========== ZERO-MAKING INCENTIVE EXEMPT BARCODES ==========
// Manage the barcodes whose making + stone cost is EXCLUDED from the SALESMAN's
// incentive GP (below-cost "zero making" promotional offers), and a Promotion
// Expense report showing how much GP the company absorbed on those pieces.
// Backed by /api/incentive-exemptions/* — RBAC: SuperAdmin / HR / Directors.

let _exBarcodes = [];
let _exReport = null;

function _exMoney(v){ return 'AED ' + (Number(v)||0).toLocaleString('en-AE',{minimumFractionDigits:2,maximumFractionDigits:2}); }
function _exNum(v){ return (Number(v)||0).toLocaleString('en-AE'); }
function _exEsc(s){ return String(s==null?'':s).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

async function renderIncentiveExemptions(c){
  c.innerHTML = '<div class="card"><p>Loading zero-making exemptions…</p></div>';
  try {
    const res = await fetch(API + '/incentive-exemptions/barcodes?employee_id=' + encodeURIComponent(currentUser.employee_id));
    if(!res.ok){ const e = await res.json().catch(()=>({})); throw new Error(e.detail || ('HTTP '+res.status)); }
    const data = await res.json();
    _exBarcodes = data.barcodes || [];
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

  // ---- Promotion Expense report ----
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

async function _exLoadReport(allTime){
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
  let html = '';
  html += '<div style="margin-bottom:8px;color:#555;font-size:13px">Period: <b>'+_exEsc(d.period_label)+'</b> · '+ (d.exempt_barcode_count||0) +' exempt barcode(s) configured</div>';

  // KPI strip
  const kpis = [
    ['Promotion Expense', _exMoney(t.promotion_expense), '#C04365'],
    ['Products given (lines)', _exNum(t.lines), '#2d6a4f'],
    ['Pieces', _exNum(t.pieces), '#2d6a4f'],
    ['Bills', _exNum(t.bills), '#2d6a4f'],
    ['Making cost', _exMoney(t.making_cost), '#555'],
    ['Stone cost', _exMoney(t.stone_cost), '#555'],
  ];
  html += '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">';
  kpis.forEach(k => {
    html += '<div style="flex:1;min-width:150px;border:1px solid #eee;border-radius:8px;padding:10px 12px;background:#fafafa">'
      + '<div style="font-size:11px;color:#888;text-transform:uppercase;letter-spacing:.4px">'+k[0]+'</div>'
      + '<div style="font-size:18px;font-weight:700;color:'+k[2]+';margin-top:4px">'+k[1]+'</div></div>';
  });
  html += '</div>';

  if(!(d.detail||[]).length){
    html += '<p style="color:#888;font-size:13px">No exempt-barcode sales found for this period / branch scope.</p>';
    out.innerHTML = html; return;
  }

  // By branch
  html += '<h5 style="margin:14px 0 6px">By branch</h5>';
  html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ex-rep-branch-table"><thead><tr style="background:#f6f6f6;text-align:left">'
    + '<th style="padding:6px 8px">Branch</th><th style="padding:6px 8px;text-align:right">Products</th>'
    + '<th style="padding:6px 8px;text-align:right">Pieces</th><th style="padding:6px 8px;text-align:right">Promotion Expense</th></tr></thead><tbody>';
  (d.by_branch||[]).forEach(b => {
    html += '<tr style="border-top:1px solid #eee"><td style="padding:6px 8px">'+_exEsc(b.branch)+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.lines)+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exNum(b.pieces)+'</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exMoney(b.promotion_expense)+'</td></tr>';
  });
  html += '</tbody></table>';

  // Detail
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin:16px 0 6px">';
  html += '<h5 style="margin:0">Product detail ('+(d.detail||[]).length+')</h5>';
  html += '<button class="btn" style="background:#2d6a4f;color:#fff;padding:5px 12px;font-size:12px" data-testid="ex-rep-csv" onclick="_exExportCsv()">Export CSV</button>';
  html += '</div>';
  html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="ex-rep-detail-table"><thead><tr style="background:#f6f6f6;text-align:left">'
    + '<th style="padding:6px 8px">Barcode</th><th style="padding:6px 8px">Product</th><th style="padding:6px 8px">Type</th>'
    + '<th style="padding:6px 8px">Branch</th><th style="padding:6px 8px">Salesperson</th><th style="padding:6px 8px">Date</th>'
    + '<th style="padding:6px 8px">Invoice</th><th style="padding:6px 8px;text-align:right">Net</th>'
    + '<th style="padding:6px 8px;text-align:right">Making cost</th><th style="padding:6px 8px;text-align:right">Stone cost</th>'
    + '<th style="padding:6px 8px;text-align:right">Promo Exp.</th></tr></thead><tbody>';
  (d.detail||[]).forEach(r => {
    html += '<tr style="border-top:1px solid #eee">'
      + '<td style="padding:6px 8px;font-family:monospace">'+_exEsc(r.barcode)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.product)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.article_type)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.branch)+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.sales_person)+'</td>'
      + '<td style="padding:6px 8px">'+(r.date?_exEsc(fmtDate(r.date)):'—')+'</td>'
      + '<td style="padding:6px 8px">'+_exEsc(r.invoice_no||'—')+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.net_amount)+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.making_cost)+'</td>'
      + '<td style="padding:6px 8px;text-align:right">'+_exMoney(r.stone_cost)+'</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:600;color:#C04365">'+_exMoney(r.promotion_expense)+'</td></tr>';
  });
  html += '</tbody></table></div>';
  out.innerHTML = html;
}

function _exExportCsv(){
  if(!_exReport || !(_exReport.detail||[]).length){ alert('Load a report first.'); return; }
  const cols = ['barcode','product','article_type','branch','sales_person','date','invoice_no','net_amount','making_cost','stone_cost','collected_making','stone_collected','pieces','promotion_expense'];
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
