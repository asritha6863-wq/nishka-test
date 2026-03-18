import { Stack } from 'expo-router';
import { useEffect, useState, useCallback } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator, Image, StyleSheet, Platform } from 'react-native';
import { useFonts } from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import * as SplashScreen from 'expo-splash-screen';
import Colors from '../constants/Colors';

const LOGO_URL = 'https://static.prod-images.emergentagent.com/jobs/ad7d127f-61b2-44cb-83dc-c1a69c0808ed/images/84ed1ce9e38de5290ca99b58bd8f145d1995ceaad506b4c2e067b92d4d3dd73f.png';

// Prevent auto-hiding splash screen
SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);
  
  // Load Ionicons font
  const [fontsLoaded, fontError] = useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    loadUser();
  }, []);

  useEffect(() => {
    if (fontsLoaded || fontError) {
      SplashScreen.hideAsync().catch(() => {});
    }
  }, [fontsLoaded, fontError]);

  if (!fontsLoaded && !fontError) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background }}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  return (
    <View style={{ flex: 1 }}>
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="login" />
        <Stack.Screen name="fill-form" />
        <Stack.Screen name="review-form" />
        <Stack.Screen name="hr/create-form" />
        <Stack.Screen name="hr/create-user" />
        <Stack.Screen name="hr/departments" />
        <Stack.Screen name="hr/forms" />
        <Stack.Screen name="hr/edit-form" />
        <Stack.Screen name="hr/publish-form" />
        <Stack.Screen name="hr/comparison-preview" />
        <Stack.Screen name="hr/store-targets" />
        <Stack.Screen name="hr/score-dashboard" />
        <Stack.Screen name="director/distribute-targets" />
      </Stack>
      {/* Company Logo Watermark */}
      <View style={styles.watermarkContainer} pointerEvents="none">
        <Image 
          source={{ uri: LOGO_URL }}
          style={styles.watermarkImage}
          resizeMode="contain"
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  watermarkContainer: {
    position: 'absolute',
    bottom: 100,
    right: 20,
    zIndex: 1,
    opacity: 0.06,
  },
  watermarkImage: {
    width: 100,
    height: 100,
  },
});