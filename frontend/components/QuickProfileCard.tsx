import React from 'react';
import { Modal, View, Text, TouchableOpacity, StyleSheet, Image } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

type QuickUser = {
  employee_id: string; name: string; role?: string; designation?: string;
  department?: string; branch_id?: string; profile_picture?: string | null;
};

/** Directory view of a colleague — name · designation · department · store. No private data. */
export function QuickProfileCard({ user, branchName, onClose }: { user: QuickUser | null; branchName?: string; onClose: () => void }) {
  if (!user) return null;
  const initials = (user.name || '?').split(' ').filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join('');
  const rows: [string, string, any][] = [
    ['Designation', user.designation || '—', 'briefcase-outline'],
    ['Department', user.department || '—', 'layers-outline'],
    ['Store', branchName || user.branch_id || '—', 'business-outline'],
    ['Role', (user.role || 'employee').replace(/_/g, ' ').toUpperCase(), 'ribbon-outline'],
  ];
  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <TouchableOpacity style={s.overlay} activeOpacity={1} onPress={onClose} testID="quick-profile-overlay">
        <View style={s.card} testID="quick-profile-card" data-testid="quick-profile-card">
          {user.profile_picture ? (
            <Image source={{ uri: user.profile_picture }} style={s.avatar} />
          ) : (
            <View style={[s.avatar, s.avatarFallback]}><Text style={s.avatarText}>{initials}</Text></View>
          )}
          <Text style={s.name} testID="quick-profile-name">{user.name}</Text>
          <Text style={s.id}>#{user.employee_id}</Text>
          <View style={s.rows}>
            {rows.map(([label, value, icon]) => (
              <View key={label} style={s.row}>
                <Ionicons name={icon} size={15} color={Colors.primary} />
                <Text style={s.rowLabel}>{label}</Text>
                <Text style={s.rowValue} numberOfLines={1}>{value}</Text>
              </View>
            ))}
          </View>
          <View style={s.note}>
            <Ionicons name="lock-closed-outline" size={12} color="#9A3412" />
            <Text style={s.noteText} testID="quick-profile-privacy-note">Contact & personal details are private to HR.</Text>
          </View>
          <TouchableOpacity style={s.closeBtn} onPress={onClose} testID="quick-profile-close"><Text style={s.closeText}>Close</Text></TouchableOpacity>
        </View>
      </TouchableOpacity>
    </Modal>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.55)', justifyContent: 'center', alignItems: 'center', padding: 24 },
  card: { width: '100%', maxWidth: 380, backgroundColor: '#fff', borderRadius: 18, padding: 22, alignItems: 'center' },
  avatar: { width: 72, height: 72, borderRadius: 36, marginBottom: 10 },
  avatarFallback: { backgroundColor: Colors.primary, justifyContent: 'center', alignItems: 'center' },
  avatarText: { color: '#fff', fontSize: 24, fontWeight: '800' },
  name: { fontSize: 18, fontWeight: '800', color: '#1A1A2E', textAlign: 'center' },
  id: { fontSize: 12, color: Colors.primary, fontWeight: '700', marginTop: 2, marginBottom: 14 },
  rows: { alignSelf: 'stretch', gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  rowLabel: { width: 92, fontSize: 12, color: '#6B7280', fontWeight: '600' },
  rowValue: { flex: 1, fontSize: 13.5, color: '#1A1A2E', fontWeight: '600' },
  note: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FFF7ED', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6, marginTop: 16 },
  noteText: { fontSize: 11, color: '#9A3412', fontWeight: '600' },
  closeBtn: { marginTop: 14, paddingHorizontal: 22, paddingVertical: 9, borderRadius: 999, backgroundColor: Colors.primary },
  closeText: { color: '#fff', fontWeight: '700', fontSize: 13 },
});
