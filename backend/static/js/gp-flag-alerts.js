// pt.359 — Profit-warning (capped bill) alert settings card.
// Mounted on Sales Analysis (next to Profit warnings) and on Alert Configuration.
// Backend: GET/PUT /api/gp-flags/alerts/settings · POST /api/gp-flags/alerts/run?dry_run=true · GET /api/gp-flags/alerts/log
var _gpaState = null;

function _gpaEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
function _gpaAed(n) { return (typeof aed === 'function') ? aed(n) : 'AED ' + Number(n || 0).toFixed(2); }
function _gpaWhen(iso) { return iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''; }

async function renderGpFlagAlertsCard(containerId) {
  var el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = '<div class="card" style="margin-top:20px;font-size:12px;color:#888">Loading profit-warning alert settings…</div>';
  try {
    var res = await fetch(API + '/gp-flags/alerts/settings');
    if (res.status === 403) { el.innerHTML = ''; return; }   // not a GP manager / HR — card hidden
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    _gpaState = d;
    el.innerHTML = _gpaHtml(d);
    _gpaLoadPeople();
  } catch (e) {
    el.innerHTML = '<div class="card" style="margin-top:20px;color:#C62828;font-size:12px">Profit-warning alerts: ' + _gpaEsc(e.message) + '</div>';
  }
}

function _gpaHtml(d) {
  var s = d.settings || {};
  var prev = d.open_previous_month || {}, cur = d.open_current_month || {};
  var hours = ''; for (var h = 6; h <= 20; h++) hours += '<option value="' + h + '"' + (Number(s.hour_uae) === h ? ' selected' : '') + '>' + String(h).padStart(2, '0') + ':00</option>';
  var days = ''; for (var dd = 1; dd <= 28; dd++) days += '<option value="' + dd + '"' + (Number(s.reminder_day) === dd ? ' selected' : '') + '>' + dd + '</option>';
  var recips = (d.recipients || []).map(function (p) {
    var br = p.branches === 'all' ? 'all stores' : (p.branches || []).join(', ');
    var ch = (p.has_mobile ? '📱' : '') + (p.has_email ? '✉' : '');
    return '<span data-testid="gpa-recipient-' + _gpaEsc(p.employee_id) + '" style="display:inline-block;background:#F3F4F6;border:1px solid #E5E7EB;border-radius:999px;padding:3px 10px;font-size:11px;margin:2px"><b>' + _gpaEsc(p.name) + '</b> <span style="color:#6B7280">(' + _gpaEsc(p.role) + ' · ' + _gpaEsc(br) + ') ' + ch + '</span></span>';
  }).join('');
  var last = d.last_alert;
  var lastTxt = last ? _gpaEsc(last.label || last.kind) + ' — ' + _gpaWhen(last.at) + ' · ' + (last.bills || 0) + ' bill(s) · ' + ((last.recipients || []).length) + ' recipient(s)' : 'No alert sent yet';
  var openLine = function (o, tag) {
    if (!o || !o.count) return '<span style="color:#065F46">✓ ' + _gpaEsc(tag) + ': nothing capped</span>';
    var br = Object.keys(o.by_branch || {}).map(function (b) { return b + ' ' + o.by_branch[b].count; }).join(', ');
    return '<span style="color:#92400E">⚠ ' + _gpaEsc(tag) + ' (' + _gpaEsc(o.label) + '): <b>' + o.count + '</b> capped · ' + _gpaAed(o.excluded_gp) + ' not counted · ' + _gpaEsc(br) + '</span>';
  };
  var h = '<div class="card" data-testid="gpa-card" style="margin-top:20px;padding:18px;border:1px solid #FDE68A;background:#FFFDF7">';
  h += '<div style="display:flex;align-items:flex-start;gap:12px;flex-wrap:wrap">';
  h += '<div style="flex:1;min-width:260px"><div style="font-size:15px;font-weight:800;color:#1a1a2e"><i class="fa fa-bell" style="color:#B45309"></i> Profit-warning alerts</div>';
  h += '<div style="font-size:11.5px;color:#666;margin-top:4px;line-height:1.5">Bills above the <b>' + _gpaEsc(d.cap_pct) + '%</b> GP cap are not counted in GP or incentives until reviewed. The store\'s director(s) + HR are told <b>right after an upload</b> that leaves capped bills, and <b>reminded daily before payout</b> (from the reminder day, while last month still has open ones). Each alert carries one-tap <b>Count full profit</b> links.</div></div>';
  h += '<div style="font-size:11px;line-height:1.7;min-width:260px" data-testid="gpa-open">' + openLine(prev, 'Last month') + '<br>' + openLine(cur, 'This month') + '</div>';
  h += '</div>';
  h += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:14px;font-size:12px">';
  h += '<label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="gpa-enabled" data-testid="gpa-enabled"' + (s.enabled !== false ? ' checked' : '') + '> Alerts enabled</label>';
  h += '<label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="gpa-upload" data-testid="gpa-upload"' + (s.upload_alert !== false ? ' checked' : '') + '> Alert right after an upload</label>';
  h += '<label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="gpa-hr" data-testid="gpa-hr"' + (s.notify_hr !== false ? ' checked' : '') + '> Copy HR</label>';
  h += '<label style="display:flex;flex-direction:column;gap:3px;font-weight:600;color:#374151">Pre-payout reminder from day<select id="gpa-day" data-testid="gpa-day" style="padding:6px;border:1px solid #D1D5DB;border-radius:6px">' + days + '</select></label>';
  h += '<label style="display:flex;flex-direction:column;gap:3px;font-weight:600;color:#374151">Time (UAE)<select id="gpa-hour" data-testid="gpa-hour" style="padding:6px;border:1px solid #D1D5DB;border-radius:6px">' + hours + '</select></label>';
  h += '</div>';
  h += '<div style="margin-top:12px;font-size:12px"><div style="font-weight:600;color:#374151;margin-bottom:4px">Extra recipients (any role, all stores)</div>';
  h += '<div id="gpa-extra-chips" data-testid="gpa-extra-chips" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px"></div>';
  h += '<select id="gpa-extra-add" data-testid="gpa-extra-add" onchange="_gpaAddExtra(this.value)" style="padding:6px;border:1px solid #D1D5DB;border-radius:6px;min-width:260px;font-size:12px"><option value="">Loading people…</option></select></div>';
  h += '<div style="margin-top:12px;font-size:12px"><div style="font-weight:600;color:#374151;margin-bottom:4px">Who gets it today</div><div data-testid="gpa-recipients">' + (recips || '<span style="color:#888">No recipients — add directors in Branch Management or extra recipients above.</span>') + '</div></div>';
  h += '<div style="margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">';
  h += '<button class="btn btn-primary btn-sm" data-testid="gpa-save" onclick="gpaSave()">Save</button>';
  h += '<button class="btn btn-outline btn-sm" data-testid="gpa-test" onclick="gpaTest()">Send test (dry run)</button>';
  h += '<button class="btn btn-outline btn-sm" data-testid="gpa-log" onclick="gpaLog()">Recent alerts</button>';
  h += '<span id="gpa-status" data-testid="gpa-status" style="font-size:11px;color:#666"></span></div>';
  h += '<div style="margin-top:8px;font-size:11px;color:#6B7280" data-testid="gpa-last">Last alert: ' + lastTxt + '</div>';
  h += '<div id="gpa-out" style="margin-top:10px"></div>';
  h += '</div>';
  return h;
}

var _gpaPeople = [];
async function _gpaLoadPeople() {
  try {
    var res = await fetch(API + '/users');
    var list = await res.json();
    _gpaPeople = (Array.isArray(list) ? list : (list.users || [])).filter(function (u) { return u.is_active !== false && u.employee_id; })
      .sort(function (a, b) { return String(a.name || '').localeCompare(String(b.name || '')); });
  } catch (e) { _gpaPeople = []; }
  _gpaRenderExtra();
}

function _gpaRenderExtra() {
  var ids = ((_gpaState && _gpaState.settings && _gpaState.settings.extra_ids) || []).map(String);
  var chips = document.getElementById('gpa-extra-chips'); var sel = document.getElementById('gpa-extra-add');
  if (!chips || !sel) return;
  var byId = {}; _gpaPeople.forEach(function (u) { byId[String(u.employee_id)] = u; });
  chips.innerHTML = ids.length ? ids.map(function (id) {
    var u = byId[id] || {};
    return '<span data-testid="gpa-extra-' + _gpaEsc(id) + '" style="display:inline-flex;align-items:center;gap:6px;background:#EFF6FF;border:1px solid #BFDBFE;border-radius:999px;padding:3px 10px;font-size:11px">' + _gpaEsc(u.name || id) + ' <span style="color:#6B7280">(' + _gpaEsc(id) + ')</span><a href="#" onclick="_gpaRemoveExtra(\'' + _gpaEsc(id) + '\');return false;" style="color:#B91C1C;font-weight:700;text-decoration:none">×</a></span>';
  }).join('') : '<span style="color:#888;font-size:11px">None</span>';
  sel.innerHTML = '<option value="">+ Add a person…</option>' + _gpaPeople.filter(function (u) { return ids.indexOf(String(u.employee_id)) < 0; })
    .map(function (u) { return '<option value="' + _gpaEsc(u.employee_id) + '">' + _gpaEsc(u.name) + ' (' + _gpaEsc(u.employee_id) + (u.role ? ' · ' + u.role : '') + ')</option>'; }).join('');
}
function _gpaAddExtra(id) { if (!id || !_gpaState) return; var ids = (_gpaState.settings.extra_ids || []).map(String); if (ids.indexOf(String(id)) < 0) ids.push(String(id)); _gpaState.settings.extra_ids = ids; _gpaRenderExtra(); }
function _gpaRemoveExtra(id) { if (!_gpaState) return; _gpaState.settings.extra_ids = (_gpaState.settings.extra_ids || []).map(String).filter(function (x) { return x !== String(id); }); _gpaRenderExtra(); }

async function gpaSave() {
  var st = document.getElementById('gpa-status'); st.style.color = '#666'; st.textContent = 'Saving…';
  try {
    var body = {
      enabled: document.getElementById('gpa-enabled').checked, upload_alert: document.getElementById('gpa-upload').checked, notify_hr: document.getElementById('gpa-hr').checked,
      reminder_day: Number(document.getElementById('gpa-day').value), hour_uae: Number(document.getElementById('gpa-hour').value),
      extra_ids: (_gpaState && _gpaState.settings.extra_ids) || [],
    };
    var res = await fetch(API + '/gp-flags/alerts/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    st.style.color = '#065F46'; st.textContent = '✓ Saved';
    var card = document.getElementById('gpa-card'); if (card && card.parentElement) renderGpFlagAlertsCard(card.parentElement.id);
  } catch (e) { st.style.color = '#C62828'; st.textContent = 'Error: ' + e.message; }
}

async function gpaTest() {
  var out = document.getElementById('gpa-out'); var st = document.getElementById('gpa-status');
  st.style.color = '#666'; st.textContent = 'Running dry run…'; out.innerHTML = '';
  try {
    var res = await fetch(API + '/gp-flags/alerts/run?dry_run=true', { method: 'POST' });
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    st.textContent = '';
    if (d.skipped) { out.innerHTML = '<div data-testid="gpa-test-result" style="font-size:12px;color:#065F46;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:8px;padding:10px">✓ Nothing to send — ' + _gpaEsc(d.reason) + '</div>'; return; }
    var rows = (d.would_notify || []).map(function (p) {
      return '<tr data-testid="gpa-test-row-' + _gpaEsc(p.employee_id) + '"><td style="padding:5px 8px;border:1px solid #E5E7EB"><b>' + _gpaEsc(p.name) + '</b><div style="font-size:10px;color:#6B7280">' + _gpaEsc(p.role) + ' · ' + _gpaEsc(p.branches === 'all' ? 'all stores' : (p.branches || []).join(', ')) + '</div></td>'
        + '<td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:center">' + p.bills + '</td><td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:center">' + (p.has_mobile ? '📱' : '—') + ' ' + (p.has_email ? '✉' : '—') + '</td>'
        + '<td style="padding:5px 8px;border:1px solid #E5E7EB;font-size:11px;color:#374151">' + _gpaEsc(p.message) + '</td></tr>';
    }).join('');
    out.innerHTML = '<div data-testid="gpa-test-result" style="font-size:12px"><div style="font-weight:700;color:#92400E;margin-bottom:6px">Dry run — ' + _gpaEsc(d.label) + ': ' + d.bills + ' capped bill(s) → ' + (d.would_notify || []).length + ' recipient(s). Nothing was sent.</div>'
      + '<table style="width:100%;border-collapse:collapse;background:#fff"><tr style="background:#FEF3C7"><th style="padding:5px 8px;border:1px solid #E5E7EB;text-align:left">Recipient</th><th style="padding:5px 8px;border:1px solid #E5E7EB">Bills</th><th style="padding:5px 8px;border:1px solid #E5E7EB">Channels</th><th style="padding:5px 8px;border:1px solid #E5E7EB;text-align:left">WhatsApp text</th></tr>' + rows + '</table></div>';
  } catch (e) { st.style.color = '#C62828'; st.textContent = 'Error: ' + e.message; }
}

function _gpaTick(r) {
  var t = r.tick || 'sent';
  var when = r.tick_at ? ' · ' + _gpaWhen(r.tick_at) : '';
  var m = {
    read: ['✓✓', '#2563EB', 'Read' + when], delivered: ['✓✓', '#6B7280', 'Delivered' + when], sent: ['✓', '#6B7280', 'Sent — no receipt yet'],
    awaiting: ['⏳', '#B45309', 'Sent, but no delivery receipt after 2 h — check the number'], failed: ['✗', '#DC2626', 'Send failed' + (r.tick_error ? ' · ' + r.tick_error : '')],
    undelivered: ['✗', '#DC2626', 'Not delivered' + (r.tick_error ? ' · ' + r.tick_error : '')], rejected: ['✗', '#DC2626', 'Rejected by WhatsApp' + (r.tick_error ? ' · ' + r.tick_error : '')],
    suppressed: ['◌', '#9CA3AF', 'Not sent (preview safety mode)'], 'no mobile': ['—', '#9CA3AF', 'No WhatsApp number on file'],
  }[t] || ['✓', '#6B7280', t];
  return '<span data-testid="gpa-tick-' + _gpaEsc(r.employee_id) + '" data-tick="' + _gpaEsc(t) + '" title="' + _gpaEsc(m[2]) + '" style="color:' + m[1] + ';font-weight:800;margin-left:3px;cursor:help">' + m[0] + '</span>';
}

function _gpaWebhookHtml(conn) {
  var h = '<div data-testid="gpa-webhook" style="margin:0 0 10px;padding:8px 10px;border:1px dashed #FCD34D;background:#FFFBEB;border-radius:8px;font-size:11px;color:#78350F;line-height:1.5">';
  h += '<b>Turn on ✓✓ ticks:</b> paste the status-webhook URL into ConnectPanels → Configure → Deployment → WhatsApp → <b>Status Webhook</b>. ';
  if (conn.webhook_url) {
    h += '<div style="display:flex;gap:6px;align-items:center;margin-top:6px;flex-wrap:wrap"><input id="gpa-webhook-url" data-testid="gpa-webhook-url" readonly value="' + _gpaEsc(conn.webhook_url) + '" onclick="this.select()" style="flex:1;min-width:280px;font-family:monospace;font-size:11px;padding:5px 8px;border:1px solid #FCD34D;border-radius:6px;background:#fff;color:#111;text-transform:none">'
      + '<button type="button" class="btn btn-sm" data-testid="gpa-webhook-copy" onclick="_gpaCopyWebhook()" style="padding:5px 10px;font-size:11px;background:#B45309;color:#fff;border:none;border-radius:6px;cursor:pointer">Copy URL</button>'
      + '<span id="gpa-webhook-copied" data-testid="gpa-webhook-copied" style="font-size:11px;color:#065F46"></span></div>';
    h += '<div style="margin-top:4px;color:#92400E">Keep the <code>?token=…</code> part — it is the secret that lets ConnectPanels post to Nishka One.</div>';
  } else if (conn.webhook_url_hint) {
    h += '<div data-testid="gpa-webhook-hint" style="margin-top:4px">' + _gpaEsc(conn.webhook_url_hint) + '</div>';
  }
  if (conn.setup_steps && conn.setup_steps.length) {
    h += '<details data-testid="gpa-webhook-steps" style="margin-top:6px"><summary style="cursor:pointer;font-weight:700">Step-by-step</summary><ol style="margin:4px 0 0 18px;padding:0">' + conn.setup_steps.map(function (s) { return '<li>' + _gpaEsc(s) + '</li>'; }).join('') + '</ol></details>';
  }
  return h + '</div>';
}

async function _gpaCopyWebhook() {
  var inp = document.getElementById('gpa-webhook-url'); var st = document.getElementById('gpa-webhook-copied');
  if (!inp) return;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(inp.value);
    else throw new Error('no clipboard api');
    st.textContent = '✓ Copied';
  } catch (e) {
    inp.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
    st.textContent = ok ? '✓ Copied' : 'Press Ctrl+C to copy';
  }
  setTimeout(function () { if (st) st.textContent = ''; }, 2500);
}

async function gpaLog() {
  var out = document.getElementById('gpa-out'); out.innerHTML = '<div style="font-size:12px;color:#666">Loading…</div>';
  try {
    var res = await fetch(API + '/gp-flags/alerts/log?limit=20');
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    var items = d.items || [];
    if (!items.length) { out.innerHTML = '<div data-testid="gpa-log-list" style="font-size:12px;color:#888">No alerts sent yet.</div>'; return; }
    var conn = d.connection || {};
    var legend = '<div data-testid="gpa-log-legend" style="font-size:10.5px;color:#6B7280;margin:0 0 6px">WhatsApp ticks: <span style="color:#6B7280;font-weight:800">✓</span> sent · <span style="color:#6B7280;font-weight:800">✓✓</span> delivered · <span style="color:#2563EB;font-weight:800">✓✓</span> read · <span style="color:#B45309;font-weight:800">⏳</span> no receipt · <span style="color:#DC2626;font-weight:800">✗</span> failed'
      + (conn.connected === false ? ' — <span data-testid="gpa-log-receipts-off" style="color:#92400E">receipts not connected yet: delivered / read ticks appear once ConnectPanels posts status callbacks.</span>' : (conn.connected ? ' — <span data-testid="gpa-log-receipts-on" style="color:#065F46">receipts connected · ' + (conn.receipts_30d || 0) + ' callbacks in 30 days</span>' : '')) + '</div>'
      + (conn.connected === false ? _gpaWebhookHtml(conn) : '');
    out.innerHTML = '<div data-testid="gpa-log-list" style="font-size:12px">' + legend + '<table style="width:100%;border-collapse:collapse;background:#fff"><tr style="background:#F3F4F6"><th style="padding:5px 8px;border:1px solid #E5E7EB;text-align:left">When (UAE)</th><th style="padding:5px 8px;border:1px solid #E5E7EB;text-align:left">What</th><th style="padding:5px 8px;border:1px solid #E5E7EB">Bills</th><th style="padding:5px 8px;border:1px solid #E5E7EB;text-align:left">To (WhatsApp tick · e-mail)</th></tr>'
      + items.map(function (it) {
        var kind = { gp_flags_upload: 'Upload alert', gp_flags_prepayout: 'Pre-payout reminder', gp_flags_nudge: 'Ask Finance' }[it.kind] || it.kind;
        var to = (it.recipients || []).map(function (r) {
          var em = String(r.email || '');
          var emTxt = em === 'sent' ? '✉' : em === 'no email' || !em ? '' : em === 'suppressed' ? '◌✉' : '✉✗';
          return '<span data-testid="gpa-log-recipient-' + _gpaEsc(r.employee_id) + '" style="display:inline-block;white-space:nowrap;margin:1px 8px 1px 0">' + _gpaEsc(r.name || r.employee_id) + _gpaTick(r) + (emTxt ? ' <span title="E-mail ' + _gpaEsc(em) + '" style="color:' + (em === 'sent' ? '#6B7280' : '#DC2626') + ';font-size:10px">' + emTxt + '</span>' : '') + '</span>';
        }).join('');
        return '<tr data-testid="gpa-log-row-' + _gpaEsc(it.log_id || '') + '"><td style="padding:5px 8px;border:1px solid #E5E7EB;white-space:nowrap">' + _gpaWhen(it.at) + '</td><td style="padding:5px 8px;border:1px solid #E5E7EB"><b>' + _gpaEsc(kind) + '</b><div style="font-size:10px;color:#6B7280">' + _gpaEsc(it.label || '') + (it.by ? ' · by ' + _gpaEsc(it.by) : '') + '</div></td>'
          + '<td style="padding:5px 8px;border:1px solid #E5E7EB;text-align:center">' + (it.bills || 0) + '</td><td style="padding:5px 8px;border:1px solid #E5E7EB;font-size:11px">' + to + '</td></tr>';
      }).join('') + '</table></div>';
  } catch (e) { out.innerHTML = '<div style="font-size:12px;color:#C62828">Error: ' + _gpaEsc(e.message) + '</div>'; }
}
