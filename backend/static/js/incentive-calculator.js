/* ===================================================================
   Incentive Auto-Calculator & ERP Integration (Admin Portal)
   - Incentive Calculator: Manual sales entry + auto-calculation
   - ERP Config: JewelStep connection management
   =================================================================== */

// ============== INCENTIVE CALCULATOR ==============

async function renderIncentiveCalculator(c) {
  c.innerHTML = '<div class="card"><h3>Loading Incentive Calculator...</h3></div>';
  try {
    const [usersRes, branchRes, settingsRes] = await Promise.all([
      fetch(API+'/users'), fetch(API+'/branches'), fetch(API+'/incentive-settings')
    ]);
    if (!usersRes.ok) throw new Error('Users API failed (HTTP '+usersRes.status+')');
    if (!branchRes.ok) throw new Error('Branches API failed (HTTP '+branchRes.status+')');

    const users = await usersRes.json();
    const branches = await branchRes.json();
    const settingsData = settingsRes.ok ? await settingsRes.json() : {settings:[]};

    const salespeople = users.filter(u => u.designation && (
      u.designation.toLowerCase().includes('sales') ||
      u.role === 'employee' || u.role === 'manager' || u.role === 'director'
    ));

    const now = new Date();
    const currentMonth = now.getMonth() + 1;
    const currentYear = now.getFullYear();

    let html = '<div class="card">';
    html += '<h3 style="margin-bottom:16px;color:#1a1a2e;font-size:18px;font-weight:700">Incentive Auto-Calculator</h3>';
    html += '<p style="color:#666;font-size:13px;margin-bottom:20px">Enter sales data manually or sync from JewelStep ERP to calculate employee incentives based on configured slabs.</p>';

    // Filters row
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 120px 120px auto;gap:12px;margin-bottom:20px;align-items:end">';

    // Branch select
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH</label>';
    html += '<select id="calc-branch" onchange="onCalcBranchChange()" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
    html += '<option value="">Select Branch</option>';
    (branches || []).forEach(b => {
      html += `<option value="${b.branch_id}">${b.name}</option>`;
    });
    html += '</select></div>';

    // Employee select
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">EMPLOYEE</label>';
    html += '<select id="calc-employee" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
    html += '<option value="">Select Employee</option>';
    users.forEach(u => {
      html += `<option value="${u.employee_id}" data-branch="${u.branch||''}">${u.name} (${u.employee_id})</option>`;
    });
    html += '</select></div>';

    // Month
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">MONTH</label>';
    html += `<select id="calc-month" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">`;
    const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    months.forEach((m, i) => {
      html += `<option value="${i+1}" ${i+1===currentMonth?'selected':''}>${m}</option>`;
    });
    html += '</select></div>';

    // Year
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">YEAR</label>';
    html += `<select id="calc-year" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">`;
    for (let y = currentYear; y >= currentYear - 2; y--) {
      html += `<option value="${y}" ${y===currentYear?'selected':''}>${y}</option>`;
    }
    html += '</select></div>';

    // Load existing button
    html += '<div><button onclick="loadExistingSalesEntry()" style="padding:8px 16px;background:#4361ee;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;white-space:nowrap">Load / New</button></div>';
    html += '</div>';

    // Target Amount
    html += '<div style="display:grid;grid-template-columns:200px 1fr;gap:12px;margin-bottom:20px;align-items:end">';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">TARGET AMOUNT (AED)</label>';
    html += '<input type="number" id="calc-target" value="0" step="0.01" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" oninput="liveCalcPreview()">';
    html += '</div>';
    html += '<div style="font-size:13px;color:#666;padding:8px 0" id="calc-achievement-badge"></div>';
    html += '</div>';

    // Sales entry table
    html += '<div style="overflow-x:auto;margin-bottom:20px">';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px">';
    html += '<thead><tr style="background:#f0f2f5;text-align:left">';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;min-width:100px">Category</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">No. of Bills</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">Gross Wt (gm)</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">Net Wt (gm)</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">Total Amt (AED)</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">Making Charge</th>';
    html += '<th style="padding:10px;border:1px solid #e0e0e0;font-weight:600;text-align:right">Gross Profit</th>';
    html += '</tr></thead><tbody>';

    const categories = ['gold','diamond','uncut','precious','platinum','silver'];
    const catLabels = {gold:'Gold',diamond:'Diamond',uncut:'Uncut',precious:'Precious',platinum:'Platinum',silver:'Silver'};
    const catColors = {gold:'#D4A017',diamond:'#4FC3F7',uncut:'#AB47BC',precious:'#E91E63',platinum:'#78909C',silver:'#B0BEC5'};

    categories.forEach(cat => {
      html += `<tr>`;
      html += `<td style="padding:8px 10px;border:1px solid #e0e0e0;font-weight:600"><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${catColors[cat]};margin-right:6px"></span>${catLabels[cat]}</td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-bills" value="0" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-gross-wt" value="0" step="0.001" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-net-wt" value="0" step="0.001" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-amount" value="0" step="0.01" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-making" value="0" step="0.01" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `<td style="padding:4px;border:1px solid #e0e0e0"><input type="number" id="calc-${cat}-gp" value="0" step="0.01" min="0" style="width:100%;padding:6px;border:1px solid #e8e8e8;border-radius:4px;text-align:right;font-size:13px" oninput="liveCalcPreview()"></td>`;
      html += `</tr>`;
    });

    // Totals row
    html += '<tr style="background:#f8f9fa;font-weight:700">';
    html += '<td style="padding:10px;border:1px solid #e0e0e0">TOTALS</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-bills">0</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-gross-wt">0.000</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-net-wt">0.000</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-amount">0.00</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-making">0.00</td>';
    html += '<td style="padding:10px;border:1px solid #e0e0e0;text-align:right" id="calc-total-gp">0.00</td>';
    html += '</tr>';

    html += '</tbody></table></div>';

    // Notes
    html += '<div style="margin-bottom:16px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">NOTES (optional)</label>';
    html += '<textarea id="calc-notes" rows="2" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;resize:vertical" placeholder="Any additional notes..."></textarea></div>';

    // Action buttons
    html += '<div style="display:flex;gap:10px;margin-bottom:20px;flex-wrap:wrap">';
    html += '<button onclick="calculateIncentive()" style="padding:10px 24px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px;font-weight:600">Calculate Incentive</button>';
    html += '<button onclick="saveSalesEntry()" style="padding:10px 24px;background:#4361ee;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px;font-weight:600">Save Entry</button>';
    html += '<button onclick="saveSalesEntry(true)" style="padding:10px 24px;background:#e76f51;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px;font-weight:600">Save & Calculate</button>';
    html += '<button onclick="clearCalcForm()" style="padding:10px 24px;background:#eee;color:#333;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:14px">Clear</button>';
    html += '</div>';

    // Result area
    html += '<div id="calc-result" style="display:none"></div>';

    // Saved entries section
    html += '<div id="calc-saved-entries" style="margin-top:20px"></div>';

    html += '</div>';
    c.innerHTML = html;

    // Store data globally for the calculator
    window._calcUsers = users;
    window._calcBranches = branches;
    window._calcCurrentEntryId = null;

    // Load recent entries
    loadSavedEntries();

  } catch(e) {
    c.innerHTML = `<div class="card"><h3 style="color:red">Error loading calculator</h3><p>${e.message}</p></div>`;
  }
}

function onCalcBranchChange() {
  const branchId = document.getElementById('calc-branch').value;
  const empSelect = document.getElementById('calc-employee');
  const options = empSelect.querySelectorAll('option');
  options.forEach(opt => {
    if (!opt.value) return;
    if (!branchId || opt.dataset.branch === branchId) {
      opt.style.display = '';
    } else {
      opt.style.display = 'none';
    }
  });
}

function liveCalcPreview() {
  const categories = ['gold','diamond','uncut','precious','platinum','silver'];
  let totalBills=0, totalGrossWt=0, totalNetWt=0, totalAmount=0, totalMaking=0, totalGP=0;

  categories.forEach(cat => {
    totalBills += parseInt(document.getElementById(`calc-${cat}-bills`).value) || 0;
    totalGrossWt += parseFloat(document.getElementById(`calc-${cat}-gross-wt`).value) || 0;
    totalNetWt += parseFloat(document.getElementById(`calc-${cat}-net-wt`).value) || 0;
    totalAmount += parseFloat(document.getElementById(`calc-${cat}-amount`).value) || 0;
    totalMaking += parseFloat(document.getElementById(`calc-${cat}-making`).value) || 0;
    totalGP += parseFloat(document.getElementById(`calc-${cat}-gp`).value) || 0;
  });

  document.getElementById('calc-total-bills').textContent = totalBills;
  document.getElementById('calc-total-gross-wt').textContent = totalGrossWt.toFixed(3);
  document.getElementById('calc-total-net-wt').textContent = totalNetWt.toFixed(3);
  document.getElementById('calc-total-amount').textContent = totalAmount.toFixed(2);
  document.getElementById('calc-total-making').textContent = totalMaking.toFixed(2);
  document.getElementById('calc-total-gp').textContent = totalGP.toFixed(2);

  const target = parseFloat(document.getElementById('calc-target').value) || 0;
  const badge = document.getElementById('calc-achievement-badge');
  if (target > 0) {
    const pct = (totalAmount / target * 100).toFixed(1);
    let color = pct >= 100 ? '#2d6a4f' : pct >= 80 ? '#e9c46a' : pct >= 60 ? '#f4a261' : '#e76f51';
    badge.innerHTML = `<span style="padding:4px 12px;background:${color};color:#fff;border-radius:12px;font-weight:600">${pct}% Achievement</span> <span style="color:#888;font-size:12px">(AED ${totalAmount.toFixed(2)} / ${target.toFixed(2)})</span>`;
  } else {
    badge.innerHTML = '<span style="color:#888;font-size:12px">Set target to see achievement %</span>';
  }
}

function getCalcFormData() {
  const categories = ['gold','diamond','uncut','precious','platinum','silver'];
  const data = {};
  categories.forEach(cat => {
    data[cat] = {
      num_bills: parseInt(document.getElementById(`calc-${cat}-bills`).value) || 0,
      gross_weight_gm: parseFloat(document.getElementById(`calc-${cat}-gross-wt`).value) || 0,
      net_weight_gm: parseFloat(document.getElementById(`calc-${cat}-net-wt`).value) || 0,
      total_amount: parseFloat(document.getElementById(`calc-${cat}-amount`).value) || 0,
      making_charge: parseFloat(document.getElementById(`calc-${cat}-making`).value) || 0,
      gross_profit: parseFloat(document.getElementById(`calc-${cat}-gp`).value) || 0,
    };
  });
  data.employee_id = document.getElementById('calc-employee').value;
  data.branch_id = document.getElementById('calc-branch').value;
  data.period_month = parseInt(document.getElementById('calc-month').value);
  data.period_year = parseInt(document.getElementById('calc-year').value);
  data.target_amount = parseFloat(document.getElementById('calc-target').value) || 0;
  data.notes = document.getElementById('calc-notes').value;
  data.source = 'manual';
  return data;
}

function populateCalcForm(entry) {
  const categories = ['gold','diamond','uncut','precious','platinum','silver'];
  categories.forEach(cat => {
    const d = entry[cat] || {};
    document.getElementById(`calc-${cat}-bills`).value = d.num_bills || 0;
    document.getElementById(`calc-${cat}-gross-wt`).value = d.gross_weight_gm || 0;
    document.getElementById(`calc-${cat}-net-wt`).value = d.net_weight_gm || 0;
    document.getElementById(`calc-${cat}-amount`).value = d.total_amount || 0;
    document.getElementById(`calc-${cat}-making`).value = d.making_charge || 0;
    document.getElementById(`calc-${cat}-gp`).value = d.gross_profit || 0;
  });
  document.getElementById('calc-target').value = entry.target_amount || 0;
  document.getElementById('calc-notes').value = entry.notes || '';
  if (entry.employee_id) document.getElementById('calc-employee').value = entry.employee_id;
  if (entry.branch_id) document.getElementById('calc-branch').value = entry.branch_id;
  if (entry.period_month) document.getElementById('calc-month').value = entry.period_month;
  if (entry.period_year) document.getElementById('calc-year').value = entry.period_year;
  window._calcCurrentEntryId = entry.entry_id || null;
  liveCalcPreview();
}

function clearCalcForm() {
  const categories = ['gold','diamond','uncut','precious','platinum','silver'];
  categories.forEach(cat => {
    ['bills','gross-wt','net-wt','amount','making','gp'].forEach(f => {
      document.getElementById(`calc-${cat}-${f}`).value = 0;
    });
  });
  document.getElementById('calc-target').value = 0;
  document.getElementById('calc-notes').value = '';
  document.getElementById('calc-result').style.display = 'none';
  window._calcCurrentEntryId = null;
  liveCalcPreview();
}

async function loadExistingSalesEntry() {
  const empId = document.getElementById('calc-employee').value;
  const branchId = document.getElementById('calc-branch').value;
  const month = document.getElementById('calc-month').value;
  const year = document.getElementById('calc-year').value;

  if (!empId || !branchId) {
    alert('Please select a branch and employee first.');
    return;
  }

  try {
    const res = await fetch(`${API}/sales-entries?employee_id=${empId}&branch_id=${branchId}&month=${month}&year=${year}`);
    if (!res.ok) throw new Error('Failed to load entries');
    const data = await res.json();
    if (data.entries && data.entries.length > 0) {
      populateCalcForm(data.entries[0]);
      showToast('Loaded existing entry', 'info');
    } else {
      clearCalcForm();
      document.getElementById('calc-employee').value = empId;
      document.getElementById('calc-branch').value = branchId;
      showToast('No existing entry found. Starting fresh.', 'info');
    }
  } catch(e) {
    showToast('Error loading entry: ' + e.message, 'error');
  }
}

async function saveSalesEntry(andCalculate) {
  const data = getCalcFormData();
  if (!data.employee_id || !data.branch_id) {
    alert('Please select a branch and employee.');
    return;
  }

  try {
    let res;
    if (window._calcCurrentEntryId) {
      // Update existing
      res = await fetch(`${API}/sales-entries/${window._calcCurrentEntryId}?updated_by=${currentUser.employee_id}`, {
        method: 'PUT',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(data)
      });
    } else {
      // Create new
      res = await fetch(`${API}/sales-entries?created_by=${currentUser.employee_id}`, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(data)
      });
    }

    if (!res.ok) {
      const err = await res.json().catch(()=>({detail:'Unknown error'}));
      throw new Error(err.detail || 'Save failed');
    }

    const result = await res.json();
    window._calcCurrentEntryId = result.entry?.entry_id || window._calcCurrentEntryId;
    showToast('Sales entry saved!', 'success');
    loadSavedEntries();

    if (andCalculate && window._calcCurrentEntryId) {
      await calculateIncentiveForEntry(window._calcCurrentEntryId);
    }
  } catch(e) {
    showToast('Error: ' + e.message, 'error');
  }
}

async function calculateIncentive() {
  const data = getCalcFormData();
  if (!data.branch_id) { alert('Please select a branch.'); return; }

  // Use quick-calculate (no save needed)
  const categories = ['gold','diamond','uncut','precious','platinum','silver'];
  let totalSales = 0, totalGP = 0, totalBills = 0;
  categories.forEach(cat => {
    totalSales += data[cat].total_amount;
    totalGP += data[cat].gross_profit;
    totalBills += data[cat].num_bills;
  });

  const params = new URLSearchParams({
    branch_id: data.branch_id,
    gold_net_weight_gm: data.gold.net_weight_gm,
    diamond_sale_value: data.diamond.total_amount,
    precious_sale_value: data.precious.total_amount,
    uncut_sale_value: data.uncut.total_amount,
    platinum_sale_value: data.platinum.total_amount,
    silver_sale_value: data.silver.total_amount,
    num_bills: totalBills,
    total_sales: totalSales,
    gross_profit: totalGP,
    target_amount: data.target_amount,
  });

  try {
    const res = await fetch(`${API}/sales-entries/quick-calculate?${params}`, {method: 'POST'});
    if (!res.ok) throw new Error('Calculation failed');
    const result = await res.json();
    renderCalcResult(result, data);
  } catch(e) {
    showToast('Calculation error: ' + e.message, 'error');
  }
}

async function calculateIncentiveForEntry(entryId) {
  try {
    const res = await fetch(`${API}/sales-entries/${entryId}/calculate`, {method:'POST'});
    if (!res.ok) throw new Error('Calculation failed');
    const result = await res.json();
    renderCalcResult(result);
    loadSavedEntries();
  } catch(e) {
    showToast('Calculation error: ' + e.message, 'error');
  }
}

function renderCalcResult(result, inputData) {
  const div = document.getElementById('calc-result');
  div.style.display = 'block';

  let html = '<div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:24px;color:#fff;margin-bottom:16px">';
  html += '<h3 style="margin:0 0 16px 0;font-size:16px;font-weight:700;color:#fff">Incentive Calculation Result</h3>';

  // Summary row
  html += '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:20px">';
  html += `<div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center">
    <div style="font-size:11px;color:#aaa;text-transform:uppercase">Total Sales</div>
    <div style="font-size:20px;font-weight:700;color:#4FC3F7">AED ${(result.total_sales||0).toLocaleString()}</div>
  </div>`;
  html += `<div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center">
    <div style="font-size:11px;color:#aaa;text-transform:uppercase">Target Achievement</div>
    <div style="font-size:20px;font-weight:700;color:#e9c46a">${(result.target_achievement_pct||0).toFixed(1)}%</div>
  </div>`;
  html += `<div style="background:rgba(255,255,255,0.1);border-radius:8px;padding:12px;text-align:center">
    <div style="font-size:11px;color:#aaa;text-transform:uppercase">Slab Applied</div>
    <div style="font-size:14px;font-weight:600;color:#fff">${result.matched_slab_range || '-'}</div>
  </div>`;
  html += `<div style="background:rgba(45,106,79,0.8);border-radius:8px;padding:12px;text-align:center">
    <div style="font-size:11px;color:#aaa;text-transform:uppercase">Total Incentive</div>
    <div style="font-size:24px;font-weight:800;color:#2ecc71">AED ${(result.total_incentive_aed||0).toLocaleString()}</div>
  </div>`;
  html += '</div>';

  // Breakdown table
  if (result.breakdown) {
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px;color:#eee">';
    html += '<tr style="border-bottom:1px solid rgba(255,255,255,0.2)"><th style="padding:8px;text-align:left">Category</th><th style="text-align:right;padding:8px">Value</th><th style="text-align:right;padding:8px">Rate</th><th style="text-align:right;padding:8px;font-weight:700">Incentive (AED)</th></tr>';
    const catLabels = {gold:'Gold',diamond:'Diamond',uncut:'Uncut',precious:'Precious',platinum:'Platinum',silver:'Silver',bills:'Bills',gp_bonus:'GP Bonus'};
    for (const [key, val] of Object.entries(result.breakdown)) {
      const label = catLabels[key] || key;
      const value = val.value !== undefined ? val.value : (val.gp_collected !== undefined ? `GP: ${val.gp_pct}%` : '-');
      const rate = val.rate || (val.bonus_pct !== undefined ? `${val.bonus_pct}%` : '-');
      const aed = val.aed !== undefined ? val.aed : 0;
      const rowStyle = aed > 0 ? 'color:#2ecc71' : 'color:#888';
      html += `<tr style="border-bottom:1px solid rgba(255,255,255,0.1)"><td style="padding:6px 8px">${label}</td><td style="text-align:right;padding:6px 8px">${typeof value === 'number' ? value.toLocaleString() : value}</td><td style="text-align:right;padding:6px 8px">${rate}</td><td style="text-align:right;padding:6px 8px;font-weight:600;${rowStyle}">${aed.toFixed(2)}</td></tr>`;
    }
    html += `<tr style="font-weight:700;border-top:2px solid rgba(255,255,255,0.3)"><td style="padding:10px 8px" colspan="3">TOTAL INCENTIVE</td><td style="text-align:right;padding:10px 8px;color:#2ecc71;font-size:16px">AED ${(result.total_incentive_aed||0).toFixed(2)}</td></tr>`;
    html += '</table>';
  }

  html += '</div>';
  div.innerHTML = html;
}

async function loadSavedEntries() {
  const div = document.getElementById('calc-saved-entries');
  if (!div) return;

  try {
    const res = await fetch(`${API}/sales-entries?limit=10`);
    if (!res.ok) return;
    const data = await res.json();
    if (!data.entries || data.entries.length === 0) {
      div.innerHTML = '<p style="color:#888;font-size:13px;padding:8px">No saved entries yet.</p>';
      return;
    }

    let html = '<h4 style="margin:0 0 12px 0;font-size:15px;color:#1a1a2e;font-weight:600">Recent Sales Entries</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px">';
    html += '<thead><tr style="background:#f0f2f5"><th style="padding:8px;border:1px solid #e0e0e0;text-align:left">Employee</th><th style="padding:8px;border:1px solid #e0e0e0">Branch</th><th style="padding:8px;border:1px solid #e0e0e0">Period</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Total Sales</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Incentive</th><th style="padding:8px;border:1px solid #e0e0e0;text-align:right">Status</th><th style="padding:8px;border:1px solid #e0e0e0">Actions</th></tr></thead><tbody>';

    const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    data.entries.forEach(e => {
      const incentive = e.total_incentive_aed ? `AED ${e.total_incentive_aed.toFixed(2)}` : '-';
      const statusColor = e.status === 'approved' ? '#2d6a4f' : e.status === 'submitted' ? '#4361ee' : '#888';
      html += `<tr>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0">${e.employee_name || e.employee_id}</td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:center">${e.branch_name || e.branch_id}</td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:center">${monthNames[e.period_month]} ${e.period_year}</td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:right;font-weight:600">AED ${(e.total_sales||0).toLocaleString()}</td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:right;font-weight:600;color:#2d6a4f">${incentive}</td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:center"><span style="padding:2px 8px;border-radius:8px;font-size:11px;background:${statusColor};color:#fff">${e.status||'draft'}</span></td>`;
      html += `<td style="padding:8px;border:1px solid #e0e0e0;text-align:center">`;
      html += `<button onclick="loadEntryIntoCalc('${e.entry_id}')" style="padding:4px 8px;background:#4361ee;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:11px;margin-right:4px">Load</button>`;
      html += `<button onclick="calculateIncentiveForEntry('${e.entry_id}')" style="padding:4px 8px;background:#2d6a4f;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:11px;margin-right:4px">Calc</button>`;
      html += `<button onclick="deleteEntry('${e.entry_id}')" style="padding:4px 8px;background:#e76f51;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:11px">Del</button>`;
      html += `</td></tr>`;
    });

    html += '</tbody></table>';
    div.innerHTML = html;
  } catch(e) {
    div.innerHTML = '';
  }
}

async function loadEntryIntoCalc(entryId) {
  try {
    const res = await fetch(`${API}/sales-entries/${entryId}`);
    if (!res.ok) throw new Error('Failed to load');
    const data = await res.json();
    populateCalcForm(data.entry);
    showToast('Entry loaded', 'success');
    window.scrollTo({top:0, behavior:'smooth'});
  } catch(e) {
    showToast('Error: ' + e.message, 'error');
  }
}

async function deleteEntry(entryId) {
  if (!confirm('Delete this sales entry?')) return;
  try {
    const res = await fetch(`${API}/sales-entries/${entryId}?deleted_by=${currentUser.employee_id}`, {method:'DELETE'});
    if (!res.ok) throw new Error('Delete failed');
    showToast('Entry deleted', 'success');
    loadSavedEntries();
    if (window._calcCurrentEntryId === entryId) {
      window._calcCurrentEntryId = null;
    }
  } catch(e) {
    showToast('Error: ' + e.message, 'error');
  }
}


// ============== ERP INTEGRATION CONFIG ==============

async function renderERPIntegration(c) {
  c.innerHTML = '<div class="card"><h3>Loading ERP Integration...</h3></div>';
  try {
    const res = await fetch(API+'/erp/config');
    if (!res.ok) throw new Error('Failed to load ERP config');
    const data = await res.json();
    const configs = data.configs || [];

    let html = '<div class="card">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">';
    html += '<div><h3 style="margin:0;font-size:18px;font-weight:700;color:#1a1a2e">JewelStep ERP Integration</h3>';
    html += '<p style="color:#666;font-size:13px;margin:4px 0 0">Connect Nishka One to JewelStep for automatic sales data synchronization.</p></div>';
    html += '<button onclick="showERPConfigForm()" style="padding:8px 16px;background:#4361ee;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px">+ New Config</button>';
    html += '</div>';

    // Connection status
    if (configs.length > 0) {
      const active = configs.find(c => c.is_active);
      if (active) {
        html += '<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;padding:16px;margin-bottom:20px">';
        html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">';
        html += '<span style="width:10px;height:10px;border-radius:50%;background:#22c55e;display:inline-block"></span>';
        html += '<span style="font-weight:600;color:#166534">Active Configuration</span>';
        html += '</div>';
        html += `<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;font-size:13px">`;
        html += `<div><span style="color:#666">Base URL:</span> <strong>${active.base_url}</strong></div>`;
        html += `<div><span style="color:#666">Auth:</span> <strong>${active.auth_method === 'api_token' ? 'API Token' : 'JWT'}</strong></div>`;
        html += `<div><span style="color:#666">Last Sync:</span> <strong>${active.last_sync_at || 'Never'}</strong></div>`;
        html += '</div>';
        html += `<div style="margin-top:12px">`;
        html += `<button onclick="testERPConnection('${active.config_id}')" style="padding:6px 14px;background:#4361ee;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:12px;margin-right:8px">Test Connection</button>`;
        html += `<button onclick="deleteERPConfig('${active.config_id}')" style="padding:6px 14px;background:#eee;color:#e76f51;border:1px solid #e76f51;border-radius:4px;cursor:pointer;font-size:12px">Remove</button>`;
        html += '</div>';
        html += '</div>';
      }
    } else {
      html += '<div style="background:#fef9c3;border:1px solid #fde68a;border-radius:8px;padding:16px;margin-bottom:20px;text-align:center">';
      html += '<p style="margin:0;color:#854d0e;font-size:14px">No ERP integration configured yet. Click "+ New Config" to connect to JewelStep.</p>';
      html += '</div>';
    }

    // Test result area
    html += '<div id="erp-test-result" style="display:none;margin-bottom:20px"></div>';

    // Config form (hidden)
    html += '<div id="erp-config-form" style="display:none;background:#f8f9fa;border-radius:8px;padding:20px;margin-bottom:20px">';
    html += '<h4 style="margin:0 0 16px 0;font-size:15px;font-weight:600">Configure JewelStep Connection</h4>';

    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">BASE URL</label>';
    html += '<input type="text" id="erp-base-url" value="https://apinishka.jewelstep.com" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">AUTH METHOD</label>';
    html += '<select id="erp-auth-method" onchange="toggleERPAuthFields()" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
    html += '<option value="api_token">API Token (Recommended)</option>';
    html += '<option value="jwt">JWT (Session-based)</option>';
    html += '</select></div>';
    html += '</div>';

    // API Token fields
    html += '<div id="erp-token-fields">';
    html += '<div style="margin-bottom:12px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">API TOKEN (from JewelStep API Integration page)</label>';
    html += '<input type="text" id="erp-api-token" placeholder="Paste your NISHKA ONE token here" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '</div>';

    // JWT fields (hidden by default)
    html += '<div id="erp-jwt-fields" style="display:none">';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:12px">';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">USERNAME</label><input type="text" id="erp-jwt-user" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">PASSWORD</label><input type="password" id="erp-jwt-pass" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">COMPANY REG ID</label><input type="text" id="erp-jwt-crid" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '</div>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:12px">';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH ID</label><input type="number" id="erp-jwt-branch" value="1" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">COMPANY ID</label><input type="number" id="erp-jwt-company" value="1" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '<div><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">FINANCIAL YEAR ID</label><input type="number" id="erp-jwt-fy" value="1" style="width:100%;padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"></div>';
    html += '</div>';
    html += '</div>';

    html += '<div style="display:flex;gap:8px">';
    html += '<button onclick="saveERPConfig()" style="padding:8px 20px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px">Save Configuration</button>';
    html += '<button onclick="hideERPConfigForm()" style="padding:8px 20px;background:#eee;color:#333;border:none;border-radius:6px;cursor:pointer;font-size:13px">Cancel</button>';
    html += '</div>';
    html += '</div>';

    // Sync Log
    html += '<div id="erp-sync-log"></div>';

    html += '</div>';
    c.innerHTML = html;

    loadSyncLog();
  } catch(e) {
    c.innerHTML = `<div class="card"><h3 style="color:red">Error</h3><p>${e.message}</p></div>`;
  }
}

function showERPConfigForm() {
  document.getElementById('erp-config-form').style.display = 'block';
}
function hideERPConfigForm() {
  document.getElementById('erp-config-form').style.display = 'none';
}

function toggleERPAuthFields() {
  const method = document.getElementById('erp-auth-method').value;
  document.getElementById('erp-token-fields').style.display = method === 'api_token' ? '' : 'none';
  document.getElementById('erp-jwt-fields').style.display = method === 'jwt' ? '' : 'none';
}

async function saveERPConfig() {
  const method = document.getElementById('erp-auth-method').value;
  const body = {
    erp_name: 'jewelstep',
    base_url: document.getElementById('erp-base-url').value,
    auth_method: method,
    is_active: true,
  };

  if (method === 'api_token') {
    body.api_token = document.getElementById('erp-api-token').value;
    if (!body.api_token) { alert('Please enter the API token.'); return; }
  } else {
    body.jwt_username = document.getElementById('erp-jwt-user').value;
    body.jwt_password = document.getElementById('erp-jwt-pass').value;
    body.jwt_crid = document.getElementById('erp-jwt-crid').value;
    body.jwt_branch_id = parseInt(document.getElementById('erp-jwt-branch').value) || 1;
    body.jwt_company_id = parseInt(document.getElementById('erp-jwt-company').value) || 1;
    body.jwt_financial_year_id = parseInt(document.getElementById('erp-jwt-fy').value) || 1;
  }

  try {
    const res = await fetch(`${API}/erp/config?created_by=${currentUser.employee_id}`, {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify(body)
    });
    if (!res.ok) throw new Error('Save failed');
    showToast('ERP configuration saved!', 'success');
    navigate('erp-integration');
  } catch(e) {
    showToast('Error: ' + e.message, 'error');
  }
}

async function testERPConnection(configId) {
  const resultDiv = document.getElementById('erp-test-result');
  resultDiv.style.display = 'block';
  resultDiv.innerHTML = '<div style="padding:12px;background:#f0f2f5;border-radius:6px;text-align:center"><span style="color:#666">Testing connection...</span></div>';

  try {
    const res = await fetch(`${API}/erp/test-connection${configId ? '?config_id='+configId : ''}`, {method:'POST'});
    const data = await res.json();
    if (data.status === 'connected') {
      resultDiv.innerHTML = '<div style="padding:12px;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px"><span style="color:#166534;font-weight:600">Connected successfully!</span> ' + data.message + '</div>';
    } else {
      resultDiv.innerHTML = `<div style="padding:12px;background:#fef2f2;border:1px solid #fecaca;border-radius:6px"><span style="color:#991b1b;font-weight:600">Connection failed:</span> ${data.message}</div>`;
    }
  } catch(e) {
    resultDiv.innerHTML = `<div style="padding:12px;background:#fef2f2;border:1px solid #fecaca;border-radius:6px"><span style="color:#991b1b">Error:</span> ${e.message}</div>`;
  }
}

async function deleteERPConfig(configId) {
  if (!confirm('Remove this ERP configuration?')) return;
  try {
    await fetch(`${API}/erp/config/${configId}?deleted_by=${currentUser.employee_id}`, {method:'DELETE'});
    showToast('Config removed', 'success');
    navigate('erp-integration');
  } catch(e) {
    showToast('Error: ' + e.message, 'error');
  }
}

async function loadSyncLog() {
  const div = document.getElementById('erp-sync-log');
  if (!div) return;
  try {
    const res = await fetch(API+'/erp/sync-log?limit=5');
    if (!res.ok) return;
    const data = await res.json();
    if (!data.logs || data.logs.length === 0) {
      div.innerHTML = '<p style="color:#888;font-size:13px;margin-top:12px">No sync history yet.</p>';
      return;
    }
    let html = '<h4 style="margin:16px 0 8px;font-size:14px;font-weight:600;color:#1a1a2e">Recent Sync Log</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    data.logs.forEach(l => {
      html += `<tr style="border-bottom:1px solid #eee"><td style="padding:6px">${l.synced_at||''}</td><td style="padding:6px">${l.status||''}</td><td style="padding:6px">${l.records_synced||0} records</td><td style="padding:6px;color:#888">${l.message||''}</td></tr>`;
    });
    html += '</table>';
    div.innerHTML = html;
  } catch(e) { /* ignore */ }
}

// ============== TOAST HELPER ==============
function showToast(message, type) {
  let toast = document.getElementById('global-toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'global-toast';
    toast.style.cssText = 'position:fixed;top:20px;right:20px;padding:12px 20px;border-radius:8px;font-size:14px;z-index:10000;transition:opacity 0.3s;box-shadow:0 4px 12px rgba(0,0,0,0.15)';
    document.body.appendChild(toast);
  }
  const colors = {success:'#2d6a4f',error:'#e76f51',info:'#4361ee'};
  toast.style.background = colors[type] || '#333';
  toast.style.color = '#fff';
  toast.style.opacity = '1';
  toast.textContent = message;
  clearTimeout(toast._timeout);
  toast._timeout = setTimeout(() => { toast.style.opacity = '0'; }, 3000);
}
