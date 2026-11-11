// ==================== EMAIL SETTINGS ====================
// v213.77 — Centralized Email Settings hub. SuperAdmin manages SMTP
// credentials, per-scheduler toggles + schedules + recipients, and
// reads the recent send log — all without leaving the portal.

const ES_DAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']; // 0=Mon..6=Sun

let _esState = null;
let _esDir = { employees: [], roles: [] };   // recipient directory
let _esHealth = {};                          // per-scheduler last-send
let _esDigest = null;                        // target_digest settings
let _esGp = null;                            // gp_alert settings
let _esDomains = null;                        // {core, custom, all} allowed email domains

// pt.211 — official-domain check reads the admin-managed allowed list.
function _esIsOfficial(email) {
  const s = String(email || '').toLowerCase().trim();
  const at = s.lastIndexOf('@');
  if (at < 0) return false;
  const dom = s.slice(at + 1);
  const list = (_esDomains && _esDomains.all && _esDomains.all.length) ? _esDomains.all : ['nishkajewellery.com', 'morickapgroup.com'];
  return list.indexOf(dom) >= 0;
}

async function renderEmailSettings(c) {
  c.innerHTML = `
    <div style="max-width:1100px">
      <div style="margin-bottom:18px">
        <h2 style="margin:0;color:#1E1B2E;font-size:22px;font-weight:700">Email Settings</h2>
        <p style="color:#6B7280;font-size:13px;margin:4px 0 0">
          Single source of truth for outbound notifications — SMTP credentials, per-report
          schedules (time + days), Email + WhatsApp channels, recipient targeting by person/role,
          and the last 50 send attempts.
        </p>
      </div>

      <div id="es-smtp-section"></div>
      <div id="es-schedulers-section" style="margin-top:24px"></div>
      <div id="es-escalation-section" style="margin-top:24px"></div>
      <div id="es-domains-section" style="margin-top:24px"></div>
      <div id="es-digestgp-section" style="margin-top:24px"></div>
      <div id="es-security-mute-section" style="margin-top:24px"></div>
      <div id="es-log-section" style="margin-top:24px"></div>
    </div>
  `;
  await _esLoad();
}

async function _esLoad() {
  const [r1, r2, r3, r4, r5, r6, r7] = await Promise.all([
    fetch(API + '/email-settings'),
    fetch(API + '/email-settings/log?limit=50'),
    fetch(API + '/email-settings/recipients-directory'),
    fetch(API + '/email-settings/scheduler-health'),
    fetch(API + '/target-digest/settings'),
    fetch(API + '/gp-alerts/settings'),
    fetch(API + '/email-settings/allowed-domains'),
  ]);
  _esState = await r1.json();
  const log = await r2.json();
  try { _esDir = await r3.json(); } catch (e) { _esDir = { employees: [], roles: [] }; }
  try { _esHealth = await r4.json(); } catch (e) { _esHealth = {}; }
  try { _esDigest = await r5.json(); } catch (e) { _esDigest = {}; }
  try { _esGp = await r6.json(); } catch (e) { _esGp = {}; }
  _esOrigPub = null;
  try { _esDomains = await r7.json(); } catch (e) { _esDomains = { core: [], custom: [], all: [] }; }
  _esRenderSmtp();
  _esRenderSchedulers();
  _esRenderEscalation();
  _esRenderDomains();
  _esRenderDigestGp();
  _esRenderSecurityMute();
  _esRenderLog(log.rows || []);
}

// ── Automated-alert recipients: Daily Target Digest + Gold GP Alerts ──────────
// These two nightly emails were bouncing because their recipients were saved
// with an invalid domain (…@nishka.ae). This card lets an admin fix/clear the
// addresses and turn each alert on/off — official @nishkajewellery.com only.
function _esRenderDigestGp() {
  const host = document.getElementById('es-digestgp-section');
  if (!host) return;
  host.innerHTML = `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:18px">
      <h3 style="margin:0 0 4px;font-size:15px;font-weight:700;color:#1E1B2E">📧 Automated Alert Recipients</h3>
      <p style="color:#6B7280;font-size:12px;margin:0 0 14px">Who receives the nightly <b>Daily Target Digest</b> and the <b>Gold GP Alert</b> emails. <b>Official company addresses only (@nishkajewellery.com / @morickapgroup.com)</b> — invalid domains bounce and are dropped on save. For full scheduling/thresholds use <b>Notification Center → Rules &amp; Recipients</b>.</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px" id="es-dgp-grid"></div>
    </div>`;
  const grid = document.getElementById('es-dgp-grid');
  grid.innerHTML = _esDgpCard('digest', _esDigest || {}) + _esDgpCard('gp', _esGp || {});
}

function _esDgpMeta(kind) {
  return kind === 'digest'
    ? { title: 'Daily Target Digest', enabled: (_esDigest || {}).enabled === true,
        recipients: (_esDigest || {}).recipients || [], note: (_esDigest || {}).last_sent_date ? ('Last sent: ' + (_esDigest.last_sent_date)) : 'Not sent yet' }
    : { title: 'Gold GP Alerts', enabled: (_esGp || {}).enabled !== false,
        recipients: (_esGp || {}).recipients || [], note: (_esGp || {}).last_evaluated_at ? ('Last evaluated: ' + String(_esGp.last_evaluated_at).slice(0, 10)) : 'Evaluated on each sales upload' };
}

function _esDgpCard(kind, s) {
  const m = _esDgpMeta(kind);
  const chips = (m.recipients.length
    ? m.recipients.map(e =>
        '<span style="display:inline-flex;align-items:center;gap:4px;background:#EEF2FF;color:#3730A3;border:1px solid #C7D2FE;border-radius:12px;padding:3px 9px;font-size:12px;margin:3px">'
        + escapeHtmlEs(e)
        + '<span data-testid="es-dgp-remove-' + kind + '-' + escapeHtmlEs(e) + '" onclick="_esDgpRemove(\'' + kind + '\',\'' + escapeHtmlEs(e) + '\')" style="cursor:pointer;color:#DC2626;font-weight:700;font-size:15px;line-height:1;padding:0 2px">&times;</span></span>'
      ).join('')
    : '<span style="font-size:12px;color:#DC2626;font-style:italic">⚠ No recipients — this alert will not email anyone.</span>');
  const inp = 'padding:7px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px';
  return `
    <div style="border:1px solid ${m.enabled ? '#D1FAE5' : '#FEE2E2'};border-radius:10px;padding:14px;background:${m.enabled ? '#F9FFFB' : '#FEF7F7'}" data-testid="es-dgp-card-${kind}">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
        <span style="font-weight:700;color:#0F172A;font-size:14px">${m.title}</span>
        <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:11px;background:${m.enabled ? '#D1FAE5' : '#FEE2E2'};color:${m.enabled ? '#065F46' : '#991B1B'};padding:3px 10px;border-radius:12px;font-weight:700">
          <input type="checkbox" ${m.enabled ? 'checked' : ''} onchange="_esDgpToggle('${kind}', this.checked)" data-testid="es-dgp-enabled-${kind}" style="margin:0">
          ${m.enabled ? 'ENABLED' : 'DISABLED'}
        </label>
      </div>
      <div data-testid="es-dgp-chips-${kind}" style="margin-bottom:8px">${chips}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <input type="text" id="es-dgp-input-${kind}" data-testid="es-dgp-input-${kind}" placeholder="name@nishkajewellery.com" style="${inp};flex:1;min-width:160px"
          onkeydown="if(event.key==='Enter'||event.key===','){event.preventDefault();_esDgpAdd('${kind}')}">
        <button onclick="_esDgpAdd('${kind}')" data-testid="es-dgp-add-${kind}" style="padding:7px 14px;background:#475569;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Add</button>
        <button onclick="_esDgpSave('${kind}')" data-testid="es-dgp-save-${kind}" style="padding:7px 14px;background:#9D174D;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save</button>
      </div>
      <div style="font-size:10px;color:#9CA3AF;margin-top:6px">${m.note}</div>
      <div id="es-dgp-msg-${kind}" style="font-size:11px;margin-top:4px"></div>
      <div id="es-who-${kind === 'digest' ? 'target_digest' : 'gp_alerts'}" data-testid="es-who-${kind === 'digest' ? 'target_digest' : 'gp_alerts'}" style="margin-top:10px;padding:8px 10px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:8px;font-size:11px;color:#475569"><i class="fas fa-users" style="margin-right:6px;color:#0F766E"></i>Who will receive this: <span style="color:#9CA3AF">resolving…</span></div>
    </div>`;
}

function _esDgpState(kind) { return kind === 'digest' ? (_esDigest = _esDigest || {}) : (_esGp = _esGp || {}); }

function _esDgpAdd(kind) {
  const el = document.getElementById('es-dgp-input-' + kind);
  const msg = document.getElementById('es-dgp-msg-' + kind);
  if (!el) return;
  const v = (el.value || '').trim().replace(/,$/, '');
  if (!v) return;
  if (!_esIsOfficial(v)) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Only official company addresses are allowed (see Allowed Company Email Domains above).'; }
    return;
  }
  const s = _esDgpState(kind);
  s.recipients = s.recipients || [];
  if (!s.recipients.includes(v)) s.recipients.push(v);
  el.value = '';
  _esRenderDigestGp();
}

function _esDgpRemove(kind, email) {
  const s = _esDgpState(kind);
  s.recipients = (s.recipients || []).filter(x => String(x) !== String(email));
  _esRenderDigestGp();
}

function _esDgpToggle(kind, checked) {
  _esDgpState(kind).enabled = checked;
  _esRenderDigestGp();
}

async function _esDgpSave(kind) {
  const msg = document.getElementById('es-dgp-msg-' + kind);
  if (msg) { msg.style.color = '#6B7280'; msg.textContent = 'Saving…'; }
  let url, body;
  if (kind === 'digest') {
    const s = _esDigest || {};
    url = '/target-digest/settings';
    body = {
      enabled: s.enabled === true,
      hour_uae: s.hour_uae ?? 21,
      minute_uae: s.minute_uae ?? 0,
      recipients: s.recipients || [],
      employee_ids: s.employee_ids || [],
      amber_threshold_pct: s.amber_threshold_pct ?? 70,
      green_threshold_pct: s.green_threshold_pct ?? 95,
    };
  } else {
    const s = _esGp || {};
    url = '/gp-alerts/settings';
    body = {
      enabled: s.enabled !== false,
      floors: s.floors || { '22K': 2.0, '24K': 0.5, '18K': 5.0, '14K': 5.0 },
      ceiling_pct: s.ceiling_pct ?? 60,
      making_discount_ceiling_pct: s.making_discount_ceiling_pct ?? 0,
      net_discount_ceiling_pct: s.net_discount_ceiling_pct ?? 0,
      notify_employee_ids: s.notify_employee_ids || [],
      recipients: s.recipients || [],
      years_to_check: s.years_to_check || [],
    };
  }
  try {
    const r = await fetch(API + url, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    if (kind === 'digest') _esDigest = j; else _esGp = j;
    _esRenderDigestGp();
    const m2 = document.getElementById('es-dgp-msg-' + kind);
    const n = ((j.recipients || []).length);
    if (m2) { m2.style.color = '#059669'; m2.textContent = 'Saved — ' + n + ' recipient(s).'; }
  } catch (e) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
  }
}

function escapeHtmlEs(s) {
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// pt.211 — Allowed Company Email Domains (self-serve). Core domains are locked.
function _esRenderDomains() {
  const host = document.getElementById('es-domains-section');
  if (!host || !_esDomains) return;
  const core = _esDomains.core || [];
  const custom = _esDomains.custom || [];
  const coreChips = core.map(d => '<span style="display:inline-flex;align-items:center;gap:4px;background:#F1F5F9;color:#475569;border:1px solid #E2E8F0;border-radius:12px;padding:3px 10px;font-size:12px;margin:3px" title="Core company domain — always allowed, cannot be removed">' + escapeHtmlEs(d) + ' &#128274;</span>').join('');
  const customChips = custom.length
    ? custom.map(d => '<span data-testid="es-domain-chip-' + escapeHtmlEs(d) + '" style="display:inline-flex;align-items:center;gap:4px;background:#EEF2FF;color:#3730A3;border:1px solid #C7D2FE;border-radius:12px;padding:3px 9px;font-size:12px;margin:3px">' + escapeHtmlEs(d) + '<span data-testid="es-domain-remove-' + escapeHtmlEs(d) + '" onclick="_esDomainsRemove(\'' + escapeHtmlEs(d) + '\')" style="cursor:pointer;color:#DC2626;font-weight:700;font-size:15px;line-height:1;padding:0 2px">&times;</span></span>').join('')
    : '<span style="font-size:12px;color:#9CA3AF;font-style:italic">No extra domains yet.</span>';
  host.innerHTML = `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:18px" data-testid="es-domains-card">
      <h3 style="margin:0 0 4px;font-size:15px;font-weight:700;color:#1E1B2E">🌐 Allowed Company Email Domains</h3>
      <p style="color:#6B7280;font-size:12px;margin:0 0 12px">Only addresses on these domains count as official — used for employee Work Email, escalation recipients and automated-report recipients. The two core domains are locked; add or remove your own group domains freely.</p>
      <div style="margin-bottom:8px">${coreChips}${customChips}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <input type="text" id="es-domain-input" data-testid="es-domain-input" placeholder="e.g. mygroup.com" style="padding:7px 9px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px;flex:1;min-width:180px" onkeydown="if(event.key==='Enter'||event.key===','){event.preventDefault();_esDomainsAdd()}">
        <button onclick="_esDomainsAdd()" data-testid="es-domain-add" style="padding:7px 14px;background:#475569;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Add</button>
        <button onclick="_esDomainsSave()" data-testid="es-domain-save" style="padding:7px 14px;background:#9D174D;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save</button>
      </div>
      <div id="es-domain-msg" style="font-size:11px;margin-top:6px"></div>
    </div>`;
}

function _esDomainsAdd() {
  const el = document.getElementById('es-domain-input');
  const msg = document.getElementById('es-domain-msg');
  if (!el) return;
  const v = (el.value || '').trim().toLowerCase().replace(/^@/, '').replace(/,$/, '');
  if (!v) return;
  if (!/^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/.test(v)) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Enter a valid domain like mygroup.com'; }
    return;
  }
  _esDomains = _esDomains || { core: [], custom: [], all: [] };
  const all = new Set([...(_esDomains.core || []), ...(_esDomains.custom || [])]);
  if (!all.has(v)) {
    _esDomains.custom = [...(_esDomains.custom || []), v];
    _esDomains.all = [...(_esDomains.core || []), ...(_esDomains.custom || [])];
  }
  el.value = '';
  _esRenderDomains();
}

function _esDomainsRemove(dom) {
  if (!_esDomains) return;
  _esDomains.custom = (_esDomains.custom || []).filter(d => d !== dom);
  _esDomains.all = [...(_esDomains.core || []), ...(_esDomains.custom || [])];
  _esRenderDomains();
}

async function _esDomainsSave() {
  const msg = document.getElementById('es-domain-msg');
  if (msg) { msg.style.color = '#6B7280'; msg.textContent = 'Saving…'; }
  const domains = [...((_esDomains && _esDomains.core) || []), ...((_esDomains && _esDomains.custom) || [])];
  try {
    const uid = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
    const r = await fetch(API + '/email-settings/allowed-domains', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ domains: domains, updated_by: uid }),
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    _esDomains = await r.json();
    _esRenderDomains();
    const m2 = document.getElementById('es-domain-msg');
    if (m2) { m2.style.color = '#059669'; m2.textContent = 'Saved — ' + ((_esDomains.all || []).length) + ' domain(s) allowed.'; }
  } catch (e) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
  }
}

// pt.174 — Escalation Recipients: who gets CRM-escalation + security-spike mail.
function _esRenderEscalation() {
  const host = document.getElementById('es-escalation-section');
  if (!host) return;
  const list = (_esState.escalation_recipients || []).join(', ');
  const inp = 'padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px';
  host.innerHTML = `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:18px">
      <h3 style="margin:0 0 4px;font-size:15px;font-weight:700;color:#1E1B2E">🚨 Escalation Recipients</h3>
      <p style="color:#6B7280;font-size:12px;margin:0 0 12px">Exactly who receives <b>CRM escalation</b> and <b>security-spike</b> emails — no permission juggling. When set, this list is used directly; leave blank to auto-use all Admins + CRM heads. <b>Official company addresses only (@nishkajewellery.com / @morickapgroup.com)</b> — anything else is dropped on save.</p>
      <textarea id="es-escalation-input" data-testid="es-escalation-input" rows="3" placeholder="name1@nishkajewellery.com, name2@nishkajewellery.com" style="${inp};width:100%;max-width:640px;box-sizing:border-box;resize:vertical">${list}</textarea>
      <div style="margin-top:10px">
        <button onclick="_esSaveEscalation()" data-testid="es-save-escalation" style="padding:8px 16px;background:#9D174D;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Save Escalation Recipients</button>
        <span id="es-escalation-msg" style="margin-left:10px;font-size:12px"></span>
      </div>
    </div>`;
}

async function _esSaveEscalation() {
  const raw = (document.getElementById('es-escalation-input').value || '');
  const list = raw.split(/[,\n;]+/).map(s => s.trim()).filter(Boolean);
  const bad = list.filter(e => !_esIsOfficial(e));
  const msg = document.getElementById('es-escalation-msg');
  msg.style.color = '#6B7280'; msg.textContent = 'Saving…';
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ escalation_recipients: list, updated_by: (window.currentUser && window.currentUser.employee_id) || '' }),
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json(); _esState = j;
    const kept = (j.escalation_recipients || []);
    document.getElementById('es-escalation-input').value = kept.join(', ');
    msg.style.color = kept.length ? '#059669' : '#B45309';
    msg.textContent = 'Saved — ' + kept.length + ' official recipient(s)' + (bad.length ? (' · ignored ' + bad.length + ' non-company-domain') : '');
  } catch (e) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
}

// Security Alert Mute List — people who should NOT receive screenshot / security-spike
// alert emails (they still keep their normal CRM access). Managed here by employee.
function _esRenderSecurityMute() {
  const host = document.getElementById('es-security-mute-section');
  if (!host) return;
  const muted = (_esState.security_mute_ids || []).map(String);
  const opts = (_esDir.employees || [])
    .filter(e => !muted.includes(String(e.employee_id)))
    .map(e => '<option value="' + e.employee_id + '">' + e.employee_id + ' · ' + (e.name || '') + '</option>')
    .join('');
  const chips = muted.length
    ? muted.map(id =>
        '<span style="display:inline-flex;align-items:center;gap:4px;background:#FEE2E2;color:#991B1B;border:1px solid #FECACA;border-radius:12px;padding:3px 9px;font-size:12px;margin:3px">'
        + '🔕 ' + _esEmpLabel(id)
        + '<span data-testid="es-mute-remove-' + id + '" onclick="_esRemoveMute(\'' + id + '\')" style="cursor:pointer;color:#DC2626;font-weight:700;font-size:15px;line-height:1;padding:0 2px">&times;</span></span>'
      ).join('')
    : '<span style="font-size:12px;color:#9CA3AF;font-style:italic">Nobody muted — all oversight staff receive security alerts.</span>';
  const sel = 'padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px';
  host.innerHTML = `
    <div style="background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:18px">
      <h3 style="margin:0 0 4px;font-size:15px;font-weight:700;color:#1E1B2E">🔕 Security Alert Mute List</h3>
      <p style="color:#6B7280;font-size:12px;margin:0 0 12px">People here will <b>NOT</b> receive <b>screenshot / security-spike</b> alert emails (their normal CRM access is unchanged). Pick a person and click <b>Add</b>, then <b>Save</b>.</p>
      <div id="es-mute-chips" data-testid="es-mute-chips" style="margin-bottom:12px">${chips}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <select id="es-mute-select" data-testid="es-mute-select" style="${sel};min-width:280px">
          <option value="">Select an employee to mute…</option>
          ${opts}
        </select>
        <button onclick="_esAddMute()" data-testid="es-mute-add" style="padding:8px 16px;background:#475569;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Add</button>
        <button onclick="_esSaveMute()" data-testid="es-mute-save" style="padding:8px 16px;background:#9D174D;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600">Save Mute List</button>
        <span id="es-mute-msg" style="font-size:12px"></span>
      </div>
    </div>`;
}

function _esAddMute() {
  const sel = document.getElementById('es-mute-select');
  if (!sel || !sel.value) return;
  _esState.security_mute_ids = (_esState.security_mute_ids || []).map(String);
  if (!_esState.security_mute_ids.includes(String(sel.value))) _esState.security_mute_ids.push(String(sel.value));
  _esRenderSecurityMute();
}
function _esRemoveMute(id) {
  _esState.security_mute_ids = (_esState.security_mute_ids || []).filter(x => String(x) !== String(id));
  _esRenderSecurityMute();
}
async function _esSaveMute() {
  const list = (_esState.security_mute_ids || []).map(String);
  const msg = document.getElementById('es-mute-msg');
  msg.style.color = '#6B7280'; msg.textContent = 'Saving…';
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ security_mute_ids: list, updated_by: (window.currentUser && window.currentUser.employee_id) || '' }),
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    _esState = await r.json();
    _esRenderSecurityMute();
    const n = (_esState.security_mute_ids || []).length;
    const m2 = document.getElementById('es-mute-msg');
    m2.style.color = '#059669'; m2.textContent = 'Saved — ' + n + ' muted';
  } catch (e) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
}

function _esRenderSmtp() {
  const smtp = _esState.smtp || {};
  const host = document.getElementById('es-smtp-section');
  if (!host) return;
  host.innerHTML = `
    <div class="card" style="padding:18px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0;font-size:16px;font-weight:700;color:#0F172A">
          <i class="fas fa-envelope" style="color:#C04365;margin-right:8px"></i>SMTP Credentials
        </h3>
        <span id="es-smtp-state" style="font-size:11px;color:#6B7280">Last saved: ${_esState.updated_at || 'never'}</span>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Host</label>
          <input id="es-smtp-host" data-testid="es-smtp-host" value="${smtp.host||''}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Port</label>
          <input id="es-smtp-port" data-testid="es-smtp-port" type="number" value="${smtp.port||587}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">Username (M365 email)</label>
          <input id="es-smtp-username" data-testid="es-smtp-username" value="${smtp.username||''}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">App Password</label>
          <input id="es-smtp-password" data-testid="es-smtp-password" type="password" placeholder="${smtp.password ? 'saved — leave blank to keep' : 'paste M365 App Password'}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">From Name</label>
          <input id="es-smtp-from-name" value="${smtp.from_name||''}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
        <div>
          <label style="display:block;font-size:11px;color:#6B7280;text-transform:uppercase;font-weight:600;margin-bottom:4px">From Email <span style="text-transform:none;color:#9CA3AF">(blank = same as username)</span></label>
          <input id="es-smtp-from-email" value="${smtp.from_email||''}" style="width:100%;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
        </div>
      </div>

      <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap;align-items:center">
        <button onclick="_esSaveSmtp()" data-testid="es-save-smtp" style="padding:9px 22px;background:#10B981;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:13px">
          <i class="fas fa-save" style="margin-right:6px"></i>Save SMTP
        </button>
        <div style="flex:1;display:flex;gap:8px;align-items:center;min-width:300px">
          <input id="es-test-rcpt" placeholder="recipient for test send" value="${_esState.default_recipient || 'javeed@nishkajewellery.com'}" style="flex:1;padding:8px 10px;border:1px solid #D1D5DB;border-radius:6px;font-size:13px" />
          <button onclick="_esSendTest()" data-testid="es-send-test" style="padding:9px 18px;background:#6366F1;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:13px">
            <i class="fas fa-paper-plane" style="margin-right:6px"></i>Send Test
          </button>
        </div>
      </div>
      <div id="es-smtp-toast" style="margin-top:8px;font-size:12px"></div>
    </div>
  `;
}

function _esHealthBadge(key) {
  const hb = _esHealth[key];
  if (!hb || !hb.last_sent) {
    return '<span data-testid="es-health-' + key + '" style="font-size:10px;color:#9CA3AF;background:#F3F4F6;padding:2px 8px;border-radius:10px;white-space:nowrap">No sends yet</span>';
  }
  const ok = hb.status === 'ok';
  const when = window.fmtDateTimeGST(hb.last_sent);
  return '<span data-testid="es-health-' + key + '" title="' + (hb.recipient || '') + '" style="font-size:10px;font-weight:600;padding:2px 8px;border-radius:10px;white-space:nowrap;background:' + (ok ? '#D1FAE5' : '#FEE2E2') + ';color:' + (ok ? '#065F46' : '#991B1B') + '">'
    + (ok ? '✅' : '❌') + ' Last sent: ' + when + ' → ' + (hb.recipient || '—') + '</span>';
}

function _esSched(key) {
  return (_esState.schedulers || []).find(s => s.key === key);
}

function _esEmpLabel(id) {
  const e = (_esDir.employees || []).find(x => String(x.employee_id) === String(id));
  return e ? (e.employee_id + ' · ' + (e.name || '')) : id;
}

function _esRenderChips(key) {
  const s = _esSched(key);
  if (!s) return;
  const empHost = document.getElementById('es-emp-chips-' + key);
  const roleHost = document.getElementById('es-role-chips-' + key);
  if (empHost) {
    empHost.innerHTML = (s.recipient_employee_ids || []).map(id =>
      '<span style="display:inline-flex;align-items:center;gap:4px;background:#EEF2FF;color:#3730A3;border:1px solid #C7D2FE;border-radius:12px;padding:2px 8px;font-size:11px;margin:2px">'
      + _esEmpLabel(id)
      + '<span data-testid="es-emp-remove-' + key + '-' + id + '" onclick="_esRemoveEmp(\'' + key + '\',\'' + id + '\')" style="cursor:pointer;color:#6366F1;font-weight:700;font-size:14px;line-height:1;padding:0 2px">&times;</span></span>'
    ).join('') || '<span style="font-size:11px;color:#9CA3AF;font-style:italic">No people selected</span>';
  }
  if (roleHost) {
    roleHost.innerHTML = (s.recipient_roles || []).map(role =>
      '<span style="display:inline-flex;align-items:center;gap:4px;background:#FEF3C7;color:#92400E;border:1px solid #FDE68A;border-radius:12px;padding:2px 8px;font-size:11px;margin:2px">'
      + 'All ' + role + 's'
      + '<span data-testid="es-role-remove-' + key + '-' + role + '" onclick="_esRemoveRole(\'' + key + '\',\'' + role + '\')" style="cursor:pointer;color:#D97706;font-weight:700;font-size:14px;line-height:1;padding:0 2px">&times;</span></span>'
    ).join('') || '';
  }
}

function _esAddEmp(key) {
  const sel = document.getElementById('es-emp-select-' + key);
  if (!sel || !sel.value) return;
  const s = _esSched(key);
  s.recipient_employee_ids = s.recipient_employee_ids || [];
  if (!s.recipient_employee_ids.includes(sel.value)) s.recipient_employee_ids.push(sel.value);
  _esRenderChips(key);
}
function _esRemoveEmp(key, id) {
  const s = _esSched(key);
  s.recipient_employee_ids = (s.recipient_employee_ids || []).filter(x => String(x) !== String(id));
  _esRenderChips(key);
}
function _esAddRole(key) {
  const sel = document.getElementById('es-role-select-' + key);
  if (!sel || !sel.value) return;
  const s = _esSched(key);
  s.recipient_roles = s.recipient_roles || [];
  if (!s.recipient_roles.includes(sel.value)) s.recipient_roles.push(sel.value);
  _esRenderChips(key);
}
function _esRemoveRole(key, role) {
  const s = _esSched(key);
  s.recipient_roles = (s.recipient_roles || []).filter(x => x !== role);
  _esRenderChips(key);
}

function _esRenderSchedulers() {
  const host = document.getElementById('es-schedulers-section');
  if (!host) return;
  const inp = 'padding:5px 8px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px';
  const empOpts = '<option value="">— pick a person —</option>' +
    (_esDir.employees || []).map(e => '<option value="' + e.employee_id + '">' + e.employee_id + ' · ' + (e.name || '') + (e.role ? ' (' + e.role + ')' : '') + '</option>').join('');
  const roleOpts = '<option value="">— pick a role —</option>' +
    (_esDir.roles || []).map(r => '<option value="' + r + '">All ' + r + 's</option>').join('');

  let h = `
    <div class="card" style="padding:18px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0;font-size:16px;font-weight:700;color:#0F172A">
          <i class="fas fa-clock" style="color:#C04365;margin-right:8px"></i>Notification Schedules
        </h3>
        <button onclick="_esSaveSchedulers()" data-testid="es-save-schedulers" style="padding:8px 18px;background:#10B981;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:12px">
          <i class="fas fa-save" style="margin-right:6px"></i>Save All Schedules
        </button>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px">
  `;
  (_esState.schedulers || []).forEach((s) => {
    const isReport = (s.key === 'morning_brief' || s.key === 'weekly_radar' || s.key === 'sales_report');
    const daysSet = new Set(s.days_of_week || [0,1,2,3,4,5,6]);
    const daysHtml = ES_DAYS.map((d, idx) => `
      <label style="display:inline-flex;align-items:center;gap:3px;font-size:11px;color:#374151;margin-right:6px;cursor:pointer">
        <input type="checkbox" data-testid="es-day-${s.key}-${idx}" data-sched="${s.key}" data-day="${idx}" ${daysSet.has(idx) ? 'checked' : ''} />
        <span>${d}</span>
      </label>
    `).join('');
    const channels = s.channels || { email: true, whatsapp: false };
    const isManual = !isReport && (s.recipients || []).length === 0;

    const isSalesReport = (s.key === 'sales_report' || s.key === 'monthly_security_report');
    const freq = s.frequency || 'weekly';
    const dom = s.day_of_month || 1;
    const domOpts = Array.from({ length: 31 }, (_, i) => i + 1)
      .map(d => `<option value="${d}" ${dom === d ? 'selected' : ''}>${d}</option>`).join('');
    const freqRow = isSalesReport ? `
      <span style="color:#6B7280;font-weight:600;padding-top:5px">Frequency:</span>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <select id="es-freq-${s.key}" data-testid="es-freq-${s.key}" onchange="_esToggleFreq('${s.key}')" style="${inp}">
          <option value="weekly" ${freq === 'weekly' ? 'selected' : ''}>Weekly (specific days)</option>
          <option value="monthly" ${freq === 'monthly' ? 'selected' : ''}>Monthly (on day N)</option>
        </select>
        <span id="es-dom-wrap-${s.key}" style="display:${freq === 'monthly' ? 'inline-flex' : 'none'};align-items:center;gap:6px;font-size:12px;color:#374151">
          on day
          <select id="es-dom-${s.key}" data-testid="es-dom-${s.key}" style="${inp};width:70px">${domOpts}</select>
          of each month
        </span>
      </div>
    ` : '';

    let body;
    if (s.key === 'sales_report_nudge') {
      // pt.269 — read-receipt nudge: time + days + wording + who counts as "not read"
      const mode = s.nudge_mode || 'not_read';
      body = `
        <div style="display:grid;grid-template-columns:auto 1fr;gap:10px;align-items:start;font-size:12px">
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Nudge time UAE:</span>
          <input id="es-time-${s.key}" data-testid="es-time-${s.key}" type="time" value="${s.fire_time_uae||'19:00'}" style="width:120px;${inp}" />
          <span style="color:#6B7280;font-weight:600;padding-top:3px">Days:</span>
          <div>${daysHtml}</div>
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Who gets nudged:</span>
          <select id="es-nudge-mode-${s.key}" data-testid="es-nudge-mode" style="${inp};max-width:360px">
            <option value="not_read" ${mode === 'not_read' ? 'selected' : ''}>Anyone without a blue ✓✓ read receipt</option>
            <option value="not_delivered" ${mode === 'not_delivered' ? 'selected' : ''}>Only those not even delivered (no ✓✓)</option>
          </select>
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Message:</span>
          <div>
            <textarea id="es-nudge-msg-${s.key}" data-testid="es-nudge-msg" rows="3" style="${inp};width:100%;max-width:620px;font-family:inherit;resize:vertical;text-transform:none">${(s.nudge_message || '').replace(/</g, '&lt;')}</textarea>
            <div style="font-size:10px;color:#9CA3AF;margin-top:3px">Placeholders: <code>{first_name}</code> <code>{name}</code> <code>{report_date}</code>. Sent through the approved <b>nishka_one_alert</b> WhatsApp template. One nudge per leader per day; skips (and says why on the delivery board) while delivery receipts aren't flowing.</div>
          </div>
          <span style="color:#6B7280;font-weight:600">Recipients:</span>
          <div style="font-size:11px;color:#9CA3AF;font-style:italic">Auto: today's Daily Sales WhatsApp recipients still without a read receipt at nudge time.</div>
          <span style="color:#6B7280;font-weight:600;padding-top:5px">21:00 escalation:</span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;font-size:12px;color:#374151">
              <input type="checkbox" id="es-esc-enabled-${s.key}" data-testid="es-esc-enabled" ${s.escalation_enabled !== false ? 'checked' : ''} /> On
            </label>
            <input id="es-esc-time-${s.key}" data-testid="es-esc-time" type="time" value="${s.escalation_time_uae || '21:00'}" style="width:110px;${inp}" />
            <span style="font-size:11px;color:#6B7280">ping employee IDs</span>
            <input id="es-esc-ids-${s.key}" data-testid="es-esc-ids" value="${(s.escalation_ids || ['007']).join(', ')}" placeholder="007" style="${inp};width:160px" />
            <span style="font-size:10px;color:#9CA3AF">WhatsApp to Javeed (#007) with the names still unread after the nudge — only when someone is still unread.</span>
          </div>
        </div>
      `;
    } else if (isReport) {
      body = `
        <div style="display:grid;grid-template-columns:auto 1fr;gap:10px;align-items:start;font-size:12px">
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Fire Time UAE:</span>
          <input id="es-time-${s.key}" data-testid="es-time-${s.key}" type="time" value="${s.fire_time_uae||'09:00'}" style="width:120px;${inp}" />

          ${freqRow}

          <span style="color:#6B7280;font-weight:600">Days:</span>
          <div>${daysHtml}</div>

          <span style="color:#6B7280;font-weight:600;padding-top:3px">Channels:</span>
          <div style="display:flex;gap:16px">
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;font-size:12px;color:#374151">
              <input type="checkbox" data-testid="es-ch-email-${s.key}" id="es-ch-email-${s.key}" ${channels.email ? 'checked' : ''} />
              <i class="fas fa-envelope" style="color:#6366F1"></i> Email
            </label>
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;font-size:12px;color:#374151">
              <input type="checkbox" data-testid="es-ch-whatsapp-${s.key}" id="es-ch-whatsapp-${s.key}" ${channels.whatsapp ? 'checked' : ''} />
              <i class="fab fa-whatsapp" style="color:#25D366"></i> WhatsApp
            </label>
          </div>

          <span style="color:#6B7280;font-weight:600;padding-top:5px">Send to (people / roles):</span>
          <div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
              <select id="es-emp-select-${s.key}" data-testid="es-emp-select-${s.key}" style="${inp};max-width:300px">${empOpts}</select>
              <button onclick="_esAddEmp('${s.key}')" data-testid="es-emp-add-${s.key}" style="padding:5px 12px;background:#6366F1;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px;font-weight:600">+ Person</button>
              <select id="es-role-select-${s.key}" data-testid="es-role-select-${s.key}" style="${inp};max-width:180px">${roleOpts}</select>
              <button onclick="_esAddRole('${s.key}')" data-testid="es-role-add-${s.key}" style="padding:5px 12px;background:#D97706;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px;font-weight:600">+ Role</button>
            </div>
            <div id="es-emp-chips-${s.key}" data-testid="es-emp-chips-${s.key}"></div>
            <div id="es-role-chips-${s.key}" data-testid="es-role-chips-${s.key}"></div>
            <div style="font-size:10px;color:#9CA3AF;margin-top:3px">Email auto-resolves from each person/role. WhatsApp uses their mobile (best-effort) unless you override below.</div>
          </div>

          <span style="color:#6B7280;font-weight:600;padding-top:5px">WhatsApp numbers:</span>
          <input id="es-wa-${s.key}" data-testid="es-wa-${s.key}" value="${(s.whatsapp_recipients||[]).join(', ')}" placeholder="+9715xxxxxxxx, +91xxxxxxxxxx (overrides auto numbers)" style="${inp};width:100%;max-width:500px" />

          <span style="color:#6B7280;font-weight:600;padding-top:5px">Extra emails:</span>
          <input id="es-rcpt-${s.key}" data-testid="es-rcpt-${s.key}" value="${(s.recipients||[]).join(', ')}" placeholder="optional external email1@..., email2@..." style="${inp};width:100%;max-width:500px" />
          ${s.key === 'sales_report' ? `
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Who can send:</span>
          <div data-testid="es-publish-block">
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
              <select id="es-pub-select-${s.key}" data-testid="es-pub-select" style="${inp};max-width:300px">${empOpts}</select>
              <button onclick="_esAddPub()" data-testid="es-pub-add" style="padding:5px 12px;background:#0F766E;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px;font-weight:600">+ Sender</button>
            </div>
            <div id="es-pub-chips" data-testid="es-pub-chips"></div>
            <div style="font-size:10px;color:#9CA3AF;margin-top:3px">These people see the <b>Send Daily Sales Report</b> button and the post-upload dialog. Super Admin is always allowed. Only Super Admin can change this list.</div>
          </div>
          <span style="color:#6B7280;font-weight:600;padding-top:5px">Upload reminder:</span>
          <div style="font-size:11px;color:#374151;display:flex;gap:8px;align-items:center;flex-wrap:wrap" data-testid="es-upload-nudge-block">
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer"><input type="checkbox" id="es-upn-enabled-${s.key}" data-testid="es-upn-enabled" ${s.upload_nudge_enabled !== false ? 'checked' : ''} /> On</label>
            WhatsApp + in-app the uploader if the report isn't sent within
            <input id="es-upn-min-${s.key}" data-testid="es-upn-min" type="number" min="5" max="240" value="${s.upload_nudge_minutes || 30}" style="${inp};width:64px" /> min of the second file
            <button onclick="_esUploadNudgePreview()" data-testid="es-upn-preview" style="padding:3px 10px;background:#0EA5E9;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview</button>
            <span id="es-upn-status" data-testid="es-upn-status" style="color:#6B7280"></span>
          </div>` : ''}
        </div>
        ${s.key === 'sales_report' ? '<div id="es-tick-board" data-testid="es-tick-board" style="margin-top:12px"></div>' : ''}
      `;
    } else {
      body = `
        <div style="display:grid;grid-template-columns:auto 1fr;gap:10px;align-items:center;font-size:12px">
          <span style="color:#6B7280;font-weight:600">Fire Time UAE:</span>
          <input id="es-time-${s.key}" data-testid="es-time-${s.key}" type="time" value="${s.fire_time_uae||'09:00'}" style="width:120px;${inp}" />
          ${freqRow}
          <span style="color:#6B7280;font-weight:600">Days:</span>
          <div>${daysHtml}</div>
          <span style="color:#6B7280;font-weight:600">Recipients:</span>
          ${s.key === 'overstock_alerts'
            ? '<div style="font-size:11px;color:#9CA3AF;font-style:italic">Auto: each active branch\'s <b>Director</b> from Masters → Branches gets their store\'s list; every <b>COO</b> gets the all-stores summary.</div>'
            : s.key === 'template_drift_reminder'
              ? `<div style="font-size:11px;color:#6B7280">Employee IDs <input id="es-reminder-ids-${s.key}" data-testid="es-reminder-ids" value="${(s.reminder_ids || ['107']).join(', ')}" style="${inp};width:140px" /> <span style="color:#9CA3AF">+ everyone with the <b>COO</b> role · WhatsApp + email · stops automatically once the new template is adopted.</span></div>`
              : isManual
            ? '<div style="font-size:11px;color:#9CA3AF;font-style:italic">Auto-resolved at send time (HR/SuperAdmin lookup).</div>'
            : `<input id="es-rcpt-${s.key}" data-testid="es-rcpt-${s.key}" value="${(s.recipients||[]).join(', ')}" placeholder="email1@..., email2@..." style="${inp};width:100%;max-width:500px" />`}
          ${s.key === 'overstock_alerts' ? `
          <span style="color:#6B7280;font-weight:600">Rules:</span>
          <div style="font-size:11px;color:#6B7280;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            last <input id="es-ov-window-${s.key}" data-testid="es-ov-window" type="number" min="7" max="120" value="${s.window_days || 30}" style="${inp};width:64px" /> days ·
            top <input id="es-ov-topn-${s.key}" data-testid="es-ov-topn" type="number" min="1" max="10" value="${s.top_n || 3}" style="${inp};width:56px" /> categories ·
            only when GAP ≤ <input id="es-ov-thr-${s.key}" data-testid="es-ov-thr" type="number" max="0" step="1" value="${s.threshold_gap != null ? s.threshold_gap : -5}" style="${inp};width:64px" /> % ·
            <label style="display:inline-flex;align-items:center;gap:4px;cursor:pointer"><input type="checkbox" id="es-ov-coo-${s.key}" data-testid="es-ov-coo" ${s.coo_summary !== false ? 'checked' : ''} /> COO summary</label>
          </div>` : ''}
        </div>
      `;
    }

    h += `
      <div style="padding:12px;border:1px solid #F0F0F0;border-radius:8px;background:${s.enabled ? '#F9FFFA' : '#FEF2F2'}">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:8px">
          <div style="flex:1">
            <label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer">
              <input type="checkbox" data-testid="es-toggle-${s.key}" id="es-toggle-${s.key}" ${s.enabled ? 'checked' : ''} style="transform:scale(1.2)" />
              <span style="font-weight:700;color:#0F172A;font-size:14px">${s.label || s.key}</span>
              ${s.key === 'morning_brief'
                ? '<button onclick="_esRunMorningBrief()" data-testid="es-run-morning-brief" style="margin-left:8px;padding:3px 10px;background:#F59E0B;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Run Now</button>'
                : ''}
              ${s.key === 'weekly_radar'
                ? '<button onclick="_esRunWeeklyRadar()" data-testid="es-run-weekly-radar" style="margin-left:8px;padding:3px 10px;background:#2563EB;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Run Now</button>'
                : ''}
              ${s.key === 'sales_report'
                ? '<button onclick="_esRunSalesReport()" data-testid="es-run-sales-report" style="margin-left:8px;padding:3px 10px;background:#059669;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Run Now</button><button onclick="_esTestSalesReport()" data-testid="es-test-sales-report" style="margin-left:6px;padding:3px 10px;background:#7C3AED;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Send test to #</button><button onclick="_esCheckRecipients()" data-testid="es-check-recipients" style="margin-left:6px;padding:3px 10px;background:#0EA5E9;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Check recipients</button><button onclick="_esRunDeliveryAudit()" data-testid="es-run-delivery-audit" style="margin-left:6px;padding:3px 10px;background:#DC2626;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Run delivery check</button>'
                : ''}
              ${s.key === 'sales_report_nudge'
                ? '<button onclick="_esNudge(true)" data-testid="es-nudge-preview" style="margin-left:8px;padding:3px 10px;background:#0EA5E9;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview who\'d be nudged</button><button onclick="_esNudge(false)" data-testid="es-nudge-now" style="margin-left:6px;padding:3px 10px;background:#D97706;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Nudge now</button><button onclick="_esEscalation(true)" data-testid="es-esc-preview" style="margin-left:6px;padding:3px 10px;background:#7C3AED;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview escalation</button>'
                : ''}
              ${s.key === 'overstock_alerts'
                ? '<button onclick="_esOverstockPreview()" data-testid="es-overstock-preview" style="margin-left:8px;padding:3px 10px;background:#B42318;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview this Monday\'s alerts</button>'
                : ''}
              ${s.key === 'template_drift_reminder'
                ? '<button onclick="_esTemplateReminderPreview()" data-testid="es-template-reminder-preview" style="margin-left:8px;padding:3px 10px;background:#7C3AED;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview reminder</button>'
                : ''}
              ${s.key === 'document_expiry'
                ? '<button onclick="_esRunDocExpiry()" data-testid="es-run-doc-expiry" style="margin-left:8px;padding:3px 10px;background:#0891B2;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Send test now</button>'
                : ''}
              ${s.key === 'hr_expiry_milestones'
                ? '<button onclick="_esPreviewHrExpiry()" data-testid="es-preview-hr-expiry" style="margin-left:8px;padding:3px 10px;background:#7A1E38;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Preview today</button><button onclick="_esRunHrExpiry()" data-testid="es-run-hr-expiry" style="margin-left:6px;padding:3px 10px;background:#0891B2;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Send now</button>'
                : ''}
            </label>
            <div style="font-size:11px;color:#6B7280;margin-top:3px">${s.description || ''}</div>
          </div>
          ${_esHealthBadge(s.key)}
        </div>
        ${body}
        <div id="es-who-${s.key}" data-testid="es-who-${s.key}" style="margin-top:10px;padding:8px 10px;background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:8px;font-size:11px;color:#475569"><i class="fas fa-users" style="margin-right:6px;color:#0F766E"></i>Who will receive this: <span style="color:#9CA3AF">resolving…</span></div>
      </div>
    `;
  });
  h += `
      </div>
      <div id="es-sched-toast" data-testid="es-save-toast" style="margin-top:8px;font-size:12px"></div>
      <div id="es-recip-status" style="margin-top:8px"></div>
    </div>
  `;
  host.innerHTML = h;
  (_esState.schedulers || []).forEach((s) => {
    if (s.key === 'morning_brief' || s.key === 'weekly_radar' || s.key === 'sales_report') _esRenderChips(s.key);
  });
  _esRenderPubChips();
  _esStartTickBoard();
  _esLoadWho();
}

// ── pt.293 — "Who can send" allow-list (Daily Sales report) ──────────────────
let _esOrigPub = null;
function _esRenderPubChips() {
  const host = document.getElementById('es-pub-chips');
  const s = _esSched('sales_report');
  if (!host || !s) return;
  const ids = (s.publish_manager_ids && s.publish_manager_ids.length) ? s.publish_manager_ids : ['107', '192', '007'];
  s.publish_manager_ids = ids.slice();
  if (_esOrigPub === null) _esOrigPub = ids.slice();
  host.innerHTML = ids.map(id =>
    '<span style="display:inline-flex;align-items:center;gap:4px;background:#ECFDF5;color:#065F46;border:1px solid #A7F3D0;border-radius:12px;padding:2px 8px;font-size:11px;margin:2px" data-testid="es-pub-chip-' + id + '">'
    + _esEmpLabel(id)
    + '<span data-testid="es-pub-remove-' + id + '" onclick="_esRemovePub(\'' + id + '\')" style="cursor:pointer;color:#059669;font-weight:700;font-size:14px;line-height:1;padding:0 2px">&times;</span></span>'
  ).join('') + '<span style="display:inline-flex;align-items:center;background:#F3F4F6;color:#6B7280;border:1px solid #E5E7EB;border-radius:12px;padding:2px 8px;font-size:11px;margin:2px">superadmin · always</span>';
}
function _esAddPub() {
  const sel = document.getElementById('es-pub-select-sales_report');
  const s = _esSched('sales_report');
  if (!sel || !sel.value || !s) return;
  s.publish_manager_ids = s.publish_manager_ids || [];
  if (!s.publish_manager_ids.includes(sel.value)) s.publish_manager_ids.push(sel.value);
  _esRenderPubChips();
}
function _esRemovePub(id) {
  const s = _esSched('sales_report');
  if (!s) return;
  s.publish_manager_ids = (s.publish_manager_ids || []).filter(x => String(x) !== String(id));
  if (!s.publish_manager_ids.length) { alert('At least one sender is required (Super Admin is always allowed anyway).'); s.publish_manager_ids = [String(id)]; }
  _esRenderPubChips();
}
async function _esUploadNudgePreview() {
  const el = document.getElementById('es-upn-status');
  if (el) el.textContent = 'checking…';
  try {
    const r = await fetch(API + '/sales-report/upload-nudge/preview');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    const now = d.status_now || {};
    const who = (d.would_nudge || []).map(p => _esShortName(p.name) + ' (' + p.employee_id + ')').join(', ') || '—';
    const state = now.skipped ? ('Right now: not due — ' + (now.reason || '') + (now.due_at_uae ? (' (due ' + now.due_at_uae + ' UAE)') : '')) : 'Right now: DUE — would ping ' + who;
    if (el) el.innerHTML = '<b>' + state + '</b> · uploader ' + (d.uploader || '—') + (d.second_file_at_uae ? (' · 2nd file ' + d.second_file_at_uae) : '') + ' · would nudge: ' + who + (d.today_log && d.today_log.done ? ' · <span style="color:#059669">nudged today at ' + String(d.today_log.ran_at || '').slice(11, 16) + '</span>' : '');
  } catch (e) { if (el) el.textContent = 'Preview failed: ' + e.message; }
}

// ── pt.293 — "Who will receive this" (resolved by the same code that sends) ──
function _esWhoLine(v) {
  if (!v) return '<span style="color:#9CA3AF">unavailable</span>';
  if (v.error) return '<span style="color:#DC2626">could not resolve: ' + escapeHtmlEs(v.error) + '</span>';
  const ch = (v.channels || []).map(c => c === 'whatsapp' ? '<i class="fab fa-whatsapp" style="color:#25D366"></i> WhatsApp' : c === 'email' ? '<i class="fas fa-envelope" style="color:#6366F1"></i> Email' : '<i class="fas fa-bell" style="color:#F59E0B"></i> In-app').join(' · ');
  const people = (v.people || []).map(p => '<span data-testid="es-who-person-' + p.employee_id + '" style="display:inline-block;background:#fff;border:1px solid #E2E8F0;border-radius:10px;padding:1px 7px;margin:2px 2px 0 0">'
    + '<b>' + escapeHtmlEs(_esShortName(p.name)) + '</b> <span style="color:#94A3B8">' + p.employee_id + '</span>'
    + (p.scope && p.scope !== 'all stores' ? ' <span style="color:#0F766E">· ' + escapeHtmlEs(p.scope) + '</span>' : '')
    + (v.channels && v.channels.includes('whatsapp') && !p.has_phone ? ' <span style="color:#DC2626" title="no mobile number">· no #</span>' : '')
    + '</span>').join('');
  const extras = [].concat((v.extra_emails || []).map(e => '<span style="color:#64748B">' + escapeHtmlEs(e) + '</span>'), (v.extra_phones || []).map(p => '<span style="color:#64748B">' + escapeHtmlEs(p) + '</span>'));
  const esc = (v.escalation || []).length ? '<div style="margin-top:3px;color:#7C3AED">Escalation → ' + v.escalation.map(p => escapeHtmlEs(_esShortName(p.name)) + ' (' + p.employee_id + ')').join(', ') + '</div>' : '';
  const n = (v.people || []).length + extras.length;
  return '<span style="font-weight:700;color:#0F172A">' + n + ' recipient' + (n === 1 ? '' : 's') + '</span>' + (ch ? ' · ' + ch : '') + '<div style="margin-top:4px">' + (people || '') + extras.join(' ') + (n ? '' : '<span style="color:#DC2626">⚠ nobody — this alert will not reach anyone</span>') + '</div>'
    + (v.note ? '<div style="margin-top:3px;color:#94A3B8;font-size:10px">' + escapeHtmlEs(v.note) + '</div>' : '') + esc;
}
let _esWho = null;
async function _esLoadWho() {
  try {
    const r = await fetch(API + '/alert-routing/preview');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    _esWho = (await r.json()).items || {};
  } catch (e) { _esWho = null; }
  document.querySelectorAll('[id^="es-who-"]').forEach(el => {
    const key = el.id.replace('es-who-', '');
    el.innerHTML = '<i class="fas fa-users" style="margin-right:6px;color:#0F766E"></i>Who will receive this: ' + _esWhoLine(_esWho ? _esWho[key] : null);
  });
}

// ── pt.268 — Delivery Tick Board (Daily Sales card) ─────────────────────────
// Live per-leader ✓ / ✓✓ / blue ✓✓ for TODAY's WhatsApp send; auto-refreshes
// every 60 s while the Email Settings page is open.
let _esTickTimer = null;
const _ES_TICK = {
  read:      { glyph: '✓✓', color: '#0EA5E9', label: 'Read' },
  delivered: { glyph: '✓✓', color: '#6B7280', label: 'Delivered' },
  sent:      { glyph: '✓',  color: '#9CA3AF', label: 'Sent' },
  awaiting:  { glyph: '⏳', color: '#D97706', label: 'Awaiting' },
  not_sent:  { glyph: '—',  color: '#9CA3AF', label: 'Not sent' },
  failed:    { glyph: '✗',  color: '#DC2626', label: 'Failed' },
  undelivered: { glyph: '✗', color: '#DC2626', label: 'Undelivered' },
  rejected:  { glyph: '✗',  color: '#DC2626', label: 'Rejected' },
};
function _esStartTickBoard() {
  if (_esTickTimer) { clearInterval(_esTickTimer); _esTickTimer = null; }
  if (!document.getElementById('es-tick-board')) return;
  _esLoadTickBoard();
  _esTickTimer = setInterval(function () {
    if (!document.getElementById('es-tick-board')) { clearInterval(_esTickTimer); _esTickTimer = null; return; }
    _esLoadTickBoard(true);
  }, 60000);
}
function _esTickTime(iso) {
  if (!iso) return '';
  try { return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }); } catch (e) { return ''; }
}
async function _esLoadTickBoard(silent) {
  const box = document.getElementById('es-tick-board');
  if (!box) return;
  if (!silent) box.innerHTML = '<div style="font-size:11px;color:#6B7280">Loading today\'s delivery board…</div>';
  try {
    const r = await fetch(API + '/sales-report/tick-board');
    const d = await r.json();
    if (r.status === 403) { box.innerHTML = ''; return; }
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    box.innerHTML = _esTickBoardHtml(d);
  } catch (e) {
    box.innerHTML = '<div style="font-size:11px;color:#DC2626">Delivery board unavailable: ' + e.message + '</div>';
  }
}
function _esTickBoardHtml(d) {
  const sm = d.summary || {};
  const last = d.showing_last ? d.last_sent : null; // pt.501 — before today's send the board shows the previous report
  const isSent = !!(d.report_sent_at || last);
  const allReached = isSent && sm.total > 0 && sm.reached === sm.total;
  const headBg = !isSent ? '#F1F5F9' : (allReached ? '#ECFDF5' : (sm.failed ? '#FEF2F2' : '#FFFBEB'));
  const headFg = !isSent ? '#475569' : (allReached ? '#065F46' : (sm.failed ? '#991B1B' : '#92400E'));
  let title;
  if (!d.whatsapp_enabled) title = 'WhatsApp channel is OFF — no ticks to show';
  else if (d.sending) title = 'Sending today\'s report now…';
  else if (last) title = 'Report sent ' + (last.sent_label || '') + ' UAE' + (last.sent_by ? ' by ' + last.sent_by : '') + ' · next report (sales of ' + (d.next_report_date || '') + ')' + (d.fire_time_uae ? ' at ' + d.fire_time_uae + ' UAE' : '');
  else if (!d.report_sent_at) title = 'Not sent yet today' + (d.fire_time_uae ? ' · scheduled ' + d.fire_time_uae + ' UAE' : '');
  else title = 'Report sent ' + _esTickTime(d.report_sent_at) + ' UAE' + (d.sent_by ? ' by ' + d.sent_by : '') + (d.send_count > 1 ? ' · ' + d.send_count + ' sends' : '');
  let h = '<div style="border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;background:#fff">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 12px;background:' + headBg + ';color:' + headFg + '">'
    + '<div><div style="font-weight:800;font-size:12px" data-testid="es-tick-title"><i class="fab fa-whatsapp" style="margin-right:6px"></i>Daily Sales delivery · sales of ' + (d.report_date || d.day) + '</div>'
    + '<div style="font-size:11px;margin-top:1px" data-testid="es-tick-subtitle">' + title + '</div></div>'
    + '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;justify-content:flex-end">'
    + _esTickChip('read', sm.read) + _esTickChip('delivered', sm.delivered) + _esTickChip('sent', sm.sent) + _esTickChip('awaiting', sm.awaiting) + _esTickChip('failed', sm.failed)
    + _waProviderSummary(d.rows || [])
    + '<button onclick="_esLoadTickBoard()" data-testid="es-tick-refresh" title="Refresh now (auto every 60 s)" style="padding:3px 8px;border:1px solid #CBD5E1;background:#fff;color:#475569;border-radius:5px;cursor:pointer;font-size:10px;font-weight:600"><i class="fas fa-sync-alt"></i></button>'
    + '</div></div>';
  if (d.whatsapp_enabled && (d.rows || []).length) {
    h += '<div style="display:flex;flex-wrap:wrap;gap:6px;padding:10px 12px" data-testid="es-tick-rows">';
    d.rows.forEach(function (x, i) {
      const t = _ES_TICK[x.tick] || _ES_TICK.sent;
      const isReal = (x.tick === 'read' || x.tick === 'delivered');
      const tip = t.label + (x.at ? ' · ' + _esTickTime(x.at) : '') + (x.error ? ' · ' + x.error : '') + (x.tick === 'sent' && !d.receipts_active ? ' (accepted by Engati — not yet confirmed on the phone)' : '');
      h += '<div data-testid="es-tick-row-' + (x.employee_id || i) + '" title="' + tip.replace(/"/g, '&quot;') + (x.nudged_at ? ' · nudged ' + _esTickTime(x.nudged_at) : '') + (x.provider ? ' · via ' + (x.provider === 'nexus' ? 'e& Nexus (new number)' : x.provider === 'engati' ? 'Engati (old number)' : x.provider) : '') + '" style="display:flex;align-items:center;gap:7px;padding:5px 10px 5px 8px;border:1px solid ' + (isReal ? t.color + '55' : '#E5E7EB') + ';border-radius:999px;background:' + (isReal ? t.color + '12' : '#F9FAFB') + ';font-size:11px">'
        + '<span data-testid="es-tick-glyph-' + (x.employee_id || i) + '" style="font-weight:900;font-size:13px;letter-spacing:-2px;color:' + t.color + ';min-width:20px">' + t.glyph + '</span>'
        + '<span style="font-weight:600;color:#0F172A;white-space:nowrap">' + _esShortName(x.name) + (x.employee_id ? ' <span style="color:#9CA3AF;font-weight:400">#' + x.employee_id + '</span>' : '') + '</span>'
        + (x.at ? '<span style="color:#94A3B8;font-size:10px">' + _esTickTime(x.at) + '</span>' : '')
        + (x.provider ? _waProviderTag(x.provider, x.employee_id || i) : '')
        + (x.nudged_at ? '<span data-testid="es-tick-nudged-' + (x.employee_id || i) + '" title="Read nudge sent ' + _esTickTime(x.nudged_at) + '" style="color:#D97706;font-size:10px;font-weight:700"><i class="fas fa-bell"></i></span>' : '')
        + (d.receipts_active && x.streak > 0 ? '<span data-testid="es-tick-streak-' + (x.employee_id || i) + '" title="' + x.streak + '-day on-time read streak · ' + x.on_time_days + '/' + x.send_days + ' this week" style="color:#EA580C;font-size:10px;font-weight:800">🔥' + x.streak + '</span>' : '')
        + '</div>';
    });
    h += '</div>';
    h += _esTickNudgeLine(d);
    if (!d.receipts_active) {
      h += '<div data-testid="es-tick-webhook-note" style="font-size:10.5px;color:#92400E;background:#FFFBEB;padding:6px 12px;border-top:1px solid #FDE68A">Grey ✓ = accepted by WhatsApp (e&amp; Nexus). Real ✓✓ delivered / <span style="color:#0EA5E9;font-weight:700">✓✓ read</span> ticks appear once e&amp; Nexus switches on message-status updates (delivered / read) for our WhatsApp number — they already send us replies on the same link.</div>';
    }
  }
  h += '</div>';
  return h;
}
// pt.269 — one-line nudge status under the leader pills (+ Nudge now for publish managers)
function _esTickNudgeLine(d) {
  const n = d.nudge || {};
  let txt;
  if (!n.enabled) txt = 'Read nudge is OFF — turn on “Daily Sales Read Nudge” below to remind leaders who haven\'t opened the report by ' + (n.fire_time_uae || '19:00') + '.';
  else if (n.done && n.reason === 'receipts_inactive') txt = 'Read nudge skipped today — delivery receipts aren\'t flowing yet (webhook not wired).';
  else if (n.done) txt = 'Read nudge ran at ' + _esTickTime(n.ran_at) + ' · ' + (n.reason || '') + '.';
  else if (n.nudged_count) txt = n.nudged_count + ' leader(s) nudged manually · scheduled nudge at ' + (n.fire_time_uae || '19:00') + ' UAE.';
  else txt = 'Read nudge scheduled ' + (n.fire_time_uae || '19:00') + ' UAE for anyone still ' + (n.mode === 'not_delivered' ? 'undelivered' : 'unread') + '.';
  const esc = n.escalation || {};
  let escTxt = '';
  if (n.enabled && esc.enabled) {
    if (esc.done && esc.reason === 'all_read') escTxt = ' Escalation ' + esc.time_uae + ': everyone had read — nothing sent.';
    else if (esc.done && esc.reason && esc.reason.indexOf('escalated') === 0) escTxt = ' Escalated ' + esc.unread_count + ' unread to #' + (esc.ids || []).join(', #') + ' at ' + _esTickTime(esc.at) + '.';
    else if (esc.done) escTxt = ' Escalation skipped (' + (esc.reason || '').replace(/_/g, ' ') + ').';
    else escTxt = ' Still-unread names go to #' + (esc.ids || []).join(', #') + ' at ' + (esc.time_uae || '21:00') + '.';
  }
  return '<div data-testid="es-tick-nudge-line" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 12px;border-top:1px solid #F1F5F9;font-size:10.5px;color:' + (n.enabled ? '#475569' : '#9CA3AF') + '">'
    + '<span><i class="fas fa-bell" style="color:#D97706;margin-right:5px"></i>' + txt + '<span data-testid="es-tick-esc-note">' + escTxt + '</span></span>'
    + (n.can_nudge && d.report_sent_at ? '<button onclick="_esNudge(false)" data-testid="es-tick-nudge-now" style="padding:3px 9px;border:1px solid #F59E0B;background:#FFFBEB;color:#92400E;border-radius:5px;cursor:pointer;font-size:10px;font-weight:700">Nudge now</button>' : '')
    + '</div>';
}
function _esTickChip(kind, n) {
  const t = _ES_TICK[kind];
  const dim = !n;
  return '<span data-testid="es-tick-sum-' + kind + '" title="' + t.label + '" style="display:inline-flex;align-items:center;gap:3px;padding:2px 7px;border-radius:999px;font-size:10px;font-weight:700;background:' + (dim ? '#F8FAFC' : t.color + '1A') + ';color:' + (dim ? '#94A3B8' : t.color) + ';border:1px solid ' + (dim ? '#E2E8F0' : t.color + '55') + '">' + t.glyph + ' ' + (n || 0) + '</span>';
}
function _esShortName(n) {
  const parts = String(n || '').trim().split(/\s+/);
  return parts.length > 2 ? parts[0] + ' ' + parts[1] : parts.join(' ');
}

function _esRenderLog(rows) {
  const host = document.getElementById('es-log-section');
  if (!host) return;
  let h = `
    <div class="card" style="padding:18px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0;font-size:16px;font-weight:700;color:#0F172A">
          <i class="fas fa-history" style="color:#C04365;margin-right:8px"></i>Recent Activity Log
          <span style="font-size:11px;color:#9CA3AF;font-weight:400;margin-left:6px">last ${rows.length} sends</span>
        </h3>
        <button onclick="_esLoad()" style="padding:5px 14px;background:transparent;color:#6366F1;border:1px solid #C7D2FE;border-radius:6px;cursor:pointer;font-size:11px;font-weight:600">Refresh</button>
      </div>
      <table style="width:100%;border-collapse:collapse;font-size:12px" data-testid="es-log-table">
        <thead>
          <tr style="background:#F9FAFB;border-bottom:2px solid #E5E7EB">
            <th style="padding:8px;text-align:left;font-size:10px;color:#6B7280;text-transform:uppercase">Sent At</th>
            <th style="padding:8px;text-align:left;font-size:10px;color:#6B7280;text-transform:uppercase">Scheduler</th>
            <th style="padding:8px;text-align:left;font-size:10px;color:#6B7280;text-transform:uppercase">Recipient</th>
            <th style="padding:8px;text-align:left;font-size:10px;color:#6B7280;text-transform:uppercase">Subject</th>
            <th style="padding:8px;text-align:center;font-size:10px;color:#6B7280;text-transform:uppercase">Status</th>
          </tr>
        </thead><tbody>
  `;
  if (rows.length === 0) {
    h += '<tr><td colspan="5" style="padding:18px;text-align:center;color:#9CA3AF">No emails sent yet. Configure SMTP above and try the Send Test button.</td></tr>';
  } else {
    rows.forEach(r => {
      const ok = r.status === 'ok';
      h += `
        <tr style="border-bottom:1px solid #F0F0F0">
          <td style="padding:8px;font-family:monospace;font-size:11px;color:#6B7280">${window.fmtDateTimeGST(r.sent_at||'')}</td>
          <td style="padding:8px">${r.scheduler_key || '—'}</td>
          <td style="padding:8px">${r.recipient || '—'}</td>
          <td style="padding:8px;color:#6B7280">${(r.subject||'').slice(0,60)}</td>
          <td style="padding:8px;text-align:center">
            <span style="display:inline-block;padding:2px 8px;border-radius:10px;font-size:10px;font-weight:700;background:${ok ? '#D1FAE5' : '#FEE2E2'};color:${ok ? '#065F46' : '#991B1B'}">
              ${ok ? 'OK' : 'FAILED'}
            </span>
            ${r.error ? '<div style="font-size:10px;color:#DC2626;margin-top:2px">'+r.error.slice(0,80)+'</div>' : ''}
          </td>
        </tr>`;
    });
  }
  h += '</tbody></table></div>';
  host.innerHTML = h;
}

async function _esSaveSmtp() {
  const t = document.getElementById('es-smtp-toast');
  t.innerHTML = '<span style="color:#6B7280">Saving…</span>';
  const password = document.getElementById('es-smtp-password').value;
  const patch = {
    smtp: {
      host: document.getElementById('es-smtp-host').value.trim(),
      port: parseInt(document.getElementById('es-smtp-port').value, 10) || 587,
      username: document.getElementById('es-smtp-username').value.trim(),
      from_name: document.getElementById('es-smtp-from-name').value.trim(),
      from_email: document.getElementById('es-smtp-from-email').value.trim(),
    },
    updated_by: 'portal',
  };
  if (password) patch.smtp.password = password;
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    t.innerHTML = '<span style="color:#10B981;font-weight:600">SMTP saved.</span>';
    setTimeout(() => _esLoad(), 600);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>';
  }
}

async function _esSendTest() {
  const t = document.getElementById('es-smtp-toast');
  const recipient = document.getElementById('es-test-rcpt').value.trim();
  if (!recipient) { t.innerHTML = '<span style="color:#DC2626">Enter a recipient.</span>'; return; }
  t.innerHTML = '<span style="color:#6B7280">Sending…</span>';
  try {
    const r = await fetch(API + '/email-settings/test-send', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipient }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    t.innerHTML = '<span style="color:#10B981;font-weight:600">Test email sent to ' + recipient + '. Check your inbox.</span>';
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Test failed: ' + e.message + '</span>';
  }
}

async function _esSaveSchedulers() {
  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Saving…</span>';
  const patch = { schedulers: [], updated_by: 'portal' };
  (_esState.schedulers || []).forEach(s => {
    const enabled = document.getElementById('es-toggle-' + s.key).checked;
    const time = document.getElementById('es-time-' + s.key).value;
    const dayBoxes = document.querySelectorAll('input[data-sched="' + s.key + '"]');
    const days = [];
    dayBoxes.forEach(b => { if (b.checked) days.push(parseInt(b.dataset.day, 10)); });
    const rcptInput = document.getElementById('es-rcpt-' + s.key);
    const recipients = rcptInput
      ? rcptInput.value.split(',').map(x => x.trim()).filter(Boolean)
      : (s.recipients || []);

    const row = {
      key: s.key, enabled, fire_time_uae: time,
      days_of_week: days, recipients,
    };
    // pt.269 — read-nudge wording + mode
    const nudgeMsg = document.getElementById('es-nudge-msg-' + s.key);
    const nudgeMode = document.getElementById('es-nudge-mode-' + s.key);
    if (nudgeMsg) row.nudge_message = nudgeMsg.value.trim() || (s.nudge_message || '');
    if (nudgeMode) row.nudge_mode = nudgeMode.value;
    // pt.270 — 21:00 escalation settings
    const escOn = document.getElementById('es-esc-enabled-' + s.key);
    const escTime = document.getElementById('es-esc-time-' + s.key);
    const escIds = document.getElementById('es-esc-ids-' + s.key);
    if (escOn) row.escalation_enabled = escOn.checked;
    if (escTime && escTime.value) row.escalation_time_uae = escTime.value;
    if (escIds) row.escalation_ids = escIds.value.split(',').map(x => x.trim()).filter(Boolean);
    // pt.271 — overstock alert rules + template reminder recipients
    const ovW = document.getElementById('es-ov-window-' + s.key), ovN = document.getElementById('es-ov-topn-' + s.key),
      ovT = document.getElementById('es-ov-thr-' + s.key), ovC = document.getElementById('es-ov-coo-' + s.key);
    if (ovW && ovW.value) row.window_days = Math.max(7, Math.min(120, parseInt(ovW.value, 10) || 30));
    if (ovN && ovN.value) row.top_n = Math.max(1, Math.min(10, parseInt(ovN.value, 10) || 3));
    if (ovT && ovT.value !== '') row.threshold_gap = Math.min(0, parseFloat(ovT.value) || -5);
    if (ovC) row.coo_summary = ovC.checked;
    const remIds = document.getElementById('es-reminder-ids-' + s.key);
    if (remIds) row.reminder_ids = remIds.value.split(',').map(x => x.trim()).filter(Boolean);
    // pt.293 — Daily Sales report: who can send + upload reminder
    if (s.key === 'sales_report') {
      const cur = (s.publish_manager_ids || []).map(String);
      const orig = (_esOrigPub || []).map(String);
      if (cur.length && (cur.length !== orig.length || cur.some(x => !orig.includes(x)))) row.publish_manager_ids = cur;
      const upnOn = document.getElementById('es-upn-enabled-' + s.key);
      const upnMin = document.getElementById('es-upn-min-' + s.key);
      if (upnOn) row.upload_nudge_enabled = upnOn.checked;
      if (upnMin && upnMin.value) row.upload_nudge_minutes = Math.max(5, Math.min(240, parseInt(upnMin.value, 10) || 30));
    }

    // Multi-channel report schedulers carry channels + recipient targeting
    const emailCh = document.getElementById('es-ch-email-' + s.key);
    const waCh = document.getElementById('es-ch-whatsapp-' + s.key);
    if (emailCh || waCh) {
      row.channels = {
        email: emailCh ? emailCh.checked : true,
        whatsapp: waCh ? waCh.checked : false,
      };
      row.recipient_employee_ids = s.recipient_employee_ids || [];
      row.recipient_roles = s.recipient_roles || [];
      const waInput = document.getElementById('es-wa-' + s.key);
      row.whatsapp_recipients = waInput
        ? waInput.value.split(',').map(x => x.trim()).filter(Boolean)
        : (s.whatsapp_recipients || []);
      const freqEl = document.getElementById('es-freq-' + s.key);
      if (freqEl) {
        row.frequency = freqEl.value;
        const domEl = document.getElementById('es-dom-' + s.key);
        row.day_of_month = domEl ? (parseInt(domEl.value, 10) || 1) : (s.day_of_month || 1);
      }
    }
    patch.schedulers.push(row);
  });
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    await _esLoad();
    const t2 = document.getElementById('es-sched-toast');
    if (t2) t2.innerHTML = '<span style="color:#10B981;font-weight:600">✅ All schedules saved.</span>';
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>';
  }
}

async function _esRunMorningBrief() {
  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Triggering Morning Brief send…</span>';
  try {
    const r = await fetch(API + '/email-settings/morning-brief/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    const parts = [];
    if (data.sent > 0) parts.push(data.sent + ' email(s)');
    if (data.whatsapp_sent > 0) parts.push(data.whatsapp_sent + ' WhatsApp');
    if (parts.length) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Morning Brief sent: ' + parts.join(' + ') + '.</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">Nothing sent. Check the activity log below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}

async function _esRunWeeklyRadar() {
  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Building & sending the Weekly Stock Radar…</span>';
  try {
    const r = await fetch(API + '/email-settings/weekly-radar/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    const parts = [];
    if (data.sent > 0) parts.push(data.sent + ' email(s)');
    if (data.whatsapp_sent > 0) parts.push(data.whatsapp_sent + ' WhatsApp');
    if (parts.length) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Weekly Stock Radar sent: ' + parts.join(' + ') + '.</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">Nothing sent. Check the activity log below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}


// pt.261 — HR expiry milestone alerts: preview modal + send now.
async function _esPreviewHrExpiry() {
  const old = document.getElementById('es-hr-expiry-modal'); if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'es-hr-expiry-modal'; ov.setAttribute('data-testid', 'es-hr-expiry-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(860px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;padding:14px 18px;border-bottom:1px solid #F0D4DB"><div><div style="font-weight:800;color:#7A1E38">HR Expiry Milestone Alerts — preview</div><div id="es-hr-expiry-info" data-testid="es-hr-expiry-info" style="font-size:11px;color:#6B7280;margin-top:2px">Loading…</div></div>'
    + '<div style="display:flex;gap:8px"><button onclick="_esRunHrExpiry()" data-testid="es-hr-expiry-send" style="padding:6px 12px;background:#0891B2;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:700">Send now</button><button onclick="document.getElementById(\'es-hr-expiry-modal\').remove()" style="padding:6px 12px;background:#F3F4F6;border:1px solid #D1D5DB;border-radius:6px;cursor:pointer;font-size:12px">Close</button></div></div>'
    + '<div style="overflow:auto;padding:0;background:#F8F5F6;flex:1"><iframe id="es-hr-expiry-frame" data-testid="es-hr-expiry-preview" style="width:100%;height:70vh;border:0;background:#F8F5F6"></iframe></div></div>';
  document.body.appendChild(ov);
  try {
    const r = await fetch(API + '/hr-expiry/preview');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    const info = document.getElementById('es-hr-expiry-info');
    const c = d.counts_by_item || {};
    const parts = Object.keys(c).map(function (k) { return c[k] + ' ' + k; });
    if (info) info.innerHTML = '<b>' + (d.count || 0) + '</b> item(s) due today' + (parts.length ? ' (' + parts.join(', ') + ')' : '')
      + ' · ' + ((d.missing_visit_visa_expiry || []).length) + ' visit-visa staff without an expiry date'
      + ' · to: ' + ((d.recipients || []).join(', ') || '—')
      + ' · schedule: ' + (d.schedule && d.schedule.enabled ? 'daily ' + d.schedule.fire_time_uae + ' UAE' : 'disabled')
      + (d.safety_mode ? ' · <span style="color:#B45309;font-weight:700">preview pod — mails suppressed</span>' : '');
    const fr = document.getElementById('es-hr-expiry-frame'); if (fr) fr.srcdoc = d.html || '';
  } catch (e) {
    const info = document.getElementById('es-hr-expiry-info'); if (info) info.innerHTML = '<span style="color:#DC2626">' + e.message + '</span>';
  }
}
async function _esRunHrExpiry() {
  const t = document.getElementById('es-sched-toast') || document.getElementById('es-hr-expiry-info');
  if (t) t.innerHTML = '<span style="color:#6B7280">Sending HR expiry alerts…</span>';
  try {
    const r = await fetch(API + '/hr-expiry/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    let msg;
    if (data.sent > 0) msg = '<span style="color:#10B981;font-weight:600">Sent to ' + data.sent + ' recipient(s): ' + data.items + ' item(s). ' + (data.logged || 0) + ' milestone(s) marked as alerted.</span>';
    else if (data.status === 'suppressed') msg = '<span style="color:#F59E0B;font-weight:600">Preview environment — suppressed. Live it would send ' + data.items + ' item(s) to: ' + ((data.recipients || []).join(', ') || '—') + '. Nothing was marked as alerted.</span>';
    else if (data.skipped) msg = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    else msg = '<span style="color:#DC2626">Not sent: ' + (data.error || 'check SMTP / recipients') + '</span>';
    if (t) t.innerHTML = msg;
    const info = document.getElementById('es-hr-expiry-info'); if (info && info !== t) info.innerHTML = msg;
  } catch (e) {
    if (t) t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}

async function _esRunDocExpiry() {
  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Building & sending the Document Expiry digest…</span>';
  try {
    const r = await fetch(API + '/doc-expiry/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    const parts = [];
    if (data.sent > 0) parts.push(data.sent + ' email(s)');
    if (data.whatsapp_sent > 0) parts.push(data.whatsapp_sent + ' WhatsApp');
    const suppressed = (data.failures || []).some(f => ((f.error || '').indexOf('safety_mode') >= 0));
    if (parts.length) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Document Expiry digest sent: ' + parts.join(' + ') + '.</span>';
    } else if (suppressed) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Preview environment — suppressed. On the live site it would send to: ' + ((data.recipients || []).join(', ') || '—') + ((data.phones && data.phones.length) ? ' + ' + data.phones.length + ' WhatsApp' : '') + '. Set recipients & enable, then Save.</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + ' — set recipients & enable this card, then Save and retry.</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">Nothing sent. Check recipients/config below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}

async function _esRunSalesReport() {  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Building & sending the Daily Sales Report…</span>';
  try {
    const r = await fetch(API + '/email-settings/sales-report/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    const parts = [];
    if (data.sent > 0) parts.push(data.sent + ' email(s)');
    if (data.whatsapp_sent > 0) parts.push(data.whatsapp_sent + ' WhatsApp');
    if (parts.length) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Sales Report sent: ' + parts.join(' + ') + ' (for ' + (data.day || 'yesterday') + ').</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">Nothing sent. Check the activity log below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}

async function _esTestSalesReport() {
  const num = prompt('Send a TEST Daily Sales Report to which WhatsApp number? Include country code (e.g. +971509276916). You can also enter an employee ID.');
  if (!num || !num.trim()) return;
  const v = num.trim();
  const t = document.getElementById('es-sched-toast');
  const isEmp = /^[0-9]{1,4}$/.test(v);
  const payload = isEmp ? { employee_id: v } : { phone: v };
  t.innerHTML = '<span style="color:#6B7280">Sending test Daily Sales Report to ' + v + '…</span>';
  try {
    const r = await fetch(API + '/sales-report/test-send', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    // Show WHICH branches the test report covered so you can confirm the right
    // store was targeted before the real WhatsApp goes out.
    const scopeChip = data.scope
      ? ' <span style="display:inline-block;margin-left:6px;padding:1px 8px;border-radius:10px;background:#EEF2FF;color:#4338CA;font-weight:700;font-size:11px">Scope: ' + data.scope + '</span>'
      : '';
    if (data.suppressed) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">' + (data.message || 'Suppressed in preview.') + '</span>' + scopeChip;
    } else if (data.ok) {
      const who = data.name ? (data.name + ' (' + data.phone + ')') : data.phone;
      t.innerHTML = '<span style="color:#10B981;font-weight:600">✔ Test report sent to ' + who + ' — check the Activity Log below for the OK row.</span>' + scopeChip;
    } else {
      t.innerHTML = '<span style="color:#DC2626">Test failed: ' + (data.error || 'unknown') + '</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Test failed: ' + e.message + '</span>';
  }
}

function _esDeliveryBadge(st) {
  var map = {
    read:      ['✓✓ Read',       '#2563EB'],
    delivered: ['✓✓ Delivered',  '#059669'],
    sent:      ['✓ Sent (accepted)', '#6B7280'],
    awaiting:  ['⏳ Awaiting receipt', '#B45309'],
    failed:    ['✗ Failed',      '#DC2626'],
    undelivered: ['✗ Not delivered', '#DC2626'],
    rejected:  ['✗ Rejected',    '#DC2626'],
    not_sent:  ['—',             '#9CA3AF'],
  };
  var m = map[st] || [st || '—', '#6B7280'];
  return '<span style="color:' + m[1] + ';font-weight:600">' + m[0] + '</span>';
}

async function _esCheckRecipients() {
  const box = document.getElementById('es-recip-status');
  if (!box) return;
  box.innerHTML = '<span style="color:#6B7280;font-size:12px">Loading recipient delivery status…</span>';
  try {
    const r = await fetch(API + '/sales-report/recipients-status');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (!d.whatsapp_enabled) {
      box.innerHTML = '<div style="font-size:12px;color:#B45309">WhatsApp channel is OFF for the Daily Sales Report — turn it on above to track WhatsApp delivery.</div>';
      return;
    }
    let rows = (d.recipients || []).filter(function (x) { return x.whatsapp_target; });
    let h = '<div style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">';
    h += '<div style="font-weight:700;color:#0F172A;font-size:12px;margin-bottom:6px">WhatsApp recipient delivery (' + rows.length + ')</div>';
    var lastCb = d.webhook_last_callback;
    var cbLine = lastCb
      ? ('Last callback: <b>' + fmtDateTime(lastCb.received_at) + '</b>' + (lastCb.test ? ' (self-test)' : '') + (lastCb.token_ok === false ? ' <span style="color:#DC2626">— rejected: wrong token</span>' : (lastCb.parsed ? ' — parsed ' + lastCb.parsed + ' status(es)' : ' <span style="color:#DC2626">— payload not recognised (see inbox)</span>')))
      : 'Last callback: <b>never</b> — e&amp; Nexus has not called this URL yet.';
    if (!d.delivery_receipts_active) {
      var steps = (d.webhook_setup_steps || []).map(function (st, i) { return '<li style="margin:2px 0">' + st + '</li>'; }).join('');
      h += '<div data-testid="es-webhook-setup" style="font-size:11px;color:#92400E;background:#FEF3C7;border-radius:6px;padding:8px 10px;margin-bottom:8px">'
        + '<div style="font-weight:700;margin-bottom:4px">⚠ True ✓✓ delivered / read ticks are <b>not flowing yet</b></div>'
        + '"Sent (accepted)" only means Engati accepted the broadcast — not that it reached the phone. Wire the status webhook once and every leader below gets real ticks:'
        + '<ol style="margin:6px 0 6px 18px;padding:0">' + steps + '</ol>'
        + '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><code data-testid="es-webhook-url" style="flex:1;font-size:10px;word-break:break-all;color:#374151;background:#fff;padding:4px 6px;border-radius:4px">' + (d.delivery_webhook_url || '(set PUBLIC_BASE_URL on the server)') + '</code>'
        + '<button onclick="_esCopyWebhookUrl()" data-testid="es-copy-webhook-url" style="padding:3px 10px;background:#0F172A;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Copy URL</button></div>'
        + '<div data-testid="es-webhook-last-callback" style="margin-top:6px;color:#78350F">' + cbLine + '</div>'
        + '<div style="display:flex;gap:6px;margin-top:6px;flex-wrap:wrap">'
        + '<button onclick="_esWebhookSelftest()" data-testid="es-webhook-selftest" style="padding:3px 10px;background:#0EA5E9;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">Test webhook</button>'
        + '<button onclick="_esWebhookInbox()" data-testid="es-webhook-inbox-btn" style="padding:3px 10px;background:#6B7280;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">View inbox</button>'
        + '<span id="es-webhook-test-result" data-testid="es-webhook-test-result" style="font-size:11px"></span></div>'
        + '<div id="es-webhook-inbox" style="margin-top:6px"></div></div>';
    } else {
      h += '<div data-testid="es-webhook-live" style="font-size:11px;color:#065F46;background:#ECFDF5;border-radius:6px;padding:6px 8px;margin-bottom:8px">✓ Delivery receipts are flowing (' + d.receipts_total + ' real callback' + (d.receipts_total === 1 ? '' : 's') + ' in 30 days · last ' + (d.last_real_receipt_at ? fmtDateTime(d.last_real_receipt_at) : '—') + '). ' + cbLine
        + ' <button onclick="_esWebhookInbox()" data-testid="es-webhook-inbox-btn" style="margin-left:6px;padding:2px 8px;background:#6B7280;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:10px;font-weight:600">View inbox</button><div id="es-webhook-inbox" style="margin-top:6px"></div></div>';
    }
    h += '<table style="width:100%;border-collapse:collapse;font-size:11px" data-testid="es-recipients-table">'
      + '<tr style="background:#0F172A;color:#fff"><th style="padding:5px 8px;text-align:left">Name</th>'
      + '<th style="padding:5px 8px;text-align:left">Number</th>'
      + '<th style="padding:5px 8px;text-align:left">Scope</th>'
      + '<th style="padding:5px 8px;text-align:left">Last send</th>'
      + '<th style="padding:5px 8px;text-align:left">Delivery</th></tr>';
    rows.forEach(function (x, i) {
      var bg = i % 2 ? '#F9FAFB' : '#fff';
      var last = x.last_send_status ? (x.last_send_status === 'ok' ? '<span style="color:#059669">accepted</span>' : '<span style="color:#DC2626">' + x.last_send_status + '</span>') : '<span style="color:#9CA3AF">never</span>';
      var num = (x.phone_masked || '—') + (x.phone_valid ? '' : ' <span style="color:#DC2626">(invalid)</span>');
      h += '<tr style="background:' + bg + '"><td style="padding:5px 8px">' + (x.name || '') + (x.employee_id ? ' <span style="color:#9CA3AF">#' + x.employee_id + '</span>' : '') + '</td>'
        + '<td style="padding:5px 8px;font-family:monospace">' + num + '</td>'
        + '<td style="padding:5px 8px">' + (x.scope || '') + '</td>'
        + '<td style="padding:5px 8px">' + last + '</td>'
        + '<td style="padding:5px 8px">' + _esDeliveryBadge(x.delivery_status) + (x.delivery_error ? ' <span style="color:#DC2626">(' + x.delivery_error + ')</span>' : '') + '</td></tr>';
    });
    h += '</table>';
    // Delivery-alert config — who to ping if a report isn't delivered.
    var da = d.delivery_alert || { enabled: true, ids: ['007'], offset_min: 45 };
    h += '<div style="margin-top:10px;border-top:1px solid #E5E7EB;padding-top:8px">'
      + '<div style="font-size:11px;font-weight:700;color:#0F172A;margin-bottom:4px">⚠ Not-delivered alert</div>'
      + '<div style="font-size:11px;color:#6B7280;margin-bottom:6px">If anyone above hasn\'t confirmed delivery this many minutes after the report goes out, Nishka pings the people below (once/day, WhatsApp + email).</div>'
      + '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">'
      + '<label style="font-size:11px;color:#374151"><input type="checkbox" id="es-da-enabled" data-testid="es-da-enabled" ' + (da.enabled ? 'checked' : '') + '> Enabled</label>'
      + '<span style="font-size:11px;color:#374151">Alert employee IDs: <input id="es-da-ids" data-testid="es-da-ids" value="' + (da.ids || []).join(', ') + '" placeholder="e.g. 007, 006" style="width:130px;padding:3px 6px;font-size:11px;border:1px solid #D1D5DB;border-radius:4px"></span>'
      + '<span style="font-size:11px;color:#374151">Check after <input id="es-da-offset" data-testid="es-da-offset" type="number" min="5" max="600" value="' + (da.offset_min || 45) + '" style="width:56px;padding:3px 6px;font-size:11px;border:1px solid #D1D5DB;border-radius:4px"> min</span>'
      + '<button onclick="_esSaveDeliveryAlert()" data-testid="es-save-delivery-alert" style="padding:3px 12px;background:#0F172A;color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:11px;font-weight:600">Save</button>'
      + '<span id="es-da-savemsg" style="font-size:11px"></span>'
      + '</div></div>';
    h += '</div>';
    box.innerHTML = h;
  } catch (e) {
    box.innerHTML = '<span style="color:#DC2626;font-size:12px">Could not load recipient status: ' + e.message + '</span>';
  }
}

// pt.267 — webhook wiring helpers
function _esCopyWebhookUrl() {
  var el = document.querySelector('[data-testid="es-webhook-url"]');
  var txt = el ? el.textContent.trim() : '';
  if (!txt || txt.indexOf('http') !== 0) { alert('The server has no PUBLIC_BASE_URL set — cannot build the webhook URL.'); return; }
  (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(function () { alert('Webhook URL copied — it is the callback URL of our WhatsApp number on e& Nexus; ask e& Nexus to send message-status (delivered / read) updates to it.'); })
    .catch(function () { prompt('Copy this webhook URL:', txt); });
}
async function _esWebhookSelftest() {
  var out = document.getElementById('es-webhook-test-result');
  if (out) out.innerHTML = '<span style="color:#6B7280">Testing…</span>';
  try {
    var r = await fetch(API + '/whatsapp/engati/webhook-selftest', { method: 'POST' });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (out) out.innerHTML = '<span style="color:' + (d.success ? '#059669' : '#DC2626') + ';font-weight:600">' + (d.success ? '✓ ' : '✗ ') + d.message + '</span>';
    _esWebhookInbox();
  } catch (e) { if (out) out.innerHTML = '<span style="color:#DC2626">Test failed: ' + e.message + '</span>'; }
}
async function _esWebhookInbox() {
  var box = document.getElementById('es-webhook-inbox');
  if (!box) return;
  box.innerHTML = '<span style="color:#6B7280">Loading inbox…</span>';
  try {
    var r = await fetch(API + '/whatsapp/engati/webhook-inbox?limit=10');
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (!d.rows || !d.rows.length) { box.innerHTML = '<div data-testid="es-webhook-inbox-empty" style="color:#6B7280">Inbox empty — no callback has reached this server yet.</div>'; return; }
    var h = '<table data-testid="es-webhook-inbox-table" style="width:100%;border-collapse:collapse;font-size:10.5px;background:#fff"><tr style="background:#374151;color:#fff"><th style="padding:3px 6px;text-align:left">Received</th><th style="padding:3px 6px;text-align:left">From</th><th style="padding:3px 6px;text-align:left">Token</th><th style="padding:3px 6px;text-align:left">Parsed</th><th style="padding:3px 6px;text-align:left">Statuses</th></tr>';
    d.rows.forEach(function (x, i) {
      h += '<tr style="background:' + (i % 2 ? '#F9FAFB' : '#fff') + '"><td style="padding:3px 6px;white-space:nowrap">' + fmtDateTime(x.received_at) + (x.test ? ' <span style="color:#0EA5E9">(test)</span>' : '') + '</td>'
        + '<td style="padding:3px 6px;font-family:monospace">' + (x.ip || '') + '</td>'
        + '<td style="padding:3px 6px;color:' + (x.token_ok ? '#059669' : '#DC2626') + '">' + (x.token_ok ? 'ok' : 'rejected') + '</td>'
        + '<td style="padding:3px 6px">' + (x.parsed || 0) + '</td>'
        + '<td style="padding:3px 6px">' + ((x.statuses || []).map(function (st) { return st.phone + ' ' + st.status; }).join(', ') || '<span style="color:#DC2626">not recognised</span>') + '</td></tr>';
    });
    h += '</table>';
    box.innerHTML = h;
  } catch (e) { box.innerHTML = '<span style="color:#DC2626">' + e.message + '</span>'; }
}

async function _esRunDeliveryAudit() {
  const box = document.getElementById('es-recip-status');
  if (box) box.innerHTML = '<span style="color:#6B7280;font-size:12px">Running delivery check…</span>';
  try {
    const r = await fetch(API + '/sales-report/delivery-audit', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ force: true }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">';
    if (d.receipts_active === false) {
      h += '<div style="font-size:12px;color:#B45309;background:#FEF3C7;border-radius:6px;padding:8px">⚠ ' + (d.note || 'Delivery receipts not flowing yet.') + '</div>';
    } else if ((d.flagged || []).length === 0) {
      h += '<div style="font-size:12px;color:#059669;font-weight:600">✓ ' + (d.note || 'All WhatsApp recipients confirmed delivered/read.') + '</div>';
    } else {
      h += '<div style="font-size:12px;color:#B91C1C;font-weight:700;margin-bottom:6px">⚠ ' + d.flagged.length + ' recipient(s) have NOT received today\'s report:</div>';
      h += '<ul style="margin:0 0 8px;padding-left:18px;font-size:12px">';
      d.flagged.forEach(function (f) {
        h += '<li>' + f.name + (f.employee_id ? ' <span style="color:#9CA3AF">#' + f.employee_id + '</span>' : '') + ' — ' + f.phone_masked + ' · <span style="color:#B45309">' + f.status + '</span></li>';
      });
      h += '</ul>';
      var who = (d.alert_recipients || []).join(', ') || '(no alert recipients configured)';
      if (d.suppressed) {
        h += '<div style="font-size:11px;color:#B45309">Preview mode: the alert to <b>' + who + '</b> is suppressed here. On production it is sent via WhatsApp + email.</div>';
      } else if (d.alerted) {
        h += '<div style="font-size:11px;color:#059669">✔ Alert sent to ' + who + '.</div>';
      } else {
        h += '<div style="font-size:11px;color:#DC2626">Could not send the alert to ' + who + ' — check their number/email.</div>';
      }
    }
    h += '</div>';
    box.innerHTML = h;
  } catch (e) {
    if (box) box.innerHTML = '<span style="color:#DC2626;font-size:12px">Delivery check failed: ' + e.message + '</span>';
  }
}

// pt.269 — read-receipt nudge: preview (dry run) or send now. Renders into the
// recipients status box below the scheduler cards and refreshes the tick board.
async function _esNudge(dryRun) {
  const box = document.getElementById('es-recip-status');
  if (!dryRun && !window.confirm('Send the read nudge NOW to every Daily Sales recipient still without a read receipt?\n\n(Leaders already nudged today are skipped.)')) return;
  if (box) box.innerHTML = '<span style="color:#6B7280;font-size:12px">' + (dryRun ? 'Checking who would be nudged…' : 'Sending nudges…') + '</span>';
  try {
    const r = await fetch(API + '/sales-report/nudge-now', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dry_run: !!dryRun }) });
    const d = await r.json();
    if (!r.ok) throw new Error((d.detail && d.detail.message) || d.detail || 'HTTP ' + r.status);
    let h = '<div data-testid="es-nudge-result" style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">';
    if (d.skipped) {
      const why = { receipts_inactive: 'Delivery receipts aren\'t flowing yet, so we can\'t tell who has read the report.', report_not_sent: 'Today\'s Daily Sales report hasn\'t gone out yet.', whatsapp_off: 'The Daily Sales WhatsApp channel is off.' }[d.reason] || (d.note || d.reason);
      h += '<div style="font-size:12px;color:#B45309;background:#FEF3C7;border-radius:6px;padding:8px">⚠ Nudge skipped — ' + why + (d.note && d.reason === 'receipts_inactive' ? ' <span style="color:#92400E">It starts working automatically once e&amp; Nexus sends delivered / read updates for our WhatsApp number.</span>' : '') + '</div>';
    } else {
      const list = dryRun ? (d.would_nudge || []) : (d.nudged || []);
      h += '<div style="font-size:12px;font-weight:700;color:#0F172A;margin-bottom:6px">' + (dryRun ? ('Would nudge ' + list.length + ' leader(s)') : ((d.suppressed ? 'Preview mode — ' : '') + 'Nudged ' + (d.nudged_count || 0) + ' leader(s)')) + ' · report for ' + (d.report_date || '') + '</div>';
      if (list.length) {
        h += '<ul style="margin:0 0 8px;padding-left:18px;font-size:12px">';
        list.forEach(function (x) {
          h += '<li>' + x.name + (x.employee_id ? ' <span style="color:#9CA3AF">#' + x.employee_id + '</span>' : '') + ' — ' + (x.phone_masked || '') + ' · <span style="color:#B45309">' + (x.tick || x.status_before || '') + '</span>'
            + (!dryRun ? (x.success ? ' <span style="color:#059669">✔ sent</span>' : x.suppressed ? ' <span style="color:#B45309">suppressed (preview pod)</span>' : ' <span style="color:#DC2626">✗ ' + (x.error || 'failed') + '</span>') : '') + '</li>';
        });
        h += '</ul>';
        if (dryRun && list[0] && list[0].message) h += '<div style="font-size:11px;color:#475569;background:#F8FAFC;border-radius:6px;padding:8px;margin-bottom:6px"><b>Message preview:</b> ' + list[0].message.replace(/</g, '&lt;') + '</div>';
      }
      if ((d.skipped_already_nudged || []).length) h += '<div style="font-size:11px;color:#6B7280">Already nudged today (skipped): ' + d.skipped_already_nudged.map(function (x) { return x.name; }).join(', ') + '</div>';
      if ((d.up_to_date || []).length) h += '<div style="font-size:11px;color:#059669">Already read/delivered — no nudge: ' + d.up_to_date.map(function (x) { return x.name + ' (' + x.tick + ')'; }).join(', ') + '</div>';
      if (!list.length && !(d.skipped_already_nudged || []).length) h += '<div style="font-size:12px;color:#059669;font-weight:600">✓ Everyone has already read the report — nobody to nudge.</div>';
    }
    h += '</div>';
    if (box) box.innerHTML = h;
    if (!dryRun) _esLoadTickBoard(true);
  } catch (e) {
    if (box) box.innerHTML = '<span style="color:#DC2626;font-size:12px">Nudge failed: ' + e.message + '</span>';
  }
}

// pt.270 — 21:00 escalation preview / run (dry run shows the exact message + who gets it)
async function _esEscalation(dryRun) {
  const box = document.getElementById('es-recip-status');
  if (!dryRun && !window.confirm('Send the unread escalation to Tariq / Javeed NOW?')) return;
  if (box) box.innerHTML = '<span style="color:#6B7280;font-size:12px">' + (dryRun ? 'Checking who is still unread…' : 'Sending escalation…') + '</span>';
  try {
    const r = await fetch(API + '/sales-report/nudge-escalation-now', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dry_run: !!dryRun }) });
    const d = await r.json();
    if (!r.ok) throw new Error((d.detail && d.detail.message) || d.detail || 'HTTP ' + r.status);
    let h = '<div data-testid="es-esc-result" style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">';
    if (d.skipped) {
      const why = { receipts_inactive: 'Delivery receipts aren\'t flowing yet, so we can\'t tell who has read the report.', report_not_sent: 'Today\'s Daily Sales report hasn\'t gone out yet.', nudge_not_run: 'The 19:00 nudge hasn\'t run today — the escalation only follows a nudge.', all_read: 'Everyone has read today\'s report — nothing to escalate. 🎉' }[d.reason] || (d.note || d.reason);
      h += '<div style="font-size:12px;color:' + (d.reason === 'all_read' ? '#059669' : '#B45309') + ';background:' + (d.reason === 'all_read' ? '#ECFDF5' : '#FEF3C7') + ';border-radius:6px;padding:8px">' + (d.reason === 'all_read' ? '✓ ' : '⚠ Escalation skipped — ') + why + '</div>';
    } else {
      const who = (d.targets || d.results || []).map(function (t) { return t.name + (t.employee_id ? ' #' + t.employee_id : ''); }).join(', ') || '(no escalation recipients)';
      h += '<div style="font-size:12px;font-weight:700;color:#0F172A;margin-bottom:6px">' + (dryRun ? 'Would escalate ' : (d.suppressed ? 'Preview mode — escalation for ' : 'Escalated ')) + (d.unread || []).length + ' unread leader(s) → ' + who + '</div>';
      h += '<div style="font-size:11px;color:#475569;background:#F8FAFC;border-radius:6px;padding:8px;margin-bottom:6px"><b>Message:</b> ' + String(d.message || '').replace(/</g, '&lt;') + '</div>';
      if (!dryRun) (d.results || []).forEach(function (x) { h += '<div style="font-size:11px">' + x.name + ': ' + (x.success ? '<span style="color:#059669">✔ sent</span>' : x.suppressed ? '<span style="color:#B45309">suppressed (preview pod)</span>' : '<span style="color:#DC2626">✗ ' + (x.error || 'failed') + '</span>') + '</div>'; });
    }
    h += '</div>';
    if (box) box.innerHTML = h;
    if (!dryRun) _esLoadTickBoard(true);
  } catch (e) {
    if (box) box.innerHTML = '<span style="color:#DC2626;font-size:12px">Escalation failed: ' + e.message + '</span>';
  }
}

// pt.271 — Monday overstock alerts preview (per-branch director messages + COO summary)
async function _esOverstockPreview() {
  const box = document.getElementById('es-recip-status');
  if (box) box.innerHTML = '<span style="color:#6B7280;font-size:12px">Building this Monday\'s overstock alerts from the Stock Turn figures…</span>';
  try {
    const r = await fetch(API + '/overstock-alerts/preview');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div data-testid="es-overstock-result" style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">'
      + '<div style="font-size:12px;font-weight:700;color:#0F172A;margin-bottom:6px">Overstock alerts · ' + d.period + ' · GAP ≤ ' + d.threshold + '% · top ' + d.top_n + (d.enabled ? '' : ' · <span style="color:#B45309">scheduler OFF — preview only</span>') + '</div>';
    (d.branches || []).forEach(function (b) {
      h += '<div data-testid="es-overstock-branch-' + b.branch + '" style="border-top:1px solid #F1F5F9;padding:6px 0">'
        + '<div style="font-size:12px;font-weight:700;color:#0F172A">' + b.branch + ' <span style="color:#6B7280;font-weight:400">→ ' + (b.director ? (b.director + ' #' + b.director_id) : '<span style="color:#DC2626">no director assigned</span>') + (b.has_director === false && b.director ? ' <span style="color:#DC2626">(no mobile)</span>' : '') + '</span></div>'
        + (b.message ? '<pre style="margin:4px 0 0;font-size:11px;color:#374151;white-space:pre-wrap;font-family:inherit;background:#F8FAFC;border-radius:6px;padding:6px 8px">' + b.message.replace(/</g, '&lt;') + '</pre>' : '<div style="font-size:11px;color:#059669">✓ nothing overstocked beyond the threshold — no message</div>')
        + '</div>';
    });
    if (d.summary) h += '<div style="border-top:1px solid #F1F5F9;padding:6px 0"><div style="font-size:12px;font-weight:700;color:#0F172A">COO summary → ' + (d.coo_recipients || []).map(function (u) { return '#' + u.employee_id; }).join(', ') + '</div><pre style="margin:4px 0 0;font-size:11px;color:#374151;white-space:pre-wrap;font-family:inherit;background:#F8FAFC;border-radius:6px;padding:6px 8px">' + d.summary.replace(/</g, '&lt;') + '</pre></div>';
    if (d.this_week) h += '<div style="font-size:11px;color:#6B7280;margin-top:4px">This week: ran ' + _esTickTime(d.this_week.ran_at) + ' · ' + (d.this_week.sent || 0) + ' message(s)' + (d.this_week.done ? '' : ' (manual)') + '</div>';
    h += '</div>';
    if (box) box.innerHTML = h;
  } catch (e) {
    if (box) box.innerHTML = '<span style="color:#DC2626;font-size:12px">Preview failed: ' + e.message + '</span>';
  }
}

// pt.271 — six-store template reminder preview (state + wording + who gets it)
async function _esTemplateReminderPreview() {
  const box = document.getElementById('es-recip-status');
  if (box) box.innerHTML = '<span style="color:#6B7280;font-size:12px">Checking the WhatsApp template status…</span>';
  try {
    const r = await fetch(API + '/walk-ins/daily-summary/template-reminder/run-now', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dry_run: true }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div data-testid="es-template-reminder-result" style="border:1px solid #E5E7EB;border-radius:8px;padding:10px;background:#fff">';
    if (d.skipped && d.reason === 'resolved') h += '<div style="font-size:12px;color:#059669;font-weight:700">✓ ' + d.note + '</div>';
    else if (d.skipped) h += '<div style="font-size:12px;color:#B45309">Skipped — ' + (d.note || d.reason) + '</div>';
    else {
      const col = { missing: '#B91C1C', pending: '#B45309', ready: '#059669' }[d.state] || '#374151';
      h += '<div style="font-size:12px;font-weight:700;color:' + col + '">' + (d.subject || '') + '</div>'
        + '<pre style="margin:6px 0;font-size:11px;color:#374151;white-space:pre-wrap;font-family:inherit;background:#F8FAFC;border-radius:6px;padding:6px 8px">' + String(d.message || '').replace(/</g, '&lt;') + '</pre>';
    }
    h += '<div style="font-size:11px;color:#6B7280">Recipients: ' + (d.recipients || []).map(function (u) { return u.name + ' #' + u.employee_id; }).join(', ') + '</div></div>';
    if (box) box.innerHTML = h;
  } catch (e) {
    if (box) box.innerHTML = '<span style="color:#DC2626;font-size:12px">Preview failed: ' + e.message + '</span>';
  }
}

async function _esSaveDeliveryAlert() {
  const msg = document.getElementById('es-da-savemsg');
  const enabled = document.getElementById('es-da-enabled').checked;
  const ids = (document.getElementById('es-da-ids').value || '').split(',').map(function (x) { return x.trim(); }).filter(Boolean);
  const offset = parseInt(document.getElementById('es-da-offset').value, 10) || 45;
  if (msg) { msg.style.color = '#6B7280'; msg.textContent = 'Saving…'; }
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ schedulers: [{ key: 'sales_report', delivery_alert_enabled: enabled, delivery_alert_ids: ids, delivery_alert_offset_min: offset }] }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (msg) { msg.style.color = '#059669'; msg.textContent = '✔ Saved'; }
    _esState.schedulers = d.schedulers || _esState.schedulers;
  } catch (e) {
    if (msg) { msg.style.color = '#DC2626'; msg.textContent = 'Save failed: ' + e.message; }
  }
}

function _esToggleFreq(key) {
  const sel = document.getElementById('es-freq-' + key);
  const wrap = document.getElementById('es-dom-wrap-' + key);
  if (sel && wrap) wrap.style.display = (sel.value === 'monthly') ? 'inline-flex' : 'none';
}
