import React from 'react';
import { TouchableOpacity, Text, StyleSheet, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

interface BackButtonProps {
  onPress?: () => void;
  label?: string;
}

export function BackButton({ onPress, label }: BackButtonProps) {
  const router = useRouter();
  
  const handlePress = () => {
    if (onPress) {
      onPress();
    } else {
      router.back();
    }
  };

  return (
    <TouchableOpacity 
      onPress={handlePress} 
      style={styles.container}
      data-testid="back-button"
      activeOpacity={0.7}
    >
      <Ionicons name="arrow-back" size={22} color={Colors.textPrimary} />
      {label && <Text style={styles.label}>{label}</Text>}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    padding: 8,
    borderRadius: 8,
  },
  label: {
    fontSize: 15,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
});
