/**
 * pt.436 — Awaiting supplier confirmation: e-mailed POs the supplier has not confirmed yet — how long, reminders sent
 * (WhatsApp + e-mail chase every 2 working days), whether the buyer has been told — with a one-tap "Remind now".
 * Hides itself on 403 and when nothing is outstanding.
 */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { DhText } from './Dirham';
import { money } from './SpendCard';

type Ack = { waiting_days?: number; reminders: number; auto_reminders?: number; max: number | null; last_sent_at?: string | null; next_due_at?: string | null; exhausted?: boolean; escalated?: { at: string; after_reminders: number } | null; to?: string | null; phone?: string | null; requested_at?: string | null };
type Row = { po_id: string; number: string; pr_id?: string; supplier: string; branch: string; total: number; ack: Ack; can_remind: boolean };
type Board = { awaiting: Row[]; count: number; overdue: number; escalated: number; mode: string; max: number | null; after_working_days: number; whatsapp: boolean; email: boolean };

const ddmm = (s?: string | null) => { if (!s) return ''; const d = new Date(s); return isNaN(+d) ? '' : `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };

export function AckChaseCard() {
  const router = useRouter();
  const [data, setData] = useState<Board | null>(null);
  const [state, setState] = useState<'loading' | 'ok' | 'hidden'>('loading');
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  const load = useCallback(() => { api.get('/procurement/ack-chase/awaiting', { timeout: 20000 }).then((r) => { setData(r.data); setState('ok'); }).catch(() => setState('hidden')); }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  if (state === 'hidden') return null;
  if (state === 'loading' || !data) return <View style={styles.card} testID="ack-card-loading"><ActivityIndicator size="small" color={Colors.primary} /></View>;
  if (!data.count) return null;
  const rows = open ? data.awaiting : data.awaiting.slice(0, 3);
  const remind = async (r: Row) => {
    setBusy(r.po_id); setMsg('');
    try { const res = (await api.post(`/procurement/purchase-orders/${r.po_id}/ack/remind`, {}, { timeout: 60000 })).data; setMsg(res.message || 'Reminder sent'); load(); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not remind the supplier'); }
    finally { setBusy(null); }
  };
  const chan = [data.whatsapp ? 'WhatsApp' : null, data.email ? 'e-mail' : null].filter(Boolean).join(' + ') || 'no channel';
  return (
    <View style={styles.card} testID="ack-card">
      <View style={styles.head}>
        <View style={{ flex: 1 }}>
          <Text style={styles.eyebrow}>AWAITING SUPPLIER CONFIRMATION</Text>
          <Text style={styles.total} testID="ack-card-count">{data.count} purchase order{data.count === 1 ? '' : 's'}</Text>
          <Text style={styles.sub} testID="ack-card-sub">{data.overdue ? `${data.overdue} overdue · ` : ''}chased by {chan} after {data.after_working_days} working days{data.max ? `, up to ${data.max}×` : ', until confirmed'}{data.escalated ? ` · ${data.escalated} buyer told` : ''}</Text>
        </View>
        <Ionicons name="hourglass-outline" size={18} color="#B45309" />
      </View>
      {rows.map((r) => (
        <TouchableOpacity key={r.po_id} style={styles.row} onPress={() => r.pr_id && router.push(`/procurement/${r.pr_id}` as any)} activeOpacity={0.8} testID={`ack-row-${r.number}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.rowTitle}>{r.number} · {r.supplier}</Text>
            <DhText style={styles.rowSub} text={`${r.branch} · ${money(r.total)} · ${r.ack.reminders ? `last reminder ${ddmm(r.ack.last_sent_at)}` : `sent ${ddmm(r.ack.requested_at)}`} · ${r.ack.auto_reminders || 0}${r.ack.max ? `/${r.ack.max}` : ''} auto${(r.ack.reminders - (r.ack.auto_reminders || 0)) > 0 ? ` + ${r.ack.reminders - (r.ack.auto_reminders || 0)} manual` : ''}${r.ack.next_due_at ? ` · next ${ddmm(r.ack.next_due_at)}` : r.ack.exhausted ? ' · automatic reminders done' : ''}${r.ack.escalated ? ' · buyer told' : ''}`} />
            <Text style={[styles.rowSub, { color: '#6B7280' }]}>{[r.ack.to, r.ack.phone ? `+${r.ack.phone}` : null].filter(Boolean).join(' · ') || 'no e-mail / WhatsApp on the supplier card'}</Text>
          </View>
          <View style={{ alignItems: 'flex-end', gap: 6 }}>
            <Text style={[styles.wait, (r.ack.waiting_days || 0) >= data.after_working_days && { color: '#B45309' }]} testID={`ack-wait-${r.number}`}>{r.ack.waiting_days ?? 0} wd</Text>
            {r.can_remind && (
              <TouchableOpacity style={styles.remind} disabled={busy === r.po_id} onPress={() => remind(r)} testID={`ack-remind-${r.number}`}>
                {busy === r.po_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.remindTxt}>Remind now</Text>}
              </TouchableOpacity>
            )}
          </View>
        </TouchableOpacity>
      ))}
      {!!msg && <Text style={styles.msg} testID="ack-card-msg">{msg}</Text>}
      {data.count > 3 && <TouchableOpacity onPress={() => setOpen((v) => !v)} testID="ack-card-toggle"><Text style={styles.more}>{open ? 'Show fewer' : `Show all ${data.count}`}</Text></TouchableOpacity>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: '#FDE68A', padding: 12, gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  eyebrow: { fontSize: 10, fontWeight: '800', letterSpacing: 0.8, color: '#B45309' },
  total: { fontSize: 16, fontWeight: '900', color: Colors.textPrimary, marginTop: 2 },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, lineHeight: 15 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingTop: 8, borderTopWidth: 1, borderTopColor: Colors.border },
  rowTitle: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  rowSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1, lineHeight: 14 },
  wait: { fontSize: 13, fontWeight: '900', color: Colors.textPrimary },
  remind: { backgroundColor: '#B45309', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, minWidth: 84, alignItems: 'center' },
  remindTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  msg: { fontSize: 11.5, color: '#065F46', backgroundColor: '#ECFDF5', borderRadius: 8, padding: 8 },
  more: { fontSize: 12, fontWeight: '800', color: Colors.primary, textAlign: 'center', paddingTop: 4 },
});
