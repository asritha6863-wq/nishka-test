import React, { useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Modal,
  Pressable,
  Keyboard,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useNavigation, useLocalSearchParams } from 'expo-router';

import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { departmentsAPI, userAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Ionicons } from '@expo/vector-icons';

import { TopBar } from '../../components/ui/TopBar';
type DepartmentItem = {
  id: string;
  department_id: string;
  name: string;
  hod_id?: string;
  hod_name?: string;
  is_active: boolean;
  created_at?: string;
};

type UserItem = {
  employee_id: string;
  name: string;
  role: string;
  department?: string;
};

export default function DepartmentsScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ selected?: string }>();

  const [editModalVisible, setEditModalVisible] = useState(false);
  const [editingDept, setEditingDept] = useState<DepartmentItem | null>(null);
  const [editingName, setEditingName] = useState('');
  const [editingHodId, setEditingHodId] = useState('');
  const [hodSearch, setHodSearch] = useState('');

  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canAdd = hasPermission('hr_departments', 'add');
  const canEdit = hasPermission('hr_departments', 'update');

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [items, setItems] = useState<DepartmentItem[]>([]);
  const [allUsers, setAllUsers] = useState<UserItem[]>([]);
  const [selectedDept, setSelectedDept] = useState<string | null>(null);
  const [deptEmployees, setDeptEmployees] = useState<any[]>([]);
  const [loadingEmployees, setLoadingEmployees] = useState(false);

  const [newName, setNewName] = useState('');

  const activeItems = useMemo(() => items.filter((d) => d.is_active), [items]);
  const inactiveItems = useMemo(() => items.filter((d) => !d.is_active), [items]);

  const load = async () => {
    try {
      const [deptRes, usersRes] = await Promise.all([
        departmentsAPI.list(true),
        userAPI.getAllUsers(),
      ]);
      setItems(deptRes.data || []);
      setAllUsers(usersRes.data || []);
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to load departments');
    } finally {
      setLoading(false);
    }
  };

  const loadDeptEmployees = async (deptName: string) => {
    setLoadingEmployees(true);
    try {
      const res = await userAPI.getAllUsers(undefined, undefined, deptName);
      setDeptEmployees(res.data || []);
    } catch (e: any) {
      setDeptEmployees([]);
    } finally {
      setLoadingEmployees(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  // Handle selected department from navigation params
  useEffect(() => {
    if (params.selected) {
      setSelectedDept(params.selected);
      loadDeptEmployees(params.selected);
    }
  }, [params.selected]);


  // Safety: sometimes HR session user may not be loaded yet.
  // Always show actionable message instead of failing silently.
  useEffect(() => {
    if (!user?.employee_id) {
      console.log('[Departments] Missing user in authStore. Please login again as HR.');
    }
  }, [user?.employee_id]);

  const create = async () => {
    const name = newName.trim();
    if (!name) {
      Alert.alert('Required', 'Please enter a department name');
      return;
    }

    if (!user?.employee_id) {
      Alert.alert('Session required', 'Please login again as HR to manage departments.');
      return;
    }

    setSaving(true);
    try {
      const res = await departmentsAPI.create(name, user.employee_id);
      setItems((prev) => [res.data, ...prev]);
      setNewName('');
      Alert.alert('Success', 'Department added');
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to create department');
    } finally {
      setSaving(false);
    }
  };

  const rename = async (dept: DepartmentItem) => {
    if (!user?.employee_id) {
      Alert.alert('Error', 'Not logged in');
      return;
    }
    setEditingDept(dept);
    setEditingName(dept.name);
    setEditingHodId(dept.hod_id || '');
    setEditModalVisible(true);
  };

  const deactivate = async (dept: DepartmentItem) => {
    if (!user?.employee_id) return;
    const doIt = async () => {
      setSaving(true);
      try {
        const res = await departmentsAPI.deactivate(dept.department_id, user.employee_id);
        setItems((prev) => prev.map((d) => (d.department_id === dept.department_id ? res.data : d)));
      } catch (e: any) {
        if (Platform.OS === 'web') alert('Failed to deactivate');
        else Alert.alert('Error', e?.response?.data?.detail || 'Failed');
      } finally { setSaving(false); }
    };
    if (Platform.OS === 'web') { if (confirm('Deactivate this department?')) doIt(); }
    else Alert.alert('Deactivate Department', `Deactivate “${dept.name}”?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Deactivate',
        style: 'destructive',
        onPress: doIt,
      },
    ]);
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title={<>{selectedDept ? `${selectedDept} Department` : 'Departments'}</>} />

      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : 'height'} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">

          {/* Department Employees View */}
          {selectedDept && (
            <View style={{ marginBottom: 16 }}>
              <TouchableOpacity
                onPress={() => { setSelectedDept(null); setDeptEmployees([]); }}
                style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 12, paddingVertical: 6 }}
              >
                <Text style={{ color: Colors.primary, fontSize: 14, fontWeight: '600' }}>
                  {'< All Departments'}
                </Text>
              </TouchableOpacity>

              <Text style={{ fontSize: 16, fontWeight: '700', color: Colors.text, marginBottom: 8 }}>
                Employees in {selectedDept} ({deptEmployees.length})
              </Text>

              {loadingEmployees ? (
                <ActivityIndicator size="small" color={Colors.primary} />
              ) : deptEmployees.length === 0 ? (
                <Text style={{ color: Colors.textSecondary, fontStyle: 'italic', padding: 12 }}>
                  No employees found in this department
                </Text>
              ) : (
                deptEmployees.map((emp: any) => (
                  <View key={emp.employee_id} style={{
                    backgroundColor: '#fff',
                    borderRadius: 10,
                    padding: 14,
                    marginBottom: 8,
                    borderLeftWidth: 3,
                    borderLeftColor: emp.is_active !== false ? Colors.primary : '#ccc',
                    shadowColor: '#000',
                    shadowOffset: { width: 0, height: 1 },
                    shadowOpacity: 0.05,
                    shadowRadius: 2,
                    elevation: 1,
                  }}>
                    <Text style={{ fontSize: 14, fontWeight: '600', color: Colors.text }}>{emp.name}</Text>
                    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 4 }}>
                      <Text style={{ fontSize: 12, color: Colors.textSecondary }}>ID: {emp.employee_id}</Text>
                      {emp.designation && <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{emp.designation}</Text>}
                      {emp.branch_id && <Text style={{ fontSize: 12, color: Colors.primary }}>{emp.branch_id}</Text>}
                    </View>
                  </View>
                ))
              )}
            </View>
          )}
          {/* Edit Modal */}
          <Modal
            visible={editModalVisible}
            transparent
            animationType="fade"
            onRequestClose={() => setEditModalVisible(false)}
          >
            <Pressable
              style={styles.modalOverlay}
              onPress={() => {
                Keyboard.dismiss();
                setEditModalVisible(false);
              }}
            >
              <Pressable style={styles.modalCard} onPress={() => {}}>
                <Text style={styles.modalTitle}>Edit Department</Text>
                <TextInput
                  style={styles.input}
                  value={editingName}
                  onChangeText={(t) => setEditingName(t.toUpperCase())}
                  placeholder="Department name"
                  placeholderTextColor={Colors.textDisabled}
                  autoFocus
                />

                {/* HOD Selection */}
                <Text style={{ fontSize: 14, color: Colors.textSecondary, marginTop: 12, marginBottom: 6 }}>HOD (Head of Department)</Text>
                <TextInput
                  style={[styles.input, { marginBottom: 0, borderBottomLeftRadius: 0, borderBottomRightRadius: 0 }]}
                  value={hodSearch}
                  onChangeText={setHodSearch}
                  placeholder="Search by name or ID..."
                  placeholderTextColor={Colors.textDisabled}
                />
                <View style={[styles.input, { padding: 0, borderTopLeftRadius: 0, borderTopRightRadius: 0, borderTopWidth: 0 }]}>
                  <ScrollView style={{ maxHeight: 150 }} nestedScrollEnabled>
                    <TouchableOpacity
                      style={{ padding: 12, backgroundColor: !editingHodId ? Colors.primary + '15' : 'transparent' }}
                      onPress={() => setEditingHodId('')}
                    >
                      <Text style={{ color: !editingHodId ? Colors.primary : Colors.textSecondary }}>-- None --</Text>
                    </TouchableOpacity>
                    {allUsers
                      .filter((u: UserItem) => ['coo', 'director', 'manager'].includes(u.role))
                      .filter((u: UserItem) => {
                        if (!hodSearch.trim()) return true;
                        const q = hodSearch.toLowerCase();
                        return u.name.toLowerCase().includes(q) || u.employee_id.toLowerCase().includes(q) || u.role.toLowerCase().includes(q);
                      })
                      .map((u: UserItem) => (
                        <TouchableOpacity
                          key={u.employee_id}
                          style={{ padding: 12, backgroundColor: editingHodId === u.employee_id ? Colors.primary + '15' : 'transparent' }}
                          onPress={() => setEditingHodId(u.employee_id)}
                        >
                          <Text style={{ color: editingHodId === u.employee_id ? Colors.primary : Colors.textPrimary, fontWeight: editingHodId === u.employee_id ? '600' : '400' }}>
                            {u.employee_id} - {u.name} ({u.role})
                          </Text>
                        </TouchableOpacity>
                      ))
                    }
                  </ScrollView>
                </View>

                <View style={styles.modalActions}>
                  <TouchableOpacity
                    style={[styles.secondaryButton, saving && styles.primaryButtonDisabled]}
                    onPress={() => setEditModalVisible(false)}
                    disabled={saving}
                  >
                    <Text style={styles.secondaryButtonText}>Cancel</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[
                      styles.primaryButton,
                      (saving || !editingName.trim() || !editingDept) && styles.primaryButtonDisabled,
                    ]}
                    disabled={saving || !editingName.trim() || !editingDept}
                    onPress={async () => {
                      if (!editingDept || !user?.employee_id) return;
                      const name = editingName.trim();
                      setSaving(true);
                      try {
                        const res = await departmentsAPI.update(
                          editingDept.department_id,
                          { name, hod_id: editingHodId || '' },
                          user.employee_id
                        );
                        setItems((prev) =>
                          prev.map((d) => (d.department_id === editingDept.department_id ? res.data : d))
                        );
                        setEditModalVisible(false);
                      } catch (e: any) {
                        Alert.alert('Error', e?.response?.data?.detail || 'Failed to update department');
                      } finally {
                        setSaving(false);
                      }
                    }}
                  >
                    <Text style={styles.primaryButtonText}>{saving ? 'Saving...' : 'Save'}</Text>
                  </TouchableOpacity>
                </View>
              </Pressable>
            </Pressable>
          </Modal>
          {canAdd && (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Add Department</Text>
            <TextInput
              testID="new-department-input"
              style={styles.input}
              value={newName}
              onChangeText={(t) => setNewName(t.toUpperCase())}
              placeholder="e.g., Accounts"
              placeholderTextColor={Colors.textDisabled}
            />
            <Pressable
              testID="add-department-button"
              accessibilityRole="button"
              accessibilityLabel="Add department"
              style={({ pressed }) => [
                styles.primaryButton,
                (saving || !newName.trim()) && styles.primaryButtonDisabled,
                pressed && !saving && newName.trim() ? { opacity: 0.9 } : null,
              ]}
              disabled={saving || !newName.trim()}
              onPress={create}
            >
              <Ionicons name="add" size={18} color={Colors.white} />
              <Text style={styles.primaryButtonText}>{saving ? 'Saving...' : 'Add'}</Text>
            </Pressable>
          </View>
          )}

          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Active ({activeItems.length})</Text>
            {activeItems.map((d) => (
              <TouchableOpacity key={d.department_id} style={styles.row} onPress={() => {
                setSelectedDept(d.name);
                loadDeptEmployees(d.name);
              }}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.rowTitle}>{d.name}</Text>
                  {d.hod_name ? (
                    <Text style={styles.rowSub}>HOD: {d.hod_name} — Tap to view employees</Text>
                  ) : (
                    <Text style={[styles.rowSub, { color: Colors.warning }]}>No HOD assigned — Tap to view employees</Text>
                  )}
                </View>

                {canEdit && (
                <TouchableOpacity style={styles.iconBtn} onPress={() => rename(d)} disabled={saving}>
                  <Text style={{ fontSize: 16, color: Colors.textPrimary }}>Edit</Text>
                </TouchableOpacity>
                )}
                {canEdit && (
                <TouchableOpacity style={[styles.iconBtn, { backgroundColor: '#FEF2F2', borderRadius: 8, paddingHorizontal: 8 }]} onPress={() => deactivate(d)} disabled={saving}>
                  <Text style={{ fontSize: 12, color: Colors.error, fontWeight: '600' }}>Deactivate</Text>
                </TouchableOpacity>
                )}
              </TouchableOpacity>
            ))}
          </View>

          {inactiveItems.length > 0 && (
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Inactive ({inactiveItems.length})</Text>
              {inactiveItems.map((d) => (
                <View key={d.department_id} style={[styles.row, { opacity: 0.7 }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowTitle}>{d.name}</Text>
                    <Text style={styles.rowSub}>Inactive</Text>
                  </View>
                </View>
              ))}
            </View>
          )}

          <View style={styles.footerHint}>
            <Text style={{ fontSize: 16, color: Colors.info }}>ℹ️</Text>
            <Text style={styles.footerHintText}>
              Departments are controlled by HR. Deactivating keeps history safe.
            </Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    marginRight: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  content: {
    padding: 24,
    paddingBottom: 40,
    gap: 16,
  },
  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 16,
  },
  cardTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  input: {
    backgroundColor: Colors.background,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingHorizontal: 12,
    paddingVertical: 12,
    color: Colors.textPrimary,
    fontSize: 16,
    marginBottom: 12,
  },
  primaryButton: {
    flex: 1,
    minHeight: 48,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    borderRadius: 12,
    backgroundColor: Colors.primary,
  },
  primaryButtonDisabled: {
    opacity: 0.6,
  },
  primaryButtonText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: '700',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.55)',
    padding: 24,
    justifyContent: 'center',
  },
  modalCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 16,
  },
  modalTitle: {
    fontSize: 16,
    fontWeight: '800',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  modalActions: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 12,
  },
  secondaryButton: {
    flex: 1,
    minHeight: 48,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 12,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  secondaryButtonText: {
    color: Colors.textPrimary,
    fontSize: 16,
    fontWeight: '700',
  },
  section: {
    gap: 10,
  },
  sectionTitle: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.primary,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 14,
    gap: 10,
  },
  rowTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  rowSub: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  iconBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 12,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  footerHint: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: 12,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  footerHintText: {
    flex: 1,
    fontSize: 13,
    lineHeight: 18,
    color: Colors.textSecondary,
  },
});
