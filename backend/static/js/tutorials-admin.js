// pt.597 — Tutorials: the step-by-step module guides staff read inside the app (English · Malayalam · Tagalog · Hindi).
// HR / admins: prepare translations · preview · download PDF / PowerPoint to share yourself · send in the app (bell + WhatsApp link
// that opens the guide in the app, never the file) · see who opened / finished · remind the ones who did not open it.
// pt.598 — quiz results (first try) per guide · new-joiner pack (their guides on day one, automatically).
function _tuEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch])); }
function _tuDt(s) { if (!s) return ''; const d = new Date(s); return isNaN(d) ? '' : d.toLocaleDateString('en-GB', {timeZone: 'Asia/Dubai'}) + ' ' + d.toLocaleTimeString('en-GB', {timeZone: 'Asia/Dubai', hour: '2-digit', minute: '2-digit'}); }
function _tuLabels(s) { return _tuEsc(s).replace(/\[\[(.+?)\]\]/g, '<b>$1</b>'); }
let _tuState = {langs: [], tutorials: [], stores: [], sendKey: ''};
const _TU_ROLES = [['employee', 'Staff'], ['manager', 'Store managers'], ['director', 'Store directors'], ['hod', 'HODs'], ['hr', 'HR']];
const _TU_ST = {'ready': ['#065F46', '#D1FAE5'], 'translating': ['#92400E', '#FEF3C7'], 'not made yet': ['#64748B', '#F1F5F9'], 'out of date': ['#9A3412', '#FFEDD5'], 'failed': ['#B91C1C', '#FEE2E2']};

async function renderTutorialsAdmin(c) {
  c.innerHTML = '<div data-testid="tu-page" style="max-width:1100px">'
    + '<p style="font-size:13px;color:#4B5563;margin:0 0 14px">Staff open these guides in the app: <b>Profile → User Manual</b>. Each person only sees the guides of the modules they can open. '
    + 'The guides never leave the app for staff — screenshots are blocked on phones and every screen carries the person\'s ID. Only HR and admins can download the PDF / PowerPoint.</p>'
    + '<div id="tu-msg" data-testid="tu-msg" style="display:none"></div><div id="tu-table">Loading…</div>'
    + '<div id="tu-send" data-testid="tu-send-card" style="display:none;margin-top:18px"></div>'
    + '<div id="tu-quiz" data-testid="tu-quiz" style="margin-top:18px"></div>'
    + '<div class="card" style="margin-top:18px;padding:16px"><h3 style="margin:0 0 10px;font-size:15px">Sent in the app</h3><div id="tu-sends" data-testid="tu-sends">Loading…</div></div>'
    + '<div class="card" style="margin-top:18px;padding:16px" data-testid="tu-joiner-card"><h3 style="margin:0 0 4px;font-size:15px">New joiner pack</h3>'
    + '<p style="font-size:12.5px;color:#6B7280;margin:0 0 10px">On their first day every new employee gets an app alert + WhatsApp with the guides of the modules they can open. '
    + 'First day = the joining date on their record (or the day their account is made, if that is later).</p><div id="tu-joiners" data-testid="tu-joiners">Loading…</div></div>'
    + '<div id="tu-preview" data-testid="tu-preview" style="margin-top:18px"></div></div>';
  await tuLoad();
  tuLoadSends();
  tuLoadJoiners();
}

function _tuMsg(text, ok) {
  const m = document.getElementById('tu-msg'); if (!m) return;
  m.style.cssText = text ? 'padding:9px 12px;border-radius:8px;font-size:13px;font-weight:600;margin-bottom:12px;background:' + (ok ? '#ECFDF5;color:#065F46' : '#FEF2F2;color:#B91C1C') : 'display:none';
  m.textContent = text || '';
}

async function tuLoad() {
  const box = document.getElementById('tu-table'); if (!box) return;
  try {
    const r = await fetch(API + '/tutorials/admin/status', {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tuState = {..._tuState, langs: d.langs, tutorials: d.tutorials, stores: d.stores};
    const other = d.langs.filter(l => l.code !== 'en');
    let h = '<div style="display:flex;gap:10px;align-items:center;margin-bottom:10px"><button class="btn btn-outline" onclick="tuTranslate(\'\',\'\',false)" data-testid="tu-translate-all">Prepare missing translations</button>'
      + '<span style="font-size:12px;color:#6B7280">Made once by AI from the English text and kept until the English changes. Click a language to make it again.</span></div>';
    h += '<table class="data-table" data-testid="tu-table" style="width:100%"><tr><th>Guide</th><th>Steps</th>' + other.map(l => '<th>' + _tuEsc(l.name) + '</th>').join('') + '<th>Opened / finished</th><th>Quiz all right / taken</th><th>Download</th><th></th></tr>';
    d.tutorials.forEach(t => {
      h += '<tr data-testid="tu-row-' + t.key + '"><td><b>' + _tuEsc(t.title) + '</b><div style="font-size:11.5px;color:#6B7280">' + _tuEsc(t.summary) + '</div></td><td>' + t.steps + '</td>';
      other.forEach(l => {
        const st = t.langs[l.code] || 'not made yet', [fg, bg] = _TU_ST[st] || _TU_ST['not made yet'];
        h += '<td><a href="#" onclick="tuTranslate(\'' + t.key + '\',\'' + l.code + '\',true);return false;" title="Make this translation again" data-testid="tu-lang-' + t.key + '-' + l.code
          + '" style="font-size:11.5px;font-weight:700;padding:3px 8px;border-radius:999px;text-decoration:none;color:' + fg + ';background:' + bg + '">' + _tuEsc(st) + '</a></td>';
      });
      h += '<td data-testid="tu-opened-' + t.key + '">' + t.opened + ' / ' + t.finished + '</td>'
        + '<td><a href="#" onclick="tuQuiz(\'' + t.key + '\');return false;" data-testid="tu-quiz-' + t.key + '" title="Who took the quiz and which questions they miss">' + t.quiz_full + ' / ' + t.quiz_taken + '</a></td>'
        + '<td style="white-space:nowrap"><select id="tu-dl-lang-' + t.key + '" data-testid="tu-dl-lang-' + t.key + '" style="padding:4px">' + d.langs.map(l => '<option value="' + l.code + '">' + _tuEsc(l.label) + '</option>').join('') + '</select> '
        + '<button class="btn btn-outline" style="padding:4px 9px" onclick="tuDownload(\'' + t.key + '\',\'pdf\')" data-testid="tu-dl-pdf-' + t.key + '">PDF</button> '
        + '<button class="btn btn-outline" style="padding:4px 9px" onclick="tuDownload(\'' + t.key + '\',\'pptx\')" data-testid="tu-dl-pptx-' + t.key + '">PowerPoint</button></td>'
        + '<td style="white-space:nowrap"><button class="btn btn-outline" style="padding:4px 9px" onclick="tuPreview(\'' + t.key + '\',\'en\')" data-testid="tu-preview-' + t.key + '">Preview</button> '
        + '<button class="btn btn-primary" style="padding:4px 10px" onclick="tuSendForm(\'' + t.key + '\')" data-testid="tu-send-' + t.key + '">Send</button></td></tr>';
    });
    box.innerHTML = h + '</table>';
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C" data-testid="tu-error">' + _tuEsc(e.message) + '</p>'; }
}

async function tuTranslate(key, lang, force) {
  try {
    const r = await fetch(API + '/tutorials/admin/translate', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key, lang, force})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tuMsg(d.message, true);
    setTimeout(tuLoad, 1500); setTimeout(tuLoad, 25000); setTimeout(tuLoad, 60000);
  } catch (e) { _tuMsg(e.message, false); }
}

function tuDownload(key, fmt) {
  const lang = (document.getElementById('tu-dl-lang-' + key) || {}).value || 'en';
  window.open(API + '/tutorials/' + key + '/download?fmt=' + fmt + '&lang=' + lang, '_blank');
}

async function tuPreview(key, lang) {
  const box = document.getElementById('tu-preview'); if (!box) return;
  box.innerHTML = '<div class="card" style="padding:16px">Loading…</div>';
  try {
    const r = await fetch(API + '/tutorials/' + key + '?lang=' + lang, {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div class="card" style="padding:16px"><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><h3 style="margin:0;font-size:16px;flex:1">' + _tuEsc(d.title) + '</h3>'
      + _tuState.langs.map(l => '<button class="btn ' + (l.code === lang ? 'btn-primary' : 'btn-outline') + '" style="padding:3px 10px" onclick="tuPreview(\'' + key + '\',\'' + l.code + '\')" data-testid="tu-preview-lang-' + l.code + '">' + _tuEsc(l.label) + '</button>').join('')
      + '<button class="btn btn-outline" style="padding:3px 10px" onclick="document.getElementById(\'tu-preview\').innerHTML=\'\'" data-testid="tu-preview-close">Close</button></div>';
    if (d.translating) h += '<p style="font-size:12.5px;color:#92400E;background:#FEF3C7;padding:8px;border-radius:8px">This language is still being prepared — showing English.</p>';
    h += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px">';
    d.steps.forEach((s, i) => {
      h += '<div style="border:1px solid #F3C3D0;border-radius:12px;padding:12px" data-testid="tu-preview-step-' + i + '"><div style="font-size:10.5px;font-weight:800;color:#C04365;letter-spacing:1px">STEP ' + (i + 1) + ' OF ' + d.steps.length
        + (s.who === 'managers' ? ' · MANAGERS' : '') + '</div><div style="font-weight:800;margin:3px 0 6px">' + _tuEsc(s.title) + '</div><div style="font-size:12.5px;line-height:1.5;color:#374151">' + _tuLabels(s.body) + '</div>'
        + (s.image_url ? '<img src="' + authUrl(window.location.origin + s.image_url) + '" style="width:100%;margin-top:8px;border-radius:10px;border:1px solid #eee" alt="">' : '') + '</div>';
    });
    box.innerHTML = h + '</div></div>';
    box.scrollIntoView({behavior: 'smooth'});
  } catch (e) { box.innerHTML = '<div class="card" style="padding:16px;color:#B91C1C">' + _tuEsc(e.message) + '</div>'; }
}

function tuSendForm(key) {
  const t = _tuState.tutorials.find(x => x.key === key), box = document.getElementById('tu-send'); if (!t || !box) return;
  _tuState.sendKey = key;
  const cb = (name, v, label) => '<label style="display:inline-flex;gap:5px;align-items:center;margin:0 12px 6px 0;font-size:12.5px"><input type="checkbox" name="' + name + '" value="' + _tuEsc(v) + '" data-testid="tu-' + name + '-' + _tuEsc(v) + '"> ' + _tuEsc(label) + '</label>';
  box.style.display = '';
  box.innerHTML = '<div class="card" style="padding:16px;border:2px solid #F3C3D0"><h3 style="margin:0 0 4px;font-size:15px">Send “' + _tuEsc(t.title) + '”</h3>'
    + '<p style="font-size:12px;color:#6B7280;margin:0 0 10px">Each person gets an app alert + a WhatsApp link that opens the guide in the app. Only people who can open this module get it.</p>'
    + '<label style="font-size:13px;font-weight:700"><input type="checkbox" id="tu-everyone" data-testid="tu-everyone" onchange="tuAudienceChanged()"> Everyone who uses this module</label>'
    + '<div id="tu-pick" style="margin-top:10px"><div style="font-size:12px;font-weight:700;color:#C04365;margin-bottom:4px">STORES</div>' + _tuState.stores.map(s => cb('store', s, s)).join('')
    + '<div style="font-size:12px;font-weight:700;color:#C04365;margin:8px 0 4px">JOBS</div>' + _TU_ROLES.map(([v, l]) => cb('role', v, l)).join('')
    + '<div style="font-size:12px;font-weight:700;color:#C04365;margin:8px 0 4px">PEOPLE (employee IDs, comma separated)</div><input id="tu-ids" data-testid="tu-ids" class="form-input" placeholder="e.g. 185, 201" style="width:100%;max-width:420px" oninput="tuAudienceChanged()"></div>'
    + '<div style="font-size:12px;font-weight:700;color:#C04365;margin:10px 0 4px">NOTE (optional)</div><input id="tu-note" data-testid="tu-note" class="form-input" maxlength="300" placeholder="e.g. Please read before Monday" style="width:100%;max-width:520px">'
    + '<div style="display:flex;gap:10px;margin-top:12px;align-items:center"><button class="btn btn-outline" onclick="tuSend(true)" data-testid="tu-send-check">Who gets it?</button>'
    + '<button class="btn btn-primary" onclick="tuSend(false)" data-testid="tu-send-go">Send now</button><button class="btn btn-outline" onclick="document.getElementById(\'tu-send\').style.display=\'none\'" data-testid="tu-send-cancel">Cancel</button>'
    + '<span id="tu-send-out" data-testid="tu-send-out" style="font-size:12.5px;color:#374151"></span></div><div id="tu-send-people" data-testid="tu-send-people" style="font-size:12px;color:#4B5563;margin-top:8px;max-height:160px;overflow:auto"></div></div>';
  box.querySelectorAll('input[type=checkbox][name]').forEach(el => el.addEventListener('change', tuAudienceChanged));
  box.scrollIntoView({behavior: 'smooth'});
}

function tuAudienceChanged() {
  const all = (document.getElementById('tu-everyone') || {}).checked, pick = document.getElementById('tu-pick');
  if (pick) pick.style.opacity = all ? '0.4' : '1';
  const out = document.getElementById('tu-send-out'); if (out) out.textContent = '';
  const ppl = document.getElementById('tu-send-people'); if (ppl) ppl.innerHTML = '';
}

function _tuBody(dry) {
  const vals = n => Array.from(document.querySelectorAll('#tu-send input[name=' + n + ']:checked')).map(x => x.value);
  return {everyone: !!(document.getElementById('tu-everyone') || {}).checked, stores: vals('store'), roles: vals('role'),
    employee_ids: ((document.getElementById('tu-ids') || {}).value || '').split(/[\s,]+/).filter(Boolean), note: (document.getElementById('tu-note') || {}).value || '', dry_run: dry};
}

async function tuSend(dry) {
  const out = document.getElementById('tu-send-out'), ppl = document.getElementById('tu-send-people'), key = _tuState.sendKey;
  const body = _tuBody(dry);
  if (!dry) {
    const chk = await fetch(API + '/tutorials/' + key + '/send', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({...body, dry_run: true})}).then(r => r.json()).catch(() => ({}));
    if (chk.count && !confirm('Send this guide to ' + chk.count + ' people (app alert + WhatsApp)?')) return;
  }
  out.textContent = 'Working…';
  try {
    const r = await fetch(API + '/tutorials/' + key + '/send', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (dry) {
      out.textContent = d.count + ' people will get it';
      ppl.innerHTML = (d.people || []).map(p => _tuEsc(p.name) + ' (' + _tuEsc(p.employee_id) + ') · ' + _tuEsc(p.store)).join('<br>');
    } else {
      out.textContent = ''; ppl.innerHTML = '';
      document.getElementById('tu-send').style.display = 'none';
      _tuMsg(d.message, true); tuLoadSends();
    }
  } catch (e) { out.textContent = ''; _tuMsg(e.message, false); }
}

async function tuLoadSends() {
  const box = document.getElementById('tu-sends'); if (!box) return;
  try {
    const r = await fetch(API + '/tutorials/admin/sends', {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (!(d.sends || []).length) { box.innerHTML = '<p style="font-size:12.5px;color:#6B7280">Nothing sent yet.</p>'; return; }
    let h = '<table class="data-table" style="width:100%"><tr><th>When</th><th>Guide</th><th>By</th><th>Sent to</th><th>Opened</th><th>Finished</th><th></th></tr>';
    d.sends.forEach(s => {
      h += '<tr data-testid="tu-sent-' + s.send_id + '"><td>' + _tuDt(s.at) + '</td><td>' + _tuEsc(s.title) + (s.note ? '<div style="font-size:11px;color:#6B7280">' + _tuEsc(s.note) + '</div>' : '') + '</td><td>' + _tuEsc(s.by_name) + '</td><td>' + s.count
        + '</td><td><b>' + s.opened + '</b></td><td>' + s.finished + '</td><td style="white-space:nowrap"><button class="btn btn-outline" style="padding:3px 9px" onclick="tuPeople(\'' + s.send_id + '\')" data-testid="tu-people-' + s.send_id + '">Who opened</button> '
        + (s.opened < s.count ? '<button class="btn btn-outline" style="padding:3px 9px" onclick="tuRemind(\'' + s.send_id + '\')" data-testid="tu-remind-' + s.send_id + '">Remind ' + (s.count - s.opened) + '</button>' : '')
        + (s.reminded_at ? '<div style="font-size:11px;color:#6B7280">reminded ' + _tuDt(s.reminded_at) + '</div>' : '') + '</td></tr><tr id="tu-ppl-' + s.send_id + '" style="display:none"><td colspan="7"></td></tr>';
    });
    box.innerHTML = h + '</table>';
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C">' + _tuEsc(e.message) + '</p>'; }
}

async function tuPeople(id) {
  const row = document.getElementById('tu-ppl-' + id); if (!row) return;
  if (row.style.display !== 'none') { row.style.display = 'none'; return; }
  row.style.display = ''; row.firstChild.innerHTML = 'Loading…';
  const r = await fetch(API + '/tutorials/admin/sends/' + id, {cache: 'no-store'});
  const d = await r.json().catch(() => ({}));
  row.firstChild.innerHTML = '<div data-testid="tu-people-list-' + id + '" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:4px 16px;font-size:12px">' + (d.people || []).map(p =>
    '<div>' + (p.finished_at ? '✅' : p.opened_at ? '👀' : '⏳') + ' <b>' + _tuEsc(p.name) + '</b> · ' + _tuEsc(p.store) + ' — ' + (p.finished_at ? 'finished ' + _tuDt(p.finished_at) : p.opened_at ? 'step ' + p.step + ' of ' + p.steps + (p.lang ? ' · ' + _tuEsc(p.lang) : '') : 'not opened')
    + (p.quiz ? ' · <b style="color:' + (p.quiz.score === p.quiz.total ? '#065F46' : '#B45309') + '">quiz ' + p.quiz.score + '/' + p.quiz.total + '</b>' : '') + '</div>').join('') + '</div>';
}

async function tuRemind(id) {
  if (!confirm('Send a reminder to everyone who has not opened this guide?')) return;
  try {
    const r = await fetch(API + '/tutorials/admin/sends/' + id + '/remind', {method: 'POST'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tuMsg(d.message, true); tuLoadSends();
  } catch (e) { _tuMsg(e.message, false); }
}


async function tuQuiz(key) {
  const box = document.getElementById('tu-quiz'); if (!box) return;
  box.innerHTML = '<div class="card" style="padding:16px">Loading…</div>';
  try {
    const r = await fetch(API + '/tutorials/admin/quiz/' + key, {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    let h = '<div class="card" style="padding:16px" data-testid="tu-quiz-card"><div style="display:flex;align-items:center;gap:10px;margin-bottom:8px"><h3 style="margin:0;font-size:15px;flex:1">Quiz — ' + _tuEsc(d.title) + '</h3>'
      + '<button class="btn btn-outline" style="padding:3px 10px" onclick="document.getElementById(\'tu-quiz\').innerHTML=\'\'" data-testid="tu-quiz-close">Close</button></div>'
      + '<p style="font-size:12.5px;color:#4B5563;margin:0 0 10px">' + d.taken + ' took it · <b style="color:#065F46">' + d.full + ' got all ' + (d.questions || []).length + ' right</b> on the first try (later tries are practice).</p>'
      + '<table class="data-table" style="width:100%;margin-bottom:12px"><tr><th>Question</th><th>Right answer</th><th>Right</th><th>Wrong</th></tr>'
      + d.questions.map((q, i) => '<tr data-testid="tu-quiz-q-' + i + '"><td>' + _tuEsc(q.q) + '</td><td>' + _tuEsc(q.answer) + '</td><td>' + q.right + '</td><td style="color:' + (q.wrong ? '#B91C1C' : 'inherit') + ';font-weight:700">' + q.wrong + '</td></tr>').join('') + '</table>';
    h += !d.people.length ? '<p style="font-size:12.5px;color:#6B7280">Nobody has taken this quiz yet.</p>'
      : '<div data-testid="tu-quiz-people" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:4px 16px;font-size:12px">' + d.people.map(p =>
        '<div>' + (p.score === p.total ? '✅' : '⚠️') + ' <b>' + _tuEsc(p.name) + '</b> (' + _tuEsc(p.employee_id) + ')' + (p.store ? ' · ' + _tuEsc(p.store) : '') + ' — ' + p.score + '/' + p.total + ' · ' + _tuDt(p.at)
        + (p.missed.length ? '<div style="color:#B45309;font-size:11px">missed: ' + p.missed.map(_tuEsc).join(' · ') + '</div>' : '') + '</div>').join('') + '</div>';
    box.innerHTML = h + '</div>';
    box.scrollIntoView({behavior: 'smooth'});
  } catch (e) { box.innerHTML = '<div class="card" style="padding:16px;color:#B91C1C">' + _tuEsc(e.message) + '</div>'; }
}

async function tuLoadJoiners() {
  const box = document.getElementById('tu-joiners'); if (!box) return;
  try {
    const r = await fetch(API + '/tutorials/admin/joiners', {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    const st = d.settings, hours = [];
    for (let x = 6; x <= 20; x++) hours.push('<option value="' + x + '"' + (x === st.hour ? ' selected' : '') + '>' + String(x).padStart(2, '0') + ':00</option>');
    let h = '<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px">'
      + '<label style="font-size:13px;font-weight:700"><input type="checkbox" id="tu-jn-on" data-testid="tu-joiner-enabled"' + (st.enabled ? ' checked' : '') + '> Send automatically on the first day</label>'
      + '<span style="font-size:12.5px">at <select id="tu-jn-hour" data-testid="tu-joiner-hour" style="padding:4px">' + hours.join('') + '</select> (UAE time)</span>'
      + '<button class="btn btn-primary" style="padding:4px 12px" onclick="tuSaveJoiner()" data-testid="tu-joiner-save">Save</button></div>'
      + '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><span style="font-size:12.5px;font-weight:700;color:#C04365">SEND BY HAND</span>'
      + '<input id="tu-jn-id" class="form-input" placeholder="Employee ID" style="width:130px" data-testid="tu-joiner-id">'
      + '<button class="btn btn-outline" style="padding:4px 10px" onclick="tuJoinerSend(true)" data-testid="tu-joiner-check">Which guides?</button>'
      + '<button class="btn btn-outline" style="padding:4px 10px" onclick="tuJoinerSend(false)" data-testid="tu-joiner-send">Send pack</button>'
      + '<span id="tu-jn-out" data-testid="tu-joiner-out" style="font-size:12.5px;color:#374151"></span></div>';
    if ((d.waiting_today || []).length) h += '<p style="font-size:12.5px;color:#92400E;background:#FEF3C7;padding:7px 10px;border-radius:8px" data-testid="tu-joiner-waiting">Starting today, pack not sent yet: '
      + d.waiting_today.map(u => _tuEsc(u.name) + ' (' + _tuEsc(u.employee_id) + ')').join(', ') + (st.enabled ? ' — goes at ' + String(st.hour).padStart(2, '0') + ':00.' : ' — automatic sending is off.') + '</p>';
    h += !(d.joiners || []).length ? '<p style="font-size:12.5px;color:#6B7280">No new joiner has got the pack yet.</p>'
      : '<table class="data-table" style="width:100%" data-testid="tu-joiner-table"><tr><th>Sent</th><th>Employee</th><th>Guides — opened · quiz</th><th>Status</th></tr>' + d.joiners.map(j =>
        '<tr data-testid="tu-joiner-' + _tuEsc(j.employee_id) + '"><td>' + _tuDt(j.at) + '<div style="font-size:11px;color:#6B7280">' + _tuEsc(j.by) + '</div></td><td><b>' + _tuEsc(j.name) + '</b> (' + _tuEsc(j.employee_id) + ')<div style="font-size:11px;color:#6B7280">' + _tuEsc(j.store) + '</div></td><td style="font-size:12px">'
        + (j.guides || []).map(g => (g.finished ? '✅' : g.opened ? '👀' : '⏳') + ' ' + _tuEsc(g.title) + (g.quiz ? ' · <b>' + g.quiz.score + '/' + g.quiz.total + '</b>' : '')).join('<br>') + '</td><td>' + _tuEsc(j.status) + (j.whatsapp ? '<div style="font-size:11px;color:#6B7280">WhatsApp: ' + _tuEsc(j.whatsapp) + '</div>' : '') + '</td></tr>').join('') + '</table>';
    box.innerHTML = h;
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C">' + _tuEsc(e.message) + '</p>'; }
}

async function tuSaveJoiner() {
  try {
    const r = await fetch(API + '/tutorials/admin/joiners/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled: document.getElementById('tu-jn-on').checked, hour: parseInt(document.getElementById('tu-jn-hour').value, 10)})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _tuMsg('New joiner pack ' + (d.settings.enabled ? 'on — sent at ' + String(d.settings.hour).padStart(2, '0') + ':00 on the first day' : 'switched off'), true);
    tuLoadJoiners();
  } catch (e) { _tuMsg(e.message, false); }
}

async function tuJoinerSend(dry) {
  const id = ((document.getElementById('tu-jn-id') || {}).value || '').trim(), out = document.getElementById('tu-jn-out');
  if (!id) { out.textContent = 'Type the employee ID'; return; }
  if (!dry && !confirm('Send the new joiner pack to ' + id + ' (app alert + WhatsApp)?')) return;
  out.textContent = 'Working…';
  try {
    const r = await fetch(API + '/tutorials/admin/joiners/send', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({employee_id: id, dry_run: dry})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    out.textContent = dry ? _tuEsc(d.name) + ' · ' + (d.guides.length ? d.guides.length + ' guides: ' + d.guides.join(', ') : 'no guides for their modules') : d.message;
    if (!dry) tuLoadJoiners();
  } catch (e) { out.textContent = e.message; }
}
