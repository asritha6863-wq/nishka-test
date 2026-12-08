import React from 'react';
import { Stack } from 'expo-router';
import { Colors } from '../../constants/Colors';

export default function LeadershipLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: Colors.background },
      }}
    >
      <Stack.Screen name="index" />
      <Stack.Screen name="gp-alerts" />
      <Stack.Screen name="gold-analysis" />
      <Stack.Screen name="gp-trend" />
      <Stack.Screen name="discount-leaderboard" />
    </Stack>
  );
}
