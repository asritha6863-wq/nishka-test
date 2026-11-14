/** pt.342 — the handwritten signature printed in this person's box on purchase-order PDFs (Prepared / Checked / Approved by). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';
import Colors from '../constants/Colors';
import { SignaturePad } from './SignaturePad';

const notify = (title: string, msg: string) => (Platform.OS === 'web' ? window.alert(`${title}\n\n${msg}`) : Alert.alert(title, msg));

export function SignatureCard({ employeeId, canEdit = true, poId, onSaved }: { employeeId: string; canEdit?: boolean; poId?: string; onSaved?: () => void }) {
  const [src, setSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [pad, setPad] = useState(false);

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
        const fd = new FormData(); fd.append('file', file); if (poId) fd.append('po_id', poId);
        await api.post(`/users/${employeeId}/signature`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
        notify('Signature saved', 'It will print in your box on purchase orders from now on.');
        await load(); onSaved?.();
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
  const saveDrawn = async (strokes: { x: number; y: number; w: number }[][], width: number, height: number) => {
    setBusy(true);
    try {
      await api.post(`/users/${employeeId}/signature/draw`, { strokes, width, height, po_id: poId || undefined });
      setPad(false);
      notify('Signature saved', 'It will print in your box on purchase orders from now on.');
      await load(); onSaved?.();
    } catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again.'); }
    finally { setBusy(false); }
  };

  return (
    <View style={styles.card} testID="signature-card">
      {canEdit && <Text style={styles.hint}>Draw your signature on the screen, or upload a photo of it signed on white paper (the background is made transparent automatically). It prints in the <Text style={{ fontWeight: '800' }}>Prepared / Checked / Approved by</Text> box on purchase-order PDFs that name you.</Text>}
      <View style={styles.preview} testID="signature-preview">
        {loading ? <ActivityIndicator color={Colors.primary} /> : src ? <Image source={{ uri: src }} style={styles.img} resizeMode="contain" testID="signature-image" /> : <Text style={styles.none} testID="signature-none">{canEdit ? 'No signature yet — your box stays blank for a wet signature.' : 'No signature on file.'}</Text>}
      </View>
      {canEdit && (
        <View style={styles.row}>
          <TouchableOpacity style={styles.btn} onPress={() => setPad(true)} disabled={busy} testID="signature-draw-btn">
            <Ionicons name="create-outline" size={15} color="#fff" /><Text style={styles.btnTxt}>{src ? 'Draw new' : 'Draw signature'}</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.secondary} onPress={pick} disabled={busy} testID="signature-upload-btn">
            {busy && !pad ? <ActivityIndicator size="small" color={Colors.primary} /> : <><Ionicons name="cloud-upload-outline" size={15} color={Colors.primary} /><Text style={styles.secondaryTxt}>{src ? 'Upload photo' : 'Upload photo'}</Text></>}
          </TouchableOpacity>
          {!!src && <TouchableOpacity style={styles.ghost} onPress={remove} disabled={busy} testID="signature-remove-btn"><Text style={styles.ghostTxt}>Remove</Text></TouchableOpacity>}
        </View>
      )}
      <SignaturePad visible={pad} onCancel={() => setPad(false)} onSave={saveDrawn} saving={busy} />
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
  secondary: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: Colors.primary },
  secondaryTxt: { color: Colors.primary, fontWeight: '800', fontSize: 13 },
  ghost: { paddingHorizontal: 12, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: '#FECACA' },
  ghostTxt: { color: '#B91C1C', fontWeight: '800', fontSize: 13 },
});
