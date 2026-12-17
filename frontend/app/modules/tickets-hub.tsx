import React, { useEffect, useState, useMemo } from 'react';
import { trainingDay } from '../../components/tickets/TrainingPanel';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  TextInput,
  Modal,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { ServiceDeskEntry } from '../../components/tickets/ServiceDeskEntry';
import { api } from '../../services/api';
import { MistakesEntry } from '../../components/tickets/MistakesEntry';
import { TrainingCalendarEntry } from '../../components/tickets/TrainingCalendarEntry';
import { PendingApproveAll } from '../../components/tickets/PendingApproveAll';
import { MyTicketsFilter, arrangeTickets, Bucket, SortMode } from '../../components/tickets/MyTicketsFilter';
import { TicketSearchBox, matchTicket } from '../../components/tickets/TicketSearch';
import { useRefreshOnReturn } from '../../hooks/useRefreshOnReturn';
import { RatingLeaderboard } from '../../components/tickets/RatingLeaderboard';
import { FixGallery } from '../../components/tickets/FixGallery';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
// Tab configuration - filtered by sub-module RBAC permissions
const TAB_DEFINITIONS = [
  { key: 'dashboard', label: 'Dashboard', icon: 'stats-chart-outline', rbacModule: 'helpdesk', rbacAction: 'view' },
  { key: 'my-tickets', label: 'My Tickets', icon: 'ticket-outline', rbacModule: 'helpdesk', rbacAction: 'view' },
  { key: 'team-tickets', label: 'Team Tickets', icon: 'people-outline', rbacModule: 'helpdesk', rbacAction: 'view', managerOnly: true },
  { key: 'pending', label: 'Pending Approval', icon: 'time-outline', rbacModule: 'helpdesk_pending', rbacAction: 'view' },
  { key: 'it-queue', label: 'IT Queue', icon: 'construct-outline', rbacModule: 'helpdesk_it_queue', rbacAction: 'view' },
  { key: 'all', label: 'All Tickets', icon: 'list-outline', rbacModule: 'helpdesk_all', rbacAction: 'view' },
];

const PRIORITY_COLORS: Record<string, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#EAB308',
  low: '#3B82F6',
};

const STATUS_COLORS: Record<string, string> = {
  open: '#6B7280',
  pending_approval: '#F59E0B',
  approved: '#10B981',
  rejected: '#EF4444',
  assigned: '#3B82F6',
  in_progress: '#8B5CF6',
  waiting_user: '#F59E0B',
  resolved: '#22C55E',
  closed: '#6B7280',
  escalated: '#EF4444',
};

interface Ticket {
  ticket_id: string;
  title: string;
  description: string;
  category: string;
  type_name: string;
  priority: string;
  status: string;
  store_name: string;
  device_name?: string;
  created_by_name: string;
  assigned_to_name?: string;
  created_at: string;
  sla_resolution_due: string;
  emergency?: boolean;
}

export default function TicketsHubPage() {
  const router = useRouter();
  const { user, isLoading: authLoading, hasPermission, setPermissions, permissions } = useAuthStore();
  const [activeTab, setActiveTab] = useState('dashboard');
  const [loading, setLoading] = useState(true);
  const [contentLoading, setContentLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [dashboardData, setDashboardData] = useState<any>(null);
  const [categories, setCategories] = useState<any>({});
  const [tabCounts, setTabCounts] = useState<Record<string, number>>({});
  const [permissionsLoaded, setPermissionsLoaded] = useState(false);
  // pt.628 — which helpdesk boards the Permission Center gives this person (escalation board · approval speed)
  const [boards, setBoards] = useState<{ escalation_board?: boolean; approval_speed?: boolean; workload?: boolean }>({});
  useEffect(() => { api.get('/helpdesk/boards-access').then((r) => setBoards(r.data || {})).catch(() => setBoards({})); }, []);
  
  const [activePriorityFilter, setActivePriorityFilter] = useState<string | null>(null);
  const [buckets, setBuckets] = useState<Record<string, Bucket>>({});  // pt.536 — per tab; default: what has to be worked on
  const myBucket = buckets[activeTab] || 'active';
  const setMyBucket = (b: Bucket) => setBuckets((m) => ({ ...m, [activeTab]: b }));
  const sortedTab = ['my-tickets', 'it-queue', 'team-tickets', 'all'].includes(activeTab);
  const [mySort, setMySort] = useState<SortMode>('urgent');
  const [approveMsg, setApproveMsg] = useState('');  // pt.568 — survives the reload after Approve all
  const [search, setSearch] = useState('');  // pt.538 — store / invoice / ticket no. / name, across every bucket
  
  // Create ticket modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  
  // Filter tabs by sub-module RBAC permissions - use useMemo to recalculate when permissions change
  const visibleTabs = useMemo(() => {
    // Check permissions directly instead of using hasPermission function
    const checkPermission = (module: string, action: string) => {
      if (!user) return false;
      if (user.role === 'superadmin') return true;
      const modulePerms = permissions[module] || [];
      return modulePerms.includes(action);
    };
    
    return TAB_DEFINITIONS.filter(tab => {
      if ((tab as any).managerOnly && !['manager', 'director', 'cluster_director', 'zonal_director', 'hod'].includes(user?.role || '')) return false;
      return checkPermission(tab.rbacModule, tab.rbacAction);
    });
  }, [permissions, user?.role, user]);

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  // Load permissions if not already loaded
  useEffect(() => {
    const loadPermissions = async () => {
      if (user?.employee_id && Object.keys(permissions).length === 0 && !permissionsLoaded) {
        try {
          const rbacRes = await api.get(`/user-rbac/${user.employee_id}`);
          if (rbacRes.data?.effective_permissions) {
            setPermissions(rbacRes.data.effective_permissions);
          }
        } catch (e) {
          console.log('Could not fetch RBAC permissions:', e);
        }
        setPermissionsLoaded(true);
      }
    };
    loadPermissions();
  }, [user?.employee_id, permissions, permissionsLoaded]);

  useEffect(() => {
    if (!authLoading && user?.employee_id) {
      loadData();
    }
  }, [authLoading, user?.employee_id, activeTab, activePriorityFilter]);

  useRefreshOnReturn(() => loadData(), !authLoading && !!user?.employee_id);   // pt.593 — back from a ticket → the list shows the new status

  const loadData = async () => {
    setContentLoading(true);
    try {
      // Load categories on first load
      if (Object.keys(categories).length === 0) {
        const catRes = await api.get('/ticket-categories');
        setCategories(catRes.data);
      }

      const viewerId = user?.employee_id || '';

      // Tab counts (badges) run in parallel with the tab data below
      const countsPromise = api
        .get(`/tickets/tab-counts/${user?.employee_id}?role=${user?.role}`)
        .then((r) => setTabCounts(r.data))
        .catch(() => {});

      const dataPromise = (async (): Promise<Ticket[]> => {
        let ticketData: Ticket[] = [];
        if (activeTab === 'my-tickets') {
          const res = await api.get(`/tickets/my-tickets/${user?.employee_id}?role=${user?.role}`);
          ticketData = res.data;
        } else if (activeTab === 'team-tickets') {
          const res = await api.get(`/tickets/team/${user?.employee_id}?worklist=true`);
          ticketData = res.data.tickets || [];
        } else if (activeTab === 'pending') {
          const res = await api.get(`/tickets?status=pending_approval&pending_approval_by=${user?.employee_id}&viewer_id=${viewerId}`);
          ticketData = res.data.tickets;
        } else if (activeTab === 'it-queue') {
          const [res, assigned] = await Promise.all([
            api.get(`/tickets?status=approved&viewer_id=${viewerId}&worklist=true`),
            api.get(`/tickets?assigned_to=${user?.employee_id}&viewer_id=${viewerId}&worklist=true`),
          ]);
          const seen = new Set(res.data.tickets.map((t: Ticket) => t.ticket_id));  // pt.536 — tickets assigned to me always show, whatever their status
          ticketData = [...res.data.tickets, ...assigned.data.tickets.filter((t: Ticket) => !seen.has(t.ticket_id))];
        } else if (activeTab === 'all') {
          const res = await api.get(`/tickets?viewer_id=${viewerId}&worklist=true`);
          ticketData = res.data.tickets;
        } else if (activeTab === 'dashboard') {
          const isIT = ['it_engineer', 'it_manager'].includes(user?.role || '');
          const ep = isIT ? '/tickets/dashboard/it' : `/tickets/dashboard/overview?viewer_id=${viewerId}`;
          const res = await api.get(ep);
          setDashboardData(res.data);
        }
        if (activePriorityFilter && ticketData.length > 0) {
          ticketData = ticketData.filter((t) => t.priority === activePriorityFilter);
        }
        return ticketData;
      })();

      const [, ticketData] = await Promise.all([countsPromise, dataPromise]);
      setTickets(ticketData || []);
    } catch (error) {
      console.error('Error loading tickets:', error);
    } finally {
      setLoading(false);
      setContentLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const parseUTC = (dateStr: string) => {
    if (!dateStr) return new Date(NaN);
    // Backend stores UTC; if the string has no timezone marker, treat it as UTC.
    const hasTz = /[zZ]|[+-]\d{2}:?\d{2}$/.test(dateStr);
    return new Date(hasTz ? dateStr : dateStr + 'Z');
  };

  const getTimeAgo = (dateStr: string) => {
    const date = parseUTC(dateStr);
    const now = new Date();
    const diff = Math.floor((now.getTime() - date.getTime()) / 1000);
    
    if (diff < 60) return 'Just now';
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return `${Math.floor(diff / 86400)}d ago`;
  };

  const getSLAStatus = (ticket: Ticket) => {
    if (['closed', 'resolved', 'rejected'].includes(ticket.status)) return null;
    
    const now = new Date();
    const due = parseUTC(ticket.sla_resolution_due);
    if (isNaN(due.getTime())) return null;   // no SLA date on this ticket
    const diff = due.getTime() - now.getTime();
    const hours = Math.floor(diff / (1000 * 60 * 60));
    const mins = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
    
    if (diff < 0) return { text: 'SLA Breached', color: '#EF4444' };
    if (hours < 1) return { text: `${mins}m left`, color: '#EF4444' };
    if (hours < 4) return { text: `${hours}h ${mins}m`, color: '#F97316' };
    return { text: `${hours}h left`, color: '#22C55E' };
  };

  const renderTicketCard = (ticket: Ticket) => {
    const sla = getSLAStatus(ticket);
    
    return (
      <TouchableOpacity
        key={ticket.ticket_id}
        style={styles.ticketCard}
        onPress={() => router.push(`/tickets/${ticket.ticket_id}`)}
        testID={`ticket-card-${ticket.ticket_id}`}
      >
        <View style={styles.ticketHeader}>
          <View style={[styles.priorityBadge, { backgroundColor: PRIORITY_COLORS[ticket.priority] }]}>
            <Text style={styles.priorityText}>{ticket.priority.toUpperCase()}</Text>
          </View>
          {ticket.emergency && <View style={[styles.priorityBadge, { backgroundColor: '#B91C1C' }]} testID={`ticket-emergency-${ticket.ticket_id}`}><Text style={styles.priorityText}>EMERGENCY</Text></View>}
          <Text style={styles.ticketId}>{ticket.ticket_id}</Text>
          <Text style={styles.timeAgo}>{getTimeAgo(ticket.created_at)}</Text>
        </View>
        
        <Text style={styles.ticketTitle} numberOfLines={2}>{ticket.title}</Text>
        
        <View style={styles.ticketMeta}>
          <Ionicons name="storefront-outline" size={14} color={Colors.textSecondary} />
          <Text style={styles.ticketMetaText}>{ticket.store_name}</Text>
          {ticket.device_name && (
            <>
              <Text style={styles.ticketMetaDot}>•</Text>
              <Ionicons name="hardware-chip-outline" size={14} color={Colors.textSecondary} />
              <Text style={styles.ticketMetaText}>{ticket.device_name}</Text>
            </>
          )}
        </View>
        
        {!!(ticket as any).proc_todo && (
          <View style={styles.loopLine} testID={`ticket-proc-todo-${ticket.ticket_id}`}>
            <Ionicons name="document-text-outline" size={13} color="#0F766E" />
            <Text style={[styles.loopText, { color: '#0F766E' }]}>{(ticket as any).linked_pr?.number || 'Purchase'} approved — raise the purchase order</Text>
          </View>
        )}
        {!!(ticket as any).looped_in?.length && (() => {  // pt.539 — at a glance: who was looped in and whether they answered
          const lp = (ticket as any).looped_in as { name: string; done_at?: string }[];
          const done = lp.filter((x) => x.done_at).length;
          return (
            <View style={styles.loopLine} testID={`ticket-loop-${ticket.ticket_id}`}>
              <Ionicons name={done === lp.length ? 'checkmark-circle' : 'people-outline'} size={13} color={done === lp.length ? '#047857' : '#B45309'} />
              <Text style={[styles.loopText, { color: done === lp.length ? '#047857' : '#B45309' }]}>{lp.map((x) => `${x.name.split(' ')[0]} ${x.done_at ? 'answered' : 'waiting'}`).join(' · ')}</Text>
            </View>
          );
        })()}
        {!!(ticket as any).training && (() => {  // pt.612 — training tickets: who plans it and the planned date, at a glance
          const tr = (ticket as any).training as { planner_name: string; plan?: { date: string } | null };
          return (
            <View style={styles.loopLine} testID={`ticket-training-${ticket.ticket_id}`}>
              <Ionicons name="school-outline" size={13} color={tr.plan ? '#047857' : '#B45309'} />
              <Text style={[styles.loopText, { color: tr.plan ? '#047857' : '#B45309' }]}>{tr.plan ? `Training planned for ${trainingDay(tr.plan.date)}` : `Training — waiting for ${tr.planner_name.split(' ')[0]}'s plan`}</Text>
            </View>
          );
        })()}
        <View style={styles.ticketFooter}>
          <Chip
            status={ticket.status}
            label={ticket.status.replace('_', ' ').toUpperCase()}
          />
          
          {ticket.assigned_to_name && (
            <View style={styles.assignee}>
              <Ionicons name="person-outline" size={14} color={Colors.textSecondary} />
              <Text style={styles.assigneeText}>{ticket.assigned_to_name}</Text>
            </View>
          )}
          
          {sla && (
            <View style={[styles.slaBadge, { backgroundColor: `${sla.color}20` }]}>
              <Ionicons name="time-outline" size={12} color={sla.color} />
              <Text style={[styles.slaText, { color: sla.color }]}>{sla.text}</Text>
            </View>
          )}
        </View>
      </TouchableOpacity>
    );
  };

  const renderDashboard = () => {
    if (!dashboardData) return null;
    
    return (
      <View style={styles.dashboardContent}>
        {/* pt.628 — Escalation board (IT, directors and management, or ticked in the Permission Center) */}
        {!!boards.escalation_board && (
          <TouchableOpacity style={styles.speedEntry} onPress={() => router.push('/tickets/escalation-board' as any)} testID="escalation-board-entry">
            <Ionicons name="arrow-up-circle-outline" size={22} color="#B91C1C" />
            <View style={{ flex: 1 }}>
              <Text style={styles.speedTitle}>Escalation board</Text>
              <Text style={styles.speedSub}>Emergency and escalated tickets — who was informed, and what is still silent</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
          </TouchableOpacity>
        )}
        {/* pt.508 — Approval speed (store managers, directors, admins; pt.628 — or ticked in the Permission Center) */}
        {!!boards.approval_speed && (
          <TouchableOpacity style={styles.speedEntry} onPress={() => router.push('/tickets/approval-speed')} testID="approval-speed-entry">
            <Ionicons name="speedometer-outline" size={22} color={Colors.primary} />
            <View style={{ flex: 1 }}>
              <Text style={styles.speedTitle}>Approval speed</Text>
              <Text style={styles.speedSub}>How long store tickets wait at the manager and director — slowest first</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
          </TouchableOpacity>
        )}
        {/* pt.639 — Workload: open tickets per person and issue type (HR / admins; a department's Level 1, 2 and 3 for their own) */}
        {!!boards.workload && (
          <TouchableOpacity style={styles.speedEntry} onPress={() => router.push('/tickets/workload' as any)} testID="workload-entry">
            <Ionicons name="people-outline" size={22} color="#0F766E" />
            <View style={{ flex: 1 }}>
              <Text style={styles.speedTitle}>Workload</Text>
              <Text style={styles.speedSub}>Open tickets each person holds, by issue type</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
          </TouchableOpacity>
        )}
        <ServiceDeskEntry />
        <MistakesEntry />
        <TrainingCalendarEntry />
        {/* Stats Grid - Clickable for priority filtering */}
        <View style={styles.statsGrid}>
          <TouchableOpacity 
            style={[styles.statCard, { backgroundColor: '#EF444420' }, activePriorityFilter === 'critical' && styles.statCardActive]}
            onPress={() => { setActivePriorityFilter(activePriorityFilter === 'critical' ? null : 'critical'); setActiveTab('all'); }}
            data-testid="filter-critical"
          >
            <Text style={[styles.statValue, { color: '#EF4444' }]}>{dashboardData.priority_counts?.critical || 0}</Text>
            <Text style={styles.statLabel}>Critical</Text>
          </TouchableOpacity>
          <TouchableOpacity 
            style={[styles.statCard, { backgroundColor: '#F9731620' }, activePriorityFilter === 'high' && styles.statCardActive]}
            onPress={() => { setActivePriorityFilter(activePriorityFilter === 'high' ? null : 'high'); setActiveTab('all'); }}
            data-testid="filter-high"
          >
            <Text style={[styles.statValue, { color: '#F97316' }]}>{dashboardData.priority_counts?.high || 0}</Text>
            <Text style={styles.statLabel}>High</Text>
          </TouchableOpacity>
          <TouchableOpacity 
            style={[styles.statCard, { backgroundColor: '#EAB30820' }, activePriorityFilter === 'medium' && styles.statCardActive]}
            onPress={() => { setActivePriorityFilter(activePriorityFilter === 'medium' ? null : 'medium'); setActiveTab('all'); }}
            data-testid="filter-medium"
          >
            <Text style={[styles.statValue, { color: '#EAB308' }]}>{dashboardData.priority_counts?.medium || 0}</Text>
            <Text style={styles.statLabel}>Medium</Text>
          </TouchableOpacity>
          <TouchableOpacity 
            style={[styles.statCard, { backgroundColor: '#EF444420' }, activePriorityFilter === 'low' && styles.statCardActive]}
            onPress={() => { setActivePriorityFilter(activePriorityFilter === 'low' ? null : 'low'); setActiveTab('all'); }}
            data-testid="filter-low"
          >
            <Text style={[styles.statValue, { color: '#3B82F6' }]}>{dashboardData.priority_counts?.low || 0}</Text>
            <Text style={styles.statLabel}>Low</Text>
          </TouchableOpacity>
        </View>
        
        {/* Status Summary */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Status Overview</Text>
          <View style={styles.statusGrid}>
            {Object.entries(dashboardData.status_counts || {}).map(([status, count]) => (
              <View key={status} style={styles.statusItem}>
                <View style={[styles.statusDot, { backgroundColor: STATUS_COLORS[status] || '#6B7280' }]} />
                <Text style={styles.statusItemText}>{status.replace('_', ' ')}</Text>
                <Text style={styles.statusItemCount}>{count as number}</Text>
              </View>
            ))}
          </View>
        </View>
        
        {/* Critical Tickets */}
        {dashboardData.critical_tickets?.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Critical Tickets</Text>
            {dashboardData.critical_tickets.map((ticket: Ticket) => renderTicketCard(ticket))}
          </View>
        )}
      </View>
    );
  };

  // Show loading while auth is being hydrated
  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading Tickets...'}</Text>
        </View>
      </SafeAreaView>
    );
  }
  
  // Don't render anything if user not loaded (will redirect)
  if (!user) {
    return null;
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="Support Tickets" right={<HeaderActions><TouchableOpacity onPress={() => router.push('/tickets/create')} style={styles.addButton} testID="tickets-hub-add-btn">
          <Ionicons name="add-circle-outline" size={24} color={Colors.primary} />
        </TouchableOpacity></HeaderActions>} />

      {/* Sub-tabs with counts */}
      <View style={styles.tabContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabScroll}>
          {visibleTabs.map((tab) => {
            const count = tabCounts[tab.key] || 0;
            return (
              <TouchableOpacity
                key={tab.key}
                style={[styles.tab, activeTab === tab.key && styles.tabActive]}
                onPress={() => { setActiveTab(tab.key); setApproveMsg(''); }}
                data-testid={`ticket-tab-${tab.key}`}
                testID={`ticket-tab-${tab.key}`}
              >
                <Ionicons 
                  name={tab.icon as any} 
                  size={18} 
                  color={activeTab === tab.key ? '#fff' : Colors.textSecondary} 
                />
                <Text style={[styles.tabText, activeTab === tab.key && styles.tabTextActive]}>
                  {tab.label}
                </Text>
                {count > 0 && (
                  <View style={[styles.tabBadge, activeTab === tab.key && styles.tabBadgeActive]}>
                    <Text style={[styles.tabBadgeText, activeTab === tab.key && styles.tabBadgeTextActive]}>
                      {count > 99 ? '99+' : count}
                    </Text>
                  </View>
                )}
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      </View>

      {/* Active Priority Filter Banner */}
      {activePriorityFilter && (
        <View style={styles.filterBanner} data-testid="priority-filter-banner">
          <Text style={styles.filterBannerText}>
            Showing: {activePriorityFilter.toUpperCase()} priority tickets
          </Text>
          <TouchableOpacity onPress={() => setActivePriorityFilter(null)} data-testid="clear-priority-filter">
            <Ionicons name="close-circle" size={20} color="#fff" />
          </TouchableOpacity>
        </View>
      )}

      {/* Content */}
      <ScrollView 
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        contentContainerStyle={{ paddingBottom: 100 }}
      >
        {activeTab === 'pending' && !!approveMsg && (
          <TouchableOpacity style={styles.approveMsg} onPress={() => setApproveMsg('')} testID="pending-approve-msg">
            <Ionicons name="checkmark-circle" size={16} color="#047857" /><Text style={styles.approveMsgTxt}>{approveMsg}</Text>
          </TouchableOpacity>
        )}
        {contentLoading ? (
          <View style={{ paddingVertical: 60, alignItems: 'center' }}>
            <ActivityIndicator size="large" color={Colors.primary} />
          </View>
        ) : activeTab === 'dashboard' ? (
          <View>{renderDashboard()}<RatingLeaderboard /><FixGallery /></View>
        ) : (
          <View style={styles.ticketList}>
            {tickets.length > 0 && <TicketSearchBox value={search} onChange={setSearch} />}
            {!!search.trim() && tickets.length > 0 ? (
              tickets.filter((t) => matchTicket(t as any, search)).length === 0
                ? <View style={styles.emptyState} testID="ticket-search-empty"><Ionicons name="search-outline" size={44} color={Colors.textDisabled} /><Text style={styles.emptyText}>No ticket matches “{search.trim()}”</Text></View>
                : <View><Text style={styles.searchCount} testID="ticket-search-count">{tickets.filter((t) => matchTicket(t as any, search)).length} match(es) in this list</Text>{arrangeTickets(tickets.filter((t) => matchTicket(t as any, search)), 'all', mySort).map((ticket) => renderTicketCard(ticket))}</View>
            ) : sortedTab && tickets.length > 0 ? (
              <View>
                <MyTicketsFilter tickets={tickets} bucket={myBucket} sort={mySort} onBucket={setMyBucket} onSort={setMySort} />
                {arrangeTickets(tickets, myBucket, mySort).length === 0
                  ? <View style={styles.emptyState} testID="my-tickets-empty"><Ionicons name="checkmark-done-outline" size={44} color={Colors.textDisabled} /><Text style={styles.emptyText}>Nothing here</Text></View>
                  : arrangeTickets(tickets, myBucket, mySort).map((ticket) => renderTicketCard(ticket))}
              </View>
            ) : tickets.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="ticket-outline" size={48} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No tickets found</Text>
                <TouchableOpacity 
                  style={styles.createButton}
                  onPress={() => router.push('/tickets/create')}
                >
                  <Ionicons name="add" size={20} color="#fff" />
                  <Text style={styles.createButtonText}>Create Ticket</Text>
                </TouchableOpacity>
              </View>
            ) : activeTab === 'pending' ? (
              <PendingApproveAll tickets={tickets} renderCard={renderTicketCard} onDone={(m) => { setApproveMsg(m); loadData(); }} />
            ) : (
              tickets.map(ticket => renderTicketCard(ticket))
            )}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  approveMsg: { flexDirection: 'row', alignItems: 'center', gap: 6, margin: 12, marginBottom: 0, padding: 10, borderRadius: 10, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0' },
  approveMsgTxt: { flex: 1, fontSize: 13, fontWeight: '700', color: '#047857' },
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
  addButton: {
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
  tabContainer: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tabScroll: {
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  tab: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.background,
    marginRight: 8,
    gap: 6,
  },
  tabActive: {
    backgroundColor: Colors.primary,
  },
  tabText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  tabTextActive: {
    color: '#fff',
  },
  tabBadge: {
    backgroundColor: Colors.primary,
    borderRadius: 10,
    minWidth: 20,
    height: 20,
    justifyContent: 'center',
    alignItems: 'center',
    marginLeft: 4,
  },
  tabBadgeActive: {
    backgroundColor: '#fff',
  },
  tabBadgeText: {
    fontSize: 11,
    fontWeight: '700',
    color: '#fff',
  },
  tabBadgeTextActive: {
    color: Colors.primary,
  },
  content: {
    flex: 1,
  },
  ticketList: {
    padding: 16,
  },
  ticketCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  ticketHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  priorityBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 4,
    marginRight: 8,
  },
  priorityText: {
    fontSize: 10,
    fontWeight: '700',
    color: '#fff',
  },
  ticketId: {
    fontSize: 12,
    color: Colors.textSecondary,
    flex: 1,
  },
  timeAgo: {
    fontSize: 12,
    color: Colors.textDisabled,
  },
  ticketTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
    lineHeight: 20,
  },
  ticketMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 10,
    gap: 4,
  },
  ticketMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  ticketMetaDot: {
    color: Colors.textDisabled,
    marginHorizontal: 4,
  },
  ticketFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
  },
  statusText: {
    fontSize: 10,
    fontWeight: '600',
  },
  assignee: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    flex: 1,
  },
  assigneeText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  slaBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
    gap: 4,
  },
  slaText: {
    fontSize: 10,
    fontWeight: '600',
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textDisabled,
    marginTop: 12,
    marginBottom: 20,
  },
  createButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 10,
    gap: 8,
  },
  createButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
  dashboardContent: {
    padding: 16,
  },
  speedEntry: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border, marginBottom: 14 },
  speedTitle: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  speedSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 20,
  },
  statCard: {
    flex: 1,
    minWidth: '45%',
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
  },
  statValue: {
    fontSize: 28,
    fontWeight: '700',
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  section: {
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  statusGrid: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statusItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 8,
  },
  statusDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginRight: 10,
  },
  statusItemText: {
    flex: 1,
    fontSize: 14,
    color: Colors.textPrimary,
    textTransform: 'capitalize',
  },
  statusItemCount: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  statCardActive: {
    borderWidth: 2,
    borderColor: Colors.primary,
  },
  loopLine: { flexDirection: 'row', alignItems: 'center', gap: 5, marginBottom: 8 },
  loopText: { fontSize: 12, fontWeight: '700' },
  searchCount: { fontSize: 12, color: Colors.textSecondary, fontWeight: '700', marginBottom: 8 },
  filterBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.primary,
    paddingHorizontal: 16,
    paddingVertical: 8,
  },
  filterBannerText: {
    color: '#fff',
    fontSize: 13,
    fontWeight: '600',
  },
});
