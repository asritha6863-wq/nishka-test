/** pt.611 — the sender's automatic nudge for an @all / Important message: off, or after 1 / 2 / 4 / 8 hours — once, or up to 3 times an hour apart.
 *  Only the people who still have not seen the message are rung. */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';

export interface Nudge { hours: number; times: number }
export const NO_NUDGE: Nudge = { hours: 0, times: 1 };
const HOURS = [0, 1, 2, 4, 8];

function Chip({ on, label, onPress, id }: { on: boolean; label: string; onPress: () => void; id: string }) {
  return (
    <TouchableOpacity style={[s.chip, on && s.chipOn]} onPress={onPress} testID={`chat-nudge-${id}`}>
      <Text style={[s.chipTxt, on && { color: '#fff' }]}>{label}</Text>
    </TouchableOpacity>
  );
}

export function NudgePicker({ value, onChange }: { value: Nudge; onChange: (n: Nudge) => void }) {
  return (
    <View style={s.box} testID="chat-nudge-picker">
      <Text style={s.label}>Automatic nudge for those who have not seen it</Text>
      <View style={s.row}>
        {HOURS.map((h) => <Chip key={h} on={value.hours === h} label={h ? `After ${h} h` : 'Off'} onPress={() => onChange({ hours: h, times: h ? value.times : 1 })} id={`hours-${h}`} />)}
      </View>
      {value.hours > 0 && (
        <View style={s.row}>
          <Chip on={value.times === 1} label="Once" onPress={() => onChange({ ...value, times: 1 })} id="once" />
          <Chip on={value.times > 1} label="Up to 3 times, every hour" onPress={() => onChange({ ...value, times: 3 })} id="thrice" />
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: 6 },
  label: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: '#FDF2F5' },
  chipOn: { backgroundColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.primaryDark },
});
