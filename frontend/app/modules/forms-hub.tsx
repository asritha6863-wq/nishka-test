import React, { useEffect, useState } from 'react';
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
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

// All possible sub-tabs for Forms Hub
const ALL_FORMS_TABS = [
  { key: 'status', label: 'Status', icon: 'checkmark-circle-outline', perm: ['forms', 'view'] },
  { key: 'all-forms', label: 'All Forms', icon: 'documents-outline', perm: ['forms', 'view'] },
  { key: 'create', label: 'Create', icon: 'add-circle-outline', perm: ['forms', 'add'] },
];

export default function FormsHubPage() {
  const router = useRouter();
  const { user, isLoading: authLoading, hasPermission, setPermissions, permissions } = useAuthStore();
  const [activeTab, setActiveTab] = useState('status');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [permLoaded, setPermLoaded] = useState(false);

  // Load RBAC permissions if not loaded
  useEffect(() => {
    if (user?.employee_id && Object.keys(permissions).length === 0) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {}).finally(() => setPermLoaded(true));
    } else {
      setPermLoaded(true);
    }
  }, [user?.employee_id]);

  // Filter tabs based on RBAC permissions
  const FORMS_TABS = ALL_FORMS_TABS.filter(tab => hasPermission(tab.perm[0], tab.perm[1]));

  const isHR = hasPermission('forms', 'add') || hasPermission('forms', 'update');

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user) {
      loadData();
    }
  }, [authLoading, user]);

  const loadData = async () => {
    try {
      const [formsRes, dashRes] = await Promise.all([
        api.get('/forms'),
        api.get('/dashboard/hr'),
      ]);
      setForms(formsRes.data || []);
      setStats(dashRes.data);
    } catch (error) {
      console.error('Error loading forms data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const renderTabContent = () => {
    switch (activeTab) {
      case 'status':
        return <StatusContent forms={forms} stats={stats} router={router} user={user} />;
      case 'all-forms':
        return <AllFormsContent forms={forms} router={router} />;
      case 'create':
        return <CreateContent router={router} />;
      default:
        return null;
    }
  };

  // Show loading while auth is being hydrated
  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading Forms Hub...'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Don't render anything if user not loaded (will redirect)
  if (!user) {
    return null;
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Forms & Reviews</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Sub-tabs */}
      <View style={styles.tabContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabScroll}>
          {FORMS_TABS.map((tab) => (
            <TouchableOpacity
              key={tab.key}
              style={[styles.tab, activeTab === tab.key && styles.tabActive]}
              onPress={() => setActiveTab(tab.key)}
              data-testid={`forms-tab-${tab.key}`}
            >
              <Ionicons 
                name={tab.icon as any} 
                size={18} 
                color={activeTab === tab.key ? '#fff' : Colors.textSecondary} 
              />
              <Text style={[styles.tabText, activeTab === tab.key && styles.tabTextActive]}>
                {tab.label}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>

      {/* Content */}
      <ScrollView 
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        contentContainerStyle={{ paddingBottom: 100 }}
      >
        {renderTabContent()}
      </ScrollView>
    </SafeAreaView>
  );
}

// ==================== Status Tab ====================
const StatusContent: React.FC<{ forms: any[]; stats: any; router: any; user: any }> = ({ forms, stats, router, user }) => {
  const activeForms = forms.filter(f => f.status === 'published');
  const pendingResponses = forms.filter(f => f.status === 'published' && !f.completed);

  return (
    <View style={styles.tabContent}>
      {/* Stats Summary */}
      <View style={styles.statsRow}>
        <View style={[styles.statBox, { backgroundColor: '#d1fae5' }]}>
          <Ionicons name="checkmark-circle" size={24} color="#059669" />
          <Text style={styles.statNumber}>{stats?.active_forms || activeForms.length}</Text>
          <Text style={styles.statLabel}>Active Forms</Text>
        </View>
        <View style={[styles.statBox, { backgroundColor: '#fef3c7' }]}>
          <Ionicons name="time" size={24} color="#d97706" />
          <Text style={styles.statNumber}>{pendingResponses.length}</Text>
          <Text style={styles.statLabel}>Pending</Text>
        </View>
      </View>

      {/* Active Forms List */}
      <Text style={styles.sectionTitle}>Active Assessment Forms</Text>
      
      {activeForms.length === 0 ? (
        <View style={styles.emptyState}>
          <Ionicons name="document-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No active forms</Text>
        </View>
      ) : (
        activeForms.map((form) => (
          <TouchableOpacity
            key={form.form_id}
            style={styles.formCard}
            onPress={() => router.push(`/hr/form-detail?form_id=${form.form_id}`)}
          >
            <View style={styles.formCardHeader}>
              <View style={[styles.formIcon, { backgroundColor: '#C0436520' }]}>
                <Ionicons name="document-text" size={20} color="#C04365" />
              </View>
              <View style={styles.formInfo}>
                <Text style={styles.formTitle}>{form.title}</Text>
                <Text style={styles.formMeta}>Created: {(() => { try { const d = new Date(form.created_at); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; } catch { return ''; } })()}</Text>
              </View>
            </View>
            <View style={styles.formFooter}>
              <View style={[styles.statusBadge, { backgroundColor: '#d1fae5' }]}>
                <Text style={[styles.statusText, { color: '#059669' }]}>Published</Text>
              </View>
              <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
            </View>
          </TouchableOpacity>
        ))
      )}
    </View>
  );
};

// ==================== All Forms Tab ====================
const AllFormsContent: React.FC<{ forms: any[]; router: any }> = ({ forms, router }) => {
  const [filter, setFilter] = useState('all');
  const statuses = ['all', 'draft', 'published', 'archived'];
  
  const filteredForms = filter === 'all' ? forms : forms.filter(f => f.status === filter);

  return (
    <View style={styles.tabContent}>
      {/* Status Filter */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
        {statuses.map((status) => (
          <TouchableOpacity
            key={status}
            style={[styles.filterChip, filter === status && styles.filterChipActive]}
            onPress={() => setFilter(status)}
          >
            <Text style={[styles.filterChipText, filter === status && styles.filterChipTextActive]}>
              {status === 'all' ? 'All' : status.charAt(0).toUpperCase() + status.slice(1)}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <View style={styles.resultHeader}>
        <Text style={styles.resultCount}>{filteredForms.length} forms</Text>
        <TouchableOpacity onPress={() => router.push('/hr/forms')}>
          <Text style={styles.viewAllLink}>Manage All</Text>
        </TouchableOpacity>
      </View>

      {filteredForms.map((form) => (
        <TouchableOpacity
          key={form.form_id}
          style={styles.formCard}
          onPress={() => router.push(`/hr/form-detail?form_id=${form.form_id}`)}
        >
          <View style={styles.formCardHeader}>
            <View style={[styles.formIcon, { backgroundColor: '#36121B20' }]}>
              <Ionicons name="document-text" size={20} color="#36121B" />
            </View>
            <View style={styles.formInfo}>
              <Text style={styles.formTitle}>{form.title}</Text>
              <Text style={styles.formMeta}>
                {form.categories?.length || 0} categories • {form.total_questions || 0} questions
              </Text>
            </View>
          </View>
          <View style={[
            styles.statusBadge, 
            { 
              backgroundColor: form.status === 'published' ? '#d1fae5' : 
                              form.status === 'draft' ? '#fef3c7' : '#e5e7eb'
            }
          ]}>
            <Text style={[
              styles.statusText, 
              { 
                color: form.status === 'published' ? '#059669' : 
                       form.status === 'draft' ? '#d97706' : '#6b7280'
              }
            ]}>
              {form.status}
            </Text>
          </View>
        </TouchableOpacity>
      ))}
    </View>
  );
};

// ==================== Create Tab ====================
const CreateContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#C0436520' }]}>
          <Ionicons name="create" size={32} color="#C04365" />
        </View>
        <Text style={styles.featureTitle}>Create New Form</Text>
        <Text style={styles.featureDescription}>
          Build a custom performance review form with 9 assessment categories including job knowledge, communication, and more.
        </Text>
        <TouchableOpacity
          style={styles.featureButton}
          onPress={() => router.push('/hr/create-form')}
        >
          <Ionicons name="add-circle-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Create Form</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#3B82F620' }]}>
          <Ionicons name="copy" size={32} color="#3B82F6" />
        </View>
        <Text style={styles.featureTitle}>Use Template</Text>
        <Text style={styles.featureDescription}>
          Start with a pre-built template for common assessment types like quarterly reviews or probation evaluations.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#3B82F6' }]}
          onPress={() => router.push('/hr/form-templates')}
        >
          <Ionicons name="albums-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>View Templates</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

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
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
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
  tabContainer: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tabScroll: {
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  tab: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.background,
    marginRight: 8,
    gap: 6,
  },
  tabActive: {
    backgroundColor: Colors.primary,
  },
  tabText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  tabTextActive: {
    color: '#fff',
  },
  content: {
    flex: 1,
  },
  tabContent: {
    padding: 16,
  },
  statsRow: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 24,
  },
  statBox: {
    flex: 1,
    borderRadius: 12,
    padding: 16,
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
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 12,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 10,
  },
  formIcon: {
    width: 40,
    height: 40,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  formInfo: {
    flex: 1,
  },
  formTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  formMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  formFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  filterScroll: {
    marginBottom: 12,
  },
  filterChip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  filterChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  filterChipTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  resultHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  resultCount: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  viewAllLink: {
    fontSize: 13,
    color: Colors.primary,
    fontWeight: '500',
  },
  featureCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  featureIcon: {
    width: 64,
    height: 64,
    borderRadius: 32,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  featureTitle: {
    fontSize: 17,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  featureDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 16,
  },
  featureButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 10,
    gap: 8,
  },
  featureButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
});
