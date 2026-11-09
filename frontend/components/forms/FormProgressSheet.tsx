import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Platform, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';

interface Pending { employee_id: string; name: string }
interface BranchRow { branch: string; total: number; filled: number; pct: number; pending: Pending[] }
interface Progress {
  form: { title: string }; total: number; filled: number; pending: number; pct: number; by_branch: BranchRow[];
  assignment?: { end_date?: string | null } | null; whatsapp_nudge?: { at: string; sent: number; failed: number } | null;
}

const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString('en-GB') : '—');
const fmtWhen = (s?: string | null) => (s ? new Date(s).toLocaleString('en-GB', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

export const FormProgressSheet: React.FC<{ formId: string | null; canNudge: boolean; onClose: () => void }> = ({ formId, canNudge, onClose }) => {
  const [data, setData] = useState<Progress | null>(null);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [nudging, setNudging] = useState(false);
  const [nudgeMsg, setNudgeMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!formId) return;
    setLoading(true);
    try { setData((await api.get(`/forms/${formId}/progress`)).data); } catch { setData(null); } finally { setLoading(false); }
  }, [formId]);

  useEffect(() => { setData(null); setNudgeMsg(null); setOpen(null); load(); }, [load]);
  useEffect(() => {
    if (!formId) return;
    const t = setInterval(load, 30000);   // "live": refresh every 30 s while the board is open
    return () => clearInterval(t);
  }, [formId, load]);

  const doNudge = async () => {
    if (!formId || !data) return;
    setNudging(true); setNudgeMsg(null);
    try {
      const r = (await api.post(`/forms/${formId}/whatsapp-nudge?only_pending=true`)).data;
      const parts = [`Sent to ${r.sent}`];
      if (r.failed) parts.push(`${r.failed} failed`);
      if (r.suppressed) parts.push(`${r.suppressed} suppressed (preview)`);
      if (r.skipped_no_phone?.length) parts.push(`${r.skipped_no_phone.length} without a mobile`);
      setNudgeMsg(parts.join(' · '));
      load();
    } catch (e: any) {
      setNudgeMsg(e?.response?.data?.detail || 'Could not send');
    } finally { setNudging(false); }
  };

  const confirmNudge = () => {
    const n = data?.pending || 0;
    const msg = `WhatsApp the ${n} people who have not filled "${data?.form?.title}" yet?`;
    if (Platform.OS === 'web') { if (window.confirm(msg)) doNudge(); return; }
    Alert.alert('Send WhatsApp reminder', msg, [{ text: 'Cancel', style: 'cancel' }, { text: `Send to ${n}`, onPress: doNudge }]);
  };

  return (
    <Modal visible={!!formId} animationType="slide" transparent onRequestClose={onClose}>
      <View style={st.backdrop}>
        <View style={st.sheet} testID="form-progress-sheet">
          <View style={st.head}>
            <Text style={st.title} numberOfLines={2}>{data?.form?.title || 'Fill progress'}</Text>
            <TouchableOpacity onPress={onClose} testID="form-progress-close" style={st.iconBtn}><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          {loading && !data ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 24 }} /> : !data ? (
            <Text style={st.muted}>Could not load the progress.</Text>
          ) : (
            <ScrollView showsVerticalScrollIndicator={false}>
              <View style={st.totals}>
                <Text style={st.big} testID="form-progress-filled">{data.filled}<Text style={st.of}> / {data.total} filled</Text></Text>
                <Text style={st.muted}>Due {fmtDate(data.assignment?.end_date)} · {data.pending} still pending</Text>
                <View style={st.bar}><View style={[st.fill, { width: `${data.pct}%` as any }]} /></View>
              </View>
              {canNudge && data.pending > 0 && (
                <TouchableOpacity style={[st.nudge, nudging && { opacity: 0.6 }]} disabled={nudging} onPress={confirmNudge} testID="form-progress-nudge">
                  <Ionicons name="logo-whatsapp" size={18} color="#fff" />
                  <Text style={st.nudgeTxt}>{nudging ? 'Sending…' : `WhatsApp the ${data.pending} who haven't filled it`}</Text>
                </TouchableOpacity>
              )}
              {!!nudgeMsg && <Text style={st.nudgeMsg} testID="form-progress-nudge-result">{nudgeMsg}</Text>}
              {!!data.whatsapp_nudge?.at && !nudgeMsg && <Text style={st.muted}>Last reminder {fmtWhen(data.whatsapp_nudge.at)} · sent to {data.whatsapp_nudge.sent}</Text>}
              {data.by_branch.map((b) => (
                <View key={b.branch} style={st.row} testID={`form-progress-branch-${b.branch}`}>
                  <TouchableOpacity style={st.rowHead} onPress={() => setOpen(open === b.branch ? null : b.branch)}>
                    <Text style={st.branch}>{b.branch}</Text>
                    <Text style={[st.count, { color: b.filled === b.total ? '#10B981' : '#B45309' }]}>{b.filled}/{b.total}</Text>
                    <Ionicons name={open === b.branch ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
                  </TouchableOpacity>
                  <View style={st.miniBar}><View style={[st.miniFill, { width: `${b.pct}%` as any }]} /></View>
                  {open === b.branch && (b.pending.length === 0 ? <Text style={st.done}>Everyone has filled it</Text> : (
                    <Text style={st.names}>{b.pending.map((p) => `${p.name} (#${p.employee_id})`).join(' · ')}</Text>
                  ))}
                </View>
              ))}
              <View style={{ height: 24 }} />
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
};

const st = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.35)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 18, maxHeight: '88%' },
  head: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 8 },
  title: { flex: 1, fontSize: 15, fontWeight: '700', color: Colors.textPrimary, paddingRight: 8 },
  iconBtn: { padding: 4 },
  totals: { marginBottom: 12 },
  big: { fontSize: 28, fontWeight: '800', color: Colors.textPrimary },
  of: { fontSize: 14, fontWeight: '600', color: Colors.textSecondary },
  muted: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  bar: { height: 8, backgroundColor: '#F1F5F9', borderRadius: 999, marginTop: 8, overflow: 'hidden' },
  fill: { height: 8, backgroundColor: '#10B981', borderRadius: 999 },
  nudge: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#128C7E', paddingVertical: 12, borderRadius: 10, marginBottom: 8 },
  nudgeTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  nudgeMsg: { fontSize: 12, color: '#065F46', backgroundColor: '#ECFDF5', padding: 8, borderRadius: 8, marginBottom: 8 },
  row: { paddingVertical: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  rowHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  branch: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  count: { fontSize: 13, fontWeight: '800' },
  miniBar: { height: 4, backgroundColor: '#F1F5F9', borderRadius: 999, marginTop: 6, overflow: 'hidden' },
  miniFill: { height: 4, backgroundColor: '#10B981' },
  names: { fontSize: 12, color: '#9A3412', marginTop: 8, lineHeight: 18 },
  done: { fontSize: 12, color: '#10B981', marginTop: 8, fontWeight: '600' },
});
