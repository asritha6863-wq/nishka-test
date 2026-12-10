import React, { useEffect, useState, useCallback, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { useModulesStore } from '../../store/modulesStore';
import { attendanceAPI, leaveAPI } from '../../services/api';
import { PinStoreCard } from '../../components/attendance/PinStoreCard';
import { usePunch, getGPS } from '../../components/attendance/usePunch';
import { SelfieModal } from '../../components/attendance/SelfieModal';
import Colors from '../../constants/Colors';
import { getCurrentLocation } from '../../components/LocationGate';

import { BackButton } from '../../components/BackButton';

const LEAVE_TYPE_COLORS: Record<string, string> = {
  annual: '#3B82F6',
  week_off: '#0F766E',
};

const LEAVE_TYPE_LABELS: Record<string, string> = {
  annual: 'Annual Leave',
  week_off: 'Week Off',
};

// pt.502 — week offs earned by working a full week; unused ones lapse at year end
const remainingText = (type: string, b: any) =>
  type === 'week_off' ? `${b.total - b.used} to take · earned this year, lapses ${b.lapses_on || '31/12'}` : `${b.total - b.used} remaining`;

const geoText = (t: any) => {
  const pa = t.punch_approval;
  if (t.geo_status === 'pending_approval') return `Punched in at ${t.geo_branch} — waiting for ${pa?.approver_name ? pa.approver_name.split(' ')[0] : 'your manager'} to approve (not one of your punch-in places)`;
  if (t.geo_status === 'other_store_approved') return `Punched in at ${t.geo_branch} — approved by ${pa?.decided_by_name || 'your manager'}`;
  if (t.geo_status === 'within_range') return `Punched in at ${t.geo_branch}`;
  if (t.geo_status === 'other_store') return `Punched in at ${t.geo_branch} (another store)`;
  if (t.geo_status === 'store_pin_missing') return `Punched in — ${t.geo_branch} has no GPS pin yet, so this punch is marked for HR`;
  return `Punched in ${Math.round(t.geo_distance_m || 0)} m away from ${t.geo_branch} — your manager can see this`;
};

export default function AttendanceHub() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const myDutyOn = useModulesStore((s) => s.modules).my_duty !== false;   // pt.634 — Permission Center → My Duty
  useEffect(() => { if (user?.employee_id) useModulesStore.getState().load(user.employee_id); }, [user?.employee_id]);   // opened by a link: Home has not loaded the ticks yet
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [todayStatus, setTodayStatus] = useState<any>(null);
  const [summary, setSummary] = useState<any>(null);
  const [pendingLeaves, setPendingLeaves] = useState<any[]>([]);
  const [faceStatus, setFaceStatus] = useState<any>(null);
  const [punchRules, setPunchRules] = useState<any>(null); // pt.432 — mobile punch-in rules for this person
  const [boardAllowed, setBoardAllowed] = useState(false); // pt.505 — Staff Attendance board
  const [outPassActive, setOutPassActive] = useState(false);
  const [goingOut, setGoingOut] = useState(false);
  const [returningIn, setReturningIn] = useState(false);
  const heartbeatRef = useRef<any>(null);

  // Check if user is a manager/approver
  const isManager = ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'coo', 'hr', 'superadmin', 'chairman'].includes(user?.role || '');

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const [todayRes, summaryRes, faceRes, outPassRes, rulesRes] = await Promise.all([
        attendanceAPI.getTodayStatus(user.employee_id),
        attendanceAPI.getSummary(user.employee_id),
        attendanceAPI.getFaceStatus(user.employee_id),
        attendanceAPI.getOutPasses(user.employee_id),
        attendanceAPI.getMobileRules(user.employee_id).catch(() => null),
      ]);
      
      setTodayStatus(todayRes.data);
      setSummary(summaryRes.data);
      setFaceStatus(faceRes.data);
      setPunchRules(rulesRes?.data || null);
      attendanceAPI.getBoardAccess(user.employee_id).then((r) => setBoardAllowed(!!r.data?.allowed)).catch(() => setBoardAllowed(false));
      
      // Check for active out-pass
      const passes = outPassRes.data?.passes || [];
      const active = passes.find((p: any) => p.status === 'active');
      setOutPassActive(!!active);
      
      // Load pending approvals for managers
      if (isManager) {
        const pendingRes = await leaveAPI.getPendingApprovals(user.employee_id);
        setPendingLeaves(pendingRes.data.requests || []);
      }
    } catch (error) {
      console.error('Failed to load attendance data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, isManager]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  // pt.448 — punch-in / out (GPS + selfie / face match) is the shared flow, also used by the home card
  const punch = usePunch({ employeeId: user?.employee_id, enabled: !(punchRules && punchRules.enabled === false), disabledReason: punchRules?.reason, needSelfie: faceStatus?.status === 'approved' || !!punchRules?.selfie_required, onDone: loadData });
  const { checkingIn, checkingOut, actionError, setActionError, handleCheckIn, handleCheckOut } = punch;

  // Going Out handler
  const handleGoingOut = async () => {
    if (!user?.employee_id) return;
    setGoingOut(true);
    setActionError(null);
    try {
      await attendanceAPI.createOutPass(user.employee_id, 'Going out');
      setOutPassActive(true);
      await loadData();
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || 'Failed to create out-pass');
    } finally {
      setGoingOut(false);
    }
  };

  // Return from out-pass
  const handleReturnIn = async () => {
    if (!user?.employee_id) return;
    setReturningIn(true);
    setActionError(null);
    try {
      const gps = await getGPS();
      await attendanceAPI.returnFromOutPass({ employee_id: user.employee_id, ...gps });
      setOutPassActive(false);
      await loadData();
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || error?.message || 'Failed to confirm return');
    } finally {
      setReturningIn(false);
    }
  };

  // GPS heartbeat every 5 minutes while checked in
  useEffect(() => {
    const isCheckedIn = todayStatus?.status === 'present' && todayStatus?.check_in_time && !todayStatus?.check_out_time;
    if (isCheckedIn && user?.employee_id) {
      const sendHeartbeat = () => {
        const loc = getCurrentLocation();
        if (loc) {
          attendanceAPI.sendHeartbeat({
            employee_id: user.employee_id,
            latitude: loc.latitude,
            longitude: loc.longitude,
          }).catch(() => {});
        }
      };
      // Send immediately then every 5 minutes
      sendHeartbeat();
      heartbeatRef.current = setInterval(sendHeartbeat, 5 * 60 * 1000);
      return () => { if (heartbeatRef.current) clearInterval(heartbeatRef.current); };
    } else {
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
    }
  }, [todayStatus?.status, todayStatus?.check_in_time, todayStatus?.check_out_time, user?.employee_id]);


  const formatTime = (isoString: string | null) => {
    if (!isoString) return '--:--';
    const date = new Date(isoString);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '';
    const parts = dateStr.substring(0, 10).split('-');
    if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
    return dateStr;
  };

  const getStatusBadge = () => {
    if (!todayStatus) return null;
    
    if (todayStatus.status === 'on_leave') {
      return (
        <View style={[styles.statusBadge, { backgroundColor: '#FEF3C7' }]}>
          <Text style={[styles.statusBadgeText, { color: '#D97706' }]}>On Leave</Text>
        </View>
      );
    }
    
    if (todayStatus.check_out_time) {
      return (
        <View style={[styles.statusBadge, { backgroundColor: '#D1FAE5' }]}>
          <Text style={[styles.statusBadgeText, { color: '#059669' }]}>Completed</Text>
        </View>
      );
    }
    
    if (todayStatus.check_in_time) {
      return (
        <View style={[styles.statusBadge, { backgroundColor: '#DBEAFE' }]}>
          <Text style={[styles.statusBadgeText, { color: '#2563EB' }]}>Working</Text>
        </View>
      );
    }
    
    return (
      <View style={[styles.statusBadge, { backgroundColor: '#FEE2E2' }]}>
        <Text style={[styles.statusBadgeText, { color: '#DC2626' }]}>Not Checked In</Text>
      </View>
    );
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton testID="back-btn" />
        <View style={styles.headerContent}>
          <Text style={styles.headerTitle}>Attendance & Leave</Text>
          <Text style={styles.headerSubtitle}>
            {(() => { const d = new Date(); const days = ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']; return `${days[d.getDay()]}, ${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; })()}
          </Text>
        </View>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Today's Status Card */}
        <View style={styles.todayCard} data-testid="today-status-card">
          <View style={styles.todayHeader}>
            <View>
              <Text style={styles.todayTitle}>Today's Status</Text>
              {getStatusBadge()}
            </View>
            <View style={styles.clockIcon}>
              <Ionicons name="time" size={40} color={Colors.primary} />
            </View>
          </View>

          {/* Times Row */}
          <View style={styles.timesRow}>
            <View style={styles.timeBlock}>
              <Ionicons name="log-in-outline" size={20} color="#059669" />
              <Text style={styles.timeLabel}>Check In</Text>
              <Text style={styles.timeValue}>{formatTime(todayStatus?.check_in_time)}</Text>
            </View>
            <View style={styles.timeDivider} />
            <View style={styles.timeBlock}>
              <Ionicons name="log-out-outline" size={20} color="#DC2626" />
              <Text style={styles.timeLabel}>Check Out</Text>
              <Text style={styles.timeValue}>{formatTime(todayStatus?.check_out_time)}</Text>
            </View>
            <View style={styles.timeDivider} />
            <View style={styles.timeBlock}>
              <Ionicons name="hourglass-outline" size={20} color="#7C3AED" />
              <Text style={styles.timeLabel}>Hours</Text>
              <Text style={styles.timeValue}>
                {todayStatus?.working_hours ? `${todayStatus.working_hours}h` : '--'}
              </Text>
            </View>
          </View>

          {/* pt.432 — where / how this person may punch from the phone, and today's geofence outcome */}
          {punchRules && !todayStatus?.check_in_time && (
            <View style={[styles.errorBanner, { backgroundColor: punchRules.enabled ? '#EFF6FF' : '#FFF7ED' }]} testID="punch-rules-hint">
              <Ionicons name={punchRules.enabled ? 'location-outline' : 'information-circle-outline'} size={16} color={punchRules.enabled ? '#1D4ED8' : '#C2410C'} />
              <Text style={[styles.errorText, { color: punchRules.enabled ? '#1E40AF' : '#9A3412' }]}>{punchRules.hint}</Text>
            </View>
          )}
          {/* pt.446 — the store manager / director pins the shop from where he stands (malls blur GPS; the doorway is best) */}
          {punchRules?.can_pin_store && !!punchRules?.stores?.length && user?.employee_id && (
            <PinStoreCard employeeId={user.employee_id} branch={punchRules.stores[0]} pin={punchRules.pin || null} onSaved={loadData} />
          )}
          {!!todayStatus?.check_in_time && todayStatus?.source === 'mobile' && !!todayStatus?.geo_status && (
            <View style={[styles.errorBanner, { backgroundColor: todayStatus.geo_status === 'within_range' ? '#ECFDF5' : '#FEF3C7' }]} testID="punch-geo-flag">
              <Ionicons name={todayStatus.geo_status === 'within_range' ? 'checkmark-circle-outline' : 'alert-circle-outline'} size={16} color={todayStatus.geo_status === 'within_range' ? '#047857' : '#92400E'} />
              <Text style={[styles.errorText, { color: todayStatus.geo_status === 'within_range' ? '#065F46' : '#92400E' }]}>
                {geoText(todayStatus)}
              </Text>
            </View>
          )}
          {!!todayStatus?.machine_punches?.length && (
            <View style={[styles.errorBanner, { backgroundColor: '#EFF6FF' }]} testID="punch-machine-line">
              <Ionicons name="finger-print-outline" size={16} color="#1D4ED8" />
              <Text style={[styles.errorText, { color: '#1E40AF' }]}>
                {`Punch machine${todayStatus.machine_branch ? ` (${todayStatus.machine_branch})` : ''}: ${todayStatus.machine_punches.map((p: any) => `${p.at} ${p.state}`).join(' · ')}`}
              </Text>
            </View>
          )}
          {todayStatus?.punch_approval?.status === 'rejected' && !todayStatus?.check_in_time && (
            <View style={[styles.errorBanner, { backgroundColor: '#FEF2F2' }]} testID="punch-rejected-banner">
              <Ionicons name="close-circle-outline" size={16} color="#B91C1C" />
              <Text style={[styles.errorText, { color: '#991B1B' }]}>
                {`Your punch at ${todayStatus.punch_approval.store} was rejected by ${todayStatus.punch_approval.decided_by_name || 'your manager'}${todayStatus.punch_approval.note ? `: ${todayStatus.punch_approval.note}` : ''}. Please punch in at one of your own stores.`}
              </Text>
            </View>
          )}

          {/* Action Error */}
          {actionError && (
            <View style={styles.errorBanner}>
              <Ionicons name="alert-circle" size={16} color="#DC2626" />
              <Text style={styles.errorText}>{actionError}</Text>
            </View>
          )}

          {/* Check In/Out Buttons */}
          {todayStatus?.status !== 'on_leave' && (
            <View style={styles.actionButtons}>
              {!todayStatus?.check_in_time ? (
                <TouchableOpacity
                  style={[styles.actionBtn, styles.checkInBtn, punchRules?.enabled === false && { opacity: 0.45 }]}
                  onPress={handleCheckIn}
                  disabled={checkingIn}
                  testID="check-in-btn"
                >
                  {checkingIn ? (
                    <ActivityIndicator size="small" color="#FFF" />
                  ) : (
                    <>
                      <Ionicons name="log-in" size={20} color="#FFF" />
                      <Text style={styles.actionBtnText}>{punchRules?.enabled === false ? 'Use the BioTime machine' : punchRules?.selfie_required ? 'Punch In · selfie' : 'Punch In'}</Text>
                    </>
                  )}
                </TouchableOpacity>
              ) : !todayStatus?.check_out_time ? (
                <View style={{ width: '100%', gap: 10 }}>
                  <TouchableOpacity
                    style={[styles.actionBtn, styles.checkOutBtn]}
                    onPress={handleCheckOut}
                    disabled={checkingOut}
                    testID="check-out-btn"
                  >
                    {checkingOut ? (
                      <ActivityIndicator size="small" color="#FFF" />
                    ) : (
                      <>
                        <Ionicons name="log-out" size={20} color="#FFF" />
                        <Text style={styles.actionBtnText}>Check Out</Text>
                      </>
                    )}
                  </TouchableOpacity>
                  
                  {/* Going Out / Return Button */}
                  {!outPassActive ? (
                    <TouchableOpacity
                      style={[styles.actionBtn, { backgroundColor: '#D97706' }]}
                      onPress={handleGoingOut}
                      disabled={goingOut}
                      data-testid="going-out-btn"
                    >
                      {goingOut ? (
                        <ActivityIndicator size="small" color="#FFF" />
                      ) : (
                        <>
                          <Ionicons name="walk-outline" size={20} color="#FFF" />
                          <Text style={styles.actionBtnText}>Going Out</Text>
                        </>
                      )}
                    </TouchableOpacity>
                  ) : (
                    <TouchableOpacity
                      style={[styles.actionBtn, { backgroundColor: '#059669' }]}
                      onPress={handleReturnIn}
                      disabled={returningIn}
                      data-testid="return-btn"
                    >
                      {returningIn ? (
                        <ActivityIndicator size="small" color="#FFF" />
                      ) : (
                        <>
                          <Ionicons name="return-down-back" size={20} color="#FFF" />
                          <Text style={styles.actionBtnText}>I'm Back (Return)</Text>
                        </>
                      )}
                    </TouchableOpacity>
                  )}
                  
                  {outPassActive && (
                    <View style={{ backgroundColor: '#FEF3C7', padding: 10, borderRadius: 8, alignItems: 'center' }}>
                      <Text style={{ fontSize: 12, color: '#92400E', fontWeight: '600' }}>
                        Out-pass active. Return to branch within 1 hour to avoid auto check-out.
                      </Text>
                    </View>
                  )}
                </View>
              ) : (
                <View style={styles.completedMessage}>
                  <Ionicons name="checkmark-circle" size={20} color="#059669" />
                  <Text style={styles.completedText}>Day completed!</Text>
                </View>
              )}
            </View>
          )}
        </View>

        {/* Leave Balance Card */}
        {summary?.leave_balance && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Leave Balance</Text>
            <View style={styles.leaveBalanceGrid} data-testid="leave-balance-grid">
              {Object.entries(summary.leave_balance).map(([type, balance]: [string, any]) => (
                <View key={type} style={styles.leaveBalanceCard} testID={`leave-balance-${type}`}>
                  <View style={[styles.leaveTypeIndicator, { backgroundColor: LEAVE_TYPE_COLORS[type] || '#6B7280' }]} />
                  <Text style={styles.leaveTypeName}>{LEAVE_TYPE_LABELS[type] || type}</Text>
                  <View style={styles.leaveBalanceNumbers}>
                    <Text style={styles.leaveUsed}>{balance.used}</Text>
                    <Text style={styles.leaveSlash}>/</Text>
                    <Text style={styles.leaveTotal}>{balance.total}</Text>
                  </View>
                  <Text style={styles.leaveRemaining}>{remainingText(type, balance)}</Text>
                </View>
              ))}
            </View>
          </View>
        )}

        {/* Quick Actions */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Actions</Text>
          <View style={styles.quickActionsGrid}>
            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/request-leave' as any)}
              data-testid="request-leave-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#EEF2FF' }]}>
                <Ionicons name="calendar-outline" size={24} color="#4F46E5" />
              </View>
              <Text style={styles.quickActionTitle}>Request Leave</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/my-leaves' as any)}
              data-testid="my-leaves-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#FEF3C7' }]}>
                <Ionicons name="list-outline" size={24} color="#D97706" />
              </View>
              <Text style={styles.quickActionTitle}>My Leaves</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/history' as any)}
              data-testid="attendance-history-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#D1FAE5' }]}>
                <Ionicons name="time-outline" size={24} color="#059669" />
              </View>
              <Text style={styles.quickActionTitle}>History</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/my-month' as any)}
              testID="my-month-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#E0E7FF' }]}>
                <Ionicons name="calendar-number-outline" size={24} color="#4338CA" />
              </View>
              <Text style={styles.quickActionTitle}>My Month</Text>
            </TouchableOpacity>

            {myDutyOn && (
            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/my-roster' as any)}
              testID="my-roster-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#E0E7FF' }]}>
                <Ionicons name="calendar-number-outline" size={24} color="#4F46E5" />
              </View>
              <Text style={styles.quickActionTitle}>My Duty</Text>
            </TouchableOpacity>
            )}

            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/holidays' as any)}
              data-testid="holidays-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: '#FEE2E2' }]}>
                <Ionicons name="flag-outline" size={24} color="#DC2626" />
              </View>
              <Text style={styles.quickActionTitle}>Holidays</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionCard}
              onPress={() => router.push('/attendance/face-register' as any)}
              data-testid="face-register-btn"
            >
              <View style={[styles.quickActionIcon, { backgroundColor: faceStatus?.status === 'approved' ? '#D1FAE5' : '#FFF7ED' }]}>
                <Ionicons
                  name={faceStatus?.status === 'approved' ? 'shield-checkmark' : 'scan-outline'}
                  size={24}
                  color={faceStatus?.status === 'approved' ? '#059669' : '#EA580C'}
                />
              </View>
              <Text style={styles.quickActionTitle}>
                {faceStatus?.status === 'approved' ? 'Face OK' : faceStatus?.status === 'pending' ? 'Face Pending' : 'Register Face'}
              </Text>
            </TouchableOpacity>

            {boardAllowed && (
              <TouchableOpacity
                style={styles.quickActionCard}
                onPress={() => router.push('/attendance/board' as any)}
                testID="staff-board-btn"
              >
                <View style={[styles.quickActionIcon, { backgroundColor: '#DCFCE7' }]}>
                  <Ionicons name="people-circle-outline" size={24} color="#047857" />
                </View>
                <Text style={styles.quickActionTitle}>Staff Attendance</Text>
              </TouchableOpacity>
            )}

            {isManager && (
              <TouchableOpacity
                style={styles.quickActionCard}
                onPress={() => router.push('/attendance/team' as any)}
                testID="team-attendance-btn"
              >
                <View style={[styles.quickActionIcon, { backgroundColor: '#FCE7F3' }]}>
                  <Ionicons name="people-outline" size={24} color="#DB2777" />
                </View>
                <Text style={styles.quickActionTitle}>Team</Text>
              </TouchableOpacity>
            )}
          </View>
        </View>

        {/* Pending Leave Approvals (Managers Only) */}
        {isManager && pendingLeaves.length > 0 && (
          <View style={styles.section}>
            <View style={styles.sectionHeader}>
              <Text style={styles.sectionTitle}>Pending Approvals</Text>
              <View style={styles.pendingBadge}>
                <Text style={styles.pendingBadgeText}>{pendingLeaves.length}</Text>
              </View>
            </View>
            <View style={styles.pendingList} data-testid="pending-approvals-list">
              {pendingLeaves.slice(0, 5).map((leave) => (
                <TouchableOpacity
                  key={leave.leave_id}
                  style={styles.pendingCard}
                  onPress={() => router.push(`/attendance/approve/${leave.leave_id}` as any)}
                  data-testid={`pending-leave-${leave.leave_id}`}
                >
                  <View style={[styles.leaveTypeDot, { backgroundColor: LEAVE_TYPE_COLORS[leave.leave_type] || '#6B7280' }]} />
                  <View style={styles.pendingInfo}>
                    <Text style={styles.pendingName}>{leave.employee_name}</Text>
                    <Text style={styles.pendingDates}>
                      {formatDate(leave.start_date)} - {formatDate(leave.end_date)} ({leave.days_count} days)
                    </Text>
                    <Text style={styles.pendingType}>{LEAVE_TYPE_LABELS[leave.leave_type] || leave.leave_type}</Text>
                  </View>
                  <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
                </TouchableOpacity>
              ))}
            </View>
          </View>
        )}

        {/* Monthly Summary */}
        {summary?.attendance_summary && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>This Month</Text>
            <View style={styles.monthlySummary} data-testid="monthly-summary">
              <View style={styles.summaryItem}>
                <Text style={styles.summaryValue}>{summary.attendance_summary.present_days}</Text>
                <Text style={styles.summaryLabel}>Days Present</Text>
              </View>
              <View style={styles.summaryDivider} />
              <View style={styles.summaryItem}>
                <Text style={styles.summaryValue}>{summary.attendance_summary.leave_days}</Text>
                <Text style={styles.summaryLabel}>Days on Leave</Text>
              </View>
              <View style={styles.summaryDivider} />
              <View style={styles.summaryItem}>
                <Text style={styles.summaryValue}>{summary.attendance_summary.total_working_hours}h</Text>
                <Text style={styles.summaryLabel}>Total Hours</Text>
              </View>
            </View>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>

      <SelfieModal visible={punch.showSelfieModal} step={punch.selfieStep} videoRef={punch.selfieVideoRef} onClose={punch.closeSelfie} onVerify={punch.doCheckInWithFace} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    fontSize: 14,
    color: Colors.textSecondary,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.white,
  },
  backButton: {
    padding: 8,
    marginRight: 8,
  },
  headerContent: {
    flex: 1,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  scrollView: {
    flex: 1,
  },
  todayCard: {
    margin: 16,
    padding: 20,
    backgroundColor: Colors.white,
    borderRadius: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.08,
    shadowRadius: 8,
    elevation: 3,
  },
  todayHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 20,
  },
  todayTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  clockIcon: {
    opacity: 0.3,
  },
  statusBadge: {
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
    alignSelf: 'flex-start',
  },
  statusBadgeText: {
    fontSize: 12,
    fontWeight: '600',
  },
  timesRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
    paddingVertical: 16,
    backgroundColor: '#F9FAFB',
    borderRadius: 12,
    marginBottom: 16,
  },
  timeBlock: {
    alignItems: 'center',
    flex: 1,
  },
  timeDivider: {
    width: 1,
    height: 40,
    backgroundColor: Colors.border,
  },
  timeLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  timeValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 2,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FEE2E2',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
  },
  errorText: {
    marginLeft: 8,
    fontSize: 13,
    color: '#DC2626',
    flex: 1,
  },
  actionButtons: {
    alignItems: 'center',
  },
  actionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    paddingHorizontal: 32,
    borderRadius: 12,
    gap: 8,
    minWidth: 180,
  },
  checkInBtn: {
    backgroundColor: '#059669',
  },
  checkOutBtn: {
    backgroundColor: '#DC2626',
  },
  actionBtnText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFF',
  },
  completedMessage: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  completedText: {
    fontSize: 15,
    color: '#059669',
    fontWeight: '600',
  },
  section: {
    marginHorizontal: 16,
    marginTop: 8,
    marginBottom: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  pendingBadge: {
    backgroundColor: '#EF4444',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
    marginLeft: 8,
    marginBottom: 12,
  },
  pendingBadgeText: {
    color: '#FFF',
    fontSize: 11,
    fontWeight: '700',
  },
  leaveBalanceGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  leaveBalanceCard: {
    flex: 1,
    minWidth: '45%',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 14,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  leaveTypeIndicator: {
    width: 4,
    height: 4,
    borderRadius: 2,
    marginBottom: 8,
  },
  leaveTypeName: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  leaveBalanceNumbers: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  leaveUsed: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  leaveSlash: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginHorizontal: 2,
  },
  leaveTotal: {
    fontSize: 16,
    color: Colors.textSecondary,
  },
  leaveRemaining: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  quickActionsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  quickActionCard: {
    flex: 1,
    minWidth: '45%',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  quickActionIcon: {
    width: 48,
    height: 48,
    borderRadius: 12,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 8,
  },
  quickActionTitle: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  pendingList: {
    gap: 8,
  },
  pendingCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 14,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  leaveTypeDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 12,
  },
  pendingInfo: {
    flex: 1,
  },
  pendingName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  pendingDates: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  pendingType: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  monthlySummary: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  summaryItem: {
    flex: 1,
    alignItems: 'center',
  },
  summaryDivider: {
    width: 1,
    backgroundColor: Colors.border,
  },
  summaryValue: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  summaryLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
    textAlign: 'center',
  },
  modalOverlay: {
    flex: 1, backgroundColor: 'rgba(0,0,0,0.6)',
    justifyContent: 'center', alignItems: 'center', padding: 20,
  },
  selfieModalContent: {
    backgroundColor: Colors.cardBackground, borderRadius: 20,
    padding: 24, width: '100%', maxWidth: 420, alignItems: 'center',
  },
  selfieModalHeader: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    width: '100%', marginBottom: 8,
  },
  selfieModalTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  selfieModalSubtext: {
    fontSize: 14, color: Colors.textSecondary, textAlign: 'center', marginBottom: 16,
  },
  selfieVideoContainer: { width: '100%', alignItems: 'center', borderRadius: 12, overflow: 'hidden' },
  selfieMatchingRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 16 },
  selfieMatchingText: { fontSize: 15, color: Colors.primary, fontWeight: '600' },
});
