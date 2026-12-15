import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { useT } from '../../i18n';

const nice = (v: any) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 0, maximumFractionDigits: 0 });

/** Home: a Department Head sees the budget of their department(s): budget, spent, committed, in approval, available.
 *  Accounts staff get a shortcut to Journal entry. Hidden for everybody else. */
export function DeptBudgetCard({ flat }: { flat?: boolean }) {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const { t } = useT();
  useFocusEffect(useCallback(() => { api.get('/ic/my-budget').then(r => setD(r.data)).catch(() => setD(null)); }, []));
  if (!d || (!d.is_head && !d.is_accountant)) return null;
  return (
    <View style={[s.card, flat && s.flat]} testID="dept-budget-card">
      {d.is_head && (<>
        <View style={s.head}>
          <Ionicons name="wallet-outline" size={20} color={Colors.primary} />
          <Text style={s.title}>{t('My department budget')}{d.fy ? ` · ${d.fy.name}` : ''}</Text>
          <TouchableOpacity onPress={() => router.push('/ic/budget' as any)} testID="dept-budget-open"><Text style={s.link}>{t("Details →")}</Text></TouchableOpacity>
        </View>
        {d.state && d.state !== 'approved' && <Text style={s.warn}>{t(d.note || 'The budget is not approved yet.')}</Text>}
        {d.departments.map((x: any) => {
          const used = x.pct_used ?? 0;
          const col = x.flag === 'over' || x.flag === 'no_budget' ? '#C62828' : x.flag === 'warn' ? '#B45309' : '#2E7D32';
          return (
            <View key={x.department} style={s.dept} testID={`dept-budget-${x.department}`}>
              <View style={s.row}>
                <Text style={s.dName}>{x.department}</Text>
                <Text style={[s.avail, { color: col }]} testID={`dept-budget-${x.department}-available`}>
                  {Number(x.budget) ? t('AED {n} available', { n: nice(x.remaining) }) : t('No budget this year')}
                </Text>
              </View>
              <View style={s.bar}><View style={[s.fill, { width: `${Math.min(100, used)}%`, backgroundColor: col }]} /></View>
              <View style={s.figs}>
                {([['Budget', x.budget], ['Spent', x.actual ?? x.spent], ['Committed', x.committed], ['In approval', x.in_approval]] as const).map(([k, v]) => (
                  <View key={k} style={s.fig}><Text style={s.figV}>{nice(v)}</Text><Text style={s.figL}>{t(k)}</Text></View>))}
              </View>
              {Number(x.over_by) > 0 && <Text style={[s.warn, { color: '#C62828' }]}>{t("Over by AED {n}. New purchases need the Chairman's approval.", { n: nice(x.over_by) })}</Text>}
            </View>);
        })}
      </>)}
      {d.is_accountant && (
        <TouchableOpacity style={s.jv} onPress={() => router.push('/ic/books/journal' as any)} testID="dept-budget-journal">
          <Ionicons name="create-outline" size={18} color={Colors.primary} />
          <Text style={s.jvTxt}>{t("Accounts: journal entry, ledgers and reports")}</Text>
          <Ionicons name="arrow-forward" size={16} color={Colors.primary} />
        </TouchableOpacity>)}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 16, marginHorizontal: 16, marginBottom: 12, borderWidth: 1, borderColor: '#F0E4E7' },
  flat: { marginHorizontal: 0, marginBottom: 0, borderWidth: 0, borderRadius: 0 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.deepPlum },
  link: { color: Colors.primary, fontWeight: '700', fontSize: 13, paddingVertical: 10 },
  dept: { paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F8EEF1' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  dName: { flex: 1, fontSize: 14, fontWeight: '800', color: Colors.deepPlum }, avail: { fontSize: 14, fontWeight: '800' },
  bar: { height: 8, backgroundColor: '#F1E6E9', borderRadius: 4, marginTop: 8, overflow: 'hidden' }, fill: { height: 8, borderRadius: 4 },
  figs: { flexDirection: 'row', gap: 6, marginTop: 8 }, fig: { flex: 1, backgroundColor: '#FBF6F7', borderRadius: 8, paddingVertical: 6, alignItems: 'center' },
  figV: { fontSize: 14, fontWeight: '800', color: Colors.deepPlum }, figL: { fontSize: 12, color: '#7A6A70' },
  warn: { fontSize: 12, color: '#B45309', marginTop: 6, fontWeight: '700' },
  jv: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 10, backgroundColor: '#FDF2F5' },
  jvTxt: { flex: 1, color: Colors.primary, fontWeight: '800', fontSize: 13.5 },
});
