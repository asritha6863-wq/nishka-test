/** Service Desk entry on the Tickets dashboard — only for support group members and the people who set up groups. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useT } from '../../i18n';
import { serviceDeskAPI, MemberState } from '../../services/serviceDeskApi';

const SUB: Record<MemberState, string> = {
  available: 'You are available for new tickets',
  away: 'You are away: new tickets skip you',
  on_leave: 'You are on leave today: new tickets skip you',
  inactive: '',
};

export function ServiceDeskEntry() {
  const router = useRouter();
  const { t } = useT();
  const [me, setMe] = useState<{ member: boolean; can_admin?: boolean; state?: MemberState } | null>(null);
  useEffect(() => { serviceDeskAPI.myAvailability().then(setMe).catch(() => setMe(null)); }, []);
  if (!me || (!me.member && !me.can_admin)) return null;
  const sub = me.member && me.state ? t(SUB[me.state]) : t('Support groups, first-reply times and saved replies');
  return (
    <TouchableOpacity style={s.entry} onPress={() => router.push('/tickets/service-desk' as any)} testID="service-desk-entry">
      <Ionicons name="people-circle-outline" size={22} color={Colors.primary} />
      <View style={{ flex: 1 }}>
        <Text style={s.title}>{t('Service desk')}</Text>
        <Text style={[s.sub, me.state === 'away' && { color: '#B45309', fontWeight: '700' }]}>{sub}</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  entry: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: '#E2E8F0', minHeight: 56 },
  title: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 12.5, color: Colors.textSecondary, marginTop: 2 },
});
