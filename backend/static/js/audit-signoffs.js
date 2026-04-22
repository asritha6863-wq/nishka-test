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

      <div id="as-escalation-card" data-testid="as-escalation-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #EF4444;border-radius:10px;padding:14px 18px;margin-bottom:12px"></div>

      <div id="as-heatmap-card" data-testid="as-heatmap-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #F59E0B;border-radius:10px;padding:14px 18px;margin-bottom:12px"></div>

      <div id="as-triggers-card" data-testid="as-triggers-card" style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid #2563EB;border-radius:10px;padding:14px 18px;margin-bottom:16px"></div>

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
  _asLoadHeatmap();
  _asLoadTriggers();
  _asLoadUsers();
  _asLoad();
}

async function _asLoadTriggers() {
  try {
    const [sres, lres] = await Promise.all([
      fetch(API + '/permission-audits/review-trigger-settings'),
      fetch(API + '/permission-audits/review-triggers?limit=20'),
    ]);
    const settings = await sres.json();
    const list = (await lres.json()).triggers || [];
    _asRenderTriggers(settings, list);
  } catch (e) {
    const card = document.getElementById('as-triggers-card');
    if (card) card.innerHTML = '<span style="color:#EF4444;font-size:12px">Failed to load triggers: ' + e.message + '</span>';
  }
}

function _asRenderTriggers(s, list) {
  const card = document.getElementById('as-triggers-card');
  if (!card) return;
  const enabled = !!s.enabled;
  const notifyIds = (s.notify_employee_ids || []);
  const notifyChips = notifyIds.map(eid => {
    const u = _asAllUsers.find(x => x.employee_id === eid);
    const name = u ? u.name : eid;
    return `<span style="padding:3px 8px;background:#DBEAFE;color:#1E40AF;border-radius:4px;font-size:10px;margin-right:4px"><b>${eid}</b> ${name} <a href="javascript:void(0)" onclick="_asRemoveNotifyId('${eid}')" style="color:#EF4444;margin-left:4px;text-decoration:none">×</a></span>`;
  }).join('') || '<span style="color:#9CA3AF;font-size:11px">No recipients yet — add at least one HR/reviewer</span>';

  let html = `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;margin-bottom:12px">
      <div style="display:flex;align-items:center;gap:10px">
        <i class="fas fa-bullhorn" style="color:#2563EB;font-size:18px"></i>
        <div>
          <div style="font-weight:700;color:#1E293B;font-size:13px">Auto-Review Triggers</div>
          <div style="color:#6B7280;font-size:11px;margin-top:2px">When any heatmap cell ≥ threshold, auto-create a high-priority notification for the configured HR reviewers.</div>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <span style="padding:4px 10px;border-radius:12px;background:${enabled?'#DBEAFE':'#F3F4F6'};color:${enabled?'#1E40AF':'#6B7280'};font-size:10px;font-weight:700">${enabled?'ENABLED':'DISABLED'}</span>
        <label style="font-size:11px;color:#6B7280">Threshold</label>
        <input id="as-rt-threshold" data-testid="as-rt-threshold" type="number" min="1" max="100" value="${s.threshold}" style="width:72px;padding:6px 10px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;outline:none">
        <label style="font-size:11px;color:#6B7280">Window (mo)</label>
        <input id="as-rt-window" data-testid="as-rt-window" type="number" min="1" max="24" value="${s.window_months}" style="width:60px;padding:6px 10px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;outline:none">
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;color:#374151">
          <input id="as-rt-enabled" data-testid="as-rt-enabled" type="checkbox" ${enabled?'checked':''} style="width:16px;height:16px;accent-color:#2563EB"> Enable
        </label>
        <button data-testid="as-rt-save" onclick="_asSaveTriggers()" style="padding:7px 14px;border:none;border-radius:5px;background:#2563EB;color:#fff;font-size:11px;font-weight:700;cursor:pointer">Save</button>
      </div>
    </div>
    <div style="background:#FAFAFA;border-radius:8px;padding:12px 14px;margin-bottom:10px">
      <div style="font-weight:600;color:#374151;font-size:11px;margin-bottom:6px">Notify these HR / reviewers</div>
      <div id="as-rt-notify-list" style="margin-bottom:8px;min-height:22px">${notifyChips}</div>
      <div style="position:relative;max-width:380px">
        <input id="as-rt-add-search" type="text" placeholder="+ add reviewer (search name/ID)..." onfocus="_escOpenSearch('rt-add')" oninput="_escFilter('rt-add')" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:5px;width:100%;box-sizing:border-box;font-size:12px;outline:none">
        <input type="hidden" id="as-rt-add-eid" value="" onchange="_asAddNotifyId(this.value)">
        <div id="as-rt-add-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:200px;overflow-y:auto;background:#fff;border:1px solid #D1D5DB;border-radius:6px;margin-top:2px;z-index:30;box-shadow:0 8px 20px rgba(0,0,0,0.1)"></div>
      </div>
    </div>
    <div style="margin-top:12px">
      <div style="font-weight:600;color:#374151;font-size:11px;margin-bottom:6px">Recent triggers (${list.length})</div>`;
  if (!list.length) {
    html += `<div style="padding:14px;text-align:center;color:#9CA3AF;font-size:11px;background:#FAFAFA;border-radius:6px">No triggers fired yet. Once heatmap churn hits threshold, they will appear here.</div>`;
  } else {
    html += '<div style="max-height:200px;overflow-y:auto"><table style="width:100%;font-size:11px;border-collapse:collapse">';
    html += '<thead><tr><th style="text-align:left;padding:6px 8px;color:#6B7280;font-size:10px;border-bottom:1px solid #E5E7EB">Role × Module</th><th style="text-align:center;padding:6px;color:#6B7280;font-size:10px;border-bottom:1px solid #E5E7EB">Changes</th><th style="text-align:center;padding:6px;color:#6B7280;font-size:10px;border-bottom:1px solid #E5E7EB">Threshold</th><th style="text-align:left;padding:6px;color:#6B7280;font-size:10px;border-bottom:1px solid #E5E7EB">Fired</th><th style="text-align:center;padding:6px;color:#6B7280;font-size:10px;border-bottom:1px solid #E5E7EB">Notified</th></tr></thead><tbody>';
    list.forEach(t => {
      const color = UPC_ROLE_COLORS_FALLBACK[t.role] || '#6B7280';
      const dt = (t.fired_at || '').slice(0, 10);
      html += `<tr style="border-bottom:1px solid #F0F0F0">
        <td style="padding:6px 8px"><span style="padding:1px 6px;background:${color};color:#fff;border-radius:3px;font-size:9px;font-weight:700">${t.role.toUpperCase()}</span> × <b>${t.module}</b></td>
        <td style="padding:6px;text-align:center;font-weight:700;color:#EF4444">${t.churn_count}</td>
        <td style="padding:6px;text-align:center;color:#6B7280">${t.threshold}</td>
        <td style="padding:6px;color:#6B7280;font-size:10px">${dt} (${t.window_marker})</td>
        <td style="padding:6px;text-align:center;color:#6B7280">${(t.notified_ids||[]).length}</td>
      </tr>`;
    });
    html += '</tbody></table></div>';
  }
  html += '</div>';
  card.innerHTML = html;
}

function _asAddNotifyId(eid) {
  if (!eid) return;
  const hidden = document.getElementById('as-rt-add-eid');
  hidden.value = '';
  document.getElementById('as-rt-add-search').value = '';
  // Read current settings and add
  fetch(API + '/permission-audits/review-trigger-settings').then(r=>r.json()).then(s => {
    const ids = s.notify_employee_ids || [];
    if (ids.includes(eid)) return;
    ids.push(eid);
    return fetch(API + '/permission-audits/review-trigger-settings', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...s, notify_employee_ids: ids}),
    });
  }).then(() => _asLoadTriggers());
}

function _asRemoveNotifyId(eid) {
  fetch(API + '/permission-audits/review-trigger-settings').then(r=>r.json()).then(s => {
    const ids = (s.notify_employee_ids || []).filter(x => x !== eid);
    return fetch(API + '/permission-audits/review-trigger-settings', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...s, notify_employee_ids: ids}),
    });
  }).then(() => _asLoadTriggers());
}

async function _asSaveTriggers() {
  const enabled = document.getElementById('as-rt-enabled').checked;
  const threshold = parseInt(document.getElementById('as-rt-threshold').value, 10) || 3;
  const window_months = parseInt(document.getElementById('as-rt-window').value, 10) || 6;
  try {
    // Get current notify_ids to preserve them
    const cur = await (await fetch(API + '/permission-audits/review-trigger-settings')).json();
    const res = await fetch(API + '/permission-audits/review-trigger-settings', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled, threshold, window_months, notify_employee_ids: cur.notify_employee_ids || []}),
    });
    const s = await res.json();
    _asLoadTriggers();
    alert('Auto-Review Trigger settings saved.');
  } catch (e) {
    alert('Save failed: ' + e.message);
  }
}

let _as_heatmap_months = 6;

async function _asLoadHeatmap() {
  try {
    const res = await fetch(API + '/permission-audits/churn-heatmap?months=' + _as_heatmap_months);
    const d = await res.json();
    _asRenderHeatmap(d);
  } catch (e) {
    const card = document.getElementById('as-heatmap-card');
    if (card) card.innerHTML = '<span style="color:#EF4444;font-size:12px">Failed to load heatmap: ' + e.message + '</span>';
  }
}

function _heatColor(n, max) {
  if (!n) return {bg: '#F9FAFB', fg: '#D1D5DB'};
  const pct = Math.min(1, n / Math.max(max, 1));
  // Yellow (low) → Orange → Red (high)
  if (pct < 0.33) return {bg: '#FEF3C7', fg: '#92400E'};
  if (pct < 0.66) return {bg: '#FED7AA', fg: '#9A3412'};
  return {bg: '#FECACA', fg: '#991B1B'};
}

function _asRenderHeatmap(d) {
  const card = document.getElementById('as-heatmap-card');
  if (!card) return;
  const matrix = d.matrix || {};
  const roles = d.roles || [];
  const modules = d.modules || [];
  const top = d.top_volatile || [];

  let header = `<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;margin-bottom:12px">
    <div style="display:flex;align-items:center;gap:10px">
      <i class="fas fa-fire" style="color:#F59E0B;font-size:18px"></i>
      <div>
        <div style="font-weight:700;color:#1E293B;font-size:13px">Risk Heatmap — Permission Churn</div>
        <div style="color:#6B7280;font-size:11px;margin-top:2px">${d.audit_count} audits analyzed over last ${d.months} months. Higher counts = more access changes = review trigger.</div>
      </div>
    </div>
    <div style="display:flex;align-items:center;gap:8px">
      <label style="font-size:11px;color:#6B7280">Window:</label>
      <select data-testid="as-heatmap-months" onchange="_as_heatmap_months=parseInt(this.value,10);_asLoadHeatmap()" style="padding:6px 10px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;outline:none">
        ${[3,6,12,24].map(m => `<option value="${m}"${m===_as_heatmap_months?' selected':''}>${m} months</option>`).join('')}
      </select>
    </div>
  </div>`;

  if (!roles.length || !modules.length) {
    card.innerHTML = header + `<div style="padding:24px;text-align:center;color:#9CA3AF;font-size:12px"><i class="fas fa-info-circle" style="font-size:20px;display:block;margin-bottom:6px"></i>${d.note || 'Not enough audit data yet. Run at least 2 audits to build the heatmap.'}</div>`;
    return;
  }

  // Compute max for color scale
  let maxVal = 0;
  Object.values(matrix).forEach(modMap => Object.values(modMap).forEach(v => { if (v > maxVal) maxVal = v; }));

  // Top volatile sidebar
  let topHtml = '';
  if (top.length) {
    topHtml = `<div style="margin-top:14px;padding:10px 12px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px">
      <div style="font-size:11px;font-weight:700;color:#92400E;margin-bottom:6px;display:flex;justify-content:space-between;align-items:center">
        <span><i class="fas fa-exclamation-triangle"></i> TOP 5 VOLATILE COMBOS (Review Triggers)</span>
        <button data-testid="as-mass-revoke-history-btn" onclick="_mrOpenHistory()" style="background:#fff;border:1px solid #FDE68A;color:#92400E;padding:3px 8px;border-radius:10px;font-size:10px;font-weight:700;cursor:pointer" title="View past mass-revoke actions"><i class="fas fa-history"></i> HISTORY</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px">`;
    top.slice(0, 5).forEach((t, idx) => {
      const safeRole = String(t.role).replace(/'/g, "\\'");
      const safeMod = String(t.module).replace(/'/g, "\\'");
      topHtml += `<span data-testid="as-volatile-combo-${idx}" style="display:inline-flex;align-items:center;gap:6px;padding:4px 6px 4px 9px;background:#F59E0B;color:#fff;border-radius:12px;font-size:10px;font-weight:700"><b>${t.role.toUpperCase()}</b> × ${t.module} — <b>${t.changes}×</b><button data-testid="as-mass-revoke-open-${idx}" onclick="_mrOpen('${safeRole}','${safeMod}')" style="background:#fff;color:#92400E;border:none;border-radius:10px;padding:2px 7px;font-weight:700;font-size:9.5px;cursor:pointer" title="Review users and revoke access"><i class="fas fa-user-shield"></i> REVIEW</button></span>`;
    });
    topHtml += '</div></div>';
  }

  // Grid (rows = roles, cols = modules) — scrollable
  let grid = '<div style="overflow-x:auto;border:1px solid #F0F0F0;border-radius:8px"><table style="border-collapse:collapse;font-size:10.5px;min-width:100%">';
  grid += '<thead><tr><th style="padding:8px 10px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;text-align:left;position:sticky;left:0;z-index:2;min-width:100px">ROLE</th>';
  modules.forEach(m => {
    grid += `<th style="padding:6px 8px;background:#F9FAFB;border-bottom:2px solid #E5E7EB;border-left:1px solid #F0F0F0;font-size:9px;white-space:nowrap;text-transform:none" title="${m}">${m.length > 18 ? m.slice(0,16)+'…' : m}</th>`;
  });
  grid += '</tr></thead><tbody>';
  roles.forEach(role => {
    const color = UPC_ROLE_COLORS_FALLBACK[role] || '#6B7280';
    grid += `<tr><td style="padding:6px 10px;border-bottom:1px solid #F0F0F0;position:sticky;left:0;background:#fff;z-index:1"><span style="padding:2px 8px;border-radius:4px;background:${color};color:#fff;font-size:9px;font-weight:700">${role.toUpperCase()}</span></td>`;
    modules.forEach(m => {
      const n = (matrix[role] || {})[m] || 0;
      const {bg, fg} = _heatColor(n, maxVal);
      grid += `<td style="padding:0;border-left:1px solid #F0F0F0;border-bottom:1px solid #F0F0F0;background:${bg};color:${fg};text-align:center;font-weight:${n?700:400};width:56px" title="${role.toUpperCase()} × ${m}: ${n} change${n===1?'':'s'}">${n || '—'}</td>`;
    });
    grid += '</tr>';
  });
  grid += '</tbody></table></div>';

  // Legend
  const legend = `<div style="display:flex;gap:10px;align-items:center;justify-content:flex-end;margin-top:8px;font-size:10px;color:#6B7280">
    <span>Scale:</span>
    <span style="padding:2px 8px;background:#F9FAFB;color:#D1D5DB;border-radius:3px">0</span>
    <span style="padding:2px 8px;background:#FEF3C7;color:#92400E;border-radius:3px">Low</span>
    <span style="padding:2px 8px;background:#FED7AA;color:#9A3412;border-radius:3px">Med</span>
    <span style="padding:2px 8px;background:#FECACA;color:#991B1B;border-radius:3px">High</span>
  </div>`;

  card.innerHTML = header + topHtml + grid + legend;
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
  // Special handler for add-notify flow
  if (key === 'rt-add' && eid) _asAddNotifyId(eid);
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
    html += `<a href="javascript:void(0)" onclick="_asOpenDiff('${r.token}','${(r.audit_ref||'').replace(/'/g,"\\'")}')" style="font-size:11px;color:#7C3AED;text-decoration:none;margin-right:8px" data-testid="as-diff-${r.audit_ref}"><i class="fas fa-code-compare" style="font-size:10px"></i> Diff</a>`;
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

// ============ DIFF MODAL ============

async function _asOpenDiff(token, ref) {
  // Show loading modal
  const loadingHtml = `<div id="diff-modal-overlay" onclick="if(event.target===this)_asCloseDiff()" style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:10000;display:flex;align-items:center;justify-content:center;padding:20px">
    <div style="background:#fff;border-radius:12px;padding:40px;min-width:320px;text-align:center">
      <div class="spinner"></div><p style="margin-top:10px;color:#6B7280;font-size:13px">Computing diff for ${ref}...</p>
    </div>
  </div>`;
  document.body.insertAdjacentHTML('beforeend', loadingHtml);
  try {
    const res = await fetch(API + '/permission-audits/signoff/' + token + '/diff');
    if (!res.ok) {
      const err = await res.json();
      _asCloseDiff();
      alert(err.detail || 'Failed to load diff');
      return;
    }
    const d = await res.json();
    _asCloseDiff();
    _asRenderDiffModal(d, ref);
  } catch (e) {
    _asCloseDiff();
    alert('Error: ' + e.message);
  }
}

function _asCloseDiff() {
  const m = document.getElementById('diff-modal-overlay');
  if (m) m.remove();
}

function _asRenderDiffModal(d, ref) {
  const added = d.added_employees || [];
  const removed = d.removed_employees || [];
  const changed = d.changed_employees || [];
  const unchanged = d.unchanged_count || 0;

  let html = '<div id="diff-modal-overlay" onclick="if(event.target===this)_asCloseDiff()" style="position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:10000;display:flex;align-items:flex-start;justify-content:center;padding:30px;overflow-y:auto">';
  html += '<div style="background:#fff;border-radius:12px;width:100%;max-width:960px;box-shadow:0 20px 60px rgba(0,0,0,0.3);margin:auto">';
  html += '<div style="padding:18px 24px;border-bottom:1px solid #F0F0F0;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">';
  html += `<div><h3 style="margin:0;font-size:17px;color:#1E293B;font-weight:700"><i class="fas fa-code-compare" style="color:#7C3AED;margin-right:6px"></i>Month-over-Month Diff — ${ref}</h3>`;
  if (d.previous_ref) {
    const curDate = (d.current_generated_at||'').slice(0,10);
    const prevDate = (d.previous_generated_at||'').slice(0,10);
    html += `<p style="margin:4px 0 0;font-size:11px;color:#6B7280">Comparing <b>${d.current_ref}</b> (${curDate}) vs <b>${d.previous_ref}</b> (${prevDate})</p>`;
  } else {
    html += `<p style="margin:4px 0 0;font-size:11px;color:#9CA3AF">${d.message || 'First audit — nothing to compare.'}</p>`;
  }
  html += '</div>';
  html += '<button onclick="_asCloseDiff()" style="background:none;border:none;font-size:22px;color:#9CA3AF;cursor:pointer"><i class="fas fa-times"></i></button></div>';

  if (!d.previous_ref) {
    html += '<div style="padding:40px;text-align:center;color:#9CA3AF"><i class="fas fa-info-circle" style="font-size:24px"></i><p style="margin-top:10px;font-size:13px">Run another monthly audit with the same roles to enable month-over-month comparison.</p></div>';
    html += '</div></div>';
    document.body.insertAdjacentHTML('beforeend', html);
    return;
  }

  // Summary strip
  html += '<div style="padding:14px 24px;display:flex;gap:12px;flex-wrap:wrap;border-bottom:1px solid #F0F0F0">';
  const stats = [
    {n: added.length, l: 'JOINED', c: '#10B981'},
    {n: removed.length, l: 'LEFT', c: '#EF4444'},
    {n: changed.length, l: 'CHANGED', c: '#F59E0B'},
    {n: unchanged, l: 'UNCHANGED', c: '#6B7280'},
  ];
  stats.forEach(s => {
    html += `<div style="flex:1;min-width:120px;padding:10px 14px;background:${s.c}10;border-left:3px solid ${s.c};border-radius:6px">
      <div style="font-size:20px;font-weight:800;color:${s.c}">${s.n}</div>
      <div style="font-size:10px;color:#6B7280;font-weight:600;letter-spacing:0.3px">${s.l}</div>
    </div>`;
  });
  html += '</div>';

  html += '<div style="padding:18px 24px;max-height:65vh;overflow-y:auto">';

  // Added employees
  if (added.length) {
    html += '<h4 style="margin:0 0 8px;font-size:13px;color:#10B981"><i class="fas fa-user-plus" style="margin-right:5px"></i>New Employees (' + added.length + ')</h4>';
    html += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:18px">';
    added.forEach(e => {
      html += `<span style="padding:5px 10px;background:#D1FAE5;border:1px solid #10B981;border-radius:16px;font-size:11px;color:#065F46"><b>${e.name || '—'}</b> <span style="color:#6B7280">(${e.employee_id}, ${(e.role||'').toUpperCase()})</span></span>`;
    });
    html += '</div>';
  }

  // Removed employees
  if (removed.length) {
    html += '<h4 style="margin:0 0 8px;font-size:13px;color:#EF4444"><i class="fas fa-user-minus" style="margin-right:5px"></i>Departed Employees (' + removed.length + ')</h4>';
    html += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:18px">';
    removed.forEach(e => {
      html += `<span style="padding:5px 10px;background:#FEE2E2;border:1px solid #EF4444;border-radius:16px;font-size:11px;color:#991B1B"><b>${e.name || '—'}</b> <span style="color:#6B7280">(${e.employee_id}, ${(e.role||'').toUpperCase()})</span></span>`;
    });
    html += '</div>';
  }

  // Changed employees
  if (changed.length) {
    html += '<h4 style="margin:0 0 8px;font-size:13px;color:#F59E0B"><i class="fas fa-sliders-h" style="margin-right:5px"></i>Access Changes (' + changed.length + ')</h4>';
    changed.forEach(c => {
      html += `<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:10px 14px;margin-bottom:8px">`;
      html += `<div style="font-weight:700;color:#1E293B;font-size:12.5px"><b>${c.name || '—'}</b> <span style="color:#6B7280;font-weight:400">(${c.employee_id})</span>`;
      if (c.role_changed) {
        html += ` <span style="font-size:10px;background:#F59E0B;color:#fff;padding:2px 7px;border-radius:3px;margin-left:4px">ROLE: ${(c.previous_role||'').toUpperCase()} → ${(c.role||'').toUpperCase()}</span>`;
      } else {
        html += ` <span style="font-size:9px;padding:1px 6px;border-radius:3px;background:#FEF3C7;color:#92400E">${(c.role||'').toUpperCase()}</span>`;
      }
      html += `</div>`;
      if (c.gained_modules && c.gained_modules.length) {
        html += '<div style="margin-top:6px;font-size:11px"><span style="color:#10B981;font-weight:700">+ Gained:</span> ';
        html += c.gained_modules.map(m => `<span style="background:#D1FAE5;padding:1px 6px;border-radius:3px;margin:0 2px;color:#065F46">${m.module}: ${m.actions.join(', ')}</span>`).join('');
        html += '</div>';
      }
      if (c.lost_modules && c.lost_modules.length) {
        html += '<div style="margin-top:4px;font-size:11px"><span style="color:#EF4444;font-weight:700">- Lost:</span> ';
        html += c.lost_modules.map(m => `<span style="background:#FEE2E2;padding:1px 6px;border-radius:3px;margin:0 2px;color:#991B1B">${m.module}: ${m.actions.join(', ')}</span>`).join('');
        html += '</div>';
      }
      if (c.tweaked_modules && c.tweaked_modules.length) {
        c.tweaked_modules.forEach(m => {
          html += `<div style="margin-top:4px;font-size:11px"><span style="color:#F59E0B;font-weight:700">~ ${m.module}:</span> `;
          if (m.gained.length) html += `<span style="color:#10B981">+${m.gained.join(', ')}</span> `;
          if (m.lost.length) html += `<span style="color:#EF4444">-${m.lost.join(', ')}</span>`;
          html += '</div>';
        });
      }
      html += '</div>';
    });
  }

  if (!added.length && !removed.length && !changed.length) {
    html += '<div style="text-align:center;padding:40px;color:#10B981"><i class="fas fa-check-circle" style="font-size:32px"></i><p style="margin-top:10px;font-size:13px;color:#374151"><b>No changes detected.</b> Every employee has identical permissions since the last audit.</p></div>';
  }

  html += '</div>';
  html += '<div style="padding:12px 24px;border-top:1px solid #F0F0F0;text-align:right"><button onclick="_asCloseDiff()" style="padding:8px 18px;border:1px solid #D1D5DB;border-radius:6px;background:#fff;color:#374151;font-size:12px;font-weight:600;cursor:pointer">Close</button></div>';
  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}


/* =========================================================================
 * Mass Revoke UI — review which users hold a flagged permission and strip
 * it in one shot, generating a fresh audit for the role.
 * ========================================================================= */

let _mrState = { role: null, module: null, users: [], selected: new Set(), loading: false };

function _mrClose() {
  const el = document.getElementById('mr-modal');
  if (el) el.remove();
}

function _mrEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function _mrOpen(role, module) {
  _mrClose();
  _mrState = { role, module, users: [], selected: new Set(), loading: true };
  const html = `
  <div id="mr-modal" data-testid="mass-revoke-modal" style="position:fixed;inset:0;background:rgba(17,24,39,0.55);display:flex;align-items:center;justify-content:center;z-index:10000;padding:20px">
    <div style="background:#fff;border-radius:12px;width:100%;max-width:760px;max-height:86vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,0.3)">
      <div style="padding:18px 22px;border-bottom:1px solid #E5E7EB;display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
        <div>
          <div style="font-size:11px;color:#92400E;font-weight:700;letter-spacing:0.5px;margin-bottom:2px"><i class="fas fa-user-shield"></i> MASS REVOKE · REVIEW</div>
          <div style="font-size:16px;color:#111827;font-weight:700">${_mrEsc(role.toUpperCase())} × ${_mrEsc(module)}</div>
          <div style="font-size:11px;color:#6B7280;margin-top:3px">Select users below to strip this module's access. A fresh audit will be archived for the role.</div>
        </div>
        <button data-testid="mr-close-btn" onclick="_mrClose()" style="background:none;border:none;color:#6B7280;font-size:18px;cursor:pointer"><i class="fas fa-times"></i></button>
      </div>
      <div id="mr-body" style="flex:1;overflow:auto;padding:16px 22px"><div style="text-align:center;color:#9CA3AF;padding:30px"><i class="fas fa-spinner fa-spin" style="font-size:18px"></i><div style="margin-top:8px;font-size:12px">Loading candidates…</div></div></div>
      <div style="padding:14px 22px;border-top:1px solid #F0F0F0;background:#FAFAFA;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
        <label style="display:flex;align-items:center;gap:6px;font-size:12px;color:#374151;cursor:pointer"><input id="mr-select-all" type="checkbox" data-testid="mr-select-all-cb" onchange="_mrToggleAll(this.checked)" /> Select all</label>
        <div style="display:flex;gap:8px">
          <input id="mr-reason" type="text" data-testid="mr-reason-input" placeholder="Reason (optional, e.g. 'Role no longer needs CRM')" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px;outline:none;width:280px" />
          <button data-testid="mr-cancel-btn" onclick="_mrClose()" style="padding:7px 14px;background:#fff;border:1px solid #D1D5DB;color:#374151;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer">Cancel</button>
          <button id="mr-confirm-btn" data-testid="mr-confirm-btn" onclick="_mrConfirm()" style="padding:7px 16px;background:#DC2626;color:#fff;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;opacity:0.5;pointer-events:none" disabled><i class="fas fa-ban"></i> Revoke &amp; Re-audit (0)</button>
        </div>
      </div>
    </div>
  </div>`;
  document.body.insertAdjacentHTML('beforeend', html);
  try {
    const res = await fetch(API + '/permission-audits/mass-revoke/candidates?role=' + encodeURIComponent(role) + '&module=' + encodeURIComponent(module));
    const d = await res.json();
    _mrState.users = d.users || [];
    _mrState.loading = false;
    _mrRenderList();
  } catch (e) {
    const body = document.getElementById('mr-body');
    if (body) body.innerHTML = `<div style="color:#EF4444;font-size:12px;padding:20px;text-align:center">Failed to load users: ${_mrEsc(e.message)}</div>`;
  }
}

function _mrRenderList() {
  const body = document.getElementById('mr-body');
  if (!body) return;
  const users = _mrState.users;
  if (!users.length) {
    body.innerHTML = `<div style="text-align:center;color:#10B981;padding:40px"><i class="fas fa-check-circle" style="font-size:28px"></i><div style="margin-top:10px;font-size:13px;color:#374151"><b>No one holds this access.</b><br/>No users in role <b>${_mrEsc(_mrState.role)}</b> currently have any permissions in module <b>${_mrEsc(_mrState.module)}</b>.</div></div>`;
    return;
  }
  let html = `<div style="border:1px solid #E5E7EB;border-radius:8px;overflow:hidden">
    <div style="display:grid;grid-template-columns:40px 1fr 90px 120px 90px;padding:9px 12px;background:#F9FAFB;font-size:10px;color:#6B7280;font-weight:700;letter-spacing:0.3px">
      <span></span><span>EMPLOYEE</span><span>ID</span><span>SOURCE</span><span style="text-align:right">ACTIONS</span>
    </div>`;
  users.forEach(u => {
    const checked = _mrState.selected.has(u.employee_id) ? 'checked' : '';
    const srcBadge = u.source === 'override'
      ? `<span style="padding:2px 7px;background:#FEF3C7;color:#92400E;border-radius:8px;font-size:9.5px;font-weight:700">OVERRIDE</span>`
      : `<span style="padding:2px 7px;background:#DBEAFE;color:#1E40AF;border-radius:8px;font-size:9.5px;font-weight:700">ROLE DEFAULT</span>`;
    html += `<div style="display:grid;grid-template-columns:40px 1fr 90px 120px 90px;padding:9px 12px;border-top:1px solid #F0F0F0;align-items:center;font-size:12px">
      <label style="cursor:pointer"><input type="checkbox" data-testid="mr-user-${_mrEsc(u.employee_id)}" ${checked} onchange="_mrToggleUser('${_mrEsc(u.employee_id)}', this.checked)" /></label>
      <div><div style="font-weight:600;color:#111827">${_mrEsc(u.name)}</div><div style="font-size:10px;color:#9CA3AF">${_mrEsc(u.designation || '')}</div></div>
      <span style="font-family:monospace;color:#6B7280;font-size:11px">${_mrEsc(u.employee_id)}</span>
      <span>${srcBadge}</span>
      <span style="text-align:right;font-size:10px;color:#6B7280" title="${_mrEsc((u.effective_actions||[]).join(', '))}">${(u.effective_actions||[]).length} action${(u.effective_actions||[]).length===1?'':'s'}</span>
    </div>`;
  });
  html += '</div>';
  body.innerHTML = html;
  _mrRefreshButton();
}

function _mrToggleUser(eid, checked) {
  if (checked) _mrState.selected.add(eid); else _mrState.selected.delete(eid);
  _mrRefreshButton();
  const sa = document.getElementById('mr-select-all');
  if (sa) sa.checked = _mrState.selected.size === _mrState.users.length && _mrState.users.length > 0;
}

function _mrToggleAll(checked) {
  if (checked) _mrState.users.forEach(u => _mrState.selected.add(u.employee_id));
  else _mrState.selected.clear();
  _mrRenderList();
}

function _mrRefreshButton() {
  const btn = document.getElementById('mr-confirm-btn');
  if (!btn) return;
  const n = _mrState.selected.size;
  btn.innerHTML = `<i class="fas fa-ban"></i> Revoke & Re-audit (${n})`;
  if (n > 0) {
    btn.style.opacity = '1';
    btn.style.pointerEvents = 'auto';
    btn.disabled = false;
  } else {
    btn.style.opacity = '0.5';
    btn.style.pointerEvents = 'none';
    btn.disabled = true;
  }
}

async function _mrConfirm() {
  const n = _mrState.selected.size;
  if (!n) return;
  if (!confirm(`Revoke '${_mrState.module}' access for ${n} user(s) in role '${_mrState.role}'?\n\nThis will persist an empty permission override and trigger a fresh audit PDF.`)) return;
  const btn = document.getElementById('mr-confirm-btn');
  if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Revoking…'; }
  try {
    const actor = (window.LOGGED_IN_EMPLOYEE_ID || (window.currentUser && window.currentUser.employee_id) || 'superadmin');
    const reasonEl = document.getElementById('mr-reason');
    const reason = reasonEl ? reasonEl.value.trim() : '';
    const res = await fetch(API + '/permission-audits/mass-revoke', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role: _mrState.role, module: _mrState.module, employee_ids: Array.from(_mrState.selected), reason: reason || null, actor_employee_id: actor }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Revoke failed');
    _mrClose();
    const msg = `Revoked ${d.affected_count} user(s). New audit: ${d.audit_ref || 'queued'}.` + (d.skipped_employees && d.skipped_employees.length ? ` Skipped ${d.skipped_employees.length}.` : '');
    alert(msg);
    // refresh panels
    if (typeof _asLoadHeatmap === 'function') _asLoadHeatmap();
    if (typeof _asLoadSignoffs === 'function') _asLoadSignoffs();
  } catch (e) {
    alert('Revoke failed: ' + (e.message || e));
    if (btn) { btn.disabled = false; btn.innerHTML = `<i class="fas fa-ban"></i> Revoke & Re-audit (${n})`; }
  }
}

async function _mrOpenHistory() {
  _mrClose();
  const html = `
  <div id="mr-modal" data-testid="mass-revoke-history-modal" style="position:fixed;inset:0;background:rgba(17,24,39,0.55);display:flex;align-items:center;justify-content:center;z-index:10000;padding:20px">
    <div style="background:#fff;border-radius:12px;width:100%;max-width:820px;max-height:86vh;display:flex;flex-direction:column;overflow:hidden">
      <div style="padding:18px 22px;border-bottom:1px solid #E5E7EB;display:flex;justify-content:space-between;align-items:center">
        <div>
          <div style="font-size:11px;color:#92400E;font-weight:700;letter-spacing:0.5px;margin-bottom:2px"><i class="fas fa-history"></i> MASS REVOKE · HISTORY</div>
          <div style="font-size:15px;color:#111827;font-weight:700">Recent revocation actions</div>
        </div>
        <button onclick="_mrClose()" data-testid="mr-history-close" style="background:none;border:none;color:#6B7280;font-size:18px;cursor:pointer"><i class="fas fa-times"></i></button>
      </div>
      <div id="mr-history-body" style="flex:1;overflow:auto;padding:16px 22px"><div style="text-align:center;color:#9CA3AF;padding:30px"><i class="fas fa-spinner fa-spin"></i></div></div>
    </div>
  </div>`;
  document.body.insertAdjacentHTML('beforeend', html);
  try {
    const res = await fetch(API + '/permission-audits/mass-revoke/history?limit=50');
    const d = await res.json();
    const body = document.getElementById('mr-history-body');
    if (!body) return;
    const actions = d.actions || [];
    if (!actions.length) {
      body.innerHTML = `<div style="text-align:center;color:#9CA3AF;padding:40px;font-size:12px"><i class="fas fa-inbox" style="font-size:28px;display:block;margin-bottom:8px"></i>No mass-revoke actions recorded yet.</div>`;
      return;
    }
    let html = '';
    actions.forEach(a => {
      const when = a.created_at ? new Date(a.created_at).toLocaleString() : '';
      const names = (a.affected_employees || []).map(x => _mrEsc(x.name || x.employee_id)).slice(0, 5).join(', ');
      const more = (a.affected_employees || []).length > 5 ? ` +${a.affected_employees.length - 5} more` : '';
      html += `<div style="padding:12px;border:1px solid #E5E7EB;border-radius:8px;margin-bottom:8px;background:#FFFBEB">
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:flex-start">
          <div>
            <div style="font-weight:700;color:#111827;font-size:13px"><span style="color:#92400E">${_mrEsc((a.role||'').toUpperCase())} × ${_mrEsc(a.module)}</span></div>
            <div style="font-size:11px;color:#6B7280;margin-top:3px">${_mrEsc(a.affected_count || 0)} user(s) affected · by ${_mrEsc(a.actor_employee_id || '—')} · ${_mrEsc(when)}</div>
            ${a.reason ? `<div style="font-size:11px;color:#374151;margin-top:4px;font-style:italic">"${_mrEsc(a.reason)}"</div>` : ''}
            <div style="font-size:10.5px;color:#374151;margin-top:6px">${names}${more}</div>
          </div>
        </div>
      </div>`;
    });
    body.innerHTML = html;
  } catch (e) {
    const body = document.getElementById('mr-history-body');
    if (body) body.innerHTML = `<div style="color:#EF4444;font-size:12px">Failed to load history: ${_mrEsc(e.message)}</div>`;
  }
}

// Expose for inline onclick attributes
window._mrOpen = _mrOpen;
window._mrClose = _mrClose;
window._mrToggleUser = _mrToggleUser;
window._mrToggleAll = _mrToggleAll;
window._mrConfirm = _mrConfirm;
window._mrOpenHistory = _mrOpenHistory;
