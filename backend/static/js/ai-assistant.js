/* pt.460 — Nishka AI assistant (Claude Sonnet 5.5): conversations, streaming answers, access control */
var _ai = { sessions: [], current: null, busy: false, access: null };

function _aiEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; }); }
function _aiMd(s) {
  // tiny markdown: **bold**, line breaks, "1." lists, • bullets
  var h = _aiEsc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code style="background:#F1F5F9;padding:0 4px;border-radius:4px">$1</code>');
  return h.replace(/\n/g, '<br>');
}

async function renderAiAssistant(c) {
  c.innerHTML = '<div style="padding:30px;text-align:center;color:#888"><span class="loading"></span> Opening the assistant…</div>';
  try {
    var r = await fetch(API + '/ai/assistant/access');
    var a = await r.json();
    _ai.access = a;
    if (!a.allowed) {
      c.innerHTML = '<div class="card" style="padding:24px;max-width:620px"><div style="font-weight:800;font-size:16px;color:#1A1A2E">Nishka AI assistant</div><div style="margin-top:8px;color:#92400E;background:#FFFBEB;border:1px solid #FDE68A;padding:10px 12px;border-radius:8px;font-size:13px" data-testid="ai-denied">' + _aiEsc(a.reason || 'Not available for your role yet') + '</div>' + (a.can_manage ? _aiAccessPanel() : '') + '</div>';
      return;
    }
    var sr = await fetch(API + '/ai/assistant/sessions');
    _ai.sessions = ((await sr.json()).rows) || [];
    if (!_ai.sessions.length) { var ns = await fetch(API + '/ai/assistant/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); _ai.sessions = [await ns.json()]; }
    _ai.current = _ai.sessions[0].session_id;
    if (window._aiOpenSession) { var want = window._aiOpenSession; window._aiOpenSession = null; if (_ai.sessions.some(function (x) { return x.session_id === want; })) _ai.current = want; }
    _aiLayout(c);
    await _aiLoadMessages();
    var slot = document.getElementById('ai-briefing-slot'); if (slot) slot.innerHTML = await _aiBriefingCard();
  } catch (e) { c.innerHTML = '<div class="card" style="padding:20px;color:#B91C1C">Could not open the assistant: ' + _aiEsc(e.message) + '</div>'; }
}

function _aiAccessPanel() {
  var a = _ai.access || {};
  var cur = a.access || 'admins';
  return '<div style="margin-top:14px;border-top:1px solid #F1F5F9;padding-top:12px" data-testid="ai-access-panel"><div style="font-size:12px;font-weight:800;color:#64748b;text-transform:uppercase;letter-spacing:.4px">Who may use the assistant</div>'
    + '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">' + [['admins', 'Admins only (testing)'], ['management', 'Management & head office'], ['everyone', 'Everyone who signs in']].map(function (o) {
      var on = cur === o[0];
      return '<button onclick="_aiSetAccess(\'' + o[0] + '\')" data-testid="ai-access-' + o[0] + '" style="border:1.5px solid ' + (on ? '#7E22CE' : '#E2E8F0') + ';background:' + (on ? '#7E22CE' : '#fff') + ';color:' + (on ? '#fff' : '#334155') + ';padding:5px 12px;border-radius:999px;font-size:12px;font-weight:700;cursor:pointer">' + o[1] + '</button>';
    }).join('') + '</div><div style="font-size:11px;color:#94A3B8;margin-top:6px">Answers always stay inside the branches the person is allowed to see. Model: ' + _aiEsc(a.model || 'Claude Sonnet 5.5') + '.</div>' + _aiWaPanel(a) + '</div>';
}

/* pt.530 — WhatsApp: who may ask, switched-off profiles, the collection in "what is the sale for today?" */
function _aiPills(key, cur, opts) {
  return '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">' + opts.map(function (o) {
    var on = cur === o[0];
    return '<button onclick="_aiSetSetting(\'' + key + '\',\'' + o[0] + '\')" data-testid="ai-' + key.replace(/_/g, '-') + '-' + o[0].replace(/_/g, '-') + '" style="border:1.5px solid ' + (on ? '#0F766E' : '#E2E8F0') + ';background:' + (on ? '#0F766E' : '#fff') + ';color:' + (on ? '#fff' : '#334155') + ';padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:700;cursor:pointer">' + o[1] + '</button>';
  }).join('') + '</div>';
}

/* pt.640 — what each voice-reply choice does, in one line */
function _aiVoiceNote(mode) {
  return ({ off: 'Every answer is text only.',
    voice_note: 'After the text, the same answer comes as a WhatsApp voice note. If WhatsApp refuses the voice note, a link that plays it is sent instead.',
    listen_link: 'The text ends with a “Listen” link that plays the answer (kept 7 days; anyone holding the link can play it).' })[mode] || '';
}

function _aiWaPanel(a) {
  var lbl = function (t) { return '<div style="font-size:11.5px;font-weight:800;color:#475569;margin-top:10px">' + t + '</div>'; };
  return '<div data-testid="ai-wa-panel" style="margin-top:12px;padding-top:10px;border-top:1px dashed #E2E8F0"><div style="font-size:12px;font-weight:800;color:#64748b;text-transform:uppercase;letter-spacing:.4px">WhatsApp replies</div>'
    + lbl('Who may ask on WhatsApp') + _aiPills('whatsapp_access', a.whatsapp_access || 'management', [['management', 'Management (as above)'], ['everyone', 'Every staff member']])
    + '<div style="font-size:11px;color:#94A3B8;margin-top:4px">Staff get their own tickets, procurement requests (with Procurement access) and HR policies — sales stay with management.</div>'
    + lbl('Switched-off profiles') + _aiPills('inactive_mode', a.inactive_mode || 'full', [['full', 'Answer normally'], ['sales_only', 'Sales questions only'], ['note', "Short 'profile inactive' note"]])
    + lbl('Language of the answer') + _aiPills('reply_language', a.reply_language || 'english', [['english', 'Always English'], ['same', 'Same language as the question'], ['both', 'English + Malayalam']])
    + '<div data-testid="ai-reply-language-note" style="font-size:11px;color:#94A3B8;margin-top:4px">Questions are understood in English and Malayalam — typed in Malayalam, typed in English letters, or sent as a voice message. This only sets the language the answer is written in.</div>'
    + lbl('Voice reply') + _aiPills('voice_reply', a.voice_reply || 'off', [['off', 'Text only'], ['voice_note', 'Text + voice note'], ['listen_link', 'Text + a Listen link']])
    + '<div data-testid="ai-voice-reply-note" style="font-size:11px;color:#94A3B8;margin-top:4px">' + _aiVoiceNote(a.voice_reply || 'off') + '</div>'
    + lbl('Collection in “what is the sale for today?”') + '<div style="display:flex;gap:6px;margin-top:6px"><input id="ai-featured-input" data-testid="ai-featured-input" data-keep-case="1" value="' + _aiEsc(a.featured_collection || '') + '" placeholder="e.g. Spark of Diwali" style="flex:1;padding:5px 9px;border:1px solid #E2E8F0;border-radius:8px;font-size:12px">'
    + '<button class="btn" data-testid="ai-featured-save" onclick="_aiSetSetting(\'featured_collection\',document.getElementById(\'ai-featured-input\').value)" style="font-size:11.5px;border:1px solid #CBD5E1">Save</button></div>'
    + '<div id="ai-wa-msg" data-testid="ai-wa-msg" style="font-size:11px;color:#047857;margin-top:4px;min-height:14px"></div></div>';
}

async function _aiSetSetting(key, value) {
  try {
    var body = {}; body[key] = value;
    var r = await fetch(API + '/ai/assistant/access', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    Object.assign(_ai.access, { whatsapp_access: d.whatsapp_access, inactive_mode: d.inactive_mode, featured_collection: d.featured_collection, reply_language: d.reply_language, voice_reply: d.voice_reply });
    var p = document.querySelector('[data-testid=ai-access-panel]'); if (p) p.outerHTML = _aiAccessPanel();
    var m = document.getElementById('ai-wa-msg'); if (m) m.textContent = 'Saved.';
  } catch (e) { alert('Could not save: ' + e.message); }
}

async function _aiSetAccess(level) {
  try {
    var r = await fetch(API + '/ai/assistant/access', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ access: level }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _ai.access.access = d.access;
    var p = document.querySelector('[data-testid=ai-access-panel]'); if (p) p.outerHTML = _aiAccessPanel();
  } catch (e) { alert('Could not change access: ' + e.message); }
}

function _aiLayout(c) {
  c.innerHTML = '<div data-testid="ai-page" style="display:grid;grid-template-columns:260px 1fr;gap:14px;height:calc(100vh - 150px);min-height:520px">'
    + '<div class="card" style="padding:12px;display:flex;flex-direction:column;overflow:hidden">'
    + '<button class="btn btn-primary" onclick="_aiNewSession()" data-testid="ai-new-session" style="font-size:12.5px;width:100%">+ New conversation</button>'
    + '<div id="ai-sessions" data-testid="ai-sessions" style="overflow:auto;margin-top:10px;flex:1"></div>'
    + (_ai.access && _ai.access.can_manage ? _aiAccessPanel() : '')
    + '</div>'
    + '<div class="card" style="padding:0;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="padding:12px 16px;border-bottom:1px solid #F1F5F9;display:flex;align-items:center;gap:10px"><div style="width:30px;height:30px;border-radius:50%;background:#7E22CE;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800">N</div><div><div style="font-weight:800;color:#1A1A2E">Nishka AI</div><div style="font-size:11px;color:#94A3B8">Sales · walk-ins · incentives · scheme customers · staff · SOP policies — from your live data, inside your branches</div></div></div>'
    + '<div id="ai-briefing-slot"></div>'
    + '<div id="ai-messages" data-testid="ai-messages" style="flex:1;overflow:auto;padding:16px;background:#FAFAFA"></div>'
    + '<div style="padding:10px 12px;border-top:1px solid #F1F5F9;display:flex;gap:8px;align-items:flex-end">'
    + '<textarea id="ai-input" data-testid="ai-input" data-keep-case="1" rows="2" placeholder="Ask anything… e.g. “How is Hamdan doing this month vs last month?”, “Who leads scheme sign-ups in October?”, “What is the leave policy?”" style="flex:1;padding:10px 12px;border:1px solid #E2E8F0;border-radius:10px;font-size:13.5px;resize:none;font-family:inherit" onkeydown="if(event.key===\'Enter\'&&!event.shiftKey){event.preventDefault();_aiSend();}"></textarea>'
    + '<button class="btn btn-primary" id="ai-send" data-testid="ai-send" onclick="_aiSend()" style="font-size:13px;padding:10px 18px">Ask</button></div></div></div>';
  _aiRenderSessions();
}

function _aiRenderSessions() {
  var el = document.getElementById('ai-sessions'); if (!el) return;
  el.innerHTML = _ai.sessions.map(function (s) {
    var on = s.session_id === _ai.current;
    return '<div onclick="_aiOpen(\'' + s.session_id + '\')" data-testid="ai-session-' + s.session_id + '" style="padding:8px 10px;border-radius:8px;cursor:pointer;background:' + (on ? '#F3E8FF' : 'transparent') + ';display:flex;gap:6px;align-items:center">'
      + '<div style="flex:1;min-width:0"><div style="font-size:12.5px;font-weight:' + (on ? '800' : '600') + ';color:#1A1A2E;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + (s.context ? '📎 ' : '') + _aiEsc(s.title || 'New conversation') + '</div><div style="font-size:10.5px;color:#94A3B8">' + (s.message_count || 0) + ' messages · ' + _aiEsc(fmtDate(s.updated_at)) + '</div></div>'
      + '<button onclick="event.stopPropagation();_aiDelete(\'' + s.session_id + '\')" title="Delete" style="border:0;background:transparent;color:#CBD5E1;cursor:pointer;font-size:14px">×</button></div>';
  }).join('');
}

async function _aiNewSession() {
  var r = await fetch(API + '/ai/assistant/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  var s = await r.json();
  _ai.sessions.unshift(s); _ai.current = s.session_id; _aiRenderSessions(); await _aiLoadMessages();
  var inp = document.getElementById('ai-input'); if (inp) inp.focus();
}
async function _aiOpen(sid) { _ai.current = sid; _aiRenderSessions(); await _aiLoadMessages(); }
async function _aiDelete(sid) {
  if (!confirm('Delete this conversation?')) return;
  await fetch(API + '/ai/assistant/sessions/' + sid, { method: 'DELETE' });
  _ai.sessions = _ai.sessions.filter(function (s) { return s.session_id !== sid; });
  if (!_ai.sessions.length) return _aiNewSession();
  if (_ai.current === sid) _ai.current = _ai.sessions[0].session_id;
  _aiRenderSessions(); await _aiLoadMessages();
}

async function _aiLoadMessages() {
  var box = document.getElementById('ai-messages'); if (!box) return;
  box.innerHTML = '<div style="color:#94A3B8;font-size:12px">Loading…</div>';
  var sid = _ai.current, seq = (_ai._loadSeq = (_ai._loadSeq || 0) + 1);
  var r = await fetch(API + '/ai/assistant/sessions/' + sid + '/messages');
  var d = await r.json();
  if (seq !== _ai._loadSeq || sid !== _ai.current || _ai.busy) return;  // a newer load or a send in flight owns the box now
  if (!r.ok) { box.innerHTML = '<div style="color:#B91C1C">' + _aiEsc(d.detail || 'Could not load') + '</div>'; return; }
  box.innerHTML = (d.rows || []).length ? d.rows.map(_aiBubble).join('') : '<div data-testid="ai-empty" style="color:#64748b;font-size:13px;line-height:1.6;max-width:640px"><b>Try asking:</b><br>• “Turnover and GP for all stores this month vs last month”<br>• “Who is closest to the next incentive slab in Karama?”<br>• “How many scheme customers are overdue, and who leads new schemes in November?”<br>• “What is the probation policy?”</div>';
  box.scrollTop = box.scrollHeight;
}

function _aiBubble(m) {
  var user = m.role === 'user';
  return '<div data-testid="ai-msg-' + m.role + '" style="display:flex;justify-content:' + (user ? 'flex-end' : 'flex-start') + ';margin-bottom:10px"><div style="max-width:78%;padding:10px 14px;border-radius:14px;font-size:13.5px;line-height:1.55;' + (user ? 'background:#7E22CE;color:#fff;border-bottom-right-radius:4px' : 'background:#fff;border:1px solid #E2E8F0;color:#1A1A2E;border-bottom-left-radius:4px') + '">' + _aiMd(m.content) + (m.intent && !user ? '<div style="font-size:10px;color:#94A3B8;margin-top:6px">' + _aiEsc(String(m.intent).replace(/_/g, ' ')) + '</div>' : '') + '</div></div>';
}

async function _aiSend() {
  if (_ai.busy) return;
  var inp = document.getElementById('ai-input'), box = document.getElementById('ai-messages'), btn = document.getElementById('ai-send');
  var q = (inp.value || '').trim(); if (!q) return;
  _ai.busy = true; btn.disabled = true; btn.innerHTML = '<span class="loading"></span>'; inp.value = '';
  var empty = box.querySelector('[data-testid=ai-empty]'); if (empty) empty.remove();
  box.insertAdjacentHTML('beforeend', _aiBubble({ role: 'user', content: q }));
  var id = 'ai-live-' + Date.now();
  box.insertAdjacentHTML('beforeend', '<div data-testid="ai-msg-assistant" style="display:flex;margin-bottom:10px"><div id="' + id + '" style="max-width:78%;padding:10px 14px;border-radius:14px;border-bottom-left-radius:4px;background:#fff;border:1px solid #E2E8F0;color:#1A1A2E;font-size:13.5px;line-height:1.55"><span style="color:#94A3B8">Thinking…</span></div></div>');
  box.scrollTop = box.scrollHeight;
  var live = document.getElementById(id), text = '', intent = '';
  try {
    var r = await fetch(API + '/ai/assistant/sessions/' + _ai.current + '/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: q, stream: true }) });
    if (!r.ok) { var e = await r.json().catch(function () { return {}; }); throw new Error(e.detail || 'HTTP ' + r.status); }
    var reader = r.body.getReader(), dec = new TextDecoder(), buf = '';
    while (true) {
      var chunk = await reader.read(); if (chunk.done) break;
      buf += dec.decode(chunk.value, { stream: true });
      var parts = buf.split('\n\n'); buf = parts.pop();
      parts.forEach(function (blk) {
        var ev = (blk.match(/^event: (.*)$/m) || [])[1], data = (blk.match(/^data: (.*)$/m) || [])[1];
        if (!ev || !data) return;
        var j = {}; try { j = JSON.parse(data); } catch (x) { return; }
        if (ev === 'meta') intent = j.intent || '';
        if (ev === 'delta') { text += j.t || ''; live.innerHTML = _aiMd(text); box.scrollTop = box.scrollHeight; }
        if (ev === 'done') { text = j.answer || text; live.innerHTML = _aiMd(text) + '<div style="font-size:10px;color:#94A3B8;margin-top:6px">' + _aiEsc(String(j.intent || intent).replace(/_/g, ' ')) + '</div>'; }
      });
    }
    if (!text) live.innerHTML = '<span style="color:#B91C1C">No answer came back — please try again.</span>';
    var sr = await fetch(API + '/ai/assistant/sessions'); _ai.sessions = ((await sr.json()).rows) || _ai.sessions; _aiRenderSessions();
  } catch (e) { live.innerHTML = '<span style="color:#B91C1C">' + _aiEsc(e.message) + '</span>'; }
  _ai.busy = false; btn.disabled = false; btn.textContent = 'Ask'; inp.focus();
}

/* pt.460 — plain-English note under an upload result: polls /ai/upload-summary until Claude has written it */
async function aiUploadSummaryBox(container, kind, ref) {
  if (!container || !ref) return;
  var id = 'ai-sum-' + ref;
  var old = document.getElementById(id); if (old) old.remove();
  container.insertAdjacentHTML('afterend', '<div id="' + id + '" data-testid="ai-upload-summary" style="margin-top:8px;border:1px solid #E9D5FF;background:#FAF5FF;border-radius:10px;padding:10px 12px;font-size:12.5px;color:#3B0764;line-height:1.5"><b>AI summary</b> <span style="color:#7E22CE">· Claude is reading this upload…</span></div>');
  var el = document.getElementById(id);
  for (var i = 0; i < 20; i++) {
    await new Promise(function (r) { setTimeout(r, i === 0 ? 2500 : 3000); });
    try {
      var r = await fetch(API + '/ai/upload-summary?kind=' + encodeURIComponent(kind) + '&ref=' + encodeURIComponent(ref));
      var d = await r.json();
      if (d.ready) { el.innerHTML = '<b>AI summary</b> <span style="color:#94A3B8;font-size:11px">· ' + _aiEsc(d.model || 'Claude') + '</span><div style="margin-top:4px;white-space:pre-wrap">' + _aiEsc(d.summary) + '</div>'
        + '<button class="btn" onclick="aiAskAbout(\'' + _aiEsc(kind) + '\',\'' + _aiEsc(ref) + '\',\'' + _aiEsc(d.title || kind) + '\')" data-testid="ai-ask-about-upload" style="margin-top:8px;font-size:12px;border:1px solid #7E22CE;color:#7E22CE;background:#fff">Ask Nishka about this upload →</button>'; return; }
      if (d.error) { el.innerHTML = '<b>AI summary</b> <span style="color:#B91C1C">· not available (' + _aiEsc(d.error) + ')</span>'; return; }
    } catch (e) { /* keep polling */ }
  }
  el.innerHTML = '<b>AI summary</b> <span style="color:#94A3B8">· still being written — it appears in the upload history shortly</span>';
}

/* pt.461 — open the assistant on a conversation that carries the report / briefing as context */
async function aiAskAbout(kind, ref, title) {
  try {
    var r = await fetch(API + '/ai/assistant/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: 'About: ' + (title || kind), context: { kind: kind, ref: ref } }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    window._aiOpenSession = d.session_id;
    navigate('ai-assistant');
  } catch (e) { alert('Could not open the assistant: ' + e.message); }
}

/* pt.461 — Today's briefing card (company note for HO / directors, own store for store heads) */
async function _aiBriefingCard() {
  try {
    var r = await fetch(API + '/ai/briefing/latest'); var d = await r.json();
    _ai.briefing = d;
    var b = d.briefing;
    if (!b && !d.can_manage) return '';
    var manage = d.can_manage ? '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;align-items:center">'
      + '<button class="btn" onclick="_aiBriefingPreview()" data-testid="ai-briefing-preview" style="font-size:11.5px;border:1px solid #CBD5E1">Preview today\'s note</button>'
      + '<button class="btn" onclick="_aiBriefingSend()" data-testid="ai-briefing-send" style="font-size:11.5px;border:1px solid #CBD5E1">Send now</button>'
      + '<label style="font-size:11.5px;color:#475569;display:flex;gap:4px;align-items:center;margin-left:auto"><input type="checkbox" id="ai-briefing-enabled" data-testid="ai-briefing-enabled" ' + ((_ai.access || {}).briefing_enabled === false ? '' : 'checked') + ' onchange="_aiBriefingToggle(this.checked)"> 10:00 daily</label></div>' : '';
    var body = b ? '<div style="white-space:pre-wrap;font-size:12.5px;line-height:1.55;color:#1A1A2E;margin-top:6px" data-testid="ai-briefing-text">' + _aiEsc(b.text) + '</div>'
      + '<div style="display:flex;gap:8px;align-items:center;margin-top:8px"><span style="font-size:11px;color:#94A3B8">' + _aiEsc(b.title) + ' · to ' + (b.recipients || 0) + ' people</span>'
      + '<button class="btn" onclick="aiAskAbout(\'briefing\',\'' + _aiEsc(b.briefing_id) + '\',\'' + _aiEsc(b.title) + '\')" data-testid="ai-ask-about-briefing" style="font-size:11.5px;border:1px solid #7E22CE;color:#7E22CE;background:#fff;margin-left:auto">Ask about this briefing →</button></div>'
      : '<div style="font-size:12px;color:#64748b;margin-top:4px">No briefing yet — the first one goes out at 10:00 UAE, or preview it now.</div>';
    return '<div data-testid="ai-briefing-card" style="margin:12px 16px 0;border:1px solid #FDE68A;background:#FFFBEB;border-radius:12px;padding:10px 14px"><div style="display:flex;align-items:center;gap:8px"><span style="font-weight:800;color:#92400E;font-size:12.5px">☀ Morning briefing</span><span style="font-size:11px;color:#B45309">Claude · 10:00 UAE · in-app + WhatsApp</span>'
      + '<button onclick="var x=document.getElementById(\'ai-briefing-body\');x.style.display=x.style.display===\'none\'?\'block\':\'none\'" data-testid="ai-briefing-toggle" style="margin-left:auto;border:0;background:transparent;color:#92400E;cursor:pointer;font-size:12px">show / hide</button></div>'
      + '<div id="ai-briefing-body">' + body + manage + '<div id="ai-briefing-out" data-testid="ai-briefing-out" style="font-size:12px;color:#475569;margin-top:6px;white-space:pre-wrap"></div></div></div>';
  } catch (e) { return ''; }
}
async function _aiBriefingPreview() {
  var out = document.getElementById('ai-briefing-out'); out.textContent = 'Claude is writing the company note (about 15 s)…';
  try {
    var r = await fetch(API + '/ai/briefing/run?dry_run=true&only=company', { method: 'POST' }); var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var x = (d.results || [])[0] || {};
    out.textContent = x.text ? ('PREVIEW (not sent, ' + x.recipients + ' recipients):\n' + x.text) : ('Could not write it: ' + (x.error || x.skipped || '?'));
  } catch (e) { out.textContent = e.message; }
}
async function _aiBriefingSend() {
  if (!confirm('Send the morning briefing NOW to head office / directors and every store manager (in-app + WhatsApp)?')) return;
  var out = document.getElementById('ai-briefing-out'); out.textContent = 'Writing and sending (company + every store, ~1–2 min)…';
  try {
    var r = await fetch(API + '/ai/briefing/run?dry_run=false&force=true', { method: 'POST' }); var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var started = Date.now();
    var poll = async function () {
      var h = await (await fetch(API + '/ai/briefing/history?limit=20')).json();
      var rows = (h.rows || []).filter(function (x) { return x.date === d.date && !x.dry_run && new Date(x.created_at).getTime() >= started - 60000; });
      out.textContent = 'Sent so far: ' + (rows.length ? rows.map(function (x) { return x.scope + ' (' + x.recipients + ')'; }).join(', ') : '— writing…');
      if (Date.now() - started < 240000 && rows.length < 8) { setTimeout(poll, 8000); return; }
      var card = document.querySelector('[data-testid=ai-briefing-card]'); if (card) card.outerHTML = await _aiBriefingCard();
    };
    setTimeout(poll, 10000);
  } catch (e) { out.textContent = e.message; }
}
async function _aiBriefingToggle(on) {
  var r = await fetch(API + '/ai/assistant/access', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ briefing_enabled: !!on }) });
  var d = await r.json(); if (r.ok) _ai.access.briefing_enabled = d.briefing_enabled; else alert(d.detail || 'Could not change');
}

window.renderAiAssistant = renderAiAssistant;
window.aiUploadSummaryBox = aiUploadSummaryBox;
window.aiAskAbout = aiAskAbout;
