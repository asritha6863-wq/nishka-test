// pt.506 — ticket files: open in a viewer (PDF / photo, never a broken app screen) and attach more from the ticket.
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';

type Att = { attachment_id: string; filename: string; content_type?: string; size?: number; uploaded_at?: string; missing?: boolean };
type Props = { ticketId: string; attachments: Att[]; canAdd: boolean; uploaderId: string; onAdded: () => void };

const MIME: Record<string, string> = { pdf: 'application/pdf', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', gif: 'image/gif' };
const say = (msg: string) => (Platform.OS === 'web' ? window.alert(msg) : Alert.alert('Attachment', msg));

const readBase64Web = async (uri: string) => {
  const blob = await (await fetch(uri)).blob();
  return new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onloadend = () => resolve(String(r.result).split(',')[1] || '');
    r.onerror = reject;
    r.readAsDataURL(blob);
  });
};

export function TicketAttachments({ ticketId, attachments, canAdd, uploaderId, onAdded }: Props) {
  const [busy, setBusy] = useState(false);
  const base = `${api.defaults.baseURL?.replace(/\/api$/, '')}/api/tickets/${ticketId}/attachments`;

  const open = async (a: Att) => {
    if (a.missing) { say(`${a.filename} was lost in an earlier server restart. Please attach it again.`); return; }
    try { await openAuthedUrl(`${base}/${a.attachment_id}`, true); } catch { say('Could not open the file — please try again.'); }
  };

  const add = async () => {
    const res = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], copyToCacheDirectory: true });
    const doc = !res.canceled && res.assets?.[0];
    if (!doc) return;
    const type = doc.mimeType || MIME[(doc.name.split('.').pop() || '').toLowerCase()] || 'application/pdf';
    setBusy(true);
    try {
      if (Platform.OS === 'web') {
        await api.post(`/tickets/${ticketId}/attachments/base64?uploaded_by=${uploaderId}`, { filename: doc.name, content_type: type, base64_data: await readBase64Web(doc.uri) });
      } else {
        const fd = new FormData();
        fd.append('file', { uri: doc.uri, type, name: doc.name } as any);
        await api.post(`/tickets/${ticketId}/attachments?uploaded_by=${uploaderId}`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      }
      onAdded();
    } catch (e: any) {
      say(e?.response?.data?.detail || 'Upload failed — please try again.');
    } finally {
      setBusy(false);
    }
  };

  if (!attachments.length && !canAdd) return null;
  return (
    <View style={s.section} testID="ticket-attachments">
      <Text style={s.title}>Attachments ({attachments.length})</Text>
      {attachments.map((a, i) => (
        <TouchableOpacity key={a.attachment_id || i} style={s.card} onPress={() => open(a)} testID={`ticket-attachment-${i}`}>
          <View style={s.icon}>
            <Ionicons name={a.content_type?.startsWith('image/') ? 'image-outline' : 'document-text-outline'} size={22} color={a.missing ? Colors.textDisabled : Colors.primary} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={[s.name, a.missing && s.lost]} numberOfLines={1}>{a.filename}</Text>
            <Text style={s.meta}>{a.missing ? 'File lost — attach it again' : `${a.size ? `${(a.size / 1024).toFixed(1)} KB · ` : ''}Tap to open`}</Text>
          </View>
          <Ionicons name={a.missing ? 'alert-circle-outline' : 'open-outline'} size={20} color={a.missing ? '#B45309' : Colors.primary} />
        </TouchableOpacity>
      ))}
      {canAdd && (
        <TouchableOpacity style={s.add} onPress={add} disabled={busy} testID="ticket-attach-btn">
          {busy ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="attach-outline" size={18} color={Colors.primary} />}
          <Text style={s.addText}>{busy ? 'Uploading…' : 'Attach PDF or photo'}</Text>
        </TouchableOpacity>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  section: { marginTop: 16, gap: 8 },
  title: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginBottom: 4 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 12, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  icon: { width: 40, height: 40, borderRadius: 10, backgroundColor: Colors.primary + '14', alignItems: 'center', justifyContent: 'center' },
  name: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  lost: { color: Colors.textDisabled, textDecorationLine: 'line-through' },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  add: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 12, borderRadius: 12, borderWidth: 1, borderStyle: 'dashed', borderColor: Colors.primary },
  addText: { color: Colors.primary, fontWeight: '700', fontSize: 14 },
});
