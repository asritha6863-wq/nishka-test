/** pt.346 — one-tap "Sign now" landing page from a WhatsApp / e-mail reminder: /sign?t=<token>.
 *  The token only tells us WHO signs and WHICH PO; the signer still logs in (the pad opens as soon as they are in). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform, Alert, ScrollView } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import Colors from '../constants/Colors';
import { SignaturePad, Pt } from '../components/SignaturePad';

export const POST_LOGIN_ROUTE_KEY = 'post_login_route';
const notify = (title: string, msg: string) => (Platform.OS === 'web' ? window.alert(`${title}\n\n${msg}`) : Alert.alert(title, msg));
const money = (n?: number | null) => (n == null ? '' : `AED ${Number(n).toLocaleString('en-AE', { maximumFractionDigits: 0 })}`);

type Link = { token: string; employee_id: string; name: string; label: string; expired: boolean; used_at?: string | null; has_signature: boolean; is_me: boolean; can_sign_for: boolean;
  po: { po_id: string; number: string; branch: string; status: string; total: number; supplier: string } | null; signatures: { complete: boolean; signed: number; total: number; missing: { label: string; name: string }[] } | null };

export default function SignFromLink() {
  const router = useRouter();
  const { t } = useLocalSearchParams<{ t?: string }>();
  const { user, isLoading } = useAuthStore();
  const [link, setLink] = useState<Link | null>(null);
  const [err, setErr] = useState('');
  const [pad, setPad] = useState(false);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState<Link['signatures'] | null>(null);

  useEffect(() => {
    if (isLoading) return;
    if (!user?.employee_id) { AsyncStorage.setItem(POST_LOGIN_ROUTE_KEY, `/sign?t=${t || ''}`).finally(() => router.replace('/login')); }
  }, [isLoading, user?.employee_id, t, router]);

  const load = useCallback(async () => {
    if (!t) { setErr('This link is incomplete — open Profile → Signature instead.'); return; }
    try {
      const r = await api.get(`/procurement/signatures/sign-link/${encodeURIComponent(String(t))}`);
      setLink(r.data);
      if ((r.data.is_me || r.data.can_sign_for) && !r.data.expired && !(r.data.signatures?.complete)) setPad(true);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'This sign link is not valid any more.'); }
  }, [t]);
  useEffect(() => { if (user?.employee_id) load(); }, [user?.employee_id, load]);

  const save = async (strokes: Pt[][], width: number, height: number) => {
    if (!link) return;
    setSaving(true);
    try {
      const r = await api.post(`/users/${link.employee_id}/signature/draw`, { strokes, width, height, sign_token: link.token, po_id: link.po?.po_id || undefined });
      setPad(false); setDone(r.data.po_signatures || null);
      setLink({ ...link, has_signature: true });
    } catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again.'); }
    finally { setSaving(false); }
  };

  if (isLoading || !user?.employee_id) return <View style={styles.center}><ActivityIndicator color={Colors.primary} /></View>;
  const onBehalf = link && !link.is_me;
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.wrap}>
        <TouchableOpacity onPress={() => router.replace('/(tabs)')} style={styles.back} testID="sign-link-home"><Ionicons name="arrow-back" size={18} color={Colors.primary} /><Text style={styles.backTxt}>Home</Text></TouchableOpacity>
        <Text style={styles.h1} testID="sign-link-title">Sign purchase order</Text>
        {!!err && <View style={styles.errBox} testID="sign-link-error"><Ionicons name="alert-circle-outline" size={18} color="#B91C1C" /><Text style={styles.errTxt}>{err}</Text><TouchableOpacity onPress={() => router.replace('/profile')} testID="sign-link-go-profile"><Text style={styles.link}>Open Profile → Signature</Text></TouchableOpacity></View>}
        {link && (
          <View style={styles.card} testID="sign-link-card">
            <Text style={styles.po}>{link.po?.number || '—'}</Text>
            <Text style={styles.meta}>{[link.po?.supplier, link.po?.branch, money(link.po?.total)].filter(Boolean).join(' · ')}</Text>
            <View style={styles.boxRow}><Ionicons name="create-outline" size={16} color="#7C3AED" /><Text style={styles.boxTxt}>Box: <Text style={{ fontWeight: '800' }}>{link.label}</Text> · signer <Text style={{ fontWeight: '800' }}>{link.name}</Text> ({link.employee_id})</Text></View>
            {onBehalf && <View style={[styles.note, { backgroundColor: link.can_sign_for ? '#FEF3C7' : '#FEE2E2' }]} testID="sign-link-on-behalf">
              <Text style={{ fontSize: 12.5, color: link.can_sign_for ? '#92400E' : '#991B1B', lineHeight: 18 }}>
                This link was sent to {link.name}. You are signed in as {user.name} ({user.employee_id}).{link.can_sign_for ? ' You may draw the signature on their behalf — it is recorded on the PO as set by you.' : ' Only they (or an admin / the Procurement team) can set it.'}
              </Text></View>}
            {link.expired && <Text style={styles.warn} testID="sign-link-expired">This link has expired — you can still sign from Profile → Signature.</Text>}
            {done ? (
              <View style={styles.doneBox} testID="sign-link-done">
                <Ionicons name="checkmark-circle" size={22} color="#16A34A" />
                <Text style={styles.doneTxt}>Signature saved{onBehalf ? ` for ${link.name}` : ''}. {done.complete ? `All ${done.total} boxes on ${link.po?.number} are signed — it can now be issued to the supplier.` : `${done.signed}/${done.total} boxes signed · still waiting: ${done.missing.map((m) => `${m.label} (${m.name})`).join(', ')}.`}</Text>
              </View>
            ) : link.signatures?.complete ? (
              <Text style={styles.ok} testID="sign-link-complete">All signatures on this PO are already in — nothing to do.</Text>
            ) : link.has_signature && link.is_me ? (
              <Text style={styles.ok} testID="sign-link-already">Your signature is already on file — {link.po?.number} prints it automatically.</Text>
            ) : null}
            <View style={styles.row}>
              {(link.is_me || link.can_sign_for) && !link.expired && !link.signatures?.complete && !done && (
                <TouchableOpacity style={styles.btn} onPress={() => setPad(true)} testID="sign-link-draw"><Ionicons name="create-outline" size={16} color="#fff" /><Text style={styles.btnTxt}>{onBehalf ? `Draw for ${link.name.split(' ')[0]}` : link.has_signature ? 'Draw a new signature' : 'Draw my signature'}</Text></TouchableOpacity>
              )}
              <TouchableOpacity style={styles.ghost} onPress={() => router.replace('/profile')} testID="sign-link-profile"><Text style={styles.ghostTxt}>Profile → Signature</Text></TouchableOpacity>
              <TouchableOpacity style={styles.ghost} onPress={() => router.replace('/(tabs)')} testID="sign-link-done-home"><Text style={styles.ghostTxt}>Done</Text></TouchableOpacity>
            </View>
          </View>
        )}
        {!link && !err && <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />}
      </ScrollView>
      {link && <SignaturePad visible={pad} onCancel={() => setPad(false)} onSave={save} saving={saving} title={onBehalf ? `Signature of ${link.name}` : 'Draw your signature'} subtitle={`${link.po?.number || ''} · ${link.label}. Press harder or slow down for a thicker line.`} />}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#FDF5F7' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: '#FDF5F7' },
  wrap: { padding: 20, maxWidth: 760, width: '100%', alignSelf: 'center' },
  back: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 10 },
  backTxt: { color: Colors.primary, fontWeight: '700' },
  h1: { fontSize: 22, fontWeight: '800', color: '#14142B', marginBottom: 12 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, borderWidth: 1, borderColor: '#EEE' },
  po: { fontSize: 20, fontWeight: '800', color: '#14142B', fontVariant: ['tabular-nums'] },
  meta: { fontSize: 12.5, color: '#6B7280', marginTop: 2 },
  boxRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 12, backgroundColor: '#F5F3FF', borderRadius: 10, padding: 10 },
  boxTxt: { fontSize: 13, color: '#4C1D95', flex: 1 },
  note: { borderRadius: 10, padding: 10, marginTop: 10 },
  warn: { marginTop: 10, color: '#B45309', fontSize: 12.5, fontWeight: '600' },
  ok: { marginTop: 10, color: '#166534', fontSize: 13, fontWeight: '600' },
  doneBox: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', backgroundColor: '#DCFCE7', borderRadius: 12, padding: 12, marginTop: 12 },
  doneTxt: { flex: 1, color: '#14532D', fontSize: 13, lineHeight: 19 },
  row: { flexDirection: 'row', gap: 8, marginTop: 14, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { paddingHorizontal: 12, paddingVertical: 10, borderRadius: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  ghostTxt: { color: '#374151', fontWeight: '700', fontSize: 13 },
  errBox: { backgroundColor: '#FEE2E2', borderRadius: 12, padding: 12, gap: 6, marginBottom: 12 },
  errTxt: { color: '#991B1B', fontSize: 13 },
  link: { color: Colors.primary, fontWeight: '800', fontSize: 13 },
});
