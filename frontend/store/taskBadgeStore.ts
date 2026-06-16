import { create } from 'zustand';
import { api } from '../services/api';

interface TaskBadgeState {
  unread: number;
  unreadIds: string[];
  fetchUnread: (employeeId?: string) => Promise<void>;
  markSeen: (taskId: string, employeeId?: string) => Promise<void>;
}

// Counts how many of my tasks (assigned to me or followed) have new
// comments/@mentions by others since I last opened them. Powers the Tasks-tab badge.
export const useTaskBadgeStore = create<TaskBadgeState>((set, get) => ({
  unread: 0,
  unreadIds: [],
  fetchUnread: async (employeeId) => {
    if (!employeeId) return;
    try {
      const r = await api.get(`/tasks/unread-count/${employeeId}`);
      set({ unread: r.data?.unread || 0, unreadIds: r.data?.task_ids || [] });
    } catch {
      // silent — don't disrupt UX for a badge
    }
  },
  markSeen: async (taskId, employeeId) => {
    if (!employeeId) return;
    try {
      await api.post(`/tasks/${taskId}/seen`, { employee_id: employeeId });
      await get().fetchUnread(employeeId);
    } catch {
      // silent
    }
  },
}));
