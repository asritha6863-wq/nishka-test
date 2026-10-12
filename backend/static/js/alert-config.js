// ==================== ALERT CONFIGURATION UI ====================
async function renderAlertConfig(container) {
  container.innerHTML = '<div style="text-align:center;padding:40px"><div class="spinner"></div></div>';
  
  try {
    const [cfgRes, statusRes, summaryRes] = await Promise.all([
      fetch('/api/alerts/config').then(r => r.json()),
      fetch('/api/alerts/status').then(r => r.json()),
      fetch('/api/alerts/summary').then(r => r.json()),
    ]);
    const cfg = cfgRes.config || {};
    const status = statusRes;
    const summary = summaryRes;

    let html = '<div style="max-width:900px;margin:0 auto">';

    // Status banner
    html += '<div style="display:flex;gap:12px;margin-bottom:24px;flex-wrap:wrap">';
    html += '<div style="flex:1;min-width:200px;background:#FFF3E0;border-radius:12px;padding:16px;border:1px solid #FFE0B2">';
    html += '<div style="font-size:28px;font-weight:700;color:#E65100">'+summary.overdue_tasks+'</div>';
    html += '<div style="font-size:12px;color:#BF360C">Overdue Tasks</div></div>';
    html += '<div style="flex:1;min-width:200px;background:#FFEBEE;border-radius:12px;padding:16px;border:1px solid #FFCDD2">';
    html += '<div style="font-size:28px;font-weight:700;color:#C62828">'+summary.sla_breached_tickets+'</div>';
    html += '<div style="font-size:12px;color:#B71C1C">SLA Breaches</div></div>';
    html += '<div style="flex:1;min-width:200px;background:#E8F5E9;border-radius:12px;padding:16px;border:1px solid #C8E6C9">';
    html += '<div style="font-size:28px;font-weight:700;color:#2E7D32">'+summary.unread_alerts+'</div>';
    html += '<div style="font-size:12px;color:#1B5E20">Unread Alerts (7d)</div></div>';
    html += '<div style="flex:1;min-width:200px;background:'+(status.enabled?'#E8F5E9':'#FFEBEE')+';border-radius:12px;padding:16px;border:1px solid '+(status.enabled?'#C8E6C9':'#FFCDD2')+'">';
    html += '<div style="font-size:28px;font-weight:700;color:'+(status.enabled?'#2E7D32':'#C62828')+'">'+(status.enabled?'ON':'OFF')+'</div>';
    html += '<div style="font-size:12px;color:#555">Scheduler Status</div></div>';
    html += '</div>';

    // Actions
    html += '<div style="display:flex;gap:12px;margin-bottom:24px">';
    html += '<button onclick="alertToggle()" data-testid="alert-toggle-btn" style="padding:10px 24px;border-radius:8px;border:none;background:'+(status.enabled?'#EF4444':'#10B981')+';color:#fff;font-weight:600;cursor:pointer">'+(status.enabled?'Disable Scheduler':'Enable Scheduler')+'</button>';
    html += '<button onclick="alertRunNow()" data-testid="alert-run-now-btn" style="padding:10px 24px;border-radius:8px;border:none;background:#3B82F6;color:#fff;font-weight:600;cursor:pointer">Run Check Now</button>';
    html += '</div>';

    // Configuration form
    html += '<div style="background:#fff;border-radius:14px;padding:24px;border:1px solid #E5E7EB">';
    html += '<h3 style="margin:0 0 16px;font-size:16px;color:#1a1a2e">Escalation Thresholds</h3>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';

    html += alertField('Level 1: Notify Assignee', 'alert-l1-days', cfg.level1_days, 'After X days overdue');
    html += alertField('Level 1 Re-notify Interval', 'alert-l1-hours', cfg.level1_interval_hours, 'Hours between repeat notifications');
    html += alertField('Level 2: Escalate to Assigner', 'alert-l2-days', cfg.level2_days, 'After X days overdue');
    html += alertField('Level 2 Re-notify Interval', 'alert-l2-hours', cfg.level2_interval_hours, 'Hours between repeat notifications');
    html += alertField('Level 3: Escalate to Management', 'alert-l3-days', cfg.level3_days, 'After X days overdue');
    html += alertField('Level 3 Re-notify Interval', 'alert-l3-hours', cfg.level3_interval_hours, 'Hours between repeat notifications');

    html += '</div>';

    html += '<h3 style="margin:20px 0 16px;font-size:16px;color:#1a1a2e">Schedule Settings</h3>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px">';
    html += alertField('Check Interval', 'alert-interval', cfg.check_interval_hours, 'Hours between checks');
    html += alertField('Active Hours Start (UAE)', 'alert-start', cfg.active_hours_start, '0-23 (e.g. 7 = 7 AM)');
    html += alertField('Active Hours End (UAE)', 'alert-end', cfg.active_hours_end, '0-23 (e.g. 22 = 10 PM)');
    html += '</div>';

    html += '<div style="margin-top:16px;display:flex;gap:12px;align-items:center">';
    html += '<label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="alert-sla" '+(cfg.sla_check_enabled?'checked':'')+'/> Enable SLA Breach Checks</label>';
    html += '</div>';

    html += '<h3 style="margin:20px 0 12px;font-size:16px;color:#1a1a2e">Level 3 Notify Roles</h3>';
    html += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
    var roles = ['hr','superadmin','coo','chairman','md','hod','director'];
    var activeRoles = cfg.notify_roles || ['hr','superadmin','coo'];
    roles.forEach(function(r) {
      var active = activeRoles.includes(r);
      html += '<label style="display:flex;align-items:center;gap:4px;padding:4px 12px;border-radius:16px;border:1px solid #E5E7EB;cursor:pointer;background:'+(active?'#EBF5FF':'#fff')+'"><input type="checkbox" class="alert-role-chk" value="'+r+'" '+(active?'checked':'')+'/> '+r.toUpperCase()+'</label>';
    });
    html += '</div>';

    html += '<button onclick="alertSaveConfig()" data-testid="alert-save-config" style="margin-top:24px;padding:12px 32px;border-radius:8px;border:none;background:var(--primary, #8B1A32);color:#fff;font-weight:600;cursor:pointer;font-size:14px">Save Configuration</button>';
    html += '</div>';

    // Last run info
    if (status.last_run) {
      html += '<div style="margin-top:20px;padding:16px;background:#F8FAFC;border-radius:12px;border:1px solid #E5E7EB">';
      html += '<div style="font-size:13px;font-weight:600;color:#1a1a2e;margin-bottom:8px">Last Run</div>';
      html += '<div style="font-size:12px;color:#6B7280">Tasks: '+JSON.stringify(status.last_run.task_result)+'</div>';
      html += '<div style="font-size:12px;color:#6B7280">SLA: '+JSON.stringify(status.last_run.sla_result)+'</div>';
      html += '</div>';
    }

    html += '</div>';
    // pt.359 — profit-warning (capped bill) alerts
    html += '<div id="ac-gp-alerts"></div>';
    container.innerHTML = html;
    if (typeof renderGpFlagAlertsCard === 'function') renderGpFlagAlertsCard('ac-gp-alerts');
  } catch (e) {
    container.innerHTML = '<div style="text-align:center;padding:40px;color:#EF4444">Failed to load alert config: '+e.message+'</div>';
  }
}

function alertField(label, id, value, hint) {
  return '<div><label style="font-size:12px;font-weight:600;color:#374151;display:block;margin-bottom:4px">'+label+'</label><input type="number" id="'+id+'" value="'+(value||0)+'" min="0" style="width:100%;padding:8px 12px;border:1px solid #D1D5DB;border-radius:8px;font-size:14px"/><div style="font-size:10px;color:#9CA3AF;margin-top:2px">'+hint+'</div></div>';
}

async function alertToggle() {
  try {
    const res = await fetch('/api/alerts/toggle', {method:'POST'});
    const d = await res.json();
    showToast(d.enabled ? 'Alert scheduler enabled' : 'Alert scheduler disabled', d.enabled ? 'success' : 'warning');
    navigate('alert-config');
  } catch (e) { showToast('Failed to toggle: '+e.message, 'error'); }
}

async function alertRunNow() {
  try {
    showToast('Running alert checks...', 'info');
    const res = await fetch('/api/alerts/run-now', {method:'POST'});
    const d = await res.json();
    showToast('Tasks: '+d.task_alerts.alerts_sent+' alerts sent. SLA: '+d.sla_alerts.alerts_sent+' alerts sent.', 'success');
    navigate('alert-config');
  } catch (e) { showToast('Failed: '+e.message, 'error'); }
}

async function alertSaveConfig() {
  var roleCheckboxes = document.querySelectorAll('.alert-role-chk:checked');
  var roles = [];
  roleCheckboxes.forEach(function(cb) { roles.push(cb.value); });

  var config = {
    level1_days: parseInt(document.getElementById('alert-l1-days').value) || 0,
    level1_interval_hours: parseInt(document.getElementById('alert-l1-hours').value) || 24,
    level2_days: parseInt(document.getElementById('alert-l2-days').value) || 3,
    level2_interval_hours: parseInt(document.getElementById('alert-l2-hours').value) || 48,
    level3_days: parseInt(document.getElementById('alert-l3-days').value) || 7,
    level3_interval_hours: parseInt(document.getElementById('alert-l3-hours').value) || 72,
    check_interval_hours: parseInt(document.getElementById('alert-interval').value) || 2,
    active_hours_start: parseInt(document.getElementById('alert-start').value) || 7,
    active_hours_end: parseInt(document.getElementById('alert-end').value) || 22,
    sla_check_enabled: document.getElementById('alert-sla').checked,
    notify_roles: roles,
    escalation_enabled: true,
  };

  try {
    const res = await fetch('/api/alerts/config', {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({config: config}),
    });
    if (res.ok) {
      showToast('Alert configuration saved', 'success');
      navigate('alert-config');
    } else {
      showToast('Failed to save config', 'error');
    }
  } catch (e) { showToast('Error: '+e.message, 'error'); }
}
