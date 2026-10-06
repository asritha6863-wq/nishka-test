import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Icon } from '../../components/Icon';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

import { BackButton } from '../../components/BackButton';
import { SetupChecklistTemplates, SetupChecklistTemplatesModal } from '../../components/tickets/SetupChecklistTemplates';

const ROLE_LABELS: Record<string, { title: string; self: string; reviewer_1: string; reviewer_2: string }> = {
  employee: { title: 'Employee', self: 'Self Assessment', reviewer_1: 'Manager Review', reviewer_2: 'Director Review' },
  manager: { title: 'Manager', self: 'Self Assessment', reviewer_1: 'Director Review', reviewer_2: 'COO Review' },
  director: { title: 'Director', self: 'Self Assessment', reviewer_1: 'COO Review', reviewer_2: 'Chairman Review' },
  hod: { title: 'HOD', self: 'Self Assessment', reviewer_1: 'COO Review', reviewer_2: 'Chairman Review' },
};

export default function AdminSettings() {
  const router = useRouter();
  const [branches, setBranches] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [setupExtrasOpen, setSetupExtrasOpen] = useState(false); // pt.329
  const [showBranchModal, setShowBranchModal] = useState(false);
  const [showDeptModal, setShowDeptModal] = useState(false);
  const [branchForm, setBranchForm] = useState({ branch_id: '', name: '', location: '' });
  const [deptForm, setDeptForm] = useState({ department_id: '', name: '' });
  const [saving, setSaving] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [deleting, setDeleting] = useState<string | null>(null);

  // Score Weights state
  const [scoreWeights, setScoreWeights] = useState<Record<string, Record<string, number>>>({});
  const [activeWeightRole, setActiveWeightRole] = useState('employee');
  const [savingWeights, setSavingWeights] = useState(false);
  const [weightsChanged, setWeightsChanged] = useState(false);

  // GP Thresholds state (pt.112)
  const [gpThresholds, setGpThresholds] = useState<{ warn_gp_pct: number; auto_cap_gp_pct: number }>({ warn_gp_pct: 60, auto_cap_gp_pct: 85 });
  const [gpDefaults, setGpDefaults] = useState<{ warn_gp_pct: number; auto_cap_gp_pct: number }>({ warn_gp_pct: 60, auto_cap_gp_pct: 85 });
  const [savingGp, setSavingGp] = useState(false);
  const [gpChanged, setGpChanged] = useState(false);
  const [gpAudit, setGpAudit] = useState<any[]>([]);
  // pt.297 — Gold GP % colour tiers per karat (green floor / amber floor)
  type GoldTiers = Record<string, { green: number; amber: number }>;
  const GOLD_TIER_DEFAULTS: GoldTiers = { '24K': { green: 1.5, amber: 0.75 }, '22K': { green: 5, amber: 3 }, '18K': { green: 10, amber: 7 }, '14K': { green: 15, amber: 10 } };
  const [goldTiers, setGoldTiers] = useState<GoldTiers>(GOLD_TIER_DEFAULTS);
  const [goldTierText, setGoldTierText] = useState<Record<string, { green: string; amber: string }>>({});
  const currentUser = useAuthStore((s) => s.user);

  const karatOrder = (t: GoldTiers) => Object.keys(t).sort((a, b) => parseInt(b) - parseInt(a));
  const applyGoldTiers = (t: GoldTiers | undefined) => {
    const v = t && Object.keys(t).length ? t : GOLD_TIER_DEFAULTS;
    setGoldTiers(v);
    const txt: Record<string, { green: string; amber: string }> = {};
    Object.entries(v).forEach(([k, r]) => { txt[k] = { green: String(r.green), amber: String(r.amber) }; });
    setGoldTierText(txt);
  };

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [branchesRes, deptsRes, formsRes, weightsRes, gpRes] = await Promise.all([
        api.get('/branches', { params: { include_inactive: true } }),
        api.get('/departments'),
        api.get('/forms'),
        api.get('/settings/score-weights'),
        api.get('/settings/gp-thresholds'),
      ]);
      setBranches(branchesRes.data);
      setDepartments(deptsRes.data);
      setForms(formsRes.data);
      setScoreWeights(weightsRes.data.weights || {});
      if (gpRes?.data) {
        setGpThresholds({ warn_gp_pct: gpRes.data.warn_gp_pct, auto_cap_gp_pct: gpRes.data.auto_cap_gp_pct });
        if (gpRes.data.defaults) setGpDefaults(gpRes.data.defaults);
        applyGoldTiers(gpRes.data.gold_gp_tiers);
      }
      loadGpAudit();
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const updateWeight = (role: string, key: string, value: string) => {
    const numVal = parseFloat(value) / 100;
    if (isNaN(numVal) || numVal < 0 || numVal > 1) return;
    setScoreWeights(prev => ({
      ...prev,
      [role]: { ...prev[role], [key]: numVal }
    }));
    setWeightsChanged(true);
  };

  const getWeightTotal = (role: string) => {
    const w = scoreWeights[role];
    if (!w) return 0;
    return Math.round(((w.self || 0) + (w.reviewer_1 || 0) + (w.reviewer_2 || 0)) * 100);
  };

  const handleSaveWeights = async () => {
    const total = getWeightTotal(activeWeightRole);
    if (total !== 100) {
      alert(`Weights for ${ROLE_LABELS[activeWeightRole].title} must sum to 100%. Currently: ${total}%`);
      return;
    }
    setSavingWeights(true);
    try {
      await api.put('/settings/score-weights', { [activeWeightRole]: scoreWeights[activeWeightRole] });
      alert('Score weights saved successfully!');
      setWeightsChanged(false);
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error saving weights');
    } finally {
      setSavingWeights(false);
    }
  };

  const handleResetWeights = async () => {
    if (Platform.OS === 'web' && !window.confirm('Reset all score weights to defaults?')) return;
    try {
      const res = await api.post('/settings/score-weights/reset');
      setScoreWeights(res.data.weights);
      setWeightsChanged(false);
      alert('Score weights reset to defaults');
    } catch (error) {
      alert('Error resetting weights');
    }
  };

  // ── GP Thresholds handlers (pt.112) ──
  const loadGpAudit = async () => {
    try {
      const res = await api.get('/settings/gp-thresholds/audit', { params: { limit: 20 } });
      setGpAudit(res.data?.entries || []);
    } catch {
      // non-critical
    }
  };

  const updateGpField = (key: 'warn_gp_pct' | 'auto_cap_gp_pct', value: string) => {
    const n = parseFloat(value);
    setGpThresholds(prev => ({ ...prev, [key]: isNaN(n) ? 0 : n }));
    setGpChanged(true);
  };

  const updateGoldTier = (karat: string, key: 'green' | 'amber', value: string) => {
    setGoldTierText(prev => ({ ...prev, [karat]: { ...(prev[karat] || { green: '', amber: '' }), [key]: value } }));
    const n = parseFloat(value);
    setGoldTiers(prev => ({ ...prev, [karat]: { ...prev[karat], [key]: isNaN(n) ? 0 : n } }));
    setGpChanged(true);
  };

  const handleSaveGp = async () => {
    const { warn_gp_pct, auto_cap_gp_pct } = gpThresholds;
    if (!(warn_gp_pct > 0 && warn_gp_pct <= 100) || !(auto_cap_gp_pct > 0 && auto_cap_gp_pct <= 100)) {
      alert('Both percentages must be between 1 and 100.');
      return;
    }
    if (warn_gp_pct > auto_cap_gp_pct) {
      alert('Warn % cannot be greater than Auto-cap %.');
      return;
    }
    for (const [k, r] of Object.entries(goldTiers)) {
      if (!(r.green >= 0 && r.green <= 100) || !(r.amber >= 0 && r.amber <= 100)) { alert(`${k}: Gold GP % floors must be between 0 and 100.`); return; }
      if (r.amber > r.green) { alert(`${k}: the amber floor cannot be above the green floor.`); return; }
    }
    setSavingGp(true);
    try {
      const res = await api.put('/settings/gp-thresholds', {
        warn_gp_pct,
        auto_cap_gp_pct,
        gold_gp_tiers: goldTiers,
        changed_by: currentUser?.employee_id,
        changed_by_name: currentUser?.name,
      });
      if (res?.data?.gold_gp_tiers) applyGoldTiers(res.data.gold_gp_tiers);
      alert('GP thresholds saved. Auto-cap and Gold GP % colours apply live to all reports.');
      setGpChanged(false);
      loadGpAudit();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error saving GP thresholds');
    } finally {
      setSavingGp(false);
    }
  };

  const handleResetGp = async () => {
    if (Platform.OS === 'web' && !window.confirm('Reset GP thresholds to defaults (60% / 85%)?')) return;
    try {
      const res = await api.post('/settings/gp-thresholds/reset', null, {
        params: { changed_by: currentUser?.employee_id, changed_by_name: currentUser?.name },
      });
      setGpThresholds({ warn_gp_pct: res.data.warn_gp_pct, auto_cap_gp_pct: res.data.auto_cap_gp_pct });
      applyGoldTiers(res.data.gold_gp_tiers);
      setGpChanged(false);
      alert('GP thresholds reset to defaults.');
      loadGpAudit();
    } catch (error) {
      alert('Error resetting GP thresholds');
    }
  };

  const deleteForm = async (formId: string, title: string) => {
    if (Platform.OS === 'web' && !window.confirm(`Delete form "${title}" and all its responses, reviews, assignments?`)) return;
    setDeleting(formId);
    try {
      await api.delete(`/forms/${formId}`);
      setForms(forms.filter(f => f.form_id !== formId));
    } catch (error: any) {
      console.error('Error deleting form:', error);
    } finally {
      setDeleting(null);
    }
  };

  const handleAddBranch = async () => {
    setSaving(true);
    try {
      await api.post('/branches', branchForm);
      setShowBranchModal(false);
      setBranchForm({ branch_id: '', name: '', location: '' });
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error adding branch');
    } finally {
      setSaving(false);
    }
  };

  const handleAddDept = async () => {
    setSaving(true);
    try {
      await api.post('/departments', deptForm);
      setShowDeptModal(false);
      setDeptForm({ department_id: '', name: '' });
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error adding department');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteBranch = async (branchId: string) => {
    if (Platform.OS === 'web' && !window.confirm('Delete this branch?')) return;
    try {
      await api.delete(`/branches/${branchId}`);
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deleting branch');
    }
  };

  const handleDeleteDept = async (deptId: string) => {
    if (Platform.OS === 'web' && !window.confirm('Delete this department?')) return;
    try {
      await api.delete(`/departments/${deptId}`);
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deleting department');
    }
  };

  const handleClearAllData = async () => {
    if (Platform.OS === 'web' && !window.confirm('This will delete ALL forms, responses, and assessments. Are you sure?')) return;
    try {
      await api.post('/admin/clear-forms');
      alert('All forms and responses cleared!');
    } catch (error) {
      alert('Error clearing data');
    }
  };

  const handleResetDatabase = async () => {
    if (Platform.OS === 'web' && !window.confirm('This will reset the entire database except users. Are you absolutely sure?')) return;
    try {
      await api.post('/admin/reset-database');
      alert('Database reset successfully!');
    } catch (error) {
      alert('Error resetting database');
    }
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
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Settings</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.content}>
        {/* Branches Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Branches / Stores</Text>
            <TouchableOpacity 
              style={styles.addBtn}
              onPress={() => setShowBranchModal(true)}
            >
              <Ionicons name="add" size={20} color={Colors.white} />
              <Text style={styles.addBtnText}>Add Branch</Text>
            </TouchableOpacity>
          </View>
          
          {branches.length === 0 ? (
            <Text style={styles.emptyText}>No branches configured</Text>
          ) : (
            branches.map((branch) => (
              <View key={branch.branch_id} style={styles.listItem}>
                <View style={styles.listItemInfo}>
                  <Icon name="business" tone="primary" size={24} />
                  <View style={styles.listItemText}>
                    <Text style={styles.listItemTitle}>{branch.name}</Text>
                    <Text style={styles.listItemSubtitle}>{branch.branch_id} • {branch.location}</Text>
                  </View>
                </View>
                <TouchableOpacity 
                  style={styles.deleteBtn}
                  onPress={() => handleDeleteBranch(branch.branch_id)}
                >
                  <Icon name="trash-outline" tone="danger" size={20} />
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>

        {/* Departments Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Departments</Text>
            <TouchableOpacity 
              style={styles.addBtn}
              onPress={() => setShowDeptModal(true)}
            >
              <Ionicons name="add" size={20} color={Colors.white} />
              <Text style={styles.addBtnText}>Add Dept</Text>
            </TouchableOpacity>
          </View>
          
          {departments.length === 0 ? (
            <Text style={styles.emptyText}>No departments configured</Text>
          ) : (
            departments.map((dept: any) => (
              <View key={dept.department_id} style={styles.listItem}>
                <View style={styles.listItemInfo}>
                  <Icon name="briefcase" tone="primary" size={24} />
                  <View style={styles.listItemText}>
                    <Text style={styles.listItemTitle}>{dept.name}</Text>
                    <Text style={styles.listItemSubtitle}>{dept.department_id}</Text>
                  </View>
                </View>
                <TouchableOpacity 
                  style={styles.deleteBtn}
                  onPress={() => handleDeleteDept(dept.department_id)}
                >
                  <Icon name="trash-outline" tone="danger" size={20} />
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>

        {/* Score Weights Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <View>
              <Text style={styles.sectionTitle}>Performance Score Weights</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 4 }}>
                Adjust how much each reviewer's score counts toward the final score
              </Text>
            </View>
          </View>

          {/* Role Tabs */}
          <View style={styles.weightRoleTabs}>
            {Object.keys(ROLE_LABELS).map((role) => (
              <TouchableOpacity
                key={role}
                style={[styles.weightRoleTab, activeWeightRole === role && styles.weightRoleTabActive]}
                onPress={() => setActiveWeightRole(role)}
                data-testid={`weight-tab-${role}`}
              >
                <Text style={[styles.weightRoleTabText, activeWeightRole === role && styles.weightRoleTabTextActive]}>
                  {ROLE_LABELS[role].title}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {/* Weight Inputs */}
          {scoreWeights[activeWeightRole] && (
            <View style={styles.weightInputsContainer}>
              {(['self', 'reviewer_1', 'reviewer_2'] as const).map((key) => {
                const labels = ROLE_LABELS[activeWeightRole];
                const label = key === 'self' ? labels.self : key === 'reviewer_1' ? labels.reviewer_1 : labels.reviewer_2;
                const value = Math.round((scoreWeights[activeWeightRole]?.[key] || 0) * 100);

                return (
                  <View key={key} style={styles.weightRow}>
                    <View style={styles.weightLabelContainer}>
                      <Ionicons
                        name={key === 'self' ? 'person' : key === 'reviewer_1' ? 'people' : 'shield-checkmark'}
                        size={18}
                        color={key === 'self' ? '#3B82F6' : key === 'reviewer_1' ? '#8B5CF6' : '#10B981'}
                      />
                      <Text style={styles.weightLabel}>{label}</Text>
                    </View>
                    <View style={styles.weightValueContainer}>
                      {/* Visual bar */}
                      <View style={styles.weightBarTrack}>
                        <View
                          style={[
                            styles.weightBarFill,
                            {
                              width: `${value}%`,
                              backgroundColor: key === 'self' ? '#3B82F6' : key === 'reviewer_1' ? '#8B5CF6' : '#10B981',
                            },
                          ]}
                        />
                      </View>
                      {/* Input */}
                      <View style={styles.weightInputWrapper}>
                        <TextInput
                          style={styles.weightInput}
                          value={String(value)}
                          onChangeText={(v) => updateWeight(activeWeightRole, key, v)}
                          keyboardType="numeric"
                          maxLength={3}
                          data-testid={`weight-input-${key}`}
                        />
                        <Text style={styles.weightPercent}>%</Text>
                      </View>
                    </View>
                  </View>
                );
              })}

              {/* Total Indicator */}
              <View style={styles.weightTotalRow}>
                <Text style={styles.weightTotalLabel}>Total</Text>
                <Text
                  style={[
                    styles.weightTotalValue,
                    { color: getWeightTotal(activeWeightRole) === 100 ? '#10B981' : '#EF4444' },
                  ]}
                >
                  {getWeightTotal(activeWeightRole)}%
                  {getWeightTotal(activeWeightRole) === 100 ? ' (Valid)' : ' (Must be 100%)'}
                </Text>
              </View>

              {/* Save / Reset Buttons */}
              <View style={styles.weightActions}>
                <TouchableOpacity
                  style={styles.weightResetBtn}
                  onPress={handleResetWeights}
                  data-testid="reset-weights-btn"
                >
                  <Ionicons name="refresh" size={16} color={Colors.textSecondary} />
                  <Text style={styles.weightResetBtnText}>Reset All to Defaults</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[
                    styles.weightSaveBtn,
                    getWeightTotal(activeWeightRole) !== 100 && { opacity: 0.5 },
                  ]}
                  onPress={handleSaveWeights}
                  disabled={savingWeights || getWeightTotal(activeWeightRole) !== 100}
                  data-testid="save-weights-btn"
                >
                  {savingWeights ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <>
                      <Ionicons name="save" size={16} color="#fff" />
                      <Text style={styles.weightSaveBtnText}>Save {ROLE_LABELS[activeWeightRole].title} Weights</Text>
                    </>
                  )}
                </TouchableOpacity>
              </View>
            </View>
          )}
        </View>

        {/* GP Thresholds Section (pt.112) */}
        <View style={styles.section} data-testid="gp-thresholds-section" testID="gp-thresholds-section">
          <View style={styles.sectionHeader}>
            <View style={{ flex: 1 }}>
              <Text style={styles.sectionTitle}>GP Thresholds</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 4 }}>
                Tune the Gross Profit safeguards used across every sales report
              </Text>
            </View>
          </View>

          <View style={{ gap: 18, paddingHorizontal: 4 }}>
            <View style={styles.gpRow}>
              <View style={{ flex: 1, paddingRight: 12 }}>
                <Text style={styles.weightLabel}>Upload warning</Text>
                <Text style={styles.gpHint}>Flag any invoice whose Profit exceeds this % of its sale (shown while uploading).</Text>
              </View>
              <View style={styles.weightInputWrapper}>
                <TextInput
                  style={styles.weightInput}
                  value={String(gpThresholds.warn_gp_pct)}
                  onChangeText={(v) => updateGpField('warn_gp_pct', v)}
                  keyboardType="numeric"
                  maxLength={3}
                  data-testid="gp-warn-input"
                  testID="gp-warn-input"
                />
                <Text style={styles.weightPercent}>%</Text>
              </View>
            </View>

            <View style={styles.gpRow}>
              <View style={{ flex: 1, paddingRight: 12 }}>
                <Text style={styles.weightLabel}>Auto-cap (corrupt rows)</Text>
                <Text style={styles.gpHint}>Invoices with GP above this % of sale are treated as corrupt and neutralised in every GP report. Applies instantly.</Text>
              </View>
              <View style={styles.weightInputWrapper}>
                <TextInput
                  style={styles.weightInput}
                  value={String(gpThresholds.auto_cap_gp_pct)}
                  onChangeText={(v) => updateGpField('auto_cap_gp_pct', v)}
                  keyboardType="numeric"
                  maxLength={3}
                  data-testid="gp-cap-input"
                  testID="gp-cap-input"
                />
                <Text style={styles.weightPercent}>%</Text>
              </View>
            </View>

            {/* pt.297 — Gold GP % colour tiers per karat */}
            <View style={styles.goldTierBox} data-testid="gold-gp-tiers" testID="gold-gp-tiers">
              <Text style={styles.weightLabel}>Gold GP % colour tiers</Text>
              <Text style={styles.gpHint}>
                Purity tables (app · PDF · Excel) colour each karat's Gold GP % = (Making GP + Stone GP) ÷ Net Sales:
                green at/above the green floor, amber at/above the amber floor, red below it.
              </Text>
              <View style={styles.goldTierHeader}>
                <Text style={[styles.goldTierHead, { flex: 1 }]}>Karat</Text>
                <Text style={[styles.goldTierHead, { width: 96, color: '#15803D' }]}>Green ≥ %</Text>
                <Text style={[styles.goldTierHead, { width: 96, color: '#B45309' }]}>Amber ≥ %</Text>
              </View>
              {karatOrder(goldTiers).map((k) => (
                <View key={k} style={styles.goldTierRow} data-testid={`gold-tier-row-${k}`} testID={`gold-tier-row-${k}`}>
                  <Text style={styles.goldTierKarat}>{k}{k === '24K' ? '  (coins & bars)' : ''}</Text>
                  <View style={[styles.goldTierInputWrap, { borderColor: '#86EFAC', backgroundColor: '#F0FDF4' }]}>
                    <TextInput
                      style={styles.goldTierInput}
                      value={goldTierText[k]?.green ?? String(goldTiers[k].green)}
                      onChangeText={(v) => updateGoldTier(k, 'green', v)}
                      keyboardType="decimal-pad"
                      maxLength={5}
                      data-testid={`gold-tier-green-${k}`}
                      testID={`gold-tier-green-${k}`}
                    />
                  </View>
                  <View style={[styles.goldTierInputWrap, { borderColor: '#FCD34D', backgroundColor: '#FFFBEB' }]}>
                    <TextInput
                      style={styles.goldTierInput}
                      value={goldTierText[k]?.amber ?? String(goldTiers[k].amber)}
                      onChangeText={(v) => updateGoldTier(k, 'amber', v)}
                      keyboardType="decimal-pad"
                      maxLength={5}
                      data-testid={`gold-tier-amber-${k}`}
                      testID={`gold-tier-amber-${k}`}
                    />
                  </View>
                </View>
              ))}
              <Text style={[styles.gpHint, { marginTop: 6 }]}>Red = below the amber floor. Saved together with the thresholds above.</Text>
            </View>

            <View style={styles.weightActions}>
              <TouchableOpacity style={styles.weightResetBtn} onPress={handleResetGp} data-testid="gp-reset-btn" testID="gp-reset-btn">
                <Ionicons name="refresh" size={16} color={Colors.textSecondary} />
                <Text style={styles.weightResetBtnText}>Reset ({gpDefaults.warn_gp_pct}% / {gpDefaults.auto_cap_gp_pct}%)</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.weightSaveBtn, !gpChanged && { opacity: 0.5 }]}
                onPress={handleSaveGp}
                disabled={savingGp || !gpChanged}
                data-testid="gp-save-btn"
                testID="gp-save-btn"
              >
                {savingGp ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <>
                    <Ionicons name="save" size={16} color="#fff" />
                    <Text style={styles.weightSaveBtnText}>Save GP Thresholds</Text>
                  </>
                )}
              </TouchableOpacity>
            </View>

            {gpAudit.length > 0 && (
              <View style={styles.gpAuditBox} data-testid="gp-audit-log" testID="gp-audit-log">
                <Text style={styles.gpAuditTitle}>Change history</Text>
                {gpAudit.map((e: any, i: number) => {
                  const parts: string[] = [];
                  if (e.warn_gp_pct && e.warn_gp_pct.old !== e.warn_gp_pct.new) parts.push(`Warn ${e.warn_gp_pct.old}%→${e.warn_gp_pct.new}%`);
                  if (e.auto_cap_gp_pct && e.auto_cap_gp_pct.old !== e.auto_cap_gp_pct.new) parts.push(`Auto-cap ${e.auto_cap_gp_pct.old}%→${e.auto_cap_gp_pct.new}%`);
                  if (e.gold_gp_tiers && e.gold_gp_tiers.new && JSON.stringify(e.gold_gp_tiers.old) !== JSON.stringify(e.gold_gp_tiers.new)) {
                    const o = e.gold_gp_tiers.old || {}; const n = e.gold_gp_tiers.new || {};
                    Object.keys(n).forEach((k) => {
                      if (!o[k] || o[k].green !== n[k].green || o[k].amber !== n[k].amber) parts.push(`${k} Gold GP ${o[k] ? `${o[k].green}/${o[k].amber}` : '—'}→${n[k].green}/${n[k].amber}%`);
                    });
                  }
                  const summary = parts.length ? parts.join('  ·  ') : 'No value change';
                  return (
                    <View key={i} style={styles.gpAuditRow} data-testid={`gp-audit-row-${i}`} testID={`gp-audit-row-${i}`}>
                      <Ionicons name={e.action === 'reset' ? 'refresh-circle' : 'create'} size={16} color="#8B1A3A" style={{ marginTop: 1 }} />
                      <View style={{ flex: 1 }}>
                        <Text style={styles.gpAuditSummary}>{summary}{e.action === 'reset' ? '  (reset to defaults)' : ''}</Text>
                        <Text style={styles.gpAuditMeta}>{e.changed_by_name || e.changed_by} · {e.timestamp_display}</Text>
                      </View>
                    </View>
                  );
                })}
              </View>
            )}
          </View>
        </View>

        {/* pt.318 — IT setup ticket default checklists */}
        <View style={styles.section} data-testid="setup-templates-section" testID="setup-templates-section">
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Ionicons name="checkbox-outline" size={18} color="#0F766E" />
            <Text style={[styles.sectionTitle, { marginBottom: 0 }]}>IT Setup Checklists</Text>
          </View>
          <SetupChecklistTemplates />
          <TouchableOpacity style={{ marginTop: 10, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8, backgroundColor: '#0F766E' }} onPress={() => setSetupExtrasOpen(true)} testID="setup-extras-open">
            <Ionicons name="people-outline" size={15} color="#fff" />
            <Text style={{ color: '#fff', fontWeight: '800', fontSize: 12.5 }}>Item steps · role profiles · new-joiner kits</Text>
          </TouchableOpacity>
          <SetupChecklistTemplatesModal visible={setupExtrasOpen} onClose={() => setSetupExtrasOpen(false)} />
        </View>

        {/* Danger Zone */}
        <View style={styles.dangerSection}>
          <Text style={styles.dangerTitle}>Danger Zone</Text>
          <Text style={styles.dangerDescription}>
            These actions are irreversible. Use with caution.
          </Text>
          
          <TouchableOpacity 
            style={styles.dangerButton}
            onPress={handleClearAllData}
          >
            <Ionicons name="trash-outline" size={20} color={Colors.white} />
            <Text style={styles.dangerButtonText}>Clear All Forms & Responses</Text>
          </TouchableOpacity>

          <TouchableOpacity 
            style={[styles.dangerButton, { backgroundColor: '#D32F2F' }]}
            onPress={handleResetDatabase}
          >
            <Text style={{ fontSize: 20, color: Colors.white }}>•</Text>
            <Text style={styles.dangerButtonText}>Reset Entire Database</Text>
          </TouchableOpacity>
        </View>

        {/* Delete Individual Forms */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Delete Individual Forms</Text>
          {forms.length === 0 ? (
            <Text style={{ color: Colors.textSecondary, textAlign: 'center', padding: 20 }}>No forms found</Text>
          ) : (
            forms.map((form: any) => (
              <View key={form.form_id} style={styles.formDeleteRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.formDeleteTitle}>{form.title}</Text>
                  <Text style={styles.formDeleteSub}>{form.form_type} | {form.status} | {form.questions?.length || 0} questions</Text>
                </View>
                <TouchableOpacity
                  style={styles.formDeleteBtn}
                  onPress={() => deleteForm(form.form_id, form.title)}
                  disabled={deleting === form.form_id}
                >
                  {deleting === form.form_id ? (
                    <ActivityIndicator size="small" color={Colors.white} />
                  ) : (
                    <Text style={{ color: Colors.white, fontSize: 12, fontWeight: '600' }}>🗑️ Delete</Text>
                  )}
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>
      </ScrollView>

      {/* Branch Modal */}
      <Modal visible={showBranchModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Add Branch</Text>
            
            <Text style={styles.inputLabel}>Branch ID</Text>
            <TextInput
              style={styles.input}
              value={branchForm.branch_id}
              onChangeText={(v) => setBranchForm({ ...branchForm, branch_id: v })}
              placeholder="BR001"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Name</Text>
            <TextInput
              style={styles.input}
              value={branchForm.name}
              onChangeText={(v) => setBranchForm({ ...branchForm, name: v })}
              placeholder="Main Store"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Location</Text>
            <TextInput
              style={styles.input}
              value={branchForm.location}
              onChangeText={(v) => setBranchForm({ ...branchForm, location: v })}
              placeholder="Dubai Mall"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity 
                style={styles.cancelBtn}
                onPress={() => setShowBranchModal(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={styles.saveBtn}
                onPress={handleAddBranch}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={Colors.white} size="small" />
                ) : (
                  <Text style={styles.saveBtnText}>Add</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Department Modal */}
      <Modal visible={showDeptModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Add Department</Text>
            
            <Text style={styles.inputLabel}>Department ID</Text>
            <TextInput
              style={styles.input}
              value={deptForm.department_id}
              onChangeText={(v) => setDeptForm({ ...deptForm, department_id: v })}
              placeholder="DEPT001"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Name</Text>
            <TextInput
              style={styles.input}
              value={deptForm.name}
              onChangeText={(v) => setDeptForm({ ...deptForm, name: v })}
              placeholder="Sales"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity 
                style={styles.cancelBtn}
                onPress={() => setShowDeptModal(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={styles.saveBtn}
                onPress={handleAddDept}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={Colors.white} size="small" />
                ) : (
                  <Text style={styles.saveBtnText}>Add</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    marginRight: 16,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  section: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  addBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.primary,
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
  },
  addBtnText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: '500',
  },
  emptyText: {
    color: Colors.textSecondary,
    textAlign: 'center',
    paddingVertical: 20,
  },
  listItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  listItemInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  listItemText: {
    flex: 1,
  },
  listItemTitle: {
    fontSize: 16,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  listItemSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  deleteBtn: {
    padding: 8,
  },
  dangerSection: {
    backgroundColor: '#FFEBEE',
    borderRadius: 12,
    padding: 16,
    marginBottom: 32,
  },
  dangerTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.error,
    marginBottom: 8,
  },
  dangerDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  dangerButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.error,
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginBottom: 12,
  },
  dangerButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  formDeleteRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  formDeleteTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  formDeleteSub: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  formDeleteBtn: {
    backgroundColor: Colors.error,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 6,
    marginLeft: 8,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
  },
  modalContent: {
    backgroundColor: Colors.white,
    borderRadius: 16,
    padding: 20,
    width: '90%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 20,
  },
  inputLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  input: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    paddingHorizontal: 12,
    paddingVertical: 12,
    borderRadius: 8,
    fontSize: 16,
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  modalActions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 12,
    marginTop: 8,
  },
  cancelBtn: {
    paddingVertical: 10,
    paddingHorizontal: 16,
  },
  cancelBtnText: {
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  saveBtn: {
    backgroundColor: Colors.primary,
    paddingVertical: 10,
    paddingHorizontal: 20,
    borderRadius: 8,
    minWidth: 80,
    alignItems: 'center',
  },
  saveBtnText: {
    color: Colors.white,
    fontWeight: '600',
  },
  // Score Weights styles
  weightRoleTabs: {
    flexDirection: 'row',
    backgroundColor: '#F3F4F6',
    borderRadius: 10,
    padding: 4,
    marginBottom: 20,
  },
  weightRoleTab: {
    flex: 1,
    paddingVertical: 10,
    alignItems: 'center',
    borderRadius: 8,
  },
  weightRoleTabActive: {
    backgroundColor: Colors.primary,
  },
  weightRoleTabText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  weightRoleTabTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  weightInputsContainer: {
    gap: 16,
  },
  weightRow: {
    gap: 8,
  },
  weightLabelContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
  },
  weightLabel: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  weightValueContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  weightBarTrack: {
    flex: 1,
    height: 8,
    backgroundColor: '#E5E7EB',
    borderRadius: 4,
    overflow: 'hidden',
  },
  weightBarFill: {
    height: '100%',
    borderRadius: 4,
  },
  weightInputWrapper: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F9FAFB',
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
    minWidth: 72,
  },
  weightInput: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    width: 36,
    textAlign: 'right',
  },
  weightPercent: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginLeft: 2,
  },
  weightTotalRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    marginTop: 4,
  },
  weightTotalLabel: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  weightTotalValue: {
    fontSize: 15,
    fontWeight: '700',
  },
  weightActions: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 8,
  },
  gpRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  gpHint: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
    lineHeight: 15,
  },
  goldTierBox: {
    borderWidth: 1,
    borderColor: '#F3E8C8',
    backgroundColor: '#FFFDF7',
    borderRadius: 10,
    padding: 12,
    gap: 6,
  },
  goldTierHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    paddingBottom: 4,
    borderBottomWidth: 1,
    borderBottomColor: '#F3E8C8',
  },
  goldTierHead: {
    fontSize: 11,
    fontWeight: '700',
    color: Colors.textSecondary,
    textAlign: 'center',
  },
  goldTierRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingVertical: 3,
  },
  goldTierKarat: {
    flex: 1,
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  goldTierInputWrap: {
    width: 88,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  goldTierInput: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'right',
  },
  gpAuditBox: {
    marginTop: 8,
    borderTopWidth: 1,
    borderTopColor: '#E5E7EB',
    paddingTop: 12,
    gap: 8,
  },
  gpAuditTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: '#1A1A2E',
    marginBottom: 2,
  },
  gpAuditRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
  },
  gpAuditSummary: {
    fontSize: 12.5,
    fontWeight: '600',
    color: '#1A1A2E',
  },
  gpAuditMeta: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 1,
  },
  weightResetBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  weightResetBtnText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  weightSaveBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: Colors.primary,
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 8,
  },
  weightSaveBtnText: {
    fontSize: 13,
    color: '#fff',
    fontWeight: '600',
  },
});
