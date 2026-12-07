// pt.274 — EMBED mode: the app runs inside the Nishka One portal shell (iframe,
// same origin) and rides on the portal's own session (pt.609 — an HttpOnly cookie no script can read; portal_user = who is signed in).
export const EMBED = (() => {
  try {
    if (new URLSearchParams(window.location.search).get('embed') === '1') return true;
    return window.self !== window.top;
  } catch { return true; }
})();

// pt.502 — ONE Nishka One sign-in: standalone or embedded, these screens use the portal's own session (same origin).
const USER_KEY = 'portal_user';
const ME_KEY = 'proc_me_cache';
// pt.617 — View As Staff: when the portal is being looked at as somebody else, these screens carry the same view (read only)
export const VIEW_AS = (() => { try { return EMBED ? JSON.parse(sessionStorage.getItem('view_as') || 'null') : null; } catch { return null; } })();
export const SESSION_HEADERS = { 'X-Portal-Session': '1', ...(VIEW_AS ? { 'X-View-As': VIEW_AS.grant } : {}) };   // tells the server to use the portal's session cookie
try {  // sign-ins kept the old way (readable by the page) are dropped
  if (localStorage.getItem('portal_token')) localStorage.removeItem(USER_KEY);
  ['portal_token', 'nishka_proc_token', 'nishka_proc_user'].forEach((k) => localStorage.removeItem(k));
} catch { /* ignore */ }

export const API_BASE = window.location.origin;

export function postToPortal(msg) {
  if (!EMBED) return;
  try { window.parent.postMessage({ source: 'nishka-procurement', ...msg }, window.location.origin); } catch { /* ignore */ }
}

export const tokenStore = {
  clear: () => { if (VIEW_AS) return; localStorage.removeItem(USER_KEY); localStorage.removeItem(ME_KEY); },
  getUser: () => { try { return JSON.parse((VIEW_AS ? sessionStorage.getItem('view_as_user') : localStorage.getItem(USER_KEY)) || 'null'); } catch { return null; } },
  setUser: (u) => { if (!VIEW_AS) localStorage.setItem(USER_KEY, JSON.stringify(u)); },
};

// pt.502 — last /api/procurement/me per person: the screens open at once and refresh it in the background
export const meCache = {
  get: (eid) => { if (VIEW_AS) return null; try { const c = JSON.parse(localStorage.getItem(ME_KEY) || 'null'); return c && eid && String(c.eid) === String(eid) ? c.me : null; } catch { return null; } },
  set: (eid, me) => { try { if (eid && !VIEW_AS) localStorage.setItem(ME_KEY, JSON.stringify({ eid: String(eid), me })); } catch { /* ignore */ } },
};

// pt.502 — same rule as the portal's canSeeModule(): may this person open the module inside the Nishka One portal?
const PORTAL_ROLES = ['hr', 'coo', 'chairman', 'superadmin', 'it', 'md', 'director'];
export function portalShows(u, mod) {
  if (!u) return false;
  if (u.is_admin === true) return true;
  const list = Array.isArray(u.portal_access) ? u.portal_access : [];
  if (list.length) return list.includes(mod);
  return PORTAL_ROLES.includes(u.role) && u.role !== 'director';
}
export const currentModule = () => (/^\/api\/procurement-portal\/travel(\/|$)/.test(window.location.pathname) ? 'travel' : 'procurement');
export function portalUrl(mod = currentModule()) {
  const route = window.location.pathname.replace(/^\/api\/procurement-portal/, '') || '/';
  const qs = new URLSearchParams(window.location.search);
  qs.delete('embed');
  const full = route + (qs.toString() ? `?${qs.toString()}` : '');
  return `/api/portal?page=${mod}&route=${encodeURIComponent(full)}`;
}
// pt.581 — owner: these screens never open on their own page — always inside the Nishka One portal
// (the portal signs people in, and shows "ask the admin" to anyone without Procurement / Travel in Portal Access).
export function goToPortalShell() {
  if (EMBED) return false;
  window.location.replace(portalUrl());
  return true;
}

export class ApiError extends Error {
  constructor(status, detail, code) { super(detail || `HTTP ${status}`); this.status = status; this.detail = detail; this.code = code; }
}

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

export async function api(path, { method = 'GET', body, raw = false, auth = true } = {}) {
  const headers = { ...SESSION_HEADERS };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API_BASE}${path}`, { method, headers, credentials: 'same-origin', body: body !== undefined ? JSON.stringify(body) : undefined });
  if (res.status === 401 && auth) { onUnauthorized(); }
  if (raw) return res;
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 403 && VIEW_AS && data && data.code === 'view_as_ended') postToPortal({ type: 'proc:view-ended', detail: data.detail });
  if (!res.ok) {
    const detail = (data && typeof data === 'object' && data.detail) ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : (typeof data === 'string' && data ? data : `Request failed (${res.status})`);
    throw new ApiError(res.status, detail, data && data.code);
  }
  return data;
}

export const get = (p) => api(p);
export const post = (p, body) => api(p, { method: 'POST', body: body ?? {} });
export const put = (p, body) => api(p, { method: 'PUT', body });
export const del = (p) => api(p, { method: 'DELETE' });

/* pt.343 — authenticated image → object URL (company logo preview); null when absent */
export async function blobUrl(path) {
  const res = await api(path, { raw: true });
  if (!res.ok) return null;
  return URL.createObjectURL(await res.blob());
}

export async function openPdf(path) {
  const { download_token } = await post('/api/auth/download-token', { path_prefix: '/api/procurement/' });
  window.open(`${API_BASE}${path}?_tk=${encodeURIComponent(download_token)}`, '_blank', 'noopener');
}

/* pt.283 — multipart upload (requisition attachments) */
export async function upload(path, file) {
  const fd = new FormData();
  fd.append('file', file, file.name);
  const res = await fetch(`${API_BASE}${path}`, { method: 'POST', headers: SESSION_HEADERS, credentials: 'same-origin', body: fd });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 401) onUnauthorized();
  if (!res.ok) throw new ApiError(res.status, (data && data.detail) ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : `Upload failed (${res.status})`);
  return data;
}

/* pt.314 — multipart form (fields + optional file) for the post-approval steps on a request */
export async function uploadForm(path, fields = {}, file = null) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') fd.append(k, v); });
  if (file) fd.append('file', file, file.name);
  const res = await fetch(`${API_BASE}${path}`, { method: 'POST', headers: SESSION_HEADERS, credentials: 'same-origin', body: fd });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 401) onUnauthorized();
  if (!res.ok) throw new ApiError(res.status, (data && data.detail) ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : `Request failed (${res.status})`);
  return data;
}

/* pt.283 — open an attachment in a new tab (download-token so the browser can fetch it directly) */
export async function openFile(fileId, download = false) {
  const { download_token } = await post('/api/auth/download-token', { path_prefix: '/api/procurement/' });
  window.open(`${API_BASE}/api/procurement/files/${fileId}?_tk=${encodeURIComponent(download_token)}${download ? '&download=1' : ''}`, '_blank', 'noopener');
}
