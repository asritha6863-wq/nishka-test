import React, { useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, Platform, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import { ScreenShell } from '../../components/ui/ScreenShell';
import { api, openAuthedUrl } from '../../services/api';
import { errText } from '../../services/hrApi';
import UI from '../../constants/ui';
import { tr } from '../../i18n';

/** Bring existing staff into the app from an Excel file (the same importer as Employee Management in the web admin portal:
 *  POST /api/employees/import-excel). New people get a login (Employee ID; first password from the date of birth). */
type Picked = { file: any; name: string };

export default function ImportUsers() {
  const inputRef = useRef<any>(null);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [onlyNew, setOnlyNew] = useState(true);
  const [leavers, setLeavers] = useState(false);
  const [filePassword, setFilePassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [res, setRes] = useState<any>(null);

  const pick = async () => {
    setErr(''); setRes(null);
    if (Platform.OS === 'web') { inputRef.current?.click(); return; }
    const r = await DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true,
      type: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel'] });
    if (r.canceled) return;
    const f = r.assets[0];
    setPicked({ file: { uri: f.uri, name: f.name, type: f.mimeType || 'application/octet-stream' }, name: f.name });
  };
  const upload = async () => {
    if (!picked) return;
    setBusy(true); setErr(''); setRes(null);
    try {
      const fd = new FormData();
      if (Platform.OS === 'web') fd.append('file', picked.file, picked.name); else fd.append('file', picked.file as any);
      const params: any = { only_new: onlyNew, mark_as_inactive: leavers };
      if (filePassword.trim()) params.file_password = filePassword.trim();
      const r = await api.post('/employees/import-excel', fd, { params, headers: { 'Content-Type': 'multipart/form-data' }, timeout: 300000 });
      setRes(r.data);
    } catch (e: any) {
      const d = e?.response?.data;
      setErr(errText(e));
      if (d?.branch_problems) setRes({ branch_problems: d.branch_problems });
    } finally { setBusy(false); }
  };
  const template = () => openAuthedUrl(`${api.defaults.baseURL}/employees/import-template`);
  const Check = ({ on, label, sub, onPress, testID }: { on: boolean; label: string; sub: string; onPress: () => void; testID: string }) => (
    <TouchableOpacity style={s.check} onPress={onPress} testID={testID} accessibilityRole="checkbox" accessibilityState={{ checked: on }}>
      <View style={[s.box, on && s.boxOn]}>{on && <Ionicons name="checkmark" size={14} color="#fff" />}</View>
      <View style={{ flex: 1 }}><Text style={s.checkTxt}>{label}</Text><Text style={s.small}>{sub}</Text></View>
    </TouchableOpacity>
  );

  return (
    <ScreenShell title={tr('Import existing users')} sub={tr('Admin · Users')} testID="import-users">
      <View style={s.card}>
        <Text style={s.h2}>{tr('1. Get the file ready')}</Text>
        <Text style={s.sub}>{tr('Use the HR staff Excel file, or the template. The header row must have the column "Employee ID". Each person needs an Employee ID and a name. Fill in the date of birth: it becomes the first password (DDMMYYYY).')}</Text>
        <TouchableOpacity style={s.ghost} onPress={template} testID="import-template"><Ionicons name="download-outline" size={16} color={UI.accent} /><Text style={s.ghostTxt}>{tr('Download the template')}</Text></TouchableOpacity>
      </View>

      <View style={s.card}>
        <Text style={s.h2}>{tr('2. Choose the file')}</Text>
        {Platform.OS === 'web' && React.createElement('input', { ref: inputRef, type: 'file', accept: '.xlsx,.xls', style: { display: 'none' }, 'data-testid': 'import-file-input',
          onChange: (ev: any) => { const f = ev.target.files?.[0]; ev.target.value = ''; if (f) { setPicked({ file: f, name: f.name }); setRes(null); setErr(''); } } })}
        <TouchableOpacity style={s.pick} onPress={pick} testID="import-pick">
          <Ionicons name="document-attach-outline" size={22} color={UI.gold} />
          <Text style={s.pickTxt} numberOfLines={1}>{picked ? picked.name : tr('Choose an Excel file (.xlsx or .xls)')}</Text>
        </TouchableOpacity>
        <TextInput style={s.input} value={filePassword} onChangeText={setFilePassword} placeholder={tr('File password (only if the Excel file is protected)')} placeholderTextColor={UI.muted} secureTextEntry testID="import-file-password" />
      </View>

      <View style={s.card}>
        <Text style={s.h2}>{tr('3. Options')}</Text>
        <Check on={onlyNew} onPress={() => setOnlyNew(!onlyNew)} testID="import-only-new" label={tr('Only add people who are not in the app yet')}
          sub={tr('Recommended. People already in the app are left exactly as they are. Untick to also update their details from the file.')} />
        <Check on={leavers} onPress={() => setLeavers(!leavers)} testID="import-leavers" label={tr('This file lists people who have left')}
          sub={tr('Everyone in the file is saved as resigned / inactive and cannot sign in.')} />
      </View>

      <TouchableOpacity style={[s.btn, (!picked || busy) && s.dim]} disabled={!picked || busy} onPress={upload} testID="import-upload">
        {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.btnTxt}>{tr('Import the users')}</Text>}
      </TouchableOpacity>
      {busy && <Text style={[s.small, { textAlign: 'center', marginTop: 8 }]}>{tr('A big file can take a minute or two.')}</Text>}

      {!!err && <View style={[s.card, s.bad]} testID="import-error"><Text style={s.badTxt}>{err}</Text>
        {(res?.branch_problems || []).slice(0, 20).map((p: any, i: number) => <Text key={i} style={s.small}>• {typeof p === 'string' ? p : JSON.stringify(p)}</Text>)}</View>}
      {!!res?.success && (
        <View style={[s.card, s.good]} testID="import-result">
          <Text style={s.h2}>{tr('Done')}</Text>
          <Text style={s.sub}>{res.message}</Text>
          <View style={s.stats}>
            {[['created', 'New users'], ['updated', 'Updated'], ['existing_skipped', 'Already in the app'], ['skipped', 'Skipped rows']].map(([k, l]) => (
              <View key={k} style={s.stat}><Text style={s.statN}>{res[k] ?? 0}</Text><Text style={s.small}>{tr(l)}</Text></View>))}
          </View>
          {res.created > 0 && <Text style={s.small}>{tr('New people sign in with their Employee ID. Their first password is their date of birth as DDMMYYYY (for example 15041995). Anyone without a date of birth gets the password 1, so set a password for them in Manage users.')}</Text>}
        </View>
      )}
    </ScreenShell>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: UI.tile, borderRadius: 16, borderWidth: 1, borderColor: UI.tileBorder, padding: 18, marginBottom: 14 },
  h2: { color: UI.ink, fontSize: 17, fontWeight: '800' },
  sub: { color: UI.muted, fontSize: 13, marginTop: 4, marginBottom: 10, lineHeight: 19 },
  small: { color: UI.muted, fontSize: 12.5, lineHeight: 18 },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start', borderWidth: 1, borderColor: UI.accent, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 9 },
  ghostTxt: { color: UI.accent, fontWeight: '700' },
  pick: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderStyle: 'dashed', borderColor: UI.tileBorder, borderRadius: 12, padding: 16, marginTop: 8, backgroundColor: '#FFFAFB' },
  pickTxt: { flex: 1, color: UI.ink, fontWeight: '600' },
  input: { borderWidth: 1, borderColor: UI.tileBorder, borderRadius: 10, padding: 11, marginTop: 10, color: UI.ink, backgroundColor: '#fff' },
  check: { flexDirection: 'row', gap: 12, paddingVertical: 10 },
  box: { width: 22, height: 22, borderRadius: 6, borderWidth: 2, borderColor: UI.accent, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  boxOn: { backgroundColor: UI.accent },
  checkTxt: { color: UI.ink, fontWeight: '700' },
  btn: { backgroundColor: UI.accent, borderRadius: 12, paddingVertical: 15, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
  dim: { opacity: 0.5 },
  bad: { borderColor: '#F5C2C2', backgroundColor: '#FFF5F5', marginTop: 14 },
  badTxt: { color: '#B91C1C', fontWeight: '700', marginBottom: 6 },
  good: { borderColor: '#BFE3C4', backgroundColor: '#F3FBF4', marginTop: 14 },
  stats: { flexDirection: 'row', flexWrap: 'wrap', gap: 18, marginVertical: 8 },
  stat: { minWidth: 90 },
  statN: { color: UI.ink, fontSize: 26, fontWeight: '800' },
});
