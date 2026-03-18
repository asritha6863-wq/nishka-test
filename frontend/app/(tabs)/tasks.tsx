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

interface SOPTask {
  type: 'sop';
  sop_code: string;
  sop_title: string;
  step_no: number;
  title: string;
  description: string;
  is_completed: boolean;
  completed_at: string | null;
  priority: string;
  category: string;
}

interface ManualTask {
  type: 'manual';
  task_id: string;
  title: string;
  description: string | null;
  is_completed: boolean;
  completed_at: string | null;
  due_date: string | null;
  priority: string;
  category: string;
  assigned_by: string;
  is_recurring: boolean;
}

type Task = SOPTask | ManualTask;

interface TaskStats {
  total: number;
  completed: number;
  pending: number;
  percentage: number;
  sop_total: number;
  sop_completed: number;
  manual_total: number;
  manual_completed: number;
}

export default function DailyTasksPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [sopTasks, setSopTasks] = useState<SOPTask[]>([]);
  const [manualTasks, setManualTasks] = useState<ManualTask[]>([]);
  const [stats, setStats] = useState<TaskStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<'all' | 'sop' | 'manual' | 'pending' | 'completed'>('all');
  const [completingTask, setCompletingTask] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/tasks/unified/${user.employee_id}`);
      setSopTasks(response.data.sop_tasks);
      setManualTasks(response.data.manual_tasks);
      setStats(response.data.stats);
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

  const toggleSOPTask = async (task: SOPTask) => {
    const taskKey = `sop_${task.sop_code}_${task.step_no}`;
    setCompletingTask(taskKey);
    
    try {
      if (task.is_completed) {
        await api.delete(`/sops/daily-tasks/uncomplete?employee_id=${user?.employee_id}&sop_code=${task.sop_code}&step_no=${task.step_no}`);
      } else {
        await api.post('/sops/daily-tasks/complete', {
          employee_id: user?.employee_id,
          sop_code: task.sop_code,
          step_no: task.step_no
        });
      }
      await loadTasks();
    } catch (error) {
      console.error('Failed to toggle SOP task:', error);
    } finally {
      setCompletingTask(null);
    }
  };

  const toggleManualTask = async (task: ManualTask) => {
    if (task.is_completed) return; // Can't uncomplete manual tasks
    
    const taskKey = `manual_${task.task_id}`;
    setCompletingTask(taskKey);
    
    try {
      await api.post(`/tasks/${task.task_id}/complete`, {
        employee_id: user?.employee_id
      });
      await loadTasks();
    } catch (error) {
      console.error('Failed to complete manual task:', error);
    } finally {
      setCompletingTask(null);
    }
  };

  const getAllTasks = (): Task[] => {
    const all: Task[] = [...sopTasks, ...manualTasks];
    
    switch (filter) {
      case 'sop':
        return sopTasks;
      case 'manual':
        return manualTasks;
      case 'pending':
        return all.filter(t => !t.is_completed);
      case 'completed':
        return all.filter(t => t.is_completed);
      default:
        return all;
    }
  };

  const formatTime = (dateStr: string | null) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
  };

  const formatDueDate = (dateStr: string | null) => {
    if (!dateStr) return null;
    const date = new Date(dateStr);
    const today = new Date();
    const tomorrow = new Date(today);
    tomorrow.setDate(tomorrow.getDate() + 1);
    
    if (date.toDateString() === today.toDateString()) return 'Today';
    if (date.toDateString() === tomorrow.toDateString()) return 'Tomorrow';
    return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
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

  const filteredTasks = getAllTasks();

  // Group SOP tasks by SOP
  const groupedSOPTasks = sopTasks.reduce((acc, task) => {
    if (!acc[task.sop_code]) {
      acc[task.sop_code] = {
        sop_title: task.sop_title,
        tasks: []
      };
    }
    acc[task.sop_code].tasks.push(task);
    return acc;
  }, {} as Record<string, { sop_title: string; tasks: SOPTask[] }>);

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading tasks...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <Text style={styles.headerTitle}>My Tasks</Text>
        <Text style={styles.headerDate}>
          {new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'short' })}
        </Text>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {/* Stats Card */}
        {stats && (
          <View style={styles.statsCard}>
            <View style={styles.pieContainer}>
              <View style={[
                styles.pieChart,
                stats.percentage === 100 && styles.pieChartComplete
              ]}>
                <Text style={[
                  styles.piePercent,
                  stats.percentage === 100 && styles.piePercentComplete
                ]}>
                  {stats.percentage}%
                </Text>
              </View>
            </View>
            <View style={styles.statsInfo}>
              <View style={styles.statItem}>
                <Ionicons name="checkmark-circle" size={20} color={Colors.success} />
                <Text style={styles.statValue}>{stats.completed}</Text>
                <Text style={styles.statLabel}>Done</Text>
              </View>
              <View style={styles.statDivider} />
              <View style={styles.statItem}>
                <Ionicons name="time-outline" size={20} color={Colors.warning} />
                <Text style={styles.statValue}>{stats.pending}</Text>
                <Text style={styles.statLabel}>Pending</Text>
              </View>
              <View style={styles.statDivider} />
              <View style={styles.statItem}>
                <Ionicons name="list-outline" size={20} color={Colors.textSecondary} />
                <Text style={styles.statValue}>{stats.total}</Text>
                <Text style={styles.statLabel}>Total</Text>
              </View>
            </View>
            
            {/* Mini stats breakdown */}
            <View style={styles.miniStats}>
              <View style={styles.miniStatItem}>
                <Text style={styles.miniStatLabel}>SOP Tasks:</Text>
                <Text style={styles.miniStatValue}>{stats.sop_completed}/{stats.sop_total}</Text>
              </View>
              <View style={styles.miniStatItem}>
                <Text style={styles.miniStatLabel}>Assigned Tasks:</Text>
                <Text style={styles.miniStatValue}>{stats.manual_completed}/{stats.manual_total}</Text>
              </View>
            </View>

            {stats.percentage === 100 && stats.total > 0 && (
              <View style={styles.completeBanner}>
                <Ionicons name="trophy" size={18} color="#FFD700" />
                <Text style={styles.completeBannerText}>All tasks completed! Great job!</Text>
              </View>
            )}
          </View>
        )}

        {/* Filter Tabs */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
          <View style={styles.filterTabs}>
            {[
              { key: 'all', label: 'All', count: (stats?.total || 0) },
              { key: 'sop', label: 'SOP Tasks', count: (stats?.sop_total || 0) },
              { key: 'manual', label: 'Assigned', count: (stats?.manual_total || 0) },
              { key: 'pending', label: 'Pending', count: (stats?.pending || 0) },
              { key: 'completed', label: 'Done', count: (stats?.completed || 0) },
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
        </ScrollView>

        {/* No Tasks State */}
        {stats?.total === 0 && (
          <View style={styles.emptyState}>
            <Ionicons name="clipboard-outline" size={64} color={Colors.textSecondary} />
            <Text style={styles.emptyTitle}>No Tasks</Text>
            <Text style={styles.emptyText}>
              You have no tasks assigned for today.
            </Text>
          </View>
        )}

        {/* Manual/Assigned Tasks Section */}
        {(filter === 'all' || filter === 'manual' || filter === 'pending' || filter === 'completed') && manualTasks.length > 0 && (
          <View style={styles.section}>
            <View style={styles.sectionHeader}>
              <Ionicons name="clipboard-outline" size={20} color={Colors.primary} />
              <Text style={styles.sectionTitle}>Assigned Tasks</Text>
            </View>
            {manualTasks
              .filter(t => {
                if (filter === 'pending') return !t.is_completed;
                if (filter === 'completed') return t.is_completed;
                return true;
              })
              .map((task) => {
                const taskKey = `manual_${task.task_id}`;
                const isToggling = completingTask === taskKey;
                const dueDate = formatDueDate(task.due_date);
                
                return (
                  <TouchableOpacity
                    key={taskKey}
                    style={[styles.taskItem, task.is_completed && styles.taskItemCompleted]}
                    onPress={() => toggleManualTask(task)}
                    disabled={isToggling || task.is_completed}
                    activeOpacity={0.7}
                  >
                    <View style={styles.taskCheckbox}>
                      {isToggling ? (
                        <ActivityIndicator size="small" color={Colors.primary} />
                      ) : task.is_completed ? (
                        <View style={styles.checkboxChecked}>
                          <Ionicons name="checkmark" size={16} color={Colors.white} />
                        </View>
                      ) : (
                        <View style={styles.checkboxUnchecked} />
                      )}
                    </View>
                    <View style={styles.taskContent}>
                      <View style={styles.taskTitleRow}>
                        <Text style={[styles.taskTitle, task.is_completed && styles.taskTitleCompleted]}>
                          {task.title}
                        </Text>
                        {task.is_recurring && (
                          <Ionicons name="repeat" size={14} color={Colors.primary} />
                        )}
                      </View>
                      {task.description && (
                        <Text style={styles.taskDescription} numberOfLines={2}>
                          {task.description}
                        </Text>
                      )}
                      <View style={styles.taskMeta}>
                        {dueDate && (
                          <View style={styles.taskMetaItem}>
                            <Ionicons name="calendar-outline" size={12} color={Colors.textSecondary} />
                            <Text style={styles.taskMetaText}>{dueDate}</Text>
                          </View>
                        )}
                        <View style={[styles.priorityBadge, { backgroundColor: getPriorityColor(task.priority) + '20' }]}>
                          <Text style={[styles.priorityText, { color: getPriorityColor(task.priority) }]}>
                            {task.priority}
                          </Text>
                        </View>
                      </View>
                      {task.is_completed && task.completed_at && (
                        <Text style={styles.taskCompletedTime}>
                          Completed at {formatTime(task.completed_at)}
                        </Text>
                      )}
                    </View>
                  </TouchableOpacity>
                );
              })}
          </View>
        )}

        {/* SOP Daily Tasks Section */}
        {(filter === 'all' || filter === 'sop' || filter === 'pending' || filter === 'completed') && sopTasks.length > 0 && (
          <View style={styles.section}>
            <View style={styles.sectionHeader}>
              <Ionicons name="document-text-outline" size={20} color={Colors.primary} />
              <Text style={styles.sectionTitle}>Daily SOP Checklist</Text>
            </View>
            {Object.entries(groupedSOPTasks).map(([sopCode, group]) => {
              const filteredGroupTasks = group.tasks.filter(t => {
                if (filter === 'pending') return !t.is_completed;
                if (filter === 'completed') return t.is_completed;
                return true;
              });
              
              if (filteredGroupTasks.length === 0) return null;
              
              return (
                <View key={sopCode} style={styles.sopGroup}>
                  <View style={styles.sopGroupHeader}>
                    <Text style={styles.sopGroupTitle}>{group.sop_title}</Text>
                  </View>
                  {filteredGroupTasks.map((task) => {
                    const taskKey = `sop_${task.sop_code}_${task.step_no}`;
                    const isToggling = completingTask === taskKey;
                    
                    return (
                      <TouchableOpacity
                        key={taskKey}
                        style={[styles.taskItem, task.is_completed && styles.taskItemCompleted]}
                        onPress={() => toggleSOPTask(task)}
                        disabled={isToggling}
                        activeOpacity={0.7}
                      >
                        <View style={styles.taskCheckbox}>
                          {isToggling ? (
                            <ActivityIndicator size="small" color={Colors.primary} />
                          ) : task.is_completed ? (
                            <View style={styles.checkboxChecked}>
                              <Ionicons name="checkmark" size={16} color={Colors.white} />
                            </View>
                          ) : (
                            <View style={styles.checkboxUnchecked} />
                          )}
                        </View>
                        <View style={styles.taskContent}>
                          <Text style={[styles.taskTitle, task.is_completed && styles.taskTitleCompleted]}>
                            {task.step_no}. {task.title}
                          </Text>
                          <Text style={styles.taskDescription} numberOfLines={2}>
                            {task.description}
                          </Text>
                          {task.is_completed && task.completed_at && (
                            <Text style={styles.taskCompletedTime}>
                              Completed at {formatTime(task.completed_at)}
                            </Text>
                          )}
                        </View>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              );
            })}
          </View>
        )}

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
  headerDate: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  content: {
    flex: 1,
  },
  statsCard: {
    margin: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  pieContainer: {
    alignItems: 'center',
    marginBottom: 16,
  },
  pieChart: {
    width: 90,
    height: 90,
    borderRadius: 45,
    backgroundColor: Colors.border,
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 6,
    borderColor: Colors.primary,
  },
  pieChartComplete: {
    borderColor: Colors.success,
    backgroundColor: Colors.success + '15',
  },
  piePercent: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.primary,
  },
  piePercentComplete: {
    color: Colors.success,
  },
  statsInfo: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    alignItems: 'center',
  },
  statItem: {
    alignItems: 'center',
  },
  statValue: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 4,
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statDivider: {
    width: 1,
    height: 40,
    backgroundColor: Colors.border,
  },
  miniStats: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    marginTop: 16,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  miniStatItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  miniStatLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  miniStatValue: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  completeBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.success + '15',
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginTop: 16,
    gap: 8,
  },
  completeBannerText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.success,
  },
  filterScroll: {
    maxHeight: 50,
    marginBottom: 8,
  },
  filterTabs: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    gap: 8,
  },
  filterTab: {
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 20,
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
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  filterTabTextActive: {
    color: Colors.white,
  },
  section: {
    marginHorizontal: 16,
    marginBottom: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  sopGroup: {
    marginBottom: 16,
  },
  sopGroupHeader: {
    paddingVertical: 8,
    paddingHorizontal: 12,
    backgroundColor: Colors.primary + '10',
    borderRadius: 8,
    marginBottom: 8,
  },
  sopGroupTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  taskItem: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 8,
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
    alignItems: 'center',
    gap: 8,
  },
  taskTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  taskTitleCompleted: {
    textDecorationLine: 'line-through',
    color: Colors.textSecondary,
  },
  taskDescription: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
    marginTop: 4,
  },
  taskMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    gap: 12,
  },
  taskMetaItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  taskMetaText: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  priorityBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  priorityText: {
    fontSize: 10,
    fontWeight: '600',
    textTransform: 'uppercase',
  },
  taskCompletedTime: {
    fontSize: 11,
    color: Colors.success,
    marginTop: 6,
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
  },
});
