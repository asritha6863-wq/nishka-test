import React, { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

// pt.481 — audit trail of one routed response: submitted → approved / returned → scored (+ reminders, stand-ins)
const EVENT: Record<string, { icon: any; color: string; label: string }> = {
  submitted: { icon: 'paper-plane-outline', color: '#2563EB', label: 'Submitted' },
  resubmitted: { icon: 'refresh-outline', color: '#2563EB', label: 'Re-submitted' },
  approved: { icon: 'checkmark-circle', color: '#15803D', label: 'Approved & forwarded' },
  returned: { icon: 'arrow-undo-circle', color: '#B45309', label: 'Returned' },
  scored: { icon: 'star', color: '#7C3AED', label: 'Reviewed & scored' },
  auto_approved: { icon: 'flash-outline', color: '#15803D', label: 'Straight to HR' },
  reminded: { icon: 'alarm-outline', color: '#64748B', label: 'Reminder sent' },
  rerouted: { icon: 'git-branch-outline', color: '#0F766E', label: 'Route changed by HR' },
};

const when = (iso?: string) => {
  if (!iso) return '';
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z');
  if (isNaN(d.getTime())) return iso;
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

export const RouteHistory: React.FC<{ responseId: string; collapsible?: boolean }> = ({ responseId, collapsible }) => {
  const [data, setData] = useState<any>(null);
  const [open, setOpen] = useState(!collapsible);
  useEffect(() => { if (open && !data) api.get(`/responses/${responseId}/route-history`).then((r) => setData(r.data)).catch(() => setData({ history: [] })); }, [open, responseId, data]);
  return (
    <View style={st.wrap} testID={`route-history-${responseId}`}>
      <TouchableOpacity style={st.head} onPress={() => collapsible && setOpen((o) => !o)} disabled={!collapsible} testID={`route-history-toggle-${responseId}`}>
        <Ionicons name="git-commit-outline" size={16} color={Colors.primary} />
        <Text style={st.h}>Approval trail</Text>
        {collapsible && <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />}
      </TouchableOpacity>
      {open && !data && <ActivityIndicator size="small" color={Colors.primary} style={{ marginVertical: 8 }} />}
      {open && data && (data.history || []).length === 0 && <Text style={st.muted}>No approval steps yet.</Text>}
      {open && data && (data.history || []).map((e: any, i: number) => {
        const m = EVENT[e.event] || { icon: 'ellipse-outline', color: Colors.textSecondary, label: e.event };
        return (
          <View key={i} style={st.row} testID={`route-history-item-${responseId}-${i}`}>
            <View style={[st.dot, { backgroundColor: m.color }]}><Ionicons name={m.icon} size={11} color="#fff" /></View>
            <View style={{ flex: 1 }}>
              <Text style={st.title}>{m.label}{e.step_label ? ` · ${e.step_label}` : ''}</Text>
              <Text style={st.meta}>{e.by_name || e.by || 'System'}{e.on_behalf_of ? ` (for ${e.on_behalf_of})` : ''} · {when(e.at)}</Text>
              {!!e.comment && <Text style={st.comment}>“{e.comment}”</Text>}
            </View>
          </View>
        );
      })}
    </View>
  );
};

const st = StyleSheet.create({
  wrap: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 12, marginTop: 10 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  h: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  muted: { fontSize: 12, color: Colors.textSecondary, marginTop: 8 },
  row: { flexDirection: 'row', gap: 10, marginTop: 10 },
  dot: { width: 20, height: 20, borderRadius: 10, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  title: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  meta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  comment: { fontSize: 12, color: '#92400E', fontStyle: 'italic', marginTop: 3 },
});
