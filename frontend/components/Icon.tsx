import React from 'react';
import { Ionicons } from '@expo/vector-icons';
import type { StyleProp, TextStyle } from 'react-native';
import Colors from '../constants/Colors';

/**
 * Brand-aware icon wrapper for Nishka One.
 *
 * Why this exists:
 *   • Icons across the app were repeating `size={24} color={Colors.primary}` on every call.
 *   • This wrapper gives every icon a sensible brand default and a `tone` shortcut,
 *     so switching themes or sizing in one place automatically reflects everywhere.
 *
 * Usage:
 *   <Icon name="business" />                       // 22px, textPrimary (default)
 *   <Icon name="trash-outline" tone="danger" />    // red
 *   <Icon name="checkmark-circle" tone="success" size={28} />
 *   <Icon name="close" tone="white" />             // for dark/brand surfaces
 *
 * Falls through to the underlying Ionicons component for any extra props.
 */

export type IconName = React.ComponentProps<typeof Ionicons>['name'];

export type IconTone =
  | 'primary'       // Deep rose — brand primary action
  | 'default'       // Plum on white — most body icons
  | 'muted'         // Secondary label tone
  | 'disabled'      // Low-emphasis / empty states
  | 'success'       // green
  | 'warning'       // amber
  | 'danger'        // red / destructive
  | 'info'          // blue
  | 'white'         // for tinted/dark backgrounds
  | 'inverse';      // whisper white — same as white but semantic

export interface IconProps {
  name: IconName;
  size?: number;
  tone?: IconTone;
  color?: string;                       // explicit override — wins over `tone`
  style?: StyleProp<TextStyle>;
  testID?: string;
}

const TONE_COLORS: Record<IconTone, string> = {
  primary: Colors.primary,
  default: Colors.textPrimary,
  muted: Colors.textSecondary,
  disabled: Colors.textDisabled,
  success: Colors.success,
  warning: Colors.warning,
  danger: Colors.error,
  info: Colors.info,
  white: '#FFFFFF',
  inverse: '#FFFFFF',
};

export const Icon: React.FC<IconProps> = ({
  name,
  size = 22,
  tone = 'default',
  color,
  style,
  testID,
}) => {
  const resolvedColor = color ?? TONE_COLORS[tone] ?? Colors.textPrimary;
  return (
    <Ionicons
      name={name}
      size={size}
      color={resolvedColor}
      style={style}
      testID={testID}
    />
  );
};

export default Icon;
