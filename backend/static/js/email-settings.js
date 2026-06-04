// ==================== EMAIL SETTINGS ====================
// v213.77 — Centralized Email Settings hub. SuperAdmin manages SMTP
// credentials, per-scheduler toggles + schedules + recipients, and
// reads the recent send log — all without leaving the portal.

const ES_DAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']; // 0=Mon..6=Sun

let _esState = null;

async function renderEmailSettings(c) {
  c.innerHTML = `
    <div style="max-width:1100px">
      <div style="margin-bottom:18px">
        <h2 style="margin:0;color:#1E1B2E;font-size:22px;font-weight:700">Email Settings</h2>
        <p style="color:#6B7280;font-size:13px;margin:4px 0 0">
          Single source of truth for every outbound email — SMTP credentials, per-scheduler
          toggles, fire times, recipients, and the last 50 send attempts.
        </p>
      </div>

      <div id="es-smtp-section"></div>
      <div id="es-schedulers-section" style="margin-top:24px"></div>
      <div id="es-log-section" style="margin-top:24px"></div>
    </div>
  `;
  await _esLoad();
}

async function _esLoad() {
  const [r1, r2] = await Promise.all([
    fetch(API + '/email-settings'),
    fetch(API + '/email-settings/log?limit=50'),
  ]);
  _esState = await r1.json();
  const log = await r2.json();
  _esRenderSmtp();
  _esRenderSchedulers();
  _esRenderLog(log.rows || []);
}

function _esRenderSmtp() {
  const smtp = _esState.smtp || {};
  const host = document.getElementById('es-smtp-section');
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

function _esRenderSchedulers() {
  const host = document.getElementById('es-schedulers-section');
  let h = `
    <div class="card" style="padding:18px;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0;font-size:16px;font-weight:700;color:#0F172A">
          <i class="fas fa-clock" style="color:#C04365;margin-right:8px"></i>Notification Schedulers
        </h3>
        <button onclick="_esSaveSchedulers()" data-testid="es-save-schedulers" style="padding:8px 18px;background:#10B981;color:#fff;border:none;border-radius:8px;cursor:pointer;font-weight:600;font-size:12px">
          <i class="fas fa-save" style="margin-right:6px"></i>Save All Schedulers
        </button>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px">
  `;
  (_esState.schedulers || []).forEach((s, i) => {
    const daysSet = new Set(s.days_of_week || [0,1,2,3,4,5,6]);
    const daysHtml = ES_DAYS.map((d, idx) => `
      <label style="display:inline-flex;align-items:center;gap:3px;font-size:11px;color:#374151;margin-right:6px;cursor:pointer">
        <input type="checkbox" data-testid="es-day-${s.key}-${idx}" data-sched="${s.key}" data-day="${idx}" ${daysSet.has(idx) ? 'checked' : ''} />
        <span>${d}</span>
      </label>
    `).join('');
    const isManual = (s.recipients || []).length === 0 && s.key !== 'morning_brief' && s.key !== 'weekly_radar';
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
            </label>
            <div style="font-size:11px;color:#6B7280;margin-top:3px">${s.description || ''}</div>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:auto 1fr;gap:10px;align-items:center;font-size:12px">
          <span style="color:#6B7280;font-weight:600">Fire Time UAE:</span>
          <input id="es-time-${s.key}" data-testid="es-time-${s.key}" type="time" value="${s.fire_time_uae||'09:00'}" style="width:120px;padding:5px 8px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px" />

          <span style="color:#6B7280;font-weight:600">Days:</span>
          <div>${daysHtml}</div>

          <span style="color:#6B7280;font-weight:600">Recipients:</span>
          ${isManual
            ? '<div style="font-size:11px;color:#9CA3AF;font-style:italic">Auto-resolved at send time (HR/SuperAdmin lookup).</div>'
            : `<input id="es-rcpt-${s.key}" data-testid="es-rcpt-${s.key}" value="${(s.recipients||[]).join(', ')}" placeholder="email1@..., email2@..." style="padding:5px 8px;border:1px solid #D1D5DB;border-radius:5px;font-size:12px;width:100%;max-width:500px" />`}
        </div>
      </div>
    `;
  });
  h += `
      </div>
      <div id="es-sched-toast" style="margin-top:8px;font-size:12px"></div>
    </div>
  `;
  host.innerHTML = h;
}

function _esRenderLog(rows) {
  const host = document.getElementById('es-log-section');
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
          <td style="padding:8px;font-family:monospace;font-size:11px;color:#6B7280">${(r.sent_at||'').slice(0,19).replace('T',' ')}</td>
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
    patch.schedulers.push({
      key: s.key, enabled, fire_time_uae: time,
      days_of_week: days, recipients,
    });
  });
  try {
    const r = await fetch(API + '/email-settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    t.innerHTML = '<span style="color:#10B981;font-weight:600">All schedulers saved.</span>';
    setTimeout(() => _esLoad(), 600);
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
    if (data.sent > 0) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Morning Brief sent to ' + data.sent + ' recipient(s).</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">No emails sent. Check the activity log below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}

async function _esRunWeeklyRadar() {
  const t = document.getElementById('es-sched-toast');
  t.innerHTML = '<span style="color:#6B7280">Triggering Weekly Stock Radar send…</span>';
  try {
    const r = await fetch(API + '/email-settings/weekly-radar/run-now', { method: 'POST' });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'HTTP ' + r.status);
    if (data.sent > 0) {
      t.innerHTML = '<span style="color:#10B981;font-weight:600">Weekly Radar sent to ' + data.sent + ' recipient(s).</span>';
    } else if (data.skipped) {
      t.innerHTML = '<span style="color:#F59E0B;font-weight:600">Skipped: ' + (data.reason || 'unknown') + '</span>';
    } else {
      t.innerHTML = '<span style="color:#DC2626">No emails sent. Check the activity log below.</span>';
    }
    setTimeout(() => _esLoad(), 1500);
  } catch (e) {
    t.innerHTML = '<span style="color:#DC2626">Run failed: ' + e.message + '</span>';
  }
}
