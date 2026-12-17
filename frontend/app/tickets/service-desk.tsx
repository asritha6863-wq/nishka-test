// Service Desk (phase 1): support groups with round-robin, who is available, incident or request per issue type,
// first-reply time per priority, and canned replies. Everyone signed in can look; admins change groups, kinds and times.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, TextInput, Switch } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { StaffPicker, Staff } from '../../components/tickets/StaffPicker';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { useT } from '../../i18n';
import { serviceDeskAPI, DeskSetup, SupportGroup, CannedReply, Kind, MemberState, errText } from '../../services/serviceDeskApi';

const STATE_COLOR: Record<MemberState, string> = { available: '#15803D', away: '#B45309', on_leave: '#7C3AED', inactive: '#64748B' };
const STATE_LABEL: Record<MemberState, string> = { available: 'Available', away: 'Away', on_leave: 'On leave', inactive: 'Left the company' };
const PRIOS = ['critical', 'high', 'medium', 'low'];

function Section({ title, sub, icon, children, id }: { title: string; sub?: string; icon: any; children: React.ReactNode; id: string }) {
  return (
    <View style={s.section} testID={id}>
      <View style={s.secHead}>
        <Ionicons name={icon} size={20} color={Colors.primary} />
        <View style={{ flex: 1 }}>
          <Text style={s.secTitle}>{title}</Text>
          {!!sub && <Text style={s.secSub}>{sub}</Text>}
        </View>
      </View>
      {children}
    </View>
  );
}

function Btn({ label, onPress, kind = 'main', id, busy, disabled }: { label: string; onPress: () => void; kind?: 'main' | 'line' | 'danger'; id: string; busy?: boolean; disabled?: boolean }) {
  const st = kind === 'main' ? s.btnMain : kind === 'danger' ? s.btnDanger : s.btnLine;
  return (
    <TouchableOpacity style={[s.btn, st, (busy || disabled) && { opacity: 0.6 }]} onPress={onPress} disabled={busy || disabled} testID={id}>
      {busy ? <ActivityIndicator size="small" color={kind === 'main' ? '#fff' : Colors.primary} />
        : <Text style={[s.btnTxt, kind !== 'main' && { color: kind === 'danger' ? '#B91C1C' : Colors.primary }]}>{label}</Text>}
    </TouchableOpacity>
  );
}

function GroupForm({ g, data, onDone, onCancel }: { g: SupportGroup | null; data: DeskSetup; onDone: () => void; onCancel: () => void }) {
  const { t } = useT();
  const [name, setName] = useState(g?.name || '');
  const [desc, setDesc] = useState(g?.description || '');
  const [cats, setCats] = useState<string[]>(g?.categories || []);
  const [members, setMembers] = useState<Staff[]>((g?.members || []).map((m) => ({ employee_id: m.employee_id, name: m.name })));
  const [rr, setRr] = useState(g ? g.round_robin : true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [sure, setSure] = useState(false);
  const taken = new Map<string, string>();
  data.groups.forEach((x) => { if (x.group_id !== g?.group_id) x.categories.forEach((c) => taken.set(c, x.name)); });
  const save = async () => {
    setBusy(true); setErr('');
    try {
      await serviceDeskAPI.saveGroup({ group_id: g?.group_id, name, description: desc, categories: cats, member_ids: members.map((m) => m.employee_id), round_robin: rr });
      onDone();
    } catch (e) { setErr(errText(e, t('Could not save the group'))); } finally { setBusy(false); }
  };
  const remove = async () => {
    if (!sure) { setSure(true); return; }
    setBusy(true); setErr('');
    try { await serviceDeskAPI.removeGroup(g!.group_id); onDone(); } catch (e) { setErr(errText(e, t('Could not remove the group'))); setBusy(false); }
  };
  return (
    <View style={s.form} testID="sd-group-form">
      <Text style={s.label}>{t('Group name')}</Text>
      <TextInput style={s.input} value={name} onChangeText={setName} placeholder={t('For example: Network Team')} placeholderTextColor="#94A3B8" testID="sd-group-name" />
      <Text style={s.label}>{t('What the group does (optional)')}</Text>
      <TextInput style={s.input} value={desc} onChangeText={setDesc} placeholder={t('Wi-Fi, VPN and firewall problems')} placeholderTextColor="#94A3B8" testID="sd-group-desc" />
      <Text style={s.label}>{t('Ticket categories it handles')}</Text>
      <View style={s.chips}>
        {data.categories.map((c) => {
          const on = cats.includes(c.category_id); const other = taken.get(c.category_id);
          return (
            <TouchableOpacity key={c.category_id} disabled={!!other} onPress={() => setCats(on ? cats.filter((x) => x !== c.category_id) : [...cats, c.category_id])}
              style={[s.chip, on && s.chipOn, !!other && { opacity: 0.45 }]} testID={`sd-group-cat-${c.category_id}`}>
              <Text style={[s.chipTxt, on && { color: '#fff' }]}>{c.name}{other ? ` · ${other}` : ''}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
      <Text style={s.label}>{t('Members')}</Text>
      <StaffPicker value={members} onChange={setMembers} testID="sd-group-members" endpoint="/service-desk/people" placeholder={t('Add a member — type a name or employee ID')} />
      <View style={s.switchRow}>
        <View style={{ flex: 1 }}>
          <Text style={s.switchTitle}>{t('Share new tickets in turn (round-robin)')}</Text>
          <Text style={s.secSub}>{t('Each new ticket goes to the next available member. Off: the category\'s Level 1 gets them.')}</Text>
        </View>
        <Switch value={rr} onValueChange={setRr} testID="sd-group-rr" />
      </View>
      {!!err && <Text style={s.err} testID="sd-group-error">{err}</Text>}
      <View style={s.row}>
        <Btn label={t('Save group')} onPress={save} busy={busy} id="sd-group-save" />
        <Btn label={t('Cancel')} onPress={onCancel} kind="line" id="sd-group-cancel" />
        {!!g && <Btn label={sure ? t('Tap again to remove') : t('Remove group')} onPress={remove} kind="danger" id="sd-group-remove" />}
      </View>
    </View>
  );
}

function GroupCard({ g, catName, admin, onEdit }: { g: SupportGroup; catName: (id: string) => string; admin: boolean; onEdit: () => void }) {
  const { t } = useT();
  return (
    <View style={s.card} testID={`sd-group-${g.group_id}`}>
      <View style={s.cardTop}>
        <View style={{ flex: 1 }}>
          <Text style={s.cardTitle}>{g.name}</Text>
          {!!g.description && <Text style={s.secSub}>{g.description}</Text>}
        </View>
        {admin && <TouchableOpacity onPress={onEdit} style={s.iconBtn} testID={`sd-group-edit-${g.group_id}`}><Ionicons name="create-outline" size={20} color={Colors.primary} /></TouchableOpacity>}
      </View>
      <Text style={s.meta}>{t('Categories')}: {g.categories.length ? g.categories.map(catName).join(', ') : t('none yet')}</Text>
      <Text style={s.meta}>{g.round_robin ? (g.next_member ? t('In turn · next: {name}', { name: g.next_member }) : t('In turn · nobody available now, Level 1 gets new tickets')) : t('Round-robin off · Level 1 gets new tickets')}</Text>
      <View style={s.chips}>
        {g.members.map((m) => (
          <View key={m.employee_id} style={[s.member, { borderColor: STATE_COLOR[m.state] }]} testID={`sd-member-${g.group_id}-${m.employee_id}`}>
            <View style={[s.dot, { backgroundColor: STATE_COLOR[m.state] }]} />
            <Text style={s.memberTxt} numberOfLines={1}>{m.name}</Text>
            <Text style={[s.memberState, { color: STATE_COLOR[m.state] }]}>{t(STATE_LABEL[m.state])}{m.away_note ? ` · ${m.away_note}` : ''}</Text>
          </View>
        ))}
        {!g.members.length && <Text style={s.meta}>{t('No members yet')}</Text>}
      </View>
    </View>
  );
}

function MyAvailability() {
  const { t } = useT();
  const user = useAuthStore((x) => x.user);
  const [me, setMe] = useState<{ member: boolean; groups?: string[]; state?: MemberState; note?: string } | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const load = useCallback(() => serviceDeskAPI.myAvailability().then((r) => { setMe(r); setNote(r.note || ''); }).catch(() => setMe(null)), []);
  useEffect(() => { load(); }, [load]);
  if (!me?.member || !user) return null;
  const away = me.state === 'away';
  const flip = async () => {
    setBusy(true); setErr('');
    try { await serviceDeskAPI.setAvailability(user.employee_id, away, away ? '' : note); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <Section title={t('My availability')} sub={t('Groups: {g}', { g: (me.groups || []).join(', ') })} icon="person-circle-outline" id="sd-my-availability">
      <Text style={[s.stateBig, { color: STATE_COLOR[me.state || 'available'] }]} testID="sd-my-state">{t(STATE_LABEL[me.state || 'available'])}</Text>
      {me.state === 'on_leave' && <Text style={s.secSub}>{t('You are on approved leave today, so new tickets skip you.')}</Text>}
      {!away && me.state !== 'on_leave' && (
        <TextInput style={s.input} value={note} onChangeText={setNote} maxLength={120} placeholder={t('Why you are away (optional), e.g. Training until 2 pm')} placeholderTextColor="#94A3B8" testID="sd-my-note" />
      )}
      {me.state !== 'on_leave' && <Btn label={away ? t('I am back — send me tickets') : t('Set me away — skip me for new tickets')} onPress={flip} busy={busy} kind={away ? 'main' : 'line'} id="sd-my-toggle" />}
      {!!err && <Text style={s.err}>{err}</Text>}
    </Section>
  );
}

function KindList({ data, onChanged }: { data: DeskSetup; onChanged: () => void }) {
  const { t } = useT();
  const [open, setOpen] = useState<string | null>(null);
  const [err, setErr] = useState('');
  const set = async (cat: string, code: string, kind: Kind) => {
    setErr('');
    try { await serviceDeskAPI.setKind(cat, code, kind); onChanged(); } catch (e) { setErr(errText(e)); }
  };
  return (
    <View>
      {!!err && <Text style={s.err}>{err}</Text>}
      {data.categories.map((c) => {
        const inc = c.types.filter((x) => x.kind === 'incident').length;
        const isOpen = open === c.category_id;
        return (
          <View key={c.category_id} style={s.card}>
            <TouchableOpacity style={s.cardTop} onPress={() => setOpen(isOpen ? null : c.category_id)} testID={`sd-kind-cat-${c.category_id}`}>
              <Text style={[s.cardTitle, { flex: 1 }]}>{c.name}</Text>
              <Text style={s.meta}>{t('{i} incident · {r} request', { i: inc, r: c.types.length - inc })}</Text>
              <Ionicons name={isOpen ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
            </TouchableOpacity>
            {isOpen && c.types.map((ty) => (
              <View key={ty.code} style={s.typeRow}>
                <Text style={s.typeName} numberOfLines={2}>{ty.name}</Text>
                <View style={s.seg}>
                  {(['incident', 'request'] as Kind[]).map((k) => (
                    <TouchableOpacity key={k} disabled={!data.can_admin} onPress={() => ty.kind !== k && set(c.category_id, ty.code, k)}
                      style={[s.segBtn, ty.kind === k && (k === 'incident' ? s.segInc : s.segReq)]} testID={`sd-kind-${ty.code}-${k}`}>
                      <Text style={[s.segTxt, ty.kind === k && { color: '#fff' }]}>{k === 'incident' ? t('Incident') : t('Request')}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            ))}
          </View>
        );
      })}
    </View>
  );
}

function SlaForm({ data, onSaved }: { data: DeskSetup; onSaved: () => void }) {
  const { t } = useT();
  const [vals, setVals] = useState<Record<string, string>>(() => Object.fromEntries(PRIOS.map((p) => [p, String(data.sla[p]?.response_hours ?? '')])));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const save = async () => {
    setBusy(true); setErr(''); setMsg('');
    try {
      const out: Record<string, number> = {};
      for (const p of PRIOS) { const n = Number(String(vals[p]).replace(',', '.')); if (!isFinite(n)) throw { response: { data: { detail: t('{p}: enter hours as a number', { p }) } } }; out[p] = n; }
      await serviceDeskAPI.setSla(out); setMsg(t('Saved. New tickets use these times.')); onSaved();
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <View>
      {PRIOS.map((p) => (
        <View key={p} style={s.slaRow}>
          <View style={[s.dot, { backgroundColor: data.sla[p]?.color || '#64748B' }]} />
          <Text style={s.slaName}>{t(data.sla[p]?.label || p)}</Text>
          {data.can_edit_sla ? (
            <TextInput style={[s.input, s.slaInput]} value={vals[p]} onChangeText={(v) => setVals({ ...vals, [p]: v })} keyboardType="decimal-pad" testID={`sd-sla-${p}`} />
          ) : <Text style={s.slaVal}>{vals[p]}</Text>}
          <Text style={s.meta}>{t('hours to first reply')}</Text>
        </View>
      ))}
      <Text style={s.secSub}>{t('The time to fix stays on each issue type, as before.')}</Text>
      {!!err && <Text style={s.err} testID="sd-sla-error">{err}</Text>}
      {!!msg && <Text style={s.ok} testID="sd-sla-ok">{msg}</Text>}
      {data.can_edit_sla && <Btn label={t('Save times')} onPress={save} busy={busy} id="sd-sla-save" />}
    </View>
  );
}

function CannedList() {
  const { t } = useT();
  const [rows, setRows] = useState<CannedReply[]>([]);
  const [canShare, setCanShare] = useState(false);
  const [edit, setEdit] = useState<CannedReply | 'new' | null>(null);
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [shared, setShared] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [sure, setSure] = useState('');
  const load = useCallback(() => serviceDeskAPI.canned().then((r) => { setRows(r.replies); setCanShare(r.can_share); }).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const open = (r: CannedReply | 'new') => { setEdit(r); setErr(''); setTitle(r === 'new' ? '' : r.title); setBody(r === 'new' ? '' : r.body); setShared(r === 'new' ? false : r.shared); };
  const save = async () => {
    setBusy(true); setErr('');
    try { await serviceDeskAPI.saveCanned({ reply_id: edit !== 'new' && edit ? edit.reply_id : undefined, title, body, shared }); setEdit(null); load(); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const remove = async (id: string) => {
    if (sure !== id) { setSure(id); return; }
    try { await serviceDeskAPI.removeCanned(id); setSure(''); load(); } catch (e) { setErr(errText(e)); }
  };
  return (
    <View>
      <Text style={s.secSub}>{t('Use {name} for the requester\'s first name, {id} for the ticket number, {title} for its title and {tech} for your name.')}</Text>
      {rows.map((r) => (
        <View key={r.reply_id} style={s.card} testID={`sd-canned-${r.reply_id}`}>
          <View style={s.cardTop}>
            <Text style={[s.cardTitle, { flex: 1 }]}>{r.title}</Text>
            <Text style={[s.tag, r.shared ? s.tagShared : s.tagMine]}>{r.shared ? t('Everyone') : t('Only me')}</Text>
            {r.can_edit && <TouchableOpacity onPress={() => open(r)} style={s.iconBtn} testID={`sd-canned-edit-${r.reply_id}`}><Ionicons name="create-outline" size={19} color={Colors.primary} /></TouchableOpacity>}
            {r.can_edit && <TouchableOpacity onPress={() => remove(r.reply_id)} style={s.iconBtn} testID={`sd-canned-remove-${r.reply_id}`}>
              {sure === r.reply_id ? <Text style={s.err}>{t('Tap again')}</Text> : <Ionicons name="trash-outline" size={19} color="#B91C1C" />}</TouchableOpacity>}
          </View>
          <Text style={s.body} numberOfLines={3}>{r.body}</Text>
        </View>
      ))}
      {!rows.length && <Text style={s.meta}>{t('No saved replies yet.')}</Text>}
      {edit ? (
        <View style={s.form} testID="sd-canned-form">
          <Text style={s.label}>{t('Title')}</Text>
          <TextInput style={s.input} value={title} onChangeText={setTitle} placeholder={t('For example: Picked up')} placeholderTextColor="#94A3B8" testID="sd-canned-title" />
          <Text style={s.label}>{t('Reply text')}</Text>
          <TextInput style={[s.input, { minHeight: 90, textAlignVertical: 'top' }]} multiline value={body} onChangeText={setBody}
            placeholder={t('Hi {name}, I have picked up ticket #{id} and will update you shortly. {tech}')} placeholderTextColor="#94A3B8" testID="sd-canned-body" />
          {canShare && edit === 'new' && (
            <View style={s.switchRow}><Text style={[s.switchTitle, { flex: 1 }]}>{t('Share with everyone on the service desk')}</Text><Switch value={shared} onValueChange={setShared} testID="sd-canned-shared" /></View>
          )}
          {!!err && <Text style={s.err} testID="sd-canned-error">{err}</Text>}
          <View style={s.row}>
            <Btn label={t('Save reply')} onPress={save} busy={busy} id="sd-canned-save" />
            <Btn label={t('Cancel')} onPress={() => setEdit(null)} kind="line" id="sd-canned-cancel" />
          </View>
        </View>
      ) : <Btn label={t('Add a reply')} onPress={() => open('new')} kind="line" id="sd-canned-add" />}
    </View>
  );
}

export default function ServiceDeskScreen() {
  const { t } = useT();
  const [data, setData] = useState<DeskSetup | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [editing, setEditing] = useState<SupportGroup | 'new' | null>(null);
  const load = useCallback(async () => {
    try { setData(await serviceDeskAPI.setup()); setErr(''); } catch (e) { setErr(errText(e, t('Could not load the service desk'))); }
  }, [t]);
  useEffect(() => { load(); }, [load]);
  const catName = (id: string) => data?.categories.find((c) => c.category_id === id)?.name || id;
  return (
    <SafeAreaView style={s.page} edges={['top']}>
      <View style={s.header}>
        <BackButton testID="sd-back" />
        <View style={{ flex: 1 }}>
          <Text style={s.title}>{t('Service desk')}</Text>
          <Text style={s.secSub}>{t('Who gets new tickets, how fast to reply, and saved replies')}</Text>
        </View>
      </View>
      <ScrollView contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
        {!data && !err && <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} />}
        {!!err && <Text style={s.err} testID="sd-error">{err}</Text>}
        {data && (
          <>
            <MyAvailability />
            <Section title={t('Support groups')} sub={t('A ticket first goes to the issue type\'s own person, then to the group in turn, then to Level 1. Members who are away or on leave are skipped.')} icon="people-outline" id="sd-groups">
              {data.groups.map((g) => editing !== 'new' && editing?.group_id === g.group_id
                ? <GroupForm key={g.group_id} g={g} data={data} onDone={() => { setEditing(null); load(); }} onCancel={() => setEditing(null)} />
                : <GroupCard key={g.group_id} g={g} catName={catName} admin={data.can_admin} onEdit={() => setEditing(g)} />)}
              {!data.groups.length && <Text style={s.meta}>{t('No support groups yet. Tickets go to the issue type\'s person or Level 1, as before.')}</Text>}
              {data.can_admin && (editing === 'new'
                ? <GroupForm g={null} data={data} onDone={() => { setEditing(null); load(); }} onCancel={() => setEditing(null)} />
                : !editing && <Btn label={t('Add a support group')} onPress={() => setEditing('new')} kind="line" id="sd-group-add" />)}
            </Section>
            <Section title={t('Incident or request')} sub={t('Incident: something is broken, no approval needed. Request: asking for something, the manager approves first. Payment corrections, KYC and store chains keep their own steps.')} icon="git-branch-outline" id="sd-kinds">
              <KindList data={data} onChanged={load} />
            </Section>
            <Section title={t('Time to first reply')} sub={t('If the handler has not replied in time, they get one reminder in the app.')} icon="timer-outline" id="sd-sla">
              <SlaForm data={data} onSaved={load} />
            </Section>
            <Section title={t('Saved replies')} sub={t('Pick one when you add a comment on a ticket.')} icon="chatbox-ellipses-outline" id="sd-canned">
              <CannedList />
            </Section>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#E2E8F0' },
  title: { fontSize: 20, fontWeight: '800', color: Colors.textPrimary },
  content: { padding: 16, gap: 14, paddingBottom: 60, maxWidth: 900, width: '100%', alignSelf: 'center' },
  section: { backgroundColor: '#fff', borderRadius: 14, padding: 14, gap: 10, borderWidth: 1, borderColor: '#E2E8F0' },
  secHead: { flexDirection: 'row', gap: 10, alignItems: 'flex-start' },
  secTitle: { fontSize: 16.5, fontWeight: '800', color: Colors.textPrimary },
  secSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2, lineHeight: 18 },
  card: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 12, padding: 12, gap: 6, backgroundColor: '#F8FAFC' },
  cardTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  cardTitle: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  meta: { fontSize: 13, color: Colors.textSecondary },
  body: { fontSize: 13.5, color: '#334155' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 999, paddingVertical: 8, paddingHorizontal: 12, backgroundColor: '#fff', minHeight: 40, justifyContent: 'center' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 13.5, fontWeight: '600', color: '#334155' },
  member: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderRadius: 999, paddingVertical: 6, paddingHorizontal: 10, backgroundColor: '#fff', maxWidth: '100%' },
  memberTxt: { fontSize: 13.5, fontWeight: '700', color: '#1E293B', flexShrink: 1 },
  memberState: { fontSize: 12, fontWeight: '600' },
  dot: { width: 9, height: 9, borderRadius: 5 },
  form: { gap: 8, borderWidth: 1, borderColor: Colors.primary, borderRadius: 12, padding: 12, backgroundColor: '#fff' },
  label: { fontSize: 13.5, fontWeight: '700', color: '#334155', marginTop: 4 },
  input: { borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, color: '#1E293B', backgroundColor: '#fff', minHeight: 44 },
  switchRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 4 },
  switchTitle: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 4 },
  btn: { minHeight: 46, paddingHorizontal: 16, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  btnMain: { backgroundColor: Colors.primary },
  btnLine: { borderWidth: 1.5, borderColor: Colors.primary, backgroundColor: '#fff' },
  btnDanger: { borderWidth: 1.5, borderColor: '#FCA5A5', backgroundColor: '#fff' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
  iconBtn: { minWidth: 40, minHeight: 40, alignItems: 'center', justifyContent: 'center' },
  err: { color: '#B91C1C', fontSize: 13.5, fontWeight: '600' },
  ok: { color: '#15803D', fontSize: 13.5, fontWeight: '600' },
  stateBig: { fontSize: 18, fontWeight: '800' },
  typeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#E2E8F0', flexWrap: 'wrap' },
  typeName: { flex: 1, minWidth: 140, fontSize: 14, color: '#1E293B' },
  seg: { flexDirection: 'row', borderWidth: 1, borderColor: '#CBD5E1', borderRadius: 10, overflow: 'hidden' },
  segBtn: { paddingVertical: 9, paddingHorizontal: 14, backgroundColor: '#fff', minHeight: 40, justifyContent: 'center' },
  segInc: { backgroundColor: '#DC2626' },
  segReq: { backgroundColor: '#2563EB' },
  segTxt: { fontSize: 13.5, fontWeight: '700', color: '#334155' },
  slaRow: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' },
  slaName: { width: 80, fontSize: 14.5, fontWeight: '700', color: '#1E293B' },
  slaInput: { width: 90 },
  slaVal: { width: 90, fontSize: 15, fontWeight: '700' },
  tag: { fontSize: 12, fontWeight: '700', paddingVertical: 3, paddingHorizontal: 8, borderRadius: 999, overflow: 'hidden' },
  tagShared: { backgroundColor: '#DBEAFE', color: '#1D4ED8' },
  tagMine: { backgroundColor: '#F1F5F9', color: '#475569' },
});
