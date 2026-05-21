// ==================== BULK BRANCH ASSIGNMENT ====================
// v213.62 — One-click admin tool to assign director + reporting manager
// across every staff member of a branch in a single commit. Pre-filled
// with the standing Nishka leadership map so leadership rotation is a
// 3-click operation (Preview → review → Commit).

const BBA_DEFAULTS = [
  { branch: 'KARAMA',   director: 'Sameer',      manager: 'Dehin' },
  { branch: 'BARSHA',   director: 'Shinoj',      manager: 'Sunil Kumar' },
  { branch: 'HAMDAN',   director: 'Sunand',      manager: 'Lakshman' },
  { branch: 'MUSAFFAH', director: 'Afnas',       manager: 'Yakoob' },
];

let _bbaPreview = null;  // last preview response

async function renderBulkBranchAssign(c) {
  c.innerHTML = `
    <div style="max-width:1100px">
      <div style="margin-bottom:18px">
        <h2 style="margin:0;color:#1E1B2E;font-size:22px;font-weight:700">Bulk Branch Assignment</h2>
        <p style="color:#6B7280;font-size:13px;margin:4px 0 0">
          Assign a Director + Reporting Manager across every staff member of a branch in one go.
          Names are resolved automatically (e.g. "Sameer" → Sameer Karayil Mohamed Rafeek).
          Always Preview before you Commit.
        </p>
      </div>

      <div id="bba-rows" style="display:flex;flex-direction:column;gap:10px"></div>

      <div style="display:flex;gap:10px;margin-top:18px;flex-wrap:wrap">
        <button id="bba-preview-btn" data-testid="bba-preview-btn" onclick="bbaPreview()"
          style="padding:10px 22px;background:#6366F1;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:14px">
          <i class="fas fa-eye" style="margin-right:6px"></i>Preview Changes
        </button>
        <button id="bba-commit-btn" data-testid="bba-commit-btn" onclick="bbaCommit()" disabled
          style="padding:10px 22px;background:#9CA3AF;color:#fff;border:none;border-radius:8px;cursor:not-allowed;font-weight:600;font-size:14px">
          <i class="fas fa-check-circle" style="margin-right:6px"></i>Commit Assignment
        </button>
        <button onclick="bbaReset()" style="padding:10px 18px;background:transparent;color:#6B7280;border:1px solid #E5E7EB;border-radius:8px;cursor:pointer;font-size:13px">
          Reset to Defaults
        </button>
      </div>

      <div id="bba-result" style="margin-top:18px"></div>
    </div>
  `;
  _bbaRenderRows();
}

function _bbaRenderRows() {
  const host = document.getElementById('bba-rows');
  if (!host) return;
  let h = '';
  BBA_DEFAULTS.forEach((row, i) => {
    h += `
      <div class="card" style="padding:14px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF">
        <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
          <div style="min-width:120px;font-weight:700;color:#C04365;font-size:14px;letter-spacing:0.3px">
            <i class="fas fa-code-branch" style="margin-right:6px"></i>${row.branch}
          </div>
          <div style="flex:1;min-width:200px">
            <label style="display:block;font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Director (name or employee_id)</label>
            <input id="bba-director-${i}" data-testid="bba-director-${i}" value="${row.director}"
              style="width:100%;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
          </div>
          <div style="flex:1;min-width:200px">
            <label style="display:block;font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Reporting Manager (name or employee_id)</label>
            <input id="bba-manager-${i}" data-testid="bba-manager-${i}" value="${row.manager}"
              style="width:100%;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
          </div>
          <div style="display:flex;flex-direction:column;gap:4px;font-size:11px;color:#374151;min-width:170px">
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer">
              <input type="checkbox" id="bba-d-unassigned-${i}" checked />
              <span>Director: unassigned only</span>
            </label>
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer">
              <input type="checkbox" id="bba-m-unassigned-${i}" />
              <span>Manager: unassigned only</span>
            </label>
          </div>
        </div>
      </div>
    `;
  });
  host.innerHTML = h;
}

function bbaReset() {
  _bbaPreview = null;
  document.getElementById('bba-result').innerHTML = '';
  const commit = document.getElementById('bba-commit-btn');
  commit.disabled = true;
  commit.style.background = '#9CA3AF';
  commit.style.cursor = 'not-allowed';
  _bbaRenderRows();
}

function _bbaCollectItems() {
  return BBA_DEFAULTS.map((row, i) => ({
    branch: row.branch,
    director: (document.getElementById('bba-director-' + i)?.value || '').trim(),
    manager: (document.getElementById('bba-manager-' + i)?.value || '').trim(),
    director_unassigned_only: !!document.getElementById('bba-d-unassigned-' + i)?.checked,
    manager_unassigned_only: !!document.getElementById('bba-m-unassigned-' + i)?.checked,
  }));
}

async function bbaPreview() {
  const result = document.getElementById('bba-result');
  result.innerHTML = '<div style="padding:14px;color:#6B7280"><div class="spinner"></div> Resolving names…</div>';
  try {
    const r = await fetch(API + '/users/bulk-assign-by-branch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: _bbaCollectItems(), commit: false }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || ('HTTP ' + r.status));
    _bbaPreview = data;
    _bbaRenderPreview(data, false);
    const commit = document.getElementById('bba-commit-btn');
    const lookupFail = (data.preview || []).some(p => p.director_lookup_failed || p.manager_lookup_failed);
    if (lookupFail) {
      commit.disabled = true;
      commit.style.background = '#9CA3AF';
      commit.style.cursor = 'not-allowed';
    } else {
      commit.disabled = false;
      commit.style.background = '#10B981';
      commit.style.cursor = 'pointer';
    }
  } catch (e) {
    result.innerHTML = '<div style="padding:14px;color:#DC2626;font-weight:600">Preview failed: ' + e.message + '</div>';
  }
}

async function bbaCommit() {
  if (!_bbaPreview) return alert('Run Preview first.');
  const totalDir = (_bbaPreview.preview || []).reduce((s, p) => s + (p.director_will_assign || 0), 0);
  const totalMgr = (_bbaPreview.preview || []).reduce((s, p) => s + (p.manager_will_assign || 0), 0);
  if (!confirm(`About to assign ${totalDir} director + ${totalMgr} manager fields across ${(_bbaPreview.preview||[]).length} branches. Continue?`)) return;

  const result = document.getElementById('bba-result');
  result.innerHTML = '<div style="padding:14px;color:#6B7280"><div class="spinner"></div> Applying…</div>';
  try {
    const r = await fetch(API + '/users/bulk-assign-by-branch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: _bbaCollectItems(), commit: true }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || ('HTTP ' + r.status));
    _bbaRenderPreview(data, true);
    const commit = document.getElementById('bba-commit-btn');
    commit.disabled = true;
    commit.style.background = '#9CA3AF';
    commit.style.cursor = 'not-allowed';
  } catch (e) {
    result.innerHTML = '<div style="padding:14px;color:#DC2626;font-weight:600">Commit failed: ' + e.message + '</div>';
  }
}

function _bbaRenderPreview(data, committed) {
  const result = document.getElementById('bba-result');
  let h = '';
  if (committed) {
    h += `<div style="padding:14px;background:#ECFDF5;border:1px solid #6EE7B7;border-radius:10px;margin-bottom:14px;color:#065F46;font-weight:600" data-testid="bba-success">
      <i class="fas fa-check-circle" style="margin-right:6px"></i>
      Committed. Updated ${data.applied?.director_modified||0} director + ${data.applied?.manager_modified||0} manager fields.
    </div>`;
  }
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="bba-preview-table"><thead>';
  h += '<tr style="background:#F9FAFB;border-bottom:2px solid #E5E7EB">';
  ['Branch','Director resolved','Director assigns','Manager resolved','Manager assigns','Staff total'].forEach(col => {
    h += '<th style="padding:8px 10px;text-align:left;font-size:11px;color:#6B7280;text-transform:uppercase;letter-spacing:0.3px">'+col+'</th>';
  });
  h += '</tr></thead><tbody>';
  (data.preview || []).forEach(p => {
    const dirText = p.director_resolved
      ? p.director_resolved.name + ' <span style="color:#9CA3AF">('+p.director_resolved.employee_id+')</span>'
      : (p.director_token ? '<span style="color:#DC2626">Not found: '+p.director_token+'</span>' : '<span style="color:#9CA3AF">—</span>');
    const mgrText = p.manager_resolved
      ? p.manager_resolved.name + ' <span style="color:#9CA3AF">('+p.manager_resolved.employee_id+')</span>'
      : (p.manager_token ? '<span style="color:#DC2626">Not found: '+p.manager_token+'</span>' : '<span style="color:#9CA3AF">—</span>');
    h += '<tr style="border-bottom:1px solid #F0F0F0">';
    h += '<td style="padding:10px;font-weight:700;color:#C04365">'+p.branch+'</td>';
    h += '<td style="padding:10px">'+dirText+'</td>';
    h += '<td style="padding:10px;text-align:center"><span style="display:inline-block;padding:3px 10px;background:#EEF2FF;color:#4F46E5;border-radius:12px;font-weight:600">'+(p.director_will_assign||0)+'</span></td>';
    h += '<td style="padding:10px">'+mgrText+'</td>';
    h += '<td style="padding:10px;text-align:center"><span style="display:inline-block;padding:3px 10px;background:#FEF3C7;color:#92400E;border-radius:12px;font-weight:600">'+(p.manager_will_assign||0)+'</span></td>';
    h += '<td style="padding:10px;text-align:center;color:#6B7280">'+(p.branch_staff_count||0)+'</td>';
    h += '</tr>';
  });
  h += '</tbody></table>';
  result.innerHTML = h;
}
