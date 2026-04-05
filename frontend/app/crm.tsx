import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, RefreshControl, Modal, Alert, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

type TabKey = 'dashboard' | 'leads' | 'contacts';
const TABS: { key: TabKey; label: string; icon: string }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: 'pulse-outline' },
  { key: 'leads', label: 'Leads', icon: 'funnel-outline' },
  { key: 'contacts', label: 'Contacts', icon: 'people-outline' },
];

const STAGE_COLORS: Record<string, string> = {
  new: '#3B82F6', contacted: '#8B5CF6', qualified: '#F59E0B',
  proposal: '#F97316', negotiation: '#06B6D4', won: '#10B981', lost: '#EF4444',
};
const PRIORITY_COLORS: Record<string, string> = { hot: '#EF4444', warm: '#F59E0B', cold: '#3B82F6' };

export default function CRMPage() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [tab, setTab] = useState<TabKey>('dashboard');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboard, setDashboard] = useState<any>(null);
  const [leads, setLeads] = useState<any[]>([]);
  const [contacts, setContacts] = useState<any[]>([]);
  const [config, setConfig] = useState<any>(null);
  const [showLeadModal, setShowLeadModal] = useState(false);
  const [showContactModal, setShowContactModal] = useState(false);
  const [leadForm, setLeadForm] = useState({ title: '', contact_name: '', contact_phone: '', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '' });
  const [contactForm, setContactForm] = useState({ name: '', phone: '', email: '', category: 'Individual', notes: '' });
  const [stageFilter, setStageFilter] = useState('all');

  const load = useCallback(async () => {
    try {
      const [dashRes, configRes] = await Promise.all([
        api.get('/crm/dashboard'),
        api.get('/crm/config'),
      ]);
      setDashboard(dashRes.data);
      setConfig(configRes.data);

      const [leadsRes, contactsRes] = await Promise.all([
        api.get('/crm/leads?limit=100'),
        api.get('/crm/contacts?limit=100'),
      ]);
      setLeads(leadsRes.data.leads || []);
      setContacts(contactsRes.data.contacts || []);
    } catch { /* silent */ }
    setLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => { load(); }, [load]);
  const onRefresh = () => { setRefreshing(true); load(); };

  const createLead = async () => {
    if (!leadForm.title || !leadForm.contact_name) {
      Alert.alert('Error', 'Title and Contact Name are required');
      return;
    }
    try {
      await api.post('/crm/leads', {
        ...leadForm,
        estimated_value: parseFloat(leadForm.estimated_value) || 0,
        branch: user?.branch_id || '',
        created_by: user?.employee_id,
        created_by_name: user?.name,
        assigned_to: user?.employee_id,
        assigned_to_name: user?.name,
      });
      setShowLeadModal(false);
      setLeadForm({ title: '', contact_name: '', contact_phone: '', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '' });
      load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };

  const createContact = async () => {
    if (!contactForm.name) {
      Alert.alert('Error', 'Name is required');
      return;
    }
    try {
      await api.post('/crm/contacts', {
        ...contactForm,
        branch: user?.branch_id || '',
        created_by: user?.employee_id,
      });
      setShowContactModal(false);
      setContactForm({ name: '', phone: '', email: '', category: 'Individual', notes: '' });
      load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };

  const updateLeadStage = async (leadId: string, newStage: string) => {
    try {
      await api.put(`/crm/leads/${leadId}`, { stage: newStage, updated_by: user?.employee_id });
      load();
    } catch { /* silent */ }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      </SafeAreaView>
    );
  }

  const filteredLeads = stageFilter === 'all' ? leads : leads.filter(l => l.stage === stageFilter);

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.headerRow}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backBtn}>
            <Ionicons name="arrow-back" size={22} color={Colors.textPrimary} />
          </TouchableOpacity>
          <View>
            <Text style={styles.headerTitle}>CRM</Text>
            <Text style={styles.headerSub}>Customer Relationship Manager</Text>
          </View>
        </View>
      </View>

      {/* Tab Bar */}
      <View style={styles.tabBar}>
        {TABS.map(t => (
          <TouchableOpacity key={t.key} onPress={() => setTab(t.key)} style={[styles.tabItem, tab === t.key && styles.tabItemActive]} data-testid={`crm-tab-${t.key}`}>
            <Ionicons name={t.icon as any} size={18} color={tab === t.key ? Colors.primary : Colors.textSecondary} />
            <Text style={[styles.tabLabel, tab === t.key && styles.tabLabelActive]}>{t.label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {tab === 'dashboard' && <DashboardView data={dashboard} />}
        {tab === 'leads' && (
          <View style={styles.section}>
            {/* Stage filter pills */}
            <ScrollView horizontal showsScrollIndicator={false} style={{ marginBottom: 12 }}>
              <TouchableOpacity onPress={() => setStageFilter('all')} style={[styles.pill, stageFilter === 'all' && styles.pillActive]}>
                <Text style={[styles.pillText, stageFilter === 'all' && styles.pillTextActive]}>All ({leads.length})</Text>
              </TouchableOpacity>
              {(config?.lead_stages || []).map((s: string) => {
                const count = leads.filter(l => l.stage === s).length;
                return (
                  <TouchableOpacity key={s} onPress={() => setStageFilter(s)} style={[styles.pill, stageFilter === s && { ...styles.pillActive, backgroundColor: STAGE_COLORS[s] }]}>
                    <Text style={[styles.pillText, stageFilter === s && styles.pillTextActive]}>{s.charAt(0).toUpperCase() + s.slice(1)} ({count})</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>

            {/* Lead cards */}
            {filteredLeads.map(lead => (
              <LeadCard key={lead.lead_id} lead={lead} onStageChange={updateLeadStage} stages={config?.lead_stages || []} />
            ))}
            {filteredLeads.length === 0 && <Text style={styles.emptyText}>No leads found</Text>}

            <TouchableOpacity style={styles.fab} onPress={() => setShowLeadModal(true)} data-testid="crm-add-lead">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>
          </View>
        )}
        {tab === 'contacts' && (
          <View style={styles.section}>
            {contacts.map(c => (
              <View key={c.contact_id} style={styles.contactCard} data-testid={`contact-${c.contact_id}`}>
                <View style={styles.contactAvatar}>
                  <Ionicons name="person" size={20} color={Colors.primary} />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.contactName}>{c.name}</Text>
                  {c.phone ? <Text style={styles.contactMeta}>{c.phone}</Text> : null}
                  {c.email ? <Text style={styles.contactMeta}>{c.email}</Text> : null}
                  {c.branch ? <Text style={styles.contactBranch}>{c.branch} | {c.category}</Text> : null}
                </View>
              </View>
            ))}
            {contacts.length === 0 && <Text style={styles.emptyText}>No contacts yet</Text>}

            <TouchableOpacity style={styles.fab} onPress={() => setShowContactModal(true)} data-testid="crm-add-contact">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>
          </View>
        )}
        <View style={{ height: 80 }} />
      </ScrollView>

      {/* Add Lead Modal */}
      <Modal visible={showLeadModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>New Lead</Text>
              <TouchableOpacity onPress={() => setShowLeadModal(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <ScrollView style={{ maxHeight: 400 }}>
              <Text style={styles.formLabel}>Title *</Text>
              <TextInput style={styles.formInput} value={leadForm.title} onChangeText={v => setLeadForm({ ...leadForm, title: v })} placeholder="e.g. Gold necklace inquiry" data-testid="lead-title" />
              <Text style={styles.formLabel}>Contact Name *</Text>
              <TextInput style={styles.formInput} value={leadForm.contact_name} onChangeText={v => setLeadForm({ ...leadForm, contact_name: v })} autoCapitalize="characters" data-testid="lead-contact-name" />
              <Text style={styles.formLabel}>Contact Phone</Text>
              <TextInput style={styles.formInput} value={leadForm.contact_phone} onChangeText={v => setLeadForm({ ...leadForm, contact_phone: v })} keyboardType="phone-pad" data-testid="lead-phone" />
              <Text style={styles.formLabel}>Source</Text>
              <View style={styles.chipRow}>
                {(config?.lead_sources || []).map((s: string) => (
                  <TouchableOpacity key={s} onPress={() => setLeadForm({ ...leadForm, source: s })} style={[styles.chip, leadForm.source === s && styles.chipActive]}>
                    <Text style={[styles.chipText, leadForm.source === s && { color: '#fff' }]}>{s}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.formLabel}>Priority</Text>
              <View style={styles.chipRow}>
                {['hot', 'warm', 'cold'].map(p => (
                  <TouchableOpacity key={p} onPress={() => setLeadForm({ ...leadForm, priority: p })} style={[styles.chip, leadForm.priority === p && { backgroundColor: PRIORITY_COLORS[p], borderColor: PRIORITY_COLORS[p] }]}>
                    <Text style={[styles.chipText, leadForm.priority === p && { color: '#fff' }]}>{p.toUpperCase()}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.formLabel}>Product Interest</Text>
              <TextInput style={styles.formInput} value={leadForm.product_interest} onChangeText={v => setLeadForm({ ...leadForm, product_interest: v })} placeholder="e.g. 22K Gold, Diamond" />
              <Text style={styles.formLabel}>Estimated Value (AED)</Text>
              <TextInput style={styles.formInput} value={leadForm.estimated_value} onChangeText={v => setLeadForm({ ...leadForm, estimated_value: v })} keyboardType="numeric" />
              <Text style={styles.formLabel}>Notes</Text>
              <TextInput style={[styles.formInput, { height: 60 }]} value={leadForm.notes} onChangeText={v => setLeadForm({ ...leadForm, notes: v })} multiline />
            </ScrollView>
            <TouchableOpacity style={styles.submitBtn} onPress={createLead} data-testid="submit-lead">
              <Text style={styles.submitBtnText}>Create Lead</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Add Contact Modal */}
      <Modal visible={showContactModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>New Contact</Text>
              <TouchableOpacity onPress={() => setShowContactModal(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={styles.formLabel}>Name *</Text>
            <TextInput style={styles.formInput} value={contactForm.name} onChangeText={v => setContactForm({ ...contactForm, name: v })} autoCapitalize="characters" data-testid="contact-name" />
            <Text style={styles.formLabel}>Phone</Text>
            <TextInput style={styles.formInput} value={contactForm.phone} onChangeText={v => setContactForm({ ...contactForm, phone: v })} keyboardType="phone-pad" />
            <Text style={styles.formLabel}>Email</Text>
            <TextInput style={styles.formInput} value={contactForm.email} onChangeText={v => setContactForm({ ...contactForm, email: v })} keyboardType="email-address" />
            <Text style={styles.formLabel}>Category</Text>
            <View style={styles.chipRow}>
              {['Individual', 'Corporate', 'VIP', 'Wholesale'].map(c => (
                <TouchableOpacity key={c} onPress={() => setContactForm({ ...contactForm, category: c })} style={[styles.chip, contactForm.category === c && styles.chipActive]}>
                  <Text style={[styles.chipText, contactForm.category === c && { color: '#fff' }]}>{c}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <Text style={styles.formLabel}>Notes</Text>
            <TextInput style={[styles.formInput, { height: 60 }]} value={contactForm.notes} onChangeText={v => setContactForm({ ...contactForm, notes: v })} multiline />
            <TouchableOpacity style={styles.submitBtn} onPress={createContact} data-testid="submit-contact">
              <Text style={styles.submitBtnText}>Create Contact</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

function DashboardView({ data }: { data: any }) {
  if (!data) return null;
  return (
    <View style={styles.section}>
      {/* Summary Stats */}
      <View style={styles.statsRow} data-testid="crm-dashboard-stats">
        <View style={[styles.statCard, { borderLeftColor: '#3B82F6' }]}>
          <Text style={styles.statVal}>{data.total_leads}</Text>
          <Text style={styles.statLabel}>Total Leads</Text>
        </View>
        <View style={[styles.statCard, { borderLeftColor: '#F59E0B' }]}>
          <Text style={styles.statVal}>{data.open_leads}</Text>
          <Text style={styles.statLabel}>Open</Text>
        </View>
        <View style={[styles.statCard, { borderLeftColor: '#10B981' }]}>
          <Text style={styles.statVal}>{data.won_leads}</Text>
          <Text style={styles.statLabel}>Won</Text>
        </View>
        <View style={[styles.statCard, { borderLeftColor: '#8B5CF6' }]}>
          <Text style={styles.statVal}>{data.total_contacts}</Text>
          <Text style={styles.statLabel}>Contacts</Text>
        </View>
      </View>

      {data.won_value > 0 && (
        <View style={styles.wonValueCard}>
          <Ionicons name="trophy" size={24} color="#D4AF37" />
          <View>
            <Text style={styles.wonValueLabel}>Won Pipeline Value</Text>
            <Text style={styles.wonValueNum}>AED {data.won_value.toLocaleString()}</Text>
          </View>
        </View>
      )}

      {/* Pipeline stages */}
      <Text style={styles.sectionTitle}>Pipeline</Text>
      {Object.entries(data.stages || {}).map(([stage, info]: [string, any]) => (
        <View key={stage} style={styles.pipelineRow}>
          <View style={[styles.stageDot, { backgroundColor: STAGE_COLORS[stage] || '#888' }]} />
          <Text style={styles.pipelineStage}>{stage.charAt(0).toUpperCase() + stage.slice(1)}</Text>
          <Text style={styles.pipelineCount}>{info.count}</Text>
          <Text style={styles.pipelineValue}>AED {info.value.toLocaleString()}</Text>
        </View>
      ))}
      {Object.keys(data.stages || {}).length === 0 && <Text style={styles.emptyText}>No leads yet. Create your first lead!</Text>}

      {/* Sources */}
      {Object.keys(data.sources || {}).length > 0 && (
        <>
          <Text style={[styles.sectionTitle, { marginTop: 16 }]}>Lead Sources</Text>
          {Object.entries(data.sources || {}).map(([source, count]: [string, any]) => (
            <View key={source} style={styles.sourceRow}>
              <Text style={styles.sourceName}>{source}</Text>
              <Text style={styles.sourceCount}>{count}</Text>
            </View>
          ))}
        </>
      )}
    </View>
  );
}

function LeadCard({ lead, onStageChange, stages }: { lead: any; onStageChange: (id: string, stage: string) => void; stages: string[] }) {
  const [expanded, setExpanded] = useState(false);
  const stageColor = STAGE_COLORS[lead.stage] || '#888';
  const priorityColor = PRIORITY_COLORS[lead.priority] || '#888';
  const currentIdx = stages.indexOf(lead.stage);

  return (
    <View style={[styles.leadCard, { borderLeftColor: stageColor }]} data-testid={`lead-${lead.lead_id}`}>
      <TouchableOpacity onPress={() => setExpanded(!expanded)} activeOpacity={0.8}>
        <View style={styles.leadHeader}>
          <View style={{ flex: 1 }}>
            <Text style={styles.leadTitle}>{lead.title}</Text>
            <Text style={styles.leadContact}>{lead.contact_name} {lead.contact_phone ? `| ${lead.contact_phone}` : ''}</Text>
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <View style={[styles.stageBadge, { backgroundColor: stageColor }]}>
              <Text style={styles.stageBadgeText}>{lead.stage?.toUpperCase()}</Text>
            </View>
            <View style={[styles.priorityBadge, { backgroundColor: priorityColor + '20', borderColor: priorityColor }]}>
              <Text style={[styles.priorityBadgeText, { color: priorityColor }]}>{lead.priority?.toUpperCase()}</Text>
            </View>
          </View>
        </View>
        {lead.estimated_value > 0 && (
          <Text style={styles.leadValue}>AED {lead.estimated_value.toLocaleString()}</Text>
        )}
        {lead.product_interest ? <Text style={styles.leadInterest}>{lead.product_interest}</Text> : null}
      </TouchableOpacity>

      {expanded && (
        <View style={styles.leadExpanded}>
          <Text style={styles.leadExpandedLabel}>Source: {lead.source} | Branch: {lead.branch || '-'}</Text>
          {lead.notes ? <Text style={styles.leadExpandedLabel}>Notes: {lead.notes}</Text> : null}
          <Text style={[styles.leadExpandedLabel, { marginTop: 8, fontWeight: '600' }]}>Move to:</Text>
          <View style={styles.chipRow}>
            {stages.filter(s => s !== lead.stage).map(s => (
              <TouchableOpacity key={s} onPress={() => onStageChange(lead.lead_id, s)} style={[styles.stageChip, { borderColor: STAGE_COLORS[s] }]}>
                <Text style={[styles.stageChipText, { color: STAGE_COLORS[s] }]}>{s}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { backgroundColor: Colors.cardBackground, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  backBtn: { width: 36, height: 36, borderRadius: 18, backgroundColor: Colors.background, alignItems: 'center', justifyContent: 'center' },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary },
  tabBar: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  tabItem: { flex: 1, alignItems: 'center', paddingVertical: 10, gap: 2, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabItemActive: { borderBottomColor: Colors.primary },
  tabLabel: { fontSize: 11, color: Colors.textSecondary },
  tabLabelActive: { color: Colors.primary, fontWeight: '700' },
  section: { padding: 16 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },
  emptyText: { textAlign: 'center', color: Colors.textSecondary, fontSize: 13, paddingVertical: 20 },

  // Stats
  statsRow: { flexDirection: 'row', gap: 8, marginBottom: 16 },
  statCard: { flex: 1, backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, borderLeftWidth: 3, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  statVal: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  statLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },

  // Won value
  wonValueCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#FDF2F4', borderRadius: 12, padding: 16, marginBottom: 16, borderWidth: 1, borderColor: '#F0D4DB' },
  wonValueLabel: { fontSize: 12, color: Colors.textSecondary },
  wonValueNum: { fontSize: 20, fontWeight: '800', color: '#10B981' },

  // Pipeline
  pipelineRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 8 },
  stageDot: { width: 10, height: 10, borderRadius: 5 },
  pipelineStage: { flex: 1, fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  pipelineCount: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 30, textAlign: 'center' },
  pipelineValue: { fontSize: 12, color: Colors.textSecondary, minWidth: 80, textAlign: 'right' },

  // Source
  sourceRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: Colors.border },
  sourceName: { fontSize: 13, color: Colors.textPrimary },
  sourceCount: { fontSize: 14, fontWeight: '700', color: Colors.primary },

  // Lead Card
  leadCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4 },
  leadHeader: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  leadTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 2 },
  leadContact: { fontSize: 12, color: Colors.textSecondary },
  leadValue: { fontSize: 13, fontWeight: '700', color: '#10B981', marginTop: 4 },
  leadInterest: { fontSize: 11, color: Colors.textSecondary, marginTop: 2, fontStyle: 'italic' },
  leadExpanded: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border },
  leadExpandedLabel: { fontSize: 12, color: Colors.textSecondary, marginBottom: 4 },
  stageBadge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, marginBottom: 4 },
  stageBadgeText: { color: '#fff', fontSize: 9, fontWeight: '700' },
  priorityBadge: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, borderWidth: 1 },
  priorityBadgeText: { fontSize: 9, fontWeight: '700' },

  // Contact Card
  contactCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  contactAvatar: { width: 40, height: 40, borderRadius: 20, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  contactName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  contactMeta: { fontSize: 12, color: Colors.textSecondary },
  contactBranch: { fontSize: 11, color: Colors.primary, marginTop: 2 },

  // Chips/Pills
  pill: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, marginRight: 6 },
  pillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  pillText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  pillTextActive: { color: '#fff' },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 12 },
  chip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  stageChip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 16, borderWidth: 1 },
  stageChipText: { fontSize: 11, fontWeight: '700' },

  // FAB
  fab: { position: 'absolute', bottom: 16, right: 16, width: 56, height: 56, borderRadius: 28, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center', shadowColor: '#000', shadowOffset: { width: 0, height: 4 }, shadowOpacity: 0.2, shadowRadius: 8, elevation: 5 },

  // Modal
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  modalContent: { backgroundColor: Colors.cardBackground, borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, maxHeight: '80%' },
  modalHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 },
  modalTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  formLabel: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 4, marginTop: 8 },
  formInput: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 10, fontSize: 14, color: Colors.textPrimary, backgroundColor: Colors.background },
  submitBtn: { backgroundColor: Colors.primary, borderRadius: 12, padding: 14, alignItems: 'center', marginTop: 16 },
  submitBtnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
});
