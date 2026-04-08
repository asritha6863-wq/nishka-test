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
      <div class="form-row">
        <div class="form-group">
          <label>User Name (Sender Email)</label>
          <input type="email" id="notif-email-user" data-testid="notif-email-user" value="${config.sender_email || ''}" placeholder="nishkaone@nishkajewellery.com" style="text-transform:none!important">
        </div>
        <div class="form-group">
          <label>Password / App Password</label>
          <input type="password" id="notif-email-pass" data-testid="notif-email-pass" value="${config.sender_password || ''}" placeholder="Enter app password">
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
  if (channel === 'email') {
    recipient = prompt('Enter test email address:');
  } else if (channel === 'whatsapp') {
    recipient = prompt('Enter test phone number (with country code, e.g. +971...):');
  } else if (channel === 'sms') {
    recipient = prompt('Enter test phone number (with country code):');
  }
  if (!recipient) return;

  const resultEl = document.getElementById('notif-ch-result');
  showResult(resultEl, 'Sending test message...', 'success');

  try {
    const res = await fetch(API + '/notification-config/channels/' + channel + '/test?recipient=' + encodeURIComponent(recipient), { method: 'POST' });
    const data = await res.json();
    if (res.ok) {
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
