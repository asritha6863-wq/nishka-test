import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Platform,
  Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Picker } from '@react-native-picker/picker';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

// Form sections
const FORM_SECTIONS = [
  { key: 'personal', label: 'Personal', icon: 'person-outline' },
  { key: 'address', label: 'Address', icon: 'location-outline' },
  { key: 'documents', label: 'Documents', icon: 'document-text-outline' },
  { key: 'employment', label: 'Employment', icon: 'briefcase-outline' },
  { key: 'salary', label: 'Salary', icon: 'cash-outline' },
  { key: 'bank', label: 'Bank', icon: 'card-outline' },
  { key: 'emergency', label: 'Emergency', icon: 'call-outline' },
  { key: 'other', label: 'Other', icon: 'ellipsis-horizontal-outline' },
];

// Dropdown options
const GENDER_OPTIONS = ['Male', 'Female', 'Other'];
const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'];
const MARITAL_STATUS = ['Single', 'Married', 'Divorced', 'Widowed'];
const VISA_TYPES = ['Employment', 'Visit', 'Residence', 'Golden Visa', 'Investor'];
const EMPLOYMENT_TYPES = ['full_time', 'part_time', 'contract', 'intern', 'probation'];
const PAYMENT_MODES = ['bank_transfer', 'cash', 'wps'];
const PAY_FREQUENCIES = ['monthly', 'weekly', 'bi-weekly'];
const WORK_SCHEDULES = ['5-day', '6-day', 'rotational', 'flexible'];
const RELATIONSHIPS = ['Spouse', 'Parent', 'Sibling', 'Child', 'Friend', 'Other'];
const ROLES = ['employee', 'manager', 'director', 'hod', 'hr', 'coo', 'chairman'];

const NATIONALITIES = [
  'UAE', 'India', 'Pakistan', 'Philippines', 'Bangladesh', 'Sri Lanka', 
  'Nepal', 'Egypt', 'Jordan', 'Lebanon', 'Syria', 'Yemen', 'Sudan',
  'UK', 'USA', 'Canada', 'Australia', 'Other'
];

const COUNTRIES = [
  'United Arab Emirates', 'India', 'Pakistan', 'Philippines', 'Bangladesh',
  'Sri Lanka', 'Nepal', 'Egypt', 'Jordan', 'Lebanon', 'UK', 'USA', 'Other'
];

interface FormData {
  // Personal
  employee_id: string;
  password: string;
  first_name: string;
  middle_name: string;
  last_name: string;
  personal_email: string;
  work_email: string;
  mobile_number: string;
  alternate_phone: string;
  date_of_birth: string;
  gender: string;
  nationality: string;
  blood_group: string;
  marital_status: string;
  religion: string;
  
  // Address
  current_address: string;
  city: string;
  country: string;
  postal_code: string;
  permanent_address: string;
  home_country_address: string;
  
  // Documents
  passport_number: string;
  passport_expiry: string;
  passport_issue_country: string;
  passport_attachment: string;
  emirates_id: string;
  emirates_id_expiry: string;
  emirates_id_attachment: string;
  visa_number: string;
  visa_type: string;
  visa_expiry: string;
  visa_attachment: string;
  labour_card_number: string;
  labour_card_expiry: string;
  labour_card_attachment: string;
  
  // Employment
  branch_id: string;
  department: string;
  designation: string;
  role: string;
  date_of_joining: string;
  employment_type: string;
  probation_months: string;
  manager_id: string;
  director_id: string;
  shift: string;
  work_schedule: string;
  
  // Salary
  basic_salary: string;
  housing_allowance: string;
  transport_allowance: string;
  food_allowance: string;
  phone_allowance: string;
  other_allowances: string;
  payment_mode: string;
  pay_frequency: string;
  
  // Bank
  bank_name: string;
  bank_account_number: string;
  iban: string;
  bank_branch: string;
  swift_code: string;
  wps_person_id: string;
  
  // Emergency
  emergency_contact_name: string;
  emergency_contact_relationship: string;
  emergency_contact_phone: string;
  emergency_contact_email: string;
  emergency_contact_address: string;
  
  // Other
  medical_insurance_number: string;
  insurance_provider: string;
  insurance_card_expiry: string;
  company_laptop: string;
  company_phone: string;
  locker_number: string;
  uniform_size: string;
  access_card_number: string;
}

const initialFormData: FormData = {
  employee_id: '',
  password: '',
  first_name: '',
  middle_name: '',
  last_name: '',
  personal_email: '',
  work_email: '',
  mobile_number: '',
  alternate_phone: '',
  date_of_birth: '',
  gender: '',
  nationality: '',
  blood_group: '',
  marital_status: '',
  religion: '',
  current_address: '',
  city: '',
  country: 'United Arab Emirates',
  postal_code: '',
  permanent_address: '',
  home_country_address: '',
  passport_number: '',
  passport_expiry: '',
  passport_issue_country: '',
  passport_attachment: '',
  emirates_id: '',
  emirates_id_expiry: '',
  emirates_id_attachment: '',
  visa_number: '',
  visa_type: '',
  visa_expiry: '',
  visa_attachment: '',
  labour_card_number: '',
  labour_card_expiry: '',
  labour_card_attachment: '',
  branch_id: '',
  department: '',
  designation: '',
  role: 'employee',
  date_of_joining: '',
  employment_type: 'full_time',
  probation_months: '3',
  manager_id: '',
  director_id: '',
  shift: '',
  work_schedule: '6-day',
  basic_salary: '',
  housing_allowance: '',
  transport_allowance: '',
  food_allowance: '',
  phone_allowance: '',
  other_allowances: '',
  payment_mode: 'bank_transfer',
  pay_frequency: 'monthly',
  bank_name: '',
  bank_account_number: '',
  iban: '',
  bank_branch: '',
  swift_code: '',
  wps_person_id: '',
  emergency_contact_name: '',
  emergency_contact_relationship: '',
  emergency_contact_phone: '',
  emergency_contact_email: '',
  emergency_contact_address: '',
  medical_insurance_number: '',
  insurance_provider: '',
  insurance_card_expiry: '',
  company_laptop: '',
  company_phone: '',
  locker_number: '',
  uniform_size: '',
  access_card_number: '',
};

export default function CreateEmployeePage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuthStore();
  
  const [activeSection, setActiveSection] = useState('personal');
  const [formData, setFormData] = useState<FormData>(initialFormData);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  
  // Dropdown data
  const [branches, setBranches] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);
  const [designations, setDesignations] = useState<string[]>([]);
  const [managers, setManagers] = useState<any[]>([]);
  const [directors, setDirectors] = useState<any[]>([]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user) {
      loadDropdownData();
    }
  }, [authLoading, user]);

  const loadDropdownData = async () => {
    try {
      const [branchRes, deptRes, desigRes, mgrRes, dirRes] = await Promise.all([
        api.get('/branches'),
        api.get('/departments'),
        api.get('/designations'),
        api.get('/users?role=manager'),
        api.get('/users?role=director'),
      ]);
      setBranches(branchRes.data || []);
      setDepartments(deptRes.data || []);
      setDesignations((desigRes.data || []).map((d: any) => d.name));
      setManagers(mgrRes.data || []);
      setDirectors(dirRes.data || []);
    } catch (error) {
      console.error('Error loading dropdown data:', error);
    } finally {
      setLoading(false);
    }
  };

  const updateField = (field: keyof FormData, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const calculateGrossSalary = () => {
    const basic = parseFloat(formData.basic_salary) || 0;
    const housing = parseFloat(formData.housing_allowance) || 0;
    const transport = parseFloat(formData.transport_allowance) || 0;
    const food = parseFloat(formData.food_allowance) || 0;
    const phone = parseFloat(formData.phone_allowance) || 0;
    const other = parseFloat(formData.other_allowances) || 0;
    return basic + housing + transport + food + phone + other;
  };

  const generateEmployeeId = async () => {
    try {
      const prefix = formData.role === 'manager' ? 'MGR' : 
                     formData.role === 'director' ? 'DIR' :
                     formData.role === 'hr' ? 'HR' :
                     formData.role === 'hod' ? 'HOD' : 'EMP';
      const response = await api.get(`/employees/next-id/${prefix}`);
      updateField('employee_id', response.data.next_id);
    } catch (error) {
      // Fallback to random if API fails
      const prefix = formData.role === 'manager' ? 'MGR' : 
                     formData.role === 'director' ? 'DIR' :
                     formData.role === 'hr' ? 'HR' :
                     formData.role === 'hod' ? 'HOD' : 'EMP';
      const random = Math.floor(Math.random() * 900) + 100;
      updateField('employee_id', `${prefix}${random}`);
    }
  };

  const generatePasswordFromDOB = () => {
    // Generate password from DOB in MMDDYYYY format
    if (!formData.date_of_birth) {
      Alert.alert('Missing DOB', 'Please enter date of birth first to auto-generate password');
      return;
    }
    try {
      // Parse the date (expected format: YYYY-MM-DD)
      const [year, month, day] = formData.date_of_birth.split('-');
      if (year && month && day) {
        const password = `${month}${day}${year}`;
        updateField('password', password);
      } else {
        Alert.alert('Invalid Date', 'Please enter date in YYYY-MM-DD format');
      }
    } catch (error) {
      Alert.alert('Error', 'Could not generate password from DOB');
    }
  };

  const generateRandomPassword = () => {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789!@#$';
    let password = '';
    for (let i = 0; i < 10; i++) {
      password += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    updateField('password', password);
  };

  // Document upload functions
  const pickDocument = async (fieldName: string) => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'image/*'],
        copyToCacheDirectory: true,
      });

      if (!result.canceled && result.assets && result.assets.length > 0) {
        const asset = result.assets[0];
        // Store the URI or upload to server
        updateField(fieldName, asset.uri);
        Alert.alert('Success', `Document attached: ${asset.name}`);
      }
    } catch (error) {
      console.error('Document picker error:', error);
      Alert.alert('Error', 'Failed to pick document');
    }
  };

  const pickImage = async (fieldName: string, useCamera: boolean = false) => {
    try {
      let result;
      if (useCamera) {
        const permission = await ImagePicker.requestCameraPermissionsAsync();
        if (permission.status !== 'granted') {
          Alert.alert('Permission Required', 'Camera permission is needed to take photos');
          return;
        }
        result = await ImagePicker.launchCameraAsync({
          mediaTypes: ImagePicker.MediaTypeOptions.Images,
          allowsEditing: true,
          quality: 0.7,
        });
      } else {
        result = await ImagePicker.launchImageLibraryAsync({
          mediaTypes: ImagePicker.MediaTypeOptions.Images,
          allowsEditing: true,
          quality: 0.7,
        });
      }

      if (!result.canceled && result.assets && result.assets.length > 0) {
        updateField(fieldName, result.assets[0].uri);
        Alert.alert('Success', 'Image attached successfully');
      }
    } catch (error) {
      console.error('Image picker error:', error);
      Alert.alert('Error', 'Failed to pick image');
    }
  };

  const showAttachmentOptions = (fieldName: string, docName: string) => {
    Alert.alert(
      `Attach ${docName}`,
      'Choose how to add document',
      [
        { text: 'Camera', onPress: () => pickImage(fieldName, true) },
        { text: 'Photo Library', onPress: () => pickImage(fieldName, false) },
        { text: 'PDF Document', onPress: () => pickDocument(fieldName) },
        { text: 'Cancel', style: 'cancel' },
      ]
    );
  };

  const renderDocumentUpload = (label: string, fieldName: string) => {
    const value = formData[fieldName as keyof EmployeeFormData] as string;
    const hasFile = value && value.length > 0;
    
    return (
      <View style={styles.uploadContainer}>
        <Text style={styles.uploadLabel}>{label}</Text>
        <TouchableOpacity
          style={[styles.uploadButton, hasFile && styles.uploadButtonSuccess]}
          onPress={() => showAttachmentOptions(fieldName, label)}
        >
          <Ionicons 
            name={hasFile ? "checkmark-circle" : "cloud-upload-outline"} 
            size={20} 
            color={hasFile ? Colors.success : Colors.primary} 
          />
          <Text style={[styles.uploadButtonText, hasFile && styles.uploadButtonTextSuccess]}>
            {hasFile ? 'File Attached' : 'Upload'}
          </Text>
        </TouchableOpacity>
        {hasFile && (
          <TouchableOpacity 
            style={styles.removeFileBtn}
            onPress={() => updateField(fieldName, '')}
          >
            <Ionicons name="close-circle" size={18} color={Colors.error} />
          </TouchableOpacity>
        )}
      </View>
    );
  };

  const validateForm = (): string | null => {
    if (!formData.employee_id) return 'Employee ID is required';
    if (!formData.password) return 'Password is required';
    if (!formData.first_name) return 'First name is required';
    if (!formData.last_name) return 'Last name is required';
    if (!formData.work_email) return 'Work email is required';
    if (!formData.mobile_number) return 'Mobile number is required';
    if (!formData.role) return 'Role is required';
    return null;
  };

  const handleSubmit = async () => {
    const error = validateForm();
    if (error) {
      Alert.alert('Validation Error', error);
      return;
    }

    setSubmitting(true);
    try {
      // Prepare data for API
      const payload = {
        ...formData,
        basic_salary: formData.basic_salary ? parseFloat(formData.basic_salary) : null,
        housing_allowance: formData.housing_allowance ? parseFloat(formData.housing_allowance) : null,
        transport_allowance: formData.transport_allowance ? parseFloat(formData.transport_allowance) : null,
        food_allowance: formData.food_allowance ? parseFloat(formData.food_allowance) : null,
        phone_allowance: formData.phone_allowance ? parseFloat(formData.phone_allowance) : null,
        other_allowances: formData.other_allowances ? parseFloat(formData.other_allowances) : null,
        probation_months: formData.probation_months ? parseInt(formData.probation_months) : null,
      };

      const response = await api.post('/employees/full', payload);
      
      if (response.data.success) {
        let message = `Employee ${response.data.name} created successfully!`;
        if (response.data.document_alerts?.length > 0) {
          message += `\n\nWarning: ${response.data.document_alerts.length} document(s) expiring soon.`;
        }
        
        Alert.alert('Success', message, [
          { text: 'Create Another', onPress: () => setFormData(initialFormData) },
          { text: 'View Employee', onPress: () => router.back() },
        ]);
      }
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create employee');
    } finally {
      setSubmitting(false);
    }
  };

  const renderInput = (
    label: string,
    field: keyof FormData,
    options?: {
      placeholder?: string;
      keyboardType?: 'default' | 'email-address' | 'numeric' | 'phone-pad';
      required?: boolean;
      multiline?: boolean;
      secureTextEntry?: boolean;
    }
  ) => (
    <View style={styles.inputGroup}>
      <Text style={styles.inputLabel}>
        {label} {options?.required && <Text style={styles.required}>*</Text>}
      </Text>
      <TextInput
        style={[styles.input, options?.multiline && styles.inputMultiline]}
        value={formData[field]}
        onChangeText={(value) => updateField(field, value)}
        placeholder={options?.placeholder || `Enter ${label.toLowerCase()}`}
        placeholderTextColor={Colors.textDisabled}
        keyboardType={options?.keyboardType || 'default'}
        multiline={options?.multiline}
        numberOfLines={options?.multiline ? 3 : 1}
        secureTextEntry={options?.secureTextEntry}
      />
    </View>
  );

  const renderPicker = (
    label: string,
    field: keyof FormData,
    options: string[] | { label: string; value: string }[],
    required?: boolean
  ) => (
    <View style={styles.inputGroup}>
      <Text style={styles.inputLabel}>
        {label} {required && <Text style={styles.required}>*</Text>}
      </Text>
      <View style={styles.pickerContainer}>
        <Picker
          selectedValue={formData[field]}
          onValueChange={(value) => updateField(field, value)}
          style={styles.picker}
        >
          <Picker.Item label={`Select ${label}`} value="" />
          {options.map((opt, i) => {
            const label = typeof opt === 'string' ? opt : opt.label;
            const value = typeof opt === 'string' ? opt : opt.value;
            return <Picker.Item key={i} label={label} value={value} />;
          })}
        </Picker>
      </View>
    </View>
  );

  const renderDateInput = (label: string, field: keyof FormData, required?: boolean) => (
    <View style={styles.inputGroup}>
      <Text style={styles.inputLabel}>
        {label} {required && <Text style={styles.required}>*</Text>}
      </Text>
      <TextInput
        style={styles.input}
        value={formData[field]}
        onChangeText={(value) => updateField(field, value)}
        placeholder="YYYY-MM-DD"
        placeholderTextColor={Colors.textDisabled}
      />
    </View>
  );

  // Section renderers
  const renderPersonalSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Basic personal information</Text>
      
      <View style={styles.row}>
        <View style={styles.col}>
          {renderInput('Employee ID', 'employee_id', { required: true })}
        </View>
        <TouchableOpacity 
          style={styles.generateBtn} 
          onPress={generateEmployeeId}
          data-testid="generate-employee-id-btn"
          accessibilityLabel="Generate Employee ID"
        >
          <Ionicons name="refresh" size={18} color="#fff" />
        </TouchableOpacity>
      </View>

      <View style={styles.row}>
        <View style={styles.col}>
          {renderInput('Password', 'password', { required: true, secureTextEntry: true })}
        </View>
        <TouchableOpacity 
          style={[styles.generateBtn, { backgroundColor: Colors.success }]} 
          onPress={generatePasswordFromDOB}
          data-testid="generate-password-dob-btn"
          accessibilityLabel="Password from DOB"
        >
          <Ionicons name="calendar" size={18} color="#fff" />
        </TouchableOpacity>
        <TouchableOpacity 
          style={styles.generateBtn} 
          onPress={generateRandomPassword}
          data-testid="generate-password-btn"
          accessibilityLabel="Random Password"
        >
          <Ionicons name="key" size={18} color="#fff" />
        </TouchableOpacity>
      </View>
      <Text style={styles.passwordHint}>Use calendar icon for DOB-based password (MMDDYYYY) or key icon for random</Text>

      <View style={styles.row}>
        <View style={styles.col}>{renderInput('First Name', 'first_name', { required: true })}</View>
        <View style={styles.col}>{renderInput('Middle Name', 'middle_name')}</View>
      </View>
      
      {renderInput('Last Name', 'last_name', { required: true })}
      {renderInput('Work Email', 'work_email', { required: true, keyboardType: 'email-address' })}
      {renderInput('Personal Email', 'personal_email', { keyboardType: 'email-address' })}
      {renderInput('Mobile Number', 'mobile_number', { required: true, keyboardType: 'phone-pad' })}
      {renderInput('Alternate Phone', 'alternate_phone', { keyboardType: 'phone-pad' })}
      {renderDateInput('Date of Birth', 'date_of_birth')}
      {renderPicker('Gender', 'gender', GENDER_OPTIONS)}
      {renderPicker('Nationality', 'nationality', NATIONALITIES)}
      {renderPicker('Blood Group', 'blood_group', BLOOD_GROUPS)}
      {renderPicker('Marital Status', 'marital_status', MARITAL_STATUS)}
      {renderInput('Religion', 'religion')}
    </View>
  );

  const renderAddressSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Current and permanent address details</Text>
      
      {renderInput('Current Address', 'current_address', { multiline: true })}
      
      <View style={styles.row}>
        <View style={styles.col}>{renderInput('City', 'city')}</View>
        <View style={styles.col}>{renderInput('Postal Code', 'postal_code')}</View>
      </View>
      
      {renderPicker('Country', 'country', COUNTRIES)}
      {renderInput('Permanent Address', 'permanent_address', { multiline: true })}
      {renderInput('Home Country Address', 'home_country_address', { multiline: true })}
    </View>
  );

  const renderDocumentsSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Identity documents (UAE specific)</Text>
      
      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Passport Details</Text>
        {renderInput('Passport Number', 'passport_number')}
        {renderDateInput('Passport Expiry', 'passport_expiry')}
        <Text style={styles.expiryNote}>⚠️ Alert 120 days before expiry</Text>
        {renderPicker('Issue Country', 'passport_issue_country', COUNTRIES)}
        {renderDocumentUpload('Passport Scan', 'passport_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Emirates ID</Text>
        {renderInput('Emirates ID Number', 'emirates_id', { placeholder: '784-XXXX-XXXXXXX-X' })}
        {renderDateInput('Emirates ID Expiry', 'emirates_id_expiry')}
        <Text style={styles.expiryNote}>⚠️ Alert 60 days before expiry</Text>
        {renderDocumentUpload('Emirates ID Scan (Front & Back)', 'emirates_id_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Visa Details</Text>
        {renderInput('Visa Number', 'visa_number')}
        {renderPicker('Visa Type', 'visa_type', VISA_TYPES)}
        {renderDateInput('Visa Expiry', 'visa_expiry')}
        <Text style={styles.expiryNote}>⚠️ Alert 60 days before expiry</Text>
        {renderDocumentUpload('Visa Page Scan', 'visa_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Labour Card</Text>
        {renderInput('Labour Card Number', 'labour_card_number')}
        {renderDateInput('Labour Card Expiry', 'labour_card_expiry')}
        {renderDocumentUpload('Labour Card Scan', 'labour_card_attachment')}
      </View>
    </View>
  );

  const renderEmploymentSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Employment and role information</Text>
      
      {renderPicker('Role (System Access)', 'role', ROLES.map(r => ({ label: r.toUpperCase(), value: r })), true)}
      {renderPicker('Branch', 'branch_id', branches.map(b => ({ label: b.name, value: b.branch_id })))}
      {renderPicker('Department', 'department', departments.map(d => ({ label: d.name, value: d.name })))}
      {renderPicker('Designation', 'designation', designations)}
      {renderDateInput('Date of Joining', 'date_of_joining')}
      {renderPicker('Employment Type', 'employment_type', [
        { label: 'Full Time', value: 'full_time' },
        { label: 'Part Time', value: 'part_time' },
        { label: 'Contract', value: 'contract' },
        { label: 'Intern', value: 'intern' },
      ])}
      {renderInput('Probation Period (months)', 'probation_months', { keyboardType: 'numeric' })}
      {renderPicker('Work Schedule', 'work_schedule', WORK_SCHEDULES)}
      {renderPicker('Reporting Manager', 'manager_id', managers.map(m => ({ label: m.name, value: m.employee_id })))}
      {renderPicker('Director', 'director_id', directors.map(d => ({ label: d.name, value: d.employee_id })))}
    </View>
  );

  const renderSalarySection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Salary and compensation details</Text>
      
      {renderInput('Basic Salary (AED)', 'basic_salary', { keyboardType: 'numeric' })}
      
      <Text style={styles.subSectionTitle}>Allowances</Text>
      <View style={styles.row}>
        <View style={styles.col}>{renderInput('Housing', 'housing_allowance', { keyboardType: 'numeric' })}</View>
        <View style={styles.col}>{renderInput('Transport', 'transport_allowance', { keyboardType: 'numeric' })}</View>
      </View>
      <View style={styles.row}>
        <View style={styles.col}>{renderInput('Food', 'food_allowance', { keyboardType: 'numeric' })}</View>
        <View style={styles.col}>{renderInput('Phone', 'phone_allowance', { keyboardType: 'numeric' })}</View>
      </View>
      {renderInput('Other Allowances', 'other_allowances', { keyboardType: 'numeric' })}
      
      <View style={styles.grossSalaryCard}>
        <Text style={styles.grossSalaryLabel}>Gross Salary</Text>
        <Text style={styles.grossSalaryValue}>AED {calculateGrossSalary().toLocaleString()}</Text>
      </View>

      {renderPicker('Payment Mode', 'payment_mode', [
        { label: 'Bank Transfer', value: 'bank_transfer' },
        { label: 'Cash', value: 'cash' },
        { label: 'WPS (UAE)', value: 'wps' },
      ])}
      {renderPicker('Pay Frequency', 'pay_frequency', [
        { label: 'Monthly', value: 'monthly' },
        { label: 'Weekly', value: 'weekly' },
        { label: 'Bi-Weekly', value: 'bi-weekly' },
      ])}
    </View>
  );

  const renderBankSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Bank account for salary transfer</Text>
      
      {renderInput('Bank Name', 'bank_name')}
      {renderInput('Account Number', 'bank_account_number')}
      {renderInput('IBAN', 'iban', { placeholder: 'AE...' })}
      {renderInput('Bank Branch', 'bank_branch')}
      {renderInput('SWIFT Code', 'swift_code')}
      {renderInput('WPS Person ID', 'wps_person_id', { placeholder: 'UAE WPS ID' })}
    </View>
  );

  const renderEmergencySection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Emergency contact information</Text>
      
      {renderInput('Contact Name', 'emergency_contact_name')}
      {renderPicker('Relationship', 'emergency_contact_relationship', RELATIONSHIPS)}
      {renderInput('Phone Number', 'emergency_contact_phone', { keyboardType: 'phone-pad' })}
      {renderInput('Email', 'emergency_contact_email', { keyboardType: 'email-address' })}
      {renderInput('Address', 'emergency_contact_address', { multiline: true })}
    </View>
  );

  const renderOtherSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Insurance, assets, and other details</Text>
      
      <Text style={styles.subSectionTitle}>Medical Insurance</Text>
      {renderInput('Insurance Number', 'medical_insurance_number')}
      {renderInput('Insurance Provider', 'insurance_provider')}
      {renderDateInput('Card Expiry', 'insurance_card_expiry')}

      <Text style={styles.subSectionTitle}>Company Assets</Text>
      {renderInput('Laptop Serial No.', 'company_laptop')}
      {renderInput('Phone IMEI', 'company_phone')}
      {renderInput('Locker Number', 'locker_number')}
      {renderInput('Uniform Size', 'uniform_size')}
      {renderInput('Access Card No.', 'access_card_number')}
    </View>
  );

  const renderSectionContent = () => {
    switch (activeSection) {
      case 'personal': return renderPersonalSection();
      case 'address': return renderAddressSection();
      case 'documents': return renderDocumentsSection();
      case 'employment': return renderEmploymentSection();
      case 'salary': return renderSalarySection();
      case 'bank': return renderBankSection();
      case 'emergency': return renderEmergencySection();
      case 'other': return renderOtherSection();
      default: return null;
    }
  };

  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user) return null;

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Add New Employee</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Section Tabs */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabsContainer}>
        {FORM_SECTIONS.map((section) => (
          <TouchableOpacity
            key={section.key}
            style={[styles.tabItem, activeSection === section.key && styles.tabItemActive]}
            onPress={() => setActiveSection(section.key)}
          >
            <Ionicons 
              name={section.icon as any} 
              size={18} 
              color={activeSection === section.key ? Colors.primary : Colors.textSecondary} 
            />
            <Text style={[styles.tabLabel, activeSection === section.key && styles.tabLabelActive]}>
              {section.label}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {/* Form Content */}
      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 100 }}>
        {renderSectionContent()}
      </ScrollView>

      {/* Submit Button */}
      <View style={styles.footer}>
        <TouchableOpacity
          style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
          onPress={handleSubmit}
          disabled={submitting}
          data-testid="create-employee-submit-btn"
        >
          {submitting ? (
            <ActivityIndicator size="small" color="#fff" />
          ) : (
            <>
              <Ionicons name="person-add" size={20} color="#fff" />
              <Text style={styles.submitButtonText}>Create Employee</Text>
            </>
          )}
        </TouchableOpacity>
      </View>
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
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  tabsContainer: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    paddingHorizontal: 8,
  },
  tabItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 14,
    marginHorizontal: 4,
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
    gap: 6,
  },
  tabItemActive: {
    borderBottomColor: Colors.primary,
  },
  tabLabel: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  tabLabelActive: {
    color: Colors.primary,
    fontWeight: '600',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  sectionContent: {
    gap: 12,
  },
  sectionDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  subSection: {
    marginTop: 16,
    paddingTop: 16,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  subSectionTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
    marginTop: 8,
  },
  inputGroup: {
    marginBottom: 4,
  },
  inputLabel: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  required: {
    color: '#EF4444',
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  inputMultiline: {
    minHeight: 80,
    textAlignVertical: 'top',
  },
  pickerContainer: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    overflow: 'hidden',
  },
  picker: {
    height: 50,
    color: Colors.textPrimary,
  },
  row: {
    flexDirection: 'row',
    gap: 12,
    alignItems: 'flex-end',
  },
  col: {
    flex: 1,
  },
  generateBtn: {
    width: 44,
    height: 44,
    backgroundColor: Colors.primary,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  grossSalaryCard: {
    backgroundColor: `${Colors.primary}15`,
    borderRadius: 12,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 12,
    borderWidth: 1,
    borderColor: `${Colors.primary}30`,
  },
  grossSalaryLabel: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  grossSalaryValue: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.primary,
  },
  footer: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    backgroundColor: Colors.cardBackground,
    padding: 16,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 16,
    borderRadius: 12,
    gap: 10,
  },
  submitButtonDisabled: {
    opacity: 0.6,
  },
  submitButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  passwordHint: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
    marginBottom: 8,
  },
  // Document Upload Styles
  uploadContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    marginBottom: 12,
    gap: 8,
  },
  uploadLabel: {
    flex: 1,
    fontSize: 13,
    color: Colors.textSecondary,
  },
  uploadButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    gap: 6,
    borderWidth: 1,
    borderColor: Colors.primary + '30',
  },
  uploadButtonSuccess: {
    backgroundColor: Colors.success + '15',
    borderColor: Colors.success + '30',
  },
  uploadButtonText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.primary,
  },
  uploadButtonTextSuccess: {
    color: Colors.success,
  },
  removeFileBtn: {
    padding: 4,
  },
  expiryNote: {
    fontSize: 11,
    color: Colors.warning,
    marginTop: -4,
    marginBottom: 8,
    marginLeft: 4,
  },
});
