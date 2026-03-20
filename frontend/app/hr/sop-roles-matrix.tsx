import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Alert,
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
  roles_applicable: string[];
  status: string;
  requires_daily_checklist: boolean;
}

const ROLES = ['employee', 'manager', 'director', 'hr', 'coo', 'hod', 'chairman'];

export default function SOPRolesMatrixPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const isAuthLoading = useAuthStore((state) => state.isLoading);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [updating, setUpdating] = useState<string | null>(null);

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

  const toggleRole = async (sop: SOP, role: string) => {
    const key = `${sop.sop_code}_${role}`;
    setUpdating(key);
    
    const currentRoles = sop.roles_applicable || [];
    const hasRole = currentRoles.includes(role);
    const newRoles = hasRole
      ? currentRoles.filter(r => r !== role)
      : [...currentRoles, role];
    
    try {
      await api.put(`/sops/${sop.sop_code}`, {
        roles_applicable: newRoles
      });
      // Update local state
      setSOPs(prev => prev.map(s => 
        s.sop_code === sop.sop_code 
          ? { ...s, roles_applicable: newRoles }
          : s
      ));
    } catch (error) {
      console.error('Failed to update SOP roles:', error);
      Alert.alert('Error', 'Failed to update SOP roles');
    } finally {
      setUpdating(null);
    }
  };

  const toggleDailyChecklist = async (sop: SOP) => {
    const key = `${sop.sop_code}_daily`;
    setUpdating(key);
    
    try {
      await api.put(`/sops/${sop.sop_code}/toggle-daily-checklist?enable=${!sop.requires_daily_checklist}`);
      setSOPs(prev => prev.map(s => 
        s.sop_code === sop.sop_code 
          ? { ...s, requires_daily_checklist: !sop.requires_daily_checklist }
          : s
      ));
    } catch (error) {
      console.error('Failed to toggle daily checklist:', error);
      Alert.alert('Error', 'Failed to update daily checklist setting');
    } finally {
      setUpdating(null);
    }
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
            You don't have permission to manage SOP roles.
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

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <View style={styles.headerContent}>
          <Text style={styles.headerTitle}>SOP Role Matrix</Text>
          <Text style={styles.headerSubtitle}>Assign SOPs to roles</Text>
        </View>
        <TouchableOpacity 
          style={styles.viewByRoleButton}
          onPress={() => router.push('/hr/sop-by-role')}
        >
          <Ionicons name="people-outline" size={20} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {/* Legend */}
        <View style={styles.legend}>
          <View style={styles.legendItem}>
            <View style={[styles.checkbox, styles.checkboxChecked]}>
              <Ionicons name="checkmark" size={12} color={Colors.white} />
            </View>
            <Text style={styles.legendText}>Assigned</Text>
          </View>
          <View style={styles.legendItem}>
            <View style={styles.checkbox} />
            <Text style={styles.legendText}>Not Assigned</Text>
          </View>
          <View style={styles.legendItem}>
            <Ionicons name="checkbox-outline" size={18} color={Colors.primary} />
            <Text style={styles.legendText}>Daily Checklist</Text>
          </View>
        </View>

        {/* Matrix */}
        <ScrollView horizontal showsHorizontalScrollIndicator={true}>
          <View style={styles.matrix}>
            {/* Header Row */}
            <View style={styles.matrixRow}>
              <View style={styles.sopNameCell}>
                <Text style={styles.headerCellText}>SOP</Text>
              </View>
              <View style={styles.dailyCell}>
                <Text style={styles.headerCellText}>Daily</Text>
              </View>
              {ROLES.map(role => (
                <View key={role} style={styles.roleCell}>
                  <Text style={styles.headerCellText}>
                    {role.charAt(0).toUpperCase() + role.slice(1, 3)}
                  </Text>
                </View>
              ))}
            </View>

            {/* Data Rows */}
            {sops.map((sop) => (
              <View key={sop.sop_code} style={styles.matrixRow}>
                {/* SOP Name */}
                <TouchableOpacity 
                  style={styles.sopNameCell}
                  onPress={() => router.push(`/sop/${sop.sop_code}`)}
                >
                  <Text style={styles.sopCode}>{sop.sop_code}</Text>
                  <Text style={styles.sopTitle} numberOfLines={2}>{sop.title}</Text>
                </TouchableOpacity>

                {/* Daily Checklist Toggle */}
                <TouchableOpacity 
                  style={styles.dailyCell}
                  onPress={() => toggleDailyChecklist(sop)}
                  disabled={updating === `${sop.sop_code}_daily`}
                >
                  {updating === `${sop.sop_code}_daily` ? (
                    <ActivityIndicator size="small" color={Colors.primary} />
                  ) : (
                    <View style={[
                      styles.dailyCheckbox,
                      sop.requires_daily_checklist && styles.dailyCheckboxActive
                    ]}>
                      {sop.requires_daily_checklist && (
                        <Ionicons name="checkbox" size={20} color={Colors.primary} />
                      )}
                    </View>
                  )}
                </TouchableOpacity>

                {/* Role Checkboxes */}
                {ROLES.map(role => {
                  const key = `${sop.sop_code}_${role}`;
                  const hasRole = (sop.roles_applicable || []).includes(role);
                  const isUpdating = updating === key;
                  
                  return (
                    <TouchableOpacity
                      key={role}
                      style={styles.roleCell}
                      onPress={() => toggleRole(sop, role)}
                      disabled={isUpdating}
                    >
                      {isUpdating ? (
                        <ActivityIndicator size="small" color={Colors.primary} />
                      ) : (
                        <View style={[styles.checkbox, hasRole && styles.checkboxChecked]}>
                          {hasRole && <Ionicons name="checkmark" size={14} color={Colors.white} />}
                        </View>
                      )}
                    </TouchableOpacity>
                  );
                })}
              </View>
            ))}
          </View>
        </ScrollView>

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
  viewByRoleButton: {
    padding: 8,
    backgroundColor: Colors.primary + '15',
    borderRadius: 8,
  },
  content: {
    flex: 1,
  },
  legend: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 12,
    gap: 20,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  legendText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  matrix: {
    padding: 8,
  },
  matrixRow: {
    flexDirection: 'row',
    alignItems: 'center',
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  sopNameCell: {
    width: 160,
    padding: 10,
    backgroundColor: Colors.cardBackground,
  },
  sopCode: {
    fontSize: 10,
    fontWeight: '600',
    color: Colors.primary,
  },
  sopTitle: {
    fontSize: 12,
    color: Colors.textPrimary,
    marginTop: 2,
  },
  dailyCell: {
    width: 50,
    height: 50,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: Colors.primary + '08',
  },
  dailyCheckbox: {
    width: 24,
    height: 24,
    justifyContent: 'center',
    alignItems: 'center',
  },
  dailyCheckboxActive: {
    backgroundColor: Colors.primary + '15',
    borderRadius: 4,
  },
  roleCell: {
    width: 50,
    height: 50,
    justifyContent: 'center',
    alignItems: 'center',
  },
  headerCellText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textSecondary,
    textTransform: 'uppercase',
  },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: 4,
    borderWidth: 2,
    borderColor: Colors.border,
    justifyContent: 'center',
    alignItems: 'center',
  },
  checkboxChecked: {
    backgroundColor: Colors.success,
    borderColor: Colors.success,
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
