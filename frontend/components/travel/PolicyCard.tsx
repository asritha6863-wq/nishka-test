/** pt.355 — travel policy check results on a request (flags · needs Ops Head) shown to approvers, the desk and the requester */
import React from 'react';
import { View, Text } from 'react-native';
import Colors from '../../constants/Colors';
import { st, Pill, CurText } from './shared';

const TONE: Record<string, string> = { flag: '#D97706', ops: '#B45309', block: '#DC2626' };
const LABEL: Record<string, string> = { flag: 'flag', ops: 'needs Ops Head', block: 'blocked' };

export function PolicyCard({ d }: { d: any }) {
  const results: any[] = [...(d.policy?.results || []), ...((d.selection?.policy_flags || []).map((m: string) => ({ key: `sel-${m}`, label: 'Selection', action: 'flag', message: m })))];
  if (!results.length) return null;
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: results.some((r) => r.action === 'ops') ? '#B45309' : '#D97706' }]} testID="policy-card">
      <Text style={st.section}>Travel policy check · {results.length}</Text>
      {results.map((r, i) => (
        <View key={r.key || i} style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }} testID={`policy-${r.key}`}>
          <Pill text={LABEL[r.action] || r.action} color={TONE[r.action] || '#6B7280'} />
          <View style={{ flex: 1 }}><Text style={{ fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary }}>{r.label}</Text><CurText text={r.message} style={{ fontSize: 12.5, color: Colors.textSecondary }} /></View>
        </View>
      ))}
      <Text style={st.hint}>Rules are set by admins in Travel settings → Policy rules.</Text>
    </View>
  );
}
