import React from 'react';
import { Stack } from 'expo-router';
import { Colors } from '../../constants/Colors';

export default function AdminLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: Colors.background },
      }}
    >
      <Stack.Screen name="index" />
      <Stack.Screen name="users" />
      <Stack.Screen name="forms" />
      <Stack.Screen name="settings" />
      <Stack.Screen name="reports" />
      <Stack.Screen name="excel-upload" />
      <Stack.Screen name="roles-permissions" />
      <Stack.Screen name="data-hygiene" />
      <Stack.Screen name="control" />
      <Stack.Screen name="import-users" />
    </Stack>
  );
}
