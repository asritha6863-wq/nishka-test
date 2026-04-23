import React from 'react';
import { View, Text, StyleSheet, ViewStyle, TextStyle } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

/**
 * Unified Status Chip / Pill Badge for Nishka One.
 *
 * Replaces the ad-hoc `statusBadge + statusText + getStatusColor(status) + '20'`
 * pattern duplicated across Permission Center, Tickets, Audit Signoffs, HR hubs,
 * Attendance, Assessments, Forms, Scheme Performance, etc.
 *
 * Usage:
 *   <Chip status="approved" />
 *   <Chip status="pending" label="Awaiting COO" />
 *   <Chip tone="error" label="Escalated" icon="alert-circle" />
 *   <Chip tone="brand" label="New" size="sm" />
 */

type ChipTone =
  | 'neutral'
  | 'success'
  | 'warning'
  | 'error'
  | 'info'
  | 'brand'
  | 'muted';

type ChipSize = 'sm' | 'md';

interface ChipProps {
  /** Raw status string — auto-mapped to tone+label if `tone`/`label` not provided */
  status?: string;
  /** Explicit visual tone (overrides status mapping) */
  tone?: ChipTone;
  /** Display label (overrides status humanization) */
  label?: string;
  /** Optional Ionicons name rendered before the label */
  icon?: keyof typeof Ionicons.glyphMap;
  /** Render a solid coloured dot instead of an icon */
  dot?: boolean;
  size?: ChipSize;
  style?: ViewStyle;
  textStyle?: TextStyle;
  testID?: string;
}

const TONE_COLORS: Record<ChipTone, string> = {
  neutral: Colors.dustyLavender,
  success: Colors.success,
  warning: Colors.warning,
  error: Colors.error,
  info: Colors.info,
  brand: Colors.primary,
  muted: Colors.textSecondary,
};

/** Map common status strings to a tone. Case-insensitive. */
const STATUS_TONE: Record<string, ChipTone> = {
  // success
  approved: 'success',
  completed: 'success',
  active: 'success',
  resolved: 'success',
  closed: 'success',
  success: 'success',
  present: 'success',
  granted: 'success',
  paid: 'success',
  signed: 'success',
  // warning
  pending: 'warning',
  pending_approval: 'warning',
  in_progress: 'warning',
  in_review: 'warning',
  submitted: 'warning',
  overdue: 'warning',
  late: 'warning',
  awaiting: 'warning',
  escalated: 'warning',
  // error
  rejected: 'error',
  failed: 'error',
  revoked: 'error',
  absent: 'error',
  blocked: 'error',
  denied: 'error',
  // info
  open: 'info',
  new: 'info',
  scheduled: 'info',
  info: 'info',
  // neutral / muted
  draft: 'muted',
  inactive: 'muted',
  archived: 'muted',
  cancelled: 'muted',
  canceled: 'muted',
  unknown: 'neutral',
};

const humanize = (s: string): string =>
  s
    .toString()
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());

export function Chip({
  status,
  tone,
  label,
  icon,
  dot = false,
  size = 'md',
  style,
  textStyle,
  testID,
}: ChipProps) {
  const key = (status ?? '').toString().trim().toLowerCase();
  const resolvedTone: ChipTone = tone ?? STATUS_TONE[key] ?? 'neutral';
  const color = TONE_COLORS[resolvedTone];
  const text = label ?? (status ? humanize(status) : '');

  const pad = size === 'sm'
    ? { paddingHorizontal: 8, paddingVertical: 3 }
    : { paddingHorizontal: 12, paddingVertical: 6 };
  const fontSize = size === 'sm' ? 11 : 12;
  const iconSize = size === 'sm' ? 12 : 14;

  return (
    <View
      style={[
        styles.chip,
        pad,
        { backgroundColor: `${color}20` },
        style,
      ]}
      testID={testID || (status ? `chip-${key}` : 'chip')}
      accessibilityRole="text"
      accessibilityLabel={text}
    >
      {dot ? (
        <View style={[styles.dot, { backgroundColor: color }]} />
      ) : icon ? (
        <Ionicons name={icon} size={iconSize} color={color} style={styles.icon} />
      ) : null}
      {text ? (
        <Text
          style={[styles.text, { color, fontSize }, textStyle]}
          numberOfLines={1}
        >
          {text}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    borderRadius: 20,
  },
  text: {
    fontWeight: '600',
  },
  icon: {
    marginRight: 4,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    marginRight: 6,
  },
});

export default Chip;
