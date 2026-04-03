import { create } from 'zustand';
import { notificationsAPI } from '../services/api';

interface NotificationState {
  unreadCount: number;
  lastFetched: number | null;
  fetchUnreadCount: (employeeId: string) => Promise<void>;
  resetCount: () => void;
}

export const useNotificationStore = create<NotificationState>((set) => ({
  unreadCount: 0,
  lastFetched: null,

  fetchUnreadCount: async (employeeId: string) => {
    try {
      const response = await notificationsAPI.getNotifications(employeeId, true);
      set({
        unreadCount: response.data.unread_count || 0,
        lastFetched: Date.now(),
      });
    } catch (error) {
      // Silently fail - don't disrupt UX for notification count
    }
  },

  resetCount: () => set({ unreadCount: 0 }),
}));
