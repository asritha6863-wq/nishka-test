/**
 * SOP Knowledge Base — Draft Review & Publish (v213.91).
 *
 * After a PDF is parsed by Gemini into a draft SOP, a manager+/owner lands
 * here to:
 *   • review the extracted title + steps,
 *   • fix the steps inline (edit / add / remove),
 *   • cap who can see it (visibility cascade), then
 *   • one-click "Approve & Publish" → status=approved → shows in search.
 * Bad extractions can be discarded.
 *
 * SuperAdmins see every draft; managers/directors see only their own.
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Alert,
  RefreshControl,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

const MAROON = '#7E1B27';

// RN-Web's Alert.alert silently drops multi-button confirms (and single-button
// alerts), so route user feedback through the browser dialogs on web.
const confirmAction = (title: string, message: string): Promise<boolean> =>
  new Promise(resolve => {
    if (Platform.OS === 'web') {
      resolve(typeof window !== 'undefined' ? window.confirm(`${title}\n\n${message}`) : true);
    } else {
      Alert.alert(title, message, [
        { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
        { text: 'Discard', style: 'destructive', onPress: () => resolve(true) },
      ]);
    }
  });

const notify = (title: string, message?: string) => {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined') window.alert(message ? `${title}\n\n${message}` : title);
  } else {
    Alert.alert(title, message);
  }
};

const VIS_OPTIONS = [
  { value: 'employee', label: 'Everyone' },
  { value: 'manager', label: 'Managers+' },
  { value: 'director', label: 'Directors+' },
  { value: 'superadmin', label: 'SuperAdmin' },
];

interface Step { step_no?: number; action: string; detail?: string; }
interface Draft {
  id: string;
  code?: string;
  title: string;
  description?: string;
  department?: string;
  category?: string;
  visibility_level?: string;
  steps?: Step[];
  source_file_name?: string;
  created_at?: string;
}

export default function SOPKBReview() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [editing, setEditing] = useState<Draft | null>(null);
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [publishing, setPublishing] = useState(false);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get(`/sop-kb/drafts?employee_id=${user.employee_id}`);
      setDrafts(r.data?.drafts || []);
    } catch (e: any) {
      notify('Could not load drafts', e?.response?.data?.detail || e?.message || 'Error');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(); };

  const handleDone = (id: string) => {
    setDrafts(prev => prev.filter(d => d.id !== id));
    setEditing(null);
  };

  const toggleSelect = (id: string) => {
    setSelected(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };
  const exitSelect = () => { setSelectMode(false); setSelected(new Set()); };

  const bulkPublish = async () => {
    if (!user?.employee_id || selected.size === 0) return;
    const ids = Array.from(selected);
    setPublishing(true);
    try {
      const r = await api.post('/sop-kb/drafts/bulk-publish', { employee_id: user.employee_id, ids });
      const published: number = r.data?.published || 0;
      const skipped: number = r.data?.skipped || 0;
      const okIds = new Set((r.data?.results || []).filter((x: any) => x.ok).map((x: any) => x.id));
      setDrafts(prev => prev.filter(d => !okIds.has(d.id)));
      exitSelect();
      notify(
        'Bulk publish',
        `Published ${published} SOP${published === 1 ? '' : 's'}${skipped ? ` • ${skipped} skipped (missing title or steps)` : ''}.`,
      );
    } catch (e: any) {
      notify('Bulk publish failed', e?.response?.data?.detail || e?.message || 'Error');
    } finally {
      setPublishing(false);
    }
  };

  const bulkDiscard = async () => {
    if (!user?.employee_id || selected.size === 0) return;
    const ids = Array.from(selected);
    const ok = await confirmAction('Discard drafts?', `Permanently remove ${ids.length} draft${ids.length === 1 ? '' : 's'}?`);
    if (!ok) return;
    setPublishing(true);
    try {
      const r = await api.post('/sop-kb/drafts/bulk-discard', { employee_id: user.employee_id, ids });
      const discarded: number = r.data?.discarded || 0;
      const skipped: number = r.data?.skipped || 0;
      const okIds = new Set((r.data?.results || []).filter((x: any) => x.ok).map((x: any) => x.id));
      setDrafts(prev => prev.filter(d => !okIds.has(d.id)));
      exitSelect();
      notify('Bulk discard', `Discarded ${discarded} draft${discarded === 1 ? '' : 's'}${skipped ? ` • ${skipped} skipped` : ''}.`);
    } catch (e: any) {
      notify('Bulk discard failed', e?.response?.data?.detail || e?.message || 'Error');
    } finally {
      setPublishing(false);
    }
  };

  if (editing) {
    return (
      <DraftEditor
        draft={editing}
        employeeId={user?.employee_id || ''}
        onBack={() => setEditing(null)}
        onPublished={() => handleDone(editing.id)}
        onDiscarded={() => handleDone(editing.id)}
      />
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        {selectMode ? (
          <>
            <TouchableOpacity onPress={exitSelect} style={styles.backArrow} testID="sop-kb-select-cancel">
              <Ionicons name="close" size={24} color="#374151" />
            </TouchableOpacity>
            <Text style={styles.headerTitle}>{selected.size} selected</Text>
            <TouchableOpacity onPress={() => setSelected(new Set(drafts.map(d => d.id)))} style={styles.selectAllBtn} testID="sop-kb-select-all">
              <Text style={styles.selectAllText}>Select all</Text>
            </TouchableOpacity>
          </>
        ) : (
          <>
            <BackButton />
            <Text style={styles.headerTitle}>📝 Review Drafts</Text>
            {drafts.length > 0 && (
              <TouchableOpacity onPress={() => setSelectMode(true)} style={styles.selectAllBtn} testID="sop-kb-select-mode">
                <Ionicons name="checkmark-done-outline" size={16} color={MAROON} />
                <Text style={styles.selectAllText}>Select</Text>
              </TouchableOpacity>
            )}
            <View style={styles.countPill} testID="sop-kb-draft-count">
              <Text style={styles.countPillText}>{drafts.length}</Text>
            </View>
          </>
        )}
      </View>

      {loading ? (
        <View style={styles.center}><ActivityIndicator color={MAROON} size="large" /></View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16, paddingBottom: 60 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={MAROON} />}
          testID="sop-kb-drafts-list"
        >
          {drafts.length === 0 ? (
            <View style={styles.emptyWrap} testID="sop-kb-drafts-empty">
              <Ionicons name="checkmark-done-circle-outline" size={48} color="#9CA3AF" />
              <Text style={styles.emptyTitle}>No drafts to review</Text>
              <Text style={styles.emptyHint}>
                Upload a PDF/DOCX from the Knowledge Base and the extracted draft will appear here for review.
              </Text>
              <TouchableOpacity style={styles.uploadCta} onPress={() => router.push('/sop-kb/upload' as any)} testID="sop-kb-drafts-upload-cta">
                <Ionicons name="cloud-upload-outline" size={18} color="#FFF" />
                <Text style={styles.uploadCtaText}>Upload a document</Text>
              </TouchableOpacity>
            </View>
          ) : (
            drafts.map(d => (
              <TouchableOpacity
                key={d.id}
                style={[styles.card, selectMode && selected.has(d.id) && styles.cardSelected]}
                onPress={() => (selectMode ? toggleSelect(d.id) : setEditing(d))}
                onLongPress={() => { setSelectMode(true); toggleSelect(d.id); }}
                testID={`sop-kb-draft-${d.id}`}
              >
                {selectMode && (
                  <View style={[styles.checkbox, selected.has(d.id) && styles.checkboxOn]} testID={`sop-kb-draft-check-${d.id}`}>
                    {selected.has(d.id) && <Ionicons name="checkmark" size={14} color="#FFF" />}
                  </View>
                )}
                <View style={{ flex: 1 }}>
                  <Text style={styles.cardTitle} numberOfLines={2}>{d.title}</Text>
                  <View style={styles.cardMetaRow}>
                    <Text style={styles.cardMeta}>{d.department || 'General'}</Text>
                    <Text style={styles.cardDot}>•</Text>
                    <Text style={styles.cardMeta}>{(d.steps || []).length} steps</Text>
                    {!!d.source_file_name && <><Text style={styles.cardDot}>•</Text><Text style={styles.cardMeta} numberOfLines={1}>{d.source_file_name}</Text></>}
                  </View>
                </View>
                {!selectMode && (
                  <View style={styles.reviewPill}>
                    <Text style={styles.reviewPillText}>Review</Text>
                    <Ionicons name="chevron-forward" size={16} color={MAROON} />
                  </View>
                )}
              </TouchableOpacity>
            ))
          )}
        </ScrollView>
      )}

      {selectMode && selected.size > 0 && (
        <View style={styles.bulkBar}>
          <TouchableOpacity
            style={[styles.bulkDiscardBtn, publishing && { opacity: 0.6 }]}
            onPress={bulkDiscard}
            disabled={publishing}
            testID="sop-kb-bulk-discard"
          >
            <Ionicons name="trash-outline" size={18} color="#B91C1C" />
            <Text style={styles.bulkDiscardText}>Discard ({selected.size})</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.publishBtn, { flex: 1.4 }, publishing && { opacity: 0.6 }]}
            onPress={bulkPublish}
            disabled={publishing}
            testID="sop-kb-bulk-publish"
          >
            {publishing ? <ActivityIndicator color="#FFF" /> : (
              <>
                <Ionicons name="checkmark-circle" size={18} color="#FFF" />
                <Text style={styles.publishBtnText}>Approve & Publish ({selected.size})</Text>
              </>
            )}
          </TouchableOpacity>
        </View>
      )}
    </SafeAreaView>
  );
}

function DraftEditor({ draft, employeeId, onBack, onPublished, onDiscarded }: any) {
  const [title, setTitle] = useState(draft.title || '');
  const [description, setDescription] = useState(draft.description || '');
  const [department, setDepartment] = useState(draft.department || 'General');
  const [visibility, setVisibility] = useState(draft.visibility_level || 'employee');
  const [steps, setSteps] = useState<Step[]>(
    (draft.steps && draft.steps.length ? draft.steps : [{ step_no: 1, action: '', detail: '' }]).map((s: Step, i: number) => ({
      step_no: i + 1, action: s.action || '', detail: s.detail || '',
    }))
  );
  const [busy, setBusy] = useState<'' | 'save' | 'publish' | 'discard'>('');

  const updateStep = (idx: number, key: 'action' | 'detail', val: string) => {
    setSteps(prev => prev.map((s, i) => (i === idx ? { ...s, [key]: val } : s)));
  };
  const addStep = () => setSteps(prev => [...prev, { step_no: prev.length + 1, action: '', detail: '' }]);
  const removeStep = (idx: number) => setSteps(prev => prev.filter((_, i) => i !== idx).map((s, i) => ({ ...s, step_no: i + 1 })));

  const buildPayload = () => ({
    employee_id: employeeId,
    title: title.trim(),
    description: description.trim(),
    department: department.trim() || 'General',
    visibility_level: visibility,
    steps: steps
      .filter(s => (s.action || '').trim())
      .map((s, i) => ({ step_no: i + 1, action: s.action.trim(), detail: (s.detail || '').trim() })),
  });

  const save = async (silent = false) => {
    setBusy('save');
    try {
      await api.put(`/sop-kb/sop/${draft.id}`, buildPayload());
      if (!silent) notify('Saved', 'Draft updated.');
      return true;
    } catch (e: any) {
      notify('Save failed', e?.response?.data?.detail || e?.message || 'Error');
      return false;
    } finally {
      setBusy('');
    }
  };

  const publish = async () => {
    if (!title.trim()) { notify('Title required', 'Add a title before publishing.'); return; }
    if (!steps.some(s => (s.action || '').trim())) { notify('Steps required', 'Add at least one step.'); return; }
    setBusy('publish');
    try {
      await api.put(`/sop-kb/sop/${draft.id}`, buildPayload());      // persist latest edits
      await api.post(`/sop-kb/sop/${draft.id}/publish`, { employee_id: employeeId });
      notify('Published 🎉', `"${title.trim()}" is now live and searchable for staff.`);
      onPublished();
    } catch (e: any) {
      notify('Publish failed', e?.response?.data?.detail || e?.message || 'Error');
    } finally {
      setBusy('');
    }
  };

  const discard = async () => {
    const ok = await confirmAction('Discard draft?', 'This permanently removes the draft.');
    if (!ok) return;
    setBusy('discard');
    try {
      await api.post(`/sop-kb/sop/${draft.id}/discard`, { employee_id: employeeId });
      onDiscarded();
    } catch (e: any) {
      notify('Discard failed', e?.response?.data?.detail || e?.message || 'Error');
    } finally {
      setBusy('');
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={onBack} style={styles.backArrow} testID="sop-kb-editor-back">
          <Ionicons name="chevron-back" size={24} color={MAROON} />
        </TouchableOpacity>
        <Text style={styles.headerTitle} numberOfLines={1}>Edit & Publish</Text>
        <TouchableOpacity onPress={discard} style={styles.discardBtn} disabled={!!busy} testID="sop-kb-editor-discard">
          <Ionicons name="trash-outline" size={18} color="#B91C1C" />
        </TouchableOpacity>
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 120 }}>
        <Text style={styles.label}>Title *</Text>
        <TextInput value={title} onChangeText={setTitle} style={styles.input} placeholder="SOP title" placeholderTextColor="#9CA3AF" testID="sop-kb-editor-title" />

        <Text style={styles.label}>Description</Text>
        <TextInput value={description} onChangeText={setDescription} style={[styles.input, { minHeight: 56, textAlignVertical: 'top' }]} multiline placeholder="1-2 sentence summary" placeholderTextColor="#9CA3AF" testID="sop-kb-editor-desc" />

        <Text style={styles.label}>Department</Text>
        <TextInput value={department} onChangeText={setDepartment} style={styles.input} placeholder="Sales / HR / Stock" placeholderTextColor="#9CA3AF" testID="sop-kb-editor-dept" />

        <Text style={styles.label}>🔒 Who can see this?</Text>
        <View style={styles.visStrip}>
          {VIS_OPTIONS.map(o => (
            <TouchableOpacity
              key={o.value}
              style={[styles.visChip, visibility === o.value && styles.visChipActive]}
              onPress={() => setVisibility(o.value)}
              testID={`sop-kb-editor-vis-${o.value}`}
            >
              <Text style={[styles.visChipText, visibility === o.value && { color: '#FFF' }]}>{o.label}</Text>
            </TouchableOpacity>
          ))}
        </View>

        <View style={styles.stepsHeader}>
          <Text style={styles.label}>Steps ({steps.length})</Text>
          <TouchableOpacity onPress={addStep} style={styles.addStepBtn} testID="sop-kb-editor-add-step">
            <Ionicons name="add" size={16} color={MAROON} />
            <Text style={styles.addStepText}>Add step</Text>
          </TouchableOpacity>
        </View>

        {steps.map((s, idx) => (
          <View key={idx} style={styles.stepCard} testID={`sop-kb-editor-step-${idx}`}>
            <View style={styles.stepTopRow}>
              <View style={styles.stepNo}><Text style={styles.stepNoText}>{idx + 1}</Text></View>
              <TextInput
                value={s.action}
                onChangeText={v => updateStep(idx, 'action', v)}
                style={[styles.input, { flex: 1, marginTop: 0 }]}
                placeholder="Action (e.g. Verify the invoice)"
                placeholderTextColor="#9CA3AF"
                testID={`sop-kb-editor-step-action-${idx}`}
              />
              <TouchableOpacity onPress={() => removeStep(idx)} style={styles.removeStep} testID={`sop-kb-editor-step-remove-${idx}`}>
                <Ionicons name="close-circle" size={22} color="#D1D5DB" />
              </TouchableOpacity>
            </View>
            <TextInput
              value={s.detail}
              onChangeText={v => updateStep(idx, 'detail', v)}
              style={[styles.input, { minHeight: 44, textAlignVertical: 'top', marginLeft: 36 }]}
              multiline
              placeholder="Detail (optional)"
              placeholderTextColor="#9CA3AF"
              testID={`sop-kb-editor-step-detail-${idx}`}
            />
          </View>
        ))}
      </ScrollView>

      {/* Sticky action bar */}
      <View style={styles.actionBar}>
        <TouchableOpacity style={[styles.saveBtn, !!busy && { opacity: 0.5 }]} onPress={() => save(false)} disabled={!!busy} testID="sop-kb-editor-save">
          {busy === 'save' ? <ActivityIndicator color={MAROON} /> : <Text style={styles.saveBtnText}>Save draft</Text>}
        </TouchableOpacity>
        <TouchableOpacity style={[styles.publishBtn, !!busy && { opacity: 0.6 }]} onPress={publish} disabled={!!busy} testID="sop-kb-editor-publish">
          {busy === 'publish' ? <ActivityIndicator color="#FFF" /> : (
            <>
              <Ionicons name="checkmark-circle" size={18} color="#FFF" />
              <Text style={styles.publishBtnText}>Approve & Publish</Text>
            </>
          )}
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F9FAFB' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: '#111827', marginLeft: 8, flex: 1 },
  backArrow: { padding: 2 },
  discardBtn: { padding: 8, borderRadius: 8, backgroundColor: '#FEF2F2' },
  countPill: { backgroundColor: MAROON, borderRadius: 12, minWidth: 24, paddingHorizontal: 8, paddingVertical: 2, alignItems: 'center' },
  countPillText: { color: '#FFF', fontWeight: '700', fontSize: 13 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#FFF', borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  cardTitle: { fontSize: 15, fontWeight: '700', color: '#111827' },
  cardMetaRow: { flexDirection: 'row', alignItems: 'center', marginTop: 4, gap: 6, flexWrap: 'wrap' },
  cardMeta: { fontSize: 12, color: '#6B7280' },
  cardDot: { fontSize: 12, color: '#D1D5DB' },
  reviewPill: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: '#FDF7F9', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  reviewPillText: { color: MAROON, fontWeight: '700', fontSize: 12 },
  cardSelected: { borderColor: MAROON, backgroundColor: '#FDF7F9' },
  checkbox: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: '#D1D5DB', alignItems: 'center', justifyContent: 'center', marginRight: 12 },
  checkboxOn: { backgroundColor: MAROON, borderColor: MAROON },
  selectAllBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: '#FDF7F9', marginRight: 8 },
  selectAllText: { color: MAROON, fontWeight: '700', fontSize: 12 },
  bulkBar: { position: 'absolute', bottom: 0, left: 0, right: 0, flexDirection: 'row', gap: 10, padding: 14, backgroundColor: '#FFF', borderTopWidth: 1, borderTopColor: '#E5E7EB' },
  bulkDiscardBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 14, borderRadius: 10, borderWidth: 1.5, borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  bulkDiscardText: { color: '#B91C1C', fontWeight: '700', fontSize: 14 },
  emptyWrap: { alignItems: 'center', paddingTop: 60, paddingHorizontal: 24 },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: '#374151', marginTop: 12 },
  emptyHint: { fontSize: 13, color: '#6B7280', textAlign: 'center', marginTop: 6, lineHeight: 19 },
  uploadCta: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: MAROON, paddingHorizontal: 18, paddingVertical: 12, borderRadius: 10, marginTop: 18 },
  uploadCtaText: { color: '#FFF', fontWeight: '700', fontSize: 14 },
  label: { fontSize: 13, fontWeight: '700', color: '#374151', marginBottom: 4, marginTop: 14 },
  input: { backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: '#111827' },
  visStrip: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  visChip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8, backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E5E7EB' },
  visChipActive: { backgroundColor: MAROON, borderColor: MAROON },
  visChipText: { fontSize: 12, fontWeight: '700', color: '#374151' },
  stepsHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  addStepBtn: { flexDirection: 'row', alignItems: 'center', gap: 2, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: '#FDF7F9', marginTop: 12 },
  addStepText: { color: MAROON, fontWeight: '700', fontSize: 12 },
  stepCard: { backgroundColor: '#FFF', borderRadius: 10, padding: 10, marginTop: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  stepTopRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  stepNo: { width: 28, height: 28, borderRadius: 14, backgroundColor: MAROON, alignItems: 'center', justifyContent: 'center' },
  stepNoText: { color: '#FFF', fontWeight: '700', fontSize: 13 },
  removeStep: { padding: 2 },
  actionBar: { position: 'absolute', bottom: 0, left: 0, right: 0, flexDirection: 'row', gap: 10, padding: 14, backgroundColor: '#FFF', borderTopWidth: 1, borderTopColor: '#E5E7EB' },
  saveBtn: { flex: 1, paddingVertical: 14, borderRadius: 10, alignItems: 'center', borderWidth: 1.5, borderColor: MAROON, backgroundColor: '#FFF' },
  saveBtnText: { color: MAROON, fontWeight: '700', fontSize: 14 },
  publishBtn: { flex: 1.5, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 14, borderRadius: 10, backgroundColor: MAROON },
  publishBtnText: { color: '#FFF', fontWeight: '700', fontSize: 14 },
});
