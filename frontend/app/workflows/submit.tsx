import React, { useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Platform, ActivityIndicator, Switch } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { FormField } from '../../constants/workflowHelpers';
import { BackButton } from '../../components/BackButton';

export default function SubmitRequest() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [catalog, setCatalog] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<any | null>(null);
  const [title, setTitle] = useState('');
  const [data, setData] = useState<Record<string, any>>({});
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(() => {
    if (!user) return;
    setLoading(true);
    workflowAPI.catalog(user.employee_id)
      .then((r) => setCatalog(r.data?.catalog || []))
      .catch(() => setCatalog([]))
      .finally(() => setLoading(false));
  }, [user]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const pick = (w: any) => {
    setSelected(w);
    setTitle('');
    const init: Record<string, any> = {};
    (w.form_fields || []).forEach((f: FormField) => { init[f.key] = f.type === 'checkbox' ? false : ''; });
    setData(init);
  };

  const submit = async () => {
    if (!user || !selected) return;
    for (const f of (selected.form_fields || []) as FormField[]) {
      if (f.required && !String(data[f.key] ?? '').trim()) {
        if (Platform.OS === 'web') window.alert(`${f.label} is required`);
        return;
      }
    }
    setSubmitting(true);
    try {
      await workflowAPI.submitRequest({ employee_id: user.employee_id, workflow_id: selected.id, title, form_data: data });
      if (Platform.OS === 'web') window.alert('Request submitted!');
      router.replace('/workflows/requests?tab=mine' as any);
    } catch (e: any) {
      const msg = e?.response?.data?.detail || 'Could not submit request';
      if (Platform.OS === 'web') window.alert(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const renderField = (f: FormField) => {
    const v = data[f.key];
    const set = (val: any) => setData((d) => ({ ...d, [f.key]: val }));
    return (
      <View key={f.key} style={styles.fieldWrap}>
        <Text style={styles.fieldLabel}>{f.label}{f.required ? ' *' : ''}</Text>
        {f.type === 'checkbox' ? (
          <Switch value={!!v} onValueChange={set} trackColor={{ true: Colors.primary }} testID={`wf-field-${f.key}`} />
        ) : f.type === 'select' ? (
          <View style={styles.optionRow}>
            {(f.options || []).map((o) => (
              <TouchableOpacity
                key={o}
                style={[styles.option, v === o && styles.optionActive]}
                onPress={() => set(o)}
                testID={`wf-field-${f.key}-${o}`}
                data-testid={`wf-field-${f.key}-${o}`}
              >
                <Text style={[styles.optionText, v === o && styles.optionTextActive]}>{o}</Text>
              </TouchableOpacity>
            ))}
          </View>
        ) : (
          <TextInput
            style={[styles.input, f.type === 'textarea' && { height: 90, textAlignVertical: 'top' }]}
            value={String(v ?? '')}
            onChangeText={set}
            placeholder={f.placeholder || ''}
            placeholderTextColor={Colors.textDisabled}
            multiline={f.type === 'textarea'}
            keyboardType={f.type === 'number' ? 'numeric' : 'default'}
            testID={`wf-field-${f.key}`}
            // @ts-ignore web
            data-testid={`wf-field-${f.key}`}
          />
        )}
      </View>
    );
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => (selected ? setSelected(null) : router.back())} />
          <Text style={styles.headerTitle}>{selected ? selected.name : 'New Request'}</Text>
        </View>
      </View>

      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 60 }}>
        {loading ? (
          <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />
        ) : !selected ? (
          catalog.length === 0 ? (
            <View style={styles.empty}>
              <Ionicons name="file-tray-outline" size={42} color={Colors.dustyLavender} />
              <Text style={styles.emptyText}>No request types available for you yet.</Text>
            </View>
          ) : (
            <>
              <Text style={styles.sectionLabel}>Choose a request type</Text>
              {catalog.map((w) => (
                <TouchableOpacity
                  key={w.id}
                  style={styles.catCard}
                  onPress={() => pick(w)}
                  testID={`wf-catalog-${w.id}`}
                  data-testid={`wf-catalog-${w.id}`}
                >
                  <View style={styles.catIcon}><Ionicons name="document-text" size={22} color={Colors.primary} /></View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.catTitle}>{w.name}</Text>
                    <Text style={styles.catSub}>{w.request_type} · {w.step_count} approval step(s)</Text>
                    {!!w.description && <Text style={styles.catDesc}>{w.description}</Text>}
                  </View>
                  <Ionicons name="chevron-forward" size={20} color={Colors.dustyLavender} />
                </TouchableOpacity>
              ))}
            </>
          )
        ) : (
          <>
            <View style={styles.fieldWrap}>
              <Text style={styles.fieldLabel}>Title / Summary</Text>
              <TextInput
                style={styles.input}
                value={title}
                onChangeText={setTitle}
                placeholder={selected.request_type}
                placeholderTextColor={Colors.textDisabled}
                testID="wf-request-title"
                // @ts-ignore
                data-testid="wf-request-title"
              />
            </View>
            {(selected.form_fields || []).map(renderField)}
            <TouchableOpacity
              style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
              onPress={submit}
              disabled={submitting}
              testID="wf-submit-request"
              data-testid="wf-submit-request"
            >
              {submitting ? <ActivityIndicator color={Colors.white} /> : (
                <>
                  <Ionicons name="send" size={18} color={Colors.white} />
                  <Text style={styles.submitText}>Submit Request</Text>
                </>
              )}
            </TouchableOpacity>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  content: { flex: 1, padding: 20 },
  sectionLabel: { fontSize: 14, fontWeight: '700', color: Colors.textSecondary, marginBottom: 12 },
  catCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.white, borderRadius: 14, padding: 16, marginBottom: 12, ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }, default: { elevation: 2 } }) },
  catIcon: { width: 44, height: 44, borderRadius: 12, backgroundColor: Colors.primaryLighter + '55', alignItems: 'center', justifyContent: 'center' },
  catTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  catSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  catDesc: { fontSize: 13, color: Colors.textSecondary, marginTop: 4 },
  fieldWrap: { marginBottom: 18 },
  fieldLabel: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8 },
  input: { backgroundColor: Colors.white, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 12, fontSize: 15, color: Colors.textPrimary },
  optionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  option: { paddingVertical: 8, paddingHorizontal: 14, borderRadius: 20, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.white },
  optionActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  optionText: { color: Colors.textPrimary, fontSize: 13, fontWeight: '600' },
  optionTextActive: { color: Colors.white },
  submitBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.primary, paddingVertical: 15, borderRadius: 12, marginTop: 8 },
  submitText: { color: Colors.white, fontWeight: '700', fontSize: 16 },
  empty: { alignItems: 'center', marginTop: 60, gap: 12 },
  emptyText: { color: Colors.textSecondary, fontSize: 14, textAlign: 'center' },
});
