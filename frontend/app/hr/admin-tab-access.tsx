import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';

// Web-aware alert (Alert.alert no-ops on react-native-web).
const notify = (msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(msg);
};

export default function AdminTabAccess() {
  const user = useAuthStore((s) => s.user);
  const isFullAccess =
    (user?.role || '').toLowerCase() === 'superadmin' || String(user?.employee_id || '') === '007';

  const [allowedIds, setAllowedIds] = useState<string[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const [accRes, usersRes] = await Promise.all([
        api.get('/settings/admin-tab-access'),
        api.get('/users'),
      ]);
      const ids = accRes.data?.employee_ids;
      setAllowedIds(Array.isArray(ids) ? ids.map((x: any) => String(x)) : []);
      setUsers(Array.isArray(usersRes.data) ? usersRes.data : []);
    } catch {
      setAllowedIds([]);
      setUsers([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isFullAccess) load();
    else setLoading(false);
  }, [isFullAccess, load]);

  const userMap = useMemo(() => {
    const m: Record<string, any> = {};
    users.forEach((u) => { if (u.employee_id) m[String(u.employee_id)] = u; });
    return m;
  }, [users]);

  const addable = useMemo(() => {
    const q = search.trim().toUpperCase();
    return users
      .filter((u) => u.employee_id && !allowedIds.includes(String(u.employee_id)) && u.is_active !== false)
      .filter((u) =>
        !q ||
        String(u.name || '').toUpperCase().includes(q) ||
        String(u.employee_id || '').toUpperCase().includes(q)
      )
      .slice(0, 30);
  }, [users, allowedIds, search]);

  const addId = (id: string) => {
    const s = String(id).trim();
    if (s && !allowedIds.includes(s)) setAllowedIds((p) => [...p, s]);
    setSearch('');
  };
  const removeId = (id: string) => setAllowedIds((p) => p.filter((x) => x !== id));

  const save = async () => {
    setSaving(true);
    try {
      await api.put('/settings/admin-tab-access', {
        employee_ids: allowedIds,
        actor_employee_id: user?.employee_id,
        actor_role: user?.role,
      });
      notify('Admin tab access saved. Affected users see the change on their next app refresh.');
    } catch (e: any) {
      notify(e?.response?.data?.detail || 'Failed to save. Only SuperAdmin or owner (007) can change this.');
    } finally {
      setSaving(false);
    }
  };

  if (!isFullAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Admin Tab Access</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.centerFill}>
          <Ionicons name="lock-closed" size={56} color={Colors.textSecondary} />
          <Text style={styles.deniedTitle}>Access Restricted</Text>
          <Text style={styles.deniedText}>Only SuperAdmin or the owner can manage Admin tab access.</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Admin Tab Access</Text>
          <Text style={styles.headerSub}>Who can see the Admin (⚙️) tab</Text>
        </View>
        <TouchableOpacity
          style={[styles.saveBtn, saving && { opacity: 0.6 }]}
          onPress={save}
          disabled={saving}
          testID="admin-tab-save"
          data-testid="admin-tab-save"
        >
          {saving ? (
            <ActivityIndicator size="small" color={Colors.white} />
          ) : (
            <Text style={styles.saveBtnText}>Save</Text>
          )}
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 14, paddingBottom: 60 }}>
          <View style={styles.noteCard}>
            <Ionicons name="information-circle-outline" size={16} color={Colors.info} />
            <Text style={styles.noteText}>
              SuperAdmin always sees the Admin tab. The employees below get it too. Everyone else (incl. other COO / Chairman / MD / Director) does not.
            </Text>
          </View>

          <Text style={styles.sectionTitle}>Allowed employees ({allowedIds.length})</Text>
          {allowedIds.length === 0 ? (
            <Text style={styles.emptyText}>No employees added — only SuperAdmin can see the Admin tab.</Text>
          ) : (
            <View style={styles.chipWrap}>
              {allowedIds.map((id) => {
                const u = userMap[id];
                return (
                  <View key={id} style={styles.allowChip} testID={`admin-allow-${id}`}>
                    <Text style={styles.allowChipText}>
                      {id}{u?.name ? ` — ${String(u.name).split(/\s+/).slice(0, 2).join(' ')}` : ''}
                    </Text>
                    <TouchableOpacity
                      onPress={() => removeId(id)}
                      testID={`admin-remove-${id}`}
                      data-testid={`admin-remove-${id}`}
                      hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
                    >
                      <Ionicons name="close-circle" size={18} color={Colors.primaryDark} />
                    </TouchableOpacity>
                  </View>
                );
              })}
            </View>
          )}

          <Text style={[styles.sectionTitle, { marginTop: 22 }]}>Add an employee</Text>
          <View style={styles.searchBox}>
            <Ionicons name="search" size={16} color={Colors.textSecondary} />
            <TextInput
              style={styles.searchInput}
              placeholder="Search by name or ID…"
              placeholderTextColor={Colors.textDisabled}
              value={search}
              onChangeText={setSearch}
              testID="admin-add-search"
              data-testid="admin-add-search"
            />
          </View>
          <View style={{ marginTop: 8 }}>
            {addable.map((u) => (
              <TouchableOpacity
                key={u.employee_id}
                style={styles.addRow}
                onPress={() => addId(String(u.employee_id))}
                testID={`admin-add-${u.employee_id}`}
                data-testid={`admin-add-${u.employee_id}`}
              >
                <View style={{ flex: 1 }}>
                  <Text style={styles.addName}>{u.name || 'Unknown'}</Text>
                  <Text style={styles.addMeta}>{u.employee_id} · {(u.role || '').toUpperCase()} · {u.branch_id || '—'}</Text>
                </View>
                <Ionicons name="add-circle" size={22} color={Colors.success} />
              </TouchableOpacity>
            ))}
            {search.trim().length > 0 && addable.length === 0 && (
              <Text style={styles.emptyText}>No matching active employees.</Text>
            )}
          </View>
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    gap: 8,
  },
  headerTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  saveBtn: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 18,
    paddingVertical: 9,
    borderRadius: 10,
    minWidth: 64,
    alignItems: 'center',
  },
  saveBtnText: { color: Colors.white, fontWeight: '700', fontSize: 13 },
  centerFill: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 24 },
  deniedTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary, marginTop: 14 },
  deniedText: { fontSize: 13, color: Colors.textSecondary, marginTop: 6, textAlign: 'center' },
  noteCard: {
    flexDirection: 'row',
    gap: 8,
    backgroundColor: '#2196F310',
    borderRadius: 10,
    padding: 12,
    marginBottom: 18,
    alignItems: 'flex-start',
  },
  noteText: { flex: 1, fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },
  emptyText: { fontSize: 13, color: Colors.textSecondary, fontStyle: 'italic' },
  chipWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  allowChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: Colors.primaryLighter,
    borderRadius: 18,
    paddingLeft: 12,
    paddingRight: 8,
    paddingVertical: 7,
  },
  allowChipText: { fontSize: 12, fontWeight: '700', color: Colors.primaryDark },
  searchBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingHorizontal: 10,
    gap: 6,
  },
  searchInput: { flex: 1, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary },
  addRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 12,
    marginBottom: 8,
  },
  addName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  addMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
});
