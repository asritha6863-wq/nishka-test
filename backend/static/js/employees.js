/* global API, currentUser, normalizeBranch, fmtDate, fmtDateTime, fmtDateTimeGST, navigate, currentPage */

// ===== Searchable employee picker (active employees only) =====
// Replaces long native <select> lists for Manager/Director/HOD/Reviewers so the
// admin can TYPE to filter, and resigned/inactive staff are excluded.
// The hidden <input id="..."> keeps the same id the save code reads, so the
// existing form-submit logic is untouched.
function _empEsc(s){ return String(s==null?'':s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/'/g,'&#39;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function _empRoleTag(e){
  const role = String(e.role || '').replace(/_/g,' ').trim();
  const branch = String(e.branch_id || e.branch || '').trim();
  if(!role && !branch) return '';
  let h = '<span style="display:inline-flex;gap:4px;margin-left:8px;vertical-align:middle">';
  if(role) h += '<span data-testid="emp-opt-role-tag" style="font-size:10px;font-weight:700;letter-spacing:.3px;text-transform:uppercase;padding:1px 6px;border-radius:9px;background:#F8E8EC;color:#8B1A3A">'+_empEsc(role)+'</span>';
  if(branch) h += '<span style="font-size:10px;font-weight:600;padding:1px 6px;border-radius:9px;background:#F3F4F6;color:#6B7280">'+_empEsc(branch)+'</span>';
  return h + '</span>';
}
function _empSelectHTML(id, emps, selected){
  selected = selected || '';
  const sel = emps.find(e => e.employee_id === selected);
  const selLabel = sel ? (sel.employee_id + ' - ' + sel.name) : '';
  let opts = '<div class="emp-opt" data-id="" data-search="" data-label="" onmousedown="_empSelPick(event,\''+id+'\',\'\')" style="padding:7px 10px;cursor:pointer;font-size:13px;color:#999;border-bottom:1px solid #f3f3f3">-- None --</div>';
  emps.forEach(e => {
    const label = e.employee_id + ' - ' + e.name;
    // pt.272 — role/branch hint beside the name so the right "Reviewer" is picked at a glance; searchable by role too.
    const search = (e.employee_id+' '+e.name+' '+(e.role||'').replace(/_/g,' ')+' '+(e.branch_id||'')).toLowerCase();
    opts += '<div class="emp-opt" data-id="'+_empEsc(e.employee_id)+'" data-label="'+_empEsc(label)+'" data-search="'+_empEsc(search)+'" onmousedown="_empSelPick(event,\''+id+'\',\''+_empEsc(e.employee_id)+'\')" style="padding:7px 10px;cursor:pointer;font-size:13px;border-bottom:1px solid #f3f3f3;display:flex;align-items:center;justify-content:space-between"><span>'+_empEsc(label)+'</span>'+_empRoleTag(e)+'</div>';
  });
  let h = '<div class="emp-select" style="position:relative">';
  h += '<input type="hidden" id="'+id+'" value="'+_empEsc(selected)+'">';
  h += '<input type="text" id="'+id+'_disp" autocomplete="off" placeholder="-- Search name / ID --" value="'+_empEsc(selLabel)+'" onfocus="_empSelOpen(\''+id+'\')" oninput="_empSelFilter(\''+id+'\')" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;box-sizing:border-box">';
  h += '<div id="'+id+'_list" class="emp-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:240px;overflow:auto;background:#fff;border:1px solid #ddd;border-radius:6px;z-index:60;box-shadow:0 6px 18px rgba(0,0,0,.12)">'+opts+'</div>';
  h += '</div>';
  return h;
}
function _empSelOpen(id){ const l=document.getElementById(id+'_list'); if(l) l.style.display='block'; }
function _empSelFilter(id){
  const disp=document.getElementById(id+'_disp'); const l=document.getElementById(id+'_list');
  if(!disp||!l) return; l.style.display='block';
  const q=disp.value.toLowerCase();
  l.querySelectorAll('.emp-opt').forEach(o=>{
    if(o.getAttribute('data-id')===''){ o.style.display=''; return; }
    const s=o.getAttribute('data-search');
    o.style.display = (!q || (s && s.indexOf(q)!==-1)) ? '' : 'none';
  });
}
function _empSelPick(ev, id, val){
  if(ev && ev.preventDefault) ev.preventDefault();
  const hidden=document.getElementById(id); const disp=document.getElementById(id+'_disp'); const l=document.getElementById(id+'_list');
  if(hidden) hidden.value=val;
  if(disp){
    if(val && l){ const o=l.querySelector('.emp-opt[data-id="'+val+'"]'); disp.value = o ? (o.getAttribute('data-label') || o.textContent) : val; }
    else disp.value='';
  }
  if(l) l.style.display='none';
  if(hidden){ try { hidden.dispatchEvent(new Event('change', { bubbles: true })); } catch(e){} }
}
// Keep an already-assigned (possibly resigned) person visible in the list.
function _empPickList(all, selected){
  if(selected && !all.some(e=>e.employee_id===selected)){
    const s=(window._allUsersCache||all).find(e=>e.employee_id===selected);
    if(s) return [s].concat(all);
  }
  return all;
}
if(!document.getElementById('_emp_sel_closer')){
  const _t=document.createElement('span'); _t.id='_emp_sel_closer'; _t.style.display='none'; document.body.appendChild(_t);
  document.addEventListener('mousedown', function(e){
    if(!e.target.closest || !e.target.closest('.emp-select')){
      document.querySelectorAll('.emp-select-list').forEach(l=>l.style.display='none');
    }
  });
}

// ===== DD/MM/YYYY date field with calendar picker (UAE format, strict) =====
// Renders a visible text box that ALWAYS shows DD/MM/YYYY (auto-masked while
// typing) plus a small calendar button that opens the browser's native picker
// (kept transparent/off the visible flow so the OS locale's YYYY-MM-DD never
// leaks). The text box keeps the field id the save code reads; on save it sends
// DD/MM/YYYY and the backend normalizes it to ISO. isoValue is YYYY-MM-DD.
function _isRealDate(d, m, y){
  d=+d; m=+m; y=+y;
  if(m<1 || m>12 || y<1900 || y>2100) return false;
  const leap = (y%4===0 && y%100!==0) || y%400===0;
  const dim = [31, leap?29:28, 31,30,31,30,31,31,30,31,30,31];
  return d>=1 && d<=dim[m-1];
}
function _dateStrValid(str){
  const m = String(str||'').match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
  return m ? _isRealDate(m[1], m[2], m[3]) : false;
}
// Toggle red/normal state on a date text box. force=true also flags an
// incomplete entry (used on save); while typing we only flag a COMPLETE but
// impossible date like 31/02/1990. Returns true when the field is OK.
function _dateApplyState(inp, force){
  const err = document.getElementById(inp.id+'_err');
  const v = inp.value || '';
  let bad = false;
  if(v.length === 10) bad = !_dateStrValid(v);
  else if(v.length > 0 && force) bad = true;
  inp.style.borderColor = bad ? '#dc2626' : '#F0D4DB';
  inp.style.backgroundColor = bad ? '#FEF2F2' : '';
  if(err){
    if(bad){ err.textContent = 'Invalid date — enter a real DD/MM/YYYY'; err.style.display = 'block'; }
    else { err.style.display = 'none'; }
  }
  return !bad;
}
function _dateMask(inp){
  let v = String(inp.value).replace(/[^0-9]/g,'').slice(0,8);
  let out = v;
  if(v.length > 4) out = v.slice(0,2)+'/'+v.slice(2,4)+'/'+v.slice(4);
  else if(v.length > 2) out = v.slice(0,2)+'/'+v.slice(2);
  inp.value = out;
  const pk = document.getElementById(inp.id+'_pick');
  if(pk){
    const m = out.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    pk.value = (m && _isRealDate(m[1],m[2],m[3])) ? (m[3]+'-'+m[2]+'-'+m[1]) : '';
  }
  _dateApplyState(inp, false);
  _renderExpiryBadge(inp.id);
}
function _datePickSync(pk){
  const txt = document.getElementById(pk.id.replace(/_pick$/,''));
  if(txt && pk.value){
    const m = pk.value.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if(m){ txt.value = m[3]+'/'+m[2]+'/'+m[1]; _dateApplyState(txt, false); _renderExpiryBadge(txt.id); }
  }
}
function _dateField(id, isoValue, isExpiry){
  const iso = isoValue || '';
  const disp = (window.fmtDate ? fmtDate(iso) : iso);
  let h = '<div>';
  h += '<div style="position:relative">';
  h += '<input type="text" id="'+id+'" value="'+(disp||'')+'" placeholder="DD/MM/YYYY" maxlength="10" inputmode="numeric" autocomplete="off" oninput="_dateMask(this)" onblur="_dateApplyState(this,true)" style="width:100%;padding:8px;padding-right:36px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;box-sizing:border-box">';
  h += '<span style="position:absolute;right:9px;top:50%;transform:translateY(-50%);pointer-events:none;display:flex"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#C04365" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg></span>';
  h += '<input type="date" id="'+id+'_pick" value="'+iso+'" onchange="_datePickSync(this)" onclick="try{this.showPicker()}catch(e){}" title="Pick date" style="position:absolute;right:0;top:0;width:36px;height:100%;opacity:0;cursor:pointer;border:0;padding:0;margin:0">';
  h += '</div>';
  h += '<div id="'+id+'_err" style="display:none;color:#dc2626;font-size:11px;margin-top:3px">Invalid date — enter a real DD/MM/YYYY</div>';
  if(isExpiry){ var _b=_expiryBadge(disp); h += '<span id="'+id+'_badge" style="'+(_b?('display:inline-block;color:'+_b.color+';background:'+_b.bg):'display:none')+';font-size:11px;font-weight:700;padding:2px 8px;border-radius:10px;margin-top:5px">'+(_b?_b.text:'')+'</span>'; }
  h += '</div>';
  return h;
}
// Expiry helpers: live "X days left / EXPIRED" pill for document-expiry fields.
function _expiryBadge(ddmmyyyy){
  const m = String(ddmmyyyy||'').match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
  if(!m || !_isRealDate(m[1],m[2],m[3])) return null;
  const exp = new Date(+m[3], +m[2]-1, +m[1]);
  const today = new Date(); today.setHours(0,0,0,0);
  const days = Math.round((exp - today)/86400000);
  if(days < 0)  return {text:'EXPIRED · '+Math.abs(days)+'d ago', color:'#991B1B', bg:'#FEE2E2'};
  if(days === 0) return {text:'Expires today', color:'#991B1B', bg:'#FEE2E2'};
  if(days <= 30) return {text:days+'d left', color:'#92400E', bg:'#FEF3C7'};
  if(days <= 90) return {text:days+'d left', color:'#854D0E', bg:'#FEF9C3'};
  return {text:days+'d left', color:'#166534', bg:'#DCFCE7'};
}
function _renderExpiryBadge(id){
  const badge = document.getElementById(id+'_badge');
  const inp = document.getElementById(id);
  if(!badge || !inp) return;
  const b = _expiryBadge(inp.value);
  if(!b){ badge.style.display='none'; return; }
  badge.textContent = b.text;
  badge.style.color = b.color;
  badge.style.backgroundColor = b.bg;
  badge.style.display = 'inline-block';
}
// Validate every date box under a form prefix ('edit-' / 'emp-'). Flags the
// offenders red and returns the list of human-readable field names with bad
// (impossible OR incomplete) dates. Empty fields are allowed.
function _validateDateFields(prefix){
  const ids = ['date_of_birth','date_of_joining','passport_issue_date','passport_expiry',
    'emirates_id_issue_date','emirates_id_expiry','visa_issue_date','visa_expiry',
    'labour_card_expiry','insurance_card_expiry','probation_end_date'];
  const bad = [];
  ids.forEach(f=>{
    const el = document.getElementById(prefix+f);
    if(el && el.value && !_dateApplyState(el, true)) bad.push(f.replace(/_/g,' '));
  });
  return bad;
}
// DD/MM/YYYY (or DD-MM-YYYY / ISO YYYY-MM-DD) -> default password DDMMYYYY, or '' if unparseable.
// Mirrors the backend default_password_from_dob policy.
function _dobToDefaultPwd(str){
  const s = String(str||'').trim();
  let m = s.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
  if(m) return m[1].padStart(2,'0')+m[2].padStart(2,'0')+m[3];
  m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if(m) return m[3]+m[2]+m[1];
  return '';
}
// DD/MM/YYYY -> comparable YYYYMMDD number, or null if empty/invalid.
function _dateToNum(str){
  const m = String(str||'').match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
  if(!m || !_isRealDate(m[1],m[2],m[3])) return null;
  return +(m[3]+m[2]+m[1]);
}
function _flagDateField(id, msg){
  const el = document.getElementById(id);
  if(!el) return;
  el.style.borderColor = '#dc2626';
  el.style.backgroundColor = '#FEF2F2';
  const e = document.getElementById(id+'_err');
  if(e){ e.textContent = msg; e.style.display = 'block'; }
}
// Cross-field sanity: a document's expiry can't precede its issue date, and a
// person can't join before they were born. Only checks when both dates are
// present AND individually valid. Returns human-readable error messages.
function _validateDateLogic(prefix){
  const errs = [];
  const pairs = [
    ['passport_issue_date','passport_expiry','Passport Expiry is before its Issue Date'],
    ['emirates_id_issue_date','emirates_id_expiry','Emirates ID Expiry is before its Issue Date'],
    ['visa_issue_date','visa_expiry','Visa Expiry is before its Issue Date'],
  ];
  pairs.forEach(p=>{
    const iss = _dateToNum((document.getElementById(prefix+p[0])||{}).value);
    const exp = _dateToNum((document.getElementById(prefix+p[1])||{}).value);
    if(iss!==null && exp!==null && exp < iss){
      errs.push(p[2]);
      _flagDateField(prefix+p[1], 'Expiry is before the issue date');
    }
  });
  const dob = _dateToNum((document.getElementById(prefix+'date_of_birth')||{}).value);
  const doj = _dateToNum((document.getElementById(prefix+'date_of_joining')||{}).value);
  if(dob!==null && doj!==null && doj < dob){
    errs.push('Date of Joining is before Date of Birth');
    _flagDateField(prefix+'date_of_joining', 'Joining date is before date of birth');
  }
  return errs;
}



// pt.224 — expiring-soon pill for the list (colour by urgency). `d` is a row
// from /documents/expiring (has days_until_expiry, status, expiry_date_ddmm).
function _expBadgePill(d, label, icon, eid) {
  if (!d) return '';
  const dd = d.days_until_expiry;
  const col = d.status === 'expired' ? { bg: '#FEE2E2', fg: '#991B1B', b: '#FCA5A5' }
    : d.status === 'critical' ? { bg: '#FEF3C7', fg: '#92400E', b: '#FCD34D' }
    : { bg: '#FFE4E6', fg: '#9F1239', b: '#FDA4AF' };
  if (dd == null) return ' <span class="exp-badge" data-testid="exp-badge-' + (label || '').toLowerCase() + '-' + eid + '" title="' + label + ' expiry date is missing — please add it" style="display:inline-block;background:#FEF3C7;color:#92400E;border:1px solid #FCD34D;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle;white-space:nowrap"><i class="fas ' + icon + '" style="margin-right:3px"></i>' + label + ' date missing</span>';
  const txt = (dd < 0) ? (label + ' EXPIRED') : (label + ' ' + dd + 'd');
  return ' <span class="exp-badge" data-testid="exp-badge-' + (label || '').toLowerCase() + '-' + eid + '" title="' + label + ' expiry ' + (d.expiry_date_ddmm || '') + ' (' + (dd < 0 ? 'expired ' + (-dd) + ' days ago' : dd + ' days left') + ')" style="display:inline-block;background:' + col.bg + ';color:' + col.fg + ';border:1px solid ' + col.b + ';padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle;white-space:nowrap"><i class="fas ' + icon + '" style="margin-right:3px"></i>' + txt + '</span>';
}

async function renderUsers(c) {
  c.innerHTML = '<p style="text-align:center;padding:40px;color:#999">Loading employees...</p>';
  try {
    await _empHydrateActions();   // pt.412 — Edit / Add buttons follow the Permission Center actions
    const [usersRes, branchRes, deptRes, mastersRes, expRes] = await Promise.all([fetch(API+'/users?light=true&_t='+Date.now(), {cache:'no-store'}), fetch(API+'/branches'), fetch(API+'/departments'), fetch(API+'/masters'), fetch(API+'/documents/expiring').catch(()=>null)]);
    if (!usersRes.ok) throw new Error('Failed to load employees (Server returned ' + usersRes.status + ')');
    const usersRaw = await usersRes.json();
    const users = Array.isArray(usersRaw) ? usersRaw : [];
    const branches = await branchRes.json().catch(()=>[]);
    const depts = await deptRes.json().catch(()=>[]);
    const mastersData = await mastersRes.json().catch(()=>[]);
    window._portalBranches = branches;
    window._portalDepts = depts;
    window._portalUsers = users;
    window._allUsersCache = users;
    window._portalMasters = mastersData;
    // pt.224 — expiring-doc map (reuses /documents/expiring which honours the configured thresholds).
    let expMap = {};
    try {
      const ed = expRes && expRes.ok ? await expRes.json() : null;
      ((ed && ed.documents) || []).forEach(d => {
        const k = d.employee_id; if (!k) return;
        if (!expMap[k]) expMap[k] = {};
        const t = (d.document_type || '').toLowerCase();
        if (t.indexOf('passport') >= 0) expMap[k].passport = d;
        else if (t.indexOf('visa') >= 0) expMap[k].visa = d;
      });
    } catch (e) {}
    window._portalExpMap = expMap;
    const roleColors = {superadmin:'#7C3AED',hr:'#EC4899',coo:'#F59E0B',chairman:'#6366F1',director:'#3B82F6',hod:'#06B6D4',manager:'#10B981',employee:'#6B7280'};
    
    const activeCount = users.filter(u => u.is_active !== false).length;
    const inactiveCount = users.filter(u => u.is_active === false).length;
    const _real = users.filter(u => !u.is_test_account);  // pt.528 — QA test accounts are never counted as missing mobile / e-mail / visa / passport
    const noMobileCount = _real.filter(u => !(u.official_mobile && String(u.official_mobile).trim())).length;
    const noEmailCount = _real.filter(u => !((u.work_email && String(u.work_email).trim()) || (u.email && String(u.email).trim()))).length;
    const noPassportCount = _real.filter(u => !(u.passport_expiry && String(u.passport_expiry).trim())).length;
    const noVisaCount = _real.filter(u => !(u.visa_expiry && String(u.visa_expiry).trim())).length;
    const passExpSoonCount = users.filter(u => expMap[u.employee_id] && expMap[u.employee_id].passport).length;
    const visaExpSoonCount = users.filter(u => expMap[u.employee_id] && expMap[u.employee_id].visa).length;

    let html = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">';
    html += '<h3 style="margin:0">Employee Management ('+users.length+')</h3>';
    html += '<div style="display:flex;gap:8px"><input id="user-search" placeholder="Search by name or ID..." style="padding:8px 12px;border:1px solid #F0D4DB;border-radius:6px;width:250px" oninput="filterUsers()">';
    const _full = _empCanViewFull();
    if(_empCanImport()) html += '<button class="btn" style="font-size:12px;background:#8B5CF6;color:#fff" onclick="showImportEmployeeModal()" data-testid="emp-import-btn">Import Excel</button>';  // pt.579 — HR (Jiji 110) imports too
    if(_empCanAdd()) html += '<button class="btn btn-primary" onclick="showCreateEmployeeForm()" data-testid="emp-add-btn">+ Add Employee</button>';  // pt.340 — HR (110) adds joiners too (backend: employees.add permission)
    if(window.JoinerKits && (_full || ['hr','superadmin'].includes(String(currentUser.role||'').toLowerCase()) || currentUser.is_admin)) html += '<button class="btn" style="font-size:12px;background:#0F6E9E;color:#fff" onclick="JoinerKits.open()" data-testid="emp-joiner-kits-btn">🧰 New-joiner kits</button>';  // pt.338
    html += '</div></div>';
    html += '<div id="emp-visa-missing-slot"></div>';
    if(_full) html += '<div id="emp-hierarchy-slot" data-testid="emp-hierarchy-slot"></div>';
    if(_full) html += '<div id="emp-signature-slot" data-testid="emp-signature-slot"></div>';  // pt.346
    if(_empCanSharedMobiles()) html += '<div id="emp-shared-mobiles-slot" data-testid="emp-shared-mobiles-slot"></div>';  // pt.604
    html += _empExportBar(users);

    // Status filter tabs
    html += '<div style="display:flex;gap:6px;margin-bottom:14px" id="status-filter-tabs">';
    html += '<button class="btn status-filter-btn" data-filter="all" onclick="filterByStatus(\'all\')" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#E5E7EB;color:#333;border:none;cursor:pointer">All ('+users.length+')</button>';
    html += '<button class="btn status-filter-btn active-filter" data-filter="active" onclick="filterByStatus(\'active\')" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#C04365;color:#fff;border:none;cursor:pointer">Active ('+activeCount+')</button>';
    if(_full) {
    html += '<button class="btn status-filter-btn" data-filter="nomobile" data-restbg="#FEF3C7" data-restfg="#92400E" onclick="filterByStatus(\'nomobile\')" title="Show only staff with no Official Mobile — OTP login & WhatsApp alerts may not reach them" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#FEF3C7;color:#92400E;border:1px solid #FCD34D;cursor:pointer"><i class="fas fa-mobile-screen-button" style="margin-right:4px"></i>No Mobile ('+noMobileCount+')</button>';
    html += '<button class="btn status-filter-btn" data-filter="noemail" data-restbg="#FFEDD5" data-restfg="#9A3412" onclick="filterByStatus(\'noemail\')" title="Show only staff with no Official Email" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#FFEDD5;color:#9A3412;border:1px solid #FDBA74;cursor:pointer"><i class="fas fa-envelope" style="margin-right:4px"></i>No Email ('+noEmailCount+')</button>';
    html += '<button class="btn status-filter-btn" data-filter="nopassport" data-restbg="#DBEAFE" data-restfg="#1E40AF" onclick="filterByStatus(\'nopassport\')" title="Show only staff with no Passport Expiry date on file" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#DBEAFE;color:#1E40AF;border:1px solid #93C5FD;cursor:pointer"><i class="fas fa-passport" style="margin-right:4px"></i>No Passport Exp ('+noPassportCount+')</button>';
    html += '<button class="btn status-filter-btn" data-filter="novisa" data-restbg="#EDE9FE" data-restfg="#5B21B6" onclick="filterByStatus(\'novisa\')" title="Show only staff with no Visa Expiry date on file" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#EDE9FE;color:#5B21B6;border:1px solid #C4B5FD;cursor:pointer"><i class="fas fa-id-card" style="margin-right:4px"></i>No Visa Exp ('+noVisaCount+')</button>';
    html += '<button class="btn status-filter-btn" data-filter="passexp" data-restbg="#FFE4E6" data-restfg="#9F1239" onclick="filterByStatus(\'passexp\')" title="Show only staff whose Passport is expiring soon or expired (per configured thresholds)" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#FFE4E6;color:#9F1239;border:1px solid #FDA4AF;cursor:pointer"><i class="fas fa-passport" style="margin-right:4px"></i>Passport Expiring ('+passExpSoonCount+')</button>';
    html += '<button class="btn status-filter-btn" data-filter="visaexp" data-restbg="#FFE4E6" data-restfg="#9F1239" onclick="filterByStatus(\'visaexp\')" title="Show only staff whose Visa is expiring soon or expired (per configured thresholds)" style="padding:6px 16px;font-size:12px;font-weight:600;border-radius:20px;background:#FFE4E6;color:#9F1239;border:1px solid #FDA4AF;cursor:pointer"><i class="fas fa-id-card" style="margin-right:4px"></i>Visa Expiring ('+visaExpSoonCount+')</button>';
    html += '<button id="send-reminder-btn" data-testid="send-reminder-btn" onclick="openReminderModal()" style="display:none;margin-left:6px;padding:6px 16px;font-size:12px;font-weight:700;border-radius:20px;background:#0F766E;color:#fff;border:none;cursor:pointer"><i class="fas fa-paper-plane" style="margin-right:5px"></i>Send reminder</button>';
    html += '<button id="reminder-history-btn" data-testid="reminder-history-btn" onclick="openReminderHistory()" title="See who was nudged for what and when" style="margin-left:6px;padding:6px 14px;font-size:12px;font-weight:600;border-radius:20px;background:#fff;color:#0F766E;border:1px solid #99F6E4;cursor:pointer"><i class="fas fa-clock-rotate-left" style="margin-right:5px"></i>Reminder log</button>';
    }
    html += '</div>';
    
    html += '<div style="overflow-x:auto"><table id="users-table"><tr><th>SI No</th><th>Employee ID</th><th>Name</th>'+(_full?'<th>Email</th>':'')+'<th>Role</th><th>Designation</th><th>Department</th><th>Branch</th><th>Status</th><th>Actions</th></tr>';
    if(!_full) html += '<tr><td colspan="9" data-testid="emp-list-privacy-note" style="background:#FFF7ED;color:#9A3412;font-size:12px;padding:8px 12px;border-bottom:1px solid #FED7AA"><i class="fas fa-lock" style="margin-right:6px"></i>Directory view — contact numbers, e-mail, date of birth, documents and salary are private to HR (JIJI), 007 and SuperAdmin.</td></tr>';
    users.forEach((u,i) => {
      // Defensive null guards for all fields used in rendering
      u.name = u.name || 'Unknown';
      u.role = u.role || 'employee';
      u.employee_id = u.employee_id || '';
      u.designation = u.designation || '';
      u.department = u.department || '';
      u.branch_id = u.branch_id || '';
      const brName = branches.find(b=>b.branch_id===u.branch_id)?.name || u.branch_id || '-';
      const color = roleColors[(u.role||'').toLowerCase()]||'#999';
      const isActive = u.is_active !== false;
      const rowBg = isActive ? '' : 'style="opacity:0.5;background:#F9FAFB"';
      const _qa = !!u.is_test_account;
      const _noMobile = !_qa && !(u.official_mobile && String(u.official_mobile).trim());
      const _noEmail = !_qa && !((u.work_email && String(u.work_email).trim()) || (u.email && String(u.email).trim()));
      const _noPassport = !_qa && !(u.passport_expiry && String(u.passport_expiry).trim());
      const _noVisa = !_qa && !(u.visa_expiry && String(u.visa_expiry).trim());
      const _pExp = (window._portalExpMap || {})[u.employee_id] && window._portalExpMap[u.employee_id].passport;
      const _vExp = (window._portalExpMap || {})[u.employee_id] && window._portalExpMap[u.employee_id].visa;
      const _mobBadge = _noMobile ? ' <span class="no-mobile-badge" data-testid="no-mobile-badge-'+u.employee_id+'" title="No Official Mobile on file — OTP login & WhatsApp alerts may not reach this staffer" style="display:inline-block;background:#FEF3C7;color:#92400E;border:1px solid #FCD34D;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle;white-space:nowrap"><i class="fas fa-mobile-screen-button" style="margin-right:3px"></i>No Mobile</span>' : '';
      const _emailBadge = _noEmail ? ' <span class="no-email-badge" data-testid="no-email-badge-'+u.employee_id+'" title="No Official Email on file" style="display:inline-block;background:#FFEDD5;color:#9A3412;border:1px solid #FDBA74;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle;white-space:nowrap"><i class="fas fa-envelope" style="margin-right:3px"></i>No Email</span>' : '';
      const _passBadge = _expBadgePill(_pExp, 'Passport', 'fa-passport', u.employee_id);
      const _visaBadge = _expBadgePill(_vExp, 'Visa', 'fa-id-card', u.employee_id);
      html += '<tr class="user-row" data-eid="'+u.employee_id+'" data-search="'+(u.name+' '+u.employee_id).toLowerCase()+'" data-status="'+(isActive?'active':'inactive')+'" data-branch="'+String(u.branch_id||'').toUpperCase()+'" data-dept="'+String(u.department||'').trim().toUpperCase()+'" data-empstatus="'+String(u.employment_category||'').trim().toUpperCase()+'" data-mobile="'+(_noMobile?'no':'yes')+'" data-email="'+(_noEmail?'no':'yes')+'" data-passport="'+(_noPassport?'no':'yes')+'" data-visa="'+(_noVisa?'no':'yes')+'" data-passexp="'+(_pExp?'yes':'no')+'" data-visaexp="'+(_vExp?'yes':'no')+'" '+rowBg+'><td>'+(i+1)+'</td><td><strong>'+u.employee_id+'</strong></td><td>'+u.name+(_full?_mobBadge+_emailBadge+_passBadge+_visaBadge:'')+'</td>'+(_full?'<td style="font-size:12px">'+(u.work_email||u.email||'-')+'</td>':'');
      html += '<td><span style="background:'+color+'20;color:'+color+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+u.role.toUpperCase()+'</span>';
      if(u.is_admin) html += ' <span style="background:#C04365;color:#fff;padding:2px 6px;border-radius:4px;font-size:10px;font-weight:600">ADMIN</span>';
      if(_full) html += '<div class="acc-badges" data-eid="'+u.employee_id+'" data-testid="acc-badges-'+u.employee_id+'" style="display:flex;flex-wrap:wrap;gap:3px;margin-top:4px;max-width:260px">'+_accPortalBadge(u)+'</div>';
      html += '</td>';
      html += '<td style="font-size:12px">'+(u.designation||'-')+'</td><td>'+(u.department||'-')+'</td><td>'+brName+'</td>';
      html += '<td style="white-space:nowrap">'+(isActive?'<span style="color:#10B981;font-weight:600">Active</span>':'<span style="color:#EF4444;font-weight:600">Disabled</span>')+_empStatusBadge(u)+'</td>';
      html += '<td><div class="emp-actions" data-testid="emp-actions-'+u.employee_id+'" style="display:flex;flex-wrap:wrap;gap:4px;min-width:280px;max-width:430px"><button class="btn btn-info" style="padding:4px 8px;font-size:11px" data-testid="emp-view-btn-'+u.employee_id+'" onclick="viewEmployee(\''+u.employee_id+'\')">View</button> ';
      if(_empCanEdit()) {
        html += '<button class="btn btn-primary" style="padding:4px 8px;font-size:11px" data-testid="emp-edit-btn-'+u.employee_id+'" onclick="editEmployee(\''+u.employee_id+'\')">Edit</button> ';
        html += '<button class="btn" style="padding:4px 8px;font-size:11px;background:#8B5CF6;color:#fff" data-testid="emp-reset-pwd-btn-'+u.employee_id+'" onclick="resetPasswordPrompt(\''+u.employee_id+'\')">Reset Pwd</button> ';
      }
      if(_empCanManageSessions()) {
        html += '<button class="btn" style="padding:4px 8px;font-size:11px;background:#0F766E;color:#fff" onclick="showEmployeeSessions(\''+u.employee_id+'\',\''+String(u.name||'').replace(/'/g,'')+'\')" title="Active sign-ins on phones / browsers" data-testid="emp-sessions-btn-'+u.employee_id+'"><i class="fas fa-mobile-screen" style="margin-right:4px"></i>Sessions</button> ';
      }
      if(currentUser.is_admin || _empHas('update')) {
        if(isActive) {
          html += '<button class="btn" style="padding:4px 8px;font-size:11px;background:#F97316;color:#fff" data-testid="emp-disable-btn-'+u.employee_id+'" onclick="toggleEmployee(\''+u.employee_id+'\',false)">Disable</button>';
        } else {
          html += '<button class="btn btn-success" style="padding:4px 8px;font-size:11px" data-testid="emp-enable-btn-'+u.employee_id+'" onclick="toggleEmployee(\''+u.employee_id+'\',true)">Enable</button>';
        }
      }
      if(_empCanEdit() && isActive) html += ' ' + _empWelcomeBtn(u);  // pt.579 — onboarding WhatsApp, sent only when tapped
      if(currentUser.employee_id === 'superadmin') {
        const adminBtnStyle = u.is_admin ? 'background:#C04365;color:#fff' : 'background:#E5E7EB;color:#666';
        html += ' <button class="btn" style="padding:4px 8px;font-size:10px;'+adminBtnStyle+'" onclick="toggleAdminAccess(\''+u.employee_id+'\','+(!u.is_admin)+')" title="'+(u.is_admin?'Revoke':'Grant')+' Admin Access">'+(u.is_admin?'Admin ON':'Admin OFF')+'</button>';
      }
      // Portal Access button — per-module portal access (Accounts team etc.); the pill shows how many modules are granted.
      if(currentUser.employee_id === 'superadmin' || currentUser.employee_id === '007') {  // pt.579 — Javeed grants portal access too
        const paCount = Array.isArray(u.portal_access) ? u.portal_access.length : 0;
        const paStyle = paCount > 0 ? 'background:#0EA5E9;color:#fff' : 'background:#E5E7EB;color:#666';
        const paLabel = paCount > 0 ? ('Portal: ' + paCount) : 'Portal Access';
        html += ' <button class="btn" style="padding:4px 8px;font-size:10px;'+paStyle+'" data-testid="emp-portal-access-btn-'+u.employee_id+'" onclick="showPortalAccessModal(\''+u.employee_id+'\',\''+(u.name||'').replace(/\'/g, '')+'\')" title="Set per-module portal access (e.g. Accounts team)">'+paLabel+'</button>';
      }
      html += '</div></td></tr>';
    });
    html += '</table></div></div><style>.emp-actions .btn{white-space:nowrap}</style>';
    html += '<div id="employee-modal-area"></div>';
    c.innerHTML = html;
    // Default to Active tab on load
    filterByStatus('active');
    if(_full) { _loadHierarchyCheck(); _loadSignatureGaps(); _loadAccessBadges(); }
    if(_empCanSharedMobiles()) _loadSharedMobiles();
  } catch(e) { c.innerHTML = '<div class="card"><p style="color:red">Error: '+e.message+'</p></div>'; }
}

// pt.303 — Reporting hierarchy check (HR allow-list): staff whose Director is not their
// store's Branch-Management Director / a global role / inactive, with one-tap fix.
// pt.452 — also their Manager (store staff). One row per person; Fix sets both store heads.
const _HIER_ISSUE = {
  global_role: ['Reports to a global role (COO / MD / Chairman / HR) instead of the store director', '#B45309', '#FEF3C7'],
  mismatch:    ['Director differs from Branch Management', '#9F1239', '#FFE4E6'],
  inactive:    ['Director is inactive / resigned', '#6B7280', '#F3F4F6'],
  unknown:     ['Director ID not found', '#6B7280', '#F3F4F6'],
  missing:     ['No director set', '#1E40AF', '#DBEAFE'],
  manager_mismatch: ['Manager differs from Branch Management', '#9F1239', '#FFE4E6'],
  manager_inactive: ['Manager is inactive / resigned', '#6B7280', '#F3F4F6'],
  manager_unknown:  ['Manager ID not found', '#6B7280', '#F3F4F6'],
  manager_missing:  ['No manager set', '#1E40AF', '#DBEAFE'],
};
function _hierHead(id, name, role) {
  return id ? _empEsc(name || id) + ' <span style="color:#6B7280">(' + _empEsc(id) + (role ? ' · ' + _empEsc(role) : '') + ')</span>' : '<span style="color:#9CA3AF">—</span>';
}
async function _loadHierarchyCheck() {
  const slot = document.getElementById('emp-hierarchy-slot');
  if (!slot) return;
  try {
    const r = await fetch(API + '/employees/hierarchy-audit?_t=' + Date.now(), {cache: 'no-store'});
    if (!r.ok) { slot.innerHTML = ''; return; }
    const d = await r.json();
    window._hierAudit = d;
    const rows = d.rows || [];
    if (!rows.length) {
      slot.innerHTML = '<div data-testid="emp-hierarchy-ok" style="display:flex;align-items:center;gap:8px;background:#ECFDF5;border:1px solid #A7F3D0;color:#065F46;border-radius:8px;padding:8px 12px;margin-bottom:12px;font-size:12px"><i class="fas fa-sitemap"></i><b>Reporting hierarchy check:</b> every store employee reports to their store\'s Branch-Management Manager and Director.</div>';
      return;
    }
    const open = !!window._hierOpen;
    let h = '<div class="card" data-testid="emp-hierarchy-panel" style="border:1px solid #FCD34D;background:#FFFBEB;margin-bottom:12px;padding:10px 14px">';
    h += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">';
    h += '<button data-testid="emp-hierarchy-toggle" onclick="window._hierOpen=!window._hierOpen;_renderHierarchyPanel()" style="background:none;border:none;cursor:pointer;color:#92400E;font-weight:700;font-size:13px;padding:0;display:flex;align-items:center;gap:8px"><i class="fas fa-sitemap"></i>Reporting hierarchy check — ' + rows.length + ' to review<i class="fas fa-chevron-' + (open ? 'up' : 'down') + '" style="font-size:11px"></i></button>';
    h += '<span style="font-size:12px;color:#92400E;flex:1">Manager / Director ≠ the store\'s Branch-Management heads. Fix sets the store heads (used for rosters, Set Targets and Performance Review scope). A transfer now switches them automatically.</span>';
    if (d.fixable) h += '<button data-testid="emp-hierarchy-fix-all" class="btn" onclick="_fixHierarchy(null)" style="font-size:12px;background:#0F766E;color:#fff;padding:6px 12px;border-radius:20px"><i class="fas fa-wand-magic-sparkles" style="margin-right:5px"></i>Fix all (' + d.fixable + ')</button>';
    h += '</div>';
    if (open) {
      h += '<table style="width:100%;margin-top:10px;font-size:12px;background:#fff;border-radius:6px"><tr><th style="text-align:left">Employee</th><th style="text-align:left">Store</th><th style="text-align:left">Role</th><th style="text-align:left">Issue</th><th style="text-align:left">Now</th><th style="text-align:left">Should be</th><th></th></tr>';
      rows.forEach(r => {
        h += '<tr data-testid="emp-hierarchy-row-' + _empEsc(r.employee_id) + '">';
        h += '<td><b>' + _empEsc(r.name) + '</b> <span style="color:#6B7280">(' + _empEsc(r.employee_id) + ')</span></td>';
        h += '<td>' + _empEsc(r.branch || '-') + '</td>';
        h += '<td>' + _empEsc(r.role || '') + (r.designation ? '<div style="color:#6B7280;font-size:11px">' + _empEsc(r.designation) + '</div>' : '') + '</td>';
        h += '<td>' + (r.issues || [r.issue]).filter(Boolean).map(k => { const meta = _HIER_ISSUE[k] || [k, '#374151', '#F3F4F6']; return '<div style="margin:2px 0"><span style="background:' + meta[2] + ';color:' + meta[1] + ';border-radius:10px;padding:2px 8px;font-size:11px;font-weight:600">' + _empEsc(meta[0]) + '</span></div>'; }).join('') + '</td>';
        let now = '', should = '';
        if (r.manager_issue) { now += '<div><span style="color:#6B7280">Mgr:</span> ' + _hierHead(r.manager_id, r.manager_name) + '</div>'; should += '<div><span style="color:#6B7280">Mgr:</span> ' + (r.expected_manager_id ? _hierHead(r.expected_manager_id, r.expected_manager_name) : '<span style="color:#9CA3AF">no store manager set in Branch Management</span>') + '</div>'; }
        if (r.issue) { now += '<div><span style="color:#6B7280">Dir:</span> ' + _hierHead(r.director_id, r.director_name, r.director_role) + '</div>'; should += '<div><span style="color:#6B7280">Dir:</span> ' + (r.expected_director_id ? _hierHead(r.expected_director_id, r.expected_director_name) : '<span style="color:#9CA3AF">no store director set in Branch Management</span>') + '</div>'; }
        h += '<td>' + now + '</td><td>' + should + '</td>';
        h += '<td>' + (r.fix_available ? '<button data-testid="emp-hierarchy-fix-' + _empEsc(r.employee_id) + '" class="btn" onclick="_fixHierarchy(\'' + _empEsc(r.employee_id) + '\')" style="font-size:11px;background:#0F766E;color:#fff;padding:4px 10px;border-radius:14px">Fix</button>' : '') + '</td>';
        h += '</tr>';
      });
      h += '</table>';
    }
    h += '</div>';
    slot.innerHTML = h;
  } catch (e) { slot.innerHTML = ''; }
}
function _renderHierarchyPanel() { _loadHierarchyCheck(); }
async function _fixHierarchy(eid) {
  const d = window._hierAudit || {rows: []};
  const rows = eid ? d.rows.filter(r => r.employee_id === eid) : d.rows.filter(r => r.fix_available);
  if (!rows.length) return;
  const lines = rows.slice(0, 12).map(r => {
    const parts = [];
    if (r.manager_issue && r.expected_manager_id) parts.push('manager ' + (r.manager_name || r.manager_id || '—') + ' → ' + (r.expected_manager_name || r.expected_manager_id));
    if (r.issue && r.expected_director_id) parts.push('director ' + (r.director_name || r.director_id || '—') + ' → ' + (r.expected_director_name || r.expected_director_id));
    return '• ' + r.name + ' (' + r.employee_id + ', ' + r.branch + '): ' + parts.join('; ');
  }).join('\n');
  if (!confirm('Set the Branch-Management store heads for ' + rows.length + ' employee' + (rows.length === 1 ? '' : 's') + '?\n\n' + lines + (rows.length > 12 ? '\n…' : ''))) return;
  try {
    const r = await fetch(API + '/employees/hierarchy-audit/fix', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(eid ? {employee_ids: [eid]} : {all: true})});
    const res = await r.json();
    if (!r.ok) throw new Error(res.detail || 'Fix failed');
    window._hierOpen = true;
    await _loadHierarchyCheck();
    if (typeof showToast === 'function') showToast('Reporting hierarchy fixed for ' + res.fixed + ' employee' + (res.fixed === 1 ? '' : 's'));
  } catch (e) { alert(e.message); }
}

function filterUsers() {
  const q = document.getElementById('user-search').value.toLowerCase();
  const activeFilter = document.querySelector('.status-filter-btn.active-filter')?.dataset.filter || 'all';
  // pt.265 — the Branch / Department / Employment-status selects filter the LIST too (same ones the export uses)
  const _sel = (id) => { const el = document.getElementById(id); return el && el.value ? el.value.toUpperCase() : ''; };
  const fBranch = _sel('emp-export-branch'), fDept = _sel('emp-export-dept'), fEmp = _sel('emp-export-status');
  let shown = 0, total = 0;
  document.querySelectorAll('.user-row').forEach(r => {
    total++;
    const matchSearch = !q || r.dataset.search.includes(q);
    const matchSel = (!fBranch || r.dataset.branch === fBranch) && (!fDept || r.dataset.dept === fDept) && (!fEmp || r.dataset.empstatus === fEmp);
    let matchStatus;
    if (activeFilter === 'nomobile') matchStatus = r.dataset.mobile === 'no';
    else if (activeFilter === 'noemail') matchStatus = r.dataset.email === 'no';
    else if (activeFilter === 'nopassport') matchStatus = r.dataset.passport === 'no';
    else if (activeFilter === 'novisa') matchStatus = r.dataset.visa === 'no';
    else if (activeFilter === 'passexp') matchStatus = r.dataset.passexp === 'yes';
    else if (activeFilter === 'visaexp') matchStatus = r.dataset.visaexp === 'yes';
    else matchStatus = activeFilter === 'all' || r.dataset.status === activeFilter;
    const show = matchSearch && matchStatus && matchSel;
    r.style.display = show ? '' : 'none';
    if (show) shown++;
  });
  const cnt = document.getElementById('emp-list-count');
  if (cnt) { cnt.textContent = (fBranch || fDept || fEmp || q) ? 'Showing ' + shown + ' of ' + total : ''; cnt.style.display = cnt.textContent ? 'inline' : 'none'; }
}

function filterByStatus(status) {
  // Update active tab styling
  document.querySelectorAll('.status-filter-btn').forEach(btn => {
    if (btn.dataset.filter === status) {
      btn.classList.add('active-filter');
      btn.style.background = '#C04365';
      btn.style.color = '#fff';
    } else {
      btn.classList.remove('active-filter');
      btn.style.background = btn.dataset.restbg || '#E5E7EB';
      btn.style.color = btn.dataset.restfg || '#333';
    }
  });
  // pt.224 — the "Send reminder" button is only relevant for the MISSING-info gaps.
  const _gapMap = { nomobile: 'mobile', noemail: 'email', nopassport: 'passport', novisa: 'visa' };
  const _rbtn = document.getElementById('send-reminder-btn');
  if (_rbtn) {
    if (_gapMap[status]) { _rbtn.style.display = 'inline-block'; _rbtn.dataset.gap = _gapMap[status]; }
    else { _rbtn.style.display = 'none'; }
  }
  filterUsers();
}

const _GAP_TITLE = { mobile: 'Official Mobile', email: 'Official Email', passport: 'Passport expiry date', visa: 'Visa expiry date' };

async function openReminderHistory() {
  const old = document.getElementById('reminder-history-overlay'); if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'reminder-history-overlay';
  ov.setAttribute('data-testid', 'reminder-history-modal');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:20px';
  ov.innerHTML = '<div style="background:#fff;border-radius:16px;max-width:660px;width:100%;padding:22px;max-height:80vh;display:flex;flex-direction:column">' +
    '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px"><h3 style="margin:0;color:#0F172A">Reminder history</h3>' +
    '<button data-testid="reminder-history-close" onclick="document.getElementById(\'reminder-history-overlay\').remove()" style="border:none;background:none;font-size:24px;cursor:pointer;color:#64748B;line-height:1">&times;</button></div>' +
    '<div id="reminder-history-body" style="overflow-y:auto;font-size:13px">Loading…</div></div>';
  document.body.appendChild(ov);
  try {
    const r = await fetch(API + '/staff-reminders/history?limit=50');
    const d = await r.json();
    const body = document.getElementById('reminder-history-body');
    if (!d.history || !d.history.length) { body.innerHTML = '<p style="color:#64748B">No reminders have been sent yet.</p>'; return; }
    let h = '<table style="width:100%;border-collapse:collapse"><tr style="background:#F8FAFC;text-align:left"><th style="padding:8px">When</th><th style="padding:8px">Missing detail</th><th style="padding:8px">Staff</th><th style="padding:8px">Reached</th></tr>';
    d.history.forEach(x => {
      const when = x.at ? new Date(x.at).toLocaleString() : '-';
      const rs = x.results || {}; const st = rs.staff || {};
      const staffOk = (st.email || 0) + (st.whatsapp || 0);
      const supp = (st.suppressed || 0) + ((rs.managers || {}).suppressed || 0) + ((rs.hr || {}).suppressed || 0);
      const reached = 'Staff ' + staffOk + ' · Mgr ' + ((rs.managers || {}).sent || 0) + ' · HR ' + ((rs.hr || {}).sent || 0) + (supp ? ' <span style="color:#B45309">(' + supp + ' suppressed)</span>' : '');
      h += '<tr style="border-top:1px solid #E5E7EB"><td style="padding:8px;white-space:nowrap">' + when + '</td><td style="padding:8px">' + (x.label || x.gap || '') + '</td><td style="padding:8px">' + (x.affected || 0) + '</td><td style="padding:8px;font-size:12px">' + reached + '</td></tr>';
    });
    h += '</table>';
    body.innerHTML = h;
  } catch (e) {
    const body = document.getElementById('reminder-history-body');
    if (body) body.innerHTML = '<p style="color:#DC2626">Failed to load history: ' + e + '</p>';
  }
}

async function openReminderModal() {
  const btn = document.getElementById('send-reminder-btn');
  const gap = btn && btn.dataset.gap;
  if (!gap) return;
  const orig = btn.innerHTML; btn.disabled = true; btn.innerHTML = 'Loading…';
  try {
    const res = await fetch(API + '/staff-reminders/missing-info/preview', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gap, cooldown_hours: 48 })
    });
    const p = await res.json();
    _showReminderModal(gap, p, 48);
  } catch (e) { alert('Failed to load reminder preview: ' + e); }
  btn.disabled = false; btn.innerHTML = orig;
}

// pt.227 — re-fetch the preview when the cooldown window changes so the
// "skipped (recently nudged)" numbers update live.
async function _refreshReminderPreview(gap) {
  const sel = document.getElementById('reminder-cooldown');
  const cd = sel ? parseFloat(sel.value) || 0 : 48;
  try {
    const res = await fetch(API + '/staff-reminders/missing-info/preview', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gap, cooldown_hours: cd })
    });
    const p = await res.json();
    _showReminderModal(gap, p, cd);
  } catch (e) { /* keep current modal */ }
}

function _showReminderModal(gap, p, cooldown) {
  cooldown = (cooldown === undefined || cooldown === null) ? 48 : cooldown;
  const t = p.totals || {};
  const staffCh = (p.staff_reachable || []).reduce((a, s) => {
    (s.channels || []).forEach(c => { a[c.channel] = (a[c.channel] || 0) + 1; }); return a;
  }, {});
  const unreach = (p.unreachable || []);
  const skipped = (p.skipped_cooldown || []);
  const _CD_OPTS = [['0', 'Off'], ['6', '6 hours'], ['12', '12 hours'], ['24', '24 hours'], ['48', '48 hours'], ['72', '72 hours'], ['168', '7 days']];
  const old = document.getElementById('reminder-overlay'); if (old) old.remove();
  const ov = document.createElement('div');
  ov.id = 'reminder-overlay';
  ov.setAttribute('data-testid', 'reminder-modal');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:20px';
  ov.innerHTML =
    '<div style="background:#fff;border-radius:16px;max-width:520px;width:100%;padding:24px;box-shadow:0 20px 60px rgba(0,0,0,0.3)">' +
    '<h3 style="margin:0 0 4px;color:#0F172A">Send "' + (_GAP_TITLE[gap] || gap) + '" reminder</h3>' +
    '<p style="color:#64748B;font-size:13px;margin:0 0 16px">' + (p.affected_count || 0) + ' active staff are missing their ' + (p.label || gap) + '.</p>' +
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 14px;font-size:13px;background:#EFF6FF;border:1px solid #BFDBFE;border-radius:10px;padding:10px 12px">' +
    '<label for="reminder-cooldown" style="font-weight:700;color:#1E40AF"><i class="fas fa-hourglass-half" style="margin-right:5px"></i>Don\'t re-nudge the same person within</label>' +
    '<select id="reminder-cooldown" data-testid="reminder-cooldown" onchange="_refreshReminderPreview(\'' + gap + '\')" style="padding:6px 10px;border:1px solid #93C5FD;border-radius:8px;font-size:13px;font-weight:700;color:#1E3A8A;background:#fff;cursor:pointer">' +
    _CD_OPTS.map(o => '<option value="' + o[0] + '"' + (String(cooldown) === o[0] ? ' selected' : '') + '>' + o[1] + '</option>').join('') +
    '</select></div>' +
    '<div style="background:#F8FAFC;border:1px solid #E5E7EB;border-radius:10px;padding:14px;font-size:13px;line-height:1.9">' +
    '<div><b>Staff to nudge:</b> ' + (t.staff_reachable || 0) + (staffCh.email ? ' · ' + staffCh.email + ' by email' : '') + (staffCh.whatsapp ? ' · ' + staffCh.whatsapp + ' by WhatsApp' : '') + '</div>' +
    (skipped.length ? '<div data-testid="reminder-skipped" style="color:#0369A1"><b>Skipped (recently nudged):</b> ' + skipped.length + ' (' + skipped.map(s => s.name + (s.hours_ago != null ? ' · ' + s.hours_ago + 'h ago' : '')).slice(0, 5).join(', ') + (skipped.length > 5 ? '…' : '') + ')</div>' : '') +
    '<div><b>Managers to inform:</b> ' + (t.managers || 0) + '</div>' +
    '<div><b>HR summary to:</b> ' + (t.hr_recipients || 0) + ' recipient(s)</div>' +
    (unreach.length ? '<div style="color:#B91C1C"><b>Cannot reach directly:</b> ' + unreach.length + ' (' + unreach.map(u => u.name).slice(0, 5).join(', ') + (unreach.length > 5 ? '…' : '') + ') — included in the manager & HR summaries</div>' : '') +
    '</div>' +
    '<div style="display:flex;gap:10px;justify-content:flex-end;margin-top:20px">' +
    '<button data-testid="reminder-cancel-btn" onclick="document.getElementById(\'reminder-overlay\').remove()" style="padding:9px 18px;border-radius:10px;border:1px solid #CBD5E1;background:#fff;color:#334155;font-weight:600;cursor:pointer">Cancel</button>' +
    '<button data-testid="reminder-send-btn" id="reminder-send-btn" onclick="_confirmSendReminder(\'' + gap + '\')" style="padding:9px 18px;border-radius:10px;border:none;background:#0F766E;color:#fff;font-weight:700;cursor:pointer">Send now</button>' +
    '</div>' +
    '<div id="reminder-result" style="margin-top:14px;font-size:13px"></div>' +
    '</div>';
  document.body.appendChild(ov);
}

async function _confirmSendReminder(gap) {
  const sb = document.getElementById('reminder-send-btn');
  const rd = document.getElementById('reminder-result');
  const sel = document.getElementById('reminder-cooldown');
  const cd = sel ? parseFloat(sel.value) || 0 : 0;
  if (sb) { sb.disabled = true; sb.innerHTML = 'Sending…'; }
  try {
    const res = await fetch(API + '/staff-reminders/missing-info/send', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gap, dry_run: false, cooldown_hours: cd })
    });
    const r = await res.json();
    const st = r.results && r.results.staff || {};
    const supp = (st.suppressed || 0) + ((r.results && r.results.managers && r.results.managers.suppressed) || 0) + ((r.results && r.results.hr && r.results.hr.suppressed) || 0);
    const skipNote = (r.skipped_cooldown ? ' · Skipped ' + r.skipped_cooldown + ' (recently nudged)' : '');
    let msg;
    if (supp > 0 && (st.email || 0) + (st.whatsapp || 0) === 0) {
      msg = '<div style="background:#FEF9C3;color:#854D0E;border:1px solid #FDE68A;padding:10px;border-radius:8px">Preview environment — sends were <b>suppressed</b> (' + supp + ').' + skipNote + ' On the live site these will be delivered.</div>';
    } else {
      msg = '<div style="background:#DCFCE7;color:#166534;border:1px solid #86EFAC;padding:10px;border-radius:8px">Sent ✓ — Staff: ' + (st.email || 0) + ' email, ' + (st.whatsapp || 0) + ' WhatsApp · Managers: ' + ((r.results.managers || {}).sent || 0) + ' · HR: ' + ((r.results.hr || {}).sent || 0) + skipNote + '</div>';
    }
    if (rd) rd.innerHTML = msg;
    if (sb) { sb.style.display = 'none'; }
  } catch (e) {
    if (rd) rd.innerHTML = '<div style="color:#B91C1C">Failed to send: ' + e + '</div>';
    if (sb) { sb.disabled = false; sb.innerHTML = 'Send now'; }
  }
}

// pt.289 — full employee records (contacts, DOB, documents, salary, edit/reset) open only for
// the profile allow-list: 007, JIJI (110) and SuperAdmin. Everyone else gets the directory view.
function _empActs(){ return Array.isArray((currentUser||{}).employees_actions) ? currentUser.employees_actions : []; }
function _empHas(a){ return _empActs().includes(a); }   // pt.412 — Permission Center "Employees (HR & Team)" actions held by the viewer
function _empCanViewFull(){
  try {
    const id = String((currentUser||{}).employee_id||'');
    const r = String((currentUser||{}).role||'').toLowerCase();
    return !!(currentUser && (r === 'superadmin' || id === 'superadmin' || id === '007' || id === '110' || _empHas('update')));
  } catch(e){ return false; }
}
function _empCanEdit(){ return !!(currentUser && ((currentUser.is_admin && _empCanViewFull()) || _empHas('update'))); }
function _empCanAdd(){ return !!(currentUser && (_empCanViewFull() || _empHas('add'))); }
function _empCanImport(){
  const id = String((currentUser||{}).employee_id||''), r = String((currentUser||{}).role||'').toLowerCase();
  return !!(currentUser && (r === 'superadmin' || id === 'superadmin' || id === '007' || id === '110' || r === 'hr' || (currentUser.is_admin && _empHas('update'))));
}
async function _empHydrateActions(){
  // The portal's cached login payload has no RBAC actions; pull them once per load (refreshCurrentUserAccess keeps them fresh).
  if (!currentUser || Array.isArray(currentUser.employees_actions)) return;
  try {
    const r = await fetch(API+'/users/'+encodeURIComponent(currentUser.employee_id)+'/portal-access?requester_id='+encodeURIComponent(currentUser.employee_id));
    if (r.ok) { const d = await r.json(); currentUser.employees_actions = d.employees_actions || []; localStorage.setItem('portal_user', JSON.stringify(currentUser)); }
  } catch(e) {}
}

// pt.519 — photo (data URI) or the initial; signature image needs the ?_tk= download token (an <img> cannot send the Bearer header)
function _empAvatar(u, size, font, tid) {
  const box = 'width:'+size+'px;height:'+size+'px;border-radius:50%;background:rgba(255,255,255,0.2);display:flex;align-items:center;justify-content:center;font-size:'+font+'px;font-weight:700;color:#fff;overflow:hidden;flex-shrink:0';
  const inner = u.profile_picture ? '<img src="'+u.profile_picture+'" alt="photo" style="width:100%;height:100%;object-fit:cover">' : ((u.name||'?').charAt(0).toUpperCase());
  return '<div data-testid="'+tid+'" style="'+box+'">'+inner+'</div>';
}
function _empSigImg(eid, v) {
  return '<img data-testid="emp-signature-img" src="'+authUrl(API+'/users/'+encodeURIComponent(eid)+'/signature?v='+encodeURIComponent(v||Date.now()))+'" style="max-width:100%;max-height:100%" alt="signature">';
}

async function viewEmployeeQuick(eid) {
  try {
    const res = await fetch(API+'/users/'+eid);
    const u = await res.json();
    const branches = window._portalBranches || [];
    const brName = branches.find(b=>b.branch_id===u.branch_id)?.name || u.branch_id || '-';
    const isActive = u.is_active !== false;
    const row = function(l, v){ return '<div style="padding:8px 0"><div style="font-size:11px;color:#999;text-transform:uppercase;letter-spacing:0.3px;margin-bottom:2px">'+l+'</div><div style="font-size:14px;color:#1F2937;font-weight:500">'+(v||'<span style=color:#CCC>—</span>')+'</div></div>'; };
    let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px" onclick="if(event.target===this)closeEmployeeModal()">';
    html += '<div style="max-width:560px;margin:40px auto;background:#fff;border-radius:12px;overflow:hidden" data-testid="emp-quick-card">';
    html += '<div style="background:linear-gradient(135deg,#C04365,#8B1A3A);padding:24px 28px;color:#fff;display:flex;justify-content:space-between;align-items:flex-start">';
    html += '<div style="display:flex;align-items:center;gap:14px">'+_empAvatar(u, 56, 24, 'emp-quick-avatar');
    html += '<div><h2 style="margin:0;font-size:20px;font-weight:700">'+(u.name||'Unknown')+'</h2><div style="margin-top:3px;opacity:0.9;font-size:13px" data-testid="emp-quick-id">Employee ID '+(u.employee_id||eid)+' · '+String(u.role||'employee').toUpperCase()+'</div></div></div>';
    html += '<button style="background:none;border:none;color:#fff;font-size:24px;cursor:pointer;padding:0 4px" onclick="closeEmployeeModal()">&times;</button></div>';
    html += '<div style="padding:20px 28px"><div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px 16px">';
    html += row('Designation', u.designation) + row('Department', u.department) + row('Branch', brName) + row('Status', isActive ? '<span style="color:#10B981;font-weight:600">Active</span>' : '<span style="color:#EF4444;font-weight:600">Disabled</span>');
    html += row('Joining Date', u.date_of_joining ? fmtDate(u.date_of_joining) : '') + row('Employment Type', u.employment_type);
    html += '</div>';
    html += '<div data-testid="emp-quick-privacy-note" style="margin-top:14px;font-size:12px;color:#9A3412;background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;padding:8px 10px"><i class="fas fa-lock" style="margin-right:6px"></i>Contact numbers, e-mail, date of birth, documents and salary are private to HR (JIJI), 007 and SuperAdmin.</div>';
    html += '</div></div></div>';
    document.getElementById('employee-modal-area').innerHTML = html;
  } catch(e) { alert('Error loading profile: '+e.message); }
}

async function viewEmployee(eid) {
  if(!_empCanViewFull()) return viewEmployeeQuick(eid);
  try {
    if (_dlStale()) await _refreshDownloadToken();  // pt.519 — signature <img> needs a live ?_tk=
    const res = await fetch(API+'/users/'+eid);
    const u = await res.json();
    if(u && u.restricted) return viewEmployeeQuick(eid);
    // Defensive null guards
    u.name = u.name || 'Unknown';
    u.role = u.role || 'employee';
    u.employee_id = u.employee_id || eid;
    const branches = window._portalBranches || [];
    const brName = branches.find(b=>b.branch_id===u.branch_id)?.name || u.branch_id || '-';
    const isActive = u.is_active !== false;
    const roleColors = {superadmin:'#7C3AED',hr:'#EC4899',coo:'#F59E0B',chairman:'#6366F1',director:'#3B82F6',hod:'#06B6D4',manager:'#10B981',employee:'#6B7280'};
    const color = roleColors[u.role]||'#6B7280';

    let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px" onclick="if(event.target===this)closeEmployeeModal()">';
    html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:0;overflow:hidden">';

    // Profile Header
    html += '<div style="background:linear-gradient(135deg,#C04365,#8B1A3A);padding:28px 32px;color:#fff">';
    html += '<div style="display:flex;justify-content:space-between;align-items:flex-start">';
    html += '<div><div style="display:flex;align-items:center;gap:14px">';
    html += _empAvatar(u, 64, 28, 'emp-view-avatar');
    html += '<div><h2 style="margin:0;font-size:22px;font-weight:700">'+u.name+'</h2>';
    html += '<div style="margin-top:4px;opacity:0.9;font-size:13px" data-testid="emp-view-id">Employee ID '+u.employee_id+'</div></div></div>';
    html += '<div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">';
    html += '<span style="background:rgba(255,255,255,0.2);padding:4px 12px;border-radius:20px;font-size:12px;font-weight:600">'+u.role.toUpperCase()+'</span>';
    if(u.designation) html += '<span style="background:rgba(255,255,255,0.15);padding:4px 12px;border-radius:20px;font-size:12px">'+u.designation+'</span>';
    html += '<span style="background:'+(isActive?'rgba(16,185,129,0.3)':'rgba(239,68,68,0.3)')+';padding:4px 12px;border-radius:20px;font-size:12px;font-weight:600">'+(isActive?'Active':'Disabled')+'</span>';
    html += '</div></div>';
    html += '<div style="display:flex;gap:8px"><button class="btn" style="background:rgba(255,255,255,0.2);color:#fff;border:none;padding:6px 14px;font-size:12px" onclick="editEmployee(\''+u.employee_id+'\')">Edit</button>';
    html += '<button style="background:none;border:none;color:#fff;font-size:24px;cursor:pointer;padding:0 4px" onclick="closeEmployeeModal()">&times;</button></div>';
    html += '</div></div>';

    // Body content
    html += '<div style="padding:24px 32px">';

    // Section helper
    function section(title, rows) {
      let s = '<div style="margin-bottom:24px"><h4 style="color:#C04365;margin:0 0 12px;font-size:14px;text-transform:uppercase;letter-spacing:0.5px;border-bottom:2px solid #F8E8EC;padding-bottom:6px">'+title+'</h4>';
      s += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">';
      rows.forEach(function(r){
        s += '<div style="padding:8px 0"><div style="font-size:11px;color:#999;text-transform:uppercase;letter-spacing:0.3px;margin-bottom:2px">'+r[0]+'</div><div style="font-size:14px;color:#1F2937;font-weight:500">'+(r[1]||'<span style=color:#CCC>—</span>')+'</div></div>';
      });
      s += '</div></div>';
      return s;
    }

    // Contact
    html += section('Contact Information', [
      ['Official Email', u.work_email||u.email],
      ['Personal Email', u.personal_email],
      ['Official Mobile', u.official_mobile],
      ['Personal Mobile', u.personal_mobile],
    ]);

    // pt.519 — signature printed on purchase orders
    html += '<div style="margin-bottom:24px"><h4 style="color:#C04365;margin:0 0 12px;font-size:14px;text-transform:uppercase;letter-spacing:0.5px;border-bottom:2px solid #F8E8EC;padding-bottom:6px">Signature (purchase orders)</h4>'
      + '<div data-testid="emp-view-signature" style="width:220px;height:80px;border:1px dashed #D1D5DB;border-radius:8px;background:#FAFAFA;display:flex;align-items:center;justify-content:center;overflow:hidden">'
      + (u.signature && u.signature.path ? _empSigImg(u.employee_id, u.signature.at) : '<span style="font-size:12px;color:#9CA3AF">No signature on file</span>') + '</div></div>';

    // Employment
    html += section('Employment Details', [
      ['Department', u.department],
      ['Section', u.section],
      ['Division', u.division],
      ['Branch', brName],
      ['Grade', u.grade],
      ['Designation', u.designation],
      ['Role', u.role ? u.role.charAt(0).toUpperCase()+u.role.slice(1) : null],
      ['Date of Joining', fmtDate(u.date_of_joining)],
      ['Employment Status', u.employment_category],
      ['Probation Ends', (u.employment_category||'').toUpperCase()==='PROBATION' ? (window.fmtDate ? fmtDate(u.probation_end_date||'') : u.probation_end_date) : ''],
      ['Employment Type', u.employment_type ? u.employment_type.replace(/_/g,' ') : null],
      ['Years of Service', u.years_of_service],
      ['Payroll Group', u.payroll_group],
    ]);

    // Reporting Hierarchy
    html += section('Reporting Hierarchy', [
      ['Manager', u.manager_id],
      ['Director', u.director_id],
      ['HOD', u.hod_id],
      ['Reviewer 1', u.reviewer_1],
      ['Reviewer 2', u.reviewer_2],
      ['Reviewer 3', u.reviewer_3],
    ]);

    // Personal Details
    html += section('Personal Details', [
      ['Date of Birth', fmtDate(u.date_of_birth)],
      ['Gender', u.gender],
      ['Age', u.age],
      ['Nationality', u.nationality],
      ['Country', u.country],
      ['Mother Tongue', u.mother_tongue],
      ['Blood Group', u.blood_group],
      ['Religion', u.religion],
      ['Marital Status', u.marital_status],
      ['Alternate Phone', u.alternate_phone],
    ]);
    
    // UAE Address
    const _uaeA = u.uae_address || {};
    if(Object.keys(_uaeA).length > 0) {
      html += section('UAE Address', [
        ['House/Flat No', _uaeA.house_no],
        ['Building', _uaeA.building],
        ['Street', _uaeA.street],
        ['Area/Locality', _uaeA.area],
        ['Emirate', _uaeA.emirate],
        ['Postal Code', _uaeA.postal_code],
        ['Landmark', _uaeA.landmark],
      ]);
    }
    
    // Home Country Address
    const _homeA = u.home_address || {};
    if(Object.keys(_homeA).length > 0) {
      html += section('Home Country Address', [
        ['Address Line 1', _homeA.address_line1],
        ['Address Line 2', _homeA.address_line2],
        ['City', _homeA.city],
        ['State/Province', _homeA.state],
        ['Country', _homeA.country],
        ['Postal Code', _homeA.postal_code],
      ]);
    }

    // Identity Documents
    html += section('Identity Documents (UAE)', [
      ['Passport Number', u.passport_number],
      ['Passport Issue Date', fmtDate(u.passport_issue_date)],
      ['Passport Expiry', fmtDate(u.passport_expiry)],
      ['Emirates ID', u.emirates_id],
      ['Emirates ID Issue Date', fmtDate(u.emirates_id_issue_date)],
      ['Emirates ID Expiry', fmtDate(u.emirates_id_expiry)],
      ['Visa Type', u.visa_type],
      ['Visa Company', u.visa_company],
      ['Visa Number', u.visa_number],
      ['Visa Issue Date', fmtDate(u.visa_issue_date)],
      ['Visa Expiry', fmtDate(u.visa_expiry)],
    ]);

    // Labour Card
    html += section('Labour Card Details', [
      ['Labour ID', u.labour_id],
      ['Labour Card Issue Date', fmtDate(u.labour_card_issue)],
      ['Labour Card Expiry Date', fmtDate(u.labour_card_expiry)],
      ['MOL Number', u.mol_number],
    ]);

    // Salary
    html += section('Salary & Compensation', [
      ['Salary Structure', u.salary_structure],
      ['Basic Salary', u.basic_salary ? 'AED '+Number(u.basic_salary).toLocaleString() : null],
      ['Housing Allowance (HRA)', u.housing_allowance ? 'AED '+Number(u.housing_allowance).toLocaleString() : null],
      ['Transport Allowance', u.transport_allowance ? 'AED '+Number(u.transport_allowance).toLocaleString() : null],
      ['Food Allowance', u.food_allowance ? 'AED '+Number(u.food_allowance).toLocaleString() : null],
      ['Phone Allowance', u.phone_allowance ? 'AED '+Number(u.phone_allowance).toLocaleString() : null],
      ['Other Allowance', _empOther(u) ? 'AED '+Number(_empOther(u)).toLocaleString() : null],
      ['Special Allowance', u.special_allowance ? 'AED '+Number(u.special_allowance).toLocaleString() : null],
      ['Gross Total', _empGross(u) ? 'AED '+_empGross(u).toLocaleString() : (u.gross_pay ? 'AED '+Number(u.gross_pay).toLocaleString() : null)],
      ['Monthly CTC', u.monthly_ctc ? 'AED '+Number(u.monthly_ctc).toLocaleString() : null],
      ['Yearly CTC', u.yearly_ctc ? 'AED '+Number(u.yearly_ctc).toLocaleString() : null],
      ['Payment Mode', u.payment_mode ? u.payment_mode.replace(/_/g,' ') : null],
    ]);

    // Bank
    html += section('Bank Details', [
      ['Bank Name', u.bank_name],
      ['Account Number', u.bank_account_number],
      ['IBAN', u.iban],
      ['Bank Branch', u.bank_branch],
      ['SWIFT Code', u.swift_code],
      ['WPS Person ID', u.wps_person_id],
    ]);
    
    // Insurance
    html += section('Insurance', [
      ['Medical Insurance No.', u.medical_insurance_number],
      ['Insurance Provider', u.insurance_provider],
      ['Insurance Card Expiry', fmtDate(u.insurance_card_expiry)],
      ['Coverage Type', u.coverage_type],
    ]);
    
    // Company Assets
    html += section('Company Assets', [
      ['Laptop Serial No.', u.company_laptop],
      ['Phone IMEI', u.company_phone],
      ['Locker Number', u.locker_number],
      ['Uniform Size', u.uniform_size],
      ['Access Card No.', u.access_card_number],
      ['Punch ID (BioTime)', u.biometric_id],
      ['No punch needed', u.attendance_exempt ? 'Yes — days count as present' : ''],
    ]);

    // Emergency Contact
    html += section('Emergency Contact', [
      ['Name', u.emergency_contact_name],
      ['Relationship', u.emergency_contact_relationship],
      ['Phone', u.emergency_contact_phone],
    ]);

    // Account Info
    html += section('Account Information', [
      ['Created At', u.created_at ? fmtDate(u.created_at) : null],
      ['Last Login', u.last_login ? fmtDateTimeGST(u.last_login) : null],
      ['Password Changed', u.password_changed_at ? fmtDateTimeGST(u.password_changed_at) : 'Never'],
    ]);

    // pt.301 — Name History (Rename Guard log) — filled in asynchronously
    html += '<div style="margin-bottom:24px" data-testid="emp-name-history"><h4 style="color:#C04365;margin:0 0 12px;font-size:14px;text-transform:uppercase;letter-spacing:0.5px;border-bottom:2px solid #F8E8EC;padding-bottom:6px">Name History</h4>';
    html += '<div id="emp-name-history-body" style="font-size:13px;color:#6B7280">Loading…</div></div>';

    html += '</div></div></div>';
    document.getElementById('employee-modal-area').innerHTML = html;
    _loadNameHistory(u.employee_id, u.name);
  } catch(e) { alert('Error loading profile: '+e.message); }
}

async function _loadNameHistory(eid, currentName) {
  const box = document.getElementById('emp-name-history-body');
  if(!box) return;
  try {
    const r = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/rename-history');
    if(!r.ok) { box.innerHTML = '<span style="color:#9CA3AF">Not available</span>'; return; }
    const d = await r.json();
    const hist = d.history || [];
    if(!hist.length) {
      box.innerHTML = '<div style="padding:8px 0;color:#6B7280">No name changes recorded — <b style="color:#1F2937">'+_empEsc(currentName)+'</b> since '+(d.created_at ? fmtDate(d.created_at) : 'creation')+'.</div>';
      return;
    }
    let h = '<div style="display:flex;flex-direction:column;gap:8px">';
    hist.forEach(function(x){
      const when = x.at ? (window.fmtDateTimeGST ? fmtDateTimeGST(x.at) : x.at) : '—';
      const who = x.source === 'inferred' ? '<span style="color:#9CA3AF">recorded from Salesperson Linking snapshot</span>' : ('by <b>'+_empEsc(x.by_name || x.by || 'system')+'</b>');
      const bits = [];
      if(x.alias_pinned) bits.push('old spelling kept as alias');
      if(x.linked_bills) bits.push(x.linked_bills.toLocaleString()+' bills stayed linked');
      if(x.target_months && x.target_months.length) bits.push('targets for '+x.target_months.length+' month(s) kept');
      h += '<div data-testid="emp-name-history-row" style="display:flex;gap:12px;align-items:flex-start;padding:10px 12px;border:1px solid #F3F4F6;border-radius:8px;background:'+(x.source==='inferred'?'#FAFAFA':'#FFF7F9')+'">';
      h += '<div style="min-width:150px;font-size:12px;color:#6B7280">'+when+'</div>';
      h += '<div style="flex:1"><div style="font-size:14px;color:#1F2937"><span style="text-decoration:line-through;color:#9CA3AF">'+_empEsc(x.old_name)+'</span> &nbsp;→&nbsp; <b>'+_empEsc(x.new_name)+'</b></div>';
      h += '<div style="font-size:12px;color:#6B7280;margin-top:3px">'+who+(bits.length?' · '+bits.join(' · '):'')+'</div></div></div>';
    });
    h += '</div>';
    box.innerHTML = h;
  } catch(e) { box.innerHTML = '<span style="color:#9CA3AF">Not available</span>'; }
}

function showCreateEmployeeForm() {
  const branches = window._portalBranches || [];
  const depts = window._portalDepts || [];
  const users = window._portalUsers || [];
  const roles = ['employee','manager','director','cluster_director','zonal_director','hod','hr','coo','chairman','superadmin'];
  // Load masters for designation dropdown
  const mastersData = window._portalMasters || {};
  const designations = (mastersData.designation||[]).map(i=>i.value);
  const nationalities = (mastersData.nationality||[]).map(i=>i.value);
  const empTypes = (mastersData.employment_type||[]).map(i=>i.value);
  const grades = (mastersData.grade||[]).map(i=>i.value);
  const sections = (mastersData.section||[]).map(i=>i.value);
  const religions = (mastersData.religion||[]).map(i=>i.value);
  const motherTongues = (mastersData.mother_tongue||[]).map(i=>i.value);
  const bloodGroups = (mastersData.blood_group||[]).map(i=>i.value);
  const paymentModes = (mastersData.payment_mode||[]).map(i=>i.value);
  const masterRoles = (mastersData.role||[]).map(i=>i.value);
  const _gA = (mastersData.gender||[]).map(i=>i.value); const _gAdd = _gA.length?_gA:['MALE','FEMALE','OTHER'];
  const _mAdd = ((mastersData.marital_status||[]).map(i=>i.value)); const _mStat = _mAdd.length?_mAdd:['SINGLE','MARRIED','DIVORCED','WIDOWED'];
  const _eAdd = ((mastersData.emirate||[]).map(i=>i.value)); const _emir = _eAdd.length?_eAdd:['ABU DHABI','DUBAI','SHARJAH','AJMAN','UMM AL QUWAIN','RAS AL KHAIMAH','FUJAIRAH'];
  const _uAdd = ((mastersData.uniform_size||[]).map(i=>i.value)); const _unif = _uAdd.length?_uAdd:['XS','S','M','L','XL','XXL','XXXL'];
  
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
  html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px"><h3 style="margin:0">Create New Employee</h3><button onclick="closeEmployeeModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
  
  // Personal Info
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Personal Information</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Employee ID *</label><div style="display:flex;gap:4px"><input id="emp-employee_id" name="nishka_emp_code" required autocomplete="off" data-testid="create-employee-id" oninput="this.value=this.value.replace(/[^0-9]/g,\'\').slice(0,4)" style="flex:1"><button type="button" class="btn" style="background:#C04365;color:#fff;padding:6px 12px;font-size:12px;white-space:nowrap" onclick="autoGenerateEmpId()">Auto</button></div><div style="font-size:11px;color:#999;margin-top:4px" data-testid="create-employee-id-hint">Next running number is filled in automatically (last code + 1). You can type a different free code.</div></div><div class="form-group"><label>Password</label><input id="emp-password" name="nishka_new_pwd" type="password" autocomplete="new-password" placeholder="Leave blank = Date of Birth (DDMMYYYY)"><div style="font-size:11px;color:#999;margin-top:4px">Leave blank to use the standard default — Date of Birth as DDMMYYYY (e.g. 25101986), or "1" if no DOB on record.</div></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>First Name *</label><input id="emp-first_name" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Middle Name</label><input id="emp-middle_name" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Last Name</label><input id="emp-last_name" placeholder="Leave empty if there is none" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Official Email</label><input id="emp-work_email" type="email" autocomplete="off"></div><div class="form-group"><label>Personal Email</label><input id="emp-personal_email" autocomplete="off"></div></div>';
  const _ccListAdd = [{code:'+971',name:'UAE',digits:9},{code:'+91',name:'India',digits:10},{code:'+966',name:'Saudi',digits:9},{code:'+968',name:'Oman',digits:8},{code:'+973',name:'Bahrain',digits:8},{code:'+974',name:'Qatar',digits:8},{code:'+965',name:'Kuwait',digits:8},{code:'+44',name:'UK',digits:10},{code:'+1',name:'US/CA',digits:10},{code:'+63',name:'Philippines',digits:10},{code:'+92',name:'Pakistan',digits:10},{code:'+880',name:'Bangladesh',digits:10},{code:'+977',name:'Nepal',digits:10},{code:'+94',name:'Sri Lanka',digits:9},{code:'+62',name:'Indonesia',digits:12},{code:'+20',name:'Egypt',digits:10},{code:'+86',name:'China',digits:11}];
  const _natListAdd = nationalities.length > 0 ? nationalities : ['Afghan','Albanian','Algerian','American','Argentinian','Australian','Bahraini','Bangladeshi','Belgian','Brazilian','British','Canadian','Chinese','Colombian','Dutch','Egyptian','Emirati','Ethiopian','Filipino','French','German','Ghanaian','Greek','Indian','Indonesian','Iranian','Iraqi','Irish','Italian','Japanese','Jordanian','Kenyan','Korean','Kuwaiti','Lebanese','Malaysian','Mexican','Moroccan','Nepalese','New Zealander','Nigerian','Norwegian','Omani','Pakistani','Palestinian','Peruvian','Polish','Portuguese','Qatari','Romanian','Russian','Saudi','Singaporean','Somali','South African','Spanish','Sri Lankan','Sudanese','Swedish','Swiss','Syrian','Thai','Tunisian','Turkish','Ugandan','Ukrainian','Vietnamese','Yemeni','Zimbabwean'];
  const _relListAdd = ['Islam','Christianity','Hinduism','Buddhism','Sikhism','Judaism','Zoroastrianism','Jainism','Bahai','Other','Prefer not to say'];
  const _langListAdd = ['Arabic','Hindi','Malayalam','Tamil','Urdu','Tagalog','Bengali','Telugu','Kannada','Marathi','Gujarati','Punjabi','Nepali','Sinhala','English','French','Spanish','Portuguese','Chinese','Japanese','Korean','Thai','Vietnamese','Indonesian','Malay','Turkish','Persian','Swahili','Amharic','Other'];
  html += '<div class="form-row"><div class="form-group"><label>Official Mobile (Company)</label><div style="display:flex;gap:4px"><select id="emp-official_mobile_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccListAdd.map(c=>'<option value="'+c.code+'">'+c.code+' '+c.name+'</option>').join('')+'</select><input id="emp-official_mobile" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div><div class="form-group"><label>Personal Mobile</label><div style="display:flex;gap:4px"><select id="emp-personal_mobile_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccListAdd.map(c=>'<option value="'+c.code+'">'+c.code+' '+c.name+'</option>').join('')+'</select><input id="emp-personal_mobile" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div></div>';
  html += '<div style="font-size:11px;color:#8a6d3b;margin:-4px 0 8px" data-testid="create-mobile-hint"><strong>At least one mobile is required</strong> (Official or Personal, any country code). WhatsApp login codes go to the Official Mobile first, then Personal if no official number is set.</div>';
  html += '<div class="form-row"><div class="form-group"><label>Date of Birth *</label>'+_dateField('emp-date_of_birth','')+'</div><div class="form-group"><label>Gender</label><select id="emp-gender"><option value="">--</option>'+_gAdd.map(g=>'<option>'+g+'</option>').join('')+'</select></div><div class="form-group"><label>Nationality</label><select id="emp-nationality"><option value="">--</option>'+_natListAdd.map(n=>'<option value="'+n+'">'+n+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Alternate Phone</label><div style="display:flex;gap:4px"><select id="emp-alt_phone_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccListAdd.map(c=>'<option value="'+c.code+'">'+c.code+' '+c.name+'</option>').join('')+'</select><input id="emp-alternate_phone" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div><div class="form-group"><label>Marital Status</label><select id="emp-marital_status"><option value="">--</option>'+_mStat.map(s=>'<option>'+s+'</option>').join('')+'</select></div></div>';
  
  // UAE Address
  html += '<h4 style="color:#C04365;margin:16px 0 8px">UAE Address</h4>';
  html += '<div class="form-row"><div class="form-group"><label>House/Flat No</label><input id="emp-uae_house_no"></div><div class="form-group"><label>Building Name</label><input id="emp-uae_building"></div><div class="form-group"><label>Street</label><input id="emp-uae_street"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Area/Locality</label><input id="emp-uae_area"></div><div class="form-group"><label>Emirate</label><select id="emp-uae_emirate"><option value="">--</option>'+_emir.map(e=>'<option>'+e+'</option>').join('')+'</select></div><div class="form-group"><label>Postal Code</label><input id="emp-uae_postal_code"></div></div>';
  // Home Country Address
  const _createCountries = (mastersData.country||[]).map(i=>i.value);
  const _createStateProvinces = (mastersData.state_province||[]).map(i=>i.value);
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Home Country Address</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Address Line 1</label><input id="emp-home_line1"></div><div class="form-group"><label>Address Line 2</label><input id="emp-home_line2"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Country</label><select id="emp-home_country" onchange="updateCreateStateDropdown()"><option value="">--</option>'+_createCountries.map(c=>'<option value="'+c+'">'+c+'</option>').join('')+'</select></div><div class="form-group"><label>State/Province/Emirate</label><select id="emp-home_state"><option value="">--</option></select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>City</label><input id="emp-home_city"></div><div class="form-group"><label>Postal Code</label><input id="emp-home_postal_code"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Religion</label><select id="emp-religion"><option value="">--</option>'+(religions.length>0?religions:_relListAdd).map(r=>'<option value="'+r+'">'+r+'</option>').join('')+'</select></div><div class="form-group"><label>Mother Tongue</label><select id="emp-mother_tongue"><option value="">--</option>'+(motherTongues.length>0?motherTongues:_langListAdd).map(l=>'<option value="'+l+'">'+l+'</option>').join('')+'</select></div><div class="form-group"><label>Blood Group</label><select id="emp-blood_group"><option value="">--</option>'+(bloodGroups.length>0?bloodGroups:['A+','A-','B+','B-','AB+','AB-','O+','O-']).map(g=>'<option value="'+g+'">'+g+'</option>').join('')+'</select></div></div>';
  
  // Employment Info
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Employment Information</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Role *</label><select id="emp-role">'+(masterRoles.length>0?masterRoles:roles).map(r=>'<option value="'+r+'">'+r.toUpperCase().replace(/_/g,' ')+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Designation</label><select id="emp-designation"><option value="">-- Select --</option>'+designations.map(d=>'<option value="'+d+'">'+d+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Date of Joining</label>'+_dateField('emp-date_of_joining','')+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Branch</label><select id="emp-branch_id"><option value="">--</option>'+branches.map(b=>'<option value="'+b.branch_id+'">'+b.name+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Department</label><select id="emp-department"><option value="">--</option>'+depts.map(d=>'<option value="'+d.name+'">'+d.name+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Employment Type</label><select id="emp-employment_type" onchange="_empTypeChanged(\'emp-\')"><option value="">--</option>'+(empTypes.length>0?empTypes:['FULL-TIME','PART-TIME','CONTRACT','TEMPORARY','INTERN']).map(t=>'<option value="'+t+'">'+t+'</option>').join('')+'</select></div></div>';
  html += _empStatusRow('emp-', '', '');
  if(window.JoinerKits) html += JoinerKits.previewHtml();  // pt.340 — what Save will raise for this joiner
  html += '<div class="form-row"><div class="form-group"><label>Grade</label><select id="emp-grade"><option value="">--</option>'+grades.map(g=>'<option value="'+g+'">'+g+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Section</label><select id="emp-section"><option value="">--</option>'+sections.map(s=>'<option value="'+s+'">'+s+'</option>').join('')+'</select></div>';
  html += '<div class="form-group"><label>Payment Mode</label><select id="emp-payment_mode"><option value="">--</option>'+(paymentModes.length>0?paymentModes:['BANK TRANSFER','WPS','CASH']).map(p=>'<option value="'+p+'">'+p+'</option>').join('')+'</select></div></div>';
  
  // Hierarchy
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Reporting Hierarchy</h4>';
  window._allUsersCache = users;
  const mgrList = users.filter(u => u.is_active !== false);  // all active staff — reporting picks (Manager/Director/HOD/Reviewers) must include every senior role incl HR/MD, matching the Edit form (was role-limited and dropped HR like JIJI/110)
  html += '<div class="form-row"><div class="form-group"><label>Manager</label>'+_empSelectHTML('emp-manager_id', mgrList, '')+'</div>';
  html += '<div class="form-group"><label>Director</label>'+_empSelectHTML('emp-director_id', mgrList, '')+'</div>';
  html += '<div class="form-group"><label>HOD</label>'+_empSelectHTML('emp-hod_id', mgrList, '')+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Reviewer 1</label>'+_empSelectHTML('emp-reviewer_1', mgrList, '')+'</div>';
  html += '<div class="form-group"><label>Reviewer 2</label>'+_empSelectHTML('emp-reviewer_2', mgrList, '')+'</div>';
  html += '<div class="form-group"><label>Reviewer 3</label>'+_empSelectHTML('emp-reviewer_3', mgrList, '')+'</div></div>';
  
  // Identity Documents (UAE)
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Identity Documents (UAE)</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Passport Number</label><input id="emp-passport_number"></div><div class="form-group"><label>Passport Issue Date</label>'+_dateField('emp-passport_issue_date','')+'</div><div class="form-group"><label>Passport Expiry</label>'+_dateField('emp-passport_expiry','')+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Emirates ID</label><input id="emp-emirates_id"></div><div class="form-group"><label>Emirates ID Issue Date</label>'+_dateField('emp-emirates_id_issue_date','')+'</div><div class="form-group"><label>Emirates ID Expiry</label>'+_dateField('emp-emirates_id_expiry','')+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Visa Number</label><input id="emp-visa_number"></div><div class="form-group"><label>Visa Issue Date</label>'+_dateField('emp-visa_issue_date','')+'</div><div class="form-group"><label id="emp-visa_expiry_label">Visa Expiry</label>'+_dateField('emp-visa_expiry','')+'<div id="emp-visa_expiry_note" style="display:none;font-size:11px;color:#B45309;margin-top:3px" data-testid="emp-visa-expiry-note"><i class="fas fa-exclamation-triangle" style="margin-right:4px"></i>Required for Visit Visa (60 / 90 / 100-day validity)</div></div></div>';
  
  // Salary
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Salary & Compensation</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Basic Salary (AED)</label><input id="emp-basic_salary" type="number" oninput="_empGrossLive(\'emp\')"></div><div class="form-group"><label>Housing Allowance</label><input id="emp-housing_allowance" type="number" oninput="_empGrossLive(\'emp\')"></div><div class="form-group"><label>Transport Allowance</label><input id="emp-transport_allowance" type="number" oninput="_empGrossLive(\'emp\')"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Food Allowance</label><input id="emp-food_allowance" type="number" oninput="_empGrossLive(\'emp\')"></div><div class="form-group"><label>Phone Allowance</label><input id="emp-phone_allowance" type="number" oninput="_empGrossLive(\'emp\')"></div><div class="form-group"><label>Other Allowances</label><input id="emp-other_allowances" type="number" oninput="_empGrossLive(\'emp\')"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Special Allowance</label><input id="emp-special_allowance" type="number" data-testid="emp-special-allowance" oninput="_empGrossLive(\'emp\')"></div><div class="form-group"><label>Gross Total (AED)</label><input id="emp-gross-total" data-testid="emp-gross-total" readonly style="background:#F8FAFC;font-weight:700" value="0"></div><div class="form-group"></div></div>';
  
  // Bank
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Bank Details</h4>';
  const _createBanks = (mastersData.bank||[]).map(i=>i.value);
  html += '<div class="form-row"><div class="form-group"><label>Bank Name</label><select id="emp-bank_name"><option value="">--</option>'+_createBanks.map(b=>'<option value="'+b+'">'+b+'</option>').join('')+'</select></div><div class="form-group"><label>Account Number</label><input id="emp-bank_account_number"></div><div class="form-group"><label>IBAN</label><input id="emp-iban"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Bank Branch</label><input id="emp-bank_branch"></div><div class="form-group"><label>SWIFT Code</label><input id="emp-swift_code"></div><div class="form-group"><label>WPS Person ID</label><input id="emp-wps_person_id"></div></div>';
  
  // Insurance
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Insurance</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Medical Insurance No.</label><input id="emp-medical_insurance_number"></div><div class="form-group"><label>Insurance Provider</label><input id="emp-insurance_provider"></div><div class="form-group"><label>Insurance Card Expiry</label>'+_dateField('emp-insurance_card_expiry','')+'</div></div>';
  
  // Company Assets
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Company Assets</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Laptop Serial No.</label><input id="emp-company_laptop"></div><div class="form-group"><label>Phone IMEI</label><input id="emp-company_phone"></div><div class="form-group"><label>Locker Number</label><input id="emp-locker_number"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Uniform Size</label><select id="emp-uniform_size"><option value="">--</option>'+_unif.map(s=>'<option>'+s+'</option>').join('')+'</select></div><div class="form-group"><label>Access Card No.</label><input id="emp-access_card_number"></div><div class="form-group"><label>Punch ID (BioTime)</label><input id="emp-biometric_id" data-testid="emp-biometric-id" placeholder="number on the punch machine"></div></div>';
  html += '<div class="form-row"><div class="form-group" style="flex:1"><label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:500"><input type="checkbox" id="emp-attendance_exempt" data-testid="emp-attendance-exempt" style="width:18px;height:18px;cursor:pointer"> No punch needed (owner / partner) — working days count as present on the attendance sheet</label></div></div>';
  
  // Emergency Contact
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Emergency Contact</h4>';
  // Emergency Contact
  const _createRelationships = (mastersData.relationship||[]).map(i=>i.value);
  const _createCountryCodes = [{c:'UAE',code:'+971'},{c:'INDIA',code:'+91'},{c:'PAKISTAN',code:'+92'},{c:'BANGLADESH',code:'+880'},{c:'NEPAL',code:'+977'},{c:'SRI LANKA',code:'+94'},{c:'PHILIPPINES',code:'+63'},{c:'EGYPT',code:'+20'},{c:'JORDAN',code:'+962'},{c:'LEBANON',code:'+961'},{c:'SAUDI ARABIA',code:'+966'},{c:'QATAR',code:'+974'},{c:'OMAN',code:'+968'},{c:'BAHRAIN',code:'+973'},{c:'KUWAIT',code:'+965'}];
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Emergency Contact</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Contact Name</label><input id="emp-emergency_contact_name" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Relationship</label><select id="emp-emergency_contact_relationship"><option value="">--</option>'+_createRelationships.map(r=>'<option value="'+r+'">'+r+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Country Code</label><select id="emp-emergency_country_code">'+_createCountryCodes.map(c=>'<option value="'+c.code+'"'+(c.code==='+971'?' selected':'')+'>'+c.code+' ('+c.c+')</option>').join('')+'</select></div><div class="form-group"><label>Phone Number</label><input id="emp-emergency_contact_phone" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')"></div></div>';
  
  // Assigned Branches (for director, cluster_director, zonal_director)
  // Use canonical branch.name (UPPERCASE) instead of the legacy branch_id label.
  // The server normalizes any variant (e.g. "Mussafah" → "MUSAFFAH") on save,
  // but rendering the canonical name avoids the user ever seeing the typo'd
  // variant "MUSSAFAH" alongside the correct "MUSAFFAH". HO (head office) is
  // not a sales branch — exclude it from director assignment lists.
  const allCreateBranches = (window._portalBranches || [])
    .map(b => (b.name || b.branch_id || '').toUpperCase())
    .filter(b => b && b !== 'HO' && b !== 'HEAD OFFICE');
  // De-duplicate (in case both an "AL BARSHA" branch_id and a "BARSHA" name exist).
  const uniqueCreateBranches = Array.from(new Set(allCreateBranches)).sort();
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Assigned Branches (Directors)</h4>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:8px">Select branches this employee manages. Applies to Director, Cluster Director, Zonal Director roles.</p>';
  html += '<div id="create-assigned-branches-list" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">';
  uniqueCreateBranches.forEach(b => {
    html += '<label style="display:flex;align-items:center;gap:4px;background:#FDF2F4;border:1px solid #F0D4DB;border-radius:6px;padding:4px 10px;font-size:13px;cursor:pointer"><input type="checkbox" class="create-assigned-branch-cb" value="'+b+'"> '+b+'</label>';
  });
  html += '</div>';

  // Document Uploads
  html += '<h4 style="color:#C04365;margin:16px 0 8px">Document Uploads</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Passport Copy</label><input type="file" id="emp-file-passport" accept="image/*,.pdf" onchange="handleDocUpload(this,\'passport_copy\')"></div>';
  html += '<div class="form-group"><label>Emirates ID Copy</label><input type="file" id="emp-file-eid" accept="image/*,.pdf" onchange="handleDocUpload(this,\'emirates_id_copy\')"></div>';
  html += '<div class="form-group"><label>Visa Copy</label><input type="file" id="emp-file-visa" accept="image/*,.pdf" onchange="handleDocUpload(this,\'visa_copy\')"></div></div>';
  
  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
  html += '<button class="btn btn-outline" onclick="closeEmployeeModal()">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitCreateEmployee()">Create Employee</button></div>';
  html += '</div></div>';
  document.getElementById('employee-modal-area').innerHTML = html;
  setTimeout(function(){ if (typeof _empTypeChanged === 'function') _empTypeChanged('emp-'); }, 0);  // pt.260
  if(window.JoinerKits) setTimeout(function(){ JoinerKits.bindPreview(); }, 0);  // pt.340
  autoGenerateEmpId();  // pre-fill the next running code (last numeric code + 1)
}

window._docUploads = {};
function handleDocUpload(input, field) {
  const file = input.files[0];
  if(!file) return;
  const reader = new FileReader();
  reader.onload = function(e) { window._docUploads[field] = e.target.result; };
  reader.readAsDataURL(file);
}

async function autoGenerateEmpId() {
  try {
    const res = await fetch(API + '/employees/next-id');
    const data = await res.json();
    const el = document.getElementById('emp-employee_id');
    if (el && data.next_id) {
      el.value = data.next_id;
      // Browser credential autofill can overwrite this a moment later (the box sits next
      // to a password field) — re-apply once so the running number always wins.
      setTimeout(function(){ if (document.getElementById('emp-employee_id') === el && el.value !== data.next_id && !el.dataset.userTyped) el.value = data.next_id; }, 400);
      el.addEventListener('input', function(){ el.dataset.userTyped = '1'; }, { once: true });
    }
  } catch(e) { alert('Failed to generate ID: ' + e.message); }
}

// pt.244 — Change Employee Code (re-key login ID + cascade all linked records).
// SuperAdmin/Admin only. Read-only code in the Edit form + a guarded confirm modal.
function _empCanChangeCode(){
  try { return !!(currentUser && (currentUser.is_admin || String(currentUser.employee_id) === 'superadmin' || String(currentUser.role||'').toLowerCase() === 'superadmin')); }
  catch(e){ return false; }
}
function _empCodeEditRow(eid, name, u){
  const canChange = _empCanChangeCode();
  const btn = canChange
    ? '<button type="button" class="btn" data-testid="open-change-code-btn" style="background:#C04365;color:#fff;padding:10px 16px;font-size:13px;font-weight:700;white-space:nowrap;box-shadow:0 2px 6px rgba(192,67,101,.35)" onclick="changeEmpCodePrompt(\''+_empEsc(eid)+'\',\''+_empEsc((name||'').replace(/\'/g, ''))+'\')"><i class="fas fa-key" style="margin-right:6px"></i>Change code &amp; check impact</button>' + _empMergeButton(eid, name)
    : '';
  let note = canChange
    ? '<div style="font-size:11px;color:#7C2D12;background:#FFF7ED;border:1px solid #FED7AA;border-radius:6px;padding:6px 8px;margin-top:6px" data-testid="edit-code-note"><i class="fas fa-circle-info" style="margin-right:4px"></i>The code is the login ID &amp; links every record. Type a new code here and <strong>Save</strong> (you\u2019ll confirm once), or use <strong>Change code &amp; check impact</strong> to preview the linked records first. \u201cMerge duplicate\u201d folds a second record into this one.</div>'
    : '<div style="font-size:11px;color:#999;margin-top:4px">Employee code cannot be edited directly.</div>';
  // pt.272 — code history line (changes + merges), newest first.
  const hist = (u && Array.isArray(u.code_history)) ? u.code_history.slice().reverse() : [];
  if(hist.length){
    note += '<div style="font-size:11px;color:#6B7280;margin-top:6px" data-testid="edit-code-history">'
      + '<i class="fas fa-clock-rotate-left" style="margin-right:4px;color:#C04365"></i><strong>Code history:</strong> '
      + hist.map(function(h){ return _empEsc(h.kind==='merge' ? (h.from+' merged in') : (h.from+' \u2192 '+h.to)) + ' <span style="color:#999">('+_empEsc(fmtDate(h.at))+')</span>'; }).join(' \u00b7 ')
      + '</div>';
  }
  const input = canChange
    ? '<input id="edit-employee_id" value="'+_empEsc(eid)+'" data-original-code="'+_empEsc(eid)+'" autocomplete="off" oninput="this.value=this.value.replace(/[^0-9]/g,\'\').slice(0,4)" style="flex:0 0 110px;min-width:110px;font-weight:700;font-size:15px;border-color:#C04365" data-testid="edit-employee-code-display">'
    : '<input value="'+_empEsc(eid)+'" readonly style="flex:0 0 110px;min-width:110px;background:#F7F7F9;color:#555;font-weight:700;font-size:15px" data-testid="edit-employee-code-display">';
  return '<div class="form-row"><div class="form-group" style="flex:1 1 100%"><label>Employee Code *</label>'
    + '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">'+input+btn+'</div>'
    + note + '</div><div class="form-group"></div></div>';
}
function changeEmpCodePrompt(eid, name){
  const ex = document.getElementById('emp-code-change-modal'); if(ex) ex.remove();
  const m = document.createElement('div');
  m.id = 'emp-code-change-modal';
  m.innerHTML =
    '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:560px;width:100%;max-height:90vh;overflow-y:auto;padding:22px" data-testid="change-code-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><h3 style="margin:0;color:#C04365">Change Employee Code</h3><button onclick="document.getElementById(\'emp-code-change-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:14px"><strong>'+_empEsc(name||'')+'</strong> \u2014 current code <strong>'+_empEsc(eid)+'</strong></div>'
    + '<div style="background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;padding:10px 12px;font-size:12px;color:#9A3412;margin-bottom:14px"><i class="fas fa-triangle-exclamation" style="margin-right:6px"></i>This changes the person\u2019s <strong>login ID</strong> and moves every linked record (targets, reviews, attendance, incentives, walk-ins, and the reporting chain). Their password stays the same; they must log in again with the new code.</div>'
    + '<label style="font-size:12px;font-weight:700;color:#444">New Code <span style="color:#999;font-weight:400">(3\u20134 digits)</span></label>'
    + '<input id="emp-new-code-input" data-testid="new-employee-code-input" oninput="this.value=this.value.replace(/[^0-9]/g,\'\').slice(0,4)" style="width:100%;padding:9px;border:1px solid #E5D4DA;border-radius:6px;font-size:15px;font-weight:700;margin:6px 0 12px" placeholder="e.g. 205">'
    + '<button type="button" class="btn" data-testid="preview-code-change-btn" style="background:#0EA5E9;color:#fff;padding:9px 14px;font-size:13px" onclick="previewEmpCodeChange(\''+_empEsc(eid)+'\')"><i class="fas fa-magnifying-glass" style="margin-right:5px"></i>Check impact</button>'
    + '<div id="emp-code-preview-box" style="margin-top:14px"></div>'
    + '</div></div>';
  document.body.appendChild(m);
  setTimeout(function(){ const i=document.getElementById('emp-new-code-input'); if(i) i.focus(); }, 50);
}
async function previewEmpCodeChange(eid){
  let nc = ((document.getElementById('emp-new-code-input')||{}).value || '').trim();
  const box = document.getElementById('emp-code-preview-box');
  if(!nc){ box.innerHTML = '<div style="color:#B42318;font-size:13px">Enter a new code first.</div>'; return; }
  box.innerHTML = '<div style="color:#888;font-size:13px">Checking impact\u2026</div>';
  try {
    const res = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/code-change-preview?new_code='+encodeURIComponent(nc)+'&requested_by='+encodeURIComponent(currentUser.employee_id));
    const d = await res.json();
    if(!res.ok){ box.innerHTML = '<div style="color:#B42318;font-size:13px">'+(d.detail||'Preview failed')+'</div>'; return; }
    if(!d.available){
      box.innerHTML = '<div style="background:#FEF2F2;border:1px solid #FCA5A5;border-radius:8px;padding:10px;color:#B42318;font-size:13px" data-testid="code-conflict-msg"><i class="fas fa-ban" style="margin-right:6px"></i>Code <strong>'+_empEsc(nc)+'</strong> is already used by <strong>'+_empEsc(d.conflict_name||'another employee')+'</strong>. Pick a different code.</div>';
      return;
    }
    let rows = '';
    const bd = d.breakdown || {};
    Object.keys(bd).sort(function(a,b){return bd[b]-bd[a];}).forEach(function(k){
      rows += '<tr><td style="padding:3px 8px;border-bottom:1px solid #F1F1F1">'+k.replace(/_/g,' ')+'</td><td style="padding:3px 8px;border-bottom:1px solid #F1F1F1;text-align:right;font-weight:700">'+(bd[k]||0).toLocaleString()+'</td></tr>';
    });
    if(!rows) rows = '<tr><td colspan="2" style="padding:6px 8px;color:#888">No linked historical records \u2014 clean change.</td></tr>';
    box.innerHTML =
      '<div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;padding:10px 12px;font-size:13px;color:#166534;margin-bottom:10px" data-testid="code-available-msg"><i class="fas fa-check" style="margin-right:6px"></i>Code <strong>'+_empEsc(nc)+'</strong> is available.</div>'
      + '<div style="font-size:13px;margin-bottom:6px"><strong>'+(d.total_records||0).toLocaleString()+'</strong> linked record(s) will move to the new code'+(d.reports_repointed?', and <strong>'+d.reports_repointed+'</strong> direct report(s) re-pointed':'')+'.</div>'
      + '<div style="max-height:200px;overflow-y:auto;border:1px solid #EEE;border-radius:6px"><table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="background:#FAFAFA"><th style="padding:5px 8px;text-align:left">Area</th><th style="padding:5px 8px;text-align:right">Records</th></tr></thead><tbody>'+rows+'</tbody></table></div>'
      + '<button type="button" class="btn" data-testid="confirm-code-change-btn" style="background:#C04365;color:#fff;padding:10px 16px;font-size:13px;margin-top:14px;width:100%" onclick="confirmEmpCodeChange(\''+_empEsc(eid)+'\',\''+_empEsc(nc)+'\')"><i class="fas fa-key" style="margin-right:6px"></i>Confirm \u2014 change code to '+_empEsc(nc)+'</button>';
  } catch(e){ box.innerHTML = '<div style="color:#B42318;font-size:13px">Error: '+e.message+'</div>'; }
}
async function confirmEmpCodeChange(eid, nc){
  if(!confirm('Change code '+eid+' \u2192 '+nc+'?\n\nThe employee will need to log in again with the new code (password unchanged).')) return;
  const btn = document.querySelector('[data-testid="confirm-code-change-btn"]');
  if(btn){ btn.disabled = true; btn.innerHTML = 'Changing\u2026'; }
  try {
    const res = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/change-code', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ new_code: nc, requested_by: currentUser.employee_id })
    });
    const d = await res.json();
    if(!res.ok){ alert(d.detail||'Change failed'); if(btn){btn.disabled=false;btn.innerHTML='Confirm';} return; }
    const mm = document.getElementById('emp-code-change-modal'); if(mm) mm.remove();
    closeEmployeeModal();
    alert('\u2713 Code changed to '+d.new_code+'.\nMoved '+(d.records_moved||0).toLocaleString()+' linked record(s).\nThe employee must log in again (password unchanged).');
    if (typeof renderPage === 'function') renderPage('users');
  } catch(e){ alert('Error: '+e.message); if(btn){btn.disabled=false;btn.innerHTML='Confirm';} }
}

// ===== pt.272 — Merge Duplicate Employee (fold another code INTO this record) =====
function _empMergeButton(eid, name){
  if(!_empCanChangeCode()) return '';
  return '<button type="button" class="btn" data-testid="open-merge-duplicate-btn" style="background:#7C3AED;color:#fff;padding:8px 12px;font-size:12px;white-space:nowrap" onclick="mergeEmpPrompt(\''+_empEsc(eid)+'\',\''+_empEsc((name||'').replace(/\'/g, ''))+'\')"><i class="fas fa-code-merge" style="margin-right:5px"></i>Merge duplicate</button>';
}
function mergeEmpPrompt(eid, name){
  const ex = document.getElementById('emp-merge-modal'); if(ex) ex.remove();
  const others = (window._allUsersCache || window._portalUsers || []).filter(function(u){ return u.employee_id !== eid && String(u.role||'').toLowerCase() !== 'superadmin'; });
  const m = document.createElement('div');
  m.id = 'emp-merge-modal';
  m.innerHTML =
    '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:600px;width:100%;max-height:90vh;overflow-y:auto;padding:22px" data-testid="merge-duplicate-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><h3 style="margin:0;color:#7C3AED">Merge Duplicate Employee</h3><button onclick="document.getElementById(\'emp-merge-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:14px">Keep <strong>'+_empEsc(eid)+' \u2014 '+_empEsc(name||'')+'</strong> and fold a duplicate record into it.</div>'
    + '<div style="background:#F5F3FF;border:1px solid #DDD6FE;border-radius:8px;padding:10px 12px;font-size:12px;color:#5B21B6;margin-bottom:14px"><i class="fas fa-circle-info" style="margin-right:6px"></i>Every record linked to the duplicate (targets, reviews, attendance, incentives, walk-ins, reporting chain) moves to <strong>'+_empEsc(eid)+'</strong>. The duplicate\u2019s code becomes a sales alias of this person, blank fields here are filled from it, and the duplicate login is removed (archived, not lost).</div>'
    + '<label style="font-size:12px;font-weight:700;color:#444">Duplicate to merge in</label>'
    + '<div style="margin:6px 0 12px">'+_empSelectHTML('emp-merge-dup', others, '')+'</div>'
    + '<label style="font-size:12px;font-weight:700;color:#444">Reason <span style="color:#999;font-weight:400">(optional)</span></label>'
    + '<input id="emp-merge-reason" data-testid="merge-reason-input" style="width:100%;padding:9px;border:1px solid #E5D4DA;border-radius:6px;font-size:13px;margin:6px 0 12px" placeholder="e.g. created twice during onboarding">'
    + '<button type="button" class="btn" data-testid="preview-merge-btn" style="background:#0EA5E9;color:#fff;padding:9px 14px;font-size:13px" onclick="previewEmpMerge(\''+_empEsc(eid)+'\')"><i class="fas fa-magnifying-glass" style="margin-right:5px"></i>Check impact</button>'
    + '<div id="emp-merge-preview-box" style="margin-top:14px"></div>'
    + '</div></div>';
  document.body.appendChild(m);
}
async function previewEmpMerge(eid){
  const dup = ((document.getElementById('emp-merge-dup')||{}).value || '').trim();
  const box = document.getElementById('emp-merge-preview-box');
  if(!dup){ box.innerHTML = '<div style="color:#B42318;font-size:13px">Pick the duplicate employee first.</div>'; return; }
  box.innerHTML = '<div style="color:#888;font-size:13px">Checking impact\u2026</div>';
  try {
    const res = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/merge-preview?duplicate_id='+encodeURIComponent(dup)+'&requested_by='+encodeURIComponent(currentUser.employee_id));
    const d = await res.json();
    if(!res.ok){ box.innerHTML = '<div style="color:#B42318;font-size:13px" data-testid="merge-preview-error">'+_empEsc(d.detail||'Preview failed')+'</div>'; return; }
    let rows = '';
    const bd = d.breakdown || {};
    Object.keys(bd).sort(function(a,b){return bd[b]-bd[a];}).forEach(function(k){
      rows += '<tr><td style="padding:3px 8px;border-bottom:1px solid #F1F1F1">'+k.replace(/_/g,' ')+'</td><td style="padding:3px 8px;border-bottom:1px solid #F1F1F1;text-align:right;font-weight:700">'+(bd[k]||0).toLocaleString()+'</td></tr>';
    });
    if(!rows) rows = '<tr><td colspan="2" style="padding:6px 8px;color:#888">No linked records on the duplicate \u2014 clean merge.</td></tr>';
    const nameWarn = d.same_name ? '' : '<div style="background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;padding:8px 10px;font-size:12px;color:#9A3412;margin-bottom:10px" data-testid="merge-name-warning"><i class="fas fa-triangle-exclamation" style="margin-right:6px"></i>Names differ: <strong>'+_empEsc(d.keep.name||'')+'</strong> vs <strong>'+_empEsc(d.duplicate.name||'')+'</strong>. Make sure these really are the same person.</div>';
    const fills = (d.fill_fields||[]);
    box.innerHTML =
      nameWarn
      + '<div style="display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;margin-bottom:10px;font-size:12px">'
      +   '<div style="border:1px solid #DDD6FE;border-radius:8px;padding:8px;background:#FAF5FF"><div style="color:#7C3AED;font-weight:700;font-size:10px;text-transform:uppercase">Merging away</div><strong>'+_empEsc(d.duplicate.employee_id)+'</strong> '+_empEsc(d.duplicate.name||'')+'<div style="color:#777">'+_empEsc((d.duplicate.role||'').replace(/_/g,' '))+' \u00b7 '+_empEsc(d.duplicate.branch_id||'\u2014')+(d.duplicate.is_active===false?' \u00b7 inactive':'')+'</div></div>'
      +   '<i class="fas fa-arrow-right" style="color:#7C3AED"></i>'
      +   '<div style="border:1px solid #BBF7D0;border-radius:8px;padding:8px;background:#F0FDF4"><div style="color:#166534;font-weight:700;font-size:10px;text-transform:uppercase">Keeping</div><strong>'+_empEsc(d.keep.employee_id)+'</strong> '+_empEsc(d.keep.name||'')+'<div style="color:#777">'+_empEsc((d.keep.role||'').replace(/_/g,' '))+' \u00b7 '+_empEsc(d.keep.branch_id||'\u2014')+'</div></div>'
      + '</div>'
      + '<div style="font-size:13px;margin-bottom:6px" data-testid="merge-impact-summary"><strong>'+(d.total_records||0).toLocaleString()+'</strong> linked record(s) will move to '+_empEsc(d.keep.employee_id)+(d.reports_repointed?', <strong>'+d.reports_repointed+'</strong> direct report(s) re-pointed':'')+'.'
      + (fills.length ? ' <strong>'+fills.length+'</strong> blank field(s) filled: <span style="color:#666">'+_empEsc(fills.slice(0,8).join(', '))+(fills.length>8?' \u2026':'')+'</span>.' : '')
      + ((d.salesperson_codes_added||[]).length ? ' Sales alias added: <strong>'+_empEsc(d.salesperson_codes_added.join(', '))+'</strong>.' : '')
      + '</div>'
      + '<div style="max-height:180px;overflow-y:auto;border:1px solid #EEE;border-radius:6px"><table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr style="background:#FAFAFA"><th style="padding:5px 8px;text-align:left">Area</th><th style="padding:5px 8px;text-align:right">Records</th></tr></thead><tbody>'+rows+'</tbody></table></div>'
      + '<button type="button" class="btn" data-testid="confirm-merge-btn" style="background:#7C3AED;color:#fff;padding:10px 16px;font-size:13px;margin-top:14px;width:100%" onclick="confirmEmpMerge(\''+_empEsc(eid)+'\',\''+_empEsc(d.duplicate.employee_id)+'\')"><i class="fas fa-code-merge" style="margin-right:6px"></i>Confirm \u2014 merge '+_empEsc(d.duplicate.employee_id)+' into '+_empEsc(d.keep.employee_id)+'</button>';
  } catch(e){ box.innerHTML = '<div style="color:#B42318;font-size:13px">Error: '+e.message+'</div>'; }
}
async function confirmEmpMerge(eid, dup){
  if(!confirm('Merge '+dup+' into '+eid+'?\n\nThe '+dup+' login will be removed (archived) and all its records will belong to '+eid+'. This cannot be undone from the portal.')) return;
  const btn = document.querySelector('[data-testid="confirm-merge-btn"]');
  if(btn){ btn.disabled = true; btn.innerHTML = 'Merging\u2026'; }
  try {
    const res = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/merge', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ duplicate_id: dup, requested_by: currentUser.employee_id, reason: ((document.getElementById('emp-merge-reason')||{}).value||'') })
    });
    const d = await res.json();
    if(!res.ok){ alert(d.detail||'Merge failed'); if(btn){btn.disabled=false;btn.innerHTML='Confirm';} return; }
    const mm = document.getElementById('emp-merge-modal'); if(mm) mm.remove();
    closeEmployeeModal();
    alert('\u2713 '+d.merged_code+' merged into '+d.kept_code+'.\nMoved '+(d.records_moved||0).toLocaleString()+' linked record(s); filled '+(d.filled_fields||[]).length+' blank field(s).');
    if (typeof renderPage === 'function') renderPage('users');
  } catch(e){ alert('Error: '+e.message); if(btn){btn.disabled=false;btn.innerHTML='Confirm';} }
}

async function submitCreateEmployee() {
  const fields = ['employee_id','password','first_name','middle_name','last_name','work_email','personal_email','mobile_number','official_mobile','personal_mobile','alternate_phone','date_of_birth','gender','nationality','religion','mother_tongue','blood_group','marital_status','role','designation','date_of_joining','branch_id','department','employment_type','grade','section','manager_id','director_id','hod_id','reviewer_1','reviewer_2','reviewer_3','passport_number','passport_issue_date','passport_expiry','emirates_id','emirates_id_issue_date','emirates_id_expiry','visa_number','visa_issue_date','visa_expiry','employment_category','probation_end_date','basic_salary','housing_allowance','transport_allowance','food_allowance','phone_allowance','other_allowances','special_allowance','payment_mode','bank_name','bank_account_number','iban','bank_branch','swift_code','wps_person_id','medical_insurance_number','insurance_provider','insurance_card_expiry','company_laptop','company_phone','locker_number','uniform_size','access_card_number','biometric_id','emergency_contact_name','emergency_contact_relationship','emergency_contact_phone'];
  const body = {};
  fields.forEach(f => {
    const el = document.getElementById('emp-'+f);
    if(el && el.value) {
      let val = el.value;
      if(['basic_salary','housing_allowance','transport_allowance','food_allowance','phone_allowance','other_allowances','special_allowance'].includes(f)) val = parseFloat(val);
      // Auto-uppercase text fields except email
      else if(typeof val === 'string' && !f.includes('email') && !['password','role','branch_id','manager_id','director_id','hod_id','reviewer_1','reviewer_2','reviewer_3','gender','payment_mode'].includes(f)) val = val.toUpperCase();
      body[f] = val;
    }
  });
  if (document.getElementById('emp-attendance_exempt')?.checked) body.attendance_exempt = true;  // pt.524
  // UAE Address (structured)
  const uae_fields = ['house_no','building','street','area','emirate','postal_code'];
  const uae_address = {};
  uae_fields.forEach(f => { const el = document.getElementById('emp-uae_'+f); if(el && el.value) uae_address[f] = el.value; });
  if(Object.keys(uae_address).length > 0) body.uae_address = uae_address;
  // Home Country Address (structured)
  const home_fields = ['line1','line2','country','state','city','postal_code'];
  const home_address = {};
  home_fields.forEach(f => { const el = document.getElementById('emp-home_'+f); if(el && el.value) { const key = f==='line1'?'address_line1':f==='line2'?'address_line2':f; home_address[key] = el.value; } });
  if(Object.keys(home_address).length > 0) body.home_address = home_address;
  // Compose mobile with country code
  const ccElAdd = document.getElementById('emp-mobile_cc');
  if(ccElAdd && body.mobile_number) {
    body.mobile_number = ccElAdd.value + body.mobile_number.replace(/[^0-9]/g,'');
  }
  // Compose official & personal mobiles with country code (OTP delivery numbers)
  const offCcElAdd = document.getElementById('emp-official_mobile_cc');
  if(offCcElAdd && body.official_mobile) body.official_mobile = offCcElAdd.value + body.official_mobile.replace(/[^0-9]/g,'');
  const perCcElAdd = document.getElementById('emp-personal_mobile_cc');
  if(perCcElAdd && body.personal_mobile) body.personal_mobile = perCcElAdd.value + body.personal_mobile.replace(/[^0-9]/g,'');
  // Compose alternate phone with country code
  const altCcEl = document.getElementById('emp-alt_phone_cc');
  const altPhEl = document.getElementById('emp-alternate_phone');
  if(altCcEl && altPhEl && altPhEl.value) {
    body.alternate_phone = altCcEl.value + altPhEl.value.replace(/[^0-9]/g,'');
  }
  // Combine emergency phone with country code
  const emergCcEl = document.getElementById('emp-emergency_country_code');
  const emergPhEl = document.getElementById('emp-emergency_contact_phone');
  if(emergCcEl && emergPhEl && emergPhEl.value) {
    body.emergency_contact_phone = emergCcEl.value + ' ' + emergPhEl.value;
  }
  // Compose full name
  body.name = [body.first_name||'', body.middle_name||'', body.last_name||''].filter(Boolean).join(' ');
  const _rk = document.getElementById('emp-raise_joiner_kit');  // pt.340 — HR may skip the automatic kit (e.g. a re-hire)
  body.raise_joiner_kit = _rk ? !!_rk.checked : true;
  // Add uploaded documents
  Object.keys(window._docUploads).forEach(k => { body[k] = window._docUploads[k]; });
  // Collect assigned branches from checkboxes
  const createAssignedBranchCbs = document.querySelectorAll('.create-assigned-branch-cb');
  const createAssignedBranches = [];
  createAssignedBranchCbs.forEach(cb => { if(cb.checked) createAssignedBranches.push(cb.value); });
  body.assigned_branches = createAssignedBranches;
  
  // Legacy mobile_number kept as a hidden fallback (official → personal) for OTP/notifications.
  body.mobile_number = body.official_mobile || body.personal_mobile || null;
  const _missingC = [];
  if(!body.employee_id) _missingC.push('Employee ID');
  if(!body.first_name) _missingC.push('First Name');
  if(!body.date_of_birth) _missingC.push('Date of Birth');
  if(!body.mobile_number) _missingC.push('Mobile (Official or Personal)');
  if(_missingC.length) {
    alert('Please fill required fields: ' + _missingC.join(', ')); return;
  }
  // Validate employee ID: 3-4 digits only
  if(!/^\d{3,4}$/.test(body.employee_id)) {
    alert('Employee ID must be 3 to 4 digits (numbers only)'); return;
  }
  // Validate mobile number digits against country code
  const _phoneRules = {'+971':9,'+91':10,'+966':9,'+968':8,'+973':8,'+974':8,'+965':8,'+44':10,'+1':10,'+63':10,'+92':10,'+880':10,'+977':10,'+94':9,'+62':12,'+20':10,'+86':11,'+962':9,'+961':8};
  if(body.mobile_number) {
    for(const [code,digits] of Object.entries(_phoneRules)) {
      if(body.mobile_number.startsWith(code)) {
        const numPart = body.mobile_number.slice(code.length);
        if(numPart.length !== digits) {
          alert('Mobile: '+code+' requires exactly '+digits+' digits after country code. You entered '+numPart.length+' digits.'); return;
        }
        break;
      }
    }
  }
  // Apply the standard default password policy when admin leaves it blank:
  // Date of Birth as DDMMYYYY, else '1'. (Backend enforces the same rule.)
  if(!body.password) body.password = _dobToDefaultPwd((document.getElementById('emp-date_of_birth')||{}).value) || '1';
  
  const _badDatesC = _validateDateFields('emp-');
  if(_badDatesC.length){ alert('Please fix these date field(s): '+_badDatesC.join(', ')+'.\nEnter a real calendar date in DD/MM/YYYY format (e.g. 25/10/1986).'); return; }
  const _dateLogicC = _validateDateLogic('emp-');
  if(_dateLogicC.length){ alert('Please fix these date issues:\n• '+_dateLogicC.join('\n• ')); return; }
  const _visaErrC = _empVisaRuleError('emp-'); if(_visaErrC){ alert(_visaErrC); return; }
  
  try {
    const res = await fetch(API+'/employees/full?requested_by='+currentUser.employee_id, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.ok) { alert('Employee created successfully!'); closeEmployeeModal(); navigate('users'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Creation failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function editEmployee(eid) {
  if(!_empCanViewFull()){ alert('Full employee records can be opened by HR (JIJI), 007, SuperAdmin — or anyone given "Edit" on Employee Management in Portal Access.'); return; }
  if (_dlStale()) await _refreshDownloadToken();  // pt.519
  const res = await fetch(API+'/employees/'+eid+'/full');
  const u = await res.json().catch(function () { return null; });
  // pt.266 — a 403/404 used to open a blank "Edit: undefined" form; say why instead.
  if (!res.ok || !u || !u.employee_id) {
    alert((u && u.detail) ? u.detail : ('Could not load employee ' + eid + ' (HTTP ' + res.status + ').'));
    return;
  }
  const branches = window._portalBranches || [];
  const depts = window._portalDepts || [];
  const users = window._portalUsers || [];
  
  // Load masters for dynamic dropdowns
  let mastersData = {};
  try { const mres = await fetch(API+'/masters'); mastersData = await mres.json(); } catch(e) { /* masters fetch failed; keep defaults */ }
  const mGet = (type) => (mastersData[type]||[]).map(i=>i.value);
  
  // pt.34: DO NOT close the Edit form on backdrop click — on a wide screen the
  // dark side-margins are easy to hit accidentally while working through this
  // long form, which discarded all unsaved edits ("window keeps closing").
  // Dismiss only via the × or Cancel button (matches the Create form).
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:1000;overflow-y:auto;padding:20px">';
  html += '<div style="max-width:900px;margin:20px auto;background:#fff;border-radius:12px;padding:24px">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px"><h3 style="margin:0;color:#C04365">Edit: '+u.name+' ('+eid+')</h3><button onclick="closeEmployeeModal()" style="background:none;border:none;font-size:24px;cursor:pointer">&times;</button></div>';
  
  // Profile Picture
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Profile Picture</h4>';
  html += '<div style="display:flex;align-items:center;gap:16px;margin-bottom:12px">';
  html += '<div id="edit-pic-preview" style="width:80px;height:80px;border-radius:50%;background:#f0f0f0;display:flex;align-items:center;justify-content:center;overflow:hidden;border:2px solid #e0e0e0">';
  if(u.profile_picture) html += '<img src="'+u.profile_picture+'" style="width:100%;height:100%;object-fit:cover">';
  else html += '<span style="font-size:32px;color:#ccc">👤</span>';
  html += '</div>';
  html += '<div><input type="file" id="edit-profile-pic-input" accept="image/*" onchange="previewProfilePic(this)" style="font-size:12px"><p style="font-size:11px;color:#999;margin:4px 0 0">Max 2MB. JPG/PNG recommended.</p></div>';
  html += '</div>';
  // pt.342 — signature printed in this person's box on purchase-order PDFs
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Signature (purchase orders)</h4>';
  html += '<div style="display:flex;align-items:center;gap:16px;margin-bottom:12px" data-testid="edit-signature-block">';
  html += '<div id="edit-sig-preview" data-testid="edit-signature-preview" style="width:180px;height:70px;border:1px dashed #D1D5DB;border-radius:8px;background:#FAFAFA;display:flex;align-items:center;justify-content:center;overflow:hidden">' + (u.signature && u.signature.path ? _empSigImg(u.employee_id, u.signature.at) : '<span style="font-size:11px;color:#9CA3AF">none</span>') + '</div>';
  html += '<div><button type="button" class="btn" onclick="openSignaturePad(\''+u.employee_id+'\')" data-testid="edit-signature-draw" style="background:#C04365;color:#fff;padding:5px 12px;font-size:12px;margin-bottom:6px"><i class="fas fa-pen-nib" style="margin-right:4px"></i>Draw signature</button><br><input type="file" id="edit-signature-input" accept="image/png,image/jpeg,image/webp" onchange="uploadEmployeeSignature(this, \''+u.employee_id+'\')" style="font-size:12px" data-testid="edit-signature-input"><p style="font-size:11px;color:#999;margin:4px 0 0">Draw with the mouse / finger, or upload PNG / JPG (max 2 MB). White background becomes transparent.' + (u.signature && u.signature.path ? ' <a href="#" onclick="removeEmployeeSignature(\''+u.employee_id+'\');return false" style="color:#DC2626" data-testid="edit-signature-remove">Remove</a>' : '') + '</p></div>';
  html += '</div>';
  
  // Load all master lists first (before using them in HTML)
  const _natList = mGet('nationality');
  const _relList = mGet('religion');
  const _langList = mGet('mother_tongue');
  const _ccList = [{code:'+971',name:'UAE',digits:9},{code:'+91',name:'India',digits:10},{code:'+966',name:'Saudi',digits:9},{code:'+968',name:'Oman',digits:8},{code:'+973',name:'Bahrain',digits:8},{code:'+974',name:'Qatar',digits:8},{code:'+965',name:'Kuwait',digits:8},{code:'+44',name:'UK',digits:10},{code:'+1',name:'US/CA',digits:10},{code:'+63',name:'Philippines',digits:10},{code:'+92',name:'Pakistan',digits:10},{code:'+880',name:'Bangladesh',digits:10},{code:'+977',name:'Nepal',digits:10},{code:'+94',name:'Sri Lanka',digits:9},{code:'+62',name:'Indonesia',digits:12},{code:'+20',name:'Egypt',digits:10},{code:'+86',name:'China',digits:11}];
  const _empTypes = mGet('employment_type');
  const _bgList = mGet('blood_group');
  const _gradeList = mGet('grade');
  const _desList = mGet('designation');
  const _sectionList = mGet('section');
  const _visaTypes = mGet('visa_type');
  const _payModes = mGet('payment_mode');
  
  const _roleList = mGet('role');
  const _countryList = mGet('country');
  const _stateProvinces = (mastersData.state_province||[]).map(i=>i.value);
  const _relationshipList = mGet('relationship');
  const _bankList = mGet('bank');
  
  // Build country->states mapping from state_province "STATE|COUNTRY" format
  const _statesByCountry = {};
  _stateProvinces.forEach(sp => {
    const parts = sp.split('|');
    if(parts.length === 2) {
      const state = parts[0], country = parts[1];
      if(!_statesByCountry[country]) _statesByCountry[country] = [];
      _statesByCountry[country].push(state);
    }
  });
  
  // Country code mapping for phone validation
  const COUNTRY_CODES = {UAE:'+971',INDIA:'+91',PAKISTAN:'+92',BANGLADESH:'+880',NEPAL:'+977','SRI LANKA':'+94',PHILIPPINES:'+63',EGYPT:'+20',JORDAN:'+962',LEBANON:'+961',IRAQ:'+964',IRAN:'+98',SYRIA:'+963',YEMEN:'+967',OMAN:'+968','SAUDI ARABIA':'+966',QATAR:'+974',BAHRAIN:'+973',KUWAIT:'+965',ETHIOPIA:'+251',KENYA:'+254',NIGERIA:'+234','SOUTH AFRICA':'+27',UGANDA:'+256',GHANA:'+233'};
  const CODE_DIGITS = {'+971':9,'+91':10,'+92':10,'+880':10,'+977':10,'+94':9,'+63':10,'+20':10,'+962':9,'+961':8,'+964':10,'+98':10,'+963':9,'+967':9,'+968':8,'+966':9,'+974':8,'+973':8,'+965':8,'+251':9,'+254':9,'+234':10,'+27':9,'+256':9,'+233':9};
  
  // Basic Info - Name As Per Passport
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Basic Information (Name As Per Passport)</h4>';
  html += _empCodeEditRow(eid, u.name, u);
  const _fn = u.first_name || (u.name||'').split(' ')[0] || '';
  const _nameParts = (u.name||'').split(' ');
  // pt.614 — a record whose stored parts already make up the name is shown as stored (the last name may be empty)
  const _asStored = !!u.first_name && [u.first_name, u.middle_name, u.last_name].filter(Boolean).join(' ').replace(/\s+/g,' ').trim().toUpperCase() === (u.name||'').replace(/\s+/g,' ').trim().toUpperCase();
  const _mn = _asStored ? (u.middle_name||'') : (u.middle_name || (_nameParts.length > 2 ? _nameParts.slice(1,-1).join(' ') : ''));
  const _ln = _asStored ? (u.last_name||'') : (u.last_name || (_nameParts.length > 1 ? _nameParts[_nameParts.length-1] : ''));
  html += '<div class="form-row"><div class="form-group"><label>First Name *</label><input id="edit-first_name" value="'+_fn+'" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Middle Name</label><input id="edit-middle_name" value="'+_mn+'" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Last Name</label><input id="edit-last_name" placeholder="Leave empty if there is none" value="'+_ln+'" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Official Email</label><input id="edit-work_email" type="email" value="'+(u.work_email||u.email||'')+'"></div><div class="form-group"><label>Designation</label><select id="edit-designation" onchange="_rosterOverrideWarn()"><option value="">--</option>'+(u.designation && !_desList.some(d=>(d||'').toLowerCase()===u.designation.toLowerCase()) ? '<option value="'+u.designation+'" selected>'+u.designation+' (not in list)</option>' : '')+_desList.map(d=>'<option value="'+d+'"'+((u.designation||'').toLowerCase()===(d||'').toLowerCase()?' selected':'')+'>'+d+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Department</label><select id="edit-department" onchange="_rosterOverrideWarn()"><option value="">--</option>'+depts.map(d=>'<option value="'+d.name+'"'+(((u.department||'').toLowerCase()===(d.name||'').toLowerCase())?' selected':'')+'>'+d.name+'</option>').join('')+'</select></div><div class="form-group"><label>Role</label><select id="edit-role" onchange="_rosterOverrideWarn()"><option value="">--</option>'+(_roleList.length>0?_roleList:['employee','manager','director','cluster_director','zonal_director','hod','hr','coo','chairman','superadmin']).map(r=>'<option value="'+r+'"'+((u.role||'').toLowerCase()===r.toLowerCase()?' selected':'')+'>'+r.toUpperCase().replace(/_/g,' ')+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Branch</label><select id="edit-branch_id"><option value="">--</option>'+branches.map(b=>{var _bv=(window.normalizeBranch?normalizeBranch(b.branch_id||b.name):(b.branch_id||''));return '<option value="'+_bv+'"'+(((window.normalizeBranch?normalizeBranch(u.branch_id):(u.branch_id||''))===_bv)?' selected':'')+'>'+b.name+'</option>';}).join('')+'</select></div><div class="form-group"></div></div>';
  
  // Personal Details
  
  // Parse existing mobile: detect country code
  let _mobCC = '+971', _mobNum = u.mobile_number || '';
  for(const cc of _ccList) { if(_mobNum.startsWith(cc.code)) { _mobCC = cc.code; _mobNum = _mobNum.slice(cc.code.length); break; } }
  if(_mobNum.startsWith('0')) _mobNum = _mobNum.slice(1);
  _mobNum = _mobNum.replace(/[^0-9]/g,'');
  
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Personal Details</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Date of Birth *</label>'+_dateField('edit-date_of_birth', u.date_of_birth_iso)+'</div><div class="form-group"></div></div>';
  // Parse existing official & personal mobiles: detect country code
  let _offCC = '+971', _offNum = u.official_mobile || '';
  for(const cc of _ccList) { if(_offNum.startsWith(cc.code)) { _offCC = cc.code; _offNum = _offNum.slice(cc.code.length); break; } }
  _offNum = _offNum.replace(/[^0-9]/g,'');
  let _perCC = '+971', _perNum = u.personal_mobile || '';
  for(const cc of _ccList) { if(_perNum.startsWith(cc.code)) { _perCC = cc.code; _perNum = _perNum.slice(cc.code.length); break; } }
  _perNum = _perNum.replace(/[^0-9]/g,'');
  html += '<div class="form-row"><div class="form-group"><label>Official Mobile (Company)</label><div style="display:flex;gap:4px"><select id="edit-official_mobile_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccList.map(c=>'<option value="'+c.code+'"'+(c.code===_offCC?' selected':'')+'>'+c.code+' '+c.name+'</option>').join('')+'</select><input id="edit-official_mobile" value="'+_offNum+'" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div><div class="form-group"><label>Personal Mobile</label><div style="display:flex;gap:4px"><select id="edit-personal_mobile_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccList.map(c=>'<option value="'+c.code+'"'+(c.code===_perCC?' selected':'')+'>'+c.code+' '+c.name+'</option>').join('')+'</select><input id="edit-personal_mobile" value="'+_perNum+'" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div></div>';
  html += '<div style="font-size:11px;color:#8a6d3b;margin:-4px 0 8px" data-testid="edit-mobile-hint"><strong>At least one mobile is required</strong> (Official or Personal, any country code). WhatsApp login codes go to the Official Mobile first, then Personal if no official number is set.</div>';
  // Parse existing alternate phone: detect country code
  let _altCC = '+971', _altNum = u.alternate_phone || '';
  for(const cc of _ccList) { if(_altNum.startsWith(cc.code)) { _altCC = cc.code; _altNum = _altNum.slice(cc.code.length); break; } }
  _altNum = _altNum.replace(/[^0-9]/g,'');
  
  html += '<div class="form-row"><div class="form-group"><label>Personal Email</label><input id="edit-personal_email" type="email" value="'+(u.personal_email||'')+'"></div><div class="form-group"><label>Alternate Phone</label><div style="display:flex;gap:4px"><select id="edit-alt_phone_cc" style="width:120px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px">'+_ccList.map(c=>'<option value="'+c.code+'"'+(c.code===_altCC?' selected':'')+'>'+c.code+' '+c.name+'</option>').join('')+'</select><input id="edit-alternate_phone" value="'+_altNum+'" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')" style="flex:1"></div></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Gender</label><select id="edit-gender"><option value="">--</option>'+((mGet('gender').length?mGet('gender'):['MALE','FEMALE','OTHER'])).map(g=>'<option value="'+g+'"'+(((u.gender||'').toUpperCase()===String(g).toUpperCase())?' selected':'')+'>'+g+'</option>').join('')+'</select></div><div class="form-group"><label>Nationality</label><select id="edit-nationality"><option value="">--</option>'+_natList.map(n=>'<option value="'+n+'"'+((u.nationality||'').toLowerCase()===n.toLowerCase()?' selected':'')+'>'+n+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Blood Group</label><select id="edit-blood_group"><option value="">--</option>'+_bgList.map(g=>'<option value="'+g+'"'+((u.blood_group||'').toLowerCase()===(g||'').toLowerCase()?' selected':'')+'>'+g+'</option>').join('')+'</select></div><div class="form-group"><label>Marital Status</label><select id="edit-marital_status"><option value="">--</option>'+((mGet('marital_status').length?mGet('marital_status'):['SINGLE','MARRIED','DIVORCED','WIDOWED'])).map(s=>'<option value="'+s+'"'+((u.marital_status||'').toUpperCase()===String(s).toUpperCase()?' selected':'')+'>'+s+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Religion</label><select id="edit-religion"><option value="">--</option>'+_relList.map(r=>'<option value="'+r+'"'+((u.religion||'').toLowerCase()===r.toLowerCase()?' selected':'')+'>'+r+'</option>').join('')+'</select></div><div class="form-group"><label>Mother Tongue</label><select id="edit-mother_tongue"><option value="">--</option>'+_langList.map(l=>'<option value="'+l+'"'+((u.mother_tongue||'').toLowerCase()===l.toLowerCase()?' selected':'')+'>'+l+'</option>').join('')+'</select></div></div>';
  
  // UAE Address
  const _uaeAddr = u.uae_address || {};
  const _uaeEmirates = (mGet('emirate').length?mGet('emirate'):['ABU DHABI','DUBAI','SHARJAH','AJMAN','UMM AL QUWAIN','RAS AL KHAIMAH','FUJAIRAH']);
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">UAE Address</h4>';
  html += '<div class="form-row"><div class="form-group"><label>House/Flat No</label><input id="edit-uae_house_no" value="'+(_uaeAddr.house_no||'')+'"></div><div class="form-group"><label>Building Name</label><input id="edit-uae_building" value="'+(_uaeAddr.building||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Street</label><input id="edit-uae_street" value="'+(_uaeAddr.street||'')+'"></div><div class="form-group"><label>Area/Locality</label><input id="edit-uae_area" value="'+(_uaeAddr.area||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Emirate</label><select id="edit-uae_emirate"><option value="">--</option>'+_uaeEmirates.map(e=>'<option value="'+e+'"'+((_uaeAddr.emirate||'')===e?' selected':'')+'>'+e+'</option>').join('')+'</select></div><div class="form-group"><label>Postal Code</label><input id="edit-uae_postal_code" value="'+(_uaeAddr.postal_code||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Landmark</label><input id="edit-uae_landmark" value="'+(_uaeAddr.landmark||'')+'"></div><div class="form-group"><label>Address (Legacy)</label><input id="edit-address" value="'+(u.address||'')+'"></div></div>';
  
  // Home Country Address
  const _homeAddr = u.home_address || {};
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Home Country Address</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Address Line 1</label><input id="edit-home_line1" value="'+(_homeAddr.address_line1||'')+'"></div><div class="form-group"><label>Address Line 2</label><input id="edit-home_line2" value="'+(_homeAddr.address_line2||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Country</label><select id="edit-home_country" onchange="updateStateDropdown()"><option value="">--</option>'+_countryList.map(c=>'<option value="'+c+'"'+((_homeAddr.country||'')===c?' selected':'')+'>'+c+'</option>').join('')+'</select></div><div class="form-group"><label>State/Province/Emirate</label><select id="edit-home_state"><option value="">--</option></select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>City</label><input id="edit-home_city" value="'+(_homeAddr.city||'')+'"></div><div class="form-group"><label>Postal Code</label><input id="edit-home_postal_code" value="'+(_homeAddr.postal_code||'')+'"></div></div>';
  
  // Employment
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Employment Details</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Date of Joining</label>'+_dateField('edit-date_of_joining', u.date_of_joining_iso)+'</div><div class="form-group"><label>Employment Type</label><select id="edit-employment_type" onchange="_empTypeChanged(\'edit-\')"><option value="">--</option>'+_empTypes.map(t=>'<option value="'+t+'"'+((u.employment_type||'').toLowerCase()===(t||'').toLowerCase()?' selected':'')+'>'+t+'</option>').join('')+'</select></div></div>';
  html += _empStatusRow('edit-', u.employment_category || '', u.probation_end_date_iso || u.probation_end_date || '');
  html += '<div class="form-row"><div class="form-group"><label>Grade</label><select id="edit-grade"><option value="">--</option>'+_gradeList.map(g=>'<option value="'+g+'"'+((u.grade||'').toLowerCase()===(g||'').toLowerCase()?' selected':'')+'>'+g+'</option>').join('')+'</select></div><div class="form-group"><label>Section</label><select id="edit-section"><option value="">--</option>'+_sectionList.map(s=>'<option value="'+s+'"'+((u.section||'').toLowerCase()===(s||'').toLowerCase()?' selected':'')+'>'+s+'</option>').join('')+'</select></div></div>';
  
  // Sales Target Eligibility (v213.148 — HR self-serve override)
  _editingEmployee = u;
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Sales Target</h4>';
  html += '<div class="form-row"><div class="form-group" style="flex:1"><label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:500"><input type="checkbox" id="edit-always_include_in_targets" data-testid="edit-always-include-targets"'+(u.always_include_in_targets?' checked':'')+' onchange="_rosterOverrideWarn()" style="width:18px;height:18px;cursor:pointer"> Always include in Sales Targets</label><div style="font-size:11px;color:#999;margin-top:6px;line-height:1.5">Forces this employee onto the Set-Targets &amp; Performance grids even if their Department / Section / Designation does not contain &quot;SALES&quot;. Use for sellers the automatic rules miss. (Resigned / deactivated staff are still excluded.)</div><div id="edit-roster-warning" data-testid="edit-roster-warning" style="display:none;margin-top:8px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:8px 10px;font-size:12px;color:#92400E"></div></div>';
  // pt.302 — inverse override: title says SALES but the person doesn't sell (e.g. a trainee working as Guest Relations)
  html += '<div class="form-group" style="flex:1"><label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:500"><input type="checkbox" id="edit-exclude_from_targets" data-testid="edit-exclude-from-targets"'+(u.exclude_from_targets?' checked':'')+' onchange="_rosterOverrideWarn()" style="width:18px;height:18px;cursor:pointer"> Exclude from Sales Targets</label><div style="font-size:11px;color:#999;margin-top:6px;line-height:1.5">Keeps this employee OFF the Set-Targets &amp; Performance Review rosters even though their Department / Designation says SALES (e.g. a trainee working as Guest Relations). Any bills they ring still count for the store&#39;s totals. Wins over &quot;Always include&quot;.</div><div id="edit-roster-status" data-testid="edit-roster-status" style="margin-top:8px;font-size:12px;color:#6B7280"></div></div></div>';

  // Documents
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Identity Documents</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Passport Number</label><input id="edit-passport_number" value="'+(u.passport_number||'')+'"></div><div class="form-group"><label>Passport Issue Date</label>'+_dateField('edit-passport_issue_date', u.passport_issue_date_iso)+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Passport Expiry</label>'+_dateField('edit-passport_expiry', u.passport_expiry_iso, true)+'</div><div class="form-group"><label>Emirates ID</label><input id="edit-emirates_id" value="'+(u.emirates_id||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Emirates ID Issue Date</label>'+_dateField('edit-emirates_id_issue_date', u.emirates_id_issue_date_iso)+'</div><div class="form-group"><label>Emirates ID Expiry</label>'+_dateField('edit-emirates_id_expiry', u.emirates_id_expiry_iso, true)+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Visa Number</label><input id="edit-visa_number" value="'+(u.visa_number||'')+'"></div><div class="form-group"><label>Visa Issue Date</label>'+_dateField('edit-visa_issue_date', u.visa_issue_date_iso)+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label id="edit-visa_expiry_label">Visa Expiry</label>'+_dateField('edit-visa_expiry', u.visa_expiry_iso, true)+'<div id="edit-visa_expiry_note" style="display:none;font-size:11px;color:#B45309;margin-top:3px" data-testid="edit-visa-expiry-note"><i class="fas fa-exclamation-triangle" style="margin-right:4px"></i>Required for Visit Visa (60 / 90 / 100-day validity)</div></div><div class="form-group"><label>Visa Type</label><select id="edit-visa_type"><option value="">--</option>'+_visaTypes.map(v=>'<option value="'+v+'"'+((u.visa_type||'').toLowerCase()===(v||'').toLowerCase()?' selected':'')+'>'+v+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Labour ID</label><input id="edit-labour_id" value="'+(u.labour_id||'')+'"></div><div class="form-group"><label>Labour Card Expiry</label>'+_dateField('edit-labour_card_expiry', u.labour_card_expiry_iso, true)+'</div></div>';
  
  // Emergency Contact
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Emergency Contact</h4>';
  const _emergPhone = u.emergency_contact_phone||u.emergency_contact_number||'';
  let _emergCode = '+971', _emergNum = _emergPhone;
  // Parse existing phone to extract country code
  const _codeMatch = _emergPhone.match(/^(\+\d{1,3})\s*(.*)$/);
  if(_codeMatch) { _emergCode = _codeMatch[1]; _emergNum = _codeMatch[2]; }
  const _allCodes = Object.entries(COUNTRY_CODES).map(([c,code])=>({country:c,code}));
  html += '<div class="form-row"><div class="form-group"><label>Contact Name</label><input id="edit-emergency_contact_name" value="'+(u.emergency_contact_name||'')+'" oninput="this.value=this.value.replace(/[0-9]/g,\'\').toUpperCase()"></div><div class="form-group"><label>Relationship</label><select id="edit-emergency_contact_relationship"><option value="">--</option>'+_relationshipList.map(r=>'<option value="'+r+'"'+((u.emergency_contact_relationship||'').toLowerCase()===(r||'').toLowerCase()?' selected':'')+'>'+r+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Country Code</label><select id="edit-emergency_country_code" style="min-width:120px">'+_allCodes.map(c=>'<option value="'+c.code+'"'+(c.code===_emergCode?' selected':'')+'>'+c.code+' ('+c.country+')</option>').join('')+'</select></div><div class="form-group"><label>Phone Number</label><input id="edit-emergency_contact_number" value="'+_emergNum+'" oninput="this.value=this.value.replace(/[^0-9]/g,\'\')"></div></div>';
  
  // Salary
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Salary & Compensation</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Basic Salary (AED)</label><input type="number" id="edit-basic_salary" oninput="_empGrossLive(\'edit\')" value="'+(u.basic_salary||'')+'"></div><div class="form-group"><label>Housing Allowance (AED)</label><input type="number" id="edit-housing_allowance" oninput="_empGrossLive(\'edit\')" value="'+(u.housing_allowance||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Transport Allowance (AED)</label><input type="number" id="edit-transport_allowance" oninput="_empGrossLive(\'edit\')" value="'+(u.transport_allowance||'')+'"></div><div class="form-group"><label>Food Allowance (AED)</label><input type="number" id="edit-food_allowance" oninput="_empGrossLive(\'edit\')" value="'+(u.food_allowance||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Phone Allowance (AED)</label><input type="number" id="edit-phone_allowance" oninput="_empGrossLive(\'edit\')" value="'+(u.phone_allowance||'')+'"></div><div class="form-group"><label>Other Allowances (AED)</label><input type="number" id="edit-other_allowances" oninput="_empGrossLive(\'edit\')" value="'+(_empOther(u)||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Special Allowance (AED)</label><input type="number" id="edit-special_allowance" data-testid="edit-special-allowance" oninput="_empGrossLive(\'edit\')" value="'+(u.special_allowance||'')+'"></div><div class="form-group"><label>Gross Total (AED)</label><input id="edit-gross-total" data-testid="edit-gross-total" readonly style="background:#F8FAFC;font-weight:700" value="'+_empGross(u).toLocaleString()+'"></div></div>';
  
  // Bank
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Bank Details</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Bank Name</label><select id="edit-bank_name"><option value="">--</option>'+_bankList.map(b=>'<option value="'+b+'"'+((u.bank_name||'').toLowerCase()===(b||'').toLowerCase()?' selected':'')+'>'+b+'</option>').join('')+'</select></div><div class="form-group"><label>Account Number</label><input id="edit-bank_account_number" value="'+(u.bank_account_number||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>IBAN</label><input id="edit-iban" value="'+(u.iban||'')+'"></div><div class="form-group"><label>Payment Mode</label><select id="edit-payment_mode"><option value="">--</option>'+_payModes.map(p=>'<option value="'+p+'"'+((u.payment_mode||'').toLowerCase()===(p||'').toLowerCase()?' selected':'')+'>'+p+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Bank Branch</label><input id="edit-bank_branch" value="'+(u.bank_branch||'')+'"></div><div class="form-group"><label>SWIFT Code</label><input id="edit-swift_code" value="'+(u.swift_code||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>WPS Person ID</label><input id="edit-wps_person_id" value="'+(u.wps_person_id||'')+'"></div><div class="form-group"></div></div>';
  
  // Insurance
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Insurance</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Medical Insurance No.</label><input id="edit-medical_insurance_number" value="'+(u.medical_insurance_number||'')+'"></div><div class="form-group"><label>Insurance Provider</label><input id="edit-insurance_provider" value="'+(u.insurance_provider||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Insurance Card Expiry</label>'+_dateField('edit-insurance_card_expiry', u.insurance_card_expiry_iso||u.insurance_card_expiry, true)+'</div><div class="form-group"><label>Coverage Type</label><select id="edit-coverage_type"><option value="">--</option>'+['BASIC','ENHANCED','PREMIUM'].map(c=>'<option value="'+c+'"'+((u.coverage_type||'').toUpperCase()===c?' selected':'')+'>'+c+'</option>').join('')+'</select></div></div>';
  
  // Company Assets
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Company Assets</h4>';
  html += '<div class="form-row"><div class="form-group"><label>Laptop Serial No.</label><input id="edit-company_laptop" value="'+(u.company_laptop||'')+'"></div><div class="form-group"><label>Phone IMEI</label><input id="edit-company_phone" value="'+(u.company_phone||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Locker Number</label><input id="edit-locker_number" value="'+(u.locker_number||'')+'"></div><div class="form-group"><label>Uniform Size</label><select id="edit-uniform_size"><option value="">--</option>'+((mGet('uniform_size').length?mGet('uniform_size'):['XS','S','M','L','XL','XXL','XXXL'])).map(s=>'<option value="'+s+'"'+((u.uniform_size||'').toUpperCase()===String(s).toUpperCase()?' selected':'')+'>'+s+'</option>').join('')+'</select></div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Access Card No.</label><input id="edit-access_card_number" value="'+(u.access_card_number||'')+'"></div><div class="form-group"><label>Punch ID (BioTime)</label><input id="edit-biometric_id" data-testid="edit-biometric-id" placeholder="number on the punch machine" value="'+(u.biometric_id||'')+'"></div></div>';
  html += '<div class="form-row"><div class="form-group" style="flex:1"><label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:500"><input type="checkbox" id="edit-attendance_exempt" data-testid="edit-attendance-exempt"'+(u.attendance_exempt?' checked':'')+' style="width:18px;height:18px;cursor:pointer"> No punch needed (owner / partner) — working days count as present on the attendance sheet</label></div></div>';
  
  // Reporting
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Reporting Hierarchy</h4>';
  window._allUsersCache = users;
  const _empActive = users.filter(x => x.employee_id !== eid && x.is_active !== false);
  html += '<div class="form-row"><div class="form-group"><label>Manager</label>'+_empSelectHTML('edit-manager_id', _empPickList(_empActive, u.manager_id), u.manager_id)+'</div>';
  html += '<div class="form-group"><label>Director</label>'+_empSelectHTML('edit-director_id', _empPickList(_empActive, u.director_id), u.director_id)+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>HOD</label>'+_empSelectHTML('edit-hod_id', _empPickList(_empActive, u.hod_id), u.hod_id)+'</div>';
  html += '<div class="form-group"><label>Reviewer 1</label>'+_empSelectHTML('edit-reviewer_1', _empPickList(_empActive, u.reviewer_1), u.reviewer_1)+'</div></div>';
  html += '<div class="form-row"><div class="form-group"><label>Reviewer 2</label>'+_empSelectHTML('edit-reviewer_2', _empPickList(_empActive, u.reviewer_2), u.reviewer_2)+'</div><div class="form-group"><label>Reviewer 3</label>'+_empSelectHTML('edit-reviewer_3', _empPickList(_empActive, u.reviewer_3), u.reviewer_3)+'</div></div>';
  
  // Assigned Branches (for director, cluster_director, zonal_director)
  // Use canonical branch.name (UPPERCASE) so the list never shows the typo
  // variant "MUSSAFAH" beside the correct "MUSAFFAH" (same fix as the Create
  // form above). HO/Head Office is excluded — directors are never assigned
  // to head office.
  const assignedBranches = (u.assigned_branches || []).map(b => b.toUpperCase());
  // pt.489 — a store where this person is the Branch-Management director shows ticked; unticking it removes them as director
  (window._portalBranches || []).forEach(b => { const n = (b.name || b.branch_id || '').toUpperCase(); if (n && String(b.director_id || '') === String(eid) && !assignedBranches.includes(n)) assignedBranches.push(n); });
  const allBranches = (window._portalBranches || [])
    .map(b => (b.name || b.branch_id || '').toUpperCase())
    .filter(b => b && b !== 'HO' && b !== 'HEAD OFFICE');
  const uniqueBranches = Array.from(new Set(allBranches)).sort();
  html += '<h4 style="color:#C04365;margin:16px 0 8px;border-bottom:2px solid #F8E8EC;padding-bottom:4px">Assigned Branches (Directors)</h4>';
  html += '<p style="font-size:12px;color:#888;margin-bottom:8px">Select branches this employee manages. Applies to Director, Cluster Director, Zonal Director roles.</p>';
  html += '<div id="assigned-branches-list" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">';
  uniqueBranches.forEach(b => {
    const checked = assignedBranches.includes(b) ? ' checked' : '';
    html += '<label style="display:flex;align-items:center;gap:4px;background:#FDF2F4;border:1px solid #F0D4DB;border-radius:6px;padding:4px 10px;font-size:13px;cursor:pointer"><input type="checkbox" class="assigned-branch-cb" value="'+b+'"'+checked+'> '+b+'</label>';
  });
  html += '</div>';

  html += '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px;padding-top:16px;border-top:1px solid #F0D4DB">';
  html += '<button class="btn btn-outline" onclick="closeEmployeeModal()">Cancel</button>';
  html += '<button class="btn btn-primary" onclick="submitEditEmployee(\''+eid+'\')">Save Changes</button></div>';
  html += '</div></div>';
  document.getElementById('employee-modal-area').innerHTML = html;
  setTimeout(function(){ if (typeof _empTypeChanged === 'function') _empTypeChanged('edit-'); }, 0);  // pt.260
  setTimeout(_rosterOverrideWarn, 0);  // pt.302 — roster status line
  // Initialize dependent dropdowns after modal renders
  setTimeout(() => {
    const stateEl = document.getElementById('edit-home_state');
    if(stateEl) stateEl.setAttribute('data-saved', (_homeAddr.state||''));
    updateStateDropdown();
    validateEmergencyPhone();
    validateEditAltPhone();
  }, 100);
}

// pt.279 — roster sanity (mirrors backend roster_override_reason): why the override would be
// the ONLY reason this person lands on a Set-Targets roster; '' when they are a seller anyway.
let _editingEmployee = null;
// pt.302 — mirrors backend MANAGEMENT_ROLES + _NON_SELLING_DESIG_RE
const _MGMT_ROLES = ['director', 'zonal_director', 'chairman', 'coo', 'md', 'hr', 'superadmin'];
const _GUEST_RELATIONS_RE = /\b(GUEST\s*RELATIONS?\w*|GRE)\b/;   // pt.646 — Guest Relations staff in a store carry a target
const _NON_SELLING_DESIG_RE = /\b(DIRECTOR|RECEPTION\w*|CASHIER|ACCOUNTS?\w*|FINANCE|HR|HUMAN\s*RESOURCES?|IT|BARCOD\w*|SECURITY|DRIVER|HOUSEKEEP\w*|OFFICE\s*BOY|STORE\s*KEEPER|PURCHASE\w*|PROCUREMENT)\b/;
function _rosterOverrideReason(e) {
  const val = id => { const el = document.getElementById('edit-' + id); return el ? String(el.value || '') : String((e && e[id]) || ''); };
  const role = val('role').toLowerCase(), desig = val('designation').toUpperCase(), dept = val('department').toUpperCase(), section = val('section').toUpperCase();
  const branch = val('branch_id').toUpperCase();
  const isMgmt = _MGMT_ROLES.includes(role) || role.includes('director') || desig.includes('DIRECTOR');
  const nonSelling = (desig.match(_NON_SELLING_DESIG_RE) || [])[1];
  if ((dept.includes('SALES') || section.includes('SALES') || desig.includes('SALES') || _GUEST_RELATIONS_RE.test(desig)) && !isMgmt && !nonSelling && !['HO', 'HEAD OFFICE', 'HEADOFFICE'].includes(branch)) return '';
  const what = desig || dept || 'no sales role';
  if (isMgmt) return 'Store Director / management (' + (what || role) + ') — directors don\'t carry a target';
  if (nonSelling) return 'Not a selling role (' + what + ') — ' + nonSelling + ' staff don\'t carry a target';
  if (['HO', 'HEAD OFFICE', 'HEADOFFICE'].includes(branch)) return 'Head-Office staff (' + what + ') — not posted in a store';
  return 'Not a sales role (' + what + ') — no SALES in department / section / designation';
}
function _rosterOverrideWarn() {
  const cb = document.getElementById('edit-always_include_in_targets'), box = document.getElementById('edit-roster-warning');
  const ex = document.getElementById('edit-exclude_from_targets'), st = document.getElementById('edit-roster-status');
  if (!cb || !box) return;
  if (ex && ex.checked && cb.checked) { cb.checked = false; }   // exclude wins — mutually exclusive
  const why = cb.checked ? _rosterOverrideReason(_editingEmployee) : '';
  box.style.display = why ? 'block' : 'none';
  box.innerHTML = why ? '<i class="fas fa-triangle-exclamation" style="margin-right:6px"></i><b>Roster check:</b> ' + why + '. Saving will alert HR by WhatsApp + in-app and the person will appear on every Set Sales Targets roster.' : '';
  if (st) {
    const baseWhy = _rosterOverrideReason(_editingEmployee);
    let txt;
    if (ex && ex.checked) txt = '<i class="fas fa-user-slash" style="margin-right:6px;color:#B91C1C"></i>Off every Sales-Targets roster (HR exclusion).';
    else if (cb.checked) txt = '<i class="fas fa-user-check" style="margin-right:6px;color:#15803D"></i>On every Sales-Targets roster (HR override).';
    else if (baseWhy) txt = '<i class="fas fa-circle-info" style="margin-right:6px"></i>Not on the Sales-Targets roster by rule: ' + baseWhy + '.';
    else txt = '<i class="fas fa-user-check" style="margin-right:6px;color:#15803D"></i>On the Sales-Targets roster by rule (SALES in department / section / designation).';
    st.innerHTML = '<b>Roster status:</b> ' + txt;
  }
}

async function submitEditEmployee(eid) {
  // Upload profile picture first if selected
  const picInput = document.getElementById('edit-profile-pic-input');
  if (picInput && picInput.files && picInput.files.length > 0) {
    try {
      const formData = new FormData();
      formData.append('file', picInput.files[0]);
      const picRes = await fetch(API+'/users/'+eid+'/profile-picture', {method:'POST', body: formData});
      if (!picRes.ok) { const e = await picRes.json(); alert('Picture upload failed: '+(e.detail||'error')); }
    } catch(e) { alert('Picture upload error: '+e.message); }
  }
  
  const fields = ['first_name','middle_name','last_name','work_email','personal_email','designation','role','branch_id','department','mobile_number','official_mobile','personal_mobile','date_of_birth','gender','nationality','blood_group','address','religion','mother_tongue','marital_status','alternate_phone','date_of_joining','employment_type','grade','section','passport_number','passport_issue_date','passport_expiry','emirates_id','emirates_id_issue_date','emirates_id_expiry','visa_number','visa_issue_date','visa_expiry','visa_type','employment_category','probation_end_date','labour_id','labour_card_expiry','emergency_contact_name','emergency_contact_number','emergency_contact_relationship','basic_salary','housing_allowance','transport_allowance','food_allowance','phone_allowance','other_allowances','special_allowance','bank_name','bank_account_number','iban','bank_branch','swift_code','wps_person_id','payment_mode','medical_insurance_number','insurance_provider','insurance_card_expiry','coverage_type','company_laptop','company_phone','locker_number','uniform_size','access_card_number','biometric_id','manager_id','director_id','hod_id','reviewer_1','reviewer_2','reviewer_3'];
  const body = {};
  fields.forEach(f => {
    const el = document.getElementById('edit-'+f);
    if(el) {
      let val = el.value;
      if(['basic_salary','housing_allowance','transport_allowance','food_allowance','phone_allowance','other_allowances','special_allowance'].includes(f) && val) val = parseFloat(val);
      // Auto-uppercase text fields except email
      else if(typeof val === 'string' && !f.includes('email') && !['role','branch_id','manager_id','director_id','hod_id','reviewer_1','reviewer_2','reviewer_3','gender','payment_mode'].includes(f)) val = val.toUpperCase();
      body[f] = val || null;
    }
  });
  // Collect UAE address as structured object
  const uae_fields = ['house_no','building','street','area','emirate','postal_code','landmark'];
  const uae_address = {};
  uae_fields.forEach(f => {
    const el = document.getElementById('edit-uae_'+f);
    if(el && el.value) uae_address[f] = el.value;
  });
  if(Object.keys(uae_address).length > 0) body.uae_address = uae_address;
  
  // Collect Home address as structured object
  const home_map = {line1:'address_line1',line2:'address_line2',city:'city',state:'state',country:'country',postal_code:'postal_code'};
  const home_address = {};
  Object.entries(home_map).forEach(([id, key]) => {
    const el = document.getElementById('edit-home_'+id);
    if(el && el.value) home_address[key] = el.value;
  });
  if(Object.keys(home_address).length > 0) body.home_address = home_address;
  
  // Combine emergency phone with country code
  const emergCode = document.getElementById('edit-emergency_country_code');
  const emergNum = document.getElementById('edit-emergency_contact_number');
  if(emergCode && emergNum && emergNum.value) {
    body.emergency_contact_phone = emergCode.value + ' ' + emergNum.value;
    body.emergency_contact_number = emergCode.value + ' ' + emergNum.value;
  }
  
  // Collect assigned branches from checkboxes
  const assignedBranchCbs = document.querySelectorAll('.assigned-branch-cb');
  const assignedBranches = [];
  assignedBranchCbs.forEach(cb => { if(cb.checked) assignedBranches.push(cb.value); });
  body.assigned_branches = assignedBranches;
  // pt.489 — the head stores that were SHOWN ticked in this form; unticking one removes them as its director
  body.assigned_branches_heads_shown = Array.from(assignedBranchCbs).map(cb => cb.value).filter(v => (window._portalBranches || []).some(b => (b.name || b.branch_id || '').toUpperCase() === v && String(b.director_id || '') === String(eid)));
  const _aiEl = document.getElementById('edit-always_include_in_targets');
  if(_aiEl) body.always_include_in_targets = !!_aiEl.checked;
  const _axEl = document.getElementById('edit-attendance_exempt');
  if(_axEl) body.attendance_exempt = !!_axEl.checked;
  const _exEl = document.getElementById('edit-exclude_from_targets');   // pt.302
  if(_exEl) { body.exclude_from_targets = !!_exEl.checked; if(_exEl.checked) body.always_include_in_targets = false; }
  // pt.279 — roster sanity: ticking the override for an HO / non-sales person needs an explicit OK
  if(_aiEl && _aiEl.checked && !(_editingEmployee && _editingEmployee.always_include_in_targets)) {
    const why = _rosterOverrideReason(body);
    if(why && !window.confirm('⚠ Sales-target roster check\n\n' + body.name + ' will be forced onto every Set Sales Targets roster, but the rules say they are not a seller:\n' + why + '\n\nHR will be alerted by WhatsApp + in-app. Continue?')) return;
  }
  // Compose full name from parts
  const fn = (body.first_name||'').trim();
  const mn = (body.middle_name||'').trim();
  const ln = (body.last_name||'').trim();
  body.name = [fn, mn, ln].filter(Boolean).join(' ');
  // Compose mobile with country code
  const ccEl = document.getElementById('edit-mobile_cc');
  if(ccEl && body.mobile_number) {
    body.mobile_number = ccEl.value + body.mobile_number.replace(/[^0-9]/g,'');
  }
  // Compose official & personal mobiles with country code (OTP delivery numbers)
  const offCcEditEl = document.getElementById('edit-official_mobile_cc');
  if(offCcEditEl && body.official_mobile) body.official_mobile = offCcEditEl.value + body.official_mobile.replace(/[^0-9]/g,'');
  const perCcEditEl = document.getElementById('edit-personal_mobile_cc');
  if(perCcEditEl && body.personal_mobile) body.personal_mobile = perCcEditEl.value + body.personal_mobile.replace(/[^0-9]/g,'');
  // Compose alternate phone with country code
  const altCcEditEl = document.getElementById('edit-alt_phone_cc');
  const altPhEditEl = document.getElementById('edit-alternate_phone');
  if(altCcEditEl && altPhEditEl && altPhEditEl.value) {
    body.alternate_phone = altCcEditEl.value + altPhEditEl.value.replace(/[^0-9]/g,'');
  }
  // Validate mobile number digits against country code
  const _phoneRulesEdit = {'+971':9,'+91':10,'+966':9,'+968':8,'+973':8,'+974':8,'+965':8,'+44':10,'+1':10,'+63':10,'+92':10,'+880':10,'+977':10,'+94':9,'+62':12,'+20':10,'+86':11,'+962':9,'+961':8};
  if(body.mobile_number) {
    for(const [code,digits] of Object.entries(_phoneRulesEdit)) {
      if(body.mobile_number.startsWith(code)) {
        const numPart = body.mobile_number.slice(code.length);
        if(numPart.length !== digits) {
          alert('Mobile: '+code+' requires exactly '+digits+' digits after country code. You entered '+numPart.length+' digits.'); return;
        }
        break;
      }
    }
  }
  const _badDatesE = _validateDateFields('edit-');
  if(_badDatesE.length){ alert('Please fix these date field(s): '+_badDatesE.join(', ')+'.\nEnter a real calendar date in DD/MM/YYYY format (e.g. 25/10/1986).'); return; }
  const _dateLogicE = _validateDateLogic('edit-');
  if(_dateLogicE.length){ alert('Please fix these date issues:\n• '+_dateLogicE.join('\n• ')); return; }
  const _visaErrE = _empVisaRuleError('edit-'); if(_visaErrE){ alert(_visaErrE); return; }
  // Mandatory: names, DOB, at least one mobile (Official email is optional).
  const _missingE = [];
  if(!body.first_name) _missingE.push('First Name');
  if(!body.date_of_birth) _missingE.push('Date of Birth');
  if(!body.official_mobile && !body.personal_mobile && !body.mobile_number) _missingE.push('Mobile (Official or Personal)');
  if(_missingE.length){ alert('Please fill required fields: ' + _missingE.join(', ')); return; }
  // Employee code typed directly in the Edit form → re-key after the details are saved.
  const _codeEl = document.getElementById('edit-employee_id');
  const _newCode = _codeEl ? (_codeEl.value || '').trim() : '';
  const _codeChanged = !!(_codeEl && _newCode && _newCode !== String(eid));
  if(_codeChanged && !/^\d{3,4}$/.test(_newCode)){ alert('Employee code must be 3 to 4 digits (numbers only)'); return; }
  // pt.300 — Rename Guard: warn HR when the official name changes and sales spellings / targets are linked.
  const _oldName = ((_editingEmployee && _editingEmployee.name) || '').trim().toUpperCase();
  if(_oldName && body.name && body.name.toUpperCase() !== _oldName) {
    try {
      const ir = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/rename-impact?new_name='+encodeURIComponent(body.name));
      if(ir.ok) {
        const imp = await ir.json();
        if(imp.has_links) {
          const lines = ['⚠ Rename check', '', _oldName+'  →  '+body.name.toUpperCase(), ''];
          (imp.messages || []).forEach(m => lines.push('• '+m));
          lines.push('', 'Continue with the rename?');
          if(!window.confirm(lines.join('\n'))) return;
        }
      }
    } catch(_e) { /* non-blocking */ }
  }
  try {
    const res = await fetch(API+'/employees/'+eid+'/full?requested_by='+currentUser.employee_id, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!res.ok) { const d=await res.json(); alert('Error: '+(d.detail||'Update failed')); return; }
    const _saved = await res.json().catch(() => ({}));
    if(_codeChanged) { await _empRekeyAfterSave(eid, _newCode); return; }
    const _rg = _saved && _saved.rename_guard;
    if(_rg && _rg.renamed) {
      alert('Employee updated!\n\nName changed: '+_rg.old_name+' → '+_rg.new_name+'\n'
        + (_rg.linked_sales_names ? '• '+_rg.linked_sales_names+' sales spelling(s) / '+(_rg.linked_bills||0).toLocaleString()+' bill(s) stay linked\n' : '')
        + (_rg.target_month_count ? '• Targets for '+_rg.target_month_count+' month(s) stay attached\n' : '')
        + (_rg.alias_pinned ? '• Old spelling kept as an alias in Salesperson Linking\n' : ''));
    } else {
      alert('Employee updated!');
    }
    closeEmployeeModal(); navigate('users');
  } catch(e) { alert('Error: '+e.message); }
}

async function _empRekeyAfterSave(eid, nc){
  try {
    const pv = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/code-change-preview?new_code='+encodeURIComponent(nc)+'&requested_by='+encodeURIComponent(currentUser.employee_id));
    const d = await pv.json();
    if(!pv.ok){ alert('Details saved, but the code was NOT changed: '+(d.detail||'preview failed')); closeEmployeeModal(); navigate('users'); return; }
    if(!d.available){ alert('Details saved, but code '+nc+' is already used by '+(d.conflict_name||'another employee')+'. The code stays '+eid+'.'); closeEmployeeModal(); navigate('users'); return; }
    const ok = confirm('Details saved.\n\nChange employee code '+eid+' \u2192 '+nc+'?\n'+(d.total_records||0).toLocaleString()+' linked record(s) will move to the new code'+(d.reports_repointed?' and '+d.reports_repointed+' direct report(s) re-pointed':'')+'.\nThe employee must log in again with the new code (password unchanged).');
    if(!ok){ closeEmployeeModal(); navigate('users'); return; }
    const res = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/change-code', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ new_code: nc, requested_by: currentUser.employee_id })
    });
    const r = await res.json();
    if(!res.ok){ alert('Details saved, but the code change failed: '+(r.detail||'error')); closeEmployeeModal(); navigate('users'); return; }
    closeEmployeeModal();
    alert('\u2713 Employee updated and code changed to '+r.new_code+'.\nMoved '+(r.records_moved||0).toLocaleString()+' linked record(s).\nThe employee must log in again (password unchanged).');
    navigate('users');
  } catch(e){ alert('Details saved, but the code change hit an error: '+e.message); closeEmployeeModal(); navigate('users'); }
}

async function toggleEmployee(eid, enable) {
  const action = enable ? 'enable' : 'disable';
  if(!confirm((enable ? 'Enable' : 'Disable')+' employee '+eid+'?'+(enable?'':' They will not be able to login.'))) return;
  try {
    let res;
    if(enable) {
      res = await fetch(API+'/users/'+eid+'/reactivate?requested_by='+currentUser.employee_id, {method:'POST'});
    } else {
      res = await fetch(API+'/users/'+eid+'?requested_by='+currentUser.employee_id, {method:'DELETE'});
    }
    if(res.ok) { alert('Employee '+(enable?'enabled':'disabled')+'!'); navigate('users'); }
    else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
  } catch(e) { alert('Error: '+e.message); }
}

async function toggleAdminAccess(eid, makeAdmin) {
  const action = makeAdmin ? 'Grant admin access to' : 'Revoke admin access from';
  if(!confirm(action+' employee '+eid+'? This controls their ability to create forms, edit employees, manage settings, and all other admin actions.')) return;
  try {
    const res = await fetch(API+'/users/'+eid+'/toggle-admin', {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({is_admin: makeAdmin, performed_by: currentUser.employee_id})
    });
    if(res.ok) {
      alert('Admin access '+(makeAdmin?'granted':'revoked')+' for '+eid+'!');
      navigate(currentPage);
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail||'Failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

// =========== Welcome WhatsApp (pt.579) — sent only when someone who can edit employees taps it ===========
function _empWelWhen(iso, withTime){
  if(!iso) return '';
  const o = {timeZone:'Asia/Dubai', day:'2-digit', month:'2-digit', year:'numeric'};
  if(withTime){ o.hour = '2-digit'; o.minute = '2-digit'; o.hour12 = false; }
  try { return new Date(iso).toLocaleString('en-GB', o); } catch(e){ return String(iso).slice(0,10); }
}
function _empWelcomeBtn(u){
  const w = u.welcome || {};
  let style = 'background:#25D366;color:#fff', label = '<i class="fab fa-whatsapp" style="margin-right:3px"></i>Send welcome', title = 'Send the new-joiner welcome on WhatsApp';
  if(w.last_sent_at){
    style = 'background:#DCFCE7;color:#166534;border:1px solid #86EFAC';
    label = '<i class="fas fa-check" style="margin-right:3px"></i>Welcome sent '+_empWelWhen(w.last_sent_at);
    title = 'Last sent '+_empWelWhen(w.last_sent_at, true)+' — tap to see it or send again';
  } else if(w.status === 'failed'){
    style = 'background:#FEF3C7;color:#92400E;border:1px solid #FCD34D';
    label = '<i class="fas fa-rotate-right" style="margin-right:3px"></i>Welcome failed — retry';
    title = 'The last try did not reach them';
  }
  return '<button class="btn" style="padding:4px 8px;font-size:10px;'+style+'" data-testid="emp-welcome-btn-'+_empEsc(u.employee_id)+'" title="'+_empEsc(title)+'" onclick="showWelcomeModal(\''+_empEsc(u.employee_id)+'\')">'+label+'</button>';
}
function closeWelcomeModal(){ const el = document.getElementById('welcome-modal'); if(el) el.remove(); }
async function showWelcomeModal(eid){
  closeWelcomeModal();
  const wrap = document.createElement('div');
  wrap.id = 'welcome-modal';
  wrap.setAttribute('data-testid', 'welcome-modal');
  wrap.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:9999;display:flex;align-items:center;justify-content:center';
  wrap.onclick = function(ev){ if(ev.target === wrap) closeWelcomeModal(); };
  wrap.innerHTML = '<div id="welcome-card" style="background:#fff;border-radius:12px;width:min(560px,94vw);max-height:90vh;overflow:auto;padding:18px 20px;box-shadow:0 20px 50px rgba(0,0,0,0.25)"><div style="color:#6B7280;font-size:13px">Loading…</div></div>';
  document.body.appendChild(wrap);
  await _welLoad(eid);
}
async function _welLoad(eid){
  const card = document.getElementById('welcome-card'); if(!card) return;
  try {
    const r = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/welcome');
    const d = await r.json();
    if(!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Could not load the welcome message');
    card.innerHTML = _welHtml(d);
  } catch(e){
    card.innerHTML = '<div data-testid="welcome-load-error" style="color:#B91C1C;font-size:13px;margin-bottom:12px">'+_empEsc(e.message)+'</div><button class="btn" data-testid="welcome-cancel-btn" onclick="closeWelcomeModal()">Close</button>';
  }
}
function _welLastHtml(w){
  if(!w || !w.at) return '<div data-testid="welcome-last" style="font-size:12px;color:#6B7280;margin-bottom:10px">Not sent yet.</div>';
  let s = '';
  if(w.last_sent_at) s += 'Last sent <b>'+_empWelWhen(w.last_sent_at, true)+'</b>'+(w.count > 1 ? ' · sent '+w.count+' times' : '');
  if(w.status !== 'sent'){
    const why = w.status === 'suppressed' ? 'held back (preview safety mode — nothing was sent)' : 'failed'+(w.error ? ' — '+_empEsc(w.error) : '');
    s += (s ? '<br>' : '')+'Last try '+_empWelWhen(w.at, true)+' by '+_empEsc(w.by_name || w.by)+': '+why;
  } else {
    s += ' by '+_empEsc(w.by_name || w.by)+' to '+_empEsc(w.to_source)+' number '+_empEsc(w.to);
  }
  const bg = w.status === 'sent' ? '#F0FDF4;border:1px solid #BBF7D0;color:#166534' : '#FFFBEB;border:1px solid #FDE68A;color:#92400E';
  return '<div data-testid="welcome-last" style="font-size:12px;background:'+bg+';border-radius:8px;padding:8px 10px;margin-bottom:10px">'+s+'</div>';
}
function _welHtml(d){
  const eid = _empEsc(d.employee_id), L = d.links || {};
  let h = '<div style="display:flex;align-items:flex-start;gap:10px;margin-bottom:12px"><div style="flex:1"><h3 style="margin:0;font-size:16px"><i class="fab fa-whatsapp" style="color:#25D366;margin-right:6px"></i>Welcome message — '+_empEsc(d.name)+' ('+eid+')</h3>';
  h += '<div style="font-size:11px;color:#6B7280;margin-top:3px">Sent on WhatsApp only when you tap Send. Their password is not changed.</div></div>';
  h += '<button class="btn" style="padding:2px 9px" data-testid="welcome-close-btn" onclick="closeWelcomeModal()">✕</button></div>';
  h += _welLastHtml(d.last);
  if(d.problem) h += '<div data-testid="welcome-problem" style="font-size:12px;background:#FEF2F2;border:1px solid #FECACA;color:#B91C1C;border-radius:8px;padding:8px 10px;margin-bottom:10px">'+_empEsc(d.problem)+'</div>';
  else h += '<div data-testid="welcome-to" style="font-size:12px;margin-bottom:8px">To: <b>'+_empEsc(d.to)+'</b> <span style="color:#6B7280">('+_empEsc(d.to_source)+' number)</span></div>';
  h += '<pre data-testid="welcome-preview" style="white-space:pre-wrap;font-family:inherit;font-size:13px;line-height:1.5;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:10px 12px;margin:0 0 12px">'+_empEsc(d.text)+'</pre>';
  h += '<details data-testid="welcome-links" style="margin-bottom:14px;font-size:12px"'+(L.android_link || L.ios_link ? '' : ' open')+'><summary style="cursor:pointer;font-weight:700;color:#374151">App download links</summary>';
  h += '<div style="color:#6B7280;margin:6px 0 8px">Until the Play Store / App Store links are added, the message opens the web app: '+_empEsc(L.web_link)+'</div>';
  h += '<label style="display:block;margin-bottom:6px">Android (Play Store)<input id="wel-android" data-testid="welcome-android-link" data-keep-case="1" type="url" placeholder="https://play.google.com/…" value="'+_empEsc(L.android_link)+'" style="display:block;width:100%;box-sizing:border-box;padding:7px 9px;border:1px solid #D1D5DB;border-radius:6px;margin-top:3px"></label>';
  h += '<label style="display:block;margin-bottom:8px">iPhone (App Store)<input id="wel-ios" data-testid="welcome-ios-link" data-keep-case="1" type="url" placeholder="https://apps.apple.com/…" value="'+_empEsc(L.ios_link)+'" style="display:block;width:100%;box-sizing:border-box;padding:7px 9px;border:1px solid #D1D5DB;border-radius:6px;margin-top:3px"></label>';
  h += '<button class="btn" style="font-size:12px;padding:5px 12px" data-testid="welcome-links-save" onclick="_welSaveLinks(\''+eid+'\')">Save links</button> <span id="wel-links-msg" data-testid="welcome-links-msg" style="margin-left:6px"></span>';
  if(L.updated_at) h += '<div style="color:#9CA3AF;margin-top:6px">Links last changed '+_empWelWhen(L.updated_at, true)+' by '+_empEsc(L.updated_by_name)+'</div>';
  h += '</details>';
  h += '<div id="wel-result" data-testid="welcome-result" style="font-size:12px;margin-bottom:10px"></div>';
  h += '<div style="display:flex;gap:8px;justify-content:flex-end"><button class="btn" data-testid="welcome-cancel-btn" onclick="closeWelcomeModal()">Cancel</button>';
  h += '<button class="btn" id="wel-send" data-testid="welcome-send-btn" style="background:#25D366;color:#fff'+(d.can_send ? '' : ';opacity:0.5;cursor:not-allowed')+'"'+(d.can_send ? '' : ' disabled')+' onclick="_welSend(\''+eid+'\')"><i class="fab fa-whatsapp" style="margin-right:5px"></i>'+((d.last && d.last.last_sent_at) ? 'Send again' : 'Send on WhatsApp')+'</button></div>';
  return h;
}
async function _welSaveLinks(eid){
  const msg = document.getElementById('wel-links-msg');
  const body = {android_link: (document.getElementById('wel-android')||{}).value || '', ios_link: (document.getElementById('wel-ios')||{}).value || ''};
  if(msg){ msg.style.color = '#6B7280'; msg.textContent = 'Saving…'; }
  try {
    const r = await fetch(API+'/employees/welcome-settings', {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const d = await r.json();
    if(!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Could not save');
    await _welLoad(eid);
    const m2 = document.getElementById('wel-links-msg'); if(m2){ m2.style.color = '#166534'; m2.textContent = 'Saved — used for every welcome message from now on.'; }
    const det = document.querySelector('[data-testid="welcome-links"]'); if(det) det.open = true;
  } catch(e){ if(msg){ msg.style.color = '#B91C1C'; msg.textContent = e.message; } }
}
async function _welSend(eid){
  const btn = document.getElementById('wel-send'), out = document.getElementById('wel-result');
  if(btn){ btn.disabled = true; btn.style.opacity = '0.6'; btn.innerHTML = 'Sending…'; }
  try {
    const r = await fetch(API+'/employees/'+encodeURIComponent(eid)+'/send-welcome', {method:'POST'});
    const d = await r.json();
    if(!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Could not send');
    const row = document.querySelector('[data-testid="emp-welcome-btn-'+eid+'"]');
    if(row) row.outerHTML = _empWelcomeBtn({employee_id: eid, welcome: d});
    (window._allUsersCache || []).forEach(function(u){ if(u.employee_id === eid) u.welcome = d; });
    await _welLoad(eid);
    const o2 = document.getElementById('wel-result');
    if(o2){
      if(d.status === 'sent'){ o2.style.color = '#166534'; o2.textContent = 'Sent to '+d.to+' ('+d.to_source+' number).'; }
      else if(d.status === 'suppressed'){ o2.style.color = '#92400E'; o2.textContent = 'Held back by the preview safety mode — nothing was sent. It will send on the live site.'; }
      else { o2.style.color = '#B91C1C'; o2.textContent = 'Could not send: '+(d.error || 'WhatsApp did not accept it')+'.'; }
    }
  } catch(e){
    if(out){ out.style.color = '#B91C1C'; out.textContent = e.message; }
    if(btn){ btn.disabled = false; btn.style.opacity = '1'; btn.innerHTML = '<i class="fab fa-whatsapp" style="margin-right:5px"></i>Try again'; }
  }
}


// =========== Portal Access modal ===========
// Friendly labels for each portal module key — falls back to the backend meta label /
// title-cased key for any module the map doesn't cover yet. Shared by the picker and
// the row badges (pt.367).
const PORTAL_MODULE_LABELS = {
    'dashboard': 'Dashboard (Home)',
    'sales-analysis': 'Sales Analysis',
    'sales-dashboard': 'Sales Dashboard',
    'scheduled-reports': 'Scheduled Reports',
    'incentive-calculator': 'Incentive Calculator',
    'incentive-settings': 'Incentive Settings',
    'incentive-pool': 'Pool Distribution',
    'incentive-exemptions': 'Zero-Making Exemptions',
    'target-audit': 'Target Audit Log',
    'payroll-analytics': 'Payroll Analytics',
    'payroll-settings': 'Payroll Settings',
    'salary-grades': 'Salary Grades',
    'employee-salary': 'Employee Salary',
    'advances': 'Advances / Loans',
    'payroll-process': 'Payroll Processing',
    'payslips': 'Payslips',
    'users': 'Employee Management',
    'scores': 'Score Dashboard',
    'store-ranking': 'Store Ranking',
    'employee-positions': 'Employee Positions',
    'hr-completed': 'Completed Reviews',
    'shift-master': 'Shift Master',
    'weekly-off-rules': 'Weekly Off Rules',
    'leave-accrual-rules': 'Leave Accrual Rules',
    'leave-documents': 'Leave Documents',
    'holiday-master': 'Holiday Master',
    'roster-management': 'Roster Management',
    'leave-accrual-run': 'Leave Accrual Run',
    'branch-locations': 'Branch GPS Locations',
    'face-approvals': 'Face Approvals',
    'biotime-dashboard': 'BioTime Integration',
    'mobile-checkin-config': 'Mobile Check-in Config',
    'master-settings': 'Master Settings',
    'categories': 'Categories',
    'crm-customers': 'CRM Customers',
    'walkins-admin': 'Walk-Ins Admin',
    'helpdesk-settings': 'Helpdesk / SLA',
    'ticket-visibility': 'Ticket Visibility',
    'ticket-categories-mgmt': 'Ticket Categories',
    'ticket-dashboard': 'Ticketing Dashboard',
    'ticket-routing': 'Ticket Routing',
    'ticket-escalation': 'Store Ticket Escalation',
    'escalation-board': 'Escalation Board',
    'it-assets': 'IT Assets',
    'settings': 'System Settings',
    'admin-management': 'Admin Management',
    'team-assignment': 'Team Assignment',
    'login-audit': 'Login Audit',
    'notification-center': 'Notification Center',
    'hr-scheduler': 'HR Scheduler',
    'performance-reports': 'Performance Reports',
    'analytics-dashboard': 'Analytics Dashboard',
    'alert-config': 'Alert Configuration',
    'sop-management': 'SOP Management',
    'api-config': 'API Configuration',
    'api-docs': 'API Documentation',
    'erp-integration': 'JewelStep ERP',
    'upload': 'Data Upload',
    'reports': 'Reports & Download',
    'forms': 'Form Management',
    'salesperson-linking': 'Salesperson Linking',
    'branches-admin': 'Branches',
    'licence-calendar': 'Licence Calendar',
    'crm-admin': 'CRM (Customers, Occasions, Leads)',
    'scheme-customers': 'Scheme Customers',
    'email-settings': 'Email Settings',
    'task-management': 'Task Management',
    'task-compliance': 'Task Compliance',
    'employee-feedback': 'Employee Feedback',
    'notification-report': 'Notification Report',
    'permission-center': 'Permission Center',
    'password-mgmt': 'Password Management',
    'audit-log': 'Audit Log',
    'profile-approvals': 'Profile Approvals',
    'db-backup': 'Database Backup',
    'data-migration': 'Data Migration',
    'stock-turn': 'Stock Turn',
    'audit-signoffs': 'Audit Sign-Off Dashboard',
    'category-remap': 'Category Re-map',
    'trusted-devices-admin': 'Trusted Devices',
    'security-log': 'Security Log',
    'procurement': 'Procurement (ERP)',
    'travel': 'Travel Requests',
};
const _portalModuleLabel = (k) => PORTAL_MODULE_LABELS[k] || String(k || '').replace(/-/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

// pt.367 — Access Summary badges on each employee row (HR / 007 / SuperAdmin view):
// portal modules (hover for the list) + special roles (Travel desk, Accounts, store head …).
const _ACC_GROUP_STYLE = {
  travel: ['#1D4ED8', '#DBEAFE'], procurement: ['#0F766E', '#CCFBF1'], store: ['#7C3AED', '#EDE9FE'],
  hod: ['#B45309', '#FEF3C7'], stock: ['#4338CA', '#E0E7FF'], it: ['#0369A1', '#E0F2FE'], crm: ['#BE185D', '#FCE7F3'],
};
function _accPill(text, fg, bg, title, testid) {
  return '<span data-testid="'+testid+'" title="'+String(title || text).replace(/"/g, '&quot;')+'" style="display:inline-block;background:'+bg+';color:'+fg+';border:1px solid '+fg+'33;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;white-space:nowrap;line-height:16px">'+text+'</span>';
}
function _accPortalBadge(u) {
  const list = Array.isArray(u.portal_access) ? u.portal_access : [];
  if (!list.length) return '';
  const names = list.map(_portalModuleLabel);
  const text = '<i class="fas fa-window-maximize" style="margin-right:3px;font-size:9px"></i>Portal · ' + list.length;
  return _accPill(text, '#0369A1', '#E0F2FE', 'Web portal modules: ' + names.join(', '), 'acc-portal-'+u.employee_id);
}
async function _loadAccessBadges() {
  try {
    const r = await fetch(API + '/employees/access-summary');
    if (!r.ok) return;
    const d = await r.json();
    const roles = d.roles || {};
    document.querySelectorAll('.acc-badges').forEach(el => {
      const eid = el.getAttribute('data-eid');
      (roles[eid] || []).forEach((role, i) => {
        const [fg, bg] = _ACC_GROUP_STYLE[role.group] || ['#374151', '#F3F4F6'];
        el.insertAdjacentHTML('beforeend', _accPill(role.label, fg, bg, role.label, 'acc-role-'+eid+'-'+i));
      });
    });
  } catch (e) { /* badges are decoration — never block the list */ }
}

// Lets a superadmin grant per-module portal access to a non-admin user
// (e.g. Accounts team). Loads the module whitelist + bundles from the
// backend; pre-checks whatever the user already has. Includes a one-
// click "Apply Accounts bundle" button so the Accounts hire workflow is
// fast.
async function showPortalAccessModal(eid, name) {
  let bundles = {}, allModules = [], metaByKey = {};
  let current = [], currentBranches = [];
  let allBranches = [];
  try {
    const [bundlesRes, currentRes, branchesRes] = await Promise.all([
      fetch(API+'/portal-access/bundles?requester_id='+encodeURIComponent(currentUser.employee_id)).then(r => r.json()),
      fetch(API+'/users/'+eid+'/portal-access?requester_id='+encodeURIComponent(currentUser.employee_id)).then(r => r.json()),
      fetch(API+'/portal-access/branches?requester_id='+encodeURIComponent(currentUser.employee_id)).then(r => r.json()),
    ]);
    bundles = bundlesRes.bundles || {};
    allModules = bundlesRes.all_modules || [];
    (bundlesRes.all_modules_meta || []).forEach(m => { metaByKey[m.key] = m; });
    current = currentRes.portal_access || [];
    currentBranches = (currentRes.portal_branches || []).map(b => b.toUpperCase());
    allBranches = (branchesRes.branches || []).map(b => b.toUpperCase());
    window._paGrantAll = !!currentRes.can_view_all_branches || ['superadmin', 'coo', 'chairman', 'md'].includes(String(currentRes.role || '').toLowerCase());
    window._paAssigned = currentRes.assigned_branches || [];
    window._paActionModules = currentRes.action_modules || {};
    window._paHeldActions = Object.assign({ employees: currentRes.employees_actions || [] }, currentRes.held_actions || {});
  } catch(e) {
    alert('Failed to load portal access info: '+e.message);
    return;
  }

  const LABELS = PORTAL_MODULE_LABELS;
  const labelOf = (k) => LABELS[k] || (metaByKey[k] && metaByKey[k].label) || k.replace(/-/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

  // Group modules by section for a cleaner UI.
  const GROUPS = [
    {title: 'Sales & Incentives', keys: ['sales-analysis', 'sales-dashboard', 'stock-turn', 'scheduled-reports', 'incentive-calculator', 'incentive-settings', 'incentive-pool', 'incentive-exemptions', 'target-audit', 'audit-signoffs', 'salesperson-linking']},
    {title: 'Payroll', keys: ['attendance-sheet', 'payroll-analytics', 'payroll-settings', 'salary-grades', 'employee-salary', 'advances', 'payroll-process', 'payslips']},
    {title: 'HR & People', keys: ['dashboard', 'users', 'scores', 'store-ranking', 'employee-positions', 'hr-completed', 'employee-feedback', 'profile-approvals']},
    {title: 'Attendance', keys: ['late-rules', 'shift-master', 'weekly-off-rules', 'leave-accrual-rules', 'leave-documents', 'holiday-master', 'roster-management', 'leave-accrual-run', 'branch-locations', 'face-approvals', 'biotime-dashboard', 'mobile-checkin-config']},
    {title: 'Masters & Branches', keys: ['master-settings', 'categories', 'branches-admin', 'licence-calendar', 'category-remap']},
    {title: 'Customers — CRM & Scheme', keys: ['crm-admin', 'scheme-customers', 'crm-customers', 'walkins-admin']},
    {title: 'Tickets / Tasks', keys: ['helpdesk-settings', 'ticket-visibility', 'ticket-categories-mgmt', 'ticket-dashboard', 'ticket-routing', 'ticket-escalation', 'escalation-board', 'task-management', 'task-compliance']},
    {title: 'Procurement & IT Assets', keys: ['procurement', 'it-assets']},
    {title: 'Travel', keys: ['travel']},
    {title: 'Admin & Integrations', keys: ['settings', 'admin-management', 'team-assignment', 'permission-center', 'password-mgmt', 'login-audit', 'audit-log', 'trusted-devices-admin', 'notification-center', 'notification-report', 'email-settings', 'hr-scheduler', 'performance-reports', 'analytics-dashboard', 'alert-config', 'sop-management', 'api-config', 'api-docs', 'erp-integration', 'db-backup', 'data-migration', 'security-log']},
    {title: 'Data', keys: ['upload', 'reports', 'forms']},
  ];
  // pt.275 — auto-file newly discovered modules into the right section using the
  // backend's category (module_registry.infer_category); only truly unknown ones
  // fall through to "Other Modules".
  const CAT_TO_GROUP = {
    'Sales': 'Sales & Incentives', 'Incentives': 'Sales & Incentives', 'Payroll': 'Payroll',
    'People': 'HR & People', 'Performance': 'HR & People', 'Home': 'HR & People',
    'Attendance': 'Attendance', 'Leave': 'Attendance', 'Data': 'Data',
    'Helpdesk': 'Tickets / Tasks', 'Operations': 'Tickets / Tasks', 'Travel': 'Travel',
    'Procurement': 'Procurement & IT Assets', 'Admin': 'Admin & Integrations', 'Permissions': 'Admin & Integrations', 'Reports': 'Admin & Integrations',
  };
  const _grouped = new Set();
  GROUPS.forEach(g => g.keys.forEach(k => _grouped.add(k)));
  const _autoFiled = new Set();
  const _others = [];
  (allModules || []).forEach(k => {
    if (_grouped.has(k) || k === 'manual') return;
    const cat = (metaByKey[k] || {}).category;
    const g = CAT_TO_GROUP[cat] && GROUPS.find(x => x.title === CAT_TO_GROUP[cat]);
    if (g) { g.keys.push(k); _autoFiled.add(k); _grouped.add(k); } else _others.push(k);
  });

  const currentSet = new Set(current);
  const currentBranchSet = new Set(currentBranches);
  let modalHtml = '<div id="portal-access-modal" style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:9999;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)closePortalAccessModal()">';
  modalHtml += '<div style="background:#fff;border-radius:12px;width:min(720px,92vw);max-height:90vh;display:flex;flex-direction:column;overflow:hidden">';
  modalHtml += '<div style="padding:16px 20px;border-bottom:1px solid #E5E7EB;display:flex;align-items:center;gap:10px">';
  modalHtml += '<div style="flex:1"><h3 style="margin:0;font-size:16px">Portal Access — '+name+' ('+eid+')</h3><div style="font-size:11px;color:#6B7280;margin-top:2px">Pick which portal modules this user can see. Empty list = no portal access.</div></div>';
  modalHtml += '<button class="btn" onclick="closePortalAccessModal()" style="background:#E5E7EB;color:#000">Close</button></div>';

  modalHtml += '<div style="padding:10px 20px;background:#F9FAFB;border-bottom:1px solid #E5E7EB;display:flex;flex-wrap:wrap;gap:8px;align-items:center">';
  modalHtml += '<span style="font-size:11px;font-weight:700;color:#6B7280;text-transform:uppercase;letter-spacing:0.4px">Quick presets</span>';
  Object.keys(bundles).forEach(b => {
    modalHtml += '<button class="btn" style="padding:5px 10px;font-size:11px;background:#0EA5E9;color:#fff" onclick="applyPortalBundle(\''+b+'\')">Apply '+b.charAt(0).toUpperCase()+b.slice(1)+' bundle ('+bundles[b].length+' modules)</button>';
  });
  modalHtml += '<button class="btn" style="padding:5px 10px;font-size:11px;background:#DC2626;color:#fff;margin-left:auto" onclick="clearPortalAccess()">Clear all</button>';
  modalHtml += '</div>';

  modalHtml += '<div style="overflow-y:auto;padding:14px 20px;flex:1">';

  // Branch scope picker — limits the user's data view to the selected
  // branches (Sales Dashboard, branch targets, etc.). pt.412 — the choice is
  // explicit: "All branches" OR specific stores (saving with neither is blocked).
  const allTicked = currentBranchSet.size === 0 ? 'checked' : '';
  modalHtml += '<div style="margin-bottom:16px;padding:10px 12px;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:8px" data-testid="pa-branch-scope">';
  modalHtml += '<div style="font-size:11px;font-weight:800;color:#0C4A6E;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:6px">Branch Scope <span style="font-weight:500;color:#075985;text-transform:none;letter-spacing:0">— tick "All branches" or pick the stores this user may see</span></div>';
  // pt.454 — one rule everywhere: "All branches" in Permission Center (or a leadership role) wins; a store list here can
  // only ADD stores for directors / managers / staff (it narrows only HR / HOD accountants). Say so, so a stale list
  // is never mistaken for the reason a store is hidden.
  if (window._paGrantAll) {
    modalHtml += '<div data-testid="pa-branch-grant-note" style="font-size:11px;color:#065F46;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:6px;padding:6px 8px;margin-bottom:8px"><i class="fas fa-check-circle" style="margin-right:5px"></i><b>Permission Center already grants this user ALL branches</b> — every store, including ones added later, in Sales, Stock Turn, targets and reports. A store list below cannot narrow that; tick "All branches" here too to keep it tidy.</div>';
  } else if ((window._paAssigned || []).length) {
    modalHtml += '<div data-testid="pa-branch-grant-note" style="font-size:11px;color:#92400E;background:#FFFBEB;border:1px solid #FDE68A;border-radius:6px;padding:6px 8px;margin-bottom:8px"><i class="fas fa-info-circle" style="margin-right:5px"></i>Permission Center assigns: <b>' + window._paAssigned.join(', ') + '</b>. Stores ticked here are ADDED to those (grants add up). To give every store, use "All branches".</div>';
  }
  modalHtml += '<div style="display:flex;flex-wrap:wrap;gap:6px">';
  modalHtml += '<label style="display:flex;align-items:center;gap:5px;padding:5px 10px;background:#0C4A6E;color:#fff;border:1px solid #0C4A6E;border-radius:999px;font-size:11px;font-weight:700;cursor:pointer"><input type="checkbox" id="pa-br-all" data-testid="pa-branch-all" '+allTicked+' onchange="_paBranchAllToggled(this)">All branches</label>';
  allBranches.forEach(b => {
    const checked = currentBranchSet.has(b) ? 'checked' : '';
    modalHtml += '<label style="display:flex;align-items:center;gap:5px;padding:5px 10px;background:#fff;border:1px solid #BAE6FD;border-radius:999px;font-size:11px;font-weight:600;cursor:pointer"><input type="checkbox" class="pa-br" data-branch="'+b+'" '+checked+' onchange="_paBranchToggled()">'+b+'</label>';
  });
  if (allBranches.length === 0) {
    modalHtml += '<span style="font-size:11px;color:#6B7280;font-style:italic">No branches discovered yet — upload sales data first.</span>';
  }
  modalHtml += '</div><div id="pa-branch-hint" data-testid="pa-branch-hint" style="font-size:11px;color:#075985;margin-top:6px">'+_paBranchHintText(currentBranchSet.size === 0, currentBranches)+'</div></div>';

  // Live module search — quickly find any module in the long list.
  modalHtml += '<div style="position:sticky;top:-14px;background:#fff;padding:8px 0 10px;margin:-2px 0 8px;z-index:3;border-bottom:1px solid #F1F5F9"><input id="pa-module-search" data-testid="portal-access-search" type="text" placeholder="🔍  Search modules…" oninput="filterPortalModules(this.value)" autocomplete="off" style="width:100%;padding:9px 12px;border:1px solid #E0C4CB;border-radius:8px;font-size:13px;box-sizing:border-box;outline:none"><div id="pa-search-empty" style="display:none;font-size:12px;color:#9CA3AF;margin-top:8px;text-align:center">No module matches your search.</div></div>';

  GROUPS.forEach(g => {
    if (!g.keys.length) return;
    modalHtml += '<div class="pa-group" data-testid="pa-group-'+g.title.toLowerCase().replace(/[^a-z]+/g, '-')+'" style="margin-bottom:14px"><div style="font-size:11px;font-weight:800;color:#1A1A2E;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:6px;padding-bottom:4px;border-bottom:1px solid #E5E7EB">'+g.title+'</div>';
    modalHtml += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px">';
    g.keys.forEach(k => {
      const am0 = _paActionModuleFor(k);
      // pt.526 — a sensitive page this person already holds (e.g. HR's attendance sheet) starts ticked when they have a module list
      const held0 = am0 && am0.sensitive && currentSet.size > 0 && (((window._paHeldActions || {})[am0.rbac]) || []).includes('view');
      const checked = (currentSet.has(k) || held0) ? 'checked' : '';
      const tag = _autoFiled.has(k) ? ' <span data-testid="pa-autofiled-'+k+'" title="Newly discovered module — filed here automatically" style="font-size:9px;font-weight:800;color:#B45309;background:#FEF3C7;border-radius:999px;padding:1px 6px;letter-spacing:.3px">NEW</span>' : '';
      const am = _paActionModuleFor(k);
      modalHtml += '<label style="display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer"><input type="checkbox" class="pa-cb" data-key="'+k+'" '+checked+(am ? ' onchange="_paModuleToggled(\''+k+'\')"' : '')+'><span>'+labelOf(k)+tag+'</span></label>';
      if (am) modalHtml += _paActionBlock(k, am, !!checked);
    });
    modalHtml += '</div></div>';
  });

  // Anything the category filer could not place still surfaces here, so a
  // brand-new portal module is never hidden from the picker.
  if (_others.length) {
    modalHtml += '<div class="pa-group" style="margin-bottom:14px" data-testid="portal-access-other-modules"><div style="font-size:11px;font-weight:800;color:#B45309;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:6px;padding-bottom:4px;border-bottom:1px solid #FDE68A">Other Modules <span style="font-weight:500;color:#92400E;text-transform:none;letter-spacing:0">— newly discovered</span></div>';
    modalHtml += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px">';
    _others.forEach(k => {
      const checked = currentSet.has(k) ? 'checked' : '';
      modalHtml += '<label style="display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer"><input type="checkbox" class="pa-cb" data-key="'+k+'" '+checked+'><span>'+labelOf(k)+'</span></label>';
    });
    modalHtml += '</div></div>';
  }
  modalHtml += '</div>';

  modalHtml += '<div style="padding:12px 20px;border-top:1px solid #E5E7EB;display:flex;gap:8px;justify-content:flex-end;background:#F9FAFB">';
  modalHtml += '<button class="btn" style="background:#E5E7EB;color:#000" onclick="closePortalAccessModal()">Cancel</button>';
  modalHtml += '<button class="btn" style="background:#0EA5E9;color:#fff" onclick="savePortalAccess(\''+eid+'\')">Save changes</button>';
  modalHtml += '</div></div></div>';

  document.body.insertAdjacentHTML('beforeend', modalHtml);
}

// Live-filter the Portal Access module checkboxes by visible name OR key;
// hides sections with no match and shows an empty-state note.
function filterPortalModules(q) {
  q = (q || '').trim().toLowerCase();
  const modal = document.getElementById('portal-access-modal');
  if (!modal) return;
  let anyAtAll = false;
  modal.querySelectorAll('.pa-group').forEach(group => {
    let anyVisible = false;
    group.querySelectorAll('label').forEach(lbl => {
      const cb = lbl.querySelector('.pa-cb');
      const key = cb ? (cb.getAttribute('data-key') || '').toLowerCase() : '';
      const txt = (lbl.textContent || '').toLowerCase();
      const match = !q || txt.indexOf(q) !== -1 || key.indexOf(q) !== -1;
      lbl.style.display = match ? '' : 'none';
      if (match) anyVisible = true;
    });
    group.style.display = anyVisible ? '' : 'none';
    if (anyVisible) anyAtAll = true;
  });
  const empty = document.getElementById('pa-search-empty');
  if (empty) empty.style.display = (q && !anyAtAll) ? 'block' : 'none';
}

function closePortalAccessModal() {
  const el = document.getElementById('portal-access-modal');
  if (el) el.remove();
}

// pt.412 — self-serve action ticks ("What can they DO here?") under portal modules that have an RBAC twin
// (today: Employee Management → Edit / Add). Saved into the user's Permission Center override by the backend.
function _paActionModuleFor(portalKey) {
  const mods = window._paActionModules || {};
  for (const rbac in mods) if (mods[rbac].portal_key === portalKey) return Object.assign({ rbac: rbac }, mods[rbac]);
  return null;
}
function _paActionBlock(portalKey, am, shown) {
  const held = new Set(((window._paHeldActions || {})[am.rbac]) || []);
  let h = '<div id="pa-actions-'+portalKey+'" data-testid="pa-actions-'+portalKey+'" style="grid-column:1/-1;margin:-2px 0 6px 22px;padding:8px 10px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;display:'+(shown ? 'block' : 'none')+'">';
  h += '<div style="font-size:10.5px;font-weight:800;color:#92400E;text-transform:uppercase;letter-spacing:.4px;margin-bottom:5px">What can they do here? <span style="font-weight:500;text-transform:none;letter-spacing:0">— View is always included</span></div>';
  (am.actions || []).forEach(a => {
    h += '<label style="display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;margin:3px 0"><input type="checkbox" class="pa-act" data-rbac="'+am.rbac+'" data-action="'+a+'" data-testid="pa-action-'+am.rbac+'-'+a+'" '+(held.has(a) ? 'checked' : '')+'><span>'+((am.labels || {})[a] || a)+'</span></label>';
  });
  h += '</div>';
  return h;
}
function _paModuleToggled(portalKey) {
  const cb = document.querySelector('.pa-cb[data-key="'+portalKey+'"]');
  const blk = document.getElementById('pa-actions-'+portalKey);
  if (!blk) return;
  blk.style.display = cb && cb.checked ? 'block' : 'none';
  if (!(cb && cb.checked)) blk.querySelectorAll('.pa-act').forEach(a => { a.checked = false; });
}
function _paBranchHintText(all, branches) {
  return all ? 'Will see: ALL branches (no restriction).' : ('Will see: ' + (branches.length ? branches.join(', ') : '— pick at least one store or tick All branches'));
}
function _paBranchAllToggled(cb) {
  if (cb.checked) document.querySelectorAll('.pa-br').forEach(b => { b.checked = false; });
  _paBranchHint();
}
function _paBranchToggled() {
  const any = Array.from(document.querySelectorAll('.pa-br')).some(b => b.checked);
  const all = document.getElementById('pa-br-all');
  if (all) all.checked = !any;
  _paBranchHint();
}
function _paBranchHint() {
  const all = document.getElementById('pa-br-all');
  const picked = Array.from(document.querySelectorAll('.pa-br')).filter(b => b.checked).map(b => b.dataset.branch);
  const el = document.getElementById('pa-branch-hint');
  if (el) el.textContent = _paBranchHintText(!!(all && all.checked), picked);
}

function applyPortalBundle(bundleName) {
  // Re-fetch the bundle and tick exactly its keys.
  fetch(API+'/portal-access/bundles?requester_id='+encodeURIComponent(currentUser.employee_id)).then(r => r.json()).then(data => {
    const keys = new Set((data.bundles || {})[bundleName] || []);
    document.querySelectorAll('.pa-cb').forEach(cb => {
      cb.checked = keys.has(cb.dataset.key);
    });
  });
}

function clearPortalAccess() {
  document.querySelectorAll('.pa-cb').forEach(cb => { cb.checked = false; });
}

async function savePortalAccess(eid) {
  const keys = [];
  document.querySelectorAll('.pa-cb').forEach(cb => {
    if (cb.checked) keys.push(cb.dataset.key);
  });
  const branches = [];
  document.querySelectorAll('.pa-br').forEach(cb => {
    if (cb.checked) branches.push(cb.dataset.branch);
  });
  const allBr = document.getElementById('pa-br-all');
  if (allBr && !allBr.checked && branches.length === 0) { alert('Branch scope: tick "All branches" or pick at least one store.'); return; }
  // pt.412 — action ticks per RBAC module (only for modules that are ticked; unticked module → actions cleared to view-only)
  const actions = {};
  document.querySelectorAll('.pa-act').forEach(a => {
    const m = a.dataset.rbac; if (!actions[m]) actions[m] = [];
    if (a.checked) actions[m].push(a.dataset.action);
  });
  Object.keys(actions).forEach(m => {
    const am = (window._paActionModules || {})[m];
    const moduleTicked = am && keys.includes(am.portal_key);
    // pt.526 — sensitive pages (salaries, attendance sheet): unticked = no right at all; never held + unticked = leave untouched
    const held = (((window._paHeldActions || {})[m]) || []).includes('view');
    if (am && am.sensitive && !moduleTicked && !held) { delete actions[m]; return; }
    actions[m] = moduleTicked ? ['view'].concat(actions[m]) : (am && am.sensitive ? [] : ['view']);
  });
  try {
    const res = await fetch(API+'/users/'+eid+'/portal-access', {
      method: 'PUT',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({modules: keys, branches: branches, actions: actions, performed_by: currentUser.employee_id}),
    });
    if (res.ok) {
      const d = await res.json();
      const brTxt = (d.portal_branches && d.portal_branches.length) ? (' · branches: ' + d.portal_branches.join(', ')) : ' · branches: ALL';
      const ea = (d.employees_actions || []).filter(a => a !== 'view');
      const actTxt = keys.includes('users') ? (' · Employee Management: ' + (ea.length ? ea.map(a => a === 'update' ? 'Edit' : a === 'add' ? 'Add' : a).join(' + ') : 'view only')) : '';
      alert('Portal access saved: '+(d.portal_access.length||0)+' modules' + brTxt + actTxt);
      closePortalAccessModal();
      navigate(currentPage);
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail||'Failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function unlockAccount(eid) {
  if(!confirm('Unlock account for employee '+eid+'? This will reset their failed login counter and allow them to login again.')) return;
  try {
    const res = await fetch(API+'/unlock-account/'+eid, {method:'POST'});
    if(res.ok) {
      alert('Account '+eid+' has been unlocked!');
      navigate('dashboard');
    } else {
      const d = await res.json();
      alert('Error: '+(d.detail||'Failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function resetPasswordPrompt(eid) {
  // pt.457 — no typed password: the default is the employee's Date of Birth (DDMMYYYY) and must be replaced at the next sign-in.
  const row = (window._portalUsers || []).find(u => String(u.employee_id) === String(eid)) || {};
  const nm = row.name ? ' ('+row.name+')' : '';
  const dob = row.date_of_birth ? String(row.date_of_birth).slice(0, 10) : '';
  const hint = dob ? 'their Date of Birth '+dob+' as DDMMYYYY' : 'the fallback "1" — no Date of Birth on record';
  if (!confirm('Reset the password for employee '+eid+nm+' to the default?\n\nDefault = '+hint+'.\nThe account is unlocked and they must set a new password as soon as they sign in.')) return;
  try {
    const res = await fetch(API+'/admin-reset-to-default', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee_id:eid,requested_by:currentUser.employee_id})});
    const d = await res.json().catch(()=>({}));
    if(res.ok) {
      const lines = ['Password for '+eid+(d.name?' ('+d.name+')':'')+' reset to default: '+d.default_password];
      lines.push(d.has_dob ? '(Date of Birth '+String(d.date_of_birth||'').slice(0,10)+' as DDMMYYYY)' : '(no Date of Birth on record → "1". Add their DOB via Edit so the default becomes their birthday.)');
      lines.push('');
      lines.push('They will be asked to set a new password the moment they sign in — the default stops working after that.');
      var w = d.whatsapp || {};
      lines.push(w.sent ? 'WhatsApp sent to ' + (w.to || 'their mobile') + ' telling them to sign in with their date of birth and set a new password.'
                        : 'WhatsApp NOT sent (' + (w.reason || 'no mobile on file') + ') — please tell them yourself.');
      alert(lines.join('\n'));
    } else {
      alert('Error: '+(typeof d.detail==='string'?d.detail:(d.detail&&d.detail.message)||'Failed'));
    }
  } catch(e) { alert('Error: '+e.message); }
}



function closeEmployeeModal() { document.getElementById('employee-modal-area').innerHTML = ''; window._docUploads = {}; }

// State/Province dependent dropdown - update when country changes
function updateStateDropdown() {
  const countryEl = document.getElementById('edit-home_country');
  const stateEl = document.getElementById('edit-home_state');
  if(!countryEl || !stateEl) return;
  const selectedCountry = countryEl.value;
  const mastersData = window._portalMasters || {};
  const stateProvinces = (mastersData.state_province||[]).map(i=>i.value);
  const states = [];
  stateProvinces.forEach(sp => {
    const parts = sp.split('|');
    if(parts.length === 2 && parts[1] === selectedCountry) states.push(parts[0]);
  });
  stateEl.innerHTML = '<option value="">--</option>' + states.map(s => '<option value="'+s+'">'+s+'</option>').join('');
  // Try to re-select previously saved state if it matches
  const savedState = stateEl.getAttribute('data-saved');
  if(savedState) { stateEl.value = savedState; }
}

// Phone validation based on country code digit rules
const PHONE_DIGITS = {'+971':9,'+91':10,'+92':10,'+880':10,'+977':10,'+94':9,'+63':10,'+20':10,'+962':9,'+961':8,'+964':10,'+98':10,'+963':9,'+967':9,'+968':8,'+966':9,'+974':8,'+973':8,'+965':8,'+251':9,'+254':9,'+234':10,'+27':9,'+256':9,'+233':9};
function validateEmergencyPhone() {
  const codeEl = document.getElementById('edit-emergency_country_code');
  const numEl = document.getElementById('edit-emergency_contact_number');
  const hintEl = document.getElementById('emergency-phone-hint');
  if(!codeEl || !numEl || !hintEl) return;
  const code = codeEl.value;
  const expectedDigits = PHONE_DIGITS[code] || 10;
  const num = numEl.value.replace(/[^0-9]/g,'');
  numEl.value = num;
  if(num.length > 0 && num.length !== expectedDigits) {
    hintEl.style.color = '#C04365';
    hintEl.textContent = code + ' requires exactly ' + expectedDigits + ' digits. Currently: ' + num.length;
  } else if(num.length === expectedDigits) {
    hintEl.style.color = '#4CAF50';
    hintEl.textContent = 'Valid: ' + code + ' ' + num;
  } else {
    hintEl.textContent = code + ' requires ' + expectedDigits + ' digits';
    hintEl.style.color = '#888';
  }
}
function validateCreateEmergencyPhone() {
  const codeEl = document.getElementById('emp-emergency_country_code');
  const numEl = document.getElementById('emp-emergency_contact_phone');
  const hintEl = document.getElementById('create-emergency-phone-hint');
  if(!codeEl || !numEl || !hintEl) return;
  const code = codeEl.value;
  const expectedDigits = PHONE_DIGITS[code] || 10;
  const num = numEl.value.replace(/[^0-9]/g,'');
  numEl.value = num;
  if(num.length > 0 && num.length !== expectedDigits) {
    hintEl.style.color = '#C04365';
    hintEl.textContent = code + ' requires exactly ' + expectedDigits + ' digits. Currently: ' + num.length;
  } else if(num.length === expectedDigits) {
    hintEl.style.color = '#4CAF50';
    hintEl.textContent = 'Valid: ' + code + ' ' + num;
  } else {
    hintEl.textContent = code + ' requires ' + expectedDigits + ' digits';
    hintEl.style.color = '#888';
  }
}
function updateCreateStateDropdown() {
  const countryEl = document.getElementById('emp-home_country');
  const stateEl = document.getElementById('emp-home_state');
  if(!countryEl || !stateEl) return;
  const selectedCountry = countryEl.value;
  const mastersData = window._portalMasters || {};
  const stateProvinces = (mastersData.state_province||[]).map(i=>i.value);
  const states = [];
  stateProvinces.forEach(sp => {
    const parts = sp.split('|');
    if(parts.length === 2 && parts[1] === selectedCountry) states.push(parts[0]);
  });
  stateEl.innerHTML = '<option value="">--</option>' + states.map(s => '<option value="'+s+'">'+s+'</option>').join('');
}

function validateEditAltPhone() {
  const codeEl = document.getElementById('edit-alt_phone_cc');
  const numEl = document.getElementById('edit-alternate_phone');
  const hintEl = document.getElementById('edit-alt-phone-hint');
  if(!codeEl || !numEl || !hintEl) return;
  const code = codeEl.value;
  const expectedDigits = PHONE_DIGITS[code] || 10;
  const num = numEl.value.replace(/[^0-9]/g,'');
  numEl.value = num;
  if(num.length > 0 && num.length !== expectedDigits) {
    hintEl.style.color = '#C04365';
    hintEl.textContent = code + ' requires exactly ' + expectedDigits + ' digits. Currently: ' + num.length;
  } else if(num.length === expectedDigits) {
    hintEl.style.color = '#4CAF50';
    hintEl.textContent = 'Valid: ' + code + ' ' + num;
  } else {
    hintEl.textContent = code + ' requires ' + expectedDigits + ' digits';
    hintEl.style.color = '#888';
  }
}
function validateCreateAltPhone() {
  const codeEl = document.getElementById('emp-alt_phone_cc');
  const numEl = document.getElementById('emp-alternate_phone');
  const hintEl = document.getElementById('create-alt-phone-hint');
  if(!codeEl || !numEl || !hintEl) return;
  const code = codeEl.value;
  const expectedDigits = PHONE_DIGITS[code] || 10;
  const num = numEl.value.replace(/[^0-9]/g,'');
  numEl.value = num;
  if(num.length > 0 && num.length !== expectedDigits) {
    hintEl.style.color = '#C04365';
    hintEl.textContent = code + ' requires exactly ' + expectedDigits + ' digits. Currently: ' + num.length;
  } else if(num.length === expectedDigits) {
    hintEl.style.color = '#4CAF50';
    hintEl.textContent = 'Valid: ' + code + ' ' + num;
  } else {
    hintEl.textContent = code + ' requires ' + expectedDigits + ' digits';
    hintEl.style.color = '#888';
  }
}

function previewProfilePic(input) {
  if (input.files && input.files[0]) {
    const reader = new FileReader();
    reader.onload = function(e) {
      document.getElementById('edit-pic-preview').innerHTML = '<img src="'+e.target.result+'" style="width:100%;height:100%;object-fit:cover">';
    };
    reader.readAsDataURL(input.files[0]);
  }
}

// pt.245 — export FRESH & COMPLETE employee data (Excel + PDF) from the server,
// so edits and code-changes always reflect and all HR columns are included.
// pt.261 — export toolbar: Branch / Department / Status filters + Salary Sheet.
function _empExportBar(users) {
  var sel = 'padding:6px 8px;border:1px solid #F0D4DB;border-radius:6px;font-size:12px;background:#fff;color:#333;max-width:190px';
  var branches = (window._portalBranches || []).filter(function (b) { return b && b.branch_id; });
  var deptSet = {};
  (users || []).forEach(function (u) { var d = (u.department || '').trim().toUpperCase(); if (d) deptSet[d] = 1; });
  (window._portalDepts || []).forEach(function (d) { var n = ((d && d.name) || '').trim().toUpperCase(); if (n) deptSet[n] = 1; });
  var depts = Object.keys(deptSet).sort();
  var statuses = (typeof EMP_STATUS_OPTIONS !== 'undefined' ? EMP_STATUS_OPTIONS : ['VISIT VISA', 'PROBATION', 'CONFIRMED', 'NOTICE PERIOD']);
  window._empBranchUsers = users || [];
  setTimeout(_empBranchWarn, 0);   // pt.594 — staff saved with a branch that is not in the Branch list (e.g. 'QUOZ' vs 'AL QUOZ')
  var h = '<div id="emp-branch-warn" data-testid="emp-branch-warn"></div>';
  h += '<div id="emp-export-bar" data-testid="emp-export-bar" style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:10px 12px;margin-bottom:14px;background:#FDF7F9;border:1px solid #F0D4DB;border-radius:10px">';
  h += '<span style="font-size:11px;font-weight:700;letter-spacing:0.6px;color:#7A1E38;text-transform:uppercase" title="These filters narrow the list below AND the exports">Filter &amp; export</span>';
  h += '<select id="emp-export-branch" data-testid="export-filter-branch" onchange="filterUsers()" style="' + sel + '"><option value="">All branches</option>' + branches.map(function (b) { return '<option value="' + b.branch_id + '">' + (b.name || b.branch_id) + '</option>'; }).join('') + '</select>';
  h += '<select id="emp-export-dept" data-testid="export-filter-department" onchange="filterUsers()" style="' + sel + '"><option value="">All departments</option>' + depts.map(function (d) { return '<option value="' + d + '">' + d + '</option>'; }).join('') + '</select>';
  h += '<select id="emp-export-status" data-testid="export-filter-status" onchange="filterUsers()" style="' + sel + '"><option value="">Any employment status</option>' + statuses.map(function (s) { return '<option value="' + s + '">' + s.charAt(0) + s.slice(1).toLowerCase() + '</option>'; }).join('') + '</select>';
  h += '<label style="font-size:12px;color:#555;display:inline-flex;align-items:center;gap:4px;cursor:pointer" title="Resigned / disabled staff are left out by default. Tick to add them on a separate Resigned sheet (Excel) / after the active list (PDF)."><input type="checkbox" id="emp-export-inactive" data-testid="export-include-inactive"> Include resigned/disabled</label>';
  h += '<span id="emp-list-count" data-testid="emp-list-count" style="display:none;font-size:12px;color:#7A1E38;font-weight:700"></span>';
  h += '<span style="flex:1"></span>';
  h += '<button class="btn" onclick="_empOpenReassign()" data-testid="emp-reassign-manager-btn" id="emp-reassign-manager-btn" title="Move a whole team (or the filtered list) under a new reporting manager in one action" style="font-size:12px;background:#fff;color:#7A1E38;border:1px solid #F0D4DB;display:none"><i class="fas fa-people-arrows" style="margin-right:5px"></i>Reassign manager</button>';
  h += '<button class="btn" onclick="_empOpenBulkGrant()" data-testid="emp-bulk-grant-btn" id="emp-bulk-grant-btn" title="Give a portal module (e.g. Procurement) to every store manager in one click" style="font-size:12px;background:#fff;color:#0F6E9E;border:1px solid #BAE6FD;display:none"><i class="fas fa-key" style="margin-right:5px"></i>Grant portal module</button>';
  if(_empCanViewFull()) {
  h += '<button class="btn btn-success" onclick="exportEmployees(\'xlsx\')" data-testid="export-employees-excel-btn" style="font-size:12px">Export Excel</button>';
  h += '<button class="btn" onclick="exportEmployees(\'pdf\')" data-testid="export-employees-pdf-btn" style="font-size:12px;background:#7A1E38;color:#fff">Export PDF</button>';
  h += '<span id="emp-salary-btns" data-testid="export-salary-group" style="display:none;gap:6px;align-items:center;border-left:1px solid #F0D4DB;padding-left:8px;margin-left:2px" title="Payroll-only export: salary, allowances, bank & IBAN (Finance HOD / HR / leadership)">';
  h += '<button class="btn" onclick="exportEmployees(\'xlsx\', \'salary\')" data-testid="export-salary-excel-btn" style="font-size:12px;background:#0F766E;color:#fff"><i class="fas fa-file-invoice-dollar" style="margin-right:5px"></i>Salary Sheet (Excel)</button>';
  h += '<button class="btn" onclick="exportEmployees(\'pdf\', \'salary\')" data-testid="export-salary-pdf-btn" style="font-size:12px;background:#fff;color:#0F766E;border:1px solid #99F6E4">Salary PDF</button>';
  h += '<button class="btn" onclick="_salUpOpen()" data-testid="salary-upload-btn" style="font-size:12px;background:#fff;color:#0F766E;border:1px solid #0F766E"><i class="fas fa-file-upload" style="margin-right:5px"></i>Upload salaries</button>';
  h += '</span>';
  }
  h += '</div>';
  setTimeout(_empLoadExportPerms, 0);
  return h;
}
// pt.594 — employee upload stopped: the branch names in the file that are not in the Branch list (nothing was saved)
function _empBranchProblemsHtml(data) {
  var esc = function (v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (ch) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]; }); };
  var h = '<div data-testid="import-branch-problems" style="background:#FEF2F2;border:1px solid #EF4444;border-radius:8px;padding:14px;color:#7F1D1D">';
  h += '<div style="font-weight:800;color:#B91C1C;font-size:15px">Upload stopped — nothing was saved</div>';
  h += '<div style="font-size:12.5px;margin:4px 0 8px">These branch names are not in the Branch list. Correct them in the file and upload again, or add the spelling to the branch in Branch Management.</div>';
  (data.branch_problems || []).forEach(function (p) {
    h += '<div data-testid="import-branch-problem-' + esc(String(p.branch).replace(/[^A-Za-z0-9]/g, '')) + '" style="border-top:1px solid #FECACA;padding:6px 0;font-size:12.5px"><b>"' + esc(p.branch) + '"</b> · ' + p.rows + ' row' + (p.rows === 1 ? '' : 's') + ': '
      + (p.employees || []).map(function (e) { return 'row ' + e.row + ' ' + esc(e.employee_id) + ' ' + esc(e.name || ''); }).join(', ') + (p.rows > (p.employees || []).length ? ' …' : '') + '</div>';
  });
  h += '<div style="font-size:12px;margin-top:6px">Branch list: <b>' + esc((data.branches || []).join(', ')) + '</b></div>';
  return h + _empBranchFoldedHtml(data.branch_folded) + '</div>';
}
function _empBranchFoldedHtml(rows) {
  if (!(rows || []).length) return '';
  return '<div data-testid="import-branch-folded" style="margin-top:8px;font-size:12px;color:#065F46">Saved under the Branch-list name: ' + rows.map(function (r) { return '"' + r.from + '" → ' + r.to + ' (' + r.rows + ')'; }).join(', ') + '</div>';
}

// pt.594 — a staff branch that is not in Branch Management splits one store in two (tickets, approvals, rosters miss them): warn + one-tap fix
async function _empBranchWarn() {
  var box = document.getElementById('emp-branch-warn'); if (!box) return;
  var d; try { var r = await fetch(API + '/branches/unmatched-spellings', {cache: 'no-store'}); if (!r.ok) return; d = await r.json(); } catch (e) { return; }
  var rows = d.spellings || [];
  if (!rows.length) { box.innerHTML = ''; return; }
  var esc = function (v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (ch) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]; }); };
  var key = function (v) { return String(v || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); };
  var h = '<div style="border:1px solid #FCA5A5;background:#FEF2F2;border-radius:10px;padding:12px 14px;margin-bottom:12px">';
  h += '<div style="font-weight:800;color:#991B1B;font-size:14px"><i class="fas fa-exclamation-triangle" style="margin-right:6px"></i>Branch name mismatch</div>';
  h += '<div style="font-size:12.5px;color:#7F1D1D;margin:3px 0 8px">These staff have a branch that is not in the Branch list, so tickets, approvals, rosters and reports treat them as a different store. Move them to the right branch:</div>';
  rows.forEach(function (s) {
    var k = key(s.spelling);
    var who = (window._empBranchUsers || []).filter(function (u) { return !u.is_test_account && !/\(TEST\)/.test(u.name || '') && u.is_active !== false && String(u.branch_id || '').trim().toUpperCase() === String(s.spelling).toUpperCase(); })
      .map(function (u) { return esc(u.employee_id) + ' ' + esc(String(u.name || '').split(' ')[0]); });
    var opts = (d.active_branches || []).map(function (b) { return '<option value="' + esc(b) + '"' + (s.resolves_to === b ? ' selected' : '') + '>' + esc(b) + '</option>'; }).join('');
    h += '<div data-testid="emp-branch-warn-' + k + '" style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:6px 0;border-top:1px solid #FECACA;font-size:12.5px">';
    h += '<b>"' + esc(s.spelling) + '"</b><span style="color:#7F1D1D">' + s.staff + ' staff' + (who.length ? ' · ' + who.join(', ') : '') + '</span><span style="flex:1"></span>';
    if (_empCanViewFull()) h += 'Move to <select id="emp-bw-to-' + k + '" data-testid="emp-branch-warn-to-' + k + '" style="padding:4px 6px;border:1px solid #FCA5A5;border-radius:6px;font-size:12px">' + (s.resolves_to ? '' : '<option value="">Pick the branch…</option>') + opts + '</select>';
    h += _empCanViewFull() ? '<button class="btn" data-testid="emp-branch-warn-fix-' + k + '" data-spelling="' + esc(s.spelling) + '" onclick="_empBranchFix(this.dataset.spelling)" style="background:#B91C1C;color:#fff;border:none;border-radius:6px;padding:5px 12px;font-size:12px;font-weight:700">Fix now</button></div>'
      : '<span style="color:#7F1D1D;font-size:12px">Ask an admin to fix it</span></div>';
  });
  box.innerHTML = h + '<div id="emp-branch-warn-msg" data-testid="emp-branch-warn-msg" style="font-size:12.5px;font-weight:700"></div></div>';
}
async function _empBranchFix(spelling) {
  var k = String(spelling || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  var sel = document.getElementById('emp-bw-to-' + k), target = sel && sel.value, msg = document.getElementById('emp-branch-warn-msg');
  if (!target) { if (msg) { msg.style.color = '#B91C1C'; msg.textContent = 'Pick the branch first'; } return; }
  var call = function (commit) { return fetch(API + '/branches/' + encodeURIComponent(target) + '/absorb-spelling', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({spelling: spelling, commit: commit})}).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || 'HTTP ' + r.status); return j; }); }); };
  try {
    var prev = await call(false);
    var what = Object.keys(prev.changes || {}).map(function (x) { return x + ': ' + prev.changes[x]; }).join('\n') || 'no records';
    if (!confirm('Move "' + spelling + '" to ' + prev.branch + '?\n\nRecords that will be corrected:\n' + what + '\n\n"' + spelling + '" is then remembered as another spelling of ' + prev.branch + ', so uploads fold into it too.')) return;
    var res = await call(true);
    if (msg) { msg.style.color = '#047857'; msg.textContent = 'Done — ' + res.rows + ' record(s) now read ' + res.branch + '.'; }
    setTimeout(function () { if (typeof renderPage === 'function') renderPage('users'); else _empBranchWarn(); }, 900);
  } catch (e) { if (msg) { msg.style.color = '#B91C1C'; msg.textContent = e.message; } }
}

async function _empLoadExportPerms() {
  try {
    var r = await fetch(API + '/employees/export/permissions');
    var d = await r.json();
    var g = document.getElementById('emp-salary-btns');
    if (g && r.ok && d.can_salary) g.style.display = 'inline-flex';
    var rb = document.getElementById('emp-reassign-manager-btn');
    if (rb && r.ok && (d.can_reassign || currentUser.is_admin)) rb.style.display = 'inline-block';
    var gb = document.getElementById('emp-bulk-grant-btn');
    if (gb && r.ok && (d.can_reassign || currentUser.is_admin)) gb.style.display = 'inline-block';
    if (r.ok && d.can_export === false) ['export-employees-excel-btn', 'export-employees-pdf-btn'].forEach(function (t) {
      var b = document.querySelector('[data-testid="' + t + '"]'); if (b) b.style.display = 'none';
    });
  } catch (e) {}
  _empLoadMissingVisa();
}

// pt.264/265 — HR data-quality strip: missing visa dates · typo e-mails · probation end dates.
var _empMissingVisaRows = [];
var _empTypoRows = [];
var _empProbationRows = [];
var _empOverdueRows = [];
var _empMissingDobRows = [];
function _empDqChip(testid, color, bg, border, countId, count, text, btnId, btnLabel, onclick) {
  return '<div data-testid="' + testid + '" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:' + bg + ';border:1px solid ' + border + ';border-radius:10px;padding:8px 12px;flex:1;min-width:280px">'
    + '<div style="flex:1;font-size:12.5px;color:' + color + '"><b data-testid="' + countId + '">' + count + '</b> ' + text + '</div>'
    + '<button class="btn" onclick="' + onclick + '" data-testid="' + btnId + '" style="font-size:12px;background:' + color + ';color:#fff;white-space:nowrap">' + btnLabel + '</button></div>';
}
async function _empLoadMissingVisa() {
  var slot = document.getElementById('emp-visa-missing-slot');
  if (!slot) return;
  try {
    var r = await fetch(API + '/employees/data-quality');
    if (!r.ok) { slot.innerHTML = ''; return; }
    var d = await r.json();
    _empMissingVisaRows = (d.missing_visa || {}).rows || [];
    _empTypoRows = (d.typo_emails || {}).rows || [];
    _empProbationRows = (d.probation_missing || {}).rows || [];
    _empOverdueRows = (d.probation_overdue || {}).rows || [];
    _empMissingDobRows = (d.missing_dob || {}).rows || [];
    var chips = [];
    if (_empMissingDobRows.length) chips.push(_empDqChip('emp-dob-missing-banner', '#7E22CE', '#FAF5FF', '#D8B4FE', 'emp-dob-missing-count', _empMissingDobRows.length,
      'active staff have <b>no Date of Birth</b> on record — a password reset gives them "1" instead of their birthday.', 'emp-dob-fill-btn', 'Fill dates of birth', '_empOpenDobFill()'));
    if (_empOverdueRows.length) chips.push(_empDqChip('emp-probation-overdue-banner', '#7C2D12', '#FFF7ED', '#FDBA74', 'emp-probation-overdue-count', _empOverdueRows.length,
      'staff have <b>passed their probation end date</b> but are still on probation — confirm or extend them.', 'emp-probation-overdue-btn', 'Confirm / extend', '_empOpenOverdueProbation()'));
    if (_empMissingVisaRows.length) chips.push(_empDqChip('emp-visa-missing-banner', '#B45309', '#FFFBEB', '#FCD34D', 'emp-visa-missing-count', _empMissingVisaRows.length,
      'visit-visa staff have <b>no visa expiry</b> recorded — the 14 / 7-day alerts cannot run for them.', 'emp-visa-fill-btn', 'Fill visa dates', '_empOpenVisaFill()'));
    if (_empTypoRows.length) chips.push(_empDqChip('emp-typo-banner', '#B91C1C', '#FEF2F2', '#FECACA', 'emp-typo-count', _empTypoRows.length,
      'saved e-mail' + (_empTypoRows.length === 1 ? '' : 's') + ' look like a <b>typo</b> (e.g. @gamil.com) — alerts to them bounce.', 'emp-typo-fix-btn', 'Fix e-mails', '_empOpenTypoFix()'));
    if (_empProbationRows.length) chips.push(_empDqChip('emp-probation-banner', '#0F766E', '#F0FDFA', '#99F6E4', 'emp-probation-count', _empProbationRows.length,
      'probation staff have <b>no probation end date</b>' + ((d.probation_missing || {}).fillable ? ' — ' + d.probation_missing.fillable + ' can be set to joining + 6 months.' : '.'), 'emp-probation-backfill-btn', 'Set end dates', '_empBackfillProbation()'));
    slot.innerHTML = chips.length ? '<div data-testid="emp-dq-strip" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">' + chips.join('') + '</div>' : '';
  } catch (e) { slot.innerHTML = ''; }
}
function _empOpenTypoFix() {
  var old = document.getElementById('emp-typo-fix-modal'); if (old) old.remove();
  var rows = _empTypoRows || [];
  var ov = document.createElement('div');
  ov.id = 'emp-typo-fix-modal'; ov.setAttribute('data-testid', 'emp-typo-fix-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  var body = rows.length ? rows.map(function (u) {
    var id = 'emp-typo-' + u.employee_id + '-' + u.field;
    return '<tr data-testid="emp-typo-row-' + u.employee_id + '-' + u.field + '" style="border-top:1px solid #F1F5F9">'
      + '<td style="padding:8px 10px;white-space:nowrap"><b>' + u.employee_id + '</b></td>'
      + '<td style="padding:8px 10px">' + (u.name || '') + '<div style="font-size:11px;color:#6B7280">' + (u.branch_id || '') + '</div></td>'
      + '<td style="padding:8px 10px;font-size:12px">' + (u.field_label || u.field) + '</td>'
      + '<td style="padding:8px 10px;font-family:monospace;font-size:12px;color:#B91C1C">' + u.email + '</td>'
      + '<td style="padding:8px 10px;min-width:240px"><input type="email" id="' + id + '" data-testid="' + id + '" value="' + (u.suggested || '') + '" style="width:100%;padding:7px 9px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;font-family:monospace;box-sizing:border-box"></td>'
      + '<td style="padding:8px 10px;font-size:11px" id="' + id + '_status" data-testid="' + id + '-status"></td></tr>';
  }).join('') : '<tr><td colspan="6" style="padding:18px;text-align:center;color:#16A34A;font-weight:700">✓ No e-mail address looks like a typo.</td></tr>';
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(1040px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid #F0D4DB;flex-wrap:wrap">'
    + '<div><div style="font-weight:800;color:#B91C1C">Fix typo e-mails</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">The corrected address is pre-filled (e.g. @gamil.com → @gmail.com). Adjust if needed, clear a box to skip that person, then Save.</div></div>'
    + '<div style="display:flex;gap:8px"><button class="btn btn-primary" onclick="_empSaveTypoFix()" data-testid="emp-typo-save-all" style="font-size:12px">Save corrections</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-typo-fix-modal\').remove()" data-testid="emp-typo-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div>'
    + '<div style="overflow:auto;flex:1"><table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#FDF7F9;color:#7A1E38;font-size:11px;text-transform:uppercase;letter-spacing:0.4px">'
    + '<th style="padding:8px 10px;text-align:left">ID</th><th style="padding:8px 10px;text-align:left">Employee</th><th style="padding:8px 10px;text-align:left">Field</th><th style="padding:8px 10px;text-align:left">Saved (typo)</th><th style="padding:8px 10px;text-align:left">Corrected</th><th style="padding:8px 10px"></th></tr></thead>'
    + '<tbody data-testid="emp-typo-table">' + body + '</tbody></table></div>'
    + '<div id="emp-typo-fix-msg" data-testid="emp-typo-fix-msg" style="padding:10px 18px;border-top:1px solid #F0D4DB;font-size:12px;color:#475569;min-height:18px"></div></div>';
  document.body.appendChild(ov);
}
async function _empSaveTypoFix() {
  var items = [];
  (_empTypoRows || []).forEach(function (u) {
    var el = document.getElementById('emp-typo-' + u.employee_id + '-' + u.field);
    var v = el && el.value ? el.value.trim() : '';
    if (v) items.push({ employee_id: u.employee_id, field: u.field, email: v });
  });
  var msg = document.getElementById('emp-typo-fix-msg');
  if (!items.length) { if (msg) msg.innerHTML = '<span style="color:#B45309">Enter at least one corrected address first.</span>'; return; }
  if (!confirm('Save ' + items.length + ' corrected e-mail address' + (items.length === 1 ? '' : 'es') + '?')) return;
  if (msg) msg.textContent = 'Saving…';
  try {
    var r = await fetch(API + '/employees/fix-typo-emails', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: items }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    (d.rows || []).forEach(function (row) {
      var st = document.getElementById('emp-typo-' + row.employee_id + '-' + row.field + '_status');
      if (st) st.innerHTML = '<span style="color:#16A34A;font-weight:700">✓ saved</span>';
      var inp = document.getElementById('emp-typo-' + row.employee_id + '-' + row.field); if (inp) inp.disabled = true;
    });
    (d.errors || []).forEach(function (e) {
      var st = document.getElementById('emp-typo-' + e.employee_id + '-' + e.field + '_status');
      if (st) st.innerHTML = '<span style="color:#DC2626">' + e.error + '</span>';
    });
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700">' + d.updated + ' saved</span>' + (d.errors && d.errors.length ? ' · <span style="color:#DC2626">' + d.errors.length + ' with errors</span>' : '') + ' · <b>' + d.remaining + '</b> still look like typos.';
    _empLoadMissingVisa();
    if (d.updated && typeof renderPage === 'function') setTimeout(function () { renderPage('users'); }, 1500);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>'; }
}
async function _empBackfillProbation() {
  try {
    var pr = await fetch(API + '/employees/backfill-probation', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dry_run: true }) });
    var pv = await pr.json();
    if (!pr.ok) throw new Error(pv.detail || 'HTTP ' + pr.status);
    if (!pv.would_update) { alert('Nothing to fill: ' + ((pv.skipped || []).length ? (pv.skipped.length + ' probation staff have no Date of Joining on file — add it first.') : 'every probation employee already has an end date.')); return; }
    var sample = (pv.rows || []).slice(0, 6).map(function (r) { return '  ' + r.employee_id + ' ' + r.name + ' → ' + fmtDate(r.proposed_end); }).join('\n');
    var text = 'Set probation end date = Date of Joining + 6 months for ' + pv.would_update + ' employee' + (pv.would_update === 1 ? '' : 's') + '?\n\n' + sample + (pv.rows.length > 6 ? '\n  …' : '')
      + ((pv.skipped || []).length ? '\n\n' + pv.skipped.length + ' skipped (no Date of Joining).' : '') + '\n\nEach change is written to the audit log.';
    if (!confirm(text)) return;
    var r = await fetch(API + '/employees/backfill-probation', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dry_run: false }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    alert('Done — ' + d.updated + ' probation end date' + (d.updated === 1 ? '' : 's') + ' set.' + ((d.skipped || []).length ? ' ' + d.skipped.length + ' skipped.' : '') + (d.remaining ? ' ' + d.remaining + ' still without an end date.' : ''));
    if (typeof renderPage === 'function') renderPage('users');
  } catch (e) { alert('Backfill failed: ' + e.message); }
}
function _empOpenVisaFill() {
  var old = document.getElementById('emp-visa-fill-modal'); if (old) old.remove();
  var rows = _empMissingVisaRows || [];
  var ov = document.createElement('div');
  ov.id = 'emp-visa-fill-modal'; ov.setAttribute('data-testid', 'emp-visa-fill-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  var body = rows.length ? rows.map(function (u) {
    var id = 'emp-visa-' + u.employee_id;
    return '<tr data-testid="emp-visa-row-' + u.employee_id + '" style="border-top:1px solid #F1F5F9">'
      + '<td style="padding:8px 10px;white-space:nowrap"><b>' + u.employee_id + '</b></td>'
      + '<td style="padding:8px 10px">' + (u.name || '') + '<div style="font-size:11px;color:#6B7280">' + [u.designation, u.department].filter(Boolean).join(' · ') + '</div></td>'
      + '<td style="padding:8px 10px">' + (u.branch_id || '—') + '</td>'
      + '<td style="padding:8px 10px;font-size:12px">' + (u.employment_type || '—') + '<div style="font-size:11px;color:#6B7280">' + (u.employment_category || '') + '</div></td>'
      + '<td style="padding:8px 10px;white-space:nowrap">' + (u.date_of_joining ? fmtDate(u.date_of_joining) : '—') + '</td>'
      + '<td style="padding:8px 10px;min-width:170px">' + _dateField(id, '', true) + '</td>'
      + '<td style="padding:8px 10px;font-size:11px" id="' + id + '_status" data-testid="emp-visa-status-' + u.employee_id + '"></td></tr>';
  }).join('') : '<tr><td colspan="7" style="padding:18px;text-align:center;color:#16A34A;font-weight:700">✓ Every visit-visa employee has a visa expiry on file.</td></tr>';
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(1040px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid #F0D4DB;flex-wrap:wrap">'
    + '<div><div style="font-weight:800;color:#7A1E38">Fill visa dates — visit-visa staff without an expiry</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">Type DD/MM/YYYY (or use the picker) for as many as you know, then Save. Employment status is set to Visit Visa automatically. Leave unknown ones blank.</div></div>'
    + '<div style="display:flex;gap:8px"><button class="btn btn-primary" onclick="_empSaveVisaFill()" data-testid="emp-visa-save-all" style="font-size:12px">Save filled dates</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-visa-fill-modal\').remove()" data-testid="emp-visa-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div>'
    + '<div style="overflow:auto;flex:1"><table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#FDF7F9;color:#7A1E38;font-size:11px;text-transform:uppercase;letter-spacing:0.4px">'
    + '<th style="padding:8px 10px;text-align:left">ID</th><th style="padding:8px 10px;text-align:left">Employee</th><th style="padding:8px 10px;text-align:left">Branch</th><th style="padding:8px 10px;text-align:left">Type / status</th><th style="padding:8px 10px;text-align:left">Joined</th><th style="padding:8px 10px;text-align:left">Visa expiry</th><th style="padding:8px 10px"></th></tr></thead>'
    + '<tbody data-testid="emp-visa-fill-table">' + body + '</tbody></table></div>'
    + '<div id="emp-visa-fill-msg" data-testid="emp-visa-fill-msg" style="padding:10px 18px;border-top:1px solid #F0D4DB;font-size:12px;color:#475569;min-height:18px"></div></div>';
  document.body.appendChild(ov);
}
async function _empSaveVisaFill() {
  var items = [];
  (_empMissingVisaRows || []).forEach(function (u) {
    var el = document.getElementById('emp-visa-' + u.employee_id);
    var v = el && el.value ? el.value.trim() : '';
    if (v) items.push({ employee_id: u.employee_id, visa_expiry: v });
  });
  var msg = document.getElementById('emp-visa-fill-msg');
  if (!items.length) { if (msg) msg.innerHTML = '<span style="color:#B45309">Enter at least one visa expiry date first.</span>'; return; }
  if (!confirm('Save visa expiry for ' + items.length + ' employee(s)?')) return;
  if (msg) msg.textContent = 'Saving…';
  try {
    var r = await fetch(API + '/employees/bulk-visa-expiry', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: items }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    (d.rows || []).forEach(function (row) {
      var st = document.getElementById('emp-visa-' + row.employee_id + '_status');
      if (st) st.innerHTML = '<span style="color:#16A34A;font-weight:700">✓ saved · ' + fmtDate(row.visa_expiry) + '</span>';
      var inp = document.getElementById('emp-visa-' + row.employee_id); if (inp) inp.disabled = true;
    });
    (d.errors || []).forEach(function (e) {
      var st = document.getElementById('emp-visa-' + e.employee_id + '_status');
      if (st) st.innerHTML = '<span style="color:#DC2626">' + e.error + '</span>';
    });
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700">' + d.updated + ' saved</span>' + (d.errors && d.errors.length ? ' · <span style="color:#DC2626">' + d.errors.length + ' with errors</span>' : '') + ' · <b>' + d.remaining + '</b> still without a visa expiry.';
    _empLoadMissingVisa();
    if (d.updated && typeof renderPage === 'function') setTimeout(function () { renderPage('users'); }, 1500);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>'; }
}
// pt.458 — Date of Birth gap list (the DOB is the default / reset password)
function _empOpenDobFill() {
  var old = document.getElementById('emp-dob-fill-modal'); if (old) old.remove();
  var rows = _empMissingDobRows || [];
  var ov = document.createElement('div');
  ov.id = 'emp-dob-fill-modal'; ov.setAttribute('data-testid', 'emp-dob-fill-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  var body = rows.length ? rows.map(function (u) {
    var id = 'emp-dob-' + u.employee_id;
    return '<tr data-testid="emp-dob-row-' + u.employee_id + '" style="border-top:1px solid #F1F5F9">'
      + '<td style="padding:8px 10px;white-space:nowrap"><b>' + u.employee_id + '</b></td>'
      + '<td style="padding:8px 10px">' + (u.name || '') + '<div style="font-size:11px;color:#6B7280">' + [u.designation, u.department].filter(Boolean).join(' · ') + '</div></td>'
      + '<td style="padding:8px 10px">' + (u.branch_id || '—') + '</td>'
      + '<td style="padding:8px 10px;font-size:12px">' + (u.nationality || '—') + '</td>'
      + '<td style="padding:8px 10px;white-space:nowrap">' + (u.date_of_joining ? fmtDate(u.date_of_joining) : '—') + '</td>'
      + '<td style="padding:8px 10px;min-width:170px">' + _dateField(id, '', true) + '</td>'
      + '<td style="padding:8px 10px;font-size:11px" id="' + id + '_status" data-testid="emp-dob-status-' + u.employee_id + '"></td></tr>';
  }).join('') : '<tr><td colspan="7" style="padding:18px;text-align:center;color:#16A34A;font-weight:700">✓ Every active employee has a Date of Birth on file.</td></tr>';
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(1040px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid #F0D4DB;flex-wrap:wrap">'
    + '<div><div style="font-weight:800;color:#7E22CE">Fill dates of birth — ' + rows.length + ' active staff without one</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">Take it from the passport / Emirates ID. Type DD/MM/YYYY (or use the picker) for as many as you know, then Save. Nothing changes for them until an admin resets their password — then the birthday (DDMMYYYY) is the default instead of "1".</div></div>'
    + '<div style="display:flex;gap:8px"><button class="btn btn-primary" onclick="_empSaveDobFill()" data-testid="emp-dob-save-all" style="font-size:12px">Save filled dates</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-dob-fill-modal\').remove()" data-testid="emp-dob-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div>'
    + '<div style="overflow:auto;flex:1"><table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#FDF7F9;color:#7A1E38;font-size:11px;text-transform:uppercase;letter-spacing:0.4px">'
    + '<th style="padding:8px 10px;text-align:left">ID</th><th style="padding:8px 10px;text-align:left">Employee</th><th style="padding:8px 10px;text-align:left">Branch</th><th style="padding:8px 10px;text-align:left">Nationality</th><th style="padding:8px 10px;text-align:left">Joined</th><th style="padding:8px 10px;text-align:left">Date of birth</th><th style="padding:8px 10px"></th></tr></thead>'
    + '<tbody data-testid="emp-dob-fill-table">' + body + '</tbody></table></div>'
    + '<div id="emp-dob-fill-msg" data-testid="emp-dob-fill-msg" style="padding:10px 18px;border-top:1px solid #F0D4DB;font-size:12px;color:#475569;min-height:18px"></div></div>';
  document.body.appendChild(ov);
}
async function _empSaveDobFill() {
  var items = [];
  (_empMissingDobRows || []).forEach(function (u) {
    var el = document.getElementById('emp-dob-' + u.employee_id);
    var v = el && el.value ? el.value.trim() : '';
    if (v) items.push({ employee_id: u.employee_id, date_of_birth: v });
  });
  var msg = document.getElementById('emp-dob-fill-msg');
  if (!items.length) { if (msg) msg.innerHTML = '<span style="color:#B45309">Enter at least one date of birth first.</span>'; return; }
  if (!confirm('Save the date of birth for ' + items.length + ' employee(s)?')) return;
  if (msg) msg.textContent = 'Saving…';
  try {
    var r = await fetch(API + '/employees/bulk-dob', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: items }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    (d.rows || []).forEach(function (row) {
      var st = document.getElementById('emp-dob-' + row.employee_id + '_status');
      if (st) st.innerHTML = '<span style="color:#16A34A;font-weight:700">✓ saved · ' + fmtDate(row.date_of_birth) + '</span>';
      var inp = document.getElementById('emp-dob-' + row.employee_id); if (inp) inp.disabled = true;
    });
    (d.errors || []).forEach(function (e) {
      var st = document.getElementById('emp-dob-' + e.employee_id + '_status');
      if (st) st.innerHTML = '<span style="color:#DC2626">' + e.error + '</span>';
    });
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700">' + d.updated + ' saved</span>' + (d.errors && d.errors.length ? ' · <span style="color:#DC2626">' + d.errors.length + ' with errors</span>' : '') + ' · <b>' + d.remaining + '</b> still without a date of birth.';
    _empLoadMissingVisa();
    if (d.updated && typeof renderPage === 'function') setTimeout(function () { renderPage('users'); }, 1500);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>'; }
}
function exportEmployees(fmt, sheet){
  const rb = (typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || '';
  const _incInactive = !!((document.getElementById('emp-export-inactive') || {}).checked);
  const _v = function (id) { var el = document.getElementById(id); return el && el.value ? '&' + id.replace('emp-export-', '').replace('dept', 'department') + '=' + encodeURIComponent(el.value) : ''; };
  const url = API + '/employees/export?fmt=' + encodeURIComponent(fmt) + '&requested_by=' + encodeURIComponent(rb)
    + (_incInactive ? '&include_inactive=true' : '') + (sheet ? '&sheet=' + encodeURIComponent(sheet) : '')
    + _v('emp-export-branch') + _v('emp-export-dept') + _v('emp-export-status') + '&_t=' + Date.now();
  const a = document.createElement('a');
  a.href = (typeof authUrl === 'function') ? authUrl(url) : url; a.download = '';
  document.body.appendChild(a); a.click(); a.remove();
}
function downloadEmployeeExcel(){ exportEmployees('xlsx'); }  // back-compat alias

// === IMPORT EXCEL FUNCTIONALITY ===
function showImportEmployeeModal() {
  const modal = document.createElement('div');
  modal.id = 'import-modal';
  modal.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:10000';
  modal.innerHTML = `
    <div style="background:#fff;border-radius:12px;padding:32px;width:520px;max-width:90vw;box-shadow:0 20px 60px rgba(0,0,0,0.15)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:24px">
        <h3 style="margin:0;color:#1F1F1F">Import Employees from Excel</h3>
        <button onclick="document.getElementById('import-modal').remove()" style="border:none;background:none;font-size:22px;cursor:pointer;color:#999">&times;</button>
      </div>
      <div style="background:#FEF3C7;border:1px solid #F59E0B;border-radius:8px;padding:12px;margin-bottom:20px;font-size:13px;color:#92400E">
        <strong>Note:</strong> Recognised columns: Employee ID, Employee Name, Designation, Department, Section, Branch, DOJ, <strong>Date of Birth</strong>, Email, PREFIX + mobile no, Gender, Nationality, Passport/Emirates ID, BloodGroup, <strong>marital status</strong>, Religion. Choose below what the file is for. Dates must be DD/MM/YYYY.
      </div>
      <div style="margin-bottom:16px">
        <label style="display:block;font-weight:600;margin-bottom:6px;color:#333">Select Excel File (.xlsx)</label>
        <input type="file" id="import-file" accept=".xlsx,.xls" style="width:100%;padding:10px;border:2px dashed #C04365;border-radius:8px;cursor:pointer" />
      </div>
      <div style="margin-bottom:16px">
        <label style="display:block;font-weight:600;margin-bottom:6px;color:#333">File Password <span style="font-weight:400;color:#999">(only if the Excel is password-protected)</span></label>
        <input type="password" id="import-file-password" placeholder="Leave blank if the file is not protected" style="width:100%;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px" />
      </div>
      <div style="margin-bottom:16px" data-testid="import-mode-box">
        <label style="display:block;font-weight:600;margin-bottom:8px;color:#333">What is in this file?</label>
        <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;margin-bottom:8px">
          <input type="radio" name="import-mode" value="new_only" data-testid="import-mode-new_only" checked style="width:16px;height:16px;accent-color:#C04365;margin-top:2px" />
          <span style="font-size:14px;color:#333"><strong>New staff only</strong> — add employees not yet in the system<br/><small style="color:#666;font-size:11px">Anyone already in Nishka One is skipped and left exactly as it is.</small></span>
        </label>
        <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;margin-bottom:8px">
          <input type="radio" name="import-mode" value="update" data-testid="import-mode-update"  style="width:16px;height:16px;accent-color:#C04365;margin-top:2px" />
          <span style="font-size:14px;color:#333">New staff + <strong>update</strong> existing employees<br/><small style="color:#666;font-size:11px">Existing employees get the values from the sheet; nobody is switched off.</small></span>
        </label>
        <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;margin-bottom:8px">
          <input type="radio" name="import-mode" value="resigned" data-testid="import-mode-resigned"  style="width:16px;height:16px;accent-color:#C04365;margin-top:2px" />
          <span style="font-size:14px;color:#333"><strong>Resigned list</strong> — mark the people in this file as resigned<br/><small style="color:#666;font-size:11px">Safety lock: at most 5 people can be switched off in one day.</small></span>
        </label>
        <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;margin-bottom:8px">
          <input type="radio" name="import-mode" value="active_list" data-testid="import-mode-active_list"  style="width:16px;height:16px;accent-color:#C04365;margin-top:2px" />
          <span style="font-size:14px;color:#333">Full <strong>Active List</strong> — mark everyone NOT in this file as resigned<br/><small style="color:#666;font-size:11px">Only for a complete staff list. Safety lock: refused if more than 5 people would be switched off in a day. SuperAdmin &amp; 007 are never touched.</small></span>
        </label>
      </div>
      <div style="margin-bottom:20px">
        <label style="display:block;font-weight:600;margin-bottom:6px;color:#333">Default Password for New Employees</label>
        <input type="text" id="import-password" value="1" style="width:100%;padding:8px 12px;border:1px solid #D1D5DB;border-radius:6px" />
        <small style="color:#666;font-size:11px">Only applies to employees not already in the system</small>
      </div>
      <div id="import-progress" style="display:none;margin-bottom:16px">
        <div style="background:#F3F4F6;border-radius:8px;padding:16px;text-align:center">
          <div style="font-size:14px;color:#666;margin-bottom:8px">Importing...</div>
          <div style="background:#E5E7EB;height:8px;border-radius:4px;overflow:hidden">
            <div id="import-bar" style="background:#C04365;height:100%;width:0%;transition:width 0.5s ease;border-radius:4px"></div>
          </div>
        </div>
      </div>
      <div id="import-result" style="display:none;margin-bottom:16px"></div>
      <div style="display:flex;gap:10px;justify-content:flex-end">
        <button class="btn" onclick="document.getElementById('import-modal').remove()" style="background:#E5E7EB;color:#333">Cancel</button>
        <button class="btn btn-primary" id="import-btn" onclick="executeImport()">Upload & Import</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
}

async function executeImport() {
  const fileInput = document.getElementById('import-file');
  const file = fileInput.files[0];
  if (!file) { alert('Please select an Excel file'); return; }

  const mode = (document.querySelector('input[name="import-mode"]:checked') || {}).value || 'new_only';  // pt.524
  const markInactive = mode === 'resigned', deactivateMissing = mode === 'active_list', onlyNew = mode === 'new_only';
  const defaultPwd = document.getElementById('import-password').value || '1';
  const filePwd = (document.getElementById('import-file-password').value || '').trim();
  const btn = document.getElementById('import-btn');
  const progress = document.getElementById('import-progress');
  const result = document.getElementById('import-result');

  btn.disabled = true;
  btn.textContent = 'Importing...';
  progress.style.display = 'block';
  result.style.display = 'none';
  document.getElementById('import-bar').style.width = '30%';

  try {
    const formData = new FormData();
    formData.append('file', file);

    const url = API + '/employees/import-excel?mark_as_inactive=' + markInactive + '&deactivate_missing=' + deactivateMissing + '&only_new=' + onlyNew + '&default_password=' + encodeURIComponent(defaultPwd) + (filePwd ? '&file_password=' + encodeURIComponent(filePwd) : '');
    document.getElementById('import-bar').style.width = '60%';

    const res = await fetch(url, { method: 'POST', body: formData });
    document.getElementById('import-bar').style.width = '90%';

    const data = await res.json();
    document.getElementById('import-bar').style.width = '100%';
    progress.style.display = 'none';

    if (data.success) {
      const errHtml = data.errors && data.errors.length > 0
        ? '<div style="margin-top:8px;color:#DC2626;font-size:12px"><strong>Errors:</strong><ul style="margin:4px 0 0 16px">' + data.errors.map(e => '<li>' + e + '</li>').join('') + '</ul></div>'
        : '';
      result.innerHTML = '<div style="background:#ECFDF5;border:1px solid #10B981;border-radius:8px;padding:14px">' +
        '<div style="font-weight:600;color:#059669;font-size:15px">Import Successful!</div>' +
        '<div style="margin-top:6px;font-size:13px;color:#333">' +
        '<span style="color:#10B981;font-weight:600">' + data.created + '</span> created, ' +
        '<span style="color:#3B82F6;font-weight:600">' + data.updated + '</span> updated, ' +
        '<span style="color:#9CA3AF">' + data.skipped + '</span> skipped' + (data.existing_skipped ? ' (' + data.existing_skipped + ' already in the system, left untouched)' : '') +
        (data.deactivated ? ', <span style="color:#DC2626;font-weight:600">' + data.deactivated + '</span> marked resigned' : '') +
        '</div>' + _empBranchFoldedHtml(data.branch_folded) + errHtml + '</div>';
      result.style.display = 'block';
      // Refresh list after 1.5s
      setTimeout(() => {
        document.getElementById('import-modal')?.remove();
        if (typeof renderPage === 'function') renderPage('users');
      }, (data.branch_folded || []).length ? 6000 : 1500);
    } else {
      result.innerHTML = data.branch_problems ? _empBranchProblemsHtml(data) : '<div style="background:#FEF2F2;border:1px solid #EF4444;border-radius:8px;padding:14px;color:#DC2626">' +
        '<strong>Error:</strong> ' + (typeof data.detail === 'string' ? data.detail : (data.message || 'Import failed')) + '</div>';
      result.style.display = 'block';
    }
  } catch (e) {
    progress.style.display = 'none';
    result.innerHTML = '<div style="background:#FEF2F2;border:1px solid #EF4444;border-radius:8px;padding:14px;color:#DC2626">' +
      '<strong>Error:</strong> ' + e.message + '</div>';
    result.style.display = 'block';
  }

  btn.disabled = false;
  btn.textContent = 'Upload & Import';
}




// ── Active Sessions (per employee) — HR / SuperAdmin can see where a person
// is signed in and force-sign-out everywhere (lost phone / offboarding). ──
function _empCanManageSessions(){
  try {
    const r = String((currentUser||{}).role||'').toLowerCase();
    return _empCanViewFull() && !!(currentUser && (currentUser.is_admin || r === 'superadmin' || r === 'hr' || String(currentUser.employee_id) === 'superadmin'));
  } catch(e){ return false; }
}
function _empSessFmt(iso){
  if(!iso) return '—';
  const d = new Date(iso); if(isNaN(d.getTime())) return '—';
  const p = n => String(n).padStart(2,'0');
  return p(d.getDate())+'/'+p(d.getMonth()+1)+'/'+d.getFullYear()+' '+p(d.getHours())+':'+p(d.getMinutes());
}
function _empSessVia(v){ return v==='otp'?'WhatsApp OTP':v==='biometric'?'Face ID / Fingerprint':v==='password-change'?'Password change':'Password'; }
async function showEmployeeSessions(eid, name){
  const ex = document.getElementById('emp-sessions-modal'); if(ex) ex.remove();
  const m = document.createElement('div');
  m.id = 'emp-sessions-modal';
  m.innerHTML =
    '<div style="position:fixed;inset:0;background:rgba(0,0,0,0.55);z-index:3000;display:flex;align-items:center;justify-content:center;padding:20px" onclick="if(event.target===this)this.remove()">'
    + '<div style="background:#fff;border-radius:12px;max-width:760px;width:100%;max-height:90vh;overflow-y:auto;padding:22px" data-testid="emp-sessions-modal">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><h3 style="margin:0;color:#0F766E"><i class="fas fa-mobile-screen" style="margin-right:8px"></i>Active Sessions</h3><button onclick="document.getElementById(\'emp-sessions-modal\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer" data-testid="emp-sessions-close">&times;</button></div>'
    + '<div style="font-size:13px;color:#555;margin-bottom:12px"><strong>'+_empEsc(name||'')+'</strong> <span style="color:#888">('+_empEsc(eid)+')</span> — every phone / browser currently signed in.</div>'
    + '<div id="emp-sessions-body" style="font-size:13px;color:#888">Loading…</div>'
    + '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px">'
    + '<button class="btn" style="background:#E5E7EB" onclick="document.getElementById(\'emp-sessions-modal\').remove()">Close</button>'
    + (typeof secTravelModal === 'function' ? '<button class="btn" style="background:#0F766E;color:#fff" onclick="secTravelModal(\''+_empEsc(eid)+'\')" data-testid="emp-sessions-travel"><i class="fas fa-plane" style="margin-right:6px"></i>Mark travelling…</button>' : '')
    + '<button class="btn" id="emp-sessions-signout-all" style="background:#DC2626;color:#fff" onclick="forceSignOutEmployee(\''+_empEsc(eid)+'\')" data-testid="emp-sessions-signout-all"><i class="fas fa-right-from-bracket" style="margin-right:6px"></i>Sign out everywhere</button>'
    + '</div></div></div>';
  document.body.appendChild(m);
  await _empLoadSessions(eid);
}
async function _empLoadSessions(eid){
  const box = document.getElementById('emp-sessions-body'); if(!box) return;
  try {
    const res = await fetch(API+'/auth/sessions/of/'+encodeURIComponent(eid));
    const d = await res.json().catch(()=>({}));
    if(!res.ok){ box.innerHTML = '<div style="color:#B42318">'+_empEsc(d.detail||'Could not load sessions')+'</div>'; return; }
    const rows = d.sessions||[];
    const btn = document.getElementById('emp-sessions-signout-all'); if(btn) btn.disabled = !rows.length;
    if(!rows.length){ box.innerHTML = '<div data-testid="emp-sessions-empty" style="padding:18px;text-align:center;color:#94A3B8;background:#F8FAFC;border-radius:8px">No active sessions — this employee is not signed in anywhere.</div>'; return; }
    let h = '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="emp-sessions-table"><thead><tr style="background:#F0FDFA;color:#115E59;text-align:left"><th style="padding:8px 10px">Device</th><th style="padding:8px 10px">Signed in (GST)</th><th style="padding:8px 10px">Last active</th><th style="padding:8px 10px">IP</th><th style="padding:8px 10px">Via</th><th></th></tr></thead><tbody>';
    rows.forEach(function(r,i){
      const icon = (r.platform==='ios'||r.platform==='android') ? 'fa-mobile-screen' : 'fa-desktop';
      h += '<tr data-testid="emp-session-row-'+i+'" style="border-top:1px solid #F1F5F9">'
        + '<td style="padding:8px 10px;font-weight:600"><i class="fas '+icon+'" style="color:#0F766E;margin-right:6px"></i>'+_empEsc(r.device_label||'Unknown device')+'</td>'
        + '<td style="padding:8px 10px;white-space:nowrap">'+_empSessFmt(r.created_at)+'</td>'
        + '<td style="padding:8px 10px;white-space:nowrap">'+_empSessFmt(r.last_seen_at)+'</td>'
        + '<td style="padding:8px 10px;color:#64748B">'+_empEsc(r.ip||'—')+'</td>'
        + '<td style="padding:8px 10px;color:#475569">'+_empSessVia(r.via)+'</td>'
        + '<td style="padding:8px 10px;text-align:right"><button class="btn" style="padding:3px 8px;font-size:11px;border:1.5px solid #DC2626;background:#fff;color:#DC2626" onclick="revokeEmployeeSession(\''+_empEsc(eid)+'\',\''+_empEsc(r.sid)+'\')" data-testid="emp-session-revoke-'+i+'">Sign out</button></td>'
        + '</tr>';
    });
    h += '</tbody></table>';
    box.innerHTML = h;
  } catch(e){ box.innerHTML = '<div style="color:#B42318">Could not load sessions.</div>'; }
}
async function revokeEmployeeSession(eid, sid){
  if(!confirm('Sign out this device now?')) return;
  const res = await fetch(API+'/auth/sessions/'+encodeURIComponent(sid)+'/revoke', {method:'POST'});
  if(!res.ok){ const d = await res.json().catch(()=>({})); alert(d.detail||'Could not sign out'); return; }
  await _empLoadSessions(eid);
}
async function forceSignOutEmployee(eid){
  if(!confirm('Sign this employee out of EVERY phone and browser?\n\nThey will need their password to sign in again (biometric quick sign-in stays enabled).')) return;
  const res = await fetch(API+'/auth/sessions/of/'+encodeURIComponent(eid)+'/revoke-all', {method:'POST'});
  const d = await res.json().catch(()=>({}));
  if(!res.ok){ alert(d.detail||'Could not sign out'); return; }
  const box = document.getElementById('emp-sessions-body');
  if(box) box.innerHTML = '<div data-testid="emp-sessions-done" style="padding:14px;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:8px;color:#065F46"><i class="fas fa-check-circle" style="margin-right:6px"></i>Signed out everywhere — '+(d.revoked||0)+' session(s) ended.</div>';
  const btn = document.getElementById('emp-sessions-signout-all'); if(btn) btn.disabled = true;
}


// ── pt.260 — Employment Status (Visit Visa / Probation / Confirmed / Notice Period) + visit-visa rule ──
var EMP_STATUS_OPTIONS = ['VISIT VISA', 'PROBATION', 'CONFIRMED', 'NOTICE PERIOD'];
function _empStatusRow(prefix, current, probationIso) {
  var cur = (current || '').toUpperCase();
  var _md = window._portalMasters || {};
  var extra = ((_md && _md.employment_category) || []).map(function (i) { return (i.value || '').toUpperCase(); })
    .filter(function (v) { return v && EMP_STATUS_OPTIONS.indexOf(v) < 0; });
  var opts = EMP_STATUS_OPTIONS.concat(extra);
  if (cur && opts.indexOf(cur) < 0) opts.push(cur);
  var h = '<div class="form-row"><div class="form-group"><label>Employment Status <span style="color:#94A3B8;font-weight:400;font-size:11px">(visit visa / probation / confirmed)</span></label>';
  h += '<select id="' + prefix + 'employment_category" data-testid="' + prefix + 'employment-status" onchange="_empStatusChanged(\'' + prefix + '\')"><option value="">--</option>' + opts.map(function (o) { return '<option value="' + o + '"' + (o === cur ? ' selected' : '') + '>' + o.charAt(0) + o.slice(1).toLowerCase() + '</option>'; }).join('') + '</select></div>';
  h += '<div class="form-group" id="' + prefix + 'probation_wrap" style="' + (cur === 'PROBATION' ? '' : 'display:none') + '"><label>Probation ends on <span style="color:#94A3B8;font-weight:400;font-size:11px">(default: joining + 6 months)</span></label>' + _dateField(prefix + 'probation_end_date', probationIso || '', true) + '</div></div>';
  return h;
}
function _empStatusBadge(u) {
  var st = (u.employment_category || '').toUpperCase();
  if (!st || st === 'CONFIRMED') return '';
  var col = st === 'PROBATION' ? '#B45309;background:#FEF3C7' : st === 'VISIT VISA' ? '#6D28D9;background:#EDE9FE' : st === 'NOTICE PERIOD' ? '#B91C1C;background:#FEE2E2' : '#475569;background:#F1F5F9';
  var extra = st === 'PROBATION' && u.probation_end_date ? ' · ends ' + (window.fmtDate ? fmtDate(u.probation_end_date) : u.probation_end_date) : '';
  return ' <span data-testid="emp-status-badge-' + u.employee_id + '" style="display:inline-block;color:' + col + ';padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;vertical-align:middle">' + st + extra + '</span>';
}
function _empTypeChanged(prefix) {
  var t = ((document.getElementById(prefix + 'employment_type') || {}).value || '').toUpperCase();
  var st = document.getElementById(prefix + 'employment_category');
  var lbl = document.getElementById(prefix + 'visa_expiry_label');
  var note = document.getElementById(prefix + 'visa_expiry_note');
  var inp = document.getElementById(prefix + 'visa_expiry');
  var isVisit = t === 'VISIT VISA';
  if (st) {
    if (isVisit) st.value = 'VISIT VISA';
    else if (st.value === 'VISIT VISA') st.value = 'PROBATION';
  }
  if (lbl) lbl.innerHTML = 'Visa Expiry' + (isVisit ? ' <span style="color:#DC2626">*</span>' : '');
  if (note) note.style.display = isVisit ? '' : 'none';
  if (inp) inp.style.borderColor = isVisit && !inp.value ? '#F59E0B' : '#F0D4DB';
  _empStatusChanged(prefix);
}
function _empStatusChanged(prefix) {
  var st = ((document.getElementById(prefix + 'employment_category') || {}).value || '').toUpperCase();
  var wrap = document.getElementById(prefix + 'probation_wrap');
  if (wrap) wrap.style.display = st === 'PROBATION' ? '' : 'none';
  if (st === 'PROBATION') {
    var pe = document.getElementById(prefix + 'probation_end_date');
    var doj = (document.getElementById(prefix + 'date_of_joining') || {}).value || '';
    var m = doj.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (pe && !pe.value && m) {
      var d = new Date(Date.UTC(+m[3], +m[2] - 1 + 6, +m[1]));
      if (d.getUTCDate() !== +m[1]) d = new Date(Date.UTC(+m[3], +m[2] + 6, 0));
      var iso = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + String(d.getUTCDate()).padStart(2, '0');
      pe.value = window.fmtDate ? fmtDate(iso) : iso;
      var pick = document.getElementById(prefix + 'probation_end_date_pick'); if (pick) pick.value = iso;
    }
  }
}
function _empVisaRuleError(prefix) {
  var t = ((document.getElementById(prefix + 'employment_type') || {}).value || '').toUpperCase();
  var exp = ((document.getElementById(prefix + 'visa_expiry') || {}).value || '').trim();
  if (t === 'VISIT VISA' && !exp) {
    var inp = document.getElementById(prefix + 'visa_expiry'); if (inp) { inp.style.borderColor = '#DC2626'; try { inp.focus(); } catch (e) {} }
    return 'Visa Expiry is required when Employment Type is VISIT VISA (visit visas run 60 / 90 / 100 days and must be tracked).';
  }
  var st = ((document.getElementById(prefix + 'employment_category') || {}).value || '').toUpperCase();
  if (st === 'VISIT VISA' && t && t !== 'VISIT VISA') return 'Employment Status "Visit Visa" only applies when Employment Type is VISIT VISA — choose Probation or Confirmed.';
  return '';
}

// pt.267 — Overdue probations: confirm (status → CONFIRMED + confirmed date) or extend (new end date).
function _empOpenOverdueProbation() {
  var old = document.getElementById('emp-overdue-modal'); if (old) old.remove();
  var rows = _empOverdueRows || [];
  var ov = document.createElement('div');
  ov.id = 'emp-overdue-modal'; ov.setAttribute('data-testid', 'emp-overdue-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  var body = rows.length ? rows.map(function (u) {
    var id = 'emp-ovd-' + u.employee_id;
    return '<tr data-testid="emp-overdue-row-' + u.employee_id + '" style="border-top:1px solid #F1F5F9">'
      + '<td style="padding:8px 10px;white-space:nowrap"><b>' + u.employee_id + '</b></td>'
      + '<td style="padding:8px 10px">' + (u.name || '') + '<div style="font-size:11px;color:#6B7280">' + [u.designation, u.branch_id].filter(Boolean).join(' · ') + '</div></td>'
      + '<td style="padding:8px 10px;white-space:nowrap">' + (u.date_of_joining ? fmtDate(u.date_of_joining) : '—') + '</td>'
      + '<td style="padding:8px 10px;white-space:nowrap">' + fmtDate(u.probation_end_date) + '<div style="font-size:11px;color:#B91C1C;font-weight:700">' + u.days_overdue + ' day' + (u.days_overdue === 1 ? '' : 's') + ' overdue</div></td>'
      + '<td style="padding:8px 10px"><select id="' + id + '_action" data-testid="' + id + '-action" onchange="_empOvdActionChanged(\'' + u.employee_id + '\')" style="padding:6px 8px;border:1px solid #F0D4DB;border-radius:6px;font-size:12px;background:#fff">'
      + '<option value="">— leave —</option><option value="confirm">Confirm (passed probation)</option><option value="extend">Extend probation</option></select></td>'
      + '<td style="padding:8px 10px;min-width:170px"><div id="' + id + '_confirm_wrap" style="display:none">' + _dateField(id + '_confirmed', u.probation_end_date, false) + '<div style="font-size:10px;color:#6B7280">Confirmed on</div></div>'
      + '<div id="' + id + '_extend_wrap" style="display:none">' + _dateField(id + '_newend', '', true) + '<div style="font-size:10px;color:#6B7280">New end date</div></div></td>'
      + '<td style="padding:8px 10px;font-size:11px" id="' + id + '_status" data-testid="' + id + '-status"></td></tr>';
  }).join('') : '<tr><td colspan="7" style="padding:18px;text-align:center;color:#16A34A;font-weight:700">✓ Nobody is past their probation end date.</td></tr>';
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(1100px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid #F0D4DB;flex-wrap:wrap">'
    + '<div><div style="font-weight:800;color:#7C2D12">Probation end date passed — confirm or extend</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">Confirm sets Employment Status to <b>Confirmed</b> with the confirmed-on date (pre-filled with the probation end). Extend keeps Probation with a new end date (the 14 / 7-day alerts restart). Leave unknown ones untouched.</div></div>'
    + '<div style="display:flex;gap:8px"><button class="btn" onclick="_empOvdSetAll(\'confirm\')" data-testid="emp-overdue-confirm-all" style="font-size:12px;background:#0F766E;color:#fff">Mark all: Confirm</button>'
    + '<button class="btn btn-primary" onclick="_empSaveOverdueProbation()" data-testid="emp-overdue-save" style="font-size:12px">Save decisions</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-overdue-modal\').remove()" data-testid="emp-overdue-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div>'
    + '<div style="overflow:auto;flex:1"><table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:#FFF7ED;color:#7C2D12;font-size:11px;text-transform:uppercase;letter-spacing:0.4px">'
    + '<th style="padding:8px 10px;text-align:left">ID</th><th style="padding:8px 10px;text-align:left">Employee</th><th style="padding:8px 10px;text-align:left">Joined</th><th style="padding:8px 10px;text-align:left">Probation end</th><th style="padding:8px 10px;text-align:left">Decision</th><th style="padding:8px 10px;text-align:left">Date</th><th style="padding:8px 10px"></th></tr></thead>'
    + '<tbody data-testid="emp-overdue-table">' + body + '</tbody></table></div>'
    + '<div id="emp-overdue-msg" data-testid="emp-overdue-msg" style="padding:10px 18px;border-top:1px solid #F0D4DB;font-size:12px;color:#475569;min-height:18px"></div></div>';
  document.body.appendChild(ov);
}
function _empOvdActionChanged(eid) {
  var id = 'emp-ovd-' + eid;
  var v = (document.getElementById(id + '_action') || {}).value || '';
  var c = document.getElementById(id + '_confirm_wrap'), x = document.getElementById(id + '_extend_wrap');
  if (c) c.style.display = v === 'confirm' ? 'block' : 'none';
  if (x) x.style.display = v === 'extend' ? 'block' : 'none';
}
function _empOvdSetAll(action) {
  (_empOverdueRows || []).forEach(function (u) { var sel = document.getElementById('emp-ovd-' + u.employee_id + '_action'); if (sel && !sel.disabled) { sel.value = action; _empOvdActionChanged(u.employee_id); } });
}
async function _empSaveOverdueProbation() {
  var items = [];
  (_empOverdueRows || []).forEach(function (u) {
    var id = 'emp-ovd-' + u.employee_id;
    var action = (document.getElementById(id + '_action') || {}).value || '';
    if (!action) return;
    var it = { employee_id: u.employee_id, action: action };
    if (action === 'confirm') it.confirmed_date = ((document.getElementById(id + '_confirmed') || {}).value || '').trim();
    if (action === 'extend') it.new_end_date = ((document.getElementById(id + '_newend') || {}).value || '').trim();
    items.push(it);
  });
  var msg = document.getElementById('emp-overdue-msg');
  if (!items.length) { if (msg) msg.innerHTML = '<span style="color:#B45309">Choose Confirm or Extend for at least one employee.</span>'; return; }
  var nC = items.filter(function (i) { return i.action === 'confirm'; }).length, nE = items.length - nC;
  if (!confirm('Apply ' + (nC ? nC + ' confirmation' + (nC === 1 ? '' : 's') : '') + (nC && nE ? ' and ' : '') + (nE ? nE + ' extension' + (nE === 1 ? '' : 's') : '') + '?\n\nEach change is written to the audit log.')) return;
  if (msg) msg.textContent = 'Saving…';
  try {
    var r = await fetch(API + '/employees/probation-decision', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items: items }) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    (d.rows || []).forEach(function (row) {
      var st = document.getElementById('emp-ovd-' + row.employee_id + '_status');
      if (st) st.innerHTML = '<span style="color:#16A34A;font-weight:700">✓ ' + (row.action === 'confirm' ? 'confirmed · ' + fmtDate(row.confirmed_date) : 'extended to ' + fmtDate(row.probation_end_date)) + '</span>';
      var sel = document.getElementById('emp-ovd-' + row.employee_id + '_action'); if (sel) sel.disabled = true;
    });
    (d.errors || []).forEach(function (e) { var st = document.getElementById('emp-ovd-' + e.employee_id + '_status'); if (st) st.innerHTML = '<span style="color:#DC2626">' + e.error + '</span>'; });
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700">' + d.updated + ' saved</span>' + (d.errors && d.errors.length ? ' · <span style="color:#DC2626">' + d.errors.length + ' with errors</span>' : '') + ' · <b>' + d.remaining + '</b> still overdue.';
    _empLoadMissingVisa();
    if (d.updated && typeof renderPage === 'function') setTimeout(function () { renderPage('users'); }, 1500);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Save failed: ' + e.message + '</span>'; }
}

// pt.267 — Bulk reassign manager: whole team of a manager (and/or the currently filtered list) → new manager.
var _empMgrSummary = null;
async function _empOpenReassign() {
  var old = document.getElementById('emp-reassign-modal'); if (old) old.remove();
  var ov = document.createElement('div');
  ov.id = 'emp-reassign-modal'; ov.setAttribute('data-testid', 'emp-reassign-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(820px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="padding:14px 18px;border-bottom:1px solid #F0D4DB"><div style="font-weight:800;color:#7A1E38">Reassign manager</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">Pick whose team moves and who the new reporting manager is. You get a preview before anything changes; every move is audit-logged.</div></div>'
    + '<div style="padding:14px 18px;display:grid;grid-template-columns:1fr 1fr;gap:12px">'
    + '<div><label style="font-size:11px;font-weight:700;color:#7A1E38;text-transform:uppercase;letter-spacing:0.5px">Move the team of</label><select id="emp-reassign-from" data-testid="emp-reassign-from" onchange="_empReassignPreview()" style="width:100%;margin-top:4px;padding:8px;border:1px solid #F0D4DB;border-radius:6px;font-size:13px;background:#fff"><option value="">Loading managers…</option></select>'
    + '<label style="display:flex;align-items:center;gap:6px;font-size:12px;color:#555;margin-top:8px;cursor:pointer"><input type="checkbox" id="emp-reassign-use-filter" data-testid="emp-reassign-use-filter" onchange="_empReassignPreview()"> Also include the employees currently shown in the list (filters/search)</label></div>'
    + '<div><label style="font-size:11px;font-weight:700;color:#7A1E38;text-transform:uppercase;letter-spacing:0.5px">New reporting manager</label><div style="margin-top:4px" data-testid="emp-reassign-to-wrap">' + _empSelectHTML('emp-reassign-to', (window._allUsersCache || []).filter(function (x) { return x.is_active !== false; }), '') + '</div></div></div>'
    + '<div id="emp-reassign-preview" data-testid="emp-reassign-preview" style="padding:0 18px 12px;font-size:12px;color:#475569;max-height:40vh;overflow:auto"></div>'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:12px 18px;border-top:1px solid #F0D4DB"><span id="emp-reassign-msg" data-testid="emp-reassign-msg" style="font-size:12px;color:#475569"></span>'
    + '<div style="display:flex;gap:8px"><button class="btn btn-primary" id="emp-reassign-apply" data-testid="emp-reassign-apply" onclick="_empApplyReassign()" disabled style="font-size:12px;opacity:.6">Move team</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-reassign-modal\').remove()" data-testid="emp-reassign-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div></div>';
  document.body.appendChild(ov);
  var toHidden = document.getElementById('emp-reassign-to'); if (toHidden) toHidden.addEventListener('change', _empReassignPreview);
  try {
    var r = await fetch(API + '/employees/managers-summary');
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    _empMgrSummary = d;
    var sel = document.getElementById('emp-reassign-from');
    if (sel) sel.innerHTML = '<option value="">— choose a manager (team size) —</option>' + (d.managers || []).map(function (m) { return '<option value="' + m.employee_id + '">' + m.name + ' (' + m.employee_id + ') · ' + m.team_size + ' staff' + (m.active ? '' : ' · INACTIVE') + '</option>'; }).join('');
  } catch (e) { var sel2 = document.getElementById('emp-reassign-from'); if (sel2) sel2.innerHTML = '<option value="">' + e.message + '</option>'; }
}
function _empVisibleIds() {
  return Array.from(document.querySelectorAll('.user-row')).filter(function (r) { return r.style.display !== 'none'; }).map(function (r) { return r.dataset.eid || ''; }).filter(Boolean);
}
function _empReassignBody(dry) {
  var from = (document.getElementById('emp-reassign-from') || {}).value || '';
  var to = (document.getElementById('emp-reassign-to') || {}).value || '';
  var useFilter = !!((document.getElementById('emp-reassign-use-filter') || {}).checked);
  var body = { new_manager_id: to, dry_run: !!dry };
  if (from) body.from_manager_id = from;
  if (useFilter) body.employee_ids = _empVisibleIds();
  return body;
}
async function _empReassignPreview() {
  var pv = document.getElementById('emp-reassign-preview'), btn = document.getElementById('emp-reassign-apply');
  var b = _empReassignBody(true);
  if (btn) { btn.disabled = true; btn.style.opacity = '.6'; }
  if (!b.new_manager_id || (!b.from_manager_id && !(b.employee_ids && b.employee_ids.length))) { if (pv) pv.innerHTML = '<span style="color:#9CA3AF">Choose a team and a new manager to preview.</span>'; return; }
  if (pv) pv.textContent = 'Previewing…';
  try {
    var r = await fetch(API + '/employees/bulk-reassign-manager', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var rows = d.rows || [];
    if (pv) pv.innerHTML = '<div style="margin-bottom:6px"><b data-testid="emp-reassign-count">' + d.would_update + '</b> employee' + (d.would_update === 1 ? '' : 's') + ' will now report to <b>' + (d.new_manager.name || d.new_manager.employee_id) + '</b>' + (d.already_under_new_manager ? ' · ' + d.already_under_new_manager + ' already do' : '') + '</div>'
      + (rows.length ? '<table style="width:100%;border-collapse:collapse;font-size:12px"><tbody>' + rows.slice(0, 200).map(function (t) { return '<tr style="border-top:1px solid #F1F5F9"><td style="padding:4px 6px"><b>' + t.employee_id + '</b></td><td style="padding:4px 6px">' + (t.name || '') + '</td><td style="padding:4px 6px;color:#6B7280">' + [t.designation, t.branch_id].filter(Boolean).join(' · ') + '</td><td style="padding:4px 6px;color:#9CA3AF">was: ' + (t.manager_id || '—') + '</td></tr>'; }).join('') + '</tbody></table>' : '');
    if (btn && d.would_update > 0) { btn.disabled = false; btn.style.opacity = '1'; }
  } catch (e) { if (pv) pv.innerHTML = '<span style="color:#DC2626">' + e.message + '</span>'; }
}
async function _empApplyReassign() {
  var b = _empReassignBody(false);
  var cnt = document.querySelector('[data-testid="emp-reassign-count"]');
  var n = cnt ? cnt.textContent : '?';
  if (!confirm('Move ' + n + ' employee(s) under the new manager now?\n\nThis is written to the audit log.')) return;
  var msg = document.getElementById('emp-reassign-msg');
  if (msg) msg.textContent = 'Moving…';
  try {
    var r = await fetch(API + '/employees/bulk-reassign-manager', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700">✓ ' + d.updated + ' moved to ' + (d.new_manager.name || d.new_manager.employee_id) + '</span>' + (d.errors && d.errors.length ? ' · <span style="color:#DC2626">' + d.errors.length + ' failed</span>' : '');
    var btn = document.getElementById('emp-reassign-apply'); if (btn) { btn.disabled = true; btn.style.opacity = '.6'; }
    if (d.updated && typeof renderPage === 'function') setTimeout(function () { var m = document.getElementById('emp-reassign-modal'); if (m) m.remove(); renderPage('users'); }, 1800);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Failed: ' + e.message + '</span>'; }
}

// pt.275 — Bulk grant ONE portal module to a whole group (default: Procurement → every store manager).
var _empBulkMeta = [];
async function _empOpenBulkGrant() {
  var old = document.getElementById('emp-bulk-grant-modal'); if (old) old.remove();
  var ov = document.createElement('div');
  ov.id = 'emp-bulk-grant-modal'; ov.setAttribute('data-testid', 'emp-bulk-grant-modal');
  ov.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(15,17,30,0.55);display:flex;align-items:center;justify-content:center;padding:20px';
  ov.onclick = function (e) { if (e.target === ov) ov.remove(); };
  var fld = 'width:100%;margin-top:4px;padding:8px;border:1px solid #BAE6FD;border-radius:6px;font-size:13px;background:#fff';
  ov.innerHTML = '<div style="background:#fff;border-radius:12px;width:min(820px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden">'
    + '<div style="padding:14px 18px;border-bottom:1px solid #BAE6FD"><div style="font-weight:800;color:#0F6E9E">Grant a portal module to a group</div>'
    + '<div style="font-size:11px;color:#6B7280;margin-top:2px">Adds the module to everyone in the group — existing access is kept. You get a preview first; the grant is audit-logged. Senior roles who already see every module are skipped automatically.</div></div>'
    + '<div style="padding:14px 18px;display:grid;grid-template-columns:1fr 1fr;gap:12px">'
    + '<div><label style="font-size:11px;font-weight:700;color:#0F6E9E;text-transform:uppercase;letter-spacing:0.5px">Module</label><select id="emp-bulk-module" data-testid="emp-bulk-module" onchange="_empBulkPreview()" style="' + fld + '"><option value="procurement">Procurement (ERP)</option></select></div>'
    + '<div><label style="font-size:11px;font-weight:700;color:#0F6E9E;text-transform:uppercase;letter-spacing:0.5px">Grant to</label><select id="emp-bulk-target" data-testid="emp-bulk-target" onchange="_empBulkPreview()" style="' + fld + '">'
    + '<option value="store_managers">All store managers (role Manager + managers named on a branch)</option>'
    + '<option value="role:manager">Everyone with role Manager</option>'
    + '<option value="role:director">Everyone with role Director</option>'
    + '<option value="role:employee">Everyone with role Employee</option>'
    + '<option value="ids">Employees currently shown in the list (filters/search)</option></select></div></div>'
    + '<div id="emp-bulk-preview" data-testid="emp-bulk-preview" style="padding:0 18px 12px;font-size:12px;color:#475569;max-height:42vh;overflow:auto">Loading preview…</div>'
    + '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:12px 18px;border-top:1px solid #BAE6FD"><span id="emp-bulk-msg" data-testid="emp-bulk-msg" style="font-size:12px;color:#475569"></span>'
    + '<div style="display:flex;gap:8px"><button class="btn" id="emp-bulk-apply" data-testid="emp-bulk-apply" onclick="_empBulkApply()" disabled style="font-size:12px;background:#0F6E9E;color:#fff;opacity:.6">Grant</button>'
    + '<button class="btn" onclick="document.getElementById(\'emp-bulk-grant-modal\').remove()" data-testid="emp-bulk-close" style="font-size:12px;background:#F3F4F6;color:#333">Close</button></div></div></div>';
  document.body.appendChild(ov);
  try {
    var r = await fetch(API + '/portal-access/bundles?requester_id=' + encodeURIComponent(currentUser.employee_id));
    var d = await r.json();
    _empBulkMeta = (d.all_modules_meta || []).slice().sort(function (a, b) { return (a.category + a.label).localeCompare(b.category + b.label); });
    var sel = document.getElementById('emp-bulk-module');
    if (sel && _empBulkMeta.length) sel.innerHTML = _empBulkMeta.map(function (m) { return '<option value="' + m.key + '"' + (m.key === 'procurement' ? ' selected' : '') + '>' + m.category + ' · ' + m.label + '</option>'; }).join('');
  } catch (e) {}
  _empBulkPreview();
}
function _empBulkBody(dry) {
  var target = (document.getElementById('emp-bulk-target') || {}).value || 'store_managers';
  var body = { module: (document.getElementById('emp-bulk-module') || {}).value || 'procurement', target: target, dry_run: !!dry };
  if (target === 'ids') body.employee_ids = _empVisibleIds();
  return body;
}
async function _empBulkPreview() {
  var pv = document.getElementById('emp-bulk-preview'), btn = document.getElementById('emp-bulk-apply');
  if (btn) { btn.disabled = true; btn.style.opacity = '.6'; }
  if (pv) pv.textContent = 'Previewing…';
  try {
    var r = await fetch(API + '/portal-access/bulk-grant', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(_empBulkBody(true)) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    var rows = d.rows || [];
    var pill = function (s) { return s === 'grant' ? '<span style="color:#0F766E;font-weight:700">will get it</span>' : s === 'already' ? '<span style="color:#6B7280">already has it</span>' : '<span style="color:#B45309">skipped</span>'; };
    if (pv) pv.innerHTML = '<div style="margin-bottom:6px"><b data-testid="emp-bulk-count">' + d.would_update + '</b> of ' + d.total + ' will receive <b>' + d.module + '</b>' + (d.already ? ' · ' + d.already + ' already have it' : '') + (d.skipped ? ' · ' + d.skipped + ' skipped (see every module already)' : '') + '</div>'
      + (rows.length ? '<table style="width:100%;border-collapse:collapse;font-size:12px"><tbody>' + rows.map(function (t) { return '<tr data-testid="emp-bulk-row-' + t.employee_id + '" style="border-top:1px solid #F1F5F9"><td style="padding:4px 6px"><b>' + t.employee_id + '</b></td><td style="padding:4px 6px">' + (t.name || '') + '</td><td style="padding:4px 6px;color:#6B7280">' + [t.role, t.branch_id].filter(Boolean).join(' · ') + '</td><td style="padding:4px 6px">' + pill(t.state) + (t.reason && t.state === 'skipped' ? ' <span style="color:#9CA3AF">· ' + t.reason + '</span>' : '') + '</td></tr>'; }).join('') + '</tbody></table>' : '<span style="color:#9CA3AF">Nobody matches this group.</span>');
    if (btn && d.would_update > 0) { btn.disabled = false; btn.style.opacity = '1'; btn.textContent = 'Grant to ' + d.would_update; }
    else if (btn) btn.textContent = 'Grant';
  } catch (e) { if (pv) pv.innerHTML = '<span style="color:#DC2626">' + e.message + '</span>'; }
}
async function _empBulkApply() {
  var b = _empBulkBody(false);
  var cnt = document.querySelector('[data-testid="emp-bulk-count"]');
  if (!confirm('Grant "' + b.module + '" to ' + (cnt ? cnt.textContent : '?') + ' employee(s) now?\n\nThey will see it in the portal on their next login. This is written to the audit log.')) return;
  var msg = document.getElementById('emp-bulk-msg');
  if (msg) msg.textContent = 'Granting…';
  try {
    var r = await fetch(API + '/portal-access/bulk-grant', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
    var d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    if (msg) msg.innerHTML = '<span style="color:#16A34A;font-weight:700" data-testid="emp-bulk-done">✓ ' + d.updated + ' granted ' + d.module + '</span>';
    var btn = document.getElementById('emp-bulk-apply'); if (btn) { btn.disabled = true; btn.style.opacity = '.6'; }
    setTimeout(_empBulkPreview, 600);
  } catch (e) { if (msg) msg.innerHTML = '<span style="color:#DC2626">Failed: ' + e.message + '</span>'; }
}


// pt.342 — signature upload / removal from the employee edit modal (admins). pt.346: optional onDone callback (signature gaps panel).
async function uploadEmployeeSignature(input, eid, onDone) {
  const f = input.files && input.files[0];
  if (!f) return;
  if (f.size > 2 * 1024 * 1024) { alert('Please choose an image under 2 MB.'); input.value = ''; return; }
  const fd = new FormData(); fd.append('file', f);
  const box = document.getElementById('edit-sig-preview');
  if (box) box.innerHTML = '<span style="font-size:11px;color:#9CA3AF">Uploading…</span>';
  try {
    const res = await fetch(API + '/users/' + encodeURIComponent(eid) + '/signature', { method: 'POST', body: fd });
    const d = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
    if (box) box.innerHTML = _empSigImg(eid);
    if (typeof showToast === 'function') showToast('Signature saved', 'success');
    if (typeof onDone === 'function') onDone();
  } catch (e) { alert('Could not upload the signature: ' + e.message); if (box) box.innerHTML = '<span style="font-size:11px;color:#9CA3AF">none</span>'; }
  input.value = '';
}
async function removeEmployeeSignature(eid) {
  if (!confirm('Remove this signature? The box on purchase orders will be left blank.')) return;
  try {
    const res = await fetch(API + '/users/' + encodeURIComponent(eid) + '/signature/remove', { method: 'POST' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const box = document.getElementById('edit-sig-preview'); if (box) box.innerHTML = '<span style="font-size:11px;color:#9CA3AF">none</span>';
    if (typeof showToast === 'function') showToast('Signature removed', 'success');
    _loadSignatureGaps();
  } catch (e) { alert('Could not remove: ' + e.message); }
}

// pt.345/346 — draw the signature on a canvas (mouse / touch / pen) → strokes {x,y,w} rendered to PNG by the backend.
// Pen pressure sets the width on a stylus; mouse / finger get speed-based thickness (faster = thinner).
var _SIG_PEN = { base: 3.2, min: 1.3, max: 5.4 };
function _sigPenWidth(prev, now, pointerType, pressure) {
  var w;
  if (pointerType === 'pen' && pressure > 0) w = _SIG_PEN.base * (0.4 + 1.4 * pressure);
  else if (!prev) w = _SIG_PEN.base;
  else { var v = Math.hypot(now.x - prev.x, now.y - prev.y) / Math.max(1, now.t - prev.t); w = _SIG_PEN.base * (1.35 - Math.min(v, 2) * 0.45); }
  w = Math.max(_SIG_PEN.min, Math.min(_SIG_PEN.max, w));
  if (prev) w = prev.w + (w - prev.w) * 0.3;
  return Math.round(w * 10) / 10;
}
function _sigRuns(stroke) {
  var out = [];
  stroke.forEach(function (p, i) {
    var w = Math.round((p.w || _SIG_PEN.base) * 2) / 2, cur = out[out.length - 1];
    if (!cur || cur.w !== w) out.push({ w: w, pts: i ? [stroke[i - 1], p] : [p] }); else cur.pts.push(p);
  });
  return out;
}
function openSignaturePad(eid, onDone, who) {
  var old = document.getElementById('sig-pad-overlay'); if (old) old.remove();
  var ov = document.createElement('div'); ov.id = 'sig-pad-overlay'; ov.setAttribute('data-testid', 'sig-pad-overlay');
  ov.style.cssText = 'position:fixed;inset:0;background:rgba(20,20,43,.55);z-index:10000;display:flex;align-items:center;justify-content:center;padding:16px';
  var w = Math.min(window.innerWidth - 64, 720), h = Math.round(w * 0.42);
  ov.innerHTML = '<div style="background:#fff;border-radius:18px;padding:16px;width:' + (w + 32) + 'px;max-width:100%">'
    + '<div style="font-weight:800;font-size:16px;color:#14142B">Draw signature' + (who ? ' · ' + _empEsc(who) : '') + '</div><div style="font-size:12px;color:#6B7280;margin:2px 0 10px">Mouse, finger or pen — press harder or slow down for a thicker line. Sign large; it is shrunk to fit the box on the PO.' + (who ? ' Recorded as set by you on behalf of ' + _empEsc(who) + '.' : '') + '</div>'
    + '<canvas id="sig-pad-canvas" data-testid="sig-pad-canvas" width="' + w + '" height="' + h + '" style="display:block;width:' + w + 'px;height:' + h + 'px;border:1.5px solid #D1D5DB;border-radius:12px;background:#fff;touch-action:none;cursor:crosshair"></canvas>'
    + '<div style="display:flex;gap:8px;margin-top:12px;align-items:center;flex-wrap:wrap">'
    + '<button type="button" class="btn" id="sig-pad-undo" data-testid="sig-pad-undo" style="background:#F3F4F6;color:#374151;padding:7px 12px;font-size:12.5px">Undo</button>'
    + '<button type="button" class="btn" id="sig-pad-clear" data-testid="sig-pad-clear" style="background:#F3F4F6;color:#374151;padding:7px 12px;font-size:12.5px">Clear</button><span style="flex:1"></span>'
    + '<button type="button" class="btn" id="sig-pad-cancel" data-testid="sig-pad-cancel" style="background:#F3F4F6;color:#374151;padding:7px 12px;font-size:12.5px">Cancel</button>'
    + '<button type="button" class="btn" id="sig-pad-save" data-testid="sig-pad-save" style="background:#C04365;color:#fff;padding:7px 14px;font-size:12.5px;font-weight:700">Save signature</button></div></div>';
  document.body.appendChild(ov);
  var cv = document.getElementById('sig-pad-canvas'), ctx = cv.getContext('2d'), strokes = [], live = null;
  function redraw() {
    ctx.clearRect(0, 0, w, h); ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = '#E5E7EB'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(16, h - 28); ctx.lineTo(w - 16, h - 28); ctx.stroke(); ctx.restore();
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#14142B';
    strokes.concat(live ? [live] : []).forEach(function (s) { _sigRuns(s).forEach(function (r) { ctx.lineWidth = r.w; ctx.beginPath(); r.pts.forEach(function (p, i) { if (i) ctx.lineTo(p.x, p.y); else ctx.moveTo(p.x, p.y); }); if (r.pts.length === 1) ctx.lineTo(r.pts[0].x + 0.1, r.pts[0].y); ctx.stroke(); }); });
  }
  function pt(e) {
    var r = cv.getBoundingClientRect(), now = { x: Math.round((e.clientX - r.left) * (w / r.width) * 10) / 10, y: Math.round((e.clientY - r.top) * (h / r.height) * 10) / 10, t: e.timeStamp || performance.now() };
    var prev = live ? live[live.length - 1] : null;
    now.w = _sigPenWidth(prev, now, e.pointerType, e.pressure);
    return now;
  }
  cv.addEventListener('pointerdown', function (e) { e.preventDefault(); cv.setPointerCapture(e.pointerId); live = [pt(e)]; redraw(); });
  cv.addEventListener('pointermove', function (e) { if (!live) return; e.preventDefault(); live.push(pt(e)); redraw(); });
  function up(e) { if (!live) return; strokes.push(live.map(function (p) { return { x: p.x, y: p.y, w: p.w }; })); live = null; redraw(); }
  cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up); cv.addEventListener('pointerleave', up);
  document.getElementById('sig-pad-undo').onclick = function () { strokes.pop(); redraw(); };
  document.getElementById('sig-pad-clear').onclick = function () { strokes = []; redraw(); };
  document.getElementById('sig-pad-cancel').onclick = function () { ov.remove(); };
  document.getElementById('sig-pad-save').onclick = async function () {
    var points = strokes.reduce(function (n, s) { return n + s.length; }, 0);
    if (points < 6) { alert('Please draw the signature first.'); return; }
    this.disabled = true; this.textContent = 'Saving…';
    var box = document.getElementById('edit-sig-preview');
    try {
      const res = await fetch(API + '/users/' + encodeURIComponent(eid) + '/signature/draw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ strokes: strokes, width: w, height: h }) });
      const d = await res.json().catch(function () { return {}; });
      if (!res.ok) throw new Error(d.detail || ('HTTP ' + res.status));
      if (box) box.innerHTML = _empSigImg(eid);
      if (typeof showToast === 'function') showToast('Signature saved', 'success');
      ov.remove();
      if (typeof onDone === 'function') onDone();
    } catch (e) { alert('Could not save the signature: ' + e.message); this.disabled = false; this.textContent = 'Save signature'; }
  };
  redraw();
}

// pt.346 — Employee Management: likely PO signers (procurement team, Operations Head, MD, Category Heads / validators / PO owners,
// anyone who raised a PO) who still have NO signature on file — with Draw / Upload on their behalf (007 · HR · admins · procurement).
async function _loadSignatureGaps() {
  const slot = document.getElementById('emp-signature-slot');
  if (!slot) return;
  try {
    const r = await fetch(API + '/procurement/signatures/board?_t=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) { slot.innerHTML = ''; return; }
    const d = await r.json();
    const gaps = d.staff_without_signature || [];
    const pending = d.pending || [];
    if (!Array.isArray(d.staff_without_signature)) { slot.innerHTML = ''; return; }
    const open = !!window._sigGapsOpen;
    let h = '<div class="card" data-testid="emp-signature-panel" style="border:1px solid ' + (gaps.length ? '#DDD6FE' : '#A7F3D0') + ';background:' + (gaps.length ? '#F5F3FF' : '#ECFDF5') + ';margin-bottom:12px;padding:10px 14px">';
    h += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">';
    h += '<button data-testid="emp-signature-toggle" onclick="window._sigGapsOpen=!window._sigGapsOpen;_loadSignatureGaps()" style="background:none;border:none;cursor:pointer;color:' + (gaps.length ? '#5B21B6' : '#065F46') + ';font-weight:700;font-size:13px;padding:0;display:flex;align-items:center;gap:8px"><i class="fas fa-pen-nib"></i>PO signatures — ' + (gaps.length ? gaps.length + ' likely signer' + (gaps.length === 1 ? '' : 's') + ' with no signature on file' : 'every likely signer has a signature on file') + (pending.length ? ' · ' + pending.length + ' PO' + (pending.length === 1 ? '' : 's') + ' waiting' : '') + '<i class="fas fa-chevron-' + (open ? 'up' : 'down') + '" style="font-size:11px"></i></button>';
    h += '<span style="font-size:12px;color:#6B7280;flex:1">Signatures print in the Prepared / Checked / Approved boxes of every PO PDF; a PO cannot be issued while a box is blank. You may draw or upload on a signer\'s behalf — it is recorded in the PO history.</span>';
    h += '</div>';
    if (open && gaps.length) {
      h += '<table style="width:100%;margin-top:10px;font-size:12px;background:#fff;border-radius:6px"><tr><th style="text-align:left">Signer</th><th style="text-align:left">Signs as</th><th></th></tr>';
      gaps.forEach(function (g) {
        const nm = _empEsc(g.name).replace(/'/g, '');
        h += '<tr data-testid="emp-signature-gap-' + _empEsc(g.employee_id) + '"><td><b>' + _empEsc(g.name) + '</b> <span style="color:#6B7280">(' + _empEsc(g.employee_id) + ')</span>' + (g.designation ? '<div style="color:#6B7280;font-size:11px">' + _empEsc(g.designation) + (g.department ? ' · ' + _empEsc(g.department) : '') + '</div>' : '') + '</td>';
        h += '<td style="color:#4C1D95">' + (g.roles || []).map(_empEsc).join(' · ') + '</td>';
        h += '<td style="white-space:nowrap;text-align:right"><button class="btn" data-testid="emp-signature-draw-' + _empEsc(g.employee_id) + '" onclick="openSignaturePad(\'' + _empEsc(g.employee_id) + '\', _loadSignatureGaps, \'' + nm + '\')" style="background:#7C3AED;color:#fff;padding:4px 10px;font-size:11px;border-radius:14px"><i class="fas fa-pen-nib" style="margin-right:4px"></i>Draw</button> ';
        h += '<label class="btn" data-testid="emp-signature-upload-' + _empEsc(g.employee_id) + '" style="background:#fff;color:#5B21B6;border:1px solid #DDD6FE;padding:4px 10px;font-size:11px;border-radius:14px;cursor:pointer"><i class="fas fa-upload" style="margin-right:4px"></i>Upload<input type="file" accept="image/png,image/jpeg,image/webp" style="display:none" onchange="uploadEmployeeSignature(this, \'' + _empEsc(g.employee_id) + '\', _loadSignatureGaps)"></label></td></tr>';
      });
      h += '</table>';
    }
    if (open && pending.length) {
      h += '<div style="margin-top:10px;font-size:12px;color:#4C1D95"><b>POs waiting on signatures:</b> ' + pending.map(function (p) { return '<a href="#" onclick="navigateProcurement(\'/purchase-orders/' + _empEsc(p.po_id) + '\');return false" style="color:#5B21B6;font-weight:700">' + _empEsc(p.number) + '</a> (' + (p.missing || []).map(function (m) { return _empEsc(m.name || 'not mapped'); }).join(', ') + ')'; }).join(' · ') + '</div>';
    }
    h += '</div>';
    slot.innerHTML = h;
  } catch (e) { slot.innerHTML = ''; }
}


// pt.604 — Shared mobile numbers: active staff records carrying the same number (one phone used to get one message per record).
// One action: switch off the duplicate record (soft — Enable it again from the list). Super Admin / 007 / admins / HR.
function _empCanSharedMobiles() {
  const u = currentUser || {};
  return String(u.employee_id || '') === '007' || ['superadmin', 'hr'].includes(String(u.role || '').toLowerCase()) || u.is_admin === true;
}
async function _loadSharedMobiles() {
  const slot = document.getElementById('emp-shared-mobiles-slot');
  if (!slot) return;
  const mode = window._shmMode === 'all' ? 'all' : 'messages';
  try {
    const r = await fetch(API + '/shared-mobiles?mode=' + mode + '&_t=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) { slot.innerHTML = ''; return; }
    const d = await r.json();
    const groups = d.groups || [];
    const open = !!window._shmOpen;
    const bad = groups.length > 0;
    let h = '<div class="card" data-testid="emp-shared-mobiles-panel" style="border:1px solid ' + (bad ? '#FBCFE8' : '#A7F3D0') + ';background:' + (bad ? '#FDF2F8' : '#ECFDF5') + ';margin-bottom:12px;padding:10px 14px">';
    h += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">';
    h += '<button data-testid="emp-shared-mobiles-toggle" onclick="window._shmOpen=!window._shmOpen;_loadSharedMobiles()" style="background:none;border:none;cursor:pointer;color:' + (bad ? '#9D174D' : '#065F46') + ';font-weight:700;font-size:13px;padding:0;display:flex;align-items:center;gap:8px"><i class="fas fa-mobile-screen"></i>Shared mobile numbers — <span data-testid="emp-shared-mobiles-count">' + (bad ? groups.length + ' number' + (groups.length === 1 ? '' : 's') + ' on ' + d.records + ' staff records' : 'no number is on two active staff records') + ((d.switched_off || []).length ? ' · ' + d.switched_off.length + ' switched off here' : '') + '</span><i class="fas fa-chevron-' + (open ? 'up' : 'down') + '" style="font-size:11px"></i></button>';
    h += '<span style="display:inline-flex;border:1px solid #F0D4DB;border-radius:14px;overflow:hidden;font-size:11px">'
      + '<button data-testid="emp-shared-mobiles-mode-messages" onclick="window._shmMode=\'messages\';window._shmOpen=true;_loadSharedMobiles()" style="border:none;padding:4px 10px;cursor:pointer;' + (mode === 'messages' ? 'background:#9D174D;color:#fff' : 'background:#fff;color:#9D174D') + '">Number messages go to</button>'
      + '<button data-testid="emp-shared-mobiles-mode-all" onclick="window._shmMode=\'all\';window._shmOpen=true;_loadSharedMobiles()" style="border:none;padding:4px 10px;cursor:pointer;' + (mode === 'all' ? 'background:#9D174D;color:#fff' : 'background:#fff;color:#9D174D') + '">Every phone field</button></span>';
    h += '<span style="font-size:12px;color:#6B7280;flex:1">WhatsApp now goes once per number, but each record still gets its own bell. If a record is a duplicate, switch it off — nothing is deleted and “Enable again” below brings it back.</span>';
    h += '</div>';
    const off = d.switched_off || [];
    if (open && !bad) h += '<div style="margin-top:8px;font-size:12px;color:#065F46" data-testid="emp-shared-mobiles-empty">No mobile number is on two active staff records.</div>';
    if (open && bad) {
      h += '<table style="width:100%;margin-top:10px;font-size:12px;background:#fff;border-radius:6px"><tr><th style="text-align:left">Mobile</th><th style="text-align:left">Staff record</th><th style="text-align:left">Field</th><th style="text-align:left">Last on the app</th><th></th></tr>';
      groups.forEach(function (g, gi) {
        g.people.forEach(function (p, i) {
          const tid = _empEsc(p.employee_id) + '-' + gi;
          h += '<tr data-testid="emp-shared-row-' + tid + '" style="' + (i === 0 ? 'border-top:2px solid #FBCFE8' : '') + '">';
          h += '<td>' + (i === 0 ? '<b data-testid="emp-shared-number-' + gi + '">' + _empEsc(g.number) + '</b><div style="color:#9D174D;font-size:11px">' + g.count + ' records</div>' : '') + '</td>';
          h += '<td><b>' + _empEsc(p.name) + '</b> <span style="color:#6B7280">(' + _empEsc(p.employee_id) + ')</span><div style="color:#6B7280;font-size:11px">' + [p.role, p.designation, p.department, p.branch].filter(Boolean).map(_empEsc).join(' · ') + '</div></td>';
          h += '<td>' + _empEsc(p.field) + (mode === 'all' && p.used_for_messages ? ' <span style="background:#DCFCE7;color:#166534;border-radius:8px;padding:1px 6px;font-size:10px;font-weight:700">messages</span>' : '') + '</td>';
          h += '<td style="color:#6B7280">' + (p.last_seen ? _empEsc(String(p.last_seen).slice(0, 10).split('-').reverse().join('/')) : 'never') + '</td>';
          h += '<td style="text-align:right;white-space:nowrap">' + (p.locked ? '<span style="color:#9CA3AF;font-size:11px" data-testid="emp-shared-locked-' + tid + '">' + _empEsc(p.locked) + '</span>'
            : '<button class="btn" data-testid="emp-shared-switch-off-' + tid + '" onclick="_switchOffShared(\'' + _empEsc(p.employee_id) + '\',\'' + _empEsc(g.number) + '\',\'' + _empEsc(p.name).replace(/\'/g, '') + '\')" style="background:#F97316;color:#fff;padding:4px 10px;font-size:11px;border-radius:14px"><i class="fas fa-power-off" style="margin-right:4px"></i>Switch off</button>') + '</td></tr>';
        });
      });
      h += '</table>';
    }
    if (open && off.length) {
      h += '<div data-testid="emp-shared-off-list" style="margin-top:10px;font-size:12px"><b style="color:#9A3412">Switched off here (' + off.length + ')</b>';
      off.forEach(function (o) {
        h += '<div data-testid="emp-shared-off-' + _empEsc(o.employee_id) + '" style="display:flex;align-items:center;gap:8px;background:#fff;border-radius:6px;padding:6px 8px;margin-top:4px"><span style="flex:1"><b>' + _empEsc(o.name) + '</b> <span style="color:#6B7280">(' + _empEsc(o.employee_id) + ') · ' + _empEsc(String(o.at || '').slice(0, 10).split('-').reverse().join('/')) + (o.by ? ' by ' + _empEsc(o.by) : '') + (o.reason ? ' · ' + _empEsc(o.reason) : '') + '</span></span>'
          + '<button class="btn btn-success" data-testid="emp-shared-enable-' + _empEsc(o.employee_id) + '" onclick="_enableShared(\'' + _empEsc(o.employee_id) + '\',\'' + _empEsc(o.name).replace(/\'/g, '') + '\')" style="padding:4px 10px;font-size:11px;border-radius:14px">Enable again</button></div>';
      });
      h += '</div>';
    }
    h += '</div>';
    slot.innerHTML = h;
  } catch (e) { slot.innerHTML = ''; }
}
async function _enableShared(eid, name) {
  if (!confirm('Enable ' + name + ' (' + eid + ') again? They can sign in and get messages again.')) return;
  try {
    const r = await fetch(API + '/shared-mobiles/enable', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid }) });
    const d = await r.json().catch(function () { return {}; });
    if (!r.ok) { alert(d.detail || 'Could not enable'); return; }
    if (typeof showToast === 'function') showToast(d.message, 'success'); else alert(d.message);
    window._shmOpen = true;
    navigate('users');
  } catch (e) { alert('Error: ' + e.message); }
}
async function _switchOffShared(eid, number, name) {
  const reason = prompt('Switch off ' + name + ' (' + eid + ')?\nThey will not be able to sign in or get messages. Nothing is deleted — “Enable again” in this panel brings them back.\n\nReason (optional):', 'Duplicate record — shares ' + number);
  if (reason === null) return;
  try {
    const r = await fetch(API + '/shared-mobiles/switch-off', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ employee_id: eid, number: number, reason: reason }) });
    const d = await r.json().catch(function () { return {}; });
    if (!r.ok) { alert(d.detail || 'Could not switch off'); return; }
    if (typeof showToast === 'function') showToast(d.message, 'success'); else alert(d.message);
    window._shmOpen = true;
    navigate('users');
  } catch (e) { alert('Error: ' + e.message); }
}


// ===== pt.592 — Special allowance · Gross total · Upload salaries (Excel) =====
var SAL_FIELDS = ['basic_salary', 'housing_allowance', 'transport_allowance', 'food_allowance', 'phone_allowance', 'other_allowances', 'special_allowance'];
function _empOther(u) { return u.other_allowances != null ? u.other_allowances : u.other_allowance; }   // legacy field only when the new one was never set
function _empGross(u) {
  return SAL_FIELDS.reduce(function (t, f) { var v = f === 'other_allowances' ? _empOther(u) : u[f]; return t + (parseFloat(v) || 0); }, 0);
}
function _empGrossLive(prefix) {
  var t = SAL_FIELDS.reduce(function (acc, f) { var el = document.getElementById(prefix + '-' + f); return acc + (el ? (parseFloat(el.value) || 0) : 0); }, 0);
  var out = document.getElementById(prefix + '-gross-total'); if (out) out.value = t.toLocaleString();
}
function _salEsc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
function _salUpOpen() {
  var old = document.getElementById('sal-up-modal'); if (old) old.remove();
  var m = document.createElement('div');
  m.id = 'sal-up-modal'; m.setAttribute('data-testid', 'salary-upload-modal');
  m.style.cssText = 'position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:9999;display:flex;align-items:flex-start;justify-content:center;padding:40px 16px;overflow:auto';
  m.innerHTML = '<div style="background:#fff;border-radius:14px;max-width:1000px;width:100%;padding:22px">'
    + '<div style="display:flex;justify-content:space-between;align-items:center"><h3 style="margin:0;color:#0F766E">Upload salaries</h3><button class="btn" onclick="document.getElementById(\'sal-up-modal\').remove()" data-testid="salary-upload-close" style="font-size:12px">Close</button></div>'
    + '<p style="font-size:12.5px;color:#555;margin:8px 0 14px">Excel or CSV with an <b>Employee Id</b> column and any of: Basic, HRA, Transportation Allowance, Food, Phone, Other Allowance, Special Allowance, Gross Pay. The Salary Sheet export works too. You see every change first — nothing is saved until you press Apply. Blank cells keep the current value; the Gross Total is worked out from the parts.</p>'
    + '<input type="file" id="sal-up-file" accept=".xlsx,.csv" data-testid="salary-upload-file" onchange="_salUpPreview()">'
    + '<div id="sal-up-out" data-testid="salary-upload-result" style="margin-top:14px"></div></div>';
  document.body.appendChild(m);
}
async function _salUpSend(apply) {
  var f = document.getElementById('sal-up-file').files[0]; if (!f) return null;
  var fd = new FormData(); fd.append('file', f);
  var r = await fetch(API + '/employees/salary-upload' + (apply ? '?apply=true' : ''), {method: 'POST', body: fd});
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.detail || 'Upload failed');
  return d;
}
function _salMoney(v) { return v == null || v === '' ? '—' : Number(v).toLocaleString(); }
async function _salUpPreview() {
  var out = document.getElementById('sal-up-out');
  out.innerHTML = '<p style="color:#666">Reading the file…</p>';
  try {
    var d = await _salUpSend(false); if (!d) return;
    var s = d.summary;
    var h = '<div data-testid="salary-upload-summary" style="display:flex;gap:10px;flex-wrap:wrap;font-size:13px;margin-bottom:10px">'
      + '<span style="background:#ECFDF5;color:#047857;padding:4px 10px;border-radius:8px"><b>' + s.change + '</b> will change</span>'
      + '<span style="background:#F1F5F9;padding:4px 10px;border-radius:8px"><b>' + s.same + '</b> already the same</span>'
      + (s.not_found ? '<span style="background:#FEF2F2;color:#B91C1C;padding:4px 10px;border-radius:8px"><b>' + s.not_found + '</b> ID not found</span>' : '')
      + (s.error ? '<span style="background:#FEF2F2;color:#B91C1C;padding:4px 10px;border-radius:8px"><b>' + s.error + '</b> skipped</span>' : '')
      + (s.warnings ? '<span style="background:#FFFBEB;color:#B45309;padding:4px 10px;border-radius:8px"><b>' + s.warnings + '</b> to check</span>' : '')
      + '<span style="color:#666">Columns read: ' + _salEsc(d.columns.join(', ')) + '</span></div>';
    if (s.change) h += '<button class="btn" onclick="_salUpApply()" data-testid="salary-upload-apply" style="background:#0F766E;color:#fff;margin-bottom:10px">Apply ' + s.change + ' change' + (s.change === 1 ? '' : 's') + '</button>';
    var order = {not_found: 0, error: 0, skip: 0, change: 1, same: 2};
    var rows = d.rows.slice().sort(function (a, b) { return (order[a.status] - order[b.status]) || (b.issues.length - a.issues.length); });
    h += '<div style="max-height:52vh;overflow:auto;border:1px solid #E5E7EB;border-radius:10px"><table style="width:100%;font-size:12px;border-collapse:collapse"><thead style="position:sticky;top:0;background:#F8FAFC"><tr>'
      + ['ID', 'Name', 'What changes', 'Gross now', 'Gross new', 'Check'].map(function (t) { return '<th style="text-align:left;padding:6px 8px;border-bottom:1px solid #E5E7EB">' + t + '</th>'; }).join('') + '</tr></thead><tbody>';
    var LBL = {basic_salary: 'Basic', housing_allowance: 'HRA', transport_allowance: 'Transport', food_allowance: 'Food', phone_allowance: 'Phone', other_allowances: 'Other', special_allowance: 'Special', gross_salary: 'Gross'};
    rows.forEach(function (r) {
      var ch = r.changes ? Object.keys(r.changes).map(function (k) { return LBL[k] + ' ' + _salMoney(r.changes[k][0]) + ' → <b>' + _salMoney(r.changes[k][1]) + '</b>'; }).join(' · ') : '';
      var bg = r.status === 'not_found' || r.status === 'error' || r.status === 'skip' ? '#FEF2F2' : r.issues.length ? '#FFFBEB' : '';
      h += '<tr data-testid="salary-upload-row-' + _salEsc(r.employee_id) + '" style="background:' + bg + '"><td style="padding:5px 8px;border-bottom:1px solid #F1F5F9">' + _salEsc(r.employee_id) + '</td>'
        + '<td style="padding:5px 8px;border-bottom:1px solid #F1F5F9">' + _salEsc(r.name || r.file_name) + '</td>'
        + '<td style="padding:5px 8px;border-bottom:1px solid #F1F5F9">' + (r.status === 'same' ? '<span style="color:#94A3B8">no change</span>' : ch) + '</td>'
        + '<td style="padding:5px 8px;border-bottom:1px solid #F1F5F9">' + _salMoney(r.gross_old) + '</td>'
        + '<td style="padding:5px 8px;border-bottom:1px solid #F1F5F9;font-weight:700">' + _salMoney(r.gross_new) + '</td>'
        + '<td style="padding:5px 8px;border-bottom:1px solid #F1F5F9;color:#B45309">' + _salEsc(r.issues.join(' · ')) + '</td></tr>';
    });
    out.innerHTML = h + '</tbody></table></div>';
  } catch (e) { out.innerHTML = '<p data-testid="salary-upload-error" style="color:#B91C1C">' + _salEsc(e.message) + '</p>'; }
}
async function _salUpApply() {
  if (!confirm('Save the new salaries? A before / after copy is kept for every employee.')) return;
  var out = document.getElementById('sal-up-out');
  try {
    var d = await _salUpSend(true);
    out.innerHTML = '<p data-testid="salary-upload-done" style="color:#047857;font-weight:700">' + _salEsc(d.message) + '</p>';
    if (typeof showToast === 'function') showToast(d.message, 'success');
    if (typeof loadUsers === 'function') loadUsers();
  } catch (e) { out.innerHTML = '<p data-testid="salary-upload-error" style="color:#B91C1C">' + _salEsc(e.message) + '</p>'; }
}
