/** pt.609 — the pinned message at the top of a chat (one per chat): tap to read it in full; the people who may pin can unpin. */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

export interface Pin { message_id: string; text: string; sender_name: string; by_name: string; at: string }

export function PinnedBar({ pin, canUnpin, onUnpin }: { pin: Pin; canUnpin: boolean; onUnpin: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <TouchableOpacity style={s.bar} activeOpacity={0.8} onPress={() => setOpen((v) => !v)} testID="chat-pinned-bar">
      <Ionicons name="pin" size={16} color="#B45309" style={{ marginTop: 2 }} />
      <View style={{ flex: 1 }}>
        <Text style={s.head} numberOfLines={1}>Pinned · {pin.sender_name}</Text>
        <Text style={s.text} numberOfLines={open ? undefined : 1} testID="chat-pinned-text">{pin.text}</Text>
        {open && <Text style={s.by} testID="chat-pinned-by">Pinned by {pin.by_name}</Text>}
      </View>
      {canUnpin && (
        <TouchableOpacity onPress={onUnpin} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="chat-unpin-btn">
          <Ionicons name="close" size={18} color={Colors.textSecondary} />
        </TouchableOpacity>
      )}
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  bar: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingHorizontal: 12, paddingVertical: 8, backgroundColor: '#FFFBEB', borderBottomWidth: 1, borderBottomColor: '#FDE68A' },
  head: { fontSize: 11, fontWeight: '800', color: '#B45309' },
  text: { fontSize: 13.5, color: Colors.textPrimary, lineHeight: 19 },
  by: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
});
