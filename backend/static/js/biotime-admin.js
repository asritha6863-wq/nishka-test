// BioTime Integration Admin Pages
// Renders BioTime Dashboard and Mobile Check-in Configuration

async function renderBiotimeDashboard(container) {
  container.innerHTML = '<div style="padding:24px"><h2 style="margin-bottom:4px">BioTime Integration</h2><p style="color:#666;margin-bottom:24px">Sync attendance from BioTime 9.5 punching machines</p><div id="biotime-content"><p>Loading...</p></div></div>';

  const c = document.getElementById('biotime-content');
  try {
    const [statusRes, historyRes] = await Promise.all([
      fetch('/api/biotime/status'),
      fetch('/api/biotime/sync-history')
    ]);
    const status = await statusRes.json();
    const history = await historyRes.json();

    let html = '';

    // Status Cards
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-bottom:24px">';
    html += `<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:12px;padding:16px">
      <div style="font-size:12px;color:#15803d;text-transform:uppercase;font-weight:600">Connection</div>
      <div style="font-size:24px;font-weight:700;color:${status.configured ? '#166534' : '#B91C1C'};margin-top:4px" data-testid="bt-connection">${status.configured ? 'Active' : 'Not Configured'}</div>
      <div style="font-size:11px;color:#666;margin-top:4px">${status.biotime_url || 'N/A'}</div>
    </div>`;
    html += `<div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:12px;padding:16px">
      <div style="font-size:12px;color:#1d4ed8;text-transform:uppercase;font-weight:600">Today's BioTime Records</div>
      <div style="font-size:24px;font-weight:700;color:#1e40af;margin-top:4px">${status.today_biotime_records}</div>
      <div style="font-size:11px;color:#666;margin-top:4px">Synced from machines</div>
    </div>`;
    html += `<div style="background:#fefce8;border:1px solid #fde68a;border-radius:12px;padding:16px">
      <div style="font-size:12px;color:#a16207;text-transform:uppercase;font-weight:600">Mobile Check-in Enabled</div>
      <div style="font-size:24px;font-weight:700;color:#92400e;margin-top:4px">${status.mobile_checkin_enabled_employees}</div>
      <div style="font-size:11px;color:#666;margin-top:4px">Employees</div>
    </div>`;

    const lastSync = status.last_sync;
    const syncTime = lastSync ? fmtDateTimeGST(lastSync.last_sync_time) : 'Never';
    const la = status.last_attempt;  // pt.503 — every run, with the reason when it failed
    html += `<div style="background:#faf5ff;border:1px solid #e9d5ff;border-radius:12px;padding:16px">
      <div style="font-size:12px;color:#7c3aed;text-transform:uppercase;font-weight:600">Last Sync</div>
      <div style="font-size:18px;font-weight:700;color:#6b21a8;margin-top:4px">${syncTime}</div>
      <div style="font-size:11px;color:#666;margin-top:4px">New punches: ${lastSync ? lastSync.records_synced : 0} | Already in: ${lastSync ? lastSync.records_skipped : 0}</div>
      ${la ? `<div data-testid="bt-last-attempt" style="font-size:11px;margin-top:6px;color:${la.status === 'success' ? '#166534' : '#B91C1C'}">Last run ${fmtDateTimeGST(la.at)} · ${la.status === 'success' ? '✓ OK' : '✕ ' + (la.error || la.status)}</div>` : ''}
    </div>`;
    html += '</div>';
    if (!status.configured) {
      html += `<div data-testid="bt-not-configured" style="background:#FEF2F2;border:1px solid #FECACA;border-radius:10px;padding:12px 16px;margin-bottom:16px;font-size:13px;color:#991B1B"><b>Not connected on this server.</b> ${_btEsc(status.not_configured_reason || '')}<br>Missing: <b>${_btEsc((status.missing_settings || []).join(', '))}</b>. Until then nothing is read from the machines — Sync / Re-sync / staff check stay blocked.</div>`;
    }
    if ((status.waiting_numbers || []).length) {
      html += `<div data-testid="bt-waiting-numbers" style="background:#FFF7ED;border:1px solid #FED7AA;border-radius:10px;padding:10px 14px;margin-bottom:16px;font-size:12.5px;color:#9A3412">⏳ Punches waiting for machine numbers linked to nobody yet: <b>${status.waiting_numbers.join(', ')}</b> — give the person this Punch ID (Punch IDs / staff check, or their profile) and the punches move to them.</div>`;
    }

    // Sync Now + Live Transactions buttons
    html += '<div style="display:flex;gap:12px;margin-bottom:24px">';
    html += '<button onclick="biotimeSyncNow()" style="background:#1d4ed8;color:#fff;border:none;padding:10px 24px;border-radius:8px;cursor:pointer;font-weight:600">Sync Now</button>';
    html += '<button onclick="biotimeFetchLive()" style="background:#059669;color:#fff;border:none;padding:10px 24px;border-radius:8px;cursor:pointer;font-weight:600">View Live Transactions</button>';
    html += '<button data-testid="bt-staff-check-btn" onclick="biotimeStaffCheck()" style="background:#C04365;color:#fff;border:none;padding:10px 24px;border-radius:8px;cursor:pointer;font-weight:600">Punch IDs / staff check</button>';
    html += '<span style="display:inline-flex;gap:6px;align-items:center;font-size:12px;color:#6b7280">Re-read from <input type="date" id="bt-from-date" data-testid="bt-from-date" style="padding:6px;border:1px solid #e5e7eb;border-radius:6px"><button data-testid="bt-resync-btn" onclick="biotimeSyncNow(document.getElementById(\'bt-from-date\').value)" style="background:#fff;border:1px solid #1d4ed8;color:#1d4ed8;padding:7px 12px;border-radius:8px;cursor:pointer;font-weight:600">Re-sync</button></span>';
    html += '</div>';
    html += '<div id="bt-staff-check" data-testid="bt-staff-check"></div>';
    html += '<div style="font-size:12px;color:#6b7280;margin:-12px 0 20px">Machine punches sync every hour (press Sync Now for an immediate read). The earliest punch-in and the latest punch-out of the machine or the app count; a check-out before 05:00 belongs to the previous day\'s shift. Each person\'s Punch ID (the number on the machine) decides whose punches they are; without one, the machine number = the same employee ID (36 → 036).</div>';

    // Terminal Mapping
    html += '<div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px;margin-bottom:24px">';
    html += '<h3 style="margin-bottom:12px">Terminal to Branch Mapping</h3>';
    html += '<table style="width:100%;border-collapse:collapse">';
    html += '<thead><tr style="background:#f9fafb"><th style="padding:8px 12px;text-align:left;border-bottom:2px solid #e5e7eb">BioTime Terminal</th><th style="padding:8px 12px;text-align:left;border-bottom:2px solid #e5e7eb">Nishka Branch</th><th style="padding:8px 12px;text-align:center;border-bottom:2px solid #e5e7eb">Action</th></tr></thead>';
    html += '<tbody>';
    const mapping = status.terminal_mapping || {};
    for (const [alias, branch] of Object.entries(mapping)) {
      html += `<tr><td style="padding:8px 12px;border-bottom:1px solid #f3f4f6">${alias}</td><td style="padding:8px 12px;border-bottom:1px solid #f3f4f6;font-weight:600">${branch}</td><td style="padding:8px 12px;border-bottom:1px solid #f3f4f6;text-align:center"><button onclick="editTerminalMapping('${alias}','${branch}')" style="background:#f59e0b;color:#fff;border:none;padding:4px 12px;border-radius:6px;cursor:pointer;font-size:12px">Edit</button></td></tr>`;
    }
    html += '</tbody></table>';
    html += '<div style="margin-top:12px"><button onclick="addTerminalMapping()" style="background:#6366f1;color:#fff;border:none;padding:8px 16px;border-radius:6px;cursor:pointer;font-size:13px">+ Add Mapping</button></div>';
    html += '</div>';

    // pt.523 — one day's punches with name + Punch ID, search / sort / branch / Excel, and who hasn't punched in
    html += '<div id="biotime-live-area"></div>';
    html += '<div id="bt-day" data-testid="bt-day" style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:20px;margin-bottom:24px"></div>';

    c.innerHTML = html;
    btDayInit();
  } catch(e) {
    c.innerHTML = '<p style="color:red">Error loading BioTime status: ' + e.message + '</p>';
  }
}

async function biotimeSyncNow(fromDate) {
  try {
    const btn = event.target;
    btn.textContent = 'Syncing...';
    btn.disabled = true;
    const resp = await fetch('/api/biotime/sync-now' + (fromDate ? '?from_date=' + encodeURIComponent(fromDate) : ''), { method: 'POST' });
    const data = await resp.json();
    if (!resp.ok || data.status === 'error') { alert('Sync error: ' + (data.detail || data.error || resp.status)); navigate('biotime-dashboard'); return; }
    if (data.status === 'skipped') { alert('Not synced: ' + (data.reason || 'skipped')); navigate('biotime-dashboard'); return; }
    const ch = data.days_changed || {};
    alert(`Sync complete!\nPunches read: ${data.fetched || 0} · new: ${data.new_punches || 0}\nDays created: ${ch.created || 0} · updated: ${ch.updated || 0}`);
    navigate('biotime-dashboard');
  } catch(e) {
    alert('Sync error: ' + e.message);
  }
}

// pt.504 — Punch IDs: the number on the machine per person (employee IDs stay as they are), like the HRMS does
const _BT_LBL = { name_differs: ['Name differs', '#FEF3C7', '#92400E'], missing: ['Not linked', '#FEE2E2', '#991B1B'], linked: ['Punch ID set', '#DCFCE7', '#166534'] };
function _btEsc(x) { return String(x == null ? '' : x).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

async function biotimeStaffCheck() {
  const host = document.getElementById('bt-staff-check');
  host.innerHTML = '<p style="color:#1d4ed8">Reading the staff list from BioTime…</p>';
  try {
    const r = await fetch('/api/biotime/staff-check');
    const d = await r.json();
    if (!r.ok) { host.innerHTML = `<p style="color:#B91C1C">${_btEsc(d.detail || 'BioTime did not answer')}</p>`; return; }
    window._btCheck = d;
    const bad = d.rows.filter(x => x.status !== 'ok');
    let h = `<div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px 20px;margin-bottom:24px"><h3 style="margin:0 0 4px">Punch IDs (number on the machine)</h3>
      <p data-testid="bt-staff-check-summary" style="font-size:12.5px;color:#6b7280;margin:0 0 10px">${d.total} people on the machines · <b style="color:#166534">${d.linked} Punch ID set</b> · <b style="color:#92400E">${d.name_differs} name differs</b> · <b style="color:#991B1B">${d.missing} not linked</b>. Employee IDs stay as they are — a Punch ID tells Nishka One whose punches these are, and past punches move straight away.</p>
      ${d.sure_suggestions ? `<button data-testid="bt-link-all" onclick="biotimeLinkAll()" style="background:#166534;color:#fff;border:0;padding:8px 16px;border-radius:8px;font-weight:700;cursor:pointer;margin-bottom:10px">Link all ${d.sure_suggestions} clear matches</button>` : ''}
      <div id="bt-link-msg" data-testid="bt-link-msg" style="font-size:12.5px;margin-bottom:8px"></div>`;
    if (!bad.length) h += '<p style="color:#166534;font-weight:700">✓ Every machine number lands on the right person.</p>';
    else {
      h += '<table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="background:#f9fafb"><th style="padding:6px 10px;text-align:left">Punch ID</th><th style="padding:6px 10px;text-align:left">Name on machine</th><th style="padding:6px 10px;text-align:left">Punches go to</th><th style="padding:6px 10px;text-align:left">Suggestion</th><th style="padding:6px 10px;text-align:left">Link to employee ID</th></tr></thead><tbody>';
      bad.forEach(x => {
        const [t, bg, fg] = _BT_LBL[x.status];
        const sg = x.suggestion;
        const sgTxt = sg ? `${_btEsc(sg.employee_id)} ${_btEsc(sg.name)}${sg.active ? '' : ' <i>(inactive)</i>'} <span style="font-size:10px;font-weight:800;color:${sg.sure ? '#166534' : '#92400E'}">${sg.sure ? 'CLEAR' : 'GUESS — check'}</span>` : '<span style="color:#9ca3af">—</span>';
        const no = _btEsc(x.machine_no);
        h += `<tr data-testid="bt-staff-row-${no}"><td style="padding:6px 10px;border-top:1px solid #f3f4f6;font-weight:700">${no}</td><td style="padding:6px 10px;border-top:1px solid #f3f4f6">${_btEsc(x.machine_name) || '—'}</td>
          <td style="padding:6px 10px;border-top:1px solid #f3f4f6">${x.employee_id ? _btEsc(x.employee_id) + ' ' + _btEsc(x.nishka_name || '') + (x.inactive ? ' (inactive)' : '') : '<i>nobody — waiting</i>'} <span style="background:${bg};color:${fg};font-weight:800;font-size:10px;border-radius:999px;padding:2px 8px">${t}</span></td>
          <td style="padding:6px 10px;border-top:1px solid #f3f4f6">${sgTxt}</td>
          <td style="padding:6px 10px;border-top:1px solid #f3f4f6;white-space:nowrap"><input id="bt-link-input-${no}" data-testid="bt-link-input-${no}" value="${x.status === 'linked' ? _btEsc(x.employee_id) : (sg ? _btEsc(sg.employee_id) : '')}" placeholder="e.g. 125" style="width:70px;padding:4px 6px;border:1px solid #e5e7eb;border-radius:6px">
            <button data-testid="bt-link-${no}" onclick="biotimeLinkOne('${no}')" style="background:#C04365;color:#fff;border:0;padding:5px 10px;border-radius:6px;font-weight:700;cursor:pointer">Link</button>
            ${x.status === 'linked' ? `<button data-testid="bt-unlink-${no}" onclick="biotimeUnlink('${no}','${_btEsc(x.employee_id)}')" style="background:#fff;color:#6b7280;border:1px solid #e5e7eb;padding:5px 8px;border-radius:6px;cursor:pointer">Unlink</button>` : ''}</td></tr>`;
      });
      h += '</tbody></table>';
    }
    host.innerHTML = h + '</div>' + _btUploadCard();
  } catch (e) { host.innerHTML = '<p style="color:#B91C1C">Error: ' + _btEsc(e.message) + '</p>'; }
}

async function _btSendLinks(links) {
  const msg = document.getElementById('bt-link-msg');
  if (msg) msg.textContent = 'Saving and moving past punches…';
  const r = await fetch('/api/biotime/punch-ids', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ links }) });
  const d = await r.json();
  if (!r.ok) { if (msg) msg.innerHTML = `<span style="color:#B91C1C">${_btEsc(d.detail || 'Could not save')}</span>`; return null; }
  return d;
}
async function _btAfterLink(d) {
  if (!d) return;
  const err = (d.errors || []).map(e => `${e.punch_id} → ${e.employee_id}: ${e.error}`).join('; ')
    + (d.linked || []).filter(x => x.taken_from).map(x => ` · Punch ID ${x.punch_id} was taken off ${x.taken_from}`).join('');
  await biotimeStaffCheck();
  const msg = document.getElementById('bt-link-msg');
  if (msg) msg.innerHTML = `<span style="color:#166534;font-weight:700">✓ ${d.linked.length} Punch ID(s) saved · ${d.moved.punches} past punches moved (${d.moved.days} days rebuilt)</span>${err ? ` <span style="color:#B91C1C">${_btEsc(err)}</span>` : ''}`;
}
async function biotimeLinkOne(no) {
  const eid = (document.getElementById('bt-link-input-' + no).value || '').trim();
  if (!eid) { alert('Type the employee ID first'); return; }
  await _btAfterLink(await _btSendLinks([{ employee_id: eid, punch_id: no }]));
}
async function biotimeUnlink(no, eid) {
  if (!confirm(`Remove Punch ID ${no} from ${eid}?`)) return;
  await _btAfterLink(await _btSendLinks([{ employee_id: eid, punch_id: '' }]));
}
async function biotimeLinkAll() {
  const rows = ((window._btCheck || {}).rows || []).filter(x => x.suggestion && x.suggestion.sure);
  if (!rows.length || !confirm(`Link ${rows.length} clear matches?\n\n` + rows.map(x => `${x.machine_no} ${x.machine_name} → ${x.suggestion.employee_id} ${x.suggestion.name}`).join('\n'))) return;
  await _btAfterLink(await _btSendLinks(rows.map(x => ({ employee_id: x.suggestion.employee_id, punch_id: x.machine_no }))));
}

function _btUploadCard() {
  return `<div data-testid="bt-pid-upload" style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px 20px;margin-bottom:24px"><h3 style="margin:0 0 4px">Upload Punch IDs from the HRMS</h3>
    <p style="font-size:12.5px;color:#6b7280;margin:0 0 10px">Excel or CSV with an <b>employee ID</b> column and a <b>punch / biometric ID</b> column. You see what will be linked before anything is saved.</p>
    <input type="file" id="bt-pid-file" data-testid="bt-pid-file" accept=".xlsx,.xls,.csv"> <button data-testid="bt-pid-preview" onclick="biotimePidPreview()" style="background:#1d4ed8;color:#fff;border:0;padding:7px 14px;border-radius:8px;font-weight:700;cursor:pointer">Preview</button>
    <div id="bt-pid-result" data-testid="bt-pid-result" style="margin-top:10px"></div></div>`;
}
async function biotimePidPreview(ec, pc) {
  const f = document.getElementById('bt-pid-file').files[0], out = document.getElementById('bt-pid-result');
  if (!f) { alert('Choose the HRMS file first'); return; }
  const fd = new FormData(); fd.append('file', f);
  if (ec != null) fd.append('employee_col', ec);
  if (pc != null) fd.append('punch_col', pc);
  out.innerHTML = 'Reading…';
  const r = await fetch('/api/biotime/punch-ids/preview', { method: 'POST', body: fd });
  const d = await r.json();
  if (!r.ok) { out.innerHTML = `<span style="color:#B91C1C">${_btEsc(d.detail || 'Could not read')}</span>`; return; }
  const opts = sel => d.columns.map((c, i) => `<option value="${i}" ${i === sel ? 'selected' : ''}>${_btEsc(c || 'column ' + (i + 1))}</option>`).join('');
  let h = `<div style="font-size:12.5px;margin-bottom:8px">Employee ID column <select id="bt-pid-ec" data-testid="bt-pid-ec" onchange="biotimePidPreview(+this.value, +document.getElementById('bt-pid-pc').value)">${opts(d.employee_col)}</select>
    · Punch ID column <select id="bt-pid-pc" data-testid="bt-pid-pc" onchange="biotimePidPreview(+document.getElementById('bt-pid-ec').value, +this.value)">${opts(d.punch_col)}</select></div>
    <div data-testid="bt-pid-summary" style="font-size:12.5px;margin-bottom:6px">${d.rows} rows · <b style="color:#166534">${d.ok} ready to link</b> · <b style="color:#991B1B">${d.unknown_employee} employee ID not in Nishka One</b></div>`;
  h += '<div style="max-height:260px;overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:12px"><tr style="background:#f9fafb"><th style="text-align:left;padding:4px 8px">Employee</th><th style="text-align:left;padding:4px 8px">Punch ID</th><th style="text-align:left;padding:4px 8px">Name on machine</th><th style="text-align:left;padding:4px 8px"></th></tr>' +
    d.links.slice(0, 300).map(x => `<tr><td style="padding:3px 8px;border-top:1px solid #f3f4f6">${_btEsc(x.employee_id)} ${_btEsc(x.nishka_name || '')}</td><td style="padding:3px 8px;border-top:1px solid #f3f4f6">${_btEsc(x.punch_id)}</td><td style="padding:3px 8px;border-top:1px solid #f3f4f6">${_btEsc(x.machine_name || '')}</td><td style="padding:3px 8px;border-top:1px solid #f3f4f6;color:${x.status === 'ok' ? '#166534' : '#B91C1C'}">${x.status === 'ok' ? '✓' : x.status === 'unknown_employee' ? 'not in Nishka One' : 'no punch ID'}</td></tr>`).join('') + '</table></div>';
  if (d.ok) h += `<button data-testid="bt-pid-import" onclick="biotimePidImport()" style="margin-top:10px;background:#166534;color:#fff;border:0;padding:8px 16px;border-radius:8px;font-weight:700;cursor:pointer">Link ${d.ok} Punch IDs</button>`;
  out.innerHTML = h;
}
async function biotimePidImport() {
  const f = document.getElementById('bt-pid-file').files[0], out = document.getElementById('bt-pid-result');
  const fd = new FormData(); fd.append('file', f);
  fd.append('employee_col', document.getElementById('bt-pid-ec').value); fd.append('punch_col', document.getElementById('bt-pid-pc').value);
  out.innerHTML = 'Linking and moving past punches…';
  const r = await fetch('/api/biotime/punch-ids/import', { method: 'POST', body: fd });
  const d = await r.json();
  if (!r.ok) { out.innerHTML = `<span style="color:#B91C1C">${_btEsc(d.detail || 'Import failed')}</span>`; return; }
  await biotimeStaffCheck();
  const res = document.getElementById('bt-pid-result');
  if (res) res.innerHTML = `<span data-testid="bt-pid-done" style="color:#166534;font-weight:700">✓ ${d.imported} Punch IDs linked · ${d.moved.punches} past punches moved (${d.moved.days} days rebuilt)</span>`;
}

async function biotimeFetchLive() {
  const area = document.getElementById('biotime-live-area');
  if (!area) return;
  area.innerHTML = '<p style="color:#1d4ed8">Fetching live transactions from BioTime...</p>';
  try {
    const resp = await fetch('/api/biotime/today-transactions');
    const data = await resp.json();
    let html = '<div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:16px;margin-bottom:16px">';
    html += `<h4 style="margin-bottom:8px;color:#1d4ed8">Live BioTime Transactions (${data.count} total)</h4>`;
    html += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    html += '<thead><tr><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Emp</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Name</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Time</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Type</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Terminal</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Branch</th><th style="padding:6px;text-align:left;border-bottom:1px solid #93c5fd">Verify</th></tr></thead>';
    html += '<tbody>';
    for (const t of data.transactions) {
      const bg = t.punch_state === 'Check In' ? '#f0fdf4' : '#fef2f2';
      html += `<tr style="background:${bg}"><td style="padding:4px 6px">${t.emp_code}</td><td style="padding:4px 6px">${t.name}</td><td style="padding:4px 6px">${t.punch_time}</td><td style="padding:4px 6px;font-weight:600">${t.punch_state}</td><td style="padding:4px 6px">${t.terminal}</td><td style="padding:4px 6px">${t.branch}</td><td style="padding:4px 6px">${t.verify_type}</td></tr>`;
    }
    html += '</tbody></table></div>';
    area.innerHTML = html;
  } catch(e) {
    area.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

async function editTerminalMapping(alias, currentBranch) {
  const newBranch = prompt(`Edit mapping for "${alias}"\nCurrent branch: ${currentBranch}\nEnter new branch name:`, currentBranch);
  if (!newBranch) return;
  try {
    await fetch('/api/biotime/terminal-mapping', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ terminal_alias: alias, branch_name: newBranch })
    });
    navigate('biotime-dashboard');
  } catch(e) {
    alert('Error: ' + e.message);
  }
}

async function addTerminalMapping() {
  const alias = prompt('Enter BioTime terminal alias (e.g., "New Branch"):');
  if (!alias) return;
  const branch = prompt('Enter Nishka branch name (e.g., "BARSHA"):');
  if (!branch) return;
  try {
    await fetch('/api/biotime/terminal-mapping', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ terminal_alias: alias, branch_name: branch })
    });
    navigate('biotime-dashboard');
  } catch(e) {
    alert('Error: ' + e.message);
  }
}

// ====== MOBILE CHECK-IN CONFIG ======

// pt.433 — Punch review tab: the day's mobile punches as a strip of selfie cards with flags; HR approves or queries in one tap
function mpShowTab(tab) { renderMobileCheckinConfig(document.getElementById('content'), tab); }

const _PR_FLAG = { late: ['⏰ late', '#FEE2E2', '#991B1B'], away_from_store: ['📍 away from store', '#FEF3C7', '#92400E'], store_pin_missing: ['📍 store pin missing', '#FEF3C7', '#92400E'], other_store: ['📍 other store', '#E0E7FF', '#3730A3'], pending_approval: ['⏳ other store · waiting for manager', '#FEF3C7', '#92400E'], other_store_approved: ['✓ other store · manager approved', '#DCFCE7', '#166534'], face_mismatch: ['🙍 face mismatch', '#FEE2E2', '#991B1B'], no_selfie: ['no selfie', '#F1F5F9', '#475569'] };

async function renderPunchReview(c, date, store) {
  const today = new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 10);
  date = date || window._prDate || today; store = store === undefined ? (window._prStore || '') : store;
  window._prDate = date; window._prStore = store;
  c.innerHTML = '<p>Loading punches…</p>';
  try {
    const r = await fetch(`/api/attendance/punch-review?employee_id=${encodeURIComponent(_mpEid())}&date=${date}${store ? `&branch=${encodeURIComponent(store)}` : ''}`);
    const d = await r.json();
    if (!r.ok) { c.innerHTML = `<p style="color:#B91C1C">${d.detail || 'Could not load'}</p>`; return; }
    const sm = d.summary || {};
    let html = `<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:14px">
      <input type="date" id="pr-date" data-testid="pr-date" value="${date}" max="${today}" onchange="renderPunchReview(document.getElementById('mobile-config-content'), this.value)" style="padding:7px 10px;border:1px solid #d1d5db;border-radius:8px">
      <select id="pr-store" data-testid="pr-store" onchange="renderPunchReview(document.getElementById('mobile-config-content'), undefined, this.value)" style="padding:7px 10px;border:1px solid #d1d5db;border-radius:8px"><option value="">All stores</option>${(d.stores || []).map(s => `<option ${s === store ? 'selected' : ''}>${s}</option>`).join('')}</select>
      <span data-testid="pr-summary" style="font-size:12.5px;color:#475569">${sm.punches || 0} mobile punch${sm.punches === 1 ? '' : 'es'} · <b style="color:#B45309">${sm.flagged || 0} flagged</b> · <b style="color:#991B1B">${sm.to_review || 0} to review</b> · ${sm.approved || 0} approved · ${sm.queried || 0} queried</span></div>`;
    if (!(d.rows || []).length) {
      html += `<div data-testid="pr-empty" style="background:#fff;border:1px dashed #d1d5db;border-radius:12px;padding:30px;text-align:center;color:#6b7280;font-size:13px">No mobile punches on ${date.split('-').reverse().join('/')}${store ? ` at ${store}` : ''}. Selfies and flags appear here as staff punch in.</div>`;
    } else {
      html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px">';
      for (const x of d.rows) {
        const rv = x.review, flagged = (x.flags || []).length > 0;
        html += `<div data-testid="pr-card-${x.attendance_id}" style="background:#fff;border:1px solid ${rv ? '#E5E7EB' : flagged ? '#FCA5A5' : '#BBF7D0'};border-radius:14px;overflow:hidden;display:flex;flex-direction:column">
          <div style="height:150px;background:#F1F5F9;display:flex;align-items:center;justify-content:center;overflow:hidden">${x.selfie_thumb ? `<img src="${x.selfie_thumb}" alt="selfie" style="width:100%;height:100%;object-fit:cover">` : '<span style="font-size:40px;color:#CBD5E1">👤</span>'}</div>
          <div style="padding:10px 12px;flex:1;display:flex;flex-direction:column;gap:6px">
            <div><div style="font-weight:700;font-size:13.5px">${x.name}</div><div style="font-size:11px;color:#6b7280">${x.designation || ''}</div></div>
            <div style="font-size:12px;color:#334155">${x.branch || '—'} · in <b>${x.check_in || '—'}</b>${x.check_out ? ` · out <b>${x.check_out}</b>` : ''}${x.shift_start ? ` · shift ${x.shift_start}` : ''}</div>
            <div style="display:flex;flex-wrap:wrap;gap:4px">${(x.flags || []).map(f => { const m = _PR_FLAG[f] || [f, '#F1F5F9', '#475569']; const extra = f === 'late' ? ` +${x.late_min} min` : f === 'away_from_store' && x.geo_distance_m ? ` ${Math.round(x.geo_distance_m)} m` : ''; return `<span style="background:${m[1]};color:${m[2]};border-radius:6px;padding:1px 7px;font-size:11px;font-weight:700">${m[0]}${extra}</span>`; }).join('') || '<span style="background:#DCFCE7;color:#166534;border-radius:6px;padding:1px 7px;font-size:11px;font-weight:700">✓ clean</span>'}</div>
            ${x.alerted && x.alerted.length ? `<div style="font-size:10.5px;color:#9ca3af">manager alerted: ${x.alerted.join(', ')}</div>` : ''}
            ${x.punch_approval ? `<div data-testid="pr-approval-${x.attendance_id}" style="font-size:10.5px;color:#6b7280">${x.punch_approval.status === 'pending' ? 'waiting for ' + (x.punch_approval.approver_name || x.punch_approval.approver_id) + ' (WhatsApp one-tap)' : (x.punch_approval.status === 'approved' ? 'approved' : 'rejected') + ' by ' + (x.punch_approval.decided_by_name || '') + (x.punch_approval.note ? ' — ' + x.punch_approval.note : '')}</div>` : ''}
            <div style="margin-top:auto">${rv ? `<div data-testid="pr-state-${x.attendance_id}" style="font-size:12px;color:${rv.status === 'approved' ? '#166534' : '#B45309'};font-weight:700">${rv.status === 'approved' ? '✓ Approved' : '? Queried'} by ${rv.by_name}${rv.note ? ` — ${rv.note}` : ''} <a href="#" data-testid="pr-clear-${x.attendance_id}" onclick="prAct('${x.attendance_id}','clear');return false" style="color:#6b7280;font-weight:400;margin-left:6px">undo</a></div>`
              : `<div style="display:flex;gap:6px"><button data-testid="pr-approve-${x.attendance_id}" onclick="prAct('${x.attendance_id}','approve')" style="flex:1;background:#DCFCE7;color:#166534;border:0;padding:7px;border-radius:8px;font-weight:700;cursor:pointer;font-size:12px">✓ Approve</button><button data-testid="pr-query-${x.attendance_id}" onclick="prAct('${x.attendance_id}','query')" style="flex:1;background:#FEF3C7;color:#92400E;border:0;padding:7px;border-radius:8px;font-weight:700;cursor:pointer;font-size:12px">? Query</button></div>`}</div>
          </div></div>`;
      }
      html += '</div>';
    }
    c.innerHTML = html;
  } catch (e) { c.innerHTML = `<p style="color:#B91C1C">Error: ${e.message}</p>`; }
}

async function prAct(id, action) {
  let note = '';
  if (action === 'query') { note = prompt('What should the staff member explain? (sent to them on WhatsApp + bell)', ''); if (note === null) return; }
  try {
    const r = await fetch(`/api/attendance/punch-review/${encodeURIComponent(id)}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _mpEid(), action, note }) });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Failed'); return; }
    renderPunchReview(document.getElementById('mobile-config-content'));
  } catch (e) { alert('Error: ' + e.message); }
}

// pt.432 — rules card: all-staff switch · scope · location rule · missing-pin rule · selfie · reminders · announcement · readiness
function _mpEid() { return (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || ''; }

function _mpRadio(name, value, current, label, hint) {
  const id = `mp-${name}-${value}`;
  return `<label for="${id}" style="display:flex;gap:8px;align-items:flex-start;padding:6px 8px;border-radius:8px;cursor:pointer;background:${current === value ? '#eef2ff' : 'transparent'}">
    <input type="radio" id="${id}" name="mp-${name}" value="${value}" ${current === value ? 'checked' : ''} data-testid="${id}" style="margin-top:3px">
    <span><span style="font-weight:600;font-size:13px">${label}</span><br><span style="font-size:12px;color:#6b7280">${hint}</span></span></label>`;
}

function renderMobileRulesCard(d) {
  const s = d.settings || {}, r = d.readiness || {}, ro = !d.can_edit;
  const without = (r.stores_without_pin || []);
  const on = !!s.all_staff;
  let html = `<div id="mp-rules" data-testid="mp-rules" style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-bottom:20px">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
      <div><div style="font-weight:700;font-size:16px">Mobile punch-in for all staff</div>
        <div style="font-size:12px;color:#6b7280">${on ? `ON since ${(s.enabled_at || '').slice(0, 10)} · ${r.staff_enabled} of ${r.staff_total} staff can punch from the phone${r.staff_blocked ? ` · ${r.staff_blocked} blocked` : ''}` : `OFF — only the ${r.staff_enabled} people switched on below can punch from the phone`}</div></div>
      <button data-testid="mp-all-staff" ${ro ? 'disabled' : ''} onclick="mpToggleAll(${on ? 'false' : 'true'})" style="background:${on ? '#dcfce7' : '#111827'};color:${on ? '#166534' : '#fff'};border:0;padding:10px 18px;border-radius:999px;font-weight:700;cursor:pointer">${on ? '✓ ON for everyone' : 'Switch ON for all staff'}</button>
    </div>`;
  html += `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:16px">
    <div><div style="font-size:11px;text-transform:uppercase;font-weight:700;color:#6b7280;margin-bottom:4px">Who</div>
      ${_mpRadio('scope', 'all', s.scope, 'All active staff', 'Head Office included')}
      ${_mpRadio('scope', 'stores', s.scope, 'Store staff only', 'Head Office keeps the BioTime machine')}</div>
    <div><div style="font-size:11px;text-transform:uppercase;font-weight:700;color:#6b7280;margin-bottom:4px">Where</div>
      ${_mpRadio('geo_mode', 'strict', s.geo_mode, 'Inside the store circle only', 'punches outside the GPS circle are refused')}
      ${_mpRadio('geo_mode', 'flag', s.geo_mode, 'Anywhere, flagged', 'accepted, marked "away from the store" for the manager')}</div>
    <div><div style="font-size:11px;text-transform:uppercase;font-weight:700;color:#6b7280;margin-bottom:4px">Store without a GPS pin</div>
      ${_mpRadio('missing_pin', 'allow_flag', s.missing_pin, 'Allow, flagged "store pin missing"', 'nobody is locked out on day one')}
      ${_mpRadio('missing_pin', 'block', s.missing_pin, 'Block until the pin is set', 'they keep using the machine')}</div>
    <div><div style="font-size:11px;text-transform:uppercase;font-weight:700;color:#6b7280;margin-bottom:4px">Selfie</div>
      ${_mpRadio('selfie_mode', 'registered_only', s.selfie_mode, 'Only for staff who registered a face', 'GPS-only punch for the rest')}
      ${_mpRadio('selfie_mode', 'required', s.selfie_mode, 'Required from everyone', 'face must be registered + approved first')}
      ${_mpRadio('selfie_mode', 'none', s.selfie_mode, 'No selfie, GPS only', '')}</div>
  </div>`;
  html += `<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:center">
    <label style="font-size:13px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="mp-rin" data-testid="mp-reminder-in" ${s.reminder_in_enabled ? 'checked' : ''} ${ro ? 'disabled' : ''}> Remind if not punched in <input type="number" id="mp-rin-min" data-testid="mp-reminder-in-min" value="${s.reminder_in_minutes}" min="0" max="180" ${ro ? 'disabled' : ''} style="width:56px;padding:3px 6px;border:1px solid #d1d5db;border-radius:6px"> min after shift start <span style="color:#64748B;font-size:11.5px">(0 = exactly at shift start · only staff on duty who have not punched in)</span></label>
    <label style="font-size:13px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="mp-rout" data-testid="mp-reminder-out" ${s.reminder_out_enabled ? 'checked' : ''} ${ro ? 'disabled' : ''}> Check-out reminder <input type="number" id="mp-rout-min" data-testid="mp-reminder-out-min" value="${s.reminder_out_minutes}" min="0" max="180" ${ro ? 'disabled' : ''} style="width:56px;padding:3px 6px;border:1px solid #d1d5db;border-radius:6px"> min after shift end</label>
  </div>
  <div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:10px;align-items:center">
    <span style="font-size:11px;text-transform:uppercase;font-weight:700;color:#6b7280">Store manager alerts (WhatsApp + bell, instantly)</span>
    <label style="font-size:13px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="mp-alert-late" data-testid="mp-alert-late" ${s.alert_late !== false ? 'checked' : ''} ${ro ? 'disabled' : ''}> Late punch (vs the rostered shift)</label>
    <label style="font-size:13px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="mp-alert-geo" data-testid="mp-alert-geo" ${s.alert_geo !== false ? 'checked' : ''} ${ro ? 'disabled' : ''}> Away from the store / pin missing / other store</label>
    ${ro ? '' : '<button data-testid="mp-save" onclick="mpSaveRules()" style="background:#2563eb;color:#fff;border:0;padding:8px 16px;border-radius:8px;font-weight:600;cursor:pointer">Save rules</button>'}
    <span id="mp-save-msg" data-testid="mp-save-msg" style="font-size:12px;color:#166534"></span>
  </div>`;
  html += `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:16px">
    <div data-testid="mp-readiness" style="background:${without.length ? '#fffbeb' : '#f0fdf4'};border:1px solid ${without.length ? '#fde68a' : '#bbf7d0'};border-radius:10px;padding:12px">
      <div style="font-weight:700;font-size:13px">Store GPS pins · ${r.stores_pinned}/${r.stores_total} set</div>
      ${without.length ? `<div style="font-size:12px;color:#92400e;margin-top:4px">No pin yet: ${without.map(w => `<b>${w.store}</b> (${w.staff} staff)`).join(', ')} — <a href="#" onclick="navigate('branch-locations');return false" style="color:#1d4ed8">set them in Branch Locations</a></div>` : '<div style="font-size:12px;color:#166534;margin-top:4px">Every store has a pin.</div>'}
      <div style="font-size:12px;color:#6b7280;margin-top:4px">${r.face_registered} approved face registrations</div>
    </div>
    <div data-testid="mp-announce-card" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px">
      <div style="font-weight:700;font-size:13px">Tell the staff</div>
      <div style="font-size:12px;color:#475569;margin-top:4px">${s.announced_at ? `Announcement sent ${s.announced_at.slice(0, 16).replace('T', ' ')} UTC to ${s.announced_count} phones.` : 'One WhatsApp + bell message to everyone who can now punch from the phone.'}</div>
      ${ro || !on ? '' : `<div style="display:flex;gap:8px;margin-top:8px"><button data-testid="mp-announce-preview" onclick="mpAnnounce(true)" style="background:#fff;border:1px solid #cbd5e1;padding:6px 12px;border-radius:8px;cursor:pointer;font-size:12px">Preview</button><button data-testid="mp-announce-send" onclick="mpAnnounce(false)" style="background:#059669;color:#fff;border:0;padding:6px 12px;border-radius:8px;cursor:pointer;font-size:12px;font-weight:600">Send WhatsApp to all</button></div>`}
      <div id="mp-announce-msg" data-testid="mp-announce-msg" style="font-size:12px;color:#334155;margin-top:6px;white-space:pre-wrap"></div>
    </div>
  </div></div>`;
  return html;
}

async function mpToggleAll(onNow) {
  if (onNow && !confirm('Switch mobile punch-in ON for every active staff member? (HR can still block individuals below.)')) return;
  if (!onNow && !confirm('Switch OFF for everyone? Only the people with a per-person ENABLED switch will be able to punch from the phone.')) return;
  await _mpPut({ all_staff: onNow });
}

async function mpSaveRules() {
  const pick = (n) => { const el = document.querySelector(`input[name="mp-${n}"]:checked`); return el ? el.value : undefined; };
  await _mpPut({ scope: pick('scope'), geo_mode: pick('geo_mode'), missing_pin: pick('missing_pin'), selfie_mode: pick('selfie_mode'),
    reminder_in_enabled: document.getElementById('mp-rin').checked, reminder_in_minutes: parseInt(document.getElementById('mp-rin-min').value || '10', 10),
    reminder_out_enabled: document.getElementById('mp-rout').checked, reminder_out_minutes: parseInt(document.getElementById('mp-rout-min').value || '15', 10),
    alert_late: document.getElementById('mp-alert-late').checked, alert_geo: document.getElementById('mp-alert-geo').checked });
}

async function _mpPut(body) {
  try {
    const resp = await fetch('/api/attendance/mobile-settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _mpEid(), ...body }) });
    const data = await resp.json();
    if (!resp.ok) { alert(data.detail || 'Could not save'); return; }
    navigate('mobile-checkin-config');
  } catch (e) { alert('Error: ' + e.message); }
}

async function mpAnnounce(dryRun) {
  if (!dryRun && !confirm('Send the WhatsApp announcement to every staff member who can now punch from the phone?')) return;
  const box = document.getElementById('mp-announce-msg');
  box.textContent = dryRun ? 'Checking…' : 'Sending…';
  try {
    const resp = await fetch('/api/attendance/mobile-settings/announce', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _mpEid(), dry_run: dryRun }) });
    const d = await resp.json();
    if (!resp.ok) { box.textContent = d.detail || 'Failed'; return; }
    box.textContent = dryRun ? `Would reach ${d.recipients} staff (${d.recipients - d.no_phone} with a WhatsApp number).\n\n"${d.text}"` : `Sent to ${d.whatsapp_sent} phones (${d.no_phone} without a number got the bell only).`;
    if (!dryRun) setTimeout(() => navigate('mobile-checkin-config'), 2500);
  } catch (e) { box.textContent = 'Error: ' + e.message; }
}

async function renderMobileCheckinConfig(container, tab) {
  tab = tab || window._mpTab || 'rules';
  window._mpTab = tab;
  const tabBtn = (k, label, tid) => `<button data-testid="${tid}" onclick="mpShowTab('${k}')" style="background:${tab === k ? '#111827' : '#fff'};color:${tab === k ? '#fff' : '#374151'};border:1px solid #d1d5db;padding:7px 16px;border-radius:999px;cursor:pointer;font-weight:600;font-size:13px">${label}</button>`;
  container.innerHTML = `<div style="padding:24px"><h2 style="margin-bottom:4px">Mobile Check-in Configuration</h2><p style="color:#666;margin-bottom:14px">Who may punch in from the phone (GPS + optional face), where, the reminders — and the daily punch review.</p>
    <div style="display:flex;gap:8px;margin-bottom:18px">${tabBtn('rules', 'Rules & people', 'mp-tab-rules')}${tabBtn('review', 'Punch review', 'mp-tab-review')}</div>
    <div id="mobile-config-content"><p>Loading...</p></div></div>`;
  const c = document.getElementById('mobile-config-content');
  if (tab === 'review') { await renderPunchReview(c); return; }
  try {
    const [resp, rulesResp] = await Promise.all([fetch('/api/biotime/mobile-checkin-list'), fetch(`/api/attendance/mobile-settings?employee_id=${encodeURIComponent(_mpEid())}`)]);
    const data = await resp.json();
    const rules = rulesResp.ok ? await rulesResp.json() : null;
    const employees = data.employees || [];
    const allStaff = !!data.all_staff;

    const enabled = employees.filter(e => e.allow_mobile);
    const disabled = employees.filter(e => !e.allow_mobile);

    let html = rules ? renderMobileRulesCard(rules) : '';

    // Summary
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:24px">';
    html += `<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:12px;padding:16px;text-align:center">
      <div style="font-size:32px;font-weight:700;color:#166534" data-testid="mp-count-enabled">${enabled.length}</div>
      <div style="font-size:13px;color:#15803d">Mobile Check-in Enabled</div>
    </div>`;
    html += `<div style="background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:16px;text-align:center">
      <div style="font-size:32px;font-weight:700;color:#991b1b" data-testid="mp-count-disabled">${disabled.length}</div>
      <div style="font-size:13px;color:#dc2626">${allStaff ? 'Blocked / machine only' : 'BioTime Machine Only'}</div>
    </div>`;
    html += '</div>';

    // Search
    html += '<div style="margin-bottom:16px"><input id="mobile-search" type="text" placeholder="Search by ID or name..." oninput="filterMobileList()" style="padding:8px 16px;border:1px solid #d1d5db;border-radius:8px;width:300px;font-size:14px"></div>';

    // Employee Table
    html += '<div style="background:#fff;border:1px solid #e5e7eb;border-radius:12px;overflow:hidden">';
    html += '<table style="width:100%;border-collapse:collapse" id="mobile-checkin-table">';
    html += '<thead><tr style="background:#f9fafb"><th style="padding:10px 16px;text-align:left;border-bottom:2px solid #e5e7eb">ID</th><th style="padding:10px 16px;text-align:left;border-bottom:2px solid #e5e7eb">Name</th><th style="padding:10px 16px;text-align:left;border-bottom:2px solid #e5e7eb">Role</th><th style="padding:10px 16px;text-align:left;border-bottom:2px solid #e5e7eb">Branch</th><th style="padding:10px 16px;text-align:left;border-bottom:2px solid #e5e7eb">Punch-in places</th><th style="padding:10px 16px;text-align:center;border-bottom:2px solid #e5e7eb">Mobile Check-in</th></tr></thead>';
    html += '<tbody>';
    for (const emp of employees) {
      const isOn = emp.allow_mobile;
      const toggleColor = isOn ? '#059669' : '#d1d5db';
      const toggleBg = isOn ? '#d1fae5' : '#f3f4f6';
      const offLabel = allStaff ? 'BLOCKED' : 'DISABLED';
      html += `<tr class="mobile-row" data-search="${(emp.employee_id + ' ' + emp.name).toLowerCase()}" data-testid="mp-row-${emp.employee_id}">
        <td style="padding:8px 16px;border-bottom:1px solid #f3f4f6;font-weight:600">${emp.employee_id}</td>
        <td style="padding:8px 16px;border-bottom:1px solid #f3f4f6">${emp.name}</td>
        <td style="padding:8px 16px;border-bottom:1px solid #f3f4f6;text-transform:capitalize">${emp.role || '--'}</td>
        <td style="padding:8px 16px;border-bottom:1px solid #f3f4f6">${emp.branch || '--'}</td>
        <td data-testid="mp-places-cell-${emp.employee_id}" style="padding:8px 16px;border-bottom:1px solid #f3f4f6;font-size:12px">${(emp.punch_places || []).join(' · ') || '--'}${(emp.punch_stores || []).length ? ' <span style="color:#6366F1;font-size:10px;font-weight:700">ticked by HR</span>' : ''}
          ${rules && rules.can_edit ? `<a href="#" data-testid="mp-places-${emp.employee_id}" onclick="mpPlacesOpen('${emp.employee_id}');return false" style="color:#C04365;font-weight:700;margin-left:6px">change</a>` : ''}</td>
        <td style="padding:8px 16px;border-bottom:1px solid #f3f4f6;text-align:center">
          <button data-testid="mp-toggle-${emp.employee_id}" onclick="toggleMobileCheckin('${emp.employee_id}', ${!isOn})" style="background:${toggleBg};color:${toggleColor};border:2px solid ${toggleColor};padding:4px 16px;border-radius:20px;cursor:pointer;font-weight:600;font-size:12px;min-width:80px">${isOn ? 'ENABLED' : offLabel}</button>
        </td>
      </tr>`;
    }
    html += '</tbody></table></div><div id="mp-places-host"></div>';
    window._mpPlaces = { employees, stores: data.stores || [] };

    c.innerHTML = html;
  } catch(e) {
    c.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

// pt.502 — HR ticks the stores a person may punch in at; anywhere else is accepted but waits for their manager's one-tap OK
function mpPlacesOpen(eid) {
  const d = window._mpPlaces || {}, emp = (d.employees || []).find(e => e.employee_id === eid);
  if (!emp) return;
  const home = String(emp.branch || '').toUpperCase(), ticked = new Set(emp.punch_stores || []);
  const boxes = (d.stores || []).map(s => `<label style="display:flex;gap:6px;align-items:center;font-size:13px;padding:3px 0"><input type="checkbox" class="mp-place-box" value="${s}" data-testid="mp-place-${s.replace(/[^A-Za-z0-9]/g, '')}" ${ticked.has(s) || s === home ? 'checked' : ''} ${s === home ? 'disabled' : ''}> ${s}${s === home ? ' <span style="color:#6b7280;font-size:11px">(own store, always)</span>' : ''}</label>`).join('');
  document.getElementById('mp-places-host').innerHTML = `<div onclick="if(event.target===this)mpPlacesClose()" style="position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:9999;display:flex;align-items:center;justify-content:center">
    <div data-testid="mp-places-modal" style="background:#fff;border-radius:12px;width:420px;max-width:92vw;max-height:85vh;overflow:auto;padding:20px">
      <h3 style="margin:0 0 4px;font-size:17px">Punch-in places · ${emp.name}</h3>
      <p style="font-size:12px;color:#6b7280;margin:0 0 10px">Tick every store ${String(emp.name || '').split(' ')[0]} may punch in at. A punch at any other store is still accepted, but waits for their manager to approve it on WhatsApp. Nothing ticked = own store + assigned stores.</p>
      <div style="columns:2;margin-bottom:12px">${boxes}</div>
      <div style="display:flex;gap:8px;justify-content:flex-end"><button data-testid="mp-places-cancel" onclick="mpPlacesClose()" style="padding:8px 16px;border:1px solid #e5e7eb;background:#fff;border-radius:8px;cursor:pointer">Cancel</button>
      <button data-testid="mp-places-save" onclick="mpPlacesSave('${eid}')" style="padding:8px 18px;background:#C04365;color:#fff;border:0;border-radius:8px;font-weight:700;cursor:pointer">Save</button></div>
      <div id="mp-places-msg" data-testid="mp-places-msg" style="font-size:12px;margin-top:8px"></div></div></div>`;
}
function mpPlacesClose() { const h = document.getElementById('mp-places-host'); if (h) h.innerHTML = ''; }
async function mpPlacesSave(eid) {
  const stores = [...document.querySelectorAll('.mp-place-box:checked:not(:disabled)')].map(b => b.value);
  const msg = document.getElementById('mp-places-msg');
  msg.textContent = 'Saving…';
  try {
    const r = await fetch('/api/attendance/mobile-settings/punch-places', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: _mpEid(), target_employee_id: eid, stores }) });
    const d = await r.json();
    if (!r.ok) { msg.innerHTML = `<span style="color:#B91C1C">${d.detail || 'Could not save'}</span>`; return; }
    mpPlacesClose(); navigate('mobile-checkin-config');
  } catch (e) { msg.textContent = 'Error: ' + e.message; }
}

function filterMobileList() {
  const q = document.getElementById('mobile-search').value.toLowerCase().trim();
  document.querySelectorAll('.mobile-row').forEach(row => {
    row.style.display = row.dataset.search.includes(q) ? '' : 'none';
  });
}

async function toggleMobileCheckin(employeeId, allowMobile) {
  try {
    const resp = await fetch('/api/biotime/mobile-checkin-toggle', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ employee_id: employeeId, allow_mobile: allowMobile })
    });
    const data = await resp.json();
    if (resp.ok) {
      navigate('mobile-checkin-config');
    } else {
      alert(data.detail || 'Error toggling');
    }
  } catch(e) {
    alert('Error: ' + e.message);
  }
}

// ───────── pt.523 — BioTime day view: name + Punch ID, date / search / branch / sort, Excel, who hasn't punched in ─────────
window._btDay = window._btDay || { date: '', q: '', branch: '', sort: 'in', dir: 1, data: null };

function btDayInit() {
  const box = document.getElementById('bt-day');
  if (!box) return;
  const st = window._btDay;
  const inp = 'padding:7px 10px;border:1px solid #d1d5db;border-radius:8px;font-size:13px';
  box.innerHTML = `<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px">
      <h3 style="margin:0 12px 0 0" data-testid="bt-day-title">Synced attendance</h3>
      <input type="date" id="bt-day-date" data-testid="bt-day-date" value="${_btEsc(st.date)}" style="${inp}" onchange="btLoadDay(this.value)">
      <button data-testid="bt-day-today" onclick="btLoadDay('')" style="${inp};background:#f9fafb;cursor:pointer">Today</button>
      <input id="bt-day-search" data-testid="bt-day-search" placeholder="Search name, employee ID or Punch ID" value="${_btEsc(st.q)}" style="${inp};min-width:260px" oninput="window._btDay.q=this.value;btRenderDay()">
      <select id="bt-day-branch" data-testid="bt-day-branch" style="${inp}" onchange="window._btDay.branch=this.value;btRenderDay()"><option value="">All branches</option></select>
      <button data-testid="bt-day-export" onclick="btDayExport()" style="${inp};background:#166534;color:#fff;border-color:#166534;cursor:pointer">Download to Excel</button>
    </div><div id="bt-day-body"><p style="color:#666">Loading…</p></div>`;
  btLoadDay(st.date);
}

async function btLoadDay(date) {
  const st = window._btDay;
  if (date !== undefined) st.date = date;
  const body = document.getElementById('bt-day-body');
  if (!body) return;
  body.innerHTML = '<p style="color:#666">Loading…</p>';
  try {
    const r = await fetch('/api/biotime/day' + (st.date ? '?date=' + encodeURIComponent(st.date) : ''));
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    st.data = d; st.date = d.date;
    const di = document.getElementById('bt-day-date'); if (di) di.value = d.date;
    const sel = document.getElementById('bt-day-branch');
    if (sel) sel.innerHTML = '<option value="">All branches</option>' + (d.branches || []).map(b => `<option ${b === st.branch ? 'selected' : ''}>${_btEsc(b)}</option>`).join('');
    btRenderDay();
  } catch (e) { body.innerHTML = '<p style="color:#b91c1c" data-testid="bt-day-error">Could not load the day: ' + _btEsc(e.message) + '</p>'; }
}

const _BT_COLS = [['id', 'Emp ID'], ['name', 'Name'], ['punch', 'Punch ID'], ['in', 'Check In'], ['out', 'Check Out'], ['hours', 'Hours'], ['branch', 'Branch'], ['terminal', 'Terminal'], ['punches', 'Machine punches'], ['source', 'Source']];
function _btVal(r, k) {
  return { id: r.employee_id, name: (r.name || '').toLowerCase(), punch: r.punch_id || r.employee_id, in: r.in_sort || '~', out: r.out_sort || '~', hours: r.hours == null ? -1 : r.hours,
           branch: r.branch || r.home_branch || '', terminal: r.terminal || '', punches: r.punches || '', source: r.source || '' }[k];
}
function _btMatch(r) {
  const st = window._btDay, q = (st.q || '').trim().toLowerCase();
  if (st.branch && r.branch !== st.branch && r.home_branch !== st.branch) return false;
  return !q || [r.employee_id, r.name, r.punch_id].some(v => String(v || '').toLowerCase().includes(q));
}
function btDayRows() {
  const st = window._btDay, d = st.data || { records: [], not_punched: [] };
  const rows = d.records.filter(_btMatch).sort((a, b) => { const x = _btVal(a, st.sort), y = _btVal(b, st.sort); return (x > y ? 1 : x < y ? -1 : 0) * st.dir; });
  const missing = d.not_punched.filter(_btMatch).sort((a, b) => (a.branch + a.name).localeCompare(b.branch + b.name));
  return { rows, missing };
}
function btDaySort(k) { const st = window._btDay; st.dir = st.sort === k ? -st.dir : 1; st.sort = k; btRenderDay(); }
function _btPid(r) {
  return r.punch_id && r.punch_id !== r.employee_id ? `<b title="Machine number linked to this employee">${_btEsc(r.punch_id)}</b>` : `<span style="color:#9ca3af" title="No Punch ID set — the machine number is the employee ID">= ID</span>`;
}
function btRenderDay() {
  const body = document.getElementById('bt-day-body');
  const st = window._btDay, d = st.data;
  if (!body || !d) return;
  const { rows, missing } = btDayRows();
  const td = 'padding:6px 10px;border-bottom:1px solid #f3f4f6';
  const th = 'padding:8px 10px;text-align:left;border-bottom:2px solid #e5e7eb;cursor:pointer;white-space:nowrap;user-select:none';
  const away = Object.entries(d.away || {}).map(([k, n]) => `${n} ${k}`).join(' · ');
  let h = `<div style="display:flex;gap:16px;flex-wrap:wrap;font-size:13px;margin-bottom:10px" data-testid="bt-day-summary"><span><b>${rows.length}</b> punched${rows.length !== d.records.length ? ` (of ${d.records.length})` : ''}</span><span style="color:#b91c1c"><b>${missing.length}</b> not punched in</span>${away ? `<span style="color:#6b7280">Away: ${_btEsc(away)}</span>` : ''}</div>`;
  if (rows.length) {
    h += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="bt-day-table"><thead><tr style="background:#f9fafb">';
    for (const [k, label] of _BT_COLS) h += `<th style="${th}" onclick="btDaySort('${k}')" data-testid="bt-day-sort-${k}">${label}${st.sort === k ? (st.dir > 0 ? ' ▲' : ' ▼') : ''}</th>`;
    h += '</tr></thead><tbody>';
    for (const r of rows) {
      h += `<tr data-testid="bt-day-row-${_btEsc(r.employee_id)}"><td style="${td};font-weight:600">${_btEsc(r.employee_id)}</td><td style="${td}">${_btEsc(r.name)}</td><td style="${td}">${_btPid(r)}</td>
        <td style="${td}">${r.check_in || '--'}</td><td style="${td}">${r.check_out || '--'}</td><td style="${td}">${r.hours != null ? r.hours + 'h' : '--'}</td>
        <td style="${td}">${_btEsc(r.branch || '--')}${r.home_branch && r.branch && r.home_branch !== r.branch ? `<div style="font-size:11px;color:#9ca3af">home ${_btEsc(r.home_branch)}</div>` : ''}</td>
        <td style="${td};font-size:11px;color:#666">${_btEsc(r.terminal || '--')}</td><td style="${td};font-size:11px;color:#666">${_btEsc(r.punches || '--')}</td><td style="${td};font-size:11px;color:#666">${_btEsc(r.source)}</td></tr>`;
    }
    h += '</tbody></table></div>';
  } else {
    h += `<p style="color:#666;text-align:center;padding:20px" data-testid="bt-day-empty">No punches ${st.q || st.branch ? 'match the search / branch' : 'synced for this day yet'}.</p>`;
  }
  h += `<h4 style="margin:22px 0 8px;color:#991B1B" data-testid="bt-day-missing-title">Hasn't punched in (${missing.length})</h4>`;
  if (missing.length) {
    h += '<p style="font-size:12px;color:#6b7280;margin:0 0 8px">Expected at work that day (not on week off, leave or a holiday) but no machine or app punch.</p>';
    h += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="bt-day-missing"><thead><tr style="background:#FEF2F2"><th style="' + th + '">Emp ID</th><th style="' + th + '">Name</th><th style="' + th + '">Punch ID</th><th style="' + th + '">Branch</th><th style="' + th + '">Designation</th></tr></thead><tbody>';
    for (const r of missing) h += `<tr data-testid="bt-day-missing-${_btEsc(r.employee_id)}"><td style="${td};font-weight:600">${_btEsc(r.employee_id)}</td><td style="${td}">${_btEsc(r.name)}</td><td style="${td}">${_btPid(r)}</td><td style="${td}">${_btEsc(r.branch)}</td><td style="${td};color:#6b7280">${_btEsc(r.designation)}</td></tr>`;
    h += '</tbody></table></div>';
  } else {
    h += '<p style="color:#166534;font-size:13px">Everyone expected that day has punched.</p>';
  }
  body.innerHTML = h;
}
function btDayExport() {
  const st = window._btDay;
  if (!st.data) return;
  const { rows, missing } = btDayRows();
  const q = (v) => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"';
  const lines = [['Date', st.data.date].map(q).join(','), ['Branch', st.branch || 'All branches'].map(q).join(','), '',
    ['Emp ID', 'Name', 'Punch ID', 'Check In', 'Check Out', 'Hours', 'Branch', 'Home branch', 'Terminal', 'Machine punches', 'Source'].map(q).join(',')];
  for (const r of rows) lines.push([r.employee_id, r.name, r.punch_id || r.employee_id, r.check_in, r.check_out, r.hours, r.branch, r.home_branch, r.terminal, r.punches, r.source].map(q).join(','));
  lines.push('', q("Hasn't punched in"), ['Emp ID', 'Name', 'Punch ID', 'Branch', 'Designation'].map(q).join(','));
  for (const r of missing) lines.push([r.employee_id, r.name, r.punch_id || r.employee_id, r.branch, r.designation].map(q).join(','));
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `attendance-${st.data.date}${st.branch ? '-' + st.branch.replace(/\s+/g, '-').toLowerCase() : ''}.csv`;
  document.body.appendChild(a); a.click(); a.remove();
}
