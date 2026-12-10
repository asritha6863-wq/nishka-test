/** pt.633 — WhatsApp credit: the 'has run out' banner (who was warned) and the approval / roster / ticket messages refused
 *  meanwhile, with two ways to send them again: only what is still waiting, or everything as it was written. 007 + Super Admin. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { uaeDate, uaeTime, shortName } from '../tickets/ticks';

type Mode = 'waiting' | 'all';
interface Refused { log_id: string; name: string; employee_id?: string | null; phone_masked: string; group: string; label: string; kind?: string | null; sent_at: string; text: string; short: boolean; waiting: boolean; copies: number }
interface Status {
  empty: boolean; text: string; since?: string | null; refused_since: number; restored_at?: string | null;
  alerted: { employee_id: string; name: string; email: string; bell: string }[]; warn_list: { employee_id: string; name: string; email: boolean }[];
  days: number; refused: { messages: number; people: number; from?: string | null; to?: string | null };
  groups: { key: string; label: string; count: number; waiting: number }[]; all: number; waiting: number; rows: Refused[]; safety_mode: boolean;
}
const RED = '#B91C1C';
const WA = '#128C7E';
const DAYS = [3, 7, 14, 30];
const when = (iso?: string | null) => (iso ? `${uaeDate(iso)} ${uaeTime(iso)}` : '');
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;

function outcome(t: Record<string, number>, stopped: string | null): string {
  const went = t.sent + t.held;
  if (stopped === 'preview') return 'Preview copy: nothing is sent to staff from here. On the live app these messages go out.';
  if (stopped === 'no_credit') return `WhatsApp credit is still empty — please top up first.${went ? ` ${plural(went, 'message')} went out before it stopped.` : ' Nothing was sent.'}`;
  const parts = [`${plural(t.sent, 'message')} sent again`];
  if (t.held) parts.push(`${t.held} held for Tuesday 10:00 (store heads get nothing on a Monday)`);
  if (t.muted) parts.push(`${t.muted} not sent — the person switched these alerts off`);
  if (t.failed) parts.push(`${t.failed} could not be delivered (see the messages below)`);
  return parts.join(' · ');
}

export function CreditCard({ onDone }: { onDone?: () => void }) {
  const [st, setSt] = useState<Status | null>(null);
  const [days, setDays] = useState(7);
  const [ask, setAsk] = useState<Mode | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [result, setResult] = useState('');
  const [open, setOpen] = useState(false);

  const load = useCallback(async () => {
    try { setSt((await api.get('/whatsapp/credit/status', { params: { days }, timeout: 60000 })).data); } catch { setSt(null); }
  }, [days]);
  useEffect(() => { load(); }, [load]);

  const run = async (mode: Mode) => {
    setAsk(null); setBusy(true); setResult('');
    const tot: Record<string, number> = { sent: 0, held: 0, muted: 0, failed: 0 };
    let stopped: string | null = null;
    try {
      for (let i = 0; i < 60; i++) {
        const r = (await api.post('/whatsapp/credit/resend', { mode, days, limit: 25 }, { timeout: 180000 })).data;
        Object.keys(tot).forEach((k) => { tot[k] += r[k] || 0; });
        stopped = r.stopped || null;
        setProgress(`${tot.sent + tot.held} sent · ${r.left} to go…`);
        if (stopped || !r.left || !(r.sent + r.held + r.muted + r.failed)) break;
      }
      setResult(outcome(tot, stopped));
    } catch (e: any) { setResult(e?.response?.data?.detail || 'Could not send — please try again.'); }
    finally { setBusy(false); setProgress(''); load(); onDone?.(); }
  };

  if (!st || (!st.empty && !st.refused.messages && !result)) return null;
  const warned = st.alerted.length ? st.alerted : st.warn_list;
  return (
    <View style={{ gap: 10 }} testID="wa-credit-card">
      {st.empty && (
        <View style={s.alert} testID="wa-credit-empty">
          <Ionicons name="warning" size={20} color={RED} />
          <View style={{ flex: 1 }}>
            <Text style={s.alertTitle} testID="wa-credit-empty-title">{st.text}</Text>
            <Text style={s.alertTxt} testID="wa-credit-empty-detail">Messages are refused since {when(st.since)} · {plural(st.refused_since, 'message')} so far. Sign-in codes still arrive by e-mail.</Text>
            <Text style={s.alertTxt} testID="wa-credit-warned">{st.alerted.length ? 'Warned by e-mail and app bell' : 'The warning goes to'}: {warned.map((p) => shortName(p.name)).join(', ') || '—'}</Text>
          </View>
        </View>
      )}
      {(st.refused.messages > 0 || !!result) && (
        <View style={s.card} testID="wa-credit-refused">
          <View style={s.head}><Ionicons name="refresh-circle" size={17} color={RED} /><Text style={s.title} testID="wa-credit-refused-title">Refused while the credit was empty · {st.all}</Text></View>
          <Text style={s.sub} testID="wa-credit-refused-range">{st.refused.messages ? `${plural(st.refused.messages, 'message')} to ${plural(st.refused.people, 'person')}, ${when(st.refused.from)} – ${when(st.refused.to)}. Approval, roster and ticket alerts only — sign-in codes are never sent again.` : 'Nothing is left to send again in this period.'}</Text>
          <View style={s.row}>
            {DAYS.map((d) => (
              <TouchableOpacity key={d} style={[s.chip, days === d && s.chipOn]} onPress={() => { setDays(d); setResult(''); }} disabled={busy} testID={`wa-credit-days-${d}`}><Text style={[s.chipTxt, days === d && { color: '#fff' }]}>{d} days</Text></TouchableOpacity>
            ))}
          </View>
          <View style={s.row}>
            {st.groups.map((g) => (
              <View key={g.key} style={s.group} testID={`wa-credit-group-${g.key}`}><Text style={s.groupN}>{g.count}</Text><Text style={s.groupL}>{g.label}</Text><Text style={s.groupW}>{g.waiting} still waiting</Text></View>
            ))}
          </View>
          {!ask && !busy && (
            <View style={s.row}>
              <TouchableOpacity style={[s.btn, !st.waiting && s.btnOff]} disabled={!st.waiting} onPress={() => setAsk('waiting')} testID="wa-credit-resend-waiting"><Ionicons name="hourglass-outline" size={14} color="#fff" /><Text style={s.btnTxt}>Resend what is still waiting · {st.waiting}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, s.btnAlt, !st.all && s.btnOff]} disabled={!st.all} onPress={() => setAsk('all')} testID="wa-credit-resend-all"><Ionicons name="albums-outline" size={14} color={WA} /><Text style={[s.btnTxt, { color: WA }]}>Resend everything refused · {st.all}</Text></TouchableOpacity>
            </View>
          )}
          {!!ask && (
            <View style={s.confirm} testID="wa-credit-confirm">
              <Text style={s.confirmTxt} testID="wa-credit-confirm-text">{ask === 'waiting'
                ? `Send ${plural(st.waiting, 'message')} again — only for requests, tickets and rosters that are still waiting, the latest message for each?`
                : `Send all ${plural(st.all, 'refused message')} again, each as it was written — also the ones that may be settled by now?`}</Text>
              <View style={s.row}>
                <TouchableOpacity style={s.btn} onPress={() => run(ask)} testID="wa-credit-confirm-send"><Text style={s.btnTxt}>Send now</Text></TouchableOpacity>
                <TouchableOpacity style={[s.btn, s.btnAlt]} onPress={() => setAsk(null)} testID="wa-credit-confirm-cancel"><Text style={[s.btnTxt, { color: WA }]}>Cancel</Text></TouchableOpacity>
              </View>
            </View>
          )}
          {busy && <View style={[s.row, { alignItems: 'center' }]} testID="wa-credit-progress"><ActivityIndicator size="small" color={WA} /><Text style={s.sub}>{progress || 'Sending…'}</Text></View>}
          {!!result && <Text style={s.result} testID="wa-credit-result">{result}</Text>}
          {st.rows.length > 0 && <TouchableOpacity onPress={() => setOpen(!open)} testID="wa-credit-list-toggle"><Text style={s.link}>{open ? 'Hide the messages' : `Show the messages (${st.rows.length}${st.all > st.rows.length ? ` of ${st.all}` : ''})`}</Text></TouchableOpacity>}
          {open && st.rows.map((r) => (
            <View key={r.log_id} style={s.item} testID={`wa-credit-row-${r.log_id}`}>
              <Text style={s.itemName} numberOfLines={1}>{shortName(r.name)}{r.employee_id ? ` #${r.employee_id}` : ''} <Text style={s.itemMeta}>· {r.label}{r.kind ? ` / ${r.kind.replace(/_/g, ' ')}` : ''}</Text></Text>
              <Text style={s.itemMeta}>{when(r.sent_at)} · {r.phone_masked}{r.copies > 1 ? ` · refused ${r.copies} times` : ''} · <Text style={{ color: r.waiting ? '#047857' : Colors.textSecondary, fontWeight: '700' }}>{r.waiting ? 'still waiting' : 'not waiting any more'}</Text></Text>
              <Text style={s.itemTxt} numberOfLines={4}>{r.text}</Text>
              {r.short && <Text style={s.itemNote}>Refused before the full text was kept — it goes out shortened, with a link to open the rest.</Text>}
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  alert: { flexDirection: 'row', gap: 10, borderRadius: 12, padding: 12, borderWidth: 1, backgroundColor: '#FEF2F2', borderColor: '#FCA5A5' },
  alertTitle: { fontSize: 14, fontWeight: '800', color: RED },
  alertTxt: { fontSize: 12, color: '#7F1D1D', marginTop: 3, lineHeight: 17 },
  card: { backgroundColor: '#fff', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: '#FECACA', gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13, fontWeight: '800', color: RED },
  sub: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipOn: { backgroundColor: WA, borderColor: WA },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  group: { flexGrow: 1, minWidth: 96, backgroundColor: '#F8FAFC', borderRadius: 10, padding: 8 },
  groupN: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  groupL: { fontSize: 11, color: Colors.textSecondary },
  groupW: { fontSize: 11, color: '#047857', fontWeight: '700', marginTop: 2 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: WA, borderWidth: 1, borderColor: WA, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999 },
  btnAlt: { backgroundColor: '#fff' },
  btnOff: { opacity: 0.45 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  confirm: { backgroundColor: '#F0FDF4', borderRadius: 10, padding: 10, gap: 8, borderWidth: 1, borderColor: '#BBF7D0' },
  confirmTxt: { fontSize: 12.5, color: Colors.textPrimary, lineHeight: 18 },
  result: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, backgroundColor: '#F8FAFC', borderRadius: 8, padding: 8, lineHeight: 18 },
  link: { color: WA, fontWeight: '800', fontSize: 12 },
  item: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 6, gap: 2 },
  itemName: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  itemMeta: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  itemTxt: { fontSize: 12, color: Colors.textPrimary, backgroundColor: '#F8FAFC', borderRadius: 8, padding: 8, marginTop: 2 },
  itemNote: { fontSize: 11, color: '#9A3412' },
});
