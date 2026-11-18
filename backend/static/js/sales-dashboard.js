/* ===================================================================
   Sales Dashboard - Role-based Performance Dashboard (Admin Portal)
   Shows sales performance, targets, incentives, and rankings.
   Configurable visibility per role.
   =================================================================== */

let _dashPerf = null;
let _dashVisibility = null;

async function renderSalesDashboard(c) {
  c.innerHTML = '<div class="card"><h3>Loading Sales Dashboard...</h3></div>';

  // Fetch visibility settings and branches
  let branches = [];
  try {
    const [visRes, brRes] = await Promise.all([
      fetch(API + '/sales-dashboard/visibility'),
      fetch(API + '/excel-upload/branches')
    ]);
    if (visRes.ok) _dashVisibility = (await visRes.json()).roles || {};
    if (brRes.ok) branches = (await brRes.json()).branches || [];
  } catch(e) { console.error(e); }

  const now = new Date();
  const curMonth = now.getMonth() + 1;
  const curYear = now.getFullYear();

  let html = '<div class="card">';
  html += '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">';
  html += '<div>';
  html += '<h3 style="margin:0;color:#1a1a2e;font-size:18px;font-weight:700" data-testid="sales-dashboard-title">Sales Dashboard</h3>';
  html += '<p style="color:#666;font-size:13px;margin:2px 0 0">Performance, Targets, Achievement & Incentives</p>';
  html += '</div>';
  html += '<button onclick="openVisibilitySettings()" data-testid="visibility-settings-btn" style="padding:6px 14px;background:#f0f2f5;color:#555;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px"><i class="fa fa-cog" style="margin-right:4px"></i>Visibility Settings</button>';
  // v213.0 (18/05/2026): "View on mobile" QR chip — handing a phone to a
  // salesperson on the spot is faster than typing the URL. Click expands
  // an inline overlay with the QR + URL text below. The MOBILE_APP_URL
  // is derived from the env var injected at portal load (configurable
  // via NISHKA_MOBILE_URL) and falls back to the production Render URL.
  html += '<button onclick="toggleMobileQr()" data-testid="open-mobile-qr-btn" style="padding:6px 14px;background:#7E1B27;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;margin-left:8px"><i class="fa fa-qrcode" style="margin-right:4px"></i>View on Mobile</button>';
  html += '</div>';
  // QR overlay — hidden by default, toggled by toggleMobileQr().
  // Positioned absolute so it never displaces the dashboard layout.
  html += '<div id="mobile-qr-overlay" style="display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.55);z-index:1500;align-items:center;justify-content:center" onclick="toggleMobileQr()">';
  html += '  <div onclick="event.stopPropagation()" data-testid="mobile-qr-card" style="background:#fff;border-radius:12px;padding:24px;box-shadow:0 10px 40px rgba(0,0,0,0.25);max-width:340px;width:90%;text-align:center;position:relative">';
  html += '    <button onclick="toggleMobileQr()" style="position:absolute;top:8px;right:12px;background:none;border:none;font-size:20px;color:#9CA3AF;cursor:pointer">×</button>';
  html += '    <h3 style="margin:0 0 6px;color:#1A1A2E;font-size:16px;font-weight:700">View Nishka One on Mobile</h3>';
  html += '    <p style="margin:0 0 16px;color:#6B7280;font-size:11px">Hand the phone to a salesperson — scan to open the dashboard.</p>';
  html += '    <div id="mobile-qr-image-slot" style="margin:0 auto;display:flex;justify-content:center"></div>';
  html += '    <div id="mobile-qr-url" style="font-family:monospace;font-size:11px;color:#1A1A2E;background:#F1F5F9;padding:8px;border-radius:6px;margin-top:14px;word-break:break-all"></div>';
  html += '    <button onclick="copyMobileUrl()" data-testid="copy-mobile-url-btn" style="margin-top:10px;padding:6px 16px;background:#F1F5F9;color:#1A1A2E;border:1px solid #E2E8F0;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer"><i class="fa fa-clipboard"></i> Copy URL</button>';
  html += '  </div>';
  html += '</div>';

  // Last-Upload status card — surfaces "is the daily Excel actually
  // arriving?" without leadership having to open Sales Analysis. Renders
  // green if fresh (< 24h), amber if 24-48h, red ('stale') if 48h+ or
  // no upload yet. Placed before filters so it's the first thing the
  // user sees on this page.
  html += '<div id="dash-last-upload" style="margin-bottom:14px"></div>';

  // Filters
  html += '<div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:16px;padding:14px;background:#f8f9fa;border-radius:8px;border:1px solid #e9ecef">';

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">MONTH</label>';
  html += '<select id="dash-month" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="dash-month">';
  const monthNames = ['','January','February','March','April','May','June','July','August','September','October','November','December'];
  for (let m = 1; m <= 12; m++) {
    html += `<option value="${m}" ${m===curMonth?'selected':''}>${monthNames[m]}</option>`;
  }
  html += '</select></div>';

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">YEAR</label>';
  html += `<input type="number" id="dash-year" value="${curYear}" min="2024" max="2030" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px;width:80px" data-testid="dash-year"></div>`;

  html += '<div><label style="font-size:11px;font-weight:600;color:#555;display:block;margin-bottom:4px">BRANCH</label>';
  html += '<select id="dash-branch" style="padding:7px 10px;border:1px solid #ccc;border-radius:6px;font-size:13px" data-testid="dash-branch">';
  html += '<option value="">All Branches</option>';
  branches.forEach(b => { html += `<option value="${b}">${b}</option>`; });
  html += '</select></div>';

  html += '<div><button onclick="loadDashboard()" data-testid="dash-load-btn" style="padding:8px 20px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600"><i class="fa fa-bar-chart" style="margin-right:6px"></i>Load Dashboard</button></div>';
  html += '</div>';

  // Dashboard content
  html += '<div id="dash-content"></div>';

  // Comprehensive targets (YTD + GP per branch + category breakdown)
  html += '<div id="dash-targets-comp" style="margin-top:14px"></div>';

  // Target Management
  html += '<div id="dash-targets" style="margin-top:24px"></div>';

  // Visibility Modal
  html += '<div id="visibility-modal" style="display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:1000;display:none;align-items:center;justify-content:center"></div>';

  html += '</div>';
  c.innerHTML = html;

  // Auto-load current month
  loadDashboard();
}


async function loadDashboard() {
  const month = parseInt(document.getElementById('dash-month').value);
  const year = parseInt(document.getElementById('dash-year').value);
  const branch = document.getElementById('dash-branch').value;
  const content = document.getElementById('dash-content');

  // Load the "Last Sales Excel uploaded" card in parallel so the user
  // sees the upload health badge immediately on each Load Dashboard
  // click.
  loadLastUploadCard();

  content.innerHTML = '<div style="text-align:center;padding:20px;color:#888"><i class="fa fa-spinner fa-spin"></i> Loading performance data...</div>';

  try {
    let url = API + `/sales-dashboard/performance?month=${month}&year=${year}`;
    if (branch) url += `&branch=${encodeURIComponent(branch)}`;

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load data');
    _dashPerf = await res.json();

    renderDashboardContent(_dashPerf, month, year);
    renderTargetManagement(month, year);
    renderNishkaHeatmap(month, year);
    renderTargetsComprehensive(month, year);
  } catch(e) {
    content.innerHTML = `<div style="padding:20px;color:#e76f51;text-align:center"><i class="fa fa-exclamation-triangle"></i> ${e.message}</div>`;
  }
}


/* -------------------------------------------------------------------
 * Nishka Branch Target Heatmap
 * Reads branch_monthly_targets uploaded via the "Target Branch Wise -
 * YYYY.xlsx" format and renders a colour-coded row of branch chips.
 * Click a chip to reveal gold + diamond sub-tiers for that branch.
 * ------------------------------------------------------------------- */
let _nhGranularity = 'monthly';
let _nhMetric = 'sales';
let _nhTrend = null;

function _nhSparkline(data, color) {
  if (!data || !data.length) return '';
  const vals = data.map(d => (d && d.pct !== null && d.pct !== undefined) ? d.pct : null);
  const nums = vals.filter(v => v !== null);
  if (nums.length < 2) return '';
  const min = Math.min(...nums);
  const max = Math.max(...nums);
  const span = max - min || 1;
  const W = 60, H = 18;
  const step = data.length > 1 ? W / (data.length - 1) : 0;
  const pts = vals.map((v, i) => {
    if (v === null) return null;
    const x = i * step;
    const y = H - ((v - min) / span) * (H - 2) - 1;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  // Build a path that skips nulls
  let path = '';
  let pen = false;
  pts.forEach(p => {
    if (p === null) { pen = false; return; }
    path += pen ? ` L${p}` : `M${p}`;
    pen = true;
  });
  const last = nums[nums.length - 1];
  const first = nums[0];
  const delta = last - first;
  const arrow = delta > 0.5 ? '▲' : delta < -0.5 ? '▼' : '▬';
  const arrowColor = delta > 0.5 ? '#16A34A' : delta < -0.5 ? '#DC2626' : '#9CA3AF';
  return `<div style="display:flex;align-items:center;gap:4px;margin-top:4px">
    <svg width="${W}" height="${H}" style="flex:0 0 auto"><path d="${path}" stroke="${color}" stroke-width="1.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>
    <span style="font-size:9px;color:${arrowColor};font-weight:700">${arrow} ${last.toFixed(1)}%</span>
  </div>`;
}

async function renderNishkaHeatmap(month, year) {
  const content = document.getElementById('dash-content');
  if (!content) return;
  let host = document.getElementById('nishka-heatmap-host');

// ============== GP TREND MODAL (clickable from heatmap sparkline) ==============
async function openGpTrend(branch) {
  const existing = document.getElementById('gp-trend-modal');
  if (existing) existing.remove();
  const overlay = document.createElement('div');
  overlay.id = 'gp-trend-modal';
  overlay.setAttribute('data-testid', `gp-trend-${branch}`);
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,0.55);z-index:9998;display:flex;align-items:center;justify-content:center;animation:fadeIn 0.18s ease-out';
  overlay.innerHTML = `<div style="background:#fff;width:min(860px,92vw);max-height:90vh;overflow:auto;border-radius:14px;box-shadow:0 24px 60px rgba(0,0,0,0.3)">
    <div style="padding:16px 20px;background:linear-gradient(90deg,#8B1A3A,#C04365);color:#fff;display:flex;align-items:center;gap:12px">
      <i class="fa fa-line-chart" style="font-size:18px"></i>
      <div style="flex:1">
        <div style="font-size:10px;letter-spacing:2px;opacity:0.85">GP% TREND · 12 MONTHS</div>
        <div style="font-size:18px;font-weight:700">${branch}</div>
      </div>
      <button onclick="document.getElementById('gp-trend-modal').remove()" style="background:rgba(255,255,255,0.18);color:#fff;border:none;width:32px;height:32px;border-radius:16px;cursor:pointer;font-size:18px">×</button>
    </div>
    <div id="gp-trend-body" style="padding:20px"><div style="text-align:center;padding:40px;color:#6B7280"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px;display:inline-block"></span></div></div>
  </div>`;
  document.body.appendChild(overlay);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) overlay.remove(); });
  try {
    const res = await fetch(`${API}/gp-alerts/trend/branch/${branch}?months=12`);
    const d = await res.json();
    const body = document.getElementById('gp-trend-body');
    const colors = { '22K':'#C04365', '24K':'#D97706', '18K':'#2563EB', '21K':'#7C3AED', '14K':'#059669', 'ALL':'#111827' };
    const overall = d.overall || [];
    const purities = d.purities || {};

    // Build multi-line SVG chart
    const W = 760, H = 280, pad = { l: 40, r: 20, t: 20, b: 30 };
    const allPts = [...overall, ...Object.values(purities).flat()].map(p => p.pct).filter(v => v !== null && v !== undefined);
    const minV = Math.min(...allPts, 0);
    const maxV = Math.max(...allPts, d.ceiling || 0, ...Object.values(d.floors || {}));
    const yMin = Math.floor(minV - 1), yMax = Math.ceil(maxV + 1);
    const span = yMax - yMin || 1;
    const n = (d.window || []).length;
    const xStep = n > 1 ? (W - pad.l - pad.r) / (n - 1) : 0;
    const toY = v => pad.t + (H - pad.t - pad.b) * (1 - (v - yMin) / span);
    const toX = i => pad.l + i * xStep;

    // Reference lines (floors)
    const refLines = Object.entries(d.floors || {}).map(([p, v]) => {
      const y = toY(v);
      return `<line x1="${pad.l}" y1="${y}" x2="${W - pad.r}" y2="${y}" stroke="${colors[p] || '#9CA3AF'}" stroke-width="1" stroke-dasharray="4 4" opacity="0.35"/><text x="${W - pad.r - 4}" y="${y - 3}" text-anchor="end" font-size="9" fill="${colors[p] || '#9CA3AF'}">${p} floor ${v}%</text>`;
    }).join('');

    // Overall line
    const overallPath = overall.map((p, i) => p.pct === null ? null : `${i === 0 ? 'M' : 'L'}${toX(i)},${toY(p.pct)}`).filter(Boolean).join(' ');
    // Purity lines
    const purityPaths = Object.entries(purities).map(([p, series]) => {
      let path = '';
      let pen = false;
      series.forEach((pt, i) => {
        if (pt.pct === null || pt.pct === undefined) { pen = false; return; }
        path += pen ? ` L${toX(i)},${toY(pt.pct)}` : `M${toX(i)},${toY(pt.pct)}`;
        pen = true;
      });
      const dots = series.map((pt, i) => pt.pct === null ? '' : `<circle cx="${toX(i)}" cy="${toY(pt.pct)}" r="3" fill="${colors[p] || '#6B7280'}"/>`).join('');
      return `<path d="${path}" stroke="${colors[p] || '#6B7280'}" stroke-width="2" fill="none"/>${dots}`;
    }).join('');

    // X-axis labels
    const xLabels = (d.window || []).map((w, i) => `<text x="${toX(i)}" y="${H - 10}" text-anchor="middle" font-size="9" fill="#6B7280">${w.label}</text>`).join('');
    // Y-axis ticks
    const yTicks = [yMin, Math.round((yMin + yMax) / 2), yMax].map(v => `<text x="${pad.l - 6}" y="${toY(v) + 3}" text-anchor="end" font-size="9" fill="#6B7280">${v}%</text><line x1="${pad.l}" y1="${toY(v)}" x2="${W - pad.r}" y2="${toY(v)}" stroke="#F3F4F6"/>`).join('');

    // Legend
    const legend = [
      `<span style="display:inline-flex;align-items:center;gap:4px;margin:0 8px 4px 0"><span style="width:18px;height:2px;background:#111827;display:inline-block"></span><span style="font-size:11px;color:#111827;font-weight:600">Overall</span></span>`,
      ...Object.keys(purities).map(p => `<span style="display:inline-flex;align-items:center;gap:4px;margin:0 8px 4px 0"><span style="width:18px;height:2px;background:${colors[p] || '#6B7280'};display:inline-block"></span><span style="font-size:11px;color:${colors[p] || '#6B7280'};font-weight:600">${p}</span></span>`)
    ].join('');

    // Summary
    const last = overall.filter(p => p.pct !== null).slice(-1)[0];
    const first = overall.filter(p => p.pct !== null)[0];
    const delta = (last && first) ? (last.pct - first.pct) : null;
    const deltaColor = delta > 0 ? '#16A34A' : delta < 0 ? '#DC2626' : '#6B7280';
    const deltaTxt = delta !== null ? `${delta > 0 ? '+' : ''}${delta.toFixed(2)} pts over window` : 'Insufficient data';

    body.innerHTML = `
      <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px">
        <div style="padding:10px 14px;background:#FDF2F4;border:1px solid #F3C3D0;border-radius:8px"><div style="font-size:10px;color:#8B1A3A;text-transform:uppercase;font-weight:700">Latest</div><div style="font-size:18px;font-weight:700;color:#C04365">${last ? last.pct.toFixed(2) + '%' : '—'}</div><div style="font-size:10px;color:#6B7280">${last ? last.label : ''}</div></div>
        <div style="padding:10px 14px;background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px"><div style="font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700">Delta</div><div style="font-size:18px;font-weight:700;color:${deltaColor}">${delta !== null ? (delta > 0 ? '▲' : delta < 0 ? '▼' : '▬') : ''} ${deltaTxt}</div></div>
        <div style="padding:10px 14px;background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px"><div style="font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700">Purities</div><div style="font-size:18px;font-weight:700;color:#111827">${Object.keys(purities).length}</div></div>
      </div>
      <div style="padding:10px;border:1px solid #E5E7EB;border-radius:10px;background:#fff">
        <svg width="100%" viewBox="0 0 ${W} ${H}" style="display:block">${yTicks}${refLines}${overallPath ? `<path d="${overallPath}" stroke="#111827" stroke-width="2.5" fill="none"/>` : ''}${purityPaths}${xLabels}</svg>
      </div>
      <div style="margin-top:10px;font-size:11px">${legend}</div>
      ${!allPts.length ? '<div style="margin-top:16px;padding:12px;background:#FEF3C7;border-radius:8px;font-size:12px;color:#78350F">No Gold Sales GP history yet. Upload the Gold Sales Excel via <strong>Sales Analysis</strong> to populate trend.</div>' : ''}
    `;
  } catch (e) {
    document.getElementById('gp-trend-body').innerHTML = `<div style="padding:40px;text-align:center;color:#DC2626">Failed to load trend: ${e.message}</div>`;
  }
}
window.openGpTrend = openGpTrend;


  if (!host) {
    host = document.createElement('div');
    host.id = 'nishka-heatmap-host';
    host.style.cssText = 'margin-bottom:18px';
    content.prepend(host);
  }
  host.innerHTML = `<div style="padding:12px 14px;background:#FFF8F9;border:1px solid #F3C3D0;border-radius:10px;display:flex;align-items:center;gap:10px;font-size:12px;color:#8B1A3A"><i class="fa fa-spinner fa-spin"></i> Loading Nishka branch heatmap…</div>`;
  try {
    // Fetch GP trend in parallel (for sparklines). Cached on the module to avoid refetch during tab switches.
    if (!_nhTrend) {
      fetch(`${API}/gp-alerts/trend?months=6`).then(r => r.json()).then(t => { _nhTrend = t; renderNishkaHeatmap(month, year); }).catch(() => { _nhTrend = { branches: {} }; });
    }
    const res = await fetch(`${API}/branch-targets/achievement?year=${year}&month=${month}&metric=${_nhMetric}&granularity=${_nhGranularity}`);
    const d = await res.json();
    if (!d.has_targets) {
      host.innerHTML = `<div data-testid="nishka-heatmap-empty" style="padding:10px 14px;background:#F8F9FB;border:1px dashed #D1D5DB;border-radius:10px;font-size:12px;color:#6B7280"><i class="fa fa-info-circle" style="margin-right:6px;color:#C04365"></i><b>No Nishka targets loaded for ${year}-${String(month).padStart(2,'0')}.</b> <a href="#" onclick="openNishkaTargetUpload();return false" style="color:#C04365;text-decoration:underline;font-weight:600">Upload Target Branch Wise file</a> to enable this view. <a href="#" class="tul-log-btn" data-testid="nishka-empty-log-link" onclick="openTargetChangeLog();return false" style="display:none;color:#C04365;text-decoration:underline;font-weight:600;margin-left:6px">Target Change Log</a></div>`;
      if (window.tulInitLogButtons) tulInitLogButtons();
      return;
    }
    // Targets-loaded coverage chips — which branches have Sales/GP loaded this year.
    let covStrip = '';
    try {
      const coverage = await (await fetch(`${API}/branch-targets/coverage?year=${year}`)).json();
      if (coverage && coverage.branches && coverage.branches.length) {
        const covChip = (c) => {
          const col = c.status === 'full' ? {bg:'#DCFCE7',bd:'#22C55E',tx:'#166534',ic:'check-circle'}
                    : c.status === 'partial' ? {bg:'#FEF3C7',bd:'#F59E0B',tx:'#92400E',ic:'exclamation-circle'}
                    : {bg:'#FEE2E2',bd:'#DC2626',tx:'#991B1B',ic:'times-circle'};
          const upd = c.updated_at ? new Date(c.updated_at).toLocaleDateString('en-GB') : '';
          const tip = `Sales ${c.sales?'loaded':'MISSING'} · GP ${c.gp?'loaded':'MISSING'}${upd?` · updated ${upd}`:''}`;
          return `<span data-testid="cov-${c.branch}" title="${tip}" style="display:inline-flex;align-items:center;gap:5px;padding:4px 9px;background:${col.bg};border:1px solid ${col.bd};border-radius:14px;font-size:11px;color:${col.tx};font-weight:600"><i class="fa fa-${col.ic}"></i>${c.branch}<span style="font-weight:700;opacity:0.85">S${c.sales?'✓':'✗'}·G${c.gp?'✓':'✗'}</span></span>`;
        };
        const s = coverage.summary || {};
        const attn = (s.missing || 0) + (s.partial || 0);
        covStrip = `<div data-testid="nishka-coverage" style="margin-bottom:10px;padding:8px 10px;background:#FBFBFD;border:1px solid #ECECF1;border-radius:8px">
          <div style="font-size:10px;font-weight:800;color:#6B7280;letter-spacing:1px;margin-bottom:6px">TARGETS LOADED · ${year} ${attn ? `· <span style="color:#B45309">${attn} branch(es) need attention</span>` : `· <span style="color:#166534">all set ✓</span>`}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">${coverage.branches.map(covChip).join('')}</div></div>`;
      }
    } catch (e) { /* coverage is best-effort */ }
    const tierStyle = t => t === 'green'
      ? {bg:'#DCFCE7', border:'#22C55E', text:'#166534'}
      : t === 'amber'
        ? {bg:'#FEF3C7', border:'#F59E0B', text:'#92400E'}
        : {bg:'#FEE2E2', border:'#DC2626', text:'#991B1B'};
    const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    const granLabel = { monthly:'Monthly', daily:'Daily avg', weekly:'Weekly', weekday:'Weekday avg', weekend:'Weekend avg' };
    const tabBtn = (key, label) => `<button data-testid="nh-gran-${key}" onclick="_nhSetGranularity('${key}')" style="padding:4px 10px;background:${_nhGranularity===key?'#C04365':'#fff'};color:${_nhGranularity===key?'#fff':'#8B1A3A'};border:1px solid #C04365;border-radius:6px;font-size:11px;font-weight:600;cursor:pointer">${label}</button>`;
    let html = `<div data-testid="nishka-heatmap" style="background:#fff;border:1px solid #F3C3D0;border-radius:12px;padding:14px 16px">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <div style="font-size:10px;font-weight:800;color:#C04365;letter-spacing:1px">NISHKA BRANCH TARGET HEATMAP</div>
          <div style="font-size:14px;color:#36121B;font-weight:700">${monthNames[month]} ${year} · ${_nhMetric === 'gp' ? 'GP' : 'Sales'} ${granLabel[_nhGranularity]||_nhGranularity} vs Actual</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;font-size:10px;color:#6B7280;flex-wrap:wrap">
          <span style="display:inline-flex;align-items:center;gap:3px"><span style="width:10px;height:10px;background:#22C55E;border-radius:2px"></span>≥ 95%</span>
          <span style="display:inline-flex;align-items:center;gap:3px"><span style="width:10px;height:10px;background:#F59E0B;border-radius:2px"></span>70–94%</span>
          <span style="display:inline-flex;align-items:center;gap:3px"><span style="width:10px;height:10px;background:#DC2626;border-radius:2px"></span>&lt; 70%</span>
          <button onclick="openNishkaTargetUpload()" data-testid="nishka-heatmap-upload-btn" style="margin-left:6px;background:#C04365;color:#fff;border:none;border-radius:6px;padding:4px 10px;font-size:11px;font-weight:600;cursor:pointer"><i class="fa fa-upload"></i> Upload Targets</button>
          <button class="tul-log-btn" onclick="openTargetChangeLog()" data-testid="nishka-target-log-btn" style="display:none;background:#fff;color:#C04365;border:1px solid #C04365;border-radius:6px;padding:4px 10px;font-size:11px;font-weight:600;cursor:pointer"><i class="fa fa-history"></i> Target Change Log</button>
          <button onclick="openDigestSettings()" data-testid="digest-settings-btn" style="background:#fff;color:#C04365;border:1px solid #C04365;border-radius:6px;padding:4px 10px;font-size:11px;font-weight:600;cursor:pointer"><i class="fa fa-cog"></i> Digest Settings</button>
          <button onclick="openGPAlertSettings()" data-testid="gp-alerts-btn" style="background:#fff;color:#8B1A3A;border:1px solid #F59E0B;border-radius:6px;padding:4px 10px;font-size:11px;font-weight:600;cursor:pointer"><i class="fa fa-bell"></i> GP Alerts</button>
        </div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;padding-bottom:8px;border-bottom:1px dashed #F3C3D0;align-items:center">
        <div style="display:inline-flex;border:1px solid #8B1A3A;border-radius:8px;overflow:hidden;margin-right:8px">
          <button data-testid="nh-metric-sales" onclick="_nhSetMetric('sales')" style="padding:5px 14px;background:${_nhMetric==='sales'?'#8B1A3A':'#fff'};color:${_nhMetric==='sales'?'#fff':'#8B1A3A'};border:none;font-size:11px;font-weight:700;cursor:pointer;letter-spacing:0.5px">SALES</button>
          <button data-testid="nh-metric-gp" onclick="_nhSetMetric('gp')" style="padding:5px 14px;background:${_nhMetric==='gp'?'#8B1A3A':'#fff'};color:${_nhMetric==='gp'?'#fff':'#8B1A3A'};border:none;font-size:11px;font-weight:700;cursor:pointer;letter-spacing:0.5px">GP</button>
        </div>
        ${tabBtn('monthly','Monthly')}
        ${tabBtn('weekly','Weekly')}
        ${tabBtn('daily','Daily avg')}
        ${tabBtn('weekday','Weekday')}
        ${tabBtn('weekend','Weekend')}
      </div>
      ${covStrip}
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px">`;
    d.branches.forEach((b, idx) => {
      const ts = tierStyle(b.tier);
      html += `<div data-testid="nishka-branch-${b.branch}" style="padding:10px 12px;background:${ts.bg};border:1px solid ${ts.border};border-radius:8px;transition:transform 0.15s">
        <div onclick="_nhToggle(${idx})" style="cursor:pointer;display:flex;justify-content:space-between;align-items:baseline;margin-bottom:4px">
          <span style="font-weight:700;color:${ts.text};font-size:12px;text-transform:uppercase">${b.branch}</span>
          <span style="font-weight:800;color:${ts.text};font-size:18px">${b.achievement_pct}%</span>
        </div>
        <div onclick="_nhToggle(${idx})" style="cursor:pointer;font-size:10px;color:${ts.text};opacity:0.8">AED ${Math.round(b.actual).toLocaleString()} / ${Math.round(b.target).toLocaleString()}</div>
        <div onclick="event.stopPropagation();openGpTrend('${b.branch.toUpperCase()}')" style="cursor:pointer" title="Click for 12-month GP trend">${_nhSparkline((_nhTrend && _nhTrend.branches) ? _nhTrend.branches[b.branch.toUpperCase()] : null, ts.border)}</div>
        <div id="nh-detail-${idx}" style="display:none;margin-top:8px;padding-top:8px;border-top:1px dashed ${ts.border}">`;
      (b.products || []).forEach(p => {
        const pt = tierStyle(p.tier);
        html += `<div style="display:flex;justify-content:space-between;font-size:10.5px;color:${pt.text};margin:2px 0"><span style="font-weight:600;text-transform:capitalize">${p.product}</span><span style="font-weight:700">${p.achievement_pct}% · AED ${Math.round(p.actual).toLocaleString()}</span></div>`;
      });
      html += `</div></div>`;
    });
    html += '</div></div>';
    host.innerHTML = html;
    if (window.tulInitLogButtons) tulInitLogButtons();
  } catch (e) {
    host.innerHTML = `<div style="padding:10px 14px;background:#FEF2F2;border:1px solid #FCA5A5;border-radius:10px;font-size:12px;color:#991B1B"><i class="fa fa-exclamation-triangle"></i> Heatmap error: ${e.message}</div>`;
  }
}

function _nhSetGranularity(g) {
  _nhGranularity = g;
  const month = parseInt(document.getElementById('dash-month').value);
  const year = parseInt(document.getElementById('dash-year').value);
  renderNishkaHeatmap(month, year);
}

function _nhSetMetric(m) {
  _nhMetric = m;
  const month = parseInt(document.getElementById('dash-month').value);
  const year = parseInt(document.getElementById('dash-year').value);
  renderNishkaHeatmap(month, year);
}

function _nhToggle(idx) {
  const el = document.getElementById('nh-detail-' + idx);
  if (!el) return;
  el.style.display = el.style.display === 'none' ? 'block' : 'none';
}

function openNishkaTargetUpload() {
  const existing = document.getElementById('nishka-upload-modal');
  if (existing) existing.remove();
  const modal = document.createElement('div');
  modal.id = 'nishka-upload-modal';
  modal.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,0.55);display:flex;align-items:center;justify-content:center;z-index:10000;padding:20px';
  modal.innerHTML = `
    <div style="background:#fff;border-radius:12px;width:100%;max-width:520px;padding:24px;box-shadow:0 20px 60px rgba(0,0,0,0.3)">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:14px">
        <div>
          <div style="font-size:10px;font-weight:800;color:#C04365;letter-spacing:1px">NISHKA TARGETS</div>
          <div style="font-size:17px;font-weight:700;color:#111827">Upload "Target Branch Wise" Excel</div>
          <div style="font-size:11px;color:#6B7280;margin-top:3px">The file must contain 4 sheets: Gold Target, Gold gp Target, Diamond, Diamond Gp Target.</div>
        </div>
        <button onclick="document.getElementById('nishka-upload-modal').remove()" style="background:none;border:none;color:#6B7280;font-size:18px;cursor:pointer"><i class="fa fa-times"></i></button>
      </div>
      <input id="nishka-upload-input" data-testid="nishka-upload-input" type="file" accept=".xlsx,.xls" style="width:100%;padding:10px;border:2px dashed #F3C3D0;border-radius:8px;margin-bottom:10px" />
      <div id="nishka-upload-status" style="font-size:12px;color:#6B7280;min-height:18px;margin-bottom:10px"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px">
        <button onclick="document.getElementById('nishka-upload-modal').remove()" style="padding:7px 14px;background:#fff;border:1px solid #D1D5DB;color:#374151;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer">Cancel</button>
        <button id="nishka-upload-btn" data-testid="nishka-upload-submit" onclick="_nishkaUploadSubmit()" style="padding:7px 16px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer"><i class="fa fa-upload"></i> Upload &amp; Parse</button>
      </div>
    </div>`;
  document.body.appendChild(modal);
}

async function _nishkaUploadSubmit() {
  const input = document.getElementById('nishka-upload-input');
  const btn = document.getElementById('nishka-upload-btn');
  const status = document.getElementById('nishka-upload-status');
  if (!input || !input.files || !input.files[0]) { status.innerHTML = '<span style="color:#DC2626">Please choose a file first.</span>'; return; }
  const fd = new FormData();
  fd.append('file', input.files[0]);
  btn.disabled = true;
  btn.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Parsing…';
  status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Uploading (takes ~30s for a full year)…';
  try {
    status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Reading the file and working out each store\'s new targets…';
    const out = await tulUploadWithPreview(`${API}/excel/upload-nishka-targets`, fd, {   // pt.540 — preview first
      title: 'Check the new store targets before saving', file: input.files[0].name,
      onSaving: () => { status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Saving…'; },
    });
    if (out.cancelled) {
      status.innerHTML = '<span style="color:#92400E" data-testid="nishka-upload-cancelled">Cancelled — nothing was saved.</span>';
      btn.disabled = false; btn.innerHTML = '<i class="fa fa-upload"></i> Upload &amp; Parse';
      return;
    }
    const res = out.res, d = out.data;
    if (!res.ok) throw new Error(d.detail || 'Upload failed');
    const errors = (d.errors || []).length;
    const processed = d.sheets_processed || [];
    const skipped = d.sheets_skipped || [];
    const procList = processed.map(s => `${s.sheet} (${s.product}/${s.metric})`).join(', ');
    const upd = d.stores_updated || [], notIn = d.stores_not_in_file || [];   // pt.541
    let html = `<span style="color:#166534" data-testid="nishka-upload-saved">✔ Saved${upd.length ? ` — monthly targets updated for <b>${upd.join(', ')}</b>` : ''} · ${processed.length} target sheet(s) · ${d.annual_upserts} annual · ${d.monthly_upserts} monthly rows${errors?` · ${errors} error(s)`:''}</span>`;
    if ((d.helper_columns_ignored || []).length) html += `<div data-testid="nishka-upload-helper-cols" style="margin-top:6px;padding:6px 10px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:6px;color:#475569;font-size:12px">Extra columns skipped (not stores, nothing wrong): <b>${d.helper_columns_ignored.join(', ')}</b></div>`;
    if (notIn.length) html += `<div data-testid="nishka-upload-not-in-file" style="margin-top:6px;padding:6px 10px;background:#EFF6FF;border:1px solid #BFDBFE;border-radius:6px;color:#1E3A8A;font-size:12px">Not in this file — their current targets are kept as they are: <b>${notIn.join(', ')}</b></div>`;
    if (procList) html += `<div style="color:#166534;font-size:11px;margin-top:3px">${procList}</div>`;
    if (skipped.length) {
      html += `<div data-testid="nishka-upload-skipped" style="margin-top:8px;padding:8px 10px;background:#FEF3C7;border:1px solid #F59E0B;border-radius:6px;color:#92400E;font-size:12px"><i class="fa fa-exclamation-triangle" style="margin-right:6px"></i><b>${skipped.length} sheet(s) not imported</b> (not recognised as target sheets): ${skipped.join(', ')}.<br/>If any of these were meant to be Sales/GP targets, rename the tab to include the product + "Target" (e.g. "Gold Sales Target").</div>`;
    }
    // pt.486 — per-sheet store coverage + plain warnings (e.g. "AL QUOZ has a yearly total but no monthly block")
    const warnings = d.warnings || [];
    const covered = processed.filter(s => (s.monthly_branches || []).length).map(s => `<b>${s.sheet}</b>: ${(s.monthly_branches || []).join(', ')}`).join('<br/>');
    if (covered) html += `<div data-testid="nishka-upload-coverage" style="margin-top:8px;font-size:11px;color:#334155;line-height:1.6">Monthly targets loaded for —<br/>${covered}</div>`;
    if (warnings.length) {
      html += `<div data-testid="nishka-upload-warnings" style="margin-top:8px;padding:8px 10px;background:#FEE2E2;border:1px solid #FCA5A5;border-radius:6px;color:#991B1B;font-size:12px;line-height:1.6"><i class="fa fa-exclamation-triangle" style="margin-right:6px"></i><b>${warnings.length} thing(s) to check</b><br/>${warnings.map(w => '• ' + w).join('<br/>')}</div>`;
    }
    status.innerHTML = html;
    // Refresh heatmap
    const month = parseInt(document.getElementById('dash-month').value);
    const year = parseInt(document.getElementById('dash-year').value);
    renderNishkaHeatmap(month, year);
    // Auto-close only when nothing was skipped / flagged — otherwise keep the warning on screen.
    if (!skipped.length && !warnings.length) {
      setTimeout(() => { const m = document.getElementById('nishka-upload-modal'); if (m) m.remove(); }, 1500);
    } else {
      btn.disabled = false;
      btn.innerHTML = '<i class="fa fa-upload"></i> Upload &amp; Parse';
    }
  } catch (e) {
    status.innerHTML = `<span style="color:#DC2626">Error: ${e.message}</span>`;
    btn.disabled = false;
    btn.innerHTML = '<i class="fa fa-upload"></i> Upload & Parse';
  }
}

// expose to inline onclick handlers
window.renderNishkaHeatmap = renderNishkaHeatmap;
window.openNishkaTargetUpload = openNishkaTargetUpload;
window._nhToggle = _nhToggle;
window._nhSetGranularity = _nhSetGranularity;
window._nishkaUploadSubmit = _nishkaUploadSubmit;


/* -------------------------------------------------------------------
 * Daily Target Digest Settings (admin-configurable schedule & recipients)
 * ------------------------------------------------------------------- */
async function openDigestSettings() {
  const existing = document.getElementById('digest-settings-modal');
  if (existing) existing.remove();
  let s = { enabled: false, hour_uae: 21, minute_uae: 0, recipients: [], employee_ids: [], amber_threshold_pct: 70, green_threshold_pct: 95 };
  try {
    const r = await fetch(`${API}/target-digest/settings`);
    if (r.ok) s = await r.json();
  } catch (e) { /* fall through to defaults */ }

  const modal = document.createElement('div');
  modal.id = 'digest-settings-modal';
  modal.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,0.55);display:flex;align-items:center;justify-content:center;z-index:10001;padding:20px';
  modal.innerHTML = `
    <div style="background:#fff;border-radius:12px;width:100%;max-width:600px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,0.3);max-height:88vh;overflow:auto">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:16px">
        <div>
          <div style="font-size:10px;font-weight:800;color:#C04365;letter-spacing:1px">NISHKA DIGEST</div>
          <div style="font-size:17px;font-weight:700;color:#111827">Daily Target Achievement Digest</div>
          <div style="font-size:11px;color:#6B7280;margin-top:3px">Sends the branch-wise sales vs target heatmap every day to the chosen recipients.${s.last_sent_date ? ` Last sent: <b>${(window.fmtDate || ((x) => { if(!x) return ''; const p=String(x).split('-'); return p.length>=3?p[2].slice(0,2)+'/'+p[1]+'/'+p[0]:x;}))(s.last_sent_date)}</b>.` : ''}</div>
        </div>
        <button onclick="document.getElementById('digest-settings-modal').remove()" style="background:none;border:none;color:#6B7280;font-size:18px;cursor:pointer"><i class="fa fa-times"></i></button>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">
        <label style="display:flex;align-items:center;gap:8px;padding:10px 12px;border:1px solid #E5E7EB;border-radius:8px;cursor:pointer;grid-column:span 2">
          <input id="ds-enabled" data-testid="ds-enabled" type="checkbox" ${s.enabled?'checked':''} style="transform:scale(1.15)" />
          <span><b>Enable daily digest</b><br/><span style="font-size:11px;color:#6B7280">Digest will fire at the configured UAE time, once per day.</span></span>
        </label>
        <label style="font-size:12px;color:#374151"><div style="font-weight:600;margin-bottom:3px">Hour (UAE, 0-23)</div><input id="ds-hour" data-testid="ds-hour" type="number" min="0" max="23" value="${s.hour_uae}" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
        <label style="font-size:12px;color:#374151"><div style="font-weight:600;margin-bottom:3px">Minute</div><input id="ds-minute" data-testid="ds-minute" type="number" min="0" max="59" value="${s.minute_uae}" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
        <label style="font-size:12px;color:#374151;grid-column:span 2"><div style="font-weight:600;margin-bottom:3px">Email recipients (comma separated)</div><input id="ds-recipients" data-testid="ds-recipients" type="text" value="${(s.recipients||[]).join(', ')}" placeholder="chairman@nishka.ae, coo@nishka.ae" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
        <label style="font-size:12px;color:#374151;grid-column:span 2"><div style="font-weight:600;margin-bottom:3px">In-app notify employee IDs (comma separated)</div><input id="ds-empids" data-testid="ds-empids" type="text" value="${(s.employee_ids||[]).join(', ')}" placeholder="007, 043, 110" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
        <label style="font-size:12px;color:#374151"><div style="font-weight:600;margin-bottom:3px">Amber threshold % (below → red)</div><input id="ds-amber" data-testid="ds-amber" type="number" min="0" max="100" value="${s.amber_threshold_pct}" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
        <label style="font-size:12px;color:#374151"><div style="font-weight:600;margin-bottom:3px">Green threshold % (above → healthy)</div><input id="ds-green" data-testid="ds-green" type="number" min="0" max="100" value="${s.green_threshold_pct}" style="width:100%;padding:7px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" /></label>
      </div>
      <div id="ds-status" style="font-size:12px;color:#6B7280;min-height:18px;margin-bottom:10px"></div>
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <button onclick="_sendTestDigest()" data-testid="ds-send-test" style="padding:7px 14px;background:#fff;border:1px solid #F59E0B;color:#92400E;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer"><i class="fa fa-paper-plane"></i> Send Test Now</button>
        <div style="display:flex;gap:8px">
          <button onclick="document.getElementById('digest-settings-modal').remove()" style="padding:7px 14px;background:#fff;border:1px solid #D1D5DB;color:#374151;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer">Cancel</button>
          <button onclick="_saveDigestSettings()" data-testid="ds-save" style="padding:7px 16px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer"><i class="fa fa-save"></i> Save Settings</button>
        </div>
      </div>
    </div>`;
  document.body.appendChild(modal);
}

function _parseList(s) { return (s || '').split(',').map(x => x.trim()).filter(Boolean); }

async function _saveDigestSettings() {
  const body = {
    enabled: document.getElementById('ds-enabled').checked,
    hour_uae: parseInt(document.getElementById('ds-hour').value) || 21,
    minute_uae: parseInt(document.getElementById('ds-minute').value) || 0,
    recipients: _parseList(document.getElementById('ds-recipients').value),
    employee_ids: _parseList(document.getElementById('ds-empids').value),
    amber_threshold_pct: parseInt(document.getElementById('ds-amber').value) || 70,
    green_threshold_pct: parseInt(document.getElementById('ds-green').value) || 95,
  };
  const status = document.getElementById('ds-status');
  status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Saving…';
  try {
    const res = await fetch(`${API}/target-digest/settings`, { method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Save failed');
    status.innerHTML = `<span style="color:#166534">✔ Saved. Digest ${d.enabled ? 'will fire at ' + String(d.hour_uae).padStart(2,'0') + ':' + String(d.minute_uae).padStart(2,'0') + ' UAE daily.' : 'is disabled.'}</span>`;
    setTimeout(() => { const m = document.getElementById('digest-settings-modal'); if (m) m.remove(); }, 1200);
  } catch (e) {
    status.innerHTML = `<span style="color:#DC2626">Error: ${e.message}</span>`;
  }
}

async function _sendTestDigest() {
  const status = document.getElementById('ds-status');
  status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Sending test digest…';
  try {
    const res = await fetch(`${API}/target-digest/test`, { method: 'POST' });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Test failed');
    const emailResult = d.email || {};
    if (emailResult.success) {
      status.innerHTML = `<span style="color:#166534">✔ Test email sent (${d.branches} branches). Check your inbox.</span>`;
    } else {
      status.innerHTML = `<span style="color:#F59E0B">Preview generated (${d.branches} branches) but email ${emailResult.error ? 'failed: ' + emailResult.error : 'skipped (no recipients)'}</span>`;
    }
  } catch (e) {
    status.innerHTML = `<span style="color:#DC2626">Error: ${e.message}</span>`;
  }
}

window.openDigestSettings = openDigestSettings;
window._saveDigestSettings = _saveDigestSettings;
window._sendTestDigest = _sendTestDigest;


/* -------------------------------------------------------------------
 * GP Alert Settings — configurable floors per purity.
 * ------------------------------------------------------------------- */
async function openGPAlertSettings() {
  const existing = document.getElementById('gp-alert-modal');
  if (existing) existing.remove();
  let s = { enabled: true, floors: { '22K': 2, '24K': 0.5, '18K': 5, '14K': 5 }, ceiling_pct: 60, notify_employee_ids: [], recipients: [] };
  try {
    const r = await fetch(`${API}/gp-alerts/settings`);
    if (r.ok) s = await r.json();
  } catch (e) {}

  let alerts = { count: 0, alerts: [] };
  try {
    const r = await fetch(`${API}/gp-alerts?resolved=false&limit=50`);
    if (r.ok) alerts = await r.json();
  } catch (e) {}

  const alertRows = alerts.alerts.map(a => {
    const badgeColor = a.problem === 'below_floor' ? '#DC2626' : '#F59E0B';
    return `<tr style="border-bottom:1px solid #F0F0F0">
      <td style="padding:6px 8px;font-weight:600;color:#36121B">${a.branch}</td>
      <td style="padding:6px 8px;color:#6B7280">${a.year}</td>
      <td style="padding:6px 8px">${a.purity}</td>
      <td style="padding:6px 8px;text-align:right;font-weight:700;color:${badgeColor}">${a.gp_percent}%</td>
      <td style="padding:6px 8px;text-align:right;color:#6B7280">${a.threshold}%</td>
      <td style="padding:6px 8px;text-align:center"><span style="padding:2px 8px;border-radius:10px;background:${badgeColor};color:#fff;font-size:9.5px;font-weight:700">${a.problem==='below_floor'?'LOW':'HIGH'}</span></td>
      <td style="padding:6px 8px;text-align:right"><button data-testid="gp-resolve-${a.id}" onclick="_gpResolve('${a.id}')" style="padding:3px 8px;background:#fff;border:1px solid #D1D5DB;color:#374151;border-radius:4px;font-size:10px;cursor:pointer">Resolve</button></td>
    </tr>`;
  }).join('') || '<tr><td colspan="7" style="padding:20px;text-align:center;color:#9CA3AF;font-size:11px">No active alerts. Set floors below and click "Re-evaluate".</td></tr>';

  const modal = document.createElement('div');
  modal.id = 'gp-alert-modal';
  modal.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,0.55);display:flex;align-items:center;justify-content:center;z-index:10001;padding:20px';
  modal.innerHTML = `
    <div style="background:#fff;border-radius:12px;width:100%;max-width:760px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,0.3);max-height:90vh;overflow:auto">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:16px">
        <div>
          <div style="font-size:10px;font-weight:800;color:#C04365;letter-spacing:1px">NISHKA GP ALERTS</div>
          <div style="font-size:17px;font-weight:700;color:#111827">Gold GP Anomaly Detection</div>
          <div style="font-size:11px;color:#6B7280;margin-top:3px">Auto-flags branch × purity combos whose GP% breaches your floors or ceiling${s.last_evaluated_at ? ` · Last eval: <b>${fmtDateTime(s.last_evaluated_at)}</b>` : ''}.</div>
        </div>
        <button onclick="document.getElementById('gp-alert-modal').remove()" style="background:none;border:none;color:#6B7280;font-size:18px;cursor:pointer"><i class="fa fa-times"></i></button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-bottom:14px">
        <label style="font-size:11px;color:#374151;grid-column:span 5;display:flex;align-items:center;gap:8px;padding:8px 12px;border:1px solid #E5E7EB;border-radius:6px;cursor:pointer"><input id="gp-enabled" data-testid="gp-enabled" type="checkbox" ${s.enabled?'checked':''} /><b>Enable GP Alerts</b> — fire whenever an uploaded Gold Sales file shows breaches</label>
        ${['22K','24K','18K','14K'].map(p => `<label style="font-size:11px;color:#374151"><div style="font-weight:600;margin-bottom:3px">${p} floor %</div><input id="gp-floor-${p}" data-testid="gp-floor-${p}" type="number" step="0.1" value="${(s.floors||{})[p]??0}" style="width:100%;padding:6px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px" /></label>`).join('')}
        <label style="font-size:11px;color:#374151"><div style="font-weight:600;margin-bottom:3px">Ceiling %</div><input id="gp-ceiling" data-testid="gp-ceiling" type="number" step="0.1" value="${s.ceiling_pct??60}" style="width:100%;padding:6px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px" /></label>
        <label style="font-size:11px;color:#374151;grid-column:span 3"><div style="font-weight:600;margin-bottom:3px">Notify employee IDs (comma separated)</div><input id="gp-empids" data-testid="gp-empids" type="text" value="${(s.notify_employee_ids||[]).join(', ')}" placeholder="006, 007" style="width:100%;padding:6px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px" /></label>
        <label style="font-size:11px;color:#374151;grid-column:span 2"><div style="font-weight:600;margin-bottom:3px">Email recipients</div><input id="gp-recipients" data-testid="gp-recipients" type="text" value="${(s.recipients||[]).join(', ')}" placeholder="coo@nishka.ae" style="width:100%;padding:6px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:12px" /></label>
      </div>
      <div id="gp-status" style="font-size:12px;color:#6B7280;min-height:18px;margin-bottom:10px"></div>
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:14px">
        <button onclick="_gpEvaluate()" data-testid="gp-eval-btn" style="padding:7px 14px;background:#fff;border:1px solid #F59E0B;color:#92400E;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer"><i class="fa fa-bolt"></i> Re-evaluate Now</button>
        <div style="display:flex;gap:8px">
          <button onclick="document.getElementById('gp-alert-modal').remove()" style="padding:7px 14px;background:#fff;border:1px solid #D1D5DB;color:#374151;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer">Close</button>
          <button onclick="_gpSaveSettings()" data-testid="gp-save-btn" style="padding:7px 16px;background:#C04365;color:#fff;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer"><i class="fa fa-save"></i> Save Settings</button>
        </div>
      </div>
      <div style="font-size:11px;font-weight:700;color:#8B1A3A;letter-spacing:0.5px;margin-bottom:6px">ACTIVE ALERTS (${alerts.count || 0})</div>
      <table style="width:100%;border-collapse:collapse;border:1px solid #E5E7EB;border-radius:6px;overflow:hidden">
        <thead><tr style="background:#FDF2F4;font-size:10px;color:#8B1A3A;text-transform:uppercase">
          <th style="padding:8px;text-align:left">Branch</th><th style="padding:8px">Year</th>
          <th style="padding:8px">Purity</th><th style="padding:8px;text-align:right">GP %</th>
          <th style="padding:8px;text-align:right">Threshold</th><th style="padding:8px;text-align:center">Status</th>
          <th style="padding:8px;text-align:right">Action</th></tr></thead>
        <tbody id="gp-alerts-body">${alertRows}</tbody>
      </table>
    </div>`;
  document.body.appendChild(modal);
}

async function _gpSaveSettings() {
  const body = {
    enabled: document.getElementById('gp-enabled').checked,
    floors: {
      '22K': parseFloat(document.getElementById('gp-floor-22K').value) || 0,
      '24K': parseFloat(document.getElementById('gp-floor-24K').value) || 0,
      '18K': parseFloat(document.getElementById('gp-floor-18K').value) || 0,
      '14K': parseFloat(document.getElementById('gp-floor-14K').value) || 0,
    },
    ceiling_pct: parseFloat(document.getElementById('gp-ceiling').value) || 60,
    notify_employee_ids: _parseList(document.getElementById('gp-empids').value),
    recipients: _parseList(document.getElementById('gp-recipients').value),
  };
  const status = document.getElementById('gp-status');
  status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Saving…';
  try {
    const res = await fetch(`${API}/gp-alerts/settings`, { method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
    if (!res.ok) throw new Error('save failed');
    status.innerHTML = '<span style="color:#166534">✔ Saved. Future uploads will auto-evaluate against these floors.</span>';
  } catch (e) {
    status.innerHTML = `<span style="color:#DC2626">Error: ${e.message}</span>`;
  }
}

async function _gpEvaluate() {
  const status = document.getElementById('gp-status');
  status.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Evaluating…';
  try {
    const res = await fetch(`${API}/gp-alerts/evaluate`, { method: 'POST' });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'eval failed');
    status.innerHTML = `<span style="color:#166534">✔ ${d.count} alert(s) recorded. Reloading list…</span>`;
    setTimeout(() => openGPAlertSettings(), 600);
  } catch (e) {
    status.innerHTML = `<span style="color:#DC2626">Error: ${e.message}</span>`;
  }
}

async function _gpResolve(id) {
  try {
    await fetch(`${API}/gp-alerts/${id}/resolve`, { method: 'POST' });
    openGPAlertSettings();
  } catch (e) { alert('Resolve failed: ' + e.message); }
}

window.openGPAlertSettings = openGPAlertSettings;
window._gpSaveSettings = _gpSaveSettings;
window._gpEvaluate = _gpEvaluate;
window._gpResolve = _gpResolve;


/* -------------------------------------------------------------------
 * Comprehensive Targets Panel
 * Renders YTD KPIs (Sales + GP) and a per-branch × category breakdown
 * powered by /api/branch-targets/comprehensive.
 * ------------------------------------------------------------------- */
async function renderTargetsComprehensive(month, year) {
  const target = document.getElementById('dash-targets-comp');
  if (!target) return;
  target.innerHTML = '';
  try {
    const res = await fetch(API + `/branch-targets/comprehensive?year=${year}&month=${month}`);
    if (!res.ok) return;
    const data = await res.json();
    if (!data.has_targets) return;
    target.innerHTML = _ntcRender(data, month, year);
  } catch (e) { console.error('targets-comp load error', e); }
}

function _ntcFmt(n) {
  return new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);
}

function _ntcTierColor(tier, pct) {
  if (tier === 'green' || pct >= 95) return '#16A34A';
  if (tier === 'amber' || pct >= 70) return '#F59E0B';
  return '#DC2626';
}

function _ntcKpi(title, label, row) {
  const color = _ntcTierColor(row.tier, row.achievement_pct);
  return `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px;border-left:4px solid ${color}" data-testid="ntc-kpi-${title}-${label}">
      <div style="font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:1px;font-weight:700">${title} · ${label}</div>
      <div style="font-size:16px;font-weight:800;color:#1a1a2e;margin-top:4px">AED ${_ntcFmt(row.actual)}</div>
      <div style="font-size:11px;color:#6B7280">of AED ${_ntcFmt(row.target)}</div>
      <div style="margin-top:6px;display:flex;align-items:center;gap:6px">
        <div style="flex:1;background:#F3F4F6;border-radius:3px;height:6px;overflow:hidden"><div style="width:${Math.min(row.achievement_pct,100)}%;height:100%;background:${color}"></div></div>
        <span style="font-size:12px;font-weight:800;color:${color};min-width:40px;text-align:right">${row.achievement_pct}%</span>
      </div>
    </div>`;
}

function _ntcRender(data, month, year) {
  const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const monthLabel = `${monthNames[month]} ${year}`;
  let html = '<div class="card" style="padding:18px" data-testid="ntc-comprehensive-card">';

  // Header
  html += `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">`;
  html += `<div><div style="font-size:11px;color:#C04365;letter-spacing:1px;font-weight:700;text-transform:uppercase">Branch Targets · YTD + Category Breakdown</div>`;
  // v213.20: DD/MM/YYYY everywhere (DEV_CONVENTIONS.md rule #1).
  const _fd = (window.fmtDate || ((s) => { if (!s) return ''; const p = String(s).split('-'); return p.length===3 ? `${p[2].slice(0,2)}/${p[1]}/${p[0]}` : s; }));
  html += `<div style="font-size:14px;font-weight:700;color:#1a1a2e">${monthLabel} (MTD) · YTD ${_fd(data.ytd_range.from)} → ${_fd(data.ytd_range.to)}</div></div>`;
  html += `</div>`;

  // Top KPI strip — Org-wide MTD + YTD for Sales & GP
  html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-bottom:14px">';
  html += _ntcKpi('Sales', 'MTD', data.totals.mtd.sales);
  html += _ntcKpi('Sales', 'YTD', data.totals.ytd.sales);
  html += _ntcKpi('Gross Profit', 'MTD', data.totals.mtd.gp);
  html += _ntcKpi('Gross Profit', 'YTD', data.totals.ytd.gp);
  html += '</div>';

  // Per-branch comprehensive table
  html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="ntc-table">';
  html += '<thead><tr style="background:#FDF2F4;color:#8B1A3A;font-size:10px;text-transform:uppercase;letter-spacing:0.5px">';
  html += '<th rowspan="2" style="padding:10px;border:1px solid #F0D4DB;text-align:left">Branch</th>';
  html += '<th colspan="3" style="padding:8px;border:1px solid #F0D4DB">Sales (MTD)</th>';
  html += '<th colspan="3" style="padding:8px;border:1px solid #F0D4DB">Gross Profit (MTD)</th>';
  html += '<th colspan="3" style="padding:8px;border:1px solid #F0D4DB;background:#FFF7ED">Sales (YTD)</th>';
  html += '<th colspan="3" style="padding:8px;border:1px solid #F0D4DB;background:#FFF7ED">Gross Profit (YTD)</th>';
  html += '</tr><tr style="background:#FDF2F4;color:#8B1A3A;font-size:10px">';
  for (let i = 0; i < 4; i++) {
    const bg = i >= 2 ? 'background:#FFF7ED;' : '';
    html += `<th style="padding:6px;border:1px solid #F0D4DB;${bg}text-align:right">Actual</th>`;
    html += `<th style="padding:6px;border:1px solid #F0D4DB;${bg}text-align:right">Target</th>`;
    html += `<th style="padding:6px;border:1px solid #F0D4DB;${bg}text-align:right">%</th>`;
  }
  html += '</tr></thead><tbody>';

  data.branches.forEach((b, idx) => {
    const isOpen = false;
    html += `<tr style="background:${idx%2===0?'#fff':'#FAFAFA'};cursor:pointer" onclick="toggleNtcCats(${idx})" data-testid="ntc-row-${b.branch}">`;
    html += `<td style="padding:8px;border:1px solid #F3F4F6;font-weight:700;text-transform:uppercase;color:#1a1a2e"><i class="fa fa-chevron-right" id="ntc-chev-${idx}" style="font-size:10px;color:#9CA3AF;margin-right:6px;transition:transform 0.2s"></i>${b.branch}</td>`;
    [b.mtd.sales, b.mtd.gp, b.ytd.sales, b.ytd.gp].forEach((r, ci) => {
      const c = _ntcTierColor(r.tier, r.achievement_pct);
      const note = ci >= 2 && b.ytd.note ? ` title="YTD measured on ${b.ytd.note}"` : '';
      html += `<td style="padding:8px;border:1px solid #F3F4F6;text-align:right"${note}>${_ntcFmt(r.actual)}</td>`;
      html += `<td style="padding:8px;border:1px solid #F3F4F6;text-align:right;color:#6B7280"${note}>${_ntcFmt(r.target)}</td>`;
      html += `<td style="padding:8px;border:1px solid #F3F4F6;text-align:right;font-weight:700;color:${c}"${note}>${r.achievement_pct}%${ci >= 2 && b.ytd.note ? ' <span style="color:#94A3B8;font-weight:400;font-size:10px">*</span>' : ''}</td>`;
    });
    html += '</tr>';

    // Categories drill-down row (hidden by default)
    if (b.categories.length) {
      html += `<tr id="ntc-cats-${idx}" style="display:none"><td colspan="13" style="padding:0;border:1px solid #F3F4F6;background:#F9FAFB">`;
      html += `<div style="padding:10px 14px"><div style="font-size:11px;font-weight:700;color:#6B7280;text-transform:uppercase;margin-bottom:6px;letter-spacing:0.5px">Category Breakdown — ${b.branch.toUpperCase()} (${monthLabel} MTD)</div>`;
      html += '<table style="width:100%;border-collapse:collapse;font-size:11px"><thead><tr style="background:#fff;color:#6B7280">';
      html += '<th style="padding:6px;text-align:left">Category</th>';
      html += '<th style="padding:6px;text-align:right">Sales Actual</th>';
      html += '<th style="padding:6px;text-align:right">Sales Target</th>';
      html += '<th style="padding:6px;text-align:right">Sales %</th>';
      html += '<th style="padding:6px;text-align:right">GP Actual</th>';
      html += '<th style="padding:6px;text-align:right">GP Target</th>';
      html += '<th style="padding:6px;text-align:right">GP %</th>';
      html += '</tr></thead><tbody>';
      b.categories.forEach(c => {
        const sc = _ntcTierColor(c.sales.tier, c.sales.achievement_pct);
        const gc = _ntcTierColor(c.gp.tier, c.gp.achievement_pct);
        html += `<tr style="background:#fff"><td style="padding:6px;font-weight:600;color:#1a1a2e">${c.category}</td>`;
        html += `<td style="padding:6px;text-align:right">${_ntcFmt(c.sales.actual)}</td>`;
        html += `<td style="padding:6px;text-align:right;color:#9CA3AF">${_ntcFmt(c.sales.target)}</td>`;
        html += `<td style="padding:6px;text-align:right;font-weight:700;color:${sc}">${c.sales.achievement_pct}%</td>`;
        html += `<td style="padding:6px;text-align:right">${_ntcFmt(c.gp.actual)}</td>`;
        html += `<td style="padding:6px;text-align:right;color:#9CA3AF">${_ntcFmt(c.gp.target)}</td>`;
        html += `<td style="padding:6px;text-align:right;font-weight:700;color:${gc}">${c.gp.achievement_pct}%</td>`;
        html += '</tr>';
      });
      html += '</tbody></table></div></td></tr>';
    }
  });

  html += '</tbody></table></div>';
  html += _ntcSilverCard(data, month, year, monthLabel);
  html += '</div>';
  return html;
}

// pt.389 — Silver counter gets its own monthly Sales + GP target card (manual entry, management).
function _ntcSilverCard(data, month, year, monthLabel) {
  const sb = (data.branches || []).find(b => /silver/i.test(b.branch || ''));
  // Silver sold at other counters (SJW / SCSB category rows) is added so the card measures ALL silver.
  let sAct = sb ? sb.mtd.sales.actual : 0, gAct = sb ? sb.mtd.gp.actual : 0, sTgt = sb ? sb.mtd.sales.target : 0, gTgt = sb ? sb.mtd.gp.target : 0;
  (data.branches || []).forEach(b => { if (b === sb) return; (b.categories || []).forEach(c => { if (c.category === 'Silver') { sAct += c.sales.actual; gAct += c.gp.actual; sTgt += c.sales.target; gTgt += c.gp.target; } }); });
  const sp = sTgt > 0 ? Math.round(sAct / sTgt * 100) : 0, gpp = gTgt > 0 ? Math.round(gAct / gTgt * 100) : 0;
  const sc = sTgt > 0 ? _ntcTierColor(null, sp) : '#9CA3AF', gc = gTgt > 0 ? _ntcTierColor(null, gpp) : '#9CA3AF';
  const bar = (pct, col, has) => `<div style="flex:1;background:#F3F4F6;border-radius:3px;height:6px;overflow:hidden"><div style="width:${has ? Math.min(pct, 100) : 0}%;height:100%;background:${col}"></div></div>`;
  const canEdit = typeof currentUser !== 'undefined' && currentUser && (currentUser.is_admin || ['manager', 'director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'admin', 'ceo', 'hr'].indexOf(String(currentUser.role || '').toLowerCase()) >= 0 || String(currentUser.employee_id).toLowerCase() === 'superadmin');
  const flash = window._ntcSilverFlash || ''; window._ntcSilverFlash = '';
  const monthlyS = sb && sb.mtd.sales.target > 0 ? Math.round(sb.mtd.sales.target) : '', monthlyG = sb && sb.mtd.gp.target > 0 ? Math.round(sb.mtd.gp.target) : '';
  return `
    <div class="card" style="margin-top:14px;padding:14px 16px;border:1px solid #CBD5E1;border-left:4px solid #475569;background:linear-gradient(180deg,#F8FAFC,#fff)" data-testid="ntc-silver-card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <div><div style="font-size:11px;color:#475569;letter-spacing:1px;font-weight:700;text-transform:uppercase"><i class="fa fa-ring" style="margin-right:4px"></i>Silver Counter · own monthly target</div>
        <div style="font-size:12px;color:#64748b">${monthLabel} · SJW (Silver Jewellery) + SCSB (Silver Coins / Bullion)${sb ? ' · counter ' + sb.branch.toUpperCase() : ''}</div></div>
        ${canEdit ? `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap" data-testid="ntc-silver-form">
          <label style="font-size:11px;color:#475569">Sales target <input id="ntc-silver-sales" data-testid="ntc-silver-sales" type="number" min="0" step="1000" placeholder="AED" value="${monthlyS}" style="width:110px;border:1px solid #CBD5E1;border-radius:6px;padding:4px 8px;font-size:12px"></label>
          <label style="font-size:11px;color:#475569">GP target <input id="ntc-silver-gp" data-testid="ntc-silver-gp" type="number" min="0" step="500" placeholder="AED" value="${monthlyG}" style="width:100px;border:1px solid #CBD5E1;border-radius:6px;padding:4px 8px;font-size:12px"></label>
          <label style="font-size:10.5px;color:#64748b;display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="ntc-silver-rest" data-testid="ntc-silver-rest"> rest of ${year}</label>
          <button onclick="_ntcSaveSilver(${year},${month})" data-testid="ntc-silver-save" style="background:#1A1A2E;color:#fff;border:0;padding:5px 12px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Save</button>
          ${(sTgt > 0 || gTgt > 0) ? `<button onclick="_ntcRemoveSilver(${year},${month})" data-testid="ntc-silver-remove" title="Remove this month's silver target" style="background:#fff;color:#B42318;border:1px solid #FECACA;padding:4px 10px;border-radius:999px;cursor:pointer;font-size:11px;font-weight:700">Remove</button>` : ''}
          <span id="ntc-silver-msg" data-testid="ntc-silver-msg" style="font-size:11px;color:${flash ? '#166534' : '#64748b'}">${flash}</span></div>` : ''}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:10px">
        <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px;border-left:4px solid ${sc}" data-testid="ntc-silver-sales-kpi">
          <div style="font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:1px;font-weight:700">Silver Sales · MTD</div>
          <div style="font-size:16px;font-weight:800;color:#1a1a2e;margin-top:4px">AED ${_ntcFmt(sAct)}</div>
          <div style="font-size:11px;color:#6B7280">${sTgt > 0 ? 'of AED ' + _ntcFmt(sTgt) : 'no silver sales target set for ' + monthLabel}</div>
          <div style="margin-top:6px;display:flex;align-items:center;gap:6px">${bar(sp, sc, sTgt > 0)}<span style="font-size:12px;font-weight:800;color:${sc};min-width:40px;text-align:right">${sTgt > 0 ? sp + '%' : '—'}</span></div>
        </div>
        <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:12px;border-left:4px solid ${gc}" data-testid="ntc-silver-gp-kpi">
          <div style="font-size:10px;color:#6B7280;text-transform:uppercase;letter-spacing:1px;font-weight:700">Silver Gross Profit · MTD</div>
          <div style="font-size:16px;font-weight:800;color:#1a1a2e;margin-top:4px">AED ${_ntcFmt(gAct)}</div>
          <div style="font-size:11px;color:#6B7280">${gTgt > 0 ? 'of AED ' + _ntcFmt(gTgt) : 'no silver GP target set for ' + monthLabel}</div>
          <div style="margin-top:6px;display:flex;align-items:center;gap:6px">${bar(gpp, gc, gTgt > 0)}<span style="font-size:12px;font-weight:800;color:${gc};min-width:40px;text-align:right">${gTgt > 0 ? gpp + '%' : '—'}</span></div>
        </div>
      </div>
    </div>`;
}

async function _ntcRemoveSilver(year, month) {
  if (!confirm('Remove the Silver counter target for this month and the remaining months of ' + year + '?')) return;
  const msg = document.getElementById('ntc-silver-msg');
  try {
    const res = await fetch(API + `/branch-targets/silver?year=${year}&month=${month}&rest_of_year=true`, { method: 'DELETE' });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) { if (msg) { msg.style.color = '#B42318'; msg.textContent = d.detail || 'Could not remove'; } return; }
    window._ntcSilverFlash = 'Silver target removed';
    renderTargetsComprehensive(month, year);
  } catch (e) { if (msg) { msg.style.color = '#B42318'; msg.textContent = 'Could not remove'; } }
}

async function _ntcSaveSilver(year, month) {
  const msg = document.getElementById('ntc-silver-msg');
  const sales = parseFloat(document.getElementById('ntc-silver-sales').value || '0'), gp = parseFloat(document.getElementById('ntc-silver-gp').value || '0');
  if (!(sales > 0) && !(gp > 0)) { if (msg) { msg.style.color = '#B42318'; msg.textContent = 'Enter a sales and/or GP target'; } return; }
  if (msg) { msg.style.color = '#64748b'; msg.textContent = 'Saving…'; }
  try {
    const res = await fetch(API + '/branch-targets/silver', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ year, month, sales, gp, apply_to_rest_of_year: !!document.getElementById('ntc-silver-rest').checked }) });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) { if (msg) { msg.style.color = '#B42318'; msg.textContent = d.detail || 'Could not save'; } return; }
    window._ntcSilverFlash = `Saved for ${(d.months || []).length} month${(d.months || []).length === 1 ? '' : 's'}`;
    renderTargetsComprehensive(month, year);
  } catch (e) { if (msg) { msg.style.color = '#B42318'; msg.textContent = 'Could not save'; } }
}

function toggleNtcCats(idx) {
  const row = document.getElementById('ntc-cats-' + idx);
  const chev = document.getElementById('ntc-chev-' + idx);
  if (!row) return;
  if (row.style.display === 'none') {
    row.style.display = '';
    if (chev) chev.style.transform = 'rotate(90deg)';
  } else {
    row.style.display = 'none';
    if (chev) chev.style.transform = '';
  }
}


function renderDashboardContent(data, month, year) {
  const content = document.getElementById('dash-content');
  if (!data.salespeople || data.salespeople.length === 0) {
    content.innerHTML = '<div style="padding:30px;text-align:center;color:#888">No sales data found for this period. Upload Excel data in Sales Analysis first.</div>';
    return;
  }

  const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  let html = '';

  // Last data date info
  if (data.last_data_date) {
    const parts = data.last_data_date.split('-');
    const formatted = parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : data.last_data_date;
    html += `<div style="background:#FDF2F4;border:1px solid #F0D4DB;border-radius:8px;padding:8px 14px;margin-bottom:14px;font-size:12px;color:#C04365;font-weight:600" data-testid="dash-last-date">`;
    html += `<i class="fa fa-calendar-check-o" style="margin-right:5px"></i>Data available till ${formatted}`;
    html += `</div>`;
  }

  // Group salespeople by branch for drill-down
  const branchSPMap = {};
  data.salespeople.forEach(sp => {
    if (!branchSPMap[sp.branch]) branchSPMap[sp.branch] = [];
    branchSPMap[sp.branch].push(sp);
  });

  // Branch summary cards WITH drill-down
  if (data.branch_summary && data.branch_summary.length > 0) {
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px;margin-bottom:20px" data-testid="dash-branch-cards">';
    data.branch_summary.forEach((bs, idx) => {
      const gpAch = (bs.gp_achievement_pct != null ? bs.gp_achievement_pct : 0);
      const achColor = gpAch >= 100 ? '#2d6a4f' : gpAch >= 80 ? '#e9c46a' : '#e76f51';
      const barWidth = Math.min(gpAch, 150);
      const spList = branchSPMap[bs.branch] || [];
      html += `<div style="background:#fff;border:1px solid #e0e0e0;border-radius:10px;overflow:hidden;border-left:4px solid ${achColor}">`;
      html += `<div style="padding:16px;cursor:pointer" onclick="toggleBranchDrill(${idx})" data-testid="dash-branch-card-${bs.branch}">`;
      html += `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">`;
      html += `<span style="font-weight:700;color:#1a1a2e;font-size:15px">${bs.branch}</span>`;
      html += `<div style="display:flex;align-items:center;gap:8px">`;
      html += `<span style="font-size:20px;font-weight:800;color:${achColor}">${gpAch}%</span>`;
      html += `<i class="fa fa-chevron-down branch-drill-icon" id="drill-icon-${idx}" style="color:#888;transition:transform 0.2s;font-size:12px"></i>`;
      html += `</div></div>`;
      // Progress bar
      html += `<div style="background:#f0f0f0;border-radius:4px;height:8px;margin-bottom:10px;overflow:hidden">`;
      html += `<div style="width:${Math.min(barWidth, 100)}%;height:100%;background:${achColor};border-radius:4px;transition:width 0.5s"></div>`;
      html += `</div>`;
      html += `<div style="font-size:12px;color:#555;line-height:1.8">`;
      html += `Sales: <strong>AED ${bs.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</strong> &bull; Bills: <strong>${bs.total_bills}</strong> &bull; Team: <strong>${bs.salespeople_count}</strong><br>`;
      html += `Gross Profit: <strong style="color:${bs.total_profit>=0?'#2d6a4f':'#e76f51'}">AED ${bs.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</strong> / GP Target: <strong>AED ${(bs.gp_target_amount||0).toLocaleString(undefined,{minimumFractionDigits:2})}</strong><br>`;
      // pt.486 — staff GP targets not entered: the card shows the store's Target-sheet GP (or says there is none) and tells the director
      if (bs.gp_target_source && bs.gp_target_source !== 'staff' && bs.gp_target_note) {
        html += `<span data-testid="dash-branch-gp-note-${bs.branch}" style="display:inline-block;margin:2px 0 4px;padding:2px 8px;border-radius:999px;background:${bs.gp_target_source==='store_sheet'?'#FEF3C7':'#FEE2E2'};color:${bs.gp_target_source==='store_sheet'?'#92400E':'#B42318'};font-size:10.5px;font-weight:700;line-height:1.5"><i class="fa fa-exclamation-triangle" style="margin-right:4px"></i>${bs.gp_target_note}</span><br>`;
      }
      html += `Incentive: <strong style="color:#4361ee">AED ${bs.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</strong>`;
      html += `</div></div>`;
      // Drill-down: salespeople list (hidden by default)
      html += `<div id="drill-content-${idx}" style="display:none;border-top:1px solid #e0e0e0;padding:12px 16px;background:#f8f9fa" data-testid="drill-content-${bs.branch}">`;
      if (spList.length > 0) {
        html += `<div style="font-size:11px;font-weight:600;color:#888;margin-bottom:6px;text-transform:uppercase">Team Members (${spList.length})</div>`;
        spList.forEach((sp, si) => {
          const spAchColor = sp.achievement_pct >= 100 ? '#2d6a4f' : sp.achievement_pct >= 80 ? '#e9c46a' : '#e76f51';
          const spBg = si % 2 === 0 ? '#fff' : '#f0f2f5';
          html += `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:6px;margin-bottom:4px;background:${spBg};border:1px solid #e9ecef">`;
          html += `<div style="display:flex;align-items:center;gap:8px">`;
          const badge = sp.rank <= 3 ? `<span style="background:#D4A017;color:#fff;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:800">${sp.rank}</span>` : `<span style="background:#e0e0e0;color:#555;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700">${sp.rank}</span>`;
          html += badge;
          html += `<div><div style="font-weight:600;font-size:12px;color:#1a1a2e">${sp.sales_person}</div>`;
          html += `<div style="font-size:11px;color:#888">AED ${sp.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})} &bull; ${sp.total_bills} bills &bull; ${sp.total_gross_wt.toFixed(1)}gm</div>`;
          html += `</div></div>`;
          html += `<div style="text-align:right">`;
          if (sp.target_amount > 0) {
            html += `<div style="font-size:14px;font-weight:800;color:${spAchColor}">${sp.achievement_pct}%</div>`;
          }
          html += `<div style="font-size:11px;color:#4361ee;font-weight:600">AED ${sp.incentive.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</div>`;
          html += `</div></div>`;
        });
      }
      html += `</div></div>`;
    });
    html += '</div>';
  }

  // Full salesperson performance table
  html += `<h4 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1a1a2e"><i class="fa fa-trophy" style="color:#D4A017;margin-right:6px"></i>Salesperson Performance — ${monthNames[month]} ${year}</h4>`;
  html += '<div style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="dash-performance-table">';
  html += '<thead><tr style="background:#1a1a2e;color:#fff">';
  html += '<th style="padding:10px 8px;text-align:center;width:40px">Rank</th>';
  html += '<th style="padding:10px 12px;text-align:left">Salesperson</th>';
  html += '<th style="padding:10px 8px;text-align:left">Branch</th>';
  html += '<th style="padding:10px 8px;text-align:right">Sales (AED)</th>';
  // v212.9 (18/05/2026): renamed "Target (AED)" → "Monthly Target (AED)"
  // and added an inline tooltip to make it unambiguous that this is the
  // un-prorated full-month uploaded target. User was confused when the
  // mobile app (custom date range) showed prorated values that didn't
  // match what they saw here.
  html += '<th style="padding:10px 8px;text-align:right" title="The full-month GP (Gross Profit) target — sum of category targets. Ranking and Achievement % are based on GP achieved vs this GP target.">Monthly GP Target (AED) ℹ</th>';
  html += '<th style="padding:10px 8px;text-align:center;width:120px">GP Achievement</th>';
  html += '<th style="padding:10px 8px;text-align:right">Gross Profit (AED)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Gross Wt (gm)</th>';
  html += '<th style="padding:10px 8px;text-align:right">Bills</th>';
  html += '<th style="padding:10px 8px;text-align:right">Incentive (AED)</th>';
  html += '</tr></thead><tbody>';

  data.salespeople.forEach((sp, i) => {
    const bg = i % 2 === 0 ? '#fff' : '#f8f9fa';
    const ach = sp.gp_achievement_pct != null ? sp.gp_achievement_pct : 0;
    const achColor = ach >= 100 ? '#2d6a4f' : ach >= 80 ? '#e9c46a' : ach >= 60 ? '#f4a261' : '#e76f51';
    const rankIcon = sp.rank === 1 ? '<i class="fa fa-trophy" style="color:#D4A017"></i>' : sp.rank === 2 ? '<i class="fa fa-trophy" style="color:#95a5a6"></i>' : sp.rank === 3 ? '<i class="fa fa-trophy" style="color:#cd7f32"></i>' : sp.rank;
    const gpTarget = sp.gp_target_amount != null ? sp.gp_target_amount : 0;

    html += `<tr style="background:${bg};cursor:pointer" onclick="toggleSpDetail(${i})" data-testid="dash-sp-row-${i}" title="Click to see the full incentive breakdown">`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center;font-weight:700">${rankIcon}</td>`;
    html += `<td style="padding:8px 12px;border-bottom:1px solid #e0e0e0;font-weight:600">${sp.sales_person} <i class="fa fa-chevron-down" id="sp-caret-${i}" style="font-size:9px;color:#bbb;transition:transform .2s"></i></td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;font-size:11px">${sp.branch}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">${sp.total_sales.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${gpTarget > 0 ? gpTarget.toLocaleString(undefined,{minimumFractionDigits:2}) : '<span style="color:#aaa">Not set</span>'}</td>`;

    // GP Achievement bar
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center">`;
    if (gpTarget > 0) {
      const barW = Math.min(ach, 150);
      html += `<div style="display:flex;align-items:center;gap:6px">`;
      html += `<div style="flex:1;background:#f0f0f0;border-radius:3px;height:6px;overflow:hidden"><div style="width:${Math.min(barW,100)}%;height:100%;background:${achColor};border-radius:3px"></div></div>`;
      html += `<span style="font-size:11px;font-weight:700;color:${achColor};min-width:40px">${ach}%</span>`;
      html += `</div>`;
    } else {
      html += '<span style="color:#aaa;font-size:11px">—</span>';
    }
    html += '</td>';

    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;color:${sp.total_profit>=0?'#2d6a4f':'#e76f51'}">${sp.total_profit.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${sp.total_gross_wt.toFixed(3)}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">${sp.total_bills}</td>`;
    html += `<td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:700;color:#4361ee">${sp.incentive.total_incentive.toLocaleString(undefined,{minimumFractionDigits:2})}</td>`;
    html += '</tr>';

    // Expandable incentive breakdown row (hidden by default)
    html += `<tr id="sp-detail-${i}" style="display:none"><td colspan="9" style="padding:0 12px 14px;background:#fbfcff;border-bottom:1px solid #e0e0e0">${renderSpBreakdown(sp)}</td></tr>`;
  });

  html += '</tbody></table></div>';

  // Incentive breakdown note
  html += '<div style="margin-top:8px;font-size:11px;color:#888">';
  html += '<i class="fa fa-info-circle" style="margin-right:4px"></i> <b>Click any salesperson row</b> to see their full incentive breakdown — Gold, Other (Diamond+Precious+Uncut), Bills, Pieces, the slab applied, and the 75/20/5 split. Ranking is by GP-target achievement %.';
  html += '</div>';

  content.innerHTML = html;
}

// Build the per-salesperson incentive breakdown (Gold / Other / Bills / Pieces /
// slab / 75-20-5) shown when a performance row is expanded.
function renderSpBreakdown(sp) {
  const inc = sp.incentive || {};
  const slab = inc.slab_applied || {};
  const aed = v => 'AED ' + (Number(v || 0)).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const otherInc = (inc.diamond_incentive || 0) + (inc.precious_incentive || 0) + (inc.uncut_incentive || 0);
  const slabMax = slab.max_achievement == null ? '∞' : slab.max_achievement + '%';
  const slabLabel = (slab.min_achievement != null) ? (slab.min_achievement + '% – ' + slabMax) : '—';
  const goldRate = slab.gold_per_gm != null ? slab.gold_per_gm : (slab.gold_fills_per_gm || 0);
  const card = (label, val, sub) =>
    `<div style="background:#fff;border:1px solid #e7e9f5;border-left:3px solid #4361ee;border-radius:6px;padding:8px 10px;min-width:150px;flex:1">`
    + `<div style="font-size:10px;color:#888;font-weight:700">${label}</div>`
    + `<div style="font-size:14px;font-weight:800;color:#1a1a2e">${val}</div>`
    + (sub ? `<div style="font-size:10px;color:#aaa;margin-top:2px">${sub}</div>` : '') + `</div>`;

  let h = '<div style="padding-top:10px">';
  h += `<div style="font-size:11px;font-weight:700;color:#4361ee;margin-bottom:6px">INCENTIVE BREAKDOWN — ${sp.sales_person} · GP achievement ${sp.gp_achievement_pct || 0}%</div>`;
  h += `<div style="font-size:12px;color:#555;margin-bottom:10px">Slab applied: <b>${slabLabel}</b> → Gold AED ${goldRate}/gm · Other ${slab.diamond_pct != null ? slab.diamond_pct : '–'}% of making · Bills AED ${slab.bills_per_bill || 0}/bill</div>`;
  h += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">';
  h += card('Gold incentive', aed(inc.gold_incentive), `GP part ${aed(inc.gold_incentive_gp_part)} + Weight ${aed(inc.gold_incentive_weight_part)}`);
  h += card('Other incentive', aed(otherInc), `Diamond ${aed(inc.diamond_incentive)} · Precious ${aed(inc.precious_incentive)} · Uncut ${aed(inc.uncut_incentive)}`);
  h += card('Bills incentive', aed(inc.bills_incentive), `${sp.total_bills} bills`);
  h += card('Pieces incentive', aed(inc.pieces_incentive), `${sp.total_pieces || 0} pcs`);
  h += '</div>';
  h += '<div style="display:flex;flex-wrap:wrap;gap:8px">';
  h += card('GROSS incentive (100%)', aed(inc.gross_incentive));
  h += card('Direct take-home (75%)', aed(inc.direct_to_staff));
  h += card('Store pool (20%)', aed(inc.store_pool_contribution));
  h += card('HO pool (5%)', aed(inc.ho_pool_contribution));
  h += '</div></div>';
  return h;
}

function toggleSpDetail(i) {
  const row = document.getElementById('sp-detail-' + i);
  const caret = document.getElementById('sp-caret-' + i);
  if (!row) return;
  const show = row.style.display === 'none';
  row.style.display = show ? 'table-row' : 'none';
  if (caret) caret.style.transform = show ? 'rotate(180deg)' : 'rotate(0deg)';
}

// Toggle branch drill-down expand/collapse
function toggleBranchDrill(idx) {
  const content = document.getElementById('drill-content-' + idx);
  const icon = document.getElementById('drill-icon-' + idx);
  if (!content) return;
  if (content.style.display === 'none') {
    content.style.display = 'block';
    if (icon) icon.style.transform = 'rotate(180deg)';
  } else {
    content.style.display = 'none';
    if (icon) icon.style.transform = 'rotate(0deg)';
  }
}


async function renderTargetManagement(month, year) {
  const container = document.getElementById('dash-targets');
  if (!container) return;

  // Fetch existing targets
  let branchTargets = [], empTargets = [];
  try {
    const [btRes, etRes] = await Promise.all([
      fetch(API + `/sales-dashboard/targets/branch?month=${month}&year=${year}`),
      fetch(API + `/sales-dashboard/targets/employee?month=${month}&year=${year}`)
    ]);
    if (btRes.ok) branchTargets = (await btRes.json()).targets || [];
    if (etRes.ok) empTargets = (await etRes.json()).targets || [];
  } catch(e) {}

  const monthNames = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  let html = `<h4 style="margin:0 0 12px;font-size:15px;font-weight:700;color:#1a1a2e"><i class="fa fa-bullseye" style="color:#e76f51;margin-right:6px"></i>Target Management — ${monthNames[month]} ${year}</h4>`;

  // Branch targets
  html += '<div style="margin-bottom:16px">';
  html += '<h5 style="margin:0 0 8px;font-size:13px;font-weight:600;color:#555">Branch Targets</h5>';
  html += '<div id="branch-target-rows">';

  // Get all known branches from performance data or from saved targets
  const allBranches = new Set();
  if (_dashPerf) _dashPerf.salespeople.forEach(sp => allBranches.add(sp.branch));
  branchTargets.forEach(bt => allBranches.add(bt.branch));

  Array.from(allBranches).sort().forEach(br => {
    const existing = branchTargets.find(t => t.branch === br);
    const val = existing ? existing.target_amount : '';
    html += `<div style="display:flex;gap:8px;align-items:center;margin-bottom:6px">`;
    html += `<span style="font-size:12px;font-weight:600;min-width:120px">${br}</span>`;
    html += `<input type="number" class="branch-target-input" data-branch="${br}" value="${val}" placeholder="Target AED" style="padding:6px 10px;border:1px solid #ccc;border-radius:6px;font-size:12px;width:150px">`;
    html += `</div>`;
  });

  html += '</div>';
  html += `<button onclick="saveBranchTargets(${month},${year})" data-testid="save-branch-targets-btn" style="margin-top:6px;padding:6px 16px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600"><i class="fa fa-save" style="margin-right:4px"></i>Save Branch Targets</button>`;
  html += '</div>';

  // Employee targets
  html += '<div style="margin-bottom:16px">';
  html += '<h5 style="margin:0 0 8px;font-size:13px;font-weight:600;color:#555">Employee Targets</h5>';
  html += '<div id="emp-target-rows">';

  // Get all salespeople from performance data
  const allSP = [];
  if (_dashPerf) {
    _dashPerf.salespeople.forEach(sp => {
      const existing = empTargets.find(t => t.employee_name === sp.sales_person);
      allSP.push({name: sp.sales_person, branch: sp.branch, target: existing ? existing.target_amount : ''});
    });
  }

  allSP.forEach(sp => {
    html += `<div style="display:flex;gap:8px;align-items:center;margin-bottom:4px">`;
    html += `<span style="font-size:12px;font-weight:600;min-width:160px">${sp.name}</span>`;
    html += `<span style="font-size:11px;color:#888;min-width:90px">${sp.branch}</span>`;
    html += `<input type="number" class="emp-target-input" data-name="${sp.name}" data-branch="${sp.branch}" value="${sp.target}" placeholder="Target AED" style="padding:5px 8px;border:1px solid #ccc;border-radius:6px;font-size:12px;width:140px">`;
    html += `</div>`;
  });

  html += '</div>';
  html += `<button onclick="saveEmployeeTargets(${month},${year})" data-testid="save-emp-targets-btn" style="margin-top:6px;padding:6px 16px;background:#4361ee;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600"><i class="fa fa-save" style="margin-right:4px"></i>Save Employee Targets</button>`;
  html += '</div>';

  container.innerHTML = html;
}


async function saveBranchTargets(month, year) {
  const inputs = document.querySelectorAll('.branch-target-input');
  const data = [];
  inputs.forEach(inp => {
    const val = parseFloat(inp.value);
    if (!isNaN(val) && val > 0) {
      data.push({branch: inp.dataset.branch, month, year, target_amount: val});
    }
  });

  if (data.length === 0) { alert('No targets to save'); return; }

  try {
    const res = await fetch(API + '/sales-dashboard/targets/branch/bulk?created_by=SUPERADMIN', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('Save failed');
    alert(`Saved ${data.length} branch targets`);
    loadDashboard();
  } catch(e) { alert('Error: ' + e.message); }
}


async function saveEmployeeTargets(month, year) {
  const inputs = document.querySelectorAll('.emp-target-input');
  const data = [];
  inputs.forEach(inp => {
    const val = parseFloat(inp.value);
    if (!isNaN(val) && val > 0) {
      data.push({employee_name: inp.dataset.name, branch: inp.dataset.branch, month, year, target_amount: val});
    }
  });

  if (data.length === 0) { alert('No targets to save'); return; }

  try {
    const res = await fetch(API + '/sales-dashboard/targets/employee/bulk?assigned_by=SUPERADMIN', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('Save failed');
    alert(`Saved ${data.length} employee targets`);
    loadDashboard();
  } catch(e) { alert('Error: ' + e.message); }
}


function openVisibilitySettings() {
  const modal = document.getElementById('visibility-modal');
  if (!modal) return;

  const roles = _dashVisibility || {};
  const roleList = ['employee','manager','director','coo','hr','md','chairman','superadmin'];
  const permKeys = ['own_sales','own_target','own_incentive','own_ranking','team_sales','branch_sales','all_branches'];
  const permLabels = {
    'own_sales': 'Own Sales', 'own_target': 'Own Target', 'own_incentive': 'Own Incentive',
    'own_ranking': 'Own Ranking', 'team_sales': 'Team Sales', 'branch_sales': 'Branch Sales', 'all_branches': 'All Branches'
  };

  let html = '<div style="background:#fff;border-radius:12px;padding:24px;max-width:700px;width:90%;max-height:80vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.3)">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<h3 style="margin:0;font-size:16px;font-weight:700;color:#1a1a2e">Sales Dashboard Visibility Settings</h3>';
  html += '<button onclick="document.getElementById(\'visibility-modal\').style.display=\'none\'" style="background:none;border:none;font-size:20px;cursor:pointer;color:#888">&times;</button>';
  html += '</div>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:14px">Configure which sales data each role can see in their dashboard.</p>';

  html += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
  html += '<thead><tr style="background:#f0f2f5"><th style="padding:8px;text-align:left">Role</th>';
  permKeys.forEach(k => {
    html += `<th style="padding:8px;text-align:center;font-size:11px">${permLabels[k]}</th>`;
  });
  html += '</tr></thead><tbody>';

  roleList.forEach(role => {
    const perms = roles[role] || {};
    html += `<tr><td style="padding:6px 8px;border-bottom:1px solid #eee;font-weight:600;text-transform:capitalize">${role}</td>`;
    permKeys.forEach(k => {
      const checked = perms[k] !== false;
      html += `<td style="padding:6px;border-bottom:1px solid #eee;text-align:center">`;
      html += `<input type="checkbox" class="vis-check" data-role="${role}" data-perm="${k}" ${checked?'checked':''} style="cursor:pointer">`;
      html += '</td>';
    });
    html += '</tr>';
  });
  html += '</tbody></table>';

  html += '<div style="margin-top:16px;text-align:right">';
  html += '<button onclick="document.getElementById(\'visibility-modal\').style.display=\'none\'" style="padding:8px 16px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px;margin-right:8px">Cancel</button>';
  html += '<button onclick="saveVisibilitySettings()" data-testid="save-visibility-btn" style="padding:8px 16px;background:#1a1a2e;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save Settings</button>';
  html += '</div></div>';

  modal.innerHTML = html;
  modal.style.display = 'flex';
}


async function saveVisibilitySettings() {
  const checks = document.querySelectorAll('.vis-check');
  const roles = {};
  checks.forEach(ch => {
    const role = ch.dataset.role;
    const perm = ch.dataset.perm;
    if (!roles[role]) roles[role] = {};
    roles[role][perm] = ch.checked;
  });

  try {
    const res = await fetch(API + '/sales-dashboard/visibility', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(roles)
    });
    if (!res.ok) throw new Error('Save failed');
    _dashVisibility = roles;
    document.getElementById('visibility-modal').style.display = 'none';
    alert('Visibility settings saved');
  } catch(e) { alert('Error: ' + e.message); }
}



// =============================================================
// Last-Upload status card on Sales Dashboard
// =============================================================
async function loadLastUploadCard() {
  const el = document.getElementById('dash-last-upload');
  if (!el) return;
  try {
    const res = await fetch(API + '/excel-upload/last-upload');
    if (!res.ok) { el.innerHTML = ''; return; }
    const data = await res.json();
    el.innerHTML = renderLastUploadCard(data);
  } catch(e) { el.innerHTML = ''; }
}

function renderLastUploadCard(data) {
  const o = data.overall;
  // Empty state — never uploaded.
  if (!o) {
    return '<div style="padding:12px 16px;background:#FEE2E2;border:1px solid #FECACA;border-radius:8px;display:flex;align-items:center;gap:10px">' +
      '<i class="fa fa-exclamation-triangle" style="color:#B91C1C;font-size:18px"></i>' +
      '<div><div style="font-size:13px;font-weight:700;color:#7F1D1D">No Sales Excel uploaded yet</div>' +
      '<div style="font-size:11px;color:#991B1B">Open Sales Analysis to upload the daily Gold + Diamond files.</div></div></div>';
  }

  // Freshness tier — derived from `uploaded_ago` text:
  //   green : "Xs / X min / Xh" ago      → fresh (< 24h)
  //   amber : "1d ago"                     → 24-48h
  //   red   : "Nd ago" with N ≥ 2          → stale
  const ago = (o.uploaded_ago || '').toLowerCase();
  let tier = 'green';
  if (ago.endsWith('d ago')) {
    const days = parseInt(ago) || 0;
    tier = days >= 2 ? 'red' : 'amber';
  }
  const tierStyle = {
    green: {bg:'#D1FAE5', border:'#A7F3D0', fg:'#065F46', icon:'#16A34A'},
    amber: {bg:'#FEF3C7', border:'#FDE68A', fg:'#92400E', icon:'#F59E0B'},
    red:   {bg:'#FEE2E2', border:'#FECACA', fg:'#991B1B', icon:'#DC2626'},
  }[tier];
  const tierIcon = tier === 'green' ? 'fa-check-circle' : (tier === 'amber' ? 'fa-clock-o' : 'fa-exclamation-triangle');
  const tierLabel = tier === 'green' ? 'Fresh' : (tier === 'amber' ? 'Yesterday' : 'Stale — please re-upload');

  // Per-file-type pills so leadership can see Gold vs Diamond status at
  // a glance (one file can lag the other).
  const pill = (label, doc) => {
    if (!doc) {
      return '<span style="padding:3px 9px;border-radius:999px;background:#F3F4F6;color:#6B7280;font-size:10px;font-weight:600">'+label+' — never</span>';
    }
    const a = (doc.uploaded_ago || '').toLowerCase();
    const isStale = a.endsWith('d ago') && (parseInt(a) || 0) >= 2;
    const bg = isStale ? '#FEE2E2' : '#D1FAE5';
    const fg = isStale ? '#991B1B' : '#065F46';
    return '<span style="padding:3px 9px;border-radius:999px;background:'+bg+';color:'+fg+';font-size:10px;font-weight:700">'+label+' · '+(doc.uploaded_ago || '?')+'</span>';
  };

  let html = '<div style="padding:12px 16px;background:'+tierStyle.bg+';border:1px solid '+tierStyle.border+';border-radius:8px;display:flex;align-items:center;gap:12px;flex-wrap:wrap" data-testid="last-upload-card">';
  html += '<i class="fa '+tierIcon+'" style="color:'+tierStyle.icon+';font-size:20px"></i>';
  html += '<div style="flex:1;min-width:200px">';
  html += '<div style="font-size:13px;font-weight:700;color:'+tierStyle.fg+'">Last Sales Excel · '+(o.uploaded_ago||'?')+' <span style="font-weight:500;color:'+tierStyle.fg+';opacity:0.8">— '+tierLabel+'</span></div>';
  html += '<div style="font-size:11px;color:'+tierStyle.fg+';opacity:0.85;margin-top:2px">';
  html += 'by <b>'+(o.uploaded_by_display || o.created_by || 'Unknown')+'</b> · '+(o.file_name || '').replace(/</g,'&lt;')+' · '+((o.new_rows_inserted || o.total_rows || 0).toLocaleString())+' rows';
  if (o.date_range && o.date_range.from && o.date_range.to) {
    // v213.20 (19/05/2026): DD/MM/YYYY everywhere — DEV_CONVENTIONS.md rule #1.
    const _f = (window.fmtDate || ((s) => { if (!s) return ''; const p = String(s).split('-'); return p.length===3 ? `${p[2].slice(0,2)}/${p[1]}/${p[0]}` : s; }));
    html += ' · data: '+_f(o.date_range.from)+' → '+_f(o.date_range.to);
  }
  html += '</div></div>';
  html += '<div style="display:flex;gap:6px;flex-wrap:wrap">';
  html += pill('Gold', data.gold);
  html += pill('Diamond', data.diamond);
  html += '</div>';
  // pt.41 — pairing-gap warning (Gold/Diamond uploaded as a daily pair).
  if (data.pairing && data.pairing.gap) {
    html += '<div style="flex-basis:100%;width:100%;margin-top:4px;padding:7px 11px;background:#FEF3C7;border:1px solid #FCD34D;border-radius:6px;color:#92400E;font-size:11px;font-weight:600" data-testid="pairing-gap-warning">'
      + '<i class="fa fa-exclamation-triangle"></i> ' + ((data.pairing.message || 'Gold/Diamond upload pair is incomplete.').replace(/</g,'&lt;'))
      + '</div>';
  }
  html += '</div>';
  return html;
}

// v213.0 (18/05/2026): "View on Mobile" QR helpers — directors can hand
// the phone to a salesperson on the spot to scan and open the dashboard.
// Pattern is common in UAE jewellery showrooms where managers walk
// between counters with tablets but staff have phones.
window.toggleMobileQr = function() {
  const ov = document.getElementById('mobile-qr-overlay');
  if (!ov) return;
  const opening = ov.style.display !== 'flex';
  if (opening) {
    // Resolve the mobile URL. Priority order:
    //   1. window.NISHKA_MOBILE_URL — set in portal.html if the deployment
    //      uses a non-default frontend host.
    //   2. Production Render default.
    //   3. window.location.origin — when running locally, scan opens the
    //      same host we're already on (handy for dev demos).
    const mobileUrl = (typeof window.NISHKA_MOBILE_URL === 'string' && window.NISHKA_MOBILE_URL)
      ? window.NISHKA_MOBILE_URL
      : 'https://nishka-frontend.onrender.com';
    const slot = document.getElementById('mobile-qr-image-slot');
    const urlBox = document.getElementById('mobile-qr-url');
    // Use api.qrserver.com — free public QR PNG endpoint, no key needed,
    // widely-used in production for 8+ years. If it ever goes down the
    // image just won't load — the URL text below remains scannable from
    // a QR-typing app on the phone.
    const qrSrc = 'https://api.qrserver.com/v1/create-qr-code/?size=240x240&margin=8&data=' + encodeURIComponent(mobileUrl);
    if (slot) slot.innerHTML = `<img src="${qrSrc}" alt="Mobile app QR" style="width:240px;height:240px;border-radius:6px" data-testid="mobile-qr-img"/>`;
    if (urlBox) urlBox.textContent = mobileUrl;
    ov.style.display = 'flex';
  } else {
    ov.style.display = 'none';
  }
};

window.copyMobileUrl = function() {
  const t = document.getElementById('mobile-qr-url');
  if (!t) return;
  const text = t.textContent || '';
  navigator.clipboard.writeText(text).then(() => {
    const orig = t.style.background;
    t.style.background = '#DCFCE7';
    setTimeout(() => { t.style.background = orig; }, 800);
  }).catch(() => {});
};

