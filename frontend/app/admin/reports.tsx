import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

export default function AdminReports() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({
    totalUsers: 0,
    totalForms: 0,
    totalResponses: 0,
    pendingReviews: 0,
    completedAssessments: 0,
  });
  const [recentResponses, setRecentResponses] = useState<any[]>([]);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [statsRes, responsesRes] = await Promise.all([
        api.get('/admin/stats'),
        api.get('/responses?limit=20'),
      ]);
      setStats(statsRes.data);
      setRecentResponses(responsesRes.data || []);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const exportData = async (type: string) => {
    try {
      // For now just show an alert - full export would need backend implementation
      alert(`Export ${type} feature coming soon!`);
    } catch (error) {
      alert('Export failed');
    }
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
        <BackButton />
        <Text style={styles.headerTitle}>Reports & Analytics</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.content}>
        {/* Stats Overview */}
        <Text style={styles.sectionTitle}>Overview</Text>
        <View style={styles.statsGrid}>
          <View style={[styles.statCard, { backgroundColor: '#E3F2FD' }]}>
            <Ionicons name="people-outline" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalUsers}</Text>
            <Text style={styles.statLabel}>Total Users</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#E8F5E9' }]}>
            <Ionicons name="document-outline" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalForms}</Text>
            <Text style={styles.statLabel}>Forms</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#FFF3E0' }]}>
            <Ionicons name="clipboard-outline" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalResponses}</Text>
            <Text style={styles.statLabel}>Responses</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#F3E5F5' }]}>
            <Text style={{ fontSize: 24 }}>⏰</Text>
            <Text style={styles.statNumber}>{stats.pendingApprovals || 0}</Text>
            <Text style={styles.statLabel}>Pending</Text>
          </View>
        </View>

        {/* Export Options */}
        <Text style={styles.sectionTitle}>Export Data</Text>
        <View style={styles.exportSection}>
          <TouchableOpacity 
            style={styles.exportButton}
            onPress={() => exportData('users')}
          >
            <Ionicons name="people-outline" size={24} color={Colors.textPrimary} />
            <View style={styles.exportButtonText}>
              <Text style={styles.exportTitle}>Export Users</Text>
              <Text style={styles.exportDesc}>Download all user data as CSV</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>⬇️</Text>
          </TouchableOpacity>

          <TouchableOpacity 
            style={styles.exportButton}
            onPress={() => exportData('forms')}
          >
            <Ionicons name="document-outline" size={24} color={Colors.textPrimary} />
            <View style={styles.exportButtonText}>
              <Text style={styles.exportTitle}>Export Forms</Text>
              <Text style={styles.exportDesc}>Download all forms and questions</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>⬇️</Text>
          </TouchableOpacity>

          <TouchableOpacity 
            style={styles.exportButton}
            onPress={() => exportData('responses')}
          >
            <Ionicons name="clipboard-outline" size={24} color={Colors.textPrimary} />
            <View style={styles.exportButtonText}>
              <Text style={styles.exportTitle}>Export Responses</Text>
              <Text style={styles.exportDesc}>Download all assessment responses</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>⬇️</Text>
          </TouchableOpacity>

          <TouchableOpacity 
            style={styles.exportButton}
            onPress={() => exportData('scores')}
          >
            <Ionicons name="trending-up-outline" size={24} color={Colors.textPrimary} />
            <View style={styles.exportButtonText}>
              <Text style={styles.exportTitle}>Export Scores</Text>
              <Text style={styles.exportDesc}>Download performance scores</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>⬇️</Text>
          </TouchableOpacity>
        </View>

        {/* Quick Stats by Role */}
        <Text style={styles.sectionTitle}>Users by Role</Text>
        <View style={styles.roleStats}>
          {[
            { role: 'Employee', icon: 'person', color: '#8BC34A' },
            { role: 'Manager', icon: 'briefcase', color: '#4CAF50' },
            { role: 'Director', icon: 'business', color: '#009688' },
            { role: 'HR', icon: 'people', color: '#2196F3' },
            { role: 'HOD', icon: 'ribbon', color: '#00BCD4' },
            { role: 'COO', icon: 'star', color: '#673AB7' },
          ].map((item) => (
            <View key={item.role} style={styles.roleStatItem}>
              <Text style={{ fontSize: 20, color: item.color }}>•</Text>
              <Text style={styles.roleStatLabel}>{item.role}</Text>
            </View>
          ))}
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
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
    alignItems: 'center',
    justifyContent: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.white,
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
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
    marginTop: 8,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 24,
  },
  statCard: {
    flex: 1,
    minWidth: 140,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  statNumber: {
    fontSize: 28,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 8,
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  exportSection: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    marginBottom: 24,
    ...Platform.select({
      web: {
        boxShadow: '0 2px 4px rgba(0,0,0,0.08)',
      },
    }),
  },
  exportButton: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  exportButtonText: {
    flex: 1,
    marginLeft: 12,
  },
  exportTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  exportDesc: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  roleStats: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    backgroundColor: Colors.white,
    padding: 16,
    borderRadius: 12,
  },
  roleStatItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderRadius: 8,
  },
  roleStatLabel: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
});
