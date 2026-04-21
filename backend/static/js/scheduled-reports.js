// ============ SCHEDULED SALES REPORTS ============
// Simple admin UI to schedule/cancel report emails.

async function renderScheduledReports(c) {
  c.innerHTML = `
    <div style="padding:20px;max-width:1100px;margin:0 auto;">
      <h2 style="margin-bottom:8px;color:#1A1A2E;">Scheduled Sales Reports</h2>
      <p style="color:#64748B;margin-bottom:16px;">Automatically email the Sales Report PDF at a scheduled time. Times are UAE local (UTC+4).</p>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start;">
        <!-- LEFT: Create form -->
        <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:18px;">
          <h3 style="margin:0 0 12px 0;color:#8B1A3A;">New Schedule</h3>

          <label style="display:block;font-weight:600;margin-top:10px;">Date (UAE)</label>
          <input type="date" id="sr-date" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />

          <label style="display:block;font-weight:600;margin-top:10px;">Time (UAE, HH:MM)</label>
          <input type="time" id="sr-time" value="09:00" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />

          <label style="display:block;font-weight:600;margin-top:10px;">Recurrence</label>
          <select id="sr-recurrence" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;">
            <option value="once">Once</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>

          <label style="display:block;font-weight:600;margin-top:10px;">Period Covered by Report</label>
          <select id="sr-period" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;">
            <option value="year">Year to Date (current year)</option>
            <option value="month">Current Month</option>
          </select>

          <label style="display:block;font-weight:600;margin-top:10px;">Recipients (Directors + COOs shown)</label>
          <div id="sr-recipients" style="max-height:220px;overflow-y:auto;border:1px solid #E5E7EB;border-radius:6px;padding:8px;">
            <div style="color:#94A3B8;">Loading…</div>
          </div>
          <div style="margin-top:6px;display:flex;gap:8px;">
            <button onclick="srSelectAll(true)" style="padding:4px 10px;font-size:12px;border:1px solid #E5E7EB;background:#fff;border-radius:6px;cursor:pointer;">Select All</button>
            <button onclick="srSelectAll(false)" style="padding:4px 10px;font-size:12px;border:1px solid #E5E7EB;background:#fff;border-radius:6px;cursor:pointer;">Clear</button>
          </div>

          <label style="display:block;font-weight:600;margin-top:10px;">Note (optional)</label>
          <input type="text" id="sr-note" placeholder="e.g. Daily morning recap" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />

          <button id="sr-submit" onclick="srSchedule()" style="margin-top:14px;width:100%;padding:10px;background:#8B1A3A;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">Schedule Report</button>

          <!-- Preview section -->
          <div style="margin-top:16px;padding-top:14px;border-top:1px dashed #E5E7EB;">
            <label style="display:block;font-weight:600;margin-bottom:6px;">Preview Email <span style="color:#6B7280;font-weight:400;font-size:12px;">(single recipient dry-run)</span></label>
            <input type="email" id="sr-preview-email" placeholder="Optional: type a custom email (else your own)" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
            <div style="display:flex;gap:8px;margin-top:8px;">
              <button onclick="srPreview(false)" style="flex:1;padding:9px;background:#0EA5E9;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">Preview to Me</button>
              <button onclick="srPreview(true)" style="flex:1;padding:9px;background:#fff;color:#0EA5E9;border:1px solid #0EA5E9;border-radius:6px;font-weight:600;cursor:pointer;">Preview to Custom Email</button>
            </div>
          </div>

          <div id="sr-status" style="margin-top:10px;font-size:13px;"></div>
        </div>

        <!-- RIGHT: List -->
        <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;color:#8B1A3A;">Scheduled &amp; History</h3>
            <button onclick="srLoadJobs()" style="padding:6px 12px;font-size:12px;border:1px solid #E5E7EB;background:#fff;border-radius:6px;cursor:pointer;">Refresh</button>
          </div>
          <div id="sr-jobs">Loading…</div>
        </div>
      </div>
    </div>
  `;
  // Default date = tomorrow
  const d = new Date(); d.setDate(d.getDate()+1);
  document.getElementById('sr-date').value = d.toISOString().slice(0,10);
  await srLoadRecipients();
  await srLoadJobs();
}

async function srLoadRecipients() {
  const box = document.getElementById('sr-recipients');
  try {
    const r = await fetch(API + '/users');
    const users = r.ok ? await r.json() : [];
    const eligible = users.filter(u => ['director','coo','superadmin'].includes((u.role||'').toLowerCase()));
    if (!eligible.length) { box.innerHTML = '<div style="color:#94A3B8;">No directors/COOs found.</div>'; return; }
    eligible.sort((a,b) => (a.role||'').localeCompare(b.role||'') || (a.name||'').localeCompare(b.name||''));
    box.innerHTML = eligible.map(u => {
      const email = u.email || u.work_email || u.personal_email || '';
      const eid = u.employee_id || '';
      return `
        <label style="display:flex;align-items:center;padding:4px 0;gap:8px;cursor:pointer;">
          <input type="checkbox" class="sr-recipient" value="${eid}" data-email="${email}" />
          <span style="font-size:13px;">
            <b>${eid}</b> — ${u.name || '?'} 
            <span style="color:#6B7280;">(${u.role||''})</span>
            <span style="display:block;color:#94A3B8;font-size:11px;">${email || '— no email —'}</span>
          </span>
        </label>
      `;
    }).join('');
  } catch (e) {
    box.innerHTML = `<div style="color:#DC2626;">Failed to load recipients: ${e}</div>`;
  }
}

function srSelectAll(flag) {
  document.querySelectorAll('.sr-recipient').forEach(cb => { cb.checked = !!flag; });
}

async function srSchedule() {
  const statusEl = document.getElementById('sr-status');
  statusEl.innerHTML = '';
  const btn = document.getElementById('sr-submit');
  btn.disabled = true; btn.style.opacity = '0.6';
  try {
    const date = document.getElementById('sr-date').value;
    const time = document.getElementById('sr-time').value || '09:00';
    if (!date) throw new Error('Please pick a date');
    const scheduled_at_uae = `${date} ${time}`;
    const recurrence = document.getElementById('sr-recurrence').value;
    const period = document.getElementById('sr-period').value;
    const note = document.getElementById('sr-note').value || '';
    const selected = Array.from(document.querySelectorAll('.sr-recipient:checked'));
    if (!selected.length) throw new Error('Please select at least one recipient');
    const recipient_employee_ids = selected.map(cb => cb.value);

    const now = new Date();
    const yr = now.getFullYear();
    const mo = now.getMonth() + 1;

    const body = {
      scheduled_at_uae,
      recipient_employee_ids,
      period,
      year: yr,
      month: period === 'month' ? mo : null,
      recurrence,
      format: 'pdf',
      label: period === 'year' ? `${yr} (YTD)` : (period === 'month' ? `${yr}-${String(mo).padStart(2,'0')}` : ''),
      note,
    };

    const r = await fetch(API + '/sales-dashboard/schedule-report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const out = await r.json();
    if (!r.ok) throw new Error(out.detail || 'Failed to schedule');
    statusEl.innerHTML = `<span style="color:#10B981;">Scheduled for ${out.scheduled_at_uae} UAE. Recurrence: ${recurrence}. ID: ${out.id}</span>`;
    await srLoadJobs();
  } catch (e) {
    statusEl.innerHTML = `<span style="color:#DC2626;">${e.message || e}</span>`;
  } finally {
    btn.disabled = false; btn.style.opacity = '1';
  }
}

async function srLoadJobs() {
  const box = document.getElementById('sr-jobs');
  box.innerHTML = 'Loading…';
  try {
    const r = await fetch(API + '/sales-dashboard/scheduled-reports');
    const out = r.ok ? await r.json() : { jobs: [] };
    const jobs = out.jobs || [];
    if (!jobs.length) { box.innerHTML = '<div style="color:#94A3B8;">No scheduled reports yet.</div>'; return; }
    const statusColor = { pending:'#0EA5E9', running:'#F59E0B', sent:'#10B981', failed:'#DC2626', cancelled:'#6B7280' };
    box.innerHTML = `
      <table style="width:100%;border-collapse:collapse;font-size:12px;">
        <thead>
          <tr style="background:#F8F9FB;text-align:left;">
            <th style="padding:6px;">Fires (UAE)</th>
            <th style="padding:6px;">Period</th>
            <th style="padding:6px;">Rec.</th>
            <th style="padding:6px;">Recipients</th>
            <th style="padding:6px;">Status</th>
            <th style="padding:6px;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${jobs.map(j => {
            let uaeStr = '';
            try {
              const dt = new Date(j.scheduled_at_utc);
              dt.setHours(dt.getHours() + 4); // UAE offset
              uaeStr = dt.toISOString().slice(0,16).replace('T',' ');
            } catch(e) { uaeStr = j.scheduled_at_utc; }
            const s = j.status || 'pending';
            const rec = (j.recurrence || 'once');
            const recips = (j.recipient_employee_ids || []).join(', ');
            const actions = s === 'pending'
              ? `<button onclick="srRunNow('${j.id}')" style="padding:3px 8px;margin-right:4px;font-size:11px;border:1px solid #E5E7EB;background:#fff;border-radius:4px;cursor:pointer;">Run now</button>
                 <button onclick="srCancel('${j.id}')" style="padding:3px 8px;font-size:11px;border:1px solid #DC2626;color:#DC2626;background:#fff;border-radius:4px;cursor:pointer;">Cancel</button>`
              : '';
            return `
              <tr style="border-top:1px solid #F3F4F6;">
                <td style="padding:6px;">${uaeStr}</td>
                <td style="padding:6px;">${j.period || ''} ${j.label ? '— '+j.label : ''}</td>
                <td style="padding:6px;">${rec}</td>
                <td style="padding:6px;">${recips || '(emails)'}</td>
                <td style="padding:6px;"><span style="color:${statusColor[s]||'#111827'};font-weight:600;">${s}</span></td>
                <td style="padding:6px;">${actions}</td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    `;
  } catch (e) {
    box.innerHTML = `<div style="color:#DC2626;">Failed to load: ${e}</div>`;
  }
}

async function srCancel(id) {
  if (!confirm('Cancel this scheduled report?')) return;
  try {
    const r = await fetch(API + '/sales-dashboard/scheduled-report/' + id, { method: 'DELETE' });
    if (!r.ok) { const o = await r.json(); throw new Error(o.detail||'Failed'); }
    await srLoadJobs();
  } catch (e) { alert('Failed: ' + (e.message||e)); }
}

async function srRunNow(id) {
  if (!confirm('Send this report right now (dry-run)?')) return;
  try {
    const r = await fetch(API + '/sales-dashboard/scheduled-report/' + id + '/run-now', { method: 'POST' });
    const out = await r.json();
    alert(out.success ? `Sent: ${out.message}` : `Failed: ${out.error || JSON.stringify(out)}`);
    await srLoadJobs();
  } catch (e) { alert('Failed: ' + (e.message||e)); }
}

async function srPreview(useCustomEmail) {
  const statusEl = document.getElementById('sr-status');
  statusEl.innerHTML = '';
  try {
    const period = document.getElementById('sr-period').value;
    const customEmail = (document.getElementById('sr-preview-email').value || '').trim();
    const body = { period, year: new Date().getFullYear() };
    if (useCustomEmail) {
      if (!customEmail || !customEmail.includes('@')) {
        throw new Error('Please type a valid custom email first');
      }
      body.email = customEmail;
    } else {
      // Send to logged-in user
      if (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) {
        body.employee_id = currentUser.employee_id;
      } else if (customEmail) {
        body.email = customEmail;
      } else {
        throw new Error('Not logged in — please type a custom email instead');
      }
    }
    if (period === 'month') body.month = new Date().getMonth() + 1;

    statusEl.innerHTML = '<span style="color:#6B7280;">Sending preview…</span>';
    const r = await fetch(API + '/sales-dashboard/preview-report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const out = await r.json();
    if (!r.ok) throw new Error(out.detail || 'Failed to send preview');
    statusEl.innerHTML = `<span style="color:#10B981;">${out.message}</span>`;
  } catch (e) {
    statusEl.innerHTML = `<span style="color:#DC2626;">${e.message || e}</span>`;
  }
}
