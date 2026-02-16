import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

export default function ExcelUpload() {
  const router = useRouter();
  const portalUrl = `${api.defaults.baseURL}/portal`;

  const openPortal = () => {
    if (Platform.OS === 'web') {
      window.open(portalUrl, '_blank');
    } else {
      Linking.openURL(portalUrl);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()}>
          <Text style={{ fontSize: 20, fontWeight: 'bold', color: Colors.primary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Excel Upload</Text>
      </View>
      <View style={styles.content}>
        <Text style={{ fontSize: 48, textAlign: 'center', marginBottom: 16 }}>📊</Text>
        <Text style={styles.title}>Data Management Portal</Text>
        <Text style={styles.desc}>Upload Targets, Sales & Attendance data via the web portal</Text>
        <TouchableOpacity style={styles.openBtn} onPress={openPortal}>
          <Text style={styles.openBtnText}>Open Web Portal</Text>
        </TouchableOpacity>
        <Text style={styles.hint}>Opens in your browser - best used on desktop</Text>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 20, fontWeight: 'bold', color: Colors.textPrimary },
  content: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 40 },
  title: { fontSize: 22, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  desc: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24 },
  openBtn: { backgroundColor: Colors.primary, paddingHorizontal: 32, paddingVertical: 16, borderRadius: 12 },
  openBtnText: { color: Colors.white, fontSize: 18, fontWeight: 'bold' },
  hint: { fontSize: 12, color: Colors.textDisabled, marginTop: 12 },
});
