/** pt.588 — Edit a ticket: the raiser changes title / description (until closed) and the type (until approved / picked up — approval
 *  starts again); the approver / IT team change only the type inside the ticket's own department, with a reason the raiser sees. */
import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Modal, TextInput, ScrollView, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { DeviceKindPicker } from './DeviceKindPicker';

type Rights = { text: boolean; type: 'any' | 'same_category' | null };
type T = { ticket_id: string; title: string; description?: string; category: string; type_code: string; device_kinds?: string[]; device_kind?: string };
const OWN_FORM = ['ITH017', 'ITH019'];

export function EditTicket({ ticket, rights, isRaiser, onSaved }: { ticket: T; rights: Rights; isRaiser: boolean; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [cats, setCats] = useState<Record<string, any>>({});
  const [title, setTitle] = useState(ticket.title);
  const [desc, setDesc] = useState(ticket.description || '');
  const [cat, setCat] = useState(ticket.category);
  const [code, setCode] = useState(ticket.type_code);
  const oldKinds = ticket.device_kinds || (ticket.device_kind ? [ticket.device_kind] : []);
  const [kinds, setKinds] = useState<string[]>(oldKinds);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    if (open && rights.type && !Object.keys(cats).length) api.get('/ticket-categories').then((r) => setCats(r.data || {})).catch(() => {});
  }, [open]);
  const reset = () => { setTitle(ticket.title); setDesc(ticket.description || ''); setCat(ticket.category); setCode(ticket.type_code); setKinds(oldKinds); setReason(''); setErr(''); };
  const types = useMemo(() => ((cats[cat]?.types || []) as any[]).filter((t) => t.is_active !== false && !OWN_FORM.includes(t.code)), [cats, cat]);
  const typeChanged = cat !== ticket.category || code !== ticket.type_code || (code === 'ITH018' && kinds.join() !== oldKinds.join());
  const textChanged = title.trim() !== (ticket.title || '').trim() || desc.trim() !== (ticket.description || '').trim();
  const needReason = typeChanged && !isRaiser;
  const ok = (textChanged || typeChanged) && title.trim().length >= 4 && (!needReason || reason.trim().length >= 3) && (code !== 'ITH018' || kinds.length > 0) && !!code;

  const save = async () => {
    setBusy(true); setErr('');
    const body: any = {};
    if (textChanged) { body.title = title.trim(); body.description = desc.trim(); }
    if (typeChanged) { body.category = cat; body.type_code = code; if (code === 'ITH018') body.device_kinds = kinds; body.reason = reason.trim(); }
    try {
      const r = (await api.post(`/tickets/${ticket.ticket_id}/edit`, body)).data;
      setOpen(false);
      if (Platform.OS === 'web') window.alert(r.message); else Alert.alert('Ticket updated', r.message);
      onSaved();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the changes'); } finally { setBusy(false); }
  };

  const label = rights.text ? 'Edit ticket' : 'Change the type';
  return (
    <>
      <TouchableOpacity style={s.open} onPress={() => { reset(); setOpen(true); }} testID="ticket-edit-btn">
        <Ionicons name="create-outline" size={15} color="#1D4ED8" />
        <Text style={s.openTxt}>{label}</Text>
      </TouchableOpacity>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <View style={s.back}>
          <View style={s.box} testID="ticket-edit-modal">
            <ScrollView style={{ maxHeight: 560 }} keyboardShouldPersistTaps="handled">
              <Text style={s.title}>{label} · {ticket.ticket_id}</Text>
              <Text style={s.sub}>
                {rights.type === 'any' ? 'Nobody has approved or picked it up yet — you can change everything. If you change the type, approval starts again on the new route.'
                  : rights.type === 'same_category' ? (isRaiser ? 'It is already approved / picked up — the type can be changed only inside this department.' : 'Only inside this department. The raiser is told what you changed and why.')
                    : 'It is already approved or picked up — title and description can still be corrected. Ask the approver or IT to change the type.'}
              </Text>
              {rights.text && (
                <>
                  <Text style={s.label}>Title</Text>
                  <TextInput value={title} onChangeText={setTitle} style={s.input} testID="ticket-edit-title" />
                  <Text style={s.label}>Description</Text>
                  <TextInput value={desc} onChangeText={setDesc} style={[s.input, { minHeight: 80, textAlignVertical: 'top' }]} multiline testID="ticket-edit-description" />
                </>
              )}
              {!!rights.type && (
                <>
                  {rights.type === 'any' && (
                    <>
                      <Text style={s.label}>Department</Text>
                      <View style={s.chips}>
                        {Object.entries(cats).map(([id, c]: any) => (
                          <TouchableOpacity key={id} style={[s.chip, cat === id && s.chipOn]} onPress={() => { setCat(id); if (id !== cat) setCode(''); }} testID={`ticket-edit-cat-${id.replace(/[^a-z0-9_]/gi, '')}`}>
                            <Text style={[s.chipTxt, cat === id && s.chipTxtOn]}>{c.name || id}</Text>
                          </TouchableOpacity>
                        ))}
                      </View>
                    </>
                  )}
                  <Text style={s.label}>Request type{rights.type === 'same_category' ? ` · ${cats[cat]?.name || ''}` : ''}</Text>
                  {!types.length && <ActivityIndicator size="small" />}
                  {types.map((t) => (
                    <TouchableOpacity key={t.code} style={[s.row1, code === t.code && s.row1On]} onPress={() => setCode(t.code)} testID={`ticket-edit-type-${t.code}`}>
                      <Ionicons name={code === t.code ? 'radio-button-on' : 'radio-button-off'} size={16} color={code === t.code ? '#1D4ED8' : '#9CA3AF'} />
                      <Text style={s.row1Txt}>{t.name}</Text>
                    </TouchableOpacity>
                  ))}
                  {code === 'ITH018' && <View style={{ marginTop: 10 }}><DeviceKindPicker kinds={kinds} onChange={setKinds} split={false} onSplit={() => {}} hide={['software']} /></View>}
                  {needReason && (
                    <>
                      <Text style={s.label}>Why change it? (the raiser sees this)</Text>
                      <TextInput value={reason} onChangeText={setReason} placeholder="e.g. A charger is a device request, not a printing error" style={s.input} testID="ticket-edit-reason" />
                    </>
                  )}
                </>
              )}
              {!!err && <Text style={s.err} testID="ticket-edit-error">{err}</Text>}
            </ScrollView>
            <View style={s.row}>
              <TouchableOpacity style={s.cancel} onPress={() => setOpen(false)} testID="ticket-edit-cancel"><Text style={s.cancelTxt}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity style={[s.save, (!ok || busy) && { opacity: 0.5 }]} disabled={!ok || busy} onPress={save} testID="ticket-edit-save">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={15} color="#fff" />}
                <Text style={s.saveTxt}>Save changes</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </>
  );
}

const s = StyleSheet.create({
  open: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 6, marginTop: 10, paddingVertical: 8, paddingHorizontal: 12, borderRadius: 10, borderWidth: 1, borderColor: '#BFDBFE', backgroundColor: '#EFF6FF' },
  openTxt: { color: '#1D4ED8', fontWeight: '700', fontSize: 13 },
  back: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  box: { width: '100%', maxWidth: 520, backgroundColor: '#fff', borderRadius: 16, padding: 18 },
  title: { fontSize: 17, fontWeight: '800', color: '#111827' },
  sub: { fontSize: 12.5, color: '#4B5563', marginTop: 6, lineHeight: 18 },
  label: { fontSize: 12, fontWeight: '700', color: '#374151', marginTop: 14, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: '#111827' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 16, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#F9FAFB' },
  chipOn: { backgroundColor: '#1D4ED8', borderColor: '#1D4ED8' },
  chipTxt: { fontSize: 12, color: '#374151', fontWeight: '600' },
  chipTxtOn: { color: '#fff' },
  row1: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, paddingHorizontal: 10, borderRadius: 8, marginBottom: 4, borderWidth: 1, borderColor: '#F3F4F6' },
  row1On: { borderColor: '#93C5FD', backgroundColor: '#EFF6FF' },
  row1Txt: { fontSize: 13, color: '#111827', flex: 1 },
  err: { color: '#B91C1C', fontSize: 12.5, marginTop: 10 },
  row: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 14 },
  cancel: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: 10, backgroundColor: '#F3F4F6' },
  cancelTxt: { fontWeight: '700', color: '#374151' },
  save: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 16, paddingVertical: 10, borderRadius: 10, backgroundColor: '#1D4ED8' },
  saveTxt: { fontWeight: '800', color: '#fff' },
});
