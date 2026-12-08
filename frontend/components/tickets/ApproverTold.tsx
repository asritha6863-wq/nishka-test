/** pt.625 — a ticket (pt.626: or a purchase request) waiting for approval: what its approver was sent (WhatsApp / e-mail / app bell), when, and whether it went.
 *  pt.628 — the same block for the handler of an open ticket (`kind: 'handler'` from the server → test ids `handler-told…`). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { uaeDate, uaeTime } from './ticks';

type Res = { ok: boolean | null; text: string } | null;
type Row = { at: string; what: string; whatsapp: Res; email: Res; bell: Res };
type Person = {
  employee_id: string; name: string; ok: boolean; headline: string; rows: Row[];
  bell: { count: number; last_at: string; opened: boolean } | null;
  reminders: { on: boolean; sent: number; next_after: string | null } | null;
  requester?: { at: string; whatsapp: Res } | null;
  mornings: { day: string; ok: boolean | null; text: string }[];
  notes?: string[];
};
export type Told = { people: Person[]; mail_to?: string; kind?: string } | null | undefined;

const TONE = { yes: '#047857', no: '#B91C1C', off: '#6B7280' };
const tone = (r: Res) => (r?.ok ? TONE.yes : r?.ok === false ? TONE.no : TONE.off);
const when = (iso?: string | null) => (iso ? `${uaeDate(iso)} ${uaeTime(iso)}` : '');

function Chip({ icon, label, res, testID }: { icon: any; label: string; res: Res; testID: string }) {
  if (!res) return null;
  return (
    <View style={[s.chip, { borderColor: tone(res) + '55' }]}>
      <Ionicons name={icon} size={13} color={tone(res)} />
      <Text style={[s.chipTxt, { color: tone(res) }]} testID={testID}><Text style={s.chipLbl}>{label}: </Text>{res.text}</Text>
    </View>
  );
}

function PersonBlock({ p, pre }: { p: Person; pre: string }) {
  const [all, setAll] = useState(false);
  const rows = all ? p.rows : p.rows.slice(-2);
  const id = p.employee_id;
  return (
    <View style={s.person} testID={`${pre}-${id}`}>
      <View style={s.headRow}>
        <Ionicons name={p.ok ? 'checkmark-circle' : 'alert-circle'} size={17} color={p.ok ? TONE.yes : TONE.no} />
        <Text style={[s.headline, { color: p.ok ? '#065F46' : TONE.no }]} testID={`${pre}-headline-${id}`}>{p.headline}</Text>
      </View>
      {p.rows.length > 2 && (
        <TouchableOpacity onPress={() => setAll(!all)} testID={`${pre}-more-${id}`}>
          <Text style={s.more}>{all ? 'Show the latest only' : `Show all ${p.rows.length} times they were told`}</Text>
        </TouchableOpacity>
      )}
      {rows.map((r, i) => (
        <View key={r.at + i} style={s.row} testID={`${pre}-row-${id}-${i}`}>
          <Text style={s.at}>{when(r.at)} · <Text style={s.what}>{r.what}</Text></Text>
          <View style={s.chips}>
            <Chip icon="logo-whatsapp" label="WhatsApp" res={r.whatsapp} testID={`${pre}-wa-${id}-${i}`} />
            <Chip icon="mail" label="E-mail" res={r.email} testID={`${pre}-mail-${id}-${i}`} />
            <Chip icon="notifications" label="App bell" res={r.bell} testID={`${pre}-bell-${id}-${i}`} />
          </View>
        </View>
      ))}
      {!!p.bell && (
        <Text style={s.note} testID={`${pre}-bell-summary-${id}`}>
          App bell: {p.bell.count} note{p.bell.count === 1 ? '' : 's'} · latest {when(p.bell.last_at)} · {p.bell.opened ? 'opened' : 'not opened yet'}
        </Text>
      )}
      {p.mornings.length > 0 && (
        <Text style={s.note} testID={`${pre}-mornings-${id}`}>
          Also on their 10:00 morning WhatsApp list: {p.mornings.map((m) => `${m.day} ${m.ok ? '✓' : m.ok === false ? '✗' : '–'}`).join(' · ')}
        </Text>
      )}
      {!!p.requester && (
        <Text style={s.note} testID={`${pre}-requester-${id}`}>
          The person who raised it was told on {when(p.requester.at)} that they could not be reached — app bell{p.requester.whatsapp ? ` · WhatsApp: ${p.requester.whatsapp.text}` : ''}
        </Text>
      )}
      {(p.notes || []).map((n, i) => <Text key={n} style={s.note} testID={`${pre}-note-${id}-${i}`}>{n}</Text>)}
      {!!p.reminders && (
        <Text style={s.note} testID={`${pre}-reminders-${id}`}>
          {p.reminders.on
            ? `E-mail reminder every 48 hours (09:00–18:00, Mon–Sat)${p.reminders.sent ? ` · ${p.reminders.sent} sent` : ''}${p.reminders.next_after ? ` · next after ${when(p.reminders.next_after)}` : ''}`
            : 'No automatic e-mail reminder yet — the approval e-mail has not gone to them. “Resend approval link” sends it.'}
        </Text>
      )}
    </View>
  );
}

export function ApproverTold({ told, flat }: { told: Told; flat?: boolean }) {
  if (!told?.people?.length) return null;
  const one = told.people.length === 1;
  const handler = told.kind === 'handler';
  const pre = handler ? 'handler-told' : 'approver-told';
  return (
    <View style={[s.card, flat && { marginHorizontal: 0 }]} testID={pre}>
      <Text style={s.title}>{handler ? `Handler alerts · what ${told.people[0].name} was sent` : one ? `What ${told.people[0].name} was sent` : 'What the approvers were sent'}</Text>
      {told.people.map((p) => (
        <View key={p.employee_id}>
          {!one && <Text style={s.name}>{p.name}</Text>}
          <PersonBlock p={p} pre={pre} />
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 12, padding: 12, marginHorizontal: 16, marginTop: 12, gap: 6 },
  title: { fontSize: 11, fontWeight: '800', color: '#6B7280', letterSpacing: 0.8, textTransform: 'uppercase' },
  name: { fontSize: 13, fontWeight: '800', color: '#111827', marginTop: 6 },
  person: { gap: 6 },
  headRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 6 },
  headline: { flex: 1, fontSize: 13.5, fontWeight: '700', lineHeight: 19 },
  more: { fontSize: 12, fontWeight: '700', color: '#1D4ED8' },
  row: { borderTopWidth: 1, borderTopColor: '#F3F4F6', paddingTop: 6, gap: 5 },
  at: { fontSize: 12, color: '#374151', fontWeight: '700' },
  what: { fontWeight: '500', color: '#6B7280' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 5, borderWidth: 1, borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4, backgroundColor: '#FAFAFA', maxWidth: '100%' },
  chipTxt: { fontSize: 11.5, fontWeight: '700', flexShrink: 1 },
  chipLbl: { fontWeight: '500', color: '#4B5563' },
  note: { fontSize: 11.5, color: '#6B7280', lineHeight: 16 },
});
