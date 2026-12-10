// ==================== UNIFIED PERMISSION CENTER ====================
// Replaces: Roles & Permissions + Module Permissions + User Permission Control

let UPC_MODULES = [
  {key:'sales',label:'Sales Dashboard',rbac:'sales_dashboard',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'chart-line',route:'/(tabs)/sales'},
  {key:'forms',label:'Forms & Approvals',rbac:'forms',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'file-alt',route:'/(tabs)/assessments'},
  {key:'form_assignments',label:'Form Assignments',rbac:'form_assignments',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'file-signature',route:'/forms-management'},
  {key:'responses',label:'Responses',rbac:'responses',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'reply-all',route:'/forms-management/responses'},
  {key:'hr_team',label:'Employees (HR & Team)',rbac:'employees',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'users',route:'/(tabs)/hr'},
  {key:'departments',label:'Departments',rbac:'departments',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'sitemap',route:'/hr/departments'},
  {key:'branches',label:'Branches',rbac:'branches',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'code-branch',route:'/branches'},
  {key:'sop',label:'SOP',rbac:'sop',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'clipboard-list',route:'/(tabs)/sops'},
  {key:'incentives',label:'My Incentives',rbac:'incentives',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'coins',route:'/(tabs)/incentives'},
  {key:'attendance',label:'Attendance',rbac:'attendance',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'clock',route:'/attendance'},
  {key:'tasks',label:'Task Management',rbac:'task_management',actions:['view','add','update','delete','export','approve','publish','assign','view_all'],icon:'tasks',route:'/tasks'},
  {key:'tickets',label:'Helpdesk',rbac:'helpdesk',actions:['view','add','update','delete','export','approve','publish','assign','view_all'],icon:'headset',route:'/tickets'},
  {key:'chat',label:'Team Chat',rbac:'chat',actions:['view'],icon:'comments',route:'/chat'},
  {key:'training',label:'Training',rbac:'training',actions:['view'],icon:'chalkboard-teacher',route:'/training'},
  {key:'escalation_board',label:'Helpdesk — Escalation Board',rbac:'escalation_board',actions:['view'],icon:'level-up-alt',route:'/tickets/escalation-board'},
  {key:'mistakes_report',label:'Helpdesk — Mistakes Report',rbac:'mistakes_report',actions:['view'],icon:'exclamation-circle',route:'/tickets/mistakes'},
  {key:'approval_speed',label:'Helpdesk — Approval Speed',rbac:'approval_speed',actions:['view'],icon:'tachometer-alt',route:'/tickets/approval-speed'},
  {key:'leadership_reports',label:'Leadership Reports',rbac:'leadership_reports',actions:['view'],icon:'chart-pie',route:'/leadership'},
  {key:'appraisals',label:'Appraisals',rbac:'appraisals',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'star',route:'/(tabs)/assessments'},
  {key:'quarterly',label:'Quarterly Reviews',rbac:'quarterly',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'calendar-alt',route:'/quarterly-reviews'},
  {key:'workflows',label:'Workflow Builder',rbac:'workflows',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'project-diagram',route:'(coming soon)'},
  {key:'reports',label:'Reports & Analytics',rbac:'sales_reports',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'pie-chart',route:'/(tabs)/analytics'},
  {key:'incidents',label:'Incident Reports',rbac:'incidents',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'exclamation-triangle',route:'(coming soon)'},
  {key:'crm',label:'CRM',rbac:'crm',actions:['view','add','update','delete','export','approve','publish','assign','view_all'],icon:'address-book',route:'/crm'},
  {key:'walk_ins',label:'Walk-Ins',rbac:'walk_ins',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'walking',route:'/walk-ins'},
  {key:'user_management',label:'User Management',rbac:'user_management',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'user-cog',route:'portal: Users'},
  {key:'roles_permissions',label:'Roles & Permissions',rbac:'roles_permissions',actions:['view','add','update','delete','export','approve','publish','assign'],icon:'shield-alt',route:'portal: Permission Center'},
];

const UPC_ACT_LABELS = {view:'View',add:'Create',update:'Edit',delete:'Delete',approve:'Approve',publish:'Publish',export:'Export',assign:'Assign',view_all:'View All (all stores)',set_targets:'Set targets',swap:'Swap duty'};
const UPC_ROLES = ['chairman','md','coo','director','hod','manager','hr','employee'];
const UPC_ROLE_COLORS = {chairman:'#7C3AED',md:'#2563EB',coo:'#0891B2',director:'#059669',hod:'#D97706',manager:'#DC2626',hr:'#C04365',employee:'#6B7280'};

// Shared sub-module map used by both Role Matrix and Employee Overrides UIs
const UPC_SUB_MODULE_MAP = {
  'sop': [{key:'sop_library',label:'SOP Library'},{key:'sop_daily',label:'Daily SOP Checklist'},{key:'sop_generate',label:'Generate / Create SOP'}],
  'helpdesk': [{key:'helpdesk_my_tickets',label:'My Tickets'},{key:'helpdesk_pending',label:'Pending Approval'},{key:'helpdesk_it_queue',label:'IT Queue'},{key:'helpdesk_all',label:'All Tickets'}],
  'task_management': [{key:'task_my_tasks',label:'My Tasks'},{key:'task_assign',label:'Assign Tasks'},{key:'task_all',label:'All Tasks'}],
  'employees': [{key:'hr_employee_directory',label:'Employee Directory'},{key:'hr_departments',label:'Departments'},{key:'hr_create_employee',label:'Create Employee'},{key:'hr_forms',label:'Forms Management'}],
  'sales_reports': [{key:'reports_store_ranking',label:'Store Ranking'},{key:'reports_consolidated',label:'Consolidated Report'},{key:'reports_hr_completed',label:'HR Completed Reviews'},{key:'reports_task_compliance',label:'Task Compliance'}],
  'appraisals': [{key:'appraisals_self',label:'Self Appraisals'},{key:'appraisals_manager',label:'Manager Reviews'},{key:'appraisals_director',label:'Director Reviews'}],
  // v213.47 — Sales Dashboard sub-tiles surfaced as controllable RBAC keys.
  // Each one corresponds to a mobile frontend tile in /(tabs)/index.tsx so that
  // admins can grant or revoke individual analytics pages without giving full
  // sales-dashboard access (and vice versa).
  'sales_dashboard': [
    {key:'sales_turnover',     label:'Sales & Turnover'},
    {key:'branch_performance', label:'Branch Performance'},
    {key:'branch_compare',     label:'Compare Branches'},
    {key:'top_salespeople',    label:'Top Salespeople'},
    {key:'sales_targets',      label:'Set Sales Targets'},
    {key:'performance_review', label:'Performance Review'},
    {key:'incentive_audit',    label:'Incentive Audit'},
  ],
};

// pt.404/406 — the Sales tab IS the Sales & Turnover tile: its PDF / Excel downloads unlock with Export on either row.
const UPC_SALES_EXPORT_HINT = '<i class="fas fa-file-download" style="margin-right:5px;color:#C04365"></i>Download PDF / Excel on the Sales tab unlocks with <b>Export</b> ticked on <b>Sales Dashboard</b> <i>or</i> on <b>Sales &amp; Turnover</b> (either row is enough).';
function _upcSalesExportHintRow(colspan, testid) {
  return '<tr data-testid="'+testid+'"><td colspan="'+colspan+'" style="padding:4px 12px 7px 46px;border-bottom:1px solid #F8F0F2;background:#FFF7F9;color:#7F1D1D;font-size:10.5px;line-height:1.4">'+UPC_SALES_EXPORT_HINT+'</td></tr>';
}

let _upcModMap = {};
let _upcRbacMap = {};
let _upcExpanded = {};
let _upcUsers = [];
let _upcActiveTab = 'matrix';
let _upcSaving = {};

async function renderPermissionCenter(c) {
  c.innerHTML = '<div style="text-align:center;padding:60px"><div class="spinner"></div><p style="color:#666;margin-top:12px">Loading Permission Center...</p></div>';
  try {
    // Dynamic module discovery — rebuild UPC_MODULES from the backend
    // registry so any module added to the codebase auto-surfaces here with
    // no manual edit. Falls back to the baked list on any error.
    try {
      const regRes = await fetch(API+'/modules-registry?rescan=true');
      const reg = await regRes.json();
      if (reg && Array.isArray(reg.modules) && reg.modules.length) {
        UPC_MODULES = reg.modules.map(m => ({
          key: m.key, label: m.label, rbac: m.rbac,
          actions: m.actions || ['view'], icon: m.icon || 'cube',
          route: m.route || '', discovered: !!m.discovered,
        }));
      }
    } catch (regErr) { /* keep baked UPC_MODULES */ }

    const [modRes, rbacRes, usersRes] = await Promise.all([
      fetch(API+'/module-permissions'),
      fetch(API+'/permissions'),
      fetch(API+'/users')
    ]);
    _upcModMap = await modRes.json();
    _upcRbacMap = await rbacRes.json();
    _upcUsers = await usersRes.json();
    _renderPermCenter(c);
  } catch(e) {
    c.innerHTML = '<div class="card"><h3 style="color:#DC2626">Failed to load Permission Center</h3><p>'+e.message+'</p></div>';
  }
}

function _renderPermCenter(c) {
  let html = '';

  // Header
  html += '<div style="margin-bottom:20px">';
  html += '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px">';
  html += '<div>';
  html += '<h2 style="margin:0;color:#1E1B2E;font-size:22px;font-weight:700">Permission Center</h2>';
  html += '<p style="color:#6B7280;font-size:13px;margin:4px 0 0">Manage role-based access and individual overrides in one place</p>';
  html += '</div>';
  html += '<div style="display:flex;gap:6px">';
  html += '<span style="display:inline-flex;align-items:center;gap:4px;font-size:11px;color:#22c55e"><span style="width:8px;height:8px;border-radius:50%;background:#22c55e;display:inline-block"></span> Full Access</span>';
  html += '<span style="display:inline-flex;align-items:center;gap:4px;font-size:11px;color:#f59e0b"><span style="width:8px;height:8px;border-radius:50%;background:#f59e0b;display:inline-block"></span> Partial</span>';
  html += '<span style="display:inline-flex;align-items:center;gap:4px;font-size:11px;color:#d1d5db"><span style="width:8px;height:8px;border-radius:50%;background:#d1d5db;display:inline-block"></span> No Access</span>';
  html += '</div>';
  html += '</div></div>';

  // pt.559 — approvers who cannot open Procurement (filled by _upcLoadApproverWarning)
  html += '<div id="upc-approver-warning" data-testid="perm-approver-warning-slot"></div>';

  // Tab Bar
  html += '<div data-testid="perm-center-tabs" style="display:flex;gap:2px;margin-bottom:16px;background:#F3F4F6;border-radius:10px;padding:3px;width:fit-content">';
  html += _upcTab('matrix', 'Role Permissions', 'fa-th');
  html += _upcTab('store', 'Store Visibility', 'fa-store');
  html += _upcTab('employee', 'Employee Overrides', 'fa-user-edit');
  html += _upcTab('diff', 'Role vs Override', 'fa-balance-scale');
  html += _upcTab('templates', 'Access Templates', 'fa-layer-group');
  html += _upcTab('training', 'Training Access', 'fa-chalkboard-teacher');
  html += _upcTab('audit', 'Audit Log', 'fa-history');
  html += _upcTab('module-audit', 'Module Audit', 'fa-clipboard-check');
  html += '</div>';

  if (_upcActiveTab === 'matrix') {
    html += _renderRoleMatrix();
  } else if (_upcActiveTab === 'store') {
    html += _renderStoreVisibilityTab();
  } else if (_upcActiveTab === 'employee') {
    html += _renderEmployeeOverrides();
  } else if (_upcActiveTab === 'diff') {
    html += _renderDiffTab();
  } else if (_upcActiveTab === 'templates') {
    html += _renderTemplatesTab();
  } else if (_upcActiveTab === 'training') {
    html += '<div id="upc-training" data-testid="training-access-card" class="card" style="padding:18px"><div style="color:#6B7280;font-size:13px"><i class="fas fa-spinner fa-spin" style="margin-right:6px"></i>Loading who can use the trainings…</div></div>';
    setTimeout(() => _upcLoadTrainingAccess(), 0);
  } else if (_upcActiveTab === 'audit') {
    html += _renderAuditLogTab();
  } else if (_upcActiveTab === 'module-audit') {
    html += '<div id="upc-module-audit" data-testid="module-audit-card" class="card" style="padding:16px"><div style="color:#6B7280;font-size:13px"><i class="fas fa-spinner fa-spin" style="margin-right:6px"></i>Computing who can see which module (same rules as the app)…</div></div>';
    setTimeout(() => _upcLoadModuleAudit(false), 0);
  }

  c.innerHTML = html;
  _upcLoadApproverWarning();
}

// ==================== pt.617 — TRAINING ACCESS ====================
// Who plans the trainings, who opens the training calendar and the attendance report — and the people the admins add on top.
let _upcTraining = null;
async function _upcLoadTrainingAccess(msg, bad) {
  const box = document.getElementById('upc-training');
  if (!box) return;
  try {
    const r = await fetch(API + '/training-admin/access');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _upcTraining = d;
    box.innerHTML = _upcTrainingHtml(d, msg, bad);
  } catch (e) { box.innerHTML = '<p data-testid="training-access-error" style="color:#B91C1C;margin:0">' + _aaEsc(e.message) + '</p>'; }
}
function _upcTrainingHtml(d, msg, bad) {
  const p = d.planner, td = 'padding:9px 10px;border-bottom:1px solid #F3F4F6;text-align:left;vertical-align:top';
  const chip = (t, on) => '<span style="display:inline-block;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700;margin:0 4px 3px 0;background:' + (on ? '#FDF0F3' : '#F3F4F6') + ';color:' + (on ? '#C04365' : '#475569') + '">' + _aaEsc(t) + '</span>';
  const yes = '<i class="fas fa-check" style="color:#16A34A"></i>', no = '<span style="color:#CBD5E1">—</span>';
  const pool = (_upcUsers || []).filter(u => u.is_active !== false && !!u.is_test_account === !!d.qa && !d.people.some(x => x.employee_id === u.employee_id && x.added));
  let h = '<h3 style="margin:0 0 4px;color:#1E1B2E">Training Access</h3>'
    + '<p style="color:#6B7280;font-size:13px;margin:0 0 16px;max-width:860px">Who plans the trainings, who opens the training calendar and who sees the attendance report. Add anyone else who should see the calendar and the report.' + (d.qa ? ' <b>Test account — only the test list is shown and changed.</b>' : '') + '</p>'
    + '<div data-testid="training-access-planner" style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;background:#FFFBEB;border:1px solid #FDE68A;border-radius:12px;padding:12px 16px;margin-bottom:16px">'
    + '<div style="flex:1;min-width:260px"><div style="font-size:11px;font-weight:700;color:#92400E;letter-spacing:.5px;text-transform:uppercase">Plans the trainings</div>'
    + (p ? '<b style="font-size:16px" data-testid="training-access-planner-name">' + _aaEsc(p.name) + '</b> <span style="color:#967E84">#' + _aaEsc(p.employee_id) + '</span><div style="font-size:12.5px;color:#78350F">' + _aaEsc(p.department || '') + (d.planner_is_default ? ' · the usual planner' : '') + ' — sets the date, the plan and the staff, marks the attendance.</div>'
         : '<b data-testid="training-access-planner-name" style="color:#B45309">Nobody yet</b>') + '</div>'
    + '<button class="btn btn-outline" data-testid="training-access-change-planner" onclick="navigate(\'training-planner\')">Change the planner</button></div>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:6px">'
    + '<input list="training-access-people" id="training-access-pick" data-testid="training-access-pick" placeholder="Add a person — type a name or employee ID" autocomplete="off" style="flex:1;min-width:260px;max-width:440px;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px">'
    + '<datalist id="training-access-people">' + pool.map(u => '<option value="' + _aaEsc(u.employee_id + ' — ' + u.name) + '"></option>').join('') + '</datalist>'
    + '<button class="btn btn-primary" data-testid="training-access-add" onclick="_upcTrainingAdd()">Give calendar and report</button></div>'
    + '<p id="training-access-msg" data-testid="training-access-msg" style="font-size:13px;font-weight:600;min-height:18px;margin:4px 0 10px;color:' + (bad ? '#B91C1C' : '#047857') + '">' + _aaEsc(msg || '') + '</p>'
    + '<div style="overflow:auto"><table data-testid="training-access-table" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#6B7280;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px">'
    + ['Person', 'Why', 'Plans trainings', 'Calendar', 'Attendance report', ''].map(x => '<th style="' + td + '">' + x + '</th>').join('') + '</tr></thead><tbody>';
  h += d.people.map(r => '<tr data-testid="training-access-row-' + _aaEsc(r.employee_id) + '"><td style="' + td + '"><b>' + _aaEsc(r.name) + '</b> <span style="color:#967E84">#' + _aaEsc(r.employee_id) + '</span>'
    + '<div style="font-size:11.5px;color:#64748B">' + _aaEsc([r.designation, r.branch_id].filter(Boolean).join(' · ')) + '</div></td>'
    + '<td style="' + td + '">' + r.why.map(w => chip(w, w === 'Added here')).join('') + '</td>'
    + '<td style="' + td + '">' + (r.plans ? yes : no) + '</td><td style="' + td + '">' + yes + '</td><td style="' + td + '">' + yes + '</td>'
    + '<td style="' + td + ';text-align:right">' + (r.added ? '<button class="btn btn-outline" data-testid="training-access-remove-' + _aaEsc(r.employee_id) + '" onclick="_upcTrainingRemove(\'' + _aaEsc(r.employee_id) + '\')" style="padding:4px 12px;font-size:12px">Remove</button>' : '') + '</td></tr>').join('');
  h += '</tbody></table></div><p style="font-size:12px;color:#64748B;margin:10px 0 0" data-testid="training-access-total">' + d.total + ' people. Super Admin, 007, portal admins and HR always have the calendar and the report; a former planner keeps them until his trainings are finished.</p>';
  if ((d.log || []).length) {
    h += '<h4 style="margin:16px 0 6px;font-size:13.5px">Recent changes</h4><div data-testid="training-access-log" style="font-size:12.5px;color:#475569">'
      + d.log.map(x => '<div>' + _aaEsc(new Date(x.at).toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Dubai' })) + ' — <b>' + _aaEsc(x.name) + '</b> ' + _aaEsc(x.action) + ' by ' + _aaEsc(x.by_name || x.by) + '</div>').join('') + '</div>';
  }
  return h;
}
async function _upcTrainingSend(url, body) {
  const r = await fetch(API + url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
  return d;
}
async function _upcTrainingAdd() {
  const id = (document.getElementById('training-access-pick').value || '').split(' — ')[0].trim();
  const u = (_upcUsers || []).find(x => x.employee_id === id);
  if (!u) return _upcLoadTrainingAccess('Pick a person from the list.', true);
  try { await _upcTrainingSend('/training-admin/viewers', { employee_id: id }); _upcLoadTrainingAccess(u.name + ' can now open the training calendar and the attendance report.'); }
  catch (e) { _upcLoadTrainingAccess('Not saved: ' + e.message, true); }
}
async function _upcTrainingRemove(id) {
  const row = ((_upcTraining || {}).people || []).find(x => x.employee_id === id) || { name: id, why: [] };
  if (!confirm('Remove the added access of ' + row.name + '?')) return;
  try {
    await _upcTrainingSend('/training-admin/viewers/' + encodeURIComponent(id) + '/remove');
    _upcLoadTrainingAccess(row.why.length > 1 ? 'Removed from the added list — ' + row.name + ' still has access (' + row.why.filter(w => w !== 'Added here').join(', ') + ').' : row.name + ' no longer opens the training calendar and the report.');
  } catch (e) { _upcLoadTrainingAccess('Not saved: ' + e.message, true); }
}

// ==================== pt.559 — APPROVERS WHO CANNOT OPEN PROCUREMENT ====================
let _upcApproverOpen = false;
function _aaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch])); }

async function _upcLoadApproverWarning() {
  const el = document.getElementById('upc-approver-warning');
  if (!el) return;
  try {
    const r = await fetch(API + '/approver-access');
    if (!r.ok) { el.innerHTML = ''; return; }
    const d = await r.json();
    if (!d.count) { el.innerHTML = ''; return; }
    let h = '<div data-testid="perm-approver-warning" style="margin-bottom:16px;border:1px solid #FCA5A5;background:#FEF2F2;border-radius:12px;padding:12px 16px">';
    h += '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;cursor:pointer" onclick="_upcToggleApprovers()" data-testid="perm-approver-toggle">';
    h += '<div style="font-weight:700;color:#B91C1C;font-size:14px"><i class="fas fa-user-lock" style="margin-right:8px"></i><span data-testid="perm-approver-count">' + d.count + '</span> approver' + (d.count === 1 ? '' : 's') + ' cannot open Procurement' +
      (d.waiting_requests ? ' · <span data-testid="perm-approver-waiting-total">' + d.waiting_requests + ' request' + (d.waiting_requests === 1 ? '' : 's') + ' waiting on them now</span>' : '') + '</div>';
    h += '<div style="font-size:12px;color:#7F1D1D">Their e-mail Approve links still work — but they cannot open the request in the app. <b>' + (_upcApproverOpen ? 'Hide ▲' : 'Show ▼') + '</b></div></div>';
    if (_upcApproverOpen) {
      h += '<div style="margin-top:10px;display:grid;gap:8px" data-testid="perm-approver-list">';
      d.rows.forEach((p) => {
        h += '<div data-testid="perm-approver-row-' + _aaEsc(p.employee_id) + '" style="background:#fff;border-radius:10px;padding:10px 12px;border:1px solid #FECACA;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center">';
        h += '<div style="min-width:240px;flex:1"><div style="font-weight:700;color:#1E1B2E;font-size:13px">' + _aaEsc(p.name) + ' <span style="color:#6B7280;font-weight:500">(' + _aaEsc(p.employee_id) + ' · ' + _aaEsc(p.role || '') + (p.department ? ' · ' + _aaEsc(p.department) : '') + ')</span></div>';
        h += '<div style="font-size:12px;color:#4B5563;margin-top:2px">' + (p.reasons || []).map(_aaEsc).join(' · ') + '</div>';
        if ((p.waiting || []).length) h += '<div style="font-size:12px;color:#B91C1C;font-weight:600;margin-top:2px" data-testid="perm-approver-waiting-' + _aaEsc(p.employee_id) + '">Waiting now: ' + p.waiting.map((w) => _aaEsc(w.number) + ' (' + _aaEsc(w.stage) + ')').join(', ') + '</div>';
        h += '<div style="font-size:11px;color:#9CA3AF;margin-top:2px">' + _aaEsc(p.blocked_by) + '</div></div>';
        h += '<button data-testid="perm-approver-grant-' + _aaEsc(p.employee_id) + '" onclick="_upcGrantApprover(\'' + _aaEsc(p.employee_id) + '\', \'' + _aaEsc(String(p.name || '').replace(/'/g, '')) + '\')" style="padding:7px 14px;border:none;border-radius:8px;background:#C04365;color:#fff;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-key" style="margin-right:6px"></i>Give Procurement access</button>';
        h += '</div>';
      });
      h += '</div>';
    }
    h += '</div>';
    el.innerHTML = h;
  } catch (e) { el.innerHTML = ''; }
}

function _upcToggleApprovers() { _upcApproverOpen = !_upcApproverOpen; _upcLoadApproverWarning(); }

async function _upcGrantApprover(eid, name) {
  if (!confirm('Give ' + name + ' (' + eid + ') Procurement access?\n\nThey will see the Procurement tile with the requests they raise or must approve. This also lifts a Procurement lock set by hand in Employee Overrides.')) return;
  try {
    const r = await fetch(API + '/approver-access/' + encodeURIComponent(eid) + '/grant', { method: 'POST' });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Could not give access'); return; }
    _upcLoadApproverWarning();
  } catch (e) { alert('Error: ' + e.message); }
}

function _upcTab(key, label, icon) {
  const active = _upcActiveTab === key;
  return '<button data-testid="tab-'+key+'" onclick="_upcSwitchTab(\''+key+'\')" style="'+
    'padding:8px 20px;border:none;border-radius:8px;font-size:13px;font-weight:'+(active?'600':'400')+';cursor:pointer;'+
    'background:'+(active?'#fff':'transparent')+';color:'+(active?'#C04365':'#6B7280')+';'+
    'box-shadow:'+(active?'0 1px 3px rgba(0,0,0,0.1)':'none')+';transition:all 0.2s'+
    '"><i class="fas '+icon+'" style="margin-right:6px"></i>'+label+'</button>';
}

function _upcSwitchTab(tab) {
  _upcActiveTab = tab;
  _renderPermCenter(document.getElementById('content'));
}

// ==================== ROLE MATRIX TAB ====================
function _renderRoleMatrix() {
  let html = '<div class="card" style="overflow-x:auto;padding:16px" data-testid="role-matrix-card">';

  // Role header pills
  html += '<div style="display:flex;align-items:center;gap:6px;margin-bottom:14px;flex-wrap:wrap">';
  html += '<span style="font-size:12px;color:#6B7280;font-weight:600;margin-right:4px">ROLES:</span>';
  UPC_ROLES.forEach(r => {
    const color = UPC_ROLE_COLORS[r] || '#6B7280';
    html += '<span style="display:inline-flex;align-items:center;gap:4px;padding:4px 12px;border-radius:20px;border:1.5px solid '+color+';font-size:11px;font-weight:600;color:'+color+';text-transform:uppercase;letter-spacing:0.3px">'+r+'</span>';
  });
  html += '</div>';

  // Matrix Table
  html += '<table data-testid="perm-matrix" style="width:100%;border-collapse:separate;border-spacing:0;font-size:12px">';
  
  // Header
  html += '<thead><tr>';
  html += '<th style="padding:10px 12px;text-align:left;background:#F9FAFB;border-bottom:2px solid #E5E7EB;border-radius:8px 0 0 0;min-width:190px;font-size:13px;color:#374151">Module</th>';
  UPC_ROLES.forEach((r, i) => {
    const color = UPC_ROLE_COLORS[r] || '#6B7280';
    const lastRadius = i === UPC_ROLES.length - 1 ? 'border-radius:0 8px 0 0;' : '';
    html += '<th style="padding:10px 4px;text-align:center;background:#F9FAFB;border-bottom:2px solid #E5E7EB;'+lastRadius+'min-width:78px">';
    html += '<span style="font-size:10px;font-weight:700;color:'+color+';text-transform:uppercase;letter-spacing:0.5px">'+r+'</span>';
    html += '</th>';
  });
  html += '</tr></thead><tbody>';

  // Module rows
  UPC_MODULES.forEach((mod, mi) => {
    const isExpanded = _upcExpanded[mod.key];
    const stripeBg = mi % 2 === 0 ? '#FFFFFF' : '#FAFBFC';

    // Parent row
    html += '<tr data-testid="row-'+mod.key+'" style="background:'+stripeBg+';cursor:pointer;transition:background 0.15s" onmouseenter="this.style.background=\'#F0F4FF\'" onmouseleave="this.style.background=\''+stripeBg+'\'">';
    html += '<td onclick="_upcToggleExpand(\''+mod.key+'\')" style="padding:10px 12px;border-bottom:1px solid #F0F0F0;font-weight:600;color:#1E293B;white-space:nowrap">';
    html += '<i class="fas fa-'+(isExpanded?'chevron-down':'chevron-right')+'" style="width:14px;font-size:10px;color:#9CA3AF;margin-right:6px;transition:transform 0.2s"></i>';
    html += '<i class="fas fa-'+(mod.icon||'cube')+'" style="width:16px;color:#C04365;margin-right:6px;font-size:12px"></i>';
    html += mod.label;
    if (mod.route) {
      // v213.62 → pt.126.10 — Route is now an INFORMATIONAL label only (was a
      // click-to-open link). The Permission Center is served on the portal
      // session, which is SEPARATE from the Expo app session; opening the app
      // deep-route in a new tab landed the user on an un-authenticated screen
      // that spun forever / went blank. Showing the route path as a static chip
      // keeps the useful "which screen does this map to" info without the
      // broken navigation. (coming soon / portal-only routes already rendered
      // as a static label.)
      const chipStyle = mod.route.startsWith('/')
        ? 'margin-left:8px;font-size:10px;font-weight:500;color:#6366F1;font-family:monospace;border:1px solid #E0E7FF;padding:1px 6px;border-radius:4px;background:#F5F3FF'
        : 'margin-left:8px;font-size:10px;font-weight:400;color:#9CA3AF;font-family:monospace';
      html += '<span data-testid="route-link-'+mod.key+'" style="'+chipStyle+'" ' +
              'title="App route for this module">'+mod.route+'</span>';
    }
    html += '</td>';

    UPC_ROLES.forEach(role => {
      const rbacActions = (_upcRbacMap[role] || {})[mod.rbac] || [];
      const activeCount = mod.actions.filter(a => rbacActions.includes(a)).length;
      const totalCount = mod.actions.length;
      const pct = totalCount > 0 ? Math.round(activeCount / totalCount * 100) : 0;

      let cellContent = '';
      let cellBg = '';
      if (activeCount === totalCount && totalCount > 0) {
        cellBg = 'rgba(34,197,94,0.06)';
        cellContent = '<span style="color:#22c55e;font-size:15px;font-weight:700">&#10003;</span>';
      } else if (activeCount > 0) {
        cellBg = 'rgba(245,158,11,0.06)';
        cellContent = '<span style="color:#f59e0b;font-size:12px;font-weight:600">'+activeCount+'/'+totalCount+'</span>';
      } else {
        cellBg = '';
        cellContent = '<span style="color:#D1D5DB;font-size:14px">&#8212;</span>';
      }

      html += '<td onclick="event.stopPropagation();_upcToggleAll(\''+role+'\',\''+mod.key+'\',\''+mod.rbac+'\')" data-testid="cell-'+role+'-'+mod.key+'" ';
      html += 'style="padding:8px 4px;text-align:center;border-bottom:1px solid #F0F0F0;background:'+cellBg+';cursor:pointer;transition:all 0.15s" ';
      html += 'title="'+role.toUpperCase()+' / '+mod.label+': '+activeCount+'/'+totalCount+' actions">';
      html += cellContent;
      html += '</td>';
    });
    html += '</tr>';

    // Expanded sub-rows
    if (isExpanded) {
      mod.actions.forEach(action => {
        html += '<tr data-testid="subrow-'+mod.key+'-'+action+'" style="background:#FEFCFD">';
        html += '<td style="padding:6px 12px 6px 46px;border-bottom:1px solid #F8F0F2;color:#6B7280;font-size:12px">';
        html += '<i class="fas fa-'+ _actionIcon(action) +'" style="width:14px;font-size:10px;color:#9CA3AF;margin-right:4px"></i>';
        html += (UPC_ACT_LABELS[action] || action);
        html += '</td>';
        UPC_ROLES.forEach(role => {
          const rbacActions = (_upcRbacMap[role] || {})[mod.rbac] || [];
          const has = rbacActions.includes(action);
          const savingKey = role+'-'+mod.rbac+'-'+action;
          const saving = _upcSaving[savingKey];
          html += '<td onclick="_upcToggleSub(\''+role+'\',\''+mod.key+'\',\''+mod.rbac+'\',\''+action+'\')" data-testid="sub-'+role+'-'+mod.rbac+'-'+action+'" ';
          html += 'style="padding:5px;text-align:center;border-bottom:1px solid #F8F0F2;cursor:pointer;transition:all 0.15s">';
          if (saving) {
            html += '<span style="color:#C04365;font-size:10px"><i class="fas fa-spinner fa-spin"></i></span>';
          } else {
            html += has
              ? '<span style="color:#22c55e;font-size:14px;font-weight:700">&#10003;</span>'
              : '<span style="color:#E5E7EB;font-size:14px">&#10007;</span>';
          }
          html += '</td>';
        });
        html += '</tr>';
      });
    }

    // Always-visible sub-module rows (e.g. HR & Team → Employee Directory, Forms Management, …)
    const subs = UPC_SUB_MODULE_MAP[mod.rbac];
    if (subs) {
      subs.forEach(sub => {
        html += '<tr data-testid="submod-'+sub.key+'" style="background:#FEFCFD">';
        html += '<td style="padding:6px 12px 6px 46px;border-bottom:1px solid #F8F0F2;color:#6B7280;font-size:12px;white-space:nowrap">';
        html += '<i class="fas fa-level-up-alt fa-rotate-90" style="width:12px;font-size:9px;color:#D1D5DB;margin-right:4px"></i>';
        html += sub.label;
        html += '</td>';
        UPC_ROLES.forEach(role => {
          const subActions = (_upcRbacMap[role] || {})[sub.key] || [];
          const activeCount = mod.actions.filter(a => subActions.includes(a)).length;
          const totalCount = mod.actions.length;
          let cellContent = ''; let cellBg = '';
          if (activeCount === totalCount && totalCount > 0) {
            cellBg = 'rgba(34,197,94,0.06)';
            cellContent = '<span style="color:#22c55e;font-size:14px;font-weight:700">&#10003;</span>';
          } else if (activeCount > 0) {
            cellBg = 'rgba(245,158,11,0.06)';
            cellContent = '<span style="color:#f59e0b;font-size:11px;font-weight:600">'+activeCount+'/'+totalCount+'</span>';
          } else {
            cellContent = '<span style="color:#E5E7EB;font-size:13px">&#8212;</span>';
          }
          html += '<td onclick="event.stopPropagation();_upcToggleAll(\''+role+'\',\''+sub.key+'\',\''+sub.key+'\')" data-testid="cell-'+role+'-'+sub.key+'" ';
          html += 'style="padding:5px;text-align:center;border-bottom:1px solid #F8F0F2;background:'+cellBg+';cursor:pointer;transition:all 0.15s" ';
          html += 'title="'+role.toUpperCase()+' / '+sub.label+': '+activeCount+'/'+totalCount+' actions">';
          html += cellContent;
          html += '</td>';
        });
        html += '</tr>';
        if (sub.key === 'sales_turnover') html += _upcSalesExportHintRow(1 + UPC_ROLES.length, 'upc-sales-export-hint');
      });
    }
  });

  html += '</tbody></table>';

  // Role Quick Actions
  html += '<div style="margin-top:18px;padding-top:14px;border-top:1px solid #E5E7EB">';
  html += '<div style="font-size:12px;font-weight:600;color:#374151;margin-bottom:8px">Quick Actions by Role</div>';
  html += '<div style="display:flex;flex-wrap:wrap;gap:6px">';
  UPC_ROLES.forEach(role => {
    const color = UPC_ROLE_COLORS[role] || '#6B7280';
    html += '<div style="display:flex;align-items:center;gap:4px;padding:4px 8px;border:1px solid #E5E7EB;border-radius:6px;font-size:11px">';
    html += '<span style="color:'+color+';font-weight:600;text-transform:uppercase;min-width:60px">'+role+'</span>';
    html += '<button data-testid="qa-full-'+role+'" onclick="_upcGrantAll(\''+role+'\')" style="padding:2px 8px;border:1px solid #22c55e;border-radius:4px;background:#f0fdf4;color:#22c55e;font-size:10px;cursor:pointer;font-weight:600" title="Grant all permissions to '+role+'">Full</button>';
    html += '<button data-testid="qa-preset-'+role+'" onclick="_upcApplyPreset(\''+role+'\')" style="padding:2px 8px;border:1px solid #C04365;border-radius:4px;background:#FDF2F4;color:#C04365;font-size:10px;cursor:pointer;font-weight:600" title="Apply the recommended sensible defaults for '+role+'">★ Recommended</button>';
    html += '<button data-testid="qa-view-'+role+'" onclick="_upcViewOnly(\''+role+'\')" style="padding:2px 8px;border:1px solid #f59e0b;border-radius:4px;background:#fffbeb;color:#f59e0b;font-size:10px;cursor:pointer;font-weight:600" title="Set view-only for '+role+'">View</button>';
    html += '<button data-testid="qa-reset-'+role+'" onclick="_upcResetRole(\''+role+'\')" style="padding:2px 8px;border:1px solid #9CA3AF;border-radius:4px;background:#F9FAFB;color:#6B7280;font-size:10px;cursor:pointer;font-weight:600" title="Reset to defaults for '+role+'">Reset</button>';
    html += '</div>';
  });
  html += '</div></div>';

  html += '</div>';
  return html;
}

function _actionIcon(action) {
  const map = {view:'eye',add:'plus',update:'edit',delete:'trash-alt',approve:'check-circle',publish:'paper-plane',export:'file-export',assign:'user-plus',view_all:'globe',set_targets:'bullseye',swap:'exchange-alt'};
  return map[action] || 'circle';
}

// ==================== ACCESS TEMPLATES TAB (pt.272) ====================
// Save any role's effective RBAC matrix as a named, reusable template and
// apply it to another role later (with an add/remove preview first).
let _upcTemplates = null;
let _upcTplDiff = {};
let _upcTplTarget = {};

function _upcAllRoleOptions(selected) {
  const custom = Object.keys(_upcRbacMap || {}).filter(r => !UPC_ROLES.includes(r) && r !== 'superadmin');
  return UPC_ROLES.concat(custom).map(r => '<option value="'+r+'"'+(r===selected?' selected':'')+'>'+r.replace(/_/g,' ').toUpperCase()+'</option>').join('');
}

function _renderTemplatesTab() {
  if (_upcTemplates === null) {
    _upcLoadTemplates();
    return '<div class="card" style="padding:40px;text-align:center"><div class="spinner"></div><p style="color:#666;margin-top:12px">Loading templates…</p></div>';
  }
  let html = '<div class="card" style="padding:16px" data-testid="access-templates-card">';
  html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;margin-bottom:14px">';
  html += '<div><div style="font-size:15px;font-weight:700;color:#1E1B2E"><i class="fas fa-layer-group" style="color:#C04365;margin-right:6px"></i>Access Templates</div>';
  html += '<div style="font-size:12px;color:#6B7280;margin-top:2px">Snapshot a role\u2019s permissions once, then re-apply the same access to any role in one click.</div></div>';
  html += '</div>';

  // Save-as-template form
  html += '<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;padding:12px;background:#FDF2F4;border:1px solid #F8E8EC;border-radius:10px;margin-bottom:16px" data-testid="tpl-create-form">';
  html += '<div style="flex:1;min-width:180px"><label style="font-size:11px;font-weight:600;color:#6B7280;display:block;margin-bottom:3px">Template name</label><input id="tpl-name" data-testid="tpl-name-input" placeholder="e.g. Store Manager \u2014 Standard" style="width:100%;padding:8px 10px;border:1.5px solid #D1D5DB;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<div style="min-width:170px"><label style="font-size:11px;font-weight:600;color:#6B7280;display:block;margin-bottom:3px">Copy access from role</label><select id="tpl-source-role" data-testid="tpl-source-role" style="width:100%;padding:8px 10px;border:1.5px solid #D1D5DB;border-radius:8px;font-size:13px">'+_upcAllRoleOptions('manager')+'</select></div>';
  html += '<div style="flex:1;min-width:180px"><label style="font-size:11px;font-weight:600;color:#6B7280;display:block;margin-bottom:3px">Description <span style="font-weight:400">(optional)</span></label><input id="tpl-desc" data-testid="tpl-desc-input" placeholder="What this access is for" style="width:100%;padding:8px 10px;border:1.5px solid #D1D5DB;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  html += '<button data-testid="tpl-save-btn" onclick="_upcSaveTemplate()" style="padding:9px 16px;border:none;border-radius:8px;background:#C04365;color:#fff;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap"><i class="fas fa-save" style="margin-right:6px"></i>Save template</button>';
  html += '</div>';

  if (!_upcTemplates.length) {
    html += '<div style="padding:28px;text-align:center;color:#9CA3AF;font-size:13px;border:1.5px dashed #E5E7EB;border-radius:10px" data-testid="tpl-empty">No templates yet. Save a role\u2019s current access above to create the first one.</div>';
    return html + '</div>';
  }

  html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px">';
  _upcTemplates.forEach(t => {
    const color = UPC_ROLE_COLORS[t.source_role] || '#6B7280';
    const diff = _upcTplDiff[t.template_id];
    html += '<div style="border:1px solid #E5E7EB;border-radius:12px;padding:14px;background:#fff;display:flex;flex-direction:column;gap:8px" data-testid="tpl-card-'+t.template_id+'">';
    html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">';
    html += '<div><div style="font-size:14px;font-weight:700;color:#1E1B2E" data-testid="tpl-card-name">'+_upcEsc(t.name)+'</div>';
    if (t.description) html += '<div style="font-size:12px;color:#6B7280;margin-top:2px">'+_upcEsc(t.description)+'</div>';
    html += '</div>';
    html += '<button data-testid="tpl-delete-'+t.template_id+'" onclick="_upcDeleteTemplate(\''+t.template_id+'\',\''+_upcEsc(t.name).replace(/'/g,'')+'\')" title="Delete template" style="border:none;background:#FEF2F2;color:#DC2626;border-radius:6px;padding:4px 8px;cursor:pointer;font-size:11px"><i class="fas fa-trash-alt"></i></button>';
    html += '</div>';
    html += '<div style="display:flex;flex-wrap:wrap;gap:6px;font-size:11px;color:#6B7280">';
    if (t.source_role) html += '<span style="padding:2px 8px;border-radius:10px;border:1px solid '+color+';color:'+color+';font-weight:600;text-transform:uppercase">from '+_upcEsc(t.source_role)+'</span>';
    html += '<span style="padding:2px 8px;border-radius:10px;background:#F3F4F6">'+t.module_count+' modules \u00b7 '+t.action_count+' actions</span>';
    if (t.apply_count) html += '<span style="padding:2px 8px;border-radius:10px;background:#F0FDF4;color:#166534">applied '+t.apply_count+'\u00d7'+(t.last_applied_to?' \u00b7 last to '+_upcEsc(t.last_applied_to).toUpperCase():'')+'</span>';
    html += '</div>';
    html += '<div style="font-size:11px;color:#9CA3AF">Saved '+(typeof fmtDateTime==='function'?fmtDateTime(t.created_at):(t.created_at||'').slice(0,10))+(t.created_by?' by '+_upcEsc(t.created_by):'')+'</div>';
    html += '<div style="display:flex;gap:6px;align-items:center;margin-top:4px;padding-top:10px;border-top:1px dashed #E5E7EB">';
    html += '<select id="tpl-target-'+t.template_id+'" data-testid="tpl-target-role-'+t.template_id+'" onchange="_upcTplTarget[\''+t.template_id+'\']=this.value;var d=document.getElementById(\'tpl-diff-'+t.template_id+'\');if(d)d.style.display=\'none\'" style="flex:1;padding:7px 8px;border:1.5px solid #D1D5DB;border-radius:8px;font-size:12px"><option value="">Apply to role\u2026</option>'+_upcAllRoleOptions(_upcTplTarget[t.template_id] || (diff ? diff.role : ''))+'</select>';
    html += '<button data-testid="tpl-preview-'+t.template_id+'" onclick="_upcPreviewTemplate(\''+t.template_id+'\')" style="padding:7px 10px;border:1px solid #0EA5E9;border-radius:8px;background:#F0F9FF;color:#0369A1;font-size:12px;font-weight:600;cursor:pointer">Preview</button>';
    html += '<button data-testid="tpl-apply-'+t.template_id+'" onclick="_upcApplyTemplate(\''+t.template_id+'\',\''+_upcEsc(t.name).replace(/'/g,'')+'\')" style="padding:7px 12px;border:none;border-radius:8px;background:#C04365;color:#fff;font-size:12px;font-weight:600;cursor:pointer">Apply</button>';
    html += '</div>';
    if (diff) {
      const mods = Object.keys(diff.changes || {});
      html += '<div style="font-size:11px;background:#F9FAFB;border-radius:8px;padding:8px 10px" id="tpl-diff-'+t.template_id+'" data-testid="tpl-diff-'+t.template_id+'">';
      if (!mods.length) html += '<span style="color:#166534"><i class="fas fa-check" style="margin-right:4px"></i>'+diff.role.toUpperCase()+' already matches this template.</span>';
      else {
        html += '<div style="font-weight:600;color:#374151;margin-bottom:4px">Applying to '+diff.role.toUpperCase()+' changes '+mods.length+' module(s):</div>';
        mods.sort().forEach(m => {
          const c = diff.changes[m];
          html += '<div style="display:flex;gap:6px;flex-wrap:wrap;padding:2px 0"><span style="min-width:110px;color:#6B7280">'+_upcEsc(m.replace(/_/g,' '))+'</span>';
          (c.added||[]).forEach(a => { html += '<span style="color:#166534">+'+a+'</span>'; });
          (c.removed||[]).forEach(a => { html += '<span style="color:#B91C1C">\u2212'+a+'</span>'; });
          html += '</div>';
        });
      }
      html += '</div>';
    }
    html += '</div>';
  });
  html += '</div></div>';
  return html;
}

function _upcEsc(s){ return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

async function _upcLoadTemplates() {
  try {
    const r = await fetch(API+'/access-templates');
    const d = await r.json();
    _upcTemplates = d.templates || [];
  } catch(e) { _upcTemplates = []; }
  if (_upcActiveTab === 'templates') _renderPermCenter(document.getElementById('content'));
}

async function _upcSaveTemplate() {
  const name = (document.getElementById('tpl-name')||{}).value || '';
  const source_role = (document.getElementById('tpl-source-role')||{}).value || '';
  const description = (document.getElementById('tpl-desc')||{}).value || '';
  if (!name.trim()) { alert('Give the template a name first.'); return; }
  try {
    const r = await fetch(API+'/access-templates', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name, source_role, description, created_by: currentUser?.employee_id||'system'})});
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Could not save template'); return; }
    _upcTemplates = null;
    await _upcLoadTemplates();
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcDeleteTemplate(id, name) {
  if (!confirm('Delete template "'+name+'"? Roles it was applied to keep their current access.')) return;
  try {
    const r = await fetch(API+'/access-templates/'+id+'?deleted_by='+(currentUser?.employee_id||'system'), {method:'DELETE'});
    if (!r.ok) { const d = await r.json(); alert(d.detail || 'Delete failed'); return; }
    delete _upcTplDiff[id];
    _upcTemplates = null;
    await _upcLoadTemplates();
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcPreviewTemplate(id) {
  const role = (document.getElementById('tpl-target-'+id)||{}).value || '';
  if (!role) { alert('Pick the role to apply this template to first.'); return; }
  try {
    const r = await fetch(API+'/access-templates/'+id+'/diff/'+role);
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Preview failed'); return; }
    _upcTplDiff[id] = d;
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcApplyTemplate(id, name) {
  const role = (document.getElementById('tpl-target-'+id)||{}).value || '';
  if (!role) { alert('Pick the role to apply this template to first.'); return; }
  if (!confirm('Apply template "'+name+'" to '+role.toUpperCase()+'?\n\nThis replaces the role\u2019s current permissions (logged in the Audit Log).')) return;
  try {
    const r = await fetch(API+'/access-templates/'+id+'/apply/'+role+'?applied_by='+(currentUser?.employee_id||'system'), {method:'POST'});
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Apply failed'); return; }
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    delete _upcTplDiff[id];
    _upcTemplates = null;
    await _upcLoadTemplates();
    alert('\u2713 ' + d.message);
  } catch(e) { alert('Error: ' + e.message); }
}

function _upcToggleExpand(modKey) {
  _upcExpanded[modKey] = !_upcExpanded[modKey];
  _renderPermCenter(document.getElementById('content'));
}

async function _upcToggleAll(role, modKey, rbacKey) {
  const mod = UPC_MODULES.find(m => m.key === modKey);
  // Sub-module (e.g. hr_employee_directory) uses the full action set
  const actions = mod ? mod.actions : ['view','add','update','delete','export','approve','publish','assign'];
  const rbacActions = (_upcRbacMap[role] || {})[rbacKey] || [];
  const allOn = actions.every(a => rbacActions.includes(a));

  try {
    // Toggle: if all ON → turn all OFF. Otherwise → turn all ON.
    const permRes = await fetch(API+'/permissions/'+role);
    const permData = await permRes.json();
    const perms = permData.permissions || {};
    perms[rbacKey] = allOn ? [] : [...actions];
    await fetch(API+'/permissions/'+role+'?changed_by='+(currentUser?.employee_id||'system'), {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});

    // Sync module visibility (only for top-level modules)
    if (mod) {
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      modules[modKey] = !allOn;
      await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
    }

    // Refresh
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcToggleSub(role, modKey, rbacKey, action) {
  try {
    const permRes = await fetch(API+'/permissions/'+role);
    const permData = await permRes.json();
    const perms = permData.permissions || {};
    const current = perms[rbacKey] || [];

    if (current.includes(action)) {
      perms[rbacKey] = current.filter(a => a !== action);
    } else {
      perms[rbacKey] = [...current, action];
    }
    await fetch(API+'/permissions/'+role+'?changed_by='+(currentUser?.employee_id||'system'), {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});

    // Sync module visibility
    if (perms[rbacKey].length > 0) {
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      if (!modules[modKey]) {
        modules[modKey] = true;
        await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
      }
    } else {
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      modules[modKey] = false;
      await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
    }

    // Refresh
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcGrantAll(role) {
  if (!confirm('Grant FULL ACCESS to all modules for ' + role.toUpperCase() + '?')) return;
  try {
    const perms = {};
    UPC_MODULES.forEach(mod => { perms[mod.rbac] = [...mod.actions]; });
    await fetch(API+'/permissions/'+role+'?changed_by='+(currentUser?.employee_id||'system'), {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});
    const modRes = await fetch(API+'/module-permissions/'+role);
    const modData = await modRes.json();
    const modules = modData.modules || {};
    UPC_MODULES.forEach(mod => { modules[mod.key] = true; });
    await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcViewOnly(role) {
  if (!confirm('Set VIEW-ONLY for all modules for ' + role.toUpperCase() + '?')) return;
  try {
    const perms = {};
    UPC_MODULES.forEach(mod => { perms[mod.rbac] = ['view']; });
    await fetch(API+'/permissions/'+role+'?changed_by='+(currentUser?.employee_id||'system'), {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcResetRole(role) {
  if (!confirm('Reset ' + role.toUpperCase() + ' to default permissions? This cannot be undone.')) return;
  try {
    await fetch(API+'/permissions/reset/'+role+'?reset_by='+(currentUser?.employee_id||'system'), {method:'POST'});
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcApplyPreset(role) {
  if (role === 'superadmin') { alert('SuperAdmin already has full access.'); return; }
  if (!confirm('Apply the RECOMMENDED permission preset for ' + role.toUpperCase() + '?\n\nThis sets the sensible day-to-day access for this role in one tap. You can still fine-tune individual ticks afterwards.')) return;
  try {
    const res = await fetch(API+'/permissions/apply-preset/'+role+'?applied_by='+(currentUser?.employee_id||'system'), {method:'POST'});
    if (!res.ok) { const e = await res.json().catch(()=>({})); throw new Error(e.detail || ('HTTP '+res.status)); }
    const [mr, rr] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _upcModMap = await mr.json();
    _upcRbacMap = await rr.json();
    _renderPermCenter(document.getElementById('content'));
  } catch(e) { alert('Error: ' + e.message); }
}

// ==================== EMPLOYEE OVERRIDES TAB ====================
function _renderEmployeeOverrides() {
  window._upcSubModuleMap = UPC_SUB_MODULE_MAP;

  // Use same module definitions as Role Permissions tab for consistency
  // All 8 actions shown for every module as requested
  const allActions = ['view','add','update','delete','export','approve','publish','assign'];
  const allActionLabels = {view:'View',add:'Add',update:'Update',delete:'Delete',export:'Export',approve:'Approve',publish:'Publish',assign:'Assign'};
  // Build module list from UPC_MODULES (same as Role Permissions)
  const allModules = UPC_MODULES.map(m => m.rbac);
  const moduleLabels = {};
  UPC_MODULES.forEach(m => { moduleLabels[m.rbac] = m.label; });
  window._upcAllModules = allModules;
  window._upcAllActions = allActions;
  window._upcModuleLabels = moduleLabels;

  let html = '<div class="card" data-testid="employee-overrides-card" style="padding:20px">';
  html += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;flex-wrap:wrap;gap:8px">';
  html += '<div>';
  html += '<h3 style="margin:0;color:#1E293B;font-size:16px;font-weight:700">Employee-Specific Permissions</h3>';
  html += '<p style="color:#6B7280;font-size:12px;margin:2px 0 0">Override role defaults for individual employees. Changes override role settings.</p>';
  html += '</div></div>';

  // Employee search/select
  html += '<div style="margin-bottom:16px;max-width:450px">';
  html += '<label style="font-size:12px;font-weight:600;color:#374151;display:block;margin-bottom:4px">Select Employee</label>';
  html += '<div style="position:relative" class="search-select-wrap">';
  html += '<input type="text" id="upc-emp-search" autocomplete="off" placeholder="Search by name or ID..." onfocus="openSearchSelect(\'upc-emp\')" oninput="filterSearchSelect(\'upc-emp\')" data-testid="emp-search-input" style="padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:8px;width:100%;font-size:13px;box-sizing:border-box;outline:none;transition:border 0.2s" onfocus="this.style.borderColor=\'#C04365\'" onblur="setTimeout(()=>{this.style.borderColor=\'#D1D5DB\'},200)">';
  html += '<input type="hidden" id="upc-emp" value="">';
  html += '<div id="upc-emp-list" class="search-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:250px;overflow-y:auto;background:#fff;border:1.5px solid #D1D5DB;border-radius:8px;z-index:50;margin-top:2px;box-shadow:0 8px 24px rgba(0,0,0,0.12)">';
  html += '<div class="ss-opt" data-value="" onclick="_upcPickEmp(\'\',\'\')" style="padding:10px 12px;cursor:pointer;font-size:13px;color:#9CA3AF;border-bottom:1px solid #F3F4F6">-- Choose an employee --</div>';
  _upcUsers.filter(u => u.role !== 'superadmin').sort((a,b) => a.name.localeCompare(b.name)).forEach(u => {
    const color = UPC_ROLE_COLORS[u.role] || '#6B7280';
    const label = u.employee_id + ' - ' + (u.name||'Unknown') + ' (' + (u.role||'employee').toUpperCase() + ')';
    html += '<div class="ss-opt" data-value="'+u.employee_id+'" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+' '+(u.role||'')+'" onclick="_upcPickEmp(\''+u.employee_id+'\',\''+label.replace(/'/g,"\\'")+'\')" style="padding:10px 12px;cursor:pointer;font-size:13px;border-bottom:1px solid #F3F4F6;transition:background 0.1s" onmouseenter="this.style.background=\'#FDF2F4\'" onmouseleave="this.style.background=\'#fff\'">';
    html += '<span style="font-weight:600;color:#1E293B">'+u.employee_id+'</span>';
    html += ' <span style="color:#6B7280">'+u.name+'</span>';
    html += ' <span style="font-size:10px;padding:1px 6px;border-radius:3px;background:'+color+'15;color:'+color+';font-weight:600">'+u.role.toUpperCase()+'</span>';
    html += '</div>';
  });
  html += '</div></div></div>';

  html += '<div id="upc-emp-matrix" data-testid="emp-matrix-container">';
  html += '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px"><i class="fas fa-user-shield" style="font-size:32px;display:block;margin-bottom:8px"></i>Select an employee to manage their permissions</div>';
  html += '</div>';

  html += '</div>';
  return html;
}

function _upcPickEmp(eid, label) {
  document.getElementById('upc-emp').value = eid;
  document.getElementById('upc-emp-search').value = eid ? label : '';
  document.getElementById('upc-emp-list').style.display = 'none';
  if (eid) _upcLoadEmpPerms(eid);
  else document.getElementById('upc-emp-matrix').innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px"><i class="fas fa-user-shield" style="font-size:32px;display:block;margin-bottom:8px"></i>Select an employee to manage their permissions</div>';
}

async function _upcLoadEmpPerms(eid) {
  const container = document.getElementById('upc-emp-matrix');
  container.innerHTML = '<div style="text-align:center;padding:30px"><div class="spinner"></div></div>';
  try {
    if (!window._upcPresets) {
      try { const pr = await fetch(API+'/user-rbac-presets'); if (pr.ok) window._upcPresets = (await pr.json()).presets || []; } catch (e) { window._upcPresets = []; }
    }
    const res = await fetch(API+'/user-rbac/'+eid);
    const data = await res.json();
    window._upcEmpPermState = {};

    const allModules = window._upcAllModules;
    const allActions = window._upcAllActions;
    const moduleLabels = window._upcModuleLabels;
    const subModuleMap = window._upcSubModuleMap;

    let html = '';
    // User info card
    const roleColor = UPC_ROLE_COLORS[data.role] || '#6B7280';
    html += '<div style="background:linear-gradient(135deg,#F9FAFB 0%,#FDF2F4 100%);border-radius:10px;padding:14px 16px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">';
    html += '<div style="display:flex;align-items:center;gap:10px">';
    html += '<div style="width:36px;height:36px;border-radius:50%;background:'+roleColor+';display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:14px">'+data.name.charAt(0)+'</div>';
    html += '<div>';
    html += '<div style="font-weight:700;color:#1E293B;font-size:14px">'+data.name+' <span style="color:#6B7280;font-weight:400">('+eid+')</span></div>';
    html += '<div style="display:flex;gap:6px;margin-top:2px">';
    html += '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:'+roleColor+';color:#fff;font-weight:600">'+data.role.toUpperCase()+'</span>';
    if (data.is_admin) html += '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#10B981;color:#fff;font-weight:600">ADMIN</span>';
    html += data.has_override
      ? '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#F59E0B;color:#fff;font-weight:600">CUSTOM PERMS</span>'
      : '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#6B7280;color:#fff;font-weight:600">ROLE DEFAULTS</span>';
    if (data.locked) {
      const pl = data.preset ? ((window._upcPresets||[]).find(p => p.key === data.preset) || {}).label : '';
      html += '<span data-testid="emp-perm-locked-badge" title="Only the ticked modules are allowed — anything unticked (including modules added later) stays hidden" style="font-size:10px;padding:2px 8px;border-radius:4px;background:#1E293B;color:#fff;font-weight:600"><i class="fas fa-lock" style="margin-right:4px;font-size:9px"></i>LOCKED · '+(pl ? ('PRESET: '+pl.toUpperCase()) : 'TICKED ONLY')+'</span>';
    }
    html += '</div></div></div>';
    html += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
    html += '<button data-testid="emp-copy-access" onclick="_upcCopyOpen(\''+eid+'\')" title="Give this person a colleague\'s modules, pages and team roles in one click" style="padding:6px 14px;border:1.5px solid #C04365;border-radius:6px;background:#fff;color:#C04365;font-size:11px;font-weight:700;cursor:pointer"><i class="fas fa-clone" style="margin-right:5px"></i>Copy access from…</button>';
    html += '<button data-testid="reset-emp-perms" onclick="_upcResetEmpPerms(\''+eid+'\')" style="padding:6px 14px;border:1px solid #EF4444;border-radius:6px;background:#FEF2F2;color:#EF4444;font-size:11px;font-weight:600;cursor:pointer">Reset to Defaults</button>';
    html += '</div></div>';
    html += '<div id="upc-copy-panel" data-testid="upc-copy-panel" style="display:none;margin-bottom:14px"></div>';

    // pt.615 — personal download switch: managers / employees get no files unless it is turned on here
    const dl = data.download || {by_role: true, access: 'off'};
    html += '<div data-testid="emp-download-box" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px;padding:10px 12px;border-radius:8px;background:#F0FDF4;border:1px solid #BBF7D0">';
    html += '<span style="font-size:11px;font-weight:700;color:#166534;letter-spacing:.4px"><i class="fas fa-file-excel" style="margin-right:5px"></i>FILES (EXCEL / PDF)</span>';
    if (dl.by_role) {
      html += '<span data-testid="emp-download-by-role" style="font-size:11.5px;color:#166534">On through this person\'s role or department.</span>';
    } else {
      [['off', 'Off'], ['attendance_sheet', 'Attendance pages only'], ['all', 'Every screen they can open']].forEach(o => {
        const on = dl.access === o[0];
        html += '<button data-testid="emp-download-'+o[0]+'" data-on="'+(on?'1':'0')+'" data-dl-ok onclick="_upcSetDownload(\''+eid+'\',\''+o[0]+'\')" style="padding:6px 12px;border-radius:999px;border:1.5px solid '+(on?'#166534':'#86EFAC')+';background:'+(on?'#166534':'#fff')+';color:'+(on?'#fff':'#166534')+';font-size:11px;font-weight:700;cursor:pointer">'+(on?'<i class="fas fa-check" style="margin-right:5px"></i>':'')+o[1]+'</button>';
      });
      const note = dl.access === 'all' ? 'This person gets files on every screen they can open, like HR and directors. For the Monthly Attendance Sheet Excel also tick <b>Export</b> on that row below.'
        : dl.access === 'attendance_sheet' ? 'This person gets the Excel on <b>Staff Attendance</b>, and on <b>Monthly Attendance Sheet</b> when <b>View</b> is ticked on that row below. Every other file stays off.'
        : 'Managers and employees get no files. An <b>Export</b> tick below has no effect while this is Off.';
      html += '<span data-testid="emp-download-note" style="flex-basis:100%;font-size:11px;color:#4B5563;line-height:1.5">'+note+'</span>';
    }
    html += '</div>';

    // pt.398 — modules registered AFTER this employee's override was saved are not in the override yet, so they still
    // follow the role default. Flag them so the admin knows a Save is needed to lock them down.
    const ovr = data.override_permissions || {};
    const viaRole = (data.has_override && !data.locked)
      ? allModules.filter(m => !Object.prototype.hasOwnProperty.call(ovr, m) && (data.effective_permissions[m] || []).length)
      : [];
    if (data.locked) {
      html += '<div data-testid="emp-perm-locked-note" style="margin-bottom:10px;padding:9px 12px;border-radius:8px;background:#F1F5F9;border:1px solid #CBD5E1;color:#1E293B;font-size:11.5px;line-height:1.5">';
      html += '<i class="fas fa-lock" style="margin-right:6px"></i><b>Locked to ticked only.</b> This employee gets exactly what is ticked below — modules added to the app later stay hidden until you tick them. Saving keeps the lock; use <b>Unlock</b> to let unticked modules follow the role again.</div>';
    }
    if (viaRole.length) {
      html += '<div data-testid="emp-perm-via-role-note" style="margin-bottom:10px;padding:9px 12px;border-radius:8px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;font-size:11.5px;line-height:1.5">';
      html += '<i class="fas fa-exclamation-triangle" style="margin-right:6px"></i><b>'+viaRole.length+' module(s) still follow the <u>role default</u></b> for this employee (not in the saved override yet): ';
      html += viaRole.map(m => '<span style="display:inline-block;margin:2px 3px;padding:1px 7px;border-radius:10px;background:#FEF3C7;border:1px solid #FCD34D;font-weight:600">'+(moduleLabels[m]||m)+'</span>').join('');
      html += '<div style="margin-top:4px">Untick what they should not have and press <b>Save Permissions</b> — the override then covers every module.</div></div>';
    }

    // pt.402 — Lock presets: one tap ticks the right modules and locks (admin can cancel the lock and tweak first)
    const presets = window._upcPresets || [];
    if (presets.length) {
      html += '<div data-testid="emp-perm-presets" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px;padding:10px 12px;border-radius:8px;background:#FDF2F5;border:1px solid #F3D3DC">';
      html += '<span style="font-size:11px;font-weight:700;color:#C04365;letter-spacing:.4px">LOCK PRESETS</span>';
      presets.forEach(p => {
        const active = data.preset === p.key;
        html += '<button data-testid="emp-preset-'+p.key+'" onclick="_upcApplyPreset(\''+eid+'\',\''+p.key+'\')" title="'+String(p.description||'').replace(/"/g,'&quot;')+'" style="padding:6px 12px;border-radius:999px;border:1.5px solid '+(active?'#1E293B':'#C04365')+';background:'+(active?'#1E293B':'#fff')+';color:'+(active?'#fff':'#C04365')+';font-size:11.5px;font-weight:700;cursor:pointer"><i class="fas fa-lock" style="margin-right:5px;font-size:10px"></i>'+p.label+(active?' ✓':'')+'</button>';
      });
      html += '<span style="font-size:11px;color:#6B7280">Tick exactly the preset\'s modules and lock — everything else (incl. future modules) stays hidden.</span>';
      html += '</div>';
    }

    // Permission table - all 8 actions as columns for all modules (matching Role Permissions modules)
    html += '<div style="overflow-x:auto"><table data-testid="emp-perm-table" style="width:100%;font-size:12px;border-collapse:separate;border-spacing:0">';
    html += '<thead><tr><th style="text-align:left;padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:200px">Module</th>';
    allActions.forEach(a => {
      html += '<th style="text-align:center;padding:8px 4px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:60px;font-size:11px;text-transform:capitalize">'+(UPC_ACT_LABELS[a]||a)+'</th>';
    });
    html += '</tr></thead><tbody>';

    allModules.forEach((mod, i) => {
      const effective = data.effective_permissions[mod] || [];
      window._upcEmpPermState[mod] = [...effective];
      const bg = i % 2 === 0 ? '#fff' : '#FAFBFC';
      const hoNote = (mod === 'walk_ins' && data.walk_ins_ho_disabled)
        ? '<div data-testid="emp-perm-walkins-ho-note" style="font-size:10.5px;color:#9A3412;font-weight:500;margin-top:3px"><i class="fas fa-ban" style="margin-right:4px"></i>Head Office staff: Walk-In Tracker is switched off (only SuperAdmin keeps it) — ticks here have no effect.</div>'
        : '';
      const viaRoleTag = (data.has_override && !data.locked && !Object.prototype.hasOwnProperty.call(ovr, mod) && effective.length)
        ? ' <span data-testid="emp-perm-via-role-'+mod+'" title="Not in this employee\'s override yet — inherited from the role default" style="font-size:9px;padding:1px 6px;border-radius:8px;background:#FEF3C7;color:#92400E;font-weight:700;vertical-align:middle">VIA ROLE</span>'
        : '';
      html += '<tr style="background:'+bg+'"><td style="font-weight:600;color:#C04365;padding:8px 10px;border-bottom:1px solid #F0F0F0">'+(moduleLabels[mod]||mod)+viaRoleTag+hoNote+'</td>';
      allActions.forEach(act => {
        const checked = effective.includes(act);
        html += '<td style="text-align:center;padding:6px;border-bottom:1px solid #F0F0F0"><input type="checkbox" data-testid="emp-perm-'+mod+'-'+act+'" id="emp-p-'+mod+'-'+act+'" '+(checked?'checked':'')+' onchange="_upcToggleEmpPerm(\''+mod+'\',\''+act+'\',this.checked)" style="width:16px;height:16px;cursor:pointer;accent-color:#C04365"></td>';
      });
      html += '</tr>';

      const subs = subModuleMap[mod];
      if (subs) {
        subs.forEach(sub => {
          const subEff = data.effective_permissions[sub.key] || [];
          window._upcEmpPermState[sub.key] = [...subEff];
          html += '<tr style="background:#FEFCFD"><td style="padding:6px 10px 6px 30px;color:#6B7280;font-size:11px;border-bottom:1px solid #F8F0F2"><i class="fas fa-level-up-alt fa-rotate-90" style="font-size:9px;color:#D1D5DB;margin-right:4px"></i>'+sub.label+'</td>';
          allActions.forEach(act => {
            const checked = subEff.includes(act);
            html += '<td style="text-align:center;padding:4px;border-bottom:1px solid #F8F0F2"><input type="checkbox" data-testid="emp-perm-'+sub.key+'-'+act+'" id="emp-p-'+sub.key+'-'+act+'" '+(checked?'checked':'')+' onchange="_upcToggleEmpPerm(\''+sub.key+'\',\''+act+'\',this.checked)" style="width:14px;height:14px;cursor:pointer;accent-color:#C04365"></td>';
          });
          html += '</tr>';
          if (sub.key === 'sales_turnover') html += _upcSalesExportHintRow(1 + allActions.length, 'emp-perm-sales-export-hint');
        });
      }
    });

    html += '</tbody></table></div>';

    // Action buttons
    html += '<div style="margin-top:14px;display:flex;gap:8px;flex-wrap:wrap">';
    html += '<button data-testid="save-emp-perms" onclick="_upcSaveEmpPerms(\''+eid+'\')" style="padding:10px 24px;background:#C04365;color:#fff;border:none;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer;transition:opacity 0.2s" onmouseenter="this.style.opacity=0.9" onmouseleave="this.style.opacity=1">'+(data.locked ? 'Save (keep lock)' : 'Save Permissions')+'</button>';
    // pt.399 — Lock to ticked only: saves EVERY module explicitly so new modules stay hidden for restricted users
    html += data.locked
      ? '<button data-testid="emp-unlock" onclick="_upcSaveEmpPerms(\''+eid+'\', false)" title="Unticked modules follow the role default again" style="padding:10px 20px;background:#fff;color:#1E293B;border:1.5px solid #1E293B;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-lock-open" style="margin-right:6px"></i>Unlock</button>'
      : '<button data-testid="emp-lock-ticked" onclick="_upcSaveEmpPerms(\''+eid+'\', true)" title="Save the ticked modules as the complete list — anything unticked, including modules added later, stays hidden" style="padding:10px 20px;background:#1E293B;color:#fff;border:none;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-lock" style="margin-right:6px"></i>Lock to ticked only</button>';
    html += '<button data-testid="emp-clear-all" onclick="_upcEmpClearAll()" style="padding:10px 20px;background:#EF4444;color:#fff;border:none;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer">Clear All</button>';
    html += '<button data-testid="emp-full-access" onclick="_upcEmpFullAccess()" style="padding:10px 20px;background:#10B981;color:#fff;border:none;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer">Grant Full Access</button>';
    html += '<button data-testid="emp-view-only" onclick="_upcEmpViewOnly()" style="padding:10px 20px;background:#F59E0B;color:#fff;border:none;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer">Set View Only</button>';
    html += '</div>';
    html += '<div id="upc-proc-pages" data-testid="upc-proc-pages" style="margin-top:18px"></div>';   // pt.564

    container.innerHTML = html;
    _upcLoadProcPages(eid);
  } catch(e) {
    container.innerHTML = '<p style="color:#EF4444;padding:16px">Error loading permissions: '+e.message+'</p>';
  }
}

// pt.564 — Procurement pages for this employee: the job default or their own ticked list (same as Procurement → Settings → Page access)
async function _upcLoadProcPages(eid) {
  const box = document.getElementById('upc-proc-pages');
  if (!box) return;
  box.innerHTML = '<div style="color:#6B7280;font-size:12px"><i class="fas fa-spinner fa-spin" style="margin-right:6px"></i>Procurement pages…</div>';
  try {
    const r = await fetch(API + '/procurement/page-access/' + encodeURIComponent(eid));
    if (!r.ok) { box.innerHTML = ''; return; }
    const d = await r.json();
    const own = Array.isArray(d.own_pages);
    window._upcProcPages = { eid: eid, ticks: d.pages.slice(), dirty: false, admin: !!d.is_admin };
    let h = '<div style="border:1px solid #E5E7EB;border-radius:10px;padding:14px 16px;background:#FCFCFD">';
    h += '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px"><h4 style="margin:0;font-size:14px;color:#1E293B">Procurement pages</h4>';
    h += '<span data-testid="upc-proc-pages-mode" style="font-size:10px;padding:2px 8px;border-radius:4px;font-weight:700;color:#fff;background:' + (d.is_admin ? '#10B981' : own ? '#F59E0B' : '#6B7280') + '">' + (d.is_admin ? 'ADMIN — EVERY PAGE' : own ? 'OWN LIST' : 'JOB DEFAULT') + '</span></div>';
    if (d.is_admin) {
      h += '<p style="font-size:12px;color:#6B7280;margin:0">Admins always see every Procurement page.</p></div>';
      box.innerHTML = h; return;
    }
    h += '<p style="font-size:12px;color:#6B7280;margin:0 0 10px">Which pages they see inside Procurement (pages not ticked are also blocked when opened from a link).</p>';
    if (!d.has_module) h += '<div data-testid="upc-proc-pages-no-module" style="margin:0 0 10px;padding:8px 10px;border-radius:8px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;font-size:11.5px"><i class="fas fa-exclamation-triangle" style="margin-right:6px"></i><b>' + _upcEsc(d.name) + ' cannot open Procurement yet</b> — tick Procurement (View) in the module table above and save; these pages apply after that.</div>';
    h += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:6px 14px;margin-bottom:12px">';
    d.catalog.forEach(function (p) {
      const id = p.route === '/' ? 'dashboard' : p.route.slice(1);
      h += '<label style="display:flex;gap:7px;align-items:flex-start;font-size:12.5px;cursor:pointer"><input type="checkbox" data-testid="upc-proc-page-' + id + '" ' + (d.pages.indexOf(p.route) >= 0 ? 'checked' : '') + ' onchange="_upcProcTick(\'' + p.route + '\', this.checked)" style="margin-top:2px;accent-color:#C04365">';
      h += '<span><b style="color:#1E293B">' + _upcEsc(p.label) + '</b>' + (d.job_pages.indexOf(p.route) >= 0 ? '<span style="display:block;font-size:10.5px;color:#9CA3AF">in their job default</span>' : '') + '</span></label>';
    });
    h += '</div><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">';
    h += '<button data-testid="upc-proc-pages-save" onclick="_upcSaveProcPages(false)" style="padding:8px 18px;background:#C04365;color:#fff;border:none;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer">Save Procurement pages</button>';
    if (own) h += '<button data-testid="upc-proc-pages-reset" onclick="_upcSaveProcPages(true)" style="padding:8px 16px;background:#fff;color:#1E293B;border:1.5px solid #1E293B;border-radius:8px;font-size:12px;font-weight:600;cursor:pointer">Back to job default</button>';
    h += '<span id="upc-proc-pages-dirty" data-testid="upc-proc-pages-dirty" style="display:none;font-size:11.5px;color:#B45309;font-weight:600">Unsaved page changes — saved with “Save Permissions” too</span>';
    h += '</div></div>';
    box.innerHTML = h;
  } catch (e) { box.innerHTML = ''; }
}

function _upcProcTick(route, on) {
  const st = window._upcProcPages; if (!st) return;
  st.ticks = st.ticks.filter(function (r) { return r !== route; });
  if (on) st.ticks.push(route);
  st.dirty = true;   // pt.591 — "Save Permissions" saves these too (owner: ticks were lost when the module table was saved)
  const n = document.getElementById('upc-proc-pages-dirty'); if (n) n.style.display = 'inline';
}

async function _upcPutProcPages(st, reset) {
  const r = await fetch(API + '/procurement/page-access/' + encodeURIComponent(st.eid), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pages: reset ? null : st.ticks }) });
  const d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.detail || 'Procurement pages: save failed');
  st.dirty = false;
  return d;
}

async function _upcSaveProcPages(reset) {
  const st = window._upcProcPages; if (!st) return;
  try {
    await _upcPutProcPages(st, reset);
    if (typeof showToast === 'function') showToast(reset ? 'Back to the job default' : 'Procurement pages saved', 'success');
    _upcLoadProcPages(st.eid);
  } catch (e) { alert(e.message || 'Save failed'); }
}

// pt.402 — apply a lock preset: tick exactly its modules in the editor, then (on confirm) lock via the server
async function _upcApplyPreset(eid, key) {
  const p = (window._upcPresets || []).find(x => x.key === key);
  if (!p) return;
  const state = window._upcEmpPermState || {};
  Object.keys(state).forEach(mod => {
    const acts = p.permissions[mod] || [];
    state[mod] = [...acts];
    document.querySelectorAll('input[id^="emp-p-'+mod+'-"]').forEach(cb => {
      const act = cb.id.slice(('emp-p-'+mod+'-').length);
      cb.checked = acts.includes(act);
    });
  });
  Object.keys(p.permissions).forEach(mod => { if (!state[mod]) state[mod] = [...p.permissions[mod]]; });
  window._upcEmpPermState = state;
  const n = Object.keys(p.permissions).length;
  if (!confirm('Apply "' + p.label + '" and LOCK ' + eid + ' to these ' + n + ' module(s)?\n\n' + (p.description || '') + '\n\nCancel keeps the ticks in the editor so you can adjust before saving.')) return;
  try {
    const res = await fetch(API+'/user-rbac/'+eid+'/apply-preset?preset='+encodeURIComponent(key)+'&updated_by='+(currentUser?.employee_id||'superadmin'), {method:'POST'});
    if (!res.ok) { const e = await res.json().catch(() => ({})); alert('Could not apply preset: ' + (e.detail || res.status)); return; }
    alert('Locked ' + eid + ' to the "' + p.label + '" preset');
    _upcLoadEmpPerms(eid);
  } catch (e) { alert('Error: ' + e.message); }
}

async function _upcSetDownload(eid, access) {
  const what = {off: 'turn files OFF', attendance_sheet: 'allow ONLY the attendance Excel files (Staff Attendance and Monthly Attendance Sheet)', all: 'allow files on EVERY screen this person can open'}[access];
  if (!confirm('Do you want to ' + what + ' for ' + eid + '?\n\nTicks you changed below and did not save are not kept.')) return;
  try {
    const res = await fetch(API+'/user-rbac/'+eid+'/download-access', {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({access: access})});
    if (!res.ok) { const e = await res.json().catch(() => ({})); alert('Could not change this: ' + (e.detail || res.status)); return; }
    _upcLoadEmpPerms(eid);
  } catch (e) { alert('Error: ' + e.message); }
}

function _upcToggleEmpPerm(mod, act, checked) {
  if (!window._upcEmpPermState[mod]) window._upcEmpPermState[mod] = [];
  if (checked && !window._upcEmpPermState[mod].includes(act)) window._upcEmpPermState[mod].push(act);
  if (!checked) window._upcEmpPermState[mod] = window._upcEmpPermState[mod].filter(a => a !== act);
}

async function _upcSaveEmpPerms(eid, lock) {
  if (lock === true) {
    const ticked = Object.keys(window._upcEmpPermState || {}).filter(k => (window._upcEmpPermState[k] || []).length).length;
    if (!confirm('Lock ' + eid + ' to the ' + ticked + ' ticked module(s) only?\n\nEverything unticked — including modules added to the app later — stays hidden until you tick it here.')) return;
  }
  try {
    const body = {permissions: window._upcEmpPermState};
    if (lock === true || lock === false) body.lock = lock;
    const res = await fetch(API+'/user-rbac/'+eid+'?updated_by='+(currentUser?.employee_id||'superadmin'), {
      method:'PUT',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)
    });
    if (res.ok) {
      let pagesMsg = '';
      const pst = window._upcProcPages;   // pt.591 — ticked Procurement pages are saved with the modules (they were lost on reload)
      if (pst && pst.eid === eid && pst.dirty && !pst.admin) {
        try { await _upcPutProcPages(pst, false); pagesMsg = '\nProcurement pages saved too.'; } catch (pe) { pagesMsg = '\n' + pe.message; }
      }
      alert((lock === true ? 'Locked: ' + eid + ' now gets only the ticked modules' : (lock === false ? 'Unlocked: unticked modules follow the role default for ' + eid : 'Permissions saved for ' + eid)) + pagesMsg);
      _upcLoadEmpPerms(eid);
    } else {
      const d = await res.json();
      alert('Error: ' + (d.detail || 'Failed to save'));
    }
  } catch(e) { alert('Error: ' + e.message); }
}

async function _upcResetEmpPerms(eid) {
  if (!confirm('Reset ' + eid + ' to role defaults? All custom overrides will be removed.')) return;
  try {
    const res = await fetch(API+'/user-rbac/'+eid, {method:'DELETE'});
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      alert('Could not reset ' + eid + ': ' + (e.detail || ('HTTP ' + res.status)) + (res.status === 403 && /safety/i.test(e.detail||'') ? '\n\nTip: in the preview (Read-only Safety Mode) deletes are blocked — use Unlock + untick instead, or reset in production.' : ''));
      return;
    }
    alert('Reset to defaults for ' + eid);
    _upcLoadEmpPerms(eid);
  } catch(e) { alert('Error: ' + e.message); }
}

function _upcEmpFullAccess() {
  const allMods = [...window._upcAllModules];
  Object.values(window._upcSubModuleMap).forEach(subs => subs.forEach(s => allMods.push(s.key)));
  const allActs = window._upcAllActions;
  allMods.forEach(mod => {
    window._upcEmpPermState[mod] = [...allActs];
    allActs.forEach(act => { const cb = document.getElementById('emp-p-'+mod+'-'+act); if(cb) cb.checked = true; });
  });
}

function _upcEmpViewOnly() {
  const allMods = [...window._upcAllModules];
  Object.values(window._upcSubModuleMap).forEach(subs => subs.forEach(s => allMods.push(s.key)));
  const allActs = window._upcAllActions;
  allMods.forEach(mod => {
    window._upcEmpPermState[mod] = ['view'];
    allActs.forEach(act => { const cb = document.getElementById('emp-p-'+mod+'-'+act); if(cb) cb.checked = (act === 'view'); });
  });
}

function _upcEmpClearAll() {
  const allMods = [...window._upcAllModules];
  Object.values(window._upcSubModuleMap).forEach(subs => subs.forEach(s => allMods.push(s.key)));
  const allActs = window._upcAllActions;
  allMods.forEach(mod => {
    window._upcEmpPermState[mod] = [];
    allActs.forEach(act => { const cb = document.getElementById('emp-p-'+mod+'-'+act); if(cb) cb.checked = false; });
  });
}


// ==================== STORE VISIBILITY TAB ====================
let _svBranches = [];
let _svUsers = [];
let _svConfig = {};
let _svSelectedRole = 'director';

function _renderStoreVisibilityTab() {
  let html = '<div class="card" data-testid="store-visibility-card" style="padding:20px">';
  html += '<div style="margin-bottom:16px">';
  html += '<h3 style="margin:0;color:#1E293B;font-size:16px;font-weight:700">Store Visibility Settings</h3>';
  html += '<p style="color:#6B7280;font-size:12px;margin:2px 0 0">Control which stores/branches each role or employee can see on the Sales Dashboard</p>';
  html += '</div>';

  // Role-based visibility rules
  html += '<div style="background:#F9FAFB;border-radius:10px;padding:14px;margin-bottom:16px">';
  html += '<div style="font-size:13px;font-weight:700;color:#374151;margin-bottom:10px">Role-Based Access Rules</div>';

  const roleRules = [
    {role:'chairman',icon:'fa-crown',color:'#7C3AED',rule:'All Stores',desc:'Full access to all branches and stores'},
    {role:'md',icon:'fa-building',color:'#2563EB',rule:'All Stores',desc:'Full access to all branches and stores'},
    {role:'coo',icon:'fa-sitemap',color:'#0891B2',rule:'All Stores',desc:'Full access to all branches and stores'},
    {role:'director',icon:'fa-store',color:'#059669',rule:'Assigned Stores',desc:'Can see only their assigned branches (set in Employee Management)'},
    {role:'hod',icon:'fa-store-alt',color:'#D97706',rule:'Assigned Stores',desc:'Can see only their assigned branches (set in Employee Management)'},
    {role:'manager',icon:'fa-user-tie',color:'#DC2626',rule:'Own Branch',desc:'Own branch — or exactly the stores assigned below (Employee Branch Assignments)'},
    {role:'hr',icon:'fa-user-shield',color:'#C04365',rule:'All Stores',desc:'Head-office function — sees performance/attendance/payroll for every branch'},
    {role:'employee',icon:'fa-user',color:'#6B7280',rule:'Own Branch',desc:'Own branch — or exactly the stores assigned below (Employee Branch Assignments)'},
  ];

  roleRules.forEach(r => {
    const ruleBg = r.rule === 'All Stores' ? '#ECFDF5' : r.rule === 'Assigned Stores' ? '#FFFBEB' : '#F3F4F6';
    const ruleColor = r.rule === 'All Stores' ? '#059669' : r.rule === 'Assigned Stores' ? '#D97706' : '#6B7280';
    html += '<div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #E5E7EB">';
    html += '<i class="fas '+r.icon+'" style="width:20px;text-align:center;color:'+r.color+';font-size:13px"></i>';
    html += '<span style="font-weight:600;color:#1E293B;font-size:13px;min-width:80px;text-transform:uppercase">'+r.role+'</span>';
    html += '<span style="padding:2px 10px;border-radius:4px;background:'+ruleBg+';color:'+ruleColor+';font-size:11px;font-weight:600;min-width:100px;text-align:center">'+r.rule+'</span>';
    html += '<span style="color:#6B7280;font-size:11px;flex:1">'+r.desc+'</span>';
    html += '</div>';
  });
  html += '</div>';

  // Employee branch assignment section
  html += '<div style="margin-top:16px">';
  html += '<div style="font-size:13px;font-weight:700;color:#374151;margin-bottom:10px">Employee Branch Assignments</div>';
  html += '<p style="color:#6B7280;font-size:12px;margin-bottom:10px">Assign stores to ANY employee — directors, zonal / cluster heads, HO staff or managers — so their Sales Dashboard shows exactly those stores (multi-store view). Needs the Sales Dashboard module ticked for them in Employee Overrides.</p>';

  // Employee search
  html += '<div style="margin-bottom:12px;max-width:450px">';
  html += '<div style="position:relative" class="search-select-wrap">';
  html += '<input type="text" id="sv-emp-search" autocomplete="off" placeholder="Search employee by name or ID..." oninput="_svFilterEmployees(this.value)" data-testid="sv-emp-search" style="padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:8px;width:100%;font-size:13px;box-sizing:border-box;outline:none;transition:border 0.2s" onfocus="this.style.borderColor=\'#C04365\';document.getElementById(\'sv-emp-list\').style.display=\'block\'" onblur="setTimeout(()=>{document.getElementById(\'sv-emp-list\').style.display=\'none\'},200)">';
  html += '<div id="sv-emp-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:250px;overflow-y:auto;background:#fff;border:1.5px solid #D1D5DB;border-radius:8px;z-index:50;margin-top:2px;box-shadow:0 8px 24px rgba(0,0,0,0.12)">';
  
  const directorRoles = ['director','hod','coo','md','chairman','manager'];
  _upcUsers.filter(u => u.role !== 'superadmin').sort((a,b) => {
    const ai = directorRoles.indexOf(a.role);
    const bi = directorRoles.indexOf(b.role);
    return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
  }).forEach(u => {
    const color = UPC_ROLE_COLORS[u.role] || '#6B7280';
    html += '<div class="sv-emp-opt" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+' '+(u.role||'')+'" onclick="_svSelectEmployee(\''+u.employee_id+'\')" style="padding:10px 12px;cursor:pointer;font-size:13px;border-bottom:1px solid #F3F4F6;display:flex;align-items:center;gap:6px" onmouseenter="this.style.background=\'#FDF2F4\'" onmouseleave="this.style.background=\'#fff\'">';
    html += '<span style="font-weight:600;color:#1E293B">'+u.employee_id+'</span>';
    html += '<span style="color:#6B7280;flex:1">'+u.name+'</span>';
    html += '<span style="font-size:10px;padding:1px 6px;border-radius:3px;background:'+color+'15;color:'+color+';font-weight:600">'+u.role.toUpperCase()+'</span>';
    if (u.branch_id) html += '<span style="font-size:10px;color:#9CA3AF;margin-left:2px">'+u.branch_id+'</span>';
    html += '<span data-testid="sv-sees-'+u.employee_id+'" title="Sales Dashboard stores (saved)" style="font-size:10px;color:#6B7280;background:#F3F4F6;border-radius:3px;padding:1px 6px;max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">sees: '+_svScopeLabel(u, null)+'</span>';
    html += '</div>';
  });
  html += '</div></div></div>';

  html += '<div id="sv-emp-detail" data-testid="sv-emp-detail">';
  html += '<div style="text-align:center;padding:30px;color:#9CA3AF;font-size:13px"><i class="fas fa-store" style="font-size:28px;display:block;margin-bottom:6px"></i>Select an employee to manage their branch assignments</div>';
  html += '</div>';

  html += '</div>';
  html += '</div>';
  return html;
}

function _svFilterEmployees(query) {
  const q = query.toLowerCase();
  document.querySelectorAll('.sv-emp-opt').forEach(el => {
    const s = el.getAttribute('data-search') || '';
    el.style.display = s.includes(q) ? 'flex' : 'none';
  });
}

// pt.408 — Scope preview. Mirrors backend sales_dashboard MANAGEMENT_ROLES / granted_scope(): leadership + HR/HOD see every
// store; directors see the stores they direct (Branches master) ∪ assignments; everyone else sees home ∪ assignments.
const SV_ALL_STORE_ROLES = ['superadmin', 'coo', 'chairman', 'md', 'hr', 'hod'];
const SV_DIRECTOR_ROLES = ['director', 'cluster_director', 'zonal_director'];
function _svScopeStores(u, ticked) {
  const role = String(u.role || '').toLowerCase();
  if (SV_ALL_STORE_ROLES.includes(role) || u.can_view_all_branches) return null;  // null = ALL stores
  const isHO = b => ['HO', 'HEAD OFFICE', 'HEADOFFICE'].includes(b);
  const home = String(u.branch_id || '').toUpperCase();
  const list = (ticked ? ticked.slice() : (u.assigned_branches || []).map(b => String(b).toUpperCase())).filter(b => b && !isHO(b));
  if (home && !isHO(home) && !list.includes(home)) list.unshift(home);
  return Array.from(new Set(list));
}
function _svScopeLabel(u, ticked) {
  const s = _svScopeStores(u, ticked);
  if (s === null) return 'ALL stores (' + String(u.role || '').toUpperCase() + ')';
  if (!s.length) return SV_DIRECTOR_ROLES.includes(String(u.role || '').toLowerCase()) ? 'stores they direct only' : 'own branch only (' + (u.branch_id || 'none') + ')';
  return s.join(', ');
}
function _svRenderScopePreview(eid) {
  const box = document.getElementById('sv-scope-preview');
  const u = (_upcUsers.find(x => x.employee_id === eid) || {});
  if (!box) return;
  const ticked = [];
  document.querySelectorAll('#sv-emp-detail input[data-branch]').forEach(cb => { if (cb.checked) ticked.push(cb.getAttribute('data-branch')); });
  const saved = _svScopeStores(u, null), now = _svScopeStores(u, ticked);
  if (now === null) {
    box.innerHTML = '<i class="fas fa-eye" style="margin-right:6px"></i><b>Will see:</b> ALL stores — ' + String(u.role || '').toUpperCase() + ' always sees every store; assignments are not needed.';
    box.style.background = '#F0FDF4'; box.style.borderColor = '#86EFAC'; box.style.color = '#166534';
    return;
  }
  const added = now.filter(b => !(saved || []).includes(b)), removed = (saved || []).filter(b => !now.includes(b));
  const dirty = added.length || removed.length;
  let h = '<i class="fas fa-eye" style="margin-right:6px"></i><b>Will see' + (dirty ? ' after Save' : '') + ':</b> ' + (now.length ? now.join(', ') + ' <span style="opacity:.7">(' + now.length + ' store' + (now.length === 1 ? '' : 's') + ')</span>' : 'no store data');
  if (SV_DIRECTOR_ROLES.includes(String(u.role || '').toLowerCase())) h += ' <span style="opacity:.7">+ stores they direct (Branches master)</span>';
  if (dirty) {
    h += '<div style="margin-top:4px;font-size:11px">';
    if (added.length) h += '<span data-testid="sv-scope-added" style="color:#15803D;font-weight:700;margin-right:10px">+ ' + added.join(', ') + '</span>';
    if (removed.length) h += '<span data-testid="sv-scope-removed" style="color:#B91C1C;font-weight:700;margin-right:10px">− ' + removed.join(', ') + '</span>';
    h += '<span style="color:#92400E">unsaved — press Save Assignments</span></div>';
  } else h += '<div style="margin-top:4px;font-size:11px;color:#6B7280">matches what is saved</div>';
  box.innerHTML = h;
  box.style.background = dirty ? '#FFFBEB' : '#F8FAFC'; box.style.borderColor = dirty ? '#FCD34D' : '#E2E8F0'; box.style.color = dirty ? '#92400E' : '#334155';
}

async function _svSelectEmployee(eid) {
  document.getElementById('sv-emp-list').style.display = 'none';
  const user = _upcUsers.find(u => u.employee_id === eid);
  if (!user) return;
  document.getElementById('sv-emp-search').value = eid + ' - ' + user.name;
  
  const container = document.getElementById('sv-emp-detail');
  container.innerHTML = '<div style="text-align:center;padding:20px"><div class="spinner"></div></div>';
  
  try {
    const [branchRes, userRes, crmScopeRes] = await Promise.all([
      fetch(API+'/branches'),
      fetch(API+'/users/'+eid),
      fetch(API+'/crm/user-scope/'+eid+'?employee_id='+(currentUser?.employee_id||'superadmin'))
    ]);
    const branches = await branchRes.json();
    const userData = await userRes.json();
    let crmScope = {}; try { crmScope = await crmScopeRes.json(); } catch(e) { crmScope = {}; }
    
    const roleColor = UPC_ROLE_COLORS[userData.role] || '#6B7280';
    const assignedBranches = userData.assigned_branches || [];
    const ownBranch = userData.branch_id || '';
    
    let html = '';
    
    // Employee info
    html += '<div style="background:linear-gradient(135deg,#F9FAFB 0%,#FDF2F4 100%);border-radius:10px;padding:14px;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">';
    html += '<div style="display:flex;align-items:center;gap:10px">';
    html += '<div style="width:36px;height:36px;border-radius:50%;background:'+roleColor+';display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:14px">'+(userData.name||'?').charAt(0)+'</div>';
    html += '<div>';
    html += '<div style="font-weight:700;color:#1E293B;font-size:14px">'+userData.name+' <span style="color:#6B7280;font-weight:400">('+eid+')</span></div>';
    html += '<div style="display:flex;gap:6px;margin-top:2px">';
    html += '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:'+roleColor+';color:#fff;font-weight:600">'+userData.role.toUpperCase()+'</span>';
    if (ownBranch) html += '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#F3F4F6;color:#374151;font-weight:500">Home: '+ownBranch+'</span>';
    html += '</div></div></div>';
    html += '</div>';
    
    // Branch assignment grid
    html += '<div style="font-size:12px;font-weight:600;color:#374151;margin-bottom:8px">Assign Branches (check to grant sales visibility):</div>';
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:6px">';
    
    branches.forEach(b => {
      const bId = (b.branch_id || b.name || '').toUpperCase();
      const isOwn = bId === ownBranch.toUpperCase();
      const isAssigned = assignedBranches.map(x => x.toUpperCase()).includes(bId);
      const checked = isAssigned || isOwn;
      
      html += '<label style="display:flex;align-items:center;gap:6px;padding:8px 10px;border-radius:6px;cursor:pointer;border:1.5px solid '+(checked?'#C04365':'#E5E7EB')+';background:'+(checked?'#FDF2F4':'#fff')+';transition:all 0.15s" onmouseenter="this.style.borderColor=\'#C04365\'" onmouseleave="if(!this.querySelector(\'input\').checked)this.style.borderColor=\'#E5E7EB\'">';
      html += '<input type="checkbox" data-testid="sv-branch-'+bId+'" data-branch="'+bId+'" '+(checked?'checked':'')+' '+(isOwn?'disabled':'')+' style="width:16px;height:16px;accent-color:#C04365;cursor:pointer">';
      html += '<div style="flex:1">';
      html += '<div style="font-size:12px;font-weight:'+(checked?'600':'400')+';color:#1E293B">'+b.name+'</div>';
      if (isOwn) html += '<div style="font-size:9px;color:#C04365;font-weight:500">Home Branch</div>';
      html += '</div></label>';
    });
    html += '</div>';
    
    // pt.408 — live scope preview ("will see: …") that follows the ticks before Save
    html += '<div id="sv-scope-preview" data-testid="sv-scope-preview" style="margin-top:12px;padding:10px 12px;border:1.5px solid #E2E8F0;border-radius:8px;font-size:12px;line-height:1.5;background:#F8FAFC;color:#334155"></div>';

    // Save button
    html += '<div style="margin-top:14px;display:flex;gap:8px">';
    html += '<button data-testid="sv-save-btn" onclick="_svSaveBranches(\''+eid+'\',\''+ownBranch+'\')" style="padding:10px 24px;background:#C04365;color:#fff;border:none;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer">Save Assignments</button>';
    html += '<button data-testid="sv-select-all" onclick="_svSelectAll(true)" style="padding:10px 16px;border:1px solid #22c55e;border-radius:8px;background:#f0fdf4;color:#22c55e;font-size:12px;font-weight:600;cursor:pointer">Select All</button>';
    html += '<button data-testid="sv-clear-all" onclick="_svSelectAll(false)" style="padding:10px 16px;border:1px solid #DC2626;border-radius:8px;background:#FEF2F2;color:#DC2626;font-size:12px;font-weight:600;cursor:pointer">Clear All</button>';
    html += '</div>';

    // pt.142 — CRM Store Access (Customer Master, Occasions & Wishes)
    const crmViewAll = !!(crmScope && crmScope.crm_view_all);
    const crmBranches = ((crmScope && crmScope.crm_branches) || []).map(x => x.toUpperCase());
    const crmAccessOv = ((crmScope && crmScope.crm_access_override) || 'auto');
    const crmAccessEff = ((crmScope && crmScope.crm_access_effective) || 'full');
    const crmStoreHead = !!(crmScope && crmScope.store_head);
    _svCrmAccessSel = crmAccessOv;
    html += '<div style="margin-top:20px;border-top:1px solid #E5E7EB;padding-top:14px">';
    html += '<div style="font-size:12px;font-weight:700;color:#9D174D;margin-bottom:4px"><i class="fas fa-address-book" style="margin-right:5px"></i>Customer Data Access — CRM Customers, Occasions &amp; Scheme Customers</div>';
    html += '<div style="font-size:11px;color:#6B7280;margin-bottom:8px">Controls which store\'s customers (CRM contacts, birthday/anniversary wishes and scheme customers) this person sees in the portal. Customer uploads (CRM import + scheme report) are limited to the uploader list managed on the Scheme Customers page.</div>';
    html += '<label style="display:flex;align-items:center;gap:8px;margin-bottom:10px;cursor:pointer"><input type="checkbox" id="sv-crm-viewall" data-testid="sv-crm-viewall" '+(crmViewAll?'checked':'')+' onchange="_svToggleCrmAll(this.checked)" style="width:16px;height:16px;accent-color:#9D174D"><span style="font-size:12px;font-weight:600;color:#1E293B">See ALL stores in CRM (head office / CRM incharge)</span></label>';
    html += '<div id="sv-crm-branches" style="display:'+(crmViewAll?'none':'grid')+';grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px">';
    branches.forEach(b => {
      const bId = (b.branch_id || b.name || '').toUpperCase();
      const checked = crmBranches.includes(bId);
      html += '<label style="display:flex;align-items:center;gap:6px;padding:8px 10px;border-radius:6px;cursor:pointer;border:1.5px solid '+(checked?'#9D174D':'#E5E7EB')+';background:'+(checked?'#FDF2F8':'#fff')+'">';
      html += '<input type="checkbox" data-testid="sv-crm-branch-'+bId+'" data-crmbranch="'+bId+'" '+(checked?'checked':'')+' style="width:16px;height:16px;accent-color:#9D174D">';
      html += '<span style="font-size:12px;color:#1E293B">'+b.name+'</span></label>';
    });
    html += '</div>';
    // pt.150 — one-tap access level (Full CRM / Wishing-only / Auto by role)
    html += '<div style="margin-top:14px">';
    html += '<div style="font-size:11px;font-weight:700;color:#9D174D;margin-bottom:5px"><i class="fas fa-user-shield" style="margin-right:5px"></i>Access level <span data-testid="sv-crm-access-effective" style="font-weight:500;color:#94A3B8">(now: '+crmAccessEff+')</span></div>';
    html += '<div style="display:inline-flex;background:#F3E8EF;border-radius:8px;padding:3px" data-testid="sv-crm-access">';
    [['auto','Auto (by role)'],['full','Full CRM'],['wishing','Wishing only']].forEach(function(o){
      var active = crmAccessOv === o[0];
      html += '<button type="button" data-testid="sv-crm-access-'+o[0]+'" data-crmaccess="'+o[0]+'" onclick="_svSetCrmAccess(\''+o[0]+'\')" style="padding:6px 13px;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;background:'+(active?'#9D174D':'transparent')+';color:'+(active?'#fff':'#6B7280')+'">'+o[1]+'</button>';
    });
    html += '</div>';
    html += '<div style="font-size:10.5px;color:#94A3B8;margin-top:5px;max-width:520px">Full = Dashboard, Leads, Contact directory &amp; Occasions. Wishing only = birthday/anniversary wishes for their store (no contact directory; lifetime spend hidden). Auto follows their role (directors/CRM heads = Full; managers/executives = Wishing).</div>';
    html += '</div>';
    // pt.395 — store head: view-only + filter-only window into the ticked store's CRM + Scheme customers
    html += '<label data-testid="sv-store-head-label" style="display:flex;align-items:flex-start;gap:8px;margin-top:14px;padding:10px 12px;border-radius:8px;border:1.5px solid '+(crmStoreHead?'#1A1A2E':'#E5E7EB')+';background:'+(crmStoreHead?'#F8FAFC':'#fff')+';cursor:pointer;max-width:620px">';
    html += '<input type="checkbox" id="sv-store-head" data-testid="sv-store-head" '+(crmStoreHead?'checked':'')+' style="width:16px;height:16px;accent-color:#1A1A2E;margin-top:2px">';
    html += '<span style="font-size:12px;color:#1E293B"><b>Store head — view-only, filtered customer access</b><div style="font-size:10.5px;color:#64748b;margin-top:2px">Gets the portal CRM (Contacts + Occasions) and Scheme Customers for the ticked store only. Rows appear only after picking a filter (overdue, due today / in 7 days, birthday, VIP, search …) and exports carry the filtered rows. No upload, import, clear, add, edit or delete — overrides any wider director / zonal scope. Needs exactly the store(s) ticked above (not "See ALL").</div></span></label>';
    html += '<button data-testid="sv-crm-save-btn" onclick="_svSaveCrmScope(\''+eid+'\')" style="margin-top:12px;padding:10px 24px;background:#9D174D;color:#fff;border:none;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer">Save CRM Access</button>';
    html += '</div>';

    container.innerHTML = html;
    // pt.408 — keep the client-side copy in sync (list = /users, detail = /users/{id}) and wire the live scope preview
    const _ui = _upcUsers.findIndex(x => x.employee_id === eid);
    if (_ui >= 0) { _upcUsers[_ui].assigned_branches = assignedBranches; _upcUsers[_ui].can_view_all_branches = !!userData.can_view_all_branches; _upcUsers[_ui].branch_id = ownBranch; _upcUsers[_ui].role = userData.role || _upcUsers[_ui].role; }
    container.querySelectorAll('input[data-branch]').forEach(cb => cb.addEventListener('change', () => _svRenderScopePreview(eid)));
    _svRenderScopePreview(eid);
  } catch(e) {
    container.innerHTML = '<p style="color:#EF4444;padding:16px">Error: '+e.message+'</p>';
  }
}

function _svSelectAll(checked) {
  document.querySelectorAll('#sv-emp-detail input[data-branch]:not(:disabled)').forEach(cb => cb.checked = checked);
  const eid = (document.getElementById('sv-emp-search') || {}).value;
  if (eid) _svRenderScopePreview(String(eid).split(' - ')[0].trim());
}

function _svToggleCrmAll(checked) {
  const g = document.getElementById('sv-crm-branches');
  if (g) g.style.display = checked ? 'none' : 'grid';
}

let _svCrmAccessSel = 'auto';
function _svSetCrmAccess(lvl) {
  _svCrmAccessSel = lvl;
  ['auto', 'full', 'wishing'].forEach(function(l) {
    const btn = document.querySelector('[data-testid="sv-crm-access-' + l + '"]');
    if (btn) { const active = l === lvl; btn.style.background = active ? '#9D174D' : 'transparent'; btn.style.color = active ? '#fff' : '#6B7280'; }
  });
}

async function _svSaveCrmScope(eid) {
  const viewAll = !!(document.getElementById('sv-crm-viewall') || {}).checked;
  const storeHead = !!(document.getElementById('sv-store-head') || {}).checked;
  const cb = [];
  document.querySelectorAll('#sv-emp-detail input[data-crmbranch]').forEach(x => { if (x.checked) cb.push(x.getAttribute('data-crmbranch')); });
  if (storeHead && (viewAll || !cb.length)) return alert('A store head needs exactly their store(s) ticked (and not "See ALL stores").');
  try {
    const res = await fetch(API+'/crm/user-scope', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: (currentUser?.employee_id || 'superadmin'), target_employee_id: eid, crm_view_all: viewAll, crm_branches: cb, crm_access: _svCrmAccessSel, store_head: storeHead })
    });
    const d = await res.json();
    if (res.ok) alert('Customer access saved for ' + eid + ': ' + (viewAll ? 'ALL stores' : (cb.length ? cb.join(', ') : 'none — no CRM / Scheme customer access')) + (d.store_head ? ' · STORE HEAD (view-only, filtered; CRM + Scheme Customers portal modules granted)' : ' · view = ' + (d.crm_access_effective || _svCrmAccessSel)));
    else alert('Error: ' + (d.detail || 'Failed to save'));
  } catch (e) { alert('Error: ' + e.message); }
}

async function _svSaveBranches(eid, ownBranch) {
  const checkboxes = document.querySelectorAll('#sv-emp-detail input[data-branch]');
  const branches = [];
  checkboxes.forEach(cb => {
    if (cb.checked && cb.getAttribute('data-branch') !== ownBranch.toUpperCase()) {
      branches.push(cb.getAttribute('data-branch'));
    }
  });
  
  try {
    const res = await fetch(API+'/users/'+eid, {
      method:'PUT',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({assigned_branches: branches})
    });
    if (res.ok) {
      alert('Branch assignments saved for '+eid+': '+(branches.length ? branches.join(', ') : 'Home branch only'));
      // Update local user data
      const idx = _upcUsers.findIndex(u => u.employee_id === eid);
      if (idx >= 0) _upcUsers[idx].assigned_branches = branches;
      _svRenderScopePreview(eid);
      const chip = document.querySelector('[data-testid="sv-sees-'+eid+'"]');
      if (chip && idx >= 0) chip.textContent = 'sees: ' + _svScopeLabel(_upcUsers[idx], null);
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail || 'Failed to save'));
    }
  } catch(e) { alert('Error: '+e.message); }
}


// ==================== ROLE vs OVERRIDE DIFF TAB ====================
let _diffEmployeeId = '';
let _diffData = null;
let _diffSearch = '';
let _diffStatusFilter = 'all'; // all | inherited | added | removed | none

function _renderDiffTab() {
  let html = '<div class="card" data-testid="diff-card" style="padding:20px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:12px;flex-wrap:wrap;gap:10px">';
  html += '<div>';
  html += '<h3 style="margin:0;color:#1E293B;font-size:16px;font-weight:700">Role vs Override Diff</h3>';
  html += '<p style="color:#6B7280;font-size:12px;margin:2px 0 0">See exactly which permissions an employee inherits from their role, and which are added/removed by overrides.</p>';
  html += '</div>';
  html += '<button data-testid="diff-bulk-audit" onclick="_diffOpenBulkModal()" style="padding:9px 16px;border:1.5px solid #7C3AED;border-radius:8px;background:#7C3AED;color:#fff;font-size:12px;font-weight:700;cursor:pointer;display:inline-flex;align-items:center;gap:6px"><i class="fas fa-users"></i>Bulk Audit by Role</button>';
  html += '</div>';

  // Employee picker
  html += '<div style="margin-bottom:14px;max-width:450px">';
  html += '<label style="font-size:12px;font-weight:600;color:#374151;display:block;margin-bottom:4px">Select Employee</label>';
  html += '<div style="position:relative" class="search-select-wrap">';
  html += '<input type="text" id="diff-emp-search" autocomplete="off" placeholder="Search by name or ID..." onfocus="openSearchSelect(\'diff-emp\')" oninput="filterSearchSelect(\'diff-emp\')" data-testid="diff-emp-search" style="padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:8px;width:100%;font-size:13px;box-sizing:border-box;outline:none">';
  html += '<input type="hidden" id="diff-emp" value="'+_diffEmployeeId+'">';
  html += '<div id="diff-emp-list" class="search-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:250px;overflow-y:auto;background:#fff;border:1.5px solid #D1D5DB;border-radius:8px;z-index:50;margin-top:2px;box-shadow:0 8px 24px rgba(0,0,0,0.12)">';
  html += '<div class="ss-opt" data-value="" onclick="_diffPickEmp(\'\',\'\')" style="padding:10px 12px;cursor:pointer;font-size:13px;color:#9CA3AF;border-bottom:1px solid #F3F4F6">-- Choose an employee --</div>';
  _upcUsers.filter(u => u.role !== 'superadmin').sort((a,b) => a.name.localeCompare(b.name)).forEach(u => {
    const color = UPC_ROLE_COLORS[u.role] || '#6B7280';
    const label = u.employee_id + ' - ' + (u.name||'Unknown') + ' (' + (u.role||'employee').toUpperCase() + ')';
    html += '<div class="ss-opt" data-value="'+u.employee_id+'" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+' '+(u.role||'')+'" onclick="_diffPickEmp(\''+u.employee_id+'\',\''+label.replace(/'/g,"\\'")+'\')" style="padding:10px 12px;cursor:pointer;font-size:13px;border-bottom:1px solid #F3F4F6" onmouseenter="this.style.background=\'#FDF2F4\'" onmouseleave="this.style.background=\'#fff\'">';
    html += '<span style="font-weight:600;color:#1E293B">'+u.employee_id+'</span>';
    html += ' <span style="color:#6B7280">'+u.name+'</span>';
    html += ' <span style="font-size:10px;padding:1px 6px;border-radius:3px;background:'+color+'15;color:'+color+';font-weight:600">'+u.role.toUpperCase()+'</span>';
    html += '</div>';
  });
  html += '</div></div></div>';

  html += '<div id="diff-body" data-testid="diff-body">';
  if (!_diffEmployeeId) {
    html += '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px"><i class="fas fa-balance-scale" style="font-size:32px;display:block;margin-bottom:8px"></i>Select an employee to view their permission diff</div>';
  } else if (!_diffData) {
    html += '<div style="text-align:center;padding:30px"><div class="spinner"></div></div>';
  } else {
    html += _renderDiffBody();
  }
  html += '</div></div>';

  // Hook up search input value after render
  setTimeout(() => {
    const emp = _diffEmployeeId;
    if (emp) {
      const u = _upcUsers.find(x => x.employee_id === emp);
      const lbl = u ? (u.employee_id + ' - ' + u.name + ' (' + (u.role||'').toUpperCase() + ')') : emp;
      const el = document.getElementById('diff-emp-search');
      if (el && !el.value) el.value = lbl;
    }
  }, 0);

  return html;
}

function _diffPickEmp(eid, label) {
  _diffEmployeeId = eid;
  _diffData = null;
  document.getElementById('diff-emp').value = eid;
  document.getElementById('diff-emp-search').value = eid ? label : '';
  document.getElementById('diff-emp-list').style.display = 'none';
  _renderPermCenter(document.getElementById('content'));
  if (eid) _diffLoad(eid);
}

async function _diffLoad(eid) {
  try {
    const res = await fetch(API+'/user-rbac/'+eid);
    _diffData = await res.json();
    _renderPermCenter(document.getElementById('content'));
  } catch (e) {
    const body = document.getElementById('diff-body');
    if (body) body.innerHTML = '<p style="color:#EF4444;padding:16px">Error loading diff: '+e.message+'</p>';
  }
}

function _diffClassify(roleActs, effActs, hasOverrideKey) {
  // Returns: 'inherited' | 'added' | 'removed' | 'none' | 'partial'
  const roleSet = new Set(roleActs || []);
  const effSet = new Set(effActs || []);
  const roleCount = roleSet.size;
  const effCount = effSet.size;
  if (!hasOverrideKey) {
    return roleCount === 0 ? 'none' : 'inherited';
  }
  // Override is explicitly set
  if (effCount === 0 && roleCount > 0) return 'removed';
  if (roleCount === 0 && effCount > 0) return 'added';
  // Compare sets
  const same = roleCount === effCount && [...roleSet].every(a => effSet.has(a));
  if (same) return roleCount === 0 ? 'none' : 'inherited';
  return 'partial';
}

function _diffBadge(status) {
  const map = {
    inherited: {c:'#10B981', bg:'#D1FAE5', icon:'fa-circle', label:'ROLE'},
    added: {c:'#F59E0B', bg:'#FEF3C7', icon:'fa-plus-circle', label:'ADDED'},
    removed: {c:'#EF4444', bg:'#FEE2E2', icon:'fa-minus-circle', label:'REMOVED'},
    partial: {c:'#7C3AED', bg:'#EDE9FE', icon:'fa-adjust', label:'PARTIAL'},
    none: {c:'#9CA3AF', bg:'#F3F4F6', icon:'fa-circle', label:'—'},
  };
  const m = map[status] || map.none;
  return '<span style="display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:12px;background:'+m.bg+';color:'+m.c+';font-size:10px;font-weight:700;letter-spacing:0.3px"><i class="fas '+m.icon+'" style="font-size:8px"></i>'+m.label+'</span>';
}

function _renderDiffBody() {
  const data = _diffData;
  if (!data) return '';
  const overrides = data.override_permissions || {};
  const roleDefaults = data.role_defaults || {};
  const effective = data.effective_permissions || {};
  const roleColor = UPC_ROLE_COLORS[data.role] || '#6B7280';

  // Build full module list (parents + subs)
  const rows = [];
  UPC_MODULES.forEach(mod => {
    rows.push({key: mod.rbac, label: mod.label, isSub: false});
    const subs = UPC_SUB_MODULE_MAP[mod.rbac];
    if (subs) subs.forEach(s => rows.push({key: s.key, label: s.label, parent: mod.label, isSub: true}));
  });

  // Compute status for each
  const enriched = rows.map(r => {
    const roleActs = roleDefaults[r.key] || [];
    const effActs = effective[r.key] || [];
    const hasOverrideKey = !!data.locked || Object.prototype.hasOwnProperty.call(overrides, r.key);
    const status = _diffClassify(roleActs, effActs, hasOverrideKey);
    return {...r, roleActs, effActs, status, hasOverrideKey};
  });

  // Summary counts (skip 'none')
  const inheritedCount = enriched.filter(r => r.status === 'inherited').length;
  const addedCount = enriched.filter(r => r.status === 'added').length;
  const removedCount = enriched.filter(r => r.status === 'removed').length;
  const partialCount = enriched.filter(r => r.status === 'partial').length;

  let html = '';
  // User header card
  html += '<div style="background:linear-gradient(135deg,#F9FAFB 0%,#FDF2F4 100%);border-radius:10px;padding:14px 16px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">';
  html += '<div style="display:flex;align-items:center;gap:10px">';
  html += '<div style="width:36px;height:36px;border-radius:50%;background:'+roleColor+';display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:14px">'+(data.name||'?').charAt(0)+'</div>';
  html += '<div>';
  html += '<div style="font-weight:700;color:#1E293B;font-size:14px">'+data.name+' <span style="color:#6B7280;font-weight:400">('+data.employee_id+')</span></div>';
  html += '<div style="display:flex;gap:6px;margin-top:2px;flex-wrap:wrap">';
  html += '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:'+roleColor+';color:#fff;font-weight:600">'+(data.role||'').toUpperCase()+'</span>';
  html += data.has_override
    ? '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#F59E0B;color:#fff;font-weight:600">HAS OVERRIDES</span>'
    : '<span style="font-size:10px;padding:2px 8px;border-radius:4px;background:#10B981;color:#fff;font-weight:600">ROLE DEFAULTS ONLY</span>';
  if (data.locked) html += '<span data-testid="diff-locked-badge" style="font-size:10px;padding:2px 8px;border-radius:4px;background:#1E293B;color:#fff;font-weight:600"><i class="fas fa-lock" style="margin-right:4px;font-size:9px"></i>LOCKED · TICKED ONLY</span>';
  html += '</div></div></div>';
  html += '<div style="display:flex;gap:12px;flex-wrap:wrap">';
  html += '<div style="text-align:center"><div style="font-size:18px;font-weight:800;color:#10B981">'+inheritedCount+'</div><div style="font-size:10px;color:#6B7280;font-weight:600">FROM ROLE</div></div>';
  html += '<div style="text-align:center"><div style="font-size:18px;font-weight:800;color:#F59E0B">'+addedCount+'</div><div style="font-size:10px;color:#6B7280;font-weight:600">ADDED</div></div>';
  html += '<div style="text-align:center"><div style="font-size:18px;font-weight:800;color:#EF4444">'+removedCount+'</div><div style="font-size:10px;color:#6B7280;font-weight:600">REMOVED</div></div>';
  html += '<div style="text-align:center"><div style="font-size:18px;font-weight:800;color:#7C3AED">'+partialCount+'</div><div style="font-size:10px;color:#6B7280;font-weight:600">PARTIAL</div></div>';
  html += '</div></div>';

  // Search + status filter
  html += '<div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;align-items:center">';
  html += '<input data-testid="diff-search" type="text" placeholder="Search module..." value="'+_diffSearch.replace(/"/g,'&quot;')+'" oninput="_diffSearch=this.value;_diffRefreshBody()" style="flex:1;min-width:200px;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;outline:none">';
  ['all','inherited','added','removed','partial'].forEach(f => {
    const active = _diffStatusFilter === f;
    const color = {all:'#6B7280',inherited:'#10B981',added:'#F59E0B',removed:'#EF4444',partial:'#7C3AED'}[f];
    html += '<button data-testid="diff-filter-'+f+'" onclick="_diffStatusFilter=\''+f+'\';_diffRefreshBody()" style="padding:7px 14px;border:1.5px solid '+color+';border-radius:6px;background:'+(active?color:'#fff')+';color:'+(active?'#fff':color)+';font-size:11px;font-weight:600;cursor:pointer;text-transform:capitalize">'+f+'</button>';
  });
  html += '<span style="width:1px;height:22px;background:#E5E7EB;margin:0 4px"></span>';
  html += '<button data-testid="diff-export-csv" onclick="_diffExportCsv()" style="padding:7px 14px;border:1.5px solid #059669;border-radius:6px;background:#fff;color:#059669;font-size:11px;font-weight:600;cursor:pointer"><i class="fas fa-file-csv" style="margin-right:4px"></i>CSV</button>';
  html += '<button data-testid="diff-export-pdf" onclick="_diffExportPdf()" style="padding:7px 14px;border:1.5px solid #C04365;border-radius:6px;background:#fff;color:#C04365;font-size:11px;font-weight:600;cursor:pointer"><i class="fas fa-file-pdf" style="margin-right:4px"></i>PDF</button>';
  html += '</div>';

  // Apply filters
  const q = _diffSearch.trim().toLowerCase();
  const filtered = enriched.filter(r => {
    if (_diffStatusFilter !== 'all' && r.status !== _diffStatusFilter) return false;
    if (q) {
      const hay = (r.label + ' ' + (r.parent || '')).toLowerCase();
      if (hay.indexOf(q) === -1) return false;
    }
    return true;
  });

  // Table
  html += '<div style="overflow-x:auto"><table data-testid="diff-table" style="width:100%;font-size:12px;border-collapse:separate;border-spacing:0">';
  html += '<thead><tr>';
  html += '<th style="text-align:left;padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:220px">Module</th>';
  html += '<th style="text-align:center;padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:100px">Status</th>';
  html += '<th style="text-align:left;padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:180px">Role Grants</th>';
  html += '<th style="text-align:left;padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;min-width:180px">Effective</th>';
  html += '</tr></thead><tbody>';

  if (!filtered.length) {
    html += '<tr><td colspan="4" style="padding:30px;text-align:center;color:#9CA3AF;font-size:12px">No modules match your filter.</td></tr>';
  }

  filtered.forEach((r, i) => {
    const bg = i % 2 === 0 ? '#fff' : '#FAFBFC';
    html += '<tr style="background:'+bg+'">';
    if (r.isSub) {
      html += '<td style="padding:8px 10px 8px 30px;border-bottom:1px solid #F0F0F0;color:#6B7280;font-size:12px"><i class="fas fa-level-up-alt fa-rotate-90" style="font-size:9px;color:#D1D5DB;margin-right:4px"></i>'+r.label+' <span style="color:#9CA3AF;font-size:10px">('+r.parent+')</span></td>';
    } else {
      html += '<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;font-weight:600;color:#C04365">'+r.label+'</td>';
    }
    html += '<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;text-align:center">'+_diffBadge(r.status)+'</td>';
    html += '<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;color:#6B7280">'+(r.roleActs.length ? r.roleActs.join(', ') : '<span style="color:#D1D5DB">—</span>')+'</td>';
    html += '<td style="padding:8px 10px;border-bottom:1px solid #F0F0F0;color:#1E293B;font-weight:500">'+(r.effActs.length ? r.effActs.join(', ') : '<span style="color:#D1D5DB">—</span>')+'</td>';
    html += '</tr>';
  });

  html += '</tbody></table></div>';
  html += '<div style="margin-top:10px;font-size:11px;color:#6B7280">Showing '+filtered.length+' of '+enriched.length+' modules.</div>';
  return html;
}

function _diffRefreshBody() {
  const body = document.getElementById('diff-body');
  if (body) body.innerHTML = _renderDiffBody();
}

function _diffBuildRows() {
  // Returns the same enriched rows used by _renderDiffBody (unfiltered)
  const data = _diffData;
  if (!data) return [];
  const overrides = data.override_permissions || {};
  const roleDefaults = data.role_defaults || {};
  const effective = data.effective_permissions || {};
  const rows = [];
  UPC_MODULES.forEach(mod => {
    rows.push({key: mod.rbac, label: mod.label, parent: '', isSub: false});
    const subs = UPC_SUB_MODULE_MAP[mod.rbac];
    if (subs) subs.forEach(s => rows.push({key: s.key, label: s.label, parent: mod.label, isSub: true}));
  });
  return rows.map(r => {
    const roleActs = roleDefaults[r.key] || [];
    const effActs = effective[r.key] || [];
    const hasOverrideKey = !!data.locked || Object.prototype.hasOwnProperty.call(overrides, r.key);
    const status = _diffClassify(roleActs, effActs, hasOverrideKey);
    return {...r, roleActs, effActs, status};
  });
}

function _diffExportCsv() {
  if (!_diffData) { alert('Select an employee first'); return; }
  const rows = _diffBuildRows();
  const q = _diffSearch.trim().toLowerCase();
  const filtered = rows.filter(r => {
    if (_diffStatusFilter !== 'all' && r.status !== _diffStatusFilter) return false;
    if (q) return (r.label + ' ' + (r.parent || '')).toLowerCase().indexOf(q) !== -1;
    return true;
  });
  const statusLabel = {inherited:'Inherited from Role',added:'Added by Override',removed:'Removed by Override',partial:'Partial Override',none:'None'};
  const header = ['Module', 'Parent', 'Is Sub-Module', 'Status', 'Role Grants', 'Effective Permissions'];
  const body = filtered.map(r => [
    r.label,
    r.parent || '',
    r.isSub ? 'Yes' : 'No',
    statusLabel[r.status] || r.status,
    r.roleActs.join('; '),
    r.effActs.join('; '),
  ]);
  const all = [header, ...body];
  const csv = '\ufeff' + all.map(row => row.map(c => `"${String(c).replace(/"/g,'""')}"`).join(',')).join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const eid = _diffData.employee_id || 'employee';
  a.href = url; a.download = `permission_diff_${eid}.csv`; a.click();
  URL.revokeObjectURL(url);
}

function _diffExportPdf() {
  if (!_diffData) { alert('Select an employee first'); return; }
  const rows = _diffBuildRows();
  const q = _diffSearch.trim().toLowerCase();
  const filtered = rows.filter(r => {
    if (_diffStatusFilter !== 'all' && r.status !== _diffStatusFilter) return false;
    if (q) return (r.label + ' ' + (r.parent || '')).toLowerCase().indexOf(q) !== -1;
    return true;
  });
  const d = _diffData;
  const statusColors = {inherited:'#10B981',added:'#F59E0B',removed:'#EF4444',partial:'#7C3AED',none:'#9CA3AF'};
  const statusLabel = {inherited:'FROM ROLE',added:'ADDED',removed:'REMOVED',partial:'PARTIAL',none:'—'};
  const counts = {inherited:0,added:0,removed:0,partial:0};
  rows.forEach(r => { if (counts[r.status] !== undefined) counts[r.status]++; });
  const esc = (s) => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  const now = new Date().toLocaleString('en-GB', {timeZone:'Asia/Dubai'});

  let html = '<!doctype html><html><head><meta charset="utf-8"><title>Permission Diff - '+esc(d.name)+'</title>';
  html += '<style>body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;padding:24px;color:#1E293B}';
  html += 'h1{color:#C04365;margin:0 0 6px;font-size:22px}';
  html += 'h2{color:#1E293B;margin:16px 0 8px;font-size:14px;font-weight:700}';
  html += '.meta{color:#6B7280;font-size:11px;margin-bottom:14px}';
  html += '.summary{display:flex;gap:14px;margin:10px 0 18px;flex-wrap:wrap}';
  html += '.stat{padding:8px 14px;border-radius:6px;background:#F9FAFB;border-left:3px solid}';
  html += '.stat .n{font-size:16px;font-weight:800} .stat .l{font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:0.3px}';
  html += 'table{width:100%;border-collapse:collapse;font-size:10.5px}';
  html += 'th{background:#F9FAFB;text-align:left;padding:6px 8px;border-bottom:2px solid #E5E7EB;font-size:10px;text-transform:uppercase;letter-spacing:0.3px;color:#374151}';
  html += 'td{padding:5px 8px;border-bottom:1px solid #F0F0F0;vertical-align:top}';
  html += '.sub{padding-left:18px;color:#6B7280} .sub i{color:#D1D5DB;margin-right:4px}';
  html += '.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:9px;font-weight:700;color:#fff;letter-spacing:0.3px}';
  html += '.muted{color:#D1D5DB}';
  html += '@media print{.no-print{display:none}}';
  html += '</style></head><body>';
  html += '<button class="no-print" onclick="window.print()" style="float:right;padding:8px 16px;background:#C04365;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer">Print / Save as PDF</button>';
  html += '<h1>Permission Audit — '+esc(d.name)+'</h1>';
  html += '<div class="meta">Employee ID: <b>'+esc(d.employee_id)+'</b> &nbsp;•&nbsp; Role: <b>'+esc((d.role||'').toUpperCase())+'</b> &nbsp;•&nbsp; Designation: '+esc(d.designation||'—')+' &nbsp;•&nbsp; Generated: '+esc(now)+' UAE';
  html += ' &nbsp;•&nbsp; Status: '+(d.has_override ? '<b style="color:#F59E0B">HAS OVERRIDES</b>' : '<b style="color:#10B981">ROLE DEFAULTS ONLY</b>')+'</div>';
  html += '<div class="summary">';
  html += '<div class="stat" style="border-color:#10B981"><div class="n" style="color:#10B981">'+counts.inherited+'</div><div class="l">From Role</div></div>';
  html += '<div class="stat" style="border-color:#F59E0B"><div class="n" style="color:#F59E0B">'+counts.added+'</div><div class="l">Added</div></div>';
  html += '<div class="stat" style="border-color:#EF4444"><div class="n" style="color:#EF4444">'+counts.removed+'</div><div class="l">Removed</div></div>';
  html += '<div class="stat" style="border-color:#7C3AED"><div class="n" style="color:#7C3AED">'+counts.partial+'</div><div class="l">Partial</div></div>';
  html += '</div>';
  const filterTag = _diffStatusFilter !== 'all' || q ? ' <span style="font-size:11px;color:#6B7280">(filtered: '+(_diffStatusFilter!=='all'?_diffStatusFilter:'')+(q?' • search: "'+esc(q)+'"':'')+')</span>' : '';
  html += '<h2>Module Breakdown'+filterTag+'</h2>';
  html += '<table><thead><tr><th style="min-width:180px">Module</th><th>Status</th><th>Role Grants</th><th>Effective Permissions</th></tr></thead><tbody>';
  filtered.forEach(r => {
    const color = statusColors[r.status] || '#9CA3AF';
    html += '<tr>';
    html += '<td' + (r.isSub ? ' class="sub"' : ' style="font-weight:600;color:#C04365"') + '>';
    if (r.isSub) html += '<i>↳</i>'+esc(r.label)+' <span style="color:#9CA3AF;font-size:9px">('+esc(r.parent)+')</span>';
    else html += esc(r.label);
    html += '</td>';
    html += '<td><span class="badge" style="background:'+color+'">'+statusLabel[r.status]+'</span></td>';
    html += '<td>'+(r.roleActs.length ? esc(r.roleActs.join(', ')) : '<span class="muted">—</span>')+'</td>';
    html += '<td style="font-weight:500">'+(r.effActs.length ? esc(r.effActs.join(', ')) : '<span class="muted">—</span>')+'</td>';
    html += '</tr>';
  });
  html += '</tbody></table>';
  html += '<div style="margin-top:10px;font-size:10px;color:#9CA3AF">Showing '+filtered.length+' of '+rows.length+' modules. Nishka One — Permission Audit</div>';
  html += '<script>setTimeout(function(){window.print();},400)<\/script>';
  html += '</body></html>';

  const w = window.open('', '_blank', 'width=900,height=700');
  if (!w) { alert('Please allow pop-ups to export the PDF.'); return; }
  w.document.open(); w.document.write(html); w.document.close();
}

// -------- Bulk Audit --------
function _diffOpenBulkModal() {
  const countsByRole = {};
  _upcUsers.forEach(u => {
    if (u.role === 'superadmin') return;
    const r = (u.role || 'employee').toLowerCase();
    countsByRole[r] = (countsByRole[r] || 0) + 1;
  });

  let html = '<div id="bulk-modal-overlay" data-testid="bulk-modal" onclick="if(event.target===this)_diffCloseBulkModal()" style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:10000;display:flex;align-items:center;justify-content:center;padding:20px">';
  html += '<div style="background:#fff;border-radius:12px;width:100%;max-width:540px;max-height:90vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.3)">';
  html += '<div style="padding:20px 24px;border-bottom:1px solid #F0F0F0;display:flex;justify-content:space-between;align-items:center">';
  html += '<div><h3 style="margin:0;font-size:18px;color:#1E293B;font-weight:700"><i class="fas fa-users" style="color:#7C3AED;margin-right:8px"></i>Bulk Audit by Role</h3>';
  html += '<p style="margin:4px 0 0;font-size:12px;color:#6B7280">Export a consolidated PDF audit of every employee in the selected role(s).</p></div>';
  html += '<button onclick="_diffCloseBulkModal()" style="background:none;border:none;font-size:20px;color:#9CA3AF;cursor:pointer"><i class="fas fa-times"></i></button>';
  html += '</div>';
  html += '<div style="padding:20px 24px">';
  html += '<label style="font-size:12px;font-weight:600;color:#374151;display:block;margin-bottom:8px">Select Roles</label>';
  html += '<div style="display:flex;flex-direction:column;gap:6px;max-height:320px;overflow-y:auto;border:1px solid #E5E7EB;border-radius:8px;padding:10px">';
  UPC_ROLES.forEach(r => {
    const count = countsByRole[r] || 0;
    const color = UPC_ROLE_COLORS[r] || '#6B7280';
    const disabled = count === 0;
    html += '<label data-testid="bulk-role-'+r+'" style="display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:6px;cursor:'+(disabled?'not-allowed':'pointer')+';background:'+(disabled?'#F9FAFB':'#fff')+';opacity:'+(disabled?'0.5':'1');
    html += ';transition:background 0.15s" onmouseenter="if(!'+disabled+')this.style.background=\'#FDF2F4\'" onmouseleave="this.style.background='+(disabled?'\'#F9FAFB\'':'\'#fff\'')+'">';
    html += '<input type="checkbox" class="bulk-role-cbx" value="'+r+'" '+(disabled?'disabled':'')+' style="width:16px;height:16px;accent-color:'+color+'">';
    html += '<span style="font-size:11px;padding:2px 8px;border-radius:4px;background:'+color+';color:#fff;font-weight:700;letter-spacing:0.3px;min-width:70px;text-align:center">'+r.toUpperCase()+'</span>';
    html += '<span style="color:#6B7280;font-size:12px">'+count+' employee'+(count===1?'':'s')+'</span>';
    html += '</label>';
  });
  html += '</div>';
  html += '<div style="margin-top:14px;padding:10px;background:#F9FAFB;border-radius:6px;font-size:11px;color:#6B7280"><i class="fas fa-info-circle" style="color:#3B82F6;margin-right:4px"></i>The PDF will contain a cover page with summary stats and one page per employee showing their full diff.</div>';
  html += '</div>';
  html += '<div id="bulk-progress" style="display:none;padding:0 24px 12px"><div style="background:#E5E7EB;height:6px;border-radius:3px;overflow:hidden"><div id="bulk-progress-bar" style="height:100%;background:#7C3AED;width:0%;transition:width 0.2s"></div></div><div id="bulk-progress-text" style="font-size:11px;color:#6B7280;margin-top:4px;text-align:center">Loading...</div></div>';
  html += '<div style="padding:14px 24px;border-top:1px solid #F0F0F0;display:flex;justify-content:flex-end;gap:8px">';
  html += '<button onclick="_diffCloseBulkModal()" style="padding:9px 16px;border:1px solid #D1D5DB;border-radius:6px;background:#fff;color:#374151;font-size:12px;font-weight:600;cursor:pointer">Cancel</button>';
  html += '<button id="bulk-go-btn" data-testid="bulk-go" onclick="_diffRunBulkExport()" style="padding:9px 18px;border:none;border-radius:6px;background:#7C3AED;color:#fff;font-size:12px;font-weight:700;cursor:pointer"><i class="fas fa-file-pdf" style="margin-right:4px"></i>Generate PDF</button>';
  html += '</div></div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

function _diffCloseBulkModal() {
  const m = document.getElementById('bulk-modal-overlay');
  if (m) m.remove();
}

async function _diffRunBulkExport() {
  const cbxes = document.querySelectorAll('.bulk-role-cbx:checked');
  const roles = Array.from(cbxes).map(c => c.value);
  if (!roles.length) { alert('Please select at least one role.'); return; }

  const targetUsers = _upcUsers.filter(u => roles.includes((u.role || 'employee').toLowerCase())).sort((a,b) => a.name.localeCompare(b.name));
  if (!targetUsers.length) { alert('No employees found for the selected role(s).'); return; }

  document.getElementById('bulk-progress').style.display = 'block';
  document.getElementById('bulk-go-btn').disabled = true;
  document.getElementById('bulk-go-btn').style.opacity = '0.6';
  const bar = document.getElementById('bulk-progress-bar');
  const txt = document.getElementById('bulk-progress-text');

  // Fetch each user's diff
  const dataList = [];
  for (let i = 0; i < targetUsers.length; i++) {
    const u = targetUsers[i];
    txt.textContent = `Loading ${i+1} of ${targetUsers.length} — ${u.name}`;
    bar.style.width = Math.round((i / targetUsers.length) * 100) + '%';
    try {
      const res = await fetch(API+'/user-rbac/'+u.employee_id);
      const d = await res.json();
      dataList.push(d);
    } catch (e) { console.error('bulk fetch fail', u.employee_id, e); }
  }
  bar.style.width = '100%';
  txt.textContent = 'Building PDF...';

  const html = _diffBuildBulkHtml(dataList, roles);
  const w = window.open('', '_blank', 'width=960,height=720');
  if (!w) { alert('Please allow pop-ups to export the PDF.'); _diffCloseBulkModal(); return; }
  w.document.open(); w.document.write(html); w.document.close();
  _diffCloseBulkModal();
}

function _diffBuildBulkHtml(dataList, roles) {
  const statusColors = {inherited:'#10B981',added:'#F59E0B',removed:'#EF4444',partial:'#7C3AED',none:'#9CA3AF'};
  const statusLabel = {inherited:'FROM ROLE',added:'ADDED',removed:'REMOVED',partial:'PARTIAL',none:'—'};
  const esc = (s) => String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  const now = new Date().toLocaleString('en-GB', {timeZone:'Asia/Dubai'});

  // Aggregate totals
  let agg = {inherited:0, added:0, removed:0, partial:0, withOverrides:0};
  const perUser = dataList.map(d => {
    const overrides = d.override_permissions || {};
    const roleDefaults = d.role_defaults || {};
    const effective = d.effective_permissions || {};
    const rows = [];
    UPC_MODULES.forEach(mod => {
      rows.push({key: mod.rbac, label: mod.label, parent: '', isSub: false});
      const subs = UPC_SUB_MODULE_MAP[mod.rbac];
      if (subs) subs.forEach(s => rows.push({key: s.key, label: s.label, parent: mod.label, isSub: true}));
    });
    const enriched = rows.map(r => {
      const roleActs = roleDefaults[r.key] || [];
      const effActs = effective[r.key] || [];
      const hasOverrideKey = Object.prototype.hasOwnProperty.call(overrides, r.key);
      const status = _diffClassify(roleActs, effActs, hasOverrideKey);
      return {...r, roleActs, effActs, status};
    });
    const counts = {inherited:0,added:0,removed:0,partial:0};
    enriched.forEach(r => { if (counts[r.status] !== undefined) counts[r.status]++; });
    agg.inherited += counts.inherited; agg.added += counts.added; agg.removed += counts.removed; agg.partial += counts.partial;
    if (d.has_override) agg.withOverrides++;
    return {data: d, enriched, counts};
  });

  let html = '<!doctype html><html><head><meta charset="utf-8"><title>Bulk Permission Audit — '+esc(roles.map(r=>r.toUpperCase()).join(', '))+'</title>';
  html += '<style>body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;padding:24px;color:#1E293B}';
  html += 'h1{color:#C04365;margin:0 0 6px;font-size:24px}';
  html += 'h2{color:#1E293B;margin:20px 0 8px;font-size:15px;font-weight:700;padding-bottom:6px;border-bottom:2px solid #F0F0F0}';
  html += '.meta{color:#6B7280;font-size:11px;margin-bottom:14px}';
  html += '.cover{border:2px solid #C04365;border-radius:12px;padding:20px 24px;background:linear-gradient(135deg,#FDF2F4 0%,#FFFFFF 100%);margin-bottom:24px}';
  html += '.summary{display:flex;gap:12px;flex-wrap:wrap;margin-top:12px}';
  html += '.stat{padding:10px 16px;border-radius:6px;background:#fff;border-left:3px solid;min-width:80px}';
  html += '.stat .n{font-size:18px;font-weight:800} .stat .l{font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:0.3px}';
  html += '.emp-hdr{display:flex;justify-content:space-between;align-items:center;margin-top:14px;padding:10px 14px;background:#F9FAFB;border-radius:8px;page-break-inside:avoid;flex-wrap:wrap;gap:10px}';
  html += '.role-tag{display:inline-block;padding:2px 8px;border-radius:4px;color:#fff;font-size:9px;font-weight:700;letter-spacing:0.3px;margin-right:4px}';
  html += 'table{width:100%;border-collapse:collapse;font-size:10px;margin:6px 0 12px}';
  html += 'th{background:#F9FAFB;text-align:left;padding:5px 7px;border-bottom:2px solid #E5E7EB;font-size:9px;text-transform:uppercase;color:#374151}';
  html += 'td{padding:4px 7px;border-bottom:1px solid #F0F0F0;vertical-align:top}';
  html += '.sub{padding-left:16px;color:#6B7280}';
  html += '.badge{display:inline-block;padding:1px 6px;border-radius:8px;font-size:8.5px;font-weight:700;color:#fff}';
  html += '.muted{color:#D1D5DB}';
  html += '.emp-sec{page-break-inside:avoid;margin-bottom:6px}';
  html += '.emp-sec:not(:first-of-type){page-break-before:auto}';
  html += '.mini-summary{display:flex;gap:10px;font-size:10px}';
  html += '.mini-summary span{padding:1px 7px;border-radius:10px;font-weight:700}';
  html += '@media print{.no-print{display:none}body{padding:12px}h2{page-break-after:avoid}}';
  html += '</style></head><body>';
  html += '<button class="no-print" onclick="window.print()" style="float:right;padding:8px 16px;background:#C04365;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer">Print / Save as PDF</button>';

  // Cover page
  html += '<div class="cover">';
  html += '<h1>Bulk Permission Audit</h1>';
  html += '<div class="meta">Roles: <b>'+esc(roles.map(r => r.toUpperCase()).join(', '))+'</b> &nbsp;•&nbsp; Employees: <b>'+dataList.length+'</b> &nbsp;•&nbsp; Generated: '+esc(now)+' UAE</div>';
  html += '<div class="summary">';
  html += '<div class="stat" style="border-color:#10B981"><div class="n" style="color:#10B981">'+agg.inherited+'</div><div class="l">From Role</div></div>';
  html += '<div class="stat" style="border-color:#F59E0B"><div class="n" style="color:#F59E0B">'+agg.added+'</div><div class="l">Added</div></div>';
  html += '<div class="stat" style="border-color:#EF4444"><div class="n" style="color:#EF4444">'+agg.removed+'</div><div class="l">Removed</div></div>';
  html += '<div class="stat" style="border-color:#7C3AED"><div class="n" style="color:#7C3AED">'+agg.partial+'</div><div class="l">Partial</div></div>';
  html += '<div class="stat" style="border-color:#3B82F6"><div class="n" style="color:#3B82F6">'+agg.withOverrides+'</div><div class="l">With Overrides</div></div>';
  html += '</div></div>';

  // Employee-at-a-glance summary table
  html += '<h2>Summary — All Employees</h2>';
  html += '<table><thead><tr><th>Employee</th><th>Role</th><th>Overrides?</th><th style="text-align:right">From Role</th><th style="text-align:right">Added</th><th style="text-align:right">Removed</th><th style="text-align:right">Partial</th></tr></thead><tbody>';
  perUser.forEach(u => {
    const color = UPC_ROLE_COLORS[u.data.role] || '#6B7280';
    html += '<tr>';
    html += '<td><b>'+esc(u.data.name)+'</b> <span style="color:#9CA3AF">('+esc(u.data.employee_id)+')</span></td>';
    html += '<td><span class="role-tag" style="background:'+color+'">'+esc((u.data.role||'').toUpperCase())+'</span></td>';
    html += '<td>'+(u.data.has_override ? '<span style="color:#F59E0B;font-weight:700">YES</span>' : '<span style="color:#10B981;font-weight:700">No</span>')+'</td>';
    html += '<td style="text-align:right;color:#10B981;font-weight:700">'+u.counts.inherited+'</td>';
    html += '<td style="text-align:right;color:#F59E0B;font-weight:700">'+u.counts.added+'</td>';
    html += '<td style="text-align:right;color:#EF4444;font-weight:700">'+u.counts.removed+'</td>';
    html += '<td style="text-align:right;color:#7C3AED;font-weight:700">'+u.counts.partial+'</td>';
    html += '</tr>';
  });
  html += '</tbody></table>';

  // Per-employee detail sections (only show non-"none" rows to keep PDF compact)
  html += '<h2>Per-Employee Breakdown</h2>';
  perUser.forEach(u => {
    const d = u.data;
    const color = UPC_ROLE_COLORS[d.role] || '#6B7280';
    const interesting = u.enriched.filter(r => r.status !== 'none');
    html += '<div class="emp-sec">';
    html += '<div class="emp-hdr">';
    html += '<div><b style="font-size:13px">'+esc(d.name)+'</b> <span style="color:#6B7280;font-size:11px">('+esc(d.employee_id)+')</span>';
    html += ' <span class="role-tag" style="background:'+color+';margin-left:6px">'+esc((d.role||'').toUpperCase())+'</span>';
    html += d.has_override ? ' <span class="role-tag" style="background:#F59E0B">HAS OVERRIDES</span>' : ' <span class="role-tag" style="background:#10B981">ROLE DEFAULTS</span>';
    html += '</div>';
    html += '<div class="mini-summary">';
    html += '<span style="background:#D1FAE5;color:#065F46">'+u.counts.inherited+' ROLE</span>';
    if (u.counts.added) html += '<span style="background:#FEF3C7;color:#92400E">+'+u.counts.added+' ADDED</span>';
    if (u.counts.removed) html += '<span style="background:#FEE2E2;color:#991B1B">-'+u.counts.removed+' REMOVED</span>';
    if (u.counts.partial) html += '<span style="background:#EDE9FE;color:#5B21B6">'+u.counts.partial+' PARTIAL</span>';
    html += '</div></div>';

    if (interesting.length === 0) {
      html += '<div style="padding:8px 14px;color:#9CA3AF;font-size:11px;font-style:italic">No permissions granted at role or override level.</div>';
    } else {
      html += '<table><thead><tr><th style="width:35%">Module</th><th style="width:14%">Status</th><th style="width:25%">Role Grants</th><th style="width:26%">Effective</th></tr></thead><tbody>';
      interesting.forEach(r => {
        const c = statusColors[r.status] || '#9CA3AF';
        html += '<tr>';
        if (r.isSub) html += '<td class="sub">↳ '+esc(r.label)+' <span style="color:#9CA3AF;font-size:9px">('+esc(r.parent)+')</span></td>';
        else html += '<td style="font-weight:600;color:#C04365">'+esc(r.label)+'</td>';
        html += '<td><span class="badge" style="background:'+c+'">'+statusLabel[r.status]+'</span></td>';
        html += '<td>'+(r.roleActs.length ? esc(r.roleActs.join(', ')) : '<span class="muted">—</span>')+'</td>';
        html += '<td style="font-weight:500">'+(r.effActs.length ? esc(r.effActs.join(', ')) : '<span class="muted">—</span>')+'</td>';
        html += '</tr>';
      });
      html += '</tbody></table>';
    }
    html += '</div>';
  });

  html += '<div style="margin-top:14px;font-size:10px;color:#9CA3AF;text-align:center">Nishka One — Bulk Permission Audit • Generated '+esc(now)+' UAE</div>';
  html += '<script>setTimeout(function(){window.print();},600)<\/script>';
  html += '</body></html>';
  return html;
}



// ==================== AUDIT LOG TAB ====================
let _auditData = null;
let _auditFilters = {target_type:'',target_id:'',action_type:''};
let _auditPage = 0;
const AUDIT_PAGE_SIZE = 30;

// ==================== MODULE AUDIT TAB (pt.402) ====================
let _upcModuleAuditStore = '';
async function _upcLoadModuleAudit(refresh) {
  const box = document.getElementById('upc-module-audit');
  if (!box) return;
  if (refresh) box.innerHTML = '<div data-testid="module-audit-loading" style="color:#6B7280;font-size:13px"><i class="fas fa-spinner fa-spin" style="margin-right:6px"></i>Recomputing who can see which module (same rules as the app)…</div>';
  try {
    const res = await fetch(API+'/rbac/module-audit' + (refresh ? '?refresh=true' : ''));
    if (!res.ok) throw new Error('HTTP ' + res.status);
    window._upcModuleAudit = await res.json();
    _upcRenderModuleAudit();
  } catch (e) { box.innerHTML = '<div style="color:#DC2626">Could not load the module audit: ' + e.message + '</div>'; }
}

function _upcRenderModuleAudit() {
  const box = document.getElementById('upc-module-audit');
  const d = window._upcModuleAudit;
  if (!box || !d) return;
  const esc = (v) => String(v ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
  const mods = d.modules || [];
  const stores = d.stores || [];
  const q = _upcModuleAuditStore ? ('?branch=' + encodeURIComponent(_upcModuleAuditStore)) : '';
  let h = '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:14px">';
  h += '<div><div style="font-size:15px;font-weight:700;color:#1E1B2E"><i class="fas fa-clipboard-check" style="color:#C04365;margin-right:6px"></i>Module Audit — who can see which module</div>';
  h += '<div style="font-size:12px;color:#6B7280;margin-top:2px">Computed exactly as the app decides (role defaults → Permission Center → built-in rules → per-user override / lock). Generated '+fmtDateTime(d.generated_at)+'.</div></div>';
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
  h += '<button data-testid="module-audit-refresh" onclick="_upcLoadModuleAudit(true)" style="padding:8px 14px;border:1px solid #D1D5DB;border-radius:8px;background:#fff;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-sync" style="margin-right:6px"></i>Recompute</button>';
  h += '<button data-testid="module-audit-excel" onclick="window.open(API+\'/rbac/module-audit.xlsx'+q+'\',\'_blank\')" style="padding:8px 14px;border:none;border-radius:8px;background:#166534;color:#fff;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-file-excel" style="margin-right:6px"></i>Download Excel</button>';
  h += '<button data-testid="module-audit-print" onclick="window.open(API+\'/rbac/module-audit/print'+q+'\',\'_blank\')" style="padding:8px 14px;border:none;border-radius:8px;background:#C04365;color:#fff;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-print" style="margin-right:6px"></i>One-page summary (print / PDF)</button>';
  h += '</div></div>';
  h += '<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px">';
  h += '<div style="background:#EFF6FF;padding:10px 18px;border-radius:10px;text-align:center"><div data-testid="module-audit-total" style="font-size:22px;font-weight:700;color:#1E40AF">'+d.totals.employees+'</div><div style="font-size:11px;color:#1E40AF">Employees</div></div>';
  h += '<div style="background:#F1F5F9;padding:10px 18px;border-radius:10px;text-align:center"><div data-testid="module-audit-locked" style="font-size:22px;font-weight:700;color:#1E293B">'+d.totals.locked+'</div><div style="font-size:11px;color:#1E293B">Locked</div></div>';
  h += '<div style="background:#FFFBEB;padding:10px 18px;border-radius:10px;text-align:center"><div data-testid="module-audit-custom" style="font-size:22px;font-weight:700;color:#92400E">'+d.totals.custom+'</div><div style="font-size:11px;color:#92400E">Custom overrides</div></div>';
  h += '</div>';
  h += '<div style="font-weight:700;color:#374151;font-size:13px;margin-bottom:6px">Per store — how many employees can open each module <span style="font-weight:400;color:#9CA3AF">(click a store for its employees)</span></div>';
  h += '<div style="overflow-x:auto;margin-bottom:18px"><table data-testid="module-audit-summary" style="border-collapse:separate;border-spacing:0;font-size:11px;min-width:100%">';
  h += '<thead><tr><th style="position:sticky;left:0;background:#F9FAFB;text-align:left;padding:6px 8px;border-bottom:2px solid #E5E7EB;min-width:120px">Store</th><th style="padding:6px;background:#F9FAFB;border-bottom:2px solid #E5E7EB">Staff</th>';
  mods.forEach(m => { h += '<th title="'+esc(m.category)+'" style="padding:6px 3px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;writing-mode:vertical-rl;transform:rotate(180deg);height:150px;font-weight:600;color:#374151;white-space:nowrap;line-height:1.1">'+esc(m.label)+'</th>'; });
  h += '</tr></thead><tbody>';
  stores.forEach(st => {
    const sel = _upcModuleAuditStore === st.store;
    h += '<tr data-testid="module-audit-store-'+esc(st.store).replace(/\s+/g,'_')+'" onclick="_upcModuleAuditStore=(_upcModuleAuditStore===\''+esc(st.store)+'\'?\'\':\''+esc(st.store)+'\');_upcRenderModuleAudit()" style="cursor:pointer;background:'+(sel?'#FDF2F5':'#fff')+'">';
    h += '<td style="position:sticky;left:0;background:'+(sel?'#FDF2F5':'#fff')+';padding:6px 8px;border-bottom:1px solid #F0F0F0;font-weight:700;color:#C04365">'+esc(st.store)+'</td><td style="text-align:center;padding:6px;border-bottom:1px solid #F0F0F0">'+st.employees+'</td>';
    mods.forEach(m => { const n = st.counts[m.key] || 0; h += '<td style="text-align:center;padding:6px 3px;border-bottom:1px solid #F0F0F0;color:'+(n?'#111827':'#D1D5DB')+';font-weight:'+(n?'700':'400')+'">'+(n || '·')+'</td>'; });
    h += '</tr>';
  });
  h += '</tbody></table></div>';
  if (_upcModuleAuditStore) {
    const rows = (d.rows || []).filter(r => r.store === _upcModuleAuditStore);
    h += '<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px"><span style="font-weight:700;color:#374151;font-size:13px">'+esc(_upcModuleAuditStore)+' — who sees what ('+rows.length+')</span>';
    h += '<button data-testid="module-audit-clear-store" onclick="_upcModuleAuditStore=\'\';_upcRenderModuleAudit()" style="padding:3px 10px;border:1px solid #D1D5DB;border-radius:999px;background:#fff;font-size:11px;cursor:pointer">All stores</button></div>';
    h += '<div style="overflow-x:auto"><table data-testid="module-audit-detail" style="border-collapse:separate;border-spacing:0;font-size:11px;min-width:100%">';
    h += '<thead><tr><th style="position:sticky;left:0;background:#F9FAFB;text-align:left;padding:6px 8px;border-bottom:2px solid #E5E7EB;min-width:200px">Employee</th><th style="padding:6px;background:#F9FAFB;border-bottom:2px solid #E5E7EB">Access</th>';
    mods.forEach(m => { h += '<th style="padding:6px 3px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;writing-mode:vertical-rl;transform:rotate(180deg);height:150px;font-weight:600;color:#374151;white-space:nowrap;line-height:1.1">'+esc(m.label)+'</th>'; });
    h += '</tr></thead><tbody>';
    rows.forEach(r => {
      const acc = r.locked ? '<span style="font-size:9px;font-weight:700;padding:1px 6px;border-radius:6px;background:#1E293B;color:#fff">LOCKED'+(r.preset?' · '+esc(r.preset):'')+'</span>' : r.has_override ? '<span style="font-size:9px;font-weight:700;padding:1px 6px;border-radius:6px;background:#FEF3C7;color:#92400E">CUSTOM</span>' : '<span style="font-size:9px;color:#9CA3AF">role</span>';
      h += '<tr data-testid="module-audit-row-'+esc(r.employee_id)+'"><td style="position:sticky;left:0;background:#fff;padding:5px 8px;border-bottom:1px solid #F0F0F0"><b>'+esc(r.employee_id)+'</b> · '+esc(r.name)+' <span style="color:#9CA3AF">· '+esc(r.role)+'</span></td><td style="text-align:center;padding:5px;border-bottom:1px solid #F0F0F0">'+acc+'</td>';
      mods.forEach(m => { const v = r.modules[m.key]; h += '<td style="text-align:center;padding:5px 3px;border-bottom:1px solid #F0F0F0;color:'+(v?'#166534':'#E5E7EB')+'">'+(v?'✓':'·')+'</td>'; });
      h += '</tr>';
    });
    h += '</tbody></table></div>';
  }
  box.innerHTML = h;
}

function _renderAuditLogTab() {
  let html = '<div class="card" data-testid="audit-log-card" style="padding:20px">';
  
  // Header
  html += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;flex-wrap:wrap;gap:8px">';
  html += '<div>';
  html += '<h3 style="margin:0;color:#1E293B;font-size:16px;font-weight:700">Permission Change History</h3>';
  html += '<p style="color:#6B7280;font-size:12px;margin:2px 0 0">Track who changed what permission and when</p>';
  html += '</div>';
  html += '<button data-testid="refresh-audit" onclick="_upcLoadAudit()" style="padding:6px 14px;border:1px solid #D1D5DB;border-radius:6px;background:#fff;color:#374151;font-size:12px;cursor:pointer;font-weight:500"><i class="fas fa-sync-alt" style="margin-right:4px"></i>Refresh</button>';
  html += '</div>';

  // Filters
  html += '<div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">';
  html += '<select data-testid="audit-filter-type" onchange="_auditFilters.target_type=this.value;_auditPage=0;_upcLoadAudit()" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px;background:#fff;min-width:130px">';
  html += '<option value="">All Targets</option><option value="role"'+ (_auditFilters.target_type==='role'?' selected':'') +'>Role Changes</option><option value="employee"'+(_auditFilters.target_type==='employee'?' selected':'')+'>Employee Overrides</option>';
  html += '</select>';
  html += '<select data-testid="audit-filter-action" onchange="_auditFilters.action_type=this.value;_auditPage=0;_upcLoadAudit()" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px;background:#fff;min-width:140px">';
  html += '<option value="">All Actions</option>';
  html += '<option value="role_rbac_update"'+(_auditFilters.action_type==='role_rbac_update'?' selected':'')+'>Role Permission Update</option>';
  html += '<option value="role_rbac_reset"'+(_auditFilters.action_type==='role_rbac_reset'?' selected':'')+'>Role Reset</option>';
  html += '<option value="rbac_override_set"'+(_auditFilters.action_type==='rbac_override_set'?' selected':'')+'>Employee Override Set</option>';
  html += '<option value="rbac_override_reset"'+(_auditFilters.action_type==='rbac_override_reset'?' selected':'')+'>Employee Override Reset</option>';
  html += '<option value="module_override_set"'+(_auditFilters.action_type==='module_override_set'?' selected':'')+'>Module Override</option>';
  html += '<option value="rbac_grant_from_notification"'+(_auditFilters.action_type==='rbac_grant_from_notification'?' selected':'')+'>Granted From Notification</option>';
  html += '</select>';
  html += '<input type="text" data-testid="audit-filter-target" placeholder="Filter by role/employee ID..." value="'+(_auditFilters.target_id||'')+'" oninput="clearTimeout(window._auditDebounce);window._auditDebounce=setTimeout(()=>{_auditFilters.target_id=this.value;_auditPage=0;_upcLoadAudit()},400)" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px;width:200px">';
  html += '</div>';

  // Timeline
  html += '<div id="audit-timeline" data-testid="audit-timeline">';
  if (!_auditData) {
    html += '<div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div><p style="margin-top:8px;font-size:12px">Loading audit log...</p></div>';
  } else if (_auditData.entries.length === 0) {
    html += '<div style="text-align:center;padding:40px;color:#9CA3AF"><i class="fas fa-clipboard-check" style="font-size:32px;display:block;margin-bottom:8px"></i><p style="font-size:13px">No permission changes recorded yet</p><p style="font-size:11px">Changes will appear here when permissions are modified</p></div>';
  } else {
    html += _renderAuditEntries(_auditData.entries);
    // Pagination
    const totalPages = Math.ceil(_auditData.total / AUDIT_PAGE_SIZE);
    if (totalPages > 1) {
      html += '<div style="display:flex;justify-content:center;gap:4px;margin-top:14px">';
      for (let p = 0; p < totalPages && p < 10; p++) {
        const active = p === _auditPage;
        html += '<button data-testid="audit-page-'+p+'" onclick="_auditPage='+p+';_upcLoadAudit()" style="padding:4px 10px;border:1px solid '+(active?'#C04365':'#D1D5DB')+';border-radius:4px;background:'+(active?'#C04365':'#fff')+';color:'+(active?'#fff':'#374151')+';font-size:11px;cursor:pointer;font-weight:'+(active?'600':'400')+'">'+(p+1)+'</button>';
      }
      if (totalPages > 10) html += '<span style="padding:4px;color:#9CA3AF;font-size:11px">...</span>';
      html += '</div>';
    }
  }
  html += '</div>';

  html += '</div>';
  
  // Auto-load on first render
  if (!_auditData) setTimeout(_upcLoadAudit, 100);
  
  return html;
}

function _renderAuditEntries(entries) {
  const actionLabels = {
    role_rbac_update: 'Updated Role Permissions',
    role_rbac_reset: 'Reset Role to Defaults',
    rbac_override_set: 'Set Employee Override',
    rbac_override_reset: 'Reset Employee Override',
    module_override_set: 'Set Module Override',
    module_override_reset: 'Reset Module Override',
    rbac_grant_from_notification: 'Granted From Notification',
  };
  const actionColors = {
    role_rbac_update: '#2563EB',
    role_rbac_reset: '#DC2626',
    rbac_override_set: '#7C3AED',
    rbac_override_reset: '#DC2626',
    module_override_set: '#059669',
    module_override_reset: '#DC2626',
    rbac_grant_from_notification: '#4338CA',
  };
  const actionIcons = {
    role_rbac_update: 'fa-edit',
    role_rbac_reset: 'fa-undo',
    rbac_override_set: 'fa-user-shield',
    rbac_override_reset: 'fa-user-times',
    module_override_set: 'fa-toggle-on',
    module_override_reset: 'fa-toggle-off',
    rbac_grant_from_notification: 'fa-bell',
  };

  let html = '<div style="position:relative;padding-left:24px">';
  // Timeline line
  html += '<div style="position:absolute;left:9px;top:0;bottom:0;width:2px;background:#E5E7EB"></div>';

  entries.forEach((entry, i) => {
    const color = actionColors[entry.action_type] || '#6B7280';
    const icon = actionIcons[entry.action_type] || 'fa-circle';
    const label = actionLabels[entry.action_type] || entry.action_type;
    const ts = entry.timestamp ? _formatAuditDate(entry.timestamp) : 'Unknown';
    const changedBy = entry.changed_by_name ? entry.changed_by_name + ' (' + entry.changed_by + ')' : entry.changed_by || 'system';

    html += '<div data-testid="audit-entry-'+i+'" style="position:relative;margin-bottom:16px;padding:12px 14px;background:#FAFBFC;border:1px solid #F0F0F0;border-radius:8px;border-left:3px solid '+color+';transition:box-shadow 0.2s" onmouseenter="this.style.boxShadow=\'0 2px 8px rgba(0,0,0,0.06)\'" onmouseleave="this.style.boxShadow=\'none\'">';
    
    // Timeline dot
    html += '<div style="position:absolute;left:-21px;top:14px;width:12px;height:12px;border-radius:50%;background:'+color+';border:2px solid #fff;box-shadow:0 0 0 2px '+color+'33"></div>';
    
    // Header line
    html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:4px">';
    html += '<div style="display:flex;align-items:center;gap:6px">';
    html += '<i class="fas '+icon+'" style="color:'+color+';font-size:12px"></i>';
    html += '<span style="font-weight:600;color:#1E293B;font-size:13px">'+label+'</span>';
    html += '<span style="font-size:10px;padding:1px 8px;border-radius:4px;background:'+color+'12;color:'+color+';font-weight:600;text-transform:uppercase">'+entry.target_type+'</span>';
    if (entry.details?.source === 'notification') html += '<span data-testid="audit-via-notification-'+i+'" style="font-size:10px;padding:1px 8px;border-radius:999px;background:#E0E7FF;color:#4338CA;font-weight:700"><i class="fas fa-bell" style="font-size:9px;margin-right:3px"></i>via notification</span>';
    html += '</div>';
    html += '<span style="font-size:11px;color:#9CA3AF;white-space:nowrap">'+ts+'</span>';
    html += '</div>';

    // Details
    html += '<div style="margin-top:6px;font-size:12px;color:#4B5563">';
    html += '<span style="color:#6B7280">Target:</span> <span style="font-weight:600;color:#C04365">'+(entry.details?.target_name ? entry.details.target_name + ' (' + entry.target_id + ')' : entry.target_id)+'</span>';
    html += ' &middot; <span style="color:#6B7280">By:</span> <span style="font-weight:500">'+changedBy+'</span>';
    html += '</div>';
    // pt.369 — grants made from the "Set targets requested" notification: say exactly what was granted + when it was asked
    if (entry.action_type === 'rbac_grant_from_notification') {
      html += '<div data-testid="audit-grant-detail-'+i+'" style="margin-top:6px;font-size:12px;color:#312E81;background:#EEF2FF;border:1px solid #C7D2FE;border-radius:6px;padding:6px 10px">'
        + '<i class="fas fa-check-circle" style="color:#4338CA;margin-right:5px"></i>' + (entry.details?.action || 'Granted a permission from a notification')
        + (entry.details?.module ? ' <span style="color:#6B7280">·</span> <b>' + entry.details.module.replace(/_/g, ' ') + ' → ' + (entry.details.permission || '').replace(/_/g, ' ') + '</b>' : '')
        + (entry.details?.requested_at ? ' <span style="color:#6B7280">· requested ' + _formatAuditDate(entry.details.requested_at) + '</span>' : '')
        + '</div>';
    }

    // Changes detail (expandable)
    if (entry.details?.modules_changed && Object.keys(entry.details.modules_changed).length > 0) {
      const changes = entry.details.modules_changed;
      html += '<div style="margin-top:8px;padding:8px;background:#fff;border:1px solid #E5E7EB;border-radius:6px;font-size:11px">';
      html += '<div style="font-weight:600;color:#374151;margin-bottom:4px">Changes:</div>';
      Object.entries(changes).forEach(([mod, diff]) => {
        html += '<div style="display:flex;gap:6px;padding:2px 0;border-bottom:1px solid #F3F4F6">';
        html += '<span style="min-width:140px;color:#6B7280;font-weight:500">'+mod+'</span>';
        if (diff.added && diff.added.length) html += '<span style="color:#22c55e;font-weight:600">+'+diff.added.join(', ')+'</span>';
        if (diff.removed && diff.removed.length) html += '<span style="color:#EF4444;font-weight:600;margin-left:4px">-'+diff.removed.join(', ')+'</span>';
        html += '</div>';
      });
      html += '</div>';
    }

    html += '</div>';
  });

  html += '</div>';
  return html;
}

function _formatAuditDate(isoStr) {
  try {
    const d = new Date(isoStr);
    const day = String(d.getDate()).padStart(2, '0');
    const mon = String(d.getMonth() + 1).padStart(2, '0');
    const year = d.getFullYear();
    const hr = String(d.getHours()).padStart(2, '0');
    const min = String(d.getMinutes()).padStart(2, '0');
    return day + '/' + mon + '/' + year + ' ' + hr + ':' + min;
  } catch { return isoStr; }
}

async function _upcLoadAudit() {
  try {
    let url = API + '/permission-audit-log?limit=' + AUDIT_PAGE_SIZE + '&skip=' + (_auditPage * AUDIT_PAGE_SIZE);
    if (_auditFilters.target_type) url += '&target_type=' + _auditFilters.target_type;
    if (_auditFilters.target_id) url += '&target_id=' + encodeURIComponent(_auditFilters.target_id);
    if (_auditFilters.action_type) url += '&action_type=' + _auditFilters.action_type;
    
    const res = await fetch(url);
    _auditData = await res.json();
    
    const container = document.getElementById('audit-timeline');
    if (container) {
      if (_auditData.entries.length === 0) {
        container.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF"><i class="fas fa-clipboard-check" style="font-size:32px;display:block;margin-bottom:8px"></i><p style="font-size:13px">No permission changes recorded yet</p><p style="font-size:11px">Changes will appear here when permissions are modified</p></div>';
      } else {
        let html = _renderAuditEntries(_auditData.entries);
        const totalPages = Math.ceil(_auditData.total / AUDIT_PAGE_SIZE);
        if (totalPages > 1) {
          html += '<div style="display:flex;justify-content:center;gap:4px;margin-top:14px">';
          for (let p = 0; p < totalPages && p < 10; p++) {
            const active = p === _auditPage;
            html += '<button onclick="_auditPage='+p+';_upcLoadAudit()" style="padding:4px 10px;border:1px solid '+(active?'#C04365':'#D1D5DB')+';border-radius:4px;background:'+(active?'#C04365':'#fff')+';color:'+(active?'#fff':'#374151')+';font-size:11px;cursor:pointer;font-weight:'+(active?'600':'400')+'">'+(p+1)+'</button>';
          }
          html += '</div>';
        }
        container.innerHTML = html;
      }
    }
  } catch(e) {
    const container = document.getElementById('audit-timeline');
    if (container) container.innerHTML = '<p style="color:#EF4444;padding:16px">Error loading audit log: '+e.message+'</p>';
  }
}


// pt.601 — "Copy access from…": pick a colleague → see exactly what will be copied (untick anything) → copy in one click
function _upcCopyOpen(eid) {
  const box = document.getElementById('upc-copy-panel'); if (!box) return;
  if (box.style.display === 'block') { box.style.display = 'none'; return; }
  const opts = _upcUsers.filter(u => u.role !== 'superadmin' && !u.is_admin && u.employee_id !== eid).sort((a, b) => (a.name || '').localeCompare(b.name || ''))
    .map(u => '<option value="' + _upcEsc(u.employee_id) + '">' + _upcEsc((u.name || '') + ' (' + u.employee_id + ') — ' + (u.designation || u.role || '')) + '</option>').join('');
  box.innerHTML = '<div style="border:1.5px solid #C04365;border-radius:10px;padding:14px 16px;background:#FFF7FA">'
    + '<div style="font-weight:800;color:#9D174D;margin-bottom:8px"><i class="fas fa-clone" style="margin-right:6px"></i>Copy access to ' + _upcEsc(eid) + ' from a colleague</div>'
    + '<select id="upc-copy-from" data-testid="upc-copy-from" onchange="_upcCopyPreview(\'' + eid + '\')" style="padding:8px 10px;border:1.5px solid #D1D5DB;border-radius:8px;min-width:340px;font-size:13px"><option value="">— Choose the colleague whose access to copy —</option>' + opts + '</select>'
    + '<div id="upc-copy-plan" data-testid="upc-copy-plan" style="margin-top:10px"></div></div>';
  box.style.display = 'block';
}

async function _upcCopyPreview(eid) {
  const from = (document.getElementById('upc-copy-from') || {}).value, out = document.getElementById('upc-copy-plan');
  if (!from) { out.innerHTML = ''; return; }
  out.innerHTML = '<div style="color:#6B7280;font-size:12px"><i class="fas fa-spinner fa-spin" style="margin-right:6px"></i>Reading their access…</div>';
  try {
    const r = await fetch(API + '/permission-copy/preview?from_id=' + encodeURIComponent(from) + '&to_id=' + encodeURIComponent(eid), {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    window._upcCopyPlan = d;
    const labels = window._upcModuleLabels || {};
    const chk = (id, on, label, sub, tid) => '<label style="display:flex;gap:8px;align-items:flex-start;font-size:12.5px;margin:6px 0;cursor:pointer"><input type="checkbox" id="' + id + '" data-testid="' + tid + '"' + (on ? ' checked' : '') + ' style="margin-top:2px;accent-color:#C04365"><span><b style="color:#1E293B">' + label + '</b>' + (sub ? '<span style="display:block;font-size:11px;color:#6B7280">' + sub + '</span>' : '') + '</span></label>';
    const mods = d.modules.keys.filter(k => labels[k]).map(k => labels[k]);
    let h = '<div style="font-size:12px;color:#4B5563;margin-bottom:4px">' + _upcEsc(d.to.name) + ' gets the same as <b>' + _upcEsc(d.from.name) + '</b> for what is ticked. Stores / customer access and "Who can open Travel settings" are never copied.</div>';
    h += chk('upc-cp-modules', true, 'Module permissions — ' + d.modules.keys.length + ' modules & sub-pages' + (d.modules.locked ? ' · locked to ticked only' : ''), _upcEsc(mods.join(' · ')) + ' — replaces what ' + _upcEsc(d.to.name) + ' has now' + (d.modules.locked ? '' : '; modules that match the role default keep following the role (shown as VIA ROLE), like ' + _upcEsc(d.from.name)), 'upc-copy-modules');
    h += chk('upc-cp-portal', true, 'Portal modules', d.portal.length ? _upcEsc(d.portal.join(', ')) : 'role-based (no own list)', 'upc-copy-portal');
    h += chk('upc-cp-pages', true, 'Procurement pages', d.proc_pages.mode === 'own' ? _upcEsc(d.proc_pages.pages.join(' · ')) : 'job default', 'upc-copy-pages');
    if (d.lists.length) {
      h += '<div style="font-size:11px;font-weight:800;color:#C04365;letter-spacing:.4px;margin-top:8px">TEAM ROLES ' + _upcEsc(d.from.name).toUpperCase() + ' IS IN</div>';
      d.lists.forEach((x, i) => { h += chk('upc-cp-list-' + i, !x.authority && !x.already, _upcEsc(x.label) + (x.authority ? ' <span style="font-size:10px;padding:1px 6px;border-radius:8px;background:#FEF3C7;color:#92400E">approval authority</span>' : ''), x.already ? 'already in it' : (x.authority ? 'ticks them as an approver too — tick only if intended' : ''), 'upc-copy-list-' + x.id.replace(':', '-')); });
    }
    if (d.categories.length) h += chk('upc-cp-cats', true, 'Sees the requests of ' + d.categories.length + ' Procurement categor' + (d.categories.length === 1 ? 'y' : 'ies'), _upcEsc(d.categories.map(c => c.name).join(', ')), 'upc-copy-categories');
    h += '<div style="display:flex;gap:8px;margin-top:10px"><button data-testid="upc-copy-apply" onclick="_upcCopyApply(\'' + eid + '\')" style="padding:9px 20px;background:#C04365;color:#fff;border:none;border-radius:8px;font-size:12.5px;font-weight:700;cursor:pointer">Copy to ' + _upcEsc(d.to.name) + '</button>'
      + '<button data-testid="upc-copy-cancel" onclick="document.getElementById(\'upc-copy-panel\').style.display=\'none\'" style="padding:9px 16px;background:#fff;color:#1E293B;border:1.5px solid #CBD5E1;border-radius:8px;font-size:12.5px;font-weight:600;cursor:pointer">Cancel</button></div>';
    out.innerHTML = h;
  } catch (e) { out.innerHTML = '<div data-testid="upc-copy-error" style="color:#B91C1C;font-size:12.5px">' + _upcEsc(e.message) + '</div>'; }
}

async function _upcCopyApply(eid) {
  const d = window._upcCopyPlan; if (!d) return;
  const on = (id) => !!(document.getElementById(id) || {}).checked;
  const body = {from_id: d.from.employee_id, to_id: eid, modules: on('upc-cp-modules'), portal: on('upc-cp-portal'), proc_pages: on('upc-cp-pages'),
    lists: d.lists.filter((x, i) => on('upc-cp-list-' + i)).map(x => x.id), categories: on('upc-cp-cats')};
  if (!confirm('Copy the ticked access from ' + d.from.name + ' to ' + d.to.name + '?')) return;
  try {
    const r = await fetch(API + '/permission-copy', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const x = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(x.detail || 'HTTP ' + r.status);
    if (typeof showToast === 'function') showToast('Access copied to ' + d.to.name, 'success');
    alert(x.summary);
    _upcLoadEmpPerms(eid);
  } catch (e) { alert('Could not copy: ' + e.message); }
}
