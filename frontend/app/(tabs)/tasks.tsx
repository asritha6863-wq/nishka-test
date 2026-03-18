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

interface Task {
  sop_code: string;
  sop_title: string;
  step_no: number;
  step_title: string;
  step_description: string;
  is_completed: boolean;
  completed_at: string | null;
  completed_by: string | null;
  notes: string | null;
}

interface TaskStats {
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  completion_percentage: number;
  is_complete: boolean;
}

export default function DailyTasksPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [stats, setStats] = useState<TaskStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<'all' | 'pending' | 'completed'>('all');
  const [completingTask, setCompletingTask] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const [tasksRes, statsRes] = await Promise.all([
        api.get(`/sops/daily-tasks/${user.employee_id}`),
        api.get(`/sops/daily-tasks/stats/${user.employee_id}`)
      ]);
      setTasks(tasksRes.data.tasks);
      setStats(statsRes.data);
    } catch (error) {
      console.error('Failed to load daily tasks:', error);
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

  const toggleTask = async (task: Task) => {
    const taskKey = `${task.sop_code}_${task.step_no}`;
    setCompletingTask(taskKey);
    
    try {
      if (task.is_completed) {
        // Uncomplete
        await api.delete(`/sops/daily-tasks/uncomplete?employee_id=${user?.employee_id}&sop_code=${task.sop_code}&step_no=${task.step_no}`);
      } else {
        // Complete
        await api.post('/sops/daily-tasks/complete', {
          employee_id: user?.employee_id,
          sop_code: task.sop_code,
          step_no: task.step_no
        });
      }
      // Reload tasks
      await loadTasks();
    } catch (error) {
      console.error('Failed to toggle task:', error);
    } finally {
      setCompletingTask(null);
    }
  };

  const filteredTasks = tasks.filter(task => {
    if (filter === 'pending') return !task.is_completed;
    if (filter === 'completed') return task.is_completed;
    return true;
  });

  // Group tasks by SOP
  const groupedTasks = filteredTasks.reduce((acc, task) => {
    if (!acc[task.sop_code]) {
      acc[task.sop_code] = {
        sop_title: task.sop_title,
        tasks: []
      };
    }
    acc[task.sop_code].tasks.push(task);
    return acc;
  }, {} as Record<string, { sop_title: string; tasks: Task[] }>);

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
          <Text style={styles.loadingText}>Loading today's tasks...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Today's Tasks</Text>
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
        {/* Stats Card with Pie Chart */}
        {stats && (
          <View style={styles.statsCard}>
            <View style={styles.pieContainer}>
              <View style={styles.pieChart}>
                <View 
                  style={[
                    styles.pieFill, 
                    { 
                      backgroundColor: stats.is_complete ? Colors.success : Colors.primary,
                      transform: [{ rotate: `${(stats.completion_percentage / 100) * 360}deg` }]
                    }
                  ]} 
                />
                <View style={styles.pieCenter}>
                  <Text style={styles.piePercent}>{stats.completion_percentage}%</Text>
                </View>
              </View>
            </View>
            <View style={styles.statsInfo}>
              <View style={styles.statItem}>
                <Ionicons name="checkmark-circle" size={20} color={Colors.success} />
                <Text style={styles.statValue}>{stats.completed_tasks}</Text>
                <Text style={styles.statLabel}>Completed</Text>
              </View>
              <View style={styles.statDivider} />
              <View style={styles.statItem}>
                <Ionicons name="time-outline" size={20} color={Colors.warning} />
                <Text style={styles.statValue}>{stats.pending_tasks}</Text>
                <Text style={styles.statLabel}>Pending</Text>
              </View>
              <View style={styles.statDivider} />
              <View style={styles.statItem}>
                <Ionicons name="list-outline" size={20} color={Colors.textSecondary} />
                <Text style={styles.statValue}>{stats.total_tasks}</Text>
                <Text style={styles.statLabel}>Total</Text>
              </View>
            </View>
            {stats.is_complete && (
              <View style={styles.completeBanner}>
                <Ionicons name="trophy" size={18} color="#FFD700" />
                <Text style={styles.completeBannerText}>All tasks completed! Great job!</Text>
              </View>
            )}
          </View>
        )}

        {/* Filter Tabs */}
        <View style={styles.filterTabs}>
          {(['all', 'pending', 'completed'] as const).map((f) => (
            <TouchableOpacity
              key={f}
              style={[styles.filterTab, filter === f && styles.filterTabActive]}
              onPress={() => setFilter(f)}
            >
              <Text style={[styles.filterTabText, filter === f && styles.filterTabTextActive]}>
                {f.charAt(0).toUpperCase() + f.slice(1)}
                {f === 'pending' && stats ? ` (${stats.pending_tasks})` : ''}
                {f === 'completed' && stats ? ` (${stats.completed_tasks})` : ''}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Tasks List */}
        {tasks.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="clipboard-outline" size={64} color={Colors.textSecondary} />
            <Text style={styles.emptyTitle}>No Daily Tasks</Text>
            <Text style={styles.emptyText}>
              You haven't acknowledged any SOPs with daily checklists yet.
            </Text>
            <TouchableOpacity 
              style={styles.emptyButton}
              onPress={() => router.push('/(tabs)/sops')}
            >
              <Text style={styles.emptyButtonText}>View SOPs</Text>
            </TouchableOpacity>
          </View>
        ) : filteredTasks.length === 0 ? (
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
        ) : (
          Object.entries(groupedTasks).map(([sopCode, group]) => (
            <View key={sopCode} style={styles.sopGroup}>
              <View style={styles.sopHeader}>
                <View style={styles.sopIcon}>
                  <Ionicons name="document-text-outline" size={18} color={Colors.primary} />
                </View>
                <Text style={styles.sopTitle}>{group.sop_title}</Text>
              </View>
              {group.tasks.map((task) => {
                const taskKey = `${task.sop_code}_${task.step_no}`;
                const isToggling = completingTask === taskKey;
                
                return (
                  <TouchableOpacity
                    key={taskKey}
                    style={[styles.taskItem, task.is_completed && styles.taskItemCompleted]}
                    onPress={() => toggleTask(task)}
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
                        {task.step_no}. {task.step_title}
                      </Text>
                      <Text style={styles.taskDescription} numberOfLines={2}>
                        {task.step_description}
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
          ))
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
    width: 100,
    height: 100,
    borderRadius: 50,
    backgroundColor: Colors.border,
    justifyContent: 'center',
    alignItems: 'center',
    overflow: 'hidden',
  },
  pieFill: {
    position: 'absolute',
    width: 100,
    height: 100,
    borderRadius: 50,
  },
  pieCenter: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: Colors.cardBackground,
    justifyContent: 'center',
    alignItems: 'center',
  },
  piePercent: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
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
  filterTabs: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    gap: 8,
    marginBottom: 12,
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
  },
  emptyButton: {
    marginTop: 16,
    paddingVertical: 10,
    paddingHorizontal: 20,
    backgroundColor: Colors.primary,
    borderRadius: 8,
  },
  emptyButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  sopGroup: {
    marginHorizontal: 16,
    marginBottom: 16,
  },
  sopHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
    gap: 8,
  },
  sopIcon: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
  },
  sopTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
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
  taskTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  taskTitleCompleted: {
    textDecorationLine: 'line-through',
    color: Colors.textSecondary,
  },
  taskDescription: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  taskCompletedTime: {
    fontSize: 11,
    color: Colors.success,
    marginTop: 6,
  },
});
