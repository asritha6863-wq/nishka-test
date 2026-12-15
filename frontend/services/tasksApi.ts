import { Platform } from 'react-native';
import { api } from './api';

/** Tasks module (phase 1). The server decides who sees what; the app only shows what it is given. */
export type TaskStatus = 'todo' | 'in_progress' | 'in_review' | 'done' | 'cancelled';
export type TaskPriority = 'low' | 'medium' | 'high' | 'critical';

export interface TaskAttachment { attachment_id: string; filename: string; content_type: string; size: number; uploaded_by: string; uploaded_at: string }
export interface TaskComment { id: string; employee_id: string; employee_name: string; text: string; mentions?: string[]; created_at: string }
export interface TaskSubtask { idx: number; title: string; completed: boolean; completed_at?: string | null; completed_by?: string | null }
export interface Task {
  task_id: string; title: string; description?: string | null; status: TaskStatus; status_label?: string;
  priority: TaskPriority; category: string; start_date?: string | null; due_date?: string | null; is_overdue?: boolean;
  assigned_by: string; assigned_to: string | string[]; assignees?: string[]; followers?: string[]; branch_id?: string | null;
  is_recurring?: boolean; recurrence_pattern?: string | null; subtasks?: TaskSubtask[]; comments?: TaskComment[];
  attachments?: TaskAttachment[]; activity_log?: { action: string; by: string; at: string; details: string }[];
  created_at?: string; completed_at?: string | null;
  // detail view only: what the signed-in person may do
  allowed_moves?: TaskStatus[]; can_edit?: boolean; can_delete?: boolean; can_attach?: boolean; can_add_subtask?: boolean;
  my_role?: { assignee: boolean; reviewer: boolean; manager: boolean; follower: boolean };
  // phase 2
  parent_task_id?: string | null; parent_title?: string; parent?: { task_id: string; title: string; status: TaskStatus } | null;
  children?: Task[]; open_children?: number;
  series_id?: string; repeat_label?: string; series?: { series_id: string; label: string; active: boolean };
  // phase 3
  project_id?: string | null; milestone_id?: string | null;
  project?: { project_id: string; title: string; milestone: string | null };
  time?: { total_minutes: number; entries: number; my_running: boolean; my_started_at: string | null; can_log: boolean };
}
export interface Repeat { pattern: 'daily' | 'weekly' | 'monthly'; interval?: number; weekdays?: number[]; day_of_month?: number; end_date?: string | null }
export interface Series {
  series_id: string; title: string; description?: string | null; assignees: string[]; assigned_by: string; priority: TaskPriority;
  branch_id?: string | null; pattern: string; interval: number; weekdays?: number[] | null; day_of_month?: number | null;
  start_date: string; end_date?: string | null; active: boolean; made: number; label: string; next_date: string | null;
  can_manage: boolean; ended: boolean; checklist?: string[];
}
export type Board = { columns: Record<'todo' | 'in_progress' | 'in_review' | 'done', Task[]>; counts: Record<string, number>; today: string; done_days: number };
export interface MyTasks {
  today: Task[]; overdue: Task[]; upcoming: Task[]; in_review: Task[]; done_today: Task[]; following: Task[];
  counts: Record<string, number>; today_date: string;
}
export interface TaskFilters {
  branches: string[]; assignees: { employee_id: string; name: string }[]; statuses: { key: string; label: string }[];
  priorities: TaskPriority[]; categories: string[]; scope: 'all' | 'team' | 'own'; can_create: boolean; can_assign_others: boolean;
}
export interface Person { employee_id: string; name: string; branch_id?: string; designation?: string }

export const STATUS_LABEL: Record<TaskStatus, string> = { todo: 'To Do', in_progress: 'In Progress', in_review: 'In Review', done: 'Done', cancelled: 'Cancelled' };
export const STATUS_COLOR: Record<TaskStatus, string> = { todo: '#7A6A70', in_progress: '#C77700', in_review: '#7C3AED', done: '#2E7D32', cancelled: '#9CA3AF' };
export const PRIORITY_COLOR: Record<TaskPriority, string> = { low: '#7A6A70', medium: '#2563EB', high: '#C77700', critical: '#C62828' };

/** The button text for a move, from where the task is now. `asReviewer` = false for the person doing the work. */
export function moveLabel(from: TaskStatus, to: TaskStatus, asReviewer = true): string {
  if (to === 'in_progress' && from === 'todo') return 'Start';
  if (to === 'in_progress' && from === 'in_review' && !asReviewer) return 'Take back';
  if (to === 'in_progress' && (from === 'in_review' || from === 'done')) return 'Send back';
  if (to === 'in_review') return 'Send for review';
  if (to === 'done') return 'Mark done';
  if (to === 'todo' && from === 'cancelled') return 'Reopen';
  if (to === 'todo') return 'Move to To Do';
  if (to === 'cancelled') return 'Cancel task';
  return STATUS_LABEL[to];
}

export const tasksApi = {
  mine: () => api.get<MyTasks>('/tasks/mine').then(r => r.data),
  list: (params: Record<string, string | number | boolean | undefined>) =>
    api.get<{ tasks: Task[]; total: number; today: string }>('/tasks', { params }).then(r => r.data),
  filters: () => api.get<TaskFilters>('/tasks/filters').then(r => r.data),
  assignable: (q = '') => api.get<{ people: Person[] }>('/tasks/assignable', { params: { q } }).then(r => r.data.people),
  get: (id: string) => api.get<Task>(`/tasks/${encodeURIComponent(id)}`).then(r => r.data),
  create: (body: Record<string, unknown>) => api.post('/tasks', body).then(r => r.data),
  update: (id: string, body: Record<string, unknown>) => api.put<Task>(`/tasks/${encodeURIComponent(id)}`, body).then(r => r.data),
  remove: (id: string) => api.delete(`/tasks/${encodeURIComponent(id)}`).then(r => r.data),
  move: (id: string, status: TaskStatus, notes?: string) => api.put<Task>(`/tasks/${encodeURIComponent(id)}/status`, { status, notes }).then(r => r.data),
  comment: (id: string, text: string, mentions: string[]) => api.post(`/tasks/${encodeURIComponent(id)}/comments`, { text, mentions }).then(r => r.data),
  toggleSubtask: (id: string, idx: number) => api.put(`/tasks/${encodeURIComponent(id)}/subtasks/${idx}`, {}).then(r => r.data),
  follow: (id: string, on: boolean) => api.post<Task>(`/tasks/${encodeURIComponent(id)}/${on ? 'follow' : 'unfollow'}`, {}).then(r => r.data),
  seen: (id: string) => api.post(`/tasks/${encodeURIComponent(id)}/seen`, {}).then(r => r.data),
  /** Multipart upload (same way as procurement attachments): works on web and on the phone. */
  upload: async (id: string, uri: string, name: string, type: string): Promise<TaskAttachment> => {
    const fd = new FormData();
    if (Platform.OS === 'web') {
      const blob = await (await fetch(uri)).blob();
      fd.append('file', new File([blob], name, { type: type || blob.type || 'application/octet-stream' }));
    } else {
      fd.append('file', { uri, name, type: type || 'application/octet-stream' } as any);
    }
    const r = await api.post(`/tasks/${encodeURIComponent(id)}/attachments`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d });
    return r.data;
  },
  removeAttachment: (id: string, attId: string) => api.delete(`/tasks/${encodeURIComponent(id)}/attachments/${encodeURIComponent(attId)}`).then(r => r.data),
  attachmentUrl: (id: string, attId: string) => `${api.defaults.baseURL}/tasks/${encodeURIComponent(id)}/attachments/${encodeURIComponent(attId)}`,
  templates: () => api.get<any[]>('/tasks/templates').then(r => r.data),
  // phase 2
  board: (params: Record<string, string | undefined>) => api.get<Board>('/tasks/board', { params }).then(r => r.data),
  series: () => api.get<{ series: Series[] }>('/tasks/recurring').then(r => r.data.series),
  updateSeries: (id: string, body: Record<string, unknown>) => api.put<Series>(`/tasks/recurring/${encodeURIComponent(id)}`, body).then(r => r.data),
  removeSeries: (id: string) => api.delete(`/tasks/recurring/${encodeURIComponent(id)}`).then(r => r.data),
  runSeries: () => api.post('/tasks/recurring/run', {}).then(r => r.data),
  addChecklist: (id: string, title: string) => api.post(`/tasks/${encodeURIComponent(id)}/subtasks`, { title }).then(r => r.data),
  removeChecklist: (id: string, idx: number) => api.delete(`/tasks/${encodeURIComponent(id)}/subtasks/${idx}`).then(r => r.data),
  editComment: (id: string, cid: string, text: string) => api.put(`/tasks/${encodeURIComponent(id)}/comments/${encodeURIComponent(cid)}`, { text }).then(r => r.data),
  removeComment: (id: string, cid: string) => api.delete(`/tasks/${encodeURIComponent(id)}/comments/${encodeURIComponent(cid)}`).then(r => r.data),
};
export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

// ---------------- phase 3 ----------------
export type Progress = { total: number; done: number; overdue: number; percent: number };
export interface Milestone { milestone_id: string; title: string; due_date?: string | null; progress: Progress; state: 'open' | 'done' | 'overdue' }
export interface Project {
  project_id: string; title: string; description?: string | null; owner: string; owner_name?: string; members: string[];
  member_names?: Record<string, string>; branch_id?: string | null; start_date?: string | null; due_date?: string | null;
  status: 'active' | 'completed' | 'archived'; milestones: Milestone[]; progress: Progress; can_manage: boolean; can_add_tasks: boolean;
  is_overdue: boolean; tasks?: Task[]; hidden_tasks?: number;
}
export interface TimeEntry {
  entry_id: string; task_id: string; task_title?: string; employee_id: string; started_at?: string | null; ended_at?: string | null;
  minutes?: number | null; minutes_now?: number; date: string; source: 'timer' | 'manual'; note?: string | null;
}
export interface Timesheet {
  employee_id: string; name: string; from: string; to: string; entries: TimeEntry[]; by_day: Record<string, number>;
  by_task: { task_id: string; title?: string; minutes: number }[]; total_minutes: number; people: { employee_id: string; name: string }[] | null;
}
export type ReportRow = { pending: number; overdue: number; completed: number; on_time: number; minutes: number; on_time_percent: number | null };
export interface Report {
  from: string; to: string; today: string; totals: ReportRow; can_export: boolean;
  by_employee: (ReportRow & { employee_id: string; name: string; branch_id?: string | null })[];
  by_branch: (ReportRow & { branch_id: string })[];
}
export interface CalendarData {
  tasks: Task[]; planned: { series_id: string; title: string; date: string; assignees: string[]; priority: TaskPriority }[];
  start: string; end: string; today: string;
}

export const workApi = {
  projects: (status = 'active') => api.get<{ projects: Project[]; can_create: boolean }>('/tasks/projects', { params: { status } }).then(r => r.data),
  project: (id: string) => api.get<Project>(`/tasks/projects/${encodeURIComponent(id)}`).then(r => r.data),
  createProject: (body: Record<string, unknown>) => api.post<Project>('/tasks/projects', body).then(r => r.data),
  updateProject: (id: string, body: Record<string, unknown>) => api.put<Project>(`/tasks/projects/${encodeURIComponent(id)}`, body).then(r => r.data),
  addMilestone: (id: string, title: string, due_date?: string | null) => api.post(`/tasks/projects/${encodeURIComponent(id)}/milestones`, { title, due_date: due_date || null }).then(r => r.data),
  removeMilestone: (id: string, mid: string) => api.delete(`/tasks/projects/${encodeURIComponent(id)}/milestones/${encodeURIComponent(mid)}`).then(r => r.data),
  calendar: (params: Record<string, string | undefined>) => api.get<CalendarData>('/tasks/calendar', { params }).then(r => r.data),
  timer: () => api.get<{ running: boolean; entry?: TimeEntry; minutes?: number }>('/tasks/timer').then(r => r.data),
  startTimer: (taskId: string) => api.post(`/tasks/${encodeURIComponent(taskId)}/timer/start`, {}).then(r => r.data),
  stopTimer: () => api.post('/tasks/timer/stop', {}).then(r => r.data),
  addTime: (taskId: string, minutes: number, note?: string, date?: string) => api.post(`/tasks/${encodeURIComponent(taskId)}/time`, { minutes, note, date }).then(r => r.data),
  removeTime: (entryId: string) => api.delete(`/tasks/time/${encodeURIComponent(entryId)}`).then(r => r.data),
  timesheet: (params: Record<string, string | undefined>) => api.get<Timesheet>('/tasks/timesheet', { params }).then(r => r.data),
  report: (params: Record<string, string | undefined>) => api.get<Report>('/tasks/reports/summary', { params }).then(r => r.data),
  exportUrl: (params: Record<string, string | undefined>) => {
    const q = Object.entries(params).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&');
    return `${api.defaults.baseURL}/tasks/reports/export.xlsx${q ? `?${q}` : ''}`;
  },
};

/** 'YYYY-MM-DD' helpers (calendar days, no time zone surprises). */
export const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const parseDay = (s: string) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
export const addDays = (s: string, n: number) => { const d = parseDay(s); d.setDate(d.getDate() + n); return isoDay(d); };
export const dmy = (s?: string | null) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '');
export const hm = (min?: number | null) => { const m = Math.max(0, Math.round(min || 0)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`; };

/** A readable error from an API failure. */
export const errText = (e: any, fallback = 'Something went wrong. Please try again.') => {
  const d = e?.response?.data?.detail;
  return typeof d === 'string' ? d : fallback;
};

/** 'YYYY-MM-DD' → 'Today' / 'Tomorrow' / 'Overdue · 3 Dec' / '12 Dec' (relative to the server's UAE today). */
export function dueText(due?: string | null, today?: string, overdue?: boolean): string | null {
  if (!due) return null;
  const d = due.slice(0, 10);
  const fmt = (s: string) => { const [y, m, dd] = s.split('-').map(Number); return new Date(y, m - 1, dd).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }); };
  if (today && d === today) return 'Due today';
  if (today) {
    const [y, m, dd] = today.split('-').map(Number);
    const tm = new Date(y, m - 1, dd + 1);
    const t = `${tm.getFullYear()}-${String(tm.getMonth() + 1).padStart(2, '0')}-${String(tm.getDate()).padStart(2, '0')}`;
    if (d === t) return 'Due tomorrow';
  }
  if (overdue) return `Overdue · ${fmt(d)}`;
  return `Due ${fmt(d)}`;
}
