import React, { useEffect } from 'react';
import { View, Text, StyleSheet, ActivityIndicator } from 'react-native';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../store/authStore';
import Colors from '../constants/Colors';

export default function Index() {
  const router = useRouter();
  const { user, isLoading, isLoggedOut } = useAuthStore();

  useEffect(() => {
    // careers.<company-domain> is the public jobs site: its root opens /careers and never the staff login
    if (typeof window !== 'undefined' && window.location?.hostname?.toLowerCase().startsWith('careers.')) {
      router.replace('/careers' as any);
      return;
    }
    if (!isLoading) {
      // If user explicitly logged out, always go to login
      if (isLoggedOut || !user) {
        router.replace('/login');
      } else {
        router.replace('/(tabs)');
      }
    }
  }, [user, isLoading, isLoggedOut]);

  return (
    <View style={styles.container}>
      <ActivityIndicator size="large" color="#D4AF37" />
      <Text style={styles.text}>Career Compass</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: {
    marginTop: 16,
    fontSize: 24,
    fontWeight: 'bold',
    color: '#D4AF37',
  },
});