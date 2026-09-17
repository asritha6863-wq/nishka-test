// Canonical role list — mirrors the backend SYSTEM_ROLES
// (see backend/helpers/permissions.py). This is the single front-end source of
// truth for role pickers / filters / labels so the app never drifts from the
// backend role set (which previously caused different role lists on different
// screens, e.g. the HR filter missing HOD / Cluster Director / Zonal Director).

export interface RoleOption {
  id: string;   // stored value, lowercase (matches users.role)
  label: string;
}

// Full set (display order = seniority, high → low). superadmin is a system
// account and is normally excluded from staff filters.
export const SYSTEM_ROLES: RoleOption[] = [
  { id: 'superadmin', label: 'Super Admin' },
  { id: 'chairman', label: 'Chairman' },
  { id: 'md', label: 'MD' },
  { id: 'coo', label: 'COO' },
  { id: 'director', label: 'Director' },
  { id: 'cluster_director', label: 'Cluster Director' },
  { id: 'zonal_director', label: 'Zonal Director' },
  { id: 'hod', label: 'HOD' },
  { id: 'manager', label: 'Manager' },
  { id: 'hr', label: 'HR' },
  { id: 'employee', label: 'Employee' },
];

const LABELS: Record<string, string> = Object.fromEntries(
  SYSTEM_ROLES.map((r) => [r.id, r.label]),
);

// Roles offered as filter chips on staff lists (low → high seniority,
// excludes the superadmin system account).
export const ROLE_FILTERS: RoleOption[] = [
  { id: 'employee', label: 'Employee' },
  { id: 'manager', label: 'Manager' },
  { id: 'hod', label: 'HOD' },
  { id: 'director', label: 'Director' },
  { id: 'cluster_director', label: 'Cluster Director' },
  { id: 'zonal_director', label: 'Zonal Director' },
  { id: 'hr', label: 'HR' },
  { id: 'coo', label: 'COO' },
  { id: 'md', label: 'MD' },
  { id: 'chairman', label: 'Chairman' },
];

// Display any stored role value nicely: 'cluster_director' -> 'Cluster Director'.
export function formatRole(role?: string | null): string {
  if (!role) return '';
  const key = String(role).toLowerCase().trim();
  return (
    LABELS[key] ||
    key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
  );
}

/** pt.277 — HR picker label "NAME (ID) · ROLE · BRANCH" so same-named people are easy to tell apart */
export function personTag(u: any): string {
  if (!u) return '';
  const role = formatRole(u.role || 'employee').toUpperCase();
  const branch = u.branch_id ? ` · ${String(u.branch_id).toUpperCase()}` : '';
  return `${u.name || ''} (${u.employee_id || ''}) · ${role}${branch}`;
}
