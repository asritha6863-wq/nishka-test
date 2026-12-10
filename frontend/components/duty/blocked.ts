/** pt.634 — the weekly-off lock days come from Duty Roster → Settings (Saturday + Sunday unless HR changed it). */
const NAME: Record<string, string> = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday', sat: 'Saturday', sun: 'Sunday' };
const ORDER = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
export const DEFAULT_BLOCKED = ['sat', 'sun'];

export const dayName = (key: string) => NAME[key] || key;

/** "Saturday or Sunday" · "Friday, Saturday or Sunday" · "" when no day is locked */
export const blockedNames = (days?: string[] | null, joiner = 'or') => {
  const list = ORDER.filter((d) => (days ?? DEFAULT_BLOCKED).includes(d)).map(dayName);
  return list.length > 1 ? `${list.slice(0, -1).join(', ')} ${joiner} ${list[list.length - 1]}` : list[0] || '';
};
