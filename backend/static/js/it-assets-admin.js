// pt.310 — IT Assets in the web admin portal: register · valuation · Monday digest · settings · full management
// (add / edit / hand over / transfer / return / repair / retire / files / labels / import / export). Same /api/assets
// endpoints and caps as the app — the backend decides what each user may do.
(function () {
  const T = '#0F766E';
  const STATUS_COLORS = { in_stock: '#2563EB', pending_receipt: '#D97706', assigned: '#16A34A', in_repair: '#9333EA', retired: '#6B7280', lost: '#DC2626' };
  const S = { me: null, summary: null, rows: [], f: { q: '', type: '', status: '', branch: '', holder: '' }, tab: 'register', settings: null, digest: null, root: null, loading: false, sel: new Set() };

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const aed = (n) => 'AED ' + Number(n || 0).toLocaleString('en-AE', { maximumFractionDigits: 0 });
  const dmy = (iso) => { if (!iso) return '—'; const d = new Date(iso); return isNaN(d) ? iso : String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear(); };
  const toIso = (s) => { const m = String(s || '').trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/); return m ? m[3] + '-' + m[2].padStart(2, '0') + '-' + m[1].padStart(2, '0') : (String(s || '').trim() || null); };
  const toast = (msg, bad) => { const el = document.createElement('div'); el.setAttribute('data-testid', 'ita-toast'); el.style.cssText = 'position:fixed;top:24px;right:24px;background:' + (bad ? '#DC2626' : T) + ';color:#fff;padding:12px 18px;border-radius:8px;box-shadow:0 8px 20px rgba(0,0,0,.15);z-index:10001;font-size:13px;font-weight:600;max-width:420px'; el.textContent = msg; document.body.appendChild(el); setTimeout(() => el.remove(), 4000); };
  async function j(path, opts) { const r = await fetch(API + path, opts); const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status)); return d; }
  const post = (path, body) => j(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const put = (path, body) => j(path, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const chip = (st, label) => '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;color:#fff;background:' + (STATUS_COLORS[st] || '#64748B') + '">' + esc(label || st) + '</span>';
  const btn = (label, attrs, color) => '<button class="btn btn-sm" ' + attrs + ' style="background:' + (color || T) + ';color:#fff">' + label + '</button>';
  const gbtn = (label, attrs) => '<button class="btn btn-sm btn-outline" ' + attrs + ' style="color:' + T + ';border-color:' + T + '66">' + label + '</button>';
  const manage = () => !!(S.me && S.me.caps && S.me.caps.manage);
  const viewAll = () => !!(S.me && S.me.caps && S.me.caps.view_all);
  const typeLabel = (k) => { const t = (S.me && S.me.types || []).find((x) => x.key === k); return t ? t.label : k; };

  // ───────── data ─────────
  async function loadAll() {
    S.loading = true;
    const qs = Object.entries(S.f).filter(([, v]) => v).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
    const [me, sum, list] = await Promise.all([S.me ? Promise.resolve(S.me) : j('/assets/me'), j('/assets/summary'), j('/assets?limit=2000' + (qs ? '&' + qs : ''))]);
    S.me = me; S.summary = sum; S.rows = list.assets || []; S.loading = false;
  }

  // ───────── shell ─────────
  window.renderITAssets = async function (c) {
    S.root = c;
    c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading IT Assets…</p>';
    try { await loadAll(); } catch (e) { c.innerHTML = '<div class="card" style="color:#DC2626">' + esc(e.message) + '</div>'; return; }
    if (typeof _refreshDownloadToken === 'function') _refreshDownloadToken();
    draw();
  };

  function draw() {
    const c = S.root; if (!c) return;
    const s = S.summary || {};
    const tabs = [['register', 'Register'], ['valuation', 'Valuation'], ['digest', 'Monday digest'], ['settings', 'Settings']];
    let h = '<div data-testid="ita-root">';
    h += '<div class="page-header" style="margin-bottom:14px"><div><h2 style="color:' + T + '">IT Assets</h2><div style="font-size:12px;color:#666">Laptops, desktops, mobiles, SIMs, cameras, licences — who has what, what it is worth</div></div>';
    h += '<div class="actions">';
    if (manage()) h += btn('+ Add asset', 'data-testid="ita-add-btn" onclick="ITA.openForm()"') + gbtn('Import Excel', 'data-testid="ita-import-btn" onclick="ITA.openImport()"');
    if (viewAll()) h += gbtn('Export Excel', 'data-testid="ita-export-btn" onclick="ITA.exportXlsx()"') + gbtn('Print labels', 'data-testid="ita-labels-btn" onclick="ITA.printLabels()"');
    h += '</div></div>';
    h += '<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap">' + tabs.map(([k, l]) => '<button data-testid="ita-tab-' + k + '" onclick="ITA.tab(\'' + k + '\')" style="padding:8px 16px;border-radius:999px;border:1px solid ' + T + '55;background:' + (S.tab === k ? T : '#fff') + ';color:' + (S.tab === k ? '#fff' : T) + ';font-weight:700;font-size:12.5px;cursor:pointer">' + l + '</button>').join('') + '</div>';
    h += '<div class="stats-grid" style="grid-template-columns:repeat(6,1fr)" data-testid="ita-stats">' + [['Live assets', s.total], ['In stock', s.in_stock], ['Assigned', s.assigned], ['Awaiting receipt', s.pending_receipt], ['Purchase value', aed(s.total_cost)], ['Book value today', aed(s.total_book_value)]]
      .map(([l, v]) => '<div class="stat-box"><div class="num" style="color:' + T + ';font-size:' + (String(v).length > 8 ? '18px' : '26px') + '">' + esc(v == null ? 0 : v) + '</div><div class="label">' + l + '</div></div>').join('') + '</div>';
    if ((s.warranty_expiring || s.warranty_expired || s.renewals_due) && S.tab === 'register') h += '<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:10px 14px;margin-bottom:14px;font-size:13px;color:#92400E" data-testid="ita-warranty-banner"><b>' + (s.warranty_expiring || 0) + '</b> warranties ending within 60 days · <b>' + (s.warranty_expired || 0) + '</b> expired · <b>' + (s.renewals_due || 0) + '</b> licence renewals due — see <a href="#" onclick="ITA.tab(\'digest\');return false" style="color:' + T + ';font-weight:700">Monday digest</a></div>';
    h += '<div id="ita-tab">' + ({ register: registerHtml, valuation: valuationHtml, digest: digestHtml, settings: settingsHtml }[S.tab])() + '</div></div>';
    c.innerHTML = h;
    if (S.tab === 'digest' && !S.digest) loadDigest();
    if (S.tab === 'settings' && !S.settings) loadSettings();
  }

  // ───────── register ─────────
  function registerHtml() {
    const s = S.summary || {}; const f = S.f;
    let h = '<div class="card" style="padding:16px">';
    h += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px" data-testid="ita-type-chips">' + [{ type: '', label: 'All types', count: s.total }].concat(s.by_type || []).map((t) => '<button onclick="ITA.filter(\'type\',\'' + t.type + '\')" data-testid="ita-type-' + (t.type || 'all') + '" style="padding:6px 12px;border-radius:8px;border:1px solid ' + T + '44;background:' + (f.type === t.type ? T : '#F0FDFA') + ';color:' + (f.type === t.type ? '#fff' : T) + ';font-size:12px;font-weight:600;cursor:pointer">' + esc(t.label) + ' <b>' + (t.count || 0) + '</b></button>').join('') + '</div>';
    h += '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px">';
    h += '<input data-testid="ita-search" placeholder="Search tag, serial, IMEI, model, person…" value="' + esc(f.q) + '" oninput="ITA.search(this.value)" style="flex:1;min-width:220px;padding:9px 12px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px">';
    h += '<select data-testid="ita-status" onchange="ITA.filter(\'status\',this.value)" style="padding:9px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px"><option value="">All statuses</option>' + (S.me.statuses || []).map((x) => '<option value="' + x.key + '"' + (f.status === x.key ? ' selected' : '') + '>' + esc(x.label) + '</option>').join('') + '</select>';
    h += '<select data-testid="ita-branch" onchange="ITA.filter(\'branch\',this.value)" style="padding:9px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px"><option value="">All branches</option>' + (S.me.branches || []).map((b) => '<option' + (f.branch === b ? ' selected' : '') + '>' + esc(b) + '</option>').join('') + '</select>';
    h += '<select data-testid="ita-holder" onchange="ITA.filter(\'holder\',this.value)" style="padding:9px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px;max-width:220px"><option value="">Everyone</option>' + (s.by_person || []).map((p) => '<option value="' + esc(p.employee_id) + '"' + (f.holder === p.employee_id ? ' selected' : '') + '>' + esc(p.name) + ' (' + p.count + ')</option>').join('') + '</select>';
    if (f.q || f.type || f.status || f.branch || f.holder) h += gbtn('Clear', 'data-testid="ita-clear" onclick="ITA.clearFilters()"');
    h += '</div>';
    const selectable = manage() ? S.rows.filter((a) => a.status === 'in_stock' || a.status === 'pending_receipt') : [];
    for (const id of Array.from(S.sel)) if (!selectable.some((a) => a.asset_id === id)) S.sel.delete(id);
    const pendingN = S.rows.filter((a) => a.status === 'pending_receipt').length;
    h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px"><div style="font-size:12px;color:#666" data-testid="ita-count">' + S.rows.length + ' asset' + (S.rows.length === 1 ? '' : 's') + (S.sel.size ? ' · <b style="color:' + T + '">' + S.sel.size + ' selected</b>' : '') + '</div>';
    if (manage()) h += '<div style="display:flex;gap:8px;flex-wrap:wrap" data-testid="ita-bulk-bar">' + (S.sel.size ? btn('Hand over selected (' + S.sel.size + ')', 'data-testid="ita-bulk-handover" onclick="ITA.pickPerson(\'bulk\')"') + gbtn('Labels for selected', 'data-testid="ita-bulk-labels" onclick="ITA.labels(\'a4\', Array.from(ITA.sel()).join(\',\'))"') + gbtn('Clear selection', 'data-testid="ita-bulk-clear" onclick="ITA.clearSel()"') : (selectable.length ? '<span style="font-size:12px;color:#94A3B8">Tick in-stock rows to hand several items to one person</span>' : '')) + (pendingN ? gbtn('Send receipt reminders now', 'data-testid="ita-reminders-run" onclick="ITA.runReminders()"') : '') + '</div>';
    h += '</div>';
    h += '<div style="overflow:auto;max-height:60vh"><table data-testid="ita-table"><thead><tr>' + (manage() ? '<th style="width:28px"><input type="checkbox" data-testid="ita-sel-all" onclick="ITA.selAll(this.checked)"' + (selectable.length && S.sel.size === selectable.length ? ' checked' : '') + (selectable.length ? '' : ' disabled') + '></th>' : '') + '<th>Tag</th><th>Type</th><th>Brand / model</th><th>Serial</th><th>Branch</th><th>Holder</th><th>Status</th><th style="text-align:right">Cost</th><th style="text-align:right">Book value</th><th>Warranty</th></tr></thead><tbody>';
    if (!S.rows.length) h += '<tr><td colspan="11" style="text-align:center;color:#999;padding:28px" data-testid="ita-empty">' + (manage() ? 'No assets match. Add one or import the register from Excel.' : 'No assets to show.') + '</td></tr>';
    for (const a of S.rows) {
      const who = a.assigned_to || (a.pending_handover && a.pending_handover.to) || null;
      const w = a.warranty_status === 'expired' ? '<span style="color:#DC2626;font-weight:700">Expired ' + dmy(a.purchase && a.purchase.warranty_until) + '</span>' : a.warranty_status === 'expiring' ? '<span style="color:#D97706;font-weight:700">' + a.warranty_days_left + 'd left</span>' : a.warranty_status === 'active' ? dmy(a.purchase.warranty_until) : '—';
      const canSel = manage() && (a.status === 'in_stock' || a.status === 'pending_receipt');
      const rem = a.reminders || {};
      const pend = a.status === 'pending_receipt' && a.pending_hours != null ? '<div style="font-size:10.5px;color:' + (a.pending_hours >= 120 ? '#DC2626' : a.pending_hours >= 48 ? '#D97706' : '#64748B') + ';margin-top:2px" data-testid="ita-pending-' + esc(a.tag) + '">waiting ' + (a.pending_hours < 48 ? Math.round(a.pending_hours) + ' h' : Math.floor(a.pending_hours / 24) + ' days') + (rem.employee_count ? ' · reminded ' + rem.employee_count + '×' : '') + (rem.it_count ? ' · IT alerted' : '') + '</div>' : '';
      const dmg = a.status === 'in_repair' && a.damage_ticket ? '<div style="font-size:10.5px;color:#B45309;margin-top:2px">damage · ' + esc(a.damage_ticket.ticket_number) + '</div>' : '';
      const rsv = a.status === 'in_stock' && a.reservation && a.reservation.ticket_id ? '<div style="font-size:10.5px;color:#B45309;margin-top:2px;font-weight:700" data-testid="ita-reserved-' + esc(a.tag) + '">🔖 reserved · ' + esc(a.reservation.ticket_number || a.reservation.ticket_id) + (a.reservation.by_name ? ' · ' + esc(String(a.reservation.by_name).split(' ')[0]) : '') + ' · ' + dmy(a.reservation.at) + '</div>' : '';  // pt.339
      h += '<tr style="cursor:pointer" onclick="ITA.open(\'' + a.asset_id + '\')" data-testid="ita-row-' + esc(a.tag) + '">' + (manage() ? '<td onclick="event.stopPropagation()">' + (canSel ? '<input type="checkbox" data-testid="ita-sel-' + esc(a.tag) + '"' + (S.sel.has(a.asset_id) ? ' checked' : '') + ' onclick="ITA.toggleSel(\'' + a.asset_id + '\', this.checked)">' : '') + '</td>' : '') + '<td style="font-weight:700;color:' + T + '">' + esc(a.tag) + '</td><td>' + esc(a.type_label) + '</td><td>' + esc([a.brand, a.model].filter(Boolean).join(' ') || '—') + '</td><td style="font-family:monospace;font-size:12px">' + esc(a.serial || a.imei || a.sim_number || '—') + '</td><td>' + esc(a.branch || '—') + '</td><td>' + esc(who ? who.name : '—') + '</td><td>' + chip(a.status, a.status_label) + pend + dmg + rsv + '</td><td style="text-align:right">' + aed(a.purchase && a.purchase.cost) + '</td><td style="text-align:right">' + aed(a.book_value) + '</td><td>' + w + '</td></tr>';
    }
    h += '</tbody></table></div></div>';
    return h;
  }

  // ───────── valuation ─────────
  function valuationHtml() {
    const s = S.summary || {}; const v = s.valuation || []; const max = Math.max(1, ...v.map((x) => x.value));
    let h = '<div class="card"><h3 style="color:' + T + '">Register value at each year-end</h3><p>' + esc((s.depreciation || {}).method === 'reducing_balance' ? 'Reducing balance' : 'Straight-line') + ' depreciation per Settings · live assets only · AED</p>';
    h += '<div style="display:flex;align-items:flex-end;gap:14px;height:200px;padding:8px 4px;border-bottom:1px solid #E2E8F0" data-testid="ita-valuation-chart">' + v.map((x) => '<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;height:100%;justify-content:flex-end" data-testid="ita-val-' + x.year + '"><div style="font-size:11px;font-weight:700;color:#334155">' + aed(x.value) + '</div><div style="width:70%;max-width:70px;height:' + Math.max(2, Math.round(x.value / max * 150)) + 'px;background:' + (x.projected ? T + '66' : T) + ';border-radius:6px 6px 0 0" title="' + x.assets + ' assets"></div></div>').join('') + '</div>';
    h += '<div style="display:flex;gap:14px;padding:6px 4px">' + v.map((x) => '<div style="flex:1;text-align:center;font-size:11.5px;color:#64748B">31/12/' + x.year + (x.projected ? ' <i>(proj.)</i>' : '') + '<br><span style="color:#94A3B8">' + x.assets + ' assets</span></div>').join('') + '</div></div>';
    h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:20px"><div class="card"><h3 style="color:' + T + '">By type</h3><table data-testid="ita-by-type"><thead><tr><th>Type</th><th>Total</th><th>Stock</th><th>Assigned</th><th>Repair</th><th style="text-align:right">Cost</th><th style="text-align:right">Book</th></tr></thead><tbody>' + (s.by_type || []).map((t) => '<tr><td>' + esc(t.label) + '</td><td>' + t.count + '</td><td>' + t.in_stock + '</td><td>' + (t.assigned + t.pending_receipt) + '</td><td>' + t.in_repair + '</td><td style="text-align:right">' + aed(t.cost) + '</td><td style="text-align:right">' + aed(t.book_value) + '</td></tr>').join('') + '</tbody></table></div>';
    h += '<div class="card"><h3 style="color:' + T + '">By person</h3><div style="max-height:420px;overflow:auto"><table data-testid="ita-by-person"><thead><tr><th>Employee</th><th>Assets</th><th style="text-align:right">Cost</th><th style="text-align:right">Book</th></tr></thead><tbody>' + ((s.by_person || []).map((p) => '<tr style="cursor:pointer" onclick="ITA.filter(\'holder\',\'' + esc(p.employee_id) + '\');ITA.tab(\'register\')"><td><b>' + esc(p.name) + '</b><br><span style="font-size:11px;color:#64748B">' + esc(p.employee_id) + ' · ' + esc(p.department || '') + '</span></td><td>' + p.count + (p.pending ? ' <span style="color:#D97706;font-size:11px">(' + p.pending + ' pending)</span>' : '') + '<br><span style="font-size:11px;color:#64748B">' + esc(Object.entries(p.by_type || {}).map(([k, v]) => v + ' ' + k).join(', ')) + '</span></td><td style="text-align:right">' + aed(p.cost) + '</td><td style="text-align:right">' + aed(p.book_value) + '</td></tr>').join('') || '<tr><td colspan="4" style="color:#999;text-align:center">Nobody holds an asset yet</td></tr>') + '</tbody></table></div></div></div>';
    return h;
  }

  // ───────── digest ─────────
  async function loadDigest() { try { S.digest = await j('/assets/digest/status'); } catch (e) { S.digest = { error: e.message }; } if (S.tab === 'digest') draw(); }
  function digestHtml() {
    const d = S.digest;
    let h = '<div class="card" data-testid="ita-digest"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><div><h3 style="color:' + T + ';margin:0">Monday IT digest</h3><p style="margin:4px 0 0">Every Monday ' + String((d && d.hour_uae) || 9).padStart(2, '0') + ':00 UAE the IT team gets warranties ending within 60 days (or expired) and licence / subscription renewals — in-app, WhatsApp and e-mail.</p></div>';
    if (manage()) h += btn('Send digest now', 'data-testid="ita-digest-send" onclick="ITA.sendDigest()"');
    h += '</div>';
    if (!d) return h + '<p style="color:#999;margin-top:14px">Loading…</p></div>';
    if (d.error) return h + '<p style="color:#DC2626;margin-top:14px">' + esc(d.error) + '</p></div>';
    h += '<div style="font-size:12.5px;color:#475569;margin:12px 0" data-testid="ita-digest-counts"><b>' + d.warranties.length + '</b> warranty ending ≤ 60 days or expired · <b>' + d.renewals.length + '</b> licence / subscription renewals due' + (d.last_sent ? ' · last sent week ' + esc(d.last_sent.week) + ' (' + dmy(d.last_sent.at) + ', ' + d.last_sent.sent + ' recipients)' : ' · not sent yet') + (d.enabled === false ? ' · <span style="color:#DC2626;font-weight:700">scheduler off</span>' : '') + '</div>';
    const row = (a, kind) => { const dl = a.warranty_days_left || 0; const when = dl < 0 ? 'overdue ' + (-dl) + 'd' : dl === 0 ? 'today' : 'in ' + dl + 'd'; return '<tr style="cursor:pointer" onclick="ITA.open(\'' + a.asset_id + '\')" data-testid="ita-digest-item-' + esc(a.tag) + '"><td>' + kind + '</td><td style="font-weight:700;color:' + T + '">' + esc(a.tag) + '</td><td>' + esc([a.brand, a.model].filter(Boolean).join(' ')) + (a.seats ? ' · ' + a.seats + ' seats' : '') + '</td><td>' + esc(a.assigned_to ? a.assigned_to.name : '—') + '</td><td>' + dmy(a.purchase && a.purchase.warranty_until) + ' <span style="color:' + (dl < 0 ? '#DC2626' : '#D97706') + ';font-weight:700">' + when + '</span></td></tr>'; };
    h += '<table><thead><tr><th>Kind</th><th>Tag</th><th>Item</th><th>Holder</th><th>Date</th></tr></thead><tbody>' + (d.warranties.map((a) => row(a, 'Warranty')).join('') + d.renewals.map((a) => row(a, 'Renewal')).join('') || '<tr><td colspan="5" style="text-align:center;color:#16A34A;padding:20px">Nothing falls due in the next 60 days.</td></tr>') + '</tbody></table></div>';
    return h;
  }

  // ───────── settings ─────────
  async function loadSettings() { try { S.settings = await j('/assets/settings'); } catch (e) { S.settings = { error: e.message }; } if (S.tab === 'settings') draw(); }
  function settingsHtml() {
    const st = S.settings;
    if (!st) return '<div class="card"><p style="color:#999">Loading…</p></div>';
    if (st.error) return '<div class="card"><p style="color:#DC2626">' + esc(st.error) + '</p></div>';
    const ro = st.can_edit ? '' : ' disabled';
    let h = '<div class="card" data-testid="ita-settings"><h3 style="color:' + T + '">Depreciation</h3><p>Book value = cost less % per year, pro-rated by days. ' + (st.can_edit ? 'Changes apply to the whole register immediately.' : 'Read-only — IT or an admin can change these.') + '</p>';
    h += '<div style="display:flex;gap:18px;margin-bottom:14px">' + [['straight_line', 'Straight-line', 'same amount every year'], ['reducing_balance', 'Reducing balance', '% of the remaining value']].map(([k, l, s]) => '<label style="display:flex;gap:8px;align-items:center;font-size:13px;cursor:pointer"><input type="radio" name="ita-method" value="' + k + '"' + (st.method === k ? ' checked' : '') + ro + ' data-testid="ita-method-' + k + '"> <b>' + l + '</b> <span style="color:#64748B">' + s + '</span></label>').join('') + '</div>';
    h += '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px 18px">' + Object.entries(st.rates).map(([k, v]) => '<label style="font-size:12.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">' + esc(typeLabel(k)) + '<span><input type="number" min="0" max="100" step="0.01" value="' + v + '" data-rate="' + k + '"' + ro + ' data-testid="ita-rate-' + k + '" style="width:80px;padding:6px;border:1px solid #CBD5E1;border-radius:6px;text-align:right"> %/yr</span></label>').join('') + '</div>';
    h += '<h3 style="color:' + T + ';margin-top:22px">Monday digest</h3><div style="display:flex;gap:22px;align-items:center;font-size:13px"><label style="display:flex;gap:8px;align-items:center;cursor:pointer"><input type="checkbox" id="ita-digest-enabled"' + (st.digest_enabled ? ' checked' : '') + ro + ' data-testid="ita-digest-toggle"> Send every Monday</label><label>at <input type="number" min="6" max="20" id="ita-digest-hour" value="' + st.digest_hour_uae + '"' + ro + ' data-testid="ita-digest-hour" style="width:60px;padding:6px;border:1px solid #CBD5E1;border-radius:6px;text-align:right">:00 UAE</label>' + (st.digest_last_sent ? '<span style="color:#64748B">Last sent: week ' + esc(st.digest_last_sent.week) + ' · ' + dmy(st.digest_last_sent.at) + '</span>' : '') + '</div>';
    if (st.can_edit) h += '<div style="margin-top:18px">' + btn('Save settings', 'data-testid="ita-settings-save" onclick="ITA.saveSettings()"') + (st.updated_by ? '<span style="font-size:12px;color:#64748B;margin-left:12px">Updated by ' + esc(st.updated_by.name) + ' · ' + dmy(st.updated_at) + '</span>' : '') + '</div>';
    return h + '</div>';
  }

  // ───────── modal helpers ─────────
  function modal(id, inner, width) {
    close(id);
    const o = document.createElement('div'); o.id = id; o.setAttribute('data-testid', id);
    o.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:10000;display:flex;align-items:flex-start;justify-content:center;padding:30px 16px;overflow:auto';
    o.innerHTML = '<div style="background:#fff;border-radius:14px;width:100%;max-width:' + (width || 860) + 'px;padding:22px;position:relative;box-shadow:0 20px 50px rgba(0,0,0,.25)">' + '<button onclick="ITA.close(\'' + id + '\')" data-testid="' + id + '-close" style="position:absolute;top:12px;right:14px;border:0;background:#F1F5F9;border-radius:999px;width:30px;height:30px;cursor:pointer;font-size:16px">×</button>' + inner + '</div>';
    o.addEventListener('click', (e) => { if (e.target === o) close(id); });
    document.body.appendChild(o);
  }
  const close = (id) => { const el = document.getElementById(id); if (el) el.remove(); };

  // ───────── detail ─────────
  let cur = null;
  async function openDetail(id) {
    try { cur = await j('/assets/' + id); } catch (e) { toast(e.message, true); return; }
    if (typeof _refreshDownloadToken === 'function') { try { await _refreshDownloadToken(); } catch (e) {} }
    const a = cur; const p = a.purchase || {}; const who = a.assigned_to; const ph = a.pending_handover;
    const fact = (k, v, tid) => '<div style="display:flex;gap:10px;font-size:13px;padding:4px 0;border-bottom:1px dashed #F1F5F9"><span style="width:150px;color:#64748B">' + k + '</span><span style="flex:1;font-weight:600;color:#1E293B"' + (tid ? ' data-testid="' + tid + '"' : '') + '>' + (v == null || v === '' ? '—' : v) + '</span></div>';
    let h = '<div style="display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap;padding-right:30px"><div style="flex:1;min-width:260px"><div style="font-size:22px;font-weight:800;color:' + T + '" data-testid="ita-detail-tag">' + esc(a.tag) + '</div><div style="font-size:13px;color:#64748B">' + esc([a.type_label, a.brand, a.model].filter(Boolean).join(' · ')) + '</div><div style="margin-top:8px">' + chip(a.status, a.status_label) + (who ? ' <span style="font-size:13px">with <b>' + esc(who.name) + '</b></span>' : '') + (ph ? ' <span style="font-size:12.5px;color:#92400E">handed to <b>' + esc(ph.to.name) + '</b>' + (ph.from ? ' (from ' + esc(ph.from.name) + ')' : '') + ' — awaiting confirmation</span>' : '') + (a.status === 'in_stock' && a.reservation && a.reservation.ticket_id ? ' <span style="font-size:12.5px;color:#B45309;font-weight:700" data-testid="ita-detail-reserved">🔖 reserved for ' + esc(a.reservation.ticket_number || a.reservation.ticket_id) + (a.reservation.by_name ? ' by ' + esc(a.reservation.by_name) : '') + ' · ' + dmy(a.reservation.at) + ' — hand it over from that ticket</span>' : '') + '</div></div>';
    h += '<img data-testid="ita-detail-qr" src="' + authUrl(API + '/assets/' + a.asset_id + '/qr.png?base=' + encodeURIComponent(appOrigin())) + '" style="width:92px;height:92px;border:1px solid #E2E8F0;border-radius:8px" alt="QR"></div>';
    if (a.status === 'in_repair' && a.damage_ticket) h += '<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:10px 12px;margin-top:12px;font-size:12.5px;color:#92400E" data-testid="ita-detail-damage"><b>Damage reported</b> by ' + esc(a.damage_ticket.by && a.damage_ticket.by.name) + ' on ' + dmy(a.damage_ticket.at) + ' — ticket <a href="#" onclick="ITA.close(\'ita-detail\');navigate(\'ticket-dashboard\');return false" style="color:' + T + ';font-weight:700">' + esc(a.damage_ticket.ticket_number) + '</a>: ' + esc(a.damage_ticket.description) + '. Mark <b>Repair done</b> when it is back.</div>';
    if (a.status === 'pending_receipt' && a.pending_hours != null) { const r = a.reminders || {}; h += '<div style="font-size:12.5px;color:' + (a.pending_hours >= 120 ? '#DC2626' : '#92400E') + ';margin-top:10px" data-testid="ita-detail-pending">Waiting for confirmation ' + (a.pending_hours < 48 ? Math.round(a.pending_hours) + ' h' : Math.floor(a.pending_hours / 24) + ' days') + (r.employee_count ? ' · employee reminded ' + r.employee_count + '× (last ' + dmy(r.employee_at) + ')' : ' · reminder goes out after 48 h') + (r.it_count ? ' · IT alerted ' + r.it_count + '×' : '') + '</div>'; }
    if (a.can_manage) {
      const st = a.status; const acts = [];
      acts.push(gbtn('Edit', 'data-testid="ita-edit-btn" onclick="ITA.openForm(\'' + a.asset_id + '\')"'));
      if (st === 'in_stock' || st === 'pending_receipt') acts.push(btn(st === 'pending_receipt' ? 'Re-assign' : 'Hand over', 'data-testid="ita-handover-btn" onclick="ITA.pickPerson(\'assign\')"'));
      if (st === 'assigned') acts.push(btn('Transfer', 'data-testid="ita-transfer-btn" onclick="ITA.pickPerson(\'transfer\')"', '#0E7490'));
      if (['assigned', 'pending_receipt', 'in_repair'].includes(st)) acts.push(btn('Return to stock', 'data-testid="ita-return-btn" onclick="ITA.noteAction(\'return\',\'Return to stock\',\'Condition / note (optional)\')"', '#2563EB'));
      if (!['retired', 'lost'].includes(st)) acts.push(btn(st === 'in_repair' ? 'Repair done' : 'Send for repair', 'data-testid="ita-repair-btn" onclick="ITA.noteAction(\'repair\',\'' + (st === 'in_repair' ? 'Repair done' : 'Send for repair') + '\',\'What was done / what is wrong (optional)\')"', '#9333EA'));
      if (!['retired', 'lost'].includes(st)) acts.push(btn('Retire', 'data-testid="ita-retire-btn" onclick="ITA.noteAction(\'retire\',\'Retire asset\',\'Reason — required (beyond repair, sold, lost, stolen…)\',true)"', '#6B7280'));
      acts.push(gbtn('Roll label', 'data-testid="ita-label-roll" onclick="ITA.labels(\'roll\',\'' + a.asset_id + '\')"'), gbtn('A4 sheet', 'data-testid="ita-label-a4" onclick="ITA.labels(\'a4\',\'' + a.asset_id + '\')"'));
      if (S.me.caps.admin) acts.push(btn('Delete', 'data-testid="ita-delete-btn" onclick="ITA.del()"', '#DC2626'));
      h += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin:14px 0" data-testid="ita-actions">' + acts.join('') + '</div>';
    }
    h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:10px"><div><h4 style="color:' + T + ';margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.4px">Identity</h4>' + fact('Serial', esc(a.serial)) + fact('IMEI', esc(a.imei)) + fact('SIM / phone', esc([a.sim_number, a.phone_number].filter(Boolean).join(' · '))) + fact('Specs', esc(a.specs)) + fact('Condition', esc(a.condition)) + fact('Branch · location', esc([a.branch, a.location].filter(Boolean).join(' · '))) + (a.is_license ? fact('Seats', a.seats) : '') + fact('Notes', esc(a.notes)) + '</div>';
    h += '<div><h4 style="color:' + T + ';margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.4px">Value & warranty</h4>' + fact('Purchased', dmy(p.date) + (p.supplier ? ' · ' + esc(p.supplier) : '')) + fact('Cost', aed(p.cost)) + fact('Book value today', aed(a.book_value), 'ita-detail-book') + fact('Depreciation', (a.depreciation_rate != null ? a.depreciation_rate + ' % / yr · ' + (a.depreciation_method === 'reducing_balance' ? 'reducing balance' : 'straight-line') : '—') + (a.depreciation_pct != null ? ' (asset override)' : '')) + fact('Age', a.age_years != null ? a.age_years + ' yrs' : '—') + fact(a.is_license ? 'Renewal' : 'Warranty', p.warranty_until ? dmy(p.warranty_until) + ' <span style="color:' + (a.warranty_status === 'expired' ? '#DC2626' : a.warranty_status === 'expiring' ? '#D97706' : '#16A34A') + ';font-weight:700">' + esc(a.warranty_status) + '</span>' : '—') + fact('Invoice / PO / PR', esc([p.invoice_no, p.po_number, p.pr_number].filter(Boolean).join(' · '))) + (a.schedule && a.schedule.length ? fact('Year-end values', a.schedule.map((x) => x.year + ': ' + aed(x.value) + (x.projected ? '*' : '')).join(' · ')) : '') + '</div></div>';
    h += filesHtml(a);
    h += '<h4 style="color:' + T + ';margin:18px 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.4px">History</h4><div style="max-height:220px;overflow:auto" data-testid="ita-history">' + (a.history || []).slice().reverse().map((x) => '<div style="display:flex;gap:10px;font-size:12.5px;padding:5px 0;border-bottom:1px dashed #F1F5F9"><span style="width:130px;color:#64748B">' + dmy(x.at) + '</span><span style="width:130px;font-weight:700;color:#334155">' + esc(String(x.action).replace(/_/g, ' ')) + '</span><span style="flex:1">' + esc(x.note) + ' <span style="color:#94A3B8">— ' + esc(x.by && x.by.name) + '</span></span></div>').join('') + '</div>';
    modal('ita-detail', h, 900);
  }
  function filesHtml(a) {
    const files = a.files || [];
    let h = '<h4 style="color:' + T + ';margin:18px 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.4px">Photos & invoice <span style="color:#94A3B8;text-transform:none;font-weight:600">(' + files.length + '/5)</span></h4><div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-start" data-testid="ita-files">';
    for (const f of files) {
      const u = authUrl(API + '/assets/files/' + f.file_id);
      h += '<div style="width:100px;position:relative" data-testid="ita-file-' + f.file_id + '"><a href="' + u + '" target="_blank" rel="noopener">' + (f.is_image ? '<img src="' + u + '" style="width:100px;height:100px;object-fit:cover;border-radius:8px;border:1px solid #E2E8F0">' : '<div style="width:100px;height:100px;border-radius:8px;border:1px solid #E2E8F0;background:#FEF2F2;display:flex;align-items:center;justify-content:center;color:#B91C1C;font-weight:800">PDF</div>') + '</a><span style="position:absolute;top:6px;left:6px;background:' + (f.kind === 'invoice' ? '#B45309' : T) + ';color:#fff;font-size:9.5px;font-weight:800;padding:2px 6px;border-radius:6px">' + (f.kind === 'invoice' ? 'Invoice' : 'Photo') + '</span>' + (f.can_delete ? '<button onclick="ITA.delFile(\'' + f.file_id + '\')" data-testid="ita-file-delete-' + f.file_id + '" style="position:absolute;top:6px;right:6px;width:20px;height:20px;border-radius:999px;border:0;background:rgba(15,23,42,.75);color:#fff;cursor:pointer;font-size:12px;line-height:20px;padding:0">×</button>' : '') + '<div style="font-size:10px;color:#64748B;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + esc((f.uploaded_by && f.uploaded_by.name || '').split(' ')[0]) + ' · ' + dmy(f.at) + '</div></div>';
    }
    if (files.length < 5 && (a.can_add_photo || a.can_add_invoice)) h += '<div style="display:flex;flex-direction:column;gap:6px">' + (a.can_add_photo ? '<label class="btn btn-sm btn-outline" style="color:' + T + ';cursor:pointer" data-testid="ita-file-photo">Add photo<input type="file" accept="image/*" style="display:none" onchange="ITA.upload(this,\'photo\')"></label>' : '') + (a.can_add_invoice ? '<label class="btn btn-sm btn-outline" style="color:' + T + ';cursor:pointer" data-testid="ita-file-invoice">Attach invoice<input type="file" accept="application/pdf,image/*" style="display:none" onchange="ITA.upload(this,\'invoice\')"></label>' : '') + '</div>';
    if (!files.length) h += '<span style="font-size:12.5px;color:#94A3B8;align-self:center" data-testid="ita-files-empty">No photos or invoice yet.</span>';
    return h + '</div>';
  }
  const appOrigin = () => window.location.origin;

  // ───────── people picker + note actions ─────────
  function pickPerson(action) {
    const title = action === 'bulk' ? 'Hand over ' + S.sel.size + ' selected item' + (S.sel.size === 1 ? '' : 's') + ' to' : action === 'transfer' ? 'Transfer ' + cur.tag + ' to' : 'Hand over ' + cur.tag + ' to';
    modal('ita-pick', '<h3 style="color:' + T + ';margin:0 0 10px">' + esc(title) + '</h3><input data-testid="ita-pick-search" placeholder="Search name or employee ID…" oninput="ITA.searchPeople(this.value)" style="width:100%;padding:10px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px;margin-bottom:8px" autofocus><input data-testid="ita-pick-note" id="ita-pick-note" placeholder="Note (optional)" style="width:100%;padding:9px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px;margin-bottom:8px"><div id="ita-pick-list" style="max-height:320px;overflow:auto"></div>', 520);
    S.pickAction = action; searchPeople('');
  }
  let peopleTimer = null;
  function searchPeople(q) {
    clearTimeout(peopleTimer);
    peopleTimer = setTimeout(async () => {
      const el = document.getElementById('ita-pick-list'); if (!el) return;
      try {
        const d = await j('/assets/people?q=' + encodeURIComponent(q || ''));
        el.innerHTML = (d.people || []).map((p) => '<div onclick="ITA.pick(\'' + esc(p.employee_id) + '\',\'' + esc(p.name).replace(/'/g, '&#39;') + '\')" data-testid="ita-pick-' + esc(p.employee_id) + '" style="padding:9px 10px;border-bottom:1px solid #F1F5F9;cursor:pointer;font-size:13px"><b>' + esc(p.name) + '</b> <span style="color:#64748B">· ' + esc(p.employee_id) + ' · ' + esc(p.department || '') + ' · ' + esc(p.branch_id || '') + '</span></div>').join('') || '<div style="color:#999;padding:12px;font-size:13px">No one matches</div>';
      } catch (e) { el.innerHTML = '<div style="color:#DC2626;padding:12px">' + esc(e.message) + '</div>'; }
    }, 200);
  }
  async function pick(eid, name) {
    const note = (document.getElementById('ita-pick-note') || {}).value || '';
    if (S.pickAction === 'bulk') {
      try {
        const r = await post('/assets/bulk-assign', { asset_ids: Array.from(S.sel), to_employee_id: eid, note });
        toast(r.count + ' item' + (r.count === 1 ? '' : 's') + ' handed to ' + name + ' — one message sent; they tap "Confirm all" in the app.');
        S.sel.clear(); close('ita-pick'); await refreshAfter(null);
      } catch (e) { toast(e.message, true); }
      return;
    }
    try {
      await post('/assets/' + cur.asset_id + '/' + S.pickAction, { to_employee_id: eid, note });
      toast(cur.tag + (S.pickAction === 'transfer' ? ' transferred to ' : ' handed to ') + name + ' — they confirm receipt in the app.');
      close('ita-pick'); await refreshAfter(cur.asset_id);
    } catch (e) { toast(e.message, true); }
  }
  function noteAction(action, title, placeholder, required) {
    modal('ita-note', '<h3 style="color:' + T + ';margin:0 0 10px">' + esc(title) + ' — ' + esc(cur.tag) + '</h3><textarea id="ita-note-txt" data-testid="ita-note-input" placeholder="' + esc(placeholder) + '" style="width:100%;min-height:90px;padding:10px;border:1px solid #CBD5E1;border-radius:8px;font-size:13px"></textarea>' + (action === 'return' ? '<div style="margin:8px 0;font-size:13px">Condition: <select id="ita-note-cond" data-testid="ita-note-condition" style="padding:6px;border:1px solid #CBD5E1;border-radius:6px"><option value="">unchanged</option><option>new</option><option>good</option><option>fair</option><option>poor</option></select></div>' : '') + '<div style="margin-top:12px;display:flex;gap:8px">' + btn('Confirm', 'data-testid="ita-note-confirm" onclick="ITA.doNote(\'' + action + '\',' + (required ? 'true' : 'false') + ')"') + gbtn('Cancel', 'onclick="ITA.close(\'ita-note\')"') + '</div>', 520);
  }
  async function doNote(action, required) {
    const note = (document.getElementById('ita-note-txt') || {}).value || '';
    const cond = (document.getElementById('ita-note-cond') || {}).value || '';
    if (required && !note.trim()) { toast('A reason is required', true); return; }
    try { await post('/assets/' + cur.asset_id + '/' + action, { note, condition: cond || undefined }); toast(cur.tag + ' updated'); close('ita-note'); await refreshAfter(cur.asset_id); } catch (e) { toast(e.message, true); }
  }
  async function refreshAfter(id) { S.summary = null; await loadAll(); draw(); if (id) await openDetail(id); }
  async function del() {
    if (!window.confirm('Delete ' + cur.tag + ' from the register? Retire it instead unless it was created by mistake.')) return;
    try { await j('/assets/' + cur.asset_id, { method: 'DELETE' }); toast(cur.tag + ' deleted'); close('ita-detail'); await refreshAfter(null); } catch (e) { toast(e.message, true); }
  }
  async function upload(input, kind) {
    const f = input.files && input.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', f, f.name);
    toast('Uploading ' + f.name + '…');
    try { await j('/assets/' + cur.asset_id + '/files?kind=' + kind, { method: 'POST', body: fd }); toast(f.name + ' attached'); await openDetail(cur.asset_id); } catch (e) { toast(e.message, true); }
  }
  async function delFile(fid) {
    if (!window.confirm('Remove this file?')) return;
    try { await j('/assets/' + cur.asset_id + '/files/' + fid, { method: 'DELETE' }); toast('File removed'); await openDetail(cur.asset_id); } catch (e) { toast(e.message, true); }
  }

  // ───────── add / edit form ─────────
  async function openForm(id) {
    let a = null;
    if (id) { try { a = await j('/assets/' + id); } catch (e) { toast(e.message, true); return; } }
    const p = (a && a.purchase) || {};
    const inp = (k, label, val, extra, tid) => '<div class="form-group"><label>' + label + '</label><input id="itaf-' + k + '" value="' + esc(val == null ? '' : val) + '" ' + (extra || '') + ' data-testid="ita-form-' + (tid || k) + '"></div>';
    let h = '<h3 style="color:' + T + ';margin:0 0 14px">' + (a ? 'Edit ' + esc(a.tag) : 'Add asset') + '</h3><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">';
    h += inp('tag', 'Asset tag (blank = auto NJ-XXX-0001)', a ? a.tag : (S.prefillTag || ''), 'placeholder="e.g. IT-023 or leave blank"');
    h += '<div class="form-group"><label>Type</label><select id="itaf-type" data-testid="ita-form-type">' + (S.me.types || []).map((t) => '<option value="' + t.key + '"' + ((a ? a.type : 'laptop') === t.key ? ' selected' : '') + '>' + esc(t.label) + '</option>').join('') + '</select></div>';
    h += '<div class="form-group"><label>Condition</label><select id="itaf-condition" data-testid="ita-form-condition">' + (S.me.conditions || []).map((x) => '<option' + ((a ? a.condition : 'good') === x ? ' selected' : '') + '>' + x + '</option>').join('') + '</select></div>';
    h += inp('brand', 'Brand', a && a.brand) + inp('model', 'Model', a && a.model) + inp('serial', 'Serial no', a && a.serial);
    h += inp('imei', 'IMEI (mobiles)', a && a.imei) + inp('sim_number', 'SIM number', a && a.sim_number) + inp('phone_number', 'Phone number', a && a.phone_number);
    h += '<div class="form-group"><label>Branch</label><select id="itaf-branch" data-testid="ita-form-branch"><option value="">—</option>' + (S.me.branches || []).map((b) => '<option' + ((a ? a.branch : 'HO') === b ? ' selected' : '') + '>' + esc(b) + '</option>').join('') + '</select></div>';
    h += inp('location', 'Location (room / desk)', a && a.location) + inp('specs', 'Specs', a && a.specs);
    if (!a) h += inp('assigned_to', 'Already in use by (employee ID, optional)', '', 'placeholder="e.g. 081 — registered to them directly"');
    h += inp('pdate', 'Purchase date (DD/MM/YYYY)', p.date ? dmy(p.date) : '', 'placeholder="DD/MM/YYYY"', 'purchase-date') + inp('cost', 'Cost (AED)', p.cost || '', 'type="number" step="0.01" min="0"') + inp('supplier', 'Supplier', p.supplier);
    h += inp('invoice_no', 'Invoice no', p.invoice_no) + inp('po_number', 'PO number', p.po_number) + inp('pr_number', 'PR number', p.pr_number);
    h += inp('warranty', 'Warranty / renewal until (DD/MM/YYYY)', p.warranty_until ? dmy(p.warranty_until) : '', 'placeholder="DD/MM/YYYY"', 'warranty') + inp('seats', 'Seats (licences)', a && a.seats, 'type="number" min="0"') + inp('depreciation_pct', 'Depreciation %/yr override', a && a.depreciation_pct, 'type="number" min="0" max="100" step="0.01" placeholder="blank = type default"');
    h += '</div><div class="form-group" style="margin-top:10px"><label>Notes</label><input id="itaf-notes" value="' + esc(a && a.notes || '') + '" data-testid="ita-form-notes"></div>';
    h += '<div style="margin-top:14px;display:flex;gap:8px">' + btn(a ? 'Save changes' : 'Add to register', 'data-testid="ita-form-save" onclick="ITA.saveForm(' + (a ? '\'' + a.asset_id + '\'' : 'null') + ')"') + gbtn('Cancel', 'onclick="ITA.close(\'ita-form\')"') + '</div>';
    S.prefillTag = '';
    modal('ita-form', h, 900);
  }
  async function saveForm(id) {
    const v = (k) => { const el = document.getElementById('itaf-' + k); return el ? el.value.trim() : ''; };
    const num = (k) => { const s = v(k); return s === '' ? null : Number(s); };
    const body = { tag: v('tag'), type: v('type'), brand: v('brand'), model: v('model'), serial: v('serial'), imei: v('imei'), sim_number: v('sim_number'), phone_number: v('phone_number'), specs: v('specs'), condition: v('condition'), branch: v('branch'), location: v('location'), notes: v('notes'),
      assigned_to: v('assigned_to') || null, seats: num('seats'), depreciation_pct: num('depreciation_pct'),
      purchase: { date: toIso(v('pdate')), cost: num('cost') || 0, supplier: v('supplier'), invoice_no: v('invoice_no'), po_number: v('po_number'), pr_number: v('pr_number'), warranty_until: toIso(v('warranty')) } };
    try {
      const r = id ? await put('/assets/' + id, body) : await post('/assets', body);
      toast((id ? 'Saved ' : 'Added ') + r.tag); close('ita-form'); await refreshAfter(r.asset_id);
    } catch (e) { toast(e.message, true); }
  }

  // ───────── import ─────────
  function openImport() {
    modal('ita-import', '<h3 style="color:' + T + ';margin:0 0 6px">Import assets from Excel</h3><p style="font-size:13px;color:#64748B">1. <a href="#" onclick="ITA.template();return false" data-testid="ita-import-template" style="color:' + T + ';font-weight:700">Download the template</a> · 2. fill one row per asset · 3. preview, then import. Assets with an employee ID are registered to them straight away.</p>' +
      '<input type="file" id="ita-import-file" accept=".xlsx" data-testid="ita-import-file" style="margin:8px 0"><label style="display:flex;gap:8px;align-items:center;font-size:13px;margin:8px 0;background:#F0FDFA;padding:10px;border-radius:8px"><input type="checkbox" id="ita-import-update" data-testid="ita-import-update"> <span><b>Update existing assets by Asset Tag</b><br><span style="color:#64748B">A row whose tag is already in the register overwrites that asset\'s details (re-import corrections). PO / PR links and history are kept.</span></span></label>' +
      '<div style="display:flex;gap:8px;margin:10px 0">' + btn('Preview', 'data-testid="ita-import-preview" onclick="ITA.doImport(true)"', '#2563EB') + btn('Import', 'id="ita-import-go" data-testid="ita-import-commit" onclick="ITA.doImport(false)" disabled') + '</div><div id="ita-import-result"></div>', 900);
  }
  async function doImport(dry) {
    const f = (document.getElementById('ita-import-file') || {}).files; if (!f || !f[0]) { toast('Pick the .xlsx file first', true); return; }
    const mode = document.getElementById('ita-import-update').checked ? 'update' : 'skip';
    const fd = new FormData(); fd.append('file', f[0], f[0].name);
    const out = document.getElementById('ita-import-result'); out.innerHTML = '<p style="color:#999">' + (dry ? 'Checking…' : 'Importing…') + '</p>';
    try {
      const r = await j('/assets/import?dry_run=' + dry + '&mode=' + mode, { method: 'POST', body: fd });
      if (!dry) { toast(r.inserted + ' added' + (r.updated ? ' · ' + r.updated + ' updated' : '')); close('ita-import'); await refreshAfter(null); return; }
      document.getElementById('ita-import-go').disabled = !r.valid;
      out.innerHTML = '<div style="font-weight:700;margin-bottom:6px" data-testid="ita-import-summary">' + r.valid + ' ready' + (r.to_update ? ' (' + r.to_insert + ' new · ' + r.to_update + ' to update)' : '') + ' · ' + r.invalid + ' with problems</div><div style="max-height:360px;overflow:auto"><table><thead><tr><th>Row</th><th>Action</th><th>Tag</th><th>Type</th><th>Brand / model</th><th>Serial</th><th>In use by</th><th>Cost</th><th>Problems</th></tr></thead><tbody>' +
        r.rows.map((x) => '<tr data-testid="ita-import-row-' + x.row + '" style="' + (x.errors.length ? 'background:#FEF2F2' : '') + '"><td>' + x.row + '</td><td>' + (x.errors.length ? '<span style="color:#DC2626;font-weight:700">skip</span>' : x.action === 'update' ? '<span style="color:#B45309;font-weight:700">update</span>' : '<span style="color:#16A34A;font-weight:700">new</span>') + '</td><td><b>' + esc(x.tag) + '</b></td><td>' + esc(x.type) + '</td><td>' + esc(x.brand_model || '—') + '</td><td>' + esc(x.serial || '—') + '</td><td>' + esc(x.assigned_to || 'stock') + '</td><td>' + aed(x.cost) + '</td><td style="color:#DC2626;font-size:12px">' + esc(x.errors.join('; ')) + '</td></tr>').join('') + '</tbody></table></div>';
    } catch (e) { out.innerHTML = '<p style="color:#DC2626">' + esc(e.message) + '</p>'; }
  }

  // ───────── misc actions ─────────
  async function saveSettings() {
    const rates = {}; document.querySelectorAll('[data-rate]').forEach((el) => { rates[el.getAttribute('data-rate')] = Number(el.value); });
    for (const [k, v] of Object.entries(rates)) if (!(v >= 0 && v <= 100)) { toast('Depreciation for ' + typeLabel(k) + ' must be 0–100 %', true); return; }
    const method = (document.querySelector('input[name="ita-method"]:checked') || {}).value || 'straight_line';
    const body = { method, rates, digest_enabled: document.getElementById('ita-digest-enabled').checked, digest_hour_uae: Number(document.getElementById('ita-digest-hour').value) };
    try { S.settings = await put('/assets/settings', body); toast('Settings saved — book values recalculated'); S.summary = null; await loadAll(); draw(); } catch (e) { toast(e.message, true); }
  }
  async function sendDigest() {
    if (!window.confirm('Send the Monday IT digest to the IT team now?')) return;
    try { const r = await post('/assets/digest/run', {}); toast('Sent to ' + r.sent + ' IT contact(s) — ' + r.warranties + ' warranties · ' + r.renewals + ' renewals'); S.digest = null; S.settings = null; loadDigest(); } catch (e) { toast(e.message, true); }
  }
  const labels = (layout, ids) => window.open(authUrl(API + '/assets/labels.pdf?layout=' + layout + '&ids=' + (ids || S.rows.map((a) => a.asset_id).join(',')) + '&base=' + encodeURIComponent(appOrigin())), '_blank', 'noopener');
  let searchTimer = null;

  window.ITA = {
    tab: (k) => { S.tab = k; draw(); },
    filter: async (k, v) => { S.f[k] = v; await loadAll(); draw(); },
    clearFilters: async () => { S.f = { q: '', type: '', status: '', branch: '', holder: '' }; await loadAll(); draw(); },
    search: (v) => { S.f.q = v; clearTimeout(searchTimer); searchTimer = setTimeout(async () => { await loadAll(); const el = document.getElementById('ita-tab'); if (el) { el.innerHTML = registerHtml(); const i = document.querySelector('[data-testid="ita-search"]'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } } }, 300); },
    open: openDetail, close, openForm, saveForm, pickPerson, searchPeople, pick, noteAction, doNote, del, upload, delFile, openImport, doImport, saveSettings, sendDigest,
    sel: () => S.sel,
    toggleSel: (id, on) => { if (on) S.sel.add(id); else S.sel.delete(id); const el = document.getElementById('ita-tab'); if (el && S.tab === 'register') el.innerHTML = registerHtml(); },
    selAll: (on) => { S.sel.clear(); if (on) S.rows.filter((a) => a.status === 'in_stock' || a.status === 'pending_receipt').forEach((a) => S.sel.add(a.asset_id)); const el = document.getElementById('ita-tab'); if (el) el.innerHTML = registerHtml(); },
    clearSel: () => { S.sel.clear(); const el = document.getElementById('ita-tab'); if (el) el.innerHTML = registerHtml(); },
    runReminders: async () => { if (!window.confirm('Send receipt reminders now to everyone with unconfirmed items (and alert IT for anything pending 5+ days)?')) return; try { const r = await post('/assets/reminders/run', {}); toast('Checked ' + r.checked + ' pending · nudged ' + r.nudged + ' · IT alerts ' + r.it_alerts); await refreshAfter(null); } catch (e) { toast(e.message, true); } },
    labels: (layout, id) => labels(layout, id),
    printLabels: () => { if (!S.rows.length) { toast('No assets to print', true); return; } labels('a4'); },
    exportXlsx: () => window.open(authUrl(API + '/assets/export.xlsx'), '_blank', 'noopener'),
    template: () => window.open(authUrl(API + '/assets/import-template.xlsx'), '_blank', 'noopener'),
  };
})();
