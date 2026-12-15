import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../components/hr/charts';
import { assetsApi, hrApi, errText } from '../../services/hrApi';
import { tr } from '../../i18n';

const COL: Record<string, string> = { in_stock: '#2E7D32', issued: '#1565C0', lost: '#C62828', retired: '#78909C' };
const LBL: Record<string, string> = { in_stock: 'In stock', issued: 'Issued', lost: 'Lost', retired: 'Retired' };
const TYPES = ['laptop', 'phone', 'sim', 'id_card', 'uniform', 'keys', 'other'];

/** HR keeps the register. Everybody else sees the items issued to them and confirms receipt. */
export default function Assets() {
  const [isHr, setIsHr] = useState(false);
  const [rows, setRows] = useState<any[] | null>(null);
  const [mine, setMine] = useState<any[]>([]);
  const [q, setQ] = useState(''); const [tab, setTab] = useState('all');
  const [f, setF] = useState({ type: 'laptop', name: '', tag: '', serial: '' });
  const [who, setWho] = useState<Record<string, string>>({});
  const [note, setNote] = useState<Record<string, string>>({});
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setErr('');
      const a = await hrApi.me(); const hr = !!(a.is_admin || a.is_hr_manager); setIsHr(hr);
      setMine(await assetsApi.mine());
      setRows(hr ? await assetsApi.list() : []);
    } catch (e) { setErr(errText(e)); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, after?: () => void) => { setBusy(true); setErr(''); try { await fn(); after?.(); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const list = (rows || []).filter(a => (tab === 'all' || a.status === tab) && (!q || `${a.tag} ${a.name} ${a.serial} ${a.holder_name}`.toLowerCase().includes(q.toLowerCase())));
  const Btn = ({ t, onPress, red, id }: any) => (<TouchableOpacity style={[s.btn, red && { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={onPress} testID={id}><Text style={s.btnTxt}>{t}</Text></TouchableOpacity>);
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Company assets")}</Text>
        {!!err && <Text style={s.err} testID="as-error">{err}</Text>}
        {!rows && !err && <ActivityIndicator color={ROSE} />}
        <Text style={s.h2}>{tr("Issued to me")}</Text>
        {mine.length === 0 && <Text style={s.note}>{tr("Nothing is issued to you.")}</Text>}
        {mine.map(a => (
          <Card key={a.tag} style={{ marginBottom: 10 }}>
            <Text style={s.name}>{a.name} <Text style={s.note}>({a.tag}) · {a.type}</Text></Text>
            {a.acknowledged_at ? <Text style={[s.note, { color: '#2E7D32' }]}>{tr("You confirmed receipt.")}</Text>
              : <Btn t={tr("I received it")} id={`as-ack-${a.tag}`} onPress={() => run(() => assetsApi.acknowledge(a.tag))} />}
          </Card>))}
        {isHr && (<>
          <Card style={{ marginVertical: 12 }}>
            <Text style={s.h2}>{tr("Add an asset")}</Text>
            <View style={s.wrap}>{TYPES.map(t => (<TouchableOpacity key={t} style={[s.chip, f.type === t && s.chipOn]} onPress={() => setF({ ...f, type: t })}><Text style={[s.chipTxt, f.type === t && { color: '#fff' }]}>{t.replace('_', ' ')}</Text></TouchableOpacity>))}</View>
            <View style={s.row}>
              <TextInput style={[s.in, { flex: 1 }]} placeholder={tr("Name, e.g. Dell Latitude")} value={f.name} onChangeText={t => setF({ ...f, name: t })} testID="as-name" />
              <TextInput style={[s.in, { width: 130 }]} placeholder={tr("Tag")} autoCapitalize="characters" value={f.tag} onChangeText={t => setF({ ...f, tag: t })} testID="as-tag" />
              <TextInput style={[s.in, { width: 130 }]} placeholder={tr("Serial")} value={f.serial} onChangeText={t => setF({ ...f, serial: t })} testID="as-serial" />
              <Btn t={tr("Add")} id="as-add" onPress={() => run(() => assetsApi.create(f), () => setF({ ...f, name: '', tag: '', serial: '' }))} />
            </View>
          </Card>
          <Text style={s.h2}>{tr("Register")}</Text>
          <TextInput style={[s.in, { marginBottom: 8 }]} placeholder={tr("Search tag, name, serial or holder")} value={q} onChangeText={setQ} testID="as-search" />
          <View style={s.wrap}>{['all', 'in_stock', 'issued', 'lost', 'retired'].map(k => (<TouchableOpacity key={k} style={[s.chip, tab === k && s.chipOn]} onPress={() => setTab(k)}><Text style={[s.chipTxt, tab === k && { color: '#fff' }]}>{k === 'all' ? 'All' : LBL[k]}</Text></TouchableOpacity>))}</View>
          {rows && list.length === 0 && <Text style={s.note}>{tr("Nothing here.")}</Text>}
          {list.map(a => (
            <Card key={a.tag} style={{ marginBottom: 10 }} >
              <View style={s.row}><View style={{ flex: 1 }}><Text style={s.name}>{a.name} <Text style={s.note}>({a.tag}) · {a.type}{a.serial ? ` · ${a.serial}` : ''}</Text></Text>
                {a.status === 'issued' && <Text style={s.note}>{tr("With")} {a.holder_name} ({a.holder_code}){a.acknowledged_at ? ' · received' : ' · not confirmed yet'}</Text>}</View>
                <Text style={[s.pill, { color: COL[a.status], backgroundColor: COL[a.status] + '22' }]}>{LBL[a.status]}</Text></View>
              {a.status === 'in_stock' && (<View style={s.row}><TextInput style={[s.in, { flex: 1 }]} placeholder={tr("Employee code, e.g. EMP-0001")} autoCapitalize="characters" value={who[a.tag] || ''} onChangeText={t => setWho({ ...who, [a.tag]: t })} testID={`as-who-${a.tag}`} />
                <Btn t={tr("Issue")} id={`as-issue-${a.tag}`} onPress={() => run(() => assetsApi.issue(a.tag, who[a.tag] || ''), () => setWho({ ...who, [a.tag]: '' }))} /></View>)}
              {a.status === 'issued' && (<View style={s.row}><Btn t={tr("Returned in good condition")} id={`as-return-${a.tag}`} onPress={() => run(() => assetsApi.giveBack(a.tag, 'good'))} />
                <Btn t={tr("Returned damaged")} id={`as-damaged-${a.tag}`} onPress={() => run(() => assetsApi.giveBack(a.tag, 'damaged'))} /></View>)}
              {(a.status === 'issued' || a.status === 'in_stock') && (<View style={s.row}><TextInput style={[s.in, { flex: 1 }]} placeholder={tr("Reason (to mark lost or retire)")} value={note[a.tag] || ''} onChangeText={t => setNote({ ...note, [a.tag]: t })} testID={`as-note-${a.tag}`} />
                <Btn t={tr("Lost")} red id={`as-lost-${a.tag}`} onPress={() => run(() => assetsApi.lost(a.tag, note[a.tag] || ''))} />
                {a.status === 'in_stock' && <Btn t={tr("Retire")} red id={`as-retire-${a.tag}`} onPress={() => run(() => assetsApi.retire(a.tag, note[a.tag] || ''))} />}</View>)}
            </Card>))}
        </>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK, marginBottom: 12 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8, marginTop: 6 },
  row: { flexDirection: 'row', gap: 10, alignItems: 'center', marginTop: 8, flexWrap: 'wrap' }, wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' }, name: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 16, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
});
