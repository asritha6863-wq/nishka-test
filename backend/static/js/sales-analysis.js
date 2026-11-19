/* global API, currentUser, fmtDate, fmtDateTime, navigate, Chart */
/* ===================================================================
   Sales Analysis - Excel Upload & Analytics (Admin Portal)
   Upload JewelStep Excel exports monthly, data accumulates in DB.
   Filter by date range and branch. View store performance and salesperson breakdown.
   =================================================================== */

let _salesData = null;
let _dateRange = null;
let _branches = [];
let _saLastReport = {};
let _gpExclusions = null;
let _saFilters = {};
let _saCapGold = true;
let _gpPreview = null;
let _gpModalBranch = '';
let _gpTypeFilter = 'all';
let _gpSliderTimer = null;

async function renderSalesAnalysis(c) {
  c.innerHTML = '<div class="card"><h3>Loading Sales Analysis...</h3></div>';
  await _saLoadPublishManagers();

  // Fetch available date range and branches
  try {
    const [drRes, brRes] = await Promise.all([
      fetch(API + '/excel-upload/date-range'),
      fetch(API + '/excel-upload/branches')
    ]);
    if (drRes.ok) _dateRange = await drRes.json();
    if (brRes.ok) {
      const brData = await brRes.json();
      _branches = brData.branches || [];
    }
  } catch(e) { console.error('Init error:', e); }

  let html = '<div class="card">';
  html += '<h3 style="margin-bottom:4px;color:#1a1a2e;font-size:18px;font-weight:700" data-testid="sales-analysis-title">Sales Analysis</h3>';
  html += '<p style="color:#666;font-size:13px;margin-bottom:18px">Upload JewelStep Excel exports monthly. Data accumulates automatically &mdash; duplicates are skipped.</p>';

  html += '<div id="gold-rates-banner"></div>';  // pt.550 — today's gold rates (24K / 22K / 18K / 14K)
  // Upload section
  html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">';

  // Gold Upload
  html += '<div style="background:#fffbeb;border:2px dashed #D4A017;border-radius:10px;padding:18px;text-align:center" data-testid="gold-upload-zone">';
  html += '<div style="font-size:28px;margin-bottom:6px;color:#D4A017"><i class="fa fa-file-excel-o"></i></div>';
  html += '<div style="font-weight:700;color:#92400e;margin-bottom:4px">Gold Sales Data</div>';
  html += '<div style="font-size:12px;color:#a16207;margin-bottom:10px">Upload Gold_Sales_Analysis.xlsx</div>';
  html += '<input type="file" id="gold-excel-file" accept=".xlsx,.xls" style="display:none" onchange="handleSalesUpload(\'gold\')">';
  html += '<button onclick="document.getElementById(\'gold-excel-file\').click()" data-testid="gold-upload-btn" style="padding:8px 20px;background:#D4A017;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Upload Gold Excel</button>';
  html += '<div id="gold-upload-status" style="margin-top:8px;font-size:12px;color:#666"></div>';
  html += '</div>';

  // Diamond Upload
  html += '<div style="background:#eff6ff;border:2px dashed #4FC3F7;border-radius:10px;padding:18px;text-align:center" data-testid="diamond-upload-zone">';
  html += '<div style="font-size:28px;margin-bottom:6px;color:#4FC3F7"><i class="fa fa-file-excel-o"></i></div>';
  html += '<div style="font-weight:700;color:#1e40af;margin-bottom:4px">Diamond & Stone Data</div>';
  html += '<div style="font-size:12px;color:#3b82f6;margin-bottom:10px">Upload Diamond_And_Stone_Sales_Analysis.xlsx</div>';
  html += '<input type="file" id="diamond-excel-file" accept=".xlsx,.xls" style="display:none" onchange="handleSalesUpload(\'diamond\')">';
  html += '<button onclick="document.getElementById(\'diamond-excel-file\').click()" data-testid="diamond-upload-btn" style="padding:8px 20px;background:#4FC3F7;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Upload Diamond/Stone Excel</button>';
  html += '<div id="diamond-upload-status" style="margin-top:8px;font-size:12px;color:#666"></div>';
  html += '</div>';
  html += '</div>';

  // Date range info
  const hasData = _dateRange && _dateRange.total_records > 0;
  if (hasData) {
    // Format the max_date for display (e.g., "31/03/2026")
    const maxDateParts = (_dateRange.max_date || '').split('-');
    const lastDateFormatted = maxDateParts.length === 3 ? `${maxDateParts[2]}/${maxDateParts[1]}/${maxDateParts[0]}` : _dateRange.max_date;
    html += `<div style="background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:10px 14px;margin-bottom:16px;font-size:13px;color:#0369a1">`;
    html += `<i class="fa fa-database" style="margin-right:6px"></i>`;
    html += `<strong>${_dateRange.total_records.toLocaleString()}</strong> records in database`;
    html += ` &bull; Date range: <strong>${fmtDate(_dateRange.min_date)}</strong> to <strong>${fmtDate(_dateRange.max_date)}</strong>`;
    html += ` &bull; <strong>${_dateRange.branches.length}</strong> branches`;
    html += ` &bull; <span style="color:#C04365;font-weight:700"><i class="fa fa-calendar-check-o" style="margin-right:3px"></i>Data till ${lastDateFormatted}</span>`;
    html += `</div>`;
  }

  // Filter bar
  html += '<div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:16px;padding:14px;background:#f8f9fa;border-radius:8px;border:1px solid #e9ecef">';

  // From date - default to latest data date
  const defaultFrom = _dateRange?.max_date || '2026-01-01';
  const defaultTo = _dateRange?.max_date || '2026-12-31';
  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">FROM DATE</label>';
  html += `${dmyDate('sa-from-date', defaultFrom, {testid:'sa-from-date', style:'padding:7px 10px;padding-right:32px;border:1px solid #ccc;border-radius:6px;font-size:13px'})}</div>`;

  // To date
  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">TO DATE</label>';
  html += `${dmyDate('sa-to-date', defaultTo, {testid:'sa-to-date', style:'padding:7px 10px;padding-right:32px;border:1px solid #ccc;border-radius:6px;font-size:13px'})}</div>`;

  // Branch filter
  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH</label>';
  html += '<select id="sa-branch" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="sa-branch-filter">';
  html += '<option value="">All Branches</option>';
  _branches.forEach(b => {
    html += `<option value="${b}">${b}</option>`;
  });
  html += '</select></div>';

  // Article Type multi-select
  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">ARTICLE TYPE</label>';
  html += '<div id="sa-article-wrap" style="position:relative">';
  html += '<button id="sa-article-btn" onclick="toggleArticleDropdown()" type="button" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px;background:#fff;cursor:pointer;min-width:130px;text-align:left;display:flex;justify-content:space-between;align-items:center" data-testid="sa-article-filter">';
  html += '<span id="sa-article-label">All Articles</span> <i class="fa fa-caret-down" style="margin-left:6px;color:#888"></i></button>';
  html += '<div id="sa-article-dropdown" style="display:none;position:absolute;top:100%;left:0;background:#fff;border:1px solid #ccc;border-radius:6px;box-shadow:0 4px 12px rgba(0,0,0,0.15);z-index:100;min-width:160px;padding:6px 0;margin-top:2px">';
  const articleOpts = [
    {val:'', label:'All Articles', color:'#555'},
    {val:'GJW', label:'GJW - Gold Jewellery', color:'#92400e'},
    {val:'GCGB', label:'GCGB - Gold Coins/Bars', color:'#E65100'},
    {val:'DJW', label:'DJW - Diamond', color:'#1565C0'},
    {val:'PRJW', label:'PRJW - Precious', color:'#880E4F'},
    {val:'UDJW', label:'UDJW - Uncut Diamond', color:'#6A1B9A'},
    {val:'PTJW', label:'PTJW - Platinum', color:'#546E7A'},
    {val:'SJW', label:'SJW - Silver Jewellery', color:'#475569'},
    {val:'SCSB', label:'SCSB - Silver Coins/Bullion', color:'#334155'}
  ];
  articleOpts.forEach(a => {
    if (a.val === '') {
      html += `<label style="display:flex;align-items:center;padding:5px 12px;cursor:pointer;font-size:12px;color:${a.color}" data-testid="article-opt-all">`;
      html += `<input type="checkbox" id="sa-article-all" checked onchange="handleArticleAll()" style="margin-right:8px"> ${a.label}</label>`;
    } else {
      html += `<label style="display:flex;align-items:center;padding:5px 12px;cursor:pointer;font-size:12px;color:${a.color}" data-testid="article-opt-${a.val.toLowerCase()}">`;
      html += `<input type="checkbox" class="sa-article-cb" value="${a.val}" checked onchange="handleArticleCb()" style="margin-right:8px"> ${a.label}</label>`;
    }
  });
  html += '</div></div></div>';

  // View mode
  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">VIEW</label>';
  html += '<select id="sa-view" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="sa-view-select">';
  html += '<option value="overview">Overview</option>';
  html += '<option value="branch">Branch Comparison</option>';
  html += '<option value="salesperson" selected>By Salesperson</option>';
  html += '</select></div>';

  // Load button
  html += '<div><button onclick="loadSalesAnalysis()" data-testid="sa-load-btn" style="padding:8px 20px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600"><i class="fa fa-search" style="margin-right:6px"></i>Load Data</button></div>';
  html += '</div>';

  // Summary cards
  html += '<div id="sa-summary" style="display:none;margin-bottom:16px"></div>';

  // Monthly Trends Chart
  html += '<div id="sa-trends-chart" style="display:none;margin-bottom:20px;background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:16px">';
  html += '<h4 style="margin:0 0 12px;font-size:15px;font-weight:700;color:#1a1a2e"><i class="fa fa-line-chart" style="color:#4FC3F7;margin-right:6px"></i>Monthly Trends</h4>';
  html += '<canvas id="trends-canvas" height="100"></canvas>';
  html += '</div>';

  // Results area
  html += '<div id="sa-results"></div>';

  // Upload history
  html += '<div id="sa-upload-history" style="margin-top:24px"></div>';
  // pt.252 — cost-missing gold rows (Finance fix-up)
  html += '<div id="sa-zero-cost" style="margin-top:24px"></div>';
  // pt.359 — profit-warning alert settings (GP managers / HR only; card hides itself otherwise)
  html += '<div id="sa-gp-alerts"></div>';

  html += '</div>';
  c.innerHTML = html;
  if (typeof goldRatesBanner === 'function') goldRatesBanner();  // pt.550

  // pt.359 — alert card first so its request is not queued behind the heavy analysis loads
  if (typeof renderGpFlagAlertsCard === 'function') renderGpFlagAlertsCard('sa-gp-alerts');
  // Auto-load if data exists
  if (hasData) {
    loadSalesAnalysis();
  }
  loadSalesUploadHistory();
  if (typeof zcRenderPanel === 'function') zcRenderPanel('sa-zero-cost');
}


// v213.134 — Pre-flight validation. On file select, parse the Excel via the
// READ-ONLY /excel-upload/validate endpoint (no DB write, works in preview)
// and show a data-quality report BEFORE the user commits the save.
function _saEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
  });
}

async function handleSalesUpload(type, mapping) {
  const fileInput = document.getElementById(type === 'gold' ? 'gold-excel-file' : 'diamond-excel-file');
  const statusDiv = document.getElementById(type + '-upload-status');
  const file = fileInput.files[0];
  if (!file) return;

  statusDiv.innerHTML = '<span style="color:#4361ee">Checking file... <i class="fa fa-spinner fa-spin"></i></span>';
  const formData = new FormData();
  formData.append('file', file);
  if (mapping) formData.append('mapping', mapping);
  try {
    const res = await fetch(API + '/excel-upload/validate', { method: 'POST', body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Validation failed' }));
      throw new Error(err.detail || 'Validation failed');
    }
    const report = await res.json();
    renderValidationReport(type, report, statusDiv);
  } catch (e) {
    statusDiv.innerHTML = `<span style="color:#e76f51"><i class="fa fa-exclamation-circle"></i> ${_saEsc(e.message)}</span>`;
  }
}

// pt.282 — column-mapping table for sheets without a usable header row. Every
// column shows what it was read as (with sample values) and can be corrected
// via a dropdown; the Save button posts the (possibly adjusted) mapping.
function _saConfBadge(c) {
  if (c.source === 'unassigned') return '<span style="color:#9ca3af;font-size:10px">not used</span>';
  if (c.source === 'header') return '<span style="color:#1d4ed8;font-size:10px;font-weight:600">heading</span>';
  if (c.source === 'remembered') return '<span style="color:#7c3aed;font-size:10px;font-weight:600">remembered</span>';
  if (c.source === 'user') return '<span style="color:#0f766e;font-size:10px;font-weight:600">confirmed</span>';
  const pct = Math.round((c.confidence || 0) * 100);
  const col = pct >= 80 ? '#15803d' : (pct >= 50 ? '#b45309' : '#b91c1c');
  return '<span style="color:' + col + ';font-size:10px;font-weight:700" data-testid="sa-map-conf-' + c.col + '">' + pct + '% sure</span>';
}

function _saMappingHtml(type, ci) {
  const opts = ci.field_options || [];
  const low = ci.overall === 'low';
  const modeTxt = ci.mode === 'partial_headers' ? 'The heading row is missing some key columns' : 'This file has no heading row';
  let html = '<div data-testid="' + type + '-column-mapping" style="margin-top:10px;border:1px solid ' + (low ? '#f59e0b' : '#a7f3d0') + ';background:' + (low ? '#fffbeb' : '#f0fdf4') + ';border-radius:8px;padding:10px">';
  html += '<div style="font-size:12px;font-weight:700;color:' + (low ? '#92400e' : '#065f46') + '">' + (low ? '&#9888; ' : '&#10003; ') + modeTxt + ' &mdash; columns were read from their values';
  if (ci.remembered) html += ' <span style="font-weight:500;color:#6d28d9">(layout remembered from ' + _saEsc(ci.remembered.saved_by || 'an earlier upload') + ')</span>';
  html += '</div>';
  if (low) {
    html += '<div style="font-size:11px;color:#92400e;margin-top:3px" data-testid="' + type + '-mapping-low-note">Please check the columns marked in amber/red' + ((ci.missing_critical_labels || []).length ? ' and pick the column for: <b>' + ci.missing_critical_labels.map(_saEsc).join(', ') + '</b>' : '') + ', then press <b>Looks right &rarr; Save</b>.</div>';
  } else {
    html += '<div style="font-size:11px;color:#065f46;margin-top:3px">All key columns were identified with confidence. Review below if you like &mdash; the mapping is remembered for the next file with this layout.</div>';
  }
  html += '<details ' + (low ? 'open' : '') + ' style="margin-top:6px"><summary style="cursor:pointer;font-size:11px;font-weight:600;color:#475569">Column mapping (' + (ci.columns || []).filter(function (c) { return c.field; }).length + ' of ' + (ci.ncols || 0) + ' columns used)</summary>';
  html += '<table style="margin-top:6px;font-size:11px;border-collapse:collapse;width:100%"><tr style="color:#64748b"><th style="text-align:left;padding:2px 6px">Col</th><th style="text-align:left;padding:2px 6px">Sample values</th><th style="text-align:left;padding:2px 6px">Read as</th><th style="text-align:left;padding:2px 6px"></th></tr>';
  (ci.columns || []).forEach(function (c) {
    const isLow = c.field && c.source === 'inferred' && (c.confidence || 0) < 0.8;
    html += '<tr style="' + (isLow ? 'background:#fef3c7' : '') + '" data-testid="sa-map-row-' + c.col + '">';
    html += '<td style="padding:3px 6px;font-weight:700;color:#334155">' + c.col + (c.label ? '<div style="font-weight:400;color:#94a3b8">' + _saEsc(c.label) + '</div>' : '') + '</td>';
    html += '<td style="padding:3px 6px;color:#475569;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + (c.samples || []).map(_saEsc).join(' &bull; ') + '</td>';
    html += '<td style="padding:3px 6px"><select class="sa-map-sel" data-idx="' + c.index + '" data-testid="sa-map-sel-' + c.col + '" onchange="_saMappingChanged(\'' + type + '\')" style="font-size:11px;padding:3px 6px;border:1px solid #cbd5e1;border-radius:5px;max-width:190px"><option value="">(not used)</option>';
    opts.forEach(function (o) { html += '<option value="' + o.value + '"' + (o.value === c.field ? ' selected' : '') + '>' + _saEsc(o.label) + '</option>'; });
    html += '</select></td><td style="padding:3px 6px">' + _saConfBadge(c) + '</td></tr>';
  });
  html += '</table>';
  html += '<div style="margin-top:6px"><button type="button" onclick="_saRecheckMapping(\'' + type + '\')" data-testid="' + type + '-mapping-recheck" style="padding:4px 10px;background:#fff;color:#334155;border:1px solid #cbd5e1;border-radius:5px;cursor:pointer;font-size:11px">Re-check with this mapping</button></div>';
  html += '</details></div>';
  return html;
}

function _saCollectMapping(type) {
  const report = _saLastReport[type];
  if (!report || !report.column_inference || !report.column_inference.used) return null;
  const host = document.getElementById(type + '-upload-status');
  const map = {};
  (host ? host.querySelectorAll('.sa-map-sel') : []).forEach(function (sel) { map[sel.getAttribute('data-idx')] = sel.value; });
  return map;
}

function _saMissingCritical(type) {
  const map = _saCollectMapping(type) || {};
  const chosen = Object.keys(map).map(function (k) { return map[k]; });
  return ['branch', 'date', 'invoice_no', 'sales_amount', 'gross_wt', 'sales_person'].filter(function (f) { return chosen.indexOf(f) < 0; });
}

function _saMappingChanged(type) {
  const btn = document.querySelector('[data-testid="' + type + '-confirm-upload-btn"]');
  const missing = _saMissingCritical(type);
  const labels = { branch: 'Branch', date: 'Date', invoice_no: 'Invoice No', sales_amount: 'Sales Amount', gross_wt: 'Gross Wt', sales_person: 'Sales Person' };
  const note = document.getElementById(type + '-mapping-missing');
  if (note) note.innerHTML = missing.length ? '&#9888; Still needed: <b>' + missing.map(function (f) { return labels[f]; }).join(', ') + '</b>' : '';
  if (btn) { btn.disabled = missing.length > 0; btn.style.opacity = missing.length ? '0.5' : '1'; }
}

function _saRecheckMapping(type) {
  const map = _saCollectMapping(type);
  if (map) handleSalesUpload(type, JSON.stringify(map));
}

function renderValidationReport(type, report, statusDiv) {
  const ci = report.column_inference && report.column_inference.used ? report.column_inference : null;
  if (report.has_blocking && !ci) {
    statusDiv.innerHTML = '<span style="color:#e76f51"><i class="fa fa-exclamation-circle"></i> No valid rows found in this file &mdash; nothing to upload. Check that the Branch column has values.</span>';
    return;
  }
  const s = report.summary || {};
  const dr = s.date_range || {};
  _saLastReport[type] = report;
  const needsConfirm = !!(ci && (report.needs_confirmation || ci.overall === 'low'));
  let html = '<div style="text-align:left;border:1px solid #e0e0e0;border-radius:8px;padding:12px;margin-top:8px;background:#fff" data-testid="' + type + '-validation-report">';
  html += '<div style="font-weight:700;color:#1a1a2e;font-size:13px"><i class="fa fa-clipboard-list" style="color:#2d6a4f;margin-right:6px"></i>Pre-flight check &mdash; ' + (s.valid_rows || 0) + ' rows ready to save';
  if (dr.from_ddmm && dr.to_ddmm) html += ' <span style="font-weight:400;color:#666">(' + dr.from_ddmm + ' &ndash; ' + dr.to_ddmm + ')</span>';
  html += '</div>';
  html += '<div style="font-size:11px;color:#666;margin-top:2px">' + ((s.branches || []).length) + ' branch(es) &bull; ' + (s.returns || 0) + ' return(s)</div>';
  if (ci) html += _saMappingHtml(type, ci);

  const issues = report.issues || [];
  if (issues.length) {
    html += '<ul style="margin:8px 0 0;padding-left:18px;font-size:12px;line-height:1.5">';
    issues.forEach(function (it) {
      const isWarn = it.severity === 'warning';
      const color = isWarn ? '#b45309' : '#6b7280';
      const icon = isWarn ? '&#9888;' : '&#8505;';
      let li = '<li style="color:' + color + ';margin-bottom:3px">' + icon + ' <b>' + it.count + '</b> ' + _saEsc(it.label);
      if (it.samples && it.samples.length) {
        const ex = it.samples.map(function (sm) {
          let t = 'row ' + sm.row;
          if (sm.value !== undefined) t += ' ("' + _saEsc(sm.value) + '")';
          else if (sm.pcs !== undefined) t += ' (' + sm.pcs + ' pcs)';
          else if (sm.gp_pct !== undefined) t += ' (' + sm.gp_pct + '% GP)';
          else if (sm.profit !== undefined) t += ' (profit ' + sm.profit + ')';
          if (sm.invoice) t += ' inv ' + _saEsc(sm.invoice);
          return t;
        }).join(', ');
        li += ' <span style="color:#9ca3af">(e.g. ' + ex + (it.count > it.samples.length ? '&hellip;' : '') + ')</span>';
      }
      li += '</li>';
      html += li;
    });
    html += '</ul>';
  } else {
    html += '<div style="color:#2d6a4f;font-size:12px;margin-top:6px"><i class="fa fa-check-circle"></i> No data-quality issues detected.</div>';
  }

  html += '<div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">';
  const saveLabel = needsConfirm ? 'Looks right &rarr; Save ' + (s.valid_rows || 0) + ' rows' : 'Save ' + (s.valid_rows || 0) + ' rows &rarr;';
  const saveBg = needsConfirm ? '#b45309' : '#2d6a4f';
  html += '<button onclick="confirmAndSave(\'' + type + '\')" data-testid="' + type + '-confirm-upload-btn" style="padding:7px 16px;background:' + saveBg + ';color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">' + saveLabel + '</button>';
  if (ci) html += '<span id="' + type + '-mapping-missing" data-testid="' + type + '-mapping-missing" style="font-size:11px;color:#b91c1c"></span>';
  if ((report.total_issue_rows || 0) > 0) {
    html += '<button onclick="downloadRejectedRows(\'' + type + '\')" data-testid="' + type + '-download-issues-btn" style="padding:7px 14px;background:#fff;color:#b45309;border:1px solid #f59e0b;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600"><i class="fa fa-download" style="margin-right:4px"></i>Download issues (CSV)</button>';
  }
  html += '<button onclick="cancelSalesUpload(\'' + type + '\')" data-testid="' + type + '-cancel-upload-btn" style="padding:7px 14px;background:#f3f4f6;color:#374151;border:1px solid #d1d5db;border-radius:6px;cursor:pointer;font-size:12px">Cancel</button>';
  html += '</div></div>';
  statusDiv.innerHTML = html;
  if (ci) _saMappingChanged(type);
}

// pt.111 — When the file has rows whose Profit exceeds 60% of the sale
// (a common source-data / parsing error), warn the user with a confirm
// dialog before committing — but still let them proceed forcefully.
function confirmAndSave(type) {
  const report = _saLastReport[type];
  const warnLines = [];
  if (report && Array.isArray(report.issues)) {
    const cnt = function (k) { const it = report.issues.find(function (i) { return i.key === k; }); return it ? (it.count || 0) : 0; };
    const hi = cnt('high_gp');
    const zc = cnt('zero_cost');
    const ns = cnt('missing_sales_person');
    if (ns > 0) warnLines.push('\u2022 ' + ns + ' row(s) have NO Sales Person \u2014 they will be saved as UNASSIGNED (not credited to anyone).');
    if (zc > 0) warnLines.push('\u2022 ' + zc + ' GOLD row(s) collected a Making/Stone charge but have ZERO cost \u2014 the profit is overstated (purchase cost likely missing from the sheet).');
    const _thr = (report && report.gp_thresholds) || {};
    const _warnPct = Math.round(Number(_thr.warn_gp_pct) || 60);
    const _capPct = Math.round(Number(_thr.auto_cap_gp_pct) || 85);
    if (hi > 0) warnLines.push('\u2022 ' + hi + ' row(s) have a Gross Profit above ' + _warnPct + '% of the sale (gold judged by its making + stone margin, diamond/stone by the Profit column) \u2014 usually a data/parse error. Rows above ' + _capPct + '% are auto-capped in GP reports until you review them in the upload\'s Profit warnings list.');
  }
  if (warnLines.length) {
    const msg = 'Please review before saving:\n\n' + warnLines.join('\n\n')
      + '\n\nClick Cancel to fix the source Excel and re-upload, or OK to proceed and save anyway.';
    if (!confirm(msg)) return;
  }
  // pt.282 — headerless sheet: post the (possibly corrected) column mapping with the save
  const map = _saCollectMapping(type);
  if (map) {
    const missing = _saMissingCritical(type);
    if (missing.length) { alert('Please pick the column for: ' + missing.join(', ') + ' before saving.'); return; }
    return doSalesUpload(type, JSON.stringify(map));
  }
  doSalesUpload(type);
}

// pt.212 — Today's 24K gold rate prompt (shown after a gold sales upload). Sets
// the GLOBAL default rate of the day used to value scrap fine-gold in AED.
async function _saPromptGoldRate() {
  let cur = 0, upd = '';
  try {
    const r = await fetch(API + '/sales-dashboard/stock-turn/gold-rate');
    if (r.ok) { const j = await r.json(); cur = j.rate_24k_aed_per_g || 0; upd = j.updated_at ? (' (last set ' + (typeof fmtDate === 'function' ? fmtDate(String(j.updated_at).slice(0, 10)) : String(j.updated_at).slice(0, 10)) + (j.updated_by ? ' by ' + j.updated_by : '') + ')') : ''; }
  } catch (e) { /* non-blocking */ }
  const old = document.getElementById('sa-gold-rate-dialog');
  if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'sa-gold-rate-dialog';
  ov.setAttribute('data-testid', 'sa-gold-rate-dialog');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:100000;display:flex;align-items:center;justify-content:center;padding:16px';
  ov.innerHTML = '<div style="background:#fff;border-radius:16px;max-width:420px;width:100%;padding:22px;box-sizing:border-box">'
    + '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><span style="width:34px;height:34px;border-radius:50%;background:#FEF3C7;display:inline-flex;align-items:center;justify-content:center;color:#B45309"><i class="fa fa-coins"></i></span><h3 style="margin:0;font-size:17px;color:#1A1A2E">Today\u2019s 24K gold rate</h3></div>'
    + '<p style="font-size:12px;color:#64748B;margin:0 0 14px;line-height:1.5">Enter the shop rate of the day for 24K gold (AED per gram). It values the estimated fine gold of every store\u2019s scrap. Each store can still set its own rate in Stock Turn.' + (upd ? ('<span style="color:#94A3B8">' + upd + '</span>') : '') + '</p>'
    + '<div style="display:flex;align-items:center;gap:8px;margin-bottom:16px"><span style="font-size:13px;font-weight:700;color:#9A3412">AED / g</span><input id="sa-gold-rate-input" data-testid="sa-gold-rate-input" type="number" min="0" step="0.01" value="' + (cur || '') + '" placeholder="e.g. 250" style="flex:1;padding:9px 11px;border:1px solid #FDBA74;border-radius:8px;font-size:14px" autofocus /></div>'
    + '<div style="display:flex;gap:8px;justify-content:flex-end">'
    + '<button onclick="document.getElementById(\'sa-gold-rate-dialog\').remove()" data-testid="sa-gold-rate-skip" style="padding:9px 16px;border:1px solid #E2E8F0;border-radius:8px;background:#fff;color:#475569;font-size:13px;font-weight:600;cursor:pointer">Skip</button>'
    + '<button onclick="_saSaveGoldRate()" data-testid="sa-gold-rate-save" style="padding:9px 18px;border:0;border-radius:8px;background:#B45309;color:#fff;font-size:13px;font-weight:700;cursor:pointer">Save rate</button>'
    + '</div></div>';
  document.body.appendChild(ov);
  const inp = document.getElementById('sa-gold-rate-input');
  if (inp) { inp.focus(); inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') _saSaveGoldRate(); }); }
}

async function _saSaveGoldRate() {
  const el = document.getElementById('sa-gold-rate-input');
  if (!el) return;
  const rate = parseFloat(el.value || '0') || 0;
  const uid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) ? currentUser.employee_id : 'SUPERADMIN';
  const btn = document.querySelector('[data-testid="sa-gold-rate-save"]');
  if (btn) { btn.disabled = true; btn.textContent = 'Saving...'; }
  try {
    const res = await fetch(API + '/sales-dashboard/stock-turn/gold-rate?rate_24k_aed_per_g=' + encodeURIComponent(rate) + '&updated_by=' + encodeURIComponent(uid), { method: 'PUT' });
    if (!res.ok) {
      let d = ''; try { const j = await res.json(); d = (j && j.detail) ? (typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)) : ''; } catch (e) { /* ignore */ }
      throw new Error(d || ('HTTP ' + res.status));
    }
    const dlg = document.getElementById('sa-gold-rate-dialog');
    if (dlg) dlg.remove();
    if (typeof showToast === 'function') showToast('24K gold rate saved: AED ' + rate + '/g', 'success');
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = 'Save rate'; }
    alert('Could not save the gold rate: ' + e.message);
  }
}

function cancelSalesUpload(type) {
  const fileInput = document.getElementById(type === 'gold' ? 'gold-excel-file' : 'diamond-excel-file');
  if (fileInput) fileInput.value = '';
  const statusDiv = document.getElementById(type + '-upload-status');
  if (statusDiv) statusDiv.innerHTML = '';
}

async function downloadRejectedRows(type) {
  const fileInput = document.getElementById(type === 'gold' ? 'gold-excel-file' : 'diamond-excel-file');
  const file = fileInput && fileInput.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file);
  const _map = _saCollectMapping(type);
  if (_map) fd.append('mapping', JSON.stringify(_map));
  try {
    const res = await fetch(API + '/excel-upload/rejected-rows-csv', { method: 'POST', body: fd });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Could not generate CSV' }));
      throw new Error(err.detail || 'Could not generate CSV');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = (file.name.replace(/\.[^.]+$/, '') || 'upload') + '_rejected_rows.csv';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    const statusDiv = document.getElementById(type + '-upload-status');
    if (statusDiv) statusDiv.insertAdjacentHTML('beforeend', '<div style="color:#e76f51;font-size:11px;margin-top:4px">' + _saEsc(e.message) + '</div>');
  }
}


// pt.116 — "What changed vs the last upload" recap. Renders new/dropped
// branches, date-coverage extension and row deltas so finance instantly sees
// what an import actually changed. Returns '' for a first-ever upload.
function _uploadDiffRecapHtml(df) {
  if (!df || df.is_first) return '';
  const d = df.date || {};
  const r = df.rows || {};
  const chips = [];

  // Row delta chip.
  if (r.prev_total_rows != null && r.total_rows_delta != null) {
    const dv = r.total_rows_delta;
    const arrow = dv > 0 ? '&#9650;' : (dv < 0 ? '&#9660;' : '');
    const col = dv > 0 ? '#15803d' : (dv < 0 ? '#b45309' : '#64748b');
    chips.push(
      `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#f1f5f9;border-radius:6px;font-size:11px">` +
      `Rows: <strong>${r.prev_total_rows}</strong> &rarr; <strong>${r.total_rows}</strong> ` +
      `<span style="color:${col};font-weight:700">${arrow}${dv !== 0 ? Math.abs(dv) : ''}</span></span>`
    );
  }
  chips.push(
    `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#ecfdf5;border-radius:6px;font-size:11px;color:#166534">` +
    `${r.new_rows_inserted || 0} new saved${r.duplicates_skipped ? ' &bull; ' + r.duplicates_skipped + ' dup' : ''}</span>`
  );

  // Date-coverage chip.
  if (d.extends_new) {
    chips.push(
      `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#eff6ff;border-radius:6px;font-size:11px;color:#1d4ed8">` +
      `Coverage +${d.extends_days} day${d.extends_days === 1 ? '' : 's'} &rarr; ${d.to_ddmm} <span style="color:#94a3b8">(was ${d.prev_to_ddmm})</span></span>`
    );
  } else if (d.extends_days === 0) {
    chips.push(
      `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#f8fafc;border-radius:6px;font-size:11px;color:#64748b">` +
      `Same latest date ${d.to_ddmm}</span>`
    );
  } else if (d.extends_days != null && d.extends_days < 0) {
    chips.push(
      `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#fef2f2;border-radius:6px;font-size:11px;color:#b91c1c">` +
      `Older data (latest ${d.to_ddmm}, last import reached ${d.prev_to_ddmm})</span>`
    );
  }

  // Branch change chips.
  (df.new_branches || []).forEach(b => {
    chips.push(`<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#dcfce7;border-radius:6px;font-size:11px;color:#166534">+ ${_saEsc(b)}</span>`);
  });
  (df.missing_branches || []).forEach(b => {
    chips.push(`<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;background:#fef3c7;border-radius:6px;font-size:11px;color:#92400e">${_saEsc(b)} not in this file</span>`);
  });

  const prevNote = df.prev_file_name
    ? `<div style="font-size:10px;color:#94a3b8;margin-top:4px">Compared with last import: ${_saEsc(df.prev_file_name)}</div>` : '';

  return `<div data-testid="upload-diff-recap" style="margin-top:10px;padding:10px 12px;background:#fff;border:1px solid #e2e8f0;border-left:3px solid #4361ee;border-radius:6px">` +
    `<div style="font-size:11px;font-weight:700;color:#334155;margin-bottom:6px"><i class="fa fa-exchange-alt"></i> What changed vs last upload</div>` +
    `<div>${chips.join('')}</div>${prevNote}</div>`;
}

// pt.116 — compact one-line "vs last" summary shown under the file name in the
// Upload History table (mirrors the mobile audit view).
function _uploadDiffMiniHtml(df) {
  if (!df || df.is_first) {
    if (df && df.is_first) return `<div style="font-size:10px;color:#94a3b8;margin-top:2px">First import of this type</div>`;
    return '';
  }
  const d = df.date || {};
  const r = df.rows || {};
  const parts = [];
  if (r.prev_total_rows != null && r.total_rows_delta != null && r.total_rows_delta !== 0) {
    const up = r.total_rows_delta > 0;
    parts.push(`<span style="color:${up ? '#15803d' : '#b45309'};font-weight:600">${up ? '&#9650;' : '&#9660;'}${Math.abs(r.total_rows_delta)} rows</span>`);
  }
  if (d.extends_new && d.extends_days) {
    parts.push(`<span style="color:#1d4ed8">+${d.extends_days}d &rarr; ${d.to_ddmm}</span>`);
  }
  (df.new_branches || []).forEach(b => parts.push(`<span style="color:#166534">+${_saEsc(b)}</span>`));
  (df.missing_branches || []).forEach(b => parts.push(`<span style="color:#92400e">-${_saEsc(b)}</span>`));
  if (parts.length === 0) return '';
  return `<div style="font-size:10px;color:#94a3b8;margin-top:2px">vs last: ${parts.join(' &bull; ')}</div>`;
}



async function doSalesUpload(type, mapping) {
  const fileInput = document.getElementById(type === 'gold' ? 'gold-excel-file' : 'diamond-excel-file');
  const statusDiv = document.getElementById(type + '-upload-status');
  const file = fileInput.files[0];
  if (!file) return;

  statusDiv.innerHTML = '<span style="color:#4361ee">Uploading &amp; saving... <i class="fa fa-spinner fa-spin"></i></span><div style="font-size:11px;color:#94a3b8;margin-top:4px">Fix Everything runs automatically once the rows are saved.</div>';

  const formData = new FormData();
  formData.append('file', file);
  if (mapping) formData.append('mapping', mapping);

  try {
    // v212.5 (18/05/2026): historic bug — the line used a typo'd global
    // which was never set anywhere in the portal, so every upload silently
    // fell back to 'SUPERADMIN' regardless of who was logged in. Use the
    // canonical `currentUser` global (defined in portal.html line 269)
    // and fall back to the employee_id only when a real session is
    // unavailable.
    const user = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id)
      ? currentUser.employee_id
      : 'SUPERADMIN';
    const res = await fetch(API + '/excel-upload/upload?created_by=' + encodeURIComponent(user), {
      method: 'POST',
      body: formData
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({detail:'Upload failed'}));
      throw new Error(err.detail || 'Upload failed');
    }

    const data = await res.json();

    // pt.282 — the server could not identify every column with confidence: show the
    // mapping table (nothing was saved) so the user can confirm before saving.
    if (data.needs_confirmation) {
      _saLastReport[type] = { column_inference: data.column_inference, needs_confirmation: true, summary: {}, issues: [] };
      renderValidationReport(type, _saLastReport[type], statusDiv);
      return;
    }

    let msg = `<span style="color:#2d6a4f;font-weight:600">`;
    msg += `<i class="fa fa-check-circle"></i> ${data.new_rows_inserted} new rows saved`;
    if (data.duplicates_skipped > 0) {
      msg += ` &bull; ${data.duplicates_skipped} duplicates skipped`;
    }
    if (data.date_range.from && data.date_range.to) {
      // v213.20 (19/05/2026): Use shared fmtDate helper — DD/MM/YYYY
      // everywhere (DEV_CONVENTIONS.md rule #1). Was rendering ISO
      // (`2026-01-01 to 2026-05-18`) on the upload success message.
      msg += `<br><span style="font-weight:400;font-size:11px">Date range: ${fmtDate(data.date_range.from)} to ${fmtDate(data.date_range.to)}</span>`;
    }
    msg += '</span>';
    statusDiv.innerHTML = msg;
    if (typeof goldRatesAfterUpload === 'function') goldRatesAfterUpload();  // pt.550 — the day's gold rates box

    // pt.319 — rows of this upload auto-capped by the implausible-GP guard → review list
    const gf = data.gp_flags || {};
    if ((gf.open || 0) > 0 && data.upload_batch_id) {
      const _fn = String(data.file_name || '').replace(/'/g, "\\'");
      statusDiv.innerHTML += '<div data-testid="' + type + '-gp-flags-note" style="margin-top:6px;font-size:12px;color:#c1121f;font-weight:600"><i class="fa fa-exclamation-triangle"></i> '
        + gf.open + ' row' + (gf.open === 1 ? '' : 's') + ' with GP above the auto-cap % ' + (gf.open === 1 ? 'is' : 'are') + ' not counted in GP reports yet &mdash; '
        + '<button onclick="gpFlagsOpenModal(\'' + _saEsc(data.upload_batch_id) + '\',\'' + _fn + '\')" data-testid="' + type + '-gp-flags-review" style="background:#c1121f;color:#fff;border:none;padding:3px 10px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:700">Review profit warnings</button></div>';
    }

    // pt.282 — Fix Everything ran automatically on the server.
    const fx = data.auto_fix || {};
    if (fx.ran) {
      const n = fx.total_fixed || 0;
      statusDiv.innerHTML += '<div data-testid="' + type + '-auto-fix-note" style="margin-top:6px;font-size:12px;color:#1565C0;font-weight:600"><i class="fa fa-wrench"></i> Fix Everything ran automatically &mdash; '
        + (n ? (n + ' fix' + (n === 1 ? '' : 'es') + ' applied') : 'nothing needed fixing') + ' <span style="color:#94a3b8;font-weight:400">(' + (fx.seconds != null ? fx.seconds + 's' : '') + ')</span></div>';
    } else if (fx.error) {
      statusDiv.innerHTML += '<div data-testid="' + type + '-auto-fix-note" style="margin-top:6px;font-size:12px;color:#b45309"><i class="fa fa-exclamation-triangle"></i> Rows saved, but the automatic Fix Everything failed (' + _saEsc(fx.error) + ') &mdash; press <b>Fix Everything</b> below to run it manually.</div>';
    }

    // pt.282 — columns were inferred from the values (no header row in the file)
    const ci = data.column_inference;
    if (ci && ci.used) {
      statusDiv.innerHTML += '<div data-testid="' + type + '-inferred-columns-note" style="margin-top:8px;padding:8px 10px;background:#FEF3C7;border:1px solid #FCD34D;border-radius:6px;color:#92400E;font-size:11px">'
        + '<b>&#9888; ' + (ci.mode === 'partial_headers' ? 'Some headings were missing' : 'No heading row in this file') + '</b> &mdash; columns were read from their values: ' + _saEsc(ci.summary || '')
        + '<div style="margin-top:3px;color:#a16207">This layout is now remembered, so the next file shaped like this saves without questions.</div></div>';
    }

    // pt.35 — surface column-drift warnings (e.g. Metal Color mis-mapped)
    if (Array.isArray(data.warnings) && data.warnings.length) {
      statusDiv.innerHTML += data.warnings.map(w =>
        `<div style="margin-top:8px;padding:8px 10px;background:#FEF3C7;border:1px solid #FCD34D;border-radius:6px;color:#92400E;font-size:11px;font-weight:500">` +
        `<i class="fa fa-exclamation-triangle"></i> ${w}</div>`
      ).join('');
    }

    // pt.37/pt.38 — per-column health summary (blank%/numeric%) + trend vs the
    // previous upload, so a POS-export mapping drift is visible immediately.
    if (Array.isArray(data.column_health) && data.column_health.length) {
      const trendMap = {};
      (data.column_health_trend || []).forEach(t => { trendMap[t.field] = t; });
      const arrow = (delta) => {
        if (delta == null || Math.abs(delta) < 1) return '';
        const up = delta > 0;  // more numeric/blank = worse
        return `<span style="color:${up?'#b91c1c':'#15803d'};font-weight:600"> ${up?'&#9650;':'&#9660;'}${Math.abs(delta)}%</span>`;
      };
      const rows = data.column_health.map(c => {
        const t = trendMap[c.field];
        const numBad = c.numeric_pct >= 20;
        const blankBad = c.blank_pct >= 50;
        const col = (numBad || blankBad) ? '#b91c1c' : '#15803d';
        const icon = (numBad || blankBad) ? '&#9888;' : '&#10003;';
        return `<tr>
          <td style="padding:2px 10px 2px 0;color:#334155">${c.label}</td>
          <td style="padding:2px 10px;text-align:right;color:${blankBad?'#b45309':'#94a3b8'}">${c.blank_pct}% blank${t?arrow(t.blank_pct_delta):''}</td>
          <td style="padding:2px 10px;text-align:right;color:${numBad?'#b91c1c':'#94a3b8'}">${c.numeric_pct}% numeric${t?arrow(t.numeric_pct_delta):''}</td>
          <td style="padding:2px 0;color:${col};font-weight:700">${icon}</td>
        </tr>`;
      }).join('');
      const anyBad = data.column_health.some(c => c.numeric_pct >= 20 || c.blank_pct >= 50);
      const anyTrendUp = (data.column_health_trend||[]).some(t => (t.numeric_pct_delta||0) >= 5 || (t.blank_pct_delta||0) >= 10);
      const prevNote = data.column_health_prev_file
        ? `<div style="font-size:10px;color:#94a3b8;margin-top:2px">Trend vs last upload: ${data.column_health_prev_file}</div>` : '';
      statusDiv.innerHTML += `<details style="margin-top:8px" ${(anyBad||anyTrendUp)?'open':''}>
        <summary style="cursor:pointer;font-size:11px;color:#475569;font-weight:600">Column health (attribute mapping)</summary>
        <table style="margin-top:6px;font-size:11px;border-collapse:collapse">${rows}</table>
        ${prevNote}
        <div style="font-size:10px;color:#94a3b8;margin-top:4px">High numeric% = column likely mis-mapped. High blank% = column missing. &#9650; = worse vs last upload.</div>
      </details>`;
    }

    // pt.116 — "what changed vs last upload" recap.
    const _recap = _uploadDiffRecapHtml(data.diff_vs_last);
    if (_recap) statusDiv.innerHTML += _recap;

    // Refresh date range and branches
    const [drRes, brRes] = await Promise.all([
      fetch(API + '/excel-upload/date-range'),
      fetch(API + '/excel-upload/branches')
    ]);
    if (drRes.ok) _dateRange = await drRes.json();
    if (brRes.ok) {
      const brData = await brRes.json();
      _branches = brData.branches || [];
      // Update branch dropdown
      const brSelect = document.getElementById('sa-branch');
      const currentBranch = brSelect.value;
      brSelect.innerHTML = '<option value="">All Branches</option>';
      _branches.forEach(b => {
        brSelect.innerHTML += `<option value="${b}" ${b===currentBranch?'selected':''}>${b}</option>`;
      });
    }

    // Update date inputs to latest data date
    if (_dateRange && _dateRange.max_date) {
      setDMY('sa-from-date', _dateRange.max_date);
      setDMY('sa-to-date', _dateRange.max_date);
    }

    // Auto-reload
    loadSalesAnalysis();
    loadSalesUploadHistory();

    // pt.212 — right after a GOLD upload, prompt for today's 24K rate so scrap
    // fine-gold gets valued in AED (Tharique sets the rate of the day here).
    if (type === 'gold') { _saPromptGoldRate(); }

    // pt.282 — Fix Everything already ran on the server, so offer the Daily Sales
    // report straight away (quiet inline note while the other file is still missing).
    if (fx.ran) { promptDailySalesReport({ quietIfNotReady: true }); }

  } catch(e) {
    statusDiv.innerHTML = `<span style="color:#e76f51"><i class="fa fa-exclamation-circle"></i> ${e.message}</span>`;
  }
}


async function loadSalesAnalysis() {
  const fromDate = dateISO('sa-from-date');
  const toDate = dateISO('sa-to-date');
  const branch = document.getElementById('sa-branch').value;
  const view = document.getElementById('sa-view').value;

  // Get selected article types
  const articleTypes = getSelectedArticleTypes();

  if (!fromDate || !toDate) return;

  _saFilters = { from: fromDate, to: toDate, branch: branch, articleTypes: articleTypes };

  const resultsDiv = document.getElementById('sa-results');
  resultsDiv.innerHTML = '<div style="text-align:center;padding:20px;color:#888"><i class="fa fa-spinner fa-spin"></i> Loading data...</div>';

  try {
    let url = API + `/excel-upload/sales-data?from_date=${fromDate}&to_date=${toDate}&cap_gold=${_saCapGold}`;
    if (branch) url += `&branch=${encodeURIComponent(branch)}`;
    if (articleTypes) url += `&article_types=${encodeURIComponent(articleTypes)}`;

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load data');

    _salesData = await res.json();

    renderSummaryCards(_salesData.summary);
    loadGpExclusions();
    loadMonthlyTrendsChart(fromDate, toDate, branch);

    if (view === 'overview') {
      renderOverview(_salesData);
    } else if (view === 'branch') {
      renderBranchComparison(_salesData);
    } else {
      renderSalespersonView(_salesData);
    }
  } catch(e) {
    resultsDiv.innerHTML = `<div style="padding:20px;color:#e76f51;text-align:center"><i class="fa fa-exclamation-triangle"></i> ${e.message}</div>`;
  }
}

// Article dropdown helpers
function toggleArticleDropdown() {
  const dd = document.getElementById('sa-article-dropdown');
  dd.style.display = dd.style.display === 'none' ? 'block' : 'none';
}

function handleArticleAll() {
  const allCb = document.getElementById('sa-article-all');
  document.querySelectorAll('.sa-article-cb').forEach(cb => { cb.checked = allCb.checked; });
  updateArticleLabel();
}

function handleArticleCb() {
  const cbs = document.querySelectorAll('.sa-article-cb');
  const allChecked = [...cbs].every(cb => cb.checked);
  document.getElementById('sa-article-all').checked = allChecked;
  updateArticleLabel();
}

function updateArticleLabel() {
  const cbs = document.querySelectorAll('.sa-article-cb');
  const checked = [...cbs].filter(cb => cb.checked);
  const label = document.getElementById('sa-article-label');
  if (checked.length === cbs.length || checked.length === 0) {
    label.textContent = 'All Articles';
  } else {
    label.textContent = checked.map(cb => cb.value).join(', ');
  }
}

function getSelectedArticleTypes() {
  const cbs = document.querySelectorAll('.sa-article-cb');
  if (!cbs.length) return '';
  const checked = [...cbs].filter(cb => cb.checked);
  if (checked.length === cbs.length || checked.length === 0) return '';
  return checked.map(cb => cb.value).join(',');
}

// Close dropdown on outside click
document.addEventListener('click', function(e) {
  const wrap = document.getElementById('sa-article-wrap');
  if (wrap && !wrap.contains(e.target)) {
    const dd = document.getElementById('sa-article-dropdown');
    if (dd) dd.style.display = 'none';
  }
  // Close studded breakdown if clicking outside
  const studdedCard = document.querySelector('[data-testid="studded-card"]');
  const popup = document.getElementById('studded-breakdown-popup');
  if (popup && studdedCard && !studdedCard.contains(e.target)) {
    popup.style.display = 'none';
  }
});

function toggleStuddedBreakdown() {
  const popup = document.getElementById('studded-breakdown-popup');
  if (popup) popup.style.display = popup.style.display === 'none' ? 'block' : 'none';
}


function renderSummaryCards(s) {
  const div = document.getElementById('sa-summary');
  if (!s || s.total_bills === 0) {
    div.style.display = 'none';
    return;
  }
  div.style.display = 'block';

  const profitMargin = s.total_sales > 0 ? ((s.total_profit / s.total_sales) * 100).toFixed(1) : '0.0';
  const cardStyle = 'background:linear-gradient(135deg,#1a1a2e,#16213e);border-radius:10px;padding:14px;color:#fff;text-align:center';

  div.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:10px" data-testid="sa-summary-cards">
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Total Sales</div>
        <div style="font-size:18px;font-weight:800;color:#4FC3F7;margin-top:4px">AED ${s.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div style="font-size:9px;color:#888;margin-top:2px">Avg: ${(s.average_sale_per_day||0).toLocaleString(undefined,{minimumFractionDigits:0})}/day</div>
      </div>
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Turnover (Net)</div>
        <div style="font-size:18px;font-weight:800;color:#2ecc71;margin-top:4px">AED ${s.turnover_net.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div style="font-size:9px;color:#888;margin-top:2px">Avg: ${(s.avg_turnover_per_day||0).toLocaleString(undefined,{minimumFractionDigits:0})}/day</div>
      </div>
      <div style="${cardStyle}" data-testid="sa-gold-wt-card">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Gold Gross Wt</div>
        <div style="font-size:18px;font-weight:800;color:#e9c46a;margin-top:4px">${(s.gold_gross_wt||0).toLocaleString(undefined,{minimumFractionDigits:3})} gm</div>
        <div style="font-size:9px;color:#888;margin-top:2px">Avg: ${(s.avg_weight_per_day||0).toLocaleString(undefined,{minimumFractionDigits:1})} gm/day</div>
      </div>
      <div style="${cardStyle}" data-testid="sa-silver-wt-card">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Silver Wt</div>
        <div style="font-size:18px;font-weight:800;color:#B8C4D6;margin-top:4px" data-testid="sa-silver-wt-value">${(s.silver_gross_wt||0).toLocaleString(undefined,{minimumFractionDigits:3})} gm</div>
        <div style="font-size:9px;color:#888;margin-top:2px">${(s.silver_bills||0) ? `${s.silver_bills} bills · AED ${(s.silver_turnover||0).toLocaleString(undefined,{minimumFractionDigits:0})}` : 'No silver in this period'}</div>
      </div>
      <div style="${cardStyle};cursor:pointer;position:relative" onclick="toggleStuddedBreakdown()" data-testid="studded-card">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Studded Value</div>
        <div style="font-size:18px;font-weight:800;color:#90CAF9;margin-top:4px">AED ${(s.diamond_silver_value||0).toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div style="font-size:9px;color:#1565C0;margin-top:2px;font-weight:600">Click for breakdown</div>
        <div id="studded-breakdown-popup" style="display:none;position:absolute;top:100%;left:0;right:0;z-index:100;background:#fff;border:1px solid #E2E8F0;border-radius:8px;box-shadow:0 4px 20px rgba(0,0,0,0.15);padding:12px;margin-top:4px;min-width:220px">
          ${(function(){
            const bd = s.studded_breakdown || {};
            const entries = Object.entries(bd).sort((a,b) => b[1]-a[1]);
            if(!entries.length) return '<div style="color:#888;font-size:11px">No breakdown data</div>';
            let h = '<div style="font-size:11px;font-weight:700;color:#374151;margin-bottom:8px;border-bottom:1px solid #E2E8F0;padding-bottom:6px">Studded Breakdown</div>';
            entries.forEach(([name, val]) => {
              const pct = s.diamond_silver_value > 0 ? ((val/s.diamond_silver_value)*100).toFixed(1) : '0.0';
              h += '<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 0;font-size:12px">';
              h += '<span style="color:#374151;font-weight:500">'+name+'</span>';
              h += '<span style="color:#1565C0;font-weight:700">AED '+val.toLocaleString(undefined,{minimumFractionDigits:2})+' <span style="color:#94A3B8;font-weight:400;font-size:10px">('+pct+'%)</span></span>';
              h += '</div>';
            });
            return h;
          })()}
        </div>
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:10px" data-testid="sa-summary-cards-row2">
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Gross Profit</div>
        <div style="font-size:18px;font-weight:800;color:${s.total_profit>=0?'#2ecc71':'#e76f51'};margin-top:4px">AED ${s.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div style="font-size:10px;color:#aaa;margin-top:2px">Gold: ${(s.gold_gross_profit!=null?s.gold_gross_profit:(s.gold_making_profit||0)).toLocaleString(undefined,{minimumFractionDigits:2})} + Dia: ${(s.diamond_profit||0).toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div id="sa-gp-exclusions-link" style="margin-top:5px;min-height:14px"></div>
      </div>
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Avg Sale / Day</div>
        <div style="font-size:18px;font-weight:800;color:#f4a261;margin-top:4px">AED ${(s.average_sale_per_day||0).toLocaleString(undefined,{minimumFractionDigits:2})}</div>
        <div style="font-size:9px;color:#888;margin-top:2px">${s.num_days||0} days</div>
      </div>
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Total Bills</div>
        <div style="font-size:18px;font-weight:800;color:#fff;margin-top:4px">${s.total_bills.toLocaleString()}</div>
        <div style="font-size:10px;color:#aaa;margin-top:2px">${s.total_salespeople} salespeople</div>
      </div>
      <div style="${cardStyle}">
        <div style="font-size:10px;color:#aaa;text-transform:uppercase;letter-spacing:0.5px">Gross Margin</div>
        <div style="font-size:18px;font-weight:800;color:#a29bfe;margin-top:4px">${profitMargin}%</div>
      </div>
    </div>`;
}


function _saNum(x, dp) {
  dp = (dp == null) ? 2 : dp;
  return Number(x || 0).toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp });
}

// Only Tharique (107), Javeed (007) and Super Admin may reclaim barcodes or
// apply a global cap. Everyone else sees a read-only view.
function canManageGp() {
  try {
    return !!(typeof currentUser !== 'undefined' && currentUser)
      && ['107', '007', 'superadmin'].indexOf(String(currentUser.employee_id)) >= 0;
  } catch (e) { return false; }
}

function _gpExclUrl(format, capPct) {
  const p = new URLSearchParams({ from_date: _saFilters.from, to_date: _saFilters.to });
  if (_saFilters.branch) p.set('branch', _saFilters.branch);
  if (_saFilters.articleTypes) p.set('article_types', _saFilters.articleTypes);
  if (capPct != null) p.set('cap_pct', capPct);
  if (format) p.set('format', format);
  else p.set('limit', '2000');
  return API + '/excel-upload/gp-exclusions?' + p.toString();
}

// Applied exclusions depend on the gold-cap toggle: studded is always capped,
// gold only when _saCapGold is on.
function _gpApplied(d) {
  const st = (d && d.studded_summary) || {};
  const gd = (d && d.gold_summary) || {};
  const g = _saCapGold ? 1 : 0;
  return {
    rows: (st.excluded_rows || 0) + g * (gd.excluded_rows || 0),
    raw: (st.raw_profit || 0) + g * (gd.raw_profit || 0),
    capped: (st.capped_gp || 0) + g * (gd.capped_gp || 0),
    excluded: (st.excluded_profit || 0) + g * (gd.excluded_profit || 0),
  };
}

function _gpRenderBadge() {
  const el = document.getElementById('sa-gp-exclusions-link');
  if (!el) return;
  el.innerHTML = '';
  if (!_gpExclusions) return;
  const applied = _gpApplied(_gpExclusions);
  const gap = Math.round((applied.excluded || 0) * 100) / 100;
  const n = applied.rows;
  // pt.213 — Excel Match Badge. When nothing is capped away, the reported Gross
  // Profit (which already counts reclaimed barcodes in full) reconciles 1:1 with
  // the raw uploaded Excel → show a green "Matches Excel" tick. Otherwise show the
  // amber capped link, annotated with the AED gap still to reconcile.
  if (gap <= 1) {
    el.innerHTML = '<span data-testid="sa-gp-match-badge" title="Reported Gross Profit (including reclaimed barcodes) matches the raw uploaded Excel — nothing is being capped away." '
      + 'style="display:inline-flex;align-items:center;gap:3px;color:#059669;font-size:10px;font-weight:800;line-height:1.3">'
      + '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" style="vertical-align:-1px"><circle cx="12" cy="12" r="10" fill="#059669"/><path d="M7 12.5l3 3 7-7" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
      + 'Matches Excel</span>';
    return;
  }
  if (n <= 0) return;
  const warn = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" style="vertical-align:-1px;margin-right:3px"><path d="M12 3L2 20h20L12 3z" fill="#ffd166"/><path d="M12 10v4M12 17v.5" stroke="#7a5901" stroke-width="1.8" stroke-linecap="round"/></svg>';
  el.innerHTML = '<span onclick="openGpExclusionsModal()" data-testid="sa-gp-exclusions-link" '
    + 'style="cursor:pointer;color:#ffd166;font-size:10px;font-weight:700;text-decoration:underline;line-height:1.3">'
    + warn + n + ' row' + (n > 1 ? 's' : '') + ' capped \u00b7 AED ' + _saNum(gap) + ' vs Excel \u2014 View GP exclusions</span>';
}

// Fetch the auto-capped GP rows for the current filters + render the badge.
async function loadGpExclusions() {
  _gpExclusions = null; _gpPreview = null;
  const el = document.getElementById('sa-gp-exclusions-link');
  if (el) el.innerHTML = '';
  try {
    const res = await fetch(_gpExclUrl(null));
    if (!res.ok) return;
    _gpExclusions = await res.json();
    _gpRenderBadge();
  } catch (e) {
    console.error('gp-exclusions load error:', e);
  }
}

// ───────────────────────── pt.319 — per-upload "Profit warnings" review ─────────────────────────
// Rows of ONE upload whose GP (gold: making + stone margin · diamond/stone: Profit column) exceeds the
// auto-cap % of the net sale. Reports count the alternate value / 0 until the row is accepted
// ("Count full profit" → gp_trusted on the row → store AND incentive GP) or its barcode is reclaimed.
let _gpFlags = null;
let _gpFlagsFilter = 'all';

function closeGpFlagsModal() {
  const m = document.getElementById('sa-gp-flags-modal');
  if (m) m.remove();
}

async function gpFlagsOpenModal(batchId, fileName) {
  closeGpFlagsModal();
  _gpFlagsFilter = 'all';
  const overlay = document.createElement('div');
  overlay.id = 'sa-gp-flags-modal';
  overlay.setAttribute('data-testid', 'gp-flags-modal');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  overlay.onclick = function (e) { if (e.target === overlay) closeGpFlagsModal(); };
  overlay.innerHTML = '<div style="background:#fff;border-radius:12px;padding:24px;color:#555;font-size:13px">Loading profit warnings for ' + _saEsc(fileName || batchId) + '&hellip;</div>';
  document.body.appendChild(overlay);
  try {
    const res = await fetch(API + '/excel-upload/uploads/' + encodeURIComponent(batchId) + '/gp-flags');
    const j = await res.json();
    if (!res.ok) throw new Error(j.detail || 'Could not load');
    _gpFlags = j;
    _gpFlagsRender();
  } catch (e) {
    overlay.innerHTML = '<div style="background:#fff;border-radius:12px;padding:24px;color:#c1121f;font-size:13px">' + _saEsc(e.message) + ' <button onclick="closeGpFlagsModal()" style="margin-left:10px">Close</button></div>';
  }
}

function _gpFlagStatusPill(st) {
  const map = { capped: ['#c1121f', '#fdecee', 'Capped \u2014 not counted'], accepted: ['#2d6a4f', '#e8f5e9', 'Accepted \u2014 full profit'], reclaimed: ['#1565c0', '#e3f2fd', 'Reclaimed barcode'] };
  const m = map[st] || ['#555', '#eee', st];
  return '<span style="font-size:10px;font-weight:700;padding:2px 8px;border-radius:10px;color:' + m[0] + ';background:' + m[1] + ';white-space:nowrap">' + m[2] + '</span>';
}

function _gpFlagsRender() {
  const overlay = document.getElementById('sa-gp-flags-modal');
  if (!overlay || !_gpFlags) return;
  const d = _gpFlags;
  const c = d.counts || {};
  const can = !!d.can_trust;
  let rows = d.rows || [];
  if (_gpFlagsFilter === 'open') rows = rows.filter(function (r) { return r.status === 'capped'; });
  else if (_gpFlagsFilter === 'done') rows = rows.filter(function (r) { return r.status !== 'capped'; });
  const tabs = [['all', 'All (' + (c.total || 0) + ')'], ['open', 'Capped (' + (c.open || 0) + ')'], ['done', 'Accepted / reclaimed (' + ((c.accepted || 0) + (c.reclaimed || 0)) + ')']]
    .map(function (t) {
      const on = _gpFlagsFilter === t[0];
      return '<button onclick="_gpFlagsFilter=\'' + t[0] + '\';_gpFlagsRender()" data-testid="gp-flags-tab-' + t[0] + '" style="padding:4px 12px;border-radius:14px;border:1px solid ' + (on ? '#1a1a2e' : '#ddd') + ';background:' + (on ? '#1a1a2e' : '#fff') + ';color:' + (on ? '#fff' : '#555') + ';font-size:11px;font-weight:600;cursor:pointer">' + t[1] + '</button>';
    }).join(' ');
  let body = '';
  rows.forEach(function (r) {
    const fp = _saEsc(r.row_fingerprint);
    let action = '';
    const canRow = (r.can_accept !== undefined) ? !!r.can_accept : can;   // pt.359 — directors: own branches only
    if (r.status === 'capped') {
      action = canRow
        ? '<button onclick="gpFlagTrust(\'' + fp + '\', true)" data-testid="gp-flag-accept-' + fp + '" style="padding:3px 9px;background:#2d6a4f;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700;white-space:nowrap">Count full profit</button>'
        : '<button onclick="gpFlagNudge(\'' + fp + '\')" data-testid="gp-flag-nudge-' + fp + '" title="Not your store — ask Tharique / Javeed / Finance to review it" style="padding:3px 9px;background:#EFF6FF;color:#1E3A8A;border:1px solid #BFDBFE;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700;white-space:nowrap">Ask Finance to count</button>';
    } else if (r.status === 'accepted') {
      action = '<div style="font-size:10px;color:#2d6a4f">' + _saEsc(r.gp_trusted_by_name || r.gp_trusted_by || '') + (r.gp_trusted_at ? '<br>' + fmtDateTime(r.gp_trusted_at) : '') + '</div>'
        + (canRow ? '<button onclick="gpFlagTrust(\'' + fp + '\', false)" data-testid="gp-flag-undo-' + fp + '" style="margin-top:3px;padding:2px 8px;background:#fff;color:#c1121f;border:1px solid #c1121f;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700">Undo</button>' : '');
    } else {
      action = '<span style="font-size:10px;color:#1565c0">via Reclaim list</span>';
    }
    const gpBasis = r.is_gold ? 'making ' + _saNum(r.collected_making) + ' \u2212 cost ' + _saNum(r.making_cost) + ' + stone ' + _saNum(r.stone_collected) + ' \u2212 cost ' + _saNum(r.stone_cost)
      : 'Excel Profit column' + (r.formula_gp !== undefined ? ' (making + stone margin would be ' + _saNum(r.formula_gp) + ')' : '');
    body += '<tr style="border-bottom:1px solid #f4eef1' + (r.row_fingerprint === _gpFlagsFocus ? ';background:#FFFBEB;outline:2px solid #F59E0B' : '') + '" data-testid="gp-flag-row-' + fp + '" id="gp-flag-row-' + fp + '">'
      + '<td style="padding:6px 8px">' + _gpTag(r.is_gold) + '</td>'
      + '<td style="padding:6px 8px;white-space:nowrap">' + _saEsc(r.date_ddmm) + '<div style="font-size:10px;color:#888">' + _saEsc(r.branch) + '</div></td>'
      + '<td style="padding:6px 8px"><div style="font-weight:600">' + _saEsc(r.invoice_no) + '</div><div style="font-size:10px;color:#888">' + _saEsc(r.barcode) + ' \u00b7 ' + _saEsc(r.sales_person || '') + '</div></td>'
      + '<td style="padding:6px 8px;max-width:220px">' + _saEsc(r.product) + '<div style="font-size:10px;color:#888">' + _saEsc(r.article_label) + '</div></td>'
      + '<td style="padding:6px 8px;text-align:right">' + _saNum(r.net_amount) + '</td>'
      + '<td style="padding:6px 8px;text-align:right"><div style="font-weight:700;color:#c1121f">' + _saNum(r.gp_used) + ' <span style="font-size:10px">(' + _saNum(r.gp_pct, 1) + '%)</span></div><div style="font-size:10px;color:#888;white-space:nowrap">' + gpBasis + '</div></td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:700;color:' + (r.status === 'capped' ? '#555' : '#2d6a4f') + '" data-testid="gp-flag-counted-' + fp + '">' + _saNum(r.counted_now) + '</td>'
      + '<td style="padding:6px 8px;text-align:center" data-testid="gp-flag-status-' + fp + '">' + _gpFlagStatusPill(r.status) + '</td>'
      + '<td style="padding:6px 8px;text-align:center">' + action + '</td>'
      + '</tr>';
  });
  if (!rows.length) body = '<tr><td colspan="9" style="padding:18px;text-align:center;color:#888">Nothing here.</td></tr>';
  overlay.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(1180px,100%);max-height:92vh;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,0.3)">'
    + '<div style="padding:16px 20px;border-bottom:1px solid #eee;display:flex;align-items:flex-start;gap:12px">'
    + '<div style="flex:1"><div style="font-size:15px;font-weight:700;color:#1a1a2e" data-testid="gp-flags-title"><i class="fa fa-exclamation-triangle" style="color:#c1121f"></i> Profit warnings \u00b7 ' + _saEsc(d.file_name || d.batch_id) + '</div>'
    + '<div style="font-size:11.5px;color:#666;margin-top:4px;line-height:1.5;max-width:900px">' + (c.total || 0) + ' row' + (c.total === 1 ? '' : 's') + ' above the <strong>' + _saNum(d.cap_pct, 0) + '%</strong> auto-cap (' + (c.gold || 0) + ' gold \u00b7 ' + (c.studded || 0) + ' diamond/stone). '
    + 'Gold GP = making + stone margin (the Excel Profit column is ignored for gold); diamond/stone GP = the Profit column. '
    + '<strong>' + (c.open || 0) + ' capped</strong> row' + (c.open === 1 ? '' : 's') + ' ' + (c.open === 1 ? 'is' : 'are') + ' counted at the alternate value / 0 in every GP report (' + _saNum(c.excluded_profit) + ' AED excluded). '
    + 'If the price is wrong, correct it in JewelStep and re-upload the file; if the margin is genuine, <strong>Count full profit</strong> \u2014 the row then counts in store and salesman-incentive GP.</div></div>'
    + '<button onclick="closeGpFlagsModal()" data-testid="gp-flags-close" style="background:none;border:none;font-size:24px;line-height:1;color:#999;cursor:pointer;padding:0 4px">&times;</button></div>'
    + '<div style="padding:10px 20px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;border-bottom:1px solid #f4eef1">' + tabs + '</div>'
    + '<div style="overflow:auto;padding:0 8px 8px"><table style="width:100%;border-collapse:collapse;font-size:11.5px" data-testid="gp-flags-table"><thead><tr style="background:#f7f7fa;color:#555;font-size:10.5px;text-transform:uppercase;letter-spacing:.3px">'
    + '<th style="padding:7px 8px;text-align:left">Type</th><th style="padding:7px 8px;text-align:left">Date / branch</th><th style="padding:7px 8px;text-align:left">Invoice / barcode</th><th style="padding:7px 8px;text-align:left">Product</th>'
    + '<th style="padding:7px 8px;text-align:right">Net sale</th><th style="padding:7px 8px;text-align:right">GP in file</th><th style="padding:7px 8px;text-align:right">Counted now</th><th style="padding:7px 8px">Status</th><th style="padding:7px 8px">Action</th>'
    + '</tr></thead><tbody>' + body + '</tbody></table></div></div>';
}

async function gpFlagTrust(fp, trusted) {
  if (!_gpFlags || !fp) return;
  const row = (_gpFlags.rows || []).find(function (r) { return r.row_fingerprint === fp; }) || {};
  const q = trusted
    ? 'Count the full profit of ' + (row.invoice_no || 'this row') + ' (' + (row.barcode || '') + ')?\n\nGP ' + _saNum(row.gp_used) + ' AED (' + _saNum(row.gp_pct, 1) + '% of the sale) will count in ALL GP reports \u2014 store GP and salesman incentives.'
    : 'Undo for ' + (row.invoice_no || 'this row') + '? The row is capped again by the implausible-GP guard.';
  if (!confirm(q)) return;
  try {
    const res = await fetch(API + '/excel-upload/rows/gp-trust', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ row_fingerprint: fp, trusted: !!trusted }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed.'); return; }
    const r2 = await fetch(API + '/excel-upload/uploads/' + encodeURIComponent(_gpFlags.batch_id) + '/gp-flags');
    if (r2.ok) { _gpFlags = await r2.json(); _gpFlagsRender(); }
    loadSalesUploadHistory();
  } catch (e) { alert('Error: ' + e.message); }
}

// pt.359 — "Ask Finance to count": a viewer who may not accept this store's bill nudges Tharique / Javeed / Finance (once a day per bill).
async function gpFlagNudge(fp) {
  if (!_gpFlags || !fp) return;
  const row = (_gpFlags.rows || []).find(function (r) { return r.row_fingerprint === fp; }) || {};
  if (!confirm('Ask Tharique / Javeed / Finance to review ' + (row.invoice_no || 'this bill') + ' (' + (row.branch || '') + ')?\n\nThey get a WhatsApp + in-app note with a one-tap "Count full profit" link.')) return;
  try {
    const res = await fetch(API + '/gp-flags/review/' + encodeURIComponent(fp) + '/nudge', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed.'); return; }
    alert('Sent to ' + ((j.recipients || []).map(function (p) { return p.name; }).join(', ') || 'Finance') + '.');
  } catch (e) { alert('Error: ' + e.message); }
}

// pt.359 — one-tap link from a WhatsApp / e-mail alert: ?page=sales-analysis&gp_batch=<upload>&trust_row=<fingerprint>
var _gpFlagsFocus = '';
async function gpFlagOneTap(batchId, fp) {
  _gpFlagsFocus = fp || '';
  await gpFlagsOpenModal(batchId, '');
  if (!fp || !_gpFlags) return;
  const row = (_gpFlags.rows || []).find(function (r) { return r.row_fingerprint === fp; });
  const el = document.getElementById('gp-flag-row-' + fp);
  if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center' });
  if (!row) { alert('That bill is not in this upload\'s profit warnings any more.'); return; }
  if (row.status !== 'capped') { alert(row.invoice_no + ' is already ' + row.status + '.'); return; }
  if (row.can_accept === false) { alert('This bill is in ' + row.branch + ' — not one of your stores. Use "Ask Finance to count" to nudge Tharique / Javeed / Finance.'); return; }
  gpFlagTrust(fp, true);
}

function closeGpExclusionsModal() {
  const m = document.getElementById('sa-gp-excl-modal');
  if (m) m.remove();
}

function downloadGpExclusions() {
  const a = document.createElement('a');
  a.href = (typeof authUrl === 'function') ? authUrl(_gpExclUrl('csv')) : _gpExclUrl('csv');
  a.download = 'gp_exclusions_' + _saFilters.from + '_to_' + _saFilters.to + '.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// Detail rows filtered by the modal's branch + type selectors (client-side).
function _gpFilteredRows() {
  let rows = (_gpExclusions && _gpExclusions.rows) || [];
  if (_gpModalBranch) rows = rows.filter(function (r) { return r.branch === _gpModalBranch; });
  if (_gpTypeFilter === 'gold') rows = rows.filter(function (r) { return r.is_gold; });
  else if (_gpTypeFilter === 'studded') rows = rows.filter(function (r) { return !r.is_gold; });
  return rows;
}

function openGpExclusionsModal() {
  if (!_gpExclusions) return;
  closeGpExclusionsModal();
  _gpModalBranch = _saFilters.branch || '';
  _gpTypeFilter = 'all';
  _gpPreview = null;
  const overlay = document.createElement('div');
  overlay.id = 'sa-gp-excl-modal';
  overlay.setAttribute('data-testid', 'sa-gp-exclusions-modal');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  overlay.onclick = function (e) { if (e.target === overlay) closeGpExclusionsModal(); };
  document.body.appendChild(overlay);
  _gpRenderModal();
}

function _gpTag(isGold) {
  const c = isGold ? '#b7791f' : '#1565c0';
  const bg = isGold ? '#fef3c7' : '#e3f2fd';
  return '<span style="font-size:9px;font-weight:700;padding:1px 6px;border-radius:10px;color:' + c + ';background:' + bg + '">' + (isGold ? 'GOLD' : 'STUDDED') + '</span>';
}

function _gpRenderModal() {
  const overlay = document.getElementById('sa-gp-excl-modal');
  if (!overlay) return;
  const d = _gpExclusions;
  const applied = _gpApplied(d);
  const pct = Math.round(d.auto_cap_pct || 85);
  const manage = canManageGp();
  const cur = (_salesData && _salesData.summary) ? _salesData.summary.total_profit : 0;

  const stat = function (label, val, color) {
    return '<div style="background:#faf3f6;border:1px solid #f0dbe3;border-radius:8px;padding:10px 12px;flex:1;min-width:118px">'
      + '<div style="font-size:10px;color:#9a7d88;text-transform:uppercase;letter-spacing:0.5px">' + label + '</div>'
      + '<div style="font-size:16px;font-weight:800;color:' + color + ';margin-top:2px">' + val + '</div></div>';
  };

  // Cap slider control
  const applyBtnHtml = manage
    ? '<button id="gp-apply-btn" onclick="gpApplyCap()" data-testid="sa-gp-apply-cap" style="display:none;margin-top:8px;padding:7px 14px;background:#c1121f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:700">Apply for everyone</button>'
    : '<div style="margin-top:8px;font-size:11px;color:#9a7d88">Only Tharique, Javeed &amp; Super Admin can apply a cap for everyone.</div>';
  const capCard =
    '<div style="background:#fbfbfd;border:1px solid #ececf3;border-radius:10px;padding:14px 16px;margin-bottom:16px">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">'
    + '<div style="font-size:13px;font-weight:700;color:#1a1a2e">Cap slider &mdash; preview the impact</div>'
    + '<div style="font-size:11px;color:#666">Live cap: <b>' + pct + '%</b></div>'
    + '</div>'
    + '<div style="display:flex;align-items:center;gap:12px;margin-top:10px">'
    + '<input type="range" id="gp-cap-slider" data-testid="sa-gp-cap-slider" min="50" max="100" step="1" value="' + pct + '" '
    + 'oninput="gpSliderInput(this.value)" style="flex:1;accent-color:#c04365">'
    + '<span id="gp-slider-val" style="font-size:15px;font-weight:800;color:#c04365;min-width:44px;text-align:right">' + pct + '%</span>'
    + '</div>'
    + '<div id="gp-preview-readout" data-testid="sa-gp-preview-readout" style="font-size:12px;color:#444;margin-top:8px;line-height:1.6"></div>'
    + applyBtnHtml
    + '</div>'
    // pt.261 — upload WARNING threshold (separate from the auto-cap): rows whose
    // Profit exceeds this % are flagged in the pre-upload report + confirm dialog.
    + '<div id="gp-warn-card" data-testid="sa-gp-warn-card" style="background:#fbfbfd;border:1px solid #ececf3;border-radius:10px;padding:14px 16px;margin-bottom:16px">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">'
    + '<div style="font-size:13px;font-weight:700;color:#1a1a2e">Upload warning threshold</div>'
    + '<div style="font-size:11px;color:#666">Live warning: <b id="gp-warn-live" data-testid="sa-gp-warn-live">…</b></div></div>'
    + '<div style="font-size:11px;color:#666;margin-top:4px;line-height:1.5">Rows whose Profit is above this % of the sale are flagged as "verify" in the pre-upload report and the save confirmation. Does not change any report figure (that is the auto-cap above).</div>'
    + '<div style="display:flex;align-items:center;gap:10px;margin-top:10px;flex-wrap:wrap">'
    + '<input type="number" id="gp-warn-input" data-testid="sa-gp-warn-input" min="1" max="100" step="1" ' + (manage ? '' : 'disabled ') + 'style="width:90px;padding:6px 8px;border:1px solid #d9d9e3;border-radius:6px;font-size:14px;font-weight:700;color:#c04365">'
    + '<span style="font-size:13px;color:#666">% of sale</span>'
    + (manage
        ? '<button onclick="gpApplyWarn()" data-testid="sa-gp-apply-warn" style="padding:7px 14px;background:#7A1E38;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:700">Save warning %</button>'
        : '<span style="font-size:11px;color:#9a7d88">Only Tharique, Javeed &amp; Super Admin can change this.</span>')
    + '</div></div>';
  setTimeout(_gpLoadWarn, 0);

  // Gold toggle control
  const goldNote = _saCapGold
    ? 'Gold is capped like studded (matches the Sales Dashboard). Turn off to see raw gold GP.'
    : 'Gold GP is shown RAW (uncapped). The gold rows below are informational only.';
  const goldCard =
    '<div style="background:#fffdf5;border:1px solid #f3e6c0;border-radius:10px;padding:12px 16px;margin-bottom:16px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">'
    + '<div><div style="font-size:13px;font-weight:700;color:#7a5901">Gold capping</div>'
    + '<div style="font-size:11px;color:#8a7a55;margin-top:2px;max-width:520px">' + goldNote + '</div></div>'
    + '<label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:12px;font-weight:600;color:#7a5901">'
    + '<input type="checkbox" id="gp-gold-toggle" data-testid="sa-gp-gold-toggle" ' + (_saCapGold ? 'checked' : '') + ' onchange="gpToggleGold(this)" style="width:16px;height:16px;accent-color:#c04365"> Cap gold like studded</label>'
    + '</div>';

  // By-store rollup
  let branchRows = '';
  (d.by_branch || []).forEach(function (b) {
    branchRows += '<tr style="border-bottom:1px solid #f0e6ea;cursor:pointer" onclick="gpSetBranch(\'' + _saEsc(b.branch) + '\')">'
      + '<td style="padding:7px 10px;font-weight:600;color:#1a1a2e">' + _saEsc(b.branch) + '</td>'
      + '<td style="padding:7px 10px;text-align:right">' + b.rows + '</td>'
      + '<td style="padding:7px 10px;text-align:right;color:#0369a1">' + _saNum(b.raw_profit) + '</td>'
      + '<td style="padding:7px 10px;text-align:right;font-weight:700;color:#c1121f">' + _saNum(b.excluded_profit) + '</td>'
      + '</tr>';
  });

  // By-category rollup (studded + gold)
  let catRows = '';
  (d.by_category || []).forEach(function (g) {
    catRows += '<tr style="border-bottom:1px solid #f0e6ea">'
      + '<td style="padding:8px 10px">' + _gpTag(g.is_gold) + '</td>'
      + '<td style="padding:8px 10px;color:#555">' + _saEsc(g.category || g.article_label || '—') + '</td>'
      + '<td style="padding:8px 10px;text-align:right">' + g.rows + '</td>'
      + '<td style="padding:8px 10px;text-align:right;color:#0369a1">' + _saNum(g.raw_profit) + '</td>'
      + '<td style="padding:8px 10px;text-align:right;color:#2d6a4f">' + _saNum(g.capped_gp) + '</td>'
      + '<td style="padding:8px 10px;text-align:right;font-weight:700;color:#c1121f">' + _saNum(g.excluded_profit) + '</td>'
      + '</tr>';
  });

  // Detail rows (filtered client-side)
  const frows = _gpFilteredRows();
  let detailRows = '';
  frows.forEach(function (r) {
    const actionCell = manage
      ? '<td style="padding:6px 8px;text-align:center"><button onclick="gpReclaim(\'' + _saEsc(r.barcode) + '\')" style="padding:3px 9px;background:#2d6a4f;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700">Reclaim</button></td>'
      : '';
    detailRows += '<tr style="border-bottom:1px solid #f4eef1">'
      + '<td style="padding:6px 8px">' + _gpTag(r.is_gold) + '</td>'
      + '<td style="padding:6px 8px;color:#555">' + _saEsc(r.branch) + '</td>'
      + '<td style="padding:6px 8px;white-space:nowrap;color:#555">' + _saEsc(r.date_ddmm) + '</td>'
      + '<td style="padding:6px 8px;font-family:monospace;color:#1a1a2e">' + _saEsc(r.barcode || '—') + '</td>'
      + '<td style="padding:6px 8px;color:#1a1a2e">' + _saEsc(r.product || '—') + '</td>'
      + '<td style="padding:6px 8px;text-align:right;color:#555">' + _saNum(r.net_amount) + '</td>'
      + '<td style="padding:6px 8px;text-align:right;color:#0369a1">' + _saNum(r.raw_profit) + '</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:700;color:#c1121f">' + _saNum(r.gp_pct, 1) + '%</td>'
      + '<td style="padding:6px 8px;text-align:right;color:#2d6a4f">' + _saNum(r.capped_gp) + '</td>'
      + '<td style="padding:6px 8px;text-align:right;font-weight:700;color:#c1121f">' + _saNum(r.excluded_profit) + '</td>'
      + actionCell
      + '</tr>';
  });
  const colspan = manage ? 11 : 10;

  // Branch + type filter selects
  let branchOpts = '<option value="">All stores</option>';
  (d.by_branch || []).forEach(function (b) {
    branchOpts += '<option value="' + _saEsc(b.branch) + '"' + (b.branch === _gpModalBranch ? ' selected' : '') + '>' + _saEsc(b.branch) + '</option>';
  });
  const typeOpts = ['all', 'studded', 'gold'].map(function (t) {
    return '<option value="' + t + '"' + (t === _gpTypeFilter ? ' selected' : '') + '>' + (t === 'all' ? 'All types' : t.charAt(0).toUpperCase() + t.slice(1)) + '</option>';
  }).join('');

  // Reclaimed panel
  const wl = d.whitelist || [];
  let wlPanel = '';
  if (wl.length) {
    let wlRows = '';
    wl.forEach(function (e) {
      const rm = manage
        ? '<button onclick="gpUnreclaim(\'' + _saEsc(e.barcode) + '\')" style="padding:3px 9px;background:#c1121f;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700">Un-reclaim</button>'
        : '';
      wlRows += '<tr style="border-bottom:1px solid #eee">'
        + '<td style="padding:6px 8px;font-family:monospace;color:#1a1a2e">' + _saEsc(e.barcode) + '</td>'
        + '<td style="padding:6px 8px;color:#555">' + _saEsc(e.product || '—') + '</td>'
        + '<td style="padding:6px 8px;color:#555">' + _saEsc(e.added_by_name || '—') + '</td>'
        + '<td style="padding:6px 8px;color:#888;white-space:nowrap">' + _saEsc(e.added_at_display || '') + '</td>'
        + '<td style="padding:6px 8px;text-align:center">' + rm + '</td>'
        + '</tr>';
    });
    wlPanel =
      '<div style="font-size:13px;font-weight:700;color:#1a1a2e;margin:20px 0 8px" data-testid="sa-gp-reclaimed-heading">Reclaimed barcodes (' + wl.length + ') &mdash; profit counts in full</div>'
      + '<div style="overflow-x:auto;border:1px solid #e5e7eb;border-radius:8px">'
      + '<table style="width:100%;border-collapse:collapse;font-size:11.5px" data-testid="sa-gp-reclaimed-table">'
      + '<thead><tr style="background:#f3faf5;text-align:left;color:#2d6a4f">'
      + '<th style="padding:6px 8px">Barcode</th><th style="padding:6px 8px">Product</th>'
      + '<th style="padding:6px 8px">Reclaimed by</th><th style="padding:6px 8px">When</th>'
      + '<th style="padding:6px 8px;text-align:center">Action</th>'
      + '</tr></thead><tbody>' + wlRows + '</tbody></table></div>';
  }

  const truncNote = d.rows_truncated
    ? '<div style="font-size:11px;color:#b45309;margin:6px 0 0">Showing the top ' + (d.rows_returned || 0) + ' rows by excluded amount. Download the CSV for the complete list.</div>'
    : '';

  overlay.innerHTML =
    '<div style="background:#fff;border-radius:14px;max-width:980px;width:100%;max-height:90vh;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,0.35);overflow:hidden">'
      + '<div style="padding:18px 22px;border-bottom:1px solid #eee;display:flex;justify-content:space-between;align-items:flex-start;gap:12px">'
        + '<div>'
          + '<div style="font-size:17px;font-weight:800;color:#1a1a2e">GP Exclusions &mdash; auto-capped high-margin rows</div>'
          + '<div style="font-size:12px;color:#666;margin-top:4px;max-width:680px;line-height:1.5">Any row whose GP exceeds <strong>' + pct + '%</strong> of its net sale is treated as an implausible margin and capped so a corrupt ~100%-GP row can\'t inflate totals. Reclaim a barcode to trust its true profit, or preview a different cap below.</div>'
        + '</div>'
        + '<button onclick="closeGpExclusionsModal()" data-testid="sa-gp-exclusions-close" style="background:none;border:none;font-size:24px;line-height:1;color:#999;cursor:pointer;padding:0 4px">&times;</button>'
      + '</div>'
      + '<div data-gp-body style="padding:18px 22px;overflow-y:auto">'
        + capCard
        + goldCard
        + '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px" data-testid="sa-gp-exclusions-summary">'
          + stat('Rows capped', (applied.rows || 0).toLocaleString(), '#c1121f')
          + stat('Uncapped GP', 'AED ' + _saNum(applied.raw), '#0369a1')
          + stat('GP Used (capped)', 'AED ' + _saNum(applied.capped), '#2d6a4f')
          + stat('Excluded from GP', 'AED ' + _saNum(applied.excluded), '#c1121f')
        + '</div>'
        + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">'
          + '<div style="font-size:13px;font-weight:700;color:#1a1a2e">By store</div>'
          + '<button onclick="downloadGpExclusions()" data-testid="sa-gp-exclusions-download" style="padding:7px 14px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Download CSV</button>'
        + '</div>'
        + '<div style="overflow-x:auto;border:1px solid #f0e6ea;border-radius:8px;margin-bottom:18px">'
          + '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="sa-gp-exclusions-branch-table">'
            + '<thead><tr style="background:#faf3f6;text-align:left;color:#7a5560">'
              + '<th style="padding:7px 10px">Store</th><th style="padding:7px 10px;text-align:right">Rows</th>'
              + '<th style="padding:7px 10px;text-align:right">Uncapped GP</th>'
              + '<th style="padding:7px 10px;text-align:right">Excluded</th>'
            + '</tr></thead><tbody>' + (branchRows || '<tr><td colspan="4" style="padding:12px;text-align:center;color:#999">No exclusions</td></tr>') + '</tbody>'
          + '</table>'
        + '</div>'
        + '<div style="font-size:13px;font-weight:700;color:#1a1a2e;margin-bottom:8px">By category</div>'
        + '<div style="overflow-x:auto;border:1px solid #f0e6ea;border-radius:8px;margin-bottom:18px">'
          + '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="sa-gp-exclusions-cat-table">'
            + '<thead><tr style="background:#faf3f6;text-align:left;color:#7a5560">'
              + '<th style="padding:8px 10px">Type</th><th style="padding:8px 10px">Category</th>'
              + '<th style="padding:8px 10px;text-align:right">Rows</th>'
              + '<th style="padding:8px 10px;text-align:right">Uncapped GP</th>'
              + '<th style="padding:8px 10px;text-align:right">GP Used</th>'
              + '<th style="padding:8px 10px;text-align:right">Excluded</th>'
            + '</tr></thead><tbody>' + (catRows || '<tr><td colspan="6" style="padding:12px;text-align:center;color:#999">No exclusions</td></tr>') + '</tbody>'
          + '</table>'
        + '</div>'
        + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px">'
          + '<div style="font-size:13px;font-weight:700;color:#1a1a2e">Detail &mdash; every capped row</div>'
          + '<div style="display:flex;gap:8px">'
            + '<select onchange="gpSetBranch(this.value)" data-testid="sa-gp-branch-filter" style="padding:5px 8px;border:1px solid #ddd;border-radius:6px;font-size:12px">' + branchOpts + '</select>'
            + '<select onchange="gpSetType(this.value)" data-testid="sa-gp-type-filter" style="padding:5px 8px;border:1px solid #ddd;border-radius:6px;font-size:12px">' + typeOpts + '</select>'
          + '</div>'
        + '</div>'
        + '<div style="overflow-x:auto;border:1px solid #f0e6ea;border-radius:8px">'
          + '<table style="width:100%;border-collapse:collapse;font-size:11.5px" data-testid="sa-gp-exclusions-detail-table">'
            + '<thead><tr style="background:#faf3f6;text-align:left;color:#7a5560">'
              + '<th style="padding:6px 8px">Type</th><th style="padding:6px 8px">Branch</th><th style="padding:6px 8px">Date</th>'
              + '<th style="padding:6px 8px">Barcode</th><th style="padding:6px 8px">Product</th>'
              + '<th style="padding:6px 8px;text-align:right">Net Sale</th>'
              + '<th style="padding:6px 8px;text-align:right">Uncapped GP</th>'
              + '<th style="padding:6px 8px;text-align:right">GP %</th>'
              + '<th style="padding:6px 8px;text-align:right">GP Used</th>'
              + '<th style="padding:6px 8px;text-align:right">Excluded</th>'
              + (manage ? '<th style="padding:6px 8px;text-align:center">Action</th>' : '')
            + '</tr></thead><tbody>' + (detailRows || '<tr><td colspan="' + colspan + '" style="padding:12px;text-align:center;color:#999">No rows for this filter</td></tr>') + '</tbody>'
          + '</table>'
        + '</div>'
        + truncNote
        + wlPanel
      + '</div>'
    + '</div>';

  _gpUpdatePreviewReadout();
}

function gpSetBranch(b) {
  _gpModalBranch = b || '';
  _gpRenderModal();
}

function gpSetType(t) {
  _gpTypeFilter = t || 'all';
  _gpRenderModal();
}

function gpSliderInput(v) {
  const lbl = document.getElementById('gp-slider-val');
  if (lbl) lbl.textContent = v + '%';
  clearTimeout(_gpSliderTimer);
  _gpSliderTimer = setTimeout(async function () {
    const live = Math.round(_gpExclusions.auto_cap_pct || 85);
    if (Number(v) === live) { _gpPreview = null; _gpUpdatePreviewReadout(); return; }
    try {
      const res = await fetch(_gpExclUrl(null, v));
      if (!res.ok) return;
      _gpPreview = await res.json();
      _gpUpdatePreviewReadout();
    } catch (e) { console.error('gp preview error', e); }
  }, 320);
}

function _gpUpdatePreviewReadout() {
  const el = document.getElementById('gp-preview-readout');
  if (!el) return;
  const applyBtn = document.getElementById('gp-apply-btn');
  if (!_gpPreview) {
    el.innerHTML = '<span style="color:#888">Move the slider to preview the impact. Nothing changes until you Apply.</span>';
    if (applyBtn) applyBtn.style.display = 'none';
    return;
  }
  const p = _gpPreview;
  const g = _saCapGold ? 1 : 0;
  const applPrev = (p.studded_summary.excluded_profit || 0) + g * (p.gold_summary.excluded_profit || 0);
  const rowsPrev = (p.studded_summary.excluded_rows || 0) + g * (p.gold_summary.excluded_rows || 0);
  const applCur = _gpApplied(_gpExclusions).excluded;
  const cur = (_salesData && _salesData.summary) ? _salesData.summary.total_profit : 0;
  const previewGP = cur + (applCur - applPrev);
  const delta = previewGP - cur;
  const arrow = delta > 0 ? '\u25B2' : (delta < 0 ? '\u25BC' : '');
  const dcolor = delta > 0 ? '#2d6a4f' : (delta < 0 ? '#c1121f' : '#555');
  el.innerHTML = 'At <b>' + p.effective_pct + '%</b>: <b>' + rowsPrev + '</b> row(s) capped &middot; AED ' + _saNum(applPrev) + ' excluded.<br>'
    + 'Gross Profit would be <b>AED ' + _saNum(previewGP) + '</b> <span style="color:' + dcolor + ';font-weight:700">' + arrow + ' AED ' + _saNum(Math.abs(delta)) + '</span> vs current AED ' + _saNum(cur) + '.';
  if (applyBtn && canManageGp()) {
    applyBtn.style.display = 'inline-block';
    applyBtn.textContent = 'Apply ' + p.effective_pct + '% for everyone';
  }
}

async function gpToggleGold(cb) {
  _saCapGold = !!cb.checked;
  _gpRenderModal();
  _gpRenderBadge();
  _gpRefreshSalesCard();
}

async function gpReclaim(bc) {
  if (!canManageGp() || !bc) return;
  const row = ((_gpExclusions && _gpExclusions.rows) || []).find(function (r) { return r.barcode === bc; }) || {};
  if (!confirm('Reclaim ' + bc + '?\n\nIts true profit will count in full across ALL store GP reports (Sales Analysis, Sales Dashboard, PDF/Excel). Salesman incentives are unaffected.')) return;
  try {
    const res = await fetch(API + '/settings/gp-whitelist/add', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ barcode: bc, product: row.product || '', changed_by: String(currentUser.employee_id), changed_by_name: currentUser.name }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed to reclaim.'); return; }
    await _gpRefreshAll();
  } catch (e) { alert('Error: ' + e.message); }
}

async function gpUnreclaim(bc) {
  if (!canManageGp() || !bc) return;
  if (!confirm('Un-reclaim ' + bc + '? It will be capped again by the implausible-GP guard.')) return;
  try {
    const res = await fetch(API + '/settings/gp-whitelist/remove', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ barcode: bc, changed_by: String(currentUser.employee_id), changed_by_name: currentUser.name }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed.'); return; }
    await _gpRefreshAll();
  } catch (e) { alert('Error: ' + e.message); }
}

async function gpApplyCap() {
  if (!canManageGp()) return;
  const slider = document.getElementById('gp-cap-slider');
  if (!slider) return;
  const pct = Number(slider.value);
  if (!confirm('Apply a ' + pct + '% auto-cap for EVERYONE?\n\nThis changes the live GP guard across ALL reports AND salesman incentives immediately. This is logged in the finance audit trail.')) return;
  try {
    const res = await fetch(API + '/settings/gp-thresholds', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ auto_cap_gp_pct: pct, changed_by: String(currentUser.employee_id), changed_by_name: currentUser.name }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed to apply.'); return; }
    await _gpRefreshAll();
    alert('Auto-cap set to ' + pct + '% for all reports.');
  } catch (e) { alert('Error: ' + e.message); }
}

// pt.261 — upload warning threshold (warn_gp_pct) load + save.
async function _gpLoadWarn() {
  const inp = document.getElementById('gp-warn-input');
  const live = document.getElementById('gp-warn-live');
  if (!inp && !live) return;
  try {
    const t = await fetch(API + '/settings/gp-thresholds').then(function (r) { return r.json(); });
    const w = Math.round(Number(t.warn_gp_pct) || 60);
    if (inp && !inp.value) inp.value = w;
    if (live) live.textContent = w + '%';
  } catch (e) { if (live) live.textContent = '—'; }
}
async function gpApplyWarn() {
  if (!canManageGp()) return;
  const inp = document.getElementById('gp-warn-input');
  if (!inp) return;
  const pct = Number(inp.value);
  if (!(pct > 0 && pct <= 100)) { alert('Enter a warning % between 1 and 100.'); return; }
  const slider = document.getElementById('gp-cap-slider');
  const cap = slider ? Number(slider.value) : 100;
  if (pct > cap) { alert('The warning % (' + pct + ') cannot be above the auto-cap (' + cap + '%).'); return; }
  if (!confirm('Flag upload rows whose Profit is above ' + pct + '% of the sale?\n\nThis only changes the pre-upload warning — report figures are unaffected. Logged in the finance audit trail.')) return;
  try {
    const res = await fetch(API + '/settings/gp-thresholds', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ warn_gp_pct: pct, changed_by: String(currentUser.employee_id), changed_by_name: currentUser.name }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Failed to save.'); return; }
    const live = document.getElementById('gp-warn-live'); if (live) live.textContent = pct + '%';
    alert('Upload warning threshold set to ' + pct + '%.');
  } catch (e) { alert('Error: ' + e.message); }
}

// Re-render the modal instantly from a fast exclusions refetch, then refresh
// the (heavy) sales-data GP card in the background.
async function _gpRefreshAll() {
  const body = document.querySelector('#sa-gp-excl-modal [data-gp-body]');
  if (body) body.style.opacity = '0.55';
  try {
    const ex = await fetch(_gpExclUrl(null)).then(function (r) { return r.json(); });
    _gpExclusions = ex;
    _gpPreview = null;
    _gpRenderBadge();
    _gpRenderModal();
  } catch (e) {
    console.error('gp exclusions refresh error', e);
    if (body) body.style.opacity = '1';
  }
  _gpRefreshSalesCard();
}

// Background refresh of the Sales Analysis GP summary card (heavy aggregation).
async function _gpRefreshSalesCard() {
  let url = API + '/excel-upload/sales-data?from_date=' + _saFilters.from + '&to_date=' + _saFilters.to + '&cap_gold=' + _saCapGold;
  if (_saFilters.branch) url += '&branch=' + encodeURIComponent(_saFilters.branch);
  if (_saFilters.articleTypes) url += '&article_types=' + encodeURIComponent(_saFilters.articleTypes);
  try {
    const sd = await fetch(url).then(function (r) { return r.json(); });
    _salesData = sd;
    renderSummaryCards(_salesData.summary);
    _gpRenderBadge();
    _gpUpdatePreviewReadout();
  } catch (e) {
    console.error('gp sales-card refresh error', e);
  }
}

function renderOverview(data) {
  const div = document.getElementById('sa-results');
  if (!data.salespeople || data.salespeople.length === 0) {
    div.innerHTML = '<div style="padding:30px;text-align:center;color:#888">No data found for the selected date range.</div>';
    return;
  }

  let html = '';

  // Branch cards
  if (data.branch_totals && data.branch_totals.length > 1) {
    html += '<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e">Store Performance by Branch</h4>';
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin-bottom:20px">';
    data.branch_totals.forEach(b => {
      const margin = b.sales_amount > 0 ? ((b.profit / b.sales_amount) * 100).toFixed(1) : '0.0';
      html += `<div style="background:#fff;border:1px solid #e0e0e0;border-radius:8px;padding:14px;border-left:4px solid #1a1a2e">`;
      html += `<div style="font-weight:700;color:#1a1a2e;font-size:14px;margin-bottom:8px">${b.branch}</div>`;
      html += `<div style="font-size:12px;color:#555;line-height:1.9">`;
      html += `Sales: <strong style="color:#4361ee">AED ${b.sales_amount.toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
      html += `Turnover: <strong>AED ${b.turnover_net.toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
      html += `Gross Wt: <strong>${b.gross_wt.toLocaleString(undefined,{minimumFractionDigits:3})} gm</strong><br>`;
      html += `Gross Profit: <strong style="color:${b.profit>=0?'#2d6a4f':'#e76f51'}">AED ${b.profit.toLocaleString(undefined,{minimumFractionDigits:2})}</strong> (${margin}%)<br>`;
      html += `Bills: <strong>${b.bills}</strong> &bull; Salespeople: <strong>${b.salespeople_count}</strong>`;
      html += `</div></div>`;
    });
    html += '</div>';
  }

  // Top salespeople table
  html += '<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e">Salesperson Rankings</h4>';
  html += renderSpTable(data.salespeople, true);

  div.innerHTML = html;
}


function renderBranchComparison(data) {
  const div = document.getElementById('sa-results');
  if (!data.branch_totals || data.branch_totals.length === 0) {
    div.innerHTML = '<div style="padding:30px;text-align:center;color:#888">No branch data found.</div>';
    return;
  }

  let html = '<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e">Branch Comparison</h4>';
  html += '<div style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="branch-comparison-table">';
  html += '<thead><tr style="background:#1a1a2e;color:#fff">';
  html += '<th style="padding:10px 12px;text-align:left">Branch</th>';
  html += '<th style="padding:10px 8px;text-align:right">Bills</th>';
  html += '<th style="padding:10px 8px;text-align:right">Salespeople</th>';
  html += '<th style="padding:10px 8px;text-align:right">Gross Wt (gm)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Sales (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Turnover (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Making Charge</th>';
  html += '<th style="padding:10px 8px;text-align:right">Gross Profit (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Margin %</th>';
  html += '</tr></thead><tbody>';

  let grandTotals = {bills:0, sp:0, gw:0, sales:0, turn:0, mc:0, profit:0};

  data.branch_totals.forEach((b, i) => {
    const margin = b.sales_amount > 0 ? ((b.profit / b.sales_amount) * 100).toFixed(1) : '0.0';
    const bg = i % 2 === 0 ? '#fff' : '#f8f9fa';
    html += `<tr style="background:${bg}">`;
    html += `<td style="padding:8px 12px;border-bottom:1px solid #e0e0e0;font-weight:700">${b.branch}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${b.bills.toLocaleString()}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${b.salespeople_count}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${b.gross_wt.toLocaleString(undefined,{minimumFractionDigits:3})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">${b.sales_amount.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">${b.turnover_net.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${b.collected_making.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;color:${b.profit>=0?'#2d6a4f':'#e76f51'};font-weight:600">${b.profit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">${margin}%</td>`;
    html += '</tr>';

    grandTotals.bills += b.bills;
    grandTotals.sp += b.salespeople_count;
    grandTotals.gw += b.gross_wt;
    grandTotals.sales += b.sales_amount;
    grandTotals.turn += b.turnover_net;
    grandTotals.mc += b.collected_making;
    grandTotals.profit += b.profit;
  });

  // Grand total row
  const gMargin = grandTotals.sales > 0 ? ((grandTotals.profit / grandTotals.sales) * 100).toFixed(1) : '0.0';
  html += '<tr style="background:#e8eaf6;font-weight:700">';
  html += '<td style="padding:10px 12px;border-top:2px solid #1a1a2e">TOTAL</td>';
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.bills.toLocaleString()}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.sp}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.gw.toLocaleString(undefined,{minimumFractionDigits:3})}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.sales.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.turn.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${grandTotals.mc.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right;color:${grandTotals.profit>=0?'#2d6a4f':'#e76f51'}">${grandTotals.profit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:10px 8px;border-top:2px solid #1a1a2e;text-align:right">${gMargin}%</td>`;
  html += '</tr>';

  html += '</tbody></table></div>';
  div.innerHTML = html;
}


function renderSalespersonView(data) {
  const div = document.getElementById('sa-results');
  if (!data.salespeople || data.salespeople.length === 0) {
    div.innerHTML = '<div style="padding:30px;text-align:center;color:#888">No salesperson data found for the selected date range.</div>';
    return;
  }

  let html = '<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e">Salesperson Breakdown</h4>';
  html += renderSpTable(data.salespeople, false);
  div.innerHTML = html;
}


function renderSpTable(people, showBranch) {
  let html = '<div style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="salesperson-analysis-table">';

  // Detect which categories exist
  const catSet = new Set();
  people.forEach(p => {
    Object.keys(p.categories).forEach(c => catSet.add(c));
  });
  const catOrder = ['GJW','GCGB','DJW','UDJW','PRJW','PTJW','SJW','SCSB','OTHER'];  // pt.388 — silver gets its own columns
  const activeCats = catOrder.filter(c => catSet.has(c));

  const catColors = {
    'GJW': {bg:'#FFF8E1',color:'#92400e',label:'Gold - GJW'},
    'GCGB': {bg:'#FFF3E0',color:'#E65100',label:'Gold - Coins/Bars'},
    'DJW': {bg:'#E3F2FD',color:'#1565C0',label:'Diamond (DJW)'},
    'UDJW': {bg:'#F3E5F5',color:'#6A1B9A',label:'Uncut (UDJW)'},
    'PRJW': {bg:'#FCE4EC',color:'#880E4F',label:'Precious (PRJW)'},
    'PTJW': {bg:'#ECEFF1',color:'#546E7A',label:'Platinum (PTJW)'},
    'SJW': {bg:'#F1F5F9',color:'#475569',label:'Silver Jewellery (SJW)'},
    'SCSB': {bg:'#E2E8F0',color:'#334155',label:'Silver Coins/Bullion (SCSB)'},
    'OTHER': {bg:'#f0f0f0',color:'#555',label:'Other'}
  };

  // Header row 1
  html += '<thead><tr style="background:#f0f2f5;text-align:center">';
  html += '<th rowspan="2" style="padding:8px;border:1px solid #e0e0e0;text-align:left;min-width:140px;position:sticky;left:0;background:#f0f2f5;z-index:1">Sales Person</th>';
  if (showBranch) {
    html += '<th rowspan="2" style="padding:8px;border:1px solid #e0e0e0;text-align:left;min-width:80px">Branch</th>';
  }

  activeCats.forEach(cat => {
    const c = catColors[cat] || catColors['OTHER'];
    html += `<th colspan="5" style="padding:6px;border:1px solid #e0e0e0;background:${c.bg};color:${c.color}">${c.label}</th>`;
  });
  html += '<th colspan="4" style="padding:6px;border:1px solid #e0e0e0;background:#E8F5E9;color:#2E7D32">TOTALS</th>';
  html += '</tr>';

  // Header row 2
  html += '<tr style="background:#f8f8f8;text-align:center;font-size:11px">';
  const subH = ['Bills','Gross Wt','Net Wt','Sale Amt','GP'];
  for (let i = 0; i < activeCats.length; i++) {
    subH.forEach(h => {
      html += `<th style="padding:4px 5px;border:1px solid #e0e0e0;white-space:nowrap">${h}</th>`;
    });
  }
  ['Bills','Gross Wt','Sale Amt','GP'].forEach(h => {
    html += `<th style="padding:4px 5px;border:1px solid #e0e0e0;font-weight:700;white-space:nowrap">${h}</th>`;
  });
  html += '</tr></thead><tbody>';

  // Grand totals tracker
  const grand = {};
  activeCats.forEach(c => { grand[c] = {b:0,gw:0,nw:0,sa:0,p:0}; });
  grand._total = {b:0,gw:0,sa:0,p:0};

  people.forEach(p => {
    html += '<tr>';
    html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;font-weight:600;position:sticky;left:0;background:#fff;z-index:1">${p.sales_person}</td>`;
    if (showBranch) {
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;font-size:11px">${p.branch}</td>`;
    }

    activeCats.forEach(cat => {
      const d = p.categories[cat];
      const bills = d ? d.bills : 0;
      const gw = d ? d.gross_wt : 0;
      const nw = d ? d.net_wt : 0;
      const sa = d ? d.sales_amount : 0;
      const pr = d ? d.profit : 0;

      grand[cat].b += bills;
      grand[cat].gw += gw;
      grand[cat].nw += nw;
      grand[cat].sa += sa;
      grand[cat].p += pr;

      html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${bills}</td>`;
      html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${gw.toFixed(3)}</td>`;
      html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${nw.toFixed(3)}</td>`;
      html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;font-weight:600">${sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
      html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;color:${pr>=0?'#2d6a4f':'#e76f51'}">${pr.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    });

    // Totals
    grand._total.b += p.total_bills;
    grand._total.gw += p.total_gross_wt;
    grand._total.sa += p.total_sales_amount;
    grand._total.p += p.total_profit;

    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;font-weight:700">${p.total_bills}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;font-weight:700">${p.total_gross_wt.toFixed(3)}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;font-weight:700">${p.total_sales_amount.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;font-weight:700;color:${p.total_profit>=0?'#2d6a4f':'#e76f51'}">${p.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += '</tr>';
  });

  // Grand total row
  html += '<tr style="background:#e8eaf6;font-weight:700">';
  html += '<td style="padding:8px;border:1px solid #e0e0e0;position:sticky;left:0;background:#e8eaf6;z-index:1">STORE TOTAL</td>';
  if (showBranch) html += '<td style="padding:8px;border:1px solid #e0e0e0"></td>';

  activeCats.forEach(cat => {
    const g = grand[cat];
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${g.b}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${g.gw.toFixed(3)}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${g.nw.toFixed(3)}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${g.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;color:${g.p>=0?'#2d6a4f':'#e76f51'}">${g.p.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  });

  const gt = grand._total;
  html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${gt.b}</td>`;
  html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${gt.gw.toFixed(3)}</td>`;
  html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right">${gt.sa.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += `<td style="padding:4px 5px;border:1px solid #e0e0e0;text-align:right;color:${gt.p>=0?'#2d6a4f':'#e76f51'}">${gt.p.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
  html += '</tr>';

  html += '</tbody></table></div>';

  // Legend
  html += '<div style="margin-top:10px;font-size:11px;color:#888;display:flex;gap:14px;flex-wrap:wrap">';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FFF8E1;border:1px solid #D4A017;border-radius:2px;margin-right:4px"></span>GJW = Gold Jewellery</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FFF3E0;border:1px solid #E65100;border-radius:2px;margin-right:4px"></span>GCGB = Coins/Bars</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#E3F2FD;border:1px solid #1565C0;border-radius:2px;margin-right:4px"></span>DJW = Diamond</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#F3E5F5;border:1px solid #6A1B9A;border-radius:2px;margin-right:4px"></span>UDJW = Uncut</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#FCE4EC;border:1px solid #880E4F;border-radius:2px;margin-right:4px"></span>PRJW = Precious</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#F1F5F9;border:1px solid #475569;border-radius:2px;margin-right:4px"></span>SJW = Silver Jewellery</span>';
  html += '<span><span style="display:inline-block;width:10px;height:10px;background:#E2E8F0;border:1px solid #334155;border-radius:2px;margin-right:4px"></span>SCSB = Silver Coins/Bullion</span>';
  html += '</div>';

  return html;
}


// pt.387 — Upload History state: kind filter (gold | diamond | silver), search, page size ("Show more").
var _uhState = { kind: 'all', q: '', limit: 10, days: 21 };
function _uhSetKind(k) { _uhState.kind = k; _uhState.limit = 10; loadSalesUploadHistory(); }
function _uhSearch(v) { _uhState.q = (v || '').trim(); _uhState.limit = 10; _uhState._focusSearch = true; clearTimeout(_uhState._t); _uhState._t = setTimeout(loadSalesUploadHistory, 350); }
function _uhMore(n) { _uhState.limit += (n || 20); loadSalesUploadHistory(); }
function _uhDays(d) { _uhState.days = d; renderUploadCoverage(); }
const _UH_KINDS = { gold: { label: 'Gold', color: '#B7791F', bg: '#FFF8E1' }, diamond: { label: 'Diamond', color: '#1565C0', bg: '#E3F2FD' }, silver: { label: 'Silver', color: '#475569', bg: '#F1F5F9' } };

// pt.387 — "Daily upload check": one cell per sale date × kind. Red = a past date with no rows of that kind
// (the upload is pending), amber = yesterday (due today), grey = today (due tomorrow), green = rows present.
async function renderUploadCoverage() {
  const host = document.getElementById('sa-upload-coverage');
  if (!host) return;
  try {
    const res = await fetch(API + '/excel-upload/coverage?days=' + _uhState.days);
    if (!res.ok) { host.innerHTML = ''; return; }
    const d = await res.json();
    const days = d.days || [];
    const kinds = ['gold', 'diamond', 'silver'];
    const pend = d.pending || {};
    const pendTxt = kinds.map(k => {
      const list = (pend[k] || []).map(x => fmtDate(x));
      return `<span data-testid="uh-pending-${k}" style="color:${list.length ? '#B42318' : '#166534'};font-weight:600">${_UH_KINDS[k].label}: ${list.length ? list.join(', ') : 'all uploaded'}</span>`;
    }).join(' &bull; ');
    let h = `<div data-testid="uh-coverage" style="margin:0 0 14px;padding:10px 12px;border:1px solid ${d.pending_total ? '#FECACA' : '#BBF7D0'};border-left:4px solid ${d.pending_total ? '#B42318' : '#166534'};border-radius:8px;background:#fff">`;
    h += `<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px"><div style="font-size:13px;font-weight:700;color:#1a1a2e"><i class="fa fa-calendar-check" style="margin-right:6px;color:${d.pending_total ? '#B42318' : '#166534'}"></i>Daily upload check — last ${days.length} days` +
      `<span data-testid="uh-pending-total" style="margin-left:8px;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;background:${d.pending_total ? '#FEE2E2' : '#DCFCE7'};color:${d.pending_total ? '#B42318' : '#166534'}">${d.pending_total ? d.pending_total + ' pending' : 'nothing pending'}</span></div>`;
    h += '<div style="display:flex;gap:4px">' + [14, 21, 30, 60].map(n => `<button onclick="_uhDays(${n})" data-testid="uh-days-${n}" style="border-radius:999px;padding:2px 9px;font-size:10px;font-weight:700;border:1.5px solid ${_uhState.days === n ? '#4361ee;background:#4361ee;color:#fff' : '#e2e8f0;background:#fff;color:#475569'};cursor:pointer">${n} d</button>`).join('') + '</div></div>';
    h += `<div data-testid="uh-pending-summary" style="font-size:11px;color:#475569;margin-bottom:8px">Pending uploads → ${pendTxt}</div>`;
    h += '<div style="overflow-x:auto"><table style="border-collapse:collapse;font-size:10px"><thead><tr><th style="text-align:left;padding:2px 6px;color:#64748b;font-weight:600">Sale date</th>';
    days.forEach(x => { const dd = x.date.slice(8, 10) + '/' + x.date.slice(5, 7); h += `<th style="padding:2px 3px;color:${x.is_today ? '#4361ee' : '#64748b'};font-weight:${x.is_today ? 700 : 500};white-space:nowrap" title="${x.weekday} ${fmtDate(x.date)}">${dd}<div style="font-size:8px;color:#94a3b8">${x.weekday.slice(0, 2)}</div></th>`; });
    h += '</tr></thead><tbody>';
    kinds.forEach(k => {
      h += `<tr><td style="padding:3px 6px;font-weight:700;color:${_UH_KINDS[k].color};white-space:nowrap">${_UH_KINDS[k].label}</td>`;
      days.forEach(x => {
        const c = (x.kinds || {})[k] || {};
        const st = c.status;
        const bg = st === 'ok' ? '#DCFCE7' : st === 'missing' ? '#FEE2E2' : st === 'due' ? '#FEF3C7' : '#F1F5F9';
        const fg = st === 'ok' ? '#166534' : st === 'missing' ? '#B42318' : st === 'due' ? '#92400E' : '#94A3B8';
        const icon = st === 'ok' ? '&#10003;' : st === 'missing' ? '!' : st === 'due' ? '&#8230;' : '&middot;';
        const tip = st === 'ok' ? `${c.rows} ${_UH_KINDS[k].label} rows for ${fmtDate(x.date)}` + (c.file ? ` — ${c.file}` + (c.uploaded_at ? ` (uploaded ${fmtDateTime(c.uploaded_at)})` : '') : '')
          : st === 'missing' ? `${_UH_KINDS[k].label} upload for ${fmtDate(x.date)} is PENDING — no rows in the system`
          : st === 'due' ? `${_UH_KINDS[k].label} for ${fmtDate(x.date)} (yesterday) — due today` : `Today — upload tomorrow`;
        h += `<td data-testid="uh-cov-${k}-${x.date}" data-status="${st}" title="${tip.replace(/"/g, '&quot;')}" style="padding:0 2px"><div style="width:22px;height:20px;line-height:20px;text-align:center;border-radius:4px;background:${bg};color:${fg};font-weight:800;font-size:11px;cursor:default">${icon}</div></td>`; // date-fmt-ok (test-id key, not a shown date)
      });
      h += '</tr>';
    });
    h += '</tbody></table></div>';
    h += '<div style="font-size:10px;color:#94a3b8;margin-top:6px">&#10003; rows present &nbsp; <span style="color:#92400E">&#8230; yesterday, due today</span> &nbsp; <span style="color:#B42318">! pending — no upload for that date</span> &nbsp; &middot; today. Hover a cell for the file and upload time.</div>';
    h += '<div id="uh-alert-line" data-testid="uh-alert-line" style="font-size:11px;color:#475569;margin-top:8px;padding-top:8px;border-top:1px dashed #e2e8f0"></div>';
    h += '</div>';
    host.innerHTML = h;
    renderPendingAlertLine();
  } catch (e) { host.innerHTML = ''; }
}

// pt.388 — the 21:00 pending-upload WhatsApp: who gets it, last run, dry-run preview.
async function renderPendingAlertLine() {
  const el = document.getElementById('uh-alert-line');
  if (!el) return;
  try {
    const res = await fetch(API + '/excel-upload/pending-alert/status');
    if (!res.ok) { el.innerHTML = ''; return; }
    const d = await res.json();
    const canEdit = _saIsHO();
    const names = (d.recipients || []).map(r => `<span data-testid="uh-alert-recipient-${_saEsc(r.employee_id)}" style="display:inline-flex;align-items:center;gap:4px;background:${r.source === 'listed' ? '#F0FDF4' : '#F8FAFC'};border:1px solid ${r.source === 'listed' ? '#BBF7D0' : '#E2E8F0'};border-radius:999px;padding:1px 8px;margin:1px 2px;font-size:10.5px">${_saEsc(r.name || r.employee_id)} (${_saEsc(r.employee_id)})${r.source === 'uploader' ? ' <span style="color:#64748b" title="recent uploader">uploader</span>' : ''}${r.mobile ? '' : ' <span style="color:#B42318" title="no mobile on file">no mobile</span>'}${canEdit && r.source === 'listed' ? `<button onclick="_uhAlertRemove('${_saEsc(r.employee_id)}')" data-testid="uh-alert-remove-${_saEsc(r.employee_id)}" title="Remove" style="border:0;background:transparent;color:#B42318;cursor:pointer;font-size:11px;padding:0 2px;line-height:1">&times;</button>` : ''}</span>`).join('') || '<span style="color:#B42318">nobody — add an employee ID below</span>';
    const lr = d.last_run && !d.last_run.dry_run ? d.last_run : null;
    const lrTxt = lr ? `last run ${fmtDateTime(lr.at)} — ${lr.skipped ? _saEsc(lr.skipped) : 'sent to ' + (lr.recipients || []).length + ' · missing ' + ((lr.missing || []).join(', ') || 'none')}` : 'no real run yet';
    const miss = (d.missing_now || []);
    const crm = d.crm || {};
    const crmTxt = crm.stale
      ? ` <span style="color:#B42318;font-weight:700" data-testid="uh-alert-crm">· CRM customer data ${crm.last_at ? crm.days + ' days old (last ' + fmtDate(String(crm.last_at).slice(0, 10)) + ')' : 'never uploaded'} — included in tonight's reminder</span>`
      : (crm.last_at ? ` <span style="color:#64748b" data-testid="uh-alert-crm">· CRM data ${crm.days === 0 ? 'uploaded today' : crm.days + ' day' + (crm.days === 1 ? '' : 's') + ' old'} (flagged after ${crm.stale_after_days} days)</span>` : '');
    const now = (miss.length ? `<span style="color:#B42318;font-weight:700">tonight's alert would list: ${miss.map(k => _UH_KINDS[k].label).join(', ')} for ${fmtDate(d.yesterday)}</span>` : `<span style="color:#166534;font-weight:700">yesterday (${fmtDate(d.yesterday)}) is complete${crm.stale ? '' : ' — no alert tonight'}</span>`) + crmTxt;
    const incl = !!(d.settings && d.settings.include_uploaders);
    const editRow = canEdit
      ? `<div style="margin-top:4px;display:flex;align-items:center;gap:6px;flex-wrap:wrap"><input id="uh-alert-add-id" data-testid="uh-alert-add-id" placeholder="Employee ID e.g. 007" maxlength="12" style="width:140px;border:1px solid #e2e8f0;border-radius:6px;padding:2px 8px;font-size:11px" onkeydown="if(event.key==='Enter'){_uhAlertAdd();}">` +
        `<button onclick="_uhAlertAdd()" data-testid="uh-alert-add" style="background:#1A1A2E;color:#fff;border:0;padding:3px 10px;border-radius:999px;cursor:pointer;font-size:10px;font-weight:700">Add recipient</button>` +
        `<label style="font-size:10.5px;color:#475569;display:inline-flex;align-items:center;gap:4px;cursor:pointer"><input type="checkbox" data-testid="uh-alert-include-uploaders" ${incl ? 'checked' : ''} onchange="_uhAlertSave({include_uploaders:this.checked})"> also notify whoever uploaded a sales file in the last ${d.settings && d.settings.uploader_window_days || 30} days</label>` +
        `<span id="uh-alert-edit-msg" data-testid="uh-alert-edit-msg" style="font-size:10.5px;color:#B42318"></span></div>`
      : '';
    const sw = d.scheme_weekly || {};
    const swTxt = `<div style="margin-top:3px;color:#64748b" data-testid="uh-alert-scheme-weekly"><i class="fas fa-calendar-week" style="margin-right:4px"></i>The same people also get the <b>Monday 14:00</b> nudge when the week's Scheme Installment Report is not uploaded${sw.enabled === false ? ' <span style="color:#B42318;font-weight:700">(OFF)</span>' : ''} — ${sw.check && sw.check.uploaded_this_week ? '<span style="color:#166534">this week\'s report is in</span>' : '<span style="color:#B42318">not uploaded yet this week</span>'} · manage it on <a href="#" onclick="navigate('scheme-customers');return false;" style="color:#9D174D;font-weight:700">Scheme Customers</a>.</div>`;
    el.innerHTML = `<i class="fab fa-whatsapp" style="color:#25D366;margin-right:4px"></i><b>21:00 reminder</b> ${d.settings && d.settings.enabled ? '' : '<span style="color:#B42318;font-weight:700">(OFF)</span> '}— if yesterday's Gold / Diamond / Silver file is still missing <b>or CRM customer data is ${crm.stale_after_days || 10}+ days old</b>, the people listed here get a WhatsApp + in-app alert. ` +
      `${now}${d.already_sent_for_yesterday ? ' <span style="color:#64748b">(already sent)</span>' : ''}<br>` +
      `<span style="color:#64748b">Goes to:</span> <span data-testid="uh-alert-recipients">${names}</span> &middot; <span style="color:#64748b" data-testid="uh-alert-last">${lrTxt}</span> ` +
      `<button onclick="_uhAlertPreview()" data-testid="uh-alert-preview" style="margin-left:6px;background:#fff;color:#166534;border:1.5px solid #86efac;padding:2px 10px;border-radius:999px;cursor:pointer;font-size:10px;font-weight:700">Preview message</button>` +
      (canEdit ? `<button onclick="_uhAlertToggle(${d.settings && d.settings.enabled ? 'false' : 'true'})" data-testid="uh-alert-toggle" style="margin-left:4px;background:#fff;color:#475569;border:1.5px solid #e2e8f0;padding:2px 10px;border-radius:999px;cursor:pointer;font-size:10px;font-weight:700">${d.settings && d.settings.enabled ? 'Turn off' : 'Turn on'}</button>` : '') +
      editRow + swTxt +
      `<div id="uh-alert-preview-box" data-testid="uh-alert-preview-box"></div>`;
    el._alertRecipients = (d.settings && d.settings.recipients) || [];
  } catch (e) { el.innerHTML = ''; }
}

function _saIsHO() {
  if (typeof currentUser === 'undefined' || !currentUser) return false;
  const role = String(currentUser.role || '').toLowerCase();
  return !!currentUser.is_admin || ['hr', 'admin', 'ceo', 'md', 'chairman', 'coo'].indexOf(role) >= 0 || String(currentUser.employee_id).toLowerCase() === 'superadmin';
}

async function _uhAlertSave(body) {
  const msg = document.getElementById('uh-alert-edit-msg');
  try {
    const res = await fetch(API + '/excel-upload/pending-alert/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) { if (msg) msg.textContent = d.detail || 'Could not update'; return false; }
    renderPendingAlertLine();
    return true;
  } catch (e) { if (msg) msg.textContent = 'Could not update'; return false; }
}

function _uhAlertAdd() {
  const inp = document.getElementById('uh-alert-add-id'); const el = document.getElementById('uh-alert-line');
  if (!inp || !el) return;
  const id = String(inp.value || '').trim(); if (!id) return;
  const cur = (el._alertRecipients || []).slice();
  if (cur.indexOf(id) < 0) cur.push(id);
  _uhAlertSave({ recipients: cur });
}

function _uhAlertRemove(id) {
  const el = document.getElementById('uh-alert-line'); if (!el) return;
  _uhAlertSave({ recipients: (el._alertRecipients || []).filter(x => x !== id) });
}

async function _uhAlertPreview() {
  const box = document.getElementById('uh-alert-preview-box'); if (!box) return;
  box.innerHTML = '<span style="color:#64748b">Building preview…</span>';
  try {
    const res = await fetch(API + '/excel-upload/pending-alert/run?dry_run=true', { method: 'POST' });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) { box.innerHTML = `<span style="color:#B42318">${_saEsc(d.detail || 'Could not preview')}</span>`; return; }
    box.innerHTML = d.message
      ? `<pre data-testid="uh-alert-message" style="white-space:pre-wrap;background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;padding:8px 10px;font-size:11px;color:#14532D;margin:6px 0 0;font-family:inherit">${_saEsc(d.message)}</pre><div style="font-size:10px;color:#64748b;margin-top:3px">Dry run — nothing was sent. Would go to ${(d.recipients || []).length} recipient${(d.recipients || []).length === 1 ? '' : 's'}.</div>`
      : `<div data-testid="uh-alert-message" style="color:#166534;font-size:11px;margin-top:6px">All three files for ${fmtDate(d.sale_date)} are in — the 21:00 run would send nothing.</div>`;
  } catch (e) { box.innerHTML = '<span style="color:#B42318">Could not preview</span>'; }
}

async function _uhAlertToggle(on) {
  try {
    const res = await fetch(API + '/excel-upload/pending-alert/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: on }) });
    if (!res.ok) { const d = await res.json().catch(() => ({})); alert(d.detail || 'Could not update'); return; }
    renderPendingAlertLine();
  } catch (e) { alert('Could not update'); }
}

async function loadSalesUploadHistory() {
  const div = document.getElementById('sa-upload-history');
  if (!div) return;
  try {
    const qs = `limit=${_uhState.limit}&kind=${encodeURIComponent(_uhState.kind)}` + (_uhState.q ? `&q=${encodeURIComponent(_uhState.q)}` : '');
    const res = await fetch(API + '/excel-upload/history?' + qs);
    if (!res.ok) return;
    const data = await res.json();
    if ((!data.uploads || data.uploads.length === 0) && _uhState.kind === 'all' && !_uhState.q) {
      div.innerHTML = '<p style="color:#888;font-size:12px">No upload history yet. Upload your first Excel file above.</p>';
      return;
    }
    const total = data.total != null ? data.total : (data.uploads || []).length;
    let html = '<div id="sa-upload-coverage"></div>';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 8px">';
    html += '<h4 style="margin:0;font-size:14px;font-weight:600;color:#1a1a2e">Upload History <span data-testid="uh-count" style="font-size:11px;font-weight:500;color:#64748b">— showing ' + Math.min(data.uploads.length, total) + ' of ' + total + '</span></h4>';
    html += '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">';
    [['all', 'All'], ['gold', 'Gold'], ['diamond', 'Diamond'], ['silver', 'Silver']].forEach(([k, lbl]) => {
      const on = _uhState.kind === k; const col = k === 'all' ? '#1a1a2e' : _UH_KINDS[k].color;
      html += `<button onclick="_uhSetKind('${k}')" data-testid="uh-kind-${k}" style="border-radius:999px;padding:3px 11px;font-size:11px;font-weight:700;border:1.5px solid ${on ? col + ';background:' + col + ';color:#fff' : '#e2e8f0;background:#fff;color:' + col};cursor:pointer">${lbl}</button>`;
    });
    html += `<input data-testid="uh-search" value="${_saEsc(_uhState.q)}" oninput="_uhSearch(this.value)" placeholder="Find a file or date (e.g. 17/10)" style="padding:4px 9px;border:1px solid #e2e8f0;border-radius:999px;font-size:11px;width:200px">`;
    html += '</div></div>';
    if (!data.uploads.length) {
      html += '<p data-testid="uh-empty" style="color:#888;font-size:12px;padding:10px;border:1px dashed #e2e8f0;border-radius:8px">No uploads match this filter.</p>';
    }
    html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="upload-history-table">';
    html += '<thead><tr style="background:#f0f2f5">';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0;text-align:left">File</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Type</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">New Rows</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Duplicates</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Date Range</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Branches</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Uploaded</th>';
    html += '<th style="padding:6px 8px;border:1px solid #e0e0e0">Action</th>';
    html += '</tr></thead><tbody>';
    data.uploads.forEach(u => {
      const kind = u.kind || (u.file_type === 'gold' ? 'gold' : 'diamond');
      const kc = _UH_KINDS[kind] || _UH_KINDS.gold;
      const typeLabel = `<span data-testid="uh-type-${u.upload_id || u.id || ''}" style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:10px;font-weight:700;background:${kc.bg};color:${kc.color};border:1px solid ${kc.color}33">${kc.label}${kind === 'diamond' ? '/Stone' : ''}</span>`;
      const dateRange = u.date_range ? `${fmtDate(u.date_range.from) || '?'} to ${fmtDate(u.date_range.to) || '?'}` : '-';
      const branches = (u.branches || []).join(', ') || '-';
      const date = u.created_at ? fmtDateTime(u.created_at) : '';
      // v208 (15/05/2026): surface the uploader's employee_id (or
      // "SUPERADMIN") alongside the timestamp so directors can audit who
      // pushed each file. Renders as "15/05/2026, 10:55 · by 050".
      // v212.5 (18/05/2026): prefer the backend-resolved `uploaded_by_display`
      // ("Name (id) — Role") for new uploads; falls back to raw created_by
      // for legacy rows that pre-date the v212.5 history endpoint change.
      const uploader = u.uploaded_by_display || u.created_by || u.uploaded_by || '';
      const uploaderChip = uploader ? `<div style="font-size:10px;color:#888;margin-top:2px">by <strong style="color:#555">${uploader}</strong></div>` : '';
      const uploadId = u.upload_id || u.id || '';
      const safeFileName = (u.file_name || '').replace(/'/g, "\\'");
      const diffMini = _uploadDiffMiniHtml(u.diff_vs_last);
      html += `<tr>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0">${u.file_name}${diffMini}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">${typeLabel}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center;color:#2d6a4f;font-weight:600">${u.new_rows_inserted || 0}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center;color:#888">${u.duplicates_skipped || 0}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center;font-size:11px">${dateRange}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center;font-size:11px">${branches}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center;font-size:11px">${date}${uploaderChip}</td>`;
      html += `<td style="padding:6px 8px;border:1px solid #e0e0e0;text-align:center">`;
      if (uploadId && (u.gp_flag_total || 0) > 0) {
        const openN = u.gp_flag_count || 0;
        const safeBatch = _saEsc(uploadId);
        html += openN > 0
          ? `<button onclick="gpFlagsOpenModal('${safeBatch}','${safeFileName}')" title="Rows whose GP is above the auto-cap % — review and accept genuine ones" style="background:#c1121f;color:#fff;border:none;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600;margin-right:6px" data-testid="gp-flags-${safeBatch}"><i class="fa fa-exclamation-triangle"></i> ${openN} profit warning${openN === 1 ? '' : 's'} · Review</button>`
          : `<button onclick="gpFlagsOpenModal('${safeBatch}','${safeFileName}')" title="All flagged rows of this upload are accepted or reclaimed" style="background:#e8f5e9;color:#2d6a4f;border:1px solid #a5d6a7;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600;margin-right:6px" data-testid="gp-flags-${safeBatch}"><i class="fa fa-check"></i> ${u.gp_flag_total} profit warning${u.gp_flag_total === 1 ? '' : 's'} reviewed</button>`;
      }
      if (uploadId && u.unassigned_count > 0 && typeof uaOpenModal === 'function') {
        html += `<button onclick="uaOpenModal('${uploadId}','${safeFileName}')" style="background:#B45309;color:#fff;border:none;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600;margin-right:6px" data-testid="fix-unassigned-${uploadId}" title="${u.unassigned_count} row(s) saved with no salesperson"><i class="fa fa-user-slash"></i> Unassigned: ${u.unassigned_count} · Fix</button>`;
      }
      if (uploadId) {
        html += `<button onclick="deleteUpload('${uploadId}','${safeFileName}')" style="background:#C04365;color:#fff;border:none;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600" data-testid="delete-upload-${uploadId}">Delete</button>`;
      }
      html += `</td>`;
      html += '</tr>';
    });
    html += '</tbody></table>';
    if (total > data.uploads.length) {
      const left = total - data.uploads.length;
      html += `<div style="text-align:center;margin-top:8px"><button onclick="_uhMore(20)" data-testid="uh-show-more" style="background:#fff;color:#4361ee;border:1.5px solid #4361ee;padding:5px 16px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700"><i class="fa fa-chevron-down"></i> Show ${Math.min(20, left)} more (${left} older upload${left === 1 ? '' : 's'})</button>` +
        (left > 20 ? ` <button onclick="_uhMore(${left})" data-testid="uh-show-all" style="background:#fff;color:#64748b;border:1.5px solid #e2e8f0;padding:5px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:600;margin-left:6px">Show all ${total}</button>` : '') + '</div>';
    }
    html += '<div style="margin-top:10px;text-align:right">';
    if (canSendReport()) {
      html += '<button onclick="promptDailySalesReport({ fromButton: true })" style="background:#0d7d4d;color:#fff;border:none;padding:6px 14px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600;margin-right:8px" data-testid="send-daily-report-btn"><i class="fa fa-paper-plane"></i> Send Daily Sales Report</button>';
    }
    html += '<button onclick="fixAllRecords()" title="Runs automatically after every upload — press only to re-run it manually" style="background:#1565C0;color:#fff;border:none;padding:6px 14px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600;margin-right:8px" data-testid="fix-all-records"><i class="fa fa-wrench"></i> Fix Everything <span style="font-weight:400;opacity:.8">(auto after upload)</span></button><button onclick="clearAllSalesData()" style="background:#666;color:#fff;border:none;padding:6px 14px;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600" data-testid="clear-all-sales">Clear All Sales Data</button></div>';
    html += '<div id="sa-report-status" data-testid="report-status-panel" style="margin-top:10px"></div>';
    html += '<div id="sa-data-quality"></div>';
    div.innerHTML = html;
    if (_uhState._focusSearch) { const inp = div.querySelector('[data-testid="uh-search"]'); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } _uhState._focusSearch = false; }
    renderUploadCoverage();
    renderDataQualityTrend();
    loadReportStatus();
  } catch(e) { /* ignore */ }
}


async function renderDataQualityTrend() {
  const host = document.getElementById('sa-data-quality');
  if (!host) return;
  try {
    const res = await fetch(API + '/excel-upload/data-quality-history?limit=20');
    if (!res.ok) { host.innerHTML = ''; return; }
    const d = await res.json();
    if (!d.uploads || d.uploads.length < 2) {
      host.innerHTML = '<p style="color:#94a3b8;font-size:11px;margin-top:12px">Data-quality trend appears after 2+ uploads with health snapshots.</p>';
      return;
    }
    const N = d.uploads.length;
    const spark = (vals, color) => {
      const W = 130, H = 26, mx = 100;
      const xs = i => (N <= 1 ? 0 : (i / (N - 1)) * (W - 2)) + 1;
      const ys = v => H - 2 - ((Math.max(0, Math.min(mx, v)) / mx) * (H - 4));
      let path = '', started = false, lastPt = null;
      vals.forEach((v, i) => {
        if (v == null) return;
        const cmd = started ? 'L' : 'M';
        path += `${cmd}${xs(i).toFixed(1)},${ys(v).toFixed(1)} `;
        started = true; lastPt = [xs(i), ys(v)];
      });
      const dot = lastPt ? `<circle cx="${lastPt[0].toFixed(1)}" cy="${lastPt[1].toFixed(1)}" r="2" fill="${color}"/>` : '';
      return `<svg width="${W}" height="${H}" style="vertical-align:middle;background:#F8FAFC;border-radius:3px"><path d="${path}" fill="none" stroke="${color}" stroke-width="1.5"/>${dot}</svg>`;
    };
    const rows = d.fields.map(f => {
      const numVals = d.uploads.map(u => (u.health[f.field] || {}).numeric_pct);
      const blankVals = d.uploads.map(u => (u.health[f.field] || {}).blank_pct);
      const lastNum = numVals[numVals.length - 1];
      const lastBlank = blankVals[blankVals.length - 1];
      const bad = (lastNum >= 20) || (lastBlank >= 50);
      return `<tr>
        <td style="padding:4px 10px 4px 0;color:#334155;font-weight:${bad ? '700' : '500'}">${bad ? '<span style="color:#b91c1c">&#9888;</span> ' : ''}${f.label}</td>
        <td style="padding:4px 6px">${spark(numVals, '#b91c1c')}</td>
        <td style="padding:4px 10px;text-align:right;color:${lastNum >= 20 ? '#b91c1c' : '#94a3b8'};font-weight:${lastNum >= 20 ? '600' : '400'}">${lastNum == null ? '-' : lastNum + '%'}</td>
        <td style="padding:4px 6px">${spark(blankVals, '#b45309')}</td>
        <td style="padding:4px 10px;text-align:right;color:${lastBlank >= 50 ? '#b45309' : '#94a3b8'};font-weight:${lastBlank >= 50 ? '600' : '400'}">${lastBlank == null ? '-' : lastBlank + '%'}</td>
      </tr>`;
    }).join('');
    host.innerHTML = `<div style="margin-top:16px" data-testid="data-quality-panel">
      <h4 style="margin:0 0 6px;font-size:14px;font-weight:600;color:#1a1a2e">Data Quality — attribute mapping (last ${N} uploads)</h4>
      <table style="border-collapse:collapse;font-size:11px">
        <thead><tr style="color:#64748b">
          <th style="text-align:left;padding:2px 10px 2px 0">Attribute</th>
          <th style="padding:2px 6px">Numeric% trend</th><th style="padding:2px 10px">now</th>
          <th style="padding:2px 6px">Blank% trend</th><th style="padding:2px 10px">now</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <div style="font-size:10px;color:#94a3b8;margin-top:4px">Red = % numeric (column likely mis-mapped). Amber = % blank (column missing). Oldest &#8594; newest.</div>
    </div>`;
  } catch (e) { /* ignore */ }
}


let _trendsChart = null;

async function loadMonthlyTrendsChart(fromDate, toDate, branch) {
  const container = document.getElementById('sa-trends-chart');
  const canvas = document.getElementById('trends-canvas');
  if (!container || !canvas) return;

  try {
    let url = API + `/excel-upload/monthly-trends?from_date=${fromDate}&to_date=${toDate}`;
    if (branch) url += `&branch=${encodeURIComponent(branch)}`;

    const res = await fetch(url);
    if (!res.ok) return;
    const data = await res.json();

    if (!data.months || data.months.length === 0) {
      container.style.display = 'none';
      return;
    }
    container.style.display = 'block';

    const labels = data.months.map(m => m.month);
    const salesData = data.months.map(m => m.sales_amount);
    const profitData = data.months.map(m => m.profit);
    const grossWtData = data.months.map(m => m.gross_wt);

    // Branch-wise datasets
    const allBranches = new Set();
    data.months.forEach(m => Object.keys(m.branches).forEach(b => allBranches.add(b)));
    const branchColors = {
      'BARSHA': '#4FC3F7', 'MUSSAFAH': '#e9c46a', 'KARAMA': '#2ecc71',
      'HAMDAN': '#e76f51', 'AL KARAMA': '#9b59b6', 'HO': '#e67e22'
    };

    if (_trendsChart) { _trendsChart.destroy(); _trendsChart = null; }

    const datasets = [
      {
        label: 'Total Sales (AED)',
        data: salesData,
        borderColor: '#4361ee',
        backgroundColor: 'rgba(67,97,238,0.1)',
        borderWidth: 3,
        tension: 0.3,
        fill: true,
        yAxisID: 'y'
      },
      {
        label: 'Gross Profit (AED)',
        data: profitData,
        borderColor: '#2d6a4f',
        backgroundColor: 'rgba(45,106,79,0.1)',
        borderWidth: 2,
        tension: 0.3,
        fill: false,
        yAxisID: 'y'
      }
    ];

    // Add branch-wise lines if multiple branches
    if (allBranches.size > 1 && !branch) {
      Array.from(allBranches).sort().forEach(br => {
        const color = branchColors[br] || '#999';
        datasets.push({
          label: br + ' Sales',
          data: data.months.map(m => (m.branches[br] || {}).sales_amount || 0),
          borderColor: color,
          borderWidth: 1.5,
          borderDash: [5, 3],
          tension: 0.3,
          fill: false,
          yAxisID: 'y'
        });
      });
    }

    const ctx = canvas.getContext('2d');
    _trendsChart = new Chart(ctx, {
      type: 'line',
      data: { labels, datasets },
      options: {
        responsive: true,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { position: 'bottom', labels: { font: { size: 11 }, boxWidth: 12 } },
          tooltip: {
            callbacks: {
              label: function(c) {
                return c.dataset.label + ': AED ' + c.parsed.y.toLocaleString(undefined, {minimumFractionDigits: 2});
              }
            }
          }
        },
        scales: {
          y: {
            type: 'linear',
            position: 'left',
            ticks: {
              callback: function(v) { return 'AED ' + (v / 1000000).toFixed(1) + 'M'; },
              font: { size: 10 }
            },
            grid: { color: 'rgba(0,0,0,0.06)' }
          },
          x: { ticks: { font: { size: 11 } } }
        }
      }
    });
  } catch(e) {
    console.error('Trends chart error:', e);
  }
}


// ============== UNDO DELETE SYSTEM ==============
let _pendingDelete = null; // {type: 'single'|'all', uploadId, fileName, timer, countdown, intervalId}

function showUndoBar(message, onConfirm, onUndo) {
  clearPendingDelete(); // cancel any existing pending delete

  let seconds = 15;
  const bar = document.createElement('div');
  bar.id = 'undo-delete-bar';
  bar.style.cssText = 'position:fixed;bottom:0;left:0;right:0;z-index:9999;background:#1a1a2e;color:#fff;padding:14px 24px;display:flex;align-items:center;justify-content:space-between;font-size:14px;box-shadow:0 -4px 20px rgba(0,0,0,0.3);animation:slideUp 0.3s ease';
  bar.innerHTML = `
    <div style="display:flex;align-items:center;gap:10px">
      <i class="fa fa-trash" style="color:#C04365"></i>
      <span id="undo-msg">${message}</span>
      <span id="undo-timer" style="background:#C04365;padding:2px 10px;border-radius:12px;font-weight:700;font-size:13px;min-width:32px;text-align:center">${seconds}s</span>
    </div>
    <button id="undo-btn" style="background:#fff;color:#1a1a2e;border:none;padding:8px 22px;border-radius:6px;cursor:pointer;font-weight:700;font-size:13px">Undo</button>
  `;

  // Add animation style
  if (!document.getElementById('undo-anim-style')) {
    const style = document.createElement('style');
    style.id = 'undo-anim-style';
    style.textContent = '@keyframes slideUp{from{transform:translateY(100%)}to{transform:translateY(0)}}';
    document.head.appendChild(style);
  }

  document.body.appendChild(bar);

  // Progress bar
  const progress = document.createElement('div');
  progress.style.cssText = 'position:absolute;bottom:0;left:0;height:3px;background:#C04365;transition:width 1s linear;width:100%';
  bar.appendChild(progress);

  const intervalId = setInterval(() => {
    seconds--;
    const timerEl = document.getElementById('undo-timer');
    if (timerEl) timerEl.textContent = seconds + 's';
    progress.style.width = ((seconds / 15) * 100) + '%';
    if (seconds <= 0) {
      clearInterval(intervalId);
      removeUndoBar();
      onConfirm();
      _pendingDelete = null;
    }
  }, 1000);

  document.getElementById('undo-btn').onclick = () => {
    clearInterval(intervalId);
    removeUndoBar();
    if (onUndo) onUndo();
    _pendingDelete = null;
  };

  _pendingDelete = { intervalId };
}

function removeUndoBar() {
  const bar = document.getElementById('undo-delete-bar');
  if (bar) bar.remove();
}

function clearPendingDelete() {
  if (_pendingDelete) {
    clearInterval(_pendingDelete.intervalId);
    removeUndoBar();
    _pendingDelete = null;
  }
}

// Delete a specific upload and its associated sales records
async function deleteUpload(uploadId, fileName) {
  if (!confirm(`Delete "${fileName}" and all its sales records?`)) return;

  // Visually remove the row immediately
  const btn = document.querySelector(`[data-testid="delete-upload-${uploadId}"]`);
  const row = btn ? btn.closest('tr') : null;
  if (row) row.style.cssText = 'opacity:0.3;pointer-events:none;transition:opacity 0.3s';

  showUndoBar(
    `Deleting "${fileName}"...`,
    async () => {
      // Actually delete after 15s
      try {
        const res = await fetch(API + `/excel-upload/upload/${uploadId}?confirm=YES`, { method: 'DELETE' });
        if (!res.ok) { const err = await res.json(); alert('Error: ' + (err.detail || 'Delete failed')); }
        else {
          const data = await res.json();
          alert(`Deleted: ${data.deleted_sales_records} sales records from "${fileName}"`);
        }
      } catch(e) { alert('Error deleting upload: ' + e.message); }
      navigate('sales-analysis');
    },
    () => {
      // Undo — restore the row
      if (row) row.style.cssText = '';
    }
  );
}

// Fix Everything — advanced matching to fix all record fields
async function fixAllRecords() {
  if (!confirm('Fix Everything?\n\nThis will scan ALL sales records and fix:\n• Article types (OTHER → correct type)\n• Categories (derive from article type)\n• Purity values (re-derive from product name)\n• Missing numeric fields (backfill zeros)\n• Fingerprints (for dedup)')) return;
  const btn = document.querySelector('[data-testid="fix-all-records"]');
  const origHTML = btn ? btn.innerHTML : '';
  try {
    if (btn) { btn.disabled = true; btn.style.background='#D97706'; btn.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Fixing... please wait'; }

    const res = await fetch(API + '/excel-upload/fix-all?confirm=YES', { method: 'POST' });
    if (!res.ok) { const err = await res.json(); alert('Error: ' + (err.detail || 'Fix All failed')); return; }
    const data = await res.json();
    const s = data.stats || {};

    const totalFixes = (s.article_type_fixed||0) + (s.category_fixed||0) + (s.purity_fixed||0) + (s.missing_fields_backfilled||0) + (s.fingerprint_backfilled||0);

    if (totalFixes === 0) {
      if (btn) { btn.style.background='#2d6a4f'; btn.innerHTML = '<i class="fa fa-check"></i> All Good — Nothing to Fix'; btn.disabled = true; }
      setTimeout(() => { if(btn){btn.style.background='#1565C0'; btn.innerHTML=origHTML; btn.disabled=false;} }, 4000);
      promptDailySalesReport();
      return;
    }

    // Show success state on button
    if (btn) { btn.style.background='#2d6a4f'; btn.innerHTML = `<i class="fa fa-check"></i> Fixed ${totalFixes} records!`; btn.disabled = true; }

    let msg = `Fix Everything Complete!\n\nScanned: ${s.total_scanned} records\n`;
    if (s.article_type_fixed > 0) {
      msg += `\nArticle Types Fixed: ${s.article_type_fixed}`;
      for (const [type, count] of Object.entries(s.article_breakdown || {})) msg += `\n  → ${type}: ${count}`;
    }
    if (s.category_fixed > 0) {
      msg += `\n\nCategories Fixed: ${s.category_fixed}`;
      for (const [cat, count] of Object.entries(s.category_breakdown || {})) msg += `\n  → ${cat}: ${count}`;
    }
    if (s.purity_fixed > 0) {
      msg += `\n\nPurity Fixed: ${s.purity_fixed}`;
      for (const [pur, count] of Object.entries(s.purity_breakdown || {})) msg += `\n  → ${pur}: ${count}`;
    }
    if (s.missing_fields_backfilled > 0) msg += `\n\nMissing Fields Backfilled: ${s.missing_fields_backfilled}`;
    if (s.fingerprint_backfilled > 0) msg += `\nFingerprints Backfilled: ${s.fingerprint_backfilled}`;

    alert(msg);
    setTimeout(() => { navigate('sales-analysis'); promptDailySalesReport(); }, 500);
  } catch(e) {
    alert('Error: ' + e.message);
    if (btn) { btn.style.background='#1565C0'; btn.innerHTML=origHTML; btn.disabled=false; }
  }
}

// pt.192 — Daily Sales report is human-gated (no more premature partial-data
// sends). pt.293 — the allow-list lives in Email Settings ("Who can send"),
// loaded once per page render via /sales-report/publish-managers; Super Admin always.
let _saPublishManagers = null;
async function _saLoadPublishManagers() {
  try {
    const r = await fetch(API + '/sales-report/publish-managers');
    if (r.ok) { const d = await r.json(); _saPublishManagers = (d.ids || []).map(String); }
  } catch (e) { /* keep previous / fallback */ }
}
function canSendReport() {
  try {
    if (!(typeof currentUser !== 'undefined' && currentUser)) return false;
    const me = String(currentUser.employee_id);
    if (me === 'superadmin') return true;
    return (_saPublishManagers || ['107', '192', '007']).indexOf(me) >= 0;
  } catch (e) { return false; }
}

function closeDailyReportDialog() {
  const m = document.getElementById('daily-report-dialog');
  if (m) m.remove();
}

// Confirmation dialog shown after "Fix Everything". pt.276 — it now checks that
// BOTH the Gold and the Diamond/Stone files are in for yesterday first; if one
// is missing it explains what's pending instead of offering to send.
async function promptDailySalesReport(opts) {
  opts = opts || {};
  if (!canSendReport()) return;
  closeDailyReportDialog();
  // pt.281 — once the day's report has gone out (or is going out / scheduled) the
  // prompt must NOT come back after every re-upload + Fix Everything. It returns only
  // when nothing was sent: no send today, an errored send, or a send that was
  // stopped/cancelled by mistake.
  try {
    const sr = await fetch(API + '/sales-report/publish-status');
    if (sr.ok) {
      const st = await sr.json();
      const p = st.publish || {};
      if (st.already_fired || ['sent', 'sending', 'pending'].indexOf(p.status) >= 0) {
        _reportPanelDismissed = false;
        const host = document.getElementById('sa-report-status');
        if (host && !p.status) host.innerHTML = '<div data-testid="report-already-sent-note" style="border:1px solid #a7f3d0;background:#ecfdf5;border-radius:10px;padding:10px 14px;font-size:13px;color:#065f46"><i class="fa fa-check-circle"></i> <b>Today\u2019s Daily Sales report has already been sent</b> \u2014 nothing more to do. It won\u2019t be offered again today.</div>';
        else loadReportStatus();
        if (p.status === 'sending' || p.status === 'pending') _startPublishPoll();
        // pt.473 — a deliberate click on the button after today's send: offer an explicit "send again"
        // (the earlier automatic prompt stays silent so re-uploads never nag).
        if (opts.fromButton && p.status !== 'sending' && p.status !== 'pending') {
          const when = (p.sent_at || '').slice(11, 16);
          const n = p.recipients_total || p.whatsapp_sent || 0;
          if (confirm('Today\u2019s Daily Sales report already went out' + (when ? ' at ' + when + ' GST' : '') + (n ? ' to ' + n + ' recipient(s)' : '') + '.\n\nSend it AGAIN to everyone now (through the active WhatsApp provider)?')) {
            sendDailySalesReport('send_now', true);
          }
        }
        return;
      }
    }
  } catch (e) { /* fall through to the normal dialog */ }
  let ready = null;
  try { const r = await fetch(API + '/sales-report/readiness'); if (r.ok) ready = await r.json(); } catch (e) { /* fall through to the normal dialog */ }
  if (ready && !ready.ready) {
    // pt.282 — right after an upload the other file is usually still on its way:
    // a quiet inline note instead of a modal.
    if (opts.quietIfNotReady) {
      const host = document.getElementById('sa-report-status');
      const missing = [ready.gold_rows > 0 ? null : 'Gold', ready.diamond_rows > 0 ? null : 'Diamond/Stone'].filter(Boolean);
      if (host) host.innerHTML = '<div data-testid="report-waiting-note" style="border:1px solid #fcd34d;background:#fffbeb;border-radius:10px;padding:10px 14px;font-size:13px;color:#92400e"><i class="fa fa-hourglass-half"></i> <b>Daily Sales report for ' + _saEsc(ready.day_display || '') + ' is waiting for the ' + missing.join(' and ') + ' file.</b> Upload it and the send prompt appears automatically.</div>';
      return;
    }
    showReportNotReadyDialog(ready); return;
  }
  const readyLine = ready ? ('<div data-testid="daily-report-readiness" style="margin-top:10px;padding:8px 10px;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;color:#065f46;font-size:12px;font-weight:600">'
    + '\u2713 Gold file (' + ready.gold_rows + ' rows) \u00b7 \u2713 Diamond/Stone file (' + ready.diamond_rows + ' rows) \u2014 ' + ready.day_display + '</div>') : '';
  const overlay = document.createElement('div');
  overlay.id = 'daily-report-dialog';
  overlay.setAttribute('data-testid', 'daily-report-dialog');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:10002;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  overlay.innerHTML =
    '<div style="background:#fff;border-radius:14px;max-width:470px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,0.35);overflow:hidden">'
    + '<div style="padding:18px 22px;border-bottom:1px solid #eee">'
      + '<div style="font-size:16px;font-weight:800;color:#1a1a2e">Send Daily Sales report?</div>'
    + '</div>'
    + '<div style="padding:18px 22px;font-size:13px;color:#444;line-height:1.6">'
      + 'Please confirm the day\u2019s data is <b>complete</b> \u2014 both the <b>Gold</b> and <b>Diamond/Stone</b> files uploaded (Fix Everything already ran automatically after each upload).'
      + readyLine
      + '<br>This sends the WhatsApp Daily Sales report (for <b>yesterday</b>) to all leadership recipients.'
      + '<br><span style="color:#8a6d1a">\u201cNot yet\u201d schedules it with a <b>5-minute grace window</b> \u2014 you can still <b>Stop send</b> before it fires.</span>'
      + '<div id="daily-report-dialog-status" style="margin-top:10px;font-size:12px;color:#666;min-height:16px"></div>'
    + '</div>'
    + '<div style="padding:14px 22px;border-top:1px solid #eee;display:flex;justify-content:flex-end;gap:10px">'
      + '<button data-testid="daily-report-later" onclick="sendDailySalesReport(\'send_later\')" style="padding:8px 16px;background:#f3f4f6;color:#374151;border:1px solid #d1d5db;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Not yet</button>'
      + '<button data-testid="daily-report-now" onclick="sendDailySalesReport(\'send_now\')" style="padding:8px 18px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:700">Send report now</button>'
    + '</div>'
    + '</div>';
  document.body.appendChild(overlay);
}

function showReportNotReadyDialog(ready) {
  closeDailyReportDialog();
  const row = function (label, n, testid) {
    const ok = n > 0;
    return '<div data-testid="' + testid + '" style="display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:8px;background:' + (ok ? '#ecfdf5' : '#fef2f2') + ';color:' + (ok ? '#065f46' : '#991b1b') + ';font-weight:600;font-size:13px;margin-top:6px">'
      + '<span style="font-size:15px">' + (ok ? '\u2713' : '\u2717') + '</span><span style="flex:1">' + label + ' file</span><span style="font-size:12px">' + (ok ? (n + ' rows uploaded') : 'not uploaded yet') + '</span></div>';
  };
  const overlay = document.createElement('div');
  overlay.id = 'daily-report-dialog';
  overlay.setAttribute('data-testid', 'daily-report-not-ready');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:10002;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  overlay.innerHTML =
    '<div style="background:#fff;border-radius:14px;max-width:470px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,0.35);overflow:hidden">'
    + '<div style="padding:18px 22px;border-bottom:1px solid #eee"><div style="font-size:16px;font-weight:800;color:#1a1a2e">Daily Sales report not ready yet</div>'
    + '<div style="font-size:12px;color:#6b7280;margin-top:2px">Report day: <b>' + ready.day_display + '</b> \u2014 it needs both files before it can go out.</div></div>'
    + '<div style="padding:14px 22px;font-size:13px;color:#444;line-height:1.5">'
      + row('Gold', ready.gold_rows, 'readiness-gold') + row('Diamond/Stone', ready.diamond_rows, 'readiness-diamond')
      + '<div style="margin-top:12px;color:#7a5900;font-size:12px">Upload the missing file \u2014 Fix Everything runs automatically and the send prompt will appear.</div>'
    + '</div>'
    + '<div style="padding:14px 22px;border-top:1px solid #eee;display:flex;justify-content:flex-end;gap:10px">'
      + '<button data-testid="daily-report-not-ready-ok" onclick="closeDailyReportDialog()" style="padding:8px 18px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:700">OK, I\u2019ll upload it</button>'
    + '</div></div>';
  document.body.appendChild(overlay);
}

async function sendDailySalesReport(action, resend, forceIncomplete) {
  const statusEl = document.getElementById('daily-report-dialog-status');
  const btns = ['daily-report-now', 'daily-report-later'].map(function (t) { return document.querySelector('[data-testid="' + t + '"]'); }).filter(Boolean);
  btns.forEach(function (b) { b.disabled = true; b.style.opacity = '0.6'; });  // pt.266 — no double-click double-send
  if (statusEl) statusEl.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Working\u2026';
  try {
    const res = await fetch(API + '/sales-report/confirm-send', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: action, requested_by: String(currentUser.employee_id), requested_by_name: currentUser.name, resend: !!resend, force_incomplete: !!forceIncomplete }),
    });
    const j = await res.json();
    if (res.status === 409 && j.detail && j.detail.code === 'data_incomplete') {
      // pt.276 — a file is missing for yesterday: explain, and only send on an explicit override
      btns.forEach(function (b) { b.disabled = false; b.style.opacity = '1'; });
      if (statusEl) statusEl.innerHTML = '<span style="color:#b91c1c;font-weight:700" data-testid="daily-report-incomplete">' + j.detail.message + '</span>';
      if (confirm(j.detail.message + '\n\nThe report would be INCOMPLETE. Send it anyway?')) return sendDailySalesReport(action, resend, true);
      return;
    }
    if (res.status === 409 && j.detail && j.detail.code === 'already_sent_today') {
      // pt.266 — already went out today: make the duplicate an explicit choice
      btns.forEach(function (b) { b.disabled = false; b.style.opacity = '1'; });
      if (statusEl) statusEl.innerHTML = '<span style="color:#b45309;font-weight:700">' + j.detail.message + '</span>';
      if (confirm(j.detail.message + '\n\nSend it AGAIN anyway?')) return sendDailySalesReport(action, true, forceIncomplete);
      return;
    }
    if (!res.ok) {
      btns.forEach(function (b) { b.disabled = false; b.style.opacity = '1'; });
      const d = j.detail && j.detail.message ? j.detail.message : j.detail;
      if (statusEl) statusEl.innerHTML = '<span style="color:#c1121f">' + (d || 'Failed to send') + '</span>';
      else alert('Daily Sales report could not be sent: ' + (d || 'Failed to send'));
      return;
    }
    closeDailyReportDialog();
    _reportPanelDismissed = false;
    // send_later gives a 5-minute grace window; remember the target so the
    // status panel can tick down and offer a "Stop send" button.
    _reportGraceTarget = (action === 'send_later') ? (Date.now() + 5 * 60 * 1000) : null;
    loadReportStatus();
    _startPublishPoll();
  } catch (e) {
    btns.forEach(function (b) { b.disabled = false; b.style.opacity = '1'; });
    if (statusEl) statusEl.innerHTML = '<span style="color:#c1121f">Error: ' + e.message + '</span>';
    else alert('Daily Sales report could not be sent: ' + e.message);
  }
}

// ── pt.193 — Stop-send (cancel window) + delivery receipt ──────────
let _reportGraceTarget = null;    // ms-epoch when a send_later will fire (countdown)
let _publishPollTimer = null;
let _reportCountdownTimer = null;
let _reportPanelDismissed = false;

function _stopPublishPoll() {
  if (_publishPollTimer) { clearInterval(_publishPollTimer); _publishPollTimer = null; }
}
function _startPublishPoll() {
  _stopPublishPoll();
  _publishPollTimer = setInterval(loadReportStatus, 5000);
}

async function loadReportStatus() {
  const host = document.getElementById('sa-report-status');
  if (!host) { _stopPublishPoll(); return; }
  if (!canSendReport()) { host.innerHTML = ''; return; }
  try {
    const res = await fetch(API + '/sales-report/publish-status');
    if (!res.ok) { host.innerHTML = ''; return; }
    const d = await res.json();
    renderReportStatusPanel(host, d.publish);
  } catch (e) { /* ignore */ }
}

function renderReportStatusPanel(host, p) {
  if (_reportCountdownTimer) { clearInterval(_reportCountdownTimer); _reportCountdownTimer = null; }
  if (!p || !p.status) { host.innerHTML = ''; _stopPublishPoll(); return; }
  const status = p.status;
  const terminal = (status === 'sent' || status === 'canceled' || status === 'error');
  if (terminal && _reportPanelDismissed) { host.innerHTML = ''; _stopPublishPoll(); return; }

  if (status === 'pending') {
    const fireHM = (p.fire_after || '').slice(11, 16);   // HH:MM (GST) — no tz math
    host.innerHTML =
      '<div data-testid="report-pending-panel" style="border:1px solid #f0c36d;background:#fffaf0;border-radius:10px;padding:12px 14px">'
      + '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">'
        + '<div style="font-size:13px;color:#7a5900">'
          + '<i class="fa fa-clock-o"></i> <b>Daily Sales report scheduled</b> \u2014 will send around <b>' + (fireHM || 'shortly') + '</b> GST'
          + '<span id="sa-report-countdown" style="margin-left:8px;color:#b45309;font-weight:700"></span>'
          + '<div style="font-size:11px;color:#9a7b3a;margin-top:2px">Requested by ' + (p.requested_by_name || p.requested_by || '?') + '. Stop it if the day\u2019s data isn\u2019t complete yet.</div>'
        + '</div>'
        + '<div style="display:flex;gap:8px">'
          + '<button data-testid="stop-send-btn" onclick="stopDailySalesReport()" style="background:#c1121f;color:#fff;border:none;padding:7px 14px;border-radius:6px;cursor:pointer;font-size:12px;font-weight:700">Stop send</button>'
          + '<button data-testid="send-now-btn" onclick="sendDailySalesReport(\'send_now\')" style="background:#2d6a4f;color:#fff;border:none;padding:7px 14px;border-radius:6px;cursor:pointer;font-size:12px;font-weight:700">Send now</button>'
        + '</div>'
      + '</div></div>';
    const cd = document.getElementById('sa-report-countdown');
    if (cd && _reportGraceTarget) {
      const tick = () => {
        const ms = _reportGraceTarget - Date.now();
        if (ms <= 0) { cd.textContent = '(sending soon\u2026)'; return; }
        const m = Math.floor(ms / 60000), s = Math.floor((ms % 60000) / 1000);
        cd.textContent = '(' + m + 'm ' + (s < 10 ? '0' : '') + s + 's left)';
      };
      tick();
      _reportCountdownTimer = setInterval(tick, 1000);
    }
    _startPublishPoll();
    return;
  }

  if (status === 'sending') {
    host.innerHTML =
      '<div data-testid="report-sending-panel" style="border:1px solid #93c5fd;background:#eff6ff;border-radius:10px;padding:12px 14px;font-size:13px;color:#1e40af">'
      + '<i class="fa fa-spinner fa-spin"></i> <b>Sending Daily Sales report\u2026</b> building the PDF and delivering to leadership (this can take up to a minute).'
      + '</div>';
    _startPublishPoll();
    return;
  }

  if (status === 'sent') {
    _stopPublishPoll();
    const when = (p.sent_at || '').slice(11, 16);
    const rows = (p.wa_results || []);
    let list;
    if (rows.length) {
      list = '<table data-testid="report-receipt-table" style="width:100%;border-collapse:collapse;font-size:12px;margin-top:8px">'
        + '<thead><tr style="background:#f0f7f2"><th style="text-align:left;padding:5px 8px;border:1px solid #d6e6dc">Recipient</th><th style="padding:5px 8px;border:1px solid #d6e6dc">WhatsApp</th></tr></thead><tbody>';
      rows.forEach(r => {
        const st = r.status || 'sent';
        let badge;
        const via = r.provider ? _waProviderTag(r.provider) : '';
        if (st === 'sent') badge = '<span style="color:#2d6a4f;font-weight:700">\u2713 Sent</span>' + via;
        else if (st === 'suppressed') badge = '<span style="color:#b45309;font-weight:700">Suppressed (preview)</span>';
        else badge = '<span style="color:#c1121f;font-weight:700" title="' + ((r.error || '').replace(/"/g, "'")) + '">\u2717 Failed</span>';
        list += '<tr data-testid="report-receipt-row"><td style="padding:5px 8px;border:1px solid #e5efe9">' + (r.name || '?') + '</td><td style="padding:5px 8px;border:1px solid #e5efe9;text-align:center">' + badge + '</td></tr>';
      });
      list += '</tbody></table>';
    } else {
      list = '<div style="font-size:12px;color:#4b5563;margin-top:6px">No WhatsApp recipients were configured for this send (check Email Settings if you expected some).</div>';
    }
    host.innerHTML =
      '<div data-testid="report-receipt" style="border:1px solid #86c9a3;background:#f0fdf4;border-radius:10px;padding:12px 14px">'
      + '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px">'
        + '<div style="font-size:13px;color:#166534;font-weight:700"><i class="fa fa-check-circle"></i> Daily Sales report sent' + (when ? ' \u00b7 ' + when + ' GST' : '') + '</div>'
        + '<button data-testid="report-receipt-dismiss" onclick="dismissReportReceipt()" style="background:transparent;border:none;color:#6b7280;cursor:pointer;font-size:18px;line-height:1">\u00d7</button>'
      + '</div>'
      + '<div style="font-size:11px;color:#3f7d54;margin-top:2px">' + (p.whatsapp_sent || 0) + ' WhatsApp message(s) delivered to ' + (p.recipients_total || rows.length) + ' recipient(s).' + _waProviderSummary(rows) + '</div>'
      + list
      + '</div>';
    return;
  }

  if (status === 'error') {
    _stopPublishPoll();
    host.innerHTML =
      '<div data-testid="report-error-panel" style="border:1px solid #fca5a5;background:#fef2f2;border-radius:10px;padding:12px 14px;font-size:13px;color:#991b1b;display:flex;align-items:center;justify-content:space-between;gap:10px">'
      + '<span><i class="fa fa-exclamation-triangle"></i> <b>Report send failed.</b> ' + (p.error || '') + '</span>'
      + '<button data-testid="report-error-dismiss" onclick="dismissReportReceipt()" style="background:transparent;border:none;color:#991b1b;cursor:pointer;font-size:18px;line-height:1">\u00d7</button>'
      + '</div>';
    return;
  }

  if (status === 'canceled') {
    _stopPublishPoll();
    host.innerHTML =
      '<div data-testid="report-canceled-panel" style="border:1px solid #d1d5db;background:#f9fafb;border-radius:10px;padding:10px 14px;font-size:12px;color:#4b5563;display:flex;align-items:center;justify-content:space-between">'
      + '<span><i class="fa fa-ban"></i> Daily Sales send was stopped' + (p.canceled_by_name ? ' by ' + p.canceled_by_name : '') + '. Use \u201cSend Daily Sales Report\u201d when the data is ready.</span>'
      + '<button data-testid="report-canceled-dismiss" onclick="dismissReportReceipt()" style="background:transparent;border:none;color:#9ca3af;cursor:pointer;font-size:18px;line-height:1">\u00d7</button>'
      + '</div>';
    return;
  }

  host.innerHTML = '';
}

async function stopDailySalesReport() {
  if (!canSendReport()) return;
  if (!confirm('Stop the scheduled Daily Sales report?\n\nIt will NOT be sent until you trigger it again.')) return;
  try {
    const res = await fetch(API + '/sales-report/cancel-send', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requested_by: String(currentUser.employee_id), requested_by_name: currentUser.name }),
    });
    const j = await res.json();
    if (!res.ok) { alert(j.detail || 'Could not stop the send.'); loadReportStatus(); return; }
    _reportGraceTarget = null;
    loadReportStatus();
  } catch (e) { alert('Error: ' + e.message); }
}

function dismissReportReceipt() {
  _reportPanelDismissed = true;
  const host = document.getElementById('sa-report-status');
  if (host) host.innerHTML = '';
  _stopPublishPoll();
}

// Clear all sales data
async function clearAllSalesData() {
  if (!confirm('DELETE ALL SALES DATA?\n\nThis will remove ALL uploaded sales records and history.')) return;

  // Visually dim the history table
  const historyDiv = document.getElementById('sa-upload-history');
  if (historyDiv) historyDiv.style.cssText = 'opacity:0.3;pointer-events:none;transition:opacity 0.3s';

  showUndoBar(
    'Clearing ALL sales data...',
    async () => {
      try {
        const res = await fetch(API + '/excel-upload/clear-data?confirm=YES', { method: 'DELETE' });
        if (!res.ok) { const err = await res.json(); alert('Error: ' + (err.detail || 'Clear failed')); }
        else {
          const data = await res.json();
          alert(`Cleared ${data.deleted} sales records`);
        }
      } catch(e) { alert('Error clearing data: ' + e.message); }
      navigate('sales-analysis');
    },
    () => {
      // Undo — restore opacity
      if (historyDiv) historyDiv.style.cssText = '';
    }
  );
}
