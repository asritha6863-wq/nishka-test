/** pt.634 — documents on a leave request: the medical certificate for sick leave, the ticket for annual leave.
 *  One block for the request form (files wait for the request), My Leaves (add / remove while pending) and the approver (view). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Linking, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api, authedUrl, refreshDownloadToken } from '../../services/api';
import { postFile } from '../assets/AssetFilesCard';
import { apiBase } from '../assets/shared';
import { showAlert } from '../../utils/dialog';

export type Need = 'send' | 'approve' | 'none';
export type LeaveFile = { file_id: string; name: string; size: number; content_type: string; at: string; by?: string; by_name?: string; kind?: string };
export type DocState = { need: Need; label: string; count: number; missing: boolean };
export type DocRule = { leave_type: string; name: string; need: Need; label: string };

const EXT: Record<string, string> = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/heic': 'heic', 'image/heif': 'heif', 'application/pdf': 'pdf' };
const kb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const withExt = (name: string, type: string) => (/\.[a-z0-9]{3,4}$/i.test(name) ? name : `${name}.${EXT[type] || 'jpg'}`);

export async function pick(source: 'camera' | 'file'): Promise<{ uri: string; name: string; type: string } | null> {
  if (source === 'camera') {
    const { status } = await ImagePicker.requestCameraPermissionsAsync();
    if (status !== 'granted') { showAlert('Permission', 'Camera permission is needed to take a photo.'); return null; }
    const r = await ImagePicker.launchCameraAsync({ quality: 0.7 });
    if (r.canceled || !r.assets?.[0]) return null;
    const a = r.assets[0];
    return { uri: a.uri, name: withExt((a as any).fileName || `photo_${Date.now()}`, a.mimeType || 'image/jpeg'), type: a.mimeType || 'image/jpeg' };
  }
  const r = await DocumentPicker.getDocumentAsync({ type: ['image/*', 'application/pdf'], copyToCacheDirectory: true, multiple: false });
  if (r.canceled || !r.assets?.[0]) return null;
  const a = r.assets[0];
  return { uri: a.uri, name: withExt(a.name || `document_${Date.now()}`, a.mimeType || ''), type: a.mimeType || 'application/octet-stream' };
}

export async function openLeaveFile(f: LeaveFile) {
  await refreshDownloadToken();
  const u = authedUrl(`${apiBase()}/leave/files/${f.file_id}`);
  if (Platform.OS === 'web') window.open(u, '_blank', 'noopener'); else Linking.openURL(u).catch(() => {});
}

type Props = {
  tid: string; files: LeaveFile[]; doc?: DocState | null; leaveId?: string; who?: string;
  canAdd: boolean; canRemove?: boolean; max?: number; onAdded: (f: LeaveFile) => void; onRemoved?: (fileId: string) => void;
};

export function LeaveDocs({ tid, files, doc, leaveId, who, canAdd, canRemove, max = 5, onAdded, onRemoved }: Props) {
  const [busy, setBusy] = useState('');
  const label = doc?.label || 'Document';
  const add = async (source: 'camera' | 'file') => {
    try {
      const p = await pick(source);
      if (!p) return;
      setBusy('add');
      onAdded(await postFile(`/leave/files${leaveId ? `?leave_id=${encodeURIComponent(leaveId)}` : ''}`, p.uri, p.name, p.type));
    } catch (e: any) { showAlert('Upload failed', e?.response?.data?.detail || 'Could not upload the file — please try again.'); }
    finally { setBusy(''); }
  };
  const remove = async (f: LeaveFile) => {
    setBusy(f.file_id);
    try { await api.post(`/leave/files/${f.file_id}/remove`); onRemoved?.(f.file_id); }
    catch (e: any) { showAlert('Not removed', e?.response?.data?.detail || 'Please try again.'); }
    finally { setBusy(''); }
  };
  const missing = !files.some((f) => f.kind !== 'return_ticket') && !!doc && doc.need !== 'none';   // pt.635 — a return ticket is not the leave's own document
  return (
    <View style={s.box} testID={tid}>
      {missing && (
        <View style={s.missing} testID={`${tid}-missing`}>
          <Ionicons name="alert-circle" size={15} color="#B91C1C" />
          <Text style={s.missingTxt}>{leaveId
            ? `${label} missing — this request cannot be approved until ${who || 'you'} upload${who ? 's' : ''} it.`
            : doc!.need === 'send' ? `${label} is required — the request cannot be sent without it.` : `${label} is needed — the request cannot be approved until it is uploaded.`}</Text>
        </View>
      )}
      {files.map((f) => (
        <View key={f.file_id} style={s.file} testID={`${tid}-file-${f.file_id}`}>
          <Ionicons name={f.content_type === 'application/pdf' ? 'document-text-outline' : 'image-outline'} size={18} color={Colors.primary} />
          <View style={{ flex: 1 }}>
            <Text style={s.name} numberOfLines={1}>{f.name}</Text>
            <Text style={s.meta}>{f.kind === 'return_ticket' ? 'Return ticket · ' : ''}{kb(f.size)}{f.by_name ? ` · ${f.by_name}` : ''}</Text>
          </View>
          <TouchableOpacity onPress={() => openLeaveFile(f)} style={s.link} testID={`${tid}-view-${f.file_id}`}><Text style={s.linkTxt}>View</Text></TouchableOpacity>
          {canRemove && (
            <TouchableOpacity onPress={() => remove(f)} disabled={!!busy} style={s.x} testID={`${tid}-remove-${f.file_id}`}>
              {busy === f.file_id ? <ActivityIndicator size="small" color="#B91C1C" /> : <Ionicons name="close-circle" size={20} color="#B91C1C" />}
            </TouchableOpacity>
          )}
        </View>
      ))}
      {canAdd && files.length < max && (
        <View style={s.row}>
          {Platform.OS !== 'web' && (
            <TouchableOpacity onPress={() => add('camera')} disabled={!!busy} style={s.btn} testID={`${tid}-camera`}>
              <Ionicons name="camera-outline" size={16} color="#fff" /><Text style={s.btnTxt}>Take photo</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity onPress={() => add('file')} disabled={!!busy} style={[s.btn, Platform.OS !== 'web' && s.btnAlt]} testID={`${tid}-add`}>
            {busy === 'add' ? <ActivityIndicator size="small" color={Platform.OS !== 'web' ? Colors.primary : '#fff'} />
              : <Ionicons name="attach" size={16} color={Platform.OS !== 'web' ? Colors.primary : '#fff'} />}
            <Text style={[s.btnTxt, Platform.OS !== 'web' && { color: Colors.primary }]}>{busy === 'add' ? 'Uploading…' : files.length ? 'Add another photo or PDF' : 'Attach photo or PDF'}</Text>
          </TouchableOpacity>
        </View>
      )}
      {canAdd && <Text style={s.hint}>Photo or PDF, up to 10 MB each, {max} files at most.</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: 8 },
  missing: { flexDirection: 'row', gap: 6, alignItems: 'flex-start', backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: '#FECACA' },
  missingTxt: { flex: 1, fontSize: 12.5, color: '#B91C1C', fontWeight: '600', lineHeight: 18 },
  file: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#F8FAFC', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: Colors.border },
  name: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  meta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  link: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.primary },
  linkTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  x: { padding: 2 },
  row: { flexDirection: 'row', gap: 8, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, borderWidth: 1, borderColor: Colors.primary, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9 },
  btnAlt: { backgroundColor: '#fff' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  hint: { fontSize: 11, color: Colors.textSecondary },
});
