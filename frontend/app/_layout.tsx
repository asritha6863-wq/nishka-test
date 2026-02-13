import { Stack } from 'expo-router';
import { useEffect, useState } from 'react';
import { useAuthStore } from '../store/authStore';
import { View, ActivityIndicator } from 'react-native';
import * as Font from 'expo-font';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);
  const [fontsLoaded, setFontsLoaded] = useState(false);

  useEffect(() => {
    async function loadFonts() {
      try {
        await Font.loadAsync(Ionicons.font);
        setFontsLoaded(true);
      } catch (e) {
        console.warn('Font loading error:', e);
        setFontsLoaded(true); // Continue anyway
      }
    }
    loadUser();
    loadFonts();
  }, []);

  if (!fontsLoaded) {
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: Colors.background }}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </View>
    );
  }

  return (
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
  );
}