// ========== INCENTIVE SETTINGS ==========
// Currency formatter: >= 1 = "X AED", < 1 = "X Fils"
function formatIncentiveValue(val) {
  if (val === 0 || val === null || val === undefined) return '0';
  if (val >= 1) return val + ' AED';
  return val + ' Fils';
}

// Format for Gold column: >= 1 considered AED, < 1 considered Fils
function formatGoldRate(val) {
  if (val === 0 || val === null || val === undefined) return '0';
  if (val >= 1) return val + ' AED';
  return val + ' Fils';
}

let _incBranches = [];
let _incSettings = [];
let _incEditing = null; // setting_id or null for new

async function renderIncentiveSettings(c) {
  c.innerHTML = '<div class="card"><p>Loading incentive settings...</p></div>';
  try {
    const [settingsRes, branchesRes] = await Promise.all([
      fetch(API+'/incentive-settings?active_only=false'),
      fetch(API+'/branches')
    ]);
    _incSettings = (await settingsRes.json()).settings || [];
    _incBranches = (await branchesRes.json()) || [];
    _incEditing = null;
    _renderIncList(c);
  } catch(e) {
    c.innerHTML = '<div class="card"><h3 style="color:red">Error</h3><p>'+e.message+'</p></div>';
  }
}

function _renderIncList(c) {
  let html = '<div class="card">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<div><h3 style="margin:0;color:#C04365">Incentive Structure Settings</h3>';
  html += '<p style="margin:4px 0 0;color:#666;font-size:13px">Configure slab-based incentive rates for gold, diamond, precious, uncut stones & customer bills</p></div>';
  html += '<button class="btn btn-success" onclick="_incNewSetting()">+ New Incentive Setting</button>';
  html += '</div>';

  if (_incSettings.length === 0) {
    html += '<div style="text-align:center;padding:30px;color:#999">';
    html += '<p>No incentive settings configured yet.</p>';
    html += '<button class="btn btn-primary" onclick="_incSeedDefaults()">Seed Default Structure</button>';
    html += '</div>';
  } else {
    _incSettings.forEach(s => {
      const active = s.is_active;
      const scope = s.applies_to_all_branches ? 'All Branches (Global)' : (s.branch_ids||[]).join(', ');
      html += '<div style="border:1px solid '+(active?'#4CAF50':'#ddd')+';border-radius:8px;padding:16px;margin-bottom:12px;background:'+(active?'#f8fff8':'#fafafa')+'">';
      html += '<div style="display:flex;justify-content:space-between;align-items:center">';
      html += '<div>';
      html += '<span style="font-weight:600;font-size:15px;color:#333">'+s.name+'</span>';
      html += ' <span style="background:'+(active?'#4CAF5020':'#99999920')+';color:'+(active?'#2E7D32':'#999')+';padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600">'+(active?'ACTIVE':'INACTIVE')+'</span>';
      html += '<div style="font-size:12px;color:#888;margin-top:2px">Scope: '+scope+' | Slabs: '+((s.target_slabs||[]).length)+' | GP Slabs: '+((s.gp_slabs||[]).length)+'</div>';
      html += '</div>';
      html += '<div style="display:flex;gap:6px">';
      html += '<button class="btn btn-primary" onclick="_incEditSetting(\''+s.setting_id+'\')" style="padding:4px 12px;font-size:12px">Edit</button>';
      if (!active) html += '<button class="btn btn-success" onclick="_incToggleActive(\''+s.setting_id+'\',true)" style="padding:4px 12px;font-size:12px">Activate</button>';
      if (active) html += '<button class="btn" onclick="_incToggleActive(\''+s.setting_id+'\',false)" style="padding:4px 12px;font-size:12px;background:#ff980020;color:#E65100;border:1px solid #ff9800">Deactivate</button>';
      html += '<button class="btn" onclick="_incDeleteSetting(\''+s.setting_id+'\')" style="padding:4px 12px;font-size:12px;background:#f4433620;color:#C62828;border:1px solid #f44336">Delete</button>';
      html += '</div></div>';

      // Top-level 08/05/2026 policy summary chips — only show when any
      // of the new fields are set on this setting.
      const elig = s.min_eligibility_pct;
      const pool = s.common_pool_pct;
      const sdAed = s.special_duty_aed_per_day;
      const schemePct = s.scheme_first_installment_pct;
      const hasPolicy = (elig != null) || (pool != null) || (sdAed != null) || (schemePct != null);
      if (hasPolicy) {
        html += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 4px 0;font-size:11px">';
        if (elig != null) html += '<span style="background:#FEF3C7;color:#92400E;padding:3px 8px;border-radius:999px;font-weight:700">Eligibility floor: '+elig+'% GP</span>';
        if (pool != null) html += '<span style="background:#E0E7FF;color:#3730A3;padding:3px 8px;border-radius:999px;font-weight:700">Common pool: '+pool+'%</span>';
        if (sdAed != null) html += '<span style="background:#DBEAFE;color:#1E3A8A;padding:3px 8px;border-radius:999px;font-weight:700">Special duty: AED '+sdAed+'/day</span>';
        if (schemePct != null) html += '<span style="background:#FCE7F3;color:#9D174D;padding:3px 8px;border-radius:999px;font-weight:700">Scheme: '+schemePct+'% of 1st instalment</span>';
        html += '</div>';
      }

      // Show slab table preview
      if (s.target_slabs && s.target_slabs.length > 0) {
        html += '<table style="width:100%;border-collapse:collapse;margin-top:10px;font-size:12px">';
        html += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">GP Achievement</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Pieces (AED)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Gold GP Rate</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Gold (AED/gm)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Other GP Rate</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Tier</th></tr>';
        s.target_slabs.forEach(sl => {
          const range = sl.max_achievement === null ? sl.min_achievement+'% and above' : sl.min_achievement+'% - '+sl.max_achievement+'%';
          html += '<tr><td style="padding:6px 8px;border:1px solid #eee">'+range+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee">'+((sl.pieces_aed||0).toFixed ? (sl.pieces_aed||0).toFixed(2) : (sl.pieces_aed||0))+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;font-weight:600;color:#166534">'+((sl.gold_gp_rate||0)+'%')+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;font-weight:600;color:#C04365">AED '+Number(sl.gold_fills_per_gm||0).toFixed(2)+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;font-weight:600;color:#1E3A8A">'+((sl.other_gp_rate||0)+'%')+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;font-style:italic;color:#6B7280">'+(sl.description||'-')+'</td></tr>';
        });
        html += '</table>';
      }
      // Category config preview
      if (s.category_config) {
        const cats = s.category_config;
        const enabled = Object.entries(cats).filter(([k,v]) => v.enabled).map(([k]) => k);
        const mandatory = Object.entries(cats).filter(([k,v]) => v.mandatory).map(([k]) => k);
        html += '<div style="margin-top:6px;font-size:11px;color:#888">';
        if (mandatory.length > 0) html += '<span style="color:#E65100">Mandatory: '+mandatory.join(', ')+'</span> | ';
        const disabled = Object.entries(cats).filter(([k,v]) => !v.enabled).map(([k]) => k);
        if (disabled.length > 0) html += '<span style="color:#999">Disabled: '+disabled.join(', ')+'</span>';
        else html += 'All categories enabled';
        html += '</div>';
      }
      // GP slabs preview
      if (s.gp_slabs && s.gp_slabs.length > 0) {
        html += '<div style="margin-top:8px;font-size:12px;color:#666"><b>GP Bonus:</b> ';
        s.gp_slabs.forEach((gp, i) => {
          const range = gp.max_gp_pct === null ? gp.min_gp_pct+'%+' : gp.min_gp_pct+'%-'+gp.max_gp_pct+'%';
          html += range+' = '+gp.bonus_pct+'%'+(i < s.gp_slabs.length-1 ? ' | ' : '');
        });
        html += '</div>';
      }
      html += '</div>';
    });
  }
  html += '</div>';
  c.innerHTML = html;
}

async function _incSeedDefaults() {
  try {
    const res = await fetch(API+'/incentive-settings/seed-defaults?created_by='+currentUser.employee_id, {method:'POST'});
    const data = await res.json();
    alert(data.message);
    await renderIncentiveSettings(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

function _incNewSetting() {
  _incEditing = null;
  _renderIncForm(document.getElementById('content'), {
    name: '',
    applies_to_all_branches: true,
    branch_ids: [],
    target_slabs: [
      {min_achievement:30, max_achievement:50, pieces_aed:1.0, gold_gp_rate:1.00, gold_fills_per_gm:0.10, other_gp_rate:2.00, diamond_pct:0, precious_pct:0, uncut_pct:0, bills_incentive_per_bill:0, description:'Entry Level'},
      {min_achievement:50, max_achievement:75, pieces_aed:1.0, gold_gp_rate:1.25, gold_fills_per_gm:0.15, other_gp_rate:2.50, diamond_pct:0, precious_pct:0, uncut_pct:0, bills_incentive_per_bill:0, description:'Standard'},
      {min_achievement:75, max_achievement:100, pieces_aed:1.0, gold_gp_rate:1.50, gold_fills_per_gm:0.20, other_gp_rate:3.00, diamond_pct:0, precious_pct:0, uncut_pct:0, bills_incentive_per_bill:0, description:'High Performer'},
      {min_achievement:100, max_achievement:null, pieces_aed:1.0, gold_gp_rate:1.75, gold_fills_per_gm:0.25, other_gp_rate:3.25, diamond_pct:0, precious_pct:0, uncut_pct:0, bills_incentive_per_bill:0, description:'Top Performer'},
    ],
    min_eligibility_pct: 30,
    common_pool_pct: 25,
    pool_store_pct: 75,
    pool_ho_pct: 25,
    special_duty_aed_per_day: 40,
    scheme_first_installment_pct: 5,
    gp_slabs: [
      {min_gp_pct:0, max_gp_pct:29.99, bonus_pct:0},
      {min_gp_pct:30, max_gp_pct:49.99, bonus_pct:0.25},
      {min_gp_pct:50, max_gp_pct:74.99, bonus_pct:0.50},
      {min_gp_pct:75, max_gp_pct:null, bonus_pct:1.00},
    ],
    category_config: {gold:{enabled:true,mandatory:false},diamond:{enabled:true,mandatory:false},precious:{enabled:true,mandatory:false},uncut:{enabled:true,mandatory:false},bills:{enabled:true,mandatory:false},gp_bonus:{enabled:true,mandatory:false}},
    is_active: true
  });
}

function _incEditSetting(id) {
  const s = _incSettings.find(x => x.setting_id === id);
  if (!s) return;
  _incEditing = id;
  _renderIncForm(document.getElementById('content'), s);
}

let _incFormData = {};

function _renderIncForm(c, data) {
  _incFormData = JSON.parse(JSON.stringify(data));
  let html = '<div class="card">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<h3 style="margin:0;color:#C04365">'+(_incEditing ? 'Edit' : 'New')+' Incentive Setting</h3>';
  html += '<button class="btn" onclick="renderIncentiveSettings(document.getElementById(\'content\'))" style="background:#eee;color:#333;border:1px solid #ddd">Cancel</button>';
  html += '</div>';

  // Name
  html += '<div style="margin-bottom:14px"><label style="font-weight:600;font-size:13px;display:block;margin-bottom:4px">Setting Name</label>';
  html += '<input id="inc-name" value="'+(_incFormData.name||'')+'" placeholder="e.g. Q1 2026 Incentive Structure" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;box-sizing:border-box"></div>';

  // Branch Scope
  html += '<div style="margin-bottom:14px;padding:12px;background:#f8f9fa;border-radius:6px">';
  html += '<label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600;font-size:13px">';
  html += '<input type="checkbox" id="inc-global" '+(_incFormData.applies_to_all_branches?'checked':'')+' onchange="_incToggleGlobal()" style="width:16px;height:16px"> Apply to ALL branches (Global)</label>';
  html += '<div id="inc-branch-select" style="margin-top:8px;display:'+(_incFormData.applies_to_all_branches?'none':'block')+'">';
  html += '<label style="font-size:12px;color:#666;margin-bottom:4px;display:block">Select specific branches:</label>';
  html += '<div style="display:flex;flex-wrap:wrap;gap:6px">';
  _incBranches.forEach(b => {
    const bid = b.branch_id || b.name;
    const checked = (_incFormData.branch_ids||[]).includes(bid);
    html += '<label style="display:flex;align-items:center;gap:4px;padding:4px 8px;background:#fff;border:1px solid #ddd;border-radius:4px;font-size:12px;cursor:pointer">';
    html += '<input type="checkbox" class="inc-branch-cb" value="'+bid+'" '+(checked?'checked':'')+' style="width:14px;height:14px"> '+(b.name||bid)+'</label>';
  });
  html += '</div></div></div>';

  // Category Configuration (Enabled/Mandatory toggles)
  const cc = _incFormData.category_config || {gold:{enabled:true,mandatory:false},diamond:{enabled:true,mandatory:false},precious:{enabled:true,mandatory:false},uncut:{enabled:true,mandatory:false},bills:{enabled:true,mandatory:false},gp_bonus:{enabled:true,mandatory:false}};
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:1px solid #F0D4DB;padding-bottom:6px">Category Configuration</h4>';
  html += '<p style="font-size:12px;color:#666;margin:0 0 8px">Enable/disable categories and mark as mandatory. If disabled or value is 0, that category is skipped in calculation.</p>';
  html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px" id="inc-cat-config">';
  const catLabels = {gold:'Gold (per GM)',diamond:'Diamond (%)',precious:'Precious (%)',uncut:'Uncut (%)',bills:'Bills (per Bill)',gp_bonus:'GP Bonus (%)'};
  Object.entries(catLabels).forEach(([key,label]) => {
    const cfg = cc[key] || {enabled:true,mandatory:false};
    html += '<div style="padding:10px;border:1px solid '+(cfg.enabled?'#4CAF50':'#ddd')+';border-radius:6px;background:'+(cfg.enabled?'#f8fff8':'#fafafa')+'">';
    html += '<div style="font-weight:600;font-size:12px;color:#333;margin-bottom:6px">'+label+'</div>';
    html += '<label style="display:flex;align-items:center;gap:4px;font-size:11px;cursor:pointer;margin-bottom:4px">';
    html += '<input type="checkbox" class="inc-cat-enabled" data-cat="'+key+'" '+(cfg.enabled?'checked':'')+' style="width:14px;height:14px"> Enabled</label>';
    html += '<label style="display:flex;align-items:center;gap:4px;font-size:11px;cursor:pointer">';
    html += '<input type="checkbox" class="inc-cat-mandatory" data-cat="'+key+'" '+(cfg.mandatory?'checked':'')+' style="width:14px;height:14px"> Mandatory (non-zero required)</label>';
    html += '</div>';
  });
  html += '</div>';

  // Target Achievement Slabs
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:1px solid #F0D4DB;padding-bottom:6px">Target Achievement Slabs</h4>';
  html += '<p style="font-size:12px;color:#666;margin:0 0 8px">Enter 0 in any field to skip that category for the slab</p>';
  html += '<table style="width:100%;border-collapse:collapse;font-size:13px" id="inc-slabs-table">';
  html += '<tr style="background:#F8E8EC"><th style="padding:8px;border:1px solid #eee;width:70px">Min %</th>';
  html += '<th style="padding:8px;border:1px solid #eee;width:70px">Max %</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Gold (per GM)</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Diamond (%)</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Precious (%)</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Uncut (%)</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Bills (per Bill)</th>';
  html += '<th style="padding:8px;border:1px solid #eee;width:36px"></th></tr>';
  (_incFormData.target_slabs||[]).forEach((sl, i) => {
    html += _incSlabRow(sl, i);
  });
  html += '</table>';
  html += '<button class="btn" onclick="_incAddSlab()" style="margin-top:6px;padding:4px 12px;font-size:12px;background:#E8F5E9;color:#2E7D32;border:1px solid #4CAF50">+ Add Slab</button>';

  // GP Bonus Slabs
  html += '<h4 style="color:#C04365;margin:20px 0 8px;border-bottom:1px solid #F0D4DB;padding-bottom:6px">GP (Gross Profit) Bonus Slabs</h4>';
  html += '<p style="font-size:12px;color:#666;margin:0 0 8px">Additional bonus % based on GP collected as % of total sales</p>';
  html += '<table style="width:100%;border-collapse:collapse;font-size:13px" id="inc-gp-table">';
  html += '<tr style="background:#E3F2FD"><th style="padding:8px;border:1px solid #eee;width:120px">Min GP %</th>';
  html += '<th style="padding:8px;border:1px solid #eee;width:120px">Max GP %</th>';
  html += '<th style="padding:8px;border:1px solid #eee">Bonus %</th>';
  html += '<th style="padding:8px;border:1px solid #eee;width:40px"></th></tr>';
  (_incFormData.gp_slabs||[]).forEach((gp, i) => {
    html += _incGPRow(gp, i);
  });
  html += '</table>';
  html += '<button class="btn" onclick="_incAddGPSlab()" style="margin-top:6px;padding:4px 12px;font-size:12px;background:#E3F2FD;color:#1565C0;border:1px solid #42A5F5">+ Add GP Slab</button>';

  // Save button
  html += '<div style="margin-top:20px;display:flex;gap:8px">';
  html += '<button class="btn btn-primary" onclick="_incSave()" style="padding:10px 24px;font-size:14px">Save Incentive Setting</button>';
  html += '<button class="btn" onclick="renderIncentiveSettings(document.getElementById(\'content\'))" style="padding:10px 16px;font-size:14px;background:#eee;color:#333;border:1px solid #ddd">Cancel</button>';
  html += '</div>';

  html += '</div>';
  c.innerHTML = html;
}

function _incSlabRow(sl, i) {
  const maxVal = sl.max_achievement === null ? '' : sl.max_achievement;
  return '<tr><td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+sl.min_achievement+'" class="inc-slab-min" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+maxVal+'" placeholder="No limit" class="inc-slab-max" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+(sl.gold_fills_per_gm||0)+'" class="inc-slab-gold" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center;font-weight:600;color:#C04365"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+(sl.diamond_pct||0)+'" class="inc-slab-diamond" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+(sl.precious_pct||0)+'" class="inc-slab-precious" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+(sl.uncut_pct||0)+'" class="inc-slab-uncut" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+(sl.bills_incentive_per_bill||0)+'" class="inc-slab-bills" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center;font-weight:600;color:#1565C0"></td>'
    +'<td style="border:1px solid #eee;padding:4px;text-align:center"><button onclick="_incRemoveSlab(this)" style="background:#f4433620;color:#C62828;border:1px solid #f44336;border-radius:4px;cursor:pointer;padding:2px 6px;font-size:14px">x</button></td></tr>';
}

function _incGPRow(gp, i) {
  const maxVal = gp.max_gp_pct === null ? '' : gp.max_gp_pct;
  return '<tr><td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+gp.min_gp_pct+'" class="inc-gp-min" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+maxVal+'" placeholder="No limit" class="inc-gp-max" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center"></td>'
    +'<td style="border:1px solid #eee;padding:4px"><input type="number" step="0.01" value="'+gp.bonus_pct+'" class="inc-gp-bonus" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:4px;box-sizing:border-box;text-align:center;font-weight:600;color:#1565C0"></td>'
    +'<td style="border:1px solid #eee;padding:4px;text-align:center"><button onclick="_incRemoveGPSlab(this)" style="background:#f4433620;color:#C62828;border:1px solid #f44336;border-radius:4px;cursor:pointer;padding:2px 6px;font-size:14px">x</button></td></tr>';
}

function _incAddSlab() {
  const tbl = document.getElementById('inc-slabs-table');
  const temp = document.createElement('tbody');
  temp.innerHTML = _incSlabRow({min_achievement:0, max_achievement:null, gold_fills_per_gm:0, diamond_pct:0, precious_pct:0, uncut_pct:0, bills_incentive_per_bill:0}, 0);
  tbl.appendChild(temp.firstChild);
}

function _incRemoveSlab(btn) {
  const row = btn.closest('tr');
  if (row) row.remove();
}

function _incAddGPSlab() {
  const tbl = document.getElementById('inc-gp-table');
  const temp = document.createElement('tbody');
  temp.innerHTML = _incGPRow({min_gp_pct:0, max_gp_pct:null, bonus_pct:0}, 0);
  tbl.appendChild(temp.firstChild);
}

function _incRemoveGPSlab(btn) {
  const row = btn.closest('tr');
  if (row) row.remove();
}

function _incToggleGlobal() {
  const isGlobal = document.getElementById('inc-global').checked;
  document.getElementById('inc-branch-select').style.display = isGlobal ? 'none' : 'block';
}

function _incCollectFormData() {
  const name = document.getElementById('inc-name').value.trim();
  if (!name) { alert('Please enter a setting name'); return null; }

  const isGlobal = document.getElementById('inc-global').checked;
  let branchIds = [];
  if (!isGlobal) {
    branchIds = Array.from(document.querySelectorAll('.inc-branch-cb:checked')).map(cb => cb.value);
    if (branchIds.length === 0) { alert('Select at least one branch or enable "Apply to ALL branches"'); return null; }
  }

  // Collect category config
  const categoryConfig = {};
  document.querySelectorAll('.inc-cat-enabled').forEach(cb => {
    const cat = cb.dataset.cat;
    if (!categoryConfig[cat]) categoryConfig[cat] = {};
    categoryConfig[cat].enabled = cb.checked;
  });
  document.querySelectorAll('.inc-cat-mandatory').forEach(cb => {
    const cat = cb.dataset.cat;
    if (!categoryConfig[cat]) categoryConfig[cat] = {};
    categoryConfig[cat].mandatory = cb.checked;
  });

  // Collect target slabs
  const slabRows = document.querySelectorAll('#inc-slabs-table tr:not(:first-child)');
  const targetSlabs = [];
  slabRows.forEach(row => {
    const inputs = row.querySelectorAll('input[type="number"]');
    if (inputs.length >= 7) {
      const slab = {
        min_achievement: parseFloat(inputs[0].value) || 0,
        max_achievement: inputs[1].value === '' ? null : parseFloat(inputs[1].value),
        gold_fills_per_gm: parseFloat(inputs[2].value) || 0,
        diamond_pct: parseFloat(inputs[3].value) || 0,
        precious_pct: parseFloat(inputs[4].value) || 0,
        uncut_pct: parseFloat(inputs[5].value) || 0,
        bills_incentive_per_bill: parseFloat(inputs[6].value) || 0,
      };

      // Validate mandatory categories have non-zero values
      const catMap = {gold:'gold_fills_per_gm', diamond:'diamond_pct', precious:'precious_pct', uncut:'uncut_pct', bills:'bills_incentive_per_bill'};
      for (const [cat, field] of Object.entries(catMap)) {
        if (categoryConfig[cat]?.mandatory && categoryConfig[cat]?.enabled && slab[field] === 0) {
          alert(cat.charAt(0).toUpperCase()+cat.slice(1)+' is marked mandatory but has 0 value in slab '+(targetSlabs.length+1));
          return;
        }
      }

      targetSlabs.push(slab);
    }
  });
  if (targetSlabs.length === 0) { alert('Add at least one target achievement slab'); return null; }

  // Collect GP slabs
  const gpRows = document.querySelectorAll('#inc-gp-table tr:not(:first-child)');
  const gpSlabs = [];
  gpRows.forEach(row => {
    const inputs = row.querySelectorAll('input[type="number"]');
    if (inputs.length >= 3) {
      gpSlabs.push({
        min_gp_pct: parseFloat(inputs[0].value) || 0,
        max_gp_pct: inputs[1].value === '' ? null : parseFloat(inputs[1].value),
        bonus_pct: parseFloat(inputs[2].value) || 0,
      });
    }
  });

  return {
    name,
    applies_to_all_branches: isGlobal,
    branch_ids: branchIds,
    target_slabs: targetSlabs,
    gp_slabs: gpSlabs,
    category_config: categoryConfig,
    is_active: true
  };
}

async function _incSave() {
  const data = _incCollectFormData();
  if (!data) return;

  try {
    let res;
    if (_incEditing) {
      res = await fetch(API+'/incentive-settings/'+_incEditing+'?updated_by='+currentUser.employee_id, {
        method: 'PUT',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(data)
      });
    } else {
      res = await fetch(API+'/incentive-settings?created_by='+currentUser.employee_id, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(data)
      });
    }
    const result = await res.json();
    if (!res.ok) throw new Error(result.detail || 'Failed to save');
    alert(result.message || 'Saved successfully');
    await renderIncentiveSettings(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

async function _incToggleActive(id, activate) {
  try {
    const res = await fetch(API+'/incentive-settings/'+id+'?updated_by='+currentUser.employee_id, {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({is_active: activate})
    });
    if (!res.ok) throw new Error('Failed to update');
    await renderIncentiveSettings(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

async function _incDeleteSetting(id) {
  if (!confirm('Are you sure you want to delete this incentive setting?')) return;
  try {
    const res = await fetch(API+'/incentive-settings/'+id+'?deleted_by='+currentUser.employee_id, {method:'DELETE'});
    if (!res.ok) throw new Error('Failed to delete');
    await renderIncentiveSettings(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}
