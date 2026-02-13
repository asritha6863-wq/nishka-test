import { Stack } from 'expo-router';
import { useEffect } from 'react';
import { useAuthStore } from '../store/authStore';

export default function RootLayout() {
  const loadUser = useAuthStore((state) => state.loadUser);

  useEffect(() => {
    loadUser();
  }, []);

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