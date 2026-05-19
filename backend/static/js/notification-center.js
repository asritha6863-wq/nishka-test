/**
 * Notification Center - Admin Portal Module
 * Manages Email, WhatsApp, SMS credentials, enable/disable matrix, templates, and logs.
 */

// ==================== MAIN RENDER ====================
async function renderNotificationCenter(container) {
  container.innerHTML = `
    <div class="page-header">
      <h2>Notification Center</h2>
    </div>
    <div class="tabs" id="notif-tabs" data-testid="notif-tabs">
      <button class="tab-btn active" data-testid="tab-credentials" onclick="switchNotifTab('credentials')">Credentials</button>
      <button class="tab-btn" data-testid="tab-enable-disable" onclick="switchNotifTab('enable-disable')">Enable / Disable Notifications</button>
      <button class="tab-btn" data-testid="tab-rules" onclick="switchNotifTab('rules')">Rules &amp; Recipients</button>
      <button class="tab-btn" data-testid="tab-templates" onclick="switchNotifTab('templates')">Notification Templates</button>
      <button class="tab-btn" data-testid="tab-log" onclick="switchNotifTab('log')">Notification Log</button>
    </div>
    <div id="notif-tab-content"></div>
  `;
  window._notifActiveTab = 'credentials';
  window._notifActiveChannel = 'email';
  await loadNotifCredentialsTab();
}

function switchNotifTab(tab) {
  window._notifActiveTab = tab;
  document.querySelectorAll('#notif-tabs .tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelector(`#notif-tabs .tab-btn[data-testid="tab-${tab}"]`).classList.add('active');
  if (tab === 'credentials') loadNotifCredentialsTab();
  else if (tab === 'enable-disable') loadNotifEnableDisableTab();
  else if (tab === 'rules') loadNotifRulesTab();
  else if (tab === 'templates') loadNotifTemplatesTab();
  else if (tab === 'log') loadNotifLogTab();
}

// ==================== CREDENTIALS TAB ====================
async function loadNotifCredentialsTab() {
  const content = document.getElementById('notif-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const res = await fetch(API + '/notification-config/channels');
    const channels = await res.json();
    window._notifChannels = channels;
    renderCredentialsUI(channels);
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error loading channels: ' + e.message + '</p>';
  }
}

function renderCredentialsUI(channels) {
  const ch = window._notifActiveChannel || 'email';
  const content = document.getElementById('notif-tab-content');

  content.innerHTML = `
    <div class="card" style="padding:0;display:flex;min-height:420px" data-testid="credentials-card">
      <!-- Left sidebar: Channel selector -->
      <div style="width:200px;border-right:1px solid #F0D4DB;background:#FAFAFA;border-radius:12px 0 0 12px;padding:16px 0">
        <div style="padding:0 16px 12px;font-size:11px;color:#999;font-weight:700;text-transform:uppercase;letter-spacing:1px">Integration</div>
        <div class="notif-ch-item ${ch === 'sms' ? 'active' : ''}" data-testid="ch-sms" onclick="selectNotifChannel('sms')" style="padding:12px 20px;cursor:pointer;display:flex;align-items:center;gap:10px;font-size:14px;border-left:3px solid ${ch === 'sms' ? '#C04365' : 'transparent'};background:${ch === 'sms' ? '#F8E8EC' : 'transparent'};color:${ch === 'sms' ? '#C04365' : '#333'};font-weight:${ch === 'sms' ? '600' : '400'}">
          <span style="width:28px;height:28px;border-radius:50%;background:#E3F2FD;display:flex;align-items:center;justify-content:center;font-size:14px;color:#1976D2">&#9993;</span>
          SMS
        </div>
        <div class="notif-ch-item ${ch === 'whatsapp' ? 'active' : ''}" data-testid="ch-whatsapp" onclick="selectNotifChannel('whatsapp')" style="padding:12px 20px;cursor:pointer;display:flex;align-items:center;gap:10px;font-size:14px;border-left:3px solid ${ch === 'whatsapp' ? '#C04365' : 'transparent'};background:${ch === 'whatsapp' ? '#F8E8EC' : 'transparent'};color:${ch === 'whatsapp' ? '#C04365' : '#333'};font-weight:${ch === 'whatsapp' ? '600' : '400'}">
          <span style="width:28px;height:28px;border-radius:50%;background:#E8F5E9;display:flex;align-items:center;justify-content:center;font-size:14px;color:#2E7D32">&#9742;</span>
          WhatsApp
        </div>
        <div class="notif-ch-item ${ch === 'email' ? 'active' : ''}" data-testid="ch-email" onclick="selectNotifChannel('email')" style="padding:12px 20px;cursor:pointer;display:flex;align-items:center;gap:10px;font-size:14px;border-left:3px solid ${ch === 'email' ? '#C04365' : 'transparent'};background:${ch === 'email' ? '#F8E8EC' : 'transparent'};color:${ch === 'email' ? '#C04365' : '#333'};font-weight:${ch === 'email' ? '600' : '400'}">
          <span style="width:28px;height:28px;border-radius:50%;background:#EDE7F6;display:flex;align-items:center;justify-content:center;font-size:14px;color:#5E35B1">&#9993;</span>
          Email
        </div>
      </div>

      <!-- Right side: Channel config form -->
      <div style="flex:1;padding:24px" id="notif-ch-form">
        ${renderChannelForm(ch, channels[ch] || {})}
      </div>
    </div>
  `;
}

function selectNotifChannel(ch) {
  window._notifActiveChannel = ch;
  renderCredentialsUI(window._notifChannels);
}

function renderChannelForm(channel, config) {
  if (channel === 'email') {
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
        <h3 style="margin:0;color:#C04365;font-size:16px">Email (Microsoft SMTP)</h3>
        <button class="btn btn-info btn-sm" data-testid="test-email-btn" onclick="testNotifChannel('email')">Send Test Email</button>
      </div>
      <!-- v213.13 (19/05/2026): Form-label clarity fixes. Original label
           "User Name (Sender Email)" caused the user to enter the display
           name ("Nishka One") into the email field, breaking SMTP auth.
           Made it crystal clear which field expects the actual email. -->
      <div style="background:#FEF3C7;border-left:3px solid #F59E0B;padding:10px 12px;border-radius:4px;margin-bottom:14px;font-size:12px;color:#78350F">
        <strong>⚠ Microsoft 365 note:</strong> the "Password" field below requires
        a <strong>16-character App Password</strong>, NOT your regular mailbox password.
        Generate one at
        <a href="https://mysignins.microsoft.com/security-info" target="_blank" rel="noopener" style="color:#92400E;text-decoration:underline">mysignins.microsoft.com/security-info</a>
        → "App passwords" → "Create". Regular passwords are rejected by M365
        when MFA is enabled (the standard config).
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>📧 Sender Email Address <span style="color:#DC2626">*</span></label>
          <input type="email" id="notif-email-user" data-testid="notif-email-user" value="${config.sender_email || ''}" placeholder="nishkaone@nishkajewellery.com" style="text-transform:none!important" autocomplete="off">
          <small style="color:#6B7280;font-size:11px">e.g. <strong>nishkaone@nishkajewellery.com</strong> — must be a real M365 mailbox</small>
        </div>
        <div class="form-group">
          <label>🔑 Password / App Password <span style="color:#DC2626">*</span></label>
          <input type="password" id="notif-email-pass" data-testid="notif-email-pass" value="${config.sender_password || ''}" placeholder="16-character App Password" minlength="6" autocomplete="new-password">
          <small style="color:#6B7280;font-size:11px">M365 App Password is 16 chars (no spaces). Regular passwords fail when MFA is enabled.</small>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Outgoing Server Name</label>
          <input type="text" id="notif-email-smtp" data-testid="notif-email-smtp" value="${config.smtp_server || 'smtp.office365.com'}" placeholder="smtp.office365.com">
        </div>
        <div class="form-group">
          <label>Port</label>
          <input type="number" id="notif-email-port" data-testid="notif-email-port" value="${config.smtp_port || 587}" placeholder="587">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Sender Display Name</label>
          <input type="text" id="notif-email-name" data-testid="notif-email-name" value="${config.sender_name || 'Nishka One'}" placeholder="Nishka One">
        </div>
        <div class="form-group" style="display:flex;align-items:flex-end;gap:8px;padding-bottom:2px">
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer">
            <input type="checkbox" id="notif-email-tls" data-testid="notif-email-tls" ${config.use_tls !== false ? 'checked' : ''}>
            Use TLS (STARTTLS)
          </label>
        </div>
      </div>
      <div style="display:flex;gap:8px;margin-top:16px">
        <button class="btn btn-primary" data-testid="save-email-btn" onclick="saveNotifChannel('email')">Save Email Configuration</button>
      </div>
      <div class="result" id="notif-ch-result" data-testid="notif-ch-result"></div>
    `;
  }

  if (channel === 'whatsapp') {
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
        <h3 style="margin:0;color:#C04365;font-size:16px">WhatsApp (Meta Cloud API)</h3>
        <button class="btn btn-info btn-sm" data-testid="test-whatsapp-btn" onclick="testNotifChannel('whatsapp')">Send Test Message</button>
      </div>
      <div style="background:#E8F5E9;border:1px solid #C8E6C9;border-radius:8px;padding:12px 16px;margin-bottom:16px;font-size:13px;color:#2E7D32">
        <strong>Setup:</strong> Go to <a href="https://developers.facebook.com" target="_blank" style="color:#1565C0">developers.facebook.com</a> → Your App → WhatsApp → API Setup to find these values.
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Provider</label>
          <select id="notif-wa-provider" data-testid="notif-wa-provider" style="width:100%;padding:10px;border:1px solid #F0D4DB;border-radius:6px;font-size:14px">
            <option value="" ${!config.provider ? 'selected' : ''}>-- Select Provider --</option>
            <option value="meta_cloud_api" ${(config.provider === 'meta_cloud_api' || config.provider === 'whatsapp_business') ? 'selected' : ''}>Meta Cloud API (Direct)</option>
            <option value="twilio" ${config.provider === 'twilio' ? 'selected' : ''}>Twilio</option>
          </select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>WhatsApp Business Account ID</label>
          <input type="text" id="notif-wa-account" data-testid="notif-wa-account" value="${config.account_id || ''}" placeholder="e.g., 123456789012345">
          <small style="color:#888;font-size:11px">Meta Business Settings → WhatsApp Accounts</small>
        </div>
        <div class="form-group">
          <label>Phone Number ID</label>
          <input type="text" id="notif-wa-bot" data-testid="notif-wa-bot" value="${config.bot_id || ''}" placeholder="e.g., 987654321098765">
          <small style="color:#888;font-size:11px">WhatsApp → API Setup → Phone Number ID</small>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Permanent Access Token</label>
          <input type="password" id="notif-wa-token" data-testid="notif-wa-token" value="${config.access_token || ''}" placeholder="System User Access Token">
          <small style="color:#888;font-size:11px">Business Settings → System Users → Generate Token</small>
        </div>
      </div>
      <div style="margin-bottom:16px">
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
          <input type="checkbox" id="notif-wa-sandbox" data-testid="notif-wa-sandbox" ${config.sandbox ? 'checked' : ''}>
          Sandbox Mode (Test with Meta test number)
        </label>
      </div>
      <div style="display:flex;gap:8px">
        <button class="btn btn-primary" data-testid="save-whatsapp-btn" onclick="saveNotifChannel('whatsapp')">Save WhatsApp Configuration</button>
      </div>
      <div class="result" id="notif-ch-result" data-testid="notif-ch-result"></div>
    `;
  }

  if (channel === 'sms') {
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
        <h3 style="margin:0;color:#C04365;font-size:16px">SMS</h3>
        <button class="btn btn-info btn-sm" data-testid="test-sms-btn" onclick="testNotifChannel('sms')">Send Test SMS</button>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Provider</label>
          <select id="notif-sms-provider" data-testid="notif-sms-provider" style="width:100%;padding:10px;border:1px solid #F0D4DB;border-radius:6px;font-size:14px">
            <option value="" ${!config.provider ? 'selected' : ''}>-- Select Provider --</option>
            <option value="twilio" ${config.provider === 'twilio' ? 'selected' : ''}>Twilio</option>
            <option value="msg91" ${config.provider === 'msg91' ? 'selected' : ''}>MSG91</option>
            <option value="textlocal" ${config.provider === 'textlocal' ? 'selected' : ''}>TextLocal</option>
          </select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>API Key</label>
          <input type="password" id="notif-sms-key" data-testid="notif-sms-key" value="${config.api_key || ''}" placeholder="Enter API Key">
        </div>
        <div class="form-group">
          <label>Sender ID</label>
          <input type="text" id="notif-sms-sender" data-testid="notif-sms-sender" value="${config.sender_id || ''}" placeholder="e.g. NISHKA">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>API Base URL (if custom)</label>
          <input type="text" id="notif-sms-url" data-testid="notif-sms-url" value="${config.api_url || ''}" placeholder="https://api.provider.com/..." style="text-transform:none!important">
        </div>
      </div>
      <div style="display:flex;gap:8px">
        <button class="btn btn-primary" data-testid="save-sms-btn" onclick="saveNotifChannel('sms')">Save SMS Configuration</button>
      </div>
      <div class="result" id="notif-ch-result" data-testid="notif-ch-result"></div>
    `;
  }
  return '';
}

async function saveNotifChannel(channel) {
  const resultEl = document.getElementById('notif-ch-result');
  let body = {};

  if (channel === 'email') {
    body = {
      smtp_server: document.getElementById('notif-email-smtp').value.trim(),
      smtp_port: parseInt(document.getElementById('notif-email-port').value) || 587,
      sender_email: document.getElementById('notif-email-user').value.trim(),
      sender_password: document.getElementById('notif-email-pass').value,
      sender_name: document.getElementById('notif-email-name').value.trim(),
      use_tls: document.getElementById('notif-email-tls').checked,
      enabled: true,
    };
    if (!body.sender_email) { showResult(resultEl, 'Please enter sender email', 'error'); return; }
  } else if (channel === 'whatsapp') {
    body = {
      provider: document.getElementById('notif-wa-provider').value,
      account_id: document.getElementById('notif-wa-account').value.trim(),
      bot_id: document.getElementById('notif-wa-bot').value.trim(),
      access_token: document.getElementById('notif-wa-token').value,
      sandbox: document.getElementById('notif-wa-sandbox').checked,
      enabled: true,
    };
  } else if (channel === 'sms') {
    body = {
      provider: document.getElementById('notif-sms-provider').value,
      api_key: document.getElementById('notif-sms-key').value,
      sender_id: document.getElementById('notif-sms-sender').value.trim(),
      api_url: document.getElementById('notif-sms-url').value.trim(),
      enabled: true,
    };
  }

  try {
    const res = await fetch(API + '/notification-config/channels/' + channel, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (res.ok && data.success) {
      showResult(resultEl, data.message || 'Saved successfully', 'success');
      // Refresh channels cache
      const chRes = await fetch(API + '/notification-config/channels');
      window._notifChannels = await chRes.json();
    } else {
      showResult(resultEl, data.detail || 'Save failed', 'error');
    }
  } catch (e) {
    showResult(resultEl, 'Error: ' + e.message, 'error');
  }
}

async function testNotifChannel(channel) {
  let recipient = '';
  let diagnostic = false;
  if (channel === 'email') {
    // v213.14 (19/05/2026): Offer a Diagnostic mode that runs DNS → TCP →
    // TLS → AUTH → SEND as 5 distinct steps and shows EXACTLY where it
    // fails. Picked over a plain "test send" because the user has spent
    // weeks debugging "SMTP authentication failed" without breadcrumb
    // visibility — this surfaces the actual M365 error code + hint.
    diagnostic = confirm(
      'Run SMTP DIAGNOSTIC?\n\n' +
      'OK  = Full 5-step preflight (DNS → TCP → TLS → AUTH → SEND).\n' +
      '      Shows EXACTLY which step failed + actionable hint.\n\n' +
      'Cancel = Simple test send (faster, less detail).'
    );
    recipient = prompt('Enter test email address:');
  } else if (channel === 'whatsapp') {
    recipient = prompt('Enter test phone number (with country code, e.g. +971...):');
  } else if (channel === 'sms') {
    recipient = prompt('Enter test phone number (with country code):');
  }
  if (!recipient) return;

  const resultEl = document.getElementById('notif-ch-result');
  showResult(resultEl, diagnostic ? 'Running SMTP diagnostic (may take ~15 seconds)…' : 'Sending test message…', 'success');

  try {
    const url = API + '/notification-config/channels/' + channel + '/test?recipient=' + encodeURIComponent(recipient) + (diagnostic ? '&diagnostic=true' : '');
    const res = await fetch(url, { method: 'POST' });
    const data = await res.json();
    if (data && data.diagnostic) {
      // Render the breadcrumb-style step result.
      let html = `<div style="font-family:monospace;font-size:11px;line-height:1.7">`;
      html += `<strong style="color:${data.ok ? '#15803D' : '#C04365'}">${data.ok ? '✅ ALL STEPS PASSED' : '❌ FAILED AT: ' + data.failed_at}</strong><br>`;
      for (const s of (data.steps || [])) {
        const icon = s.ok ? '✓' : '✗';
        const colr = s.ok ? '#15803D' : '#C04365';
        html += `<span style="color:${colr}">${icon}</span> <strong>${s.step}</strong> <span style="color:#64748B">(${s.ms}ms)</span> — ${s.detail}<br>`;
      }
      if (data.hint) html += `<div style="margin-top:8px;padding:8px;background:#FEF3C7;border-left:3px solid #F59E0B;color:#78350F;font-family:Arial;font-size:12px"><strong>Hint:</strong> ${data.hint}</div>`;
      html += `</div>`;
      resultEl.innerHTML = html;
      resultEl.className = 'result show ' + (data.ok ? 'success' : 'error');
    } else if (res.ok) {
      showResult(resultEl, data.message || 'Test sent successfully!', 'success');
    } else {
      showResult(resultEl, data.detail || 'Test failed', 'error');
    }
  } catch (e) {
    showResult(resultEl, 'Error: ' + e.message, 'error');
  }
}

function showResult(el, msg, type) {
  if (!el) return;
  el.textContent = msg;
  el.className = 'result show ' + type;
  if (type === 'success') setTimeout(() => { el.className = 'result'; }, 5000);
}


// ==================== ENABLE/DISABLE TAB ====================
async function loadNotifEnableDisableTab() {
  const content = document.getElementById('notif-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const res = await fetch(API + '/notification-config/events');
    const events = await res.json();
    window._notifEvents = events;

    // Group by category
    const categories = {};
    events.forEach(ev => {
      const cat = ev.category || 'Other';
      if (!categories[cat]) categories[cat] = [];
      categories[cat].push(ev);
    });

    let html = `
      <div class="card" data-testid="enable-disable-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
          <h3 style="margin:0;color:#C04365;font-size:16px">Enable / Disable Notifications</h3>
          <div style="display:flex;gap:8px">
            <button class="btn btn-outline btn-sm" data-testid="reset-notif-grid" onclick="resetNotifGrid()">Reset Grid</button>
            <button class="btn btn-primary btn-sm" data-testid="save-notif-grid" onclick="saveNotifGrid()">Save</button>
          </div>
        </div>
        <table data-testid="notif-events-table">
          <thead>
            <tr>
              <th style="min-width:250px">Event Type</th>
              <th style="text-align:center;width:80px">Push</th>
              <th style="text-align:center;width:80px">Email</th>
              <th style="text-align:center;width:80px">WhatsApp</th>
              <th style="text-align:center;width:80px">SMS</th>
            </tr>
          </thead>
          <tbody>`;

    Object.keys(categories).forEach(cat => {
      html += `<tr style="background:#F8E8EC"><td colspan="5" style="padding:10px 12px;font-weight:700;color:#C04365;font-size:13px;letter-spacing:0.5px">${cat}</td></tr>`;
      categories[cat].forEach(ev => {
        html += `<tr data-testid="event-row-${ev.event_type}">
          <td style="padding:10px 12px;padding-left:24px">${ev.label}</td>
          <td style="text-align:center"><input type="checkbox" data-testid="ev-push-${ev.event_type}" data-event="${ev.event_type}" data-channel="push" ${ev.push ? 'checked' : ''}></td>
          <td style="text-align:center"><input type="checkbox" data-testid="ev-email-${ev.event_type}" data-event="${ev.event_type}" data-channel="email" ${ev.email ? 'checked' : ''}></td>
          <td style="text-align:center"><input type="checkbox" data-testid="ev-wa-${ev.event_type}" data-event="${ev.event_type}" data-channel="whatsapp" ${ev.whatsapp ? 'checked' : ''}></td>
          <td style="text-align:center"><input type="checkbox" data-testid="ev-sms-${ev.event_type}" data-event="${ev.event_type}" data-channel="sms" ${ev.sms ? 'checked' : ''}></td>
        </tr>`;
      });
    });

    html += `</tbody></table>
        <div class="result" id="notif-grid-result" data-testid="notif-grid-result"></div>
      </div>`;
    content.innerHTML = html;
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

function resetNotifGrid() {
  document.querySelectorAll('#notif-tab-content input[type="checkbox"]').forEach(cb => cb.checked = false);
}

async function saveNotifGrid() {
  const resultEl = document.getElementById('notif-grid-result');
  const configs = [];
  const seen = new Set();

  document.querySelectorAll('#notif-tab-content input[type="checkbox"][data-event]').forEach(cb => {
    const evt = cb.dataset.event;
    if (!seen.has(evt)) {
      seen.add(evt);
      configs.push({
        event_type: evt,
        push: !!document.querySelector(`input[data-event="${evt}"][data-channel="push"]`)?.checked,
        email: !!document.querySelector(`input[data-event="${evt}"][data-channel="email"]`)?.checked,
        whatsapp: !!document.querySelector(`input[data-event="${evt}"][data-channel="whatsapp"]`)?.checked,
        sms: !!document.querySelector(`input[data-event="${evt}"][data-channel="sms"]`)?.checked,
      });
    }
  });

  try {
    const res = await fetch(API + '/notification-config/events', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(configs),
    });
    const data = await res.json();
    if (res.ok && data.success) {
      showResult(resultEl, 'Notification settings saved!', 'success');
    } else {
      showResult(resultEl, data.detail || 'Save failed', 'error');
    }
  } catch (e) {
    showResult(resultEl, 'Error: ' + e.message, 'error');
  }
}


// ==================== TEMPLATES TAB ====================
async function loadNotifTemplatesTab() {
  const content = document.getElementById('notif-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const res = await fetch(API + '/notification-config/events');
    const events = await res.json();

    let html = `
      <div class="card" data-testid="templates-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
          <h3 style="margin:0;color:#C04365;font-size:16px">Notification Templates</h3>
          <button class="btn btn-outline btn-sm" data-testid="seed-defaults-btn" onclick="seedDefaultTemplates()">Reset to Defaults</button>
        </div>
        <p style="font-size:13px;color:#888;margin-bottom:16px">Configure message templates for each event. Use <code style="background:#F0D4DB;padding:2px 6px;border-radius:4px">{{variable}}</code> placeholders for dynamic content (e.g. {{employee_name}}, {{branch}}, {{amount}}).</p>
        <div style="display:flex;gap:16px">
          <div style="width:260px;border-right:1px solid #F0D4DB;padding-right:16px" id="notif-tpl-list">
            ${events.map(ev => `
              <div class="notif-tpl-item" data-testid="tpl-${ev.event_type}" onclick="selectNotifTemplate('${ev.event_type}')" style="padding:10px 12px;cursor:pointer;border-radius:6px;font-size:13px;margin-bottom:4px;border:1px solid transparent;transition:all 0.15s"
                onmouseover="this.style.background='#FDF5F7'" onmouseout="if(!this.classList.contains('active'))this.style.background=''">
                <div style="font-weight:600;color:#333">${ev.label}</div>
                <div style="font-size:11px;color:#999;margin-top:2px">${ev.category}</div>
              </div>
            `).join('')}
          </div>
          <div style="flex:1" id="notif-tpl-editor">
            <div style="text-align:center;padding:40px;color:#999">
              <p style="font-size:14px">Select an event from the left to edit its template</p>
            </div>
          </div>
        </div>
      </div>`;
    content.innerHTML = html;
    window._notifEventsList = events;
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

async function selectNotifTemplate(eventType) {
  // Highlight
  document.querySelectorAll('.notif-tpl-item').forEach(el => {
    el.classList.remove('active');
    el.style.background = '';
    el.style.borderColor = 'transparent';
  });
  const item = document.querySelector(`[data-testid="tpl-${eventType}"]`);
  if (item) {
    item.classList.add('active');
    item.style.background = '#F8E8EC';
    item.style.borderColor = '#F0D4DB';
  }

  const editor = document.getElementById('notif-tpl-editor');
  editor.innerHTML = '<div style="text-align:center;padding:20px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:20px;height:20px"></span></div>';

  try {
    const res = await fetch(API + '/notification-config/templates/' + eventType);
    const templates = await res.json();
    const evInfo = (window._notifEventsList || []).find(e => e.event_type === eventType) || {};

    editor.innerHTML = `
      <h4 style="margin:0 0 16px;color:#C04365">${evInfo.label || eventType}</h4>
      <div class="tabs" id="tpl-ch-tabs" style="margin-bottom:12px">
        <button class="tab-btn active" data-testid="tpl-tab-email" onclick="switchTplChannel('${eventType}','email',this)">Email</button>
        <button class="tab-btn" data-testid="tpl-tab-whatsapp" onclick="switchTplChannel('${eventType}','whatsapp',this)">WhatsApp</button>
        <button class="tab-btn" data-testid="tpl-tab-sms" onclick="switchTplChannel('${eventType}','sms',this)">SMS</button>
      </div>
      <div id="tpl-ch-form"></div>
    `;
    window._notifTemplates = templates;
    renderTplForm(eventType, 'email', templates.email || {});
  } catch (e) {
    editor.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

function switchTplChannel(eventType, channel, btn) {
  document.querySelectorAll('#tpl-ch-tabs .tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderTplForm(eventType, channel, (window._notifTemplates || {})[channel] || {});
}

function renderTplForm(eventType, channel, tpl) {
  const form = document.getElementById('tpl-ch-form');
  const showSubject = channel === 'email';

  form.innerHTML = `
    ${showSubject ? `
    <div class="form-group" style="margin-bottom:12px">
      <label>Subject</label>
      <input type="text" id="tpl-subject" data-testid="tpl-subject" value="${(tpl.subject || '').replace(/"/g, '&quot;')}" placeholder="e.g. Nishka One - {{event_name}}">
    </div>` : ''}
    <div class="form-group" style="margin-bottom:12px">
      <label>Message Body ${channel === 'email' ? '(HTML supported)' : ''}</label>
      <textarea id="tpl-body" data-testid="tpl-body" rows="${channel === 'email' ? 10 : 5}" style="width:100%;padding:10px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;font-family:monospace;resize:vertical;text-transform:none!important">${tpl.body || ''}</textarea>
    </div>
    <div style="display:flex;gap:8px">
      <button class="btn btn-primary btn-sm" data-testid="save-tpl-btn" onclick="saveNotifTemplate('${eventType}','${channel}')">Save Template</button>
    </div>
    <div class="result" id="tpl-result" data-testid="tpl-result"></div>
  `;
}

async function saveNotifTemplate(eventType, channel) {
  const resultEl = document.getElementById('tpl-result');
  const subjectEl = document.getElementById('tpl-subject');
  const bodyEl = document.getElementById('tpl-body');

  const body = {
    subject: subjectEl ? subjectEl.value : '',
    body: bodyEl ? bodyEl.value : '',
  };

  try {
    const res = await fetch(API + '/notification-config/templates/' + eventType + '/' + channel, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (res.ok && data.success) {
      showResult(resultEl, 'Template saved!', 'success');
    } else {
      showResult(resultEl, data.detail || 'Save failed', 'error');
    }
  } catch (e) {
    showResult(resultEl, 'Error: ' + e.message, 'error');
  }
}

async function seedDefaultTemplates() {
  if (!confirm('This will reset all templates to their default content. Custom templates you have NOT modified will be overwritten. Continue?')) return;
  try {
    // Delete all existing templates first so seed can re-populate
    const delRes = await fetch(API + '/notification-config/templates/seed-defaults', { method: 'POST' });
    const data = await delRes.json();
    if (delRes.ok && data.success) {
      alert(data.message || 'Default templates loaded!');
      loadNotifTemplatesTab();
    } else {
      alert(data.detail || 'Failed to seed templates');
    }
  } catch (e) {
    alert('Error: ' + e.message);
  }
}



// ==================== NOTIFICATION LOG TAB ====================
async function loadNotifLogTab() {
  const content = document.getElementById('notif-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    // Also load email log from email_service
    const [notifRes, emailRes] = await Promise.all([
      fetch(API + '/notification-config/log?limit=50'),
      fetch(API + '/email/log?limit=50'),
    ]);
    const notifData = await notifRes.json();
    const emailData = await emailRes.json();

    // Merge and sort
    const allLogs = [
      ...(notifData.logs || []).map(l => ({ ...l, source: 'notification' })),
      ...(emailData.logs || []).map(l => ({ ...l, channel: 'email', source: 'email_service' })),
    ].sort((a, b) => (b.sent_at || '').localeCompare(a.sent_at || ''));

    let html = `
      <div class="card" data-testid="notification-log-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
          <h3 style="margin:0;color:#C04365;font-size:16px">Notification Log</h3>
          <button class="btn btn-outline btn-sm" data-testid="refresh-log-btn" onclick="loadNotifLogTab()">Refresh</button>
        </div>`;

    if (allLogs.length === 0) {
      html += '<p style="text-align:center;color:#999;padding:40px">No notifications sent yet.</p>';
    } else {
      html += `<div style="max-height:500px;overflow-y:auto">
        <table data-testid="notif-log-table">
          <thead><tr>
            <th>Date/Time</th>
            <th>Channel</th>
            <th>Recipient</th>
            <th>Subject</th>
            <th>Status</th>
          </tr></thead><tbody>`;

      allLogs.forEach(log => {
        const chIcon = log.channel === 'email' ? '&#9993;' : log.channel === 'whatsapp' ? '&#9742;' : '&#128172;';
        const chColor = log.channel === 'email' ? '#5E35B1' : log.channel === 'whatsapp' ? '#2E7D32' : '#1976D2';
        const statusColor = log.status === 'sent' ? '#2E7D32' : log.status === 'failed' ? '#C62828' : '#FF8F00';
        const recipient = Array.isArray(log.to) ? log.to.join(', ') : (log.to || '-');

        html += `<tr>
          <td style="font-size:12px;white-space:nowrap">${log.sent_at ? new Date(log.sent_at).toLocaleString() : '-'}</td>
          <td><span style="color:${chColor};font-weight:600;font-size:12px">${chIcon} ${(log.channel || '').toUpperCase()}</span></td>
          <td style="font-size:12px;max-width:200px;overflow:hidden;text-overflow:ellipsis">${recipient}</td>
          <td style="font-size:12px">${log.subject || '-'}</td>
          <td><span style="background:${statusColor}20;color:${statusColor};padding:2px 10px;border-radius:12px;font-size:11px;font-weight:600;text-transform:uppercase">${log.status || 'unknown'}</span></td>
        </tr>`;
      });

      html += '</tbody></table></div>';
    }

    html += '</div>';
    content.innerHTML = html;
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

// ==================== RULES & RECIPIENTS TAB ====================
// Centralised admin UI to configure recipients & notification rules for all
// automated alerts (GP Alerts, Daily Target Digest, Audit Reminders, SLA
// Alerts, Overdue Task Alerts). No more hunting across pages to change "who
// gets which email".

async function loadNotifRulesTab() {
  const content = document.getElementById('notif-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const [gpRes, digestRes, discDigestRes, alertRes, remRes, escRes, revRes] = await Promise.all([
      fetch(API + '/gp-alerts/settings').then(r => r.json()).catch(() => ({})),
      fetch(API + '/target-digest/settings').then(r => r.json()).catch(() => ({})),
      fetch(API + '/discount-digest/settings').then(r => r.json()).catch(() => ({})),
      fetch(API + '/alerts/config').then(r => r.json()).catch(() => ({})),
      fetch(API + '/permission-audits/reminder-settings').then(r => r.json()).catch(() => ({})),
      fetch(API + '/permission-audits/escalation-settings').then(r => r.json()).catch(() => ({})),
      fetch(API + '/permission-audits/review-trigger-settings').then(r => r.json()).catch(() => ({})),
    ]);

    window._notifRules = {
      gp: gpRes || {},
      digest: digestRes || {},
      discDigest: discDigestRes || {},
      alertCfg: alertRes.config || {},
      auditReminder: remRes || {},
      auditEscalation: escRes || {},
      auditReview: revRes || {},
    };

    renderRulesUI();
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error loading rules: ' + e.message + '</p>';
  }
}

function renderRulesUI() {
  const r = window._notifRules || {};
  const content = document.getElementById('notif-tab-content');

  content.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:16px">

      ${ruleCard({
        id: 'gp',
        title: 'Gold GP Alerts',
        subtitle: 'Triggered when gold gross-profit % breaches floor or ceiling for any branch × purity. Also included in the Home Leadership Alerts card.',
        icon: '&#128200;',
        iconBg: '#FEE2E2',
        iconColor: '#DC2626',
        enabled: r.gp.enabled !== false,
        previewType: 'gp_alert',
        fields: [
          { type: 'emails', label: 'Email Recipients', key: 'recipients', value: r.gp.recipients || [], placeholder: 'coo@nishka.ae' },
          { type: 'emp_ids', label: 'In-App Notify Employees', key: 'notify_employee_ids', value: r.gp.notify_employee_ids || [], placeholder: '006' },
          { type: 'purity_floors', label: 'Purity Floors (GP%)', key: 'floors', value: r.gp.floors || { '22K': 2, '24K': 0.5, '18K': 5, '14K': 5 } },
          { type: 'number', label: 'Ceiling GP %', key: 'ceiling_pct', value: r.gp.ceiling_pct ?? 60, min: 0, max: 100, step: 0.5 },
          { type: 'number', label: 'Making Discount Ceiling % (0=off)', key: 'making_discount_ceiling_pct', value: r.gp.making_discount_ceiling_pct ?? 0, min: 0, max: 100, step: 1 },
          { type: 'number', label: 'Net Discount Ceiling % (0=off)', key: 'net_discount_ceiling_pct', value: r.gp.net_discount_ceiling_pct ?? 0, min: 0, max: 100, step: 0.5 },
        ],
        saveFn: 'saveGPRules',
      })}

      ${ruleCard({
        id: 'digest',
        title: 'Daily Target Digest',
        subtitle: 'Daily achievement summary emailed to leadership. Fires at the configured UAE time.',
        icon: '&#128205;',
        iconBg: '#FEF3C7',
        iconColor: '#D97706',
        enabled: r.digest.enabled === true,
        previewType: 'digest',
        fields: [
          { type: 'emails', label: 'Email Recipients', key: 'recipients', value: r.digest.recipients || [] },
          { type: 'emp_ids', label: 'In-App Notify Employees', key: 'employee_ids', value: r.digest.employee_ids || [] },
          { type: 'time', label: 'Send Time (UAE)', hourKey: 'hour_uae', minuteKey: 'minute_uae', hour: r.digest.hour_uae ?? 21, minute: r.digest.minute_uae ?? 0 },
          { type: 'number', label: 'Amber Threshold %', key: 'amber_threshold_pct', value: r.digest.amber_threshold_pct ?? 70, min: 0, max: 100 },
          { type: 'number', label: 'Green Threshold %', key: 'green_threshold_pct', value: r.digest.green_threshold_pct ?? 95, min: 0, max: 100 },
        ],
        saveFn: 'saveDigestRules',
        testBtn: { label: 'Send Test Digest Now', fn: 'testDigest' },
      })}

      ${ruleCard({
        id: 'discDigest',
        title: 'Weekly Discount Leaderboard',
        subtitle: 'Top discounters of the month with vs-previous-month delta. Emailed once per week to leadership for proactive margin protection.',
        icon: '&#127942;',
        iconBg: '#FEF3C7',
        iconColor: '#B45309',
        enabled: r.discDigest.enabled === true,
        previewType: 'disc_digest',
        fields: [
          { type: 'emails', label: 'Email Recipients', key: 'recipients', value: r.discDigest.recipients || [] },
          { type: 'emp_ids', label: 'In-App Notify Employees', key: 'employee_ids', value: r.discDigest.employee_ids || [] },
          { type: 'weekday', label: 'Send Day (UAE)', key: 'day_of_week', value: r.discDigest.day_of_week ?? 0 },
          { type: 'time', label: 'Send Time (UAE)', hourKey: 'hour_uae', minuteKey: 'minute_uae', hour: r.discDigest.hour_uae ?? 9, minute: r.discDigest.minute_uae ?? 0 },
          { type: 'number', label: 'Top N Discounters', key: 'top_n', value: r.discDigest.top_n ?? 5, min: 1, max: 25 },
          { type: 'number', label: 'Min Invoices', key: 'min_invoices', value: r.discDigest.min_invoices ?? 3, min: 1, max: 100 },
        ],
        saveFn: 'saveDiscountDigestRules',
        testBtn: { label: 'Send Test Leaderboard Now', fn: 'testDiscountDigest' },
      })}

      ${ruleCard({
        id: 'alertCfg',
        title: 'Overdue Task / SLA Alerts',
        subtitle: 'Drives overdue-task reminders and helpdesk SLA breach notifications. Escalates through Level 1 → 2 → 3.',
        icon: '&#9203;',
        iconBg: '#DBEAFE',
        iconColor: '#2563EB',
        enabled: r.alertCfg.escalation_enabled !== false,
        previewType: 'overdue_sla',
        fields: [
          { type: 'roles', label: 'Notify Roles', key: 'notify_roles', value: r.alertCfg.notify_roles || [] },
          { type: 'number', label: 'Level 1 Trigger (days overdue)', key: 'level1_days', value: r.alertCfg.level1_days ?? 0 },
          { type: 'number', label: 'Level 2 Trigger (days overdue)', key: 'level2_days', value: r.alertCfg.level2_days ?? 3 },
          { type: 'number', label: 'Level 3 Trigger (days overdue)', key: 'level3_days', value: r.alertCfg.level3_days ?? 7 },
          { type: 'number', label: 'Active Hours Start (UAE)', key: 'active_hours_start', value: r.alertCfg.active_hours_start ?? 7, min: 0, max: 23 },
          { type: 'number', label: 'Active Hours End (UAE)', key: 'active_hours_end', value: r.alertCfg.active_hours_end ?? 22, min: 0, max: 23 },
          { type: 'toggle', label: 'SLA Breach Alerts', key: 'sla_check_enabled', value: r.alertCfg.sla_check_enabled !== false },
        ],
        saveFn: 'saveAlertCfgRules',
      })}

      ${ruleCard({
        id: 'auditReminder',
        title: 'Audit Reminders',
        subtitle: 'Pre-due reminders sent to branch managers for scheduled audits.',
        icon: '&#128231;',
        iconBg: '#E0E7FF',
        iconColor: '#4F46E5',
        enabled: r.auditReminder.enabled !== false,
        previewType: 'audit_reminder',
        fields: [
          { type: 'emp_ids', label: 'Notify Employees (Branch Managers)', key: 'notify_employee_ids', value: r.auditReminder.notify_employee_ids || [] },
          { type: 'number', label: 'Days Before Due', key: 'days_before', value: r.auditReminder.days_before ?? 3, min: 0, max: 30 },
        ],
        saveFn: 'saveAuditReminderRules',
      })}

      ${ruleCard({
        id: 'auditEscalation',
        title: 'Audit Escalations',
        subtitle: 'When audits go unresolved, escalate to leadership.',
        icon: '&#128680;',
        iconBg: '#FEE2E2',
        iconColor: '#DC2626',
        enabled: r.auditEscalation.enabled !== false,
        previewType: 'audit_escalation',
        fields: [
          { type: 'emp_ids', label: 'Escalate To (Employee IDs)', key: 'notify_employee_ids', value: r.auditEscalation.notify_employee_ids || [] },
          { type: 'number', label: 'Escalate After Days', key: 'days_after_due', value: r.auditEscalation.days_after_due ?? 2, min: 1, max: 30 },
        ],
        saveFn: 'saveAuditEscalationRules',
      })}

    </div>
  `;
}

// Generic card renderer
function ruleCard(cfg) {
  return `
    <div class="card" data-testid="rule-card-${cfg.id}" style="padding:20px;border:1px solid #F0D4DB">
      <div style="display:flex;align-items:flex-start;gap:14px;margin-bottom:16px">
        <div style="width:44px;height:44px;border-radius:12px;background:${cfg.iconBg};color:${cfg.iconColor};display:flex;align-items:center;justify-content:center;font-size:22px;flex-shrink:0">${cfg.icon}</div>
        <div style="flex:1">
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:4px">
            <h3 style="margin:0;font-size:16px;font-weight:700;color:#1F2937">${cfg.title}</h3>
            <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:12px;background:${cfg.enabled ? '#D1FAE5' : '#FEE2E2'};color:${cfg.enabled ? '#065F46' : '#991B1B'};padding:3px 10px;border-radius:12px;font-weight:600">
              <input type="checkbox" ${cfg.enabled ? 'checked' : ''} onchange="setRuleEnabled('${cfg.id}', this.checked)" data-testid="rule-enabled-${cfg.id}" style="margin:0">
              ${cfg.enabled ? 'ENABLED' : 'DISABLED'}
            </label>
          </div>
          <p style="margin:0;font-size:12px;color:#6B7280;line-height:1.5">${cfg.subtitle}</p>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-bottom:14px">
        ${cfg.fields.map(f => renderRuleField(cfg.id, f)).join('')}
      </div>

      <div style="display:flex;gap:8px;flex-wrap:wrap;border-top:1px solid #F3E7EC;padding-top:12px">
        <button onclick="${cfg.saveFn}()" data-testid="rule-save-${cfg.id}" style="background:#C04365;color:#fff;border:none;padding:8px 18px;border-radius:6px;font-size:13px;font-weight:600;cursor:pointer">
          <i class="fa fa-save"></i> Save Changes
        </button>
        <button onclick="previewNotification('${cfg.previewType}','${cfg.title.replace(/'/g, "&#39;")}')" data-testid="rule-preview-${cfg.id}" style="background:#fff;color:#4F46E5;border:1px solid #4F46E5;padding:8px 14px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer">
          <i class="fa fa-envelope-open-o"></i> Preview &amp; Test
        </button>
        ${cfg.testBtn ? `<button onclick="${cfg.testBtn.fn}()" data-testid="rule-test-${cfg.id}" style="background:#fff;color:#C04365;border:1px solid #C04365;padding:8px 14px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer"><i class="fa fa-paper-plane"></i> ${cfg.testBtn.label}</button>` : ''}
      </div>
    </div>
  `;
}

function renderRuleField(cardId, f) {
  const label = `<label style="display:block;font-size:11px;text-transform:uppercase;color:#6B7280;font-weight:700;letter-spacing:0.5px;margin-bottom:4px">${f.label}</label>`;

  if (f.type === 'emails' || f.type === 'emp_ids' || f.type === 'roles') {
    const items = Array.isArray(f.value) ? f.value : [];
    const ph = f.placeholder || (f.type === 'emails' ? 'user@example.com' : f.type === 'roles' ? 'hr, coo, superadmin' : 'Employee ID');
    return `
      <div>
        ${label}
        <div id="chips-${cardId}-${f.key}" style="min-height:38px;border:1px solid #E5E7EB;border-radius:6px;padding:4px;display:flex;flex-wrap:wrap;gap:4px;background:#fff">
          ${items.map(v => `<span style="background:#FCE7F3;color:#9D174D;padding:4px 8px;border-radius:12px;font-size:12px;display:inline-flex;align-items:center;gap:6px">${escapeHtml(v)}<button onclick="removeChip('${cardId}','${f.key}','${escapeHtml(v)}')" style="background:none;border:none;color:#9D174D;cursor:pointer;padding:0;font-size:14px;font-weight:700">&times;</button></span>`).join('')}
          <input type="text" placeholder="${ph}" style="border:none;outline:none;flex:1;min-width:120px;padding:4px" data-testid="chip-input-${cardId}-${f.key}" onkeydown="if(event.key==='Enter'||event.key===','){event.preventDefault();addChip('${cardId}','${f.key}',this)}" onblur="if(this.value.trim())addChip('${cardId}','${f.key}',this)">
        </div>
        <div style="font-size:10px;color:#9CA3AF;margin-top:3px">Press Enter or comma to add</div>
      </div>
    `;
  }

  if (f.type === 'number') {
    return `
      <div>
        ${label}
        <input type="number" value="${f.value}" ${f.min !== undefined ? `min="${f.min}"` : ''} ${f.max !== undefined ? `max="${f.max}"` : ''} ${f.step ? `step="${f.step}"` : ''} onchange="setRuleField('${cardId}','${f.key}',parseFloat(this.value))" data-testid="field-${cardId}-${f.key}" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;font-size:13px">
      </div>
    `;
  }

  if (f.type === 'toggle') {
    return `
      <div>
        ${label}
        <label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer;margin-top:6px">
          <input type="checkbox" ${f.value ? 'checked' : ''} onchange="setRuleField('${cardId}','${f.key}',this.checked)" data-testid="field-${cardId}-${f.key}">
          <span style="font-size:13px">${f.value ? 'On' : 'Off'}</span>
        </label>
      </div>
    `;
  }

  if (f.type === 'time') {
    return `
      <div>
        ${label}
        <div style="display:flex;gap:6px;align-items:center">
          <input type="number" min="0" max="23" value="${f.hour}" onchange="setRuleField('${cardId}','${f.hourKey}',parseInt(this.value)||0)" data-testid="field-${cardId}-${f.hourKey}" style="width:60px;padding:8px;border:1px solid #E5E7EB;border-radius:6px;text-align:center">
          <span style="font-weight:700;color:#6B7280">:</span>
          <input type="number" min="0" max="59" value="${f.minute}" onchange="setRuleField('${cardId}','${f.minuteKey}',parseInt(this.value)||0)" data-testid="field-${cardId}-${f.minuteKey}" style="width:60px;padding:8px;border:1px solid #E5E7EB;border-radius:6px;text-align:center">
          <span style="font-size:11px;color:#6B7280">UAE</span>
        </div>
      </div>
    `;
  }

  if (f.type === 'weekday') {
    const days = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
    return `
      <div>
        ${label}
        <select onchange="setRuleField('${cardId}','${f.key}',parseInt(this.value))" data-testid="field-${cardId}-${f.key}" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;font-size:13px;background:#fff">
          ${days.map((d, i) => `<option value="${i}" ${i === f.value ? 'selected' : ''}>${d}</option>`).join('')}
        </select>
      </div>
    `;
  }

  if (f.type === 'purity_floors') {
    const floors = f.value || {};
    const purities = ['24K', '22K', '21K', '18K', '14K'];
    return `
      <div style="grid-column:1/-1">
        ${label}
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:8px">
          ${purities.map(p => `
            <div style="border:1px solid #E5E7EB;border-radius:6px;padding:6px">
              <div style="font-size:11px;color:#6B7280;font-weight:600">${p}</div>
              <input type="number" step="0.5" value="${floors[p] ?? ''}" placeholder="—" onchange="setFloorField('${cardId}','${p}',this.value)" data-testid="floor-${cardId}-${p}" style="width:100%;padding:4px;border:none;outline:none;font-size:14px;font-weight:700;color:#C04365">
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  return '';
}

// ---------- State helpers ----------

function _rulesState(id) {
  const map = { gp: 'gp', digest: 'digest', discDigest: 'discDigest', alertCfg: 'alertCfg', auditReminder: 'auditReminder', auditEscalation: 'auditEscalation', auditReview: 'auditReview' };
  return window._notifRules[map[id]];
}

function setRuleEnabled(id, enabled) {
  const s = _rulesState(id);
  if (id === 'alertCfg') s.escalation_enabled = enabled;
  else s.enabled = enabled;
  renderRulesUI();
}

function setRuleField(id, key, value) {
  _rulesState(id)[key] = value;
}

function setFloorField(id, purity, value) {
  const s = _rulesState(id);
  s.floors = s.floors || {};
  const v = parseFloat(value);
  if (isNaN(v)) { delete s.floors[purity]; } else { s.floors[purity] = v; }
}

function addChip(id, key, input) {
  const val = input.value.trim().replace(/,$/, '');
  if (!val) return;
  const s = _rulesState(id);
  s[key] = s[key] || [];
  if (!s[key].includes(val)) s[key].push(val);
  input.value = '';
  renderRulesUI();
}

function removeChip(id, key, val) {
  const s = _rulesState(id);
  s[key] = (s[key] || []).filter(x => x !== val);
  renderRulesUI();
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

// ---------- Save handlers ----------

async function _saveRules(url, payload, okMsg) {
  try {
    const res = await fetch(API + url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const t = await res.text();
      throw new Error(t || ('HTTP ' + res.status));
    }
    showToast(okMsg, 'success');
  } catch (e) {
    showToast('Save failed: ' + e.message, 'error');
  }
}

async function saveGPRules() {
  const s = window._notifRules.gp;
  await _saveRules('/gp-alerts/settings', {
    enabled: s.enabled !== false,
    floors: s.floors || {},
    ceiling_pct: s.ceiling_pct ?? 60,
    making_discount_ceiling_pct: s.making_discount_ceiling_pct ?? 0,
    net_discount_ceiling_pct: s.net_discount_ceiling_pct ?? 0,
    notify_employee_ids: s.notify_employee_ids || [],
    recipients: s.recipients || [],
    years_to_check: s.years_to_check || [],
  }, 'GP Alert rules saved');
}

async function saveDigestRules() {
  const s = window._notifRules.digest;
  await _saveRules('/target-digest/settings', {
    enabled: s.enabled === true,
    hour_uae: s.hour_uae ?? 21,
    minute_uae: s.minute_uae ?? 0,
    recipients: s.recipients || [],
    employee_ids: s.employee_ids || [],
    amber_threshold_pct: s.amber_threshold_pct ?? 70,
    green_threshold_pct: s.green_threshold_pct ?? 95,
  }, 'Daily digest rules saved');
}

async function saveAlertCfgRules() {
  const s = window._notifRules.alertCfg;
  await _saveRules('/alerts/config', { config: s }, 'Alert config saved');
}

async function saveAuditReminderRules() {
  const s = window._notifRules.auditReminder;
  await _saveRules('/permission-audits/reminder-settings', s, 'Audit reminder rules saved');
}

async function saveAuditEscalationRules() {
  const s = window._notifRules.auditEscalation;
  await _saveRules('/permission-audits/escalation-settings', s, 'Audit escalation rules saved');
}

async function testDigest() {
  try {
    const res = await fetch(API + '/target-digest/test', { method: 'POST' });
    const j = await res.json();
    if (res.ok) {
      showToast(`Test digest sent. Email: ${j.email?.success ? 'OK' : 'failed'}, In-App: ${j.in_app_count || 0}`, 'success');
    } else throw new Error(j.detail || 'Failed');
  } catch (e) {
    showToast('Test failed: ' + e.message, 'error');
  }
}

async function saveDiscountDigestRules() {
  const s = window._notifRules.discDigest;
  await _saveRules('/discount-digest/settings', {
    enabled: s.enabled === true,
    day_of_week: s.day_of_week ?? 0,
    hour_uae: s.hour_uae ?? 9,
    minute_uae: s.minute_uae ?? 0,
    top_n: s.top_n ?? 5,
    min_invoices: s.min_invoices ?? 3,
    recipients: s.recipients || [],
    employee_ids: s.employee_ids || [],
  }, 'Weekly discount digest rules saved');
}

async function testDiscountDigest() {
  try {
    const res = await fetch(API + '/discount-digest/test', { method: 'POST' });
    const j = await res.json();
    if (res.ok) {
      const emailOk = j.email?.success ? 'OK' : (j.email?.reason === 'no_recipients' ? 'no recipients' : 'failed');
      showToast(`Test leaderboard generated. Email: ${emailOk}, Top ${j.rows || 0} discounters vs ${j.previous_month || '—'}`, 'success');
    } else throw new Error(j.detail || 'Failed');
  } catch (e) {
    showToast('Test failed: ' + e.message, 'error');
  }
}

function showToast(msg, type) {
  const existing = document.getElementById('rules-toast');
  if (existing) existing.remove();
  const bg = type === 'error' ? '#DC2626' : '#059669';
  const el = document.createElement('div');
  el.id = 'rules-toast';
  el.setAttribute('data-testid', 'rules-toast');
  el.style.cssText = `position:fixed;top:24px;right:24px;background:${bg};color:#fff;padding:12px 18px;border-radius:8px;box-shadow:0 8px 20px rgba(0,0,0,0.15);z-index:9999;font-size:13px;font-weight:600`;
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}


// ==================== PREVIEW & TEST MODAL ====================
// Opens a side-drawer modal that shows the exact HTML email that will be
// sent, the resolved recipient list, and optionally a "Send Real Test Email"
// button (digest only — the others are not wired to SMTP for test sends yet).

async function previewNotification(type, title) {
  // Close any existing modal
  const existing = document.getElementById('preview-modal');
  if (existing) existing.remove();

  const overlay = document.createElement('div');
  overlay.id = 'preview-modal';
  overlay.setAttribute('data-testid', `preview-modal-${type}`);
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,0.45);z-index:9998;display:flex;justify-content:flex-end;animation:fadeIn 0.18s ease-out';
  overlay.innerHTML = `
    <div style="background:#fff;width:min(720px,100%);height:100%;display:flex;flex-direction:column;box-shadow:-8px 0 24px rgba(0,0,0,0.18);animation:slideIn 0.22s ease-out">
      <div style="padding:18px 22px;border-bottom:1px solid #E5E7EB;display:flex;align-items:center;gap:12px;background:linear-gradient(90deg,#8B1A3A,#C04365);color:#fff">
        <i class="fa fa-envelope-open-o" style="font-size:18px"></i>
        <div style="flex:1">
          <div style="font-size:10px;letter-spacing:2px;opacity:0.85">PREVIEW &amp; TEST</div>
          <div style="font-size:16px;font-weight:700;margin-top:2px">${title}</div>
        </div>
        <button onclick="document.getElementById('preview-modal').remove()" data-testid="preview-close" style="background:rgba(255,255,255,0.18);color:#fff;border:none;width:32px;height:32px;border-radius:16px;cursor:pointer;font-size:18px">×</button>
      </div>
      <div id="preview-body" style="flex:1;overflow:auto;padding:16px;background:#FAFAFA">
        <div style="text-align:center;padding:40px;color:#6B7280"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px;display:inline-block"></span><div style="margin-top:12px;font-size:12px">Loading preview…</div></div>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) overlay.remove();
  });

  try {
    const res = await fetch(API + '/notifications/preview/' + type);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();

    const body = document.getElementById('preview-body');
    const emailChips = (data.recipients || []).length
      ? data.recipients.map(e => `<span style="background:#FCE7F3;color:#9D174D;padding:3px 9px;border-radius:10px;font-size:11px;margin:2px;display:inline-block">${escapeHtml(e)}</span>`).join('')
      : '<span style="color:#DC2626;font-size:11px;font-style:italic">⚠ No email recipients configured</span>';
    const empChips = (data.employee_ids || []).length
      ? data.employee_ids.map(e => `<span style="background:#E0E7FF;color:#4338CA;padding:3px 9px;border-radius:10px;font-size:11px;margin:2px;display:inline-block">${escapeHtml(e)}</span>`).join('')
      : '<span style="color:#6B7280;font-size:11px;font-style:italic">No in-app recipients</span>';

    body.innerHTML = `
      <!-- Status badges -->
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
        <span style="background:${data.enabled ? '#D1FAE5' : '#FEE2E2'};color:${data.enabled ? '#065F46' : '#991B1B'};padding:4px 12px;border-radius:12px;font-size:11px;font-weight:700;text-transform:uppercase">${data.enabled ? '✓ Enabled' : '⊘ Disabled'}</span>
        ${data.next_fire ? `<span style="background:#F3E8FF;color:#6B21A8;padding:4px 12px;border-radius:12px;font-size:11px;font-weight:600">⏱ ${escapeHtml(data.next_fire)}</span>` : ''}
        ${data.alert_count !== undefined ? `<span style="background:#FEE2E2;color:#991B1B;padding:4px 12px;border-radius:12px;font-size:11px;font-weight:600">${data.alert_count} anomalies</span>` : ''}
        ${data.branches ? `<span style="background:#DBEAFE;color:#1E3A8A;padding:4px 12px;border-radius:12px;font-size:11px;font-weight:600">${data.branches} branches</span>` : ''}
        ${data.notify_roles ? `<span style="background:#FEF3C7;color:#78350F;padding:4px 12px;border-radius:12px;font-size:11px;font-weight:600">Roles: ${escapeHtml((data.notify_roles || []).join(', '))}</span>` : ''}
      </div>

      <!-- Subject -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:10px 12px;margin-bottom:10px">
        <div style="font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700;letter-spacing:0.5px">Subject</div>
        <div style="font-size:14px;color:#111827;margin-top:2px;font-weight:600">${escapeHtml(data.subject || '')}</div>
      </div>

      <!-- Email Recipients -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:10px 12px;margin-bottom:10px">
        <div style="font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700;letter-spacing:0.5px;margin-bottom:6px">Email Recipients (${(data.recipients || []).length})</div>
        <div>${emailChips}</div>
      </div>

      <!-- In-App Recipients -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:10px 12px;margin-bottom:14px">
        <div style="font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700;letter-spacing:0.5px;margin-bottom:6px">In-App Notify (${(data.employee_ids || []).length})</div>
        <div>${empChips}</div>
      </div>

      <!-- HTML Preview -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;overflow:hidden">
        <div style="padding:8px 12px;background:#F9FAFB;border-bottom:1px solid #E5E7EB;font-size:10px;color:#6B7280;text-transform:uppercase;font-weight:700;letter-spacing:0.5px">Email Preview</div>
        <iframe id="preview-iframe" data-testid="preview-iframe" style="width:100%;height:520px;border:none;background:#fff"></iframe>
      </div>

      ${type === 'digest' ? `
        <div style="margin-top:14px;padding:12px;background:#FEF3C7;border:1px solid #FCD34D;border-radius:8px">
          <div style="font-size:12px;color:#78350F;margin-bottom:8px">⚡ This will actually email the digest to all recipients above (subject tagged <strong>[TEST]</strong>).</div>
          <button onclick="testDigest()" data-testid="preview-send-test" style="background:#D97706;color:#fff;border:none;padding:8px 16px;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer">
            <i class="fa fa-paper-plane"></i> Send Real Test Email Now
          </button>
        </div>
      ` : ''}
    `;

    // Inject HTML into iframe
    const iframe = document.getElementById('preview-iframe');
    if (iframe && iframe.contentWindow) {
      iframe.contentWindow.document.open();
      iframe.contentWindow.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0;padding:16px;font-family:Arial,sans-serif;background:#F3F4F6">${data.html || '<p style="color:#6B7280">No preview HTML.</p>'}</body></html>`);
      iframe.contentWindow.document.close();
    }
  } catch (e) {
    document.getElementById('preview-body').innerHTML = `<div style="padding:40px;text-align:center;color:#DC2626">Failed to load preview: ${e.message}</div>`;
  }
}

// Animation keyframes (inject once)
if (!document.getElementById('rules-anim-style')) {
  const st = document.createElement('style');
  st.id = 'rules-anim-style';
  st.textContent = '@keyframes fadeIn{from{opacity:0}to{opacity:1}}@keyframes slideIn{from{transform:translateX(60px);opacity:0}to{transform:translateX(0);opacity:1}}';
  document.head.appendChild(st);
}

