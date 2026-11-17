import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Linking } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { api, authedUrl, refreshDownloadToken } from '../../services/api';
import { postFile } from '../assets/AssetFilesCard';
import { apiBase } from '../assets/shared';

// pt.535 — sick note photo within 48 h (staff upload; managers / HR view; HR restores pay for a day marked unpaid)
export type SickNote = { note_id: string; employee_id: string; name?: string; branch: string; date: string; date_to?: string; status: string; due_at: string; late?: boolean; unpaid_marked?: boolean; pay_restored?: boolean; file?: { name: string } | null; can: Record<string, boolean> };

const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); };
const left = (iso: string) => { const h = Math.round((new Date(iso).getTime() - Date.now()) / 36e5); return h > 0 ? `${h} h left` : 'deadline passed'; };
const STATUS: Record<string, [string, string]> = { awaiting: ['#B45309', 'photo needed'], overdue: ['#B91C1C', 'not uploaded in 48 h — day unpaid'], uploaded: ['#047857', 'uploaded'] };

export function SickNoteCard({ notes, employeeId, onChanged, hr }: { notes: SickNote[]; employeeId: string; onChanged: () => void; hr?: boolean }) {
  const [busy, setBusy] = useState('');
  if (!notes.length) return null;
  const upload = async (n: SickNote, source: 'camera' | 'library') => {
    try {
      if (Platform.OS !== 'web') {
        const { status } = source === 'camera' ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (status !== 'granted') { showAlert('Permission', 'Camera / photo permission is needed.'); return; }
      }
      const r = source === 'camera' && Platform.OS !== 'web' ? await ImagePicker.launchCameraAsync({ quality: 0.7 }) : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.7 });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(n.note_id);
      const a = r.assets[0];
      const res = await postFile(`/duty-roster/sick-notes/${n.note_id}/upload?employee_id=${employeeId}`, a.uri, (a as any).fileName || `sick_note_${Date.now()}.jpg`, a.mimeType || 'image/jpeg');
      showAlert('Thank you', res?.late ? 'Uploaded after 48 h — HR has been told and can restore the pay.' : 'Sick note uploaded — the day counts as sick leave.');
      onChanged();
    } catch (e: any) { showAlert('Upload failed', e?.response?.data?.detail || 'Could not upload the photo'); } finally { setBusy(''); }
  };
  const view = async (n: SickNote) => {
    await refreshDownloadToken();
    const u = authedUrl(`${apiBase()}/duty-roster/sick-notes/${n.note_id}/file?employee_id=${employeeId}`);
    if (Platform.OS === 'web') window.open(u, '_blank', 'noopener'); else Linking.openURL(u).catch(() => {});
  };
  const restore = async (n: SickNote) => {
    if (!(await confirmDialog('Restore pay?', `${n.name}'s ${dd(n.date)} becomes paid sick leave again on the attendance sheet.`, 'Restore'))) return;
    setBusy(n.note_id);
    try { await api.post(`/duty-roster/sick-notes/${n.note_id}/restore-pay`, { employee_id: employeeId }); showAlert('Pay restored', `${n.name}'s ${dd(n.date)} now counts as paid sick leave.`); onChanged(); }
    catch (e: any) { showAlert('Not restored', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(''); }
  };
  return (
    <View style={styles.card} testID="sick-notes-card">
      <View style={styles.titleRow}><Ionicons name="medkit-outline" size={16} color="#B91C1C" /><Text style={styles.title}>{hr ? 'Sick days marked unpaid' : 'Sick note'}</Text></View>
      {notes.map((n) => {
        const st = n.pay_restored ? ['#047857', 'pay restored'] : STATUS[n.status] || ['#64748B', n.status];
        return (
          <View key={n.note_id} style={styles.row} testID={`sick-note-${n.note_id}`}>
            <Text style={styles.head}>{hr ? `${n.name} · ${n.branch} · ` : ''}{dd(n.date)}{n.date_to && n.date_to !== n.date ? ` – ${dd(n.date_to)}` : ''}</Text>
            <Text style={[styles.status, { color: st[0] }]} testID={`sick-note-status-${n.note_id}`}>{st[1]}{n.status === 'awaiting' ? ` · ${left(n.due_at)}` : ''}{n.late && n.status === 'uploaded' ? ' (after 48 h)' : ''}</Text>
            <View style={styles.actions}>
              {n.can.upload && !hr && <TouchableOpacity disabled={!!busy} style={styles.btn} onPress={() => upload(n, 'camera')} testID={`sick-note-camera-${n.note_id}`}><Ionicons name="camera-outline" size={14} color="#fff" /><Text style={styles.btnText}>{busy === n.note_id ? 'Uploading…' : 'Take photo'}</Text></TouchableOpacity>}
              {n.can.upload && !hr && Platform.OS !== 'web' && <TouchableOpacity disabled={!!busy} style={[styles.btn, styles.btnOutline]} onPress={() => upload(n, 'library')} testID={`sick-note-gallery-${n.note_id}`}><Ionicons name="images-outline" size={14} color="#B91C1C" /><Text style={[styles.btnText, { color: '#B91C1C' }]}>From gallery</Text></TouchableOpacity>}
              {n.can.view && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => view(n)} testID={`sick-note-view-${n.note_id}`}><Ionicons name="eye-outline" size={14} color="#334155" /><Text style={[styles.btnText, { color: '#334155' }]}>View photo</Text></TouchableOpacity>}
              {hr && n.can.restore_pay && <TouchableOpacity disabled={!!busy} style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => restore(n)} testID={`sick-note-restore-${n.note_id}`}><Text style={styles.btnText}>Restore pay</Text></TouchableOpacity>}
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#FECACA', padding: 12, marginBottom: 14 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 2 },
  title: { fontSize: 13, fontWeight: '800', color: '#B91C1C' },
  row: { paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  head: { fontSize: 13.5, fontWeight: '700', color: '#1E293B' },
  status: { fontSize: 11.5, fontWeight: '800', marginTop: 3 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 8, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, borderRadius: 999, paddingHorizontal: 13, paddingVertical: 7, backgroundColor: '#B91C1C' },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
