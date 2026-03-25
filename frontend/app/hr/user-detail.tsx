import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  SafeAreaView,
} from 'react-native';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';

interface UserDetails {
  employee_id: string;
  name: string;
  first_name?: string;
  middle_name?: string;
  last_name?: string;
  email: string;
  work_email?: string;
  mobile_number?: string;
  role: string;
  designation?: string;
  department?: string;
  branch_id?: string;
  date_of_joining?: string;
  date_of_birth?: string;
  gender?: string;
  nationality?: string;
  status?: string;
  // Document info
  passport_number?: string;
  passport_expiry?: string;
  emirates_id?: string;
  emirates_id_expiry?: string;
  visa_number?: string;
  visa_expiry?: string;
  // Salary info
  basic_salary?: number;
  gross_salary?: number;
}

export default function UserDetailPage() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const employeeId = params.employee_id as string;
  const { user } = useAuthStore();
  const [loading, setLoading] = useState(true);
  const [userDetails, setUserDetails] = useState<UserDetails | null>(null);

  const loadUserDetails = useCallback(async () => {
    if (!employeeId) {
      setLoading(false);
      return;
    }
    
    try {
      // Try full profile first, fall back to basic user
      try {
        const response = await api.get(`/employees/${employeeId}/full`);
        setUserDetails(response.data);
      } catch {
        const response = await api.get(`/users/${employeeId}`);
        setUserDetails(response.data);
      }
    } catch (error) {
      console.error('Failed to load user details:', error);
      Alert.alert('Error', 'Failed to load user details');
    } finally {
      setLoading(false);
    }
  }, [employeeId]);

  useEffect(() => {
    loadUserDetails();
  }, [loadUserDetails]);

  const canEditUser = ['hr', 'superadmin', 'coo', 'chairman'].includes(user?.role || '');

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return '-';
    try {
      const date = new Date(dateStr);
      if (isNaN(date.getTime())) return dateStr;
      const day = date.getDate().toString().padStart(2, '0');
      const month = (date.getMonth() + 1).toString().padStart(2, '0');
      const year = date.getFullYear();
      return `${day}/${month}/${year}`;
    } catch {
      return dateStr;
    }
  };

  const getExpiryStatus = (dateStr?: string) => {
    if (!dateStr) return null;
    try {
      const expiry = new Date(dateStr);
      const today = new Date();
      const daysUntil = Math.ceil((expiry.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
      if (daysUntil < 0) return { status: 'expired', color: Colors.error, text: 'Expired' };
      if (daysUntil <= 30) return { status: 'critical', color: Colors.error, text: `${daysUntil} days` };
      if (daysUntil <= 60) return { status: 'warning', color: Colors.warning, text: `${daysUntil} days` };
      return { status: 'ok', color: Colors.success, text: `${daysUntil} days` };
    } catch {
      return null;
    }
  };

  const renderSection = (title: string, icon: string, children: React.ReactNode) => (
    <View style={styles.section}>
      <View style={styles.sectionHeader}>
        <Ionicons name={icon as any} size={20} color={Colors.primary} />
        <Text style={styles.sectionTitle}>{title}</Text>
      </View>
      {children}
    </View>
  );

  const renderField = (label: string, value?: string | number, badge?: { color: string; text: string }) => (
    <View style={styles.field}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <View style={styles.fieldValueRow}>
        <Text style={styles.fieldValue}>{value || '-'}</Text>
        {badge && (
          <View style={[styles.badge, { backgroundColor: badge.color + '20' }]}>
            <Text style={[styles.badgeText, { color: badge.color }]}>{badge.text}</Text>
          </View>
        )}
      </View>
    </View>
  );

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 50 }} />
      </SafeAreaView>
    );
  }

  if (!userDetails) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
            <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
          </TouchableOpacity>
          <Text style={styles.headerTitle}>User Not Found</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.emptyState}>
          <Ionicons name="person-outline" size={64} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>User not found</Text>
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
        <Text style={styles.headerTitle}>Employee Profile</Text>
        {canEditUser && (
          <TouchableOpacity 
            onPress={() => router.push(`/hr/create-user?employee_id=${employeeId}&edit=true`)}
            style={styles.editButton}
          >
            <Ionicons name="create-outline" size={24} color={Colors.primary} />
          </TouchableOpacity>
        )}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Profile Card */}
        <View style={styles.profileCard}>
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>
              {(userDetails.first_name || userDetails.name || '?')[0].toUpperCase()}
              {(userDetails.last_name || '')[0]?.toUpperCase() || ''}
            </Text>
          </View>
          <Text style={styles.profileName}>{userDetails.name}</Text>
          <Text style={styles.profileRole}>{userDetails.designation || userDetails.role}</Text>
          <Text style={styles.profileId}>{userDetails.employee_id}</Text>
          <View style={[styles.statusBadge, { 
            backgroundColor: userDetails.status === 'active' ? Colors.success + '20' : Colors.error + '20' 
          }]}>
            <Text style={[styles.statusText, { 
              color: userDetails.status === 'active' ? Colors.success : Colors.error 
            }]}>
              {userDetails.status || 'Active'}
            </Text>
          </View>
        </View>

        {/* Personal Information */}
        {renderSection('Personal Information', 'person-outline', (
          <>
            {renderField('Full Name', userDetails.name)}
            {renderField('Email', userDetails.work_email || userDetails.email)}
            {renderField('Mobile', userDetails.mobile_number)}
            {renderField('Date of Birth', formatDate(userDetails.date_of_birth))}
            {renderField('Gender', userDetails.gender)}
            {renderField('Nationality', userDetails.nationality)}
          </>
        ))}

        {/* Employment Information */}
        {renderSection('Employment Details', 'briefcase-outline', (
          <>
            {renderField('Employee ID', userDetails.employee_id)}
            {renderField('Role', userDetails.role)}
            {renderField('Designation', userDetails.designation)}
            {renderField('Department', userDetails.department)}
            {renderField('Branch', userDetails.branch_id)}
            {renderField('Joining Date', formatDate(userDetails.date_of_joining))}
          </>
        ))}

        {/* Document Information */}
        {renderSection('Documents', 'document-outline', (
          <>
            {renderField('Passport Number', userDetails.passport_number)}
            {renderField('Passport Expiry', formatDate(userDetails.passport_expiry), 
              getExpiryStatus(userDetails.passport_expiry) || undefined)}
            {renderField('Emirates ID', userDetails.emirates_id)}
            {renderField('Emirates ID Expiry', formatDate(userDetails.emirates_id_expiry),
              getExpiryStatus(userDetails.emirates_id_expiry) || undefined)}
            {renderField('Visa Number', userDetails.visa_number)}
            {renderField('Visa Expiry', formatDate(userDetails.visa_expiry),
              getExpiryStatus(userDetails.visa_expiry) || undefined)}
          </>
        ))}

        {/* Salary Information - Only for HR */}
        {canEditUser && (userDetails.basic_salary || userDetails.gross_salary) && 
          renderSection('Salary Information', 'cash-outline', (
            <>
              {renderField('Basic Salary', userDetails.basic_salary ? `${userDetails.basic_salary.toLocaleString()} AED` : '-')}
              {renderField('Gross Salary', userDetails.gross_salary ? `${userDetails.gross_salary.toLocaleString()} AED` : '-')}
            </>
          ))
        }

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  editButton: {
    padding: 8,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  profileCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  avatar: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  avatarText: {
    fontSize: 28,
    fontWeight: '700',
    color: '#fff',
  },
  profileName: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  profileRole: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  profileId: {
    fontSize: 13,
    color: Colors.textDisabled,
    marginBottom: 12,
  },
  statusBadge: {
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  section: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 16,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  field: {
    marginBottom: 12,
  },
  fieldLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  fieldValueRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  fieldValue: {
    fontSize: 15,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '600',
  },
  emptyState: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
  },
});
