/** pt.606 — start a chat: message a colleague, create a group, or (HR / admins) an announcement channel. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ScrollView, ActivityIndicator, Switch } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { Person, initials } from '../../services/chat';

function usePeople(q: string) {
  const [rows, setRows] = useState<Person[] | null>(null);
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => api.get('/chat/people', { params: { q } }).then((r) => live && setRows(r.data.people)).catch(() => live && setRows([])), 250);
    return () => { live = false; clearTimeout(t); };
  }, [q]);
  return rows;
}

function PersonRow({ p, picked, onPress }: { p: Person; picked?: boolean; onPress: () => void }) {
  return (
    <TouchableOpacity style={s.person} onPress={onPress} testID={`chat-person-${p.employee_id}`}>
      <View style={s.avatar}><Text style={s.avatarTxt}>{initials(p.name)}</Text></View>
      <View style={{ flex: 1 }}><Text style={s.pName}>{p.name}</Text><Text style={s.pSub}>{[p.designation, p.branch_id].filter(Boolean).join(' · ')} · #{p.employee_id}</Text></View>
      {picked !== undefined && <Ionicons name={picked ? 'checkmark-circle' : 'ellipse-outline'} size={22} color={picked ? Colors.primary : Colors.border} />}
    </TouchableOpacity>
  );
}

function Picker({ q, setQ, picked, toggle, single }: { q: string; setQ: (v: string) => void; picked?: Set<string>; toggle: (p: Person) => void; single?: boolean }) {
  const rows = usePeople(q);
  return (
    <>
      <TextInput style={s.input} value={q} onChangeText={setQ} placeholder="Search name, ID, designation or store" placeholderTextColor={Colors.textSecondary} testID="chat-people-search" />
      {rows === null ? <ActivityIndicator color={Colors.primary} style={{ margin: 16 }} /> : rows.map((p) => <PersonRow key={p.employee_id} p={p} picked={single ? undefined : picked?.has(p.employee_id)} onPress={() => toggle(p)} />)}
    </>
  );
}

export default function NewChat() {
  const [tab, setTab] = useState<'dm' | 'group' | 'channel'>('dm');
  const [caps, setCaps] = useState<{ can_create_group: boolean; can_create_channel: boolean } | null>(null);
  const [q, setQ] = useState('');
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');
  const [picked, setPicked] = useState<Map<string, Person>>(new Map());
  const [everyone, setEveryone] = useState(false);
  const [aud, setAud] = useState<{ stores: string[]; departments: string[] }>({ stores: [], departments: [] });
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => {
    api.get('/chat/rooms').then((r) => setCaps(r.data)).catch(() => setCaps({ can_create_group: false, can_create_channel: false }));
    api.get('/chat/audiences').then((r) => setAud(r.data)).catch(() => {});
  }, []);
  const toggle = (p: Person) => setPicked((m) => { const n = new Map(m); if (n.has(p.employee_id)) n.delete(p.employee_id); else n.set(p.employee_id, p); return n; });
  const toggleAud = (k: string) => setChosen((x) => { const n = new Set(x); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const go = async (fn: () => Promise<string>) => {
    setBusy(true); setErr('');
    try { router.replace(`/chat/${await fn()}` as any); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not create it'); } finally { setBusy(false); }
  };
  const openDm = (p: Person) => go(async () => (await api.post('/chat/rooms/dm', { colleague_id: p.employee_id })).data.room_id);
  const createGroup = () => go(async () => (await api.post('/chat/rooms/group', { name: name.trim(), description: desc.trim(), member_ids: [...picked.keys()] })).data.room_id);
  const createChannel = () => go(async () => (await api.post('/chat/rooms/channel', {
    name: name.trim(), description: desc.trim(), everyone, stores: [...chosen].filter((k) => k.startsWith('s:')).map((k) => k.slice(2)),
    departments: [...chosen].filter((k) => k.startsWith('d:')).map((k) => k.slice(2)), member_ids: [...picked.keys()],
  })).data.room_id);
  const tabs: [typeof tab, string, boolean][] = [['dm', 'Message a colleague', true], ['group', 'New group', !!caps?.can_create_group], ['channel', 'New channel', !!caps?.can_create_channel]];
  return (
    <SafeAreaView style={s.container} testID="chat-new-screen">
      <View style={s.header}><BackButton testID="chat-new-back" /><Text style={s.title}>New chat</Text></View>
      <View style={s.tabs}>
        {!caps && !err && <ActivityIndicator color={Colors.primary} testID="chat-new-tabs-loading" />}
        {(caps || err) && tabs.filter((t) => t[2]).map(([k, l]) => (
          <TouchableOpacity key={k} onPress={() => setTab(k)} style={[s.tab, tab === k && s.tabOn]} testID={`chat-new-tab-${k}`}><Text style={[s.tabTxt, tab === k && { color: '#fff' }]}>{l}</Text></TouchableOpacity>
        ))}
      </View>
      {!!err && <Text style={s.err} testID="chat-new-error">{err}</Text>}
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 8 }} keyboardShouldPersistTaps="handled">
        {tab === 'dm' && <Picker q={q} setQ={setQ} toggle={openDm} single />}
        {tab !== 'dm' && (
          <>
            <TextInput style={s.input} value={name} onChangeText={setName} placeholder={tab === 'group' ? 'Group name, e.g. Diamond launch team' : 'Channel name, e.g. Nishka announcements'} placeholderTextColor={Colors.textSecondary} maxLength={60} testID="chat-new-name" />
            <TextInput style={s.input} value={desc} onChangeText={setDesc} placeholder="What it is for (optional)" placeholderTextColor={Colors.textSecondary} maxLength={300} testID="chat-new-desc" />
          </>
        )}
        {tab === 'channel' && (
          <View style={s.card}>
            <View style={s.switchRow}><Text style={s.label}>Everyone in the company reads it</Text><Switch value={everyone} onValueChange={setEveryone} testID="chat-new-everyone" /></View>
            {!everyone && <Text style={s.hint}>Or choose stores / departments (people join and leave on their own):</Text>}
            {!everyone && (
              <View style={s.chips}>
                {aud.stores.map((x) => <Chip key={'s:' + x} label={x} on={chosen.has('s:' + x)} onPress={() => toggleAud('s:' + x)} id={`store-${x}`} />)}
                {aud.departments.map((x) => <Chip key={'d:' + x} label={x.toLowerCase()} on={chosen.has('d:' + x)} onPress={() => toggleAud('d:' + x)} id={`dept-${x}`} />)}
              </View>
            )}
            <Text style={s.hint}>Only you (and HR / admins you add later) can post; everyone else reads.</Text>
          </View>
        )}
        {tab !== 'dm' && (
          <>
            <Text style={s.label}>{tab === 'group' ? `Members (${picked.size})` : `Extra readers (${picked.size})`}</Text>
            {picked.size > 0 && <View style={s.chips}>{[...picked.values()].map((p) => <Chip key={p.employee_id} label={p.name.split(' ')[0]} on onPress={() => toggle(p)} id={`picked-${p.employee_id}`} />)}</View>}
            <Picker q={q} setQ={setQ} picked={new Set(picked.keys())} toggle={toggle} />
          </>
        )}
      </ScrollView>
      {tab !== 'dm' && (
        <TouchableOpacity style={[s.cta, (busy || name.trim().length < 2) && { opacity: 0.5 }]} disabled={busy || name.trim().length < 2} onPress={tab === 'group' ? createGroup : createChannel} testID="chat-new-create">
          {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.ctaTxt}>{tab === 'group' ? 'Create group' : 'Create channel'}</Text>}
        </TouchableOpacity>
      )}
    </SafeAreaView>
  );
}

function Chip({ label, on, onPress, id }: { label: string; on: boolean; onPress: () => void; id: string }) {
  return <TouchableOpacity onPress={onPress} style={[s.chip, on && s.chipOn]} testID={`chat-chip-${id}`}><Text style={[s.chipTxt, on && { color: '#fff' }]}>{label}{on ? '  ✕' : ''}</Text></TouchableOpacity>;
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 19, fontWeight: '800', color: Colors.textPrimary },
  tabs: { flexDirection: 'row', gap: 6, padding: 12, paddingBottom: 0, flexWrap: 'wrap' },
  tab: { paddingHorizontal: 13, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  tabOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  tabTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary },
  person: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 12, padding: 10 },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primaryDark, fontWeight: '800' },
  pName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  pSub: { fontSize: 11.5, color: Colors.textSecondary },
  card: { backgroundColor: '#fff', borderRadius: 12, padding: 12, gap: 8 },
  switchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  label: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  hint: { fontSize: 12, color: Colors.textSecondary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, textTransform: 'capitalize' },
  cta: { position: 'absolute', left: 14, right: 14, bottom: 18, backgroundColor: Colors.primary, borderRadius: 14, paddingVertical: 14, alignItems: 'center' },
  ctaTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
  err: { color: '#B91C1C', fontSize: 13, paddingHorizontal: 14, paddingTop: 8 },
});
