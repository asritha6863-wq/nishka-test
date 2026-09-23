// Mirrors backend helpers/privacy.py — the server enforces these; this only shapes the UI.
const OWNER_IDS = ['007'];
export const FULL_PROFILE_VIEWER_IDS = ['007', '110'];
export const BRANCH_COMPARE_IDS = ['007', '107'];
export const BRANCH_COMPARE_ROLES = ['chairman', 'superadmin'];

type U = { employee_id?: string; role?: string } | null | undefined;

const isSuper = (u: U) => !!u && ((u.role || '').toLowerCase() === 'superadmin' || OWNER_IDS.includes(u.employee_id || ''));

/** Full employee record (mobile, e-mails, DOB, documents…) — own record always allowed. */
export const canViewFullProfiles = (u: U, targetId?: string) =>
  !!u && ((!!targetId && u.employee_id === targetId) || isSuper(u) || FULL_PROFILE_VIEWER_IDS.includes(u.employee_id || ''));

export const canCompareBranches = (u: U) =>
  !!u && (isSuper(u) || BRANCH_COMPARE_IDS.includes(u.employee_id || '') || BRANCH_COMPARE_ROLES.includes((u.role || '').toLowerCase()));
