// ==================== HELPDESK / SLA SETTINGS ====================

async function renderLoginAudit(c) {
  if(!currentUser.is_admin) {
    c.innerHTML = '<div class="card"><h3>Access Denied</h3><p>Only admins can view login audit.</p></div>';
    return;
  }
  try {
    const res = await fetch(API+'/audit-log/login-report?days=30');
    const report = await res.json();
    const stats = report.employee_stats || {};
    const recentLogs = report.recent_logs || [];
    
    // Build employee stats sorted by most recent login
    const empList = Object.entries(stats).map(([eid, s]) => ({employee_id: eid, ...s}))
      .sort((a,b) => (b.last_login||'').localeCompare(a.last_login||''));
    
    let html = '<div class="card" style="border-left:4px solid #6366F1"><h3 style="color:#6366F1;margin:0 0 4px">Login Audit Report</h3>';
    html += '<p style="color:#666;font-size:13px;margin-bottom:20px">Login activity for the last '+report.period_days+' days. Tracks successful logins, failed attempts, and access locations.</p>';
    
    // Summary stats
    html += '<div style="display:flex;gap:16px;margin-bottom:24px;flex-wrap:wrap">';
    html += '<div style="background:#DCFCE7;padding:16px 24px;border-radius:10px;text-align:center"><div style="font-size:28px;font-weight:700;color:#166534">'+report.total_logins+'</div><div style="font-size:12px;color:#166534">Successful Logins</div></div>';
    html += '<div style="background:#FEE2E2;padding:16px 24px;border-radius:10px;text-align:center"><div style="font-size:28px;font-weight:700;color:#991B1B">'+report.total_failed+'</div><div style="font-size:12px;color:#991B1B">Failed Attempts</div></div>';
    html += '<div style="background:#EFF6FF;padding:16px 24px;border-radius:10px;text-align:center"><div style="font-size:28px;font-weight:700;color:#1E40AF">'+empList.length+'</div><div style="font-size:12px;color:#1E40AF">Unique Users</div></div>';
    html += '<div style="background:#FFF7ED;padding:16px 24px;border-radius:10px;text-align:center"><div style="font-size:28px;font-weight:700;color:#9A3412">'+(report.total_screenshot_attempts||0)+'</div><div style="font-size:12px;color:#9A3412">Screenshot Attempts</div></div>';
    html += '</div>';
    
    // Per-employee summary
    html += '<h4 style="margin:0 0 12px;color:#333">Per-Employee Login Summary</h4>';
    html += '<table style="width:100%;font-size:13px;margin-bottom:24px"><tr style="background:#f8f8f8"><th style="padding:8px;text-align:left">Employee ID</th><th style="padding:8px;text-align:left">Logins</th><th style="padding:8px;text-align:left">Failed</th><th style="padding:8px;text-align:left">Last Login</th><th style="padding:8px;text-align:left">Location</th><th style="padding:8px;text-align:left">IPs</th></tr>';
    empList.forEach(e => {
      const failColor = e.failed > 3 ? 'color:#DC3545;font-weight:700' : '';
      const lastLogin = e.last_login ? new Date(e.last_login).toLocaleString() : 'Never';
      const loc = [e.last_city, e.last_country].filter(Boolean).join(', ') || '-';
      html += '<tr><td style="padding:8px;font-weight:600">'+e.employee_id+'</td>';
      html += '<td style="padding:8px"><span style="background:#DCFCE7;color:#166534;padding:2px 8px;border-radius:12px;font-weight:600">'+e.logins+'</span></td>';
      html += '<td style="padding:8px"><span style="'+failColor+'">'+e.failed+'</span></td>';
      html += '<td style="padding:8px;color:#666">'+lastLogin+'</td>';
      html += '<td style="padding:8px;color:#666">'+loc+'</td>';
      html += '<td style="padding:8px;font-size:11px;color:#999">'+(e.ips||[]).join(', ')+'</td></tr>';
    });
    html += '</table>';
    
    // Recent activity log
    html += '<h4 style="margin:0 0 12px;color:#333">Recent Login Activity (Last 50)</h4>';
    html += '<table style="width:100%;font-size:13px"><tr style="background:#f8f8f8"><th style="padding:8px;text-align:left">Date & Time</th><th style="padding:8px;text-align:left">Employee</th><th style="padding:8px;text-align:left">Status</th><th style="padding:8px;text-align:left">Details</th><th style="padding:8px;text-align:left">IP Address</th><th style="padding:8px;text-align:left">Location</th></tr>';
    recentLogs.forEach(log => {
      const isSuccess = log.action === 'login';
      const badge = isSuccess
        ? '<span style="background:#DCFCE7;color:#166534;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600">SUCCESS</span>'
        : '<span style="background:#FEE2E2;color:#991B1B;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600">FAILED</span>';
      const ts = log.timestamp ? new Date(log.timestamp).toLocaleString() : '-';
      const loc = [log.city, log.country].filter(Boolean).join(', ') || '-';
      html += '<tr><td style="padding:8px;color:#666">'+ts+'</td>';
      html += '<td style="padding:8px;font-weight:600">'+log.employee_id+'</td>';
      html += '<td style="padding:8px">'+badge+'</td>';
      html += '<td style="padding:8px;font-size:12px">'+log.details+'</td>';
      html += '<td style="padding:8px;font-size:11px;color:#999">'+(log.ip_address||'-')+'</td>';
      html += '<td style="padding:8px;color:#666">'+loc+'</td></tr>';
    });
    html += '</table>';
    
    html += '</div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}


async function renderAdminManagement(c) {
  if(currentUser.employee_id !== 'superadmin') {
    c.innerHTML = '<div class="card"><h3>Access Denied</h3><p>Only Super Admin can manage admin access.</p></div>';
    return;
  }
  try {
    const res = await fetch(API+'/users');
    const users = await res.json();
    const admins = users.filter(u => u.is_admin);
    const nonAdmins = users.filter(u => !u.is_admin && u.employee_id !== 'superadmin');
    
    let html = '<div class="card" style="border-left:4px solid #C04365"><h3 style="color:#C04365;margin:0 0 4px">Admin Management</h3>';
    html += '<p style="color:#666;font-size:13px;margin-bottom:20px">Control who has full admin access across the platform. Admins can create/edit forms, manage employees, departments, branches, publish SOPs, and access all system settings.</p>';
    
    // Current Admins section
    html += '<h4 style="margin:0 0 12px;color:#333">Current Admins ('+admins.length+')</h4>';
    html += '<div style="display:flex;flex-wrap:wrap;gap:12px;margin-bottom:24px">';
    admins.forEach(u => {
      const isSuperadmin = u.employee_id === 'superadmin';
      html += '<div style="background:#FFF5F7;border:1px solid #F0D4DB;border-radius:10px;padding:16px;width:280px;position:relative">';
      html += '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">';
      html += '<div style="width:40px;height:40px;border-radius:50%;background:#C04365;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px">'+(u.employee_id||'')+'</div>';
      html += '<div><div style="font-weight:600;font-size:14px">'+(u.name||'Unknown')+'</div>';
      html += '<div style="font-size:11px;color:#666">'+(u.designation||'')+'</div></div></div>';
      html += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">';
      html += '<span style="background:#C0436520;color:#C04365;padding:2px 8px;border-radius:12px;font-size:10px;font-weight:600">'+(u.role||'employee').toUpperCase()+'</span>';
      html += '<span style="background:#C04365;color:#fff;padding:2px 8px;border-radius:12px;font-size:10px;font-weight:600">ADMIN</span>';
      if(u.department) html += '<span style="background:#E5E7EB;color:#666;padding:2px 8px;border-radius:12px;font-size:10px">'+u.department+'</span>';
      html += '</div>';
      if(!isSuperadmin) {
        html += '<button class="btn" style="width:100%;padding:6px;font-size:12px;background:#FEE2E2;color:#DC3545;border:1px solid #FCA5A5" onclick="toggleAdminAccess(\''+u.employee_id+'\',false)">Revoke Admin Access</button>';
      } else {
        html += '<div style="text-align:center;padding:6px;font-size:11px;color:#999;background:#f8f8f8;border-radius:6px">System Super Admin (cannot revoke)</div>';
      }
      html += '</div>';
    });
    html += '</div>';
    
    // Add New Admin section
    html += '<h4 style="margin:0 0 12px;color:#333">Grant Admin Access</h4>';
    html += '<div style="display:flex;gap:8px;align-items:center;margin-bottom:12px">';
    html += '<select id="admin-grant-select" style="padding:8px 12px;border:1px solid #F0D4DB;border-radius:6px;width:350px;font-size:13px">';
    html += '<option value="">-- Select employee to grant admin access --</option>';
    nonAdmins.sort((a,b) => a.name.localeCompare(b.name)).forEach(u => {
      html += '<option value="'+u.employee_id+'">'+u.employee_id+' - '+u.name+' ('+u.role+' / '+u.designation+')</option>';
    });
    html += '</select>';
    html += '<button class="btn btn-primary" onclick="grantAdminFromDropdown()" style="white-space:nowrap">Grant Admin</button>';
    html += '</div>';
    
    // Permissions summary
    html += '<div style="background:#f8f8f8;padding:16px;border-radius:8px;margin-top:16px">';
    html += '<h4 style="margin:0 0 8px;color:#333;font-size:14px">What Admin Access Includes</h4>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:12px;color:#555">';
    const perms = ['Create & Edit Employees','Create & Manage Forms','Publish & Recall SOPs','Manage Departments & Branches','System Settings & Configuration','Module Permissions','Data Upload & Import','Reports & Download','Helpdesk / SLA Settings','Roles & Permissions'];
    perms.forEach(p => { html += '<div style="display:flex;align-items:center;gap:4px"><span style="color:#22C55E">&#10003;</span> '+p+'</div>'; });
    html += '</div></div>';
    
    // Audit Trail section
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #6366F1"><h4 style="color:#6366F1;margin:0 0 12px">Admin Access Audit Trail</h4>';
    html += '<div id="admin-audit-trail"><p style="color:#999">Loading audit trail...</p></div></div>';
    
    html += '</div>';
    c.innerHTML = html;
    loadAdminAuditTrail();
  } catch(e) { c.innerHTML = '<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

async function loadAdminAuditTrail() {
  try {
    const [grantRes, revokeRes] = await Promise.all([
      fetch(API+'/audit-log?action=admin_granted&limit=50'),
      fetch(API+'/audit-log?action=admin_revoked&limit=50')
    ]);
    const grants = await grantRes.json();
    const revokes = await revokeRes.json();
    const logs = [...grants, ...revokes].sort((a,b) => new Date(b.timestamp) - new Date(a.timestamp));
    
    let html = '';
    if(logs.length === 0) {
      html = '<p style="color:#999;font-size:13px">No admin access changes recorded yet. Changes will appear here once you grant or revoke admin access.</p>';
    } else {
      html = '<table style="width:100%;font-size:13px"><tr style="background:#f8f8f8"><th style="padding:8px;text-align:left">Date & Time</th><th style="padding:8px;text-align:left">Action</th><th style="padding:8px;text-align:left">Details</th><th style="padding:8px;text-align:left">Performed By</th><th style="padding:8px;text-align:left">Location</th></tr>';
      logs.forEach(log => {
        const isGrant = log.action === 'admin_granted';
        const actionBadge = isGrant 
          ? '<span style="background:#DCFCE7;color:#166534;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600">GRANTED</span>' 
          : '<span style="background:#FEE2E2;color:#991B1B;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600">REVOKED</span>';
        const ts = log.timestamp ? new Date(log.timestamp).toLocaleString() : '-';
        const location = [log.city, log.country].filter(Boolean).join(', ') || '-';
        html += '<tr><td style="padding:8px;color:#666">'+ts+'</td>';
        html += '<td style="padding:8px">'+actionBadge+'</td>';
        html += '<td style="padding:8px">'+log.details+'</td>';
        html += '<td style="padding:8px;font-weight:600">'+log.employee_id+'</td>';
        html += '<td style="padding:8px;color:#666">'+location+'</td></tr>';
      });
      html += '</table>';
    }
    document.getElementById('admin-audit-trail').innerHTML = html;
  } catch(e) { document.getElementById('admin-audit-trail').innerHTML = '<p style="color:red">Error loading: '+e.message+'</p>'; }
}

function grantAdminFromDropdown() {
  const sel = document.getElementById('admin-grant-select');
  if(!sel || !sel.value) { alert('Please select an employee'); return; }
  toggleAdminAccess(sel.value, true);
}

async function renderHelpdeskSettings(c) {
  c.innerHTML = '<div class="card"><h3>Loading SLA Settings...</h3></div>';
  try {
    const res = await fetch(API+'/settings/sla');
    const sla = await res.json();
    const priorities = sla.priorities || {};
    const pColors = {critical:'#EF4444',high:'#F97316',medium:'#EAB308',low:'#3B82F6'};
    const pLabels = {critical:'Critical',high:'High',medium:'Medium',low:'Low'};

    let html = '<div class="card"><h3>SLA Priority Configuration</h3>';
    html += '<p style="color:#666;margin-bottom:20px">Set response time, resolution time, and escalation thresholds for each ticket priority level.</p>';
    html += '<table><tr><th>Priority</th><th>Response Time (hrs)</th><th>Resolution Time (hrs)</th><th>Escalation After (days)</th></tr>';
    ['critical','high','medium','low'].forEach(p => {
      const cfg = priorities[p] || {response_hours:4,resolution_hours:24,escalation_days:5};
      html += '<tr><td><span style="background:'+pColors[p]+';color:#fff;padding:4px 12px;border-radius:4px;font-weight:600;font-size:12px">'+pLabels[p]+'</span></td>';
      html += '<td><input type="number" id="sla-'+p+'-response" value="'+cfg.response_hours+'" step="0.5" min="0" style="width:80px;padding:6px;border:1px solid #F0D4DB;border-radius:6px;text-align:center"></td>';
      html += '<td><input type="number" id="sla-'+p+'-resolution" value="'+cfg.resolution_hours+'" step="1" min="0" style="width:80px;padding:6px;border:1px solid #F0D4DB;border-radius:6px;text-align:center"></td>';
      html += '<td><input type="number" id="sla-'+p+'-escalation" value="'+cfg.escalation_days+'" step="1" min="0" style="width:80px;padding:6px;border:1px solid #F0D4DB;border-radius:6px;text-align:center"></td></tr>';
    });
    html += '</table></div>';

    // Escalation & Notification Settings
    html += '<div class="card"><h3>Escalation & Notification Settings</h3>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:12px">';
    // Toggles
    const toggles = [
      {id:'sla-escalation-enabled', label:'Enable Auto-Escalation', val:sla.escalation_enabled!==false},
      {id:'sla-store-confirmation', label:'Require Store Confirmation', val:sla.require_store_confirmation!==false},
      {id:'sla-notify-breach', label:'Notify on SLA Breach', val:sla.notify_on_sla_breach!==false},
      {id:'sla-notify-escalation', label:'Notify on Escalation', val:sla.notify_on_escalation!==false},
    ];
    toggles.forEach(t => {
      html += '<div style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:#FAFAFA;border-radius:8px;border:1px solid #F0D4DB">';
      html += '<span style="font-weight:500">'+t.label+'</span>';
      html += '<label style="position:relative;display:inline-block;width:48px;height:26px;cursor:pointer"><input type="checkbox" id="'+t.id+'" '+(t.val?'checked':'')+' style="opacity:0;width:0;height:0"><span style="position:absolute;cursor:pointer;top:0;left:0;right:0;bottom:0;background:'+(t.val?'#C04365':'#ccc')+';border-radius:13px;transition:0.3s" onclick="this.previousElementSibling.checked=!this.previousElementSibling.checked;this.style.background=this.previousElementSibling.checked?\'#C04365\':\'#ccc\';this.querySelector(\'span\').style.transform=this.previousElementSibling.checked?\'translateX(22px)\':\'translateX(0)\'"><span style="position:absolute;height:20px;width:20px;left:3px;bottom:3px;background:#fff;border-radius:50%;transition:0.3s;transform:'+(t.val?'translateX(22px)':'translateX(0)')+'"></span></span></label>';
      html += '</div>';
    });
    html += '</div>';
    // Escalation days
    html += '<div style="display:flex;gap:16px;margin-top:16px">';
    html += '<div class="form-group" style="flex:1"><label>Auto-Escalate to Director (days)</label><input type="number" id="sla-escalate-director" value="'+(sla.auto_escalate_to_director_days||3)+'" min="1" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>';
    html += '<div class="form-group" style="flex:1"><label>Auto-Escalate to COO (days)</label><input type="number" id="sla-escalate-coo" value="'+(sla.auto_escalate_to_coo_days||7)+'" min="1" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>';
    html += '</div></div>';

    // Action buttons
    html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:8px">';
    html += '<button class="btn btn-outline" onclick="resetSLASettings()">Reset to Defaults</button>';
    html += '<button class="btn btn-primary" onclick="saveSLASettings()">Save SLA Settings</button>';
    html += '</div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

async function saveSLASettings() {
  const priorities = {};
  ['critical','high','medium','low'].forEach(p => {
    priorities[p] = {
      response_hours: parseFloat(document.getElementById('sla-'+p+'-response').value)||0,
      resolution_hours: parseFloat(document.getElementById('sla-'+p+'-resolution').value)||0,
      escalation_days: parseInt(document.getElementById('sla-'+p+'-escalation').value)||1
    };
  });
  const body = {
    priorities,
    escalation_enabled: document.getElementById('sla-escalation-enabled').checked,
    require_store_confirmation: document.getElementById('sla-store-confirmation').checked,
    notify_on_sla_breach: document.getElementById('sla-notify-breach').checked,
    notify_on_escalation: document.getElementById('sla-notify-escalation').checked,
    auto_escalate_to_director_days: parseInt(document.getElementById('sla-escalate-director').value)||3,
    auto_escalate_to_coo_days: parseInt(document.getElementById('sla-escalate-coo').value)||7
  };
  try {
    const res = await fetch(API+'/settings/sla',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.ok) alert('SLA settings saved successfully!');
    else { const d=await res.json(); alert('Error: '+(d.detail||'Save failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function resetSLASettings() {
  if(!confirm('Reset SLA settings to defaults?')) return;
  try {
    const res = await fetch(API+'/settings/sla/reset',{method:'POST'});
    if(res.ok) { alert('SLA settings reset!'); navigate('helpdesk-settings'); }
    else alert('Error resetting SLA');
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== SOP MANAGEMENT ====================
async function renderSOPManagement(c) {
  c.innerHTML = '<div class="card"><h3>Loading SOPs...</h3></div>';
  try {
    const res = await fetch(API+'/sops');
    const sops = await res.json();
    const statusColors = {draft:'#6B7280',published:'#4CAF50',pending_approval:'#FF9800',approved:'#2196F3',rejected:'#EF4444'};
    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
    html += '<h3 style="margin:0">Standard Operating Procedures ('+sops.length+')</h3>';
    html += '<div style="display:flex;gap:8px"><button class="btn" data-testid="ai-sop-btn" style="background:linear-gradient(135deg,#4361ee,#7c3aed);color:#fff;padding:8px 16px;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600" onclick="showAISOPGenerator()"><i class="fa fa-magic" style="margin-right:4px"></i>AI Generate SOP</button>';
    html += '<button class="btn btn-primary" onclick="showCreateSOPModal()">+ Create Manual SOP</button></div></div>';

    if(sops.length === 0) {
      html += '<p style="text-align:center;padding:30px;color:#999">No SOPs created yet. Click "Create New SOP" to get started.</p>';
    } else {
      html += '<table><tr><th>SOP Code</th><th>Title</th><th>Department</th><th>Version</th><th>Status</th><th>Steps</th><th>Daily?</th><th>Actions</th></tr>';
      sops.forEach(s => {
        const st = (s.status||'draft').replace(/_/g,' ').toUpperCase();
        const stColor = statusColors[s.status]||'#999';
        html += '<tr><td><strong>'+s.sop_code+'</strong></td>';
        html += '<td>'+s.title+'</td>';
        html += '<td>'+(s.department||'-')+'</td>';
        html += '<td style="text-align:center">'+(s.version||1)+'</td>';
        html += '<td><span style="background:'+stColor+';color:#fff;padding:2px 8px;border-radius:4px;font-size:11px">'+st+'</span></td>';
        html += '<td style="text-align:center">'+(s.steps?s.steps.length:0)+'</td>';
        html += '<td style="text-align:center">'+(s.requires_daily_checklist?'<span style="color:#4CAF50;font-weight:bold">Yes</span>':'<span style="color:#999">No</span>')+'</td>';
        html += '<td><button class="btn btn-info" style="padding:4px 10px;font-size:11px" onclick="viewSOP(\''+s.sop_code+'\')">View</button> ';
        if(s.requires_daily_checklist) html += '<button class="btn" style="padding:4px 10px;font-size:11px;background:#6366F1;color:#fff" onclick="showTimeWindowModal(\''+s.sop_code+'\')">Time Windows</button> ';
        if(s.status==='draft') html += '<button class="btn btn-success" style="padding:4px 10px;font-size:11px" onclick="submitSOPApproval(\''+s.sop_code+'\')">Submit</button> ';
        html += '<button class="btn" style="padding:4px 10px;font-size:11px;background:#EF4444;color:#fff" onclick="deleteSOP(\''+s.sop_code+'\')">Delete</button>';
        html += '</td></tr>';
      });
      html += '</table>';
    }
    html += '</div>';

    // Assignment Matrix
    try {
      const matRes = await fetch(API+'/sops/assignment-matrix');
      const matrix = await matRes.json();
      if(matrix.length > 0) {
        html += '<div class="card"><h3>SOP Assignment Matrix</h3>';
        html += '<table><tr><th>SOP</th><th>Assigned Designations</th><th>Assigned Branches</th></tr>';
        matrix.forEach(m => {
          html += '<tr><td><strong>'+m.sop_code+'</strong><br><span style="font-size:11px;color:#999">'+m.title+'</span></td>';
          html += '<td>'+(m.designations_applicable||[]).join(', ')||'-'+'</td>';
          html += '<td>'+(m.branches_applicable||[]).join(', ')||'All Branches'+'</td></tr>';
        });
        html += '</table></div>';
      }
    } catch(e) {}

    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

async function viewSOP(code) {
  try {
    const res = await fetch(API+'/sops/'+code);
    const sop = await res.json();
    let details = '<strong>'+sop.title+'</strong> ('+sop.sop_code+')\n\n';
    details += 'Department: '+(sop.department||'-')+'\n';
    details += 'Version: '+(sop.version||1)+'\n';
    details += 'Status: '+(sop.status||'draft')+'\n\n';
    if(sop.steps && sop.steps.length) {
      details += 'Steps:\n';
      sop.steps.forEach((s,i) => { details += (i+1)+'. '+s.title+'\n   '+s.description+'\n'; });
    }
    if(sop.description) details += '\nDescription: '+sop.description;
    alert(details);
  } catch(e) { alert('Error loading SOP: '+e.message); }
}

async function deleteSOP(code) {
  if(!confirm('Delete SOP '+code+'? This cannot be undone.')) return;
  try {
    const res = await fetch(API+'/sops/'+code,{method:'DELETE'});
    if(res.ok) { alert('SOP deleted'); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Delete failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function submitSOPApproval(code) {
  if(!confirm('Submit SOP '+code+' for approval?')) return;
  try {
    const res = await fetch(API+'/sops/submit-for-approval',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sop_code:code,submitted_by:currentUser.employee_id||'superadmin'})});
    if(res.ok) { alert('SOP submitted for approval!'); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Submit failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

window._sopSteps = [];

function showCreateSOPModal() {
  window._sopSteps = [];
  const categories = ['store_operations','sales','inventory','security','finance','hr','customer_service','maintenance'];
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
  html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px"><h3 style="margin:0">Create New SOP</h3><button onclick="closeSOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
  
  html += '<h4 style="color:#C04365;margin:12px 0 8px">SOP Details</h4>';
  html += '<div class="form-row"><div class="form-group"><label>SOP Code *</label><input id="sop-code" placeholder="e.g. SOP-IT-001"></div><div class="form-group" style="flex:2"><label>Title *</label><input id="sop-title" placeholder="e.g. Daily Store Opening Procedure"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Category *</label><select id="sop-category">'+categories.map(c=>'<option value="'+c+'">'+c.replace(/_/g,' ').replace(/\b\w/g,l=>l.toUpperCase())+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Department *</label><input id="sop-dept" placeholder="e.g. Operations"></div>';
  html += '<div class="form-group"><label>Version</label><input id="sop-version" value="1.0"></div></div>';
  html += '<div class="form-group"><label>Description *</label><textarea id="sop-desc" rows="3" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px" placeholder="Describe the purpose and scope of this SOP"></textarea></div>';
  
  html += '<div class="form-row"><div class="form-group"><label>Country Scope</label><select id="sop-country"><option value="Global">Global</option><option value="UAE">UAE</option><option value="India">India</option></select></div>';
  html += '<div class="form-group"><label>Daily Checklist?</label><select id="sop-checklist"><option value="false">No</option><option value="true">Yes - Require daily completion</option></select></div></div>';
  
  html += '<div class="form-group"><label>Applicable Designations (comma-separated)</label><input id="sop-designations" placeholder="e.g. Store Manager, Sales Executive, Cashier"></div>';
  
  // Steps
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Steps <button class="btn btn-primary" style="padding:4px 12px;font-size:12px;margin-left:8px" onclick="addSOPStep()">+ Add Step</button></h4>';
  html += '<div id="sop-steps-list"><p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No steps added yet.</p></div>';
  
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
  html += '<button class="btn btn-outline" onclick="closeSOPModal()">Cancel</button>';
  html += '<button class="btn btn-outline" onclick="submitSOP(\'draft\')">Save as Draft</button>';
  html += '<button class="btn btn-primary" onclick="submitSOP(\'active\')">Create & Activate</button></div>';
  html += '</div></div>';
  
  // Check if there's a modal area, create one if not
  let area = document.getElementById('sop-modal-area');
  if(!area) { area = document.createElement('div'); area.id='sop-modal-area'; document.body.appendChild(area); }
  area.innerHTML = html;
}

function addSOPStep() {
  const idx = window._sopSteps.length;
  window._sopSteps.push({step_no:idx+1,step_title:'',step_description:''});
  renderSOPSteps();
}

function removeSOPStep(idx) {
  window._sopSteps.splice(idx, 1);
  window._sopSteps.forEach((s,i) => s.step_no = i+1);
  renderSOPSteps();
}

function renderSOPSteps() {
  const list = document.getElementById('sop-steps-list');
  if(window._sopSteps.length === 0) { list.innerHTML = '<p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No steps added yet.</p>'; return; }
  let html = '';
  window._sopSteps.forEach((s, idx) => {
    html += '<div style="background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px;padding:12px;margin-bottom:8px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><strong style="color:#C04365">Step '+(idx+1)+'</strong><button onclick="removeSOPStep('+idx+')" style="background:#EF4444;color:#fff;border:none;border-radius:4px;padding:2px 8px;cursor:pointer;font-size:11px">Remove</button></div>';
    html += '<div class="form-group" style="margin-bottom:6px"><input id="ss-title-'+idx+'" value="'+s.step_title.replace(/"/g,'&quot;')+'" placeholder="Step title *" style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px" onchange="window._sopSteps['+idx+'].step_title=this.value"></div>';
    html += '<div class="form-group" style="margin-bottom:0"><textarea id="ss-desc-'+idx+'" rows="2" placeholder="Step description..." style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px" onchange="window._sopSteps['+idx+'].step_description=this.value">'+s.step_description+'</textarea></div>';
    html += '</div>';
  });
  list.innerHTML = html;
}

async function submitSOP(status) {
  const code = document.getElementById('sop-code').value;
  const title = document.getElementById('sop-title').value;
  const desc = document.getElementById('sop-desc').value;
  if(!code||!title||!desc) { alert('SOP Code, Title, and Description are required'); return; }
  
  // Sync step values
  window._sopSteps.forEach((s, idx) => {
    const tEl = document.getElementById('ss-title-'+idx);
    const dEl = document.getElementById('ss-desc-'+idx);
    if(tEl) s.step_title = tEl.value;
    if(dEl) s.step_description = dEl.value;
  });
  
  const designations = document.getElementById('sop-designations').value.split(',').map(s=>s.trim()).filter(Boolean);
  
  const body = {
    sop_code: code,
    title: title,
    description: desc,
    category: document.getElementById('sop-category').value,
    department: document.getElementById('sop-dept').value,
    version: document.getElementById('sop-version').value || '1.0',
    country_scope: document.getElementById('sop-country').value,
    requires_daily_checklist: document.getElementById('sop-checklist').value === 'true',
    designations_applicable: designations,
    steps: window._sopSteps,
    status: status,
    created_by: currentUser.employee_id || 'superadmin',
  };
  
  try {
    const res = await fetch(API+'/sops',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.ok) { alert('SOP '+(status==='active'?'created & activated':'saved as draft')+'!'); closeSOPModal(); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function closeSOPModal() { const a=document.getElementById('sop-modal-area'); if(a) a.innerHTML=''; window._sopSteps=[]; }

// ==================== AI SOP GENERATOR ====================

function showAISOPGenerator() {
  const categories = ['store_operations','sales','inventory','security','finance','hr','customer_service','quality','maintenance'];
  let html = '<div id="ai-sop-modal" style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px;display:flex;align-items:flex-start;justify-content:center">';
  html += '<div style="max-width:700px;width:100%;margin:30px auto;background:#fff;border-radius:12px;padding:28px;box-shadow:0 20px 60px rgba(0,0,0,0.3)">';

  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">';
  html += '<div><h3 style="margin:0;color:#1a1a2e;font-size:18px">AI SOP Generator</h3>';
  html += '<p style="margin:4px 0 0;font-size:12px;color:#888">Powered by GPT-5.2 &bull; Describe what you need and AI will create a professional SOP</p></div>';
  html += '<button onclick="closeAISOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer;color:#888">&times;</button>';
  html += '</div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Topic / Description *</label>';
  html += '<textarea id="ai-sop-topic" rows="4" data-testid="ai-sop-topic" style="width:100%;padding:10px;border:1px solid #ccc;border-radius:8px;font-size:13px;resize:vertical" placeholder="Describe the SOP you want to create...\n\nExample: Store closing procedure for jewellery showroom including safe locking, inventory verification, and handover checklist"></textarea></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="ai-sop-cat" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px">';
  categories.forEach(c => { html += '<option value="'+c+'">'+c.replace(/_/g,' ').replace(/\b\w/g,l=>l.toUpperCase())+'</option>'; });
  html += '</select></div>';

  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Department</label>';
  html += '<input id="ai-sop-dept" value="Retail Operations" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px"></div>';

  html += '<div style="flex:0.7"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Detail Level</label>';
  html += '<select id="ai-sop-detail" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px">';
  html += '<option value="brief">Brief (3-5 steps)</option>';
  html += '<option value="standard" selected>Standard (5-10 steps)</option>';
  html += '<option value="detailed">Detailed (8-15 steps)</option>';
  html += '</select></div></div>';

  html += '<div style="text-align:right;margin-top:16px">';
  html += '<button onclick="closeAISOPModal()" style="padding:10px 20px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:13px;margin-right:8px">Cancel</button>';
  html += '<button onclick="generateAISOP()" data-testid="ai-sop-generate-btn" style="padding:10px 24px;background:linear-gradient(135deg,#4361ee,#7c3aed);color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600"><i class="fa fa-magic" style="margin-right:6px"></i>Generate SOP</button>';
  html += '</div>';

  // Result area
  html += '<div id="ai-sop-result" style="margin-top:16px"></div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

function closeAISOPModal() { const m=document.getElementById('ai-sop-modal'); if(m) m.remove(); }

async function generateAISOP() {
  const topic = document.getElementById('ai-sop-topic').value.trim();
  if (!topic || topic.length < 5) { alert('Please describe the SOP topic (at least 5 characters)'); return; }

  const resultDiv = document.getElementById('ai-sop-result');
  resultDiv.innerHTML = '<div style="text-align:center;padding:24px;background:#f8f9fa;border-radius:8px;margin-top:16px"><i class="fa fa-spinner fa-spin" style="font-size:24px;color:#4361ee;margin-bottom:8px"></i><p style="color:#555;font-size:13px;margin:8px 0 0">Generating SOP with AI... This may take 15-30 seconds.</p></div>';

  try {
    const body = {
      topic: topic,
      category: document.getElementById('ai-sop-cat').value,
      department: document.getElementById('ai-sop-dept').value,
      detail_level: document.getElementById('ai-sop-detail').value,
      created_by: currentUser?.employee_id || 'superadmin'
    };

    const res = await fetch(API + '/sops/ai-generate-from-text', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });

    const data = await res.json();

    if (!res.ok || !data.success) {
      resultDiv.innerHTML = '<div style="padding:14px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px;color:#b91c1c;font-size:13px"><i class="fa fa-exclamation-circle" style="margin-right:6px"></i>' + (data.detail || data.message || 'Generation failed') + '</div>';
      return;
    }

    const sop = data.sop_draft;
    window._aiSopDraft = sop;

    let html = '<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:10px;padding:18px;margin-top:16px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">';
    html += '<span style="font-size:14px;font-weight:700;color:#166534"><i class="fa fa-check-circle" style="margin-right:6px"></i>SOP Generated Successfully</span>';
    html += '<span style="font-size:11px;color:#888">Code: ' + sop.sop_code + '</span>';
    html += '</div>';

    html += '<div style="background:#fff;border-radius:8px;padding:14px;margin-bottom:12px">';
    html += '<h4 style="margin:0 0 6px;color:#1a1a2e;font-size:15px">' + sop.title + '</h4>';
    html += '<p style="margin:0 0 10px;color:#666;font-size:12px">' + sop.description + '</p>';

    if (sop.steps && sop.steps.length > 0) {
      html += '<div style="margin-top:10px">';
      sop.steps.forEach((s, i) => {
        html += '<div style="display:flex;gap:10px;margin-bottom:8px;padding:8px;background:' + (i%2===0?'#f8f9fa':'#fff') + ';border-radius:6px">';
        html += '<div style="min-width:28px;height:28px;background:#4361ee;color:#fff;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700">' + s.step_no + '</div>';
        html += '<div><div style="font-weight:600;font-size:13px;color:#1a1a2e">' + s.step_title + '</div>';
        html += '<div style="font-size:12px;color:#555;margin-top:2px">' + (s.step_description || '').substring(0, 150) + (s.step_description && s.step_description.length > 150 ? '...' : '') + '</div></div>';
        html += '</div>';
      });
      html += '</div>';
    }

    // AI Metadata
    const meta = sop.ai_metadata || {};
    if (meta.estimated_time || (meta.key_points && meta.key_points.length)) {
      html += '<div style="margin-top:10px;padding-top:10px;border-top:1px solid #e0e0e0;font-size:11px;color:#666">';
      if (meta.estimated_time) html += '<span style="margin-right:12px"><strong>Est. Time:</strong> ' + meta.estimated_time + '</span>';
      html += '<strong>Roles:</strong> ' + (sop.roles_applicable || []).join(', ');
      html += '</div>';
    }
    html += '</div>';

    // Actions
    html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">';
    html += '<button onclick="generateAISOP()" style="padding:8px 16px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px"><i class="fa fa-refresh" style="margin-right:4px"></i>Regenerate</button>';
    html += '<button onclick="saveAISOP(\'draft\')" data-testid="ai-sop-save-draft-btn" style="padding:8px 16px;background:#6B7280;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save as Draft</button>';
    html += '<button onclick="saveAISOP(\'published\')" data-testid="ai-sop-publish-btn" style="padding:8px 16px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save & Publish</button>';
    html += '</div></div>';

    resultDiv.innerHTML = html;

  } catch(e) {
    resultDiv.innerHTML = '<div style="padding:14px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px;color:#b91c1c;font-size:13px"><i class="fa fa-exclamation-circle" style="margin-right:6px"></i>Error: ' + e.message + '</div>';
  }
}

async function saveAISOP(status) {
  if (!window._aiSopDraft) { alert('No SOP to save'); return; }

  const sop = { ...window._aiSopDraft, status: status };
  try {
    const res = await fetch(API + '/sops/ai-save', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(sop)
    });
    if (!res.ok) {
      const d = await res.json();
      alert('Error: ' + (d.detail || 'Save failed'));
      return;
    }
    alert('SOP saved as ' + status + '!');
    closeAISOPModal();
    navigate('sop-management');
  } catch(e) { alert('Error: ' + e.message); }
}

// ==================== TIME WINDOWS CONFIGURATION ====================
async function showTimeWindowModal(sopCode) {
  let area = document.getElementById('sop-modal-area');
  if(!area) { area = document.createElement('div'); area.id='sop-modal-area'; document.body.appendChild(area); }
  area.innerHTML = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center;padding:20px"><div style="background:#fff;border-radius:12px;padding:24px;max-width:800px;width:100%;max-height:80vh;overflow-y:auto"><p style="text-align:center;color:#999">Loading SOP steps...</p></div></div>';

  try {
    const [sopRes, twRes] = await Promise.all([
      fetch(API+'/sops/'+sopCode),
      fetch(API+'/sops/'+sopCode+'/time-windows')
    ]);
    const sop = await sopRes.json();
    const twData = await twRes.json();
    const windows = twData.time_windows || [];
    const twMap = {};
    windows.forEach(w => { twMap[w.step_no] = w; });

    let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
    html += '<div style="max-width:800px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0;color:#C04365">Time Windows - '+sop.title+'</h3><button onclick="closeSOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Configure when each step must be completed (UAE Time, 24h format). Tasks completed outside the window will be flagged.</p>';

    if(!sop.steps || sop.steps.length === 0) {
      html += '<p style="color:#999;text-align:center;padding:20px">No steps defined for this SOP.</p>';
    } else {
      html += '<table style="width:100%"><tr><th>Step</th><th>Title</th><th>Start Time</th><th>End Time</th><th>Strict?</th></tr>';
      sop.steps.forEach((step, idx) => {
        const tw = twMap[step.step_no] || {};
        html += '<tr>';
        html += '<td style="text-align:center;font-weight:bold;color:#C04365">'+step.step_no+'</td>';
        html += '<td>'+step.step_title+'<br><span style="font-size:11px;color:#999">'+step.step_description.substring(0,60)+'...</span></td>';
        html += '<td><input type="time" id="tw-start-'+step.step_no+'" value="'+(tw.start_time||'')+'" style="padding:6px;border:1px solid #F0D4DB;border-radius:6px;width:100%"></td>';
        html += '<td><input type="time" id="tw-end-'+step.step_no+'" value="'+(tw.end_time||'')+'" style="padding:6px;border:1px solid #F0D4DB;border-radius:6px;width:100%"></td>';
        html += '<td style="text-align:center"><input type="checkbox" id="tw-strict-'+step.step_no+'" '+(tw.is_strict !== false ? 'checked' : '')+'></td>';
        html += '</tr>';
      });
      html += '</table>';
    }

    html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
    html += '<button class="btn btn-outline" onclick="closeSOPModal()">Cancel</button>';
    html += '<button class="btn btn-primary" onclick="saveTimeWindows(\''+sopCode+'\','+(sop.steps?sop.steps.length:0)+')">Save Time Windows</button>';
    html += '</div></div></div>';

    area.innerHTML = html;
  } catch(e) {
    area.innerHTML = '';
    alert('Error loading SOP: '+e.message);
  }
}

async function saveTimeWindows(sopCode, stepCount) {
  const timeWindows = [];
  for(let i = 1; i <= stepCount; i++) {
    const startEl = document.getElementById('tw-start-'+i);
    const endEl = document.getElementById('tw-end-'+i);
    const strictEl = document.getElementById('tw-strict-'+i);
    if(startEl && endEl) {
      timeWindows.push({
        step_no: i,
        start_time: startEl.value || '',
        end_time: endEl.value || '',
        is_strict: strictEl ? strictEl.checked : true
      });
    }
  }

  try {
    const res = await fetch(API+'/sops/time-windows/bulk', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({sop_code: sopCode, time_windows: timeWindows})
    });
    if(res.ok) {
      const data = await res.json();
      alert('Time windows saved! ('+data.count+' steps updated)');
      closeSOPModal();
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail||'Save failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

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
  ];
  const allActions = ['view','add','update','delete','publish'];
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
  const allModules = ['user_management','roles_permissions','employees','departments','branches','attendance','forms','form_assignments','responses','appraisals','incentives','helpdesk','sop','sales_dashboard','sales_reports','task_management'];
  const allActions = ['view','add','update','delete','publish'];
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
  {key:'hr_team',label:'HR & Team',rbac:'employees',actions:['view','add','update','delete']},
  {key:'sop',label:'SOP',rbac:'sop',actions:['view','add','update','delete']},
  {key:'incentives',label:'Incentives',rbac:'incentives',actions:['view','add','update','approve','export']},
  {key:'attendance',label:'Attendance',rbac:'attendance',actions:['view','add','update']},
  {key:'tasks',label:'Tasks',rbac:'task_management',actions:['view','add','update','delete','assign']},
  {key:'tickets',label:'Helpdesk',rbac:'helpdesk',actions:['view','add','update','assign']},
  {key:'appraisals',label:'Appraisals',rbac:'appraisals',actions:['view','add','update','approve']},
  {key:'quarterly',label:'Quarterly',rbac:'quarterly',actions:['view','approve']},
  {key:'workflows',label:'Workflows',rbac:'workflows',actions:['view','add','update']},
  {key:'reports',label:'Reports',rbac:'sales_reports',actions:['view','export']},
  {key:'incidents',label:'Incidents',rbac:'incidents',actions:['view','add','update']}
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


// ==================== AUDIT LOG ====================
async function renderAuditLog(c) {
  c.innerHTML = '<div class="card"><h3>Loading Audit & Login Reports...</h3></div>';
  try {
    const [logRes, reportRes] = await Promise.all([
      fetch(API+'/audit-log?limit=200'),
      fetch(API+'/audit-log/login-report?days=30')
    ]);
    const logs = await logRes.json();
    const report = await reportRes.json();
    const actionColors = {login:'#10B981',login_failed:'#EF4444',screenshot_attempt:'#F97316',ticket_created:'#3B82F6',form_submitted:'#8B5CF6',document_uploaded:'#06B6D4'};
    
    // Summary Cards
    let html = '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:20px">';
    html += '<div class="card" style="text-align:center;margin:0"><h2 style="color:#10B981;margin:0">'+report.total_logins+'</h2><p style="margin:4px 0 0;color:#666;font-size:13px">Successful Logins (30d)</p></div>';
    html += '<div class="card" style="text-align:center;margin:0"><h2 style="color:#EF4444;margin:0">'+report.total_failed+'</h2><p style="margin:4px 0 0;color:#666;font-size:13px">Failed Login Attempts</p></div>';
    html += '<div class="card" style="text-align:center;margin:0"><h2 style="color:#F97316;margin:0">'+report.total_screenshot_attempts+'</h2><p style="margin:4px 0 0;color:#666;font-size:13px">Screenshot Attempts</p></div>';
    html += '<div class="card" style="text-align:center;margin:0"><h2 style="color:#3B82F6;margin:0">'+Object.keys(report.employee_stats).length+'</h2><p style="margin:4px 0 0;color:#666;font-size:13px">Active Users</p></div>';
    html += '</div>';
    
    // Employee Login Summary Table
    html += '<div class="card"><h3>Employee Login Summary (Last 30 Days)</h3>';
    const stats = report.employee_stats;
    const entries = Object.entries(stats).sort((a,b) => b[1].logins - a[1].logins);
    if(entries.length > 0) {
      html += '<table><tr><th>Employee ID</th><th>Successful Logins</th><th>Failed Attempts</th><th>Last Login</th><th>Location</th><th>IP Addresses</th></tr>';
      entries.forEach(([eid, s]) => {
        const lastLogin = s.last_login ? new Date(s.last_login).toLocaleString() : '-';
        const failColor = s.failed > 3 ? '#EF4444' : '#666';
        html += '<tr><td><strong>'+eid+'</strong></td>';
        html += '<td style="text-align:center;color:#10B981;font-weight:600">'+s.logins+'</td>';
        html += '<td style="text-align:center;color:'+failColor+';font-weight:600">'+s.failed+(s.failed>3?' !!':'')+'</td>';
        html += '<td style="font-size:12px">'+lastLogin+'</td>';
        html += '<td style="font-size:12px">'+(s.last_city||'-')+', '+(s.last_country||'-')+'</td>';
        html += '<td style="font-size:11px;color:#999">'+s.ips.join(', ')+'</td></tr>';
      });
      html += '</table>';
    } else {
      html += '<p style="text-align:center;padding:20px;color:#999">No login data yet. Activity will appear once users start logging in.</p>';
    }
    html += '</div>';

    // Screenshot Attempts
    if(report.screenshot_attempts && report.screenshot_attempts.length > 0) {
      html += '<div class="card"><h3 style="color:#F97316">Screenshot Attempts ('+report.screenshot_attempts.length+')</h3>';
      html += '<table><tr><th>Timestamp</th><th>Employee</th><th>Details</th><th>Location</th><th>IP</th></tr>';
      report.screenshot_attempts.forEach(s => {
        const hasLoc = s.latitude && s.longitude;
        const locText = s.city ? s.city+(s.country?', '+s.country:'') : (hasLoc ? s.latitude.toFixed(3)+', '+s.longitude.toFixed(3) : '-');
        const mapLink = hasLoc ? ' <a href="https://maps.google.com/?q='+s.latitude+','+s.longitude+'" target="_blank" style="color:#3B82F6;font-size:11px">Map</a>' : '';
        html += '<tr style="background:#FEF2F2"><td style="font-size:12px">'+(s.timestamp?new Date(s.timestamp).toLocaleString():'-')+'</td>';
        html += '<td><strong>'+s.employee_id+'</strong></td>';
        html += '<td>'+(s.details||'-')+'</td>';
        html += '<td style="font-size:12px">'+locText+mapLink+'</td>';
        html += '<td style="font-size:11px">'+(s.ip_address||'-')+'</td></tr>';
      });
      html += '</table></div>';
    }

    // Full Activity Log
    html += '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">';
    html += '<h3 style="margin:0">Full Activity Log ('+logs.length+' entries)</h3>';
    html += '<button class="btn btn-outline" onclick="navigate(\'audit-log\')">Refresh</button></div>';
    if(logs.length === 0) {
      html += '<p style="text-align:center;padding:20px;color:#999">No activity logged yet.</p>';
    } else {
      html += '<table><tr><th>Timestamp</th><th>Employee</th><th>Action</th><th>Details</th><th>Location</th><th>IP</th></tr>';
      logs.forEach(l => {
        const ts = l.timestamp ? new Date(l.timestamp).toLocaleString() : '-';
        const action = (l.action||'').replace(/_/g,' ').toUpperCase();
        const color = actionColors[l.action] || '#6B7280';
        const hasLoc = l.latitude && l.longitude;
        const locText = l.city ? l.city+(l.country?', '+l.country:'') : (hasLoc ? l.latitude.toFixed(3)+', '+l.longitude.toFixed(3) : '-');
        const mapLink = hasLoc ? ' <a href="https://maps.google.com/?q='+l.latitude+','+l.longitude+'" target="_blank" style="color:#3B82F6;font-size:11px">Map</a>' : '';
        html += '<tr><td style="font-size:12px;white-space:nowrap">'+ts+'</td>';
        html += '<td><strong>'+l.employee_id+'</strong></td>';
        html += '<td><span style="background:'+color+';color:#fff;padding:2px 8px;border-radius:4px;font-size:11px">'+action+'</span></td>';
        html += '<td style="font-size:13px">'+(l.details||'-')+'</td>';
        html += '<td style="font-size:12px">'+locText+mapLink+'</td>';
        html += '<td style="font-size:11px">'+(l.ip_address||'-')+'</td></tr>';
      });
      html += '</table>';
    }
    html += '</div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

// Init
if (checkAuth()) {
  renderPage('dashboard');
}


// ========== TICKET CATEGORIES MANAGEMENT ==========
async function renderTicketCategoriesMgmt(c) {
  c.innerHTML = '<div class="card"><h3>Loading Ticket Categories...</h3></div>';
  try {
    const res = await fetch(API+'/ticket-categories-all');
    const categories = await res.json();
    let html = '<div class="card"><h3 style="color:#C04365;margin:0 0 8px">Ticket Categories Management</h3>';
    html += '<p style="color:#666;margin-bottom:16px">Add, edit, or deactivate ticket categories and their issue types. Changes apply immediately to the mobile app.</p>';
    html += '<button class="btn btn-primary" onclick="showAddCategoryForm()" style="margin-bottom:20px">+ Add New Category</button>';
    html += '<div id="add-category-form-area"></div>';
    html += '<div id="categories-list">';
    
    for (const cat of categories) {
      const active = cat.is_active !== false;
      const typeCount = (cat.types||[]).length;
      html += '<div class="card" style="margin:12px 0;border-left:4px solid '+(active?cat.color:'#ccc')+';opacity:'+(active?'1':'0.6')+'">';
      html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">';
      html += '<div><strong style="font-size:16px;color:'+(active?cat.color:'#999')+'">'+cat.name+'</strong>';
      html += ' <span style="color:#888;font-size:12px">('+cat.category_id+')</span>';
      if(!active) html += ' <span style="background:#EF4444;color:#fff;padding:2px 8px;border-radius:4px;font-size:11px;margin-left:8px">INACTIVE</span>';
      html += '</div>';
      html += '<div style="display:flex;gap:8px">';
      html += '<button class="btn" style="background:#3B82F6;color:#fff;padding:4px 12px;font-size:12px" onclick="editCategory(\''+cat.category_id+'\')">Edit</button>';
      if(active) html += '<button class="btn" style="background:#EF4444;color:#fff;padding:4px 12px;font-size:12px" onclick="deactivateCategory(\''+cat.category_id+'\')">Deactivate</button>';
      else html += '<button class="btn" style="background:#10B981;color:#fff;padding:4px 12px;font-size:12px" onclick="reactivateCategory(\''+cat.category_id+'\')">Reactivate</button>';
      html += '</div></div>';
      html += '<div style="color:#666;font-size:13px;margin-bottom:8px">'+cat.description+'</div>';
      html += '<div style="color:#888;font-size:12px">Routes to: <strong>'+cat.routes_to+'</strong> | Icon: '+cat.icon+' | '+typeCount+' issue types</div>';
      
      // Show types in a compact table
      if(typeCount > 0) {
        html += '<details style="margin-top:8px"><summary style="cursor:pointer;color:#C04365;font-size:13px">View Issue Types ('+typeCount+')</summary>';
        html += '<table style="width:100%;margin-top:8px;font-size:12px;border-collapse:collapse"><tr style="background:#f9f9f9"><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Code</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Name</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Priority</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">SLA (hrs)</th></tr>';
        for(const t of cat.types) {
          const pColor = {critical:'#EF4444',high:'#F97316',medium:'#EAB308',low:'#3B82F6'}[t.priority]||'#666';
          html += '<tr><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.code+'</td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.name+'</td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0"><span style="color:'+pColor+';font-weight:600">'+t.priority+'</span></td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.sla_hours+'</td></tr>';
        }
        html += '</table></details>';
      }
      html += '</div>';
    }
    html += '</div></div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card" style="color:red">Error loading categories: '+e.message+'</div>'; }
}

window._editCatData = null;

function showAddCategoryForm() {
  const area = document.getElementById('add-category-form-area');
  area.innerHTML = '<div class="card" style="border:2px solid #C04365;margin-bottom:16px">'+
    '<h4 style="color:#C04365;margin:0 0 12px">Add New Category</h4>'+
    '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'+
    '<div class="form-group"><label>Category ID (lowercase, underscores)</label><input type="text" id="new-cat-id" placeholder="e.g. security" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Display Name</label><input type="text" id="new-cat-name" placeholder="e.g. Security" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Icon (Ionicons name)</label><input type="text" id="new-cat-icon" value="help-circle-outline" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Color (hex)</label><input type="color" id="new-cat-color" value="#607D8B" style="width:60px;height:36px;border:none;cursor:pointer"></div>'+
    '<div class="form-group" style="grid-column:1/3"><label>Description</label><input type="text" id="new-cat-desc" placeholder="Brief description" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Routes To (department)</label><input type="text" id="new-cat-routes" value="general" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '</div>'+
    '<h4 style="margin:16px 0 8px">Issue Types</h4>'+
    '<div id="new-cat-types"></div>'+
    '<button class="btn" style="background:#3B82F6;color:#fff;margin:8px 4px 0 0" onclick="addTypeRow(\'new-cat-types\')">+ Add Issue Type</button>'+
    '<div style="text-align:right;margin-top:16px">'+
    '<button class="btn btn-outline" onclick="document.getElementById(\'add-category-form-area\').innerHTML=\'\'">Cancel</button> '+
    '<button class="btn btn-primary" onclick="saveNewCategory()">Save Category</button>'+
    '</div></div>';
}

function addTypeRow(containerId) {
  const container = document.getElementById(containerId);
  const idx = container.children.length;
  const row = document.createElement('div');
  row.style.cssText = 'display:grid;grid-template-columns:100px 1fr 120px 80px 40px;gap:8px;margin-bottom:6px;align-items:center';
  row.innerHTML = '<input type="text" class="type-code" placeholder="Code" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
    '<input type="text" class="type-name" placeholder="Issue name" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
    '<select class="type-priority" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px"><option value="critical">Critical</option><option value="high">High</option><option value="medium" selected>Medium</option><option value="low">Low</option></select>'+
    '<input type="number" class="type-sla" value="24" min="1" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
    '<button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:4px;cursor:pointer;padding:4px 8px">X</button>';
  container.appendChild(row);
}

function collectTypes(containerId) {
  const container = document.getElementById(containerId);
  const types = [];
  for(const row of container.children) {
    const code = row.querySelector('.type-code')?.value?.trim();
    const name = row.querySelector('.type-name')?.value?.trim();
    const priority = row.querySelector('.type-priority')?.value;
    const sla = parseInt(row.querySelector('.type-sla')?.value)||24;
    if(code && name) types.push({code, name, priority, sla_hours: sla});
  }
  return types;
}

async function saveNewCategory() {
  const id = document.getElementById('new-cat-id').value.trim().toLowerCase().replace(/\s+/g,'_');
  const name = document.getElementById('new-cat-name').value.trim();
  if(!id || !name) { alert('Category ID and Name are required'); return; }
  const body = {
    category_id: id, name,
    icon: document.getElementById('new-cat-icon').value.trim(),
    color: document.getElementById('new-cat-color').value,
    description: document.getElementById('new-cat-desc').value.trim(),
    routes_to: document.getElementById('new-cat-routes').value.trim(),
    types: collectTypes('new-cat-types')
  };
  try {
    const res = await fetch(API+'/ticket-categories',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) { alert('Category created!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function editCategory(catId) {
  try {
    const res = await fetch(API+'/ticket-categories-all');
    const all = await res.json();
    const cat = all.find(c=>c.category_id===catId);
    if(!cat) { alert('Category not found'); return; }
    
    const area = document.getElementById('add-category-form-area');
    area.innerHTML = '<div class="card" style="border:2px solid #3B82F6;margin-bottom:16px">'+
      '<h4 style="color:#3B82F6;margin:0 0 12px">Edit Category: '+cat.name+'</h4>'+
      '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'+
      '<div class="form-group"><label>Display Name</label><input type="text" id="edit-cat-name" value="'+cat.name+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group"><label>Icon</label><input type="text" id="edit-cat-icon" value="'+cat.icon+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group"><label>Color</label><input type="color" id="edit-cat-color" value="'+cat.color+'" style="width:60px;height:36px;border:none"></div>'+
      '<div class="form-group"><label>Routes To</label><input type="text" id="edit-cat-routes" value="'+cat.routes_to+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group" style="grid-column:1/3"><label>Description</label><input type="text" id="edit-cat-desc" value="'+(cat.description||'')+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '</div>'+
      '<h4 style="margin:16px 0 8px">Issue Types</h4>'+
      '<div id="edit-cat-types"></div>'+
      '<button class="btn" style="background:#3B82F6;color:#fff;margin:8px 4px 0 0" onclick="addTypeRow(\'edit-cat-types\')">+ Add Issue Type</button>'+
      '<div style="text-align:right;margin-top:16px">'+
      '<button class="btn btn-outline" onclick="document.getElementById(\'add-category-form-area\').innerHTML=\'\'">Cancel</button> '+
      '<button class="btn btn-primary" onclick="saveEditCategory(\''+catId+'\')">Save Changes</button>'+
      '</div></div>';
    
    // Populate existing types
    const container = document.getElementById('edit-cat-types');
    for(const t of (cat.types||[])) {
      const row = document.createElement('div');
      row.style.cssText = 'display:grid;grid-template-columns:100px 1fr 120px 80px 40px;gap:8px;margin-bottom:6px;align-items:center';
      row.innerHTML = '<input type="text" class="type-code" value="'+t.code+'" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
        '<input type="text" class="type-name" value="'+t.name+'" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
        '<select class="type-priority" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px"><option value="critical"'+(t.priority==='critical'?' selected':'')+'>Critical</option><option value="high"'+(t.priority==='high'?' selected':'')+'>High</option><option value="medium"'+(t.priority==='medium'?' selected':'')+'>Medium</option><option value="low"'+(t.priority==='low'?' selected':'')+'>Low</option></select>'+
        '<input type="number" class="type-sla" value="'+t.sla_hours+'" min="1" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px">'+
        '<button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:4px;cursor:pointer;padding:4px 8px">X</button>';
      container.appendChild(row);
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function saveEditCategory(catId) {
  const body = {
    name: document.getElementById('edit-cat-name').value.trim(),
    icon: document.getElementById('edit-cat-icon').value.trim(),
    color: document.getElementById('edit-cat-color').value,
    description: document.getElementById('edit-cat-desc').value.trim(),
    routes_to: document.getElementById('edit-cat-routes').value.trim(),
    types: collectTypes('edit-cat-types')
  };
  try {
    const res = await fetch(API+'/ticket-categories/'+catId,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) { alert('Category updated!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function deactivateCategory(catId) {
  if(!confirm('Deactivate this category? It will be hidden from the ticket creation form.')) return;
  try {
    const res = await fetch(API+'/ticket-categories/'+catId,{method:'DELETE'});
    const data = await res.json();
    if(res.ok) { alert(data.message); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function reactivateCategory(catId) {
  try {
    const res = await fetch(API+'/ticket-categories/'+catId,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({is_active:true})});
    const data = await res.json();
    if(res.ok) { alert('Category reactivated!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}


// ========== TICKET ROUTING SETTINGS ==========
async function renderTicketRouting(c) {
  try {
    const [routingRes, usersRes, catsRes] = await Promise.all([
      fetch(API+'/ticket-routing-settings'), fetch(API+'/users'), fetch(API+'/ticket-categories')
    ]);
    const routing = await routingRes.json();
    const users = await usersRes.json();
    const categories = await catsRes.json();
    
    const catKeys = Object.keys(categories);
    
    let html = '<div class="card"><h3>Ticket Routing & Escalation Settings</h3>';
    html += '<p style="color:#666;margin-bottom:20px">Configure who receives tickets for each category. Set up multi-level escalation with automatic escalation timers.</p>';
    
    html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:20px;text-align:center">';
    html += '<div style="padding:12px;background:#DBEAFE;border-radius:8px"><strong style="color:#1D4ED8">Level 1</strong><br><span style="font-size:12px;color:#666">Immediate Assignment</span></div>';
    html += '<div style="padding:12px;background:#FEF3C7;border-radius:8px"><strong style="color:#92400E">Level 2</strong><br><span style="font-size:12px;color:#666">Escalation if unresolved</span></div>';
    html += '<div style="padding:12px;background:#FEE2E2;border-radius:8px"><strong style="color:#991B1B">Level 3</strong><br><span style="font-size:12px;color:#666">Final escalation</span></div>';
    html += '</div>';
    
    catKeys.forEach(catKey => {
      const cat = categories[catKey];
      const config = routing[catKey] || {};
      
      html += '<div style="border:1px solid #E5E7EB;border-radius:12px;padding:16px;margin-bottom:16px">';
      html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:12px"><div style="width:8px;height:8px;border-radius:50%;background:'+(cat.color||'#666')+'"></div><h4 style="margin:0;color:#333">'+cat.name+'</h4></div>';
      
      html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">';
      
      // Helper to build searchable combobox
      function buildSearchSelect(idPrefix, level, label, labelColor, selectedEid) {
        let s = '<div style="background:#F8FAFC;padding:12px;border-radius:8px">';
        s += '<label style="font-size:12px;font-weight:600;color:'+labelColor+';display:block;margin-bottom:6px">'+label+'</label>';
        s += '<div style="position:relative" class="search-select-wrap">';
        s += '<input type="text" class="search-select-input" id="'+idPrefix+'-search" autocomplete="off" placeholder="Search employee..." onfocus="openSearchSelect(\''+idPrefix+'\')" oninput="filterSearchSelect(\''+idPrefix+'\')" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box"';
        // Pre-fill with selected name
        const selUser = selectedEid ? users.find(x=>x.employee_id===selectedEid) : null;
        if(selUser) s += ' value="'+selUser.employee_id+' - '+selUser.name+'"';
        s += '>';
        s += '<input type="hidden" id="'+idPrefix+'" value="'+(selectedEid||'')+'">';
        s += '<div id="'+idPrefix+'-list" class="search-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:180px;overflow-y:auto;background:#fff;border:1px solid #ddd;border-radius:6px;z-index:50;margin-top:2px;box-shadow:0 4px 12px rgba(0,0,0,0.1)">';
        s += '<div class="ss-opt" data-value="" onclick="pickSearchSelect(\''+idPrefix+'\',\'\',\'-- Not Set --\')" style="padding:8px;cursor:pointer;font-size:12px;color:#999;border-bottom:1px solid #f0f0f0">-- Not Set --</div>';
        users.forEach(u => {
          s += '<div class="ss-opt" data-value="'+u.employee_id+'" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+'" onclick="pickSearchSelect(\''+idPrefix+'\',\''+u.employee_id+'\',\''+u.employee_id+' - '+(u.name||'Unknown').replace(/'/g,"\\'")+'\') " style="padding:8px;cursor:pointer;font-size:12px;border-bottom:1px solid #f0f0f0">'+u.employee_id+' - '+(u.name||'Unknown')+'</div>';
        });
        s += '</div></div>';
        return s;
      }
      
      // Level 1
      let l1Html = buildSearchSelect('route-'+catKey+'-l1', 'l1', 'Level 1 - First Assignee', '#1D4ED8', config.level_1?.employee_id);
      l1Html += '</div>';
      html += l1Html;
      
      // Level 2
      let l2Html = buildSearchSelect('route-'+catKey+'-l2', 'l2', 'Level 2 - Escalation', '#92400E', config.level_2?.employee_id);
      l2Html += '<label style="font-size:11px;color:#666;margin-top:6px;display:block">Escalate after (days):</label>';
      l2Html += '<input type="number" id="route-'+catKey+'-l2d" value="'+(config.level_2?config.level_2.escalate_after_days||3:3)+'" min="1" max="30" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
      l2Html += '</div>';
      html += l2Html;
      
      // Level 3
      let l3Html = buildSearchSelect('route-'+catKey+'-l3', 'l3', 'Level 3 - Final Escalation', '#991B1B', config.level_3?.employee_id);
      l3Html += '<label style="font-size:11px;color:#666;margin-top:6px;display:block">Escalate after (days):</label>';
      l3Html += '<input type="number" id="route-'+catKey+'-l3d" value="'+(config.level_3?config.level_3.escalate_after_days||7:7)+'" min="1" max="60" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
      l3Html += '</div>';
      html += l3Html;
      
      html += '</div>';
      
      html += '<button class="btn btn-primary" onclick="saveRouting(\''+catKey+'\')" style="margin-top:10px;padding:8px 20px;font-size:13px">Save '+cat.name+' Routing</button>';
      html += '</div>';
    });
    
    html += '</div>';
    c.innerHTML = html;
    
    window.saveRouting = async function(catKey) {
      const l1 = document.getElementById('route-'+catKey+'-l1').value;
      const l2 = document.getElementById('route-'+catKey+'-l2').value;
      const l2d = parseInt(document.getElementById('route-'+catKey+'-l2d').value) || 3;
      const l3 = document.getElementById('route-'+catKey+'-l3').value;
      const l3d = parseInt(document.getElementById('route-'+catKey+'-l3d').value) || 7;
      
      const body = {
        category: catKey,
        level_1: l1 ? {employee_id:l1, escalate_after_days:0} : null,
        level_2: l2 ? {employee_id:l2, escalate_after_days:l2d} : null,
        level_3: l3 ? {employee_id:l3, escalate_after_days:l3d} : null
      };
      
      try {
        const res = await fetch(API+'/ticket-routing-settings/'+catKey, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        if(res.ok) { alert('Routing saved for '+catKey); }
        else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
      } catch(e) { alert('Error: '+e.message); }
    };
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}


// ========== USER PERMISSION CONTROL ==========
let userPermState = {};
async function renderUserPermControl(c) {
  try {
    const usersRes = await fetch(API+'/users');
    if (!usersRes.ok) {
      throw new Error('Failed to load users (HTTP ' + usersRes.status + '). Please check backend server status.');
    }
    const users = await usersRes.json();
    const adminUsers = users.filter(u=>u.role!=='superadmin'&&(u.is_admin||['coo','md','chairman','director','hod','hr','manager'].includes(u.role)));
    
    const allModules = ['user_management','employees','departments','branches','forms','form_assignments','responses','appraisals','incentives','helpdesk','sop','sales_dashboard','sales_reports','attendance','roles_permissions','task_management'];
    const allActions = ['view','add','update','delete','export','approve','publish','assign'];
    const moduleLabels = {user_management:'User Management',employees:'Employees',departments:'Departments',branches:'Branches',forms:'Forms',form_assignments:'Form Assignments',responses:'Responses',appraisals:'Appraisals',incentives:'Incentives',helpdesk:'Helpdesk',sop:'SOPs',sales_dashboard:'Sales Dashboard',sales_reports:'Sales Reports',attendance:'Attendance',roles_permissions:'Roles & Permissions',task_management:'Task Management'};
    
    // Sub-module definitions
    const subModuleMap = {
      'sop': [{key:'sop_library',label:'SOP Library'},{key:'sop_daily',label:'Daily SOP Checklist'},{key:'sop_generate',label:'Generate / Create SOP'}],
      'helpdesk': [{key:'helpdesk_my_tickets',label:'My Tickets'},{key:'helpdesk_pending',label:'Pending Approval'},{key:'helpdesk_it_queue',label:'IT Queue'},{key:'helpdesk_all',label:'All Tickets'}],
      'branches': [{key:'branch_view',label:'View Branches'},{key:'branch_assign',label:'Assign Manager / Director'}],
      'appraisals': [{key:'appraisals_self',label:'Self Assessment'},{key:'appraisals_manager',label:'Manager Review'},{key:'appraisals_director',label:'Director Review'}],
      'task_management': [{key:'task_my_tasks',label:'My Tasks'},{key:'task_assign',label:'Assign Tasks'},{key:'task_all',label:'All Tasks'}],
      'employees': [{key:'hr_employee_directory',label:'Employee Directory'},{key:'hr_departments',label:'Departments'},{key:'hr_create_employee',label:'Create Employee'},{key:'hr_forms',label:'Forms Management'}],
      'sales_reports': [{key:'reports_store_ranking',label:'Store Ranking'},{key:'reports_consolidated',label:'Consolidated Report'},{key:'reports_hr_completed',label:'HR Completed Reviews'},{key:'reports_task_compliance',label:'Task Compliance'}],
    };
    
    let html = '<div class="card"><h3>User Permission Control</h3>';
    html += '<p style="color:#666;margin-bottom:16px">Manage individual user permissions. Select a user to enable/disable specific actions per module. SuperAdmin always has full access.</p>';
    
    html += '<div style="margin-bottom:20px"><label style="font-weight:600">Select User:</label><br>';
    html += '<div style="position:relative;max-width:400px;margin-top:6px" class="search-select-wrap">';
    html += '<input type="text" class="search-select-input" id="perm-user-search" autocomplete="off" placeholder="Search by name or ID..." onfocus="openSearchSelect(\'perm-user\')" oninput="filterSearchSelect(\'perm-user\')" style="padding:10px;border:1px solid #ddd;border-radius:8px;width:100%;font-size:14px;box-sizing:border-box">';
    html += '<input type="hidden" id="perm-user" value="">';
    html += '<div id="perm-user-list" class="search-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:250px;overflow-y:auto;background:#fff;border:1px solid #ddd;border-radius:8px;z-index:50;margin-top:2px;box-shadow:0 4px 12px rgba(0,0,0,0.1)">';
    html += '<div class="ss-opt" data-value="" onclick="pickPermUser(\'\',\'\')" style="padding:10px;cursor:pointer;font-size:13px;color:#999;border-bottom:1px solid #f0f0f0">-- Choose an employee --</div>';
    adminUsers.sort((a,b)=>a.employee_id.localeCompare(b.employee_id)).forEach(u => {
      const badge = u.is_admin ? ' [ADMIN]' : '';
      const label = u.employee_id+' - '+(u.name||'Unknown')+' ('+(u.role||'employee').toUpperCase()+')'+badge;
      html += '<div class="ss-opt" data-value="'+u.employee_id+'" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+' '+(u.role||'')+'" onclick="pickPermUser(\''+u.employee_id+'\',\''+label.replace(/'/g,"\\'")+'\')" style="padding:10px;cursor:pointer;font-size:13px;border-bottom:1px solid #f0f0f0">'+label+'</div>';
    });
    html += '</div></div></div>';

    window.pickPermUser = function(eid, label) {
      document.getElementById('perm-user').value = eid;
      document.getElementById('perm-user-search').value = eid ? label : '';
      document.getElementById('perm-user-list').style.display = 'none';
      if(eid) loadUserPermsById(eid);
    };

    // Re-use global searchable helpers (openSearchSelect, filterSearchSelect already defined)
    html += '<div id="perm-matrix-container"><p style="color:#999;text-align:center;padding:40px">Select a user above to manage their permissions</p></div>';
    html += '</div>';
    c.innerHTML = html;
    
    window.loadUserPermsById = async function(eid) {
      const container = document.getElementById('perm-matrix-container');
      if(!eid) { container.innerHTML='<p style="color:#999;text-align:center;padding:40px">Select a user above to manage their permissions</p>'; return; }
      try {
        const res = await fetch(API+'/user-rbac/'+eid);
        const data = await res.json();
        userPermState = {};
        let mhtml = '<div style="background:#F8F9FA;border-radius:12px;padding:16px;margin-bottom:16px">';
        mhtml += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">';
        mhtml += '<div><strong>'+data.name+'</strong> ('+eid+') &mdash; Role: <span style="background:#C04365;color:#fff;padding:2px 10px;border-radius:4px;font-size:12px">'+data.role.toUpperCase()+'</span>';
        mhtml += data.is_admin ? ' <span style="background:#10B981;color:#fff;padding:2px 10px;border-radius:4px;font-size:12px">ADMIN</span>':'';
        mhtml += data.has_override ? ' <span style="background:#F59E0B;color:#fff;padding:2px 10px;border-radius:4px;font-size:12px">CUSTOM PERMS</span>' : ' <span style="background:#6B7280;color:#fff;padding:2px 10px;border-radius:4px;font-size:12px">ROLE DEFAULTS</span>';
        mhtml += '</div>';
        mhtml += '<button class="btn" style="background:#EF4444;color:#fff;padding:6px 16px;font-size:12px" onclick="resetUserPerms(\''+eid+'\')">Reset to Defaults</button>';
        mhtml += '</div></div>';
        mhtml += '<div style="overflow-x:auto"><table style="font-size:13px"><tr><th style="text-align:left;min-width:200px">Module</th>';
        allActions.forEach(a => { mhtml += '<th style="text-align:center;min-width:70px">'+a.charAt(0).toUpperCase()+a.slice(1)+'</th>'; });
        mhtml += '</tr>';
        
        // Render modules with sub-modules
        allModules.forEach(mod => {
          const effective = data.effective_permissions[mod] || [];
          userPermState[mod] = [...effective];
          mhtml += '<tr style="background:#f8f9fa"><td style="font-weight:700;color:#C04365">'+(moduleLabels[mod]||mod)+'</td>';
          allActions.forEach(act => {
            const isChecked = effective.includes(act);
            mhtml += '<td style="text-align:center"><input type="checkbox" id="perm-'+mod+'-'+act+'" '+(isChecked?'checked':'')+' onchange="togglePermAction(\''+mod+'\',\''+act+'\',this.checked)" style="width:18px;height:18px;cursor:pointer"></td>';
          });
          mhtml += '</tr>';
          
          // Render sub-modules if any
          const subs = subModuleMap[mod];
          if(subs) {
            subs.forEach(sub => {
              const subEffective = data.effective_permissions[sub.key] || [];
              userPermState[sub.key] = [...subEffective];
              mhtml += '<tr><td style="padding-left:28px;color:#555;font-size:12px">&#8627; '+sub.label+'</td>';
              allActions.forEach(act => {
                const isChecked = subEffective.includes(act);
                mhtml += '<td style="text-align:center"><input type="checkbox" id="perm-'+sub.key+'-'+act+'" '+(isChecked?'checked':'')+' onchange="togglePermAction(\''+sub.key+'\',\''+act+'\',this.checked)" style="width:16px;height:16px;cursor:pointer"></td>';
              });
              mhtml += '</tr>';
            });
          }
        });
        mhtml += '</table></div>';
        mhtml += '<div style="margin-top:16px;display:flex;gap:8px;flex-wrap:wrap">';
        mhtml += '<button class="btn btn-primary" onclick="saveUserPerms(\''+eid+'\')" style="padding:10px 24px">Save Permissions</button>';
        mhtml += '<button class="btn" onclick="grantFullAccess()" style="background:#10B981;color:#fff;padding:10px 24px">Grant Full Access</button>';
        mhtml += '<button class="btn" onclick="setViewOnly()" style="background:#F59E0B;color:#fff;padding:10px 24px">Set View Only</button>';
        mhtml += '</div>';
        container.innerHTML = mhtml;
      } catch(e) { container.innerHTML='<p style="color:red">Error: '+e.message+'</p>'; }
    };
    window.togglePermAction = function(mod, act, checked) {
      if(!userPermState[mod]) userPermState[mod] = [];
      if(checked && !userPermState[mod].includes(act)) userPermState[mod].push(act);
      if(!checked) userPermState[mod] = userPermState[mod].filter(a=>a!==act);
    };
    window.saveUserPerms = async function(eid) {
      try {
        const res = await fetch(API+'/user-rbac/'+eid+'?updated_by='+currentUser.employee_id, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({permissions:userPermState})});
        if(res.ok) { alert('Permissions saved for '+eid); loadUserPermsById(eid); }
        else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
      } catch(e) { alert('Error: '+e.message); }
    };
    window.resetUserPerms = async function(eid) {
      if(!confirm('Reset '+eid+' to role defaults? This removes all custom permissions.')) return;
      try { await fetch(API+'/user-rbac/'+eid, {method:'DELETE'}); alert('Reset to defaults for '+eid); loadUserPermsById(eid); }
      catch(e) { alert('Error: '+e.message); }
    };
    window.grantFullAccess = function() {
      // Grant full access to all modules AND sub-modules
      const allKeys = [...allModules];
      Object.values(subModuleMap).forEach(subs => subs.forEach(s => allKeys.push(s.key)));
      allKeys.forEach(mod => { userPermState[mod] = [...allActions]; allActions.forEach(act => { const cb=document.getElementById('perm-'+mod+'-'+act); if(cb) cb.checked=true; }); });
    };
    window.setViewOnly = function() {
      const allKeys = [...allModules];
      Object.values(subModuleMap).forEach(subs => subs.forEach(s => allKeys.push(s.key)));
      allKeys.forEach(mod => { userPermState[mod] = ['view']; allActions.forEach(act => { const cb=document.getElementById('perm-'+mod+'-'+act); if(cb) cb.checked=(act==='view'); }); });
    };
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}


// ========== PASSWORD MANAGEMENT ==========
async function renderPasswordManagement(c) {
  try {
    const res = await fetch(API+'/users');
    const users = await res.json();
    users.sort((a,b) => a.employee_id.localeCompare(b.employee_id));
    
    let html = '<div class="card"><h3>Password Management</h3>';
    html += '<p style="color:#666;margin-bottom:16px">View and manage employee passwords. Current default password for all employees is <strong>1</strong>. In production, default will be Date of Birth.</p>';
    
    html += '<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-bottom:20px">';
    html += '<div style="text-align:center;padding:16px;background:#DBEAFE;border-radius:8px"><h2 style="color:#1D4ED8;margin:0">'+users.length+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Total Employees</p></div>';
    const lockedUsers = users.filter(u => u.is_locked).length;
    html += '<div style="text-align:center;padding:16px;background:#FEE2E2;border-radius:8px"><h2 style="color:#EF4444;margin:0">'+lockedUsers+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Locked Accounts</p></div>';
    html += '</div>';
    
    html += '<div style="margin-bottom:16px"><input type="text" id="pwd-search" placeholder="Search by ID, name or department..." oninput="filterPasswordTable(this.value)" style="padding:10px;border:1px solid #ddd;border-radius:8px;width:100%;max-width:500px;font-size:14px"></div>';
    
    html += '<div style="overflow-x:auto"><table id="pwd-table"><tr><th>Employee ID</th><th>Name</th><th>Department</th><th>Role</th><th>Current Password</th><th>Status</th><th>Actions</th></tr>';
    
    users.forEach(u => {
      const defaultPwd = '1';
      const isLocked = u.is_locked || false;
      const statusColor = isLocked ? '#EF4444' : '#10B981';
      const statusText = isLocked ? 'Locked' : 'Active';
      
      html += '<tr data-search="'+(u.employee_id||'')+' '+(u.name||'')+' '+(u.department||'')+'">';
      html += '<td><strong>'+(u.employee_id||'')+'</strong></td>';
      html += '<td>'+(u.name||'Unknown')+'</td>';
      html += '<td>'+(u.department||'-')+'</td>';
      html += '<td><span style="background:#F8E8EC;color:#C04365;padding:2px 8px;border-radius:4px;font-size:11px">'+(u.role||'employee').toUpperCase()+'</span></td>';
      html += '<td style="font-family:monospace;font-weight:600">'+defaultPwd+'</td>';
      html += '<td><span style="background:'+statusColor+'20;color:'+statusColor+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+statusText+'</span></td>';
      html += '<td><button class="btn" style="background:#EF4444;color:#fff;padding:4px 12px;font-size:11px" onclick="resetEmployeePassword(\''+u.employee_id+'\',\''+u.name+'\')">Reset to Default</button></td>';
      html += '</tr>';
    });
    
    html += '</table></div></div>';
    c.innerHTML = html;
    
    window.filterPasswordTable = function(query) {
      const rows = document.querySelectorAll('#pwd-table tr[data-search]');
      const q = query.toLowerCase();
      rows.forEach(row => {
        const searchText = row.getAttribute('data-search').toLowerCase();
        row.style.display = searchText.includes(q) ? '' : 'none';
      });
    };
    
    window.resetEmployeePassword = async function(eid, name) {
      if (!confirm('Reset password for '+name+' ('+eid+') to default "1"?')) return;
      try {
        const res = await fetch(API+'/admin-reset-password', {
          method: 'POST',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({employee_id: eid, new_password: '1', admin_id: currentUser.employee_id})
        });
        if (res.ok) { alert('Password reset to "1" for '+eid); renderPasswordManagement(c); }
        else { const d = await res.json(); alert('Error: '+(d.detail||'Reset failed')); }
      } catch(e) { alert('Error: '+e.message); }
    };
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

// ========== TICKETING DASHBOARD ==========
async function renderTicketDashboard(c) {
  try {
    const [ticketsRes, usersRes, deptsRes] = await Promise.all([
      fetch(API+'/tickets'), fetch(API+'/users'), fetch(API+'/departments')
    ]);
    if (!ticketsRes.ok) throw new Error('Tickets API failed (HTTP '+ticketsRes.status+'): ' + await ticketsRes.text().catch(()=>''));
    if (!usersRes.ok) throw new Error('Users API failed (HTTP '+usersRes.status+'): ' + await usersRes.text().catch(()=>''));
    if (!deptsRes.ok) throw new Error('Departments API failed (HTTP '+deptsRes.status+'): ' + await deptsRes.text().catch(()=>''));
    const ticketsData = await ticketsRes.json();
    const tickets = ticketsData.tickets || ticketsData || [];
    const users = await usersRes.json();
    const depts = await deptsRes.json();
    
    // Stats
    const total = tickets.length;
    const open = tickets.filter(t=>t.status==='open').length;
    const inProgress = tickets.filter(t=>t.status==='in_progress').length;
    const resolved = tickets.filter(t=>t.status==='resolved'||t.status==='closed').length;
    const critical = tickets.filter(t=>t.priority==='critical'||t.priority==='high').length;
    
    // By department
    const byDept = {};
    tickets.forEach(t => {
      const dept = t.department || 'Unassigned';
      if(!byDept[dept]) byDept[dept] = {open:0,in_progress:0,resolved:0,total:0};
      byDept[dept].total++;
      if(t.status==='open') byDept[dept].open++;
      else if(t.status==='in_progress') byDept[dept].in_progress++;
      else byDept[dept].resolved++;
    });
    
    let html = '<div class="card"><h3>Ticketing Dashboard</h3>';
    html += '<div style="display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:20px">';
    html += '<div style="text-align:center;padding:16px;background:#F0F9FF;border-radius:8px"><h2 style="color:#3B82F6;margin:0">'+total+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Total Tickets</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#FEF3C7;border-radius:8px"><h2 style="color:#F59E0B;margin:0">'+open+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Open</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#DBEAFE;border-radius:8px"><h2 style="color:#2563EB;margin:0">'+inProgress+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">In Progress</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#D1FAE5;border-radius:8px"><h2 style="color:#10B981;margin:0">'+resolved+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Resolved</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#FEE2E2;border-radius:8px"><h2 style="color:#EF4444;margin:0">'+critical+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">High Priority</p></div>';
    html += '</div>';
    
    // Department breakdown
    html += '<h4 style="color:#C04365;margin:16px 0 8px">By Department</h4>';
    html += '<table><tr><th>Department</th><th>Total</th><th>Open</th><th>In Progress</th><th>Resolved</th></tr>';
    Object.keys(byDept).sort().forEach(dept => {
      const d = byDept[dept];
      html += '<tr><td><strong>'+dept+'</strong></td><td>'+d.total+'</td>';
      html += '<td><span style="background:#FEF3C7;color:#92400E;padding:2px 8px;border-radius:4px;font-size:12px">'+d.open+'</span></td>';
      html += '<td><span style="background:#DBEAFE;color:#1D4ED8;padding:2px 8px;border-radius:4px;font-size:12px">'+d.in_progress+'</span></td>';
      html += '<td><span style="background:#D1FAE5;color:#065F46;padding:2px 8px;border-radius:4px;font-size:12px">'+d.resolved+'</span></td></tr>';
    });
    html += '</table>';
    
    // Recent tickets
    html += '<h4 style="color:#C04365;margin:16px 0 8px">All Tickets</h4>';
    if(tickets.length === 0) {
      html += '<p style="text-align:center;padding:20px;color:#999">No tickets found.</p>';
    } else {
      html += '<table><tr><th>Ticket ID</th><th>Subject</th><th>Created By</th><th>Department</th><th>Priority</th><th>Status</th><th>Created</th></tr>';
      const priorityColors = {critical:'#EF4444',high:'#F97316',medium:'#F59E0B',low:'#10B981'};
      const statusColors = {open:'#F59E0B',in_progress:'#3B82F6',resolved:'#10B981',closed:'#6B7280'};
      tickets.sort((a,b) => new Date(b.created_at||0) - new Date(a.created_at||0)).forEach(t => {
        const creator = users.find(u=>u.employee_id===t.created_by);
        const creatorName = creator ? creator.name : (t.created_by||'-');
        const ts = t.created_at ? new Date(t.created_at).toLocaleDateString() : '-';
        const pColor = priorityColors[t.priority] || '#999';
        const sColor = statusColors[t.status] || '#999';
        html += '<tr><td><strong>'+(t.ticket_id||'-')+'</strong></td>';
        html += '<td>'+(t.subject||t.title||'-')+'</td>';
        html += '<td style="font-size:12px">'+creatorName+'</td>';
        html += '<td>'+(t.department||'-')+'</td>';
        html += '<td><span style="background:'+pColor+'20;color:'+pColor+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+(t.priority||'medium').toUpperCase()+'</span></td>';
        html += '<td><span style="background:'+sColor+'20;color:'+sColor+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+(t.status||'open').replace(/_/g,' ').toUpperCase()+'</span></td>';
        html += '<td style="font-size:12px">'+ts+'</td></tr>';
      });
      html += '</table>';
    }
    html += '</div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

// ========== DATABASE BACKUP ==========
async function renderDatabaseBackup(c) {
  c.innerHTML = '<div class="card"><p>Loading collections...</p></div>';
  try {
    const res = await fetch(API+'/backup/collections?requested_by='+currentUser.employee_id);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to load collections');

    let html = '<div class="card">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">';
    html += '<div><h3 style="margin:0;color:#C04365">Database Backup</h3>';
    html += '<p style="margin:4px 0 0;color:#666;font-size:13px">'+data.total_collections+' collections, '+data.total_documents+' total documents</p></div>';
    html += '<div style="display:flex;gap:8px">';
    html += '<button class="btn btn-primary" onclick="exportSelectedCollections()" id="btn-export-selected" disabled style="opacity:0.5">Export Selected</button>';
    html += '<button class="btn btn-success" onclick="exportAllCollections()">Export All (ZIP)</button>';
    html += '</div></div>';

    // Select all checkbox
    html += '<div style="margin-bottom:12px;padding:8px 12px;background:#f8f9fa;border-radius:6px;display:flex;align-items:center;gap:8px">';
    html += '<input type="checkbox" id="select-all-cols" onchange="toggleAllCollections(this.checked)" style="width:16px;height:16px;cursor:pointer">';
    html += '<label for="select-all-cols" style="cursor:pointer;font-weight:600;font-size:13px;color:#333">Select All Collections</label>';
    html += '</div>';

    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:8px" id="collections-grid">';
    data.collections.forEach(col => {
      const isEmpty = col.document_count === 0;
      html += '<div style="display:flex;align-items:center;gap:8px;padding:10px 12px;border:1px solid #eee;border-radius:6px;background:'+(isEmpty?'#fafafa':'#fff')+'">';
      html += '<input type="checkbox" class="col-check" value="'+col.name+'" onchange="updateExportBtn()" style="width:15px;height:15px;cursor:pointer">';
      html += '<div style="flex:1;min-width:0">';
      html += '<div style="font-weight:500;font-size:13px;color:#333;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+col.name+'</div>';
      html += '</div>';
      html += '<span style="background:'+(isEmpty?'#f0f0f0':'#E8F5E9')+';color:'+(isEmpty?'#999':'#2E7D32')+';padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;white-space:nowrap">'+col.document_count+' docs</span>';
      html += '<button class="btn" onclick="exportSingleCollection(\''+col.name+'\')" style="padding:4px 10px;font-size:11px;background:#f0f0f0;border:none;color:#555;cursor:pointer;border-radius:4px" title="Download this collection as JSON">JSON</button>';
      html += '</div>';
    });
    html += '</div>';

    // Info section
    html += '<div style="margin-top:20px;padding:14px;background:#FFF8E1;border:1px solid #FFE082;border-radius:6px">';
    html += '<p style="margin:0;font-size:13px;color:#F57F17;font-weight:600">Backup Tips</p>';
    html += '<ul style="margin:6px 0 0;padding-left:18px;font-size:12px;color:#666;line-height:1.8">';
    html += '<li><b>Export All</b> downloads a ZIP file with every collection as a separate JSON file plus a manifest</li>';
    html += '<li><b>Export Selected</b> downloads only the checked collections as a ZIP</li>';
    html += '<li><b>JSON</b> button downloads a single collection as a standalone JSON file</li>';
    html += '<li>Store backups securely — they contain <b>all employee data</b> including personal info</li>';
    html += '</ul></div>';

    html += '</div>';
    c.innerHTML = html;
  } catch(e) {
    c.innerHTML = '<div class="card"><h3 style="color:red">Error</h3><p>'+e.message+'</p></div>';
  }
}

function toggleAllCollections(checked) {
  document.querySelectorAll('.col-check').forEach(cb => cb.checked = checked);
  updateExportBtn();
}

function updateExportBtn() {
  const checked = document.querySelectorAll('.col-check:checked').length;
  const btn = document.getElementById('btn-export-selected');
  if (btn) {
    btn.disabled = checked === 0;
    btn.style.opacity = checked === 0 ? '0.5' : '1';
    btn.textContent = checked > 0 ? 'Export Selected ('+checked+')' : 'Export Selected';
  }
  // Update select-all state
  const allCbs = document.querySelectorAll('.col-check');
  const selectAll = document.getElementById('select-all-cols');
  if (selectAll) selectAll.checked = allCbs.length > 0 && checked === allCbs.length;
}

function exportAllCollections() {
  const url = API+'/backup/export?requested_by='+currentUser.employee_id;
  const btn = event.target;
  btn.disabled = true;
  btn.innerHTML = '<span class="loading"></span> Exporting...';
  // Use fetch to handle download
  fetch(url).then(res => {
    if (!res.ok) throw new Error('Export failed');
    return res.blob();
  }).then(blob => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    const cd = 'nishka_backup_'+new Date().toISOString().replace(/[:.]/g,'-').slice(0,19)+'.zip';
    a.download = cd;
    a.click();
    URL.revokeObjectURL(a.href);
    btn.disabled = false;
    btn.textContent = 'Export All (ZIP)';
  }).catch(e => {
    alert('Export failed: '+e.message);
    btn.disabled = false;
    btn.textContent = 'Export All (ZIP)';
  });
}

function exportSelectedCollections() {
  const selected = Array.from(document.querySelectorAll('.col-check:checked')).map(cb => cb.value);
  if (selected.length === 0) return alert('Select at least one collection');
  const url = API+'/backup/export?requested_by='+currentUser.employee_id+'&collections='+selected.join(',');
  const btn = document.getElementById('btn-export-selected');
  btn.disabled = true;
  btn.innerHTML = '<span class="loading"></span> Exporting...';
  fetch(url).then(res => {
    if (!res.ok) throw new Error('Export failed');
    return res.blob();
  }).then(blob => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'nishka_backup_selected_'+new Date().toISOString().replace(/[:.]/g,'-').slice(0,19)+'.zip';
    a.click();
    URL.revokeObjectURL(a.href);
    btn.disabled = false;
    updateExportBtn();
  }).catch(e => {
    alert('Export failed: '+e.message);
    btn.disabled = false;
    updateExportBtn();
  });
}

function exportSingleCollection(name) {
  const url = API+'/backup/export-single/'+name+'?requested_by='+currentUser.employee_id;
  fetch(url).then(res => {
    if (!res.ok) throw new Error('Export failed');
    return res.blob();
  }).then(blob => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name+'_'+new Date().toISOString().replace(/[:.]/g,'-').slice(0,19)+'.json';
    a.click();
    URL.revokeObjectURL(a.href);
  }).catch(e => {
    alert('Export failed: '+e.message);
  });
}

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

      // Show slab table preview
      if (s.target_slabs && s.target_slabs.length > 0) {
        html += '<table style="width:100%;border-collapse:collapse;margin-top:10px;font-size:12px">';
        html += '<tr style="background:#F8E8EC"><th style="padding:6px 8px;text-align:left;border:1px solid #eee">Target Achievement</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Gold (per GM)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Diamond (%)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Precious (%)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Uncut (%)</th>';
        html += '<th style="padding:6px 8px;text-align:center;border:1px solid #eee">Bills (per Bill)</th></tr>';
        s.target_slabs.forEach(sl => {
          const range = sl.max_achievement === null ? sl.min_achievement+'% and above' : sl.min_achievement+'% - '+sl.max_achievement+'%';
          html += '<tr><td style="padding:6px 8px;border:1px solid #eee">'+range+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;font-weight:600;color:#C04365">'+formatGoldRate(sl.gold_fills_per_gm||0)+'</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee">'+(sl.diamond_pct||0)+'%</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee">'+(sl.precious_pct||0)+'%</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee">'+(sl.uncut_pct||0)+'%</td>';
          html += '<td style="padding:6px 8px;text-align:center;border:1px solid #eee;color:#1565C0">'+formatIncentiveValue(sl.bills_incentive_per_bill||0)+'</td></tr>';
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
      {min_achievement:0, max_achievement:59.99, gold_fills_per_gm:15, diamond_pct:0.50, precious_pct:0.50, uncut_pct:0.50, bills_incentive_per_bill:0},
      {min_achievement:60, max_achievement:79.99, gold_fills_per_gm:25, diamond_pct:0.75, precious_pct:0.75, uncut_pct:0.75, bills_incentive_per_bill:0},
      {min_achievement:80, max_achievement:99.99, gold_fills_per_gm:40, diamond_pct:1.00, precious_pct:1.00, uncut_pct:1.00, bills_incentive_per_bill:0},
      {min_achievement:100, max_achievement:null, gold_fills_per_gm:50, diamond_pct:1.25, precious_pct:1.25, uncut_pct:1.25, bills_incentive_per_bill:0},
    ],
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

// ─── Employee Feedback Management ───
let _fbFilter = 'all';
let _fbStatusFilter = 'all';

async function renderEmployeeFeedback(c) {
  c.innerHTML = '<div class="placeholder"><div class="icon">...</div><p>Loading feedback...</p></div>';
  try {
    const [statsRes, feedbackRes] = await Promise.all([
      fetch(API+'/feedback/stats'),
      fetch(API+'/feedback')
    ]);
    const stats = await statsRes.json();
    const feedbacks = await feedbackRes.json();

    const catColors = {general:'#6B7280',suggestion:'#2563EB',complaint:'#DC2626',appreciation:'#16A34A',concern:'#D97706'};
    const catIcons = {general:'&#9679;',suggestion:'&#9733;',complaint:'&#9888;',appreciation:'&#10084;',concern:'&#9888;'};
    const statusColors = {'new':'#C04365',reviewed:'#2563EB',resolved:'#16A34A'};

    let html = '<div style="margin-bottom:24px">';
    // Stats cards
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-bottom:20px">';
    html += '<div style="background:#FDF5F7;border-radius:12px;padding:16px;text-align:center;border:1px solid #F8E8EC"><div style="font-size:28px;font-weight:700;color:#C04365">'+stats.total+'</div><div style="font-size:12px;color:#666;margin-top:4px">Total Feedback</div></div>';
    html += '<div style="background:#FEF3C7;border-radius:12px;padding:16px;text-align:center;border:1px solid #FDE68A"><div style="font-size:28px;font-weight:700;color:#D97706">'+stats.new+'</div><div style="font-size:12px;color:#666;margin-top:4px">New / Unread</div></div>';
    const cats = stats.categories || {};
    ['suggestion','complaint','appreciation','concern','general'].forEach(cat => {
      const cnt = (cats[cat]||{}).total || 0;
      html += '<div style="background:#fff;border-radius:12px;padding:16px;text-align:center;border:1px solid #e5e7eb"><div style="font-size:28px;font-weight:700;color:'+catColors[cat]+'">'+cnt+'</div><div style="font-size:12px;color:#666;margin-top:4px;text-transform:capitalize">'+cat+'</div></div>';
    });
    html += '</div>';

    // Filter row
    html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px">';
    ['all','general','suggestion','complaint','appreciation','concern'].forEach(f => {
      const active = _fbFilter === f;
      html += '<button onclick="_fbSetFilter(\''+f+'\')" style="padding:6px 16px;border-radius:20px;border:1px solid '+(active?'#C04365':'#ddd')+';background:'+(active?'#C04365':'#fff')+';color:'+(active?'#fff':'#333')+';cursor:pointer;font-size:13px;text-transform:capitalize">'+f+'</button>';
    });
    html += '<span style="margin-left:auto"></span>';
    ['all','new','reviewed','resolved'].forEach(f => {
      const active = _fbStatusFilter === f;
      html += '<button onclick="_fbSetStatus(\''+f+'\')" style="padding:6px 14px;border-radius:20px;border:1px solid '+(active?'#444':'#ddd')+';background:'+(active?'#444':'#fff')+';color:'+(active?'#fff':'#555')+';cursor:pointer;font-size:12px;text-transform:capitalize">'+f+'</button>';
    });
    html += '</div>';

    // Filter data
    let filtered = feedbacks;
    if (_fbFilter !== 'all') filtered = filtered.filter(f => f.category === _fbFilter);
    if (_fbStatusFilter !== 'all') filtered = filtered.filter(f => f.status === _fbStatusFilter);

    if (filtered.length === 0) {
      html += '<div style="text-align:center;padding:40px;color:#999;font-size:15px">No feedback found for the selected filters.</div>';
    } else {
      html += '<div style="display:flex;flex-direction:column;gap:12px">';
      filtered.forEach(fb => {
        const catCol = catColors[fb.category] || '#6B7280';
        const stCol = statusColors[fb.status] || '#999';
        const dt = fb.created_at ? new Date(fb.created_at).toLocaleString() : '';
        html += '<div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px;border-left:4px solid '+catCol+'">';
        html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px">';
        html += '<div><span style="display:inline-block;padding:2px 10px;border-radius:12px;background:'+catCol+'15;color:'+catCol+';font-size:11px;font-weight:600;text-transform:uppercase">'+fb.category+'</span>';
        html += ' <span style="display:inline-block;padding:2px 10px;border-radius:12px;background:'+stCol+'15;color:'+stCol+';font-size:11px;font-weight:600;text-transform:uppercase;margin-left:6px">'+fb.status+'</span></div>';
        html += '<span style="font-size:12px;color:#999">'+dt+'</span></div>';
        html += '<div style="font-weight:600;font-size:15px;color:#111;margin-bottom:4px">'+_escHtml(fb.subject)+'</div>';
        html += '<div style="font-size:14px;color:#444;line-height:1.6;margin-bottom:10px;white-space:pre-wrap">'+_escHtml(fb.message)+'</div>';
        html += '<div style="display:flex;justify-content:space-between;align-items:center">';
        html += '<div style="font-size:12px;color:#777"><strong>'+_escHtml(fb.from_name||'Unknown')+'</strong> (ID: '+_escHtml(fb.from_employee_id)+')'+(fb.from_department?' &middot; '+_escHtml(fb.from_department):'')+(fb.from_branch?' &middot; Branch: '+_escHtml(fb.from_branch):'')+'</div>';
        html += '<div style="display:flex;gap:6px">';
        if (fb.status === 'new') {
          html += '<button onclick="_fbUpdate(\''+fb.feedback_id+'\',\'reviewed\')" style="padding:4px 12px;border-radius:8px;border:1px solid #2563EB;background:#EFF6FF;color:#2563EB;cursor:pointer;font-size:12px">Mark Reviewed</button>';
        }
        if (fb.status !== 'resolved') {
          html += '<button onclick="_fbUpdate(\''+fb.feedback_id+'\',\'resolved\')" style="padding:4px 12px;border-radius:8px;border:1px solid #16A34A;background:#F0FDF4;color:#16A34A;cursor:pointer;font-size:12px">Resolve</button>';
        }
        html += '</div></div>';
        if (fb.admin_notes) {
          html += '<div style="margin-top:8px;padding:8px 12px;background:#F9FAFB;border-radius:8px;font-size:13px;color:#555"><strong>Admin Notes:</strong> '+_escHtml(fb.admin_notes)+'</div>';
        }
        html += '</div>';
      });
      html += '</div>';
    }
    html += '</div>';
    c.innerHTML = html;
  } catch(e) {
    c.innerHTML = '<div class="placeholder"><div class="icon">!</div><h3>Error</h3><p>'+e.message+'</p></div>';
  }
}

function _escHtml(str) {
  if (!str) return '';
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function _fbSetFilter(cat) {
  _fbFilter = cat;
  renderEmployeeFeedback(document.getElementById('content'));
}

function _fbSetStatus(st) {
  _fbStatusFilter = st;
  renderEmployeeFeedback(document.getElementById('content'));
}

async function _fbUpdate(feedbackId, status) {
  try {
    const res = await fetch(API+'/feedback/'+feedbackId, {
      method:'PUT',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({status: status})
    });
    if (!res.ok) throw new Error('Failed to update');
    await renderEmployeeFeedback(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

// ─── Notification Report ───
async function renderNotificationReport(c) {
  c.innerHTML = '<div class="placeholder"><div class="icon">...</div><p>Loading notification report...</p></div>';
  try {
    const res = await fetch(API+'/notifications-report');
    const report = await res.json();
    let html = '<div style="margin-bottom:16px"><p style="color:#666;font-size:14px">Tracks which employees have read their notifications. Sorted by most unread.</p></div>';
    html += '<table style="width:100%;border-collapse:collapse;font-size:14px">';
    html += '<thead><tr style="background:#f8f9fa;border-bottom:2px solid #dee2e6">';
    html += '<th style="padding:10px 12px;text-align:left">Employee</th>';
    html += '<th style="padding:10px 12px;text-align:left">Department</th>';
    html += '<th style="padding:10px 12px;text-align:center">Total</th>';
    html += '<th style="padding:10px 12px;text-align:center">Read</th>';
    html += '<th style="padding:10px 12px;text-align:center">Unread</th>';
    html += '<th style="padding:10px 12px;text-align:center">Read %</th>';
    html += '</tr></thead><tbody>';
    report.forEach((r,i) => {
      const bg = i%2===0 ? '#fff' : '#f8f9fa';
      const pctColor = r.read_pct >= 80 ? '#16A34A' : r.read_pct >= 50 ? '#D97706' : '#DC2626';
      html += '<tr style="background:'+bg+';border-bottom:1px solid #eee">';
      html += '<td style="padding:10px 12px"><strong>'+_escHtml(r.name||r.employee_id)+'</strong><br><span style="font-size:11px;color:#999">ID: '+_escHtml(r.employee_id)+' &middot; '+_escHtml(r.role)+'</span></td>';
      html += '<td style="padding:10px 12px">'+_escHtml(r.department||'-')+'</td>';
      html += '<td style="padding:10px 12px;text-align:center">'+r.total+'</td>';
      html += '<td style="padding:10px 12px;text-align:center;color:#16A34A;font-weight:600">'+r.read+'</td>';
      html += '<td style="padding:10px 12px;text-align:center;color:'+(r.unread>0?'#DC2626':'#999')+';font-weight:600">'+r.unread+'</td>';
      html += '<td style="padding:10px 12px;text-align:center"><span style="display:inline-block;padding:2px 10px;border-radius:12px;background:'+pctColor+'15;color:'+pctColor+';font-weight:600;font-size:12px">'+r.read_pct+'%</span></td>';
      html += '</tr>';
    });
    html += '</tbody></table>';
    if (report.length===0) html = '<div style="text-align:center;padding:40px;color:#999">No notification data yet.</div>';
    c.innerHTML = html;
  } catch(e) {
    c.innerHTML = '<div class="placeholder"><div class="icon">!</div><p>Error: '+e.message+'</p></div>';
  }
}

// ─── Profile Approvals ───
let _profFilter = 'pending';

async function renderProfileApprovals(c) {
  c.innerHTML = '<div class="placeholder"><div class="icon">...</div><p>Loading profile requests...</p></div>';
  try {
    const url = _profFilter === 'all' ? API+'/profile-update-requests' : API+'/profile-update-requests?status='+_profFilter;
    const res = await fetch(url);
    const requests = await res.json();

    let html = '<div style="margin-bottom:16px">';
    html += '<div style="display:flex;gap:8px;margin-bottom:16px">';
    ['pending','approved','rejected','all'].forEach(f => {
      const active = _profFilter === f;
      html += '<button onclick="_profSetFilter(\''+f+'\')" style="padding:6px 16px;border-radius:20px;border:1px solid '+(active?'#C04365':'#ddd')+';background:'+(active?'#C04365':'#fff')+';color:'+(active?'#fff':'#333')+';cursor:pointer;font-size:13px;text-transform:capitalize">'+f+'</button>';
    });
    html += '</div>';

    if (requests.length === 0) {
      html += '<div style="text-align:center;padding:40px;color:#999">No profile update requests found.</div>';
    } else {
      requests.forEach(r => {
        const stColor = r.status==='pending'?'#D97706':r.status==='approved'?'#16A34A':'#DC2626';
        html += '<div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px;margin-bottom:12px;border-left:4px solid '+stColor+'">';
        html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">';
        html += '<div><strong>'+_escHtml(r.employee_name||r.employee_id)+'</strong> <span style="font-size:12px;color:#999">(ID: '+_escHtml(r.employee_id)+')</span></div>';
        html += '<span style="padding:2px 10px;border-radius:12px;background:'+stColor+'15;color:'+stColor+';font-size:11px;font-weight:600;text-transform:uppercase">'+r.status+'</span>';
        html += '</div>';
        html += '<div style="font-size:12px;color:#999;margin-bottom:8px">'+new Date(r.created_at).toLocaleString()+'</div>';
        html += '<div style="background:#f8f9fa;border-radius:8px;padding:12px;margin-bottom:10px">';
        html += '<div style="font-size:12px;color:#666;margin-bottom:6px;font-weight:600">Requested Changes:</div>';
        Object.entries(r.changes||{}).forEach(([k,v]) => {
          html += '<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #eee">';
          html += '<span style="font-size:13px;color:#555;text-transform:capitalize">'+k.replace(/_/g,' ')+'</span>';
          html += '<span style="font-size:13px;color:#111;font-weight:500">'+_escHtml(String(v))+'</span></div>';
        });
        html += '</div>';
        if (r.status === 'pending') {
          html += '<div style="display:flex;gap:8px">';
          html += '<button onclick="_profApprove(\''+r.request_id+'\')" style="flex:1;padding:8px;border-radius:8px;border:1px solid #16A34A;background:#F0FDF4;color:#16A34A;cursor:pointer;font-weight:600">Approve</button>';
          html += '<button onclick="_profReject(\''+r.request_id+'\')" style="flex:1;padding:8px;border-radius:8px;border:1px solid #DC2626;background:#FEF2F2;color:#DC2626;cursor:pointer;font-weight:600">Reject</button>';
          html += '</div>';
        }
        if (r.reviewed_by) {
          html += '<div style="font-size:12px;color:#999;margin-top:8px">Reviewed by: '+_escHtml(r.reviewed_by)+' on '+new Date(r.reviewed_at).toLocaleString()+'</div>';
        }
        if (r.rejection_reason) {
          html += '<div style="font-size:12px;color:#DC2626;margin-top:4px">Reason: '+_escHtml(r.rejection_reason)+'</div>';
        }
        html += '</div>';
      });
    }
    html += '</div>';
    c.innerHTML = html;
  } catch(e) {
    c.innerHTML = '<div class="placeholder"><div class="icon">!</div><p>Error: '+e.message+'</p></div>';
  }
}

function _profSetFilter(f) {
  _profFilter = f;
  renderProfileApprovals(document.getElementById('content'));
}

async function _profApprove(requestId) {
  if (!confirm('Approve this profile update?')) return;
  try {
    const res = await fetch(API+'/profile-update-requests/'+requestId, {
      method:'PUT',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({action:'approve', reviewed_by: currentUser.employee_id})
    });
    if (!res.ok) { const d=await res.json(); throw new Error(d.detail||'Failed'); }
    await renderProfileApprovals(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

async function _profReject(requestId) {
  const reason = prompt('Enter rejection reason (optional):');
  try {
    const res = await fetch(API+'/profile-update-requests/'+requestId, {
      method:'PUT',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({action:'reject', reviewed_by: currentUser.employee_id, rejection_reason: reason||''})
    });
    if (!res.ok) { const d=await res.json(); throw new Error(d.detail||'Failed'); }
    await renderProfileApprovals(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

// ========== MASTER SETTINGS ==========
const MASTER_LABELS = {
  branch: 'Branches',
  department: 'Departments',
  role: 'Role',
  employment_type: 'Employment Type',
  designation: 'Designation',
  grade: 'Grade',
  section: 'Section',
  religion: 'Religion',
  mother_tongue: 'Mother Tongue',
  nationality: 'Nationality',
  blood_group: 'Blood Group',
  employment_category: 'Employment Category',
  payroll_group: 'Payroll Group',
  visa_type: 'Visa Type',
  payment_mode: 'Payment Mode',
  hobbies: 'Hobbies',
  country: 'Country',
  state_province: 'State / Province',
  relationship: 'Relationship',
  bank: 'Bank',
};

const RICH_MASTER_TYPES = ['branch', 'department'];
let _masterData = {};
let _activeMasterTab = 'branch';

async function renderMasterSettings(c) {
  c.innerHTML = '<div style="padding:24px"><h2 style="color:#C04365;margin-bottom:20px">Master Settings</h2><p style="color:#666;margin-bottom:20px">Manage all system configuration from one place. Branches, Departments, and dropdown options used across the system.</p><div id="master-content"><div style="text-align:center;padding:40px"><span style="color:#C04365">Loading...</span></div></div></div>';
  try {
    const [masRes, usrRes] = await Promise.all([fetch(API+'/masters'), fetch(API+'/users')]);
    if (!masRes.ok) throw new Error('Failed to load masters (HTTP ' + masRes.status + ')');
    if (!usrRes.ok) throw new Error('Failed to load users (HTTP ' + usrRes.status + ')');
    _masterData = await masRes.json();
    window._masterUsers = await usrRes.json();
  } catch(e) { _masterData = {}; console.error('Master load error:', e); }
  renderMasterContent();
}

function renderMasterContent() {
  const mc = document.getElementById('master-content');
  if(!mc) return;
  // Tabs
  let html = '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:20px">';
  for(const [key, label] of Object.entries(MASTER_LABELS)) {
    const count = (_masterData[key] || []).length;
    const isActive = _activeMasterTab === key;
    const isRich = RICH_MASTER_TYPES.includes(key);
    html += '<div onclick="_activeMasterTab=\''+key+'\';renderMasterContent()" style="cursor:pointer;padding:8px 14px;border-radius:20px;font-size:13px;font-weight:600;border:1.5px solid '+(isActive?'#C04365':'#E0C4CB')+';background:'+(isActive?'#C04365':'#fff')+';color:'+(isActive?'#fff':'#666')+';transition:all 0.15s'+(isRich?';border-style:solid':'')+'">'+(isRich?'&#9733; ':'')+label+' ('+count+')</div>';
  }
  html += '</div>';

  if(_activeMasterTab === 'branch') {
    html += renderBranchMasterTab();
  } else if(_activeMasterTab === 'department') {
    html += renderDepartmentMasterTab();
  } else {
    html += renderSimpleMasterTab();
  }
  mc.innerHTML = html;
}

// ---- BRANCH TAB ----
function renderBranchMasterTab() {
  const items = _masterData['branch'] || [];
  const users = window._masterUsers || [];
  let html = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<h3 style="margin:0;color:#333">Branches / Stores ('+items.length+')</h3>';
  html += '<button onclick="showAddBranchMaster()" style="padding:10px 20px;background:#C04365;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer;font-size:14px">+ Add Branch</button>';
  html += '</div>';

  if(items.length === 0) {
    html += '<div style="text-align:center;padding:30px;color:#999">No branches yet.</div>';
  } else {
    html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse"><tr style="background:#FDF2F4"><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">#</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Branch ID</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Name</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Location</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Manager</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Director</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Actions</th></tr>';
    items.forEach((item, i) => {
      const meta = item.metadata || {};
      const mgr = meta.manager_id ? users.find(u=>u.employee_id===meta.manager_id) : null;
      const dir = meta.director_id ? users.find(u=>u.employee_id===meta.director_id) : null;
      html += '<tr style="border-bottom:1px solid #f0f0f0"><td style="padding:10px;font-size:13px">'+(i+1)+'</td>';
      html += '<td style="padding:10px;font-weight:600;font-size:13px">'+(meta.branch_id||'-')+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+item.value+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(meta.location||'-')+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(mgr ? mgr.name+' <span style="color:#999">('+mgr.employee_id+')</span>' : '<span style="color:#ccc">Not assigned</span>')+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(dir ? dir.name+' <span style="color:#999">('+dir.employee_id+')</span>' : '<span style="color:#ccc">Not assigned</span>')+'</td>';
      html += '<td style="padding:10px"><button onclick="editBranchMaster(\''+item.item_id+'\')" style="padding:4px 10px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer;margin-right:4px">Edit</button>';
      html += '<button onclick="deleteMasterItem(\''+item.item_id+'\')" style="padding:4px 10px;background:#EF5350;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer">Delete</button></td></tr>';
    });
    html += '</table></div>';
  }
  html += '<div id="branch-master-modal"></div>';
  return html;
}

function showAddBranchMaster() {
  const users = (window._masterUsers || []).filter(u => u.is_active !== false);
  let mgrOpts = '<option value="">-- Select Manager --</option>';
  let dirOpts = '<option value="">-- Select Director --</option>';
  users.forEach(u => {
    const lbl = u.name + ' (' + u.employee_id + ')';
    mgrOpts += '<option value="'+u.employee_id+'">'+lbl+'</option>';
    dirOpts += '<option value="'+u.employee_id+'">'+lbl+'</option>';
  });
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:480px;max-height:90vh;overflow-y:auto">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">Add New Branch</h3>';
  html += '<div class="form-group"><label>Branch ID *</label><input id="mbr-id" placeholder="e.g. BR005"></div>';
  html += '<div class="form-group"><label>Branch Name *</label><input id="mbr-name" placeholder="e.g. Dubai Mall Store"></div>';
  html += '<div class="form-group"><label>Location</label><input id="mbr-location" placeholder="e.g. Dubai, UAE"></div>';
  html += '<div class="form-group"><label>Manager</label><select id="mbr-manager" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:14px">'+mgrOpts+'</select></div>';
  html += '<div class="form-group"><label>Director</label><select id="mbr-director" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:14px">'+dirOpts+'</select></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn btn-outline" onclick="document.getElementById(\'branch-master-modal\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitAddBranchMaster()">Create Branch</button></div></div></div>';
  document.getElementById('branch-master-modal').innerHTML = html;
}

async function submitAddBranchMaster() {
  const brId = (document.getElementById('mbr-id').value||'').trim();
  const brName = (document.getElementById('mbr-name').value||'').trim();
  const brLoc = (document.getElementById('mbr-location').value||'').trim();
  const mgrId = document.getElementById('mbr-manager').value;
  const dirId = document.getElementById('mbr-director').value;
  if(!brId || !brName) return alert('Branch ID and Name are required');
  try {
    const res = await fetch(API+'/branches', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({branch_id:brId,name:brName,location:brLoc,manager_id:mgrId||null,director_id:dirId||null}) });
    if(res.ok) {
      alert('Branch created!');
      const masRes = await fetch(API+'/masters'); _masterData = await masRes.json();
      document.getElementById('branch-master-modal').innerHTML = '';
      renderMasterContent();
    } else { const d = await res.json(); alert(d.detail || 'Failed'); }
  } catch(e) { alert('Error: '+e.message); }
}

function editBranchMaster(itemId) {
  const item = (_masterData['branch']||[]).find(i=>i.item_id===itemId);
  if(!item) return;
  const meta = item.metadata || {};
  const users = (window._masterUsers || []).filter(u => u.is_active !== false);
  let mgrOpts = '<option value="">-- No Manager --</option>';
  let dirOpts = '<option value="">-- No Director --</option>';
  users.forEach(u => {
    const lbl = u.name + ' (' + u.employee_id + ')';
    mgrOpts += '<option value="'+u.employee_id+'"'+(u.employee_id===meta.manager_id?' selected':'')+'>'+lbl+'</option>';
    dirOpts += '<option value="'+u.employee_id+'"'+(u.employee_id===meta.director_id?' selected':'')+'>'+lbl+'</option>';
  });
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:480px;max-height:90vh;overflow-y:auto">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">Edit Branch: '+(meta.branch_id||'')+'</h3>';
  html += '<div class="form-group"><label>Branch Name</label><input id="mbr-edit-name" value="'+item.value+'"></div>';
  html += '<div class="form-group"><label>Location</label><input id="mbr-edit-location" value="'+(meta.location||'')+'"></div>';
  html += '<div class="form-group"><label>Manager</label><select id="mbr-edit-manager" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:14px">'+mgrOpts+'</select></div>';
  html += '<div class="form-group"><label>Director</label><select id="mbr-edit-director" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:14px">'+dirOpts+'</select></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn btn-outline" onclick="document.getElementById(\'branch-master-modal\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitEditBranchMaster(\''+meta.branch_id+'\')">Save</button></div></div></div>';
  document.getElementById('branch-master-modal').innerHTML = html;
}

async function submitEditBranchMaster(branchId) {
  const body = {
    name: (document.getElementById('mbr-edit-name').value||'').trim(),
    location: (document.getElementById('mbr-edit-location').value||'').trim(),
    manager_id: document.getElementById('mbr-edit-manager').value || null,
    director_id: document.getElementById('mbr-edit-director').value || null
  };
  try {
    const res = await fetch(API+'/branches/'+branchId, { method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
    if(res.ok) {
      alert('Branch updated!');
      const masRes = await fetch(API+'/masters'); _masterData = await masRes.json();
      document.getElementById('branch-master-modal').innerHTML = '';
      renderMasterContent();
    } else { const d = await res.json(); alert(d.detail || 'Failed'); }
  } catch(e) { alert('Error: '+e.message); }
}

// ---- DEPARTMENT TAB ----
function renderDepartmentMasterTab() {
  const items = _masterData['department'] || [];
  const users = window._masterUsers || [];
  // Count employees per department (case-insensitive matching)
  const deptCounts = {};
  users.forEach(u => { if(u.department) { const key = u.department.trim().toUpperCase(); deptCounts[key] = (deptCounts[key]||0)+1; } });

  let html = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<h3 style="margin:0;color:#333">Departments ('+items.length+')</h3>';
  html += '<button onclick="showAddDeptMaster()" style="padding:10px 20px;background:#C04365;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer;font-size:14px">+ Add Department</button>';
  html += '</div>';

  if(items.length === 0) {
    html += '<div style="text-align:center;padding:30px;color:#999">No departments yet.</div>';
  } else {
    html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse"><tr style="background:#FDF2F4"><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">#</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Name</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">HOD</th><th style="padding:10px;text-align:center;font-size:13px;border-bottom:2px solid #F0D4DB">Employees</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Status</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Actions</th></tr>';
    items.forEach((item, i) => {
      const meta = item.metadata || {};
      const hodUser = meta.hod_id ? users.find(u=>u.employee_id===meta.hod_id) : null;
      const empCount = deptCounts[(item.value||'').trim().toUpperCase()] || 0;
      const isActive = meta.is_active !== false;
      html += '<tr style="border-bottom:1px solid #f0f0f0'+ (!isActive?';opacity:0.5':'') +'">';
      html += '<td style="padding:10px;font-size:13px">'+(i+1)+'</td>';
      html += '<td style="padding:10px;font-weight:600;font-size:13px">'+item.value+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(hodUser ? '<span style="color:#10B981;font-weight:600">'+hodUser.employee_id+' - '+hodUser.name+'</span>' : '<span style="color:#F59E0B">Not Assigned</span>')+'</td>';
      html += '<td style="padding:10px;text-align:center;font-size:13px">'+empCount+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(isActive ? '<span style="color:#10B981;font-weight:600">Active</span>' : '<span style="color:#999">Inactive</span>')+'</td>';
      html += '<td style="padding:10px">';
      html += '<button onclick="editDeptMaster(\''+item.item_id+'\')" style="padding:4px 10px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer;margin-right:4px">Edit</button>';
      if(isActive) html += '<button onclick="deactivateDeptMaster(\''+item.item_id+'\')" style="padding:4px 10px;background:#EF4444;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer">Deactivate</button>';
      html += '</td></tr>';
    });
    html += '</table></div>';
  }
  html += '<div id="dept-master-modal"></div>';
  return html;
}

function showAddDeptMaster() {
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:400px">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">Add Department</h3>';
  html += '<div class="form-group"><label>Department Name *</label><input id="mdept-name" placeholder="e.g. Marketing"></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn btn-outline" onclick="document.getElementById(\'dept-master-modal\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitAddDeptMaster()">Create</button></div></div></div>';
  document.getElementById('dept-master-modal').innerHTML = html;
}

async function submitAddDeptMaster() {
  const name = (document.getElementById('mdept-name').value||'').trim();
  if(!name) return alert('Department name is required');
  try {
    const res = await fetch(API+'/departments?created_by='+currentUser.employee_id, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name:name}) });
    if(res.ok) {
      alert('Department created!');
      const masRes = await fetch(API+'/masters'); _masterData = await masRes.json();
      document.getElementById('dept-master-modal').innerHTML = '';
      renderMasterContent();
    } else { const d = await res.json(); alert(d.detail || 'Failed'); }
  } catch(e) { alert('Error: '+e.message); }
}

function editDeptMaster(itemId) {
  const item = (_masterData['department']||[]).find(i=>i.item_id===itemId);
  if(!item) return;
  const meta = item.metadata || {};
  const users = (window._masterUsers || []).filter(u => u.is_active !== false);
  const relevant = users.filter(u => ['chairman','coo','director','manager','hod'].includes(u.role));
  relevant.sort((a,b) => { const order = {chairman:1,coo:2,director:3,manager:4,hod:5}; return (order[a.role]||99)-(order[b.role]||99); });
  let hodOpts = '<option value="">-- Not Assigned --</option>';
  const seen = new Set();
  relevant.forEach(u => {
    if(seen.has(u.employee_id)) return;
    seen.add(u.employee_id);
    hodOpts += '<option value="'+u.employee_id+'"'+(u.employee_id===meta.hod_id?' selected':'')+'>'+u.employee_id+' - '+u.name+' ('+u.role+')</option>';
  });
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:480px;max-height:80vh;overflow-y:auto">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">Edit Department</h3>';
  html += '<div class="form-group"><label>Department Name</label><input id="mdept-edit-name" value="'+item.value+'"></div>';
  html += '<div class="form-group"><label>HOD (Head of Department)</label><select id="mdept-edit-hod" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">'+hodOpts+'</select></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn btn-outline" onclick="document.getElementById(\'dept-master-modal\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitEditDeptMaster(\''+itemId+'\')">Save</button></div></div></div>';
  document.getElementById('dept-master-modal').innerHTML = html;
}

async function submitEditDeptMaster(itemId) {
  const item = (_masterData['department']||[]).find(i=>i.item_id===itemId);
  if(!item) return;
  const meta = item.metadata || {};
  const deptId = meta.department_id || itemId;
  const name = (document.getElementById('mdept-edit-name').value||'').trim();
  const hodId = document.getElementById('mdept-edit-hod').value;
  if(!name) return alert('Department name required');
  try {
    const body = {name:name, hod_id:hodId};
    const res = await fetch(API+'/departments/'+deptId+'?updated_by='+currentUser.employee_id, { method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
    if(res.ok) {
      alert('Department updated!');
      const masRes = await fetch(API+'/masters'); _masterData = await masRes.json();
      document.getElementById('dept-master-modal').innerHTML = '';
      renderMasterContent();
    } else { const d = await res.json(); alert(d.detail || 'Failed'); }
  } catch(e) { alert('Error: '+e.message); }
}

async function deactivateDeptMaster(itemId) {
  if(!confirm('Deactivate this department?')) return;
  const item = (_masterData['department']||[]).find(i=>i.item_id===itemId);
  if(!item) return;
  const meta = item.metadata || {};
  const deptId = meta.department_id || itemId;
  try {
    const res = await fetch(API+'/departments/'+deptId+'/deactivate?updated_by='+currentUser.employee_id, { method:'POST' });
    if(res.ok) {
      alert('Department deactivated');
      const masRes = await fetch(API+'/masters'); _masterData = await masRes.json();
      renderMasterContent();
    } else { const d = await res.json(); alert(d.detail || 'Failed'); }
  } catch(e) { alert('Error: '+e.message); }
}

// ---- SIMPLE MASTER TAB (for employment_type, designation, etc.) ----
function renderSimpleMasterTab() {
  const items = _masterData[_activeMasterTab] || [];
  const label = MASTER_LABELS[_activeMasterTab] || _activeMasterTab;
  let html = '';
  // Add form
  html += '<div style="display:flex;gap:8px;margin-bottom:16px;align-items:center">';
  html += '<input id="master-new-value" placeholder="Add new '+label+' value..." style="flex:1;padding:10px 14px;border:1px solid #E0C4CB;border-radius:8px;font-size:14px;outline:none">';
  html += '<button onclick="addMasterItem()" style="padding:10px 20px;background:#C04365;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer;font-size:14px">+ Add</button>';
  html += '</div>';
  if(items.length === 0) {
    html += '<div style="text-align:center;padding:30px;color:#999;font-size:14px">No items in this category yet. Add one above.</div>';
  } else {
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:10px">';
    for(const item of items) {
      html += '<div id="master-item-'+item.item_id+'" style="display:flex;align-items:center;gap:8px;background:#FDF5F7;padding:10px 14px;border-radius:10px;border:1px solid #F0D4DB">';
      html += '<input id="master-val-'+item.item_id+'" value="'+item.value+'" style="flex:1;border:1px solid transparent;background:transparent;font-size:14px;padding:4px 6px;border-radius:4px;outline:none;color:#333" onfocus="this.style.borderColor=\'#C04365\';this.style.background=\'#fff\'" onblur="this.style.borderColor=\'transparent\';this.style.background=\'transparent\'">';
      html += '<button onclick="saveMasterItem(\''+item.item_id+'\')" style="padding:4px 10px;background:#4CAF50;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer" title="Save">Save</button>';
      html += '<button onclick="deleteMasterItem(\''+item.item_id+'\')" style="padding:4px 10px;background:#EF5350;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer" title="Delete">X</button>';
      html += '</div>';
    }
    html += '</div>';
  }
  return html;
}

async function addMasterItem() {
  const inp = document.getElementById('master-new-value');
  if(!inp || !inp.value.trim()) return alert('Please enter a value');
  const val = _activeMasterTab === 'role' ? inp.value.trim().toLowerCase().replace(/\s+/g,'_') : inp.value.trim().toUpperCase();
  try {
    const res = await fetch(API+'/masters', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({master_type:_activeMasterTab, value:val}) });
    const data = await res.json();
    if(!res.ok) return alert(data.detail || 'Failed to add');
    if(!_masterData[_activeMasterTab]) _masterData[_activeMasterTab] = [];
    _masterData[_activeMasterTab].push(data);
    _masterData[_activeMasterTab].sort((a,b) => a.value.localeCompare(b.value));
    inp.value = '';
    renderMasterContent();
  } catch(e) { alert('Error adding item'); }
}

async function saveMasterItem(itemId) {
  const inp = document.getElementById('master-val-'+itemId);
  if(!inp || !inp.value.trim()) return alert('Value cannot be empty');
  const val = _activeMasterTab === 'role' ? inp.value.trim().toLowerCase().replace(/\s+/g,'_') : inp.value.trim().toUpperCase();
  try {
    const res = await fetch(API+'/masters/'+itemId, { method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({value:val}) });
    if(!res.ok) { const d = await res.json(); return alert(d.detail || 'Failed to save'); }
    const item = (_masterData[_activeMasterTab]||[]).find(i => i.item_id === itemId);
    if(item) item.value = val;
    renderMasterContent();
  } catch(e) { alert('Error saving item'); }
}

async function deleteMasterItem(itemId) {
  if(!confirm('Delete this item?')) return;
  try {
    const res = await fetch(API+'/masters/'+itemId, { method:'DELETE' });
    if(!res.ok) return alert('Failed to delete');
    _masterData[_activeMasterTab] = (_masterData[_activeMasterTab]||[]).filter(i => i.item_id !== itemId);
    renderMasterContent();
  } catch(e) { alert('Error deleting item'); }
}

// ==================== TEAM ASSIGNMENT ====================
let _taEmployees = [];
let _taManagers = [];
let _taBranches = [];
let _taSelectedBranch = '';
let _taSelectedField = 'manager_id';

async function renderTeamAssignment(c) {
  c.innerHTML = '<div style="text-align:center;padding:40px"><div class="spinner"></div><p>Loading team assignment data...</p></div>';
  
  try {
    const [empRes, mgrRes, brRes] = await Promise.all([
      fetch(API+'/users/team-assignments'),
      fetch(API+'/users/managers-list'),
      fetch(API+'/branches')
    ]);
    _taEmployees = await empRes.json();
    _taManagers = await mgrRes.json();
    _taBranches = (await brRes.json()) || [];
  } catch(e) {
    c.innerHTML = '<div class="placeholder"><h3>Error loading data</h3><p>'+e.message+'</p></div>';
    return;
  }
  
  let html = '<div style="margin-bottom:20px">';
  html += '<p style="color:#666;margin-bottom:16px">Assign managers, directors, and HODs to employees. Select a branch, choose the field to assign, pick employees, and save.</p>';
  
  // Filters row
  html += '<div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:16px">';
  
  // Branch filter
  html += '<div style="flex:1;min-width:200px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Branch</label>';
  html += '<select id="ta-branch" onchange="taFilterBranch(this.value)" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  html += '<option value="">All Branches</option>';
  const branchSet = [...new Set(_taEmployees.map(e => e.branch_id).filter(Boolean))].sort();
  branchSet.forEach(b => { html += '<option value="'+b+'">'+b+'</option>'; });
  html += '</select></div>';
  
  // Assignment field
  html += '<div style="flex:1;min-width:200px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Assignment Field</label>';
  html += '<select id="ta-field" onchange="_taSelectedField=this.value;taRenderTable()" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  html += '<option value="manager_id">Manager</option>';
  html += '<option value="director_id">Director</option>';
  html += '<option value="hod_id">HOD</option>';
  html += '<option value="reviewer_1">Reviewer 1</option>';
  html += '<option value="reviewer_2">Reviewer 2</option>';
  html += '<option value="reviewer_3">Reviewer 3</option>';
  html += '</select></div>';
  
  // Assign to dropdown
  html += '<div style="flex:1;min-width:250px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Assign Selected To</label>';
  html += '<select id="ta-assign-to" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  html += '<option value="">-- Select --</option>';
  _taManagers.sort((a,b) => a.name.localeCompare(b.name)).forEach(m => {
    html += '<option value="'+m.employee_id+'">'+m.employee_id+' - '+m.name+' ('+m.role+')</option>';
  });
  html += '</select></div>';
  
  // Buttons
  html += '<div style="display:flex;gap:8px">';
  html += '<button class="btn btn-primary" onclick="taBulkAssign()" style="white-space:nowrap">Assign Selected</button>';
  html += '<button class="btn btn-outline" onclick="taClearSelected()" style="white-space:nowrap">Clear Selected</button>';
  html += '</div>';
  
  html += '</div>';
  
  // Select all / count
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">';
  html += '<label style="font-size:13px;cursor:pointer"><input type="checkbox" id="ta-select-all" onchange="taToggleAll(this.checked)" style="margin-right:6px">Select All</label>';
  html += '<span id="ta-selected-count" style="font-size:12px;color:#888">0 selected</span>';
  html += '</div>';
  
  // Table container
  html += '<div id="ta-table-container" style="overflow-x:auto"></div>';
  html += '</div>';
  
  c.innerHTML = html;
  taRenderTable();
}

function taFilterBranch(val) {
  _taSelectedBranch = val;
  taRenderTable();
}

function taRenderTable() {
  const field = _taSelectedField;
  const fieldLabel = {manager_id:'Manager',director_id:'Director',hod_id:'HOD',reviewer_1:'Reviewer 1',reviewer_2:'Reviewer 2',reviewer_3:'Reviewer 3'}[field] || field;
  
  let filtered = _taEmployees;
  if (_taSelectedBranch) filtered = filtered.filter(e => e.branch_id === _taSelectedBranch);
  
  // Build a lookup for manager names
  const mgrMap = {};
  _taManagers.forEach(m => { mgrMap[m.employee_id] = m.name; });
  // Also include all employees for lookup
  _taEmployees.forEach(e => { if (!mgrMap[e.employee_id]) mgrMap[e.employee_id] = e.name; });
  
  let html = '<table style="width:100%;border-collapse:collapse;font-size:13px">';
  html += '<tr style="background:#F8E8EC">';
  html += '<th style="padding:10px 8px;text-align:left;width:40px"></th>';
  html += '<th style="padding:10px 8px;text-align:left">Employee ID</th>';
  html += '<th style="padding:10px 8px;text-align:left">Name</th>';
  html += '<th style="padding:10px 8px;text-align:left">Role</th>';
  html += '<th style="padding:10px 8px;text-align:left">Branch</th>';
  html += '<th style="padding:10px 8px;text-align:left">Department</th>';
  html += '<th style="padding:10px 8px;text-align:left">Current '+fieldLabel+'</th>';
  html += '</tr>';
  
  filtered.sort((a,b) => (a.branch_id||'').localeCompare(b.branch_id||'') || (a.name||'').localeCompare(b.name||'')).forEach(emp => {
    const currentVal = emp[field] || '';
    const currentName = currentVal ? (mgrMap[currentVal] || currentVal) : '';
    const badge = currentVal ? '<span style="background:#E8F5E9;color:#2E7D32;padding:2px 8px;border-radius:4px;font-size:11px">'+currentVal+' - '+currentName+'</span>' : '<span style="color:#999;font-size:11px">Not assigned</span>';
    
    html += '<tr style="border-bottom:1px solid #f0f0f0">';
    html += '<td style="padding:8px"><input type="checkbox" class="ta-checkbox" data-eid="'+emp.employee_id+'" onchange="taUpdateCount()"></td>';
    html += '<td style="padding:8px;font-weight:600">'+emp.employee_id+'</td>';
    html += '<td style="padding:8px">'+(emp.name||'')+'</td>';
    html += '<td style="padding:8px"><span style="text-transform:capitalize;font-size:11px;background:#F3E8FF;color:#7C3AED;padding:2px 6px;border-radius:4px">'+(emp.role||'')+'</span></td>';
    html += '<td style="padding:8px">'+(emp.branch_id||'')+'</td>';
    html += '<td style="padding:8px">'+(emp.department||'')+'</td>';
    html += '<td style="padding:8px">'+badge+'</td>';
    html += '</tr>';
  });
  
  if (filtered.length === 0) {
    html += '<tr><td colspan="7" style="padding:20px;text-align:center;color:#999">No employees found</td></tr>';
  }
  
  html += '</table>';
  document.getElementById('ta-table-container').innerHTML = html;
  taUpdateCount();
}

function taToggleAll(checked) {
  document.querySelectorAll('.ta-checkbox').forEach(cb => { cb.checked = checked; });
  taUpdateCount();
}

function taUpdateCount() {
  const checked = document.querySelectorAll('.ta-checkbox:checked').length;
  const el = document.getElementById('ta-selected-count');
  if (el) el.textContent = checked + ' selected';
}

function taGetSelectedIds() {
  return Array.from(document.querySelectorAll('.ta-checkbox:checked')).map(cb => cb.dataset.eid);
}

async function taBulkAssign() {
  const ids = taGetSelectedIds();
  if (ids.length === 0) { alert('Please select at least one employee'); return; }
  
  const assignTo = document.getElementById('ta-assign-to').value;
  if (!assignTo) { alert('Please select who to assign to'); return; }
  
  const field = _taSelectedField;
  const fieldLabel = {manager_id:'Manager',director_id:'Director',hod_id:'HOD',reviewer_1:'Reviewer 1',reviewer_2:'Reviewer 2',reviewer_3:'Reviewer 3'}[field];
  
  if (!confirm('Assign '+fieldLabel+' = '+assignTo+' to '+ids.length+' employee(s)?')) return;
  
  try {
    const res = await fetch(API+'/users/bulk-assign', {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ field: field, value: assignTo, employee_ids: ids })
    });
    const data = await res.json();
    if (res.ok) {
      alert('Updated '+data.modified_count+' employees!');
      // Refresh data
      const empRes = await fetch(API+'/users/team-assignments');
      _taEmployees = await empRes.json();
      taRenderTable();
    } else {
      alert('Error: '+(data.detail || 'Unknown error'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function taClearSelected() {
  const ids = taGetSelectedIds();
  if (ids.length === 0) { alert('Please select at least one employee'); return; }
  
  const field = _taSelectedField;
  const fieldLabel = {manager_id:'Manager',director_id:'Director',hod_id:'HOD',reviewer_1:'Reviewer 1',reviewer_2:'Reviewer 2',reviewer_3:'Reviewer 3'}[field];
  
  if (!confirm('Clear '+fieldLabel+' for '+ids.length+' employee(s)?')) return;
  
  try {
    const res = await fetch(API+'/users/clear-assign', {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ field: field, value: '', employee_ids: ids })
    });
    const data = await res.json();
    if (res.ok) {
      alert('Cleared '+fieldLabel+' for '+data.modified_count+' employees!');
      const empRes = await fetch(API+'/users/team-assignments');
      _taEmployees = await empRes.json();
      taRenderTable();
    } else {
      alert('Error: '+(data.detail || 'Unknown error'));
    }
  } catch(e) { alert('Error: '+e.message); }
}



// ==================== TICKET VISIBILITY SETTINGS ====================

async function renderTicketVisibilitySettings(c) {
  if(!currentUser.is_admin) {
    c.innerHTML = '<div class="card"><h3>Access Denied</h3><p>Only admins can manage ticket visibility.</p></div>';
    return;
  }

  let settings = [];
  try { const r = await fetch(API+'/ticket-visibility-settings'); settings = await r.json(); } catch(e) {}

  const levelLabels = {all:'All Tickets',branch:'Branch Only',own:'Own Only'};
  const levelColors = {all:'#22C55E',branch:'#3B82F6',own:'#F59E0B'};
  const roleLabels = {superadmin:'Super Admin',chairman:'Chairman',md:'Managing Director',coo:'COO',hr:'HR',director:'Director',manager:'Manager',it_engineer:'IT Engineer',it_manager:'IT Manager',employee:'Employee'};
  const roleOrder = ['superadmin','chairman','md','coo','hr','director','manager','it_engineer','it_manager','employee'];

  let html = '<div class="page-header"><h2>Ticket Visibility Settings</h2></div>';

  // Info box
  html += '<div class="card" style="border-left:4px solid #C04365;margin-bottom:20px">';
  html += '<h3 style="margin:0 0 8px">How Ticket Visibility Works</h3>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>All Tickets</strong> — Employee sees every ticket across the organization</p>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>Branch Only</strong> — Employee sees all tickets from their branch + any ticket they created, assigned to, or need their approval (even from other branches)</p>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>Own Only</strong> — Employee sees only tickets they created, are assigned to, or need their approval</p>';
  html += '<p style="margin:0;font-size:12px;color:#999">Employee-specific overrides take priority over role-based defaults. If no setting exists, the system uses built-in defaults (COO/HR/Super Admin = All, Directors = Branch, Others = Own).</p>';
  html += '</div>';

  // Add new rule form
  html += '<div class="card" style="margin-bottom:20px" data-testid="visibility-add-form">';
  html += '<h3>Add Visibility Rule</h3>';
  html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr auto;gap:12px;align-items:end">';
  html += '<div class="form-group"><label>Type</label><select id="vis-type" onchange="document.getElementById(\'vis-role-group\').style.display=this.value===\'role\'?\'block\':\'none\';document.getElementById(\'vis-emp-group\').style.display=this.value===\'employee\'?\'block\':\'none\'"><option value="employee">Employee Override</option><option value="role">Role Default</option></select></div>';
  html += '<div class="form-group" id="vis-emp-group"><label>Employee ID</label><input id="vis-emp-id" placeholder="e.g. 006"></div>';
  html += '<div class="form-group" id="vis-role-group" style="display:none"><label>Role</label><select id="vis-role">';
  roleOrder.forEach(r => { html += '<option value="'+r+'">'+(roleLabels[r]||r)+'</option>'; });
  html += '</select></div>';
  html += '<div class="form-group"><label>Visibility Level</label><select id="vis-level"><option value="all">All Tickets</option><option value="branch">Branch Only</option><option value="own">Own Only</option></select></div>';
  html += '<button class="btn btn-primary" onclick="saveVisibilitySetting()" data-testid="visibility-save-btn">Save</button>';
  html += '</div></div>';

  // Current rules table
  html += '<div class="card" data-testid="visibility-rules-table">';
  html += '<h3>Current Visibility Rules ('+settings.length+')</h3>';
  if(!settings.length) {
    html += '<p style="color:#999;font-size:13px">No custom rules. System defaults apply (COO/HR/Super Admin = All, Directors = Branch, Others = Own).</p>';
  } else {
    html += '<table><tr><th>Type</th><th>ID / Role</th><th>Name</th><th>Branch</th><th>Visibility</th><th>Actions</th></tr>';
    settings.forEach(s => {
      const isEmp = !!s.employee_id;
      const levelColor = levelColors[s.visibility_level] || '#999';
      const displayRole = isEmp ? (s.employee_id) : (roleLabels[s.role] || s.role);
      html += '<tr>';
      html += '<td><span style="background:'+(isEmp?'#E0E7FF':'#FEF3C7')+';color:'+(isEmp?'#3730A3':'#92400E')+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+(isEmp?'Employee':'Role')+'</span></td>';
      html += '<td><strong>'+displayRole+'</strong></td>';
      html += '<td>'+(s.employee_name || '-')+'</td>';
      html += '<td>'+(s.branch_id || '-')+'</td>';
      html += '<td><span style="background:'+levelColor+'20;color:'+levelColor+';padding:3px 10px;border-radius:4px;font-size:12px;font-weight:600">'+(levelLabels[s.visibility_level]||s.visibility_level)+'</span></td>';
      html += '<td><select style="font-size:12px;padding:4px 6px;border:1px solid #ddd;border-radius:4px;margin-right:6px" onchange="editVisibilitySetting(\''+(s.employee_id||'')+'\',\''+(s.role||'')+'\',this.value)"><option value="all"'+(s.visibility_level==='all'?' selected':'')+'>All Tickets</option><option value="branch"'+(s.visibility_level==='branch'?' selected':'')+'>Branch Only</option><option value="own"'+(s.visibility_level==='own'?' selected':'')+'>Own Only</option></select>';
      html += '<button class="btn btn-outline btn-sm" style="color:#EF4444;border-color:#EF4444" onclick="deleteVisibilitySetting(\''+(s.employee_id||s.role)+'\')">Remove</button></td>';
      html += '</tr>';
    });
    html += '</table>';
  }
  html += '</div>';

  c.innerHTML = html;
}

async function saveVisibilitySetting() {
  const type = document.getElementById('vis-type').value;
  const level = document.getElementById('vis-level').value;
  const body = {visibility_level: level};

  if(type === 'employee') {
    const empId = document.getElementById('vis-emp-id').value.trim();
    if(!empId) { alert('Please enter Employee ID'); return; }
    body.employee_id = empId;
  } else {
    body.role = document.getElementById('vis-role').value;
  }

  try {
    const r = await fetch(API+'/ticket-visibility-settings', {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d = await r.json();
    if(d.success) {
      alert('Visibility setting saved!');
      renderTicketVisibilitySettings(document.getElementById('content'));
    } else {
      alert('Error: '+(d.detail||'Unknown error'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function editVisibilitySetting(empId, role, newLevel) {
  const body = {visibility_level: newLevel};
  if(empId) body.employee_id = empId;
  else body.role = role;

  try {
    const r = await fetch(API+'/ticket-visibility-settings', {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d = await r.json();
    if(!d.success) alert('Error: '+(d.detail||'Unknown error'));
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteVisibilitySetting(identifier) {
  if(!confirm('Remove visibility rule for "'+identifier+'"?')) return;
  try {
    const r = await fetch(API+'/ticket-visibility-settings/'+identifier, {method:'DELETE'});
    const d = await r.json();
    if(d.success) {
      alert('Rule removed!');
      renderTicketVisibilitySettings(document.getElementById('content'));
    } else {
      alert('Error: '+(d.detail||'Not found'));
    }
  } catch(e) { alert('Error: '+e.message); }
}
