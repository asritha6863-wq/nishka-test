// ============ WALK-INS ADMIN PORTAL ============
// Admin view: filter/inspect/delete live entries, manage daily logger, view per-branch stats.

let _wiFilters = { branch: 'ALL', date: '' };

async function renderWalkInsAdmin(c) {
  const today = new Date();
  today.setHours(today.getHours() + 4); // UAE
  _wiFilters.date = today.toISOString().slice(0, 10);

  c.innerHTML = `
    <div style="padding:20px;max-width:1300px;margin:0 auto;">
      <h2 style="color:#1A1A2E;margin-bottom:8px;">Walk-Ins Admin</h2>
      <p style="color:#64748B;margin-bottom:16px;">Admin view of live walk-in entries. Filter by date / branch, delete erroneous entries, manage daily logger.</p>

      <!-- Filters -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:14px;margin-bottom:16px;display:flex;gap:10px;align-items:end;flex-wrap:wrap;">
        <div>
          <label style="display:block;font-weight:600;font-size:12px;color:#6B7280;">Date (UAE)</label>
          <input id="wi-date" type="date" value="${_wiFilters.date}" style="padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        </div>
        <div>
          <label style="display:block;font-weight:600;font-size:12px;color:#6B7280;">Branch</label>
          <select id="wi-branch" style="padding:8px;border:1px solid #E5E7EB;border-radius:6px;">
            <option value="ALL">All branches</option>
          </select>
        </div>
        <button onclick="wiRefresh()" style="padding:9px 18px;background:#8B1A3A;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">Apply</button>
        <div style="flex:1;"></div>
        <button onclick="wiExportCSV()" style="padding:9px 14px;background:#fff;color:#10B981;border:1px solid #10B981;border-radius:6px;font-weight:600;cursor:pointer;">Export CSV</button>
      </div>

      <!-- Stats Tiles -->
      <div id="wi-stats" style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:18px;"></div>

      <!-- Logger Assignment -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:14px;margin-bottom:16px;">
        <h3 style="margin:0 0 10px 0;color:#8B1A3A;">Daily Logger Assignment</h3>
        <div id="wi-logger" style="color:#64748B;">Loading…</div>
      </div>

      <!-- Entries Table -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;">
        <div id="wi-entries">Loading entries…</div>
      </div>
    </div>
  `;
  await wiLoadBranches();
  await wiRefresh();
}

async function wiLoadBranches() {
  try {
    const r = await fetch(API + '/branches');
    const list = await r.json();
    const sel = document.getElementById('wi-branch');
    for (const b of (list || [])) {
      const o = document.createElement('option');
      o.value = b.branch_code || b.name || b.code;
      o.textContent = b.name || b.branch_code;
      sel.appendChild(o);
    }
  } catch (e) { /* silent */ }
}

async function wiRefresh() {
  _wiFilters.date = document.getElementById('wi-date').value;
  _wiFilters.branch = document.getElementById('wi-branch').value;
  await Promise.all([wiLoadStats(), wiLoadEntries(), wiLoadLogger()]);
}

async function wiLoadStats() {
  try {
    const qs = `?date=${_wiFilters.date}${_wiFilters.branch !== 'ALL' ? '&branch=' + _wiFilters.branch : ''}`;  // date-fmt-ok: API query param (ISO required)
    const r = await fetch(API + '/walk-ins/entries' + qs);
    const entries = r.ok ? await r.json() : [];
    const total = entries.reduce((a, e) => a + (e.group_size || 0), 0);
    const purchases = entries.filter(e => e.category === 'purchase').reduce((a, e) => a + (e.group_size || 0), 0);
    const schemes = entries.filter(e => e.category === 'scheme').reduce((a, e) => a + (e.group_size || 0), 0);
    const convRate = total > 0 ? (purchases / total * 100).toFixed(1) : '0.0';
    document.getElementById('wi-stats').innerHTML = `
      ${wiTile('Total Walk-ins', total, '#8B1A3A')}
      ${wiTile('Purchases', purchases, '#10B981')}
      ${wiTile('Scheme', schemes, '#F59E0B')}
      ${wiTile('Conversion %', convRate + '%', '#0EA5E9')}
    `;
    window._wiLastEntries = entries;
  } catch (e) {
    document.getElementById('wi-stats').innerHTML = `<div style="color:#DC2626;">Stats failed: ${e}</div>`;
  }
}
function wiTile(l, v, c) {
  return `<div style="flex:1;min-width:160px;background:#fff;border:1px solid #E5E7EB;border-left:3px solid ${c};border-radius:8px;padding:12px;">
    <div style="color:#6B7280;font-size:11px;font-weight:700;letter-spacing:0.5px;">${l.toUpperCase()}</div>
    <div style="color:${c};font-size:24px;font-weight:700;margin-top:4px;">${v}</div>
  </div>`;
}

async function wiLoadEntries() {
  const box = document.getElementById('wi-entries');
  try {
    const entries = window._wiLastEntries || [];
    if (!entries.length) { box.innerHTML = '<div style="padding:30px;text-align:center;color:#94A3B8;">No entries for this date / branch.</div>'; return; }
    // Newest first
    entries.sort((a, b) => (b.timestamp || '').localeCompare(a.timestamp || ''));
    const rows = entries.map(e => {
      const t = e.timestamp ? new Date(e.timestamp) : null;
      const uae = t ? new Date(t.getTime() + 4*3600*1000).toISOString().slice(11,16) : '-';
      const catColor = e.category === 'purchase' ? '#10B981' : '#F59E0B';
      return `
        <tr style="border-top:1px solid #F3F4F6;">
          <td style="padding:8px 10px;">${uae}</td>
          <td style="padding:8px 10px;">${e.branch || '-'}</td>
          <td style="padding:8px 10px;">${e.employee_name || e.employee_id || '-'}</td>
          <td style="padding:8px 10px;text-align:center;font-weight:700;">${e.group_size || 0}</td>
          <td style="padding:8px 10px;"><span style="background:${catColor}20;color:${catColor};padding:2px 8px;border-radius:4px;font-size:11px;font-weight:700;text-transform:uppercase;">${e.category}</span></td>
          <td style="padding:8px 10px;">
            <button onclick="wiDelete('${e._id || e.id}','${e.employee_id}')" style="padding:3px 8px;font-size:11px;border:1px solid #DC2626;color:#DC2626;background:#fff;border-radius:4px;cursor:pointer;">Delete</button>
          </td>
        </tr>
      `;
    }).join('');
    box.innerHTML = `
      <table style="width:100%;border-collapse:collapse;font-size:13px;">
        <thead>
          <tr style="background:#F8F9FB;text-align:left;">
            <th style="padding:10px;">Time (UAE)</th>
            <th style="padding:10px;">Branch</th>
            <th style="padding:10px;">Logger</th>
            <th style="padding:10px;text-align:center;">Group Size</th>
            <th style="padding:10px;">Category</th>
            <th style="padding:10px;">Actions</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    `;
  } catch (e) {
    box.innerHTML = `<div style="padding:20px;color:#DC2626;">Entries load failed: ${e}</div>`;
  }
}

async function wiLoadLogger() {
  const box = document.getElementById('wi-logger');
  try {
    const branch = _wiFilters.branch === 'ALL' ? '' : _wiFilters.branch;
    const r = await fetch(API + '/walk-ins/logger-assignment' + (branch ? `?branch=${branch}` : ''));
    const list = r.ok ? await r.json() : [];
    if (!list || !list.length) { box.innerHTML = '<span style="color:#94A3B8;">No logger assigned today.</span>'; return; }
    box.innerHTML = list.map(l => `
      <div style="display:inline-block;background:#FDF2F8;border:1px solid #F9A8D4;padding:8px 12px;border-radius:6px;margin-right:8px;margin-bottom:6px;">
        <b>${l.branch || ''}</b>: ${l.employee_name || l.employee_id} <span style="color:#94A3B8;">(${l.employee_id})</span>
      </div>
    `).join('');
  } catch (e) { box.innerHTML = `<span style="color:#DC2626;">${e}</span>`; }
}

async function wiDelete(entryId, empId) {
  if (!confirm('Delete this walk-in entry? This also decrements the hourly aggregate.')) return;
  try {
    const r = await fetch(API + '/walk-ins/live-entry/' + entryId + '?employee_id=' + empId, { method: 'DELETE' });
    const out = await r.json();
    if (!r.ok) throw new Error(out.detail || 'Delete failed');
    await wiRefresh();
  } catch (e) { alert('Failed: ' + (e.message||e)); }
}

function wiExportCSV() {
  const entries = window._wiLastEntries || [];
  if (!entries.length) { alert('No data to export'); return; }
  const rows = [['Time (UAE)','Branch','Logger ID','Logger Name','Group Size','Category']];
  entries.forEach(e => {
    const t = e.timestamp ? new Date(e.timestamp) : null;
    const uae = t ? new Date(t.getTime() + 4*3600*1000).toISOString().replace('T',' ').slice(0,16) : '-';
    rows.push([uae, e.branch||'', e.employee_id||'', e.employee_name||'', e.group_size||0, e.category||'']);
  });
  const csv = rows.map(r => r.map(c => `"${String(c).replace(/"/g,'""')}"`).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = `walkins_${_wiFilters.date}_${_wiFilters.branch}.csv`; a.click();
  URL.revokeObjectURL(url);
}
