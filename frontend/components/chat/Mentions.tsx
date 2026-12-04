/** pt.608 — @mentions: the list of members while typing in a group / channel, and the highlighted names inside a message. */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, StyleProp, TextStyle } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { Person, initials } from '../../services/chat';

const TYPING = /(^|\s)@([^\s@][^@\n]{0,30})?$/;
const ALL: Person = { employee_id: 'all', name: 'all' };   // pt.609 — @all: everyone in the chat (group admins, channel posters, managers in store groups)

export function useMentions(text: string, setText: (t: string) => void, members: Person[], canAll = false) {
  const [picked, setPicked] = useState<Record<string, string>>({});
  const m = members.length ? TYPING.exec(text) : null;
  const q = (m?.[2] || '').toLowerCase();
  const people = !m ? [] : members.filter((p) => p.name.toLowerCase().includes(q) || p.employee_id.toLowerCase().startsWith(q))
    .sort((a, b) => Number(b.name.toLowerCase().startsWith(q)) - Number(a.name.toLowerCase().startsWith(q))).slice(0, 6);
  const found = m && canAll && ('all'.startsWith(q) || 'everyone'.startsWith(q)) ? [ALL, ...people] : people;
  const pick = (p: Person) => {
    setText(`${text.slice(0, text.length - (m?.[2] || '').length)}${p.name} `);
    if (p !== ALL) setPicked((x) => ({ ...x, [p.employee_id]: p.name }));
  };
  const ids = () => Object.keys(picked).filter((id) => text.includes(`@${picked[id]}`));
  const all = () => canAll && /(^|\s)@all\b/i.test(text);
  return { found, pick, ids, all, clear: () => setPicked({}) };
}

export function MentionList({ found, onPick }: { found: Person[]; onPick: (p: Person) => void }) {
  if (!found.length) return null;
  return (
    <View style={s.list} testID="chat-mention-list">
      {found.map((p) => (
        <TouchableOpacity key={p.employee_id} style={s.row} onPress={() => onPick(p)} testID={`chat-mention-${p.employee_id}`}>
          <View style={s.avatar}>{p === ALL ? <Ionicons name="people" size={15} color={Colors.primaryDark} /> : <Text style={s.avatarTxt}>{initials(p.name)}</Text>}</View>
          <Text style={s.name} numberOfLines={1}>{p === ALL ? 'Everyone in this chat' : p.name}</Text>
          <Text style={s.id}>{p === ALL ? '@all' : `#${p.employee_id}`}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export function MentionText({ text, mentions, all, me, mine, style }: { text: string; mentions?: Person[] | null; all?: boolean; me: string; mine: boolean; style: StyleProp<TextStyle> }) {
  const names = [...(mentions || [])].sort((a, b) => b.name.length - a.name.length);
  const everyone = (i: number) => (all && (i === 0 || /\s/.test(text[i - 1])) && /^all\b/i.test(text.slice(i + 1, i + 5)) ? { employee_id: mine ? 'all' : me, name: text.slice(i + 1, i + 4) } : undefined);
  const parts: { t: string; who?: Person }[] = [];
  let start = 0;
  for (let i = 0; i < text.length; i += 1) {
    const who = text[i] === '@' ? names.find((n) => text.startsWith(n.name, i + 1)) || everyone(i) : undefined;
    if (!who) continue;
    if (i > start) parts.push({ t: text.slice(start, i) });
    parts.push({ t: `@${who.name}`, who });
    i += who.name.length;
    start = i + 1;
  }
  if (start < text.length) parts.push({ t: text.slice(start) });
  return (
    <Text style={style} selectable>
      {parts.map((p, k) => (p.who
        ? <Text key={k} style={[s.tag, mine && s.tagMine, p.who.employee_id === me && s.tagMe]} testID={`chat-mention-tag-${/^all$/i.test(p.who.name) ? 'all' : p.who.employee_id}`}>{p.t}</Text>
        : p.t))}
    </Text>
  );
}

const s = StyleSheet.create({
  list: { backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border, paddingVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, paddingVertical: 7 },
  avatar: { width: 30, height: 30, borderRadius: 15, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primaryDark, fontWeight: '800', fontSize: 11 },
  name: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  id: { fontSize: 12, color: Colors.textSecondary },
  tag: { fontWeight: '800', color: Colors.primary },
  tagMine: { color: '#FDE68A' },
  tagMe: { color: '#92400E', backgroundColor: '#FEF3C7' },
});
