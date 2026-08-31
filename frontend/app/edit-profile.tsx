import React, { useState, useEffect, useMemo } from 'react';
import { View, Text, TextInput, ScrollView, TouchableOpacity, StyleSheet, SafeAreaView, Alert, Modal, FlatList, Platform } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

// Fallbacks only used if masters API fails
const FALLBACK_NATIONALITIES = ['EMIRATI','INDIAN','FILIPINO','PAKISTANI','BANGLADESHI','OTHER'];
const FALLBACK_RELIGIONS = ['ISLAM','CHRISTIANITY','HINDUISM','BUDDHISM','OTHER','PREFER NOT TO SAY'];
const FALLBACK_LANGUAGES = ['ARABIC','HINDI','MALAYALAM','ENGLISH','TAGALOG','URDU','OTHER'];
const FALLBACK_HOBBIES = ['READING','SPORTS','MUSIC','TRAVEL','COOKING','PHOTOGRAPHY','FITNESS'];

const COUNTRY_CODES = [
  {code:'+971',name:'UAE',digits:9},{code:'+91',name:'India',digits:10},{code:'+966',name:'Saudi',digits:9},
  {code:'+968',name:'Oman',digits:8},{code:'+973',name:'Bahrain',digits:8},{code:'+974',name:'Qatar',digits:8},
  {code:'+965',name:'Kuwait',digits:8},{code:'+44',name:'UK',digits:10},{code:'+1',name:'US/CA',digits:10},
  {code:'+63',name:'Philippines',digits:10},{code:'+92',name:'Pakistan',digits:10},{code:'+880',name:'Bangladesh',digits:10},
  {code:'+977',name:'Nepal',digits:10},{code:'+94',name:'Sri Lanka',digits:9},{code:'+62',name:'Indonesia',digits:12},
  {code:'+20',name:'Egypt',digits:10},{code:'+86',name:'China',digits:11},
];

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];

function getDaysInMonth(month: number, year: number) { return new Date(year, month, 0).getDate(); }

function CalendarPicker({ label, value, onChange, onClose, startYear, futureYears }: { label?: string; value: string; onChange: (v: string) => void; onClose: () => void; startYear?: number; futureYears?: number }) {
  const today = new Date();
  const parsed = value ? parseDateStr(value) : null;
  const defaultYear = parsed ? parsed.year : (startYear || 1990);
  const [year, setYear] = useState(defaultYear);
  const [month, setMonth] = useState(parsed ? parsed.month : 1);
  const [selectedDay, setSelectedDay] = useState(parsed ? parsed.day : 0);
  const [showYearPicker, setShowYearPicker] = useState(false);
  const daysInMonth = getDaysInMonth(month, year);
  const firstDow = new Date(year, month - 1, 1).getDay();
  const days: number[] = [];
  for (let i = 0; i < firstDow; i++) days.push(0);
  for (let d = 1; d <= daysInMonth; d++) days.push(d);
  const maxYear = today.getFullYear() + (futureYears || 0);
  const minYear = startYear || 1950;
  const years: number[] = [];
  for (let y = maxYear; y >= minYear; y--) years.push(y);

  if (showYearPicker) {
    return (
      <View style={calS.container}>
        <View style={calS.header}>
          <Text style={calS.title}>Select Year</Text>
          <TouchableOpacity onPress={() => setShowYearPicker(false)}><Text style={calS.closeBtn}>Back</Text></TouchableOpacity>
        </View>
        <FlatList
          data={years}
          keyExtractor={y => String(y)}
          style={{ maxHeight: 300 }}
          numColumns={4}
          renderItem={({ item: y }) => (
            <TouchableOpacity 
              style={[calS.yearGridItem, year === y && calS.yearGridItemActive]} 
              onPress={() => { setYear(y); setSelectedDay(0); setShowYearPicker(false); }}
            >
              <Text style={[calS.yearGridText, year === y && calS.yearGridTextActive]}>{y}</Text>
            </TouchableOpacity>
          )}
        />
      </View>
    );
  }

  return (
    <View style={calS.container}>
      <View style={calS.header}>
        <Text style={calS.title}>{label || 'Select Date'}</Text>
        <TouchableOpacity onPress={onClose}><Text style={calS.closeBtn}>Close</Text></TouchableOpacity>
      </View>
      <View style={calS.navRow}>
        <TouchableOpacity onPress={() => { if (month === 1) { setMonth(12); setYear(y => y - 1); } else setMonth(m => m - 1); setSelectedDay(0); }}>
          <Text style={calS.navArrow}>{'<'}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => setShowYearPicker(true)}>
          <Text style={calS.monthYearBtn}>{MONTHS[month - 1]} {year} ▾</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={() => { if (month === 12) { setMonth(1); setYear(y => y + 1); } else setMonth(m => m + 1); setSelectedDay(0); }}>
          <Text style={calS.navArrow}>{'>'}</Text>
        </TouchableOpacity>
      </View>
      <View style={calS.monthsRow}>
        {MONTHS.map((m, i) => (
          <TouchableOpacity key={m} style={[calS.monthChip, month === i + 1 && calS.monthChipActive]} onPress={() => { setMonth(i + 1); setSelectedDay(0); }}>
            <Text style={[calS.monthChipText, month === i + 1 && calS.monthChipTextActive]}>{m.substring(0, 3)}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <View style={calS.dayHeaderRow}>
        {['Su','Mo','Tu','We','Th','Fr','Sa'].map(d => <Text key={d} style={calS.dayHeaderText}>{d}</Text>)}
      </View>
      <View style={calS.daysGrid}>
        {days.map((d, i) => (
          <TouchableOpacity key={i} style={[calS.dayCell, d === selectedDay && d > 0 && calS.dayCellSelected]} onPress={() => d > 0 && setSelectedDay(d)} disabled={d === 0}>
            <Text style={[calS.dayText, d === selectedDay && d > 0 && calS.dayTextSelected, d === 0 && { color: 'transparent' }]}>{d || ''}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <TouchableOpacity style={[calS.confirmBtn, selectedDay === 0 && { opacity: 0.4 }]} onPress={() => { if (selectedDay > 0) { onChange(`${String(selectedDay).padStart(2,'0')}/${String(month).padStart(2,'0')}/${year}`); onClose(); } }} disabled={selectedDay === 0}>
        <Text style={calS.confirmBtnText}>{selectedDay > 0 ? `Select ${String(selectedDay).padStart(2,'0')}/${String(month).padStart(2,'0')}/${year}` : 'Pick a day'}</Text>
      </TouchableOpacity>
    </View>
  );
}

function SearchableDropdown({ title, data, value, onChange, onClose }: { title: string; data: string[]; value: string; onChange: (v: string) => void; onClose: () => void }) {
  const [search, setSearch] = useState('');
  const filtered = useMemo(() => {
    if (!search) return data;
    return data.filter(item => item.toLowerCase().includes(search.toLowerCase()));
  }, [search, data]);

  return (
    <View style={dropS.modal}>
      <View style={dropS.header}>
        <Text style={dropS.title}>{title}</Text>
        <TouchableOpacity onPress={onClose}><Text style={calS.closeBtn}>Close</Text></TouchableOpacity>
      </View>
      <TextInput style={dropS.search} value={search} onChangeText={setSearch} placeholder={`Search ${title.toLowerCase()}...`} placeholderTextColor={Colors.textDisabled} />
      <FlatList
        data={filtered}
        keyExtractor={item => item}
        style={dropS.list}
        renderItem={({ item }) => (
          <TouchableOpacity style={[dropS.item, value === item && dropS.itemActive]} onPress={() => { onChange(item); onClose(); setSearch(''); }}>
            <Text style={[dropS.itemText, value === item && dropS.itemTextActive]}>{item}</Text>
          </TouchableOpacity>
        )}
      />
    </View>
  );
}

function MultiSelectDropdown({ title, data, value, onChange, onClose }: { title: string; data: string[]; value: string; onChange: (v: string) => void; onClose: () => void }) {
  const [search, setSearch] = useState('');
  const selected = useMemo(() => value ? value.split(',').map(s => s.trim()).filter(Boolean) : [], [value]);
  const filtered = useMemo(() => {
    if (!search) return data;
    return data.filter(item => item.toLowerCase().includes(search.toLowerCase()));
  }, [search, data]);

  const toggleItem = (item: string) => {
    let newList: string[];
    if (selected.includes(item)) {
      newList = selected.filter(s => s !== item);
    } else {
      newList = [...selected, item];
    }
    onChange(newList.join(', '));
  };

  return (
    <View style={dropS.modal}>
      <View style={dropS.header}>
        <Text style={dropS.title}>{title}</Text>
        <TouchableOpacity onPress={onClose}><Text style={calS.closeBtn}>Done ({selected.length})</Text></TouchableOpacity>
      </View>
      {selected.length > 0 && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
          {selected.map(item => (
            <TouchableOpacity key={item} onPress={() => toggleItem(item)} style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.primaryLight, borderRadius: 16, paddingHorizontal: 10, paddingVertical: 5 }}>
              <Text style={{ fontSize: 13, color: Colors.primaryDark, marginRight: 4 }}>{item}</Text>
              <Text style={{ fontSize: 14, color: Colors.primary, fontWeight: '700' }}>x</Text>
            </TouchableOpacity>
          ))}
        </View>
      )}
      <TextInput style={dropS.search} value={search} onChangeText={setSearch} placeholder={`Search ${title.toLowerCase()}...`} placeholderTextColor={Colors.textDisabled} />
      <FlatList
        data={filtered}
        keyExtractor={item => item}
        style={dropS.list}
        renderItem={({ item }) => {
          const isSelected = selected.includes(item);
          return (
            <TouchableOpacity style={[dropS.item, isSelected && dropS.itemActive]} onPress={() => toggleItem(item)}>
              <Text style={[dropS.itemText, isSelected && dropS.itemTextActive]}>{isSelected ? '\u2713 ' : ''}{item}</Text>
            </TouchableOpacity>
          );
        }}
      />
    </View>
  );
}

function parseDateStr(s: string): { day: number; month: number; year: number } | null {
  if (!s) return null;
  // Handle DD/MM/YYYY
  const slashParts = s.split('/');
  if (slashParts.length === 3) return { day: parseInt(slashParts[0]), month: parseInt(slashParts[1]), year: parseInt(slashParts[2]) };
  // Handle YYYY-MM-DD (ISO format from DB)
  const dashParts = s.split('-');
  if (dashParts.length === 3 && dashParts[0].length === 4) return { day: parseInt(dashParts[2]), month: parseInt(dashParts[1]), year: parseInt(dashParts[0]) };
  // Handle DD-MM-YYYY
  if (dashParts.length === 3 && dashParts[2].length === 4) return { day: parseInt(dashParts[0]), month: parseInt(dashParts[1]), year: parseInt(dashParts[2]) };
  return null;
}

function formatDateDisplay(s: string): string {
  if (!s) return '';
  const parsed = parseDateStr(s);
  if (parsed) return `${String(parsed.day).padStart(2,'0')}/${String(parsed.month).padStart(2,'0')}/${parsed.year}`;
  return s;
}

function isValidEmail(e: string) { return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e); }
function isAlphaOnly(s: string) { return /^[A-Za-z\s.'-]+$/.test(s); }
function isValidPhone(p: string): boolean {
  const cleaned = p.replace(/[\s-]/g, '');
  for (const cc of COUNTRY_CODES) {
    if (cleaned.startsWith(cc.code)) {
      const digits = cleaned.slice(cc.code.length);
      if (/^\d+$/.test(digits) && digits.length === cc.digits) return true;
    }
  }
  return false;
}
function getPhoneError(p: string): string {
  const cleaned = p.replace(/[\s-]/g, '');
  for (const cc of COUNTRY_CODES) {
    if (cleaned.startsWith(cc.code)) {
      const digits = cleaned.slice(cc.code.length);
      return `${cc.code} (${cc.name}) requires ${cc.digits} digits after code`;
    }
  }
  return 'Use country code (e.g. +971, +91) followed by digits';
}

const ALL_FIELDS = [
  'first_name','middle_name','last_name','email','work_email','personal_email','phone','address',
  'nationality','religion','mother_tongue','date_of_birth','hobbies',
  'emergency_contact','emergency_phone',
  'passport_number','passport_issue_date','passport_expiry',
  'visa_number','visa_issue_date','visa_expiry',
];

export default function EditProfile() {
  const user = useAuthStore((s) => s.user);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [original, setOriginal] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [pendingRequest, setPendingRequest] = useState<any>(null);
  const [successMsg, setSuccessMsg] = useState('');
  const [activeModal, setActiveModal] = useState<string>('');

  // Master settings from backend
  const [masterNationalities, setMasterNationalities] = useState<string[]>(FALLBACK_NATIONALITIES);
  const [masterReligions, setMasterReligions] = useState<string[]>(FALLBACK_RELIGIONS);
  const [masterLanguages, setMasterLanguages] = useState<string[]>(FALLBACK_LANGUAGES);
  const [masterHobbies, setMasterHobbies] = useState<string[]>(FALLBACK_HOBBIES);

  // Fetch master settings from backend
  useEffect(() => {
    const fetchMasters = async () => {
      try {
        const res = await api.get('/masters');
        const data = res.data;
        if (data.nationality?.length) setMasterNationalities(data.nationality.map((i: any) => i.value));
        if (data.religion?.length) setMasterReligions(data.religion.map((i: any) => i.value));
        if (data.mother_tongue?.length) setMasterLanguages(data.mother_tongue.map((i: any) => i.value));
        if (data.hobbies?.length) setMasterHobbies(data.hobbies.map((i: any) => i.value));
      } catch (e) {
        console.log('Failed to load masters, using fallbacks');
      }
    };
    fetchMasters();
  }, []);

  useEffect(() => {
    const init: Record<string, string> = {};
    ALL_FIELDS.forEach(k => { init[k] = (user as any)?.[k] || ''; });
    // Initialize email from work_email (official) first, then personal_email
    if (!init.email) {
      init.email = (user as any)?.work_email || (user as any)?.personal_email || '';
    }
    // Auto-split existing name if first_name is empty
    if (!init.first_name && (user as any)?.name) {
      const parts = ((user as any).name || '').split(' ');
      init.first_name = parts[0] || '';
      init.middle_name = parts.length > 2 ? parts.slice(1, -1).join(' ') : '';
      init.last_name = parts.length > 1 ? parts[parts.length - 1] : '';
    }
    // Convert date fields from any format (YYYY-MM-DD) to DD/MM/YYYY display
    const dateFields = ['date_of_birth', 'passport_issue_date', 'passport_expiry', 'visa_issue_date', 'visa_expiry'];
    dateFields.forEach(f => {
      if (init[f]) {
        const parsed = parseDateStr(init[f]);
        if (parsed) init[f] = `${String(parsed.day).padStart(2,'0')}/${String(parsed.month).padStart(2,'0')}/${parsed.year}`;
      }
    });
    if (init.phone && !init.phone.startsWith('+')) init.phone = '+971' + init.phone.replace(/[^0-9]/g, '');
    if (init.emergency_phone && !init.emergency_phone.startsWith('+')) init.emergency_phone = '+971' + init.emergency_phone.replace(/[^0-9]/g, '');
    setFields(init);
    setOriginal(init);
    checkPending();
  }, [user]);

  const checkPending = async () => {
    if (isSuperAdmin) return; // SuperAdmin doesn't need approval
    try {
      const res = await api.get(`/profile-update-requests?employee_id=${user?.employee_id}&status=pending`);
      if (res.data?.length > 0) setPendingRequest(res.data[0]);
    } catch (e) {}
  };

  const validate = (): boolean => {
    const errs: Record<string, string> = {};
    const f = fields;
    if (f.first_name && !isAlphaOnly(f.first_name)) errs.first_name = 'Letters only';
    if (f.middle_name && !isAlphaOnly(f.middle_name)) errs.middle_name = 'Letters only';
    if (f.last_name && !isAlphaOnly(f.last_name)) errs.last_name = 'Letters only';
    if (f.work_email && !isValidEmail(f.work_email)) errs.work_email = 'Must be valid email with @';
    if (f.personal_email && !isValidEmail(f.personal_email)) errs.personal_email = 'Must be valid email with @';
    if (f.phone && !isValidPhone(f.phone)) errs.phone = getPhoneError(f.phone);
    if (f.emergency_contact && !isAlphaOnly(f.emergency_contact)) errs.emergency_contact = 'Letters only';
    if (f.emergency_phone && !isValidPhone(f.emergency_phone)) errs.emergency_phone = getPhoneError(f.emergency_phone);
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const changedFields = () => {
    const changes: Record<string, string> = {};
    ALL_FIELDS.forEach(k => {
      if ((fields[k] || '') !== (original[k] || '') && (fields[k] || '').trim()) changes[k] = fields[k].trim();
    });
    // Compute full name if any name part changed
    if (changes.first_name || changes.middle_name || changes.last_name) {
      const fn = (changes.first_name || fields.first_name || '').trim();
      const mn = (changes.middle_name || fields.middle_name || '').trim();
      const ln = (changes.last_name || fields.last_name || '').trim();
      changes.name = [fn, mn, ln].filter(Boolean).join(' ');
    }
    return changes;
  };

  const isSuperAdmin = user?.role === 'superadmin';

  const handleSubmit = async () => {
    if (!validate()) return;
    const changes = changedFields();
    if (Object.keys(changes).length === 0) {
      Alert.alert('No Changes', 'Please modify at least one field.');
      return;
    }
    setSubmitting(true);
    try {
      if (isSuperAdmin) {
        // SuperAdmin: save directly without approval
        await api.put(`/users/${user?.employee_id}/profile-direct`, changes);
        setSuccessMsg('Profile updated successfully.');
      } else {
        await api.post('/profile-update-requests', { employee_id: user?.employee_id, employee_name: user?.name || '', changes });
        setSuccessMsg('Your update request has been submitted for review by HR.');
      }
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Submission failed';
      Alert.alert('Error', typeof msg === 'string' ? msg : 'Submission failed');
    } finally { setSubmitting(false); }
  };

  const updateField = (key: string, val: string) => {
    // Email: force lowercase. Everything else: force UPPERCASE
    const normalized = key === 'email' ? val.toLowerCase() : val.toUpperCase();
    setFields(prev => ({ ...prev, [key]: normalized }));
    setErrors(prev => { const n = { ...prev }; delete n[key]; return n; });
  };

  const hasChanges = Object.keys(changedFields()).length > 0;

  if (successMsg) {
    return (
      <SafeAreaView style={s.container}>
        <View style={s.centerWrap}>
          <Text style={s.successTitle}>Request Submitted</Text>
          <Text style={s.successText}>{successMsg}</Text>
          <TouchableOpacity style={s.primaryBtn} onPress={() => router.back()}><Text style={s.primaryBtnText}>Back to Profile</Text></TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  if (pendingRequest) {
    const cancelRequest = async () => {
      try {
        await api.delete(`/profile-update-requests/${pendingRequest.request_id}`);
        setPendingRequest(null);
      } catch (e: any) {
        if (Platform.OS === 'web') window.alert('Failed to cancel request');
        else Alert.alert('Error', 'Failed to cancel request');
      }
    };
    return (
      <SafeAreaView style={s.container}>
        <ScrollView style={s.scroll}>
          <View style={s.header}><BackButton /><Text style={s.title}>Edit Profile</Text></View>
          <View style={s.pendingCard}>
            <Text style={s.pendingTitle}>Pending Review</Text>
            <Text style={s.pendingText}>You already have a profile update waiting for HR approval.</Text>
            {Object.entries(pendingRequest.changes || {}).map(([k, v]) => (
              <View key={k} style={s.changeRow}>
                <Text style={s.changeLabel}>{k.replace(/_/g, ' ')}</Text>
                <Text style={s.changeValue}>{String(v)}</Text>
              </View>
            ))}
            <TouchableOpacity style={s.cancelBtn} onPress={cancelRequest} data-testid="cancel-pending-request-btn">
              <Text style={s.cancelBtnText}>Cancel Request & Re-edit</Text>
            </TouchableOpacity>
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={s.container}>
      <ScrollView style={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}>
          <BackButton />
          <Text style={s.title}>Edit Profile</Text>
          <Text style={s.subtitle}>{isSuperAdmin ? 'Changes will be saved directly' : 'Changes will be sent to HR for approval'}</Text>
        </View>

        <View style={s.card}>
          <Text style={s.sectionLabel}>Name (As Per Passport)</Text>

          <AlphaField label="First Name" value={fields.first_name} error={errors.first_name} onChange={v => updateField('first_name', v)} />
          <AlphaField label="Middle Name" value={fields.middle_name} error={errors.middle_name} onChange={v => updateField('middle_name', v)} />
          <AlphaField label="Last Name" value={fields.last_name} error={errors.last_name} onChange={v => updateField('last_name', v)} />

          <Text style={[s.sectionLabel, { marginTop: 20 }]}>Contact</Text>

          <View style={s.fieldWrap}>
            <Text style={s.label}>Official Email (Company)</Text>
            <TextInput style={[s.input, errors.work_email && s.inputError]} value={fields.work_email || ''} onChangeText={t => updateField('work_email', t)} placeholder="name@nishkajewellery.com" placeholderTextColor={Colors.textDisabled} keyboardType="email-address" autoCapitalize="none" />
            {errors.work_email && <Text style={s.errorText}>{errors.work_email}</Text>}
          </View>

          <View style={s.fieldWrap}>
            <Text style={s.label}>Personal Email</Text>
            <TextInput style={[s.input, errors.personal_email && s.inputError]} value={fields.personal_email || ''} onChangeText={t => updateField('personal_email', t)} placeholder="your.email@example.com" placeholderTextColor={Colors.textDisabled} keyboardType="email-address" autoCapitalize="none" />
            {errors.personal_email && <Text style={s.errorText}>{errors.personal_email}</Text>}
          </View>

          <PhoneField label="Phone Number" value={fields.phone || ''} error={errors.phone} onChange={v => updateField('phone', v)} />
          
          <View style={s.fieldWrap}>
            <Text style={s.label}>Address</Text>
            <TextInput style={[s.input, s.multiline]} value={fields.address || ''} onChangeText={t => updateField('address', t)} placeholder="Your current address" placeholderTextColor={Colors.textDisabled} multiline autoCapitalize="characters" />
          </View>

          <Text style={[s.sectionLabel, { marginTop: 20 }]}>Personal Details</Text>

          <DropdownField label="Nationality" value={fields.nationality || ''} onPress={() => setActiveModal('nationality')} />
          <DropdownField label="Religion" value={fields.religion || ''} onPress={() => setActiveModal('religion')} />
          <DropdownField label="Mother Tongue" value={fields.mother_tongue || ''} onPress={() => setActiveModal('mother_tongue')} />
          <DropdownField label="Date of Birth" value={formatDateDisplay(fields.date_of_birth || '')} onPress={() => setActiveModal('calendar')} icon="*" />

          <DropdownField label="Hobbies" value={fields.hobbies || ''} onPress={() => setActiveModal('hobbies')} />

          <Text style={[s.sectionLabel, { marginTop: 20 }]}>Documents</Text>

          <View style={s.fieldWrap}>
            <Text style={s.label}>Passport Number</Text>
            <TextInput style={s.input} value={fields.passport_number || ''} onChangeText={t => updateField('passport_number', t)} placeholder="Passport Number" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" />
          </View>
          <DropdownField label="Passport Issue Date" value={formatDateDisplay(fields.passport_issue_date || '')} onPress={() => setActiveModal('passport_issue_date')} icon="*" />
          <DropdownField label="Passport Expiry" value={formatDateDisplay(fields.passport_expiry || '')} onPress={() => setActiveModal('passport_expiry')} icon="*" />

          <View style={s.fieldWrap}>
            <Text style={s.label}>Visa Number</Text>
            <TextInput style={s.input} value={fields.visa_number || ''} onChangeText={t => updateField('visa_number', t)} placeholder="Visa Number" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" />
          </View>
          <DropdownField label="Visa Issue Date" value={formatDateDisplay(fields.visa_issue_date || '')} onPress={() => setActiveModal('visa_issue_date')} icon="*" />
          <DropdownField label="Visa Expiry" value={formatDateDisplay(fields.visa_expiry || '')} onPress={() => setActiveModal('visa_expiry')} icon="*" />

          <Text style={[s.sectionLabel, { marginTop: 20 }]}>Emergency Contact</Text>

          <AlphaField label="Contact Name" value={fields.emergency_contact} error={errors.emergency_contact} onChange={v => updateField('emergency_contact', v)} />
          <PhoneField label="Contact Number" value={fields.emergency_phone || ''} error={errors.emergency_phone} onChange={v => updateField('emergency_phone', v)} />

          <TouchableOpacity style={[s.submitBtn, (!hasChanges || submitting) && { opacity: 0.5 }]} onPress={handleSubmit} disabled={!hasChanges || submitting}>
            <Text style={s.submitBtnText}>{submitting ? 'Saving...' : (isSuperAdmin ? 'Save & Publish' : 'Submit for Approval')}</Text>
          </TouchableOpacity>
        </View>
        <View style={{ height: 40 }} />
      </ScrollView>

      <Modal visible={activeModal === 'calendar'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <CalendarPicker label="Date of Birth" value={fields.date_of_birth || ''} onChange={v => updateField('date_of_birth', v)} onClose={() => setActiveModal('')} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'passport_issue_date'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <CalendarPicker label="Passport Issue Date" value={fields.passport_issue_date || ''} onChange={v => updateField('passport_issue_date', v)} onClose={() => setActiveModal('')} startYear={2000} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'passport_expiry'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <CalendarPicker label="Passport Expiry" value={fields.passport_expiry || ''} onChange={v => updateField('passport_expiry', v)} onClose={() => setActiveModal('')} startYear={2000} futureYears={15} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'visa_issue_date'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <CalendarPicker label="Visa Issue Date" value={fields.visa_issue_date || ''} onChange={v => updateField('visa_issue_date', v)} onClose={() => setActiveModal('')} startYear={2000} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'visa_expiry'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <CalendarPicker label="Visa Expiry" value={fields.visa_expiry || ''} onChange={v => updateField('visa_expiry', v)} onClose={() => setActiveModal('')} startYear={2000} futureYears={15} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'nationality'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <SearchableDropdown title="Nationality" data={masterNationalities} value={fields.nationality || ''} onChange={v => updateField('nationality', v)} onClose={() => setActiveModal('')} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'religion'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <SearchableDropdown title="Religion" data={masterReligions} value={fields.religion || ''} onChange={v => updateField('religion', v)} onClose={() => setActiveModal('')} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'mother_tongue'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <SearchableDropdown title="Mother Tongue" data={masterLanguages} value={fields.mother_tongue || ''} onChange={v => updateField('mother_tongue', v)} onClose={() => setActiveModal('')} />
        </View>
      </Modal>

      <Modal visible={activeModal === 'hobbies'} transparent animationType="slide">
        <View style={s.modalOverlay}>
          <MultiSelectDropdown title="Hobbies" data={masterHobbies} value={fields.hobbies || ''} onChange={v => updateField('hobbies', v)} onClose={() => setActiveModal('')} />
        </View>
      </Modal>
    </SafeAreaView>
  );
}

// Reusable field components
function AlphaField({ label, value, error, onChange }: { label: string; value: string; error?: string; onChange: (v: string) => void }) {
  return (
    <View style={s.fieldWrap}>
      <Text style={s.label}>{label}</Text>
      <TextInput style={[s.input, error && s.inputError]} value={value || ''} onChangeText={t => onChange(t.replace(/[^A-Za-z\s.'-]/g, ''))} placeholder={label} placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" />
      {error && <Text style={s.errorText}>{error}</Text>}
    </View>
  );
}

function PhoneField({ label, value, error, onChange }: { label: string; value: string; error?: string; onChange: (v: string) => void }) {
  // Detect current country code from value
  let detectedCC = COUNTRY_CODES[0]; // default UAE
  let digits = (value || '').replace(/[\s-]/g, '');
  for (const cc of COUNTRY_CODES) {
    if (digits.startsWith(cc.code)) {
      detectedCC = cc;
      digits = digits.slice(cc.code.length);
      break;
    }
  }
  const [selectedCC, setSelectedCC] = React.useState(detectedCC);
  const [showCCPicker, setShowCCPicker] = React.useState(false);

  return (
    <View style={s.fieldWrap}>
      <Text style={s.label}>{label}</Text>
      <View style={s.phoneRow}>
        <TouchableOpacity style={s.phonePrefix} onPress={() => setShowCCPicker(!showCCPicker)}>
          <Text style={s.phonePrefixText}>{selectedCC.code} {selectedCC.name} &#9662;</Text>
        </TouchableOpacity>
        <TextInput
          style={[s.input, s.phoneInput, error && s.inputError]}
          value={digits}
          onChangeText={t => { const d = t.replace(/[^0-9]/g, '').substring(0, selectedCC.digits); onChange(selectedCC.code + d); }}
          placeholder={`${selectedCC.digits} digits`}
          placeholderTextColor={Colors.textDisabled}
          keyboardType="number-pad"
          maxLength={selectedCC.digits}
        />
      </View>
      {showCCPicker && (
        <View style={{ backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, marginTop: 4, maxHeight: 200 }}>
          <ScrollView>
            {COUNTRY_CODES.map(cc => (
              <TouchableOpacity key={cc.code} style={{ padding: 10, borderBottomWidth: 1, borderBottomColor: Colors.border }} onPress={() => { setSelectedCC(cc); setShowCCPicker(false); onChange(cc.code + digits.substring(0, cc.digits)); }}>
                <Text style={{ fontSize: 14, color: Colors.textPrimary }}>{cc.code} {cc.name} ({cc.digits} digits)</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}
      {digits.length > 0 && digits.length !== selectedCC.digits && <Text style={s.hintText}>Enter {selectedCC.digits} digits after {selectedCC.code}</Text>}
      {error && <Text style={s.errorText}>{error}</Text>}
    </View>
  );
}

function DropdownField({ label, value, onPress, icon }: { label: string; value: string; onPress: () => void; icon?: string }) {
  return (
    <View style={s.fieldWrap}>
      <Text style={s.label}>{label}</Text>
      <TouchableOpacity style={s.dropdownBtn} onPress={onPress}>
        <Text style={[s.dropdownText, !value && { color: Colors.textDisabled }]}>{value || `Select ${label.toLowerCase()}`}</Text>
        <Text style={s.dropdownArrow}>{icon || 'v'}</Text>
      </TouchableOpacity>
    </View>
  );
}

const calS = StyleSheet.create({
  container: { backgroundColor: Colors.cardBackground, borderRadius: 20, padding: 16, margin: 20, maxWidth: 420, alignSelf: 'center', width: '100%' },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 },
  title: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  closeBtn: { fontSize: 14, color: Colors.primary, fontWeight: '600' },
  navRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  navArrow: { fontSize: 18, color: Colors.primary, fontWeight: '700', paddingHorizontal: 10 },
  monthYearBtn: { fontSize: 15, fontWeight: '600', color: Colors.primary, paddingVertical: 4, paddingHorizontal: 8 },
  monthsRow: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: 4, marginBottom: 10 },
  monthChip: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12, backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border },
  monthChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  monthChipText: { fontSize: 11, color: Colors.textSecondary },
  monthChipTextActive: { color: '#fff', fontWeight: '600' },
  yearGridItem: { flex: 1, minWidth: '22%', margin: 4, paddingVertical: 10, borderRadius: 10, backgroundColor: Colors.background, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  yearGridItemActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  yearGridText: { fontSize: 14, color: Colors.textPrimary },
  yearGridTextActive: { color: '#fff', fontWeight: '700' },
  dayHeaderRow: { flexDirection: 'row', marginBottom: 4 },
  dayHeaderText: { flex: 1, textAlign: 'center', fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  daysGrid: { flexDirection: 'row', flexWrap: 'wrap' },
  dayCell: { width: '14.28%', paddingVertical: 8, alignItems: 'center', justifyContent: 'center', borderRadius: 16 },
  dayCellSelected: { backgroundColor: Colors.primary },
  dayText: { fontSize: 13, color: Colors.textPrimary },
  dayTextSelected: { color: '#fff', fontWeight: '700' },
  confirmBtn: { backgroundColor: Colors.primary, padding: 12, borderRadius: 12, alignItems: 'center', marginTop: 10 },
  confirmBtnText: { color: '#fff', fontSize: 14, fontWeight: '700' },
});

const dropS = StyleSheet.create({
  modal: { backgroundColor: Colors.cardBackground, borderRadius: 20, margin: 20, maxHeight: '80%', padding: 20 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  search: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, fontSize: 15, color: Colors.textPrimary, marginBottom: 8 },
  list: { maxHeight: 300 },
  item: { paddingVertical: 12, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  itemActive: { backgroundColor: Colors.primaryLight },
  itemText: { fontSize: 15, color: Colors.textPrimary },
  itemTextActive: { color: Colors.primary, fontWeight: '600' },
});

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { flex: 1 },
  header: { padding: 20, paddingTop: 12 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  sectionLabel: { fontSize: 14, fontWeight: '700', color: Colors.primary, marginBottom: 8, marginTop: 4 },
  fieldWrap: { marginBottom: 14 },
  label: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, fontSize: 16, color: Colors.textPrimary },
  inputError: { borderColor: '#DC2626' },
  multiline: { minHeight: 70, textAlignVertical: 'top' },
  errorText: { fontSize: 12, color: '#DC2626', marginTop: 4 },
  hintText: { fontSize: 12, color: '#D97706', marginTop: 4 },
  phoneRow: { flexDirection: 'row', alignItems: 'center' },
  phonePrefix: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, marginRight: -1, borderTopRightRadius: 0, borderBottomRightRadius: 0 },
  phonePrefixText: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary },
  phoneInput: { flex: 1, borderTopLeftRadius: 0, borderBottomLeftRadius: 0 },
  dropdownBtn: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 14, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  dropdownText: { fontSize: 16, color: Colors.textPrimary },
  dropdownArrow: { fontSize: 14, color: Colors.textSecondary },
  submitBtn: { backgroundColor: Colors.primary, padding: 16, borderRadius: 12, alignItems: 'center', marginTop: 16 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  centerWrap: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32 },
  successTitle: { fontSize: 22, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 8 },
  successText: { fontSize: 15, color: Colors.textSecondary, textAlign: 'center', marginBottom: 24, lineHeight: 22 },
  primaryBtn: { backgroundColor: Colors.primary, padding: 14, borderRadius: 12, width: '100%', alignItems: 'center' },
  primaryBtnText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  pendingCard: { backgroundColor: '#FEF3C7', margin: 16, padding: 20, borderRadius: 16, borderWidth: 1, borderColor: '#FDE68A' },
  pendingTitle: { fontSize: 18, fontWeight: '700', color: '#92400E', marginBottom: 8 },
  pendingText: { fontSize: 14, color: '#78350F', marginBottom: 12, lineHeight: 20 },
  cancelBtn: { backgroundColor: '#DC2626', paddingVertical: 12, paddingHorizontal: 20, borderRadius: 10, alignItems: 'center', marginTop: 12 },
  cancelBtnText: { color: '#fff', fontSize: 15, fontWeight: '700' },
  changeRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#FDE68A' },
  changeLabel: { fontSize: 13, color: '#92400E', textTransform: 'capitalize', fontWeight: '500' },
  changeValue: { fontSize: 13, color: '#78350F', maxWidth: '60%', textAlign: 'right' },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'center', alignItems: 'center', padding: 20 },
});
