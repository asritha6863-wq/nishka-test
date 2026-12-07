// pt.617 — View As Staff: Super Admin and 007 pick any member of staff and see the app exactly as that person sees it — view only,
// no password needed. Nothing is saved or sent while viewing, the person is not told, and every view is kept in the Security Log.
// pt.619 — a view needs a reason (a ready one or your own words). The admin portal's one-click link (/view-as?code=…) opens the
// app as the person straight away, with no sign-in here: the code works once, for 60 seconds.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { BackButton } from '../components/BackButton';
import { leaveViewAs } from '../components/ViewAsBanner';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';

type Person = { employee_id: string; name: string; role?: string; designation?: string; branch_id?: string };

export default function ViewAsScreen() {
  const router = useRouter();
  const { eid, code } = useLocalSearchParams<{ eid?: string; code?: string }>();
  const viewAs = useAuthStore((s) => s.viewAs);
  const user = useAuthStore((s) => s.user);
  const startViewAs = useAuthStore((s) => s.startViewAs);
  const redeemViewAs = useAuthStore((s) => s.redeemViewAs);
  const isLoading = useAuthStore((s) => s.isLoading);
  const logout = useAuthStore((s) => s.logout);
  const self = viewAs ? viewAs.self : user;   // the person signed in on this device
  const link = typeof code === 'string' ? code : '';
  const [linkState, setLinkState] = useState<'' | 'opening' | 'dead'>(link ? 'opening' : '');
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [minutes, setMinutes] = useState(60);
  const [reasons, setReasons] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const [own, setOwn] = useState('');
  const [q, setQ] = useState(typeof eid === 'string' ? eid : '');
  const [people, setPeople] = useState<Person[] | null>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const timer = useRef<any>(null);
  const redeemed = useRef(false);
  const why = own.trim() || reason;

  // the portal's one-click link
  useEffect(() => {
    if (isLoading || !link || redeemed.current) return;
    redeemed.current = true;
    redeemViewAs(link).then(() => router.replace('/(tabs)' as any))
      .catch((e: any) => { setLinkState('dead'); setError(e?.response?.data?.detail || 'This link could not be opened. Press “See the staff app as this person” in the admin portal again.'); });
  }, [isLoading, link]);

  // opened by hand where nobody is signed in: sign in first, then come back here
  useEffect(() => {
    if (isLoading || linkState || viewAs) return;
    if (!self?.employee_id) {
      AsyncStorage.setItem('post_login_route', `/view-as${typeof eid === 'string' && eid ? `?eid=${encodeURIComponent(eid)}` : ''}`).finally(() => router.replace('/login' as any));
      return;
    }
    api.get('/view-as/access').then((r) => { setAllowed(!!r.data?.allowed); setMinutes(r.data?.minutes || 60); setReasons(r.data?.reasons || []); })
      .catch((e) => { if (e?.response?.status !== 401) { setAllowed(false); setError('Could not reach the server. Go back and open it again.'); } });
  }, [isLoading, linkState, !!viewAs, self?.employee_id]);

  const search = useCallback((text: string) => {
    clearTimeout(timer.current);
    if (text.trim().length < 2) { setPeople(null); return; }
    timer.current = setTimeout(async () => {
      try { setPeople((await api.get('/view-as/people', { params: { q: text.trim() } })).data.people || []); setError(''); }
      catch (e: any) { setError(e?.response?.data?.detail || 'Could not search'); }
    }, 250);
  }, []);
  useEffect(() => { if (allowed && q) search(q); }, [allowed]);

  const start = async (p: Person) => {
    if (why.length < 3) { setError('Say why you are viewing first — pick a reason or type your own.'); return; }
    setBusy(p.employee_id); setError('');
    try { await startViewAs(p.employee_id, why); router.replace('/(tabs)' as any); }
    catch (e: any) { setError(e?.response?.data?.detail || e?.message || 'Could not open the view'); }
    finally { setBusy(''); }
  };

  return (
    <SafeAreaView style={s.safe} edges={['top']}>
      <View style={s.header}>
        <BackButton />
        <Text style={s.title}>View As Staff</Text>
      </View>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" testID="view-as-screen">
        {linkState === 'opening' && !viewAs && (
          <View style={{ alignItems: 'center', marginTop: 40, gap: 12 }} testID="view-as-opening">
            <ActivityIndicator color={Colors.primary} />
            <Text style={s.meta}>Opening the app as this person…</Text>
          </View>
        )}
        {linkState === 'dead' && !viewAs && (
          <View style={s.note} testID="view-as-link-dead">
            <Text style={s.noteTxt}>{error}</Text>
          </View>
        )}
        {!linkState && allowed === null && !viewAs && <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />}
        {viewAs && (
          <View style={s.note} testID="view-as-active">
            <Text style={s.noteTxt}>You are viewing the app as {user?.name} (#{user?.employee_id}).</Text>
            <TouchableOpacity style={s.primary} onPress={leaveViewAs} testID="view-as-screen-exit">
              <Text style={s.primaryTxt}>Exit view</Text>
            </TouchableOpacity>
          </View>
        )}
        {!linkState && !viewAs && allowed === false && !!error && <Text style={s.error} testID="view-as-load-error">{error}</Text>}
        {!linkState && !viewAs && allowed === false && !error && (
          <View style={s.note} testID="view-as-denied">
            <Text style={s.noteTxt}>You are signed in to the staff app here as {self?.name} (#{self?.employee_id}). View As Staff is only for Super Admin and 007.</Text>
            <TouchableOpacity style={s.primary} onPress={() => logout()} testID="view-as-switch-account" activeOpacity={0.85}>
              <Text style={s.primaryTxt}>Sign in as yourself</Text>
            </TouchableOpacity>
          </View>
        )}
        {!linkState && !viewAs && allowed && (
          <>
            <Text style={s.lead}>See the app exactly as another person sees it — no password needed.</Text>
            <View style={s.note}>
              <Text style={s.noteTxt} testID="view-as-rule">You only look: nothing can be saved, approved or sent while you view. The person is not told. Every view is kept in the Security Log and ends by itself after {minutes} minutes.</Text>
            </View>
            <Text style={s.step}>1. Why are you viewing?</Text>
            <View style={s.chips} testID="view-as-reasons">
              {reasons.map((r, i) => {
                const on = !own.trim() && reason === r;
                return (
                  <TouchableOpacity key={r} style={[s.chip, on && s.chipOn]} onPress={() => { setReason(r); setOwn(''); setError(''); }} testID={`view-as-reason-${i}`} activeOpacity={0.85}>
                    <Text style={[s.chipTxt, on && s.chipTxtOn]}>{r}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <TextInput style={s.own} value={own} onChangeText={setOwn} maxLength={200} placeholder="Or type your own reason" placeholderTextColor="#94A3B8" testID="view-as-reason-own" />
            <Text style={s.step}>2. Who?</Text>
            <View style={s.searchBox}>
              <Ionicons name="search" size={17} color={Colors.textSecondary} />
              <TextInput style={s.input} value={q} onChangeText={(t) => { setQ(t); search(t); }} placeholder="Name or employee ID" placeholderTextColor="#94A3B8" autoCapitalize="none" autoCorrect={false} testID="view-as-search" />
            </View>
            {!!error && <Text style={s.error} testID="view-as-error">{error}</Text>}
            {people && !people.length && <Text style={s.empty} testID="view-as-no-results">Nobody matches “{q}”.</Text>}
            {(people || []).map((p) => (
              <View key={p.employee_id} style={s.row} testID={`view-as-person-${p.employee_id}`}>
                <View style={{ flex: 1 }}>
                  <Text style={s.name} numberOfLines={1}>{p.name} <Text style={s.id}>#{p.employee_id}</Text></Text>
                  <Text style={s.meta} numberOfLines={1}>{[p.designation, (p.role || '').toUpperCase(), p.branch_id].filter(Boolean).join(' · ')}</Text>
                </View>
                <TouchableOpacity style={[s.primary, !!busy && { opacity: 0.6 }]} disabled={!!busy} onPress={() => start(p)} testID={`view-as-start-${p.employee_id}`} activeOpacity={0.85}>
                  {busy === p.employee_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.primaryTxt}>View as</Text>}
                </TouchableOpacity>
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  body: { padding: 16, paddingBottom: 40 },
  lead: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },
  note: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginBottom: 14, gap: 10 },
  noteTxt: { fontSize: 13, color: '#78350F', lineHeight: 19 },
  step: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary, marginBottom: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  chip: { borderWidth: 1.5, borderColor: Colors.border, backgroundColor: '#fff', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 13 },
  chipOn: { backgroundColor: '#1E1B2E', borderColor: '#1E1B2E' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  chipTxtOn: { color: '#fff' },
  own: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, marginBottom: 16 },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingHorizontal: 12, marginBottom: 12 },
  input: { flex: 1, paddingVertical: 11, fontSize: 15, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, marginBottom: 8 },
  name: { fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary },
  id: { fontWeight: '600', color: Colors.textSecondary },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  primary: { backgroundColor: Colors.primary, borderRadius: 999, paddingVertical: 8, paddingHorizontal: 16, alignItems: 'center', justifyContent: 'center', minWidth: 84, alignSelf: 'flex-start' },
  primaryTxt: { color: '#fff', fontSize: 13, fontWeight: '800' },
  error: { fontSize: 13.5, fontWeight: '700', color: '#B91C1C', marginVertical: 10 },
  empty: { fontSize: 13.5, color: Colors.textSecondary, marginTop: 8 },
});
