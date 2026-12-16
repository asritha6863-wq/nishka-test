import { api } from './api';
/** Internal Controller module. Amounts are decimal strings ("1200.50"), never floats. */
export const icApi = {
  me: () => api.get('/ic/access/me').then(r => r.data),
  years: () => api.get('/ic/fy').then(r => r.data),
  year: (id: string) => api.get(`/ic/fy/${id}`).then(r => r.data),
  createYear: (b: any) => api.post('/ic/fy', b).then(r => r.data),
  setBudget: (id: string, b: any) => api.put(`/ic/fy/${id}/budget`, b).then(r => r.data),
  copy: (id: string, from_fy: string, percent: string) => api.post(`/ic/fy/${id}/copy`, { from_fy, percent }).then(r => r.data),
  template: (id: string) => api.get(`/ic/fy/${id}/template`).then(r => r.data),
  upload: (id: string, csv: string) => api.post(`/ic/fy/${id}/upload`, { csv }).then(r => r.data),
  templateXlsx: (id: string) => api.get(`/ic/fy/${id}/template`, { params: { format: 'xlsx' } }).then(r => r.data),
  uploadFile: (id: string, f: PickedFile) => api.post(`/ic/fy/${id}/upload`, { filename: f.name, content_base64: f.base64 }, { timeout: 60000 }).then(r => r.data),
  submit: (id: string) => api.post(`/ic/fy/${id}/submit`).then(r => r.data),
  decide: (id: string, approve: boolean, note?: string) => api.post(`/ic/fy/${id}/decide`, { approve, note }).then(r => r.data),
  revise: (id: string, reason: string) => api.post(`/ic/fy/${id}/revision`, { reason }).then(r => r.data),
  report: (fy?: string) => api.get('/ic/reports/budget', { params: fy ? { fy } : {} }).then(r => r.data),
  dashboard: () => api.get('/ic/dashboard').then(r => r.data),
  purchaseQueue: (tab: string, q?: string) => api.get('/ic/purchase/queue', { params: { tab, q: q || undefined } }).then(r => r.data),
  purchasePanel: (id: string) => api.get(`/ic/purchase/${id}/panel`).then(r => r.data),
  purchaseAct: (id: string, what: 'approve' | 'return' | 'reject', note: string) => api.post(`/procurement/requisitions/${id}/${what}`, { note }).then(r => r.data),
  projects: () => api.get('/ic/projects').then(r => r.data),
  project: (id: string) => api.get(`/ic/projects/${id}`).then(r => r.data),
  createProject: (b: any) => api.post('/ic/projects', b).then(r => r.data),
  addItem: (id: string, title: string, planned: string) => api.post(`/ic/projects/${id}/items`, { title, planned }).then(r => r.data),
  closeProject: (id: string) => api.post(`/ic/projects/${id}/close`).then(r => r.data),
  addExpense: (id: string, b: any) => api.post(`/ic/projects/${id}/expenses`, b).then(r => r.data),
  expenseAct: (id: string, what: 'approve' | 'return' | 'reject', note: string, add_to_budget = false) => api.post(`/ic/expenses/${id}/${what}`, { note, add_to_budget }).then(r => r.data),
  expenseResubmit: (id: string, b: any) => api.put(`/ic/expenses/${id}`, b).then(() => api.post(`/ic/expenses/${id}/submit`)).then(r => r.data),
  projectApprovals: (tab: string) => api.get('/ic/project-approvals', { params: { tab } }).then(r => r.data),
  projectReport: () => api.get('/ic/project-reports').then(r => r.data),
  projectExport: () => api.get('/ic/project-reports/export').then(r => r.data),
  limits: () => api.get('/ic/project-settings').then(r => r.data),
  setLimits: (limit_1: string, limit_2: string) => api.put('/ic/project-settings', { limit_1, limit_2 }).then(r => r.data),
  unitsMe: () => api.get('/ic/units/me').then(r => r.data),
  unitEmployees: (d: string) => api.get(`/ic/units/${d}/employees`).then(r => r.data),
  activity: (eid: string, month?: string) => api.get(`/ic/employees/${eid}/activity`, { params: { month } }).then(r => r.data),
  backup: () => api.get('/ic/backup/export').then(r => r.data),
  overview: () => api.get('/ic/budgets/overview').then(r => r.data),
  budgetPurchases: (department: string, fy?: string) => api.get('/ic/reports/budget/purchases', { params: { department, fy } }).then(r => r.data),
  exportReport: (fy: string | undefined, kind: 'xlsx' | 'pdf') => api.get('/ic/reports/budget/export', { params: { fy, kind } }).then(r => r.data),
};
/** Books: imported from the accounting software; trial balance, ledger, P&L, balance sheet, budget vs actual. */
export type BookReport = 'trial-balance' | 'ledger' | 'profit-loss' | 'balance-sheet' | 'budget-vs-actual';
export const booksApi = {
  summary: () => api.get('/ic/books/summary').then(r => r.data),
  accounts: () => api.get('/ic/books/accounts').then(r => r.data.accounts as any[]),
  template: (kind: 'accounts' | 'entries') => api.get(`/ic/books/template/${kind}`).then(r => r.data),
  importAccounts: (f: PickedFile, opening_date: string) => api.post('/ic/books/import/accounts', { filename: f.name, content_base64: f.base64, opening_date }, { timeout: 120000 }).then(r => r.data),
  importEntries: (f: PickedFile) => api.post('/ic/books/import/entries', { filename: f.name, content_base64: f.base64 }, { timeout: 180000 }).then(r => r.data),
  undo: (batchId: string) => api.post(`/ic/books/batches/${batchId}/undo`).then(r => r.data),
  syncPurchases: () => api.post('/ic/books/sync-purchases').then(r => r.data),
  setupStandard: () => api.post('/ic/books/setup-standard').then(r => r.data),
  close: (until: string, reason: string) => api.post('/ic/books/close', { until, reason }).then(r => r.data),
  postJournal: (body: any) => api.post('/ic/books/journal', body).then(r => r.data),
  journals: () => api.get('/ic/books/journals').then(r => r.data.journals as any[]),
  reverse: (batchId: string, note: string) => api.post(`/ic/books/journals/${batchId}/reverse`, { note }).then(r => r.data),
  report: (kind: BookReport, params: Record<string, string | undefined>) => api.get(`/ic/books/reports/${kind}`, { params, timeout: 60000 }).then(r => r.data),
  excel: (kind: BookReport, params: Record<string, string | undefined>) => api.get(`/ic/books/reports/${kind}`, { params: { ...params, format: 'xlsx' }, timeout: 60000 }).then(r => r.data),
};
export const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
export type PickedFile = { name: string; base64: string };
/** Choose an Excel or CSV file (web): its name and content as base64. */
export function pickFile(accept = '.xlsx,.csv'): Promise<PickedFile> {
  return new Promise((resolve, reject) => {
    if (typeof document === 'undefined') { reject(new Error('Choose the file on the web version.')); return; }
    const i = document.createElement('input'); i.type = 'file'; i.accept = accept;
    i.onchange = () => {
      const f = i.files?.[0]; if (!f) { reject(new Error('No file chosen.')); return; }
      if (f.size > 8 * 1024 * 1024) { reject(new Error('The file is too large (8 MB at most).')); return; }
      const rd = new FileReader();
      rd.onload = () => resolve({ name: f.name, base64: String(rd.result || '').split(',').pop() || '' });
      rd.onerror = () => reject(new Error('Could not read the file.'));
      rd.readAsDataURL(f);
    };
    i.click();
  });
}
/** The server sends short plain messages; an upload check sends a list of rows. */
export function icErr(e: any, fallback = 'Something went wrong. Try again.'): string {
  const d = e?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && Array.isArray(d.errors)) return `${d.message}\n` + d.errors.map((x: any) => `Row ${x.row}: ${x.error}`).join('\n');
  if (Array.isArray(d) && d.length) return String(d[0]?.msg || fallback).replace(/^Value error, /, '');
  return fallback;
}
/** Save a base64 file from the server (web) or show where it is. */
export function saveBase64(name: string, b64: string, mime: string) {
  if (typeof document === 'undefined') return;
  const bin = atob(b64); const bytes = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: mime })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url);
}
export function saveText(name: string, text: string) {
  if (typeof document === 'undefined') return;
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url);
}
export function pickTextFile(): Promise<string> {
  return new Promise((resolve, reject) => {
    if (typeof document === 'undefined') { reject(new Error('Choose the file on the web version.')); return; }
    const i = document.createElement('input'); i.type = 'file'; i.accept = '.csv,text/csv';
    i.onchange = () => { const f = i.files?.[0]; if (!f) { reject(new Error('No file chosen.')); return; } const rd = new FileReader(); rd.onload = () => resolve(String(rd.result || '')); rd.onerror = () => reject(new Error('Could not read the file.')); rd.readAsText(f); };
    i.click();
  });
}