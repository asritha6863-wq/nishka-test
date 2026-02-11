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
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';

import Colors from '../../constants/Colors';
import { departmentsAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

type DepartmentItem = {
  id: string;
  department_id: string;
  name: string;
  is_active: boolean;
  created_at?: string;
};

export default function DepartmentsScreen() {
  const router = useRouter();

  const [editModalVisible, setEditModalVisible] = useState(false);
  const [editingDept, setEditingDept] = useState<DepartmentItem | null>(null);
  const [editingName, setEditingName] = useState('');

  const user = useAuthStore((s) => s.user);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [items, setItems] = useState<DepartmentItem[]>([]);

  const [newName, setNewName] = useState('');

  const activeItems = useMemo(() => items.filter((d) => d.is_active), [items]);
  const inactiveItems = useMemo(() => items.filter((d) => !d.is_active), [items]);

  const load = async () => {
    try {
      const res = await departmentsAPI.list(true);
      setItems(res.data || []);
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to load departments');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const create = async () => {
    const name = newName.trim();
    if (!name) {
      Alert.alert('Required', 'Please enter a department name');
      return;
    }

    if (!user?.employee_id) {
      Alert.alert('Error', 'Not logged in');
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

    // Alert.prompt is iOS-only. Use a safe cross-platform flow.
    Alert.alert('Edit Department', 'Please type the new name below.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Continue',
        onPress: () => {
          setEditingDept(dept);
          setEditingName(dept.name);
          setEditModalVisible(true);
        },
      },
    ]);
  };

  const deactivate = async (dept: DepartmentItem) => {
    if (!user?.employee_id) {
      Alert.alert('Error', 'Not logged in');
      return;
    }

    Alert.alert('Deactivate Department', `Deactivate “${dept.name}”?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Deactivate',
        style: 'destructive',
        onPress: async () => {
          setSaving(true);
          try {
            const res = await departmentsAPI.deactivate(dept.department_id, user.employee_id);
            setItems((prev) => prev.map((d) => (d.department_id === dept.department_id ? res.data : d)));
          } catch (e: any) {
            Alert.alert('Error', e?.response?.data?.detail || 'Failed to deactivate department');
          } finally {
            setSaving(false);
          }
        },
      },
    ]);
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Departments</Text>
      </View>

      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : 'height'} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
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
                  onChangeText={setEditingName}
                  placeholder="Department name"
                  placeholderTextColor={Colors.textDisabled}
                  autoFocus
                />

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
                          { name },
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
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Add Department</Text>
            <TextInput
              style={styles.input}
              value={newName}
              onChangeText={setNewName}
              placeholder="e.g., Accounts"
              placeholderTextColor={Colors.textDisabled}
            />
            <TouchableOpacity
              style={[styles.primaryButton, (saving || !newName.trim()) && styles.primaryButtonDisabled]}
              disabled={saving || !newName.trim()}
              onPress={create}
            >
              <Ionicons name="add" size={18} color={Colors.white} />
              <Text style={styles.primaryButtonText}>{saving ? 'Saving...' : 'Add'}</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Active ({activeItems.length})</Text>
            {activeItems.map((d) => (
              <View key={d.department_id} style={styles.row}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.rowTitle}>{d.name}</Text>
                  <Text style={styles.rowSub}>Active</Text>
                </View>

                <TouchableOpacity style={styles.iconBtn} onPress={() => rename(d)} disabled={saving}>
                  <Ionicons name="create-outline" size={20} color={Colors.textPrimary} />
                </TouchableOpacity>
                <TouchableOpacity style={styles.iconBtn} onPress={() => deactivate(d)} disabled={saving}>
                  <Ionicons name="ban-outline" size={20} color={Colors.error} />
                </TouchableOpacity>
              </View>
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
            <Ionicons name="information-circle" size={16} color={Colors.info} />
            <Text style={styles.footerHintText}>
              Departments are controlled by HR. Deactivating keeps history safe.
            </Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>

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
              onChangeText={setEditingName}
              placeholder="Department name"
              placeholderTextColor={Colors.textDisabled}
              autoFocus
            />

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
                      { name },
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
    marginRight: 16,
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
