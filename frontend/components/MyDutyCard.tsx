/** pt.448 — Home card for EVERY employee: today's and tomorrow's duty from the published (store-head approved) roster.
 *  Hidden until a roster that includes this person is published. Tap → the full week (My Duty). */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';

type Day = { date: string; dow: string; is_today: boolean; code: string | null; label?: string | null; shift_name?: string | null; slots?: { start: string; end: string }[] | null; branch?: string | null; change_pending?: boolean };

const line = (d?: Day) => {
  if (!d || !d.code) return 'not planned';
  if (d.code === 'OFF') return 'Weekly off';
  if (d.code === 'LEAVE') return 'Leave';
  const t = (d.slots || []).map((s) => `${s.start}–${s.end}`).join(' & ');
  return `${d.shift_name || d.label || d.code}${t ? ` · ${t}` : ''}`;
};

export const MyDutyCard = () => {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [data, setData] = useState<{ has_roster: boolean; days: Day[]; branch?: string } | null>(null);
  useEffect(() => {
    if (!user?.employee_id) return;
    const today = new Date(); const iso = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    api.get('/duty-roster/my-duty', { params: { employee_id: user.employee_id, date_from: iso, days: 7 } }).then((r) => setData(r.data)).catch(() => {});
  }, [user?.employee_id]);
  if (!data?.has_roster) return null;
  const today = data.days[0], tomorrow = data.days[1];
  const planned = data.days.filter((d) => d.code && d.code !== 'OFF' && d.code !== 'LEAVE').length;
  const offs = data.days.filter((d) => d.code === 'OFF').length;
  const accent = today?.code === 'OFF' ? '#0F766E' : today?.code ? '#4338CA' : '#64748B';
  return (
    <TouchableOpacity onPress={() => router.push('/attendance/my-roster' as any)} activeOpacity={0.85} testID="home-duty-card"
      style={{ marginHorizontal: 20, marginTop: 10, backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: `${accent}18`, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name="calendar-outline" size={22} color={accent} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={{ fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary }} testID="home-duty-today">Today: {line(today)}{today?.change_pending ? ' · change pending' : ''}</Text>
        <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 2 }} numberOfLines={2} testID="home-duty-sub">
          Tomorrow: {line(tomorrow)} · next 7 days: {planned} on duty{offs ? `, ${offs} off` : ''}{today?.branch ? ` · ${today.branch}` : ''}
        </Text>
      </View>
      <View style={{ alignItems: 'center' }}>
        <Text style={{ fontSize: 11, fontWeight: '800', color: Colors.primary }}>My Duty</Text>
        <Ionicons name="chevron-forward" size={16} color={Colors.primary} />
      </View>
    </TouchableOpacity>
  );
};
