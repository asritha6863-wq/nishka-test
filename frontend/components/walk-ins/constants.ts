export const WColors = {
  primary: '#1B2B5A', accent: '#C5A572', bg: '#F5F5F7', white: '#FFFFFF',
  text: '#1A1A2E', textLight: '#6B7280', success: '#10B981', danger: '#EF4444',
  warning: '#F59E0B', info: '#3B82F6',
};

export type ViewMode = 'entry' | 'daily' | 'weekly' | 'monthly' | 'yearly' | 'branches' | 'insights' | 'billlink' | 'settings';

export const getRoleFlags = (role: string | undefined) => {
  const r = role || '';
  return {
    canEntry: ['manager', 'employee', 'hod', 'superadmin', 'coo', 'md', 'chairman', 'director', 'cluster_director', 'zonal_director', 'hr'].includes(r),
    isOperational: ['coo', 'md', 'chairman', 'superadmin', 'hr'].includes(r),
    isManager: ['manager', 'hod', 'superadmin', 'hr', 'coo', 'md', 'chairman', 'director', 'cluster_director', 'zonal_director'].includes(r),
    isBranchMgmt: ['manager', 'hod', 'director', 'cluster_director', 'zonal_director'].includes(r),
    isDirector: ['director', 'cluster_director', 'zonal_director'].includes(r),
    isManagerLevel: ['manager', 'hod'].includes(r),
  };
};

export const formatHour = (h: number) => {
  const suffix = h >= 12 ? 'PM' : 'AM';
  const hour12 = h > 12 ? h - 12 : h === 0 ? 12 : h;
  return `${hour12}:00 ${suffix}`;
};

export const formatTimestamp = (ts: string) => {
  try {
    const d = new Date(ts);
    return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Dubai' });
  } catch { return ts; }
};
