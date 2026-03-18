import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface ManualTask {
  task_id: string;
  title: string;
  description: string | null;
  is_completed: boolean;
  is_completed_today: boolean;
  completed_at: string | null;
  due_date: string | null;
  priority: string;
  category: string;
  assigned_by: string;
  is_recurring: boolean;
  my_completion: any;
}

export default function AssignmentsPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [tasks, setTasks] = useState<ManualTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<'all' | 'pending' | 'completed'>('all');
  const [completingTask, setCompletingTask] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/tasks/my-tasks/${user.employee_id}?include_completed=true`);
      setTasks(response.data);
    } catch (error) {
      console.error('Failed to load tasks:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const onRefresh = () => {
    setRefreshing(true);
    loadTasks();
  };

  const completeTask = async (task: ManualTask) => {
    if (task.is_completed_today || (!task.is_recurring && task.my_completion)) return;
    
    setCompletingTask(task.task_id);
    
    try {
      await api.post(`/tasks/${task.task_id}/complete`, {
        employee_id: user?.employee_id
      });
      await loadTasks();
    } catch (error) {
      console.error('Failed to complete task:', error);
    } finally {
      setCompletingTask(null);
    }
  };

  const filteredTasks = tasks.filter(task => {
    const isComplete = task.is_recurring ? task.is_completed_today : !!task.my_completion;
    if (filter === 'pending') return !isComplete;
    if (filter === 'completed') return isComplete;
    return true;
  });

  const pendingCount = tasks.filter(t => t.is_recurring ? !t.is_completed_today : !t.my_completion).length;
  const completedCount = tasks.filter(t => t.is_recurring ? t.is_completed_today : !!t.my_completion).length;

  const formatDueDate = (dateStr: string | null) => {
    if (!dateStr) return null;
    const date = new Date(dateStr);
    const today = new Date();
    const tomorrow = new Date(today);
    tomorrow.setDate(tomorrow.getDate() + 1);
    
    if (date.toDateString() === today.toDateString()) return 'Today';
    if (date.toDateString() === tomorrow.toDateString()) return 'Tomorrow';
    
    const isOverdue = date < today;
    const formatted = date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
    return isOverdue ? `Overdue (${formatted})` : formatted;
  };

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'urgent': return '#DC2626';
      case 'high': return '#EA580C';
      case 'medium': return Colors.warning;
      case 'low': return Colors.textSecondary;
      default: return Colors.textSecondary;
    }
  };

  const formatTime = (dateStr: string | null) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading assignments...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Assignments</Text>
        <Text style={styles.headerSubtitle}>Tasks assigned by your manager</Text>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {/* Stats */}
        {tasks.length > 0 && (
          <View style={styles.statsRow}>
            <View style={styles.statCard}>
              <Text style={styles.statValue}>{tasks.length}</Text>
              <Text style={styles.statLabel}>Total</Text>
            </View>
            <View style={[styles.statCard, styles.statCardPending]}>
              <Text style={[styles.statValue, styles.statValuePending]}>{pendingCount}</Text>
              <Text style={[styles.statLabel, styles.statLabelPending]}>Pending</Text>
            </View>
            <View style={[styles.statCard, styles.statCardComplete]}>
              <Text style={[styles.statValue, styles.statValueComplete]}>{completedCount}</Text>
              <Text style={[styles.statLabel, styles.statLabelComplete]}>Done</Text>
            </View>
          </View>
        )}

        {/* Filter Tabs */}
        <View style={styles.filterTabs}>
          {[
            { key: 'all', label: 'All', count: tasks.length },
            { key: 'pending', label: 'Pending', count: pendingCount },
            { key: 'completed', label: 'Completed', count: completedCount },
          ].map((f) => (
            <TouchableOpacity
              key={f.key}
              style={[styles.filterTab, filter === f.key && styles.filterTabActive]}
              onPress={() => setFilter(f.key as any)}
            >
              <Text style={[styles.filterTabText, filter === f.key && styles.filterTabTextActive]}>
                {f.label} ({f.count})
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Empty State */}
        {tasks.length === 0 && (
          <View style={styles.emptyState}>
            <Ionicons name="clipboard-outline" size={64} color={Colors.textSecondary} />
            <Text style={styles.emptyTitle}>No Assignments</Text>
            <Text style={styles.emptyText}>
              You don't have any tasks assigned yet. Your manager will assign tasks when needed.
            </Text>
          </View>
        )}

        {/* Filtered Empty */}
        {tasks.length > 0 && filteredTasks.length === 0 && (
          <View style={styles.emptyState}>
            <Ionicons 
              name={filter === 'completed' ? 'hourglass-outline' : 'checkmark-done-circle-outline'} 
              size={48} 
              color={Colors.textSecondary} 
            />
            <Text style={styles.emptyText}>
              {filter === 'completed' ? 'No completed tasks yet' : 'All tasks completed!'}
            </Text>
          </View>
        )}

        {/* Task List */}
        <View style={styles.taskList}>
          {filteredTasks.map((task) => {
            const isComplete = task.is_recurring ? task.is_completed_today : !!task.my_completion;
            const isToggling = completingTask === task.task_id;
            const dueDate = formatDueDate(task.due_date);
            const isOverdue = dueDate?.startsWith('Overdue');
            
            return (
              <TouchableOpacity
                key={task.task_id}
                style={[styles.taskItem, isComplete && styles.taskItemCompleted]}
                onPress={() => completeTask(task)}
                disabled={isToggling || isComplete}
                activeOpacity={0.7}
              >
                <View style={styles.taskCheckbox}>
                  {isToggling ? (
                    <ActivityIndicator size="small" color={Colors.primary} />
                  ) : isComplete ? (
                    <View style={styles.checkboxChecked}>
                      <Ionicons name="checkmark" size={16} color={Colors.white} />
                    </View>
                  ) : (
                    <View style={styles.checkboxUnchecked} />
                  )}
                </View>
                <View style={styles.taskContent}>
                  <View style={styles.taskTitleRow}>
                    <Text style={[styles.taskTitle, isComplete && styles.taskTitleCompleted]} numberOfLines={2}>
                      {task.title}
                    </Text>
                    {task.is_recurring && (
                      <View style={styles.recurringBadge}>
                        <Ionicons name="repeat" size={12} color={Colors.primary} />
                      </View>
                    )}
                  </View>
                  {task.description && (
                    <Text style={styles.taskDescription} numberOfLines={2}>
                      {task.description}
                    </Text>
                  )}
                  <View style={styles.taskMeta}>
                    {dueDate && (
                      <View style={[styles.dueBadge, isOverdue && styles.dueBadgeOverdue]}>
                        <Ionicons 
                          name="calendar-outline" 
                          size={12} 
                          color={isOverdue ? '#DC2626' : Colors.textSecondary} 
                        />
                        <Text style={[styles.dueText, isOverdue && styles.dueTextOverdue]}>
                          {dueDate}
                        </Text>
                      </View>
                    )}
                    <View style={[styles.priorityBadge, { backgroundColor: getPriorityColor(task.priority) + '20' }]}>
                      <Text style={[styles.priorityText, { color: getPriorityColor(task.priority) }]}>
                        {task.priority}
                      </Text>
                    </View>
                  </View>
                  {isComplete && task.my_completion?.completed_at && (
                    <Text style={styles.completedTime}>
                      ✓ Completed at {formatTime(task.my_completion.completed_at)}
                    </Text>
                  )}
                </View>
              </TouchableOpacity>
            );
          })}
        </View>

        <View style={{ height: 100 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  header: {
    paddingHorizontal: 20,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  content: {
    flex: 1,
  },
  statsRow: {
    flexDirection: 'row',
    padding: 16,
    gap: 12,
  },
  statCard: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statCardPending: {
    backgroundColor: Colors.warning + '10',
    borderColor: Colors.warning + '30',
  },
  statCardComplete: {
    backgroundColor: Colors.success + '10',
    borderColor: Colors.success + '30',
  },
  statValue: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  statValuePending: {
    color: Colors.warning,
  },
  statValueComplete: {
    color: Colors.success,
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  statLabelPending: {
    color: Colors.warning,
  },
  statLabelComplete: {
    color: Colors.success,
  },
  filterTabs: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    gap: 8,
    marginBottom: 8,
  },
  filterTab: {
    flex: 1,
    paddingVertical: 10,
    alignItems: 'center',
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  filterTabActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterTabText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  filterTabTextActive: {
    color: Colors.white,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 48,
    paddingHorizontal: 24,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 16,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 8,
    lineHeight: 20,
  },
  taskList: {
    paddingHorizontal: 16,
  },
  taskItem: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  taskItemCompleted: {
    backgroundColor: Colors.success + '08',
    borderColor: Colors.success + '30',
  },
  taskCheckbox: {
    width: 28,
    height: 28,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
  },
  checkboxUnchecked: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: Colors.border,
  },
  checkboxChecked: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: Colors.success,
    justifyContent: 'center',
    alignItems: 'center',
  },
  taskContent: {
    flex: 1,
  },
  taskTitleRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
  },
  taskTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  taskTitleCompleted: {
    textDecorationLine: 'line-through',
    color: Colors.textSecondary,
  },
  recurringBadge: {
    backgroundColor: Colors.primary + '15',
    padding: 4,
    borderRadius: 4,
  },
  taskDescription: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 6,
    lineHeight: 20,
  },
  taskMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 10,
    gap: 10,
  },
  dueBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.background,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  dueBadgeOverdue: {
    backgroundColor: '#DC262615',
  },
  dueText: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  dueTextOverdue: {
    color: '#DC2626',
    fontWeight: '600',
  },
  priorityBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  priorityText: {
    fontSize: 10,
    fontWeight: '600',
    textTransform: 'uppercase',
  },
  completedTime: {
    fontSize: 11,
    color: Colors.success,
    marginTop: 8,
  },
});
