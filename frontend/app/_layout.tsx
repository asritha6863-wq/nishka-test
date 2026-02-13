import { Stack } from 'expo-router';
import { useEffect, useState, useCallback } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator } from 'react-native';
import * as SplashScreen from 'expo-splash-screen';
import { useFonts, Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

// Keep the splash screen visible while loading fonts
SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);
  const [appIsReady, setAppIsReady] = useState(false);

  // Load Ionicons font
  const [fontsLoaded] = useFonts({
    ...Ionicons.font,
  });

  useEffect(() => {
    async function prepare() {
      try {
        await loadUser();
      } catch (e) {
        console.warn(e);
      } finally {
        setAppIsReady(true);
      }
    }
    prepare();
  }, []);

  const onLayoutRootView = useCallback(async () => {
    if (appIsReady && fontsLoaded) {
      await SplashScreen.hideAsync();
    }
  }, [appIsReady, fontsLoaded]);

  if (!appIsReady || !fontsLoaded) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background }}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  return (
    <View style={{ flex: 1 }} onLayout={onLayoutRootView}>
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
    </View>
  );
}