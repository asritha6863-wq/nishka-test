import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Linking, ScrollView, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { formatDateDDMMYYYY, formatDateTimeDDMMYYYY } from '../../utils/dateFormat';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

interface UploadRow {
  id?: string;
  upload_id?: string;
  file_name?: string;
  file_type?: string;
  total_rows?: number;
  new_rows_inserted?: number;
  duplicates_skipped?: number;
  date_range?: { from?: string | null; to?: string | null };
  branches?: string[];
  created_by?: string;
  uploaded_by_display?: string;
  created_at?: string;
}

export default function ExcelUpload() {
  const portalUrl = `${api.defaults.baseURL}/portal`;
  const user = useAuthStore((s) => s.user);
  const isAdmin = !!user && (user.role === 'superadmin' || user.role === 'hr' || (user as any).is_admin === true);

  const [uploads, setUploads] = useState<UploadRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.get('/excel-upload/history?limit=10');
      setUploads(res.data?.uploads || []);
    } catch (e) {
      // silent — non-blocking audit view
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const onRefresh = () => {
    setRefreshing(true);
    loadHistory();
  };

  const openPortal = () => {
    if (Platform.OS === 'web') {
      window.open(portalUrl, '_blank');
    } else {
      Linking.openURL(portalUrl);
    }
  };

  const handleDelete = async (u: UploadRow) => {
    const id = u.upload_id || u.id;
    if (!id) return;
    const ok = await confirmDialog(
      'Delete Upload',
      `Delete "${u.file_name || 'this batch'}" and its ${u.new_rows_inserted || 0} sales rows? This cannot be undone.`,
      'Delete'
    );
    if (!ok) return;
    setDeletingId(id);
    try {
      await api.delete(`/excel-upload/upload/${id}?confirm=YES`);
      setUploads((prev) => prev.filter((x) => (x.upload_id || x.id) !== id));
    } catch (e: any) {
      showAlert('Delete failed', e?.response?.data?.detail || 'Could not delete this upload.');
    } finally {
      setDeletingId(null);
    }
  };

  const dateRangeLabel = (u: UploadRow) => {
    const from = u.date_range?.from ? formatDateDDMMYYYY(u.date_range.from) : '';
    const to = u.date_range?.to ? formatDateDDMMYYYY(u.date_range.to) : '';
    if (from && to) return `${from} → ${to}`;
    return from || to || '—';
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Excel Upload</Text>
      </View>

      <ScrollView
        contentContainerStyle={styles.scrollContent}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        <View style={styles.portalCard}>
          <Ionicons name="bar-chart-outline" size={44} color={Colors.textPrimary} />
          <Text style={styles.title}>Data Management Portal</Text>
          <Text style={styles.desc}>Upload Targets, Sales & Attendance data via the web portal</Text>
          <TouchableOpacity style={styles.openBtn} onPress={openPortal} testID="open-web-portal-btn">
            <Text style={styles.openBtnText}>Open Web Portal</Text>
          </TouchableOpacity>
          <Text style={styles.hint}>Opens in your browser - best used on desktop</Text>
        </View>

        <View style={styles.historySection} testID="upload-history-section">
          <View style={styles.historyHead}>
            <Ionicons name="time-outline" size={18} color={Colors.textPrimary} />
            <Text style={styles.historyTitle}>Upload History</Text>
          </View>
          <Text style={styles.historySub}>Who imported which sales batch, and when (last 10 uploads).</Text>

          {loading ? (
            <ActivityIndicator style={{ marginTop: 24 }} color={Colors.primary} testID="upload-history-loading" />
          ) : uploads.length === 0 ? (
            <View style={styles.emptyBox} testID="upload-history-empty">
              <Ionicons name="cloud-upload-outline" size={30} color={Colors.textDisabled} />
              <Text style={styles.emptyText}>No uploads recorded yet.</Text>
            </View>
          ) : (
            uploads.map((u, i) => {
              const id = u.upload_id || u.id || String(i);
              const typeLabel = u.file_type === 'gold' ? 'Gold' : 'Diamond / Stone';
              const uploader = u.uploaded_by_display || u.created_by || '—';
              return (
                <View key={id} style={styles.uploadRow} testID={`upload-history-row-${i}`}>
                  <View style={styles.rowTop}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.fileName} numberOfLines={1} testID={`upload-file-${i}`}>{u.file_name || 'Untitled'}</Text>
                      <View style={styles.badgeRow}>
                        <View style={[styles.typeBadge, u.file_type === 'gold' ? styles.goldBadge : styles.diamondBadge]}>
                          <Text style={styles.typeBadgeTxt}>{typeLabel}</Text>
                        </View>
                        <Text style={styles.rowsTxt} testID={`upload-rows-${i}`}>
                          {(u.new_rows_inserted || 0).toLocaleString()} new
                          {u.duplicates_skipped ? ` · ${(u.duplicates_skipped).toLocaleString()} dup` : ''}
                        </Text>
                      </View>
                    </View>
                    {isAdmin && (
                      <TouchableOpacity
                        style={styles.deleteBtn}
                        onPress={() => handleDelete(u)}
                        disabled={deletingId === id}
                        testID={`upload-delete-${i}`}
                      >
                        {deletingId === id ? (
                          <ActivityIndicator size="small" color={Colors.error} />
                        ) : (
                          <Ionicons name="trash-outline" size={18} color={Colors.error} />
                        )}
                      </TouchableOpacity>
                    )}
                  </View>

                  <View style={styles.metaLine}>
                    <Ionicons name="calendar-outline" size={13} color={Colors.textSecondary} />
                    <Text style={styles.metaTxt} testID={`upload-range-${i}`}>{dateRangeLabel(u)}</Text>
                  </View>
                  {!!(u.branches && u.branches.length) && (
                    <View style={styles.metaLine}>
                      <Ionicons name="business-outline" size={13} color={Colors.textSecondary} />
                      <Text style={styles.metaTxt} numberOfLines={1}>{u.branches.join(', ')}</Text>
                    </View>
                  )}
                  <View style={styles.metaLine}>
                    <Ionicons name="person-outline" size={13} color={Colors.textSecondary} />
                    <Text style={styles.byTxt} testID={`upload-by-${i}`}>
                      by <Text style={styles.byStrong}>{uploader}</Text>
                      {u.created_at ? ` · ${formatDateTimeDDMMYYYY(u.created_at)}` : ''}
                    </Text>
                  </View>
                </View>
              );
            })
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 20, fontWeight: 'bold', color: Colors.textPrimary },
  scrollContent: { padding: 20, paddingBottom: 60 },
  portalCard: { backgroundColor: Colors.cardBackground, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, alignItems: 'center', padding: 28, marginBottom: 24 },
  title: { fontSize: 20, fontWeight: 'bold', color: Colors.textPrimary, marginTop: 10, marginBottom: 6 },
  desc: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center', marginBottom: 20 },
  openBtn: { backgroundColor: Colors.primary, paddingHorizontal: 32, paddingVertical: 14, borderRadius: 12 },
  openBtnText: { color: Colors.white, fontSize: 17, fontWeight: 'bold' },
  hint: { fontSize: 12, color: Colors.textDisabled, marginTop: 12 },

  historySection: { marginTop: 4 },
  historyHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  historyTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary },
  historySub: { fontSize: 12, color: Colors.textSecondary, marginTop: 4, marginBottom: 14 },

  emptyBox: { alignItems: 'center', paddingVertical: 34, gap: 8 },
  emptyText: { fontSize: 13, color: Colors.textSecondary },

  uploadRow: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 14, marginBottom: 12 },
  rowTop: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between' },
  fileName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  badgeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6 },
  typeBadge: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6 },
  goldBadge: { backgroundColor: '#FDF3D8' },
  diamondBadge: { backgroundColor: '#E6F4F1' },
  typeBadgeTxt: { fontSize: 11, fontWeight: '700', color: '#7A5C00' },
  rowsTxt: { fontSize: 12, color: Colors.success, fontWeight: '600' },
  deleteBtn: { padding: 6, marginLeft: 8 },

  metaLine: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 8 },
  metaTxt: { fontSize: 12, color: Colors.textSecondary, flex: 1 },
  byTxt: { fontSize: 12, color: Colors.textSecondary, flex: 1 },
  byStrong: { color: Colors.textPrimary, fontWeight: '700' },
});
