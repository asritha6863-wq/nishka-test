// ==================== SOP MANAGEMENT ====================
async function renderSOPManagement(c) {
  c.innerHTML = '<div class="card"><h3>Loading SOPs...</h3></div>';
  try {
    const res = await fetch(API+'/sops');
    const sops = await res.json();
    const statusColors = {draft:'#6B7280',published:'#4CAF50',pending_approval:'#FF9800',approved:'#2196F3',rejected:'#EF4444'};
    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
    html += '<h3 style="margin:0">Standard Operating Procedures ('+sops.length+')</h3>';
    html += '<div style="display:flex;gap:8px"><button class="btn" data-testid="ai-sop-btn" style="background:linear-gradient(135deg,#4361ee,#7c3aed);color:#fff;padding:8px 16px;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600" onclick="showAISOPGenerator()"><i class="fa fa-magic" style="margin-right:4px"></i>AI Generate SOP</button>';
    html += '<button class="btn btn-primary" onclick="showCreateSOPModal()">+ Create Manual SOP</button></div></div>';
    
    // Search bar
    html += '<div style="margin-bottom:14px"><input type="text" id="sop-search-filter" data-testid="sop-search-input" placeholder="Search SOPs by code, title, department..." oninput="sopFilterTable()" style="width:100%;max-width:400px;padding:8px 12px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px"></div>';

    if(sops.length === 0) {
      html += '<p style="text-align:center;padding:30px;color:#999">No SOPs created yet. Click "Create New SOP" to get started.</p>';
    } else {
      html += '<table id="sop-table"><tr><th>SOP Code</th><th>Title</th><th>Department</th><th>Version</th><th>Status</th><th>Steps</th><th>Daily?</th><th>Actions</th></tr>';
      sops.forEach(s => {
        const st = (s.status||'draft').replace(/_/g,' ').toUpperCase();
        const stColor = statusColors[s.status]||'#999';
        html += '<tr data-search="'+((s.sop_code||'')+' '+(s.title||'')+' '+(s.department||'')+' '+(s.status||'')).toLowerCase()+'">';
        html += '<td><strong>'+s.sop_code+'</strong></td>';
        html += '<td>'+s.title+'</td>';
        html += '<td>'+(s.department||'-')+'</td>';
        html += '<td style="text-align:center">'+(s.version||1)+'</td>';
        html += '<td><span style="background:'+stColor+';color:#fff;padding:2px 8px;border-radius:4px;font-size:11px">'+st+'</span></td>';
        html += '<td style="text-align:center">'+(s.steps?s.steps.length:0)+'</td>';
        html += '<td style="text-align:center">'+(s.requires_daily_checklist?'<span style="color:#4CAF50;font-weight:bold">Yes</span>':'<span style="color:#999">No</span>')+'</td>';
        html += '<td><button class="btn btn-info" style="padding:4px 10px;font-size:11px" onclick="viewSOP(\''+s.sop_code+'\')">View</button> ';
        if(s.requires_daily_checklist) html += '<button class="btn" style="padding:4px 10px;font-size:11px;background:#6366F1;color:#fff" onclick="showTimeWindowModal(\''+s.sop_code+'\')">Time Windows</button> ';
        if(s.status==='draft') html += '<button class="btn btn-success" style="padding:4px 10px;font-size:11px" onclick="submitSOPApproval(\''+s.sop_code+'\')">Submit</button> ';
        html += '<button class="btn" style="padding:4px 10px;font-size:11px;background:#EF4444;color:#fff" onclick="deleteSOP(\''+s.sop_code+'\')">Delete</button>';
        html += '</td></tr>';
      });
      html += '</table>';
    }
    html += '</div>';

    // Assignment Matrix
    try {
      const matRes = await fetch(API+'/sops/assignment-matrix');
      const matrix = await matRes.json();
      if(matrix.length > 0) {
        html += '<div class="card"><h3>SOP Assignment Matrix</h3>';
        html += '<table><tr><th>SOP</th><th>Assigned Designations</th><th>Assigned Branches</th></tr>';
        matrix.forEach(m => {
          html += '<tr><td><strong>'+m.sop_code+'</strong><br><span style="font-size:11px;color:#999">'+m.title+'</span></td>';
          html += '<td>'+(m.designations_applicable||[]).join(', ')||'-'+'</td>';
          html += '<td>'+(m.branches_applicable||[]).join(', ')||'All Branches'+'</td></tr>';
        });
        html += '</table></div>';
      }
    } catch(e) {}

    c.innerHTML = html;
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

async function viewSOP(code) {
  try {
    const res = await fetch(API+'/sops/'+code);
    const sop = await res.json();
    let details = '<strong>'+sop.title+'</strong> ('+sop.sop_code+')\n\n';
    details += 'Department: '+(sop.department||'-')+'\n';
    details += 'Version: '+(sop.version||1)+'\n';
    details += 'Status: '+(sop.status||'draft')+'\n\n';
    if(sop.steps && sop.steps.length) {
      details += 'Steps:\n';
      sop.steps.forEach((s,i) => { details += (i+1)+'. '+s.title+'\n   '+s.description+'\n'; });
    }
    if(sop.description) details += '\nDescription: '+sop.description;
    alert(details);
  } catch(e) { alert('Error loading SOP: '+e.message); }
}

async function deleteSOP(code) {
  if(!confirm('Delete SOP '+code+'? This cannot be undone.')) return;
  try {
    const res = await fetch(API+'/sops/'+code,{method:'DELETE'});
    if(res.ok) { alert('SOP deleted'); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Delete failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function submitSOPApproval(code) {
  if(!confirm('Submit SOP '+code+' for approval?')) return;
  try {
    const res = await fetch(API+'/sops/submit-for-approval',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sop_code:code,submitted_by:currentUser.employee_id||'superadmin'})});
    if(res.ok) { alert('SOP submitted for approval!'); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Submit failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

window._sopSteps = [];

function showCreateSOPModal() {
  window._sopSteps = [];
  const categories = ['store_operations','sales','inventory','security','finance','hr','customer_service','maintenance'];
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
  html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px"><h3 style="margin:0">Create New SOP</h3><button onclick="closeSOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
  
  html += '<h4 style="color:#C04365;margin:12px 0 8px">SOP Details</h4>';
  html += '<div class="form-row"><div class="form-group"><label>SOP Code *</label><input id="sop-code" placeholder="e.g. SOP-IT-001"></div><div class="form-group" style="flex:2"><label>Title *</label><input id="sop-title" placeholder="e.g. Daily Store Opening Procedure"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Category *</label><select id="sop-category">'+categories.map(c=>'<option value="'+c+'">'+c.replace(/_/g,' ').replace(/\b\w/g,l=>l.toUpperCase())+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Department *</label><input id="sop-dept" placeholder="e.g. Operations"></div>';
  html += '<div class="form-group"><label>Version</label><input id="sop-version" value="1.0"></div></div>';
  html += '<div class="form-group"><label>Description *</label><textarea id="sop-desc" rows="3" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px" placeholder="Describe the purpose and scope of this SOP"></textarea></div>';
  
  html += '<div class="form-row"><div class="form-group"><label>Country Scope</label><select id="sop-country"><option value="Global">Global</option><option value="UAE">UAE</option><option value="India">India</option></select></div>';
  html += '<div class="form-group"><label>Daily Checklist?</label><select id="sop-checklist"><option value="false">No</option><option value="true">Yes - Require daily completion</option></select></div></div>';
  
  html += '<div class="form-group"><label>Applicable Designations (comma-separated)</label><input id="sop-designations" placeholder="e.g. Store Manager, Sales Executive, Cashier"></div>';
  
  // Steps
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Steps <button class="btn btn-primary" style="padding:4px 12px;font-size:12px;margin-left:8px" onclick="addSOPStep()">+ Add Step</button></h4>';
  html += '<div id="sop-steps-list"><p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No steps added yet.</p></div>';
  
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
  html += '<button class="btn btn-outline" onclick="closeSOPModal()">Cancel</button>';
  html += '<button class="btn btn-outline" onclick="submitSOP(\'draft\')">Save as Draft</button>';
  html += '<button class="btn btn-primary" onclick="submitSOP(\'active\')">Create & Activate</button></div>';
  html += '</div></div>';
  
  // Check if there's a modal area, create one if not
  let area = document.getElementById('sop-modal-area');
  if(!area) { area = document.createElement('div'); area.id='sop-modal-area'; document.body.appendChild(area); }
  area.innerHTML = html;
}

function addSOPStep() {
  const idx = window._sopSteps.length;
  window._sopSteps.push({step_no:idx+1,step_title:'',step_description:''});
  renderSOPSteps();
}

function removeSOPStep(idx) {
  window._sopSteps.splice(idx, 1);
  window._sopSteps.forEach((s,i) => s.step_no = i+1);
  renderSOPSteps();
}

function renderSOPSteps() {
  const list = document.getElementById('sop-steps-list');
  if(window._sopSteps.length === 0) { list.innerHTML = '<p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No steps added yet.</p>'; return; }
  let html = '';
  window._sopSteps.forEach((s, idx) => {
    html += '<div style="background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px;padding:12px;margin-bottom:8px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><strong style="color:#C04365">Step '+(idx+1)+'</strong><button onclick="removeSOPStep('+idx+')" style="background:#EF4444;color:#fff;border:none;border-radius:4px;padding:2px 8px;cursor:pointer;font-size:11px">Remove</button></div>';
    html += '<div class="form-group" style="margin-bottom:6px"><input id="ss-title-'+idx+'" value="'+s.step_title.replace(/"/g,'&quot;')+'" placeholder="Step title *" style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px" onchange="window._sopSteps['+idx+'].step_title=this.value"></div>';
    html += '<div class="form-group" style="margin-bottom:0"><textarea id="ss-desc-'+idx+'" rows="2" placeholder="Step description..." style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px" onchange="window._sopSteps['+idx+'].step_description=this.value">'+s.step_description+'</textarea></div>';
    html += '</div>';
  });
  list.innerHTML = html;
}

async function submitSOP(status) {
  const code = document.getElementById('sop-code').value;
  const title = document.getElementById('sop-title').value;
  const desc = document.getElementById('sop-desc').value;
  if(!code||!title||!desc) { alert('SOP Code, Title, and Description are required'); return; }
  
  // Sync step values
  window._sopSteps.forEach((s, idx) => {
    const tEl = document.getElementById('ss-title-'+idx);
    const dEl = document.getElementById('ss-desc-'+idx);
    if(tEl) s.step_title = tEl.value;
    if(dEl) s.step_description = dEl.value;
  });
  
  const designations = document.getElementById('sop-designations').value.split(',').map(s=>s.trim()).filter(Boolean);
  
  const body = {
    sop_code: code,
    title: title,
    description: desc,
    category: document.getElementById('sop-category').value,
    department: document.getElementById('sop-dept').value,
    version: document.getElementById('sop-version').value || '1.0',
    country_scope: document.getElementById('sop-country').value,
    requires_daily_checklist: document.getElementById('sop-checklist').value === 'true',
    designations_applicable: designations,
    steps: window._sopSteps,
    status: status,
    created_by: currentUser.employee_id || 'superadmin',
  };
  
  try {
    const res = await fetch(API+'/sops',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.ok) { alert('SOP '+(status==='active'?'created & activated':'saved as draft')+'!'); closeSOPModal(); navigate('sop-management'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function closeSOPModal() { const a=document.getElementById('sop-modal-area'); if(a) a.innerHTML=''; window._sopSteps=[]; }

// ==================== AI SOP GENERATOR ====================

function showAISOPGenerator() {
  const categories = ['store_operations','sales','inventory','security','finance','hr','customer_service','quality','maintenance'];
  let html = '<div id="ai-sop-modal" style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px;display:flex;align-items:flex-start;justify-content:center">';
  html += '<div style="max-width:700px;width:100%;margin:30px auto;background:#fff;border-radius:12px;padding:28px;box-shadow:0 20px 60px rgba(0,0,0,0.3)">';

  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">';
  html += '<div><h3 style="margin:0;color:#1a1a2e;font-size:18px">AI SOP Generator</h3>';
  html += '<p style="margin:4px 0 0;font-size:12px;color:#888">Powered by GPT-5.2 &bull; Describe what you need and AI will create a professional SOP</p></div>';
  html += '<button onclick="closeAISOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer;color:#888">&times;</button>';
  html += '</div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Topic / Description *</label>';
  html += '<textarea id="ai-sop-topic" rows="4" data-testid="ai-sop-topic" style="width:100%;padding:10px;border:1px solid #ccc;border-radius:8px;font-size:13px;resize:vertical" placeholder="Describe the SOP you want to create...\n\nExample: Store closing procedure for jewellery showroom including safe locking, inventory verification, and handover checklist"></textarea></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="ai-sop-cat" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px">';
  categories.forEach(c => { html += '<option value="'+c+'">'+c.replace(/_/g,' ').replace(/\b\w/g,l=>l.toUpperCase())+'</option>'; });
  html += '</select></div>';

  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Department</label>';
  html += '<input id="ai-sop-dept" value="Retail Operations" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px"></div>';

  html += '<div style="flex:0.7"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Detail Level</label>';
  html += '<select id="ai-sop-detail" style="width:100%;padding:8px;border:1px solid #ccc;border-radius:6px;font-size:13px">';
  html += '<option value="brief">Brief (3-5 steps)</option>';
  html += '<option value="standard" selected>Standard (5-10 steps)</option>';
  html += '<option value="detailed">Detailed (8-15 steps)</option>';
  html += '</select></div></div>';

  html += '<div style="text-align:right;margin-top:16px">';
  html += '<button onclick="closeAISOPModal()" style="padding:10px 20px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:13px;margin-right:8px">Cancel</button>';
  html += '<button onclick="generateAISOP()" data-testid="ai-sop-generate-btn" style="padding:10px 24px;background:linear-gradient(135deg,#4361ee,#7c3aed);color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600"><i class="fa fa-magic" style="margin-right:6px"></i>Generate SOP</button>';
  html += '</div>';

  // Result area
  html += '<div id="ai-sop-result" style="margin-top:16px"></div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

function closeAISOPModal() { const m=document.getElementById('ai-sop-modal'); if(m) m.remove(); }

async function generateAISOP() {
  const topic = document.getElementById('ai-sop-topic').value.trim();
  if (!topic || topic.length < 5) { alert('Please describe the SOP topic (at least 5 characters)'); return; }

  const resultDiv = document.getElementById('ai-sop-result');
  resultDiv.innerHTML = '<div style="text-align:center;padding:24px;background:#f8f9fa;border-radius:8px;margin-top:16px"><i class="fa fa-spinner fa-spin" style="font-size:24px;color:#4361ee;margin-bottom:8px"></i><p style="color:#555;font-size:13px;margin:8px 0 0">Generating SOP with AI... This may take 15-30 seconds.</p></div>';

  try {
    const body = {
      topic: topic,
      category: document.getElementById('ai-sop-cat').value,
      department: document.getElementById('ai-sop-dept').value,
      detail_level: document.getElementById('ai-sop-detail').value,
      created_by: currentUser?.employee_id || 'superadmin'
    };

    const res = await fetch(API + '/sops/ai-generate-from-text', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });

    const data = await res.json();

    if (!res.ok || !data.success) {
      resultDiv.innerHTML = '<div style="padding:14px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px;color:#b91c1c;font-size:13px"><i class="fa fa-exclamation-circle" style="margin-right:6px"></i>' + (data.detail || data.message || 'Generation failed') + '</div>';
      return;
    }

    const sop = data.sop_draft;
    window._aiSopDraft = sop;

    let html = '<div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:10px;padding:18px;margin-top:16px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">';
    html += '<span style="font-size:14px;font-weight:700;color:#166534"><i class="fa fa-check-circle" style="margin-right:6px"></i>SOP Generated Successfully</span>';
    html += '<span style="font-size:11px;color:#888">Code: ' + sop.sop_code + '</span>';
    html += '</div>';

    html += '<div style="background:#fff;border-radius:8px;padding:14px;margin-bottom:12px">';
    html += '<h4 style="margin:0 0 6px;color:#1a1a2e;font-size:15px">' + sop.title + '</h4>';
    html += '<p style="margin:0 0 10px;color:#666;font-size:12px">' + sop.description + '</p>';

    if (sop.steps && sop.steps.length > 0) {
      html += '<div style="margin-top:10px">';
      sop.steps.forEach((s, i) => {
        html += '<div style="display:flex;gap:10px;margin-bottom:8px;padding:8px;background:' + (i%2===0?'#f8f9fa':'#fff') + ';border-radius:6px">';
        html += '<div style="min-width:28px;height:28px;background:#4361ee;color:#fff;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700">' + s.step_no + '</div>';
        html += '<div><div style="font-weight:600;font-size:13px;color:#1a1a2e">' + s.step_title + '</div>';
        html += '<div style="font-size:12px;color:#555;margin-top:2px">' + (s.step_description || '').substring(0, 150) + (s.step_description && s.step_description.length > 150 ? '...' : '') + '</div></div>';
        html += '</div>';
      });
      html += '</div>';
    }

    // AI Metadata
    const meta = sop.ai_metadata || {};
    if (meta.estimated_time || (meta.key_points && meta.key_points.length)) {
      html += '<div style="margin-top:10px;padding-top:10px;border-top:1px solid #e0e0e0;font-size:11px;color:#666">';
      if (meta.estimated_time) html += '<span style="margin-right:12px"><strong>Est. Time:</strong> ' + meta.estimated_time + '</span>';
      html += '<strong>Roles:</strong> ' + (sop.roles_applicable || []).join(', ');
      html += '</div>';
    }
    html += '</div>';

    // Actions
    html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">';
    html += '<button onclick="generateAISOP()" style="padding:8px 16px;background:#f0f0f0;border:1px solid #ddd;border-radius:6px;cursor:pointer;font-size:12px"><i class="fa fa-refresh" style="margin-right:4px"></i>Regenerate</button>';
    html += '<button onclick="saveAISOP(\'draft\')" data-testid="ai-sop-save-draft-btn" style="padding:8px 16px;background:#6B7280;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save as Draft</button>';
    html += '<button onclick="saveAISOP(\'published\')" data-testid="ai-sop-publish-btn" style="padding:8px 16px;background:#2d6a4f;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600">Save & Publish</button>';
    html += '</div></div>';

    resultDiv.innerHTML = html;

  } catch(e) {
    resultDiv.innerHTML = '<div style="padding:14px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px;color:#b91c1c;font-size:13px"><i class="fa fa-exclamation-circle" style="margin-right:6px"></i>Error: ' + e.message + '</div>';
  }
}

async function saveAISOP(status) {
  if (!window._aiSopDraft) { alert('No SOP to save'); return; }

  const sop = { ...window._aiSopDraft, status: status };
  try {
    const res = await fetch(API + '/sops/ai-save', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(sop)
    });
    if (!res.ok) {
      const d = await res.json();
      alert('Error: ' + (d.detail || 'Save failed'));
      return;
    }
    alert('SOP saved as ' + status + '!');
    closeAISOPModal();
    navigate('sop-management');
  } catch(e) { alert('Error: ' + e.message); }
}

// ==================== TIME WINDOWS CONFIGURATION ====================
async function showTimeWindowModal(sopCode) {
  let area = document.getElementById('sop-modal-area');
  if(!area) { area = document.createElement('div'); area.id='sop-modal-area'; document.body.appendChild(area); }
  area.innerHTML = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center;padding:20px"><div style="background:#fff;border-radius:12px;padding:24px;max-width:800px;width:100%;max-height:80vh;overflow-y:auto"><p style="text-align:center;color:#999">Loading SOP steps...</p></div></div>';

  try {
    const [sopRes, twRes] = await Promise.all([
      fetch(API+'/sops/'+sopCode),
      fetch(API+'/sops/'+sopCode+'/time-windows')
    ]);
    const sop = await sopRes.json();
    const twData = await twRes.json();
    const windows = twData.time_windows || [];
    const twMap = {};
    windows.forEach(w => { twMap[w.step_no] = w; });

    let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
    html += '<div style="max-width:800px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0;color:#C04365">Time Windows - '+sop.title+'</h3><button onclick="closeSOPModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Configure when each step must be completed (UAE Time, 24h format). Tasks completed outside the window will be flagged.</p>';

    if(!sop.steps || sop.steps.length === 0) {
      html += '<p style="color:#999;text-align:center;padding:20px">No steps defined for this SOP.</p>';
    } else {
      html += '<table style="width:100%"><tr><th>Step</th><th>Title</th><th>Start Time</th><th>End Time</th><th>Strict?</th></tr>';
      sop.steps.forEach((step, idx) => {
        const tw = twMap[step.step_no] || {};
        html += '<tr>';
        html += '<td style="text-align:center;font-weight:bold;color:#C04365">'+step.step_no+'</td>';
        html += '<td>'+step.step_title+'<br><span style="font-size:11px;color:#999">'+step.step_description.substring(0,60)+'...</span></td>';
        html += '<td><input type="time" id="tw-start-'+step.step_no+'" value="'+(tw.start_time||'')+'" style="padding:6px;border:1px solid #F0D4DB;border-radius:6px;width:100%"></td>';
        html += '<td><input type="time" id="tw-end-'+step.step_no+'" value="'+(tw.end_time||'')+'" style="padding:6px;border:1px solid #F0D4DB;border-radius:6px;width:100%"></td>';
        html += '<td style="text-align:center"><input type="checkbox" id="tw-strict-'+step.step_no+'" '+(tw.is_strict !== false ? 'checked' : '')+'></td>';
        html += '</tr>';
      });
      html += '</table>';
    }

    html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
    html += '<button class="btn btn-outline" onclick="closeSOPModal()">Cancel</button>';
    html += '<button class="btn btn-primary" onclick="saveTimeWindows(\''+sopCode+'\','+(sop.steps?sop.steps.length:0)+')">Save Time Windows</button>';
    html += '</div></div></div>';

    area.innerHTML = html;
  } catch(e) {
    area.innerHTML = '';
    alert('Error loading SOP: '+e.message);
  }
}

async function saveTimeWindows(sopCode, stepCount) {
  const timeWindows = [];
  for(let i = 1; i <= stepCount; i++) {
    const startEl = document.getElementById('tw-start-'+i);
    const endEl = document.getElementById('tw-end-'+i);
    const strictEl = document.getElementById('tw-strict-'+i);
    if(startEl && endEl) {
      timeWindows.push({
        step_no: i,
        start_time: startEl.value || '',
        end_time: endEl.value || '',
        is_strict: strictEl ? strictEl.checked : true
      });
    }
  }

  try {
    const res = await fetch(API+'/sops/time-windows/bulk', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({sop_code: sopCode, time_windows: timeWindows})
    });
    if(res.ok) {
      const data = await res.json();
      alert('Time windows saved! ('+data.count+' steps updated)');
      closeSOPModal();
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail||'Save failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}


// SOP table search filter
function sopFilterTable() {
  const q = (document.getElementById('sop-search-filter').value || '').toLowerCase().trim();
  const rows = document.querySelectorAll('#sop-table tr[data-search]');
  rows.forEach(row => {
    const text = row.getAttribute('data-search');
    row.style.display = (!q || text.includes(q)) ? '' : 'none';
  });
}