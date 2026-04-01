// ============ LEAVE ACCRUAL RUN PAGE ============

async function renderLeaveAccrualRun(c) {
  const now = new Date();
  let html = '<div class="page-header"><h2>Leave Accrual Run</h2></div>';

  html += '<div class="card">';
  html += '<h3>Run Monthly Leave Accrual</h3>';
  html += '<p style="color:#666;font-size:13px;margin-bottom:12px">Calculate and credit leave balances for all employees. Idempotent - won\'t double-credit for the same month.</p>';
  html += '<div class="form-row">';
  html += '<div class="form-group" style="flex:0 0 120px"><label>Month</label><select id="accrual-month">';
  for(let m=1;m<=12;m++) {
    const mn=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1];
    html += '<option value="'+m+'"'+(m===now.getMonth()+1?' selected':'')+'>'+mn+'</option>';
  }
  html += '</select></div>';
  html += '<div class="form-group" style="flex:0 0 100px"><label>Year</label><input type="number" id="accrual-year" value="'+now.getFullYear()+'" min="2024" max="2030"></div>';
  html += '<div style="align-self:end"><button class="btn btn-primary" onclick="runAccrual()">Run Accrual</button></div>';
  html += '</div>';
  html += '<div class="result" id="accrual-result"></div></div>';

  let logs = [];
  try { const res = await fetch(API+'/leave-accrual/log?year='+now.getFullYear()); logs = await res.json(); } catch(e) {}

  html += '<div class="card"><h3>Accrual History</h3>';
  if(logs.length === 0) { html += '<p style="color:#999">No accrual runs yet.</p>'; }
  else {
    html += '<table><tr><th>Employee</th><th>Name</th><th>Month</th><th>Days</th><th>Accruals</th><th>Bonus</th><th>By</th><th>Date</th></tr>';
    logs.slice(0,50).forEach(l => {
      const accrStr = (l.accruals||[]).map(a => a.leave_type+': '+a.earned_days+'d').join(', ');
      html += '<tr><td>'+l.employee_id+'</td><td>'+l.employee_name+'</td><td>'+l.month+'/'+l.year+'</td><td>'+l.working_days+'</td><td style="font-size:12px">'+accrStr+'</td><td>'+(l.direct_shift_bonus||0)+'</td><td>'+l.triggered_by+'</td><td style="font-size:11px">'+new Date(l.created_at).toLocaleString()+'</td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

async function runAccrual() {
  const month = parseInt(document.getElementById('accrual-month').value);
  const year = parseInt(document.getElementById('accrual-year').value);
  const el = document.getElementById('accrual-result');
  el.textContent = 'Running...'; el.className = 'result show';
  try {
    const res = await fetch(API+'/leave-accrual/run-monthly?target_month='+month+'&target_year='+year+'&triggered_by='+currentUser.employee_id, {method:'POST'});
    const data = await res.json();
    if(res.ok) { el.textContent = data.message+' | Processed: '+data.processed+' | Skipped: '+data.skipped; el.className = 'result success show'; setTimeout(()=>renderLeaveAccrualRun(document.getElementById('content')), 1000); }
    else { el.textContent = data.detail || 'Error'; el.className = 'result error show'; }
  } catch(e) { el.textContent = 'Error: '+e.message; el.className = 'result error show'; }
}


// ============ PAYROLL SETTINGS PAGE ============

async function renderPayrollSettings(c) {
  let settings = {};
  try { const r = await fetch(API+'/payroll/settings'); settings = await r.json(); } catch(e) {}

  let html = '<div class="page-header"><h2>Payroll Settings</h2></div>';
  html += '<div class="card"><h3>General Settings</h3>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Overtime Rate (multiplier)</label><input type="number" id="ps-ot-rate" value="'+(settings.overtime_rate||1.5)+'" step="0.25" min="1"></div>';
  html += '<div class="form-group"><label>Holiday Pay Rate (multiplier)</label><input type="number" id="ps-hol-rate" value="'+(settings.holiday_pay_rate||2)+'" step="0.25" min="1"></div>';
  html += '</div><div class="form-row">';
  html += '<div class="form-group"><label>Working Days / Month</label><input type="number" id="ps-work-days" value="'+(settings.working_days_per_month||30)+'" min="20" max="31"></div>';
  html += '<div class="form-group"><label>Currency</label><input type="text" id="ps-currency" value="'+(settings.currency||'AED')+'"></div>';
  html += '</div>';
  html += '<button class="btn btn-primary" onclick="savePayrollSettings()" style="margin-top:8px">Save Settings</button>';
  html += '<div class="result" id="ps-result"></div></div>';

  const comps = settings.default_components || [];
  html += '<div class="card"><h3>Salary Components</h3>';
  html += '<div class="form-row" style="margin-bottom:12px">';
  html += '<div class="form-group"><label>New Component</label><input type="text" id="ps-new-comp" placeholder="e.g. Food Allowance"></div>';
  html += '<div class="form-group"><label>Type</label><select id="ps-comp-type"><option value="earning">Earning</option><option value="deduction">Deduction</option></select></div>';
  html += '<div style="align-self:end"><button class="btn btn-primary btn-sm" onclick="addPayrollComponent()">Add</button></div></div>';
  html += '<table><tr><th>Component</th><th>Type</th><th>Default</th><th>Actions</th></tr>';
  comps.forEach(comp => {
    html += '<tr><td><strong>'+comp.name+'</strong></td><td style="text-transform:capitalize">'+comp.type+'</td><td>'+(comp.is_default?'Yes':'No')+'</td>';
    html += '<td>'+(comp.is_default?'<span style="color:#999;font-size:11px">System</span>':'<button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="removePayrollComponent(\''+comp.name+'\')">Remove</button>')+'</td></tr>';
  });
  html += '</table></div>';
  c.innerHTML = html;
}

async function savePayrollSettings() {
  const body = { overtime_rate: parseFloat(document.getElementById('ps-ot-rate').value), holiday_pay_rate: parseFloat(document.getElementById('ps-hol-rate').value), working_days_per_month: parseInt(document.getElementById('ps-work-days').value), currency: document.getElementById('ps-currency').value };
  try { const r = await fetch(API+'/payroll/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if(r.ok){ const el=document.getElementById('ps-result'); el.textContent='Settings saved!'; el.className='result success show'; } } catch(e) { alert('Error: '+e.message); }
}

async function addPayrollComponent() {
  const name = document.getElementById('ps-new-comp').value.trim();
  if(!name) return alert('Enter component name');
  try { const r = await fetch(API+'/payroll/settings/components',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,component_type:document.getElementById('ps-comp-type').value,is_default:false})}); if(r.ok) renderPayrollSettings(document.getElementById('content')); else { const d = await r.json(); alert(d.detail||'Error'); } } catch(e) { alert('Error: '+e.message); }
}

async function removePayrollComponent(name) {
  if(!confirm('Remove "'+name+'"?')) return;
  try { const r = await fetch(API+'/payroll/settings/components/'+encodeURIComponent(name),{method:'DELETE'}); if(r.ok) renderPayrollSettings(document.getElementById('content')); } catch(e) { alert('Error: '+e.message); }
}


// ============ SALARY GRADES PAGE ============
let _grades = [];

async function renderSalaryGrades(c) {
  try { const r = await fetch(API+'/payroll/grades'); _grades = await r.json(); } catch(e) { _grades=[]; }
  let settings = {};
  try { const r = await fetch(API+'/payroll/settings'); settings = await r.json(); } catch(e) {}
  const compList = (settings.default_components||[]).filter(c=>c.type==='earning');

  let html = '<div class="page-header"><h2>Salary Grades</h2><div class="actions"><button class="btn btn-primary" onclick="showGradeForm()">+ Add Grade</button></div></div>';
  html += '<div class="card" id="grade-form-card" style="display:none">';
  html += '<h3 id="grade-form-title">Add Salary Grade</h3><input type="hidden" id="grade-edit-id">';
  html += '<div class="form-row"><div class="form-group"><label>Grade Name</label><input type="text" id="grade-name" placeholder="e.g. GRADE A"></div><div class="form-group"><label>Description</label><input type="text" id="grade-desc" placeholder="Optional"></div></div>';
  html += '<h4 style="margin-top:12px">Component Ranges</h4><div id="grade-comp-rows">';
  compList.forEach(comp=>{
    html += '<div class="form-row" data-comp="'+comp.name+'"><div class="form-group"><label>'+comp.name+'</label></div><div class="form-group"><label>Min</label><input type="number" class="comp-min" value="0" min="0"></div><div class="form-group"><label>Max</label><input type="number" class="comp-max" value="0" min="0"></div><div class="form-group"><label>Default</label><input type="number" class="comp-default" value="0" min="0"></div></div>';
  });
  html += '</div><div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveGrade()">Save</button><button class="btn btn-outline" onclick="hideGradeForm()">Cancel</button></div><div class="result" id="grade-result"></div></div>';

  html += '<div class="card"><h3>All Grades ('+_grades.length+')</h3>';
  if(_grades.length===0){html+='<p style="color:#999">No grades yet.</p>';}
  else{
    html += '<table><tr><th>ID</th><th>Name</th><th>Components</th><th>Status</th><th>Actions</th></tr>';
    _grades.forEach(g=>{
      const compStr=(g.components||[]).map(c=>c.name+': '+c.min+'-'+c.max+' (def:'+c.default+')').join('<br>');
      const badge=g.is_active?'<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">Active</span>':'<span style="color:#C62828;background:#FFEBEE;padding:2px 8px;border-radius:4px;font-size:11px">Inactive</span>';
      html += '<tr><td style="font-size:11px;color:#999">'+g.grade_id+'</td><td><strong>'+g.name+'</strong><br><span style="font-size:11px;color:#999">'+(g.description||'')+'</span></td><td style="font-size:12px">'+compStr+'</td><td>'+badge+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editGrade(\''+g.grade_id+'\')">Edit</button> <button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="deleteGrade(\''+g.grade_id+'\')">Delete</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showGradeForm(ed){document.getElementById('grade-form-card').style.display='block';document.getElementById('grade-form-title').textContent=ed?'Edit Grade':'Add Salary Grade';document.getElementById('grade-edit-id').value=ed?ed.grade_id:'';document.getElementById('grade-name').value=ed?ed.name:'';document.getElementById('grade-desc').value=ed?(ed.description||''):'';if(ed){document.querySelectorAll('#grade-comp-rows .form-row').forEach(row=>{const cn=row.dataset.comp;const ec=(ed.components||[]).find(c=>c.name===cn);if(ec){row.querySelector('.comp-min').value=ec.min||0;row.querySelector('.comp-max').value=ec.max||0;row.querySelector('.comp-default').value=ec.default||0;}});}}
function hideGradeForm(){document.getElementById('grade-form-card').style.display='none';}
function editGrade(gid){const g=_grades.find(x=>x.grade_id===gid);if(g)showGradeForm(g);}

async function saveGrade(){
  const editId=document.getElementById('grade-edit-id').value;
  const comps=[];document.querySelectorAll('#grade-comp-rows .form-row').forEach(row=>{comps.push({name:row.dataset.comp,min:parseFloat(row.querySelector('.comp-min').value)||0,max:parseFloat(row.querySelector('.comp-max').value)||0,default:parseFloat(row.querySelector('.comp-default').value)||0});});
  const body={name:document.getElementById('grade-name').value,description:document.getElementById('grade-desc').value||null,components:comps,is_active:true};
  try{const url=editId?API+'/payroll/grades/'+editId:API+'/payroll/grades';const r=await fetch(url,{method:editId?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(r.ok){hideGradeForm();renderSalaryGrades(document.getElementById('content'));}else{const d=await r.json();document.getElementById('grade-result').textContent=d.detail||'Error';}}catch(e){alert('Error: '+e.message);}
}
async function deleteGrade(gid){if(!confirm('Delete?'))return;try{await fetch(API+'/payroll/grades/'+gid,{method:'DELETE'});renderSalaryGrades(document.getElementById('content'));}catch(e){alert('Error');}}


// ============ EMPLOYEE SALARY PAGE ============
let _empSalaries=[]; let _allGrades=[];

async function renderEmployeeSalary(c) {
  try{const r=await fetch(API+'/payroll/employee-salary');_empSalaries=await r.json();}catch(e){_empSalaries=[];}
  try{const r=await fetch(API+'/payroll/grades?is_active=true');_allGrades=await r.json();}catch(e){_allGrades=[];}
  let settings={};try{const r=await fetch(API+'/payroll/settings');settings=await r.json();}catch(e){}
  const currency=settings.currency||'AED';
  const compList=(settings.default_components||[]).filter(c=>c.type==='earning');

  let html = '<div class="page-header"><h2>Employee Salary</h2><div class="actions"><button class="btn btn-primary" onclick="showSalaryForm()">+ Assign Salary</button></div></div>';
  html += '<div class="card" id="salary-form-card" style="display:none"><h3>Assign / Update Salary</h3>';
  html += '<div class="form-row"><div class="form-group"><label>Employee ID</label><input type="text" id="sal-emp-id" placeholder="e.g. 019"></div>';
  html += '<div class="form-group"><label>Grade (Optional)</label><select id="sal-grade" onchange="onGradeSelect()"><option value="">-- No Grade --</option>';
  _allGrades.forEach(g=>{html+='<option value="'+g.grade_id+'">'+g.name+'</option>';});
  html += '</select></div><div class="form-group"><label>Effective From</label><input type="date" id="sal-effective" value="'+new Date().toISOString().slice(0,10)+'"></div></div>';
  html += '<h4>Components ('+currency+')</h4><div id="sal-comp-rows">';
  compList.forEach(comp=>{html+='<div class="form-row" data-comp="'+comp.name+'"><div class="form-group" style="flex:2"><label>'+comp.name+'</label></div><div class="form-group"><input type="number" class="sal-amount" value="0" min="0"></div></div>';});
  html += '</div><div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveSalary()">Save</button><button class="btn btn-outline" onclick="hideSalaryForm()">Cancel</button></div><div class="result" id="sal-result"></div></div>';

  html += '<div class="card"><h3>Assigned Salaries ('+_empSalaries.length+')</h3>';
  if(_empSalaries.length===0){html+='<p style="color:#999">No salaries assigned.</p>';}
  else{
    html += '<table><tr><th>Emp ID</th><th>Name</th><th>Designation</th><th>Branch</th><th>Grade</th><th>Gross ('+currency+')</th><th>Components</th><th>Actions</th></tr>';
    _empSalaries.forEach(s=>{
      const compStr=(s.components||[]).map(c=>c.name+': '+Number(c.amount).toLocaleString()).join(', ');
      const gn=_allGrades.find(g=>g.grade_id===s.grade_id)?.name||'-';
      html += '<tr><td><strong>'+s.employee_id+'</strong></td><td>'+(s.employee_name||'')+'</td><td>'+(s.designation||'')+'</td><td>'+(s.branch_id||'')+'</td><td>'+gn+'</td><td style="font-weight:700">'+Number(s.gross_salary).toLocaleString()+'</td><td style="font-size:12px">'+compStr+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editSalary(\''+s.employee_id+'\')">Edit</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showSalaryForm(){document.getElementById('salary-form-card').style.display='block';}
function hideSalaryForm(){document.getElementById('salary-form-card').style.display='none';}
function onGradeSelect(){const gid=document.getElementById('sal-grade').value;if(!gid)return;const grade=_allGrades.find(g=>g.grade_id===gid);if(!grade)return;document.querySelectorAll('#sal-comp-rows .form-row').forEach(row=>{const cn=row.dataset.comp;const gc=(grade.components||[]).find(c=>c.name===cn);if(gc)row.querySelector('.sal-amount').value=gc.default||0;});}
function editSalary(empId){const s=_empSalaries.find(x=>x.employee_id===empId);if(!s)return;showSalaryForm();document.getElementById('sal-emp-id').value=s.employee_id;document.getElementById('sal-grade').value=s.grade_id||'';document.getElementById('sal-effective').value=s.effective_from||new Date().toISOString().slice(0,10);document.querySelectorAll('#sal-comp-rows .form-row').forEach(row=>{const cn=row.dataset.comp;const sc=(s.components||[]).find(c=>c.name===cn);if(sc)row.querySelector('.sal-amount').value=sc.amount||0;});}

async function saveSalary(){
  const comps=[];document.querySelectorAll('#sal-comp-rows .form-row').forEach(row=>{comps.push({name:row.dataset.comp,amount:parseFloat(row.querySelector('.sal-amount').value)||0});});
  const body={employee_id:document.getElementById('sal-emp-id').value,grade_id:document.getElementById('sal-grade').value||null,components:comps,effective_from:document.getElementById('sal-effective').value,assigned_by:currentUser.employee_id};
  try{const r=await fetch(API+'/payroll/employee-salary',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(r.ok){hideSalaryForm();renderEmployeeSalary(document.getElementById('content'));}else{const d=await r.json();document.getElementById('sal-result').textContent=d.detail||'Error';}}catch(e){alert('Error: '+e.message);}
}


// ============ ADVANCES PAGE ============

async function renderAdvances(c) {
  let advances=[];try{const r=await fetch(API+'/payroll/advances');advances=await r.json();}catch(e){}
  const active=advances.filter(a=>a.status==='active');
  const totalOut=active.reduce((s,a)=>s+(a.remaining_balance||0),0);

  let html = '<div class="page-header"><h2>Advances / Loans</h2><div class="actions"><button class="btn btn-primary" onclick="showAdvanceForm()">+ New Advance</button></div></div>';
  html += '<div class="card" id="advance-form-card" style="display:none"><h3>Record New Advance</h3>';
  html += '<div class="form-row"><div class="form-group"><label>Employee ID</label><input type="text" id="adv-emp-id" placeholder="e.g. 019"></div><div class="form-group"><label>Amount (AED)</label><input type="number" id="adv-amount" min="0" value="0"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Monthly Installment</label><input type="number" id="adv-installment" min="0" value="0"></div><div class="form-group"><label>Reason</label><input type="text" id="adv-reason"></div></div>';
  html += '<div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveAdvance()">Save</button><button class="btn btn-outline" onclick="hideAdvanceForm()">Cancel</button></div></div>';

  html += '<div class="card" style="display:flex;gap:24px"><div><span style="font-size:12px;color:#999">Active</span><div style="font-size:22px;font-weight:700;color:#1a365d">'+active.length+'</div></div>';
  html += '<div><span style="font-size:12px;color:#999">Outstanding</span><div style="font-size:22px;font-weight:700;color:#C62828">AED '+totalOut.toLocaleString()+'</div></div></div>';

  html += '<div class="card"><h3>All Advances ('+advances.length+')</h3>';
  if(advances.length===0){html+='<p style="color:#999">No advances.</p>';}
  else{
    html += '<table><tr><th>ID</th><th>Employee</th><th>Amount</th><th>Monthly</th><th>Paid</th><th>Remaining</th><th>Status</th><th>Actions</th></tr>';
    advances.forEach(a=>{
      const sb=a.status==='active'?'<span style="color:#E65100;background:#FFF3E0;padding:2px 8px;border-radius:4px;font-size:11px">Active</span>':'<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">Paid</span>';
      html += '<tr><td style="font-size:11px;color:#999">'+a.advance_id+'</td><td><strong>'+a.employee_id+'</strong> '+(a.employee_name||'')+'</td><td>'+Number(a.amount).toLocaleString()+'</td><td>'+Number(a.monthly_installment).toLocaleString()+'</td><td style="color:#2E7D32">'+Number(a.total_paid).toLocaleString()+'</td><td style="color:#C62828;font-weight:700">'+Number(a.remaining_balance).toLocaleString()+'</td><td>'+sb+'</td>';
      html += '<td>'+(a.status==='active'?'<button class="btn btn-outline btn-sm" onclick="recordAdvPayment(\''+a.advance_id+'\','+a.monthly_installment+')">Pay</button>':'')+'</td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showAdvanceForm(){document.getElementById('advance-form-card').style.display='block';}
function hideAdvanceForm(){document.getElementById('advance-form-card').style.display='none';}

async function saveAdvance(){
  const body={employee_id:document.getElementById('adv-emp-id').value,amount:parseFloat(document.getElementById('adv-amount').value)||0,monthly_installment:parseFloat(document.getElementById('adv-installment').value)||0,reason:document.getElementById('adv-reason').value||null,approved_by:currentUser.employee_id};
  try{const r=await fetch(API+'/payroll/advances',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(r.ok){hideAdvanceForm();renderAdvances(document.getElementById('content'));}else{const d=await r.json();alert(d.detail||'Error');}}catch(e){alert('Error: '+e.message);}
}

async function recordAdvPayment(advId, defAmt){
  const amt=prompt('Payment amount (AED):',defAmt);if(!amt)return;
  try{const r=await fetch(API+'/payroll/advances/payment',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({advance_id:advId,amount:parseFloat(amt),paid_by:currentUser.employee_id,note:'Manual'})});if(r.ok)renderAdvances(document.getElementById('content'));else{const d=await r.json();alert(d.detail||'Error');}}catch(e){alert('Error');}
}


// ============ PAYROLL PROCESSING PAGE ============

async function renderPayrollProcess(c) {
  const now=new Date();
  let runs=[];try{const r=await fetch(API+'/payroll/runs?year='+now.getFullYear());runs=await r.json();}catch(e){}

  let html = '<div class="page-header"><h2>Payroll Processing</h2></div>';
  html += '<div class="card"><h3>Generate Payroll</h3>';
  html += '<p style="color:#666;font-size:13px;margin-bottom:12px">Auto-calculates salary, overtime, holiday pay, and deductions for all employees.</p>';
  html += '<div class="form-row"><div class="form-group" style="flex:0 0 120px"><label>Month</label><select id="pay-month">';
  for(let m=1;m<=12;m++){const mn=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1];html+='<option value="'+m+'"'+(m===now.getMonth()+1?' selected':'')+'>'+mn+'</option>';}
  html += '</select></div><div class="form-group" style="flex:0 0 100px"><label>Year</label><input type="number" id="pay-year" value="'+now.getFullYear()+'" min="2024"></div>';
  html += '<div style="align-self:end"><button class="btn btn-primary" onclick="generatePayroll()">Generate</button></div></div>';
  html += '<div class="result" id="pay-gen-result"></div></div>';

  html += '<div class="card"><h3>Payroll Runs ('+now.getFullYear()+')</h3>';
  if(runs.length===0){html+='<p style="color:#999">No runs yet.</p>';}
  else{
    html += '<table><tr><th>Run</th><th>Month</th><th>Employees</th><th>Gross</th><th>Deductions</th><th>Net Pay</th><th>Status</th><th>Actions</th></tr>';
    runs.forEach(r=>{
      const mn=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][r.month-1];
      let sb='';
      switch(r.status){case 'draft':sb='<span style="color:#E65100;background:#FFF3E0;padding:2px 8px;border-radius:4px;font-size:11px">Draft</span>';break;case 'finance_approved':sb='<span style="color:#1565C0;background:#E3F2FD;padding:2px 8px;border-radius:4px;font-size:11px">Finance OK</span>';break;case 'coo_approved':sb='<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">COO Approved</span>';break;case 'rejected':sb='<span style="color:#C62828;background:#FFEBEE;padding:2px 8px;border-radius:4px;font-size:11px">Rejected</span>';break;}
      let act='';
      if(r.status==='draft')act='<button class="btn btn-sm" style="background:#E3F2FD;color:#1565C0" onclick="payrollAction(\''+r.run_id+'\',\'finance_approve\')">Finance Approve</button> ';
      if(r.status==='finance_approved')act='<button class="btn btn-sm" style="background:#E8F5E9;color:#2E7D32" onclick="payrollAction(\''+r.run_id+'\',\'coo_approve\')">COO Approve</button> ';
      act+='<button class="btn btn-outline btn-sm" onclick="viewPayslips(\''+r.run_id+'\')">Payslips</button>';
      html += '<tr><td style="font-size:11px">'+r.run_id+'</td><td><strong>'+mn+' '+r.year+'</strong></td><td>'+r.employee_count+'</td><td>'+r.currency+' '+Number(r.total_gross).toLocaleString()+'</td><td style="color:#C62828">'+Number(r.total_deductions).toLocaleString()+'</td><td style="font-weight:700;color:#2E7D32">'+r.currency+' '+Number(r.total_net).toLocaleString()+'</td><td>'+sb+'</td><td>'+act+'</td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

async function generatePayroll(){
  const el=document.getElementById('pay-gen-result');el.textContent='Generating...';el.className='result show';
  try{const r=await fetch(API+'/payroll/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({month:parseInt(document.getElementById('pay-month').value),year:parseInt(document.getElementById('pay-year').value),generated_by:currentUser.employee_id})});const d=await r.json();
  if(r.ok){el.textContent=d.message+' | '+d.run.employee_count+' employees';el.className='result success show';setTimeout(()=>renderPayrollProcess(document.getElementById('content')),1000);}
  else{el.textContent=d.detail||'Error';el.className='result error show';}}catch(e){el.textContent='Error';el.className='result error show';}
}

async function payrollAction(runId,action){
  const labels={finance_approve:'Finance Approve',coo_approve:'COO Approve',reject:'Reject'};
  if(!confirm(labels[action]+' this payroll?'))return;
  const remarks=action==='reject'?prompt('Reason:'):'';
  try{const r=await fetch(API+'/payroll/runs/'+runId+'/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,action_by:currentUser.employee_id,remarks})});if(r.ok){alert('Success!');renderPayrollProcess(document.getElementById('content'));}else{const d=await r.json();alert(d.detail||'Error');}}catch(e){alert('Error');}
}

function viewPayslips(runId){_payslipRunId=runId;navigate('payslips');}


// ============ PAYSLIPS PAGE ============
let _payslipRunId='';

async function renderPayslips(c) {
  let payslips=[]; let runs=[];
  try{const r=await fetch(API+'/payroll/runs');runs=await r.json();}catch(e){}
  const runId=_payslipRunId||(runs.length>0?runs[0].run_id:'');
  if(runId){try{const r=await fetch(API+'/payroll/payslips?run_id='+runId);payslips=await r.json();}catch(e){}}
  const selRun=runs.find(r=>r.run_id===runId);

  let html = '<div class="page-header"><h2>Payslips</h2></div>';
  html += '<div class="card" style="display:flex;gap:16px;align-items:end"><div class="form-group"><label>Payroll Run</label><select id="payslip-run" onchange="_payslipRunId=this.value;renderPayslips(document.getElementById(\'content\'))">';
  runs.forEach(r=>{const mn=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][r.month-1];html+='<option value="'+r.run_id+'"'+(r.run_id===runId?' selected':'')+'>'+mn+' '+r.year+' ('+r.status+')</option>';});
  if(!runs.length)html+='<option>No runs</option>';
  html += '</select></div>';
  if(selRun)html+='<div style="font-size:13px;color:#666;padding-bottom:8px">'+selRun.employee_count+' employees | Net: '+selRun.currency+' '+Number(selRun.total_net).toLocaleString()+'</div>';
  html += '</div>';

  html += '<div class="card"><h3>Payslips ('+payslips.length+')</h3>';
  if(!payslips.length){html+='<p style="color:#999">No payslips.</p>';}
  else{
    html += '<table><tr><th>Emp ID</th><th>Name</th><th>Branch</th><th>Present</th><th>OT</th><th>Earnings</th><th>Deductions</th><th>Net Pay</th><th>Actions</th></tr>';
    payslips.forEach(p=>{
      html += '<tr><td><strong>'+p.employee_id+'</strong></td><td>'+p.employee_name+'</td><td>'+p.branch_id+'</td><td>'+p.present_days+'</td><td>'+p.overtime_hours+'h</td><td>'+Number(p.total_earnings).toLocaleString()+'</td><td style="color:#C62828">'+Number(p.total_deductions).toLocaleString()+'</td><td style="font-weight:700;color:#2E7D32">'+p.currency+' '+Number(p.net_pay).toLocaleString()+'</td>';
      html += '<td><a href="'+API+'/payroll/payslips/'+p.payslip_id+'/pdf" target="_blank" class="btn btn-outline btn-sm">Download</a></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}
