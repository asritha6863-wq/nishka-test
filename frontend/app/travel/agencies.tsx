/** pt.425 — Agencies the travel desk books with (name · type · e-mail / WhatsApp · country). Kept by the desk itself; used by
 *  "Send quote request" and "Book with agency" on the trip page. Replaces the portal Settings → Vendors list. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, notify, confirmAsk, TRAVEL_BLUE } from '../../components/travel/shared';

import { TopBar } from '../../components/ui/TopBar';
type Vendor = { name: string; type: string; contact: string; country: string; email?: string | null; phone?: string | null };
const TYPES = [{ key: 'agency', label: 'Agency' }, { key: 'airline', label: 'Airline' }, { key: 'hotel', label: 'Hotel' }];
const COUNTRIES = [{ key: '', label: 'Both' }, { key: 'UAE', label: 'UAE' }, { key: 'India', label: 'India' }];

export default function TravelAgencies() {
  const router = useRouter();
  const [rows, setRows] = useState<Vendor[] | null>(null);
  const [canEdit, setCanEdit] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const load = useCallback(async () => {
    try { const r = (await api.get('/travel/vendors')).data; setRows(r.vendors); setCanEdit(!!r.can_edit); setErr(''); setDirty(false); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the agency list'); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const upd = (i: number, patch: Partial<Vendor>) => { setRows((r) => (r || []).map((v, j) => (j === i ? { ...v, ...patch } : v))); setDirty(true); };
  const add = () => { setRows((r) => [...(r || []), { name: '', type: 'agency', contact: '', country: '' }]); setDirty(true); };
  const remove = async (i: number) => { const v = rows![i]; if (v.name && !(await confirmAsk(`Remove ${v.name} from the list?`))) return; setRows((r) => (r || []).filter((_, j) => j !== i)); setDirty(true); };
  const save = async () => {
    setBusy(true);
    try { const r = (await api.put('/travel/vendors', { vendors: (rows || []).filter((v) => v.name.trim()) })).data; setRows(r.vendors); setDirty(false); notify('Saved', `${r.vendors.length} agenc${r.vendors.length === 1 ? 'y' : 'ies'} on the list`); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  return (
    <SafeAreaView style={st.container} testID="travel-agencies" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Agencies" sub="Who the desk asks for quotes and bookings" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><TouchableOpacity onPress={() => router.push('/travel/scorecard' as any)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} style={{ padding: 6 }} testID="travel-agencies-scorecard"><Ionicons name="medal-outline" size={22} color={TRAVEL_BLUE} /></TouchableOpacity>{canEdit && <TouchableOpacity style={[st.btn, { paddingVertical: 8, paddingHorizontal: 14, opacity: dirty && !busy ? 1 : 0.5 }]} disabled={!dirty || busy} onPress={save} testID="travel-agencies-save">{busy ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="save-outline" size={15} color="#fff" />}<Text style={st.btnTxt}>Save</Text></TouchableOpacity>}</View>} />
      {err ? <View style={{ padding: 30, alignItems: 'center' }} testID="travel-agencies-error"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={{ color: '#475569', marginTop: 10, textAlign: 'center' }}>{err}</Text></View>
        : !rows ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }}>
          <View style={st.info}><Text style={st.infoTxt}>Put the agency's e-mail and/or WhatsApp number in Contact — "Send quote request" and "Book with agency" on a trip use them. No passport copies are ever sent automatically.</Text></View>
          {rows.length === 0 && <Text style={{ color: Colors.textSecondary, fontSize: 13, textAlign: 'center', marginTop: 20 }} testID="travel-agencies-empty">No agencies yet{canEdit ? ' — add the first one below.' : '.'}</Text>}
          {rows.map((v, i) => (
            <View key={i} style={[st.card, { gap: 8 }]} testID={`travel-agency-${i}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <TextInput style={[st.input, { flex: 1 }]} value={v.name} editable={canEdit} onChangeText={(t) => upd(i, { name: t })} placeholder="Agency name" placeholderTextColor={Colors.textDisabled} testID={`travel-agency-${i}-name`} />
                {canEdit && <TouchableOpacity onPress={() => remove(i)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID={`travel-agency-${i}-remove`}><Ionicons name="trash-outline" size={20} color="#DC2626" /></TouchableOpacity>}
              </View>
              <TextInput style={st.input} value={v.contact} editable={canEdit} onChangeText={(t) => upd(i, { contact: t })} placeholder="E-mail and / or WhatsApp number, e.g. ops@agency.com +971 50 123 4567" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID={`travel-agency-${i}-contact`} />
              <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
                {TYPES.map((t) => <TouchableOpacity key={t.key} disabled={!canEdit} onPress={() => upd(i, { type: t.key })} style={[st.chip, v.type === t.key && st.chipOn]} testID={`travel-agency-${i}-type-${t.key}`}><Text style={[st.chipTxt, v.type === t.key && { color: '#fff' }]}>{t.label}</Text></TouchableOpacity>)}
                <View style={{ width: 8 }} />
                {COUNTRIES.map((c) => <TouchableOpacity key={c.key || 'both'} disabled={!canEdit} onPress={() => upd(i, { country: c.key })} style={[st.chip, (v.country || '') === c.key && st.chipOn]} testID={`travel-agency-${i}-country-${c.key || 'both'}`}><Text style={[st.chipTxt, (v.country || '') === c.key && { color: '#fff' }]}>{c.label}</Text></TouchableOpacity>)}
              </View>
              {(v.email || v.phone) && <Text style={st.hint}>{v.email ? `✉ ${v.email}` : ''}{v.email && v.phone ? ' · ' : ''}{v.phone ? `☎ ${v.phone}` : ''}</Text>}
            </View>
          ))}
          {canEdit && <TouchableOpacity style={st.btnGhost} onPress={add} testID="travel-agencies-add"><Ionicons name="add" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add an agency</Text></TouchableOpacity>}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
