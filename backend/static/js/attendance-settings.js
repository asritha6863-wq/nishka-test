// ============ SHIFT MASTER PAGE ============
let _shifts = [];
let _shiftStores = [];   // pt.560 — store-wise shift lists
let _shiftStoreFilter = '';

async function renderShiftMaster(c) {
  try {
    const [res, st] = await Promise.all([fetch(API+'/shifts'), fetch(API+'/shifts/stores')]);
    _shifts = await res.json();
    _shiftStores = st.ok ? ((await st.json()).stores || []) : [];
  } catch(e) { _shifts = []; }

  let html = '<div class="page-header"><h2>Shift Master</h2><div class="actions"><button class="btn btn-primary" onclick="showShiftForm()">+ Add Shift</button><button class="btn btn-info" onclick="seedShiftData()" style="margin-left:6px">Seed Defaults</button></div></div>';

  // Add/Edit Form (hidden by default)
  html += '<div class="card" id="shift-form-card" style="display:none">';
  html += '<h3 id="shift-form-title">Add New Shift</h3>';
  html += '<input type="hidden" id="shift-edit-id">';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Shift Name</label><input type="text" id="shift-name" placeholder="e.g. MORNING SPLIT SHIFT"></div>';
  html += '<div class="form-group"><label>Shift Type</label><select id="shift-type"><option value="split">Split</option><option value="continuous">Continuous</option><option value="direct">Direct (Full Day)</option></select></div>';
  html += '</div>';
  html += '<div id="shift-slots-container"></div>';
  html += '<button class="btn btn-outline btn-sm" onclick="addShiftSlot()" style="margin-bottom:12px">+ Add Time Slot</button>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Break (minutes)</label><input type="number" id="shift-break" value="0" min="0"></div>';
  html += '<div class="form-group"><label>Status</label><select id="shift-active"><option value="true">Active</option><option value="false">Inactive</option></select></div>';
  html += '</div>';
  html += '<div class="form-group"><label>Description</label><input type="text" id="shift-desc" placeholder="Optional description"></div>';
  html += '<div class="form-group"><label>Stores <span style="font-weight:400;color:#888">(tick the stores that use this shift — none ticked = every store without its own list)</span></label><div id="shift-stores" data-testid="shift-stores" style="display:flex;flex-wrap:wrap;gap:6px 14px">' + _shiftStores.map(st => '<label style="font-weight:500;display:inline-flex;align-items:center;gap:5px"><input type="checkbox" class="shift-store-cb" value="'+st+'" data-testid="shift-store-'+st.replace(/\s+/g,'-')+'"> '+st+'</label>').join('') + '</div></div>';
  html += '<div class="form-group" style="max-width:180px"><label>Order in the roster</label><input type="number" id="shift-order" data-testid="shift-order" value="0" min="0"></div>';
  html += '<div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveShift()">Save Shift</button><button class="btn btn-outline" onclick="hideShiftForm()">Cancel</button></div>';
  html += '<div class="result" id="shift-result"></div>';
  html += '</div>';

  // Table
  const shown = _shifts.filter(s => !_shiftStoreFilter || (_shiftStoreFilter === '__general' ? !(s.stores || []).length : (s.stores || []).includes(_shiftStoreFilter)));
  html += '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0">All Shifts ('+shown.length+')</h3><select data-testid="shift-store-filter" onchange="_shiftStoreFilter=this.value;renderShiftMaster(document.getElementById(\'content\'))" style="padding:6px 10px;border-radius:8px;border:1px solid #ddd"><option value="">Every store</option><option value="__general"'+(_shiftStoreFilter==='__general'?' selected':'')+'>General (stores without their own list)</option>' + _shiftStores.map(st => '<option value="'+st+'"'+(_shiftStoreFilter===st?' selected':'')+'>'+st+'</option>').join('') + '</select></div>';
  if(shown.length === 0) {
    html += '<p style="color:#999">No shifts configured. Click "Seed Defaults" to add standard shifts.</p>';
  } else {
    html += '<table><tr><th>ID</th><th>Name</th><th>Stores</th><th>Type</th><th>Time Slots</th><th>Break</th><th>Status</th><th>Actions</th></tr>';
    shown.slice().sort((a, b) => ((a.stores||[])[0]||'').localeCompare((b.stores||[])[0]||'') || (a.order||0) - (b.order||0)).forEach(s => {
      const slotsStr = s.slots.map(sl => sl.start+' - '+sl.end).join(', ');
      const badge = s.is_active ? '<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">Active</span>' : '<span style="color:#C62828;background:#FFEBEE;padding:2px 8px;border-radius:4px;font-size:11px">Inactive</span>';
      const storesTxt = (s.stores || []).length ? s.stores.join(', ') : '<span style="color:#888">General</span>';
      html += '<tr data-testid="shift-row-'+s.shift_id+'"><td style="font-size:11px;color:#999">'+s.shift_id+'</td><td><strong>'+s.name+'</strong></td><td data-testid="shift-stores-'+s.shift_id+'" style="font-size:12px">'+storesTxt+'</td><td style="text-transform:capitalize">'+s.shift_type+'</td><td>'+slotsStr+'</td><td>'+(s.break_minutes||0)+' min</td><td>'+badge+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editShift(\''+s.shift_id+'\')">Edit</button> <button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="deleteShift(\''+s.shift_id+'\')">Delete</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showShiftForm(editData) {
  document.getElementById('shift-form-card').style.display = 'block';
  document.getElementById('shift-form-title').textContent = editData ? 'Edit Shift' : 'Add New Shift';
  document.getElementById('shift-edit-id').value = editData ? editData.shift_id : '';
  document.getElementById('shift-name').value = editData ? editData.name : '';
  document.getElementById('shift-type').value = editData ? editData.shift_type : 'split';
  document.getElementById('shift-break').value = editData ? (editData.break_minutes||0) : 0;
  document.getElementById('shift-active').value = editData ? String(editData.is_active) : 'true';
  document.getElementById('shift-desc').value = editData ? (editData.description||'') : '';
  document.getElementById('shift-order').value = editData ? (editData.order||0) : 0;
  const pickedStores = editData ? (editData.stores || []) : (_shiftStoreFilter && _shiftStoreFilter !== '__general' ? [_shiftStoreFilter] : []);
  document.querySelectorAll('.shift-store-cb').forEach(cb => { cb.checked = pickedStores.includes(cb.value); });
  // Render slots
  const container = document.getElementById('shift-slots-container');
  container.innerHTML = '';
  const slots = editData ? editData.slots : [{start:'10:00',end:'14:00'}];
  slots.forEach((sl,i) => {
    container.innerHTML += '<div class="form-row" id="shift-slot-'+i+'"><div class="form-group"><label>Slot '+(i+1)+' Start</label><input type="time" class="slot-start" value="'+sl.start+'"></div><div class="form-group"><label>Slot '+(i+1)+' End</label><input type="time" class="slot-end" value="'+sl.end+'"></div><div style="align-self:end;padding-bottom:4px"><button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="document.getElementById(\'shift-slot-'+i+'\').remove()">X</button></div></div>';
  });
}

function addShiftSlot() {
  const container = document.getElementById('shift-slots-container');
  const i = container.querySelectorAll('.form-row').length;
  container.innerHTML += '<div class="form-row" id="shift-slot-'+i+'"><div class="form-group"><label>Slot '+(i+1)+' Start</label><input type="time" class="slot-start" value=""></div><div class="form-group"><label>Slot '+(i+1)+' End</label><input type="time" class="slot-end" value=""></div><div style="align-self:end;padding-bottom:4px"><button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="document.getElementById(\'shift-slot-'+i+'\').remove()">X</button></div></div>';
}

function hideShiftForm() {
  document.getElementById('shift-form-card').style.display = 'none';
}

function editShift(shiftId) {
  const s = _shifts.find(x => x.shift_id === shiftId);
  if(s) showShiftForm(s);
}

async function saveShift() {
  const editId = document.getElementById('shift-edit-id').value;
  const slots = [];
  document.querySelectorAll('#shift-slots-container .form-row').forEach(row => {
    const start = row.querySelector('.slot-start')?.value;
    const end = row.querySelector('.slot-end')?.value;
    if(start && end) slots.push({start, end});
  });
  if(slots.length === 0) { alert('Add at least one time slot'); return; }

  const body = {
    name: document.getElementById('shift-name').value,
    shift_type: document.getElementById('shift-type').value,
    slots: slots,
    break_minutes: parseInt(document.getElementById('shift-break').value) || 0,
    is_active: document.getElementById('shift-active').value === 'true',
    description: document.getElementById('shift-desc').value || null,
    stores: Array.from(document.querySelectorAll('.shift-store-cb')).filter(cb => cb.checked).map(cb => cb.value),
    order: parseInt(document.getElementById('shift-order').value) || 0
  };

  try {
    const url = editId ? API+'/shifts/'+editId : API+'/shifts';
    const method = editId ? 'PUT' : 'POST';
    const res = await fetch(url, {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) {
      hideShiftForm();
      renderShiftMaster(document.getElementById('content'));
    } else {
      const el = document.getElementById('shift-result');
      el.textContent = data.detail || 'Error saving';
      el.className = 'result error show';
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteShift(shiftId) {
  if(!confirm('Delete this shift?')) return;
  try {
    const res = await fetch(API+'/shifts/'+shiftId, {method:'DELETE'});
    if(res.ok) renderShiftMaster(document.getElementById('content'));
    else alert('Error deleting shift');
  } catch(e) { alert('Error: '+e.message); }
}

async function seedShiftData() {
  try {
    const res = await fetch(API+'/shifts/seed', {method:'POST'});
    const data = await res.json();
    alert(data.message + ' - Shifts: '+data.seeded.shifts+', Weekly Off Rules: '+data.seeded.weekly_off_rules+', Leave Accrual Rules: '+data.seeded.leave_accrual_rules);
    renderShiftMaster(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}


// ============ WEEKLY OFF RULES PAGE ============
let _weeklyOffRules = [];

async function renderWeeklyOffRules(c) {
  try {
    const res = await fetch(API+'/weekly-off-rules');
    _weeklyOffRules = await res.json();
  } catch(e) { _weeklyOffRules = []; }

  const days = ['sunday','monday','tuesday','wednesday','thursday','friday','saturday'];

  let html = '<div class="page-header"><h2>Weekly Off Rules</h2><div class="actions"><button class="btn btn-primary" onclick="showWORForm()">+ Add Rule</button></div></div>';

  // Form
  html += '<div class="card" id="wor-form-card" style="display:none">';
  html += '<h3 id="wor-form-title">Add Weekly Off Rule</h3>';
  html += '<input type="hidden" id="wor-edit-id">';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Rule Name</label><input type="text" id="wor-name" placeholder="e.g. HO WEEKLY OFF"></div>';
  html += '<div class="form-group"><label>Applies To</label><select id="wor-applies-to"><option value="ho">Head Office (HO)</option><option value="retail">Retail</option><option value="custom">Custom</option></select></div>';
  html += '</div>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Fixed Day Off</label><select id="wor-fixed-day"><option value="">-- None (Rotating) --</option>';
  days.forEach(d => { html += '<option value="'+d+'">'+d.charAt(0).toUpperCase()+d.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div class="form-group"><label>Rotating (via Roster)</label><select id="wor-rotating"><option value="false">No (Fixed Day)</option><option value="true">Yes (Assigned via Roster)</option></select></div>';
  html += '</div>';
  html += '<div class="form-group"><label>Description</label><input type="text" id="wor-desc" placeholder="Optional"></div>';
  html += '<div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveWOR()">Save Rule</button><button class="btn btn-outline" onclick="hideWORForm()">Cancel</button></div>';
  html += '<div class="result" id="wor-result"></div>';
  html += '</div>';

  // Table
  html += '<div class="card"><h3>All Weekly Off Rules ('+_weeklyOffRules.length+')</h3>';
  if(_weeklyOffRules.length === 0) {
    html += '<p style="color:#999">No rules configured.</p>';
  } else {
    html += '<table><tr><th>ID</th><th>Name</th><th>Applies To</th><th>Fixed Day</th><th>Rotating</th><th>Status</th><th>Actions</th></tr>';
    _weeklyOffRules.forEach(r => {
      const badge = r.is_active ? '<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">Active</span>' : '<span style="color:#C62828;background:#FFEBEE;padding:2px 8px;border-radius:4px;font-size:11px">Inactive</span>';
      const dayStr = r.fixed_day ? r.fixed_day.charAt(0).toUpperCase()+r.fixed_day.slice(1) : '-';
      html += '<tr><td style="font-size:11px;color:#999">'+r.rule_id+'</td><td><strong>'+r.name+'</strong></td><td style="text-transform:uppercase">'+r.applies_to+'</td><td>'+dayStr+'</td><td>'+(r.rotating?'Yes':'No')+'</td><td>'+badge+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editWOR(\''+r.rule_id+'\')">Edit</button> <button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="deleteWOR(\''+r.rule_id+'\')">Delete</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showWORForm(editData) {
  document.getElementById('wor-form-card').style.display = 'block';
  document.getElementById('wor-form-title').textContent = editData ? 'Edit Rule' : 'Add Weekly Off Rule';
  document.getElementById('wor-edit-id').value = editData ? editData.rule_id : '';
  document.getElementById('wor-name').value = editData ? editData.name : '';
  document.getElementById('wor-applies-to').value = editData ? editData.applies_to : 'ho';
  document.getElementById('wor-fixed-day').value = editData ? (editData.fixed_day||'') : '';
  document.getElementById('wor-rotating').value = editData ? String(editData.rotating) : 'false';
  document.getElementById('wor-desc').value = editData ? (editData.description||'') : '';
}

function hideWORForm() { document.getElementById('wor-form-card').style.display = 'none'; }

function editWOR(ruleId) {
  const r = _weeklyOffRules.find(x => x.rule_id === ruleId);
  if(r) showWORForm(r);
}

async function saveWOR() {
  const editId = document.getElementById('wor-edit-id').value;
  const body = {
    name: document.getElementById('wor-name').value,
    applies_to: document.getElementById('wor-applies-to').value,
    fixed_day: document.getElementById('wor-fixed-day').value || null,
    rotating: document.getElementById('wor-rotating').value === 'true',
    description: document.getElementById('wor-desc').value || null,
    is_active: true
  };
  try {
    const url = editId ? API+'/weekly-off-rules/'+editId : API+'/weekly-off-rules';
    const method = editId ? 'PUT' : 'POST';
    const res = await fetch(url, {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) {
      hideWORForm();
      renderWeeklyOffRules(document.getElementById('content'));
    } else {
      const el = document.getElementById('wor-result');
      el.textContent = data.detail || 'Error';
      el.className = 'result error show';
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteWOR(ruleId) {
  if(!confirm('Delete this rule?')) return;
  try {
    const res = await fetch(API+'/weekly-off-rules/'+ruleId, {method:'DELETE'});
    if(res.ok) renderWeeklyOffRules(document.getElementById('content'));
    else alert('Error deleting rule');
  } catch(e) { alert('Error: '+e.message); }
}


// ============ LEAVE ACCRUAL RULES PAGE ============
let _leaveAccrualRules = [];

async function renderLeaveAccrualRules(c) {
  try {
    const res = await fetch(API+'/leave-accrual-rules');
    _leaveAccrualRules = await res.json();
  } catch(e) { _leaveAccrualRules = []; }

  let html = '<div class="page-header"><h2>Leave Accrual Rules</h2><div class="actions"><button class="btn btn-primary" onclick="showLARForm()">+ Add Rule</button></div></div>';

  // Info box
  html += '<div class="card" style="background:#FFF8E1;border-color:#FFE082"><p style="margin:0;font-size:13px;color:#F57F17"><strong>How it works:</strong> Leave is credited at the start of each month. If an employee works fewer than the minimum required days, accrual is calculated proportionally. Working 2+ direct shifts/month earns 1 extra leave day.</p></div>';

  html += '<div id="leave-doc-rules"></div>';

  // Form
  html += '<div class="card" id="lar-form-card" style="display:none">';
  html += '<h3 id="lar-form-title">Add Leave Accrual Rule</h3>';
  html += '<input type="hidden" id="lar-edit-id">';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Rule Name</label><input type="text" id="lar-name" placeholder="e.g. ANNUAL LEAVE ACCRUAL"></div>';
  html += '<div class="form-group"><label>Leave Type</label><select id="lar-leave-type"><option value="annual">Annual</option><option value="sick">Sick</option><option value="emergency">Emergency</option></select></div>';
  html += '</div>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Accrual Days / Month</label><input type="number" id="lar-accrual-days" value="2.5" step="0.5" min="0"></div>';
  html += '<div class="form-group"><label>Min Working Days for Full Accrual</label><input type="number" id="lar-min-days" value="24" min="1"></div>';
  html += '</div>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Proportional if Below Min?</label><select id="lar-proportional"><option value="true">Yes (Proportional)</option><option value="false">No (Zero if below min)</option></select></div>';
  html += '<div class="form-group"><label>Credit Timing</label><select id="lar-timing"><option value="start">Start of Month</option><option value="end">End of Month</option></select></div>';
  html += '</div>';
  html += '<div class="form-group"><label>Description</label><input type="text" id="lar-desc" placeholder="Optional"></div>';
  html += '<div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveLAR()">Save Rule</button><button class="btn btn-outline" onclick="hideLARForm()">Cancel</button></div>';
  html += '<div class="result" id="lar-result"></div>';
  html += '</div>';

  // Table
  html += '<div class="card"><h3>All Leave Accrual Rules ('+_leaveAccrualRules.length+')</h3>';
  if(_leaveAccrualRules.length === 0) {
    html += '<p style="color:#999">No rules configured.</p>';
  } else {
    html += '<table><tr><th>ID</th><th>Name</th><th>Leave Type</th><th>Days/Month</th><th>Min Days</th><th>Proportional</th><th>Timing</th><th>Actions</th></tr>';
    _leaveAccrualRules.forEach(r => {
      html += '<tr><td style="font-size:11px;color:#999">'+r.rule_id+'</td><td><strong>'+r.name+'</strong></td><td style="text-transform:capitalize">'+r.leave_type+'</td><td>'+r.accrual_days+'</td><td>'+r.min_working_days+'</td><td>'+(r.proportional?'Yes':'No')+'</td><td style="text-transform:capitalize">'+r.credit_timing+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editLAR(\''+r.rule_id+'\')">Edit</button> <button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="deleteLAR(\''+r.rule_id+'\')">Delete</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
  renderLeaveDocRules();
}

// pt.634 — which leave needs a document (medical certificate / ticket), and when: before sending · before approval · not needed
async function renderLeaveDocRules() {
  var box = document.getElementById('leave-doc-rules');
  if (!box) return;
  var d;
  try { var res = await fetch(API + '/leave/document-rules'); d = await res.json(); if (!res.ok) throw new Error(d.detail || 'Could not load'); }
  catch (e) { box.innerHTML = ''; return; }
  var h = '<div class="card" data-testid="leave-doc-rules"><h3 style="margin-top:0">Documents needed for leave</h3>';
  h += '<p style="margin:0 0 10px;font-size:13px;color:#64748b">Photo or PDF attached in the app (Attendance → Request Leave). A request that needs a document and has none can never be approved — also from the e-mail and WhatsApp approve buttons.</p>';
  h += '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="color:#64748b;text-align:left"><th style="padding:6px">Leave</th><th style="padding:6px">Document</th><th style="padding:6px">When it must be there</th></tr></thead><tbody>';
  d.rules.forEach(function (r) {
    h += '<tr style="border-top:1px solid #F1F5F9" data-testid="leave-doc-row-' + r.leave_type + '"><td style="padding:6px;font-weight:700">' + r.name + '</td><td style="padding:6px">' + r.label + '</td><td style="padding:6px"><select class="leave-doc-need" data-type="' + r.leave_type + '" data-testid="leave-doc-need-' + r.leave_type + '"' + (d.can_edit ? '' : ' disabled') + ' style="padding:6px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
    d.choices.forEach(function (c) { h += '<option value="' + c.key + '"' + (c.key === r.need ? ' selected' : '') + '>' + c.label + '</option>'; });
    h += '</select></td></tr>';
  });
  h += '</tbody></table>';
  if (d.can_edit) h += '<div style="margin-top:10px;display:flex;gap:10px;align-items:center"><button class="btn btn-primary" data-testid="leave-doc-save" onclick="saveLeaveDocRules()">Save</button><span id="leave-doc-msg" data-testid="leave-doc-msg" style="font-size:13px;color:#047857"></span></div>';
  box.innerHTML = h + '</div>';
}
async function saveLeaveDocRules() {
  var rules = {}, msg = document.getElementById('leave-doc-msg');
  document.querySelectorAll('.leave-doc-need').forEach(function (s) { rules[s.getAttribute('data-type')] = s.value; });
  if (msg) { msg.style.color = '#64748b'; msg.textContent = 'Saving…'; }
  try {
    var res = await fetch(API + '/leave/document-rules', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rules: rules }) });
    var d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Could not save');
    await renderLeaveDocRules();
    msg = document.getElementById('leave-doc-msg');
    if (msg) { msg.style.color = '#047857'; msg.textContent = 'Saved — it applies to the next leave request.'; }
  } catch (e) { if (msg) { msg.style.color = '#B91C1C'; msg.textContent = e.message; } }
}

function showLARForm(editData) {
  document.getElementById('lar-form-card').style.display = 'block';
  document.getElementById('lar-form-title').textContent = editData ? 'Edit Rule' : 'Add Leave Accrual Rule';
  document.getElementById('lar-edit-id').value = editData ? editData.rule_id : '';
  document.getElementById('lar-name').value = editData ? editData.name : '';
  document.getElementById('lar-leave-type').value = editData ? editData.leave_type : 'annual';
  document.getElementById('lar-accrual-days').value = editData ? editData.accrual_days : 2.5;
  document.getElementById('lar-min-days').value = editData ? editData.min_working_days : 24;
  document.getElementById('lar-proportional').value = editData ? String(editData.proportional) : 'true';
  document.getElementById('lar-timing').value = editData ? editData.credit_timing : 'start';
  document.getElementById('lar-desc').value = editData ? (editData.description||'') : '';
}

function hideLARForm() { document.getElementById('lar-form-card').style.display = 'none'; }

function editLAR(ruleId) {
  const r = _leaveAccrualRules.find(x => x.rule_id === ruleId);
  if(r) showLARForm(r);
}

async function saveLAR() {
  const editId = document.getElementById('lar-edit-id').value;
  const body = {
    name: document.getElementById('lar-name').value,
    leave_type: document.getElementById('lar-leave-type').value,
    accrual_days: parseFloat(document.getElementById('lar-accrual-days').value) || 2.5,
    min_working_days: parseInt(document.getElementById('lar-min-days').value) || 24,
    proportional: document.getElementById('lar-proportional').value === 'true',
    credit_timing: document.getElementById('lar-timing').value,
    description: document.getElementById('lar-desc').value || null,
    is_active: true
  };
  try {
    const url = editId ? API+'/leave-accrual-rules/'+editId : API+'/leave-accrual-rules';
    const method = editId ? 'PUT' : 'POST';
    const res = await fetch(url, {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) {
      hideLARForm();
      renderLeaveAccrualRules(document.getElementById('content'));
    } else {
      const el = document.getElementById('lar-result');
      el.textContent = data.detail || 'Error';
      el.className = 'result error show';
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteLAR(ruleId) {
  if(!confirm('Delete this rule?')) return;
  try {
    const res = await fetch(API+'/leave-accrual-rules/'+ruleId, {method:'DELETE'});
    if(res.ok) renderLeaveAccrualRules(document.getElementById('content'));
    else alert('Error deleting rule');
  } catch(e) { alert('Error: '+e.message); }
}


// ============ HOLIDAY MASTER PAGE ============
let _holidays = [];

async function renderHolidayMaster(c) {
  const yr = new Date().getFullYear();
  try {
    const res = await fetch(API+'/holidays?year='+yr);
    _holidays = await res.json();
  } catch(e) { _holidays = []; }

  let html = '<div class="page-header"><h2>Holiday Master ('+yr+')</h2><div class="actions"><button class="btn btn-primary" onclick="showHolidayForm()">+ Add Holiday</button></div></div>';

  // Info
  html += '<div class="card" style="background:#E3F2FD;border-color:#90CAF9"><p style="margin:0;font-size:13px;color:#1565C0"><strong>Holiday Compensation:</strong> Employees working on holidays get compensatory leave by default. HR can convert to payment for individual employees.</p></div>';

  // Form
  html += '<div class="card" id="holiday-form-card" style="display:none">';
  html += '<h3 id="holiday-form-title">Add Holiday</h3>';
  html += '<input type="hidden" id="holiday-edit-id">';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Holiday Name</label><input type="text" id="holiday-name" placeholder="e.g. UAE NATIONAL DAY"></div>';
  html += '<div class="form-group"><label>Date</label>'+dmyDate('holiday-date','',{block:true})+'</div>';
  html += '</div>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Holiday Type</label><select id="holiday-type"><option value="national">National</option><option value="public">Public</option><option value="religious">Religious</option><option value="company">Company</option></select></div>';
  html += '<div class="form-group"><label>Default Compensation</label><select id="holiday-compensation"><option value="leave">Compensatory Leave</option><option value="payment">Payment</option></select></div>';
  html += '</div>';
  html += '<div class="form-group"><label>Description</label><input type="text" id="holiday-desc" placeholder="Optional"></div>';
  html += '<div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-primary" onclick="saveHoliday()">Save Holiday</button><button class="btn btn-outline" onclick="hideHolidayForm()">Cancel</button></div>';
  html += '<div class="result" id="holiday-result"></div>';
  html += '</div>';

  // Table
  html += '<div class="card"><h3>Holidays ('+_holidays.length+')</h3>';
  if(_holidays.length === 0) {
    html += '<p style="color:#999">No holidays added for '+yr+'.</p>';
  } else {
    html += '<table><tr><th>Date</th><th>Name</th><th>Type</th><th>Compensation</th><th>Status</th><th>Actions</th></tr>';
    _holidays.forEach(h => {
      const badge = h.is_active ? '<span style="color:#2E7D32;background:#E8F5E9;padding:2px 8px;border-radius:4px;font-size:11px">Active</span>' : '<span style="color:#C62828;background:#FFEBEE;padding:2px 8px;border-radius:4px;font-size:11px">Inactive</span>';
      const compBadge = h.compensation === 'leave' ? '<span style="color:#1565C0;background:#E3F2FD;padding:2px 8px;border-radius:4px;font-size:11px">Leave</span>' : '<span style="color:#E65100;background:#FFF3E0;padding:2px 8px;border-radius:4px;font-size:11px">Payment</span>';
      html += '<tr><td><strong>'+fmtDate(h.date)+'</strong></td><td>'+h.name+'</td><td style="text-transform:capitalize">'+h.holiday_type+'</td><td>'+compBadge+'</td><td>'+badge+'</td>';
      html += '<td><button class="btn btn-outline btn-sm" onclick="editHoliday(\''+h.holiday_id+'\')">Edit</button> <button class="btn btn-sm" style="background:#FFEBEE;color:#C62828" onclick="deleteHoliday(\''+h.holiday_id+'\')">Delete</button></td></tr>';
    });
    html += '</table>';
  }
  html += '</div>';
  c.innerHTML = html;
}

function showHolidayForm(editData) {
  document.getElementById('holiday-form-card').style.display = 'block';
  document.getElementById('holiday-form-title').textContent = editData ? 'Edit Holiday' : 'Add Holiday';
  document.getElementById('holiday-edit-id').value = editData ? editData.holiday_id : '';
  document.getElementById('holiday-name').value = editData ? editData.name : '';
  setDMY('holiday-date', editData ? editData.date : '');
  document.getElementById('holiday-type').value = editData ? editData.holiday_type : 'national';
  document.getElementById('holiday-compensation').value = editData ? editData.compensation : 'leave';
  document.getElementById('holiday-desc').value = editData ? (editData.description||'') : '';
}

function hideHolidayForm() { document.getElementById('holiday-form-card').style.display = 'none'; }

function editHoliday(holidayId) {
  const h = _holidays.find(x => x.holiday_id === holidayId);
  if(h) showHolidayForm(h);
}

async function saveHoliday() {
  const editId = document.getElementById('holiday-edit-id').value;
  const body = {
    name: document.getElementById('holiday-name').value,
    date: dateISO('holiday-date'),
    holiday_type: document.getElementById('holiday-type').value,
    compensation: document.getElementById('holiday-compensation').value,
    description: document.getElementById('holiday-desc').value || null,
    is_active: true
  };
  try {
    const url = editId ? API+'/holidays/'+editId : API+'/holidays';
    const method = editId ? 'PUT' : 'POST';
    const res = await fetch(url, {method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) {
      hideHolidayForm();
      renderHolidayMaster(document.getElementById('content'));
    } else {
      const el = document.getElementById('holiday-result');
      el.textContent = data.detail || 'Error';
      el.className = 'result error show';
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteHoliday(holidayId) {
  if(!confirm('Delete this holiday?')) return;
  try {
    const res = await fetch(API+'/holidays/'+holidayId, {method:'DELETE'});
    if(res.ok) renderHolidayMaster(document.getElementById('content'));
    else alert('Error deleting holiday');
  } catch(e) { alert('Error: '+e.message); }
}


// ============ ROSTER MANAGEMENT PAGE ============
let _rosterData = [];
let _rosterShifts = [];
let _rosterEmployees = [];
let _rosterMonth = new Date().getMonth()+1;
let _rosterYear = new Date().getFullYear();
let _rosterBranchFilter = '';

async function renderRosterManagement(c) {
  // Load shifts and employees
  try {
    const [shiftRes, empRes] = await Promise.all([
      fetch(API+'/shifts?is_active=true'),
      fetch(API+'/users/team-assignments')
    ]);
    _rosterShifts = await shiftRes.json();
    _rosterEmployees = await empRes.json();
  } catch(e) { _rosterShifts = []; _rosterEmployees = []; }

  await loadRoster();

  const days = ['sunday','monday','tuesday','wednesday','thursday','friday','saturday'];
  const branches = [...new Set(_rosterEmployees.map(e => e.branch_id).filter(Boolean))].sort();

  let html = '<div class="page-header"><h2>Roster Management</h2></div>';

  // Filters
  html += '<div class="card" style="display:flex;gap:16px;align-items:end;flex-wrap:wrap">';
  html += '<div class="form-group" style="flex:0 0 120px"><label>Month</label><select id="roster-month" onchange="_rosterMonth=parseInt(this.value);loadRoster().then(()=>rosterRenderTable())">';
  for(let m=1;m<=12;m++) {
    const mName = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1];
    html += '<option value="'+m+'"'+(m===_rosterMonth?' selected':'')+'>'+mName+'</option>';
  }
  html += '</select></div>';
  html += '<div class="form-group" style="flex:0 0 100px"><label>Year</label><input type="number" id="roster-year" value="'+_rosterYear+'" min="2024" max="2030" onchange="_rosterYear=parseInt(this.value);loadRoster().then(()=>rosterRenderTable())"></div>';
  html += '<div class="form-group" style="flex:0 0 150px"><label>Branch</label><select id="roster-branch" onchange="_rosterBranchFilter=this.value;rosterRenderTable()"><option value="">All Branches</option>';
  branches.forEach(b => { html += '<option value="'+b+'">'+b+'</option>'; });
  html += '</select></div>';
  html += '</div>';

  // Bulk Assign
  html += '<div class="card">';
  html += '<h3>Bulk Assign Shift & Weekly Off</h3>';
  html += '<div class="form-row">';
  html += '<div class="form-group"><label>Shift</label><select id="roster-bulk-shift">';
  _rosterShifts.forEach(s => { html += '<option value="'+s.shift_id+'">'+s.name+' ('+s.shift_type+')</option>'; });
  html += '</select></div>';
  html += '<div class="form-group"><label>Weekly Off Day</label><select id="roster-bulk-off"><option value="">-- Not Set --</option>';
  days.forEach(d => { html += '<option value="'+d+'">'+d.charAt(0).toUpperCase()+d.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="align-self:end;display:flex;gap:8px"><button class="btn btn-primary" onclick="rosterBulkAssign()">Assign Selected</button><span id="roster-selected-count" style="font-size:12px;color:#666;align-self:center">0 selected</span></div>';
  html += '</div></div>';

  // Table
  html += '<div class="card"><h3>Roster - <span id="roster-month-label">' + ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][_rosterMonth-1]+' '+_rosterYear + '</span></h3>';
  html += '<div style="margin-bottom:8px"><label style="font-size:12px;cursor:pointer"><input type="checkbox" onchange="rosterToggleAll(this.checked)"> Select All</label></div>';
  html += '<div id="roster-table-container" style="overflow-x:auto"></div>';
  html += '</div>';

  c.innerHTML = html;
  rosterRenderTable();
}

async function loadRoster() {
  try {
    const res = await fetch(API+'/roster?year='+_rosterYear+'&month='+_rosterMonth);
    _rosterData = await res.json();
  } catch(e) { _rosterData = []; }
}

function rosterRenderTable() {
  let emps = _rosterEmployees;
  if(_rosterBranchFilter) emps = emps.filter(e => e.branch_id === _rosterBranchFilter);

  // Build lookup
  const rosterMap = {};
  _rosterData.forEach(r => { rosterMap[r.employee_id] = r; });
  const shiftMap = {};
  _rosterShifts.forEach(s => { shiftMap[s.shift_id] = s; });

  let html = '<table><tr><th style="width:30px"></th><th>Emp ID</th><th>Name</th><th>Branch</th><th>Current Shift</th><th>Weekly Off</th><th>Assigned By</th></tr>';
  emps.sort((a,b) => (a.branch_id||'').localeCompare(b.branch_id||'') || (a.name||'').localeCompare(b.name||'')).forEach(emp => {
    const r = rosterMap[emp.employee_id];
    const shiftName = r && shiftMap[r.shift_id] ? shiftMap[r.shift_id].name : '<span style="color:#999;font-size:11px">Not assigned</span>';
    const offDay = r && r.weekly_off_day ? r.weekly_off_day.charAt(0).toUpperCase()+r.weekly_off_day.slice(1) : '<span style="color:#999;font-size:11px">Not set</span>';
    const assignedBy = r ? (r.assigned_by||'') : '';

    html += '<tr><td><input type="checkbox" class="roster-cb" data-eid="'+emp.employee_id+'" onchange="rosterUpdateCount()"></td>';
    html += '<td style="font-weight:600">'+emp.employee_id+'</td>';
    html += '<td>'+(emp.name||'')+'</td>';
    html += '<td>'+(emp.branch_id||'')+'</td>';
    html += '<td>'+shiftName+'</td>';
    html += '<td>'+offDay+'</td>';
    html += '<td style="font-size:11px;color:#999">'+assignedBy+'</td></tr>';
  });

  if(emps.length === 0) html += '<tr><td colspan="7" style="padding:20px;text-align:center;color:#999">No employees found</td></tr>';
  html += '</table>';

  document.getElementById('roster-table-container').innerHTML = html;
  rosterUpdateCount();
}

function rosterToggleAll(checked) {
  document.querySelectorAll('.roster-cb').forEach(cb => { cb.checked = checked; });
  rosterUpdateCount();
}

function rosterUpdateCount() {
  const count = document.querySelectorAll('.roster-cb:checked').length;
  const el = document.getElementById('roster-selected-count');
  if(el) el.textContent = count + ' selected';
}

async function rosterBulkAssign() {
  const ids = Array.from(document.querySelectorAll('.roster-cb:checked')).map(cb => cb.dataset.eid);
  if(ids.length === 0) { alert('Please select employees'); return; }

  const shiftId = document.getElementById('roster-bulk-shift').value;
  const offDay = document.getElementById('roster-bulk-off').value || null;

  if(!confirm('Assign shift to '+ids.length+' employee(s) for '+['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][_rosterMonth-1]+' '+_rosterYear+'?')) return;

  try {
    const res = await fetch(API+'/roster/bulk', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({
        employee_ids: ids,
        year: _rosterYear,
        month: _rosterMonth,
        shift_id: shiftId,
        weekly_off_day: offDay,
        assigned_by: currentUser.employee_id
      })
    });
    const data = await res.json();
    if(res.ok) {
      alert('Assigned to '+data.count+' employees!');
      await loadRoster();
      rosterRenderTable();
    } else {
      alert('Error: '+(data.detail || 'Unknown'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

