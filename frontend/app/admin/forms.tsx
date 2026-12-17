import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Platform,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface Form {
  form_id: string;
  title: string;
  description?: string;
  status: string;
  created_at: string;
  created_by?: string;
}

export default function AdminForms() {
  const router = useRouter();
  const [forms, setForms] = useState<Form[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedStatus, setSelectedStatus] = useState<string | null>(null);

  useEffect(() => {
    loadForms();
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadForms();
    }, [])
  );

  const loadForms = async () => {
    try {
      const response = await api.get('/forms');
      setForms(response.data);
    } catch (error) {
      console.error('Error loading forms:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'draft': return '#9E9E9E';
      case 'pending_approval': return '#FF9800';
      case 'approved': return '#2196F3';
      case 'published': return '#4CAF50';
      case 'rejected': return '#F44336';
      default: return Colors.textSecondary;
    }
  };

  const handleDelete = async (formId: string) => {
    if (Platform.OS === 'web') {
      if (!window.confirm('Are you sure you want to delete this form?')) {
        return;
      }
    }
    try {
      await api.delete(`/forms/${formId}`);
      loadForms();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deleting form');
    }
  };

  const filteredForms = selectedStatus
    ? forms.filter((f) => f.status === selectedStatus)
    : forms;

  const statuses = ['draft', 'pending_approval', 'approved', 'published', 'rejected'];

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
      {/* Header */}
      <TopBar compact title="Form Management" right={<HeaderActions><TouchableOpacity 
          onPress={() => router.push('/hr/create-form')} 
          style={styles.addButton}
        >
          <Ionicons name="add" size={24} color={Colors.white} />
        </TouchableOpacity></HeaderActions>} />

      {/* Status Filter */}
      <View style={styles.filterContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <TouchableOpacity
            style={[styles.filterChip, !selectedStatus && styles.filterChipActive]}
            onPress={() => setSelectedStatus(null)}
          >
            <Text style={[styles.filterChipText, !selectedStatus && styles.filterChipTextActive]}>
              All ({forms.length})
            </Text>
          </TouchableOpacity>
          {statuses.map((status) => (
            <TouchableOpacity
              key={status}
              style={[
                styles.filterChip,
                selectedStatus === status && styles.filterChipActive,
                { borderColor: getStatusColor(status) },
              ]}
              onPress={() => setSelectedStatus(selectedStatus === status ? null : status)}
            >
              <Text
                style={[
                  styles.filterChipText,
                  selectedStatus === status && styles.filterChipTextActive,
                  { color: selectedStatus === status ? Colors.white : getStatusColor(status) },
                ]}
              >
                {status.replace('_', ' ').charAt(0).toUpperCase() + status.replace('_', ' ').slice(1)} (
                {forms.filter((f) => f.status === status).length})
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>

      {/* Forms List */}
      <ScrollView
        style={styles.formsList}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); loadForms(); }} />
        }
      >
        {filteredForms.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="document-outline" size={24} color={Colors.textSecondary} />
            <Text style={styles.emptyStateText}>No forms found</Text>
            <TouchableOpacity 
              style={styles.createButton}
              onPress={() => router.push('/hr/create-form')}
            >
              <Ionicons name="add" size={20} color={Colors.white} />
              <Text style={styles.createButtonText}>Create New Form</Text>
            </TouchableOpacity>
          </View>
        ) : (
          filteredForms.map((form) => (
            <View key={form.form_id} style={styles.formCard}>
              <View style={styles.formHeader}>
                <View style={styles.formTitleContainer}>
                  <Text style={styles.formTitle}>{form.title}</Text>
                  <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) }]}>
                    <Text style={styles.statusText}>
                      {form.status.replace('_', ' ').toUpperCase()}
                    </Text>
                  </View>
                </View>
                <View style={styles.formActions}>
                  <TouchableOpacity 
                    style={styles.actionButton}
                    onPress={() => router.push(`/hr/edit-form?form_id=${form.form_id}`)}
                  >
                    <Ionicons name="pencil-outline" size={18} color={Colors.textPrimary} />
                  </TouchableOpacity>
                  <TouchableOpacity 
                    style={[styles.actionButton, { backgroundColor: '#FFEBEE' }]}
                    onPress={() => handleDelete(form.form_id)}
                  >
                    <Ionicons name="trash-outline" size={18} color={Colors.error} />
                  </TouchableOpacity>
                </View>
              </View>
              {form.description && (
                <Text style={styles.formDescription}>{form.description}</Text>
              )}
              <View style={styles.formMeta}>
                <Text style={styles.formMetaText}>
                  Created: {(() => { const d = new Date(form.created_at); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; })()}
                </Text>
                {form.created_by && (
                  <Text style={styles.formMetaText}>By: {form.created_by}</Text>
                )}
              </View>
              
              {/* Quick Actions based on status */}
              <View style={styles.quickActions}>
                {form.status === 'draft' && (
                  <TouchableOpacity 
                    style={[styles.quickActionBtn, { backgroundColor: '#FF9800' }]}
                    onPress={async () => {
                      try {
                        await api.post(`/forms/${form.form_id}/submit-for-approval`);
                        loadForms();
                      } catch (e) { alert('Error'); }
                    }}
                  >
                    <Text style={styles.quickActionText}>Submit for Approval</Text>
                  </TouchableOpacity>
                )}
                {form.status === 'approved' && (
                  <TouchableOpacity 
                    style={[styles.quickActionBtn, { backgroundColor: '#4CAF50' }]}
                    onPress={() => router.push(`/hr/publish-form?form_id=${form.form_id}`)}
                  >
                    <Text style={styles.quickActionText}>Publish Form</Text>
                  </TouchableOpacity>
                )}
              </View>
            </View>
          ))
        )}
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
  addButton: {
    backgroundColor: Colors.primary,
    padding: 8,
    borderRadius: 8,
  },
  filterContainer: {
    padding: 16,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  filterChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  filterChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterChipText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  filterChipTextActive: {
    color: Colors.white,
  },
  formsList: {
    flex: 1,
    padding: 16,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 60,
  },
  emptyStateText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 12,
    marginBottom: 20,
  },
  createButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.primary,
    paddingVertical: 12,
    paddingHorizontal: 20,
    borderRadius: 8,
  },
  createButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  formCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    ...Platform.select({
      web: {
        boxShadow: '0 2px 4px rgba(0,0,0,0.08)',
      },
      default: {
        elevation: 2,
      },
    }),
  },
  formHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
  },
  formTitleContainer: {
    flex: 1,
  },
  formTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 4,
    alignSelf: 'flex-start',
  },
  statusText: {
    fontSize: 10,
    fontWeight: '600',
    color: Colors.white,
  },
  formActions: {
    flexDirection: 'row',
    gap: 8,
  },
  actionButton: {
    padding: 8,
    backgroundColor: '#E3F2FD',
    borderRadius: 8,
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
  formMeta: {
    flexDirection: 'row',
    gap: 16,
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  formMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  quickActions: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 12,
  },
  quickActionBtn: {
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 6,
  },
  quickActionText: {
    color: Colors.white,
    fontSize: 12,
    fontWeight: '600',
  },
});
