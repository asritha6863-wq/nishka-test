// pt.617 — Download Log: who downloaded which attendance file and when (Staff Attendance of a day, Monthly Attendance Sheet,
// Training Attendance Report) — so a file that was passed on can be traced.
var _dlg = { days: 30, kind: '', q: '', timer: null };
function _dlgEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _dlgWhen(s) { var d = s ? new Date(s) : null; return d && !isNaN(d) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Dubai' }) : '—'; }

async function renderDownloadLog(c) {
  c.innerHTML = '<div class="card" data-dl-ok="1" data-testid="dlg-page" style="max-width:1250px">'
    + '<h2 style="margin:0 0 4px">Download Log</h2>'
    + '<p style="color:#666;font-size:13.5px;margin:0 0 14px">Every attendance file taken out of Nishka One — who took it, which file, and when. The Excel of this log is listed too.</p>'
    + '<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">'
    + '<input data-testid="dlg-search" placeholder="Name, employee ID, store or month…" autocomplete="off" oninput="_dlgSearch(this.value)" style="flex:1;min-width:240px;max-width:420px;padding:10px 13px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:14px">'
    + '<select data-testid="dlg-kind" id="dlg-kind" onchange="_dlg.kind=this.value;_dlgLoad()" style="padding:10px 12px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:13px"><option value="">All files</option></select>'
    + '<select data-testid="dlg-days" onchange="_dlg.days=+this.value;_dlgLoad()" style="padding:10px 12px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:13px">'
    + [[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days'], [90, 'Last 90 days'], [365, 'Last 12 months']].map(function (x) { return '<option value="' + x[0] + '"' + (x[0] === _dlg.days ? ' selected' : '') + '>' + x[1] + '</option>'; }).join('')
    + '</select></div>'
    + '<div data-testid="dlg-export-box" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:12px;padding:10px 12px;border:1px dashed #E5E7EB;border-radius:12px;font-size:13px;color:#475569">'   // pt.619
    + '<b style="color:#1E1B2E">Excel file of the log</b><span>from</span>' + _dlgMonths('dlg-export-from') + '<span>to</span>' + _dlgMonths('dlg-export-to')
    + '<button class="btn btn-primary" data-testid="dlg-export-btn" onclick="_dlgExport()">Download Excel</button>'
    + '<span id="dlg-export-msg" data-testid="dlg-export-msg" style="font-weight:600"></span></div>'
    + '<div id="dlg-body" data-testid="dlg-body" style="margin-top:16px"><p style="color:#999">Loading…</p></div></div>';
  await _dlgLoad();
}

// pt.619 — the last 24 months (UAE), newest first
function _dlgMonths(id) {
  var now = new Date(Date.now() + 4 * 3600 * 1000), y = now.getUTCFullYear(), m = now.getUTCMonth(), h = '';
  for (var i = 0; i < 24; i++) {
    var d = new Date(Date.UTC(y, m - i, 1)), v = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0');
    h += '<option value="' + v + '">' + d.toLocaleString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }) + '</option>';
  }
  return '<select id="' + id + '" data-testid="' + id + '" style="padding:8px 10px;border:1.5px solid #E5E7EB;border-radius:10px;font-size:13px">' + h + '</select>';
}
function _dlgExport() {
  var a = document.getElementById('dlg-export-from').value, b = document.getElementById('dlg-export-to').value, msg = document.getElementById('dlg-export-msg');
  window.open(API + '/download-log/export.xlsx?start=' + encodeURIComponent(a) + '&end=' + encodeURIComponent(b), '_blank');
  if (msg) { msg.style.color = '#047857'; msg.textContent = 'The Excel file is downloading — this download is written in the log too.'; }
  setTimeout(_dlgLoad, 3000);
}

function _dlgSearch(v) { clearTimeout(_dlg.timer); _dlg.q = v || ''; _dlg.timer = setTimeout(_dlgLoad, 300); }

async function _dlgLoad() {
  var box = document.getElementById('dlg-body');
  if (!box) return;
  try {
    var p = new URLSearchParams({ days: String(_dlg.days) });
    if (_dlg.kind) p.set('kind', _dlg.kind);
    if (_dlg.q.trim()) p.set('q', _dlg.q.trim());
    var r = await fetch(API + '/download-log?' + p.toString());
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var sel = document.getElementById('dlg-kind');
    if (sel && sel.options.length === 1) Object.keys(d.kinds).forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = d.kinds[k]; sel.appendChild(o); });
    box.innerHTML = _dlgHtml(d);
  } catch (e) { box.innerHTML = '<p data-testid="dlg-error" style="color:#B91C1C">' + _dlgEsc(e.message) + '</p>'; }
}

function _dlgHtml(d) {
  var tile = function (n, label, id) { return '<div style="flex:1;min-width:170px;border:1px solid #F0D4DB;border-radius:14px;padding:12px 14px;background:#fff"><div data-testid="' + id + '" style="font-size:24px;font-weight:800;color:#1E1B2E">' + n + '</div><div style="font-size:12px;color:#64748B">' + _dlgEsc(label) + '</div></div>'; };
  var h = '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">' + tile(d.total, 'files downloaded', 'dlg-total')
    + Object.keys(d.kinds).map(function (k) { return tile(d.by_kind[k] || 0, d.kinds[k], 'dlg-count-' + k); }).join('') + '</div>';
  if ((d.people || []).length) {
    h += '<div data-testid="dlg-people" style="font-size:12.5px;color:#475569;margin-bottom:12px">Most files: ' + d.people.map(function (p) { return '<b>' + _dlgEsc(p.name) + '</b> #' + _dlgEsc(p.employee_id) + ' (' + p.files + ')'; }).join(' · ') + '</div>';
  }
  if (!d.rows.length) return h + '<p data-testid="dlg-empty" style="color:#888">No attendance file was downloaded in this period.</p>';
  var td = 'padding:8px 10px;border-bottom:1px solid #F3F4F6;text-align:left;vertical-align:top';
  h += '<div style="overflow:auto"><table data-testid="dlg-table" style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#6B7280;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px">'
    + ['When (UAE)', 'Who', 'File', 'Which one', 'Type', 'From'].map(function (x) { return '<th style="' + td + '">' + x + '</th>'; }).join('') + '</tr></thead><tbody>';
  h += d.rows.map(function (r, i) {
    return '<tr data-testid="dlg-row-' + i + '"><td style="' + td + ';white-space:nowrap">' + _dlgEsc(_dlgWhen(r.at)) + '</td>'
      + '<td style="' + td + '"><b>' + _dlgEsc(r.name) + '</b> <span style="color:#967E84">#' + _dlgEsc(r.employee_id) + '</span><div style="font-size:11.5px;color:#64748B">' + _dlgEsc([r.designation, r.branch_id].filter(Boolean).join(' · ')) + '</div>'
      + (r.viewed_as ? '<div data-testid="dlg-viewed-as-' + i + '" style="font-size:11.5px;color:#B45309;font-weight:700">while viewing as ' + _dlgEsc(r.viewed_as.name) + ' #' + _dlgEsc(r.viewed_as.employee_id) + '</div>' : '') + '</td>'
      + '<td style="' + td + '">' + _dlgEsc(r.file) + '</td>'
      + '<td style="' + td + '">' + _dlgEsc(r.what) + '<div style="font-size:11.5px;color:#94A3B8">' + _dlgEsc(r.filename || '') + '</div></td>'
      + '<td style="' + td + '">' + _dlgEsc(r.format) + '</td>'
      + '<td style="' + td + ';font-size:12px;color:#64748B">' + _dlgEsc(r.device_label || '') + '<div>' + _dlgEsc(r.ip || '') + '</div></td></tr>';
  }).join('') + '</tbody></table></div>';
  return h;
}
window.renderDownloadLog = renderDownloadLog;
