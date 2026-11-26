/** pt.606 — chat info: members, who can read it, mute, leave, and (group admins / channel posters) rename and add / remove people. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Switch, TextInput, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { Person, initials } from '../../services/chat';
import { confirmDialog } from '../../utils/dialog';

interface Detail { room_id: string; kind: string; name: string; subtitle: string; description: string; privacy: string; muted: boolean; can_manage: boolean; mode: string;
  members: { employee_id: string; name: string; designation: string; branch: string; admin: boolean }[] }

export default function ChatInfo() {
  const { room } = useLocalSearchParams<{ room: string }>();
  const [d, setD] = useState<Detail | null>(null);
  const [err, setErr] = useState('');
  const [name, setName] = useState('');
  const [q, setQ] = useState('');
  const [found, setFound] = useState<Person[]>([]);
  const load = useCallback(async () => {
    try { const r = (await api.get(`/chat/rooms/${room}`)).data; setD(r); setName(r.name); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); }
  }, [room]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (q.trim().length < 2) { setFound([]); return; }
    const t = setTimeout(() => api.get('/chat/people', { params: { q } }).then((r) => setFound(r.data.people)).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q]);
  const patch = async (body: any) => {
    try { await api.patch(`/chat/rooms/${room}`, body); setErr(''); setQ(''); await load(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); }
  };
  const mute = async (v: boolean) => { try { await api.post(`/chat/rooms/${room}/mute`, { muted: v }); load(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not change'); } };
  const leave = async () => {
    if (!(await confirmDialog('Leave this group?', 'You will stop getting its messages.', 'Leave'))) return;
    try { await api.post(`/chat/rooms/${room}/leave`); router.replace('/chat' as any); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not leave'); }
  };
  if (!d) return <SafeAreaView style={s.container}><View style={s.header}><BackButton testID="chat-info-back" /></View>{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />}</SafeAreaView>;
  const manage = d.can_manage && (d.kind === 'group' || d.kind === 'channel');
  const ids = new Set(d.members.map((m) => m.employee_id));
  return (
    <SafeAreaView style={s.container} testID="chat-info-screen">
      <View style={s.header}><BackButton testID="chat-info-back" /><Text style={s.title} numberOfLines={1}>{d.name}</Text></View>
      <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }}>
        {!!err && <Text style={s.err} testID="chat-info-error">{err}</Text>}
        <View style={s.card}>
          <Text style={s.kind}>{({ dm: 'One-to-one chat', group: 'Group', auto: 'Automatic group — follows the staff records', channel: 'Announcement channel' } as any)[d.kind]}</Text>
          {!!d.description && <Text style={s.desc}>{d.description}</Text>}
          <Text style={s.privacy} testID="chat-info-privacy"><Ionicons name="lock-closed-outline" size={12} /> {d.privacy}</Text>
        </View>
        {manage && (
          <View style={s.card}>
            <Text style={s.label}>Name</Text>
            <View style={s.rowGap}>
              <TextInput style={[s.input, { flex: 1 }]} value={name} onChangeText={setName} maxLength={60} testID="chat-info-name" />
              <TouchableOpacity style={s.btn} onPress={() => patch({ name })} testID="chat-info-rename"><Text style={s.btnTxt}>Save</Text></TouchableOpacity>
            </View>
            <Text style={s.label}>{d.kind === 'channel' ? 'Add readers' : 'Add members'}</Text>
            <TextInput style={s.input} value={q} onChangeText={setQ} placeholder="Type a name or ID" placeholderTextColor={Colors.textSecondary} testID="chat-info-add-search" />
            {found.filter((p) => !ids.has(p.employee_id)).slice(0, 8).map((p) => (
              <TouchableOpacity key={p.employee_id} style={s.member} onPress={() => patch({ add_ids: [p.employee_id] })} testID={`chat-info-add-${p.employee_id}`}>
                <Ionicons name="person-add-outline" size={18} color={Colors.primary} /><Text style={s.mName}>{p.name}</Text><Text style={s.mSub}>{p.branch_id}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
        {d.mode === 'member' && (
          <View style={[s.card, s.rowGap]}>
            <Ionicons name="notifications-off-outline" size={18} color={Colors.textSecondary} />
            <Text style={[s.label, { flex: 1 }]}>Mute notifications</Text>
            <Switch value={d.muted} onValueChange={mute} testID="chat-info-mute" />
          </View>
        )}
        <View style={s.card}>
          <Text style={s.label}>{d.members.length} {d.kind === 'channel' ? 'readers' : 'members'}</Text>
          {d.members.map((m) => (
            <View key={m.employee_id} style={s.member} testID={`chat-info-member-${m.employee_id}`}>
              <View style={s.avatar}><Text style={s.avatarTxt}>{initials(m.name)}</Text></View>
              <View style={{ flex: 1 }}><Text style={s.mName}>{m.name}</Text><Text style={s.mSub}>{[m.designation, m.branch].filter(Boolean).join(' · ')}</Text></View>
              {m.admin && <Text style={s.admin}>{d.kind === 'channel' ? 'Poster' : 'Admin'}</Text>}
              {manage && !m.admin && <TouchableOpacity onPress={() => patch({ remove_ids: [m.employee_id] })} testID={`chat-info-remove-${m.employee_id}`}><Ionicons name="remove-circle-outline" size={20} color="#B91C1C" /></TouchableOpacity>}
            </View>
          ))}
        </View>
        {d.kind === 'group' && d.mode === 'member' && (
          <TouchableOpacity style={s.leave} onPress={leave} testID="chat-info-leave"><Ionicons name="exit-outline" size={18} color="#B91C1C" /><Text style={s.leaveTxt}>Leave group</Text></TouchableOpacity>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 12, gap: 8 },
  kind: { fontSize: 13, fontWeight: '800', color: Colors.primary },
  desc: { fontSize: 13.5, color: Colors.textPrimary },
  privacy: { fontSize: 12, color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8 },
  label: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  rowGap: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary },
  btn: { backgroundColor: Colors.primary, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10 },
  btnTxt: { color: '#fff', fontWeight: '800' },
  member: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6 },
  avatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primaryDark, fontWeight: '800', fontSize: 12 },
  mName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  mSub: { fontSize: 11.5, color: Colors.textSecondary },
  admin: { fontSize: 11, fontWeight: '800', color: '#047857', backgroundColor: '#ECFDF5', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 2 },
  leave: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, padding: 14, backgroundColor: '#fff', borderRadius: 14 },
  leaveTxt: { color: '#B91C1C', fontWeight: '800' },
  err: { color: '#B91C1C', fontSize: 13 },
});
