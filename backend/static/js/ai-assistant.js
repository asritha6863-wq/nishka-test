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
    _aiLayout(c);
    await _aiLoadMessages();
  } catch (e) { c.innerHTML = '<div class="card" style="padding:20px;color:#B91C1C">Could not open the assistant: ' + _aiEsc(e.message) + '</div>'; }
}

function _aiAccessPanel() {
  var a = _ai.access || {};
  var cur = a.access || 'admins';
  return '<div style="margin-top:14px;border-top:1px solid #F1F5F9;padding-top:12px" data-testid="ai-access-panel"><div style="font-size:12px;font-weight:800;color:#64748b;text-transform:uppercase;letter-spacing:.4px">Who may use the assistant</div>'
    + '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">' + [['admins', 'Admins only (testing)'], ['management', 'Management & head office'], ['everyone', 'Everyone who signs in']].map(function (o) {
      var on = cur === o[0];
      return '<button onclick="_aiSetAccess(\'' + o[0] + '\')" data-testid="ai-access-' + o[0] + '" style="border:1.5px solid ' + (on ? '#7E22CE' : '#E2E8F0') + ';background:' + (on ? '#7E22CE' : '#fff') + ';color:' + (on ? '#fff' : '#334155') + ';padding:5px 12px;border-radius:999px;font-size:12px;font-weight:700;cursor:pointer">' + o[1] + '</button>';
    }).join('') + '</div><div style="font-size:11px;color:#94A3B8;margin-top:6px">Answers always stay inside the branches the person is allowed to see. Model: ' + _aiEsc(a.model || 'Claude Sonnet 5.5') + '.</div></div>';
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
      + '<div style="flex:1;min-width:0"><div style="font-size:12.5px;font-weight:' + (on ? '800' : '600') + ';color:#1A1A2E;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + _aiEsc(s.title || 'New conversation') + '</div><div style="font-size:10.5px;color:#94A3B8">' + (s.message_count || 0) + ' messages · ' + _aiEsc(fmtDate(s.updated_at)) + '</div></div>'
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
  var r = await fetch(API + '/ai/assistant/sessions/' + _ai.current + '/messages');
  var d = await r.json();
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
      if (d.ready) { el.innerHTML = '<b>AI summary</b> <span style="color:#94A3B8;font-size:11px">· ' + _aiEsc(d.model || 'Claude') + '</span><div style="margin-top:4px;white-space:pre-wrap">' + _aiEsc(d.summary) + '</div>'; return; }
      if (d.error) { el.innerHTML = '<b>AI summary</b> <span style="color:#B91C1C">· not available (' + _aiEsc(d.error) + ')</span>'; return; }
    } catch (e) { /* keep polling */ }
  }
  el.innerHTML = '<b>AI summary</b> <span style="color:#94A3B8">· still being written — it appears in the upload history shortly</span>';
}

window.renderAiAssistant = renderAiAssistant;
window.aiUploadSummaryBox = aiUploadSummaryBox;
