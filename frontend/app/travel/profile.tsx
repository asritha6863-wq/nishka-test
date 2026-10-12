/** pt.353 — my traveler profile: passport block saved once, auto-fills every request; passport / visa copies */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, notify, openFile, postFile, TRAVEL_BLUE, ddmmyyyy } from '../../components/travel/shared';
import { ProfileForm, EMPTY_PROFILE, cleanProfile, Profile } from '../../components/travel/ProfileForm';

export default function TravelProfile() {
  const [data, setData] = useState<any>(null);
  const [p, setP] = useState<Profile>(EMPTY_PROFILE);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const load = async () => { try { const r = await api.get('/travel/profile'); setData(r.data); setP({ ...EMPTY_PROFILE, ...(r.data.profile || {}) }); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load'); } };
  useEffect(() => { load(); }, []);
  const save = async () => {
    setSaving(true);
    try { const r = await api.put('/travel/profile', cleanProfile(p)); setData(r.data); setP({ ...EMPTY_PROFILE, ...(r.data.profile || {}) }); notify('Saved', 'Your traveler profile is saved — it will auto-fill your next request.'); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setSaving(false); }
  };
  const upload = async (kind: 'passport' | 'visa' | 'id') => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(kind);
      await postFile(`/travel/profile/files?kind=${kind}`, r.assets[0].uri, r.assets[0].name, r.assets[0].mimeType || 'application/pdf');
      await load();
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload'); } finally { setBusy(null); }
  };
  if (!data) return <SafeAreaView style={st.container}><ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /></SafeAreaView>;
  const files: any[] = data.files || [];
  return (
    <SafeAreaView style={st.container} testID="travel-profile">
      <View style={st.header}><BackButton testID="travel-profile-back" /><View style={{ flex: 1 }}><Text style={st.headerTitle}>My traveler profile</Text><Text style={st.headerSub}>{data.name} · {data.employee_id} · {data.department || '—'} · {data.country}</Text></View></View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        {data.source === 'employee_master' && <View style={st.info}><Text style={st.infoTxt}>Pre-filled from your HR record — check every field against your passport and save.</Text></View>}
        {data.missing?.length > 0 && <View style={st.warn}><Text style={st.warnTxt}>Missing: {data.missing.map((m: string) => m.replace(/_/g, ' ')).join(', ')}</Text></View>}
        <View style={st.card}><ProfileForm p={p} onChange={setP} testID="profile" /></View>
        <TouchableOpacity style={st.btn} onPress={save} disabled={saving} testID="profile-save"><Ionicons name="save-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{saving ? 'Saving…' : 'Save profile'}</Text></TouchableOpacity>
        <View style={st.card}>
          <Text style={st.section}>Passport / visa / ID copies</Text>
          {files.length === 0 && <Text style={{ fontSize: 12.5, color: Colors.textSecondary }}>No copies yet (PDF or photo).</Text>}
          {files.map((f) => (
            <TouchableOpacity key={f.file_id} style={st.row} onPress={() => openFile(f.file_id)} testID={`profile-file-${f.file_id}`}>
              <Ionicons name="document-text-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13, color: Colors.textPrimary }}>{f.kind} · {f.name}</Text><Text style={{ fontSize: 11, color: Colors.textSecondary }}>{ddmmyyyy(f.at)}</Text>
            </TouchableOpacity>
          ))}
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            {(['passport', 'visa', 'id'] as const).map((k) => (
              <TouchableOpacity key={k} style={st.btnGhost} onPress={() => upload(k)} disabled={!!busy} testID={`profile-upload-${k}`}><Ionicons name="cloud-upload-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{busy === k ? 'Uploading…' : `Upload ${k} copy`}</Text></TouchableOpacity>
            ))}
          </View>
        </View>
        <Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>Passport, date of birth and ID numbers are encrypted and visible only to you, the travel desk and admins.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}
