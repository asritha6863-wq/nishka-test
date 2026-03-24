import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  Switch,
  Alert,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

interface PriorityConfig {
  response_hours: number;
  resolution_hours: number;
  escalation_days: number;
}

interface SLASettings {
  priorities: {
    critical: PriorityConfig;
    high: PriorityConfig;
    medium: PriorityConfig;
    low: PriorityConfig;
  };
  escalation_enabled: boolean;
  require_store_confirmation: boolean;
  auto_escalate_to_director_days: number;
  auto_escalate_to_coo_days: number;
  notify_on_sla_breach: boolean;
  notify_on_escalation: boolean;
}

const DEFAULT_SETTINGS: SLASettings = {
  priorities: {
    critical: { response_hours: 0.5, resolution_hours: 2, escalation_days: 1 },
    high: { response_hours: 1, resolution_hours: 6, escalation_days: 2 },
    medium: { response_hours: 4, resolution_hours: 24, escalation_days: 5 },
    low: { response_hours: 8, resolution_hours: 48, escalation_days: 10 },
  },
  escalation_enabled: true,
  require_store_confirmation: true,
  auto_escalate_to_director_days: 3,
  auto_escalate_to_coo_days: 7,
  notify_on_sla_breach: true,
  notify_on_escalation: true,
};

export default function SLASettingsPage() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<SLASettings>(DEFAULT_SETTINGS);

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const res = await api.get('/settings/sla');
      setSettings(res.data);
    } catch (error) {
      console.error('Error loading SLA settings:', error);
    } finally {
      setLoading(false);
    }
  };

  const saveSettings = async () => {
    setSaving(true);
    try {
      await api.put('/settings/sla', settings);
      Alert.alert('Success', 'SLA settings saved successfully');
    } catch (error) {
      Alert.alert('Error', 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const resetSettings = async () => {
    Alert.alert(
      'Reset Settings',
      'Are you sure you want to reset SLA settings to defaults?',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Reset',
          style: 'destructive',
          onPress: async () => {
            try {
              await api.post('/settings/sla/reset');
              setSettings(DEFAULT_SETTINGS);
              Alert.alert('Success', 'Settings reset to defaults');
            } catch (error) {
              Alert.alert('Error', 'Failed to reset settings');
            }
          },
        },
      ]
    );
  };

  const updatePriority = (
    priority: keyof SLASettings['priorities'],
    field: keyof PriorityConfig,
    value: string
  ) => {
    const numValue = parseFloat(value) || 0;
    setSettings({
      ...settings,
      priorities: {
        ...settings.priorities,
        [priority]: {
          ...settings.priorities[priority],
          [field]: numValue,
        },
      },
    });
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} />
      </SafeAreaView>
    );
  }

  const priorityColors = {
    critical: '#EF4444',
    high: '#F97316',
    medium: '#EAB308',
    low: '#3B82F6',
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>SLA Settings</Text>
        <TouchableOpacity onPress={saveSettings} style={styles.saveButton} disabled={saving}>
          {saving ? (
            <ActivityIndicator size="small" color="#fff" />
          ) : (
            <Text style={styles.saveButtonText}>Save</Text>
          )}
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Priority SLA Configuration */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Resolution Time by Priority</Text>
          <Text style={styles.sectionSubtitle}>
            Set the maximum time (in hours) for resolving tickets based on priority
          </Text>

          {(['critical', 'high', 'medium', 'low'] as const).map((priority) => (
            <View key={priority} style={styles.priorityCard}>
              <View style={styles.priorityHeader}>
                <View style={[styles.priorityBadge, { backgroundColor: priorityColors[priority] }]}>
                  <Text style={styles.priorityBadgeText}>{priority.toUpperCase()}</Text>
                </View>
              </View>

              <View style={styles.priorityFields}>
                <View style={styles.fieldRow}>
                  <Text style={styles.fieldLabel}>Response Time (hrs)</Text>
                  <TextInput
                    style={styles.input}
                    value={String(settings.priorities[priority].response_hours)}
                    onChangeText={(v) => updatePriority(priority, 'response_hours', v)}
                    keyboardType="decimal-pad"
                    placeholder="0.5"
                  />
                </View>

                <View style={styles.fieldRow}>
                  <Text style={styles.fieldLabel}>Resolution Time (hrs)</Text>
                  <TextInput
                    style={styles.input}
                    value={String(settings.priorities[priority].resolution_hours)}
                    onChangeText={(v) => updatePriority(priority, 'resolution_hours', v)}
                    keyboardType="decimal-pad"
                    placeholder="2"
                  />
                </View>

                <View style={styles.fieldRow}>
                  <Text style={styles.fieldLabel}>Escalate After (days)</Text>
                  <TextInput
                    style={styles.input}
                    value={String(settings.priorities[priority].escalation_days)}
                    onChangeText={(v) => updatePriority(priority, 'escalation_days', v)}
                    keyboardType="number-pad"
                    placeholder="1"
                  />
                </View>
              </View>
            </View>
          ))}
        </View>

        {/* Escalation Settings */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Escalation Rules</Text>
          <Text style={styles.sectionSubtitle}>
            Configure automatic escalation when tickets are not resolved on time
          </Text>

          <View style={styles.switchRow}>
            <View style={styles.switchInfo}>
              <Text style={styles.switchLabel}>Enable Auto-Escalation</Text>
              <Text style={styles.switchDesc}>Automatically escalate overdue tickets</Text>
            </View>
            <Switch
              value={settings.escalation_enabled}
              onValueChange={(v) => setSettings({ ...settings, escalation_enabled: v })}
              trackColor={{ false: '#E5E7EB', true: Colors.primary + '50' }}
              thumbColor={settings.escalation_enabled ? Colors.primary : '#9CA3AF'}
            />
          </View>

          <View style={styles.fieldRow}>
            <Text style={styles.fieldLabel}>Escalate to Department Director after (days)</Text>
            <TextInput
              style={styles.input}
              value={String(settings.auto_escalate_to_director_days)}
              onChangeText={(v) =>
                setSettings({ ...settings, auto_escalate_to_director_days: parseInt(v) || 0 })
              }
              keyboardType="number-pad"
              placeholder="3"
            />
          </View>

          <View style={styles.fieldRow}>
            <Text style={styles.fieldLabel}>Escalate to COO after (days)</Text>
            <TextInput
              style={styles.input}
              value={String(settings.auto_escalate_to_coo_days)}
              onChangeText={(v) =>
                setSettings({ ...settings, auto_escalate_to_coo_days: parseInt(v) || 0 })
              }
              keyboardType="number-pad"
              placeholder="7"
            />
          </View>
        </View>

        {/* Workflow Settings */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Workflow Settings</Text>
          <Text style={styles.sectionSubtitle}>
            Configure ticket resolution workflow
          </Text>

          <View style={styles.switchRow}>
            <View style={styles.switchInfo}>
              <Text style={styles.switchLabel}>Require Store Confirmation</Text>
              <Text style={styles.switchDesc}>
                Store must confirm the issue is resolved before ticket can be closed
              </Text>
            </View>
            <Switch
              value={settings.require_store_confirmation}
              onValueChange={(v) => setSettings({ ...settings, require_store_confirmation: v })}
              trackColor={{ false: '#E5E7EB', true: Colors.primary + '50' }}
              thumbColor={settings.require_store_confirmation ? Colors.primary : '#9CA3AF'}
            />
          </View>

          <View style={styles.switchRow}>
            <View style={styles.switchInfo}>
              <Text style={styles.switchLabel}>Notify on SLA Breach</Text>
              <Text style={styles.switchDesc}>
                Send notification when a ticket exceeds its SLA time
              </Text>
            </View>
            <Switch
              value={settings.notify_on_sla_breach}
              onValueChange={(v) => setSettings({ ...settings, notify_on_sla_breach: v })}
              trackColor={{ false: '#E5E7EB', true: Colors.primary + '50' }}
              thumbColor={settings.notify_on_sla_breach ? Colors.primary : '#9CA3AF'}
            />
          </View>

          <View style={styles.switchRow}>
            <View style={styles.switchInfo}>
              <Text style={styles.switchLabel}>Notify on Escalation</Text>
              <Text style={styles.switchDesc}>
                Send notification when a ticket is escalated to higher authority
              </Text>
            </View>
            <Switch
              value={settings.notify_on_escalation}
              onValueChange={(v) => setSettings({ ...settings, notify_on_escalation: v })}
              trackColor={{ false: '#E5E7EB', true: Colors.primary + '50' }}
              thumbColor={settings.notify_on_escalation ? Colors.primary : '#9CA3AF'}
            />
          </View>
        </View>

        {/* Workflow Explanation */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Ticket Workflow</Text>
          <View style={styles.workflowCard}>
            <View style={styles.workflowStep}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>1</Text></View>
              <Text style={styles.stepText}>Employee creates ticket</Text>
            </View>
            <Ionicons name="arrow-down" size={20} color={Colors.textSecondary} style={styles.arrow} />
            <View style={styles.workflowStep}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>2</Text></View>
              <Text style={styles.stepText}>Director approves ticket</Text>
            </View>
            <Ionicons name="arrow-down" size={20} color={Colors.textSecondary} style={styles.arrow} />
            <View style={styles.workflowStep}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>3</Text></View>
              <Text style={styles.stepText}>Routed to concerned department</Text>
            </View>
            <Ionicons name="arrow-down" size={20} color={Colors.textSecondary} style={styles.arrow} />
            <View style={styles.workflowStep}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>4</Text></View>
              <Text style={styles.stepText}>Department works on issue</Text>
            </View>
            <Ionicons name="arrow-down" size={20} color={Colors.textSecondary} style={styles.arrow} />
            <View style={styles.workflowStep}>
              <View style={styles.stepNumber}><Text style={styles.stepNumberText}>5</Text></View>
              <Text style={styles.stepText}>Sends back for store confirmation</Text>
            </View>
            <Ionicons name="arrow-down" size={20} color={Colors.textSecondary} style={styles.arrow} />
            <View style={styles.workflowStep}>
              <View style={[styles.stepNumber, { backgroundColor: '#10B981' }]}>
                <Ionicons name="checkmark" size={14} color="#fff" />
              </View>
              <Text style={styles.stepText}>Store confirms → Ticket closed</Text>
            </View>
          </View>
        </View>

        {/* Reset Button */}
        <TouchableOpacity style={styles.resetButton} onPress={resetSettings}>
          <Ionicons name="refresh" size={20} color="#EF4444" />
          <Text style={styles.resetButtonText}>Reset to Defaults</Text>
        </TouchableOpacity>

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#fff',
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  saveButton: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 8,
    minWidth: 70,
    alignItems: 'center',
  },
  saveButtonText: {
    color: '#fff',
    fontWeight: '600',
    fontSize: 14,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  section: {
    backgroundColor: '#fff',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  sectionSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  priorityCard: {
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    marginBottom: 12,
  },
  priorityHeader: {
    marginBottom: 12,
  },
  priorityBadge: {
    alignSelf: 'flex-start',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 4,
  },
  priorityBadgeText: {
    color: '#fff',
    fontSize: 11,
    fontWeight: '700',
  },
  priorityFields: {
    gap: 8,
  },
  fieldRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  fieldLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
    flex: 1,
  },
  input: {
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    width: 80,
    textAlign: 'center',
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  switchInfo: {
    flex: 1,
    marginRight: 12,
  },
  switchLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  switchDesc: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  workflowCard: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    padding: 16,
  },
  workflowStep: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  stepNumber: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumberText: {
    color: '#fff',
    fontSize: 12,
    fontWeight: '700',
  },
  stepText: {
    fontSize: 13,
    color: Colors.textPrimary,
    flex: 1,
  },
  arrow: {
    marginLeft: 2,
    marginVertical: 4,
  },
  resetButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 14,
    borderWidth: 1,
    borderColor: '#EF4444',
    borderRadius: 8,
  },
  resetButtonText: {
    color: '#EF4444',
    fontWeight: '600',
    fontSize: 14,
  },
});
