// ============ PERMISSION AUDIT SIGN-OFF DASHBOARD ============
// Lists all past permission audits with their sign-off status and lets
// admins send reminder emails for pending sign-offs.

let _as_signoffs = [];
let _as_filter = 'all'; // all | pending | signed | overdue
let _as_search = '';

async function renderAuditSignoffs(c) {
  c.innerHTML = `
    <div style="padding:22px;max-width:1200px;margin:0 auto">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px">
        <div>
          <h2 style="margin:0;color:#1A1A2E;font-size:22px">Audit Sign-Off Dashboard</h2>
          <p style="color:#64748B;margin:4px 0 0;font-size:12px">Track compliance sign-offs for every permission audit. Overdue = pending &gt; 7 days since generation.</p>
        </div>
        <button onclick="_asLoad()" data-testid="as-refresh" style="padding:8px 14px;border:1px solid #E5E7EB;border-radius:6px;background:#fff;color:#374151;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-sync" style="margin-right:4px"></i>Refresh</button>
      </div>

      <div id="as-settings-card" data-testid="as-settings-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #7C3AED;border-radius:10px;padding:14px 18px;margin-bottom:12px"></div>

      <div id="as-escalation-card" data-testid="as-escalation-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #EF4444;border-radius:10px;padding:14px 18px;margin-bottom:16px"></div>

      <div id="as-summary" style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px"></div>

      <div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;align-items:center">
        <input data-testid="as-search" type="text" placeholder="Search by audit ref, label or reviewer..." oninput="_as_search=this.value;_asRender()" style="flex:1;min-width:200px;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;outline:none">
        ${['all','pending','signed','overdue'].map(f => {
          const colors = {all:'#6B7280',pending:'#F59E0B',signed:'#10B981',overdue:'#EF4444'};
          return `<button data-testid="as-filter-${f}" onclick="_as_filter='${f}';_asRender()" id="as-fbtn-${f}" style="padding:8px 16px;border:1.5px solid ${colors[f]};border-radius:6px;background:#fff;color:${colors[f]};font-size:12px;font-weight:600;cursor:pointer;text-transform:capitalize">${f}</button>`;
        }).join('')}
      </div>

      <div id="as-body" data-testid="as-body"><div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div></div>
    </div>
  `;
  _asLoadSettings();
  _asLoadEscalation();
  _asLoadUsers();
  _asLoad();
}

let _asAllUsers = [];

async function _asLoadUsers() {
  try {
    const res = await fetch(API + '/users');
    _asAllUsers = (await res.json()).filter(u => u.role !== 'superadmin');
  } catch (e) { console.error('users load failed', e); }
}

async function _asLoadEscalation() {
  try {
    const res = await fetch(API + '/permission-audits/escalation-settings');
    const s = await res.json();
    _asRenderEscalation(s);
  } catch (e) {
    const card = document.getElementById('as-escalation-card');
    if (card) card.innerHTML = '<span style="color:#EF4444;font-size:12px">Failed to load escalation settings: ' + e.message + '</span>';
  }
}

function _escEmpLabel(eid) {
  if (!eid) return '';
  const u = _asAllUsers.find(x => x.employee_id === eid);
  return u ? `${u.name} (${eid})` : eid;
}

function _asRenderEscalation(s) {
  const card = document.getElementById('as-escalation-card');
  if (!card) return;
  const enabled = !!s.enabled;
  const day = s.escalation_day || 14;
  const def = s.default_escalator_employee_id || '';
  const overrides = s.role_overrides || {};
  const roleList = ['chairman','md','coo','director','hod','manager','hr','employee'];

  let html = `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;margin-bottom:12px">
      <div style="display:flex;align-items:center;gap:10px">
        <i class="fas fa-exclamation-triangle" style="color:#EF4444;font-size:18px"></i>
        <div>
          <div style="font-weight:700;color:#1E293B;font-size:13px">Escalation Rule</div>
          <div style="color:#6B7280;font-size:11px;margin-top:2px">If still unsigned after Day ${day}, auto-CC the escalator(s). Per-role overrides win; default used otherwise.</div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <span style="padding:4px 10px;border-radius:12px;background:${enabled?'#FEE2E2':'#F3F4F6'};color:${enabled?'#991B1B':'#6B7280'};font-size:10px;font-weight:700;letter-spacing:0.3px">${enabled?'ENABLED':'DISABLED'}</span>
        <label style="font-size:11px;color:#6B7280">After day</label>
        <input data-testid="as-esc-day" id="as-esc-day" type="number" min="1" max="365" value="${day}" style="width:72px;padding:6px 10px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;outline:none">
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#374151">
          <input data-testid="as-esc-enabled" id="as-esc-enabled" type="checkbox" ${enabled?'checked':''} style="width:16px;height:16px;accent-color:#EF4444">
          Enable
        </label>
        <button data-testid="as-esc-save" onclick="_asSaveEscalation()" style="padding:7px 14px;border:none;border-radius:5px;background:#EF4444;color:#fff;font-size:11px;font-weight:700;cursor:pointer">Save</button>
      </div>
    </div>
    <div style="background:#FAFAFA;border-radius:8px;padding:12px 14px">
      <div style="font-weight:600;color:#374151;font-size:11px;margin-bottom:8px">Default escalator <span style="color:#9CA3AF;font-weight:400">(used when role has no override)</span></div>
      <div style="position:relative;max-width:380px;margin-bottom:14px">
        <input id="as-esc-default-search" data-testid="as-esc-default" type="text" placeholder="Search by name or ID..." value="${_escEmpLabel(def).replace(/"/g,'&quot;')}" onfocus="_escOpenSearch('default')" oninput="_escFilter('default')" style="padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px;width:100%;box-sizing:border-box;font-size:12px;outline:none">
        <input type="hidden" id="as-esc-default-eid" value="${def}">
        <div id="as-esc-default-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:220px;overflow-y:auto;background:#fff;border:1px solid #D1D5DB;border-radius:6px;margin-top:2px;z-index:40;box-shadow:0 8px 20px rgba(0,0,0,0.1)"></div>
      </div>

      <div style="font-weight:600;color:#374151;font-size:11px;margin-bottom:8px">Per-role overrides</div>
      <table style="width:100%;font-size:12px;border-collapse:separate;border-spacing:0 6px">
        <thead><tr><th style="text-align:left;padding:4px 8px;color:#6B7280;font-size:10px;text-transform:uppercase">Role</th><th style="text-align:left;padding:4px 8px;color:#6B7280;font-size:10px;text-transform:uppercase">Escalate To</th></tr></thead>
        <tbody>
  `;
  roleList.forEach(r => {
    const eid = overrides[r] || '';
    html += `<tr>
      <td style="padding:4px 8px;vertical-align:middle"><span style="padding:2px 8px;border-radius:4px;background:${UPC_ROLE_COLORS_FALLBACK[r]||'#6B7280'};color:#fff;font-size:10px;font-weight:700">${r.toUpperCase()}</span></td>
      <td style="padding:4px 8px">
        <div style="position:relative;max-width:320px">
          <input id="as-esc-ov-${r}-search" data-testid="as-esc-ov-${r}" type="text" placeholder="— use default —" value="${_escEmpLabel(eid).replace(/"/g,'&quot;')}" onfocus="_escOpenSearch('ov-${r}')" oninput="_escFilter('ov-${r}')" style="padding:6px 10px;border:1px solid #E5E7EB;border-radius:5px;width:100%;box-sizing:border-box;font-size:11px;outline:none">
          <input type="hidden" id="as-esc-ov-${r}-eid" value="${eid}">
          <div id="as-esc-ov-${r}-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:180px;overflow-y:auto;background:#fff;border:1px solid #D1D5DB;border-radius:6px;margin-top:2px;z-index:30;box-shadow:0 8px 20px rgba(0,0,0,0.1)"></div>
        </div>
      </td>
    </tr>`;
  });
  html += '</tbody></table></div>';
  card.innerHTML = html;
}

const UPC_ROLE_COLORS_FALLBACK = {chairman:'#7C3AED',md:'#2563EB',coo:'#0891B2',director:'#059669',hod:'#D97706',manager:'#DC2626',hr:'#C04365',employee:'#6B7280'};

function _escOpenSearch(key) {
  _escFilter(key);
  document.getElementById('as-esc-'+key+'-list').style.display = 'block';
  setTimeout(() => { document.addEventListener('click', function closer(e) {
    const list = document.getElementById('as-esc-'+key+'-list');
    const input = document.getElementById('as-esc-'+key+'-search');
    if (list && !list.contains(e.target) && e.target !== input) { list.style.display='none'; document.removeEventListener('click', closer); }
  }); }, 100);
}

function _escFilter(key) {
  const q = (document.getElementById('as-esc-'+key+'-search').value || '').trim().toLowerCase();
  const list = document.getElementById('as-esc-'+key+'-list');
  if (!list) return;
  const filtered = _asAllUsers.filter(u => {
    if (!q) return true;
    return (u.employee_id + ' ' + (u.name||'').toLowerCase() + ' ' + (u.role||'')).indexOf(q) !== -1;
  }).slice(0, 40);
  let html = '<div style="padding:6px 10px;font-size:11px;color:#9CA3AF;border-bottom:1px solid #F3F4F6;cursor:pointer" onclick="_escPick(\''+key+'\',\'\',\'\')">— clear selection —</div>';
  filtered.forEach(u => {
    const color = UPC_ROLE_COLORS_FALLBACK[u.role] || '#6B7280';
    html += '<div onclick="_escPick(\''+key+'\',\''+u.employee_id+'\',\''+(u.name||'').replace(/\'/g,"\\'")+'\')" style="padding:7px 10px;cursor:pointer;font-size:12px;border-bottom:1px solid #F3F4F6" onmouseenter="this.style.background=\'#FDF2F4\'" onmouseleave="this.style.background=\'#fff\'">';
    html += '<b>'+u.employee_id+'</b> <span style="color:#6B7280">'+(u.name||'—')+'</span> <span style="font-size:9px;padding:1px 6px;border-radius:3px;background:'+color+'15;color:'+color+';font-weight:600;margin-left:4px">'+(u.role||'').toUpperCase()+'</span>';
    html += '</div>';
  });
  if (!filtered.length) html += '<div style="padding:12px;color:#9CA3AF;font-size:11px;text-align:center">No matches</div>';
  list.innerHTML = html;
  list.style.display = 'block';
}

function _escPick(key, eid, name) {
  document.getElementById('as-esc-'+key+'-eid').value = eid;
  document.getElementById('as-esc-'+key+'-search').value = eid ? (name + ' (' + eid + ')') : '';
  document.getElementById('as-esc-'+key+'-list').style.display = 'none';
}

async function _asSaveEscalation() {
  const enabled = document.getElementById('as-esc-enabled').checked;
  const day = parseInt(document.getElementById('as-esc-day').value, 10) || 14;
  const def = document.getElementById('as-esc-default-eid').value || null;
  const overrides = {};
  ['chairman','md','coo','director','hod','manager','hr','employee'].forEach(r => {
    const eid = (document.getElementById('as-esc-ov-'+r+'-eid')||{}).value;
    if (eid) overrides[r] = eid;
  });
  try {
    const res = await fetch(API + '/permission-audits/escalation-settings', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled, escalation_day: day, default_escalator_employee_id: def, role_overrides: overrides}),
    });
    const s = await res.json();
    _asRenderEscalation(s);
    alert('Escalation settings saved.');
  } catch (e) {
    alert('Save failed: ' + e.message);
  }
}

async function _asLoadSettings() {
  try {
    const res = await fetch(API + '/permission-audits/reminder-settings');
    const s = await res.json();
    _asRenderSettings(s);
  } catch (e) {
    const card = document.getElementById('as-settings-card');
    if (card) card.innerHTML = '<span style="color:#EF4444;font-size:12px">Failed to load auto-reminder settings: ' + e.message + '</span>';
  }
}

function _asRenderSettings(s) {
  const card = document.getElementById('as-settings-card');
  if (!card) return;
  const enabled = !!s.enabled;
  const days = (s.reminder_days || [3, 7]).join(', ');
  card.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">
      <div style="display:flex;align-items:center;gap:10px">
        <i class="fas fa-bell" style="color:#7C3AED;font-size:18px"></i>
        <div>
          <div style="font-weight:700;color:#1E293B;font-size:13px">Auto-Reminder Rule</div>
          <div style="color:#6B7280;font-size:11px;margin-top:2px">Automatically nudge recipients at Day ${days} after audit generation (if still unsigned).</div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <span style="padding:4px 10px;border-radius:12px;background:${enabled?'#D1FAE5':'#F3F4F6'};color:${enabled?'#065F46':'#6B7280'};font-size:10px;font-weight:700;letter-spacing:0.3px">${enabled?'ENABLED':'DISABLED'}</span>
        <label style="font-size:11px;color:#6B7280">Days:</label>
        <input data-testid="as-reminder-days" id="as-reminder-days" type="text" value="${days}" placeholder="3, 7" style="width:90px;padding:6px 10px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;outline:none">
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#374151">
          <input data-testid="as-reminder-enabled" id="as-reminder-enabled" type="checkbox" ${enabled?'checked':''} style="width:16px;height:16px;accent-color:#7C3AED">
          Enable
        </label>
        <button data-testid="as-reminder-save" onclick="_asSaveSettings()" style="padding:7px 14px;border:none;border-radius:5px;background:#7C3AED;color:#fff;font-size:11px;font-weight:700;cursor:pointer">Save</button>
      </div>
    </div>
  `;
}

async function _asSaveSettings() {
  const enabled = document.getElementById('as-reminder-enabled').checked;
  const daysStr = document.getElementById('as-reminder-days').value || '3,7';
  const days = daysStr.split(/[,\s]+/).map(s => parseInt(s.trim(), 10)).filter(n => n > 0);
  if (!days.length) { alert('Enter at least one reminder day (e.g. 3, 7)'); return; }
  try {
    const res = await fetch(API + '/permission-audits/reminder-settings', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled, reminder_days: days}),
    });
    const s = await res.json();
    _asRenderSettings(s);
    alert('Auto-reminder settings saved.');
  } catch (e) {
    alert('Save failed: ' + e.message);
  }
}

async function _asLoad() {
  try {
    const res = await fetch(API + '/permission-audits/signoffs?limit=500');
    const data = await res.json();
    _as_signoffs = data.signoffs || [];
    _asRender();
  } catch (e) {
    document.getElementById('as-body').innerHTML = '<p style="color:#EF4444;padding:16px">Failed to load: ' + e.message + '</p>';
  }
}

function _asClassify(rec) {
  if (rec.status === 'signed') return 'signed';
  // Compute age since generation
  try {
    const gen = new Date(rec.generated_at);
    const ageDays = (Date.now() - gen.getTime()) / (1000 * 60 * 60 * 24);
    if (ageDays > 7) return 'overdue';
  } catch (e) {}
  return 'pending';
}

function _asRender() {
  const enriched = _as_signoffs.map(r => ({...r, _state: _asClassify(r)}));
  const counts = {all: enriched.length, pending: 0, signed: 0, overdue: 0};
  enriched.forEach(r => { counts[r._state] = (counts[r._state]||0) + 1; });

  // Summary cards
  const sum = document.getElementById('as-summary');
  const stats = [
    {k:'all', label:'TOTAL', color:'#6B7280', n:counts.all},
    {k:'signed', label:'SIGNED', color:'#10B981', n:counts.signed},
    {k:'pending', label:'PENDING', color:'#F59E0B', n:counts.pending},
    {k:'overdue', label:'OVERDUE', color:'#EF4444', n:counts.overdue},
  ];
  if (sum) sum.innerHTML = stats.map(s => `
    <div onclick="_as_filter='${s.k}';_asRender()" style="flex:1;min-width:140px;padding:14px 16px;background:#fff;border:1.5px solid ${_as_filter===s.k?s.color:'#E5E7EB'};border-left:4px solid ${s.color};border-radius:8px;cursor:pointer;transition:all 0.15s">
      <div style="font-size:10px;color:#6B7280;font-weight:700;letter-spacing:0.5px">${s.label}</div>
      <div style="font-size:24px;font-weight:800;color:${s.color};margin-top:2px">${s.n}</div>
    </div>
  `).join('');

  // Highlight active filter button
  ['all','pending','signed','overdue'].forEach(f => {
    const btn = document.getElementById('as-fbtn-'+f);
    if (!btn) return;
    const colors = {all:'#6B7280',pending:'#F59E0B',signed:'#10B981',overdue:'#EF4444'};
    if (_as_filter === f) {
      btn.style.background = colors[f];
      btn.style.color = '#fff';
    } else {
      btn.style.background = '#fff';
      btn.style.color = colors[f];
    }
  });

  // Apply filter + search
  const q = (_as_search||'').trim().toLowerCase();
  const filtered = enriched.filter(r => {
    if (_as_filter !== 'all' && r._state !== _as_filter) return false;
    if (q) {
      const hay = [r.audit_ref, r.label, r.signed_by_name, (r.recipients||[]).join(' '), (r.roles||[]).join(' ')].filter(Boolean).join(' ').toLowerCase();
      if (hay.indexOf(q) === -1) return false;
    }
    return true;
  });

  const body = document.getElementById('as-body');
  if (!body) return;
  if (!filtered.length) {
    body.innerHTML = `<div style="text-align:center;padding:50px;color:#9CA3AF;background:#fff;border:1px solid #F0F0F0;border-radius:10px"><i class="fas fa-inbox" style="font-size:28px"></i><p style="margin:10px 0 0;font-size:13px">No sign-off records match.</p></div>`;
    return;
  }

  let html = '<div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="as-table">';
  html += '<thead><tr style="background:#F9FAFB">';
  ['Audit Ref','Period','Roles','Emp','Generated','Status','Signed By','Notes','Actions'].forEach(h => {
    html += `<th style="text-align:left;padding:10px 12px;border-bottom:2px solid #E5E7EB;font-size:10px;text-transform:uppercase;letter-spacing:0.5px;color:#374151">${h}</th>`;
  });
  html += '</tr></thead><tbody>';

  filtered.forEach((r, i) => {
    const bg = i % 2 === 0 ? '#fff' : '#FAFBFC';
    const stateColors = {signed:'#10B981', pending:'#F59E0B', overdue:'#EF4444'};
    const stateLabels = {signed:'SIGNED', pending:'PENDING', overdue:'OVERDUE'};
    const c = stateColors[r._state];
    const genDate = r.generated_at ? new Date(r.generated_at).toLocaleDateString('en-GB') : '—';
    const signedDate = r.signed_at ? new Date(r.signed_at).toLocaleDateString('en-GB') + ' ' + new Date(r.signed_at).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}) : '—';

    html += `<tr style="background:${bg}">`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;font-family:monospace;font-size:11px;font-weight:700;color:#C04365">${r.audit_ref || '—'}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0">${r.label || '—'}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;font-size:10px;color:#6B7280">${(r.roles || []).map(x => x.toUpperCase()).join(', ')}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;text-align:center;font-weight:700">${r.employee_count || 0}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;font-size:11px;color:#6B7280">${genDate}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0"><span style="display:inline-block;padding:2px 10px;border-radius:10px;background:${c};color:#fff;font-size:10px;font-weight:700;letter-spacing:0.3px">${stateLabels[r._state]}</span></td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0">${r.signed_by_name ? `<div><b>${r.signed_by_name}</b></div><div style="font-size:10px;color:#6B7280">${signedDate} UTC</div>` : '<span style="color:#D1D5DB">—</span>'}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;max-width:180px;font-size:11px;color:#6B7280">${r.notes ? r.notes.replace(/</g,'&lt;').slice(0,100)+(r.notes.length>100?'…':'') : '<span style="color:#D1D5DB">—</span>'}</td>`;
    html += `<td style="padding:9px 12px;border-bottom:1px solid #F0F0F0;white-space:nowrap">`;
    html += `<a href="${API}/permission-audits/signoff/${r.token}" target="_blank" style="font-size:11px;color:#3B82F6;text-decoration:none;margin-right:8px" data-testid="as-view-${r.audit_ref}"><i class="fas fa-external-link-alt" style="font-size:9px"></i> View</a>`;
    html += `<a href="${API}/permission-audits/signoff/${r.token}/pdf" target="_blank" style="font-size:11px;color:#059669;text-decoration:none;margin-right:8px" data-testid="as-pdf-${r.audit_ref}"${r.storage_path ? '' : ' title="Regenerates on demand (not archived)"'}><i class="fas fa-file-pdf" style="font-size:10px"></i> ${r.storage_path ? 'PDF' : 'PDF*'}</a>`;
    if (r._state !== 'signed') {
      html += `<button onclick="_asSendReminder('${r.token}','${(r.audit_ref||'').replace(/'/g,"\\'")}')" data-testid="as-remind-${r.audit_ref}" style="padding:4px 10px;border:1px solid #F59E0B;border-radius:4px;background:#fff;color:#F59E0B;font-size:10px;font-weight:600;cursor:pointer"><i class="fas fa-bell" style="margin-right:3px"></i>Remind</button>`;
    }
    html += `</td></tr>`;
  });

  html += '</tbody></table></div>';
  html += `<div style="margin-top:10px;font-size:11px;color:#6B7280">Showing <b>${filtered.length}</b> of <b>${enriched.length}</b> sign-off records.</div>`;
  body.innerHTML = html;
}

async function _asSendReminder(token, ref) {
  if (!confirm(`Send a reminder email to the audit recipients for ${ref}?`)) return;
  try {
    const res = await fetch(API + '/permission-audits/signoff/' + token + '/remind', {method: 'POST'});
    const data = await res.json();
    if (data.success) {
      alert(`Reminder sent to: ${(data.recipients||[]).join(', ')}`);
      _asLoad();
    } else {
      alert('Failed to send reminder: ' + (data.error || 'unknown error'));
    }
  } catch (e) {
    alert('Error: ' + e.message);
  }
}
