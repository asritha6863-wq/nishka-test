/** Saved replies in the comment box: tap one and its text (with the requester's name, ticket number, title and your name) fills the box. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ScrollView, ActivityIndicator } from 'react-native';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { useT } from '../../i18n';
import { serviceDeskAPI, CannedReply, errText } from '../../services/serviceDeskApi';

export function CannedPicker({ ticketId, onPick, onManage }: { ticketId: string; onPick: (text: string) => void; onManage?: () => void }) {
  const { t } = useT();
  const router = useRouter();
  const [rows, setRows] = useState<CannedReply[] | null>(null);
  const [busy, setBusy] = useState('');
  const [err, setErr] = useState('');
  useEffect(() => { serviceDeskAPI.canned().then((r) => setRows(r.replies)).catch(() => setRows([])); }, []);
  if (rows === null) return null;
  const pick = async (r: CannedReply) => {
    setBusy(r.reply_id); setErr('');
    try { onPick(await serviceDeskAPI.fillCanned(r.reply_id, ticketId)); } catch (e) { setErr(errText(e)); } finally { setBusy(''); }
  };
  return (
    <View style={s.wrap} testID="canned-picker">
      <View style={s.head}>
        <Text style={s.label}>{t('Saved replies')}</Text>
        <TouchableOpacity onPress={() => { onManage?.(); router.push('/tickets/service-desk' as any); }} testID="canned-manage"><Text style={s.link}>{rows.length ? t('Manage') : t('Add one')}</Text></TouchableOpacity>
      </View>
      {!!rows.length && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
          {rows.map((r) => (
            <TouchableOpacity key={r.reply_id} style={s.chip} onPress={() => pick(r)} disabled={!!busy} testID={`canned-pick-${r.reply_id}`}>
              {busy === r.reply_id ? <ActivityIndicator size="small" color={Colors.primary} /> : <Text style={s.chipTxt} numberOfLines={1}>{r.title}</Text>}
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}
      {!!err && <Text style={s.err}>{err}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: 6, marginBottom: 8 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  label: { fontSize: 13, fontWeight: '700', color: '#334155' },
  link: { fontSize: 13, fontWeight: '700', color: Colors.primary, paddingVertical: 6, paddingHorizontal: 4 },
  chip: { borderWidth: 1, borderColor: Colors.primary, borderRadius: 999, paddingVertical: 8, paddingHorizontal: 12, backgroundColor: '#fff', minHeight: 38, justifyContent: 'center', maxWidth: 220 },
  chipTxt: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  err: { color: '#B91C1C', fontSize: 12.5 },
});
