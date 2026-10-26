/** pt.432 — Home card: today's punch status + one tap to the Attendance screen (GPS/selfie flow lives there).
 *  Hidden for people who may not punch from the phone (BioTime machine users) and while on approved leave. */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { attendanceAPI } from '../services/api';
import { useAuthStore } from '../store/authStore';

const fmt = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
};

export const PunchCard = () => {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [today, setToday] = useState<any>(null);
  const [rules, setRules] = useState<any>(null);
  useEffect(() => {
    if (!user?.employee_id) return;
    let alive = true;
    Promise.all([attendanceAPI.getTodayStatus(user.employee_id), attendanceAPI.getMobileRules(user.employee_id)])
      .then(([t, r]) => { if (alive) { setToday(t.data); setRules(r.data); } })
      .catch(() => {});
    return () => { alive = false; };
  }, [user?.employee_id]);
  if (!rules?.enabled || !today || today.status === 'on_leave') return null;
  const inAt = today.check_in_time, outAt = today.check_out_time;
  const done = !!inAt && !!outAt;
  const title = !inAt ? 'Not punched in yet' : !outAt ? `Punched in ${fmt(inAt)}` : `Punched in ${fmt(inAt)} · out ${fmt(outAt)}`;
  const sub = !inAt ? rules.hint : !outAt ? (today.geo_status && today.geo_status !== 'within_range' ? `${today.geo_branch} · flagged: ${String(today.geo_status).replace(/_/g, ' ')}` : `at ${today.geo_branch || today.location || 'the store'} · remember to punch out when you leave`) : `${today.working_hours ? `${today.working_hours} h today` : 'Done for today'}`;
  const accent = !inAt ? '#DC2626' : !outAt ? '#059669' : '#64748B';
  return (
    <TouchableOpacity onPress={() => router.push('/attendance' as any)} activeOpacity={0.85} testID="home-punch-card"
      style={{ marginHorizontal: 20, marginTop: 12, backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: `${accent}18`, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name={!inAt ? 'finger-print-outline' : !outAt ? 'time-outline' : 'checkmark-done-outline'} size={22} color={accent} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={{ fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary }} testID="home-punch-title">{title}</Text>
        <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 2 }} numberOfLines={2}>{sub}</Text>
      </View>
      {!done && (
        <View style={{ backgroundColor: accent, paddingHorizontal: 14, paddingVertical: 9, borderRadius: 999 }} testID="home-punch-btn">
          <Text style={{ color: '#fff', fontWeight: '800', fontSize: 13 }}>{!inAt ? 'Punch in' : 'Punch out'}</Text>
        </View>
      )}
    </TouchableOpacity>
  );
};
