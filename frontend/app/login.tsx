import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  Alert,
  ActivityIndicator,
  Image,
  Modal,
} from 'react-native';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { authAPI, checkServerHealth, api } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { getPendingLogoutReason, clearPendingLogoutReason } from '../services/logoutReason';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../constants/Colors';
import { Ionicons } from '@expo/vector-icons';

// Password strength indicator component
const PasswordStrengthIndicator = ({ password }: { password: string }) => {
  const checks = {
    length: password.length >= 8,
    uppercase: /[A-Z]/.test(password),
    lowercase: /[a-z]/.test(password),
    number: /\d/.test(password),
    special: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(password),
  };
  
  const passedCount = Object.values(checks).filter(Boolean).length;
  const strength = passedCount <= 2 ? 'weak' : passedCount <= 4 ? 'medium' : 'strong';
  const strengthColor = strength === 'weak' ? '#dc2626' : strength === 'medium' ? '#f59e0b' : '#10b981';
  
  return (
    <View style={strengthStyles.container}>
      <View style={strengthStyles.barContainer}>
        <View style={[strengthStyles.bar, { backgroundColor: passedCount >= 1 ? strengthColor : '#e5e7eb' }]} />
        <View style={[strengthStyles.bar, { backgroundColor: passedCount >= 3 ? strengthColor : '#e5e7eb' }]} />
        <View style={[strengthStyles.bar, { backgroundColor: passedCount >= 5 ? strengthColor : '#e5e7eb' }]} />
      </View>
      <Text style={[strengthStyles.label, { color: strengthColor }]}>
        {strength.charAt(0).toUpperCase() + strength.slice(1)}
      </Text>
      <View style={strengthStyles.checkList}>
        <Text style={[strengthStyles.check, checks.length && strengthStyles.checkPassed]}>
          {checks.length ? '✓' : '○'} At least 8 characters
        </Text>
        <Text style={[strengthStyles.check, checks.uppercase && strengthStyles.checkPassed]}>
          {checks.uppercase ? '✓' : '○'} One uppercase letter
        </Text>
        <Text style={[strengthStyles.check, checks.lowercase && strengthStyles.checkPassed]}>
          {checks.lowercase ? '✓' : '○'} One lowercase letter
        </Text>
        <Text style={[strengthStyles.check, checks.number && strengthStyles.checkPassed]}>
          {checks.number ? '✓' : '○'} One number
        </Text>
        <Text style={[strengthStyles.check, checks.special && strengthStyles.checkPassed]}>
          {checks.special ? '✓' : '○'} One special character (!@#$%^&*)
        </Text>
      </View>
    </View>
  );
};

const strengthStyles = StyleSheet.create({
  container: { marginTop: 8 },
  barContainer: { flexDirection: 'row', gap: 4, marginBottom: 4 },
  bar: { flex: 1, height: 4, borderRadius: 2 },
  label: { fontSize: 12, fontWeight: '600', marginBottom: 8 },
  checkList: { gap: 2 },
  check: { fontSize: 11, color: '#9ca3af' },
  checkPassed: { color: '#10b981' },
});

export default function Login() {
  const router = useRouter();
  const setUser = useAuthStore((state) => state.setUser);
  const setPermissions = useAuthStore((state) => state.setPermissions);
  const resetLogoutFlag = useAuthStore((state) => state.resetLogoutFlag);
  const setSessionStamp = useAuthStore((state) => state.setSessionStamp);
  const [employeeId, setEmployeeId] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [serverStatus, setServerStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [errorMessage, setErrorMessage] = useState('');
  // One-time note when the app auto/forced-logged the user out (v213.139).
  // Primary = module-level pending reason captured at mount via useState
  // initializer (survives logout()'s storage clear, navigation + remounts).
  // Fallbacks = URL ?reason= param and the in-memory store flag.
  const [pendingReason] = useState<string>(() => getPendingLogoutReason() || '');
  const params = useLocalSearchParams();
  const storeReason = useAuthStore((state) => state.logoutReason);
  const reasonParam = typeof params.reason === 'string'
    ? params.reason
    : (Array.isArray(params.reason) ? params.reason[0] : '');
  const logoutReason = pendingReason || reasonParam || storeReason || '';
  const logoutNote = logoutReason === 'inactivity'
    ? 'You were signed out after 60 minutes of inactivity. Please log in again.'
    : logoutReason === 'forced'
    ? 'Your session has ended. Please log in again with your password.'
    : '';
  
  // Password change modal state
  const [showPasswordChangeModal, setShowPasswordChangeModal] = useState(false);
  const [pendingUser, setPendingUser] = useState<any>(null);
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState('');
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  // Dynamic greeting based on UAE time (GMT+4)
  const getGreeting = () => {
    const uaeHour = new Date(new Date().getTime() + (4 * 60 * 60 * 1000)).getUTCHours();
    if (uaeHour < 12) return 'Good Morning';
    if (uaeHour < 17) return 'Good Afternoon';
    return 'Good Evening';
  };


  // Check server status on mount with retry
  useEffect(() => {
    let isMounted = true;
    let retryCount = 0;
    const maxRetries = 3;
    
    const checkServer = async () => {
      if (!isMounted) return;
      setServerStatus('checking');
      
      const isHealthy = await checkServerHealth();
      
      if (!isMounted) return;
      
      if (isHealthy) {
        setServerStatus('online');
      } else if (retryCount < maxRetries) {
        // Retry after 2 seconds
        retryCount++;
        console.log(`Health check failed, retrying (${retryCount}/${maxRetries})...`);
        setTimeout(checkServer, 2000);
      } else {
        setServerStatus('offline');
      }
    };
    
    checkServer();
    
    return () => {
      isMounted = false;
    };
  }, []);

  // Web only: remove the browser's default black focus outline on inputs and
  // hide the native password "reveal" / autofill icons (we provide our own eye
  // toggle), so the password field looks clean instead of a black box + extra icon.
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const id = 'nishka-input-clean-css';
    if (document.getElementById(id)) return;
    const style = document.createElement('style');
    style.id = id;
    style.textContent = `
      input:focus, input:focus-visible { outline: none !important; box-shadow: none !important; }
      input::-ms-reveal, input::-ms-clear { display: none !important; }
      input::-webkit-credentials-auto-fill-button,
      input::-webkit-contacts-auto-fill-button,
      input::-webkit-strong-password-auto-fill-button { visibility: hidden !important; display: none !important; pointer-events: none; }
    `;
    document.head.appendChild(style);
  }, []);

  // Manual retry function
  const handleRetryConnection = async () => {  setServerStatus('checking');
    const isHealthy = await checkServerHealth();
    setServerStatus(isHealthy ? 'online' : 'offline');
  };

  const handleLogin = async () => {
    setErrorMessage('');
    
    if (!employeeId || !password) {
      setErrorMessage('Please enter employee ID and password');
      return;
    }
    
    // Validate employee ID: 3-4 digits only (except superadmin)
    if (employeeId.toLowerCase() !== 'superadmin' && !/^\d{3,4}$/.test(employeeId)) {
      setErrorMessage('Employee ID must be 3 to 4 digits (numbers only)');
      return;
    }

    // Re-check server status if offline
    if (serverStatus === 'offline') {
      const isHealthy = await checkServerHealth();
      if (!isHealthy) {
        setErrorMessage('Server is not responding. Please try again in a moment.');
        return;
      }
      setServerStatus('online');
    }

    setLoading(true);
    try {
      // Reset logout flag before attempting login
      resetLogoutFlag();
      
      const response = await authAPI.login(employeeId, password);
      
      // Check if password change is required
      if (response.data.must_change_password) {
        setPendingUser(response.data.user);
        setShowPasswordChangeModal(true);
        setLoading(false);
        return;
      }
      
      await setSessionStamp(response.data?.session_policy?.force_logout_at || null);
      await setUser(response.data.user);
      useAuthStore.getState().setLogoutReason(null);
      clearPendingLogoutReason();
      
      // Fetch user's RBAC permissions
      try {
        const rbacRes = await api.get(`/user-rbac/${response.data.user.employee_id}`);
        if (rbacRes.data?.effective_permissions) {
          setPermissions(rbacRes.data.effective_permissions);
        }
      } catch (e) {
        console.log('Could not fetch RBAC permissions:', e);
      }
      
      console.log('Login: Success, navigating to tabs...');
      
      router.replace('/(tabs)');
    } catch (error: any) {
      console.error('Login error:', error);
      
      let message = 'Login failed. Please try again.';
      
      if (error.response?.data?.detail) {
        message = error.response.data.detail;
      } else if (error.message?.includes('Server is not responding')) {
        message = error.message;
        setServerStatus('offline');
      } else if (!error.response) {
        message = 'Network error. Please check your connection.';
        setServerStatus('offline');
      }
      
      setErrorMessage(message);
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChange = async () => {
    setPasswordError('');
    
    if (!newPassword || !confirmPassword) {
      setPasswordError('Please fill in all fields');
      return;
    }
    
    if (newPassword !== confirmPassword) {
      setPasswordError('Passwords do not match');
      return;
    }
    
    // Validate password strength
    const checks = {
      length: newPassword.length >= 8,
      uppercase: /[A-Z]/.test(newPassword),
      lowercase: /[a-z]/.test(newPassword),
      number: /\d/.test(newPassword),
      special: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(newPassword),
    };
    
    if (!Object.values(checks).every(Boolean)) {
      setPasswordError('Password does not meet all requirements');
      return;
    }
    
    setChangingPassword(true);
    try {
      await api.post('/password/change', {
        employee_id: pendingUser.employee_id,
        new_password: newPassword
      });
      
      // Password changed successfully, complete login
      try { const p = await api.get('/auth/session-policy'); await setSessionStamp(p.data?.force_logout_at || null); } catch {}
      await setUser(pendingUser);
      setShowPasswordChangeModal(false);
      router.replace('/(tabs)');
    } catch (error: any) {
      console.error('Password change error:', error);
      const detail = error.response?.data?.detail;
      if (typeof detail === 'object' && detail.errors) {
        setPasswordError(detail.errors.join(', '));
      } else {
        setPasswordError(detail || 'Failed to change password');
      }
    } finally {
      setChangingPassword(false);
    }
  };

  const retryConnection = async () => {
    setServerStatus('checking');
    setErrorMessage('');
    const isHealthy = await checkServerHealth();
    setServerStatus(isHealthy ? 'online' : 'offline');
    if (!isHealthy) {
      setErrorMessage('Server is still not responding. Please wait and try again.');
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={styles.keyboardView}
      >
        <ScrollView
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
          bounces={false}
        >
          <View style={styles.header}>
            <View style={styles.logoContainer}>
              <Image 
                source={require('../assets/images/nishka_logo.png')} 
                style={styles.logoImage}
                resizeMode="contain"
              />
              <Text style={styles.brandName}>Nishka One</Text>
              <Text style={styles.brandTagline}>Simply Seamless</Text>
            </View>
            <Text style={styles.title}>{getGreeting()}</Text>
            <Text style={styles.subtitle}>Ready to shine?</Text>
          </View>

          {/* Server Status Indicator */}
          {serverStatus !== 'online' && (
            <View style={[
              styles.statusBanner,
              serverStatus === 'checking' ? styles.statusChecking : styles.statusOffline
            ]}>
              {serverStatus === 'checking' ? (
                <>
                  <ActivityIndicator size="small" color="#FFF" />
                  <Text style={styles.statusText}>Connecting to server...</Text>
                </>
              ) : (
                <>
                  <Text style={styles.statusText}>Server offline</Text>
                  <TouchableOpacity onPress={retryConnection} style={styles.retryBtn}>
                    <Text style={styles.retryBtnText}>Retry</Text>
                  </TouchableOpacity>
                </>
              )}
            </View>
          )}

          {/* Auto/forced-logout note */}
          {logoutNote ? (
            <View style={styles.noteBanner}>
              <Text style={styles.noteText} data-testid="logout-note">{logoutNote}</Text>
            </View>
          ) : null}

          {/* Error Message */}
          {errorMessage ? (
            <View style={styles.errorBanner}>
              <Text style={styles.errorText}>{errorMessage}</Text>
            </View>
          ) : null}

          <View style={styles.form}>
            <View style={styles.inputContainer}>
              <Ionicons name="person-outline" size={24} color={Colors.textPrimary} />
              <TextInput
                style={styles.input}
                placeholder="Your ID"
                placeholderTextColor={Colors.textDisabled}
                value={employeeId}
                onChangeText={(text) => {
                  // Allow only digits, max 4 characters (exception for 'superadmin')
                  const cleaned = text.replace(/[^0-9]/g, '');
                  // If user types 'superadmin', allow it through
                  if (text.toLowerCase().startsWith('s') || employeeId.toLowerCase().startsWith('s')) {
                    setEmployeeId(text);
                  } else {
                    setEmployeeId(cleaned.slice(0, 4));
                  }
                  setErrorMessage('');
                }}
                autoCapitalize="none"
                keyboardType="default"
                maxLength={10}
                editable={!loading}
                onSubmitEditing={() => {/* Focus password field */}}
                data-testid="employee-id-input"
              />
            </View>

            <View style={styles.inputContainer}>
              <Ionicons name="lock-closed-outline" size={24} color={Colors.textPrimary} />
              <TextInput
                style={styles.input}
                placeholder="Password"
                placeholderTextColor={Colors.textDisabled}
                value={password}
                onChangeText={(text) => {
                  setPassword(text);
                  setErrorMessage('');
                }}
                secureTextEntry={!showPassword}
                editable={!loading}
                onSubmitEditing={handleLogin}
              />
              <TouchableOpacity onPress={() => setShowPassword(!showPassword)} data-testid="toggle-password" style={{ padding: 4 }}>
                <Ionicons name={showPassword ? 'eye-off-outline' : 'eye-outline'} size={22} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>

            <TouchableOpacity
              style={[
                styles.loginButton, 
                loading && styles.loginButtonDisabled,
                serverStatus === 'offline' && styles.loginButtonWarning
              ]}
              onPress={handleLogin}
              disabled={loading || serverStatus === 'checking'}
              accessibilityRole="button"
              testID="login-button"
              data-testid="login-button"
            >
              {loading ? (
                <ActivityIndicator color={Colors.white} />
              ) : (
                <Text style={styles.loginButtonText}>
                  {serverStatus === 'offline' ? 'Try Again' : 'Enter the Hub'}
                </Text>
              )}
            </TouchableOpacity>
          </View>

          <Text style={styles.footer}>© 2026 Nishka</Text>
        </ScrollView>
      </KeyboardAvoidingView>

      {/* Password Change Modal */}
      <Modal
        visible={showPasswordChangeModal}
        animationType="slide"
        transparent={true}
        onRequestClose={() => {}}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>🔐 Change Password Required</Text>
              <Text style={styles.modalSubtitle}>
                Your password has been reset. Please create a new password to continue.
              </Text>
            </View>

            {passwordError ? (
              <View style={styles.errorBanner}>
                <Text style={styles.errorText}>{passwordError}</Text>
              </View>
            ) : null}

            <View style={styles.modalForm}>
              <Text style={styles.inputLabel}>New Password</Text>
              <View style={styles.inputContainer}>
                <Ionicons name="key-outline" size={24} color={Colors.textPrimary} />
                <TextInput
                  style={styles.input}
                  placeholder="Enter new password"
                  placeholderTextColor={Colors.textDisabled}
                  value={newPassword}
                  onChangeText={setNewPassword}
                  secureTextEntry={!showNewPassword}
                  editable={!changingPassword}
                />
                <TouchableOpacity onPress={() => setShowNewPassword(!showNewPassword)} data-testid="toggle-new-password" style={{ padding: 4 }}>
                  <Ionicons name={showNewPassword ? 'eye-off-outline' : 'eye-outline'} size={20} color={Colors.textPrimary} />
                </TouchableOpacity>
              </View>
              
              {newPassword.length > 0 && (
                <PasswordStrengthIndicator password={newPassword} />
              )}

              <Text style={[styles.inputLabel, { marginTop: 16 }]}>Confirm Password</Text>
              <View style={styles.inputContainer}>
                <Ionicons name="key-outline" size={24} color={Colors.textPrimary} />
                <TextInput
                  style={styles.input}
                  placeholder="Confirm new password"
                  placeholderTextColor={Colors.textDisabled}
                  value={confirmPassword}
                  onChangeText={setConfirmPassword}
                  secureTextEntry={!showConfirmPassword}
                  editable={!changingPassword}
                />
                <TouchableOpacity onPress={() => setShowConfirmPassword(!showConfirmPassword)} data-testid="toggle-confirm-password" style={{ padding: 4 }}>
                  <Ionicons name={showConfirmPassword ? 'eye-off-outline' : 'eye-outline'} size={20} color={Colors.textPrimary} />
                </TouchableOpacity>
              </View>
              
              {confirmPassword.length > 0 && newPassword !== confirmPassword && (
                <Text style={styles.mismatchError}>Passwords do not match</Text>
              )}

              <TouchableOpacity
                style={[styles.loginButton, changingPassword && styles.loginButtonDisabled]}
                onPress={handlePasswordChange}
                disabled={changingPassword}
              >
                {changingPassword ? (
                  <ActivityIndicator color={Colors.white} />
                ) : (
                  <Text style={styles.loginButtonText}>Set New Password</Text>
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
    backgroundColor: Colors.background,
  },
  keyboardView: {
    flex: 1,
  },
  scrollContent: {
    flexGrow: 1,
    justifyContent: 'center',
    paddingHorizontal: 24,
    paddingVertical: 12,
  },
  header: {
    alignItems: 'center',
    marginBottom: 18,
  },
  logoContainer: {
    alignItems: 'center',
    marginBottom: 8,
  },
  logoImage: {
    width: 84,
    height: 84,
    marginBottom: 10,
  },
  brandName: {
    fontSize: 22,
    fontWeight: '600',
    color: Colors.primary,
    letterSpacing: 1,
  },
  brandTagline: {
    fontSize: 12,
    color: Colors.dustyLavender,
    letterSpacing: 0.5,
    marginTop: 4,
  },
  title: {
    fontSize: 20,
    fontWeight: '600',
    color: Colors.primary,
    marginTop: 12,
  },
  subtitle: {
    fontSize: 13,
    color: Colors.dustyLavender,
    marginTop: 4,
  },
  // Status banner styles
  statusBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
    gap: 8,
  },
  statusChecking: {
    backgroundColor: '#3498db',
  },
  statusOffline: {
    backgroundColor: '#e74c3c',
  },
  statusText: {
    color: '#FFF',
    fontSize: 14,
    fontWeight: '500',
  },
  retryBtn: {
    backgroundColor: 'rgba(255,255,255,0.2)',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 4,
    marginLeft: 8,
  },
  retryBtnText: {
    color: '#FFF',
    fontSize: 12,
    fontWeight: '600',
  },
  noteBanner: {
    backgroundColor: '#FEF3C7',
    borderWidth: 1,
    borderColor: '#FCD34D',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
  },
  noteText: {
    color: '#92400E',
    fontSize: 13,
    textAlign: 'center',
  },
  // Error banner
  errorBanner: {
    backgroundColor: '#fdf2f2',
    borderWidth: 1,
    borderColor: '#fca5a5',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
  },
  errorText: {
    color: '#dc2626',
    fontSize: 14,
    textAlign: 'center',
  },
  form: {
    width: '100%',
  },
  inputContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    paddingHorizontal: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  inputIcon: {
    marginRight: 12,
    fontSize: 18,
  },
  input: {
    flex: 1,
    height: 48,
    color: Colors.textPrimary,
    fontSize: 15,
  },
  inputLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 6,
  },
  loginButton: {
    backgroundColor: Colors.primary,
    height: 50,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 6,
    cursor: 'pointer',
    shadowColor: Colors.primary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 4,
  },
  loginButtonDisabled: {
    opacity: 0.6,
  },
  loginButtonWarning: {
    backgroundColor: '#e67e22',
  },
  loginButtonText: {
    color: Colors.white,
    fontSize: 17,
    fontWeight: 'bold',
  },
  footer: {
    textAlign: 'center',
    color: Colors.textDisabled,
    marginTop: 16,
    fontSize: 11,
  },
  // Modal styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    width: '100%',
    maxWidth: 400,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.25,
    shadowRadius: 12,
    elevation: 8,
  },
  modalHeader: {
    alignItems: 'center',
    marginBottom: 24,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  modalSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 8,
    lineHeight: 20,
  },
  modalForm: {
    width: '100%',
  },
  mismatchError: {
    fontSize: 12,
    color: '#dc2626',
    marginTop: 4,
  },
});