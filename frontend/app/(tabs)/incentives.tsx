import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { useRouter } from 'expo-router';

const MONTH_NAMES = ['','January','February','March','April','May','June','July','August','September','October','November','December'];
const formatNum = (n: number) => Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });

interface IncentiveSummary {
  employee_id: string;
  total_schemes_enrolled: number;
  schemes_by_status: Record<string, number>;
  schemes_by_type: Record<string, number>;
  total_first_installments: number;
  gross_incentive_earned: number;
  pending_amount: number;
  eligible_amount: number;
  negative_deductions: number;
  net_payable: number;
  total_paid: number;
  balance_to_pay: number;
}

/* ── PERSONAL PERFORMANCE — moved here from the Sales tab so regular employees
   only see their own numbers, never company-wide turnover. */
function MyTargetProgressRow({label, actual, target, pct}:{label:string;actual:number;target:number;pct:number}) {
  const tone = pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
  const fillPct = Math.min(Math.max(pct, 0), 100);
  return (
    <View style={{gap:3}}>
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
        <Text style={{fontSize:11,fontWeight:'700',color:Colors.textPrimary,textTransform:'uppercase',letterSpacing:0.3}}>{label}</Text>
        <Text style={{fontSize:13,fontWeight:'800',color:tone}}>{Math.round(pct)}%</Text>
      </View>
      <View style={{height:6,backgroundColor:'#F3F4F6',borderRadius:3,overflow:'hidden'}}>
        <View style={{height:6,borderRadius:3,width:`${fillPct}%`,backgroundColor:tone}} />
      </View>
      <Text style={{fontSize:11,color:Colors.textPrimary,fontWeight:'600'}}>
        AED {formatNum(actual)} <Text style={{color:Colors.textSecondary,fontWeight:'500'}}>of AED {formatNum(target)}</Text>
      </Text>
    </View>
  );
}

function MyIncentiveForecast({my, avgBill}:{my:any;avgBill:number}) {
  const next = my.next_slab || {};
  const nextLo = next.min_achievement ?? 0;
  const nextHi = next.max_achievement;
  const nextRate = next.gold_per_gm ?? next.gold_fills_per_gm ?? 0;
  const currRate = my.incentive?.slab_applied?.gold_per_gm ?? my.incentive?.slab_applied?.gold_fills_per_gm ?? 0;
  const uplift = Math.max(0, nextRate - currRate);
  const basis = my.forecast_basis === 'gp' ? 'GP' : 'sales';
  const needAmt = basis === 'GP' ? (my.gp_needed_for_next_slab || 0) : (my.sales_needed_for_next_slab || 0);
  const billsEst = (avgBill > 0 && my.sales_needed_for_next_slab > 0)
    ? Math.max(1, Math.ceil((my.sales_needed_for_next_slab || 0) / avgBill))
    : 0;
  return (
    <View style={personalStyles.forecastBlock} data-testid="my-forecast-block">
      <View style={personalStyles.forecastHeader}>
        <Ionicons name="rocket" size={14} color="#92400E" />
        <Text style={personalStyles.forecastTitle}>Next Slab Unlock</Text>
        <Text style={personalStyles.forecastSlabPill}>
          {nextHi == null ? `${nextLo}%+` : `${nextLo}%–${nextHi}%`}
        </Text>
      </View>
      <Text style={personalStyles.forecastHeadline}>
        AED {formatNum(needAmt)} more in {basis}
      </Text>
      <Text style={personalStyles.forecastSubline}>
        to unlock {nextRate} AED/gm gold
        {uplift > 0 ? ` (+${uplift.toFixed(2)} from your current ${currRate})` : ''}
      </Text>
      {billsEst > 0 && (
        <Text style={personalStyles.forecastHint}>
          ~{billsEst} more {billsEst === 1 ? 'bill' : 'bills'} at your average AED {formatNum(avgBill)}/bill.
        </Text>
      )}
    </View>
  );
}

function MyPerformanceCard({my, month, specialDuty, history}:{my:any;month:number;specialDuty?:any;history?:any[]}) {
  const avgBill = (my.total_sales && my.total_bills) ? (my.total_sales / my.total_bills) : 0;
  const showForecast = my.next_slab && (() => {
    const nr = my.next_slab.gold_per_gm ?? my.next_slab.gold_fills_per_gm ?? 0;
    const cr = my.incentive?.slab_applied?.gold_per_gm ?? my.incentive?.slab_applied?.gold_fills_per_gm ?? 0;
    return nr > cr;
  })();
  return (
    <View style={personalStyles.card} data-testid="my-performance">
      <View style={personalStyles.cardHeader}>
        <View style={{flex:1}}>
          <Text style={personalStyles.cardTitle}>{MONTH_NAMES[my.target_month || month]} Performance</Text>
          <Text style={personalStyles.cardSubtitle}>{my.sales_person}</Text>
        </View>
        {typeof my.rank === 'number' && (
          <View style={personalStyles.rankPill}>
            <Text style={personalStyles.rankNum}>#{my.rank}</Text>
          </View>
        )}
      </View>

      {/* 3-month incentive trend — only render when we have ≥ 2 months of
          history with non-zero payouts. Each bar stacks green (direct take)
          on top of amber (special duty AED). */}
      {history && history.length >= 2 && history.some(m => (m.total_payout || 0) > 0) && (
        <TrendMiniChart months={history} />
      )}

      {/* Mini metrics — sales/profit/weight/bills */}
      <View style={personalStyles.miniRow}>
        <View style={personalStyles.mini}><Text style={personalStyles.miniLbl}>My Sales</Text><Text style={[personalStyles.miniVal,{color:Colors.primary}]}>AED {formatNum(my.total_sales)}</Text></View>
        <View style={personalStyles.mini}><Text style={personalStyles.miniLbl}>My GP</Text><Text style={[personalStyles.miniVal,{color:'#2d6a4f'}]}>AED {formatNum(my.total_profit)}</Text></View>
        <View style={personalStyles.mini}><Text style={personalStyles.miniLbl}>Weight</Text><Text style={[personalStyles.miniVal,{color:'#D4A017'}]}>{(my.total_gross_wt||0).toFixed(1)} gm</Text></View>
        <View style={personalStyles.mini}><Text style={personalStyles.miniLbl}>Bills</Text><Text style={[personalStyles.miniVal,{color:'#374151'}]}>{my.total_bills||0}</Text></View>
      </View>

      {/* Target progress */}
      {((my.gp_target_amount || 0) > 0 || (my.target_amount || 0) > 0) ? (
        <View style={personalStyles.targetBlock} data-testid="my-target-block">
          <Text style={personalStyles.targetBlockTitle}>{MONTH_NAMES[my.target_month || month]} Target</Text>
          {(my.gp_target_amount || 0) > 0 && (
            <MyTargetProgressRow label="GP" actual={my.total_profit||0} target={my.gp_target_amount||0} pct={my.gp_achievement_pct||0} />
          )}
          {(my.target_amount || 0) > 0 && (
            <MyTargetProgressRow label="Sales" actual={my.total_sales||0} target={my.target_amount||0} pct={my.achievement_pct||0} />
          )}
        </View>
      ) : (
        <View style={personalStyles.targetEmpty} data-testid="my-target-empty">
          <Text style={personalStyles.targetEmptyText}>
            No target set for {MONTH_NAMES[my.target_month || month]} yet. Ask your director to set your GP target.
          </Text>
        </View>
      )}

      {/* Monthly incentive earned — under the 08/05/2026 policy this card
          surfaces eligibility, slab tier, per-stream breakdown, and the
          75% Direct vs 25% Common Pool split. */}
      {my.incentive && (
        <View style={[personalStyles.incentiveBlock, my.incentive.eligible === false && personalStyles.incentiveBlockMuted]} data-testid="my-monthly-incentive-block">
          <View style={personalStyles.incentiveHeader}>
            <Text style={personalStyles.incentiveTitle}>
              {my.incentive.eligible === false ? 'Incentive (Not eligible)' : "This Month's Incentive"}
            </Text>
            <Text style={[personalStyles.incentiveTotal, my.incentive.eligible === false && {color:'#92400E'}]}>
              AED {formatNum(my.incentive.total_incentive || 0)}
            </Text>
          </View>

          {my.incentive.eligible === false ? (
            <Text style={personalStyles.eligibilityHint}>
              Reach {my.incentive.min_eligibility_pct}% of your GP target to start earning. You're at {my.gp_achievement_pct || 0}% right now.
            </Text>
          ) : (
            <>
              <View style={personalStyles.incentiveSlabRow}>
                <Text style={personalStyles.incentiveSlabLabel}>Slab</Text>
                <Text style={personalStyles.incentiveSlabValue}>
                  {(() => {
                    const slab = my.incentive.slab_applied || {};
                    const lo = slab.min_achievement ?? 0;
                    const hi = slab.max_achievement;
                    return hi == null ? `${lo}%+` : `${lo}%–${hi}%`;
                  })()}
                </Text>
                {my.incentive.slab_applied?.description && (
                  <Text style={personalStyles.incentiveSlabHint}>
                    · {my.incentive.slab_applied.description}
                  </Text>
                )}
              </View>

              {/* Per-stream breakdown — show only the streams that paid out */}
              <View style={personalStyles.incentiveBreak}>
                {(my.incentive.gold_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Gold: AED {formatNum(my.incentive.gold_incentive)}</Text>}
                {(my.incentive.diamond_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Diamond: AED {formatNum(my.incentive.diamond_incentive)}</Text>}
                {(my.incentive.precious_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Precious: AED {formatNum(my.incentive.precious_incentive)}</Text>}
                {(my.incentive.uncut_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Uncut: AED {formatNum(my.incentive.uncut_incentive)}</Text>}
                {(my.incentive.pieces_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Pieces: AED {formatNum(my.incentive.pieces_incentive)}</Text>}
                {(my.incentive.bills_incentive || 0) > 0 && <Text style={personalStyles.incentiveBreakItem}>Bills: AED {formatNum(my.incentive.bills_incentive)}</Text>}
              </View>
              {/* GROSS / POOL / DIRECT split is intentionally hidden from the
                  employee view (12/05/2026). They see only their direct 75%
                  take. The pool contribution is tracked internally for the
                  Common Pool report and never surfaced here. */}
            </>
          )}

          {/* Special-duty compensation — additive to the sales incentive. */}
          {specialDuty && (specialDuty.days || 0) > 0 && (
            <View style={personalStyles.specialDutyRow} data-testid="my-special-duty">
              <Ionicons name="briefcase-outline" size={13} color="#1E3A8A" />
              <Text style={personalStyles.specialDutyText}>
                Special Duty · {specialDuty.days} {specialDuty.days === 1 ? 'day' : 'days'} × AED {specialDuty.aed_per_day} = <Text style={personalStyles.specialDutyAmount}>AED {formatNum(specialDuty.total_aed)}</Text>
              </Text>
            </View>
          )}
        </View>
      )}

      {/* Forecast nudge */}
      {showForecast && <MyIncentiveForecast my={my} avgBill={avgBill} />}
    </View>
  );
}

function TargetProgressRow({label, actual, target, pct}:{label:string; actual:number; target:number; pct:number}) {
  // Achievement tone — same thresholds used elsewhere on the dashboard.
  const tone = pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
  const fillPct = Math.min(Math.max(pct, 0), 100);
  return (
    <View style={{gap:3}}>
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
        <Text style={{fontSize:11,fontWeight:'700',color:Colors.textPrimary,textTransform:'uppercase',letterSpacing:0.3}}>{label}</Text>
        <Text style={{fontSize:13,fontWeight:'800',color:tone}}>{Math.round(pct)}%</Text>
      </View>
      <View style={{height:6,backgroundColor:'#F3F4F6',borderRadius:3,overflow:'hidden'}}>
        <View style={{height:6,borderRadius:3,width:`${fillPct}%`,backgroundColor:tone}} />
      </View>
      <Text style={{fontSize:11,color:Colors.textPrimary,fontWeight:'600'}}>
        AED {formatNum(actual)} <Text style={{color:Colors.textSecondary,fontWeight:'500'}}>of AED {formatNum(target)}</Text>
      </Text>
    </View>
  );
}

/**
 * TrendMiniChart — 3-month stacked-bar view of the salesperson's monthly
 * payout. Green stack = Direct take (75%), amber stack = Special Duty AED.
 * Bars share a common y-scale so the trajectory is honest. Empty/zero
 * months still render an outlined empty bar so the timeline stays
 * complete.
 */
function TrendMiniChart({months}:{months:any[]}) {
  // Reverse so left-to-right is oldest → newest (months[] comes newest first).
  const ordered = [...months].reverse();
  const max = ordered.reduce((m, x) => Math.max(m, (x.total_payout || 0)), 0) || 1;
  return (
    <View style={personalStyles.trendBlock} data-testid="my-trend-chart">
      <View style={personalStyles.trendHeader}>
        <Text style={personalStyles.trendTitle}>3-month payout trend</Text>
        <View style={personalStyles.trendLegend}>
          <View style={[personalStyles.trendDot, {backgroundColor:'#16A34A'}]} />
          <Text style={personalStyles.trendLegendText}>Direct</Text>
          <View style={[personalStyles.trendDot, {backgroundColor:'#F59E0B', marginLeft:8}]} />
          <Text style={personalStyles.trendLegendText}>Special</Text>
        </View>
      </View>
      <View style={personalStyles.trendBars}>
        {ordered.map((m, i) => {
          const direct = m.direct_to_staff || 0;
          const sd = m.special_duty_aed || 0;
          const total = direct + sd;
          const heightPct = (total / max) * 100;
          const directShare = total > 0 ? (direct / total) * 100 : 0;
          return (
            <View key={`${m.year}-${m.month}-${i}`} style={personalStyles.trendBarCol}>
              <View style={personalStyles.trendBarTrack}>
                <View style={[personalStyles.trendBarOuter, {height: `${Math.max(heightPct, total > 0 ? 6 : 0)}%`}]}>
                  <View style={[personalStyles.trendBarFillSD, {height: `${100 - directShare}%`}]} />
                  <View style={[personalStyles.trendBarFillDirect, {height: `${directShare}%`}]} />
                </View>
              </View>
              <Text style={personalStyles.trendBarLabel}>{MONTH_NAMES[m.month].slice(0,3)}</Text>
              <Text style={personalStyles.trendBarValue}>{total > 0 ? `AED ${formatNum(total)}` : '—'}</Text>
            </View>
          );
        })}
      </View>
    </View>
  );
}

function MyBillsTimeline({data}:{data:any}) {
  const router = useRouter();
  const bills = (data?.bills || []) as any[];
  if (!data || bills.length === 0) return null;

  // Best & Worst — exclude RETURN rows since their GP% is not directly
  // comparable. If only one non-return bill exists, hide the highlights.
  const nonReturns = bills.filter(b => !b.is_return);
  const best = nonReturns.length >= 2
    ? nonReturns.reduce((a, b) => (b.gp_pct > a.gp_pct ? b : a))
    : null;
  const worst = nonReturns.length >= 2
    ? nonReturns.reduce((a, b) => (b.gp_pct < a.gp_pct ? b : a))
    : null;
  const showHighlights = best && worst && best.invoice_no !== worst.invoice_no;

  // Format date as DD/MM (matches the global DD/MM/YYYY convention).
  const fmtDate = (iso: string) => {
    if (!iso) return '';
    const parts = iso.split('-');
    if (parts.length !== 3) return iso;
    return `${parts[2]}/${parts[1]}`;
  };

  return (
    <View style={personalStyles.card} data-testid="my-bills-timeline">
      <View style={personalStyles.billsHeader}>
        <View style={{flex:1}}>
          <Text style={personalStyles.cardTitle}>My Bills · {MONTH_NAMES[data.month]}</Text>
          <Text style={personalStyles.cardSubtitle}>
            {data.bill_count} {data.bill_count === 1 ? 'invoice' : 'invoices'} · avg GP {Number(data.avg_gp_pct || 0).toFixed(1)}%
          </Text>
        </View>
        <View style={personalStyles.legendRow}>
          <View style={[personalStyles.legendDot, {backgroundColor:'#16A34A'}]} />
          <Text style={personalStyles.legendText}>≥ avg</Text>
          <View style={[personalStyles.legendDot, {backgroundColor:'#DC2626', marginLeft:8}]} />
          <Text style={personalStyles.legendText}>{'<'} avg</Text>
        </View>
      </View>
      <View style={{marginTop:10, gap:6}}>
        {showHighlights && (
          <View style={personalStyles.highlightRow} data-testid="my-bills-highlights">
            <View style={[personalStyles.highlightCard, personalStyles.highlightBest]}>
              <View style={personalStyles.highlightHeader}>
                <Ionicons name="trophy" size={13} color="#166534" />
                <Text style={personalStyles.highlightBestLabel}>Best bill</Text>
              </View>
              <Text style={personalStyles.highlightInvoice} numberOfLines={1}>{best!.invoice_no}</Text>
              <Text style={personalStyles.highlightStats}>
                <Text style={personalStyles.highlightStrong}>GP {Number(best!.gp_pct || 0).toFixed(1)}%</Text>
                {'  · AED '}{formatNum(best!.total_sales)}
              </Text>
              <Text style={personalStyles.highlightHintBest}>Replicate this</Text>
            </View>
            <View style={[personalStyles.highlightCard, personalStyles.highlightWorst]}>
              <View style={personalStyles.highlightHeader}>
                <Ionicons name="search" size={13} color="#991B1B" />
                <Text style={personalStyles.highlightWorstLabel}>Lowest bill</Text>
              </View>
              <Text style={personalStyles.highlightInvoice} numberOfLines={1}>{worst!.invoice_no}</Text>
              <Text style={personalStyles.highlightStats}>
                <Text style={personalStyles.highlightStrong}>GP {Number(worst!.gp_pct || 0).toFixed(1)}%</Text>
                {'  · AED '}{formatNum(worst!.total_sales)}
              </Text>
              <Text style={personalStyles.highlightHintWorst}>What went different here?</Text>
            </View>
          </View>
        )}
        {bills.map((b: any, idx: number) => {
          const dotColor = b.is_return ? '#6B7280' : (b.above_avg_gp ? '#16A34A' : '#DC2626');
          return (
            <View key={`${b.invoice_no}-${idx}`} style={personalStyles.billRow} data-testid={`my-bill-row-${idx}`}>
              <View style={[personalStyles.billDot, {backgroundColor: dotColor}]} />
              <View style={{width: 46}}>
                <Text style={personalStyles.billDate}>{fmtDate(b.date)}</Text>
                <Text style={personalStyles.billBranch}>{(b.branch || '').slice(0,3)}</Text>
              </View>
              <View style={{flex:1, marginLeft:4}}>
                <Text style={personalStyles.billInvoice} numberOfLines={1}>{b.invoice_no}</Text>
                <Text style={personalStyles.billArticle}>
                  {b.article_count} {b.article_count === 1 ? 'item' : 'items'}{b.is_return ? ' · RETURN' : ''}
                </Text>
              </View>
              <View style={{alignItems:'flex-end'}}>
                <Text style={personalStyles.billAmount}>AED {formatNum(b.total_sales)}</Text>
                <Text style={[personalStyles.billGp, {color: dotColor}]}>GP {b.gp_pct}%</Text>
              </View>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const personalStyles = StyleSheet.create({
  card: {
    marginHorizontal: 16, marginBottom: 16, backgroundColor: Colors.cardBackground,
    borderRadius: 12, padding: 14, borderWidth: 1, borderColor: Colors.border,
  },
  cardHeader: { flexDirection: 'row', alignItems: 'center', marginBottom: 12 },
  cardTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  cardSubtitle: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  rankPill: { backgroundColor: '#EEF2FF', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  rankNum: { color: '#3730A3', fontWeight: '800', fontSize: 13 },
  miniRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 4 },
  mini: { width: '48%' as any, backgroundColor: Colors.background, borderRadius: 8, padding: 8, borderWidth: 1, borderColor: Colors.border },
  miniLbl: { fontSize: 10, color: Colors.textSecondary, fontWeight: '600' },
  miniVal: { fontSize: 14, fontWeight: '700', marginTop: 1 },
  targetBlock: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border, gap: 8 },
  targetBlockTitle: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 1, textTransform: 'uppercase' },
  targetEmpty: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border },
  targetEmptyText: { fontSize: 11, color: Colors.textSecondary, fontStyle: 'italic' },
  incentiveBlock: {
    marginTop: 12, paddingTop: 10, paddingHorizontal: 10, paddingBottom: 10,
    borderRadius: 10, backgroundColor: '#F0FDF4', borderWidth: 1, borderColor: '#BBF7D0',
  },
  incentiveBlockMuted: { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' },
  eligibilityHint: { fontSize: 11, color: '#92400E', fontStyle: 'italic', marginTop: 6 },
  splitRow: { flexDirection: 'row', marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: '#BBF7D0', gap: 8 },
  splitCol: { flex: 1, alignItems: 'center' },
  splitLabel: { fontSize: 9, fontWeight: '700', color: '#166534', letterSpacing: 0.3, textTransform: 'uppercase' },
  splitValue: { fontSize: 12, fontWeight: '800', color: '#166534', marginTop: 2 },
  specialDutyRow: {
    flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10, paddingTop: 8,
    borderTopWidth: 1, borderTopColor: '#BBF7D0',
  },
  specialDutyText: { fontSize: 11, color: '#1E3A8A', fontWeight: '600', flex: 1 },
  specialDutyAmount: { fontWeight: '800', color: '#1E3A8A' },
  incentiveHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  incentiveTitle: { fontSize: 11, fontWeight: '800', color: '#166534', letterSpacing: 0.8, textTransform: 'uppercase' },
  incentiveTotal: { fontSize: 18, fontWeight: '800', color: '#166534' },
  incentiveSlabRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 6, flexWrap: 'wrap' },
  incentiveSlabLabel: { fontSize: 9, fontWeight: '700', color: '#166534', letterSpacing: 0.5, textTransform: 'uppercase' },
  incentiveSlabValue: { fontSize: 11, fontWeight: '700', color: '#166534', backgroundColor: '#DCFCE7', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4 },
  incentiveSlabHint: { fontSize: 10, color: '#166534', opacity: 0.75 },
  incentiveBreak: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  incentiveBreakItem: { fontSize: 10, color: '#166534', fontWeight: '600' },
  forecastBlock: {
    marginTop: 10, paddingTop: 10, paddingHorizontal: 10, paddingBottom: 10,
    borderRadius: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A',
  },
  forecastHeader: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4, flexWrap: 'wrap' },
  forecastTitle: { fontSize: 11, fontWeight: '800', color: '#92400E', letterSpacing: 0.8, textTransform: 'uppercase' },
  forecastSlabPill: { fontSize: 10, fontWeight: '700', color: '#92400E', backgroundColor: '#FDE68A', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, marginLeft: 'auto' },
  forecastHeadline: { fontSize: 15, fontWeight: '800', color: '#92400E', marginTop: 2 },
  forecastSubline: { fontSize: 11, color: '#92400E', fontWeight: '600', marginTop: 2, opacity: 0.9 },
  forecastHint: { fontSize: 10, color: '#92400E', fontStyle: 'italic', marginTop: 4, opacity: 0.75 },
  // Bills timeline
  billsHeader: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  legendRow: { flexDirection: 'row', alignItems: 'center' },
  legendDot: { width: 8, height: 8, borderRadius: 4 },
  legendText: { fontSize: 10, color: Colors.textSecondary, fontWeight: '600', marginLeft: 4 },
  billRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  billDot: { width: 8, height: 8, borderRadius: 4 },
  billDate: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  billBranch: { fontSize: 9, color: Colors.textSecondary, fontWeight: '600', marginTop: 1 },
  billInvoice: { fontSize: 11, fontWeight: '600', color: Colors.textPrimary },
  billArticle: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  billAmount: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  billGp: { fontSize: 10, fontWeight: '700', marginTop: 1 },
  // Best & Worst highlight cards (top of My Bills timeline)
  highlightRow: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  highlightCard: {
    flex: 1, padding: 10, borderRadius: 10, borderWidth: 1,
  },
  highlightBest: { backgroundColor: '#F0FDF4', borderColor: '#BBF7D0' },
  highlightWorst: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  highlightHeader: { flexDirection: 'row', alignItems: 'center', gap: 4, marginBottom: 4 },
  highlightBestLabel: { fontSize: 10, fontWeight: '800', color: '#166534', letterSpacing: 0.5, textTransform: 'uppercase' },
  highlightWorstLabel: { fontSize: 10, fontWeight: '800', color: '#991B1B', letterSpacing: 0.5, textTransform: 'uppercase' },
  highlightInvoice: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary, marginBottom: 2 },
  highlightStats: { fontSize: 10, color: Colors.textPrimary, fontWeight: '600' },
  highlightStrong: { fontWeight: '800' },
  highlightHintBest: { fontSize: 9, color: '#166534', fontStyle: 'italic', marginTop: 4 },
  highlightHintWorst: { fontSize: 9, color: '#991B1B', fontStyle: 'italic', marginTop: 4 },
  // Month navigator (3-month look-back)
  monthNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginHorizontal: 16, marginBottom: 12, paddingHorizontal: 6, paddingVertical: 6, backgroundColor: Colors.cardBackground, borderRadius: 999, borderWidth: 1, borderColor: Colors.border },
  monthArrow: { width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.background },
  monthArrowDisabled: { opacity: 0.35 },
  monthLabelWrap: { alignItems: 'center', flex: 1 },
  monthLabel: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.3 },
  monthHint: { fontSize: 9, color: Colors.textSecondary, marginTop: 1, fontWeight: '600' },
  // Trend mini-chart (3-month bar chart on My Performance card)
  trendBlock: { marginBottom: 12, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  trendHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 },
  trendTitle: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 1, textTransform: 'uppercase' },
  trendLegend: { flexDirection: 'row', alignItems: 'center' },
  trendDot: { width: 7, height: 7, borderRadius: 4 },
  trendLegendText: { fontSize: 9, color: Colors.textSecondary, fontWeight: '600', marginLeft: 3 },
  trendBars: { flexDirection: 'row', alignItems: 'flex-end', gap: 10, paddingHorizontal: 4 },
  trendBarCol: { flex: 1, alignItems: 'center' },
  trendBarTrack: { height: 60, width: '100%', justifyContent: 'flex-end', alignItems: 'stretch' },
  trendBarOuter: { width: '100%', borderRadius: 4, overflow: 'hidden', flexDirection: 'column-reverse' },
  trendBarFillDirect: { backgroundColor: '#16A34A' },
  trendBarFillSD: { backgroundColor: '#F59E0B' },
  trendBarLabel: { fontSize: 10, fontWeight: '700', color: Colors.textPrimary, marginTop: 4 },
  trendBarValue: { fontSize: 9, color: Colors.textSecondary, fontWeight: '600', marginTop: 1 },
});

export default function IncentivesTab() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [summary, setSummary] = useState<IncentiveSummary | null>(null);
  const [schemes, setSchemes] = useState<any[]>([]);
  const [myPerf, setMyPerf] = useState<any | null>(null);
  const [myBills, setMyBills] = useState<any | null>(null);
  const [specialDuty, setSpecialDuty] = useState<any | null>(null);
  const [ytdSummary, setYtdSummary] = useState<any | null>(null);

  // Month navigation — capped to 3 months back per policy. Employees
  // shouldn't be browsing arbitrary historical data, just verifying the
  // last quarter's payouts.
  const today = React.useMemo(() => new Date(), []);
  const MAX_MONTHS_BACK = 3;
  const [monthOffset, setMonthOffset] = useState(0);  // 0 = current, -1 = last month, ...
  const viewDate = React.useMemo(() => {
    const d = new Date(today.getFullYear(), today.getMonth() + monthOffset, 1);
    return d;
  }, [today, monthOffset]);
  const month = viewDate.getMonth() + 1;
  const year = viewDate.getFullYear();
  const canGoPrev = monthOffset > -(MAX_MONTHS_BACK - 1);
  const canGoNext = monthOffset < 0;

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const [summaryRes, schemesRes, dashboardRes, billsRes, specialDutyRes, ytdRes] = await Promise.all([
        api.get(`/scheme-incentives/summary/${user.employee_id}`).catch(() => ({ data: null })),
        api.get(`/scheme-incentives?employee_id=${user.employee_id}`).catch(() => ({ data: [] })),
        api.get(`/sales-dashboard/v2/dashboard?employee_id=${user.employee_id}&period=month&year=${year}&month=${month}`).catch(() => ({ data: null })),
        api.get(`/sales-dashboard/my-bills/${user.employee_id}?year=${year}&month=${month}&limit=30`).catch(() => ({ data: null })),
        api.get(`/special-duty/monthly-total/${user.employee_id}?year=${year}&month=${month}`).catch(() => ({ data: null })),
        // Cumulative sales-incentive across the last 3 months — feeds the
        // 'Total Earned' card so it stops showing AED 0.
        api.get(`/sales-dashboard/my-incentive-summary/${user.employee_id}?year=${year}&months_back=3`).catch(() => ({ data: null })),
      ]);
      setSummary(summaryRes.data);
      setSchemes(schemesRes.data || []);
      setMyPerf(dashboardRes.data?.my_data || null);
      setMyBills(billsRes.data || null);
      setSpecialDuty(specialDutyRes.data || null);
      setYtdSummary(ytdRes.data || null);
    } catch (error) {
      console.error('Error loading incentives:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, year, month]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'eligible': return '#10B981';
      case 'active': return '#3B82F6';
      case 'pending': return '#F59E0B';
      case 'completed': return '#8B5CF6';
      case 'closed': return '#6B7280';
      case 'negative': return '#EF4444';
      default: return Colors.textSecondary;
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading your incentives...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView 
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[Colors.primary]} />
        }
        showsVerticalScrollIndicator={false}
      >
        {/* Header */}
        <View style={styles.header}>
          <Text style={styles.headerTitle}>My Incentives</Text>
          <Text style={styles.headerSubtitle}>Track your earnings & rewards</Text>
        </View>

        {/* Month navigator — capped to 3 months back per policy */}
        <View style={personalStyles.monthNav} data-testid="month-navigator">
          <TouchableOpacity
            style={[personalStyles.monthArrow, !canGoPrev && personalStyles.monthArrowDisabled]}
            disabled={!canGoPrev}
            onPress={() => setMonthOffset(o => Math.max(o - 1, -(MAX_MONTHS_BACK - 1)))}
            testID="month-prev"
          >
            <Ionicons name="chevron-back" size={22} color={canGoPrev ? Colors.textPrimary : Colors.textSecondary} />
          </TouchableOpacity>
          <View style={personalStyles.monthLabelWrap}>
            <Text style={personalStyles.monthLabel}>{MONTH_NAMES[month]} {year}</Text>
            {monthOffset !== 0 && (
              <Text style={personalStyles.monthHint}>Viewing past month</Text>
            )}
          </View>
          <TouchableOpacity
            style={[personalStyles.monthArrow, !canGoNext && personalStyles.monthArrowDisabled]}
            disabled={!canGoNext}
            onPress={() => setMonthOffset(o => Math.min(o + 1, 0))}
            testID="month-next"
          >
            <Ionicons name="chevron-forward" size={22} color={canGoNext ? Colors.textPrimary : Colors.textSecondary} />
          </TouchableOpacity>
        </View>

        {/* Personal sales / GP performance — moved here from the (hidden) Sales
            tab so regular employees only ever see their OWN numbers. */}
        {myPerf && (
          <MyPerformanceCard
            my={myPerf}
            month={month}
            specialDuty={specialDuty}
            history={ytdSummary?.months}
          />
        )}

        {/* This month's bills — strictly personal timeline. */}
        {myBills && <MyBillsTimeline data={myBills} />}

        {(summary || ytdSummary) ? (
          <>
            {/* Summary Cards — Total Earned combines the scheme incentive
                (existing) with the cumulative sales-incentive payout over
                the last 3 months. Without the latter, this card sat at
                AED 0 for every salesperson with no scheme. */}
            <View style={styles.summaryGrid}>
              <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5' }]}>
                <Text style={styles.summaryLabel}>Total Earned</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#10B981" />
                  <Text style={[styles.summaryValue, { color: '#10B981' }]}>
                    {((summary?.gross_incentive_earned || 0) + (ytdSummary?.total_earned || 0)).toLocaleString()}
                  </Text>
                </View>
                {(ytdSummary?.total_earned || 0) > 0 && (
                  <Text style={styles.summarySub}>
                    incl. AED {Number(ytdSummary.total_earned).toLocaleString()} sales incentive
                  </Text>
                )}
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE' }]}>
                <Text style={styles.summaryLabel}>Paid</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#3B82F6" />
                  <Text style={[styles.summaryValue, { color: '#3B82F6' }]}>
                    {(summary?.total_paid || 0).toLocaleString()}
                  </Text>
                </View>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7' }]}>
                <Text style={styles.summaryLabel}>Pending</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#F59E0B" />
                  <Text style={[styles.summaryValue, { color: '#F59E0B' }]}>
                    {(summary?.pending_amount || 0).toLocaleString()}
                  </Text>
                </View>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#E0E7FF' }]}>
                <Text style={styles.summaryLabel}>Balance</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#6366F1" />
                  <Text style={[styles.summaryValue, { color: '#6366F1' }]}>
                    {(summary?.balance_to_pay || 0).toLocaleString()}
                  </Text>
                </View>
              </View>
            </View>

            {/* Scheme Stats */}
            {summary && (
              <View style={styles.statsCard}>
                <Text style={styles.statsTitle}>My Schemes ({summary.total_schemes_enrolled})</Text>
                <View style={styles.statsGrid}>
                  {Object.entries(summary.schemes_by_status || {}).map(([status, count]) => (
                    <View key={status} style={styles.statItem}>
                      <View style={[styles.statDot, { backgroundColor: getStatusColor(status) }]} />
                      <Text style={styles.statText}>{status}: {count}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Eligible Amount Highlight */}
            {summary.eligible_amount > 0 && (
              <View style={styles.eligibleCard}>
                <Ionicons name="checkmark-circle" size={24} color="#10B981" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={styles.eligibleLabel}>Eligible to Receive</Text>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={20} color="#10B981" />
                    <Text style={styles.eligibleValue}>{summary.eligible_amount.toLocaleString()}</Text>
                  </View>
                </View>
              </View>
            )}

            {/* Negative Deductions Warning */}
            {summary.negative_deductions > 0 && (
              <View style={[styles.eligibleCard, { backgroundColor: '#FEE2E2', borderColor: '#FECACA' }]}>
                <Ionicons name="warning" size={24} color="#EF4444" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={[styles.eligibleLabel, { color: '#B91C1C' }]}>Deductions</Text>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={20} color="#EF4444" />
                    <Text style={[styles.eligibleValue, { color: '#EF4444' }]}>
                      -{summary.negative_deductions.toLocaleString()}
                    </Text>
                  </View>
                </View>
              </View>
            )}

            {/* Recent Schemes - Summary Only, No Customer Details */}
            <Text style={styles.sectionTitle}>My Scheme Summary</Text>
            {schemes.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="folder-open-outline" size={40} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No scheme records found</Text>
              </View>
            ) : (
              <View style={styles.schemesSummaryCard}>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Total Records</Text>
                  <Text style={styles.schemeSummaryValue}>{schemes.length}</Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Eligible Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#10B981' }]}>
                    {schemes.filter(s => s.status === 'eligible' || s.status === 'Eligible').length}
                  </Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Active Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#3B82F6' }]}>
                    {schemes.filter(s => s.status === 'active' || s.status === 'Active').length}
                  </Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Completed Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#8B5CF6' }]}>
                    {schemes.filter(s => s.status === 'completed' || s.status === 'Completed').length}
                  </Text>
                </View>
              </View>
            )}
          </>
        ) : (
          <View style={styles.emptyState}>
            <Ionicons name="gift-outline" size={64} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>No Incentive Data</Text>
            <Text style={styles.emptySubtext}>
              Your scheme incentive summary will appear here once you have enrolled schemes.
            </Text>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  scrollView: {
    flex: 1,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  header: {
    padding: 20,
    paddingBottom: 12,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  summaryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: 16,
    gap: 12,
    marginBottom: 16,
  },
  summaryCard: {
    width: '47%',
    padding: 16,
    borderRadius: 12,
  },
  summaryLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  summaryValue: {
    fontSize: 20,
    fontWeight: '700',
    marginLeft: 4,
  },
  summarySub: {
    fontSize: 9,
    color: Colors.textSecondary,
    marginTop: 3,
    fontWeight: '600',
  },
  amountRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  statsCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statsTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  statItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginRight: 16,
  },
  statDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 6,
  },
  statText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  eligibleCard: {
    marginHorizontal: 16,
    backgroundColor: '#D1FAE5',
    borderRadius: 12,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#A7F3D0',
  },
  eligibleLabel: {
    fontSize: 12,
    color: '#065F46',
    marginBottom: 2,
  },
  eligibleValue: {
    fontSize: 22,
    fontWeight: '700',
    color: '#10B981',
    marginLeft: 4,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginHorizontal: 16,
    marginBottom: 12,
    marginTop: 8,
  },
  schemeCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  schemeHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  schemeCustomer: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  schemeBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  schemeBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    textTransform: 'uppercase',
  },
  schemeType: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 10,
  },
  schemeDetails: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  schemeDetailItem: {},
  schemeDetailLabel: {
    fontSize: 10,
    color: Colors.textDisabled,
    marginBottom: 2,
  },
  schemeDetailValue: {
    fontSize: 13,
    color: Colors.textPrimary,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 60,
    paddingHorizontal: 20,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 8,
    textAlign: 'center',
  },
  schemesSummaryCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  schemeSummaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  schemeSummaryLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  schemeSummaryValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
});
