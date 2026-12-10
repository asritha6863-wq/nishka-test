import React from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

// pt.418 — bottom sheet to pick a duty code for one staff member on one day
export type Shift = { shift_id: string; name: string; slots: { start: string; end: string }[] };
export const SHIFT_COLORS = ['#DBEAFE', '#DCFCE7', '#EDE9FE', '#FCE7F3', '#E0F2FE', '#FEF9C3'];
export const shortName = (s: Shift) => s.name.replace(' SHIFT', '').replace(/\w\S*/g, (w) => w[0] + w.slice(1).toLowerCase());
export const slotText = (s: Shift) => s.slots.map((x) => `${x.start}–${x.end}`).join(' & ');
export const codeStyle = (code: string | undefined, shifts: Shift[]) => {
  if (!code) return { bg: '#F1F5F9', fg: '#64748B', label: '—' };
  if (code === 'OFF') return { bg: '#FEE2E2', fg: '#B91C1C', label: 'OFF' };
  if (code === 'LEAVE') return { bg: '#FEF3C7', fg: '#92400E', label: 'LEAVE' };
  const i = shifts.findIndex((s) => s.shift_id === code);
  return { bg: SHIFT_COLORS[(i < 0 ? 0 : i) % SHIFT_COLORS.length], fg: '#1E293B', label: i < 0 ? code : shortName(shifts[i]) };
};

export function CodePicker({ visible, title, subtitle, current, shifts, blockedOff, onPick, onClose }: { visible: boolean; title: string; subtitle?: string; current?: string; shifts: Shift[]; blockedOff?: boolean; onPick: (code: string) => void; onClose: () => void }) {
  const Row = ({ code, label, sub, bg, fg, disabled }: { code: string; label: string; sub?: string; bg: string; fg: string; disabled?: boolean }) => (
    <TouchableOpacity disabled={disabled} onPress={() => onPick(code)} style={[styles.row, { backgroundColor: bg }, current === code && styles.rowOn, disabled && { opacity: 0.4 }]} testID={`code-pick-${code || 'clear'}`}>
      <View style={{ flex: 1 }}><Text style={[styles.rowLabel, { color: fg }]}>{label}</Text>{!!sub && <Text style={styles.rowSub}>{sub}</Text>}</View>
      {current === code && <Ionicons name="checkmark-circle" size={20} color={Colors.primary} />}
    </TouchableOpacity>
  );
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet} testID="code-picker">
          <View style={styles.head}><View style={{ flex: 1 }}><Text style={styles.title}>{title}</Text>{!!subtitle && <Text style={styles.sub}>{subtitle}</Text>}</View><TouchableOpacity onPress={onClose} testID="code-picker-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity></View>
          <ScrollView style={{ maxHeight: 420 }}>
            {shifts.map((s, i) => (s as any).legacy && current !== s.shift_id ? null : <Row key={s.shift_id} code={s.shift_id} label={shortName(s)} sub={slotText(s)} bg={SHIFT_COLORS[i % SHIFT_COLORS.length]} fg="#1E293B" />)}
            <Row code="OFF" label="Weekly off" sub={blockedOff ? 'Not allowed on this day (weekly-off lock)' : undefined} bg="#FEE2E2" fg="#B91C1C" disabled={blockedOff} />
            <Row code="LEAVE" label="Leave" sub="Approved leave shows here automatically" bg="#FEF3C7" fg="#92400E" />
            <Row code="" label="Clear" sub="No duty planned" bg="#F8FAFC" fg="#64748B" />
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 18, paddingBottom: 30 },
  head: { flexDirection: 'row', alignItems: 'center', marginBottom: 10 },
  title: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 12, color: '#64748B', marginTop: 2 },
  row: { flexDirection: 'row', alignItems: 'center', padding: 12, borderRadius: 12, marginBottom: 8, borderWidth: 1.5, borderColor: 'transparent' },
  rowOn: { borderColor: Colors.primary },
  rowLabel: { fontSize: 14.5, fontWeight: '800' },
  rowSub: { fontSize: 12, color: '#475569', marginTop: 2 },
});
