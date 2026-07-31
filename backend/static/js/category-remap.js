// Category Re-map / Correction (pt.67) — upload a Barcode/Product → Category
// sheet, dry-run preview, then apply to back-fill / correct sales categories.
let _crJob = null;

function crEnsureSpinnerStyle() {
  if (document.getElementById('nk-spinner-style')) return;
  const s = document.createElement('style');
  s.id = 'nk-spinner-style';
  s.textContent = '@keyframes nkspin{to{transform:rotate(360deg)}} .nk-spinner{display:inline-block;width:13px;height:13px;border:2px solid #e5e7eb;border-top-color:#2563eb;border-radius:50%;animation:nkspin .7s linear infinite;vertical-align:-2px;margin-right:6px}';
  document.head.appendChild(s);
}
const CR_LOADING = '<span class="nk-spinner"></span> Loading…';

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
  </div>
  <div class="card" style="max-width:920px;margin-top:20px">
    <h3 style="margin-top:0">Saved templates</h3>
    <p style="color:#888;font-size:12px;margin-top:0">Re-run a saved Barcode/Product → Category mapping without re-uploading. “Use” runs a fresh dry-run you can then apply.</p>
    <div id="cr-templates" style="font-size:13px;color:#666" data-testid="cr-templates">${CR_LOADING}</div>
  </div>
  <div class="card" style="max-width:920px;margin-top:20px">
    <h3 style="margin-top:0">Re-map history</h3>
    <div id="cr-history" style="font-size:13px;color:#666" data-testid="cr-history">${CR_LOADING}</div>
  </div>`;
  crEnsureSpinnerStyle();
  crLoadTemplates();
  crLoadHistory();
}

async function crLoadTemplates() {
  const el = document.getElementById('cr-templates');
  if (!el) return;
  // Instant render from cache (if any), then refresh in the background.
  if (window._crTemplates) el.innerHTML = crRenderTemplates(window._crTemplates);
  else el.innerHTML = CR_LOADING;
  try {
    const r = await fetch(API + '/category-remap/templates?requester_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (!r.ok) { if (!window._crTemplates) el.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Failed to load templates') + '</span>'; return; }
    window._crTemplates = d.templates || [];
    el.innerHTML = crRenderTemplates(window._crTemplates);
  } catch (e) { if (!window._crTemplates) el.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>'; }
}

function crRenderTemplates(tpls) {
  if (!tpls.length) return '<span style="color:#999">No saved templates yet. Preview a mapping above, then “Save template”.</span>';
  const rows = tpls.map(function (t, i) {
    const used = t.last_used_at ? new Date(t.last_used_at).toLocaleDateString('en-GB') : 'never';
    return '<tr style="border-bottom:1px solid #f2f2f2" data-testid="cr-tpl-row-' + i + '">'
      + '<td style="padding:6px 10px;font-weight:600">' + _crEsc(t.name || '') + '</td>'
      + '<td style="padding:6px 10px;color:#666">' + (t.barcode_keys || 0) + ' barcode / ' + (t.product_keys || 0) + ' product</td>'
      + '<td style="padding:6px 10px;color:#666">used ' + used + ' (' + (t.use_count || 0) + '×)</td>'
      + '<td style="padding:6px 10px;text-align:right;white-space:nowrap">'
      + '<button class="btn" style="padding:3px 12px;font-size:12px;background:#2563eb;color:#fff;font-weight:600" onclick="crUseTemplate(' + i + ')" data-testid="cr-use-tpl-' + i + '">Use</button> '
      + '<button class="btn" style="padding:3px 10px;font-size:12px;color:#c0392b;border:1px solid #f0b4ae" onclick="crDeleteTemplate(' + i + ')" data-testid="cr-del-tpl-' + i + '">Delete</button>'
      + '</td></tr>';
  }).join('');
  return '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="text-align:left;border-bottom:2px solid #eee;color:#666"><th style="padding:6px 10px">Name</th><th style="padding:6px 10px">Keys</th><th style="padding:6px 10px">Last used</th><th style="padding:6px 10px;text-align:right">Actions</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

async function crSaveTemplate() {
  const msg = document.getElementById('cr-tpl-msg');
  const name = (document.getElementById('cr-tpl-name').value || '').trim();
  if (!_crJob) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Run a preview first.</span>'; return; }
  if (!name) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Enter a name.</span>'; return; }
  try {
    const r = await fetch(API + '/category-remap/templates/save', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name, job_id: _crJob, requester_id: currentUser.employee_id }),
    });
    const d = await r.json();
    if (!r.ok) { if (msg) msg.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Save failed') + '</span>'; return; }
    if (msg) msg.innerHTML = '<span style="color:#166534">✓ ' + (d.updated ? 'Template updated' : 'Template saved') + '.</span>';
    crLoadTemplates();
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>'; }
}

async function crUseTemplate(i) {
  const t = (window._crTemplates || [])[i];
  if (!t) return;
  const status = document.getElementById('cr-status');
  const out = document.getElementById('cr-result');
  const overwrite = document.getElementById('cr-overwrite').checked;
  status.innerHTML = '<span style="color:#2563eb">Running dry run for template “' + _crEsc(t.name) + '”…</span>';
  out.innerHTML = '';
  _crJob = null;
  try {
    const r = await fetch(API + '/category-remap/templates/use', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_id: t.template_id, requester_id: currentUser.employee_id, overwrite: overwrite }),
    });
    const d = await r.json();
    if (!r.ok) { status.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Failed') + '</span>'; return; }
    _crJob = d.job_id;
    status.innerHTML = '<span style="color:#166534">Dry run from template “' + _crEsc(t.name) + '” — nothing changed yet.</span>';
    out.innerHTML = crRenderResult(d, false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } catch (e) { status.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>'; }
}

async function crDeleteTemplate(i) {
  const t = (window._crTemplates || [])[i];
  if (!t) return;
  if (!confirm('Delete template “' + t.name + '”?')) return;
  try {
    const r = await fetch(API + '/category-remap/templates/delete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_id: t.template_id, requester_id: currentUser.employee_id }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Delete failed'); return; }
    crLoadTemplates();
  } catch (e) { alert('Error: ' + e); }
}

async function crLoadHistory() {
  const el = document.getElementById('cr-history');
  if (!el) return;
  if (window._crHistory) el.innerHTML = crRenderHistory(window._crHistory);
  else el.innerHTML = CR_LOADING;
  try {
    const r = await fetch(API + '/category-remap/history?requester_id=' + encodeURIComponent(currentUser.employee_id));
    const d = await r.json();
    if (!r.ok) { if (!window._crHistory) el.innerHTML = '<span style="color:#DC2626">' + (d.detail || 'Failed to load history') + '</span>'; return; }
    window._crHistory = d.jobs || [];
    el.innerHTML = crRenderHistory(window._crHistory);
  } catch (e) { if (!window._crHistory) el.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>'; }
}

function crRenderHistory(jobs) {
  if (!jobs.length) return '<span style="color:#999">No category re-maps applied yet.</span>';
  const rows = jobs.map(function (j, i) {
    const when = j.applied_at ? new Date(j.applied_at).toLocaleString('en-GB') : '';
    const status = j.undone
      ? '<span style="color:#999">↩ Undone</span>'
      : (j.can_undo
          ? '<button class="btn" style="padding:3px 10px;font-size:12px;color:#c0392b;border:1px solid #f0b4ae" onclick="crUndo(' + i + ')" data-testid="cr-undo-btn">↩ Undo</button>'
          : '<span style="color:#166534">Applied</span>');
    return '<tr style="border-bottom:1px solid #f2f2f2">'
      + '<td style="padding:6px 10px">' + _crEsc(j.file_name || '') + '</td>'
      + '<td style="padding:6px 10px">' + _crEsc(j.applied_by || '') + '</td>'
      + '<td style="padding:6px 10px;color:#666">' + when + '</td>'
      + '<td style="padding:6px 10px;text-align:right;font-weight:600">' + (j.rows_changed || 0) + '</td>'
      + '<td style="padding:6px 10px">' + (j.applied_overwrite ? 'overwrite' : 'fill') + '</td>'
      + '<td style="padding:6px 10px">' + status + '</td></tr>';
  }).join('');
  return '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="text-align:left;border-bottom:2px solid #eee;color:#666"><th style="padding:6px 10px">File</th><th style="padding:6px 10px">By</th><th style="padding:6px 10px">When</th><th style="padding:6px 10px;text-align:right">Rows</th><th style="padding:6px 10px">Mode</th><th style="padding:6px 10px">Status</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

async function crUndo(i) {
  const j = (window._crHistory || [])[i];
  if (!j) return;
  if (!confirm('Undo this re-map (' + (j.file_name || '') + ')?\n\nEvery row it changed will be set back to its previous category.')) return;
  try {
    const r = await fetch(API + '/category-remap/undo', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_id: j.job_id, requester_id: currentUser.employee_id }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || 'Undo failed'); return; }
    alert('Undo complete — ' + d.restored + ' row(s) restored to their previous category.');
    crLoadHistory();
  } catch (e) { alert('Undo error: ' + e); }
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
    + crStat('Mapping rows', (d.mapping_rows != null && d.mapping_rows >= 0) ? d.mapping_rows : '—')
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
    html += '<div style="margin-top:16px;padding-top:14px;border-top:1px dashed #e5e7eb;display:flex;gap:8px;align-items:center;flex-wrap:wrap">'
      + '<span style="font-size:13px;color:#666">💾 Save this mapping as a template:</span>'
      + '<input id="cr-tpl-name" placeholder="e.g. Q3 Barcode → Category" style="padding:6px 10px;border:1px solid #ccc;border-radius:8px;min-width:240px" data-testid="cr-tpl-name" />'
      + '<button class="btn" style="font-weight:600" onclick="crSaveTemplate()" data-testid="cr-save-tpl-btn">Save template</button>'
      + '<span id="cr-tpl-msg" style="font-size:12px"></span></div>';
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
    crLoadHistory();
  } catch (e) {
    status.innerHTML = '<span style="color:#DC2626">Error: ' + e + '</span>';
  }
}

function _crEsc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
