import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';

// RETIRED SCREEN.
// The old "Module Access Settings" wrote to a secondary `module_permissions`
// table whose toggles were overridden by the RBAC Permission Center — causing
// the "backend vs frontend mismatch". Module access (including Walk-Ins) is now
// managed in ONE authoritative place: the Permission Center (Roles & Permissions).
export default function ModuleSettings() {
  const router = useRouter();
  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Module Access</Text>
        <View style={{ width: 40 }} />
      </View>
      <View style={styles.body}>
        <View style={styles.iconWrap}>
          <Ionicons name="shield-checkmark" size={48} color={Colors.primary} />
        </View>
        <Text style={styles.title}>Module access has moved</Text>
        <Text style={styles.sub}>
          To keep everything consistent, all module access — including Walk-Ins — is now
          managed in one place: the Permission Center. Set permissions per role there and
          they apply across the app instantly.
        </Text>
        <TouchableOpacity
          style={styles.btn}
          onPress={() => router.replace('/admin/roles-permissions')}
          data-testid="go-permission-center-btn"
        >
          <Ionicons name="arrow-forward" size={18} color="#fff" />
          <Text style={styles.btnText}>Open Permission Center</Text>
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  body: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 28 },
  iconWrap: {
    width: 96,
    height: 96,
    borderRadius: 24,
    backgroundColor: Colors.primaryLight + '30',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 20,
  },
  title: { fontSize: 22, fontWeight: '800', color: Colors.textPrimary, marginBottom: 12, textAlign: 'center' },
  sub: {
    fontSize: 14,
    color: Colors.textSecondary,
    lineHeight: 22,
    textAlign: 'center',
    maxWidth: 460,
    marginBottom: 28,
  },
  btn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    paddingHorizontal: 28,
    borderRadius: 999,
  },
  btnText: { color: '#fff', fontWeight: '700', fontSize: 16 },
});
