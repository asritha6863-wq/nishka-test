import React from 'react';
import { View, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

// pt.538 — one box: store name, invoice number, ticket number, title, who raised / handles it
type T = { ticket_id: string; title?: string; description?: string; store_name?: string; store_id?: string; created_by_name?: string; assigned_to_name?: string; type_name?: string; payment_correction?: { invoice_no?: string } | null };

export function matchTicket(t: T, q: string): boolean {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const hay = [t.ticket_id, t.title, t.description, t.store_name, t.store_id, t.created_by_name, t.assigned_to_name, t.type_name, t.payment_correction?.invoice_no].filter(Boolean).join(' ').toLowerCase();
  return words.every((w) => hay.includes(w));
}

export function TicketSearchBox({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <View style={styles.box} testID="ticket-search">
      <Ionicons name="search" size={16} color={Colors.textSecondary} />
      <TextInput value={value} onChangeText={onChange} placeholder="Search store, invoice no., ticket no. or name" placeholderTextColor={Colors.textDisabled} style={styles.input} autoCorrect={false} autoCapitalize="none" testID="ticket-search-input" />
      {!!value && <TouchableOpacity onPress={() => onChange('')} testID="ticket-search-clear"><Ionicons name="close-circle" size={18} color={Colors.textSecondary} /></TouchableOpacity>}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 9, marginBottom: 10 },
  input: { flex: 1, fontSize: 14, color: Colors.textPrimary, paddingVertical: 0, outlineStyle: 'none' as any },
});
