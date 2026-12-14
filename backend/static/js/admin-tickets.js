// ========== TICKET CATEGORIES MANAGEMENT ==========
async function renderTicketCategoriesMgmt(c) {
  c.innerHTML = '<div class="card"><h3>Loading Ticket Categories...</h3></div>';
  try {
    const res = await fetch(API+'/ticket-categories-all');
    const categories = await res.json();
    let html = '<div class="card"><h3 style="color:#C04365;margin:0 0 8px">Ticket Categories Management</h3>';
    html += '<p style="color:#666;margin-bottom:16px">Add, edit, or deactivate ticket categories and their issue types. Changes apply immediately to the mobile app.</p>';
    html += '<button class="btn btn-primary" onclick="showAddCategoryForm()" style="margin-bottom:20px">+ Add New Category</button>';
    html += '<div id="add-category-form-area"></div>';
    html += '<div id="categories-list">';
    
    for (const cat of categories) {
      const active = cat.is_active !== false;
      const typeCount = (cat.types||[]).length;
      html += '<div class="card" style="margin:12px 0;border-left:4px solid '+(active?cat.color:'#ccc')+';opacity:'+(active?'1':'0.6')+'">';
      html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">';
      html += '<div><strong style="font-size:16px;color:'+(active?cat.color:'#999')+'">'+cat.name+'</strong>';
      html += ' <span style="color:#888;font-size:12px">('+cat.category_id+')</span>';
      if(!active) html += ' <span style="background:#EF4444;color:#fff;padding:2px 8px;border-radius:4px;font-size:11px;margin-left:8px">INACTIVE</span>';
      html += '</div>';
      html += '<div style="display:flex;gap:8px">';
      // pt.584 — the ID is passed safely (an old ID 'new_sim_card/e_sim' broke Edit / Delete); no tickets yet → real Delete, else Deactivate
      const cid = _catArg(cat.category_id), n = cat.ticket_count || 0, tid = String(cat.category_id).replace(/[^a-z0-9_]+/gi, '-');
      html += '<button class="btn" style="background:#3B82F6;color:#fff;padding:4px 12px;font-size:12px" data-testid="tcat-edit-'+tid+'" onclick="editCategory('+cid+')">Edit</button>';
      if(active && n > 0) html += '<button class="btn" style="background:#EF4444;color:#fff;padding:4px 12px;font-size:12px" data-testid="tcat-deactivate-'+tid+'" title="'+n+' ticket(s) use it — it is hidden, not deleted" onclick="deactivateCategory('+cid+')">Deactivate</button>';
      if(!active) html += '<button class="btn" style="background:#10B981;color:#fff;padding:4px 12px;font-size:12px" data-testid="tcat-reactivate-'+tid+'" onclick="reactivateCategory('+cid+')">Reactivate</button>';
      if(n === 0) html += '<button class="btn" style="background:#991B1B;color:#fff;padding:4px 12px;font-size:12px" data-testid="tcat-delete-'+tid+'" title="No ticket uses it — removed for good" onclick="deleteCategory('+cid+')">Delete</button>';
      html += '</div></div>';
      html += '<div style="color:#666;font-size:13px;margin-bottom:8px">'+cat.description+'</div>';
      html += '<div style="color:#888;font-size:12px">Routes to: <strong>'+cat.routes_to+'</strong> | Icon: '+cat.icon+' | '+typeCount+' issue types | '+(cat.ticket_count||0)+' ticket(s)</div>';
      
      // Show types in a compact table
      if(typeCount > 0) {
        html += '<details style="margin-top:8px"><summary style="cursor:pointer;color:#C04365;font-size:13px">View Issue Types ('+typeCount+')</summary>';
        html += '<table style="width:100%;margin-top:8px;font-size:12px;border-collapse:collapse"><tr style="background:#f9f9f9"><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Code</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Name</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Priority</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">SLA (hrs)</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Goes to</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Backup</th><th style="padding:6px;text-align:left;border-bottom:1px solid #eee">Backup after</th></tr>';
        for(const t of cat.types) {
          const pColor = {critical:'#EF4444',high:'#F97316',medium:'#EAB308',low:'#3B82F6'}[t.priority]||'#666';
          html += '<tr><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.code+'</td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.name+'</td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0"><span style="color:'+pColor+';font-weight:600">'+t.priority+'</span></td><td style="padding:4px 6px;border-bottom:1px solid #f0f0f0">'+t.sla_hours+'</td>'
            + '<td style="padding:4px 6px;border-bottom:1px solid #f0f0f0" data-testid="tt-view-handler-'+_attr(t.code)+'">'+(t.handler ? '<b>'+_attr(t.handler.name)+'</b>' : '<span style="color:#9CA3AF">Level 1</span>')+'</td>'
            + '<td style="padding:4px 6px;border-bottom:1px solid #f0f0f0" data-testid="tt-view-backup-'+_attr(t.code)+'">'+(t.backup ? _attr(t.backup.name) : '<span style="color:#9CA3AF">—</span>')+'</td>'
            + '<td style="padding:4px 6px;border-bottom:1px solid #f0f0f0" data-testid="tt-view-hours-'+_attr(t.code)+'">'+(t.backup ? (t.backup_hours || t.sla_hours)+' h'+(t.backup_hours ? '' : ' <span style="color:#9CA3AF">(SLA)</span>') : '<span style="color:#9CA3AF">—</span>')+'</td></tr>';
        }
        html += '</table></details>';
      }
      html += '</div>';
    }
    html += '</div></div>';
    c.innerHTML = html;
  } catch(e) { c.innerHTML = '<div class="card" style="color:red">Error loading categories: '+e.message+'</div>'; }
}

window._editCatData = null;
const _catArg = (id) => _attr(JSON.stringify(String(id)));   // a JS string literal, safe inside onclick="…"
const _attr = (v) => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
const _catUrl = (id) => API + '/ticket-categories/' + String(id).split('/').map(encodeURIComponent).join('/');

async function deleteCategory(catId) {
  if(!confirm('Delete this category for good? No ticket uses it.')) return;
  try {
    const res = await fetch(_catUrl(catId), {method:'DELETE'});
    const data = await res.json().catch(() => ({}));
    if(res.ok) { alert(data.message || 'Deleted'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||res.statusText||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

function showAddCategoryForm() {
  _ttPeople().catch(() => {});
  const area = document.getElementById('add-category-form-area');
  area.innerHTML = '<div class="card" style="border:2px solid #C04365;margin-bottom:16px">'+
    '<h4 style="color:#C04365;margin:0 0 12px">Add New Category</h4>'+
    '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'+
    '<div class="form-group"><label>Category ID (lowercase, underscores)</label><input type="text" id="new-cat-id" placeholder="e.g. security" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Display Name</label><input type="text" id="new-cat-name" placeholder="e.g. Security" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Icon (Ionicons name)</label><input type="text" id="new-cat-icon" value="help-circle-outline" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Color (hex)</label><input type="color" id="new-cat-color" value="#607D8B" style="width:60px;height:36px;border:none;cursor:pointer"></div>'+
    '<div class="form-group" style="grid-column:1/3"><label>Description</label><input type="text" id="new-cat-desc" placeholder="Brief description" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '<div class="form-group"><label>Routes To (department)</label><input type="text" id="new-cat-routes" value="general" style="width:100%;padding:8px;border:1px solid #F0D4DB;border-radius:6px"></div>'+
    '</div>'+
    '<h4 style="margin:16px 0 8px">Issue Types</h4>'+ _ttHead('new-cat-types') +
    '<div id="new-cat-types"></div>'+
    '<button class="btn" style="background:#3B82F6;color:#fff;margin:8px 4px 0 0" onclick="addTypeRow(\'new-cat-types\')">+ Add Issue Type</button>'+
    '<div style="text-align:right;margin-top:16px">'+
    '<button class="btn btn-outline" onclick="document.getElementById(\'add-category-form-area\').innerHTML=\'\'">Cancel</button> '+
    '<button class="btn btn-primary" onclick="saveNewCategory()">Save Category</button>'+
    '</div></div>';
}

// pt.638 — a person per issue type: 'Goes to' gets new tickets of the line instead of the category's Level 1, 'Backup' gets the ticket when the first person has not started it in time
const _TT_ROW = 'display:grid;grid-template-columns:20px 78px minmax(140px,1fr) 96px 54px minmax(170px,1fr) minmax(170px,1fr) 74px 34px;gap:8px;margin-bottom:6px;align-items:center';
let _ttUsers = null;
async function _ttPeople() {
  if (_ttUsers) return _ttUsers;
  const r = await fetch(API + '/users?light=true');
  _ttUsers = (await r.json()).filter(u => u.is_active !== false).sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  let dl = document.getElementById('tt-people');
  if (!dl) { dl = document.createElement('datalist'); dl.id = 'tt-people'; document.body.appendChild(dl); }
  dl.innerHTML = _ttUsers.map(u => '<option value="' + _attr(u.employee_id + ' - ' + (u.name || '')) + '"></option>').join('');
  return _ttUsers;
}
function _ttHead(box) {
  const th = (t) => '<span style="font-size:11px;font-weight:700;color:#6B7280">' + t + '</span>';
  const pick = (cls, ph, tid) => '<input type="text" list="tt-people" class="' + cls + '" placeholder="' + ph + '" autocomplete="off" data-keep-case data-testid="' + tid + '" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:170px;flex:1">';
  return '<p style="font-size:12.5px;color:#334155;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:8px;padding:9px 12px;margin:0 0 10px;line-height:1.5" data-testid="tt-rule">'
    + '<b>Goes to</b> — the person who gets new tickets of that line (empty = the department\'s Level 1 in Ticket Routing). '
    + '<b>Backup</b> — gets the ticket when the first person has done nothing on it within <b>Backup after</b> hours (empty = the line\'s SLA hours); Level 2 and Level 3 follow after the backup. '
    + 'While a person is on approved leave, their new tickets go straight to the backup (no backup, or the backup is away too → Level 1). '
    + 'Tickets that are already open stay with whoever has them and keep the hours they were raised with. Payment-mode corrections keep their fixed owner (no backup).</p>'
    // pt.639 — the same person / backup / hours on several lines in one go
    + '<div id="' + box + '-bulk" data-testid="tt-bulk" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:9px 12px;margin:0 0 10px">'
    + '<span style="font-size:12.5px;font-weight:700;color:#334155;flex-basis:100%">Several lines at once — tick the lines below, fill what should change, then Apply (an empty box changes nothing):</span>'
    + pick('bulk-handler', 'Goes to…', 'tt-bulk-handler') + pick('bulk-backup', 'Backup…', 'tt-bulk-backup')
    + '<input type="number" class="bulk-hours" min="0.5" step="0.5" placeholder="Backup after (h)" data-testid="tt-bulk-hours" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;width:130px">'
    + '<button type="button" class="btn btn-primary" data-testid="tt-bulk-apply" onclick="_ttBulk(\'' + box + '\', false)" style="padding:6px 14px;font-size:12px">Apply to ticked lines</button>'
    + '<button type="button" class="btn" data-testid="tt-bulk-clear" onclick="_ttBulk(\'' + box + '\', true)" style="padding:6px 14px;font-size:12px;background:#E5E7EB;color:#111">Empty the ticked lines</button>'
    + '<span id="' + box + '-bulk-msg" data-testid="tt-bulk-msg" style="font-size:12px;color:#065F46;flex-basis:100%"></span></div>'
    + '<div style="' + _TT_ROW + ';margin-bottom:4px" data-testid="tt-head"><input type="checkbox" title="Tick all lines" data-testid="tt-tick-all" onchange="document.querySelectorAll(\'#' + box + ' .type-tick\').forEach(x => x.checked = this.checked)">'
    + th('Code') + th('Issue') + th('Priority') + th('SLA (h)') + th('Goes to') + th('Backup') + th('Backup after (h)') + '<span></span></div>';
}
// pt.639 — fills (or empties) 'Goes to' / 'Backup' / 'Backup after' on every ticked line; nothing is saved until Save
function _ttBulk(box, empty) {
  const bar = document.getElementById(box + '-bulk'), msg = document.getElementById(box + '-bulk-msg');
  const rows = [...document.getElementById(box).children].filter(r => r.querySelector('.type-tick')?.checked);
  const val = (cls) => (bar.querySelector(cls).value || '').trim();
  msg.style.color = '#B91C1C';
  if (!rows.length) { msg.textContent = 'Tick at least one line first.'; return; }
  const h = val('.bulk-handler'), b = val('.bulk-backup'), hrs = val('.bulk-hours');
  if (!empty && !h && !b && !hrs) { msg.textContent = 'Fill "Goes to", "Backup" or "Backup after" first.'; return; }
  try { if (!empty) { _ttId(bar.querySelector('.bulk-handler'), '"Goes to" person', 'Several lines'); _ttId(bar.querySelector('.bulk-backup'), 'backup', 'Several lines'); } }
  catch (e) { msg.textContent = e.message; return; }
  rows.forEach(r => {
    if (empty || h) r.querySelector('.type-handler').value = empty ? '' : h;
    if (empty || b) r.querySelector('.type-backup').value = empty ? '' : b;
    if (empty || hrs) r.querySelector('.type-bhours').value = empty ? '' : hrs;
  });
  msg.style.color = '#065F46';
  msg.textContent = (empty ? 'Emptied ' : 'Filled ') + rows.length + ' line' + (rows.length === 1 ? '' : 's') + ' — press Save to keep it.';
}
function _ttPick(cls, person, code) {
  const v = person && person.employee_id ? person.employee_id + ' - ' + (person.name || '') : '';
  return '<input type="text" list="tt-people" class="' + cls + '" value="' + _attr(v) + '" placeholder="' + (cls === 'type-handler' ? 'Level 1' : 'No backup') + '" autocomplete="off" data-keep-case title="' + _attr(v) + '" data-testid="tt-' + (cls === 'type-handler' ? 'handler' : 'backup') + '-' + _attr(code || 'new') + '" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:0">';
}
function _ttRow(t) {
  t = t || {};
  const sel = (p) => t.priority === p || (!t.priority && p === 'medium') ? ' selected' : '';
  const row = document.createElement('div');
  row.style.cssText = _TT_ROW;
  row.setAttribute('data-testid', 'tt-row-' + (t.code || 'new'));
  row.innerHTML = '<input type="checkbox" class="type-tick" data-testid="tt-tick-' + _attr(t.code || 'new') + '">'+
    '<input type="text" class="type-code" placeholder="Code" value="' + _attr(t.code) + '" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:0">'+
    '<input type="text" class="type-name" placeholder="Issue name" value="' + _attr(t.name) + '" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:0">'+
    '<select class="type-priority" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px"><option value="critical"' + sel('critical') + '>Critical</option><option value="high"' + sel('high') + '>High</option><option value="medium"' + sel('medium') + '>Medium</option><option value="low"' + sel('low') + '>Low</option></select>'+
    '<input type="number" class="type-sla" value="' + (t.sla_hours || 24) + '" min="1" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:0">'+
    _ttPick('type-handler', t.handler, t.code) + _ttPick('type-backup', t.backup, t.code) +
    '<input type="number" class="type-bhours" value="' + (t.backup_hours || '') + '" min="0.5" step="0.5" placeholder="SLA" title="Hours until the backup gets the ticket — empty = the SLA hours of this line" data-testid="tt-hours-' + _attr(t.code || 'new') + '" style="padding:6px;border:1px solid #ddd;border-radius:4px;font-size:12px;min-width:0">'+
    '<button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:4px;cursor:pointer;padding:4px 8px">X</button>';
  return row;
}
function _ttId(input, what, code) {
  const v = (input && input.value || '').trim();
  if (!v) return '';
  const id = v.split(' - ')[0].trim().toUpperCase();
  const u = (_ttUsers || []).find(x => String(x.employee_id).toUpperCase() === id);
  if (!u) throw new Error(code + ': pick the ' + what + ' from the list — "' + v + '" is not on the staff list');
  return u.employee_id;
}

function addTypeRow(containerId) {
  document.getElementById(containerId).appendChild(_ttRow());
}

function collectTypes(containerId) {
  const container = document.getElementById(containerId);
  const types = [];
  for(const row of container.children) {
    const code = row.querySelector('.type-code')?.value?.trim();
    const name = row.querySelector('.type-name')?.value?.trim();
    const priority = row.querySelector('.type-priority')?.value;
    const sla = parseInt(row.querySelector('.type-sla')?.value)||24;
    if(!code || !name) continue;
    const handler_id = _ttId(row.querySelector('.type-handler'), '"Goes to" person', code), backup_id = _ttId(row.querySelector('.type-backup'), 'backup', code);
    if (backup_id && backup_id === handler_id) throw new Error(code + ': the backup must be a different person from "Goes to"');
    const bh = (row.querySelector('.type-bhours')?.value || '').trim();
    if (bh && !(parseFloat(bh) > 0)) throw new Error(code + ': "Backup after" must be a number of hours (empty = the SLA hours)');
    types.push({code, name, priority, sla_hours: sla, handler_id, backup_id, backup_hours: bh ? parseFloat(bh) : 0});
  }
  return types;
}

async function saveNewCategory() {
  const id = document.getElementById('new-cat-id').value.trim().toLowerCase().replace(/[^a-z0-9_]+/g,'_').replace(/^_+|_+$/g,'');   // pt.584 — letters, digits, _ only
  const name = document.getElementById('new-cat-name').value.trim();
  if(!id || !name) { alert('Category ID and Name are required'); return; }
  try {
  const body = {
    category_id: id, name,
    icon: document.getElementById('new-cat-icon').value.trim(),
    color: document.getElementById('new-cat-color').value,
    description: document.getElementById('new-cat-desc').value.trim(),
    routes_to: document.getElementById('new-cat-routes').value.trim(),
    types: collectTypes('new-cat-types')
  };
    const res = await fetch(API+'/ticket-categories',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) { alert('Category created!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function editCategory(catId) {
  try {
    await _ttPeople();
    const res = await fetch(API+'/ticket-categories-all');
    const all = await res.json();
    const cat = all.find(c=>c.category_id===catId);
    if(!cat) { alert('Category not found'); return; }
    
    const area = document.getElementById('add-category-form-area');
    area.innerHTML = '<div class="card" style="border:2px solid #3B82F6;margin-bottom:16px">'+
      '<h4 style="color:#3B82F6;margin:0 0 12px">Edit Category: '+_attr(cat.name)+'</h4>'+
      '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'+
      '<div class="form-group"><label>Display Name</label><input type="text" id="edit-cat-name" value="'+_attr(cat.name)+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group"><label>Icon</label><input type="text" id="edit-cat-icon" value="'+_attr(cat.icon)+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group"><label>Color</label><input type="color" id="edit-cat-color" value="'+_attr(cat.color)+'" style="width:60px;height:36px;border:none"></div>'+
      '<div class="form-group"><label>Routes To</label><input type="text" id="edit-cat-routes" value="'+_attr(cat.routes_to)+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '<div class="form-group" style="grid-column:1/3"><label>Description</label><input type="text" id="edit-cat-desc" value="'+_attr(cat.description)+'" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px"></div>'+
      '</div>'+
      '<h4 style="margin:16px 0 8px">Issue Types</h4>'+ _ttHead('edit-cat-types') +
      '<div id="edit-cat-types"></div>'+
      '<button class="btn" style="background:#3B82F6;color:#fff;margin:8px 4px 0 0" onclick="addTypeRow(\'edit-cat-types\')">+ Add Issue Type</button>'+
      '<div style="text-align:right;margin-top:16px">'+
      '<button class="btn btn-outline" onclick="document.getElementById(\'add-category-form-area\').innerHTML=\'\'">Cancel</button> '+
      '<button class="btn btn-primary" data-testid="tcat-save" onclick="saveEditCategory('+_catArg(catId)+')">Save Changes</button>'+
      '</div></div>';
    
    // Populate existing types
    const container = document.getElementById('edit-cat-types');
    for(const t of (cat.types||[])) container.appendChild(_ttRow(t));
  } catch(e) { alert('Error: '+e.message); }
}

async function saveEditCategory(catId) {
  try {
  const body = {
    name: document.getElementById('edit-cat-name').value.trim(),
    icon: document.getElementById('edit-cat-icon').value.trim(),
    color: document.getElementById('edit-cat-color').value,
    description: document.getElementById('edit-cat-desc').value.trim(),
    routes_to: document.getElementById('edit-cat-routes').value.trim(),
    types: collectTypes('edit-cat-types')
  };
    const res = await fetch(_catUrl(catId),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await res.json();
    if(res.ok) { alert('Category updated!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function deactivateCategory(catId) {
  if(!confirm('Deactivate this category? It will be hidden from the ticket creation form.')) return;
  try {
    const res = await fetch(_catUrl(catId),{method:'DELETE'});
    const data = await res.json();
    if(res.ok) { alert(data.message); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}

async function reactivateCategory(catId) {
  try {
    const res = await fetch(_catUrl(catId),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({is_active:true})});
    const data = await res.json();
    if(res.ok) { alert('Category reactivated!'); navigate('ticket-categories-mgmt'); }
    else alert('Error: '+(data.detail||'Failed'));
  } catch(e) { alert('Error: '+e.message); }
}


// ========== TICKET ROUTING SETTINGS ==========
// ===== pt.326 — Helpdesk engine settings (global): silence limit, working hours, escalation window, Monday digest, quick replies, reopen window =====
let _engineUsers = [];
async function renderEngineSettings(users) {
  const box = document.getElementById('engine-settings-box'); if (!box) return;
  _engineUsers = users || [];
  try {
    const res = await fetch(API+'/tickets/escalation/settings');
    if (!res.ok) throw new Error('HTTP '+res.status);
    const s = await res.json();
    const ro = !s.can_edit;
    const num = (id, val, min, max, step) => '<input type="number" id="'+id+'" value="'+val+'" min="'+min+'" max="'+max+'" step="'+(step||1)+'" '+(ro?'disabled':'')+' style="width:80px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="'+id+'">';
    const lbl = (t, inner) => '<label style="font-size:11px;color:#555;font-weight:600;display:flex;flex-direction:column;gap:4px">'+t+inner+'</label>';
    const statusOpts = (sel) => Object.entries(s.quick_reply_statuses || {}).map(([k, v]) => '<option value="'+k+'"'+(k===sel?' selected':'')+'>'+v+'</option>').join('');
    let html = '<div style="padding:14px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;margin-bottom:20px">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><strong style="color:#0F172A">⚙️ Helpdesk engine settings (all categories)</strong><span style="font-size:11px;color:#64748B">'+(s.updated_at ? 'Last saved '+_ebDT(s.updated_at)+' by '+_ebEsc(s.updated_by) : 'Defaults in use')+'</span></div>';
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:12px;align-items:flex-end">';
    html += lbl('Reply nudge after (working hours)', num('eng-nudge-hours', s.nudge_hours, 0.5, 24, 0.5));
    html += lbl('Working hours start (UAE)', num('eng-work-start', s.work_start, 0, 23));
    html += lbl('Working hours end (UAE)', num('eng-work-end', s.work_end, 1, 24));
    html += lbl('Escalation window start (UAE)', num('eng-esc-start', s.esc_start, 0, 23));
    html += lbl('Escalation window end (UAE)', num('eng-esc-end', s.esc_end, 1, 24));
    html += lbl('Store reopen window (days)', num('eng-reopen-days', s.reopen_days, 1, 14));
    html += '</div>';
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0">';
    html += '<label style="font-size:12px;color:#334155;font-weight:600;display:flex;align-items:center;gap:6px"><input type="checkbox" id="eng-digest-enabled" '+(s.digest_enabled?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-digest-enabled"> Monday Helpdesk digest (WhatsApp + in-app)</label>';
    html += lbl('Send at (hour, UAE)', num('eng-digest-hour', s.digest_hour_uae, 0, 23));
    html += '<label style="font-size:11px;color:#555;font-weight:600;display:flex;flex-direction:column;gap:4px;min-width:260px">Recipients<select id="eng-digest-recipients" multiple size="3" '+(ro?'disabled':'')+' style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px;min-width:260px" data-testid="eng-digest-recipients">'
      + _engineUsers.filter(u => u.is_active !== false).sort((a,b)=>(a.name||'').localeCompare(b.name||'')).map(u => '<option value="'+u.employee_id+'"'+((s.digest_recipient_ids||[]).includes(u.employee_id)?' selected':'')+'>'+u.employee_id+' - '+_ebEsc(u.name)+'</option>').join('')
      + '</select><span style="font-size:10.5px;color:#94A3B8;font-weight:400">Ctrl/Cmd-click to pick several · currently '+_ebEsc((s.digest_recipients||[]).map(r=>r.name).join(', ') || 'nobody')+'</span></label>';
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engDigestPreview()" data-testid="eng-digest-preview">Preview digest</button>';
    html += '<a class="btn btn-secondary" style="font-size:12px;padding:6px 12px;text-decoration:none" href="#" onclick="engDigestExcel();return false;" data-testid="eng-digest-excel">Download last week\'s Excel</a>';
    if (!ro) html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engDigestSend()" data-testid="eng-digest-send">Send digest now</button>';
    html += '</div>';
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:10px;align-items:flex-end">';
    html += '<label style="font-size:11px;color:#555;font-weight:600;display:flex;flex-direction:column;gap:4px;min-width:260px">Excel e-mail recipients (per-ticket sheet for audit)<select id="eng-digest-email-ids" multiple size="3" '+(ro?'disabled':'')+' style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px;min-width:260px" data-testid="eng-digest-email-ids">'
      + _engineUsers.filter(u => u.is_active !== false).sort((a,b)=>(a.name||'').localeCompare(b.name||'')).map(u => '<option value="'+u.employee_id+'"'+((s.digest_email_ids||[]).includes(u.employee_id)?' selected':'')+'>'+u.employee_id+' - '+_ebEsc(u.name)+'</option>').join('')
      + '</select><span style="font-size:10.5px;color:#94A3B8;font-weight:400">Uses each person\'s e-mail on file · currently '+_ebEsc((s.digest_email_recipients||[]).map(r=>r.name).join(', ') || 'nobody')+'</span></label>';
    html += '</div><div id="eng-digest-out" style="font-size:12px;color:#334155;white-space:pre-wrap;margin-top:8px"></div>';
    // pt.327 — daily plan · trend alert · confirmation nudges
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0">';
    html += '<label style="font-size:12px;color:#334155;font-weight:600;display:flex;align-items:center;gap:6px"><input type="checkbox" id="eng-plan-enabled" '+(s.daily_plan_enabled?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-plan-enabled"> Daily plan to every assignee with open tickets</label>';
    html += lbl('Send at (hour, UAE)', num('eng-plan-hour', s.daily_plan_hour_uae, 0, 23));
    html += '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap" data-testid="eng-plan-days">' + ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d, i) => '<label style="font-size:11px;color:#334155;display:flex;align-items:center;gap:3px"><input type="checkbox" class="eng-plan-day" value="'+i+'" '+((s.daily_plan_days||[]).includes(i)?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-plan-day-'+i+'">'+d+'</label>').join('') + '</div>';
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engJob(\'daily-plan\', true)" data-testid="eng-plan-preview">Preview today\'s plans</button>';
    html += '</div>';
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:12px;align-items:flex-end">';
    html += lbl('Repeat-issue alert after (reopens + follow-ups)', num('eng-trend-threshold', s.trend_threshold, 2, 20));
    html += lbl('…within (days)', num('eng-trend-window', s.trend_window_days, 7, 120));
    html += '<p style="font-size:12px;color:#6B7280;max-width:360px;margin:0">Store confirmation reminders, store-head days, fines and the auto-close are set under <b>Store Ticket Escalation → Store confirmation</b>.</p>';
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engJob(\'confirm-nudges\', true)" data-testid="eng-confirm-preview">Preview confirmation reminders</button>';
    html += '</div>';
    // pt.328 — SLA breach alerts (non-emergency) · monthly store scorecard
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0">';
    html += '<label style="font-size:12px;color:#334155;font-weight:600;display:flex;align-items:center;gap:6px"><input type="checkbox" id="eng-sla-enabled" '+(s.sla_alerts_enabled!==false?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-sla-enabled"> SLA-breach alerts for non-emergency tickets (assignee WhatsApp + app, requester app)</label>';
    html += lbl('Copy Level 2 if still open after (hours)', num('eng-sla-cc-hours', s.sla_cc_hours, 1, 168));
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engJob(\'sla\', true)" data-testid="eng-sla-preview">Preview SLA breaches</button>';
    if (!ro) html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="if(confirm(\'Send SLA-breach alerts now?\')) engJob(\'sla\', false)" data-testid="eng-sla-run">Send SLA alerts now</button>';
    html += '</div>';
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:12px;align-items:flex-end">';
    html += '<label style="font-size:12px;color:#334155;font-weight:600;display:flex;align-items:center;gap:6px"><input type="checkbox" id="eng-score-enabled" '+(s.scorecard_enabled!==false?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-score-enabled"> Monthly store scorecard → store manager + director (WhatsApp + app) · all-stores card to the digest recipients · Excel to the e-mail recipients</label>';
    html += lbl('Day of month', num('eng-score-day', s.scorecard_day, 1, 28));
    html += lbl('Send at (hour, UAE)', num('eng-score-hour', s.scorecard_hour_uae, 0, 23));
    html += '<label style="font-size:11px;color:#555;font-weight:600;display:flex;flex-direction:column;gap:4px">Month to preview / download<input type="month" id="eng-score-month" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eng-score-month"></label>';
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engScorecard(true)" data-testid="eng-score-preview">Preview scorecard</button>';
    html += '<a class="btn btn-secondary" style="font-size:12px;padding:6px 12px;text-decoration:none" href="#" onclick="engScorecardExcel();return false;" data-testid="eng-score-excel">Download Excel</a>';
    if (!ro) html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="if(confirm(\'Send the monthly scorecard to every store manager / director + the digest recipients now?\')) engScorecard(false)" data-testid="eng-score-send">Send scorecard now</button>';
    html += '<span style="font-size:10.5px;color:#94A3B8">'+(s.scorecard_last_month ? 'Last sent for '+_ebEsc(s.scorecard_last_month) : 'Not sent yet')+'</span>';
    html += '</div>';
    // pt.329 — payment-mode corrections (ITH017)
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0" data-testid="eng-pm-row">';
    html += '<div style="font-size:12px;color:#334155;font-weight:600;flex-basis:100%">💳 JewelStep payment-mode corrections — Store Head approves same-day, a Director approves older / the Store Head\'s own; one fixed IT owner; Finance copied; weekly Excel register.</div>';
    html += lbl('Fixed IT owner (employee id, blank = Level 1)', '<input id="eng-pm-owner" value="'+_ebEsc(s.pm_owner_id||'')+'" placeholder="019" style="width:110px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" '+(ro?'disabled':'')+' data-testid="eng-pm-owner">');
    html += lbl('Finance copied (ids, comma)', '<input id="eng-pm-finance" value="'+_ebEsc((s.pm_finance_ids||[]).join(', '))+'" style="width:140px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" '+(ro?'disabled':'')+' data-testid="eng-pm-finance">');
    html += lbl('Kept informed of each one (ids, comma)', '<input id="eng-pm-inform" value="'+_ebEsc((s.pm_inform_ids||[]).join(', '))+'" placeholder="081" style="width:140px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" '+(ro?'disabled':'')+' data-testid="eng-pm-inform">');
    html += lbl('Weekly register to (ids, comma)', '<input id="eng-pm-register-ids" value="'+_ebEsc((s.pm_register_ids||[]).join(', '))+'" style="width:140px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" '+(ro?'disabled':'')+' data-testid="eng-pm-register-ids">');
    html += '<label style="font-size:12px;color:#334155;font-weight:600;display:flex;align-items:center;gap:6px"><input type="checkbox" id="eng-pm-register-enabled" '+(s.pm_register_enabled!==false?'checked':'')+' '+(ro?'disabled':'')+' data-testid="eng-pm-register-enabled"> Weekly register on</label>';
    html += lbl('Register day (0 = Mon … 6 = Sun)', num('eng-pm-register-day', s.pm_register_day ?? 0, 0, 6));
    html += lbl('Register hour (UAE)', num('eng-pm-register-hour', s.pm_register_hour_uae ?? 9, 0, 23));
    html += lbl('Repeat-offender alert after (corrections by one cashier)', num('eng-pm-repeat-threshold', s.pm_repeat_threshold ?? 3, 2, 20));
    html += lbl('…within (days)', num('eng-pm-repeat-window', s.pm_repeat_window_days ?? 30, 7, 120));
    html += lbl('Payment modes (comma)', '<input id="eng-pm-modes" value="'+_ebEsc((s.pm_modes||[]).join(', '))+'" style="width:420px;max-width:100%;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" '+(ro?'disabled':'')+' data-testid="eng-pm-modes">');
    html += '<button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="engPmRegister(true)" data-testid="eng-pm-register-preview">Preview weekly register</button>';
    html += '<span style="font-size:10.5px;color:#94A3B8">'+(s.pm_register_last ? 'Register last sent '+_ebEsc(s.pm_register_last) : 'Register not sent yet')+'</span>';
    html += '</div>';
    // pt.330 — one-tap store rating
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0" data-testid="eng-rating-row">';
    html += '<div style="font-size:12px;color:#334155;font-weight:600;flex-basis:100%">⭐ Store rating — when IT marks a ticket fixed the requester gets WhatsApp star links (one tap confirms & rates); closed tickets can still be rated in the app for a while. Low ratings copy the category\'s Level 2. Averages appear on the monthly scorecard.</div>';
    html += lbl('Rating window after closing (days)', num('eng-rating-days', s.rating_days ?? 14, 1, 60));
    html += lbl('Low rating = up to (stars)', num('eng-low-rating-max', s.low_rating_max ?? 2, 1, 3));
    html += '</div>';
    // pt.595 — who gets the "Click here to approve" e-mail for a ticket
    html += '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;align-items:flex-end;padding-top:12px;border-top:1px dashed #E2E8F0" data-testid="eng-approval-mail-row">';
    html += '<div style="font-size:12px;color:#334155;font-weight:600;flex-basis:100%">✉ Approval e-mail — the "Click here to approve the ticket" e-mail (official e-mail only). Everyone always gets the app bell and the portal.</div>';
    html += lbl('Approval e-mail goes to', '<select id="eng-approval-mail" '+(ro?'disabled':'')+' style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eng-approval-mail"><option value="everyone"'+((s.approval_email_scope||'everyone')==='everyone'?' selected':'')+'>Every approver</option><option value="store_head"'+(s.approval_email_scope==='store_head'?' selected':'')+'>The store head only</option></select>');
    html += '<label style="font-size:12px;display:flex;gap:6px;align-items:center"><input type="checkbox" id="eng-head-wa" '+(s.store_head_whatsapp?'checked ':'')+(ro?'disabled ':'')+'data-testid="eng-head-wa"> Also WhatsApp the store head</label>';
    html += '</div><div id="eng-job-out" style="font-size:12px;color:#334155;white-space:pre-wrap;margin-top:8px"></div>';
    html += '<div style="margin-top:14px;padding-top:12px;border-top:1px dashed #E2E8F0"><strong style="font-size:12.5px;color:#334155">Quick replies for the IT assignee</strong><span style="font-size:11px;color:#64748B"> · one tap posts the comment, applies the action and tells the store</span>';
    html += '<div id="eng-qr-rows" style="display:flex;flex-direction:column;gap:6px;margin-top:8px">';
    (s.quick_replies||[]).forEach((q, i) => { html += '<div class="eng-qr-row" style="display:flex;gap:8px;align-items:center" data-testid="eng-qr-row-'+i+'"><input type="hidden" class="eng-qr-key" value="'+_ebEsc(q.key)+'"><input class="eng-qr-label" value="'+_ebEsc(q.label)+'" maxlength="40" '+(ro?'disabled':'')+' style="flex:1;max-width:320px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="eng-qr-label-'+i+'"><select class="eng-qr-status" '+(ro?'disabled':'')+' style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eng-qr-status-'+i+'">'+statusOpts(q.status)+'</select>'+(ro?'':'<button class="btn btn-secondary" style="font-size:11px;padding:4px 8px" onclick="this.parentElement.remove()" data-testid="eng-qr-remove-'+i+'">✕</button>')+'</div>'; });
    html += '</div>';
    if (!ro) html += '<button class="btn btn-secondary" style="font-size:12px;padding:5px 10px;margin-top:8px" onclick="engAddQr()" data-testid="eng-qr-add">+ Add quick reply</button>';
    html += '</div>';
    if (!ro) html += '<div style="margin-top:14px;display:flex;gap:10px;align-items:center"><button class="btn btn-primary" style="font-size:13px;padding:8px 18px" onclick="saveEngineSettings()" data-testid="eng-save">Save engine settings</button><span id="eng-save-out" style="font-size:12px;color:#334155"></span></div>';
    else html += '<div style="font-size:11.5px;color:#94A3B8;margin-top:10px">Read-only — only admins can change these.</div>';
    html += '</div>';
    box.innerHTML = html;
  } catch (e) { box.innerHTML = '<div style="color:#B91C1C;font-size:12px;margin-bottom:12px">Engine settings: '+_ebEsc(e.message)+'</div>'; }
}
function engAddQr() {
  const rows = document.getElementById('eng-qr-rows'); if (!rows) return;
  const i = rows.children.length;
  const sel = '<select class="eng-qr-status" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eng-qr-status-'+i+'"><option value="none">Comment only</option><option value="in_progress">Mark In Progress</option><option value="waiting_user">Waiting on store</option><option value="resolve">Resolve (store confirms)</option></select>';
  rows.insertAdjacentHTML('beforeend', '<div class="eng-qr-row" style="display:flex;gap:8px;align-items:center" data-testid="eng-qr-row-'+i+'"><input type="hidden" class="eng-qr-key" value=""><input class="eng-qr-label" placeholder="e.g. On my way to the store" maxlength="40" style="flex:1;max-width:320px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px" data-testid="eng-qr-label-'+i+'">'+sel+'<button class="btn btn-secondary" style="font-size:11px;padding:4px 8px" onclick="this.parentElement.remove()" data-testid="eng-qr-remove-'+i+'">✕</button></div>');
}
async function saveEngineSettings() {
  const out = document.getElementById('eng-save-out'); if (out) out.textContent = 'Saving…';
  const v = (id) => document.getElementById(id).value;
  const body = {
    nudge_hours: parseFloat(v('eng-nudge-hours')), work_start: parseInt(v('eng-work-start')), work_end: parseInt(v('eng-work-end')),
    esc_start: parseInt(v('eng-esc-start')), esc_end: parseInt(v('eng-esc-end')), reopen_days: parseInt(v('eng-reopen-days')),
    digest_enabled: document.getElementById('eng-digest-enabled').checked, digest_hour_uae: parseInt(v('eng-digest-hour')),
    digest_recipient_ids: Array.from(document.getElementById('eng-digest-recipients').selectedOptions).map(o => o.value),
    digest_email_ids: Array.from(document.getElementById('eng-digest-email-ids').selectedOptions).map(o => o.value),
    daily_plan_enabled: document.getElementById('eng-plan-enabled').checked, daily_plan_hour_uae: parseInt(v('eng-plan-hour')),
    daily_plan_days: Array.from(document.querySelectorAll('.eng-plan-day:checked')).map(x => parseInt(x.value)),
    trend_threshold: parseInt(v('eng-trend-threshold')), trend_window_days: parseInt(v('eng-trend-window')),
    sla_alerts_enabled: document.getElementById('eng-sla-enabled').checked, sla_cc_hours: parseFloat(v('eng-sla-cc-hours')),
    scorecard_enabled: document.getElementById('eng-score-enabled').checked, scorecard_day: parseInt(v('eng-score-day')), scorecard_hour_uae: parseInt(v('eng-score-hour')),
    pm_owner_id: v('eng-pm-owner').trim(), pm_finance_ids: v('eng-pm-finance').split(',').map(x => x.trim()).filter(Boolean), pm_inform_ids: v('eng-pm-inform').split(',').map(x => x.trim()).filter(Boolean), pm_register_ids: v('eng-pm-register-ids').split(',').map(x => x.trim()).filter(Boolean),
    pm_register_enabled: document.getElementById('eng-pm-register-enabled').checked, pm_register_day: parseInt(v('eng-pm-register-day')), pm_register_hour_uae: parseInt(v('eng-pm-register-hour')),
    pm_modes: v('eng-pm-modes').split(',').map(x => x.trim()).filter(Boolean),
    pm_repeat_threshold: parseInt(v('eng-pm-repeat-threshold')), pm_repeat_window_days: parseInt(v('eng-pm-repeat-window')),
    rating_days: parseInt(v('eng-rating-days')), low_rating_max: parseInt(v('eng-low-rating-max')),
    approval_email_scope: v('eng-approval-mail'), store_head_whatsapp: document.getElementById('eng-head-wa').checked,
    quick_replies: Array.from(document.querySelectorAll('#eng-qr-rows .eng-qr-row')).map(r => ({key: r.querySelector('.eng-qr-key').value || null, label: r.querySelector('.eng-qr-label').value, status: r.querySelector('.eng-qr-status').value})).filter(q => q.label.trim())
  };
  try {
    const res = await fetch(API+'/tickets/escalation/settings', {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    if (out) out.textContent = '✓ Saved';
    setTimeout(() => renderEngineSettings(_engineUsers), 600);
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}
async function engDigestPreview() { await _engDigest(true); }
async function engDigestExcel() {
  try {
    const res = await fetch(API+'/tickets/escalation/digest/excel');
    if (!res.ok) throw new Error('HTTP '+res.status);
    const blob = await res.blob();
    const name = ((res.headers.get('content-disposition')||'').match(/filename="([^"]+)"/)||[])[1] || 'helpdesk-digest.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { const out = document.getElementById('eng-digest-out'); if (out) out.textContent = 'Excel download failed: ' + e.message; }
}
async function engJob(job, dry) {
  const out = document.getElementById('eng-job-out'); if (out) out.textContent = 'Working…';
  try {
    const res = await fetch(API+'/tickets/escalation/'+job+'/run-now', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    if (job === 'daily-plan') out.textContent = '[' + (d.schedule||'') + ' · ' + (d.plans||[]).length + ' assignee(s)]\n' + (d.plans||[]).map(p => p.text).join('\n\n');
    else if (job === 'sla') out.textContent = '[' + (dry ? 'Preview' : 'Sent') + ' · ' + (d.rule||'') + '] ' + d.checked + ' past SLA · ' + ((d.results||[]).filter(r => r.action !== 'none').map(r => r.ticket_id + ' (' + r.store + ' · ' + r.type + ' · due ' + r.due_ddmm + ' · ' + r.hours_over + ' h over) → ' + r.action + (r.to ? ' to ' + r.to.join(', ') : '') + (r.notified ? ' → ' + r.notified.map(n => n.name || n.employee_id).join(', ') : '')).join('; ') || 'nothing to send');
    else out.textContent = '[Preview] ' + d.checked + ' waiting for confirmation · ' + (d.results||[]).filter(r => r.action !== 'none').map(r => r.ticket_id + ' → ' + r.action + (r.to ? ' (' + r.to.join(', ') + ')' : '')).join('; ') || '[Preview] nothing due';
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}
async function engScorecard(dry) {
  const out = document.getElementById('eng-job-out'); if (out) out.textContent = 'Working…';
  const month = (document.getElementById('eng-score-month')||{}).value || null;
  try {
    const res = await fetch(API+'/tickets/escalation/scorecard/run-now', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry, month})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    let txt = '[' + (dry ? 'Preview' : 'Sent') + ' · ' + (d.period||'') + (d.schedule ? ' · ' + d.schedule : '') + ']\n' + (d.all_text||'') + '\n';
    txt += '\nAll-stores card → ' + ((d.recipients||[]).join(', ') || 'nobody') + ' · Excel e-mail → ' + ((d.email_to||(d.email||{}).to||[]).join(', ') || 'nobody') + (d.email && !dry ? ' (' + (d.email.success ? 'sent' : d.email.suppressed ? 'suppressed in preview' : 'not sent: ' + (d.email.error||d.email.reason||'')) + ')' : '');
    txt += '\n\n' + (d.plans||[]).map(p => '— ' + p.store + ' → ' + ((p.to||[]).join(', ') || 'no manager/director on Branch Management') + '\n' + p.text).join('\n\n');
    if (!dry) txt += '\n\nDelivered: ' + (d.notified||[]).map(n => (n.name||n.employee_id) + ' (' + n.store + (n.whatsapp ? ' · WA ' + n.whatsapp : '') + ')').join(', ');
    out.textContent = txt;
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}
async function engPmRegister(dry) {
  const out = document.getElementById('eng-job-out'); if (out) out.textContent = 'Working…';
  try {
    const res = await fetch(API+'/payment-corrections/register/run-now', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    out.textContent = '[' + (dry ? 'Preview' : 'Sent') + ' · ' + d.period + ' → ' + (d.to||(d.email||{}).to||[]).join(', ') + ']\n' + d.summary + '\n' + (d.rows||[]).map(r => '• ' + r.ticket_id + ' · ' + r.store + ' · Inv ' + r.invoice_no + ' · AED ' + r.amount + ' · ' + r.wrong_mode + ' → ' + r.correct_mode + ' · ' + r.tier_label + ' · ' + r.status).join('\n');
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}
async function engScorecardExcel() {
  const month = (document.getElementById('eng-score-month')||{}).value || '';
  try {
    const res = await fetch(API+'/tickets/escalation/scorecard/excel'+(month ? '?month='+encodeURIComponent(month) : ''));
    if (!res.ok) throw new Error('HTTP '+res.status);
    const blob = await res.blob();
    const name = ((res.headers.get('content-disposition')||'').match(/filename="([^"]+)"/)||[])[1] || 'helpdesk-scorecard.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { const out = document.getElementById('eng-job-out'); if (out) out.textContent = 'Excel download failed: ' + e.message; }
}
async function engDigestSend() { if (!confirm('Send the weekly Helpdesk digest to the recipients now?')) return; await _engDigest(false); }
async function _engDigest(dry) {
  const out = document.getElementById('eng-digest-out'); if (out) out.textContent = 'Working…';
  try {
    const res = await fetch(API+'/tickets/escalation/digest/run-now', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    if (out) out.textContent = (dry ? '[Preview · ' + (d.schedule||'') + ' · WhatsApp to ' + (d.recipients||[]).join(', ') + ' · Excel e-mail (' + (d.excel_rows||0) + ' rows) to ' + ((d.email_to||[]).join(', ') || 'nobody') + ']\n' : '[Sent to ' + (d.notified||[]).map(n => n.name + ' (WhatsApp ' + (n.whatsapp||'off') + ')').join(', ') + (d.email ? ' · e-mail ' + (d.email.success ? 'sent' : d.email.suppressed ? 'suppressed (preview pod)' : 'failed: ' + (d.email.error||'')) + ' to ' + (d.email.to||[]).join(', ') + ' (' + (d.email.rows||0) + ' rows)' : '') + ']\n') + d.text;
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}


async function renderTicketRouting(c) {
  try {
    const [routingRes, usersRes, catsRes, loadRes] = await Promise.all([
      fetch(API+'/ticket-routing-settings'), fetch(API+'/users?light=true'), fetch(API+'/ticket-categories'), fetch(API+'/ticket-workload')
    ]);
    const routing = await routingRes.json();
    const users = await usersRes.json();
    const categories = await catsRes.json();
    const loadData = loadRes.ok ? await loadRes.json() : {departments: []};   // pt.639 — open tickets per person and issue type
    const loads = {}; (loadData.departments || []).forEach(d => { loads[d.category] = d; });
    
    const catKeys = Object.keys(categories);
    
    let html = '<div class="card"><h3>Ticket Routing & Escalation Settings</h3>';
    html += '<p style="color:#666;margin-bottom:20px">Configure who receives tickets for each category. Level 1 is pinged (WhatsApp + in-app) the moment a ticket is assigned or approved; Level 2 / Level 3 are informed automatically when the ticket is still open after the day counts below.</p>';
    html += '<div style="font-size:12.5px;color:#334155;background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;padding:10px 12px;margin-bottom:16px" data-testid="store-flow-rule">🏬 <b>Store IT / Finance / Marketing tickets</b> (incl. JewelStep stock &amp; payment corrections) follow the store approval chain (Store manager → Store director → department) and their own escalation, which replaces Level 2 / 3 below for store tickets. <a href="#" data-testid="store-flow-rule-link" onclick="navigate(\'ticket-escalation\');return false" style="color:#C04365;font-weight:700">Change them in Store Ticket Escalation →</a></div>';
    html += '<div id="engine-settings-box" data-testid="engine-settings-box"></div>';
    
    html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:20px;text-align:center">';
    html += '<div style="padding:12px;background:#DBEAFE;border-radius:8px"><strong style="color:#1D4ED8">Level 1</strong><br><span style="font-size:12px;color:#666">Immediate Assignment</span></div>';
    html += '<div style="padding:12px;background:#FEF3C7;border-radius:8px"><strong style="color:#92400E">Level 2</strong><br><span style="font-size:12px;color:#666">Escalation if unresolved</span></div>';
    html += '<div style="padding:12px;background:#FEE2E2;border-radius:8px"><strong style="color:#991B1B">Level 3</strong><br><span style="font-size:12px;color:#666">Final escalation</span></div>';
    html += '</div>';
    
    catKeys.forEach(catKey => {
      const cat = categories[catKey];
      const config = routing[catKey] || {};
      
      html += '<div style="border:1px solid #E5E7EB;border-radius:12px;padding:16px;margin-bottom:16px">';
      html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:12px"><div style="width:8px;height:8px;border-radius:50%;background:'+(cat.color||'#666')+'"></div><h4 style="margin:0;color:#333">'+cat.name+'</h4></div>';
      
      html += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">';
      
      // Helper to build searchable combobox
      function buildSearchSelect(idPrefix, level, label, labelColor, selectedEid) {
        let s = '<div style="background:#F8FAFC;padding:12px;border-radius:8px">';
        s += '<label style="font-size:12px;font-weight:600;color:'+labelColor+';display:block;margin-bottom:6px">'+label+'</label>';
        s += '<div style="position:relative" class="search-select-wrap">';
        s += '<input type="text" class="search-select-input" id="'+idPrefix+'-search" autocomplete="off" placeholder="Search employee..." onfocus="openSearchSelect(\''+idPrefix+'\')" oninput="filterSearchSelect(\''+idPrefix+'\')" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box"';
        // Pre-fill with selected name
        const selUser = selectedEid ? users.find(x=>x.employee_id===selectedEid) : null;
        if(selUser) s += ' value="'+selUser.employee_id+' - '+selUser.name+'"';
        s += '>';
        s += '<input type="hidden" id="'+idPrefix+'" value="'+(selectedEid||'')+'">';
        s += '<div id="'+idPrefix+'-list" class="search-select-list" style="display:none;position:absolute;top:100%;left:0;right:0;max-height:180px;overflow-y:auto;background:#fff;border:1px solid #ddd;border-radius:6px;z-index:50;margin-top:2px;box-shadow:0 4px 12px rgba(0,0,0,0.1)">';
        s += '<div class="ss-opt" data-value="" onclick="pickSearchSelect(\''+idPrefix+'\',\'\',\'-- Not Set --\')" style="padding:8px;cursor:pointer;font-size:12px;color:#999;border-bottom:1px solid #f0f0f0">-- Not Set --</div>';
        users.forEach(u => {
          s += '<div class="ss-opt" data-value="'+u.employee_id+'" data-search="'+u.employee_id+' '+(u.name||'').toLowerCase()+'" onclick="pickSearchSelect(\''+idPrefix+'\',\''+u.employee_id+'\',\''+u.employee_id+' - '+(u.name||'Unknown').replace(/'/g,"\\'")+'\') " style="padding:8px;cursor:pointer;font-size:12px;border-bottom:1px solid #f0f0f0">'+u.employee_id+' - '+(u.name||'Unknown')+'</div>';
        });
        s += '</div></div>';
        return s;
      }
      
      // Level 1 — pt.639: up to 4 more people who share the new tickets (the box of buildSearchSelect is closed and reopened around each)
      const more = (config.level_1_more || []).map(p => p.employee_id);
      let l1Html = buildSearchSelect('route-'+catKey+'-l1', 'l1', 'Level 1 - First Assignee', '#1D4ED8', config.level_1?.employee_id);
      l1Html += '<div data-testid="route-'+catKey+'-l1-more" style="margin-top:10px;padding-top:10px;border-top:1px dashed #CBD5E1">';
      l1Html += '<div style="font-size:11.5px;color:#475569;line-height:1.45;margin-bottom:6px"><b>More Level 1 people</b> (optional) — with two or more, new tickets are shared between them. Anyone on approved leave is skipped.</div>';
      ['b','c','d','e'].forEach((k, i) => {
        const box = buildSearchSelect('route-'+catKey+'-l1'+k, 'l1', 'Level 1 — person '+(i+2), '#1D4ED8', more[i]);
        l1Html += '<div style="margin-bottom:6px">' + box.replace('<div style="background:#F8FAFC;padding:12px;border-radius:8px">', '').replace('font-size:12px;font-weight:600;color:#1D4ED8;display:block;margin-bottom:6px', 'font-size:11px;font-weight:600;color:#64748B;display:block;margin-bottom:3px') + '</div>';
      });
      l1Html += '<label style="font-size:11px;color:#475569;font-weight:600;display:block;margin-top:8px">Who gets the next ticket</label>';
      l1Html += '<select id="route-'+catKey+'-share" data-testid="route-'+catKey+'-share" style="width:100%;padding:7px;border:1px solid #ddd;border-radius:6px;font-size:12.5px;margin-top:3px">'
        + '<option value="fewest"'+((config.share_by||'fewest')==='fewest'?' selected':'')+'>Whoever has the fewest open tickets</option>'
        + '<option value="turns"'+(config.share_by==='turns'?' selected':'')+'>Strict turns, one after another</option></select>';
      l1Html += '</div></div>';
      html += l1Html;
      
      // Level 2
      let l2Html = buildSearchSelect('route-'+catKey+'-l2', 'l2', 'Level 2 - Escalation', '#92400E', config.level_2?.employee_id);
      l2Html += '<label style="font-size:11px;color:#666;margin-top:6px;display:block">Escalate after (days):</label>';
      l2Html += '<input type="number" id="route-'+catKey+'-l2d" value="'+(config.level_2?config.level_2.escalate_after_days||3:3)+'" min="1" max="30" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
      l2Html += '</div>';
      html += l2Html;
      
      // Level 3
      let l3Html = buildSearchSelect('route-'+catKey+'-l3', 'l3', 'Level 3 - Final Escalation', '#991B1B', config.level_3?.employee_id);
      l3Html += '<label style="font-size:11px;color:#666;margin-top:6px;display:block">Escalate after (days):</label>';
      l3Html += '<input type="number" id="route-'+catKey+'-l3d" value="'+(config.level_3?config.level_3.escalate_after_days||7:7)+'" min="1" max="60" style="width:100%;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
      l3Html += '</div>';
      html += l3Html;
      
      html += '</div>';
      
      // pt.638 — issue types of this category that go to their own person (set in Ticket Categories)
      const own = (cat.types || []).filter(t => t.handler || t.backup);
      html += '<div style="margin-top:10px;font-size:12.5px;color:#334155;line-height:1.6" data-testid="route-'+catKey+'-own">' + (own.length
        ? '<b>Issue types with their own person</b> (Ticket Categories → Edit): ' + own.map(t => _ebEsc(t.name) + ' → ' + (t.handler ? '<b>' + _ebEsc(t.handler.name) + '</b>' : 'Level 1') + (t.backup ? ', backup ' + _ebEsc(t.backup.name) : '')).join(' · ')
        : '<span style="color:#6B7280">Every issue type of this category goes to Level 1. To send one issue type to another person, open Ticket Categories → Edit → “Goes to” / “Backup”.</span>') + '</div>';
      html += _routeLoad(catKey, loads[catKey]);
      // pt.324 — Emergency day counts (manager/director-flagged tickets) + how the engine behaves
      const em = config.emergency || {};
      html += '<div style="margin-top:12px;padding:12px;background:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end" data-testid="route-'+catKey+'-emergency">';
      html += '<div style="flex:1;min-width:260px"><strong style="color:#9A3412;font-size:13px">🚨 Emergency tickets</strong><div style="font-size:12px;color:#666;margin-top:4px;line-height:1.5">Managers/directors can flag a ticket as Emergency (resolve within 1 day). The escalation engine runs hourly 09:00–21:00 UAE: when a ticket is still open after the day count, the next level gets WhatsApp + in-app and the ticket is marked <b>Escalated</b> — Level 1 stays the owner. Day 1 = the day it reached Level 1.</div></div>';
      html += '<label style="font-size:11px;color:#9A3412;font-weight:600">Level 2 after (days)<br><input type="number" id="route-'+catKey+'-e2d" value="'+(em.level_2_days||1)+'" min="1" max="30" style="width:90px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px;margin-top:4px"></label>';
      html += '<label style="font-size:11px;color:#9A3412;font-weight:600">Level 3 after (days)<br><input type="number" id="route-'+catKey+'-e3d" value="'+(em.level_3_days||2)+'" min="1" max="60" style="width:90px;padding:6px;border:1px solid #ddd;border-radius:6px;font-size:13px;margin-top:4px"></label>';
      html += '</div>';
      
      html += '<button class="btn btn-primary" onclick="saveRouting(\''+catKey+'\')" style="margin-top:10px;padding:8px 20px;font-size:13px">Save '+cat.name+' Routing</button>';
      html += '</div>';
    });
    
    html += '</div>';
    c.innerHTML = html;
    renderEngineSettings(users);
    
    window.saveRouting = async function(catKey) {
      const l1 = document.getElementById('route-'+catKey+'-l1').value;
      const l2 = document.getElementById('route-'+catKey+'-l2').value;
      const l2d = parseInt(document.getElementById('route-'+catKey+'-l2d').value) || 3;
      const l3 = document.getElementById('route-'+catKey+'-l3').value;
      const l3d = parseInt(document.getElementById('route-'+catKey+'-l3d').value) || 7;
      const e2d = parseInt(document.getElementById('route-'+catKey+'-e2d').value) || 1;
      const e3d = parseInt(document.getElementById('route-'+catKey+'-e3d').value) || 2;
      
      const body = {
        category: catKey,
        level_1: l1 ? {employee_id:l1, escalate_after_days:0} : null,
        level_2: l2 ? {employee_id:l2, escalate_after_days:l2d} : null,
        level_3: l3 ? {employee_id:l3, escalate_after_days:l3d} : null,
        emergency: {level_2_days:e2d, level_3_days:e3d},
        level_1_more: ['b','c','d','e'].map(k => document.getElementById('route-'+catKey+'-l1'+k).value).filter(Boolean),
        share_by: document.getElementById('route-'+catKey+'-share').value
      };
      
      try {
        const res = await fetch(API+'/ticket-routing-settings/'+catKey, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        if(res.ok) { alert('Routing saved for '+catKey); const y = window.scrollY; await renderTicketRouting(c); window.scrollTo(0, y); }
        else { const d=await res.json(); alert('Error: '+(d.detail||'Failed')); }
      } catch(e) { alert('Error: '+e.message); }
    };
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}



// pt.639 — Ticket Routing: who holds how many open tickets of the department (per issue type) + 'Spread the load' between the Level 1 people
function _routeLoad(catKey, d) {
  if (!d) return '';
  const tid = String(catKey).replace(/[^a-z0-9_]+/gi, '-');
  let s = '<div style="margin-top:12px;border:1px solid #E2E8F0;border-radius:8px;padding:12px" data-testid="route-'+tid+'-load">';
  s += '<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:8px"><strong style="font-size:13px;color:#0F172A">Open tickets now — '+d.open+(d.unassigned ? ' <span style="color:#B91C1C;font-weight:600">('+d.unassigned+' with nobody)</span>' : '')+'</strong>';
  if (d.can_spread) s += '<button class="btn" data-testid="route-'+tid+'-spread" onclick="spreadLoad('+_catArg(catKey)+', this)" style="padding:6px 14px;font-size:12px;background:#0F766E;color:#fff">Spread the load</button>';
  s += '</div>';
  const people = (d.people || []).filter(p => p.open || p.role === 'Level 1');
  if (!people.length) s += '<div style="font-size:12.5px;color:#6B7280">No Level 1 person is set and no ticket is open.</div>';
  else {
    s += '<table style="width:100%;font-size:12.5px;border-collapse:collapse"><tr style="background:#F8FAFC;text-align:left"><th style="padding:6px">Person</th><th style="padding:6px">Open</th><th style="padding:6px">Not started</th><th style="padding:6px">By issue type</th></tr>';
    people.forEach(p => {
      s += '<tr style="border-top:1px solid #F1F5F9" data-testid="route-'+tid+'-load-'+_attr(p.employee_id)+'"><td style="padding:6px"><b>'+_ebEsc(p.name)+'</b> <span style="color:#64748B">· '+_ebEsc(p.role)+'</span>'
        + (p.away_until ? ' <span style="background:#FEF3C7;color:#92400E;font-size:11px;font-weight:700;padding:1px 7px;border-radius:6px">on leave until '+_ebEsc(p.away_until)+'</span>' : '')+'</td>'
        + '<td style="padding:6px;font-weight:700">'+p.open+'</td><td style="padding:6px">'+p.not_started+'</td>'
        + '<td style="padding:6px;color:#334155">'+((p.types || []).map(t => _ebEsc(t.name)+' × '+t.n).join(' · ') || '<span style="color:#9CA3AF">—</span>')+'</td></tr>';
    });
    s += '</table>';
  }
  return s + '<div id="route-'+tid+'-spread-out" data-testid="route-'+tid+'-spread-out" style="font-size:12.5px;margin-top:8px;line-height:1.6"></div></div>';
}
async function spreadLoad(catKey, btn) {
  const tid = String(catKey).replace(/[^a-z0-9_]+/gi, '-'), out = document.getElementById('route-'+tid+'-spread-out');
  const url = API + '/ticket-workload/' + String(catKey).split('/').map(encodeURIComponent).join('/') + '/spread';
  const line = (rows) => rows.map(r => _ebEsc(r.name)+' '+r.open).join(' · ');
  btn.disabled = true; out.style.color = '#334155'; out.textContent = 'Checking…';
  try {
    let res = await fetch(url + '?dry_run=1', {method:'POST'}), d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Failed');
    if (!d.moves.length) { out.innerHTML = '<b>'+_ebEsc(d.note)+'</b> — '+line(d.before); return; }
    const list = d.moves.map(m => m.ticket_id+': '+m.from.name+' → '+m.to.name).join('\n');
    if (!confirm('Move '+d.moves.length+' ticket(s) that nobody has started yet?\n\n'+list+'\n\nBefore: '+d.before.map(r => r.name+' '+r.open).join(', ')+'\nAfter: '+d.after.map(r => r.name+' '+r.open).join(', '))) { out.textContent = 'Nothing was moved.'; return; }
    res = await fetch(url, {method:'POST'}); d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Failed');
    out.style.color = '#065F46';
    out.innerHTML = '<b>'+_ebEsc(d.note)+'</b> — now: '+line(d.after)+'<br>'+d.moves.map(m => _ebEsc(m.ticket_id)+': '+_ebEsc(m.from.name)+' → <b>'+_ebEsc(m.to.name)+'</b>').join(' · ');
  } catch (e) { out.style.color = '#B91C1C'; out.textContent = 'Error: ' + e.message; }
  finally { btn.disabled = false; }
}

// ========== TICKETING DASHBOARD ==========
// ===== pt.325 — Escalation Board: emergency + escalated helpdesk tickets, who was informed and when, reply nudges =====
function _ebEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }
function _ebDT(iso) {
  if (!iso) return '';
  const d = new Date(iso); if (isNaN(d)) return iso;
  return d.toLocaleDateString('en-GB', {timeZone:'Asia/Dubai'}) + ' ' + d.toLocaleTimeString('en-GB', {hour:'2-digit', minute:'2-digit', timeZone:'Asia/Dubai'});
}
function _ebRow(r) {
  const chips = [];
  if (r.emergency) chips.push('<span style="background:#B91C1C;color:#fff;font-size:10px;font-weight:800;padding:2px 7px;border-radius:6px" data-testid="eb-em-'+r.ticket_id+'">'+(r.overdue ? 'EMERGENCY · OVERDUE' : 'EMERGENCY · by '+_ebEsc(r.emergency_due_ddmm))+'</span>');
  if (r.escalation_level > 1) chips.push('<span style="background:#7C2D12;color:#fff;font-size:10px;font-weight:800;padding:2px 7px;border-radius:6px" data-testid="eb-lvl-'+r.ticket_id+'">LEVEL '+r.escalation_level+'</span>');
  if ((r.silent_hours || 0) >= 4) chips.push('<span style="background:#B45309;color:#fff;font-size:10px;font-weight:800;padding:2px 7px;border-radius:6px">SILENT '+Math.floor(r.silent_hours)+' h</span>');
  if (r.sla && r.sla.breached) chips.push('<span style="background:#92400E;color:#fff;font-size:10px;font-weight:800;padding:2px 7px;border-radius:6px" data-testid="eb-sla-'+r.ticket_id+'">SLA BREACHED · '+r.sla.hours_over+' h over'+(r.sla.cc_name ? ' · '+_ebEsc(r.sla.cc_name.split(' ')[0])+' copied' : '')+'</span>');
  const informed = (r.informed || []).map(h => '<div style="font-size:12px;color:#9A3412" data-testid="eb-informed-'+r.ticket_id+'-'+h.level+'">↑ L'+h.level+' <b>'+_ebEsc(h.name)+'</b> informed '+_ebEsc(h.ddmm)+(h.via ? ' · '+_ebEsc(h.via) : '')+'</div>').join('');
  const nudges = (r.nudges || []).map(n => '<div style="font-size:12px;color:#B45309">⏰ Nudge #'+n.n+' · '+_ebEsc(n.ddmm)+' → '+_ebEsc(n.to)+'</div>').join('');
  return '<tr data-testid="eb-row-'+r.ticket_id+'" style="border-bottom:1px solid #f1f1f1;vertical-align:top'+(r.overdue ? ';background:#FEF2F2' : '')+'">'
    + '<td style="padding:10px 8px;white-space:nowrap"><b>'+_ebEsc(r.ticket_id)+'</b><div style="font-size:11px;color:#888">'+_ebEsc(r.status)+'</div></td>'
    + '<td style="padding:10px 8px"><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:4px">'+chips.join('')+'</div><div style="font-weight:600">'+_ebEsc(r.title)+'</div><div style="font-size:12px;color:#666">'+_ebEsc(r.store)+' · '+_ebEsc(r.type_name)+' · raised by '+_ebEsc(r.created_by_name)+'</div>'+(r.plan && r.plan.sentence ? '<div style="font-size:12px;color:#1D4ED8;margin-top:3px">'+_ebEsc(r.plan.sentence)+'</div>' : '')+'</td>'
    + '<td style="padding:10px 8px;white-space:nowrap">'+_ebEsc(r.assigned_to_name || '—')+(r.days_open != null ? '<div style="font-size:11px;color:#888">day '+(r.days_open+1)+'</div>' : '')+(r.last_reply_at ? '<div style="font-size:11px;color:#888">last reply '+_ebDT(r.last_reply_at)+'</div>' : '')+'</td>'
    + '<td style="padding:10px 8px">'+(informed || nudges ? informed + nudges : '<span style="font-size:12px;color:#aaa">Level 1 only</span>')+'</td>'
    + '</tr>';
}
async function renderEscalationBoard(c) {
  c.innerHTML = '<div class="card"><p>Loading escalation board…</p></div>';
  try {
    const res = await fetch(API+'/tickets/escalation/board');
    if (!res.ok) throw new Error((await res.json().catch(()=>({}))).detail || 'HTTP '+res.status);
    const d = await res.json();
    const k = d.counts || {};
    const tiles = [['Open', k.open, '#1F2937'], ['Emergency', k.emergency, '#B91C1C'], ['Overdue', k.overdue, '#7F1D1D'], ['Level 2', k.level_2, '#9A3412'], ['Level 3', k.level_3, '#7C2D12'], ['Silent 4 h+', k.silent, '#B45309'], ['SLA breached', k.sla_breached, '#92400E'], ['Closed 7 d', k.closed_7d, '#047857']];
    let html = '<div class="card"><h3 style="color:var(--primary);margin-bottom:6px">Escalation Board</h3>';
    html += '<p style="color:#666;font-size:13px;margin-bottom:14px">'+_ebEsc(d.rule)+' · as of '+_ebDT(d.as_of)+' UAE</p>';
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin-bottom:16px" data-testid="eb-tiles">';
    tiles.forEach(([l, n, col]) => { html += '<div style="background:#fff;border:1px solid '+(n ? col+'66' : '#eee')+';border-radius:10px;padding:12px;text-align:center" data-testid="eb-tile-'+l.toLowerCase().replace(/[^a-z0-9]+/g,'-')+'"><div style="font-size:22px;font-weight:800;color:'+(n ? col : '#9CA3AF')+'">'+(n||0)+'</div><div style="font-size:11px;color:#666">'+l+'</div></div>'; });
    html += '</div>';
    if (currentUser && (currentUser.is_admin || currentUser.role === 'superadmin')) {
      html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px"><button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="ebRun(\'escalation\', true)" data-testid="eb-preview-escalations">Preview escalations</button><button class="btn btn-primary" style="font-size:12px;padding:6px 12px" onclick="ebRun(\'escalation\', false)" data-testid="eb-run-escalations">Run escalation check now</button><button class="btn btn-secondary" style="font-size:12px;padding:6px 12px" onclick="ebRun(\'nudges\', true)" data-testid="eb-preview-nudges">Preview reply nudges</button><button class="btn btn-primary" style="font-size:12px;padding:6px 12px" onclick="ebRun(\'nudges\', false)" data-testid="eb-run-nudges">Send reply nudges now</button></div><div id="eb-run-result" style="font-size:12px;color:#444;margin-bottom:12px"></div>';
    }
    html += '<h4 style="margin:6px 0 8px">Open now · '+(d.tickets||[]).length+'</h4>';
    if (!(d.tickets||[]).length) html += '<p style="color:#888;font-size:13px" data-testid="eb-empty">No emergency, escalated or SLA-breached tickets open right now.</p>';
    else html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="eb-table"><thead><tr style="text-align:left;color:#666;font-size:12px"><th style="padding:6px 8px">Ticket</th><th style="padding:6px 8px">What</th><th style="padding:6px 8px">Owner</th><th style="padding:6px 8px">Who was informed · when</th></tr></thead><tbody>'+d.tickets.map(_ebRow).join('')+'</tbody></table>';
    html += '<h4 style="margin:18px 0 8px">Closed in the last 7 days · '+(d.recent_closed||[]).length+'</h4>';
    if (!(d.recent_closed||[]).length) html += '<p style="color:#888;font-size:13px">Nothing closed yet.</p>';
    else html += (d.recent_closed).map(r => '<div style="font-size:12.5px;color:#555;padding:6px 0;border-bottom:1px solid #f3f3f3" data-testid="eb-closed-'+r.ticket_id+'">✔ <b>'+_ebEsc(r.ticket_id)+'</b> · '+_ebEsc(r.title)+' · '+_ebEsc(r.assigned_to_name||'')+(r.escalation_level > 1 ? ' · reached L'+r.escalation_level : '')+(r.emergency ? ' · emergency' : '')+(r.resolved_at ? ' · resolved '+_ebDT(r.resolved_at) : '')+'</div>').join('');
    // pt.327 — repeat-issue (trend) alerts
    try {
      const tr = await fetch(API+'/tickets/escalation/trend/alerts');
      if (tr.ok) {
        const t = await tr.json();
        html += '<h4 style="margin:18px 0 4px">Repeat-issue alerts · '+(t.alerts||[]).length+'</h4><p style="color:#888;font-size:12px;margin-bottom:8px">'+_ebEsc(t.rule)+'</p>';
        if (!(t.alerts||[]).length) html += '<p style="color:#888;font-size:13px" data-testid="eb-trend-empty">No store has hit the repeat threshold.</p>';
        else html += (t.alerts).map(a => '<div style="font-size:12.5px;color:#7C2D12;padding:6px 0;border-bottom:1px solid #f3f3f3" data-testid="eb-trend-'+a.store_id+'-'+a.type_code+'">📈 <b>'+_ebEsc(a.store_id)+'</b> · '+_ebEsc(a.type_name||a.type_code)+' · '+a.count+' repeats ('+a.reopens+' reopens, '+a.follow_ups+' follow-ups) · '+_ebEsc(a.sent_ddmm)+' · told '+_ebEsc((a.notified||[]).map(n=>n.name).join(', '))+' · latest '+_ebEsc(a.trigger_ticket)+'</div>').join('');
      }
    } catch (e) { /* board still renders */ }
    html += '</div>';
    // pt.329 — store scorecard (month vs previous month) + payment-mode corrections register
    html += '<div class="card" id="eb-scorecard-card"><h3 style="color:var(--primary);margin-bottom:6px">Store scorecard · month on month</h3><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><input type="month" id="eb-score-month" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eb-score-month" onchange="ebScorecard()"><a class="btn btn-secondary" style="font-size:12px;padding:6px 12px;text-decoration:none" href="#" onclick="ebScorecardExcel();return false;" data-testid="eb-score-excel">Download Excel</a><span style="font-size:11.5px;color:#666">▲ ▼ vs the previous month · green = better, red = worse</span></div><div id="eb-scorecard"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    html += '<div class="card" id="eb-low-card" data-testid="eb-low-card"><h3 style="color:#B91C1C;margin-bottom:6px">Low ratings · last 30 days</h3><div id="eb-low"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    html += '<div class="card" id="eb-pm-card"><h3 style="color:var(--primary);margin-bottom:6px">JewelStep payment-mode corrections · register</h3><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px"><input type="month" id="eb-pm-month" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eb-pm-month" onchange="ebPayments()"><select id="eb-pm-store" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eb-pm-store" onchange="ebPayments()"><option value="">All stores</option></select><select id="eb-pm-cashier" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px;max-width:260px" data-testid="eb-pm-cashier" onchange="ebPayments()"><option value="">All cashiers</option></select><a class="btn btn-secondary" style="font-size:12px;padding:6px 12px;text-decoration:none" href="#" onclick="ebPaymentsExcel();return false;" data-testid="eb-pm-excel">Download Excel</a></div><div id="eb-pm"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    c.innerHTML = html;
    ebScorecard(); ebPayments(); ebLowRatings();
  } catch (e) {
    c.innerHTML = '<div class="card"><p style="color:#B91C1C" data-testid="eb-error">Escalation board: '+_ebEsc(e.message)+'</p></div>';
  }
}
function _ebDelta(t, unit) {
  if (!t) return '';
  const col = t.good === true ? '#047857' : t.good === false ? '#B91C1C' : '#6B7280';
  const sym = t.dir === 'up' ? '▲' : t.dir === 'down' ? '▼' : '=';
  return ' <span style="font-size:11px;font-weight:800;color:'+col+'">'+sym+(t.dir !== 'same' ? ' '+Math.abs(t.delta)+(unit||'') : '')+'</span>';
}
async function ebScorecard() {
  const out = document.getElementById('eb-scorecard'); if (!out) return;
  const month = (document.getElementById('eb-score-month')||{}).value || '';
  try {
    const res = await fetch(API+'/tickets/escalation/scorecard'+(month ? '?month='+encodeURIComponent(month) : ''));
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    const mi = document.getElementById('eb-score-month'); if (mi && !mi.value) mi.value = d.month;
    const h = (v) => v == null ? '—' : v;
    const cell = (r, k, unit, fmt) => '<td style="padding:6px 8px;white-space:nowrap">'+(fmt ? fmt(r[k]) : h(r[k]))+_ebDelta((r.trend||{})[k], unit)+'</td>';
    const row = (r, bold) => '<tr style="'+(bold ? 'font-weight:800;background:#F9FAFB' : '')+'" data-testid="eb-score-row-'+r.store_id+'"><td style="padding:6px 8px">'+_ebEsc(r.store)+'</td>'+cell(r,'raised')+cell(r,'resolved')+cell(r,'avg_res_h',' h',(v)=>v==null?'—':v+' h')+cell(r,'within_sla_pct',' pts',(v)=>v==null?'—':v+'%')+cell(r,'reopens')+'<td style="padding:6px 8px">'+r.confirmed+'/'+(r.confirmed+r.timeouts)+_ebDelta((r.trend||{}).confirm_pct,' pts')+'</td>'+cell(r,'escalations')+cell(r,'repeat_alerts')+cell(r,'open_now')+'<td style="padding:6px 8px;white-space:nowrap" data-testid="eb-score-rating-'+r.store_id+'">'+(r.avg_rating==null ? '—' : '★ '+r.avg_rating+' <span style="color:#888;font-size:11px">('+r.rated+(r.low_ratings ? ' · '+r.low_ratings+' low' : '')+')</span>')+_ebDelta((r.trend||{}).avg_rating,'')+'</td></tr>';
    let html = '<p style="font-size:12.5px;color:#444;margin-bottom:8px" data-testid="eb-score-period"><b>'+_ebEsc(d.period)+'</b> ('+_ebEsc(d.from)+' – '+_ebEsc(d.to)+') vs '+_ebEsc(d.prev_period||'—')+'</p>';
    if (!(d.stores||[]).length) html += '<p style="color:#888;font-size:13px" data-testid="eb-score-empty">No helpdesk activity in '+_ebEsc(d.period)+'.</p>';
    html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="eb-score-table"><thead><tr style="text-align:left;color:#666;font-size:11.5px"><th style="padding:6px 8px">Store</th><th style="padding:6px 8px">Raised</th><th style="padding:6px 8px">Resolved</th><th style="padding:6px 8px">Avg</th><th style="padding:6px 8px">Within SLA</th><th style="padding:6px 8px">Reopens</th><th style="padding:6px 8px">Confirmed</th><th style="padding:6px 8px">Escalations</th><th style="padding:6px 8px">Repeat alerts</th><th style="padding:6px 8px">Open now</th><th style="padding:6px 8px">Store rating</th></tr></thead><tbody>'+(d.stores||[]).map(r => row(r,false)).join('')+row(d.total,true)+'</tbody></table></div>';
    if ((d.gone_quiet||[]).length) html += '<p style="font-size:11.5px;color:#888;margin-top:6px">No tickets this month (had some last month): '+_ebEsc(d.gone_quiet.join(', '))+'</p>';
    out.innerHTML = html;
  } catch (e) { out.innerHTML = '<p style="color:#B91C1C" data-testid="eb-score-error">'+_ebEsc(e.message)+'</p>'; }
}
async function ebScorecardExcel() {
  const month = (document.getElementById('eb-score-month')||{}).value || '';
  try {
    const res = await fetch(API+'/tickets/escalation/scorecard/excel'+(month ? '?month='+encodeURIComponent(month) : ''));
    if (!res.ok) throw new Error('HTTP '+res.status);
    const blob = await res.blob(); const name = ((res.headers.get('content-disposition')||'').match(/filename="([^"]+)"/)||[])[1] || 'helpdesk-scorecard.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { alert('Excel download failed: '+e.message); }
}
function _ebPmQuery() {
  const month = (document.getElementById('eb-pm-month')||{}).value || '';
  const store = (document.getElementById('eb-pm-store')||{}).value || '';
  const cashier = (document.getElementById('eb-pm-cashier')||{}).value || '';
  const q = [];
  if (month) q.push('month='+encodeURIComponent(month)); else q.push('days=30');
  if (store) q.push('store='+encodeURIComponent(store));
  if (cashier) q.push('cashier='+encodeURIComponent(cashier));
  return '?' + q.join('&');
}
function _ebFillSelect(id, items, current) {
  const el = document.getElementById(id); if (!el) return;
  const keep = current || el.value;
  el.innerHTML = el.options[0].outerHTML + items.map(it => '<option value="'+_ebEsc(it.value)+'"'+(it.value===keep?' selected':'')+'>'+_ebEsc(it.label)+'</option>').join('');
}
async function ebPayments() {
  const out = document.getElementById('eb-pm'); if (!out) return;
  try {
    const mi = document.getElementById('eb-pm-month');
    if (mi && !mi.value) { const d = new Date(); mi.value = d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0'); }
    const res = await fetch(API+'/payment-corrections'+_ebPmQuery());
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    _ebFillSelect('eb-pm-store', (d.stores||[]).map(s => ({value:s, label:s})), (d.filters||{}).store || '');
    _ebFillSelect('eb-pm-cashier', (d.cashiers||[]).map(c => ({value:c.employee_id, label:c.name+' · '+c.count})), (d.filters||{}).cashier || '');
    let html = '<p style="font-size:12.5px;color:#444;margin-bottom:8px" data-testid="eb-pm-summary"><b>'+_ebEsc(d.label||'')+'</b> · '+d.total+' correction'+(d.total===1?'':'s')+' · AED '+Number(d.amount||0).toLocaleString(undefined,{minimumFractionDigits:2})+' · '+d.late+' late · '+d.corrected+' corrected · '+d.open+' open <span style="color:#888">· '+_ebEsc(d.register_rule||'')+(d.last_sent ? ' · last sent '+_ebEsc(d.last_sent) : '')+'</span>'+(currentUser && (currentUser.is_admin || currentUser.role === 'superadmin') ? ' · <a href="#" onclick="ebPmRegister(true);return false;" data-testid="eb-pm-register-preview">Preview weekly register</a>' : '')+'</p><div id="eb-pm-out" style="font-size:12px;color:#334155;white-space:pre-wrap;margin-bottom:8px"></div>';
    const rep = d.repeat || {};
    const offs = rep.offenders || [];
    html += '<div style="border:1px solid '+(offs.length?'#FCA5A5':'#E5E7EB')+';background:'+(offs.length?'#FEF2F2':'#F9FAFB')+';border-radius:10px;padding:10px 12px;margin-bottom:10px" data-testid="eb-pm-repeat"><div style="font-size:12.5px;font-weight:800;color:#7F1D1D">🔁 Repeat corrections · since '+_ebEsc(rep.since_ddmm||'')+'</div><div style="font-size:11.5px;color:#666;margin-bottom:6px">'+_ebEsc(rep.rule||'')+'</div>';
    if (!offs.length) html += '<div style="font-size:12.5px;color:#666" data-testid="eb-pm-repeat-empty">No cashier has reached '+(rep.threshold||'')+' corrections in the last '+(rep.window_days||'')+' days.</div>';
    else html += offs.map(o => '<div style="font-size:12.5px;color:#111;padding:6px 0;border-bottom:1px solid #FEE2E2" data-testid="eb-pm-repeat-'+_ebEsc(o.cashier_id)+'"><div style="cursor:pointer" onclick="document.getElementById(\'eb-pm-cashier\').value=\''+_ebEsc(o.cashier_id)+'\';ebPayments()" data-testid="eb-pm-repeat-open-'+_ebEsc(o.cashier_id)+'"><b>'+_ebEsc(o.cashier)+'</b> · '+_ebEsc(o.store)+' · '+o.count+' corrections · AED '+Number(o.amount||0).toLocaleString(undefined,{minimumFractionDigits:2})+(o.late ? ' · '+o.late+' late' : '')+' · last '+_ebEsc(o.last_ddmm)+' · '+(o.alerted_ddmm ? 'alerted '+_ebEsc(o.alerted_ddmm)+' → '+_ebEsc((o.alerted_to||[]).join(', ')) : 'not alerted yet')+'</div>'+_ebCoaching(o)+'</div>').join('');
    if (rep.coaching_rule) html += '<div style="font-size:11px;color:#888;margin-top:6px" data-testid="eb-pm-coaching-rule">'+_ebEsc(rep.coaching_rule)+'</div>';
    if ((rep.watch||[]).length) html += '<div style="font-size:11.5px;color:#B45309;margin-top:6px;font-weight:600" data-testid="eb-pm-repeat-watch">One away: '+_ebEsc(rep.watch.map(w => w.cashier+' ('+w.count+')').join(', '))+'</div>';
    html += '</div>';
    if (!(d.rows||[]).length) html += '<p style="color:#888;font-size:13px" data-testid="eb-pm-empty">No payment-mode corrections for this selection.</p>';
    else html += '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px" data-testid="eb-pm-table"><thead><tr style="text-align:left;color:#666;font-size:11.5px"><th style="padding:6px 8px">Ticket</th><th style="padding:6px 8px">Store</th><th style="padding:6px 8px">Cashier</th><th style="padding:6px 8px">Invoice</th><th style="padding:6px 8px">AED</th><th style="padding:6px 8px">Change</th><th style="padding:6px 8px">Tier</th><th style="padding:6px 8px">Approver</th><th style="padding:6px 8px">Corrected</th><th style="padding:6px 8px">Status</th></tr></thead><tbody>'+d.rows.map(r => '<tr data-testid="eb-pm-row-'+r.ticket_id+'"><td style="padding:6px 8px"><b>'+_ebEsc(r.ticket_id)+'</b><div style="font-size:11px;color:#666">'+_ebEsc(r.raised_ddmm)+'</div></td><td style="padding:6px 8px">'+_ebEsc(r.store)+'</td><td style="padding:6px 8px">'+_ebEsc(r.raised_by||'')+(r.repeat_alert ? '<div style="font-size:10.5px;font-weight:800;color:#fff;background:#7F1D1D;display:inline-block;padding:1px 6px;border-radius:6px;margin-top:2px" data-testid="eb-pm-row-repeat-'+r.ticket_id+'">REPEAT ×'+r.repeat_alert+'</div>' : '')+'</td><td style="padding:6px 8px">'+_ebEsc(r.invoice_no)+'<div style="font-size:11px;color:#666">'+_ebEsc(r.invoice_date_ddmm)+'</div></td><td style="padding:6px 8px;text-align:right">'+Number(r.amount||0).toLocaleString(undefined,{minimumFractionDigits:2})+'</td><td style="padding:6px 8px">'+_ebEsc(r.wrong_mode)+' → <b>'+_ebEsc(r.correct_mode)+'</b></td><td style="padding:6px 8px"><span style="font-size:10.5px;font-weight:800;padding:2px 6px;border-radius:6px;color:#fff;background:'+(r.tier==='late'?'#B91C1C':r.tier==='within_3'?'#B45309':'#047857')+'">'+_ebEsc(r.tier_label||r.tier)+'</span></td><td style="padding:6px 8px">'+_ebEsc(r.approver||'—')+(r.approved_ddmm ? '<div style="font-size:11px;color:#666">'+_ebEsc(r.approved_ddmm)+'</div>' : '<div style="font-size:11px;color:#B45309">waiting</div>')+'</td><td style="padding:6px 8px">'+(r.corrected_ddmm ? _ebEsc(r.corrected_ddmm) : '—')+'</td><td style="padding:6px 8px">'+_ebEsc(r.status)+'</td></tr>').join('')+'</tbody></table></div>';
    out.innerHTML = html;
  } catch (e) { out.innerHTML = '<p style="color:#B91C1C" data-testid="eb-pm-error">'+_ebEsc(e.message)+'</p>'; }
}
// pt.332 — coaching note (Store Head) + Finance review on a repeat-offender alert
function _ebCoaching(o) {
  if (!o.alert_id) return '';
  const id = _ebEsc(o.cashier_id), c = o.coaching, r = o.review;
  let h = '<div style="margin-top:4px;font-size:12px" data-testid="eb-coaching-'+id+'">';
  if (c) h += '<div style="color:#7F1D1D;font-weight:700" data-testid="eb-coaching-done-'+id+'">🗒 Coached by '+_ebEsc(c.by_name)+' · '+_ebEsc(c.at_ddmm)+' — “'+_ebEsc(c.note)+'”</div>';
  else if (!o.can_coach) h += '<div style="color:#888;font-style:italic" data-testid="eb-coaching-pending-'+id+'">Coaching note pending — the Store Head records what was discussed with the cashier.</div>';
  if (o.can_coach) h += '<div style="display:flex;gap:6px;margin-top:4px;flex-wrap:wrap"><input id="eb-coach-note-'+id+'" placeholder="'+(c ? 'Add another note' : 'What was discussed and agreed with the cashier')+'" style="flex:1;min-width:220px;padding:5px 8px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eb-coaching-note-'+id+'"><button class="btn btn-outline" style="font-size:11.5px;padding:4px 10px;border-color:#7F1D1D;color:#7F1D1D" onclick="ebCoaching(\''+_ebEsc(o.alert_id)+'\',\'coaching\',\'eb-coach-note-'+id+'\')" data-testid="eb-coaching-btn-'+id+'">Save coaching note</button></div>';
  if (r) h += '<div style="color:#047857;font-weight:700;margin-top:4px" data-testid="eb-review-done-'+id+'">✅ Reviewed by Finance · '+_ebEsc(r.by_name)+' · '+_ebEsc(r.at_ddmm)+(r.note ? ' — “'+_ebEsc(r.note)+'”' : '')+'</div>';
  else if (o.can_review) h += '<div style="display:flex;gap:6px;margin-top:4px;flex-wrap:wrap"><input id="eb-review-note-'+id+'" placeholder="Reply to the Store Head (optional)" style="flex:1;min-width:220px;padding:5px 8px;border:1px solid #ddd;border-radius:6px;font-size:12px" data-testid="eb-review-note-'+id+'"><button class="btn btn-outline" style="font-size:11.5px;padding:4px 10px;border-color:#047857;color:#047857" onclick="ebCoaching(\''+_ebEsc(o.alert_id)+'\',\'review\',\'eb-review-note-'+id+'\')" data-testid="eb-review-btn-'+id+'">Mark reviewed</button></div>';
  else if (c) h += '<div style="color:#888;font-style:italic;margin-top:2px" data-testid="eb-review-pending-'+id+'">Awaiting Finance review.</div>';
  return h + '</div>';
}
async function ebCoaching(alertId, kind, inputId) {
  const note = ((document.getElementById(inputId)||{}).value || '').trim();
  try {
    const res = await fetch(API+'/payment-corrections/repeat-offenders/'+encodeURIComponent(alertId)+'/'+kind, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({note})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    ebPayments();
  } catch (e) { alert((kind === 'coaching' ? 'Could not save the coaching note: ' : 'Could not mark as reviewed: ')+e.message); }
}
async function ebPaymentsExcel() {
  try {
    const res = await fetch(API+'/payment-corrections/excel'+_ebPmQuery());
    if (!res.ok) throw new Error('HTTP '+res.status);
    const blob = await res.blob(); const name = ((res.headers.get('content-disposition')||'').match(/filename="([^"]+)"/)||[])[1] || 'payment-mode-corrections.xlsx';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
  } catch (e) { alert('Excel download failed: '+e.message); }
}
async function ebLowRatings() {
  const out = document.getElementById('eb-low'); if (!out) return;
  try {
    const res = await fetch(API+'/tickets/escalation/low-ratings?days=30');
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    let html = '<p style="font-size:12px;color:#666;margin-bottom:8px">'+_ebEsc(d.rule||'')+(d.open ? ' · <b style="color:#B91C1C">'+d.open+' to call</b>' : '')+'</p>';
    if (!(d.rows||[]).length) html += '<p style="color:#888;font-size:13px" data-testid="eb-low-empty">No low ratings in the last 30 days.</p>';
    else html += d.rows.map(r => '<div style="padding:8px 0;border-bottom:1px solid #FEE2E2;display:flex;gap:12px;align-items:flex-start;flex-wrap:wrap" data-testid="eb-low-'+r.ticket_id+'"><div style="flex:1;min-width:260px"><div style="font-size:13px;font-weight:800;color:#B91C1C">'+'★'.repeat(r.rating||0)+'☆'.repeat(5-(r.rating||0))+' '+r.rating+'/5 · '+_ebEsc(r.ticket_id)+' · '+_ebEsc(r.store)+'</div><div style="font-size:12.5px;color:#111">'+_ebEsc(r.title)+(r.comment ? ' — “'+_ebEsc(r.comment)+'”' : '')+'</div><div style="font-size:11.5px;color:#666">Rated by '+_ebEsc(r.rated_by||'the store')+' · '+_ebEsc(r.rated_ddmm)+' · owner '+_ebEsc(r.owner||'—')+' · told '+_ebEsc((r.told||[]).join(', ')||'—')+'</div></div>'
      + (r.follow_up ? '<div style="font-size:12px;color:#047857;font-weight:700" data-testid="eb-low-done-'+r.ticket_id+'">📞 '+_ebEsc(r.follow_up.by_name)+' called · '+_ebEsc(r.follow_up.at_ddmm)+(r.follow_up.note ? ' — '+_ebEsc(r.follow_up.note) : '')+'</div>'
        : r.can_follow_up ? '<button class="btn btn-primary" style="font-size:12px;padding:6px 12px;background:#B91C1C;border-color:#B91C1C" onclick="ebLowCall(\''+_ebEsc(r.ticket_id)+'\')" data-testid="eb-low-call-'+r.ticket_id+'">📞 Called the store</button>'
        : '<span style="font-size:11.5px;color:#888;font-style:italic" data-testid="eb-low-pending-'+r.ticket_id+'">Follow-up call pending</span>')+'</div>').join('');
    out.innerHTML = html;
  } catch (e) { out.innerHTML = '<p style="color:#B91C1C" data-testid="eb-low-error">'+_ebEsc(e.message)+'</p>'; }
}
async function ebLowCall(ticketId) {
  const note = prompt('Called the store about '+ticketId+' — what was agreed? (optional)', '');
  if (note === null) return;
  try {
    const res = await fetch(API+'/tickets/'+encodeURIComponent(ticketId)+'/low-rating/follow-up', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({note})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    ebLowRatings();
  } catch (e) { alert('Could not log the follow-up: '+e.message); }
}
async function ebPmRegister(dry) {
  const out = document.getElementById('eb-pm-out'); if (out) out.textContent = 'Working…';
  try {
    const res = await fetch(API+'/payment-corrections/register/run-now', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    if (out) out.textContent = '[' + (dry ? 'Preview' : 'Sent') + ' · ' + d.period + ' → ' + (d.to||(d.email||{}).to||[]).join(', ') + '] ' + d.summary + (d.email && !dry ? ' · e-mail ' + (d.email.success ? 'sent' : d.email.suppressed ? 'suppressed in preview' : 'not sent: '+(d.email.error||d.email.reason||'')) : '');
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}
async function ebRun(job, dry) {
  const out = document.getElementById('eb-run-result'); if (out) out.textContent = 'Running…';
  try {
    const res = await fetch(API + (job === 'nudges' ? '/tickets/escalation/nudges/run-now' : '/tickets/escalation/run-now'), {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({dry_run: !!dry})});
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'HTTP '+res.status);
    const acted = (d.results||[]).filter(r => r.action !== 'none');
    if (out) out.innerHTML = (dry ? 'Preview: ' : 'Done: ') + '<b>' + (d.escalated != null ? d.escalated + ' escalated' : d.nudged + ' nudged') + '</b> of ' + d.checked + ' checked' + (acted.length ? ' — ' + acted.map(r => _ebEsc(r.ticket_id) + ' → ' + _ebEsc(r.action) + (r.to ? ' ' + _ebEsc(r.to.name || r.to.employee_name || '') : '') + (r.nudge_no ? ' #' + r.nudge_no : '')).join('; ') : '')
      + (d.backup && (d.backup.results || []).some(r => r.action !== 'none') ? ' · Backup: ' + d.backup.results.filter(r => r.action !== 'none').map(r => _ebEsc(r.ticket_id) + ' → ' + (r.action === 'moved' ? 'moved to ' : 'would move to ') + _ebEsc(r.to || '')).join('; ') : '');
    if (!dry && acted.length) { const c = document.getElementById('content') || document.querySelector('.content'); if (c) setTimeout(() => renderEscalationBoard(c), 800); }
  } catch (e) { if (out) out.textContent = 'Failed: ' + e.message; }
}


async function renderTicketDashboard(c) {
  try {
    const [ticketsRes, usersRes, deptsRes] = await Promise.all([
      fetch(API+'/tickets?fields=dash&limit=5000'), fetch(API+'/users?light=true'), fetch(API+'/departments')
    ]);
    if (!ticketsRes.ok) throw new Error('Tickets API failed (HTTP '+ticketsRes.status+'): ' + await ticketsRes.text().catch(()=>''));
    if (!usersRes.ok) throw new Error('Users API failed (HTTP '+usersRes.status+'): ' + await usersRes.text().catch(()=>''));
    if (!deptsRes.ok) throw new Error('Departments API failed (HTTP '+deptsRes.status+'): ' + await deptsRes.text().catch(()=>''));
    const ticketsData = await ticketsRes.json();
    const tickets = ticketsData.tickets || ticketsData || [];
    const users = await usersRes.json();
    const depts = await deptsRes.json();
    
    let html = '<div class="card" data-testid="tk-dash"><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="flex:1;margin:0">Ticketing Dashboard</h3><span style="font-size:12px;color:#6B7280" data-testid="tk-dash-updated">Updated '+new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})+' · refreshes every minute</span><button class="btn btn-secondary" style="font-size:12px;padding:5px 12px" onclick="tkDashRefresh(true)" data-testid="tk-dash-refresh">↻ Refresh</button></div>';
    html += '<p style="font-size:12.5px;color:#6B7280;margin:6px 0 14px">Click a ticket ID to see its full progress, who it is waiting with and — for admins and Mr. Javeed — remind, escalate, approve on behalf, reassign or hand over to another department.</p>';
    html += '<div id="tk-pending-box" data-testid="tk-pending-box"></div>';   // pt.572 — tickets waiting for MY approval (tick + Approve all)
    // pt.647 — counts per store and per employee (tap a row to filter), then the searchable, sortable list of every ticket
    // pt.648 — a period (a month, or from – to, by the day the ticket was created) limits the tiles, the count tables and the list
    window._tkData = {tickets: tkListPrep(tickets, users), meId: String((typeof currentUser !== 'undefined' && currentUser && currentUser.employee_id) || ''), canDel: _tkCanDelete()};
    window._tkSel = new Set();   // pt.586 — tick 1 to 5 tickets (no "select all"), then Delete selected
    html += tkPeriodBarHtml();
    html += '<div id="tk-stats-box"></div><div id="tk-dept-box"></div><div id="tk-store-box"></div>' + tkEmpHeadHtml();
    html += '<h4 id="tk-list-anchor" style="color:#C04365;margin:20px 0 8px">All Tickets</h4>';
    if(tickets.length === 0) {
      html += '<p style="text-align:center;padding:20px;color:#999">No tickets found.</p>';
    } else {
      html += '<div id="tk-list-bar" data-testid="tk-list-bar"></div>';
      if(_tkCanDelete()) html += '<div id="tk-bulk-bar" data-testid="tk-bulk-bar" style="display:none;position:sticky;top:0;z-index:5;background:#FEF2F2;border:1px solid #FCA5A5;border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:13px"><b id="tk-bulk-count" data-testid="tk-bulk-count">0</b> ticked (max 5) <button class="btn" style="background:#B91C1C;color:#fff;padding:4px 12px;font-size:12px;margin-left:10px" data-testid="tk-bulk-delete" onclick="tkBulkDelete()">Delete selected</button> <button class="btn" style="padding:4px 10px;font-size:12px" data-testid="tk-bulk-clear" onclick="tkSelClear()">Untick all</button></div>';
      html += '<div id="tk-list-box" data-testid="tk-list-box"></div>';
    }
    html += '</div>';
    html += '<div class="card" id="tk-gal-card" data-testid="tk-gal-card" style="margin-top:16px;display:none"><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px"><h3 style="flex:1;margin:0;color:var(--primary)">Before / after photos · last 20 fixes per store</h3><select id="tk-gal-store" data-testid="tk-gal-store" onchange="tkGallery()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"></select></div><div id="tk-gal"></div></div>';
    html += '<div class="card" id="tk-lb-card" data-testid="tk-lb-card" style="margin-top:16px"><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px"><h3 style="flex:1;margin:0;color:var(--primary)">Store rating leaderboard · IT</h3><input type="month" id="tk-lb-month" data-testid="tk-lb-month" onchange="tkLeaderboard()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"></div><div id="tk-lb"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    html += '<div class="card" id="tk-fine-card" data-testid="tk-fine-card" style="margin-top:16px;display:none"><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px"><h3 style="flex:1;margin:0;color:var(--primary)">Mistake fines · warnings, fines off the incentive, carried to next month</h3><input type="month" id="tk-fine-month" data-testid="tk-fine-month" onchange="tkFines()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"></div><div id="tk-fine"><p style="color:#888;font-size:13px">Loading…</p></div></div>';
    html += '<div class="card" id="tk-frep-card" data-testid="tk-frep-card" style="margin-top:16px;display:none"><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px"><h3 style="flex:1;margin:0;color:var(--primary)">Fines report · store-wise and employee-wise</h3><label style="font-size:12px;color:#475569">From <input type="month" id="tk-frep-from" data-testid="tk-frep-from" onchange="tkFineReport()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"></label><label style="font-size:12px;color:#475569">To <input type="month" id="tk-frep-to" data-testid="tk-frep-to" onchange="tkFineReport()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"></label><select id="tk-frep-store" data-testid="tk-frep-store" onchange="tkFineReport()" style="padding:6px;border:1px solid #ddd;border-radius:6px;font-size:12px"><option value="">All stores</option></select></div><div id="tk-frep"><p style="color:#888;font-size:13px">Loading…</p></div></div>';  // pt.605
    if(_tkCanDelete()) html += '<div class="card" id="tk-test-box" data-testid="tk-test-box" style="margin-top:16px"></div><div class="card" id="tk-deleted-box" data-testid="tk-deleted-box" style="margin-top:16px"></div>';
    const lbMonth = (document.getElementById('tk-lb-month')||{}).value || '';
    const fineMonth = (document.getElementById('tk-fine-month')||{}).value || '';
    const galStore = (document.getElementById('tk-gal-store')||{}).value || '';
    c.innerHTML = html;
    tkPeriodSync(); tkStatsRender(); tkEmpRender(); tkListRender(true);
    window._tkDashC = c; _tkDashTimer();
    if (lbMonth) document.getElementById('tk-lb-month').value = lbMonth;
    if (fineMonth) document.getElementById('tk-fine-month').value = fineMonth;
    tkLeaderboard(); tkGallery(galStore);
    if (typeof tkFines === 'function') tkFines();
    if (typeof tkFineReport === 'function') tkFineReport();
    renderTkPending(document.getElementById('tk-pending-box'), users, c);
    if(_tkCanDelete()) { renderTkTests(document.getElementById('tk-test-box')); renderTkDeleted(document.getElementById('tk-deleted-box')); }
  } catch(e) { c.innerHTML='<div class="card"><h3>Error</h3><p style="color:red">'+e.message+'</p></div>'; }
}


// pt.573 — a ticket waiting for someone else's approval: send that approver a fresh WhatsApp + e-mail link (same rule + 10-min gap as the app)
function tkResendCell(t, meId) {
  if (t.status !== 'pending_approval' || !t.pending_approval_by || String(t.pending_approval_by) === meId || (t.pending_approval_ids || []).includes(meId)) return '';
  const id = _ebEsc(t.ticket_id), last = t.approval_resent && t.approval_resent.at ? ' · re-sent ' + fmtDate(t.approval_resent.at) : '';
  return '<div style="color:#92400E;margin-bottom:4px">Waiting for ' + _ebEsc(t.pending_approval_by_name || t.pending_approval_by) + last + '</div>'
    + '<button class="btn" onclick="tkResend(\'' + id + '\', this)" data-testid="tk-resend-' + id + '" style="background:#B45309;color:#fff;border:none;border-radius:7px;padding:5px 10px;font-size:12px;font-weight:700;cursor:pointer">Resend approval link</button>'
    + '<div data-testid="tk-resend-msg-' + id + '" style="margin-top:4px;font-weight:600"></div>';
}

async function tkResend(id, btn) {
  const msg = btn.parentElement.querySelector('[data-testid="tk-resend-msg-' + id + '"]');
  btn.disabled = true; btn.style.opacity = '.6'; msg.style.color = '#065F46'; msg.textContent = 'Sending…';
  try {
    const r = await fetch(API + '/tickets/' + encodeURIComponent(id) + '/resend-approval', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    msg.textContent = d.message || 'Fresh link sent';
  } catch (e) { msg.style.color = '#B91C1C'; msg.textContent = e.message; }
  btn.disabled = false; btn.style.opacity = '1';
}


// pt.572 — Helpdesk "waiting for my approval" on the desk: tick some and approve those, or approve every one in one go
async function renderTkPending(box, users, page) {
  if (!box || typeof currentUser === 'undefined' || !currentUser) return;
  const note = window._tkPendingNote; window._tkPendingNote = null;
  const me = String(currentUser.employee_id || '');
  let rows = [];
  try {
    const r = await fetch(API + '/tickets?status=pending_approval&pending_approval_by=' + encodeURIComponent(me) + '&viewer_id=' + encodeURIComponent(me) + '&limit=100&_t=' + Date.now(), {cache: 'no-store'});
    const d = await r.json();
    rows = (d.tickets || d || []).filter(t => t.status === 'pending_approval' && (String(t.pending_approval_by || '') === me || (t.pending_approval_ids || []).includes(me)));
  } catch (e) { rows = []; }
  const nameOf = id => { const u = (users || []).find(x => x.employee_id === id); return u ? u.name : (id || '-'); };
  let h = '';
  if (note) h += '<div data-testid="tk-pending-msg" style="background:#ECFDF5;border:1px solid #A7F3D0;color:#065F46;border-radius:8px;padding:8px 12px;margin-bottom:10px;font-size:13px;font-weight:600">' + _ebEsc(note) + '</div>';
  if (!rows.length) { box.innerHTML = h; return; }
  h += '<div style="border:1px solid #FDE68A;background:#FFFBEB;border-radius:10px;padding:12px 14px;margin-bottom:18px">';
  h += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px">';
  h += '<b style="flex:1;color:#92400E;font-size:14px" data-testid="tk-pending-count">' + rows.length + ' ticket' + (rows.length === 1 ? '' : 's') + ' waiting for your approval</b>';
  h += '<button class="btn" data-testid="tk-approve-selected" id="tk-approve-selected" disabled style="background:#0F766E;color:#fff;border:none;border-radius:8px;padding:7px 14px;font-weight:700;cursor:pointer;opacity:.5">Approve selected</button>';
  h += '<button class="btn" data-testid="tk-approve-all" id="tk-approve-all" style="background:#065F46;color:#fff;border:none;border-radius:8px;padding:7px 14px;font-weight:700;cursor:pointer">Approve all ' + rows.length + '</button>';
  h += '</div><div id="tk-pending-err" data-testid="tk-pending-error" style="color:#B91C1C;font-size:12.5px;font-weight:600"></div>';
  h += '<table style="width:100%;font-size:12.5px"><tr><th style="width:28px"><input type="checkbox" id="tk-pick-all" data-testid="tk-pick-all" title="Tick all"></th><th>Ticket</th><th>Subject</th><th>Raised by</th><th>Store</th><th>Priority</th><th>Raised</th></tr>';
  rows.forEach(t => {
    h += '<tr data-testid="tk-pending-row-' + _ebEsc(t.ticket_id) + '"><td><input type="checkbox" class="tk-pick" value="' + _ebEsc(t.ticket_id) + '" data-testid="tk-pick-' + _ebEsc(t.ticket_id) + '"></td>';
    h += '<td><b>' + _ebEsc(t.ticket_id) + '</b></td><td>' + _ebEsc(t.subject || t.title || t.type_name || '-') + '</td><td>' + _ebEsc(t.created_by_name || nameOf(t.created_by)) + '</td>';
    h += '<td>' + _ebEsc(t.store_name || t.store_id || '-') + '</td><td>' + _ebEsc(String(t.priority || 'medium').toUpperCase()) + '</td><td>' + (t.created_at ? fmtDate(t.created_at) : '-') + '</td></tr>';
  });
  h += '</table></div>';
  box.innerHTML = h;
  const picks = () => Array.from(box.querySelectorAll('.tk-pick:checked')).map(x => x.value);
  const sel = box.querySelector('#tk-approve-selected');
  const sync = () => { const n = picks().length; sel.disabled = !n; sel.style.opacity = n ? '1' : '.5'; sel.textContent = n ? 'Approve ' + n + ' selected' : 'Approve selected'; };
  box.querySelectorAll('.tk-pick').forEach(x => x.addEventListener('change', sync));
  box.querySelector('#tk-pick-all').addEventListener('change', e => { box.querySelectorAll('.tk-pick').forEach(x => { x.checked = e.target.checked; }); sync(); });
  const run = async ids => {
    const n = ids ? ids.length : rows.length;
    if (!confirm('Approve ' + n + ' ticket' + (n === 1 ? '' : 's') + '? ' + (ids ? 'Only the ticked tickets are approved' : 'Every ticket waiting for you is approved') + ' — each goes on to its team.')) return;
    box.querySelectorAll('button').forEach(b => { b.disabled = true; });
    try {
      const r = await fetch(API + '/tickets/approve-all', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(ids ? {ticket_ids: ids} : {})});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
      window._tkPendingNote = d.message || 'Approved';
      if (page) await renderTicketDashboard(page); else renderTkPending(box, users, null);
    } catch (e) {
      box.querySelector('#tk-pending-err').textContent = 'Could not approve: ' + e.message;
      box.querySelectorAll('button').forEach(b => { b.disabled = false; }); sync();
    }
  };
  sel.addEventListener('click', () => run(picks()));
  box.querySelector('#tk-approve-all').addEventListener('click', () => run(null));
}


// ==================== TICKET VISIBILITY SETTINGS ====================

async function renderTicketVisibilitySettings(c) {
  if(!currentUser.is_admin) {
    c.innerHTML = '<div class="card"><h3>Access Denied</h3><p>Only admins can manage ticket visibility.</p></div>';
    return;
  }

  let settings = [];
  try { const r = await fetch(API+'/ticket-visibility-settings'); settings = await r.json(); } catch(e) {}

  const levelLabels = {all:'All Tickets',branch:'Branch Only',own:'Own Only'};
  const levelColors = {all:'#22C55E',branch:'#3B82F6',own:'#F59E0B'};
  const roleLabels = {superadmin:'Super Admin',chairman:'Chairman',md:'Managing Director',coo:'COO',hr:'HR',director:'Director',manager:'Manager',it_engineer:'IT Engineer',it_manager:'IT Manager',employee:'Employee'};
  const roleOrder = ['superadmin','chairman','md','coo','hr','director','manager','it_engineer','it_manager','employee'];

  let html = '<div class="page-header"><h2>Ticket Visibility Settings</h2></div>';

  // Info box
  html += '<div class="card" style="border-left:4px solid #C04365;margin-bottom:20px">';
  html += '<h3 style="margin:0 0 8px">How Ticket Visibility Works</h3>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>All Tickets</strong> — Employee sees every ticket across the organization</p>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>Branch Only</strong> — Employee sees all tickets from their branch + any ticket they created, assigned to, or need their approval (even from other branches)</p>';
  html += '<p style="margin:0 0 6px;font-size:13px;color:#555"><strong>Own Only</strong> — Employee sees only tickets they created, are assigned to, or need their approval</p>';
  html += '<p style="margin:0;font-size:12px;color:#999">Employee-specific overrides take priority over role-based defaults. If no setting exists, the system uses built-in defaults (COO/HR/Super Admin = All, Directors = Branch, Others = Own).</p>';
  html += '</div>';

  // Add new rule form
  html += '<div class="card" style="margin-bottom:20px" data-testid="visibility-add-form">';
  html += '<h3>Add Visibility Rule</h3>';
  html += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr auto;gap:12px;align-items:end">';
  html += '<div class="form-group"><label>Type</label><select id="vis-type" onchange="document.getElementById(\'vis-role-group\').style.display=this.value===\'role\'?\'block\':\'none\';document.getElementById(\'vis-emp-group\').style.display=this.value===\'employee\'?\'block\':\'none\'"><option value="employee">Employee Override</option><option value="role">Role Default</option></select></div>';
  html += '<div class="form-group" id="vis-emp-group"><label>Employee ID</label><input id="vis-emp-id" placeholder="e.g. 006"></div>';
  html += '<div class="form-group" id="vis-role-group" style="display:none"><label>Role</label><select id="vis-role">';
  roleOrder.forEach(r => { html += '<option value="'+r+'">'+(roleLabels[r]||r)+'</option>'; });
  html += '</select></div>';
  html += '<div class="form-group"><label>Visibility Level</label><select id="vis-level"><option value="all">All Tickets</option><option value="branch">Branch Only</option><option value="own">Own Only</option></select></div>';
  html += '<button class="btn btn-primary" onclick="saveVisibilitySetting()" data-testid="visibility-save-btn">Save</button>';
  html += '</div></div>';

  // Current rules table
  html += '<div class="card" data-testid="visibility-rules-table">';
  html += '<h3>Current Visibility Rules ('+settings.length+')</h3>';
  if(!settings.length) {
    html += '<p style="color:#999;font-size:13px">No custom rules. System defaults apply (COO/HR/Super Admin = All, Directors = Branch, Others = Own).</p>';
  } else {
    html += '<table><tr><th>Type</th><th>ID / Role</th><th>Name</th><th>Branch</th><th>Visibility</th><th>Actions</th></tr>';
    settings.forEach(s => {
      const isEmp = !!s.employee_id;
      const levelColor = levelColors[s.visibility_level] || '#999';
      const displayRole = isEmp ? (s.employee_id) : (roleLabels[s.role] || s.role);
      html += '<tr>';
      html += '<td><span style="background:'+(isEmp?'#E0E7FF':'#FEF3C7')+';color:'+(isEmp?'#3730A3':'#92400E')+';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">'+(isEmp?'Employee':'Role')+'</span></td>';
      html += '<td><strong>'+displayRole+'</strong></td>';
      html += '<td>'+(isEmp ? (s.employee_name || '-') : ('All '+(roleLabels[s.role]||s.role)+'s'))+'</td>';
      html += '<td>'+(isEmp ? (s.branch_id || '-') : 'All branches')+'</td>';
      html += '<td><span style="background:'+levelColor+'20;color:'+levelColor+';padding:3px 10px;border-radius:4px;font-size:12px;font-weight:600">'+(levelLabels[s.visibility_level]||s.visibility_level)+'</span></td>';
      html += '<td><select style="font-size:12px;padding:4px 6px;border:1px solid #ddd;border-radius:4px;margin-right:6px" onchange="editVisibilitySetting(\''+(s.employee_id||'')+'\',\''+(s.role||'')+'\',this.value)"><option value="all"'+(s.visibility_level==='all'?' selected':'')+'>All Tickets</option><option value="branch"'+(s.visibility_level==='branch'?' selected':'')+'>Branch Only</option><option value="own"'+(s.visibility_level==='own'?' selected':'')+'>Own Only</option></select>';
      html += '<button class="btn btn-outline btn-sm" style="color:#EF4444;border-color:#EF4444" onclick="deleteVisibilitySetting(\''+(s.employee_id||s.role)+'\')">Remove</button></td>';
      html += '</tr>';
    });
    html += '</table>';
  }
  html += '</div>';

  c.innerHTML = html;
}

async function saveVisibilitySetting() {
  const type = document.getElementById('vis-type').value;
  const level = document.getElementById('vis-level').value;
  const body = {visibility_level: level};

  if(type === 'employee') {
    const empId = document.getElementById('vis-emp-id').value.trim();
    if(!empId) { alert('Please enter Employee ID'); return; }
    body.employee_id = empId;
  } else {
    body.role = document.getElementById('vis-role').value;
  }

  try {
    const r = await fetch(API+'/ticket-visibility-settings', {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d = await r.json();
    if(d.success) {
      alert('Visibility setting saved!');
      renderTicketVisibilitySettings(document.getElementById('content'));
    } else {
      alert('Error: '+(d.detail||'Unknown error'));
    }
  } catch(e) { alert('Error: '+e.message); }
}

async function editVisibilitySetting(empId, role, newLevel) {
  const body = {visibility_level: newLevel};
  if(empId) body.employee_id = empId;
  else body.role = role;

  try {
    const r = await fetch(API+'/ticket-visibility-settings', {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const d = await r.json();
    if(!d.success) alert('Error: '+(d.detail||'Unknown error'));
  } catch(e) { alert('Error: '+e.message); }
}

async function deleteVisibilitySetting(identifier) {
  if(!confirm('Remove visibility rule for "'+identifier+'"?')) return;
  try {
    const r = await fetch(API+'/ticket-visibility-settings/'+identifier, {method:'DELETE'});
    const d = await r.json();
    if(d.success) {
      alert('Rule removed!');
      renderTicketVisibilitySettings(document.getElementById('content'));
    } else {
      alert('Error: '+(d.detail||'Not found'));
    }
  } catch(e) { alert('Error: '+e.message); }
}


// ===== pt.585 — SuperAdmin / 007: delete a test / mistaken ticket (backup kept, number reused by the next ticket) + restore =====
function _tkCanDelete() {
  const u = (typeof currentUser !== 'undefined' && currentUser) || {};
  return String(u.role || '').toLowerCase() === 'superadmin' || String(u.employee_id || '') === '007';
}

async function tkDeleteTicket(id) {
  const typed = prompt('Delete ' + id + '?\n\nIt disappears from every list, dashboard and bell. A backup is kept (restore below) and the number goes to the next new ticket.\n\nType the ticket number to confirm:');
  if (typed === null) return;
  if (typed.trim().toUpperCase() !== String(id).toUpperCase()) { alert('The number did not match — nothing deleted.'); return; }
  const reason = prompt('Why is it deleted?', 'Test ticket');
  if (reason === null) return;
  try {
    const r = await fetch(API + '/tickets/' + encodeURIComponent(id) + '/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({confirm: typed.trim(), reason: reason.trim()})});
    const d = await r.json().catch(() => ({}));
    alert(r.ok ? d.message : 'Error: ' + (d.detail || r.statusText));
    if (r.ok) navigate('ticket-dashboard');
  } catch (e) { alert('Error: ' + e.message); }
}

async function renderTkDeleted(box) {
  if (!box) return;
  try {
    const r = await fetch(API + '/tickets-deleted');
    const d = await r.json();
    const rows = d.deleted || [];
    let h = '<h4 style="color:#B91C1C;margin:0 0 6px">Deleted tickets · ' + rows.length + '</h4>';
    h += '<p style="color:#666;font-size:12px;margin:0 0 10px">Backups of tickets deleted by the SuperAdmin / 007. Restore puts the ticket back with its comments and activity (under a new number if its number was already reused).</p>';
    if (!rows.length) { box.innerHTML = h + '<p style="color:#999;font-size:13px">None.</p>'; return; }
    h += '<table><tr><th>Ticket</th><th>Subject</th><th>Raised by</th><th>Deleted</th><th>Reason</th><th></th></tr>';
    for (const x of rows) {
      const tid = String(x.ticket_id).replace(/[^A-Za-z0-9-]/g, '');
      h += '<tr data-testid="tk-deleted-row-' + tid + '"><td><strong>' + _attr(x.ticket_id) + '</strong>' + (x.number_reused ? '<div style="font-size:11px;color:#92400E">number now used by a newer ticket</div>' : '') + '</td>';
      h += '<td>' + _attr(x.title) + '</td><td style="font-size:12px">' + _attr((x.ticket || {}).created_by_name || '') + '</td>';
      h += '<td style="font-size:12px">' + (x.deleted_at ? fmtDate(x.deleted_at) : '') + ' · ' + _attr((x.deleted_by || {}).name || '') + '</td><td style="font-size:12px">' + _attr(x.reason) + '</td>';
      h += '<td><button class="btn" style="background:#10B981;color:#fff;padding:3px 10px;font-size:11px" data-testid="tk-restore-' + tid + '" onclick="tkRestoreTicket(' + _catArg(x.ticket_id) + ')">Restore</button></td></tr>';
    }
    box.innerHTML = h + '</table>';
  } catch (e) { box.innerHTML = '<p style="color:red">Deleted tickets: ' + e.message + '</p>'; }
}

async function tkRestoreTicket(id) {
  if (!confirm('Restore ' + id + ' with its comments and activity?')) return;
  try {
    const r = await fetch(API + '/tickets-deleted/' + encodeURIComponent(id) + '/restore', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    const d = await r.json().catch(() => ({}));
    alert(r.ok ? d.message : 'Error: ' + (d.detail || r.statusText));
    if (r.ok) navigate('ticket-dashboard');
  } catch (e) { alert('Error: ' + e.message); }
}


// ===== pt.586 — tick 1–5 tickets → Delete selected (never all together) · the SuperAdmin's test tickets =====
const TK_BULK_MAX = 5;
function _tkSelBox(id) {
  const tid = String(id).replace(/[^A-Za-z0-9-]/g, '');
  return '<input type="checkbox" class="tk-sel" data-id="'+_attr(id)+'" data-testid="tk-sel-'+tid+'" onchange="tkSelChange(this)"'+(window._tkSel && window._tkSel.has(id)?' checked':'')+'>';
}
function _tkSelSync() {
  const n = window._tkSel.size, bar = document.getElementById('tk-bulk-bar'), cnt = document.getElementById('tk-bulk-count');
  if (bar) bar.style.display = n ? 'block' : 'none';
  if (cnt) cnt.textContent = n;
  document.querySelectorAll('.tk-sel').forEach(b => { b.checked = window._tkSel.has(b.dataset.id); });
}
function tkSelChange(box) {
  const id = box.dataset.id;
  if (box.checked) {
    if (window._tkSel.size >= TK_BULK_MAX) { box.checked = false; alert('At most ' + TK_BULK_MAX + ' tickets in one step — never all together.'); return; }
    window._tkSel.add(id);
  } else window._tkSel.delete(id);
  _tkSelSync();
}
function tkSelClear() { window._tkSel = new Set(); _tkSelSync(); }
async function tkBulkDelete() {
  const ids = Array.from(window._tkSel || []);
  if (!ids.length) return;
  const typed = prompt('Delete ' + ids.length + ' ticket(s)?\n' + ids.join(', ') + '\n\nThey disappear from every list, dashboard and bell. Backups are kept (restore below).\n\nType DELETE ' + ids.length + ' to confirm:');
  if (typed === null) return;
  if (typed.trim().toUpperCase() !== 'DELETE ' + ids.length) { alert('Not confirmed — nothing deleted.'); return; }
  const reason = prompt('Why are they deleted?', 'Test tickets');
  if (reason === null) return;
  try {
    const r = await fetch(API + '/tickets/bulk-delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ticket_ids: ids, confirm: typed.trim(), reason: reason.trim()})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { alert('Error: ' + (d.detail || r.statusText)); return; }
    alert(d.message + ((d.skipped || []).length ? '\n\nNot deleted:\n' + d.skipped.map(x => x.ticket_id + ' — ' + x.reason).join('\n') : ''));
    navigate('ticket-dashboard');
  } catch (e) { alert('Error: ' + e.message); }
}
async function renderTkTests(box) {
  if (!box) return;
  try {
    const r = await fetch(API + '/tickets-test');
    const d = await r.json();
    const rows = d.tickets || [];
    let h = '<h4 style="color:#6D28D9;margin:0 0 6px">Test tickets · ' + rows.length + '</h4>';
    h += '<p style="color:#666;font-size:12px;margin:0 0 10px">Raised by the SuperAdmin / 007 with "This is a test ticket" — numbered TEST-…, left out of every report, count and dashboard (only the people in them see them). Tick and delete them when the test is done.</p>';
    if (!rows.length) { box.innerHTML = h + '<p style="color:#999;font-size:13px">None.</p>'; return; }
    h += '<table><tr><th style="width:28px"></th><th>Ticket</th><th>Subject</th><th>Raised by</th><th>Status</th><th>With</th><th>Created</th></tr>';
    for (const t of rows) {
      h += '<tr data-testid="tk-test-row-' + String(t.ticket_id).replace(/[^A-Za-z0-9-]/g, '') + '"><td>' + _tkSelBox(t.ticket_id) + '</td><td><strong>' + _attr(t.ticket_id) + '</strong></td><td>' + _attr(t.title) + '</td>';
      h += '<td style="font-size:12px">' + _attr(t.created_by_name) + '</td><td style="font-size:12px">' + _attr(String(t.status || '').replace(/_/g, ' ')) + '</td>';
      h += '<td style="font-size:12px">' + _attr(t.pending_approval_by_name || t.assigned_to_name || '') + '</td><td style="font-size:12px">' + (t.created_at ? fmtDate(t.created_at) : '') + '</td></tr>';
    }
    box.innerHTML = h + '</table>';
    if (!document.getElementById('tk-bulk-bar')) box.insertAdjacentHTML('afterbegin', '<div id="tk-bulk-bar" data-testid="tk-bulk-bar" style="display:none;background:#FEF2F2;border:1px solid #FCA5A5;border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:13px"><b id="tk-bulk-count" data-testid="tk-bulk-count">0</b> ticked (max 5) <button class="btn" style="background:#B91C1C;color:#fff;padding:4px 12px;font-size:12px;margin-left:10px" data-testid="tk-bulk-delete" onclick="tkBulkDelete()">Delete selected</button> <button class="btn" style="padding:4px 10px;font-size:12px" data-testid="tk-bulk-clear" onclick="tkSelClear()">Untick all</button></div>');
    _tkSelSync();
  } catch (e) { box.innerHTML = '<p style="color:red">Test tickets: ' + e.message + '</p>'; }
}


// pt.594 — Ticket desk: full progress, who it is waiting with, and (admins + Mr. Javeed) remind / escalate now / approve on behalf / reassign
const TK_WITH_TEAM = ['open', 'approved', 'assigned', 'in_progress', 'escalated', 'waiting_user', 'pending_procurement', 'ready_for_collection'];
const TK_STATUS_COL = {open:'#F59E0B', pending_approval:'#B45309', approved:'#2563EB', assigned:'#2563EB', in_progress:'#1D4ED8', escalated:'#B91C1C', waiting_user:'#7C3AED',
  pending_procurement:'#9333EA', ready_for_collection:'#0E7490', pending_confirmation:'#0F766E', resolved:'#10B981', closed:'#6B7280', rejected:'#B91C1C', cancelled:'#6B7280'};
function _tkAge(h) { return h == null ? '' : h < 1 ? Math.max(1, Math.round(h * 60)) + ' min' : h < 48 ? Math.round(h) + ' h' : Math.round(h / 24) + ' days'; }
function tkWaitCell(t) {
  const w = t.waiting;
  if (!w) return '<span style="color:#9CA3AF">—</span>';
  return '<div data-testid="tk-waiting-' + _ebEsc(t.ticket_id) + '" style="color:' + ((w.hours || 0) >= 24 ? '#B91C1C' : '#92400E') + '">⏳ <b>' + _ebEsc(w.name || '—') + '</b>'
    + '<div style="font-size:11px;color:#6B7280">' + _ebEsc(w.label) + (w.since_ddmm ? ' · since ' + _ebEsc(w.since_ddmm) : '') + (w.hours != null ? ' (' + _tkAge(w.hours) + ')' : '') + '</div></div>';
}

let _tkTimer = null;
function _tkDashTimer() {
  if (_tkTimer) return;
  _tkTimer = setInterval(() => tkDashRefresh(false), 60000);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') tkDashRefresh(false); });
}
function tkDashRefresh(force) {
  const c = window._tkDashC;
  if (!c || !c.isConnected || !c.querySelector('[data-testid="tk-dash"]')) return;
  const ae = document.activeElement;   // pt.647 — never redraw under someone typing in the search boxes
  const busy = document.getElementById('tk-desk-modal') || (window._tkSel && window._tkSel.size) || c.querySelector('.tk-pick:checked') || (ae && ae.closest && ae.closest('#tk-list-bar, #tk-emp-find')) || _tkPeriodTyping();
  if (!force && (busy || document.visibilityState !== 'visible')) return;
  renderTicketDashboard(c);
}

function tkClose() { const m = document.getElementById('tk-desk-modal'); if (m) m.remove(); tkDashRefresh(false); }

async function tkOpen(id, note) {
  let m = document.getElementById('tk-desk-modal');
  if (!m) {
    m = document.createElement('div'); m.id = 'tk-desk-modal'; m.setAttribute('data-testid', 'tk-desk-modal');
    m.style.cssText = 'position:fixed;inset:0;background:rgba(17,24,39,.45);z-index:9999;display:flex;justify-content:flex-end';
    m.addEventListener('click', e => { if (e.target === m) tkClose(); });
    m.innerHTML = '<div id="tk-desk-panel" style="background:#fff;width:min(760px,100%);height:100%;overflow:auto;padding:22px 26px;box-shadow:-8px 0 30px rgba(0,0,0,.18)"></div>';
    document.body.appendChild(m);
  }
  const panel = document.getElementById('tk-desk-panel');
  if (!note) panel.innerHTML = '<p style="color:#6B7280">Loading ' + _ebEsc(id) + '…</p>';
  try {
    if (typeof _dlStale === 'function' && _dlStale()) await _refreshDownloadToken();   // photos are <img> — they need the ?_tk= token
    const q = '?_t=' + Date.now();
    const [r1, r2] = await Promise.all([fetch(API + '/tickets/' + encodeURIComponent(id) + q, {cache: 'no-store'}), fetch(API + '/ticket-desk/' + encodeURIComponent(id) + q, {cache: 'no-store'})]);
    const d = await r1.json().catch(() => ({}));
    if (!r1.ok) throw new Error(d.detail || 'HTTP ' + r1.status);
    const s = r2.ok ? await r2.json() : {actions: {}, can_act: false, waiting: null};
    panel.innerHTML = _tkDeskHtml(d.ticket, d.activity || [], s, note);
    if (d.ticket.can_ask_extra) tkExtraLeaders(id);
  } catch (e) {
    panel.innerHTML = '<p style="color:#B91C1C;font-weight:600" data-testid="tk-desk-error">' + _ebEsc(e.message) + '</p><button class="btn" onclick="tkClose()" data-testid="tk-desk-close">Close</button>';
  }
}

function _tkToldHtml(told, sec) {
  if (!told || !(told.people || []).length) return '';
  const handler = told.kind === 'handler', pre = handler ? 'tk-desk-handler' : 'tk-desk-told';   // pt.628 — the same block for the handler of an open ticket
  const fmtDate = iso => { try { return new Date(iso).toLocaleString('en-GB', {day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai'}).replace(', ', ' '); } catch (e) { return ''; } };   // dd/mm/yyyy hh:mm, UAE
  const col = r => r && r.ok ? '#047857' : r && r.ok === false ? '#B91C1C' : '#6B7280';
  const chip = (label, r, tid) => r ? '<span data-testid="' + tid + '" style="display:inline-block;border:1px solid ' + col(r) + '55;border-radius:999px;padding:2px 9px;margin:0 6px 4px 0;font-size:11.5px;font-weight:700;color:' + col(r) + '"><span style="font-weight:500;color:#4B5563">' + label + ': </span>' + _ebEsc(r.text) + '</span>' : '';
  const body = told.people.map(p => {
    const id = _ebEsc(p.employee_id);
    let x = (told.people.length > 1 ? '<div style="font-size:13px;font-weight:800;margin-top:6px">' + _ebEsc(p.name) + '</div>' : '')
      + '<div data-testid="' + pre + '-headline-' + id + '" style="font-size:13.5px;font-weight:700;color:' + (p.ok ? '#065F46' : '#B91C1C') + '">' + (p.ok ? '✓ ' : '⚠ ') + _ebEsc(p.headline) + '</div>';
    x += (p.rows || []).map((r, i) => '<div data-testid="' + pre + '-row-' + id + '-' + i + '" style="border-top:1px solid #F3F4F6;margin-top:6px;padding-top:6px"><div style="font-size:12px;font-weight:700;color:#374151">' + fmtDate(r.at) + ' <span style="font-weight:500;color:#6B7280">· ' + _ebEsc(r.what) + '</span></div><div style="margin-top:4px">'
      + chip('WhatsApp', r.whatsapp, pre + '-wa-' + id + '-' + i) + chip('E-mail', r.email, pre + '-mail-' + id + '-' + i) + chip('App bell', r.bell, pre + '-bell-' + id + '-' + i) + '</div></div>').join('');
    const notes = [];
    if (p.bell) notes.push('App bell: ' + p.bell.count + ' note' + (p.bell.count === 1 ? '' : 's') + ' · latest ' + fmtDate(p.bell.last_at) + ' · ' + (p.bell.opened ? 'opened' : 'not opened yet'));
    if ((p.mornings || []).length) notes.push('Also on their 10:00 morning WhatsApp list: ' + p.mornings.map(m => _ebEsc(m.day) + ' ' + (m.ok ? '✓' : m.ok === false ? '✗' : '–')).join(' · '));
    (p.notes || []).forEach(n => notes.push(_ebEsc(n)));
    if (p.requester) notes.push('The person who raised it was told on ' + fmtDate(p.requester.at) + ' that they could not be reached — app bell' + (p.requester.whatsapp ? ' · WhatsApp: ' + _ebEsc(p.requester.whatsapp.text) : ''));
    if (p.reminders) notes.push(p.reminders.on ? 'E-mail reminder every 48 hours (09:00–18:00, Mon–Sat)' + (p.reminders.sent ? ' · ' + p.reminders.sent + ' sent' : '') + (p.reminders.next_after ? ' · next after ' + fmtDate(p.reminders.next_after) : '')
      : 'No automatic e-mail reminder yet — the approval e-mail has not gone to them. “Send reminder” sends it.');
    return x + '<div data-testid="' + pre + '-notes-' + id + '" style="font-size:11.5px;color:#6B7280;margin-top:6px;line-height:1.5">' + notes.join('<br>') + '</div>';
  }).join('');
  return sec(handler ? 'Handler alerts · what ' + _ebEsc(told.people[0].name) + ' was sent' : told.people.length === 1 ? 'What ' + _ebEsc(told.people[0].name) + ' was sent' : 'What the approvers were sent', body, pre);
}

function _tkDeskHtml(t, act, s, note) {
  const id = t.ticket_id, w = s.waiting, a = s.actions || {}, col = TK_STATUS_COL[t.status] || '#6B7280';
  const sec = (title, body, tid) => '<div style="margin-top:18px" data-testid="' + tid + '"><div style="font-size:11px;font-weight:800;letter-spacing:.08em;color:#9CA3AF;text-transform:uppercase;margin-bottom:8px">' + title + '</div>' + body + '</div>';
  let h = '<div style="display:flex;align-items:flex-start;gap:12px"><div style="flex:1"><div style="font-size:12px;color:#9CA3AF;font-weight:700" data-testid="tk-desk-id">' + _ebEsc(id) + '</div>'
    + '<h3 style="margin:2px 0 6px;font-size:20px">' + _ebEsc(t.title || t.type_name || '') + '</h3>'
    + '<span style="background:' + col + '20;color:' + col + ';padding:3px 10px;border-radius:999px;font-size:11px;font-weight:800" data-testid="tk-desk-status">' + _ebEsc(String(t.status || '').replace(/_/g, ' ').toUpperCase()) + '</span>'
    + '<div style="font-size:12.5px;color:#4B5563;margin-top:8px">' + _ebEsc([t.store_name || t.store_id, t.type_name, 'raised by ' + (t.created_by_name || t.created_by), (t.priority || 'medium').toUpperCase(), t.created_at ? fmtDate(t.created_at) : ''].filter(Boolean).join(' · ')) + '</div></div>'
    + '<button class="btn" onclick="tkClose()" data-testid="tk-desk-close" style="font-size:18px;padding:2px 10px">×</button></div>';
  if (note) h += '<div data-testid="tk-desk-msg" style="margin-top:12px;padding:9px 12px;border-radius:8px;font-size:13px;font-weight:600;background:' + (note.ok ? '#ECFDF5;color:#065F46;border:1px solid #A7F3D0' : '#FEF2F2;color:#B91C1C;border:1px solid #FCA5A5') + '">' + _ebEsc(note.text) + '</div>';
  h += '<div data-testid="tk-desk-waiting" style="margin-top:14px;padding:14px 16px;border-radius:12px;background:' + (w ? ((w.hours || 0) >= 24 ? '#FEF2F2' : '#FFFBEB') : '#F3F4F6') + '">'
    + (w ? '<div style="font-size:11px;font-weight:800;color:#92400E;letter-spacing:.08em">NOW WAITING WITH</div><div style="font-size:18px;font-weight:800;margin-top:2px">' + _ebEsc(w.name || '—') + '</div><div style="font-size:12.5px;color:#4B5563">for ' + _ebEsc(w.label) + (w.since_ddmm ? ' · since ' + _ebEsc(w.since_ddmm) : '') + (w.hours != null ? ' · ' + _tkAge(w.hours) : '') + '</div>'
      : '<b style="color:#374151">Nothing is waiting — this ticket is ' + _ebEsc(String(t.status || '').replace(/_/g, ' ')) + '.</b>')
    + (s.last_reminder ? '<div style="font-size:11.5px;color:#6B7280;margin-top:6px" data-testid="tk-desk-last-reminder">Last reminder ' + fmtDate(s.last_reminder.at) + ' by ' + _ebEsc(s.last_reminder.by_name) + ' → ' + _ebEsc(s.last_reminder.to) + '</div>' : '') + '</div>';
  h += _tkToldHtml(t.approver_told, sec);   // pt.625 — what the approver was sent, and did it go
  h += _tkToldHtml(t.handler_told, sec);    // pt.628 — open with a handler: what the handler was sent, and are the reminders running
  if (s.can_act) {
    const btn = (k, label, bg) => {
      const x = a[k] || {};
      return '<div style="margin-bottom:8px"><button class="btn" data-testid="tk-desk-' + k + '" ' + (x.ok ? '' : 'disabled ') + 'onclick="tkDeskAct(' + _catArg(id) + ',\'' + k + '\')" style="background:' + (x.ok ? bg : '#E5E7EB') + ';color:' + (x.ok ? '#fff' : '#9CA3AF') + ';border:none;border-radius:8px;padding:8px 14px;font-weight:700;font-size:12.5px;cursor:' + (x.ok ? 'pointer' : 'not-allowed') + '">' + label + '</button>'
        + (x.ok ? '' : '<span style="font-size:11.5px;color:#9CA3AF;margin-left:8px">' + _ebEsc(x.why || '') + '</span>') + '</div>';
    };
    const who = (w && w.name) || '';
    const remindLabel = t.status === 'pending_confirmation' ? 'Re-send the confirmation e-mail to the store' : t.status === 'pending_approval' ? 'Send reminder to ' + _ebEsc(who) + ' (fresh approval link)' : 'Send reminder to ' + _ebEsc(who || 'the owner');
    let body = '<textarea id="tk-desk-note" data-testid="tk-desk-note" rows="2" placeholder="Optional note — goes with the reminder / escalation / reassignment / hand-over" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:8px;font-size:12.5px;margin-bottom:10px"></textarea>';
    body += btn('remind', '⏰ ' + remindLabel, '#B45309');
    body += btn('escalate', '⚠ Escalate now' + ((a.escalate || {}).to ? ' → Level ' + a.escalate.level + ' · ' + _ebEsc(a.escalate.to) : ''), '#B91C1C');
    body += btn('approve', '✔ Approve on behalf of ' + _ebEsc(t.pending_approval_by_name || t.pending_approval_by || 'the approver'), '#047857');
    if ((a.reassign || {}).ok) {
      body += '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><select id="tk-desk-to" data-testid="tk-desk-to" style="padding:7px;border:1px solid #ddd;border-radius:8px;font-size:12.5px;min-width:240px"><option value="">Reassign to another ' + _ebEsc(s.dept ? s.dept + ' ' : '') + 'person…</option>'
        + (s.it_people || []).filter(p => p.employee_id !== t.assigned_to).map(p => '<option value="' + _ebEsc(p.employee_id) + '">' + _ebEsc(p.name) + ' (' + _ebEsc(p.employee_id) + ')' + (p.designation ? ' · ' + _ebEsc(p.designation) : '') + '</option>').join('')
        + '</select><button class="btn" data-testid="tk-desk-reassign" onclick="tkDeskAct(' + _catArg(id) + ',\'reassign\')" style="background:#1D4ED8;color:#fff;border:none;border-radius:8px;padding:8px 14px;font-weight:700;font-size:12.5px">Reassign</button></div>';
    } else body += '<div style="font-size:11.5px;color:#9CA3AF" data-testid="tk-desk-reassign-why">Reassign: ' + _ebEsc((a.reassign || {}).why || '') + '</div>';
    // pt.649 — another department takes the ticket (the app's 'Hand over'): its Level 1 / Level 2 people, department by department
    if ((a.hand_over || {}).ok && (s.departments || []).length) {
      body += '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px"><select id="tk-desk-ho" data-testid="tk-desk-ho" style="padding:7px;border:1px solid #ddd;border-radius:8px;font-size:12.5px;min-width:240px"><option value="">Hand over to another department…</option>'
        + s.departments.map(d => '<optgroup label="' + _attr(d.name) + '">' + d.people.map(p => '<option value="' + _attr(p.employee_id) + '" data-cat="' + _attr(d.category) + '" data-dept="' + _attr(d.name) + '" data-name="' + _attr(p.name) + '">'
          + _ebEsc(p.name) + ' (' + _ebEsc(p.employee_id) + ') · Level ' + _ebEsc(p.level) + '</option>').join('') + '</optgroup>').join('')
        + '</select><button class="btn" data-testid="tk-desk-hand-over" onclick="tkDeskHandOver(' + _catArg(id) + ')" style="background:#7C3AED;color:#fff;border:none;border-radius:8px;padding:8px 14px;font-weight:700;font-size:12.5px">Hand over</button></div>'
        + '<div style="font-size:11.5px;color:#6B7280;margin-top:5px" data-testid="tk-desk-hand-over-hint">Hand over = the ticket was raised under the wrong department. That department becomes the owner: the ticket shows under it and escalates by its levels. The new handler, the store and the present handler are told.</div>';
    } else if (!(a.hand_over || {}).ok) body += '<div style="font-size:11.5px;color:#9CA3AF;margin-top:6px" data-testid="tk-desk-hand-over-why">Hand over: ' + _ebEsc((a.hand_over || {}).why || '') + '</div>';
    h += sec('Actions · admins and Mr. Javeed', body, 'tk-desk-actions');
  } else h += '<p style="font-size:12px;color:#6B7280;margin-top:10px" data-testid="tk-desk-readonly">Only admins and Mr. Javeed can remind, escalate, approve on behalf, reassign or hand over from here.</p>';
  // pt.595/596 — IT (Mr. Mansoor) asks one or several leaders (once per ticket, everyone must approve); back to the same IT person
  const ex = t.extra_approval && t.extra_approval.state === 'waiting' ? t.extra_approval : null;
  const ppl = x => (x.approvers && x.approvers.length) ? x.approvers : [{employee_id: x.approver_id, name: x.approver_name, state: x.state === 'waiting' ? 'waiting' : x.state, by_name: x.decided_by_name, at: x.decided_at, reason: x.reason}];
  const pRow = (p, tid) => {
    const c = {approved: '#047857', rejected: '#B91C1C'}[p.state] || '#6D28D9', ic = {approved: '✔', rejected: '✖'}[p.state] || '⏳';
    return '<div data-testid="' + tid + '" style="font-size:12.5px;padding:2px 0;color:' + c + '">' + ic + ' <b>' + _ebEsc(p.name) + '</b> · ' + _ebEsc(p.state) + (p.state !== 'waiting' ? '<span style="color:#6B7280"> · ' + _ebEsc(p.by_name || p.name) + ' · ' + fmtDate(p.at) + (p.reason ? ' · ' + _ebEsc(p.reason) : '') + '</span>' : '') + '</div>';
  };
  const exHist = (t.extra_approvals || []).map((x, i) => '<div data-testid="tk-extra-hist-' + i + '" style="padding:6px 0;border-top:1px solid #F3F4F6"><div style="font-size:12.5px;font-weight:700;color:' + (x.state === 'approved' ? '#047857' : '#B91C1C') + '">' + (x.state === 'approved' ? '✔' : '✖') + ' Extra approval ' + _ebEsc(x.state) + (ppl(x).length > 1 && x.state === 'approved' ? ' by everyone' : '') + ' · ' + fmtDate(x.decided_at) + '</div>'
    + ppl(x).map((p, j) => pRow(p, 'tk-extra-hist-' + i + '-' + j)).join('') + '<div style="font-size:12px;color:#6B7280">Asked by ' + _ebEsc(x.requested_by_name) + ': ' + _ebEsc(x.note) + '</div></div>').join('');
  if (ex || exHist || t.can_ask_extra) {
    let b = '';
    if (ex) {
      const all = ppl(ex), left = all.filter(p => p.state === 'waiting').length;
      b = '<div data-testid="tk-extra-waiting" style="padding:10px 12px;border-radius:10px;background:#FAF5FF;margin-bottom:8px;font-size:12.5px"><b style="color:#6D28D9">' + (all.length > 1 ? 'Waiting for ' + left + ' of ' + all.length + ' approvals — everyone must approve' : 'Waiting for ' + _ebEsc(all[0].name)) + '</b> · asked by ' + _ebEsc(ex.requested_by_name) + ' · ' + fmtDate(ex.requested_at)
        + all.map((p, j) => pRow(p, 'tk-extra-person-' + j)).join('') + '<div style="color:#4C1D95;font-style:italic">“' + _ebEsc(ex.note) + '”</div></div>';
    }
    b += exHist;
    if (t.can_ask_extra) b += '<p style="font-size:12px;color:#6B7280;margin:6px 0">Tick one or several people. They are all asked at once (app, portal, WhatsApp) and <b>everyone must approve</b>; then it comes straight back to ' + _ebEsc(t.assigned_to_name || 'IT') + '. If anyone rejects, it closes as rejected. Only once per ticket.</p>'
      + '<input id="tk-extra-q" data-testid="tk-extra-q" data-keep-case="1" placeholder="Search name, ID, store…" oninput="tkExtraFilter()" style="padding:7px;border:1px solid #ddd;border-radius:8px;font-size:12.5px;width:100%;margin-bottom:6px;text-transform:none">'
      + '<div id="tk-extra-list" data-testid="tk-extra-list" style="max-height:200px;overflow:auto;border:1px solid #E5E7EB;border-radius:8px;padding:4px 8px"><p style="color:#9CA3AF;font-size:12px">Loading leaders…</p></div>'
      + '<div id="tk-extra-picked" data-testid="tk-extra-picked" style="font-size:12px;color:#6D28D9;font-weight:700;margin-top:6px"></div>'
      + '<textarea id="tk-extra-note" data-testid="tk-extra-note" data-keep-case="1" rows="2" placeholder="Why more approval is needed (e.g. costly laptop)" style="width:100%;padding:8px;border:1px solid #ddd;border-radius:8px;font-size:12.5px;margin:8px 0;text-transform:none"></textarea>'
      + '<div id="tk-extra-err" data-testid="tk-extra-err" style="display:none;color:#B91C1C;font-size:12.5px;font-weight:600;margin-bottom:6px"></div>'
      + '<button class="btn" data-testid="tk-extra-ask" onclick="tkAskExtra(' + _catArg(id) + ')" style="background:#6D28D9;color:#fff;border:none;border-radius:8px;padding:8px 14px;font-weight:700;font-size:12.5px">Ask for approval</button>';
    h += sec('More approval', b, 'tk-desk-extra');
  }
  const tl = t.timeline || {};
  const icon = {done: ['✔', '#047857'], current: ['●', '#B45309'], todo: ['○', '#9CA3AF'], skipped: ['–', '#9CA3AF'], failed: ['✖', '#B91C1C']};
  h += sec('Progress' + (tl.sentence ? ' · ' + _ebEsc(tl.sentence) : ''), (tl.steps || []).map((st, i) => {
    const [ic, c] = icon[st.state] || icon.todo;
    return '<div data-testid="tk-step-' + i + '" style="display:flex;gap:10px;padding:7px 0;border-left:2px solid ' + (st.state === 'todo' ? '#E5E7EB' : c) + ';margin-left:8px;padding-left:12px' + (st.state === 'current' ? ';background:#FFFBEB' : '') + '"><b style="color:' + c + ';width:14px">' + ic + '</b><div><div style="font-weight:700;font-size:13px;color:' + (st.state === 'todo' ? '#9CA3AF' : '#111827') + '">' + _ebEsc(st.label) + '</div><div style="font-size:12px;color:#6B7280">' + _ebEsc([st.by, st.at, st.detail].filter(Boolean).join(' · ')) + '</div></div></div>';
  }).join('') || '<p style="color:#9CA3AF;font-size:12.5px">No progress recorded.</p>', 'tk-desk-progress');
  const fp = t.fix_photos || {};
  if (fp.before && fp.after) {
    const img = (k, l, c) => '<div style="flex:1;text-align:center"><div style="font-size:11px;font-weight:800;color:' + c + '">' + l + '</div>' + _tkPhoto(id, fp[k].attachment_id, 'tk-desk-photo-' + k, 220) + '</div>';
    h += sec('Before / after', '<div style="display:flex;gap:10px">' + img('before', 'BEFORE', '#B45309') + img('after', 'AFTER', '#047857') + '</div>', 'tk-desk-photos');
  }
  const esc = (t.escalation_history || []).map(e => '<div style="font-size:12.5px;color:#9A3412;padding:3px 0">↑ Level ' + e.level + ' · <b>' + _ebEsc(e.employee_name || e.employee_id) + '</b> · ' + fmtDate(e.escalated_at) + (e.reason ? ' · ' + _ebEsc(e.reason) : '') + '</div>').join('');
  const mails = (t.confirm_mails || []).map(x => '<div style="font-size:12.5px;color:#115E59;padding:3px 0">✉ ' + _ebEsc(x.stage) + ' → ' + _ebEsc((x.to || []).join(', ') || '—') + ((x.cc || []).length ? ' (copy ' + _ebEsc(x.cc.join(', ')) + ')' : '') + ' · ' + fmtDate(x.at) + ' · ' + _ebEsc(x.status) + '</div>').join('');
  const rem = (t.desk_reminders || []).map(x => '<div style="font-size:12.5px;color:#92400E;padding:3px 0">⏰ ' + fmtDate(x.at) + ' · ' + _ebEsc(x.by_name) + ' → ' + _ebEsc(x.to) + (x.note ? ' · ' + _ebEsc(x.note) : '') + '</div>').join('');
  if (esc || mails || rem) h += sec('Reminders · escalations · store e-mails', rem + esc + mails, 'tk-desk-chasers');
  const acts = act.slice().sort((x, y) => new Date(y.created_at || 0) - new Date(x.created_at || 0)).slice(0, 20);
  h += sec('Activity · latest ' + acts.length, acts.map(x => '<div style="font-size:12.5px;padding:5px 0;border-bottom:1px solid #F3F4F6' + (x.action === 'approve_refused' ? ';color:#B91C1C' : '') + '"><b>' + _ebEsc(x.performed_by_name || x.performed_by || '') + '</b> · ' + _ebEsc(String(x.action || '').replace(/_/g, ' ')) + ' · <span style="color:#6B7280">' + fmtDate(x.created_at) + '</span><div style="color:#4B5563">' + _ebEsc(x.details || '') + '</div></div>').join('') || '<p style="color:#9CA3AF">No activity.</p>', 'tk-desk-activity');
  return h;
}

async function tkDeskAct(id, kind) {
  const body = {note: (document.getElementById('tk-desk-note') || {}).value || ''};
  if (kind === 'reassign') {
    body.to = (document.getElementById('tk-desk-to') || {}).value || '';
    if (!body.to) return tkOpen(id, {ok: false, text: 'Pick who should take the ticket'});
  }
  const ask = {remind: 'Send the reminder now?', escalate: 'Escalate this ticket to the next level now?', approve: 'Approve this ticket on the approver\'s behalf? It moves on to the next step straight away.', reassign: 'Move this ticket to the selected person? They must press Start Work again.'};
  if (!confirm(ask[kind])) return;
  document.querySelectorAll('#tk-desk-panel button').forEach(b => { b.disabled = true; });
  try {
    const r = await fetch(API + '/ticket-desk/' + encodeURIComponent(id) + '/' + kind, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkOpen(id, {ok: true, text: d.message || 'Done'});
  } catch (e) { await tkOpen(id, {ok: false, text: e.message}); }
}

// pt.649 — hand the ticket over to another department's person (same rule and messages as 'Hand over' in the app)
async function tkDeskHandOver(id) {
  const sel = document.getElementById('tk-desk-ho'), o = sel && sel.selectedOptions[0];
  if (!o || !o.value) return tkOpen(id, {ok: false, text: 'Pick the department and the person who should take the ticket'});
  if (!confirm('Hand this ticket over to ' + o.dataset.name + ' (' + o.dataset.dept + ')?\n\nThat department becomes the owner of the ticket. ' + o.dataset.name.split(' ')[0] + ' is told now and must press Start Work.')) return;
  const body = {target_id: o.value, category: o.dataset.cat, note: (document.getElementById('tk-desk-note') || {}).value || ''};
  document.querySelectorAll('#tk-desk-panel button').forEach(b => { b.disabled = true; });
  try {
    const r = await fetch(API + '/tickets/' + encodeURIComponent(id) + '/hand-over', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkOpen(id, {ok: true, text: d.message || 'Handed over'});
  } catch (e) { await tkOpen(id, {ok: false, text: e.message}); }
}

async function tkExtraLeaders(id) {
  const box = document.getElementById('tk-extra-list'); if (!box) return;
  try {
    const r = await fetch(API + '/tickets/' + encodeURIComponent(id) + '/extra-approval/leaders', {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    box.innerHTML = (d.leaders || []).map(p => '<label data-extra-row="' + _ebEsc((p.name + ' ' + p.employee_id + ' ' + (p.designation || '') + ' ' + (p.branch || '')).toLowerCase()) + '" style="display:flex;gap:8px;align-items:center;padding:4px 0;font-size:12.5px;cursor:pointer"><input type="checkbox" class="tk-extra-cb" value="' + _ebEsc(p.employee_id) + '" data-name="' + _ebEsc(p.name) + '" data-testid="tk-extra-cb-' + _ebEsc(p.employee_id) + '" onchange="tkExtraPicked()"> <span><b>' + _ebEsc(p.name) + '</b> (' + _ebEsc(p.employee_id) + ')' + (p.designation ? ' · ' + _ebEsc(p.designation) : '') + (p.branch ? ' · ' + _ebEsc(p.branch) : '') + '</span></label>').join('') || '<p style="color:#9CA3AF;font-size:12px">No leaders found.</p>';
  } catch (e) { box.innerHTML = '<p style="color:#B91C1C;font-size:12px">' + _ebEsc(e.message) + '</p>'; }
}
function tkExtraFilter() {
  const q = ((document.getElementById('tk-extra-q') || {}).value || '').trim().toLowerCase();
  document.querySelectorAll('[data-extra-row]').forEach(el => { el.style.display = !q || el.getAttribute('data-extra-row').includes(q) ? 'flex' : 'none'; });
}
function tkExtraPicked() {
  const n = Array.from(document.querySelectorAll('.tk-extra-cb:checked')).map(x => x.getAttribute('data-name').split(' ')[0]);
  const el = document.getElementById('tk-extra-picked'); if (el) el.textContent = n.length ? n.length + ' picked: ' + n.join(', ') : '';
}
async function tkAskExtra(id) {
  const ids = Array.from(document.querySelectorAll('.tk-extra-cb:checked')).map(x => x.value), note = ((document.getElementById('tk-extra-note') || {}).value || '').trim();
  const err = document.getElementById('tk-extra-err');
  const say = m => { if (err) { err.textContent = m; err.style.display = m ? '' : 'none'; } };
  if (!ids.length) return say('Tick at least one person who should approve');
  if (note.length < 5) return say('Say why more approval is needed (a few words)');
  say('');
  if (!confirm(ids.length > 1 ? 'Ask these ' + ids.length + ' people? Everyone must approve before IT continues.' : 'Ask for this approval? The ticket waits before IT continues.')) return;
  try {
    const r = await fetch(API + '/tickets/' + encodeURIComponent(id) + '/extra-approval', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({approver_ids: ids, note})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    await tkOpen(id, {ok: true, text: d.message || 'Asked'});
  } catch (e) { say(e.message); }
}

async function tkLeaderboard() {
  const out = document.getElementById('tk-lb'); if (!out) return;
  const month = (document.getElementById('tk-lb-month') || {}).value || '';
  try {
    const r = await fetch(API + '/tickets/escalation/rating-leaderboard' + (month ? '?month=' + encodeURIComponent(month) : ''), {cache: 'no-store'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    const mi = document.getElementById('tk-lb-month'); if (mi && !mi.value) mi.value = d.month;
    const me = String((currentUser && currentUser.employee_id) || '');
    let h = '<p style="font-size:12px;color:#6B7280;margin-bottom:8px">' + _ebEsc(d.rule) + ' · low = ' + d.low_max + '★ or less</p>';
    if (!d.full) {
      h += d.mine ? '<div data-testid="tk-lb-mine" style="padding:14px;border-radius:10px;background:#FDF2F5;font-size:14px">Your rank: <b style="font-size:20px;color:#C04365">#' + d.mine.rank + '</b> of ' + d.of + ' · ★ ' + d.mine.avg + ' from ' + d.mine.rated + ' rating' + (d.mine.rated === 1 ? '' : 's') + '</div>'
        : '<p data-testid="tk-lb-empty" style="color:#888;font-size:13px">No store ratings for you in ' + _ebEsc(d.month) + ' yet.</p>';
      out.innerHTML = h; return;
    }
    if (!(d.rows || []).length) { out.innerHTML = h + '<p data-testid="tk-lb-empty" style="color:#888;font-size:13px">No store ratings in ' + _ebEsc(d.month) + ' yet.</p>'; return; }
    h += '<table data-testid="tk-lb-table" style="width:100%;font-size:13px"><tr><th>Rank</th><th>IT person</th><th>Average</th><th>Ratings</th><th>5 ★</th><th>Low</th></tr>';
    d.rows.forEach(x => {
      h += '<tr data-testid="tk-lb-row-' + _ebEsc(x.employee_id) + '" style="' + (x.employee_id === me ? 'background:#FDF2F5;font-weight:700' : '') + '"><td><b>' + '#' + x.rank + '</b></td><td>' + _ebEsc(x.name) + ' <span style="color:#9CA3AF">(' + _ebEsc(x.employee_id) + ')</span></td><td>★ ' + x.avg + '</td><td>' + x.rated + '</td><td>' + x.five + '</td><td style="color:' + (x.low ? '#B91C1C' : '#9CA3AF') + '">' + x.low + '</td></tr>';
    });
    out.innerHTML = h + '</table>';
  } catch (e) { out.innerHTML = '<p style="color:#B91C1C" data-testid="tk-lb-error">' + _ebEsc(e.message) + '</p>'; }
}


// pt.594 — Before / after gallery: the last 20 finished tickets of one store, so repeat faults stand out
function _tkPhoto(tid, aid, testid, h) {
  if (!aid) return '<div style="height:' + h + 'px;border:1px dashed #E5E7EB;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#9CA3AF;font-size:11px">no photo</div>';
  const u = API + '/tickets/' + encodeURIComponent(tid) + '/attachments/' + encodeURIComponent(aid);
  const src = typeof authUrl === 'function' ? authUrl(u) : u;
  return '<a href="' + src + '" target="_blank"><img data-testid="' + testid + '" src="' + src + '" loading="lazy" style="width:100%;height:' + h + 'px;object-fit:cover;border:1px solid #E5E7EB;border-radius:8px;margin-top:4px;background:#F9FAFB"></a>';
}
async function tkGallery(pick) {
  const card = document.getElementById('tk-gal-card'), out = document.getElementById('tk-gal'), sel = document.getElementById('tk-gal-store');
  if (!card || !out) return;
  const store = pick !== undefined ? pick : (sel && sel.value) || '';
  try {
    if (typeof _dlStale === 'function' && _dlStale()) await _refreshDownloadToken();
    const r = await fetch(API + '/ticket-desk/gallery' + (store ? '?store=' + encodeURIComponent(store) : ''), {cache: 'no-store'});
    if (r.status === 403) { card.remove(); return; }
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'HTTP ' + r.status);
    card.style.display = '';
    if (sel) sel.innerHTML = (d.stores || []).map(x => '<option value="' + _ebEsc(x.store) + '"' + (x.store === d.store ? ' selected' : '') + '>' + _ebEsc(x.store) + ' (' + x.count + ')</option>').join('') || '<option value="">No stores yet</option>';
    if (!(d.items || []).length) { out.innerHTML = '<p data-testid="tk-gal-empty" style="color:#888;font-size:13px">No finished tickets with before / after photos yet — they appear here as IT finishes tickets.</p>'; return; }
    let h = (d.repeats || []).length ? '<div data-testid="tk-gal-repeats" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px"><span style="font-size:12px;color:#92400E;font-weight:700">Repeats in this list:</span>' + d.repeats.map(x => '<span style="background:#FEF3C7;color:#92400E;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700">' + _ebEsc(x.type) + ' × ' + x.count + '</span>').join('') + '</div>' : '';
    h += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px">';
    d.items.forEach(x => {
      h += '<div data-testid="tk-gal-item-' + _ebEsc(x.ticket_id) + '" style="border:1px solid #F3E8EC;border-radius:10px;padding:10px;background:#fff">'
        + '<div style="display:flex;justify-content:space-between;gap:6px"><a href="#" onclick="tkOpen(' + _catArg(x.ticket_id) + ');return false;" style="font-weight:800;color:#C04365;font-size:12.5px">' + _ebEsc(x.ticket_id) + '</a><span style="font-size:11.5px;color:#6B7280">' + _ebEsc(x.resolved_ddmm) + '</span></div>'
        + '<div style="font-size:12.5px;font-weight:600;margin:2px 0" title="' + _ebEsc(x.notes) + '">' + _ebEsc(x.type_name || x.title) + '</div>'
        + '<div style="font-size:11.5px;color:#6B7280">' + _ebEsc(x.by) + (x.rating ? ' · ★ ' + x.rating : '') + '</div>'
        + '<div style="display:flex;gap:6px;margin-top:4px"><div style="flex:1"><div style="font-size:10px;font-weight:800;color:#B45309">BEFORE</div>' + _tkPhoto(x.ticket_id, x.before, 'tk-gal-before-' + x.ticket_id, 110) + '</div>'
        + '<div style="flex:1"><div style="font-size:10px;font-weight:800;color:#047857">AFTER</div>' + _tkPhoto(x.ticket_id, x.after, 'tk-gal-after-' + x.ticket_id, 110) + '</div></div></div>';
    });
    out.innerHTML = h + '</div>';
  } catch (e) { card.style.display = ''; out.innerHTML = '<p style="color:#B91C1C" data-testid="tk-gal-error">' + _ebEsc(e.message) + '</p>'; }
}


// ===== pt.647 — All Tickets: search · store / employee / department / status / priority filters · sortable columns · counts per store and per employee =====
const TK_PRI_RANK = {critical: 0, high: 1, medium: 2, low: 3};
const TK_PRI_COL = {critical:'#EF4444', high:'#F97316', medium:'#F59E0B', low:'#10B981'};
const TK_BUCKET_LABEL = {open: 'Open (not finished)', approval: 'Waiting approval', team: 'With the team', store: 'Waiting store confirmation', done: 'Resolved / closed', other: 'Rejected / cancelled'};
const TK_LIST_COLS = [['id', 'Ticket ID'], ['subject', 'Subject'], ['raised', 'Created By'], ['store', 'Store'], ['dept', 'Department'], ['priority', 'Priority'], ['status', 'Status'], ['created', 'Created'], ['with', 'Now with']];
const _tkSlug = v => String(v == null ? '' : v).replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'none';
function _tkBucket(st) { return st === 'pending_approval' ? 'approval' : TK_WITH_TEAM.includes(st) ? 'team' : st === 'pending_confirmation' ? 'store' : (st === 'resolved' || st === 'closed') ? 'done' : 'other'; }
function _tkIsOpen(t) { return t._bucket !== 'done' && t._bucket !== 'other'; }
function _tkListState() { return window._tkList || (window._tkList = {q: '', store: '', raised: '', handler: '', dept: '', bucket: '', priority: '', from: '', to: '', sort: 'created', dir: -1, shown: 100, empQ: '', empAll: false}); }

// who raised it · who handles it (the person it is assigned to, and whoever must approve it right now) · the words the search looks through
function tkListPrep(tickets, users) {
  const nameOf = {};
  (users || []).forEach(u => { nameOf[String(u.employee_id)] = u.name; });
  tickets.forEach(t => {
    t._store = String(t.store_name || t.store_id || '').trim().toUpperCase() || 'NO STORE';
    t._dept = t.department || t.routed_to_department || 'Unassigned';
    t._raisedId = String(t.created_by || '');
    t._raised = nameOf[t._raisedId] || t.created_by_name || t._raisedId || '-';
    const h = [];
    const add = (id, name) => { id = String(id || ''); if (id && !h.some(x => x[0] === id)) h.push([id, nameOf[id] || name || id]); };
    add(t.assigned_to, t.assigned_to_name);
    if (t.status === 'pending_approval') { add(t.pending_approval_by, t.pending_approval_by_name); (t.pending_approval_ids || []).forEach(id => add(id)); }
    t._handlers = h;
    t._bucket = _tkBucket(t.status);
    t._day = _tkDay(t.created_at);   // the day it was created, UAE time
    t._subject = t.subject || t.title || '-';
    t._hay = [t.ticket_id, t._subject, t.type_name, t._raised, t._raisedId, t._store, t._dept, String(t.status || '').replace(/_/g, ' '), t.priority, (t.waiting || {}).name].concat(h.map(x => x[0] + ' ' + x[1])).join(' ').toLowerCase();
  });
  return tickets;
}

// the tiles on top, By Department and By Store — of the tickets created in the chosen period
function tkStatsRender() {
  const d = window._tkData;
  if (!d) return;
  const rows = _tkPeriodRows(), n = k => rows.filter(t => t._bucket === k).length, put = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
  const critical = rows.filter(t => (t.priority === 'critical' || t.priority === 'high') && !['resolved', 'closed', 'rejected', 'cancelled'].includes(t.status)).length;
  let html = '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin-bottom:20px">';
  [['Total tickets', rows.length, '#3B82F6', '#F0F9FF', 'total'], ['Waiting approval', n('approval'), '#B45309', '#FEF3C7', 'approval'], ['With the team', n('team'), '#2563EB', '#DBEAFE', 'team'],
   ['Waiting store confirmation', n('store'), '#0F766E', '#CCFBF1', 'store'], ['Resolved / closed', n('done'), '#10B981', '#D1FAE5', 'done'], ['High priority open', critical, '#EF4444', '#FEE2E2', 'high']].forEach(([l, v, col, bg, k]) => {
    html += '<div style="text-align:center;padding:16px;background:' + bg + ';border-radius:8px" data-testid="tk-stat-' + k + '"><h2 style="color:' + col + ';margin:0">' + v + '</h2><p style="color:#666;font-size:12px;margin:4px 0 0">' + l + '</p></div>';
  });
  put('tk-stats-box', html + '</div>');
  const pill = (v, bg, col) => '<td><span style="background:' + bg + ';color:' + col + ';padding:2px 8px;border-radius:4px;font-size:12px">' + v + '</span></td>';
  const table = (key, field, head, byTotal) => {
    const m = {};
    rows.forEach(t => { const r = m[t[field]] || (m[t[field]] = {approval: 0, team: 0, store: 0, done: 0, other: 0, total: 0}); r.total++; r[t._bucket]++; });
    const keys = Object.keys(m).sort((a, b) => (byTotal ? m[b].total - m[a].total : 0) || a.localeCompare(b));
    if (!keys.length) return '<p style="color:#999;font-size:13px" data-testid="tk-' + key + '-none">No tickets in this period.</p>';
    let h = '<table data-testid="tk-' + key + '-table"><tr><th>' + head + '</th><th>Total</th><th>Waiting approval</th><th>With the team</th><th>Waiting store</th><th>Resolved / closed</th></tr>';
    keys.forEach(k => {
      const r = m[k];
      h += '<tr style="cursor:pointer" title="Show these tickets" onclick="tkListPick(\'' + key + '\',' + _catArg(k) + ')" data-testid="tk-' + key + '-row-' + _tkSlug(k) + '"><td><strong>' + _ebEsc(k) + '</strong></td><td data-testid="tk-' + key + '-total-' + _tkSlug(k) + '">' + r.total + '</td>'
        + pill(r.approval, '#FEF3C7', '#92400E') + pill(r.team, '#DBEAFE', '#1D4ED8') + pill(r.store, '#CCFBF1', '#115E59') + pill(r.done, '#D1FAE5', '#065F46') + '</tr>';
    });
    return h + '</table>';
  };
  put('tk-dept-box', '<h4 style="color:#C04365;margin:16px 0 8px">By Department</h4>' + table('dept', '_dept', 'Department', false));
  put('tk-store-box', '<h4 style="color:#C04365;margin:20px 0 4px">By Store</h4><p style="font-size:12px;color:#6B7280;margin:0 0 8px">Tap a store, an employee or a department to see only those tickets in the list below.</p>' + table('store', '_store', 'Store', true));
}

function tkEmpHeadHtml() {
  return '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:20px 0 8px"><h4 style="color:#C04365;margin:0;flex:1">By Employee</h4>'
    + '<input id="tk-emp-find" data-testid="tk-emp-find" placeholder="Find an employee — name or ID" value="' + _attr(_tkListState().empQ) + '" oninput="tkEmpFind(this.value)" style="padding:7px 10px;border:1px solid #E5E7EB;border-radius:8px;font-size:13px;width:260px;max-width:100%"></div>'
    + '<div id="tk-emp-box" data-testid="tk-emp-box"></div>';
}

function tkEmpFind(v) { const s = _tkListState(); s.empQ = v; tkEmpRender(); }
function tkEmpAll() { const s = _tkListState(); s.empAll = !s.empAll; tkEmpRender(); }
function tkEmpRender() {
  const box = document.getElementById('tk-emp-box'), d = window._tkData, s = _tkListState();
  if (!box || !d) return;
  const raised = {}, handled = {};
  const bump = (map, id, name, t, extra) => { const r = map[id] || (map[id] = Object.assign({id, name, total: 0, open: 0, done: 0}, extra || {})); r.total++; if (_tkIsOpen(t)) r.open++; else if (t._bucket === 'done') r.done++; };
  _tkPeriodRows().forEach(t => {
    if (t._raisedId) bump(raised, t._raisedId, t._raised, t, {store: t._store});
    t._handlers.forEach(h => bump(handled, h[0], h[1], t));
  });
  const q = s.empQ.trim().toLowerCase();
  const rows = map => Object.values(map).filter(r => !q || (r.name + ' ' + r.id).toLowerCase().includes(q)).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
  const num = (v, col) => '<td style="text-align:center' + (col && v ? ';font-weight:800;color:' + col : '') + '">' + v + '</td>';
  const table = (key, title, hint, list, storeCol) => {
    const shown = s.empAll || q ? list : list.slice(0, 10);
    let h = '<div style="flex:1;min-width:320px"><div style="font-size:13px;font-weight:800;color:#374151;margin-bottom:2px">' + title + ' <span style="font-weight:600;color:#9CA3AF" data-testid="tk-' + key + '-people">· ' + list.length + (list.length === 1 ? ' person' : ' people') + '</span></div><div style="font-size:11.5px;color:#6B7280;margin-bottom:6px">' + hint + '</div>';
    if (!list.length) return h + '<p style="color:#999;font-size:13px" data-testid="tk-' + key + '-empty">Nobody found.</p></div>';
    h += '<table data-testid="tk-' + key + '-table"><tr><th>Employee</th>' + (storeCol ? '<th>Store</th>' : '') + '<th style="text-align:center">Tickets</th><th style="text-align:center">Open now</th><th style="text-align:center">Resolved / closed</th></tr>';
    shown.forEach(r => {
      const on = s[key] === r.id;
      h += '<tr style="cursor:pointer' + (on ? ';background:#FDF2F5' : '') + '" title="Show these tickets" onclick="tkListPick(\'' + key + '\',' + _catArg(r.id) + ')" data-testid="tk-' + key + '-row-' + _tkSlug(r.id) + '"><td><strong>' + _ebEsc(r.name) + '</strong> <span style="color:#9CA3AF;font-size:11px">' + _ebEsc(r.id) + '</span></td>'
        + (storeCol ? '<td style="font-size:12px">' + _ebEsc(r.store || '') + '</td>' : '') + '<td style="text-align:center;font-weight:800" data-testid="tk-' + key + '-total-' + _tkSlug(r.id) + '">' + r.total + '</td>' + num(r.open, '#B45309') + num(r.done, '#047857') + '</tr>';
    });
    h += '</table>';
    if (!q && list.length > 10) h += '<button class="btn" onclick="tkEmpAll()" data-testid="tk-' + key + '-all" style="margin-top:6px;padding:4px 12px;font-size:12px">' + (s.empAll ? 'Show the top 10' : 'Show all ' + list.length) + '</button>';
    return h + '</div>';
  };
  box.innerHTML = '<div style="display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start">'
    + table('raised', 'Raised by', 'Who created the ticket', rows(raised), true)
    + table('handler', 'Handled by', 'Who it is assigned to, or who must approve it now', rows(handled), false) + '</div>';
}

// tap a count row (or tap it again to undo): the list below shows only those tickets
function tkListPick(key, value) {
  const s = _tkListState();
  s[key] = s[key] === value ? '' : value; s.shown = 100;
  tkEmpRender(); tkListRender(true);
  const a = document.getElementById('tk-list-anchor'); if (a && a.scrollIntoView) a.scrollIntoView({behavior: 'smooth', block: 'start'});
}
function tkListSet(key, value) { const s = _tkListState(); s[key] = value; s.shown = 100; if (key !== 'q') tkEmpRender(); tkListRender(key !== 'q'); }
function tkListClear() { const s = _tkListState(); Object.assign(s, {q: '', store: '', raised: '', handler: '', dept: '', bucket: '', priority: '', shown: 100}); tkEmpRender(); tkListRender(true); }
function tkListSort(col) { const s = _tkListState(); if (s.sort === col) s.dir = -s.dir; else { s.sort = col; s.dir = (col === 'created') ? -1 : 1; } tkListRender(false); }
function tkListMore() { _tkListState().shown += 100; tkListRender(false); }

function _tkListRows() {
  const d = window._tkData, s = _tkListState();
  const words = s.q.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = _tkPeriodRows().filter(t => (!s.store || t._store === s.store) && (!s.raised || t._raisedId === s.raised) && (!s.handler || t._handlers.some(h => h[0] === s.handler)) && (!s.dept || t._dept === s.dept)
    && (!s.bucket || (s.bucket === 'open' ? _tkIsOpen(t) : t._bucket === s.bucket)) && (!s.priority || (t.priority || 'medium') === s.priority) && words.every(w => t._hay.includes(w)));
  const txt = (a, b) => String(a || '').localeCompare(String(b || ''), undefined, {numeric: true, sensitivity: 'base'});
  const cmp = {id: (a, b) => txt(a.ticket_id, b.ticket_id), subject: (a, b) => txt(a._subject, b._subject), raised: (a, b) => txt(a._raised, b._raised), store: (a, b) => txt(a._store, b._store), dept: (a, b) => txt(a._dept, b._dept),
    priority: (a, b) => (TK_PRI_RANK[a.priority || 'medium'] ?? 9) - (TK_PRI_RANK[b.priority || 'medium'] ?? 9), status: (a, b) => txt(a.status, b.status),
    created: (a, b) => new Date(a.created_at || 0) - new Date(b.created_at || 0), with: (a, b) => txt((a.waiting || {}).name || '\uffff', (b.waiting || {}).name || '\uffff')}[s.sort] || (() => 0);
  return rows.sort((a, b) => s.dir * cmp(a, b) || new Date(b.created_at || 0) - new Date(a.created_at || 0));
}

// the name behind a chosen filter value (also when no ticket of the period carries it)
function _tkLabel(key, v) {
  const d = window._tkData;
  if (key === 'raised') return (d.tickets.find(t => t._raisedId === v) || {})._raised || v;
  if (key === 'handler') { let nm = v; d.tickets.some(t => t._handlers.some(h => h[0] === v && ((nm = h[1]) || true))); return nm; }
  return key === 'bucket' ? TK_BUCKET_LABEL[v] || v : key === 'priority' ? v.charAt(0).toUpperCase() + v.slice(1) : v;
}

function _tkListBarHtml() {
  const s = _tkListState(), rows = _tkPeriodRows();
  const uniq = (key, pairs) => { const m = {}; pairs.forEach(([v, label]) => { if (v) (m[v] = m[v] || {v, label, n: 0}).n++; }); if (s[key] && !m[s[key]]) m[s[key]] = {v: s[key], label: _tkLabel(key, s[key]), n: 0}; return Object.values(m).sort((a, b) => a.label.localeCompare(b.label)); };
  const sel = (key, all, opts) => '<select data-testid="tk-list-' + key + '" onchange="tkListSet(\'' + key + '\', this.value)" style="padding:7px 8px;border:1px solid ' + (s[key] ? '#C04365' : '#E5E7EB') + ';border-radius:8px;font-size:12.5px;max-width:210px;background:' + (s[key] ? '#FDF2F5' : '#fff') + '">'
    + '<option value="">' + all + '</option>' + opts.map(o => '<option value="' + _attr(o.v) + '"' + (s[key] === o.v ? ' selected' : '') + '>' + _ebEsc(o.label) + (o.n != null ? ' (' + o.n + ')' : '') + '</option>').join('') + '</select>';
  const handlers = []; rows.forEach(t => t._handlers.forEach(h => handlers.push([h[0], h[1]])));
  return '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px">'
    + '<input id="tk-list-search" data-testid="tk-list-search" placeholder="Search — ticket number, subject, employee name or ID, store" value="' + _attr(s.q) + '" oninput="tkListSet(\'q\', this.value)" style="flex:1;min-width:260px;padding:8px 11px;border:1px solid #E5E7EB;border-radius:8px;font-size:13px">'
    + sel('store', 'All stores', uniq('store', rows.map(t => [t._store, t._store])))
    + sel('raised', 'Raised by — anyone', uniq('raised', rows.map(t => [t._raisedId, t._raised])))
    + sel('handler', 'Handled by — anyone', uniq('handler', handlers))
    + sel('dept', 'All departments', uniq('dept', rows.map(t => [t._dept, t._dept])))
    + sel('bucket', 'Any status', Object.keys(TK_BUCKET_LABEL).map(k => ({v: k, label: TK_BUCKET_LABEL[k]})))
    + sel('priority', 'Any priority', ['critical', 'high', 'medium', 'low'].map(k => ({v: k, label: k.charAt(0).toUpperCase() + k.slice(1)})))
    + '<button class="btn" onclick="tkListClear()" data-testid="tk-list-clear" style="padding:6px 12px;font-size:12px">Clear</button>'
    + '<button class="btn" onclick="tkListExcel(this)" data-testid="tk-list-excel" title="Download the tickets of this list — after the search, the filters and the period — as an Excel sheet" style="padding:6px 12px;font-size:12px;background:#166534;color:#fff">⬇ Download Excel</button>'
    + '<span id="tk-list-count" data-testid="tk-list-count" style="font-size:12.5px;color:#6B7280;font-weight:700"></span></div>';
}

function tkListRender(withBar) {
  const d = window._tkData, s = _tkListState(), box = document.getElementById('tk-list-box');
  if (!d || !box) return;
  const bar = document.getElementById('tk-list-bar');
  if (withBar && bar) bar.innerHTML = _tkListBarHtml();
  const rows = _tkListRows(), cnt = document.getElementById('tk-list-count');
  if (cnt) cnt.textContent = rows.length === d.tickets.length ? d.tickets.length + ' tickets' : rows.length + ' of ' + d.tickets.length + ' tickets';
  const xl = document.querySelector('[data-testid="tk-list-excel"]');
  if (xl) { xl.disabled = !rows.length; xl.style.opacity = rows.length ? '1' : '.45'; }
  if (!rows.length) { box.innerHTML = '<p style="text-align:center;padding:20px;color:#999" data-testid="tk-list-empty">No ticket matches — change the search or the filters, or press Clear' + (_tkPeriodWords() ? '. Only tickets ' + _tkPeriodWords() + ' are looked at — press “All time” for every ticket.' : '.') + '</p>'; return; }
  const arrow = col => s.sort === col ? (s.dir > 0 ? ' ▲' : ' ▼') : '';
  let html = '<table data-testid="tk-all-table"><tr>' + (d.canDel ? '<th style="width:28px"></th>' : '')
    + TK_LIST_COLS.map(([k, label]) => '<th style="cursor:pointer;user-select:none;white-space:nowrap' + (s.sort === k ? ';color:#C04365' : '') + '" title="Sort" onclick="tkListSort(\'' + k + '\')" data-testid="tk-sort-' + k + '">' + label + arrow(k) + '</th>').join('') + (d.canDel ? '<th></th>' : '') + '</tr>';
  rows.slice(0, s.shown).forEach(t => {
    const pColor = TK_PRI_COL[t.priority] || '#999', sColor = TK_STATUS_COL[t.status] || '#999', id = _ebEsc(t.ticket_id);
    html += '<tr data-testid="tk-row-' + id + '">' + (d.canDel ? '<td>' + _tkSelBox(t.ticket_id) + '</td>' : '') + '<td><a href="#" onclick="tkOpen(' + _catArg(t.ticket_id) + ');return false;" data-testid="tk-open-' + id + '" style="font-weight:800;color:#C04365;text-decoration:underline">' + _ebEsc(t.ticket_id || '-') + '</a></td>'
      + '<td>' + _ebEsc(t._subject) + '</td><td style="font-size:12px">' + _ebEsc(t._raised) + '</td><td style="font-size:12px" data-testid="tk-cell-store-' + id + '">' + _ebEsc(t._store) + '</td><td>' + _ebEsc(t.department || '-') + '</td>'
      + '<td><span style="background:' + pColor + '20;color:' + pColor + ';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">' + _ebEsc((t.priority || 'medium').toUpperCase()) + '</span></td>'
      + '<td><span style="background:' + sColor + '20;color:' + sColor + ';padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600">' + _ebEsc((t.status || 'open').replace(/_/g, ' ').toUpperCase()) + '</span></td>'
      + '<td style="font-size:12px" data-testid="tk-cell-created-' + id + '">' + (t._day ? fmtDate(t._day) : '-') + '</td><td style="font-size:12px;min-width:170px">' + (t.status === 'pending_approval' && tkResendCell(t, d.meId) ? tkResendCell(t, d.meId) : tkWaitCell(t)) + '</td>'
      + (d.canDel ? '<td><button class="btn" style="background:#FEF2F2;color:#B91C1C;border:1px solid #FCA5A5;padding:3px 10px;font-size:11px" data-testid="tk-delete-' + id + '" onclick="tkDeleteTicket(' + _catArg(t.ticket_id) + ')">Delete</button></td>' : '') + '</tr>';
  });
  html += '</table>';
  if (rows.length > s.shown) html += '<div style="text-align:center;margin-top:10px"><button class="btn" onclick="tkListMore()" data-testid="tk-list-more" style="padding:6px 16px;font-size:12.5px">Show 100 more (' + (rows.length - s.shown) + ' left)</button></div>';
  box.innerHTML = html;
}


// ===== pt.648 — the period (by the day the ticket was created, UAE time) and the Excel sheet of the list =====
function _tkDay(v) {
  if (!v) return '';
  const str = String(v), d = new Date(/[zZ]$|[+-]\d\d:?\d\d$/.test(str) ? str : str + 'Z');   // stored in UTC
  return isNaN(d) ? str.slice(0, 10) : new Date(d.getTime() + 4 * 3600000).toISOString().slice(0, 10);
}
function _tkThisMonth(back) { const t = new Date(Date.now() + 4 * 3600000); return new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth() - (back || 0), 1)).toISOString().slice(0, 7); }
function _tkMonthRange(ym) { const y = +ym.slice(0, 4), m = +ym.slice(5, 7); return [ym + '-01', ym + '-' + String(new Date(Date.UTC(y, m, 0)).getUTCDate()).padStart(2, '0')]; }
function _tkPeriod() { const s = _tkListState(); let a = s.from || '', b = s.to || ''; if (a && b && a > b) [a, b] = [b, a]; return [a, b]; }
function _tkWholeMonth() { const [a, b] = _tkPeriod(), r = a ? _tkMonthRange(a.slice(0, 7)) : []; return a && a === r[0] && b === r[1] ? a.slice(0, 7) : ''; }
function _tkPeriodRows() { const [a, b] = _tkPeriod(), d = window._tkData; return !a && !b ? d.tickets : d.tickets.filter(t => t._day && (!a || t._day >= a) && (!b || t._day <= b)); }
function _tkPeriodWords() { const [a, b] = _tkPeriod(); return !a && !b ? '' : a && b ? (a === b ? 'created on ' + fmtDate(a) : 'created ' + fmtDate(a) + ' – ' + fmtDate(b)) : a ? 'created from ' + fmtDate(a) : 'created up to ' + fmtDate(b); }
// someone is in the middle of typing a date: the minute refresh waits
function _tkPeriodTyping() {
  const ae = document.activeElement, s = _tkListState();
  if (!ae || !ae.matches || !ae.matches('#tk-period-bar input')) return false;
  return (ae.validity && ae.validity.badInput) || ae.value !== ({'tk-period-from': s.from, 'tk-period-to': s.to, 'tk-period-month': _tkWholeMonth()}[ae.id] || '');
}

function tkPeriodBarHtml() {
  const inp = 'padding:6px 8px;border:1px solid #E5E7EB;border-radius:8px;font-size:12.5px;margin-left:4px', lab = 'font-size:12px;color:#475569;white-space:nowrap';
  const chip = (k, label) => '<button class="btn" data-period="' + k + '" data-testid="tk-period-' + k + '" onclick="tkPeriodQuick(\'' + k + '\')" style="padding:5px 12px;font-size:12px;border-radius:999px">' + label + '</button>';
  return '<div id="tk-period-bar" data-testid="tk-period-bar" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;background:#F9FAFB;border:1px solid #E5E7EB;border-radius:10px;padding:9px 12px;margin-bottom:14px">'
    + '<b style="font-size:12.5px;color:#374151">Tickets created</b>' + chip('all', 'All time') + chip('this', 'This month') + chip('last', 'Last month')
    + '<label style="' + lab + '">Month<input type="month" id="tk-period-month" data-testid="tk-period-month" onchange="tkPeriodMonth(this.value)" style="' + inp + '"></label>'
    + '<label style="' + lab + '">From<input type="date" id="tk-period-from" data-testid="tk-period-from" onchange="tkPeriodSet(\'from\', this.value)" style="' + inp + '"></label>'
    + '<label style="' + lab + '">To<input type="date" id="tk-period-to" data-testid="tk-period-to" onchange="tkPeriodSet(\'to\', this.value)" style="' + inp + '"></label>'
    + '<span id="tk-period-note" data-testid="tk-period-note" style="font-size:12.5px;font-weight:700;color:#C04365"></span></div>';
}
function tkPeriodQuick(k) { const s = _tkListState(); [s.from, s.to] = k === 'all' ? ['', ''] : _tkMonthRange(_tkThisMonth(k === 'last' ? 1 : 0)); tkPeriodApply(); }
function tkPeriodMonth(v) { const s = _tkListState(); [s.from, s.to] = /^20\d\d-\d\d$/.test(v) ? _tkMonthRange(v) : ['', '']; tkPeriodApply(); }
function tkPeriodSet(key, v) {
  if (v && !/^20\d\d-\d\d-\d\d$/.test(v)) return;   // the year is still being typed
  _tkListState()[key] = v; tkPeriodApply();
}
function tkPeriodApply() { _tkListState().shown = 100; tkPeriodSync(); tkStatsRender(); tkEmpRender(); tkListRender(true); }
// the three boxes, the buttons and the note show the same period (the box being typed in is left alone)
function tkPeriodSync() {
  const s = _tkListState(), [a, b] = _tkPeriod(), whole = _tkWholeMonth(), ae = document.activeElement, d = window._tkData;
  const on = !a && !b ? 'all' : whole === _tkThisMonth() ? 'this' : whole === _tkThisMonth(1) ? 'last' : '';
  const set = (id, v) => { const el = document.getElementById(id); if (el && el !== ae && el.value !== v) el.value = v; };
  set('tk-period-month', whole); set('tk-period-from', s.from || ''); set('tk-period-to', s.to || '');
  document.querySelectorAll('#tk-period-bar [data-period]').forEach(el => {
    const act = el.getAttribute('data-period') === on;
    el.style.background = act ? '#C04365' : '#fff'; el.style.color = act ? '#fff' : '#374151'; el.style.border = '1px solid ' + (act ? '#C04365' : '#E5E7EB');
    el.setAttribute('aria-pressed', act ? 'true' : 'false');
  });
  const note = document.getElementById('tk-period-note');
  if (note && d) note.textContent = !a && !b ? '' : _tkPeriodRows().length + ' of ' + d.tickets.length + ' tickets ' + _tkPeriodWords();
}

// what the list is narrowed to, in words — written into the Excel file
function _tkFilterWords() {
  const s = _tkListState(), p = _tkPeriodWords(), bits = p ? [p.charAt(0).toUpperCase() + p.slice(1)] : [];
  [['store', 'Store'], ['raised', 'Raised by'], ['handler', 'Handled by'], ['dept', 'Department'], ['bucket', 'Status'], ['priority', 'Priority']].forEach(([k, label]) => { if (s[k]) bits.push(label + ': ' + _tkLabel(k, s[k])); });
  if (s.q.trim()) bits.push('Search: “' + s.q.trim() + '”');
  return bits.join(' · ') || 'All tickets';
}

// every ticket of the list (not only the 100 on screen), in the order on screen
async function tkListExcel(btn) {
  const rows = _tkListRows();
  if (!rows.length) return;
  const was = btn.textContent;
  btn.disabled = true; btn.textContent = 'Preparing…';
  try {
    const r = await fetch(API + '/tickets/export.xlsx', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ticket_ids: rows.map(t => t.ticket_id), filters: _tkFilterWords()})});
    if (!r.ok) { let e = {}; try { e = await r.json(); } catch (x) { /* not JSON */ } throw new Error(e.detail || 'Could not download (HTTP ' + r.status + ')'); }
    const m = /filename="?([^";]+)"?/i.exec(r.headers.get('content-disposition') || ''), a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob()); a.download = (m && m[1]) || 'tickets.xlsx';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  } catch (e) { alert(e.message); }
  btn.disabled = false; btn.textContent = was;
}
