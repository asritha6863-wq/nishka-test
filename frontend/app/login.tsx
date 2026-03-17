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
} from 'react-native';
import { useRouter } from 'expo-router';
import { authAPI, checkServerHealth } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../constants/Colors';

export default function Login() {
  const router = useRouter();
  const setUser = useAuthStore((state) => state.setUser);
  const resetLogoutFlag = useAuthStore((state) => state.resetLogoutFlag);
  const [employeeId, setEmployeeId] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [serverStatus, setServerStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [errorMessage, setErrorMessage] = useState('');

  // Check server status on mount
  useEffect(() => {
    const checkServer = async () => {
      setServerStatus('checking');
      const isHealthy = await checkServerHealth();
      setServerStatus(isHealthy ? 'online' : 'offline');
    };
    checkServer();
  }, []);

  const handleLogin = async () => {
    setErrorMessage('');
    
    if (!employeeId || !password) {
      setErrorMessage('Please enter employee ID and password');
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
      await setUser(response.data.user);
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
        >
          <View style={styles.header}>
            <View style={styles.logoContainer}>
              <Image 
                source={require('../assets/images/nishka_logo.png')} 
                style={styles.logoImage}
                resizeMode="contain"
              />
              <Text style={styles.brandName}>Nishka One</Text>
              <Text style={styles.brandTagline}>All-in-One Business Operations</Text>
            </View>
            <Text style={styles.title}>Welcome</Text>
            <Text style={styles.subtitle}>Sign in to continue</Text>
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
                  <Text style={styles.statusText}>⚠️ Server offline</Text>
                  <TouchableOpacity onPress={retryConnection} style={styles.retryBtn}>
                    <Text style={styles.retryBtnText}>Retry</Text>
                  </TouchableOpacity>
                </>
              )}
            </View>
          )}

          {/* Error Message */}
          {errorMessage ? (
            <View style={styles.errorBanner}>
              <Text style={styles.errorText}>{errorMessage}</Text>
            </View>
          ) : null}

          <View style={styles.form}>
            <View style={styles.inputContainer}>
              <Text style={styles.inputIcon}>👤</Text>
              <TextInput
                style={styles.input}
                placeholder="Employee ID"
                placeholderTextColor={Colors.textDisabled}
                value={employeeId}
                onChangeText={(text) => {
                  setEmployeeId(text);
                  setErrorMessage('');
                }}
                autoCapitalize="none"
                editable={!loading}
                onSubmitEditing={() => {/* Focus password field */}}
              />
            </View>

            <View style={styles.inputContainer}>
              <Text style={styles.inputIcon}>🔒</Text>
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
              <TouchableOpacity onPress={() => setShowPassword(!showPassword)}>
                <Text style={{ fontSize: 18 }}>{showPassword ? '🙈' : '👁️'}</Text>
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
            >
              {loading ? (
                <ActivityIndicator color={Colors.white} />
              ) : (
                <Text style={styles.loginButtonText}>
                  {serverStatus === 'offline' ? 'Try Again' : 'Login'}
                </Text>
              )}
            </TouchableOpacity>
          </View>

          <Text style={styles.footer}>© 2026 Nishka</Text>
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
  keyboardView: {
    flex: 1,
  },
  scrollContent: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 24,
  },
  header: {
    alignItems: 'center',
    marginBottom: 32,
  },
  logoContainer: {
    alignItems: 'center',
    marginBottom: 24,
  },
  logoImage: {
    width: 120,
    height: 120,
    marginBottom: 16,
  },
  brandName: {
    fontSize: 28,
    fontWeight: '600',
    color: Colors.primary,
    letterSpacing: 1,
  },
  brandTagline: {
    fontSize: 14,
    color: Colors.dustyLavender,
    letterSpacing: 0.5,
    marginTop: 6,
  },
  title: {
    fontSize: 24,
    fontWeight: '600',
    color: Colors.primary,
    marginTop: 24,
  },
  subtitle: {
    fontSize: 14,
    color: Colors.dustyLavender,
    marginTop: 8,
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
    paddingHorizontal: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  inputIcon: {
    marginRight: 12,
    fontSize: 18,
  },
  input: {
    flex: 1,
    height: 56,
    color: Colors.textPrimary,
    fontSize: 16,
  },
  loginButton: {
    backgroundColor: Colors.primary,
    height: 56,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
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
    fontSize: 18,
    fontWeight: 'bold',
  },
  footer: {
    textAlign: 'center',
    color: Colors.textDisabled,
    marginTop: 32,
    fontSize: 12,
  },
});