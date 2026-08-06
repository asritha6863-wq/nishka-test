import React, { useState, useEffect } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';

const convColor = (rate: number | null) => {
  if (rate == null) return '#94A3B8';
  if (rate >= 60) return '#059669';
  if (rate >= 30) return '#D97706';
  return '#DC2626';
};

const uaeToday = () => {
  const d = new Date(Date.now() + 4 * 3600 * 1000);
  return d.toISOString().slice(0, 10);
};

// pt.108 — a staff member's OWN Attended → Billed → Conversion% for this month.
// Renders only when the person has floor activity (attended or billed) so it
// stays out of the way for head-office roles. No analytics permission needed.
export const MyConversionCard: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const router = useRouter();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    if (!user?.employee_id) return;
    const to = uaeToday();
    const from = `${to.slice(0, 7)}-01`;
    api.get(`/walk-ins/analytics/my-conversion?employee_id=${user.employee_id}&date_from=${from}&date_to=${to}`)
      .then((r) => setData(r.data)).catch(() => setData(null));
  }, [user?.employee_id]);

  if (!data || (!(data.attended_groups > 0) && !(data.bills > 0))) return null;

  const rate = data.conversion_rate;
  const coverageLow = !!data.coverage_low;
  return (
    <TouchableOpacity
      activeOpacity={0.85}
      onPress={() => router.push('/walk-ins')}
      style={{ marginHorizontal: 20, marginTop: 12, backgroundColor: '#fff', borderRadius: 16, padding: 16, borderWidth: 1, borderColor: '#F1F5F9', shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 8, shadowOffset: { width: 0, height: 2 } }}
      testID="my-conversion-card"
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 12 }}>
        <Ionicons name="trending-up" size={16} color="#7C3AED" />
        <Text style={{ fontSize: 13, fontWeight: '800', color: '#1A1A2E', marginLeft: 6 }}>My Conversion · This Month</Text>
        <View style={{ flex: 1 }} />
        <Ionicons name="chevron-forward" size={16} color="#CBD5E1" />
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-around', alignItems: 'center' }}>
        <View style={{ alignItems: 'center' }}>
          <Text style={{ fontSize: 24, fontWeight: '800', color: '#7C3AED' }} testID="mc-attended">{data.attended_groups}</Text>
          <Text style={{ fontSize: 10, color: '#94A3B8' }}>Attended</Text>
        </View>
        <Ionicons name="arrow-forward" size={18} color="#CBD5E1" />
        <View style={{ alignItems: 'center' }}>
          <Text style={{ fontSize: 24, fontWeight: '800', color: '#059669' }} testID="mc-billed">{data.bills}</Text>
          <Text style={{ fontSize: 10, color: '#94A3B8' }}>Billed</Text>
        </View>
        <View style={{ alignItems: 'center' }}>
          <Text style={{ fontSize: 24, fontWeight: '800', color: coverageLow ? '#94A3B8' : convColor(rate) }} testID="mc-conversion">{coverageLow || rate == null ? '—' : `${rate}%`}</Text>
          <Text style={{ fontSize: 10, color: '#94A3B8' }}>Conversion</Text>
        </View>
      </View>
      {coverageLow && (
        <Text style={{ fontSize: 10.5, color: '#94A3B8', textAlign: 'center', marginTop: 10, lineHeight: 15 }}>
          {data.attended_groups > 0
            ? 'Conversion % sharpens as your logger tags you on more walk-ins.'
            : 'Ask your logger to tag you on walk-ins so your conversion % appears.'}
        </Text>
      )}
    </TouchableOpacity>
  );
};

export default MyConversionCard;
