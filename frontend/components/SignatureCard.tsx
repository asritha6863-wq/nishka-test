/** pt.342 — the handwritten signature printed in this person's box on purchase-order PDFs (Prepared / Checked / Approved by). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';
import Colors from '../constants/Colors';

const notify = (title: string, msg: string) => (Platform.OS === 'web' ? window.alert(`${title}\n\n${msg}`) : Alert.alert(title, msg));

export function SignatureCard({ employeeId, canEdit = true }: { employeeId: string; canEdit?: boolean }) {
  const [src, setSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.get(`/users/${employeeId}/signature`, { responseType: 'blob' });
      const reader = new FileReader();
      reader.onload = () => setSrc(String(reader.result));
      reader.readAsDataURL(r.data);
    } catch { setSrc(null); }
    finally { setLoading(false); }
  }, [employeeId]);
  useEffect(() => { load(); }, [load]);

  const pick = () => {
    if (Platform.OS !== 'web') { notify('Use the web app', 'Please upload your signature from the browser version of Nishka One.'); return; }
    const input = document.createElement('input');
    input.type = 'file'; input.accept = 'image/png,image/jpeg,image/webp';
    input.onchange = async () => {
      const file = input.files?.[0];
      if (!file) return;
      if (file.size > 2 * 1024 * 1024) { notify('Too large', 'Please choose an image under 2 MB.'); return; }
      setBusy(true);
      try {
        const fd = new FormData(); fd.append('file', file);
        await api.post(`/users/${employeeId}/signature`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
        notify('Signature saved', 'It will print in your box on purchase orders from now on.');
        await load();
      } catch (e: any) { notify('Could not upload', e?.response?.data?.detail || 'Please try a PNG or JPG.'); }
      finally { setBusy(false); }
    };
    input.click();
  };
  const remove = async () => {
    setBusy(true);
    try { await api.post(`/users/${employeeId}/signature/remove`); setSrc(null); notify('Removed', 'Your box on purchase orders will be left blank for a wet signature.'); }
    catch (e: any) { notify('Could not remove', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(false); }
  };

  return (
    <View style={styles.card} testID="signature-card">
      <Text style={styles.hint}>Sign on white paper, photograph or scan it, and upload. The background is made transparent automatically. It prints in the <Text style={{ fontWeight: '800' }}>Prepared / Checked / Approved by</Text> box on purchase-order PDFs that name you.</Text>
      <View style={styles.preview} testID="signature-preview">
        {loading ? <ActivityIndicator color={Colors.primary} /> : src ? <Image source={{ uri: src }} style={styles.img} resizeMode="contain" testID="signature-image" /> : <Text style={styles.none} testID="signature-none">No signature uploaded — your box stays blank for a wet signature.</Text>}
      </View>
      {canEdit && (
        <View style={styles.row}>
          <TouchableOpacity style={styles.btn} onPress={pick} disabled={busy} testID="signature-upload-btn">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="cloud-upload-outline" size={15} color="#fff" /><Text style={styles.btnTxt}>{src ? 'Replace signature' : 'Upload signature'}</Text></>}
          </TouchableOpacity>
          {!!src && <TouchableOpacity style={styles.ghost} onPress={remove} disabled={busy} testID="signature-remove-btn"><Text style={styles.ghostTxt}>Remove</Text></TouchableOpacity>}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: '#EEE' },
  hint: { fontSize: 12, color: '#888', lineHeight: 17, marginBottom: 10 },
  preview: { height: 110, borderRadius: 10, borderWidth: 1, borderStyle: 'dashed', borderColor: '#D1D5DB', backgroundColor: '#FAFAFA', alignItems: 'center', justifyContent: 'center', padding: 8 },
  img: { width: '100%', height: '100%' },
  none: { fontSize: 12, color: '#9CA3AF', textAlign: 'center' },
  row: { flexDirection: 'row', gap: 8, marginTop: 10, alignItems: 'center' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, paddingHorizontal: 14, paddingVertical: 9, borderRadius: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { paddingHorizontal: 12, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: '#FECACA' },
  ghostTxt: { color: '#B91C1C', fontWeight: '800', fontSize: 13 },
});
