// pt.488 — Monthly upload checklist: sales files · daily stock · scheme Installment Report · targets — fresh / stale / missing / wrong file.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const TONE: Record<string, { bg: string; fg: string; label: string; icon: any }> = {
  ok: { bg: '#DCFCE7', fg: '#166534', label: 'Fresh', icon: 'checkmark-circle' },
  stale: { bg: '#FEF3C7', fg: '#92400E', label: 'Stale', icon: 'time' },
  partial: { bg: '#FEF3C7', fg: '#92400E', label: 'Incomplete', icon: 'alert-circle' },
  missing: { bg: '#FEE2E2', fg: '#991B1B', label: 'Missing', icon: 'close-circle' },
  wrong: { bg: '#FEE2E2', fg: '#991B1B', label: 'Wrong file', icon: 'warning' },
  not_due: { bg: '#F3F4F6', fg: '#6B7280', label: 'Not due', icon: 'ellipse-outline' },
};
const ICON: Record<string, any> = { sales: 'receipt-outline', stock: 'cube-outline', scheme: 'people-outline', targets: 'flag-outline' };

const Pill: React.FC<{ status: string; testID?: string }> = ({ status, testID }) => {
  const t = TONE[status] || TONE.ok;
  return (
    <View style={[s.pill, { backgroundColor: t.bg }]} testID={testID}>
      <Ionicons name={t.icon} size={11} color={t.fg} />
      <Text style={[s.pillText, { color: t.fg }]}>{t.label}</Text>
    </View>
  );
};

export const UploadChecklistCard: React.FC<{ employeeId: string; year: number; month: number }> = ({ employeeId, year, month }) => {
  const [ym, setYm] = useState({ y: year, m: month });
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  const reqSeq = useRef(0);

  useEffect(() => { setYm({ y: year, m: month }); }, [year, month]);
  const load = useCallback(() => {
    if (!employeeId) return;
    const seq = ++reqSeq.current;
    setLoading(true);
    setData(null);
    api.get('/upload-checklist', { params: { employee_id: employeeId, year: ym.y, month: ym.m }, timeout: 90000 })
      .then((r) => { if (seq === reqSeq.current) setData(r.data); })
      .catch(() => { if (seq === reqSeq.current) setData(null); })
      .finally(() => { if (seq === reqSeq.current) setLoading(false); });
  }, [employeeId, ym.y, ym.m]);
  useEffect(() => { load(); }, [load]);

  const shift = (d: number) => setYm(({ y, m }) => { const t = y * 12 + (m - 1) + d; return { y: Math.floor(t / 12), m: (t % 12) + 1 }; });
  const items: any[] = data?.items || [];
  const need = items.filter((i) => !['ok', 'not_due'].includes(i.status)).length;

  return (
    <View style={s.card} testID="upload-checklist">
      <View style={s.head}>
        <Ionicons name="checkbox-outline" size={16} color="#36121B" />
        <Text style={s.title}>Upload checklist</Text>
        <TouchableOpacity onPress={() => shift(-1)} style={s.nav} testID="upload-checklist-prev"><Ionicons name="chevron-back" size={16} color="#36121B" /></TouchableOpacity>
        <Text style={s.month} testID="upload-checklist-month">{MONTHS[ym.m - 1]} {ym.y}</Text>
        <TouchableOpacity onPress={() => shift(1)} style={s.nav} testID="upload-checklist-next"><Ionicons name="chevron-forward" size={16} color="#36121B" /></TouchableOpacity>
      </View>
      {loading ? <ActivityIndicator style={{ marginVertical: 12 }} color="#36121B" testID="upload-checklist-loading" /> : !data ? (
        <Text style={s.detail} testID="upload-checklist-error">Could not load the checklist — pull to refresh or try again.</Text>
      ) : (
        <>
          <Text style={[s.summary, { color: need ? '#991B1B' : '#166534' }]} testID="upload-checklist-summary">
            {need ? `${need} of ${items.length} need attention` : 'Everything is fresh for this month'}
          </Text>
          {items.map((it) => (
            <View key={it.key}>
              <TouchableOpacity style={s.row} onPress={() => setOpen(open === it.key ? null : it.key)} testID={`upload-checklist-${it.key}`}>
                <Ionicons name={ICON[it.key] || 'document-outline'} size={16} color="#6B7280" />
                <View style={{ flex: 1 }}>
                  <Text style={s.label}>{it.label}</Text>
                  <Text style={s.detail} numberOfLines={open === it.key ? undefined : 2}>{it.detail}</Text>
                </View>
                <Pill status={it.status} testID={`upload-checklist-${it.key}-status`} />
                {(it.rows || []).length > 0 && <Ionicons name={open === it.key ? 'chevron-up' : 'chevron-down'} size={14} color="#9CA3AF" />}
              </TouchableOpacity>
              {open === it.key && (it.rows || []).map((r: any) => (
                <View key={r.name} style={s.sub} testID={`upload-checklist-${it.key}-${String(r.name).replace(/\s+/g, '-').toLowerCase()}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.subName}>{r.name}</Text>
                    <Text style={s.subDetail}>{r.detail}</Text>
                  </View>
                  <Pill status={r.status} />
                </View>
              ))}
            </View>
          ))}
        </>
      )}
    </View>
  );
};

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 14, marginBottom: 14, borderWidth: 1, borderColor: '#F3E8EA' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { flex: 1, fontSize: 15, fontWeight: '800', color: '#36121B' },
  nav: { padding: 4 },
  month: { fontSize: 12, fontWeight: '700', color: '#36121B', minWidth: 64, textAlign: 'center' },
  summary: { fontSize: 12, fontWeight: '700', marginTop: 4, marginBottom: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  label: { fontSize: 13, fontWeight: '700', color: '#111827' },
  detail: { fontSize: 11.5, color: '#6B7280', marginTop: 1 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 3, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  pillText: { fontSize: 10.5, fontWeight: '800' },
  sub: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, paddingLeft: 26, borderTopWidth: 1, borderTopColor: '#FAFAFA' },
  subName: { fontSize: 12, fontWeight: '700', color: '#374151' },
  subDetail: { fontSize: 11, color: '#6B7280' },
});

export default UploadChecklistCard;
