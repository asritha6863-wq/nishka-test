/** pt.606 — home header button for Nishka Chat with the unread count. */
import React, { useCallback, useState } from 'react';
import { TouchableOpacity, View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

export function ChatButton() {
  const [n, setN] = useState(0);
  const load = useCallback(() => { api.get('/chat/unread').then((r) => setN(r.data.total || 0)).catch(() => {}); }, []);
  useFocusEffect(useCallback(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]));
  return (
    <TouchableOpacity style={s.btn} onPress={() => router.push('/chat' as any)} testID="chat-home-btn">
      <Ionicons name="chatbubbles-outline" size={23} color={Colors.primaryDark} />
      {n > 0 && <View style={s.badge} testID="chat-home-unread"><Text style={s.badgeTxt}>{n > 99 ? '99+' : n}</Text></View>}
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  btn: { width: 44, height: 44, borderRadius: 22, backgroundColor: Colors.whisperWhite, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: Colors.border, marginRight: 8 },
  badge: { position: 'absolute', top: -2, right: -2, backgroundColor: Colors.primary, borderRadius: 10, minWidth: 18, height: 18, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4, borderWidth: 2, borderColor: Colors.white },
  badgeTxt: { color: Colors.white, fontSize: 9, fontWeight: 'bold' },
});
