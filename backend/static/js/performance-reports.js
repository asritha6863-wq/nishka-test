/**
 * Performance Reports - Admin Portal Module
 * Generate, preview, and send monthly performance reports with AI summaries.
 */

async function renderPerformanceReports(container) {
  container.innerHTML = `
    <div class="page-header">
      <h2>Performance Reports</h2>
    </div>
    <div class="tabs" id="report-tabs" data-testid="report-tabs">
      <button class="tab-btn active" data-testid="tab-generate" onclick="switchReportTab('generate')">Generate Report</button>
      <button class="tab-btn" data-testid="tab-settings" onclick="switchReportTab('settings')">Report Settings</button>
      <button class="tab-btn" data-testid="tab-history" onclick="switchReportTab('history')">Report History</button>
    </div>
    <div id="report-tab-content"></div>
  `;
  await loadReportGenerateTab();
}

function switchReportTab(tab) {
  document.querySelectorAll('#report-tabs .tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelector(`#report-tabs .tab-btn[data-testid="tab-${tab}"]`).classList.add('active');
  if (tab === 'generate') loadReportGenerateTab();
  else if (tab === 'settings') loadReportSettingsTab();
  else if (tab === 'history') loadReportHistoryTab();
}

// ==================== GENERATE TAB ====================
async function loadReportGenerateTab() {
  const content = document.getElementById('report-tab-content');
  const now = new Date();
  const prevMonth = now.getMonth() === 0 ? 12 : now.getMonth();
  const prevYear = now.getMonth() === 0 ? now.getFullYear() - 1 : now.getFullYear();

  const monthOpts = ['','January','February','March','April','May','June','July','August','September','October','November','December']
    .map((m, i) => i === 0 ? '' : `<option value="${i}" ${i === prevMonth ? 'selected' : ''}>${m}</option>`).join('');

  content.innerHTML = `
    <div class="card" data-testid="generate-card">
      <h3 style="margin:0 0 16px;color:#C04365">Generate Monthly Performance Report</h3>
      <div class="form-row">
        <div class="form-group">
          <label>Month</label>
          <select id="rpt-month" data-testid="rpt-month">${monthOpts}</select>
        </div>
        <div class="form-group">
          <label>Year</label>
          <input type="number" id="rpt-year" data-testid="rpt-year" value="${prevYear}" min="2024" max="2030">
        </div>
      </div>
      <div style="display:flex;gap:8px;margin-bottom:16px">
        <button class="btn btn-info" data-testid="preview-report-btn" onclick="generateReport(true)">Preview Report</button>
        <button class="btn btn-primary" data-testid="send-report-btn" onclick="generateReport(false)">Generate & Send Email</button>
      </div>
      <div class="result" id="rpt-result" data-testid="rpt-result"></div>
      <div id="rpt-preview" data-testid="rpt-preview" style="margin-top:16px"></div>
    </div>
  `;
}

async function generateReport(previewOnly) {
  const month = document.getElementById('rpt-month').value;
  const year = document.getElementById('rpt-year').value;
  const resultEl = document.getElementById('rpt-result');
  const previewEl = document.getElementById('rpt-preview');

  if (!month || !year) {
    resultEl.textContent = 'Please select month and year';
    resultEl.className = 'result show error';
    return;
  }

  resultEl.textContent = previewOnly ? 'Generating preview...' : 'Generating and sending report...';
  resultEl.className = 'result show success';
  previewEl.innerHTML = '';

  try {
    const url = `${API}/reports/generate?month=${month}&year=${year}&preview_only=${previewOnly}&send_email=${!previewOnly}`;
    const res = await fetch(url, { method: 'POST' });
    const data = await res.json();

    if (res.ok && data.success) {
      resultEl.textContent = data.message || (previewOnly ? 'Preview generated' : 'Report sent!');
      resultEl.className = 'result show success';

      if (data.html) {
        previewEl.innerHTML = `
          <div style="border:1px solid #F0D4DB;border-radius:8px;overflow:hidden;margin-top:12px">
            <div style="background:#F8E8EC;padding:10px 16px;display:flex;justify-content:space-between;align-items:center">
              <span style="font-size:13px;font-weight:600;color:#C04365">Email Preview</span>
              ${data.ai_summary ? '<span style="font-size:11px;background:#7c3aed;color:#fff;padding:2px 8px;border-radius:4px">AI Summary Included</span>' : ''}
            </div>
            <div style="padding:16px;background:#fff;max-height:600px;overflow-y:auto">
              ${data.html}
            </div>
          </div>`;
      }
    } else {
      resultEl.textContent = data.detail || data.message || 'Generation failed';
      resultEl.className = 'result show error';
    }
  } catch (e) {
    resultEl.textContent = 'Error: ' + e.message;
    resultEl.className = 'result show error';
  }
}

// ==================== SETTINGS TAB ====================
async function loadReportSettingsTab() {
  const content = document.getElementById('report-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const res = await fetch(API + '/reports/settings');
    const settings = await res.json();

    content.innerHTML = `
      <div class="card" data-testid="report-settings-card">
        <h3 style="margin:0 0 16px;color:#C04365">Report Settings</h3>

        <div class="form-row">
          <div class="form-group" style="flex:0 0 auto">
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer">
              <input type="checkbox" id="rpt-enabled" data-testid="rpt-enabled" ${settings.enabled ? 'checked' : ''}>
              <strong>Enable Automated Reports</strong>
            </label>
          </div>
        </div>

        <div class="form-row">
          <div class="form-group">
            <label>Send on Day of Month</label>
            <input type="number" id="rpt-day" data-testid="rpt-day" value="${settings.schedule_day || 1}" min="1" max="28">
          </div>
          <div class="form-group">
            <label>Send at Hour (0-23 UTC)</label>
            <input type="number" id="rpt-hour" data-testid="rpt-hour" value="${settings.schedule_hour || 8}" min="0" max="23">
          </div>
        </div>

        <div class="form-group" style="margin-bottom:16px">
          <label>Recipients (comma-separated emails)</label>
          <input type="email" id="rpt-recipients" data-testid="rpt-recipients" value="${(settings.recipients || []).join(', ')}" placeholder="director@nishkajewellery.com, coo@nishkajewellery.com" style="text-transform:none!important">
        </div>

        <div class="form-group" style="margin-bottom:16px">
          <label>CC Recipients (comma-separated)</label>
          <input type="email" id="rpt-cc" data-testid="rpt-cc" value="${(settings.cc_recipients || []).join(', ')}" placeholder="hr@nishkajewellery.com" style="text-transform:none!important">
        </div>

        <h4 style="margin:16px 0 8px;color:#333;font-size:14px">Report Content</h4>
        <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
            <input type="checkbox" id="rpt-ai" data-testid="rpt-ai" ${settings.include_ai_summary !== false ? 'checked' : ''}>
            Include AI Executive Summary (GPT-5.2)
          </label>
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
            <input type="checkbox" id="rpt-branch" data-testid="rpt-branch" ${settings.include_branch_comparison !== false ? 'checked' : ''}>
            Include Branch Comparison Table
          </label>
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
            <input type="checkbox" id="rpt-top" data-testid="rpt-top" ${settings.include_top_performers !== false ? 'checked' : ''}>
            Include Top Performers
          </label>
          <label style="display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px">
            <input type="checkbox" id="rpt-incentive" data-testid="rpt-incentive" ${settings.include_incentive_summary !== false ? 'checked' : ''}>
            Include Incentive Summary
          </label>
        </div>

        <div class="form-group" style="margin-bottom:16px;max-width:200px">
          <label>Top Performers Count</label>
          <input type="number" id="rpt-topcount" data-testid="rpt-topcount" value="${settings.top_performers_count || 5}" min="3" max="20">
        </div>

        <button class="btn btn-primary" data-testid="save-rpt-settings" onclick="saveReportSettings()">Save Settings</button>
        <div class="result" id="rpt-settings-result" data-testid="rpt-settings-result"></div>
      </div>
    `;
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}

async function saveReportSettings() {
  const resultEl = document.getElementById('rpt-settings-result');
  const parseEmails = (val) => val.split(',').map(e => e.trim()).filter(e => e);

  const body = {
    enabled: document.getElementById('rpt-enabled').checked,
    schedule_day: parseInt(document.getElementById('rpt-day').value) || 1,
    schedule_hour: parseInt(document.getElementById('rpt-hour').value) || 8,
    recipients: parseEmails(document.getElementById('rpt-recipients').value),
    cc_recipients: parseEmails(document.getElementById('rpt-cc').value),
    include_ai_summary: document.getElementById('rpt-ai').checked,
    include_branch_comparison: document.getElementById('rpt-branch').checked,
    include_top_performers: document.getElementById('rpt-top').checked,
    include_incentive_summary: document.getElementById('rpt-incentive').checked,
    top_performers_count: parseInt(document.getElementById('rpt-topcount').value) || 5,
  };

  try {
    const res = await fetch(API + '/reports/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (res.ok && data.success) {
      resultEl.textContent = 'Settings saved!';
      resultEl.className = 'result show success';
    } else {
      resultEl.textContent = data.detail || 'Save failed';
      resultEl.className = 'result show error';
    }
  } catch (e) {
    resultEl.textContent = 'Error: ' + e.message;
    resultEl.className = 'result show error';
  }
}

// ==================== HISTORY TAB ====================
async function loadReportHistoryTab() {
  const content = document.getElementById('report-tab-content');
  content.innerHTML = '<div style="text-align:center;padding:40px"><span class="loading" style="border-color:#C04365;border-top-color:transparent;width:24px;height:24px"></span></div>';

  try {
    const res = await fetch(API + '/reports/history?limit=20');
    const data = await res.json();
    const reports = data.reports || [];

    let html = `
      <div class="card" data-testid="report-history-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
          <h3 style="margin:0;color:#C04365">Report History</h3>
          <button class="btn btn-outline btn-sm" data-testid="refresh-history" onclick="loadReportHistoryTab()">Refresh</button>
        </div>`;

    if (reports.length === 0) {
      html += '<p style="text-align:center;color:#999;padding:40px">No reports generated yet. Go to "Generate Report" tab to create your first report.</p>';
    } else {
      html += `<table data-testid="history-table">
        <thead><tr>
          <th>Period</th>
          <th>Recipients</th>
          <th>Total Sales</th>
          <th>Achievement</th>
          <th>Email Sent</th>
          <th>AI Summary</th>
          <th>Generated At</th>
        </tr></thead><tbody>`;

      reports.forEach(r => {
        const emailColor = r.email_sent ? '#2E7D32' : '#C62828';
        const overall = r.overall || {};
        html += `<tr>
          <td style="font-weight:600">${r.period || '-'}</td>
          <td style="font-size:12px">${(r.recipients || []).join(', ') || '-'}</td>
          <td style="font-weight:600">AED ${(overall.total_sales || 0).toLocaleString()}</td>
          <td style="font-weight:600;color:${(overall.achievement_pct || 0) >= 100 ? '#2E7D32' : '#C62828'}">${overall.achievement_pct || 0}%</td>
          <td><span style="color:${emailColor};font-weight:600">${r.email_sent ? 'Sent' : 'Failed'}</span>${r.email_error ? '<br><span style="font-size:11px;color:#C62828">'+r.email_error+'</span>' : ''}</td>
          <td>${r.ai_summary ? '<span style="font-size:11px;color:#7c3aed">Included</span>' : '-'}</td>
          <td style="font-size:12px">${r.generated_at ? new Date(r.generated_at).toLocaleString() : '-'}</td>
        </tr>`;
      });
      html += '</tbody></table>';
    }

    html += '</div>';
    content.innerHTML = html;
  } catch (e) {
    content.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>';
  }
}
