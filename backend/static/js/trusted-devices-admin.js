// Admin Trusted Devices (pt.67 / pt.529) — every trusted phone (Face ID / fingerprint quick sign-in in the app) and trusted computer
// (admin portal, 7 days), with revoke; plus the per-employee lookup for offboarding.
let _tdaUsers = null;
let _tdaDevices = [];
let _tdaCurrentEid = '';
let _tdaAll = { devices: [], counts: {} };
let _tdaFilter = { status: 'active', kind: 'all', q: '' };

async function renderTrustedDevicesAdmin(c) {
  c.innerHTML = `
  <div class="card" style="max-width:1100px" data-testid="tda-page">
    <h2 style="margin-top:0">Trusted Devices</h2>
    <p style="color:#666;font-size:14px;line-height:1.6;margin-bottom:6px">
      <b>Phones</b> appear here once someone turns on Face ID / fingerprint sign-in in the installed Nishka One app (not the web version).
      <b>Computers</b> appear when someone ticks “Trust this computer” after the admin-portal sign-in code — the code is then skipped there for 7 days.
      Revoke any of them (lost phone, shared PC, leaver) and that device is asked for the password and code again.
    </p>
    <div id="tda-counts" data-testid="tda-counts" style="display:flex;gap:10px;flex-wrap:wrap;margin:12px 0"></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px">
      <select id="tda-f-status" data-testid="tda-f-status" onchange="_tdaFilter.status=this.value;tdaLoadAll()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px">
        <option value="active">Active</option><option value="revoked">Revoked / expired</option><option value="all">All</option></select>
      <select id="tda-f-kind" data-testid="tda-f-kind" onchange="_tdaFilter.kind=this.value;tdaPaintAll()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px">
        <option value="all">Phones + computers + app</option><option value="phone">Phones only</option><option value="computer">Computers only</option><option value="app">App “no code” only</option></select>
      <input id="tda-f-q" data-testid="tda-f-q" placeholder="Search name, ID or device…" oninput="_tdaFilter.q=this.value.toLowerCase();tdaPaintAll()" style="padding:7px 10px;border:1px solid #ccc;border-radius:8px;min-width:240px">
    </div>
    <div id="tda-all" data-testid="tda-all"><p style="color:#666">Loading…</p></div>
  </div>
  <div class="card" style="max-width:1100px;margin-top:16px">
    <h3 style="margin-top:0">One employee (offboarding)</h3>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0">
      <input list="tda-users" id="tda-emp" placeholder="Search employee by name or ID…" style="padding:8px 10px;min-width:340px;border:1px solid #ccc;border-radius:8px" data-testid="tda-emp-input" />
      <datalist id="tda-users"></datalist>
      <button class="btn" style="background:#2563eb;color:#fff;font-weight:600" onclick="tdaLoad()" data-testid="tda-load-btn">View devices</button>
    </div>
    <div id="tda-status" style="font-size:13px;color:#666;min-height:18px"></div>
    <div id="tda-result"></div>
  </div>`;
  tdaLoadAll();
  try {
    if (!_tdaUsers) {
      const r = await fetch(API + '/users?_t=' + Date.now(), { cache: 'no-store' });
      _tdaUsers = await r.json();
    }
    const dl = document.getElementById('tda-users');
    if (dl) dl.innerHTML = (_tdaUsers || []).map(u => '<option value="' + _tdaEsc(u.employee_id) + '">' + _tdaEsc((u.employee_id || '') + ' — ' + (u.name || '')) + '</option>').join('');
  } catch (e) { /* datalist is optional; manual ID entry still works */ }
}

async function tdaLoadAll() {
  const out = document.getElementById('tda-all');
  if (!out) return;
  try {
    const r = await fetch(API + '/trusted-devices/all?status=' + encodeURIComponent(_tdaFilter.status));
    const d = await r.json();
    if (!r.ok) { out.innerHTML = '<p style="color:#DC2626">' + _tdaEsc(d.detail || 'Could not load') + '</p>'; return; }
    _tdaAll = d;
    const k = d.counts || {};
    const chip = (label, n, col) => '<div style="padding:8px 14px;border-radius:10px;background:' + col + '1a;color:' + col + ';font-weight:700;font-size:13px">' + label + ': ' + (n || 0) + '</div>';
    document.getElementById('tda-counts').innerHTML = chip('Active', k.active, '#047857') + chip('Phones', k.phones, '#2563EB') + chip('Computers', k.computers, '#7C3AED') + chip('App “no code”', k.apps, '#0F766E') + chip('Revoked / expired', k.revoked, '#6B7280');
    tdaPaintAll();
  } catch (e) { out.innerHTML = '<p style="color:#DC2626">Error: ' + _tdaEsc(e) + '</p>'; }
}

function _tdaThisPc() { try { return localStorage.getItem('nishka_pc_id') || ''; } catch (e) { return ''; } }
function _tdaKind(x) { return x.kind === 'computer' ? 'computer' : x.kind === 'app' ? 'app' : 'phone'; }   // pt.636 — 'app' = the app's "No code on this device" tick
function _tdaTimed(x) { return x.kind === 'computer' || x.kind === 'app'; }
function _tdaExpired(x) { return _tdaTimed(x) && x.trusted_until && new Date(x.trusted_until) < new Date(); }

function tdaPaintAll() {
  const out = document.getElementById('tda-all');
  const f = _tdaFilter;
  const rows = (_tdaAll.devices || []).filter(x => (f.kind === 'all' || _tdaKind(x) === f.kind)
    && (!f.q || [x.employee_id, x.name, x.device_name, x.branch].join(' ').toLowerCase().includes(f.q)));
  if (!rows.length) {
    out.innerHTML = '<p style="color:#666" data-testid="tda-all-empty">No ' + (f.status === 'active' ? 'active ' : '') + 'trusted devices' + (f.q || f.kind !== 'all' ? ' match this filter' : ' yet') + '.'
      + (f.status === 'active' && !f.q ? ' Phones appear after Face ID / fingerprint is turned on in the installed app; computers after “Trust this computer” on the portal sign-in.' : '') + '</p>';
    return;
  }
  window._tdaRows = rows;
  out.innerHTML = '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px"><tr style="background:#F9FAFB;text-align:left">'
    + '<th style="padding:8px">Employee</th><th style="padding:8px">Device</th><th style="padding:8px">Type</th><th style="padding:8px">Trusted since</th><th style="padding:8px">Last used</th><th style="padding:8px">Until</th><th style="padding:8px"></th></tr>'
    + rows.map((x, i) => {
      const exp = _tdaExpired(x), off = !x.active || exp;
      return '<tr data-testid="tda-row-' + i + '" style="border-top:1px solid #F3F4F6;' + (off ? 'opacity:.6' : '') + '">'
        + '<td style="padding:8px"><b>' + _tdaEsc(x.name || x.employee_id) + '</b><div style="font-size:11px;color:#888">' + _tdaEsc(x.employee_id) + (x.branch ? ' · ' + _tdaEsc(x.branch) : '') + '</div></td>'
        + '<td style="padding:8px">' + _tdaEsc(x.device_name || 'Unknown device') + (x.kind === 'computer' && x.device_id === _tdaThisPc() ? ' <span data-testid="tda-this-pc-' + i + '" style="padding:1px 7px;border-radius:999px;background:#ECFDF5;color:#047857;font-size:10.5px;font-weight:700">This computer</span>' : '') + '<div style="font-size:11px;color:#888">' + (x.kind === 'computer' ? 'ID …' + _tdaEsc(String(x.device_id || '').slice(-6)) + ' · ' : '') + _tdaEsc(((x.platform || '') + (x.os_version ? ' ' + x.os_version : '')).toUpperCase()) + '</div></td>'
        + '<td style="padding:8px"><span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:' + (_tdaKind(x) === 'computer' ? '#EDE9FE;color:#6D28D9' : _tdaKind(x) === 'app' ? '#CCFBF1;color:#0F766E' : '#DBEAFE;color:#1D4ED8') + '">' + (_tdaKind(x) === 'computer' ? 'Computer' : _tdaKind(x) === 'app' ? 'App · no code' : 'Phone') + '</span></td>'
        + '<td style="padding:8px">' + _tdaDate(x.enabled_at) + '</td><td style="padding:8px">' + _tdaDate(x.last_used_at) + '</td>'
        + '<td style="padding:8px">' + (_tdaTimed(x) ? (exp ? '<span style="color:#B45309">Expired ' + _tdaDate(x.trusted_until) + '</span>' : _tdaDate(x.trusted_until)) : (x.active ? 'Until revoked' : 'Revoked ' + _tdaDate(x.revoked_at))) + '</td>'
        + '<td style="padding:8px;text-align:right">' + (x.active && !exp ? '<button class="btn" style="border:1.5px solid #DC2626;color:#DC2626;font-weight:600" onclick="tdaRevokeRow(' + i + ')" data-testid="tda-row-revoke-' + i + '">Revoke</button>' : '') + '</td></tr>';
    }).join('') + '</table></div>';
}

async function tdaRevokeRow(i) {
  const x = (window._tdaRows || [])[i];
  if (!x || !confirm('Stop trusting "' + (x.device_name || 'this device') + '" for ' + (x.name || x.employee_id) + '?\n\nThat device will need the password and code again.')) return;
  const r = await fetch(API + '/trusted-devices/revoke', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: x.employee_id, device_id: x.device_id }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Failed to revoke'); return; }
  tdaLoadAll();
}

async function tdaLoad() {
  const raw = (document.getElementById('tda-emp').value || '').trim();
  const eid = raw.split(' ')[0].trim();  // datalist sets value = employee_id
  const status = document.getElementById('tda-status');
  const out = document.getElementById('tda-result');
  if (!eid) { status.textContent = 'Enter an employee ID or name first.'; return; }
  status.innerHTML = '<span style="color:#2563eb">Loading…</span>';
  out.innerHTML = '';
  try {
    const r = await fetch(API + '/trusted-devices/admin-list?employee_id=' + encodeURIComponent(eid));
    const d = await r.json();
    if (!r.ok) { status.innerHTML = '<span style="color:#DC2626">' + _tdaEsc(d.detail || 'Failed to load') + '</span>'; return; }
    _tdaCurrentEid = eid;
    _tdaDevices = d.devices || [];
    const emp = d.employee || {};
    status.innerHTML = '<span style="color:#111;font-weight:600">' + _tdaEsc((emp.name || eid) + (emp.employee_id ? ' (' + emp.employee_id + ')' : '')) + '</span> · ' + d.active_count + ' active, ' + d.revoked_count + ' revoked';
    out.innerHTML = tdaRenderDevices(d);
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Error: ' + _tdaEsc(e) + '</span>';
  }
}

function tdaRenderDevices(d) {
  let html = '';
  if (!d.devices.length) {
    html += '<p style="color:#666;margin-top:12px" data-testid="tda-empty">No active trusted devices for this employee.</p>';
  } else {
    html += '<div style="margin:12px 0 6px"><button class="btn" style="background:#DC2626;color:#fff;font-weight:600" onclick="tdaRevokeAll()" data-testid="tda-revoke-all-btn">Revoke ALL ' + d.devices.length + ' device' + (d.devices.length === 1 ? '' : 's') + ' (offboarding)</button></div>';
    html += '<div>' + d.devices.map((x, i) => tdaCard(x, i, false)).join('') + '</div>';
  }
  if (d.revoked && d.revoked.length) {
    html += '<h4 style="margin:18px 0 6px;color:#888">Previously revoked</h4>' + d.revoked.map((x, i) => tdaCard(x, i, true)).join('');
  }
  return html;
}

async function tdaRevokeAll() {
  if (!_tdaCurrentEid || !_tdaDevices.length) return;
  if (!confirm('Revoke ALL ' + _tdaDevices.length + ' trusted device(s) for this employee?\n\nUse this when offboarding a leaver — each device will be asked for a password next time it tries to sign in.')) return;
  try {
    const r = await fetch(API + '/trusted-devices/revoke-all', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: _tdaCurrentEid }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Failed to revoke all'); return; }
    alert('Revoked ' + d.revoked + ' device(s).');
    tdaLoad();
    tdaLoadAll();
  } catch (e) { alert('Error: ' + e); }
}

function tdaCard(x, i, revoked) {
  const meta = (_tdaKind(x) === 'computer' ? 'COMPUTER · ' : _tdaKind(x) === 'app' ? 'APP · NO CODE · ' : 'PHONE · ') + (x.platform || '').toUpperCase() + (x.os_version ? ' ' + x.os_version : '');
  return '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;border:1px solid ' + (revoked ? '#eee' : '#e2e8f0') + ';border-radius:12px;padding:12px 16px;margin-bottom:10px;' + (revoked ? 'opacity:.6' : '') + '" data-testid="tda-device-' + (revoked ? 'revoked-' : '') + i + '">'
    + '<div><div style="font-weight:700">' + _tdaEsc(x.device_name || 'Unknown device') + '</div>'
    + '<div style="font-size:12px;color:#888">' + _tdaEsc(meta) + ' · Enabled ' + _tdaDate(x.enabled_at) + ' · Last used ' + _tdaDate(x.last_used_at) + (x.trusted_until ? ' · Until ' + _tdaDate(x.trusted_until) : '') + '</div></div>'
    + (revoked
        ? '<span style="font-size:12px;color:#999;white-space:nowrap">Revoked ' + _tdaDate(x.revoked_at) + '</span>'
        : '<button class="btn" style="border:1.5px solid #DC2626;color:#DC2626;font-weight:600;white-space:nowrap" onclick="tdaRevoke(' + i + ')" data-testid="tda-revoke-' + i + '">Revoke</button>')
    + '</div>';
}

async function tdaRevoke(i) {
  const x = _tdaDevices[i];
  if (!x || !_tdaCurrentEid) return;
  if (!confirm('Revoke "' + (x.device_name || 'this device') + '" for this employee?\n\nThat device will need the password (and code) again the next time it is used.')) return;
  try {
    const r = await fetch(API + '/trusted-devices/revoke', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: _tdaCurrentEid, device_id: x.device_id }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Failed to revoke'); return; }
    tdaLoad();
    tdaLoadAll();
  } catch (e) { alert('Failed to revoke: ' + e); }
}

function _tdaDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear();
}
function _tdaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
