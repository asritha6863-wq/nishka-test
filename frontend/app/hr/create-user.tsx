import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TextInput,
  TouchableOpacity,
  Alert,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
  Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useNavigation } from 'expo-router';
import { userAPI, branchAPI, departmentsAPI } from '../../services/api';
import Colors from '../../constants/Colors';
import * as ImagePicker from 'expo-image-picker';

export default function CreateUser() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [loadingData, setLoadingData] = useState(true);
  const [branches, setBranches] = useState<any[]>([]);
  const [managers, setManagers] = useState<any[]>([]);
  const [directors, setDirectors] = useState<any[]>([]);
  const [existingDepartments, setExistingDepartments] = useState<string[]>([]);
  const [hods, setHods] = useState<any[]>([]);
  const [allUsers, setAllUsers] = useState<any[]>([]);
  const [profilePicture, setProfilePicture] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    employee_id: '',
    first_name: '',
    middle_name: '',
    last_name: '',
    name: '',
    email: '',
    password: 'test123', // Default password
    role: 'employee',
    branch_id: '',
    manager_id: '',
    director_id: '',
    hod_id: '',
    department: '',
    reviewer_1: '',
    reviewer_2: '',
    reviewer_3: '',
  });

  useEffect(() => {
    loadData();
  }, []);

  const pickImage = async () => {
    try {
      // Request permission
      const permissionResult = await ImagePicker.requestMediaLibraryPermissionsAsync();
      
      if (!permissionResult.granted) {
        Alert.alert('Permission Required', 'Please allow access to photos to upload a profile picture.');
        return;
      }

      // Launch image picker
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images,
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.5, // Medium quality to keep size under 500KB
        base64: true,
      });

      if (!result.canceled && result.assets[0]) {
        const asset = result.assets[0];
        
        // Check size (base64 is ~33% larger than binary, so 500KB binary ≈ 666KB base64)
        if (asset.base64 && asset.base64.length > 700000) {
          Alert.alert('Image Too Large', 'Please select a smaller image (under 500KB).');
          return;
        }
        
        // Store as data URI
        const base64Image = `data:image/jpeg;base64,${asset.base64}`;
        setProfilePicture(base64Image);
      }
    } catch (error) {
      console.error('Error picking image:', error);
      Alert.alert('Error', 'Failed to select image');
    }
  };

  const removeImage = () => {
    setProfilePicture(null);
  };

  const loadData = async () => {
    try {
      const [branchesRes, managersRes, directorsRes, hodsRes, departmentsRes, allUsersRes] = await Promise.all([
        branchAPI.getAllBranches(),
        userAPI.getAllUsers('manager'),
        userAPI.getAllUsers('director'),
        userAPI.getAllUsers('hod'),
        departmentsAPI.list(false),
        userAPI.getAllUsers(), // Get all users for reviewer dropdowns
      ]);
      setBranches(branchesRes.data);
      setManagers(managersRes.data);
      setDirectors(directorsRes.data);
      setHods(hodsRes.data);
      setAllUsers(allUsersRes.data || []);

      const names = (departmentsRes.data || []).map((d: any) => d.name);
      setExistingDepartments(names);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoadingData(false);
    }
  };

  // Get branch manager and director for auto-assignment
  const getBranchApprovers = (branchId: string) => {
    // First check if the branch has explicit manager/director assigned
    const branch = branches.find(b => b.branch_id === branchId);
    
    let branchManager = null;
    let branchDirector = null;
    
    // Use branch's assigned manager/director if available
    if (branch?.manager_id) {
      branchManager = allUsers.find(u => u.employee_id === branch.manager_id);
    }
    if (branch?.director_id) {
      branchDirector = allUsers.find(u => u.employee_id === branch.director_id);
    }
    
    // Fall back to finding users by branch_id and role
    if (!branchManager) {
      branchManager = allUsers.find(u => u.branch_id === branchId && u.role === 'manager');
    }
    if (!branchDirector) {
      branchDirector = allUsers.find(u => u.branch_id === branchId && u.role === 'director');
    }
    
    return { manager: branchManager, director: branchDirector };
  };

  // Auto-fill approval chain based on selected branch
  const autoFillApprovalChain = () => {
    if (!formData.branch_id) {
      Alert.alert('No Branch', 'Please select a branch first to auto-fill the approval chain.');
      return;
    }
    
    const { manager, director } = getBranchApprovers(formData.branch_id);
    
    if (!manager && !director) {
      Alert.alert('No Approvers Found', `No manager or director found for the selected branch.`);
      return;
    }
    
    // Don't assign the user as their own reviewer
    const newReviewer1 = manager && manager.employee_id !== formData.employee_id 
      ? manager.employee_id : '';
    const newReviewer2 = director && director.employee_id !== formData.employee_id 
      ? director.employee_id : '';
    
    setFormData({
      ...formData,
      reviewer_1: newReviewer1,
      reviewer_2: newReviewer2,
    });
    
    // Show confirmation
    let message = 'Approval chain set:\n';
    if (newReviewer1) message += `• Reviewer 1: ${manager?.name} (Manager)\n`;
    if (newReviewer2) message += `• Reviewer 2: ${director?.name} (Director)`;
    if (!newReviewer1 && !newReviewer2) {
      message = 'Could not auto-fill: No suitable approvers found.';
    }
    
    if (Platform.OS === 'web') {
      alert(message);
    } else {
      Alert.alert('Auto-Fill Complete', message);
    }
  };

  const handleCreate = async () => {
    if (!formData.employee_id || !formData.first_name || !formData.last_name || !formData.email || !formData.department) {
      Alert.alert('Error', 'Please fill all required fields (Employee ID, First Name, Last Name, Email, Department)');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
      Alert.alert('Invalid Email', 'Email must contain @ and be in valid format');
      return;
    }

    // Ensure password for new users
    if (!formData.password) {
      Alert.alert('Error', 'Password is required');
      return;
    }

    // Hierarchy validation
    const isRetail = formData.department === 'Retail Sales';
    if (!isRetail) {
      // Head Office
      if (formData.role === 'manager' && !formData.hod_id) {
        Alert.alert('Error', 'Please select HOD for Head Office Manager');
        return;
      }
      if (formData.role === 'employee' && (!formData.hod_id || !formData.manager_id)) {
        Alert.alert('Error', 'Please select HOD and Manager for Head Office Employee');
        return;
      }
    }

    if (formData.role === 'employee' && (!formData.branch_id || !formData.manager_id || !formData.director_id)) {
      Alert.alert('Error', 'Please select branch, manager, and director for employee');
      return;
    }

    setLoading(true);
    try {
      const payload = {
        ...formData,
        branch_id: formData.branch_id || undefined,
        manager_id: formData.manager_id || undefined,
        director_id: formData.director_id || undefined,
        department: formData.department || undefined,
        profile_picture: profilePicture || undefined,
        reviewer_1: formData.reviewer_1 || undefined,
        reviewer_2: formData.reviewer_2 || undefined,
        reviewer_3: formData.reviewer_3 || undefined,
      };

      await userAPI.createUser(payload);
      Alert.alert('Success', 'User created successfully!');
      router.back();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create user');
    } finally {
      setLoading(false);
    }
  };

  if (loadingData) {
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
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Add New Employee</Text>
      </View>

      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={styles.keyboardView}
      >
        <ScrollView style={styles.scrollView}>
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Basic Information</Text>

            <Text style={styles.label}>Employee ID *</Text>
            <TextInput
              style={styles.input}
              value={formData.employee_id}
              onChangeText={(text) => setFormData({ ...formData, employee_id: text.replace(/[^0-9]/g, '') })}
              placeholder="e.g., 003"
              placeholderTextColor={Colors.textDisabled}
              keyboardType="number-pad"
            />

            <Text style={styles.label}>First Name (As Per Passport) *</Text>
            <TextInput
              style={styles.input}
              value={formData.first_name}
              onChangeText={(text) => {
                const cleaned = text.replace(/[^A-Za-z\s.'-]/g, '');
                setFormData({ ...formData, first_name: cleaned, name: [cleaned, formData.middle_name, formData.last_name].filter(Boolean).join(' ') });
              }}
              placeholder="First name"
              placeholderTextColor={Colors.textDisabled}
            />

            <Text style={styles.label}>Middle Name</Text>
            <TextInput
              style={styles.input}
              value={formData.middle_name}
              onChangeText={(text) => {
                const cleaned = text.replace(/[^A-Za-z\s.'-]/g, '');
                setFormData({ ...formData, middle_name: cleaned, name: [formData.first_name, cleaned, formData.last_name].filter(Boolean).join(' ') });
              }}
              placeholder="Middle name (optional)"
              placeholderTextColor={Colors.textDisabled}
            />

            <Text style={styles.label}>Last Name (As Per Passport) *</Text>
            <TextInput
              style={styles.input}
              value={formData.last_name}
              onChangeText={(text) => {
                const cleaned = text.replace(/[^A-Za-z\s.'-]/g, '');
                setFormData({ ...formData, last_name: cleaned, name: [formData.first_name, formData.middle_name, cleaned].filter(Boolean).join(' ') });
              }}
              placeholder="Last name"
              placeholderTextColor={Colors.textDisabled}
            />

            <Text style={styles.label}>Email *</Text>
            <TextInput
              style={styles.input}
              value={formData.email}
              onChangeText={(text) => setFormData({ ...formData, email: text })}
              placeholder="john@jewelry.ae"
              placeholderTextColor={Colors.textDisabled}
              keyboardType="email-address"
              autoCapitalize="none"
            />
            {formData.email.length > 0 && !formData.email.includes('@') && (
              <Text style={{ fontSize: 12, color: '#D97706', marginTop: 4 }}>Email must contain @</Text>
            )}

            {/* Profile Picture Upload */}
            <Text style={styles.label}>Profile Picture</Text>
            <View style={styles.profilePictureContainer}>
              {profilePicture ? (
                <View style={styles.profilePreviewContainer}>
                  <Image source={{ uri: profilePicture }} style={styles.profilePreview} />
                  <TouchableOpacity style={styles.removeImageBtn} onPress={removeImage}>
                    <Text style={{ fontSize: 24, color: Colors.error }}>❌</Text>
                  </TouchableOpacity>
                </View>
              ) : (
                <TouchableOpacity style={styles.uploadBtn} onPress={pickImage}>
                  <Text style={{ fontSize: 24, color: Colors.primary }}>📷</Text>
                  <Text style={styles.uploadBtnText}>Tap to Upload Photo</Text>
                  <Text style={styles.uploadBtnHint}>Max 500KB • Square crop</Text>
                </TouchableOpacity>
              )}
            </View>

            <Text style={styles.label}>Department *</Text>
            <View style={styles.departmentPicker}>
              {existingDepartments.length === 0 ? (
                <View style={styles.emptyNotice}>
                  <Text style={{ fontSize: 18, color: Colors.info }}>ℹ️</Text>
                  <Text style={styles.emptyNoticeText}>
                    No departments configured yet. Please add departments in HR → Departments.
                  </Text>
                </View>
              ) : (
                existingDepartments.map((dept) => (
                  <TouchableOpacity
                    key={dept}
                    style={[styles.pickerItem, formData.department === dept && styles.pickerItemActive]}
                    onPress={() => setFormData({ ...formData, department: dept })}
                  >
                    <Text style={[styles.pickerItemText, formData.department === dept && styles.pickerItemTextActive]}>
                      {dept}
                    </Text>
                  </TouchableOpacity>
                ))
              )}
            </View>
          </View>

          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Role</Text>
            <View style={styles.roleButtons}>
              {['employee', 'manager', 'director', 'hod'].map(role => (
                <TouchableOpacity
                  key={role}
                  style={[
                    styles.roleButton,
                    formData.role === role && styles.roleButtonActive,
                  ]}
                  onPress={() => setFormData({ ...formData, role })}
                >
                  <Text style={[
                    styles.roleButtonText,
                    formData.role === role && styles.roleButtonTextActive,
                  ]}>
                    {role.charAt(0).toUpperCase() + role.slice(1)}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
          </View>


          {formData.department && formData.department !== 'Retail Sales' && formData.role !== 'director' && (
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Head Office Hierarchy</Text>

              {formData.role === 'hod' ? (
                <View style={styles.infoBox}>
                  <Text style={{ fontSize: 20, color: Colors.info }}>ℹ️</Text>
                  <Text style={styles.infoText}>
                    HOD is under COO. No Manager/Director assignment needed.
                  </Text>
                </View>
              ) : (
                <>
                  <Text style={styles.label}>HOD *</Text>
                  <View style={styles.pickerContainer}>
                    {hods
                      .filter((h) => h.branch_id === 'HEAD_OFFICE')
                      .map((hod) => (
                        <TouchableOpacity
                          key={hod.id}
                          style={[
                            styles.pickerItem,
                            formData.hod_id === hod.employee_id && styles.pickerItemActive,
                          ]}
                          onPress={() => setFormData({ ...formData, hod_id: hod.employee_id })}
                        >
                          <Text
                            style={[
                              styles.pickerItemText,
                              formData.hod_id === hod.employee_id && styles.pickerItemTextActive,
                            ]}
                          >
                            {hod.name}
                          </Text>
                        </TouchableOpacity>
                      ))}
                  </View>

                  {formData.role === 'employee' && (
                    <>
                      <Text style={styles.label}>Manager *</Text>
                      <View style={styles.pickerContainer}>
                        {managers
                          .filter(
                            (m) => m.branch_id === 'HEAD_OFFICE' && (!formData.hod_id || m.hod_id === formData.hod_id)
                          )
                          .map((manager) => (
                            <TouchableOpacity
                              key={manager.id}
                              style={[
                                styles.pickerItem,
                                formData.manager_id === manager.employee_id && styles.pickerItemActive,
                              ]}
                              onPress={() => setFormData({ ...formData, manager_id: manager.employee_id })}
                            >
                              <Text
                                style={[
                                  styles.pickerItemText,
                                  formData.manager_id === manager.employee_id && styles.pickerItemTextActive,
                                ]}
                              >
                                {manager.name}
                              </Text>
                            </TouchableOpacity>
                          ))}
                      </View>
                    </>
                  )}
                </>
              )}
            </View>
          )}

          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Assignment</Text>

            <Text style={styles.label}>Branch {formData.role === 'employee' && '*'}</Text>
            <View style={styles.pickerContainer}>
              {branches.map(branch => (
                <TouchableOpacity
                  key={branch.id}
                  style={[
                    styles.pickerItem,
                    formData.branch_id === branch.branch_id && styles.pickerItemActive,
                  ]}
                  onPress={() => setFormData({ ...formData, branch_id: branch.branch_id })}
                >
                  <Text style={[
                    styles.pickerItemText,
                    formData.branch_id === branch.branch_id && styles.pickerItemTextActive,
                  ]}>
                    {branch.name}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            {formData.role === 'employee' && (
              <>
                <Text style={styles.label}>Director *</Text>
                <View style={styles.pickerContainer}>
                  {directors.filter(d => d.branch_id === formData.branch_id).map(director => (
                    <TouchableOpacity
                      key={director.id}
                      style={[
                        styles.pickerItem,
                        formData.director_id === director.employee_id && styles.pickerItemActive,
                      ]}
                      onPress={() => setFormData({ ...formData, director_id: director.employee_id })}
                    >
                      <Text style={[
                        styles.pickerItemText,
                        formData.director_id === director.employee_id && styles.pickerItemTextActive,
                      ]}>
                        {director.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <Text style={styles.label}>Manager *</Text>
                <View style={styles.pickerContainer}>
                  {managers.filter(m => m.branch_id === formData.branch_id).map(manager => (
                    <TouchableOpacity
                      key={manager.id}
                      style={[
                        styles.pickerItem,
                        formData.manager_id === manager.employee_id && styles.pickerItemActive,
                      ]}
                      onPress={() => setFormData({ ...formData, manager_id: manager.employee_id })}
                    >
                      <Text style={[
                        styles.pickerItemText,
                        formData.manager_id === manager.employee_id && styles.pickerItemTextActive,
                      ]}>
                        {manager.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </>
            )}
          </View>

          {/* Approval Chain - Custom Reviewers */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Approval Chain</Text>
            <Text style={[styles.infoText, { marginBottom: 8, color: Colors.textSecondary }]}>
              Define who will review this employee's performance forms
            </Text>
            
            {/* Auto-fill from Branch Button */}
            {formData.branch_id && (
              <TouchableOpacity 
                style={styles.autoFillBtn}
                onPress={autoFillApprovalChain}
              >
                <Text style={styles.autoFillBtnText}>
                  ⚡ Auto-fill from Branch
                </Text>
              </TouchableOpacity>
            )}

            <Text style={styles.label}>Reviewer 1 (First Level) *</Text>
            <View style={styles.pickerContainer}>
              <TouchableOpacity
                style={[styles.pickerItem, !formData.reviewer_1 && styles.pickerItemActive]}
                onPress={() => setFormData({ ...formData, reviewer_1: '' })}
              >
                <Text style={[styles.pickerItemText, !formData.reviewer_1 && styles.pickerItemTextActive]}>
                  None
                </Text>
              </TouchableOpacity>
              {allUsers
                .filter(u => u.employee_id !== formData.employee_id && u.role !== 'employee')
                .map(user => (
                  <TouchableOpacity
                    key={user.employee_id}
                    style={[
                      styles.pickerItem,
                      formData.reviewer_1 === user.employee_id && styles.pickerItemActive,
                    ]}
                    onPress={() => setFormData({ ...formData, reviewer_1: user.employee_id })}
                  >
                    <Text style={[
                      styles.pickerItemText,
                      formData.reviewer_1 === user.employee_id && styles.pickerItemTextActive,
                    ]}>
                      {user.name} ({user.role})
                    </Text>
                  </TouchableOpacity>
                ))}
            </View>

            <Text style={styles.label}>Reviewer 2 (Second Level)</Text>
            <View style={styles.pickerContainer}>
              <TouchableOpacity
                style={[styles.pickerItem, !formData.reviewer_2 && styles.pickerItemActive]}
                onPress={() => setFormData({ ...formData, reviewer_2: '' })}
              >
                <Text style={[styles.pickerItemText, !formData.reviewer_2 && styles.pickerItemTextActive]}>
                  None
                </Text>
              </TouchableOpacity>
              {allUsers
                .filter(u => u.employee_id !== formData.employee_id && u.employee_id !== formData.reviewer_1 && u.role !== 'employee')
                .map(user => (
                  <TouchableOpacity
                    key={user.employee_id}
                    style={[
                      styles.pickerItem,
                      formData.reviewer_2 === user.employee_id && styles.pickerItemActive,
                    ]}
                    onPress={() => setFormData({ ...formData, reviewer_2: user.employee_id })}
                  >
                    <Text style={[
                      styles.pickerItemText,
                      formData.reviewer_2 === user.employee_id && styles.pickerItemTextActive,
                    ]}>
                      {user.name} ({user.role})
                    </Text>
                  </TouchableOpacity>
                ))}
            </View>

            <Text style={styles.label}>Reviewer 3 (Final Level - Optional)</Text>
            <View style={styles.pickerContainer}>
              <TouchableOpacity
                style={[styles.pickerItem, !formData.reviewer_3 && styles.pickerItemActive]}
                onPress={() => setFormData({ ...formData, reviewer_3: '' })}
              >
                <Text style={[styles.pickerItemText, !formData.reviewer_3 && styles.pickerItemTextActive]}>
                  None
                </Text>
              </TouchableOpacity>
              {allUsers
                .filter(u => u.employee_id !== formData.employee_id && u.employee_id !== formData.reviewer_1 && u.employee_id !== formData.reviewer_2 && u.role !== 'employee')
                .map(user => (
                  <TouchableOpacity
                    key={user.employee_id}
                    style={[
                      styles.pickerItem,
                      formData.reviewer_3 === user.employee_id && styles.pickerItemActive,
                    ]}
                    onPress={() => setFormData({ ...formData, reviewer_3: user.employee_id })}
                  >
                    <Text style={[
                      styles.pickerItemText,
                      formData.reviewer_3 === user.employee_id && styles.pickerItemTextActive,
                    ]}>
                      {user.name} ({user.role})
                    </Text>
                  </TouchableOpacity>
                ))}
            </View>

            {/* Preview Approval Chain */}
            {(formData.reviewer_1 || formData.reviewer_2 || formData.reviewer_3) && (
              <View style={styles.approvalChainPreview}>
                <Text style={styles.approvalChainTitle}>📋 Approval Flow Preview</Text>
                <View style={styles.approvalChainFlow}>
                  {/* Employee */}
                  <View style={styles.approvalChainNode}>
                    <View style={[styles.approvalChainBadge, { backgroundColor: '#95A5A6' }]}>
                      <Text style={styles.approvalChainBadgeText}>👤</Text>
                    </View>
                    <Text style={styles.approvalChainNodeText}>{formData.name || 'Employee'}</Text>
                    <Text style={styles.approvalChainNodeRole}>EMPLOYEE</Text>
                  </View>
                  
                  {/* Arrow to Reviewer 1 */}
                  {formData.reviewer_1 && (
                    <>
                      <View style={styles.approvalChainArrow}>
                        <Text style={styles.approvalChainArrowText}>→</Text>
                      </View>
                      <View style={styles.approvalChainNode}>
                        <View style={[styles.approvalChainBadge, { backgroundColor: '#3498DB' }]}>
                          <Text style={styles.approvalChainBadgeText}>1️⃣</Text>
                        </View>
                        <Text style={styles.approvalChainNodeText}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_1)?.name || 'Reviewer 1'}
                        </Text>
                        <Text style={styles.approvalChainNodeRole}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_1)?.role?.toUpperCase() || 'REVIEWER'}
                        </Text>
                      </View>
                    </>
                  )}
                  
                  {/* Arrow to Reviewer 2 */}
                  {formData.reviewer_2 && (
                    <>
                      <View style={styles.approvalChainArrow}>
                        <Text style={styles.approvalChainArrowText}>→</Text>
                      </View>
                      <View style={styles.approvalChainNode}>
                        <View style={[styles.approvalChainBadge, { backgroundColor: '#9B59B6' }]}>
                          <Text style={styles.approvalChainBadgeText}>2️⃣</Text>
                        </View>
                        <Text style={styles.approvalChainNodeText}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_2)?.name || 'Reviewer 2'}
                        </Text>
                        <Text style={styles.approvalChainNodeRole}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_2)?.role?.toUpperCase() || 'REVIEWER'}
                        </Text>
                      </View>
                    </>
                  )}
                  
                  {/* Arrow to Reviewer 3 */}
                  {formData.reviewer_3 && (
                    <>
                      <View style={styles.approvalChainArrow}>
                        <Text style={styles.approvalChainArrowText}>→</Text>
                      </View>
                      <View style={styles.approvalChainNode}>
                        <View style={[styles.approvalChainBadge, { backgroundColor: '#E74C3C' }]}>
                          <Text style={styles.approvalChainBadgeText}>3️⃣</Text>
                        </View>
                        <Text style={styles.approvalChainNodeText}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_3)?.name || 'Reviewer 3'}
                        </Text>
                        <Text style={styles.approvalChainNodeRole}>
                          {allUsers.find(u => u.employee_id === formData.reviewer_3)?.role?.toUpperCase() || 'REVIEWER'}
                        </Text>
                      </View>
                    </>
                  )}
                  
                  {/* Final - Completed */}
                  <View style={styles.approvalChainArrow}>
                    <Text style={styles.approvalChainArrowText}>→</Text>
                  </View>
                  <View style={styles.approvalChainNode}>
                    <View style={[styles.approvalChainBadge, { backgroundColor: '#27AE60' }]}>
                      <Text style={styles.approvalChainBadgeText}>✅</Text>
                    </View>
                    <Text style={styles.approvalChainNodeText}>Completed</Text>
                    <Text style={styles.approvalChainNodeRole}>APPROVED</Text>
                  </View>
                </View>
              </View>
            )}
          </View>

          <View style={styles.infoBox}>
            <Text style={{ fontSize: 20, color: Colors.info }}>ℹ️</Text>
            <Text style={styles.infoText}>Default password: test123</Text>
          </View>

          <TouchableOpacity
            style={[styles.createButton, loading && styles.createButtonDisabled]}
            onPress={handleCreate}
            disabled={loading}
          >
            <Text style={styles.createButtonText}>
              {loading ? 'Creating...' : 'Create User'}
            </Text>
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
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
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    marginRight: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  keyboardView: {
    flex: 1,
  },
  scrollView: {
    flex: 1,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  section: {
    paddingHorizontal: 24,
    paddingVertical: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.primary,
    marginBottom: 16,
  },
  label: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 8,
    marginTop: 12,
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    color: Colors.textPrimary,
    fontSize: 16,
  },
  // Department selection (master list)
  departmentPicker: {
    gap: 8,
  },
  emptyNotice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  emptyNoticeText: {
    flex: 1,
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  roleButtons: {
    flexDirection: 'row',
    gap: 8,
  },
  roleButton: {
    flex: 1,
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  roleButtonActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  roleButtonText: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
  },
  roleButtonTextActive: {
    color: Colors.white,
  },
  pickerContainer: {
    gap: 8,
  },
  pickerItem: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
  },
  pickerItemActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  pickerItemText: {
    color: Colors.textPrimary,
    fontSize: 14,
  },
  pickerItemTextActive: {
    color: Colors.white,
    fontWeight: '600',
  },
  infoBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    padding: 12,
    borderRadius: 8,
    marginHorizontal: 24,
    marginVertical: 16,
    gap: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  infoText: {
    color: Colors.info,
    fontSize: 13,
  },
  createButton: {
    backgroundColor: Colors.primary,
    marginHorizontal: 24,
    marginVertical: 24,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  createButtonDisabled: {
    opacity: 0.6,
  },
  createButtonText: {
    color: Colors.white,
    fontSize: 18,
    fontWeight: 'bold',
  },
  // Profile Picture Styles
  profilePictureContainer: {
    marginTop: 8,
    marginBottom: 8,
  },
  profilePreviewContainer: {
    position: 'relative',
    alignSelf: 'flex-start',
  },
  profilePreview: {
    width: 120,
    height: 120,
    borderRadius: 60,
    borderWidth: 3,
    borderColor: Colors.primary,
  },
  removeImageBtn: {
    position: 'absolute',
    top: -4,
    right: -4,
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
  },
  uploadBtn: {
    width: 120,
    height: 120,
    borderRadius: 60,
    borderWidth: 2,
    borderColor: Colors.border,
    borderStyle: 'dashed',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
  },
  uploadBtnText: {
    color: Colors.primary,
    fontSize: 12,
    fontWeight: '600',
    marginTop: 4,
    textAlign: 'center',
  },
  uploadBtnHint: {
    color: Colors.textDisabled,
    fontSize: 10,
    marginTop: 2,
  },
  autoFillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.info,
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginBottom: 16,
  },
  autoFillBtnText: {
    color: Colors.white,
    fontSize: 13,
    fontWeight: '600',
  },
  // Approval Chain Preview Styles
  approvalChainPreview: {
    marginTop: 24,
    backgroundColor: '#F8F9FA',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  approvalChainTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
    textAlign: 'center',
  },
  approvalChainFlow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  approvalChainNode: {
    alignItems: 'center',
    minWidth: 80,
    padding: 8,
  },
  approvalChainBadge: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 6,
  },
  approvalChainBadgeText: {
    fontSize: 18,
  },
  approvalChainNodeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
    maxWidth: 80,
  },
  approvalChainNodeRole: {
    fontSize: 9,
    color: Colors.textSecondary,
    marginTop: 2,
    textAlign: 'center',
  },
  approvalChainArrow: {
    paddingHorizontal: 4,
  },
  approvalChainArrowText: {
    fontSize: 20,
    color: Colors.primary,
    fontWeight: 'bold',
  },
});