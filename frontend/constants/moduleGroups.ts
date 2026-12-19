/** The Home tiles: each groups the modules (constants/platformModules.ts) and a few direct screens. A group shows when the person
 *  may use at least one thing in it; a group with only one thing opens it straight away. Anything the server grants that is in no
 *  group lands in "More", so no module is ever lost from Home. To move a module to another tile, move its key here. */
export type GroupLink = { key: string; title: string; icon: string; route: string; needs: string };   // needs = a module / permission key
export type CardId = 'security' | 'delivery' | 'escalation' | 'leadership' | 'duty' | 'assets' | 'forms' | 'hrstats' | 'requisitions' | 'signatures'
  | 'spend' | 'budget' | 'conversion' | 'streak' | 'licences';
export type ModuleGroup = { key: string; title: string; icon: string; modules: string[]; links?: GroupLink[]; cards?: CardId[]; portal?: boolean };

export const MODULE_GROUPS: ModuleGroup[] = [
  { key: 'dashboard', title: 'Dashboard', icon: 'grid-outline', modules: ['reports', 'chairman-report', 'leadership-reports', 'workflow-hub'],
    cards: ['security', 'delivery', 'escalation', 'leadership'] },
  { key: 'attendance', title: 'Attendance', icon: 'finger-print-outline', modules: ['attendance', 'my-duty', 'duty-roster', 'salaries'],
    links: [{ key: 'leave', title: 'Leave', icon: 'airplane-outline', route: '/attendance/my-leaves', needs: 'attendance' },
            { key: 'payslips', title: 'Payslips', icon: 'cash-outline', route: '/payroll/payslips', needs: 'attendance' }],
    cards: ['duty'] },
  { key: 'tasks', title: 'Tasks', icon: 'checkbox-outline', modules: ['task-management'] },
  { key: 'my-hr', title: 'My HR', icon: 'id-card-outline', modules: [],
    links: [{ key: 'attendance', title: 'Attendance', icon: 'calendar-outline', route: '/attendance', needs: 'attendance' },
            { key: 'payslips', title: 'Payslips', icon: 'cash-outline', route: '/payroll/payslips', needs: 'attendance' },
            { key: 'my-duty', title: 'My duty', icon: 'time-outline', route: '/attendance/my-roster', needs: 'my-duty' },
            { key: 'training', title: 'Training', icon: 'easel-outline', route: '/training', needs: 'training' },
            { key: 'leave', title: 'Leave', icon: 'airplane-outline', route: '/attendance/my-leaves', needs: 'attendance' },
            { key: 'review', title: 'My review', icon: 'trending-up-outline', route: '/(tabs)/assessments', needs: 'appraisals' }],
    cards: ['assets', 'forms'] },
  { key: 'people', title: 'People', icon: 'people-outline', modules: ['hrms', 'hr-module', 'my-team', 'unassigned-staff', 'form-scores', 'performance-review'],
    links: [{ key: 'team', title: 'Team', icon: 'people-circle-outline', route: '/(tabs)/team', needs: 'hr_team' },
            // the HR module's sections (they used to be reached only through its sidebar)
            { key: 'employees', title: 'Employees', icon: 'id-card-outline', route: '/hr/employees', needs: 'hr:people' },
            { key: 'org', title: 'Company structure', icon: 'git-network-outline', route: '/hr/org', needs: 'hr:any' },
            { key: 'hr-assets', title: 'Assets', icon: 'laptop-outline', route: '/hr/assets', needs: 'hr:any' },
            { key: 'complaints', title: 'Complaints', icon: 'chatbox-ellipses-outline', route: '/hr/complaints', needs: 'hr:any' },
            { key: 'exits', title: 'Exits', icon: 'log-out-outline', route: '/hr/exits', needs: 'hr:any' },
            { key: 'hr-approvals', title: 'HR approvals', icon: 'checkmark-circle-outline', route: '/hr/approvals', needs: 'hr:approvals' },
            { key: 'hr-roles', title: 'HR roles', icon: 'shield-checkmark-outline', route: '/hr/module-access', needs: 'hr:admin' },
            { key: 'hr-dashboard', title: 'HR dashboard', icon: 'speedometer-outline', route: '/hr/module', needs: 'hr:any' }],
    cards: ['hrstats'] },
  // Onboarding: the whole way from a vacancy to a new joiner. Who sees each link = the HR module's own rules (hr:… keys, useHomeAccess)
  { key: 'onboarding', title: 'Onboarding', icon: 'person-add-outline', modules: [],
    links: [{ key: 'vacancies', title: 'Vacancy requests', icon: 'document-text-outline', route: '/hr/vacancies', needs: 'hr:vacancies' },
            { key: 'hiring', title: 'Hiring', icon: 'briefcase-outline', route: '/hr/jobs', needs: 'hr:staff' },
            { key: 'candidates', title: 'Candidates', icon: 'people-outline', route: '/hr/candidates', needs: 'hr:staff' },
            { key: 'interviews', title: 'Interviews', icon: 'chatbubbles-outline', route: '/hr/interviews', needs: 'hr:interviews' },
            { key: 'positions', title: 'Position master', icon: 'list-outline', route: '/hr/position-master', needs: 'hr:positions' },
            { key: 'interns', title: 'Interns', icon: 'school-outline', route: '/hr/employees?kind=intern', needs: 'hr:people' },
            { key: 'talent-pool', title: 'Talent pool', icon: 'albums-outline', route: '/hr/talent-pool', needs: 'hr:staff' },
            { key: 'new-joiners', title: 'New joiners', icon: 'clipboard-outline', route: '/hr/onboarding', needs: 'hr:positions' }] },
  { key: 'procurement', title: 'Procurement', icon: 'cart-outline', modules: ['procurement', 'assets', 'travel'],
    cards: ['requisitions', 'signatures', 'spend', 'budget'] },
  { key: 'sales', title: 'Sales', icon: 'trending-up-outline',
    modules: ['sales-turnover', 'incentives', 'branch-performance', 'branch-compare', 'top-salespeople', 'sales-targets', 'stock-turn', 'target-audit', 'incentive-audit',
              'profit-warnings', 'walk-ins', 'scheme-customers', 'scheme-followup', 'scheme-payouts'],
    cards: ['conversion', 'streak'] },
  { key: 'accounts', title: 'Accounts', icon: 'book-outline', modules: ['internal-control'],
    links: [{ key: 'ic', title: 'Internal Control', icon: 'shield-checkmark-outline', route: '/ic', needs: 'hr:ic' },
            { key: 'ic-purchases', title: 'Purchase approvals', icon: 'cart-outline', route: '/ic/purchases', needs: 'hr:ic' },
            { key: 'ic-audit', title: 'Control & audit', icon: 'eye-outline', route: '/ic/audit', needs: 'hr:ic' },
            { key: 'ic-budget', title: 'Financial year & budget', icon: 'cash-outline', route: '/ic/budget', needs: 'hr:ic-budget' },
            { key: 'books', title: 'Books import', icon: 'cloud-upload-outline', route: '/ic/books', needs: 'hr:books' },
            { key: 'journal', title: 'Journal entry', icon: 'create-outline', route: '/ic/books/journal', needs: 'hr:journal' },
            { key: 'trial-balance', title: 'Trial balance', icon: 'scale-outline', route: '/ic/books/trial-balance', needs: 'hr:books' },
            { key: 'ledger', title: 'Ledger', icon: 'book-outline', route: '/ic/books/ledger', needs: 'hr:books' },
            { key: 'profit-loss', title: 'Profit & loss', icon: 'trending-up-outline', route: '/ic/books/profit-loss', needs: 'hr:books' },
            { key: 'balance-sheet', title: 'Balance sheet', icon: 'document-text-outline', route: '/ic/books/balance-sheet', needs: 'hr:books' },
            { key: 'budget-vs-actual', title: 'Budget vs actual', icon: 'stats-chart-outline', route: '/ic/books/budget-vs-actual', needs: 'hr:books' }] },
  { key: 'sop', title: 'SOP', icon: 'clipboard-outline', modules: ['sop'] },
  { key: 'helpdesk', title: 'Helpdesk', icon: 'help-buoy-outline', modules: ['tickets'] },
  { key: 'chat', title: 'Chat', icon: 'chatbubble-outline', modules: [], links: [{ key: 'chat', title: 'Chat', icon: 'chatbubble-outline', route: '/chat', needs: 'chat' }] },
  { key: 'ai', title: 'Nishka AI', icon: 'sparkles-outline', modules: ['ai-search'] },
  { key: 'crm', title: 'CRM', icon: 'briefcase-outline', modules: ['crm'] },
  { key: 'admin', title: 'Admin', icon: 'settings-outline', modules: ['whatsapp-delivery', 'message-log', 'security-log'],
    links: [{ key: 'admin-control', title: 'Users, access & masters', icon: 'shield-checkmark-outline', route: '/admin/control', needs: 'admin-tab' },
            { key: 'admin-import-users', title: 'Import users', icon: 'cloud-upload-outline', route: '/admin/import-users', needs: 'admin-tab' },
            { key: 'admin-settings', title: 'Admin settings', icon: 'construct-outline', route: '/(tabs)/hr', needs: 'admin-tab' }],
    cards: ['licences'], portal: true },
];

/** "My work today" items counted on a Home tile: the first matching path start decides the tile (most specific first). */
export const WORK_BADGE: [string, string][] = [
  ['/ic/purchases', 'procurement'], ['/procurement', 'procurement'], ['/ic', 'accounts'], ['/task', 'tasks'],
  ['/hr/interviews', 'people'], ['/hr/vacancies', 'people'], ['/hr/complaints', 'people'], ['/attendance', 'attendance'], ['/duty-roster', 'attendance'],
];

/** Short tile labels (the module title is used when a module has none). */
export const TILE_LABEL: Record<string, string> = {
  'reports': 'Reports', 'chairman-report': "Chairman's report", 'leadership-reports': 'Leadership', 'workflow-hub': 'Workflows',
  'attendance': 'Attendance', 'my-duty': 'My duty', 'duty-roster': 'Duty roster', 'salaries': 'Salaries', 'task-management': 'Tasks',
  'incentives': 'Incentives', 'hrms': 'Team records', 'hr-module': 'Hiring', 'my-team': 'My team', 'unassigned-staff': 'Unassigned staff',
  'form-scores': 'Form scores', 'performance-review': 'Performance', 'procurement': 'Purchases', 'assets': 'IT assets', 'travel': 'Travel',
  'sales-turnover': 'Sales & turnover', 'branch-performance': 'Branches', 'branch-compare': 'Compare branches', 'top-salespeople': 'Top salespeople',
  'sales-targets': 'Sales targets', 'stock-turn': 'Stock turn', 'target-audit': 'Target log', 'incentive-audit': 'Incentive audit',
  'profit-warnings': 'Profit warnings', 'crm': 'CRM', 'walk-ins': 'Walk-ins', 'scheme-customers': 'Scheme customers', 'scheme-followup': 'Scheme follow-up',
  'scheme-payouts': 'Scheme payouts', 'internal-control': 'Accounts', 'sop': 'SOP', 'tickets': 'Helpdesk', 'ai-search': 'Nishka AI',
  'whatsapp-delivery': 'WhatsApp delivery', 'message-log': 'Message log', 'security-log': 'Security log', 'training': 'Training',
};
