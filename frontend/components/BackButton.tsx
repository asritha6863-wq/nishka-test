import React from 'react';
import { TouchableOpacity, Text, StyleSheet, View, ViewStyle } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

interface BackButtonProps {
  onPress?: () => void;
  label?: string;
  variant?: 'default' | 'light';
  style?: ViewStyle;
  testID?: string;
}

/**
 * Unified Back Button for Nishka One.
 * Use this on every non-tab screen to ensure a consistent look and navigation behaviour.
 * - default: Deep Plum arrow on Whisper-White circular chip (works on light backgrounds)
 * - light:   White arrow on translucent chip (use inside dark/branded headers)
 */
/** Set by page frames whose dark header already has Back (HrShell): a plain back arrow inside the page is then not drawn twice.
 *  An arrow with its own onPress (e.g. "close this detail") is always kept. */
export const InPageFrame = React.createContext(false);

export function BackButton({ onPress, label, variant = 'default', style, testID }: BackButtonProps) {
  const router = useRouter();
  const framed = React.useContext(InPageFrame);
  if (framed && !onPress) return null;

  const handlePress = () => {
    if (onPress) {
      onPress();
    } else {
      try {
        // @ts-ignore - canGoBack exists on expo-router's router
        if (router.canGoBack && router.canGoBack()) {
          router.back();
        } else {
          router.replace('/(tabs)');
        }
      } catch {
        router.back();
      }
    }
  };

  const isLight = variant === 'light';
  const iconColor = isLight ? '#FFFFFF' : Colors.textPrimary;
  const chipStyle = isLight ? styles.chipLight : styles.chip;
  const labelStyle = isLight ? styles.labelLight : styles.label;

  return (
    <TouchableOpacity
      onPress={handlePress}
      style={[styles.container, style]}
      testID={testID || 'back-button'}
      accessibilityLabel="Go back"
      accessibilityRole="button"
      activeOpacity={0.7}
      hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
    >
      <View style={chipStyle}>
        <Ionicons name="arrow-back" size={20} color={iconColor} />
      </View>
      {label ? <Text style={labelStyle}>{label}</Text> : null}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  chip: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: Colors.primaryDark,
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.08,
    shadowRadius: 2,
    elevation: 1,
  },
  chipLight: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.18)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.35)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  label: {
    fontSize: 15,
    color: Colors.textPrimary,
    fontWeight: '600',
  },
  labelLight: {
    fontSize: 15,
    color: '#FFFFFF',
    fontWeight: '600',
  },
});

export default BackButton;
