// pt.594 — Before / after gallery: one store's last 20 finished tickets with both screenshots, so repeat faults stand out.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api, authedUrl, refreshDownloadToken } from '../../services/api';

type Item = { ticket_id: string; type_name: string; title: string; resolved_ddmm: string; by: string; rating?: number; before?: string; after?: string };
type Gallery = { store: string; stores: { store: string; count: number }[]; items: Item[]; repeats: { type: string; count: number }[] };

export function FixGallery() {
  const router = useRouter();
  const [d, setD] = useState<Gallery | null>(null);
  const [hidden, setHidden] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const load = useCallback(async (store = '') => {
    setBusy(true);
    setErr('');
    try { await refreshDownloadToken(); setD((await api.get('/ticket-desk/gallery', { params: store ? { store } : {} })).data); }
    catch (e: any) { if (e?.response?.status === 403) setHidden(true); else setErr(e?.response?.data?.detail || 'Could not load the photos'); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (hidden) return null;
  if (err && !d) return (
    <TouchableOpacity style={s.card} onPress={() => load()} testID="fix-gallery-error"><Text style={s.empty}>{err} — tap to try again</Text></TouchableOpacity>
  );
  if (!d) return <ActivityIndicator style={{ marginVertical: 16 }} color={Colors.primary} />;
  const base = `${api.defaults.baseURL?.replace(/\/api$/, '')}/api/tickets`;
  const pic = (tid: string, aid?: string, testID?: string) => aid
    ? <Image source={{ uri: authedUrl(`${base}/${tid}/attachments/${aid}`) }} style={s.img} resizeMode="cover" testID={testID} />
    : <View style={[s.img, s.noImg]}><Text style={s.noTxt}>no photo</Text></View>;
  return (
    <View style={s.card} testID="fix-gallery">
      <View style={s.head}><Ionicons name="images-outline" size={18} color={Colors.primary} /><Text style={s.title}>Before / after · last 20 fixes</Text>{busy && <ActivityIndicator size="small" color={Colors.primary} />}</View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
        {d.stores.map((x) => (
          <TouchableOpacity key={x.store} style={[s.chip, x.store === d.store && s.chipOn]} onPress={() => load(x.store)} testID={`fix-gallery-store-${x.store.replace(/[^A-Za-z0-9]/g, '')}`}>
            <Text style={[s.chipTxt, x.store === d.store && s.chipTxtOn]}>{x.store} · {x.count}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
      {d.repeats.length > 0 && <Text style={s.repeats} testID="fix-gallery-repeats">Repeats: {d.repeats.map((r) => `${r.type} × ${r.count}`).join(' · ')}</Text>}
      {d.items.length === 0 ? <Text style={s.empty} testID="fix-gallery-empty">No finished tickets with before / after photos yet.</Text> : d.items.map((x) => (
        <TouchableOpacity key={x.ticket_id} style={s.item} onPress={() => router.push(`/tickets/${x.ticket_id}` as any)} testID={`fix-gallery-item-${x.ticket_id}`}>
          <Text style={s.itemHead} numberOfLines={1}>{x.ticket_id} · {x.type_name || x.title}</Text>
          <Text style={s.itemMeta}>{x.resolved_ddmm}{x.by ? ` · ${x.by}` : ''}{x.rating ? ` · ★ ${x.rating}` : ''}</Text>
          <View style={s.pair}>
            <View style={s.half}><Text style={[s.lbl, { color: '#B45309' }]}>BEFORE</Text>{pic(x.ticket_id, x.before, `fix-gallery-before-${x.ticket_id}`)}</View>
            <View style={s.half}><Text style={[s.lbl, { color: '#047857' }]}>AFTER</Text>{pic(x.ticket_id, x.after, `fix-gallery-after-${x.ticket_id}`)}</View>
          </View>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, marginHorizontal: 16, marginBottom: 16, borderWidth: 1, borderColor: '#F3E8EC' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 10 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  chip: { paddingVertical: 6, paddingHorizontal: 12, borderRadius: 999, backgroundColor: '#F3F4F6', marginRight: 6 },
  chipOn: { backgroundColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  chipTxtOn: { color: '#fff' },
  repeats: { fontSize: 12, fontWeight: '700', color: '#92400E', backgroundColor: '#FEF3C7', borderRadius: 8, padding: 8, marginBottom: 8 },
  empty: { fontSize: 13, color: Colors.textSecondary, paddingVertical: 6 },
  item: { borderTopWidth: 1, borderTopColor: '#F3F4F6', paddingVertical: 10 },
  itemHead: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  itemMeta: { fontSize: 11.5, color: Colors.textSecondary, marginBottom: 6 },
  pair: { flexDirection: 'row', gap: 8 },
  half: { flex: 1 },
  lbl: { fontSize: 10, fontWeight: '800', letterSpacing: 0.8, marginBottom: 3 },
  img: { width: '100%', height: 110, borderRadius: 8, backgroundColor: '#F3F4F6' },
  noImg: { alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderStyle: 'dashed', borderColor: '#E5E7EB' },
  noTxt: { fontSize: 11, color: Colors.textDisabled },
});
