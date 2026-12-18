/** Employee categories. Keep in step with EMPLOYEE_KINDS in backend/helpers/hr_hiring.py.
 *  "employee" is the stored value of a permanent employee (kept so older records stay valid). */
export const EMPLOYEE_KINDS: { key: string; label: string; plural: string; prefix: string }[] = [
  { key: 'employee', label: 'Permanent employee', plural: 'Permanent', prefix: 'NJ-' },
  { key: 'intern', label: 'Intern', plural: 'Interns', prefix: 'NJ-I' },
  { key: 'consultant', label: 'Consultant', plural: 'Consultants', prefix: 'NJ-C' },
  { key: 'part_time', label: 'Part-time', plural: 'Part-time', prefix: 'NJ-P' },
  { key: 'daily_wage', label: 'Daily wage', plural: 'Daily wage', prefix: 'NJ-D' },
  { key: 'advisor', label: 'Advisor', plural: 'Advisors', prefix: 'NJ-A' },
];

export const isEmployeeKind = (k?: string | null) => !!k && EMPLOYEE_KINDS.some(x => x.key === k);

export const kindLabel = (k?: string | null) => EMPLOYEE_KINDS.find(x => x.key === (k || 'employee'))?.label || String(k);
