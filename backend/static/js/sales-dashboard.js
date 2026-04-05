/* ===================================================================
   Sales Dashboard - Role-based Performance Dashboard (Admin Portal)
   Shows sales performance, targets, incentives, and rankings.
   Configurable visibility per role.
   =================================================================== */

let _dashPerf = null;
let _dashVisibility = null;

async function renderSalesDashboard(c) {
  c.innerHTML = '<div class="card"><h3>Loading Sales Dashboard...</h3></div>';

  // Fetch visibility settings and branches
  let branches = [];
  try {
    const [visRes, brRes] = await Promise.all([
      fetch(API + '/sales-dashboard/visibility'),
      fetch(API + '/excel-upload/branches')
    ]);
    if (visRes.ok) _dashVisibility = (await visRes.json()).roles || {};
    if (brRes.ok) branches = (await brRes.json()).branches || [];
  } catch(e) { console.error(e); }

  const now = new Date();
  const curMonth = now.getMonth() + 1;
  const curYear = now.getFullYear();

  let html = '<div class="card">';
  html += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">';
  html += '<div>';
  html += '<h3 style="margin:0;color:#1a1a2e;font-size:18px;font-weight:700" data-testid="sales-dashboard-title">Sales Dashboard</h3>';
  html += '<p style="color:#666;font-size:13px;margin:2px 0 0">Performance, Targets, Achievement & Incentives</p>';
  html += '</div>';
  html += '<button onclick="openVisibilitySettings()" data-testid="visibility-settings-btn" style="padding:6px 14px;background:#f0f2f5;color:#555;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px"><i class="fa fa-cog" style="margin-right:4px"></i>Visibility Settings</button>';
  html += '</div>';

  // Filters
  html += '<div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:16px;padding:14px;background:#f8f9fa;border-radius:8px;border:1px solid #e9ecef">';

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">MONTH</label>';
  html += '<select id="dash-month" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="dash-month">';
  const monthNames = ['','January','February','March','April','May','June','July','August','September','October','November','December'];
  for (let m = 1; m <= 12; m++) {
    html += `<option value="${m}" ${m===curMonth?'selected':''}>${monthNames[m]}</option>`;
  }
  html += '</select></div>';

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">YEAR</label>';
  html += `<input type="number" id="dash-year" value="${curYear}" min="2024" max="2030" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px;width:80px" data-testid="dash-year"></div>`;

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH</label>';
  html += '<select id="dash-branch" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="dash-branch">';
  html += '<option value="">All Branches</option>';
  branches.forEach(b => { html += `<option value="${b}">${b}</option>`; });
  html += '</select></div>';

  html += '<div><button onclick="loadDashboard()" data-testid="dash-load-btn" style="padding:8px 20px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600"><i class="fa fa-bar-chart" style="margin-right:6px"></i>Load Dashboard</button></div>';
  html += '</div>';

  // Dashboard content
  html += '<div id="dash-content"></div>';

  // Target Management
  html += '<div id="dash-targets" style="margin-top:24px"></div>';

  // Visibility Modal
  html += '<div id="visibility-modal" style="display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:1000;display:none;align-items:center;justify-content:center"></div>';

  html += '</div>';
  c.innerHTML = html;

  // Auto-load current month
  loadDashboard();
}


async function loadDashboard() {
  const month = parseInt(document.getElementById('dash-month').value);
  const year = parseInt(document.getElementById('dash-year').value);
  const branch = document.getElementById('dash-branch').value;
  const content = document.getElementById('dash-content');

  content.innerHTML = '<div style="text-align:center;padding:20px;color:#888"><i class="fa fa-spinner fa-spin"></i> Loading performance data...</div>';

  try {
    let url = API + `/sales-dashboard/performance?month=${month}&year=${year}`;
    if (branch) url += `&branch=${encodeURIComponent(branch)}`;

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load data');
    _dashPerf = await res.json();

    renderDashboardContent(_dashPerf, month, year);
    renderTargetManagement(month, year);
  } catch(e) {
    content.innerHTML = `<div style="padding:20px;color:#e76f51;text-align:center"><i class="fa fa-exclamation-triangle"></i> ${e.message}</div>`;
  }
}


function renderDashboardContent(data, month, year) {
  const content = document.getElementById('dash-content');
  if (!data.salespeople || data.salespeople.length === 0) {
    content.innerHTML = '<div style="padding:30px;text-align:center;color:#888">No sales data found for this period. Upload Excel data in Sales Analysis first.</div>';
    return;
  }

  const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  let html = '';

  // Last data date info
  if (data.last_data_date) {
    const parts = data.last_data_date.split('-');
    const formatted = parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : data.last_data_date;
    html += `<div style="background:#FDF2F4;border:1px solid #F0D4DB;border-radius:8px;padding:8px 14px;margin-bottom:14px;font-size:12px;color:#C04365;font-weight:600" data-testid="dash-last-date">`;
    html += `<i class="fa fa-calendar-check-o" style="margin-right:5px"></i>Data available till ${formatted}`;
    html += `</div>`;
  }

  // Group salespeople by branch for drill-down
  const branchSPMap = {};
  data.salespeople.forEach(sp => {
    if (!branchSPMap[sp.branch]) branchSPMap[sp.branch] = [];
    branchSPMap[sp.branch].push(sp);
  });

  // Branch summary cards WITH drill-down
  if (data.branch_summary && data.branch_summary.length > 0) {
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px;margin-bottom:20px" data-testid="dash-branch-cards">';
    data.branch_summary.forEach((bs, idx) => {
      const achColor = bs.achievement_pct >= 100 ? '#2d6a4f' : bs.achievement_pct >= 80 ? '#e9c46a' : '#e76f51';
      const barWidth = Math.min(bs.achievement_pct, 150);
      const spList = branchSPMap[bs.branch] || [];
      html += `<div style="background:#fff;border:1px solid #e0e0e0;border-radius:10px;overflow:hidden;border-left:4px solid ${achColor}">`;
      html += `<div style="padding:16px;cursor:pointer" onclick="toggleBranchDrill(${idx})" data-testid="dash-branch-card-${bs.branch}">`;
      html += `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">`;
      html += `<span style="font-weight:700;color:#1a1a2e;font-size:15px">${bs.branch}</span>`;
      html += `<div style="display:flex;align-items:center;gap:8px">`;
      html += `<span style="font-size:20px;font-weight:800;color:${achColor}">${bs.achievement_pct}%</span>`;
      html += `<i class="fa fa-chevron-down branch-drill-icon" id="drill-icon-${idx}" style="color:#888;transition:transform 0.2s;font-size:12px"></i>`;
      html += `</div></div>`;
      // Progress bar
      html += `<div style="background:#f0f0f0;border-radius:4px;height:8px;margin-bottom:10px;overflow:hidden">`;
      html += `<div style="width:${Math.min(barWidth, 100)}%;height:100%;background:${achColor};border-radius:4px;transition:width 0.5s"></div>`;
      html += `</div>`;
      html += `<div style="font-size:12px;color:#555;line-height:1.8">`;
      html += `Sales: <strong>AED ${bs.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</strong> &bull; `;
      html += `Target: <strong>AED ${bs.target_amount.toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
      html += `Profit: <strong style="color:${bs.total_profit>=0?'#2d6a4f':'#e76f51'}">AED ${bs.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</strong> &bull; `;
      html += `Bills: <strong>${bs.total_bills}</strong> &bull; Team: <strong>${bs.salespeople_count}</strong><br>`;
      html += `Incentive: <strong style="color:#4361ee">AED ${bs.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</strong>`;
      html += `</div></div>`;
      // Drill-down: salespeople list (hidden by default)
      html += `<div id="drill-content-${idx}" style="display:none;border-top:1px solid #e0e0e0;padding:12px 16px;background:#f8f9fa" data-testid="drill-content-${bs.branch}">`;
      if (spList.length > 0) {
        html += `<div style="font-size:11px;font-weight:600;color:#888;margin-bottom:6px;text-transform:uppercase">Team Members (${spList.length})</div>`;
        spList.forEach((sp, si) => {
          const spAchColor = sp.achievement_pct >= 100 ? '#2d6a4f' : sp.achievement_pct >= 80 ? '#e9c46a' : '#e76f51';
          const spBg = si % 2 === 0 ? '#fff' : '#f0f2f5';
          html += `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:6px;margin-bottom:4px;background:${spBg};border:1px solid #e9ecef">`;
          html += `<div style="display:flex;align-items:center;gap:8px">`;
          const badge = sp.rank <= 3 ? `<span style="background:#D4A017;color:#fff;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:800">${sp.rank}</span>` : `<span style="background:#e0e0e0;color:#555;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700">${sp.rank}</span>`;
          html += badge;
          html += `<div><div style="font-weight:600;font-size:12px;color:#1a1a2e">${sp.sales_person}</div>`;
          html += `<div style="font-size:11px;color:#888">AED ${sp.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})} &bull; ${sp.total_bills} bills &bull; ${sp.total_gross_wt.toFixed(1)}gm</div>`;
          html += `</div></div>`;
          html += `<div style="text-align:right">`;
          if (sp.target_amount > 0) {
            html += `<div style="font-size:14px;font-weight:800;color:${spAchColor}">${sp.achievement_pct}%</div>`;
          }
          html += `<div style="font-size:11px;color:#4361ee;font-weight:600">AED ${sp.incentive.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</div>`;
          html += `</div></div>`;
        });
      }
      html += `</div></div>`;
    });
    html += '</div>';
  }

  // Full salesperson performance table
  html += `<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e"><i class="fa fa-trophy" style="color:#D4A017;margin-right:6px"></i>Salesperson Performance — ${monthNames[month]} ${year}</h4>`;
  html += '<div style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="dash-performance-table">';
  html += '<thead><tr style="background:#1a1a2e;color:#fff">';
  html += '<th style="padding:10px 8px;text-align:center;width:40px">Rank</th>';
  html += '<th style="padding:10px 12px;text-align:left">Salesperson</th>';
  html += '<th style="padding:10px 8px;text-align:left">Branch</th>';
  html += '<th style="padding:10px 8px;text-align:right">Sales (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Target (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:center;width:120px">Achievement</th>';
  html += '<th style="padding:10px 8px;text-align:right">Profit (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Gross Wt (gm)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Bills</th>';
  html += '<th style="padding:10px 8px;text-align:right">Incentive (AED)</th>';
  html += '</tr></thead><tbody>';

  data.salespeople.forEach((sp, i) => {
    const bg = i % 2 === 0 ? '#fff' : '#f8f9fa';
    const achColor = sp.achievement_pct >= 100 ? '#2d6a4f' : sp.achievement_pct >= 80 ? '#e9c46a' : sp.achievement_pct >= 60 ? '#f4a261' : '#e76f51';
    const rankIcon = sp.rank === 1 ? '<i class="fa fa-trophy" style="color:#D4A017"></i>' : sp.rank === 2 ? '<i class="fa fa-trophy" style="color:#95a5a6"></i>' : sp.rank === 3 ? '<i class="fa fa-trophy" style="color:#cd7f32"></i>' : sp.rank;

    html += `<tr style="background:${bg}">`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center;font-weight:700">${rankIcon}</td>`;
    html += `<td style="padding:8px 12px;border-bottom:1px solid #e0e0e0;font-weight:600">${sp.sales_person}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;font-size:11px">${sp.branch}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">${sp.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${sp.target_amount > 0 ? sp.target_amount.toLocaleString(undefined,{minimumFractionDigits:2}) : '<span style="color:#aaa">Not set</span>'}</td>`;

    // Achievement bar
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center">`;
    if (sp.target_amount > 0) {
      const barW = Math.min(sp.achievement_pct, 150);
      html += `<div style="display:flex;align-items:center;gap:6px">`;
      html += `<div style="flex:1;background:#f0f0f0;border-radius:3px;height:6px;overflow:hidden"><div style="width:${Math.min(barW,100)}%;height:100%;background:${achColor};border-radius:3px"></div></div>`;
      html += `<span style="font-size:11px;font-weight:700;color:${achColor};min-width:40px">${sp.achievement_pct}%</span>`;
      html += `</div>`;
    } else {
      html += '<span style="color:#aaa;font-size:11px">—</span>';
    }
    html += '</td>';

    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;color:${sp.total_profit>=0?'#2d6a4f':'#e76f51'}">${sp.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${sp.total_gross_wt.toFixed(3)}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${sp.total_bills}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:700;color:#4361ee">${sp.incentive.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += '</tr>';
  });

  html += '</tbody></table></div>';

  // Incentive breakdown note
  html += '<div style="margin-top:8px;font-size:11px;color:#888">';
  html += '<i class="fa fa-info-circle" style="margin-right:4px"></i> Incentive = Gold (per gm) + Diamond (% of making) + Precious (% of making) + Uncut (% of making) + Bills bonus. Slab based on target achievement %.';
  html += '</div>';

  content.innerHTML = html;
}

// Toggle branch drill-down expand/collapse
function toggleBranchDrill(idx) {
  const content = document.getElementById('drill-content-' + idx);
  const icon = document.getElementById('drill-icon-' + idx);
  if (!content) return;
  if (content.style.display === 'none') {
    content.style.display = 'block';
    if (icon) icon.style.transform = 'rotate(180deg)';
  } else {
    content.style.display = 'none';
    if (icon) icon.style.transform = 'rotate(0deg)';
  }
}


async function renderTargetManagement(month, year) {
  const container = document.getElementById('dash-targets');
  if (!container) return;

  // Fetch existing targets
  let branchTargets = [], empTargets = [];
  try {
    const [btRes, etRes] = await Promise.all([
      fetch(API + `/sales-dashboard/targets/branch?month=${month}&year=${year}`),
      fetch(API + `/sales-dashboard/targets/employee?month=${month}&year=${year}`)
    ]);
    if (btRes.ok) branchTargets = (await btRes.json()).targets || [];
    if (etRes.ok) empTargets = (await etRes.json()).targets || [];
  } catch(e) {}

  const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  let html = `<h4 style="margin:0 0 12px;font-size:15px;font-weight:700;color:#1a1a2e"><i class="fa fa-bullseye" style="color:#e76f51;margin-right:6px"></i>Target Management — ${monthNames[month]} ${year}</h4>`;

  // Branch targets
  html += '<div style="margin-bottom:16px">';
  html += '<h5 style="margin:0 0 8px;font-size:13px;font-weight:600;color:#555">Branch Targets</h5>';
  html += '<div id="branch-target-rows">';

  // Get all known branches from performance data or from saved targets
  const allBranches = new Set();
  if (_dashPerf) _dashPerf.salespeople.forEach(sp => allBranches.add(sp.branch));
  branchTargets.forEach(bt => allBranches.add(bt.branch));

  Array.from(allBranches).sort().forEach(br => {
    const existing = branchTargets.find(t => t.branch === br);
    const val = existing ? existing.target_amount : '';
    html += `<div style="display:flex;gap:8px;align-items:center;margin-bottom:6px">`;
    html += `<span style="font-size:12px;font-weight:600;min-width:120px">${br}</span>`;
    html += `<input type="number" class="branch-target-input" data-branch="${br}" value="${val}" placeholder="Target AED" style="padding:6px 10px;border:1px solid #ccc;border-radius:6px;font-size:12px;width:150px">`;
    html += `</div>`;
  });

  html += '</div>';
  html += `<button onclick="saveBranchTargets(${month},${year})" data-testid="save-branch-targets-btn" style="margin-top:6px;padding:6px 16px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600"><i class="fa fa-save" style="margin-right:4px"></i>Save Branch Targets</button>`;
  html += '</div>';

  // Employee targets
  html += '<div style="margin-bottom:16px">';
  html += '<h5 style="margin:0 0 8px;font-size:13px;font-weight:600;color:#555">Employee Targets</h5>';
  html += '<div id="emp-target-rows">';

  // Get all salespeople from performance data
  const allSP = [];
  if (_dashPerf) {
    _dashPerf.salespeople.forEach(sp => {
      const existing = empTargets.find(t => t.employee_name === sp.sales_person);
      allSP.push({name: sp.sales_person, branch: sp.branch, target: existing ? existing.target_amount : ''});
    });
  }

  allSP.forEach(sp => {
    html += `<div style="display:flex;gap:8px;align-items:center;margin-bottom:4px">`;
    html += `<span style="font-size:12px;font-weight:600;min-width:160px">${sp.name}</span>`;
    html += `<span style="font-size:11px;color:#888;min-width:90px">${sp.branch}</span>`;
    html += `<input type="number" class="emp-target-input" data-name="${sp.name}" data-branch="${sp.branch}" value="${sp.target}" placeholder="Target AED" style="padding:5px 8px;border:1px solid #ccc;border-radius:6px;font-size:12px;width:140px">`;
    html += `</div>`;
  });

  html += '</div>';
  html += `<button onclick="saveEmployeeTargets(${month},${year})" data-testid="save-emp-targets-btn" style="margin-top:6px;padding:6px 16px;background:#4361ee;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600"><i class="fa fa-save" style="margin-right:4px"></i>Save Employee Targets</button>`;
  html += '</div>';

  container.innerHTML = html;
}


async function saveBranchTargets(month, year) {
  const inputs = document.querySelectorAll('.branch-target-input');
  const data = [];
  inputs.forEach(inp => {
    const val = parseFloat(inp.value);
    if (!isNaN(val) && val > 0) {
      data.push({branch: inp.dataset.branch, month, year, target_amount: val});
    }
  });

  if (data.length === 0) { alert('No targets to save'); return; }

  try {
    const res = await fetch(API + '/sales-dashboard/targets/branch/bulk?created_by=SUPERADMIN', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('Save failed');
    alert(`Saved ${data.length} branch targets`);
    loadDashboard();
  } catch(e) { alert('Error: ' + e.message); }
}


async function saveEmployeeTargets(month, year) {
  const inputs = document.querySelectorAll('.emp-target-input');
  const data = [];
  inputs.forEach(inp => {
    const val = parseFloat(inp.value);
    if (!isNaN(val) && val > 0) {
      data.push({employee_name: inp.dataset.name, branch: inp.dataset.branch, month, year, target_amount: val});
    }
  });

  if (data.length === 0) { alert('No targets to save'); return; }

  try {
    const res = await fetch(API + '/sales-dashboard/targets/employee/bulk?assigned_by=SUPERADMIN', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('Save failed');
    alert(`Saved ${data.length} employee targets`);
    loadDashboard();
  } catch(e) { alert('Error: ' + e.message); }
}


function openVisibilitySettings() {
  const modal = document.getElementById('visibility-modal');
  if (!modal) return;

  const roles = _dashVisibility || {};
  const roleList = ['employee','manager','director','coo','hr','md','chairman','superadmin'];
  const permKeys = ['own_sales','own_target','own_incentive','own_ranking','team_sales','branch_sales','all_branches'];
  const permLabels = {
    'own_sales': 'Own Sales', 'own_target': 'Own Target', 'own_incentive': 'Own Incentive',
    'own_ranking': 'Own Ranking', 'team_sales': 'Team Sales', 'branch_sales': 'Branch Sales', 'all_branches': 'All Branches'
  };

  let html = '<div style="background:#fff;border-radius:12px;padding:24px;max-width:700px;width:90%;max-height:80vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.3)">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<h3 style="margin:0;font-size:16px;font-weight:700;color:#1a1a2e">Sales Dashboard Visibility Settings</h3>';
  html += '<button onclick="document.getElementById(\'visibility-modal\').style.display=\'none\'" style="background:none;border:none;font-size:20px;cursor:pointer;color:#888">&times;</button>';
  html += '</div>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:14px">Configure which sales data each role can see in their dashboard.</p>';

  html += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
  html += '<thead><tr style="background:#f0f2f5"><th style="padding:8px;text-align:left">Role</th>';
  permKeys.forEach(k => {
    html += `<th style="padding:8px;text-align:center;font-size:11px">${permLabels[k]}</th>`;
  });
  html += '</tr></thead><tbody>';

  roleList.forEach(role => {
    const perms = roles[role] || {};
    html += `<tr><td style="padding:6px 8px;border-bottom:1px solid #eee;font-weight:600;text-transform:capitalize">${role}</td>`;
    permKeys.forEach(k => {
      const checked = perms[k] !== false;
      html += `<td style="padding:6px;border-bottom:1px solid #eee;text-align:center">`;
      html += `<input type="checkbox" class="vis-check" data-role="${role}" data-perm="${k}" ${checked?'checked':''} style="cursor:pointer">`;
      html += '</td>';
    });
    html += '</tr>';
  });
  html += '</tbody></table>';

  html += '<div style="margin-top:16px;text-align:right">';
  html += '<button onclick="document.getElementById(\'visibility-modal\').style.display=\'none\'" style="padding:8px 16px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px;margin-right:8px">Cancel</button>';
  html += '<button onclick="saveVisibilitySettings()" data-testid="save-visibility-btn" style="padding:8px 16px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save Settings</button>';
  html += '</div></div>';

  modal.innerHTML = html;
  modal.style.display = 'flex';
}


async function saveVisibilitySettings() {
  const checks = document.querySelectorAll('.vis-check');
  const roles = {};
  checks.forEach(ch => {
    const role = ch.dataset.role;
    const perm = ch.dataset.perm;
    if (!roles[role]) roles[role] = {};
    roles[role][perm] = ch.checked;
  });

  try {
    const res = await fetch(API + '/sales-dashboard/visibility', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(roles)
    });
    if (!res.ok) throw new Error('Save failed');
    _dashVisibility = roles;
    document.getElementById('visibility-modal').style.display = 'none';
    alert('Visibility settings saved');
  } catch(e) { alert('Error: ' + e.message); }
}
