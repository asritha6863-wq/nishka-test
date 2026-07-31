// Admin Trusted Devices (pt.67) — HR / SuperAdmin look up any employee and
// revoke their biometric-trusted devices during offboarding or if lost.
let _tdaUsers = null;
let _tdaDevices = [];
let _tdaCurrentEid = '';

async function renderTrustedDevicesAdmin(c) {
  c.innerHTML = `
  <div class="card" style="max-width:920px">
    <h2 style="margin-top:0">Trusted Devices</h2>
    <p style="color:#666;font-size:14px;line-height:1.6">
      See the devices where a staff member has turned on biometric (Face ID / Fingerprint)
      quick sign-in, and revoke any of them &mdash; e.g. when offboarding or if a device is lost.
      A revoked device is asked for a password the next time it tries to sign in.
    </p>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:14px 0">
      <input list="tda-users" id="tda-emp" placeholder="Search employee by name or ID…" style="padding:8px 10px;min-width:340px;border:1px solid #ccc;border-radius:8px" data-testid="tda-emp-input" />
      <datalist id="tda-users"></datalist>
      <button class="btn" style="background:#2563eb;color:#fff;font-weight:600" onclick="tdaLoad()" data-testid="tda-load-btn">View devices</button>
    </div>
    <div id="tda-status" style="font-size:13px;color:#666;min-height:18px"></div>
    <div id="tda-result"></div>
  </div>`;
  try {
    if (!_tdaUsers) {
      const r = await fetch(API + '/users?_t=' + Date.now(), { cache: 'no-store' });
      _tdaUsers = await r.json();
    }
    const dl = document.getElementById('tda-users');
    if (dl) dl.innerHTML = (_tdaUsers || []).map(u => '<option value="' + _tdaEsc(u.employee_id) + '">' + _tdaEsc((u.employee_id || '') + ' — ' + (u.name || '')) + '</option>').join('');
  } catch (e) { /* datalist is optional; manual ID entry still works */ }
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
    const r = await fetch(API + '/trusted-devices/admin-list?employee_id=' + encodeURIComponent(eid) + '&requester_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (!r.ok) { status.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Failed to load') + '</span>'; return; }
    _tdaCurrentEid = eid;
    _tdaDevices = d.devices || [];
    const emp = d.employee || {};
    status.innerHTML = '<span style="color:#111;font-weight:600">' + _tdaEsc((emp.name || eid) + (emp.employee_id ? ' (' + emp.employee_id + ')' : '')) + '</span> · ' + d.active_count + ' active, ' + d.revoked_count + ' revoked';
    out.innerHTML = tdaRenderDevices(d);
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>';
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
      body: JSON.stringify({ employee_id: _tdaCurrentEid, requester_id: currentUser.employee_id }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Failed to revoke all'); return; }
    alert('Revoked ' + d.revoked + ' device(s).');
    tdaLoad();
  } catch (e) { alert('Error: ' + e); }
}

function tdaCard(x, i, revoked) {
  const meta = (x.platform || '').toUpperCase() + (x.os_version ? ' ' + x.os_version : '');
  return '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;border:1px solid ' + (revoked ? '#eee' : '#e2e8f0') + ';border-radius:12px;padding:12px 16px;margin-bottom:10px;' + (revoked ? 'opacity:.6' : '') + '" data-testid="tda-device-' + (revoked ? 'revoked-' : '') + i + '">'
    + '<div><div style="font-weight:700">' + _tdaEsc(x.device_name || 'Unknown device') + '</div>'
    + '<div style="font-size:12px;color:#888">' + _tdaEsc(meta) + ' · Enabled ' + _tdaDate(x.enabled_at) + ' · Last used ' + _tdaDate(x.last_used_at) + '</div></div>'
    + (revoked
        ? '<span style="font-size:12px;color:#999;white-space:nowrap">Revoked ' + _tdaDate(x.revoked_at) + '</span>'
        : '<button class="btn" style="border:1.5px solid #DC2626;color:#DC2626;font-weight:600;white-space:nowrap" onclick="tdaRevoke(' + i + ')" data-testid="tda-revoke-' + i + '">Revoke</button>')
    + '</div>';
}

async function tdaRevoke(i) {
  const x = _tdaDevices[i];
  if (!x || !_tdaCurrentEid) return;
  if (!confirm('Revoke "' + (x.device_name || 'this device') + '" for this employee?\n\nBiometric quick sign-in on that device will stop working the next time it is used.')) return;
  try {
    const r = await fetch(API + '/trusted-devices/revoke', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: _tdaCurrentEid, device_id: x.device_id, requester_id: currentUser.employee_id }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Failed to revoke'); return; }
    tdaLoad();
  } catch (e) { alert('Failed to revoke: ' + e); }
}

function _tdaDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear();
}
function _tdaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
