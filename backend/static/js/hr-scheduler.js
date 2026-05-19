/* HR Scheduler Management Page — Admin Portal */
// v213.20 (19/05/2026): Local DD/MM/YYYY formatter — DEV_CONVENTIONS.md
// rule #1. Inlined so this file works whether util-datefmt.js loaded or not.
const _fmtDDMM = (window.fmtDate || ((s) => {
  if (!s) return '';
  const p = String(s).split('-');
  return p.length >= 3 ? `${p[2].slice(0,2)}/${p[1]}/${p[0]}` : s;
}));

async function renderHrScheduler(container) {
  container.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading HR Scheduler...</p>';
  try {
    const [statusRes, previewRes, logRes] = await Promise.all([
      fetch(API + '/hr-scheduler/status'),
      fetch(API + '/hr-scheduler/preview-today'),
      fetch(API + '/hr-scheduler/log?limit=20')
    ]);
    const status = await statusRes.json();
    const preview = await previewRes.json();
    const logs = await logRes.json();

    let html = '<div style="max-width:900px;margin:0 auto">';

    // Status Card
    const runningBadge = status.running
      ? '<span style="background:#22c55e;color:#fff;padding:3px 10px;border-radius:12px;font-size:12px">Running</span>'
      : '<span style="background:#ef4444;color:#fff;padding:3px 10px;border-radius:12px;font-size:12px">Stopped</span>';
    const enabledBadge = status.enabled
      ? '<span style="background:#3b82f6;color:#fff;padding:3px 10px;border-radius:12px;font-size:12px">Enabled</span>'
      : '<span style="background:#f59e0b;color:#000;padding:3px 10px;border-radius:12px;font-size:12px">Disabled</span>';

    html += `<div style="background:#fff;border-radius:12px;padding:24px;margin-bottom:20px;box-shadow:0 1px 3px rgba(0,0,0,0.1)">
      <h3 style="margin:0 0 16px;color:#1e293b;font-size:18px">Scheduler Status</h3>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:16px">
        ${runningBadge} ${enabledBadge}
        <span style="color:#64748b;font-size:13px">Next check: ${status.next_check}</span>
      </div>
      ${status.last_run ? `<div style="background:#f8fafc;padding:12px;border-radius:8px;font-size:13px;color:#475569">
        <strong>Last run:</strong> ${_fmtDDMM(status.last_run.run_date)} &mdash;
        ${status.last_run.birthdays_found} birthdays, ${status.last_run.anniversaries_found} anniversaries,
        ${status.last_run.emails_sent} emails sent
        ${status.last_run.errors && status.last_run.errors.length ? '<br><span style="color:#ef4444">Errors: ' + status.last_run.errors.join(', ') + '</span>' : ''}
      </div>` : '<div style="color:#94a3b8;font-size:13px">No runs yet.</div>'}
      <div style="margin-top:16px;display:flex;gap:10px;flex-wrap:wrap">
        <button data-testid="scheduler-toggle-btn" onclick="toggleScheduler(${!status.enabled})" style="padding:8px 20px;border:none;border-radius:8px;cursor:pointer;font-weight:600;background:${status.enabled ? '#f59e0b' : '#22c55e'};color:#fff">
          ${status.enabled ? 'Disable Scheduler' : 'Enable Scheduler'}
        </button>
        <button data-testid="scheduler-run-now-btn" onclick="runSchedulerNow(false)" style="padding:8px 20px;border:none;border-radius:8px;cursor:pointer;font-weight:600;background:#7c3aed;color:#fff">
          Run Now (Send Emails)
        </button>
        <button data-testid="scheduler-dry-run-btn" onclick="runSchedulerNow(true)" style="padding:8px 20px;border:none;border-radius:8px;cursor:pointer;font-weight:600;background:#6366f1;color:#fff">
          Dry Run (Preview)
        </button>
      </div>
    </div>`;

    // Today's Celebrations Preview
    html += `<div style="background:#fff;border-radius:12px;padding:24px;margin-bottom:20px;box-shadow:0 1px 3px rgba(0,0,0,0.1)">
      <h3 style="margin:0 0 16px;color:#1e293b;font-size:18px">Today's Celebrations (${_fmtDDMM(preview.date)})</h3>`;
    if (preview.total === 0) {
      html += '<p style="color:#94a3b8;font-size:14px">No birthdays or anniversaries today.</p>';
    } else {
      if (preview.birthdays.length > 0) {
        html += '<h4 style="color:#ec4899;margin:8px 0;font-size:14px">Birthdays</h4>';
        html += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px">';
        preview.birthdays.forEach(b => {
          html += `<div style="background:#fdf2f8;padding:8px 14px;border-radius:8px;font-size:13px">
            <strong>${b.name}</strong> (${b.employee_id}) ${b.age ? '- turns ' + b.age : ''}
          </div>`;
        });
        html += '</div>';
      }
      if (preview.work_anniversaries.length > 0) {
        html += '<h4 style="color:#8b5cf6;margin:8px 0;font-size:14px">Work Anniversaries</h4>';
        html += '<div style="display:flex;flex-wrap:wrap;gap:8px">';
        preview.work_anniversaries.forEach(a => {
          html += `<div style="background:#ede9fe;padding:8px 14px;border-radius:8px;font-size:13px">
            <strong>${a.name}</strong> (${a.employee_id}) - ${a.years} year${a.years > 1 ? 's' : ''}
          </div>`;
        });
        html += '</div>';
      }
    }
    html += '</div>';

    // Run History
    html += `<div style="background:#fff;border-radius:12px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,0.1)">
      <h3 style="margin:0 0 16px;color:#1e293b;font-size:18px">Run History</h3>`;
    if (!logs || logs.length === 0) {
      html += '<p style="color:#94a3b8;font-size:14px">No scheduler runs recorded yet.</p>';
    } else {
      html += '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#f8fafc;text-align:left">';
      html += '<th style="padding:10px;border-bottom:1px solid #e2e8f0">Date</th>';
      html += '<th style="padding:10px;border-bottom:1px solid #e2e8f0">Birthdays</th>';
      html += '<th style="padding:10px;border-bottom:1px solid #e2e8f0">Anniversaries</th>';
      html += '<th style="padding:10px;border-bottom:1px solid #e2e8f0">Emails Sent</th>';
      html += '<th style="padding:10px;border-bottom:1px solid #e2e8f0">Status</th>';
      html += '</tr></thead><tbody>';
      logs.forEach(log => {
        const statusColor = log.status === 'completed' ? '#22c55e' : (log.status === 'completed_no_celebrations' ? '#94a3b8' : '#ef4444');
        html += `<tr>
          <td style="padding:10px;border-bottom:1px solid #f1f5f9">${_fmtDDMM(log.run_date)}</td>
          <td style="padding:10px;border-bottom:1px solid #f1f5f9">${log.birthdays_found || 0}</td>
          <td style="padding:10px;border-bottom:1px solid #f1f5f9">${log.anniversaries_found || 0}</td>
          <td style="padding:10px;border-bottom:1px solid #f1f5f9">${log.emails_sent || 0}</td>
          <td style="padding:10px;border-bottom:1px solid #f1f5f9"><span style="color:${statusColor};font-weight:600">${log.status}</span></td>
        </tr>`;
      });
      html += '</tbody></table>';
    }
    html += '</div></div>';

    container.innerHTML = html;
  } catch (err) {
    container.innerHTML = `<div style="padding:40px;text-align:center;color:#ef4444"><strong>Error:</strong> ${err.message}</div>`;
  }
}

async function toggleScheduler(enable) {
  try {
    const res = await fetch(API + `/hr-scheduler/toggle?enabled=${enable}`, { method: 'POST' });
    const data = await res.json();
    alert(data.message || 'Scheduler toggled');
    navigate('hr-scheduler');
  } catch (err) {
    alert('Failed to toggle scheduler: ' + err.message);
  }
}

async function runSchedulerNow(dryRun) {
  const action = dryRun ? 'preview today\'s celebrations' : 'send birthday/anniversary emails NOW';
  if (!confirm(`Are you sure you want to ${action}?`)) return;
  try {
    const res = await fetch(API + `/hr-scheduler/run-now?dry_run=${dryRun}`, { method: 'POST' });
    const data = await res.json();
    if (dryRun) {
      let msg = `Preview for ${_fmtDDMM(data.date)}:\n`;
      msg += `Birthdays: ${data.birthdays?.length || 0}\n`;
      data.birthdays?.forEach(b => { msg += `  - ${b.name} (${b.email})\n`; });
      msg += `Anniversaries: ${data.work_anniversaries?.length || 0}\n`;
      data.work_anniversaries?.forEach(a => { msg += `  - ${a.name} (${a.email}) - ${a.years} years\n`; });
      msg += `\nTotal would send: ${data.total_would_send}`;
      alert(msg);
    } else {
      const r = data.result || {};
      alert(`Done! Sent ${r.emails_sent || 0} emails (${r.birthdays_found || 0} birthdays, ${r.anniversaries_found || 0} anniversaries)${r.errors?.length ? '\nErrors: ' + r.errors.join(', ') : ''}`);
    }
    navigate('hr-scheduler');
  } catch (err) {
    alert('Scheduler run failed: ' + err.message);
  }
}
