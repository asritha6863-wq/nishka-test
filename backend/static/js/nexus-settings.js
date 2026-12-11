/* pt.459 — Messaging provider: e& enterprise Nexus (WhatsApp + SMS) · admin portal page */
var _nx = { cfg: null, templates: null, profiles: null };

function _nxEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; }); }
function _nxPill(ok, yes, no) { return '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;background:' + (ok ? '#DCFCE7' : '#FEE2E2') + ';color:' + (ok ? '#166534' : '#991B1B') + '">' + (ok ? yes : no) + '</span>'; }

async function renderNexusSettings(c) {
  c.innerHTML = '<div style="padding:30px;text-align:center;color:#888"><span class="loading"></span> Loading messaging provider…</div>';
  try {
    var r = await fetch(API + '/whatsapp/nexus/config');
    var d = await r.json();
    if (!r.ok) { c.innerHTML = '<div class="card" style="padding:20px;color:#B91C1C">' + _nxEsc(d.detail || 'Only SuperAdmin / Owner can open this page') + '</div>'; return; }
    _nx.cfg = d;
    _nxRender(c);
  } catch (e) { c.innerHTML = '<div class="card" style="padding:20px;color:#B91C1C">Could not load: ' + _nxEsc(e.message) + '</div>'; }
}

function _nxRender(c) {
  var d = _nx.cfg;
  var cred = d.credentials || {};
  var inp = 'padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;width:100%;box-sizing:border-box';
  var lab = 'font-size:11px;font-weight:700;color:#64748b;display:block;margin:10px 0 4px';
  var lt = d.last_test;
  var html = '<div id="nx-page" data-testid="nx-page">'
    + '<div class="card" style="padding:18px 20px;margin-bottom:14px;border-left:4px solid #E4002B">'
    + '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">'
    + '<div><div style="font-weight:800;font-size:16px;color:#1A1A2E">Messaging provider — e& enterprise Nexus</div>'
    + '<div style="font-size:12.5px;color:#64748b;margin-top:4px">One portal for every WhatsApp (and SMS) message the app sends: daily sales reports, password resets, scheme reminders, alerts, PDF reports. Swagger: nexus.eandenterprise.com/api-docs/enterprise</div></div>'
    + '<div data-testid="nx-status">' + _nxPill(d.active, 'ACTIVE — messages go via Nexus', d.saved ? (d.mode === 'engati_only' ? 'Engati only (Nexus parked)' : 'NOT ACTIVE — finish the steps below') : 'Not set up yet') + (d.safety_mode ? ' <span style="font-size:11px;color:#92400E;background:#FEF3C7;padding:2px 8px;border-radius:999px;font-weight:700">preview: real sends suppressed</span>' : '') + '</div></div>'
    + '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;margin-top:14px">'
    + _nxStep(1, 'Credentials', (cred.api_key || cred.login) && !(cred.api_key_expired && !cred.login), cred.api_key_expired ? (cred.login ? '<span style="color:#B45309">API key EXPIRED' + (cred.api_key_expired_at ? ' on ' + _nxEsc(fmtDate(cred.api_key_expired_at)) : '') + ' — running on portal login ' + _nxEsc(cred.login_email) + '. Generate a new key in Nexus → Developers → API Keys and ask the assistant to update NEXUS_API_KEY.</span>' : '<span style="color:#B91C1C">API key EXPIRED and no portal login saved — WhatsApp is falling back to Engati. Add a new NEXUS_API_KEY (or the portal login) now.</span>') : cred.api_key ? 'API key saved (Developers → API keys)' : cred.login ? 'Portal login saved: ' + _nxEsc(cred.login_email) : 'Ask the assistant to add NEXUS_API_KEY (or the portal login) — keys are stored securely, never in the database.')
    + _nxStep(2, 'Connection', !!(_nx.profiles && _nx.profiles.length) || !!(_nx.templates && _nx.templates.length), 'Click <b>Test connection</b> to sign in and read your WhatsApp numbers + templates.')
    + _nxStep(3, 'Sender & templates', !!(d.from_number && d.notification_template_name), d.from_number ? 'Sender ' + _nxEsc(d.from_number) + (d.notification_template_name ? ' · template ' + _nxEsc(d.notification_template_name) : ' · pick the notification template') : 'Pick the WhatsApp number and the approved templates below.')
    + _nxStep(4, 'Test message', !!(lt && lt.success), lt ? (lt.success ? 'Delivered to ' + _nxEsc(lt.to) + ' on ' + _nxEsc(fmtDate(lt.at)) : (lt.suppressed ? 'Suppressed in preview (' + _nxEsc(lt.to) + ') — test from production' : 'Last test failed: ' + _nxEsc(lt.error || ''))) : 'Send one real message to your own number.')
    + '</div>'
    + (d.last_fallback && d.last_fallback.at ? '<div data-testid="nx-fallback-warning" style="margin-top:12px;padding:10px 12px;border-radius:10px;background:#FFF7ED;border:1px solid #FDBA74;color:#9A3412;font-size:12.5px"><b>⚠ Fallback to Engati (old number)</b> — last on ' + _nxEsc(fmtDate(d.last_fallback.at)) + (d.last_fallback.count_today ? ' (' + d.last_fallback.count_today + ' message(s) that day)' : '') + ': ' + _nxEsc(d.last_fallback.error || 'Nexus error') + '. Run <b>Test connection</b> to see the current state.</div>' : '')
    + '</div>'
    // left: settings
    + '<div class="card" style="padding:18px 20px">'
    + '<div style="font-weight:800;color:#1A1A2E;margin-bottom:4px">Settings</div>'
    + '<div style="display:flex;gap:10px;align-items:center;margin-top:8px"><label style="font-size:12px;font-weight:700;color:#475569;display:flex;align-items:center;gap:6px"><input type="checkbox" id="nx-enabled" data-testid="nx-enabled" ' + (d.enabled ? 'checked' : '') + '> Channel enabled</label>'
    + '<button class="btn" onclick="_nxTestConnection()" data-testid="nx-test-connection" style="font-size:12px;background:#0F172A;color:#fff;margin-left:auto">Test connection</button></div>'
    + '<label style="' + lab + '">Switch-over mode</label>'
    + '<select id="nx-mode" data-testid="nx-mode" style="' + inp + '">'
    + '<option value="nexus_first"' + (d.mode === 'nexus_first' ? ' selected' : '') + '>Nexus first, Engati as fallback (safe while testing)</option>'
    + '<option value="nexus_only"' + (d.mode === 'nexus_only' ? ' selected' : '') + '>Nexus only — Engati switched off</option>'
    + '<option value="engati_only"' + (d.mode === 'engati_only' ? ' selected' : '') + '>Engati only — Nexus parked</option></select>'
    + '<label style="' + lab + '">WhatsApp sender number (from Nexus → Numbers)</label>'
    + '<div style="display:flex;gap:6px"><input id="nx-from" data-testid="nx-from" value="' + _nxEsc(d.from_number) + '" placeholder="9715xxxxxxxx (digits only)" style="' + inp + '" data-keep-case="1">'
    + (_nx.profiles && _nx.profiles.length ? '<select onchange="document.getElementById(\'nx-from\').value=this.value" data-testid="nx-from-pick" style="' + inp + ';width:auto"><option value="">pick…</option>' + _nx.profiles.map(function (p) { return '<option value="' + _nxEsc(p.wa_number) + '">' + _nxEsc(p.wa_number) + ' · ' + _nxEsc(p.wa_name || '') + '</option>'; }).join('') + '</select>' : '') + '</div>'
    + '<label style="' + lab + '">Notification template (one {{1}} body variable — all free-text alerts go through it)</label>'
    + _nxTemplateField('nx-tpl-notify', d.notification_template_name, function (t) { return t.var_count === 1 && !t.header_format; })
    + '<label style="' + lab + '">Document template (PDF header + one body variable — daily sales / GRN reports)</label>'
    + _nxTemplateField('nx-tpl-report', d.report_template_name, function (t) { return t.header_format === 'DOCUMENT'; })
    + '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">'
    + '<div><label style="' + lab + '">Template language</label><input id="nx-lang" data-testid="nx-lang" value="' + _nxEsc(d.template_lang) + '" style="' + inp + '" data-keep-case="1"></div>'
    + '<div><label style="' + lab + '">Default category</label><select id="nx-cat" data-testid="nx-cat" style="' + inp + '">' + ['UTILITY', 'MARKETING', 'AUTHENTICATION'].map(function (k) { return '<option' + (d.default_category === k ? ' selected' : '') + '>' + k + '</option>'; }).join('') + '</select></div>'
    + '<div><label style="' + lab + '">Country</label><input id="nx-country" data-testid="nx-country" value="' + _nxEsc(d.country) + '" style="' + inp + '"></div></div>'
    + '<label style="' + lab + '">SMS sender ID (optional, 4–12 letters/digits as registered in Nexus)</label>'
    + '<div style="display:flex;gap:10px;align-items:center"><input id="nx-sms" data-testid="nx-sms" value="' + _nxEsc(d.sms_sender) + '" placeholder="e.g. NISHKA" style="' + inp + '" data-keep-case="1">'
    + '<label style="font-size:12px;font-weight:700;color:#475569;white-space:nowrap;display:flex;align-items:center;gap:6px"><input type="checkbox" id="nx-sms-fb" data-testid="nx-sms-fallback" ' + (d.sms_fallback ? 'checked' : '') + '> SMS when WhatsApp fails</label></div>'
    + '<label style="' + lab + '">API base</label><input id="nx-base" data-testid="nx-base" value="' + _nxEsc(d.api_base) + '" style="' + inp + '" data-keep-case="1">'
    + '<div style="display:flex;gap:8px;align-items:center;margin-top:14px"><button class="btn btn-primary" onclick="_nxSave()" data-testid="nx-save" style="font-size:12.5px">Save settings</button><span id="nx-save-msg" data-testid="nx-save-msg" style="font-size:12px;color:#475569"></span></div>'
    + (d.updated_at ? '<div style="font-size:11px;color:#94A3B8;margin-top:8px">Last saved ' + _nxEsc(fmtDate(d.updated_at)) + ' by ' + _nxEsc(d.updated_by || '') + '</div>' : '')
    + '</div>'
    // right: test + webhook + engati
    + '<div style="display:flex;flex-direction:column;gap:14px">'
    + '<div class="card" style="padding:18px 20px">'
    + '<div style="font-weight:800;color:#1A1A2E">Send a test</div>'
    + '<div style="font-size:12px;color:#64748b;margin-top:2px">Goes out for real (outside preview). Use your own number.</div>'
    + '<label style="' + lab + '">Phone (with country code)</label><input id="nx-test-phone" data-testid="nx-test-phone" placeholder="+9715xxxxxxxx" style="' + inp + '" data-keep-case="1">'
    + '<label style="' + lab + '">Message (becomes the template\'s {{1}} value)</label><input id="nx-test-msg" data-testid="nx-test-msg" value="Nishka One test via e& Nexus — hello, this is only a test." style="' + inp + '" data-keep-case="1">'
    + '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">'
    + '<button class="btn" onclick="_nxTest(\'template\')" data-testid="nx-test-template" style="font-size:12px;background:#25D366;color:#fff">WhatsApp template</button>'
    + '<button class="btn" onclick="_nxTest(\'document\')" data-testid="nx-test-document" style="font-size:12px;background:#0F766E;color:#fff">PDF template</button>'
    + '<button class="btn" onclick="_nxTest(\'text\')" data-testid="nx-test-text" style="font-size:12px;background:#64748b;color:#fff" title="only works if that person wrote to the business number in the last 24 h">Session text</button>'
    + '<button class="btn" onclick="_nxTest(\'voice\')" data-testid="nx-test-voice" style="font-size:12px;background:#7E22CE;color:#fff" title="the chatbot\'s voice reply: the test message read aloud as a voice note — only works if that person wrote to the business number in the last 24 h">Voice note</button>'
    + '<button class="btn" onclick="_nxTest(\'sms\')" data-testid="nx-test-sms" style="font-size:12px;background:#1D4ED8;color:#fff">SMS</button></div>'
    + '<div id="nx-test-out" data-testid="nx-test-out" style="margin-top:10px;font-size:12px;color:#475569;min-height:18px;white-space:pre-wrap;word-break:break-word"></div></div>'

    + '<div class="card" style="padding:18px 20px">'
    + '<div style="font-weight:800;color:#1A1A2E">Delivery receipts (ticks) &amp; replies</div>'
    + '<div style="font-size:12px;color:#64748b;margin-top:2px">Nexus posts sent / delivered / read receipts and inbound replies to this address. <b>Register</b> writes it into your WhatsApp profile in Nexus for you (or paste it under Nexus → WhatsApp profile → Callback URL).</div>'
    + '<div style="display:flex;gap:6px;margin-top:8px"><input readonly value="' + _nxEsc(d.delivery_webhook_url || '(set PUBLIC_BASE_URL)') + '" data-testid="nx-webhook-url" style="' + inp + ';background:#F8FAFC;font-size:11.5px" data-keep-case="1"><button class="btn" onclick="navigator.clipboard&&navigator.clipboard.writeText(\'' + _nxEsc(d.delivery_webhook_url) + '\');this.textContent=\'Copied\'" style="font-size:12px;background:#F3F4F6;color:#333">Copy</button>'
    + '<button class="btn" onclick="_nxRegisterCallback()" data-testid="nx-register-callback" style="font-size:12px;background:#0F172A;color:#fff;white-space:nowrap">Register in Nexus</button></div>'
    + '<div id="nx-callback-out" data-testid="nx-callback-out" style="font-size:12px;margin-top:6px;color:' + (d.callback_registered_at ? '#166534' : '#92400E') + '">' + (d.callback_registered_at ? '✓ Registered in Nexus on ' + _nxEsc(fmtDate(d.callback_registered_at)) + (d.callback_registered_url && d.callback_registered_url !== d.delivery_webhook_url ? ' (as ' + _nxEsc(d.callback_registered_url.split('?')[0]) + ')' : '') : 'Not registered yet — no ticks or replies until it is.') + '</div></div>'

    + '<div class="card" style="padding:18px 20px">'
    + '<div style="font-weight:800;color:#1A1A2E">Previous provider — Engati / ConnectPanels</div>'
    + '<div style="font-size:12px;color:#64748b;margin-top:4px">' + (d.engati && d.engati.configured ? _nxPill(true, 'configured', '') + ' sender ' + _nxEsc(d.engati.sender_number || '—') + ' · template ' + _nxEsc(d.engati.notification_template_name || '—') + '. It is used only when the mode above says so. Once Nexus delivers reliably, switch to <b>Nexus only</b>.' : _nxPill(false, '', 'not configured') + ' Nothing to fall back to — use <b>Nexus only</b>.') + '</div></div>'
    + '</div></div>'
    + '<div id="nx-templates-box" style="margin-top:14px">' + _nxRequiredCard() + _nxTemplatesTable() + '</div>'
    + _nxHealthCard(d)
    + '<div id="nx-links-box" style="margin-top:14px"></div>'
    + _nxRepliesCard(d)
    + '<style>@media(max-width:980px){.nx-grid{grid-template-columns:1fr !important}}</style></div>';
  c.innerHTML = html;
  _nxLoadInbound();
  _nxLoadLinks();
}

/* pt.547 — short uniform WhatsApp links + who gets one-tap Approve / Reject on WhatsApp (management list) */
var _nxl = { ids: [], people: {}, hits: [] };
async function _nxLoadLinks() {
  var box = document.getElementById('nx-links-box'); if (!box) return;
  try {
    var r = await fetch(API + '/whatsapp/links/settings'); var d = await r.json();
    if (!r.ok) { box.innerHTML = ''; return; }
    _nxl.ids = d.one_tap_ids || []; _nxl.people = {}; (d.people || []).forEach(function (p) { _nxl.people[p.employee_id] = p; });
    _nxl.meta = d; _nxl.hits = []; _nxLinksRender();
  } catch (e) { box.innerHTML = ''; }
}
function _nxLinksRender() {
  var box = document.getElementById('nx-links-box'); if (!box) return; var d = _nxl.meta || {};
  var chips = _nxl.ids.map(function (id) { var p = _nxl.people[id] || { name: id };
    return '<span data-testid="nx-onetap-chip-' + _nxEsc(id) + '" style="display:inline-flex;align-items:center;gap:6px;padding:4px 6px 4px 10px;margin:0 6px 6px 0;border-radius:999px;background:#F1F5F9;font-size:12px;font-weight:700;color:#1E293B">'
      + _nxEsc(p.name || id) + ' <span style="color:#94A3B8;font-weight:600">' + _nxEsc(id) + '</span>'
      + '<button onclick="_nxLinksRemove(\'' + _nxEsc(id) + '\')" data-testid="nx-onetap-remove-' + _nxEsc(id) + '" style="border:0;background:#E2E8F0;border-radius:999px;width:20px;height:20px;cursor:pointer;font-weight:800;color:#475569">×</button></span>'; }).join('');
  var hits = _nxl.hits.map(function (p) { return '<div onclick="_nxLinksAdd(\'' + _nxEsc(p.employee_id) + '\')" data-testid="nx-onetap-hit-' + _nxEsc(p.employee_id) + '" style="padding:7px 10px;cursor:pointer;border-bottom:1px solid #F1F5F9;font-size:12.5px"><b>' + _nxEsc(p.name) + '</b> <span style="color:#64748b">' + _nxEsc(p.employee_id) + ' · ' + _nxEsc(p.designation || '') + ' · ' + _nxEsc(p.department || '') + '</span></div>'; }).join('');
  box.innerHTML = '<div class="card" style="padding:16px 20px;border-left:4px solid #C04365" data-testid="nx-links-card">'
    + '<div style="font-weight:800;color:#1A1A2E">WhatsApp links & one-tap approvers</div>'
    + '<div style="font-size:12.5px;color:#64748b;margin-top:4px">Every link in a WhatsApp is sent as one short address, e.g. <b data-testid="nx-links-example">' + _nxEsc(d.example || '') + '</b> — it does not show the module, the request or any code. '
    + 'Only the people below get the one-tap <b>Approve / Reject</b> link on WhatsApp (one link → a page with the details). Everyone else gets the alert only: <i>“' + _nxEsc(d.portal_tail || '') + '”</i> — their e-mail keeps the Approve / Reject buttons.</div>'
    + '<div style="margin-top:12px" data-testid="nx-onetap-list">' + (chips || '<span style="font-size:12.5px;color:#B45309">Nobody — every approver gets the alert only.</span>') + '</div>'
    + '<div style="position:relative;max-width:420px;margin-top:6px"><input id="nx-onetap-q" data-testid="nx-onetap-search" placeholder="Add someone — type a name or ID" oninput="_nxLinksSearch(this.value)" style="padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;width:100%;box-sizing:border-box">'
    + (hits ? '<div style="position:absolute;z-index:5;left:0;right:0;background:#fff;border:1px solid #e2e8f0;border-radius:8px;margin-top:4px;max-height:240px;overflow:auto;box-shadow:0 8px 20px rgba(15,23,42,.08)">' + hits + '</div>' : '') + '</div>'
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;align-items:center">'
    + '<button class="btn btn-primary" onclick="_nxLinksSave()" data-testid="nx-onetap-save">Save list</button>'
    + '<button class="btn" onclick="_nxLinksReset()" data-testid="nx-onetap-reset">Use the Management department</button>'
    + '<span id="nx-onetap-msg" data-testid="nx-onetap-msg" style="font-size:12px;color:#64748b">' + (d.from_default ? 'Now: the Management department (not saved yet).' : (d.updated_by ? 'Saved by ' + _nxEsc(d.updated_by.name || d.updated_by.employee_id) + '.' : '')) + '</span></div></div>';
}
var _nxlT = null;
function _nxLinksSearch(q) {
  clearTimeout(_nxlT);
  _nxlT = setTimeout(async function () {
    if ((q || '').trim().length < 2) { _nxl.hits = []; _nxLinksRender(); return; }
    try { var r = await fetch(API + '/whatsapp/links/people?q=' + encodeURIComponent(q.trim())); var d = await r.json(); _nxl.hits = (d.rows || []).filter(function (p) { return _nxl.ids.indexOf(p.employee_id) < 0; }); } catch (e) { _nxl.hits = []; }
    _nxLinksRender(); var i = document.getElementById('nx-onetap-q'); if (i) { i.value = q; i.focus(); }
  }, 250);
}
function _nxLinksAdd(id) { var p = _nxl.hits.filter(function (x) { return x.employee_id === id; })[0]; if (p) _nxl.people[id] = p; if (_nxl.ids.indexOf(id) < 0) _nxl.ids.push(id); _nxl.hits = []; _nxLinksRender(); }
function _nxLinksRemove(id) { _nxl.ids = _nxl.ids.filter(function (x) { return x !== id; }); _nxLinksRender(); }
async function _nxLinksPut(body, ok) {
  try {
    var r = await fetch(API + '/whatsapp/links/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); var d = await r.json();
    if (!r.ok) { var m = document.getElementById('nx-onetap-msg'); if (m) { m.style.color = '#B91C1C'; m.textContent = d.detail || 'Save failed'; } return; }
    _nxl.ids = d.one_tap_ids || []; _nxl.people = {}; (d.people || []).forEach(function (p) { _nxl.people[p.employee_id] = p; }); _nxl.meta = d; _nxl.hits = []; _nxLinksRender();
    var m2 = document.getElementById('nx-onetap-msg'); if (m2) { m2.style.color = '#166534'; m2.textContent = ok; }
  } catch (e) { var m3 = document.getElementById('nx-onetap-msg'); if (m3) { m3.style.color = '#B91C1C'; m3.textContent = 'Save failed: ' + e.message; } }
}
function _nxLinksSave() { _nxLinksPut({ one_tap_ids: _nxl.ids }, 'Saved — ' + _nxl.ids.length + ' people get one-tap approve links on WhatsApp.'); }
function _nxLinksReset() { _nxLinksPut({ reset_to_management: true }, 'Back to the Management department.'); }

/* pt.463 — replies to the morning briefing: inbound WhatsApp → Claude answers on WhatsApp */
function _nxRepliesCard(d) {
  var inp = 'padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;box-sizing:border-box';
  return '<div class="card" style="padding:16px 20px;margin-top:14px;border-left:4px solid #7E22CE" data-testid="nx-replies-card">'
    + '<div style="font-weight:800;color:#1A1A2E">Briefing replies — WhatsApp questions answered by Nishka AI</div>'
    + '<div style="font-size:12.5px;color:#64748b;margin-top:4px">When a director replies to the morning briefing (or any alert) with a question — typed or as a <b>voice message</b> — Claude answers from their own stores\' data and the reply goes back on WhatsApp. A voice message is turned into text first and the reply starts with what was heard. Questions may be in <b>English or Malayalam</b>; the language of the answer and voice replies are set in Nishka AI Assistant → WhatsApp replies. '
    + 'Nothing to configure on Nexus beyond the callback URL above — the same URL receives inbound messages. Only people who may use the assistant get answers; acknowledgements ("ok", "thanks") are ignored; 40 questions per person per day.</div>'
    + '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px">'
    + '<input id="nx-sim-phone" data-testid="nx-sim-phone" placeholder="Sender mobile, e.g. 9715xxxxxxx" style="' + inp + ';width:220px">'
    + '<input id="nx-sim-text" data-testid="nx-sim-text" placeholder="Their question, e.g. how many scheme customers are overdue?" style="' + inp + ';flex:1;min-width:260px">'
    + '<input id="nx-sim-audio" data-testid="nx-sim-audio" data-keep-case placeholder="…or the link of a voice recording (ogg, mp3, m4a, wav)" style="' + inp + ';flex:1;min-width:260px">'
    + '<button class="btn" onclick="_nxSimulate()" data-testid="nx-sim-run" style="font-size:12.5px;border:1px solid #7E22CE;color:#7E22CE;background:#fff">Preview the reply</button></div>'
    + '<div id="nx-sim-out" data-testid="nx-sim-out" style="font-size:12.5px;color:#1A1A2E;margin-top:8px;white-space:pre-wrap"></div>'
    + '<div style="font-size:11px;font-weight:700;color:#64748b;margin-top:14px">LAST INBOUND QUESTIONS</div>'
    + '<div id="nx-inbound-log" data-testid="nx-inbound-log" style="margin-top:6px;font-size:12px;color:#475569">Loading…</div></div>';
}
async function _nxLoadInbound() {
  var box = document.getElementById('nx-inbound-log'); if (!box) return;
  try {
    var r = await fetch(API + '/whatsapp/inbound/log?limit=12'); var d = await r.json();
    if (!r.ok) { box.textContent = d.detail || 'Could not load'; return; }
    if (!(d.rows || []).length) { box.textContent = 'No WhatsApp questions received yet.'; return; }
    box.innerHTML = '<table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="color:#94A3B8;text-align:left"><th style="padding:4px 6px">When</th><th>From</th><th>Question</th><th>Outcome</th><th>Reply</th></tr></thead><tbody>'
      + d.rows.map(function (x) {
        var oc = x.outcome === 'answered' ? '<span style="color:#16A34A;font-weight:700">answered' + (x.suppressed ? ' (WhatsApp suppressed in preview)' : x.sent ? ' · sent' : (x.send_error ? ' · not sent: ' + _nxEsc(x.send_error) : '')) + '</span>' : '<span style="color:#92400E">' + _nxEsc(x.outcome) + '</span>';
        return '<tr style="border-top:1px solid #f1f5f9;vertical-align:top"><td style="padding:6px;white-space:nowrap">' + _nxEsc(fmtDate(x.created_at)) + '</td><td style="white-space:nowrap">' + _nxEsc(x.employee_name || x.name || '?') + '<div style="color:#94A3B8">' + _nxEsc(x.phone_masked) + '</div></td><td>' + (x.voice ? '<span data-testid="nx-inbound-voice" title="Voice message" style="color:#7E22CE;font-weight:700">voice · </span>' : '') + _nxEsc(x.text || (x.voice ? '(not understood)' : '')) + '</td><td>' + oc + '</td><td style="max-width:360px">' + _nxEsc((x.reply || '').slice(0, 220)) + ((x.reply || '').length > 220 ? '…' : '') + '</td></tr>';
      }).join('') + '</tbody></table>';
  } catch (e) { box.textContent = e.message; }
}
async function _nxSimulate() {
  var out = document.getElementById('nx-sim-out'); var phone = document.getElementById('nx-sim-phone').value.trim(); var text = document.getElementById('nx-sim-text').value.trim();
  var audio = document.getElementById('nx-sim-audio').value.trim();
  if (!phone || (!text && !audio)) { out.style.color = '#B91C1C'; out.textContent = 'Enter the sender mobile and a question (or the link of a voice recording).'; return; }
  out.style.color = '#64748b'; out.textContent = (audio ? 'Listening to the recording, then ' : '') + 'Claude is answering (nothing is sent)…';
  try {
    var r = await fetch(API + '/whatsapp/inbound/simulate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ phone: phone, text: text, send: false, audio_url: audio || null }) });
    var d = await r.json(); if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    out.style.color = '#1A1A2E';
    out.textContent = d.outcome === 'answered' ? ('Reply that would go to ' + (d.employee_id || '?') + ':\n' + d.reply) : ('Outcome: ' + d.outcome + (d.reply ? '\n' + d.reply : d.outcome === 'unknown_number' ? ' — no active employee has this mobile on file' : ''));
    var vr = d.voice_reply;   // pt.640 — the spoken answer, when voice replies are switched on
    if (vr) {
      var box = document.createElement('div'); box.setAttribute('data-testid', 'nx-sim-voice'); box.style.cssText = 'margin-top:8px;font-size:12px;color:#475569;white-space:normal';
      box.innerHTML = vr.made ? ('<div>' + (vr.mode === 'voice_note' ? 'Then this goes as a WhatsApp voice note:' : 'The Listen link plays this:') + '</div><audio controls preload="none" data-testid="nx-sim-voice-player" src="' + _nxEsc(vr.path + '.mp3') + '" style="margin-top:4px;height:34px"></audio>')
        : 'The voice could not be made — the answer stays text only.';
      out.appendChild(box);
    }
    _nxLoadInbound();
  } catch (e) { out.style.color = '#B91C1C'; out.textContent = e.message; }
}

function _nxStep(n, title, ok, text) {
  return '<div data-testid="nx-step-' + n + '" style="border:1px solid ' + (ok ? '#BBF7D0' : '#FDE68A') + ';background:' + (ok ? '#F0FDF4' : '#FFFBEB') + ';border-radius:10px;padding:10px 12px">'
    + '<div style="display:flex;align-items:center;gap:8px"><span style="width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;color:#fff;background:' + (ok ? '#16A34A' : '#D97706') + '">' + (ok ? '✓' : n) + '</span><b style="font-size:12.5px;color:#1A1A2E">' + title + '</b></div>'
    + '<div style="font-size:11.5px;color:#475569;margin-top:6px;line-height:1.4">' + text + '</div></div>';
}

/* pt.464/465 — the Nishka One templates (catalogue comes from the backend), created on the Nexus number from the backend */
function _nxStatusPill(st) {
  var m = { approved: ['#DCFCE7', '#166534'], pending: ['#FEF3C7', '#92400E'], submitted: ['#FEF3C7', '#92400E'], rejected: ['#FEE2E2', '#991B1B'], missing: ['#F1F5F9', '#475569'], retired: ['#E2E8F0', '#334155'] };
  var c = m[st] || ['#F1F5F9', '#475569'];
  return '<span style="display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;background:' + c[0] + ';color:' + c[1] + '">' + _nxEsc(st || 'unknown') + '</span>';
}
function _nxRequiredCard() {
  var req = (_nx.cfg && _nx.cfg.catalogue) || [];
  var known = (_nx.cfg && _nx.cfg.template_status) || {};
  var retired = (_nx.cfg && _nx.cfg.retired_templates) || {};
  var rows = req.map(function (q) {
    var t = (_nx.templates || []).filter(function (x) { return x.name === q.name; })[0];
    var st = _nx.templates ? (t ? (t.status || 'unknown') : (retired[q.name] ? 'retired' : 'missing')) : (known[q.name] || '…');
    var cat = t && t.category ? String(t.category).toUpperCase() : '';
    var inUse = q.config_key && _nx.cfg && _nx.cfg[q.config_key] === q.name;
    var catPill = cat ? '<span data-testid="nx-req-cat-' + q.name + '" title="' + (cat === 'UTILITY' ? 'Meta bills this as a utility (cheaper) message' : 'Meta bills this as a marketing message — more expensive per send') + '" style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:700;background:' + (cat === 'UTILITY' ? '#DBEAFE' : '#FCE7F3') + ';color:' + (cat === 'UTILITY' ? '#1E40AF' : '#9D174D') + '">' + _nxEsc(cat) + '</span>' : (st === 'retired' ? '<span style="color:#64748b;font-size:11px">replaced by ' + _nxEsc(retired[q.name].replaced_by || '') + '</span>' : '<span style="color:#94A3B8;font-size:11px">—</span>');
    return '<tr style="border-top:1px solid #F1F5F9" data-testid="nx-req-' + q.name + '"><td style="padding:7px 10px;font-weight:700;white-space:nowrap">' + _nxEsc(q.name) + (inUse ? ' <span data-testid="nx-req-inuse-' + q.name + '" style="font-size:10px;font-weight:800;color:#166534;background:#DCFCE7;padding:1px 6px;border-radius:999px;vertical-align:middle">IN USE</span>' : '') + (q.utility_retry ? '<div style="font-size:10.5px;color:#64748b;font-weight:500">utility retry of ' + _nxEsc(q.utility_retry) + '</div>' : '') + '</td><td style="padding:7px 10px;color:#475569;font-size:12px">' + _nxEsc(q.purpose) + '</td><td style="padding:7px 10px" data-testid="nx-req-status-' + q.name + '">' + (st === '…' ? '<span style="color:#94A3B8;font-size:11px">run Test connection</span>' : _nxStatusPill(st)) + '</td><td style="padding:7px 10px">' + catPill + '</td></tr>';
  }).join('');
  var missing = _nx.templates ? req.filter(function (q) { return !retired[q.name] && !(_nx.templates || []).some(function (x) { return x.name === q.name; }); }).length : 0;
  return '<div class="card" style="padding:0;overflow:auto;margin-bottom:14px;border-left:4px solid #0F766E" data-testid="nx-required-card">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 16px"><div><div style="font-weight:800;color:#1A1A2E">Nishka One templates on Nexus</div>'
    + '<div style="font-size:12px;color:#64748b;margin-top:2px">WhatsApp only lets the app start a conversation with a Meta-approved template. These cover every message the app sends. Create them here; Meta usually approves UTILITY templates within minutes — until then messages keep going out through Engati (mode "Nexus first"). You get an in-app alert <b>and a WhatsApp</b> the moment one is approved or rejected; a UTILITY retry replaces its MARKETING original automatically and the old one is removed from Nexus.</div></div>'
    + '<div style="display:flex;gap:6px"><button class="btn" onclick="_nxProvision(true)" data-testid="nx-tpl-refresh" style="font-size:12px;background:#F3F4F6;color:#333">Refresh status</button>'
    + '<button class="btn" onclick="_nxProvision(false)" data-testid="nx-provision" style="font-size:12px;background:#0F766E;color:#fff"' + (_nx.templates && !missing ? ' disabled title="all exist on Nexus"' : '') + '>Create missing templates' + (missing ? ' (' + missing + ')' : '') + '</button></div></div>'
    + '<table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="background:#F8FAFC;color:#64748b;font-size:11px;text-transform:uppercase"><th style="padding:7px 10px;text-align:left">Template</th><th style="padding:7px 10px;text-align:left">Used for</th><th style="padding:7px 10px;text-align:left">Status on Nexus</th><th style="padding:7px 10px;text-align:left">Meta category</th></tr></thead><tbody>' + rows + '</tbody></table>'
    + '<div id="nx-provision-out" data-testid="nx-provision-out" style="padding:0 16px 12px;font-size:12px;color:#475569;white-space:pre-wrap"></div></div>';
}
/* pt.465 — 7 clean days → "Nexus only" */
function _nxHealthCard(d) {
  var h = d.health || { days: [], clean_days: 0, required: 7, ready: false, total_ok: 0, total_failed: 0 };
  var strip = (h.days || []).map(function (x) {
    var c = x.clean ? ['#16A34A', '✓'] : x.failed ? ['#DC2626', '✗'] : ['#CBD5E1', '–'];
    var dd = x.date.slice(8, 10) + '/' + x.date.slice(5, 7);
    return '<div title="' + dd + ': ' + x.ok + ' sent OK, ' + x.failed + ' failed" style="text-align:center;font-size:11px;color:#64748b"><div style="width:30px;height:30px;border-radius:8px;background:' + c[0] + ';color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;margin:0 auto 3px">' + c[1] + '</div>' + dd + '</div>';
  }).join('');
  var only = d.mode === 'nexus_only';
  return '<div class="card" style="padding:16px 20px;margin-top:14px;border-left:4px solid ' + (only ? '#16A34A' : '#D97706') + '" data-testid="nx-health-card">'
    + '<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start"><div><div style="font-weight:800;color:#1A1A2E">One portal: switch to "Nexus only"</div>'
    + '<div style="font-size:12.5px;color:#64748b;margin-top:4px">' + (only ? 'Engati is switched off — every WhatsApp goes through Nexus' + (d.switched_to_nexus_only_at ? ' since ' + _nxEsc(fmtDate(d.switched_to_nexus_only_at)) : '') + '.' : 'A day counts as clean when Nexus sent at least one real message and nothing failed. After <b>' + h.required + ' clean days in a row</b> the Engati fallback is switched off' + (d.auto_nexus_only ? ' automatically and you are told in the app' : ' — you press the button') + '.') + '</div></div>'
    + '<div data-testid="nx-health-summary" style="font-size:12px;font-weight:700;color:' + (h.ready ? '#166534' : '#92400E') + ';white-space:nowrap">' + h.clean_days + ' / ' + h.required + ' clean days · ' + h.total_ok + ' sent · ' + h.total_failed + ' failed</div></div>'
    + '<div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap" data-testid="nx-health-days">' + strip + '</div>'
    + (only ? '' : '<div style="display:flex;gap:12px;align-items:center;margin-top:14px;flex-wrap:wrap"><label style="font-size:12px;font-weight:700;color:#475569;display:flex;align-items:center;gap:6px"><input type="checkbox" id="nx-auto-only" data-testid="nx-auto-only" ' + (d.auto_nexus_only ? 'checked' : '') + ' onchange="_nxAutoOnly(this.checked)"> Switch automatically after ' + h.required + ' clean days</label>'
    + '<button class="btn" onclick="_nxSwitchOnly()" data-testid="nx-switch-only" style="font-size:12px;background:' + (h.ready ? '#16A34A' : '#94A3B8') + ';color:#fff">Switch to Nexus only now</button>'
    + (d.last_watch_at ? '<span style="font-size:11px;color:#94A3B8">last check ' + _nxEsc(fmtDate(d.last_watch_at)) + '</span>' : '') + '</div>')
    + '<div id="nx-health-out" data-testid="nx-health-out" style="font-size:12px;color:#475569;margin-top:8px;white-space:pre-wrap"></div></div>';
}
async function _nxAutoOnly(on) {
  try {
    var r = await fetch(API + '/whatsapp/nexus/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ auto_nexus_only: !!on }) });
    var d = await r.json(); if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _nx.cfg = d; var o = document.getElementById('nx-health-out'); if (o) { o.style.color = '#166534'; o.textContent = on ? '✓ Will switch to Nexus only automatically after ' + (d.health || {}).required + ' clean days.' : 'Automatic switch off — you will only be told when it is ready.'; }
  } catch (e) { var o2 = document.getElementById('nx-health-out'); if (o2) { o2.style.color = '#B91C1C'; o2.textContent = e.message; } }
}
async function _nxSwitchOnly() {
  var h = (_nx.cfg && _nx.cfg.health) || {};
  if (!confirm((h.ready ? '' : 'Nexus has only ' + (h.clean_days || 0) + ' clean day(s) so far. ') + 'Switch every WhatsApp to e& Nexus and turn the Engati fallback off now?')) return;
  var sel = document.getElementById('nx-mode'); if (sel) sel.value = 'nexus_only';
  await _nxSave();
}
async function _nxProvision(dryRun) {
  if (!dryRun && !confirm('Create the missing Nishka One templates on the Nexus WhatsApp number and submit them to Meta for approval?')) return;
  var out = document.getElementById('nx-provision-out'); out.style.color = '#475569'; out.textContent = dryRun ? 'Reading template status from Nexus…' : 'Creating templates on Nexus…';
  try {
    var r = await fetch(API + '/whatsapp/nexus/templates/provision?dry_run=' + (dryRun ? 'true' : 'false'), { method: 'POST' });
    var d = await r.json(); if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _nx.templates = d.templates || [];
    var pending = _nxCollect();
    if (d.config_patch && Object.keys(d.config_patch).length) { var cr = await fetch(API + '/whatsapp/nexus/config'); if (cr.ok) _nx.cfg = await cr.json(); }
    _nxRender(document.getElementById('nx-page').parentElement);
    var map = { from_number: 'nx-from', notification_template_name: 'nx-tpl-notify', report_template_name: 'nx-tpl-report', template_lang: 'nx-lang', sms_sender: 'nx-sms', api_base: 'nx-base', country: 'nx-country' };
    Object.keys(map).forEach(function (k) { var el = document.getElementById(map[k]); if (el && pending[k] && !(d.config_patch && d.config_patch[k])) el.value = pending[k]; });
    var o2 = document.getElementById('nx-provision-out');
    var lines = (d.results || []).map(function (x) { return (x.action === 'created' ? '✓ created ' : x.action === 'exists' ? '• already on Nexus ' : x.action === 'missing' ? '○ missing ' : '✗ could not create ') + x.name + ' — ' + x.status + (x.error ? ' · ' + x.error : ''); });
    var patched = d.config_patch ? Object.keys(d.config_patch).map(function (k) { return k.replace(/_/g, ' ') + ' → ' + d.config_patch[k]; }) : [];
    if (patched.length) lines.push('Settings updated: ' + patched.join(', ') + ' (approved templates are now used for sending).');
    var anyErr = (d.results || []).some(function (x) { return x.action === 'error'; });
    o2.style.color = anyErr ? '#B91C1C' : '#166534'; o2.textContent = lines.join('\n');
  } catch (e) { var o3 = document.getElementById('nx-provision-out') || out; o3.style.color = '#B91C1C'; o3.textContent = e.message; }
}

function _nxTemplateField(id, value, filter) {
  var inp = 'padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;font-size:13px;width:100%;box-sizing:border-box';
  var opts = (_nx.templates || []).filter(function (t) { return t.status === 'approved' && filter(t); });
  var h = '<div style="display:flex;gap:6px"><input id="' + id + '" data-testid="' + id + '" value="' + _nxEsc(value) + '" placeholder="template name exactly as approved" style="' + inp + '" data-keep-case="1">';
  if (opts.length) h += '<select onchange="document.getElementById(\'' + id + '\').value=this.value" data-testid="' + id + '-pick" style="' + inp + ';width:auto"><option value="">approved…</option>' + opts.map(function (t) { return '<option value="' + _nxEsc(t.name) + '">' + _nxEsc(t.name) + ' (' + _nxEsc(t.language) + ')</option>'; }).join('') + '</select>';
  return h + '</div>';
}

function _nxTemplatesTable() {
  if (!_nx.templates) return '<div class="card" style="padding:14px 20px;font-size:12.5px;color:#64748b">Templates approved in Nexus appear here after <b>Test connection</b>. WhatsApp only allows the app to start a conversation with an <b>approved template</b> — you need one with a single {{1}} body variable (notifications) and one with a PDF/document header + {{1}} (reports).</div>';
  if (!_nx.templates.length) return '<div class="card" style="padding:14px 20px;font-size:12.5px;color:#92400E;background:#FFFBEB">No WhatsApp templates found on this Nexus account yet. Create them in Nexus (WhatsApp → Templates) and wait for Meta approval — until then nothing can be sent.</div>';
  var rows = _nx.templates.map(function (t) {
    var ok = t.status === 'approved';
    return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:7px 10px;font-weight:700">' + _nxEsc(t.name) + '</td><td style="padding:7px 10px">' + _nxEsc(t.language) + '</td><td style="padding:7px 10px">' + _nxPill(ok, 'approved', _nxEsc(t.status || '—')) + '</td><td style="padding:7px 10px">' + _nxEsc(t.category || '') + '</td><td style="padding:7px 10px;text-align:center">' + t.var_count + '</td><td style="padding:7px 10px">' + _nxEsc(t.header_format || '—') + '</td><td style="padding:7px 10px;color:#64748b;font-size:11.5px;max-width:420px">' + _nxEsc((t.body || '').slice(0, 140)) + '</td></tr>';
  }).join('');
  return '<div class="card" style="padding:0;overflow:auto"><div style="padding:12px 16px;font-weight:800;color:#1A1A2E">WhatsApp templates on your Nexus account (' + _nx.templates.length + ')</div>'
    + '<table data-testid="nx-templates" style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="background:#F8FAFC;color:#64748b;font-size:11px;text-transform:uppercase"><th style="padding:7px 10px;text-align:left">Name</th><th style="padding:7px 10px;text-align:left">Lang</th><th style="padding:7px 10px;text-align:left">Status</th><th style="padding:7px 10px;text-align:left">Category</th><th style="padding:7px 10px">Vars</th><th style="padding:7px 10px;text-align:left">Header</th><th style="padding:7px 10px;text-align:left">Body</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

function _nxCollect() {
  var v = function (id) { var el = document.getElementById(id); return el ? el.value.trim() : ''; };
  return {
    enabled: document.getElementById('nx-enabled').checked, mode: v('nx-mode'), from_number: v('nx-from'),
    notification_template_name: v('nx-tpl-notify'), report_template_name: v('nx-tpl-report'), template_lang: v('nx-lang') || 'en',
    default_category: v('nx-cat'), country: (v('nx-country') || 'AE').toUpperCase(), sms_sender: v('nx-sms'),
    sms_fallback: document.getElementById('nx-sms-fb').checked, api_base: v('nx-base'),
  };
}

async function _nxSave() {
  var m = document.getElementById('nx-save-msg'); m.style.color = '#475569'; m.textContent = 'Saving…';
  try {
    var r = await fetch(API + '/whatsapp/nexus/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(_nxCollect()) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _nx.cfg = d;
    _nxRender(document.getElementById('nx-page').parentElement);
    var m2 = document.getElementById('nx-save-msg'); if (m2) { m2.style.color = '#16A34A'; m2.textContent = '✓ Saved' + (d.active ? ' — Nexus is now the active provider' : ''); }
  } catch (e) { m.style.color = '#B91C1C'; m.textContent = e.message; }
}

async function _nxTestConnection() {
  var out = document.getElementById('nx-test-out'); out.style.color = '#475569'; out.textContent = 'Connecting to Nexus…';
  try {
    var r = await fetch(API + '/whatsapp/nexus/connection-test', { method: 'POST' });
    var d = await r.json();
    if (!d.ok) {
      out.style.color = '#B91C1C';
      var errs = d.error || Object.keys(d.errors || {}).map(function (k) { return k + ': ' + d.errors[k]; }).join(' · ');
      out.textContent = 'Connection failed' + (d.step ? ' at step "' + d.step + '"' : '') + ': ' + errs;
      if (d.hint) out.innerHTML += '<div data-testid="nx-whitelist-hint" style="margin-top:8px;padding:10px 12px;border-radius:10px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;font-weight:600;white-space:normal">' + _nxEsc(d.hint) + (d.server_ip ? ' <code style="background:#FEF3C7;padding:2px 6px;border-radius:6px;user-select:all" data-testid="nx-server-ip">' + _nxEsc(d.server_ip) + '</code>' : '') + '</div>';
      return;
    }
    _nx.profiles = d.profiles || []; _nx.templates = d.templates || [];
    var pending = _nxCollect();
    _nxRender(document.getElementById('nx-page').parentElement);
    // keep what the admin typed
    Object.keys(pending).forEach(function (k) { var map = { from_number: 'nx-from', notification_template_name: 'nx-tpl-notify', report_template_name: 'nx-tpl-report', template_lang: 'nx-lang', sms_sender: 'nx-sms', api_base: 'nx-base', country: 'nx-country' }; var el = map[k] && document.getElementById(map[k]); if (el && pending[k]) el.value = pending[k]; });
    var o2 = document.getElementById('nx-test-out');
    var appr = _nx.templates.filter(function (t) { return t.status === 'approved'; }).length;
    o2.style.color = '#16A34A';
    o2.textContent = '✓ Connected (' + (d.auth === 'api_key' ? 'API key' : 'portal login') + ') · ' + _nx.profiles.length + ' WhatsApp number(s) · ' + _nx.templates.length + ' template(s), ' + appr + ' approved' + (d.errors && Object.keys(d.errors).length ? ' · warnings: ' + JSON.stringify(d.errors) : '');
    if (d.key_hint) o2.innerHTML += '<div data-testid="nx-key-hint" style="margin-top:8px;padding:10px 12px;border-radius:10px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;font-weight:600;white-space:normal">' + _nxEsc(d.key_hint) + '</div>';
    if (_nx.profiles.length === 1 && !document.getElementById('nx-from').value) document.getElementById('nx-from').value = _nx.profiles[0].wa_number;
  } catch (e) { out.style.color = '#B91C1C'; out.textContent = e.message; }
}

async function _nxRegisterCallback() {
  var out = document.getElementById('nx-callback-out');
  if (!confirm('Write this callback URL into the WhatsApp profile on Nexus? Receipts and replies will start arriving here.')) return;
  out.style.color = '#475569'; out.textContent = 'Registering in Nexus…';
  try {
    var r = await fetch(API + '/whatsapp/nexus/profile/callback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({}) });
    var d = await r.json(); if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    out.style.color = '#166534'; out.textContent = '✓ Registered in Nexus: ' + d.callback_url.split('?')[0];
    var cr = await fetch(API + '/whatsapp/nexus/config'); if (cr.ok) _nx.cfg = await cr.json();
  } catch (e) { out.style.color = '#B91C1C'; out.textContent = e.message; }
}

async function _nxTest(kind) {
  var phone = document.getElementById('nx-test-phone').value.trim();
  var out = document.getElementById('nx-test-out');
  if (!phone) { out.style.color = '#B91C1C'; out.textContent = 'Enter the phone number first.'; return; }
  if (!confirm('Send a real ' + (kind === 'sms' ? 'SMS' : 'WhatsApp ' + kind) + ' to ' + phone + ' via e& Nexus?')) return;
  out.style.color = '#475569'; out.textContent = 'Sending…';
  try {
    var r = await fetch(API + '/whatsapp/nexus/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ phone: phone, kind: kind, message: document.getElementById('nx-test-msg').value }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (d.success) { out.style.color = '#16A34A'; out.textContent = '✓ Accepted by Nexus (' + kind + ') → ' + d.to + (d.message_id ? ' · id ' + d.message_id : '') + '. Check the phone.'; }
    else if (d.suppressed) { out.style.color = '#92400E'; out.textContent = 'Suppressed: this is the preview environment (Safety Mode) — the same test from the live portal sends for real.'; }
    else { out.style.color = '#B91C1C'; out.textContent = '✗ ' + (d.error || 'failed') + (d.http_status ? ' (HTTP ' + d.http_status + ')' : '') + (d.response ? '\n' + JSON.stringify(d.response).slice(0, 600) : ''); }
    var cr = await fetch(API + '/whatsapp/nexus/config'); if (cr.ok) { _nx.cfg = await cr.json(); var s4 = document.querySelector('[data-testid=nx-step-4]'); if (s4) s4.outerHTML = _nxStep(4, 'Test message', !!(_nx.cfg.last_test && _nx.cfg.last_test.success), out.textContent.slice(0, 160)); }
  } catch (e) { out.style.color = '#B91C1C'; out.textContent = e.message; }
}

window.renderNexusSettings = renderNexusSettings;
