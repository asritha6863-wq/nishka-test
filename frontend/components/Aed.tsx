import React from 'react';
import { View, Text, StyleProp, ViewStyle, TextStyle } from 'react-native';
import { DirhamSymbol } from './DirhamSymbol';

interface AedProps {
  amount: number | string;
  size?: number;        // symbol size — defaults match surrounding text size
  color?: string;       // shared color for both symbol & amount text
  bold?: boolean;
  style?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
  format?: (n: number) => string;
  testID?: string;
}

const defaultFormat = (n: number) =>
  Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });

/**
 * Aed — inline "[د.إ] 12,345" composite. Centralises the Dirham-symbol-as-
 * currency-marker pattern so we can swap the SVG/colour/spacing in one
 * place instead of hand-wiring `<DirhamSymbol/> <Text>{n}</Text>` per row.
 * Renders as a `flex-direction: row` View so it never breaks across lines.
 */
export const Aed: React.FC<AedProps> = ({
  amount,
  size = 12,
  color = '#111827',
  bold = false,
  style,
  textStyle,
  format,
  testID,
}) => {
  const num = typeof amount === 'string' ? parseFloat(amount) : amount;
  const txt = (format || defaultFormat)(Number.isFinite(num as number) ? (num as number) : 0);
  return (
    <View
      testID={testID}
      style={[{ flexDirection: 'row', alignItems: 'baseline' }, style]}
    >
      <DirhamSymbol size={size} color={color} />
      <Text
        style={[
          { color, marginLeft: 3, fontSize: size, fontWeight: bold ? '800' : '600' },
          textStyle,
        ]}
      >
        {txt}
      </Text>
    </View>
  );
};

export default Aed;
