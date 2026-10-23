import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export const CapsLockHint = ({ on, testID }: { on: boolean; testID: string }) => {
  if (!on) return null;
  return (
    <View style={styles.wrap} testID={testID} data-testid={testID} accessibilityRole="alert">
      <Ionicons name="arrow-up-circle-outline" size={14} color="#B45309" />
      <Text style={styles.text}>Caps Lock is on</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', alignItems: 'center', gap: 5, alignSelf: 'flex-start', marginTop: 6, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 6, paddingHorizontal: 9, paddingVertical: 3 },
  text: { fontSize: 11.5, fontWeight: '600', color: '#B45309' },
});
