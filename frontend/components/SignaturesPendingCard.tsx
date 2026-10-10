/** pt.346 — Home card: Signature Status Board — POs waiting on signatures (procurement / admins / finance / HR) + "your signature is needed" prompt for the signer. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Linking, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { SignaturePad, Pt } from './SignaturePad';

type Missing = { label: string; employee_id: string; name: string; unmapped?: boolean };
type Row = { po_id: string; number: string; branch: string; supplier?: string; total?: number; signed: number; total_boxes: number; missing: Missing[]; last_nudge?: { at: string; names: string } | null; my_labels?: string[] };
type Board = { count: number; pending: Row[]; mine: Row[]; can_remind: boolean; can_sign_for: boolean; manager: boolean; has_signature: boolean; staff_without_signature?: { employee_id: string; name: string }[] };

const notify = (title: string, msg: string) => (Platform.OS === 'web' ? window.alert(`${title}\n\n${msg}`) : Alert.alert(title, msg));
const ddmm = (iso?: string) => { if (!iso) return ''; const d = new Date(iso); const p = (n: number) => (n < 10 ? '0' : '') + n; return isNaN(d.getTime()) ? '' : `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`; };
const openPortal = (route: string) => {
  const url = `${String(api.defaults.baseURL || '').replace(/\/api\/?$/, '')}/api/portal?page=procurement&route=${encodeURIComponent(route)}`;
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener'); else Linking.openURL(url).catch(() => {});
};

export function SignaturesPendingCard({ employeeId }: { employeeId: string }) {
  const [b, setB] = useState<Board | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [pad, setPad] = useState(false);
  const [open, setOpen] = useState(false);
  const load = useCallback(async () => { try { const r = await api.get('/procurement/signatures/board'); setB(r.data); } catch { setB(null); } }, []);
  useEffect(() => { load(); }, [load]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  if (!b || (!b.mine.length && !(b.manager && b.pending.length))) return null;

  const remind = async (po?: Row) => {
    setBusy(po ? po.po_id : 'all');
    try {
      if (po) { const r = await api.post(`/procurement/purchase-orders/${po.po_id}/signatures/remind`, {}); notify('Reminder sent', r.data.message || 'Done'); }
      else { const r = await api.post('/procurement/signature-nudges/run-now', { dry_run: false }); notify('Reminders sent', `${r.data.nudged} purchase order(s) · the missing signers were pinged on WhatsApp + in-app.`); }
      await load();
    } catch (e: any) { notify('Could not remind', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(null); }
  };
  const sign = async (strokes: Pt[][], width: number, height: number) => {
    setBusy('sign');
    try { await api.post(`/users/${employeeId}/signature/draw`, { strokes, width, height, po_id: b.mine[0]?.po_id }); setPad(false); notify('Signature saved', `It now prints on ${b.mine.map((m) => m.number).join(', ')} and every future PO that names you.`); await load(); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(null); }
  };
  const rows = open ? b.pending : b.pending.slice(0, 4);

  return (
    <View style={styles.card} testID="signatures-pending-card">
      {b.mine.length > 0 && (
        <View style={styles.mine} testID="signatures-mine">
          <Ionicons name="create-outline" size={20} color="#7C3AED" />
          <View style={{ flex: 1 }}>
            <Text style={styles.mineTitle}>Your signature is needed</Text>
            <Text style={styles.mineTxt}>{b.mine.map((m) => `${m.number} · ${(m.my_labels || []).join(' / ')}`).join('  ·  ')}. Sign once — it prints on every PO that names you.</Text>
          </View>
          <TouchableOpacity style={styles.signBtn} onPress={() => setPad(true)} disabled={busy === 'sign'} testID="signatures-sign-now"><Ionicons name="pencil" size={14} color="#fff" /><Text style={styles.signTxt}>Sign now</Text></TouchableOpacity>
        </View>
      )}
      {b.manager && b.pending.length > 0 && (
        <>
          <View style={styles.head}>
            <Ionicons name="document-text-outline" size={18} color="#7C3AED" />
            <Text style={styles.title}>Signatures pending</Text>
            <Text style={styles.count} testID="signatures-pending-count">{b.count}</Text>
            {b.can_remind && <TouchableOpacity style={styles.remindAll} onPress={() => remind()} disabled={!!busy} testID="signatures-remind-all">{busy === 'all' ? <ActivityIndicator size="small" color="#7C3AED" /> : <Ionicons name="notifications-outline" size={14} color="#7C3AED" />}<Text style={styles.remindAllTxt}>Remind all</Text></TouchableOpacity>}
          </View>
          {rows.map((r) => (
            <TouchableOpacity key={r.po_id} style={styles.row} onPress={() => openPortal(`/purchase-orders/${r.po_id}`)} testID={`signatures-row-${r.number}`}>
              <View style={{ flex: 1 }}>
                <Text style={styles.num}>{r.number} <Text style={styles.sup}>· {r.supplier || r.branch}</Text></Text>
                <Text style={styles.missing} numberOfLines={2}>{r.signed}/{r.total_boxes} signed · waiting: {r.missing.map((m) => `${m.name || 'not mapped'} (${m.label.split(' ')[0]})`).join(', ')}</Text>
                {!!r.last_nudge?.at && <Text style={styles.nudge}>Last reminder {ddmm(r.last_nudge.at)}</Text>}
              </View>
              {b.can_remind && <TouchableOpacity style={styles.remind} onPress={() => remind(r)} disabled={!!busy} testID={`signatures-remind-${r.number}`}>{busy === r.po_id ? <ActivityIndicator size="small" color="#7C3AED" /> : <Ionicons name="notifications-outline" size={16} color="#7C3AED" />}</TouchableOpacity>}
            </TouchableOpacity>
          ))}
          {b.pending.length > 4 && <TouchableOpacity onPress={() => setOpen(!open)} testID="signatures-toggle"><Text style={styles.more}>{open ? 'Show less' : `Show all ${b.pending.length}`}</Text></TouchableOpacity>}
          {!!b.staff_without_signature?.length && <Text style={styles.gap} testID="signatures-gaps">{b.staff_without_signature.length} likely signer{b.staff_without_signature.length === 1 ? '' : 's'} still ha{b.staff_without_signature.length === 1 ? 's' : 've'} no signature on file — Employee Management in the portal lists them.</Text>}
        </>
      )}
      <SignaturePad visible={pad} onCancel={() => setPad(false)} onSave={sign} saving={busy === 'sign'} subtitle={`${b.mine.map((m) => m.number).join(', ')} · press harder or slow down for a thicker line.`} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 14, borderWidth: 1, borderColor: '#EDE9FE' },
  mine: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#F5F3FF', borderRadius: 12, padding: 12, marginBottom: 10 },
  mineTitle: { fontSize: 14, fontWeight: '800', color: '#4C1D95' },
  mineTxt: { fontSize: 12, color: '#5B21B6', marginTop: 2, lineHeight: 17 },
  signBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#7C3AED', paddingHorizontal: 12, paddingVertical: 9, borderRadius: 10 },
  signTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  title: { fontSize: 15, fontWeight: '800', color: '#14142B', flex: 1 },
  count: { backgroundColor: '#EDE9FE', color: '#5B21B6', fontWeight: '800', fontSize: 12, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, overflow: 'hidden' },
  remindAll: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#DDD6FE' },
  remindAllTxt: { color: '#7C3AED', fontWeight: '800', fontSize: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  num: { fontSize: 13.5, fontWeight: '800', color: '#14142B', fontVariant: ['tabular-nums'] },
  sup: { fontWeight: '600', color: '#6B7280', fontSize: 12.5 },
  missing: { fontSize: 12, color: '#6B7280', marginTop: 2, lineHeight: 16 },
  nudge: { fontSize: 11, color: '#9CA3AF', marginTop: 2 },
  remind: { width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center', backgroundColor: '#F5F3FF' },
  more: { color: Colors.primary, fontWeight: '700', fontSize: 12.5, marginTop: 6 },
  gap: { fontSize: 11.5, color: '#92400E', backgroundColor: '#FEF3C7', borderRadius: 8, padding: 8, marginTop: 10 },
});
