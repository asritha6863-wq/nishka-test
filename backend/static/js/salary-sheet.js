// pt.526 — Payroll → Employee Salary: download the salary sheet, fill Basic / Housing / Transport / Other, upload, preview, save.
// Rights come from Permission Center 'Employee Salaries' (payroll_salary): update = upload, export = download.
function _ssCan(a) { return (((currentUser && currentUser.held_actions) || {}).payroll_salary || []).includes(a); }
function _ssEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function _ssMoney(n) { return Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 0, maximumFractionDigits: 2 }); }
function _ssDmy(iso) { return iso ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : ''; }

function ssCard() {
  if (!_ssCan('update') && !_ssCan('export')) return '';
  let h = '<div class="card" data-testid="ss-card" style="border:1px solid #F3D3DC;background:#FFF9FB"><h3 style="margin-top:0">Salary sheet (Excel)</h3>';
  h += '<p style="font-size:13px;color:#555;margin:4px 0 12px">1. Download the sheet — every active employee is listed with today\'s amounts. 2. Fill <b>Basic, Housing, Transport, Other</b> (AED / month). 3. Upload it, check the preview, then Save. Rows left empty are not changed.</p>';
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">';
  if (_ssCan('export')) h += '<button class="btn btn-outline" data-testid="ss-download" onclick="ssDownload()">Download salary sheet</button>';
  if (_ssCan('update')) {
    h += '<input type="file" id="ss-file" accept=".xlsx" style="display:none" data-testid="ss-file" onchange="ssUpload(true)">';
    h += '<button class="btn btn-primary" data-testid="ss-upload" onclick="document.getElementById(\'ss-file\').click()">Upload filled sheet</button>';
  }
  h += '<span id="ss-status" data-testid="ss-status" style="font-size:12px;color:#666"></span></div><div id="ss-preview" data-testid="ss-preview"></div></div>';
  return h;
}

async function ssDownload() {
  const st = document.getElementById('ss-status');
  st.textContent = 'Preparing…';
  const r = await fetch(API + '/payroll/salary-sheet/template');
  if (!r.ok) { st.textContent = 'Could not download (HTTP ' + r.status + ')'; return; }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(await r.blob());
  a.download = 'Nishka_Salaries_' + new Date().toISOString().slice(0, 10) + '.xlsx';
  document.body.appendChild(a); a.click(); a.remove();
  st.textContent = '';
}

async function ssUpload(dryRun) {
  const f = document.getElementById('ss-file').files[0];
  const st = document.getElementById('ss-status');
  if (!f) return;
  st.textContent = dryRun ? 'Reading ' + f.name + '…' : 'Saving…';
  const fd = new FormData(); fd.append('file', f);
  const r = await fetch(API + '/payroll/salary-sheet/import?dry_run=' + dryRun, { method: 'POST', body: fd });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { st.textContent = d.detail || ('Upload failed (HTTP ' + r.status + ')'); return; }
  st.textContent = '';
  if (!dryRun) {
    document.getElementById('ss-file').value = '';
    alert('Salaries saved: ' + d.counts.new + ' new, ' + d.counts.update + ' changed.');
    renderEmployeeSalary(document.getElementById('content'));
    return;
  }
  ssPreview(d);
}

function ssPreview(d) {
  const c = d.counts, save = c.new + c.update;
  const pill = (t, n, bg, fg, id) => '<span data-testid="ss-count-' + id + '" style="background:' + bg + ';color:' + fg + ';border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700">' + n + ' ' + t + '</span>';
  let h = '<div style="margin-top:14px;display:flex;gap:6px;flex-wrap:wrap">' + pill('new', c.new, '#DCFCE7', '#166534', 'new') + pill('changed', c.update, '#DBEAFE', '#1E40AF', 'update')
    + pill('no change', c.same, '#F3F4F6', '#374151', 'same') + pill('left empty', c.skip, '#F3F4F6', '#6B7280', 'skip') + pill('with problems', c.error, '#FEE2E2', '#991B1B', 'error') + '</div>';
  const rows = d.rows.filter(i => i.action !== 'same' && i.action !== 'skip');
  if (rows.length) {
    h += '<div style="max-height:360px;overflow:auto;margin-top:10px;border:1px solid #eee;border-radius:8px"><table style="font-size:12px"><tr><th>Row</th><th>ID</th><th>Name</th><th>Basic</th><th>Housing</th><th>Transport</th><th>Other</th><th>Total</th><th>From</th><th>Status</th></tr>';
    rows.forEach(i => {
      const n = i.new || {}, o = i.old;
      const cell = k => _ssMoney(n[k]) + (o && Math.abs((o[k] || 0) - (n[k] || 0)) > 0.004 ? '<div style="color:#9CA3AF;text-decoration:line-through;font-size:10px">' + _ssMoney(o[k]) + '</div>' : '');
      const status = i.action === 'error' ? '<span style="color:#B91C1C">' + i.errors.map(_ssEsc).join('<br>') + '</span>' : i.action === 'new' ? '<b style="color:#166534">New</b>' : '<b style="color:#1E40AF">Changed</b>';
      h += '<tr data-testid="ss-row-' + i.row + '"><td>' + i.row + '</td><td>' + _ssEsc(i.employee_id) + '</td><td>' + _ssEsc(i.name) + '</td><td>' + cell('basic') + '</td><td>' + cell('housing') + '</td><td>' + cell('transport') + '</td><td>' + cell('other') + '</td><td style="font-weight:700">' + _ssMoney(i.gross) + '</td><td>' + _ssDmy(i.effective_from) + '</td><td>' + status + '</td></tr>';
    });
    h += '</table></div>';
  }
  h += '<div style="display:flex;gap:8px;margin-top:12px">';
  h += '<button class="btn btn-primary" data-testid="ss-save" ' + (save ? '' : 'disabled') + ' onclick="ssUpload(false)">Save ' + save + ' salar' + (save === 1 ? 'y' : 'ies') + '</button>';
  h += '<button class="btn btn-outline" data-testid="ss-cancel" onclick="document.getElementById(\'ss-preview\').innerHTML=\'\';document.getElementById(\'ss-file\').value=\'\'">Cancel</button>';
  if (c.error) h += '<span style="font-size:12px;color:#991B1B;align-self:center">Rows with problems are skipped — fix them in the sheet and upload again.</span>';
  h += '</div>';
  document.getElementById('ss-preview').innerHTML = h;
}
