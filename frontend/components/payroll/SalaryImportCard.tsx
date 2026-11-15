// pt.526 — download the salary sheet → fill → pick the file → preview (nothing saved) → Save.
import React, { useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { downloadFile, notify } from '../assets/shared';

const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const fmt = (n: number) => Number(n || 0).toLocaleString('en-AE', { maximumFractionDigits: 2 });

export function SalaryImportCard({ canUpdate, canExport, onSaved }: { canUpdate: boolean; canExport: boolean; onSaved: () => void }) {
  const fileRef = useRef<any>(null);
  const [file, setFile] = useState<{ name: string; blob?: any; uri?: string } | null>(null);
  const [preview, setPreview] = useState<any>(null);
  const [busy, setBusy] = useState<'dl' | 'preview' | 'save' | null>(null);

  const send = async (f: typeof file, dryRun: boolean) => {
    if (!f) return;
    setBusy(dryRun ? 'preview' : 'save');
    try {
      const fd = new FormData();
      if (f.blob) fd.append('file', f.blob, f.name); else fd.append('file', { uri: f.uri, name: f.name, type: XLSX } as any);
      const r = await api.post(`/payroll/salary-sheet/import?dry_run=${dryRun}`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000 });
      if (dryRun) setPreview(r.data);
      else { notify('Salaries saved', `${r.data.counts.new} new · ${r.data.counts.update} changed`); setPreview(null); setFile(null); onSaved(); }
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || e?.message || 'Please try again'); } finally { setBusy(null); }
  };
  const chosen = (f: { name: string; blob?: any; uri?: string }) => { setFile(f); setPreview(null); send(f, true); };
  const pick = async () => {
    if (Platform.OS === 'web') { fileRef.current?.click(); return; }
    const r = await DocumentPicker.getDocumentAsync({ type: [XLSX], copyToCacheDirectory: true });
    if (!r.canceled && r.assets?.[0]) chosen({ name: r.assets[0].name, uri: r.assets[0].uri });
  };
  const c = preview?.counts || {}, save = (c.new || 0) + (c.update || 0);
  const list = (preview?.rows || []).filter((i: any) => i.action === 'error' || i.action === 'new' || i.action === 'update');

  return (
    <View style={s.card} testID="salary-import-card">
      <Text style={s.title}>Salary sheet (Excel)</Text>
      <Text style={s.help}>Download the sheet, fill Basic · Housing · Transport · Other (AED per month), then upload it. Rows left empty are not changed.</Text>
      <View style={s.btns}>
        {canExport && (
          <TouchableOpacity style={s.ghost} disabled={busy === 'dl'} testID="salary-download-btn"
            onPress={async () => { setBusy('dl'); try { await downloadFile('/payroll/salary-sheet/template', 'Nishka_Salaries.xlsx'); } catch (e: any) { notify('Error', e?.message || 'Download failed'); } finally { setBusy(null); } }}>
            {busy === 'dl' ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="download-outline" size={16} color={Colors.primary} />}
            <Text style={s.ghostTxt}>Download sheet</Text>
          </TouchableOpacity>
        )}
        {canUpdate && (
          <TouchableOpacity style={s.solid} disabled={!!busy} onPress={pick} testID="salary-upload-btn">
            {busy === 'preview' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="cloud-upload-outline" size={16} color="#fff" />}
            <Text style={s.solidTxt}>{file ? 'Choose another file' : 'Upload filled sheet'}</Text>
          </TouchableOpacity>
        )}
        {Platform.OS === 'web' && <input ref={fileRef} type="file" accept=".xlsx" style={{ display: 'none' }} data-testid="salary-file-input"
          onChange={(e: any) => { const f = e.target.files?.[0]; if (f) chosen({ name: f.name, blob: f }); e.target.value = ''; }} />}
      </View>
      {preview && (
        <View style={{ marginTop: 10, gap: 6 }} testID="salary-preview">
          <Text style={s.counts} testID="salary-preview-counts">{file?.name}: {c.new} new · {c.update} changed · {c.same} no change · {c.skip} left empty · {c.error} with problems</Text>
          {list.slice(0, 60).map((i: any) => (
            <View key={i.row} style={[s.prow, i.action === 'error' && s.bad]} testID={`salary-preview-row-${i.row}`}>
              <Text style={s.prowT}>Row {i.row} · {i.employee_id} {i.name}  <Text style={{ color: i.action === 'error' ? '#B91C1C' : i.action === 'new' ? '#166534' : '#1E40AF' }}>{i.action === 'error' ? 'Problem' : i.action === 'new' ? 'New' : 'Changed'}</Text></Text>
              {i.action === 'error' ? i.errors.map((e: string, k: number) => <Text key={k} style={s.errTxt}>• {e}</Text>) : (
                <Text style={s.prowS}>{fmt(i.new.basic)} + {fmt(i.new.housing)} + {fmt(i.new.transport)} + {fmt(i.new.other)} = <Text style={{ fontWeight: '800' }}>{fmt(i.gross)}</Text>{i.old ? `  (was ${fmt(i.old.basic + i.old.housing + i.old.transport + i.old.other)})` : ''}</Text>
              )}
            </View>
          ))}
          <TouchableOpacity style={[s.solid, { alignSelf: 'flex-start', opacity: save ? 1 : 0.5 }]} disabled={!save || !!busy} onPress={() => send(file, false)} testID="salary-save-btn">
            {busy === 'save' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={16} color="#fff" />}
            <Text style={s.solidTxt}>Save {save} salar{save === 1 ? 'y' : 'ies'}</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#FFF9FB', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: '#F3D3DC' },
  title: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  help: { fontSize: 12, color: Colors.textSecondary, marginTop: 4, lineHeight: 17 },
  btns: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: Colors.primary, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 8 },
  ghostTxt: { color: Colors.primary, fontWeight: '700', fontSize: 13 },
  solid: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 9 },
  solidTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  counts: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  prow: { backgroundColor: '#fff', borderRadius: 10, padding: 8, borderWidth: 1, borderColor: '#EEE' },
  bad: { borderColor: '#FECACA', backgroundColor: '#FEF2F2' },
  prowT: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  prowS: { fontSize: 11.5, color: '#4B5563', marginTop: 2 },
  errTxt: { fontSize: 11.5, color: '#B91C1C', marginTop: 2 },
});
