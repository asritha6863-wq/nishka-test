import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api, authedUrl } from '../../services/api';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { Aed } from '../../components/Aed';
import { UnderReviewChip } from '../../components/sales/UnderReviewChip';
import { useRouter } from 'expo-router';
import Svg, { Polyline, Circle as SvgCircle } from 'react-native-svg';
import { DownloadOnly } from '../../components/DownloadOnly';
import { MyFinesCard } from '../../components/tickets/MyFinesCard';
import { ScreenShell } from '../../components/ui/ScreenShell';
import UI from '../../constants/ui';

const MONTH_NAMES = ['','January','February','March','April','May','June','July','August','September','October','November','December'];
const formatNum = (n: number) => Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
// DD/MM/YYYY (UAE convention) from an ISO datetime string.
const fmtDMY = (iso?: string) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
};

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
      <View style={{flexDirection:'row',alignItems:'center',flexWrap:'wrap'}}>
        <Aed amount={actual} size={11} bold color={Colors.textPrimary} />
        <Text style={{fontSize:11,color:Colors.textSecondary,fontWeight:'500',marginLeft:4}}> of </Text>
        <Aed amount={target} size={11} color={Colors.textSecondary} />
      </View>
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
      <View style={{flexDirection:'row',alignItems:'center',marginTop:2,flexWrap:'wrap'}}>
        <Aed amount={needAmt} size={15} bold color="#92400E" />
        <Text style={[personalStyles.forecastHeadline, {marginLeft:4}]}>more in {basis}</Text>
      </View>
      <View style={{flexDirection:'row',alignItems:'center',flexWrap:'wrap',marginTop:1}}>
        <Text style={personalStyles.forecastSubline}>to unlock {nextRate} </Text>
        <DirhamSymbol size={11} color="#92400E" />
        <Text style={personalStyles.forecastSubline}>/gm gold
          {uplift > 0 ? ` (+${uplift.toFixed(2)} from your current ${currRate})` : ''}
        </Text>
      </View>
      {billsEst > 0 && (
        <View style={{flexDirection:'row',alignItems:'center',marginTop:4,flexWrap:'wrap'}}>
          <Text style={personalStyles.forecastHint}>~{billsEst} more {billsEst === 1 ? 'bill' : 'bills'} at your average </Text>
          <Aed amount={avgBill} size={10} color="#92400E" />
          <Text style={personalStyles.forecastHint}>/bill.</Text>
        </View>
      )}
    </View>
  );
}

function MyPerformanceCard({my, month, specialDuty, history, peerHistory, showPeers, onTogglePeers, poolPayout, monthClosed, myScheme}:{my:any;month:number;specialDuty?:any;history?:any[];peerHistory?:any[];showPeers?:boolean;onTogglePeers?:()=>void;poolPayout?:any;monthClosed?:boolean;myScheme?:any}) {
  const avgBill = (my.total_sales && my.total_bills) ? (my.total_sales / my.total_bills) : 0;
  const router = useRouter();  // pt.381 — link to My scheme customers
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

      {/* 6-month achievement % trend — personal slope per rep so the
          user can see if they're improving / declining without doing
          mental math. Renders only when ≥ 2 months of history. */}
      {history && history.length >= 2 && <AchievementSparkline months={history} />}
      {/* 3-month incentive trend — only render when we have ≥ 2 months of
          history with non-zero payouts. Each bar stacks green (direct take)
          on top of amber (special duty AED). Optional grey peer-avg marker
          overlays when "Compare to peers" is toggled on. */}
      {history && history.length >= 2 && history.some(m => (m.total_payout || 0) > 0) && (
        <TrendMiniChart
          months={history}
          peerMonths={peerHistory}
          showPeers={showPeers}
          onTogglePeers={onTogglePeers}
        />
      )}

      {/* Mini metrics — Total / Gold-only split for Sales & Weight so the
          user can reconcile against Excel without confusion. Excel's
          "Net Amount/Weight" columns are GOLD-ONLY; the app's headline
          shows TOTAL (Gold + Diamond + Uncut + Precious). */}
      <View style={personalStyles.miniRow}>
        <View style={personalStyles.mini}>
          <Text style={personalStyles.miniLbl}>My Sales</Text>
          <View style={{flexDirection:'row', alignItems:'baseline', marginTop:1}}>
            <DirhamSymbol size={14} color={Colors.primary} />
            <Text style={[personalStyles.miniVal,{color:Colors.primary, marginLeft:3}]}> {formatNum(my.total_sales)}</Text>
          </View>
          {/* Two-line breakdown: Gold (GJW + GCGB) vs Diamond (DJW + PTJW
              + UDJW + PRJW). Adds to the headline total exactly. */}
          {((my.gold_sales || 0) > 0 || (my.diamond_sales || 0) > 0) && (
            <View style={{marginTop:4, gap:1}}>
              {(my.gold_sales || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#D4A017'}]}>Gold</Text> {formatNum(my.gold_sales)}
                </Text>
              )}
              {(my.diamond_sales || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#7C3AED'}]}>Dia</Text> {formatNum(my.diamond_sales)}
                </Text>
              )}
            </View>
          )}
        </View>
        <View style={personalStyles.mini}>
          <Text style={personalStyles.miniLbl}>My GP</Text>
          <View style={{flexDirection:'row', alignItems:'baseline', marginTop:1}}>
            <DirhamSymbol size={14} color={'#2d6a4f'} />
            <Text style={[personalStyles.miniVal,{color:'#2d6a4f', marginLeft:3}]}> {formatNum(my.total_profit)}</Text>
          </View>
          {((my.gold_profit || 0) > 0 || (my.diamond_profit || 0) > 0) && (
            <View style={{marginTop:4, gap:1}}>
              {(my.gold_profit || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#D4A017'}]}>Gold</Text> {formatNum(my.gold_profit)}
                </Text>
              )}
              {(my.diamond_profit || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#7C3AED'}]}>Dia</Text> {formatNum(my.diamond_profit)}
                </Text>
              )}
            </View>
          )}
        </View>
        <View style={personalStyles.mini}>
          <Text style={personalStyles.miniLbl}>Weight</Text>
          <Text style={[personalStyles.miniVal,{color:'#D4A017'}]}>{(my.total_gross_wt||0).toFixed(1)} gm</Text>
          {((my.gold_gross_wt || 0) > 0 || (my.diamond_gross_wt || 0) > 0) && (
            <View style={{marginTop:4, gap:1}}>
              {(my.gold_gross_wt || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#D4A017'}]}>Gold</Text> {(my.gold_gross_wt || 0).toFixed(3)} g
                </Text>
              )}
              {(my.diamond_gross_wt || 0) > 0 && (
                <Text style={personalStyles.miniSub}>
                  <Text style={[personalStyles.miniSubTag, {color:'#7C3AED'}]}>Dia</Text> {(my.diamond_gross_wt || 0).toFixed(3)} g
                </Text>
              )}
            </View>
          )}
        </View>
        <View style={personalStyles.mini}><Text style={personalStyles.miniLbl}>Bills</Text><Text style={[personalStyles.miniVal,{color:'#374151'}]}>{my.total_bills||0}</Text></View>
      </View>
      {/* pt.358 — capped bills awaiting director review (excluded from GP / incentive until then) */}
      <UnderReviewChip data={my.bills_under_review} />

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

      {/* pt.380 — Schemes: new monthly instalment value I enrolled this month vs my scheme target */}
      {myScheme?.row && ((myScheme.row.actual || 0) > 0 || (myScheme.row.target || 0) > 0) && (
        <View style={personalStyles.targetBlock} testID="my-scheme-block" data-testid="my-scheme-block">
          <Text style={personalStyles.targetBlockTitle}>{MONTH_NAMES[month]} Schemes</Text>
          {(myScheme.row.target || 0) > 0 ? (
            <MyTargetProgressRow label="Schemes" actual={myScheme.row.actual||0} target={myScheme.row.target||0} pct={myScheme.row.pct||0} />
          ) : (
            <View style={{flexDirection:'row', alignItems:'baseline'}}>
              <DirhamSymbol size={14} color={'#9D174D'} />
              <Text style={[personalStyles.miniVal,{color:'#9D174D', marginLeft:3}]}> {formatNum(myScheme.row.actual||0)}</Text>
              <Text style={[personalStyles.miniSub, {marginLeft:6}]}>scheme value enrolled · no scheme target yet</Text>
            </View>
          )}
          <Text style={personalStyles.targetEmptyText} testID="my-scheme-sub">
            {myScheme.row.count} scheme{myScheme.row.count === 1 ? '' : 's'} joined
            {myScheme.row.pending_count ? ` · ${myScheme.row.pending_count} pending` : ''}
            {myScheme.row.withdrawn_count ? ` · ${myScheme.row.withdrawn_count} withdrawn` : ''}
            {Object.entries(myScheme.row.by_type || {}).map(([t, v]: any) => ` · ${t}: ${v.count}`).join('')}
          </Text>
          <TouchableOpacity onPress={() => router.push('/scheme/customers' as any)} style={{ flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 6 }} testID="my-scheme-customers-link">
            <Ionicons name="people-circle-outline" size={14} color="#9D174D" />
            <Text style={{ fontSize: 12, fontWeight: '700', color: '#9D174D' }}>My scheme customers · who is due or overdue →</Text>
          </TouchableOpacity>
          {(myScheme.overdue || []).length > 0 && (
            <View style={personalStyles.schemeOverdue} testID="my-scheme-overdue">
              <Text style={personalStyles.schemeOverdueTitle}>⏰ {myScheme.overdue.length} customer{myScheme.overdue.length === 1 ? '' : 's'} with an overdue instalment — please follow up</Text>
              {myScheme.overdue.slice(0, 5).map((o: any) => (
                <Text key={o.invoice_number} style={personalStyles.schemeOverdueRow}>
                  {o.customer_name} · AED {formatNum(o.first_installment_amount || 0)} · due {o.next_payment_date ? o.next_payment_date.split('-').reverse().join('/') : '—'} · {o.months_missed} mo
                </Text>
              ))}
            </View>
          )}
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
              {monthClosed && (!my.target_month || my.target_month === month) ? <Text style={personalStyles.finalTag} testID="incentive-final-paid-tag">  ✓ FINAL — PAID</Text> : null}
            </Text>
            <Aed
              amount={my.incentive.total_incentive || 0}
              size={18}
              bold
              color={my.incentive.eligible === false ? '#92400E' : '#166534'}
            />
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
                {(my.incentive.gold_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Gold: </Text>
                    <Aed amount={my.incentive.gold_incentive} size={10} color="#166534" />
                  </View>
                )}
                {(my.incentive.diamond_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Diamond: </Text>
                    <Aed amount={my.incentive.diamond_incentive} size={10} color="#166534" />
                  </View>
                )}
                {(my.incentive.precious_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Precious: </Text>
                    <Aed amount={my.incentive.precious_incentive} size={10} color="#166534" />
                  </View>
                )}
                {(my.incentive.uncut_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Uncut: </Text>
                    <Aed amount={my.incentive.uncut_incentive} size={10} color="#166534" />
                  </View>
                )}
                {(my.incentive.pieces_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Pieces: </Text>
                    <Aed amount={my.incentive.pieces_incentive} size={10} color="#166534" />
                  </View>
                )}
                {(my.incentive.bills_incentive || 0) > 0 && (
                  <View style={personalStyles.incentiveBreakRow}>
                    <Text style={personalStyles.incentiveBreakItem}>Bills: </Text>
                    <Aed amount={my.incentive.bills_incentive} size={10} color="#166534" />
                  </View>
                )}
              </View>
              {/* The GROSS and the pool CONTRIBUTION (the 25% deducted from
                  gross) stay hidden from the employee — they see their direct
                  75% take here. What they RECEIVE BACK from the pool (as a
                  configured recipient) is shown separately in the Common Pool
                  Payout block below (added 28/07/2026, owner-approved). */}
            </>
          )}

          {/* Special-duty compensation — additive to the sales incentive. */}
          {specialDuty && (specialDuty.days || 0) > 0 && (
            <View style={personalStyles.specialDutyRow} data-testid="my-special-duty">
              <Ionicons name="briefcase-outline" size={13} color="#1E3A8A" />
              <View style={{flexDirection:'row', alignItems:'center', flex:1, flexWrap:'wrap'}}>
                <Text style={personalStyles.specialDutyText}>
                  Special Duty · {specialDuty.days} {specialDuty.days === 1 ? 'day' : 'days'} × </Text>
                <Aed amount={specialDuty.aed_per_day} size={11} color="#1E3A8A" />
                <Text style={personalStyles.specialDutyText}> = </Text>
                <Aed amount={specialDuty.total_aed} size={11} bold color="#1E3A8A" />
              </View>
            </View>
          )}
        </View>
      )}

      {/* Common pool payout RECEIVED — the employee's share of the store /
          Head-Office incentive pool this month (only when they're a
          configured recipient). Shown even when their DIRECT incentive is 0
          (not eligible) so a below-target recipient still sees what they
          earned from the pool. */}
      {poolPayout?.is_recipient && (poolPayout.total_pool_received || 0) > 0 && (() => {
        const direct = my.incentive?.total_incentive || 0;
        const pool = poolPayout.total_pool_received || 0;
        const notEligible = my.incentive && my.incentive.eligible === false;
        return (
          <View style={personalStyles.poolBlock} testID="my-pool-payout-block">
            <View style={personalStyles.poolHeader}>
              <Text style={personalStyles.poolTitle}>Common Pool Payout</Text>
              <Aed amount={pool} size={15} bold color="#6D28D9" />
            </View>
            <Text style={personalStyles.poolHint}>
              Your share of the store / Head-Office incentive pool this month.
            </Text>
            {notEligible && direct === 0 && (
              <Text style={personalStyles.poolNote} testID="my-pool-not-eligible-note">
                You didn't reach the 30% direct target this month — but you still earned this from the store common pool.
              </Text>
            )}
            {poolPayout.finalised ? (
              <Text style={personalStyles.poolFinalised} testID="pool-finalised-note">
                {poolPayout.finalised_note ? `✓ ${poolPayout.finalised_note}` : `✓ Finalised & paid${poolPayout.finalised_at ? ` on ${fmtDMY(poolPayout.finalised_at)}` : ''}`}
              </Text>
            ) : (
              <Text style={personalStyles.poolPending} testID="pool-pending-note">
                Awaiting finalisation by Accounts
              </Text>
            )}
            <View style={personalStyles.poolTotalRow} testID="my-total-takehome">
              <Text style={personalStyles.poolTotalLbl}>
                {direct > 0 ? 'Total this month (direct + pool)' : 'Total earned this month'}
              </Text>
              <Aed amount={direct + pool} size={15} bold color="#166534" />
            </View>
          </View>
        );
      })()}

      {/* Forecast nudge */}
      {showForecast && <MyIncentiveForecast my={my} avgBill={avgBill} />}
    </View>
  );
}

function BranchLeaderboard({data}:{data:any}) {
  if (!data || !Array.isArray(data.rows) || data.rows.length === 0) return null;
  const rankColor = (rank:number) => rank === 1 ? '#B45309' : rank === 2 ? '#6B7280' : rank === 3 ? '#92400E' : '#9CA3AF';
  const rankBg = (rank:number) => rank <= 3 ? '#FEF3C7' : '#F3F4F6';
  const achTone = (pct:number) => pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
  return (
    <View style={personalStyles.lbCard} testID="branch-leaderboard">
      <View style={personalStyles.lbHeader}>
        <Text style={personalStyles.lbTitle}>Branch Leaderboard</Text>
        <View style={personalStyles.rankPill}>
          <Text style={personalStyles.rankNum}>{data.branch || '—'}</Text>
        </View>
      </View>
      <Text style={personalStyles.lbSub}>{data.period_label} · ranked by GP achievement %</Text>
      {data.rows.map((r:any, idx:number) => (
        <View
          key={`${r.employee_id || r.name}-${r.rank}-${idx}`}
          style={[personalStyles.lbRow, r.is_me && personalStyles.lbRowMe]}
          testID={`lb-row-${r.rank}`}
        >
          <View style={[personalStyles.lbRankBadge, {backgroundColor: rankBg(r.rank)}]}>
            <Text style={[personalStyles.lbRankText, {color: rankColor(r.rank)}]}>{r.rank}</Text>
          </View>
          {(() => {
            // Rank movement vs last month: ▲ up (green), ▼ down (red),
            // – no change (grey), "new" when they weren't on the board.
            const d = r.rank_delta;
            if (r.prev_rank == null || d == null) {
              return <Text style={[personalStyles.lbDelta, {color: '#9CA3AF'}]} testID={`lb-delta-${r.rank}`}>new</Text>;
            }
            if (d > 0) return <Text style={[personalStyles.lbDelta, {color: '#16A34A'}]} testID={`lb-delta-${r.rank}`}>▲{d}</Text>;
            if (d < 0) return <Text style={[personalStyles.lbDelta, {color: '#DC2626'}]} testID={`lb-delta-${r.rank}`}>▼{Math.abs(d)}</Text>;
            return <Text style={[personalStyles.lbDelta, {color: '#9CA3AF'}]} testID={`lb-delta-${r.rank}`}>–</Text>;
          })()}
          <Text style={personalStyles.lbName} numberOfLines={1}>
            {r.name}{r.is_me ? ' (You)' : ''}
          </Text>
          <Text style={[personalStyles.lbAch, {color: achTone(r.achievement_pct || 0)}]}>
            {Math.round(r.achievement_pct || 0)}%
          </Text>
        </View>
      ))}
    </View>
  );
}

function TargetProgressRow({label, actual, target, pct}:{label:string; actual:number; target:number; pct:number}) {  // Achievement tone — same thresholds used elsewhere on the dashboard.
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
function AchievementSparkline({months}:{months:any[]}) {
  // Render the user's last 6 months of GP achievement % as a tiny SVG
  // line chart. Reveals trend direction (improving / declining) at a
  // glance — a personal slope per-rep.
  if (!months || months.length < 2) return null;
  // months[] comes newest-first; reverse so left→right is oldest→newest.
  const ordered = [...months].reverse();
  const vals = ordered.map(m => Number(m.gp_achievement_pct || m.achievement_pct || 0));
  if (!vals.some(v => v > 0)) return null;
  const first = vals[0];
  const last = vals[vals.length - 1];
  const delta = last - first;
  // Direction colour: green up / red down / grey flat.
  const trendColor = delta > 1 ? '#16A34A' : delta < -1 ? '#DC2626' : '#6B7280';
  const trendIcon = delta > 1 ? 'trending-up' : delta < -1 ? 'trending-down' : 'remove';
  // SVG layout. Use percentage-based positioning inside fixed pixel
  // viewBox so it scales cleanly when the parent card grows.
  const W = 260; const H = 50;
  const maxV = Math.max(...vals, 100) || 1;
  const pts = vals.map((v, i) => {
    const x = (i / (vals.length - 1)) * (W - 16) + 8;
    const y = H - 6 - (v / maxV) * (H - 16);
    return [x, y] as [number, number];
  });
  const polyline = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const monthLbl = (m: any) => MONTH_NAMES[m.month].slice(0, 3);
  return (
    <View style={personalStyles.achBlock} data-testid="my-achievement-sparkline">
      <View style={personalStyles.achHeader}>
        <Text style={personalStyles.achTitle}>6-month GP achievement</Text>
        <View style={[personalStyles.achDeltaPill, {backgroundColor: trendColor + '22'}]}>
          <Ionicons name={trendIcon as any} size={11} color={trendColor} />
          <Text style={[personalStyles.achDeltaText, {color: trendColor}]}>
            {delta > 0 ? '+' : ''}{delta.toFixed(1)} pp
          </Text>
        </View>
      </View>
      {/* react-native-svg renders cleanly on Web + native — drawing
          ourselves is much lighter than chart-kit for a one-purpose
          sparkline. */}
      <Svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
        <Polyline
          points={polyline}
          fill="none"
          stroke={trendColor}
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {pts.map(([x, y], i) => (
          <SvgCircle
            key={i}
            cx={x} cy={y}
            r={i === pts.length - 1 ? 3.5 : 2.2}
            fill={trendColor}
            stroke="#FFFFFF"
            strokeWidth={1}
          />
        ))}
      </Svg>
      <View style={personalStyles.achLabels}>
        {ordered.map((m, i) => (
          <Text key={`${m.year}-${m.month}-${i}`} style={personalStyles.achLabel}>
            {monthLbl(m)}{'\n'}{Math.round(Number(m.gp_achievement_pct || 0))}%
          </Text>
        ))}
      </View>
    </View>
  );
}

function TrendMiniChart({months, peerMonths, showPeers, onTogglePeers}:{months:any[];peerMonths?:any[];showPeers?:boolean;onTogglePeers?:()=>void}) {  // Reverse so left-to-right is oldest → newest (months[] comes newest first).
  const ordered = [...months].reverse();
  // Build a quick lookup of peer payouts keyed by year-month.
  const peerLookup: Record<string, number | null> = {};
  (peerMonths || []).forEach((p: any) => {
    peerLookup[`${p.year}-${p.month}`] = p.avg_direct_to_staff;
  });
  // Common y-scale: include peer values so peers can never overshoot the
  // chart and look like an artificial baseline.
  const peerVals = (peerMonths || []).map((p: any) => p.avg_direct_to_staff || 0);
  const max = Math.max(
    ordered.reduce((m, x) => Math.max(m, (x.total_payout || 0)), 0),
    ...peerVals,
    1,
  );
  const hasPeerData = (peerMonths || []).some(p => p.avg_direct_to_staff != null);
  return (
    <View style={personalStyles.trendBlock} data-testid="my-trend-chart">
      <View style={personalStyles.trendHeader}>
        <Text style={personalStyles.trendTitle}>3-month payout trend</Text>
        <View style={personalStyles.trendLegend}>
          <View style={[personalStyles.trendDot, {backgroundColor:'#16A34A'}]} />
          <Text style={personalStyles.trendLegendText}>Direct</Text>
          <View style={[personalStyles.trendDot, {backgroundColor:'#F59E0B', marginLeft:8}]} />
          <Text style={personalStyles.trendLegendText}>Special</Text>
          {showPeers && hasPeerData && (
            <>
              <View style={[personalStyles.trendDot, {backgroundColor:'#9CA3AF', marginLeft:8}]} />
              <Text style={personalStyles.trendLegendText}>Peer avg</Text>
            </>
          )}
        </View>
      </View>
      {/* Compare to peers toggle — anonymous branch median overlay. */}
      {onTogglePeers && (
        <TouchableOpacity onPress={onTogglePeers} style={personalStyles.peerToggle} testID="peer-toggle">
          <Ionicons name={showPeers ? 'people' : 'people-outline'} size={13} color={showPeers ? '#1E3A8A' : Colors.textSecondary} />
          <Text style={[personalStyles.peerToggleText, showPeers && {color:'#1E3A8A', fontWeight:'800'}]}>
            {showPeers ? 'Comparing to branch peers' : 'Compare to peers'}
          </Text>
          {showPeers && !hasPeerData && (
            <Text style={personalStyles.peerToggleHint}> · not enough peers</Text>
          )}
        </TouchableOpacity>
      )}
      <View style={personalStyles.trendBars}>
        {ordered.map((m, i) => {
          const direct = m.direct_to_staff || 0;
          const sd = m.special_duty_aed || 0;
          const total = direct + sd;
          const heightPct = (total / max) * 100;
          const directShare = total > 0 ? (direct / total) * 100 : 0;
          const peerVal = peerLookup[`${m.year}-${m.month}`];
          const peerHeightPct = (peerVal != null) ? (peerVal / max) * 100 : null;
          return (
            <View key={`${m.year}-${m.month}-${i}`} style={personalStyles.trendBarCol}>
              <View style={personalStyles.trendBarTrack}>
                <View style={[personalStyles.trendBarOuter, {height: `${Math.max(heightPct, total > 0 ? 6 : 0)}%`}]}>
                  <View style={[personalStyles.trendBarFillSD, {height: `${100 - directShare}%`}]} />
                  <View style={[personalStyles.trendBarFillDirect, {height: `${directShare}%`}]} />
                </View>
                {/* Peer-avg horizontal marker — sits at the same y-scale as
                    the user's bar so the comparison is immediate. */}
                {showPeers && peerHeightPct != null && (
                  <View
                    pointerEvents="none"
                    style={[personalStyles.peerMarker, {bottom: `${peerHeightPct}%`}]}
                  />
                )}
              </View>
              <Text style={personalStyles.trendBarLabel}>{MONTH_NAMES[m.month].slice(0,3)}</Text>
              {total > 0 ? (
                <View style={{flexDirection:'row', alignItems:'baseline', marginTop:1}}>
                  <DirhamSymbol size={9} color={Colors.textSecondary} />
                  <Text style={personalStyles.trendBarValue}> {formatNum(total)}</Text>
                </View>
              ) : (
                <Text style={personalStyles.trendBarValue}>—</Text>
              )}
            </View>
          );
        })}
      </View>
    </View>
  );
}

function MyBillsTimeline({data, compactMode}:{data:any; compactMode?:boolean}) {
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

  // GP-bucket counts — anonymous coaching summary that replaces the
  // per-bill list for regular employees (privacy: no invoice / customer
  // reference leaks to the screen). Thresholds: < 10% = Loss-making,
  // 10%–20% = Borderline, ≥ 20% = Healthy. Returns are bucketed
  // separately so a refund spree doesn't masquerade as "good GP".
  const healthy = nonReturns.filter(b => Number(b.gp_pct || 0) >= 20);
  const borderline = nonReturns.filter(b => {
    const g = Number(b.gp_pct || 0);
    return g >= 10 && g < 20;
  });
  const losing = nonReturns.filter(b => Number(b.gp_pct || 0) < 10);
  const returnsBills = bills.filter(b => b.is_return);
  const sumSales = (arr: any[]) => arr.reduce((t, b) => t + Number(b.total_sales || 0), 0);

  // Format date as DD/MM (matches the global DD/MM/YYYY convention).
  const fmtDate = (iso: string) => {
    if (!iso) return '';
    const parts = iso.split('-');
    if (parts.length !== 3) return iso;
    return `${parts[2]}/${parts[1]}`;
  };

  return (
    <View style={personalStyles.card} testID="my-bills-timeline" data-testid="my-bills-timeline">
      <View style={personalStyles.billsHeader}>
        <View style={{flex:1}}>
          <Text style={personalStyles.cardTitle}>My Bills · {MONTH_NAMES[data.month]}</Text>
          <Text style={personalStyles.cardSubtitle}>
            {data.bill_count} {data.bill_count === 1 ? 'invoice' : 'invoices'} · avg GP {Number(data.avg_gp_pct || 0).toFixed(1)}%
          </Text>
          {Number(data.promo_bill_count || 0) > 0 && (
            <View style={personalStyles.promoSummary} testID="my-bills-promo-summary" data-testid="my-bills-promo-summary">
              <Ionicons name="pricetag-outline" size={11} color="#B45309" />
              <Text style={personalStyles.promoSummaryText}>
                {data.promo_bill_count} promo-piece {data.promo_bill_count === 1 ? 'bill' : 'bills'}
                {Number(data.promo_loss_bills || 0) > 0 ? ` (${data.promo_loss_bills} with negative true GP)` : ''} · AED {formatNum(data.promo_added_back || 0)} making/stone cost forgiven in your incentive GP
              </Text>
            </View>
          )}
        </View>
        {!compactMode && (
          <View style={personalStyles.legendRow}>
            <View style={[personalStyles.legendDot, {backgroundColor:'#16A34A'}]} />
            <Text style={personalStyles.legendText}>≥ avg</Text>
            <View style={[personalStyles.legendDot, {backgroundColor:'#DC2626', marginLeft:8}]} />
            <Text style={personalStyles.legendText}>{'<'} avg</Text>
          </View>
        )}
      </View>
      <View style={{marginTop:10, gap:6}}>
        {/* Compact (employee) view — anonymised GP buckets + Best/Worst
            highlight cards. Hides the per-invoice rows so individual
            customer references stay private. */}
        {compactMode && (
          <View style={personalStyles.gpBuckets} testID="gp-buckets" data-testid="gp-buckets">
            <View style={[personalStyles.gpBucket, personalStyles.gpBucketHealthy]}>
              <View style={personalStyles.gpBucketHeader}>
                <View style={[personalStyles.gpDot, {backgroundColor:'#16A34A'}]} />
                <Text style={personalStyles.gpBucketLabel}>Healthy</Text>
                <Text style={personalStyles.gpBucketRange}>GP ≥ 20%</Text>
              </View>
              <View style={{flexDirection:'row', alignItems:'flex-end', gap:6, flexWrap:'wrap'}}>
                <Text style={personalStyles.gpBucketCount}>{healthy.length}</Text>
                <Text style={personalStyles.gpBucketCountLbl}>{healthy.length === 1 ? 'bill' : 'bills'}</Text>
                {healthy.length > 0 && (
                  <View style={{flexDirection:'row', alignItems:'center', marginLeft:'auto'}}>
                    <Text style={personalStyles.gpBucketSum}>· </Text>
                    <Aed amount={sumSales(healthy)} size={10} color="#166534" />
                  </View>
                )}
              </View>
            </View>
            <View style={[personalStyles.gpBucket, personalStyles.gpBucketBorderline]}>
              <View style={personalStyles.gpBucketHeader}>
                <View style={[personalStyles.gpDot, {backgroundColor:'#F59E0B'}]} />
                <Text style={personalStyles.gpBucketLabel}>Borderline</Text>
                <Text style={personalStyles.gpBucketRange}>10%–20%</Text>
              </View>
              <View style={{flexDirection:'row', alignItems:'flex-end', gap:6, flexWrap:'wrap'}}>
                <Text style={personalStyles.gpBucketCount}>{borderline.length}</Text>
                <Text style={personalStyles.gpBucketCountLbl}>{borderline.length === 1 ? 'bill' : 'bills'}</Text>
                {borderline.length > 0 && (
                  <View style={{flexDirection:'row', alignItems:'center', marginLeft:'auto'}}>
                    <Text style={personalStyles.gpBucketSum}>· </Text>
                    <Aed amount={sumSales(borderline)} size={10} color="#92400E" />
                  </View>
                )}
              </View>
            </View>
            <View style={[personalStyles.gpBucket, personalStyles.gpBucketLosing]}>
              <View style={personalStyles.gpBucketHeader}>
                <View style={[personalStyles.gpDot, {backgroundColor:'#DC2626'}]} />
                <Text style={personalStyles.gpBucketLabel}>Needs attention</Text>
                <Text style={personalStyles.gpBucketRange}>GP &lt; 10%</Text>
              </View>
              <View style={{flexDirection:'row', alignItems:'flex-end', gap:6, flexWrap:'wrap'}}>
                <Text style={personalStyles.gpBucketCount}>{losing.length}</Text>
                <Text style={personalStyles.gpBucketCountLbl}>{losing.length === 1 ? 'bill' : 'bills'}</Text>
                {losing.length > 0 && (
                  <View style={{flexDirection:'row', alignItems:'center', marginLeft:'auto'}}>
                    <Text style={personalStyles.gpBucketSum}>· </Text>
                    <Aed amount={sumSales(losing)} size={10} color="#991B1B" />
                  </View>
                )}
              </View>
              {losing.filter(b => b.promo_piece).length > 0 && (
                <View style={personalStyles.promoTagRow} testID="gp-bucket-losing-promo" data-testid="gp-bucket-losing-promo">
                  <View style={personalStyles.promoTag}>
                    <Ionicons name="pricetag" size={9} color="#B45309" />
                    <Text style={personalStyles.promoTagText}>{losing.filter(b => b.promo_piece).length} promo piece</Text>
                  </View>
                  <Text style={personalStyles.promoTagHint} numberOfLines={2}>true GP low because of zero-making offer pieces — forgiven in your incentive GP</Text>
                </View>
              )}
            </View>
            {returnsBills.length > 0 && (
              <Text style={personalStyles.gpBucketReturns}>
                + {returnsBills.length} return {returnsBills.length === 1 ? 'bill' : 'bills'} (excluded from GP buckets)
              </Text>
            )}
          </View>
        )}
        {showHighlights && (
          <View style={personalStyles.highlightRow} testID="my-bills-highlights" data-testid="my-bills-highlights">
            <View style={[personalStyles.highlightCard, personalStyles.highlightBest]}>
              <View style={personalStyles.highlightHeader}>
                <Ionicons name="trophy" size={13} color="#166534" />
                <Text style={personalStyles.highlightBestLabel}>Best bill</Text>
              </View>
              {!compactMode && (
                <Text style={personalStyles.highlightInvoice} numberOfLines={1}>{best!.invoice_no}</Text>
              )}
              <View style={{flexDirection:'row', alignItems:'center', flexWrap:'wrap'}}>
                <Text style={[personalStyles.highlightStats, personalStyles.highlightStrong]}>GP {Number(best!.gp_pct || 0).toFixed(1)}%</Text>
                <Text style={personalStyles.highlightStats}>  · </Text>
                <Aed amount={best!.total_sales} size={10} color={Colors.textPrimary} bold />
              </View>
              <Text style={personalStyles.highlightHintBest}>Replicate this</Text>
            </View>
            <View style={[personalStyles.highlightCard, personalStyles.highlightWorst]}>
              <View style={personalStyles.highlightHeader}>
                <Ionicons name="search" size={13} color="#991B1B" />
                <Text style={personalStyles.highlightWorstLabel}>Lowest bill</Text>
              </View>
              {!compactMode && (
                <Text style={personalStyles.highlightInvoice} numberOfLines={1}>{worst!.invoice_no}</Text>
              )}
              <View style={{flexDirection:'row', alignItems:'center', flexWrap:'wrap'}}>
                <Text style={[personalStyles.highlightStats, personalStyles.highlightStrong]}>GP {Number(worst!.gp_pct || 0).toFixed(1)}%</Text>
                <Text style={personalStyles.highlightStats}>  · </Text>
                <Aed amount={worst!.total_sales} size={10} color={Colors.textPrimary} bold />
              </View>
              <Text style={personalStyles.highlightHintWorst}>What went different here?</Text>
            </View>
          </View>
        )}
        {/* Detailed per-bill rows — hidden for regular employees to keep
            customer-level data private. Directors/management keep this
            for coaching their team. */}
        {!compactMode && bills.map((b: any, idx: number) => {
          const dotColor = b.is_return ? '#6B7280' : (b.above_avg_gp ? '#16A34A' : '#DC2626');
          return (
            <View key={`${b.invoice_no}-${idx}`} style={personalStyles.billRow} testID={`my-bill-row-${idx}`} data-testid={`my-bill-row-${idx}`}>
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
                {b.promo_piece && (
                  <View style={personalStyles.promoTagRow} testID={`my-bill-promo-${idx}`} data-testid={`my-bill-promo-${idx}`}>
                    <View style={personalStyles.promoTag}>
                      <Ionicons name="pricetag" size={9} color="#B45309" />
                      <Text style={personalStyles.promoTagText}>promo piece{Number(b.promo_pieces || 0) > 1 ? ` ×${b.promo_pieces}` : ''}</Text>
                    </View>
                    <Text style={personalStyles.promoTagHint} numberOfLines={1}>
                      true GP {Number(b.total_gp || 0) < 0 ? '−' : '+'}{formatNum(Math.abs(Number(b.total_gp || 0)))} · incentive GP {Number(b.incentive_gp || 0) < 0 ? '−' : '+'}{formatNum(Math.abs(Number(b.incentive_gp || 0)))}
                    </Text>
                  </View>
                )}
              </View>
              <View style={{alignItems:'flex-end'}}>
                <Aed amount={b.total_sales} size={13} bold color={Colors.textPrimary} />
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
  poolNote: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 16, marginBottom: 12, padding: 11, backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 12 },
  poolNoteText: { flex: 1, fontSize: 12, color: '#1E40AF', lineHeight: 17 },
  card: {
    marginHorizontal: 16, marginBottom: 16, backgroundColor: UI.tile,
    borderRadius: 14, padding: 16, borderWidth: 1, borderColor: UI.tileBorder,
  },
  cardHeader: { flexDirection: 'row', alignItems: 'center', marginBottom: 12 },
  cardTitle: { fontSize: 16, fontWeight: '800', color: UI.ink },
  cardSubtitle: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  rankPill: { backgroundColor: '#EEF2FF', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  rankNum: { color: '#3730A3', fontWeight: '800', fontSize: 13 },
  miniRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 4 },
  mini: { width: '48%' as any, backgroundColor: Colors.background, borderRadius: 8, padding: 8, borderWidth: 1, borderColor: Colors.border },
  miniLbl: { fontSize: 10, color: Colors.textSecondary, fontWeight: '600' },
  miniVal: { fontSize: 14, fontWeight: '700', marginTop: 1 },
  miniSub: { fontSize: 9, color: Colors.textPrimary, fontWeight: '600' },
  miniSubTag: { fontWeight: '800', fontSize: 8, letterSpacing: 0.3 },
  targetBlock: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border, gap: 8 },
  targetBlockTitle: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 1, textTransform: 'uppercase' },
  schemeOverdue: { marginTop: 6, padding: 8, borderRadius: 8, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', gap: 2 },
  schemeOverdueTitle: { fontSize: 11, fontWeight: '800', color: '#B91C1C' },
  schemeOverdueRow: { fontSize: 11, color: '#7F1D1D' },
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
  finalTag: { fontSize: 10, fontWeight: '800', color: '#047857', letterSpacing: 0.4 },
  incentiveTotal: { fontSize: 18, fontWeight: '800', color: '#166534' },
  incentiveSlabRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 6, flexWrap: 'wrap' },
  incentiveSlabLabel: { fontSize: 9, fontWeight: '700', color: '#166534', letterSpacing: 0.5, textTransform: 'uppercase' },
  incentiveSlabValue: { fontSize: 11, fontWeight: '700', color: '#166534', backgroundColor: '#DCFCE7', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4 },
  incentiveSlabHint: { fontSize: 10, color: '#166534', opacity: 0.75 },
  incentiveBreak: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  incentiveBreakItem: { fontSize: 10, color: '#166534', fontWeight: '600' },
  // Common pool payout block
  poolBlock: {
    marginTop: 12, padding: 12, borderRadius: 10,
    backgroundColor: '#F5F3FF', borderWidth: 1, borderColor: '#DDD6FE',
  },
  poolHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  poolTitle: { fontSize: 11, fontWeight: '800', color: '#6D28D9', letterSpacing: 0.8, textTransform: 'uppercase' },
  poolHint: { fontSize: 10.5, color: '#6D28D9', opacity: 0.85, marginTop: 4, lineHeight: 15 },
  poolTotalRow: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    marginTop: 10, paddingTop: 9, borderTopWidth: 1, borderTopColor: '#DDD6FE',
  },
  poolTotalLbl: { fontSize: 11, fontWeight: '800', color: '#166534' },
  poolNote: { fontSize: 10.5, color: '#166534', fontWeight: '600', marginTop: 8, lineHeight: 15, backgroundColor: '#DCFCE7', padding: 8, borderRadius: 8 },
  poolFinalised: { fontSize: 10.5, color: '#166534', fontWeight: '700', marginTop: 8, lineHeight: 15, backgroundColor: '#DCFCE7', padding: 8, borderRadius: 8 },
  poolPending: { fontSize: 10.5, color: '#92400E', fontWeight: '600', marginTop: 8, lineHeight: 15, backgroundColor: '#FEF3C7', padding: 8, borderRadius: 8 },
  // Branch leaderboard
  lbCard: {
    marginHorizontal: 16, marginBottom: 16, backgroundColor: Colors.cardBackground,
    borderRadius: 12, padding: 14, borderWidth: 1, borderColor: Colors.border,
  },
  lbHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  lbTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  lbSub: { fontSize: 11, color: Colors.textSecondary, marginBottom: 10 },
  lbRow: {
    flexDirection: 'row', alignItems: 'center', paddingVertical: 9,
    borderBottomWidth: 1, borderBottomColor: '#F1F1F4', gap: 10,
  },
  lbRowMe: { backgroundColor: '#FFF0F5', borderRadius: 8, paddingHorizontal: 8, borderBottomColor: 'transparent' },
  lbRankBadge: { width: 26, height: 26, borderRadius: 999, alignItems: 'center', justifyContent: 'center' },
  lbRankText: { fontSize: 12, fontWeight: '800' },
  lbDelta: { fontSize: 10, fontWeight: '800', minWidth: 26, textAlign: 'center' },
  lbName: { flex: 1, fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  lbAch: { fontSize: 13, fontWeight: '800', minWidth: 52, textAlign: 'right' },
  lbWt: { fontSize: 11, color: Colors.textSecondary, fontWeight: '600', minWidth: 70, textAlign: 'right' },
  lbEmpty: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic', paddingVertical: 8 },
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
  promoSummary: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 5, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 4 },
  promoSummaryText: { flex: 1, fontSize: 10, color: '#92400E', lineHeight: 14 },
  promoTagRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 3, flexWrap: 'wrap' },
  promoTag: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderRadius: 8, paddingHorizontal: 6, paddingVertical: 1 },
  promoTagText: { fontSize: 9, fontWeight: '700', color: '#B45309' },
  promoTagHint: { fontSize: 9, color: '#92400E', flexShrink: 1 },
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
  monthNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginHorizontal: 16, marginBottom: 12, paddingHorizontal: 8, paddingVertical: 8, backgroundColor: UI.tile, borderRadius: 999, borderWidth: 1, borderColor: UI.tileBorder},
  monthArrow: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center', backgroundColor: UI.page },
  monthArrowDisabled: { opacity: 0.35 },
  monthLabelWrap: { alignItems: 'center', flex: 1 },
  monthLabel: { fontSize: 15, fontWeight: '800', color: UI.ink, letterSpacing: 0.3 },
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
  // Compare-to-Peers — anonymous branch median marker on each trend bar.
  peerMarker: {
    position: 'absolute', left: -2, right: -2, height: 2,
    backgroundColor: '#6B7280', opacity: 0.7, borderRadius: 1,
  },
  peerToggle: {
    flexDirection: 'row', alignItems: 'center', gap: 4, marginBottom: 8,
    paddingHorizontal: 8, paddingVertical: 4, backgroundColor: '#F3F4F6',
    borderRadius: 999, alignSelf: 'flex-start',
  },
  peerToggleText: { fontSize: 10, fontWeight: '600', color: Colors.textSecondary },
  peerToggleHint: { fontSize: 9, color: Colors.textSecondary, fontStyle: 'italic' },
  // Per-stream incentive breakdown — small inline rows so the dirham
  // symbol can render alongside the AED amount.
  incentiveBreakRow: { flexDirection: 'row', alignItems: 'center' },
  // GP buckets (compact employee view) — anonymised coaching summary
  // that replaces the per-bill list. Three colour-coded tiles, optional
  // returns suffix line.
  gpBuckets: { gap: 6 },
  gpBucket: {
    borderRadius: 10, padding: 10, borderWidth: 1, gap: 6,
  },
  gpBucketHealthy: { backgroundColor: '#F0FDF4', borderColor: '#BBF7D0' },
  gpBucketBorderline: { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' },
  gpBucketLosing: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  gpBucketHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  gpDot: { width: 8, height: 8, borderRadius: 4 },
  gpBucketLabel: { fontSize: 12, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.2 },
  gpBucketRange: { fontSize: 10, fontWeight: '600', color: Colors.textSecondary, marginLeft: 'auto' },
  gpBucketCount: { fontSize: 22, fontWeight: '800', color: Colors.textPrimary, lineHeight: 24 },
  gpBucketCountLbl: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary, marginBottom: 3 },
  gpBucketSum: { fontSize: 10, fontWeight: '600', color: Colors.textSecondary },
  gpBucketReturns: { fontSize: 10, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 2 },
  // 6-month achievement sparkline — personal-slope visualisation that
  // sits above the 3-month payout chart on the My Performance card.
  achBlock: {
    marginTop: 10, marginBottom: 8, padding: 10, borderRadius: 10,
    backgroundColor: '#F8FAFC', borderWidth: 1, borderColor: '#E2E8F0',
  },
  achHeader: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    marginBottom: 4,
  },
  achTitle: {
    fontSize: 11, fontWeight: '700', color: Colors.textPrimary,
    textTransform: 'uppercase', letterSpacing: 0.4,
  },
  achDeltaPill: {
    flexDirection: 'row', alignItems: 'center', gap: 3,
    paddingHorizontal: 7, paddingVertical: 2, borderRadius: 999,
  },
  achDeltaText: { fontSize: 10, fontWeight: '800' },
  achLabels: {
    flexDirection: 'row', justifyContent: 'space-between',
    paddingHorizontal: 4, marginTop: 2,
  },
  achLabel: {
    fontSize: 8, color: Colors.textSecondary, fontWeight: '600',
    textAlign: 'center', flex: 1,
  },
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
  const [poolPayout, setPoolPayout] = useState<any | null>(null);
  const [booksClosed, setBooksClosed] = useState<{ year: number; month: number } | null>(null);
  const [leaderboard, setLeaderboard] = useState<any | null>(null);
  // Compare-to-Peers — anonymous branch trend overlay on the 3-month chart.
  // Persists across month-offset changes; the user explicitly toggles it
  // on/off via the chart header. Default: off (privacy-by-default).
  const [showPeers, setShowPeers] = useState(false);
  const [peerTrend, setPeerTrend] = useState<any | null>(null);

  // Month navigation — capped to 3 months back per policy. Employees
  // shouldn't be browsing arbitrary historical data, just verifying the
  // last quarter's payouts.
  const today = React.useMemo(() => new Date(), []);
  const MAX_MONTHS_BACK = 3;
  const [monthOffset, setMonthOffset] = useState(0);  // 0 = current, -1 = last month, ...
  const [myScheme, setMyScheme] = useState<any>(null);  // pt.380
  const viewDate = React.useMemo(() => {
    const d = new Date(today.getFullYear(), today.getMonth() + monthOffset, 1);
    return d;
  }, [today, monthOffset]);
  const month = viewDate.getMonth() + 1;
  const year = viewDate.getFullYear();
  const canGoPrev = monthOffset > -(MAX_MONTHS_BACK - 1);
  const canGoNext = monthOffset < 0;

  const loadSeq = React.useRef(0);
  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    const seq = ++loadSeq.current;  // ignore a slower, older month's response arriving after a newer one

    // Month-specific data only — refetched on every month change. Kept small
    // so navigating months stays fast (heavy month-independent trends live in
    // loadStatic below and DON'T refetch per month).
    try {
      const [dashboardRes, billsRes, specialDutyRes, poolPayoutRes, leaderboardRes, mySchemeRes] = await Promise.all([
        api.get(`/sales-dashboard/v2/dashboard?employee_id=${user.employee_id}&period=month&year=${year}&month=${month}`).catch(() => ({ data: null })),
        api.get(`/sales-dashboard/my-bills/${user.employee_id}?year=${year}&month=${month}&limit=30`).catch(() => ({ data: null })),
        api.get(`/special-duty/monthly-total/${user.employee_id}?year=${year}&month=${month}`).catch(() => ({ data: null })),
        api.get(`/incentive-pool/my-pool-payout/${user.employee_id}?year=${year}&month=${month}&requester_id=${user.employee_id}`).catch(() => ({ data: null })),
        api.get(`/incentive-pool/leaderboard/${user.employee_id}?year=${year}&month=${month}&requester_id=${user.employee_id}`).catch(() => ({ data: null })),
        // pt.380 — my scheme enrolments (new monthly instalment value) vs my scheme target + overdue customers
        api.get(`/scheme-targets/my?employee_id=${user.employee_id}&year=${year}&month=${month}`).catch(() => ({ data: null })),
      ]);
      if (seq !== loadSeq.current) return;
      setMyPerf(dashboardRes.data?.my_data || null);
      setMyScheme(mySchemeRes.data || null);
      setMyBills(billsRes.data || null);
      setSpecialDuty(specialDutyRes.data || null);
      setPoolPayout(poolPayoutRes.data || null);
      setLeaderboard(leaderboardRes.data || null);
    } catch (error) {
      console.error('Error loading incentives (month):', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, year, month]);

  // Month-INDEPENDENT data — scheme summaries + the 6-month achievement
  // sparkline + 3-month peer trend. These are relative/annual windows that do
  // NOT change when the user flips between recent months, so we load them once
  // (per employee + year) instead of on every month navigation. This is the
  // fix for "selecting previous month takes long" — the heavy 6-month summary
  // (which fans out to 6 dashboard aggregations) no longer refetches per month.
  const loadStatic = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const [summaryRes, schemesRes, ytdRes, peerRes, booksRes] = await Promise.all([
        api.get(`/scheme-incentives/summary/${user.employee_id}`).catch(() => ({ data: null })),
        api.get(`/scheme-incentives?employee_id=${user.employee_id}`).catch(() => ({ data: [] })),
        api.get(`/sales-dashboard/my-incentive-summary/${user.employee_id}?year=${year}&months_back=6`).catch(() => ({ data: null })),
        api.get(`/sales-dashboard/branch-incentive-trend/${user.employee_id}?months_back=3`).catch(() => ({ data: null })),
        api.get('/incentive-pool/books-closed').catch(() => ({ data: null })),
      ]);
      setSummary(summaryRes.data);
      setSchemes(schemesRes.data || []);
      setYtdSummary(ytdRes.data || null);
      setPeerTrend(peerRes.data || null);
      setBooksClosed(booksRes.data?.closed_through || null);
    } catch (error) {
      console.error('Error loading incentives (static):', error);
    }
  }, [user?.employee_id, year]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    loadStatic();
  }, [loadStatic]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
    loadStatic();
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

  // Open the employee's OWN incentive slip PDF for the selected month. Opens a
  // direct backend URL (the endpoint enforces self-only access) so the staff
  // member can view / share their private 75% breakdown themselves.
  const downloadMySlip = () => {
    if (!user?.employee_id) return;
    const base = (api.defaults.baseURL || '').replace(/\/$/, '');
    const url = `${base}/incentive-pool/incentive-slip/${user.employee_id}?year=${year}&month=${month}&requester_id=${user.employee_id}&format=pdf`;
    Linking.openURL(authedUrl(url)).catch(() => {});
  };

  if (loading) {
    return (
      <ScreenShell title="My Incentives" sub="Track your earnings & rewards" pad={0}>
        <View style={[styles.loadingContainer, styles.loadingCard]}>
          <ActivityIndicator size="large" color={UI.accent} />
          <Text style={styles.loadingText}>Loading your incentives...</Text>
        </View>
      </ScreenShell>
    );
  }

  return (
    <ScreenShell title="My Incentives" sub="Track your earnings & rewards" refreshing={refreshing} onRefresh={onRefresh} pad={0} testID="incentives-screen">

        {/* Non-pool roles (HR / HOD) — clarify zeros are expected, not a bug. */}
        {['hr', 'hod'].includes(String(user?.role || '').toLowerCase()) && (
          <View style={personalStyles.poolNote} data-testid="incentive-not-in-pool-note">
            <Ionicons name="information-circle" size={16} color="#2563EB" />
            <Text style={personalStyles.poolNoteText}>
              Your role isn't part of the sales incentive pool, so figures here stay at 0 — this is expected, not a bug.
            </Text>
          </View>
        )}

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
            myScheme={myScheme}
            my={myPerf}
            month={month}
            specialDuty={specialDuty}
            history={ytdSummary?.months}
            peerHistory={peerTrend?.months}
            showPeers={showPeers}
            onTogglePeers={() => setShowPeers(s => !s)}
            poolPayout={poolPayout}
            monthClosed={!!booksClosed && (year * 100 + month) <= (booksClosed.year * 100 + booksClosed.month)}
          />
        )}

        {/* pt.595 — my mistakes: warnings used, fines taken from this month's incentive, the rest carried */}
        <MyFinesCard year={year} month={month} />

        {/* Branch leaderboard — peers ranked by GP achievement %, weight-only
            (no AED sales value exposed to peers). */}
        {leaderboard && <BranchLeaderboard data={leaderboard} />}

        {/* This month's bills — strictly personal timeline. */}
        {myBills && <MyBillsTimeline data={myBills} compactMode={(user?.role || 'employee') === 'employee'} />}

        {(summary || ytdSummary) ? (
          <>
            {/* Summary Cards — Total Earned combines the scheme incentive
                (existing) with the cumulative sales-incentive payout over
                the last 3 months. Without the latter, this card sat at
                AED 0 for every salesperson with no scheme. */}
            <View style={styles.summaryGrid}>
              <View style={styles.summaryCard}>
                <View style={[styles.summaryDot, { backgroundColor: '#10B981' }]} />
                <Text style={styles.summaryLabel}>Total Earned</Text>
                <Aed
                  amount={(summary?.gross_incentive_earned || 0) + (ytdSummary?.total_earned || 0)}
                  size={22}
                  bold
                  color={UI.ink}
                />
                {(ytdSummary?.total_earned || 0) > 0 && (
                  <View style={{flexDirection:'row', alignItems:'center', marginTop:3, flexWrap:'wrap'}}>
                    <Text style={styles.summarySub}>incl. </Text>
                    <DirhamSymbol size={9} color={Colors.textSecondary} />
                    <Text style={styles.summarySub}> {Number(ytdSummary.total_earned).toLocaleString()} sales incentive</Text>
                  </View>
                )}
              </View>
              <View style={styles.summaryCard}>
                <View style={[styles.summaryDot, { backgroundColor: '#3B82F6' }]} />
                <Text style={styles.summaryLabel}>Paid</Text>
                <Aed amount={summary?.total_paid || 0} size={22} bold color={UI.ink} />
              </View>
              <View style={styles.summaryCard}>
                <View style={[styles.summaryDot, { backgroundColor: '#F59E0B' }]} />
                <Text style={styles.summaryLabel}>Pending</Text>
                <Aed amount={summary?.pending_amount || 0} size={22} bold color={UI.ink} />
              </View>
              <View style={styles.summaryCard}>
                <View style={[styles.summaryDot, { backgroundColor: '#6366F1' }]} />
                <Text style={styles.summaryLabel}>Balance</Text>
                <Aed amount={summary?.balance_to_pay || 0} size={22} bold color={UI.ink} />
              </View>
            </View>

            <DownloadOnly><TouchableOpacity
              onPress={downloadMySlip}
              style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginTop: 4, marginBottom: 16, marginHorizontal: 16, minHeight: 46, borderRadius: 12, borderWidth: 1.5, borderColor: UI.accent, backgroundColor: UI.tile }}
              testID="download-my-slip-btn" data-testid="download-my-slip-btn"
            >
              <Ionicons name="document-text-outline" size={17} color={UI.accent} />
              <Text style={{ color: UI.accent, fontWeight: '700', fontSize: 14 }}>Download my incentive slip ({MONTH_NAMES[month]})</Text>
            </TouchableOpacity></DownloadOnly>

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
            {summary && summary.eligible_amount > 0 && (
              <View style={styles.eligibleCard}>
                <Ionicons name="checkmark-circle" size={24} color="#10B981" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={styles.eligibleLabel}>Eligible to Receive</Text>
                  <Aed amount={summary.eligible_amount} size={22} bold color="#10B981" />
                </View>
              </View>
            )}

            {/* Negative Deductions Warning */}
            {summary && summary.negative_deductions > 0 && (
              <View style={[styles.eligibleCard, { backgroundColor: '#FEE2E2', borderColor: '#FECACA' }]}>
                <Ionicons name="warning" size={24} color="#EF4444" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={[styles.eligibleLabel, { color: '#B91C1C' }]}>Deductions</Text>
                  <View style={{flexDirection:'row', alignItems:'center'}}>
                    <Text style={{fontSize:22, fontWeight:'800', color:'#EF4444'}}>-</Text>
                    <Aed amount={summary.negative_deductions} size={22} bold color="#EF4444" />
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

    </ScreenShell>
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
    flexGrow: 1,
    flexBasis: '45%',
    padding: 16,
    borderRadius: 14,
    backgroundColor: UI.tile,
    borderWidth: 1,
    borderColor: UI.tileBorder,
    gap: 4,
  },
  summaryDot: { position: 'absolute', top: 16, right: 16, width: 10, height: 10, borderRadius: 5 },
  loadingCard: { backgroundColor: UI.tile, borderRadius: 14, borderWidth: 1, borderColor: UI.tileBorder, marginHorizontal: 16, paddingVertical: 50 },
  summaryLabel: {
    fontSize: 13,
    color: UI.muted,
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
    backgroundColor: UI.tile,
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: UI.tileBorder,
  },
  statsTitle: {
    fontSize: 16,
    fontWeight: '800',
    color: UI.ink,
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
    fontWeight: '800',
    color: UI.ink,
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
    borderColor: UI.tileBorder,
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
    paddingVertical: 40,
    paddingHorizontal: 20,
    marginHorizontal: 16,
    backgroundColor: UI.tile,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: UI.tileBorder,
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
    backgroundColor: UI.tile,
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: UI.tileBorder,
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
