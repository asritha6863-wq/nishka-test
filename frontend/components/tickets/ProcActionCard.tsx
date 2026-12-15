/** The purchase request behind this ticket is fully approved and this person raises its PO → the next step, on the ticket itself. */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';

export type ProcAction = { kind: string; pr_id: string; number: string; label: string; approved_total?: number | null } | null | undefined;
const TEAL = '#0F766E';

export function ProcActionCard({ action }: { action: ProcAction }) {
  if (!action || action.kind !== 'create_po') return null;
  return (
    <View style={styles.card} testID="ticket-proc-action">
      <View style={styles.head}>
        <Ionicons name="document-text-outline" size={17} color={TEAL} />
        <Text style={styles.title}>Your turn — raise the purchase order</Text>
      </View>
      <Text style={styles.txt} testID="ticket-proc-action-label">{action.label}.</Text>
      {action.approved_total != null && (
        <Text style={styles.sub} testID="ticket-proc-action-approved">Approved amount AED {Number(action.approved_total).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} (incl. VAT) — a higher quotation is allowed, the difference is shown.</Text>
      )}
      <TouchableOpacity style={styles.btn} onPress={() => router.push(`/procurement/quote-scan?pr_id=${action.pr_id}` as any)} testID="ticket-proc-action-scan">
        <Ionicons name="scan-outline" size={16} color="#fff" /><Text style={styles.btnTxt}>Scan the supplier's quotation</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.ghost} onPress={() => router.push(`/procurement/${action.pr_id}` as any)} testID="ticket-proc-action-open">
        <Text style={styles.ghostTxt}>Open {action.number}</Text><Ionicons name="chevron-forward" size={15} color={TEAL} />
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#F0FDFA', borderRadius: 12, padding: 14, marginBottom: 14, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 14, fontWeight: '800', color: TEAL, flex: 1 },
  txt: { fontSize: 13, color: '#134E4A', lineHeight: 18, fontWeight: '600' },
  sub: { fontSize: 11.5, color: '#115E59', lineHeight: 16 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: TEAL, borderRadius: 10, paddingVertical: 12, marginTop: 6 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 4, borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#fff', borderRadius: 10, paddingVertical: 10 },
  ghostTxt: { color: TEAL, fontWeight: '800', fontSize: 13 },
});
