/** pt.610 — channel notices written now and sent at a chosen time (UAE time). Only the person who wrote a notice sees it while it waits. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, TouchableOpacity, Pressable, Modal, ScrollView, KeyboardAvoidingView, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DateInput } from '../DateInput';
import { fmtDateTime } from '../../utils/dateFormat';
import { confirmDialog } from '../../utils/dialog';
import { NudgePicker, Nudge, NO_NUDGE } from './NudgePicker';

export interface Notice { schedule_id: string; text: string; send_at: string; important: boolean; mention_all: boolean; repeat?: string | null; auto_remind_hours?: number | null; auto_remind_times?: number | null }
export interface Draft { schedule_id?: string; text: string; important: boolean; send_at?: string; repeat?: string | null; nudge?: Nudge }
const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
/** pt.611 — a notice can repeat every day, or every week on the weekday of its first date (same UAE clock time). */
const repeatLabel = (repeat: string | null | undefined, isoDate: string) => {
  const day = DAYS[new Date(`${isoDate.slice(0, 10)}T12:00:00Z`).getUTCDay()];
  return repeat === 'daily' ? 'Every day' : repeat === 'weekly' ? (day ? `Every ${day}` : 'Every week') : 'Does not repeat';
};

const pad = (n: number) => String(n).padStart(2, '0');
/** The UAE wall clock (UTC+4, no summer time) for a moment. */
const uae = (ms: number) => {
  const d = new Date(ms + 4 * 3600000);
  return { date: `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`, time: `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}` };
};
const QUICK: [string, string, () => { date: string; time: string }][] = [
  ['hour', 'In 1 hour', () => uae(Date.now() + 3600000)],
  ['today', 'Today 18:00', () => ({ date: uae(Date.now()).date, time: '18:00' })],
  ['tomorrow', 'Tomorrow 09:00', () => ({ date: uae(Date.now() + 86400000).date, time: '09:00' })],
];

export function ScheduleSheet({ visible, roomId, draft, canAll, onClose, onSaved }: { visible: boolean; roomId: string; draft: Draft; canAll: boolean; onClose: () => void; onSaved: () => void }) {
  const [text, setText] = useState('');
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [important, setImportant] = useState(false);
  const [repeat, setRepeat] = useState('');
  const [nudge, setNudge] = useState<Nudge>(NO_NUDGE);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!visible) return;
    const at = uae(draft.send_at ? new Date(draft.send_at).getTime() : Date.now() + 3600000);
    setText(draft.text); setImportant(draft.important); setDate(at.date); setTime(at.time); setErr(''); setRepeat(draft.repeat || ''); setNudge(draft.nudge || NO_NUDGE);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible]);   // filled once when the sheet opens — typing must not be reset by the chat refreshing behind it

  const typeTime = (raw: string) => { const d = raw.replace(/\D/g, '').slice(0, 4); setTime(d.length > 2 ? `${d.slice(0, 2)}:${d.slice(2)}` : d); };
  const all = canAll && /(^|\s)@all\b/i.test(text);
  const save = async () => {
    const at = new Date(`${date}T${time}:00+04:00`).getTime();
    if (!text.trim()) return setErr('Write the notice');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(time) || Number.isNaN(at)) return setErr('Enter the date as DD/MM/YYYY and the time as HH:MM (24-hour)');
    if (at <= Date.now() + 60000) return setErr('Choose a time that is still to come');
    setBusy(true); setErr('');
    try {
      const body = { text: text.trim(), send_at: `${date}T${time}:00+04:00`, important, mention_all: all, repeat,
        auto_remind_hours: important || all ? nudge.hours : 0, auto_remind_times: nudge.times };
      await api.post(draft.schedule_id ? `/chat/scheduled/${draft.schedule_id}` : `/chat/rooms/${roomId}/scheduled`, body);
      onSaved();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the notice'); } finally { setBusy(false); }
  };
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <Pressable style={s.overlay} onPress={onClose}>
          <Pressable style={s.sheet} onPress={() => {}} testID="chat-schedule-sheet">
            <Text style={s.title}>{draft.schedule_id ? 'Change the waiting notice' : 'Send this notice later'}</Text>
            <ScrollView style={{ flexGrow: 0, flexShrink: 1 }} contentContainerStyle={{ gap: 8 }} keyboardShouldPersistTaps="handled">
            <TextInput style={s.text} value={text} onChangeText={setText} multiline maxLength={4000} placeholder="Write the notice" placeholderTextColor={Colors.textSecondary} testID="chat-schedule-text" />
            <View style={s.when}>
              <View style={{ flex: 1.3 }}><Text style={s.label}>Date</Text><DateInput value={date} onChangeISO={setDate} style={s.input} placeholderTextColor={Colors.textSecondary} testID="chat-schedule-date" /></View>
              <View style={{ flex: 1 }}><Text style={s.label}>Time (24-hour)</Text>
                <TextInput style={s.input} value={time} onChangeText={typeTime} placeholder="HH:MM" placeholderTextColor={Colors.textSecondary} keyboardType="numeric" maxLength={5} testID="chat-schedule-time" /></View>
            </View>
            <Text style={s.zone}>UAE time</Text>
            <View style={s.chips}>
              {QUICK.map(([k, label, at]) => (
                <TouchableOpacity key={k} style={s.chip} onPress={() => { const v = at(); setDate(v.date); setTime(v.time); }} testID={`chat-schedule-chip-${k}`}><Text style={s.chipTxt}>{label}</Text></TouchableOpacity>
              ))}
            </View>
            <Text style={s.label}>Repeat</Text>
            <View style={s.chips}>
              {['', 'daily', 'weekly'].map((k) => (
                <TouchableOpacity key={k || 'once'} style={[s.chip, repeat === k && s.chipOn]} onPress={() => setRepeat(k)} testID={`chat-schedule-repeat-${k || 'once'}`}>
                  <Text style={[s.chipTxt, repeat === k && { color: '#fff' }]}>{repeatLabel(k, date)}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <TouchableOpacity style={s.toggle} onPress={() => setImportant((v) => !v)} testID="chat-schedule-important">
              <Ionicons name={important ? 'checkbox' : 'square-outline'} size={20} color={important ? '#F59E0B' : Colors.textSecondary} /><Text style={s.toggleTxt}>Mark as Important</Text>
            </TouchableOpacity>
            {(important || all) && <NudgePicker value={nudge} onChange={setNudge} />}
            {canAll && <Text style={s.hint}>Write @all in the notice to alert everyone, even those who muted the channel.</Text>}
            </ScrollView>
            {!!err && <Text style={s.err} testID="chat-schedule-error">{err}</Text>}
            <View style={s.btns}>
              <TouchableOpacity style={[s.btn, s.ghost]} onPress={onClose} testID="chat-schedule-close"><Text style={[s.btnTxt, { color: Colors.textPrimary }]}>Close</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="chat-schedule-save">
                <Ionicons name="time-outline" size={17} color="#fff" /><Text style={s.btnTxt}>{draft.schedule_id ? 'Save changes' : 'Schedule'}</Text>
              </TouchableOpacity>
            </View>
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export function ScheduledBar({ roomId, canAll, refresh, onError }: { roomId: string; canAll: boolean; refresh: number; onError: (e: string) => void }) {
  const [list, setList] = useState<Notice[]>([]);
  const [open, setOpen] = useState(false);
  const [edit, setEdit] = useState<Notice | null>(null);
  const load = useCallback(() => api.get(`/chat/rooms/${roomId}/scheduled`).then((r) => setList(r.data.scheduled || [])).catch(() => {}), [roomId]);
  useEffect(() => { load(); const t = setInterval(load, 20000); return () => clearInterval(t); }, [load, refresh]);

  const cancel = async (n: Notice) => {
    if (!(await confirmDialog(n.repeat ? 'Stop this repeating notice?' : 'Cancel this notice?', n.repeat ? 'It will not be sent again.' : 'It will not be sent.', n.repeat ? 'Stop notice' : 'Cancel notice'))) return;
    try { await api.post(`/chat/scheduled/${n.schedule_id}/cancel`); } catch (e: any) { onError(e?.response?.data?.detail || 'Could not cancel the notice'); }
    load();
  };
  if (!list.length) return null;
  return (
    <>
      {open && (
        <View style={s.panel} testID="chat-scheduled-list">
          <Text style={s.hint}>Only you can see these until they are sent.</Text>
          <ScrollView style={{ maxHeight: 260 }}>
            {list.map((n) => (
              <View key={n.schedule_id} style={s.item} testID={`chat-scheduled-item-${n.schedule_id}`}>
                <Text style={s.itemTxt} numberOfLines={3}>{n.text}</Text>
                <Text style={s.itemWhen}>{n.repeat ? 'Next' : 'Sends'} {fmtDateTime(n.send_at)} · UAE time{n.important ? ' · Important' : ''}{n.mention_all ? ' · @all' : ''}</Text>
                {!!n.repeat && <Text style={s.itemRepeat} testID={`chat-scheduled-repeat-${n.schedule_id}`}><Ionicons name="repeat" size={12} /> {repeatLabel(n.repeat, uae(new Date(n.send_at).getTime()).date)}</Text>}
                {!!n.auto_remind_hours && <Text style={s.itemRepeat}>Automatic nudge after {n.auto_remind_hours} h{(n.auto_remind_times || 1) > 1 ? ', up to 3 times' : ''}</Text>}
                <View style={s.btns}>
                  <TouchableOpacity style={[s.btn, s.ghost, s.small]} onPress={() => setEdit(n)} testID={`chat-scheduled-edit-${n.schedule_id}`}><Text style={[s.btnTxt, { color: Colors.textPrimary }]}>Edit / reschedule</Text></TouchableOpacity>
                  <TouchableOpacity style={[s.btn, s.ghost, s.small]} onPress={() => cancel(n)} testID={`chat-scheduled-cancel-${n.schedule_id}`}><Text style={[s.btnTxt, { color: '#B91C1C' }]}>{n.repeat ? 'Stop notice' : 'Cancel notice'}</Text></TouchableOpacity>
                </View>
              </View>
            ))}
          </ScrollView>
        </View>
      )}
      <TouchableOpacity style={s.bar} onPress={() => setOpen((v) => !v)} testID="chat-scheduled-bar">
        <Ionicons name="time-outline" size={16} color={Colors.primaryDark} />
        <Text style={s.barTxt} numberOfLines={1}>{list.length} notice{list.length > 1 ? 's' : ''} waiting · next {fmtDateTime(list[0].send_at)}</Text>
        <Ionicons name={open ? 'chevron-down' : 'chevron-up'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      <ScheduleSheet visible={!!edit} roomId={roomId} canAll={canAll} draft={edit ? { ...edit, nudge: { hours: edit.auto_remind_hours || 0, times: edit.auto_remind_times || 1 } } : { text: '', important: false }} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} />
    </>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.3)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, gap: 8, maxHeight: '85%' },
  title: { fontSize: 15.5, fontWeight: '800', color: Colors.textPrimary },
  text: { minHeight: 70, maxHeight: 150, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, fontSize: 14.5, color: Colors.textPrimary, textAlignVertical: 'top' },
  when: { flexDirection: 'row', gap: 10 },
  label: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, color: Colors.textPrimary },
  zone: { fontSize: 11.5, color: Colors.textSecondary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, backgroundColor: '#FDF2F5' },
  chipOn: { backgroundColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primaryDark },
  itemRepeat: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  toggle: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  toggleTxt: { fontSize: 13.5, fontWeight: '600', color: Colors.textPrimary },
  hint: { fontSize: 12, color: Colors.textSecondary },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C' },
  btns: { flexDirection: 'row', gap: 10, marginTop: 6 },
  btn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, backgroundColor: Colors.primary, borderRadius: 999, paddingVertical: 12 },
  ghost: { backgroundColor: '#F3F4F6' },
  small: { paddingVertical: 9 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13.5 },
  panel: { backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border, paddingHorizontal: 12, paddingTop: 10, paddingBottom: 6 },
  bar: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 8, backgroundColor: '#FDF2F5', borderTopWidth: 1, borderTopColor: Colors.border },
  barTxt: { flex: 1, fontSize: 12.5, fontWeight: '700', color: Colors.primaryDark },
  item: { borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, marginTop: 8, gap: 4 },
  itemTxt: { fontSize: 14, color: Colors.textPrimary },
  itemWhen: { fontSize: 12, fontWeight: '700', color: Colors.primaryDark },
});
