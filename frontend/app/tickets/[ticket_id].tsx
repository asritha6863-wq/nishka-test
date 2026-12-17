import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Alert,
  Modal,
  RefreshControl,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { EscalationPlanStrip } from '../../components/tickets/EscalationPlanStrip';
import { QuickReplies } from '../../components/tickets/QuickReplies';
import { CannedPicker } from '../../components/tickets/CannedPicker';
import { ReopenPanel } from '../../components/tickets/ReopenPanel';
import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';
import { useAuthStore } from '../../store/authStore';
import { ticketAPI, api } from '../../services/api';
import { TicketAttachments } from '../../components/tickets/TicketAttachments';
import { TicketAssetsCard } from '../../components/assets/TicketAssetsCard';
import { SetupChecklist } from '../../components/tickets/SetupChecklist';
import { SetupHandover } from '../../components/tickets/SetupHandover';
import { TicketAlerts } from '../../components/tickets/TicketAlerts';
import { HandoffModal, LoopedInList, Looped } from '../../components/tickets/HandoffModal';
import { TrainingPanel } from '../../components/tickets/TrainingPanel';
import { PaymentCorrectionCard } from '../../components/tickets/PaymentCorrectionCard';
import { PurchaseGateCard } from '../../components/tickets/PurchaseGateCard';
import { ItemHandoverCard } from '../../components/tickets/ItemHandoverCard';
import { ProcActionCard } from '../../components/tickets/ProcActionCard';
import { SimPackageCard } from '../../components/tickets/SimPackageCard';
import { RatingStrip } from '../../components/tickets/RatingStrip';
import { LowRatingFollowUp } from '../../components/tickets/LowRatingFollowUp';
import { CoachingPanel } from '../../components/tickets/CoachingPanel';
import { SparesBlock } from '../../components/tickets/SparesBlock';
import { RequestTimeline } from '../../components/tickets/RequestTimeline';
import { ResendApprovalLink } from '../../components/tickets/ResendApprovalLink';
import { ApproverTold } from '../../components/tickets/ApproverTold';
import { DeleteTicket } from '../../components/tickets/DeleteTicket';
import { EditTicket } from '../../components/tickets/EditTicket';
import { ProcurementLines, ProcLine, linesFor, linesProblem } from '../../components/tickets/ProcurementLines';
import { usePendingImages, uploadPending, PendingImages, CommentThumbs } from '../../components/tickets/CommentImages';
import { useRefreshOnReturn } from '../../hooks/useRefreshOnReturn';
import { FixPhotos, useFixPhotos, uploadFixPhotos } from '../../components/tickets/FixPhotos';
import { ResendConfirmMail } from '../../components/tickets/ResendConfirmMail';
import { DeskActions } from '../../components/tickets/DeskActions';
import { ExtraApproval } from '../../components/tickets/ExtraApproval';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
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
  pending_confirmation: '#F97316',
  pending_procurement: '#0F766E',
  ready_for_collection: '#0EA5E9',
  resolved: '#22C55E',
  closed: '#6B7280',
  escalated: '#EF4444',
};

const STATUS_LABELS: Record<string, string> = {
  open: 'Open',
  pending_approval: 'Pending Approval',
  approved: 'Approved',
  rejected: 'Rejected',
  assigned: 'Assigned',
  in_progress: 'In Progress',
  waiting_user: 'Waiting on User',
  pending_confirmation: 'Awaiting Store Confirmation',
  pending_procurement: 'With Procurement',
  ready_for_collection: 'Ready for collection',
  resolved: 'Resolved',
  closed: 'Closed',
  escalated: 'Escalated',
};

// pt.308 — IT's Repair-or-Buy call on a hardware ticket
const HW_DECISIONS: Array<{ key: string; label: string; icon: any; color: string }> = [
  { key: 'repair', label: 'Repair', icon: 'construct-outline', color: '#9333EA' },
  { key: 'buy', label: 'Replace (buy)', icon: 'cart-outline', color: '#0F766E' },
  { key: 'reuse', label: 'Reuse spare', icon: 'swap-horizontal-outline', color: '#2563EB' },
];

// pt.306 — the Purchase Request this ticket was handed over to (mirrored by the backend as it moves)
interface LinkedPR {
  pr_id: string; number: string; status: string; status_label: string; est_total?: number; po_number?: string | null; note?: string; updated_at?: string;
}

interface Ticket {
  ticket_id: string;
  started_at?: string;
  looped_in?: Looped[];
  title: string;
  description: string;
  category: string;
  type_code: string;
  type_name: string;
  priority: string;
  status: string;
  store_id: string;
  store_name: string;
  routed_to_department?: string;
  department?: string;
  device_name?: string;
  created_by: string;
  created_by_name: string;
  approved_by?: string;
  approved_by_name?: string;
  approved_at?: string;
  assigned_to?: string;
  assigned_to_name?: string;
  assigned_at?: string;
  created_at: string;
  updated_at: string;
  resolved_at?: string;
  closed_at?: string;
  resolution_notes?: string;
  root_cause?: string;
  sla_response_due: string;
  sla_resolution_due: string;
  sla_breached: boolean;
  emergency?: boolean;
  emergency_due?: string | null;
  escalation_level?: number;
  escalation_history?: { level: number; employee_id?: string; employee_name?: string; escalated_at?: string; assigned_at?: string; reason?: string }[];
  escalation_plan?: { emergency?: boolean; steps: any[]; sentence: string } | null;
  reopen?: { allowed: boolean; window_open: boolean; until_ddmm?: string; days?: number; follow_up_allowed: boolean } | null;
  reopen_count?: number;
  reopened_at?: string;
  follow_up_of?: string | null;
  follow_ups?: { ticket_id: string; at?: string; by_name?: string }[];
  confirmation?: { waiting_hours?: number; remind_after_hours?: number; stage?: string; stage_label?: string; head_from_ddmm?: string; fine_on_ddmm?: string; escalated?: boolean; confirmers?: { employee_id: string; name: string }[]; nudges?: number; mails?: { stage: string; at: string; to: string[]; cc: string[]; status: string }[] } | null;
  sla?: { due: string; due_ddmm: string; breached: boolean; hours_over: number; alerted_at?: string | null; cc_at?: string | null; cc_name?: string | null } | null;
  payment_correction?: any;
  fixed_owner?: boolean;
  pending_approval_by?: string | null;
  store_flow?: any;
  confirm_mode?: string;
  store_feedback?: string;
  store_rating?: number;
  linked_pr?: LinkedPR | null;
  setup_for_pr?: { pr_id: string; number: string; kind: string; kind_label: string; auto: boolean } | null;
  setup_checklist?: { item_id: string; label: string; done: boolean; done_by?: string | null; done_by_name?: string | null; done_at?: string | null }[];
  handover_meta?: any;
  hardware_decision?: { decision: string; label: string; note?: string; by_name?: string; at?: string } | null;
  linked_asset?: { asset_id: string; tag: string; type_label: string } | null;
  attachments?: Array<{
    attachment_id: string;
    filename: string;
    content_type: string;
    size: number;
    uploaded_by: string;
    uploaded_at: string;
  }>;
}

interface Comment {
  comment_id: string;
  ticket_id: string;
  comment: string;
  comment_type: string;
  created_by: string;
  created_by_name: string;
  created_by_role: string;
  is_internal: boolean;
  created_at: string;
}

interface Activity {
  log_id: string;
  ticket_id: string;
  action: string;
  old_value?: string;
  new_value?: string;
  performed_by: string;
  performed_by_name: string;
  details: string;
  created_at: string;
}

export default function TicketDetailPage() {
  const router = useRouter();
  const { ticket_id, rate: rateParam, followup: followupParam } = useLocalSearchParams<{ ticket_id: string; rate?: string; followup?: string }>();
  const { user, isLoading: authLoading, hasPermission } = useAuthStore();
  
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [comments, setComments] = useState<Comment[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [activeTab, setActiveTab] = useState<'details' | 'comments' | 'activity'>('details');
  
  // Modals
  const [showCommentModal, setShowCommentModal] = useState(false);
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [showResolveModal, setShowResolveModal] = useState(false);
  const [showHandoff, setShowHandoff] = useState(false);
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [showRejectResolutionModal, setShowRejectResolutionModal] = useState(false);
  
  // Form state
  const [newComment, setNewComment] = useState('');
  const [isInternalComment, setIsInternalComment] = useState(false);
  const [resolution, setResolution] = useState('');
  const [rootCause, setRootCause] = useState('');
  const [rejectReason, setRejectReason] = useState('');
  const [rejectionReason, setRejectionReason] = useState('');
  const [feedback, setFeedback] = useState('');
  const [rating, setRating] = useState(0);
  const [engineers, setEngineers] = useState<any[]>([]);
  const [selectedEngineer, setSelectedEngineer] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  // pt.306 — hand a hardware / software need over to Procurement
  const [showProcModal, setShowProcModal] = useState(false);
  const [procDesc, setProcDesc] = useState('');
  const [procQty, setProcQty] = useState('1');
  const [procPrice, setProcPrice] = useState('');
  const [procNote, setProcNote] = useState('');
  const [procLines, setProcLines] = useState<ProcLine[]>([]);   // pt.573 — several devices on one ticket

  // Redirect to login if not authenticated
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user && ticket_id) {
      loadTicket();
    }
  }, [authLoading, user, ticket_id]);

  const loadTicket = async () => {
    try {
      const response = await ticketAPI.getById(ticket_id!);
      setTicket(response.data.ticket);
      setComments(response.data.comments || []);
      setActivity(response.data.activity || []);
    } catch (error) {
      console.error('Error loading ticket:', error);
      Alert.alert('Error', 'Failed to load ticket details');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadTicket();
  };
  useRefreshOnReturn(loadTicket, !!user && !!ticket_id);   // pt.593 — back from another screen / tab → fresh status, no trip to Home
  const shots = usePendingImages(showCommentModal);   // pt.593 — pasted / picked screenshots for the comment
  const fix = useFixPhotos(showResolveModal);   // pt.594 — BEFORE / AFTER screenshots, required to finish

  const loadEngineers = async () => {
    try {
      const response = await api.get('/users?role=it_engineer');
      setEngineers(response.data || []);
    } catch (error) {
      console.error('Error loading engineers:', error);
    }
  };

  // Sub-module RBAC permissions
  const isAdminLike = ['superadmin', 'coo'].includes(user?.role || '') || !!user?.is_admin;
  // pt.329 — payment-mode corrections: only the named approver (or admin / COO) approves; fixed owner; no generic resolve / assign
  const isPm = !!ticket?.payment_correction;
  // pt.506 — store IT / Finance / Marketing chain (manager → director): only the approver whose turn it is (or admin / COO)
  const isChain = isPm || !!ticket?.store_flow || (ticket as any)?.extra_approval?.state === 'waiting';
  const waitsForMe = ticket?.pending_approval_by === user?.employee_id || ((ticket as any)?.pending_approval_ids || []).includes(user?.employee_id);   // pt.596 — several approvers at once
  const canApprove = isChain ? (waitsForMe || isAdminLike || user?.employee_id === '007') : hasPermission('helpdesk_pending', 'approve');
  const canAssign = hasPermission('helpdesk_it_queue', 'assign');
  const canResolve = (ticket?.assigned_to === user?.employee_id || hasPermission('helpdesk_it_queue', 'assign')) && ticket?.created_by !== user?.employee_id;
  const canConfirm = ticket?.created_by === user?.employee_id || ['director', 'coo', 'superadmin'].includes(user?.role || '');
  const canComment = true; // Everyone can comment
  // pt.306 — the team the ticket is routed to (assignee / IT dept / admin — never the requester) can hand it over to Procurement while open
  const myDept = (user?.department || '').toUpperCase().split(/[^A-Z]/)[0];
  const routedDept = (ticket?.routed_to_department || ticket?.department || '').toUpperCase();
  const isITSide = ticket?.created_by !== user?.employee_id && (
    ticket?.assigned_to === user?.employee_id || ['superadmin', 'coo'].includes(user?.role || '') || user?.is_admin || (!!myDept && routedDept.startsWith(myDept)));
  // pt.307 — a handed-back / rejected PR frees the ticket for a fresh hand-over
  const prOpen = !!ticket?.linked_pr && !['cancelled', 'rejected'].includes(ticket.linked_pr.status);
  // pt.308 — hardware tickets need IT's Repair-or-Buy call; only "Replace (buy)" goes to Procurement
  const isHardware = ticket?.category === 'it_hardware';
  const decision = ticket?.hardware_decision?.decision;
  const decisionOpen = !!ticket && isITSide && isHardware && !prOpen && ['open', 'approved', 'assigned', 'in_progress', 'waiting_user', 'escalated'].includes(ticket.status);
  const canSendToProcurement = !!(ticket as any)?.can_send_to_procurement;   // pt.626 — decided by the server: the IT team on IT tickets, 007, Nithin (marketing); pt.650 — Supply Chain: the person in Procurement who has the approved purchase
  const gate = (ticket as any)?.purchase_gate_state;   // pt.650 — Supply Chain purchase: the SCM head approves → Procurement takes it over
  const openProcModal = () => {
    const kinds: string[] = (ticket as any)?.device_kinds || [];
    setProcLines(kinds.length > 1 ? linesFor(kinds, (ticket as any).sim_details?.it?.text?.replace('IT picked ', '') || (ticket as any).sim_details?.text) : []);
    setProcDesc(ticket?.device_name || (gate?.approved ? ticket?.title : ticket?.type_name) || '');
    setShowProcModal(true);
  };
  // pt.650 — who is asked to confirm by name (a hand-over's receiver · a Head Office requester) instead of 'the store'
  const askedName = String((ticket as any)?.confirmation?.person_name || '').split(' ')[0];
  const received = !!(ticket as any)?.confirmation?.received;
  const sendLabel = ticket?.store_id === 'HO' ? `Finish & ask ${String(ticket?.created_by_name || 'the requester').split(' ')[0]} to confirm` : 'Finish & send to store';

  const notify = (title: string, msg: string) => {
    if (Platform.OS === 'web') window.alert(msg);
    else Alert.alert(title, msg);
  };

  const [decisionNote, setDecisionNote] = useState('');
  const setDecision = async (d: string) => {
    setActionLoading(true);
    try {
      await api.post(`/tickets/${ticket_id}/hardware-decision`, { decision: d, note: decisionNote.trim() });
      setDecisionNote('');
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Could not save the decision');
    } finally {
      setActionLoading(false);
    }
  };

  const handleSendToProcurement = async () => {
    const qty = Number(procQty || 1);
    const price = Number(procPrice || 0);
    const multi = procLines.length > 0;
    const problem = multi ? linesProblem(procLines) : !procDesc.trim() ? 'Tell Procurement what to buy' : !(qty > 0) ? 'Quantity must be greater than zero' : !(price > 0) ? 'An estimated unit price (AED) is required so Budget can check it' : '';
    if (problem) { notify('Error', problem); return; }
    setActionLoading(true);
    try {
      const r = await api.post(`/tickets/${ticket_id}/send-to-procurement`, multi
        ? { lines: procLines.map((l) => ({ description: l.description.trim(), qty: Number(l.qty), est_unit_price: Number(l.price) })), justification: procNote.trim() }
        : { description: procDesc.trim(), qty, est_unit_price: price, justification: procNote.trim() });
      notify('Sent to Procurement', r.data?.message || 'Purchase Request raised');
      setShowProcModal(false);
      setProcDesc(''); setProcQty('1'); setProcPrice(''); setProcNote(''); setProcLines([]);
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to send to Procurement');
    } finally {
      setActionLoading(false);
    }
  };

  // Action handlers
  const handleApprove = async () => {
    setActionLoading(true);
    try {
      const r = await ticketAPI.approve(ticket_id!, user!.employee_id);
      notify('Approved', r?.data?.message || 'Ticket approved');
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to approve ticket');
    } finally {
      setActionLoading(false);
    }
  };

  const handleReject = async () => {
    if (!rejectReason.trim()) {
      Alert.alert('Error', 'Please provide a reason for rejection');
      return;
    }
    setActionLoading(true);
    try {
      await ticketAPI.reject(ticket_id!, user!.employee_id, rejectReason);
      Alert.alert('Success', 'Ticket rejected');
      setShowRejectModal(false);
      setRejectReason('');
      loadTicket();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to reject ticket');
    } finally {
      setActionLoading(false);
    }
  };

  const handleAssign = async () => {
    if (!selectedEngineer) {
      Alert.alert('Error', 'Please select an engineer');
      return;
    }
    setActionLoading(true);
    try {
      await ticketAPI.assign(ticket_id!, selectedEngineer, user!.employee_id);
      Alert.alert('Success', 'Ticket assigned');
      setShowAssignModal(false);
      setSelectedEngineer('');
      loadTicket();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to assign ticket');
    } finally {
      setActionLoading(false);
    }
  };

  const handleStart = async () => {
    setActionLoading(true);
    try {
      const r = await ticketAPI.start(ticket_id!, user!.employee_id);
      notify('Work started', r.data?.message || 'Work started — the store has been told');
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to start ticket');
    } finally {
      setActionLoading(false);
    }
  };

  const handleResolve = async () => {
    if (!resolution.trim()) {
      if (Platform.OS === 'web') window.alert('Please provide resolution notes');
      else Alert.alert('Error', 'Please provide resolution notes');
      return;
    }
    if (!fix.ready) {
      if (Platform.OS === 'web') window.alert('Add a BEFORE and an AFTER screenshot — both are required to finish a ticket');
      else Alert.alert('Screenshots needed', 'Add a BEFORE and an AFTER screenshot — both are required to finish a ticket');
      return;
    }
    setActionLoading(true);
    try {
      const ids = await uploadFixPhotos(ticket_id!, user!.employee_id, fix.value);
      await ticketAPI.resolve(ticket_id!, user!.employee_id, resolution, rootCause, ids);
      notify('Finished', `${ticket?.store_id === 'HO' ? `${String(ticket?.created_by_name || 'The requester').split(' ')[0]} is asked to confirm` : 'Sent to the store for confirmation'} — with the before / after screenshots`);
      setShowResolveModal(false);
      setResolution('');
      setRootCause('');
      fix.clear();
      loadTicket();
    } catch (error: any) {
      const msg = error.response?.data?.detail || error.message || 'Failed to resolve ticket';
      if (Platform.OS === 'web') window.alert(msg);
      else Alert.alert('Error', msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleConfirm = async () => {
    setActionLoading(true);
    try {
      await api.post(`/tickets/${ticket_id}/confirm?confirmed_by=${user!.employee_id}&feedback=${encodeURIComponent(feedback)}${rating ? `&rating=${rating}` : ''}`);
      notify('Success', 'Resolution confirmed. Ticket closed.');
      setShowConfirmModal(false);
      setFeedback('');
      setRating(0);
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to confirm resolution');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRejectResolution = async () => {
    if (!rejectionReason.trim()) {
      notify('Error', 'Please provide a reason why the issue is not resolved');
      return;
    }
    setActionLoading(true);
    try {
      await api.post(`/tickets/${ticket_id}/reject-resolution?rejected_by=${user!.employee_id}&reason=${encodeURIComponent(rejectionReason)}`);
      notify('Success', 'Resolution rejected. Ticket reopened for further work.');
      setShowRejectResolutionModal(false);
      setRejectionReason('');
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to reject resolution');
    } finally {
      setActionLoading(false);
    }
  };

  const handleAddComment = async () => {
    if (!newComment.trim() && !shots.items.length) {
      notify('Error', 'Please type a comment or add a screenshot');
      return;
    }
    setActionLoading(true);
    try {
      const atts = shots.items.length ? await uploadPending(ticket_id!, user!.employee_id, shots.items) : [];
      await ticketAPI.addComment(ticket_id!, newComment.trim() || `Screenshot${atts.length > 1 ? 's' : ''} attached`, user!.employee_id, isInternalComment, atts);
      notify('Success', 'Comment added');
      setShowCommentModal(false);
      setNewComment('');
      shots.clear();
      setIsInternalComment(false);
      loadTicket();
    } catch (error: any) {
      notify('Error', error.response?.data?.detail || 'Failed to add comment');
    } finally {
      setActionLoading(false);
    }
  };

  const formatDateTime = (dateStr: string) => {
    const date = new Date(dateStr + (dateStr.endsWith('Z') || /[+-]\d\d:\d\d$/.test(dateStr) ? '' : 'Z'));
    if (isNaN(date.getTime())) return dateStr;
    const d = date.toLocaleString('en-GB', { timeZone: 'Asia/Dubai' });
    const day = date.toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Asia/Dubai' });
    const time = date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
    return `${day}, ${time}`;
  };

  const getTimeAgo = (dateStr: string) => {
    if (!dateStr) return '';
    const normalized = dateStr.endsWith('Z') || dateStr.includes('+') ? dateStr : dateStr + 'Z';
    const date = new Date(normalized);
    if (isNaN(date.getTime())) return dateStr;
    return date.toLocaleDateString('en-GB', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      timeZone: 'Asia/Dubai',
    });
  };

  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading ticket...'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user || !ticket) {
    return null;
  }

  // pt.536 — the assignee first taps Start Work (store told, nothing to confirm); only Finish sends it to the store
  const isAssignee = ticket.assigned_to === user.employee_id;
  const started = ['in_progress', 'waiting_user'].includes(ticket.status) || !!ticket.started_at;
  const showStart = isAssignee && !started && ['open', 'approved', 'assigned', 'escalated'].includes(ticket.status);

  const renderActionButtons = () => {
    const buttons = [];
    
    // Approve/Reject buttons for directors when pending
    if (ticket.status === 'pending_approval' && canApprove) {
      buttons.push(
        <TouchableOpacity
          key="approve"
          style={[styles.actionButton, styles.approveButton]}
          onPress={handleApprove}
          disabled={actionLoading}
          data-testid="approve-ticket-btn"
          testID="approve-ticket-btn"
        >
          <Ionicons name="checkmark-circle" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>{ticket.pending_approval_by && !waitsForMe ? `Approve on behalf of ${(((ticket as any).pending_approval_by_name as string) || ticket.pending_approval_by).split(' ')[0]}` : 'Approve'}</Text>
        </TouchableOpacity>
      );
      buttons.push(
        <TouchableOpacity
          key="reject"
          style={[styles.actionButton, styles.rejectButton]}
          onPress={() => setShowRejectModal(true)}
          disabled={actionLoading}
          data-testid="reject-ticket-btn"
          testID="reject-ticket-btn"
        >
          <Ionicons name="close-circle" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Reject</Text>
        </TouchableOpacity>
      );
    }
    
    // Assign button for IT Manager when approved
    if (ticket.status === 'approved' && canAssign && !ticket.fixed_owner) {
      buttons.push(
        <TouchableOpacity
          key="assign"
          style={[styles.actionButton, styles.assignButton]}
          onPress={() => {
            loadEngineers();
            setShowAssignModal(true);
          }}
          disabled={actionLoading}
          data-testid="assign-ticket-btn"
          testID="assign-ticket-btn"
        >
          <Ionicons name="person-add" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Assign</Text>
        </TouchableOpacity>
      );
    }
    
    // Start button for assigned engineer
    if (showStart) {
      buttons.push(
        <TouchableOpacity
          key="start"
          style={[styles.actionButton, styles.startButton]}
          onPress={handleStart}
          disabled={actionLoading}
          data-testid="start-ticket-btn"
          testID="start-ticket-btn"
        >
          <Ionicons name="play-circle" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Start Work</Text>
        </TouchableOpacity>
      );
    }
    
    // Resolve button for engineer working on ticket (pt.317 — setup tickets resolve through the sealed hand-over panel instead)
    if (['in_progress', 'waiting_user', 'assigned', 'escalated'].includes(ticket.status) && canResolve && !ticket.setup_for_pr && !isPm && !showStart) {
      buttons.push(
        <TouchableOpacity
          key="resolve"
          style={[styles.actionButton, styles.resolveButton]}
          onPress={() => setShowResolveModal(true)}
          disabled={actionLoading}
          data-testid="resolve-ticket-btn"
          testID="resolve-ticket-btn"
        >
          <Ionicons name="checkmark-done" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>{sendLabel}</Text>
        </TouchableOpacity>
      );
    }

    // pt.306 — IT hands a hardware / software need over to Procurement (becomes a Purchase Request)
    if (canSendToProcurement && !gate?.approved) {
      buttons.push(
        <TouchableOpacity
          key="send-to-procurement"
          style={[styles.actionButton, styles.procButton]}
          onPress={openProcModal}
          disabled={actionLoading}
          data-testid="send-to-procurement-btn"
          testID="send-to-procurement-btn"
        >
          <Ionicons name="cart" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Send to Procurement</Text>
        </TouchableOpacity>
      );
    }
    
    // Confirm button for creator when resolved (setup tickets: Confirm receipt lives in the hand-over card)
    if (ticket.status === 'resolved' && canConfirm && !ticket.setup_for_pr) {
      buttons.push(
        <TouchableOpacity
          key="confirm"
          style={[styles.actionButton, styles.confirmButton]}
          onPress={() => setShowConfirmModal(true)}
          disabled={actionLoading}
          data-testid="confirm-ticket-btn"
          testID="confirm-ticket-btn"
        >
          <Ionicons name="thumbs-up" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>Confirm Resolution</Text>
        </TouchableOpacity>
      );
    }
    
    // Store Confirmation buttons when pending_confirmation (setup tickets: Confirm receipt lives in the hand-over card)
    const escalatedConfirm = !!ticket.confirmation?.escalated;
    const mayConfirm = (escalatedConfirm ? (isAdminLike || (ticket.confirmation?.confirmers || []).some((p) => p.employee_id === user.employee_id)) : ticket.created_by === user.employee_id) || !!(ticket.confirmation as any)?.person_may_confirm;
    if (ticket.status === 'pending_confirmation' && mayConfirm && !ticket.setup_for_pr) {
      buttons.push(
        <TouchableOpacity
          key="confirm-fixed"
          style={[styles.actionButton, styles.confirmButton]}
          onPress={() => setShowConfirmModal(true)}
          disabled={actionLoading}
          testID="confirm-fixed-btn"
        >
          <Ionicons name="checkmark-circle" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>{received ? 'Yes, received' : 'Yes, Issue Fixed'}</Text>
        </TouchableOpacity>
      );
      buttons.push(
        <TouchableOpacity
          key="reject-resolution"
          style={[styles.actionButton, styles.rejectButton]}
          onPress={() => setShowRejectResolutionModal(true)}
          disabled={actionLoading}
          testID="reject-resolution-btn"
        >
          <Ionicons name="close-circle" size={20} color="#fff" />
          <Text style={styles.actionButtonText}>{received ? 'Not received' : 'No, Still Broken'}</Text>
        </TouchableOpacity>
      );
    }
    
    return buttons;
  };

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title={<>{ticket.ticket_id}</>} right={<HeaderActions><TouchableOpacity 
          style={styles.commentButton} 
          onPress={() => setShowCommentModal(true)}
          data-testid="add-comment-btn"
        >
          <Ionicons name="chatbubble-outline" size={22} color={Colors.primary} />
        </TouchableOpacity></HeaderActions>} />

      {/* Tabs */}
      <View style={styles.tabBar}>
        {(['details', 'comments', 'activity'] as const).map((tab) => (
          <TouchableOpacity
            key={tab}
            style={[styles.tab, activeTab === tab && styles.tabActive]}
            onPress={() => setActiveTab(tab)}
            data-testid={`tab-${tab}`}
          >
            <Text style={[styles.tabText, activeTab === tab && styles.tabTextActive]}>
              {tab.charAt(0).toUpperCase() + tab.slice(1)}
              {tab === 'comments' && comments.length > 0 && ` (${comments.length})`}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView 
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        contentContainerStyle={{ paddingBottom: 120 }}
      >
        {activeTab === 'details' && (
          <View style={styles.detailsContent}>
            {/* Status & Priority Header */}
            <View style={styles.statusHeader}>
              <Chip
                status={ticket.status}
                label={ticket.status === 'pending_confirmation' && askedName ? `Awaiting ${askedName}'s confirmation` : STATUS_LABELS[ticket.status] || ticket.status}
                dot
                testID={`ticket-status-${ticket.status}`}
              />
              <View style={[styles.priorityBadge, { backgroundColor: PRIORITY_COLORS[ticket.priority] }]}>
                <Text style={styles.priorityText}>{ticket.priority.toUpperCase()}</Text>
              </View>
              {ticket.emergency && (
                <View style={[styles.priorityBadge, { backgroundColor: '#B91C1C', flexDirection: 'row', alignItems: 'center', gap: 4 }]} testID="ticket-emergency-badge">
                  <Ionicons name="alert-circle" size={12} color="#fff" />
                  <Text style={styles.priorityText}>EMERGENCY{ticket.emergency_due ? ` · by ${formatDateTime(ticket.emergency_due)}` : ''}</Text>
                </View>
              )}
              {!!ticket.sla?.breached && (
                <View style={[styles.priorityBadge, { backgroundColor: '#92400E', flexDirection: 'row', alignItems: 'center', gap: 4 }]} testID="ticket-sla-badge">
                  <Ionicons name="timer-outline" size={12} color="#fff" />
                  <Text style={styles.priorityText}>SLA BREACHED · due {ticket.sla.due_ddmm} · {ticket.sla.hours_over} h over{ticket.sla.cc_name ? ` · ${String(ticket.sla.cc_name).split(' ')[0]} copied` : ''}</Text>
                </View>
              )}
              {(ticket.reopen_count || 0) > 0 && (
                <View style={[styles.priorityBadge, { backgroundColor: '#B45309', flexDirection: 'row', alignItems: 'center', gap: 4 }]} testID="ticket-reopened-badge">
                  <Ionicons name="refresh" size={12} color="#fff" />
                  <Text style={styles.priorityText}>REOPENED{(ticket.reopen_count || 0) > 1 ? ` ×${ticket.reopen_count}` : ''}{ticket.reopened_at ? ` · ${formatDateTime(ticket.reopened_at)}` : ''}</Text>
                </View>
              )}
            </View>

            {/* pt.326 — linked follow-ups */}
            {(ticket.follow_up_of || (ticket.follow_ups || []).length > 0) && (
              <View style={styles.linkRow} testID="ticket-links">
                {ticket.follow_up_of && (
                  <TouchableOpacity onPress={() => router.push(`/tickets/${ticket.follow_up_of}`)} testID="ticket-follow-up-of"><Text style={styles.linkTxt}><Ionicons name="link" size={12} color="#1D4ED8" /> Follow-up of {ticket.follow_up_of}</Text></TouchableOpacity>
                )}
                {(ticket.follow_ups || []).map((f) => (
                  <TouchableOpacity key={f.ticket_id} onPress={() => router.push(`/tickets/${f.ticket_id}`)} testID={`ticket-follow-up-${f.ticket_id}`}><Text style={styles.linkTxt}><Ionicons name="arrow-redo" size={12} color="#1D4ED8" /> Follow-up raised: {f.ticket_id}{f.at ? ` · ${formatDateTime(f.at)}` : ''}</Text></TouchableOpacity>
                ))}
              </View>
            )}

            {/* pt.569 — anyone who sees a waiting ticket can send the approver a fresh link */}
            <ResendApprovalLink ticket={ticket as any} me={user?.employee_id || ''} onSent={loadTicket} />
            {/* pt.625 — what the approver was sent (WhatsApp / e-mail / app bell) and whether it went */}
            <ApproverTold told={(ticket as any).approver_told} />
            {/* pt.628 — open with a handler: what the handler was sent, when, and whether the reminders still run */}
            <ApproverTold told={(ticket as any).handler_told} />

            {/* pt.341 — "Where is my request?" — ticket hops + Procurement steps + delivery in one strip */}
            <RequestTimeline timeline={(ticket as any).timeline} />
            {/* the purchase behind this ticket is approved and I raise its PO → the next step, right here */}
            <ProcActionCard action={(ticket as any).proc_action} />
            {/* pt.650 — Supply Chain purchase: the SCM head approves → with Procurement (take over · item & price) */}
            <PurchaseGateCard ticketId={ticket.ticket_id} state={gate} onRaise={openProcModal} onDone={loadTicket} />
            {/* pt.650 — an item was handed over: who received it · they confirm, or it closes on the record */}
            <ItemHandoverCard ticketId={ticket.ticket_id} employeeId={user?.employee_id || ''} state={(ticket as any).item_handover_state} onDone={loadTicket} />

            {/* pt.329 — payment-mode correction details + the owner's "Corrected in JewelStep" action */}
            {isPm && <PaymentCorrectionCard ticket={ticket} employeeId={user?.employee_id || ''} isAdmin={isAdminLike} onDone={loadTicket} />}
            {/* pt.332 — Store Head coaching note + Finance review on the repeat-offender alert (trigger ticket only) */}
            {!!(ticket as any).repeat && <CoachingPanel alert={(ticket as any).repeat} onDone={loadTicket} />}

            {/* pt.330 — one-tap confirm & rate / late rating / stars shown on closed tickets */}
            <RatingStrip ticketId={ticket.ticket_id} state={(ticket as any).rating} autoRate={rateParam} onDone={loadTicket} />
            {/* pt.331 — "Called the store" follow-up on a low rating */}
            <LowRatingFollowUp ticketId={ticket.ticket_id} alert={(ticket as any).rating?.low_alert} canFollowUp={!!(ticket as any).rating?.can_follow_up} autoCall={followupParam} onDone={loadTicket} />

            {/* pt.326 — IT one-tap replies · store reopen / follow-up */}
            {isITSide && ['open', 'approved', 'assigned', 'in_progress', 'waiting_user', 'escalated'].includes(ticket.status) && <QuickReplies ticketId={ticket.ticket_id} onDone={loadTicket} />}
            <ReopenPanel ticketId={ticket.ticket_id} employeeId={user?.employee_id || ''} state={ticket.reopen} onDone={loadTicket} />

            {/* pt.325 — expected dates (resolve by · Level 2 / 3 informed) */}
            {!['pending_confirmation', 'resolved', 'closed'].includes(ticket.status) && <EscalationPlanStrip plan={ticket.escalation_plan} />}

            {/* pt.594 — admins + Mr. Javeed: who has it now · remind · escalate now · reassign */}
            {(isAdminLike || user?.employee_id === '007') && <DeskActions ticketId={ticket.ticket_id} assignedTo={ticket.assigned_to} reloadKey={String((ticket as any).updated_at || '')} onDone={loadTicket} />}
            {/* pt.595 — IT asks one more leader to approve */}
            <ExtraApproval ticket={ticket} onDone={loadTicket} />
            {/* pt.327 — waiting for the store's confirmation: reminders + auto-close date */}
            {ticket.confirmation && (
              <View style={styles.confirmCard} testID="ticket-confirmation-hint">
                <Ionicons name="hourglass-outline" size={14} color="#92400E" />
                <Text style={styles.confirmTxt}>
                  {ticket.confirmation.stage_label || "Waiting for the store's confirmation"} · {Math.floor(ticket.confirmation.waiting_hours || 0)} h since IT finished
                  {ticket.confirmation.nudges ? ` · ${ticket.confirmation.nudges} reminder${ticket.confirmation.nudges > 1 ? 's' : ''} sent` : ''}
                  <Text testID="ticket-confirmation-ladder">{(ticket.confirmation as any).note ? `\n${(ticket.confirmation as any).note}` : ticket.confirmation.escalated
                    ? `\nStays open until ${(ticket.confirmation.confirmers || []).map((p) => p.name).join(' or ')} confirms it — the store can no longer close it.`
                    : `\nStore head from ${ticket.confirmation.head_from_ddmm || '—'} · not confirmed by ${ticket.confirmation.fine_on_ddmm || '—'} → store manager + store head fined, goes to Mr. Javeed — then it stays open until he confirms`}</Text>
                  {(ticket.confirmation.mails || []).map((m: any, i: number) => (
                    <Text key={i} testID={`ticket-confirm-mail-${i}`}>{`\n✉ ${m.stage === 'escalate' || m.stage === 'javeed' ? 'Not-confirmed e-mail' : String(m.stage).startsWith('head') ? 'Store head e-mail' : m.stage === 'resend' ? 'Re-sent e-mail' : m.stage === 'first' ? 'E-mail' : 'Reminder e-mail'} to ${(m.to || []).join(', ') || '—'}${(m.cc || []).length ? ` (copy ${m.cc.join(', ')})` : ''} · ${formatDateTime(m.at)} · ${m.status}`}</Text>
                  ))}
                </Text>
              </View>
            )}
            {ticket.status === 'pending_confirmation' && (isAdminLike || user?.employee_id === '007' || [ticket.assigned_to, (ticket as any).resolved_by].includes(user?.employee_id)) && (
              <ResendConfirmMail ticketId={ticket.ticket_id} onDone={loadTicket} who={askedName ? askedName.charAt(0) + askedName.slice(1).toLowerCase() : ''} />
            )}
            {ticket.confirm_mode === 'timeout' && (
              <View style={styles.confirmCard} testID="ticket-auto-closed-hint">
                <Ionicons name="time-outline" size={14} color="#92400E" />
                <Text style={styles.confirmTxt}>Closed automatically — the store did not confirm in time. Use "Issue came back?" below if it is still not fixed.</Text>
              </View>
            )}

            {/* pt.324 — escalation trail (Level 2 / 3 informed) */}
            {(ticket.escalation_history || []).filter((h) => h.level > 1).length > 0 && (
              <View style={styles.escalationCard} testID="ticket-escalation-trail">
                <Text style={styles.escalationTitle}>Escalated · now at Level {ticket.escalation_level}</Text>
                {(ticket.escalation_history || []).filter((h) => h.level > 1).map((h, i) => (
                  <Text key={i} style={styles.escalationRow} testID={`ticket-escalation-${h.level}`}>
                    Level {h.level} → {h.employee_name}{h.escalated_at ? ` · ${formatDateTime(h.escalated_at)}` : ''}{h.reason ? ` · ${h.reason}` : ''}
                  </Text>
                ))}
                <Text style={styles.escalationHint}>{ticket.assigned_to_name || 'The assignee'} still owns the ticket; the people above have been informed.</Text>
              </View>
            )}

            {/* Title & Description */}
            <Text style={styles.ticketTitle} selectable>{ticket.title}</Text>
            <Text style={styles.ticketDescription} selectable>{ticket.description}</Text>
            {/* pt.588 — raiser edits · approver / IT change the type inside the department */}
            {((ticket as any).edit_rights?.text || (ticket as any).edit_rights?.type) && (
              <EditTicket ticket={ticket as any} rights={(ticket as any).edit_rights} isRaiser={ticket.created_by === user.employee_id} onSaved={loadTicket} />
            )}
            <LoopedInList people={ticket.looped_in} me={user.employee_id} ticketId={ticket.ticket_id} onChanged={loadTicket} />
            <TrainingPanel ticketId={ticket.ticket_id} handlerName={ticket.assigned_to_name} training={(ticket as any).training} state={(ticket as any).training_state} onChanged={loadTicket} />
            {canResolve && !['closed', 'rejected', 'cancelled'].includes(ticket.status) && (
              <TouchableOpacity style={styles.handoffBtn} onPress={() => setShowHandoff(true)} testID="handoff-open">
                <Ionicons name="people-circle-outline" size={18} color={Colors.primary} />
                <Text style={styles.handoffText}>{ticket.fixed_owner ? 'Loop in another department' : 'Transfer to a colleague, loop in or hand over'}</Text>
                <Ionicons name="chevron-forward" size={16} color={Colors.primary} />
              </TouchableOpacity>
            )}
            {showStart && (
              <View style={styles.startHint} testID="start-work-hint">
                <Ionicons name="information-circle-outline" size={16} color="#5B21B6" />
                <Text style={styles.startHintText}>Tap Start Work to let the store know you are on it. The store is asked to confirm only when you finish.</Text>
              </View>
            )}

            {/* Info Cards */}
            <View style={styles.infoGrid}>
              <View style={styles.infoCard}>
                <Ionicons name="storefront-outline" size={20} color={Colors.textSecondary} />
                <Text style={styles.infoLabel}>Location</Text>
                <Text style={styles.infoValue}>{ticket.store_name}</Text>
              </View>
              <View style={styles.infoCard}>
                <Ionicons name="pricetag-outline" size={20} color={Colors.textSecondary} />
                <Text style={styles.infoLabel}>Category</Text>
                <Text style={styles.infoValue}>{ticket.type_name}</Text>
              </View>
              {/* Service Desk — incident or request, and the support group that got it */}
              {!!(ticket as any).kind && (
                <View style={styles.infoCard} testID="ticket-kind">
                  <Ionicons name={(ticket as any).kind === 'incident' ? 'flash-outline' : 'clipboard-outline'} size={20} color={(ticket as any).kind === 'incident' ? '#DC2626' : '#2563EB'} />
                  <Text style={styles.infoLabel}>Kind</Text>
                  <Text style={styles.infoValue}>{(ticket as any).kind === 'incident' ? 'Incident' : 'Request'}</Text>
                </View>
              )}
              {!!(ticket as any).support_group?.name && (
                <View style={styles.infoCard} testID="ticket-support-group">
                  <Ionicons name="people-outline" size={20} color={Colors.textSecondary} />
                  <Text style={styles.infoLabel}>Support group</Text>
                  <Text style={styles.infoValue}>{(ticket as any).support_group.name}</Text>
                </View>
              )}
              {ticket.device_name && (
                <View style={styles.infoCard}>
                  <Ionicons name="hardware-chip-outline" size={20} color={Colors.textSecondary} />
                  <Text style={styles.infoLabel}>Device</Text>
                  <Text style={styles.infoValue}>{ticket.device_name}</Text>
                </View>
              )}
              {/* pt.333 — who the ticket / device is for */}
              {!!(ticket as any).for_employee?.name && (
                <View style={styles.infoCard} testID="ticket-for-employee">
                  <Ionicons name="person-circle-outline" size={20} color={Colors.textSecondary} />
                  <Text style={styles.infoLabel}>For</Text>
                  <Text style={styles.infoValue}>{(ticket as any).for_employee.name}{(ticket as any).for_employee.employee_id !== ticket.created_by ? ` (${(ticket as any).for_employee.employee_id})` : ' (requester)'}</Text>
                </View>
              )}
              {/* pt.559 — SIM card details IT must order */}
              {!!(ticket as any).sim_details?.text && (
                <View style={styles.infoCard} testID="ticket-sim-details">
                  <Ionicons name="cellular-outline" size={20} color={Colors.textSecondary} />
                  <Text style={styles.infoLabel}>SIM card</Text>
                  <Text style={styles.infoValue}>{(ticket as any).sim_details.text}</Text>
                </View>
              )}
              {((ticket as any).device_kind === 'sim' || ((ticket as any).device_kinds || []).includes('sim')) && <SimPackageCard ticket={ticket} canEdit={!!isITSide && !['closed', 'resolved', 'rejected'].includes(ticket.status)} onSaved={loadTicket} />}
              <View style={styles.infoCard}>
                <Ionicons name="calendar-outline" size={20} color={Colors.textSecondary} />
                <Text style={styles.infoLabel}>Created</Text>
                <Text style={styles.infoValue}>{formatDateTime(ticket.created_at)}</Text>
              </View>
            </View>

            {/* People Section */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>People</Text>
              <View style={styles.peopleList}>
                <View style={styles.personRow}>
                  <View style={styles.personAvatar}>
                    <Text style={styles.personInitial}>{ticket.created_by_name?.charAt(0) || '?'}</Text>
                  </View>
                  <View style={styles.personInfo}>
                    <Text style={styles.personName}>{ticket.created_by_name}</Text>
                    <Text style={styles.personRole}>Created by {ticket.created_at ? getTimeAgo(ticket.created_at) : ''}</Text>
                  </View>
                </View>
                {ticket.approved_by_name && (
                  <View style={styles.personRow}>
                    <View style={[styles.personAvatar, { backgroundColor: '#10B98120' }]}>
                      <Text style={[styles.personInitial, { color: '#10B981' }]}>{ticket.approved_by_name?.charAt(0) || '?'}</Text>
                    </View>
                    <View style={styles.personInfo}>
                      <Text style={styles.personName}>{ticket.approved_by_name}</Text>
                      <Text style={styles.personRole}>
                        {ticket.status === 'rejected' ? 'Rejected' : 'Approved'} {ticket.approved_at && getTimeAgo(ticket.approved_at)}
                      </Text>
                    </View>
                  </View>
                )}
                {ticket.assigned_to_name && (
                  <View style={styles.personRow}>
                    <View style={[styles.personAvatar, { backgroundColor: '#3B82F620' }]}>
                      <Text style={[styles.personInitial, { color: '#3B82F6' }]}>{ticket.assigned_to_name?.charAt(0) || '?'}</Text>
                    </View>
                    <View style={styles.personInfo}>
                      <Text style={styles.personName}>{ticket.assigned_to_name}</Text>
                      <Text style={styles.personRole}>Assigned {ticket.assigned_at && getTimeAgo(ticket.assigned_at)}</Text>
                    </View>
                  </View>
                )}
              </View>
            </View>
            {(ticket as any).can_delete && <DeleteTicket ticketId={ticket.ticket_id} onDeleted={() => (router.canGoBack() ? router.back() : router.replace('/'))} />}

            {/* pt.308 — collect-from-IT banner + the asset(s) bought for this ticket */}
            {ticket.status === 'ready_for_collection' && (
              <View style={styles.collectBanner} testID="ticket-collect-banner">
                <Ionicons name="gift-outline" size={22} color="#0369A1" />
                <View style={{ flex: 1 }}>
                  <Text style={styles.collectTitle}>{((ticket as any).for_employee?.employee_id || ticket.created_by) === user.employee_id ? `Your ${(ticket.device_name || 'item').toLowerCase()} has arrived — collect it from IT (${ticket.store_id || 'HO'})` : `${ticket.created_by_name}'s ${(ticket.device_name || 'item').toLowerCase()} is in IT stock — hand it over`}</Text>
                  <Text style={styles.collectSub}>{((ticket as any).for_employee?.employee_id || ticket.created_by) === user.employee_id ? 'Once it is in your hands, confirm receipt below (or under My Assets on Home) — the ticket closes automatically.' : 'Hand it over below; the ticket closes once they confirm receipt.'}</Text>
                </View>
              </View>
            )}
            {(ticket.status === 'ready_for_collection' || ticket.linked_asset) && (
              <View style={styles.section}>
                <TicketAssetsCard ticketId={ticket.ticket_id} meId={user.employee_id} isITSide={!!isITSide} onChanged={loadTicket} />
              </View>
            )}

            {/* pt.334 — Spare device check: IT sees in-stock devices of this type and can hand one over instead of buying */}
            {isHardware && decisionOpen && <SparesBlock ticketId={ticket.ticket_id} onChanged={loadTicket} />}

            {/* pt.308 — Repair-or-Buy (IT's call on hardware tickets; "Replace (buy)" unlocks Send to Procurement) */}
            {isHardware && (decisionOpen || ticket.hardware_decision) && (
              <View style={styles.section} testID="ticket-hw-decision">
                <Text style={styles.sectionTitle}>Repair or Buy — IT decision</Text>
                {ticket.hardware_decision && (
                  <Text style={styles.decisionCurrent} testID="ticket-hw-decision-current">
                    <Text style={{ fontWeight: '800', color: HW_DECISIONS.find((d) => d.key === decision)?.color || Colors.textPrimary }}>{ticket.hardware_decision.label}</Text>
                    {' '}· {ticket.hardware_decision.by_name}{ticket.hardware_decision.note ? ` — “${ticket.hardware_decision.note}”` : ''}
                  </Text>
                )}
                {decisionOpen && (
                  <>
                    <View style={styles.decisionRow}>
                      {HW_DECISIONS.map((d) => (
                        <TouchableOpacity key={d.key} style={[styles.decisionChip, decision === d.key && { backgroundColor: d.color, borderColor: d.color }]} onPress={() => setDecision(d.key)} disabled={actionLoading} testID={`ticket-hw-decision-${d.key}`}>
                          <Ionicons name={d.icon} size={15} color={decision === d.key ? '#fff' : d.color} />
                          <Text style={[styles.decisionTxt, { color: decision === d.key ? '#fff' : d.color }]}>{d.label}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    <TextInput style={styles.decisionNote} value={decisionNote} onChangeText={setDecisionNote} placeholder="Short note (optional) — e.g. motherboard failed, 5 years old" placeholderTextColor={Colors.textDisabled} testID="ticket-hw-decision-note" />
                    {!decision && <Text style={styles.decisionHint}>Pick one before sending anything to Procurement.</Text>}
                  </>
                )}
              </View>
            )}

            {/* pt.306 — Linked Purchase Request (read-only mirror; Procurement acts in its own module) · pt.316 — setup tickets raised FROM a purchase */}
            {ticket.linked_pr && (
              <View style={styles.section} testID="ticket-linked-pr">
                <Text style={styles.sectionTitle}>{ticket.setup_for_pr ? 'IT setup for purchase' : 'Purchase Request'}</Text>
                <View style={styles.linkedPrCard}>
                  <View style={styles.linkedPrTop}>
                    <Ionicons name={ticket.setup_for_pr ? 'construct-outline' : 'cart-outline'} size={18} color="#0F766E" />
                    <Text style={styles.linkedPrNumber} testID="ticket-linked-pr-number">{ticket.linked_pr.number}</Text>
                    {!!ticket.linked_pr.est_total && <Text style={styles.linkedPrAmt}>AED {Number(ticket.linked_pr.est_total).toLocaleString('en-AE', { maximumFractionDigits: 0 })}</Text>}
                  </View>
                  {!!ticket.setup_for_pr && <Text style={styles.linkedPrStatus} testID="ticket-setup-kind">{ticket.setup_for_pr.kind_label}{ticket.setup_for_pr.auto ? ' · raised automatically on approval' : ''}</Text>}
                  <Text style={styles.linkedPrStatus} testID="ticket-linked-pr-status">{ticket.linked_pr.status_label}</Text>
                  {!!ticket.linked_pr.po_number && <Text style={styles.linkedPrMeta}>PO {ticket.linked_pr.po_number}</Text>}
                  {!!ticket.linked_pr.note && <Text style={styles.linkedPrNote} testID="ticket-linked-pr-note">“{ticket.linked_pr.note}”</Text>}
                  <Text style={styles.linkedPrMeta} testID="ticket-linked-pr-hint">
                    {ticket.setup_for_pr
                      ? (['resolved', 'closed'].includes(ticket.status) ? 'Setup done — this ticket is closed.'
                        : ticket.linked_pr.status === 'approved' || ticket.linked_pr.status === 'po_created' ? 'The purchase is approved — software access can be prepared now; devices are set up once they arrive (you will be told here).'
                        : 'The item is in — complete the setup / hand-over and resolve this ticket.')
                      : ticket.status === 'closed' ? 'Delivered — this ticket is closed.'
                      : ['cancelled', 'rejected'].includes(ticket.linked_pr.status) ? 'Back with IT — resolve it here, or send to Procurement again if a purchase is still needed.'
                      : ticket.linked_pr.status === 'approved' && !ticket.linked_pr.po_number ? 'Fully approved — the purchase order is being raised; the ticket closes automatically once the item is delivered.'
                      : 'Procurement is handling this request; the ticket closes automatically once the item is delivered.'}
                  </Text>
                </View>
              </View>
            )}

            {/* Resolution Section (if resolved/closed) */}
            {/* pt.317 — setup tickets: tick-list · sealed hand-over · WhatsApp alert ticks */}
            {ticket.setup_for_pr && (
              <View style={[styles.section, { gap: 10 }]} testID="ticket-setup-panel">
                <SetupChecklist ticketId={ticket.ticket_id} items={ticket.setup_checklist || []} isITSide={!!isITSide} frozen={['pending_confirmation', 'resolved', 'closed', 'rejected'].includes(ticket.status)} onChanged={loadTicket} />
                <SetupHandover ticket={ticket} meId={user.employee_id} isITSide={!!isITSide} checklistDone={(ticket.setup_checklist || []).every((i) => i.done)} onChanged={loadTicket} />
              </View>
            )}
            <TicketAlerts ticketId={ticket.ticket_id} showEmpty={!!ticket.setup_for_pr} />

            {(ticket.status === 'resolved' || ticket.status === 'closed') && ticket.resolution_notes && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Resolution</Text>
                <View style={styles.resolutionCard}>
                  <Text style={styles.resolutionText}>{ticket.resolution_notes}</Text>
                  {!!ticket.root_cause && (
                    <View style={styles.rootCause}>
                      <Text style={styles.rootCauseLabel}>Root Cause:</Text>
                      <Text style={styles.rootCauseText}>{ticket.root_cause}</Text>
                    </View>
                  )}
                </View>
              </View>
            )}

            {/* Feedback Section (if closed with feedback) */}
            {ticket.status === 'closed' && ticket.store_feedback && !(ticket as any).rating?.value && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Store Feedback</Text>
                <View style={styles.feedbackCard}>
                  <View style={styles.ratingRow}>
                    {[1, 2, 3, 4, 5].map((star) => (
                      <Ionicons
                        key={star}
                        name={star <= (ticket.store_rating || 0) ? 'star' : 'star-outline'}
                        size={20}
                        color="#EAB308"
                      />
                    ))}
                  </View>
                  <Text style={styles.feedbackText}>{ticket.store_feedback}</Text>
                </View>
              </View>
            )}

            {/* Attachments Section — pt.506 viewer + attach more */}
            <TicketAttachments
              ticketId={ticket.ticket_id}
              attachments={ticket.attachments || []}
              uploaderId={user.employee_id}
              canAdd={!['closed', 'rejected', 'cancelled'].includes(ticket.status) && (ticket.created_by === user.employee_id || ticket.assigned_to === user.employee_id || ticket.pending_approval_by === user.employee_id || isAdminLike || isITSide)}
              onAdded={loadTicket}
            />
          </View>
        )}

        {activeTab === 'comments' && (
          <View style={styles.commentsContent}>
            {comments.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="chatbubbles-outline" size={48} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No comments yet</Text>
                <TouchableOpacity 
                  style={styles.addCommentButton}
                  onPress={() => setShowCommentModal(true)}
                >
                  <Ionicons name="add" size={20} color="#fff" />
                  <Text style={styles.addCommentText}>Add Comment</Text>
                </TouchableOpacity>
              </View>
            ) : (
              comments.map((comment) => (
                <View key={comment.comment_id} style={[styles.commentCard, comment.is_internal && styles.internalComment]}>
                  {comment.is_internal && (
                    <View style={styles.internalBadge}>
                      <Ionicons name="lock-closed" size={12} color="#F97316" />
                      <Text style={styles.internalBadgeText}>Internal</Text>
                    </View>
                  )}
                  <View style={styles.commentHeader}>
                    <View style={styles.commentAvatar}>
                      <Text style={styles.commentInitial}>{comment.created_by_name?.charAt(0) || '?'}</Text>
                    </View>
                    <View style={styles.commentMeta}>
                      <Text style={styles.commentAuthor}>{comment.created_by_name}</Text>
                      <Text style={styles.commentTime}>{getTimeAgo(comment.created_at)}</Text>
                    </View>
                  </View>
                  <Text style={styles.commentText}>{comment.comment}</Text>
                  <CommentThumbs ticketId={ticket.ticket_id} attachments={(comment as any).attachments} />
                </View>
              ))
            )}
          </View>
        )}

        {activeTab === 'activity' && (
          <View style={styles.activityContent}>
            {activity.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="time-outline" size={48} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No activity yet</Text>
              </View>
            ) : (
              activity.map((item, index) => (
                <View key={item.log_id} style={styles.activityItem}>
                  <View style={[styles.activityDot, index === 0 && styles.activityDotActive]} />
                  {index < activity.length - 1 && <View style={styles.activityLine} />}
                  <View style={styles.activityInfo}>
                    <Text style={styles.activityAction}>{item.details}</Text>
                    <Text style={styles.activityMeta}>
                      {item.performed_by_name} • {getTimeAgo(item.created_at)}
                    </Text>
                  </View>
                </View>
              ))
            )}
          </View>
        )}
      </ScrollView>

      <HandoffModal visible={showHandoff} ticketId={ticket.ticket_id} onClose={() => setShowHandoff(false)} onDone={() => { setShowHandoff(false); loadTicket(); }} />
      {/* Action Buttons */}
      {renderActionButtons().length > 0 && (
        <View style={styles.actionBar}>
          {renderActionButtons()}
        </View>
      )}

      {/* Comment Modal */}
      <Modal visible={showCommentModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Add Comment</Text>
              <TouchableOpacity onPress={() => setShowCommentModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <TextInput
              style={styles.modalTextArea}
              value={newComment}
              onChangeText={setNewComment}
              placeholder="Type your comment..."
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={4}
              testID="comment-text-input"
            />
            {(isITSide || canAssign) && <CannedPicker ticketId={ticket_id!} onPick={setNewComment} onManage={() => setShowCommentModal(false)} />}
            <PendingImages items={shots.items} onPick={shots.pick} onRemove={shots.remove} />
            {canAssign && (
              <TouchableOpacity 
                style={styles.internalToggle}
                onPress={() => setIsInternalComment(!isInternalComment)}
              >
                <Ionicons 
                  name={isInternalComment ? 'checkbox' : 'square-outline'} 
                  size={22} 
                  color={Colors.primary} 
                />
                <Text style={styles.internalToggleText}>Internal comment (not visible to store)</Text>
              </TouchableOpacity>
            )}
            <TouchableOpacity 
              style={styles.modalButton}
              onPress={handleAddComment}
              disabled={actionLoading}
              testID="comment-submit-btn"
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Add Comment</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Assign Modal */}
      <Modal visible={showAssignModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Assign Ticket</Text>
              <TouchableOpacity onPress={() => setShowAssignModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalLabel}>Select IT Engineer</Text>
            <ScrollView style={styles.engineerList}>
              {engineers.map((engineer) => (
                <TouchableOpacity
                  key={engineer.employee_id}
                  style={[
                    styles.engineerItem,
                    selectedEngineer === engineer.employee_id && styles.engineerItemSelected
                  ]}
                  onPress={() => setSelectedEngineer(engineer.employee_id)}
                >
                  <View style={styles.engineerAvatar}>
                    <Text style={styles.engineerInitial}>{engineer.name?.charAt(0) || '?'}</Text>
                  </View>
                  <View style={styles.engineerInfo}>
                    <Text style={styles.engineerName}>{engineer.name}</Text>
                    <Text style={styles.engineerEmail}>{engineer.email}</Text>
                  </View>
                  {selectedEngineer === engineer.employee_id && (
                    <Ionicons name="checkmark-circle" size={24} color={Colors.primary} />
                  )}
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity 
              style={styles.modalButton}
              onPress={handleAssign}
              disabled={actionLoading || !selectedEngineer}
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Assign</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Resolve Modal */}
      <Modal visible={showResolveModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <ScrollView style={styles.modalContent} keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: 12 }}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Finish ticket</Text>
              <TouchableOpacity onPress={() => setShowResolveModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalLabel}>Resolution Notes *</Text>
            <TextInput
              style={styles.modalTextArea}
              value={resolution}
              onChangeText={setResolution}
              placeholder="Describe what was done to resolve the issue..."
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={4}
              testID="resolve-notes-input"
            />
            <Text style={styles.modalLabel}>Root Cause (optional)</Text>
            <TextInput
              style={styles.modalInput}
              value={rootCause}
              onChangeText={setRootCause}
              placeholder="What caused this issue?"
              placeholderTextColor={Colors.textDisabled}
            />
            <FixPhotos fix={fix} />
            <TouchableOpacity 
              style={[styles.modalButton, !fix.ready && { opacity: 0.55 }]}
              onPress={handleResolve}
              disabled={actionLoading}
              testID="resolve-submit-btn"
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>{sendLabel}</Text>
              )}
            </TouchableOpacity>
          </ScrollView>
        </View>
      </Modal>

      {/* pt.306 — Send to Procurement Modal */}
      <Modal visible={showProcModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent} testID="send-to-procurement-modal">
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{gate?.approved ? 'Raise the purchase request' : 'Send to Procurement'}</Text>
              <TouchableOpacity onPress={() => setShowProcModal(false)} testID="send-to-procurement-close">
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.procHint}>
              {gate?.approved ? `${gate.approved.by_name} approved this purchase on the ticket. ` : ''}Raises a Purchase Request on behalf of {ticket.created_by_name}. Their Line Manager approves the need first, then the normal approval chain runs. This ticket moves to “With Procurement”.
            </Text>
            {procLines.length > 0 ? <ProcurementLines lines={procLines} onChange={setProcLines} /> : <>
            <Text style={styles.modalLabel}>Item *</Text>
            <TextInput
              style={styles.modalInput}
              value={procDesc}
              onChangeText={setProcDesc}
              placeholder="e.g. Laptop — Dell Latitude 14”"
              placeholderTextColor={Colors.textDisabled}
              testID="send-to-procurement-desc"
            />
            <View style={{ flexDirection: 'row', gap: 10 }}>
              <View style={{ flex: 1 }}>
                <Text style={styles.modalLabel}>Qty</Text>
                <TextInput style={styles.modalInput} value={procQty} onChangeText={setProcQty} keyboardType="numeric" placeholder="1" placeholderTextColor={Colors.textDisabled} testID="send-to-procurement-qty" />
              </View>
              <View style={{ flex: 2 }}>
                <Text style={styles.modalLabel}>Est. unit price (AED) *</Text>
                <TextInput style={styles.modalInput} value={procPrice} onChangeText={setProcPrice} keyboardType="numeric" placeholder="e.g. 3500" placeholderTextColor={Colors.textDisabled} testID="send-to-procurement-price" />
              </View>
            </View></>}
            <Text style={styles.modalLabel}>Note for approvers (optional)</Text>
            <TextInput
              style={styles.modalTextArea}
              value={procNote}
              onChangeText={setProcNote}
              placeholder="Why a purchase is needed instead of a repair…"
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={3}
              testID="send-to-procurement-note"
            />
            <TouchableOpacity
              style={[styles.modalButton, { backgroundColor: '#0F766E' }]}
              onPress={handleSendToProcurement}
              disabled={actionLoading}
              testID="send-to-procurement-submit"
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Raise Purchase Request</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Reject Modal */}
      <Modal visible={showRejectModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Reject Ticket</Text>
              <TouchableOpacity onPress={() => setShowRejectModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalLabel}>Reason for Rejection *</Text>
            <TextInput
              style={styles.modalTextArea}
              value={rejectReason}
              onChangeText={setRejectReason}
              placeholder="Explain why this ticket is being rejected..."
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={4}
            />
            <TouchableOpacity 
              style={[styles.modalButton, styles.rejectModalButton]}
              onPress={handleReject}
              disabled={actionLoading}
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Reject Ticket</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Confirm Resolution Modal */}
      <Modal visible={showConfirmModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle} testID="confirm-modal-title">{received ? 'Confirm you received it' : 'Confirm Resolution'}</Text>
              <TouchableOpacity onPress={() => setShowConfirmModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalLabel}>Rate the fix (optional — or tap a star on the ticket later)</Text>
            <View style={styles.ratingContainer} testID="confirm-rating-stars">
              {[1, 2, 3, 4, 5].map((star) => (
                <TouchableOpacity key={star} onPress={() => setRating(star === rating ? 0 : star)} testID={`confirm-rate-${star}`}>
                  <Ionicons
                    name={star <= rating ? 'star' : 'star-outline'}
                    size={36}
                    color="#EAB308"
                  />
                </TouchableOpacity>
              ))}
            </View>
            <Text style={styles.modalLabel}>Feedback (optional)</Text>
            <TextInput
              style={styles.modalTextArea}
              value={feedback}
              onChangeText={setFeedback}
              placeholder="Any feedback for the IT team?"
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={3}
            />
            <TouchableOpacity 
              style={[styles.modalButton, styles.confirmModalButton]}
              onPress={handleConfirm}
              disabled={actionLoading}
              testID="confirm-close-btn"
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Confirm & Close</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Reject Resolution Modal */}
      <Modal visible={showRejectResolutionModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle} testID="reject-resolution-title">{received ? 'Not received' : 'Reject Resolution'}</Text>
              <TouchableOpacity onPress={() => setShowRejectResolutionModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalLabel}>{received ? 'What did you not receive? *' : 'Why is the issue still not resolved? *'}</Text>
            <TextInput
              style={styles.modalTextArea}
              value={rejectionReason}
              onChangeText={setRejectionReason}
              placeholder={received ? 'e.g. nothing was given to me yet' : 'Describe what is still not working...'}
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={4}
              data-testid="rejection-reason-input"
              testID="rejection-reason-input"
            />
            <TouchableOpacity 
              style={[styles.modalButton, styles.rejectModalButton]}
              onPress={handleRejectResolution}
              disabled={actionLoading}
              testID="submit-reject-resolution-btn"
            >
              {actionLoading ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.modalButtonText}>Reject & Reopen Ticket</Text>
              )}
            </TouchableOpacity>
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
  headerTitle: {
    flex: 1,
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
    marginHorizontal: 8,
  },
  commentButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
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
  tabBar: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tab: {
    flex: 1,
    paddingVertical: 14,
    alignItems: 'center',
  },
  tabActive: {
    borderBottomWidth: 2,
    borderBottomColor: Colors.primary,
  },
  tabText: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  tabTextActive: {
    color: Colors.primary,
    fontWeight: '600',
  },
  content: {
    flex: 1,
  },
  detailsContent: {
    padding: 16,
  },
  statusHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginBottom: 16,
    flexWrap: 'wrap',
  },
  escalationCard: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 12, padding: 12, marginBottom: 16, gap: 4 },
  linkRow: { gap: 4, marginBottom: 12 },
  linkTxt: { fontSize: 12.5, color: '#1D4ED8', fontWeight: '600' },
  confirmCard: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginTop: 12 },
  confirmTxt: { flex: 1, fontSize: 12.5, color: '#78350F', lineHeight: 18 },
  escalationTitle: { fontSize: 13, fontWeight: '700', color: '#B91C1C' },
  escalationRow: { fontSize: 12.5, color: '#7F1D1D', lineHeight: 18 },
  escalationHint: { fontSize: 11.5, color: '#991B1B', marginTop: 4, opacity: 0.8 },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    gap: 6,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  statusText: {
    fontSize: 13,
    fontWeight: '600',
  },
  priorityBadge: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 6,
  },
  priorityText: {
    fontSize: 11,
    fontWeight: '700',
    color: '#fff',
  },
  ticketTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 10,
    lineHeight: 26,
  },
  ticketDescription: {
    fontSize: 15,
    color: Colors.textSecondary,
    lineHeight: 22,
    marginBottom: 20,
  },
  infoGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 20,
  },
  infoCard: {
    width: '47%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'flex-start',
    gap: 6,
  },
  infoLabel: {
    fontSize: 12,
    color: Colors.textDisabled,
  },
  infoValue: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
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
  peopleList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  personRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  personAvatar: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: `${Colors.primary}20`,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  personInitial: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.primary,
  },
  personInfo: {
    flex: 1,
  },
  personName: {
    fontSize: 15,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  personRole: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  resolutionCard: {
    backgroundColor: `#22C55E10`,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#22C55E40',
  },
  resolutionText: {
    fontSize: 14,
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  rootCause: {
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#22C55E40',
  },
  rootCauseLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  rootCauseText: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
  feedbackCard: {
    backgroundColor: `#EAB30810`,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#EAB30840',
  },
  ratingRow: {
    flexDirection: 'row',
    gap: 4,
    marginBottom: 10,
  },
  feedbackText: {
    fontSize: 14,
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  commentsContent: {
    padding: 16,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textDisabled,
    marginTop: 12,
    marginBottom: 16,
  },
  addCommentButton: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 10,
    gap: 8,
  },
  addCommentText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
  commentCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  internalComment: {
    backgroundColor: '#F9731610',
    borderColor: '#F9731640',
  },
  internalBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginBottom: 10,
  },
  internalBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#F97316',
  },
  commentHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 10,
  },
  commentAvatar: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: `${Colors.primary}20`,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 10,
  },
  commentInitial: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  commentMeta: {
    flex: 1,
  },
  commentAuthor: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  commentTime: {
    fontSize: 12,
    color: Colors.textDisabled,
  },
  commentText: {
    fontSize: 14,
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  activityContent: {
    padding: 16,
  },
  activityItem: {
    flexDirection: 'row',
    paddingLeft: 8,
    minHeight: 60,
  },
  activityDot: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: Colors.border,
    marginTop: 4,
  },
  activityDotActive: {
    backgroundColor: Colors.primary,
  },
  activityLine: {
    position: 'absolute',
    left: 13,
    top: 20,
    bottom: 0,
    width: 2,
    backgroundColor: Colors.border,
  },
  activityInfo: {
    flex: 1,
    marginLeft: 14,
    paddingBottom: 16,
  },
  activityAction: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  activityMeta: {
    fontSize: 12,
    color: Colors.textDisabled,
    marginTop: 4,
  },
  handoffBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: '#DDD6FE', borderRadius: 10, padding: 10, marginTop: 10 },
  handoffText: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.primary },
  startHint: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#F5F3FF', borderRadius: 10, padding: 10, marginTop: 10 },
  startHintText: { flex: 1, fontSize: 12.5, color: '#5B21B6', lineHeight: 17, fontWeight: '600' },
  actionBar: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    flexDirection: 'row',
    padding: 16,
    gap: 10,
    backgroundColor: Colors.cardBackground,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  actionButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    borderRadius: 10,
    gap: 8,
  },
  actionButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
  approveButton: {
    backgroundColor: '#10B981',
  },
  rejectButton: {
    backgroundColor: '#EF4444',
  },
  assignButton: {
    backgroundColor: '#3B82F6',
  },
  startButton: {
    backgroundColor: '#8B5CF6',
  },
  resolveButton: {
    backgroundColor: '#22C55E',
  },
  procButton: {
    backgroundColor: '#0F766E',
  },
  procHint: {
    fontSize: 12.5,
    color: Colors.textSecondary,
    lineHeight: 18,
    marginBottom: 6,
  },
  linkedPrCard: {
    backgroundColor: '#0F766E0D',
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#0F766E40',
    gap: 4,
  },
  linkedPrTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  linkedPrNumber: {
    flex: 1,
    fontSize: 15,
    fontWeight: '800',
    color: '#0F766E',
  },
  linkedPrAmt: {
    fontSize: 13,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  linkedPrStatus: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  linkedPrMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 17,
  },
  linkedPrNote: {
    fontSize: 13,
    fontStyle: 'italic',
    color: Colors.textPrimary,
    lineHeight: 18,
  },
  collectBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: '#E0F2FE',
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#7DD3FC',
    marginBottom: 12,
  },
  collectTitle: {
    fontSize: 14,
    fontWeight: '800',
    color: '#0369A1',
  },
  collectSub: {
    fontSize: 12,
    color: '#075985',
    marginTop: 3,
    lineHeight: 17,
  },
  decisionCurrent: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 8,
    lineHeight: 18,
  },
  decisionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  decisionChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  decisionTxt: {
    fontSize: 12.5,
    fontWeight: '700',
  },
  decisionNote: {
    marginTop: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 13,
    color: Colors.textPrimary,
    backgroundColor: Colors.cardBackground,
  },
  decisionHint: {
    fontSize: 11.5,
    color: Colors.textSecondary,
    marginTop: 6,
  },
  confirmButton: {
    backgroundColor: Colors.primary,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    maxHeight: '80%',
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 20,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  modalLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
    marginTop: 12,
  },
  modalInput: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  modalTextArea: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
    minHeight: 100,
    textAlignVertical: 'top',
  },
  modalButton: {
    backgroundColor: Colors.primary,
    paddingVertical: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 20,
  },
  rejectModalButton: {
    backgroundColor: '#EF4444',
  },
  confirmModalButton: {
    backgroundColor: '#22C55E',
  },
  modalButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  internalToggle: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 12,
  },
  internalToggleText: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  engineerList: {
    maxHeight: 300,
    marginTop: 8,
  },
  engineerItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderRadius: 10,
    backgroundColor: Colors.background,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  engineerItemSelected: {
    borderColor: Colors.primary,
    backgroundColor: `${Colors.primary}10`,
  },
  engineerAvatar: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: `${Colors.primary}20`,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  engineerInitial: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.primary,
  },
  engineerInfo: {
    flex: 1,
  },
  engineerName: {
    fontSize: 15,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  engineerEmail: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  ratingContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 12,
  },
  // Attachment styles
  attachmentsList: {
    gap: 10,
  },
  attachmentCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  attachmentIcon: {
    width: 44,
    height: 44,
    borderRadius: 10,
    backgroundColor: `${Colors.primary}15`,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  attachmentInfo: {
    flex: 1,
  },
  attachmentName: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  attachmentMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  downloadBtn: {
    width: 36,
    height: 36,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: `${Colors.primary}10`,
    borderRadius: 8,
  },
});
