// ==================== CRM ADMIN MANAGEMENT ====================
let _crmView = 'dashboard'; // dashboard | leads | contacts
let _crmDash = {};
let _crmLeads = [];
let _crmContacts = [];
let _crmLeadsTotal = 0;
let _crmContactsTotal = 0;

const CRM_STAGES = {new:'#6B7280',contacted:'#3B82F6',qualified:'#8B5CF6',proposal:'#F59E0B',negotiation:'#EC4899',won:'#10B981',lost:'#EF4444'};
const CRM_PRIORITIES = {hot:'#EF4444',warm:'#F59E0B',cold:'#6B7280'};
const CRM_SOURCES = ['Walk-in','Referral','Website','Social Media','WhatsApp','Exhibition','Phone Call','Other'];

// pt.129 — Store (branch) + owner assignment for leads.
let _crmBranches = [];      // active stores for the Store picker / branch filter
let _crmAssignStaff = [];   // staff of the currently-selected store (assignee picker)
// pt.130 — idle-lead alerts + monthly leaderboard + WhatsApp quick-add
let _crmAlerts = [];
let _crmLeaderboard = null;
let _crmWaText = '';
function _crmEid() { return (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : ''; }

async function _crmLoadExtras() {
  const eid = encodeURIComponent(_crmEid());
  try {
    const [alertRes, lbRes] = await Promise.all([
      fetch(API+'/crm/stale-leads?days=3&employee_id='+eid),
      fetch(API+'/crm/leaderboard?employee_id='+eid),
    ]);
    const a = await alertRes.json(); _crmAlerts = a.stale || [];
    _crmLeaderboard = await lbRes.json();
  } catch(e) { _crmAlerts = []; _crmLeaderboard = null; }
}

// Date formatting helper: YYYY-MM-DD → DD/MM/YYYY
function crmFmtDate(dateStr) {
  if (!dateStr || dateStr === '-') return '-';
  var d = dateStr.split('T')[0].split('-');
  if (d.length === 3) return d[2]+'/'+d[1]+'/'+d[0];
  return dateStr;
}
// Validation helpers
function crmIsNameValid(name) { return /^[A-Za-z\s\.\,\-\']+$/.test(name); }
function crmIsPhoneValid(phone) { return /^\+\d{1,4}\d{6,14}$/.test(phone.replace(/\s/g,'')); }
function crmAutoPhone(phone) { var p = phone.trim().replace(/\s/g,''); if (p && !p.startsWith('+')) p = '+971' + p.replace(/^0+/,''); return p; }

async function renderCRMAdmin(c) {
  c.innerHTML = '<div style="text-align:center;padding:40px"><div class="spinner"></div><p>Loading CRM...</p></div>';
  try {
    const [dashRes, leadsRes, contactsRes, brRes] = await Promise.all([
      fetch(API+'/crm/dashboard?employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/leads?limit=200&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/contacts?limit=200&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/branches')
    ]);
    _crmDash = await dashRes.json();
    const ld = await leadsRes.json();
    _crmLeads = ld.leads || [];
    _crmLeadsTotal = ld.total || 0;
    const ct = await contactsRes.json();
    _crmContacts = ct.contacts || [];
    _crmContactsTotal = ct.total || 0;
    try { _crmBranches = await brRes.json(); } catch(e) { _crmBranches = []; }
    if (!Array.isArray(_crmBranches)) _crmBranches = [];
    await _crmLoadExtras();
  } catch(e) {
    c.innerHTML = '<div class="card"><h3 style="color:red">Error loading CRM</h3><p>'+e.message+'</p></div>';
    return;
  }
  crmRenderPage(c);
}

function crmRenderPage(c) {
  let html = '<div data-testid="crm-admin-page">';

  // Tab bar
  html += '<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap;align-items:center">';
  html += '<button class="btn '+(_crmView==='dashboard'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-dash" onclick="_crmView=\'dashboard\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Dashboard</button>';
  html += '<button class="btn '+(_crmView==='leads'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-leads" onclick="_crmView=\'leads\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Leads ('+_crmLeadsTotal+')</button>';
  html += '<button class="btn '+(_crmView==='contacts'?'btn-primary':'btn-outline')+'" data-testid="crm-tab-contacts" onclick="_crmView=\'contacts\';crmRenderPage(document.getElementById(\'content\'))" style="padding:7px 16px;font-size:13px">Contacts ('+_crmContactsTotal+')</button>';
  html += '<div style="margin-left:auto;display:flex;gap:6px">';
  html += '<button class="btn btn-primary" data-testid="crm-add-lead" onclick="crmShowLeadModal()" style="padding:7px 16px;font-size:13px">+ New Lead</button>';
  html += '<button class="btn" data-testid="crm-wa-quickadd" onclick="crmShowWhatsApp()" style="padding:7px 14px;font-size:13px;background:#25D366;color:#fff;border:none"><i class="fab fa-whatsapp" style="margin-right:5px"></i>From WhatsApp</button>';
  html += '<button class="btn btn-outline" data-testid="crm-add-contact" onclick="crmShowContactModal()" style="padding:7px 16px;font-size:13px">+ New Contact</button>';
  if (_crmView === 'leads') {
    html += '<button class="btn btn-outline" data-testid="crm-export-leads" onclick="crmExportLeadsCSV()" style="padding:7px 14px;font-size:13px;border-color:#10B981;color:#10B981" title="Export leads as CSV">Export Leads</button>';
  } else if (_crmView === 'contacts') {
    html += '<button class="btn btn-outline" data-testid="crm-export-contacts" onclick="crmExportContactsCSV()" style="padding:7px 14px;font-size:13px;border-color:#10B981;color:#10B981" title="Export contacts as CSV">Export Contacts</button>';
  }
  html += '</div></div>';

  if (_crmView === 'dashboard') html += crmDashboardView();
  else if (_crmView === 'leads') html += crmLeadsView();
  else html += crmContactsView();

  html += '</div>';
  c.innerHTML = html;
}

// ==================== DASHBOARD VIEW ====================
function crmDashboardView() {
  const d = _crmDash;
  let html = '';

  // pt.130 — Idle Leads alert: assigned leads untouched 3+ days
  const alerts = _crmAlerts || [];
  if (alerts.length > 0) {
    html += '<div data-testid="crm-idle-alert" style="background:#FEF2F2;border:1px solid #FECACA;border-radius:12px;padding:16px;margin-bottom:20px">';
    html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><i class="fas fa-triangle-exclamation" style="color:#DC2626;font-size:18px"></i>';
    html += '<span style="font-size:16px;font-weight:800;color:#B91C1C">'+alerts.length+' lead'+(alerts.length>1?'s':'')+' need follow-up</span></div>';
    html += '<div style="font-size:12px;color:#7F1D1D;margin-bottom:10px">Assigned but untouched for 3+ days — nudge the owner before it slips.</div>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    alerts.slice(0,8).forEach(l => {
      html += '<tr data-testid="crm-idle-row-'+l.lead_id+'" style="border-top:1px solid #FDE2E2">';
      html += '<td style="padding:6px 8px"><div style="font-weight:700;color:#1A1A2E">'+(l.title||l.contact_name||'-')+'</div><div style="font-size:11px;color:#94A3B8">'+(l.assigned_to_name||'Unassigned')+' · '+(l.branch||'—')+'</div></td>';
      html += '<td style="padding:6px 8px;text-align:right"><span style="background:#DC2626;color:#fff;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:800">'+(l.idle_days||0)+'d idle</span></td></tr>';
    });
    html += '</tbody></table>';
    if (alerts.length > 8) html += '<div style="font-size:12px;color:#B91C1C;font-weight:700;margin-top:6px">+'+(alerts.length-8)+' more</div>';
    html += '</div>';
  }

  // Stats cards
  html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:20px">';
  html += crmStatCard('Total Leads', d.total_leads||0, '#C04365');
  html += crmStatCard('Open Leads', d.open_leads||0, '#3B82F6');
  html += crmStatCard('Won Deals', d.won_leads||0, '#10B981');
  html += crmStatCard('Won Value', (d.won_value||0).toLocaleString()+' AED', '#D4AF37');
  html += crmStatCard('Total Contacts', d.total_contacts||0, '#8B5CF6');
  html += '</div>';

  // Pipeline + Sources
  html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">';

  // Pipeline
  html += '<div class="card"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365">Lead Pipeline</h3>';
  const stages = d.stages || {};
  const totalLeads = d.total_leads || 1;
  Object.entries(stages).forEach(([stage, data]) => {
    const count = data.count || 0;
    const value = data.value || 0;
    const pct = Math.round(count/totalLeads*100);
    const color = CRM_STAGES[stage] || '#999';
    html += '<div style="display:flex;align-items:center;margin-bottom:8px">';
    html += '<span style="width:90px;font-size:12px;text-transform:capitalize;font-weight:600;color:'+color+'">'+stage+'</span>';
    html += '<div style="flex:1;background:#f0f0f0;border-radius:4px;height:22px;margin:0 10px;position:relative"><div style="background:'+color+';height:100%;border-radius:4px;width:'+pct+'%;min-width:2px"></div></div>';
    html += '<span style="font-size:12px;font-weight:600;width:30px;text-align:right">'+count+'</span>';
    html += '<span style="font-size:11px;color:#888;width:80px;text-align:right">'+value.toLocaleString()+' AED</span>';
    html += '</div>';
  });
  if (Object.keys(stages).length === 0) html += '<p style="color:#999;font-size:13px">No leads in pipeline</p>';
  html += '</div>';

  // Sources + Priorities
  html += '<div class="card"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365">Sources & Priorities</h3>';
  const sources = d.sources || {};
  Object.entries(sources).sort((a,b)=>b[1]-a[1]).forEach(([src, count]) => {
    html += '<div style="display:flex;justify-content:space-between;padding:4px 0;font-size:13px"><span>'+src+'</span><span style="font-weight:600">'+count+'</span></div>';
  });
  html += '<hr style="margin:10px 0;border:none;border-top:1px solid #f0f0f0">';
  html += '<h4 style="font-size:13px;margin-bottom:8px">By Priority</h4>';
  const priorities = d.priorities || {};
  ['hot','warm','cold'].forEach(p => {
    const count = priorities[p] || 0;
    if (count > 0) {
      html += '<div style="display:flex;justify-content:space-between;padding:3px 0;font-size:13px"><span style="color:'+CRM_PRIORITIES[p]+';font-weight:600;text-transform:capitalize">'+p+'</span><span style="font-weight:600">'+count+'</span></div>';
    }
  });
  html += '</div></div>';

  // pt.130 — Store & Salesperson Leaderboard (Won this month)
  const lb = _crmLeaderboard || {};
  const stores = lb.stores || [];
  const people = lb.salespeople || [];
  html += '<div class="card" data-testid="crm-leaderboard" style="margin-bottom:20px"><h3 style="font-size:15px;margin-bottom:12px;color:#C04365"><i class="fas fa-trophy" style="color:#D4AF37;margin-right:6px"></i>Leaderboard — Won this month ('+(lb.month||'')+')</h3>';
  if (stores.length === 0) {
    html += '<p style="color:#999;font-size:13px">No leads won yet this month.</p>';
  } else {
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';
    // Stores
    html += '<div><h4 style="font-size:12px;text-transform:uppercase;color:#888;margin-bottom:8px">Top Stores</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    stores.forEach((s,i) => {
      html += '<tr data-testid="crm-lb-store-'+s.branch+'" style="border-bottom:1px solid #f0f0f0">';
      html += '<td style="padding:6px 4px;width:22px;font-weight:800;color:#D4AF37">'+(i+1)+'</td>';
      html += '<td style="padding:6px 4px;font-weight:700">'+s.branch+'</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#10B981;font-weight:700">'+s.won_count+' won</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#666">'+Math.round(s.won_value).toLocaleString()+' AED</td></tr>';
    });
    html += '</tbody></table></div>';
    // Salespeople
    html += '<div><h4 style="font-size:12px;text-transform:uppercase;color:#888;margin-bottom:8px">Top Salespeople</h4>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><tbody>';
    people.forEach((p,i) => {
      html += '<tr data-testid="crm-lb-person-'+p.employee_id+'" style="border-bottom:1px solid #f0f0f0">';
      html += '<td style="padding:6px 4px;width:22px;font-weight:800;color:#D4AF37">'+(i+1)+'</td>';
      html += '<td style="padding:6px 4px"><div style="font-weight:700">'+p.name+'</div><div style="font-size:11px;color:#94A3B8">'+p.branch+'</div></td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#10B981;font-weight:700">'+p.won_count+' won</td>';
      html += '<td style="padding:6px 4px;text-align:right;color:#666">'+Math.round(p.won_value).toLocaleString()+' AED</td></tr>';
    });
    html += '</tbody></table></div>';
    html += '</div>';
  }
  html += '</div>';

  return html;
}

function crmStatCard(label, value, color) {
  return '<div style="background:#fff;border-radius:10px;padding:18px;border-top:3px solid '+color+';box-shadow:0 1px 3px rgba(0,0,0,0.06)"><div style="font-size:26px;font-weight:700;color:'+color+'">'+value+'</div><div style="font-size:12px;color:#888;margin-top:4px">'+label+'</div></div>';
}

// ==================== LEADS VIEW ====================
function crmLeadsView() {
  let html = '';

  // Search + filters
  html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center">';
  html += '<input type="text" id="crm-lead-search" data-testid="crm-lead-search" placeholder="Search leads..." oninput="crmFilterLeads()" style="padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:200px">';
  html += '<select id="crm-lead-stage" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Stages</option>';
  Object.keys(CRM_STAGES).forEach(s => { html += '<option value="'+s+'">'+s.charAt(0).toUpperCase()+s.slice(1)+'</option>'; });
  html += '</select>';
  html += '<select id="crm-lead-priority" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Priorities</option>';
  ['hot','warm','cold'].forEach(p => { html += '<option value="'+p+'">'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select>';
  html += '<select id="crm-lead-branch" data-testid="crm-lead-branch-filter" onchange="crmFilterLeads()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Stores</option>';
  _crmBranches.forEach(b => { html += '<option value="'+b.branch_id+'">'+b.name+'</option>'; });
  html += '</select>';
  html += '<span style="font-size:12px;color:#888;margin-left:auto" id="crm-lead-count">'+_crmLeads.length+' leads</span>';
  html += '</div>';

  // Table
  html += '<div class="card" style="overflow-x:auto"><table id="crm-leads-table" style="width:100%;border-collapse:collapse;font-size:13px" data-testid="crm-leads-table">';
  html += '<tr style="background:#FDF2F4"><th style="padding:10px 8px;text-align:left">Lead</th><th style="padding:10px 8px;text-align:left">Contact</th><th style="padding:10px 8px;text-align:left">Store</th><th style="padding:10px 8px;text-align:left">Owner</th><th style="padding:10px 8px;text-align:left">Source</th><th style="padding:10px 8px;text-align:left">Stage</th><th style="padding:10px 8px;text-align:left">Priority</th><th style="padding:10px 8px;text-align:left">Value</th><th style="padding:10px 8px;text-align:left">Follow-up</th><th style="padding:10px 8px;text-align:left">Actions</th></tr>';
  _crmLeads.forEach(l => {
    const sColor = CRM_STAGES[l.stage] || '#999';
    const pColor = CRM_PRIORITIES[l.priority] || '#999';
    const overdue = l.next_follow_up && l.next_follow_up < new Date().toISOString().slice(0,10) && !['won','lost'].includes(l.stage);
    html += '<tr data-search="'+((l.title||'')+' '+(l.contact_name||'')+' '+(l.contact_phone||'')+' '+(l.source||'')+' '+(l.stage||'')+' '+(l.priority||'')+' '+(l.branch||'')+' '+(l.assigned_to_name||'')).toLowerCase()+'" data-stage="'+(l.stage||'')+'" data-priority="'+(l.priority||'')+'" data-branch="'+(l.branch||'')+'" style="border-bottom:1px solid #f0f0f0">';
    html += '<td style="padding:8px"><div style="font-weight:600">'+l.title+'</div><div style="font-size:11px;color:#888">'+l.lead_id+'</div></td>';
    html += '<td style="padding:8px"><div>'+l.contact_name+'</div><div style="font-size:11px;color:#888">'+(l.contact_phone||'-')+'</div></td>';
    html += '<td style="padding:8px;font-size:12px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:#EEF2FF;color:#4361EE;font-weight:600">'+(l.branch||'-')+'</span></td>';
    html += '<td style="padding:8px;font-size:12px">'+(l.assigned_to_name || '<span style="color:#EF4444">Unassigned</span>')+'</td>';
    html += '<td style="padding:8px;font-size:12px">'+(l.source||'-')+'</td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+sColor+'20;color:'+sColor+';font-weight:600;text-transform:capitalize">'+l.stage+'</span></td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+pColor+'15;color:'+pColor+';font-weight:600;text-transform:capitalize">'+l.priority+'</span></td>';
    html += '<td style="padding:8px;font-weight:600">'+(l.estimated_value?l.estimated_value.toLocaleString()+' AED':'-')+'</td>';
    html += '<td style="padding:8px;font-size:12px;'+(overdue?'color:#EF4444;font-weight:600':'')+'">'+crmFmtDate(l.next_follow_up)+'</td>';
    html += '<td style="padding:8px"><div style="display:flex;gap:4px">';
    html += '<button class="btn btn-info" onclick="crmShowLeadModal(\''+l.lead_id+'\')" style="padding:3px 8px;font-size:11px">Edit</button>';
    html += '<button onclick="crmDeleteLead(\''+l.lead_id+'\')" style="padding:3px 8px;font-size:11px;background:#FEE2E2;color:#EF4444;border:none;border-radius:4px;cursor:pointer">Del</button>';
    html += '</div></td></tr>';
  });
  if (_crmLeads.length === 0) html += '<tr><td colspan="10" style="padding:30px;text-align:center;color:#999">No leads found</td></tr>';
  html += '</table></div>';

  return html;
}

function crmFilterLeads() {
  const q = (document.getElementById('crm-lead-search').value||'').toLowerCase().trim();
  const stage = document.getElementById('crm-lead-stage').value;
  const priority = document.getElementById('crm-lead-priority').value;
  const branchEl = document.getElementById('crm-lead-branch');
  const branch = branchEl ? branchEl.value : '';
  let count = 0;
  document.querySelectorAll('#crm-leads-table tr[data-search]').forEach(row => {
    const text = row.getAttribute('data-search');
    const rs = row.getAttribute('data-stage');
    const rp = row.getAttribute('data-priority');
    const rb = row.getAttribute('data-branch');
    const show = (!q || text.includes(q)) && (!stage || rs === stage) && (!priority || rp === priority) && (!branch || rb === branch);
    row.style.display = show ? '' : 'none';
    if (show) count++;
  });
  const el = document.getElementById('crm-lead-count');
  if (el) el.textContent = count + ' of ' + _crmLeads.length + ' leads';
}

// ==================== CONTACTS VIEW ====================
function crmContactsView() {
  let html = '';

  html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center">';
  html += '<input type="text" id="crm-contact-search" data-testid="crm-contact-search" placeholder="Search contacts..." oninput="crmFilterContacts()" style="padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:200px">';
  html += '<select id="crm-contact-cat" onchange="crmFilterContacts()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Categories</option>';
  ['regular','vip','wholesale','corporate','other'].forEach(c => { html += '<option value="'+c+'">'+c.charAt(0).toUpperCase()+c.slice(1)+'</option>'; });
  html += '</select>';
  html += '<span style="font-size:12px;color:#888;margin-left:auto" id="crm-contact-count">'+_crmContacts.length+' contacts</span>';
  html += '</div>';

  html += '<div class="card" style="overflow-x:auto"><table id="crm-contacts-table" style="width:100%;border-collapse:collapse;font-size:13px" data-testid="crm-contacts-table">';
  html += '<tr style="background:#FDF2F4"><th style="padding:10px 8px;text-align:left">Name</th><th style="padding:10px 8px;text-align:left">Phone</th><th style="padding:10px 8px;text-align:left">Email</th><th style="padding:10px 8px;text-align:left">Category</th><th style="padding:10px 8px;text-align:left">Branch</th><th style="padding:10px 8px;text-align:left">Purchases</th><th style="padding:10px 8px;text-align:left">Total Value</th><th style="padding:10px 8px;text-align:left">Actions</th></tr>';
  _crmContacts.forEach(ct => {
    const catColors = {regular:'#6B7280',vip:'#D4AF37',wholesale:'#8B5CF6',corporate:'#3B82F6',other:'#999'};
    const cColor = catColors[ct.category] || '#999';
    html += '<tr data-search="'+((ct.name||'')+' '+(ct.phone||'')+' '+(ct.email||'')+' '+(ct.category||'')+' '+(ct.branch||'')).toLowerCase()+'" data-cat="'+(ct.category||'')+'" style="border-bottom:1px solid #f0f0f0">';
    html += '<td style="padding:8px"><div style="font-weight:600">'+ct.name+'</div><div style="font-size:11px;color:#888">'+ct.contact_id+'</div></td>';
    html += '<td style="padding:8px">'+(ct.phone||'-')+'</td>';
    html += '<td style="padding:8px;font-size:12px">'+(ct.email||'-')+'</td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+cColor+'20;color:'+cColor+';font-weight:600;text-transform:capitalize">'+(ct.category||'regular')+'</span></td>';
    html += '<td style="padding:8px;font-size:12px">'+(ct.branch||'-')+'</td>';
    html += '<td style="padding:8px;text-align:center;font-weight:600">'+(ct.total_purchases||0)+'</td>';
    html += '<td style="padding:8px;font-weight:600">'+(ct.total_value?ct.total_value.toLocaleString()+' AED':'0 AED')+'</td>';
    html += '<td style="padding:8px"><div style="display:flex;gap:4px">';
    html += '<button class="btn btn-info" onclick="crmShowContactModal(\''+ct.contact_id+'\')" style="padding:3px 8px;font-size:11px">Edit</button>';
    html += '<button onclick="crmDeleteContact(\''+ct.contact_id+'\')" style="padding:3px 8px;font-size:11px;background:#FEE2E2;color:#EF4444;border:none;border-radius:4px;cursor:pointer">Del</button>';
    html += '</div></td></tr>';
  });
  if (_crmContacts.length === 0) html += '<tr><td colspan="8" style="padding:30px;text-align:center;color:#999">No contacts found</td></tr>';
  html += '</table></div>';

  return html;
}

function crmFilterContacts() {
  const q = (document.getElementById('crm-contact-search').value||'').toLowerCase().trim();
  const cat = document.getElementById('crm-contact-cat').value;
  let count = 0;
  document.querySelectorAll('#crm-contacts-table tr[data-search]').forEach(row => {
    const text = row.getAttribute('data-search');
    const rc = row.getAttribute('data-cat');
    const show = (!q || text.includes(q)) && (!cat || rc === cat);
    row.style.display = show ? '' : 'none';
    if (show) count++;
  });
  const el = document.getElementById('crm-contact-count');
  if (el) el.textContent = count + ' of ' + _crmContacts.length + ' contacts';
}

// ==================== WHATSAPP QUICK-ADD (pt.130) ====================
function crmParseWhatsApp(text) {
  var t = (text || '').trim();
  var m = t.match(/(\+?\d[\d\s\-]{6,16}\d)/);
  var phone = m ? m[0].replace(/[\s\-]/g, '') : '';
  if (phone && phone.indexOf('+') !== 0 && phone.length >= 9) phone = '+' + phone.replace(/^0+/, '');
  var requirement = t.replace(m ? m[0] : '', '').replace(/\s+/g, ' ').trim().slice(0, 200);
  return { phone: phone, requirement: requirement };
}
function crmShowWhatsApp() {
  _crmWaText = '';
  var html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseWa()" id="crm-wa-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:500px;max-width:95vw;padding:26px" data-testid="crm-wa-modal">';
  html += '<h3 style="margin-bottom:6px;color:#128C7E"><i class="fab fa-whatsapp" style="margin-right:6px"></i>New Lead from WhatsApp</h3>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:12px">Paste the enquiry — we\'ll auto-fill the phone and requirement.</p>';
  html += '<textarea id="crm-wa-text" data-testid="crm-wa-text" rows="5" placeholder="e.g. Hi, I want a 22K gold bangle set. My number is +971 50 123 4567" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical"></textarea>';
  html += '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">';
  html += '<button class="btn btn-outline" onclick="crmCloseWa()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-wa-continue" onclick="crmStartWaLead()">Continue</button>';
  html += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}
function crmCloseWa() { var m = document.getElementById('crm-wa-modal'); if (m) m.remove(); }
function crmStartWaLead() {
  var text = (document.getElementById('crm-wa-text') || {}).value || '';
  var parsed = crmParseWhatsApp(text);
  crmCloseWa();
  crmShowLeadModal(null, {
    title: parsed.requirement ? parsed.requirement.slice(0, 60) : 'WhatsApp enquiry',
    contact_phone: parsed.phone,
    source: 'WhatsApp',
    product_interest: parsed.requirement,
    notes: text.trim(),
  });
}

// ==================== LEAD MODAL ====================
function crmShowLeadModal(editId, prefill) {
  const lead = editId ? _crmLeads.find(l => l.lead_id === editId) : null;
  const pf = prefill || {};

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:600px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="crm-lead-modal">';
  html += '<h3 style="margin-bottom:18px;color:#C04365">'+(lead?'Edit Lead':'Create New Lead')+'</h3>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Lead Title *</label>';
  html += '<input type="text" id="crm-l-title" data-testid="crm-l-title" value="'+(lead?lead.title.replace(/"/g,'&quot;'):((pf.title||'').replace(/"/g,'&quot;')))+'" placeholder="e.g. Gold necklace inquiry" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Contact Name *</label>';
  html += '<input type="text" id="crm-l-name" value="'+(lead?lead.contact_name.replace(/"/g,'&quot;'):'')+'" placeholder="Customer name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Phone</label>';
  html += '<input type="text" id="crm-l-phone" value="'+(lead?(lead.contact_phone||''):(pf.contact_phone||''))+'" placeholder="+971..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Email</label>';
  html += '<input type="email" id="crm-l-email" value="'+(lead?lead.contact_email||'':'')+'" placeholder="Email" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Source</label>';
  html += '<select id="crm-l-source" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  var _srcSel = lead ? lead.source : (pf.source || '');
  CRM_SOURCES.forEach(s => { html += '<option value="'+s+'" '+((_srcSel===s)?'selected':'')+'>'+s+'</option>'; });
  html += '</select></div></div>';

  // pt.129 — Store (branch) + follow-up owner
  var _defBranch = (lead && lead.branch) ? lead.branch : ((typeof currentUser!=='undefined'&&currentUser) ? (currentUser.branch_id||'') : '');
  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Store *</label>';
  html += '<select id="crm-l-branch" data-testid="crm-l-branch" onchange="crmOnLeadBranchChange()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  var _brSeen = {};
  _crmBranches.forEach(function(b){ _brSeen[b.branch_id]=1; html += '<option value="'+b.branch_id+'" '+(_defBranch===b.branch_id?'selected':'')+'>'+b.name+'</option>'; });
  if (_defBranch && !_brSeen[_defBranch]) html += '<option value="'+_defBranch+'" selected>'+_defBranch+'</option>';
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Assign To (follow-up owner)</label>';
  html += '<select id="crm-l-assignee" data-testid="crm-l-assignee" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">Loading staff…</option></select></div></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Stage</label>';
  html += '<select id="crm-l-stage" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  Object.keys(CRM_STAGES).forEach(s => { html += '<option value="'+s+'" '+((lead?lead.stage:'new')===s?'selected':'')+'>'+s.charAt(0).toUpperCase()+s.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Priority</label>';
  html += '<select id="crm-l-priority" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['hot','warm','cold'].forEach(p => { html += '<option value="'+p+'" '+((lead?lead.priority:'warm')===p?'selected':'')+'>'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select></div></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Estimated Value (AED)</label>';
  html += '<input type="number" id="crm-l-value" value="'+(lead?lead.estimated_value||'':'')+'" placeholder="0" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Next Follow-up</label>';
  html += '<input type="date" id="crm-l-followup" value="'+(lead?lead.next_follow_up||'':'')+'" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Product Interest</label>';
  html += '<input type="text" id="crm-l-product" value="'+(lead?(lead.product_interest||''):((pf.product_interest||'').replace(/"/g,'&quot;')))+'" placeholder="e.g. Gold necklace, diamond ring" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';

  html += '<div style="margin-bottom:18px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Notes</label>';
  html += '<textarea id="crm-l-notes" rows="2" placeholder="Additional notes..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+(lead?(lead.notes||''):(pf.notes||''))+'</textarea></div>';

  html += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  html += '<button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-l-save" onclick="crmSaveLead('+(editId?'\''+editId+'\'':'null')+')">'+(lead?'Update':'Create Lead')+'</button>';
  html += '</div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
  crmLoadAssignStaff(_defBranch, lead ? (lead.assigned_to||'') : '');
}

// pt.129 — load assignable staff for the chosen store into the assignee picker
async function crmLoadAssignStaff(branch, selectedId) {
  const sel = document.getElementById('crm-l-assignee');
  if (sel) sel.innerHTML = '<option value="">Loading staff…</option>';
  try {
    const p = new URLSearchParams({ employee_id: _crmEid() });
    if (branch) p.set('branch', branch);
    const res = await fetch(API+'/crm/assignable-staff?'+p.toString());
    const d = await res.json();
    _crmAssignStaff = d.staff || [];
  } catch(e) { _crmAssignStaff = []; }
  const s2 = document.getElementById('crm-l-assignee');
  if (!s2) return;
  let opts = '<option value="">— Unassigned —</option>';
  _crmAssignStaff.forEach(function(st){
    const nm = (st.name||st.employee_id||'').replace(/"/g,'&quot;');
    opts += '<option value="'+st.employee_id+'" data-name="'+nm+'" '+(String(st.employee_id)===String(selectedId||'')?'selected':'')+'>'+(st.name||st.employee_id)+' ('+st.employee_id+')</option>';
  });
  s2.innerHTML = opts;
}
function crmOnLeadBranchChange() {
  const b = document.getElementById('crm-l-branch');
  crmLoadAssignStaff(b ? b.value : '', '');
}

async function crmSaveLead(editId) {
  const title = document.getElementById('crm-l-title').value.trim();
  const name = document.getElementById('crm-l-name').value.trim();
  if (!title || !name) return alert('Title and contact name are required');
  if (!crmIsNameValid(name)) return alert('Contact Name must contain only letters (no numbers)');
  var phone = document.getElementById('crm-l-phone').value.trim();
  if (phone) { phone = crmAutoPhone(phone); if (!crmIsPhoneValid(phone)) return alert('Phone must be valid with country code (e.g. +971501234567)'); }
  var valStr = document.getElementById('crm-l-value').value;
  if (valStr && isNaN(parseFloat(valStr))) return alert('Estimated Value must be a number');

  const brSel = document.getElementById('crm-l-branch');
  const aSel = document.getElementById('crm-l-assignee');
  const aId = aSel ? aSel.value : '';
  const aName = (aSel && aSel.selectedOptions[0]) ? (aSel.selectedOptions[0].getAttribute('data-name') || '') : '';

  const body = {
    title: title,
    contact_name: name,
    contact_phone: phone || null,
    contact_email: document.getElementById('crm-l-email').value.trim() || null,
    source: document.getElementById('crm-l-source').value,
    stage: document.getElementById('crm-l-stage').value,
    priority: document.getElementById('crm-l-priority').value,
    estimated_value: parseFloat(document.getElementById('crm-l-value').value) || 0,
    next_follow_up: document.getElementById('crm-l-followup').value || null,
    product_interest: document.getElementById('crm-l-product').value.trim() || null,
    notes: document.getElementById('crm-l-notes').value.trim() || null,
    created_by: currentUser.employee_id,
    created_by_name: currentUser.name,
    branch: (brSel ? brSel.value : (currentUser.branch_id || '')) || null,
    assigned_to: aId || '',
    assigned_to_name: aName || ''
  };

  try {
    let res;
    if (editId) {
      res = await fetch(API+'/crm/leads/'+editId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/crm/leads', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    crmCloseModal();
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== CONTACT MODAL ====================
function crmShowContactModal(editId) {
  const ct = editId ? _crmContacts.find(c => c.contact_id === editId) : null;

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)crmCloseModal()" id="crm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:520px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="crm-contact-modal">';
  html += '<h3 style="margin-bottom:18px;color:#C04365">'+(ct?'Edit Contact':'Create New Contact')+'</h3>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Name *</label>';
  html += '<input type="text" id="crm-c-name" data-testid="crm-c-name" value="'+(ct?ct.name.replace(/"/g,'&quot;'):'')+'" placeholder="Customer name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Phone *</label>';
  html += '<input type="text" id="crm-c-phone" value="'+(ct?ct.phone||'':'')+'" placeholder="+971..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Email</label>';
  html += '<input type="email" id="crm-c-email" value="'+(ct?ct.email||'':'')+'" placeholder="Email" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="crm-c-cat" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['regular','vip','wholesale','corporate','other'].forEach(c => { html += '<option value="'+c+'" '+((ct?ct.category:'regular')===c?'selected':'')+'>'+c.charAt(0).toUpperCase()+c.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Branch</label>';
  html += '<input type="text" id="crm-c-branch" value="'+(ct?ct.branch||'':'')+'" placeholder="Branch name" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Address</label>';
  html += '<input type="text" id="crm-c-address" value="'+(ct?ct.address||'':'')+'" placeholder="Address" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';

  html += '<div style="margin-bottom:18px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Notes</label>';
  html += '<textarea id="crm-c-notes" rows="2" placeholder="Notes..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+(ct?ct.notes||'':'')+'</textarea></div>';

  html += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  html += '<button class="btn btn-outline" onclick="crmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="crm-c-save" onclick="crmSaveContact('+(editId?'\''+editId+'\'':'null')+')">'+(ct?'Update':'Create Contact')+'</button>';
  html += '</div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

async function crmSaveContact(editId) {
  const name = document.getElementById('crm-c-name').value.trim();
  var phone = document.getElementById('crm-c-phone').value.trim();
  if (!name) return alert('Name is required');
  if (!crmIsNameValid(name)) return alert('Name must contain only letters (no numbers)');
  if (phone) { phone = crmAutoPhone(phone); if (!crmIsPhoneValid(phone)) return alert('Phone must be valid with country code (e.g. +971501234567)'); }

  const body = {
    name: name,
    phone: phone || '',
    email: document.getElementById('crm-c-email').value.trim() || null,
    category: document.getElementById('crm-c-cat').value,
    branch: document.getElementById('crm-c-branch').value.trim() || null,
    address: document.getElementById('crm-c-address').value.trim() || null,
    notes: document.getElementById('crm-c-notes').value.trim() || null,
    created_by: currentUser.employee_id
  };

  try {
    let res;
    if (editId) {
      res = await fetch(API+'/crm/contacts/'+editId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/crm/contacts', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    crmCloseModal();
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== HELPERS ====================
function crmCloseModal() {
  const modal = document.getElementById('crm-modal');
  if (modal) modal.remove();
}

async function crmReload() {
  try {
    const [dashRes, leadsRes, contactsRes] = await Promise.all([
      fetch(API+'/crm/dashboard?employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/leads?limit=200&employee_id='+encodeURIComponent(_crmEid())),
      fetch(API+'/crm/contacts?limit=200&employee_id='+encodeURIComponent(_crmEid()))
    ]);
    _crmDash = await dashRes.json();
    const ld = await leadsRes.json();
    _crmLeads = ld.leads || [];
    _crmLeadsTotal = ld.total || 0;
    const ct = await contactsRes.json();
    _crmContacts = ct.contacts || [];
    _crmContactsTotal = ct.total || 0;
    await _crmLoadExtras();
  } catch(e) {}
  crmRenderPage(document.getElementById('content'));
}

async function crmDeleteLead(leadId) {
  if (!confirm('Delete this lead?')) return;
  try {
    await fetch(API+'/crm/leads/'+leadId, {method:'DELETE'});
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

async function crmDeleteContact(contactId) {
  if (!confirm('Delete this contact?')) return;
  try {
    await fetch(API+'/crm/contacts/'+contactId, {method:'DELETE'});
    await crmReload();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== EXPORT CSV ====================
function crmExportLeadsCSV() {
  if (_crmLeads.length === 0) return alert('No leads to export');
  const headers = ['Lead ID','Title','Contact Name','Phone','Email','Source','Stage','Priority','Estimated Value (AED)','Product Interest','Next Follow-up','Branch','Notes','Created By','Created At'];
  const rows = _crmLeads.map(l => [
    l.lead_id,
    '"'+(l.title||'').replace(/"/g,'""')+'"',
    '"'+(l.contact_name||'').replace(/"/g,'""')+'"',
    l.contact_phone||'',
    l.contact_email||'',
    l.source||'',
    l.stage||'',
    l.priority||'',
    l.estimated_value||0,
    '"'+(l.product_interest||'').replace(/"/g,'""')+'"',
    l.next_follow_up?crmFmtDate(l.next_follow_up):'',
    l.branch||'',
    '"'+(l.notes||'').replace(/"/g,'""')+'"',
    l.created_by||'',
    l.created_at?crmFmtDate(l.created_at):''
  ].join(','));
  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'crm_leads_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click();
  URL.revokeObjectURL(url);
}

function crmExportContactsCSV() {
  if (_crmContacts.length === 0) return alert('No contacts to export');
  const headers = ['Contact ID','Name','Phone','Email','Category','Branch','Address','Total Purchases','Total Value (AED)','Notes','Created By','Created At'];
  const rows = _crmContacts.map(ct => [
    ct.contact_id,
    '"'+(ct.name||'').replace(/"/g,'""')+'"',
    ct.phone||'',
    ct.email||'',
    ct.category||'regular',
    ct.branch||'',
    '"'+(ct.address||'').replace(/"/g,'""')+'"',
    ct.total_purchases||0,
    ct.total_value||0,
    '"'+(ct.notes||'').replace(/"/g,'""')+'"',
    ct.created_by||'',
    ct.created_at?crmFmtDate(ct.created_at):''
  ].join(','));
  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'crm_contacts_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click();
  URL.revokeObjectURL(url);
}