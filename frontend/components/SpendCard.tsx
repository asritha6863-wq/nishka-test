/**
 * pt.285 — Approved spend by category (this month) for Finance / Budget / Operations approvers, procurement and admins.
 * Hides itself on 403. Tap → /procurement/spend for the category → department → request drill-down.
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { DhText } from './Dirham';

export interface SpendCat { category_id: string; name: string; color: string; value: number; n: number; budget?: number | null; remaining?: number | null; pct?: number | null; over?: boolean; departments: { department: string; value: number; n: number }[] }
export interface Spend { month: string; scope?: { department: string | null; categories: string[] | null }; total: number; count: number; prev_total: number; prev_month: string; total_budget: number; budget_pct: number | null; over_count: number; in_approval: { value: number; n: number }; by_category: SpendCat[]; by_department: { department: string; value: number; n: number }[]; basis: string }

export const money = (n: number | null | undefined) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export const monthLabel = (m: string) => { const M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']; return `${M[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`; };

export function SpendCard() {
  const router = useRouter();
  const [data, setData] = useState<Spend | null>(null);
  const [state, setState] = useState<'loading' | 'ok' | 'hidden'>('loading');
  useEffect(() => {
    api.get('/procurement/spend', { timeout: 20000 }).then((r) => { setData(r.data); setState('ok'); }).catch(() => setState('hidden'));
  }, []);
  if (state === 'hidden') return null;
  if (state === 'loading' || !data) return <View style={styles.card} testID="spend-card-loading"><ActivityIndicator size="small" color={Colors.primary} /></View>;
  const top = data.by_category.slice(0, 4);
  const max = Math.max(...top.map((c) => Math.max(c.value, c.budget || 0)), 1);
  const delta = data.prev_total ? ((data.total - data.prev_total) / data.prev_total) * 100 : null;
  return (
    <TouchableOpacity style={styles.card} onPress={() => router.push('/procurement/spend')} activeOpacity={0.85} testID="spend-card">
      <View style={styles.head}>
        <View style={{ flex: 1 }}>
          <Text style={styles.eyebrow}>APPROVED SPEND · {monthLabel(data.month).toUpperCase()}{data.scope?.department ? ` · ${data.scope.department} DEPARTMENT` : ''}</Text>
          <DhText style={styles.total} testID="spend-card-total" text={money(data.total)} />
          <DhText style={styles.sub} testID="spend-card-sub" text={`${data.count} request${data.count === 1 ? '' : 's'}${data.total_budget > 0 ? ` · ${data.budget_pct}% of ${money(data.total_budget)} budget` : ''}${delta != null ? ` · ${delta > 0 ? '▲' : '▼'} ${Math.abs(delta).toFixed(0)}% vs ${monthLabel(data.prev_month)}` : ''}`} />
        </View>
        <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
      </View>
      {data.over_count > 0 && <View style={styles.overPill} testID="spend-card-over"><Ionicons name="warning" size={12} color="#B42318" /><Text style={styles.overTxt}>{data.over_count} categor{data.over_count > 1 ? 'ies' : 'y'} over budget</Text></View>}
      {!top.length ? <Text style={styles.empty} testID="spend-card-empty">Nothing approved yet this month — purchase and bill requests appear here after Finance's final approval.</Text> : top.map((c) => (
        <View key={c.category_id} style={styles.row} testID={`spend-card-cat-${c.category_id}`}>
          <View style={[styles.dot, { backgroundColor: c.color }]} />
          <View style={{ flex: 1 }}>
            <View style={styles.rowTop}><Text style={styles.name} numberOfLines={1}>{c.name}</Text><View style={{ flexDirection: 'row', alignItems: 'baseline' }}><DhText style={[styles.val, c.over && { color: '#B42318' }]} text={money(c.value)} />{c.budget ? <Text style={styles.ofBudget}> / {money(c.budget).replace('AED ', '')}</Text> : null}</View></View>
            <View style={styles.track}>
              {!!c.budget && <View style={[styles.budgetBar, { width: `${Math.max(3, (c.budget / max) * 100)}%` }]} />}
              <View style={[styles.bar, { width: `${Math.max(3, (c.value / max) * 100)}%`, backgroundColor: c.over ? '#B42318' : c.color }]} />
            </View>
          </View>
        </View>
      ))}
      {data.in_approval?.n > 0 && <DhText style={styles.foot} testID="spend-card-in-approval" text={`${money(data.in_approval.value)} in ${data.in_approval.n} request${data.in_approval.n === 1 ? '' : 's'} still in the approval chain`} />}
      {!!data.scope?.department && <Text style={styles.scopeHint} testID="spend-card-scope">Showing {data.scope.department} department spend{data.scope.categories?.length ? ` and the ${data.scope.categories.length === 1 ? 'budget' : 'budgets'} you look after` : ''} — company-wide figures are for Finance.</Text>}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  eyebrow: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 0.8 },
  total: { fontSize: 22, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'], marginTop: 2 },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  overPill: { alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEE4E2', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  overTxt: { fontSize: 11, fontWeight: '800', color: '#B42318' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  rowTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  name: { flex: 1, fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  val: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  ofBudget: { fontSize: 10.5, fontWeight: '600', color: Colors.textSecondary },
  track: { height: 5, borderRadius: 3, backgroundColor: '#F1E5E8', marginTop: 4, overflow: 'hidden', position: 'relative' },
  budgetBar: { position: 'absolute', left: 0, top: 0, bottom: 0, borderRadius: 3, backgroundColor: '#E3D3D8' },
  bar: { position: 'absolute', left: 0, top: 0, bottom: 0, borderRadius: 3 },
  empty: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  foot: { fontSize: 11, color: '#B45309', marginTop: 2 },
  scopeHint: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 2, fontStyle: 'italic' },
});
