import React from 'react';
import { View, Text, StyleSheet, ViewStyle } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import { tr } from '../../i18n';

export const INK = '#2A0E15';
export const ROSE = '#C04365';
export const MUTED = '#8c7a80';

/** White rounded card with a soft shadow: the building block of the dashboard. */
export function Card({ children, style }: { children: React.ReactNode; style?: ViewStyle }) {
  return <View style={[s.card, style]}>{children}</View>;
}

/** A ring with the percentage in the middle (like "Gross profit margin"). `value` null shows a dash. */
export function Ring({ value, size = 120, stroke = 12, color = ROSE, track = '#EFE4E7' }: { value: number | null; size?: number; stroke?: number; color?: string; track?: string }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, value ?? 0));
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} style={{ position: 'absolute', transform: [{ rotate: '-90deg' }] }}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={track} strokeWidth={stroke} fill="none" />
        {value != null && <Circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none" strokeLinecap="round" strokeDasharray={`${(pct / 100) * c} ${c}`} />}
      </Svg>
      <Text style={{ fontSize: size / 4.2, fontWeight: '800', color: INK }}>{value == null ? '—' : `${pct}%`}</Text>
    </View>
  );
}

/** Small column chart. */
export function MiniBars({ data, color = ROSE, height = 34, width, gap = 3 }: { data: number[]; color?: string; height?: number; width?: number; gap?: number }) {
  const max = Math.max(1, ...data);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-end', height, gap, width }}>
      {data.map((v, i) => (
        <View key={i} style={{ flex: 1, minWidth: 3, height: Math.max(3, (v / max) * height), backgroundColor: v ? color : '#EFE4E7', borderRadius: 2, opacity: 0.55 + 0.45 * (i / Math.max(1, data.length - 1)) }} />
      ))}
    </View>
  );
}

/** A KPI card: label, big number, a note and a small chart. */
export function Stat({ label, value, note, bars, color = ROSE, testID, onPress: _ }: { label: string; value: string | number; note?: string; bars?: number[]; color?: string; testID?: string; onPress?: () => void }) {
  return (
    <Card style={s.stat}>
      <Text style={s.statLabel}>{tr(label)}</Text>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 8, marginTop: 6 }}>
        <Text style={s.statVal} testID={testID}>{value}</Text>
        {bars && <View style={{ width: 70 }}><MiniBars data={bars} color={color} /></View>}
      </View>
      {!!note && <Text style={s.statNote}>{note}</Text>}
    </Card>
  );
}

/** A labelled horizontal bar (pipeline stages). */
export function HBar({ label, value, max, color = ROSE }: { label: string; value: number; max: number; color?: string }) {
  return (
    <View style={{ marginVertical: 5 }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={s.hbLabel}>{tr(label)}</Text><Text style={s.hbVal}>{value}</Text></View>
      <View style={s.hbTrack}><View style={[s.hbFill, { width: `${Math.max(value ? 4 : 0, Math.min(100, (value / Math.max(1, max)) * 100))}%`, backgroundColor: color }]} /></View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 16, borderWidth: 1, borderColor: '#efe6e9', shadowColor: '#2A0E15', shadowOpacity: 0.05, shadowRadius: 10, shadowOffset: { width: 0, height: 3 } },
  stat: { flexGrow: 1, flexBasis: '45%', minWidth: 140 },
  statLabel: { fontSize: 11.5, fontWeight: '700', color: MUTED, letterSpacing: 0.7, textTransform: 'uppercase' },
  statVal: { fontSize: 28, fontWeight: '800', color: INK }, statNote: { fontSize: 11.5, color: MUTED, marginTop: 6 },
  hbLabel: { fontSize: 13, color: INK }, hbVal: { fontSize: 13, fontWeight: '700', color: INK }, hbTrack: { height: 7, borderRadius: 4, backgroundColor: '#EFE4E7', marginTop: 4 }, hbFill: { height: 7, borderRadius: 4 },
});
