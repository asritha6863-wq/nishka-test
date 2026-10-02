/**
 * pt.306 — Procurement module home (management, procurement / finance / budget / operations teams, Category & Store Heads).
 * Requests + approvals inbox (MyRequisitionsCard), approved spend (SpendCard) and the full ERP portal.
 */
import React from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Platform, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { MyRequisitionsCard } from '../../components/MyRequisitionsCard';
import { SpendCard } from '../../components/SpendCard';
import { api } from '../../services/api';

const openPortal = (route: string) => {
  const url = `${String(api.defaults.baseURL || '').replace(/\/api\/?$/, '')}${route}`;
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url).catch(() => {});
};

const LINKS = [
  { key: 'requisitions', icon: 'document-text-outline' as const, label: 'All requests', route: '/api/portal?page=procurement&route=/requisitions' },
  { key: 'approvals', icon: 'checkmark-done-outline' as const, label: 'Approvals', route: '/api/portal?page=procurement&route=/approvals' },
  { key: 'pos', icon: 'receipt-outline' as const, label: 'Purchase orders', route: '/api/portal?page=procurement&route=/purchase-orders' },
  { key: 'suppliers', icon: 'business-outline' as const, label: 'Suppliers', route: '/api/portal?page=procurement&route=/suppliers' },
];

export default function ProcurementHome() {
  return (
    <SafeAreaView style={styles.container} testID="procurement-screen">
      <View style={styles.header}>
        <BackButton testID="procurement-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Procurement</Text>
          <Text style={styles.headerSub}>Requests → approvals → purchase orders · budgets checked live</Text>
        </View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        <MyRequisitionsCard />
        <SpendCard />
        <View style={styles.links} testID="procurement-portal-links">
          {LINKS.map((l) => (
            <TouchableOpacity key={l.key} style={styles.link} onPress={() => openPortal(l.route)} testID={`procurement-link-${l.key}`}>
              <Ionicons name={l.icon} size={18} color="#0F766E" />
              <Text style={styles.linkTxt}>{l.label}</Text>
              <Ionicons name="open-outline" size={14} color={Colors.textSecondary} />
            </TouchableOpacity>
          ))}
        </View>
        <Text style={styles.note} testID="procurement-note">
          Staff hardware & software needs come through Helpdesk — IT hands them over to Procurement as a Purchase Request, and the requester's Line Manager approves the need first.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  links: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  link: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 13, paddingHorizontal: 14, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  linkTxt: { flex: 1, fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  note: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, paddingHorizontal: 4 },
});
