import axios from 'axios';
import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { getToken, getTokenSync, setToken, clearToken } from './authToken';
import { emitUnauthorized } from './authEvents';
import { APP_BUILD, APP_VERSION } from '../constants/appBuild';

// Get backend URL from multiple sources for compatibility
const getBackendUrl = () => {
  // Production detection: if running on nishka-frontend.onrender.com, use production backend
  if (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com') {
    return 'https://nishka-backend.onrender.com';
  }
  // Prioritize process.env (from .env file) — always the most current in dev/preview
  if (process.env.EXPO_PUBLIC_BACKEND_URL) {
    return process.env.EXPO_PUBLIC_BACKEND_URL;
  }
  if (process.env.REACT_APP_BACKEND_URL) {
    return process.env.REACT_APP_BACKEND_URL;
  }
  // Fallback to Expo config (app.json → extra.EXPO_PUBLIC_BACKEND_URL) for production builds
  const configUrl = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL;
  if (configUrl) return configUrl;
  // Same-domain deployment: frontend served from same server as API
  return '';
};

const BACKEND_URL = getBackendUrl();
console.log('API Backend URL:', BACKEND_URL);

export const api = axios.create({
  baseURL: `${BACKEND_URL}/api`,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
    'Cache-Control': 'no-cache, no-store, must-revalidate',
    'Pragma': 'no-cache',
    'Expires': '0',
  },
});

// Retry configuration
const MAX_RETRIES = 3;
const RETRY_DELAY = 1000; // 1 second

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

// Add retry logic for failed requests
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error.config;
    
    // Don't retry if it's a 4xx error (client error) or if we've exhausted retries
    if (!config || config.__retryCount >= MAX_RETRIES) {
      return Promise.reject(error);
    }
    
    // Only retry on network errors or 5xx server errors
    const shouldRetry = 
      !error.response || // Network error
      (error.response.status >= 500 && error.response.status < 600); // Server error
    
    if (!shouldRetry) {
      return Promise.reject(error);
    }
    
    config.__retryCount = config.__retryCount || 0;
    config.__retryCount += 1;
    
    console.log(`API Retry attempt ${config.__retryCount}/${MAX_RETRIES} for ${config.url}`);
    
    // Wait before retrying
    await sleep(RETRY_DELAY * config.__retryCount);
    
    return api(config);
  }
);

// Add cache-busting timestamp to all GET requests
api.interceptors.request.use((config) => {
  if (config.method?.toLowerCase() === 'get') {
    config.params = {
      ...config.params,
      _t: Date.now(),
    };
  }
  return config;
});

// ── Session token (JWT) ─────────────────────────────────────────────────
// Every /api call carries `Authorization: Bearer <token>`; the backend rejects
// calls without it and any request that claims a different identity.
const AUTH_ENDPOINTS = ['/login', '/auth/otp/verify', '/auth/device-login'];
const isAuthEndpoint = (url?: string) => AUTH_ENDPOINTS.some((p) => (url || '').includes(p));
const SESSION_CODES = ['auth_required', 'token_expired', 'token_invalid', 'session_revoked', 'account_inactive', 'password_change_required'];

api.interceptors.request.use(async (config) => {
  const token = viewAsToken || getTokenSync() || (await getToken());
  if (token) {
    config.headers = config.headers || {};
    (config.headers as any).Authorization = `Bearer ${token}`;
  }
  return config;
});

// ── View As Staff (pt.617) ──────────────────────────────────────────────
// Super Admin / 007 look at the app as another person, view only. The viewer keeps his own session; this 60-minute grant goes
// with every call and the server then answers as that person (reads only).
let viewAsGrant: string | null = null;
let viewAsEnded: (() => void) | null = null;
// pt.619 — a one-click view opened from the admin portal lives on its own token: it can only look as that one person, is never
// renewed, and the device's own sign-in (if any) is left untouched.
let viewAsToken: string | null = null;
export const setViewAsToken = (token: string | null) => { viewAsToken = token; clearDownloadToken(); };
export const setViewAsGrant = (grant: string | null) => {
  viewAsGrant = grant;
  if (grant) api.defaults.headers.common['X-View-As'] = grant;
  else delete api.defaults.headers.common['X-View-As'];
  clearDownloadToken();
};
export const onViewAsEnded = (fn: (() => void) | null) => { viewAsEnded = fn; };

// Sliding refresh (server sends a renewed token after 30 min of use) + auto
// sign-out when the server says the session is gone.
api.interceptors.response.use(
  (response) => {
    const fresh = response.headers?.['x-refreshed-token'];
    if (fresh && !viewAsToken) setToken(fresh);
    return response;
  },
  (error) => {
    const status = error?.response?.status;
    const code = error?.response?.data?.code;
    if (status === 401 && !isAuthEndpoint(error?.config?.url) && SESSION_CODES.includes(code)) {
      if (viewAsToken) { try { viewAsEnded?.(); } catch {} }   // only the one-click view ends
      else {
        clearToken();
        clearDownloadToken();
        emitUnauthorized(code);
      }
    }
    if (status === 403 && code === 'view_as_ended' && viewAsGrant) { try { viewAsEnded?.(); } catch {} }
    return Promise.reject(error);
  }
);

// Raw `fetch()` calls to our backend (blob downloads, multipart uploads) get the
// same header automatically.
const isBackendUrl = (u: string) => u.includes('/api/') && (u.startsWith('/') || !BACKEND_URL || u.startsWith(BACKEND_URL) || u.startsWith('https://nishka-backend.onrender.com'));
if (typeof globalThis.fetch === 'function' && !(globalThis as any).__nishkaFetchPatched) {
  const rawFetch = globalThis.fetch.bind(globalThis);
  (globalThis as any).__nishkaFetchPatched = true;
  globalThis.fetch = (async (input: any, init?: any) => {
    try {
      const url = typeof input === 'string' ? input : (input?.url || '');
      if (isBackendUrl(String(url))) {
        const token = viewAsToken || getTokenSync() || (await getToken());
        if (token) {
          init = { ...(init || {}) };
          const headers = new Headers(init.headers || (typeof input !== 'string' ? input?.headers : undefined) || undefined);
          if (!headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);
          if (viewAsGrant && !headers.has('X-View-As')) headers.set('X-View-As', viewAsGrant);
          init.headers = headers;
        }
      }
    } catch {}
    const res = await rawFetch(input, init);
    try {
      const fresh = res.headers.get('X-Refreshed-Token');
      if (fresh && !viewAsToken) setToken(fresh);
    } catch {}
    return res;
  }) as any;
}

// Device label for the Active Sessions screen (sent with every request; the
// server only records it at sign-in).
const deviceLabel = (() => {
  try {
    if (Platform.OS === 'web') {
      const ua = typeof navigator !== 'undefined' ? navigator.userAgent : '';
      const browser = /Edg\//.test(ua) ? 'Edge' : /Chrome/.test(ua) ? 'Chrome' : /Firefox/.test(ua) ? 'Firefox' : /Safari/.test(ua) ? 'Safari' : 'Browser';
      const os = /Windows/.test(ua) ? 'Windows' : /Mac OS/.test(ua) ? 'macOS' : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : /Linux/.test(ua) ? 'Linux' : '';
      return `Nishka One web · ${browser}${os ? ' on ' + os : ''}`;
    }
    const name = (Constants as any)?.deviceName || '';
    return `Nishka One app · ${name || (Platform.OS === 'ios' ? 'iPhone' : 'Android phone')}`;
  } catch { return 'Nishka One app'; }
})();
api.defaults.headers.common['X-Device-Label'] = deviceLabel;
// Stable per-install device id → lets the server spot sign-ins from a device
// this account has never used (New Device Alert). Set by setDeviceIdHeader().
export const setDeviceIdHeader = (id: string) => { if (id) api.defaults.headers.common['X-Device-Id'] = id; };
api.defaults.headers.common['X-Device-Platform'] = Platform.OS;
// pt.401 — tell the server which client build this is (App Update Nudge + fleet view)
api.defaults.headers.common['X-App-Build'] = APP_BUILD;
api.defaults.headers.common['X-App-Version'] = APP_VERSION;

// ── Short-lived download links ──────────────────────────────────────────
// Browser/OS-opened downloads (window.open / Linking.openURL) can't carry a
// header, so they use a 5-minute, GET-only download token (`?_tk=`) that is
// refreshed in the background while the app is open. The real session token
// never appears in a URL.
let dlToken: string | null = null;
let dlTokenAt = 0;
let dlRefreshing: Promise<void> | null = null;
const DL_REFRESH_MS = 4 * 60 * 1000;

export const refreshDownloadToken = async (force = false): Promise<void> => {
  if (!force && dlToken && Date.now() - dlTokenAt < DL_REFRESH_MS) return;
  if (dlRefreshing) return dlRefreshing;
  dlRefreshing = (async () => {
    try {
      if (!(getTokenSync() || (await getToken()))) return;
      const r = await api.post('/auth/download-token', { path_prefix: '/api/' }, { timeout: 10000 });
      if (r.data?.download_token) { dlToken = r.data.download_token; dlTokenAt = Date.now(); }
    } catch {} finally { dlRefreshing = null; }
  })();
  return dlRefreshing;
};
export const clearDownloadToken = () => { dlToken = null; dlTokenAt = 0; };

export const authedUrl = (url: string): string => {
  if (!dlToken || Date.now() - dlTokenAt > 5 * 60 * 1000) { refreshDownloadToken(true); }
  if (!dlToken) return url;
  return url + (url.includes('?') ? '&' : '?') + '_tk=' + encodeURIComponent(dlToken);
};

// pt.349 — open a download with a token that is guaranteed fresh (a 4-min-old token may be dead by the time the
// server sees it: background tabs pause the refresh timer). Web opens a blank tab synchronously (popup blockers)
// and navigates it once the token is refreshed; native awaits the refresh then hands the URL to the OS.
export const openAuthedUrl = async (url: string, inAppBrowser = false): Promise<void> => {
  const stale = !dlToken || Date.now() - dlTokenAt > DL_REFRESH_MS;
  if (Platform.OS === 'web' && typeof window !== 'undefined') {
    const win = stale ? window.open('about:blank', '_blank') : null;
    if (stale) await refreshDownloadToken(true);
    const target = authedUrl(url);
    if (win && !win.closed) { try { win.location.replace(target); } catch { win.location.href = target; } }
    else if (!win) window.open(target, '_blank');
    return;
  }
  if (stale) await refreshDownloadToken(true);
  if (inAppBrowser) { // pt.506 — files open in a viewer over the app, never as an app link
    const WB = await import('expo-web-browser');
    await WB.openBrowserAsync(authedUrl(url));
    return;
  }
  const L = await import('expo-linking');
  await L.openURL(authedUrl(url));
};

export const sessionAPI = {
  list: () => api.get('/auth/sessions'),
  revoke: (sid: string) => api.post(`/auth/sessions/${sid}/revoke`),
  revokeOthers: () => api.post('/auth/sessions/revoke-others'),
  listOf: (employee_id: string) => api.get(`/auth/sessions/of/${employee_id}`),
  revokeAllOf: (employee_id: string) => api.post(`/auth/sessions/of/${employee_id}/revoke-all`),
};

// Health check function
export const checkServerHealth = async (): Promise<boolean> => {
  try {
    // Use a longer timeout for health checks
    const response = await api.get('/health', { 
      timeout: 10000,
      headers: {
        'Cache-Control': 'no-cache',
      }
    });
    return response.data?.status === 'healthy';
  } catch (error: any) {
    console.log('Health check failed:', error?.message || error);
    // Try one more time with a direct fetch as fallback
    try {
      const baseUrl = Constants.expoConfig?.extra?.EXPO_PUBLIC_BACKEND_URL || process.env.EXPO_PUBLIC_BACKEND_URL;
      const res = await fetch(`${baseUrl}/api/health`, { 
        method: 'GET',
        cache: 'no-store',
      });
      const data = await res.json();
      return data?.status === 'healthy';
    } catch (e) {
      console.log('Fallback health check also failed:', e);
      return false;
    }
  }
};

// Auth API
export const authAPI = {
  login: async (employee_id: string, password: string) => {
    // Try health check first if login fails
    try {
      let trust = {};   // pt.636 — a device ticked 'No code on this device' skips the code step for a day
      try { const dev = require('./device'); trust = { device_id: await dev.getDeviceId(), trust_secret: await dev.loadCodeTrust(employee_id) }; } catch {}
      return await api.post('/login', { employee_id, password, supports_code: true, ...trust });
    } catch (error: any) {
      // If it's a network error, check if server is healthy
      if (!error.response) {
        const isHealthy = await checkServerHealth();
        if (!isHealthy) {
          throw new Error('Server is not responding. Please try again in a moment.');
        }
      }
      throw error;
    }
  },
  requestOtp: (employee_id: string) =>
    api.post('/auth/otp/request', { employee_id }),
  verifyOtp: (employee_id: string, code: string) =>
    api.post('/auth/otp/verify', { employee_id, code }),
  passwordResetRequest: (employee_id: string) =>
    api.post('/auth/password-reset/request', { employee_id }),
  passwordResetVerify: (employee_id: string, code: string) =>
    api.post('/auth/password-reset/verify', { employee_id, code }),
  passwordResetComplete: (employee_id: string, reset_ticket: string, new_password: string, confirm_password: string) =>
    api.post('/auth/password-reset/complete', { employee_id, reset_ticket, new_password, confirm_password }),
};

// User API
export const userAPI = {
  createUser: (userData: any) => api.post('/users', userData),
  createEmployeeFull: (data: any) => api.post('/employees/full', data),
  getNextEmployeeId: () => api.get('/employees/next-id'),
  getAllUsers: (role?: string, branch_id?: string, department?: string) => {
    let url = '/users';
    const params = new URLSearchParams();
    if (role) params.append('role', role);
    if (branch_id) params.append('branch_id', branch_id);
    if (department) params.append('department', department);
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
  getUser: (employee_id: string) => api.get(`/users/${employee_id}`),
  updateUser: (employee_id: string, data: any) => api.put(`/users/${employee_id}`, data),
  deleteUser: (employee_id: string) => api.delete(`/users/${employee_id}`),
  getTeamMembers: (manager_id: string) => api.get(`/users/manager/${manager_id}`),
  getBranchUsers: (branch_id: string) => api.get(`/users/branch/${branch_id}`),
};

// Branch API
export const branchAPI = {
  createBranch: (data: any) => api.post('/branches', data),
  getAllBranches: () => api.get('/branches'),
  updateBranch: (branch_id: string, data: any) => api.put(`/branches/${branch_id}`, data),
  deleteBranch: (branch_id: string) => api.delete(`/branches/${branch_id}`),
};

// Form API
export const formAPI = {
  createForm: (data: any, created_by: string) => 
    api.post(`/forms?created_by=${created_by}`, data),
  getAllForms: (status?: string, viewer_id?: string) => {
    let url = '/forms';
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (viewer_id) params.append('viewer_id', viewer_id);
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
  getForm: (form_id: string) => api.get(`/forms/${form_id}`),
  updateForm: (form_id: string, data: any) => api.put(`/forms/${form_id}`, data),
  deleteForm: (form_id: string) => api.delete(`/forms/${form_id}`),
  publishForm: (form_id: string, data: any, assigned_by: string) => 
    api.post(`/forms/${form_id}/publish?assigned_by=${assigned_by}`, data),
  getAssignments: (form_id: string) => api.get(`/forms/${form_id}/assignments`),
  
  // Approval workflow APIs
  submitForApproval: (form_id: string, submitted_by: string) =>
    api.post(`/forms/${form_id}/submit-for-approval?submitted_by=${submitted_by}`),
  getPendingApprovals: (coo_id: string) =>
    api.get(`/forms/pending-approval?coo_id=${coo_id}`),
  approveForm: (form_id: string, coo_id: string, action: 'approve' | 'reject', reason?: string) =>
    api.post(`/forms/${form_id}/approval?coo_id=${coo_id}`, { action, reason }),
  recallForm: (form_id: string, actor_id: string, reason?: string, mode: 'keep' | 'reopen' | 'reset' = 'reset') =>
    api.post(`/forms/${form_id}/recall?coo_id=${actor_id}`, { reason, mode }),
  // pt.482 — HR / holding approver sends one submission back to the employee
  sendBackResponse: (response_id: string, comment: string, actor_id?: string) =>
    api.post(`/responses/${response_id}/send-back`, { comment, actor_id }),
  sendBackBulk: (response_ids: string[], comment: string, actor_id?: string) =>
    api.post(`/responses/send-back-bulk`, { response_ids, comment, actor_id }),
  resubmitForm: (form_id: string, submitted_by: string) =>
    api.post(`/forms/${form_id}/resubmit?submitted_by=${submitted_by}`),

  // Publishing templates
  getPublishingTemplates: () => api.get('/publishing-templates'),
  createPublishingTemplate: (data: any, created_by: string) =>
    api.post(`/publishing-templates?created_by=${created_by}`, data),
  deletePublishingTemplate: (template_id: string) =>
    api.delete(`/publishing-templates/${template_id}`),
};

// Response API
export const responseAPI = {
  getMyForms: (employee_id: string, role: string) => 
    api.get(`/responses/my-forms?employee_id=${employee_id}&role=${role}`),
  submitResponse: (data: any, responder_id: string, responder_role: string) => 
    api.post(`/responses/submit?responder_id=${responder_id}&responder_role=${responder_role}`, data),
  getEmployeeResponses: (form_id: string, employee_id: string) => 
    api.get(`/responses/form/${form_id}/employee/${employee_id}`),
  getPendingResponses: (employee_id: string) => 
    api.get(`/responses/pending/${employee_id}`),
};

// Target API
export const targetAPI = {
  createTarget: (data: any, created_by: string) => 
    api.post(`/targets?created_by=${created_by}`, data),
  getEmployeeTargets: (employee_id: string, form_id?: string) => {
    let url = `/targets/employee/${employee_id}`;
    if (form_id) url += `?form_id=${form_id}`;
    return api.get(url);
  },
  updateTarget: (target_id: string, target_value: number) => 
    api.put(`/targets/${target_id}?target_value=${target_value}`),
  deleteTarget: (target_id: string) => api.delete(`/targets/${target_id}`),
  createBulkTargets: (targets: any[], created_by: string) => 
    api.post(`/targets/bulk?created_by=${created_by}`, targets),
};

// Dashboard API
export const dashboardAPI = {
  getEmployeeDashboard: (employee_id: string) => 
    api.get(`/dashboard/employee/${employee_id}`),
  getHRDashboard: () => api.get('/dashboard/hr'),
};

// Assessment API
export const assessmentAPI = {
  getEmployeeAssessments: (employee_id: string) =>
    api.get(`/responses/employee/${employee_id}`),
};

// Departments API
export const departmentsAPI = {
  list: (include_inactive: boolean = false) =>
    api.get(`/departments?include_inactive=${include_inactive}`),
  create: (name: string, created_by: string) =>
    api.post(`/departments?created_by=${created_by}`, { name }),
  update: (department_id: string, data: { name?: string; is_active?: boolean; hod_id?: string }, updated_by: string) =>
    api.put(`/departments/${department_id}?updated_by=${updated_by}`, data),
  deactivate: (department_id: string, updated_by: string) =>
    api.post(`/departments/${department_id}/deactivate?updated_by=${updated_by}`),
};

// Audit Logs API
export const auditLogsAPI = {
  list: (entity_type?: string, limit: number = 50) => {
    let url = `/audit-logs?limit=${limit}`;
    if (entity_type) url += `&entity_type=${encodeURIComponent(entity_type)}`;
    return api.get(url);
  },
};

// Metrics API
export const metricsAPI = {
  getMetrics: (params?: { employee_id?: string; branch_id?: string; metric_type?: string }) => {
    let url = '/metrics';
    const searchParams = new URLSearchParams();
    if (params?.employee_id) searchParams.append('employee_id', params.employee_id);
    if (params?.branch_id) searchParams.append('branch_id', params.branch_id);
    if (params?.metric_type) searchParams.append('metric_type', params.metric_type);
    if (searchParams.toString()) url += `?${searchParams.toString()}`;
    return api.get(url);
  },
  addMetric: (data: any, entered_by: string) =>
    api.post(`/metrics?entered_by=${entered_by}`, data),
  getEmployeeSummary: (employee_id: string) =>
    api.get(`/metrics/summary/${employee_id}`),
};

// Store Targets API (HR sets store-level targets)
export const storeTargetAPI = {
  create: (data: any, created_by: string) =>
    api.post(`/store-targets?created_by=${created_by}`, data),
  createBulk: (data: any, created_by: string) =>
    api.post(`/store-targets/bulk?created_by=${created_by}`, data),
  getByForm: (form_id: string, month?: number, year?: number) => {
    let url = `/store-targets/form/${form_id}`;
    const params = new URLSearchParams();
    if (month !== undefined) params.append('month', String(month));
    if (year !== undefined) params.append('year', String(year));
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
  getByBranch: (branch_id: string, form_id?: string, month?: number, year?: number) => {
    let url = `/store-targets/branch/${branch_id}`;
    const params = new URLSearchParams();
    if (form_id) params.append('form_id', form_id);
    if (month !== undefined) params.append('month', String(month));
    if (year !== undefined) params.append('year', String(year));
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
  delete: (store_target_id: string, deleted_by: string) =>
    api.delete(`/store-targets/${store_target_id}?deleted_by=${deleted_by}`),
  getDistributionSummary: (store_target_id: string) =>
    api.get(`/store-targets/${store_target_id}/distribution-summary`),
};

// Employee Targets API (Director distributes)
export const employeeTargetAPI = {
  distribute: (data: any, assigned_by: string) =>
    api.post(`/employee-targets/distribute?assigned_by=${assigned_by}`, data),
  getByBranch: (branch_id: string, form_id?: string, month?: number, year?: number) => {
    let url = `/employee-targets/branch/${branch_id}`;
    const params = new URLSearchParams();
    if (form_id) params.append('form_id', form_id);
    if (month !== undefined) params.append('month', String(month));
    if (year !== undefined) params.append('year', String(year));
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
  getByEmployee: (employee_id: string, form_id?: string, month?: number, year?: number) => {
    let url = `/employee-targets/employee/${employee_id}`;
    const params = new URLSearchParams();
    if (form_id) params.append('form_id', form_id);
    if (month !== undefined) params.append('month', String(month));
    if (year !== undefined) params.append('year', String(year));
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
};

// Scores API
export const scoresAPI = {
  calculate: (form_id: string, employee_id: string, month: number, year: number) =>
    api.post(`/scores/calculate?form_id=${form_id}&employee_id=${employee_id}&month=${month}&year=${year}`),
  getStoreSummary: (branch_id: string, form_id: string, month: number, year: number) =>
    api.get(`/scores/store-summary/${branch_id}?form_id=${form_id}&month=${month}&year=${year}`),
  getFormSubmissions: (branch_id: string, form_id?: string, month?: number, year?: number) => {
    let url = `/scores/form-submissions/${branch_id}`;
    const params = new URLSearchParams();
    if (form_id) params.append('form_id', form_id);
    if (month) params.append('month', String(month));
    if (year) params.append('year', String(year));
    if (params.toString()) url += `?${params.toString()}`;
    return api.get(url);
  },
};

// Notifications API
export const notificationsAPI = {
  getNotifications: (employee_id: string, unread_only: boolean = false) =>
    api.get(`/notifications/${employee_id}?unread_only=${unread_only}`),
  markAsRead: (notification_id: string) =>
    api.post(`/notifications/${notification_id}/read`),
  markAllAsRead: (employee_id: string) =>
    api.post(`/notifications/${employee_id}/read-all`),
  deleteNotification: (notification_id: string) =>
    api.delete(`/notifications/${notification_id}`),
};

// SOP API
export const sopAPI = {
  generateFromPDF: async (file: any, category: string, department: string, created_by: string) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('category', category);
    formData.append('department', department);
    formData.append('created_by', created_by);
    
    return api.post('/sops/generate-from-pdf', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 120000, // 2 minutes for AI processing
    });
  },
  saveGeneratedSOP: (sopData: any) =>
    api.post('/sops/save-generated', sopData),
  getAll: () => api.get('/sops'),
  getByCode: (sopCode: string) => api.get(`/sops/${sopCode}`),
  create: (sopData: any) => api.post('/sops', sopData),
  update: (sopCode: string, sopData: any) => api.put(`/sops/${sopCode}`, sopData),
  delete: (sopCode: string) => api.delete(`/sops/${sopCode}`),
  // Assignment APIs
  getAssignmentMatrix: () => api.get('/sops/assignment-matrix'),
  updateAssignments: (sopCode: string, assignments: any) => 
    api.put(`/sops/${sopCode}/assignments`, assignments),
  getForEmployee: (employeeId: string) => api.get(`/sops/for-employee/${employeeId}`),
};

// Designation API
export const designationAPI = {
  getAll: () => api.get('/designations'),
  create: (name: string, created_by: string) => 
    api.post(`/designations?created_by=${created_by}`, { name }),
  delete: (name: string, deleted_by: string) => 
    api.delete(`/designations/${encodeURIComponent(name)}?deleted_by=${deleted_by}`),
};

// Ticket API
export const ticketAPI = {
  // Categories and types
  getCategories: () => api.get('/ticket-categories'),
  getTypes: (category?: string) => {
    const url = category ? `/ticket-types?category=${category}` : '/ticket-types';
    return api.get(url);
  },
  getPriorities: () => api.get('/ticket-priorities'),
  
  // Ticket CRUD
  create: (data: any, created_by: string) => 
    api.post(`/tickets?created_by=${created_by}`, data),
  getAll: (params?: { status?: string; priority?: string; category?: string; assigned_to?: string }) => {
    const searchParams = new URLSearchParams();
    if (params?.status) searchParams.append('status', params.status);
    if (params?.priority) searchParams.append('priority', params.priority);
    if (params?.category) searchParams.append('category', params.category);
    if (params?.assigned_to) searchParams.append('assigned_to', params.assigned_to);
    const query = searchParams.toString();
    return api.get(`/tickets${query ? `?${query}` : ''}`);
  },
  getById: (ticketId: string) => api.get(`/tickets/${ticketId}`),
  getMyTickets: (employeeId: string, role: string) => 
    api.get(`/tickets/my-tickets/${employeeId}?role=${role}`),
  
  // Workflow actions
  approve: (ticketId: string, approvedBy: string, notes?: string) =>
    api.post(`/tickets/${ticketId}/approve?approved_by=${approvedBy}`, { notes }),
  reject: (ticketId: string, rejectedBy: string, reason: string) =>
    api.post(`/tickets/${ticketId}/reject?rejected_by=${rejectedBy}&reason=${encodeURIComponent(reason || '')}`, { reason }),   // pt.626 — the server reads the reason from the address
  assign: (ticketId: string, assignedTo: string, assignedBy: string) =>
    api.post(`/tickets/${ticketId}/assign?assigned_by=${assignedBy}`, { assigned_to: assignedTo }),
  start: (ticketId: string, engineerId: string) =>
    api.post(`/tickets/${ticketId}/start?started_by=${engineerId}`),
  resolve: (ticketId: string, engineerId: string, resolution: string, rootCause?: string, photos?: { before_photo: string; after_photo: string }) =>
    api.post(`/tickets/${ticketId}/resolve?resolved_by=${engineerId}&resolution_notes=${encodeURIComponent(resolution)}&root_cause=${encodeURIComponent(rootCause || '')}&before_photo=${encodeURIComponent(photos?.before_photo || '')}&after_photo=${encodeURIComponent(photos?.after_photo || '')}`),
  reopen: (ticketId: string, reopenedBy: string, reason: string) =>
    api.post(`/tickets/${ticketId}/reopen?reopened_by=${reopenedBy}`, { reason }),
  
  // Comments
  getComments: (ticketId: string) => api.get(`/tickets/${ticketId}/comments`),
  addComment: (ticketId: string, comment: string, createdBy: string, isInternal?: boolean, attachments?: any[]) =>
    api.post(`/tickets/${ticketId}/comments?created_by=${createdBy}`, { comment, is_internal: isInternal || false, attachments: attachments || [] }),
  
  // Activity log
  getActivity: (ticketId: string) => api.get(`/tickets/${ticketId}/activity`),
  
  // Dashboards
  getITDashboard: () => api.get('/tickets/dashboard/it'),
  getStoreDashboard: (storeId: string) => api.get(`/tickets/dashboard/store/${storeId}`),
  
  // IT Engineers
  getITEngineers: () => api.get('/it-engineers'),
  getAvailableEngineers: () => api.get('/it-engineers/available'),
};


// Attendance API
export const attendanceAPI = {
  // Check-in/out (now with GPS + face)
  checkIn: (data: {
    employee_id: string; location?: string; notes?: string;
    latitude?: number; longitude?: number;
    face_descriptor?: number[]; selfie_image?: string;
  }) => api.post('/attendance/check-in', data),
  checkOut: (data: {
    employee_id: string; notes?: string;
    latitude?: number; longitude?: number;
  }) => api.post('/attendance/check-out', data),
  getTodayStatus: (employee_id: string) =>
    api.get(`/attendance/today/${employee_id}`),
  getHistory: (employee_id: string, month?: number, year?: number) => {
    const params = new URLSearchParams();
    if (month) params.append('month', String(month));
    if (year) params.append('year', String(year));
    const query = params.toString();
    return api.get(`/attendance/history/${employee_id}${query ? `?${query}` : ''}`);
  },
  getTeamAttendance: (manager_id: string) =>
    api.get(`/attendance/team/${manager_id}`),
  // pt.505 — Staff attendance board (owner / HR / Bushra: all stores; managers: own stores)
  getBoardAccess: (employee_id: string) => api.get('/attendance/board/access', { params: { employee_id } }),
  getBoard: (employee_id: string, date?: string, branch?: string) =>
    api.get('/attendance/board', { params: { employee_id, date, branch: branch || undefined } }),
  getSummary: (employee_id: string, month?: number, year?: number) => {
    const params = new URLSearchParams();
    if (month) params.append('month', String(month));
    if (year) params.append('year', String(year));
    const query = params.toString();
    return api.get(`/attendance/summary/${employee_id}${query ? `?${query}` : ''}`);
  },
  getGeoSettings: () => api.get('/attendance/geo-settings'),
  // pt.432 — may this person punch from the phone, where, selfie or not (hint shown above Check In)
  getMobileRules: (employee_id: string) => api.get(`/attendance/mobile-rules/${employee_id}`),
  getFaceStatus: (employee_id: string) => api.get(`/attendance/face-status/${employee_id}`),
  createOutPass: (employee_id: string, reason?: string) =>
    api.post('/attendance/out-pass', { employee_id, reason }),
  returnFromOutPass: (data: { employee_id: string; latitude?: number; longitude?: number }) =>
    api.post('/attendance/out-pass/return', data),
  getOutPasses: (employee_id: string) =>
    api.get(`/attendance/out-passes/${employee_id}`),
  sendHeartbeat: (data: { employee_id: string; latitude: number; longitude: number }) =>
    api.post('/attendance/heartbeat', data),
};

// Leave Management API
export const leaveAPI = {
  createRequest: (data: {
    employee_id: string;
    leave_type: 'annual' | 'sick' | 'emergency' | 'unpaid';
    start_date: string;
    end_date: string;
    reason: string;
    contact_number?: string;
    attachment_ids?: string[];
  }) => api.post('/leave/request', data),
  getMyRequests: (employee_id: string, status?: string, year?: number) => {
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (year) params.append('year', String(year));
    const query = params.toString();
    return api.get(`/leave/my-requests/${employee_id}${query ? `?${query}` : ''}`);
  },
  getPendingApprovals: (approver_id: string) =>
    api.get(`/leave/pending-approvals/${approver_id}`),
  processLeave: (leave_id: string, action_by: string, action: 'approve' | 'reject', reason?: string, ticket_ack?: boolean) =>
    api.post(`/leave/${leave_id}/action?action_by=${action_by}`, { action, reason, ...(ticket_ack ? { ticket_ack: true } : {}) }),
  cancelRequest: (leave_id: string, cancelled_by: string) =>
    api.delete(`/leave/${leave_id}/cancel?cancelled_by=${cancelled_by}`),
  getTeamCalendar: (manager_id: string, month?: number, year?: number) => {
    const params = new URLSearchParams();
    if (month) params.append('month', String(month));
    if (year) params.append('year', String(year));
    const query = params.toString();
    return api.get(`/leave/team-calendar/${manager_id}${query ? `?${query}` : ''}`);
  },
};



// Shift & Roster API
export const shiftAPI = {
  listShifts: () => api.get('/shifts?is_active=true'),
  getShift: (shift_id: string) => api.get(`/shifts/${shift_id}`),
};

export const rosterAPI = {
  getRoster: (year: number, month: number, employee_id?: string) => {
    const params = new URLSearchParams({ year: String(year), month: String(month) });
    if (employee_id) params.append('employee_id', employee_id);
    return api.get(`/roster?${params.toString()}`);
  },
  getMyRoster: (employee_id: string, year: number, month: number) =>
    api.get(`/roster?year=${year}&month=${month}&employee_id=${employee_id}`),
};

export const holidayAPI = {
  listHolidays: (year?: number) => {
    const params = year ? `?year=${year}` : '';
    return api.get(`/holidays${params}`);
  },
};

export const accrualAPI = {
  getLeaveAccrual: (employee_id: string, month: number, year: number) =>
    api.get(`/leave-accrual/calculate/${employee_id}?month=${month}&year=${year}`),
  getDirectShiftBonus: (employee_id: string, month: number, year: number) =>
    api.get(`/direct-shift-bonus/${employee_id}?month=${month}&year=${year}`),
};


// Payroll API
export const payrollAPI = {
  getMyPayslips: (employee_id: string, year?: number) => {
    const params = year ? `?year=${year}` : '';
    return api.get(`/payroll/my-payslips/${employee_id}${params}`);
  },
  getPayslip: (payslip_id: string) => api.get(`/payroll/payslips/${payslip_id}`),
  getPayslipPdfUrl: (payslip_id: string) => {
    const baseUrl = api.defaults.baseURL || '';
    return `${baseUrl}/payroll/payslips/${payslip_id}/pdf`;
  },
};


// Analytics Dashboard API
export const analyticsAPI = {
  getDashboard: (branch_id?: string) => {
    const params = branch_id ? `?branch_id=${branch_id}` : '';
    return api.get(`/analytics/dashboard${params}`);
  },
  getBranchDrilldown: (branch_id: string) =>
    api.get(`/analytics/branch/${branch_id}`),
  getEmployeeDrilldown: (employee_id: string) =>
    api.get(`/analytics/employee/${employee_id}`),
};

// Workflow Builder API (v213.178)
export const workflowAPI = {
  getMeta: () => api.get('/workflows/meta'),
  // definitions (builder)
  listDefinitions: (employee_id: string, include_archived = false) =>
    api.get(`/workflows/definitions?employee_id=${employee_id}&include_archived=${include_archived}`),
  getDefinition: (id: string, employee_id: string) =>
    api.get(`/workflows/definitions/${id}?employee_id=${employee_id}`),
  createDefinition: (body: any) => api.post('/workflows/definitions', body),
  updateDefinition: (id: string, body: any) => api.put(`/workflows/definitions/${id}`, body),
  setStatus: (id: string, employee_id: string, status: string) =>
    api.post(`/workflows/definitions/${id}/status`, { employee_id, status }),
  // requests (employees / approvers)
  catalog: (employee_id: string) => api.get(`/workflows/catalog?employee_id=${employee_id}`),
  submitRequest: (body: any) => api.post('/workflows/requests', body),
  listRequests: (employee_id: string, scope: 'mine' | 'approvals' | 'all', status?: string) => {
    const params = new URLSearchParams({ employee_id, scope });
    if (status) params.append('status', status);
    return api.get(`/workflows/requests?${params.toString()}`);
  },
  getRequest: (id: string, employee_id: string) =>
    api.get(`/workflows/requests/${id}?employee_id=${employee_id}`),
  actOnRequest: (id: string, employee_id: string, action: 'approve' | 'reject', comment?: string) =>
    api.post(`/workflows/requests/${id}/action`, { employee_id, action, comment: comment || '' }),
  cancelRequest: (id: string, employee_id: string) =>
    api.post(`/workflows/requests/${id}/cancel`, { employee_id, action: 'cancel' }),
  pendingCount: (employee_id: string) =>
    api.get(`/workflows/requests/pending-count?employee_id=${employee_id}`),
};

// Alert Scheduler API
export const alertsAPI = {
  getSummary: () => api.get('/alerts/summary'),
  getStatus: () => api.get('/alerts/status'),
  runNow: () => api.post('/alerts/run-now'),
  toggle: () => api.post('/alerts/toggle'),
};
