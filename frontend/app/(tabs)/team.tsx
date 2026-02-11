import React from 'react';
import { View, Text, StyleSheet } from 'react-native';

export default function Team() {
  return (
    <View style={styles.container}>
      <Text style={styles.text}>Team Screen - Manager View</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
    justifyContent: 'center',
    alignItems: 'center',
  },
  text: {
    color: '#fff',
    fontSize: 18,
  },
});