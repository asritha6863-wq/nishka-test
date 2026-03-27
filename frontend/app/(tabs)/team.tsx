import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface TeamMember {
  employee_id: string;
  name: string;
  designation: string;
  role: string;
  department: string;
  branch_id: string;
  email: string;
  is_active: boolean;
}

export default function Team() {
  const user = useAuthStore((state) => state.user);
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState(true);

  const loadTeam = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const res = await api.get('/users');
      const allUsers: TeamMember[] = res.data;
      
      let filtered: TeamMember[] = [];
      const myRole = user.role;
      const myBranch = user.branch_id;
      const myDept = user.department;
      const myId = user.employee_id;
      
      if (['superadmin', 'chairman', 'md', 'coo'].includes(myRole)) {
        // Senior leadership sees all employees
        filtered = allUsers.filter(u => u.employee_id !== myId);
      } else if (myRole === 'director') {
        // Directors see their branch team (manager + all staff)
        filtered = allUsers.filter(u => u.branch_id === myBranch && u.employee_id !== myId);
      } else if (myRole === 'hod') {
        // HODs see their department
        filtered = allUsers.filter(u => u.department === myDept && u.employee_id !== myId);
      } else if (myRole === 'manager') {
        // Managers see their branch team
        filtered = allUsers.filter(u => u.branch_id === myBranch && u.employee_id !== myId);
      } else if (myRole === 'hr') {
        // HR sees all employees
        filtered = allUsers.filter(u => u.employee_id !== myId);
      } else {
        // Staff see their branch colleagues
        filtered = allUsers.filter(u => u.branch_id === myBranch && u.employee_id !== myId);
      }
      
      setTeamMembers(filtered);
    } catch (error) {
      console.error('Failed to load team:', error);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadTeam();
  }, [loadTeam]);

  const getRoleBadgeColor = (role: string) => {
    const colors: Record<string, string> = {
      chairman: '#7C3AED', md: '#6D28D9', coo: '#2563EB',
      director: '#0891B2', hod: '#0D9488', manager: '#059669',
      hr: '#D97706', staff: '#6B7280', employee: '#6B7280',
      superadmin: '#DC2626',
    };
    return colors[role] || '#6B7280';
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>My Team</Text>
        <Text style={styles.headerSubtitle}>
          {teamMembers.length} team member{teamMembers.length !== 1 ? 's' : ''}
        </Text>
      </View>
      
      <ScrollView style={styles.scrollView} contentContainerStyle={styles.content}>
        {loading ? (
          <View style={styles.centerContainer}>
            <ActivityIndicator size="large" color={Colors.primary} />
            <Text style={styles.loadingText}>Loading team...</Text>
          </View>
        ) : teamMembers.length === 0 ? (
          <View style={styles.centerContainer}>
            <Text style={styles.emptyText}>No team members found</Text>
          </View>
        ) : (
          teamMembers.map(member => (
            <View key={member.employee_id} style={styles.memberCard}>
              <View style={styles.memberAvatar}>
                <Text style={styles.avatarText}>
                  {member.name?.split(' ').map(n => n[0]).join('').slice(0, 2)}
                </Text>
              </View>
              <View style={styles.memberInfo}>
                <Text style={styles.memberName}>{member.name}</Text>
                <Text style={styles.memberDesignation}>{member.designation || member.role}</Text>
                <View style={styles.memberMeta}>
                  <View style={[styles.roleBadge, { backgroundColor: getRoleBadgeColor(member.role) + '20' }]}>
                    <Text style={[styles.roleText, { color: getRoleBadgeColor(member.role) }]}>
                      {member.role?.toUpperCase()}
                    </Text>
                  </View>
                  {member.department && (
                    <Text style={styles.deptText}>{member.department}</Text>
                  )}
                </View>
              </View>
              <Text style={styles.empId}>#{member.employee_id}</Text>
            </View>
          ))
        )}
        <View style={{ height: 20 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    paddingHorizontal: 24, paddingVertical: 16,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary },
  headerSubtitle: { fontSize: 14, color: Colors.textSecondary, marginTop: 2 },
  scrollView: { flex: 1 },
  content: { paddingHorizontal: 16, paddingTop: 12 },
  centerContainer: { flex: 1, justifyContent: 'center', alignItems: 'center', paddingVertical: 80 },
  loadingText: { fontSize: 14, color: Colors.textSecondary, marginTop: 12 },
  emptyText: { fontSize: 16, color: Colors.textSecondary },
  memberCard: {
    flexDirection: 'row', alignItems: 'center',
    backgroundColor: Colors.cardBackground, borderRadius: 12,
    padding: 14, marginBottom: 8,
    borderWidth: 1, borderColor: Colors.border,
  },
  memberAvatar: {
    width: 44, height: 44, borderRadius: 22,
    backgroundColor: Colors.primary, justifyContent: 'center', alignItems: 'center',
  },
  avatarText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  memberInfo: { flex: 1, marginLeft: 12 },
  memberName: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  memberDesignation: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  memberMeta: { flexDirection: 'row', alignItems: 'center', marginTop: 4, gap: 8 },
  roleBadge: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 4 },
  roleText: { fontSize: 10, fontWeight: '700' },
  deptText: { fontSize: 11, color: Colors.textSecondary },
  empId: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
});
