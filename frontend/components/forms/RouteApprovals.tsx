import React, { useState } from 'react';
import { Alert, Platform, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';
import { RouteHistory } from './RouteHistory';

export interface QueueItem {
  response_id: string; form: { form_id: string; title: string } | null; employee: { employee_id: string; name: string; branch_id?: string };
  submitted_at?: string; comments?: string; step: { index: number; label: string; is_final: boolean; of: number }; route_name?: string;
  approved_so_far: { label: string; by?: string; at?: string; comment?: string }[];
  on_behalf_of?: string | null;
}

const dmy = (s?: string) => { if (!s) return ''; const d = new Date(s); return isNaN(d.getTime()) ? '' : `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`; };

/** pt.479 — "To approve" cards: middle steps approve & forward or return; the final step opens the scored review. */
export const RouteApprovals: React.FC<{ items: QueueItem[]; actorId: string; onChanged: () => void; onReview: (item: QueueItem) => void }> = ({ items, actorId, onChanged, onReview }) => {
  const [returning, setReturning] = useState<string | null>(null);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  const act = async (item: QueueItem, action: 'approve' | 'return') => {
    setBusy(item.response_id);
    try {
      const r = await api.post(`/responses/${item.response_id}/route-action`, { actor_id: actorId, action, comment: action === 'return' ? comment : undefined });
      const msg = action === 'return' ? 'Returned to the employee' : r.data.next_step ? `Forwarded to ${r.data.next_step}` : 'Approved — HR can see it now';
      if (Platform.OS === 'web') window.alert(msg); else Alert.alert('Done', msg);
      setReturning(null); setComment(''); onChanged();
    } catch (e: any) {
      const d = e?.response?.data?.detail || 'Could not do that';
      if (Platform.OS === 'web') window.alert(d); else Alert.alert('Not possible', d);
    } finally { setBusy(null); }
  };

  if (!items.length) return null;
  return (
    <View testID="route-approvals">
      <Text style={st.h}>To approve ({items.length})</Text>
      {items.map((it) => (
        <View key={it.response_id} style={st.card} testID={`route-approval-${it.response_id}`}>
          <View style={st.row}>
            <View style={st.avatar}><Text style={st.avatarTxt}>{(it.employee?.name || 'U').charAt(0)}</Text></View>
            <View style={{ flex: 1 }}>
              <Text style={st.name}>{it.employee?.name}</Text>
              <Text style={st.muted}>#{it.employee?.employee_id}{it.employee?.branch_id ? ` · ${it.employee.branch_id}` : ''}{it.submitted_at ? ` · sent ${dmy(it.submitted_at)}` : ''}</Text>
            </View>
            <View style={[st.pill, it.step.is_final ? st.pillFinal : null]}>
              <Text style={[st.pillTxt, it.step.is_final ? { color: '#065F46' } : null]}>{it.step.is_final ? 'FINAL · SCORE' : `STEP ${it.step.index + 1}/${it.step.of}`}</Text>
            </View>
          </View>
          <Text style={st.form}>{it.form?.title || 'Assessment form'}</Text>
          <Text style={st.muted}>Route: {it.route_name}{it.approved_so_far.length ? ` · approved by ${it.approved_so_far.map((a) => a.by || a.label).join(', ')}` : ''}</Text>
          {!!it.on_behalf_of && (
            <View style={st.behalf} testID={`route-behalf-${it.response_id}`}><Ionicons name="swap-horizontal-outline" size={12} color="#0F766E" /><Text style={st.behalfTxt}>Standing in for {it.on_behalf_of}</Text></View>
          )}
          {!!it.comments && <Text style={st.comment}>“{it.comments}”</Text>}
          <RouteHistory responseId={it.response_id} collapsible />
          {it.step.is_final ? (
            <TouchableOpacity style={st.primary} onPress={() => onReview(it)} testID={`route-review-${it.response_id}`}>
              <Ionicons name="create-outline" size={16} color="#fff" /><Text style={st.primaryTxt}>Review & score</Text>
            </TouchableOpacity>
          ) : returning === it.response_id ? (
            <View>
              <TextInput style={st.input} placeholder="What should the employee change?" value={comment} onChangeText={setComment} multiline testID={`route-return-comment-${it.response_id}`} />
              <View style={st.btnRow}>
                <TouchableOpacity style={st.ghost} onPress={() => { setReturning(null); setComment(''); }}><Text style={st.ghostTxt}>Cancel</Text></TouchableOpacity>
                <TouchableOpacity style={[st.danger, (!comment.trim() || busy === it.response_id) && { opacity: 0.5 }]} disabled={!comment.trim() || busy === it.response_id} onPress={() => act(it, 'return')} testID={`route-return-send-${it.response_id}`}>
                  <Text style={st.primaryTxt}>Return to employee</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <View style={st.btnRow}>
              <TouchableOpacity style={st.ghost} onPress={() => setReturning(it.response_id)} testID={`route-return-${it.response_id}`}>
                <Ionicons name="arrow-undo-outline" size={16} color="#B91C1C" /><Text style={[st.ghostTxt, { color: '#B91C1C' }]}>Return</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[st.primary, { flex: 1 }, busy === it.response_id && { opacity: 0.6 }]} disabled={busy === it.response_id} onPress={() => act(it, 'approve')} testID={`route-approve-${it.response_id}`}>
                <Ionicons name="checkmark" size={16} color="#fff" /><Text style={st.primaryTxt}>{busy === it.response_id ? 'Working…' : 'Approve & forward'}</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      ))}
    </View>
  );
};

const st = StyleSheet.create({
  h: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginHorizontal: 16, marginTop: 12, marginBottom: 6 },
  card: { backgroundColor: Colors.cardBackground, marginHorizontal: 16, marginBottom: 10, borderRadius: 12, padding: 14, borderWidth: 1, borderColor: Colors.border },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  avatar: { width: 36, height: 36, borderRadius: 18, backgroundColor: Colors.primary + '20', alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primary, fontWeight: '800' },
  name: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  muted: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  pill: { backgroundColor: '#FEF3C7', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  pillFinal: { backgroundColor: '#D1FAE5' },
  pillTxt: { fontSize: 10, fontWeight: '800', color: '#92400E' },
  form: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginTop: 10 },
  comment: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 6 },
  behalf: { flexDirection: 'row', alignItems: 'center', gap: 4, alignSelf: 'flex-start', backgroundColor: '#CCFBF1', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 3, marginTop: 6 },
  behalfTxt: { fontSize: 11, color: '#0F766E', fontWeight: '600' },
  btnRow: { flexDirection: 'row', gap: 8, marginTop: 12 },
  primary: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, paddingVertical: 10, paddingHorizontal: 14, borderRadius: 10, marginTop: 12 },
  primaryTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  danger: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: '#B91C1C', paddingVertical: 10, borderRadius: 10 },
  ghost: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, borderWidth: 1, borderColor: Colors.border, paddingVertical: 10, paddingHorizontal: 14, borderRadius: 10, marginTop: 12 },
  ghostTxt: { color: Colors.textSecondary, fontWeight: '700', fontSize: 13 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, marginTop: 10, minHeight: 60, fontSize: 13, color: Colors.textPrimary, textAlignVertical: 'top' },
});
