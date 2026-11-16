// pt.531 — Scheduled Jobs: the briefing / scheme / upload / digest jobs now run on the server's own clock. Trial = only 007 gets anything.
let _sjData = null;

async function renderScheduledJobs(c) {
  c.innerHTML = '<div class="card" data-testid="sj-page"><p style="color:#666">Loading…</p></div>';
  const r = await fetch(API + '/scheduled-jobs');
  const d = await r.json();
  if (!r.ok) { c.innerHTML = '<div class="card"><p style="color:#DC2626">' + _sjEsc(d.detail || 'Could not load') + '</p></div>'; return; }
  _sjData = d;
  const who = _sjEsc((d.trial_to_name || '').split(' ')[0] || d.trial_to) + ' (' + _sjEsc(d.trial_to) + ')';
  const modes = [['trial', '🧪 Trial — only ' + who], ['live', '✅ Live — real recipients'], ['off', '⏸ Paused']];
  c.innerHTML = `
  <div class="card" data-testid="sj-page" style="max-width:1200px">
    <h2 style="margin-top:0">Scheduled Jobs</h2>
    <p style="color:#666;font-size:13.5px;margin:0 0 12px">The morning briefing, scheme reminders, upload alerts and digests used to be started by a platform timer that the live server does not run, so they had stopped. They now run on the server's own clock, once a day (weekly ones on Monday).</p>
    ${d.server_sends ? '' : '<div data-testid="sj-preview-note" style="padding:8px 12px;border-radius:8px;background:#EFF6FF;color:#1D4ED8;font-size:12.5px;margin-bottom:12px">Preview server — nothing is really sent from here. The live server runs the jobs after it is redeployed.</div>'}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">${modes.map(([k, l]) => {
      const on = d.mode === k;
      return '<button data-testid="sj-mode-' + k + '" onclick="_sjMode(\'' + k + '\')" style="border:1.5px solid ' + (on ? '#C04365' : '#E5E7EB') + ';background:' + (on ? '#C04365' : '#fff') + ';color:' + (on ? '#fff' : '#374151') + ';padding:8px 14px;border-radius:999px;font-weight:800;font-size:13px;cursor:pointer;transition:background-color .2s">' + l + '</button>';
    }).join('')}</div>
    <div data-testid="sj-mode-note" style="font-size:12.5px;color:#374151;padding:10px 12px;border-radius:10px;background:${d.mode === 'trial' ? '#FFFBEB' : d.mode === 'live' ? '#ECFDF5' : '#F3F4F6'}">${_sjModeNote(d, who)}</div>
    <div style="overflow:auto;margin-top:14px"><table style="width:100%;border-collapse:collapse;font-size:13px">
      <tr style="background:#F9FAFB;text-align:left"><th style="padding:8px">Job</th><th style="padding:8px">When</th><th style="padding:8px">Last run</th><th style="padding:8px">What happened</th><th style="padding:8px"></th></tr>
      ${d.jobs.map(_sjRow).join('')}
    </table></div>
    <div id="sj-msg" data-testid="sj-msg" style="font-size:12.5px;min-height:18px;margin-top:8px"></div>
  </div>`;
}

function _sjModeNote(d, who) {
  if (d.mode === 'trial') {
    const since = d.trial_started_at ? 'Trial since ' + _sjDT(d.trial_started_at) + '. ' : 'The trial starts with the first job the live server runs. ';
    const rem = d.trial_reminded_at ? 'Reminder sent ' + _sjDT(d.trial_reminded_at) + '.' : 'You get a WhatsApp reminder after ' + d.remind_after_days + ' days.';
    return '<b>Everything goes only to ' + who + '.</b> Staff, store managers and customers receive nothing. Each job sends you up to 2 sample WhatsApps (headed “TRIAL · … would go to …”), and at 21:30 you get one summary of what would have gone out. ' + since + rem + ' Nothing changes until you switch to Live.';
  }
  if (d.mode === 'live') return '<b>Live.</b> Each job goes to its real recipients (staff, store managers and — for scheme reminders — customers).';
  return '<b>Paused.</b> None of these jobs run. (The App-launched password jobs follow the switch on Password Progress.)';
}

function _sjRow(j) {
  const l = j.last;
  const c = (l && l.counts) || null;
  const n = c ? (c.whatsapp || 0) + (c.email || 0) + (c.inapp || 0) : 0;
  const res = !l ? '<span style="color:#9CA3AF">Not run yet</span>'
    : l.error ? '<span style="color:#B91C1C">Error: ' + _sjEsc(l.error) + '</span>'
    : !l.finished_at ? '<span style="color:#2563EB">Running…</span>'
    : c ? (n ? '<b>' + c.whatsapp + '</b> WhatsApp · <b>' + c.email + '</b> e-mail · <b>' + c.inapp + '</b> in-app would have gone to ' + (l.would_reach || []).length + ' people<div style="font-size:11px;color:#6B7280">' + _sjEsc((l.would_reach || []).slice(0, 4).join(', ')) + ((l.would_reach || []).length > 4 ? '…' : '') + '</div>' : '<span style="color:#6B7280">Nothing to send · ' + _sjEsc(_sjShort(l.result)) + '</span>')
    : _sjEsc(_sjShort(l.result));
  const btn = j.app_launch_job ? '<span style="font-size:11.5px;color:' + (_sjData.app_launched ? '#047857' : '#9CA3AF') + '">' + (_sjData.app_launched ? 'On (App launched)' : 'Starts with “App launched”') + '</span>'
    : !_sjData.server_sends ? '<span style="font-size:11.5px;color:#9CA3AF">Run now on the live portal</span>'
    : '<button class="btn" data-testid="sj-run-' + j.key + '" onclick="_sjRun(\'' + j.key + '\')" style="border:1.5px solid #C04365;color:#C04365;font-weight:700;font-size:12px">Run now → ' + _sjEsc(_sjData.trial_to) + ' only</button>';
  return '<tr data-testid="sj-row-' + j.key + '" style="border-top:1px solid #F3F4F6"><td style="padding:8px"><b>' + _sjEsc(j.label) + '</b></td>'
    + '<td style="padding:8px;font-size:12px;white-space:nowrap">' + _sjEsc(j.when) + '</td>'
    + '<td style="padding:8px;font-size:12px;white-space:nowrap">' + (l ? _sjDT(l.started_at) + ' <span style="font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:999px;background:' + (l.mode === 'trial' ? '#FEF3C7;color:#92400E' : '#DCFCE7;color:#166534') + '">' + _sjEsc(l.mode) + '</span>' : '—') + '</td>'
    + '<td style="padding:8px;font-size:12px;max-width:420px">' + res + '</td><td style="padding:8px;text-align:right;white-space:nowrap">' + btn + '</td></tr>';
}

async function _sjMode(mode) {
  if (mode === _sjData.mode) return;
  const msg = { live: 'Switch to LIVE? Staff, store managers and customers will start getting these messages from the next run.', off: 'Pause all these jobs?', trial: 'Back to trial — only ' + _sjData.trial_to + ' gets anything?' }[mode];
  if (!confirm(msg)) return;
  const r = await fetch(API + '/scheduled-jobs', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  renderScheduledJobs(document.getElementById('content'));
}

async function _sjRun(key) {
  if (!confirm('Run this job now? Only ' + _sjData.trial_to + ' receives anything, and it counts as today\'s run.')) return;
  const r = await fetch(API + '/scheduled-jobs/' + key + '/run', { method: 'POST' });
  const d = await r.json();
  document.getElementById('sj-msg').innerHTML = r.ok ? '<span data-testid="sj-run-started" style="color:#047857;font-weight:700">Started — refresh in a minute to see the result.</span>' : '<span style="color:#DC2626">' + _sjEsc(d.detail || 'Could not start') + '</span>';
  if (r.ok) setTimeout(() => renderScheduledJobs(document.getElementById('content')), 8000);
}

function _sjShort(v) { const s = typeof v === 'string' ? v : JSON.stringify(v); return s && s.length > 160 ? s.slice(0, 160) + '…' : (s || ''); }
function _sjDT(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? '—' : String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
}
function _sjEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch])); }
