import React from 'react';
import { View, Text, TouchableOpacity, Image, StyleSheet } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';
import { DIRHAM_ICON, DIRHAM_ASPECT, dirhamHeight } from '../DirhamSymbol';
// Render "AED 1,234.56" style strings with the Dirham glyph instead of the "AED" text.
function DhValue({value, style}:{value:string; style?:any}) {
  // v211 (15/05/2026): Fix for the Đ-glyph spreading away from the
  // value in flex rows (user-reported in the Gross Profit Breakdown
  // modal — "Đ" stuck to the left edge of the Making GP column while
  // "173.6K" floated at the right edge of the same cell). The bug
  // was that the inner Text still carried `flex` and `textAlign:right`
  // — so React Native gave the Text element the full column width
  // and shoved the value to its right edge, while the Image sat
  // pinned at flex-start of the outer View.
  //
  // Fix: layout props (flex / width / margins / textAlign) now live
  // exclusively on the outer View; typography (color / fontSize /
  // fontWeight) lives on the inner Text — and we strip the layout
  // keys from the Text style so the Image + Text render as a tight
  // unit anchored by the outer View's `justifyContent`.
  const flat = StyleSheet.flatten(style) || {};
  const m = typeof value === 'string' ? value.match(/^AED\s+(.*)$/) : null;
  const fontSize = (flat.fontSize as number) || 14;
  const h = dirhamHeight(fontSize);   // pt.351 — sign as tall as the digits, on the baseline
  const color = (flat.color as string) || '#1A1A2E';
  if (!m) return <Text style={style} numberOfLines={1}>{value}</Text>;
  const layoutKeys = ['flex', 'width', 'minWidth', 'maxWidth', 'marginRight',
                      'marginLeft', 'marginHorizontal', 'marginVertical',
                      'margin', 'paddingHorizontal', 'paddingLeft',
                      'paddingRight', 'alignSelf', 'textAlign'];
  const textAlign = flat.textAlign || 'left';
  const justify = textAlign === 'right' ? 'flex-end'
                 : textAlign === 'center' ? 'center' : 'flex-start';
  const outerStyle: any = {flexDirection: 'row', alignItems: 'baseline', justifyContent: justify};
  const innerTextStyle: any = {...flat};
  for (const k of layoutKeys) {
    if (flat[k] !== undefined) outerStyle[k] = flat[k];
    delete innerTextStyle[k];
  }
  return (
    <View style={outerStyle}>
      <Image source={DIRHAM_ICON} style={{width: h*DIRHAM_ASPECT, height: h, tintColor: color, resizeMode: 'contain', marginRight: 4}} />
      <Text style={innerTextStyle} numberOfLines={1}>{m[1]}</Text>
    </View>
  );
}

/* v213.32 (19/05/2026): single source-of-truth for the summary-card design.
 * Used across BreakdownModal headline (L1), purityDrill (L2), categoryDrill
 * (L3), productDrill (L3 alt) and stockDrill totals (L4). Before this
 * extraction the same ~3-line JSX was inlined 16+ times; tweaking the
 * design meant editing 16 places.
 *
 * Props:
 *   - color: tint for the left border + value text (e.g. #1565C0)
 *   - label: uppercased card title (e.g. "Total Weight")
 *   - value: simple string (renders inside a styled Text). For richer
 *     content (e.g. <DhValue/> for AED amounts) pass `valueElement`.
 *   - size: value fontSize. 15 = L3/L4 default, 16 = L2, 18 = L1 headline.
 *   - valueElement: full JSX override (used for AED amounts via DhValue
 *     since DhValue manages its own typography).
 */
function SummaryCard({color, label, value, size = 15, valueElement}: {
  color: string;
  label: string;
  value?: string;
  size?: number;
  valueElement?: React.ReactNode;
}) {
  return (
    <View style={{flex:1,minWidth:0,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:color}}>
      <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>{label}</Text>
      {valueElement ?? (
        <Text style={{fontSize:size,fontWeight:'800',color,marginTop:2}} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.6}>
          {value}
        </Text>
      )}
    </View>
  );
}

/* v213.33 (19/05/2026): shared header for the categoryDrill / productDrill /
 * purityDrill modals. Same structure: blue back chevron + bold title (left,
 * flex), pink "Close" link (right). Only title typography varies between
 * the 3 levels. stockDrill is intentionally NOT covered here — its header
 * has different paddings, dark colours, and a toolkit attached below; the
 * cost of parameterising for one outlier would defeat the dedup goal.
 *
 * Note: the back chevron goes to the level's own dismiss handler (one level
 * up the funnel), while the Close link short-circuits the whole modal stack
 * to the parent's `onClose` (back to the main dashboard).
 */
function DrillModalHeader({
  title,
  titleFontSize = 14,
  titleNumberOfLines = 2,
  onBack,
  onClose,
  backTestId,
}: {
  title: string;
  titleFontSize?: number;
  titleNumberOfLines?: number;
  onBack: () => void;
  onClose: () => void;
  backTestId: string;
}) {
  return (
    <View style={{backgroundColor:'#FFFFFF',paddingTop:48,paddingBottom:16,paddingHorizontal:16,borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
        <TouchableOpacity onPress={onBack} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid={backTestId}>
          <Text style={{color:'#1565C0',fontSize:18,fontWeight:'700',marginRight:8}}>{'<'}</Text>
          <Text style={{color:'#1A1A2E',fontSize:titleFontSize,fontWeight:'700'}} numberOfLines={titleNumberOfLines}>{title}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={onClose} data-testid="breakdown-close">
          <Text style={{color:'#C04365',fontSize:14,fontWeight:'600',marginLeft:12}}>Close</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

/* v213.36 (19/05/2026): tiny inline sparkline used inside Velocity Radar
 * drill category cards. Renders a 6-month pcs polyline so buyers can spot
 * whether a category dropped sharply (fading), wobbled (slow), or
 * stair-stepped up (gem) at a glance — without needing a second drill.
 *
 *   - series:  array of {month, pcs, amount}
 *   - color:   stroke colour (usually mirrors the parent supplier tier:
 *              red=fading, amber=slow, green=gem; falls back to blue when
 *              no parent tier is known)
 *   - W/H:     compact default 56×16 — fits beside the share% pill
 *
 * Returns null when fewer than 2 non-zero points exist (a flat 0-series is
 * visually noise and just adds clutter).
 */
function MiniSparkline({ series, color = '#1565C0', W = 56, H = 16 }: {
  series: Array<{pcs: number}> | undefined | null;
  color?: string;
  W?: number;
  H?: number;
}) {
  if (!series || series.length < 2) return null;
  const vals = series.map(s => Number(s?.pcs ?? 0));
  const nonZero = vals.filter(v => v > 0);
  if (nonZero.length < 2) return null;
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = (max - min) || 1;
  const step = W / (vals.length - 1);
  const points = vals.map((v, i) => {
    const x = i * step;
    // 2-pt vertical inset so the stroke doesn't clip on the top/bottom edge
    const y = H - ((v - min) / span) * (H - 4) - 2;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  return (
    <Svg width={W} height={H} data-testid="velocity-drill-sparkline">
      <Polyline points={points} stroke={color} strokeWidth={1.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

function formatNum(n: number) {
  if (!n && n!==0) return '0';
  if (Math.abs(n)>=1000000) return (n/1000000).toFixed(2)+'M';
  if (Math.abs(n)>=1000) return (n/1000).toFixed(1)+'K';
  return n.toLocaleString(undefined,{minimumFractionDigits:0,maximumFractionDigits:2});
}

export { DhValue, SummaryCard, DrillModalHeader, MiniSparkline, formatNum };
