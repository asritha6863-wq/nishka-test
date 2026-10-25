import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ActivityIndicator, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, router } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

/** pt.422 — landing page of the "Give X the off →" link in the monthly weekly-off digest:
 *  finds (or creates from the last published pattern) the store's next draft, places the replacement OFF and opens the planner. */
export default function OwedOffLanding() {
  const { staff, branch } = useLocalSearchParams<{ staff?: string; branch?: string }>();
  const { user, isLoading } = useAuthStore();
  const [err, setErr] = useState('');
  const ran = useRef(false);

  useEffect(() => {
    if (isLoading) return;
    if (!user?.employee_id) { AsyncStorage.setItem('post_login_route', `/duty-roster/owed?staff=${staff || ''}&branch=${encodeURIComponent(branch || '')}`).finally(() => router.replace('/login')); return; }
    if (ran.current) return; ran.current = true;
    if (!staff) { setErr('This link is incomplete — open Duty Roster → Weekly offs → Report instead.'); return; }
    api.post('/duty-roster/owed/open', { employee_id: user.employee_id, staff_id: staff, branch: branch || undefined })
      .then((r) => { const d = r.data; router.replace(`/duty-roster/${d.roster_id}?focus=${staff}&date=${d.date || ''}&created=${d.created ? 1 : 0}&already=${d.already ? 1 : 0}&owed=${d.owed_open}&none=${d.nothing_owed ? 1 : 0}` as any); })
      .catch((e) => { const d = e?.response?.data?.detail; setErr(typeof d === 'string' ? d : (d?.detail || 'Could not open the roster')); });
  }, [isLoading, user?.employee_id, staff, branch]);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.center} testID="dr-owed-landing">
        {!err ? <><ActivityIndicator size="large" color={Colors.primary} /><Text style={styles.msg}>Opening the next draft with the replacement off in place…</Text></> : (
          <><Ionicons name="alert-circle-outline" size={44} color="#CBD5E1" /><Text style={styles.msg} testID="dr-owed-error">{err}</Text>
            <TouchableOpacity onPress={() => router.replace('/duty-roster' as any)} style={styles.btn} testID="dr-owed-back"><Text style={styles.btnText}>Open Duty Roster</Text></TouchableOpacity></>
        )}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30, gap: 14 },
  msg: { fontSize: 14, color: '#475569', textAlign: 'center', lineHeight: 20 },
  btn: { backgroundColor: Colors.primary, borderRadius: 999, paddingHorizontal: 18, paddingVertical: 10 },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
