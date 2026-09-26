import React, { useState, useEffect } from 'react';
import { View, Text, ScrollView, TouchableOpacity, TextInput, Switch, Alert, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors } from './constants';
import { RoutingPreview } from './RoutingPreview';

interface EscalationSettingsProps {
  user: any;
}

const ROLE_OPTIONS = ['manager', 'hod', 'director', 'cluster_director', 'zonal_director', 'coo', 'md', 'chairman', 'hr', 'superadmin'];

export const EscalationSettings: React.FC<EscalationSettingsProps> = ({ user }) => {
  const [settings, setSettings] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [canEdit, setCanEdit] = useState(false);
  const [editTier, setEditTier] = useState<any>(null);

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get(`/walk-ins/escalation/settings?employee_id=${user?.employee_id}`);
      setSettings(r.data);
      setCanEdit(r.data.can_edit);
    } catch { Alert.alert('Error', 'Failed to load escalation settings'); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const save = async (patch: any) => {
    setSaving(true);
    try {
      await api.put(`/walk-ins/escalation/settings?employee_id=${user?.employee_id}`, patch);
      await load();
      Alert.alert('Saved', 'Escalation settings updated');
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to save');
    }
    setSaving(false);
  };

  const toggleTierEnabled = (level: number) => {
    if (!settings || !canEdit) return;
    const tiers = settings.rush_tiers.map((t: any) =>
      t.level === level ? { ...t, enabled: !t.enabled } : t
    );
    save({ rush_tiers: tiers });
  };

  const saveTier = () => {
    if (!editTier) return;
    const tiers = [...(settings?.rush_tiers || [])];
    const idx = tiers.findIndex((t: any) => t.level === editTier.level);
    if (idx >= 0) tiers[idx] = editTier;
    else tiers.push(editTier);
    tiers.sort((a: any, b: any) => a.level - b.level);
    save({ rush_tiers: tiers });
    setEditTier(null);
  };

  const deleteTier = (level: number) => {
    Alert.alert('Delete Tier', `Remove tier ${level}?`, [
      { text: 'Cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => {
        const tiers = settings.rush_tiers.filter((t: any) => t.level !== level);
        save({ rush_tiers: tiers });
      }},
    ]);
  };

  const toggleRole = (roles: string[], role: string) => {
    return roles.includes(role) ? roles.filter(r => r !== role) : [...roles, role];
  };

  if (loading) return <View style={{ padding: 40, alignItems: 'center' }}><ActivityIndicator size="large" color={WColors.primary} /></View>;
  if (!settings) return <Text style={{ padding: 20, color: WColors.textLight }}>Failed to load settings</Text>;

  return (
    <View style={{ flex: 1 }} data-testid="escalation-settings" testID="escalation-settings">
      {!canEdit && (
        <View style={{ backgroundColor: '#FEF3C7', padding: 10, borderRadius: 8, marginBottom: 10, flexDirection: 'row', alignItems: 'center' }}>
          <Ionicons name="lock-closed" size={14} color="#B45309" />
          <Text style={{ fontSize: 12, color: '#B45309', marginLeft: 6 }}>View only — editable by {settings.editable_by_roles?.join(', ')}</Text>
        </View>
      )}

      <RoutingPreview defaultBranch={user?.branch_id} refreshKey={settings} />

      {/* Rush Tiers */}
      <View style={s.section} data-testid="rush-tiers-section">
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <Text style={s.sectionTitle}>Rush Hour Tiers</Text>
          {canEdit && (
            <TouchableOpacity onPress={() => setEditTier({ level: (settings.rush_tiers?.length || 0) + 1, groups: 5, window_minutes: 15, notify_roles: ['manager'], cooldown_minutes: 30, label: 'New Tier', enabled: true })} style={s.addBtn} data-testid="btn-add-tier">
              <Ionicons name="add-circle" size={18} color={WColors.primary} />
              <Text style={{ fontSize: 12, color: WColors.primary, marginLeft: 4, fontWeight: '600' }}>Add Tier</Text>
            </TouchableOpacity>
          )}
        </View>

        {settings.rush_tiers?.map((tier: any) => (
          <View key={tier.level} style={[s.tierCard, !tier.enabled && { opacity: 0.5 }]} data-testid={`tier-${tier.level}`}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', flex: 1 }}>
                <View style={[s.tierBadge, { backgroundColor: tier.level === 1 ? '#F59E0B' : tier.level === 2 ? '#EF4444' : '#7C3AED' }]}>
                  <Text style={s.tierBadgeText}>L{tier.level}</Text>
                </View>
                <View style={{ marginLeft: 8, flex: 1 }}>
                  <Text style={s.tierLabel}>{tier.label}</Text>
                  <Text style={s.tierDetail}>{tier.groups} groups in {tier.window_minutes} min | Cooldown: {tier.cooldown_minutes}m</Text>
                  <Text style={s.tierRoles}>Notify: {tier.notify_roles?.join(', ')}</Text>
                </View>
              </View>
              {canEdit && (
                <View style={{ flexDirection: 'row', gap: 6 }}>
                  <Switch value={tier.enabled !== false} onValueChange={() => toggleTierEnabled(tier.level)} />
                  <TouchableOpacity onPress={() => setEditTier({ ...tier })} data-testid={`btn-edit-tier-${tier.level}`}>
                    <Ionicons name="pencil" size={18} color={WColors.primary} />
                  </TouchableOpacity>
                  <TouchableOpacity onPress={() => deleteTier(tier.level)} data-testid={`btn-delete-tier-${tier.level}`}>
                    <Ionicons name="trash" size={18} color={WColors.danger} />
                  </TouchableOpacity>
                </View>
              )}
            </View>
          </View>
        ))}
      </View>

      {/* Edit Tier Modal Inline */}
      {editTier && (
        <View style={s.editSection} data-testid="tier-edit-form">
          <Text style={s.sectionTitle}>{editTier.level <= (settings.rush_tiers?.length || 0) ? 'Edit' : 'New'} Tier</Text>
          <View style={s.fieldRow}>
            <Text style={s.fieldLabel}>Label</Text>
            <TextInput style={s.input} value={editTier.label} onChangeText={v => setEditTier({ ...editTier, label: v })} />
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <Text style={s.fieldLabel}>Groups</Text>
              <TextInput style={s.input} keyboardType="numeric" value={String(editTier.groups)} onChangeText={v => setEditTier({ ...editTier, groups: parseInt(v) || 0 })} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.fieldLabel}>Window (min)</Text>
              <TextInput style={s.input} keyboardType="numeric" value={String(editTier.window_minutes)} onChangeText={v => setEditTier({ ...editTier, window_minutes: parseInt(v) || 0 })} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.fieldLabel}>Cooldown (min)</Text>
              <TextInput style={s.input} keyboardType="numeric" value={String(editTier.cooldown_minutes)} onChangeText={v => setEditTier({ ...editTier, cooldown_minutes: parseInt(v) || 0 })} />
            </View>
          </View>
          <Text style={[s.fieldLabel, { marginTop: 8 }]}>Notify Roles</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
            {ROLE_OPTIONS.map(role => (
              <TouchableOpacity key={role} onPress={() => setEditTier({ ...editTier, notify_roles: toggleRole(editTier.notify_roles || [], role) })}
                style={[s.roleChip, editTier.notify_roles?.includes(role) && s.roleChipActive]}>
                <Text style={[s.roleChipText, editTier.notify_roles?.includes(role) && { color: '#FFF' }]}>{role}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 8, marginTop: 10 }}>
            <TouchableOpacity onPress={() => setEditTier(null)} style={[s.saveBtn, { backgroundColor: '#F3F4F6' }]}>
              <Text style={{ fontSize: 13, color: WColors.textLight, fontWeight: '600' }}>Cancel</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={saveTier} style={s.saveBtn} data-testid="btn-save-tier">
              <Text style={{ fontSize: 13, color: '#FFF', fontWeight: '700' }}>Save Tier</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {/* Auto-Escalation */}
      <View style={s.section} data-testid="auto-escalation-section">
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <Text style={s.sectionTitle}>Auto-Escalation</Text>
          {canEdit && <Switch value={settings.auto_escalation?.enabled} onValueChange={v => save({ auto_escalation: { ...settings.auto_escalation, enabled: v } })} />}
        </View>
        <Text style={s.desc}>If rush persists beyond the set time, automatically escalate to the next tier's notification roles.</Text>
        {settings.auto_escalation?.enabled && (
          <View style={s.fieldRow}>
            <Text style={s.fieldLabel}>Persist time (minutes)</Text>
            <TextInput
              style={[s.input, { width: 80 }]}
              keyboardType="numeric"
              value={String(settings.auto_escalation?.persist_minutes || 15)}
              editable={canEdit}
              onEndEditing={e => {
                const v = parseInt(e.nativeEvent.text) || 15;
                save({ auto_escalation: { ...settings.auto_escalation, persist_minutes: v } });
              }}
            />
          </View>
        )}
      </View>

      {/* Unattended SLA */}
      <View style={s.section} data-testid="unattended-sla-section">
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <Text style={s.sectionTitle}>Unattended Walk-In SLA</Text>
          {canEdit && <Switch value={settings.unattended_sla?.enabled} onValueChange={v => save({ unattended_sla: { ...settings.unattended_sla, enabled: v } })} />}
        </View>
        <Text style={s.desc}>Alert if walk-in groups go unattended beyond the threshold time.</Text>
        {settings.unattended_sla?.enabled && (
          <>
            <View style={s.fieldRow}>
              <Text style={s.fieldLabel}>Threshold (minutes)</Text>
              <TextInput
                style={[s.input, { width: 80 }]}
                keyboardType="numeric"
                value={String(settings.unattended_sla?.threshold_minutes || 5)}
                editable={canEdit}
                onEndEditing={e => {
                  const v = parseInt(e.nativeEvent.text) || 5;
                  save({ unattended_sla: { ...settings.unattended_sla, threshold_minutes: v } });
                }}
              />
            </View>
            <View style={s.fieldRow}>
              <Text style={s.fieldLabel}>Cooldown (minutes)</Text>
              <TextInput
                style={[s.input, { width: 80 }]}
                keyboardType="numeric"
                value={String(settings.unattended_sla?.cooldown_minutes || 15)}
                editable={canEdit}
                onEndEditing={e => {
                  const v = parseInt(e.nativeEvent.text) || 15;
                  save({ unattended_sla: { ...settings.unattended_sla, cooldown_minutes: v } });
                }}
              />
            </View>
            <Text style={[s.fieldLabel, { marginTop: 6 }]}>Notify Roles</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }}>
              {ROLE_OPTIONS.map(role => (
                <TouchableOpacity key={role} onPress={() => {
                  if (!canEdit) return;
                  save({ unattended_sla: { ...settings.unattended_sla, notify_roles: toggleRole(settings.unattended_sla?.notify_roles || [], role) } });
                }} style={[s.roleChip, settings.unattended_sla?.notify_roles?.includes(role) && s.roleChipActive]}>
                  <Text style={[s.roleChipText, settings.unattended_sla?.notify_roles?.includes(role) && { color: '#FFF' }]}>{role}</Text>
                </TouchableOpacity>
              ))}
            </View>
          </>
        )}
      </View>

      {/* RBAC: Who can edit */}
      {canEdit && (
        <View style={s.section} data-testid="rbac-section" testID="rbac-section">
          <Text style={s.sectionTitle}>Who Can Edit Escalation Settings</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            <View style={[s.roleChip, s.roleChipActive, { flexDirection: 'row', alignItems: 'center', opacity: 0.85 }]} data-testid="chip-owner-always" testID="chip-owner-always">
              <Ionicons name="shield-checkmark" size={11} color="#FFF" style={{ marginRight: 3 }} />
              <Text style={[s.roleChipText, { color: '#FFF' }]}>Owner (always)</Text>
            </View>
            {ROLE_OPTIONS.map(role => (
              <TouchableOpacity key={role} onPress={() => {
                if (role === 'superadmin') return; // Always required
                save({ editable_by_roles: toggleRole(settings.editable_by_roles || [], role) });
              }} style={[s.roleChip, settings.editable_by_roles?.includes(role) && s.roleChipActive, role === 'superadmin' && { opacity: 0.6 }]}>
                <Text style={[s.roleChipText, settings.editable_by_roles?.includes(role) && { color: '#FFF' }]}>{role}{role === 'superadmin' ? ' (always)' : ''}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      )}

      {saving && <View style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.1)', justifyContent: 'center', alignItems: 'center' }}><ActivityIndicator size="large" color={WColors.primary} /></View>}
    </View>
  );
};

const s = {
  section: { backgroundColor: '#FFF', borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' } as any,
  sectionTitle: { fontSize: 14, fontWeight: '700' as const, color: WColors.text },
  desc: { fontSize: 11, color: WColors.textLight, marginBottom: 8, lineHeight: 16 },
  tierCard: { backgroundColor: '#F9FAFB', borderRadius: 8, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: '#E5E7EB' } as any,
  tierBadge: { width: 28, height: 28, borderRadius: 14, alignItems: 'center' as const, justifyContent: 'center' as const },
  tierBadgeText: { color: '#FFF', fontSize: 11, fontWeight: '800' as const },
  tierLabel: { fontSize: 13, fontWeight: '700' as const, color: WColors.text },
  tierDetail: { fontSize: 10, color: WColors.textLight, marginTop: 2 },
  tierRoles: { fontSize: 10, color: WColors.info, marginTop: 1 },
  editSection: { backgroundColor: '#FFF', borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 2, borderColor: WColors.primary } as any,
  fieldRow: { flexDirection: 'row' as const, justifyContent: 'space-between' as const, alignItems: 'center' as const, marginTop: 6 },
  fieldLabel: { fontSize: 12, fontWeight: '600' as const, color: WColors.text },
  input: { backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, padding: 8, fontSize: 13 } as any,
  roleChip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 12, backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: '#E5E7EB' } as any,
  roleChipActive: { backgroundColor: WColors.primary, borderColor: WColors.primary },
  roleChipText: { fontSize: 10, fontWeight: '600' as const, color: WColors.textLight },
  addBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 8, backgroundColor: '#EEF2FF' },
  saveBtn: { flex: 1, alignItems: 'center' as const, paddingVertical: 10, borderRadius: 8, backgroundColor: WColors.primary } as any,
};
