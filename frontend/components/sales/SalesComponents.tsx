import React, { useState, useEffect } from 'react';
import { View, Text, ScrollView, TouchableOpacity, Modal } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';
import { s } from './sales.styles';
import { formatNum, DhValue } from './salesShared';

// Purity Table Component — renders a clean table for karat-level or article-level profit/discount data
// pt.297 — Gold GP % colour tiers (green / amber / red per karat, from Settings → GP Thresholds)
export const GOLD_GP_TIER_COLORS: Record<string, { text: string; bg: string }> = {
  green: { text: '#15803D', bg: '#DCFCE7' },
  amber: { text: '#B45309', bg: '#FEF3C7' },
  red:   { text: '#B91C1C', bg: '#FEE2E2' },
};

function PurityTable({tableType, data}: {tableType: string; data: any[]}) {
  if (!data || data.length === 0) return null;
  const isGold = tableType === 'gold';
  const isStuddedArticle = tableType === 'studded_article';
  const headerBg = '#F8F9FB';
  const headerColor = '#64748B';

  if (isStuddedArticle) {
    // Calculate totals for studded article table
    const totals = data.reduce((acc: any, row: any) => ({
      profit: (acc.profit || 0) + (row.profit || 0),
      discount: (acc.discount || 0) + (row.discount || 0),
    }), {});

    return (
      <View style={{marginVertical:6, marginLeft:8, borderRadius:8, borderWidth:1, borderColor:'#E5E7EB', overflow:'hidden'}} data-testid="purity-table-studded_article">
        <View style={{flexDirection:'row', backgroundColor:headerBg, paddingVertical:7, paddingHorizontal:6}}>
          <Text style={{flex:2.2, fontSize:9, fontWeight:'700', color:headerColor}}>Article</Text>
          <Text style={{flex:1.5, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>GP</Text>
          <Text style={{flex:1.3, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Discount</Text>
          <Text style={{flex:1.3, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Disc %</Text>
          <Text style={{flex:1.1, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Net Disc%</Text>
        </View>
        {data.map((row: any, i: number) => {
          const label = row.special_label || '-';
          const showSpecial = label !== '-';
          return (
            <View key={row.purity} style={{flexDirection:'row', paddingVertical:7, paddingHorizontal:6, borderTopWidth:1, borderTopColor:'#F3F4F6', backgroundColor: i % 2 === 0 ? '#FFFFFF' : '#FAFBFC'}} data-testid={`purity-row-${row.purity}`}>
              <Text style={{flex:2.2, fontSize:10, fontWeight:'700', color:'#1A1A2E'}} numberOfLines={1}>{row.purity}</Text>
              <DhValue value={`AED ${formatNum(row.profit)}`} style={{flex:1.5, fontSize:10, fontWeight:'600', color:'#1565C0', textAlign:'right'}} />
              <DhValue value={`AED ${formatNum(row.discount)}`} style={{flex:1.3, fontSize:10, fontWeight:'600', color:'#DC2626', textAlign:'right'}} />
              <Text style={{flex:1.3, fontSize:9, fontWeight:'500', color: showSpecial && (row.special_pct || 0) > 0 ? '#D97706' : '#94A3B8', textAlign:'right'}}>
                {showSpecial ? `${label} ${(row.special_pct || 0).toFixed(1)}%` : '-'}
              </Text>
              <Text style={{flex:1.1, fontSize:9, fontWeight:'500', color: (row.net_discount_pct || 0) > 0 ? '#DC2626' : '#94A3B8', textAlign:'right'}}>{(row.net_discount_pct || 0).toFixed(1)}%</Text>
            </View>
          );
        })}
        {data.length > 1 && (
          <View style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:6, borderTopWidth:2, borderTopColor:'#CBD5E1', backgroundColor:'#F0F4F8'}} data-testid="purity-row-total">
            <Text style={{flex:2.2, fontSize:10, fontWeight:'800', color:'#1A1A2E'}}>TOTAL</Text>
            <DhValue value={`AED ${formatNum(totals.profit)}`} style={{flex:1.5, fontSize:10, fontWeight:'700', color:'#1565C0', textAlign:'right'}} />
            <DhValue value={`AED ${formatNum(totals.discount)}`} style={{flex:1.3, fontSize:10, fontWeight:'700', color:'#DC2626', textAlign:'right'}} />
            <Text style={{flex:1.3, fontSize:9, fontWeight:'500', color:'#94A3B8', textAlign:'right'}}></Text>
            <Text style={{flex:1.1, fontSize:9, fontWeight:'500', color:'#94A3B8', textAlign:'right'}}></Text>
          </View>
        )}
      </View>
    );
  }

  // Gold / Studded purity tables
  const labelHeader = 'Purity';
  const profitHeader = isGold ? 'Making GP' : 'GP';
  const pctHeader = isGold ? 'Making %' : '';

  // Calculate totals
  const totals = data.reduce((acc: any, row: any) => ({
    making_profit: (acc.making_profit || 0) + (isGold ? (row.making_profit || 0) : (row.profit || 0)),
    stone_profit: (acc.stone_profit || 0) + (row.stone_profit || 0),
    total_profit: (acc.total_profit || 0) + (row.total_profit || 0),
    discount: (acc.discount || 0) + (row.discount || 0),
  }), {});
  // Weighted average for making % and discount %
  const totalMakingPct = data.length > 0 ? data.reduce((s: number, r: any) => s + (r.making_pct || 0) * (isGold ? (r.making_profit || 0) : (r.profit || 0)), 0) / (totals.making_profit || 1) : 0;
  // pt.296 — Gold GP % = (Making GP + Stone GP) / Net Sales; total = Σ GP / Σ Net
  const totalNet = data.reduce((s: number, r: any) => s + (r.net_amount || 0), 0);
  const totalGoldGpPct = totalNet > 0 ? ((totals.total_profit || 0) / totalNet) * 100 : 0;
  const totalDiscPct = data.length > 0 ? data.reduce((s: number, r: any) => s + (r.discount_pct || 0) * (r.discount || 0), 0) / (totals.discount || 1) : 0;

  return (
    <View style={{marginVertical:6, marginLeft:16, borderRadius:8, borderWidth:1, borderColor:'#E5E7EB', overflow:'hidden'}} testID={`purity-table-${tableType}`} data-testid={`purity-table-${tableType}`}>
      <View style={{flexDirection:'row', backgroundColor:headerBg, paddingVertical:7, paddingHorizontal:8}}>
        <Text style={{flex:1.2, fontSize:10, fontWeight:'700', color:headerColor}}>{labelHeader}</Text>
        <Text style={{flex:1.8, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>{profitHeader}</Text>
        {isGold && <Text style={{flex:1.5, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Stone GP</Text>}
        {isGold && <Text style={{flex:1.5, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Total GP</Text>}
        <Text style={{flex:1.2, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>{pctHeader}</Text>
        {isGold && <Text style={{flex:1.2, fontSize:10, fontWeight:'700', color:'#B7791F', textAlign:'right'}}>Gold GP %</Text>}
        <Text style={{flex:1.5, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Discount</Text>
        <Text style={{flex:1, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Disc. %</Text>
      </View>
      {data.map((row: any, i: number) => (
        <View key={row.purity} style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:8, borderTopWidth:1, borderTopColor:'#F3F4F6', backgroundColor: i % 2 === 0 ? '#FFFFFF' : '#FAFBFC'}} data-testid={`purity-row-${row.purity}`}>
          <Text style={{flex:1.2, fontSize:11, fontWeight:'700', color:'#1A1A2E'}}>{row.purity}</Text>
          <DhValue value={`AED ${formatNum(isGold ? row.making_profit : row.profit)}`} style={{flex:1.8, fontSize:11, fontWeight:'600', color:'#1565C0', textAlign:'right'}} />
          {isGold && (
            <View style={{flex:1.5, alignItems:'flex-end', justifyContent:'center'}} testID={`stone-gp-${row.purity}`} data-testid={`stone-gp-${row.purity}`}>
              {Math.abs(row.stone_profit || 0) > 0.005
                ? <DhValue value={`AED ${formatNum(row.stone_profit)}`} style={{fontSize:11, fontWeight:'600', color:'#0F766E'}} />
                : <Text style={{fontSize:11, fontWeight:'600', color:'#9CA3AF'}}>—</Text>}
            </View>
          )}
          {isGold && (
            <View style={{flex:1.5, alignItems:'flex-end', justifyContent:'center'}} testID={`total-gp-${row.purity}`} data-testid={`total-gp-${row.purity}`}>
              <DhValue value={`AED ${formatNum(row.total_profit)}`} style={{fontSize:11, fontWeight:'700', color:'#1A1A2E'}} />
            </View>
          )}
          <Text style={{flex:1.2, fontSize:10, fontWeight:'500', color:'#6B7280', textAlign:'right'}}>{isGold ? `${(row.making_pct || 0).toFixed(1)}%` : ''}</Text>
          {isGold && (
            <View style={{flex:1.2, alignItems:'flex-end'}}>
              <Text
                style={{fontSize:10, fontWeight:'700', textAlign:'right', paddingHorizontal:5, paddingVertical:1, borderRadius:4,
                  color: GOLD_GP_TIER_COLORS[row.gp_tier as string]?.text || '#B7791F',
                  backgroundColor: GOLD_GP_TIER_COLORS[row.gp_tier as string]?.bg || 'transparent'}}
                testID={`gold-gp-pct-${row.purity}`} data-testid={`gold-gp-pct-${row.purity}`}
                {...({ dataSet: { tier: row.gp_tier || 'none' } } as any)}
              >{`${(row.gp_pct || 0).toFixed(1)}%`}</Text>
            </View>
          )}
          <DhValue value={`AED ${formatNum(row.discount)}`} style={{flex:1.5, fontSize:11, fontWeight:'600', color:'#DC2626', textAlign:'right'}} />
          <Text style={{flex:1, fontSize:10, fontWeight:'500', color:'#DC2626', textAlign:'right'}}>{(row.discount_pct || 0).toFixed(1)}%</Text>
        </View>
      ))}
      {data.length > 1 && (
        <View style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:8, borderTopWidth:2, borderTopColor:'#CBD5E1', backgroundColor:'#F0F4F8'}} data-testid="purity-row-total">
          <Text style={{flex:1.2, fontSize:11, fontWeight:'800', color:'#1A1A2E'}}>TOTAL</Text>
          <DhValue value={`AED ${formatNum(totals.making_profit)}`} style={{flex:1.8, fontSize:11, fontWeight:'700', color:'#1565C0', textAlign:'right'}} />
          {isGold && (
            <View style={{flex:1.5, alignItems:'flex-end', justifyContent:'center'}} testID="stone-gp-total" data-testid="stone-gp-total">
              {Math.abs(totals.stone_profit || 0) > 0.005
                ? <DhValue value={`AED ${formatNum(totals.stone_profit)}`} style={{fontSize:11, fontWeight:'700', color:'#0F766E'}} />
                : <Text style={{fontSize:11, fontWeight:'700', color:'#9CA3AF'}}>—</Text>}
            </View>
          )}
          {isGold && (
            <View style={{flex:1.5, alignItems:'flex-end', justifyContent:'center'}} testID="total-gp-total" data-testid="total-gp-total">
              <DhValue value={`AED ${formatNum(totals.total_profit)}`} style={{fontSize:11, fontWeight:'800', color:'#1A1A2E'}} />
            </View>
          )}
          <Text style={{flex:1.2, fontSize:10, fontWeight:'600', color:'#6B7280', textAlign:'right'}}>{isGold ? `${totalMakingPct.toFixed(1)}%` : ''}</Text>
          {isGold && <Text style={{flex:1.2, fontSize:10, fontWeight:'800', color:'#B7791F', textAlign:'right'}} testID="gold-gp-pct-total" data-testid="gold-gp-pct-total">{`${totalGoldGpPct.toFixed(1)}%`}</Text>}
          <DhValue value={`AED ${formatNum(totals.discount)}`} style={{flex:1.5, fontSize:11, fontWeight:'700', color:'#DC2626', textAlign:'right'}} />
          <Text style={{flex:1, fontSize:10, fontWeight:'600', color:'#DC2626', textAlign:'right'}}>{totalDiscPct.toFixed(1)}%</Text>
        </View>
      )}
    </View>
  );
}


// ===== SUB COMPONENTS =====
function KpiCard({label,value,color,sub,fullWidth}:{label:string;value:string;color:string;sub?:string;fullWidth?:boolean}) {
  return (
    <View style={[s.kpiCard, fullWidth && {width:'100%'}, {borderLeftWidth:3, borderLeftColor:color}]}>
      <Text style={[s.kpiLabel,{color,fontWeight:'700'}]}>{label.toUpperCase()}</Text>
      <DhValue value={value} style={[s.kpiValue,{color}]} />
      {sub ? <Text style={s.kpiSub}>{sub}</Text> : null}
    </View>
  );
}

function MiniMetric({label,value,color}:{label:string;value:string;color:string}) {
  return (
    <View style={s.miniMetric}>
      <Text style={s.miniMetricLbl}>{label}</Text>
      <DhValue value={value} style={[s.miniMetricVal,{color}]} />
    </View>
  );
}

function TargetProgressRow({label, actual, target, pct}:{label:string; actual:number; target:number; pct:number}) {
  // Achievement tone — same thresholds used elsewhere on the dashboard.
  const tone = pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
  const fillPct = Math.min(Math.max(pct, 0), 100);
  return (
    <View style={s.targetProgRow}>
      <View style={s.targetProgHeader}>
        <Text style={s.targetProgLabel}>{label}</Text>
        <Text style={[s.targetProgPct, {color: tone}]}>{Math.round(pct)}%</Text>
      </View>
      <View style={s.targetProgBg}>
        <View style={[s.targetProgFill, {width: `${fillPct}%`, backgroundColor: tone}]} />
      </View>
      <Text style={s.targetProgValues}>
        AED {formatNum(actual)} <Text style={s.targetProgOf}>of AED {formatNum(target)}</Text>
      </Text>
    </View>
  );
}

/**
 * Incentive Forecast — friendly nudge showing the GP/sales required to unlock
 * the next slab. Re-uses the backend `next_slab` + `gp_needed_for_next_slab`
 * + `sales_needed_for_next_slab` so the maths is single-sourced.
 */
function IncentiveForecast({my, avgBill}:{my:any; avgBill:number}) {
  const next = my.next_slab || {};
  const nextLo = next.min_achievement ?? 0;
  const nextHi = next.max_achievement;
  const nextRate = next.gold_per_gm ?? next.gold_fills_per_gm ?? 0;
  const currRate = my.incentive?.slab_applied?.gold_per_gm ?? my.incentive?.slab_applied?.gold_fills_per_gm ?? 0;
  const uplift = Math.max(0, nextRate - currRate);
  // Prefer the metric the salesperson is being measured on.
  const basis = my.forecast_basis === 'gp' ? 'GP' : 'sales';
  const needAmt = basis === 'GP' ? (my.gp_needed_for_next_slab || 0) : (my.sales_needed_for_next_slab || 0);
  const billsEst = (avgBill > 0 && my.sales_needed_for_next_slab > 0)
    ? Math.max(1, Math.ceil((my.sales_needed_for_next_slab || 0) / avgBill))
    : 0;
  return (
    <View style={s.forecastBlock} data-testid="my-forecast-block">
      <View style={s.forecastHeader}>
        <Ionicons name="rocket" size={14} color="#92400E" />
        <Text style={s.forecastTitle}>Next Slab Unlock</Text>
        <Text style={s.forecastSlabPill}>
          {nextHi == null ? `${nextLo}%+` : `${nextLo}%–${nextHi}%`}
        </Text>
      </View>
      <Text style={s.forecastHeadline}>
        AED {formatNum(needAmt)} more in {basis}
      </Text>
      <Text style={s.forecastSubline}>
        to unlock {nextRate} AED/gm gold
        {uplift > 0 ? ` (+${uplift.toFixed(2)} from your current ${currRate})` : ''}
      </Text>
      {billsEst > 0 && (
        <Text style={s.forecastHint}>
          ~{billsEst} more {billsEst === 1 ? 'bill' : 'bills'} at your average AED {formatNum(avgBill)}/bill.
        </Text>
      )}
    </View>
  );
}

function TrendChart({data}:{data:any[]}) {
  const items = data;
  const maxVal = Math.max(...items.map(d => d.amount||0), 1);
  const barH = 100;
  return (
    <View style={s.chartWrap}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View style={{flexDirection:'row',alignItems:'flex-end',gap:3,height:barH+30,paddingHorizontal:4}}>
          {items.map((d,i) => {
            const h = Math.max((d.amount/maxVal)*barH, 2);
            const dateStr = d.date ? d.date.substring(8,10)+'/'+d.date.substring(5,7) : '';
            return (
              <View key={i} style={{alignItems:'center',width:32}}>
                <Text style={{fontSize:8,color:Colors.textSecondary,marginBottom:2}}>{formatNum(d.amount)}</Text>
                <View style={{width:20,height:h,backgroundColor:d.amount>0?'#C04365':'#E5E7EB',borderRadius:4}}/>
                <Text style={{fontSize:8,color:Colors.textSecondary,marginTop:3}}>{dateStr}</Text>
              </View>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
}

function TargetCard({data, onTap}:{data:any; onTap?: () => void}) {
  // The team has moved to GP-driven targets. When a salesperson row has only
  // gp_target set (sales target = 0), we show GP-vs-GP comparison instead of
  // sales-vs-sales — otherwise the card would render "Target: AED 0" and a
  // 0% bar even though the salesperson has hit 100%+ of their GP target.
  // Priority: prefer GP comparison when gp_target > 0 and sales target = 0.
  const hasGpTarget = (data.gp_target || 0) > 0;
  const hasSalesTarget = (data.target || 0) > 0;
  const useGp = hasGpTarget && !hasSalesTarget;
  const target = useGp ? (data.gp_target || 0) : (data.target || 0);
  const actual = useGp ? (data.gp_actual || 0) : (data.actual || 0);
  // v212.8 (18/05/2026): full-month (un-prorated) target. When the active
  // period is "custom" the backend prorates `target` to the selected slice
  // (e.g. 4 days out of 31 → 12.9% of monthly). Showing only the prorated
  // value confused users — they saw 16K on mobile vs 112K on the portal
  // and asked "what target is uploaded?". The fix surfaces BOTH numbers
  // when proration is active, with an explicit "Monthly: …" caption.
  const targetFull = useGp ? (data.gp_target_full ?? data.gp_target ?? 0) : (data.target_full ?? data.target ?? 0);
  const isProrated = targetFull > 0 && Math.abs(targetFull - target) > 0.5;
  // v213.51 — User feedback: drop the "(GP)" suffix from the row header
  // ("please remove gp in that employee name"). The bar colour + actual/
  // target numbers already convey whether GP or Sales mode is active —
  // adding "(GP)" to every name was redundant clutter on small screens.
  const labelSuffix = '';
  const pct = target > 0 ? Math.round((actual/target)*100) : 0;
  // Visual bar stays clamped to 0..100% — going wider would distort the
  // layout. The TEXT shows the real percentage (no cap), so directors can
  // see "595%" instead of misleadingly "200%". User feedback (14/05/2026):
  // "why there is capping of 200%".
  const barPct = Math.min(Math.max(pct, 0), 100);
  const barColor = pct >= 100 ? '#22c55e' : pct >= 70 ? '#f59e0b' : '#ef4444';
  const gap = target - actual;
  // Display name with employee code prefix when available — user asked for
  // "emp code not by name". Format: "046 — SAMBASIVA PAILA".
  //
  // v213.51 — Trim full names to FIRST TWO WORDS ("name for only 2 words")
  // so card rows stay scannable. "SAYYED BINIYAMIN KEEKOTTE MADATHINGAL"
  // → "SAYYED BINIYAMIN".
  const code = (data.employee_code || '').trim();
  const _nameParts = String(data.name || '').trim().split(/\s+/);
  const _shortName = _nameParts.slice(0, 2).join(' ');
  const displayName = code ? `${code} — ${_shortName}` : _shortName;
  // "Source: <months> · uploaded <date> by <uploader>" caption — answers
  // the user's audit question "from where the target is getting calculated?"
  const monthsList: number[] = useGp ? (data.gp_target_months || []) : (data.sales_target_months || []);
  const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const monthsText = monthsList.length > 0
    ? monthsList.map((m: number) => monthNames[m-1]).join(', ')
    : '';
  const uploadedAt = data.last_updated_at ? formatDateDDMMYYYY(data.last_updated_at) : '';
  const uploadedBy = data.uploaded_by || '';
  const sourceParts: string[] = [];
  if (monthsText) sourceParts.push(`Source: ${monthsText}`);
  if (uploadedAt) sourceParts.push(`uploaded ${uploadedAt}`);
  if (uploadedBy) sourceParts.push(`by ${uploadedBy}`);
  const sourceLabel = sourceParts.join(' · ');
  return (
    <TouchableOpacity
      style={s.targetCard}
      onPress={onTap}
      disabled={!onTap}
      activeOpacity={onTap ? 0.7 : 1}
    >
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:6}}>
        <Text style={[s.targetName, {flex:1, marginRight:8}]} numberOfLines={1} ellipsizeMode="tail">{displayName}{labelSuffix}</Text>
        {!!data.is_silver && (
          <View style={{backgroundColor:'#E2E8F0',borderRadius:999,paddingHorizontal:7,paddingVertical:2,marginRight:6}} testID="target-silver-tag">
            <Text style={{fontSize:9,fontWeight:'800',color:'#334155',letterSpacing:0.5}}>SILVER COUNTER</Text>
          </View>
        )}
        <View style={{flexDirection:'row',alignItems:'center'}}>
          <Text style={[s.targetPct,{color:barColor}]}>{pct}%</Text>
          {onTap && (
            <Text style={{fontSize:14,color:'#94A3B8',marginLeft:6}}>›</Text>
          )}
        </View>
      </View>
      <View style={s.targetBarBg}>
        <View style={[s.targetBarFill,{width:`${barPct}%`,backgroundColor:barColor}]}/>
      </View>
      <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:4}}>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.targetLabel}>Target: </Text><DhValue value={`AED ${formatNum(target)}`} style={s.targetLabel} /></View>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.targetLabel}>Actual: </Text><DhValue value={`AED ${formatNum(actual)}`} style={s.targetLabel} /></View>
        <Text style={[s.targetLabel,{color: gap>0?'#ef4444':'#22c55e',fontWeight:'600' as any}]}>
          {gap > 0 ? `Gap: ${formatNum(gap)}` : `Over: ${formatNum(Math.abs(gap))}`}
        </Text>
      </View>
      {hasSalesTarget && hasGpTarget && (() => {
        // pt.389 — when a store (e.g. the Silver counter) has BOTH a sales and a GP target, show the GP line too
        const gt = data.gp_target || 0; const ga = data.gp_actual || 0; const gpct = Math.round((ga / gt) * 100);
        const gcol = gpct >= 100 ? '#22c55e' : gpct >= 70 ? '#f59e0b' : '#ef4444';
        const gFull = data.gp_target_full ?? gt; const gPro = gFull > 0 && Math.abs(gFull - gt) > 0.5;
        return (
          <View style={{marginTop:5}} testID={`target-gp-line-${code || data.name}`}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <Text style={{fontSize:10,color:'#475569',fontWeight:'800'}}>GROSS PROFIT</Text>
              <Text style={{fontSize:11,fontWeight:'800',color:gcol}}>{gpct}%</Text>
            </View>
            <View style={[s.targetBarBg,{height:4,marginTop:3}]}>
              <View style={[s.targetBarFill,{height:4,width:`${Math.min(Math.max(gpct,0),100)}%`,backgroundColor:gcol}]}/>
            </View>
            <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:3,flexWrap:'wrap'}}>
              <Text style={{fontSize:10,color:'#475569'}}>Target: <Text style={{fontWeight:'700',color:'#1A1A2E'}}>AED {formatNum(gt)}</Text>{gPro ? `  (monthly AED ${formatNum(gFull)})` : ''}</Text>
              <Text style={{fontSize:10,color:'#475569'}}>Actual: <Text style={{fontWeight:'700',color:'#1A1A2E'}}>AED {formatNum(ga)}</Text></Text>
            </View>
          </View>
        );
      })()}
      {!!sourceLabel && (
        <Text style={{fontSize:10,color:'#94A3B8',marginTop:4,fontStyle:'italic'}}>{sourceLabel}</Text>
      )}
      {isProrated && (
        <View style={{flexDirection:'row',alignItems:'center',marginTop:4,paddingTop:4,borderTopWidth:1,borderTopColor:'#F1F5F9',flexWrap:'wrap'}} data-testid="target-prorated-banner">
          <Text style={{fontSize:10,color:'#B45309',fontWeight:'700'}}>ℹ Prorated for selected dates · </Text>
          <Text style={{fontSize:10,color:'#475569',fontWeight:'600'}}>Monthly: </Text>
          <DhValue value={`AED ${formatNum(targetFull)}`} style={{fontSize:10,color:'#1A1A2E',fontWeight:'700'}} />
        </View>
      )}
      {((data.scheme_target_full || 0) > 0 || (data.scheme_actual || 0) > 0) && (() => {
        // pt.389 — Scheme AED (new monthly instalment value) vs the uploaded scheme target, pro-rated like the GP target
        const st = data.scheme_target || 0; const sa = data.scheme_actual || 0; const stFull = data.scheme_target_full || 0;
        const spct = st > 0 ? Math.round((sa / st) * 100) : 0;
        const scol = st <= 0 ? '#9E185D' : spct >= 100 ? '#22c55e' : spct >= 70 ? '#f59e0b' : '#ef4444';
        const sProrated = stFull > 0 && Math.abs(stFull - st) > 0.5;
        return (
          <View style={{marginTop:5,paddingTop:5,borderTopWidth:1,borderTopColor:'#F1F5F9'}} testID={`target-scheme-${code || data.name}`}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <Text style={{fontSize:10,color:'#9E185D',fontWeight:'800'}}>SCHEMES · {data.scheme_count || 0} new</Text>
              {st > 0 && <Text style={{fontSize:11,fontWeight:'800',color:scol}}>{spct}%</Text>}
            </View>
            {st > 0 && (
              <View style={[s.targetBarBg,{height:4,marginTop:3}]}>
                <View style={[s.targetBarFill,{height:4,width:`${Math.min(Math.max(spct,0),100)}%`,backgroundColor:scol}]}/>
              </View>
            )}
            <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:3,flexWrap:'wrap'}}>
              <Text style={{fontSize:10,color:'#475569'}}>Target: <Text style={{fontWeight:'700',color:'#1A1A2E'}}>{st > 0 ? `AED ${formatNum(st)}` : 'not set'}</Text>{sProrated ? `  (monthly AED ${formatNum(stFull)})` : ''}</Text>
              <Text style={{fontSize:10,color:'#475569'}}>Done: <Text style={{fontWeight:'700',color:'#9E185D'}}>AED {formatNum(sa)}</Text>{st > 0 ? <Text style={{color: st - sa > 0 ? '#ef4444' : '#22c55e', fontWeight:'600'}}>{st - sa > 0 ? `  Gap ${formatNum(st - sa)}` : `  Over ${formatNum(sa - st)}`}</Text> : null}</Text>
            </View>
          </View>
        );
      })()}
    </TouchableOpacity>
  );
}

// v213.101 — Person view of "Target vs Actual" grouped by branch.
// Shows a row of branch filter chips (All + each branch) and, beneath it,
// collapsible per-branch sections (e.g. "KARAMA (5)") with the salesperson
// TargetCards underneath. Tapping a person opens their Performance Review.
function TargetPersonView({persons, year, month, period}:{persons:any[]; year:number; month:number; period:string}) {
  const router = useRouter();
  const [branchFilter, setBranchFilter] = React.useState<string>('all');
  const [collapsed, setCollapsed] = React.useState<Record<string, boolean>>({});

  // Distinct branches in stable order: most-populated first, then A→Z.
  const counts: Record<string, number> = {};
  const branchOrder: string[] = [];
  persons.forEach((p) => {
    const b = p.branch || 'Unassigned';
    if (!(b in counts)) { counts[b] = 0; branchOrder.push(b); }
    counts[b] += 1;
  });
  branchOrder.sort((a, b) => (counts[b] - counts[a]) || a.localeCompare(b));

  // If the active filter no longer exists (period/branch changed), fall back to All.
  const activeFilter = (branchFilter !== 'all' && !branchOrder.includes(branchFilter)) ? 'all' : branchFilter;
  const visibleBranches = activeFilter === 'all' ? branchOrder : [activeFilter];

  const openPerson = (t: any) => {
    router.push({
      pathname: '/director/performance-review',
      params: { focus_sp: t.name, year: String(year), month: String(month) },
    });
  };

  return (
    <>
      {branchOrder.length > 1 && (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          style={{marginBottom:10}}
          contentContainerStyle={{gap:6,paddingRight:8}}
          testID="target-branch-chip-row"
        >
          <TouchableOpacity
            onPress={() => setBranchFilter('all')}
            style={[s.branchChip, activeFilter==='all'&&s.branchChipActive]}
            testID="target-branch-chip-all"
          >
            <Text style={[s.branchChipText, activeFilter==='all'&&s.branchChipTextActive]}>All ({persons.length})</Text>
          </TouchableOpacity>
          {branchOrder.map((b) => (
            <TouchableOpacity
              key={b}
              onPress={() => setBranchFilter(b)}
              style={[s.branchChip, activeFilter===b&&s.branchChipActive]}
              testID={`target-branch-chip-${b}`}
            >
              <Text style={[s.branchChipText, activeFilter===b&&s.branchChipTextActive]}>{b} ({counts[b]})</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}

      {visibleBranches.map((b) => {
        const rows = persons.filter((p) => (p.branch || 'Unassigned') === b);
        const isCollapsed = !!collapsed[b];
        return (
          <View key={b} style={{marginBottom:10}}>
            <TouchableOpacity
              onPress={() => setCollapsed(prev => ({...prev, [b]: !prev[b]}))}
              style={s.branchGroupHeader}
              testID={`target-branch-group-${b}`}
            >
              <Text style={s.branchGroupTitle}>{b} <Text style={s.branchGroupCount}>({rows.length})</Text></Text>
              <Text style={s.branchGroupChevron}>{isCollapsed ? '▸' : '▾'}</Text>
            </TouchableOpacity>
            {!isCollapsed && rows.map((t, i) => (
              <TargetCard key={i} data={t} onTap={t.name ? () => openPerson(t) : undefined} />
            ))}
          </View>
        );
      })}
    </>
  );
}


function BranchCard({data}:{data:any}) {
  return (
    <View style={s.branchCard}>
      <View style={s.branchHeader}><Text style={s.branchName}>{data.branch}</Text><Text style={s.branchTeam}>{data.salespeople_count} staff</Text></View>
      <View style={s.branchMetrics}>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.branchMetric}>Sales: </Text><DhValue value={`AED ${formatNum(data.sales_amount)}`} style={s.branchMetric} /></View>
        <View style={{flexDirection:"row",alignItems:"center",flexWrap:"wrap"}}><Text style={s.branchMetric}>GP: </Text><DhValue value={`AED ${formatNum(data.profit)}`} style={s.branchMetric} /><Text style={s.branchMetric}> | Bills: {data.bills}</Text></View>
        <Text style={[s.branchMetric,{color:'#D4A017'}]}>Weight: {data.gross_wt.toFixed(1)} gm</Text>
      </View>
    </View>
  );
}

function RankRow({data,isMe}:{data:any;isMe:boolean}) {
  const trophy = data.rank===1?'1st':data.rank===2?'2nd':data.rank===3?'3rd':`#${data.rank}`;
  return (
    <View style={[s.rankRow,isMe&&s.rankRowMe]}>
      <View style={s.rankLeft}>
        <Text style={[s.rankPos,data.rank<=3&&{color:'#D4A017',fontWeight:'800' as any}]}>{trophy}</Text>
        <View style={{flex:1}}><Text style={[s.rankName,isMe&&{color:Colors.primary}]}>{data.sales_person}</Text><Text style={s.rankBranch}>{data.branch} | {data.total_bills} bills</Text></View>
      </View>
      <View style={{alignItems:'flex-end'}}><DhValue value={`AED ${formatNum(data.total_sales)}`} style={s.rankSales} /><Text style={s.rankProfit}>GP: {formatNum(data.total_profit)}</Text></View>
    </View>
  );
}

function MultiPicker({visible,onClose,title,options,selected,onDone}:any) {
  const [sel, setSel] = React.useState<string[]>(selected);
  React.useEffect(() => { if(visible) setSel(selected); }, [visible]);
  const toggle = (k:string) => setSel(prev => prev.includes(k) ? prev.filter(x=>x!==k) : [...prev,k]);
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <TouchableOpacity style={s.modalOverlay} activeOpacity={1} onPress={onClose}>
        <View style={s.modalContent} onStartShouldSetResponder={() => true}>
          <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:12}}>
            <Text style={s.modalTitle}>{title}</Text>
            <View style={{flexDirection:'row',gap:20,alignItems:'center'}}>
              {sel.length > 0 && <TouchableOpacity onPress={() => setSel([])} style={{paddingHorizontal:8,paddingVertical:4}} testID="picker-clear"><Text style={{color:'#DC2626',fontSize:12,fontWeight:'600'}}>Clear</Text></TouchableOpacity>}
              <TouchableOpacity onPress={() => onDone(sel)} style={{paddingHorizontal:8,paddingVertical:4}} testID="picker-done"><Text style={{color:'#C04365',fontSize:14,fontWeight:'700'}}>Done</Text></TouchableOpacity>
            </View>
          </View>
          {sel.length>0 && <Text style={{fontSize:11,color:Colors.textSecondary,marginBottom:8}}>{sel.length} selected</Text>}
          <ScrollView style={{maxHeight:400}}>
            {options.map((opt:any) => {
              const active = sel.includes(opt.key);
              return (
                <TouchableOpacity key={opt.key} onPress={() => toggle(opt.key)} style={[s.modalOption,active&&s.modalOptionActive]} testID={`picker-option-${String(opt.key).replace(/\s+/g, '-').toLowerCase()}`}>
                  <View style={[s.checkBox,active&&s.checkBoxActive]}>
                    {active && <Text style={s.checkMark}>{'✓'}</Text>}
                  </View>
                  <Text style={[s.modalOptionText,active&&s.modalOptionTextActive]}>{opt.label}</Text>
                </TouchableOpacity>
              );
            })}
            {options.length===0 && <Text style={s.tapHint}>No options available</Text>}
          </ScrollView>
        </View>
      </TouchableOpacity>
    </Modal>
  );
}

function CalendarPicker({visible, onClose, title, selectedDate, onSelect}:{visible:boolean; onClose:()=>void; title:string; selectedDate:string; onSelect:(d:string)=>void}) {
  const parsedDate = selectedDate ? new Date(selectedDate) : new Date();
  const [viewYear, setViewYear] = React.useState(parsedDate.getFullYear());
  const [viewMonth, setViewMonth] = React.useState(parsedDate.getMonth());
  React.useEffect(() => {
    if (visible && selectedDate) {
      const d = new Date(selectedDate);
      setViewYear(d.getFullYear());
      setViewMonth(d.getMonth());
    }
  }, [visible, selectedDate]);
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
  const firstDayOfWeek = new Date(viewYear, viewMonth, 1).getDay();
  const days: (number|null)[] = [];
  for (let i = 0; i < firstDayOfWeek; i++) days.push(null);
  for (let i = 1; i <= daysInMonth; i++) days.push(i);
  const selDay = selectedDate ? new Date(selectedDate) : null;
  const isSelected = (d: number) => selDay && selDay.getFullYear() === viewYear && selDay.getMonth() === viewMonth && selDay.getDate() === d;
  const prevMonth = () => { if (viewMonth === 0) { setViewMonth(11); setViewYear(viewYear - 1); } else setViewMonth(viewMonth - 1); };
  const nextMonth = () => { if (viewMonth === 11) { setViewMonth(0); setViewYear(viewYear + 1); } else setViewMonth(viewMonth + 1); };
  const handleSelect = (d: number) => {
    const iso = `${viewYear}-${String(viewMonth + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    onSelect(iso);
  };
  const mNames = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  const weekDays = ['Su','Mo','Tu','We','Th','Fr','Sa'];
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.modalOverlay}>
        <View style={s.calOverlayBackdrop}>
          <TouchableOpacity style={{flex:1}} activeOpacity={1} onPress={onClose}/>
        </View>
        <View style={s.calendarContent}>
          <Text style={s.modalTitle}>{title}</Text>
          <View style={s.calNavRow}>
            <TouchableOpacity onPress={prevMonth} style={s.calNavBtn}><Text style={s.calNavText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.calMonthLabel}>{mNames[viewMonth]} {viewYear}</Text>
            <TouchableOpacity onPress={nextMonth} style={s.calNavBtn}><Text style={s.calNavText}>{'>'}</Text></TouchableOpacity>
          </View>
          <View style={s.calWeekRow}>
            {weekDays.map(w => <Text key={w} style={s.calWeekDay}>{w}</Text>)}
          </View>
          <View style={[s.calGrid,{minHeight:6*36}]}>
            {days.map((d, i) => d ? (
              <TouchableOpacity key={i} style={[s.calCell, isSelected(d) && s.calCellSelected]} onPress={() => handleSelect(d)} testID={`cal-day-${d}`}>
                <Text style={[s.calCellText, isSelected(d) && s.calCellTextSelected]}>{d}</Text>
              </TouchableOpacity>
            ) : (
              <View key={i} style={s.calCell}><Text style={s.calCellText}>{''}</Text></View>
            ))}
          </View>
          <TouchableOpacity onPress={onClose} style={s.calCloseBtn} testID="cal-cancel"><Text style={s.calCloseText}>Cancel</Text></TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

export { PurityTable, KpiCard, MiniMetric, TargetProgressRow, IncentiveForecast, TrendChart, TargetCard, TargetPersonView, BranchCard, RankRow, MultiPicker, CalendarPicker };
