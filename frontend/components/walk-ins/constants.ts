export const WColors = {
  primary: '#1B2B5A', accent: '#C5A572', bg: '#F5F5F7', white: '#FFFFFF',
  text: '#1A1A2E', textLight: '#6B7280', success: '#10B981', danger: '#EF4444',
  warning: '#F59E0B', info: '#3B82F6',
};

export type ViewMode = 'entry' | 'walkouts' | 'daily' | 'weekly' | 'monthly' | 'yearly' | 'branches' | 'insights' | 'billlink' | 'staffconv' | 'settings';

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

/** Returns current date string (YYYY-MM-DD) in UAE timezone (UTC+4) */
export const getUAEDate = (): string => {
  const now = new Date();
  const uaeMs = now.getTime() + (4 * 60 * 60 * 1000);
  const uae = new Date(uaeMs);
  return `${uae.getUTCFullYear()}-${String(uae.getUTCMonth() + 1).padStart(2, '0')}-${String(uae.getUTCDate()).padStart(2, '0')}`;
};

/** Returns current year in UAE timezone */
export const getUAEYear = (): number => {
  const now = new Date();
  const uae = new Date(now.getTime() + (4 * 60 * 60 * 1000));
  return uae.getUTCFullYear();
};

/** Returns current month (1-12) in UAE timezone */
export const getUAEMonth = (): number => {
  const now = new Date();
  const uae = new Date(now.getTime() + (4 * 60 * 60 * 1000));
  return uae.getUTCMonth() + 1;
};
