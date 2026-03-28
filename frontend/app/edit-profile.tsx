import React, { useState, useEffect, useMemo } from 'react';
import { View, Text, TextInput, ScrollView, TouchableOpacity, StyleSheet, SafeAreaView, Alert, Platform, Modal, FlatList } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

const NATIONALITIES = [
  'Afghan','Albanian','Algerian','American','Argentinian','Australian','Bahraini','Bangladeshi','Belgian','Brazilian',
  'British','Canadian','Chinese','Colombian','Dutch','Egyptian','Emirati','Ethiopian','Filipino','French',
  'German','Ghanaian','Greek','Indian','Indonesian','Iranian','Iraqi','Irish','Italian','Japanese',
  'Jordanian','Kenyan','Korean','Kuwaiti','Lebanese','Malaysian','Mexican','Moroccan','Nepalese','New Zealander',
  'Nigerian','Norwegian','Omani','Pakistani','Palestinian','Peruvian','Polish','Portuguese','Qatari','Romanian',
  'Russian','Saudi','Singaporean','Somali','South African','Spanish','Sri Lankan','Sudanese','Swedish','Swiss',
  'Syrian','Thai','Tunisian','Turkish','Ugandan','Ukrainian','Vietnamese','Yemeni','Zimbabwean',
];

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];

function getDaysInMonth(month: number, year: number) {
  return new Date(year, month, 0).getDate();
}

// Simple Calendar Picker Component
function CalendarPicker({ value, onChange, onClose }: { value: string; onChange: (v: string) => void; onClose: () => void }) {
  const today = new Date();
  const parsed = value ? parseDateStr(value) : null;
  const [year, setYear] = useState(parsed ? parsed.year : 1990);
  const [month, setMonth] = useState(parsed ? parsed.month : 1);
  const [selectedDay, setSelectedDay] = useState(parsed ? parsed.day : 0);

  const daysInMonth = getDaysInMonth(month, year);
  const firstDow = new Date(year, month - 1, 1).getDay();
  const days = [];
  for (let i = 0; i < firstDow; i++) days.push(0);
  for (let d = 1; d <= daysInMonth; d++) days.push(d);

  const years = [];
  for (let y = today.getFullYear(); y >= 1950; y--) years.push(y);

  const confirmDate = () => {
    if (selectedDay > 0) {
      const dd = String(selectedDay).padStart(2, '0');
      const mm = String(month).padStart(2, '0');
      onChange(`${dd}/${mm}/${year}`);
      onClose();
    }
  };

  return (
    <View style={calStyles.container}>
      <View style={calStyles.header}>
        <Text style={calStyles.title}>Select Date of Birth</Text>
        <TouchableOpacity onPress={onClose}><Text style={calStyles.closeBtn}>Close</Text></TouchableOpacity>
      </View>
      <View style={calStyles.navRow}>
        <TouchableOpacity onPress={() => { if (month === 1) { setMonth(12); setYear(y => y - 1); } else setMonth(m => m - 1); setSelectedDay(0); }}>
          <Text style={calStyles.navArrow}>{'<'}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => {}} style={calStyles.monthLabel}>
          <Text style={calStyles.monthText}>{MONTHS[month - 1]} {year}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => { if (month === 12) { setMonth(1); setYear(y => y + 1); } else setMonth(m => m + 1); setSelectedDay(0); }}>
          <Text style={calStyles.navArrow}>{'>'}</Text>
        </TouchableOpacity>
      </View>
      {/* Year selector */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={calStyles.yearScroll}>
        {years.map(y => (
          <TouchableOpacity key={y} onPress={() => { setYear(y); setSelectedDay(0); }} style={[calStyles.yearChip, year === y && calStyles.yearChipActive]}>
            <Text style={[calStyles.yearChipText, year === y && calStyles.yearChipTextActive]}>{y}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
      {/* Day headers */}
      <View style={calStyles.dayHeaderRow}>
        {['Su','Mo','Tu','We','Th','Fr','Sa'].map(d => (
          <Text key={d} style={calStyles.dayHeaderText}>{d}</Text>
        ))}
      </View>
      {/* Days grid */}
      <View style={calStyles.daysGrid}>
        {days.map((d, i) => (
          <TouchableOpacity
            key={i}
            style={[calStyles.dayCell, d === selectedDay && d > 0 && calStyles.dayCellSelected]}
            onPress={() => d > 0 && setSelectedDay(d)}
            disabled={d === 0}
          >
            <Text style={[calStyles.dayText, d === selectedDay && d > 0 && calStyles.dayTextSelected, d === 0 && { color: 'transparent' }]}>
              {d || ''}
            </Text>
          </TouchableOpacity>
        ))}
      </View>
      <TouchableOpacity style={[calStyles.confirmBtn, selectedDay === 0 && { opacity: 0.4 }]} onPress={confirmDate} disabled={selectedDay === 0}>
        <Text style={calStyles.confirmBtnText}>
          {selectedDay > 0 ? `Select ${String(selectedDay).padStart(2,'0')}/${String(month).padStart(2,'0')}/${year}` : 'Pick a day'}
        </Text>
      </TouchableOpacity>
    </View>
  );
}

function parseDateStr(s: string): { day: number; month: number; year: number } | null {
  const parts = s.split('/');
  if (parts.length === 3) {
    return { day: parseInt(parts[0]), month: parseInt(parts[1]), year: parseInt(parts[2]) };
  }
  return null;
}

// Validation helpers
function isValidEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

function isAlphaOnly(s: string): boolean {
  return /^[A-Za-z\s.'-]+$/.test(s);
}

function isValidUAEPhone(phone: string): boolean {
  const cleaned = phone.replace(/[\s-]/g, '');
  return /^\+971\d{9}$/.test(cleaned);
}

function formatUAEPhone(input: string): string {
  let digits = input.replace(/[^0-9]/g, '');
  if (digits.startsWith('971')) digits = digits.substring(3);
  if (digits.length > 9) digits = digits.substring(0, 9);
  return '+971' + digits;
}

export default function EditProfile() {
  const user = useAuthStore((s) => s.user);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [original, setOriginal] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [pendingRequest, setPendingRequest] = useState<any>(null);
  const [successMsg, setSuccessMsg] = useState('');
  const [showCalendar, setShowCalendar] = useState(false);
  const [showNationality, setShowNationality] = useState(false);
  const [nationalitySearch, setNationalitySearch] = useState('');

  useEffect(() => {
    const init: Record<string, string> = {};
    ['name','email','phone','address','nationality','date_of_birth','emergency_contact','emergency_phone'].forEach(k => {
      init[k] = (user as any)?.[k] || '';
    });
    // Ensure phone fields have +971 prefix
    if (init.phone && !init.phone.startsWith('+971')) init.phone = '+971' + init.phone.replace(/[^0-9]/g, '');
    if (init.emergency_phone && !init.emergency_phone.startsWith('+971')) init.emergency_phone = '+971' + init.emergency_phone.replace(/[^0-9]/g, '');
    setFields(init);
    setOriginal(init);
    checkPending();
  }, [user]);

  const checkPending = async () => {
    try {
      const res = await api.get(`/profile-update-requests?employee_id=${user?.employee_id}&status=pending`);
      if (res.data && res.data.length > 0) setPendingRequest(res.data[0]);
    } catch (e) {}
  };

  const validate = (): boolean => {
    const errs: Record<string, string> = {};
    const f = fields;
    if (f.name && !isAlphaOnly(f.name)) errs.name = 'Name must contain only letters';
    if (f.email && !isValidEmail(f.email)) errs.email = 'Must be a valid email with @';
    if (f.phone && !isValidUAEPhone(f.phone)) errs.phone = 'Must be +971 followed by 9 digits';
    if (f.emergency_contact && !isAlphaOnly(f.emergency_contact)) errs.emergency_contact = 'Name must contain only letters';
    if (f.emergency_phone && !isValidUAEPhone(f.emergency_phone)) errs.emergency_phone = 'Must be +971 followed by 9 digits';
    if (f.date_of_birth && !parseDateStr(f.date_of_birth)) errs.date_of_birth = 'Use DD/MM/YYYY format';
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const changedFields = () => {
    const changes: Record<string, string> = {};
    Object.keys(fields).forEach(k => {
      if (fields[k] !== original[k] && fields[k].trim()) changes[k] = fields[k].trim();
    });
    return changes;
  };

  const handleSubmit = async () => {
    if (!validate()) return;
    const changes = changedFields();
    if (Object.keys(changes).length === 0) {
      Alert.alert('No Changes', 'Please modify at least one field to submit.');
      return;
    }
    setSubmitting(true);
    try {
      await api.post('/profile-update-requests', {
        employee_id: user?.employee_id,
        employee_name: user?.name || '',
        changes,
      });
      setSuccessMsg('Your update request has been submitted for review by HR.');
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to submit request';
      Alert.alert('Error', typeof msg === 'string' ? msg : 'Submission failed');
    } finally {
      setSubmitting(false);
    }
  };

  const filteredNationalities = useMemo(() => {
    if (!nationalitySearch) return NATIONALITIES;
    return NATIONALITIES.filter(n => n.toLowerCase().includes(nationalitySearch.toLowerCase()));
  }, [nationalitySearch]);

  if (successMsg) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.centerWrap}>
          <Text style={styles.successTitle}>Request Submitted</Text>
          <Text style={styles.successText}>{successMsg}</Text>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => router.back()}>
            <Text style={styles.primaryBtnText}>Back to Profile</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  if (pendingRequest) {
    return (
      <SafeAreaView style={styles.container}>
        <ScrollView style={styles.scroll}>
          <View style={styles.header}>
            <BackButton />
            <Text style={styles.title}>Edit Profile</Text>
          </View>
          <View style={styles.pendingCard}>
            <Text style={styles.pendingTitle}>Pending Review</Text>
            <Text style={styles.pendingText}>You already have a profile update waiting for HR approval.</Text>
            <View style={styles.changesList}>
              {Object.entries(pendingRequest.changes || {}).map(([k, v]) => (
                <View key={k} style={styles.changeRow}>
                  <Text style={styles.changeLabel}>{k.replace(/_/g, ' ')}</Text>
                  <Text style={styles.changeValue}>{String(v)}</Text>
                </View>
              ))}
            </View>
            <Text style={styles.pendingDate}>Submitted: {new Date(pendingRequest.created_at).toLocaleDateString()}</Text>
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  const hasChanges = Object.keys(changedFields()).length > 0;

  const updateField = (key: string, val: string) => {
    setFields(prev => ({ ...prev, [key]: val }));
    setErrors(prev => { const n = { ...prev }; delete n[key]; return n; });
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>Edit Profile</Text>
          <Text style={styles.subtitle}>Changes will be sent to HR for approval</Text>
        </View>

        <View style={styles.card}>
          {/* Full Name - Alpha only */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Full Name</Text>
            <TextInput
              style={[styles.input, errors.name && styles.inputError]}
              value={fields.name}
              onChangeText={t => { const cleaned = t.replace(/[^A-Za-z\s.'-]/g, ''); updateField('name', cleaned); }}
              placeholder="Your full name"
              placeholderTextColor={Colors.textDisabled}
              data-testid="edit-name"
            />
            {errors.name && <Text style={styles.errorText}>{errors.name}</Text>}
          </View>

          {/* Email - must have @ */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Email</Text>
            <TextInput
              style={[styles.input, errors.email && styles.inputError]}
              value={fields.email}
              onChangeText={t => updateField('email', t)}
              placeholder="your.email@example.com"
              placeholderTextColor={Colors.textDisabled}
              keyboardType="email-address"
              autoCapitalize="none"
              data-testid="edit-email"
            />
            {fields.email && fields.email.length > 0 && !fields.email.includes('@') && (
              <Text style={styles.hintText}>Email must contain @</Text>
            )}
            {errors.email && <Text style={styles.errorText}>{errors.email}</Text>}
          </View>

          {/* Phone - UAE +971 + 9 digits */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Phone Number</Text>
            <View style={styles.phoneRow}>
              <View style={styles.phonePrefix}><Text style={styles.phonePrefixText}>+971</Text></View>
              <TextInput
                style={[styles.input, styles.phoneInput, errors.phone && styles.inputError]}
                value={(fields.phone || '').replace('+971', '')}
                onChangeText={t => {
                  const digits = t.replace(/[^0-9]/g, '').substring(0, 9);
                  updateField('phone', '+971' + digits);
                }}
                placeholder="XX XXX XXXX"
                placeholderTextColor={Colors.textDisabled}
                keyboardType="number-pad"
                maxLength={9}
                data-testid="edit-phone"
              />
            </View>
            {fields.phone && fields.phone.length > 4 && fields.phone.replace('+971', '').replace(/[^0-9]/g, '').length !== 9 && (
              <Text style={styles.hintText}>Enter 9 digits after +971</Text>
            )}
            {errors.phone && <Text style={styles.errorText}>{errors.phone}</Text>}
          </View>

          {/* Address - Free text */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Address</Text>
            <TextInput
              style={[styles.input, styles.multiline]}
              value={fields.address}
              onChangeText={t => updateField('address', t)}
              placeholder="Your current address"
              placeholderTextColor={Colors.textDisabled}
              multiline
              data-testid="edit-address"
            />
          </View>

          {/* Nationality - Dropdown */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Nationality</Text>
            <TouchableOpacity style={styles.dropdownBtn} onPress={() => setShowNationality(true)} data-testid="edit-nationality">
              <Text style={[styles.dropdownText, !fields.nationality && { color: Colors.textDisabled }]}>
                {fields.nationality || 'Select nationality'}
              </Text>
              <Text style={styles.dropdownArrow}>v</Text>
            </TouchableOpacity>
          </View>

          {/* Date of Birth - Calendar */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Date of Birth</Text>
            <TouchableOpacity style={styles.dropdownBtn} onPress={() => setShowCalendar(true)} data-testid="edit-dob">
              <Text style={[styles.dropdownText, !fields.date_of_birth && { color: Colors.textDisabled }]}>
                {fields.date_of_birth || 'Select date of birth'}
              </Text>
              <Text style={styles.dropdownArrow}>*</Text>
            </TouchableOpacity>
            {errors.date_of_birth && <Text style={styles.errorText}>{errors.date_of_birth}</Text>}
          </View>

          {/* Emergency Contact - Alpha only */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Emergency Contact Name</Text>
            <TextInput
              style={[styles.input, errors.emergency_contact && styles.inputError]}
              value={fields.emergency_contact}
              onChangeText={t => { const cleaned = t.replace(/[^A-Za-z\s.'-]/g, ''); updateField('emergency_contact', cleaned); }}
              placeholder="Emergency contact person"
              placeholderTextColor={Colors.textDisabled}
              data-testid="edit-emergency-contact"
            />
            {errors.emergency_contact && <Text style={styles.errorText}>{errors.emergency_contact}</Text>}
          </View>

          {/* Emergency Phone - +971 + 9 digits */}
          <View style={styles.fieldWrap}>
            <Text style={styles.label}>Emergency Phone</Text>
            <View style={styles.phoneRow}>
              <View style={styles.phonePrefix}><Text style={styles.phonePrefixText}>+971</Text></View>
              <TextInput
                style={[styles.input, styles.phoneInput, errors.emergency_phone && styles.inputError]}
                value={(fields.emergency_phone || '').replace('+971', '')}
                onChangeText={t => {
                  const digits = t.replace(/[^0-9]/g, '').substring(0, 9);
                  updateField('emergency_phone', '+971' + digits);
                }}
                placeholder="XX XXX XXXX"
                placeholderTextColor={Colors.textDisabled}
                keyboardType="number-pad"
                maxLength={9}
                data-testid="edit-emergency-phone"
              />
            </View>
            {errors.emergency_phone && <Text style={styles.errorText}>{errors.emergency_phone}</Text>}
          </View>

          <TouchableOpacity
            style={[styles.submitBtn, (!hasChanges || submitting) && { opacity: 0.5 }]}
            onPress={handleSubmit}
            disabled={!hasChanges || submitting}
            data-testid="submit-profile-update-btn"
          >
            <Text style={styles.submitBtnText}>{submitting ? 'Submitting...' : 'Submit for Approval'}</Text>
          </TouchableOpacity>
        </View>
        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Calendar Modal */}
      <Modal visible={showCalendar} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <CalendarPicker
            value={fields.date_of_birth}
            onChange={v => updateField('date_of_birth', v)}
            onClose={() => setShowCalendar(false)}
          />
        </View>
      </Modal>

      {/* Nationality Modal */}
      <Modal visible={showNationality} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.natModal}>
            <View style={styles.natHeader}>
              <Text style={styles.natTitle}>Select Nationality</Text>
              <TouchableOpacity onPress={() => setShowNationality(false)}><Text style={calStyles.closeBtn}>Close</Text></TouchableOpacity>
            </View>
            <TextInput
              style={styles.natSearch}
              value={nationalitySearch}
              onChangeText={setNationalitySearch}
              placeholder="Search nationality..."
              placeholderTextColor={Colors.textDisabled}
              data-testid="nationality-search"
            />
            <FlatList
              data={filteredNationalities}
              keyExtractor={item => item}
              style={styles.natList}
              renderItem={({ item }) => (
                <TouchableOpacity
                  style={[styles.natItem, fields.nationality === item && styles.natItemActive]}
                  onPress={() => { updateField('nationality', item); setShowNationality(false); setNationalitySearch(''); }}
                >
                  <Text style={[styles.natItemText, fields.nationality === item && styles.natItemTextActive]}>{item}</Text>
                </TouchableOpacity>
              )}
            />
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const calStyles = StyleSheet.create({
  container: { backgroundColor: Colors.cardBackground, borderRadius: 20, padding: 20, margin: 20, maxHeight: '90%' },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  closeBtn: { fontSize: 15, color: Colors.primary, fontWeight: '600' },
  navRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  navArrow: { fontSize: 20, color: Colors.primary, fontWeight: '700', paddingHorizontal: 12 },
  monthLabel: { flex: 1, alignItems: 'center' },
  monthText: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  yearScroll: { maxHeight: 36, marginBottom: 12 },
  yearChip: { paddingHorizontal: 14, paddingVertical: 6, borderRadius: 16, backgroundColor: Colors.background, marginRight: 6, borderWidth: 1, borderColor: Colors.border },
  yearChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  yearChipText: { fontSize: 13, color: Colors.textSecondary },
  yearChipTextActive: { color: '#fff', fontWeight: '600' },
  dayHeaderRow: { flexDirection: 'row', marginBottom: 6 },
  dayHeaderText: { flex: 1, textAlign: 'center', fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  daysGrid: { flexDirection: 'row', flexWrap: 'wrap' },
  dayCell: { width: '14.28%', aspectRatio: 1, alignItems: 'center', justifyContent: 'center', borderRadius: 20 },
  dayCellSelected: { backgroundColor: Colors.primary },
  dayText: { fontSize: 14, color: Colors.textPrimary },
  dayTextSelected: { color: '#fff', fontWeight: '700' },
  confirmBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, alignItems: 'center', marginTop: 12 },
  confirmBtnText: { color: '#fff', fontSize: 15, fontWeight: '700' },
});

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { flex: 1 },
  header: { padding: 20, paddingTop: 12 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  fieldWrap: { marginBottom: 18 },
  label: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  inputError: { borderColor: '#DC2626' },
  multiline: { minHeight: 80, textAlignVertical: 'top' },
  errorText: { fontSize: 12, color: '#DC2626', marginTop: 4 },
  hintText: { fontSize: 12, color: '#D97706', marginTop: 4 },
  changedHint: { fontSize: 11, color: '#2563EB', marginTop: 4, fontWeight: '600' },
  phoneRow: { flexDirection: 'row', alignItems: 'center' },
  phonePrefix: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, marginRight: 8, borderRightWidth: 0, borderTopRightRadius: 0, borderBottomRightRadius: 0 },
  phonePrefixText: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  phoneInput: { flex: 1, borderTopLeftRadius: 0, borderBottomLeftRadius: 0 },
  dropdownBtn: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  dropdownText: { fontSize: 16, color: Colors.textPrimary },
  dropdownArrow: { fontSize: 14, color: Colors.textSecondary },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 8 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  centerWrap: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32 },
  successTitle: { fontSize: 22, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  successText: { fontSize: 15, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24, lineHeight: 22 },
  primaryBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, width: '100%', alignItems: 'center' },
  primaryBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  pendingCard: { backgroundColor: '#FEF3C7', margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: '#FDE68A' },
  pendingTitle: { fontSize: 18, fontWeight: '700', color: '#92400E', marginBottom: 8 },
  pendingText: { fontSize: 14, color: '#78350F', marginBottom: 12, lineHeight: 20 },
  changesList: { marginBottom: 12 },
  changeRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#FDE68A' },
  changeLabel: { fontSize: 13, color: '#92400E', textTransform: 'capitalize', fontWeight: '500' },
  changeValue: { fontSize: 13, color: '#78350F', maxWidth: '60%', textAlign: 'right' },
  pendingDate: { fontSize: 12, color: '#A16207' },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'center' },
  natModal: { backgroundColor: Colors.cardBackground, borderRadius: 20, margin: 20, maxHeight: '80%', padding: 20 },
  natHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  natTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  natSearch: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, fontSize: 15, color: Colors.textPrimary, marginBottom: 8 },
  natList: { maxHeight: 300 },
  natItem: { paddingVertical: 12, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  natItemActive: { backgroundColor: Colors.primaryLight },
  natItemText: { fontSize: 15, color: Colors.textPrimary },
  natItemTextActive: { color: Colors.primary, fontWeight: '600' },
});
