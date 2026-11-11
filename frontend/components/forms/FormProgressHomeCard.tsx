import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';

interface Row { form_id: string; title: string; total: number; filled: number; pct: number; end_date?: string | null; overdue: boolean; scope?: 'all' | 'mine' }

const dmy = (s?: string | null) => { if (!s) return ''; const d = new Date(s); return isNaN(d.getTime()) ? '' : `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };

/** pt.479 — home-screen card "Form X: 12/83 filled". pt.509 — HR / owner see all; others only forms routed through them (their staff's count). */
export const FormProgressHomeCard: React.FC = () => {
  const router = useRouter();
  const [rows, setRows] = useState<Row[]>([]);
  useEffect(() => {
    api.get('/forms/active-progress').then((r) => setRows(r.data || [])).catch(() => setRows([]));
  }, []);
  if (!rows.length) return null;
  return (
    <View style={st.wrap} testID="form-progress-home-card">
      {rows.slice(0, 3).map((r) => (
        <TouchableOpacity key={r.form_id} style={st.card} onPress={() => router.push(r.scope === 'mine' ? '/hr/route-approvals' : '/modules/hr-hub?tab=forms')} testID={`form-progress-home-${r.form_id}`}>
          <View style={st.icon}><Ionicons name="clipboard-outline" size={18} color={Colors.primary} /></View>
          <View style={{ flex: 1 }}>
            <Text style={st.title} numberOfLines={1}>{r.title}</Text>
            <View style={st.bar}><View style={[st.fill, { width: `${r.pct}%` as any, backgroundColor: r.pct >= 100 ? '#10B981' : r.overdue ? '#DC2626' : Colors.primary }]} /></View>
            <Text style={st.sub}>{r.filled}/{r.total} {r.scope === 'mine' ? 'of your staff ' : ''}filled · {r.pct}%{r.end_date ? ` · ${r.overdue ? 'was due' : 'due'} ${dmy(r.end_date)}` : ''}</Text>
          </View>
          <Text style={st.big}>{r.filled}<Text style={st.of}>/{r.total}</Text></Text>
        </TouchableOpacity>
      ))}
    </View>
  );
};

const st = StyleSheet.create({
  wrap: { paddingHorizontal: 20, marginTop: 12, gap: 8 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border },
  icon: { width: 36, height: 36, borderRadius: 10, backgroundColor: Colors.primary + '15', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  bar: { height: 5, backgroundColor: '#F1F5F9', borderRadius: 999, marginTop: 6, overflow: 'hidden' },
  fill: { height: 5, borderRadius: 999 },
  sub: { fontSize: 11, color: Colors.textSecondary, marginTop: 4 },
  big: { fontSize: 20, fontWeight: '800', color: Colors.textPrimary },
  of: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
});
