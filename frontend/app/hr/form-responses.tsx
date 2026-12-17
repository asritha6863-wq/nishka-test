import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  Linking,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api, formAPI, authedUrl } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { RouteHistory } from '../../components/forms/RouteHistory';
import { SendBackSheet } from '../../components/forms/SendBackSheet';
import { showAlert } from '../../utils/dialog';
import { DownloadOnly } from '../../components/DownloadOnly';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface ResponseData {
  response_id?: string;
  employee_id: string;
  employee_name: string;
  status: string;
  submitted_at: string;
  score: number;
  max_score: number;
  route?: any;
  returned_comment?: string;
}

export default function FormResponsesPage() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const { form_id } = params;
  const { user, isLoading: authLoading } = useAuthStore();

  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<any>(null);
  const [responses, setResponses] = useState<ResponseData[]>([]);
  const [stats, setStats] = useState({
    total_assigned: 0,
    submitted: 0,
    pending: 0,
    approved: 0,
  });
  // pt.482/483 — HR send-back of one or many submissions
  const [sendBack, setSendBack] = useState<{ ids: string[]; label: string } | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const canSendBack = ['hr', 'superadmin', 'coo', 'chairman'].includes(user?.role || '') || user?.employee_id === '007';

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user && form_id) {
      loadData();
    }
  }, [authLoading, user, form_id]);

  const loadData = async () => {
    try {
      // Load form details
      const formRes = await formAPI.getForm(form_id as string);
      setForm(formRes.data);
      
      // Get total employees who should fill this form (retail employees)
      const usersRes = await api.get('/users');
      const allUsers = usersRes.data || [];
      // Filter employees who should fill forms (role = employee or matching form target)
      const targetEmployees = allUsers.filter((u: any) => 
        u.role === 'employee' && u.is_active !== false
      );
      const totalAssigned = targetEmployees.length;

      // Load submissions/responses for this form
      const responsesRes = await api.get(`/responses/form/${form_id}`);
      const submissionsData = responsesRes.data || [];
      
      // Calculate stats - include all pending statuses
      const pendingStatuses = ['pending', 'draft', 'pending_manager_review', 'pending_director_review', 'pending_coo_review', 'pending_chairman_review'];
      const submitted = submissionsData.filter((r: any) => ['submitted', 'completed'].includes(r.status?.toLowerCase())).length;
      const pending = submissionsData.filter((r: any) => pendingStatuses.includes(r.status?.toLowerCase())).length;
      const approved = submissionsData.filter((r: any) => r.status?.toLowerCase() === 'approved').length;
      
      setStats({
        total_assigned: totalAssigned,
        submitted: submissionsData.length, // Total who actually submitted
        pending,
        approved,
      });

      setResponses(submissionsData);
    } catch (error) {
      console.error('Error loading form responses:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadExcel = async () => {
    try {
      // Use the API base URL from environment
      const baseUrl = api.defaults.baseURL || process.env.REACT_APP_BACKEND_URL || '';
      const downloadUrl = authedUrl(`${baseUrl}/reports/download-submissions/${form_id}`);
      
      if (Platform.OS === 'web') {
        window.open(downloadUrl, '_blank');
      } else {
        await Linking.openURL(downloadUrl);
      }
    } catch (error) {
      console.error('Download error:', error);
      Alert.alert('Error', 'Failed to download Excel report');
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'submitted':
      case 'completed':
        return '#10B981';
      case 'pending':
      case 'draft':
        return '#F59E0B';
      case 'approved':
        return '#3B82F6';
      case 'rejected':
        return '#EF4444';
      default:
        return Colors.textSecondary;
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'submitted':
      case 'completed':
        return 'checkmark-circle';
      case 'pending':
      case 'draft':
        return 'time';
      case 'approved':
        return 'ribbon';
      case 'rejected':
        return 'close-circle';
      default:
        return 'ellipse';
    }
  };

  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading responses...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user) return null;

  return (
    <SafeAreaView style={styles.container} data-testid="form-responses-page">
      {/* Header */}
      <TopBar compact title="Form Responses" right={<HeaderActions><DownloadOnly><TouchableOpacity onPress={handleDownloadExcel} style={styles.downloadButton}>
          <Ionicons name="download-outline" size={22} color={Colors.primary} />
        </TouchableOpacity></DownloadOnly></HeaderActions>} />

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Form Info */}
        {form && (
          <View style={styles.formInfoCard}>
            <Text style={styles.formTitle}>{form.title}</Text>
            <Text style={styles.formDescription}>{form.description}</Text>
            <View style={styles.formMeta}>
              <View style={styles.metaItem}>
                <Ionicons name="document-text-outline" size={16} color={Colors.textSecondary} />
                <Text style={styles.metaText}>{form.form_type}</Text>
              </View>
              <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) + '20' }]}>
                <Text style={[styles.statusText, { color: getStatusColor(form.status) }]}>
                  {form.status?.toUpperCase()}
                </Text>
              </View>
            </View>
          </View>
        )}

        {/* Stats Grid */}
        <View style={styles.statsGrid}>
          <View style={[styles.statCard, { backgroundColor: '#E0E7FF' }]}>
            <Text style={[styles.statValue, { color: '#4F46E5' }]}>{stats.total_assigned}</Text>
            <Text style={styles.statLabel}>Total Assigned</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#FEF3C7' }]}>
            <Text style={[styles.statValue, { color: '#F59E0B' }]}>{stats.pending}</Text>
            <Text style={styles.statLabel}>Pending</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#D1FAE5' }]}>
            <Text style={[styles.statValue, { color: '#10B981' }]}>{stats.submitted}</Text>
            <Text style={styles.statLabel}>Submitted</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#DBEAFE' }]}>
            <Text style={[styles.statValue, { color: '#3B82F6' }]}>{stats.approved}</Text>
            <Text style={styles.statLabel}>Approved</Text>
          </View>
        </View>

        {/* Download Excel Button */}
        <DownloadOnly><TouchableOpacity style={styles.downloadBtn} onPress={handleDownloadExcel}>
          <Ionicons name="document-outline" size={20} color="#fff" />
          <Text style={styles.downloadBtnText}>Download Excel Report</Text>
        </TouchableOpacity></DownloadOnly>

        {/* Responses List */}
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
          <Text style={styles.sectionTitle}>Individual Responses ({responses.length})</Text>
          {canSendBack && responses.some((r: any) => r.status !== 'returned') && (
            <TouchableOpacity onPress={() => { setSelecting(!selecting); setPicked([]); }} testID="responses-select-toggle"
              style={{ flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: selecting ? '#FFFBEB' : Colors.cardBackground, borderWidth: 1, borderColor: selecting ? '#FCD34D' : Colors.border }}>
              <Ionicons name={selecting ? 'close' : 'checkbox-outline'} size={14} color={selecting ? '#92400E' : Colors.primary} />
              <Text style={{ fontSize: 12, fontWeight: '600', color: selecting ? '#92400E' : Colors.primary }}>{selecting ? 'Cancel' : 'Select'}</Text>
            </TouchableOpacity>
          )}
        </View>
        {selecting && (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 8 }} testID="responses-bulk-bar">
            <TouchableOpacity onPress={() => { const all = responses.filter((r: any) => r.status !== 'returned' && r.response_id).map((r: any) => r.response_id); setPicked(picked.length === all.length ? [] : all); }} testID="responses-select-all">
              <Text style={{ fontSize: 12, color: Colors.primary, fontWeight: '600' }}>{picked.length === responses.filter((r: any) => r.status !== 'returned').length ? 'Clear all' : 'Select all'}</Text>
            </TouchableOpacity>
            <Text style={{ fontSize: 12, color: Colors.textSecondary, flex: 1 }}>{picked.length} selected</Text>
            <TouchableOpacity disabled={!picked.length} onPress={() => setSendBack({ ids: picked, label: picked.length === 1 ? (responses.find((r: any) => r.response_id === picked[0])?.employee_name || '1 person') : `${picked.length} people` })} testID="responses-bulk-send-back"
              style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8, backgroundColor: picked.length ? '#B45309' : Colors.border }}>
              <Ionicons name="arrow-undo-outline" size={14} color="#fff" />
              <Text style={{ fontSize: 12, color: '#fff', fontWeight: '700' }}>Send {picked.length || ''} back</Text>
            </TouchableOpacity>
          </View>
        )}
        
        {responses.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No responses yet</Text>
            <Text style={styles.emptySubtext}>Responses will appear here once employees submit the form</Text>
          </View>
        ) : (
          responses.map((response: any, index) => (
            <View
              key={response.response_id || index}
              style={[styles.responseCard, selecting && picked.includes(response.response_id) && { borderColor: '#F59E0B', backgroundColor: '#FFFBEB' }]}
            >
              {selecting && (
                <TouchableOpacity disabled={response.status === 'returned' || !response.response_id} onPress={() => setPicked(picked.includes(response.response_id) ? picked.filter((x) => x !== response.response_id) : [...picked, response.response_id])}
                  style={{ marginRight: 10 }} testID={`response-pick-${response.response_id}`}>
                  <Ionicons name={picked.includes(response.response_id) ? 'checkbox' : 'square-outline'} size={22} color={response.status === 'returned' ? Colors.border : '#B45309'} />
                </TouchableOpacity>
              )}
              <View style={{ flex: 1 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center' }}>
              <View style={styles.responseIcon}>
                <Ionicons name={getStatusIcon(response.status)} size={20} color={getStatusColor(response.status)} />
              </View>
              <View style={styles.responseContent}>
                <Text style={styles.responseName}>{response.employee_name || response.employee_id}</Text>
                <Text style={styles.responseSubtext}>
                  {response.branch_id || ''} • Score: {response.score || 0}/{response.max_score || 100}
                </Text>
                <Text style={[styles.responseSubtext, { fontSize: 10 }]}>
                  {response.submitted_at ? `Submitted: ${(() => { const d = new Date(response.submitted_at); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; })()}` : 'Not submitted'}
                </Text>
              </View>
              <View style={[styles.statusBadge, { backgroundColor: getStatusColor(response.status) + '20' }]}>
                <Text style={[styles.statusText, { color: getStatusColor(response.status), fontSize: 10 }]}>
                  {response.status?.replace(/_/g, ' ').toUpperCase()}
                </Text>
              </View>
              </View>
              {canSendBack && !selecting && response.status !== 'returned' && (
                <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', marginTop: 8, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D' }}
                  onPress={() => setSendBack({ ids: [response.response_id], label: response.employee_name || response.employee_id })} testID={`send-back-${response.response_id}`}>
                  <Ionicons name="arrow-undo-outline" size={14} color="#B45309" />
                  <Text style={{ fontSize: 12, color: '#92400E', fontWeight: '600' }}>Send back for re-editing</Text>
                </TouchableOpacity>
              )}
              {response.status === 'returned' && !!response.returned_comment && (
                <Text style={{ fontSize: 11, color: '#92400E', marginTop: 6, fontStyle: 'italic' }}>With employee: “{response.returned_comment}”</Text>
              )}
              {!!response.route && <RouteHistory responseId={response.response_id} collapsible />}
              </View>
            </View>
          ))
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
      {sendBack && (
        <SendBackSheet responseIds={sendBack.ids} label={sendBack.label} formTitle={form?.title} actorId={user?.employee_id}
          onClose={() => setSendBack(null)} onDone={(res) => {
            setSendBack(null); setSelecting(false); setPicked([]);
            if (res?.sent_back !== undefined) {
              const skipped = (res.skipped_items || []).map((s: any) => `${s.employee_id || s.response_id}: ${s.reason}`).join('\n');
              showAlert(`${res.sent_back} sent back`, skipped ? `Skipped ${res.skipped}:\n${skipped}` : 'Each person got a WhatsApp and an in-app notice.');
            }
            loadData();
          }} />
      )}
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
  downloadButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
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
  content: {
    flex: 1,
    padding: 16,
  },
  formInfoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  formMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  metaItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  metaText: {
    fontSize: 13,
    color: Colors.textSecondary,
    textTransform: 'capitalize',
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 16,
  },
  statCard: {
    flex: 1,
    minWidth: '45%',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  statValue: {
    fontSize: 28,
    fontWeight: '700',
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  downloadBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#10B981',
    paddingVertical: 14,
    borderRadius: 10,
    marginBottom: 20,
    gap: 8,
  },
  downloadBtnText: {
    color: '#fff',
    fontSize: 15,
    fontWeight: '600',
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
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 12,
  },
  emptySubtext: {
    fontSize: 13,
    color: Colors.textDisabled,
    marginTop: 4,
    textAlign: 'center',
  },
  responseCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 14,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  responseIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.background,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  responseContent: {
    flex: 1,
  },
  responseName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  responseSubtext: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
});
