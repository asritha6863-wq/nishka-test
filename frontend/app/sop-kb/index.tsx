/**
 * SOP Knowledge Base — search-first UX (v213.89).
 *
 * User asked for: "instead of total library, search column. They search like
 * 'what is the procedure how to do sales return of gold or diamond' and the
 * results will be displayed in steps." Plus: visibility cascade so employees,
 * managers, and directors see different content sets.
 *
 * Layout
 *   ┌─────────────────────────────────────┐
 *   │  🔍 Search SOPs                     │  ← prominent search box
 *   │  [department chips]                 │  ← filter by dept
 *   │  ─── results ───                    │
 *   │  📌 Sales Return — Gold (Sales)     │  ← tap to expand
 *   │      Step 1: Verify original ...    │  ← step-by-step on expand
 *   └─────────────────────────────────────┘
 *
 * Visibility tier badge ("📍 You can see employee, manager content") sits in
 * the header so the user knows what scope is in force.
 */
import React, { useEffect, useState, useCallback, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface SOPStep {
  step_no: number;
  action: string;
  detail?: string;
}
interface SOPHit {
  id: string;
  code?: string;
  title: string;
  description?: string;
  department?: string;
  category?: string;
  visibility_level?: string;
  steps?: SOPStep[];
  matched_steps?: number[];
  score?: number;
}
interface DeptRow {
  department: string;
  count: number;
}

const TIER_BADGES: Record<string, {bg: string; fg: string; label: string}> = {
  employee:   {bg: '#F3F4F6', fg: '#374151', label: 'Employee'},
  manager:    {bg: '#FEF3C7', fg: '#92400E', label: 'Manager+'},
  director:   {bg: '#FCE7F3', fg: '#9D174D', label: 'Director+'},
  superadmin: {bg: '#DBEAFE', fg: '#1E3A8A', label: 'SuperAdmin'},
};

export default function SOPKnowledgeBaseSearch() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [query, setQuery] = useState('');
  const [debounced, setDebounced] = useState('');
  const [department, setDepartment] = useState<string | null>(null);
  const [results, setResults] = useState<SOPHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [departments, setDepartments] = useState<DeptRow[]>([]);
  const [visInfo, setVisInfo] = useState<any>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [refreshing, setRefreshing] = useState(false);

  // Debounce the search input by 300ms so we don't flood the backend.
  const debounceRef = useRef<any>(null);
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => setDebounced(query.trim()), 300);
    return () => clearTimeout(debounceRef.current);
  }, [query]);

  // Initial: fetch departments + visibility info
  const loadMeta = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const [dr, vr] = await Promise.all([
        api.get(`/sop-kb/departments?employee_id=${user.employee_id}`),
        api.get(`/sop-kb/visibility-info/${user.employee_id}`),
      ]);
      setDepartments(dr.data?.departments || []);
      setVisInfo(vr.data || null);
    } catch (e) { /* non-fatal */ }
  }, [user?.employee_id]);

  useEffect(() => { loadMeta(); }, [loadMeta]);

  // Run search when debounced query / department changes
  useEffect(() => {
    if (!user?.employee_id) return;
    if (debounced.length < 2 && !department) {
      setResults([]);
      return;
    }
    let cancelled = false;
    setLoading(true);
    const params = new URLSearchParams({
      employee_id: user.employee_id,
      q: debounced || ' ',  // backend min_length=2; if user only filtered by dept, send a space
    });
    if (department) params.set('department', department);
    api.get(`/sop-kb/search?${params.toString()}`)
      .then(r => { if (!cancelled) setResults(r.data?.results || []); })
      .catch(() => { if (!cancelled) setResults([]); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [debounced, department, user?.employee_id]);

  const onRefresh = async () => {
    setRefreshing(true);
    await loadMeta();
    setRefreshing(false);
  };

  const tier = visInfo?.tier_name || 'employee';
  const tierBadge = TIER_BADGES[tier] || TIER_BADGES.employee;
  const canUpload = (visInfo?.tier_rank || 0) >= 1;

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      {/* Header */}
      <TopBar compact title="📚 SOP Knowledge Base" right={<HeaderActions><View style={{flex: 1, marginLeft: 8}}>
          
          {visInfo && (
            <View style={{flexDirection: 'row', alignItems: 'center', marginTop: 2, gap: 6}}>
              <View style={[styles.tierBadge, {backgroundColor: tierBadge.bg}]} testID="sop-kb-tier-badge">
                <Text style={[styles.tierBadgeText, {color: tierBadge.fg}]}>
                  {tierBadge.label}
                </Text>
              </View>
              <Text style={styles.tierHint}>
                You can see {(visInfo.can_see || []).length} tier{visInfo.can_see?.length === 1 ? '' : 's'}
              </Text>
            </View>
          )}
        </View>{canUpload && (
          <View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}>
            <TouchableOpacity
              style={styles.draftsBtn}
              onPress={() => router.push('/sop-kb/review' as any)}
              testID="sop-kb-drafts-btn"
            >
              <Ionicons name="document-text-outline" size={18} color="#7E1B27" />
              <Text style={styles.draftsBtnText}>Drafts</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.uploadBtn}
              onPress={() => router.push('/sop-kb/upload' as any)}
              testID="sop-kb-upload-btn"
            >
              <Ionicons name="cloud-upload-outline" size={18} color="#FFF" />
              <Text style={styles.uploadBtnText}>Upload</Text>
            </TouchableOpacity>
          </View>
        )}</HeaderActions>} />

      {/* Search bar */}
      <View style={styles.searchWrap}>
        <Ionicons name="search-outline" size={20} color="#6B7280" style={{marginRight: 8}} />
        <TextInput
          value={query}
          onChangeText={setQuery}
          placeholder='e.g. "how to do sales return of gold"'
          placeholderTextColor="#9CA3AF"
          style={styles.searchInput}
          autoFocus
          returnKeyType="search"
          testID="sop-kb-search-input"
        />
        {query.length > 0 && (
          <TouchableOpacity onPress={() => setQuery('')} testID="sop-kb-clear-search">
            <Ionicons name="close-circle" size={20} color="#9CA3AF" />
          </TouchableOpacity>
        )}
      </View>

      {/* Department chips */}
      {departments.length > 0 && (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.deptStrip}
          testID="sop-kb-dept-chips"
        >
          <TouchableOpacity
            onPress={() => setDepartment(null)}
            style={[styles.deptChip, !department && styles.deptChipActive]}
          >
            <Text style={[styles.deptChipText, !department && styles.deptChipTextActive]}>
              All
            </Text>
          </TouchableOpacity>
          {departments.map(d => (
            <TouchableOpacity
              key={d.department}
              onPress={() => setDepartment(d.department === department ? null : d.department)}
              style={[styles.deptChip, department === d.department && styles.deptChipActive]}
              testID={`sop-kb-dept-${d.department.toLowerCase().replace(/\s+/g, '-')}`}
            >
              <Text style={[styles.deptChipText, department === d.department && styles.deptChipTextActive]}>
                {d.department} · {d.count}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}

      {/* Results */}
      <ScrollView
        style={{flex: 1}}
        contentContainerStyle={{padding: 16, paddingBottom: 40}}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        testID="sop-kb-results"
      >
        {loading && (
          <View style={{paddingTop: 20, alignItems: 'center'}}>
            <ActivityIndicator size="small" color={Colors.primary} />
          </View>
        )}
        {!loading && results.length === 0 && debounced.length < 2 && !department && (
          <View style={styles.emptyState}>
            <Ionicons name="search-outline" size={48} color="#D1D5DB" />
            <Text style={styles.emptyTitle}>Start typing to search SOPs</Text>
            <Text style={styles.emptyHint}>
              Try: "sales return", "gold purity test", "customer greeting"
            </Text>
          </View>
        )}
        {!loading && results.length === 0 && (debounced.length >= 2 || department) && (
          <View style={styles.emptyState}>
            <Ionicons name="document-outline" size={48} color="#D1D5DB" />
            <Text style={styles.emptyTitle}>No SOPs found</Text>
            <Text style={styles.emptyHint}>
              Try a different keyword or remove the department filter.
            </Text>
          </View>
        )}
        {!loading && results.map((sop) => {
          const isOpen = expanded[sop.id];
          const matched = new Set(sop.matched_steps || []);
          return (
            <View key={sop.id} style={styles.resultCard}>
              <TouchableOpacity
                style={styles.resultHeader}
                onPress={() => setExpanded(prev => ({...prev, [sop.id]: !prev[sop.id]}))}
                testID={`sop-kb-result-${sop.id}`}
              >
                <View style={{flex: 1}}>
                  <Text style={styles.resultTitle}>{sop.title}</Text>
                  <View style={{flexDirection: 'row', flexWrap: 'wrap', marginTop: 4, gap: 6}}>
                    {sop.department && (
                      <View style={styles.metaChip}>
                        <Text style={styles.metaChipText}>📁 {sop.department}</Text>
                      </View>
                    )}
                    {sop.category && sop.category !== sop.department && (
                      <View style={styles.metaChip}>
                        <Text style={styles.metaChipText}>{sop.category}</Text>
                      </View>
                    )}
                    {sop.visibility_level && sop.visibility_level !== 'employee' && (
                      <View style={[styles.metaChip, {backgroundColor: TIER_BADGES[sop.visibility_level]?.bg || '#F3F4F6'}]}>
                        <Text style={[styles.metaChipText, {color: TIER_BADGES[sop.visibility_level]?.fg || '#374151'}]}>
                          🔒 {TIER_BADGES[sop.visibility_level]?.label || sop.visibility_level}
                        </Text>
                      </View>
                    )}
                    {(sop.matched_steps || []).length > 0 && (
                      <View style={[styles.metaChip, {backgroundColor: '#DCFCE7'}]}>
                        <Text style={[styles.metaChipText, {color: '#065F46'}]}>
                          ✓ matches {(sop.matched_steps || []).length} step{(sop.matched_steps || []).length === 1 ? '' : 's'}
                        </Text>
                      </View>
                    )}
                  </View>
                  {sop.description && !isOpen && (
                    <Text style={styles.resultDesc} numberOfLines={2}>{sop.description}</Text>
                  )}
                </View>
                <Ionicons
                  name={isOpen ? 'chevron-up' : 'chevron-down'}
                  size={20}
                  color="#6B7280"
                />
              </TouchableOpacity>

              {isOpen && (
                <View style={styles.stepsWrap} testID={`sop-kb-steps-${sop.id}`}>
                  {sop.description && (
                    <Text style={styles.descFull}>{sop.description}</Text>
                  )}
                  {(sop.steps || []).map((st, idx) => (
                    <View
                      key={idx}
                      style={[styles.stepRow, matched.has(idx) && styles.stepRowMatched]}
                    >
                      <View style={[styles.stepNum, matched.has(idx) && styles.stepNumMatched]}>
                        <Text style={[styles.stepNumText, matched.has(idx) && {color: '#FFF'}]}>
                          {st.step_no || idx + 1}
                        </Text>
                      </View>
                      <View style={{flex: 1}}>
                        <Text style={styles.stepAction}>{st.action}</Text>
                        {st.detail && (
                          <Text style={styles.stepDetail}>{st.detail}</Text>
                        )}
                      </View>
                    </View>
                  ))}
                </View>
              )}
            </View>
          );
        })}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {flex: 1, backgroundColor: '#F9FAFB'},
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#FFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E5E7EB',
  },
  headerTitle: {fontSize: 18, fontWeight: '700', color: '#111827'},
  tierBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  tierBadgeText: {fontSize: 11, fontWeight: '700'},
  tierHint: {fontSize: 11, color: '#6B7280'},
  uploadBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#7E1B27',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    gap: 4,
  },
  uploadBtnText: {color: '#FFF', fontSize: 12, fontWeight: '700'},
  draftsBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FDF7F9',
    borderWidth: 1,
    borderColor: '#7E1B27',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    gap: 4,
  },
  draftsBtnText: {color: '#7E1B27', fontSize: 12, fontWeight: '700'},
  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    margin: 16,
    paddingHorizontal: 12,
    paddingVertical: 10,
    backgroundColor: '#FFF',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  searchInput: {flex: 1, fontSize: 15, color: '#111827'},
  deptStrip: {paddingHorizontal: 16, gap: 8, paddingBottom: 8},
  deptChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    backgroundColor: '#FFF',
  },
  deptChipActive: {backgroundColor: '#7E1B27', borderColor: '#7E1B27'},
  deptChipText: {fontSize: 12, color: '#374151', fontWeight: '600'},
  deptChipTextActive: {color: '#FFF'},
  emptyState: {alignItems: 'center', paddingVertical: 60, gap: 8},
  emptyTitle: {fontSize: 16, fontWeight: '700', color: '#374151'},
  emptyHint: {fontSize: 13, color: '#9CA3AF', textAlign: 'center', paddingHorizontal: 30},
  resultCard: {
    backgroundColor: '#FFF',
    borderRadius: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  resultHeader: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    padding: 14,
    gap: 8,
  },
  resultTitle: {fontSize: 15, fontWeight: '700', color: '#111827'},
  resultDesc: {fontSize: 13, color: '#6B7280', marginTop: 6, lineHeight: 18},
  metaChip: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 8,
    backgroundColor: '#F3F4F6',
  },
  metaChipText: {fontSize: 11, fontWeight: '600', color: '#374151'},
  stepsWrap: {
    paddingHorizontal: 14,
    paddingBottom: 14,
    borderTopWidth: 1,
    borderTopColor: '#F3F4F6',
    paddingTop: 10,
    gap: 10,
  },
  descFull: {fontSize: 13, color: '#4B5563', fontStyle: 'italic', marginBottom: 4},
  stepRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    paddingVertical: 6,
  },
  stepRowMatched: {
    backgroundColor: '#FFFBEB',
    paddingHorizontal: 8,
    paddingVertical: 8,
    borderRadius: 8,
  },
  stepNum: {
    width: 26, height: 26, borderRadius: 13,
    backgroundColor: '#F3F4F6',
    alignItems: 'center', justifyContent: 'center',
  },
  stepNumMatched: {backgroundColor: '#F59E0B'},
  stepNumText: {fontSize: 12, fontWeight: '700', color: '#374151'},
  stepAction: {fontSize: 14, fontWeight: '700', color: '#111827', lineHeight: 20},
  stepDetail: {fontSize: 13, color: '#6B7280', marginTop: 2, lineHeight: 18},
});
