// ==================== ADVANCED TASK MANAGEMENT ====================
let _tmTasks = [];
let _tmUsers = [];
let _tmBranches = [];
let _tmTemplates = [];
let _tmView = 'kanban'; // kanban | list | analytics | templates
let _tmDragId = null; // currently dragging task_id
let _tmFilters = {search:'',priority:'',assigned_to:'',assigned_by:'',category:'',branch_id:'',department:''};
// Tasks phase 1 — the 4-step flow (Cancelled is kept as an archive, not a board column). The server decides who may move what.
const TM_STATUSES = ['todo','in_progress','in_review','done'];
const TM_STATUS_LABELS = {todo:'To Do',in_progress:'In Progress',in_review:'In Review',done:'Done',cancelled:'Cancelled'};
const TM_STATUS_COLORS = {todo:'#6B7280',in_progress:'#F59E0B',in_review:'#8B5CF6',done:'#10B981',cancelled:'#9CA3AF'};
const TM_PRIORITY_COLORS = {low:'#6B7280',medium:'#3B82F6',high:'#F59E0B',critical:'#EF4444'};
const TM_CATEGORIES = ['general','inventory','sales','hr','compliance','operations','maintenance','other'];

async function renderTaskManagement(c) {
  c.innerHTML = '<div style="text-align:center;padding:40px"><div class="spinner"></div><p>Loading tasks...</p></div>';
  try {
    const [taskRes, userRes, brRes, tplRes] = await Promise.all([
      fetch(API+'/tasks?limit=500'),
      fetch(API+'/users'),
      fetch(API+'/branches'),
      fetch(API+'/tasks/templates')
    ]);
    const taskData = await taskRes.json();
    _tmTasks = taskData.tasks || [];
    _tmUsers = (await userRes.json()) || [];
    _tmBranches = (await brRes.json()) || [];
    _tmTemplates = (await tplRes.json()) || [];
  } catch(e) {
    c.innerHTML = '<div class="card"><h3>Error</h3><p>'+tmEsc(e.message)+'</p></div>';
    return;
  }
  tmRenderPage(c);
}

function tmRenderPage(c) {
  let html = '<div data-testid="task-management-page">';

  // Header with view toggle + create button
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px">';
  html += '<div style="display:flex;gap:6px">';
  html += '<button class="btn '+ (_tmView==='kanban'?'btn-primary':'btn-outline') +'" data-testid="tm-view-kanban" onclick="_tmView=\'kanban\';tmRenderPage(document.getElementById(\'content\'))" style="padding:6px 14px;font-size:13px">Kanban</button>';
  html += '<button class="btn '+ (_tmView==='list'?'btn-primary':'btn-outline') +'" data-testid="tm-view-list" onclick="_tmView=\'list\';tmRenderPage(document.getElementById(\'content\'))" style="padding:6px 14px;font-size:13px">List</button>';
  html += '<button class="btn '+ (_tmView==='analytics'?'btn-primary':'btn-outline') +'" data-testid="tm-view-analytics" onclick="_tmView=\'analytics\';tmRenderPage(document.getElementById(\'content\'))" style="padding:6px 14px;font-size:13px">Analytics</button>';
  html += '<button class="btn '+ (_tmView==='templates'?'btn-primary':'btn-outline') +'" data-testid="tm-view-templates" onclick="_tmView=\'templates\';tmRenderPage(document.getElementById(\'content\'))" style="padding:6px 14px;font-size:13px">Templates</button>';
  html += '</div>';
  html += '<div style="display:flex;gap:6px">';
  if (_tmTemplates.length > 0) {
    html += '<button class="btn btn-outline" data-testid="tm-from-template-btn" onclick="tmShowFromTemplateModal()" style="padding:8px 14px;font-size:13px;border-color:#8B5CF6;color:#8B5CF6">From Template</button>';
  }
  html += '<button class="btn btn-primary" data-testid="tm-create-btn" onclick="tmShowCreateModal()" style="padding:8px 18px;font-size:13px">+ New Task</button>';
  html += '<button class="btn btn-outline" data-testid="tm-bulk-assign-btn" onclick="tmShowBulkAssignModal()" style="padding:8px 14px;font-size:13px;border-color:#8B5CF6;color:#8B5CF6" title="Assign tasks to multiple employees at once">Bulk Assign</button>';
  html += '<button class="btn btn-outline" data-testid="tm-export-csv" onclick="tmExportCSV()" style="padding:8px 14px;font-size:13px;border-color:#10B981;color:#10B981" title="Export filtered tasks as CSV">Export CSV</button>';
  html += '</div>';

  // Filters
  html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;align-items:center">';
  html += '<input type="text" id="tm-search" data-testid="tm-search" placeholder="Search tasks..." value="'+(_tmFilters.search||'')+'" oninput="_tmFilters.search=this.value;tmRefreshView()" style="padding:7px 12px;border:1px solid #ddd;border-radius:6px;font-size:13px;width:200px">';
  html += '<select id="tm-f-priority" onchange="_tmFilters.priority=this.value;tmRefreshView()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Priorities</option>';
  ['low','medium','high','critical'].forEach(p => { html += '<option value="'+p+'" '+ (_tmFilters.priority===p?'selected':'')+'>'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select>';
  html += '<select id="tm-f-cat" onchange="_tmFilters.category=this.value;tmRefreshView()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px"><option value="">All Categories</option>';
  TM_CATEGORIES.forEach(cat => { html += '<option value="'+cat+'" '+(_tmFilters.category===cat?'selected':'')+'>'+cat.charAt(0).toUpperCase()+cat.slice(1)+'</option>'; });
  html += '</select>';
  html += '<select id="tm-f-assignee" onchange="_tmFilters.assigned_to=this.value;tmRefreshView()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;max-width:200px"><option value="">All Assignees</option>';
  _tmUsers.filter(u=>u.is_active!==false).sort((a,b)=>(a.name||'').localeCompare(b.name||'')).forEach(u => {
    html += '<option value="'+u.employee_id+'" '+(_tmFilters.assigned_to===u.employee_id?'selected':'')+'>'+u.employee_id+' - '+tmEsc((u.name||''))+'</option>';
  });
  html += '</select>';
  html += '<span style="font-size:12px;color:#888;margin-left:auto" id="tm-count">'+_tmTasks.length+' tasks</span>';
  html += '</div>';

  // View
  html += '<div id="tm-view-container">';
  if (_tmView === 'kanban') html += tmKanbanView();
  else if (_tmView === 'list') html += tmListView();
  else if (_tmView === 'templates') html += tmTemplatesView();
  else html += '<div id="tm-analytics"></div>';
  html += '</div>';

  html += '</div>';
  c.innerHTML = html;

  if (_tmView === 'analytics') tmLoadAnalytics();
}

function tmGetFiltered() {
  let tasks = [..._tmTasks];
  const s = _tmFilters.search.toLowerCase();
  if (s) tasks = tasks.filter(t => (t.title||'').toLowerCase().includes(s) || (t.task_id||'').toLowerCase().includes(s) || (t.description||'').toLowerCase().includes(s));
  if (_tmFilters.priority) tasks = tasks.filter(t => t.priority === _tmFilters.priority);
  if (_tmFilters.assigned_to) tasks = tasks.filter(t => t.assigned_to === _tmFilters.assigned_to);
  if (_tmFilters.category) tasks = tasks.filter(t => t.category === _tmFilters.category);
  return tasks;
}

function tmRefreshView() {
  const container = document.getElementById('tm-view-container');
  if (!container) return;
  const countEl = document.getElementById('tm-count');
  const filtered = tmGetFiltered();
  if (countEl) countEl.textContent = filtered.length + ' of ' + _tmTasks.length + ' tasks';
  if (_tmView === 'kanban') container.innerHTML = tmKanbanView();
  else if (_tmView === 'list') container.innerHTML = tmListView();
}

function tmEsc(v) {
  return String(v == null ? '' : v).replace(/[&<>"']/g, function (ch) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]; });
}

function tmUserName(eid) {
  const u = _tmUsers.find(u => u.employee_id === eid);
  return u ? u.name : eid;
}

// ==================== KANBAN VIEW ====================
function tmKanbanView() {
  const tasks = tmGetFiltered();
  const cols = TM_STATUSES;
  let html = '<div style="display:flex;gap:12px;overflow-x:auto;padding-bottom:8px;min-height:500px" data-testid="tm-kanban-board">';

  cols.forEach(status => {
    const colTasks = tasks.filter(t => t.status === status);
    const color = TM_STATUS_COLORS[status];
    html += '<div style="min-width:250px;flex:1;background:#F9FAFB;border-radius:10px;padding:10px;border-top:3px solid '+color+';transition:background 0.2s" data-testid="tm-col-'+status+'" data-status="'+status+'" ondragover="tmDragOver(event)" ondragenter="tmDragEnter(event,this)" ondragleave="tmDragLeave(event,this)" ondrop="tmDrop(event,\''+status+'\')">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;padding:0 4px">';
    html += '<span style="font-weight:700;font-size:13px;color:'+color+'">'+TM_STATUS_LABELS[status]+'</span>';
    html += '<span style="background:'+color+'20;color:'+color+';font-size:11px;padding:2px 8px;border-radius:10px;font-weight:600">'+colTasks.length+'</span>';
    html += '</div>';

    if (colTasks.length === 0) {
      html += '<div style="text-align:center;padding:20px;color:#ccc;font-size:12px">No tasks</div>';
    }
    colTasks.forEach(t => {
      const pColor = TM_PRIORITY_COLORS[t.priority] || '#999';
      const isOverdue = t.due_date && t.due_date < new Date().toISOString().slice(0,10) && !['done','cancelled'].includes(t.status);
      const subtasksDone = (t.subtasks||[]).filter(s=>s.completed).length;
      const subtasksTotal = (t.subtasks||[]).length;
      const commentsCount = (t.comments||[]).length;

      html += '<div onclick="tmShowDetail(\''+t.task_id+'\')" draggable="true" ondragstart="tmDragStart(event,\''+t.task_id+'\')" ondragend="tmDragEnd(event)" style="background:#fff;border-radius:8px;padding:12px;margin-bottom:8px;cursor:grab;box-shadow:0 1px 3px rgba(0,0,0,0.08);border-left:3px solid '+pColor+';transition:box-shadow 0.15s,opacity 0.15s,transform 0.15s" onmouseenter="this.style.boxShadow=\'0 4px 12px rgba(0,0,0,0.12)\'" onmouseleave="this.style.boxShadow=\'0 1px 3px rgba(0,0,0,0.08)\'" data-testid="tm-card-'+t.task_id+'">';
      html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px">';
      html += '<span style="font-size:10px;color:#999;font-weight:600">'+t.task_id+'</span>';
      html += '<span style="font-size:10px;padding:2px 6px;border-radius:4px;background:'+pColor+'15;color:'+pColor+';font-weight:600;text-transform:uppercase">'+tmEsc(t.priority)+'</span>';
      html += '</div>';
      html += '<div style="font-size:13px;font-weight:600;margin-bottom:6px;line-height:1.3">'+tmEsc(t.title)+'</div>';
      html += '<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:11px;color:#666">';
      html += '<span>'+tmEsc(tmUserName(t.assigned_to))+'</span>';
      if (t.due_date) {
        html += '<span style="'+(isOverdue?'color:#EF4444;font-weight:600':'')+'">Due: '+window.fmtDate(t.due_date)+'</span>';
      }
      html += '</div>';
      // Bottom row: subtasks, comments, category
      if (subtasksTotal > 0 || commentsCount > 0) {
        html += '<div style="display:flex;gap:10px;margin-top:6px;font-size:11px;color:#888">';
        if (subtasksTotal > 0) html += '<span>'+subtasksDone+'/'+subtasksTotal+' subtasks</span>';
        if (commentsCount > 0) html += '<span>'+commentsCount+' comments</span>';
        html += '</div>';
      }
      html += '</div>';
    });
    html += '</div>';
  });

  html += '</div>';
  return html;
}

// ==================== LIST VIEW ====================
function tmListView() {
  const tasks = tmGetFiltered();
  let html = '<div class="card" style="overflow-x:auto">';
  html += '<table style="width:100%;border-collapse:collapse;font-size:13px" data-testid="tm-list-table">';
  html += '<tr style="background:#F8E8EC"><th style="padding:10px 8px;text-align:left">Task ID</th><th style="padding:10px 8px;text-align:left">Title</th><th style="padding:10px 8px;text-align:left">Assigned To</th><th style="padding:10px 8px;text-align:left">Priority</th><th style="padding:10px 8px;text-align:left">Status</th><th style="padding:10px 8px;text-align:left">Due Date</th><th style="padding:10px 8px;text-align:left">Category</th><th style="padding:10px 8px;text-align:left">Actions</th></tr>';

  tasks.forEach(t => {
    const pColor = TM_PRIORITY_COLORS[t.priority] || '#999';
    const sColor = TM_STATUS_COLORS[t.status] || '#999';
    const isOverdue = t.due_date && t.due_date < new Date().toISOString().slice(0,10) && !['done','cancelled'].includes(t.status);
    html += '<tr style="border-bottom:1px solid #f0f0f0;cursor:pointer" onclick="tmShowDetail(\''+t.task_id+'\')">';
    html += '<td style="padding:8px;font-weight:600;font-size:12px;color:#888">'+t.task_id+'</td>';
    html += '<td style="padding:8px;font-weight:600">'+tmEsc(t.title)+'</td>';
    html += '<td style="padding:8px">'+tmEsc(tmUserName(t.assigned_to))+'</td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+pColor+'15;color:'+pColor+';font-weight:600;text-transform:uppercase">'+tmEsc(t.priority)+'</span></td>';
    html += '<td style="padding:8px"><span style="padding:2px 8px;border-radius:4px;font-size:11px;background:'+sColor+'20;color:'+sColor+';font-weight:600">'+TM_STATUS_LABELS[t.status]+'</span></td>';
    html += '<td style="padding:8px;'+(isOverdue?'color:#EF4444;font-weight:600':'')+'">'+tmEsc(( t.due_date||'-'))+'</td>';
    html += '<td style="padding:8px;text-transform:capitalize;font-size:12px">'+tmEsc((t.category||'general'))+'</td>';
    html += '<td style="padding:8px"><button class="btn btn-info" style="padding:4px 10px;font-size:11px" onclick="event.stopPropagation();tmShowDetail(\''+t.task_id+'\')">View</button></td>';
    html += '</tr>';
  });

  if (tasks.length === 0) {
    html += '<tr><td colspan="8" style="padding:30px;text-align:center;color:#999">No tasks found</td></tr>';
  }
  html += '</table></div>';
  return html;
}

// ==================== ANALYTICS VIEW ====================
async function tmLoadAnalytics() {
  const container = document.getElementById('tm-analytics');
  if (!container) return;
  container.innerHTML = '<div style="text-align:center;padding:20px"><div class="spinner"></div></div>';

  try {
    const res = await fetch(API+'/tasks/analytics');
    const data = await res.json();
    let html = '';

    // Stats cards
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:20px">';
    html += tmStatCard('Total Tasks', data.total, '#C04365');
    html += tmStatCard('Done', data.by_status?.done||0, '#10B981');
    html += tmStatCard('In Progress', data.by_status?.in_progress||0, '#F59E0B');
    html += tmStatCard('In Review', data.by_status?.in_review||0, '#8B5CF6');
    html += tmStatCard('Overdue', data.overdue, '#EF4444');
    html += tmStatCard('Completion Rate', data.completion_rate+'%', '#3B82F6');
    html += '</div>';

    // By Priority
    html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">';
    html += '<div class="card"><h3 style="margin-bottom:12px;font-size:15px">By Priority</h3>';
    ['critical','high','medium','low'].forEach(p => {
      const count = data.by_priority?.[p] || 0;
      const pct = data.total > 0 ? Math.round(count/data.total*100) : 0;
      html += '<div style="display:flex;align-items:center;margin-bottom:8px">';
      html += '<span style="width:70px;font-size:12px;text-transform:capitalize;font-weight:600;color:'+TM_PRIORITY_COLORS[p]+'">'+p+'</span>';
      html += '<div style="flex:1;background:#f0f0f0;border-radius:4px;height:20px;margin:0 10px"><div style="background:'+TM_PRIORITY_COLORS[p]+';height:100%;border-radius:4px;width:'+pct+'%;min-width:2px"></div></div>';
      html += '<span style="font-size:12px;font-weight:600;width:40px;text-align:right">'+count+'</span>';
      html += '</div>';
    });
    html += '</div>';

    // By Category
    html += '<div class="card"><h3 style="margin-bottom:12px;font-size:15px">By Category</h3>';
    const cats = Object.entries(data.by_category||{}).sort((a,b)=>b[1]-a[1]);
    cats.forEach(([cat, count]) => {
      const pct = data.total > 0 ? Math.round(count/data.total*100) : 0;
      html += '<div style="display:flex;align-items:center;margin-bottom:8px">';
      html += '<span style="width:100px;font-size:12px;text-transform:capitalize">'+cat+'</span>';
      html += '<div style="flex:1;background:#f0f0f0;border-radius:4px;height:20px;margin:0 10px"><div style="background:#C04365;height:100%;border-radius:4px;width:'+pct+'%"></div></div>';
      html += '<span style="font-size:12px;font-weight:600;width:40px;text-align:right">'+count+'</span>';
      html += '</div>';
    });
    html += '</div></div>';

    // Top Assignees
    if (data.top_assignees && data.top_assignees.length > 0) {
      html += '<div class="card"><h3 style="margin-bottom:12px;font-size:15px">Team Performance</h3>';
      html += '<table style="width:100%;border-collapse:collapse;font-size:13px">';
      html += '<tr style="background:#F8E8EC"><th style="padding:8px;text-align:left">Employee</th><th style="padding:8px;text-align:center">Total</th><th style="padding:8px;text-align:center">Done</th><th style="padding:8px;text-align:center">Rate</th></tr>';
      data.top_assignees.forEach(a => {
        html += '<tr style="border-bottom:1px solid #f0f0f0"><td style="padding:8px;font-weight:600">'+tmEsc(a.name)+' <span style="font-size:11px;color:#888">('+tmEsc(a.employee_id)+')</span></td>';
        html += '<td style="padding:8px;text-align:center">'+a.total+'</td>';
        html += '<td style="padding:8px;text-align:center;color:#10B981;font-weight:600">'+a.approved+'</td>';
        html += '<td style="padding:8px;text-align:center"><span style="padding:2px 8px;border-radius:4px;font-size:12px;background:'+(a.rate>=70?'#D1FAE5':'#FEE2E2')+';color:'+(a.rate>=70?'#065F46':'#991B1B')+'">'+a.rate+'%</span></td></tr>';
      });
      html += '</table></div>';
    }

    container.innerHTML = html;
  } catch(e) {
    container.innerHTML = '<div class="card"><p style="color:red">Error loading analytics: '+tmEsc(e.message)+'</p></div>';
  }
}

function tmStatCard(label, value, color) {
  return '<div style="background:#fff;border-radius:10px;padding:18px;border-top:3px solid '+color+';box-shadow:0 1px 3px rgba(0,0,0,0.06)"><div style="font-size:28px;font-weight:700;color:'+color+'">'+value+'</div><div style="font-size:12px;color:#888;margin-top:4px">'+label+'</div></div>';
}

// ==================== CREATE/EDIT MODAL ====================
let _tmEditId = null;

function tmShowCreateModal(editTaskId) {
  _tmEditId = editTaskId || null;
  let task = _tmEditId ? _tmTasks.find(t => t.task_id === _tmEditId) : null;

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)tmCloseModal()" id="tm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:640px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="tm-create-modal">';
  html += '<h3 style="margin-bottom:18px;color:#C04365">'+(task?'Edit Task':'Create New Task')+'</h3>';

  // Title
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Title *</label>';
  html += '<input type="text" id="tm-title" data-testid="tm-title" value="'+(task?tmEsc(task.title):'')+'" placeholder="Task title..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';

  // Description
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Description</label>';
  html += '<textarea id="tm-desc" rows="3" placeholder="Task description..." style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+tmEsc((task?task.description||'':''))+'</textarea></div>';

  // Row: Assignee + Priority
  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Assign To *</label>';
  html += '<select id="tm-assignee" data-testid="tm-assignee" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">Select employee...</option>';
  _tmUsers.filter(u=>u.is_active!==false).sort((a,b)=>(a.name||'').localeCompare(b.name||'')).forEach(u => {
    html += '<option value="'+u.employee_id+'" '+((task&&task.assigned_to===u.employee_id)?'selected':'')+'>'+u.employee_id+' - '+tmEsc(u.name)+'</option>';
  });
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Priority</label>';
  html += '<select id="tm-priority" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['low','medium','high','critical'].forEach(p => {
    html += '<option value="'+p+'" '+((task?task.priority:'medium')===p?'selected':'')+'>'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>';
  });
  html += '</select></div></div>';

  // Row: Due Date + Category
  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Due Date</label>';
  html += dmyDate('tm-due', (task?task.due_date||'':''), {block:true, style:'padding:10px;padding-right:34px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box'})+'</div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="tm-cat" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  TM_CATEGORIES.forEach(cat => {
    html += '<option value="'+cat+'" '+((task?task.category:'general')===cat?'selected':'')+'>'+cat.charAt(0).toUpperCase()+cat.slice(1)+'</option>';
  });
  html += '</select></div></div>';

  // Recurring
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px"><input type="checkbox" id="tm-recurring" '+(task&&task.is_recurring?'checked':'')+' onchange="document.getElementById(\'tm-recurrence-wrap\').style.display=this.checked?\'block\':\'none\'" style="margin-right:6px">Recurring Task</label>';
  html += '<div id="tm-recurrence-wrap" style="display:'+(task&&task.is_recurring?'block':'none')+';margin-top:6px"><select id="tm-recurrence" style="padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  ['daily','weekly','biweekly','monthly'].forEach(r => {
    html += '<option value="'+r+'" '+((task&&task.recurrence_pattern===r)?'selected':'')+'>'+r.charAt(0).toUpperCase()+r.slice(1)+'</option>';
  });
  html += '</select></div></div>';

  // Subtasks
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:6px">Subtasks / Checklist</label>';
  html += '<div id="tm-subtask-list">';
  (task?task.subtasks||[]:[]).forEach((st, i) => {
    html += '<div style="display:flex;gap:6px;align-items:center;margin-bottom:4px" class="tm-st-row"><input type="text" value="'+tmEsc(st.title)+'" style="flex:1;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" class="tm-st-input"><button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px">x</button></div>';
  });
  html += '</div>';
  html += '<button onclick="tmAddSubtaskRow()" style="background:#f5f5f5;border:1px dashed #ccc;border-radius:6px;padding:6px 14px;font-size:12px;cursor:pointer;color:#666;width:100%;margin-top:4px">+ Add Subtask</button></div>';

  // Dependencies
  html += '<div style="margin-bottom:18px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Dependencies (Task IDs, comma-separated)</label>';
  html += '<input type="text" id="tm-deps" placeholder="e.g. TASK-ABC123, TASK-DEF456" value="'+((task&&task.dependencies)?task.dependencies.join(', '):'')+'" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';

  // Buttons
  html += '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px">';
  html += '<button class="btn btn-outline" onclick="tmCloseModal()">Cancel</button>';
  html += '<button class="btn btn-primary" data-testid="tm-save-btn" onclick="tmSaveTask()">'+(task?'Update':'Create Task')+'</button>';
  html += '</div>';

  html += '</div></div>';

  document.body.insertAdjacentHTML('beforeend', html);
}

function tmAddSubtaskRow() {
  const list = document.getElementById('tm-subtask-list');
  const row = document.createElement('div');
  row.style.cssText = 'display:flex;gap:6px;align-items:center;margin-bottom:4px';
  row.className = 'tm-st-row';
  row.innerHTML = '<input type="text" placeholder="Subtask title..." style="flex:1;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" class="tm-st-input"><button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px">x</button>';
  list.appendChild(row);
  row.querySelector('input').focus();
}

function tmCloseModal() {
  const modal = document.getElementById('tm-modal');
  if (modal) modal.remove();
  const detail = document.getElementById('tm-detail-modal');
  if (detail) detail.remove();
}

async function tmSaveTask() {
  const title = document.getElementById('tm-title').value.trim();
  const assignee = document.getElementById('tm-assignee').value;
  if (!title) return alert('Title is required');
  if (!assignee) return alert('Please select an assignee');

  const subtasks = [];
  document.querySelectorAll('.tm-st-input').forEach(inp => {
    const v = inp.value.trim();
    if (v) subtasks.push({title: v, completed: false});
  });

  const deps = document.getElementById('tm-deps').value.split(',').map(s=>s.trim()).filter(Boolean);

  const body = {
    title: title,
    description: document.getElementById('tm-desc').value.trim() || null,
    assigned_to: assignee,
    assigned_by: currentUser.employee_id,
    due_date: dateISO('tm-due') || null,
    priority: document.getElementById('tm-priority').value,
    category: document.getElementById('tm-cat').value,
    is_recurring: document.getElementById('tm-recurring').checked,
    recurrence_pattern: document.getElementById('tm-recurring').checked ? document.getElementById('tm-recurrence').value : null,
    subtasks: subtasks,
    dependencies: deps,
    tags: []
  };

  try {
    let res;
    if (_tmEditId) {
      res = await fetch(API+'/tasks/'+_tmEditId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/tasks', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    tmCloseModal();
    await tmReloadTasks();
  } catch(e) { alert('Error: '+e.message); }
}

async function tmReloadTasks() {
  try {
    const res = await fetch(API+'/tasks?limit=500');
    const data = await res.json();
    _tmTasks = data.tasks || [];
  } catch(e) {}
  tmRenderPage(document.getElementById('content'));
}

// ==================== TASK DETAIL MODAL ====================
async function tmShowDetail(taskId) {
  let task = _tmTasks.find(t => t.task_id === taskId);
  if (!task) { try { const r = await fetch(API+'/tasks/'+taskId); task = await r.json(); } catch(e) { return alert('Task not found'); }}

  const pColor = TM_PRIORITY_COLORS[task.priority] || '#999';
  const sColor = TM_STATUS_COLORS[task.status] || '#999';
  const isOverdue = task.due_date && task.due_date < new Date().toISOString().slice(0,10) && !['done','cancelled'].includes(task.status);

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)tmCloseModal()" id="tm-detail-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:720px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="tm-detail-panel">';

  // Header
  html += '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:16px">';
  html += '<div><span style="font-size:12px;color:#888;font-weight:600">'+task.task_id+'</span>';
  html += '<h3 style="margin:4px 0 0;font-size:18px">'+tmEsc(task.title)+'</h3></div>';
  html += '<div style="display:flex;gap:6px;align-items:center">';
  html += '<span style="padding:4px 10px;border-radius:6px;font-size:12px;font-weight:600;background:'+sColor+'20;color:'+sColor+'">'+TM_STATUS_LABELS[task.status]+'</span>';
  html += '<span style="padding:4px 10px;border-radius:6px;font-size:12px;font-weight:600;background:'+pColor+'15;color:'+pColor+';text-transform:uppercase">'+tmEsc(task.priority)+'</span>';
  html += '<button onclick="tmCloseModal()" style="background:none;border:none;font-size:20px;cursor:pointer;color:#999;padding:0 4px">&times;</button>';
  html += '</div></div>';

  // Info grid
  html += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:16px;font-size:13px">';
  html += '<div><strong>Assigned To:</strong> '+tmEsc(tmUserName(task.assigned_to))+' ('+tmEsc(task.assigned_to)+')</div>';
  html += '<div><strong>Assigned By:</strong> '+tmEsc(tmUserName(task.assigned_by))+' ('+tmEsc(task.assigned_by)+')</div>';
  html += '<div><strong>Due Date:</strong> <span style="'+(isOverdue?'color:#EF4444;font-weight:600':'')+'">'+(task.due_date?window.fmtDate(task.due_date):'None')+'</span></div>';
  html += '<div><strong>Category:</strong> <span style="text-transform:capitalize">'+tmEsc((task.category||'general'))+'</span></div>';
  html += '<div><strong>Created:</strong> '+(task.created_at?window.fmtDateTimeGST(task.created_at):'-')+'</div>';
  if (task.is_recurring) html += '<div><strong>Recurring:</strong> '+tmEsc((task.recurrence_pattern||'daily'))+'</div>';
  if (task.dependencies && task.dependencies.length > 0) html += '<div style="grid-column:1/3"><strong>Dependencies:</strong> '+tmEsc(task.dependencies.join(', '))+'</div>';
  html += '</div>';

  if (task.description) {
    html += '<div style="background:#F9FAFB;border-radius:8px;padding:12px;margin-bottom:16px;font-size:13px;line-height:1.6;white-space:pre-wrap">'+tmEsc(task.description)+'</div>';
  }

  // Status actions — exactly the moves the server allows this person (task.allowed_moves), plus Edit / Delete when allowed
  const allowed = task.allowed_moves || [];
  if (allowed.length > 0 || task.can_edit || task.can_delete) {
    html += '<div style="margin-bottom:16px;display:flex;gap:6px;flex-wrap:wrap">';
    allowed.forEach(s => {
      const btnColor = TM_STATUS_COLORS[s];
      const label = s === 'in_review' ? 'Send for review' : (s === 'in_progress' && ['in_review','done'].includes(task.status)) ? 'Send back' : s === 'todo' && task.status === 'cancelled' ? 'Reopen' : TM_STATUS_LABELS[s];
      html += '<button data-testid="tm-action-'+s+'" onclick="tmChangeStatus(\''+task.task_id+'\',\''+s+'\',\''+task.status+'\')" style="padding:8px 16px;border:none;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer;background:'+btnColor+';color:#fff">'+label+'</button>';
    });
    if (task.can_edit && !['done','cancelled'].includes(task.status)) {
      html += '<button onclick="tmCloseModal();tmShowCreateModal(\''+task.task_id+'\')" style="padding:8px 16px;border:1px solid #ddd;border-radius:8px;font-size:13px;cursor:pointer;background:#fff;color:#333;margin-left:auto">Edit</button>';
    }
    if (task.can_delete) {
      html += '<button onclick="tmDeleteTask(\''+task.task_id+'\')" style="padding:8px 16px;border:1px solid #EF4444;border-radius:8px;font-size:13px;cursor:pointer;background:#fff;color:#EF4444">Delete</button>';
    }
    html += '</div>';
  }

  // Subtasks
  const subtasks = task.subtasks || [];
  if (subtasks.length > 0) {
    const done = subtasks.filter(s=>s.completed).length;
    const pct = Math.round(done/subtasks.length*100);
    html += '<div style="margin-bottom:16px"><h4 style="font-size:14px;margin-bottom:8px">Subtasks ('+done+'/'+subtasks.length+')</h4>';
    html += '<div style="background:#f0f0f0;border-radius:4px;height:6px;margin-bottom:10px"><div style="background:#10B981;height:100%;border-radius:4px;width:'+pct+'%;transition:width 0.3s"></div></div>';
    subtasks.forEach((st, i) => {
      html += '<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #f5f5f5">';
      html += '<input type="checkbox" '+(st.completed?'checked':'')+' onchange="tmToggleSubtask(\''+task.task_id+'\','+i+')" style="cursor:pointer">';
      html += '<span style="font-size:13px;'+(st.completed?'text-decoration:line-through;color:#999':'')+'">'+tmEsc(st.title)+'</span>';
      if (st.completed_by) html += '<span style="font-size:10px;color:#888;margin-left:auto">by '+tmEsc(st.completed_by)+'</span>';
      html += '</div>';
    });
    html += '</div>';
  }

  // Comments
  html += '<div style="margin-bottom:16px"><h4 style="font-size:14px;margin-bottom:8px">Comments ('+(task.comments||[]).length+')</h4>';
  (task.comments||[]).forEach(cm => {
    html += '<div style="background:#F9FAFB;border-radius:8px;padding:10px;margin-bottom:6px">';
    html += '<div style="display:flex;justify-content:space-between;margin-bottom:4px"><strong style="font-size:12px;color:#C04365">'+tmEsc((cm.employee_name||cm.employee_id))+'</strong><span style="font-size:11px;color:#999">'+(cm.created_at?window.fmtDateTimeGST(cm.created_at):'-')+'</span></div>';
    html += '<div style="font-size:13px;line-height:1.4">'+tmEsc(cm.text)+'</div></div>';
  });
  html += '<div style="display:flex;gap:6px;margin-top:8px"><input type="text" id="tm-comment-input" data-testid="tm-comment-input" placeholder="Add a comment..." style="flex:1;padding:8px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  html += '<button data-testid="tm-add-comment" onclick="tmAddComment(\''+task.task_id+'\')" style="padding:8px 16px;background:#C04365;color:#fff;border:none;border-radius:8px;font-size:13px;cursor:pointer">Send</button></div></div>';

  // Activity Log
  if (task.activity_log && task.activity_log.length > 0) {
    html += '<details style="margin-bottom:8px"><summary style="cursor:pointer;font-size:14px;font-weight:600;color:#888">Activity Log ('+task.activity_log.length+')</summary>';
    html += '<div style="margin-top:8px">';
    task.activity_log.slice().reverse().forEach(log => {
      html += '<div style="display:flex;gap:8px;padding:6px 0;border-bottom:1px solid #f5f5f5;font-size:12px">';
      html += '<span style="color:#888;min-width:130px">'+(log.at?log.at.slice(0,16).replace('T',' '):'-')+'</span>';
      html += '<span style="font-weight:600">'+tmEsc(log.by)+'</span>';
      html += '<span style="color:#666">'+tmEsc(log.action+(log.details?' - '+log.details:''))+'</span>';
      html += '</div>';
    });
    html += '</div></details>';
  }

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

async function tmChangeStatus(taskId, newStatus, fromStatus) {
  // sending a reviewed task back asks why (optional); cancelling asks to confirm
  let notes = null;
  if (newStatus === 'in_progress' && ['in_review','done'].includes(fromStatus)) { notes = prompt('Why is it going back? (optional)'); if (notes === null) return; }
  if (newStatus === 'cancelled' && !confirm('Cancel this task?')) return;

  try {
    const res = await fetch(API+'/tasks/'+taskId+'/status', {
      method:'PUT', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({status:newStatus, employee_id:currentUser.employee_id, notes:notes})
    });
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    tmCloseModal();
    await tmReloadTasks();
  } catch(e) { alert('Error: '+e.message); }
}

async function tmToggleSubtask(taskId, idx) {
  try {
    await fetch(API+'/tasks/'+taskId+'/subtasks/'+idx, {
      method:'PUT', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({employee_id:currentUser.employee_id})
    });
    // Refresh detail
    tmCloseModal();
    await tmReloadTasks();
    tmShowDetail(taskId);
  } catch(e) { alert('Error: '+e.message); }
}

async function tmAddComment(taskId) {
  const input = document.getElementById('tm-comment-input');
  const text = input.value.trim();
  if (!text) return;

  try {
    await fetch(API+'/tasks/'+taskId+'/comments', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({employee_id:currentUser.employee_id, employee_name:currentUser.name, text:text})
    });
    tmCloseModal();
    await tmReloadTasks();
    tmShowDetail(taskId);
  } catch(e) { alert('Error: '+e.message); }
}

async function tmDeleteTask(taskId) {
  if (!confirm('Delete this task permanently?')) return;
  try {
    const res = await fetch(API+'/tasks/'+taskId, {method:'DELETE'});
    if (!res.ok) { const d = await res.json().catch(() => ({})); alert('Error: '+(d.detail||'Could not delete')); return; }
    tmCloseModal();
    await tmReloadTasks();
  } catch(e) { alert('Error: '+e.message); }
}


// ==================== DRAG AND DROP ====================
// the widest set of moves on the board; the server still checks the person (assignee vs reviewer) and answers with the reason
const TM_VALID_TRANSITIONS = {todo:['in_progress','done'],in_progress:['todo','in_review','done'],in_review:['done','in_progress'],done:['in_progress'],cancelled:['todo']};

function tmDragStart(e, taskId) {
  _tmDragId = taskId;
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', taskId);
  setTimeout(() => { if (e.target) e.target.style.opacity = '0.4'; }, 0);
}

function tmDragEnd(e) {
  e.target.style.opacity = '1';
  _tmDragId = null;
  // Remove all highlights
  document.querySelectorAll('[data-status]').forEach(col => {
    col.style.background = '#F9FAFB';
    col.style.outline = 'none';
  });
}

function tmDragOver(e) {
  e.preventDefault();
  e.dataTransfer.dropEffect = 'move';
}

function tmDragEnter(e, col) {
  e.preventDefault();
  if (!_tmDragId) return;
  const task = _tmTasks.find(t => t.task_id === _tmDragId);
  if (!task) return;
  const targetStatus = col.getAttribute('data-status');
  const allowed = TM_VALID_TRANSITIONS[task.status] || [];
  if (allowed.includes(targetStatus)) {
    col.style.background = '#E8F5E9';
    col.style.outline = '2px dashed #10B981';
  } else if (targetStatus !== task.status) {
    col.style.background = '#FFEBEE';
    col.style.outline = '2px dashed #EF4444';
  }
}

function tmDragLeave(e, col) {
  col.style.background = '#F9FAFB';
  col.style.outline = 'none';
}

async function tmDrop(e, targetStatus) {
  e.preventDefault();
  const col = e.currentTarget;
  col.style.background = '#F9FAFB';
  col.style.outline = 'none';

  const taskId = e.dataTransfer.getData('text/plain') || _tmDragId;
  if (!taskId) return;

  const task = _tmTasks.find(t => t.task_id === taskId);
  if (!task || task.status === targetStatus) return;

  const allowed = TM_VALID_TRANSITIONS[task.status] || [];
  if (!allowed.includes(targetStatus)) {
    alert('Cannot move from "'+TM_STATUS_LABELS[task.status]+'" to "'+TM_STATUS_LABELS[targetStatus]+'"\n\nAllowed transitions: '+allowed.map(s=>TM_STATUS_LABELS[s]||s).join(', '));
    return;
  }

  // sending a reviewed task back asks why (optional)
  let notes = null;
  if (targetStatus === 'in_progress' && ['in_review','done'].includes(task.status)) {
    notes = prompt('Why is it going back? (optional)');
    if (notes === null) return;
  }

  try {
    const res = await fetch(API+'/tasks/'+taskId+'/status', {
      method:'PUT', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({status:targetStatus, employee_id:currentUser.employee_id, notes:notes})
    });
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    await tmReloadTasks();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== TEMPLATES VIEW ====================
function tmTemplatesView() {
  let html = '<div data-testid="tm-templates-view">';
  html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">';
  html += '<div><h3 style="margin:0;font-size:16px;color:#333">Task Templates</h3><p style="font-size:12px;color:#888;margin:2px 0 0">Create reusable task templates for common workflows</p></div>';
  html += '<button class="btn btn-primary" data-testid="tm-create-template-btn" onclick="tmShowTemplateModal()" style="padding:8px 16px;font-size:13px">+ New Template</button>';
  html += '</div>';

  if (_tmTemplates.length === 0) {
    html += '<div style="text-align:center;padding:40px;color:#999"><p>No templates yet</p></div>';
  } else {
    html += '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px">';
    _tmTemplates.forEach(tpl => {
      const pColor = TM_PRIORITY_COLORS[tpl.priority] || '#999';
      const subtaskCount = (tpl.subtasks||[]).length;
      html += '<div class="card" style="padding:18px;cursor:pointer;transition:box-shadow 0.15s;position:relative" onmouseenter="this.style.boxShadow=\'0 4px 16px rgba(0,0,0,0.1)\'" onmouseleave="this.style.boxShadow=\'none\'" data-testid="tpl-card-'+tpl.template_id+'">';
      if (tpl.is_system) html += '<span style="position:absolute;top:10px;right:10px;font-size:9px;padding:2px 6px;border-radius:4px;background:#EEF2FF;color:#6366F1;font-weight:600">SYSTEM</span>';
      html += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">';
      html += '<span style="padding:3px 8px;border-radius:5px;font-size:11px;font-weight:600;background:'+pColor+'15;color:'+pColor+';text-transform:uppercase">'+tmEsc(tpl.priority)+'</span>';
      html += '<span style="padding:3px 8px;border-radius:5px;font-size:11px;background:#f0f0f0;text-transform:capitalize">'+tmEsc((tpl.category||'general'))+'</span>';
      if (tpl.is_recurring) html += '<span style="padding:3px 8px;border-radius:5px;font-size:11px;background:#ECFDF5;color:#059669;font-weight:600">'+tmEsc(tpl.recurrence_pattern)+'</span>';
      html += '</div>';
      html += '<h4 style="margin:0 0 6px;font-size:15px">'+tmEsc(tpl.name)+'</h4>';
      if (tpl.description) html += '<p style="font-size:12px;color:#666;margin:0 0 10px;line-height:1.4">'+tmEsc(tpl.description.substring(0,120)+(tpl.description.length>120?'...':''))+'</p>';
      if (subtaskCount > 0) {
        html += '<div style="font-size:12px;color:#888;margin-bottom:10px">'+subtaskCount+' subtasks</div>';
        html += '<div style="font-size:12px;color:#555">';
        (tpl.subtasks||[]).slice(0,3).forEach(st => {
          html += '<div style="padding:3px 0;border-bottom:1px solid #f5f5f5">- '+tmEsc(st.title)+'</div>';
        });
        if (subtaskCount > 3) html += '<div style="padding:3px 0;color:#999">...and '+(subtaskCount-3)+' more</div>';
        html += '</div>';
      }
      html += '<div style="display:flex;gap:6px;margin-top:12px;border-top:1px solid #f0f0f0;padding-top:10px">';
      html += '<button class="btn btn-primary" onclick="event.stopPropagation();tmUseTemplate(\''+tpl.template_id+'\')" style="padding:5px 14px;font-size:12px;flex:1">Use Template</button>';
      html += '<button class="btn btn-outline" onclick="event.stopPropagation();tmShowTemplateModal(\''+tpl.template_id+'\')" style="padding:5px 12px;font-size:12px">Edit</button>';
      if (!tpl.is_system) html += '<button onclick="event.stopPropagation();tmDeleteTemplate(\''+tpl.template_id+'\')" style="padding:5px 12px;font-size:12px;background:#FEE2E2;color:#EF4444;border:none;border-radius:6px;cursor:pointer">Delete</button>';
      html += '</div>';
      html += '</div>';
    });
    html += '</div>';
  }
  html += '</div>';
  return html;
}

// ==================== TEMPLATE CRUD ====================
function tmShowTemplateModal(editId) {
  const tpl = editId ? _tmTemplates.find(t => t.template_id === editId) : null;

  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)tmCloseModal()" id="tm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:600px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="tm-template-modal">';
  html += '<h3 style="margin-bottom:18px;color:#8B5CF6">'+(tpl?'Edit Template':'Create Template')+'</h3>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Template Name *</label>';
  html += '<input type="text" id="tpl-name" data-testid="tpl-name" value="'+(tpl?tmEsc(tpl.name):'')+'" placeholder="e.g. Weekly Inventory Check" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:14px;box-sizing:border-box"></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Description</label>';
  html += '<textarea id="tpl-desc" rows="2" placeholder="What is this template for?" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box;resize:vertical">'+tmEsc((tpl?tpl.description||'':''))+'</textarea></div>';

  html += '<div style="display:flex;gap:12px;margin-bottom:14px">';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Category</label>';
  html += '<select id="tpl-cat" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  TM_CATEGORIES.forEach(cat => { html += '<option value="'+cat+'" '+((tpl?tpl.category:'general')===cat?'selected':'')+'>'+cat.charAt(0).toUpperCase()+cat.slice(1)+'</option>'; });
  html += '</select></div>';
  html += '<div style="flex:1"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Default Priority</label>';
  html += '<select id="tpl-priority" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  ['low','medium','high','critical'].forEach(p => { html += '<option value="'+p+'" '+((tpl?tpl.priority:'medium')===p?'selected':'')+'>'+p.charAt(0).toUpperCase()+p.slice(1)+'</option>'; });
  html += '</select></div></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px"><input type="checkbox" id="tpl-recurring" '+(tpl&&tpl.is_recurring?'checked':'')+' onchange="document.getElementById(\'tpl-recurrence-wrap\').style.display=this.checked?\'block\':\'none\'" style="margin-right:6px">Recurring by default</label>';
  html += '<div id="tpl-recurrence-wrap" style="display:'+(tpl&&tpl.is_recurring?'block':'none')+';margin-top:6px"><select id="tpl-recurrence" style="padding:8px;border:1px solid #ddd;border-radius:6px;font-size:13px">';
  ['daily','weekly','biweekly','monthly'].forEach(r => { html += '<option value="'+r+'" '+((tpl&&tpl.recurrence_pattern===r)?'selected':'')+'>'+r.charAt(0).toUpperCase()+r.slice(1)+'</option>'; });
  html += '</select></div></div>';

  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:6px">Subtasks / Checklist Items</label>';
  html += '<div id="tpl-subtask-list">';
  (tpl?tpl.subtasks||[]:[]).forEach((st, i) => {
    html += '<div style="display:flex;gap:6px;align-items:center;margin-bottom:4px" class="tpl-st-row"><input type="text" value="'+tmEsc(st.title)+'" style="flex:1;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" class="tpl-st-input"><button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px">x</button></div>';
  });
  html += '</div>';
  html += '<button onclick="tmAddTplSubtask()" style="background:#f5f5f5;border:1px dashed #ccc;border-radius:6px;padding:6px 14px;font-size:12px;cursor:pointer;color:#666;width:100%;margin-top:4px">+ Add Subtask</button></div>';

  html += '<div style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px">';
  html += '<button class="btn btn-outline" onclick="tmCloseModal()">Cancel</button>';
  html += '<button class="btn" data-testid="tpl-save-btn" onclick="tmSaveTemplate('+(editId?'\''+editId+'\'':'null')+')" style="background:#8B5CF6;color:#fff;padding:8px 18px;border:none;border-radius:8px;font-size:13px;cursor:pointer">'+(tpl?'Update':'Create Template')+'</button>';
  html += '</div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);
}

function tmAddTplSubtask() {
  const list = document.getElementById('tpl-subtask-list');
  const row = document.createElement('div');
  row.style.cssText = 'display:flex;gap:6px;align-items:center;margin-bottom:4px';
  row.className = 'tpl-st-row';
  row.innerHTML = '<input type="text" placeholder="Subtask..." style="flex:1;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px" class="tpl-st-input"><button onclick="this.parentElement.remove()" style="background:#EF4444;color:#fff;border:none;border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px">x</button>';
  list.appendChild(row);
  row.querySelector('input').focus();
}

async function tmSaveTemplate(editId) {
  const name = document.getElementById('tpl-name').value.trim();
  if (!name) return alert('Template name is required');

  const subtasks = [];
  document.querySelectorAll('.tpl-st-input').forEach(inp => {
    const v = inp.value.trim();
    if (v) subtasks.push({title: v, completed: false});
  });

  const body = {
    name: name,
    description: document.getElementById('tpl-desc').value.trim() || null,
    category: document.getElementById('tpl-cat').value,
    priority: document.getElementById('tpl-priority').value,
    is_recurring: document.getElementById('tpl-recurring').checked,
    recurrence_pattern: document.getElementById('tpl-recurring').checked ? document.getElementById('tpl-recurrence').value : null,
    subtasks: subtasks,
    tags: []
  };

  try {
    let res;
    if (editId) {
      res = await fetch(API+'/tasks/templates/'+editId, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    } else {
      res = await fetch(API+'/tasks/templates', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    }
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    tmCloseModal();
    const tplRes = await fetch(API+'/tasks/templates');
    _tmTemplates = await tplRes.json();
    tmRenderPage(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

async function tmDeleteTemplate(templateId) {
  if (!confirm('Delete this template?')) return;
  try {
    await fetch(API+'/tasks/templates/'+templateId, {method:'DELETE'});
    const tplRes = await fetch(API+'/tasks/templates');
    _tmTemplates = await tplRes.json();
    tmRenderPage(document.getElementById('content'));
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== USE TEMPLATE (Create Task From Template) ====================
function tmUseTemplate(templateId) {
  tmShowFromTemplateModal(templateId);
}

function tmShowFromTemplateModal(preselectedId) {
  let html = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.5);z-index:9998;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)tmCloseModal()" id="tm-modal">';
  html += '<div style="background:#fff;border-radius:14px;width:560px;max-width:95vw;max-height:90vh;overflow-y:auto;padding:28px" data-testid="tm-from-template-modal">';
  html += '<h3 style="margin-bottom:18px;color:#8B5CF6">Create Task from Template</h3>';

  // Template selector
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Select Template *</label>';
  html += '<select id="ft-template" data-testid="ft-template" onchange="tmPreviewTemplate()" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">Choose a template...</option>';
  _tmTemplates.forEach(tpl => {
    html += '<option value="'+tpl.template_id+'" '+(preselectedId===tpl.template_id?'selected':'')+'>'+tmEsc(tpl.name)+' ('+tmEsc(tpl.category)+', '+(tpl.subtasks||[]).length+' subtasks)</option>';
  });
  html += '</select></div>';

  // Preview area
  html += '<div id="ft-preview" style="margin-bottom:14px"></div>';

  // Assignee
  html += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Assign To *</label>';
  html += '<select id="ft-assignee" data-testid="ft-assignee" style="width:100%;padding:10px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="">Select employee...</option>';
  _tmUsers.filter(u=>u.is_active!==false).sort((a,b)=>(a.name||'').localeCompare(b.name||'')).forEach(u => {
    html += '<option value="'+u.employee_id+'">'+u.employee_id+' - '+tmEsc(u.name)+'</option>';
  });
  html += '</select></div>';

  // Due Date
  html += '<div style="margin-bottom:18px"><label style="font-size:12px;font-weight:600;color:#555;display:block;margin-bottom:4px">Due Date</label>';
  html += dmyDate('ft-due','',{block:true, style:'padding:10px;padding-right:34px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box'})+'</div>';

  html += '<div style="display:flex;justify-content:flex-end;gap:8px">';
  html += '<button class="btn btn-outline" onclick="tmCloseModal()">Cancel</button>';
  html += '<button class="btn" data-testid="ft-create-btn" onclick="tmCreateFromTemplate()" style="background:#8B5CF6;color:#fff;padding:8px 18px;border:none;border-radius:8px;font-size:13px;cursor:pointer">Create Task</button>';
  html += '</div>';

  html += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', html);

  if (preselectedId) setTimeout(tmPreviewTemplate, 100);
}

function tmPreviewTemplate() {
  const tplId = document.getElementById('ft-template').value;
  const preview = document.getElementById('ft-preview');
  if (!tplId || !preview) { if (preview) preview.innerHTML = ''; return; }

  const tpl = _tmTemplates.find(t => t.template_id === tplId);
  if (!tpl) return;

  let html = '<div style="background:#F9FAFB;border-radius:10px;padding:14px;border-left:3px solid #8B5CF6">';
  html += '<div style="font-size:14px;font-weight:700;margin-bottom:4px">'+tmEsc(tpl.name)+'</div>';
  if (tpl.description) html += '<p style="font-size:12px;color:#666;margin:0 0 8px">'+tmEsc(tpl.description)+'</p>';
  html += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">';
  const pColor = TM_PRIORITY_COLORS[tpl.priority]||'#999';
  html += '<span style="font-size:11px;padding:2px 8px;border-radius:4px;background:'+pColor+'15;color:'+pColor+';font-weight:600;text-transform:uppercase">'+tmEsc(tpl.priority)+'</span>';
  html += '<span style="font-size:11px;padding:2px 8px;border-radius:4px;background:#f0f0f0;text-transform:capitalize">'+tmEsc(tpl.category)+'</span>';
  if (tpl.is_recurring) html += '<span style="font-size:11px;padding:2px 8px;border-radius:4px;background:#ECFDF5;color:#059669">Recurring: '+tmEsc(tpl.recurrence_pattern)+'</span>';
  html += '</div>';
  if ((tpl.subtasks||[]).length > 0) {
    html += '<div style="font-size:12px;color:#555;margin-top:6px"><strong>'+(tpl.subtasks||[]).length+' Subtasks:</strong><ul style="margin:4px 0 0;padding-left:18px">';
    (tpl.subtasks||[]).forEach(st => { html += '<li style="margin-bottom:2px">'+tmEsc(st.title)+'</li>'; });
    html += '</ul></div>';
  }
  html += '</div>';
  preview.innerHTML = html;
}

async function tmCreateFromTemplate() {
  const tplId = document.getElementById('ft-template').value;
  const assignee = document.getElementById('ft-assignee').value;
  if (!tplId) return alert('Please select a template');
  if (!assignee) return alert('Please select an assignee');

  const due = dateISO('ft-due') || '';
  try {
    const url = API+'/tasks/from-template/'+tplId+'?assigned_to='+assignee+'&assigned_by='+currentUser.employee_id+(due?'&due_date='+due:'');
    const res = await fetch(url, {method:'POST'});
    if (!res.ok) { const d = await res.json(); alert('Error: '+(d.detail||'Failed')); return; }
    tmCloseModal();
    await tmReloadTasks();
  } catch(e) { alert('Error: '+e.message); }
}

// ==================== EXPORT CSV ====================
function tmExportCSV() {
  const tasks = tmGetFiltered();
  if (tasks.length === 0) return alert('No tasks to export');

  const headers = ['Task ID','Title','Description','Status','Priority','Category','Assigned To','Assigned To Name','Assigned By','Due Date','Recurring','Recurrence Pattern','Subtasks Total','Subtasks Done','Comments','Created At','Accepted At','Completed At'];
  const rows = tasks.map(t => {
    const stTotal = (t.subtasks||[]).length;
    const stDone = (t.subtasks||[]).filter(s=>s.completed).length;
    return [
      t.task_id,
      '"'+(t.title||'').replace(/"/g,'""')+'"',
      '"'+(t.description||'').replace(/"/g,'""')+'"',
      TM_STATUS_LABELS[t.status]||t.status,
      t.priority,
      t.category||'general',
      t.assigned_to,
      tmUserName(t.assigned_to),
      t.assigned_by,
      t.due_date||'',
      t.is_recurring?'Yes':'No',
      t.recurrence_pattern||'',
      stTotal,
      stDone,
      (t.comments||[]).length,
      t.created_at?window.fmtDateTimeGST(t.created_at):'',
      t.accepted_at?window.fmtDateTimeGST(t.accepted_at):'',
      t.completed_at?window.fmtDateTimeGST(t.completed_at):''
    ].join(',');
  });

  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'tasks_export_'+new Date().toISOString().slice(0,10)+'.csv';
  a.click();
  URL.revokeObjectURL(url);
}

// ==================== BULK ASSIGN ====================
let _baSel = new Set(); // selected employee IDs

function tmShowBulkAssignModal() {
  _baSel = new Set();
  const branches = [...new Set(_tmUsers.map(u => u.branch_name || u.branch_id).filter(Boolean))];
  const departments = [...new Set(_tmUsers.map(u => u.department).filter(Boolean))];

  let h = '<div id="ba-overlay" style="position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9000;display:flex;align-items:center;justify-content:center" onclick="if(event.target===this)this.remove()">';
  h += '<div style="background:#fff;border-radius:14px;width:680px;max-height:85vh;display:flex;flex-direction:column;overflow:hidden" onclick="event.stopPropagation()">';

  // Header
  h += '<div style="padding:18px 22px;border-bottom:1px solid #e5e7eb;display:flex;justify-content:space-between;align-items:center">';
  h += '<h3 style="margin:0;font-size:17px;font-weight:700;color:#1F2937">Bulk Task Assignment</h3>';
  h += '<button onclick="document.getElementById(\'ba-overlay\').remove()" style="background:none;border:none;font-size:22px;cursor:pointer;color:#6B7280">&times;</button>';
  h += '</div>';

  h += '<div style="padding:20px 22px;overflow-y:auto;flex:1">';

  // Template selector
  h += '<div style="margin-bottom:16px"><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Template (optional)</label>';
  h += '<select id="ba-template" data-testid="ba-template" onchange="baTemplateChanged()" style="width:100%;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  h += '<option value="">— No template (manual entry) —</option>';
  _tmTemplates.forEach(t => h += '<option value="'+t.template_id+'">'+tmEsc(t.name)+'</option>');
  h += '</select></div>';

  // Task details
  h += '<div id="ba-manual-fields">';
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px">';
  h += '<div><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Title *</label><input id="ba-title" data-testid="ba-title" placeholder="Task title" style="width:100%;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box"></div>';
  h += '<div><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Due Date</label>'+dmyDate('ba-due','',{block:true, testid:'ba-due', style:'padding:9px 12px;padding-right:34px;border:1px solid #ddd;border-radius:8px;font-size:13px;box-sizing:border-box'})+'</div>';
  h += '</div>';
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px">';
  h += '<div><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Priority</label><select id="ba-priority" data-testid="ba-priority" style="width:100%;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px"><option value="low">Low</option><option value="medium" selected>Medium</option><option value="high">High</option><option value="critical">Critical</option></select></div>';
  h += '<div><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Category</label><select id="ba-category" data-testid="ba-category" style="width:100%;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px">';
  TM_CATEGORIES.forEach(c => h += '<option value="'+c+'">'+c.charAt(0).toUpperCase()+c.slice(1)+'</option>');
  h += '</select></div></div>';
  h += '<div style="margin-bottom:14px"><label style="font-size:12px;font-weight:600;color:#6B7280;display:block;margin-bottom:5px">Description</label><textarea id="ba-desc" data-testid="ba-desc" rows="2" placeholder="Optional description" style="width:100%;padding:9px 12px;border:1px solid #ddd;border-radius:8px;font-size:13px;resize:vertical;box-sizing:border-box"></textarea></div>';
  h += '</div>';

  // Employee selection
  h += '<div style="border-top:1px solid #e5e7eb;padding-top:16px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">';
  h += '<label style="font-size:13px;font-weight:700;color:#1F2937">Select Employees *</label>';
  h += '<span id="ba-count" data-testid="ba-count" style="font-size:12px;color:#6B7280;font-weight:600">0 selected</span>';
  h += '</div>';

  // Filters
  h += '<div style="display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap">';
  h += '<input id="ba-search" data-testid="ba-search" placeholder="Search by name or ID" oninput="baFilterEmployees()" style="flex:1;min-width:160px;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:12px">';
  h += '<select id="ba-f-branch" onchange="baFilterEmployees()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:12px"><option value="">All Branches</option>';
  branches.forEach(b => h += '<option value="'+b+'">'+b+'</option>');
  h += '</select>';
  h += '<select id="ba-f-dept" onchange="baFilterEmployees()" style="padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:12px"><option value="">All Departments</option>';
  departments.forEach(d => h += '<option value="'+d+'">'+d+'</option>');
  h += '</select>';
  h += '<button onclick="baSelectAll()" data-testid="ba-select-all" style="padding:7px 12px;border:1px solid #8B5CF6;border-radius:6px;font-size:12px;background:#fff;color:#8B5CF6;cursor:pointer;font-weight:600">Select All</button>';
  h += '<button onclick="baClearAll()" data-testid="ba-clear-all" style="padding:7px 12px;border:1px solid #EF4444;border-radius:6px;font-size:12px;background:#fff;color:#EF4444;cursor:pointer;font-weight:600">Clear</button>';
  h += '</div>';

  // Employee list
  h += '<div id="ba-emp-list" data-testid="ba-emp-list" style="max-height:200px;overflow-y:auto;border:1px solid #e5e7eb;border-radius:8px">';
  h += baRenderEmployeeRows(_tmUsers);
  h += '</div>';
  h += '</div>';

  h += '</div>';

  // Footer
  h += '<div style="padding:14px 22px;border-top:1px solid #e5e7eb;display:flex;justify-content:flex-end;gap:10px">';
  h += '<button onclick="document.getElementById(\'ba-overlay\').remove()" style="padding:9px 18px;border:1px solid #ddd;border-radius:8px;font-size:13px;background:#fff;cursor:pointer">Cancel</button>';
  h += '<button id="ba-submit-btn" data-testid="ba-submit" onclick="baSubmit()" style="padding:9px 22px;border:none;border-radius:8px;font-size:13px;background:#8B5CF6;color:#fff;cursor:pointer;font-weight:600">Assign to 0 Employees</button>';
  h += '</div>';

  h += '</div></div>';
  document.body.insertAdjacentHTML('beforeend', h);
}

function baRenderEmployeeRows(list) {
  if (!list.length) return '<div style="padding:14px;text-align:center;color:#9CA3AF;font-size:13px">No employees found</div>';
  let h = '';
  list.forEach(u => {
    const checked = _baSel.has(u.employee_id) ? 'checked' : '';
    const dept = u.department || '';
    const branch = u.branch_name || u.branch_id || '';
    h += '<label style="display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid #f3f4f6;cursor:pointer;font-size:13px" data-emp="'+u.employee_id+'">';
    h += '<input type="checkbox" '+checked+' onchange="baToggle(\''+u.employee_id+'\',this.checked)" style="accent-color:#8B5CF6">';
    h += '<span style="font-weight:600;min-width:55px;color:#374151">'+u.employee_id+'</span>';
    h += '<span style="flex:1;color:#1F2937">'+tmEsc(u.name)+'</span>';
    h += '<span style="color:#6B7280;font-size:11px">'+tmEsc([dept,branch].filter(Boolean).join(' · '))+'</span>';
    h += '</label>';
  });
  return h;
}

function baToggle(empId, checked) {
  if (checked) _baSel.add(empId); else _baSel.delete(empId);
  baUpdateCount();
}

function baUpdateCount() {
  const ct = _baSel.size;
  const el = document.getElementById('ba-count');
  if (el) el.textContent = ct + ' selected';
  const btn = document.getElementById('ba-submit-btn');
  if (btn) btn.textContent = 'Assign to ' + ct + ' Employee' + (ct!==1?'s':'');
}

function baFilterEmployees() {
  const search = (document.getElementById('ba-search')?.value || '').toLowerCase();
  const branch = document.getElementById('ba-f-branch')?.value || '';
  const dept = document.getElementById('ba-f-dept')?.value || '';
  const filtered = _tmUsers.filter(u => {
    if (search && !u.name.toLowerCase().includes(search) && !u.employee_id.toLowerCase().includes(search)) return false;
    if (branch && (u.branch_name || u.branch_id) !== branch) return false;
    if (dept && u.department !== dept) return false;
    return true;
  });
  const el = document.getElementById('ba-emp-list');
  if (el) el.innerHTML = baRenderEmployeeRows(filtered);
}

function baSelectAll() {
  const search = (document.getElementById('ba-search')?.value || '').toLowerCase();
  const branch = document.getElementById('ba-f-branch')?.value || '';
  const dept = document.getElementById('ba-f-dept')?.value || '';
  _tmUsers.forEach(u => {
    if (search && !u.name.toLowerCase().includes(search) && !u.employee_id.toLowerCase().includes(search)) return;
    if (branch && (u.branch_name || u.branch_id) !== branch) return;
    if (dept && u.department !== dept) return;
    _baSel.add(u.employee_id);
  });
  baFilterEmployees();
  baUpdateCount();
}

function baClearAll() {
  _baSel.clear();
  baFilterEmployees();
  baUpdateCount();
}

function baTemplateChanged() {
  const tplId = document.getElementById('ba-template')?.value;
  const manualFields = document.getElementById('ba-manual-fields');
  if (tplId && manualFields) {
    const tpl = _tmTemplates.find(t => t.template_id === tplId);
    if (tpl) {
      const titleEl = document.getElementById('ba-title');
      const descEl = document.getElementById('ba-desc');
      if (titleEl) titleEl.value = tpl.name;
      if (descEl) descEl.value = tpl.description || '';
    }
  }
}

async function baSubmit() {
  if (_baSel.size === 0) return alert('Please select at least one employee');
  const tplId = document.getElementById('ba-template')?.value;
  const title = document.getElementById('ba-title')?.value?.trim();
  if (!tplId && !title) return alert('Please enter a title or select a template');

  const btn = document.getElementById('ba-submit-btn');
  const origText = btn?.textContent;
  if (btn) { btn.textContent = 'Assigning...'; btn.disabled = true; }

  try {
    const body = {
      employee_ids: [..._baSel],
      assigned_by: currentUser.employee_id,
      title: title || undefined,
      description: document.getElementById('ba-desc')?.value || undefined,
      due_date: dateISO('ba-due') || undefined,
      priority: document.getElementById('ba-priority')?.value || 'medium',
      category: document.getElementById('ba-category')?.value || 'general',
      template_id: tplId || undefined,
    };

    const res = await fetch(API+'/tasks/bulk-assign', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if (!res.ok) { const e = await res.json(); throw new Error(e.detail || 'Failed'); }
    const data = await res.json();
    alert('Successfully assigned ' + data.employee_count + ' tasks!');
    document.getElementById('ba-overlay')?.remove();
    await renderTaskManagement(document.getElementById('content'));
  } catch(e) {
    alert('Error: '+e.message);
    if (btn) { btn.textContent = origText; btn.disabled = false; }
  }
}