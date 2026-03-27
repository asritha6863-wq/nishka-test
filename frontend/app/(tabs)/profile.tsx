import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Image,
  Platform,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../../store/authStore';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

export default function Profile() {
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const [uploading, setUploading] = useState(false);
  const [profilePic, setProfilePic] = useState(user?.profile_picture || '');

  const pickImage = async () => {
    if (Platform.OS === 'web') {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';
      input.onchange = async (e: any) => {
        const file = e.target.files[0];
        if (!file) return;
        if (file.size > 2 * 1024 * 1024) {
          Alert.alert('Error', 'Image too large (max 2MB)');
          return;
        }
        const formData = new FormData();
        formData.append('file', file);
        setUploading(true);
        try {
          const res = await api.post(`/users/${user?.employee_id}/profile-picture`, formData, {
            headers: { 'Content-Type': 'multipart/form-data' }
          });
          setProfilePic(res.data.profile_picture);
          Alert.alert('Success', 'Profile picture updated');
        } catch (err: any) {
          Alert.alert('Error', err?.response?.data?.detail || 'Upload failed');
        } finally {
          setUploading(false);
        }
      };
      input.click();
    }
  };

  const performLogout = async () => {
    console.log('Profile: Performing logout...');
    try {
      await logout();
      console.log('Profile: Logout completed, navigating to login...');
      router.replace('/login');
    } catch (error) {
      console.error('Profile: Logout error:', error);
      router.replace('/login');
    }
  };

  const handleLogout = () => {
    performLogout();
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scrollView}>
        {/* Profile Header */}
        <View style={styles.header}>
          <TouchableOpacity onPress={pickImage} style={styles.avatar} data-testid="profile-picture-upload">
            {profilePic ? (
              <Image source={{ uri: profilePic }} style={{ width: 64, height: 64, borderRadius: 32 }} />
            ) : (
              <Text style={{ fontSize: 24, color: Colors.primary }}>👤</Text>
            )}
          </TouchableOpacity>
          <Text style={{ fontSize: 11, color: Colors.textSecondary, marginTop: 4 }}>
            {uploading ? 'Uploading...' : 'Tap to change photo'}
          </Text>
          <Text style={styles.userName}>{user?.name}</Text>
          <Text style={styles.userEmail}>{user?.email}</Text>
          <View style={styles.roleBadge}>
            <Text style={styles.roleText}>{user?.designation || user?.role?.toUpperCase()}</Text>
          </View>
        </View>

        {/* Profile Info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Account Information</Text>
          
          <View style={styles.infoCard}>
            <View style={styles.infoRow}>
              <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
              <View style={styles.infoContent}>
                <Text style={styles.infoLabel}>Employee ID</Text>
                <Text style={styles.infoValue}>{user?.employee_id}</Text>
              </View>
            </View>

            {user?.designation && (
              <View style={styles.infoRow}>
                <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Designation</Text>
                  <Text style={styles.infoValue}>{user.designation}</Text>
                </View>
              </View>
            )}

            {user?.department && (
              <View style={styles.infoRow}>
                <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Department</Text>
                  <Text style={styles.infoValue}>{user.department}</Text>
                </View>
              </View>
            )}

            {user?.branch_id && (
              <View style={styles.infoRow}>
                <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Branch</Text>
                  <Text style={styles.infoValue}>{user.branch_id}</Text>
                </View>
              </View>
            )}

            <View style={[styles.infoRow, { borderBottomWidth: 0 }]}>
              <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
              <View style={styles.infoContent}>
                <Text style={styles.infoLabel}>Email</Text>
                <Text style={styles.infoValue}>{user?.email || 'Not set'}</Text>
              </View>
            </View>
          </View>
        </View>

        {/* Quick Actions */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Actions</Text>
          <View style={styles.infoCard}>
            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/employee-feedback')}
            >
              <Text style={{ fontSize: 20, color: Colors.primary }}>*</Text>
              <Text style={styles.menuItemText}>Employee Feedback</Text>
              <Text style={{ fontSize: 16, color: Colors.textSecondary }}>></Text>
            </TouchableOpacity>
            
            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/change-password')}
            >
              <Text style={{ fontSize: 20, color: Colors.primary }}>*</Text>
              <Text style={styles.menuItemText}>Change Password</Text>
              <Text style={{ fontSize: 16, color: Colors.textSecondary }}>></Text>
            </TouchableOpacity>
            
            <TouchableOpacity 
              style={[styles.menuItem, { borderBottomWidth: 0 }]}
              onPress={() => router.push('/faq')}
            >
              <Text style={{ fontSize: 20, color: Colors.primary }}>*</Text>
              <Text style={styles.menuItemText}>FAQ</Text>
              <Text style={{ fontSize: 16, color: Colors.textSecondary }}>></Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* App Info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>About</Text>
          <View style={styles.infoCard}>
            <Text style={styles.aboutText}>Nishka One</Text>
            <Text style={styles.aboutSubtext}>Simply Seamless</Text>
            <Text style={styles.versionText}>Version 1.0.0</Text>
          </View>
        </View>

        {/* Admin Portal Button - Only for Super Admin */}
        {user?.role === 'superadmin' && (
          <TouchableOpacity 
            style={styles.adminButton} 
            onPress={() => router.push('/admin')}
          >
            <Text style={{ fontSize: 24, color: Colors.white }}>🛡️</Text>
            <Text style={styles.adminButtonText}>Admin Portal</Text>
            <Text style={{ fontSize: 20, color: Colors.white }}>›</Text>
          </TouchableOpacity>
        )}

        {/* Logout Button */}
        <TouchableOpacity style={styles.logoutButton} onPress={handleLogout}>
          <Text style={{ fontSize: 24, color: Colors.error }}>🚪</Text>
          <Text style={styles.logoutText}>Logout</Text>
        </TouchableOpacity>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  scrollView: {
    flex: 1,
  },
  header: {
    alignItems: 'center',
    padding: 32,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  avatar: {
    width: 100,
    height: 100,
    borderRadius: 50,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 16,
    borderWidth: 3,
    borderColor: Colors.primary,
  },
  userName: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  userEmail: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  roleBadge: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
  },
  roleText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  section: {
    padding: 24,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  infoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  infoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  infoContent: {
    marginLeft: 16,
    flex: 1,
  },
  infoLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  infoValue: {
    fontSize: 16,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  aboutText: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.primary,
    textAlign: 'center',
    marginBottom: 8,
  },
  aboutSubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginBottom: 4,
  },
  versionText: {
    fontSize: 12,
    color: Colors.textDisabled,
    textAlign: 'center',
    marginTop: 12,
  },
  logoutButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 24,
    marginBottom: 32,
    padding: 16,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: Colors.error,
  },
  logoutText: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.error,
    marginLeft: 12,
  },
  adminButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.primary,
    marginHorizontal: 24,
    marginBottom: 16,
    padding: 16,
    borderRadius: 12,
  },
  adminButtonText: {
    flex: 1,
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.white,
    marginLeft: 12,
  },
  menuItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  menuItemText: {
    flex: 1,
    fontSize: 16,
    color: Colors.textPrimary,
    fontWeight: '500',
    marginLeft: 12,
  },
});
