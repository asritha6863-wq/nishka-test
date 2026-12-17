/** Every module the Home screen can show, and the permission key that decides it (moved here from app/(tabs)/index.tsx so the
 *  Home tiles and the module pages read one list). Who sees a module is decided only by the server's /my-modules answer. */
export type PlatformModule = { key: string; icon: string; title: string; description: string; color: string; route: string | null; roles: string[]; priority: number; comingSoon?: boolean };

// Module definitions for the Nishka One platform dashboard
export const PLATFORM_MODULES: PlatformModule[] = [
  {
    key: 'ai-search', icon: 'sparkles-outline', title: 'Nishka AI',
    description: 'Chat about sales, walk-ins, incentives, scheme customers & SOP policies',
    color: '#7C3AED', route: '/ai/assistant',
    roles: ['superadmin', 'coo', 'chairman', 'md', 'director', 'cluster_director', 'zonal_director', 'hr'], priority: 0.5
  },
  { 
    key: 'sop', icon: 'document-text-outline', title: 'SOP Platform', 
    description: 'SOPs, compliance tracking & checklists',
    color: '#3F51B5', route: '/modules/sop-hub', roles: ['all'], priority: 1
  },
  { 
    key: 'hrms', icon: 'people-outline', title: 'HR & Team', 
    description: 'Forms, reviews, attendance & employees',
    color: '#C04365', route: '/modules/hr-hub', roles: ['all'], priority: 2
  },
  {
    key: 'hr-module', icon: 'briefcase-outline', title: 'HR Module',
    description: 'Vacancies, hiring, interviews & your HR tasks',
    color: '#7B1E3A', route: '/hr/module', roles: ['all'], priority: 2.1
  },
  {
    key: 'chairman-report', icon: 'mic-outline', title: "Chairman's report",
    description: 'Everything that needs you, in text and voice',
    color: '#5B2A86', route: '/chairman/report', roles: ['superadmin', 'chairman', 'md'], priority: 0.5
  },
  {
    key: 'internal-control', icon: 'shield-checkmark-outline', title: 'Internal Control',
    description: 'Budgets, purchase checks, projects & audit views',
    color: '#1F5F5B', route: '/ic', roles: ['superadmin', 'chairman', 'md'], priority: 2.2
  },
  { 
    key: 'tickets', icon: 'ticket-outline', title: 'Helpdesk', 
    description: 'Support tickets & requests',
    color: '#9C27B0', route: '/modules/tickets-hub', roles: ['all'], priority: 4
  },
  {
    key: 'training', icon: 'school-outline', title: 'Training',
    description: 'Your trainings, the calendar & attendance',
    color: '#B45309', route: '/training', roles: ['all'], priority: 4.2
  },
  { 
    key: 'sales-turnover', icon: 'trending-up-outline', title: 'Sales & Turnover', 
    description: 'Store sales, ranking & performance',
    color: '#1565C0', route: '/(tabs)/sales', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'md', 'director', 'cluster_director', 'zonal_director', 'manager', 'hod'], priority: 4.5
  },
  { 
    key: 'form-scores', icon: 'bar-chart-outline', title: 'Form Scores', 
    description: 'View employee form scores by branch',
    color: '#4CAF50', route: '/hr/score-dashboard', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'director', 'cluster_director', 'zonal_director'], priority: 5
  },
  { 
    key: 'incentives', icon: 'trophy-outline', title: 'Incentives', 
    description: 'Scheme incentives & bonuses',
    color: '#D4AF37', route: '/incentives', roles: ['all'], priority: 6
  },
  { 
    key: 'attendance', icon: 'time-outline', title: 'Attendance, Leave & Payslips', 
    description: 'Punch in / out, leave & payslips',
    // pt.447 — right after Ask Nishka (first tile for staff without it) so punch-in is one tap from the home screen
    color: '#0288D1', route: '/attendance', roles: ['all'], priority: 0.6
  },
  {
    // pt.634 — My Duty for every employee: own published duties + duty swaps (Permission Center → My Duty: View / Swap duty)
    key: 'my-duty', icon: 'calendar-number-outline', title: 'My Duty',
    description: 'Your shifts, weekly off & duty swaps',
    color: '#4338CA', route: '/attendance/my-roster', roles: ['all'], priority: 0.7
  },
  {
    // pt.526 — salaries from one Excel sheet (Permission Center 'Employee Salaries': HR / Super Admin / 007 by default)
    key: 'salaries', icon: 'cash-outline', title: 'Employee Salaries',
    description: 'Salary sheet upload & list',
    color: '#047857', route: '/payroll/salaries', roles: ['hr', 'superadmin'], priority: 6.3
  },
  {
    // pt.418 — Duty Roster planning for store managers / Store Directors / HR (shown only to people with roster authority — server rule)
    key: 'duty-roster', icon: 'calendar-outline', title: 'Duty Roster',
    description: 'Plan shifts, approve, swaps & attendance match',
    color: '#5B21B6', route: '/duty-roster',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.25
  },
  { 
    key: 'crm', icon: 'people-circle-outline', title: 'CRM', 
    description: 'Customer relationships & lead tracking',
    color: '#E91E63', route: '/crm', roles: ['all'], priority: 6.4
  },
  { 
    key: 'walk-ins', icon: 'footsteps-outline', title: 'Walk-In Tracker', 
    description: 'Foot traffic analytics & peak hours',
    color: '#FF6F00', route: '/walk-ins', 
    roles: ['all'], priority: 6.45
  },
  { 
    key: 'branch-performance', icon: 'analytics-outline', title: 'Branch Performance', 
    description: 'Sales, GP & scheme breakdown',
    color: '#00897B', route: '/director/scheme-performance', 
    roles: ['director', 'cluster_director', 'zonal_director'], priority: 6.5
  },
  {
    key: 'branch-compare', icon: 'git-compare-outline', title: 'Compare Branches',
    description: 'Head-to-head Sales / GP / Schemes',
    color: '#6366F1', route: '/director/branch-compare',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.51
  },
  {
    key: 'top-salespeople', icon: 'trophy-outline', title: 'Top Salespeople',
    description: 'Company-wide leaderboard',
    color: '#F59E0B', route: '/director/top-salespeople',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.52
  },
  {
    key: 'my-team', icon: 'people-outline', title: 'My Team',
    description: 'Everyone you own — sales vs target at a glance',
    color: '#0EA5E9', route: '/director/my-team',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.53
  },
  {
    key: 'unassigned-staff', icon: 'person-add-outline', title: 'Unassigned Staff',
    description: 'Salespeople with no director — fix before targets',
    color: '#DC2626', route: '/director/unassigned-staff',
    roles: ['director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.54
  },
  { 
    key: 'sales-targets', icon: 'flag-outline', title: 'Set Sales Targets', 
    description: 'Salesperson Sales & GP targets',
    color: '#C04365', route: '/director/employee-sales-targets', 
    roles: ['director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.6
  },
  {
    // pt.381 — Monday scheme payout sheets (new enrolments at policy rate − staged clawbacks) + editable policy
    key: 'scheme-payouts', icon: 'cash-outline', title: 'Scheme Payouts',
    description: 'Monday incentive sheets · mark paid · policy',
    color: '#9D174D', route: '/scheme/payouts',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.62
  },
  {
    // pt.381 — scheme customer CRM: payments made, due / overdue / stopped, incentive stage
    key: 'scheme-customers', icon: 'people-circle-outline', title: 'Scheme Customers',
    description: 'Who paid, who is overdue, who stopped',
    color: '#BE185D', route: '/scheme/customers',
    roles: ['all'], priority: 6.63
  },
  {
    // pt.385 — follow-up desk: only due / overdue / stopped customers to call or WhatsApp; granted per employee in the Permission Center
    key: 'scheme-followup', icon: 'call-outline', title: 'Scheme Follow-up',
    description: 'Customers to call · WhatsApp · log reminders',
    color: '#9D174D', route: '/scheme/followup',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.64
  },
  { 
    key: 'target-audit', icon: 'receipt-outline', title: 'Target Audit Log', 
    description: 'History of Sales/GP target changes',
    color: '#B45309', route: '/director/target-audit', 
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.65
  },
  { 
    key: 'performance-review', icon: 'speedometer-outline', title: 'Performance Review', 
    description: 'Monthly hit/miss + category breakdown',
    color: '#7C3AED', route: '/director/performance-review', 
    roles: ['director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.7
  },
  { 
    key: 'stock-turn', icon: 'cube-outline', title: 'Stock Turn', 
    description: 'Inventory velocity by category & product',
    color: '#0D9488', route: '/director/stock-turn', 
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.75
  },
  {
    // pt.306 — Procurement is its own module (not for every employee): requests, approvals, POs & spend
    key: 'procurement', icon: 'cart-outline', title: 'Procurement',
    description: 'Purchase requests, approvals, POs & spend',
    color: '#0F766E', route: '/procurement',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.76
  },
  {
    // pt.308 — IT asset register: laptops, desktops, mobiles, SIMs, cameras — who has what, what it's worth
    key: 'assets', icon: 'laptop-outline', title: 'IT Assets',
    description: 'Register, hand-over, warranty & value',
    color: '#0E7490', route: '/it-assets',
    roles: ['director', 'cluster_director', 'zonal_director', 'hod', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.77
  },
  {
    // pt.353 — Travel requests: raise, approve, choose options, tickets & vouchers. Visibility = Permission Center tick (RBAC key `travel`).
    key: 'travel', icon: 'airplane-outline', title: 'Travel',
    description: 'Trips, approvals, tickets & vouchers',
    color: '#1D4ED8', route: '/travel',
    roles: ['all'], priority: 6.772
  },
  {
    // pt.317 — WhatsApp delivery board: IT team (dept IT) + 007 / 107 + SuperAdmin (see getVisibleModules special-case)
    key: 'whatsapp-delivery', icon: 'logo-whatsapp', title: 'WhatsApp Delivery',
    description: 'Sent · delivered · read — flagged numbers',
    color: '#128C7E', route: '/whatsapp-delivery',
    roles: ['superadmin', 'coo'], priority: 6.775
  },
  {
    // pt.533 — Message Log: every WhatsApp / e-mail / in-app message to one person (Super Admin / 007 / HR)
    key: 'message-log', icon: 'mail-open-outline', title: 'Message Log',
    description: 'What was sent to a person — and did it arrive',
    color: '#C04365', route: '/message-log',
    roles: ['superadmin', 'hr'], priority: 6.776
  },
  {
    key: 'security-log', icon: 'shield-checkmark-outline', title: 'Security Log',
    description: 'Blocked screenshot attempts — who, when & where',
    color: '#EF4444', route: '/security-log',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.78
  },
  { 
    key: 'incentive-audit', icon: 'shield-checkmark-outline', title: 'Incentive Audit', 
    description: 'Retroactive top-up owed (pieces fix)',
    color: '#B45309', route: '/director/incentive-audit', 
    roles: ['director', 'coo', 'chairman', 'md', 'hr', 'superadmin'], priority: 6.8
  },
  {
    key: 'profit-warnings', icon: 'alert-circle-outline', title: 'Profit Warnings',
    description: 'Capped bills to review before payout',
    color: '#DC2626', route: '/director/profit-warnings',
    roles: ['director', 'zonal_director', 'cluster_director', 'coo', 'chairman', 'md', 'hr', 'superadmin'], priority: 6.81
  },
  {
    key: 'leadership-reports', icon: 'podium-outline', title: 'Leadership Reports',
    description: 'GP alerts, gold sales analysis & discount leaderboard',
    color: '#7C2D12', route: '/leadership', roles: ['superadmin'], priority: 6.82
  },
  { 
    key: 'workflow-hub', icon: 'git-network-outline', title: 'Workflows', 
    description: 'Requests, approvals & automations',
    color: '#00BCD4', route: '/workflows', roles: ['superadmin', 'coo'], priority: 7
  },
  { 
    key: 'reports', icon: 'pie-chart-outline', title: 'Reports & Analytics', 
    description: 'Insights & data visualization',
    color: '#607D8B', route: '/(tabs)/analytics', roles: ['hr', 'superadmin', 'coo', 'chairman', 'md', 'hod', 'director', 'cluster_director', 'zonal_director'], priority: 8
  },
  { 
    key: 'incidents', icon: 'warning-outline', title: 'Incident Reports', 
    description: 'Log & track workplace incidents',
    color: '#F44336', route: null, roles: ['all'], comingSoon: true, priority: 9
  },
  { 
    key: 'task-management', icon: 'checkbox-outline', title: 'Tasks',
    description: 'My tasks today, team tasks and reviews',
    color: '#FF6F00', route: '/task', roles: ['all'], priority: 10
  },
];

export const MODULE_KEY_MAP: { [key: string]: string } = {
      'hrms': 'hr_team', 'forms': 'forms', 'sales': 'sales',
      'sales-turnover': 'sales-turnover',
      'incentives': 'incentives', 'attendance': 'attendance', 'payroll': 'attendance',
      'tasks': 'tasks', 'task-management': 'tasks', 'tickets': 'tickets',
      'appraisals': 'appraisals', 'quarterly': 'quarterly', 'workflows': 'workflows', 'workflow-hub': 'workflows',
      'reports': 'reports', 'incidents': 'incidents', 'crm': 'crm',
      'walk-ins': 'walk_ins',
      // v213.47 — Sales dashboard sub-tiles wired into RBAC, one key per tile.
      'branch-performance': 'branch-performance',
      'branch-compare':     'branch-compare',
      'top-salespeople':    'top-salespeople',
      'sales-targets':      'sales-targets',
      'performance-review': 'performance-review',
      'incentive-audit':    'incentive-audit',
      'profit-warnings':    'profit-warnings',
      'stock-turn':         'stock-turn',
      'procurement':        'procurement',
      'assets':             'assets',
      'travel':             'travel',
      'scheme-followup':    'scheme_followup',
      'duty-roster':        'duty_roster',
      'my-duty':            'my_duty',
};

/** The modules this person may use: the server's answer is the only source of truth (no role-based fallback). */
export function allowedModules(perms: Record<string, any>): PlatformModule[] {
  if (!perms || Object.keys(perms).length === 0) return [];
  return PLATFORM_MODULES.filter((m) => {
    const k = MODULE_KEY_MAP[m.key] || m.key;
    if (Object.prototype.hasOwnProperty.call(perms, k)) return !!perms[k];
    return !!perms[m.key.replace(/-/g, '_')];
  });
}
