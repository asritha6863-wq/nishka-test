// ============ CRM CUSTOMERS ADMIN PAGE ============
// Upload / search / paginate 30K+ customer database.

let _crmCustPage = 1;
let _crmCustSearch = '';
let _crmCustLimit = 50;

async function renderCustomerDirectory(c) {
  c.innerHTML = `
    <div style="padding:20px;max-width:1300px;margin:0 auto;">
      <h2 style="color:#1A1A2E;margin-bottom:8px;">CRM — Customer Directory</h2>
      <p style="color:#64748B;margin-bottom:16px;">Up to 30,000+ customers with instant search. Indexed on mobile, email, name.</p>

      <!-- Stats -->
      <div id="cust-stats" style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:18px;"></div>

      <!-- Actions -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;padding:14px;margin-bottom:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
        <input id="cust-search" placeholder="Search by name / mobile / email" style="flex:1;min-width:240px;padding:9px 12px;border:1px solid #E5E7EB;border-radius:6px;" />
        <button onclick="custSearchNow()" style="padding:9px 16px;background:#8B1A3A;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">Search</button>

        <label style="padding:9px 14px;background:#0EA5E9;color:#fff;border-radius:6px;font-weight:600;cursor:pointer;">
          Upload Excel
          <input type="file" id="cust-file" accept=".xlsx,.xls" style="display:none;" onchange="custUploadExcel(this)" />
        </label>

        <button onclick="custShowAdd()" style="padding:9px 14px;background:#10B981;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">+ Add Customer</button>
        <button onclick="custDownloadTemplate()" style="padding:9px 14px;background:#fff;color:#0EA5E9;border:1px solid #0EA5E9;border-radius:6px;font-weight:600;cursor:pointer;">Template</button>
      </div>

      <div id="cust-upload-status" style="margin-bottom:10px;"></div>

      <!-- Table -->
      <div style="background:#fff;border:1px solid #E5E7EB;border-radius:8px;overflow:hidden;">
        <div id="cust-list">Loading…</div>
      </div>
    </div>

    <!-- Add/edit modal -->
    <div id="cust-modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:99;align-items:center;justify-content:center;">
      <div style="background:#fff;padding:24px;border-radius:10px;width:480px;max-width:90vw;">
        <h3 id="cust-modal-title" style="margin-top:0;">Add Customer</h3>
        <input type="hidden" id="m-id" />
        <label style="display:block;font-weight:600;margin-top:10px;">Name *</label>
        <input id="m-name" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        <label style="display:block;font-weight:600;margin-top:10px;">Mobile</label>
        <input id="m-mobile" placeholder="+971..." style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        <label style="display:block;font-weight:600;margin-top:10px;">Email</label>
        <input id="m-email" type="email" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        <label style="display:block;font-weight:600;margin-top:10px;">City</label>
        <input id="m-city" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        <label style="display:block;font-weight:600;margin-top:10px;">Tags (comma separated)</label>
        <input id="m-tags" placeholder="vip, wedding, gold" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;" />
        <label style="display:block;font-weight:600;margin-top:10px;">Notes</label>
        <textarea id="m-notes" rows="3" style="width:100%;padding:8px;border:1px solid #E5E7EB;border-radius:6px;"></textarea>
        <div style="margin-top:14px;display:flex;gap:8px;">
          <button onclick="custSave()" style="flex:1;padding:10px;background:#8B1A3A;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;">Save</button>
          <button onclick="document.getElementById('cust-modal').style.display='none'" style="flex:1;padding:10px;background:#fff;border:1px solid #E5E7EB;border-radius:6px;cursor:pointer;">Cancel</button>
        </div>
        <div id="cust-modal-status" style="margin-top:10px;"></div>
      </div>
    </div>
  `;
  document.getElementById('cust-search').addEventListener('keydown', (e) => { if (e.key === 'Enter') custSearchNow(); });
  await custLoadStats();
  await custLoadList();
}

async function custLoadStats() {
  try {
    const r = await fetch(API + '/customers/stats');
    const s = await r.json();
    document.getElementById('cust-stats').innerHTML = `
      ${custTile('Total Customers', s.total.toLocaleString(), '#8B1A3A')}
      ${custTile('With Mobile', s.with_mobile.toLocaleString(), '#0EA5E9')}
      ${custTile('With Email', s.with_email.toLocaleString(), '#10B981')}
      ${custTile('Cities', (s.top_cities || []).length, '#F59E0B')}
    `;
  } catch (e) { /* silent */ }
}
function custTile(l, v, c) {
  return `<div style="flex:1;min-width:180px;background:#fff;border:1px solid #E5E7EB;border-left:3px solid ${c};border-radius:8px;padding:12px;">
    <div style="color:#6B7280;font-size:11px;font-weight:700;letter-spacing:0.5px;">${l.toUpperCase()}</div>
    <div style="color:${c};font-size:22px;font-weight:700;margin-top:4px;">${v}</div>
  </div>`;
}

async function custLoadList() {
  const box = document.getElementById('cust-list');
  box.innerHTML = 'Loading…';
  try {
    const qs = `?page=${_crmCustPage}&limit=${_crmCustLimit}${_crmCustSearch ? '&search=' + encodeURIComponent(_crmCustSearch) : ''}`;
    const r = await fetch(API + '/customers' + qs);
    const out = await r.json();
    const items = out.items || [];
    const total = out.total || 0;
    const totalPages = Math.max(1, Math.ceil(total / _crmCustLimit));
    box.innerHTML = `
      <table style="width:100%;border-collapse:collapse;font-size:13px;">
        <thead>
          <tr style="background:#F8F9FB;text-align:left;">
            <th style="padding:10px;">Name</th>
            <th style="padding:10px;">Mobile</th>
            <th style="padding:10px;">Email</th>
            <th style="padding:10px;">City</th>
            <th style="padding:10px;">Tags</th>
            <th style="padding:10px;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${items.map(c => `
            <tr style="border-top:1px solid #F3F4F6;">
              <td style="padding:8px 10px;font-weight:600;">${escapeH(c.name)}</td>
              <td style="padding:8px 10px;">${c.mobile || '-'}</td>
              <td style="padding:8px 10px;">${c.email || '-'}</td>
              <td style="padding:8px 10px;">${c.city || '-'}</td>
              <td style="padding:8px 10px;">${(c.tags || []).map(t => `<span style="background:#FDF2F8;color:#8B1A3A;padding:2px 6px;border-radius:4px;font-size:11px;margin-right:3px;">${escapeH(t)}</span>`).join('')}</td>
              <td style="padding:8px 10px;">
                <button onclick="custEdit('${c.id}')" style="padding:3px 8px;font-size:11px;border:1px solid #E5E7EB;background:#fff;border-radius:4px;cursor:pointer;margin-right:3px;">Edit</button>
                <button onclick="custDelete('${c.id}')" style="padding:3px 8px;font-size:11px;border:1px solid #DC2626;color:#DC2626;background:#fff;border-radius:4px;cursor:pointer;">Del</button>
              </td>
            </tr>
          `).join('') || '<tr><td colspan="6" style="padding:30px;text-align:center;color:#94A3B8;">No customers yet. Upload an Excel or click +Add Customer.</td></tr>'}
        </tbody>
      </table>
      ${total > _crmCustLimit ? `
        <div style="padding:12px;background:#F8F9FB;display:flex;justify-content:space-between;align-items:center;">
          <span>Page ${_crmCustPage} of ${totalPages}  —  ${total.toLocaleString()} customers</span>
          <div>
            <button onclick="custGoPage(_crmCustPage-1)" ${_crmCustPage<=1?'disabled':''} style="padding:6px 10px;margin-right:6px;border:1px solid #E5E7EB;background:#fff;border-radius:4px;cursor:pointer;">← Prev</button>
            <button onclick="custGoPage(_crmCustPage+1)" ${_crmCustPage>=totalPages?'disabled':''} style="padding:6px 10px;border:1px solid #E5E7EB;background:#fff;border-radius:4px;cursor:pointer;">Next →</button>
          </div>
        </div>` : ''}
    `;
  } catch (e) {
    box.innerHTML = `<div style="padding:20px;color:#DC2626;">Failed to load: ${e.message || e}</div>`;
  }
}
function escapeH(s) { return String(s||'').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch])); }
function custGoPage(p) { _crmCustPage = Math.max(1, p); custLoadList(); }
function custSearchNow() { _crmCustPage = 1; _crmCustSearch = document.getElementById('cust-search').value.trim(); custLoadList(); }

async function custUploadExcel(input) {
  if (!input.files || !input.files[0]) return;
  const f = input.files[0];
  const fd = new FormData(); fd.append('file', f);
  const status = document.getElementById('cust-upload-status');
  status.innerHTML = `<div style="background:#FEF3C7;border:1px solid #F59E0B;padding:10px;border-radius:6px;color:#92400E;">Uploading ${f.name}… (this may take 30-60 seconds for 30K rows)</div>`;
  try {
    const r = await fetch(API + '/customers/bulk-upload', { method: 'POST', body: fd });
    const out = await r.json();
    if (!r.ok) throw new Error(out.detail || 'Upload failed');
    status.innerHTML = `<div style="background:#D1FAE5;border:1px solid #10B981;padding:10px;border-radius:6px;color:#065F46;">✅ Imported ${out.inserted} new + updated ${out.updated} existing. Skipped ${out.skipped}. Errors: ${out.error_count}.</div>`;
    await custLoadStats(); await custLoadList();
  } catch (e) {
    status.innerHTML = `<div style="background:#FEE2E2;border:1px solid #DC2626;padding:10px;border-radius:6px;color:#991B1B;">❌ ${e.message || e}</div>`;
  } finally { input.value = ''; }
}

function custDownloadTemplate() {
  const csv = 'name,mobile,email,address,city,tags,notes\nJohn Doe,+971501234567,john@example.com,Downtown,Dubai,"vip,wedding",First-time customer\n';
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a'); a.href = url; a.download = 'customer_template.csv'; a.click();
  URL.revokeObjectURL(url);
}

function custShowAdd() {
  document.getElementById('cust-modal-title').textContent = 'Add Customer';
  ['m-id','m-name','m-mobile','m-email','m-city','m-tags','m-notes'].forEach(id => document.getElementById(id).value = '');
  document.getElementById('cust-modal').style.display = 'flex';
  document.getElementById('cust-modal-status').innerHTML = '';
}

async function custEdit(id) {
  try {
    const r = await fetch(API + '/customers/' + id);
    const c = await r.json();
    document.getElementById('cust-modal-title').textContent = 'Edit Customer';
    document.getElementById('m-id').value = c.id;
    document.getElementById('m-name').value = c.name || '';
    document.getElementById('m-mobile').value = c.mobile || '';
    document.getElementById('m-email').value = c.email || '';
    document.getElementById('m-city').value = c.city || '';
    document.getElementById('m-tags').value = (c.tags || []).join(', ');
    document.getElementById('m-notes').value = c.notes || '';
    document.getElementById('cust-modal').style.display = 'flex';
  } catch (e) { alert('Load failed: ' + e); }
}

async function custSave() {
  const id = document.getElementById('m-id').value;
  const body = {
    name: document.getElementById('m-name').value.trim(),
    mobile: document.getElementById('m-mobile').value.trim() || null,
    email: document.getElementById('m-email').value.trim() || null,
    city: document.getElementById('m-city').value.trim() || null,
    tags: document.getElementById('m-tags').value.split(',').map(s => s.trim()).filter(Boolean),
    notes: document.getElementById('m-notes').value.trim() || null,
  };
  if (!body.name) { document.getElementById('cust-modal-status').innerHTML = '<span style="color:#DC2626;">Name is required</span>'; return; }
  try {
    const url = id ? (API + '/customers/' + id) : (API + '/customers');
    const r = await fetch(url, { method: id ? 'PUT' : 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const out = await r.json();
    if (!r.ok) throw new Error(out.detail || 'Save failed');
    document.getElementById('cust-modal').style.display = 'none';
    await custLoadStats(); await custLoadList();
  } catch (e) { document.getElementById('cust-modal-status').innerHTML = `<span style="color:#DC2626;">${e.message||e}</span>`; }
}

async function custDelete(id) {
  if (!confirm('Delete this customer?')) return;
  try {
    const r = await fetch(API + '/customers/' + id, { method: 'DELETE' });
    if (!r.ok) { const o = await r.json(); throw new Error(o.detail||'Failed'); }
    await custLoadStats(); await custLoadList();
  } catch (e) { alert('Delete failed: ' + (e.message||e)); }
}
