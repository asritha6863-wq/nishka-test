import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  SafeAreaView,
  Modal,
  TextInput,
  Image,
} from 'react-native';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { canViewFullProfiles } from '../../utils/privacy';
import { MessageComposer } from '../../components/MessageComposer';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SearchableDropdown } from '../../components/SearchableDropdown';
import { SignatureCard } from '../../components/SignatureCard';
import { Platform } from 'react-native';

// Phone country codes with digit limits
const COUNTRY_CODES = [
  { code: '+971', name: 'UAE', digits: 9 },
  { code: '+91', name: 'India', digits: 10 },
  { code: '+966', name: 'Saudi', digits: 9 },
  { code: '+968', name: 'Oman', digits: 8 },
  { code: '+973', name: 'Bahrain', digits: 8 },
  { code: '+974', name: 'Qatar', digits: 8 },
  { code: '+965', name: 'Kuwait', digits: 8 },
  { code: '+44', name: 'UK', digits: 10 },
  { code: '+1', name: 'US/CA', digits: 10 },
  { code: '+63', name: 'Philippines', digits: 10 },
  { code: '+92', name: 'Pakistan', digits: 10 },
  { code: '+880', name: 'Bangladesh', digits: 10 },
  { code: '+977', name: 'Nepal', digits: 10 },
  { code: '+94', name: 'Sri Lanka', digits: 9 },
  { code: '+62', name: 'Indonesia', digits: 12 },
  { code: '+20', name: 'Egypt', digits: 10 },
  { code: '+86', name: 'China', digits: 11 },
  { code: '+962', name: 'Jordan', digits: 9 },
  { code: '+961', name: 'Lebanon', digits: 8 },
];

// Extract country code from full phone number
const extractPhoneParts = (phone: string) => {
  if (!phone) return { countryCode: '+971', number: '' };
  const cleaned = phone.replace(/[\s\-]/g, '');
  // Try longest match first
  const sorted = [...COUNTRY_CODES].sort((a, b) => b.code.length - a.code.length);
  for (const cc of sorted) {
    if (cleaned.startsWith(cc.code)) {
      return { countryCode: cc.code, number: cleaned.slice(cc.code.length) };
    }
  }
  // No match - try to auto-detect based on digit count
  const digitsOnly = cleaned.replace(/[^0-9]/g, '');
  if (digitsOnly.length === 10 && (digitsOnly.startsWith('9') || digitsOnly.startsWith('8') || digitsOnly.startsWith('7') || digitsOnly.startsWith('6'))) {
    return { countryCode: '+91', number: digitsOnly }; // Likely Indian
  }
  if (digitsOnly.length === 9 && digitsOnly.startsWith('5')) {
    return { countryCode: '+971', number: digitsOnly }; // Likely UAE
  }
  return { countryCode: '+971', number: digitsOnly };
};

// Phone input component with country code dropdown
const PhoneInput = ({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) => {
  const parts = extractPhoneParts(value);
  const [selectedCode, setSelectedCode] = React.useState(parts.countryCode);
  const [numberPart, setNumberPart] = React.useState(parts.number);
  const [showDropdown, setShowDropdown] = React.useState(false);

  React.useEffect(() => {
    const p = extractPhoneParts(value);
    setSelectedCode(p.countryCode);
    setNumberPart(p.number);
  }, [value]);

  const selectedCountry = COUNTRY_CODES.find(c => c.code === selectedCode) || COUNTRY_CODES[0];

  const handleNumberChange = (text: string) => {
    const digits = text.replace(/[^0-9]/g, '').substring(0, selectedCountry.digits);
    setNumberPart(digits);
    onChange(selectedCode + digits);
  };

  const handleCodeSelect = (code: string) => {
    setSelectedCode(code);
    const cc = COUNTRY_CODES.find(c => c.code === code) || COUNTRY_CODES[0];
    const trimmed = numberPart.substring(0, cc.digits);
    setNumberPart(trimmed);
    onChange(code + trimmed);
    setShowDropdown(false);
  };

  return (
    <View>
      <Text style={{ fontSize: 14, fontWeight: '600', color: '#333', marginBottom: 6, marginTop: 12 }}>{label}</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity
          onPress={() => setShowDropdown(!showDropdown)}
          style={{ borderWidth: 2, borderColor: '#e2e8f0', borderRadius: 10, padding: 12, backgroundColor: '#f8fafc', flexDirection: 'row', alignItems: 'center', minWidth: 100 }}
          data-testid={`phone-code-${label.toLowerCase().replace(/\s/g, '-')}`}
        >
          <Text style={{ fontSize: 14, color: '#111', fontWeight: '600' }}>{selectedCode}</Text>
          <Ionicons name="chevron-down" size={14} color="#666" style={{ marginLeft: 4 }} />
        </TouchableOpacity>
        <TextInput
          style={{ flex: 1, borderWidth: 2, borderColor: '#e2e8f0', borderRadius: 10, padding: 12, fontSize: 14, color: '#111', backgroundColor: '#fff' }}
          value={numberPart}
          onChangeText={handleNumberChange}
          keyboardType="phone-pad"
          placeholder={`${'X'.repeat(selectedCountry.digits)}`}
          maxLength={selectedCountry.digits}
          data-testid={`phone-number-${label.toLowerCase().replace(/\s/g, '-')}`}
        />
      </View>
      {showDropdown && (
        <View style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff', marginTop: 4, maxHeight: 200, ...Platform.select({ web: { overflowY: 'auto' as any }, default: {} }) }}>
          <ScrollView nestedScrollEnabled style={{ maxHeight: 200 }}>
            {COUNTRY_CODES.map(cc => (
              <TouchableOpacity
                key={cc.code}
                onPress={() => handleCodeSelect(cc.code)}
                style={{ flexDirection: 'row', justifyContent: 'space-between', padding: 12, borderBottomWidth: 1, borderBottomColor: '#f1f5f9', backgroundColor: cc.code === selectedCode ? '#eff6ff' : '#fff' }}
              >
                <Text style={{ fontSize: 14, fontWeight: cc.code === selectedCode ? '700' : '400', color: '#111' }}>{cc.code} {cc.name}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}
    </View>
  );
};

// Date input with popup calendar picker
const DatePickerInput = ({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) => {
  const [showPicker, setShowPicker] = React.useState(false);
  const [selectedYear, setSelectedYear] = React.useState(new Date().getFullYear());
  const [selectedMonth, setSelectedMonth] = React.useState(new Date().getMonth());

  React.useEffect(() => {
    if (value) {
      const match = value.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
      if (match) {
        setSelectedYear(parseInt(match[3]));
        setSelectedMonth(parseInt(match[2]) - 1);
      }
    }
  }, [value]);

  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const getDaysInMonth = (y: number, m: number) => new Date(y, m + 1, 0).getDate();
  const getFirstDayOfMonth = (y: number, m: number) => new Date(y, m, 1).getDay();

  const handleDaySelect = (day: number) => {
    const dd = String(day).padStart(2, '0');
    const mm = String(selectedMonth + 1).padStart(2, '0');
    onChange(`${dd}/${mm}/${selectedYear}`);
    setShowPicker(false);
  };

  const days = getDaysInMonth(selectedYear, selectedMonth);
  const firstDay = getFirstDayOfMonth(selectedYear, selectedMonth);
  const daySlots: (number | null)[] = [];
  for (let i = 0; i < firstDay; i++) daySlots.push(null);
  for (let d = 1; d <= days; d++) daySlots.push(d);

  // Parse current value to highlight
  let currentDay = 0;
  if (value) {
    const m = value.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (m && parseInt(m[3]) === selectedYear && parseInt(m[2]) - 1 === selectedMonth) {
      currentDay = parseInt(m[1]);
    }
  }

  const yearOptions: number[] = [];
  for (let y = 1950; y <= new Date().getFullYear() + 10; y++) yearOptions.push(y);

  return (
    <View>
      <Text style={{ fontSize: 14, fontWeight: '600', color: '#333', marginBottom: 6, marginTop: 12 }}>{label}</Text>
      <TouchableOpacity
        onPress={() => setShowPicker(!showPicker)}
        style={{ borderWidth: 2, borderColor: '#e2e8f0', borderRadius: 10, padding: 12, backgroundColor: '#fff', flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}
        data-testid={`date-picker-${label.toLowerCase().replace(/[\s\/()]/g, '-')}`}
      >
        <Text style={{ fontSize: 14, color: value ? '#111' : '#9ca3af' }}>{value || 'DD/MM/YYYY'}</Text>
        <Ionicons name="calendar-outline" size={18} color="#666" />
      </TouchableOpacity>
      {showPicker && (
        <View style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff', marginTop: 4, padding: 12 }}>
          {/* Year & Month nav */}
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <TouchableOpacity onPress={() => { if (selectedMonth === 0) { setSelectedMonth(11); setSelectedYear(selectedYear - 1); } else setSelectedMonth(selectedMonth - 1); }}>
              <Ionicons name="chevron-back" size={20} color={Colors.primary} />
            </TouchableOpacity>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <TouchableOpacity onPress={() => setSelectedMonth((selectedMonth + 1) % 12)}>
                <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary }}>{months[selectedMonth]}</Text>
              </TouchableOpacity>
              <TextInput
                style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, textAlign: 'center', width: 60, borderBottomWidth: 1, borderBottomColor: '#e2e8f0', padding: 2 }}
                value={String(selectedYear)}
                onChangeText={t => { const y = parseInt(t); if (!isNaN(y)) setSelectedYear(y); }}
                keyboardType="number-pad"
                maxLength={4}
              />
            </View>
            <TouchableOpacity onPress={() => { if (selectedMonth === 11) { setSelectedMonth(0); setSelectedYear(selectedYear + 1); } else setSelectedMonth(selectedMonth + 1); }}>
              <Ionicons name="chevron-forward" size={20} color={Colors.primary} />
            </TouchableOpacity>
          </View>
          {/* Day headers */}
          <View style={{ flexDirection: 'row' }}>
            {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map(d => (
              <Text key={d} style={{ flex: 1, textAlign: 'center', fontSize: 11, fontWeight: '700', color: '#9ca3af', marginBottom: 4 }}>{d}</Text>
            ))}
          </View>
          {/* Day grid */}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {daySlots.map((d, i) => (
              <TouchableOpacity
                key={i}
                onPress={() => d && handleDaySelect(d)}
                disabled={!d}
                style={{ width: `${100 / 7}%`, aspectRatio: 1, justifyContent: 'center', alignItems: 'center', borderRadius: 20, backgroundColor: d === currentDay ? Colors.primary : 'transparent' }}
              >
                {d ? <Text style={{ fontSize: 13, fontWeight: d === currentDay ? '700' : '400', color: d === currentDay ? '#fff' : '#111' }}>{d}</Text> : null}
              </TouchableOpacity>
            ))}
          </View>
          {/* Clear button */}
          <TouchableOpacity onPress={() => { onChange(''); setShowPicker(false); }} style={{ alignSelf: 'center', marginTop: 8, paddingHorizontal: 16, paddingVertical: 6, borderRadius: 6, backgroundColor: '#f1f5f9' }}>
            <Text style={{ fontSize: 12, color: '#666' }}>Clear</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
};

interface UserDetails {
  employee_id: string;
  name: string;
  first_name?: string;
  middle_name?: string;
  last_name?: string;
  email: string;
  work_email?: string;
  mobile_number?: string;
  role: string;
  designation?: string;
  department?: string;
  branch_id?: string;
  date_of_joining?: string;
  date_of_birth?: string;
  gender?: string;
  nationality?: string;
  status?: string;
  // Document info
  passport_number?: string;
  passport_issue_date?: string;
  passport_expiry?: string;
  emirates_id?: string;
  emirates_id_issue_date?: string;
  emirates_id_expiry?: string;
  visa_number?: string;
  visa_issue_date?: string;
  visa_expiry?: string;
  // Salary info
  basic_salary?: number;
  gross_salary?: number;
}

export default function UserDetailPage() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const employeeId = params.employee_id as string;
  const { user, hasPermission } = useAuthStore();
  const [loading, setLoading] = useState(true);
  const [userDetails, setUserDetails] = useState<UserDetails | null>(null);

  const loadUserDetails = useCallback(async () => {
    if (!employeeId) {
      setLoading(false);
      return;
    }
    
    try {
      // Try full profile first, fall back to basic user
      try {
        const response = await api.get(`/employees/${employeeId}/full`);
        setUserDetails(response.data);
      } catch {
        const response = await api.get(`/users/${employeeId}`);
        setUserDetails(response.data);
      }
    } catch (error) {
      console.error('Failed to load user details:', error);
      Alert.alert('Error', 'Failed to load user details');
    } finally {
      setLoading(false);
    }
  }, [employeeId]);

  useEffect(() => {
    loadUserDetails();
  }, [loadUserDetails]);

  // pt.288 — full record only for the profile allow-list (007, JIJI 110, SuperAdmin) or the person themself.
  const fullAccess = canViewFullProfiles(user, employeeId);
  const restricted = !fullAccess || !!(userDetails as any)?.restricted;

  // pt.301 — Name History (Rename Guard log): past official names + when / who changed them
  const [nameHistory, setNameHistory] = useState<any[] | null>(null);
  useEffect(() => {
    if (!employeeId || restricted) { setNameHistory(null); return; }
    let alive = true;
    api.get(`/employees/${employeeId}/rename-history`)
      .then(r => { if (alive) setNameHistory(r.data?.history || []); })
      .catch(() => { if (alive) setNameHistory([]); });
    return () => { alive = false; };
  }, [employeeId, restricted, userDetails?.name]);
  const [msgTo, setMsgTo] = useState<{ employee_id: string; name?: string; designation?: string } | null>(null);
  const canEditUser = fullAccess && (user?.role === 'superadmin' || hasPermission('user_management', 'update') || hasPermission('employees', 'update'));
  
  // Inline edit modal
  const [editVisible, setEditVisible] = useState(false);
  const [editForm, setEditForm] = useState<any>({ name: '', email: '', work_email: '', personal_email: '', role: '', department: '', branch_id: '', designation: '', reviewer_1: '', reviewer_2: '', reviewer_3: '', mobile_number: '', official_mobile: '', personal_mobile: '', date_of_birth: '', gender: '', nationality: '', blood_group: '', address: '', emergency_contact_name: '', emergency_contact_number: '', passport_number: '', passport_expiry: '', passport_issue_date: '', visa_number: '', visa_expiry: '', visa_issue_date: '', emirates_id: '', emirates_id_expiry: '', emirates_id_issue_date: '', date_of_joining: '' });
  const [departments, setDepartments] = useState<string[]>([]);
  const [branches, setBranches] = useState<{branch_id: string; name: string}[]>([]);
  const [allUsers, setAllUsers] = useState<{employee_id: string; name: string; role: string}[]>([]);
  const [mastersData, setMastersData] = useState<Record<string, string[]>>({});
  const [saving, setSaving] = useState(false);

  const openEdit = async () => {
    if (!userDetails) return;
    const u = userDetails as any;
    setEditForm({
      name: u.name || '', email: u.email || '', work_email: u.work_email || '', personal_email: u.personal_email || '', role: (u.role || 'employee').toLowerCase(),
      department: u.department || '', branch_id: u.branch_id || '',
      designation: u.designation || '',
      reviewer_1: u.reviewer_1 || '', reviewer_2: u.reviewer_2 || '', reviewer_3: u.reviewer_3 || '',
      mobile_number: u.mobile_number || '', official_mobile: u.official_mobile || '', personal_mobile: u.personal_mobile || '', date_of_birth: isoToDDMMYYYY(u.date_of_birth),
      gender: u.gender || '', nationality: u.nationality || '',
      blood_group: u.blood_group || '', address: u.address || '',
      emergency_contact_name: u.emergency_contact_name || '',
      emergency_contact_number: u.emergency_contact_number || '',
      passport_number: u.passport_number || '', passport_expiry: isoToDDMMYYYY(u.passport_expiry),
      passport_issue_date: isoToDDMMYYYY(u.passport_issue_date),
      visa_number: u.visa_number || '', visa_expiry: isoToDDMMYYYY(u.visa_expiry),
      visa_issue_date: isoToDDMMYYYY(u.visa_issue_date),
      emirates_id: u.emirates_id || '', emirates_id_expiry: isoToDDMMYYYY(u.emirates_id_expiry),
      emirates_id_issue_date: isoToDDMMYYYY(u.emirates_id_issue_date),
      date_of_joining: isoToDDMMYYYY(u.date_of_joining),
      assigned_branches: u.assigned_branches || [],
    });
    try {
      const [dRes, bRes, uRes, mastersRes] = await Promise.all([api.get('/departments'), api.get('/branches'), api.get('/users'), api.get('/masters')]);
      setDepartments((dRes.data || []).map((d: any) => d.name));
      setBranches(bRes.data || []);
      setAllUsers((uRes.data || []).map((u: any) => ({ employee_id: u.employee_id, name: u.name, role: u.role })));
      // Parse masters data
      const masters = mastersRes.data || {};
      const parsed: Record<string, string[]> = {};
      for (const [key, items] of Object.entries(masters)) {
        if (Array.isArray(items)) {
          parsed[key] = (items as any[]).map((x: any) => x.value || '').filter(Boolean).sort();
        }
      }
      setMastersData(parsed);
    } catch (e) { console.error(e); }
    setEditVisible(true);
  };

  const saveEdit = async () => {
    setSaving(true);
    try {
      // Convert DD/MM/YYYY dates to ISO before sending
      const dateFields = ['date_of_birth', 'date_of_joining', 'passport_expiry', 'passport_issue_date', 'visa_expiry', 'visa_issue_date', 'emirates_id_expiry', 'emirates_id_issue_date'];
      const payload = { ...editForm };
      for (const field of dateFields) {
        if (payload[field]) {
          payload[field] = ddmmyyyyToISO(payload[field]);
        }
      }
      await api.put(`/users/${employeeId}`, payload);
      Alert.alert('Success', 'Profile updated');
      setEditVisible(false);
      loadUserDetails();
    } catch (e: any) {
      Alert.alert('Error', e.response?.data?.detail || 'Update failed');
    }
    setSaving(false);
  };

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return '-';
    try {
      const date = new Date(dateStr);
      if (isNaN(date.getTime())) return dateStr;
      const day = date.getDate().toString().padStart(2, '0');
      const month = (date.getMonth() + 1).toString().padStart(2, '0');
      const year = date.getFullYear();
      return `${day}/${month}/${year}`;
    } catch {
      return dateStr;
    }
  };

  // Convert ISO date string to DD/MM/YYYY for form display
  const isoToDDMMYYYY = (dateStr?: string) => {
    if (!dateStr) return '';
    try {
      const date = new Date(dateStr);
      if (isNaN(date.getTime())) return dateStr;
      const day = date.getDate().toString().padStart(2, '0');
      const month = (date.getMonth() + 1).toString().padStart(2, '0');
      const year = date.getFullYear();
      if (year < 1900) return '';
      return `${day}/${month}/${year}`;
    } catch {
      return dateStr;
    }
  };

  // Convert DD/MM/YYYY to ISO format for API submission
  const ddmmyyyyToISO = (dateStr?: string) => {
    if (!dateStr || dateStr.trim() === '') return '';
    const match = dateStr.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (match) {
      const [, day, month, year] = match;
      return `${year}-${month.padStart(2, '0')}-${day.padStart(2, '0')}`;
    }
    return dateStr; // Return as-is if already ISO or unrecognized
  };

  const getExpiryStatus = (dateStr?: string) => {
    if (!dateStr) return null;
    try {
      const expiry = new Date(dateStr);
      const today = new Date();
      const daysUntil = Math.ceil((expiry.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
      if (daysUntil < 0) return { status: 'expired', color: Colors.error, text: 'Expired' };
      if (daysUntil <= 30) return { status: 'critical', color: Colors.error, text: `${daysUntil} days` };
      if (daysUntil <= 60) return { status: 'warning', color: Colors.warning, text: `${daysUntil} days` };
      return { status: 'ok', color: Colors.success, text: `${daysUntil} days` };
    } catch {
      return null;
    }
  };

  const renderSection = (title: string, icon: string, children: React.ReactNode) => (
    <View style={styles.section}>
      <View style={styles.sectionHeader}>
        <Ionicons name={icon as any} size={20} color={Colors.primary} />
        <Text style={styles.sectionTitle}>{title}</Text>
      </View>
      {children}
    </View>
  );

  const renderField = (label: string, value?: string | number, badge?: { color: string; text: string }) => (
    <View style={styles.field}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <View style={styles.fieldValueRow}>
        <Text style={styles.fieldValue}>{value || '-'}</Text>
        {badge && (
          <View style={[styles.badge, { backgroundColor: badge.color + '20' }]}>
            <Text style={[styles.badgeText, { color: badge.color }]}>{badge.text}</Text>
          </View>
        )}
      </View>
    </View>
  );

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 50 }} />
      </SafeAreaView>
    );
  }

  if (!userDetails) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>User Not Found</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.emptyState}>
          <Ionicons name="person-outline" size={64} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>User not found</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Employee Profile</Text>
        {canEditUser && (
          <TouchableOpacity 
            onPress={openEdit}
            style={styles.editButton}
            testID="edit-profile-btn"
            data-testid="edit-profile-btn"
          >
            <Ionicons name="create-outline" size={24} color={Colors.primary} />
          </TouchableOpacity>
        )}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Profile Card */}
        <View style={styles.profileCard}>
          <View style={[styles.avatar, { overflow: 'hidden' }]} testID="user-detail-avatar">
            {(userDetails as any).profile_picture ? (
              <Image source={{ uri: (userDetails as any).profile_picture }} style={{ width: '100%', height: '100%' }} testID="user-detail-photo" />
            ) : (
              <Text style={styles.avatarText}>
                {(userDetails.first_name || userDetails.name || '?')[0].toUpperCase()}
                {(userDetails.last_name || '')[0]?.toUpperCase() || ''}
              </Text>
            )}
          </View>
          <Text style={styles.profileName}>{userDetails.name}</Text>
          <Text style={styles.profileRole}>{userDetails.designation || userDetails.role}</Text>
          <Text style={styles.profileId} testID="user-detail-employee-id">Employee ID {userDetails.employee_id}</Text>
          <View style={[styles.statusBadge, { 
            backgroundColor: userDetails.status === 'active' ? Colors.success + '20' : Colors.error + '20' 
          }]}>
            <Text style={[styles.statusText, { 
              color: userDetails.status === 'active' ? Colors.success : Colors.error 
            }]}>
              {userDetails.status || 'Active'}
            </Text>
          </View>
        </View>

        {/* Personal Information — private to HR / owner allow-list */}
        {restricted ? (
          <View style={styles.section} testID="profile-restricted-note" data-testid="profile-restricted-note">
            <View style={styles.sectionHeader}>
              <Ionicons name="lock-closed-outline" size={20} color={Colors.primary} />
              <Text style={styles.sectionTitle}>Private details</Text>
            </View>
            <Text style={{ fontSize: 13, color: '#6B7280', lineHeight: 19 }}>
              Contact numbers, e-mail, date of birth, blood group and documents are visible to HR only.
            </Text>
            {user?.employee_id !== employeeId && (
              <TouchableOpacity onPress={() => setMsgTo({ employee_id: String(employeeId), name: userDetails.name, designation: userDetails.designation })}
                style={{ marginTop: 12, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, paddingHorizontal: 16, paddingVertical: 9, borderRadius: 999 }}
                testID="profile-message-btn" data-testid="profile-message-btn">
                <Ionicons name="chatbubble-ellipses-outline" size={15} color="#fff" />
                <Text style={{ color: '#fff', fontWeight: '700', fontSize: 13 }}>Message on Nishka</Text>
              </TouchableOpacity>
            )}
          </View>
        ) : renderSection('Personal Information', 'person-outline', (
          <>
            {renderField('Full Name', userDetails.name)}
            {renderField('Official Email', userDetails.work_email || userDetails.email)}
            {renderField('Personal Email', (userDetails as any).personal_email)}
            {renderField('Official Mobile', (userDetails as any).official_mobile)}
            {renderField('Personal Mobile', (userDetails as any).personal_mobile)}
            {renderField('Date of Birth', formatDate(userDetails.date_of_birth))}
            {renderField('Gender', userDetails.gender)}
            {renderField('Nationality', userDetails.nationality)}
            {renderField('Blood Group', (userDetails as any).blood_group)}
            {renderField('Address', (userDetails as any).address)}
          </>
        ))}

        {/* Employment Information */}
        {renderSection('Employment Details', 'briefcase-outline', (
          <>
            {renderField('Employee ID', userDetails.employee_id)}
            {renderField('Role', userDetails.role)}
            {renderField('Designation', userDetails.designation)}
            {renderField('Department', userDetails.department)}
            {renderField('Branch', userDetails.branch_id)}
            {renderField('Joining Date', formatDate(userDetails.date_of_joining))}
          </>
        ))}

        {/* Document Information — private */}
        {!restricted && (
          <View style={styles.section} testID="user-detail-signature">
            <Text style={styles.sectionTitle}>Signature (purchase orders)</Text>
            <SignatureCard employeeId={String(employeeId)} canEdit={false} />
          </View>
        )}
        {!restricted && renderSection('Documents', 'document-outline', (
          <>
            {renderField('Passport Number', userDetails.passport_number)}
            {renderField('Passport Issue Date', formatDate(userDetails.passport_issue_date))}
            {renderField('Passport Expiry', formatDate(userDetails.passport_expiry), 
              getExpiryStatus(userDetails.passport_expiry) || undefined)}
            {renderField('Emirates ID', userDetails.emirates_id)}
            {renderField('Emirates ID Issue Date', formatDate(userDetails.emirates_id_issue_date))}
            {renderField('Emirates ID Expiry', formatDate(userDetails.emirates_id_expiry),
              getExpiryStatus(userDetails.emirates_id_expiry) || undefined)}
            {renderField('Visa Number', userDetails.visa_number)}
            {renderField('Visa Issue Date', formatDate(userDetails.visa_issue_date))}
            {renderField('Visa Expiry', formatDate(userDetails.visa_expiry),
              getExpiryStatus(userDetails.visa_expiry) || undefined)}
          </>
        ))}

        {/* pt.301 — Name History (Rename Guard) */}
        {!restricted && nameHistory !== null && renderSection('Name History', 'time-outline', (
          <View testID="emp-name-history" {...({ dataSet: { testid: 'emp-name-history' } } as any)}>
            {nameHistory.length === 0 ? (
              <Text style={{ fontSize: 13, color: Colors.textSecondary, paddingVertical: 6 }}>
                No name changes recorded — <Text style={{ fontWeight: '700', color: Colors.textPrimary }}>{userDetails.name}</Text> since {formatDate((userDetails as any).created_at) || 'creation'}.
              </Text>
            ) : nameHistory.map((h: any, i: number) => (
              <View key={i} testID={`emp-name-history-row-${i}`} style={{ paddingVertical: 8, borderBottomWidth: i < nameHistory.length - 1 ? 1 : 0, borderBottomColor: '#F3F4F6' }}>
                <Text style={{ fontSize: 14, color: Colors.textPrimary }}>
                  <Text style={{ textDecorationLine: 'line-through', color: '#9CA3AF' }}>{h.old_name}</Text>
                  {'  →  '}
                  <Text style={{ fontWeight: '700' }}>{h.new_name}</Text>
                </Text>
                <Text style={{ fontSize: 12, color: Colors.textSecondary, marginTop: 2 }}>
                  {h.at ? formatDate(String(h.at).slice(0, 10)) : '—'}
                  {h.source === 'inferred' ? ' · recorded from Salesperson Linking snapshot' : ` · by ${h.by_name || h.by || 'system'}`}
                  {h.alias_pinned ? ' · old spelling kept as alias' : ''}
                  {h.linked_bills ? ` · ${Number(h.linked_bills).toLocaleString()} bills stayed linked` : ''}
                  {h.target_months && h.target_months.length ? ` · targets for ${h.target_months.length} month(s) kept` : ''}
                </Text>
              </View>
            ))}
          </View>
        ))}

        {/* Salary Information - Only for HR */}
        {canEditUser && (userDetails.basic_salary || userDetails.gross_salary) && 
          renderSection('Salary Information', 'cash-outline', (
            <>
              {renderField('Basic Salary', userDetails.basic_salary ? `${userDetails.basic_salary.toLocaleString()} AED` : '-')}
              {renderField('Gross Salary', userDetails.gross_salary ? `${userDetails.gross_salary.toLocaleString()} AED` : '-')}
            </>
          ))
        }

        <View style={{ height: 40 }} />
      </ScrollView>

      <MessageComposer to={msgTo} onClose={() => setMsgTo(null)} />

      {/* Inline Edit Modal */}
      <Modal visible={editVisible} transparent animationType="slide">
        <View style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' }}>
          <View style={{ backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, maxHeight: '85%' }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 }}>
              <Text style={{ fontSize: 18, fontWeight: '700', color: '#111' }}>Edit Profile</Text>
              <TouchableOpacity onPress={() => setEditVisible(false)}>
                <Ionicons name="close" size={24} color="#333" />
              </TouchableOpacity>
            </View>
            <ScrollView style={{ paddingHorizontal: 20 }} contentContainerStyle={{ paddingBottom: 30 }}>
              {/* Basic Info */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 12, marginBottom: 4 }}>Basic Information</Text>
              <Text style={styles.editLabel}>Full Name</Text>
              <TextInput style={styles.editInput} value={editForm.name} onChangeText={v => setEditForm({...editForm, name: v.replace(/[^A-Za-z\s.'-]/g, '').toUpperCase()})} autoCapitalize="characters" />
              <Text style={styles.editLabel}>Official Email (Company)</Text>
              <TextInput style={styles.editInput} value={editForm.work_email} onChangeText={v => setEditForm({...editForm, work_email: v})} keyboardType="email-address" autoCapitalize="none" />
              {editForm.work_email.length > 0 && !editForm.work_email.includes('@') && (
                <Text style={{fontSize: 11, color: '#D97706', marginBottom: 4}}>Email must contain @</Text>
              )}
              <Text style={styles.editLabel}>Personal Email</Text>
              <TextInput style={styles.editInput} value={editForm.personal_email} onChangeText={v => setEditForm({...editForm, personal_email: v})} keyboardType="email-address" autoCapitalize="none" />
              {editForm.personal_email.length > 0 && !editForm.personal_email.includes('@') && (
                <Text style={{fontSize: 11, color: '#D97706', marginBottom: 4}}>Email must contain @</Text>
              )}
              <SearchableDropdown label="Designation" options={(mastersData.designation || []).map(d => ({label: d, value: d}))} selectedValue={editForm.designation} onSelect={v => setEditForm({...editForm, designation: v})} placeholder="-- Select Designation --" testID="edit-designation" />
              <PhoneInput label="Official Mobile (Company)" value={editForm.official_mobile} onChange={v => setEditForm({...editForm, official_mobile: v})} />
              <PhoneInput label="Personal Mobile" value={editForm.personal_mobile} onChange={v => setEditForm({...editForm, personal_mobile: v})} />
              <Text style={{ fontSize: 11, color: '#8a6d3b', marginBottom: 6 }}>WhatsApp login codes go to the Official Mobile first, then Personal if none is set.</Text>

              {/* Personal Details */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 20, marginBottom: 4 }}>Personal Details</Text>
              <DatePickerInput label="Date of Birth" value={editForm.date_of_birth} onChange={v => setEditForm({...editForm, date_of_birth: v})} />
              <Text style={styles.editLabel}>Gender</Text>
              <SearchableDropdown label="" options={[{label:'Male',value:'male'},{label:'Female',value:'female'}]} selectedValue={editForm.gender} onSelect={v => setEditForm({...editForm, gender: v})} testID="edit-gender" />
              <SearchableDropdown label="Nationality" options={(mastersData.nationality || []).map(n => ({label: n, value: n}))} selectedValue={editForm.nationality} onSelect={v => setEditForm({...editForm, nationality: v})} placeholder="-- Select Nationality --" testID="edit-nationality" />
              <Text style={styles.editLabel}>Blood Group</Text>
              <SearchableDropdown label="" options={['A+','A-','B+','B-','AB+','AB-','O+','O-'].map(b=>({label:b,value:b}))} selectedValue={editForm.blood_group} onSelect={v => setEditForm({...editForm, blood_group: v})} placeholder="-- Select --" testID="edit-blood" />
              <Text style={styles.editLabel}>Address</Text>
              <TextInput style={[styles.editInput, {minHeight: 60}]} value={editForm.address} onChangeText={v => setEditForm({...editForm, address: v.toUpperCase()})} placeholder="Full address" multiline autoCapitalize="characters" />

              {/* Emergency Contact */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 20, marginBottom: 4 }}>Emergency Contact</Text>
              <Text style={styles.editLabel}>Contact Name</Text>
              <TextInput style={styles.editInput} value={editForm.emergency_contact_name} onChangeText={v => setEditForm({...editForm, emergency_contact_name: v.replace(/[^A-Za-z\s.'-]/g, '').toUpperCase()})} autoCapitalize="characters" />
              <PhoneInput label="Contact Number" value={editForm.emergency_contact_number} onChange={v => setEditForm({...editForm, emergency_contact_number: v})} />

              {/* Employment */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 20, marginBottom: 4 }}>Employment</Text>
              <SearchableDropdown label="Role" options={['employee','manager','hod','director','cluster_director','zonal_director','hr','coo','md','chairman','superadmin'].map(r => ({label: r.toUpperCase().replace(/_/g, ' '), value: r}))} selectedValue={editForm.role} onSelect={v => setEditForm({...editForm, role: v})} testID="edit-role" />
              <SearchableDropdown label="Department" options={departments.map(d => ({label: d, value: d}))} selectedValue={editForm.department} onSelect={v => setEditForm({...editForm, department: v})} placeholder="-- Select --" testID="edit-dept" />
              <SearchableDropdown label="Branch / Location" options={branches.map(b => ({label: b.name, value: b.branch_id}))} selectedValue={editForm.branch_id} onSelect={v => setEditForm({...editForm, branch_id: v})} placeholder="-- Select --" testID="edit-branch" />
              <DatePickerInput label="Date of Joining" value={editForm.date_of_joining} onChange={v => setEditForm({...editForm, date_of_joining: v})} />

              {/* Assigned Branches - for Director, Zonal, Cluster roles */}
              {['director', 'cluster_director', 'zonal_director'].includes(editForm.role) && (
                <View style={{ marginTop: 12 }}>
                  <Text style={{ fontSize: 13, fontWeight: '700', color: Colors.primary, marginBottom: 6 }}>Assigned Branches</Text>
                  <Text style={{ fontSize: 11, color: '#888', marginBottom: 8 }}>Select branches this person manages</Text>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                    {branches.map(b => {
                      const brId = b.branch_id || b.name;
                      const curr = editForm.assigned_branches || [];
                      const isSel = curr.includes(brId);
                      return (
                        <TouchableOpacity
                          key={brId}
                          data-testid={`edit-assign-branch-${brId}`}
                          style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 20, borderWidth: 1, borderColor: Colors.primary, backgroundColor: isSel ? Colors.primary : Colors.cardBackground }}
                          onPress={() => {
                            const updated = isSel ? curr.filter((x: string) => x !== brId) : [...curr, brId];
                            setEditForm({...editForm, assigned_branches: updated});
                          }}
                        >
                          <Ionicons name={isSel ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={isSel ? '#fff' : Colors.primary} />
                          <Text style={{ fontSize: 13, fontWeight: '600', color: isSel ? '#fff' : Colors.primary }}>{brId}</Text>
                        </TouchableOpacity>
                      );
                    })}
                  </View>
                </View>
              )}

              {/* Documents */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 20, marginBottom: 4 }}>Documents</Text>
              <Text style={styles.editLabel}>Passport Number</Text>
              <TextInput style={styles.editInput} value={editForm.passport_number} onChangeText={v => setEditForm({...editForm, passport_number: v.toUpperCase()})} autoCapitalize="characters" />
              <DatePickerInput label="Passport Issue Date" value={editForm.passport_issue_date} onChange={v => setEditForm({...editForm, passport_issue_date: v})} />
              <DatePickerInput label="Passport Expiry" value={editForm.passport_expiry} onChange={v => setEditForm({...editForm, passport_expiry: v})} />
              <Text style={styles.editLabel}>Visa Number</Text>
              <TextInput style={styles.editInput} value={editForm.visa_number} onChangeText={v => setEditForm({...editForm, visa_number: v.toUpperCase()})} autoCapitalize="characters" />
              <DatePickerInput label="Visa Issue Date" value={editForm.visa_issue_date} onChange={v => setEditForm({...editForm, visa_issue_date: v})} />
              <DatePickerInput label="Visa Expiry" value={editForm.visa_expiry} onChange={v => setEditForm({...editForm, visa_expiry: v})} />
              <Text style={styles.editLabel}>Emirates ID</Text>
              <TextInput style={styles.editInput} value={editForm.emirates_id} onChangeText={v => setEditForm({...editForm, emirates_id: v})} />
              <DatePickerInput label="Emirates ID Issue Date" value={editForm.emirates_id_issue_date} onChange={v => setEditForm({...editForm, emirates_id_issue_date: v})} />
              <DatePickerInput label="Emirates ID Expiry" value={editForm.emirates_id_expiry} onChange={v => setEditForm({...editForm, emirates_id_expiry: v})} />

              {/* Reviewers */}
              <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, marginTop: 20, marginBottom: 4 }}>Reviewers / Authority</Text>
              <SearchableDropdown label="Reviewer 1" options={allUsers.filter(u => u.employee_id !== employeeId && u.role !== 'employee').map(u => ({label: `${u.employee_id} - ${u.name} (${u.role})`, value: u.employee_id}))} selectedValue={editForm.reviewer_1} onSelect={v => setEditForm({...editForm, reviewer_1: v})} placeholder="-- None --" testID="edit-rev1" />
              <SearchableDropdown label="Reviewer 2" options={allUsers.filter(u => u.employee_id !== employeeId && u.employee_id !== editForm.reviewer_1 && u.role !== 'employee').map(u => ({label: `${u.employee_id} - ${u.name} (${u.role})`, value: u.employee_id}))} selectedValue={editForm.reviewer_2} onSelect={v => setEditForm({...editForm, reviewer_2: v})} placeholder="-- None --" testID="edit-rev2" />
              <SearchableDropdown label="Reviewer 3" options={allUsers.filter(u => u.employee_id !== employeeId && u.employee_id !== editForm.reviewer_1 && u.employee_id !== editForm.reviewer_2 && u.role !== 'employee').map(u => ({label: `${u.employee_id} - ${u.name} (${u.role})`, value: u.employee_id}))} selectedValue={editForm.reviewer_3} onSelect={v => setEditForm({...editForm, reviewer_3: v})} placeholder="-- None --" testID="edit-rev3" />
            </ScrollView>
            <View style={{ flexDirection: 'row', gap: 12, paddingHorizontal: 20, paddingBottom: 20, paddingTop: 8 }}>
              <TouchableOpacity onPress={() => setEditVisible(false)} style={{ flex: 1, paddingVertical: 14, borderRadius: 12, borderWidth: 2, borderColor: '#e2e8f0', alignItems: 'center' }}>
                <Text style={{ fontSize: 15, fontWeight: '600', color: '#666' }}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={saveEdit} disabled={saving} style={{ flex: 1, paddingVertical: 14, borderRadius: 12, backgroundColor: Colors.primary, alignItems: 'center' }}>
                <Text style={{ fontSize: 15, fontWeight: '600', color: '#fff' }}>{saving ? 'Saving...' : 'Save Changes'}</Text>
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
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  editButton: {
    padding: 8,
  },
  editLabel: {
    fontSize: 14, fontWeight: '600', color: '#333', marginBottom: 6, marginTop: 12,
  },
  editInput: {
    borderWidth: 2, borderColor: '#e2e8f0', borderRadius: 10, padding: 12,
    fontSize: 14, color: '#111', backgroundColor: '#fff',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  profileCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  avatar: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  avatarText: {
    fontSize: 28,
    fontWeight: '700',
    color: '#fff',
  },
  profileName: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  profileRole: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  profileId: {
    fontSize: 13,
    color: Colors.textDisabled,
    marginBottom: 12,
  },
  statusBadge: {
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  section: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 16,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  field: {
    marginBottom: 12,
  },
  fieldLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  fieldValueRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  fieldValue: {
    fontSize: 15,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '600',
  },
  emptyState: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
  },
});
