/* global API, currentUser, normalizeBranch, fmtDate, fmtDateTime, fmtDateTimeGST, navigate, checkAuth, renderPage, toggleAdminAccess, loadUserPermsById */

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
      const lastLogin = e.last_login ? fmtDateTime(e.last_login) : 'Never';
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
      const ts = log.timestamp ? fmtDateTime(log.timestamp) : '-';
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
    html += '<div id="app-builds-card"></div>';
    c.innerHTML = html;
    _renderAppBuildsCard();
  } catch(e) { c.innerHTML = '<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

// pt.401 — App builds: who is still on an old Nishka One build (they cannot see the in-app banner) + the banner policy
async function _renderAppBuildsCard() {
  const box = document.getElementById('app-builds-card');
  if (!box) return;
  try {
    const [fRes, pRes] = await Promise.all([fetch(API+'/app-update/fleet'), fetch(API+'/app-update/policy')]);
    if (!fRes.ok || !pRes.ok) throw new Error('App builds: HTTP ' + (fRes.ok ? pRes.status : fRes.status));
    const fleet = await fRes.json(), pol = await pRes.json();
    const esc = (v) => String(v ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
    let h = '<div class="card" data-testid="app-builds-card" style="border-left:4px solid #1D4ED8;margin-top:20px"><h3 style="color:#1D4ED8;margin:0 0 4px"><i class="fas fa-mobile-alt" style="margin-right:8px"></i>App Builds &amp; Update Nudge</h3>';
    h += '<p style="color:#666;font-size:13px;margin-bottom:16px">Employees on a build older than <b>'+esc(fleet.min_build)+'</b> see a gentle "update your app" banner on Home. Builds from before the nudge existed show as <b>legacy</b> — they cannot see the banner, so nudge them directly.</p>';
    h += '<div style="display:flex;gap:16px;margin-bottom:18px;flex-wrap:wrap">';
    h += '<div style="background:#EFF6FF;padding:14px 22px;border-radius:10px;text-align:center"><div data-testid="app-builds-latest" style="font-size:20px;font-weight:700;color:#1E40AF">'+esc(fleet.latest_build)+'</div><div style="font-size:11px;color:#1E40AF">Latest build (this server)</div></div>';
    h += '<div style="background:#FEE2E2;padding:14px 22px;border-radius:10px;text-align:center"><div data-testid="app-builds-outdated-count" style="font-size:28px;font-weight:700;color:#991B1B">'+fleet.outdated.length+'</div><div style="font-size:11px;color:#991B1B">On an old build</div></div>';
    h += '<div style="background:#DCFCE7;padding:14px 22px;border-radius:10px;text-align:center"><div data-testid="app-builds-current-count" style="font-size:28px;font-weight:700;color:#166534">'+fleet.current.length+'</div><div style="font-size:11px;color:#166534">Up to date</div></div>';
    h += '</div>';
    // policy editor
    h += '<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:14px;margin-bottom:18px">';
    h += '<div style="font-weight:700;color:#334155;font-size:13px;margin-bottom:10px">Banner settings</div>';
    h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;font-size:12.5px">';
    h += '<label style="display:flex;flex-direction:column;gap:4px;grid-column:1/-1">Message<textarea id="aub-message" data-testid="app-update-message-input" rows="2" style="padding:8px;border:1px solid #CBD5E1;border-radius:6px;font:inherit">'+esc(pol.message)+'</textarea></label>';
    h += '<label style="display:flex;flex-direction:column;gap:4px">Minimum build (blank = latest '+esc(fleet.latest_build)+')<input id="aub-min" data-testid="app-update-min-build-input" value="'+esc(pol.min_build)+'" placeholder="'+esc(fleet.latest_build)+'" style="padding:8px;border:1px solid #CBD5E1;border-radius:6px"></label>';
    h += '<label style="display:flex;align-items:center;gap:8px;margin-top:18px"><input type="checkbox" id="aub-enabled" data-testid="app-update-enabled-input" '+(pol.enabled ? 'checked' : '')+'> Show the banner to old builds</label>';
    h += '<label style="display:flex;flex-direction:column;gap:4px">Android download link<input id="aub-android" data-testid="app-update-android-input" value="'+esc(pol.android_url)+'" placeholder="https://… (APK / Play Store)" style="padding:8px;border:1px solid #CBD5E1;border-radius:6px"></label>';
    h += '<label style="display:flex;flex-direction:column;gap:4px">iOS download link<input id="aub-ios" data-testid="app-update-ios-input" value="'+esc(pol.ios_url)+'" placeholder="https://… (TestFlight / App Store)" style="padding:8px;border:1px solid #CBD5E1;border-radius:6px"></label>';
    h += '</div>';
    h += '<div style="margin-top:10px"><button data-testid="app-update-policy-save" onclick="_saveAppUpdatePolicy()" style="padding:8px 18px;background:#1D4ED8;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer;font-size:12.5px">Save banner settings</button></div>';
    h += '</div>';
    // fleet table
    const rows = fleet.outdated.concat(fleet.current);
    h += '<table data-testid="app-builds-table" style="width:100%;font-size:12.5px"><tr style="background:#f8f8f8"><th style="padding:8px;text-align:left">Employee</th><th style="padding:8px;text-align:left">Role</th><th style="padding:8px;text-align:left">Store</th><th style="padding:8px;text-align:left">Build</th><th style="padding:8px;text-align:left">Platform</th><th style="padding:8px;text-align:left">Last seen</th></tr>';
    if (!rows.length) h += '<tr><td colspan="6" style="padding:12px;color:#888">No app sign-ins recorded yet — the fleet fills in as employees open the app.</td></tr>';
    rows.forEach(r => {
      const badge = r.outdated
        ? '<span style="background:#FEE2E2;color:#991B1B;padding:2px 8px;border-radius:12px;font-weight:700">'+esc(r.app_build || 'legacy')+'</span>'
        : '<span style="background:#DCFCE7;color:#166534;padding:2px 8px;border-radius:12px;font-weight:700">'+esc(r.app_build)+'</span>';
      h += '<tr data-testid="app-build-row-'+esc(r.employee_id)+'"><td style="padding:8px;font-weight:600">'+esc(r.employee_id)+' · '+esc(r.name || '')+'</td><td style="padding:8px;color:#666">'+esc(r.role || '')+'</td><td style="padding:8px;color:#666">'+esc(r.branch_id || '')+'</td><td style="padding:8px">'+badge+'</td><td style="padding:8px;color:#666">'+esc(r.app_platform || '')+(r.app_version ? ' · v'+esc(r.app_version) : '')+'</td><td style="padding:8px;color:#666">'+(r.app_seen_at ? fmtDateTime(r.app_seen_at) : '-')+'</td></tr>';
    });
    h += '</table></div>';
    box.innerHTML = h;
  } catch (e) { box.innerHTML = '<div class="card" style="margin-top:20px"><h3>App builds</h3><p style="color:red">'+e.message+'</p></div>'; }
}

async function _saveAppUpdatePolicy() {
  const body = {
    message: (document.getElementById('aub-message').value || '').trim(),
    min_build: (document.getElementById('aub-min').value || '').trim(),
    enabled: document.getElementById('aub-enabled').checked,
    android_url: (document.getElementById('aub-android').value || '').trim(),
    ios_url: (document.getElementById('aub-ios').value || '').trim(),
  };
  const res = await fetch(API+'/app-update/policy', { method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) });
  if (!res.ok) { const e = await res.json().catch(() => ({})); alert('Could not save: ' + (e.detail || res.status)); return; }
  alert('Banner settings saved');
  _renderAppBuildsCard();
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
        const ts = log.timestamp ? fmtDateTime(log.timestamp) : '-';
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
        const lastLogin = s.last_login ? fmtDateTime(s.last_login) : '-';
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
        html += '<tr style="background:#FEF2F2"><td style="font-size:12px">'+(s.timestamp?fmtDateTime(s.timestamp):'-')+'</td>';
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
        const ts = l.timestamp ? fmtDateTime(l.timestamp) : '-';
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
  // pt.126.14 — land on the first module this user can open (Dashboard is now a
  // grantable module, so scoped users may not have it). pt.252 — honours
  // ?page=&fix_batch= deep links from the unassigned-rows alert.
  if (typeof _landAfterAuth === 'function') { _landAfterAuth(); }
  else {
    var _land = (typeof _firstNavKey !== 'undefined' && _firstNavKey) ? _firstNavKey : 'dashboard';
    if (typeof navigate === 'function') { navigate(_land); } else { renderPage(_land); }
  }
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
    const [usersRes, lockedRes] = await Promise.all([
      fetch(API+'/users'),
      fetch(API+'/locked-accounts').catch(()=>null)
    ]);
    const users = await usersRes.json();
    let lockedSet = new Set();
    try { if (lockedRes && lockedRes.ok) { const ld = await lockedRes.json(); (ld.locked||[]).forEach(id=>lockedSet.add(id)); } } catch(e){ /* locked list optional */ }
    users.sort((a,b) => a.employee_id.localeCompare(b.employee_id));

    // Default password = employee Date of Birth as DDMMYYYY (e.g. 1986-10-25 -> 25101986).
    // Employees with no DOB on record fall back to "1".
    function _defaultPwd(dob){
      if(!dob) return {pw:'1', hasDob:false};
      const s=String(dob).trim();
      let m=s.match(/^(\d{4})-(\d{2})-(\d{2})/);
      if(m) return {pw:m[3]+m[2]+m[1], hasDob:true};
      m=s.match(/^(\d{2})[/-](\d{2})[/-](\d{4})$/);
      if(m) return {pw:m[1]+m[2]+m[3], hasDob:true};
      return {pw:'1', hasDob:false};
    }
    const missingDob = users.filter(u => !_defaultPwd(u.date_of_birth).hasDob).length;

    let html = '<div class="card"><h3>Password Management</h3>';
    html += '<p style="color:#666;margin-bottom:16px">Each employee\'s default password is their <strong>Date of Birth in DDMMYYYY</strong> format (e.g. 25-10-1986 → <strong>25101986</strong>). Employees with no DOB on record default to <strong>1</strong> until a DOB is added. The default stays valid until the employee changes it. Resetting also unlocks a locked account.</p>';

    html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:20px">';
    html += '<div style="text-align:center;padding:16px;background:#DBEAFE;border-radius:8px"><h2 style="color:#1D4ED8;margin:0">'+users.length+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Total Employees</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#FEE2E2;border-radius:8px"><h2 style="color:#EF4444;margin:0" data-testid="locked-count">'+lockedSet.size+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Locked Accounts</p></div>';
    html += '<div style="text-align:center;padding:16px;background:#FEF3C7;border-radius:8px"><h2 style="color:#B45309;margin:0" data-testid="missing-dob-count">'+missingDob+'</h2><p style="color:#666;font-size:12px;margin:4px 0 0">Missing DOB (default 1)</p></div>';
    html += '</div>';

    html += '<div style="margin-bottom:16px"><input type="text" id="pwd-search" placeholder="Search by ID, name or department..." oninput="filterPasswordTable(this.value)" style="padding:10px;border:1px solid #ddd;border-radius:8px;width:100%;max-width:500px;font-size:14px"></div>';

    html += '<div style="overflow-x:auto"><table id="pwd-table"><tr><th>Employee ID</th><th>Name</th><th>Department</th><th>Role</th><th>Current Password</th><th>Status</th><th>Actions</th></tr>';

    users.forEach(u => {
      const isLocked = lockedSet.has(u.employee_id);
      const statusColor = isLocked ? '#EF4444' : '#10B981';
      const statusText = isLocked ? 'Locked' : 'Active';
      const nm = (u.name||'Unknown').replace(/'/g,"\\'");

      html += '<tr data-search="'+(u.employee_id||'')+' '+(u.name||'')+' '+(u.department||'')+'">';
      html += '<td><strong>'+(u.employee_id||'')+'</strong></td>';
      html += '<td>'+(u.name||'Unknown')+'</td>';
      html += '<td>'+(u.department||'-')+'</td>';
      html += '<td><span style="background:#F8E8EC;color:#C04365;padding:2px 8px;border-radius:4px;font-size:11px">'+(u.role||'employee').toUpperCase()+'</span></td>';
      const _dp = _defaultPwd(u.date_of_birth);
      html += '<td style="font-family:monospace;font-weight:600">'+_dp.pw+(_dp.hasDob?'':' <span style="color:#B45309;font-weight:400;font-size:10px">(no DOB)</span>')+'</td>';
      html += '<td><span style="background:'+statusColor+'20;color:'+statusColor+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+statusText+'</span></td>';
      html += '<td style="white-space:nowrap">';
      if (isLocked) {
        html += '<button class="btn" data-testid="unlock-btn-'+u.employee_id+'" style="background:#F59E0B;color:#fff;padding:4px 12px;font-size:11px;margin-right:6px" onclick="unlockEmployeeAccount(\''+u.employee_id+'\',\''+nm+'\')">Unlock</button>';
      }
      html += '<button class="btn" data-testid="reset-pwd-btn-'+u.employee_id+'" style="background:#EF4444;color:#fff;padding:4px 12px;font-size:11px" onclick="resetEmployeePassword(\''+u.employee_id+'\',\''+nm+'\')">Reset to Default</button>';
      html += '</td></tr>';
    });

    html += '</table></div></div>';
    // pt.249 — lockout rules (incl. Impersonation Auto-Lock) are tunable right here for admins
    if (currentUser && (currentUser.is_admin || String(currentUser.role||'').toLowerCase() === 'superadmin')) {
      html += '<div class="card" style="margin-top:20px;border-left:4px solid #DC3545" id="lockout-settings-card" data-testid="pm-lockout-card"><h3 style="color:#DC3545;margin:0 0 8px"><i class="fas fa-user-lock" style="margin-right:6px"></i>Account Lockout Rules</h3>';
      html += '<p style="color:#666;font-size:13px;margin:0 0 12px">Failed-password lockout and the <b>Impersonation Auto-Lock</b> (blocked attempts to act as another user). Changes apply immediately.</p>';
      html += '<div id="lockout-fields"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    }
    c.innerHTML = html;
    if (document.getElementById('lockout-fields') && typeof loadLockoutSettings === 'function') loadLockoutSettings();

    window._pwdErr = function(d) {
      if (!d) return 'Request failed';
      if (typeof d.detail === 'string') return d.detail;
      if (Array.isArray(d.detail)) return d.detail.map(x=>x.msg||JSON.stringify(x)).join('; ');
      if (d.detail) return JSON.stringify(d.detail);
      return d.message || 'Request failed';
    };

    window.filterPasswordTable = function(query) {
      const rows = document.querySelectorAll('#pwd-table tr[data-search]');
      const q = query.toLowerCase();
      rows.forEach(row => {
        const searchText = row.getAttribute('data-search').toLowerCase();
        row.style.display = searchText.includes(q) ? '' : 'none';
      });
    };

    window.resetEmployeePassword = async function(eid, name) {
      if (!confirm('Reset password for '+name+' ('+eid+') to their default (Date of Birth as DDMMYYYY, or 1 if no DOB on record)? This also unlocks the account, and they must set a new password as soon as they sign in.')) return;
      try {
        const res = await fetch(API+'/admin-reset-to-default', {
          method: 'POST',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({employee_id: eid, requested_by: currentUser.employee_id})
        });
        const d = await res.json().catch(()=>({}));
        if (res.ok) { alert('Password for '+eid+' reset to default ('+(d.has_dob?('DOB → '+d.default_password):'no DOB → 1')+') and account unlocked.\nThey will be asked to set a new password the moment they sign in.\n'+((d.whatsapp||{}).sent?'WhatsApp sent to '+(d.whatsapp.to||'their mobile')+'.':'WhatsApp NOT sent ('+((d.whatsapp||{}).reason||'no mobile on file')+') — please tell them yourself.')); renderPasswordManagement(c); }
        else { alert('Error: '+window._pwdErr(d)); }
      } catch(e) { alert('Error: '+e.message); }
    };

    window.unlockEmployeeAccount = async function(eid, name) {
      if (!confirm('Unlock account for '+name+' ('+eid+')?')) return;
      try {
        const res = await fetch(API+'/unlock-account/'+eid, {method:'POST'});
        const d = await res.json().catch(()=>({}));
        if (res.ok) { alert('Account '+eid+' unlocked'); renderPasswordManagement(c); }
        else { alert('Error: '+window._pwdErr(d)); }
      } catch(e) { alert('Error: '+e.message); }
    };
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}


// ========== DATABASE BACKUP ==========
async function renderDatabaseBackup(root) {
  root.innerHTML = '<div id="wb-host" style="margin-bottom:16px"></div><div id="dbb-cols"></div>';
  renderWeeklyBackupCard(document.getElementById('wb-host'));
  const c = document.getElementById('dbb-cols');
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

// ─── pt.577 — automatic weekly backup status (Sunday 02:00 UAE · last 8 kept · restore check · WhatsApp to admins) ───
let _wbTimer = null;
let _wbNote = null;
const _wbEsc = (v) => String(v ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
const _wbWhen = (iso) => iso ? new Date(iso).toLocaleString('en-GB', {timeZone: 'Asia/Dubai', weekday: 'short', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
const _wbMB = (b) => b ? (b / 1048576).toFixed(1) + ' MB' : '—';
const _WB_ST = {ok: ['#E8F5E9', '#2E7D32', 'OK'], failed: ['#FDECEA', '#B71C1C', 'Failed'], check_failed: ['#FFF3E0', '#E65100', 'Check failed'],
  running: ['#E3F2FD', '#1565C0', 'Running…'], uploaded: ['#E3F2FD', '#1565C0', 'Checking…']};

function _wbPill(st, id) {
  const [bg, fg, label] = _WB_ST[st] || ['#f0f0f0', '#555', st || '—'];
  return '<span data-testid="'+id+'" style="background:'+bg+';color:'+fg+';padding:2px 10px;border-radius:10px;font-size:11px;font-weight:700;white-space:nowrap">'+label+'</span>';
}

function _wbCheckCell(r) {
  const ck = r.check || {};
  if (ck.running || r.status === 'running' || r.status === 'uploaded') return '<span style="color:#1565C0">Checking…</span>';
  if (!ck.at) return '<span style="color:#999">—</span>';
  if (ck.ok) return '<span style="color:#2E7D32" title="Checked '+_wbEsc(_wbWhen(ck.at))+'">Every record read back · '+(ck.documents||0).toLocaleString()+' match</span>';
  return '<span style="color:#B71C1C">'+_wbEsc((ck.problems||[]).slice(0,2).join('; ') || 'Failed')+(ck.problem_count > 2 ? ' (+'+(ck.problem_count-2)+' more)' : '')+'</span>';
}

function _wbNotified(r) {
  const n = r.notified || [];
  if (!n.length) return '<span style="color:#999">'+(r.kind === 'manual' ? 'Manual — no message' : '—')+'</span>';
  const sent = n.filter(x => x.whatsapp === 'sent').length;
  return '<span title="'+_wbEsc(n.map(x => x.name+': '+x.whatsapp).join('\n'))+'">'+sent+' of '+n.length+' admins</span>';
}

function _wbRow(r) {
  const canCheck = r.path && !r.expired && r.status !== 'running' && r.status !== 'uploaded';
  return '<tr data-testid="wb-row-'+r.backup_id+'" style="border-top:1px solid #eee">' +
    '<td style="padding:8px">'+_wbEsc(_wbWhen(r.started_at))+'</td>' +
    '<td style="padding:8px">'+(r.kind === 'scheduled' ? 'Weekly' : 'By hand ('+_wbEsc(r.by)+')')+'</td>' +
    '<td style="padding:8px">'+_wbPill(r.status, 'wb-status-'+r.backup_id)+(r.error ? '<div style="color:#B71C1C;font-size:11px;margin-top:3px">'+_wbEsc(r.error)+'</div>' : '')+'</td>' +
    '<td style="padding:8px;text-align:right">'+_wbMB(r.size)+'</td>' +
    '<td style="padding:8px;text-align:right">'+(r.collections_count ?? '—')+'</td>' +
    '<td style="padding:8px;text-align:right">'+(r.documents != null ? r.documents.toLocaleString() : '—')+'</td>' +
    '<td style="padding:8px;font-size:12px" data-testid="wb-check-'+r.backup_id+'">'+_wbCheckCell(r)+'</td>' +
    '<td style="padding:8px;font-size:12px">'+_wbNotified(r)+'</td>' +
    '<td style="padding:8px">'+(canCheck ? '<button class="btn" data-testid="wb-recheck-'+r.backup_id+'" onclick="wbCheckAgain(\''+r.backup_id+'\')" style="padding:4px 10px;font-size:11px">Check again</button>' : '')+'</td></tr>';
}

async function renderWeeklyBackupCard(el) {
  if (!el) return;
  clearTimeout(_wbTimer);
  let d;
  try {
    const res = await fetch(API+'/backup/weekly');
    d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Could not load the weekly backup status');
  } catch (e) {
    el.innerHTML = '<div class="card" data-testid="wb-card"><h3 style="margin:0;color:#C04365">Weekly automatic backup</h3><p data-testid="wb-error" style="color:#B71C1C">'+_wbEsc(e.message)+'</p></div>';
    return;
  }
  const last = d.latest, ok = d.last_ok;
  let h = '<div class="card" data-testid="wb-card">';
  h += '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">';
  h += '<div><h3 style="margin:0;color:#C04365">Weekly automatic backup</h3>';
  h += '<p style="margin:4px 0 0;color:#666;font-size:13px" data-testid="wb-schedule">'+_wbEsc(d.schedule)+' · saved to file storage · last '+d.keep+' weekly backups kept · restore check after every backup · WhatsApp to every admin</p></div>';
  h += '<button class="btn btn-primary" data-testid="wb-run-btn" onclick="wbRunNow(this)"'+(d.running ? ' disabled style="opacity:0.5"' : '')+'>'+(d.running ? 'Backup running…' : 'Back up now')+'</button></div>';
  const note = _wbNote && Date.now() - _wbNote.at < 30000 ? _wbNote : null;
  h += '<div id="wb-msg" data-testid="wb-msg" style="font-size:13px;margin-top:8px;color:'+(note ? note.color : '#333')+'">'+(note ? _wbEsc(note.text) : '')+'</div>';
  h += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:14px 0">';
  h += '<div style="padding:12px;border:1px solid #eee;border-radius:8px" data-testid="wb-latest"><div style="font-size:11px;color:#888;font-weight:700">LATEST</div>' +
       (last ? '<div style="margin-top:4px">'+_wbPill(last.status, 'wb-latest-status')+'</div><div style="font-size:12px;color:#555;margin-top:4px">'+_wbEsc(_wbWhen(last.started_at))+'</div>' : '<div style="font-size:13px;color:#999;margin-top:4px">No backup yet</div>') + '</div>';
  h += '<div style="padding:12px;border:1px solid #eee;border-radius:8px" data-testid="wb-last-ok"><div style="font-size:11px;color:#888;font-weight:700">LAST GOOD BACKUP</div>' +
       (ok ? '<div style="font-size:13px;font-weight:700;margin-top:4px">'+_wbEsc(_wbWhen(ok.started_at))+'</div><div style="font-size:12px;color:#555">'+_wbMB(ok.size)+' · '+(ok.documents||0).toLocaleString()+' records</div>' : '<div style="font-size:13px;color:#999;margin-top:4px">—</div>') + '</div>';
  h += '<div style="padding:12px;border:1px solid #eee;border-radius:8px" data-testid="wb-next"><div style="font-size:11px;color:#888;font-weight:700">NEXT AUTOMATIC BACKUP</div><div style="font-size:13px;font-weight:700;margin-top:4px">'+_wbEsc(_wbWhen(d.next_run_at))+' UAE</div></div>';
  h += '<div style="padding:12px;border:1px solid #eee;border-radius:8px" data-testid="wb-recipients"><div style="font-size:11px;color:#888;font-weight:700">WHATSAPP GOES TO</div><div style="font-size:12px;margin-top:4px">' +
       ((d.recipients||[]).map(p => _wbEsc(p.name)+(p.has_mobile ? '' : ' <span style="color:#B71C1C">(no mobile)</span>')).join('<br>') || '<span style="color:#999">No admins found</span>') + '</div></div>';
  h += '</div>';
  if (d.preview) h += '<p data-testid="wb-preview-note" style="font-size:12px;color:#E65100;margin:0 0 10px">Preview server: backups here copy the preview database only and no WhatsApp is sent. The live server runs the Sunday backup.</p>';
  h += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="wb-table"><thead><tr style="text-align:left;color:#666;font-size:12px">' +
       '<th style="padding:8px">Started (UAE)</th><th style="padding:8px">Type</th><th style="padding:8px">Status</th><th style="padding:8px;text-align:right">Size</th><th style="padding:8px;text-align:right">Collections</th><th style="padding:8px;text-align:right">Records</th><th style="padding:8px">Restore check</th><th style="padding:8px">WhatsApp</th><th></th></tr></thead><tbody>';
  h += (d.backups||[]).length ? d.backups.map(_wbRow).join('') : '<tr><td colspan="9" style="padding:14px;color:#999;text-align:center" data-testid="wb-empty">No backups yet — the first one runs '+_wbEsc(_wbWhen(d.next_run_at))+' UAE, or tap “Back up now”.</td></tr>';
  h += '</tbody></table></div>';
  h += '<p style="font-size:11px;color:#888;margin:10px 0 0">Each backup is one file that the standard MongoDB restore tool reads (unpack, then mongorestore --gzip). Older backups beyond the last '+d.keep+' weeks are dropped from this list'+(d.expired_count ? ' ('+d.expired_count+' so far)' : '')+'.</p>';
  h += '</div>';
  el.innerHTML = h;
  const busy = d.running || (d.backups||[]).some(r => r.status === 'running' || r.status === 'uploaded');
  if (busy) _wbTimer = setTimeout(() => { const host = document.getElementById('wb-host'); if (host) renderWeeklyBackupCard(host); }, 8000);
}

async function _wbPost(url, okText) {
  const msg = document.getElementById('wb-msg');
  try {
    const res = await fetch(API+url, {method: 'POST'});
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(d.detail || 'Request failed');
    _wbNote = {text: okText, color: '#2E7D32', at: Date.now()};
    if (msg) { msg.style.color = _wbNote.color; msg.textContent = okText; }
  } catch (e) {
    _wbNote = {text: e.message, color: '#B71C1C', at: Date.now()};
    if (msg) { msg.style.color = _wbNote.color; msg.textContent = e.message; }
  }
  setTimeout(() => renderWeeklyBackupCard(document.getElementById('wb-host')), 1500);
}

function wbRunNow(btn) {
  if (!confirm('Start a full database backup now? It runs in the background and is checked when done.')) return;
  btn.disabled = true; btn.style.opacity = '0.5'; btn.textContent = 'Starting…';
  _wbPost('/backup/weekly/run', 'Backup started — this page updates by itself when it is done.');
}

function wbCheckAgain(id) {
  _wbPost('/backup/weekly/'+id+'/check', 'Restore check started — the result shows in the table shortly.');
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
        const dt = fb.created_at ? fmtDateTime(fb.created_at) : '';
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
        html += '<div style="font-size:12px;color:#999;margin-bottom:8px">'+fmtDateTime(r.created_at)+'</div>';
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
          html += '<div style="font-size:12px;color:#999;margin-top:8px">Reviewed by: '+_escHtml(r.reviewed_by)+' on '+fmtDateTime(r.reviewed_at)+'</div>';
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
  if (_activeMasterTab === 'branch') _mbrAfterRender();
}

// pt.451 — ONE branch list: the Branches tab renders the very same Branch Management screen (branches-admin.js),
// so there is a single place to add / edit / merge stores and nothing to keep in sync.
async function _mbrAfterRender() {
  const host = document.getElementById('mbr-embed'); if (!host) return;
  if (typeof renderBranchesAdmin !== 'function') { host.innerHTML = '<div style="color:#DC2626">Branch Management module not loaded.</div>'; return; }
  await renderBranchesAdmin(host);
  try { const r = await fetch(API + '/masters'); if (r.ok) { _masterData = await r.json(); } } catch (e) { /* tab count only */ }
}

// ---- BRANCH TAB ----
function renderBranchMasterTab() {
  return '<div id="mbr-embed" data-testid="mbr-embed"><div style="text-align:center;padding:30px;color:#999">Loading branches…</div></div><div id="branch-master-modal"></div>';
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
    html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse"><tr style="background:#FDF2F4"><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">#</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Name</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">HOD</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">HO staff Director</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">HO staff Manager</th><th style="padding:10px;text-align:center;font-size:13px;border-bottom:2px solid #F0D4DB">Employees</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Status</th><th style="padding:10px;text-align:left;font-size:13px;border-bottom:2px solid #F0D4DB">Actions</th></tr>';
    items.forEach((item, i) => {
      const meta = item.metadata || {};
      const hodUser = meta.hod_id ? users.find(u=>u.employee_id===meta.hod_id) : null;
      const empCount = deptCounts[(item.value||'').trim().toUpperCase()] || 0;
      const isActive = meta.is_active !== false;
      html += '<tr style="border-bottom:1px solid #f0f0f0'+ (!isActive?';opacity:0.5':'') +'">';
      html += '<td style="padding:10px;font-size:13px">'+(i+1)+'</td>';
      html += '<td style="padding:10px;font-weight:600;font-size:13px">'+item.value+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(hodUser ? '<span style="color:#10B981;font-weight:600">'+hodUser.employee_id+' - '+hodUser.name+'</span>' : '<span style="color:#F59E0B">Not Assigned</span>')+'</td>';
      const fol = _deptFollow(meta, users);
      html += '<td style="padding:10px;font-size:13px" data-testid="dept-director-'+i+'">'+_deptHeadCell(fol.dir, fol.dirSrc)+'</td>';
      html += '<td style="padding:10px;font-size:13px" data-testid="dept-manager-'+i+'">'+_deptHeadCell(fol.mgr, fol.mgrSrc)+'</td>';
      html += '<td style="padding:10px;text-align:center;font-size:13px">'+empCount+'</td>';
      html += '<td style="padding:10px;font-size:13px">'+(isActive ? '<span style="color:#10B981;font-weight:600">Active</span>' : '<span style="color:#999">Inactive</span>')+'</td>';
      html += '<td style="padding:10px">';
      html += '<button onclick="editDeptMaster(\''+item.item_id+'\')" style="padding:4px 10px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer;margin-right:4px">Edit</button>';
      if(isActive) html += '<button onclick="deactivateDeptMaster(\''+item.item_id+'\')" style="padding:4px 10px;background:#EF4444;color:#fff;border:none;border-radius:6px;font-size:12px;cursor:pointer">Deactivate</button>';
      html += '</td></tr>';
    });
    html += '</table></div>';
  }
  html += '<div style="margin-top:10px;font-size:12px;color:#8A8F98" data-testid="dept-follow-note">Head Office staff with no Director / Manager of their own follow their department: Manager = the Manager picked, else the HOD · Director = the Director picked, else whoever the HOD reports to. Staff already assigned keep theirs.</div>';
  html += '<div id="dept-master-modal"></div>';
  return html;
}

// pt.498 — who a department's Head Office staff follow (mirrors helpers/transfers.department_heads)
function _deptFollow(meta, users) {
  const by = id => id ? (users.find(u => u.employee_id === id) || {employee_id: id, name: ''}) : null;
  const head = meta.hod_id ? by(meta.hod_id) : null;
  const dirId = meta.director_id || (head ? (head.director_id || head.manager_id || '') : '');
  return {
    mgr: by(meta.manager_id || meta.hod_id || ''), mgrSrc: meta.manager_id ? '' : 'HOD',
    dir: by(dirId), dirSrc: meta.director_id ? '' : 'HOD reports to',
  };
}
function _deptHeadCell(u, src) {
  if (!u) return '<span style="color:#F59E0B">Not set</span>';
  return '<span style="color:#10B981;font-weight:600">'+u.employee_id+' - '+(u.name||'')+'</span>'+(src ? ' <span style="color:#999;font-size:11px">('+src+')</span>' : '');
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
  // pt.498 — keep the current HOD selectable whatever their role (IT's HOD is an 'employee'); otherwise Save cleared it
  const curHod = meta.hod_id && !relevant.some(u => u.employee_id === meta.hod_id) ? users.find(u => u.employee_id === meta.hod_id) : null;
  if (curHod) relevant.unshift(curHod);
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
  const people = users.filter(u => !u.is_test_account && u.role !== 'superadmin').sort((a,b) => (a.name||'').localeCompare(b.name||''));
  const pick = (sel, blankLabel) => '<option value="">'+blankLabel+'</option>' + people.map(u => '<option value="'+u.employee_id+'"'+(u.employee_id===sel?' selected':'')+'>'+(u.name||'')+' ('+u.employee_id+')</option>').join('');
  html += '<div class="form-group"><label>Director for Head Office staff</label><select id="mdept-edit-director" data-testid="dept-edit-director" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">'+pick(meta.director_id, '-- Whoever the HOD reports to --')+'</select></div>';
  html += '<div class="form-group"><label>Manager for Head Office staff</label><select id="mdept-edit-manager" data-testid="dept-edit-manager" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">'+pick(meta.manager_id, '-- The HOD --')+'</select></div>';
  html += '<div style="font-size:12px;color:#8A8F98;margin-top:-4px">Only staff with a blank Director / Manager follow these; anyone already assigned keeps theirs.</div>';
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
    const body = {name:name, hod_id:hodId, director_id:document.getElementById('mdept-edit-director').value, manager_id:document.getElementById('mdept-edit-manager').value};
    const res = await fetch(API+'/departments/'+deptId+'?updated_by='+currentUser.employee_id, { method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
    if(res.ok) {
      const saved = await res.json();
      alert('Department updated!' + (saved.heads_filled ? ' ' + saved.heads_filled + ' staff with no Director / Manager now follow their department.' : ''));
      const [masRes, usrRes] = await Promise.all([fetch(API+'/masters'), fetch(API+'/users')]); _masterData = await masRes.json(); if (usrRes.ok) window._masterUsers = await usrRes.json();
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
  
  // Employee search
  html += '<div style="flex:1;min-width:200px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Search Employee</label>';
  html += '<input type="text" id="ta-search" data-testid="ta-search-input" placeholder="Search by name, ID, dept..." oninput="taRenderTable()" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  html += '</div>';
  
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
  if (_taSelectedBranch) filtered = filtered.filter(e => (window.normalizeBranch?normalizeBranch(e.branch_id):e.branch_id) === (window.normalizeBranch?normalizeBranch(_taSelectedBranch):_taSelectedBranch));
  
  // Apply text search
  const searchEl = document.getElementById('ta-search');
  const sq = searchEl ? searchEl.value.toLowerCase().trim() : '';
  if (sq) {
    filtered = filtered.filter(e => 
      (e.employee_id||'').toLowerCase().includes(sq) ||
      (e.name||'').toLowerCase().includes(sq) ||
      (e.department||'').toLowerCase().includes(sq) ||
      (e.role||'').toLowerCase().includes(sq) ||
      (e.branch_id||'').toLowerCase().includes(sq)
    );
  }
  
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



