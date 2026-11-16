/** pt.533 — Message Log on the phone: search a person → every WhatsApp, e-mail and in-app message sent to them (type · time ·
 *  arrived or why not). Super Admin / 007 / portal admins / HR only (the server enforces it). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { uaeDate, uaeTime } from '../components/tickets/ticks';

interface Person { employee_id: string; name: string; designation?: string; role?: string; branch_id?: string; active: boolean }
interface Item { channel: 'WhatsApp' | 'E-mail' | 'In-app'; type: string; title: string; text: string; at: string; status: string; ok: boolean; failed: boolean; reason: string; to?: string; old_number?: boolean }
interface Log { person: Person & { mobiles: { field: string; number: string }[]; emails: string[] }; summary: Record<string, number>; by_type: { type: string; whatsapp: number; email: number; inapp: number }[]; items: Item[] }
const CH: [string, string][] = [['all', 'All'], ['whatsapp', 'WhatsApp'], ['email', 'E-mail'], ['inapp', 'In-app']];
const CH_COLOR: Record<string, string> = { 'WhatsApp': '#047857', 'E-mail': '#1D4ED8', 'In-app': '#7C3AED' };
const CH_ICON: Record<string, any> = { 'WhatsApp': 'logo-whatsapp', 'E-mail': 'mail-outline', 'In-app': 'notifications-outline' };
const DAYS: [number, string][] = [[1, '24 h'], [7, '7 days'], [30, '30 days'], [90, '90 days']];

export default function MessageLogScreen() {
  const router = useRouter();
  const { user, isLoading } = useAuthStore();
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<Person[]>([]);
  const [eid, setEid] = useState('');
  const [days, setDays] = useState(30);
  const [channel, setChannel] = useState('all');
  const [type, setType] = useState('');
  const [log, setLog] = useState<Log | null>(null);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);
  useEffect(() => { if (!isLoading && !user) router.replace('/login'); }, [isLoading, user]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(async () => {
      try { setHits((await api.get('/message-log/people', { params: { q: q.trim() } })).data.people || []); setErr(''); }
      catch (e: any) { setErr(e?.response?.data?.detail || 'Could not search'); }
    }, 250);
    return () => clearTimeout(t);
  }, [q]);
  const load = useCallback(async () => {
    if (!eid) return;
    setLoading(true);
    try { setLog((await api.get(`/message-log/person/${encodeURIComponent(eid)}`, { params: { days, channel }, timeout: 30000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the messages'); }
    finally { setLoading(false); }
  }, [eid, days, channel]);
  useEffect(() => { load(); }, [load]);
  const pick = (p: Person) => { setEid(p.employee_id); setQ(''); setHits([]); setType(''); setLog(null); };
  const items = (log?.items || []).filter((i) => !type || i.type === type);
  return (
    <SafeAreaView style={s.container} testID="message-log-screen">
      <View style={s.header}>
        <BackButton testID="message-log-back" />
        <View style={{ flex: 1 }}><Text style={s.title}>Message Log</Text><Text style={s.sub}>Every WhatsApp, e-mail & in-app message to a person</Text></View>
      </View>
      <View style={s.search}>
        <Ionicons name="search" size={16} color={Colors.textSecondary} />
        <TextInput style={s.searchInput} value={q} onChangeText={setQ} placeholder="Type a name or employee ID" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID="message-log-search" />
        {!!q && <TouchableOpacity onPress={() => setQ('')} testID="message-log-clear"><Ionicons name="close-circle" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
      </View>
      {hits.length > 0 && (
        <View style={s.hits} testID="message-log-results">
          {hits.map((p) => (
            <TouchableOpacity key={p.employee_id} style={s.hit} onPress={() => pick(p)} testID={`message-log-result-${p.employee_id}`}>
              <View style={{ flex: 1 }}><Text style={s.hitName}>{p.name}{!p.active ? '  · inactive' : ''}</Text><Text style={s.hitMeta}>{p.employee_id} · {p.designation || p.role || ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</Text></View>
              <Ionicons name="chevron-forward" size={14} color={Colors.textDisabled} />
            </TouchableOpacity>
          ))}
        </View>
      )}
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 10 }} refreshControl={<RefreshControl refreshing={loading && !!log} onRefresh={load} tintColor={Colors.primary} />}>
        {!!err && <Text style={s.err} testID="message-log-error">{err}</Text>}
        {!eid && !err && <Text style={s.hint} testID="message-log-hint">Search a person to see what Nishka One sent them and whether it arrived.</Text>}
        {loading && !log && <ActivityIndicator color={Colors.primary} style={{ marginTop: 24 }} />}
        {log && <>
          <PersonCard log={log} />
          <ChipRow testPrefix="message-log-days" opts={DAYS.map(([v, l]) => [String(v), l])} value={String(days)} onPick={(v) => { setDays(Number(v)); setType(''); }} />
          <ChipRow testPrefix="message-log-channel" opts={CH} value={channel} onPick={(v) => { setChannel(v); setType(''); }} />
          <Summary sm={log.summary} />
          {log.by_type.length > 0 && <ChipRow testPrefix="message-log-type" opts={log.by_type.map((t) => [t.type, `${t.type} · ${t.whatsapp + t.email + t.inapp}`])} value={type} onPick={(v) => setType(type === v ? '' : v)} small />}
          {items.length ? items.map((i, n) => <ItemRow key={`${i.at}-${n}`} i={i} n={n} />) : <Text style={s.hint} testID="message-log-empty">No messages in this period.</Text>}
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}

function PersonCard({ log }: { log: Log }) {
  const p = log.person;
  return (
    <View style={s.person} testID="message-log-person">
      <Text style={s.personName}>{p.name}{!p.active ? '  (inactive)' : ''}</Text>
      <Text style={s.hitMeta}>{p.employee_id} · {p.designation || p.role || ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</Text>
      <Text style={s.contacts} testID="message-log-contacts">{p.mobiles.map((m) => `${m.number} (${m.field})`).join(' · ') || 'No mobile'}{'\n'}{p.emails.join(' · ') || 'No e-mail'}</Text>
    </View>
  );
}

function Summary({ sm }: { sm: Record<string, number> }) {
  const box = (k: string, label: string, color: string) => (
    <View style={s.stat} testID={`message-log-stat-${k}`}><Text style={[s.statN, { color }]}>{sm[k] || 0}</Text><Text style={s.statL}>{label}</Text></View>
  );
  return (
    <View style={s.stats} testID="message-log-summary">
      {box('total', 'messages', Colors.textPrimary)}{box('whatsapp', 'WhatsApp', CH_COLOR['WhatsApp'])}{box('email', 'e-mail', CH_COLOR['E-mail'])}{box('inapp', 'in-app', CH_COLOR['In-app'])}{box('failed', 'not arrived', sm.failed ? '#B91C1C' : '#047857')}
    </View>
  );
}

function ChipRow({ opts, value, onPick, testPrefix, small }: { opts: [string, string][]; value: string; onPick: (v: string) => void; testPrefix: string; small?: boolean }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
      {opts.map(([k, l], i) => (
        <TouchableOpacity key={k} onPress={() => onPick(k)} style={[s.chip, small && s.chipSmall, value === k && s.chipOn]} testID={`${testPrefix}-${small ? i : k}`}>
          <Text style={[s.chipTxt, small && { fontSize: 11.5 }, value === k && { color: '#fff' }]}>{l}</Text>
        </TouchableOpacity>
      ))}
    </ScrollView>
  );
}

function ItemRow({ i, n }: { i: Item; n: number }) {
  return (
    <View style={[s.item, i.failed && s.itemFail]} testID={`message-log-row-${n}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name={CH_ICON[i.channel]} size={14} color={CH_COLOR[i.channel]} />
        <Text style={[s.itemCh, { color: CH_COLOR[i.channel] }]}>{i.channel}</Text>
        <Text style={s.itemType}>· {i.type}</Text>
        <Text style={s.itemAt}>{uaeDate(i.at)} {uaeTime(i.at)}</Text>
      </View>
      <Text style={s.itemTitle} numberOfLines={2}>{i.title}</Text>
      {!!i.text && i.text !== i.title && <Text style={s.itemText} numberOfLines={4}>{i.text}</Text>}
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4, flexWrap: 'wrap' }}>
        <Text style={[s.itemStatus, { color: i.failed ? '#B91C1C' : i.ok ? '#047857' : Colors.textSecondary }]} testID={`message-log-status-${n}`}>{i.status}</Text>
        {!!i.to && <Text style={s.itemTo}>→ {i.to}{i.old_number ? ' (old number)' : ''}</Text>}
      </View>
      {!!i.reason && <Text style={s.itemReason} testID={`message-log-reason-${n}`}>{i.reason}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, margin: 14, marginBottom: 4, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 12, paddingVertical: 9 },
  searchInput: { flex: 1, fontSize: 14, color: Colors.textPrimary, padding: 0 },
  hits: { marginHorizontal: 14, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  hit: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  hitName: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  hitMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  hint: { fontSize: 12.5, color: Colors.textSecondary, textAlign: 'center', paddingVertical: 18 },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600' },
  person: { backgroundColor: '#FDF2F5', borderRadius: 14, padding: 12 },
  personName: { fontSize: 15.5, fontWeight: '800', color: Colors.textPrimary },
  contacts: { fontSize: 11.5, color: '#374151', marginTop: 6, lineHeight: 16 },
  stats: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  stat: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 10, paddingVertical: 7, minWidth: 64 },
  statN: { fontSize: 17, fontWeight: '800' },
  statL: { fontSize: 10.5, color: Colors.textSecondary },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  chipSmall: { paddingHorizontal: 10, paddingVertical: 4 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  item: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10 },
  itemFail: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  itemCh: { fontSize: 11.5, fontWeight: '800' },
  itemType: { fontSize: 11.5, color: Colors.textSecondary, flex: 1 },
  itemAt: { fontSize: 11, color: Colors.textSecondary, fontVariant: ['tabular-nums'] },
  itemTitle: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, marginTop: 4 },
  itemText: { fontSize: 12, color: '#4B5563', marginTop: 2, lineHeight: 16 },
  itemStatus: { fontSize: 12, fontWeight: '800' },
  itemTo: { fontSize: 11, color: Colors.textSecondary },
  itemReason: { fontSize: 11.5, color: '#B91C1C', marginTop: 2 },
});
