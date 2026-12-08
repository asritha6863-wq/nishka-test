/* pt.626 — Approver Contacts: everyone who approves something (line managers, store heads, purchase / payment / travel
 * approvers, anyone a ticket waits for now) whose profile has no usable e-mail or no mobile — their approval alerts cannot
 * reach them. HR types the missing detail here; it is saved on the employee's profile. Backed by /api/approver-contacts. */
function _acEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function renderApproverContacts(c) {
  c.innerHTML = '<div class="card" data-testid="ac-page"><h2 style="margin:0 0 6px">Approver Contacts</h2><p style="color:#666;font-size:13px">Loading…</p></div>';
  try {
    const res = await fetch(API + '/approver-contacts');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to load');
    window._acData = data;
    window._acFilter = window._acFilter || 'all';
    _acPaint(c);
    if (typeof _loadApproverContactsBadge === 'function') _loadApproverContactsBadge(data.count);
  } catch (e) {
    c.innerHTML = '<div class="card" data-testid="ac-page"><h2>Approver Contacts</h2><p style="color:#c0392b" data-testid="ac-error">Could not load: ' + _acEsc(e.message || e) + '</p></div>';
  }
}

function _acPaint(c) {
  c = c || document.getElementById('content');
  const d = window._acData || {rows: []}, f = window._acFilter || 'all';
  const rows = d.rows.filter(r => f === 'all' || r.ticket_approver);
  const chip = (key, label, n) => '<button class="btn" data-testid="ac-filter-' + key + '" onclick="acFilter(\'' + key + '\')" style="border-radius:999px;padding:5px 14px;font-size:12.5px;font-weight:700;border:1px solid '
    + (f === key ? '#C04365;background:#C04365;color:#fff' : '#D1D5DB;background:#fff;color:#374151') + '">' + label + ' · ' + n + '</button>';
  let h = '<div class="card" data-testid="ac-page"><h2 style="margin:0 0 6px">Approver Contacts</h2>'
    + '<p style="color:#4B5563;font-size:13px;margin:0 0 12px;max-width:900px">People who approve something but have <b>no e-mail</b> or <b>no mobile</b> on their profile — their approval alerts (WhatsApp, the e-mail with Approve / Reject) cannot reach them. '
    + 'Type the missing detail and press Save: it is stored on the employee\'s profile, and the next alert goes there.</p>'
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px">' + chip('all', 'Everyone who approves', d.count) + chip('tickets', 'Ticket approvers only', d.ticket_count)
    + '<span style="font-size:12.5px;color:#6B7280;margin-left:6px" data-testid="ac-count">' + d.count + ' of ' + d.approvers + ' approvers have something missing</span></div>';
  if (!rows.length) {
    h += '<div data-testid="ac-empty" style="padding:18px;border-radius:10px;background:#ECFDF5;color:#065F46;font-weight:700;font-size:13.5px">✓ ' + (f === 'all' ? 'Every approver' : 'Every ticket approver') + ' has an e-mail address and a mobile number.</div></div>';
    c.innerHTML = h; return;
  }
  const inp = (id, kind, val, miss, ph) => '<input data-testid="ac-' + kind + '-' + _acEsc(id) + '" id="ac-' + kind + '-' + _acEsc(id) + '" value="' + _acEsc(val) + '" placeholder="' + ph + '" autocomplete="off" '
    + (miss ? '' : 'disabled ') + 'style="width:100%;padding:7px 9px;border-radius:8px;font-size:13px;border:1px solid ' + (miss ? '#F59E0B;background:#FFFBEB' : '#E5E7EB;background:#F9FAFB;color:#6B7280') + '">';
  h += '<div style="overflow-x:auto"><table class="table" data-testid="ac-table" style="width:100%;font-size:13px"><thead><tr><th style="text-align:left">Approver</th><th style="text-align:left">Approves</th><th>Waiting now</th>'
    + '<th style="text-align:left;min-width:230px">E-mail</th><th style="text-align:left;min-width:180px">Mobile (with country code)</th><th></th></tr></thead><tbody>';
  rows.forEach(r => {
    const id = r.employee_id, noMail = r.missing.includes('email'), noMob = r.missing.includes('mobile');
    h += '<tr data-testid="ac-row-' + _acEsc(id) + '"><td><b>' + _acEsc(r.name) + '</b> <span style="color:#9CA3AF">' + _acEsc(id) + '</span><div style="font-size:11.5px;color:#6B7280">' + _acEsc([r.designation, r.branch].filter(Boolean).join(' · ')) + '</div></td>'
      + '<td data-testid="ac-approves-' + _acEsc(id) + '" style="font-size:12px;color:#374151">' + r.approves.map(_acEsc).join('<br>') + '</td>'
      + '<td style="text-align:center" data-testid="ac-waiting-' + _acEsc(id) + '">' + (r.waiting ? '<span style="background:#FEF3C7;color:#92400E;border-radius:999px;padding:2px 9px;font-weight:800;font-size:12px">' + r.waiting + ' ticket' + (r.waiting === 1 ? '' : 's') + '</span>' : '<span style="color:#D1D5DB">–</span>') + '</td>'
      + '<td>' + inp(id, 'email', r.email, noMail, 'name@company.com') + (r.typo ? '<div style="font-size:11px;color:#B91C1C;margin-top:3px" data-testid="ac-typo-' + _acEsc(id) + '">On file: ' + _acEsc(r.typo) + ' — looks mistyped</div>' : '') + '</td>'
      + '<td>' + inp(id, 'mobile', r.mobile, noMob, '+971501234567') + '</td>'
      + '<td style="white-space:nowrap"><button class="btn btn-primary" data-testid="ac-save-' + _acEsc(id) + '" onclick="acSave(\'' + _acEsc(id) + '\')" style="padding:6px 14px;font-size:12.5px">Save</button></td></tr>'
      + '<tr><td colspan="6" style="padding:0 8px;border:none"><div data-testid="ac-msg-' + _acEsc(id) + '" id="ac-msg-' + _acEsc(id) + '" style="display:none;margin:0 0 8px;padding:7px 10px;border-radius:8px;font-size:12.5px;font-weight:600"></div></td></tr>';
  });
  c.innerHTML = h + '</tbody></table></div></div>';
}

function acFilter(key) { window._acFilter = key; _acPaint(); }

async function acSave(id) {
  const row = (window._acData.rows || []).find(r => r.employee_id === id);
  const box = document.getElementById('ac-msg-' + id), btn = document.querySelector('[data-testid="ac-save-' + id + '"]');
  const say = (ok, text) => { box.style.display = 'block'; box.style.background = ok ? '#ECFDF5' : '#FEF2F2'; box.style.color = ok ? '#065F46' : '#B91C1C'; box.textContent = text; };
  const body = {};
  if (row.missing.includes('email')) body.email = document.getElementById('ac-email-' + id).value.trim();
  if (row.missing.includes('mobile')) body.mobile = document.getElementById('ac-mobile-' + id).value.trim();
  if (!body.email && !body.mobile) { say(false, 'Type the e-mail address or the mobile number first'); return; }
  btn.disabled = true; btn.textContent = 'Saving…';
  try {
    const res = await fetch(API + '/approver-contacts/' + encodeURIComponent(id), {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await res.json();
    if (!res.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Could not save');
    row.email = d.email; row.mobile = d.mobile; row.missing = d.missing; row.typo = '';
    if (!d.missing.length) {   // complete → off the list
      window._acData.rows = window._acData.rows.filter(r => r.employee_id !== id);
      window._acData.count = window._acData.rows.length;
      window._acData.ticket_count = window._acData.rows.filter(r => r.ticket_approver).length;
    }
    _acPaint();
    if (typeof _loadApproverContactsBadge === 'function') _loadApproverContactsBadge(window._acData.count);
    const done = document.createElement('div');
    done.setAttribute('data-testid', 'ac-saved');
    done.style.cssText = 'margin-top:12px;padding:9px 12px;border-radius:8px;background:#ECFDF5;color:#065F46;font-size:13px;font-weight:700;border:1px solid #A7F3D0';
    done.textContent = '✓ ' + d.message;
    document.querySelector('[data-testid="ac-page"]').appendChild(done);
  } catch (e) {
    say(false, e.message || 'Could not save');
    btn.disabled = false; btn.textContent = 'Save';
  }
}
