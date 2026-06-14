import React from 'react';
import { Stack } from 'expo-router';
import { Colors } from '../../constants/Colors';

export default function WorkflowsLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: Colors.background },
      }}
    >
      <Stack.Screen name="index" />
      <Stack.Screen name="builder" />
      <Stack.Screen name="edit" />
      <Stack.Screen name="submit" />
      <Stack.Screen name="requests" />
      <Stack.Screen name="request-detail" />
    </Stack>
  );
}
