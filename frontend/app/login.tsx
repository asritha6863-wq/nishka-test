import React, { useState, useEffect, useRef } from 'react';
import { CapsLockHint } from '../components/CapsLockHint';
import { useCapsLock } from '../hooks/useCapsLock';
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
import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  isBiometricSupported, isBiometricEnabled, getBiometryLabel,
  enableBiometric, disableBiometric, authenticateBiometric,
} from '../services/biometric';
import { registerTrustedDevice, deviceLogin, getDeviceId } from '../services/device';
import { setToken } from '../services/authToken';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../constants/Colors';
import { Ionicons } from '@expo/vector-icons';
import { PasswordStrengthIndicator } from '../components/auth/PasswordStrengthIndicator';
import { ForgotPassword } from '../components/auth/ForgotPassword';
import { CodeStep } from '../components/auth/CodeStep';

// Password strength indicator component
export default function Login() {
  const router = useRouter();
  // pt.346 — a one-tap sign link (/sign?t=…) opened while logged out resumes after login
  const goAfterLogin = async () => {
    let route = '';
    try { route = (await AsyncStorage.getItem('post_login_route')) || ''; if (route) await AsyncStorage.removeItem('post_login_route'); } catch {}
    router.replace((route && route.startsWith('/') ? route : '/(tabs)') as any);
  };
  const setUser = useAuthStore((state) => state.setUser);
  const setPermissions = useAuthStore((state) => state.setPermissions);
  const resetLogoutFlag = useAuthStore((state) => state.resetLogoutFlag);
  const setSessionStamp = useAuthStore((state) => state.setSessionStamp);
  const [employeeId, setEmployeeId] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const caps = useCapsLock();  // pt.408 — Caps Lock is a keyboard-wide state: one hook serves every password box here
  const [serverStatus, setServerStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [errorMessage, setErrorMessage] = useState('');
  const [lockedOut, setLockedOut] = useState(false);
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
    : logoutReason === 'expired'
    ? 'Your session has expired. Please log in again.'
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

  // --- Mobile login additions ---
  const [loginMode, setLoginMode] = useState<'password' | 'otp'>('password');
  const [forgot, setForgot] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  // OTP flow
  const [otpId, setOtpId] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpStep, setOtpStep] = useState<'enter-id' | 'enter-code'>('enter-id');
  const [otpInfo, setOtpInfo] = useState<any>(null);
  const [otpLoading, setOtpLoading] = useState(false);
  const [resendIn, setResendIn] = useState(0);
  const resendTimerRef = useRef<any>(null);
  // pt.529 — sign-in code step (admin-portal people / admins after the password; Face ID phones once a week)
  const [codeInfo, setCodeInfo] = useState<any>(null);
  // Biometric (native only)
  const [bioEnabled, setBioEnabled] = useState(false);
  const [bioLabel, setBioLabel] = useState('Biometrics');

  // On mount: detect biometric availability + prefill last-used Employee ID.
  useEffect(() => { getDeviceId().catch(() => {}); }, []);

  useEffect(() => {
    (async () => {
      try {
        const enabled = await isBiometricEnabled();
        setBioEnabled(enabled);
        if (enabled) setBioLabel(await getBiometryLabel());
        const lastId = await AsyncStorage.getItem('last_login_id');
        if (lastId && (/^\d{3,4}$/.test(lastId) || lastId.toLowerCase() === 'superadmin')) {
          setEmployeeId(lastId);
          setOtpId(lastId);
        }
      } catch {}
    })();
    return () => { if (resendTimerRef.current) clearInterval(resendTimerRef.current); };
  }, []);

  const startResendTimer = (secs: number) => {
    setResendIn(secs);
    if (resendTimerRef.current) clearInterval(resendTimerRef.current);
    resendTimerRef.current = setInterval(() => {
      setResendIn((s) => {
        if (s <= 1) { clearInterval(resendTimerRef.current); return 0; }
        return s - 1;
      });
    }, 1000);
  };

  // Offer to enable biometric quick-login after a successful sign-in (native only).
  const offerEnableBiometric = async (employeeId: string) => {
    if (Platform.OS === 'web') return;
    try {
      const supported = await isBiometricSupported();
      const already = await isBiometricEnabled();
      if (already) { try { await registerTrustedDevice(employeeId); } catch {} return; }
      if (!supported) return;
      const label = await getBiometryLabel();
      await new Promise<void>((resolve) => {
        Alert.alert(
          `Enable ${label} login?`,
          `Sign in faster next time using ${label} on this device.`,
          [
            { text: 'Not now', style: 'cancel', onPress: () => resolve() },
            { text: 'Enable', onPress: async () => { try { const ok = await enableBiometric(employeeId); if (ok) await registerTrustedDevice(employeeId); } catch {} resolve(); } },
          ],
          { cancelable: true, onDismiss: () => resolve() }
        );
      });
    } catch {}
  };

  // Shared post-login: session stamp, user, RBAC, remember-me, biometric offer, navigate.
  const finalizeLogin = async (user: any, sessionPolicy: any, rememberVal?: string) => {
    await setSessionStamp(sessionPolicy?.force_logout_at || null);
    await setUser(user);
    useAuthStore.getState().setLogoutReason(null);
    clearPendingLogoutReason();
    try {
      const rbacRes = await api.get(`/user-rbac/${user.employee_id}`);
      if (rbacRes.data?.effective_permissions) setPermissions(rbacRes.data.effective_permissions);
    } catch (e) {
      console.log('Could not fetch RBAC permissions:', e);
    }
    try {
      if (rememberMe && rememberVal) {
        const isId = /^\d{3,4}$/.test(rememberVal) || rememberVal.toLowerCase() === 'superadmin';
        if (isId) await AsyncStorage.setItem('last_login_id', rememberVal);
        else await AsyncStorage.setItem('last_login_mobile', rememberVal);
      } else if (!rememberMe) {
        await AsyncStorage.multiRemove(['last_login_id', 'last_login_mobile']);
      }
    } catch {}
    await offerEnableBiometric(user.employee_id);
    goAfterLogin();
  };

  const handleSendOtp = async () => {
    setErrorMessage('');
    const id = otpId.trim();
    if (!id) { setErrorMessage('Enter your Employee ID'); return; }
    if (id.toLowerCase() !== 'superadmin' && !/^\d{3,4}$/.test(id)) {
      setErrorMessage('Employee ID must be 3 to 4 digits (numbers only)');
      return;
    }
    setOtpLoading(true);
    try {
      const res = await authAPI.requestOtp(id);
      setOtpInfo(res.data);
      setOtpStep('enter-code');
      startResendTimer(45);
      if (res.data?.dev_otp) setOtpCode(res.data.dev_otp); // preview convenience only
    } catch (error: any) {
      setErrorMessage(error.response?.data?.detail || 'Could not send the code. Please try again.');
    } finally {
      setOtpLoading(false);
    }
  };

  const handleVerifyOtp = async () => {
    setErrorMessage('');
    if (!otpCode.trim()) { setErrorMessage('Enter the 6-digit code'); return; }
    setOtpLoading(true);
    try {
      resetLogoutFlag();
      const res = await authAPI.verifyOtp(otpId.trim(), otpCode.trim());
      if (res.data?.access_token) await setToken(res.data.access_token);
      if (res.data?.must_change_password) {
        setPendingUser(res.data.user);
        setShowPasswordChangeModal(true);
        setOtpLoading(false);
        return;
      }
      await finalizeLogin(res.data.user, res.data?.session_policy, otpId.trim());
    } catch (error: any) {
      setErrorMessage(error.response?.data?.detail || 'Verification failed. Please try again.');
    } finally {
      setOtpLoading(false);
    }
  };

  const handleBiometricLogin = async () => {
    setErrorMessage('');
    const r = await authenticateBiometric();
    if (!r.success || !r.employeeId) return;
    setLoading(true);
    try {
      resetLogoutFlag();
      // The device proves itself to the server (device id + secret handed out at
      // enrolment) and receives a real session token — a remote revoke from
      // Profile → Trusted Devices is enforced here.
      const dl = await deviceLogin(r.employeeId);
      if (!dl.ok) {
        if (dl.code === 'device_revoked' || dl.code === 'device_secret_invalid' || dl.status === 403) {
          await disableBiometric();
          setBioEnabled(false);
        }
        setErrorMessage(dl.message || 'Quick sign-in failed. Please use your password.');
        setLoading(false);
        return;
      }
      if (dl.data?.otp_required) { setCodeInfo(dl.data); setLoading(false); return; }
      await finishBiometric(dl.data);
    } catch (e) {
      setErrorMessage('Quick sign-in failed. Please use your password.');
    } finally {
      setLoading(false);
    }
  };

  // Face ID sign-in (straight, or after the weekly code): session → user → RBAC → home.
  const finishBiometric = async (data: any) => {
      if (data?.must_change_password) {
        setPendingUser(data.user);
        setShowPasswordChangeModal(true);
        return;
      }
      const u = data.user;
      const pRes = { data: data.session_policy };
      const user = {
        id: u.id || u._id || '',
        employee_id: u.employee_id,
        name: u.name,
        email: u.work_email || u.email || u.personal_email || '',
        work_email: u.work_email,
        personal_email: u.personal_email,
        role: u.role,
        department: u.department,
        branch_id: u.branch_id,
        designation: u.designation,
        profile_picture: u.profile_picture,
      };
      await setSessionStamp(pRes.data?.force_logout_at || null);
      await setUser(user);
      useAuthStore.getState().setLogoutReason(null);
      clearPendingLogoutReason();
      try {
        const rbacRes = await api.get(`/user-rbac/${user.employee_id}`);
        if (rbacRes.data?.effective_permissions) setPermissions(rbacRes.data.effective_permissions);
      } catch {}
      goAfterLogin();
  };

  const handleCodeVerified = async (data: any) => {
    const purpose = codeInfo?.purpose;
    if (data?.access_token) await setToken(data.access_token);
    setCodeInfo(null);
    if (purpose === 'device') { await finishBiometric(data); return; }
    if (data?.must_change_password) { setPendingUser(data.user); setShowPasswordChangeModal(true); return; }
    await finalizeLogin(data.user, data?.session_policy, employeeId);
  };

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

  const loginBusy = useRef(false);  // pt.529c — Enter key + button tap must not send two codes
  const handleLogin = async () => {
    if (loginBusy.current) return;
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
    loginBusy.current = true;
    try {
      // Reset logout flag before attempting login
      resetLogoutFlag();
      
      const response = await authAPI.login(employeeId, password);
      if (response.data?.otp_required) { setCodeInfo(response.data); setLoading(false); return; }
      if (response.data?.access_token) await setToken(response.data.access_token);
      
      // Check if password change is required
      if (response.data.must_change_password) {
        setPendingUser(response.data.user);
        setShowPasswordChangeModal(true);
        setLoading(false);
        return;
      }
      
      await finalizeLogin(response.data.user, response.data?.session_policy, employeeId);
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
      setLockedOut(error.response?.status === 423);  // pt.345 — point to the WhatsApp OTP path, which signs in and clears the lock
    } finally {
      loginBusy.current = false;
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
      const pc = await api.post('/password/change', {
        employee_id: pendingUser.employee_id,
        new_password: newPassword
      });
      if (pc.data?.access_token) await setToken(pc.data.access_token);
      
      // Password changed successfully, complete login
      try { const p = await api.get('/auth/session-policy'); await setSessionStamp(p.data?.force_logout_at || null); } catch {}
      await setUser(pendingUser);
      setShowPasswordChangeModal(false);
      goAfterLogin();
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

          {/* Auto/forced-logout banner is rendered by SessionGuard (always
              mounted) so it reliably shows regardless of this screen's lifecycle. */}

          {/* Error Message */}
          {errorMessage ? (
            <View style={styles.errorBanner}>
              <Text style={styles.errorText}>{errorMessage}</Text>
              {lockedOut && loginMode === 'password' && (
                <TouchableOpacity onPress={() => { setLoginMode('otp'); setErrorMessage(''); setLockedOut(false); }} style={{ marginTop: 8, alignSelf: 'flex-start', backgroundColor: '#FEF3C7', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 }} testID="login-locked-otp-hint">
                  <Text style={{ color: '#92400E', fontWeight: '800', fontSize: 12.5 }}>Locked out? Sign in with an OTP code instead — it also clears the lock →</Text>
                </TouchableOpacity>
              )}
            </View>
          ) : null}

          <View style={styles.form}>
            {codeInfo ? (
              <CodeStep info={codeInfo} onVerified={handleCodeVerified} onBack={() => { setCodeInfo(null); setPassword(''); setErrorMessage(''); }} />
            ) : forgot ? (
              <ForgotPassword
                initialId={employeeId}
                onCancel={() => { setForgot(false); setErrorMessage(''); }}
                onSignedIn={async (payload, eid) => {
                  resetLogoutFlag();
                  if (payload?.access_token) await setToken(payload.access_token);
                  setForgot(false);
                  await finalizeLogin(payload.user, payload?.session_policy, eid);
                }}
              />
            ) : (
            <>
            {/* Login-mode toggle: Employee ID vs Mobile OTP */}
            <View style={styles.modeToggle}>
              <TouchableOpacity
                style={[styles.modeBtn, loginMode === 'password' && styles.modeBtnActive]}
                onPress={() => { setLoginMode('password'); setErrorMessage(''); }}
                testID="mode-password"
                data-testid="mode-password"
              >
                <Text style={[styles.modeBtnText, loginMode === 'password' && styles.modeBtnTextActive]}>Employee ID</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modeBtn, loginMode === 'otp' && styles.modeBtnActive]}
                onPress={() => { setLoginMode('otp'); setErrorMessage(''); }}
                testID="mode-otp"
                data-testid="mode-otp"
              >
                <Text style={[styles.modeBtnText, loginMode === 'otp' && styles.modeBtnTextActive]}>OTP Code</Text>
              </TouchableOpacity>
            </View>

            {loginMode === 'password' ? (
              <>
                <View style={styles.inputContainer}>
                  <Ionicons name="person-outline" size={24} color={Colors.textPrimary} />
                  <TextInput
                    style={styles.input}
                    placeholder="Your ID"
                    placeholderTextColor={Colors.textDisabled}
                    value={employeeId}
                    onChangeText={(text) => {
                      const cleaned = text.replace(/[^0-9]/g, '');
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
                    autoCapitalize="none"
                    autoCorrect={false}
                    onKeyPress={caps.onKeyPress}
                    onBlur={caps.onBlur}
                    editable={!loading}
                    onSubmitEditing={handleLogin}
                  />
                  <TouchableOpacity onPress={() => setShowPassword(!showPassword)} data-testid="toggle-password" style={{ padding: 4 }}>
                    <Ionicons name={showPassword ? 'eye-off-outline' : 'eye-outline'} size={22} color={Colors.textPrimary} />
                  </TouchableOpacity>
                </View>
                <CapsLockHint on={caps.capsOn} testID="login-capslock-hint" />

                <TouchableOpacity
                  style={styles.rememberBtn}
                  onPress={() => setRememberMe(!rememberMe)}
                  testID="remember-me-toggle"
                  data-testid="remember-me-toggle"
                >
                  <Ionicons name={rememberMe ? 'checkbox' : 'square-outline'} size={20} color={Colors.primary} />
                  <Text style={styles.rememberText}>Remember me on this device</Text>
                </TouchableOpacity>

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

                {bioEnabled && (
                  <TouchableOpacity
                    style={styles.bioBtn}
                    onPress={handleBiometricLogin}
                    testID="biometric-login-btn"
                    data-testid="biometric-login-btn"
                  >
                    <Ionicons name="finger-print-outline" size={22} color={Colors.primary} />
                    <Text style={styles.bioBtnText}>Sign in with {bioLabel}</Text>
                  </TouchableOpacity>
                )}

                <TouchableOpacity
                  style={styles.forgotBtn}
                  onPress={() => { setForgot(true); setErrorMessage(''); }}
                  testID="forgot-password-link"
                  data-testid="forgot-password-link"
                >
                  <Text style={styles.forgotText}>Forgot password?</Text>
                </TouchableOpacity>
              </>
            ) : (
              <>
                {otpStep === 'enter-id' ? (
                  <>
                    <View style={styles.inputContainer}>
                      <Ionicons name="person-outline" size={22} color={Colors.textPrimary} />
                      <TextInput
                        style={styles.input}
                        placeholder="Your Employee ID"
                        placeholderTextColor={Colors.textDisabled}
                        value={otpId}
                        onChangeText={(t) => {
                          const cleaned = t.replace(/[^0-9]/g, '');
                          if (t.toLowerCase().startsWith('s') || otpId.toLowerCase().startsWith('s')) setOtpId(t);
                          else setOtpId(cleaned.slice(0, 4));
                          setErrorMessage('');
                        }}
                        keyboardType="default"
                        autoCapitalize="none"
                        maxLength={10}
                        editable={!otpLoading}
                        onSubmitEditing={handleSendOtp}
                        testID="otp-id-input"
                        data-testid="otp-id-input"
                      />
                    </View>
                    <TouchableOpacity
                      style={[styles.loginButton, otpLoading && styles.loginButtonDisabled]}
                      onPress={handleSendOtp}
                      disabled={otpLoading}
                      testID="otp-send-btn"
                      data-testid="otp-send-btn"
                    >
                      {otpLoading ? <ActivityIndicator color={Colors.white} /> : <Text style={styles.loginButtonText}>Send Code</Text>}
                    </TouchableOpacity>
                    <Text style={styles.otpHint} testID="otp-hint">We'll e-mail a 6-digit code to the address on your profile. No e-mail on file? It comes by WhatsApp instead.</Text>
                  </>
                ) : (
                  <>
                    {otpInfo ? (
                      <Text style={styles.otpSentNote} testID="otp-sent-note">
                        Code sent to {otpInfo.masked_phone}{otpInfo.name ? ` · ${otpInfo.name}` : ''}
                      </Text>
                    ) : null}
                    <View style={styles.inputContainer}>
                      <Ionicons name="keypad-outline" size={22} color={Colors.textPrimary} />
                      <TextInput
                        style={styles.input}
                        placeholder="6-digit code"
                        placeholderTextColor={Colors.textDisabled}
                        value={otpCode}
                        onChangeText={(t) => { setOtpCode(t.replace(/[^0-9]/g, '').slice(0, 6)); setErrorMessage(''); }}
                        keyboardType="number-pad"
                        maxLength={6}
                        editable={!otpLoading}
                        onSubmitEditing={handleVerifyOtp}
                        testID="otp-code-input"
                        data-testid="otp-code-input"
                      />
                    </View>
                    {otpInfo?.dev_otp ? (
                      <Text style={styles.otpDevNote}>Preview code (test only): {otpInfo.dev_otp}</Text>
                    ) : null}
                    <TouchableOpacity
                      style={[styles.loginButton, otpLoading && styles.loginButtonDisabled]}
                      onPress={handleVerifyOtp}
                      disabled={otpLoading}
                      testID="otp-verify-btn"
                      data-testid="otp-verify-btn"
                    >
                      {otpLoading ? <ActivityIndicator color={Colors.white} /> : <Text style={styles.loginButtonText}>Verify & Sign In</Text>}
                    </TouchableOpacity>
                    <View style={styles.otpActionsRow}>
                      <TouchableOpacity onPress={() => { setOtpStep('enter-id'); setOtpCode(''); setErrorMessage(''); }} testID="otp-change-number">
                        <Text style={styles.otpLink}>Change ID</Text>
                      </TouchableOpacity>
                      <TouchableOpacity onPress={handleSendOtp} disabled={resendIn > 0 || otpLoading} testID="otp-resend">
                        <Text style={[styles.otpLink, resendIn > 0 && styles.otpLinkDisabled]}>
                          {resendIn > 0 ? `Resend in ${resendIn}s` : 'Resend code'}
                        </Text>
                      </TouchableOpacity>
                    </View>
                  </>
                )}
              </>
            )}
            </>
            )}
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
                Your password was reset to a default. Create your own password now to continue — the default stops working after this.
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
                  autoCapitalize="none"
                  autoCorrect={false}
                  onKeyPress={caps.onKeyPress}
                  onBlur={caps.onBlur}
                  editable={!changingPassword}
                />
                <TouchableOpacity onPress={() => setShowNewPassword(!showNewPassword)} data-testid="toggle-new-password" style={{ padding: 4 }}>
                  <Ionicons name={showNewPassword ? 'eye-off-outline' : 'eye-outline'} size={20} color={Colors.textPrimary} />
                </TouchableOpacity>
              </View>
              
              {newPassword.length > 0 && (
                <PasswordStrengthIndicator password={newPassword} />
              )}
              <CapsLockHint on={caps.capsOn} testID="change-password-capslock-hint" />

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
                  autoCapitalize="none"
                  autoCorrect={false}
                  onKeyPress={caps.onKeyPress}
                  onBlur={caps.onBlur}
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
  modeToggle: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
    padding: 4,
    marginBottom: 16,
  },
  modeBtn: {
    flex: 1,
    paddingVertical: 9,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
  },
  modeBtnActive: {
    backgroundColor: Colors.primary,
  },
  modeBtnText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  modeBtnTextActive: {
    color: Colors.white,
  },
  rememberBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 4,
    marginBottom: 4,
    paddingVertical: 4,
  },
  rememberText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  bioBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    marginTop: 14,
    paddingVertical: 12,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.primary,
    backgroundColor: 'transparent',
  },
  forgotBtn: { alignSelf: 'center', marginTop: 14, paddingVertical: 6, paddingHorizontal: 10 },
  forgotText: { color: Colors.primary, fontWeight: '700', fontSize: 13.5 },
  bioBtnText: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.primary,
  },
  otpHint: {
    fontSize: 12,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 10,
  },
  otpSentNote: {
    fontSize: 13,
    color: Colors.textPrimary,
    fontWeight: '600',
    textAlign: 'center',
    marginBottom: 10,
  },
  otpDevNote: {
    fontSize: 12,
    color: '#92400E',
    backgroundColor: '#FEF3C7',
    borderRadius: 6,
    paddingVertical: 4,
    paddingHorizontal: 8,
    textAlign: 'center',
    marginBottom: 8,
    overflow: 'hidden',
  },
  otpActionsRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: 14,
  },
  otpLink: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.primary,
  },
  otpLinkDisabled: {
    color: Colors.textDisabled,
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