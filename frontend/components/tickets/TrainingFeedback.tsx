/** pt.614 — training feedback. Someone who attended gives 1–5 stars and a comment (and can change it); the planner, HR and admins see
 *  every answer with the name, the average and who has not answered yet. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { Staff } from './StaffPicker';

type Row = { employee_id: string; name: string; stars: number; comment?: string };
export type Feedback = { can_give: boolean; mine?: Row | null; rows?: Row[]; answered?: number; asked?: number; average?: number | null; waiting?: Staff[] };
interface Props { ticketId: string; feedback: Feedback; onSaved: () => void }

const FIVE = [1, 2, 3, 4, 5];
const Stars = ({ n }: { n: number }) => (
  <View style={{ flexDirection: 'row' }}>{FIVE.map((i) => <Ionicons key={i} name={i <= n ? 'star' : 'star-outline'} size={14} color="#F59E0B" />)}</View>
);

export function TrainingFeedback({ ticketId, feedback: fb, onSaved }: Props) {
  const [edit, setEdit] = useState(false);
  const [stars, setStars] = useState(fb.mine?.stars || 0);
  const [comment, setComment] = useState(fb.mine?.comment || '');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async () => {
    if (!stars) return setErr('Tap a star first');
    setBusy(true); setErr('');
    try { await api.post(`/tickets/${ticketId}/training/feedback`, { stars, comment: comment.trim() }); setEdit(false); onSaved(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not send your feedback'); } finally { setBusy(false); }
  };

  return (
    <View style={s.box} testID="training-feedback">
      {fb.can_give && (fb.mine && !edit ? (
        <View testID="training-feedback-mine">
          <View style={s.head}>
            <Text style={[s.title, { flex: 1 }]}>Your feedback</Text><Stars n={fb.mine.stars} />
            <TouchableOpacity onPress={() => setEdit(true)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="training-feedback-edit"><Text style={s.link}>Change</Text></TouchableOpacity>
          </View>
          {!!fb.mine.comment && <Text style={s.txt}>{fb.mine.comment}</Text>}
        </View>
      ) : (
        <View testID="training-feedback-form">
          <Text style={s.title}>How was the training?</Text>
          <View style={s.stars}>
            {FIVE.map((i) => (
              <TouchableOpacity key={i} onPress={() => setStars(i)} hitSlop={{ top: 6, bottom: 6, left: 4, right: 4 }} testID={`training-feedback-star-${i}`}>
                <Ionicons name={i <= stars ? 'star' : 'star-outline'} size={32} color="#F59E0B" />
              </TouchableOpacity>
            ))}
          </View>
          <TextInput value={comment} onChangeText={setComment} maxLength={500} multiline style={s.input} placeholder="What worked, what should be better? (optional)" placeholderTextColor="#94A3B8" testID="training-feedback-comment" />
          {!!err && <Text style={s.err} testID="training-feedback-error">{err}</Text>}
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID="training-feedback-send"><Text style={s.btnTxt}>{busy ? 'Sending…' : 'Send feedback'}</Text></TouchableOpacity>
        </View>
      ))}
      {fb.rows !== undefined && (
        <View style={fb.can_give ? s.gap : undefined} testID="training-feedback-list">
          <Text style={s.title} testID="training-feedback-summary">Feedback{fb.average != null ? ` · ${fb.average} of 5` : ''} · {fb.answered} of {fb.asked} answered</Text>
          {fb.rows.map((r) => (
            <View key={r.employee_id} style={s.row} testID={`training-feedback-row-${r.employee_id}`}>
              <View style={s.head}><Text style={s.name} numberOfLines={1}>{r.name} <Text style={s.id}>#{r.employee_id}</Text></Text><Stars n={r.stars} /></View>
              {!!r.comment && <Text style={s.txt}>{r.comment}</Text>}
            </View>
          ))}
          {!!fb.waiting?.length && <Text style={s.sub} testID="training-feedback-waiting">Not answered yet: {fb.waiting.map((p) => p.name).join(' · ')}</Text>}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  box: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 10, padding: 10, marginTop: 8 },
  gap: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 12, fontWeight: '800', color: '#92400E', textTransform: 'uppercase', letterSpacing: 0.4 },
  link: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  stars: { flexDirection: 'row', gap: 6, marginVertical: 8 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', minHeight: 60, textAlignVertical: 'top' },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
  btn: { alignItems: 'center', backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, marginTop: 8 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  row: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 6, marginTop: 6 },
  name: { flex: 1, fontSize: 13, fontWeight: '700', color: '#1E293B' },
  id: { fontWeight: '500', color: '#64748B' },
  txt: { fontSize: 13, color: '#334155', lineHeight: 18, marginTop: 3 },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 8, lineHeight: 16 },
});
