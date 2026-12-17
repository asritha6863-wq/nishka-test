// pt.614 — Training attendance report: a month's trainings for the planner, HR and admins — who attended, who missed (and where they
// were rebooked), the ratings — with Excel and PDF downloads for the records. pt.630 — a tap on a name opens that person's certificate.
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { DownloadOnly } from '../../components/DownloadOnly';
import { apiBase } from '../../components/assets/shared';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';

import { TopBar } from '../../components/ui/TopBar';
type Person = { employee_id: string; name: string; stars?: number | null; rebooked_to?: string | null; attended?: number; missed?: number };
type Training = { ticket_id: string; title?: string; day: string; time?: string; place?: string; trainer: string; trainer_id?: string; invited: number; attended: Person[]; absent: Person[]; rating?: number | null; answers: number };
type Data = { month: string; label: string; trainings: Training[]; totals: { trainings: number; attended: number; missed: number; rate: number | null }; people: Person[] };

const thisMonth = () => new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 7);   // UAE
const shift = (m: string, by: number) => new Date(Date.UTC(+m.slice(0, 4), +m.slice(5, 7) - 1 + by, 1)).toISOString().slice(0, 7);

export default function TrainingReportScreen() {
  const router = useRouter();
  const [month, setMonth] = useState(thisMonth());
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    api.get('/tickets/training/report', { params: { month } }).then((r) => live && setData(r.data))
      .catch((e) => live && setError(e?.response?.data?.detail || 'Could not load the attendance report'));
    return () => { live = false; };
  }, [month]);
  const go = (m: string) => { setData(null); setError(''); setMonth(m); };
  const file = (ext: string) => openAuthedUrl(`${apiBase()}/tickets/training/report.${ext}?month=${month}`);
  const cert = (ticket: string, eid: string) => openAuthedUrl(`${apiBase()}/tickets/${ticket}/training/certificates/${eid}.pdf`, true);
  const pill = (t: Training, eid: string, label: string, id: string) => (
    <TouchableOpacity key={id} style={s.cert} onPress={() => cert(t.ticket_id, eid)} testID={`training-report-cert-${t.ticket_id}-${id}`}>
      <Ionicons name="ribbon-outline" size={12} color="#92400E" />
      <Text style={s.certTxt}>{label}</Text>
    </TouchableOpacity>
  );
  const tile = (label: string, value: string | number, id: string) => (
    <View style={s.tile} testID={`training-report-${id}`}><Text style={s.tileValue}>{value}</Text><Text style={s.tileLabel}>{label}</Text></View>
  );

  return (
    <SafeAreaView style={s.safe} edges={['top']}>
      <TopBar compact title="Training attendance" />
      <ScrollView contentContainerStyle={s.body} testID="training-report">
        <View style={s.monthBar}>
          <TouchableOpacity onPress={() => go(shift(month, -1))} style={s.arrow} testID="training-report-prev"><Ionicons name="chevron-back" size={20} color={Colors.textPrimary} /></TouchableOpacity>
          <Text style={s.month} testID="training-report-month">{data?.label || month}</Text>
          <TouchableOpacity disabled={month >= thisMonth()} onPress={() => go(shift(month, 1))} style={[s.arrow, month >= thisMonth() && { opacity: 0.3 }]} testID="training-report-next">
            <Ionicons name="chevron-forward" size={20} color={Colors.textPrimary} />
          </TouchableOpacity>
        </View>
        {!data && !error && <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />}
        {!!error && <Text style={s.error} testID="training-report-error">{error}</Text>}
        {data && (
          <>
            <View style={s.tiles} testID="training-report-totals">
              {tile('Trainings', data.totals.trainings, 'count')}{tile('Attended', data.totals.attended, 'attended')}{tile('Missed', data.totals.missed, 'missed')}
              {tile('Attendance', data.totals.rate == null ? '—' : `${data.totals.rate}%`, 'rate')}
            </View>
            <DownloadOnly>
              <View style={s.files}>
                <TouchableOpacity style={s.fileBtn} onPress={() => file('xlsx')} testID="training-report-xlsx"><Ionicons name="grid-outline" size={16} color="#047857" /><Text style={[s.fileTxt, { color: '#047857' }]}>Excel</Text></TouchableOpacity>
                <TouchableOpacity style={s.fileBtn} onPress={() => file('pdf')} testID="training-report-pdf"><Ionicons name="document-text-outline" size={16} color="#B91C1C" /><Text style={[s.fileTxt, { color: '#B91C1C' }]}>PDF</Text></TouchableOpacity>
              </View>
            </DownloadOnly>
            {!data.trainings.length && <Text style={s.empty} testID="training-report-empty">No training with saved attendance in {data.label}.</Text>}
            {data.trainings.map((t) => (
              <TouchableOpacity key={t.ticket_id} style={s.card} onPress={() => router.push(`/tickets/${t.ticket_id}` as any)} testID={`training-report-item-${t.ticket_id}`}>
                <Text style={s.when}>{[t.day, t.time, t.place].filter(Boolean).join(' · ')}</Text>
                <Text style={s.cardTitle} numberOfLines={2}>{t.title}</Text>
                <Text style={s.meta}>Trainer: {t.trainer} · {t.ticket_id}{t.rating != null ? ` · ★ ${t.rating} (${t.answers})` : ''}</Text>
                <Text style={s.came} testID={`training-report-attended-${t.ticket_id}`}>Attended ({t.attended.length}{t.invited ? ` of ${t.invited}` : ''}) · tap a name for the certificate</Text>
                <View style={s.certs} testID={`training-report-certs-${t.ticket_id}`}>
                  {t.attended.filter((p) => p.employee_id !== t.trainer_id).map((p) => pill(t, p.employee_id, `${p.name}${p.stars ? ` ★${p.stars}` : ''}`, p.employee_id))}
                  {!!t.trainer_id && pill(t, t.trainer_id, `Trainer · ${t.trainer}`, 'trainer')}
                </View>
                {t.absent.length > 0 && (
                  <Text style={s.gone} testID={`training-report-missed-${t.ticket_id}`}>
                    Missed ({t.absent.length}): <Text style={s.names}>{t.absent.map((p) => `${p.name}${p.rebooked_to ? ` → ${p.rebooked_to}` : ' (not rebooked)'}`).join(' · ')}</Text>
                  </Text>
                )}
              </TouchableOpacity>
            ))}
            {data.people.length > 0 && <Text style={s.section}>By employee</Text>}
            {data.people.map((p) => (
              <View key={p.employee_id} style={s.person} testID={`training-report-person-${p.employee_id}`}>
                <Text style={s.personName} numberOfLines={1}>{p.name} <Text style={s.id}>#{p.employee_id}</Text></Text>
                <Text style={s.ok}>{p.attended} attended</Text>
                <Text style={[s.miss, !p.missed && { color: Colors.textSecondary }]}>{p.missed} missed</Text>
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  body: { padding: 16, paddingBottom: 40 },
  monthBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 6 },
  arrow: { padding: 8 },
  month: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  tiles: { flexDirection: 'row', gap: 8, marginTop: 12 },
  tile: { flex: 1, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingVertical: 10, alignItems: 'center' },
  tileValue: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  tileLabel: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  files: { flexDirection: 'row', gap: 8, marginTop: 10 },
  fileBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 999, paddingVertical: 9 },
  fileTxt: { fontSize: 13, fontWeight: '800' },
  card: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, marginTop: 10 },
  when: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  cardTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  came: { fontSize: 12.5, fontWeight: '800', color: '#065F46', lineHeight: 18, marginTop: 8 },
  gone: { fontSize: 12.5, fontWeight: '800', color: '#B45309', lineHeight: 18, marginTop: 4 },
  names: { fontWeight: '500', color: '#1E293B' },
  certs: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 },
  cert: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4 },
  certTxt: { fontSize: 11.5, fontWeight: '700', color: '#92400E' },
  section: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 18, marginBottom: 8 },
  person: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingVertical: 9, paddingHorizontal: 12, marginBottom: 5 },
  personName: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  id: { fontWeight: '500', color: Colors.textSecondary },
  ok: { fontSize: 12, fontWeight: '700', color: '#047857' },
  miss: { fontSize: 12, fontWeight: '700', color: '#B91C1C' },
  error: { fontSize: 13.5, fontWeight: '700', color: '#B91C1C', marginTop: 30, textAlign: 'center' },
  empty: { fontSize: 13.5, color: Colors.textSecondary, lineHeight: 20, marginTop: 24 },
});
