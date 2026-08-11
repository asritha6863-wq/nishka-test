import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, RefreshControl, Modal, Alert, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';

import { BackButton } from '../components/BackButton';

type TabKey = 'dashboard' | 'leads' | 'contacts' | 'follow-ups';
const TABS: { key: TabKey; label: string; icon: string }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: 'pulse-outline' },
  { key: 'leads', label: 'Leads', icon: 'funnel-outline' },
  { key: 'contacts', label: 'Contacts', icon: 'people-outline' },
  { key: 'follow-ups', label: 'Follow-ups', icon: 'alarm-outline' },
];

const STAGE_COLORS: Record<string, string> = {
  new: '#3B82F6', contacted: '#8B5CF6', qualified: '#F59E0B',
  proposal: '#F97316', negotiation: '#06B6D4', won: '#10B981', lost: '#EF4444',
};
const PRIORITY_COLORS: Record<string, string> = { hot: '#EF4444', warm: '#F59E0B', cold: '#3B82F6' };

// Validation helpers
const isNameValid = (n: string) => /^[A-Za-z\s\.\,\-\']+$/.test(n);

// Phone country codes
const CRM_COUNTRY_CODES = [
  { code: '+971', name: 'UAE', digits: 9 },
  { code: '+91', name: 'India', digits: 10 },
  { code: '+966', name: 'Saudi', digits: 9 },
  { code: '+968', name: 'Oman', digits: 8 },
  { code: '+973', name: 'Bahrain', digits: 8 },
  { code: '+974', name: 'Qatar', digits: 8 },
  { code: '+965', name: 'Kuwait', digits: 8 },
  { code: '+44', name: 'UK', digits: 10 },
  { code: '+1', name: 'US/CA', digits: 10 },
  { code: '+63', name: 'Philippines', digits: 10 },
  { code: '+92', name: 'Pakistan', digits: 10 },
  { code: '+880', name: 'Bangladesh', digits: 10 },
];

const extractCrmPhoneParts = (phone: string) => {
  if (!phone) return { countryCode: '+971', number: '' };
  const cleaned = phone.replace(/[\s\-]/g, '');
  const sorted = [...CRM_COUNTRY_CODES].sort((a, b) => b.code.length - a.code.length);
  for (const cc of sorted) {
    if (cleaned.startsWith(cc.code)) {
      return { countryCode: cc.code, number: cleaned.slice(cc.code.length) };
    }
  }
  // Auto-detect based on digit count
  const digitsOnly = cleaned.replace(/[^0-9]/g, '');
  if (digitsOnly.length === 10 && (digitsOnly.startsWith('9') || digitsOnly.startsWith('8') || digitsOnly.startsWith('7') || digitsOnly.startsWith('6'))) {
    return { countryCode: '+91', number: digitsOnly };
  }
  if (digitsOnly.length === 9 && digitsOnly.startsWith('5')) {
    return { countryCode: '+971', number: digitsOnly };
  }
  return { countryCode: '+971', number: digitsOnly };
};

// CRM Phone Input component
const CrmPhoneInput = ({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) => {
  const parts = extractCrmPhoneParts(value);
  const [selectedCode, setSelectedCode] = React.useState(parts.countryCode);
  const [numberPart, setNumberPart] = React.useState(parts.number);
  const [showDropdown, setShowDropdown] = React.useState(false);

  React.useEffect(() => {
    const p = extractCrmPhoneParts(value);
    setSelectedCode(p.countryCode);
    setNumberPart(p.number);
  }, [value]);

  const selectedCountry = CRM_COUNTRY_CODES.find(c => c.code === selectedCode) || CRM_COUNTRY_CODES[0];

  const handleNumberChange = (text: string) => {
    const digits = text.replace(/[^0-9]/g, '').substring(0, selectedCountry.digits);
    setNumberPart(digits);
    onChange(selectedCode + digits);
  };

  const handleCodeSelect = (code: string) => {
    setSelectedCode(code);
    const cc = CRM_COUNTRY_CODES.find(c => c.code === code) || CRM_COUNTRY_CODES[0];
    const trimmed = numberPart.substring(0, cc.digits);
    setNumberPart(trimmed);
    onChange(code + trimmed);
    setShowDropdown(false);
  };

  return (
    <View>
      <Text style={styles.formLabel}>{label}</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity
          onPress={() => setShowDropdown(!showDropdown)}
          style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, padding: 12, backgroundColor: '#f8fafc', flexDirection: 'row', alignItems: 'center', minWidth: 95 }}
          data-testid={`crm-phone-code-${label.toLowerCase().replace(/\s/g, '-')}`}
        >
          <Text style={{ fontSize: 14, color: '#111', fontWeight: '600' }}>{selectedCode}</Text>
          <Ionicons name="chevron-down" size={14} color="#666" style={{ marginLeft: 4 }} />
        </TouchableOpacity>
        <TextInput
          style={[styles.formInput, { flex: 1, marginBottom: 0 }]}
          value={numberPart}
          onChangeText={handleNumberChange}
          keyboardType="phone-pad"
          placeholder={`${'X'.repeat(selectedCountry.digits)}`}
          maxLength={selectedCountry.digits}
        />
      </View>
      {showDropdown && (
        <View style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff', marginTop: 4, maxHeight: 180, zIndex: 999 }}>
          <ScrollView nestedScrollEnabled style={{ maxHeight: 180 }}>
            {CRM_COUNTRY_CODES.map(cc => (
              <TouchableOpacity
                key={cc.code}
                onPress={() => handleCodeSelect(cc.code)}
                style={{ flexDirection: 'row', justifyContent: 'space-between', padding: 10, borderBottomWidth: 1, borderBottomColor: '#f1f5f9', backgroundColor: cc.code === selectedCode ? '#eff6ff' : '#fff' }}
              >
                <Text style={{ fontSize: 13, fontWeight: cc.code === selectedCode ? '700' : '400', color: '#111' }}>{cc.code} {cc.name}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}
    </View>
  );
};

const fmtDateDMY = (d: string) => { 
  if (!d) return '-'; 
  // Already in DD/MM/YYYY format
  if (/^\d{1,2}\/\d{1,2}\/\d{4}$/.test(d)) return d;
  // ISO format YYYY-MM-DD
  const p = d.split('T')[0].split('-'); 
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : d; 
};

// CRM Date Picker Component (DD/MM/YYYY format)
const CrmDatePicker = ({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) => {
  const [showPicker, setShowPicker] = React.useState(false);
  const [selectedYear, setSelectedYear] = React.useState(new Date().getFullYear());
  const [selectedMonth, setSelectedMonth] = React.useState(new Date().getMonth());

  React.useEffect(() => {
    if (value) {
      // Try DD/MM/YYYY
      let match = value.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
      if (match) { setSelectedYear(parseInt(match[3])); setSelectedMonth(parseInt(match[2]) - 1); return; }
      // Try YYYY-MM-DD
      match = value.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
      if (match) { setSelectedYear(parseInt(match[1])); setSelectedMonth(parseInt(match[2]) - 1); }
    }
  }, [value]);

  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const getDaysInMonth = (y: number, m: number) => new Date(y, m + 1, 0).getDate();
  const getFirstDayOfMonth = (y: number, m: number) => new Date(y, m, 1).getDay();

  const handleDaySelect = (day: number) => {
    const dd = String(day).padStart(2, '0');
    const mm = String(selectedMonth + 1).padStart(2, '0');
    onChange(`${dd}/${mm}/${selectedYear}`);
    setShowPicker(false);
  };

  const days = getDaysInMonth(selectedYear, selectedMonth);
  const firstDay = getFirstDayOfMonth(selectedYear, selectedMonth);
  const daySlots: (number | null)[] = [];
  for (let i = 0; i < firstDay; i++) daySlots.push(null);
  for (let d = 1; d <= days; d++) daySlots.push(d);

  // Parse current value to highlight selected day
  let currentDay = 0;
  if (value) {
    let m = value.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (m && parseInt(m[3]) === selectedYear && parseInt(m[2]) - 1 === selectedMonth) currentDay = parseInt(m[1]);
    if (!m) {
      m = value.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
      if (m && parseInt(m[1]) === selectedYear && parseInt(m[2]) - 1 === selectedMonth) currentDay = parseInt(m[3]);
    }
  }

  // Display value in DD/MM/YYYY
  let displayValue = value || '';
  const isoMatch = value?.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (isoMatch) displayValue = `${isoMatch[3].padStart(2,'0')}/${isoMatch[2].padStart(2,'0')}/${isoMatch[1]}`;

  return (
    <View style={{ marginBottom: 12 }}>
      <Text style={styles.formLabel}>{label}</Text>
      <TouchableOpacity
        onPress={() => setShowPicker(!showPicker)}
        style={[styles.formInput, { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 0 }]}
        data-testid={`crm-date-${label.toLowerCase().replace(/[\s\/()]/g, '-')}`}
      >
        <Text style={{ fontSize: 14, color: displayValue ? '#111' : '#9ca3af' }}>{displayValue || 'DD/MM/YYYY'}</Text>
        <Ionicons name="calendar-outline" size={18} color="#666" />
      </TouchableOpacity>
      {showPicker && (
        <View style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff', marginTop: 4, padding: 12, zIndex: 999 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <TouchableOpacity onPress={() => { if (selectedMonth === 0) { setSelectedMonth(11); setSelectedYear(selectedYear - 1); } else setSelectedMonth(selectedMonth - 1); }}>
              <Ionicons name="chevron-back" size={20} color={Colors.primary} />
            </TouchableOpacity>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <TouchableOpacity onPress={() => setSelectedMonth((selectedMonth + 1) % 12)}>
                <Text style={{ fontSize: 15, fontWeight: '700', color: Colors.primary }}>{months[selectedMonth]}</Text>
              </TouchableOpacity>
              <TextInput
                style={{ fontSize: 15, fontWeight: '700', color: Colors.primary, textAlign: 'center', width: 60, borderBottomWidth: 1, borderBottomColor: '#e2e8f0', padding: 2 }}
                value={String(selectedYear)}
                onChangeText={t => { const y = parseInt(t); if (!isNaN(y)) setSelectedYear(y); }}
                keyboardType="number-pad"
                maxLength={4}
              />
            </View>
            <TouchableOpacity onPress={() => { if (selectedMonth === 11) { setSelectedMonth(0); setSelectedYear(selectedYear + 1); } else setSelectedMonth(selectedMonth + 1); }}>
              <Ionicons name="chevron-forward" size={20} color={Colors.primary} />
            </TouchableOpacity>
          </View>
          <View style={{ flexDirection: 'row' }}>
            {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map(d => (
              <Text key={d} style={{ flex: 1, textAlign: 'center', fontSize: 11, fontWeight: '700', color: '#9ca3af', marginBottom: 4 }}>{d}</Text>
            ))}
          </View>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {daySlots.map((d, i) => (
              <TouchableOpacity
                key={i}
                onPress={() => d && handleDaySelect(d)}
                disabled={!d}
                style={{ width: `${100 / 7}%`, aspectRatio: 1, justifyContent: 'center', alignItems: 'center', borderRadius: 20, backgroundColor: d === currentDay ? Colors.primary : 'transparent' }}
              >
                {d ? <Text style={{ fontSize: 13, fontWeight: d === currentDay ? '700' : '400', color: d === currentDay ? '#fff' : '#111' }}>{d}</Text> : null}
              </TouchableOpacity>
            ))}
          </View>
          <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 12, marginTop: 8 }}>
            <TouchableOpacity onPress={() => { const t = new Date(); handleDaySelect(t.getDate()); setSelectedMonth(t.getMonth()); setSelectedYear(t.getFullYear()); }} style={{ paddingHorizontal: 16, paddingVertical: 6, borderRadius: 6, backgroundColor: Colors.primary + '15' }}>
              <Text style={{ fontSize: 12, color: Colors.primary, fontWeight: '600' }}>Today</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={() => { onChange(''); setShowPicker(false); }} style={{ paddingHorizontal: 16, paddingVertical: 6, borderRadius: 6, backgroundColor: '#f1f5f9' }}>
              <Text style={{ fontSize: 12, color: '#666' }}>Clear</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}
    </View>
  );
};

// CRM Time Picker Component
const CrmTimePicker = ({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) => {
  const [showPicker, setShowPicker] = React.useState(false);
  const [hour, setHour] = React.useState('09');
  const [minute, setMinute] = React.useState('00');
  const [period, setPeriod] = React.useState<'AM' | 'PM'>('AM');

  React.useEffect(() => {
    if (value) {
      const match = value.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
      if (match) {
        setHour(match[1].padStart(2, '0'));
        setMinute(match[2]);
        setPeriod(match[3].toUpperCase() as 'AM' | 'PM');
      }
    }
  }, [value]);

  const handleSet = () => {
    onChange(`${hour}:${minute} ${period}`);
    setShowPicker(false);
  };

  const hours = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, '0'));
  const minutes = ['00', '15', '30', '45'];

  return (
    <View style={{ marginBottom: 12 }}>
      <Text style={styles.formLabel}>{label}</Text>
      <TouchableOpacity
        onPress={() => setShowPicker(!showPicker)}
        style={[styles.formInput, { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 0 }]}
        data-testid={`crm-time-${label.toLowerCase().replace(/[\s\/()]/g, '-')}`}
      >
        <Text style={{ fontSize: 14, color: value ? '#111' : '#9ca3af' }}>{value || 'Select time'}</Text>
        <Ionicons name="time-outline" size={18} color="#666" />
      </TouchableOpacity>
      {showPicker && (
        <View style={{ borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, backgroundColor: '#fff', marginTop: 4, padding: 16, zIndex: 999 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 12, marginBottom: 12 }}>
            {/* Hour selector */}
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 11, color: '#888', marginBottom: 6, fontWeight: '600' }}>Hour</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', width: 120, gap: 4, justifyContent: 'center' }}>
                {hours.map(h => (
                  <TouchableOpacity key={h} onPress={() => setHour(h)} style={{ width: 34, height: 30, borderRadius: 6, backgroundColor: hour === h ? Colors.primary : '#f1f5f9', justifyContent: 'center', alignItems: 'center' }}>
                    <Text style={{ fontSize: 13, fontWeight: hour === h ? '700' : '400', color: hour === h ? '#fff' : '#111' }}>{h}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
            {/* Minute selector */}
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 11, color: '#888', marginBottom: 6, fontWeight: '600' }}>Min</Text>
              <View style={{ gap: 4 }}>
                {minutes.map(m => (
                  <TouchableOpacity key={m} onPress={() => setMinute(m)} style={{ width: 48, height: 30, borderRadius: 6, backgroundColor: minute === m ? Colors.primary : '#f1f5f9', justifyContent: 'center', alignItems: 'center' }}>
                    <Text style={{ fontSize: 13, fontWeight: minute === m ? '700' : '400', color: minute === m ? '#fff' : '#111' }}>{m}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
            {/* AM/PM selector */}
            <View style={{ alignItems: 'center' }}>
              <Text style={{ fontSize: 11, color: '#888', marginBottom: 6, fontWeight: '600' }}>Period</Text>
              <View style={{ gap: 4 }}>
                {(['AM', 'PM'] as const).map(p => (
                  <TouchableOpacity key={p} onPress={() => setPeriod(p)} style={{ width: 48, height: 30, borderRadius: 6, backgroundColor: period === p ? Colors.primary : '#f1f5f9', justifyContent: 'center', alignItems: 'center' }}>
                    <Text style={{ fontSize: 13, fontWeight: period === p ? '700' : '400', color: period === p ? '#fff' : '#111' }}>{p}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
          </View>
          <TouchableOpacity onPress={handleSet} style={{ backgroundColor: Colors.primary, borderRadius: 8, padding: 10, alignItems: 'center' }}>
            <Text style={{ color: '#fff', fontWeight: '700', fontSize: 14 }}>Set Time</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
};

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
  const [followUps, setFollowUps] = useState<any>(null);
  const [stale, setStale] = useState<any>(null);
  const [staleDays, setStaleDays] = useState(14);
  const [showLeadModal, setShowLeadModal] = useState(false);
  const [showContactModal, setShowContactModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState<'leads' | 'contacts' | null>(null);
  const [contactDetail, setContactDetail] = useState<any>(null);
  const [leadForm, setLeadForm] = useState({ title: '', contact_name: '', contact_phone: '', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '', next_follow_up: '', branch: '', assigned_to: '', assigned_to_name: '' });
  const [contactForm, setContactForm] = useState({ name: '', phone: '', email: '', category: 'Individual', notes: '' });
  const [stageFilter, setStageFilter] = useState('all');
  const [ownFilter, setOwnFilter] = useState<'all' | 'assigned' | 'created'>('all');
  const [followUpForm, setFollowUpForm] = useState({ lead_id: '', date: '', time: '', note: '' });
  const [showFollowUpModal, setShowFollowUpModal] = useState(false);
  const [assignTarget, setAssignTarget] = useState<any>(null);
  const [assignStaff, setAssignStaff] = useState<any[]>([]);
  const [assignSearch, setAssignSearch] = useState('');
  const [assignLoading, setAssignLoading] = useState(false);
  // pt.129 — Store (branch) + owner assignment on create, and branch-wise filter.
  const [branches, setBranches] = useState<any[]>([]);
  const [leadStaff, setLeadStaff] = useState<any[]>([]);
  const [leadStaffLoading, setLeadStaffLoading] = useState(false);
  const [branchFilter, setBranchFilter] = useState<string>('all');
  // pt.130 — Lead Status Alerts (idle assigned leads), Store Leaderboard, WhatsApp quick-add.
  const [idleAlerts, setIdleAlerts] = useState<any[]>([]);
  const [leaderboard, setLeaderboard] = useState<any>(null);
  const [showWaModal, setShowWaModal] = useState(false);
  const [waText, setWaText] = useState('');

  const load = useCallback(async () => {
    const eid = user?.employee_id || '';
    const q = eid ? `employee_id=${encodeURIComponent(eid)}` : '';
    try {
      const [dashRes, configRes, fuRes, staleRes] = await Promise.all([
        api.get(`/crm/dashboard${q ? '?' + q : ''}`),
        api.get('/crm/config'),
        api.get(`/crm/follow-ups${q ? '?' + q : ''}`),
        api.get(`/crm/stale-leads?days=${staleDays}${q ? '&' + q : ''}`),
      ]);
      setDashboard(dashRes.data);
      setConfig(configRes.data);
      setFollowUps(fuRes.data);
      setStale(staleRes.data);

      const [leadsRes, contactsRes, brRes] = await Promise.all([
        api.get(`/crm/leads?limit=200${q ? '&' + q : ''}`),
        api.get(`/crm/contacts?limit=200${q ? '&' + q : ''}`),
        api.get('/branches'),
      ]);
      setLeads(leadsRes.data.leads || []);
      setContacts(contactsRes.data.contacts || []);
      setBranches(Array.isArray(brRes.data) ? brRes.data : []);

      // pt.130 — idle-lead alerts (untouched 3+ days) + monthly leaderboard
      try {
        const [alertRes, lbRes] = await Promise.all([
          api.get(`/crm/stale-leads?days=3${q ? '&' + q : ''}`),
          api.get(`/crm/leaderboard${q ? '?' + q : ''}`),
        ]);
        setIdleAlerts(alertRes.data?.stale || []);
        setLeaderboard(lbRes.data || null);
      } catch { setIdleAlerts([]); setLeaderboard(null); }
    } catch { /* silent */ }
    setLoading(false);
    setRefreshing(false);
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);
  const onRefresh = () => { setRefreshing(true); load(); };

  // Stale-window control (7/14/30) — refetch just the stale-leads bucket.
  const changeStaleDays = async (d: number) => {
    setStaleDays(d);
    const eid = user?.employee_id || '';
    const q = eid ? `&employee_id=${encodeURIComponent(eid)}` : '';
    try {
      const r = await api.get(`/crm/stale-leads?days=${d}${q}`);
      setStale(r.data);
    } catch { /* silent */ }
  };

  const createLead = async () => {
    if (!leadForm.title || !leadForm.contact_name) { Alert.alert('Error', 'Title and Contact Name required'); return; }
    if (!isNameValid(leadForm.contact_name)) { Alert.alert('Error', 'Contact Name must contain only letters (no numbers)'); return; }
    const phone = leadForm.contact_phone || '';
    if (leadForm.estimated_value && isNaN(parseFloat(leadForm.estimated_value))) { Alert.alert('Error', 'Estimated Value must be a number'); return; }
    try {
      await api.post('/crm/leads', {
        ...leadForm, contact_phone: phone, estimated_value: parseFloat(leadForm.estimated_value) || 0,
        next_follow_up: leadForm.next_follow_up || null,
        branch: leadForm.branch || user?.branch_id || '', created_by: user?.employee_id,
        created_by_name: user?.name,
        assigned_to: leadForm.assigned_to || user?.employee_id,
        assigned_to_name: leadForm.assigned_to_name || user?.name,
      });
      setShowLeadModal(false);
      setLeadForm({ title: '', contact_name: '', contact_phone: '', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '', next_follow_up: '', branch: '', assigned_to: '', assigned_to_name: '' });
      load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };

  // pt.129 — open the New Lead modal defaulting the store to the user's own
  // branch, and load that store's assignable staff for the owner picker.
  const loadLeadStaff = async (branch: string) => {
    setLeadStaffLoading(true);
    try {
      const parts = [`employee_id=${encodeURIComponent(user?.employee_id || '')}`];
      if (branch) parts.push(`branch=${encodeURIComponent(branch)}`);
      const res = await api.get(`/crm/assignable-staff?${parts.join('&')}`);
      setLeadStaff(res.data?.staff || []);
    } catch { setLeadStaff([]); } finally { setLeadStaffLoading(false); }
  };
  const openLeadModal = () => {
    const b = user?.branch_id || '';
    setLeadForm(f => ({ ...f, branch: b, assigned_to: '', assigned_to_name: '' }));
    setShowLeadModal(true);
    loadLeadStaff(b);
  };
  const selectLeadBranch = (b: string) => {
    setLeadForm(f => ({ ...f, branch: b, assigned_to: '', assigned_to_name: '' }));
    loadLeadStaff(b);
  };
  const selectLeadAssignee = (s: any) => {
    setLeadForm(f => ({ ...f, assigned_to: s.employee_id, assigned_to_name: s.name }));
  };

  // pt.130 — WhatsApp quick-add: parse a pasted enquiry (or open blank) into a
  // pre-filled New Lead with Source = WhatsApp.
  const parseWhatsApp = (text: string) => {
    const t = (text || '').trim();
    const phoneMatch = t.match(/(\+?\d[\d\s\-]{6,16}\d)/);
    let phone = phoneMatch ? phoneMatch[0].replace(/[\s\-]/g, '') : '';
    if (phone && !phone.startsWith('+') && phone.length >= 9) phone = '+' + phone.replace(/^0+/, '');
    const requirement = t.replace(phoneMatch ? phoneMatch[0] : '', '').replace(/\s+/g, ' ').trim().slice(0, 200);
    return { phone, requirement };
  };
  const openWhatsAppQuickAdd = () => { setWaText(''); setShowWaModal(true); };
  const startLeadFromWhatsApp = () => {
    const { phone, requirement } = parseWhatsApp(waText);
    const b = user?.branch_id || '';
    setLeadForm({
      title: requirement ? requirement.slice(0, 60) : 'WhatsApp enquiry',
      contact_name: '', contact_phone: phone, source: 'WhatsApp', priority: 'warm',
      product_interest: requirement, estimated_value: '', notes: waText.trim(),
      next_follow_up: '', branch: b, assigned_to: '', assigned_to_name: '',
    });
    setShowWaModal(false);
    setShowLeadModal(true);
    loadLeadStaff(b);
  };

  const createContact = async () => {
    if (!contactForm.name) { Alert.alert('Error', 'Name required'); return; }
    if (!isNameValid(contactForm.name)) { Alert.alert('Error', 'Name must contain only letters (no numbers)'); return; }
    const phone = contactForm.phone || '';
    try {
      await api.post('/crm/contacts', { ...contactForm, phone, branch: user?.branch_id || '', created_by: user?.employee_id });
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

  const setFollowUp = async () => {
    if (!followUpForm.lead_id || !followUpForm.date) return;
    try {
      const followUpData: any = {
        next_follow_up: followUpForm.date, note: followUpForm.note,
        done_by: user?.employee_id, done_by_name: user?.name,
      };
      if (followUpForm.time) followUpData.reminder_time = followUpForm.time;
      await api.put(`/crm/leads/${followUpForm.lead_id}/follow-up`, followUpData);
      setShowFollowUpModal(false);
      setFollowUpForm({ lead_id: '', date: '', time: '', note: '' });
      load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };

  const openAssign = async (lead: any) => {
    setAssignTarget(lead);
    setAssignSearch('');
    setAssignStaff([]);
    setAssignLoading(true);
    try {
      const eid = user?.employee_id || '';
      const parts = [];
      if (eid) parts.push(`employee_id=${encodeURIComponent(eid)}`);
      if (lead?.branch) parts.push(`branch=${encodeURIComponent(lead.branch)}`);
      const res = await api.get(`/crm/assignable-staff${parts.length ? '?' + parts.join('&') : ''}`);
      setAssignStaff(res.data?.staff || []);
    } catch { /* silent */ } finally { setAssignLoading(false); }
  };

  const doAssign = async (staff: { employee_id: string; name: string }) => {
    if (!assignTarget) return;
    try {
      await api.put(`/crm/leads/${assignTarget.lead_id}`, {
        assigned_to: staff.employee_id,
        assigned_to_name: staff.name,
        updated_by: user?.employee_id,
      });
      setAssignTarget(null);
      load();
      changeStaleDays(staleDays);
    } catch (e: any) { Alert.alert('Error', e?.message || 'Could not assign'); }
  };


  const openContactDetail = async (contactId: string) => {
    try {
      const res = await api.get(`/crm/contacts/${contactId}/detail`);
      setContactDetail(res.data);
    } catch { /* silent */ }
  };

  const handleImport = async (type: 'leads' | 'contacts') => {
    if (Platform.OS !== 'web') { Alert.alert('Info', 'Import is available on web only'); return; }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.xlsx,.csv';
    input.onchange = async (e: any) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const formData = new FormData();
      formData.append('file', file);
      try {
        const url = type === 'leads'
          ? `/crm/import/leads?created_by=${user?.employee_id}&created_by_name=${encodeURIComponent(user?.name || '')}`
          : `/crm/import/contacts?created_by=${user?.employee_id}`;
        const res = await api.post(url, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
        Alert.alert('Import Complete', `Created: ${res.data.created}, Skipped: ${res.data.skipped}${res.data.errors?.length ? ', Errors: ' + res.data.errors.length : ''}`);
        load();
      } catch (e: any) { Alert.alert('Error', e?.message || 'Import failed'); }
    };
    input.click();
  };

  if (loading) {
    return (<SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>);
  }

  const eid = user?.employee_id;
  const myAssignedCount = leads.filter(l => l.assigned_to === eid).length;
  const myCreatedCount = leads.filter(l => l.created_by === eid).length;
  const ownScoped = ownFilter === 'assigned'
    ? leads.filter(l => l.assigned_to === eid)
    : ownFilter === 'created'
    ? leads.filter(l => l.created_by === eid)
    : leads;
  // pt.129 — branch-wise view: filter the (own-scoped) pipeline by store.
  const leadBranches = Array.from(new Set(leads.map((l: any) => l.branch).filter(Boolean))).sort() as string[];
  const showBranchFilter = leadBranches.length > 1;
  const branchScoped = branchFilter === 'all' ? ownScoped : ownScoped.filter((l: any) => l.branch === branchFilter);
  const filteredLeads = stageFilter === 'all' ? branchScoped : branchScoped.filter(l => l.stage === stageFilter);
  const overdueCount = followUps?.total_overdue || 0;
  // Total "needs attention" for the tab badge = overdue follow-ups + unassigned + stale.
  const attentionCount = overdueCount + (stale?.total_unassigned || 0) + (stale?.total_stale || 0);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerRow}>
          <BackButton />
          <View style={{ flex: 1 }}>
            <Text style={styles.headerTitle}>CRM</Text>
            <Text style={styles.headerSub}>Customer Relationship Manager</Text>
          </View>
          {/* Import buttons */}
          <TouchableOpacity style={styles.importBtn} onPress={() => handleImport('contacts')} data-testid="import-contacts-btn">
            <Ionicons name="cloud-upload-outline" size={16} color={Colors.primary} />
            <Text style={styles.importBtnText}>Import</Text>
          </TouchableOpacity>
        </View>
      </View>

      <View style={styles.tabBar}>
        {TABS.map(t => (
          <TouchableOpacity key={t.key} onPress={() => setTab(t.key)} style={[styles.tabItem, tab === t.key && styles.tabItemActive]} data-testid={`crm-tab-${t.key}`}>
            <View style={{ position: 'relative' }}>
              <Ionicons name={t.icon as any} size={18} color={tab === t.key ? Colors.primary : Colors.textSecondary} />
              {t.key === 'follow-ups' && attentionCount > 0 && (
                <View style={styles.tabBadge} testID="crm-attention-badge"><Text style={styles.tabBadgeText}>{attentionCount}</Text></View>
              )}
            </View>
            <Text style={[styles.tabLabel, tab === t.key && styles.tabLabelActive]}>{t.label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {tab === 'dashboard' && <DashboardView data={dashboard} followUps={followUps} idleAlerts={idleAlerts} leaderboard={leaderboard} onGoFollowUps={() => setTab('follow-ups')} />}

        {tab === 'leads' && (
          <View style={styles.section}>
            <View style={styles.sectionHeaderRow}>
              <Text style={styles.sectionTitle}>Leads Pipeline</Text>
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <TouchableOpacity style={styles.waBtn} onPress={openWhatsAppQuickAdd} testID="crm-wa-quickadd-btn">
                  <Ionicons name="logo-whatsapp" size={14} color="#fff" />
                  <Text style={styles.waBtnText}>From WhatsApp</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.importSmallBtn} onPress={() => handleImport('leads')} data-testid="import-leads-btn">
                  <Ionicons name="cloud-upload-outline" size={14} color={Colors.primary} />
                  <Text style={[styles.importBtnText, { fontSize: 11 }]}>Import</Text>
                </TouchableOpacity>
              </View>
            </View>
            {/* Own-pipeline toggle — split my leads at a glance */}
            <View style={styles.ownToggleRow}>
              {([
                { k: 'all', label: 'All', n: leads.length },
                { k: 'assigned', label: 'Assigned to me', n: myAssignedCount },
                { k: 'created', label: 'Created by me', n: myCreatedCount },
              ] as const).map(seg => (
                <TouchableOpacity
                  key={seg.k}
                  onPress={() => setOwnFilter(seg.k)}
                  style={[styles.ownSeg, ownFilter === seg.k && styles.ownSegActive]}
                  testID={`crm-own-filter-${seg.k}`}
                >
                  <Text style={[styles.ownSegText, ownFilter === seg.k && styles.ownSegTextActive]} numberOfLines={1}>
                    {seg.label} ({seg.n})
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
            {/* pt.129 — branch-wise filter (shown when leads span 2+ stores) */}
            {showBranchFilter && (
              <ScrollView horizontal showsScrollIndicator={false} style={{ marginBottom: 10 }}>
                <TouchableOpacity onPress={() => setBranchFilter('all')} style={[styles.pill, branchFilter === 'all' && styles.pillActive]} testID="crm-branch-filter-all">
                  <Text style={[styles.pillText, branchFilter === 'all' && styles.pillTextActive]}>All Stores ({ownScoped.length})</Text>
                </TouchableOpacity>
                {leadBranches.map((b: string) => {
                  const n = ownScoped.filter((l: any) => l.branch === b).length;
                  return (
                    <TouchableOpacity key={b} onPress={() => setBranchFilter(b)} style={[styles.pill, branchFilter === b && styles.pillActive]} testID={`crm-branch-filter-${b}`}>
                      <Text style={[styles.pillText, branchFilter === b && styles.pillTextActive]}>{b} ({n})</Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            )}
            <ScrollView horizontal showsScrollIndicator={false} style={{ marginBottom: 12 }}>
              <TouchableOpacity onPress={() => setStageFilter('all')} style={[styles.pill, stageFilter === 'all' && styles.pillActive]}>
                <Text style={[styles.pillText, stageFilter === 'all' && styles.pillTextActive]}>All ({branchScoped.length})</Text>
              </TouchableOpacity>
              {(config?.lead_stages || []).map((s: string) => {
                const count = branchScoped.filter(l => l.stage === s).length;
                return (
                  <TouchableOpacity key={s} onPress={() => setStageFilter(s)} style={[styles.pill, stageFilter === s && { ...styles.pillActive, backgroundColor: STAGE_COLORS[s] }]}>
                    <Text style={[styles.pillText, stageFilter === s && styles.pillTextActive]}>{s.charAt(0).toUpperCase() + s.slice(1)} ({count})</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
            {filteredLeads.map(lead => (
              <LeadCard key={lead.lead_id} lead={lead} onStageChange={updateLeadStage} stages={config?.lead_stages || []}
                onSetFollowUp={(id: string) => { setFollowUpForm({ lead_id: id, date: '', note: '' }); setShowFollowUpModal(true); }} onAssign={openAssign} />
            ))}
            {filteredLeads.length === 0 && <Text style={styles.emptyText}>No leads found</Text>}
            <TouchableOpacity style={styles.fab} onPress={openLeadModal} data-testid="crm-add-lead">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>
          </View>
        )}

        {tab === 'contacts' && (
          <View style={styles.section}>
            {contacts.map(c => (
              <TouchableOpacity key={c.contact_id} style={styles.contactCard} onPress={() => openContactDetail(c.contact_id)} data-testid={`contact-${c.contact_id}`}>
                <View style={styles.contactAvatar}><Ionicons name="person" size={20} color={Colors.primary} /></View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.contactName}>{c.name}</Text>
                  {c.phone ? <Text style={styles.contactMeta}>{c.phone}</Text> : null}
                  {c.email ? <Text style={styles.contactMeta}>{c.email}</Text> : null}
                  {c.branch ? <Text style={styles.contactBranch}>{c.branch} | {c.category}</Text> : null}
                </View>
                <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
              </TouchableOpacity>
            ))}
            {contacts.length === 0 && <Text style={styles.emptyText}>No contacts yet</Text>}
            <TouchableOpacity style={styles.fab} onPress={() => setShowContactModal(true)} data-testid="crm-add-contact">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>
          </View>
        )}

        {tab === 'follow-ups' && <FollowUpsView data={followUps} stale={stale} staleDays={staleDays} onChangeStaleDays={changeStaleDays} onSetFollowUp={(id: string) => { setFollowUpForm({ lead_id: id, date: '', time: '', note: '' }); setShowFollowUpModal(true); }} onStageChange={updateLeadStage} stages={config?.lead_stages || []} onAssign={openAssign} />}

        <View style={{ height: 80 }} />
      </ScrollView>

      {/* Contact Detail Modal */}
      <ContactDetailModal detail={contactDetail} onClose={() => setContactDetail(null)} />

      {/* pt.130 — WhatsApp Quick-Add: paste an enquiry (or skip) → pre-filled lead */}
      <Modal visible={showWaModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}><Ionicons name="logo-whatsapp" size={18} color="#25D366" /> New Lead from WhatsApp</Text>
              <TouchableOpacity onPress={() => setShowWaModal(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={styles.formLabel}>Paste the WhatsApp message</Text>
            <TextInput
              style={[styles.formInput, { height: 110, textAlignVertical: 'top' }]}
              value={waText}
              onChangeText={setWaText}
              multiline
              placeholder={"e.g. Hi, I'm looking for a 22K gold bangle set. My number is +971 50 123 4567"}
              testID="crm-wa-text"
            />
            <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 12 }}>We'll auto-fill the phone number and requirement — just add the customer's name.</Text>
            <TouchableOpacity style={styles.submitBtn} onPress={startLeadFromWhatsApp} testID="crm-wa-continue">
              <Text style={styles.submitBtnText}>Continue</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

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
              <CrmPhoneInput label="Contact Phone" value={leadForm.contact_phone} onChange={v => setLeadForm({ ...leadForm, contact_phone: v })} />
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
              <Text style={styles.formLabel}>Store *</Text>
              <View style={styles.chipRow}>
                {branches.map((b: any) => (
                  <TouchableOpacity key={b.branch_id} onPress={() => selectLeadBranch(b.branch_id)} style={[styles.chip, leadForm.branch === b.branch_id && styles.chipActive]} testID={`lead-branch-${b.branch_id}`}>
                    <Text style={[styles.chipText, leadForm.branch === b.branch_id && { color: '#fff' }]}>{b.name}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.formLabel}>Assign To (follow-up owner)</Text>
              {leadStaffLoading ? (
                <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>Loading staff…</Text>
              ) : leadStaff.length === 0 ? (
                <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>No assignable staff for this store</Text>
              ) : (
                <View style={styles.chipRow}>
                  {leadStaff.map((s: any) => (
                    <TouchableOpacity key={s.employee_id} onPress={() => selectLeadAssignee(s)} style={[styles.chip, leadForm.assigned_to === s.employee_id && styles.chipActive]} testID={`lead-assignee-${s.employee_id}`}>
                      <Text style={[styles.chipText, leadForm.assigned_to === s.employee_id && { color: '#fff' }]}>{s.name}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              )}
              <Text style={styles.formLabel}>Product Interest</Text>
              <TextInput style={styles.formInput} value={leadForm.product_interest} onChangeText={v => setLeadForm({ ...leadForm, product_interest: v })} placeholder="e.g. 22K Gold, Diamond" />
              <Text style={styles.formLabel}>Estimated Value (AED)</Text>
              <TextInput style={styles.formInput} value={leadForm.estimated_value} onChangeText={v => setLeadForm({ ...leadForm, estimated_value: v })} keyboardType="numeric" />
              <CrmDatePicker label="Next Follow-up Date" value={leadForm.next_follow_up} onChange={v => setLeadForm({ ...leadForm, next_follow_up: v })} />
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
            <CrmPhoneInput label="Phone" value={contactForm.phone} onChange={v => setContactForm({ ...contactForm, phone: v })} />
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

      {/* Set Follow-up Modal */}
      <Modal visible={showFollowUpModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: 520 }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Set Follow-up</Text>
              <TouchableOpacity onPress={() => setShowFollowUpModal(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <ScrollView style={{ maxHeight: 400 }} nestedScrollEnabled>
              <CrmDatePicker label="Date *" value={followUpForm.date} onChange={v => setFollowUpForm({ ...followUpForm, date: v })} />
              <CrmTimePicker label="Reminder Time" value={followUpForm.time} onChange={v => setFollowUpForm({ ...followUpForm, time: v })} />
              <Text style={styles.formLabel}>Note</Text>
              <TextInput style={[styles.formInput, { height: 50 }]} value={followUpForm.note} onChangeText={v => setFollowUpForm({ ...followUpForm, note: v })} placeholder="Reminder note..." multiline />
            </ScrollView>
            <TouchableOpacity style={styles.submitBtn} onPress={setFollowUp} data-testid="submit-followup">
              <Text style={styles.submitBtnText}>Set Reminder</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Assign Owner Modal */}
      <Modal visible={!!assignTarget} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: 560 }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Assign Owner</Text>
              <TouchableOpacity onPress={() => setAssignTarget(null)} testID="crm-assign-close"><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            {assignTarget && (
              <Text style={styles.assignLeadTitle} numberOfLines={1}>{assignTarget.title}{assignTarget.branch ? ` · ${assignTarget.branch}` : ''}</Text>
            )}
            {user?.employee_id && (
              <TouchableOpacity style={styles.assignMeBtn} onPress={() => doAssign({ employee_id: user.employee_id, name: user.name || user.employee_id })} testID="crm-assign-to-me">
                <Ionicons name="person-circle-outline" size={18} color="#fff" />
                <Text style={styles.assignMeText}>Assign to me ({user.name || user.employee_id})</Text>
              </TouchableOpacity>
            )}
            <View style={styles.searchContainer}>
              <Ionicons name="search-outline" size={18} color={Colors.textSecondary} />
              <TextInput style={styles.searchInput} placeholder="Search staff by name or ID..." placeholderTextColor={Colors.textSecondary} value={assignSearch} onChangeText={setAssignSearch} testID="crm-assign-search" />
            </View>
            <ScrollView style={{ maxHeight: 320 }} nestedScrollEnabled>
              {assignLoading ? (
                <ActivityIndicator style={{ marginTop: 20 }} color={Colors.primary} />
              ) : (
                assignStaff
                  .filter((s: any) => {
                    const q = assignSearch.trim().toLowerCase();
                    if (!q) return true;
                    return (s.name || '').toLowerCase().includes(q) || (s.employee_id || '').toLowerCase().includes(q);
                  })
                  .map((s: any) => (
                    <TouchableOpacity key={s.employee_id} style={styles.assignStaffRow} onPress={() => doAssign(s)} testID={`crm-assign-staff-${s.employee_id}`}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.assignStaffName}>{s.name}</Text>
                        <Text style={styles.assignStaffMeta}>{s.employee_id}{s.branch_id ? ` · ${s.branch_id}` : ''}{s.designation ? ` · ${s.designation}` : ''}</Text>
                      </View>
                      <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
                    </TouchableOpacity>
                  ))
              )}
              {!assignLoading && assignStaff.length === 0 && (
                <Text style={styles.emptyText}>No staff available to assign.</Text>
              )}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

// ===== DASHBOARD =====
function DashboardView({ data, followUps, idleAlerts, leaderboard, onGoFollowUps }: { data: any; followUps: any; idleAlerts: any[]; leaderboard: any; onGoFollowUps: () => void }) {
  if (!data) return null;
  const overdueCount = followUps?.total_overdue || 0;
  const todayCount = followUps?.total_today || 0;
  const idle = idleAlerts || [];
  const stores = leaderboard?.stores || [];
  const people = leaderboard?.salespeople || [];
  return (
    <View style={styles.section}>
      <View style={styles.statsRow} data-testid="crm-dashboard-stats">
        <View style={[styles.statCard, { borderLeftColor: '#3B82F6' }]}><Text style={styles.statVal}>{data.total_leads}</Text><Text style={styles.statLabel}>Total Leads</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#F59E0B' }]}><Text style={styles.statVal}>{data.open_leads}</Text><Text style={styles.statLabel}>Open</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#10B981' }]}><Text style={styles.statVal}>{data.won_leads}</Text><Text style={styles.statLabel}>Won</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#8B5CF6' }]}><Text style={styles.statVal}>{data.total_contacts}</Text><Text style={styles.statLabel}>Contacts</Text></View>
      </View>

      {/* pt.130 — Idle Leads alert: assigned leads untouched 3+ days */}
      {idle.length > 0 && (
        <View style={styles.idleAlertCard} testID="crm-idle-alert">
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Ionicons name="warning" size={20} color="#DC2626" />
            <Text style={styles.idleAlertTitle}>{idle.length} lead{idle.length > 1 ? 's' : ''} need follow-up</Text>
          </View>
          <Text style={styles.idleAlertSub}>Assigned but untouched for 3+ days — nudge the owner before it slips.</Text>
          {idle.slice(0, 5).map((l: any) => (
            <View key={l.lead_id} style={styles.idleRow} testID={`crm-idle-row-${l.lead_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={styles.idleName} numberOfLines={1}>{l.title || l.contact_name}</Text>
                <Text style={styles.idleMeta} numberOfLines={1}>{(l.assigned_to_name || 'Unassigned')} · {l.branch || '—'}</Text>
              </View>
              <View style={styles.idleDaysBadge}><Text style={styles.idleDaysText}>{l.idle_days}d idle</Text></View>
            </View>
          ))}
          {idle.length > 5 && <Text style={styles.idleMore}>+{idle.length - 5} more</Text>}
        </View>
      )}

      {/* Follow-up Alert */}
      {(overdueCount > 0 || todayCount > 0) && (
        <TouchableOpacity style={styles.followUpAlert} onPress={onGoFollowUps} data-testid="followup-alert">
          <Ionicons name="alarm" size={22} color={overdueCount > 0 ? '#EF4444' : '#F59E0B'} />
          <View style={{ flex: 1 }}>
            <Text style={styles.followUpAlertTitle}>
              {overdueCount > 0 ? `${overdueCount} Overdue Follow-up${overdueCount > 1 ? 's' : ''}` : `${todayCount} Follow-up${todayCount > 1 ? 's' : ''} Today`}
            </Text>
            <Text style={styles.followUpAlertSub}>Tap to view reminders</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
        </TouchableOpacity>
      )}

      {/* pt.130 — Store & Salesperson Leaderboard (Won this month) */}
      <View style={styles.lbHeaderRow}>
        <Ionicons name="trophy" size={18} color="#D4AF37" />
        <Text style={styles.sectionTitle}>Leaderboard · {leaderboard?.month || 'This month'}</Text>
      </View>
      {stores.length === 0 ? (
        <Text style={styles.emptyText}>No leads won yet this month.</Text>
      ) : (
        <>
          <Text style={styles.lbGroupLabel}>Top Stores</Text>
          {stores.map((s: any, i: number) => (
            <View key={s.branch} style={styles.lbRow} testID={`crm-lb-store-${s.branch}`}>
              <Text style={styles.lbRank}>{i + 1}</Text>
              <Text style={styles.lbName} numberOfLines={1}>{s.branch}</Text>
              <Text style={styles.lbCount}>{s.won_count} won</Text>
              <Text style={styles.lbValue}>AED {Math.round(s.won_value).toLocaleString()}</Text>
            </View>
          ))}
          <Text style={[styles.lbGroupLabel, { marginTop: 12 }]}>Top Salespeople</Text>
          {people.map((p: any, i: number) => (
            <View key={p.employee_id} style={styles.lbRow} testID={`crm-lb-person-${p.employee_id}`}>
              <Text style={styles.lbRank}>{i + 1}</Text>
              <View style={{ flex: 1 }}>
                <Text style={styles.lbName} numberOfLines={1}>{p.name}</Text>
                <Text style={styles.idleMeta}>{p.branch}</Text>
              </View>
              <Text style={styles.lbCount}>{p.won_count} won</Text>
              <Text style={styles.lbValue}>AED {Math.round(p.won_value).toLocaleString()}</Text>
            </View>
          ))}
        </>
      )}

      {data.won_value > 0 && (
        <View style={styles.wonValueCard}>
          <Ionicons name="trophy" size={24} color="#D4AF37" />
          <View><Text style={styles.wonValueLabel}>Won Pipeline Value</Text><Text style={styles.wonValueNum}>AED {data.won_value.toLocaleString()}</Text></View>
        </View>
      )}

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

      {Object.keys(data.sources || {}).length > 0 && (
        <><Text style={[styles.sectionTitle, { marginTop: 16 }]}>Lead Sources</Text>
        {Object.entries(data.sources || {}).map(([source, count]: [string, any]) => (
          <View key={source} style={styles.sourceRow}><Text style={styles.sourceName}>{source}</Text><Text style={styles.sourceCount}>{count}</Text></View>
        ))}</>
      )}
    </View>
  );
}

// ===== FOLLOW-UPS VIEW =====
function FollowUpsView({ data, stale, staleDays, onChangeStaleDays, onSetFollowUp, onStageChange, stages, onAssign }: { data: any; stale: any; staleDays: number; onChangeStaleDays: (d: number) => void; onSetFollowUp: (id: string) => void; onStageChange: (id: string, stage: string) => void; stages: string[]; onAssign: (lead: any) => void }) {
  if (!data) return <View style={styles.section}><Text style={styles.emptyText}>Loading...</Text></View>;
  const sections = [
    { key: 'overdue', title: 'Overdue', color: '#EF4444', icon: 'alert-circle', items: data.overdue || [] },
    { key: 'today', title: 'Today', color: '#F59E0B', icon: 'today', items: data.today || [] },
    { key: 'upcoming', title: 'This Week', color: '#3B82F6', icon: 'time', items: data.upcoming || [] },
  ];
  const unassigned = stale?.unassigned || [];
  const staleItems = stale?.stale || [];

  return (
    <View style={styles.section}>
      {/* Stale window control (always visible) */}
      <View style={styles.staleDaysRow}>
        <Ionicons name="options-outline" size={14} color={Colors.textSecondary} />
        <Text style={styles.staleDaysLabel}>Flag stale after</Text>
        {[7, 14, 30].map(d => (
          <TouchableOpacity
            key={d}
            onPress={() => onChangeStaleDays(d)}
            style={[styles.staleDayChip, staleDays === d && styles.staleDayChipActive]}
            testID={`crm-stale-days-${d}`}
          >
            <Text style={[styles.staleDayChipText, staleDays === d && styles.staleDayChipTextActive]}>{d}d</Text>
          </TouchableOpacity>
        ))}
      </View>

      {(unassigned.length > 0 || staleItems.length > 0) && (
        <View style={styles.attentionCard} testID="crm-needs-attention">
          <View style={styles.followUpSectionHeader}>
            <Ionicons name="warning-outline" size={16} color="#B45309" />
            <Text style={[styles.followUpSectionTitle, { color: '#B45309' }]}>Needs Attention</Text>
          </View>
          <Text style={styles.attentionHint}>Nothing scheduled — assign an owner or set a follow-up so these don't slip through.</Text>
          {unassigned.length > 0 && (
            <>
              <Text style={styles.attentionSub} testID="crm-stale-unassigned-count">Unassigned ({unassigned.length})</Text>
              {unassigned.map((lead: any) => (
                <LeadCard key={lead.lead_id} lead={lead} onStageChange={onStageChange} stages={stages} onSetFollowUp={onSetFollowUp} onAssign={onAssign} />
              ))}
            </>
          )}
          {staleItems.length > 0 && (
            <>
              <Text style={styles.attentionSub} testID="crm-stale-count">No follow-up in {staleDays}+ days ({staleItems.length})</Text>
              {staleItems.map((lead: any) => (
                <LeadCard key={lead.lead_id} lead={lead} onStageChange={onStageChange} stages={stages} onSetFollowUp={onSetFollowUp} onAssign={onAssign} />
              ))}
            </>
          )}
        </View>
      )}
      <Text style={styles.sectionTitle}>Follow-up Reminders</Text>
      {sections.map(sec => (
        <View key={sec.key}>
          {sec.items.length > 0 && (
            <>
              <View style={styles.followUpSectionHeader}>
                <Ionicons name={sec.icon as any} size={16} color={sec.color} />
                <Text style={[styles.followUpSectionTitle, { color: sec.color }]}>{sec.title} ({sec.items.length})</Text>
              </View>
              {sec.items.map((lead: any) => (
                <LeadCard key={lead.lead_id} lead={lead} onStageChange={onStageChange} stages={stages} onSetFollowUp={onSetFollowUp} showFollowUpDate />
              ))}
            </>
          )}
        </View>
      ))}
      {data.total_overdue === 0 && data.total_today === 0 && data.total_upcoming === 0 && (
        <Text style={styles.emptyText}>No pending follow-ups. Set reminders on leads to track them here.</Text>
      )}
    </View>
  );
}

// ===== CONTACT DETAIL MODAL =====
function ContactDetailModal({ detail, onClose }: { detail: any; onClose: () => void }) {
  if (!detail) return null;
  const c = detail.contact || {};
  const ps = detail.purchase_summary || {};
  return (
    <Modal visible={!!detail} transparent animationType="slide">
      <View style={styles.modalOverlay}>
        <View style={[styles.modalContent, { maxHeight: '85%' }]}>
          <View style={styles.modalHeader}>
            <Text style={styles.modalTitle}>{c.name}</Text>
            <TouchableOpacity onPress={onClose}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <ScrollView>
            {/* Contact Info */}
            <View style={styles.detailSection}>
              {c.phone ? <Text style={styles.detailRow}><Ionicons name="call-outline" size={14} /> {c.phone}</Text> : null}
              {c.email ? <Text style={styles.detailRow}><Ionicons name="mail-outline" size={14} /> {c.email}</Text> : null}
              <Text style={styles.detailRow}>{c.category} | {c.branch || '-'}</Text>
            </View>

            {/* Purchase Summary */}
            <Text style={[styles.sectionTitle, { marginTop: 12 }]}>Purchase History</Text>
            {ps.total_purchases > 0 ? (
              <>
                <View style={styles.purchaseSummary} data-testid="purchase-summary">
                  <View style={styles.purchaseStat}><Text style={styles.purchaseStatVal}>{ps.total_purchases}</Text><Text style={styles.purchaseStatLabel}>Purchases</Text></View>
                  <View style={styles.purchaseStat}><Text style={[styles.purchaseStatVal, { color: '#10B981' }]}>AED {ps.total_value?.toLocaleString()}</Text><Text style={styles.purchaseStatLabel}>Total Value</Text></View>
                </View>
                {ps.branches?.length > 0 && <Text style={styles.purchaseMeta}>Branches: {ps.branches.join(', ')}</Text>}
                {Object.keys(ps.categories || {}).length > 0 && <Text style={styles.purchaseMeta}>Categories: {Object.entries(ps.categories).map(([k, v]) => `${k} (${v})`).join(', ')}</Text>}

                {/* Purchase list */}
                {(detail.purchase_history || []).slice(0, 15).map((p: any, i: number) => (
                  <View key={i} style={styles.purchaseRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.purchaseDate}>{fmtDateDMY(p.date)} | {p.branch}</Text>
                      <Text style={styles.purchaseInv}>Invoice: {p.invoice_no} | {p.items} item(s) | {p.gross_wt}gm</Text>
                    </View>
                    <Text style={styles.purchaseAmount}>AED {p.total_amount?.toLocaleString()}</Text>
                  </View>
                ))}
              </>
            ) : (
              <Text style={styles.emptyText}>No purchase history found</Text>
            )}

            {/* Linked Leads */}
            {detail.leads?.length > 0 && (
              <><Text style={[styles.sectionTitle, { marginTop: 12 }]}>Linked Leads ({detail.leads.length})</Text>
              {detail.leads.map((l: any) => (
                <View key={l.lead_id} style={styles.miniLead}>
                  <View style={[styles.stageDot, { backgroundColor: STAGE_COLORS[l.stage] || '#888' }]} />
                  <View style={{ flex: 1 }}><Text style={styles.miniLeadTitle}>{l.title}</Text><Text style={styles.miniLeadMeta}>{l.stage} | {l.source}</Text></View>
                  {l.estimated_value > 0 && <Text style={{ fontSize: 12, fontWeight: '700', color: '#10B981' }}>AED {l.estimated_value.toLocaleString()}</Text>}
                </View>
              ))}</>
            )}

            {/* Activities */}
            {detail.activities?.length > 0 && (
              <><Text style={[styles.sectionTitle, { marginTop: 12 }]}>Activities ({detail.activities.length})</Text>
              {detail.activities.slice(0, 10).map((a: any) => (
                <View key={a.activity_id} style={styles.activityRow}>
                  <Ionicons name={a.type === 'call' ? 'call' : a.type === 'meeting' ? 'people' : a.type === 'email' ? 'mail' : a.type === 'whatsapp' ? 'logo-whatsapp' : 'ellipse'} size={14} color={Colors.primary} />
                  <View style={{ flex: 1 }}><Text style={styles.activityTitle}>{a.title}</Text>{a.notes ? <Text style={styles.activityNote}>{a.notes}</Text> : null}</View>
                  <Text style={styles.activityDate}>{fmtDateDMY(a.created_at)}</Text>
                </View>
              ))}</>
            )}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

// ===== LEAD CARD =====
function LeadCard({ lead, onStageChange, stages, onSetFollowUp, showFollowUpDate, onAssign }: { lead: any; onStageChange: (id: string, stage: string) => void; stages: string[]; onSetFollowUp?: (id: string) => void; showFollowUpDate?: boolean; onAssign?: (lead: any) => void }) {
  const [expanded, setExpanded] = useState(false);
  const stageColor = STAGE_COLORS[lead.stage] || '#888';
  const priorityColor = PRIORITY_COLORS[lead.priority] || '#888';
  const ownerLabel = lead.assigned_to_name || lead.assigned_to || 'Unassigned';

  return (
    <View style={[styles.leadCard, { borderLeftColor: stageColor }]} data-testid={`lead-${lead.lead_id}`}>
      <TouchableOpacity onPress={() => setExpanded(!expanded)} activeOpacity={0.8}>
        <View style={styles.leadHeader}>
          <View style={{ flex: 1 }}>
            <Text style={styles.leadTitle}>{lead.title}</Text>
            <Text style={styles.leadContact}>{lead.contact_name} {lead.contact_phone ? `| ${lead.contact_phone}` : ''}</Text>
            {showFollowUpDate && lead.next_follow_up && (
              <Text style={[styles.leadFollowUp, lead.follow_up_status === 'overdue' && { color: '#EF4444' }]}>
                <Ionicons name="alarm-outline" size={12} /> {fmtDateDMY(lead.next_follow_up)}
              </Text>
            )}
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <View style={[styles.stageBadge, { backgroundColor: stageColor }]}><Text style={styles.stageBadgeText}>{lead.stage?.toUpperCase()}</Text></View>
            <View style={[styles.priorityBadge, { backgroundColor: priorityColor + '20', borderColor: priorityColor }]}><Text style={[styles.priorityBadgeText, { color: priorityColor }]}>{lead.priority?.toUpperCase()}</Text></View>
          </View>
        </View>
        {lead.estimated_value > 0 && <Text style={styles.leadValue}>AED {lead.estimated_value.toLocaleString()}</Text>}
        {lead.product_interest ? <Text style={styles.leadInterest}>{lead.product_interest}</Text> : null}
      </TouchableOpacity>

      {onAssign && (
        <View style={styles.assignRow}>
          <Text style={styles.assignOwner} numberOfLines={1}>
            <Ionicons name="person-outline" size={12} color={Colors.textSecondary} /> {ownerLabel}{lead.branch ? ` · ${lead.branch}` : ''}
          </Text>
          <TouchableOpacity style={styles.assignBtn} onPress={() => onAssign(lead)} testID={`crm-assign-btn-${lead.lead_id}`}>
            <Ionicons name="person-add-outline" size={13} color="#fff" />
            <Text style={styles.assignBtnText}>Assign owner</Text>
          </TouchableOpacity>
        </View>
      )}

      {expanded && (
        <View style={styles.leadExpanded}>
          <Text style={styles.leadExpandedLabel}>Source: {lead.source} | Branch: {lead.branch || '-'}</Text>
          {lead.next_follow_up && <Text style={styles.leadExpandedLabel}>Follow-up: {fmtDateDMY(lead.next_follow_up)}</Text>}
          {lead.notes ? <Text style={styles.leadExpandedLabel}>Notes: {lead.notes}</Text> : null}

          <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
            {onSetFollowUp && (
              <TouchableOpacity style={styles.actionChip} onPress={() => onSetFollowUp(lead.lead_id)} data-testid={`followup-btn-${lead.lead_id}`}>
                <Ionicons name="alarm-outline" size={14} color={Colors.primary} />
                <Text style={{ fontSize: 11, color: Colors.primary, fontWeight: '600' }}>Follow-up</Text>
              </TouchableOpacity>
            )}
          </View>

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

// ===== STYLES =====
const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { backgroundColor: Colors.cardBackground, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  backBtn: { width: 36, height: 36, borderRadius: 18, backgroundColor: Colors.background, alignItems: 'center', justifyContent: 'center' },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary },
  importBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8, borderWidth: 1, borderColor: Colors.primary },
  importSmallBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, borderWidth: 1, borderColor: Colors.primary },
  waBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, backgroundColor: '#25D366' },
  waBtnText: { color: '#fff', fontSize: 11, fontWeight: '700' },
  importBtnText: { fontSize: 12, color: Colors.primary, fontWeight: '600' },
  tabBar: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  tabItem: { flex: 1, alignItems: 'center', paddingVertical: 10, gap: 2, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabItemActive: { borderBottomColor: Colors.primary },
  tabLabel: { fontSize: 10, color: Colors.textSecondary },
  tabLabelActive: { color: Colors.primary, fontWeight: '700' },
  tabBadge: { position: 'absolute', top: -4, right: -8, backgroundColor: '#EF4444', borderRadius: 8, minWidth: 16, height: 16, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 3 },
  tabBadgeText: { color: '#fff', fontSize: 9, fontWeight: '700' },
  section: { padding: 16 },
  sectionHeaderRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },
  emptyText: { textAlign: 'center', color: Colors.textSecondary, fontSize: 13, paddingVertical: 20 },
  statsRow: { flexDirection: 'row', gap: 8, marginBottom: 16 },
  statCard: { flex: 1, backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, borderLeftWidth: 3, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  statVal: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  statLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },

  // Follow-up alert
  followUpAlert: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#FEF3C7', borderRadius: 12, padding: 14, marginBottom: 16, borderWidth: 1, borderColor: '#FDE68A' },
  followUpAlertTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  followUpAlertSub: { fontSize: 11, color: Colors.textSecondary },
  followUpSectionHeader: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 8, marginTop: 12 },
  followUpSectionTitle: { fontSize: 14, fontWeight: '700' },

  wonValueCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#FDF2F4', borderRadius: 12, padding: 16, marginBottom: 16, borderWidth: 1, borderColor: '#F0D4DB' },
  wonValueLabel: { fontSize: 12, color: Colors.textSecondary },
  wonValueNum: { fontSize: 20, fontWeight: '800', color: '#10B981' },
  pipelineRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 8 },
  stageDot: { width: 10, height: 10, borderRadius: 5 },
  pipelineStage: { flex: 1, fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  pipelineCount: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 30, textAlign: 'center' },
  pipelineValue: { fontSize: 12, color: Colors.textSecondary, minWidth: 80, textAlign: 'right' },
  sourceRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: Colors.border },
  sourceName: { fontSize: 13, color: Colors.textPrimary },
  sourceCount: { fontSize: 14, fontWeight: '700', color: Colors.primary },

  // Lead Card
  leadCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: Colors.border, borderLeftWidth: 4 },
  leadHeader: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  leadTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 2 },
  leadContact: { fontSize: 12, color: Colors.textSecondary },
  leadFollowUp: { fontSize: 11, color: '#F59E0B', fontWeight: '600', marginTop: 3 },
  leadValue: { fontSize: 13, fontWeight: '700', color: '#10B981', marginTop: 4 },
  leadInterest: { fontSize: 11, color: Colors.textSecondary, marginTop: 2, fontStyle: 'italic' },
  leadExpanded: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border },
  leadExpandedLabel: { fontSize: 12, color: Colors.textSecondary, marginBottom: 4 },
  stageBadge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, marginBottom: 4 },
  stageBadgeText: { color: '#fff', fontSize: 9, fontWeight: '700' },
  priorityBadge: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, borderWidth: 1 },
  priorityBadgeText: { fontSize: 9, fontWeight: '700' },
  actionChip: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 16, borderWidth: 1, borderColor: Colors.primary },

  // Contact Card
  contactCard: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  contactAvatar: { width: 40, height: 40, borderRadius: 20, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  contactName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  contactMeta: { fontSize: 12, color: Colors.textSecondary },
  contactBranch: { fontSize: 11, color: Colors.primary, marginTop: 2 },

  // Detail modal
  detailSection: { backgroundColor: Colors.background, borderRadius: 10, padding: 12, marginBottom: 12 },
  detailRow: { fontSize: 13, color: Colors.textSecondary, marginBottom: 4 },
  purchaseSummary: { flexDirection: 'row', gap: 12, marginBottom: 10 },
  purchaseStat: { flex: 1, backgroundColor: Colors.background, borderRadius: 10, padding: 12, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  purchaseStatVal: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  purchaseStatLabel: { fontSize: 10, color: Colors.textSecondary },
  purchaseMeta: { fontSize: 11, color: Colors.textSecondary, marginBottom: 4 },
  purchaseRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  purchaseDate: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  purchaseInv: { fontSize: 11, color: Colors.textSecondary },
  purchaseAmount: { fontSize: 13, fontWeight: '700', color: '#10B981' },
  miniLead: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: Colors.border },
  miniLeadTitle: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  miniLeadMeta: { fontSize: 11, color: Colors.textSecondary },
  activityRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: Colors.border },
  activityTitle: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  activityNote: { fontSize: 11, color: Colors.textSecondary },
  activityDate: { fontSize: 10, color: Colors.textSecondary },

  // Chips/Pills
  pill: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 20, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground, marginRight: 6 },
  pillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  pillText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  pillTextActive: { color: '#fff' },
  ownToggleRow: { flexDirection: 'row', backgroundColor: Colors.background, borderRadius: 10, padding: 3, marginBottom: 10, borderWidth: 1, borderColor: Colors.border },
  ownSeg: { flex: 1, paddingVertical: 7, paddingHorizontal: 4, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  ownSegActive: { backgroundColor: Colors.cardBackground, shadowColor: '#000', shadowOffset: { width: 0, height: 1 }, shadowOpacity: 0.08, shadowRadius: 2, elevation: 1 },
  ownSegText: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '600' },
  ownSegTextActive: { color: Colors.primary, fontWeight: '700' },
  attentionCard: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginBottom: 16 },
  attentionHint: { fontSize: 12, color: '#92400E', marginBottom: 8, marginTop: 2 },
  attentionSub: { fontSize: 12, fontWeight: '700', color: '#B45309', marginTop: 10, marginBottom: 4 },
  staleDaysRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 12 },
  staleDaysLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600', marginRight: 2 },
  staleDayChip: { paddingHorizontal: 12, paddingVertical: 5, borderRadius: 16, backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border },
  staleDayChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  staleDayChipText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '700' },
  staleDayChipTextActive: { color: '#fff' },
  assignRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: Colors.border, gap: 8 },
  assignOwner: { flex: 1, fontSize: 12, color: Colors.textSecondary },
  assignBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 18 },
  assignBtnText: { color: '#fff', fontSize: 12, fontWeight: '700' },
  assignLeadTitle: { fontSize: 13, color: Colors.textSecondary, marginBottom: 12 },
  assignMeBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.primary, paddingVertical: 12, borderRadius: 10, marginBottom: 12 },
  assignMeText: { color: '#fff', fontSize: 14, fontWeight: '700' },
  assignStaffRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: Colors.border },
  assignStaffName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  assignStaffMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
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
  idleAlertCard: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderRadius: 12, padding: 14, marginBottom: 12 },
  idleAlertTitle: { fontSize: 15, fontWeight: '800', color: '#B91C1C' },
  idleAlertSub: { fontSize: 12, color: '#7F1D1D', marginBottom: 8 },
  idleRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#FDE2E2' },
  idleName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  idleMeta: { fontSize: 11, color: '#94A3B8' },
  idleDaysBadge: { backgroundColor: '#DC2626', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  idleDaysText: { color: '#fff', fontSize: 11, fontWeight: '800' },
  idleMore: { fontSize: 12, color: '#B91C1C', fontWeight: '700', marginTop: 6 },
  lbHeaderRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8, marginBottom: 4 },
  lbGroupLabel: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', marginTop: 6, marginBottom: 4 },
  lbRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  lbRank: { width: 20, fontSize: 13, fontWeight: '800', color: '#D4AF37', textAlign: 'center' },
  lbName: { flex: 1, fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  lbCount: { fontSize: 12, fontWeight: '700', color: '#10B981', minWidth: 52, textAlign: 'right' },
  lbValue: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, minWidth: 92, textAlign: 'right' },
});
