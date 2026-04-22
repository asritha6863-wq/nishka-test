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

      <div id="as-settings-card" data-testid="as-settings-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #7C3AED;border-radius:10px;padding:14px 18px;margin-bottom:16px"></div>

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
  _asLoad();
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
