/** pt.606 — pick a ticket, a PO (purchase request) or a customer to share in a chat. Only what you can already see is listed;
 *  the person who taps it opens it only if they are allowed to. */
import React, { useEffect, useState } from 'react';
import { Modal, View, Text, TextInput, TouchableOpacity, StyleSheet, FlatList, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Share } from '../../services/chat';

const TABS: [Share['kind'], string][] = [['ticket', 'Ticket'], ['po', 'PO'], ['customer', 'Customer']];

async function search(kind: Share['kind'], q: string, me: string): Promise<Share[]> {
  if (kind === 'ticket') {
    const r = await api.get('/tickets', { params: { viewer_id: me, limit: 100 } });
    const ql = q.toLowerCase();
    return (r.data.tickets || []).filter((t: any) => !ql || `${t.ticket_id} ${t.title}`.toLowerCase().includes(ql)).slice(0, 40)
      .map((t: any) => ({ kind, id: t.ticket_id, title: `${t.ticket_id} · ${t.title || ''}`.slice(0, 160), subtitle: `${t.status || ''}${t.store_id ? ' · ' + t.store_id : ''}` }));
  }
  if (kind === 'po') {
    const r = await api.get('/procurement/requisitions', { params: { q: q || undefined, limit: 40 } });
    return (r.data.requisitions || []).map((p: any) => ({ kind, id: p.pr_id, title: `${p.po_number ? p.po_number + ' · ' : ''}${p.number}`.slice(0, 160),
      subtitle: `${p.category_name || p.type_label || ''} · ${p.branch || ''} · ${String(p.status || '').replace(/_/g, ' ')}`.slice(0, 200) }));
  }
  if (q.trim().length < 2) return [];
  const r = await api.get('/crm/contacts', { params: { search: q.trim(), employee_id: me, limit: 30 } });
  return (r.data.contacts || []).map((c: any) => ({ kind, id: c.contact_id, title: String(c.name || 'Customer').slice(0, 160), subtitle: c.branch || '' }));
}

export function SharePicker({ visible, onClose, onPick }: { visible: boolean; onClose: () => void; onPick: (s: Share) => void }) {
  const me = String(useAuthStore((st) => st.user?.employee_id) || '');
  const [kind, setKind] = useState<Share['kind']>('ticket');
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Share[] | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    if (!visible) return;
    let live = true;
    setRows(null); setErr('');
    const t = setTimeout(() => {
      search(kind, q, me).then((r) => live && setRows(r)).catch((e) => live && (setRows([]), setErr(e?.response?.data?.detail || 'You cannot search these')));
    }, 350);
    return () => { live = false; clearTimeout(t); };
  }, [visible, kind, q, me]);
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.overlay}>
        <View style={s.sheet} testID="chat-share-picker">
          <View style={s.head}>
            <Text style={s.title}>Share in this chat</Text>
            <TouchableOpacity onPress={onClose} testID="chat-share-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <View style={s.tabs}>
            {TABS.map(([k, l]) => (
              <TouchableOpacity key={k} onPress={() => setKind(k)} style={[s.tab, kind === k && s.tabOn]} testID={`chat-share-tab-${k}`}><Text style={[s.tabTxt, kind === k && { color: '#fff' }]}>{l}</Text></TouchableOpacity>
            ))}
          </View>
          <TextInput style={s.input} value={q} onChangeText={setQ} placeholder={kind === 'customer' ? 'Type a customer name or mobile' : 'Search by number or title'}
            placeholderTextColor={Colors.textSecondary} testID="chat-share-search" />
          {!!err && <Text style={s.err}>{err}</Text>}
          {rows === null ? <ActivityIndicator color={Colors.primary} style={{ margin: 20 }} /> : (
            <FlatList data={rows} keyExtractor={(r) => r.kind + r.id} style={{ maxHeight: 380 }}
              ListEmptyComponent={<Text style={s.empty}>{kind === 'customer' && q.trim().length < 2 ? 'Type at least 2 letters.' : 'Nothing found.'}</Text>}
              renderItem={({ item }) => (
                <TouchableOpacity style={s.row} onPress={() => onPick(item)} testID={`chat-share-item-${item.id}`}>
                  <View style={{ flex: 1 }}><Text style={s.rowTitle} numberOfLines={1}>{item.title}</Text>{!!item.subtitle && <Text style={s.rowSub} numberOfLines={1}>{item.subtitle}</Text>}</View>
                  <Ionicons name="send" size={16} color={Colors.primary} />
                </TouchableOpacity>
              )} />
          )}
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.35)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, gap: 10, maxHeight: '85%' },
  head: { flexDirection: 'row', alignItems: 'center' },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  tabs: { flexDirection: 'row', gap: 6 },
  tab: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: Colors.border },
  tabOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  tabTxt: { fontWeight: '700', color: Colors.textSecondary, fontSize: 13 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  rowTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  rowSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 1 },
  empty: { textAlign: 'center', color: Colors.textSecondary, padding: 16 },
  err: { color: '#B91C1C', fontSize: 12.5 },
});
