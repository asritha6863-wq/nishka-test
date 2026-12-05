/** pt.614 — the planner rebooks the staff who missed a training with one tap: onto one of his trainings still to come, or into a new
 *  follow-up training that is opened for them. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { showAlert as notify } from '../../utils/dialog';
import Colors from '../../constants/Colors';
import { Staff } from './StaffPicker';

type Session = { ticket_id: string; title?: string; day: string; time?: string; place?: string; staff: number };
interface Props { ticketId: string; count: number; onDone: () => void }

export function TrainingRebook({ ticketId, count, onDone }: Props) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<{ missed: Staff[]; sessions: Session[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const show = async () => {
    setOpen(true); setData(null);
    try { setData((await api.get(`/tickets/${ticketId}/training/rebook`)).data); }
    catch (e: any) { setOpen(false); notify('Not possible', e?.response?.data?.detail || 'Please try again'); }
  };
  const go = async (target: string) => {
    setBusy(true);
    try {
      const r = (await api.post(`/tickets/${ticketId}/training/rebook`, { target })).data;
      setOpen(false);
      notify('Rebooked', target === 'new' ? `Follow-up training ${r.to} is open for them — add its date and plan.` : `They are on the list of ${r.to} and were told the day, time and place.`);
      onDone();
    } catch (e: any) { notify('Not done', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };

  return (
    <>
      <TouchableOpacity style={s.open} onPress={show} testID="training-rebook-open">
        <Ionicons name="repeat" size={16} color="#fff" /><Text style={s.openTxt}>Rebook the {count} who missed</Text>
      </TouchableOpacity>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <View style={s.backdrop}><View style={s.sheet} testID="training-rebook-modal">
          <View style={s.head}>
            <Text style={s.title}>Rebook the staff who missed</Text>
            <TouchableOpacity onPress={() => setOpen(false)} testID="training-rebook-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
          </View>
          {!data ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 30 }} /> : (
            <ScrollView contentContainerStyle={{ paddingBottom: 10 }}>
              <Text style={s.who} testID="training-rebook-who">{data.missed.map((p) => `${p.name} #${p.employee_id}`).join(' · ')}</Text>
              <Text style={s.label}>Tap where they go</Text>
              {data.sessions.map((x) => (
                <TouchableOpacity key={x.ticket_id} disabled={busy} style={[s.row, busy && { opacity: 0.5 }]} onPress={() => go(x.ticket_id)} testID={`training-rebook-to-${x.ticket_id}`}>
                  <Ionicons name="calendar-outline" size={20} color="#B45309" />
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{[x.day, x.time, x.place].filter(Boolean).join(' · ')}</Text>
                    <Text style={s.sub} numberOfLines={2}>{x.title} · {x.ticket_id} · {x.staff} staff so far</Text>
                  </View>
                </TouchableOpacity>
              ))}
              {!data.sessions.length && <Text style={s.sub} testID="training-rebook-none">You have no other training planned for the days to come.</Text>}
              <TouchableOpacity disabled={busy} style={[s.row, s.fresh, busy && { opacity: 0.5 }]} onPress={() => go('new')} testID="training-rebook-new">
                <Ionicons name="add-circle-outline" size={20} color={Colors.primary} />
                <View style={{ flex: 1 }}>
                  <Text style={s.rowTitle}>New follow-up training</Text>
                  <Text style={s.sub}>A new training ticket is opened for them — you add the date and plan there.</Text>
                </View>
              </TouchableOpacity>
            </ScrollView>
          )}
        </View></View>
      </Modal>
    </>
  );
}

const s = StyleSheet.create({
  open: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 14, marginTop: 8 },
  openTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, maxHeight: '85%' },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 8 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: '#1E293B' },
  who: { fontSize: 13, fontWeight: '600', color: '#334155', lineHeight: 19 },
  label: { fontSize: 11, fontWeight: '800', color: '#78350F', letterSpacing: 0.4, textTransform: 'uppercase', marginTop: 12, marginBottom: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 12, marginBottom: 6 },
  fresh: { borderColor: '#DDD6FE', backgroundColor: '#F5F3FF', marginTop: 6 },
  rowTitle: { fontSize: 14, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 12, color: '#64748B', marginTop: 2, lineHeight: 17 },
});
