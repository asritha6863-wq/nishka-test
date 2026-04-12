// ==================== ROLES & PERMISSIONS ====================
async function renderRBAC(c) {
  c.innerHTML = '<div class="card"><h3>Loading Roles & Permissions...</h3></div>';
  const allModules = [
    {key:'user_management',label:'User Management'},
    {key:'roles_permissions',label:'Roles & Permissions'},
    {key:'employees',label:'Employees / HR'},
    {key:'departments',label:'Departments'},
    {key:'branches',label:'Branches'},
    {key:'attendance',label:'Attendance'},
    {key:'forms',label:'Performance Forms'},
    {key:'form_assignments',label:'Form Assignments'},
    {key:'responses',label:'Form Responses'},
    {key:'appraisals',label:'Appraisals'},
    {key:'incentives',label:'Incentives'},
    {key:'helpdesk',label:'Helpdesk'},
    {key:'sop',label:'SOP'},
    {key:'sales_dashboard',label:'Sales Dashboard'},
    {key:'sales_reports',label:'Sales Reports'},
    {key:'task_management',label:'Task Management'},
    {key:'crm',label:'CRM'},
    {key:'walk_ins',label:'Walk-Ins'},
  ];
  const allActions = ['view','add','update','delete','publish','export','assign'];
  const roles = ['superadmin','hr','coo','chairman','director','hod','manager','employee'];
  try {
    const res = await fetch(API+'/permissions');
    const allPerms = await res.json();
    window._rbacData = allPerms;
    window._rbacActiveRole = window._rbacActiveRole || 'employee';
    
    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0">Roles & Permissions</h3>';
    html += '<p style="color:#666;margin:0">Configure what each role can access across the platform</p></div>';
    
    // Role Tabs
    html += '<div style="display:flex;gap:6px;margin-bottom:20px;flex-wrap:wrap">';
    roles.forEach(r => {
      const isActive = r === window._rbacActiveRole;
      html += '<button class="btn '+(isActive?'btn-primary':'btn-outline')+'" style="text-transform:capitalize;padding:8px 16px;font-size:13px" onclick="switchRBACRole(\''+r+'\')">'+r.replace('_',' ')+'</button>';
    });
    html += '</div>';
    
    // Permission Grid for active role
    const role = window._rbacActiveRole;
    const rolePerms = allPerms[role] || {};
    
    html += '<table id="rbac-table"><tr><th style="width:200px">Module</th>';
    allActions.forEach(a => { html += '<th style="text-align:center;width:80px;text-transform:capitalize">'+a+'</th>'; });
    html += '</tr>';
    
    allModules.forEach(mod => {
      const perms = rolePerms[mod.key] || [];
      html += '<tr><td style="font-weight:500">'+mod.label+'</td>';
      allActions.forEach(a => {
        const checked = perms.includes(a);
        const disabled = role === 'superadmin' ? 'disabled' : '';
        html += '<td style="text-align:center"><input type="checkbox" id="rbac-'+role+'-'+mod.key+'-'+a+'" '+(checked?'checked':'')+' '+disabled+' style="width:18px;height:18px;cursor:pointer;accent-color:#C04365" onchange="markRBACChanged()"></td>';
      });
      html += '</tr>';
    });
    html += '</table>';
    
    if(role === 'superadmin') {
      html += '<p style="color:#999;font-style:italic;margin-top:8px">SuperAdmin has full access to all modules. Permissions cannot be modified.</p>';
    }
    
    // Quick Actions
    html += '<div style="display:flex;gap:8px;margin-top:16px;justify-content:space-between;align-items:center">';
    html += '<div style="display:flex;gap:8px">';
    html += '<button class="btn btn-outline" style="font-size:12px" onclick="rbacSelectAll(\''+role+'\',true)">Select All</button>';
    html += '<button class="btn btn-outline" style="font-size:12px" onclick="rbacSelectAll(\''+role+'\',false)">Deselect All</button>';
    html += '<button class="btn btn-outline" style="font-size:12px" onclick="rbacViewOnly(\''+role+'\')">View Only</button>';
    html += '</div>';
    html += '<div style="display:flex;gap:8px">';
    html += '<button class="btn btn-outline" onclick="resetRBACRole(\''+role+'\')">Reset to Default</button>';
    html += '<button class="btn btn-primary" id="rbac-save-btn" onclick="saveRBAC(\''+role+'\')" '+(role==='superadmin'?'disabled':'')+'>Save '+role.charAt(0).toUpperCase()+role.slice(1)+' Permissions</button>';
    html += '</div></div></div>';
    
    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

function switchRBACRole(role) {
  window._rbacActiveRole = role;
  navigate('rbac');
}

function markRBACChanged() {
  const btn = document.getElementById('rbac-save-btn');
  if(btn) btn.style.boxShadow = '0 0 0 2px #C04365';
}

function rbacSelectAll(role, checked) {
  if(role==='superadmin') return;
  document.querySelectorAll('#rbac-table input[type="checkbox"]').forEach(cb => { cb.checked = checked; });
  markRBACChanged();
}

function rbacViewOnly(role) {
  if(role==='superadmin') return;
  document.querySelectorAll('#rbac-table input[type="checkbox"]').forEach(cb => {
    cb.checked = cb.id.endsWith('-view');
  });
  markRBACChanged();
}

async function saveRBAC(role) {
  if(role==='superadmin') return;
  const allModules = ['user_management','roles_permissions','employees','departments','branches','attendance','forms','form_assignments','responses','appraisals','incentives','helpdesk','sop','sales_dashboard','sales_reports','task_management','crm'];
  const allActions = ['view','add','update','delete','publish','export','assign'];
  const permissions = {};
  allModules.forEach(mod => {
    const actions = [];
    allActions.forEach(a => {
      const cb = document.getElementById('rbac-'+role+'-'+mod+'-'+a);
      if(cb && cb.checked) actions.push(a);
    });
    permissions[mod] = actions;
  });
  try {
    const res = await fetch(API+'/permissions/'+role,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(permissions)});
    if(res.ok) { alert('Permissions saved for '+role+'!'); navigate('rbac'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Save failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function resetRBACRole(role) {
  if(!confirm('Reset '+role+' permissions to defaults?')) return;
  try {
    const res = await fetch(API+'/permissions/reset/'+role,{method:'POST'});
    if(res.ok) { alert('Permissions reset for '+role); navigate('rbac'); }
    else alert('Error resetting permissions');
  } catch(e) { alert('Error: '+e.message); }
}


// ==================== MODULE PERMISSIONS (Granular Sub-Permissions) ====================
const PERM_MODULES = [
  {key:'sales',label:'Sales Dashboard',rbac:'sales_dashboard',actions:['view','export']},
  {key:'forms',label:'Forms & Approvals',rbac:'forms',actions:['view','add','update','delete','approve','publish']},
  {key:'hr_team',label:'HR & Team',rbac:'employees',actions:['view','add','update','delete','export']},
  {key:'sop',label:'SOP',rbac:'sop',actions:['view','add','update','delete','export']},
  {key:'incentives',label:'Incentives',rbac:'incentives',actions:['view','add','update','approve','export']},
  {key:'attendance',label:'Attendance',rbac:'attendance',actions:['view','add','update','export']},
  {key:'tasks',label:'Tasks',rbac:'task_management',actions:['view','add','update','delete','assign','export']},
  {key:'tickets',label:'Helpdesk',rbac:'helpdesk',actions:['view','add','update','assign','export']},
  {key:'appraisals',label:'Appraisals',rbac:'appraisals',actions:['view','add','update','approve']},
  {key:'quarterly',label:'Quarterly',rbac:'quarterly',actions:['view','approve']},
  {key:'workflows',label:'Workflows',rbac:'workflows',actions:['view','add','update']},
  {key:'reports',label:'Reports',rbac:'sales_reports',actions:['view','export']},
  {key:'incidents',label:'Incidents',rbac:'incidents',actions:['view','add','update']},
  {key:'crm',label:'CRM',rbac:'crm',actions:['view','add','update','delete','export']}
];
const ACT_LABELS = {view:'View',add:'Create',update:'Edit',delete:'Delete',approve:'Approve',publish:'Publish',export:'Export',assign:'Assign'};
const PERM_ROLES = ['chairman','md','coo','director','hod','manager','hr','employee'];
let _permModMap = {};
let _permRbacMap = {};
let _permExpanded = {};

async function renderModulePermissions(c) {
  c.innerHTML = '<div class="card"><h3>Loading Granular Permissions...</h3></div>';
  try {
    const [modRes, rbacRes, usersRes] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions'), fetch(API+'/users')]);
    if (!modRes.ok) throw new Error('Module permissions API failed (HTTP '+modRes.status+'): ' + await modRes.text().catch(()=>''));
    if (!rbacRes.ok) throw new Error('RBAC permissions API failed (HTTP '+rbacRes.status+'): ' + await rbacRes.text().catch(()=>''));
    if (!usersRes.ok) throw new Error('Users API failed (HTTP '+usersRes.status+'): ' + await usersRes.text().catch(()=>''));
    _permModMap = await modRes.json();
    _permRbacMap = await rbacRes.json();
    const users = await usersRes.json();
    window._permUsers = users;
    _renderPermGrid(c, users);
  } catch(e) { c.innerHTML = '<div class="card"><h3 style="color:red">Error loading permissions</h3><p>'+e.message+'</p></div>'; }
}

function _renderPermGrid(c, users) {
  let html = '<div class="card" style="overflow-x:auto"><h3 style="color:#C04365;margin:0 0 4px">Granular Module Permissions</h3>';
  html += '<p style="color:#666;font-size:12px;margin-bottom:14px">Click a module row to expand sub-permissions (View, Create, Edit, Delete, etc.). Toggle parent to enable/disable ALL sub-actions. Changes auto-save.</p>';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="perm-matrix-table"><thead><tr style="background:#FDF2F4">';
  html += '<th style="padding:8px 10px;text-align:left;border-bottom:2px solid #F0D4DB;min-width:180px;font-size:13px">Module / Action</th>';
  PERM_ROLES.forEach(r => { html += '<th style="padding:8px 6px;text-align:center;border-bottom:2px solid #F0D4DB;font-size:10px;text-transform:uppercase;letter-spacing:0.5px;min-width:75px">'+r+'</th>'; });
  html += '</tr></thead><tbody>';
  PERM_MODULES.forEach((mod, mi) => {
    const isExpanded = _permExpanded[mod.key];
    // Parent row - module level ON/OFF
    html += '<tr style="background:'+(mi%2===0?'#fff':'#FEFAFB')+';cursor:pointer" onclick="_toggleExpand(\''+mod.key+'\')" data-testid="perm-row-'+mod.key+'">';
    html += '<td style="padding:8px 10px;border-bottom:1px solid #f0e0e5;font-weight:600;color:#333">';
    html += '<span style="display:inline-block;width:16px;font-size:10px;color:#999;margin-right:4px">'+(isExpanded?'&#9660;':'&#9654;')+'</span>';
    html += mod.label;
    // Show sub-action count summary
    const summary = _getModSummary(mod);
    html += ' <span style="font-size:10px;color:#999;font-weight:400">('+summary+')</span>';
    html += '</td>';
    PERM_ROLES.forEach(role => {
      const modOn = _permModMap[role]?.modules?.[mod.key] ?? false;
      const rbacActions = (_permRbacMap[role] || {})[mod.rbac] || [];
      const activeCount = mod.actions.filter(a => rbacActions.includes(a)).length;
      const totalCount = mod.actions.length;
      const allOn = modOn && activeCount === totalCount;
      const partialOn = modOn && activeCount > 0 && activeCount < totalCount;
      let cellBg = '#fff';
      let icon = '<span style="color:#e5e7eb;font-size:16px">&#10007;</span>';
      if(allOn) { cellBg = '#f0fdf4'; icon = '<span style="color:#22c55e;font-size:16px">&#10003;</span>'; }
      else if(partialOn) { cellBg = '#fffbeb'; icon = '<span style="color:#f59e0b;font-size:14px">&#9673;</span>'; }
      else if(modOn) { cellBg = '#fffbeb'; icon = '<span style="color:#f59e0b;font-size:14px">&#9673;</span>'; }
      html += '<td style="padding:6px;text-align:center;border-bottom:1px solid #f0e0e5;background:'+cellBg+'" data-testid="perm-parent-'+role+'-'+mod.key+'">';
      html += '<div onclick="event.stopPropagation();_toggleParentPerm(\''+role+'\',\''+mod.key+'\',\''+mod.rbac+'\')" style="cursor:pointer" title="'+activeCount+'/'+totalCount+' actions enabled">'+icon+'</div>';
      if(modOn) html += '<div style="font-size:9px;color:#999">'+activeCount+'/'+totalCount+'</div>';
      html += '</td>';
    });
    html += '</tr>';
    // Sub-rows (expanded)
    if(isExpanded) {
      mod.actions.forEach(action => {
        html += '<tr style="background:#FEFCFD" data-testid="perm-sub-'+mod.key+'-'+action+'">';
        html += '<td style="padding:5px 10px 5px 36px;border-bottom:1px solid #f8f0f2;color:#666;font-size:12px">';
        html += (ACT_LABELS[action]||action);
        html += '</td>';
        PERM_ROLES.forEach(role => {
          const rbacActions = (_permRbacMap[role] || {})[mod.rbac] || [];
          const hasAction = rbacActions.includes(action);
          html += '<td style="padding:5px;text-align:center;border-bottom:1px solid #f8f0f2;cursor:pointer" onclick="_toggleSubPerm(\''+role+'\',\''+mod.key+'\',\''+mod.rbac+'\',\''+action+'\')" data-testid="perm-sub-'+role+'-'+mod.rbac+'-'+action+'">';
          html += hasAction ? '<span style="color:#22c55e;font-size:14px">&#10003;</span>' : '<span style="color:#e5e7eb;font-size:14px">&#10007;</span>';
          html += '</td>';
        });
        html += '</tr>';
      });
    }
  });
  html += '</tbody></table></div>';

  // Employee Override Section
  html += '<div class="card" style="border:2px solid #C04365;margin-top:16px">';
  html += '<h4 style="color:#C04365;margin:0 0 8px">Employee-Specific Overrides</h4>';
  html += '<p style="color:#666;font-size:12px;margin-bottom:12px">Select an employee to set custom module access that overrides their role defaults.</p>';
  html += '<select id="emp-perm-select" onchange="loadEmpPermissions(this.value)" style="width:100%;padding:10px;border:2px solid #C04365;border-radius:8px;font-size:13px">';
  html += '<option value="">-- Select Employee --</option>';
  (users||window._permUsers||[]).filter(u => u.role !== 'superadmin').sort((a,b) => a.name.localeCompare(b.name)).forEach(u => {
    html += '<option value="'+u.employee_id+'">'+u.employee_id+' - '+u.name+' ('+u.role+')</option>';
  });
  html += '</select>';
  html += '<div id="emp-perm-grid" style="margin-top:12px"></div></div>';
  c.innerHTML = html;
}

function _getModSummary(mod) {
  let parts = [];
  PERM_ROLES.forEach(r => {
    const rbac = (_permRbacMap[r]||{})[mod.rbac]||[];
    const cnt = mod.actions.filter(a => rbac.includes(a)).length;
    if(cnt > 0) parts.push(r.charAt(0).toUpperCase());
  });
  return mod.actions.length+' actions';
}

function _toggleExpand(modKey) {
  _permExpanded[modKey] = !_permExpanded[modKey];
  _renderPermGrid(document.getElementById('content'), window._permUsers||[]);
}

async function _toggleParentPerm(role, modKey, rbacKey) {
  const mod = PERM_MODULES.find(m => m.key === modKey);
  if(!mod) return;
  const currentModOn = _permModMap[role]?.modules?.[modKey] ?? false;
  const rbacActions = (_permRbacMap[role]||{})[rbacKey] || [];
  const allOn = currentModOn && rbacActions.length >= mod.actions.length && mod.actions.every(a => rbacActions.includes(a));
  try {
    if(allOn) {
      // Turn OFF: disable module + clear all RBAC actions
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      modules[modKey] = false;
      await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
      // Clear RBAC actions
      const permRes = await fetch(API+'/permissions/'+role);
      const permData = await permRes.json();
      const perms = permData.permissions || {};
      perms[rbacKey] = [];
      await fetch(API+'/permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});
    } else {
      // Turn ON: enable module + enable ALL RBAC actions
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      modules[modKey] = true;
      await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
      // Enable all RBAC actions
      const permRes = await fetch(API+'/permissions/'+role);
      const permData = await permRes.json();
      const perms = permData.permissions || {};
      perms[rbacKey] = [...mod.actions];
      await fetch(API+'/permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});
    }
    // Refresh data
    const [modRefresh, rbacRefresh] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _permModMap = await modRefresh.json();
    _permRbacMap = await rbacRefresh.json();
    _renderPermGrid(document.getElementById('content'), window._permUsers||[]);
  } catch(e) { alert('Error: '+e.message); }
}

async function _toggleSubPerm(role, modKey, rbacKey, action) {
  const mod = PERM_MODULES.find(m => m.key === modKey);
  if(!mod) return;
  try {
    const permRes = await fetch(API+'/permissions/'+role);
    const permData = await permRes.json();
    const perms = permData.permissions || {};
    const current = perms[rbacKey] || [];
    if(current.includes(action)) {
      perms[rbacKey] = current.filter(a => a !== action);
    } else {
      perms[rbacKey] = [...current, action];
    }
    await fetch(API+'/permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(perms)});
    // Auto-enable parent module if any sub-action is enabled
    if(perms[rbacKey].length > 0) {
      const modRes = await fetch(API+'/module-permissions/'+role);
      const modData = await modRes.json();
      const modules = modData.modules || {};
      if(!modules[modKey]) {
        modules[modKey] = true;
        await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
      }
    }
    // Auto-disable parent if all sub-actions removed
    if(perms[rbacKey].length === 0) {
      const modRes2 = await fetch(API+'/module-permissions/'+role);
      const modData2 = await modRes2.json();
      const modules2 = modData2.modules || {};
      modules2[modKey] = false;
      await fetch(API+'/module-permissions/'+role, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules: modules2})});
    }
    // Refresh
    const [modRefresh, rbacRefresh] = await Promise.all([fetch(API+'/module-permissions'), fetch(API+'/permissions')]);
    _permModMap = await modRefresh.json();
    _permRbacMap = await rbacRefresh.json();
    _renderPermGrid(document.getElementById('content'), window._permUsers||[]);
  } catch(e) { alert('Error: '+e.message); }
}

async function loadEmpPermissions(empId) {
  const grid = document.getElementById('emp-perm-grid');
  if (!empId) { grid.innerHTML = ''; return; }
  try {
    const [modRes, overRes] = await Promise.all([fetch(API+'/my-modules/'+empId), fetch(API+'/employee-permissions/'+empId)]);
    const myMods = await modRes.json();
    const overrides = await overRes.json();
    const roleMods = myMods.modules || {};
    const empOverrides = overrides.modules || {};
    let html = '<div style="display:flex;flex-wrap:wrap;gap:8px">';
    PERM_MODULES.forEach(mod => {
      const hasOverride = mod.key in empOverrides;
      const isOn = hasOverride ? empOverrides[mod.key] : (roleMods[mod.key] ?? false);
      const border = hasOverride ? '2px solid #C04365' : '1px solid #ddd';
      const bg = isOn ? (hasOverride ? '#FDF2F4' : '#f0fdf0') : '#fff';
      html += '<div style="display:flex;align-items:center;padding:8px 14px;border-radius:20px;border:'+border+';background:'+bg+';cursor:pointer;min-width:45%" onclick="toggleEmpModule(\''+empId+'\',\''+mod.key+'\','+(!isOn)+')" data-testid="emp-mod-'+mod.key+'">';
      html += '<span style="display:inline-block;width:18px;height:18px;border-radius:4px;background:'+(isOn?'#22c55e':'#e5e7eb')+';margin-right:8px;text-align:center;color:#fff;font-size:12px;line-height:18px">'+(isOn?'&#10003;':'')+'</span>';
      html += '<span style="font-size:13px;color:'+(isOn?'#111':'#888')+';font-weight:'+(hasOverride?'700':'400')+'">'+mod.label+'</span>';
      if(hasOverride) html += '<span style="font-size:9px;color:#C04365;margin-left:6px">CUSTOM</span>';
      html += '</div>';
    });
    html += '</div>';
    if(Object.keys(empOverrides).length > 0) {
      html += '<button class="btn btn-outline" style="margin-top:10px;font-size:12px" onclick="resetEmpPermissions(\''+empId+'\')">Reset to Role Defaults</button>';
    }
    grid.innerHTML = html;
  } catch(e) { grid.innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function toggleEmpModule(empId, moduleKey, value) {
  try {
    const res = await fetch(API+'/employee-permissions/'+empId);
    const current = await res.json();
    const modules = current.modules || {};
    modules[moduleKey] = value;
    await fetch(API+'/employee-permissions/'+empId+'?updated_by='+currentUser, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({modules})});
    loadEmpPermissions(empId);
  } catch(e) { alert('Error: '+e.message); }
}

async function resetEmpPermissions(empId) {
  if(!confirm('Reset '+empId+' to role defaults? All custom overrides will be removed.')) return;
  try {
    await fetch(API+'/employee-permissions/'+empId, {method:'DELETE'});
    loadEmpPermissions(empId);
  } catch(e) { alert('Error: '+e.message); }
}

