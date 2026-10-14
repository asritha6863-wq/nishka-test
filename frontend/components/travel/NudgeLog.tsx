/** pt.364 — "Nudges sent" panel (travel desk / Ops Head / Accounts): reminders, morning digests, escalations and HR chain-fix asks behind one trip, with WhatsApp ticks */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, Pill, dateTime, TRAVEL_BLUE } from './shared';

const TICK: Record<string, [string, string]> = { read: ['✓✓ read', '#0EA5E9'], delivered: ['✓✓ delivered', '#16A34A'], sent: ['✓ sent', '#6B7280'], awaiting: ['… awaiting receipt', '#D97706'], failed: ['✗ failed', '#DC2626'], undelivered: ['✗ undelivered', '#DC2626'], rejected: ['✗ rejected', '#DC2626'], suppressed: ['suppressed (safety mode)', '#9CA3AF'] };
const TONE: Record<string, string> = { escalation: '#B91C1C', chain_fix: '#7C3AED', approver_digest: '#B45309', approver_digest_requester: '#B45309', approver_reminder: '#B45309', desk_reminder: '#B45309' };

export function NudgeLog({ d }: { d: any }) {
  const [data, setData] = useState<any>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => {
    if (!d?.can?.nudge_log) return;
    api.get(`/travel/requests/${d.trip_id}/nudges`).then((r) => setData(r.data)).catch((e) => setErr(e?.response?.data?.detail || 'Could not load the nudge log'));
  }, [d?.trip_id, d?.history?.length]);
  if (!d?.can?.nudge_log) return null;
  const rows = data?.rows || [];
  const shown = open ? rows : rows.slice(0, 4);
  return (
    <View style={st.card} testID="nudge-log">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="notifications-outline" size={16} color={TRAVEL_BLUE} />
        <Text style={[st.section, { flex: 1, marginBottom: 0 }]}>Nudges sent · {rows.length}</Text>
      </View>
      {!!err && <Text style={st.warnTxt}>{err}</Text>}
      {data && rows.length === 0 && <Text style={st.hint} testID="nudge-log-empty">No reminders, digests or escalations yet for this trip.</Text>}
      {shown.map((r: any) => (
        <View key={r.log_id} style={{ paddingVertical: 6, gap: 3, borderBottomWidth: 0.5, borderBottomColor: Colors.border }} testID={`nudge-${r.log_id}`}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            <Pill text={data.kinds?.[r.kind] || r.kind} color={TONE[r.kind] || '#6B7280'} />
            <Text style={st.hint}>{dateTime(r.at)}</Text>
          </View>
          {(r.recipients || []).map((p: any) => {
            const [tl, tc] = TICK[p.tick] || (p.whatsapp === 'sent' ? TICK.sent : p.whatsapp === 'no mobile' ? ['no mobile', '#9CA3AF'] : p.whatsapp?.startsWith('failed') ? TICK.failed : p.whatsapp === 'suppressed' ? TICK.suppressed : ['in-app only', '#9CA3AF']);
            return (
              <View key={p.employee_id} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} testID={`nudge-${r.log_id}-${p.employee_id}`}>
                <Text style={{ fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, flex: 1 }}>{p.name || p.employee_id}</Text>
                <Text style={{ fontSize: 11.5, fontWeight: '700', color: tc }}>WhatsApp {tl}</Text>
                {p.email && <Text style={{ fontSize: 11.5, color: p.email === 'sent' ? '#16A34A' : '#9CA3AF' }}>· e-mail {p.email}</Text>}
              </View>
            );
          })}
          <Text style={{ fontSize: 11.5, color: Colors.textSecondary }} numberOfLines={open ? undefined : 2}>{r.message}</Text>
        </View>
      ))}
      {rows.length > 4 && <TouchableOpacity onPress={() => setOpen((s) => !s)} testID="nudge-log-toggle"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 12.5 }}>{open ? 'Show less' : `Show all ${rows.length}`}</Text></TouchableOpacity>}
    </View>
  );
}
