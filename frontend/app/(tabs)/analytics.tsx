import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Modal, Dimensions,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { analyticsAPI, alertsAPI, authedUrl } from '../../services/api';
import Colors from '../../constants/Colors';
import { Linking } from 'react-native';
import { DownloadOnly } from '../../components/DownloadOnly';

const API_BASE = process.env.EXPO_PUBLIC_API_URL || '';

const { width: SCREEN_W } = Dimensions.get('window');

// ─── Helpers ──────────────────────────────────────────
const pct = (n: number, d: number) => (d > 0 ? Math.round((n / d) * 100) : 0);
const fmtNum = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));
const fmtVal = (v: number) => {
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return String(Math.round(v));
};

const STATUS_COLORS: Record<string, string> = {
  created: '#90A4AE', accepted: '#42A5F5', in_progress: '#FFA726',
  under_review: '#AB47BC', approved: '#66BB6A', rejected: '#EF5350',
  cancelled: '#BDBDBD',
  todo: '#90A4AE', in_review: '#AB47BC', done: '#66BB6A',   // Tasks phase 1 statuses
};
const STAGE_COLORS: Record<string, string> = {
  new: '#42A5F5', contacted: '#29B6F6', qualified: '#26C6DA',
  proposal: '#FFA726', negotiation: '#FF7043', won: '#66BB6A', lost: '#EF5350',
};
const PRIORITY_COLORS: Record<string, string> = {
  low: '#66BB6A', medium: '#FFA726', high: '#EF5350', critical: '#D32F2F',
};

// ─── Stat Card ────────────────────────────────────────
const StatCard = ({ icon, label, value, color, sub }: {
  icon: string; label: string; value: string | number; color: string; sub?: string;
}) => (
  <View style={[s.statCard]} data-testid={`stat-${label.toLowerCase().replace(/\s+/g, '-')}`}>
    <View style={[s.statIcon, { backgroundColor: color + '18' }]}>
      <Ionicons name={icon as any} size={20} color={color} />
    </View>
    <Text style={s.statValue}>{value}</Text>
    <Text style={s.statLabel}>{label}</Text>
    {sub ? <Text style={s.statSub}>{sub}</Text> : null}
  </View>
);

// ─── Progress Bar ─────────────────────────────────────
const ProgressBar = ({ value, max, color, label, count }: {
  value: number; max: number; color: string; label: string; count: number;
}) => {
  const w = max > 0 ? Math.max((value / max) * 100, 2) : 0;
  return (
    <View style={s.progressRow}>
      <View style={s.progressLabelWrap}>
        <Text style={s.progressLabel}>{label}</Text>
        <Text style={s.progressCount}>{count}</Text>
      </View>
      <View style={s.progressTrack}>
        <View style={[s.progressFill, { width: `${w}%` as any, backgroundColor: color }]} />
      </View>
    </View>
  );
};

// ─── Section Header ───────────────────────────────────
const Section = ({ title, icon, children }: { title: string; icon: string; children: React.ReactNode }) => (
  <View style={s.section}>
    <View style={s.sectionHead}>
      <Ionicons name={icon as any} size={18} color={Colors.primary} />
      <Text style={s.sectionTitle}>{title}</Text>
    </View>
    {children}
  </View>
);

// ═══════════════════════════════════════════════════════
// MAIN COMPONENT
// ═══════════════════════════════════════════════════════
export default function AnalyticsTab() {
  const user = useAuthStore((s) => s.user);
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [alerts, setAlerts] = useState<any>(null);
  const [branchModal, setBranchModal] = useState<any>(null);
  const [empModal, setEmpModal] = useState<any>(null);
  const [drillLoading, setDrillLoading] = useState(false);

  const load = useCallback(async () => {
    try {
      const [dashRes, alertRes] = await Promise.all([
        analyticsAPI.getDashboard(),
        alertsAPI.getSummary().catch(() => ({ data: null })),
      ]);
      setData(dashRes.data);
      setAlerts(alertRes.data);
    } catch (e) { console.log('Analytics load error', e); }
    setLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(); };

  // ── Drill-down handlers ──
  const openBranch = async (bid: string) => {
    setDrillLoading(true);
    setBranchModal({ loading: true });
    try {
      const res = await analyticsAPI.getBranchDrilldown(bid);
      setBranchModal(res.data);
    } catch { setBranchModal(null); }
    setDrillLoading(false);
  };

  const openEmployee = async (eid: string) => {
    setDrillLoading(true);
    setEmpModal({ loading: true });
    try {
      const res = await analyticsAPI.getEmployeeDrilldown(eid);
      setEmpModal(res.data);
    } catch { setEmpModal(null); }
    setDrillLoading(false);
  };

  // ── Loading state ──
  if (loading) {
    return (
      <SafeAreaView style={s.container}>
        <View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      </SafeAreaView>
    );
  }

  if (!data) {
    return (
      <SafeAreaView style={s.container}>
        <View style={s.center}>
          <Ionicons name="alert-circle-outline" size={48} color={Colors.textSecondary} />
          <Text style={{ color: Colors.textSecondary, marginTop: 12 }}>Failed to load analytics</Text>
          <TouchableOpacity onPress={load} style={s.retryBtn}><Text style={s.retryTxt}>Retry</Text></TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  const { overview, tasks, crm, tickets, branch_rankings } = data;
  const topAssignees = tasks?.top_assignees || [];
  const taskStatuses = Object.entries(tasks?.by_status || {}) as [string, number][];
  const taskTotal = tasks?.total || 0;
  const crmStages = Object.entries(crm?.by_stage || {}) as [string, number][];
  const crmTotal = crm?.total_leads || 0;

  return (
    <SafeAreaView style={s.container}>
      {/* Header */}
      <View style={s.header}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
          <View>
            <Text style={s.headerTitle} data-testid="analytics-header">Analytics</Text>
            <Text style={s.headerSub}>Company-wide insights & metrics</Text>
          </View>
          <DownloadOnly><TouchableOpacity
            style={s.exportBtn}
            onPress={() => Linking.openURL(authedUrl(`${API_BASE}/api/analytics/export-pdf`))}
            data-testid="export-pdf-btn"
          >
            <Ionicons name="download-outline" size={16} color="#fff" />
            <Text style={s.exportBtnTxt}>PDF</Text>
          </TouchableOpacity></DownloadOnly>
        </View>
      </View>

      <ScrollView
        style={s.scroll}
        contentContainerStyle={s.scrollContent}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        {/* ── Active Alerts Banner ── */}
        {alerts && (alerts.overdue_tasks > 0 || alerts.sla_breached_tickets > 0) && (
          <View style={s.alertBanner} data-testid="alerts-banner">
            <View style={s.alertIconWrap}>
              <Ionicons name="warning" size={20} color="#D32F2F" />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.alertTitle}>Active Alerts</Text>
              <View style={s.alertItems}>
                {alerts.overdue_tasks > 0 && (
                  <View style={s.alertChip}>
                    <Ionicons name="time" size={12} color="#E65100" />
                    <Text style={s.alertChipTxt}>{alerts.overdue_tasks} overdue tasks</Text>
                  </View>
                )}
                {alerts.sla_breached_tickets > 0 && (
                  <View style={[s.alertChip, { backgroundColor: '#FFEBEE' }]}>
                    <Ionicons name="alert-circle" size={12} color="#C62828" />
                    <Text style={[s.alertChipTxt, { color: '#C62828' }]}>{alerts.sla_breached_tickets} SLA breaches</Text>
                  </View>
                )}
              </View>
            </View>
          </View>
        )}

        {/* ── Overview Cards ── */}
        <View style={s.statsGrid} data-testid="overview-stats">
          <StatCard icon="people" label="Employees" value={overview.total_employees} color="#5C6BC0" />
          <StatCard icon="business" label="Branches" value={overview.total_branches} color="#26A69A" />
          <StatCard icon="checkbox" label="Tasks" value={fmtNum(overview.total_tasks)} color="#FFA726" sub={`${tasks.completion_rate}% done`} />
          <StatCard icon="ticket" label="Tickets" value={overview.total_tickets} color="#AB47BC" sub={`${tickets.open} open`} />
          <StatCard icon="people-circle" label="CRM Leads" value={fmtNum(overview.total_crm_leads)} color="#EC407A" sub={`${crm.conversion_rate}% won`} />
          <StatCard icon="document-text" label="Forms" value={overview.total_forms} color="#42A5F5" />
        </View>

        {/* ── Task Analytics ── */}
        <Section title="Task Analytics" icon="bar-chart-outline">
          <View style={s.card}>
            <View style={s.cardRow}>
              <View style={s.miniStat}>
                <Text style={s.miniVal}>{tasks.completion_rate}%</Text>
                <Text style={s.miniLabel}>Completion</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={[s.miniVal, { color: Colors.error }]}>{tasks.overdue}</Text>
                <Text style={s.miniLabel}>Overdue</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={s.miniVal}>{taskTotal}</Text>
                <Text style={s.miniLabel}>Total</Text>
              </View>
            </View>
            <View style={s.divider} />
            <Text style={s.subHead}>By Status</Text>
            {taskStatuses.sort((a, b) => (b[1] as number) - (a[1] as number)).map(([status, count]) => (
              <ProgressBar
                key={status}
                label={status.replace(/_/g, ' ')}
                count={count as number}
                value={count as number}
                max={taskTotal}
                color={STATUS_COLORS[status] || '#90A4AE'}
              />
            ))}
            {Object.keys(tasks?.by_priority || {}).length > 0 && (
              <>
                <Text style={[s.subHead, { marginTop: 12 }]}>By Priority</Text>
                {(Object.entries(tasks.by_priority) as [string, number][]).map(([p, c]) => (
                  <ProgressBar key={p} label={p} count={c} value={c} max={taskTotal} color={PRIORITY_COLORS[p] || '#90A4AE'} />
                ))}
              </>
            )}
          </View>
        </Section>

        {/* ── CRM Pipeline ── */}
        <Section title="CRM Pipeline" icon="funnel-outline">
          <View style={s.card}>
            <View style={s.cardRow}>
              <View style={s.miniStat}>
                <Text style={s.miniVal}>{crm.conversion_rate}%</Text>
                <Text style={s.miniLabel}>Conversion</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={[s.miniVal, { color: '#66BB6A' }]}>{fmtVal(crm.won_value)}</Text>
                <Text style={s.miniLabel}>Won Value</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={s.miniVal}>{fmtVal(crm.pipeline_value)}</Text>
                <Text style={s.miniLabel}>Pipeline</Text>
              </View>
            </View>
            <View style={s.divider} />
            <Text style={s.subHead}>By Stage</Text>
            {crmStages.sort((a, b) => (b[1] as number) - (a[1] as number)).map(([stage, count]) => (
              <ProgressBar
                key={stage}
                label={stage}
                count={count as number}
                value={count as number}
                max={crmTotal}
                color={STAGE_COLORS[stage] || '#78909C'}
              />
            ))}
          </View>
        </Section>

        {/* ── Branch Rankings ── */}
        <Section title="Branch Rankings" icon="trophy-outline">
          <View style={s.card}>
            {(branch_rankings || []).length === 0 && (
              <Text style={s.emptyTxt}>No branch data available</Text>
            )}
            {(branch_rankings || []).map((br: any, i: number) => (
              <TouchableOpacity
                key={br.branch_id}
                style={[s.branchRow, i > 0 && s.branchBorder]}
                onPress={() => openBranch(br.branch_id)}
                activeOpacity={0.7}
                data-testid={`branch-row-${br.branch_id}`}
              >
                <View style={s.branchRank}>
                  <Text style={s.rankNum}>{i < 3 ? ['🥇','🥈','🥉'][i] : `#${i + 1}`}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={s.branchName}>{br.name}</Text>
                  <View style={s.branchMeta}>
                    <Text style={s.branchMetaTxt}>Tasks: {br.task_approved}/{br.task_total}</Text>
                    <Text style={s.branchMetaTxt}>Leads: {br.lead_won}/{br.lead_total}</Text>
                  </View>
                  <View style={s.progressTrack}>
                    <View style={[s.progressFill, { width: `${br.composite_score}%`, backgroundColor: Colors.primary }]} />
                  </View>
                </View>
                <View style={s.branchScore}>
                  <Text style={s.scoreVal}>{br.composite_score}</Text>
                  <Text style={s.scoreLbl}>Score</Text>
                </View>
                <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
              </TouchableOpacity>
            ))}
          </View>
        </Section>

        {/* ── Top Performers ── */}
        <Section title="Top Performers" icon="star-outline">
          <View style={s.card}>
            {topAssignees.length === 0 && <Text style={s.emptyTxt}>No task data available</Text>}
            {topAssignees.map((emp: any, i: number) => (
              <TouchableOpacity
                key={emp.employee_id}
                style={[s.perfRow, i > 0 && s.branchBorder]}
                onPress={() => openEmployee(emp.employee_id)}
                activeOpacity={0.7}
                data-testid={`performer-${emp.employee_id}`}
              >
                <View style={[s.avatar, { backgroundColor: ['#5C6BC0','#26A69A','#EC407A','#FFA726','#AB47BC'][i % 5] }]}>
                  <Text style={s.avatarTxt}>{(emp.name || '?')[0]}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={s.perfName}>{emp.name}</Text>
                  <Text style={s.perfDept}>{emp.department || emp.branch || ''}</Text>
                </View>
                <View style={s.perfStats}>
                  <Text style={s.perfRate}>{emp.rate}%</Text>
                  <Text style={s.perfCount}>{emp.approved}/{emp.total}</Text>
                </View>
                <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
              </TouchableOpacity>
            ))}
          </View>
        </Section>

        {/* ── Helpdesk Summary ── */}
        <Section title="Helpdesk" icon="headset-outline">
          <View style={s.card}>
            <View style={s.cardRow}>
              <View style={s.miniStat}>
                <Text style={s.miniVal}>{tickets.total}</Text>
                <Text style={s.miniLabel}>Total</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={[s.miniVal, { color: '#FFA726' }]}>{tickets.open}</Text>
                <Text style={s.miniLabel}>Open</Text>
              </View>
              <View style={s.miniStat}>
                <Text style={[s.miniVal, { color: '#66BB6A' }]}>{tickets.resolved}</Text>
                <Text style={s.miniLabel}>Resolved</Text>
              </View>
            </View>
            {tickets.total > 0 && (
              <>
                <View style={s.divider} />
                <View style={s.progressRow}>
                  <Text style={s.progressLabel}>Resolution Rate</Text>
                  <Text style={s.progressCount}>{pct(tickets.resolved, tickets.total)}%</Text>
                </View>
                <View style={s.progressTrack}>
                  <View style={[s.progressFill, { width: `${pct(tickets.resolved, tickets.total)}%`, backgroundColor: '#66BB6A' }]} />
                </View>
              </>
            )}
          </View>
        </Section>

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* ═══ Branch Drill-Down Modal ═══ */}
      <Modal visible={!!branchModal} animationType="slide" transparent onRequestClose={() => setBranchModal(null)}>
        <View style={s.modalOverlay}>
          <View style={s.modalSheet}>
            <View style={s.modalHandle} />
            {branchModal?.loading ? (
              <View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
            ) : branchModal ? (
              <ScrollView showsVerticalScrollIndicator={false}>
                {/* Header */}
                <View style={s.modalHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.modalTitle} data-testid="branch-drilldown-title">{branchModal.branch_name}</Text>
                    <Text style={s.modalSub}>Branch Analytics</Text>
                  </View>
                  <TouchableOpacity onPress={() => setBranchModal(null)} data-testid="close-branch-modal">
                    <Ionicons name="close-circle" size={28} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>

                {/* Task overview */}
                <View style={s.drillStats}>
                  <View style={s.drillStat}>
                    <Text style={s.drillStatVal}>{branchModal.tasks?.total || 0}</Text>
                    <Text style={s.drillStatLbl}>Tasks</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={[s.drillStatVal, { color: '#66BB6A' }]}>{branchModal.tasks?.completion_rate || 0}%</Text>
                    <Text style={s.drillStatLbl}>Complete</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={[s.drillStatVal, { color: Colors.error }]}>{branchModal.tasks?.overdue || 0}</Text>
                    <Text style={s.drillStatLbl}>Overdue</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={s.drillStatVal}>{branchModal.crm?.total_leads || 0}</Text>
                    <Text style={s.drillStatLbl}>Leads</Text>
                  </View>
                </View>

                {/* Task status */}
                {branchModal.tasks?.by_status && Object.keys(branchModal.tasks.by_status).length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>Task Status</Text>
                    {Object.entries(branchModal.tasks.by_status).map(([st, ct]) => (
                      <ProgressBar key={st} label={st.replace(/_/g, ' ')} count={ct as number} value={ct as number} max={branchModal.tasks.total} color={STATUS_COLORS[st] || '#90A4AE'} />
                    ))}
                  </View>
                )}

                {/* CRM leads */}
                {branchModal.crm?.by_stage && Object.keys(branchModal.crm.by_stage).length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>CRM Leads by Stage</Text>
                    {Object.entries(branchModal.crm.by_stage).map(([st, ct]) => (
                      <ProgressBar key={st} label={st} count={ct as number} value={ct as number} max={branchModal.crm.total_leads} color={STAGE_COLORS[st] || '#78909C'} />
                    ))}
                  </View>
                )}

                {/* Recent tasks */}
                {branchModal.tasks?.recent?.length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>Recent Tasks</Text>
                    {branchModal.tasks.recent.map((t: any, i: number) => (
                      <View key={i} style={s.taskRow}>
                        <View style={[s.taskDot, { backgroundColor: STATUS_COLORS[t.status] || '#90A4AE' }]} />
                        <View style={{ flex: 1 }}>
                          <Text style={s.taskTitle} numberOfLines={1}>{t.title}</Text>
                          <Text style={s.taskMeta}>{t.assigned_to_name} - {t.status?.replace(/_/g, ' ')}</Text>
                        </View>
                      </View>
                    ))}
                  </View>
                )}

                {/* Employees */}
                {branchModal.employees?.stats?.length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>Team Performance ({branchModal.employees.total})</Text>
                    {branchModal.employees.stats.map((emp: any) => (
                      <TouchableOpacity
                        key={emp.employee_id}
                        style={s.empRow}
                        onPress={() => { setBranchModal(null); setTimeout(() => openEmployee(emp.employee_id), 300); }}
                        data-testid={`branch-emp-${emp.employee_id}`}
                      >
                        <View style={[s.avatarSm, { backgroundColor: Colors.primary }]}>
                          <Text style={s.avatarSmTxt}>{(emp.name || '?')[0]}</Text>
                        </View>
                        <View style={{ flex: 1 }}>
                          <Text style={s.empName}>{emp.name}</Text>
                          <Text style={s.empDept}>{emp.designation || emp.department}</Text>
                        </View>
                        <Text style={s.empRate}>{emp.rate}%</Text>
                        <Text style={s.empCount}>{emp.approved}/{emp.total_tasks}</Text>
                        <Ionicons name="chevron-forward" size={14} color={Colors.textSecondary} />
                      </TouchableOpacity>
                    ))}
                  </View>
                )}
                <View style={{ height: 30 }} />
              </ScrollView>
            ) : null}
          </View>
        </View>
      </Modal>

      {/* ═══ Employee Drill-Down Modal ═══ */}
      <Modal visible={!!empModal} animationType="slide" transparent onRequestClose={() => setEmpModal(null)}>
        <View style={s.modalOverlay}>
          <View style={s.modalSheet}>
            <View style={s.modalHandle} />
            {empModal?.loading ? (
              <View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
            ) : empModal ? (
              <ScrollView showsVerticalScrollIndicator={false}>
                {/* Header */}
                <View style={s.modalHeader}>
                  <View style={[s.avatar, { backgroundColor: Colors.primary, marginRight: 12 }]}>
                    <Text style={s.avatarTxt}>{(empModal.employee?.name || '?')[0]}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.modalTitle} data-testid="employee-drilldown-title">{empModal.employee?.name}</Text>
                    <Text style={s.modalSub}>{empModal.employee?.designation || empModal.employee?.department || ''}</Text>
                    <Text style={[s.modalSub, { fontSize: 11 }]}>{empModal.employee?.branch_name || ''}</Text>
                  </View>
                  <TouchableOpacity onPress={() => setEmpModal(null)} data-testid="close-employee-modal">
                    <Ionicons name="close-circle" size={28} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>

                {/* View Profile button */}
                <TouchableOpacity
                  style={s.viewProfileBtn}
                  onPress={() => { setEmpModal(null); router.push(`/hr/user-detail?id=${empModal.employee?.employee_id}` as any); }}
                  data-testid="view-profile-btn"
                >
                  <Ionicons name="person-circle-outline" size={16} color={Colors.primary} />
                  <Text style={s.viewProfileTxt}>View Full Profile</Text>
                </TouchableOpacity>

                {/* Stats */}
                <View style={s.drillStats}>
                  <View style={s.drillStat}>
                    <Text style={s.drillStatVal}>{empModal.tasks?.total || 0}</Text>
                    <Text style={s.drillStatLbl}>Total</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={[s.drillStatVal, { color: '#66BB6A' }]}>{empModal.tasks?.completion_rate || 0}%</Text>
                    <Text style={s.drillStatLbl}>Done</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={[s.drillStatVal, { color: '#42A5F5' }]}>{empModal.tasks?.acceptance_rate || 0}%</Text>
                    <Text style={s.drillStatLbl}>Accepted</Text>
                  </View>
                  <View style={s.drillStat}>
                    <Text style={[s.drillStatVal, { color: Colors.error }]}>{empModal.tasks?.overdue || 0}</Text>
                    <Text style={s.drillStatLbl}>Overdue</Text>
                  </View>
                </View>

                {empModal.tasks?.avg_completion_days !== null && empModal.tasks?.avg_completion_days !== undefined && (
                  <View style={s.avgBox}>
                    <Ionicons name="timer-outline" size={16} color={Colors.primary} />
                    <Text style={s.avgTxt}>Avg completion: {empModal.tasks.avg_completion_days} days</Text>
                  </View>
                )}

                {/* Status breakdown */}
                {empModal.tasks?.by_status && Object.keys(empModal.tasks.by_status).length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>Task Status</Text>
                    {Object.entries(empModal.tasks.by_status).map(([st, ct]) => (
                      <ProgressBar key={st} label={st.replace(/_/g, ' ')} count={ct as number} value={ct as number} max={empModal.tasks.total} color={STATUS_COLORS[st] || '#90A4AE'} />
                    ))}
                  </View>
                )}

                {/* Priority breakdown */}
                {empModal.tasks?.by_priority && Object.keys(empModal.tasks.by_priority).length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>By Priority</Text>
                    {Object.entries(empModal.tasks.by_priority).map(([p, ct]) => (
                      <ProgressBar key={p} label={p} count={ct as number} value={ct as number} max={empModal.tasks.total} color={PRIORITY_COLORS[p] || '#90A4AE'} />
                    ))}
                  </View>
                )}

                {/* Task timeline */}
                {empModal.tasks?.timeline?.length > 0 && (
                  <View style={s.drillSection}>
                    <Text style={s.drillSecTitle}>Recent Tasks</Text>
                    {empModal.tasks.timeline.map((t: any, i: number) => (
                      <View key={i} style={s.taskRow}>
                        <View style={[s.taskDot, { backgroundColor: STATUS_COLORS[t.status] || '#90A4AE' }]} />
                        <View style={{ flex: 1 }}>
                          <Text style={s.taskTitle} numberOfLines={1}>{t.title}</Text>
                          <Text style={s.taskMeta}>
                            {t.priority} - {t.status?.replace(/_/g, ' ')}
                            {t.assigned_by_name ? ` (by ${t.assigned_by_name})` : ''}
                          </Text>
                          {t.due_date && <Text style={[s.taskMeta, { fontSize: 10 }]}>Due: {t.due_date}</Text>}
                        </View>
                      </View>
                    ))}
                  </View>
                )}
                <View style={{ height: 30 }} />
              </ScrollView>
            ) : null}
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

// ═══════════════════════════════════════════════════════
// STYLES
// ═══════════════════════════════════════════════════════
const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 40 },
  scroll: { flex: 1 },
  scrollContent: { paddingBottom: 20 },
  retryBtn: { marginTop: 16, backgroundColor: Colors.primary, paddingHorizontal: 24, paddingVertical: 10, borderRadius: 20 },
  retryTxt: { color: '#fff', fontWeight: '600' },

  // Header
  header: { padding: 20, paddingBottom: 8 },
  headerTitle: { fontSize: 24, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  exportBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: Colors.primary, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 20,
  },
  exportBtnTxt: { color: '#fff', fontSize: 12, fontWeight: '700' },
  viewProfileBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 6, justifyContent: 'center',
    backgroundColor: Colors.primary + '12', paddingVertical: 8, borderRadius: 10, marginBottom: 12,
  },
  viewProfileTxt: { fontSize: 13, fontWeight: '600', color: Colors.primary },

  // Stats Grid
  statsGrid: { flexDirection: 'row', flexWrap: 'wrap', paddingHorizontal: 12, paddingTop: 8, gap: 8 },

  // Alert Banner
  alertBanner: {
    flexDirection: 'row', marginHorizontal: 16, marginTop: 8, padding: 12,
    backgroundColor: '#FFF3E0', borderRadius: 12, borderWidth: 1, borderColor: '#FFE0B2',
    alignItems: 'center', gap: 10,
  },
  alertIconWrap: {
    width: 36, height: 36, borderRadius: 18, backgroundColor: '#FFEBEE',
    alignItems: 'center', justifyContent: 'center',
  },
  alertTitle: { fontSize: 13, fontWeight: '700', color: '#BF360C', marginBottom: 4 },
  alertItems: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  alertChip: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: '#FFF8E1', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10,
  },
  alertChipTxt: { fontSize: 11, fontWeight: '600', color: '#E65100' },
  statCard: {
    width: (SCREEN_W - 40) / 3, backgroundColor: Colors.cardBackground, borderRadius: 14,
    padding: 12, alignItems: 'center', borderWidth: 1, borderColor: Colors.border,
  },
  statIcon: { width: 36, height: 36, borderRadius: 10, alignItems: 'center', justifyContent: 'center', marginBottom: 6 },
  statValue: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  statLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 2, textAlign: 'center' },
  statSub: { fontSize: 9, color: Colors.primary, marginTop: 2, fontWeight: '600' },

  // Section
  section: { marginTop: 20, paddingHorizontal: 16 },
  sectionHead: { flexDirection: 'row', alignItems: 'center', marginBottom: 10, gap: 6 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },

  // Card
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 16, borderWidth: 1, borderColor: Colors.border },
  cardRow: { flexDirection: 'row', justifyContent: 'space-around' },
  miniStat: { alignItems: 'center' },
  miniVal: { fontSize: 22, fontWeight: '700', color: Colors.textPrimary },
  miniLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },
  divider: { height: 1, backgroundColor: Colors.border, marginVertical: 12 },
  subHead: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 0.5 },
  emptyTxt: { textAlign: 'center', color: Colors.textSecondary, fontSize: 13, paddingVertical: 16 },

  // Progress Bar
  progressRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  progressLabelWrap: { width: 100, flexDirection: 'row', justifyContent: 'space-between', marginRight: 8 },
  progressLabel: { fontSize: 11, color: Colors.textPrimary, textTransform: 'capitalize', flex: 1 },
  progressCount: { fontSize: 11, color: Colors.textSecondary, fontWeight: '600', marginLeft: 4 },
  progressTrack: { flex: 1, height: 6, backgroundColor: Colors.background, borderRadius: 3, overflow: 'hidden' },
  progressFill: { height: 6, borderRadius: 3 },

  // Branch Rankings
  branchRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, gap: 10 },
  branchBorder: { borderTopWidth: 1, borderTopColor: Colors.border },
  branchRank: { width: 32, alignItems: 'center' },
  rankNum: { fontSize: 16 },
  branchName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 4 },
  branchMeta: { flexDirection: 'row', gap: 12, marginBottom: 4 },
  branchMetaTxt: { fontSize: 10, color: Colors.textSecondary },
  branchScore: { alignItems: 'center', marginRight: 4 },
  scoreVal: { fontSize: 16, fontWeight: '700', color: Colors.primary },
  scoreLbl: { fontSize: 9, color: Colors.textSecondary },

  // Top Performers
  perfRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, gap: 10 },
  avatar: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: '#fff', fontSize: 15, fontWeight: '700' },
  perfName: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  perfDept: { fontSize: 10, color: Colors.textSecondary },
  perfStats: { alignItems: 'flex-end', marginRight: 4 },
  perfRate: { fontSize: 14, fontWeight: '700', color: Colors.primary },
  perfCount: { fontSize: 10, color: Colors.textSecondary },

  // Modal
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  modalSheet: {
    backgroundColor: Colors.cardBackground, borderTopLeftRadius: 24, borderTopRightRadius: 24,
    maxHeight: '90%', minHeight: 300, paddingHorizontal: 20, paddingTop: 8, paddingBottom: 20,
  },
  modalHandle: { width: 40, height: 4, backgroundColor: Colors.border, borderRadius: 2, alignSelf: 'center', marginBottom: 12 },
  modalHeader: { flexDirection: 'row', alignItems: 'center', marginBottom: 16 },
  modalTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  modalSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },

  // Drill-down stats
  drillStats: {
    flexDirection: 'row', justifyContent: 'space-around', backgroundColor: Colors.background,
    borderRadius: 14, padding: 14, marginBottom: 16,
  },
  drillStat: { alignItems: 'center' },
  drillStatVal: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  drillStatLbl: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },
  drillSection: { marginBottom: 16 },
  drillSecTitle: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },

  // Avg box
  avgBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.background, padding: 10, borderRadius: 10, marginBottom: 16 },
  avgTxt: { fontSize: 12, color: Colors.textPrimary, fontWeight: '500' },

  // Task row
  taskRow: { flexDirection: 'row', alignItems: 'flex-start', paddingVertical: 8, gap: 8 },
  taskDot: { width: 8, height: 8, borderRadius: 4, marginTop: 5 },
  taskTitle: { fontSize: 13, fontWeight: '500', color: Colors.textPrimary },
  taskMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 2, textTransform: 'capitalize' },

  // Employee row in branch drill-down
  empRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, gap: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  avatarSm: { width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  avatarSmTxt: { color: '#fff', fontSize: 12, fontWeight: '700' },
  empName: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  empDept: { fontSize: 10, color: Colors.textSecondary },
  empRate: { fontSize: 13, fontWeight: '700', color: Colors.primary, marginRight: 4 },
  empCount: { fontSize: 10, color: Colors.textSecondary, marginRight: 4 },
});
