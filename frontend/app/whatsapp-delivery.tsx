/** pt.317 — WhatsApp delivery board for the IT team (+ 007 / 107 / SuperAdmin): every message Nishka One sent,
 *  paired with the provider's delivery / read receipts; flagged numbers first. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, ScrollView, RefreshControl, TextInput } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { TICK, tickOf, uaeDate, uaeTime, shortName } from '../components/tickets/ticks';

interface Row { log_id: string; name: string; employee_id?: string | null; department?: string | null; phone_masked: string; label: string; kind?: string | null; message: string; sent_at: string; tick: string; tick_at?: string | null; error?: string | null; tick_error?: string | null; ticket_id?: string | null; pr_id?: string | null }
interface Flag { phone_masked: string; name: string; employee_id?: string | null; department?: string | null; tick: string; error?: string | null; last_at: string; label?: string; sends: number; fails: number; reached: number }
interface Board { days: number; connection: { connected: boolean; receipts_30d: number; last_receipt_at?: string | null; hint?: string | null; setup_steps?: string[] | null }; summary: Record<string, number>; flagged: Flag[]; rows: Row[]; labels: string[]; safety_mode: boolean }
const WA = '#128C7E';

export default function WhatsAppDeliveryScreen() {
  const router = useRouter();
  const { user, isLoading } = useAuthStore();
  const [data, setData] = useState<Board | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(7);
  const [label, setLabel] = useState('');
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [showSteps, setShowSteps] = useState(false);

  const load = useCallback(async () => {
    try { const r = await api.get('/whatsapp/delivery/board', { params: { days, source: label, q } }); setData(r.data); setErr(null); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the delivery board'); }
    finally { setLoading(false); }
  }, [days, label, q]);
  useEffect(() => { if (!isLoading && !user) router.replace('/login'); }, [isLoading, user]);
  useEffect(() => { if (user) load(); }, [user, load]);

  const sm = data?.summary || {};
  const chips: [string, number][] = [['read', sm.read || 0], ['delivered', sm.delivered || 0], ['sent', sm.sent || 0], ['awaiting', sm.awaiting || 0], ['failed', sm.failed || 0], ['suppressed', sm.suppressed || 0]];
  let lastDay = '';

  return (
    <SafeAreaView style={styles.container} testID="wa-delivery-screen">
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>WhatsApp delivery</Text>
          <Text style={styles.headerSub}>Sent · delivered · read — flagged numbers first</Text>
        </View>
        <TouchableOpacity onPress={load} testID="wa-refresh"><Ionicons name="refresh" size={20} color={WA} /></TouchableOpacity>
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16, paddingBottom: 40, gap: 12 }} refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}>
        {err && <View style={styles.errBox} testID="wa-error"><Ionicons name="lock-closed" size={16} color="#B91C1C" /><Text style={styles.errTxt}>{err}</Text></View>}
        {data && (
          <>
            <View style={[styles.banner, { backgroundColor: data.connection.connected ? '#ECFDF5' : '#FFFBEB', borderColor: data.connection.connected ? '#6EE7B7' : '#FCD34D' }]} testID="wa-connection">
              <Ionicons name={data.connection.connected ? 'cloud-done-outline' : 'cloud-offline-outline'} size={20} color={data.connection.connected ? '#047857' : '#B45309'} />
              <View style={{ flex: 1 }}>
                <Text style={[styles.bannerTitle, { color: data.connection.connected ? '#047857' : '#B45309' }]} testID="wa-connection-title">
                  {data.connection.connected ? `Receipts connected · ${data.connection.receipts_30d} callbacks in 30 days` : 'Receipts not connected'}
                </Text>
                <Text style={styles.bannerTxt}>{data.connection.connected ? `Last callback ${uaeDate(data.connection.last_receipt_at)} ${uaeTime(data.connection.last_receipt_at)}. Ticks below are real delivery / read confirmations.` : data.connection.hint}</Text>
                {!data.connection.connected && !!data.connection.setup_steps && (
                  <TouchableOpacity onPress={() => setShowSteps(!showSteps)} testID="wa-setup-toggle"><Text style={styles.link}>{showSteps ? 'Hide' : 'How to connect (ConnectPanels)'}</Text></TouchableOpacity>
                )}
                {showSteps && data.connection.setup_steps?.map((s, i) => <Text key={i} style={styles.step}>{i + 1}. {s}</Text>)}
                {data.safety_mode && <Text style={[styles.bannerTxt, { fontStyle: 'italic' }]}>Preview environment: sends are suppressed here (◌), nothing reaches staff.</Text>}
              </View>
            </View>

            <View style={styles.chips}>
              {chips.map(([k, n]) => { const t = TICK[k]; return (
                <View key={k} style={[styles.chip, n ? { backgroundColor: t.color + '1A', borderColor: t.color + '55' } : null]} testID={`wa-sum-${k}`}>
                  <Text style={[styles.chipGlyph, { color: n ? t.color : '#94A3B8' }]}>{t.glyph}</Text>
                  <Text style={[styles.chipTxt, { color: n ? t.color : '#94A3B8' }]}>{n} {t.label.toLowerCase()}</Text>
                </View>); })}
            </View>

            <View style={styles.filters}>
              {[7, 14, 30].map((d) => (
                <TouchableOpacity key={d} style={[styles.fchip, days === d && styles.fchipOn]} onPress={() => setDays(d)} testID={`wa-days-${d}`}><Text style={[styles.fchipTxt, days === d && styles.fchipTxtOn]}>{d} days</Text></TouchableOpacity>
              ))}
              <View style={{ width: 1, height: 20, backgroundColor: Colors.border, marginHorizontal: 2 }} />
              <TouchableOpacity style={[styles.fchip, !label && styles.fchipOn]} onPress={() => setLabel('')} testID="wa-label-all"><Text style={[styles.fchipTxt, !label && styles.fchipTxtOn]}>All</Text></TouchableOpacity>
              {data.labels.map((l) => (
                <TouchableOpacity key={l} style={[styles.fchip, label === l && styles.fchipOn]} onPress={() => setLabel(label === l ? '' : l)} testID={`wa-label-${l.replace(/\s+/g, '-').toLowerCase()}`}><Text style={[styles.fchipTxt, label === l && styles.fchipTxtOn]}>{l}</Text></TouchableOpacity>
              ))}
            </View>
            <View style={styles.search}><Ionicons name="search" size={16} color={Colors.textSecondary} /><TextInput style={styles.searchIn} value={q} onChangeText={setQ} onSubmitEditing={load} placeholder="Name, employee id or words in the message" placeholderTextColor={Colors.textDisabled} testID="wa-search" returnKeyType="search" /></View>

            <View style={styles.card} testID="wa-flagged">
              <View style={styles.cardHead}><Ionicons name="flag" size={16} color="#DC2626" /><Text style={[styles.cardTitle, { color: '#DC2626' }]}>Flagged numbers · {data.flagged.length}</Text></View>
              {!data.flagged.length ? <Text style={styles.empty} testID="wa-flagged-empty">{data.connection.connected ? 'Nothing flagged — every latest message was delivered or read.' : 'No failed sends. Undelivered / unread flags need the receipts connection above.'}</Text>
                : data.flagged.map((f) => { const t = tickOf(f.tick); return (
                  <View key={f.phone_masked + f.last_at} style={styles.flagRow} testID={`wa-flag-${f.employee_id || f.phone_masked}`}>
                    <Text style={[styles.glyph, { color: t.color }]}>{t.glyph}</Text>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.name}>{shortName(f.name)}{f.employee_id ? <Text style={styles.eid}> #{f.employee_id}</Text> : null} <Text style={styles.eid}>{f.phone_masked}</Text></Text>
                      <Text style={styles.meta}>{t.label}{f.error ? ` — ${f.error}` : ''} · last {uaeDate(f.last_at)} {uaeTime(f.last_at)} ({f.label}) · {f.sends} send{f.sends !== 1 ? 's' : ''}, {f.fails} failed, {f.reached} reached</Text>
                    </View>
                  </View>); })}
            </View>

            <View style={styles.card} testID="wa-rows">
              <View style={styles.cardHead}><Ionicons name="logo-whatsapp" size={16} color={WA} /><Text style={styles.cardTitle}>Messages · {data.rows.length}</Text></View>
              {!data.rows.length && <Text style={styles.empty}>No WhatsApp messages in this window.</Text>}
              {data.rows.map((r) => {
                const day = uaeDate(r.sent_at);
                const showDay = day !== lastDay; lastDay = day;
                const t = tickOf(r.tick);
                const open = openId === r.log_id;
                return (
                  <View key={r.log_id}>
                    {showDay && <Text style={styles.day}>{day}</Text>}
                    <TouchableOpacity style={styles.row} onPress={() => setOpenId(open ? null : r.log_id)} testID={`wa-row-${r.log_id}`}>
                      <Text style={[styles.glyph, { color: t.color }]} testID={`wa-tick-${r.log_id}`}>{t.glyph}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.name} numberOfLines={1}>{shortName(r.name)}{r.employee_id ? <Text style={styles.eid}> #{r.employee_id}</Text> : null} <Text style={styles.kind}>· {r.label}{r.kind ? ` / ${r.kind.replace(/_/g, ' ')}` : ''}</Text></Text>
                        <Text style={styles.meta}>{uaeTime(r.sent_at)} · {t.label}{r.tick_at && r.tick !== 'sent' ? ` ${uaeTime(r.tick_at)}` : ''} · {r.phone_masked}{r.error || r.tick_error ? ` · ${r.error || r.tick_error}` : ''}</Text>
                        {open && <Text style={styles.msg}>{r.message}</Text>}
                        {open && !!r.ticket_id && <TouchableOpacity onPress={() => router.push(`/tickets/${r.ticket_id}` as any)} testID={`wa-open-ticket-${r.log_id}`}><Text style={styles.link}>Open {r.ticket_id}</Text></TouchableOpacity>}
                      </View>
                    </TouchableOpacity>
                  </View>
                );
              })}
            </View>
          </>
        )}
        {loading && !data && <ActivityIndicator color={WA} style={{ marginTop: 40 }} />}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary },
  errBox: { flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: '#FEF2F2', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: '#FECACA' },
  errTxt: { color: '#B91C1C', fontWeight: '600', flex: 1 },
  banner: { flexDirection: 'row', gap: 10, borderRadius: 12, padding: 12, borderWidth: 1 },
  bannerTitle: { fontSize: 13.5, fontWeight: '800' },
  bannerTxt: { fontSize: 12, color: Colors.textSecondary, marginTop: 2, lineHeight: 17 },
  step: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 4, lineHeight: 16 },
  link: { color: WA, fontWeight: '800', fontSize: 12, marginTop: 4 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 9, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipGlyph: { fontWeight: '900', fontSize: 12 },
  chipTxt: { fontSize: 11.5, fontWeight: '700' },
  filters: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' },
  fchip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  fchipOn: { backgroundColor: WA, borderColor: WA },
  fchipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  fchipTxtOn: { color: '#fff' },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 10 },
  searchIn: { flex: 1, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary },
  card: { backgroundColor: '#fff', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: Colors.border, gap: 6 },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 2 },
  cardTitle: { fontSize: 13, fontWeight: '800', color: WA },
  empty: { fontSize: 12.5, color: Colors.textSecondary },
  flagRow: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#FEE2E2' },
  row: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', paddingVertical: 6 },
  day: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, marginTop: 8, marginBottom: 2, letterSpacing: 0.5 },
  glyph: { fontSize: 15, fontWeight: '900', width: 26, textAlign: 'center', marginTop: 1 },
  name: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  eid: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  kind: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  meta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  msg: { fontSize: 12, color: Colors.textPrimary, marginTop: 4, backgroundColor: '#F8FAFC', borderRadius: 8, padding: 8 },
});
