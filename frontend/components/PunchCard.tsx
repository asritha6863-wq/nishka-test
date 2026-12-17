/** pt.432 — Home card: today's punch status. pt.448 — the button punches right here (GPS + selfie / face match when required);
 *  tapping the rest of the card still opens the Attendance screen. Hidden for machine-only users and while on approved leave. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { attendanceAPI } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { usePunch } from './attendance/usePunch';
import { SelfieModal } from './attendance/SelfieModal';

const fmt = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
};

/** strip — the tile Home look: full width, quiet border, plum text, one line under the title, no round icon. */
export const PunchCard = ({ strip, mini }: { strip?: boolean; mini?: boolean } = {}) => {   // mini — the narrow right-hand column: title + button only (errors still show)
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [today, setToday] = useState<any>(null);
  const [rules, setRules] = useState<any>(null);
  const [face, setFace] = useState<any>(null);
  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    const [t, r, f] = await Promise.all([attendanceAPI.getTodayStatus(user.employee_id), attendanceAPI.getMobileRules(user.employee_id), attendanceAPI.getFaceStatus(user.employee_id).catch(() => ({ data: null }))]);
    setToday(t.data); setRules(r.data); setFace(f.data);
  }, [user?.employee_id]);
  useEffect(() => { load().catch(() => {}); }, [load]);
  const punch = usePunch({ employeeId: user?.employee_id, enabled: rules?.enabled !== false, disabledReason: rules?.reason, needSelfie: face?.status === 'approved' || !!rules?.selfie_required, onDone: load });
  if (!rules?.enabled || !today || today.status === 'on_leave') return null;
  const inAt = today.check_in_time, outAt = today.check_out_time;
  const done = !!inAt && !!outAt;
  const busy = punch.checkingIn || punch.checkingOut;
  const title = !inAt ? 'Not punched in yet' : !outAt ? `Punched in ${fmt(inAt)}` : `Punched in ${fmt(inAt)} · out ${fmt(outAt)}`;
  const sub = punch.actionError || (!inAt ? rules.hint : !outAt ? (today.geo_status && today.geo_status !== 'within_range' ? `${today.geo_branch} · flagged: ${String(today.geo_status).replace(/_/g, ' ')}` : `at ${today.geo_branch || 'your store'} · tap Punch out when you leave`) : 'Done for today');
  const accent = !inAt ? '#DC2626' : !outAt ? '#059669' : '#64748B';
  return (
    <>
      <TouchableOpacity onPress={() => router.push('/attendance' as any)} activeOpacity={0.85} testID="home-punch-card"
        style={{ marginHorizontal: strip ? 0 : 20, marginTop: strip ? 0 : 12, backgroundColor: '#fff', borderRadius: strip ? 14 : 16, borderWidth: 1, borderColor: punch.actionError ? '#FCA5A5' : strip ? '#EADCDC' : Colors.border, paddingVertical: strip ? 12 : 14, paddingHorizontal: strip ? 16 : 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        {!strip && (
          <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: `${accent}18`, alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name={!inAt ? 'finger-print-outline' : !outAt ? 'time-outline' : 'checkmark-done-outline'} size={22} color={accent} />
          </View>
        )}
        <View style={{ flex: 1 }}>
          <Text style={{ fontSize: strip ? 15 : 14.5, fontWeight: strip ? '600' : '800', color: strip ? '#3A0F1C' : Colors.textPrimary }} testID="home-punch-title">{title}</Text>
          {(!mini || !!punch.actionError) && <Text style={{ fontSize: 12, color: punch.actionError ? '#B91C1C' : Colors.textSecondary, marginTop: 2 }} numberOfLines={strip ? 1 : 2} testID="home-punch-sub">{sub}</Text>}
        </View>
        {!done && (
          <TouchableOpacity disabled={busy} onPress={!inAt ? punch.handleCheckIn : punch.handleCheckOut} style={{ backgroundColor: strip && !inAt ? '#B83A5E' : accent, paddingHorizontal: 16, paddingVertical: 9, minHeight: 42, justifyContent: 'center', borderRadius: 999, opacity: busy ? 0.6 : 1, flexDirection: 'row', alignItems: 'center', gap: 6 }} testID="home-punch-btn">
            {busy && <ActivityIndicator size="small" color="#fff" />}
            <Text style={{ color: '#fff', fontWeight: '800', fontSize: 13 }}>{busy ? (!inAt ? 'Punching in…' : 'Punching out…') : !inAt ? 'Punch in' : 'Punch out'}</Text>
          </TouchableOpacity>
        )}
      </TouchableOpacity>
      <SelfieModal visible={punch.showSelfieModal} step={punch.selfieStep} videoRef={punch.selfieVideoRef} onClose={punch.closeSelfie} onVerify={punch.doCheckInWithFace} />
    </>
  );
};
