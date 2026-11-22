/** pt.308 — bulk-load the existing register from Excel: template → pick file → preview (dry run) → import */
import React, { useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { ASSET_TEAL, downloadXlsx, notify } from '../../components/assets/shared';
import { DownloadOnly } from '../../components/DownloadOnly';

interface Preview { rows: Array<{ row: number; tag: string; type: string; brand_model: string; serial: string; assigned_to: string; cost: number; errors: string[]; action?: 'insert' | 'update' }>; valid: number; invalid: number; inserted: number; updated?: number; to_insert?: number; to_update?: number; dry_run: boolean }

export default function AssetImport() {
  const router = useRouter();
  const fileRef = useRef<any>(null);
  const [file, setFile] = useState<{ name: string; blob?: any; uri?: string } | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<'template' | 'preview' | 'import' | null>(null);
  const [updateMode, setUpdateMode] = useState(false);

  const pick = async () => {
    if (Platform.OS === 'web') { fileRef.current?.click(); return; }
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'], copyToCacheDirectory: true });
    if (!r.canceled && r.assets?.[0]) { setFile({ name: r.assets[0].name, uri: r.assets[0].uri }); setPreview(null); }
  };
  const onWebFile = (e: any) => { const f = e.target.files?.[0]; if (f) { setFile({ name: f.name, blob: f }); setPreview(null); } e.target.value = ''; };

  const send = async (dryRun: boolean) => {
    if (!file) return;
    setBusy(dryRun ? 'preview' : 'import');
    try {
      const fd = new FormData();
      if (file.blob) fd.append('file', file.blob, file.name);
      else fd.append('file', { uri: file.uri, name: file.name, type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' } as any);
      const r = await api.post(`/assets/import?dry_run=${dryRun}&mode=${updateMode ? 'update' : 'skip'}`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000 });
      setPreview(r.data);
      if (!dryRun) {
        const parts = [`${r.data.inserted} asset${r.data.inserted === 1 ? '' : 's'} added`]; if (r.data.updated) parts.push(`${r.data.updated} updated`);
        notify('Imported', `${parts.join(' · ')}.`); router.replace('/it-assets' as any);
      }
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Import failed'); } finally { setBusy(null); }
  };

  return (
    <SafeAreaView style={styles.container} testID="asset-import">
      <View style={styles.header}><BackButton testID="asset-import-back" /><Text style={styles.headerTitle}>Import assets from Excel</Text></View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        <View style={styles.step}>
          <Text style={styles.stepN}>1</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.stepT}>Download the template</Text>
            <Text style={styles.stepS}>One row per asset. Type, brand/model, serial / IMEI / SIM, branch, who already uses it, purchase date & cost, warranty. Leave Asset Tag blank to auto-number.</Text>
            <DownloadOnly><TouchableOpacity style={styles.btnGhost} disabled={busy === 'template'} onPress={async () => { setBusy('template'); try { await downloadXlsx('/assets/import-template.xlsx', 'Nishka_Assets_Import_Template.xlsx'); } catch (e: any) { notify('Error', e?.message); } finally { setBusy(null); } }} testID="asset-import-template">
              {busy === 'template' ? <ActivityIndicator size="small" color={ASSET_TEAL} /> : <Ionicons name="download-outline" size={16} color={ASSET_TEAL} />}<Text style={styles.btnGhostTxt}>Template .xlsx</Text>
            </TouchableOpacity></DownloadOnly>
          </View>
        </View>
        <View style={styles.step}>
          <Text style={styles.stepN}>2</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.stepT}>Choose your filled file</Text>
            <TouchableOpacity style={styles.btnGhost} onPress={pick} testID="asset-import-pick"><Ionicons name="document-attach-outline" size={16} color={ASSET_TEAL} /><Text style={styles.btnGhostTxt}>{file ? file.name : 'Pick .xlsx'}</Text></TouchableOpacity>
            {Platform.OS === 'web' && <input ref={fileRef} type="file" accept=".xlsx" style={{ display: 'none' }} onChange={onWebFile} data-testid="asset-import-file-input" />}
          </View>
        </View>
        <View style={styles.step}>
          <Text style={styles.stepN}>3</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.stepT}>Preview, then import</Text>
            <Text style={styles.stepS}>Rows with problems are listed and skipped; everything else is added. Assets with an employee are registered to them straight away.</Text>
            <TouchableOpacity style={styles.toggle} onPress={() => { setUpdateMode((v) => !v); setPreview(null); }} testID="asset-import-update-toggle">
              <Ionicons name={updateMode ? 'checkbox' : 'square-outline'} size={20} color={ASSET_TEAL} />
              <View style={{ flex: 1 }}>
                <Text style={styles.toggleT}>Update existing assets by Asset Tag</Text>
                <Text style={styles.stepS}>{updateMode ? 'A row whose tag is already in the register overwrites that asset\'s details (re-import corrections). PO / PR links and history are kept.' : 'Off: a row whose tag already exists is reported as a problem and skipped.'}</Text>
              </View>
            </TouchableOpacity>
            <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
              <TouchableOpacity style={[styles.btn, { backgroundColor: '#2563EB', opacity: file ? 1 : 0.5 }]} disabled={!file || !!busy} onPress={() => send(true)} testID="asset-import-preview">
                {busy === 'preview' ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Preview</Text>}
              </TouchableOpacity>
              <TouchableOpacity style={[styles.btn, { backgroundColor: ASSET_TEAL, opacity: preview && preview.valid > 0 ? 1 : 0.5 }]} disabled={!preview || preview.valid === 0 || !!busy} onPress={() => send(false)} testID="asset-import-commit">
                {busy === 'import' ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Import {preview?.valid ? `${preview.valid} rows` : ''}</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
        {preview && (
          <View style={styles.card} testID="asset-import-result">
            <Text style={styles.cardTitle}>{preview.valid} ready{preview.to_update ? ` (${preview.to_insert} new · ${preview.to_update} to update)` : ''} · {preview.invalid} with problems</Text>
            {preview.rows.map((r) => (
              <View key={r.row} style={[styles.prow, r.errors.length ? styles.prowBad : null]} testID={`asset-import-row-${r.row}`}>
                <Text style={styles.prowN}>Row {r.row}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={styles.prowT}>{r.action === 'update' && !r.errors.length && <Text style={styles.updBadge}>UPDATE </Text>}{r.tag} · {r.type} · {r.brand_model || '—'}{r.serial ? ` · SN ${r.serial}` : ''}</Text>
                  <Text style={styles.prowS}>{r.assigned_to ? `In use by ${r.assigned_to} · ` : 'In stock · '}AED {Number(r.cost || 0).toLocaleString('en-AE')}</Text>
                  {r.errors.map((e, i) => <Text key={i} style={styles.err}>• {e}</Text>)}
                </View>
              </View>
            ))}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  toggle: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', marginTop: 10, backgroundColor: '#F0FDFA', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: ASSET_TEAL + '33' },
  toggleT: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  updBadge: { color: '#B45309', fontWeight: '800', fontSize: 10.5 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  step: { flexDirection: 'row', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border },
  stepN: { width: 26, height: 26, borderRadius: 13, backgroundColor: ASSET_TEAL, color: '#fff', textAlign: 'center', lineHeight: 26, fontWeight: '800', fontSize: 13, overflow: 'hidden' },
  stepT: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  stepS: { fontSize: 12, color: Colors.textSecondary, marginTop: 3, lineHeight: 17 },
  btnGhost: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', borderWidth: 1, borderColor: ASSET_TEAL + '66', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, marginTop: 8 },
  btnGhostTxt: { color: ASSET_TEAL, fontWeight: '700', fontSize: 13 },
  btn: { flex: 1, borderRadius: 10, paddingVertical: 11, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border, gap: 6 },
  cardTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, marginBottom: 4 },
  prow: { flexDirection: 'row', gap: 10, paddingVertical: 8, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: Colors.border },
  prowBad: { backgroundColor: '#FEF2F2', marginHorizontal: -12, paddingHorizontal: 12 },
  prowN: { width: 54, fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  prowT: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  prowS: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  err: { fontSize: 11.5, color: '#B91C1C', marginTop: 2 },
});
