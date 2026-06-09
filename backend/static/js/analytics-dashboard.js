// ==================== ANALYTICS DASHBOARD ====================
let _adData = null;

const AD_STATUS_COLORS = {created:'#6B7280',accepted:'#3B82F6',in_progress:'#F59E0B',under_review:'#8B5CF6',approved:'#10B981',rejected:'#EF4444',pending:'#9CA3AF',cancelled:'#9CA3AF'};
const AD_PRIORITY_COLORS = {low:'#6B7280',medium:'#3B82F6',high:'#F59E0B',critical:'#EF4444'};
const AD_STAGE_COLORS = {new:'#6B7280',contacted:'#3B82F6',qualified:'#8B5CF6',proposal:'#F59E0B',negotiation:'#EC4899',won:'#10B981',lost:'#EF4444'};

async function renderAnalyticsDashboard(c) {
  c.innerHTML = '<div style="text-align:center;padding:60px"><div class="spinner"></div><p style="color:#6B7280;margin-top:12px">Loading analytics...</p></div>';
  try {
    const res = await fetch(API+'/analytics/dashboard');
    _adData = await res.json();
    adRender(c);
  } catch(e) {
    c.innerHTML = '<div style="text-align:center;padding:60px;color:#EF4444">Failed to load analytics: '+e.message+'</div>';
  }
}

function adRender(c) {
  const d = _adData;
  let h = '<div data-testid="analytics-dashboard" style="max-width:1400px;margin:0 auto">';

  // ── Overview Cards ──
  h += '<div data-testid="ad-overview" style="display:grid;grid-template-columns:repeat(6,1fr);gap:14px;margin-bottom:28px">';
  h += adStatCard('Employees', d.overview.total_employees, '#3B82F6', 'fa-users');
  h += adStatCard('Branches', d.overview.total_branches, '#8B5CF6', 'fa-store');
  h += adStatCard('Tasks', d.overview.total_tasks, '#F59E0B', 'fa-tasks');
  h += adStatCard('Tickets', d.overview.total_tickets, '#EC4899', 'fa-ticket');
  h += adStatCard('CRM Leads', d.overview.total_crm_leads, '#10B981', 'fa-bullseye');
  h += adStatCard('Published Forms', d.overview.total_forms, '#6366F1', 'fa-file-alt');
  h += '</div>';

  // ── Row 1: Task Analytics + CRM Pipeline ──
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:24px">';

  // Task Analytics Card
  h += '<div data-testid="ad-tasks" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px">';
  h += '<h3 style="margin:0;font-size:16px;font-weight:700;color:#1F2937">Task Analytics</h3>';
  h += '<div style="display:flex;gap:10px">';
  h += '<span style="font-size:12px;padding:4px 10px;border-radius:12px;background:#FEF3C7;color:#92400E;font-weight:600">'+d.tasks.overdue+' Overdue</span>';
  h += '<span style="font-size:12px;padding:4px 10px;border-radius:12px;background:#D1FAE5;color:#065F46;font-weight:600">'+d.tasks.completion_rate+'% Complete</span>';
  h += '</div></div>';

  // Status distribution bars
  h += '<div style="margin-bottom:16px">';
  h += '<div style="font-size:11px;font-weight:600;color:#6B7280;text-transform:uppercase;margin-bottom:8px">Status Distribution</div>';
  const statuses = d.tasks.by_status;
  const maxStat = Math.max(...Object.values(statuses), 1);
  Object.entries(statuses).forEach(([s, cnt]) => {
    const pct = Math.round(cnt / maxStat * 100);
    const label = s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
    h += '<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">';
    h += '<span style="width:90px;font-size:11px;color:#374151;font-weight:500;text-align:right">'+label+'</span>';
    h += '<div style="flex:1;background:#f3f4f6;border-radius:6px;height:22px;overflow:hidden">';
    h += '<div style="width:'+pct+'%;height:100%;background:'+(AD_STATUS_COLORS[s]||'#6B7280')+';border-radius:6px;display:flex;align-items:center;justify-content:flex-end;padding-right:8px;min-width:30px">';
    h += '<span style="font-size:10px;color:#fff;font-weight:700">'+cnt+'</span></div></div>';
    h += '</div>';
  });
  h += '</div>';

  // Priority breakdown
  h += '<div style="font-size:11px;font-weight:600;color:#6B7280;text-transform:uppercase;margin-bottom:8px">By Priority</div>';
  h += '<div style="display:flex;gap:10px">';
  ['critical','high','medium','low'].forEach(p => {
    const cnt = d.tasks.by_priority[p] || 0;
    h += '<div style="flex:1;text-align:center;padding:10px 6px;background:#f9fafb;border-radius:8px;border:1px solid #e5e7eb">';
    h += '<div style="font-size:20px;font-weight:800;color:'+(AD_PRIORITY_COLORS[p])+'">'+cnt+'</div>';
    h += '<div style="font-size:10px;color:#6B7280;font-weight:600;text-transform:uppercase;margin-top:2px">'+p+'</div>';
    h += '</div>';
  });
  h += '</div>';
  h += '</div>';

  // CRM Pipeline Card
  h += '<div data-testid="ad-crm" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px">';
  h += '<h3 style="margin:0;font-size:16px;font-weight:700;color:#1F2937">CRM Pipeline</h3>';
  h += '<span style="font-size:12px;padding:4px 10px;border-radius:12px;background:#DBEAFE;color:#1E40AF;font-weight:600">'+d.crm.conversion_rate+'% Conversion</span>';
  h += '</div>';

  // Pipeline value cards
  h += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-bottom:16px">';
  h += '<div style="padding:12px;background:linear-gradient(135deg,#EEF2FF,#E0E7FF);border-radius:10px;text-align:center">';
  h += '<div style="font-size:18px;font-weight:800;color:#4338CA">'+d.crm.total_leads+'</div>';
  h += '<div style="font-size:10px;color:#6366F1;font-weight:600">Total Leads</div></div>';
  h += '<div style="padding:12px;background:linear-gradient(135deg,#F0FDF4,#DCFCE7);border-radius:10px;text-align:center">';
  h += '<div style="font-size:18px;font-weight:800;color:#166534">AED '+adFormatNum(d.crm.won_value)+'</div>';
  h += '<div style="font-size:10px;color:#16A34A;font-weight:600">Won Value</div></div>';
  h += '<div style="padding:12px;background:linear-gradient(135deg,#FFF7ED,#FED7AA);border-radius:10px;text-align:center">';
  h += '<div style="font-size:18px;font-weight:800;color:#9A3412">AED '+adFormatNum(d.crm.pipeline_value)+'</div>';
  h += '<div style="font-size:10px;color:#EA580C;font-weight:600">Pipeline Value</div></div>';
  h += '</div>';

  // Stage funnel
  h += '<div style="font-size:11px;font-weight:600;color:#6B7280;text-transform:uppercase;margin-bottom:8px">Lead Stage Funnel</div>';
  const stages = d.crm.by_stage;
  const stageOrder = ['new','contacted','qualified','proposal','negotiation','won','lost'];
  const maxStage = Math.max(...Object.values(stages), 1);
  stageOrder.forEach(s => {
    const cnt = stages[s] || 0;
    if (cnt === 0) return;
    const pct = Math.round(cnt / maxStage * 100);
    h += '<div style="display:flex;align-items:center;gap:10px;margin-bottom:5px">';
    h += '<span style="width:80px;font-size:11px;color:#374151;font-weight:500;text-align:right;text-transform:capitalize">'+s+'</span>';
    h += '<div style="flex:1;background:#f3f4f6;border-radius:6px;height:20px;overflow:hidden">';
    h += '<div style="width:'+pct+'%;height:100%;background:'+(AD_STAGE_COLORS[s]||'#6B7280')+';border-radius:6px;display:flex;align-items:center;justify-content:flex-end;padding-right:8px;min-width:30px">';
    h += '<span style="font-size:10px;color:#fff;font-weight:700">'+cnt+'</span></div></div>';
    h += '</div>';
  });

  // Source breakdown
  h += '<div style="font-size:11px;font-weight:600;color:#6B7280;text-transform:uppercase;margin:14px 0 8px">By Source</div>';
  h += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
  Object.entries(d.crm.by_source).forEach(([src, cnt]) => {
    h += '<span style="font-size:11px;padding:5px 12px;border-radius:16px;background:#F3F4F6;color:#374151;font-weight:600">'+src+' <b style="color:#8B5CF6">'+cnt+'</b></span>';
  });
  h += '</div>';
  h += '</div>';

  h += '</div>';

  // ── Row 2: Branch Rankings + Top Performers ──
  h += '<div style="display:grid;grid-template-columns:1.3fr 0.7fr;gap:20px;margin-bottom:24px">';

  // Branch Rankings
  h += '<div data-testid="ad-branch-rankings" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<h3 style="margin:0 0 16px;font-size:16px;font-weight:700;color:#1F2937">Branch Rankings</h3>';
  if (d.branch_rankings.length === 0) {
    h += '<div style="text-align:center;padding:30px;color:#9CA3AF">No branch data available</div>';
  } else {
    h += '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    h += '<thead><tr style="border-bottom:2px solid #e5e7eb">';
    h += '<th style="text-align:left;padding:8px 6px;color:#6B7280;font-weight:600">Rank</th>';
    h += '<th style="text-align:left;padding:8px 6px;color:#6B7280;font-weight:600">Branch</th>';
    h += '<th style="text-align:center;padding:8px 6px;color:#6B7280;font-weight:600">Tasks</th>';
    h += '<th style="text-align:center;padding:8px 6px;color:#6B7280;font-weight:600">Task Rate</th>';
    h += '<th style="text-align:center;padding:8px 6px;color:#6B7280;font-weight:600">CRM Leads</th>';
    h += '<th style="text-align:center;padding:8px 6px;color:#6B7280;font-weight:600">CRM Win %</th>';
    h += '<th style="text-align:center;padding:8px 6px;color:#6B7280;font-weight:600">Score</th>';
    h += '</tr></thead><tbody>';
    d.branch_rankings.forEach((br, i) => {
      const medal = i === 0 ? '<span style="color:#F59E0B;font-size:14px">&#9733;</span>' : i === 1 ? '<span style="color:#9CA3AF;font-size:14px">&#9733;</span>' : i === 2 ? '<span style="color:#CD7F32;font-size:14px">&#9733;</span>' : '';
      const bg = i % 2 === 0 ? '#f9fafb' : '#fff';
      h += '<tr style="background:'+bg+';cursor:pointer" onclick="adBranchDrilldown(\''+br.branch_id+'\')" title="Click for details">';
      h += '<td style="padding:10px 6px;font-weight:700;color:#374151">'+medal+' #'+(i+1)+'</td>';
      h += '<td style="padding:10px 6px;font-weight:600;color:#1F2937">'+br.name+'</td>';
      h += '<td style="padding:10px 6px;text-align:center;color:#374151">'+br.task_approved+'/'+br.task_total+'</td>';
      h += '<td style="padding:10px 6px;text-align:center">';
      h += '<span style="padding:3px 8px;border-radius:10px;font-size:11px;font-weight:700;background:'+(br.task_rate>=70?'#D1FAE5;color:#065F46':br.task_rate>=40?'#FEF3C7;color:#92400E':'#FEE2E2;color:#991B1B')+'">'+br.task_rate+'%</span>';
      h += '</td>';
      h += '<td style="padding:10px 6px;text-align:center;color:#374151">'+br.lead_won+'/'+br.lead_total+'</td>';
      h += '<td style="padding:10px 6px;text-align:center">';
      h += '<span style="padding:3px 8px;border-radius:10px;font-size:11px;font-weight:700;background:'+(br.lead_rate>=50?'#D1FAE5;color:#065F46':'#F3F4F6;color:#374151')+'">'+br.lead_rate+'%</span>';
      h += '</td>';
      h += '<td style="padding:10px 6px;text-align:center">';
      h += '<div style="display:inline-flex;align-items:center;gap:6px">';
      h += '<div style="width:50px;background:#f3f4f6;border-radius:4px;height:8px;overflow:hidden"><div style="width:'+Math.min(br.composite_score,100)+'%;height:100%;background:'+(br.composite_score>=60?'#10B981':br.composite_score>=30?'#F59E0B':'#EF4444')+';border-radius:4px"></div></div>';
      h += '<span style="font-weight:800;font-size:13px;color:#1F2937">'+br.composite_score+'</span>';
      h += '</div></td>';
      h += '</tr>';
    });
    h += '</tbody></table>';
  }
  h += '</div>';

  // Top Performers
  h += '<div data-testid="ad-top-performers" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<h3 style="margin:0 0 16px;font-size:16px;font-weight:700;color:#1F2937">Top Performers</h3>';
  if (d.tasks.top_assignees.length === 0) {
    h += '<div style="text-align:center;padding:30px;color:#9CA3AF">No task data yet</div>';
  } else {
    d.tasks.top_assignees.forEach((a, i) => {
      const initials = a.name.split(' ').slice(0,2).map(w => w[0]).join('');
      const colors = ['#3B82F6','#8B5CF6','#EC4899','#F59E0B','#10B981','#EF4444','#6366F1','#14B8A6','#F97316','#06B6D4'];
      const bg = colors[i % colors.length];
      h += '<div style="display:flex;align-items:center;gap:12px;padding:10px 0;cursor:pointer;'+(i < d.tasks.top_assignees.length-1 ? 'border-bottom:1px solid #f3f4f6':'')+ '" onclick="adEmployeeDrilldown(\''+a.employee_id+'\')" title="Click for details">';
      h += '<div style="width:36px;height:36px;border-radius:50%;background:'+bg+';display:flex;align-items:center;justify-content:center;color:#fff;font-size:12px;font-weight:700;flex-shrink:0">'+initials+'</div>';
      h += '<div style="flex:1;min-width:0">';
      h += '<div style="font-size:12px;font-weight:600;color:#1F2937;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'+a.name+'</div>';
      h += '<div style="font-size:10px;color:#6B7280">'+a.employee_id+(a.department?' &middot; '+a.department:'')+'</div>';
      h += '</div>';
      h += '<div style="text-align:right;flex-shrink:0">';
      h += '<div style="font-size:14px;font-weight:800;color:'+(a.rate >= 70 ? '#10B981' : a.rate >= 40 ? '#F59E0B' : '#6B7280')+'">'+a.rate+'%</div>';
      h += '<div style="font-size:10px;color:#9CA3AF">'+a.approved+'/'+a.total+' done</div>';
      h += '</div></div>';
    });
  }
  h += '</div>';

  h += '</div>';

  // ── Row 3: Category Breakdown + Ticket Summary ──
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:24px">';

  // Category breakdown
  h += '<div data-testid="ad-categories" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<h3 style="margin:0 0 16px;font-size:16px;font-weight:700;color:#1F2937">Task Categories</h3>';
  const catColors = {general:'#6B7280',inventory:'#8B5CF6',sales:'#3B82F6',hr:'#EC4899',compliance:'#F59E0B',operations:'#10B981',maintenance:'#EF4444',other:'#9CA3AF'};
  const cats = d.tasks.by_category;
  const maxCat = Math.max(...Object.values(cats), 1);
  h += '<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">';
  Object.entries(cats).forEach(([cat, cnt]) => {
    const pct = Math.round(cnt / d.tasks.total * 100);
    h += '<div style="padding:14px;background:#f9fafb;border-radius:10px;border-left:4px solid '+(catColors[cat]||'#6B7280')+'">';
    h += '<div style="display:flex;justify-content:space-between;align-items:center">';
    h += '<span style="font-size:12px;font-weight:600;color:#374151;text-transform:capitalize">'+cat+'</span>';
    h += '<span style="font-size:16px;font-weight:800;color:'+(catColors[cat]||'#6B7280')+'">'+cnt+'</span>';
    h += '</div>';
    h += '<div style="margin-top:6px;background:#e5e7eb;border-radius:4px;height:6px;overflow:hidden">';
    h += '<div style="width:'+pct+'%;height:100%;background:'+(catColors[cat]||'#6B7280')+';border-radius:4px"></div>';
    h += '</div>';
    h += '<div style="font-size:10px;color:#9CA3AF;margin-top:4px">'+pct+'% of total</div>';
    h += '</div>';
  });
  h += '</div></div>';

  // Tickets summary
  h += '<div data-testid="ad-tickets" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:22px">';
  h += '<h3 style="margin:0 0 16px;font-size:16px;font-weight:700;color:#1F2937">Helpdesk Summary</h3>';
  const tk = d.tickets;
  const tkResRate = tk.total > 0 ? Math.round(tk.resolved / tk.total * 100) : 0;
  h += '<div style="display:flex;gap:14px;margin-bottom:20px">';
  h += '<div style="flex:1;padding:16px;background:linear-gradient(135deg,#EEF2FF,#E0E7FF);border-radius:10px;text-align:center">';
  h += '<div style="font-size:28px;font-weight:800;color:#4338CA">'+tk.total+'</div>';
  h += '<div style="font-size:11px;color:#6366F1;font-weight:600">Total Tickets</div></div>';
  h += '<div style="flex:1;padding:16px;background:linear-gradient(135deg,#FFF7ED,#FED7AA);border-radius:10px;text-align:center">';
  h += '<div style="font-size:28px;font-weight:800;color:#9A3412">'+tk.open+'</div>';
  h += '<div style="font-size:11px;color:#EA580C;font-weight:600">Open</div></div>';
  h += '<div style="flex:1;padding:16px;background:linear-gradient(135deg,#F0FDF4,#DCFCE7);border-radius:10px;text-align:center">';
  h += '<div style="font-size:28px;font-weight:800;color:#166534">'+tk.resolved+'</div>';
  h += '<div style="font-size:11px;color:#16A34A;font-weight:600">Resolved</div></div>';
  h += '</div>';

  // Resolution rate gauge
  h += '<div style="text-align:center;padding:14px 0">';
  h += '<div style="font-size:11px;font-weight:600;color:#6B7280;text-transform:uppercase;margin-bottom:10px">Resolution Rate</div>';
  h += '<div style="position:relative;width:120px;height:120px;margin:0 auto">';
  h += '<svg viewBox="0 0 36 36" style="width:120px;height:120px;transform:rotate(-90deg)">';
  h += '<circle cx="18" cy="18" r="15.9" fill="none" stroke="#e5e7eb" stroke-width="3"></circle>';
  h += '<circle cx="18" cy="18" r="15.9" fill="none" stroke="'+(tkResRate>=70?'#10B981':tkResRate>=40?'#F59E0B':'#EF4444')+'" stroke-width="3" stroke-dasharray="'+tkResRate+' '+(100-tkResRate)+'" stroke-linecap="round"></circle>';
  h += '</svg>';
  h += '<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;color:#1F2937">'+tkResRate+'%</div>';
  h += '</div></div>';
  h += '</div>';

  h += '</div>';

  h += '</div>';
  c.innerHTML = h;
}

function adStatCard(label, value, color, icon) {
  return '<div data-testid="ad-stat-'+label.toLowerCase().replace(/\s/g,'-')+'" style="background:#fff;border-radius:12px;border:1px solid #e5e7eb;padding:18px;position:relative;overflow:hidden">' +
    '<div style="position:absolute;top:12px;right:14px;width:36px;height:36px;border-radius:10px;background:'+color+'15;display:flex;align-items:center;justify-content:center"><i class="fas '+icon+'" style="color:'+color+';font-size:15px"></i></div>' +
    '<div style="font-size:28px;font-weight:800;color:#1F2937">'+value+'</div>' +
    '<div style="font-size:11px;font-weight:600;color:#6B7280;margin-top:2px">'+label+'</div>' +
    '</div>';
}

function adFormatNum(n) {
  if (n >= 1000000) return (n/1000000).toFixed(1)+'M';
  if (n >= 1000) return (n/1000).toFixed(1)+'K';
  return n.toLocaleString();
}

// ==================== DRILL-DOWN PANELS ====================

function adCloseDrilldown() {
  document.getElementById('ad-drilldown')?.remove();
}

function adDrilldownShell(title, innerHtml) {
  let h = '<div id="ad-drilldown" style="position:fixed;inset:0;z-index:9000;display:flex" onclick="if(event.target===this)adCloseDrilldown()">';
  h += '<div style="flex:1" onclick="adCloseDrilldown()"></div>';
  h += '<div style="width:640px;background:#fff;box-shadow:-4px 0 24px rgba(0,0,0,.12);display:flex;flex-direction:column;animation:adSlideIn .25s ease">';
  h += '<div style="padding:18px 22px;border-bottom:1px solid #e5e7eb;display:flex;justify-content:space-between;align-items:center">';
  h += '<h3 style="margin:0;font-size:17px;font-weight:700;color:#1F2937">'+title+'</h3>';
  h += '<button onclick="adCloseDrilldown()" style="background:none;border:none;font-size:24px;cursor:pointer;color:#6B7280;line-height:1">&times;</button>';
  h += '</div>';
  h += '<div style="flex:1;overflow-y:auto;padding:20px 22px">'+innerHtml+'</div>';
  h += '</div></div>';
  // Add animation
  if (!document.getElementById('ad-anim-style')) {
    const style = document.createElement('style');
    style.id = 'ad-anim-style';
    style.textContent = '@keyframes adSlideIn{from{transform:translateX(100%)}to{transform:translateX(0)}}';
    document.head.appendChild(style);
  }
  document.getElementById('ad-drilldown')?.remove();
  document.body.insertAdjacentHTML('beforeend', h);
}

// ── Branch Drill-Down ──
async function adBranchDrilldown(branchId) {
  adDrilldownShell('Loading...', '<div style="text-align:center;padding:40px"><div class="spinner"></div></div>');
  try {
    const _eid = (typeof currentUser !== 'undefined' && currentUser) ? currentUser.employee_id : '';
    const res = await fetch(API+'/analytics/branch/'+branchId+'?employee_id='+encodeURIComponent(_eid));
    const d = await res.json();
    let h = '';

    // Branch header
    h += '<div style="margin-bottom:20px">';
    h += '<div style="font-size:20px;font-weight:800;color:#1F2937">'+d.branch_name+'</div>';
    h += '<div style="font-size:12px;color:#6B7280;margin-top:2px">Branch ID: '+d.branch_id+'</div>';
    h += '</div>';

    // Stats row
    h += '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:22px">';
    h += adDDStatCard(d.tasks.total, 'Tasks', '#3B82F6');
    h += adDDStatCard(d.tasks.overdue, 'Overdue', '#EF4444');
    h += adDDStatCard(d.crm.total_leads, 'CRM Leads', '#8B5CF6');
    h += adDDStatCard(d.employees.total, 'Employees', '#10B981');
    h += '</div>';

    // Task status breakdown
    h += '<div style="margin-bottom:20px">';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:10px">Task Status Distribution</div>';
    if (d.tasks.total === 0) {
      h += '<div style="padding:16px;background:#f9fafb;border-radius:8px;text-align:center;color:#9CA3AF;font-size:13px">No tasks assigned to this branch</div>';
    } else {
      const maxS = Math.max(...Object.values(d.tasks.by_status), 1);
      Object.entries(d.tasks.by_status).forEach(([s, cnt]) => {
        const pct = Math.round(cnt / maxS * 100);
        const label = s.replace(/_/g,' ').replace(/\b\w/g, c=>c.toUpperCase());
        h += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:5px">';
        h += '<span style="width:80px;font-size:11px;text-align:right;color:#374151;font-weight:500">'+label+'</span>';
        h += '<div style="flex:1;background:#f3f4f6;border-radius:5px;height:18px;overflow:hidden">';
        h += '<div style="width:'+pct+'%;height:100%;background:'+(AD_STATUS_COLORS[s]||'#6B7280')+';border-radius:5px;min-width:28px;display:flex;align-items:center;justify-content:flex-end;padding-right:6px">';
        h += '<span style="font-size:10px;color:#fff;font-weight:700">'+cnt+'</span></div></div></div>';
      });
      h += '<div style="margin-top:6px;font-size:12px;color:#10B981;font-weight:600">Completion rate: '+d.tasks.completion_rate+'%</div>';
    }
    h += '</div>';

    // CRM leads by stage
    h += '<div style="margin-bottom:20px">';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:10px">CRM Leads ('+d.crm.total_leads+') &middot; Contacts: '+d.crm.contacts+'</div>';
    if (d.crm.total_leads === 0) {
      h += '<div style="padding:16px;background:#f9fafb;border-radius:8px;text-align:center;color:#9CA3AF;font-size:13px">No CRM leads for this branch</div>';
    } else {
      Object.entries(d.crm.by_stage).forEach(([stage, cnt]) => {
        h += '<span style="display:inline-block;margin:0 6px 6px 0;padding:5px 12px;border-radius:16px;font-size:11px;font-weight:600;background:'+(AD_STAGE_COLORS[stage]||'#6B7280')+'20;color:'+(AD_STAGE_COLORS[stage]||'#6B7280')+'">'+stage+': '+cnt+'</span>';
      });
      // Recent leads
      if (d.crm.recent_leads.length) {
        h += '<div style="margin-top:10px">';
        d.crm.recent_leads.forEach(l => {
          h += '<div style="padding:8px 10px;background:#f9fafb;border-radius:6px;margin-bottom:4px;font-size:12px;display:flex;justify-content:space-between">';
          h += '<span style="font-weight:600;color:#1F2937">'+l.title+'</span>';
          h += '<span style="color:'+(AD_STAGE_COLORS[l.stage]||'#6B7280')+';font-weight:600;text-transform:capitalize">'+l.stage+'</span>';
          h += '</div>';
        });
        h += '</div>';
      }
    }
    h += '</div>';

    // Recent tasks
    h += '<div style="margin-bottom:20px">';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:10px">Recent Tasks</div>';
    if (!d.tasks.recent.length) {
      h += '<div style="padding:16px;background:#f9fafb;border-radius:8px;text-align:center;color:#9CA3AF;font-size:13px">No recent tasks</div>';
    } else {
      d.tasks.recent.forEach(t => {
        const statusColor = AD_STATUS_COLORS[t.status] || '#6B7280';
        const priColor = AD_PRIORITY_COLORS[t.priority] || '#6B7280';
        h += '<div style="padding:10px 12px;background:#f9fafb;border-radius:8px;margin-bottom:6px;border-left:3px solid '+statusColor+'">';
        h += '<div style="display:flex;justify-content:space-between;align-items:center">';
        h += '<span style="font-size:12px;font-weight:600;color:#1F2937">'+t.title+'</span>';
        h += '<span style="font-size:10px;padding:2px 8px;border-radius:10px;background:'+statusColor+'18;color:'+statusColor+';font-weight:600;text-transform:capitalize">'+t.status.replace(/_/g,' ')+'</span>';
        h += '</div>';
        h += '<div style="font-size:11px;color:#6B7280;margin-top:3px">'+t.task_id+' &middot; '+(t.assigned_to_name||t.assigned_to)+' &middot; <span style="color:'+priColor+'">'+t.priority+'</span>'+(t.due_date?' &middot; Due: '+t.due_date:'')+'</div>';
        h += '</div>';
      });
    }
    h += '</div>';

    // Employee stats
    h += '<div>';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:10px">Employee Task Stats ('+d.employees.total+' employees)</div>';
    if (!d.employees.stats.length) {
      h += '<div style="padding:16px;background:#f9fafb;border-radius:8px;text-align:center;color:#9CA3AF;font-size:13px">No employee data</div>';
    } else {
      h += '<table style="width:100%;border-collapse:collapse;font-size:11px">';
      h += '<thead><tr style="border-bottom:2px solid #e5e7eb"><th style="text-align:left;padding:6px;color:#6B7280">Employee</th><th style="text-align:center;padding:6px;color:#6B7280">Tasks</th><th style="text-align:center;padding:6px;color:#6B7280">Done</th><th style="text-align:center;padding:6px;color:#6B7280">Rate</th></tr></thead><tbody>';
      d.employees.stats.forEach((e, i) => {
        h += '<tr style="background:'+(i%2===0?'#f9fafb':'#fff')+';cursor:pointer" onclick="adEmployeeDrilldown(\''+e.employee_id+'\')">';
        h += '<td style="padding:7px 6px"><b>'+e.employee_id+'</b> '+e.name+'</td>';
        h += '<td style="padding:7px 6px;text-align:center">'+e.total_tasks+'</td>';
        h += '<td style="padding:7px 6px;text-align:center;color:#10B981;font-weight:600">'+e.approved+'</td>';
        h += '<td style="padding:7px 6px;text-align:center"><span style="padding:2px 6px;border-radius:8px;font-size:10px;font-weight:700;background:'+(e.rate>=70?'#D1FAE5;color:#065F46':e.rate>=40?'#FEF3C7;color:#92400E':'#F3F4F6;color:#6B7280')+'">'+e.rate+'%</span></td>';
        h += '</tr>';
      });
      h += '</tbody></table>';
    }
    h += '</div>';

    adDrilldownShell(d.branch_name + ' — Detail', h);
  } catch(e) {
    adDrilldownShell('Error', '<div style="padding:20px;color:#EF4444">'+e.message+'</div>');
  }
}

// ── Employee Drill-Down ──
async function adEmployeeDrilldown(empId) {
  adDrilldownShell('Loading...', '<div style="text-align:center;padding:40px"><div class="spinner"></div></div>');
  try {
    const res = await fetch(API+'/analytics/employee/'+empId);
    const d = await res.json();
    let h = '';

    // Employee header
    const emp = d.employee;
    const initials = emp.name.split(' ').slice(0,2).map(w=>w[0]).join('');
    h += '<div style="display:flex;align-items:center;gap:16px;margin-bottom:22px">';
    h += '<div style="width:52px;height:52px;border-radius:50%;background:#6366F1;display:flex;align-items:center;justify-content:center;color:#fff;font-size:18px;font-weight:700;flex-shrink:0">'+initials+'</div>';
    h += '<div>';
    h += '<div style="font-size:18px;font-weight:800;color:#1F2937">'+emp.name+'</div>';
    h += '<div style="font-size:12px;color:#6B7280">'+emp.employee_id+(emp.department?' &middot; '+emp.department:'')+(emp.designation?' &middot; '+emp.designation:'')+(emp.branch_name?' &middot; '+emp.branch_name:'')+'</div>';
    h += '</div></div>';

    // Stats row
    h += '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:22px">';
    h += adDDStatCard(d.tasks.total, 'Total Tasks', '#3B82F6');
    h += adDDStatCard(d.tasks.completion_rate+'%', 'Completion', '#10B981');
    h += adDDStatCard(d.tasks.acceptance_rate+'%', 'Acceptance', '#8B5CF6');
    h += adDDStatCard(d.tasks.overdue, 'Overdue', '#EF4444');
    h += '</div>';

    // Avg completion time
    if (d.tasks.avg_completion_days !== null) {
      h += '<div style="padding:12px 14px;background:linear-gradient(135deg,#EEF2FF,#E0E7FF);border-radius:10px;margin-bottom:18px;display:flex;align-items:center;gap:10px">';
      h += '<span style="font-size:11px;font-weight:600;color:#6366F1">Avg Completion Time</span>';
      h += '<span style="font-size:18px;font-weight:800;color:#4338CA">'+d.tasks.avg_completion_days+' days</span>';
      h += '</div>';
    }

    // Status breakdown
    h += '<div style="margin-bottom:18px">';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:8px">Status Breakdown</div>';
    h += '<div style="display:flex;gap:8px;flex-wrap:wrap">';
    Object.entries(d.tasks.by_status).forEach(([s, cnt]) => {
      const label = s.replace(/_/g,' ').replace(/\b\w/g, c=>c.toUpperCase());
      h += '<div style="padding:8px 14px;border-radius:10px;background:'+(AD_STATUS_COLORS[s]||'#6B7280')+'14;text-align:center">';
      h += '<div style="font-size:16px;font-weight:800;color:'+(AD_STATUS_COLORS[s]||'#6B7280')+'">'+cnt+'</div>';
      h += '<div style="font-size:10px;color:#6B7280;font-weight:600">'+label+'</div>';
      h += '</div>';
    });
    h += '</div></div>';

    // Priority breakdown
    h += '<div style="margin-bottom:18px">';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:8px">Priority Breakdown</div>';
    h += '<div style="display:flex;gap:8px">';
    ['critical','high','medium','low'].forEach(p => {
      const cnt = d.tasks.by_priority[p] || 0;
      if (cnt === 0) return;
      h += '<span style="padding:5px 12px;border-radius:16px;font-size:11px;font-weight:700;background:'+(AD_PRIORITY_COLORS[p])+'18;color:'+(AD_PRIORITY_COLORS[p])+'">'+p+': '+cnt+'</span>';
    });
    h += '</div></div>';

    // Task timeline
    h += '<div>';
    h += '<div style="font-size:13px;font-weight:700;color:#1F2937;margin-bottom:10px">Task Timeline ('+d.tasks.timeline.length+' recent)</div>';
    if (!d.tasks.timeline.length) {
      h += '<div style="padding:16px;background:#f9fafb;border-radius:8px;text-align:center;color:#9CA3AF;font-size:13px">No tasks assigned</div>';
    } else {
      d.tasks.timeline.forEach((t, i) => {
        const statusColor = AD_STATUS_COLORS[t.status] || '#6B7280';
        const isLast = i === d.tasks.timeline.length - 1;
        h += '<div style="display:flex;gap:12px;padding-bottom:'+(isLast?'0':'12px')+';">';
        // Timeline dot + line
        h += '<div style="display:flex;flex-direction:column;align-items:center;width:20px;flex-shrink:0">';
        h += '<div style="width:10px;height:10px;border-radius:50%;background:'+statusColor+';flex-shrink:0"></div>';
        if (!isLast) h += '<div style="width:2px;flex:1;background:#e5e7eb;margin-top:4px"></div>';
        h += '</div>';
        // Task card
        h += '<div style="flex:1;padding:10px 12px;background:#f9fafb;border-radius:8px;border-left:3px solid '+statusColor+'">';
        h += '<div style="display:flex;justify-content:space-between;align-items:center">';
        h += '<span style="font-size:12px;font-weight:600;color:#1F2937">'+t.title+'</span>';
        h += '<span style="font-size:10px;padding:2px 8px;border-radius:10px;background:'+statusColor+'18;color:'+statusColor+';font-weight:600;text-transform:capitalize">'+t.status.replace(/_/g,' ')+'</span>';
        h += '</div>';
        h += '<div style="font-size:11px;color:#6B7280;margin-top:3px">';
        h += t.task_id+' &middot; by '+(t.assigned_by_name||t.assigned_by);
        h += ' &middot; <span style="color:'+(AD_PRIORITY_COLORS[t.priority]||'#6B7280')+'">'+t.priority+'</span>';
        if (t.due_date) h += ' &middot; Due: '+t.due_date;
        h += '</div>';
        h += '<div style="font-size:10px;color:#9CA3AF;margin-top:3px">';
        if (t.created_at) h += 'Created: '+t.created_at.slice(0,10);
        if (t.accepted_at) h += ' &middot; Accepted: '+t.accepted_at.slice(0,10);
        if (t.completed_at) h += ' &middot; Completed: '+t.completed_at.slice(0,10);
        h += '</div>';
        h += '</div></div>';
      });
    }
    h += '</div>';

    adDrilldownShell(emp.name + ' — Performance', h);
  } catch(e) {
    adDrilldownShell('Error', '<div style="padding:20px;color:#EF4444">'+e.message+'</div>');
  }
}

function adDDStatCard(value, label, color) {
  return '<div style="padding:12px;background:'+color+'0A;border-radius:10px;text-align:center;border:1px solid '+color+'20">' +
    '<div style="font-size:20px;font-weight:800;color:'+color+'">'+value+'</div>' +
    '<div style="font-size:10px;color:#6B7280;font-weight:600;margin-top:2px">'+label+'</div>' +
    '</div>';
}
