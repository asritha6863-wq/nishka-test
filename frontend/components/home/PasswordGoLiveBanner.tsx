/** pt.322 — "Set your own password" banner for staff still on their date-of-birth password, from N days before the go-live date. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';

export function PasswordGoLiveBanner({ employeeId }: { employeeId?: string }) {
  const router = useRouter();
  const [nudge, setNudge] = useState<any>(null);
  useEffect(() => {
    if (!employeeId) return;
    api.get('/auth/password-nudge').then((r) => setNudge(r.data)).catch(() => setNudge(null));
  }, [employeeId]);
  if (!nudge?.show) return null;
  const urgent = (nudge.days_left ?? 0) <= 2;
  return (
    <TouchableOpacity style={[styles.wrap, urgent && styles.urgent]} onPress={() => router.push('/change-password')} activeOpacity={0.85} testID="password-golive-banner" data-testid="password-golive-banner">
      <Ionicons name={urgent ? 'alert-circle' : 'key'} size={26} color={urgent ? '#B91C1C' : '#92400E'} />
      <View style={{ flex: 1 }}>
        <Text style={[styles.title, urgent && { color: '#B91C1C' }]} testID="password-golive-title">{nudge.title}</Text>
        <Text style={styles.msg}>{nudge.message}</Text>
        <Text style={[styles.cta, urgent && { color: '#B91C1C' }]}>Change password ›</Text>
      </View>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', gap: 12, alignItems: 'flex-start', marginHorizontal: 16, marginBottom: 16, padding: 14, borderRadius: 16, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D' },
  urgent: { backgroundColor: '#FEE2E2', borderColor: '#FCA5A5' },
  title: { fontSize: 14, fontWeight: '800', color: '#92400E' },
  msg: { fontSize: 12.5, color: '#78350F', marginTop: 3, lineHeight: 18 },
  cta: { fontSize: 12.5, fontWeight: '800', color: '#92400E', marginTop: 6 },
});
