/* ===================================================================
   Sales Analysis - Excel Upload & Analytics (Admin Portal)
   Upload JewelStep Excel exports, parse per salesperson, calculate incentives.
   =================================================================== */

// ============== SALES ANALYSIS PAGE ==============

async function renderSalesAnalysis(c) {
  c.innerHTML = '<div class="card"><h3>Loading Sales Analysis...</h3></div>';

  let html = '<div class="card">';
  html += '<h3 style="margin-bottom:4px;color:#1a1a2e;font-size:18px;font-weight:700" data-testid="sales-analysis-title">Sales Analysis - Excel Upload</h3>';
  html += '<p style="color:#666;font-size:13px;margin-bottom:20px">Upload JewelStep Gold or Diamond/Stone Excel exports to analyze salesperson performance and calculate incentives.</p>';

  // Upload section
  html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:24px">';

  // Gold Upload
  html += '<div style="background:#fffbeb;border:2px dashed #D4A017;border-radius:10px;padding:20px;text-align:center" data-testid="gold-upload-zone">';
  html += '<div style="font-size:28px;margin-bottom:8px;color:#D4A017"><i class="fa fa-file-excel-o" style="font-size:32px"></i></div>';
  html += '<div style="font-weight:700;color:#92400e;margin-bottom:4px">Gold Sales Analysis</div>';
  html += '<div style="font-size:12px;color:#a16207;margin-bottom:12px">Upload Gold_Sales_Analysis.xlsx from JewelStep</div>';
  html += '<input type="file" id="gold-excel-file" accept=".xlsx,.xls" style="display:none" onchange="handleExcelUpload(\'gold\')">';
  html += '<button onclick="document.getElementById(\'gold-excel-file\').click()" data-testid="gold-upload-btn" style="padding:8px 20px;background:#D4A017;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Choose Gold Excel</button>';
  html += '<div id="gold-upload-status" style="margin-top:8px;font-size:12px;color:#666"></div>';
  html += '</div>';

  // Diamond Upload
  html += '<div style="background:#eff6ff;border:2px dashed #4FC3F7;border-radius:10px;padding:20px;text-align:center" data-testid="diamond-upload-zone">';
  html += '<div style="font-size:28px;margin-bottom:8px;color:#4FC3F7"><i class="fa fa-file-excel-o" style="font-size:32px"></i></div>';
  html += '<div style="font-weight:700;color:#1e40af;margin-bottom:4px">Diamond & Stone Analysis</div>';
  html += '<div style="font-size:12px;color:#3b82f6;margin-bottom:12px">Upload Diamond_And_Stone_Sales_Analysis.xlsx</div>';
  html += '<input type="file" id="diamond-excel-file" accept=".xlsx,.xls" style="display:none" onchange="handleExcelUpload(\'diamond\')">';
  html += '<button onclick="document.getElementById(\'diamond-excel-file\').click()" data-testid="diamond-upload-btn" style="padding:8px 20px;background:#4FC3F7;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Choose Diamond/Stone Excel</button>';
  html += '<div id="diamond-upload-status" style="margin-top:8px;font-size:12px;color:#666"></div>';
  html += '</div>';

  html += '</div>';

  // Filters row
  html += '<div id="analysis-filters" style="display:none;margin-bottom:16px">';
  html += '<div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap">';
  html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH</label>';
  html += '<select id="analysis-branch-filter" onchange="applyAnalysisFilters()" style="padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="analysis-branch-filter">';
  html += '<option value="">All Branches</option></select></div>';
  html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">PURITY</label>';
  html += '<select id="analysis-purity-filter" onchange="applyAnalysisFilters()" style="padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="analysis-purity-filter">';
  html += '<option value="">All Purities</option><option value="14K">14K</option><option value="18K">18K</option><option value="22K">22K</option><option value="24K">24K</option></select></div>';
  html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">VIEW</label>';
  html += '<select id="analysis-view" onchange="applyAnalysisFilters()" style="padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="analysis-view-select">';
  html += '<option value="salesperson">By Salesperson</option><option value="store">Store Totals</option></select></div>';
  html += '<button onclick="clearAnalysisData()" style="padding:8px 16px;background:#eee;color:#333;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:13px">Clear All</button>';
  html += '</div></div>';

  // Store totals summary (hidden until data loaded)
  html += '<div id="store-summary" style="display:none;margin-bottom:20px"></div>';

  // Salesperson table
  html += '<div id="analysis-results" style="display:none"></div>';

  // Upload history
  html += '<div id="upload-history" style="margin-top:20px"></div>';

  html += '</div>';
  c.innerHTML = html;

  // Store parsed data globally
  window._goldData = null;
  window._diamondData = null;
  window._mergedSalespeople = {};

  loadUploadHistory();
}


async function handleExcelUpload(type) {
  const fileInput = document.getElementById(type === 'gold' ? 'gold-excel-file' : 'diamond-excel-file');
  const statusDiv = document.getElementById(type + '-upload-status');
  const file = fileInput.files[0];

  if (!file) return;

  statusDiv.innerHTML = '<span style="color:#4361ee">Parsing... <i class="fa fa-spinner fa-spin"></i></span>';

  const formData = new FormData();
  formData.append('file', file);

  try {
    const res = await fetch(API + '/excel-upload/parse', {
      method: 'POST',
      body: formData
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({detail:'Parse failed'}));
      throw new Error(err.detail || 'Parse failed');
    }

    const data = await res.json();

    if (type === 'gold') {
      window._goldData = data;
    } else {
      window._diamondData = data;
    }

    statusDiv.innerHTML = `<span style="color:#2d6a4f;font-weight:600">${data.salespeople_count} salespeople, ${data.total_rows_parsed} rows, ${data.unique_invoices} invoices</span>`;

    // Update branch filter
    updateBranchFilter();

    // Merge and render
    mergeParsedData();
    renderAnalysisResults();

  } catch(e) {
    statusDiv.innerHTML = `<span style="color:#e76f51">${e.message}</span>`;
  }
}


function updateBranchFilter() {
  const select = document.getElementById('analysis-branch-filter');
  const branches = new Set();
  if (window._goldData) window._goldData.branches_found.forEach(b => branches.add(b));
  if (window._diamondData) window._diamondData.branches_found.forEach(b => branches.add(b));

  // Keep current value
  const current = select.value;
  select.innerHTML = '<option value="">All Branches</option>';
  [...branches].sort().forEach(b => {
    select.innerHTML += `<option value="${b}" ${b===current?'selected':''}>${b}</option>`;
  });
}


function mergeParsedData() {
  /* Merge Gold and Diamond data per salesperson */
  const merged = {};

  function processParsedData(data, sourceType) {
    if (!data || !data.salespeople) return;
    data.salespeople.forEach(sp => {
      const key = sp.sales_person;
      if (!merged[key]) {
        merged[key] = {
          sales_person: sp.sales_person,
          branch: sp.branch,
          gold_gjw: null,
          gold_gcgb: null,
          gold_other: null,
          diamond_djw: null,
          uncut_udjw: null,
          precious_prjw: null,
          total_bills: 0,
          purity_breakdown: {},
          totals: { bills:0, gross_wt:0, net_wt:0, sales_amount:0, collected_making:0, profit:0 }
        };
      }
      const m = merged[key];

      sp.categories.forEach(cat => {
        const t = cat.article_type;
        const catData = {
          bills: cat.bills,
          gross_wt: cat.gross_wt,
          net_wt: cat.net_wt,
          sales_amount: cat.sales_amount,
          collected_making: cat.collected_making,
          profit: cat.profit,
          pcs: cat.pcs,
          diamond_carat: cat.diamond_carat || 0,
          gemstone_carat: cat.gemstone_carat || 0,
          returns_count: cat.returns_count || 0,
          purity_breakdown: cat.purity_breakdown || {},
          incentive_eligible: cat.incentive_eligible
        };

        if (t === 'GJW') m.gold_gjw = catData;
        else if (t === 'GCGB') m.gold_gcgb = catData;
        else if (t === 'DJW') m.diamond_djw = catData;
        else if (t === 'UDJW') m.uncut_udjw = catData;
        else if (t === 'PRJW') m.precious_prjw = catData;
        else {
          if (sourceType === 'gold') m.gold_other = catData;
        }
      });

      // Merge purity breakdown
      for (const [p, vals] of Object.entries(sp.purity_breakdown || {})) {
        if (!m.purity_breakdown[p]) {
          m.purity_breakdown[p] = { gross_wt:0, net_wt:0, sales_amount:0, profit:0 };
        }
        m.purity_breakdown[p].gross_wt += vals.gross_wt;
        m.purity_breakdown[p].net_wt += vals.net_wt;
        m.purity_breakdown[p].sales_amount += vals.sales_amount;
        m.purity_breakdown[p].profit += vals.profit;
      }

      // Accumulate totals
      m.totals.bills += sp.total_bills || 0;
      m.totals.gross_wt += sp.totals.gross_wt || 0;
      m.totals.net_wt += sp.totals.net_wt || 0;
      m.totals.sales_amount += sp.totals.sales_amount || 0;
      m.totals.collected_making += sp.totals.collected_making || 0;
      m.totals.profit += sp.totals.profit || 0;
    });
  }

  if (window._goldData) processParsedData(window._goldData, 'gold');
  if (window._diamondData) processParsedData(window._diamondData, 'diamond');

  window._mergedSalespeople = merged;
}


function applyAnalysisFilters() {
  renderAnalysisResults();
}


function renderAnalysisResults() {
  const merged = window._mergedSalespeople;
  if (!merged || Object.keys(merged).length === 0) return;

  // Show filters
  document.getElementById('analysis-filters').style.display = 'block';
  document.getElementById('analysis-results').style.display = 'block';

  const branchFilter = document.getElementById('analysis-branch-filter').value;
  const purityFilter = document.getElementById('analysis-purity-filter').value;
  const viewMode = document.getElementById('analysis-view').value;

  // Filter salespeople
  let people = Object.values(merged);
  if (branchFilter) {
    people = people.filter(p => p.branch === branchFilter);
  }

  if (viewMode === 'store') {
    renderStoreTotals(people, purityFilter);
  } else {
    renderSalespersonTable(people, purityFilter);
  }
}


function getCatValue(catData, field, purityFilter) {
  if (!catData) return 0;
  if (!purityFilter) return catData[field] || 0;
  // Filter by purity
  const pb = catData.purity_breakdown || {};
  if (pb[purityFilter]) return pb[purityFilter][field] || 0;
  return 0;
}

function getCatBills(catData, purityFilter) {
  if (!catData) return 0;
  if (!purityFilter) return catData.bills || 0;
  const pb = catData.purity_breakdown || {};
  if (pb[purityFilter]) return pb[purityFilter].bills || 0;
  return 0;
}


function renderSalespersonTable(people, purityFilter) {
  const resultsDiv = document.getElementById('analysis-results');
  const summaryDiv = document.getElementById('store-summary');

  // Compute store totals for summary bar
  let storeTotal = { bills:0, sales:0, profit:0, incentive_sales:0 };
  people.forEach(p => {
    storeTotal.bills += p.totals.bills;
    storeTotal.sales += p.totals.sales_amount;
    storeTotal.profit += p.totals.profit;
    // Incentive eligible = GJW + DJW + UDJW + PRJW
    ['gold_gjw','diamond_djw','uncut_udjw','precious_prjw'].forEach(k => {
      storeTotal.incentive_sales += getCatValue(p[k], 'sales_amount', purityFilter);
    });
  });

  summaryDiv.style.display = 'block';
  summaryDiv.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px" data-testid="store-summary-cards">
      <div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:16px;color:#fff;text-align:center">
        <div style="font-size:11px;color:#aaa;text-transform:uppercase">Total Store Sales</div>
        <div style="font-size:22px;font-weight:800;color:#4FC3F7">AED ${storeTotal.sales.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
      </div>
      <div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:16px;color:#fff;text-align:center">
        <div style="font-size:11px;color:#aaa;text-transform:uppercase">Incentive-Eligible Sales</div>
        <div style="font-size:22px;font-weight:800;color:#2ecc71">AED ${storeTotal.incentive_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
      </div>
      <div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:16px;color:#fff;text-align:center">
        <div style="font-size:11px;color:#aaa;text-transform:uppercase">Total Profit</div>
        <div style="font-size:22px;font-weight:800;color:#e9c46a">AED ${storeTotal.profit.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
      </div>
      <div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:16px;color:#fff;text-align:center">
        <div style="font-size:11px;color:#aaa;text-transform:uppercase">Total Bills</div>
        <div style="font-size:22px;font-weight:800;color:#fff">${storeTotal.bills}</div>
      </div>
    </div>`;

  // Salesperson table
  let html = '<div style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="salesperson-analysis-table">';
  html += '<thead><tr style="background:#f0f2f5;text-align:center">';
  html += '<th rowspan="2" style="padding:8px;border:1px solid #e0e0e0;text-align:left;min-width:140px;position:sticky;left:0;background:#f0f2f5;z-index:1">Sales Person</th>';

  const hasGold = window._goldData;
  const hasDiamond = window._diamondData;

  if (hasGold) {
    html += '<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:#FFF8E1;color:#92400e">Gold - GJW (Incentive)</th>';
    html += '<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:#FFF3E0;color:#E65100">Gold - Coins/Bars</th>';
  }
  if (hasDiamond) {
    html += '<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:#E3F2FD;color:#1565C0">Diamond (DJW)</th>';
    html += '<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:#F3E5F5;color:#6A1B9A">Uncut (UDJW)</th>';
    html += '<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:#FCE4EC;color:#880E4F">Precious (PRJW)</th>';
  }
  html += '<th colspan="3" style="padding:6px;border:1px solid #e0e0e0;background:#E8F5E9;color:#2E7D32">TOTALS</th>';
  html += '</tr><tr style="background:#f8f8f8;text-align:center;font-size:11px">';

  const subHeaders = ['Bills','Gross Wt','Net Wt','Sale Amt','Profit'];
  const totalSubHeaders = ['Bills','Sale Amt','Profit'];
  const catCount = (hasGold ? 2 : 0) + (hasDiamond ? 3 : 0);
  for (let i = 0; i < catCount; i++) {
    subHeaders.forEach(h => {
      html += `<th style="padding:4px 6px;border:1px solid #e0e0e0;white-space:nowrap">${h}</th>`;
    });
  }
  totalSubHeaders.forEach(h => {
    html += `<th style="padding:4px 6px;border:1px solid #e0e0e0;font-weight:700;white-space:nowrap">${h}</th>`;
  });
  html += '</tr></thead><tbody>';

  // Sort by total sales descending
  people.sort((a, b) => b.totals.sales_amount - a.totals.sales_amount);

  // Grand totals
  const grand = { gjw:{b:0,gw:0,nw:0,sa:0,p:0}, gcgb:{b:0,gw:0,nw:0,sa:0,p:0}, djw:{b:0,gw:0,nw:0,sa:0,p:0}, udjw:{b:0,gw:0,nw:0,sa:0,p:0}, prjw:{b:0,gw:0,nw:0,sa:0,p:0}, total:{b:0,sa:0,p:0} };

  people.forEach(p => {
    html += '<tr>';
    html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;font-weight:600;position:sticky;left:0;background:#fff;z-index:1">${p.sales_person}</td>`;

    function renderCatCells(catData, grandKey) {
      const bills = getCatBills(catData, purityFilter);
      const gw = getCatValue(catData, 'gross_wt', purityFilter);
      const nw = getCatValue(catData, 'net_wt', purityFilter);
      const sa = getCatValue(catData, 'sales_amount', purityFilter);
      const pr = getCatValue(catData, 'profit', purityFilter);
      grand[grandKey].b += bills; grand[grandKey].gw += gw; grand[grandKey].nw += nw; grand[grandKey].sa += sa; grand[grandKey].p += pr;
      let h = '';
      h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${bills}</td>`;
      h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${gw.toFixed(3)}</td>`;
      h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${nw.toFixed(3)}</td>`;
      h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;font-weight:600">${sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
      h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;color:${pr>=0?'#2d6a4f':'#e76f51'}">${pr.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
      return h;
    }

    if (hasGold) {
      html += renderCatCells(p.gold_gjw, 'gjw');
      html += renderCatCells(p.gold_gcgb, 'gcgb');
    }
    if (hasDiamond) {
      html += renderCatCells(p.diamond_djw, 'djw');
      html += renderCatCells(p.uncut_udjw, 'udjw');
      html += renderCatCells(p.precious_prjw, 'prjw');
    }

    // Totals
    const totalBills = p.totals.bills;
    const totalSales = p.totals.sales_amount;
    const totalProfit = p.totals.profit;
    grand.total.b += totalBills; grand.total.sa += totalSales; grand.total.p += totalProfit;

    html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;font-weight:700">${totalBills}</td>`;
    html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;font-weight:700">${totalSales.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;font-weight:700;color:${totalProfit>=0?'#2d6a4f':'#e76f51'}">${totalProfit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += '</tr>';
  });

  // Grand total row
  html += '<tr style="background:#e8eaf6;font-weight:700">';
  html += '<td style="padding:8px;border:1px solid #e0e0e0;position:sticky;left:0;background:#e8eaf6;z-index:1">STORE TOTAL</td>';

  function renderGrandCells(g) {
    let h = '';
    h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${g.b}</td>`;
    h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${g.gw.toFixed(3)}</td>`;
    h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${g.nw.toFixed(3)}</td>`;
    h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${g.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    h += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;color:${g.p>=0?'#2d6a4f':'#e76f51'}">${g.p.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    return h;
  }

  if (hasGold) { html += renderGrandCells(grand.gjw); html += renderGrandCells(grand.gcgb); }
  if (hasDiamond) { html += renderGrandCells(grand.djw); html += renderGrandCells(grand.udjw); html += renderGrandCells(grand.prjw); }
  html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${grand.total.b}</td>`;
  html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right">${grand.total.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:4px 6px;border:1px solid #e0e0e0;text-align:right;color:${grand.total.p>=0?'#2d6a4f':'#e76f51'}">${grand.total.p.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += '</tr>';

  html += '</tbody></table></div>';

  // Legend
  html += '<div style="margin-top:12px;font-size:11px;color:#888;display:flex;gap:16px;flex-wrap:wrap">';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FFF8E1;border:1px solid #D4A017;border-radius:2px;margin-right:4px"></span>GJW = Gold Jewellery (Incentive Eligible)</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FFF3E0;border:1px solid #E65100;border-radius:2px;margin-right:4px"></span>Coins/Bars = GCGB (No Incentive)</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#E3F2FD;border:1px solid #1565C0;border-radius:2px;margin-right:4px"></span>DJW = Diamond Jewellery</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#F3E5F5;border:1px solid #6A1B9A;border-radius:2px;margin-right:4px"></span>UDJW = Uncut Diamond</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FCE4EC;border:1px solid #880E4F;border-radius:2px;margin-right:4px"></span>PRJW = Precious Stones</span>';
  html += '</div>';

  resultsDiv.innerHTML = html;
}


function renderStoreTotals(people, purityFilter) {
  const resultsDiv = document.getElementById('analysis-results');
  const summaryDiv = document.getElementById('store-summary');
  summaryDiv.style.display = 'none';

  // Aggregate store totals
  const store = {
    gjw: {b:0,gw:0,nw:0,sa:0,cm:0,p:0},
    gcgb: {b:0,gw:0,nw:0,sa:0,cm:0,p:0},
    djw: {b:0,gw:0,nw:0,sa:0,cm:0,p:0,dc:0},
    udjw: {b:0,gw:0,nw:0,sa:0,cm:0,p:0},
    prjw: {b:0,gw:0,nw:0,sa:0,cm:0,p:0}
  };
  const purityTotals = {};

  people.forEach(p => {
    function addCat(catData, storeKey) {
      if (!catData) return;
      store[storeKey].b += getCatBills(catData, purityFilter);
      store[storeKey].gw += getCatValue(catData, 'gross_wt', purityFilter);
      store[storeKey].nw += getCatValue(catData, 'net_wt', purityFilter);
      store[storeKey].sa += getCatValue(catData, 'sales_amount', purityFilter);
      store[storeKey].cm += getCatValue(catData, 'collected_making', purityFilter);
      store[storeKey].p += getCatValue(catData, 'profit', purityFilter);
    }
    addCat(p.gold_gjw, 'gjw');
    addCat(p.gold_gcgb, 'gcgb');
    addCat(p.diamond_djw, 'djw');
    addCat(p.uncut_udjw, 'udjw');
    addCat(p.precious_prjw, 'prjw');

    for (const [pur, vals] of Object.entries(p.purity_breakdown || {})) {
      if (!purityTotals[pur]) purityTotals[pur] = {gw:0,nw:0,sa:0,p:0};
      purityTotals[pur].gw += vals.gross_wt;
      purityTotals[pur].nw += vals.net_wt;
      purityTotals[pur].sa += vals.sales_amount;
      purityTotals[pur].p += vals.profit;
    }
  });

  let html = '<h4 style="margin:0 0 12px;font-size:15px;font-weight:700;color:#1a1a2e">Store Totals Summary</h4>';

  // Category cards
  const cats = [
    {key:'gjw', label:'Gold - GJW (Incentive)', color:'#D4A017', bg:'#FFF8E1', incentive:true},
    {key:'gcgb', label:'Gold - Coins/Bars', color:'#E65100', bg:'#FFF3E0', incentive:false},
    {key:'djw', label:'Diamond (DJW)', color:'#1565C0', bg:'#E3F2FD', incentive:true},
    {key:'udjw', label:'Uncut (UDJW)', color:'#6A1B9A', bg:'#F3E5F5', incentive:true},
    {key:'prjw', label:'Precious (PRJW)', color:'#880E4F', bg:'#FCE4EC', incentive:true},
  ];

  html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:20px">';
  cats.forEach(cat => {
    const d = store[cat.key];
    html += `<div style="background:${cat.bg};border:1px solid ${cat.color}33;border-radius:10px;padding:16px">`;
    html += `<div style="font-weight:700;color:${cat.color};font-size:13px;margin-bottom:8px">${cat.label}`;
    if (cat.incentive) html += ' <span style="font-size:10px;background:#2d6a4f;color:#fff;padding:1px 6px;border-radius:8px">INCENTIVE</span>';
    html += '</div>';
    html += `<div style="font-size:12px;color:#555;line-height:1.8">`;
    html += `Bills: <strong>${d.b}</strong><br>`;
    html += `Gross Wt: <strong>${d.gw.toFixed(3)} gm</strong><br>`;
    html += `Net Wt: <strong>${d.nw.toFixed(3)} gm</strong><br>`;
    html += `Sales: <strong style="font-size:14px;color:${cat.color}">AED ${d.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
    html += `Collected Making: <strong>AED ${d.cm.toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
    html += `Profit: <strong style="color:${d.p>=0?'#2d6a4f':'#e76f51'}">AED ${d.p.toLocaleString(undefined,{minimumFractionDigits:2})}</strong>`;
    html += '</div></div>';
  });
  html += '</div>';

  // Purity breakdown table
  if (Object.keys(purityTotals).length > 0 && !purityFilter) {
    html += '<h4 style="margin:0 0 8px;font-size:14px;font-weight:600;color:#1a1a2e">Purity Breakdown (All Categories)</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px;max-width:600px">';
    html += '<thead><tr style="background:#f0f2f5"><th style="padding:8px;border:1px solid #e0e0e0;text-align:left">Purity</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Gross Wt</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Net Wt</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Sales Amt</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Profit</th></tr></thead><tbody>';
    const purOrder = ['14K','18K','22K','24K','OTHER'];
    purOrder.forEach(pur => {
      if (purityTotals[pur]) {
        const v = purityTotals[pur];
        html += `<tr><td style="padding:6px 8px;border:1px solid #e0e0e0;font-weight:600">${pur}</td>`;
        html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:right">${v.gw.toFixed(3)}</td>`;
        html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:right">${v.nw.toFixed(3)}</td>`;
        html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:right;font-weight:600">AED ${v.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
        html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:right;color:${v.p>=0?'#2d6a4f':'#e76f51'}">AED ${v.p.toLocaleString(undefined,{minimumFractionDigits:2})}</td></tr>`;
      }
    });
    html += '</tbody></table>';
  }

  resultsDiv.innerHTML = html;
}


function clearAnalysisData() {
  window._goldData = null;
  window._diamondData = null;
  window._mergedSalespeople = {};
  document.getElementById('gold-upload-status').innerHTML = '';
  document.getElementById('diamond-upload-status').innerHTML = '';
  document.getElementById('gold-excel-file').value = '';
  document.getElementById('diamond-excel-file').value = '';
  document.getElementById('analysis-filters').style.display = 'none';
  document.getElementById('analysis-results').style.display = 'none';
  document.getElementById('store-summary').style.display = 'none';
  document.getElementById('analysis-results').innerHTML = '';
}


async function loadUploadHistory() {
  const div = document.getElementById('upload-history');
  if (!div) return;
  try {
    const res = await fetch(API + '/excel-upload/history?limit=5');
    if (!res.ok) return;
    const data = await res.json();
    if (!data.uploads || data.uploads.length === 0) {
      div.innerHTML = '<p style="color:#888;font-size:12px">No upload history yet.</p>';
      return;
    }
    let html = '<h4 style="margin:12px 0 8px;font-size:14px;font-weight:600;color:#1a1a2e">Recent Uploads</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    html += '<thead><tr style="background:#f0f2f5"><th style="padding:6px 8px;border:1px solid #e0e0e0;text-align:left">File</th><th style="padding:6px 8px;border:1px solid #e0e0e0">Type</th><th style="padding:6px 8px;border:1px solid #e0e0e0">Rows</th><th style="padding:6px 8px;border:1px solid #e0e0e0">Salespeople</th><th style="padding:6px 8px;border:1px solid #e0e0e0">Uploaded</th></tr></thead><tbody>';
    data.uploads.forEach(u => {
      const typeLabel = u.file_type === 'gold' ? 'Gold' : 'Diamond/Stone';
      const date = u.created_at ? new Date(u.created_at).toLocaleString() : '';
      html += `<tr><td style="padding:6px 8px;border:1px solid #e0e0e0">${u.file_name}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">${typeLabel}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">${u.total_rows}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">${u.salespeople_count}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">${date}</td></tr>`;
    });
    html += '</tbody></table>';
    div.innerHTML = html;
  } catch(e) { /* ignore */ }
}
