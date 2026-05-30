/**
 * SOP Knowledge Base — Upload page (v213.89).
 *
 * Two upload paths the user signed off on (Option 4c + 4d):
 *   • Paste structured content — title + steps; one SOP at a time.
 *   • Upload PDF / DOCX / TXT — Emergent LLM (Gemini-2.5-flash) parses
 *     the file into `{title, description, steps[]}` and saves as a
 *     draft for the uploader to review.
 *
 * Visibility selector lets the uploader cap who can see the SOP
 * (cascade: employee / manager / director / superadmin).
 */
import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Alert,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

const VIS_OPTIONS = [
  {value: 'employee',   label: 'Everyone (Employees+)',  hint: 'Visible to all roles'},
  {value: 'manager',    label: 'Managers and above',     hint: 'Hidden from employees'},
  {value: 'director',   label: 'Directors and above',    hint: 'Hidden from employees + managers'},
  {value: 'superadmin', label: 'SuperAdmin only',        hint: 'Hidden from everyone except superadmins'},
];

export default function SOPKBUpload() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [mode, setMode] = useState<'paste' | 'doc'>('paste');

  // Paste form state
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [department, setDepartment] = useState('Sales');
  const [category, setCategory] = useState('General');
  const [visibility, setVisibility] = useState('employee');
  const [stepsText, setStepsText] = useState('');  // user pastes multi-line; we parse
  const [tags, setTags] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Doc upload state
  const [pickedFile, setPickedFile] = useState<{name: string; size: number; bytes: any} | null>(null);
  const [docDept, setDocDept] = useState('Sales');
  const [docVis, setDocVis] = useState('employee');
  const [docUploading, setDocUploading] = useState(false);

  const parseSteps = (text: string) => {
    // Expected format per line: "Action :: Detail" OR just "Action".
    // Numbering at the start (e.g. "1.", "1)") is stripped.
    const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
    const steps: any[] = [];
    let i = 1;
    for (const line of lines) {
      const stripped = line.replace(/^\d+[\.\)]\s*/, '').trim();
      if (!stripped) continue;
      let action = stripped;
      let detail = '';
      if (stripped.includes('::')) {
        const [a, ...rest] = stripped.split('::');
        action = a.trim();
        detail = rest.join('::').trim();
      } else if (stripped.includes(' - ')) {
        const idx = stripped.indexOf(' - ');
        action = stripped.slice(0, idx).trim();
        detail = stripped.slice(idx + 3).trim();
      }
      steps.push({step_no: i++, action, detail});
    }
    return steps;
  };

  const submitPaste = async () => {
    if (!user?.employee_id) return;
    if (!title.trim()) { Alert.alert('Title required'); return; }
    const steps = parseSteps(stepsText);
    if (steps.length === 0) { Alert.alert('No steps', 'Add at least one step.'); return; }
    setSubmitting(true);
    try {
      const r = await api.post('/sop-kb/upload-batch', {
        employee_id: user.employee_id,
        sops: [{
          title: title.trim(),
          description: description.trim(),
          department: department.trim() || 'General',
          category: category.trim() || 'General',
          visibility_level: visibility,
          tags: tags.split(',').map(t => t.trim()).filter(Boolean),
          steps,
        }],
      });
      const ok = r.data?.uploaded > 0;
      if (ok) {
        Alert.alert('SOP saved', `Saved as ${r.data?.results?.[0]?.code}.`);
        setTitle(''); setDescription(''); setStepsText(''); setTags('');
      } else {
        Alert.alert('Save failed', r.data?.results?.[0]?.error || 'Unknown error.');
      }
    } catch (e: any) {
      Alert.alert('Save failed', e?.response?.data?.detail || e?.message || 'Could not save.');
    } finally {
      setSubmitting(false);
    }
  };

  const pickDoc = async () => {
    if (Platform.OS === 'web') {
      // Web: use a hidden file input
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.pdf,.docx,.txt';
      input.onchange = (e: any) => {
        const f = e.target.files?.[0];
        if (!f) return;
        setPickedFile({name: f.name, size: f.size, bytes: f});
      };
      input.click();
    } else {
      Alert.alert('Use web for now', 'Native file picker — coming soon. Open the app on web to upload PDF/DOCX.');
    }
  };

  const submitDoc = async () => {
    if (!user?.employee_id || !pickedFile) return;
    setDocUploading(true);
    try {
      const fd = new FormData();
      fd.append('employee_id', user.employee_id);
      fd.append('department', docDept);
      fd.append('visibility_level', docVis);
      // pickedFile.bytes is a `File` on web, ready to append.
      fd.append('file', pickedFile.bytes);
      const r = await api.post('/sop-kb/upload-doc', fd, {
        headers: {'Content-Type': 'multipart/form-data'},
        timeout: 90000,  // LLM extraction can take a while
      });
      setPickedFile(null);
      const msg = `${r.data?.title || 'SOP'} — ${r.data?.steps_count || 0} steps extracted. Review the draft to publish it.`;
      if (Platform.OS === 'web') {
        const goReview = typeof window !== 'undefined'
          ? window.confirm(`SOP draft created\n\n${msg}\n\nReview it now?`)
          : true;
        if (goReview) router.push('/sop-kb/review' as any);
      } else {
        Alert.alert('SOP draft created', msg, [
          { text: 'Later', style: 'cancel' },
          { text: 'Review now', onPress: () => router.push('/sop-kb/review' as any) },
        ]);
      }
    } catch (e: any) {
      Alert.alert('Upload failed', e?.response?.data?.detail || e?.message || 'Could not parse document.');
    } finally {
      setDocUploading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>📤 Upload SOP</Text>
      </View>

      {/* Mode toggle */}
      <View style={styles.modeStrip}>
        <TouchableOpacity
          style={[styles.modeBtn, mode === 'paste' && styles.modeBtnActive]}
          onPress={() => setMode('paste')}
          testID="sop-kb-upload-mode-paste"
        >
          <Ionicons name="create-outline" size={18} color={mode === 'paste' ? '#FFF' : '#374151'} />
          <Text style={[styles.modeBtnText, mode === 'paste' && {color: '#FFF'}]}>Paste content</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.modeBtn, mode === 'doc' && styles.modeBtnActive]}
          onPress={() => setMode('doc')}
          testID="sop-kb-upload-mode-doc"
        >
          <Ionicons name="document-attach-outline" size={18} color={mode === 'doc' ? '#FFF' : '#374151'} />
          <Text style={[styles.modeBtnText, mode === 'doc' && {color: '#FFF'}]}>Upload PDF/DOCX</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={{flex: 1}} contentContainerStyle={{padding: 16, paddingBottom: 60}}>
        {mode === 'paste' ? (
          <View style={{gap: 12}}>
            <Field label="Title *" value={title} onChangeText={setTitle} placeholder="e.g. Sales Return — Gold Jewellery" testID="sop-kb-paste-title" />
            <Field label="Description" value={description} onChangeText={setDescription} placeholder="1-2 sentence summary" testID="sop-kb-paste-desc" multiline />
            <View style={{flexDirection: 'row', gap: 8}}>
              <View style={{flex: 1}}>
                <Field label="Department" value={department} onChangeText={setDepartment} placeholder="Sales / Stock / HR" testID="sop-kb-paste-dept" />
              </View>
              <View style={{flex: 1}}>
                <Field label="Category" value={category} onChangeText={setCategory} placeholder="Returns / Onboarding" testID="sop-kb-paste-cat" />
              </View>
            </View>
            <Field label="Tags (comma-separated)" value={tags} onChangeText={setTags} placeholder="gold, return, sales" testID="sop-kb-paste-tags" />
            <VisibilityPicker value={visibility} onChange={setVisibility} testID="sop-kb-paste-vis" />
            <View>
              <Text style={styles.fieldLabel}>Steps *</Text>
              <Text style={styles.fieldHint}>
                One step per line. Use <Text style={{fontWeight: '700'}}>::</Text> to separate action from detail.
                Example:{'\n'}
                <Text style={{fontFamily: 'monospace', fontSize: 11}}>1. Verify invoice :: Confirm matching customer.</Text>
              </Text>
              <TextInput
                value={stepsText}
                onChangeText={setStepsText}
                multiline
                numberOfLines={10}
                style={[styles.input, {minHeight: 200, fontFamily: Platform.OS === 'web' ? 'monospace' : undefined}]}
                placeholder={"1. Verify original invoice :: Confirm customer details match\n2. Test purity :: Use the assayer machine\n3. Process refund :: Same payment method as original"}
                placeholderTextColor="#9CA3AF"
                testID="sop-kb-paste-steps"
              />
            </View>
            <TouchableOpacity
              style={[styles.submitBtn, submitting && {opacity: 0.6}]}
              onPress={submitPaste}
              disabled={submitting}
              testID="sop-kb-paste-submit"
            >
              {submitting ? <ActivityIndicator color="#FFF" /> : <Text style={styles.submitBtnText}>Save SOP</Text>}
            </TouchableOpacity>
          </View>
        ) : (
          <View style={{gap: 12}}>
            <Text style={styles.helpBanner}>
              📄 Pick a PDF, DOCX or TXT file — Gemini will extract the procedure into structured steps.
              The result is saved as a <Text style={{fontWeight: '700'}}>draft</Text> for you to review before publishing.
            </Text>
            <View style={{flexDirection: 'row', gap: 8}}>
              <View style={{flex: 1}}>
                <Field label="Department" value={docDept} onChangeText={setDocDept} placeholder="Sales / HR / Stock" testID="sop-kb-doc-dept" />
              </View>
            </View>
            <VisibilityPicker value={docVis} onChange={setDocVis} testID="sop-kb-doc-vis" />
            <TouchableOpacity
              style={styles.pickDocBtn}
              onPress={pickDoc}
              testID="sop-kb-doc-pick"
            >
              <Ionicons name="cloud-upload-outline" size={22} color="#7E1B27" />
              <Text style={styles.pickDocText}>
                {pickedFile ? pickedFile.name : 'Choose file (PDF / DOCX / TXT)'}
              </Text>
              {pickedFile && (
                <Text style={styles.pickDocSize}>{(pickedFile.size / 1024).toFixed(0)} KB</Text>
              )}
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.submitBtn, (!pickedFile || docUploading) && {opacity: 0.5}]}
              onPress={submitDoc}
              disabled={!pickedFile || docUploading}
              testID="sop-kb-doc-submit"
            >
              {docUploading ? (
                <View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}>
                  <ActivityIndicator color="#FFF" />
                  <Text style={styles.submitBtnText}>Extracting steps via Gemini…</Text>
                </View>
              ) : (
                <Text style={styles.submitBtnText}>Extract & Save as Draft</Text>
              )}
            </TouchableOpacity>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function Field({label, value, onChangeText, placeholder, multiline, testID}: any) {
  return (
    <View>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor="#9CA3AF"
        multiline={multiline}
        style={[styles.input, multiline && {minHeight: 60, textAlignVertical: 'top'}]}
        testID={testID}
      />
    </View>
  );
}

function VisibilityPicker({value, onChange, testID}: any) {
  return (
    <View>
      <Text style={styles.fieldLabel}>🔒 Who can see this?</Text>
      {VIS_OPTIONS.map(o => (
        <TouchableOpacity
          key={o.value}
          style={[styles.visRow, value === o.value && styles.visRowActive]}
          onPress={() => onChange(o.value)}
          testID={`${testID}-${o.value}`}
        >
          <View style={[styles.visRadio, value === o.value && styles.visRadioActive]}>
            {value === o.value && <View style={styles.visRadioDot} />}
          </View>
          <View style={{flex: 1}}>
            <Text style={styles.visLabel}>{o.label}</Text>
            <Text style={styles.visHint}>{o.hint}</Text>
          </View>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {flex: 1, backgroundColor: '#F9FAFB'},
  header: {flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: '#E5E7EB'},
  headerTitle: {fontSize: 18, fontWeight: '700', color: '#111827', marginLeft: 8},
  modeStrip: {flexDirection: 'row', padding: 12, gap: 8},
  modeBtn: {flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 10, borderRadius: 10, backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E5E7EB'},
  modeBtnActive: {backgroundColor: '#7E1B27', borderColor: '#7E1B27'},
  modeBtnText: {fontSize: 13, fontWeight: '700', color: '#374151'},
  fieldLabel: {fontSize: 13, fontWeight: '700', color: '#374151', marginBottom: 4},
  fieldHint: {fontSize: 11, color: '#6B7280', marginBottom: 6, lineHeight: 16},
  input: {backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: '#111827'},
  submitBtn: {backgroundColor: '#7E1B27', paddingVertical: 14, borderRadius: 10, alignItems: 'center', marginTop: 8},
  submitBtnText: {color: '#FFF', fontSize: 14, fontWeight: '700'},
  helpBanner: {backgroundColor: '#FEF3C7', padding: 12, borderRadius: 8, fontSize: 12, color: '#92400E', lineHeight: 18},
  pickDocBtn: {flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 16, paddingHorizontal: 16, backgroundColor: '#FFF', borderRadius: 10, borderWidth: 2, borderStyle: 'dashed', borderColor: '#7E1B27'},
  pickDocText: {flex: 1, fontSize: 14, fontWeight: '600', color: '#1F2937'},
  pickDocSize: {fontSize: 12, color: '#6B7280'},
  visRow: {flexDirection: 'row', alignItems: 'center', paddingVertical: 8, paddingHorizontal: 10, gap: 10, marginBottom: 4, borderRadius: 8, backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E5E7EB'},
  visRowActive: {borderColor: '#7E1B27', backgroundColor: '#FDF7F9'},
  visRadio: {width: 18, height: 18, borderRadius: 9, borderWidth: 2, borderColor: '#9CA3AF', alignItems: 'center', justifyContent: 'center'},
  visRadioActive: {borderColor: '#7E1B27'},
  visRadioDot: {width: 8, height: 8, borderRadius: 4, backgroundColor: '#7E1B27'},
  visLabel: {fontSize: 13, fontWeight: '700', color: '#1F2937'},
  visHint: {fontSize: 11, color: '#6B7280'},
});
