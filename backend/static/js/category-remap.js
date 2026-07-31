// Category Re-map / Correction (pt.67) — upload a Barcode/Product → Category
// sheet, dry-run preview, then apply to back-fill / correct sales categories.
let _crJob = null;

function renderCategoryRemap(c) {
  c.innerHTML = `
  <div class="card" style="max-width:920px">
    <h2 style="margin-top:0">Category Re-map</h2>
    <p style="color:#666;font-size:14px;line-height:1.6">
      Upload a mapping sheet (<strong>.xlsx</strong> or <strong>.csv</strong>) with a
      <strong>Category</strong> column plus a <strong>Barcode</strong> and/or
      <strong>Product</strong> column. Sales rows are matched by
      <strong>Barcode first, then Product</strong>, and their category is back-filled.
      The dry-run preview shows exactly what would change &mdash; nothing is written until you click Apply.
    </p>
    <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:16px 0">
      <input type="file" id="cr-file" accept=".xlsx,.xls,.csv" data-testid="cr-file-input" />
      <label style="display:flex;align-items:center;gap:6px;font-size:14px;cursor:pointer">
        <input type="checkbox" id="cr-overwrite" data-testid="cr-overwrite" />
        Also overwrite rows that already have a different category
      </label>
      <button class="btn" style="background:#2563eb;color:#fff;font-weight:600" onclick="crPreview()" data-testid="cr-preview-btn">Preview (dry run)</button>
    </div>
    <div id="cr-status" style="font-size:13px;color:#666;min-height:18px"></div>
    <div id="cr-result"></div>
  </div>`;
}

async function crPreview() {
  const f = document.getElementById('cr-file').files[0];
  const status = document.getElementById('cr-status');
  const out = document.getElementById('cr-result');
  if (!f) { status.textContent = 'Please choose a mapping file first.'; return; }
  status.innerHTML = '<span style="color:#2563eb">Parsing sheet and running dry run…</span>';
  out.innerHTML = '';
  _crJob = null;
  try {
    const fd = new FormData();
    fd.append('file', f);
    fd.append('requester_id', currentUser.employee_id);
    fd.append('overwrite', document.getElementById('cr-overwrite').checked ? 'true' : 'false');
    const res = await fetch(API + '/category-remap/preview', { method: 'POST', body: fd });
    const d = await res.json();
    if (!res.ok) { status.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Preview failed') + '</span>'; return; }
    _crJob = d.job_id;
    status.innerHTML = '<span style="color:#166534">Dry run complete — nothing has been changed yet.</span>';
    out.innerHTML = crRenderResult(d, false);
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>';
  }
}

function crRenderResult(d, applied) {
  const cats = Object.keys(d.by_category || {}).sort();
  const catRows = cats.map(k => '<tr><td style="padding:4px 10px">' + _crEsc(k) + '</td><td style="padding:4px 10px;text-align:right">' + d.by_category[k] + '</td></tr>').join('');
  const sampleRows = (d.sample || []).map(s =>
    '<tr style="border-bottom:1px solid #f2f2f2"><td style="padding:4px 8px">' + _crEsc(s.barcode || '') + '</td><td style="padding:4px 8px">' + _crEsc(s.product || '') + '</td><td style="padding:4px 8px;color:#999">' + _crEsc(s.from) + '</td><td style="padding:4px 8px;font-weight:600;color:#166534">' + _crEsc(s.to) + '</td><td style="padding:4px 8px"><span style="font-size:11px;color:#666">' + (s.kind === 'overwrite' ? '✎ overwrite' : '＋ fill') + '</span></td></tr>'
  ).join('');
  const verb = applied ? 'Changed' : 'Would change';
  let html = '<div style="margin-top:18px">';
  html += '<div style="display:flex;gap:22px;flex-wrap:wrap;margin-bottom:14px">'
    + crStat('Mapping rows', d.mapping_rows != null ? d.mapping_rows : '—')
    + crStat('Matched rows', d.matched_rows)
    + crStat(verb, d.total, applied ? '#166534' : '#2563eb')
    + crStat('Fill blank', d.fill_missing)
    + crStat('Overwrite', d.overwrite)
    + crStat('Already correct', d.unchanged)
    + '</div>';
  if (cats.length) {
    html += '<h4 style="margin:10px 0 4px">By category</h4><table style="border-collapse:collapse;font-size:13px;border:1px solid #eee"><thead><tr style="border-bottom:2px solid #eee;background:#fafafa"><th style="text-align:left;padding:4px 10px">Category</th><th style="padding:4px 10px">Rows</th></tr></thead><tbody>' + catRows + '</tbody></table>';
  }
  if ((d.sample || []).length) {
    html += '<h4 style="margin:16px 0 4px">Sample (first ' + d.sample.length + ')</h4><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="text-align:left;border-bottom:2px solid #eee;color:#666"><th style="padding:4px 8px">Barcode</th><th style="padding:4px 8px">Product</th><th style="padding:4px 8px">From</th><th style="padding:4px 8px">To</th><th style="padding:4px 8px">Type</th></tr></thead><tbody>' + sampleRows + '</tbody></table></div>';
  }
  if (!applied) {
    if (d.total > 0) {
      html += '<div style="margin-top:18px"><button class="btn" style="background:#DC2626;color:#fff;font-weight:600" onclick="crApply()" data-testid="cr-apply-btn">Apply ' + d.total + ' change' + (d.total === 1 ? '' : 's') + '</button></div>';
    } else {
      html += '<p style="margin-top:16px;color:#166534" data-testid="cr-nothing">Nothing to change — all matched rows already have the correct category.' + (d.overwrite ? '' : ' Tick “overwrite” above if you also want to correct existing categories.') + '</p>';
    }
  } else {
    html += '<p style="margin-top:16px;color:#166534;font-weight:600" data-testid="cr-applied">✓ Applied. ' + d.total + ' row' + (d.total === 1 ? '' : 's') + ' updated.</p>';
  }
  html += '</div>';
  return html;
}

function crStat(label, val, color) {
  return '<div style="min-width:110px"><div style="font-size:22px;font-weight:700;color:' + (color || '#111') + '">' + (val != null ? val : 0) + '</div><div style="font-size:11px;color:#888;text-transform:uppercase;letter-spacing:.3px">' + label + '</div></div>';
}

async function crApply() {
  if (!_crJob) { return; }
  if (!confirm('Apply these category changes to the live sales data?\n\nThis writes to sales_invoices and cannot be auto-undone.')) return;
  const status = document.getElementById('cr-status');
  const out = document.getElementById('cr-result');
  status.innerHTML = '<span style="color:#2563eb">Applying changes…</span>';
  try {
    const res = await fetch(API + '/category-remap/apply', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_id: _crJob, requester_id: currentUser.employee_id, overwrite: document.getElementById('cr-overwrite').checked }),
    });
    const d = await res.json();
    if (!res.ok) { status.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Apply failed') + '</span>'; return; }
    _crJob = null;
    status.innerHTML = '<span style="color:#166534">Done.</span>';
    out.innerHTML = crRenderResult(d, true);
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>';
  }
}

function _crEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
