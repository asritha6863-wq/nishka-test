/** pt.310 — Scan-to-Act: read the QR sticker (or an old tag) with the camera → open the asset with hand-over / transfer ready */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { CameraView, useCameraPermissions } from 'expo-camera';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { ASSET_TEAL, notify } from '../../components/assets/shared';

type Miss = { code: string; suggest_tag: string; can_add: boolean };

export default function AssetScan() {
  const router = useRouter();
  const [perm, requestPerm] = useCameraPermissions();
  const [manual, setManual] = useState('');
  const [busy, setBusy] = useState(false);
  const [miss, setMiss] = useState<Miss | null>(null);
  const [camErr, setCamErr] = useState('');
  const lock = useRef(false);

  useEffect(() => { if (perm && !perm.granted && perm.canAskAgain) requestPerm(); }, [perm?.granted]);

  const resolve = async (code: string) => {
    const s = code.trim();
    if (!s || lock.current) return;
    lock.current = true; setBusy(true); setMiss(null);
    try {
      const r = await api.get('/assets/lookup', { params: { code: s } });
      if (r.data.found) router.replace(`/it-assets/${r.data.asset_id}?scan=1` as any);
      else { setMiss({ code: r.data.code, suggest_tag: r.data.suggest_tag, can_add: r.data.can_add }); lock.current = false; }
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Lookup failed'); lock.current = false; }
    finally { setBusy(false); }
  };

  const showCam = perm?.granted && !miss;
  return (
    <SafeAreaView style={styles.container} testID="asset-scan">
      <View style={styles.header}><BackButton testID="asset-scan-back" /><View style={{ flex: 1 }}><Text style={styles.headerTitle}>Scan sticker</Text><Text style={styles.headerSub}>Point the camera at the QR sticker — the asset opens ready to hand over or transfer</Text></View></View>
      <View style={styles.camWrap} testID="asset-scan-camera">
        {showCam ? (
          <CameraView style={StyleSheet.absoluteFill} facing="back" barcodeScannerSettings={{ barcodeTypes: ['qr', 'code128', 'code39', 'datamatrix'] }}
            onBarcodeScanned={busy ? undefined : (e) => resolve(e.data)} onMountError={(e) => setCamErr(e?.message || 'Camera unavailable')} />
        ) : (
          <View style={styles.camOff}>
            <Ionicons name="camera-outline" size={34} color="#94A3B8" />
            <Text style={styles.camOffTxt}>{miss ? 'Scan paused' : perm?.granted === false ? 'Camera permission is needed to scan. You can still type the tag below.' : 'Starting camera…'}</Text>
            {perm && !perm.granted && perm.canAskAgain && <TouchableOpacity style={styles.permBtn} onPress={requestPerm} testID="asset-scan-permission"><Text style={styles.permTxt}>Allow camera</Text></TouchableOpacity>}
          </View>
        )}
        {showCam && <View pointerEvents="none" style={styles.frame} />}
        {busy && <View style={styles.busy}><ActivityIndicator color="#fff" /><Text style={{ color: '#fff', fontWeight: '700' }}>Looking up…</Text></View>}
        {!!camErr && <Text style={styles.camErr}>{camErr}</Text>}
      </View>
      {miss && (
        <View style={styles.miss} testID="asset-scan-notfound">
          <Ionicons name="alert-circle-outline" size={22} color="#B45309" />
          <View style={{ flex: 1, gap: 6 }}>
            <Text style={styles.missT}>Not in the register</Text>
            <Text style={styles.missS}>“{miss.code}” does not match any asset tag, serial, IMEI or SIM.</Text>
            <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
              {miss.can_add && <TouchableOpacity style={[styles.btn, { backgroundColor: ASSET_TEAL }]} onPress={() => router.replace(`/it-assets/new?tag=${encodeURIComponent(miss.suggest_tag || '')}` as any)} testID="asset-scan-add"><Ionicons name="add" size={15} color="#fff" /><Text style={styles.btnTxt}>Add this asset{miss.suggest_tag ? ` as ${miss.suggest_tag}` : ''}</Text></TouchableOpacity>}
              <TouchableOpacity style={[styles.btn, { backgroundColor: '#475569' }]} onPress={() => setMiss(null)} testID="asset-scan-again"><Ionicons name="scan-outline" size={15} color="#fff" /><Text style={styles.btnTxt}>Scan again</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      )}
      <View style={styles.manual}>
        <Text style={styles.manualT}>Or type the tag / serial</Text>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <TextInput style={styles.input} value={manual} onChangeText={setManual} placeholder="e.g. NJ-LAP-0001 or IT-023" placeholderTextColor="#94A3B8" autoCapitalize="characters" autoCorrect={false} onSubmitEditing={() => resolve(manual)} testID="asset-scan-input" />
          <TouchableOpacity style={[styles.btn, { backgroundColor: ASSET_TEAL, opacity: manual.trim() ? 1 : 0.5 }]} disabled={!manual.trim() || busy} onPress={() => resolve(manual)} testID="asset-scan-lookup"><Text style={styles.btnTxt}>Open</Text></TouchableOpacity>
        </View>
        {Platform.OS === 'web' && <Text style={styles.hint}>Tip: the phone's own camera app also opens the asset page straight from the sticker.</Text>}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 10, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  camWrap: { margin: 14, height: 320, borderRadius: 16, overflow: 'hidden', backgroundColor: '#0F172A', alignItems: 'center', justifyContent: 'center' },
  camOff: { alignItems: 'center', gap: 10, padding: 24 },
  camOffTxt: { color: '#CBD5E1', fontSize: 13, textAlign: 'center' },
  permBtn: { backgroundColor: ASSET_TEAL, borderRadius: 999, paddingHorizontal: 16, paddingVertical: 8 },
  permTxt: { color: '#fff', fontWeight: '700' },
  frame: { position: 'absolute', width: 200, height: 200, borderWidth: 3, borderColor: '#5EEAD4', borderRadius: 18 },
  busy: { position: 'absolute', bottom: 14, flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: 'rgba(15,23,42,0.75)', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8 },
  camErr: { position: 'absolute', top: 10, color: '#FCA5A5', fontSize: 12 },
  miss: { marginHorizontal: 14, flexDirection: 'row', gap: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 14, padding: 14 },
  missT: { fontSize: 14, fontWeight: '800', color: '#92400E' },
  missS: { fontSize: 12.5, color: '#78350F' },
  manual: { margin: 14, gap: 8 },
  manualT: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.4 },
  input: { flex: 1, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10 },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  hint: { fontSize: 11.5, color: Colors.textSecondary },
});
