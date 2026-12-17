import React, { useState, useEffect, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TextInput, TouchableOpacity,
  Alert, KeyboardAvoidingView, Platform, ActivityIndicator, Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { userAPI, branchAPI, departmentsAPI } from '../../services/api';
import Colors from '../../constants/Colors';
import * as ImagePicker from 'expo-image-picker';


import { BackButton } from '../../components/BackButton';
import { DateInput } from '../../components/DateInput';

import { TopBar } from '../../components/ui/TopBar';
const TABS = ['Personal', 'Work', 'Address', 'Documents', 'Financial', 'Emergency'];

const COUNTRY_CODES = [
  { code: '+971', name: 'UAE', digits: 9 },
  { code: '+91', name: 'India', digits: 10 },
  { code: '+966', name: 'KSA', digits: 9 },
  { code: '+968', name: 'Oman', digits: 8 },
  { code: '+974', name: 'Qatar', digits: 8 },
  { code: '+973', name: 'Bahrain', digits: 8 },
  { code: '+965', name: 'Kuwait', digits: 8 },
  { code: '+63', name: 'PH', digits: 10 },
  { code: '+92', name: 'Pakistan', digits: 10 },
  { code: '+880', name: 'BD', digits: 10 },
  { code: '+977', name: 'Nepal', digits: 10 },
  { code: '+94', name: 'SL', digits: 9 },
  { code: '+44', name: 'UK', digits: 10 },
  { code: '+1', name: 'US', digits: 10 },
];

const GENDERS = ['MALE', 'FEMALE', 'OTHER'];
const MARITAL = ['SINGLE', 'MARRIED', 'DIVORCED', 'WIDOWED'];
const EMP_TYPES = ['FULL TIME', 'PART TIME', 'CONTRACT', 'INTERN', 'PROBATION'];
const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'];
const PAYMENT_MODES = ['BANK TRANSFER', 'CASH', 'WPS'];
const RELATIONSHIPS = ['FATHER', 'MOTHER', 'SPOUSE', 'BROTHER', 'SISTER', 'SON', 'DAUGHTER', 'FRIEND', 'OTHER'];

// Reusable components
const SectionTitle = ({ title }: { title: string }) => (
  <Text style={styles.sectionTitle}>{title}</Text>
);

const FieldLabel = ({ label, required }: { label: string; required?: boolean }) => (
  <Text style={styles.label}>{label}{required ? ' *' : ''}</Text>
);

const FieldInput = ({ value, onChangeText, placeholder, keyboardType, autoCapitalize, multiline, editable }: any) => (
  <TextInput
    style={[styles.input, multiline && { height: 80, textAlignVertical: 'top' }, editable === false && { backgroundColor: '#F3F4F6' }]}
    value={value}
    onChangeText={onChangeText}
    placeholder={placeholder}
    placeholderTextColor={Colors.textDisabled}
    keyboardType={keyboardType || 'default'}
    autoCapitalize={autoCapitalize || 'sentences'}
    multiline={multiline}
    editable={editable}
  />
);

// Masked DD/MM/YYYY field — stores ISO YYYY-MM-DD (what the backend expects).
const DateField = ({ value, onChange, testID }: any) => (
  <DateInput
    style={styles.input}
    value={value}
    onChangeISO={onChange}
    placeholderTextColor={Colors.textDisabled}
    testID={testID}
  />
);

const ChipSelector = ({ options, selected, onSelect, multi }: { options: string[]; selected: string | string[]; onSelect: (v: string) => void; multi?: boolean }) => (
  <View style={styles.chipRow}>
    {options.map(opt => {
      const isActive = multi ? (selected as string[]).includes(opt) : selected === opt;
      return (
        <TouchableOpacity key={opt} style={[styles.chip, isActive && styles.chipActive]} onPress={() => onSelect(opt)}>
          <Text style={[styles.chipText, isActive && styles.chipTextActive]}>{opt}</Text>
        </TouchableOpacity>
      );
    })}
  </View>
);

const PhoneInput = ({ cc, onCcChange, number, onNumberChange, label, required }: any) => {
  const ccData = COUNTRY_CODES.find(c => c.code === cc) || COUNTRY_CODES[0];
  return (
    <View>
      <FieldLabel label={label} required={required} />
      <View style={styles.phoneRow}>
        <TouchableOpacity style={styles.ccButton} onPress={() => {
          const idx = COUNTRY_CODES.findIndex(c => c.code === cc);
          const next = COUNTRY_CODES[(idx + 1) % COUNTRY_CODES.length];
          onCcChange(next.code);
        }}>
          <Text style={styles.ccButtonText}>{cc} {ccData.name}</Text>
        </TouchableOpacity>
        <TextInput
          style={[styles.input, { flex: 1 }]}
          value={number}
          onChangeText={(t: string) => onNumberChange(t.replace(/[^0-9]/g, ''))}
          placeholder="Digits only"
          placeholderTextColor={Colors.textDisabled}
          keyboardType="phone-pad"
          maxLength={ccData.digits + 2}
        />
      </View>
      {number.length > 0 && number.length !== ccData.digits && (
        <Text style={styles.phoneHint}>{cc} requires {ccData.digits} digits (currently {number.length})</Text>
      )}
      {number.length === ccData.digits && (
        <Text style={[styles.phoneHint, { color: '#4CAF50' }]}>Valid</Text>
      )}
    </View>
  );
};

export default function CreateUser() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [loadingData, setLoadingData] = useState(true);
  const [activeTab, setActiveTab] = useState(0);
  const [branches, setBranches] = useState<any[]>([]);
  const [existingDepartments, setExistingDepartments] = useState<string[]>([]);
  const [allUsers, setAllUsers] = useState<any[]>([]);
  const [masters, setMasters] = useState<any>({});
  const [rolesList, setRolesList] = useState<any[]>([]);
  const [profilePicture, setProfilePicture] = useState<string | null>(null);

  const [form, setForm] = useState({
    // Basic
    employee_id: '', password: '',
    first_name: '', middle_name: '', last_name: '',
    work_email: '', personal_email: '',
    // Phone
    mobile_cc: '+971', mobile_number: '',
    alt_cc: '+971', alternate_phone: '',
    // Personal
    date_of_birth: '', gender: '', nationality: '', religion: '',
    mother_tongue: '', blood_group: '', marital_status: '',
    // Work
    role: 'employee', designation: '', department: '', branch_id: '',
    date_of_joining: '', employment_type: '', grade: '', section: '',
    manager_id: '', director_id: '', hod_id: '',
    reviewer_1: '', reviewer_2: '', reviewer_3: '',
    // Address
    home_street: '', home_area: '', home_city: '', home_state: '',
    home_country: '', home_landmark: '', home_postal_code: '',
    // Documents
    passport_number: '', passport_issue_date: '', passport_expiry: '',
    emirates_id: '', emirates_id_issue_date: '', emirates_id_expiry: '',
    visa_number: '', visa_type: '', visa_issue_date: '', visa_expiry: '',
    labour_id: '', labour_card_expiry: '',
    // Financial
    basic_salary: '', housing_allowance: '', transport_allowance: '',
    food_allowance: '', phone_allowance: '', payment_mode: '',
    bank_name: '', bank_account_number: '', iban: '',
    bank_branch: '', swift_code: '', wps_person_id: '',
    // Insurance
    medical_insurance_number: '', insurance_provider: '', insurance_card_expiry: '',
    // Assets
    company_laptop: '', company_phone: '', locker_number: '',
    uniform_size: '', access_card_number: '',
    // Emergency
    emg_cc: '+971', emergency_contact_name: '',
    emergency_contact_relationship: '', emergency_contact_phone: '',
  });

  const updateForm = useCallback((key: string, val: string) => {
    setForm(prev => ({ ...prev, [key]: val }));
  }, []);

  useEffect(() => { loadData(); }, []);

  const loadData = async () => {
    try {
      const [branchesRes, departmentsRes, allUsersRes] = await Promise.all([
        branchAPI.getAllBranches(),
        departmentsAPI.list(false),
        userAPI.getAllUsers(),
      ]);
      setBranches(branchesRes.data);
      setExistingDepartments((departmentsRes.data || []).map((d: any) => d.name));
      setAllUsers(allUsersRes.data || []);

      // Fetch next employee ID
      try {
        const nextIdRes = await userAPI.getNextEmployeeId();
        if (nextIdRes.data?.next_id) {
          setForm(prev => ({ ...prev, employee_id: String(nextIdRes.data.next_id) }));
        }
      } catch {}

      // Fetch masters
      try {
        const { default: apiInst } = await import('../../services/api');
        const mastersRes = await apiInst.get('/masters');
        setMasters(mastersRes.data || {});
        const rolesRes = await apiInst.get('/roles');
        setRolesList(rolesRes.data || []);
      } catch {}
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoadingData(false);
    }
  };

  const pickImage = async () => {
    try {
      const permissionResult = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permissionResult.granted) { Alert.alert('Permission Required', 'Please allow access to photos.'); return; }
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images, allowsEditing: true, aspect: [1, 1], quality: 0.5, base64: true,
      });
      if (!result.canceled && result.assets[0]) {
        const asset = result.assets[0];
        if (asset.base64 && asset.base64.length > 700000) { Alert.alert('Image Too Large', 'Max 500KB.'); return; }
        setProfilePicture(`data:image/jpeg;base64,${asset.base64}`);
      }
    } catch { Alert.alert('Error', 'Failed to select image'); }
  };

  const generateDobPassword = () => {
    if (!form.date_of_birth) { Alert.alert('No DOB', 'Enter date of birth first'); return; }
    const parts = form.date_of_birth.replace(/[^0-9]/g, '/').split('/').filter(Boolean);
    if (parts.length === 3) {
      const [y, m, d] = parts[0].length === 4 ? [parts[0], parts[1], parts[2]] : [parts[2], parts[1], parts[0]];
      updateForm('password', `${d.padStart(2, '0')}${m.padStart(2, '0')}${y}`);
    }
  };

  const generateRandomPassword = () => {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789!@#';
    let pwd = '';
    for (let i = 0; i < 8; i++) pwd += chars[Math.floor(Math.random() * chars.length)];
    updateForm('password', pwd);
  };

  const autoGenerateEmail = () => {
    if (form.first_name) {
      const email = `${[form.first_name, form.last_name].map((n) => n.toLowerCase().trim()).filter(Boolean).join('.')}@nishkajewellery.com`;
      updateForm('work_email', email);
    }
  };

  const handleCreate = async () => {
    if (!form.employee_id || !form.first_name) {
      Alert.alert('Error', 'Fill required fields: Employee ID, First Name');
      return;
    }
    if (!form.date_of_birth) { Alert.alert('Error', 'Date of birth is required'); return; }
    if (!form.password) { Alert.alert('Error', 'Password is required'); return; }
    if (!form.mobile_number) { Alert.alert('Error', 'Mobile number is required'); return; }

    setLoading(true);
    try {
      const name = [form.first_name, form.middle_name, form.last_name].filter(Boolean).join(' ');
      const payload: any = {
        employee_id: form.employee_id,
        password: form.password,
        first_name: form.first_name.toUpperCase(),
        middle_name: form.middle_name?.toUpperCase() || '',
        last_name: form.last_name.toUpperCase(),
        name: name.toUpperCase(),
        work_email: form.work_email ? form.work_email.toLowerCase() : undefined,
        personal_email: form.personal_email?.toLowerCase() || undefined,
        mobile_number: form.mobile_cc + form.mobile_number,
        alternate_phone: form.alternate_phone ? form.alt_cc + form.alternate_phone : undefined,
        date_of_birth: form.date_of_birth || undefined,
        gender: form.gender || undefined,
        nationality: form.nationality || undefined,
        religion: form.religion || undefined,
        mother_tongue: form.mother_tongue || undefined,
        blood_group: form.blood_group || undefined,
        marital_status: form.marital_status || undefined,
        profile_picture: profilePicture || undefined,
        // Work
        role: form.role,
        designation: form.designation || undefined,
        department: form.department || undefined,
        branch_id: form.branch_id || undefined,
        date_of_joining: form.date_of_joining || undefined,
        employment_type: form.employment_type || undefined,
        grade: form.grade || undefined,
        section: form.section || undefined,
        manager_id: form.manager_id || undefined,
        director_id: form.director_id || undefined,
        hod_id: form.hod_id || undefined,
        reviewer_1: form.reviewer_1 || undefined,
        reviewer_2: form.reviewer_2 || undefined,
        reviewer_3: form.reviewer_3 || undefined,
        // Address
        home_address: (form.home_street || form.home_city) ? {
          street: form.home_street, area: form.home_area, city: form.home_city,
          state: form.home_state, country: form.home_country,
          landmark: form.home_landmark, postal_code: form.home_postal_code,
        } : undefined,
        // Documents
        passport_number: form.passport_number || undefined,
        passport_issue_date: form.passport_issue_date || undefined,
        passport_expiry: form.passport_expiry || undefined,
        emirates_id: form.emirates_id || undefined,
        emirates_id_issue_date: form.emirates_id_issue_date || undefined,
        emirates_id_expiry: form.emirates_id_expiry || undefined,
        visa_number: form.visa_number || undefined,
        visa_type: form.visa_type || undefined,
        visa_issue_date: form.visa_issue_date || undefined,
        visa_expiry: form.visa_expiry || undefined,
        labour_id: form.labour_id || undefined,
        labour_card_expiry: form.labour_card_expiry || undefined,
        // Financial
        basic_salary: form.basic_salary ? parseFloat(form.basic_salary) : undefined,
        housing_allowance: form.housing_allowance ? parseFloat(form.housing_allowance) : undefined,
        transport_allowance: form.transport_allowance ? parseFloat(form.transport_allowance) : undefined,
        food_allowance: form.food_allowance ? parseFloat(form.food_allowance) : undefined,
        phone_allowance: form.phone_allowance ? parseFloat(form.phone_allowance) : undefined,
        payment_mode: form.payment_mode || undefined,
        bank_name: form.bank_name || undefined,
        bank_account_number: form.bank_account_number || undefined,
        iban: form.iban || undefined,
        bank_branch: form.bank_branch || undefined,
        swift_code: form.swift_code || undefined,
        wps_person_id: form.wps_person_id || undefined,
        medical_insurance_number: form.medical_insurance_number || undefined,
        insurance_provider: form.insurance_provider || undefined,
        insurance_card_expiry: form.insurance_card_expiry || undefined,
        // Assets
        company_laptop: form.company_laptop || undefined,
        company_phone: form.company_phone || undefined,
        locker_number: form.locker_number || undefined,
        uniform_size: form.uniform_size || undefined,
        access_card_number: form.access_card_number || undefined,
        // Emergency
        emergency_contact_name: form.emergency_contact_name || undefined,
        emergency_contact_relationship: form.emergency_contact_relationship || undefined,
        emergency_contact_phone: form.emergency_contact_phone ? form.emg_cc + form.emergency_contact_phone : undefined,
      };

      // Remove undefined values
      Object.keys(payload).forEach(k => payload[k] === undefined && delete payload[k]);

      await userAPI.createEmployeeFull(payload);
      Alert.alert('Success', 'Employee created successfully!');
      router.back();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create employee');
    } finally {
      setLoading(false);
    }
  };

  const masterList = (key: string) => ((masters[key] || []) as any[]).map((i: any) => i.value || i.name || i);

  // ===================== TAB RENDERERS =====================

  const renderPersonalTab = () => (
    <View style={styles.tabContent}>
      <SectionTitle title="Basic Personal Information" />

      <FieldLabel label="Employee ID" required />
      <View style={styles.rowFlex}>
        <TextInput style={[styles.input, { flex: 1 }]} value={form.employee_id}
          onChangeText={t => updateForm('employee_id', t.replace(/[^0-9]/g, ''))}
          placeholder="e.g. 170" placeholderTextColor={Colors.textDisabled} keyboardType="number-pad" />
        <TouchableOpacity style={styles.iconBtn} onPress={async () => {
          try { const r = await userAPI.getNextEmployeeId(); updateForm('employee_id', String(r.data?.next_id || '')); } catch {}
        }}>
          <Text style={styles.iconBtnText}>Auto</Text>
        </TouchableOpacity>
      </View>

      <FieldLabel label="Password" required />
      <View style={styles.rowFlex}>
        <TextInput style={[styles.input, { flex: 1 }]} value={form.password}
          onChangeText={t => updateForm('password', t)} placeholder="Enter password"
          placeholderTextColor={Colors.textDisabled} />
        <TouchableOpacity style={[styles.iconBtn, { backgroundColor: '#4CAF50' }]} onPress={generateDobPassword}>
          <Text style={styles.iconBtnText}>DOB</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[styles.iconBtn, { backgroundColor: '#FF9800' }]} onPress={generateRandomPassword}>
          <Text style={styles.iconBtnText}>Rand</Text>
        </TouchableOpacity>
      </View>
      <Text style={styles.hint}>Use DOB (DDMMYYYY) or random password</Text>

      <FieldLabel label="First Name" required />
      <FieldInput value={form.first_name} onChangeText={(t: string) => updateForm('first_name', t.replace(/[^A-Za-z\s.'-]/g, ''))}
        placeholder="First name" autoCapitalize="characters" />

      <FieldLabel label="Middle Name" />
      <FieldInput value={form.middle_name} onChangeText={(t: string) => updateForm('middle_name', t.replace(/[^A-Za-z\s.'-]/g, ''))}
        placeholder="Middle name (optional)" autoCapitalize="characters" />

      <FieldLabel label="Last Name" />
      <FieldInput value={form.last_name} onChangeText={(t: string) => updateForm('last_name', t.replace(/[^A-Za-z\s.'-]/g, ''))}
        placeholder="Last name (leave empty if none)" autoCapitalize="characters" />

      <FieldLabel label="Work Email" required />
      <View style={styles.rowFlex}>
        <TextInput style={[styles.input, { flex: 1 }]} value={form.work_email}
          onChangeText={t => updateForm('work_email', t.toLowerCase())} placeholder="name@nishkajewellery.com"
          placeholderTextColor={Colors.textDisabled} keyboardType="email-address" autoCapitalize="none" />
        <TouchableOpacity style={styles.iconBtn} onPress={autoGenerateEmail}>
          <Text style={styles.iconBtnText}>Auto</Text>
        </TouchableOpacity>
      </View>

      <FieldLabel label="Personal Email" />
      <FieldInput value={form.personal_email} onChangeText={(t: string) => updateForm('personal_email', t.toLowerCase())}
        placeholder="personal@gmail.com" keyboardType="email-address" autoCapitalize="none" />

      <PhoneInput cc={form.mobile_cc} onCcChange={(v: string) => updateForm('mobile_cc', v)}
        number={form.mobile_number} onNumberChange={(v: string) => updateForm('mobile_number', v)}
        label="Mobile Number" required />

      <PhoneInput cc={form.alt_cc} onCcChange={(v: string) => updateForm('alt_cc', v)}
        number={form.alternate_phone} onNumberChange={(v: string) => updateForm('alternate_phone', v)}
        label="Alternate Phone" />

      <FieldLabel label="Date of Birth" />
      <DateField value={form.date_of_birth} onChange={(v: string) => updateForm('date_of_birth', v)} testID="cu-dob" />

      <FieldLabel label="Gender" />
      <ChipSelector options={GENDERS} selected={form.gender} onSelect={v => updateForm('gender', v)} />

      <FieldLabel label="Nationality" />
      {masterList('nationality').length > 0 ? (
        <ChipSelector options={masterList('nationality').slice(0, 15)} selected={form.nationality}
          onSelect={v => updateForm('nationality', v)} />
      ) : (
        <FieldInput value={form.nationality} onChangeText={(t: string) => updateForm('nationality', t.toUpperCase())} placeholder="e.g. INDIAN" />
      )}

      <FieldLabel label="Religion" />
      {masterList('religion').length > 0 ? (
        <ChipSelector options={masterList('religion')} selected={form.religion}
          onSelect={v => updateForm('religion', v)} />
      ) : (
        <FieldInput value={form.religion} onChangeText={(t: string) => updateForm('religion', t.toUpperCase())} placeholder="e.g. HINDU" />
      )}

      <FieldLabel label="Mother Tongue" />
      {masterList('mother_tongue').length > 0 ? (
        <ChipSelector options={masterList('mother_tongue').slice(0, 12)} selected={form.mother_tongue}
          onSelect={v => updateForm('mother_tongue', v)} />
      ) : (
        <FieldInput value={form.mother_tongue} onChangeText={(t: string) => updateForm('mother_tongue', t.toUpperCase())} placeholder="e.g. MALAYALAM" />
      )}

      <FieldLabel label="Blood Group" />
      <ChipSelector options={BLOOD_GROUPS} selected={form.blood_group}
        onSelect={v => updateForm('blood_group', v)} />

      <FieldLabel label="Marital Status" />
      <ChipSelector options={MARITAL} selected={form.marital_status}
        onSelect={v => updateForm('marital_status', v)} />

      {/* Profile Picture */}
      <FieldLabel label="Profile Picture" />
      <View style={styles.profilePictureContainer}>
        {profilePicture ? (
          <View style={styles.profilePreviewContainer}>
            <Image source={{ uri: profilePicture }} style={styles.profilePreview} />
            <TouchableOpacity style={styles.removeImageBtn} onPress={() => setProfilePicture(null)}>
              <Text style={{ fontSize: 20, color: Colors.error }}>X</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <TouchableOpacity style={styles.uploadBtn} onPress={pickImage}>
            <Text style={{ fontSize: 20, color: Colors.primary }}>+</Text>
            <Text style={styles.uploadBtnText}>Upload Photo</Text>
          </TouchableOpacity>
        )}
      </View>
    </View>
  );

  const renderWorkTab = () => {
    const managers = allUsers.filter(u => u.role === 'manager');
    const directors = allUsers.filter(u => u.role === 'director');
    const hods = allUsers.filter(u => u.role === 'hod');
    const roleOptions = rolesList.length > 0 ? rolesList.map((r: any) => r.role_id) :
      (masterList('role').length > 0 ? masterList('role') :
      ['employee', 'manager', 'director', 'hod', 'hr', 'coo', 'md', 'cluster_director', 'zonal_director', 'chairman', 'superadmin']);

    return (
      <View style={styles.tabContent}>
        <SectionTitle title="Employment Details" />

        <FieldLabel label="Role" required />
        <ChipSelector options={roleOptions} selected={form.role}
          onSelect={v => updateForm('role', v)} />

        <FieldLabel label="Designation" />
        {masterList('designation').length > 0 ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 8 }}>
            <ChipSelector options={masterList('designation')} selected={form.designation}
              onSelect={v => updateForm('designation', v)} />
          </ScrollView>
        ) : (
          <FieldInput value={form.designation} onChangeText={(t: string) => updateForm('designation', t.toUpperCase())}
            placeholder="e.g. SENIOR EXECUTIVE-SALES" />
        )}

        <FieldLabel label="Department" required />
        <ChipSelector options={existingDepartments} selected={form.department}
          onSelect={v => updateForm('department', v)} />

        <FieldLabel label="Branch" />
        <ChipSelector options={branches.map(b => b.branch_id || b.name)} selected={form.branch_id}
          onSelect={v => updateForm('branch_id', v)} />

        <FieldLabel label="Date of Joining" />
        <DateField value={form.date_of_joining} onChange={(v: string) => updateForm('date_of_joining', v)} testID="cu-doj" />

        <FieldLabel label="Employment Type" />
        <ChipSelector options={masterList('employment_type').length > 0 ? masterList('employment_type') : EMP_TYPES}
          selected={form.employment_type} onSelect={v => updateForm('employment_type', v)} />

        <FieldLabel label="Grade" />
        {masterList('grade').length > 0 ? (
          <ChipSelector options={masterList('grade')} selected={form.grade}
            onSelect={v => updateForm('grade', v)} />
        ) : (
          <FieldInput value={form.grade} onChangeText={(t: string) => updateForm('grade', t.toUpperCase())} placeholder="Grade" />
        )}

        <FieldLabel label="Section" />
        {masterList('section').length > 0 ? (
          <ChipSelector options={masterList('section')} selected={form.section}
            onSelect={v => updateForm('section', v)} />
        ) : (
          <FieldInput value={form.section} onChangeText={(t: string) => updateForm('section', t.toUpperCase())} placeholder="Section" />
        )}

        <SectionTitle title="Reporting Hierarchy" />

        <FieldLabel label="Manager" />
        <ScrollView style={styles.pickerScroll} nestedScrollEnabled>
          {managers.filter(m => !form.branch_id || m.branch_id === form.branch_id).map(m => (
            <TouchableOpacity key={m.employee_id} style={[styles.pickerItem, form.manager_id === m.employee_id && styles.pickerItemActive]}
              onPress={() => updateForm('manager_id', m.employee_id)}>
              <Text style={[styles.pickerItemText, form.manager_id === m.employee_id && styles.pickerItemTextActive]}>
                {m.name} ({m.employee_id})
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        <FieldLabel label="Director" />
        <ScrollView style={styles.pickerScroll} nestedScrollEnabled>
          {directors.filter(d => !form.branch_id || d.branch_id === form.branch_id).map(d => (
            <TouchableOpacity key={d.employee_id} style={[styles.pickerItem, form.director_id === d.employee_id && styles.pickerItemActive]}
              onPress={() => updateForm('director_id', d.employee_id)}>
              <Text style={[styles.pickerItemText, form.director_id === d.employee_id && styles.pickerItemTextActive]}>
                {d.name} ({d.employee_id})
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        <FieldLabel label="HOD" />
        <ScrollView style={styles.pickerScroll} nestedScrollEnabled>
          {hods.map(h => (
            <TouchableOpacity key={h.employee_id} style={[styles.pickerItem, form.hod_id === h.employee_id && styles.pickerItemActive]}
              onPress={() => updateForm('hod_id', h.employee_id)}>
              <Text style={[styles.pickerItemText, form.hod_id === h.employee_id && styles.pickerItemTextActive]}>
                {h.name} ({h.employee_id})
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>
    );
  };

  const renderAddressTab = () => (
    <View style={styles.tabContent}>
      <SectionTitle title="Home Address" />
      <FieldLabel label="Street" />
      <FieldInput value={form.home_street} onChangeText={(t: string) => updateForm('home_street', t)} placeholder="Street address" />
      <FieldLabel label="Area / Locality" />
      <FieldInput value={form.home_area} onChangeText={(t: string) => updateForm('home_area', t)} placeholder="Area / locality" />
      <View style={styles.rowFlex}>
        <View style={{ flex: 1 }}>
          <FieldLabel label="City" />
          <FieldInput value={form.home_city} onChangeText={(t: string) => updateForm('home_city', t)} placeholder="City" />
        </View>
        <View style={{ flex: 1, marginLeft: 8 }}>
          <FieldLabel label="State / Province" />
          <FieldInput value={form.home_state} onChangeText={(t: string) => updateForm('home_state', t)} placeholder="State" />
        </View>
      </View>
      <FieldLabel label="Country" />
      {masterList('country').length > 0 ? (
        <ChipSelector options={masterList('country').slice(0, 15)} selected={form.home_country}
          onSelect={v => updateForm('home_country', v)} />
      ) : (
        <FieldInput value={form.home_country} onChangeText={(t: string) => updateForm('home_country', t.toUpperCase())} placeholder="Country" />
      )}
      <FieldLabel label="Landmark (Optional)" />
      <FieldInput value={form.home_landmark} onChangeText={(t: string) => updateForm('home_landmark', t)} placeholder="Near..." />
      <FieldLabel label="Postal / ZIP Code" />
      <FieldInput value={form.home_postal_code} onChangeText={(t: string) => updateForm('home_postal_code', t)} placeholder="Postal code" keyboardType="number-pad" />
    </View>
  );

  const renderDocumentsTab = () => (
    <View style={styles.tabContent}>
      <SectionTitle title="Passport" />
      <FieldLabel label="Passport Number" />
      <FieldInput value={form.passport_number} onChangeText={(t: string) => updateForm('passport_number', t.toUpperCase())} placeholder="e.g. AB1234567" autoCapitalize="characters" />
      <View style={styles.rowFlex}>
        <View style={{ flex: 1 }}>
          <FieldLabel label="Issue Date" />
          <DateField value={form.passport_issue_date} onChange={(v: string) => updateForm('passport_issue_date', v)} testID="cu-passport-issue" />
        </View>
        <View style={{ flex: 1, marginLeft: 8 }}>
          <FieldLabel label="Expiry Date" />
          <DateField value={form.passport_expiry} onChange={(v: string) => updateForm('passport_expiry', v)} testID="cu-passport-expiry" />
        </View>
      </View>

      <SectionTitle title="Emirates ID" />
      <FieldLabel label="Emirates ID Number" />
      <FieldInput value={form.emirates_id} onChangeText={(t: string) => updateForm('emirates_id', t)} placeholder="784-XXXX-XXXXXXX-X" />
      <View style={styles.rowFlex}>
        <View style={{ flex: 1 }}>
          <FieldLabel label="Issue Date" />
          <DateField value={form.emirates_id_issue_date} onChange={(v: string) => updateForm('emirates_id_issue_date', v)} testID="cu-eid-issue" />
        </View>
        <View style={{ flex: 1, marginLeft: 8 }}>
          <FieldLabel label="Expiry Date" />
          <DateField value={form.emirates_id_expiry} onChange={(v: string) => updateForm('emirates_id_expiry', v)} testID="cu-eid-expiry" />
        </View>
      </View>

      <SectionTitle title="Visa Details" />
      <FieldLabel label="Visa Number" />
      <FieldInput value={form.visa_number} onChangeText={(t: string) => updateForm('visa_number', t.toUpperCase())} placeholder="Visa number" />
      <FieldLabel label="Visa Type" />
      <ChipSelector options={masterList('visa_type').length > 0 ? masterList('visa_type') : ['EMPLOYMENT', 'VISIT', 'RESIDENCE']}
        selected={form.visa_type} onSelect={v => updateForm('visa_type', v)} />
      <View style={styles.rowFlex}>
        <View style={{ flex: 1 }}>
          <FieldLabel label="Issue Date" />
          <DateField value={form.visa_issue_date} onChange={(v: string) => updateForm('visa_issue_date', v)} testID="cu-visa-issue" />
        </View>
        <View style={{ flex: 1, marginLeft: 8 }}>
          <FieldLabel label="Expiry Date" />
          <DateField value={form.visa_expiry} onChange={(v: string) => updateForm('visa_expiry', v)} testID="cu-visa-expiry" />
        </View>
      </View>

      <SectionTitle title="Labour Card" />
      <FieldLabel label="Labour ID" />
      <FieldInput value={form.labour_id} onChangeText={(t: string) => updateForm('labour_id', t)} placeholder="Labour card number" />
      <FieldLabel label="Labour Card Expiry" />
      <DateField value={form.labour_card_expiry} onChange={(v: string) => updateForm('labour_card_expiry', v)} testID="cu-labour-expiry" />
    </View>
  );

  const renderFinancialTab = () => {
    const gross = (parseFloat(form.basic_salary) || 0) + (parseFloat(form.housing_allowance) || 0) +
      (parseFloat(form.transport_allowance) || 0) + (parseFloat(form.food_allowance) || 0) +
      (parseFloat(form.phone_allowance) || 0);
    return (
      <View style={styles.tabContent}>
        <SectionTitle title="Salary & Compensation" />
        <FieldLabel label="Basic Salary (AED)" />
        <FieldInput value={form.basic_salary} onChangeText={(t: string) => updateForm('basic_salary', t.replace(/[^0-9.]/g, ''))} placeholder="0.00" keyboardType="decimal-pad" />
        <FieldLabel label="Housing Allowance" />
        <FieldInput value={form.housing_allowance} onChangeText={(t: string) => updateForm('housing_allowance', t.replace(/[^0-9.]/g, ''))} placeholder="0.00" keyboardType="decimal-pad" />
        <FieldLabel label="Transport Allowance" />
        <FieldInput value={form.transport_allowance} onChangeText={(t: string) => updateForm('transport_allowance', t.replace(/[^0-9.]/g, ''))} placeholder="0.00" keyboardType="decimal-pad" />
        <FieldLabel label="Food Allowance" />
        <FieldInput value={form.food_allowance} onChangeText={(t: string) => updateForm('food_allowance', t.replace(/[^0-9.]/g, ''))} placeholder="0.00" keyboardType="decimal-pad" />
        <FieldLabel label="Phone Allowance" />
        <FieldInput value={form.phone_allowance} onChangeText={(t: string) => updateForm('phone_allowance', t.replace(/[^0-9.]/g, ''))} placeholder="0.00" keyboardType="decimal-pad" />
        {gross > 0 && (
          <View style={styles.grossBox}>
            <Text style={styles.grossLabel}>Gross Salary:</Text>
            <Text style={styles.grossValue}>AED {gross.toFixed(2)}</Text>
          </View>
        )}
        <FieldLabel label="Payment Mode" />
        <ChipSelector options={masterList('payment_mode').length > 0 ? masterList('payment_mode') : PAYMENT_MODES}
          selected={form.payment_mode} onSelect={v => updateForm('payment_mode', v)} />

        <SectionTitle title="Bank Details" />
        <FieldLabel label="Bank Name" />
        {masterList('bank').length > 0 ? (
          <ChipSelector options={masterList('bank').slice(0, 10)} selected={form.bank_name}
            onSelect={v => updateForm('bank_name', v)} />
        ) : (
          <FieldInput value={form.bank_name} onChangeText={(t: string) => updateForm('bank_name', t.toUpperCase())} placeholder="Bank name" />
        )}
        <FieldLabel label="Account Number" />
        <FieldInput value={form.bank_account_number} onChangeText={(t: string) => updateForm('bank_account_number', t)} placeholder="Account number" keyboardType="number-pad" />
        <FieldLabel label="IBAN" />
        <FieldInput value={form.iban} onChangeText={(t: string) => updateForm('iban', t.toUpperCase())} placeholder="e.g. AE07..." autoCapitalize="characters" />
        <FieldLabel label="Bank Branch" />
        <FieldInput value={form.bank_branch} onChangeText={(t: string) => updateForm('bank_branch', t.toUpperCase())} placeholder="Branch name" />
        <FieldLabel label="SWIFT Code" />
        <FieldInput value={form.swift_code} onChangeText={(t: string) => updateForm('swift_code', t.toUpperCase())} placeholder="SWIFT/BIC code" autoCapitalize="characters" />
        <FieldLabel label="WPS Person ID" />
        <FieldInput value={form.wps_person_id} onChangeText={(t: string) => updateForm('wps_person_id', t)} placeholder="WPS person ID" />

        <SectionTitle title="Insurance" />
        <FieldLabel label="Medical Insurance Number" />
        <FieldInput value={form.medical_insurance_number} onChangeText={(t: string) => updateForm('medical_insurance_number', t)} placeholder="Insurance number" />
        <FieldLabel label="Insurance Provider" />
        <FieldInput value={form.insurance_provider} onChangeText={(t: string) => updateForm('insurance_provider', t.toUpperCase())} placeholder="Provider name" />
        <FieldLabel label="Insurance Card Expiry" />
        <DateField value={form.insurance_card_expiry} onChange={(v: string) => updateForm('insurance_card_expiry', v)} testID="cu-insurance-expiry" />
      </View>
    );
  };

  const renderEmergencyTab = () => (
    <View style={styles.tabContent}>
      <SectionTitle title="Emergency Contact" />
      <FieldLabel label="Contact Name" />
      <FieldInput value={form.emergency_contact_name}
        onChangeText={(t: string) => updateForm('emergency_contact_name', t.replace(/[0-9]/g, '').toUpperCase())}
        placeholder="LETTERS ONLY" autoCapitalize="characters" />
      <FieldLabel label="Relationship" />
      <ChipSelector options={RELATIONSHIPS} selected={form.emergency_contact_relationship}
        onSelect={v => updateForm('emergency_contact_relationship', v)} />
      <PhoneInput cc={form.emg_cc} onCcChange={(v: string) => updateForm('emg_cc', v)}
        number={form.emergency_contact_phone} onNumberChange={(v: string) => updateForm('emergency_contact_phone', v)}
        label="Phone Number" />

      <SectionTitle title="Company Assets" />
      <FieldLabel label="Company Laptop (Serial)" />
      <FieldInput value={form.company_laptop} onChangeText={(t: string) => updateForm('company_laptop', t)} placeholder="Serial number" />
      <FieldLabel label="Company Phone (IMEI)" />
      <FieldInput value={form.company_phone} onChangeText={(t: string) => updateForm('company_phone', t)} placeholder="IMEI number" />
      <FieldLabel label="Locker Number" />
      <FieldInput value={form.locker_number} onChangeText={(t: string) => updateForm('locker_number', t)} placeholder="Locker number" />
      <FieldLabel label="Uniform Size" />
      <ChipSelector options={['XS', 'S', 'M', 'L', 'XL', 'XXL', 'XXXL']} selected={form.uniform_size}
        onSelect={v => updateForm('uniform_size', v)} />
      <FieldLabel label="Access Card Number" />
      <FieldInput value={form.access_card_number} onChangeText={(t: string) => updateForm('access_card_number', t)} placeholder="Access card number" />
    </View>
  );

  const tabRenderers = [renderPersonalTab, renderWorkTab, renderAddressTab, renderDocumentsTab, renderFinancialTab, renderEmergencyTab];

  if (loadingData) {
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
      <TopBar compact title="Add New Employee" />

      {/* Tab Bar */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabBar}>
        {TABS.map((tab, i) => (
          <TouchableOpacity key={tab} style={[styles.tabBtn, activeTab === i && styles.tabBtnActive]}
            onPress={() => setActiveTab(i)}>
            <Text style={[styles.tabBtnText, activeTab === i && styles.tabBtnTextActive]}>{tab}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : 'height'} style={{ flex: 1 }}>
        <ScrollView style={{ flex: 1 }} keyboardShouldPersistTaps="handled">
          {tabRenderers[activeTab]()}

          {/* Create Button */}
          <TouchableOpacity style={[styles.createButton, loading && styles.createButtonDisabled]}
            onPress={handleCreate} disabled={loading}>
            <Text style={styles.createButtonText}>
              {loading ? 'Creating...' : 'Create Employee'}
            </Text>
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  backButton: { padding: 8, paddingHorizontal: 12, borderRadius: 8, backgroundColor: '#FFF', marginRight: 12, shadowColor: '#000', shadowOffset: { width: 0, height: 1 }, shadowOpacity: 0.1, shadowRadius: 2, elevation: 2 },
  headerTitle: { fontSize: 18, fontWeight: 'bold', color: Colors.textPrimary },
  loadingContainer: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  // Tab Bar
  tabBar: { flexGrow: 0, borderBottomWidth: 1, borderBottomColor: Colors.border, paddingHorizontal: 12, backgroundColor: '#FFF' },
  tabBtn: { paddingHorizontal: 16, paddingVertical: 12, marginRight: 4, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabBtnActive: { borderBottomColor: Colors.primary },
  tabBtnText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  tabBtnTextActive: { color: Colors.primary },
  // Tab Content
  tabContent: { paddingHorizontal: 16, paddingTop: 16, paddingBottom: 8 },
  sectionTitle: { fontSize: 16, fontWeight: 'bold', color: Colors.primary, marginTop: 16, marginBottom: 8 },
  label: { fontSize: 13, color: Colors.textSecondary, marginBottom: 4, marginTop: 10, fontWeight: '500' },
  input: { backgroundColor: '#FFF', borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 10, color: Colors.textPrimary, fontSize: 14 },
  hint: { fontSize: 11, color: Colors.textDisabled, marginTop: 2 },
  // Row
  rowFlex: { flexDirection: 'row', alignItems: 'flex-end', gap: 6 },
  iconBtn: { backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 10, borderRadius: 8, justifyContent: 'center', alignItems: 'center' },
  iconBtnText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  // Chips
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 },
  chip: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 20, backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: Colors.border },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12, color: Colors.textPrimary, fontWeight: '500' },
  chipTextActive: { color: '#FFF' },
  // Phone
  phoneRow: { flexDirection: 'row', gap: 6, alignItems: 'center' },
  ccButton: { backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 10, minWidth: 95 },
  ccButtonText: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  phoneHint: { fontSize: 11, color: Colors.primary, marginTop: 2 },
  // Picker
  pickerScroll: { maxHeight: 150, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, backgroundColor: '#FFF' },
  pickerItem: { padding: 10, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  pickerItemActive: { backgroundColor: Colors.primary },
  pickerItemText: { fontSize: 13, color: Colors.textPrimary },
  pickerItemTextActive: { color: '#FFF', fontWeight: '600' },
  // Gross
  grossBox: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: '#E8F5E9', padding: 12, borderRadius: 8, marginTop: 8 },
  grossLabel: { fontSize: 14, fontWeight: '600', color: '#2E7D32' },
  grossValue: { fontSize: 16, fontWeight: 'bold', color: '#2E7D32' },
  // Profile Picture
  profilePictureContainer: { marginTop: 8, marginBottom: 8 },
  profilePreviewContainer: { position: 'relative', alignSelf: 'flex-start' },
  profilePreview: { width: 80, height: 80, borderRadius: 40, borderWidth: 2, borderColor: Colors.primary },
  removeImageBtn: { position: 'absolute', top: -4, right: -4, backgroundColor: '#FFF', borderRadius: 12, width: 24, height: 24, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: Colors.error },
  uploadBtn: { width: 80, height: 80, borderRadius: 40, borderWidth: 2, borderColor: Colors.border, borderStyle: 'dashed', alignItems: 'center', justifyContent: 'center', backgroundColor: '#FFF' },
  uploadBtnText: { color: Colors.primary, fontSize: 10, fontWeight: '600', marginTop: 2 },
  // Create Button
  createButton: { backgroundColor: Colors.primary, marginHorizontal: 16, marginVertical: 20, padding: 16, borderRadius: 12, alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 8 },
  createButtonDisabled: { opacity: 0.6 },
  createButtonText: { color: '#FFF', fontSize: 16, fontWeight: 'bold' },
});
