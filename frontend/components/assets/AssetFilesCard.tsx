/** pt.310 — device photos (IT or the holder) + purchase invoice (IT) on an asset; Emergent object storage */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, ActivityIndicator, Platform, Linking } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api, authedUrl, refreshDownloadToken } from '../../services/api';
import { ASSET_TEAL, apiBase, ddmmyyyy, notify } from './shared';

export interface AssetFile { file_id: string; kind: 'photo' | 'invoice'; name: string; size: number; content_type: string; at: string; uploaded_by?: { name: string }; is_image: boolean; can_delete: boolean }

const MAX = 5;

export async function postFile(path: string, uri: string, name: string, type: string) {
  const fd = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    fd.append('file', new File([blob], name, { type: type || blob.type || 'application/octet-stream' }));
  } else fd.append('file', { uri, name, type: type || 'application/octet-stream' } as any);
  return (await api.post(path, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d })).data;
}

export const AssetFilesCard = ({ assetId, files, canPhoto, canInvoice, onChange }: { assetId: string; files: AssetFile[]; canPhoto: boolean; canInvoice: boolean; onChange: () => void }) => {
  const [busy, setBusy] = useState<string | null>(null);
  const [tk, setTk] = useState(0);
  useEffect(() => { refreshDownloadToken().then(() => setTk((n) => n + 1)); }, [files.length]);
  const url = (f: AssetFile) => authedUrl(`${apiBase()}/assets/files/${f.file_id}`);
  const open = (f: AssetFile) => { const u = url(f); if (Platform.OS === 'web') window.open(u, '_blank', 'noopener'); else Linking.openURL(u).catch(() => {}); };
  const full = files.length >= MAX;

  const upload = async (kind: 'photo' | 'invoice', picked: { uri: string; name: string; type: string }) => {
    setBusy(kind);
    try { await postFile(`/assets/${assetId}/files?kind=${kind}`, picked.uri, picked.name, picked.type); onChange(); }
    catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload the file'); }
    finally { setBusy(null); }
  };
  const takePhoto = async (source: 'camera' | 'library') => {
    try {
      if (Platform.OS !== 'web') {
        const { status } = source === 'camera' ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (status !== 'granted') { notify('Permission', 'Camera / photo permission is needed.'); return; }
      }
      const r = source === 'camera' && Platform.OS !== 'web'
        ? await ImagePicker.launchCameraAsync({ quality: 0.7 })
        : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.7 });
      if (!r.canceled && r.assets?.[0]) await upload('photo', { uri: r.assets[0].uri, name: (r.assets[0] as any).fileName || `photo_${Date.now()}.jpg`, type: r.assets[0].mimeType || 'image/jpeg' });
    } catch { notify('Error', 'Could not open the camera / photo library.'); }
  };
  const pickInvoice = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (!r.canceled && r.assets?.[0]) await upload('invoice', { uri: r.assets[0].uri, name: r.assets[0].name, type: r.assets[0].mimeType || 'application/pdf' });
    } catch { notify('Error', 'Could not open the file picker.'); }
  };
  const remove = async (f: AssetFile) => {
    const ok = Platform.OS === 'web' ? window.confirm(`Remove ${f.name}?`) : true;
    if (!ok) return;
    setBusy(f.file_id);
    try { await api.delete(`/assets/${assetId}/files/${f.file_id}`); onChange(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not remove the file'); }
    finally { setBusy(null); }
  };

  return (
    <View style={styles.card} testID="asset-files-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <Text style={styles.title}>Photos & invoice <Text style={styles.count}>({files.length}/{MAX})</Text></Text>
      </View>
      {files.length === 0 && <Text style={styles.empty} testID="asset-files-empty">No photos or invoice yet.</Text>}
      <View style={styles.grid}>
        {files.map((f) => (
          <View key={f.file_id} style={styles.tile} testID={`asset-file-${f.file_id}`}>
            <TouchableOpacity onPress={() => open(f)} testID={`asset-file-open-${f.file_id}`}>
              {f.is_image ? <Image key={tk} source={{ uri: url(f) }} style={styles.thumb} resizeMode="cover" /> : (
                <View style={[styles.thumb, styles.pdf]}><Ionicons name="document-text-outline" size={28} color="#B91C1C" /><Text style={styles.pdfTxt}>PDF</Text></View>
              )}
            </TouchableOpacity>
            <View style={[styles.kind, { backgroundColor: f.kind === 'invoice' ? '#B45309' : ASSET_TEAL }]}><Text style={styles.kindTxt}>{f.kind === 'invoice' ? 'Invoice' : 'Photo'}</Text></View>
            <Text style={styles.meta} numberOfLines={1}>{f.uploaded_by?.name?.split(' ')[0] || ''} · {ddmmyyyy(f.at)}</Text>
            {f.can_delete && (
              <TouchableOpacity style={styles.del} onPress={() => remove(f)} disabled={busy === f.file_id} testID={`asset-file-delete-${f.file_id}`}>
                {busy === f.file_id ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="close" size={14} color="#fff" />}
              </TouchableOpacity>
            )}
          </View>
        ))}
      </View>
      {(canPhoto || canInvoice) && !full && (
        <View style={styles.actions}>
          {canPhoto && Platform.OS !== 'web' && <Btn icon="camera-outline" label="Take photo" busy={busy === 'photo'} onPress={() => takePhoto('camera')} testID="asset-file-camera" />}
          {canPhoto && <Btn icon="image-outline" label={Platform.OS === 'web' ? 'Add photo' : 'From gallery'} busy={busy === 'photo'} onPress={() => takePhoto('library')} testID="asset-file-photo" />}
          {canInvoice && <Btn icon="receipt-outline" label="Attach invoice" busy={busy === 'invoice'} onPress={pickInvoice} testID="asset-file-invoice" />}
        </View>
      )}
      {full && (canPhoto || canInvoice) && <Text style={styles.hint}>Maximum {MAX} files — remove one to add another.</Text>}
    </View>
  );
};

const Btn = ({ icon, label, busy, onPress, testID }: { icon: any; label: string; busy: boolean; onPress: () => void; testID: string }) => (
  <TouchableOpacity style={styles.btn} onPress={onPress} disabled={busy} testID={testID}>
    {busy ? <ActivityIndicator size="small" color={ASSET_TEAL} /> : <Ionicons name={icon} size={15} color={ASSET_TEAL} />}<Text style={styles.btnTxt}>{label}</Text>
  </TouchableOpacity>
);

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 14, gap: 10, borderWidth: 1, borderColor: Colors.border },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, textTransform: 'uppercase', letterSpacing: 0.4 },
  count: { color: Colors.textSecondary, fontWeight: '600', textTransform: 'none' },
  empty: { fontSize: 12.5, color: Colors.textSecondary },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  tile: { width: 96 },
  thumb: { width: 96, height: 96, borderRadius: 10, backgroundColor: '#F1F5F9', borderWidth: 1, borderColor: Colors.border },
  pdf: { alignItems: 'center', justifyContent: 'center', gap: 2 },
  pdfTxt: { fontSize: 10, fontWeight: '800', color: '#B91C1C' },
  kind: { position: 'absolute', top: 6, left: 6, borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  kindTxt: { color: '#fff', fontSize: 9.5, fontWeight: '800' },
  meta: { fontSize: 10, color: Colors.textSecondary, marginTop: 4 },
  del: { position: 'absolute', top: 6, right: 6, width: 20, height: 20, borderRadius: 10, backgroundColor: 'rgba(15,23,42,0.75)', alignItems: 'center', justifyContent: 'center' },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: ASSET_TEAL + '66', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  btnTxt: { color: ASSET_TEAL, fontWeight: '700', fontSize: 12 },
  hint: { fontSize: 11.5, color: Colors.textSecondary },
});
