import { api } from '../../services/api';

/** Every page of the web admin portal (backend/static/portal.html renderSidebar), grouped for the wide-screen Home.
 *  Visibility copies the portal's own canSeeModule() so the Home never offers a page the portal would hide.
 *  The portal still checks access itself (and keeps its own sign-in), so this list only decides what is shown. */
export type PortalAccess = {
  portal_access: string[]; is_admin: boolean; role?: string;
  held_actions?: Record<string, string[]>; payroll_access?: boolean;
};
export type PortalSection = { key: string; label: string };
type Rule = 'root' | 'block' | 'manual' | 'hr-admin' | 'super' | 'dashboard' | 'approver';
type Item = PortalSection & { rule?: Rule };

export const PORTAL_GROUPS: { title: string; items: Item[] }[] = [
  { title: 'Overview', items: [
    { key: 'dashboard', label: 'Dashboard', rule: 'dashboard' },
    { key: 'manual', label: 'Manual / Help', rule: 'manual' },
    { key: 'tutorials', label: 'Tutorials (send to team)', rule: 'hr-admin' },
  ] },
  { title: 'People', items: [
    { key: 'users', label: 'Employee Management', rule: 'root' },
    { key: 'approver-contacts', label: 'Approver Contacts', rule: 'approver' },
    { key: 'scores', label: 'Score Dashboard', rule: 'root' },
    { key: 'store-ranking', label: 'Store Ranking', rule: 'root' },
    { key: 'employee-positions', label: 'Employee Positions', rule: 'root' },
    { key: 'hr-completed', label: 'Completed Reviews', rule: 'root' },
    { key: 'team-assignment', label: 'Team Assignment' },
    { key: 'employee-feedback', label: 'Employee Feedback' },
    { key: 'profile-approvals', label: 'Profile Approvals' },
    { key: 'hr-scheduler', label: 'HR Scheduler' },
    { key: 'performance-reports', label: 'Performance Reports' },
  ] },
  { title: 'Attendance settings', items: [
    { key: 'shift-master', label: 'Shift Master' },
    { key: 'weekly-off-rules', label: 'Weekly Off Rules' },
    { key: 'leave-accrual-rules', label: 'Leave Accrual Rules' },
    { key: 'leave-documents', label: 'Leave Documents' },
    { key: 'holiday-master', label: 'Holiday Master' },
    { key: 'roster-management', label: 'Roster Management' },
    { key: 'duty-roster', label: 'Duty Roster' },
    { key: 'leave-accrual-run', label: 'Leave Accrual Run' },
    { key: 'branch-locations', label: 'Branch GPS Locations' },
    { key: 'face-approvals', label: 'Face Registration Approvals' },
    { key: 'biotime-dashboard', label: 'BioTime Integration' },
    { key: 'mobile-checkin-config', label: 'Mobile Check-in Config' },
    { key: 'late-rules', label: 'Late & Salary Cut-off Rules' },
  ] },
  { title: 'Payroll', items: [
    { key: 'attendance-sheet', label: 'Monthly Attendance Sheet' },
    { key: 'payroll-settings', label: 'Payroll Settings' },
    { key: 'salary-grades', label: 'Salary Grades' },
    { key: 'employee-salary', label: 'Employee Salary' },
    { key: 'advances', label: 'Advances / Loans' },
    { key: 'payroll-process', label: 'Payroll Processing' },
    { key: 'payslips', label: 'Payslips' },
    { key: 'payroll-analytics', label: 'Payroll Analytics' },
  ] },
  { title: 'Sales & incentives', items: [
    { key: 'sales-dashboard', label: 'Sales Dashboard' },
    { key: 'sales-analysis', label: 'Sales Analysis' },
    { key: 'salesperson-linking', label: 'Salesperson Linking' },
    { key: 'target-audit', label: 'Target Audit Log' },
    { key: 'stock-turn', label: 'Stock Turn' },
    { key: 'incentive-settings', label: 'Incentive Settings' },
    { key: 'incentive-pool', label: 'Pool Distribution' },
    { key: 'incentive-calculator', label: 'Incentive Calculator' },
    { key: 'incentive-exemptions', label: 'Zero-Making Exemptions' },
    { key: 'scheduled-reports', label: 'Scheduled Reports' },
  ] },
  { title: 'Customers', items: [
    { key: 'crm-admin', label: 'CRM' },
    { key: 'walkins-admin', label: 'Walk-Ins Admin' },
    { key: 'scheme-customers', label: 'Scheme Customers' },
  ] },
  { title: 'Operations', items: [
    { key: 'procurement', label: 'Procurement' },
    { key: 'travel', label: 'Travel' },
    { key: 'it-assets', label: 'IT Assets' },
    { key: 'branches-admin', label: 'Branches' },
    { key: 'licence-calendar', label: 'Licence Calendar' },
    { key: 'sop-management', label: 'SOP Management' },
    { key: 'task-management', label: 'Task Management' },
    { key: 'task-compliance', label: 'Task Compliance' },
  ] },
  { title: 'Helpdesk & training', items: [
    { key: 'ticket-dashboard', label: 'Ticketing Dashboard' },
    { key: 'helpdesk-settings', label: 'Helpdesk / SLA' },
    { key: 'ticket-visibility', label: 'Ticket Visibility' },
    { key: 'ticket-categories-mgmt', label: 'Ticket Categories' },
    { key: 'ticket-routing', label: 'Ticket Routing Settings' },
    { key: 'ticket-escalation', label: 'Store Ticket Escalation' },
    { key: 'escalation-board', label: 'Escalation Board' },
    { key: 'training-planner', label: 'Training Planner' },
    { key: 'training-status', label: 'Training Status' },
  ] },
  { title: 'Data & reports', items: [
    { key: 'upload', label: 'Data Upload' },
    { key: 'reports', label: 'Reports & Download' },
    { key: 'forms', label: 'Form Management' },
    { key: 'master-settings', label: 'Master Settings' },
    { key: 'categories', label: 'Categories' },
    { key: 'analytics-dashboard', label: 'Analytics Dashboard' },
    { key: 'db-backup', label: 'Database Backup' },
    { key: 'data-migration', label: 'Data Migration' },
    { key: 'category-remap', label: 'Category Re-map' },
  ] },
  { title: 'Messaging & AI', items: [
    { key: 'notification-center', label: 'Notification Center' },
    { key: 'notification-report', label: 'Notification Report' },
    { key: 'message-log', label: 'Message Log', rule: 'hr-admin' },
    { key: 'email-settings', label: 'Email Settings' },
    { key: 'nexus-settings', label: 'Messaging Provider (e& Nexus)' },
    { key: 'alert-config', label: 'Alert Configuration' },
    { key: 'ai-assistant', label: 'Nishka AI Assistant' },
  ] },
  { title: 'System & security', items: [
    { key: 'settings', label: 'System Settings' },
    { key: 'api-config', label: 'API Configuration' },
    { key: 'api-docs', label: 'API Documentation' },
    { key: 'erp-integration', label: 'JewelStep ERP' },
    { key: 'admin-management', label: 'Admin Management' },
    { key: 'permission-center', label: 'Permission Center' },
    { key: 'password-mgmt', label: 'Password Management' },
    { key: 'password-progress', label: 'Password Progress' },
    { key: 'login-audit', label: 'Login Audit' },
    { key: 'trusted-devices-admin', label: 'Trusted Devices' },
    { key: 'audit-log', label: 'Audit Log' },
    { key: 'security-log', label: 'Security Log' },
    { key: 'download-log', label: 'Download Log' },
    { key: 'scheduled-jobs', label: 'Scheduled Jobs', rule: 'super' },
    { key: 'view-as', label: 'View As Staff', rule: 'super' },
  ] },
];

// portal.html ALLOWED_ROLES: these roles see every page when their personal list is empty (director excluded)
const ALLOWED_ROLES = ['hr', 'coo', 'chairman', 'superadmin', 'it', 'md'];
const RBAC_KEY: Record<string, string> = {
  'attendance-sheet': 'attendance_sheet', 'late-rules': 'attendance_sheet', 'employee-salary': 'payroll_salary',
  'payroll-process': 'payroll_salary', 'payslips': 'payroll_salary', 'payroll-analytics': 'payroll_salary', 'leave-documents': 'leave_documents',
};

/** Same answer as portal.html canSeeModule(). */
export function canSeeModule(a: PortalAccess, key: string): boolean {
  const rbac = RBAC_KEY[key];
  if (['payroll-process', 'payslips'].includes(key) && !a.payroll_access) return false;
  if (rbac && !((a.held_actions || {})[rbac] || []).includes('view')) return false;
  if (key === 'leave-documents') return true;
  if (a.is_admin === true) return true;
  const list = a.portal_access || [];
  if (list.length > 0) return list.includes(key);
  return ALLOWED_ROLES.includes(String(a.role || '').toLowerCase());
}

function visible(a: PortalAccess, it: Item, employeeId: string): boolean {
  const role = String(a.role || '').toLowerCase();
  const list = a.portal_access || [];
  const block = a.is_admin || list.length > 0;   // the portal's main list needs admin or a personal list
  const superUser = role === 'superadmin' || employeeId === '007';
  const hrAdmin = a.is_admin || ['superadmin', 'hr'].includes(role);
  switch (it.rule) {
    case 'root': return canSeeModule(a, it.key);
    case 'approver': return canSeeModule(a, 'users');
    case 'dashboard': return a.is_admin || (list.length > 0 ? list.includes('dashboard') : ALLOWED_ROLES.concat('director').includes(role));
    case 'manual': return a.is_admin || role === 'superadmin';
    case 'hr-admin': return it.key === 'message-log' ? block && (hrAdmin || employeeId === '007') : hrAdmin;
    case 'super': return block && superUser && (it.key === 'view-as' || canSeeModule(a, it.key));
    default: return it.key === 'leave-documents' ? canSeeModule(a, it.key) : block && canSeeModule(a, it.key);
  }
}

export function visiblePortalGroups(a: PortalAccess | null, employeeId: string): { title: string; items: PortalSection[] }[] {
  if (!a) return [];
  return PORTAL_GROUPS.map(g => ({ title: g.title, items: g.items.filter(it => visible(a, it, employeeId)).map(({ key, label }) => ({ key, label })) }))
    .filter(g => g.items.length);
}

export async function loadPortalAccess(employeeId: string): Promise<PortalAccess | null> {
  if (!employeeId) return null;
  const r = await api.get(`/users/${encodeURIComponent(employeeId)}/portal-access`, { params: { requester_id: employeeId } });
  return r.data as PortalAccess;
}

/** The portal page link; the portal keeps ?page= through its own sign-in and lands there afterwards. */
export function portalUrl(key: string): string {
  return `${api.defaults.baseURL || '/api'}/portal?page=${encodeURIComponent(key)}`;
}
