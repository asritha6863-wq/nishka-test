// Reusable Dirham symbol component — replaces the literal text "AED" across the app.
// Usage:
//   <Dirham amount={1234.56} />                -> [glyph] 1,234.56
//   <Dirham amount={1234.56} decimals={0} />   -> [glyph] 1,235
//   <Dirham amount="54.0K" style={{fontSize:14}} /> -> [glyph] 54.0K (pre-formatted)
//   <Dirham raw />                             -> just the glyph (for inline legends/labels)
import React from 'react';
import { Image, Text, View, StyleSheet } from 'react-native';
import { DIRHAM_ICON, DIRHAM_ASPECT, dirhamHeight } from './DirhamSymbol';

type Props = {
  amount?: number | string;
  decimals?: number;
  style?: any;         // style for the outer text
  iconSize?: number;    // pixel height of the glyph
  color?: string;       // text + icon tint
  raw?: boolean;        // render only the glyph (no amount)
  prefix?: string;      // optional text before amount (e.g. "-" for negative)
};

function fmt(n: number, decimals = 2): string {
  if (Number.isNaN(n)) return '0.00';
  return n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

export default function Dirham({ amount, decimals = 2, style, iconSize, color, raw, prefix }: Props) {
  // Derive icon height from the style's fontSize if not explicitly set
  const flatStyle = StyleSheet.flatten(style) || {};
  const fontSize = (flatStyle.fontSize as number) || 14;
  // pt.351 — the sign is exactly as tall as the digits and sits on the baseline
  const h = iconSize ?? dirhamHeight(fontSize);
  const tint = color || (flatStyle.color as string) || '#1A1A2E';

  const rendered = typeof amount === 'number' ? fmt(amount, decimals) : amount;

  if (raw) {
    return <Image source={DIRHAM_ICON} style={{ width: h * DIRHAM_ASPECT, height: h, tintColor: tint, resizeMode: 'contain' }} />;
  }

  return (
    <View style={{ flexDirection: 'row', alignItems: 'baseline' }}>
      <Image
        source={DIRHAM_ICON}
        style={{ width: h * DIRHAM_ASPECT, height: h, tintColor: tint, resizeMode: 'contain', marginRight: 3 }}
      />
      <Text style={[style, { color: tint }]}>{prefix || ''}{rendered}</Text>
    </View>
  );
}

// Named helper for strings (returns "AED X,XXX.XX" for places that cannot use JSX, e.g., Alert strings)
export function dhText(amount: number, decimals = 2): string {
  return `AED ${fmt(amount, decimals)}`;
}
