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

interface SOP {
  sop_code: string;
  title: string;
  category: string;
  department: string;
  roles_applicable: string[];
  status: string;
  requires_daily_checklist: boolean;
}

const ROLES = [
  { key: 'employee', label: 'Employee', icon: 'person-outline' },
  { key: 'manager', label: 'Manager', icon: 'briefcase-outline' },
  { key: 'director', label: 'Director', icon: 'business-outline' },
  { key: 'hr', label: 'HR', icon: 'people-outline' },
  { key: 'hod', label: 'HOD', icon: 'git-branch-outline' },
  { key: 'coo', label: 'COO', icon: 'analytics-outline' },
  { key: 'chairman', label: 'Chairman', icon: 'ribbon-outline' },
];

export default function SOPByRolePage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const isAuthLoading = useAuthStore((state) => state.isLoading);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedRole, setSelectedRole] = useState<string>('employee');

  const loadSOPs = useCallback(async () => {
    try {
      const response = await api.get('/sops');
      setSOPs(response.data);
    } catch (error) {
      console.error('Failed to load SOPs:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadSOPs();
  }, [loadSOPs]);

  const onRefresh = () => {
    setRefreshing(true);
    loadSOPs();
  };

  // Filter SOPs for selected role
  const filteredSOPs = sops.filter(sop => 
    (sop.roles_applicable || []).includes(selectedRole) || (sop.roles_applicable || []).includes('all')
  );

  // Group by category
  const sopsByCategory = filteredSOPs.reduce((acc, sop) => {
    const cat = sop.category || 'Other';
    if (!acc[cat]) acc[cat] = [];
    acc[cat].push(sop);
    return acc;
  }, {} as Record<string, SOP[]>);

  const getCategoryLabel = (cat: string) => {
    const labels: Record<string, string> = {
      'store_operations': 'Store Operations',
      'sales': 'Sales',
      'inventory': 'Inventory',
      'security': 'Security',
      'finance': 'Finance',
      'hr': 'HR',
      'customer_service': 'Customer Service',
    };
    return labels[cat] || cat;
  };

  const getCategoryIcon = (cat: string) => {
    const icons: Record<string, string> = {
      'store_operations': 'storefront-outline',
      'sales': 'cash-outline',
      'inventory': 'cube-outline',
      'security': 'shield-checkmark-outline',
      'finance': 'calculator-outline',
      'hr': 'people-outline',
      'customer_service': 'headset-outline',
    };
    return icons[cat] || 'document-text-outline';
  };

  // Check authorization
  if (isAuthLoading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  if (!['hr', 'superadmin', 'coo'].includes(user?.role || '')) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
            <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
          </TouchableOpacity>
          <Text style={styles.headerTitle}>Access Denied</Text>
        </View>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.error} />
          <Text style={styles.accessDeniedText}>
            You don't have permission to view this page.
          </Text>
        </View>
      </SafeAreaView>
    );
  }

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading SOPs...</Text>
        </View>
      </SafeAreaView>
    );
  }

  const selectedRoleInfo = ROLES.find(r => r.key === selectedRole);

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <View style={styles.headerContent}>
          <Text style={styles.headerTitle}>SOPs by Role</Text>
          <Text style={styles.headerSubtitle}>View SOPs assigned to each role</Text>
        </View>
        <TouchableOpacity 
          style={styles.matrixButton}
          onPress={() => router.push('/hr/sop-roles-matrix')}
        >
          <Ionicons name="grid-outline" size={20} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      {/* Role Selector */}
      <View style={styles.roleSelectorContainer}>
        <ScrollView 
          horizontal 
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.roleSelector}
        >
          {ROLES.map((role) => {
            const isSelected = selectedRole === role.key;
            const sopCount = sops.filter(s => 
              s.roles_applicable.includes(role.key) || s.roles_applicable.includes('all')
            ).length;
            
            return (
              <TouchableOpacity
                key={role.key}
                style={[styles.roleChip, isSelected && styles.roleChipActive]}
                onPress={() => setSelectedRole(role.key)}
              >
                <Ionicons 
                  name={role.icon as any} 
                  size={18} 
                  color={isSelected ? Colors.white : Colors.textSecondary} 
                />
                <Text style={[styles.roleChipText, isSelected && styles.roleChipTextActive]}>
                  {role.label}
                </Text>
                <View style={[styles.roleChipBadge, isSelected && styles.roleChipBadgeActive]}>
                  <Text style={[styles.roleChipBadgeText, isSelected && styles.roleChipBadgeTextActive]}>
                    {sopCount}
                  </Text>
                </View>
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      </View>

      {/* Summary Card */}
      <View style={styles.summaryCard}>
        <View style={styles.summaryIcon}>
          <Ionicons 
            name={selectedRoleInfo?.icon as any || 'person-outline'} 
            size={32} 
            color={Colors.primary} 
          />
        </View>
        <View style={styles.summaryContent}>
          <Text style={styles.summaryTitle}>{selectedRoleInfo?.label}</Text>
          <Text style={styles.summarySubtitle}>
            {filteredSOPs.length} SOP{filteredSOPs.length !== 1 ? 's' : ''} assigned
          </Text>
        </View>
        <View style={styles.summaryStats}>
          <View style={styles.statItem}>
            <Text style={styles.statValue}>
              {filteredSOPs.filter(s => s.requires_daily_checklist).length}
            </Text>
            <Text style={styles.statLabel}>Daily</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statItem}>
            <Text style={styles.statValue}>
              {filteredSOPs.filter(s => s.status === 'active').length}
            </Text>
            <Text style={styles.statLabel}>Active</Text>
          </View>
        </View>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {/* Empty State */}
        {filteredSOPs.length === 0 && (
          <View style={styles.emptyState}>
            <Ionicons name="document-text-outline" size={64} color={Colors.textSecondary} />
            <Text style={styles.emptyTitle}>No SOPs Assigned</Text>
            <Text style={styles.emptyText}>
              No SOPs are currently assigned to the {selectedRoleInfo?.label} role.
            </Text>
            <TouchableOpacity 
              style={styles.emptyButton}
              onPress={() => router.push('/hr/sop-roles-matrix')}
            >
              <Text style={styles.emptyButtonText}>Assign SOPs</Text>
            </TouchableOpacity>
          </View>
        )}

        {/* SOPs by Category */}
        {Object.entries(sopsByCategory).map(([category, categorySops]) => (
          <View key={category} style={styles.categorySection}>
            <View style={styles.categoryHeader}>
              <Ionicons 
                name={getCategoryIcon(category) as any} 
                size={20} 
                color={Colors.primary} 
              />
              <Text style={styles.categoryTitle}>{getCategoryLabel(category)}</Text>
              <View style={styles.categoryBadge}>
                <Text style={styles.categoryBadgeText}>{categorySops.length}</Text>
              </View>
            </View>
            
            {categorySops.map((sop) => (
              <TouchableOpacity
                key={sop.sop_code}
                style={styles.sopCard}
                onPress={() => router.push(`/sop/${sop.sop_code}`)}
              >
                <View style={styles.sopCardHeader}>
                  <View style={[
                    styles.statusDot,
                    { backgroundColor: sop.status === 'active' ? Colors.success : Colors.warning }
                  ]} />
                  <Text style={styles.sopCode}>{sop.sop_code}</Text>
                  {sop.requires_daily_checklist && (
                    <View style={styles.dailyBadge}>
                      <Ionicons name="checkbox-outline" size={12} color={Colors.primary} />
                      <Text style={styles.dailyBadgeText}>Daily</Text>
                    </View>
                  )}
                </View>
                <Text style={styles.sopTitle}>{sop.title}</Text>
                <View style={styles.sopMeta}>
                  <Text style={styles.sopMetaText}>
                    {sop.roles_applicable.length} role{sop.roles_applicable.length !== 1 ? 's' : ''}
                  </Text>
                </View>
                <Ionicons 
                  name="chevron-forward" 
                  size={20} 
                  color={Colors.textSecondary}
                  style={styles.sopArrow}
                />
              </TouchableOpacity>
            ))}
          </View>
        ))}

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
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
    marginRight: 8,
  },
  headerContent: {
    flex: 1,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  matrixButton: {
    padding: 8,
    backgroundColor: Colors.primary + '15',
    borderRadius: 8,
  },
  roleSelectorContainer: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  roleSelector: {
    flexDirection: 'row',
    padding: 12,
    gap: 8,
  },
  roleChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 20,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 6,
  },
  roleChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  roleChipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  roleChipTextActive: {
    color: Colors.white,
  },
  roleChipBadge: {
    backgroundColor: Colors.textSecondary + '20',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 10,
  },
  roleChipBadgeActive: {
    backgroundColor: Colors.white + '30',
  },
  roleChipBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  roleChipBadgeTextActive: {
    color: Colors.white,
  },
  summaryCard: {
    flexDirection: 'row',
    alignItems: 'center',
    margin: 16,
    padding: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  summaryIcon: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
  },
  summaryContent: {
    flex: 1,
  },
  summaryTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  summarySubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  summaryStats: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  statItem: {
    alignItems: 'center',
    paddingHorizontal: 12,
  },
  statValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.primary,
  },
  statLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statDivider: {
    width: 1,
    height: 30,
    backgroundColor: Colors.border,
  },
  content: {
    flex: 1,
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
  categorySection: {
    marginBottom: 16,
  },
  categoryHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    backgroundColor: Colors.primary + '08',
    gap: 8,
  },
  categoryTitle: {
    flex: 1,
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  categoryBadge: {
    backgroundColor: Colors.primary + '20',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  categoryBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
  },
  sopCard: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    marginHorizontal: 16,
    marginTop: 8,
    padding: 14,
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    width: '100%',
    gap: 8,
    marginBottom: 6,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  sopCode: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
  },
  dailyBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
    marginLeft: 'auto',
  },
  dailyBadgeText: {
    fontSize: 10,
    fontWeight: '600',
    color: Colors.primary,
  },
  sopTitle: {
    width: '90%',
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  sopMeta: {
    width: '100%',
    marginTop: 6,
  },
  sopMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  sopArrow: {
    position: 'absolute',
    right: 12,
    top: '50%',
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  accessDeniedText: {
    marginTop: 16,
    fontSize: 16,
    color: Colors.textSecondary,
    textAlign: 'center',
  },
});
