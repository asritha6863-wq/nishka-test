import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { useT } from '../../i18n';
import { LanguageSwitch } from '../LanguageSwitch';

const TONE: Record<string, string> = { bad: '#C62828', warn: '#B45309', info: Colors.primary };

/** Home: "My work today": what waits for me in every module (approvals, tasks, interviews, budgets...), one tap to act. */
/** tiles — the tile Home look (quiet border; no language switch here, Home shows it at the bottom). */
export function MyWorkCard({ flat, tiles }: { flat?: boolean; tiles?: boolean }) {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const { t } = useT();
  useFocusEffect(useCallback(() => { api.get('/my-work').then(r => setD(r.data)).catch(() => setD({ items: [] })); }, []));
  if (!d) return null;
  return (
    <View style={[s.card, flat && s.flat, tiles && s.tiles]} testID="my-work-card">
      <View style={s.head}>
        <Ionicons name="flash-outline" size={20} color={Colors.primary} />
        <Text style={s.title}>{t("My work today")}</Text>
        {d.items.length > 0 && <Text style={s.badge} testID="my-work-count">{d.items.length}</Text>}
        {!tiles && <LanguageSwitch />}
      </View>
      {d.items.length === 0 ? (
        <View style={s.clear}><Ionicons name="checkmark-circle" size={18} color="#2E7D32" /><Text style={s.clearTxt} testID="my-work-clear">{t("All clear. Nothing waits for you.")}</Text></View>
      ) : d.items.map((i: any) => (
        <TouchableOpacity key={i.key} style={s.row} onPress={() => router.push(i.path as any)} testID={`my-work-${i.key}`}>
          <Ionicons name={i.icon as any} size={18} color={TONE[i.tone] || Colors.primary} />
          <Text style={s.rowTxt} numberOfLines={2}>{t(i.label)}</Text>
          {i.count != null && <Text style={[s.n, { color: TONE[i.tone] || Colors.primary }]}>{i.count}</Text>}
          <Ionicons name="chevron-forward" size={16} color="#C9B8BE" />
        </TouchableOpacity>))}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 16, marginHorizontal: 16, marginBottom: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  flat: { marginHorizontal: 0, marginBottom: 0, borderWidth: 0, borderRadius: 0 },
  tiles: { marginHorizontal: 0, marginBottom: 0, borderColor: '#EADCDC' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.deepPlum },
  badge: { minWidth: 24, textAlign: 'center', color: '#fff', backgroundColor: Colors.primary, borderRadius: 12, paddingHorizontal: 7, paddingVertical: 2, fontWeight: '800', fontSize: 12, overflow: 'hidden' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 46, borderTopWidth: 1, borderTopColor: '#F8EEF1' },
  rowTxt: { flex: 1, fontSize: 14, color: Colors.deepPlum, fontWeight: '600' },
  n: { fontSize: 17, fontWeight: '800' },
  clear: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 40 }, clearTxt: { color: '#2E7D32', fontWeight: '700', fontSize: 13.5 },
});
