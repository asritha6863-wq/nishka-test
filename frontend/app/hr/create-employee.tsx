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
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Picker } from '@react-native-picker/picker';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import Colors from '../../constants/Colors';
import { SYSTEM_ROLES, formatRole } from '../../constants/roles';
import { BackButton } from '../../components/BackButton';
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
const UNIFORM_SIZES = ['XS', 'S', 'M', 'L', 'XL', 'XXL', 'XXXL'];
const RELATIONSHIPS = ['Spouse', 'Parent', 'Sibling', 'Child', 'Friend', 'Other'];
const ROLES = SYSTEM_ROLES.filter((r) => r.id !== 'superadmin').map((r) => r.id);

const RELIGIONS = ['Islam', 'Hinduism', 'Christianity', 'Buddhism', 'Sikhism', 'Judaism', 'Other'];

const NATIONALITIES = [
  'UAE', 'India', 'Pakistan', 'Philippines', 'Bangladesh', 'Sri Lanka', 
  'Nepal', 'Egypt', 'Jordan', 'Lebanon', 'Syria', 'Yemen', 'Sudan',
  'UK', 'USA', 'Canada', 'Australia', 'Other'
];

const COUNTRIES = [
  'United Arab Emirates', 'India', 'Pakistan', 'Philippines', 'Bangladesh',
  'Sri Lanka', 'Nepal', 'Egypt', 'Jordan', 'Lebanon', 'UK', 'USA', 
  'Canada', 'Australia', 'Saudi Arabia', 'Qatar', 'Kuwait', 'Bahrain', 'Oman', 'Other'
];

// UAE Emirates
const UAE_EMIRATES = [
  'Abu Dhabi', 'Dubai', 'Sharjah', 'Ajman', 'Umm Al Quwain', 'Ras Al Khaimah', 'Fujairah'
];

// Country codes for phone validation
const COUNTRY_CODES = [
  { code: '+971', country: 'UAE', digits: 9, flag: '🇦🇪' },
  { code: '+91', country: 'India', digits: 10, flag: '🇮🇳' },
  { code: '+92', country: 'Pakistan', digits: 10, flag: '🇵🇰' },
  { code: '+63', country: 'Philippines', digits: 10, flag: '🇵🇭' },
  { code: '+880', country: 'Bangladesh', digits: 10, flag: '🇧🇩' },
  { code: '+94', country: 'Sri Lanka', digits: 9, flag: '🇱🇰' },
  { code: '+977', country: 'Nepal', digits: 10, flag: '🇳🇵' },
  { code: '+20', country: 'Egypt', digits: 10, flag: '🇪🇬' },
  { code: '+962', country: 'Jordan', digits: 9, flag: '🇯🇴' },
  { code: '+961', country: 'Lebanon', digits: 8, flag: '🇱🇧' },
  { code: '+44', country: 'UK', digits: 10, flag: '🇬🇧' },
  { code: '+1', country: 'USA/Canada', digits: 10, flag: '🇺🇸' },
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
  mobile_country_code: string;
  mobile_number: string;
  official_mobile_country_code: string;
  official_mobile: string;
  personal_mobile_country_code: string;
  personal_mobile: string;
  alternate_country_code: string;
  alternate_phone: string;
  date_of_birth: string;
  gender: string;
  nationality: string;
  blood_group: string;
  marital_status: string;
  religion: string;
  
  // UAE Address
  uae_house_no: string;
  uae_building_name: string;
  uae_street: string;
  uae_area: string;
  uae_emirate: string;
  uae_landmark: string;
  uae_postal_code: string;
  
  // Home Country Address
  home_house_no: string;
  home_building_name: string;
  home_street: string;
  home_area: string;
  home_city: string;
  home_state: string;
  home_country: string;
  home_postal_code: string;
  home_landmark: string;
  
  // Documents
  passport_number: string;
  passport_issue_date: string;
  passport_expiry: string;
  passport_issue_country: string;
  passport_attachment: string;
  emirates_id: string;
  emirates_id_issue_date: string;
  emirates_id_expiry: string;
  emirates_id_attachment: string;
  visa_number: string;
  visa_type: string;
  visa_issue_date: string;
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
  hod_id: string;
  reviewer_1: string;
  reviewer_2: string;
  reviewer_3: string;
  shift: string;
  work_schedule: string;
  assigned_branches: string[];
  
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
  emergency_country_code: string;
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
  mobile_country_code: '+971',
  mobile_number: '',
  official_mobile_country_code: '+971',
  official_mobile: '',
  personal_mobile_country_code: '+971',
  personal_mobile: '',
  alternate_country_code: '+971',
  alternate_phone: '',
  date_of_birth: '',
  gender: '',
  nationality: '',
  blood_group: '',
  marital_status: '',
  religion: '',
  // UAE Address
  uae_house_no: '',
  uae_building_name: '',
  uae_street: '',
  uae_area: '',
  uae_emirate: 'Dubai',
  uae_landmark: '',
  uae_postal_code: '',
  // Home Country Address
  home_house_no: '',
  home_building_name: '',
  home_street: '',
  home_area: '',
  home_city: '',
  home_state: '',
  home_country: '',
  home_postal_code: '',
  home_landmark: '',
  // Documents
  passport_number: '',
  passport_issue_date: '',
  passport_expiry: '',
  passport_issue_country: '',
  passport_attachment: '',
  emirates_id: '',
  emirates_id_issue_date: '',
  emirates_id_expiry: '',
  emirates_id_attachment: '',
  visa_number: '',
  visa_type: '',
  visa_issue_date: '',
  visa_expiry: '',
  visa_attachment: '',
  labour_card_number: '',
  labour_card_expiry: '',
  labour_card_attachment: '',
  // Employment
  branch_id: '',
  department: '',
  designation: '',
  role: 'employee',
  date_of_joining: '',
  employment_type: 'full_time',
  probation_months: '3',
  manager_id: '',
  director_id: '',
  hod_id: '',
  reviewer_1: '',
  reviewer_2: '',
  reviewer_3: '',
  shift: '',
  work_schedule: '6-day',
  assigned_branches: [],
  // Salary
  basic_salary: '',
  housing_allowance: '',
  transport_allowance: '',
  food_allowance: '',
  phone_allowance: '',
  other_allowances: '',
  payment_mode: 'bank_transfer',
  pay_frequency: 'monthly',
  // Bank
  bank_name: '',
  bank_account_number: '',
  iban: '',
  bank_branch: '',
  swift_code: '',
  wps_person_id: '',
  // Emergency
  emergency_contact_name: '',
  emergency_contact_relationship: '',
  emergency_country_code: '+971',
  emergency_contact_phone: '',
  emergency_contact_email: '',
  emergency_contact_address: '',
  // Other
  medical_insurance_number: '',
  insurance_provider: '',
  insurance_card_expiry: '',
  company_laptop: '',
  company_phone: '',
  locker_number: '',
  uniform_size: '',
  access_card_number: '',
};

// Helper function to convert DD/MM/YYYY to YYYY-MM-DD for storage
const convertToStorageFormat = (dateStr: string): string => {
  if (!dateStr) return '';
  const parts = dateStr.split('/');
  if (parts.length === 3 && parts[0].length === 2) {
    return `${parts[2]}-${parts[1]}-${parts[0]}`;
  }
  return dateStr;
};

// Helper function to convert YYYY-MM-DD to DD/MM/YYYY for display
const convertToDisplayFormat = (dateStr: string): string => {
  if (!dateStr) return '';
  const parts = dateStr.split('-');
  if (parts.length === 3 && parts[0].length === 4) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return dateStr;
};

// Format Emirates ID: xxx-xxxx-xxxxxxx-x (15 digits)
const formatEmiratesId = (value: string): string => {
  // Remove all non-digits
  const digits = value.replace(/\D/g, '');
  // Limit to 15 digits
  const limited = digits.slice(0, 15);
  // Format: xxx-xxxx-xxxxxxx-x
  let formatted = '';
  for (let i = 0; i < limited.length; i++) {
    if (i === 3 || i === 7 || i === 14) {
      formatted += '-';
    }
    formatted += limited[i];
  }
  return formatted;
};

// Validate date format DD/MM/YYYY
const isValidDateFormat = (dateStr: string): boolean => {
  if (!dateStr) return true;
  const regex = /^(\d{2})\/(\d{2})\/(\d{4})$/;
  if (!regex.test(dateStr)) return false;
  const [, day, month, year] = dateStr.match(regex) || [];
  const d = parseInt(day, 10);
  const m = parseInt(month, 10);
  const y = parseInt(year, 10);
  if (m < 1 || m > 12) return false;
  if (d < 1 || d > 31) return false;
  if (y < 1900 || y > 2100) return false;
  return true;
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
  const [hods, setHods] = useState<any[]>([]);
  const [allUsers, setAllUsers] = useState<any[]>([]);
  const [rolesList, setRolesList] = useState<any[]>([]);
  // Masters data (loaded from backend)
  const [mastersData, setMastersData] = useState<Record<string, string[]>>({});

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user) {
      loadDropdownData();
      generateEmployeeId();
    }
  }, [authLoading, user]);

  const loadDropdownData = async () => {
    try {
      const [branchRes, deptRes, mgrRes, dirRes, hodRes, allUsersRes, mastersRes, rolesRes] = await Promise.all([
        api.get('/branches'),
        api.get('/departments'),
        api.get('/users?role=manager'),
        api.get('/users?role=director'),
        api.get('/users?role=hod'),
        api.get('/users'),
        api.get('/masters'),
        api.get('/roles'),
      ]);
      setBranches(branchRes.data || []);
      setDepartments(deptRes.data || []);
      setManagers(mgrRes.data || []);
      setDirectors(dirRes.data || []);
      setHods(hodRes.data || []);
      setAllUsers(allUsersRes.data || []);
      setRolesList(rolesRes.data || []);
      
      // Parse masters data - API returns {type: [{item_id, value, ...}], ...}
      const masters = mastersRes.data || {};
      const parsed: Record<string, string[]> = {};
      for (const [key, items] of Object.entries(masters)) {
        if (Array.isArray(items)) {
          parsed[key] = (items as any[]).map((x: any) => x.value || '').filter(Boolean).sort();
        }
      }
      setMastersData(parsed);
      // Set designations from masters
      setDesignations(parsed.designation || []);
    } catch (error) {
      console.error('Error loading dropdown data:', error);
    } finally {
      setLoading(false);
    }
  };

  // Auto-fill approval chain based on branch selection
  const autoFillApprovalChain = () => {
    if (!formData.branch_id) {
      Alert.alert('No Branch', 'Please select a branch first to auto-fill the approval chain.');
      return;
    }
    
    const branch = branches.find(b => b.branch_id === formData.branch_id);
    
    // Find manager and director for this branch
    let branchManager = allUsers.find(u => u.branch_id === formData.branch_id && u.role === 'manager');
    let branchDirector = allUsers.find(u => u.branch_id === formData.branch_id && u.role === 'director');
    
    // If branch has explicit manager/director assigned, use those
    if (branch?.manager_id) {
      branchManager = allUsers.find(u => u.employee_id === branch.manager_id);
    }
    if (branch?.director_id) {
      branchDirector = allUsers.find(u => u.employee_id === branch.director_id);
    }
    
    // Find COO for reviewer 3
    const coo = allUsers.find(u => u.role === 'coo');
    
    // Set reviewers based on employee role
    const newReviewer1 = branchManager?.employee_id || '';
    const newReviewer2 = branchDirector?.employee_id || '';
    const newReviewer3 = coo?.employee_id || '';
    
    setFormData(prev => ({
      ...prev,
      manager_id: branchManager?.employee_id || '',
      director_id: branchDirector?.employee_id || '',
      reviewer_1: newReviewer1,
      reviewer_2: newReviewer2,
      reviewer_3: newReviewer3,
    }));
    
    // Show confirmation
    let message = 'Approval chain set:\n';
    if (newReviewer1) message += `• Reviewer 1: ${branchManager?.name} (Manager)\n`;
    if (newReviewer2) message += `• Reviewer 2: ${branchDirector?.name} (Director)\n`;
    if (newReviewer3) message += `• Reviewer 3: ${coo?.name} (COO)`;
    if (!newReviewer1 && !newReviewer2) {
      message = 'Could not auto-fill: No suitable approvers found for this branch.';
    }
    
    Alert.alert('Auto-Fill Complete', message);
  };

  const EMAIL_FIELDS = ['work_email', 'personal_email', 'email'];
  const SKIP_UPPER_FIELDS = ['password', 'employee_id', 'work_email', 'personal_email', 'email', 
    'mobile_number', 'alternate_phone', 'emergency_phone', 'mobile_country_code', 
    'alternate_country_code', 'emergency_country_code', 'date_of_birth', 'date_of_joining',
    'passport_issue_date', 'passport_expiry', 'emirates_id_issue_date', 'emirates_id_expiry',
    'visa_issue_date', 'visa_expiry', 'labour_card_expiry', 'insurance_card_expiry',
    'basic_salary', 'housing_allowance', 'transport_allowance', 'food_allowance', 
    'phone_allowance', 'other_allowances', 'bank_account_number',
    'profile_picture_uri', 'passport_uri', 'emirates_id_uri', 'visa_uri'];
  const updateField = (field: keyof FormData, value: string) => {
    let normalized = value;
    if (EMAIL_FIELDS.includes(field)) {
      normalized = value.toLowerCase();
    } else if (!SKIP_UPPER_FIELDS.includes(field)) {
      normalized = value.toUpperCase();
    }
    setFormData(prev => ({ ...prev, [field]: normalized }));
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
      const response = await api.get('/employees/next-id');
      updateField('employee_id', response.data.next_id);
    } catch (error) {
      console.error('Error generating employee ID:', error);
    }
  };

  const generatePasswordFromDOB = () => {
    if (!formData.date_of_birth) {
      Alert.alert('Missing DOB', 'Please enter date of birth first to auto-generate password');
      return;
    }
    try {
      // Parse the date (expected format: DD/MM/YYYY)
      const [day, month, year] = formData.date_of_birth.split('/');
      if (year && month && day) {
        const password = `${month}${day}${year}`;
        updateField('password', password);
      } else {
        Alert.alert('Invalid Date', 'Please enter date in DD/MM/YYYY format');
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
        updateField(fieldName as keyof FormData, asset.uri);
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
        updateField(fieldName as keyof FormData, result.assets[0].uri);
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
    const value = formData[fieldName as keyof FormData] as string;
    const hasFile = value && value.length > 0;
    
    return (
      <View style={styles.uploadContainer}>
        <Text style={styles.uploadLabel}>{label}</Text>
        <TouchableOpacity
          style={[styles.uploadButton, hasFile && styles.uploadButtonSuccess]}
          onPress={() => showAttachmentOptions(fieldName, label)}
          data-testid={`upload-${fieldName}-btn`}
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
            onPress={() => updateField(fieldName as keyof FormData, '')}
          >
            <Ionicons name="close-circle" size={18} color={Colors.error} />
          </TouchableOpacity>
        )}
      </View>
    );
  };

  const validatePhoneNumber = (number: string, countryCode: string): boolean => {
    const country = COUNTRY_CODES.find(c => c.code === countryCode);
    if (!country) return true;
    const digits = number.replace(/\D/g, '');
    return digits.length === country.digits;
  };

  const getPhoneValidationHint = (countryCode: string): string => {
    const country = COUNTRY_CODES.find(c => c.code === countryCode);
    return country ? `${country.digits} digits required` : '';
  };

  const validateForm = (): string | null => {
    if (!formData.employee_id) return 'Employee ID is required';
    if (!formData.password) return 'Password is required';
    if (!formData.first_name) return 'First name is required';
    if (!formData.last_name) return 'Last name is required';
    if (!formData.work_email) return 'Official email is required';
    if (!formData.official_mobile) return 'Official mobile is required';
    if (!validatePhoneNumber(formData.official_mobile, formData.official_mobile_country_code)) {
      return `Official mobile must be ${getPhoneValidationHint(formData.official_mobile_country_code)}`;
    }
    if (formData.personal_mobile && !validatePhoneNumber(formData.personal_mobile, formData.personal_mobile_country_code)) {
      return `Personal mobile must be ${getPhoneValidationHint(formData.personal_mobile_country_code)}`;
    }
    if (formData.alternate_phone && !validatePhoneNumber(formData.alternate_phone, formData.alternate_country_code)) {
      return `Alternate phone must be ${getPhoneValidationHint(formData.alternate_country_code)}`;
    }
    if (formData.emergency_contact_phone && !validatePhoneNumber(formData.emergency_contact_phone, formData.emergency_country_code)) {
      return `Emergency contact phone must be ${getPhoneValidationHint(formData.emergency_country_code)}`;
    }
    if (!formData.role) return 'Role is required';
    if (formData.emirates_id) {
      const digits = formData.emirates_id.replace(/\D/g, '');
      if (digits.length !== 15) return 'Emirates ID must have 15 digits';
    }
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
      // Combine phone numbers with country codes
      const fullMobile = `${formData.mobile_country_code}${formData.mobile_number}`;
      const fullOfficialMobile = formData.official_mobile ? `${formData.official_mobile_country_code}${formData.official_mobile}` : '';
      const fullPersonalMobile = formData.personal_mobile ? `${formData.personal_mobile_country_code}${formData.personal_mobile}` : '';
      const fullAlternate = formData.alternate_phone ? `${formData.alternate_country_code}${formData.alternate_phone}` : '';
      const fullEmergency = formData.emergency_contact_phone ? `${formData.emergency_country_code}${formData.emergency_contact_phone}` : '';
      
      // Build UAE address string
      const uaeAddress = [
        formData.uae_house_no,
        formData.uae_building_name,
        formData.uae_street,
        formData.uae_area,
        formData.uae_emirate,
        formData.uae_landmark ? `Near ${formData.uae_landmark}` : '',
        formData.uae_postal_code ? `P.O. Box ${formData.uae_postal_code}` : '',
      ].filter(Boolean).join(', ');
      
      // Build Home address string
      const homeAddress = [
        formData.home_house_no,
        formData.home_building_name,
        formData.home_street,
        formData.home_area,
        formData.home_city,
        formData.home_state,
        formData.home_country,
        formData.home_landmark ? `Near ${formData.home_landmark}` : '',
        formData.home_postal_code,
      ].filter(Boolean).join(', ');

      // Prepare data for API
      const payload = {
        employee_id: formData.employee_id,
        password: formData.password,
        first_name: formData.first_name,
        middle_name: formData.middle_name,
        last_name: formData.last_name,
        personal_email: formData.personal_email,
        work_email: formData.work_email,
        mobile_number: fullOfficialMobile || fullPersonalMobile,
        official_mobile: fullOfficialMobile,
        personal_mobile: fullPersonalMobile,
        alternate_phone: fullAlternate,
        date_of_birth: convertToStorageFormat(formData.date_of_birth),
        gender: formData.gender,
        nationality: formData.nationality,
        blood_group: formData.blood_group,
        marital_status: formData.marital_status,
        religion: formData.religion,
        // Address (combined)
        current_address: uaeAddress,
        city: formData.uae_emirate,
        country: 'United Arab Emirates',
        postal_code: formData.uae_postal_code,
        permanent_address: homeAddress,
        home_country_address: homeAddress,
        // Structured UAE address
        uae_address: {
          house_no: formData.uae_house_no,
          building_name: formData.uae_building_name,
          street: formData.uae_street,
          area: formData.uae_area,
          emirate: formData.uae_emirate,
          landmark: formData.uae_landmark,
          postal_code: formData.uae_postal_code,
        },
        // Structured home address
        home_address: {
          house_no: formData.home_house_no,
          building_name: formData.home_building_name,
          street: formData.home_street,
          area: formData.home_area,
          city: formData.home_city,
          state: formData.home_state,
          country: formData.home_country,
          postal_code: formData.home_postal_code,
          landmark: formData.home_landmark,
        },
        // Documents
        passport_number: formData.passport_number.toUpperCase(),
        passport_issue_date: convertToStorageFormat(formData.passport_issue_date),
        passport_expiry: convertToStorageFormat(formData.passport_expiry),
        passport_issue_country: formData.passport_issue_country,
        passport_attachment: formData.passport_attachment,
        emirates_id: formData.emirates_id,
        emirates_id_issue_date: convertToStorageFormat(formData.emirates_id_issue_date),
        emirates_id_expiry: convertToStorageFormat(formData.emirates_id_expiry),
        emirates_id_attachment: formData.emirates_id_attachment,
        visa_number: formData.visa_number,
        visa_type: formData.visa_type,
        visa_issue_date: convertToStorageFormat(formData.visa_issue_date),
        visa_expiry: convertToStorageFormat(formData.visa_expiry),
        visa_attachment: formData.visa_attachment,
        labour_card_number: formData.labour_card_number,
        labour_card_expiry: convertToStorageFormat(formData.labour_card_expiry),
        labour_card_attachment: formData.labour_card_attachment,
        // Employment
        branch_id: formData.branch_id,
        department: formData.department,
        designation: formData.designation,
        role: formData.role,
        date_of_joining: convertToStorageFormat(formData.date_of_joining),
        employment_type: formData.employment_type,
        probation_months: formData.probation_months ? parseInt(formData.probation_months) : null,
        manager_id: formData.manager_id,
        director_id: formData.director_id,
        hod_id: formData.hod_id,
        reviewer_1: formData.reviewer_1,
        reviewer_2: formData.reviewer_2,
        reviewer_3: formData.reviewer_3,
        shift: formData.shift,
        work_schedule: formData.work_schedule,
        assigned_branches: formData.assigned_branches || [],
        // Salary
        basic_salary: formData.basic_salary ? parseFloat(formData.basic_salary) : null,
        housing_allowance: formData.housing_allowance ? parseFloat(formData.housing_allowance) : null,
        transport_allowance: formData.transport_allowance ? parseFloat(formData.transport_allowance) : null,
        food_allowance: formData.food_allowance ? parseFloat(formData.food_allowance) : null,
        phone_allowance: formData.phone_allowance ? parseFloat(formData.phone_allowance) : null,
        other_allowances: formData.other_allowances ? parseFloat(formData.other_allowances) : null,
        payment_mode: formData.payment_mode,
        pay_frequency: formData.pay_frequency,
        // Bank
        bank_name: formData.bank_name,
        bank_account_number: formData.bank_account_number,
        iban: formData.iban,
        bank_branch: formData.bank_branch,
        swift_code: formData.swift_code,
        wps_person_id: formData.wps_person_id,
        // Emergency
        emergency_contact_name: formData.emergency_contact_name,
        emergency_contact_relationship: formData.emergency_contact_relationship,
        emergency_contact_phone: fullEmergency,
        emergency_contact_email: formData.emergency_contact_email,
        emergency_contact_address: formData.emergency_contact_address,
        // Other
        medical_insurance_number: formData.medical_insurance_number,
        insurance_provider: formData.insurance_provider,
        insurance_card_expiry: convertToStorageFormat(formData.insurance_card_expiry),
        company_laptop: formData.company_laptop,
        company_phone: formData.company_phone,
        locker_number: formData.locker_number,
        uniform_size: formData.uniform_size,
        access_card_number: formData.access_card_number,
      };

      const response = await api.post('/employees/full', payload);
      
      if (response.data.success) {
        let message = `Employee ${response.data.name} created successfully!`;
        if (response.data.document_alerts?.length > 0) {
          message += `\n\nWarning: ${response.data.document_alerts.length} document(s) expiring soon.`;
        }
        
        Alert.alert('Success', message, [
          { text: 'Create Another', onPress: () => { setFormData(initialFormData); generateEmployeeId(); } },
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
      autoCapitalize?: 'none' | 'sentences' | 'words' | 'characters';
    }
  ) => (
    <View style={styles.inputGroup}>
      <Text style={styles.inputLabel}>
        {label} {options?.required && <Text style={styles.required}>*</Text>}
      </Text>
      <TextInput
        style={[styles.input, options?.multiline && styles.inputMultiline]}
        value={formData[field]}
        onChangeText={(value) => {
          updateField(field, value);
        }}
        placeholder={options?.placeholder || `Enter ${label.toLowerCase()}`}
        placeholderTextColor={Colors.textDisabled}
        keyboardType={options?.keyboardType || 'default'}
        multiline={options?.multiline}
        numberOfLines={options?.multiline ? 3 : 1}
        secureTextEntry={options?.secureTextEntry}
        autoCapitalize={options?.autoCapitalize || 'sentences'}
        data-testid={`input-${field}`}
      />
    </View>
  );

  const renderPhoneInput = (
    label: string,
    codeField: keyof FormData,
    numberField: keyof FormData,
    required?: boolean
  ) => {
    const selectedCode = formData[codeField];
    
    return (
      <View style={styles.inputGroup}>
        <Text style={styles.inputLabel}>
          {label} {required && <Text style={styles.required}>*</Text>}
        </Text>
        <View style={styles.phoneInputRow}>
          <View style={styles.countryCodePicker}>
            <Picker
              selectedValue={selectedCode}
              onValueChange={(value) => updateField(codeField, value)}
              style={styles.codePicker}
              testID={`picker-${codeField}`}
              data-testid={`picker-${codeField}`}
            >
              {COUNTRY_CODES.map((c) => (
                <Picker.Item 
                  key={c.code} 
                  label={`${c.flag} ${c.code}`} 
                  value={c.code} 
                />
              ))}
            </Picker>
          </View>
          <TextInput
            style={styles.phoneNumberInput}
            value={formData[numberField]}
            onChangeText={(value) => updateField(numberField, value.replace(/\D/g, ''))}
            placeholderTextColor={Colors.textDisabled}
            keyboardType="phone-pad"
            testID={`input-${numberField}`}
            data-testid={`input-${numberField}`}
          />
        </View>
      </View>
    );
  };

  const renderEmiratesIdInput = () => (
    <View style={styles.inputGroup}>
      <Text style={styles.inputLabel}>Emirates ID Number</Text>
      <TextInput
        style={styles.input}
        value={formData.emirates_id}
        onChangeText={(value) => updateField('emirates_id', formatEmiratesId(value))}
        placeholder="xxx-xxxx-xxxxxxx-x"
        placeholderTextColor={Colors.textDisabled}
        keyboardType="numeric"
        maxLength={18}
        data-testid="input-emirates-id"
      />
      <Text style={styles.phoneHint}>Format: 784-XXXX-XXXXXXX-X (15 digits)</Text>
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
        onChangeText={(value) => {
          // Auto-format as user types - DD/MM/YYYY format
          let formatted = value.replace(/[^\d/]/g, '');
          // Auto-add slashes
          if (formatted.length === 2 && !formatted.includes('/')) {
            formatted += '/';
          } else if (formatted.length === 5 && formatted.split('/').length === 2) {
            formatted += '/';
          }
          if (formatted.length <= 10) {
            updateField(field, formatted);
          }
        }}
        placeholder="DD/MM/YYYY"
        placeholderTextColor={Colors.textDisabled}
        keyboardType="numeric"
        maxLength={10}
        data-testid={`input-${field}`}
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
          data-testid={`picker-${field}`}
        >
          <Picker.Item label={`Select ${label}`} value="" />
          {options.map((opt, i) => {
            const labelText = typeof opt === 'string' ? opt : opt.label;
            const value = typeof opt === 'string' ? opt : opt.value;
            return <Picker.Item key={i} label={labelText} value={value} />;
          })}
        </Picker>
      </View>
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
        >
          <Ionicons name="calendar" size={18} color="#fff" />
        </TouchableOpacity>
        <TouchableOpacity 
          style={styles.generateBtn} 
          onPress={generateRandomPassword}
          data-testid="generate-password-btn"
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
      {renderInput('Official Email', 'work_email', { required: true, keyboardType: 'email-address' })}
      {renderInput('Personal Email', 'personal_email', { keyboardType: 'email-address' })}
      
      {renderPhoneInput('Official Mobile (Company)', 'official_mobile_country_code', 'official_mobile', true)}
      {renderPhoneInput('Personal Mobile', 'personal_mobile_country_code', 'personal_mobile')}
      <Text style={styles.phoneHint}>WhatsApp login codes are sent to the Official Mobile first, then Personal if none is set.</Text>
      {renderPhoneInput('Alternate Phone', 'alternate_country_code', 'alternate_phone')}
      
      {renderDateInput('Date of Birth', 'date_of_birth')}
      {renderPicker('Gender', 'gender', mastersData.gender || GENDER_OPTIONS)}
      {renderPicker('Nationality', 'nationality', mastersData.nationality || NATIONALITIES)}
      {renderPicker('Blood Group', 'blood_group', mastersData.blood_group || BLOOD_GROUPS)}
      {renderPicker('Marital Status', 'marital_status', mastersData.marital_status || MARITAL_STATUS)}
      {renderPicker('Religion', 'religion', mastersData.religion || RELIGIONS)}
    </View>
  );

  const renderAddressSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>UAE and Home Country address details</Text>
      
      {/* UAE Address */}
      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>UAE Address</Text>
        
        <View style={styles.row}>
          <View style={styles.col}>{renderInput('House/Flat No.', 'uae_house_no')}</View>
          <View style={styles.col}>{renderInput('Building Name', 'uae_building_name')}</View>
        </View>
        
        {renderInput('Street', 'uae_street')}
        {renderInput('Area/District', 'uae_area')}
        {renderPicker('Emirate', 'uae_emirate', mastersData.emirate || UAE_EMIRATES)}
        {renderInput('Landmark (Optional)', 'uae_landmark', { placeholder: 'Near...' })}
        {renderInput('P.O. Box / Postal Code', 'uae_postal_code')}
      </View>

      {/* Home Country Address */}
      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Home Country Address</Text>
        
        <View style={styles.row}>
          <View style={styles.col}>{renderInput('House/Flat No.', 'home_house_no')}</View>
          <View style={styles.col}>{renderInput('Building Name', 'home_building_name')}</View>
        </View>
        
        {renderInput('Street', 'home_street')}
        {renderInput('Area/Locality', 'home_area')}
        
        <View style={styles.row}>
          <View style={styles.col}>{renderInput('City', 'home_city')}</View>
          <View style={styles.col}>{renderInput('State/Province', 'home_state')}</View>
        </View>
        
        {renderPicker('Country', 'home_country', mastersData.country || COUNTRIES)}
        {renderInput('Landmark (Optional)', 'home_landmark', { placeholder: 'Near...' })}
        {renderInput('Postal/ZIP Code', 'home_postal_code')}
      </View>
    </View>
  );

  const renderDocumentsSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Identity documents (UAE specific)</Text>
      
      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Passport Details</Text>
        {renderInput('Passport Number', 'passport_number', { 
          autoCapitalize: 'characters',
          placeholder: 'Alphanumeric (auto-capitalized)'
        })}
        {renderPicker('Issue Country', 'passport_issue_country', mastersData.country || COUNTRIES)}
        {renderDateInput('Issue Date', 'passport_issue_date')}
        {renderDateInput('Expiry Date', 'passport_expiry')}
        <Text style={styles.expiryNote}>Alert 120 days before expiry</Text>
        {renderDocumentUpload('Passport Scan', 'passport_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Emirates ID</Text>
        {renderEmiratesIdInput()}
        {renderDateInput('Issue Date', 'emirates_id_issue_date')}
        {renderDateInput('Expiry Date', 'emirates_id_expiry')}
        <Text style={styles.expiryNote}>Alert 60 days before expiry</Text>
        {renderDocumentUpload('Emirates ID Scan (Front & Back)', 'emirates_id_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Visa Details</Text>
        {renderInput('Visa Number', 'visa_number')}
        {renderPicker('Visa Type', 'visa_type', mastersData.visa_type || VISA_TYPES)}
        {renderDateInput('Issue Date', 'visa_issue_date')}
        {renderDateInput('Expiry Date', 'visa_expiry')}
        <Text style={styles.expiryNote}>Alert 60 days before expiry</Text>
        {renderDocumentUpload('Visa Page Scan', 'visa_attachment')}
      </View>

      <View style={styles.subSection}>
        <Text style={styles.subSectionTitle}>Labour Card</Text>
        {renderInput('Labour Card Number', 'labour_card_number')}
        {renderDateInput('Expiry Date', 'labour_card_expiry')}
        {renderDocumentUpload('Labour Card Scan', 'labour_card_attachment')}
      </View>
    </View>
  );

  const renderEmploymentSection = () => (
    <View style={styles.sectionContent}>
      <Text style={styles.sectionDescription}>Employment and role information</Text>
      
      {renderPicker('Role (System Access)', 'role', (rolesList.length > 0 ? rolesList.map((r: any) => ({ label: r.name, value: r.role_id })) : ROLES.map(r => ({ label: formatRole(r), value: r }))), true)}
      {renderPicker('Branch', 'branch_id', branches.map(b => ({ label: b.name, value: b.branch_id })))}
      {renderPicker('Department', 'department', departments.map(d => ({ label: d.name, value: d.name })))}
      {renderPicker('Designation', 'designation', designations)}
      {renderDateInput('Date of Joining', 'date_of_joining')}
      {renderPicker('Employment Type', 'employment_type', mastersData.employment_type || [
        { label: 'Full Time', value: 'FULL-TIME' },
        { label: 'Part Time', value: 'PART-TIME' },
        { label: 'Contract', value: 'CONTRACT' },
        { label: 'Intern', value: 'INTERN' },
      ])}
      {renderInput('Probation Period (months)', 'probation_months', { keyboardType: 'numeric' })}
      {renderPicker('Work Schedule', 'work_schedule', mastersData.work_schedule || WORK_SCHEDULES)}
      
      <Text style={styles.subSectionTitle}>Reporting Hierarchy</Text>
      {renderPicker('Reporting Manager', 'manager_id', managers.map(m => ({ label: `${m.name} (${m.employee_id})`, value: m.employee_id })))}
      {renderPicker('Director', 'director_id', directors.map(d => ({ label: `${d.name} (${d.employee_id})`, value: d.employee_id })))}
      {renderPicker('HOD (Head Office)', 'hod_id', hods.map(h => ({ label: `${h.name} (${h.employee_id})`, value: h.employee_id })))}
      
      {/* Assigned Branches - for Director, Zonal, Cluster roles */}
      {['director', 'cluster_director', 'zonal_director'].includes(formData.role) && (
        <>
          <Text style={styles.subSectionTitle}>Assigned Branches</Text>
          <Text style={[styles.sectionDescription, { marginBottom: 8 }]}>Select branches this person manages</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {branches.map(b => {
              const brId = b.branch_id || b.name;
              const isSelected = formData.assigned_branches.includes(brId);
              return (
                <TouchableOpacity
                  key={brId}
                  data-testid={`assign-branch-${brId}`}
                  style={[styles.branchChip, isSelected && styles.branchChipSelected]}
                  onPress={() => {
                    const curr = formData.assigned_branches;
                    if (isSelected) {
                      setFormData(prev => ({ ...prev, assigned_branches: curr.filter((x: string) => x !== brId) }));
                    } else {
                      setFormData(prev => ({ ...prev, assigned_branches: [...curr, brId] }));
                    }
                  }}
                >
                  <Ionicons name={isSelected ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={isSelected ? '#fff' : Colors.primary} />
                  <Text style={[styles.branchChipText, isSelected && { color: '#fff' }]}>{brId}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </>
      )}
      
      <Text style={styles.subSectionTitle}>Approval Chain (Form Reviews)</Text>
      <TouchableOpacity style={styles.autoFillButton} onPress={autoFillApprovalChain}>
        <Text style={styles.autoFillButtonText}>⚡ Auto-Fill Based on Branch</Text>
      </TouchableOpacity>
      {renderPicker('Reviewer 1 (Manager Level)', 'reviewer_1', allUsers.filter(u => ['manager', 'hod'].includes(u.role)).map(u => ({ label: `${u.name} - ${u.role?.toUpperCase()} (${u.employee_id})`, value: u.employee_id })))}
      {renderPicker('Reviewer 2 (Director Level)', 'reviewer_2', allUsers.filter(u => ['director', 'coo'].includes(u.role)).map(u => ({ label: `${u.name} - ${u.role?.toUpperCase()} (${u.employee_id})`, value: u.employee_id })))}
      {renderPicker('Reviewer 3 (Executive Level)', 'reviewer_3', allUsers.filter(u => ['coo', 'md', 'chairman'].includes(u.role)).map(u => ({ label: `${u.name} - ${u.role?.toUpperCase()} (${u.employee_id})`, value: u.employee_id })))}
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

      {renderPicker('Payment Mode', 'payment_mode', mastersData.payment_mode || [
        { label: 'Bank Transfer', value: 'BANK TRANSFER' },
        { label: 'Cash', value: 'CASH' },
        { label: 'WPS (UAE)', value: 'WPS' },
      ])}
      {renderPicker('Pay Frequency', 'pay_frequency', mastersData.pay_frequency || PAY_FREQUENCIES)}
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
      {renderPicker('Relationship', 'emergency_contact_relationship', mastersData.relationship || RELATIONSHIPS)}
      {renderPhoneInput('Phone Number', 'emergency_country_code', 'emergency_contact_phone')}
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
      {renderPicker('Uniform Size', 'uniform_size', mastersData.uniform_size || UNIFORM_SIZES)}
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
    <SafeAreaView style={styles.container} data-testid="create-employee-page">
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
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
            data-testid={`tab-${section.key}`}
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
      <ScrollView style={styles.content} contentContainerStyle={styles.contentContainer}>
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
    maxHeight: 60,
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
  },
  contentContainer: {
    padding: 16,
    paddingBottom: 120,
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
    marginTop: 20,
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
    marginBottom: 12,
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
    marginBottom: 12,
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
  autoFillButton: {
    backgroundColor: '#10b981',
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginBottom: 16,
    alignItems: 'center',
  },
  autoFillButtonText: {
    color: '#fff',
    fontWeight: '600',
    fontSize: 14,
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
    marginTop: -8,
    marginBottom: 8,
  },
  phoneHint: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  // Phone Input Styles
  phoneInputRow: {
    flexDirection: 'row',
    gap: 8,
  },
  countryCodePicker: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    overflow: 'hidden',
    width: 120,
  },
  codePicker: {
    height: 50,
    color: Colors.textPrimary,
  },
  phoneNumberInput: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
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
    marginTop: -8,
    marginBottom: 8,
    marginLeft: 4,
  },
  branchChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    backgroundColor: Colors.cardBackground,
  },
  branchChipSelected: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  branchChipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.primary,
  },
});
