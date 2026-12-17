import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  RefreshControl,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { notificationsAPI, api } from '../services/api';
import { showAlert } from '../utils/dialog';
import { useAuthStore } from '../store/authStore';
import { useNotificationStore } from '../store/notificationStore';
import Colors from '../constants/Colors';

import { BackButton } from '../components/BackButton';
import { Ionicons } from '@expo/vector-icons';
import { MessageComposer } from '../components/MessageComposer';
import { CurText } from '../components/travel/shared';  // pt.354 — travel notifications show currency logos, never codes
import { PushAlertsCard } from '../components/PushAlertsCard';
import { TopBar, HeaderActions } from '../components/ui/TopBar';
import { BellDecide } from '../components/tickets/BellDecide';  // pt.626 — Approve / Reject a ticket from the list

interface Notification {
  id: string;
  notification_id: string;
  title: string;
  message: string;
  notification_type: string;
  reference_type?: string;
  reference_id?: string;
  is_read: boolean;
  created_at: string;
  action_done?: boolean;   // pt.368 — "Set targets requested" → granted from the notification
  action_label?: string;
  can_decide?: boolean;    // pt.626 — a ticket still waiting for this person's approval
}

export default function NotificationsScreen() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const fetchUnreadCount = useNotificationStore((state) => state.fetchUnreadCount);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  // pt.289 — tapping a "Message from …" notification opens the reply thread.
  const [replyTo, setReplyTo] = useState<{ employee_id: string; name?: string } | null>(null);
  const openNotification = (n: Notification) => {
    markAsRead(n);
    if (n.notification_type === 'direct_message' && n.reference_id) {
      setReplyTo({ employee_id: n.reference_id, name: (n.title || '').replace(/^Message from\s+/i, '') });
    } else if (n.notification_type === 'proc_po_signature_needed') {
      router.push('/(tabs)/profile');  // pt.343 — one tap to Profile → Signature
    } else if (n.reference_type === 'wa_delivery' && (user?.employee_id === '007' || String(user?.role || '').toLowerCase() === 'superadmin')) {
      router.push('/whatsapp-delivery' as any);  // pt.633 — WhatsApp credit / delivery notes open the delivery board (007 + Super Admin)
    } else if (n.reference_type === 'task' && n.reference_id) {
      router.push(`/task/${encodeURIComponent(n.reference_id)}` as any);  // Tasks phase 1 — assigned / mentioned / review / due / overdue open the task
    } else if (n.reference_type === 'chat' && n.reference_id) {
      router.push(`/chat/${n.reference_id}` as any);  // pt.606 — Nishka Chat
    } else if (n.reference_type === 'travel_request' && n.reference_id) {
      router.push(`/travel/${n.reference_id}` as any);  // pt.353 — travel approvals / options / tickets open the trip
    } else if (n.reference_type === 'requisition' && n.reference_id) {
      router.push(`/procurement/${n.reference_id}` as any);  // pt.425 — procurement alerts open the request in the app
    } else if (n.reference_type === 'purchase_order') {
      router.push('/procurement?tab=approvals' as any);
    } else if (n.reference_type === 'approval_speed') {
      router.push(`/approvals/speed-report?week=${encodeURIComponent(n.reference_id || '')}` as any);  // pt.572 — weekly approval speed report
    } else if (n.reference_type === 'tutorials') {
      router.push('/help/tutorials' as any);  // pt.598 — the new-joiner pack opens the guide list
    } else if (n.reference_type === 'tutorial' && n.reference_id) {
      router.push(`/help/tutorial/${n.reference_id}` as any);  // pt.597 — a guide sent by HR opens in the app
    } else if (n.reference_type === 'ticket_workload') {
      router.push('/tickets/workload' as any);  // pt.640 — the uneven-load note opens the workload
    } else if (n.reference_type === 'targets') {
      router.push('/director/target-reminder' as any);  // pt.623 — missing GP targets: the list where a tap on a name sets the target
    } else if (n.reference_type === 'gp_flags') {
      router.push(`/director/profit-warnings?ref=${encodeURIComponent(n.reference_id || '')}` as any);  // pt.359 — capped-bill alerts open the review list
    }
  };

  const loadNotifications = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await notificationsAPI.getNotifications(user.employee_id);
      setNotifications(response.data.notifications || []);
    } catch (error) {
      console.error('Failed to load notifications:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleRefresh = () => {
    setRefreshing(true);
    loadNotifications();
  };

  // pt.368 — one tap grants "Set targets" to the requester (admins only; backend re-checks)
  const [granting, setGranting] = useState<string | null>(null);
  const grantTargets = async (n: Notification) => {
    if (!user?.employee_id || !n.reference_id || granting) return;
    setGranting(n.notification_id);
    try {
      const r = await api.post('/sales-dashboard/stock-turn/targets/grant', null, { params: { employee_id: n.reference_id, granted_by: user.employee_id } });
      const label = r.data?.already ? 'Already granted' : `Granted by ${r.data?.granted_by || 'you'}`;
      setNotifications((list) => list.map((x) => (x.notification_type === 'stock_turn_access_request' && x.reference_id === n.reference_id ? { ...x, action_done: true, action_label: label, is_read: true } : x)));
      fetchUnreadCount(user.employee_id);
      showAlert('Done', r.data?.message || 'Granted');
    } catch (e: any) { showAlert('Could not grant', e?.response?.data?.detail || e?.message || 'Try from Permission Center'); }
    finally { setGranting(null); }
  };
  // pt.626 — the ticket was approved / rejected from the list: every note of that ticket shows the result
  const decided = (n: Notification, label: string) => {
    setNotifications((list) => list.map((x) => (x.notification_type === 'ticket_approval_needed' && x.reference_id === n.reference_id
      ? { ...x, can_decide: false, action_done: true, action_label: label, is_read: true } : x)));
    notificationsAPI.markAsRead(n.notification_id).catch(() => {}).finally(() => { if (user?.employee_id) fetchUnreadCount(user.employee_id); });
  };
  const markAsRead = async (notification: Notification) => {
    if (notification.is_read) return;
    
    try {
      await notificationsAPI.markAsRead(notification.notification_id);
      setNotifications(prev =>
        prev.map(n =>
          n.notification_id === notification.notification_id
            ? { ...n, is_read: true }
            : n
        )
      );
      // Refresh global badge count
      if (user?.employee_id) fetchUnreadCount(user.employee_id);
    } catch (error) {
      console.error('Failed to mark as read:', error);
    }
  };

  const markAllAsRead = async () => {
    if (!user?.employee_id) return;
    try {
      await notificationsAPI.markAllAsRead(user.employee_id);
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
      // Refresh global badge count
      fetchUnreadCount(user.employee_id);
    } catch (error) {
      console.error('Failed to mark all as read:', error);
    }
  };

  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'form_published':
        return 'document-text';
      case 'form_approved':
        return 'checkmark-circle';
      case 'form_rejected':
        return 'close-circle';
      case 'form_pending_approval':
        return 'time';
      case 'assessment_assigned':
        return 'clipboard';
      default:
        return 'notifications';
    }
  };

  const getNotificationColor = (type: string) => {
    switch (type) {
      case 'form_approved':
        return Colors.success;
      case 'form_rejected':
        return Colors.error;
      case 'form_pending_approval':
        return Colors.warning;
      default:
        return Colors.primary;
    }
  };

  const formatTime = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return `${date.getDate().toString().padStart(2,'0')}/${(date.getMonth()+1).toString().padStart(2,'0')}/${date.getFullYear()}`;
  };

  const renderNotification = ({ item }: { item: Notification }) => (
    <TouchableOpacity
      style={[styles.notificationCard, !item.is_read && styles.unreadCard]}
      onPress={() => openNotification(item)}
      activeOpacity={0.7}
      testID={`notification-${item.notification_id}`}
    >
      <View style={[styles.iconContainer, { backgroundColor: getNotificationColor(item.notification_type) + '20' }]}>
        {item.notification_type === 'direct_message'
          ? <Ionicons name="chatbubble-ellipses" size={20} color={getNotificationColor(item.notification_type)} />
          : <Text style={{ fontSize: 24, color: getNotificationColor(item.notification_type) }}>•</Text>}
      </View>
      <View style={styles.contentContainer}>
        <View style={styles.headerRow}>
          <Text style={[styles.title, !item.is_read && styles.unreadTitle]}>{item.title}</Text>
          {!item.is_read && <View style={styles.unreadDot} />}
        </View>
        {item.reference_type === 'travel_request' ? <CurText text={item.message} style={styles.message} /> : <Text style={styles.message} numberOfLines={2}>{item.message}</Text>}
        <Text style={styles.time}>{formatTime(item.created_at)}{item.notification_type === 'direct_message' ? '  ·  Tap to reply' : ''}</Text>
        {item.notification_type === 'ticket_approval_needed' && !!item.reference_id && (item.action_done
          ? <Text style={{ marginTop: 6, fontSize: 12, fontWeight: '700', color: /^Rejected/.test(item.action_label || '') ? '#B91C1C' : /approved/i.test(item.action_label || '') ? '#16A34A' : '#6B7280' }}
              testID={`notif-decided-${item.notification_id}`}>{/^Rejected/.test(item.action_label || '') ? '✕' : /approved/i.test(item.action_label || '') ? '✓' : '•'} {item.action_label}</Text>
          : item.can_decide && !!user?.employee_id
            ? <BellDecide noteId={item.notification_id} ticketId={item.reference_id} userId={user.employee_id} onDone={(label) => decided(item, label)} />
            : null)}
        {item.notification_type === 'stock_turn_access_request' && (
          item.action_done
            ? <Text style={{ marginTop: 6, fontSize: 12, fontWeight: '700', color: '#16A34A' }} testID={`notif-granted-${item.notification_id}`}>✓ {item.action_label || 'Granted'}</Text>
            : <TouchableOpacity onPress={() => grantTargets(item)} disabled={granting === item.notification_id} style={{ marginTop: 8, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 6, paddingHorizontal: 12, borderRadius: 999, backgroundColor: '#4338CA' }} testID={`notif-grant-${item.notification_id}`}>
                <Ionicons name="checkmark-circle-outline" size={15} color="#fff" /><Text style={{ color: '#fff', fontSize: 12.5, fontWeight: '800' }}>{granting === item.notification_id ? 'Granting…' : "Grant 'Set targets'"}</Text>
              </TouchableOpacity>
        )}
      </View>
    </TouchableOpacity>
  );

  const unreadCount = notifications.filter(n => !n.is_read).length;

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Notifications" right={<HeaderActions>{unreadCount > 0 && (
          <TouchableOpacity onPress={markAllAsRead} style={styles.markAllButton}>
            <Text style={styles.markAllText}>Mark all read</Text>
          </TouchableOpacity>
        )}</HeaderActions>} />

      {notifications.length === 0 ? (
        <View style={styles.emptyContainer}>
          <Ionicons name="notifications-outline" size={24} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No notifications yet</Text>
          <Text style={styles.emptySubtext}>You'll see notifications here when you receive them</Text>
        </View>
      ) : (
        <FlatList
          data={notifications}
          renderItem={renderNotification}
          keyExtractor={(item) => item.notification_id}
          contentContainerStyle={styles.listContainer}
          ListHeaderComponent={<View style={{ marginBottom: 12 }}><PushAlertsCard /></View>}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={handleRefresh}
              colors={[Colors.primary]}
              tintColor={Colors.primary}
            />
          }
          showsVerticalScrollIndicator={false}
        />
      )}
      <MessageComposer to={replyTo} onClose={() => setReplyTo(null)} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    marginRight: 16,
  },
  headerTitle: {
    flex: 1,
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  markAllButton: {
    padding: 8,
  },
  markAllText: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: '600',
  },
  listContainer: {
    padding: 16,
  },
  notificationCard: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  unreadCard: {
    backgroundColor: Colors.primaryLight,
    borderLeftWidth: 3,
    borderLeftColor: Colors.primary,
  },
  iconContainer: {
    width: 48,
    height: 48,
    borderRadius: 24,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
  },
  contentContainer: {
    flex: 1,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 4,
  },
  title: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  unreadTitle: {
    fontWeight: 'bold',
  },
  unreadDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: Colors.primary,
    marginLeft: 8,
  },
  message: {
    fontSize: 14,
    color: Colors.textSecondary,
    lineHeight: 20,
    marginBottom: 4,
  },
  time: {
    fontSize: 12,
    color: Colors.textDisabled,
  },
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  emptyText: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textDisabled,
    textAlign: 'center',
    marginTop: 8,
  },
});
