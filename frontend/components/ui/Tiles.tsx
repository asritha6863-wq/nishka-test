/** White tiles with a line icon on a pink square and a short label, 3 per row on phones and 6 on wide screens. */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, LayoutChangeEvent } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import UI from '../../constants/ui';

export type TileItem = { key: string; label: string; icon: string; onPress: () => void; badge?: number; testID?: string };

const GAP = 10;

export function TileGrid({ items, testID }: { items: TileItem[]; testID?: string }) {
  const [w, setW] = useState(0);
  const cols = w >= 640 ? 6 : w >= 420 ? 3 : 3;
  const size = w ? Math.floor((w - GAP * (cols - 1)) / cols) : 0;
  return (
    <View style={s.grid} onLayout={(e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width)} testID={testID}>
      {!!size && items.map((it) => (
        <TouchableOpacity key={it.key} style={[s.tile, { width: size, minHeight: Math.max(104, Math.min(size, 136)) }]} onPress={it.onPress}
          activeOpacity={0.8} testID={it.testID || `tile-${it.key}`} accessibilityRole="button" accessibilityLabel={it.label}>
          <View style={s.iconBox}><Ionicons name={it.icon as any} size={26} color={UI.gold} /></View>
          <Text style={s.label} numberOfLines={2}>{it.label}</Text>
          {!!it.badge && it.badge > 0 && (
            <View style={s.badge} testID={`tile-badge-${it.key}`}><Text style={s.badgeTxt}>{it.badge > 99 ? '99+' : it.badge}</Text></View>
          )}
        </TouchableOpacity>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: GAP, width: '100%' },
  iconBox: { width: 52, height: 52, borderRadius: 14, backgroundColor: UI.iconBox, alignItems: 'center', justifyContent: 'center' },
  tile: { backgroundColor: UI.tile, borderRadius: 16, borderWidth: 1, borderColor: UI.tileBorder, shadowColor: '#C04365', shadowOpacity: 0.07, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 6, paddingVertical: 14, gap: 10 },
  label: { color: UI.ink, fontSize: 14.5, fontWeight: '600', textAlign: 'center' },
  badge: { position: 'absolute', top: 8, right: 8, minWidth: 22, height: 20, paddingHorizontal: 6, borderRadius: 10, backgroundColor: UI.accent, alignItems: 'center', justifyContent: 'center' },
  badgeTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
});
