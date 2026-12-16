import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Modal,
  ScrollView,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';
import Colors from '../constants/Colors';
import { formatDateDDMMYYYY } from '../utils/dateFormat';

interface Notification {
  notification_id: string;
  title: string;
  message: string;
  type: string;
  reference_type?: string;
  reference_id?: string;
  priority: string;
  is_read: boolean;
  created_at: string;
}

export default function NotificationBell() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [showModal, setShowModal] = useState(false);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (user?.employee_id) {
      loadNotifications();
      // Poll for new notifications every 30 seconds
      const interval = setInterval(loadUnreadCount, 30000);
      return () => clearInterval(interval);
    }
  }, [user?.employee_id]);

  const loadNotifications = async () => {
    if (!user?.employee_id) return;
    setLoading(true);
    try {
      const res = await api.get(`/notifications/${user.employee_id}?limit=30`);
      setNotifications(res.data.notifications);
      setUnreadCount(res.data.unread_count);
    } catch (error) {
      console.error('Error loading notifications:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const loadUnreadCount = async () => {
    if (!user?.employee_id) return;
    try {
      const res = await api.get(`/notifications/${user.employee_id}?unread_only=true&limit=1`);
      setUnreadCount(res.data.unread_count);
    } catch (error) {
      console.error('Error loading unread count:', error);
    }
  };

  const markAsRead = async (notificationId: string) => {
    try {
      await api.put(`/notifications/${notificationId}/read`);
      setNotifications(notifications.map(n => 
        n.notification_id === notificationId ? { ...n, is_read: true } : n
      ));
      setUnreadCount(Math.max(0, unreadCount - 1));
    } catch (error) {
      console.error('Error marking notification as read:', error);
    }
  };

  const markAllAsRead = async () => {
    if (!user?.employee_id) return;
    try {
      await api.put(`/notifications/${user.employee_id}/read-all`);
      setNotifications(notifications.map(n => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch (error) {
      console.error('Error marking all as read:', error);
    }
  };

  const handleNotificationPress = async (notification: Notification) => {
    if (!notification.is_read) {
      await markAsRead(notification.notification_id);
    }
    
    // Navigate based on reference type
    if (notification.reference_type === 'ticket' && notification.reference_id) {
      setShowModal(false);
      router.push(`/tickets/${notification.reference_id}`);
    } else if (notification.reference_type === 'task' && notification.reference_id) {
      setShowModal(false);
      router.push(`/task/${encodeURIComponent(notification.reference_id)}` as any);   // Tasks phase 1
    } else if (notification.reference_type === 'wa_delivery' && (user?.employee_id === '007' || String((user as any)?.role || '').toLowerCase() === 'superadmin')) {
      setShowModal(false);
      router.push('/whatsapp-delivery' as any);
    } else if (notification.reference_type === 'targets') {
      setShowModal(false);
      router.push('/director/target-reminder' as any);
    } else if (notification.reference_type === 'tutorials') {
      setShowModal(false);
      router.push('/help/tutorials' as any);
    } else if (notification.reference_type === 'tutorial' && notification.reference_id) {
      setShowModal(false);
      router.push(`/help/tutorial/${notification.reference_id}` as any);
    } else if (notification.reference_type === 'form' && notification.reference_id) {
      setShowModal(false);
      router.push(`/hr/forms`);
    }
  };

  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'sla_breach':
        return { name: 'warning', color: '#EF4444' };
      case 'escalation':
        return { name: 'arrow-up-circle', color: '#F97316' };
      case 'escalation_coo':
        return { name: 'alert-circle', color: '#DC2626' };
      case 'ticket_update':
        return { name: 'ticket', color: '#3B82F6' };
      case 'approval_required':
        return { name: 'checkmark-circle', color: '#10B981' };
      default:
        return { name: 'notifications', color: Colors.primary };
    }
  };

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'urgent': return '#DC2626';
      case 'high': return '#F97316';
      case 'normal': return '#3B82F6';
      default: return '#6B7280';
    }
  };

  const formatTime = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMins / 60);
    const diffDays = Math.floor(diffHours / 24);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return formatDateDDMMYYYY(date);
  };

  return (
    <>
      <TouchableOpacity 
        style={styles.bellButton} 
        onPress={() => {
          setShowModal(true);
          loadNotifications();
        }}
        data-testid="notification-bell"
      >
        <Ionicons name="notifications-outline" size={24} color={Colors.textPrimary} />
        {unreadCount > 0 && (
          <View style={styles.badge}>
            <Text style={styles.badgeText}>
              {unreadCount > 99 ? '99+' : unreadCount}
            </Text>
          </View>
        )}
      </TouchableOpacity>

      <Modal
        visible={showModal}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setShowModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Notifications</Text>
              <View style={styles.modalActions}>
                {unreadCount > 0 && (
                  <TouchableOpacity onPress={markAllAsRead} style={styles.markAllButton}>
                    <Text style={styles.markAllText}>Mark all read</Text>
                  </TouchableOpacity>
                )}
                <TouchableOpacity onPress={() => setShowModal(false)} style={styles.closeButton}>
                  <Ionicons name="close" size={24} color={Colors.textPrimary} />
                </TouchableOpacity>
              </View>
            </View>

            {loading && !refreshing ? (
              <View style={styles.loadingContainer}>
                <ActivityIndicator size="large" color={Colors.primary} />
              </View>
            ) : notifications.length === 0 ? (
              <View style={styles.emptyContainer}>
                <Ionicons name="notifications-off-outline" size={48} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No notifications</Text>
              </View>
            ) : (
              <ScrollView
                style={styles.notificationList}
                refreshControl={
                  <RefreshControl refreshing={refreshing} onRefresh={() => {
                    setRefreshing(true);
                    loadNotifications();
                  }} />
                }
              >
                {notifications.map((notification) => {
                  const icon = getNotificationIcon(notification.type);
                  return (
                    <TouchableOpacity
                      key={notification.notification_id}
                      style={[
                        styles.notificationItem,
                        !notification.is_read && styles.unreadNotification
                      ]}
                      onPress={() => handleNotificationPress(notification)}
                    >
                      <View style={[styles.iconContainer, { backgroundColor: icon.color + '15' }]}>
                        <Ionicons name={icon.name as any} size={20} color={icon.color} />
                      </View>
                      <View style={styles.notificationContent}>
                        <View style={styles.notificationHeader}>
                          <Text style={[
                            styles.notificationTitle,
                            !notification.is_read && styles.unreadTitle
                          ]}>
                            {notification.title}
                          </Text>
                          {notification.priority !== 'normal' && (
                            <View style={[
                              styles.priorityBadge, 
                              { backgroundColor: getPriorityColor(notification.priority) }
                            ]}>
                              <Text style={styles.priorityText}>
                                {notification.priority.toUpperCase()}
                              </Text>
                            </View>
                          )}
                        </View>
                        <Text style={styles.notificationMessage} numberOfLines={2}>
                          {notification.message}
                        </Text>
                        <Text style={styles.notificationTime}>
                          {formatTime(notification.created_at)}
                        </Text>
                      </View>
                      {!notification.is_read && <View style={styles.unreadDot} />}
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            )}
          </View>
        </View>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  bellButton: {
    padding: 8,
    position: 'relative',
  },
  badge: {
    position: 'absolute',
    top: 2,
    right: 2,
    backgroundColor: '#EF4444',
    borderRadius: 10,
    minWidth: 18,
    height: 18,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  badgeText: {
    color: '#fff',
    fontSize: 10,
    fontWeight: '700',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#fff',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    maxHeight: '80%',
    minHeight: '50%',
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  modalActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  markAllButton: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    backgroundColor: Colors.primary + '15',
    borderRadius: 8,
  },
  markAllText: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.primary,
  },
  closeButton: {
    padding: 4,
  },
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  emptyContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  notificationList: {
    flex: 1,
  },
  notificationItem: {
    flexDirection: 'row',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: '#fff',
  },
  unreadNotification: {
    backgroundColor: Colors.primary + '08',
  },
  iconContainer: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  notificationContent: {
    flex: 1,
  },
  notificationHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
  },
  notificationTitle: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
    flex: 1,
  },
  unreadTitle: {
    fontWeight: '700',
  },
  priorityBadge: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  priorityText: {
    fontSize: 9,
    fontWeight: '700',
    color: '#fff',
  },
  notificationMessage: {
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 18,
    marginBottom: 4,
  },
  notificationTime: {
    fontSize: 11,
    color: Colors.textDisabled,
  },
  unreadDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: Colors.primary,
    marginLeft: 8,
    alignSelf: 'center',
  },
});
