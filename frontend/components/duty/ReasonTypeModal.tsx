import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput } from 'react-native';
import Colors from '../../constants/Colors';

// pt.535 — every change to an approved roster carries a reason type (+ an optional note)
export type ReasonType = { type: string; label: string };
export const REASON_COLORS: Record<string, [string, string]> = {
  medical: ['#FEE2E2', '#B91C1C'], family_emergency: ['#FFEDD5', '#9A3412'], approved_leave: ['#FEF3C7', '#92400E'], swap: ['#EDE9FE', '#5B21B6'], store_need: ['#E0F2FE', '#075985'],
};

export function ReasonTypeModal({ visible, types, title, subtitle, sendLabel, busy, onSend, onClose }: { visible: boolean; types: ReasonType[]; title: string; subtitle?: string; sendLabel: string; busy?: boolean; onSend: (type: string, note: string) => void; onClose: () => void }) {
  const [type, setType] = useState('');
  const [note, setNote] = useState('');
  useEffect(() => { if (visible) { setType(''); setNote(''); } }, [visible]);
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.backdrop}><View style={styles.dialog} testID="reason-type-modal">
        <Text style={styles.title}>{title}</Text>
        {!!subtitle && <Text style={styles.sub}>{subtitle}</Text>}
        <Text style={styles.label}>Reason type (required)</Text>
        <View style={styles.chips}>
          {types.map((t) => {
            const on = type === t.type; const c = REASON_COLORS[t.type] || ['#F1F5F9', '#334155'];
            return <TouchableOpacity key={t.type} onPress={() => setType(t.type)} style={[styles.chip, { backgroundColor: on ? c[1] : c[0] }]} testID={`reason-type-${t.type}`}><Text style={[styles.chipText, { color: on ? '#fff' : c[1] }]}>{t.label}</Text></TouchableOpacity>;
          })}
        </View>
        <TextInput value={note} onChangeText={setNote} placeholder="Short note (optional) — e.g. purchase trip, mall event" style={styles.input} multiline testID="reason-type-note" />
        <View style={styles.actions}>
          <TouchableOpacity onPress={onClose} style={[styles.btn, styles.btnOutline]} testID="reason-type-cancel"><Text style={[styles.btnText, { color: '#64748B' }]}>Back</Text></TouchableOpacity>
          <TouchableOpacity disabled={!type || busy} onPress={() => onSend(type, note.trim())} style={[styles.btn, (!type || busy) && { opacity: 0.5 }]} testID="reason-type-send"><Text style={styles.btnText}>{busy ? 'Sending…' : sendLabel}</Text></TouchableOpacity>
        </View>
      </View></View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  dialog: { backgroundColor: '#fff', borderRadius: 16, padding: 18, width: '100%', maxWidth: 440 },
  title: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 12, color: '#64748B', marginTop: 4, lineHeight: 17 },
  label: { fontSize: 11, fontWeight: '800', color: '#64748B', letterSpacing: 0.5, marginTop: 14, textTransform: 'uppercase' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 },
  chip: { borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  chipText: { fontSize: 12.5, fontWeight: '800' },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 12, minHeight: 54 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 14, justifyContent: 'flex-end' },
  btn: { borderRadius: 999, paddingHorizontal: 16, paddingVertical: 9, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
