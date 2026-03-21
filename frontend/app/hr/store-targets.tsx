import React, { useEffect } from 'react';
import { View, Text, ActivityIndicator, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { Colors } from '../../constants/Colors';

// This page has been replaced by sales-targets.tsx
// Redirect to the new proper Sales Targets page for Gold, Diamond, Scheme targets
export default function StoreTargets() {
  const router = useRouter();
  
  useEffect(() => {
    // Redirect to the proper sales targets page
    router.replace('/hr/sales-targets');
  }, []);
  
  return (
    <View style={styles.container}>
      <ActivityIndicator size="large" color={Colors.primary} />
      <Text style={styles.text}>Redirecting to Sales Targets...</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background },
  text: { marginTop: 16, color: Colors.textSecondary, fontSize: 14 },
});
