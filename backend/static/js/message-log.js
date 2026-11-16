// pt.532 — Message Log: every WhatsApp, e-mail and in-app message sent to one person (type · time · arrived or why not). Super Admin / 007 / admins / HR.
let _mlState = { eid: '', days: 30, channel: 'all', type: '', data: null, timer: null };
const _ML_CH = [['all', 'All'], ['whatsapp', 'WhatsApp'], ['email', 'E-mail'], ['inapp', 'In-app']];
const _ML_COLORS = { 'WhatsApp': '#047857', 'E-mail': '#1D4ED8', 'In-app': '#7C3AED' };

async function renderMessageLog(c) {
  const u = currentUser || {};
  if (!(['superadmin', 'hr'].includes(String(u.role || '').toLowerCase()) || u.employee_id === '007' || u.is_admin === true)) {
    c.innerHTML = '<div class="card" data-testid="ml-denied"><p style="color:#B91C1C">The Message Log is only for Super Admin, 007, portal admins and HR.</p></div>';
    return;
  }
  c.innerHTML = `
  <div class="card" data-testid="ml-page" style="max-width:1250px">
    <h2 style="margin-top:0">Message Log</h2>
    <p style="color:#666;font-size:13.5px;margin:0 0 14px">Search a person to see every WhatsApp, e-mail and in-app message Nishka One sent them — what type it was, when, and whether it arrived (with the reason in plain words when it did not).</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;position:relative">
      <div style="flex:1;min-width:280px;position:relative">
        <input data-testid="ml-search" id="ml-search" placeholder="Type a name or employee ID…" autocomplete="off" oninput="_mlSearch(this.value)"
          style="width:100%;box-sizing:border-box;padding:11px 14px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:14px;outline:none;transition:border-color .2s" onfocus="this.style.borderColor='#C04365'" onblur="this.style.borderColor='#E5E7EB'">
        <div id="ml-results" data-testid="ml-results" style="display:none;position:absolute;z-index:30;left:0;right:0;top:46px;background:#fff;border:1px solid #E5E7EB;border-radius:12px;box-shadow:0 12px 30px rgba(0,0,0,.08);max-height:320px;overflow:auto"></div>
      </div>
      <select data-testid="ml-days" onchange="_mlState.days=+this.value;_mlLoad()" style="padding:10px 12px;border:1.5px solid #E5E7EB;border-radius:12px;font-size:13px">
        ${[[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days'], [90, 'Last 90 days']].map(([v, l]) => '<option value="' + v + '"' + (v === 30 ? ' selected' : '') + '>' + l + '</option>').join('')}
      </select>
    </div>
    <div id="ml-body" data-testid="ml-body" style="margin-top:16px"></div>
  </div>
  <div class="card" data-testid="ml-overview-card" style="max-width:1250px;margin-top:16px">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0;color:#C04365">Who gets which messages</h3>
      <select data-testid="ml-overview-days" onchange="_mlOverview(+this.value)" style="margin-left:auto;padding:6px 9px;border:1px solid #ccc;border-radius:8px">
        ${[[1, 'Last 24 hours'], [7, 'Last 7 days'], [30, 'Last 30 days']].map(([v, l]) => '<option value="' + v + '"' + (v === 7 ? ' selected' : '') + '>' + l + '</option>').join('')}</select></div>
    <p style="color:#666;font-size:12.5px;margin:6px 0 10px">WhatsApp and in-app messages by type and by the kind of person (role) they went to.</p>
    <div id="ml-overview" data-testid="ml-overview"><p style="color:#999">Loading…</p></div>
  </div>`;
  _mlBodyEmpty();
  _mlOverview(7);
}

function _mlBodyEmpty() {
  const b = document.getElementById('ml-body');
  if (b) b.innerHTML = '<p data-testid="ml-pick-hint" style="color:#9CA3AF;font-size:13px">Pick a person to see their messages.</p>';
}

function _mlSearch(q) {
  clearTimeout(_mlState.timer);
  const box = document.getElementById('ml-results');
  if ((q || '').trim().length < 2) { box.style.display = 'none'; return; }
  _mlState.timer = setTimeout(async () => {
    const r = await fetch(API + '/message-log/people?q=' + encodeURIComponent(q.trim()));
    const d = await r.json();
    if (!r.ok) { box.innerHTML = '<div style="padding:10px;color:#DC2626">' + _mlEsc(d.detail || 'Could not search') + '</div>'; box.style.display = 'block'; return; }
    box.innerHTML = d.people.length ? d.people.map(p => '<div data-testid="ml-result-' + _mlEsc(p.employee_id) + '" onclick="_mlPick(\'' + _mlEsc(p.employee_id) + '\')" style="padding:10px 14px;cursor:pointer;border-bottom:1px solid #F3F4F6;transition:background-color .15s" onmouseover="this.style.background=\'#FDF2F5\'" onmouseout="this.style.background=\'#fff\'">'
      + '<b>' + _mlEsc(p.name) + '</b> <span style="color:#888;font-size:12px">' + _mlEsc(p.employee_id) + ' · ' + _mlEsc(p.designation || p.role || '') + (p.branch_id ? ' · ' + _mlEsc(p.branch_id) : '') + '</span>'
      + (p.active ? '' : ' <span style="font-size:10.5px;font-weight:800;color:#6B7280;background:#F3F4F6;border-radius:999px;padding:1px 7px">inactive</span>') + '</div>').join('')
      : '<div data-testid="ml-no-results" style="padding:10px 14px;color:#888">Nobody matches “' + _mlEsc(q) + '”.</div>';
    box.style.display = 'block';
  }, 250);
}

function _mlPick(eid) {
  document.getElementById('ml-results').style.display = 'none';
  _mlState.eid = eid; _mlState.type = '';
  _mlLoad();
}

async function _mlLoad() {
  if (!_mlState.eid) return;
  const b = document.getElementById('ml-body');
  b.innerHTML = '<p style="color:#999">Loading…</p>';
  const r = await fetch(API + '/message-log/person/' + encodeURIComponent(_mlState.eid) + '?days=' + _mlState.days + '&channel=' + _mlState.channel);
  const d = await r.json();
  if (!r.ok) { b.innerHTML = '<p data-testid="ml-error" style="color:#DC2626">' + _mlEsc(d.detail || 'Could not load') + '</p>'; return; }
  _mlState.data = d;
  _mlPaint();
}

function _mlPaint() {
  const d = _mlState.data, p = d.person, s = d.summary;
  const items = d.items.filter(i => !_mlState.type || i.type === _mlState.type);
  const chip = (k, l) => { const on = _mlState.channel === k; return '<button data-testid="ml-channel-' + k + '" onclick="_mlState.channel=\'' + k + '\';_mlLoad()" style="border:1.5px solid ' + (on ? '#C04365' : '#E5E7EB') + ';background:' + (on ? '#C04365' : '#fff') + ';color:' + (on ? '#fff' : '#374151') + ';padding:6px 13px;border-radius:999px;font-weight:700;font-size:12.5px;cursor:pointer;transition:background-color .2s">' + l + '</button>'; };
  const stat = (id, n, l, col) => '<div data-testid="ml-stat-' + id + '" style="padding:10px 14px;border-radius:12px;background:#F9FAFB;min-width:96px"><div style="font-size:20px;font-weight:800;color:' + col + '">' + n + '</div><div style="font-size:11.5px;color:#6B7280">' + l + '</div></div>';
  document.getElementById('ml-body').innerHTML = `
    <div data-testid="ml-person" style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start;padding:14px 16px;border-radius:14px;background:#FDF2F5;margin-bottom:14px">
      <div style="flex:1;min-width:240px"><div style="font-size:16px;font-weight:800">${_mlEsc(p.name)} ${p.active ? '' : '<span style="font-size:11px;color:#6B7280">(inactive)</span>'}</div>
        <div style="font-size:12.5px;color:#6B7280">${_mlEsc(p.employee_id)} · ${_mlEsc(p.designation || p.role || '')}${p.branch_id ? ' · ' + _mlEsc(p.branch_id) : ''}</div></div>
      <div style="font-size:12px;color:#374151" data-testid="ml-person-contacts"><b>On the profile:</b> ${p.mobiles.map(m => _mlEsc(m.number) + ' <span style="color:#9CA3AF">(' + _mlEsc(m.field) + ')</span>').join(' · ') || 'no mobile'}<br>${p.emails.map(_mlEsc).join(' · ') || 'no e-mail'}</div>
    </div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:12px" data-testid="ml-summary">
      ${stat('total', s.total, 'messages', '#111827')}${stat('whatsapp', s.whatsapp, 'WhatsApp', _ML_COLORS['WhatsApp'])}${stat('email', s.email, 'e-mail', _ML_COLORS['E-mail'])}${stat('inapp', s.inapp, 'in-app', _ML_COLORS['In-app'])}${stat('failed', s.failed, 'did not arrive', s.failed ? '#B91C1C' : '#047857')}
      ${s.old_number ? stat('old', s.old_number, 'to an old number', '#6B7280') : ''}
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">${_ML_CH.map(([k, l]) => chip(k, l)).join('')}</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px" data-testid="ml-types">${d.by_type.map((t, i) => { const on = _mlState.type === t.type; const n = t.whatsapp + t.email + t.inapp;
      return '<span data-testid="ml-type-' + i + '" onclick="_mlTypeToggle(' + i + ')" style="cursor:pointer;font-size:12px;padding:4px 10px;border-radius:999px;border:1px solid ' + (on ? '#C04365' : '#E5E7EB') + ';background:' + (on ? '#FDF2F5' : '#fff') + ';font-weight:' + (on ? 800 : 600) + '">' + _mlEsc(t.type) + ' · ' + n + '</span>'; }).join('')}</div>
    ${items.length ? '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="ml-table"><tr style="background:#F9FAFB;text-align:left"><th style="padding:8px">When (GST)</th><th style="padding:8px">Channel</th><th style="padding:8px">Type</th><th style="padding:8px">Message</th><th style="padding:8px">Sent to</th><th style="padding:8px">Status</th></tr>'
      + items.map((i, n) => '<tr data-testid="ml-row-' + n + '" style="border-top:1px solid #F3F4F6;' + (i.failed ? 'background:#FEF2F2' : '') + '">'
        + '<td style="padding:8px;white-space:nowrap;font-size:12px">' + _mlDT(i.at) + '</td>'
        + '<td style="padding:8px"><span style="font-size:11px;font-weight:800;color:' + _ML_COLORS[i.channel] + '">' + _mlEsc(i.channel) + '</span></td>'
        + '<td style="padding:8px;font-size:12px">' + _mlEsc(i.type) + '</td>'
        + '<td style="padding:8px;max-width:460px"><div style="font-weight:700;font-size:12.5px">' + _mlEsc(i.title) + '</div>' + (i.text && i.text !== i.title ? '<div style="font-size:12px;color:#4B5563;white-space:pre-wrap">' + _mlEsc(i.text.slice(0, 260)) + (i.text.length > 260 ? '…' : '') + '</div>' : '') + '</td>'
        + '<td style="padding:8px;font-family:monospace;font-size:11.5px;white-space:nowrap">' + _mlEsc(i.to || '—') + (i.old_number ? '<div data-testid="ml-old-' + n + '" style="font-family:inherit;font-size:10.5px;color:#6B7280">old number</div>' : '') + '</td>'
        + '<td style="padding:8px;font-size:12px"><b data-testid="ml-status-' + n + '" style="color:' + (i.failed ? '#B91C1C' : i.ok ? '#047857' : '#6B7280') + '">' + _mlEsc(i.status) + '</b>' + (i.reason ? '<div data-testid="ml-reason-' + n + '" style="color:#B91C1C;font-size:11.5px">' + _mlEsc(i.reason) + '</div>' : '') + '</td></tr>').join('')
      + '</table></div>' : '<p data-testid="ml-empty" style="color:#888">No messages in this period.</p>'}`;
}

function _mlTypeToggle(i) {
  const t = _mlState.data.by_type[i].type;
  _mlState.type = _mlState.type === t ? '' : t;
  _mlPaint();
}

async function _mlOverview(days) {
  const box = document.getElementById('ml-overview');
  if (!box) return;
  box.innerHTML = '<p style="color:#999">Loading…</p>';
  const r = await fetch(API + '/message-log/overview?days=' + days);
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<p style="color:#DC2626">' + _mlEsc(d.detail || 'Could not load') + '</p>'; return; }
  if (!d.rows.length) { box.innerHTML = '<p data-testid="ml-overview-empty" style="color:#888">Nothing sent in this period.</p>'; return; }
  box.innerHTML = '<div style="overflow:auto;max-height:420px"><table style="width:100%;border-collapse:collapse;font-size:13px"><tr style="background:#F9FAFB;text-align:left;position:sticky;top:0"><th style="padding:8px">Type</th><th style="padding:8px">Sent to (role)</th><th style="padding:8px;text-align:right">People</th><th style="padding:8px;text-align:right">WhatsApp</th><th style="padding:8px;text-align:right">In-app</th></tr>'
    + d.rows.map((g, i) => '<tr data-testid="ml-overview-row-' + i + '" style="border-top:1px solid #F3F4F6"><td style="padding:7px 8px"><b>' + _mlEsc(g.type) + '</b></td><td style="padding:7px 8px">' + _mlEsc(g.role) + '</td>'
      + '<td style="padding:7px 8px;text-align:right">' + g.people + '</td><td style="padding:7px 8px;text-align:right;color:#047857;font-weight:700">' + g.whatsapp + '</td><td style="padding:7px 8px;text-align:right;color:#7C3AED;font-weight:700">' + g.inapp + '</td></tr>').join('')
    + '</table></div>';
}

function _mlDT(iso) {
  if (!iso) return '—';
  const t = new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z');
  if (isNaN(t.getTime())) return '—';
  const g = new Date(t.getTime() + 4 * 3600 * 1000), p = n => String(n).padStart(2, '0');
  return p(g.getUTCDate()) + '/' + p(g.getUTCMonth() + 1) + '/' + g.getUTCFullYear() + ' ' + p(g.getUTCHours()) + ':' + p(g.getUTCMinutes());
}

function _mlEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
