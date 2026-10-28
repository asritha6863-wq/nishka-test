// ==================== BRANCHES ADMIN ====================
// v213.69 — Lightweight portal CRUD for branches. Lists every branch
// with Manager + Director assignments and lets SuperAdmins add/edit/
// delete. Saving Manager or Director also cascades to all staff in
// that branch (server-side, see PUT /api/branches/{id}?cascade=true).

let _brAllUsers = null;

async function renderBranchesAdmin(c) {
  c.innerHTML = `
    <div style="max-width:1100px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px">
        <div>
          <h2 style="margin:0;color:#1E1B2E;font-size:22px;font-weight:700">Branches</h2>
          <p style="color:#6B7280;font-size:13px;margin:4px 0 0">
            Add, edit and assign Manager + Director per branch. Manager / Director changes
            auto-cascade to every active staff member of the branch.
          </p>
        </div>
        <button id="br-add-btn" data-testid="br-add-btn" onclick="_brOpenEdit(null)"
          style="padding:10px 18px;background:#C04365;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:13px">
          <i class="fas fa-plus" style="margin-right:6px"></i>Add Branch
        </button>
      </div>
      <div id="br-list" style="display:flex;flex-direction:column;gap:10px"></div>
    </div>
    <div id="br-modal-host"></div>
  `;
  await _brRefresh();
}

async function _brLoadUsersOnce() {
  if (_brAllUsers) return _brAllUsers;
  const r = await fetch(API + '/users?limit=1000');
  const data = await r.json();
  _brAllUsers = data.users || data || [];
  return _brAllUsers;
}

function _brFindUser(eid) {
  if (!eid || !_brAllUsers) return null;
  return _brAllUsers.find(u => u.employee_id === eid);
}

async function _brRefresh() {
  const host = document.getElementById('br-list');
  if (!host) return;
  host.innerHTML = '<div style="padding:14px;color:#6B7280">Loading branches…</div>';
  await _brLoadUsersOnce();
  const r = await fetch(API + '/branches?include_inactive=true');
  const branches = await r.json();
  let _unassigned = {};
  try { const ur = await fetch(API + '/branches/unassigned-counts'); if (ur.ok) _unassigned = await ur.json(); } catch (e) { /* badge is best-effort */ }
  const _brCanon = s => String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, '');

  let h = '';
  branches.forEach(b => {
    const mgr = _brFindUser(b.manager_id);
    const dir = _brFindUser(b.director_id);
    const un = _unassigned[_brCanon(b.branch_id)] || 0;
    const _dirName = dir ? dir.name : '';
    const unBadge = un > 0
      ? `<button onclick='_brOneTapAssign(${JSON.stringify(b.branch_id)}, ${JSON.stringify(b.director_id || "")}, ${un}, ${JSON.stringify((_dirName || b.branch_id).replace(/['"]/g, ""))})' data-testid="br-unassigned-${b.branch_id}" title="${un} active staff in this branch have no director assigned — tap to auto-assign them all to ${(_dirName || 'the store director').replace(/"/g, '')}." style="display:inline-flex;align-items:center;gap:4px;background:#FEF3C7;border:1px solid #FBBF24;color:#92400E;font-size:10px;font-weight:800;border-radius:999px;padding:3px 9px;margin-left:8px;cursor:pointer"><i class="fas fa-user-plus"></i>${un} unassigned · tap to fix</button>`
      : '';
    h += `
      <div class="card" data-testid="br-row-${b.branch_id}" style="padding:14px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF;display:flex;justify-content:space-between;align-items:flex-start;gap:14px">
        <div style="flex:1;min-width:0">
          <div style="font-size:16px;font-weight:800;color:#1E1B2E;letter-spacing:0.3px">${b.name || b.branch_id}${unBadge}</div>
          <div style="font-size:11px;color:#9CA3AF;font-family:monospace;margin-top:2px">${b.branch_id} · ${b.location || '—'}</div>
          <div style="display:flex;gap:18px;margin-top:10px;flex-wrap:wrap">
            <div style="font-size:12px;color:#4B5563">
              <i class="fas fa-user-tie" style="margin-right:6px;color:#3B82F6"></i>
              <span style="font-weight:600">Manager:</span>
              <span style="margin-left:6px">${mgr ? mgr.name + ' <span style=\"color:#9CA3AF\">('+mgr.employee_id+')</span>' : '<i style="color:#DC2626">Not Assigned</i>'}</span>
            </div>
            <div style="font-size:12px;color:#4B5563">
              <i class="fas fa-user-shield" style="margin-right:6px;color:#10B981"></i>
              <span style="font-weight:600">Director:</span>
              <span style="margin-left:6px">${dir ? dir.name + ' <span style=\"color:#9CA3AF\">('+dir.employee_id+')</span>' : '<i style="color:#DC2626">Not Assigned</i>'}</span>
            </div>
            <div style="font-size:12px;color:${b.is_active === false ? '#DC2626' : '#10B981'};font-weight:700;text-transform:uppercase;letter-spacing:0.3px">
              ${b.is_active === false ? 'Inactive' : 'Active'}
            </div>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px">
          <button onclick="_brOpenEdit(${JSON.stringify(b).replace(/"/g,'&quot;')})"
            data-testid="br-edit-${b.branch_id}"
            style="padding:6px 14px;background:transparent;color:#6366F1;border:1px solid #C7D2FE;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">
            <i class="fas fa-edit" style="margin-right:4px"></i>Edit
          </button>
          <button onclick="_brDelete('${b.branch_id}', '${(b.name||'').replace(/'/g,'')}')"
            data-testid="br-del-${b.branch_id}"
            style="padding:6px 14px;background:transparent;color:#DC2626;border:1px solid #FCA5A5;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">
            <i class="fas fa-trash" style="margin-right:4px"></i>Delete
          </button>
        </div>
      </div>
    `;
  });
  if (!branches.length) {
    h = '<div style="padding:30px;text-align:center;color:#9CA3AF">No branches yet. Click "Add Branch" to create one.</div>';
  }
  host.innerHTML = h;
  await _brRenderSpellings(host, branches);
}

// pt.445 — staff records typed with a spelling that is not a store ("QUOZ" while the store is "AL QUOZ"): one click folds it in everywhere
async function _brRenderSpellings(host, branches) {
  let d; try { const r = await fetch(API + '/branches/unmatched-spellings'); if (!r.ok) return; d = await r.json(); } catch (e) { return; }
  const rows = (d.spellings || []);
  const active = branches.filter(b => b.is_active !== false);
  let h = `<div class="card" data-testid="br-spellings" style="padding:14px;border:1px solid ${rows.length ? '#FDE68A' : '#E5E7EB'};border-radius:10px;background:${rows.length ? '#FFFBEB' : '#fff'};margin-top:6px">
    <div style="font-size:14px;font-weight:800;color:#1E1B2E"><i class="fas fa-spell-check" style="margin-right:6px;color:#D97706"></i>Branch spellings on staff records</div>
    <div style="font-size:12px;color:#6B7280;margin:4px 0 8px">A new store must be the same store everywhere — rosters, punch-in, Stock Turn, targets. Staff typed with another spelling are listed here; merging rewrites every record and remembers the spelling as an alias.</div>`;
  if (!rows.length) h += '<div data-testid="br-spellings-ok" style="font-size:12.5px;color:#047857;font-weight:700">All staff records match an active branch.</div>';
  rows.forEach(s => {
    const opts = active.map(b => `<option value="${b.branch_id}" ${s.resolves_to && s.resolves_to === (b.name || '').toUpperCase() ? 'selected' : ''}>${b.name || b.branch_id}</option>`).join('');
    h += `<div data-testid="br-spelling-${_brCanonKey(s.spelling)}" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:6px 0;border-top:1px solid #FDE68A;font-size:12.5px">
      <b style="min-width:120px">${s.spelling}</b><span style="color:#6B7280">${s.staff} staff</span>
      ${s.resolves_to ? `<span style="color:#047857">already reads as ${s.resolves_to}</span>` : '<span style="color:#B45309">not a branch</span>'}
      <span style="margin-left:auto">Merge into <select id="br-sp-${_brCanonKey(s.spelling)}" data-testid="br-spelling-target-${_brCanonKey(s.spelling)}" style="padding:4px 6px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px">${opts}</select>
      <button data-testid="br-spelling-merge-${_brCanonKey(s.spelling)}" onclick="_brAbsorb(${JSON.stringify(s.spelling)})" style="padding:5px 12px;background:#C04365;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;margin-left:6px">Merge</button></span></div>`;
  });
  host.insertAdjacentHTML('beforeend', h + '</div>');
}
function _brCanonKey(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }
async function _brAbsorb(spelling) {
  const sel = document.getElementById('br-sp-' + _brCanonKey(spelling)); const target = sel && sel.value;
  if (!target) return;
  try {
    const pr = await fetch(API + '/branches/' + encodeURIComponent(target) + '/absorb-spelling', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ spelling, commit: false }) });
    const prev = await pr.json(); if (!pr.ok) throw new Error(prev.detail || 'Failed');
    const what = Object.keys(prev.changes || {}).map(k => k + ': ' + prev.changes[k]).join('\n') || 'no records';
    if (!confirm('Merge "' + spelling + '" into ' + prev.branch + '?\n\nRecords that will be rewritten:\n' + what + '\n\n"' + spelling + '" is then remembered as a spelling of ' + prev.branch + '.')) return;
    const cr = await fetch(API + '/branches/' + encodeURIComponent(target) + '/absorb-spelling', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ spelling, commit: true }) });
    const res = await cr.json(); if (!cr.ok) throw new Error(res.detail || 'Failed');
    alert('Done — ' + res.rows + ' record(s) now read ' + res.branch + '.');
    _brAllUsers = null; await _brRefresh();
  } catch (e) { alert(e.message); }
}

function _brOpenEdit(branch) {
  const isNew = !branch;
  const b = branch || { branch_id: '', name: '', location: '', manager_id: '', director_id: '', is_active: true };
  const userOptions = (_brAllUsers || [])
    .filter(u => u.employee_id)
    .sort((a, b) => (a.name || '').localeCompare(b.name || ''))
    .map(u => `<option value="${u.employee_id}">${u.name} (${u.employee_id})</option>`)
    .join('');

  document.getElementById('br-modal-host').innerHTML = `
    <div onclick="if(event.target===this)_brCloseModal()" style="position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:9999;display:flex;align-items:center;justify-content:center">
      <div style="background:#FFFFFF;border-radius:12px;width:480px;max-width:90vw;padding:22px;box-shadow:0 12px 32px rgba(0,0,0,0.2)">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px">
          <h3 style="margin:0;color:#1E1B2E;font-size:18px;font-weight:700">${isNew ? 'Add Branch' : 'Edit Branch'}</h3>
          <button onclick="_brCloseModal()" style="background:none;border:none;font-size:18px;color:#9CA3AF;cursor:pointer">×</button>
        </div>

        <div style="display:flex;flex-direction:column;gap:12px">
          <div>
            <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Branch Code *</label>
            <input id="br-f-branch-id" data-testid="br-f-branch-id" value="${b.branch_id}"
              style="width:100%;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;font-family:monospace" />
            <input type="hidden" id="br-f-branch-id-orig" value="${b.branch_id}" />
            <div style="font-size:10px;color:#9CA3AF;margin-top:4px">${isNew ? 'A short internal code, e.g. SILVER or MUSAFFAH-SILVER.' : 'Editing the code renames it everywhere it is referenced.'}</div>
          </div>
          <div>
            <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Display Name *</label>
            <input id="br-f-name" data-testid="br-f-name" value="${b.name || ''}"
              style="width:100%;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
          </div>
          <div>
            <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Location</label>
            <input id="br-f-location" data-testid="br-f-location" value="${b.location || ''}"
              style="width:100%;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
          </div>
          <div>
            <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Manager</label>
            <select id="br-f-manager" data-testid="br-f-manager"
              style="width:100%;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;background:#FFF">
              <option value="">— Not Assigned —</option>
              ${userOptions}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Director</label>
            <select id="br-f-director" data-testid="br-f-director"
              style="width:100%;padding:9px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;background:#FFF">
              <option value="">— Not Assigned —</option>
              ${userOptions}
            </select>
          </div>
          <label style="display:flex;align-items:center;gap:6px;font-size:12px;color:#374151;cursor:pointer">
            <input type="checkbox" id="br-f-active" ${b.is_active === false ? '' : 'checked'} />
            <span>Active</span>
          </label>
        </div>

        <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px">
          <button onclick="_brCloseModal()" style="padding:9px 18px;background:transparent;color:#6B7280;border:1px solid #E5E7EB;border-radius:8px;cursor:pointer;font-size:13px">Cancel</button>
          <button onclick="_brSave(${isNew})" data-testid="br-save-btn" style="padding:9px 22px;background:#10B981;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:13px">
            <i class="fas fa-save" style="margin-right:6px"></i>Save
          </button>
        </div>
        <div id="br-modal-status" style="margin-top:10px;font-size:12px"></div>
      </div>
    </div>
  `;
  // Pre-select dropdowns
  setTimeout(() => {
    if (b.manager_id) document.getElementById('br-f-manager').value = b.manager_id;
    if (b.director_id) document.getElementById('br-f-director').value = b.director_id;
  }, 50);
}

function _brCloseModal() {
  document.getElementById('br-modal-host').innerHTML = '';
}

async function _brSave(isNew) {
  const status = document.getElementById('br-modal-status');
  status.innerHTML = '<span style="color:#6B7280">Saving…</span>';
  const branch_id = document.getElementById('br-f-branch-id').value.trim();
  const origEl = document.getElementById('br-f-branch-id-orig');
  const origCode = origEl ? origEl.value.trim() : branch_id;
  const payload = {
    name: document.getElementById('br-f-name').value.trim(),
    location: document.getElementById('br-f-location').value.trim(),
    manager_id: document.getElementById('br-f-manager').value,
    director_id: document.getElementById('br-f-director').value,
    is_active: document.getElementById('br-f-active').checked,
  };
  if (!branch_id || !payload.name) {
    status.innerHTML = '<span style="color:#DC2626">Branch Code and Display Name are required.</span>';
    return;
  }
  try {
    let r;
    if (isNew) {
      r = await fetch(API + '/branches', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ branch_id, ...payload }),
      });
    } else {
      // Locate the record by its ORIGINAL code; send the (possibly new) code in the body.
      r = await fetch(API + '/branches/' + encodeURIComponent(origCode || branch_id) + '?cascade=true', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, branch_id }),
      });
    }
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || ('HTTP ' + r.status));
    const cas = data.cascade ? ` (cascaded: ${data.cascade.manager_modified} managers + ${data.cascade.director_modified} directors)` : '';
    const codeMsg = data.code_renamed_from ? ` Code ${data.code_renamed_from} → ${branch_id}.` : '';
    status.innerHTML = '<span style="color:#10B981;font-weight:600">Saved.' + codeMsg + cas + '</span>';
    setTimeout(() => { _brCloseModal(); _brRefresh(); }, 1000);
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>';
  }
}

async function _brDelete(branch_id, name) {
  if (!confirm(`Delete branch ${name || branch_id}? This cannot be undone.`)) return;
  try {
    const r = await fetch(API + '/branches/' + encodeURIComponent(branch_id), { method: 'DELETE' });
    if (!r.ok) {
      const d = await r.json();
      throw new Error(d.detail || ('HTTP ' + r.status));
    }
    await _brRefresh();
  } catch (e) {
    alert('Delete failed: ' + e.message);
  }
}

// pt.106 — One-Tap Assign: instantly assign every ACTIVE unassigned staff member
// in a branch to its configured store director (matches the badge count exactly).
async function _brOneTapAssign(branch_id, director_id, count, dirName) {
  if (!director_id) {
    alert(`Set a Store Director for ${branch_id} first (Edit → Director), then you can auto-assign its staff.`);
    return;
  }
  if (!confirm(`Assign the ${count} unassigned ${branch_id} ${count === 1 ? 'person' : 'people'} to ${dirName || director_id}? They'll then appear on that director's Set-Targets grid.`)) return;
  try {
    const _eid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
    const r = await fetch(API + '/branches/' + encodeURIComponent(branch_id) + '/assign-unassigned?employee_id=' + encodeURIComponent(_eid), { method: 'POST' });
    if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.detail || ('HTTP ' + r.status)); }
    const j = await r.json();
    const n = j.assigned || 0;
    alert(`${n} ${branch_id} ${n === 1 ? 'person is' : 'people are'} now assigned to ${j.director_name || dirName || director_id}.`);
    await _brRefresh();
  } catch (e) {
    alert('Could not assign: ' + e.message);
  }
}

// v213.69 — Canonicalize-migration trigger (one-click DB cleanup)
async function _brRunCanonicalize() {
  if (!confirm('Run canonical-name migration?\n\nThis will rewrite every non-canonical branch spelling (e.g. "Al Barsha" → "BARSHA", "Mussafah" → "MUSAFFAH") across ALL collections. Always preview first.')) return;
  const target = document.getElementById('br-canon-status');
  target.innerHTML = 'Running preview…';
  try {
    const pr = await fetch(API + '/branches/canonicalize-migration?commit=false', { method: 'POST' });
    const preview = await pr.json();
    if (!confirm('Preview: ' + preview.total_rows_would_change + ' rows will be rewritten across ' +
                 preview.details.filter(d => d.non_canonical_values_found > 0).length + ' collections.\n\nCommit?')) {
      target.innerHTML = 'Cancelled.';
      return;
    }
    const cr = await fetch(API + '/branches/canonicalize-migration?commit=true', { method: 'POST' });
    const commit = await cr.json();
    target.innerHTML = '<span style="color:#10B981;font-weight:600">Committed ' + commit.total_rows_committed + ' rows.</span>';
    setTimeout(() => _brRefresh(), 1200);
  } catch (e) {
    target.innerHTML = '<span style="color:#DC2626">Failed: ' + e.message + '</span>';
  }
}
