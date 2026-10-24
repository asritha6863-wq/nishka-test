import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { showAlert } from '../../utils/dialog';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

// pt.416 — propose a shift swap: my day ↔ a colleague's day (same day or any other published day)
type Duty = { code: string; short: string; slots: { start: string; end: string }[] | null };
type Colleague = { employee_id: string; name: string; designation?: string; duties: Record<string, Duty> };

const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); };
const dutyText = (d?: Duty) => !d ? 'no duty' : d.slots ? `${d.short} ${d.slots.map((s) => `${s.start}–${s.end}`).join(' & ')}` : d.short;

export function SwapModal({ visible, onClose, employeeId, myDate, myDuty, myCodes, rangeFrom, onDone }: { visible: boolean; onClose: () => void; employeeId: string; myDate: string; myDuty: string; myCodes: Record<string, string>; rangeFrom: string; onDone: () => void }) {
  const [loading, setLoading] = useState(true);
  const [cols, setCols] = useState<Colleague[]>([]);
  const [days, setDays] = useState<string[]>([]);
  const [who, setWho] = useState<Colleague | null>(null);
  const [theirDate, setTheirDate] = useState(myDate);
  const [reason, setReason] = useState('');
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (!visible) return;
    setWho(null); setTheirDate(myDate); setReason(''); setErr(''); setLoading(true);
    api.get('/duty-roster/colleagues', { params: { employee_id: employeeId, date_from: rangeFrom, days: 14 } })
      .then((r) => { setCols(r.data.colleagues || []); setDays(r.data.days || []); })
      .catch(() => setCols([]))
      .finally(() => setLoading(false));
  }, [visible, employeeId, myDate, rangeFrom]);

  const myCode = myCodes[myDate] || '';
  const noop = !!who && (who.duties[myDate]?.code || '') === myCode && (theirDate === myDate || (who.duties[theirDate]?.code || '') === (myCodes[theirDate] || ''));

  const send = async () => {
    if (!who || noop) return;
    setSending(true); setErr('');
    try {
      await api.post('/duty-roster/swaps', { employee_id: employeeId, my_date: myDate, colleague_id: who.employee_id, their_date: theirDate, reason });
      showAlert('Swap requested', `${who.name} has been asked to accept. Your store manager approves after that.`);
      onDone(); onClose();
    } catch (e: any) {
      const d = e?.response?.data?.detail; const msg = typeof d === 'string' ? d : (d?.detail || 'Please try again');
      setErr(msg); showAlert('Cannot swap', msg);
    } finally { setSending(false); }
  };

  const today = new Date().toISOString().slice(0, 10);
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet} testID="swap-sheet">
          <View style={styles.head}>
            <Text style={styles.title}>Swap {dd(myDate)} · {myDuty}</Text>
            <TouchableOpacity onPress={onClose} testID="swap-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
          </View>
          {loading ? <ActivityIndicator color={Colors.primary} style={{ margin: 30 }} /> : (
            <ScrollView style={{ maxHeight: 520 }}>
              <Text style={styles.label}>1 · Who do you want to swap with?</Text>
              {cols.length === 0 && <Text style={styles.muted}>No colleagues on the published roster.</Text>}
              {cols.map((c) => (
                <TouchableOpacity key={c.employee_id} onPress={() => { setWho(c); setTheirDate(c.duties[myDate] ? myDate : (Object.keys(c.duties).filter((d) => d >= today)[0] || myDate)); }} style={[styles.row, who?.employee_id === c.employee_id && styles.rowOn]} testID={`swap-colleague-${c.employee_id}`}>
                  <View style={{ flex: 1 }}><Text style={styles.name}>{c.name}</Text><Text style={styles.sub}>{dd(myDate)}: {dutyText(c.duties[myDate])}</Text></View>
                  {who?.employee_id === c.employee_id && <Ionicons name="checkmark-circle" size={20} color={Colors.primary} />}
                </TouchableOpacity>
              ))}
              {who && (
                <>
                  <Text style={styles.label}>2 · Which of {who.name.split(' ')[0]}'s days do you take?</Text>
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 6 }}>
                    {days.filter((d) => d >= today && who.duties[d]).map((d) => (
                      <TouchableOpacity key={d} onPress={() => setTheirDate(d)} style={[styles.chip, theirDate === d && styles.chipOn]} testID={`swap-their-${d}`}>
                        <Text style={[styles.chipDay, theirDate === d && { color: '#fff' }]}>{dd(d)}{d === myDate ? ' (same day)' : ''}</Text>
                        <Text style={[styles.chipDuty, theirDate === d && { color: '#EDE9FE' }]}>{dutyText(who.duties[d])}</Text>
                      </TouchableOpacity>
                    ))}
                  </ScrollView>
                  <View style={[styles.preview, noop && { backgroundColor: '#FEF2F2' }]} testID="swap-preview">
                    {noop ? <Text style={[styles.previewText, { color: '#B91C1C' }]} testID="swap-noop">You both already have the same duty on {theirDate === myDate ? 'that day' : 'those days'} — pick another colleague or day.</Text> : (
                      <>
                        <Text style={styles.previewText}>You take <Text style={{ fontWeight: '800' }}>{dutyText(who.duties[theirDate])}</Text> on {dd(theirDate)}.</Text>
                        <Text style={styles.previewText}>{who.name.split(' ')[0]} takes <Text style={{ fontWeight: '800' }}>{myDuty}</Text> on {dd(myDate)}.</Text>
                      </>
                    )}
                  </View>
                  <Text style={styles.label}>3 · Reason (optional)</Text>
                  <TextInput value={reason} onChangeText={setReason} placeholder="e.g. family function, doctor's appointment" style={styles.input} testID="swap-reason" />
                  {!!err && <Text style={styles.err} testID="swap-error">{err}</Text>}
                  <TouchableOpacity onPress={send} disabled={sending || noop} style={[styles.btn, (sending || noop) && { opacity: 0.5 }]} testID="swap-send">
                    <Text style={styles.btnText}>{sending ? 'Sending…' : `Ask ${who.name.split(' ')[0]} to swap`}</Text>
                  </TouchableOpacity>
                  <Text style={styles.muted}>They accept in their app, then your store manager approves. Both of you get the new duty on WhatsApp.</Text>
                </>
              )}
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 18, paddingBottom: 30 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  title: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  label: { fontSize: 12, fontWeight: '800', color: '#475569', marginTop: 12, marginBottom: 6, letterSpacing: 0.3 },
  muted: { fontSize: 12, color: '#94A3B8', marginTop: 8, lineHeight: 17 },
  row: { flexDirection: 'row', alignItems: 'center', padding: 10, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, marginBottom: 6 },
  rowOn: { borderColor: Colors.primary, backgroundColor: '#F5F3FF' },
  name: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 12, color: '#64748B', marginTop: 1 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 8, marginRight: 8, minWidth: 120 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipDay: { fontSize: 12, fontWeight: '800', color: '#334155' },
  chipDuty: { fontSize: 11, color: '#64748B', marginTop: 2 },
  preview: { backgroundColor: '#ECFDF5', borderRadius: 10, padding: 10, marginTop: 4 },
  previewText: { fontSize: 13, color: '#065F46', lineHeight: 19 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B' },
  err: { color: '#B91C1C', fontSize: 12.5, fontWeight: '700', marginTop: 8 },
  btn: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 12 },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 15 },
});
