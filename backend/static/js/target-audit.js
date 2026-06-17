// ============ TARGET AUDIT LOG ============
// Surfaces every GP / Sales target change (who changed which salesperson's
// target, old -> new, when) from /sales-dashboard/targets/audit-log.
// Admins see all branches; the in-app Director view is scoped server-side.

let _ta_entries = [];
let _ta_year = new Date().getFullYear();
let _ta_month = 0;            // 0 = all months
let _ta_includeNoop = false;  // meaningful_only = !includeNoop
let _ta_search = '';
let _ta_branch = 'all';

const _TA_MONTHS = ['All Months', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

async function renderTargetAudit(c) {
  const yr = new Date().getFullYear();
  const yearOpts = [yr, yr - 1, yr - 2].map(y => `<option value="${y}" ${y === _ta_year ? 'selected' : ''}>${y}</option>`).join('');
  const monthOpts = _TA_MONTHS.map((m, i) => `<option value="${i}" ${i === _ta_month ? 'selected' : ''}>${m}</option>`).join('');
  c.innerHTML = `
    <div style="padding:22px;max-width:1280px;margin:0 auto">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px">
        <div>
          <h2 style="margin:0;color:#1A1A2E;font-size:22px">Target Audit Log</h2>
          <p style="color:#64748B;margin:4px 0 0;font-size:12px">Full history of Sales &amp; GP target changes — who changed which salesperson's target, old → new, and when (UAE time).</p>
        </div>
        <button onclick="_taLoad()" data-testid="ta-refresh" style="padding:8px 14px;border:1px solid #E5E7EB;border-radius:6px;background:#fff;color:#374151;font-size:12px;font-weight:600;cursor:pointer"><i class="fas fa-sync" style="margin-right:4px"></i>Refresh</button>
      </div>

      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px;background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px 14px">
        <label style="font-size:12px;font-weight:600;color:#475569">Year
          <select data-testid="ta-year" onchange="_ta_year=+this.value;_taLoad()" style="margin-left:6px;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px">${yearOpts}</select>
        </label>
        <label style="font-size:12px;font-weight:600;color:#475569">Month
          <select data-testid="ta-month" onchange="_ta_month=+this.value;_taLoad()" style="margin-left:6px;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px">${monthOpts}</select>
        </label>
        <select data-testid="ta-branch" onchange="_ta_branch=this.value;_taRender()" style="padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px"><option value="all">All Branches</option></select>
        <input data-testid="ta-search" type="text" placeholder="Search salesperson / changed-by..." oninput="_ta_search=this.value;_taRender()" style="flex:1;min-width:200px;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;outline:none">
        <label style="font-size:12px;color:#64748B;display:flex;align-items:center;gap:6px;cursor:pointer" title="Excel re-uploads often write 0 → 0 no-op rows">
          <input data-testid="ta-include-noop" type="checkbox" ${_ta_includeNoop ? 'checked' : ''} onchange="_ta_includeNoop=this.checked;_taLoad()"> Include unchanged
        </label>
      </div>

      <div id="ta-summary" style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px"></div>
      <div id="ta-body" data-testid="ta-body"><div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div></div>
    </div>
  `;
  _taLoad();
}

async function _taLoad() {
  const body = document.getElementById('ta-body');
  if (body) body.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF"><div class="spinner"></div></div>';
  try {
    const params = new URLSearchParams({ year: String(_ta_year), meaningful_only: String(!_ta_includeNoop), limit: '1000' });
    if (_ta_month > 0) params.set('month', String(_ta_month));
    const res = await fetch(API + '/sales-dashboard/targets/audit-log?' + params.toString());
    const data = await res.json();
    _ta_entries = data.entries || [];
    // Populate branch dropdown from results
    const sel = document.querySelector('[data-testid="ta-branch"]');
    if (sel) {
      const branches = Array.from(new Set(_ta_entries.map(e => e.branch).filter(Boolean))).sort();
      sel.innerHTML = '<option value="all">All Branches</option>' + branches.map(b => `<option value="${b}" ${b === _ta_branch ? 'selected' : ''}>${b}</option>`).join('');
    }
    _taRender();
  } catch (e) {
    if (body) body.innerHTML = '<div style="color:#EF4444;padding:20px;font-size:13px">Failed to load target audit log: ' + e.message + '</div>';
  }
}

function _taRender() {
  const body = document.getElementById('ta-body');
  if (!body) return;
  const q = _ta_search.trim().toUpperCase();
  let list = _ta_entries.filter(e => {
    if (_ta_branch !== 'all' && e.branch !== _ta_branch) return false;
    if (q) {
      const hay = ((e.employee_name || '') + ' ' + (e.changed_by_label || '') + ' ' + (e.branch || '')).toUpperCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  // Summary chips
  const people = new Set(list.map(e => e.employee_name)).size;
  const lastAt = list.length ? (window.fmtDateTimeGST ? window.fmtDateTimeGST(list[0].changed_at) : list[0].changed_at) : '—';
  const chip = (label, val, color) => `<div style="background:#fff;border:1px solid #E5E7EB;border-left:4px solid ${color};border-radius:10px;padding:10px 16px;min-width:120px"><div style="font-size:10px;color:#94A3B8;font-weight:700;letter-spacing:.5px">${label}</div><div style="font-size:18px;font-weight:800;color:#1A1A2E;margin-top:2px">${val}</div></div>`;
  const sum = document.getElementById('ta-summary');
  if (sum) sum.innerHTML = chip('CHANGES', String(list.length), '#D4A017') + chip('SALESPEOPLE', String(people), '#4361ee') + chip('LATEST CHANGE', lastAt, '#10B981');

  if (!list.length) {
    body.innerHTML = '<div style="text-align:center;padding:40px;color:#9CA3AF;font-size:13px" data-testid="ta-empty">No target changes match the current filters.</div>';
    return;
  }

  const rows = list.map((e, i) => {
    const dt = window.fmtDateTimeGST ? window.fmtDateTimeGST(e.changed_at) : (e.changed_at || '');
    const up = (e.delta || 0) >= 0;
    const deltaColor = (e.delta || 0) === 0 ? '#94A3B8' : (up ? '#15803D' : '#B91C1C');
    const arrow = (e.delta || 0) === 0 ? '·' : (up ? '▲' : '▼');
    const fieldColor = e.field_label === 'GP Target' ? '#7C3AED' : '#1565C0';
    const fmt = (n) => (n === null || n === undefined) ? '—' : 'AED ' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });
    return `<tr data-testid="ta-row-${i}" style="border-bottom:1px solid #F1F5F9">
      <td style="padding:10px;font-size:12px;color:#64748B;white-space:nowrap">${dt}</td>
      <td style="padding:10px;font-size:12px;font-weight:600;color:#1A1A2E">${e.employee_name || '—'}</td>
      <td style="padding:10px;font-size:12px;color:#475569">${e.branch || '—'}</td>
      <td style="padding:10px;font-size:12px"><span style="color:${fieldColor};font-weight:700">${e.field_label}</span></td>
      <td style="padding:10px;font-size:12px;color:#64748B;text-align:right;white-space:nowrap">${fmt(e.old_value)}</td>
      <td style="padding:10px;font-size:12px;font-weight:700;color:#1A1A2E;text-align:right;white-space:nowrap">${fmt(e.new_value)}</td>
      <td style="padding:10px;font-size:12px;font-weight:700;color:${deltaColor};text-align:right;white-space:nowrap">${arrow} ${e.delta === null || e.delta === undefined ? '' : (up ? '+' : '') + Number(e.delta).toLocaleString(undefined, { maximumFractionDigits: 0 })}</td>
      <td style="padding:10px;font-size:12px;color:#475569">${e.changed_by_label || '—'}</td>
    </tr>`;
  }).join('');

  body.innerHTML = `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden">
      <div style="overflow-x:auto">
      <table style="width:100%;border-collapse:collapse;min-width:900px">
        <thead><tr style="background:#FAF7F2;text-align:left">
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px">DATE / TIME (UAE)</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px">SALESPERSON</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px">BRANCH</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px">FIELD</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px;text-align:right">OLD</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px;text-align:right">NEW</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px;text-align:right">Δ</th>
          <th style="padding:10px;font-size:10px;font-weight:700;color:#94A3B8;letter-spacing:.5px">CHANGED BY</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      </div>
    </div>`;
}
