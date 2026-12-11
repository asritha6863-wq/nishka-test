// pt.451 — the legacy renderBranches / showAddBranch / editBranch duplicate UI was removed: branches have ONE screen (branches-admin.js), reached from Master Settings → Branches and the Branch Management module.

async function renderDepartments(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading...</p>';
  try {
    const [deptRes, usersRes] = await Promise.all([fetch(API+'/departments?include_inactive=true'), fetch(API+'/users')]);
    const data = await deptRes.json();
    const allUsers = await usersRes.json();
    window._deptUsers = allUsers;
    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0">Departments ('+data.length+')</h3>';
    html += '<button class="btn btn-primary" onclick="showAddDept()">+ Add Department</button></div>';
    html += '<table><tr><th>#</th><th>ID</th><th>Name</th><th>HOD</th><th>Employees</th><th>Status</th><th>Actions</th></tr>';
    data.forEach((d,i) => {
      const hodDisplay = d.hod_name ? '<span style="color:#10B981;font-weight:600">'+d.hod_id+' - '+d.hod_name+'</span>' : '<span style="color:#F59E0B">Not Assigned</span>';
      html += '<tr><td>'+(i+1)+'</td><td style="font-size:11px">'+(d.department_id||'-')+'</td><td><strong>'+d.name+'</strong></td>';
      html += '<td>'+hodDisplay+'</td>';
      html += '<td style="text-align:center">'+(d.employee_count||0)+'</td>';
      html += '<td>'+(d.is_active?'<span style="color:#10B981;font-weight:600">Active</span>':'<span style="color:#999">Inactive</span>')+'</td>';
      html += '<td><button class="btn btn-primary" style="padding:4px 8px;font-size:11px" onclick="editDeptFull(\''+d.department_id+'\',\''+d.name.replace(/'/g,"\\'")+'\',\''+(d.hod_id||'')+'\')">Edit</button> ';
      if(d.is_active) html += '<button class="btn" style="padding:4px 8px;font-size:11px;background:#EF4444;color:#fff" onclick="deactivateDept(\''+d.department_id+'\')">Deactivate</button>';
      html += '</td></tr>';
    });
    html += '</table></div><div id="dept-modal-area"></div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card"><p style="color:red">Error loading</p></div>'; }
}

function showAddDept() {
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:400px"><h3>Add Department</h3>';
  html += '<div class="form-group"><label>Department ID *</label><input id="dept-id" placeholder="e.g. DEPT-MKTG"></div>';
  html += '<div class="form-group"><label>Department Name *</label><input id="dept-name" placeholder="e.g. Marketing"></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px"><button class="btn btn-outline" onclick="document.getElementById(\'dept-modal-area\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitDept()">Create</button></div></div></div>';
  document.getElementById('dept-modal-area').innerHTML = html;
}

async function submitDept() {
  const id = document.getElementById('dept-id').value;
  const name = document.getElementById('dept-name').value;
  if(!id||!name) { alert('Both fields required'); return; }
  try {
    const res = await fetch(API+'/departments?created_by='+currentUser.employee_id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({department_id:id,name:name})});
    if(res.ok) { alert('Department created!'); navigate('departments'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function editDeptFull(id, name, hodId) {
  const users = window._deptUsers || [];
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;display:flex;align-items:center;justify-content:center">';
  html += '<div style="background:#fff;border-radius:12px;padding:24px;width:480px;max-height:80vh;overflow-y:auto">';
  html += '<h3 style="margin:0 0 16px;color:#C04365">Edit Department</h3>';
  html += '<div class="form-group"><label>Department Name</label><input id="edit-dept-name" value="'+name+'"></div>';
  html += '<div class="form-group"><label>HOD (Head of Department)</label>';
  html += '<select id="edit-dept-hod" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  html += '<option value="">-- Not Assigned --</option>';
  // Show managers, directors, HODs first, then all users in that department
  const relevant = users.filter(u => ['chairman','coo','director','manager','hod'].includes(u.role));
  relevant.sort((a,b) => {
    const order = {chairman:1, coo:2, director:3, manager:4, hod:5};
    return (order[a.role]||99) - (order[b.role]||99);
  });
  const seen = new Set();
  relevant.forEach(u => {
    if(seen.has(u.employee_id)) return;
    seen.add(u.employee_id);
    const sel = u.employee_id === hodId ? ' selected' : '';
    html += '<option value="'+u.employee_id+'"'+sel+'>'+u.employee_id+' - '+u.name+' ('+u.role+')</option>';
  });
  html += '</select></div>';
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px">';
  html += '<button class="btn btn-outline" onclick="document.getElementById(\'dept-modal-area\').innerHTML=\'\'">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitEditDept(\''+id+'\')">Save</button>';
  html += '</div></div></div>';
  document.getElementById('dept-modal-area').innerHTML = html;
}

async function submitEditDept(id) {
  const name = document.getElementById('edit-dept-name').value.trim();
  const hodId = document.getElementById('edit-dept-hod').value;
  if(!name) { alert('Department name required'); return; }
  try {
    const body = {name: name, hod_id: hodId};
    const res = await fetch(API+'/departments/'+id+'?updated_by='+currentUser.employee_id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.ok) { alert('Department updated!'); navigate('departments'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function editDept(id, name) { editDeptFull(id, name, ''); }

async function deactivateDept(id) {
  if(!confirm('Deactivate department '+id+'?')) return;
  try {
    const res = await fetch(API+'/departments/'+id+'/deactivate?updated_by='+currentUser.employee_id,{method:'POST'});
    if(res.ok) { alert('Department deactivated'); navigate('departments'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function categoriesPage() {
  const cats = ['Gold','Diamond','Precia','Uncut','Platinum','Silver','Scheme','Leads','Google Reviews'];
  let html = '<div class="card"><h3>Product Categories</h3><table><tr><th>#</th><th>Category</th><th>Code</th><th>Active</th></tr>';
  cats.forEach((c,i) => html += '<tr><td>'+(i+1)+'</td><td>'+c+'</td><td>'+c.toLowerCase().replace(/ /g,'_')+'</td><td><span style="color:#4CAF50">Active</span></td></tr>');
  return html + '</table></div>';
}


async function renderForms(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading forms...</p>';
  try {
    const res = await fetch(API+'/forms');
    const forms = await res.json();
    const statusColor = s => ({published:'#4CAF50',approved:'#8BC34A',draft:'#FF9800',pending_approval:'#2196F3',rejected:'#F44336',recalled:'#9C27B0'}[s]||'#999');
    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3 style="margin:0">Performance Forms ('+forms.length+')</h3>';
    html += '<button class="btn btn-primary" onclick="showCreateFormModal()">+ Create New Form</button></div>';
    html += '<div style="overflow-x:auto"><table><tr><th>#</th><th>Title</th><th>Type</th><th>Quant %</th><th>Qual %</th><th>Questions</th><th>Status</th><th>Created By</th><th>Actions</th></tr>';
    forms.forEach((f,i) => {
      const st = (f.status||'').replace(/_/g,' ').toUpperCase();
      html += '<tr><td>'+(i+1)+'</td><td><strong>'+f.title+'</strong><br><span style="font-size:11px;color:#999">'+f.form_id.substring(0,8)+'...</span></td><td style="text-transform:capitalize">'+f.form_type+'</td><td>'+(f.quantitative_weightage||70)+'%</td><td>'+(f.qualitative_weightage||30)+'%</td><td style="text-align:center">'+(f.questions?.length||0)+'</td><td><span style="background:'+statusColor(f.status)+';color:#fff;padding:2px 8px;border-radius:4px;font-size:11px">'+st+'</span></td><td style="font-size:12px">'+(f.created_by||'-')+'</td><td style="white-space:nowrap">';
      if(f.status==='draft') html += '<button class="btn btn-success" style="padding:4px 8px;font-size:11px" onclick="publishFormDirect(\''+f.form_id+'\')">Publish</button> ';
      if(f.status==='published'||f.status==='approved') {
        html += '<button class="btn btn-success" style="padding:4px 8px;font-size:11px" onclick="window.open(API+\'/reports/download-submissions/'+f.form_id+'\',\'_blank\')">Download</button> ';
        html += '<button class="btn btn-info" style="padding:4px 8px;font-size:11px" onclick="showFormSubmissions(\''+f.form_id+'\')">Status</button> ';
      }
      html += '<button class="btn" style="padding:4px 8px;font-size:11px;background:#EF4444;color:#fff" onclick="deleteFormPortal(\''+f.form_id+'\',\''+f.title.replace(/'/g,'')+'\')">Delete</button>';
      html += '</td></tr>';
    });
    html += '</table></div></div><div id="form-modal-area"></div><div id="form-submissions-detail"></div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}

window._formQuestions = [];

function showCreateFormModal() {
  window._formQuestions = [];
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
  html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px"><h3 style="margin:0">Create Performance Form</h3><button onclick="closeFormModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
  
  // Form Details
  html += '<h4 style="color:#C04365;margin:12px 0 8px">Form Details</h4>';
  html += '<div class="form-row"><div class="form-group" style="flex:2"><label>Form Title *</label><input id="frm-title" placeholder="e.g. Monthly Performance Review - January 2026"></div><div class="form-group"><label>Form Type *</label><select id="frm-type"><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option><option value="annual">Annual</option></select></div></div>';
  html += '<div class="form-row"><div class="form-group" style="flex:2"><label>Description</label><textarea id="frm-desc" rows="2" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px" placeholder="Describe the purpose of this form"></textarea></div><div class="form-group"><label>Department (optional)</label><input id="frm-dept" placeholder="Leave blank for all"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Quantitative Weightage %</label><input id="frm-quant" type="number" value="70" min="0" max="100"></div><div class="form-group"><label>Qualitative Weightage %</label><input id="frm-qual" type="number" value="30" min="0" max="100"></div>';
  html += '<div class="form-group"><label>Quarter (if quarterly)</label><select id="frm-quarter"><option value="">N/A</option><option>Q1</option><option>Q2</option><option>Q3</option><option>Q4</option></select></div><div class="form-group"><label>Year</label><input id="frm-year" type="number" value="2026"></div></div>';
  
  // Questions
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Questions <button class="btn btn-primary" style="padding:4px 12px;font-size:12px;margin-left:8px" onclick="addFormQuestion()">+ Add Question</button></h4>';
  html += '<div id="frm-questions-list"><p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No questions added yet. Click "+ Add Question" to start building your form.</p></div>';
  
  // Action buttons
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
  html += '<button class="btn btn-outline" onclick="closeFormModal()">Cancel</button>';
  html += '<button class="btn btn-outline" onclick="submitForm(\'draft\')">Save as Draft</button>';
  html += '<button class="btn btn-primary" onclick="submitForm(\'published\')">Create & Publish</button></div>';
  html += '</div></div>';
  document.getElementById('form-modal-area').innerHTML = html;
}

function addFormQuestion() {
  const idx = window._formQuestions.length;
  window._formQuestions.push({question_text:'',question_type:'rating',max_marks:10,weightage:10,question_category:'quantitative',order_index:idx});
  renderQuestionsList();
}

function removeFormQuestion(idx) {
  window._formQuestions.splice(idx, 1);
  renderQuestionsList();
}

function renderQuestionsList() {
  const list = document.getElementById('frm-questions-list');
  if(window._formQuestions.length === 0) {
    list.innerHTML = '<p style="color:#999;text-align:center;padding:16px;background:#F9FAFB;border-radius:8px">No questions added yet.</p>';
    return;
  }
  let html = '';
  window._formQuestions.forEach((q, idx) => {
    const types = ['rating','text','scoring','multiple_choice','custom_choice','sales_target','gp_target','expense_target','number'];
    html += '<div style="background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px;padding:12px;margin-bottom:8px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><strong style="color:#C04365">Q'+(idx+1)+'</strong><button onclick="removeFormQuestion('+idx+')" style="background:#EF4444;color:#fff;border:none;border-radius:4px;padding:2px 8px;cursor:pointer;font-size:11px">Remove</button></div>';
    html += '<div class="form-row" style="margin-bottom:6px"><div class="form-group" style="flex:3;margin-bottom:0"><input id="fq-text-'+idx+'" value="'+q.question_text.replace(/"/g,'&quot;')+'" placeholder="Question text *" style="width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].question_text=this.value"></div>';
    html += '<div class="form-group" style="margin-bottom:0"><select id="fq-type-'+idx+'" onchange="window._formQuestions['+idx+'].question_type=this.value;renderQuestionsList()">'+types.map(t=>'<option value="'+t+'"'+(q.question_type===t?' selected':'')+'>'+t.replace(/_/g,' ')+'</option>').join('')+'</select></div></div>';
    html += '<div class="form-row"><div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Max Marks</label><input type="number" id="fq-marks-'+idx+'" value="'+q.max_marks+'" style="width:70px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].max_marks=parseFloat(this.value)"></div>';
    html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Weightage %</label><input type="number" id="fq-weight-'+idx+'" value="'+q.weightage+'" style="width:70px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].weightage=parseFloat(this.value)"></div>';
    html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Category</label><select onchange="window._formQuestions['+idx+'].question_category=this.value"><option value="quantitative"'+(q.question_category==='quantitative'?' selected':'')+'>Quantitative</option><option value="qualitative"'+(q.question_category==='qualitative'?' selected':'')+'>Qualitative</option></select></div>';

    // Type-specific fields
    if(q.question_type === 'rating') {
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Rating Scale</label><input type="number" value="'+(q.rating_scale||5)+'" min="2" max="10" style="width:50px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].rating_scale=parseInt(this.value)"></div>';
    } else if(q.question_type === 'scoring' || q.question_type === 'sales_target' || q.question_type === 'gp_target') {
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Cap %</label><input type="number" value="'+(q.cap_percentage||120)+'" style="width:60px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].cap_percentage=parseFloat(this.value)"></div>';
    }
    html += '</div>';

    // Extended config rows for specific types
    if(q.question_type === 'sales_target' || q.question_type === 'gp_target') {
      const cats = ['gold','diamond','precia','uncut','platinum','silver','scheme','leads','google_reviews'];
      const units = ['aed','grams','numbers','percentage'];
      html += '<div class="form-row" style="margin-top:6px"><div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Product Category</label><select onchange="window._formQuestions['+idx+'].product_category=this.value"><option value="">Any</option>'+cats.map(c=>'<option value="'+c+'"'+(q.product_category===c?' selected':'')+'>'+c.charAt(0).toUpperCase()+c.slice(1)+'</option>').join('')+'</select></div>';
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Unit</label><select onchange="window._formQuestions['+idx+'].measurement_unit=this.value"><option value="">Default</option>'+units.map(u=>'<option value="'+u+'"'+(q.measurement_unit===u?' selected':'')+'>'+u.toUpperCase()+'</option>').join('')+'</select></div></div>';
    }

    if(q.question_type === 'expense_target') {
      html += '<div class="form-row" style="margin-top:6px;background:#FFF7ED;padding:8px;border-radius:6px">';
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Optimal Min %</label><input type="number" value="'+(q.optimal_min||90)+'" style="width:60px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].optimal_min=parseFloat(this.value)"></div>';
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Optimal Max %</label><input type="number" value="'+(q.optimal_max||100)+'" style="width:60px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].optimal_max=parseFloat(this.value)"></div>';
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Overspend Max %</label><input type="number" value="'+(q.overspend_max||150)+'" style="width:60px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].overspend_max=parseFloat(this.value)"></div>';
      html += '<div class="form-group" style="margin-bottom:0"><label style="font-size:11px">Overspend Marks %</label><input type="number" value="'+(q.overspend_marks_percentage||75)+'" style="width:60px;padding:4px;border:1px solid #ddd;border-radius:4px" onchange="window._formQuestions['+idx+'].overspend_marks_percentage=parseFloat(this.value)"></div>';
      html += '</div>';
    }

    if(q.question_type === 'multiple_choice') {
      html += '<div style="margin-top:6px;padding:8px;background:#F0FDF4;border-radius:6px;font-size:12px;color:#16A34A"><strong>Auto-generated choices:</strong> Excellent (100%), Very Good (80%), Good (60%), Average (40%), Poor (20%) — marks proportional to Max Marks</div>';
    }

    if(q.question_type === 'custom_choice') {
      if(!q.custom_options) { q.custom_options = [{label:'Option A',marks:100},{label:'Option B',marks:75},{label:'Option C',marks:50}]; }
      html += '<div style="margin-top:6px;padding:8px;background:#EFF6FF;border-radius:6px"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span style="font-size:12px;font-weight:600;color:#2563EB">Custom Options</span><button onclick="addCustomOption('+idx+')" style="font-size:11px;background:#2563EB;color:#fff;border:none;border-radius:4px;padding:2px 8px;cursor:pointer">+ Add Option</button></div>';
      (q.custom_options||[]).forEach((opt,oi) => {
        html += '<div style="display:flex;gap:6px;align-items:center;margin-bottom:4px"><input value="'+opt.label.replace(/"/g,'&quot;')+'" placeholder="Label" style="flex:2;padding:4px;border:1px solid #93C5FD;border-radius:4px;font-size:12px" onchange="window._formQuestions['+idx+'].custom_options['+oi+'].label=this.value">';
        html += '<input type="number" value="'+opt.marks+'" placeholder="Marks %" style="width:60px;padding:4px;border:1px solid #93C5FD;border-radius:4px;font-size:12px" onchange="window._formQuestions['+idx+'].custom_options['+oi+'].marks=parseFloat(this.value)">';
        html += '<span style="font-size:11px;color:#999">%</span>';
        html += '<button onclick="removeCustomOption('+idx+','+oi+')" style="font-size:10px;background:#EF4444;color:#fff;border:none;border-radius:3px;padding:1px 6px;cursor:pointer">x</button></div>';
      });
      html += '</div>';
    }

    if(q.question_type === 'number') {
      html += '<div style="margin-top:6px;padding:8px;background:#F5F3FF;border-radius:6px;font-size:12px;color:#7C3AED">Number input — employee enters a numeric value.</div>';
    }

    html += '</div>';
  });
  list.innerHTML = html;
}

function addCustomOption(qIdx) {
  if(!window._formQuestions[qIdx].custom_options) window._formQuestions[qIdx].custom_options = [];
  window._formQuestions[qIdx].custom_options.push({label:'Option '+(window._formQuestions[qIdx].custom_options.length+1), marks:50});
  renderQuestionsList();
}

function removeCustomOption(qIdx, optIdx) {
  window._formQuestions[qIdx].custom_options.splice(optIdx,1);
  renderQuestionsList();
}

async function submitForm(status) {
  const title = document.getElementById('frm-title').value;
  const desc = document.getElementById('frm-desc').value;
  const ftype = document.getElementById('frm-type').value;
  if(!title) { alert('Form title is required'); return; }
  
  // Sync question text values from inputs
  window._formQuestions.forEach((q, idx) => {
    const el = document.getElementById('fq-text-'+idx);
    if(el) q.question_text = el.value;
    q.order_index = idx;
  });
  
  if(window._formQuestions.length === 0) { alert('Add at least one question'); return; }
  if(window._formQuestions.some(q => !q.question_text)) { alert('All questions must have text'); return; }
  
  const body = {
    title: title,
    description: desc || title,
    form_type: ftype,
    department: document.getElementById('frm-dept').value || null,
    quantitative_weightage: parseFloat(document.getElementById('frm-quant').value) || 70,
    qualitative_weightage: parseFloat(document.getElementById('frm-qual').value) || 30,
    quarter: document.getElementById('frm-quarter').value || null,
    year: parseInt(document.getElementById('frm-year').value) || null,
    questions: window._formQuestions,
  };
  
  try {
    const res = await fetch(API+'/forms?created_by='+(currentUser.employee_id||'superadmin'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!res.ok) { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    const data = await res.json();
    
    // If superadmin wants to publish directly
    if(status === 'published' && data.form_id) {
      await fetch(API+'/forms/'+data.form_id+'/publish',{method:'POST'});
    }
    alert('Form '+(status==='published'?'created & published':'saved as draft')+'!');
    closeFormModal();
    navigate('forms');
  } catch(e) { alert('Error: '+e.message); }
}

async function publishFormDirect(formId) {
  if(!confirm('Publish this form? It will become visible to assigned employees.')) return;
  try {
    const res = await fetch(API+'/forms/'+formId+'/publish',{method:'POST'});
    if(res.ok) { alert('Form published!'); navigate('forms'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

function closeFormModal() { document.getElementById('form-modal-area').innerHTML = ''; window._formQuestions = []; }


async function deleteFormPortal(formId, title) {
  if(!confirm('Delete "'+title+'" and ALL its responses, reviews, assignments?')) return;
  try {
    const res = await fetch(API+'/forms/'+formId, {method:'DELETE'});
    if(res.ok) { alert('Form deleted successfully'); renderForms(document.getElementById('content')); }
    else { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}


async function showFormSubmissions(formId) {
  const div = document.getElementById('form-submissions-detail');
  div.innerHTML = '<p style="text-align:center;padding:20px;color:#999">Loading...</p>';
  try {
    const res = await fetch(API+'/reports/submission-status/'+formId);
    const d = await res.json();
    let html = '<div class="card"><h3>'+d.form_title+' - Submission Status</h3>';
    html += '<div style="display:flex;gap:16px;margin:16px 0">';
    html += '<div style="flex:1;background:#E8F5E9;border-radius:8px;padding:12px;text-align:center"><div style="font-size:24px;font-weight:800;color:#4CAF50">'+d.total_submitted+'</div><div style="font-size:12px;color:#666">Submitted</div></div>';
    html += '<div style="flex:1;background:#FFF3E0;border-radius:8px;padding:12px;text-align:center"><div style="font-size:24px;font-weight:800;color:#FF9800">'+d.total_pending+'</div><div style="font-size:12px;color:#666">Pending</div></div>';
    html += '<div style="flex:1;background:#F8E8EC;border-radius:8px;padding:12px;text-align:center"><div style="font-size:24px;font-weight:800;color:#C04365">'+d.total_assigned+'</div><div style="font-size:12px;color:#666">Total</div></div>';
    html += '</div>';
    if(d.submitted.length) {
      html += '<h4 style="color:#4CAF50;margin:8px 0">Submitted</h4><table><tr><th>#</th><th>Employee</th><th>Branch</th><th>Score</th><th>Status</th></tr>';
      d.submitted.forEach((s,i) => {
        const stColor = s.status==='approved'?'#4CAF50':'#FF9800';
        html += '<tr><td>'+(i+1)+'</td><td><strong>'+s.name+'</strong><br><span style="font-size:11px;color:#999">'+s.employee_id+'</span></td><td>'+(s.branch_id||'-')+'</td><td style="font-weight:bold">'+s.total_score+'</td><td><span style="background:'+stColor+';color:#fff;padding:2px 6px;border-radius:4px;font-size:10px">'+s.status.replace(/_/g,' ').toUpperCase()+'</span></td></tr>';
      });
      html += '</table>';
    }
    if(d.pending.length) {
      html += '<h4 style="color:#FF9800;margin:12px 0 8px">Pending</h4><table><tr><th>#</th><th>Employee</th><th>Branch</th><th>Department</th></tr>';
      d.pending.forEach((p,i) => html += '<tr><td>'+(i+1)+'</td><td><strong>'+p.name+'</strong><br><span style="font-size:11px;color:#999">'+p.employee_id+'</span></td><td>'+(p.branch_id||'-')+'</td><td>'+(p.department||'-')+'</td></tr>');
      html += '</table>';
    }
    html += '</div>';
    div.innerHTML = html;
  } catch(e) { div.innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function renderScores(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading...</p>';
  try {
    const res = await fetch(API+'/reports/consolidated');
    const data = await res.json();
    const statusColor = s => ({approved:'#4CAF50',pending_director_review:'#FF9800',pending_manager_review:'#2196F3',pending_coo_review:'#9C27B0',submitted:'#FF9800'}[s]||'#999');
    let html = '<div class="card"><h3>Score Dashboard - All Submissions ('+data.length+')</h3>';
    html += '<div style="overflow-x:auto"><table><tr><th>#</th><th>Employee</th><th>Branch</th><th>Form</th><th>Self Score</th><th>Manager Score</th><th>Director Score</th><th>Final Score</th><th>Status</th></tr>';
    data.forEach((r,i) => {
      const st = r.status.replace(/_/g,' ').toUpperCase();
      html += '<tr><td>'+(i+1)+'</td><td><strong>'+r.employee_name+'</strong><br><span style="font-size:11px;color:#999">'+r.employee_id+'</span></td><td>'+(r.branch_id||'-')+'</td><td>'+r.form_title+'</td><td style="text-align:center;font-weight:bold">'+(r.self_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#FF9800">'+(r.manager_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#2196F3">'+(r.director_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#C04365">'+(r.final_score??'-')+'</td><td><span style="background:'+statusColor(r.status)+';color:#fff;padding:2px 8px;border-radius:4px;font-size:10px">'+st+'</span></td></tr>';
    });
    html += '</table></div></div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}


function apiConfigPage() {
  return `
    <div class="card"><h3>ERP Integration</h3><p>Configure your ERP system API credentials</p>
      <div class="form-row"><div class="form-group"><label>API Base URL</label><input placeholder="https://your-erp.com/api"></div><div class="form-group"><label>API Key</label><input type="password" placeholder="Enter API key"></div></div>
      <button class="btn btn-outline" disabled>Save (Coming Soon)</button>
    </div>
    <div class="card"><h3>HRMS Integration</h3><p>Configure your HRMS system for attendance sync</p>
      <div class="form-row"><div class="form-group"><label>HRMS URL</label><input placeholder="https://your-hrms.com/api"></div><div class="form-group"><label>Auth Token</label><input type="password" placeholder="Enter token"></div></div>
      <button class="btn btn-outline" disabled>Save (Coming Soon)</button>
    </div>
    <div class="card"><h3>SMS Integration</h3><p>Configure SMS provider for notifications</p>
      <div class="form-row"><div class="form-group"><label>Account SID</label><input placeholder=""></div><div class="form-group"><label>Auth Token</label><input type="password" placeholder=""></div></div>
      <button class="btn btn-outline" disabled>Save (Coming Soon)</button>
    </div>`;
}

function apiDocsPage() {
  return `
    <div class="card"><h3>API Reference</h3><p>Share these endpoints with your ERP/HRMS team</p>
      <div class="api-block"><span class="m">POST</span> <span class="u">/api/excel/upload-targets?month=2&year=2026</span><br><span class="d">Upload targets Excel (multipart/form-data, field: file)</span></div>
      <div class="api-block"><span class="m">POST</span> <span class="u">/api/excel/upload-sales?month=2&year=2026</span><br><span class="d">Upload sales data Excel</span></div>
      <div class="api-block"><span class="m">POST</span> <span class="u">/api/excel/upload-attendance?month=2&year=2026</span><br><span class="d">Upload attendance Excel</span></div>
      <div class="api-block"><span class="m">GET</span> <span class="u">/api/excel/template/{targets|sales|attendance}</span><br><span class="d">Download Excel templates</span></div>
      <div class="api-block"><span class="m">GET</span> <span class="u">/api/excel/uploaded-data?data_type=targets&month=2&year=2026</span><br><span class="d">Get uploaded data as JSON</span></div>
      <div class="api-block"><span class="m">GET</span> <span class="u">/api/users</span> <span class="d">Get all employees</span><br><span class="m">GET</span> <span class="u">/api/branches</span> <span class="d">Get all branches</span><br><span class="m">GET</span> <span class="u">/api/departments</span> <span class="d">Get all departments</span><br><span class="m">GET</span> <span class="u">/api/forms</span> <span class="d">Get all forms</span></div>
    </div>`;
}


async function renderStoreRanking(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading store rankings...</p>';
  try {
    // Date filter UI
    let filterHtml = '<div class="card" style="margin-bottom:16px"><div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">';
    filterHtml += '<strong style="color:#C04365">Filter:</strong>';
    filterHtml += '<select id="sr-period" onchange="if(this.value!==\'custom\'){loadStoreRanking()}" style="padding:6px 10px;border:1px solid #F0D4DB;border-radius:6px"><option value="">All Time</option><option value="weekly">This Week</option><option value="monthly">This Month</option><option value="quarterly">This Quarter</option><option value="yearly">This Year</option><option value="custom">Custom Range</option></select>';
    filterHtml += dmyDate('sr-start','',{cb:'loadStoreRanking', hidden:true, wrapId:'sr-start_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
    filterHtml += dmyDate('sr-end','',{cb:'loadStoreRanking', hidden:true, wrapId:'sr-end_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
    filterHtml += '</div></div>';
    filterHtml += '<div id="sr-data"></div>';
    c.innerHTML = filterHtml;

    // Show/hide custom date inputs
    document.getElementById('sr-period').addEventListener('change', function() {
      const isCustom = this.value === 'custom';
      document.getElementById('sr-start_wrap').style.display = isCustom ? 'inline-block' : 'none';
      document.getElementById('sr-end_wrap').style.display = isCustom ? 'inline-block' : 'none';
    });

    loadStoreRanking();
  } catch(e) { c.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}

async function loadStoreRanking() {
  const dataDiv = document.getElementById('sr-data');
  dataDiv.innerHTML = '<p style="text-align:center;padding:20px;color:#999">Loading...</p>';
  try {
    let url = API+'/reports/store-ranking';
    const period = document.getElementById('sr-period')?.value;
    const params = [];
    if(period && period !== 'custom') params.push('period='+period);
    if(period === 'custom') {
      const s = dateISO('sr-start');
      const e = dateISO('sr-end');
      if(s) params.push('start_date='+s);
      if(e) params.push('end_date='+e);
    }
    if(params.length) url += '?' + params.join('&');

    const res = await fetch(url);
    const data = await res.json();
    if(!data.length) { dataDiv.innerHTML = '<div class="card"><p style="text-align:center;color:#999">No data for selected period.</p></div>'; return; }
    const maxScore = Math.max(...data.map(d=>d.avg_score), 1);
    let html = '<div class="card"><h3>All Stores Ranking - Performance Comparison</h3>';
    html += '<div style="margin:20px 0">';
    data.forEach((s,i) => {
      const pct = (s.avg_score/maxScore)*100;
      const colors = ['#4CAF50','#8BC34A','#FFC107','#FF9800','#F44336'];
      const color = colors[Math.min(i, colors.length-1)];
      html += '<div style="display:flex;align-items:center;margin-bottom:12px">';
      html += '<div style="width:30px;text-align:center;font-size:20px;font-weight:800;color:'+color+'">#'+s.rank+'</div>';
      html += '<div style="width:120px;padding:0 8px"><strong>'+s.branch_name+'</strong><br><span style="font-size:11px;color:#999">'+s.director_name+'</span></div>';
      html += '<div style="flex:1;background:#f0f0f0;border-radius:8px;height:32px;overflow:hidden"><div style="width:'+pct+'%;background:'+color+';height:100%;border-radius:8px;display:flex;align-items:center;justify-content:flex-end;padding-right:8px"><span style="color:#fff;font-weight:bold;font-size:13px">'+s.avg_score+'</span></div></div>';
      html += '<div style="width:80px;text-align:center;font-size:11px;color:#666">'+s.submissions+' reviews</div>';
      html += '</div>';
    });
    html += '</div>';
    html += '<table><tr><th>Rank</th><th>Store</th><th>Director</th><th>Employees</th><th>Submissions</th><th>Avg Score</th></tr>';
    data.forEach(s => {
      html += '<tr><td style="text-align:center;font-weight:bold">#'+s.rank+'</td><td><strong>'+s.branch_name+'</strong></td><td>'+s.director_name+'</td><td>'+s.total_employees+'</td><td>'+s.submissions+'</td><td style="font-weight:bold;color:#C04365">'+s.avg_score+'</td></tr>';
    });
    html += '</table></div>';
    dataDiv.innerHTML = html;
  } catch(e) { dataDiv.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}

async function renderEmployeePositions(c) {
  c.innerHTML = '<div class="card"><h3>Employee Positions by Store</h3><div class="form-row"><div class="form-group"><label>Select Store</label><select id="pos-branch" onchange="loadPositions()"><option value="">Loading...</option></select></div></div><div id="positions-data"><p style="color:#999;text-align:center;padding:20px">Select a store</p></div></div>';
  try {
    const res = await fetch(API+'/branches');
    const branches = await res.json();
    const sel = document.getElementById('pos-branch');
    sel.innerHTML = '<option value="">-- Select Store --</option>';
    branches.forEach(b => sel.innerHTML += '<option value="'+b.branch_id+'">'+b.name+'</option>');
  } catch(e) {}
}

async function loadPositions() {
  const bid = document.getElementById('pos-branch')?.value;
  const div = document.getElementById('positions-data');
  if(!bid) return;
  div.innerHTML = '<p style="text-align:center;padding:20px;color:#999">Loading...</p>';
  try {
    const res = await fetch(API+'/reports/employee-positions/'+bid);
    const data = await res.json();
    if(!data.length) { div.innerHTML = '<p style="color:#999;text-align:center">No employees in this store</p>'; return; }
    const maxScore = Math.max(...data.map(d=>d.avg_score), 1);
    let html = '<table><tr><th>Rank</th><th>Employee</th><th>Role</th><th>Submissions</th><th>Avg Score</th><th>Performance</th></tr>';
    data.forEach(p => {
      const pct = maxScore > 0 ? (p.avg_score/maxScore)*100 : 0;
      const color = pct >= 80 ? '#4CAF50' : pct >= 60 ? '#FFC107' : pct >= 40 ? '#FF9800' : '#F44336';
      html += '<tr><td style="text-align:center;font-weight:bold">#'+p.rank+'</td><td><strong>'+p.name+'</strong><br><span style="font-size:11px;color:#999">'+p.employee_id+'</span></td><td><span style="background:#F8E8EC;color:#C04365;padding:2px 6px;border-radius:4px;font-size:10px">'+p.role.toUpperCase()+'</span></td><td>'+p.submissions+'</td><td style="font-weight:bold">'+p.avg_score+'</td><td><div style="background:#f0f0f0;border-radius:4px;height:16px;width:100px"><div style="width:'+pct+'%;background:'+color+';height:100%;border-radius:4px"></div></div></td></tr>';
    });
    html += '</table>';
    div.innerHTML = html;
  } catch(e) { div.innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function renderHRCompleted(c) {
  let filterHtml = '<div class="card" style="margin-bottom:16px"><div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">';
  filterHtml += '<strong style="color:#C04365">Filter:</strong>';
  filterHtml += '<select id="hrc-period" onchange="if(this.value!==\'custom\'){loadHRCompleted()}" style="padding:6px 10px;border:1px solid #F0D4DB;border-radius:6px"><option value="">All Time</option><option value="weekly">This Week</option><option value="monthly">This Month</option><option value="quarterly">This Quarter</option><option value="yearly">This Year</option><option value="custom">Custom Range</option></select>';
  filterHtml += dmyDate('hrc-start','',{cb:'loadHRCompleted', hidden:true, wrapId:'hrc-start_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
  filterHtml += dmyDate('hrc-end','',{cb:'loadHRCompleted', hidden:true, wrapId:'hrc-end_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
  filterHtml += '</div></div>';
  filterHtml += '<div id="hrc-data"></div>';
  c.innerHTML = filterHtml;

  document.getElementById('hrc-period').addEventListener('change', function() {
    const isCustom = this.value === 'custom';
    document.getElementById('hrc-start_wrap').style.display = isCustom ? 'inline-block' : 'none';
    document.getElementById('hrc-end_wrap').style.display = isCustom ? 'inline-block' : 'none';
  });

  loadHRCompleted();
}

async function loadHRCompleted() {
  const dataDiv = document.getElementById('hrc-data');
  dataDiv.innerHTML = '<p style="text-align:center;padding:20px;color:#999">Loading...</p>';
  try {
    let url = API+'/reports/hr-completed';
    const period = document.getElementById('hrc-period')?.value;
    const params = [];
    if(period && period !== 'custom') params.push('period='+period);
    if(period === 'custom') {
      const s = dateISO('hrc-start');
      const e = dateISO('hrc-end');
      if(s) params.push('start_date='+s);
      if(e) params.push('end_date='+e);
    }
    if(params.length) url += '?' + params.join('&');

    const res = await fetch(url);
    const data = await res.json();
    let html = '<div class="card"><h3>Completed & Approved Reviews ('+data.length+')</h3>';
    if(!data.length) { html += '<p style="color:#999;text-align:center">No completed reviews for selected period</p>'; }
    else {
      html += '<div style="overflow-x:auto"><table><tr><th>#</th><th>Employee</th><th>Branch</th><th>Form</th><th>Self</th><th>Manager</th><th>Director</th><th>Final</th><th>Approved</th></tr>';
      data.forEach((r,i) => {
        html += '<tr><td>'+(i+1)+'</td><td><strong>'+r.employee_name+'</strong><br><span style="font-size:11px;color:#999">'+r.employee_id+'</span></td><td>'+(r.branch_id||'-')+'</td><td>'+r.form_title+'</td><td style="text-align:center">'+r.self_score+'</td><td style="text-align:center;color:#FF9800;font-weight:bold">'+(r.manager_score??'-')+'</td><td style="text-align:center;color:#2196F3;font-weight:bold">'+(r.director_score??'-')+'</td><td style="text-align:center;color:#4CAF50;font-weight:bold">'+(r.final_score??'-')+'</td><td style="font-size:11px">'+r.approved_at.split('.')[0]+'</td></tr>';
      });
      html += '</table></div>';
    }
    html += '</div>';
    dataDiv.innerHTML = html;
  } catch(e) { dataDiv.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}


function settingsPage() {
  return `<div class="card"><h3>System Settings</h3><p>Loading...</p></div>`;
}

// ==================== TASK COMPLIANCE DASHBOARD ====================
async function renderTaskCompliance(c) {
  let html = '<div class="card" style="margin-bottom:16px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">';
  html += '<h3 style="margin:0;color:#C04365">Daily Task Compliance Dashboard</h3>';
  html += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">';
  html += '<select id="tc-period" onchange="if(this.value!==\'custom\'){loadTaskCompliance()}" style="padding:6px 10px;border:1px solid #F0D4DB;border-radius:6px"><option value="7">Last 7 Days</option><option value="14">Last 14 Days</option><option value="30">Last 30 Days</option><option value="90">Last 90 Days</option><option value="custom">Custom Range</option></select>';
  html += '<select id="tc-branch" onchange="loadTaskCompliance()" style="padding:6px 10px;border:1px solid #F0D4DB;border-radius:6px"><option value="">All Branches</option></select>';
  html += dmyDate('tc-start','',{cb:'loadTaskCompliance', hidden:true, wrapId:'tc-start_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
  html += dmyDate('tc-end','',{cb:'loadTaskCompliance', hidden:true, wrapId:'tc-end_wrap', style:'padding:6px 10px;padding-right:32px;border:1px solid #F0D4DB;border-radius:6px'});
  html += '</div></div></div>';
  html += '<div id="tc-data"><p style="text-align:center;padding:40px;color:#999">Loading compliance data...</p></div>';
  c.innerHTML = html;

  // Populate branch dropdown
  try {
    const bRes = await fetch(API+'/branches');
    const branches = await bRes.json();
    const sel = document.getElementById('tc-branch');
    branches.forEach(b => {
      if(b.branch_id !== 'HO') {
        const opt = document.createElement('option');
        opt.value = b.branch_id;
        opt.textContent = b.name || b.branch_id;
        sel.appendChild(opt);
      }
    });
  } catch(e) {}

  document.getElementById('tc-period').addEventListener('change', function() {
    const isCustom = this.value === 'custom';
    document.getElementById('tc-start_wrap').style.display = isCustom ? 'inline-block' : 'none';
    document.getElementById('tc-end_wrap').style.display = isCustom ? 'inline-block' : 'none';
  });

  loadTaskCompliance();
}

async function loadTaskCompliance() {
  const dataDiv = document.getElementById('tc-data');
  dataDiv.innerHTML = '<p style="text-align:center;padding:30px;color:#999">Loading...</p>';

  try {
    const period = document.getElementById('tc-period')?.value || '7';
    const branch = document.getElementById('tc-branch')?.value || '';
    let url = API+'/reports/task-compliance';
    const params = [];

    if(period === 'custom') {
      const s = dateISO('tc-start');
      const e = dateISO('tc-end');
      if(s) params.push('start_date='+s);
      if(e) params.push('end_date='+e);
    } else {
      const now = new Date();
      const start = new Date(now.getTime() - parseInt(period)*24*60*60*1000);
      params.push('start_date='+start.toISOString().split('T')[0]);
      params.push('end_date='+now.toISOString().split('T')[0]);
    }
    if(branch) params.push('branch_id='+branch);
    if(params.length) url += '?' + params.join('&');

    const res = await fetch(url);
    const data = await res.json();
    const s = data.summary;
    const totalTasks = s.overall_on_time + s.overall_late + s.overall_missed;

    let html = '';

    // Summary Cards
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:20px">';
    html += '<div class="card" style="text-align:center;border-left:4px solid #4CAF50"><div style="font-size:28px;font-weight:800;color:#4CAF50">'+s.overall_compliance_pct+'%</div><div style="font-size:12px;color:#666">Overall On-Time Rate</div></div>';
    html += '<div class="card" style="text-align:center;border-left:4px solid #2196F3"><div style="font-size:28px;font-weight:800;color:#2196F3">'+s.total_employees_tracked+'</div><div style="font-size:12px;color:#666">Employees Tracked</div></div>';
    html += '<div class="card" style="text-align:center;border-left:4px solid #4CAF50"><div style="font-size:28px;font-weight:800;color:#4CAF50">'+s.overall_on_time+'</div><div style="font-size:12px;color:#666">On Time</div></div>';
    html += '<div class="card" style="text-align:center;border-left:4px solid #FF9800"><div style="font-size:28px;font-weight:800;color:#FF9800">'+s.overall_late+'</div><div style="font-size:12px;color:#666">Late</div></div>';
    html += '<div class="card" style="text-align:center;border-left:4px solid #F44336"><div style="font-size:28px;font-weight:800;color:#F44336">'+s.overall_missed+'</div><div style="font-size:12px;color:#666">Missed</div></div>';
    html += '</div>';

    // Branch Heatmap
    if(data.by_branch.length > 0) {
      html += '<div class="card" style="margin-bottom:16px"><h3 style="margin-bottom:12px">Branch Compliance Heatmap</h3>';
      html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">';
      data.by_branch.forEach(b => {
        const pct = b.compliance_pct;
        let bgColor = '#FFEBEE', textColor = '#F44336', label = 'Critical';
        if(pct >= 80) { bgColor = '#E8F5E9'; textColor = '#4CAF50'; label = 'Excellent'; }
        else if(pct >= 60) { bgColor = '#FFF3E0'; textColor = '#FF9800'; label = 'Fair'; }
        else if(pct >= 40) { bgColor = '#FFF8E1'; textColor = '#FFC107'; label = 'Needs Improvement'; }

        html += '<div style="background:'+bgColor+';border-radius:10px;padding:16px;border:1px solid '+textColor+'22">';
        html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><strong>'+(b.branch_name||b.branch_id)+'</strong><span style="background:'+textColor+';color:#fff;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600">'+label+'</span></div>';
        html += '<div style="font-size:32px;font-weight:800;color:'+textColor+'">'+pct+'%</div>';
        html += '<div style="font-size:11px;color:#666;margin-top:4px">'+b.employees+' employees | '+b.on_time+' on time | '+b.late+' late | '+b.missed+' missed</div>';
        // Progress bar
        const total = b.on_time + b.late + b.missed;
        if(total > 0) {
          const onTimePct = (b.on_time/total*100).toFixed(0);
          const latePct = (b.late/total*100).toFixed(0);
          html += '<div style="display:flex;height:8px;border-radius:4px;overflow:hidden;margin-top:8px;background:#eee">';
          html += '<div style="width:'+onTimePct+'%;background:#4CAF50"></div>';
          html += '<div style="width:'+latePct+'%;background:#FF9800"></div>';
          html += '<div style="flex:1;background:#F44336"></div>';
          html += '</div>';
          html += '<div style="display:flex;justify-content:space-between;font-size:10px;color:#999;margin-top:2px"><span>On Time '+onTimePct+'%</span><span>Late '+latePct+'%</span><span>Missed</span></div>';
        }
        html += '</div>';
      });
      html += '</div></div>';
    }

    // Employee Table
    if(data.by_employee.length > 0) {
      html += '<div class="card"><h3 style="margin-bottom:12px">Employee Compliance Details</h3>';
      html += '<div style="overflow-x:auto"><table><tr><th>Employee</th><th>Branch</th><th>Role</th><th>Expected</th><th>Completed</th><th>On Time</th><th>Late</th><th>Missed</th><th>Compliance</th></tr>';
      data.by_employee.forEach(e => {
        let rowColor = '';
        if(e.compliance_pct < 40) rowColor = 'background:#FFF5F5;';
        else if(e.compliance_pct < 60) rowColor = 'background:#FFFBF0;';

        html += '<tr style="'+rowColor+'">';
        html += '<td><strong>'+e.name+'</strong><br><span style="font-size:11px;color:#999">'+e.employee_id+'</span></td>';
        html += '<td>'+(e.branch_name||e.branch_id)+'</td>';
        html += '<td style="text-transform:capitalize">'+e.role+'</td>';
        html += '<td style="text-align:center">'+e.total_expected+'</td>';
        html += '<td style="text-align:center">'+e.total_completed+'</td>';
        html += '<td style="text-align:center;color:#4CAF50;font-weight:bold">'+e.on_time+'</td>';
        html += '<td style="text-align:center;color:#FF9800;font-weight:bold">'+e.late+'</td>';
        html += '<td style="text-align:center;color:#F44336;font-weight:bold">'+e.missed+'</td>';
        html += '<td style="text-align:center"><span style="padding:2px 10px;border-radius:12px;font-weight:bold;font-size:12px;';
        if(e.compliance_pct >= 80) html += 'background:#E8F5E9;color:#4CAF50';
        else if(e.compliance_pct >= 60) html += 'background:#FFF3E0;color:#FF9800';
        else html += 'background:#FFEBEE;color:#F44336';
        html += '">'+e.compliance_pct+'%</span></td>';
        html += '</tr>';
      });
      html += '</table></div></div>';
    }

    if(s.total_employees_tracked === 0) {
      html += '<div class="card" style="text-align:center;padding:40px"><div style="font-size:48px;margin-bottom:12px;opacity:0.3">&#9776;</div>';
      html += '<h3 style="color:#999;margin-bottom:8px">No Compliance Data Yet</h3>';
      html += '<p style="color:#bbb;max-width:400px;margin:0 auto">No daily task completions found for the selected period. Employees need to complete SOP daily tasks for compliance data to appear here.</p></div>';
    }

    dataDiv.innerHTML = html;
  } catch(e) {
    dataDiv.innerHTML = '<div class="card"><p style="color:red">Error loading compliance data: '+e.message+'</p></div>';
  }
}

async function renderSettings(c) {
  c.innerHTML = '<div class="card"><h3>Loading Settings...</h3></div>';
  const roleLabels = {
    employee: {title:'Employee', self:'Self Assessment', r1:'Manager Review', r2:'Director Review'},
    manager: {title:'Manager', self:'Self Assessment', r1:'Director Review', r2:'COO Review'},
    director: {title:'Director', self:'Self Assessment', r1:'COO Review', r2:'Chairman Review'},
    hod: {title:'HOD', self:'Self Assessment', r1:'COO Review', r2:'Chairman Review'}
  };
  try {
    const res = await fetch(API+'/settings/score-weights');
    const data = await res.json();
    const weights = data.weights;
    let html = `<div class="card"><h3>Performance Score Weights</h3>
      <p style="color:#666;margin-bottom:16px">Configure how much each reviewer's score counts toward the final performance score. Weights must total 100% for each role.</p>
      <div style="display:flex;gap:8px;margin-bottom:20px">`;
    Object.keys(roleLabels).forEach((role,i) => {
      html += '<button class="btn '+(i===0?'btn-primary':'btn-outline')+'" id="sw-tab-'+role+'" onclick="switchWeightTab(\''+role+'\')">'+roleLabels[role].title+'</button>';
    });
    html += '</div>';
    Object.keys(roleLabels).forEach((role,i) => {
      const w = weights[role] || {self:0.2,reviewer_1:0.3,reviewer_2:0.5};
      const lab = roleLabels[role];
      const selfPct = Math.round(w.self*100), r1Pct = Math.round(w.reviewer_1*100), r2Pct = Math.round(w.reviewer_2*100);
      html += '<div id="sw-panel-'+role+'" style="display:'+(i===0?'block':'none')+'">';
      html += '<div style="display:flex;flex-direction:column;gap:16px">';
      // Self
      html += weightRow(role, 'self', lab.self, selfPct, '#3B82F6');
      // Reviewer 1
      html += weightRow(role, 'reviewer_1', lab.r1, r1Pct, '#8B5CF6');
      // Reviewer 2
      html += weightRow(role, 'reviewer_2', lab.r2, r2Pct, '#10B981');
      html += '</div>';
      // Total
      const total = selfPct + r1Pct + r2Pct;
      html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;padding-top:12px;border-top:1px solid #F0D4DB" id="sw-total-'+role+'">';
      html += '<strong>Total</strong><span style="font-weight:700;color:'+(total===100?'#10B981':'#EF4444')+'">'+total+'%'+(total===100?' (Valid)':' (Must be 100%)')+'</span></div>';
      // Buttons
      html += '<div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end">';
      html += '<button class="btn btn-outline" onclick="resetWeights()">Reset All to Defaults</button>';
      html += '<button class="btn btn-primary" id="sw-save-'+role+'" onclick="saveWeights(\''+role+'\')">Save '+lab.title+' Weights</button>';
      html += '</div></div>';
    });
    html += '</div>';
    // Account Lockout Settings card
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #DC3545" id="lockout-settings-card"><h3 style="color:#DC3545;margin:0 0 8px">Account Lockout Settings</h3>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Configure automatic account lockout to protect against brute-force login attacks. Accounts are temporarily locked after exceeding the maximum failed attempts within the time window.</p>';
    html += '<div id="lockout-fields"><p style="color:#999">Loading...</p></div></div>';
    // Password Policy card (pt.142)
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #0EA5E9" id="password-policy-card" data-testid="password-policy-card"><h3 style="color:#0EA5E9;margin:0 0 8px">Password Policy</h3>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Stop staff keeping their birthday (date-of-birth) default. When enforcement is ON, anyone who logs in still using their DOB default is required to set a new strong password before continuing. New passwords must be at least 8 characters with an UPPERCASE letter, a lowercase letter, a number and a special character; the DOB default and all-numeric passwords are always rejected. Controlled by SuperAdmin or HR.</p>';
    html += '<div id="password-policy-fields"><p style="color:#999">Loading...</p></div></div>';
    // pt.529 — sign-in codes (channels, who needs it in the app, trusted computer / phone days) — 007 / Super Admin edit
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #C04365" id="signin-security-card" data-testid="signin-security-card"><h3 style="color:#C04365;margin:0 0 8px">Sign-in codes &amp; trusted devices</h3>';
    html += '<div id="signin-security-fields"><p style="color:#999">Loading...</p></div></div>';
    // Session & Security (idle auto-logout + force logout all) card
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #7C3AED" id="session-settings-card"><h3 style="color:#7C3AED;margin:0 0 8px">Session &amp; Security</h3>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Control how long an idle browser stays signed in, and force every user to re-login (e.g. after a company-wide password change). Changing the idle timeout does NOT log anyone out — it applies on each device\'s next check.</p>';
    html += '<div id="session-fields"><p style="color:#999">Loading...</p></div></div>';
    // pt.282 — Infrastructure: backend ⇄ database region check
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #0F766E" id="region-check-card" data-testid="region-check-card"><h3 style="color:#0F766E;margin:0 0 8px">Infrastructure &mdash; Region Check</h3>';
    html += '<p style="color:#666;margin-bottom:12px;font-size:13px">Measures where this backend runs, where the MongoDB cluster lives and how much the distance costs (round-trip time and how fast one connection can stream sales rows). Slow uploads and slow "Fix Everything" are mostly this distance, not the database itself. Run it on <b>production</b> for real numbers &mdash; the preview pod sits elsewhere.</p>';
    html += '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><button class="btn btn-primary" onclick="runRegionCheck(true)" data-testid="region-check-run">Run region check</button><span id="region-check-hint" style="font-size:12px;color:#999">Takes 5&ndash;15 seconds.</span></div>';
    html += '<div id="region-check-result" data-testid="region-check-result" style="margin-top:12px"></div></div>';
    // Document Expiry Notification Settings card
    html += '<div class="card" style="margin-top:20px;border-left:4px solid #C04365" id="doc-expiry-settings-card"><h3 style="color:#C04365;margin:0 0 8px">Document Expiry Notification Settings</h3>';
    html += '<p style="color:#666;margin-bottom:16px;font-size:13px">Configure how many days before expiry the system should trigger alerts for each document type. These thresholds apply to Dashboard alerts and Employee Profile warnings.</p>';
    html += '<div id="doc-expiry-fields"><p style="color:#999">Loading...</p></div></div>';
    // General settings card
    html += `<div class="card" style="margin-top:20px" id="general-settings-card"><h3>General Settings</h3>
      <div class="form-row"><div class="form-group"><label>Company Name</label><input id="gs-company-name" value="Nishka Jewellery"></div><div class="form-group"><label>Default Currency</label><input id="gs-currency" value="AED (Dirham)"></div></div>
      <div class="form-row"><div class="form-group"><label>Performance Cap %</label><input type="number" id="gs-perf-cap" value="120"></div><div class="form-group"><label>Default Rating Scale</label><input type="number" id="gs-rating-scale" value="5"></div></div>
      <div style="text-align:right;margin-top:12px"><button class="btn" style="background:#C04365;color:#fff" onclick="saveGeneralSettings()">Save General Settings</button></div>
    </div>`;
    // pt.331 — Danger zone: Helpdesk + Procurement test-data reset (SuperAdmin only)
    if (false) {   // pt.586 — owner: the test-data reset is switched off for good
      html += '<div class="card" style="margin-top:20px;border-left:4px solid #B91C1C" id="test-data-reset-card" data-testid="test-data-reset-card"><h3 style="color:#B91C1C;margin:0 0 8px">Danger zone &mdash; reset Helpdesk &amp; Procurement test data</h3>';
      html += '<p style="color:#666;margin-bottom:12px;font-size:13px">Wipes every helpdesk ticket and procurement requisition (with their activity, approvals, POs, quotations, GRNs, invoices, notifications, WhatsApp logs and job logs) <b>except the records you tick to keep</b> &mdash; anything linked to a kept record (its PR / ticket / POs) is kept too. Number counters go back to the highest kept number. Settings, catalogue, suppliers, routing, overheads and reorder holds are never touched. Every reset is audit-logged. <b>SuperAdmin only.</b></p>';
      html += '<div id="tdr-body"><p style="color:#999">Loading inventory…</p></div></div>';
    }
    c.innerHTML = html;
    // Load all settings after render
    loadDocExpirySettings();
    loadLockoutSettings();
    loadPasswordPolicy();
    loadSigninSecurity();
    loadSessionSettings();
    loadGeneralSettings();
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}

// ───────── pt.331 — test-data reset (SuperAdmin) ─────────
function _tdrIsSuper() { return !!(typeof currentUser !== 'undefined' && currentUser && (String(currentUser.role||'').toLowerCase() === 'superadmin' || String(currentUser.employee_id||'') === 'superadmin' || String(currentUser.employee_id||'') === '007')); }
function _tdrEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }
let _tdrInv = null;
async function loadTestDataReset() {
  const box = document.getElementById('tdr-body'); if (!box) return;
  try {
    const res = await fetch(API+'/admin/test-data/inventory');
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    _tdrInv = d;
    const cnt = d.counts || {};
    let html = '<div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:#334155;margin-bottom:10px" data-testid="tdr-counts">'
      + ['tickets','ticket_activity','notifications_helpdesk','proc_requisitions','proc_purchase_orders','proc_audit','notifications_procurement','whatsapp_send_log'].map(k => '<span><b>'+(cnt[k] ?? 0)+'</b> '+_tdrEsc(k.replace(/_/g,' '))+'</span>').join('')+'</div>';
    if (d.last_reset) html += '<p style="font-size:11.5px;color:#888;margin-bottom:10px" data-testid="tdr-last">Last reset '+_tdrEsc(d.last_reset.at_ddmm||'')+' by '+_tdrEsc(d.last_reset.by_name||d.last_reset.by||'')+' · '+(d.last_reset.total||0)+' records removed · kept '+_tdrEsc((d.last_reset.kept_tickets||[]).join(', ')||'no tickets')+' / '+_tdrEsc((d.last_reset.kept_requisitions||[]).map(p=>p.number||p.pr_id).join(', ')||'no PRs')+'</p>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';
    html += '<div><strong style="font-size:12.5px;color:#334155">Helpdesk tickets · '+(d.tickets||[]).length+'</strong><div style="max-height:260px;overflow:auto;border:1px solid #eee;border-radius:8px;margin-top:6px" data-testid="tdr-tickets">';
    if (!(d.tickets||[]).length) html += '<p style="padding:8px;font-size:12px;color:#888" data-testid="tdr-tickets-empty">No tickets.</p>';
    else html += (d.tickets).map(t => '<label style="display:flex;gap:8px;align-items:flex-start;padding:6px 8px;border-bottom:1px solid #f3f3f3;font-size:12px;cursor:pointer"><input type="checkbox" class="tdr-keep-tkt" value="'+_tdrEsc(t.ticket_id)+'" '+(t.keep_default?'checked':'')+' data-testid="tdr-keep-tkt-'+_tdrEsc(t.ticket_id)+'"><span><b>'+_tdrEsc(t.ticket_id)+'</b> · '+_tdrEsc(t.title)+'<br><span style="color:#666">'+_tdrEsc(t.store)+' · '+_tdrEsc(t.status)+' · '+_tdrEsc(t.by)+' · '+_tdrEsc(t.created_ddmm)+(t.linked_pr ? ' · ↔ '+_tdrEsc(t.linked_pr) : '')+(t.keep_default ? ' · <b style="color:#047857">real record</b>' : '')+'</span></span></label>').join('');
    html += '</div></div>';
    html += '<div><strong style="font-size:12.5px;color:#334155">Procurement requisitions · '+(d.requisitions||[]).length+'</strong><div style="max-height:260px;overflow:auto;border:1px solid #eee;border-radius:8px;margin-top:6px" data-testid="tdr-prs">';
    if (!(d.requisitions||[]).length) html += '<p style="padding:8px;font-size:12px;color:#888" data-testid="tdr-prs-empty">No requisitions.</p>';
    else html += (d.requisitions).map(p => '<label style="display:flex;gap:8px;align-items:flex-start;padding:6px 8px;border-bottom:1px solid #f3f3f3;font-size:12px;cursor:pointer"><input type="checkbox" class="tdr-keep-pr" value="'+_tdrEsc(p.pr_id)+'" '+(p.keep_default?'checked':'')+' data-testid="tdr-keep-pr-'+_tdrEsc(p.number||p.pr_id)+'"><span><b>'+_tdrEsc(p.number||'')+'</b> · '+_tdrEsc(p.title)+'<br><span style="color:#666">'+_tdrEsc(p.branch)+' · '+_tdrEsc(p.status)+' · '+_tdrEsc(p.by)+' · '+_tdrEsc(p.created_ddmm)+(p.ticket ? ' · ↔ '+_tdrEsc(p.ticket) : '')+(p.est_total!=null ? ' · AED '+Number(p.est_total||0).toLocaleString(undefined,{minimumFractionDigits:2}) : '')+(p.keep_default ? ' · <b style="color:#047857">real record</b>' : '')+'</span></span></label>').join('');
    html += '</div></div></div>';
    html += '<p style="font-size:11.5px;color:#888;margin-top:8px">Ticked = <b>keep</b>. Untick to delete. Linked ticket ↔ PR pairs are kept together automatically.</p>';
    html += '<div style="margin-top:10px;padding:10px 12px;border-radius:8px;background:#FEF2F2;color:#991B1B;font-size:13px;font-weight:600" data-testid="tdr-off">Switched off for good (owner, 24/11/2026): tickets and procurement requests are never deleted all together. A SuperAdmin deletes test tickets one at a time (or up to 5 ticked) from the Ticketing Dashboard — a backup is kept.</div>';
    if (false) html += '<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px"><button class="btn btn-outline" onclick="tdrRun(true)" data-testid="tdr-preview">Preview what will be deleted</button>';
    html += '<input id="tdr-confirm" placeholder="type RESET to enable" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:12px;width:170px" oninput="document.getElementById(\'tdr-reset\').disabled = this.value.trim() !== \'RESET\'" data-testid="tdr-confirm">';
    if (false) html += '<button class="btn btn-primary" id="tdr-reset" style="background:#B91C1C;border-color:#B91C1C" disabled onclick="tdrRun(false)" data-testid="tdr-reset">Reset test data now</button></div>';   // pt.586
    html += '<div id="tdr-result" style="margin-top:10px" data-testid="tdr-result"></div>';
    box.innerHTML = html;
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C" data-testid="tdr-error">'+_tdrEsc(e.message)+'</p>'; }
}
function _tdrBody(dry) {
  return {
    keep_ticket_ids: Array.from(document.querySelectorAll('.tdr-keep-tkt:checked')).map(x => x.value),
    keep_pr_ids: Array.from(document.querySelectorAll('.tdr-keep-pr:checked')).map(x => x.value),
    dry_run: !!dry, confirm: dry ? '' : ((document.getElementById('tdr-confirm')||{}).value || '').trim(),
  };
}
async function tdrRun(dry) {
  const out = document.getElementById('tdr-result'); if (out) out.innerHTML = '<p style="font-size:12px;color:#666">Working…</p>';
  if (!dry && !confirm('This permanently deletes every helpdesk + procurement record that is not ticked. Continue?')) { if (out) out.innerHTML = ''; return; }
  try {
    const res = await fetch(API+'/admin/test-data/reset', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(_tdrBody(dry))});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    const rows = (d.rows||[]).filter(r => r.count > 0);
    let html = '<div style="border:1px solid '+(dry?'#FDE68A':'#A7F3D0')+';background:'+(dry?'#FFFBEB':'#ECFDF5')+';border-radius:8px;padding:10px 12px;font-size:12.5px" data-testid="tdr-'+(dry?'preview':'done')+'">';
    html += '<div style="font-weight:800;margin-bottom:4px">'+(dry ? 'Preview — ' : 'Done — ')+d.total+' record'+(d.total===1?'':'s')+(dry ? ' would be deleted' : ' deleted')+' · keeping '+_tdrEsc((d.kept_tickets||[]).join(', ')||'no tickets')+' and '+_tdrEsc((d.kept_requisitions||[]).map(p=>p.number||p.pr_id).join(', ')||'no PRs')+'</div>';
    html += rows.length ? '<ul style="margin:4px 0 6px 18px;padding:0">'+rows.map(r => '<li>'+_tdrEsc(r.label)+' <b>'+r.count+'</b></li>').join('')+'</ul>' : '<div style="color:#666">Nothing to delete.</div>';
    const ctr = (d.counters||[]).filter(c => c.from !== c.to);
    if (ctr.length) html += '<div style="color:#334155">Counters: '+ctr.map(c => _tdrEsc(c.key)+' '+c.from+' → '+c.to).join(' · ')+'</div>';
    html += '</div>';
    if (out) out.innerHTML = html;
    if (!dry) { const inp = document.getElementById('tdr-confirm'); if (inp) inp.value = ''; setTimeout(loadTestDataReset, 1500); }
  } catch (e) { if (out) out.innerHTML = '<p style="color:#B91C1C;font-size:12.5px" data-testid="tdr-error">'+_tdrEsc(e.message)+'</p>'; }
}

// pt.282 — Infrastructure region check (System Settings card)
async function runRegionCheck(fresh) {
  const out = document.getElementById('region-check-result');
  const btn = document.querySelector('[data-testid="region-check-run"]');
  if (!out) return;
  out.innerHTML = '<p style="color:#0F766E;font-size:13px"><i class="fa fa-spinner fa-spin"></i> Measuring round-trips and streaming speed&hellip;</p>';
  if (btn) btn.disabled = true;
  try {
    const res = await fetch(API + '/admin/region-check' + (fresh ? '?fresh=1' : ''));
    if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + res.status)); }
    const d = await res.json();
    const v = d.verdict || {}, m = d.mongo || {}, b = d.backend || {};
    const col = v.status === 'same_region' ? '#15803d' : (v.status === 'near' ? '#b45309' : '#b91c1c');
    const esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
    const place = [b.city, b.region, b.country].filter(Boolean).join(', ') || 'unknown';
    let h = '<div data-testid="region-check-verdict" style="padding:12px 14px;border-radius:10px;background:' + (v.status === 'same_region' ? '#f0fdf4' : (v.status === 'near' ? '#fffbeb' : '#fef2f2')) + ';border:1px solid ' + col + '33">';
    h += '<div style="font-weight:800;color:' + col + ';font-size:14px">' + esc(v.headline) + '</div>';
    h += '<div style="font-size:12px;color:#374151;margin-top:6px"><b>What to do:</b> ' + esc(v.action) + '</div>';
    if (v.expected_gain) h += '<div style="font-size:12px;color:#374151;margin-top:4px"><b>Expected gain:</b> ' + esc(v.expected_gain) + '</div>';
    h += '</div>';
    h += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-top:12px;font-size:12px">';
    h += '<div style="border:1px solid #e5e7eb;border-radius:8px;padding:10px" data-testid="region-check-backend"><div style="font-weight:700;color:#111827;margin-bottom:6px">Backend (' + esc(d.environment) + ')</div>'
      + '<div>Location: <b>' + esc(place) + '</b></div>'
      + '<div>Render region (guess): <b>' + esc(v.render_region_guess || (b.render_region_env || '—')) + '</b></div>'
      + '<div style="color:#6b7280">Egress IP ' + esc(b.ip || '—') + (b.org ? ' &middot; ' + esc(b.org) : '') + '</div>'
      + (b.render_service ? '<div style="color:#6b7280">Service ' + esc(b.render_service) + '</div>' : '') + '</div>';
    h += '<div style="border:1px solid #e5e7eb;border-radius:8px;padding:10px" data-testid="region-check-mongo"><div style="font-weight:700;color:#111827;margin-bottom:6px">MongoDB Atlas</div>'
      + '<div>Region: <b>' + esc(m.region_city) + '</b> <span style="color:#6b7280">(' + esc(m.region_cloud) + ')</span></div>'
      + '<div>Primary: <span style="color:#6b7280">' + esc(m.host) + '</span></div>'
      + '<div>Round-trip: <b style="color:' + col + '">' + esc(m.rtt_ms) + ' ms</b></div>'
      + '<div>One connection streams: <b>' + esc(m.single_conn_kbps) + ' KB/s</b> &middot; 4 in parallel: <b>' + esc(m.parallel4_kbps) + ' KB/s</b></div>'
      + '<div>Server-side group-by over all rows: <b>' + esc(m.server_side_aggregate_seconds) + ' s</b> ' + (v.db_is_fast ? '<span style="color:#15803d">(database itself is fast)</span>' : '') + '</div>'
      + '<div style="color:#6b7280">sales_invoices: ' + esc((m.sales_invoices_count || 0).toLocaleString()) + ' rows &middot; ' + esc(m.sales_invoices_mb) + ' MB &middot; full stream on one connection &asymp; ' + esc(m.full_stream_estimate_seconds) + ' s</div></div>';
    h += '</div>';
    if (v.suggested_atlas_region) h += '<div style="font-size:12px;color:#374151;margin-top:10px">Suggested new cluster region: <b>' + esc(v.suggested_atlas_region) + '</b>. Runbook: <code>docs/REGION_MIGRATION.md</code> &middot; copier: <code>scripts/migrate_atlas_region.py</code>.</div>';
    h += '<div style="font-size:11px;color:#9ca3af;margin-top:6px">Checked ' + esc(d.checked_at) + (d.cached ? ' (cached — press again for a fresh run)' : '') + '</div>';
    out.innerHTML = h;
  } catch (e) {
    out.innerHTML = '<p style="color:#b91c1c;font-size:13px" data-testid="region-check-error">Region check failed: ' + e.message + '</p>';
  } finally { if (btn) btn.disabled = false; }
}

async function loadGeneralSettings() {
  try {
    const res = await fetch(API+'/settings/general');
    const data = await res.json();
    document.getElementById('gs-company-name').value = data.company_name || 'Nishka Jewellery';
    document.getElementById('gs-currency').value = data.default_currency || 'AED (Dirham)';
    document.getElementById('gs-perf-cap').value = data.performance_cap || 120;
    document.getElementById('gs-rating-scale').value = data.default_rating_scale || 5;
  } catch(e) { console.error('Failed to load general settings:', e); }
}

async function saveGeneralSettings() {
  try {
    const body = {
      company_name: document.getElementById('gs-company-name').value,
      default_currency: document.getElementById('gs-currency').value,
      performance_cap: parseFloat(document.getElementById('gs-perf-cap').value) || 120,
      default_rating_scale: parseInt(document.getElementById('gs-rating-scale').value) || 5
    };
    const res = await fetch(API+'/settings/general', {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if (res.ok) { alert('General settings saved successfully!'); }
    else { const d = await res.json(); alert('Error: '+(d.detail||'Save failed')); }
  } catch(e) { alert('Error saving: '+e.message); }
}

function weightRow(role, key, label, pct, color) {
  return '<div><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><span style="font-weight:500">'+label+'</span><div style="display:flex;align-items:center;gap:4px"><input type="number" id="sw-'+role+'-'+key+'" value="'+pct+'" min="0" max="100" style="width:60px;padding:6px 8px;border:1px solid #F0D4DB;border-radius:6px;font-size:14px;font-weight:600;text-align:right" oninput="updateWeightBar(\''+role+'\',\''+key+'\',this.value)"><span style="color:#999;font-size:13px">%</span></div></div><div style="background:#f0f0f0;border-radius:6px;height:10px;overflow:hidden"><div id="sw-bar-'+role+'-'+key+'" style="width:'+pct+'%;height:100%;background:'+color+';border-radius:6px;transition:width 0.3s"></div></div></div>';
}

function switchWeightTab(role) {
  ['employee','manager','director','cluster_director','zonal_director','hod'].forEach(r => {
    document.getElementById('sw-panel-'+r).style.display = r===role?'block':'none';
    const tab = document.getElementById('sw-tab-'+r);
    tab.className = r===role?'btn btn-primary':'btn btn-outline';
  });
}

function updateWeightBar(role, key, val) {
  const bar = document.getElementById('sw-bar-'+role+'-'+key);
  if(bar) bar.style.width = val+'%';
  // Update total
  const s = parseInt(document.getElementById('sw-'+role+'-self').value)||0;
  const r1 = parseInt(document.getElementById('sw-'+role+'-reviewer_1').value)||0;
  const r2 = parseInt(document.getElementById('sw-'+role+'-reviewer_2').value)||0;
  const total = s+r1+r2;
  const totalEl = document.getElementById('sw-total-'+role);
  if(totalEl) totalEl.innerHTML = '<strong>Total</strong><span style="font-weight:700;color:'+(total===100?'#10B981':'#EF4444')+'">'+total+'%'+(total===100?' (Valid)':' (Must be 100%)')+'</span>';
}

async function saveWeights(role) {
  const s = parseInt(document.getElementById('sw-'+role+'-self').value)||0;
  const r1 = parseInt(document.getElementById('sw-'+role+'-reviewer_1').value)||0;
  const r2 = parseInt(document.getElementById('sw-'+role+'-reviewer_2').value)||0;
  if(s+r1+r2 !== 100) { alert('Weights must sum to 100%. Currently: '+(s+r1+r2)+'%'); return; }
  const body = {}; body[role] = {self:s/100, reviewer_1:r1/100, reviewer_2:r2/100};
  try {
    const res = await fetch(API+'/settings/score-weights',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) alert('Score weights saved successfully!');
    else alert('Error: '+(data.detail||'Failed to save'));
  } catch(e) { alert('Error: '+e.message); }
}

async function resetWeights() {
  if(!confirm('Reset all score weights to defaults?')) return;
  try {
    const res = await fetch(API+'/settings/score-weights/reset',{method:'POST'});
    if(res.ok) { alert('Score weights reset to defaults!'); navigate('settings'); }
    else alert('Error resetting weights');
  } catch(e) { alert('Error: '+e.message); }
}

async function loadDocExpirySettings() {
  try {
    const res = await fetch(API+'/settings/document-expiry');
    const config = await res.json();
    let html = '<table style="width:100%"><tr style="background:#f8f8f8"><th style="padding:10px;text-align:left">Document Type</th><th style="padding:10px;text-align:left">Alert Days Before Expiry</th><th style="padding:10px;text-align:left">Preview</th></tr>';
    Object.keys(config).forEach(key => {
      const item = config[key];
      html += '<tr><td style="padding:10px;font-weight:600">'+item.label+'</td>';
      html += '<td style="padding:10px"><input type="number" id="doc-exp-'+key+'" value="'+item.due_days+'" min="1" max="365" style="width:80px;padding:6px 8px;border:1px solid #F0D4DB;border-radius:6px;font-size:14px;font-weight:600;text-align:right"> days</td>';
      html += '<td style="padding:10px;color:#666;font-size:12px">Alert when expiry is within <strong>'+item.due_days+'</strong> days</td></tr>';
    });
    html += '</table>';
    html += '<div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end">';
    html += '<button class="btn btn-outline" onclick="resetDocExpirySettings()">Reset to Defaults</button>';
    html += '<button class="btn btn-primary" onclick="saveDocExpirySettings()">Save Expiry Settings</button></div>';
    document.getElementById('doc-expiry-fields').innerHTML = html;
  } catch(e) { document.getElementById('doc-expiry-fields').innerHTML = '<p style="color:red">Error loading: '+e.message+'</p>'; }
}

async function saveDocExpirySettings() {
  const keys = ['passport','emirates_id','visa','labour_card','insurance'];
  const labels = {'passport':'Passport','emirates_id':'Emirates ID','visa':'Visa','labour_card':'Labour Card','insurance':'Medical Insurance'};
  const config = {};
  keys.forEach(k => {
    const el = document.getElementById('doc-exp-'+k);
    if(el) config[k] = {label: labels[k], due_days: parseInt(el.value) || 60};
  });
  try {
    const res = await fetch(API+'/settings/document-expiry',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(config)});
    if(res.ok) { alert('Document expiry settings saved!'); loadDocExpirySettings(); }
    else alert('Error saving settings');
  } catch(e) { alert('Error: '+e.message); }
}

async function resetDocExpirySettings() {
  if(!confirm('Reset document expiry settings to defaults?')) return;
  try {
    const res = await fetch(API+'/settings/document-expiry/reset',{method:'POST'});
    if(res.ok) { alert('Document expiry settings reset!'); loadDocExpirySettings(); }
    else alert('Error resetting settings');
  } catch(e) { alert('Error: '+e.message); }
}


async function loadLockoutSettings() {
  try {
    const res = await fetch(API+'/settings/lockout');
    const config = await res.json();
    let html = '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Max Failed Attempts</label>';
    html += '<input type="number" id="lockout-max-attempts" value="'+config.max_attempts+'" min="1" max="20" style="width:100%;padding:8px;border:1px solid #FCA5A5;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">Lock account after this many failed attempts</span></div>';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Lockout Time Window (hours)</label>';
    html += '<input type="number" id="lockout-window-hours" value="'+config.lockout_window_hours+'" min="1" max="72" style="width:100%;padding:8px;border:1px solid #FCA5A5;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">Failed attempts are counted within this window</span></div>';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Security Alert Threshold</label>';
    html += '<input type="number" id="lockout-alert-threshold" value="'+config.security_alert_threshold+'" min="1" max="50" style="width:100%;padding:8px;border:1px solid #FCA5A5;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">Show on dashboard when fails exceed this</span></div>';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Auto-Unlock After (hours, 0=disabled)</label>';
    html += '<input type="number" id="lockout-auto-unlock" value="'+(config.auto_unlock_hours||0)+'" min="0" max="72" style="width:100%;padding:8px;border:1px solid #FCA5A5;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">0 = manual unlock only by admin</span></div>';
    html += '</div>';
    // pt.249 — Impersonation auto-lock (identity gate) rule
    const imp = config.impersonation_lock_enabled !== false;
    html += '<div data-testid="impersonation-lock-section" style="margin-top:18px;padding:14px;border:1px solid #FDBA74;background:#FFF7ED;border-radius:10px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">';
    html += '<div><b style="color:#9A3412"><i class="fas fa-user-secret" style="margin-right:6px"></i>Impersonation Auto-Lock</b><div style="font-size:12px;color:#9A3412">When someone keeps sending requests as another user (blocked by the session gate), lock the account for a while, sign them out everywhere and notify HR. SuperAdmin accounts are never auto-locked.</div></div>';
    html += '<label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#9A3412;cursor:pointer"><input type="checkbox" id="lockout-imp-enabled" data-testid="lockout-imp-enabled" '+(imp?'checked':'')+' style="width:18px;height:18px"> Enabled</label>';
    html += '</div>';
    html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin-top:12px">';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Blocked attempts to trigger</label>';
    html += '<input type="number" id="lockout-imp-attempts" data-testid="lockout-imp-attempts" value="'+(config.impersonation_max_attempts||10)+'" min="3" max="100" style="width:100%;padding:8px;border:1px solid #FDBA74;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">3 – 100 · default 10</span></div>';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Within (minutes)</label>';
    html += '<input type="number" id="lockout-imp-window" data-testid="lockout-imp-window" value="'+(config.impersonation_window_minutes||60)+'" min="5" max="1440" style="width:100%;padding:8px;border:1px solid #FDBA74;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">5 – 1440 · default 60</span></div>';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Lock for (minutes)</label>';
    html += '<input type="number" id="lockout-imp-lock" data-testid="lockout-imp-lock" value="'+(config.impersonation_lock_minutes||30)+'" min="5" max="1440" style="width:100%;padding:8px;border:1px solid #FDBA74;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">5 – 1440 · default 30 · HR can unlock earlier</span></div>';
    html += '</div></div>';
    html += '<div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end">';
    html += '<button class="btn btn-primary" onclick="saveLockoutSettings()" data-testid="lockout-save-btn">Save Lockout Settings</button></div>';
    document.getElementById('lockout-fields').innerHTML = html;
  } catch(e) { document.getElementById('lockout-fields').innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function saveLockoutSettings() {
  const config = {
    max_attempts: parseInt(document.getElementById('lockout-max-attempts').value) || 3,
    lockout_window_hours: parseInt(document.getElementById('lockout-window-hours').value) || 1,
    security_alert_threshold: parseInt(document.getElementById('lockout-alert-threshold').value) || 5,
    auto_unlock_hours: parseInt(document.getElementById('lockout-auto-unlock').value) || 0,
    impersonation_lock_enabled: !!(document.getElementById('lockout-imp-enabled')||{}).checked,
    impersonation_max_attempts: parseInt((document.getElementById('lockout-imp-attempts')||{}).value) || 10,
    impersonation_window_minutes: parseInt((document.getElementById('lockout-imp-window')||{}).value) || 60,
    impersonation_lock_minutes: parseInt((document.getElementById('lockout-imp-lock')||{}).value) || 30
  };
  try {
    const res = await fetch(API+'/settings/lockout',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(config)});
    if(res.ok) { alert('Lockout settings saved!'); loadLockoutSettings(); }
    else { const d = await res.json().catch(()=>({})); alert(d.detail || 'Error saving settings'); }
  } catch(e) { alert('Error: '+e.message); }
}

async function loadPasswordPolicy() {
  try {
    const res = await fetch(API+'/settings/password-policy');
    const cfg = await res.json();
    const on = !!cfg.enforce_dob_change;
    let html = '<div style="display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap">';
    html += '<div style="flex:1;min-width:220px"><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Force staff off their birthday default at login</label>';
    html += '<span style="font-size:11px;color:#999">Detected automatically on login. Staff still using their DOB password must set a new strong one before continuing.</span></div>';
    html += '<label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer"><input type="checkbox" id="pp-enforce" '+(on?'checked':'')+' style="width:18px;height:18px" data-testid="pp-enforce-toggle"><span id="pp-enforce-label" style="font-weight:700;color:'+(on?'#16A34A':'#DC2626')+'">'+(on?'ON — enforced':'OFF — not enforced')+'</span></label>';
    html += '</div>';
    // pt.528 — one-time "set your own password": always on the admin portal; the app follows this switch (turn on after the store release)
    var ff = !!cfg.force_first_change_app;
    html += '<div style="margin-top:16px;padding-top:14px;border-top:1px dashed #e5e7eb;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap" data-testid="pp-first-change-block">';
    html += '<div style="flex:1;min-width:220px"><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Everyone sets their own password once — in the app</label>';
    html += '<span style="font-size:11px;color:#999">Admin portal: always on (password + WhatsApp code, then a new password the first time). App: turn this on once the new app is published on Play Store / App Store. People who already set their own password and QA test accounts are not asked.</span></div>';
    html += '<label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer"><input type="checkbox" id="pp-first-app" '+(ff?'checked':'')+' style="width:18px;height:18px" data-testid="pp-first-app-toggle"><span style="font-weight:700;color:'+(ff?'#16A34A':'#DC2626')+'" data-testid="pp-first-app-label">'+(ff?'ON in the app':'OFF in the app')+'</span></label>';
    html += '</div>';
    // pt.322 — go-live plan: banner for DOB-default users from N days before, auto switch-on at 00:00 UAE on the date
    var gl = cfg.go_live_date || '';
    var glDdmm = gl ? (gl.slice(8,10)+'/'+gl.slice(5,7)+'/'+gl.slice(0,4)) : '';
    html += '<div style="margin-top:16px;padding-top:14px;border-top:1px dashed #e5e7eb" data-testid="pp-golive-block">';
    html += '<label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Go-live date for the new password rule</label>';
    html += '<span style="display:block;font-size:11px;color:#999;margin-bottom:8px">Staff still using their birthday password see a banner in the app from <strong>'+(cfg.banner_days||7)+' days before</strong> ("set your own password"). Leave blank for no banner.</span>';
    html += '<div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">';
    html += '<input type="date" id="pp-golive" value="'+gl+'" style="padding:8px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="pp-golive-date">';
    html += '<label style="font-size:12px;color:#555">Banner from <input type="number" id="pp-banner-days" min="1" max="60" value="'+(cfg.banner_days||7)+'" style="width:56px;padding:6px;border:1px solid #ddd;border-radius:6px" data-testid="pp-banner-days"> days before</label>';
    html += '<label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer;font-size:12.5px"><input type="checkbox" id="pp-auto" '+(cfg.auto_enable!==false?'checked':'')+' style="width:16px;height:16px" data-testid="pp-auto-enable"> Switch ON automatically at 00:00 UAE on that date</label>';
    html += '</div>';
    if (gl) html += '<p style="font-size:11.5px;color:#0369a1;margin-top:8px" data-testid="pp-golive-summary">Plan: banner from '+(function(){var d=new Date(gl+'T00:00:00');d.setDate(d.getDate()-(cfg.banner_days||7));return d.getDate().toString().padStart(2,'0')+'/'+(d.getMonth()+1).toString().padStart(2,'0')+'/'+d.getFullYear();})()+' · '+(cfg.auto_enable!==false?'rule switches ON by itself on '+glDdmm:'you switch the rule ON yourself on or after '+glDdmm)+(cfg.auto_enabled_at?' · switched on automatically':'')+'</p>';
    html += '</div>';
    if (cfg.updated_by) html += '<p style="font-size:11px;color:#999;margin-top:10px" data-testid="pp-updated-by">Last changed by '+cfg.updated_by+'</p>';
    html += '<div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end"><button class="btn btn-primary" onclick="savePasswordPolicy()" data-testid="pp-save-btn">Save Password Policy</button></div>';
    document.getElementById('password-policy-fields').innerHTML = html;
    var cb = document.getElementById('pp-enforce');
    if (cb) cb.addEventListener('change', function(){ var l=document.getElementById('pp-enforce-label'); if(l){ l.textContent = cb.checked?'ON — enforced':'OFF — not enforced'; l.style.color = cb.checked?'#16A34A':'#DC2626'; } });
  } catch(e) { document.getElementById('password-policy-fields').innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function savePasswordPolicy() {
  var enforce = !!document.getElementById('pp-enforce').checked;
  var by = (typeof currentUser !== 'undefined' && currentUser) ? (currentUser.employee_id || '') : '';
  var glEl = document.getElementById('pp-golive'), bdEl = document.getElementById('pp-banner-days'), autoEl = document.getElementById('pp-auto');
  try {
    const res = await fetch(API+'/settings/password-policy',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({enforce_dob_change:enforce, requested_by:by,
      go_live_date: glEl ? glEl.value : null, banner_days: bdEl ? parseInt(bdEl.value)||7 : 7, auto_enable: autoEl ? !!autoEl.checked : true,
      force_first_change_app: !!(document.getElementById('pp-first-app') || {}).checked})});
    if(res.ok) { alert('Password policy saved!'); loadPasswordPolicy(); }
    else { const d = await res.json(); alert('Error: '+((d.detail && d.detail.message)||d.detail||'Save failed — only SuperAdmin or HR can change this.')); }
  } catch(e) { alert('Error: '+e.message); }
}


async function loadSessionSettings() {
  try {
    const res = await fetch(API+'/auth/session-policy');
    const cfg = await res.json();
    const mins = parseInt(cfg.idle_timeout_minutes) || 60;
    let html = '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:end">';
    html += '<div><label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px">Idle Auto-Logout (minutes)</label>';
    html += '<input type="number" id="session-idle-minutes" value="'+mins+'" min="1" max="1440" style="width:100%;padding:8px;border:1px solid #C4B5FD;border-radius:6px;font-size:14px;font-weight:600">';
    html += '<span style="font-size:11px;color:#999">Users are signed out after this many minutes of no activity (1–1440)</span></div>';
    html += '<div style="text-align:right"><button class="btn btn-primary" onclick="saveSessionSettings()">Save Idle Timeout</button></div>';
    html += '</div>';
    html += '<div style="margin-top:18px;padding-top:14px;border-top:1px dashed #DDD6FE">';
    html += '<label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px;color:#B91C1C">Force all users to re-login</label>';
    html += '<p style="font-size:12px;color:#666;margin:0 0 10px">Immediately signs out EVERY user on their next check (within ~1 minute). Use this after a company-wide password reset.</p>';
    html += '<button class="btn" style="background:#DC2626;color:#fff" onclick="forceLogoutAll()">Force Logout All Users</button></div>';
    html += '<div style="margin-top:14px;padding-top:14px;border-top:1px dashed #DDD6FE">';
    html += '<label style="display:block;font-weight:600;margin-bottom:4px;font-size:13px;color:#0EA5E9">Push app update to everyone</label>';
    html += '<p style="font-size:12px;color:#666;margin:0 0 10px">After deploying a new version, tap this to make every open app hard-reload onto the latest build and log in again (within ~1 minute). New deploys are also detected automatically.</p>';
    html += '<button class="btn" style="background:#0EA5E9;color:#fff" onclick="pushAppUpdate()" data-testid="push-app-update-btn"><i class="fas fa-rotate" style="margin-right:6px"></i>Push App Update to Everyone</button></div>';
    document.getElementById('session-fields').innerHTML = html;
  } catch(e) { document.getElementById('session-fields').innerHTML = '<p style="color:red">Error: '+e.message+'</p>'; }
}

async function saveSessionSettings() {
  const mins = parseInt(document.getElementById('session-idle-minutes').value) || 60;
  if(mins < 1 || mins > 1440) { alert('Idle timeout must be between 1 and 1440 minutes.'); return; }
  try {
    const res = await fetch(API+'/auth/session-policy',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({requested_by: currentUser.employee_id, idle_timeout_minutes: mins})});
    if(res.ok) { alert('Idle auto-logout set to '+mins+' minutes. This applies on each device\'s next check — nobody is logged out now.'); loadSessionSettings(); }
    else { const d = await res.json(); alert('Error: '+(d.detail||'Save failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function forceLogoutAll() {
  if(!confirm('Force EVERY user (including yourself) to log in again? This applies within ~1 minute on all devices.')) return;
  try {
    const res = await fetch(API+'/auth/force-logout-all',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({requested_by: currentUser.employee_id})});
    if(res.ok) { alert('All users will be required to log in again on their next check.'); }
    else { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function pushAppUpdate() {
  if(!confirm('Push the latest app version to everyone? Every open app will hard-reload to the newest version and users must log in again (within ~1 minute).')) return;
  try {
    const res = await fetch(API+'/auth/push-app-update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({requested_by: currentUser.employee_id, force_relogin:true})});
    if(res.ok) { alert('App update pushed. All open apps will reload to the latest version and re-login shortly.'); }
    else { const d = await res.json(); alert('Error: '+(d.detail||'Failed — only admins can push an app update.')); }
  } catch(e) { alert('Error: '+e.message); }
}



// Upload helpers
function dl(type) {
  const branch = window._uploadBranch || '';
  let url = API+'/excel/template/'+type;
  if(branch) url += '?branch_id='+encodeURIComponent(branch);
  window.open(url,'_blank');
}

function filePick(prefix) {
  const input = document.getElementById(prefix+'-file');
  const drop = document.getElementById(prefix+'-drop');
  const btn = document.getElementById(prefix+'-btn');
  if(input.files.length) { drop.textContent='Selected: '+input.files[0].name; drop.classList.add('has-file'); btn.disabled=false; }
}

async function loadTargetsLastUpload() {
  // pill under the Upload Targets card so directors don't lose context
  // after a page refresh. User asked (15/05/2026): "after I come back
  // again it's not showing when was last updated."
  const el = document.getElementById('t-last-upload');
  if (!el) return;
  try {
    const r = await fetch(API + '/excel-upload/targets-last-upload');
    if (!r.ok) return;
    const d = await r.json();
    if (!d || !d.latest) {
      el.innerHTML = '<em style="color:#94a3b8">No targets uploaded yet for this database.</em>';
      return;
    }
    const L = d.latest;
    const when = L.updated_at_gst || (window.fmtDateTime ? fmtDateTime(L.updated_at) : L.updated_at);
    const branches = (L.branches || []).join(', ') || '—';
    const by = L.uploader_label ? ` by ${L.uploader_label}` : '';
    el.innerHTML =
      `<span style="display:inline-flex;gap:6px;align-items:center;padding:4px 10px;border-radius:999px;background:#dcfce7;color:#166534;font-weight:600">` +
      `Last update: ${L.month_label} ${L.year} · ${L.rows_in_batch} rows</span> ` +
      `<span style="margin-left:8px;color:#475569">${when} (${L.updated_ago})${by}</span><br>` +
      `<em style="color:#64748b">Branches: ${branches}</em>`;
  } catch (e) {
    // Silent — pill is optional, not a blocking widget.
  }
}

// ---- Admin: target data hygiene ----
// Both endpoints below are POST-idempotent. Safe to re-run on production.
async function runTargetCleanup() {
  const out = document.getElementById('target-admin-result');
  if (!confirm('Delete all ghost test rows (TEST*, E2E*, FOO*, emp_id 999/998/9001/888) from employee_sales_targets? Safe to re-run.')) return;
  if (out) out.innerHTML = '<span style="color:#64748b">Running cleanup…</span>';
  try {
    const actor = (window.user && window.user.employee_id) || 'superadmin';
    const r = await fetch(`${API}/excel-upload/admin/cleanup-target-ghosts?confirm=YES&actor=${encodeURIComponent(actor)}`, { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
    const samp = (d.deleted_sample || []).map(s => `${s.employee_name || '?'} (${s.branch || '-'})`).join(', ');
    if (out) out.innerHTML =
      `<span style="color:#15803d;font-weight:600">✓ Cleanup complete.</span> ` +
      `Deleted <b>${d.deleted}</b> ghost rows` + (samp ? ` — ${samp}` : '') + `. ` +
      `Normalized <b>${d.naive_timestamps_normalized}</b> naive timestamps.`;
    if (typeof loadTargetsLastUpload === 'function') loadTargetsLastUpload();
  } catch (e) {
    if (out) out.innerHTML = `<span style="color:#b91c1c">✗ ${e.message}</span>`;
  }
}

async function runTargetBackfill() {
  const out = document.getElementById('target-admin-result');
  if (!confirm('Backfill missing employee_id values in employee_sales_targets by looking up users? Safe to re-run.')) return;
  if (out) out.innerHTML = '<span style="color:#64748b">Running backfill…</span>';
  try {
    const actor = (window.user && window.user.employee_id) || 'superadmin';
    const r = await fetch(`${API}/excel-upload/admin/backfill-target-emp-ids?confirm=YES&actor=${encodeURIComponent(actor)}`, { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
    const unmatched = (d.unmatched_sample || []).slice(0, 6).map(s => `${s.employee_name} (${s.branch})`).join(', ');
    if (out) out.innerHTML =
      `<span style="color:#15803d;font-weight:600">✓ Backfill complete.</span> ` +
      `Matched <b>${d.backfilled_exact}</b> exact, <b>${d.backfilled_fuzzy}</b> fuzzy. ` +
      `<b>${d.unmatched_count}</b> remain unmatched` + (unmatched ? ` (e.g. ${unmatched})` : '') +
      `<br><em style="color:#64748b">${d.note || ''}</em>`;
  } catch (e) {
    if (out) out.innerHTML = `<span style="color:#b91c1c">✗ ${e.message}</span>`;
  }
}

async function runMetalColorFix() {
  const out = document.getElementById('target-admin-result');
  if (!confirm('Blank out numeric Metal Color values (e.g. 1504.64) left by a mis-mapped upload? Aggregations already bucket these as UNKNOWN; this cleans raw line-item / export views too. Safe to re-run.')) return;
  if (out) out.innerHTML = '<span style="color:#64748b">Fixing numeric Metal Color…</span>';
  try {
    const actor = (window.user && window.user.employee_id) || 'superadmin';
    const r = await fetch(`${API}/excel-upload/admin/fix-numeric-metal-color?confirm=YES&actor=${encodeURIComponent(actor)}`, { method: 'POST' });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
    if (out) out.innerHTML =
      `<span style="color:#15803d;font-weight:600">✓ Metal Color cleaned.</span> ` +
      `Cleared <b>${d.cleared}</b> of ${d.matched} numeric values. ` +
      `<b>${d.distinct_valid_colours}</b> valid colours remain` +
      (d.remaining_numeric ? ` · <span style="color:#b45309">${d.remaining_numeric} still numeric</span>` : '') + `.`;
  } catch (e) {
    if (out) out.innerHTML = `<span style="color:#b91c1c">✗ ${e.message}</span>`;
  }
}


async function upload(type, prefix) {
  const input = document.getElementById(prefix+'-file');
  const month = document.getElementById(prefix+'-month').value;
  const year = document.getElementById(prefix+'-year').value;
  const result = document.getElementById(prefix+'-result');
  const btn = document.getElementById(prefix+'-btn');
  const branch = window._uploadBranch || '';
  if(!input.files.length) return;
  const btnLabel = btn.textContent;
  btn.disabled=true; btn.innerHTML='<span class="loading"></span> Uploading...';
  const file = input.files[0];
  const fd = new FormData(); fd.append('file', file);
  try {
    // Auto-detect the "Nishka Branch Wise Target" multi-sheet Excel and
    // route to the dashboard-aware endpoint. The legacy single-sheet
    // template (employee_id, branch_id, category, target_amount) writes to
    // the `sales_targets` collection which the dashboards DO NOT read —
    // that's the silent-failure path the user complained about
    // ("uploaded but not reflecting").
    let url, isNishka = false;
    if (type === 'targets' && /branch.*wise|nishka.*target|target.*branch/i.test(file.name)) {
      url = API + '/excel/upload-nishka-targets';
      isNishka = true;
    } else {
      const ep = type==='attendance'?'upload-attendance':'upload-'+type;
      url = API+'/excel/'+ep+'?month='+month+'&year='+year;
      if(branch) url += '&branch_id='+encodeURIComponent(branch);
    }
    let res, data;
    if (type === 'targets' && window.tulUploadWithPreview) {
      // pt.540 — show every store's old vs new yearly / YTD / MTD first; save only on "Save these targets"
      btn.innerHTML = '<span class="loading"></span> Preparing preview...';
      const out = await tulUploadWithPreview(url, fd, {
        title: 'Check the new targets before saving',
        file: file.name, onSaving: () => { btn.innerHTML = '<span class="loading"></span> Saving...'; },
      });
      if (out.cancelled) {
        result.className = 'result show error'; result.textContent = 'Cancelled — nothing was saved.';
        btn.disabled = false; btn.textContent = btnLabel; return;
      }
      res = out.res; data = out.data;
    } else {
      res = await fetch(url,{method:'POST',body:fd});
      data = await res.json();
    }
    result.className='result show '+(res.ok?'success':'error');
    if (!res.ok) {
      result.textContent='Error: '+(data.detail||data.message||'Upload failed');
    } else if (isNishka || data.sheets_processed) {
      // Rich feedback for the Nishka multi-sheet format — the user explicitly
      // asked: "it should show right it has been uploaded or something like
      // that". Tells them exactly what was parsed so they can verify.
      const sheets = (data.sheets_processed || []).length;
      const skipped = (data.sheets_skipped || []).length;
      const annual = data.annual_upserts || 0;
      const monthly = data.monthly_upserts || 0;
      const errors = (data.errors || []).length;
      const upd = data.stores_updated || [], notIn = data.stores_not_in_file || [];   // pt.541
      let msg = `✔ Saved${upd.length ? ' — monthly targets updated for ' + upd.join(', ') : ''} · ${sheets} sheet(s) · ${annual} annual rows · ${monthly} monthly rows`;
      if (skipped) msg += ` · ${skipped} sheet(s) skipped`;
      if (errors) msg += ` · ${errors} warning(s)`;
      msg += `. Targets now visible on the Sales Dashboard.`;
      if (notIn.length) msg += `\nNot in this file — their current targets are kept: ${notIn.join(', ')}`;
      if ((data.helper_columns_ignored || []).length) msg += `\nExtra columns skipped (not stores, nothing wrong): ${data.helper_columns_ignored.join(', ')}`;
      result.style.whiteSpace = 'pre-line';
      const warns = data.warnings || [];  // pt.486 — e.g. "AL QUOZ has a yearly total but no monthly block"
      if (warns.length) { msg += '\n⚠ ' + warns.join('\n⚠ '); result.className = 'result show error'; result.style.whiteSpace = 'pre-line'; }
      result.textContent = msg;
      if (type === 'targets') loadTargetsLastUpload();
    } else {
      result.textContent='Success: '+(data.message||'Done');
      if (type === 'targets') loadTargetsLastUpload();
    }
  } catch(e) { result.className='result show error'; result.textContent='Error: '+e.message; }
  btn.disabled=false; btn.textContent=btnLabel;
}

async function uploadSalespersonTargets() {
  const input = document.getElementById('sgt-file');
  const month = document.getElementById('sgt-month').value;
  const year = document.getElementById('sgt-year').value;
  const result = document.getElementById('sgt-result');
  const btn = document.getElementById('sgt-btn');
  if(!input.files.length) return;
  btn.disabled=true; btn.innerHTML='<span class="loading"></span> Uploading...';
  const fd = new FormData(); fd.append('file', input.files[0]);
  try {
    const url = API+'/sales-dashboard/targets/employee/upload?month='+month+'&year='+year;
    btn.innerHTML='<span class="loading"></span> Preparing preview...';
    const out = await tulUploadWithPreview(url, fd, {   // pt.540 — preview old vs new per store first
      title: 'Check the new salesperson targets before saving', file: input.files[0].name,
      onSaving: () => { btn.innerHTML = '<span class="loading"></span> Saving...'; },
    });
    if (out.cancelled) {
      result.className='result show error'; result.textContent='Cancelled — nothing was saved.';
      btn.disabled=false; btn.textContent='Upload Salesperson Targets'; return;
    }
    const res = out.res, data = out.data;
    if(res.ok) {
      let msg = `${data.rows_processed||0} rows processed (inserted: ${data.inserted||0}, updated: ${data.updated||0}, audit: ${data.audit_entries||0})`;
      if(data.errors && data.errors.length) msg += ' | Errors: '+data.errors.slice(0,5).join('; ');
      result.className='result show success';
      result.textContent='Success: '+msg;
      // pt.406 — name check: rows spelled differently on bills (auto-mapped by employee code) / rows linked to nobody
      const warns = data.warnings || [];
      const nc = data.name_check || {};
      if (warns.length) {
        const _e = (v) => String(v ?? '').replace(/[&<>"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
        const unmatched = warns.filter(w => w.kind === 'unmatched');
        const mism = warns.filter(w => w.kind === 'pos_mismatch');
        let h = '<div data-testid="sgt-name-warnings" style="margin-top:10px;text-align:left;font-size:12px;line-height:1.5">';
        h += '<div style="font-weight:700;color:#1E293B;margin-bottom:4px">Name check · '+(nc.mapped||0)+' row(s) linked to an employee code';
        if (mism.length) h += ' · <span style="color:#B45309">'+mism.length+' spelled differently on bills (auto-mapped)</span>';
        if (unmatched.length) h += ' · <span style="color:#B91C1C">'+unmatched.length+' not linked to any employee</span>';
        h += '</div>';
        unmatched.slice(0, 10).forEach(w => { h += '<div data-testid="sgt-name-warn-unmatched" style="color:#B91C1C">✗ '+_e(w.message)+'</div>'; });
        mism.slice(0, 10).forEach(w => { h += '<div data-testid="sgt-name-warn-pos" style="color:#92400E">⚠ '+_e(w.message)+'</div>'; });
        const more = warns.length - Math.min(unmatched.length, 10) - Math.min(mism.length, 10);
        if (more > 0) h += '<div style="color:#64748B">… '+more+' more</div>';
        h += '</div>';
        result.innerHTML = '<div>'+_e('Success: '+msg)+'</div>' + h;
      }
    } else {
      result.className='result show error';
      result.textContent='Error: '+(data.detail||data.message||'Upload failed');
    }
  } catch(e) { result.className='result show error'; result.textContent='Error: '+e.message; }
  btn.disabled=false; btn.textContent='Upload Salesperson Targets';
}

function dlSalespersonTargets() {
  const branch = window._uploadBranch || '';
  const month = document.getElementById('sgt-month').value;
  const year = document.getElementById('sgt-year').value;
  let url = API+'/sales-dashboard/targets/employee/template?year='+year+'&month='+month;
  if(branch) url += '&branch='+encodeURIComponent(branch);
  window.open(url, '_blank');
}

function dlSalespersonTargetsCopyLast() {
  // Pre-fill the destination month's template with last month's
  // target_amount + gp_target_amount values. Saves admins from re-typing
  // 90+ rows when month-over-month targets barely change.
  // Handles January correctly (rolls back to December of previous year).
  const branch = window._uploadBranch || '';
  const month = parseInt(document.getElementById('sgt-month').value, 10);
  const year = parseInt(document.getElementById('sgt-year').value, 10);
  if (!month || !year) { alert('Please enter Month and Year first.'); return; }
  let srcMonth = month - 1;
  let srcYear = year;
  if (srcMonth < 1) { srcMonth = 12; srcYear = year - 1; }
  let url = API+'/sales-dashboard/targets/employee/template'
          + '?year='+year+'&month='+month
          + '&copy_from_year='+srcYear+'&copy_from_month='+srcMonth;
  if(branch) url += '&branch='+encodeURIComponent(branch);
  window.open(url, '_blank');
}

async function uploadGoldSales() {
  const input = document.getElementById('gs-file');
  const month = document.getElementById('gs-month').value;
  const year = document.getElementById('gs-year').value;
  const result = document.getElementById('gs-result');
  const btn = document.getElementById('gs-btn');
  const branch = window._uploadBranch || '';
  if(!input.files.length) return;
  btn.disabled=true; btn.innerHTML='<span class="loading"></span> Uploading...';
  const fd = new FormData();
  fd.append('file', input.files[0]);
  fd.append('month', month);
  fd.append('year', year);
  if(branch) fd.append('branch', branch);
  try {
    const url = API+'/excel/analyze-gold-sales';
    const res = await fetch(url, {method:'POST', body:fd});
    const data = await res.json();
    if(res.ok) {
      const rows = (data.upserted ?? data.rows_processed ?? data.count ?? 0);
      result.className='result show success';
      result.textContent='Success: '+rows+' Gold-Sales row(s) saved for '+(branch||'all branches')+' · '+month+'/'+year;
    } else {
      result.className='result show error';
      result.textContent='Error: '+(data.detail||data.message||'Upload failed');
    }
  } catch(e) { result.className='result show error'; result.textContent='Error: '+e.message; }
  btn.disabled=false; btn.textContent='Upload Gold Sales';
}

// pt.382 — Scheme Installment Report (POS export) → /scheme-enrolments/upload (same importer as the app)
// pt.599 — the file is checked first (newest paid date, saved-as-of date, counts); nothing is saved until Save report
async function uploadSchemeReport() {
  const input = document.getElementById('sch-file');
  const result = document.getElementById('sch-result');
  const btn = document.getElementById('sch-btn');
  if (!input.files.length) return;
  btn.disabled = true; btn.innerHTML = '<span class="loading"></span> Checking...';
  const fd = new FormData();
  fd.append('file', input.files[0]);
  try {
    const eid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
    const res = await fetch(API + '/scheme-enrolments/upload?preview=true&uploaded_by=' + encodeURIComponent(eid), { method: 'POST', body: fd });
    const d = await res.json();
    if (res.ok && d.preview) {
      result.className = 'result show'; result.innerHTML = schemeCheckHtml(d, '_schSave()', '_schCancel()', 'sch-check');
      btn.textContent = 'Checked — Save or Cancel below';
      return;
    }
    result.className = 'result show error'; result.textContent = 'Error: ' + (d.detail || d.message || 'Could not read the file');
  } catch (e) { result.className = 'result show error'; result.textContent = 'Error: ' + e.message; }
  _schCancel(true);
}

function _schCancel(keepResult) {
  const r = document.getElementById('sch-result'); if (r && !keepResult) { r.className = 'result'; r.innerHTML = ''; }
  const btn = document.getElementById('sch-btn'); if (btn) { btn.disabled = false; btn.textContent = 'Upload Installment Report'; }
  const input = document.getElementById('sch-file'); if (input) input.value = '';
  const drop = document.getElementById('sch-drop'); if (drop) { drop.textContent = 'Click to select the Installment Report Excel'; drop.classList.remove('has-file'); }
}

async function _schSave() {
  const input = document.getElementById('sch-file');
  const result = document.getElementById('sch-result');
  const btn = document.getElementById('sch-btn');
  if (!input.files.length) return;
  btn.disabled = true; btn.innerHTML = '<span class="loading"></span> Saving...';
  result.className = 'result show'; result.textContent = 'Saving the report…';
  const fd = new FormData();
  fd.append('file', input.files[0]);
  try {
    const eid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
    const res = await fetch(API + '/scheme-enrolments/upload?uploaded_by=' + encodeURIComponent(eid), { method: 'POST', body: fd });
    const d = await res.json();
    if (res.ok && d.success) {
      const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '');
      let txt = 'Success: ' + d.rows + ' rows · added ' + d.added + ' · updated ' + d.updated + ' · pending ' + d.pending + ' · fund withdraw ' + d.withdrawn
        + (d.closed ? ' · fund transfer (closed) ' + d.closed : '') + (d.completed ? ' · completed ' + d.completed : '') + (d.overdue_pos ? ' · overdue (POS) ' + d.overdue_pos : '')
        + (d.joining_from ? ' · joined ' + fmtD(d.joining_from) + ' → ' + fmtD(d.joining_to) : '')
        + ' · overdue now ' + (d.overdue || 0) + (d.overdue_three_months_plus ? ' (' + d.overdue_three_months_plus + ' unpaid 3+ months)' : '');
      if (d.unmatched && d.unmatched.length) txt += ' · ⚠ ' + d.unmatched.length + ' seller name(s) not linked: ' + d.unmatched.slice(0, 5).map(u => u.name).join(', ') + (d.unmatched.length > 5 ? '…' : '') + ' — fix in Salesperson Linking and re-upload';
      if (d.filtered_export && d.warning) txt = '⚠ ' + d.warning + ' — ' + txt;  // pt.486 — Overdue-only export
      if (d.queued) txt += ' · ⏳ large report: ' + (d.changed + d.added) + ' changed rows are still being written in the background (about ' + (d.eta_seconds || 60) + ' s) — the "Last upload" line below updates when done';
      result.className = 'result show ' + (d.filtered_export ? 'error' : 'success'); result.textContent = txt;
      loadSchemeLastUpload();
    } else {
      result.className = 'result show error'; result.textContent = 'Error: ' + (d.detail || d.message || 'Upload failed');
    }
  } catch (e) { result.className = 'result show error'; result.textContent = 'Error: ' + e.message; }
  btn.disabled = false; btn.textContent = 'Upload Installment Report';
  input.value = ''; const drop = document.getElementById('sch-drop'); if (drop) { drop.textContent = 'Click to select the Installment Report Excel'; drop.classList.remove('has-file'); }
}

async function loadSchemeLastUpload() {
  const el = document.getElementById('sch-last-upload');
  if (!el) return;
  try {
    const eid = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
    const res = await fetch(API + '/scheme-enrolments/batches?employee_id=' + encodeURIComponent(eid) + '&limit=3');
    if (!res.ok) return;
    const d = await res.json();
    const b = (d.batches || [])[0];
    if (!b) { el.textContent = 'No report uploaded yet.'; return; }
    const when = b.uploaded_at ? new Date(b.uploaded_at) : null;
    const fmtD = (s) => (s ? s.split('-').reverse().join('/') : '');
    el.innerHTML = '<b>Last upload:</b> ' + (b.filename || '') + ' · ' + (when ? when.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '')
      + ' by ' + (b.uploaded_by || '') + ' · ' + b.rows + ' rows (' + b.added + ' new, ' + b.updated + ' refreshed) · report as of ' + fmtD(b.report_as_of)
      + ((b.unmatched || []).length ? ' · <span style="color:#B45309">' + b.unmatched.length + ' seller(s) not linked</span>' : '');
  } catch (e) { /* ignore */ }
}


function _empEsc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }
function _empMode() { const r = document.querySelector('input[name="emp-mode"]:checked'); return r ? r.value : 'add_missing'; }
function empModeChanged() { const r = document.getElementById('emp-result'); if (r) { r.className = 'result'; r.innerHTML = ''; } }

async function downloadStaffTemplate() {
  try {
    const r = await fetch(API + '/excel/employee-template.xlsx');
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Download failed');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob());
    a.download = 'Nishka_staff_sheet.xlsx';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (e) { alert(e.message); }
}

function _empList(title, tid, rows, render, color) {
  if (!rows.length) return '';
  return '<details data-testid="' + tid + '" ' + (rows.length <= 15 ? 'open' : '') + ' style="margin-top:8px"><summary style="cursor:pointer;font-weight:700;color:' + color + '">' + title + ' (' + rows.length + ')</summary>'
    + '<table style="width:100%;font-size:12px;margin-top:4px">' + rows.map(render).join('') + '</table></details>';
}

function _empPreviewHtml(d) {
  const st = r => _empEsc(r.branch_id || '—');
  let h = '<div data-testid="emp-import-summary" style="font-weight:700;margin-bottom:4px">' + (d.preview ? 'Check before saving: ' : '<i class="fas fa-check"></i> Saved: ') + _empEsc(d.message) + '</div>';
  h += _empList(d.preview ? 'New staff to add' : 'New staff added', 'emp-import-new', d.new_staff || [],
    r => '<tr data-testid="emp-new-' + _empEsc(r.employee_id) + '"><td style="padding:3px 6px;font-weight:700">' + _empEsc(r.employee_id) + '</td><td>' + _empEsc(r.name) + '</td><td>' + st(r) + '</td><td style="color:#666">' + _empEsc(r.designation || '') + '</td></tr>', '#166534');
  h += _empList(d.preview ? 'Existing staff to update' : 'Existing staff updated', 'emp-import-updated', d.updated_staff || [],
    r => '<tr data-testid="emp-upd-' + _empEsc(r.employee_id) + '"><td style="padding:3px 6px;font-weight:700;vertical-align:top">' + _empEsc(r.employee_id) + '</td><td style="vertical-align:top">' + _empEsc(r.name) + (r.matched_by !== 'Employee ID' ? '<div style="color:#666;font-weight:400">matched by ' + _empEsc(r.matched_by) + ' (file ID ' + _empEsc(r.file_id) + ')</div>' : '') + '</td><td>'
      + r.changes.map(c => '<div>' + _empEsc(c.field) + ': <span style="color:#9CA3AF;text-decoration:line-through">' + _empEsc(c.old == null || c.old === '' ? '—' : c.old) + '</span> → <b>' + _empEsc(c.new) + '</b></div>').join('') + '</td></tr>', '#1D4ED8');
  h += _empList('Already in the app — not changed', 'emp-import-existing', d.existing_staff || [],
    r => '<tr><td style="padding:3px 6px;font-weight:700">' + _empEsc(r.employee_id) + '</td><td>' + _empEsc(r.name) + '</td><td>' + st(r) + '</td><td style="color:#666">' + (r.matched_by !== 'Employee ID' ? 'matched by ' + _empEsc(r.matched_by) + ' (file ID ' + _empEsc(r.file_id) + ')' : '') + '</td></tr>', '#6B7280');
  if (d.unchanged) h += '<div data-testid="emp-import-unchanged" style="color:#6B7280;margin-top:6px">' + d.unchanged + ' existing staff already match the file.</div>';
  if ((d.errors || []).length) h += '<div data-testid="emp-import-errors" style="margin-top:8px;color:#B91C1C;font-size:12.5px">' + d.errors.map(_empEsc).join('<br>') + '</div>';
  if ((d.unknown_branches || []).length) {
    h += '<div data-testid="emp-import-unknown-branches" style="margin-top:8px;padding:8px 10px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:6px;color:#92400E;font-size:12.5px"><b>Branch spellings that are not a store:</b> ' + d.unknown_branches.map(_empEsc).join(', ') + '. ' + _empEsc(d.unknown_branches_hint || '') + ' <a href="#" onclick="navigate(\'branches\');return false" style="color:#1d4ed8">Open Branch Management</a></div>';
  }
  if (d.preview) {
    const n = d.created + d.updated;
    h += '<div style="display:flex;gap:8px;margin-top:10px">' + (n ? '<button class="btn btn-primary" style="background:#7C3AED" data-testid="emp-import-save" onclick="uploadEmployees(true)">Save — ' + (d.created ? 'add ' + d.created + ' staff' : '') + (d.created && d.updated ? ' and ' : '') + (d.updated ? 'update ' + d.updated : '') + '</button>' : '<span data-testid="emp-import-nothing" style="color:#166534;font-weight:700">Nothing to save — everyone in the file is already in the app.</span>')
      + '<button class="btn" style="background:#fff;color:#374151;border:1px solid #D1D5DB" data-testid="emp-import-cancel" onclick="empModeChanged()">Cancel</button></div>';
  }
  return h;
}

async function uploadEmployees(save) {
  const input = document.getElementById('emp-file');
  const pwd = document.getElementById('emp-password').value;
  const defPwd = document.getElementById('emp-default-pwd').value || 'test123';
  const result = document.getElementById('emp-result');
  const btn = document.getElementById('emp-btn');
  if(!input.files.length) return;
  btn.disabled=true; btn.innerHTML='<span class="loading"></span> ' + (save ? 'Saving...' : 'Reading the file...');
  const fd = new FormData();
  fd.append('file', input.files[0]);
  try {
    let url = API+'/excel/upload-employees?default_password='+encodeURIComponent(defPwd)+'&mode='+_empMode()+'&preview='+(save ? 'false' : 'true');
    if(pwd) url += '&file_password='+encodeURIComponent(pwd);
    const res = await fetch(url, {method:'POST', body:fd});
    const data = await res.json();
    if(res.ok) {
      result.className='result show success';
      result.innerHTML=_empPreviewHtml(data);
    } else {
      result.className='result show error';
      result.textContent='Error: '+(typeof data.detail === 'string' ? data.detail : (data.message||'Upload failed'));
    }
  } catch(e) { result.className='result show error'; result.textContent='Error: '+e.message; }
  btn.disabled=false; btn.innerHTML='Check file';
}

async function loadConsolidated() {
  const div=document.getElementById('consolidated-data');
  div.innerHTML='<p style="text-align:center;padding:20px;color:#999">Loading all submissions...</p>';
  try {
    const res = await fetch(API+'/reports/consolidated');
    const data = await res.json();
    if(!data.length) { div.innerHTML='<p style="text-align:center;padding:20px;color:#999">No submissions found</p>'; return; }
    const statusColor = s => ({approved:'#4CAF50',pending_director_review:'#FF9800',pending_manager_review:'#2196F3',pending_coo_review:'#9C27B0',submitted:'#FF9800'}[s]||'#999');
    let html='<div style="overflow-x:auto"><table><tr><th>#</th><th>Employee</th><th>Branch</th><th>Form</th><th>Self Score</th><th>Manager Score</th><th>Director Score</th><th>Final Score</th><th>Status</th></tr>';
    data.forEach((r,i) => {
      const st = r.status.replace(/_/g,' ').toUpperCase();
      html += '<tr><td>'+(i+1)+'</td><td><strong>'+r.employee_name+'</strong><br><span style="font-size:11px;color:#999">'+r.employee_id+'</span></td><td>'+
        (r.branch_id||'-')+'</td><td>'+r.form_title+'</td><td style="text-align:center;font-weight:bold">'+(r.self_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#FF9800">'+(r.manager_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#2196F3">'+(r.director_score??'-')+'</td><td style="text-align:center;font-weight:bold;color:#C04365">'+(r.final_score??'-')+'</td><td><span style="background:'+statusColor(r.status)+';color:#fff;padding:2px 8px;border-radius:4px;font-size:11px">'+st+'</span></td></tr>';
    });
    html += '</table></div><p style="margin-top:8px;font-size:12px;color:#999">'+data.length+' submissions</p>';
    div.innerHTML=html;
  } catch(e) { div.innerHTML='<p style="color:red">Error: '+e.message+'</p>'; }
}


async function loadReport() {
  const type=document.getElementById('r-type').value;
  const month=document.getElementById('r-month').value;
  const year=document.getElementById('r-year').value;
  const div=document.getElementById('report-data');
  div.innerHTML='<p style="text-align:center;padding:20px;color:#999">Loading...</p>';
  try {
    const res = await fetch(API+'/excel/uploaded-data?data_type='+type+'&month='+month+'&year='+year);
    const data = await res.json();
    if(!data.length) { div.innerHTML='<p style="text-align:center;padding:20px;color:#999">No data found</p>'; return; }
    const keys=Object.keys(data[0]).filter(k=>k!=='updated_at');
    let html='<div style="overflow-x:auto"><table><tr>';
    keys.forEach(k=>html+='<th>'+k.replace(/_/g,' ').toUpperCase()+'</th>');
    html+='</tr>';
    data.forEach(r=>{html+='<tr>';keys.forEach(k=>html+='<td>'+(r[k]??'-')+'</td>');html+='</tr>';});
    html+='</table></div><p style="margin-top:8px;font-size:12px;color:#999">'+data.length+' rows</p>';
    div.innerHTML=html;
  } catch(e) { div.innerHTML='<p style="color:red">Error: '+e.message+'</p>'; }
}



async function loadSigninSecurity() {
  const box = document.getElementById('signin-security-fields');
  if (!box) return;
  try {
    const r = await fetch(API + '/signin-security');
    const c = await r.json();
    if (!r.ok) { box.innerHTML = '<p style="color:#999">' + (c.detail || 'Not available') + '</p>'; return; }
    const dis = c.can_edit ? '' : ' disabled';
    const row = 'display:flex;gap:10px;align-items:center;font-size:13px;margin:8px 0';
    box.innerHTML =
      '<p style="font-size:12px;color:#6b7280;margin:0 0 10px">The admin portal always asks for a 6-digit code after the password. In the app, the people chosen below get the code too; Face ID phones and “trusted” computers are asked once every few days.</p>'
      + '<div style="' + row + '"><b style="min-width:190px">Send the code by</b><label><input type="checkbox" id="ss-wa" data-testid="ss-wa"' + (c.code_whatsapp ? ' checked' : '') + dis + '> WhatsApp</label>'
      + '<label><input type="checkbox" id="ss-mail" data-testid="ss-mail"' + (c.code_email ? ' checked' : '') + dis + '> E-mail</label><span style="font-size:11px;color:#999">(the ways a code may go out)</span></div>'
      + '<div style="' + row + '"><b style="min-width:190px"></b><label><input type="checkbox" id="ss-mail-first" data-testid="ss-mail-first"' + (c.code_email_first !== false ? ' checked' : '') + dis + '> E-mail only — WhatsApp just for people with no e-mail on their profile</label><span style="font-size:11px;color:#999">(unticked = the code goes to both at once; also used for the OTP sign-in and “Forgot password”)</span></div>'
      + (c.no_email ? '<div data-testid="ss-no-email" style="margin:-2px 0 10px 200px;font-size:12.5px;color:#92400E"><b>' + c.no_email + '</b> active staff ' + (c.no_email === 1 ? 'has' : 'have')
        + ' no e-mail on file — their codes still go by WhatsApp. <a href="#" data-testid="ss-no-email-link" onclick="window._ppGoNoEmail=true;navigate(\'password-progress\');return false" style="color:#C04365;font-weight:700">Show the list →</a></div>' : '')
      + '<div style="' + row + '"><b style="min-width:190px">In the app, ask the code from</b><select id="ss-scope" data-testid="ss-scope" style="padding:6px 8px;border:1px solid #d1d5db;border-radius:6px"' + dis + '>'
      + '<option value="portal"' + (c.app_code_scope !== 'admins' ? ' selected' : '') + '>Everyone who can open the admin portal</option>'
      + '<option value="admins"' + (c.app_code_scope === 'admins' ? ' selected' : '') + '>Only HR, IT, Super Admin and 007</option></select></div>'
      + '<div style="' + row + '"><b style="min-width:190px">Trusted computer / Face ID phone</b>asks the code again every <input id="ss-days" data-testid="ss-days" type="number" min="1" max="30" value="' + (c.trust_days || 7) + '" style="width:60px;padding:5px;border:1px solid #d1d5db;border-radius:6px"' + dis + '> days</div>'
      + '<div style="' + row + '"><b style="min-width:190px">App: “No code on this device”</b>skips the code on that phone / browser for <input id="ss-app-days" data-testid="ss-app-days" type="number" min="1" max="30" value="' + (c.app_trust_days || 1) + '" style="width:60px;padding:5px;border:1px solid #d1d5db;border-radius:6px"' + dis + '> day(s) — the password is still asked</div>'
      + (c.can_edit ? '<button class="btn" data-testid="ss-save" onclick="saveSigninSecurity()" style="background:#C04365;color:#fff;font-weight:700;margin-top:6px">Save sign-in settings</button>' : '<p style="font-size:11.5px;color:#999">Only 007 / Super Admin can change these.</p>');
  } catch (e) { box.innerHTML = '<p style="color:red">Error: ' + e.message + '</p>'; }
}

async function saveSigninSecurity() {
  const body = { code_whatsapp: document.getElementById('ss-wa').checked, code_email: document.getElementById('ss-mail').checked, code_email_first: document.getElementById('ss-mail-first').checked,
                 app_code_scope: document.getElementById('ss-scope').value, trust_days: parseInt(document.getElementById('ss-days').value, 10) || 7,
                 app_trust_days: parseInt(document.getElementById('ss-app-days').value, 10) || 1 };
  const r = await fetch(API + '/signin-security', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) { alert(d.detail || 'Could not save'); return; }
  alert('Sign-in settings saved');
  loadSigninSecurity();
}
