import React, { useState, useCallback, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Image,
  Platform,
  Alert,
  TextInput,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../../store/authStore';
import { leaveViewAs } from '../../components/ViewAsBanner';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';
import { SignatureCard } from '../../components/SignatureCard';
import { TopBar } from '../../components/ui/TopBar';

export default function Profile() {
  const router = useRouter();
  const { user, logout, setUser, loadUser } = useAuthStore();
  const viewAs = useAuthStore((s) => s.viewAs);
  const [uploading, setUploading] = useState(false);
  const [profilePic, setProfilePic] = useState(user?.profile_picture || '');
  const [editingDisplayName, setEditingDisplayName] = useState(false);
  const [displayNameInput, setDisplayNameInput] = useState(user?.display_name || '');
  const [savingName, setSavingName] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  // pt.519 — the cached login payload carries no photo; fetch it when the screen opens
  useEffect(() => {
    if (!user?.employee_id) return;
    api.get(`/users/${user.employee_id}`).then(r => { if (r.data?.profile_picture) setProfilePic(r.data.profile_picture); }).catch(() => {});
  }, [user?.employee_id]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      if (user?.employee_id) {
        const res = await api.get(`/users/${user.employee_id}`);
        if (res.data) {
          await setUser({ ...user, ...res.data });
          setProfilePic(res.data.profile_picture || '');
          setDisplayNameInput(res.data.display_name || '');
        }
      }
      if (loadUser) await loadUser();
    } catch (e) {
      // silent — pull-to-refresh shouldn't disrupt
    } finally {
      setRefreshing(false);
    }
  }, [user, setUser, loadUser]);

  const pickImage = async () => {
    if (Platform.OS === 'web') {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';
      input.onchange = async (e: any) => {
        const file = e.target.files[0];
        if (!file) return;
        if (file.size > 2 * 1024 * 1024) {
          Alert.alert('Too Large', 'Please choose an image under 2MB');
          return;
        }
        setUploading(true);
        try {
          // All users: upload directly via FormData
          const formData = new FormData();
          formData.append('file', file);
          const res = await api.post(`/users/${user?.employee_id}/profile-picture`, formData);
          setProfilePic(res.data.profile_picture);
          Alert.alert('Done', 'Photo updated successfully');
        } catch (err: any) {
          const detail = err?.response?.data?.detail;
          Alert.alert('Error', typeof detail === 'string' ? detail : 'Something went wrong');
        } finally {
          setUploading(false);
        }
      };
      input.click();
    }
  };

  // pt.597 — User Manual = the in-app guides of this person's modules (the full manual is no longer an open web page)
  const openManual = useCallback(() => router.push('/help/tutorials' as any), [router]);

  const performLogout = async () => {
    if (viewAs) {   // pt.617 — while viewing as someone, this only ends the view
      await leaveViewAs();
      return;
    }
    try {
      await logout();
      router.replace('/login');
    } catch (error) {
      router.replace('/login');
    }
  };

  const saveDisplayName = async () => {
    const trimmed = displayNameInput.trim();
    if (!trimmed || !user?.employee_id) return;
    setSavingName(true);
    try {
      await api.put(`/users/${user.employee_id}/display-name`, { display_name: trimmed });
      await setUser({ ...user, display_name: trimmed });
      setEditingDisplayName(false);
      Alert.alert('Done', 'Display name updated');
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      Alert.alert('Error', typeof detail === 'string' ? detail : 'Could not update display name');
    } finally {
      setSavingName(false);
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="My profile" />
      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} colors={[Colors.primary]} />}
      >
        {/* Profile Header */}
        <View style={styles.header}>
          <TouchableOpacity onPress={pickImage} style={styles.avatar} data-testid="profile-picture-upload">
            {profilePic ? (
              <Image source={{ uri: profilePic }} style={styles.avatarImage} />
            ) : (
              <View style={styles.avatarPlaceholder}>
                <Text style={styles.avatarInitial}>
                  {user?.display_name ? user.display_name.charAt(0).toUpperCase() : user?.name ? user.name.charAt(0).toUpperCase() : '?'}
                </Text>
              </View>
            )}
            <View style={styles.cameraOverlay}>
              <Text style={styles.cameraIcon}>{uploading ? '...' : '+'}</Text>
            </View>
          </TouchableOpacity>
          <Text style={styles.tapHint}>
            {uploading ? 'Uploading...' : 'Tap to change photo'}
          </Text>
          <Text style={styles.userName}>{user?.display_name || user?.name}</Text>
          <Text style={styles.userEmail}>{(user as any)?.work_email || user?.email || (user as any)?.personal_email || ''}</Text>
          <View style={styles.roleBadge} data-testid="designation-badge">
            <Text style={styles.roleText}>{user?.role?.toUpperCase() || 'EMPLOYEE'}</Text>
          </View>
        </View>

        {/* pt.342 — signature printed on purchase orders */}
        {!!user?.employee_id && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Signature (purchase orders)</Text>
            <SignatureCard employeeId={String(user.employee_id)} />
          </View>
        )}

        {/* Display Name */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Display Name</Text>
          <View style={styles.infoCard}>
            <Text style={{ fontSize: 12, color: '#888', marginBottom: 8 }}>
              Set a custom name shown on the home screen greeting. This won't change your official name.
            </Text>
            {editingDisplayName ? (
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <TextInput
                  value={displayNameInput}
                  onChangeText={setDisplayNameInput}
                  placeholder="Enter display name"
                  maxLength={50}
                  data-testid="display-name-input"
                  style={{
                    flex: 1,
                    borderWidth: 1,
                    borderColor: '#ddd',
                    borderRadius: 8,
                    paddingHorizontal: 12,
                    paddingVertical: 8,
                    fontSize: 15,
                    backgroundColor: '#f9f9f9',
                  }}
                />
                <TouchableOpacity
                  onPress={saveDisplayName}
                  disabled={savingName || !displayNameInput.trim()}
                  data-testid="save-display-name-btn"
                  style={{
                    backgroundColor: savingName ? '#ccc' : Colors.primary,
                    paddingHorizontal: 16,
                    paddingVertical: 10,
                    borderRadius: 8,
                  }}
                >
                  <Text style={{ color: '#fff', fontWeight: '600', fontSize: 13 }}>
                    {savingName ? '...' : 'Save'}
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity
                  onPress={() => { setEditingDisplayName(false); setDisplayNameInput(user?.display_name || ''); }}
                  style={{ paddingHorizontal: 8, paddingVertical: 10 }}
                >
                  <Text style={{ color: '#999', fontSize: 13 }}>Cancel</Text>
                </TouchableOpacity>
              </View>
            ) : (
              <TouchableOpacity
                onPress={() => { setDisplayNameInput(user?.display_name || user?.name || ''); setEditingDisplayName(true); }}
                data-testid="edit-display-name-btn"
                style={{
                  flexDirection: 'row',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  paddingVertical: 6,
                }}
              >
                <View>
                  <Text style={{ fontSize: 16, fontWeight: '600', color: '#1a1a1a' }}>
                    {user?.display_name || user?.name || 'Set display name'}
                  </Text>
                  {user?.display_name && user.display_name !== user.name && (
                    <Text style={{ fontSize: 11, color: '#999', marginTop: 2 }}>
                      Official: {user.name}
                    </Text>
                  )}
                </View>
                <Text style={{ fontSize: 14, color: Colors.primary }}>Edit</Text>
              </TouchableOpacity>
            )}
          </View>
        </View>

        {/* Personal File */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Personal File</Text>
          
          <View style={styles.infoCard}>
            <View style={styles.infoRow}>
              <View style={styles.dotWrap}><View style={styles.dot} /></View>
              <View style={styles.infoContent}>
                <Text style={styles.infoLabel}>Employee ID</Text>
                <Text style={styles.infoValue}>{user?.employee_id}</Text>
                {Array.isArray((user as any)?.code_history) && (user as any).code_history.length > 0 && (
                  <Text style={styles.codeHistory} data-testid="profile-code-history">
                    {'Code history: ' + (user as any).code_history.slice().reverse().map((h: any) =>
                      (h.kind === 'merge' ? `${h.from} merged in` : `${h.from} → ${h.to}`) + ` (${formatDateDDMMYYYY(h.at)})`
                    ).join(' · ')}
                  </Text>
                )}
              </View>
            </View>

            {user?.designation && (
              <View style={styles.infoRow}>
                <View style={styles.dotWrap}><View style={styles.dot} /></View>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Designation</Text>
                  <Text style={styles.infoValue}>{user.designation}</Text>
                </View>
              </View>
            )}

            {user?.department && (
              <View style={styles.infoRow}>
                <View style={styles.dotWrap}><View style={styles.dot} /></View>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Department</Text>
                  <Text style={styles.infoValue}>{user.department}</Text>
                </View>
              </View>
            )}

            {user?.branch_id && (
              <View style={styles.infoRow}>
                <View style={styles.dotWrap}><View style={styles.dot} /></View>
                <View style={styles.infoContent}>
                  <Text style={styles.infoLabel}>Location</Text>
                  <Text style={styles.infoValue}>{user.branch_id}</Text>
                </View>
              </View>
            )}

            <TouchableOpacity style={[styles.infoRow, { borderBottomWidth: 0 }]} onPress={() => router.push('/edit-profile')} data-testid="email-tap-to-edit">
              <View style={styles.dotWrap}><View style={styles.dot} /></View>
              <View style={styles.infoContent}>
                <Text style={styles.infoLabel}>{(user as any)?.work_email ? 'Official Email' : 'Email'}</Text>
                <Text style={[styles.infoValue, !((user as any)?.work_email || user?.email || (user as any)?.personal_email) && styles.infoPlaceholder]}>
                  {(user as any)?.work_email || user?.email || (user as any)?.personal_email || 'Tap to add your email'}
                </Text>
              </View>
              {!((user as any)?.work_email || user?.email || (user as any)?.personal_email) && <Text style={{ fontSize: 16, color: Colors.primary }}>{'>'}</Text>}
            </TouchableOpacity>
          </View>
        </View>

        {/* Shortcuts */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Shortcuts</Text>
          <View style={styles.infoCard}>
            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/edit-profile')}
              data-testid="edit-profile-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>*</Text></View>
              <Text style={styles.menuItemText}>Edit Profile</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>

            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/employee-feedback')}
              data-testid="share-thoughts-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>*</Text></View>
              <Text style={styles.menuItemText}>Share Your Thoughts</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>
            
            <TouchableOpacity
              style={styles.menuItem}
              onPress={() => router.push('/hr/module' as any)}
              testID="hr-module-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>HR</Text></View>
              <Text style={styles.menuItemText}>HR Module</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.menuItem}
              onPress={() => router.push('/approvals/speed-report' as any)}
              testID="approval-speed-report-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>⏱</Text></View>
              <Text style={styles.menuItemText}>Approval speed report</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>

            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/change-password')}
              data-testid="security-settings-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>*</Text></View>
              <Text style={styles.menuItemText}>Change password</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>

            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/trusted-devices')}
              data-testid="trusted-devices-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>#</Text></View>
              <Text style={styles.menuItemText}>Trusted Devices</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>

            <TouchableOpacity 
              style={styles.menuItem}
              onPress={() => router.push('/active-sessions')}
              testID="active-sessions-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>@</Text></View>
              <Text style={styles.menuItemText}>Active Sessions</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>
            
            <TouchableOpacity 
              style={styles.menuItem}
              onPress={openManual}
              data-testid="user-manual-link"
              testID="user-manual-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>M</Text></View>
              <Text style={styles.menuItemText}>User Manual</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>

            <TouchableOpacity 
              style={[styles.menuItem, { borderBottomWidth: 0 }]}
              onPress={() => router.push('/faq')}
              data-testid="help-center-link"
            >
              <View style={styles.menuIcon}><Text style={styles.menuIconText}>?</Text></View>
              <Text style={styles.menuItemText}>Help Center</Text>
              <Text style={styles.chevron}>{'>'}</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* About */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>About</Text>
          <View style={styles.infoCard}>
            <Text style={styles.aboutText}>Nishka One</Text>
            <Text style={styles.aboutSubtext}>Simply Seamless</Text>
            <Text style={styles.versionText}>Version 1.0.0</Text>
          </View>
        </View>

        {/* Admin Portal Button */}
        {user?.role === 'superadmin' && (
          <TouchableOpacity 
            style={styles.adminButton} 
            onPress={() => router.push('/admin')}
            data-testid="admin-portal-btn"
          >
            <Text style={styles.adminButtonIcon}>*</Text>
            <Text style={styles.adminButtonText}>Admin Portal</Text>
            <Text style={styles.adminChevron}>{'>'}</Text>
          </TouchableOpacity>
        )}

        {/* pt.617 — View As Staff (Super Admin and 007 only) */}
        {!viewAs && (user?.role === 'superadmin' || user?.employee_id === '007') && (
          <TouchableOpacity style={styles.adminButton} onPress={() => router.push('/view-as' as any)} testID="view-as-link">
            <Text style={styles.adminButtonIcon}>@</Text>
            <Text style={styles.adminButtonText}>View As Staff</Text>
            <Text style={styles.adminChevron}>{'>'}</Text>
          </TouchableOpacity>
        )}

        {/* Sign Out Button */}
        <TouchableOpacity style={styles.logoutButton} onPress={performLogout} data-testid="sign-out-btn" testID={viewAs ? 'view-as-profile-exit' : undefined}>
          <Text style={styles.logoutText}>{viewAs ? 'Exit view' : 'Sign Out'}</Text>
        </TouchableOpacity>

        <View style={{ height: 32 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scrollView: { flex: 1 },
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
    marginBottom: 8,
    borderWidth: 3,
    borderColor: Colors.primary,
    position: 'relative',
    overflow: 'hidden',
  },
  avatarImage: { width: 100, height: 100, borderRadius: 50 },
  avatarPlaceholder: {
    width: '100%',
    height: '100%',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primaryLight,
  },
  avatarInitial: { fontSize: 36, fontWeight: '700', color: Colors.primary },
  cameraOverlay: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    height: 28,
    backgroundColor: 'rgba(0,0,0,0.45)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  cameraIcon: { color: '#fff', fontSize: 16, fontWeight: '700' },
  tapHint: { fontSize: 11, color: Colors.textSecondary, marginBottom: 12 },
  userName: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  userEmail: { fontSize: 14, color: Colors.textSecondary, marginBottom: 12 },
  roleBadge: {
    backgroundColor: 'transparent',
    paddingHorizontal: 18,
    paddingVertical: 6,
    borderRadius: 20,
    borderWidth: 1.5,
    borderColor: Colors.primary,
  },
  roleText: { color: Colors.primary, fontWeight: '700', fontSize: 12, letterSpacing: 0.5 },
  section: { paddingHorizontal: 24, paddingTop: 24 },
  sectionTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary, marginBottom: 14, letterSpacing: 0.2 },
  infoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 18,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  infoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  dotWrap: { width: 24, alignItems: 'center' },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: Colors.primary },
  infoContent: { marginLeft: 12, flex: 1 },
  infoLabel: { fontSize: 11, color: Colors.textSecondary, marginBottom: 3, textTransform: 'uppercase', letterSpacing: 0.5 },
  infoValue: { fontSize: 16, color: Colors.textPrimary, fontWeight: '500' },
  codeHistory: { fontSize: 11, color: Colors.textSecondary, marginTop: 4 },
  infoPlaceholder: { color: Colors.textDisabled, fontStyle: 'italic' },
  menuItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  menuIcon: {
    width: 32,
    height: 32,
    borderRadius: 8,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuIconText: { fontSize: 16, color: Colors.primary, fontWeight: '600' },
  menuItemText: { flex: 1, fontSize: 15, color: Colors.textPrimary, fontWeight: '500', marginLeft: 12 },
  chevron: { fontSize: 16, color: Colors.textSecondary },
  aboutText: { fontSize: 22, fontWeight: 'bold', color: Colors.primary, textAlign: 'center', marginBottom: 4 },
  aboutSubtext: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center' },
  versionText: { fontSize: 12, color: Colors.textDisabled, textAlign: 'center', marginTop: 10 },
  adminButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    marginHorizontal: 24,
    marginTop: 24,
    marginBottom: 12,
    padding: 16,
    borderRadius: 12,
  },
  adminButtonIcon: { fontSize: 20, color: Colors.white },
  adminButtonText: { flex: 1, fontSize: 16, fontWeight: '700', color: Colors.white, marginLeft: 12 },
  adminChevron: { fontSize: 20, color: Colors.white },
  logoutButton: {
    alignItems: 'center',
    justifyContent: 'center',
    marginHorizontal: 24,
    marginTop: 12,
    padding: 16,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: Colors.error,
    backgroundColor: Colors.cardBackground,
  },
  logoutText: { fontSize: 16, fontWeight: '600', color: Colors.error },
});
