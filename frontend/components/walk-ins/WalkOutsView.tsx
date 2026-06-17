import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, TextInput, Modal, Switch, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors } from './constants';
import { styles } from './styles';

const STATUSES = ['Pending', 'Contacted', 'Converted', 'Lost'];
const STATUS_COLORS: Record<string, string> = {
  Pending: '#F59E0B', Contacted: '#3B82F6', Converted: '#10B981', Lost: '#EF4444',
};

const COUNTRIES: Record<string, { code: string; len: number; label: string }> = {
  AE: { code: '+971', len: 9, label: '🇦🇪 +971' },
  IN: { code: '+91', len: 10, label: '🇮🇳 +91' },
};
const parseMobile = (m?: string) => {
  const s = m || '';
  if (s.startsWith('+971')) return { country: 'AE', digits: s.slice(4).replace(/\D/g, '') };
  if (s.startsWith('+91')) return { country: 'IN', digits: s.slice(3).replace(/\D/g, '') };
  return { country: 'AE', digits: s.replace(/\D/g, '') };
};

const notify = (title: string, msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(`${title}\n\n${msg}`);
  else { const { Alert } = require('react-native'); Alert.alert(title, msg); }
};

const fmtDate = (iso: string) => {
  if (!iso) return '';
  const p = iso.split('-');
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : iso;
};

interface Props {
  user: any;
  isManagerLevel: boolean;
  isDirector: boolean;
  isOperational: boolean;
  branches: string[];
  canAdd: boolean;
  canExport: boolean;
}

const emptyForm = {
  customer_name: '', mobile: '', item_type: '', description: '',
  salesperson_id: '', senior_manager_informed: false, director_informed: false,
  follow_up_status: 'Pending', branch: '',
};

export const WalkOutsView: React.FC<Props> = ({ user, isManagerLevel, isDirector, isOperational, branches, canAdd, canExport }) => {
  const [items, setItems] = useState<any[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [branchFilter, setBranchFilter] = useState<string>('');
  const [showForm, setShowForm] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [form, setForm] = useState<any>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [staff, setStaff] = useState<any[]>([]);
  const [showStaffPicker, setShowStaffPicker] = useState(false);
  const [showBranchPicker, setShowBranchPicker] = useState(false);
  const [myBranch, setMyBranch] = useState('');
  const [mobileCountry, setMobileCountry] = useState('AE');

  const multiBranch = branches.length > 1;
  // A logger always logs for their OWN branch (auto). The picker is only a
  // fallback for head-office/owner users who have no single retail branch.
  const canPickBranch = !myBranch;

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    setLoading(true);
    try {
      const sp = statusFilter ? `&status=${statusFilter}` : '';
      const bp = branchFilter ? `&branch=${encodeURIComponent(branchFilter)}` : '';
      const r = await api.get(`/walk-ins/walk-outs?employee_id=${user.employee_id}${sp}${bp}`);
      setItems(r.data.walk_outs || []);
      setCounts(r.data.status_counts || {});
    } catch { setItems([]); }
    setLoading(false);
  }, [user?.employee_id, statusFilter, branchFilter]);

  useEffect(() => { load(); }, [load]);

  const loadStaff = async (branch?: string) => {
    try {
      const bp = branch ? `&branch=${encodeURIComponent(branch)}` : '';
      const r = await api.get(`/walk-ins/walk-outs/staff?employee_id=${user?.employee_id}${bp}`);
      setStaff(r.data.staff || []);
      if (!branch) setMyBranch(r.data.branch || '');
      return r.data.branch || '';
    } catch { setStaff([]); return ''; }
  };

  const openAdd = async () => {
    setEditId(null);
    setMobileCountry('AE');
    setForm({ ...emptyForm });
    setShowForm(true);
    const b = await loadStaff();  // no branch arg → returns the logger's OWN branch
    setForm((f: any) => ({ ...f, branch: b }));
  };

  const openEdit = (w: any) => {
    setEditId(w.id);
    const pm = parseMobile(w.mobile);
    setMobileCountry(pm.country);
    setForm({
      customer_name: w.customer_name, mobile: pm.digits, item_type: w.item_type,
      description: w.description, salesperson_id: w.salesperson_id,
      senior_manager_informed: w.senior_manager_informed, director_informed: w.director_informed,
      follow_up_status: w.follow_up_status, branch: w.branch,
    });
    loadStaff(w.branch);
    setShowForm(true);
  };

  const save = async () => {
    if (!form.customer_name.trim()) { notify('Required', 'Enter the customer name'); return; }
    if (!form.item_type.trim()) { notify('Required', 'Enter the type of item the customer was looking for'); return; }
    if (!editId && canPickBranch && !form.branch) { notify('Required', 'Select a branch'); return; }
    const cc = COUNTRIES[mobileCountry];
    const digits = (form.mobile || '').replace(/\D/g, '');
    if (digits && digits.length !== cc.len) {
      notify('Invalid mobile', `${cc.label} number must be exactly ${cc.len} digits.`);
      return;
    }
    const mobileFull = digits ? `${cc.code}${digits}` : '';
    setSaving(true);
    try {
      if (editId) {
        await api.put(`/walk-ins/walk-outs/${editId}?employee_id=${user?.employee_id}`, {
          customer_name: form.customer_name, mobile: mobileFull, item_type: form.item_type,
          description: form.description, salesperson_id: form.salesperson_id,
          senior_manager_informed: form.senior_manager_informed, director_informed: form.director_informed,
          follow_up_status: form.follow_up_status,
        });
      } else {
        await api.post(`/walk-ins/walk-outs?employee_id=${user?.employee_id}`, { ...form, mobile: mobileFull });
      }
      setShowForm(false); setForm(emptyForm); setEditId(null);
      load();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed to save walk-out'); }
    setSaving(false);
  };

  const exportCsv = () => {
    if (!items.length) { notify('Nothing to export', 'There are no walk-outs in the current view.'); return; }
    const headers = ['Date', 'Branch', 'Customer Name', 'Mobile', 'Item Type', 'Description (size/design)',
      'Salesperson Attended', 'Senior Manager Informed', 'Director Informed', 'Follow-up Status', 'Logged By'];
    const esc = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = items.map(w => [
      fmtDate(w.date), w.branch, w.customer_name, w.mobile, w.item_type, w.description,
      w.salesperson_name || w.salesperson_id, w.senior_manager_informed ? 'Yes' : 'No',
      w.director_informed ? 'Yes' : 'No', w.follow_up_status, w.created_by_name || w.created_by,
    ].map(esc).join(','));
    const csv = [headers.map(esc).join(','), ...rows].join('\n');
    const stamp = new Date().toISOString().slice(0, 10);
    const filename = `walk-outs_${branchFilter || 'all'}_${stamp}.csv`;
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = filename; a.click();
      URL.revokeObjectURL(url);
    } else {
      notify('Export', 'CSV export is available on the web app.');
    }
  };

  const total = items.length;

  return (
    <View data-testid="walkouts-view">
      {/* Header actions */}
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8, paddingHorizontal: 4 }}>
        <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.text }}>Lost-Sale Tracker ({total})</Text>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          {canExport && (
            <TouchableOpacity onPress={exportCsv} style={s.exportBtn} testID="walkout-export-btn" data-testid="walkout-export-btn">
              <Ionicons name="download-outline" size={14} color={WColors.primary} />
              <Text style={s.exportTxt}>Export</Text>
            </TouchableOpacity>
          )}
          {canAdd && (
            <TouchableOpacity onPress={openAdd} style={s.addBtn} testID="walkout-add-btn" data-testid="walkout-add-btn">
              <Ionicons name="add" size={16} color="#FFF" />
              <Text style={s.addTxt}>Log Walk-Out</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>

      {/* Status filter chips */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
        <TouchableOpacity onPress={() => setStatusFilter('')} style={[s.chip, !statusFilter && s.chipActive]} testID="walkout-filter-all" data-testid="walkout-filter-all">
          <Text style={[s.chipTxt, !statusFilter && s.chipTxtActive]}>All</Text>
        </TouchableOpacity>
        {STATUSES.map(st => (
          <TouchableOpacity key={st} onPress={() => setStatusFilter(st)} style={[s.chip, statusFilter === st && { backgroundColor: STATUS_COLORS[st] }]} testID={`walkout-filter-${st}`} data-testid={`walkout-filter-${st}`}>
            <Text style={[s.chipTxt, statusFilter === st && s.chipTxtActive]}>{st} ({counts[st] || 0})</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {/* Branch filter for multi-branch viewers */}
      {(isManagerLevel || isDirector || isOperational) && multiBranch && (
        <TouchableOpacity onPress={() => setShowBranchPicker(true)} style={s.branchFilter} testID="walkout-branchfilter-btn" data-testid="walkout-branchfilter-btn">
          <Ionicons name="funnel-outline" size={14} color={branchFilter ? WColors.accent : WColors.textLight} />
          <Text style={[s.branchFilterTxt, branchFilter && { color: WColors.accent }]}>{branchFilter || 'All branches'}</Text>
        </TouchableOpacity>
      )}

      {loading ? (
        <View style={{ padding: 40, alignItems: 'center' }}><ActivityIndicator size="large" color={WColors.primary} /></View>
      ) : total === 0 ? (
        <Text style={styles.noData}>No walk-outs logged yet. Tap "Log Walk-Out" to capture a lost sale.</Text>
      ) : (
        items.map(w => (
          <View key={w.id} style={s.card} testID={`walkout-card-${w.id}`}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <View style={{ flex: 1 }}>
                <Text style={s.custName}>{w.customer_name}</Text>
                <Text style={s.metaTxt}>{w.item_type}{w.mobile ? ` · ${w.mobile}` : ''}</Text>
              </View>
              <View style={[s.statusPill, { backgroundColor: STATUS_COLORS[w.follow_up_status] || '#9CA3AF' }]}>
                <Text style={s.statusPillTxt}>{w.follow_up_status}</Text>
              </View>
            </View>
            {!!w.description && <Text style={s.descTxt}>{w.description}</Text>}
            <View style={s.rowWrap}>
              <Text style={s.tag}>🏬 {w.branch}</Text>
              <Text style={s.tag}>📅 {fmtDate(w.date)}</Text>
              {!!w.salesperson_name && <Text style={s.tag}>👤 {w.salesperson_name}</Text>}
            </View>
            <View style={s.rowWrap}>
              <Text style={[s.infoTag, { color: w.senior_manager_informed ? WColors.success : WColors.textLight }]}>
                {w.senior_manager_informed ? '✓' : '✗'} Sr. Manager informed
              </Text>
              <Text style={[s.infoTag, { color: w.director_informed ? WColors.success : WColors.textLight }]}>
                {w.director_informed ? '✓' : '✗'} Director informed
              </Text>
            </View>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 }}>
              <Text style={{ fontSize: 10, color: WColors.textLight }}>by {w.created_by_name || w.created_by}</Text>
              <TouchableOpacity onPress={() => openEdit(w)} style={s.editBtn} testID={`walkout-edit-${w.id}`} data-testid={`walkout-edit-${w.id}`}>
                <Ionicons name="create-outline" size={14} color={WColors.primary} />
                <Text style={s.editTxt}>Update</Text>
              </TouchableOpacity>
            </View>
          </View>
        ))
      )}
      <View style={{ height: 30 }} />

      {/* Add / Edit form modal */}
      <Modal visible={showForm} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '90%' }]}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <Text style={styles.modalTitle}>{editId ? 'Update Walk-Out' : 'Log Walk-Out (Lost Sale)'}</Text>
              <TouchableOpacity onPress={() => setShowForm(false)} testID="walkout-cancel-btn" data-testid="walkout-cancel-btn"><Ionicons name="close" size={24} color={WColors.textLight} /></TouchableOpacity>
            </View>
            <ScrollView>
              <Text style={s.label}>Customer Name *</Text>
              <TextInput style={styles.input} value={form.customer_name} onChangeText={(v) => setForm({ ...form, customer_name: v })} placeholder="Customer name" testID="walkout-customer-name" />

              <Text style={s.label}>Mobile</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <View style={{ flexDirection: 'row', gap: 6 }}>
                  {Object.keys(COUNTRIES).map((k) => (
                    <TouchableOpacity key={k} onPress={() => { setMobileCountry(k); setForm((f: any) => ({ ...f, mobile: (f.mobile || '').replace(/\D/g, '').slice(0, COUNTRIES[k].len) })); }}
                      style={[s.ccBtn, mobileCountry === k && s.ccBtnActive]} testID={`walkout-cc-${k}`}>
                      <Text style={[s.ccTxt, mobileCountry === k && { color: '#FFF' }]}>{COUNTRIES[k].label}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
                <TextInput style={[styles.input, { flex: 1, marginBottom: 0 }]} value={form.mobile}
                  onChangeText={(v) => setForm({ ...form, mobile: v.replace(/\D/g, '').slice(0, COUNTRIES[mobileCountry].len) })}
                  placeholder={`${COUNTRIES[mobileCountry].len} digits`} keyboardType="number-pad"
                  maxLength={COUNTRIES[mobileCountry].len} testID="walkout-mobile" />
              </View>

              <Text style={s.label}>Type of item looking for *</Text>
              <TextInput style={styles.input} value={form.item_type} onChangeText={(v) => setForm({ ...form, item_type: v })} placeholder="e.g. Gold bangle, Diamond ring" testID="walkout-item-type" />

              <Text style={s.label}>Description (size / design)</Text>
              <TextInput style={[styles.input, { minHeight: 60, textAlignVertical: 'top' }]} value={form.description} onChangeText={(v) => setForm({ ...form, description: v })} placeholder="Size, design, weight, budget..." multiline testID="walkout-description" />

              {!editId && canPickBranch && (
                <>
                  <Text style={s.label}>Branch *</Text>
                  <TouchableOpacity style={styles.pickerBtn} onPress={() => setShowBranchPicker(true)} testID="walkout-branch-picker">
                    <Text style={{ fontSize: 13, color: form.branch ? WColors.text : WColors.textLight }}>{form.branch || 'Select branch'}</Text>
                    <Ionicons name="chevron-down" size={16} color={WColors.textLight} />
                  </TouchableOpacity>
                </>
              )}
              {!!form.branch && (editId || !canPickBranch) && (
                <View style={s.branchBadge} testID="walkout-branch-readonly">
                  <Ionicons name="storefront-outline" size={14} color={WColors.primary} />
                  <Text style={s.branchBadgeTxt}>Branch: {form.branch}</Text>
                </View>
              )}

              <Text style={s.label}>Salesperson attended</Text>
              <TouchableOpacity style={styles.pickerBtn} onPress={() => { loadStaff(form.branch || undefined); setShowStaffPicker(true); }} testID="walkout-salesperson">
                <Text style={{ fontSize: 13, color: form.salesperson_id ? WColors.text : WColors.textLight }}>
                  {staff.find(x => x.employee_id === form.salesperson_id)?.name || (form.salesperson_id ? form.salesperson_id : 'Select salesperson')}
                </Text>
                <Ionicons name="chevron-down" size={16} color={WColors.textLight} />
              </TouchableOpacity>

              <View style={s.toggleRow}>
                <Text style={s.toggleLabel}>Senior Manager informed</Text>
                <Switch value={form.senior_manager_informed} onValueChange={(v) => setForm({ ...form, senior_manager_informed: v })} testID="walkout-senior-toggle" />
              </View>
              <View style={s.toggleRow}>
                <Text style={s.toggleLabel}>Director informed</Text>
                <Switch value={form.director_informed} onValueChange={(v) => setForm({ ...form, director_informed: v })} testID="walkout-director-toggle" />
              </View>

              <Text style={s.label}>Follow-up status</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
                {STATUSES.map(st => (
                  <TouchableOpacity key={st} onPress={() => setForm({ ...form, follow_up_status: st })}
                    style={[s.statusChoice, form.follow_up_status === st && { backgroundColor: STATUS_COLORS[st], borderColor: STATUS_COLORS[st] }]}
                    testID={`walkout-status-${st}`} data-testid={`walkout-status-${st}`}>
                    <Text style={[s.statusChoiceTxt, form.follow_up_status === st && { color: '#FFF' }]}>{st}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </ScrollView>
            <TouchableOpacity style={[s.saveBtn, saving && { opacity: 0.6 }]} onPress={save} disabled={saving} testID="walkout-save-btn" data-testid="walkout-save-btn">
              {saving ? <ActivityIndicator color="#FFF" /> : (
                <><Ionicons name="checkmark-circle" size={18} color="#FFF" /><Text style={s.saveTxt}>{editId ? 'Save Changes' : 'Save Walk-Out'}</Text></>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Staff picker */}
      <Modal visible={showStaffPicker} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Select Salesperson</Text>
            <ScrollView style={{ maxHeight: 400 }}>
              <TouchableOpacity style={styles.branchOption} onPress={() => { setForm({ ...form, salesperson_id: '' }); setShowStaffPicker(false); }}>
                <Text style={[styles.branchOptionText, { color: WColors.textLight }]}>— None —</Text>
              </TouchableOpacity>
              {staff.map(st => (
                <TouchableOpacity key={st.employee_id} style={styles.branchOption} onPress={() => { setForm({ ...form, salesperson_id: st.employee_id }); setShowStaffPicker(false); }} testID={`walkout-staff-${st.employee_id}`}>
                  <Text style={styles.branchOptionText}>{st.name} <Text style={{ color: WColors.textLight, fontSize: 11 }}>({st.employee_id})</Text></Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity style={styles.modalClose} onPress={() => setShowStaffPicker(false)}><Text style={styles.modalCloseText}>Cancel</Text></TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Branch picker (form + filter) */}
      <Modal visible={showBranchPicker} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Select Branch</Text>
            <ScrollView style={{ maxHeight: 400 }}>
              {showForm ? null : (
                <TouchableOpacity style={styles.branchOption} onPress={() => { setBranchFilter(''); setShowBranchPicker(false); }}>
                  <Text style={[styles.branchOptionText, { color: WColors.info }]}>All branches</Text>
                </TouchableOpacity>
              )}
              {branches.map(b => (
                <TouchableOpacity key={b} style={styles.branchOption} onPress={() => {
                  if (showForm) { setForm({ ...form, branch: b, salesperson_id: '' }); loadStaff(b); }
                  else setBranchFilter(b);
                  setShowBranchPicker(false);
                }} testID={`walkout-branchopt-${b}`}>
                  <Text style={styles.branchOptionText}>{b}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity style={styles.modalClose} onPress={() => setShowBranchPicker(false)}><Text style={styles.modalCloseText}>Cancel</Text></TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
};

const s = {
  addBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, backgroundColor: WColors.primary, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8 },
  addTxt: { color: '#FFF', fontSize: 12, fontWeight: '700' as const, marginLeft: 4 },
  exportBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, backgroundColor: '#EEF2FF', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8 },
  exportTxt: { color: WColors.primary, fontSize: 12, fontWeight: '700' as const, marginLeft: 4 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 14, marginRight: 8, backgroundColor: '#F3F4F6' },
  chipActive: { backgroundColor: WColors.primary },
  chipTxt: { fontSize: 12, color: WColors.textLight, fontWeight: '600' as const },
  chipTxtActive: { color: '#FFF' },
  branchFilter: { flexDirection: 'row' as const, alignItems: 'center' as const, alignSelf: 'flex-start' as const, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 12, backgroundColor: '#F3F4F6', marginBottom: 8 },
  branchFilterTxt: { fontSize: 11, color: WColors.textLight, marginLeft: 4, fontWeight: '600' as const },
  branchBadge: { flexDirection: 'row' as const, alignItems: 'center' as const, alignSelf: 'flex-start' as const, marginTop: 10, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: '#EEF2FF' },
  branchBadgeTxt: { fontSize: 12, fontWeight: '700' as const, color: WColors.primary, marginLeft: 6 },
  ccBtn: { paddingHorizontal: 10, paddingVertical: 10, borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: WColors.white },
  ccBtnActive: { backgroundColor: WColors.primary, borderColor: WColors.primary },
  ccTxt: { fontSize: 12, fontWeight: '700' as const, color: WColors.text },
  card: { backgroundColor: WColors.white, borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  custName: { fontSize: 14, fontWeight: '700' as const, color: WColors.text },
  metaTxt: { fontSize: 12, color: WColors.textLight, marginTop: 2 },
  descTxt: { fontSize: 12, color: WColors.text, marginTop: 6, fontStyle: 'italic' as const },
  rowWrap: { flexDirection: 'row' as const, flexWrap: 'wrap' as const, gap: 8, marginTop: 6 },
  tag: { fontSize: 11, color: WColors.text, backgroundColor: '#F3F4F6', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  infoTag: { fontSize: 11, fontWeight: '600' as const },
  statusPill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
  statusPillTxt: { color: '#FFF', fontSize: 11, fontWeight: '700' as const },
  editBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 8, backgroundColor: '#EEF2FF' },
  editTxt: { fontSize: 11, fontWeight: '700' as const, color: WColors.primary, marginLeft: 4 },
  label: { fontSize: 12, fontWeight: '600' as const, color: WColors.text, marginBottom: 4, marginTop: 10 },
  toggleRow: { flexDirection: 'row' as const, alignItems: 'center' as const, justifyContent: 'space-between' as const, marginTop: 12, paddingVertical: 4 },
  toggleLabel: { fontSize: 13, fontWeight: '600' as const, color: WColors.text },
  statusChoice: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: WColors.white },
  statusChoiceTxt: { fontSize: 12, fontWeight: '600' as const, color: WColors.text },
  saveBtn: { flexDirection: 'row' as const, alignItems: 'center' as const, justifyContent: 'center' as const, backgroundColor: WColors.success, padding: 14, borderRadius: 10, marginTop: 12 },
  saveTxt: { color: '#FFF', fontSize: 14, fontWeight: '700' as const, marginLeft: 6 },
};
