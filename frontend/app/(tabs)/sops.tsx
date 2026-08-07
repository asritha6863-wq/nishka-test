import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface SOP {
  sop_code: string;
  title: string;
  category: string;
  department: string;
  description: string;
  status: string;
  roles_applicable: string[];
  requires_daily_checklist: boolean;
}

interface SOPTask {
  sop_code: string;
  sop_title: string;
  step_no: number;
  title: string;
  description: string;
  is_completed: boolean;
  completed_at: string | null;
}

interface DailyStats {
  total: number;
  completed: number;
  percentage: number;
}

export default function SOPsPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [activeTab, setActiveTab] = useState<'checklist' | 'all'>('checklist');
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [dailyTasks, setDailyTasks] = useState<SOPTask[]>([]);
  const [dailyStats, setDailyStats] = useState<DailyStats | null>(null);
  const [acknowledgments, setAcknowledgments] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [completingTask, setCompletingTask] = useState<string | null>(null);

  const isAdmin = ['hr', 'superadmin', 'coo'].includes(user?.role || '');

  // Owner policy 2026-06 — sales staff (employee role, incl. Customer Relation
  // Executives) don't browse the full SOP library; they SEARCH for what they
  // need (discount, offers, greetings, grooming, etc.).
  const isCRE = /customer relation|\bcre\b/i.test(user?.designation || '');
  const isSearchOnly = !isAdmin && ((user?.role || 'employee') === 'employee' || isCRE);
  const quickSearches = ['Sales', 'Discount', 'Offer', 'Greeting', 'Grooming', 'Customer'];

  const categories = [
    { id: 'all', label: 'All' },
    { id: 'store_operations', label: 'Store Ops' },
    { id: 'sales', label: 'Sales' },
    { id: 'inventory', label: 'Inventory' },
    { id: 'security', label: 'Security' },
    { id: 'finance', label: 'Finance' },
    { id: 'hr', label: 'HR' },
    { id: 'customer_service', label: 'Customer' },
  ];

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const [sopsRes, acksRes, tasksRes] = await Promise.all([
        api.get('/sops'),
        api.get(`/sops/acknowledgments/${user.employee_id}`),
        api.get(`/sops/daily-tasks/${user.employee_id}`)
      ]);

      // Filter SOPs based on role
      const userRole = user?.role || 'employee';
      const filteredSOPs = sopsRes.data.filter((sop: SOP) => {
        if (isAdmin) return true;
        const isActive = sop.status === 'active';
        const isApplicable = sop.roles_applicable?.includes(userRole) || 
                            sop.roles_applicable?.includes('all');
        return isActive && isApplicable;
      });

      setSOPs(filteredSOPs);
      setAcknowledgments(acksRes.data.map((ack: any) => ack.sop_code));
      setDailyTasks(tasksRes.data.tasks || []);
      setDailyStats({
        total: tasksRes.data.total_tasks || 0,
        completed: tasksRes.data.completed_tasks || 0,
        percentage: tasksRes.data.total_tasks > 0 
          ? Math.round((tasksRes.data.completed_tasks / tasksRes.data.total_tasks) * 100)
          : 0
      });
    } catch (error) {
      console.error('Failed to load SOPs data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, user?.role, isAdmin]);

  useEffect(() => {
    if (user?.role) {
      loadData();
    }
  }, [user?.role, loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const toggleTask = async (task: SOPTask) => {
    const taskKey = `${task.sop_code}_${task.step_no}`;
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
      await loadData();
    } catch (error) {
      console.error('Failed to toggle task:', error);
    } finally {
      setCompletingTask(null);
    }
  };

  // Filter SOPs for "All SOPs" tab - hide acknowledged for non-admin
  const filteredSOPs = sops.filter(sop => {
    const matchesSearch = sop.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
                          sop.sop_code.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = selectedCategory === 'all' || sop.category === selectedCategory;
    const isAcknowledged = acknowledgments.includes(sop.sop_code);
    const hideAcknowledged = !isAdmin && isAcknowledged;
    
    return matchesSearch && matchesCategory && !hideAcknowledged;
  });

  // Group daily tasks by SOP
  const groupedTasks = dailyTasks.reduce((acc, task) => {
    if (!acc[task.sop_code]) {
      acc[task.sop_code] = {
        sop_title: task.sop_title,
        tasks: [],
        completed: 0,
        total: 0
      };
    }
    acc[task.sop_code].tasks.push(task);
    acc[task.sop_code].total++;
    if (task.is_completed) acc[task.sop_code].completed++;
    return acc;
  }, {} as Record<string, { sop_title: string; tasks: SOPTask[]; completed: number; total: number }>);

  const formatTime = (dateStr: string | null) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
  };

  const getCategoryLabel = (cat: string) => {
    return categories.find(c => c.id === cat)?.label || cat;
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.headerTop}>
          <Text style={styles.headerTitle}>SOPs</Text>
          {isAdmin && (
            <TouchableOpacity 
              style={styles.createButton}
              onPress={() => router.push('/hr/sop-edit')}
            >
              <Ionicons name="add" size={24} color={Colors.white} />
            </TouchableOpacity>
          )}
        </View>
        
        {/* Sub-tabs */}
        <View style={styles.subTabs}>
          <TouchableOpacity
            style={[styles.subTab, activeTab === 'checklist' && styles.subTabActive]}
            onPress={() => setActiveTab('checklist')}
          >
            <Ionicons 
              name="checkbox-outline" 
              size={18} 
              color={activeTab === 'checklist' ? Colors.primary : Colors.textSecondary} 
            />
            <Text style={[styles.subTabText, activeTab === 'checklist' && styles.subTabTextActive]}>
              Daily Checklist
            </Text>
            {dailyStats && dailyStats.total > 0 && (
              <View style={[
                styles.subTabBadge,
                dailyStats.percentage === 100 && styles.subTabBadgeComplete
              ]}>
                <Text style={styles.subTabBadgeText}>
                  {dailyStats.completed}/{dailyStats.total}
                </Text>
              </View>
            )}
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.subTab, activeTab === 'all' && styles.subTabActive]}
            onPress={() => setActiveTab('all')}
          >
            <Ionicons 
              name="document-text-outline" 
              size={18} 
              color={activeTab === 'all' ? Colors.primary : Colors.textSecondary} 
            />
            <Text style={[styles.subTabText, activeTab === 'all' && styles.subTabTextActive]}>
              All SOPs
            </Text>
            <View style={styles.subTabBadge}>
              <Text style={styles.subTabBadgeText}>{filteredSOPs.length}</Text>
            </View>
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {/* Daily Checklist Tab */}
        {activeTab === 'checklist' && (
          <>
            {/* Stats Card */}
            {dailyStats && dailyStats.total > 0 && (
              <View style={styles.statsCard}>
                <View style={styles.statsHeader}>
                  <View style={[
                    styles.statsCircle,
                    dailyStats.percentage === 100 && styles.statsCircleComplete
                  ]}>
                    <Text style={[
                      styles.statsPercent,
                      dailyStats.percentage === 100 && styles.statsPercentComplete
                    ]}>
                      {dailyStats.percentage}%
                    </Text>
                  </View>
                  <View style={styles.statsInfo}>
                    <Text style={styles.statsTitle}>Today's Progress</Text>
                    <Text style={styles.statsSubtitle}>
                      {dailyStats.completed} of {dailyStats.total} tasks completed
                    </Text>
                    {dailyStats.percentage === 100 && (
                      <View style={styles.completeTag}>
                        <Ionicons name="trophy" size={14} color="#FFD700" />
                        <Text style={styles.completeTagText}>All done!</Text>
                      </View>
                    )}
                  </View>
                </View>
                <View style={styles.progressBar}>
                  <View 
                    style={[
                      styles.progressFill,
                      { 
                        width: `${dailyStats.percentage}%`,
                        backgroundColor: dailyStats.percentage === 100 ? Colors.success : Colors.primary
                      }
                    ]} 
                  />
                </View>
              </View>
            )}

            {/* No Checklist State */}
            {dailyStats?.total === 0 && (
              <View style={styles.emptyState}>
                <Ionicons name="checkbox-outline" size={64} color={Colors.textSecondary} />
                <Text style={styles.emptyTitle}>No Daily Checklist</Text>
                <Text style={styles.emptyText}>
                  You haven't acknowledged any SOPs with daily tasks yet.
                </Text>
                <TouchableOpacity 
                  style={styles.emptyButton}
                  onPress={() => setActiveTab('all')}
                >
                  <Text style={styles.emptyButtonText}>View SOPs</Text>
                </TouchableOpacity>
              </View>
            )}

            {/* Grouped Tasks */}
            {Object.entries(groupedTasks).map(([sopCode, group]) => (
              <View key={sopCode} style={styles.sopGroup}>
                <View style={styles.sopGroupHeader}>
                  <View style={styles.sopGroupInfo}>
                    <Text style={styles.sopGroupTitle}>{group.sop_title}</Text>
                    <Text style={styles.sopGroupProgress}>
                      {group.completed}/{group.total} completed
                    </Text>
                  </View>
                  {group.completed === group.total && (
                    <Ionicons name="checkmark-circle" size={24} color={Colors.success} />
                  )}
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
                          {task.step_no}. {task.title}
                        </Text>
                        <Text style={styles.taskDescription} numberOfLines={2}>
                          {task.description}
                        </Text>
                        {task.is_completed && task.completed_at && (
                          <Text style={styles.taskCompletedTime}>
                            ✓ Completed at {formatTime(task.completed_at)}
                          </Text>
                        )}
                      </View>
                    </TouchableOpacity>
                  );
                })}
              </View>
            ))}
          </>
        )}

        {/* All SOPs Tab */}
        {activeTab === 'all' && (
          <>
            {/* Search */}
            <View style={styles.searchContainer}>
              <Ionicons name="search-outline" size={20} color={Colors.textSecondary} />
              <TextInput
                style={styles.searchInput}
                placeholder={isSearchOnly ? 'Search SOPs (discount, greeting, grooming...)' : 'Search SOPs...'}
                placeholderTextColor={Colors.textSecondary}
                value={searchQuery}
                onChangeText={setSearchQuery}
                testID="sop-search-input"
              />
              {searchQuery ? (
                <TouchableOpacity onPress={() => setSearchQuery('')}>
                  <Ionicons name="close-circle" size={20} color={Colors.textSecondary} />
                </TouchableOpacity>
              ) : null}
            </View>

            {/* Category Filter — hidden for search-only (sales) staff */}
            {!isSearchOnly && (
            <ScrollView 
              horizontal 
              showsHorizontalScrollIndicator={false} 
              style={styles.categoryScroll}
            >
              <View style={styles.categoryList}>
                {categories.map((cat) => (
                  <TouchableOpacity
                    key={cat.id}
                    style={[
                      styles.categoryChip,
                      selectedCategory === cat.id && styles.categoryChipActive
                    ]}
                    onPress={() => setSelectedCategory(cat.id)}
                  >
                    <Text style={[
                      styles.categoryChipText,
                      selectedCategory === cat.id && styles.categoryChipTextActive
                    ]}>
                      {cat.label}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            </ScrollView>
            )}

            {/* SOPs List */}
            <View style={styles.sopsList}>
              {isSearchOnly && !searchQuery.trim() ? (
                <View style={styles.emptyState} testID="sop-search-prompt">
                  <Ionicons name="search" size={48} color={Colors.primary} />
                  <Text style={styles.emptyTitle}>Search the SOP library</Text>
                  <Text style={styles.emptyText}>
                    Type what you need — e.g. discount, offer, greeting, grooming or sales — to find the right SOP.
                  </Text>
                  <View style={styles.quickChipRow}>
                    {quickSearches.map((q) => (
                      <TouchableOpacity
                        key={q}
                        style={styles.quickChip}
                        onPress={() => setSearchQuery(q)}
                        testID={`sop-quick-${q.toLowerCase()}`}
                      >
                        <Ionicons name="search-outline" size={12} color={Colors.primary} />
                        <Text style={styles.quickChipText}>{q}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </View>
              ) : filteredSOPs.length === 0 ? (
                <View style={styles.emptyState}>
                  <Ionicons name="document-text-outline" size={48} color={Colors.textSecondary} />
                  <Text style={styles.emptyText}>No SOPs found</Text>
                </View>
              ) : (
                filteredSOPs.map((sop, idx) => {
                  const isAcknowledged = acknowledgments.includes(sop.sop_code);
                  
                  return (
                    <TouchableOpacity
                      key={`${sop.sop_code}-${idx}`}
                      style={styles.sopCard}
                      onPress={() => router.push(`/sop/${sop.sop_code}`)}
                    >
                      <View style={styles.sopCardHeader}>
                        <View style={[
                          styles.sopStatusDot,
                          { backgroundColor: sop.status === 'active' ? Colors.success : Colors.warning }
                        ]} />
                        <Text style={styles.sopCode}>{sop.sop_code}</Text>
                        {sop.requires_daily_checklist && (
                          <View style={styles.dailyBadge}>
                            <Ionicons name="checkbox-outline" size={12} color={Colors.primary} />
                          </View>
                        )}
                        {isAcknowledged && (
                          <View style={styles.acknowledgedBadge}>
                            <Ionicons name="checkmark-circle" size={14} color={Colors.success} />
                          </View>
                        )}
                      </View>
                      <Text style={styles.sopTitle}>{sop.title}</Text>
                      <Text style={styles.sopDescription} numberOfLines={2}>
                        {sop.description}
                      </Text>
                      <View style={styles.sopMeta}>
                        <View style={styles.sopMetaItem}>
                          <Ionicons name="folder-outline" size={14} color={Colors.textSecondary} />
                          <Text style={styles.sopMetaText}>{getCategoryLabel(sop.category)}</Text>
                        </View>
                        <View style={styles.sopMetaItem}>
                          <Ionicons name="people-outline" size={14} color={Colors.textSecondary} />
                          <Text style={styles.sopMetaText}>
                            {sop.roles_applicable?.join(', ')}
                          </Text>
                        </View>
                      </View>
                    </TouchableOpacity>
                  );
                })
              )}
            </View>
          </>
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
  header: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 12,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  createButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: Colors.primary,
    justifyContent: 'center',
    alignItems: 'center',
  },
  subTabs: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    paddingBottom: 12,
    gap: 8,
  },
  subTab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: Colors.background,
    gap: 6,
  },
  subTabActive: {
    backgroundColor: Colors.primary + '15',
  },
  subTabText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  subTabTextActive: {
    color: Colors.primary,
  },
  subTabBadge: {
    backgroundColor: Colors.textSecondary + '30',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  subTabBadgeComplete: {
    backgroundColor: Colors.success + '30',
  },
  subTabBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  content: {
    flex: 1,
  },
  // Stats Card
  statsCard: {
    margin: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  statsCircle: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 4,
    borderColor: Colors.primary,
    marginRight: 16,
  },
  statsCircleComplete: {
    backgroundColor: Colors.success + '15',
    borderColor: Colors.success,
  },
  statsPercent: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.primary,
  },
  statsPercentComplete: {
    color: Colors.success,
  },
  statsInfo: {
    flex: 1,
  },
  statsTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  statsSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  completeTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 6,
  },
  completeTagText: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.success,
  },
  progressBar: {
    height: 6,
    backgroundColor: Colors.border,
    borderRadius: 3,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: 3,
  },
  // SOP Group
  sopGroup: {
    marginHorizontal: 16,
    marginBottom: 16,
  },
  sopGroupHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.primary + '10',
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: 10,
    marginBottom: 8,
  },
  sopGroupInfo: {
    flex: 1,
  },
  sopGroupTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  sopGroupProgress: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  // Task Items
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
  },
  taskTitleCompleted: {
    textDecorationLine: 'line-through',
    color: Colors.textSecondary,
  },
  taskDescription: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
    lineHeight: 18,
  },
  taskCompletedTime: {
    fontSize: 11,
    color: Colors.success,
    marginTop: 6,
  },
  // Search
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 16,
    marginTop: 16,
    paddingHorizontal: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  searchInput: {
    flex: 1,
    paddingVertical: 12,
    paddingHorizontal: 10,
    color: Colors.textPrimary,
    fontSize: 14,
  },
  // Categories
  categoryScroll: {
    marginTop: 12,
    maxHeight: 44,
  },
  categoryList: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    gap: 8,
  },
  categoryChip: {
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  categoryChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  categoryChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  categoryChipTextActive: {
    color: Colors.white,
  },
  // SOPs List
  sopsList: {
    padding: 16,
  },
  sopCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
    gap: 8,
  },
  sopStatusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  sopCode: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.primary,
  },
  dailyBadge: {
    backgroundColor: Colors.primary + '15',
    padding: 4,
    borderRadius: 4,
  },
  acknowledgedBadge: {
    marginLeft: 'auto',
  },
  sopTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 6,
  },
  sopDescription: {
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 20,
    marginBottom: 12,
  },
  sopMeta: {
    flexDirection: 'row',
    gap: 16,
  },
  sopMetaItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  sopMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  // Empty State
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
  quickChipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: 8,
    marginTop: 18,
  },
  quickChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 20,
    backgroundColor: Colors.primary + '12',
    borderWidth: 1,
    borderColor: Colors.primary + '30',
  },
  quickChipText: {
    fontSize: 13,
    color: Colors.primary,
    fontWeight: '600',
  },
});
