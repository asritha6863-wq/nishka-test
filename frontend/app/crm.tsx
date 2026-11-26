import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, RefreshControl, Modal, Alert, Platform, Linking, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api, authedUrl } from '../services/api';

import { BackButton } from '../components/BackButton';
import { DownloadOnly } from '../components/DownloadOnly';

type TabKey = 'dashboard' | 'leads' | 'contacts' | 'occasions' | 'follow-ups';
const TABS: { key: TabKey; label: string; icon: string }[] = [
  { key: 'dashboard', label: 'Dashboard', icon: 'pulse-outline' },
  { key: 'leads', label: 'Leads', icon: 'funnel-outline' },
  { key: 'contacts', label: 'Contacts', icon: 'people-outline' },
  { key: 'occasions', label: 'Occasions', icon: 'gift-outline' },
  { key: 'follow-ups', label: 'Follow-ups', icon: 'alarm-outline' },
];

const STAGE_COLORS: Record<string, string> = {
  mql: '#6366F1', sql: '#3B82F6', hot: '#EF4444',
  cold: '#0EA5E9', converted: '#10B981', lost: '#94A3B8',
};
const STAGE_LABELS: Record<string, string> = { mql: 'MQL', sql: 'SQL', hot: 'Hot', cold: 'Cold', converted: 'Converted', lost: 'Lost' };
const STAGE_FULL: Record<string, string> = { mql: 'Marketing Qualified Lead', sql: 'Sales Qualified Lead', hot: 'Hot', cold: 'Cold', converted: 'Converted', lost: 'Lost' };
const STORE_STAGE_LABELS: Record<string, string> = { designs_sent: 'Designs Sent', visit_scheduled: 'Visit Scheduled', pricing: 'Pricing', closing: 'Closing' };
const STORE_STAGE_ORDER = ['designs_sent', 'visit_scheduled', 'pricing', 'closing'];
const stageLabel = (s: string) => STAGE_LABELS[s] || (s ? s.charAt(0).toUpperCase() + s.slice(1) : '-');
const isTerminalStage = (s: string) => s === 'converted' || s === 'lost';
let _scoreCutoffs = { hot: 70, warm: 40 };
const scoreColor = (v: number) => (v >= _scoreCutoffs.hot ? '#10B981' : v >= _scoreCutoffs.warm ? '#F59E0B' : '#EF4444');
const attUrl = (u: string) => { if (!u) return ''; if (u.startsWith('http')) return u; const b = (api.defaults?.baseURL || '').replace(/\/api\/?$/, ''); return `${b}${u}`; };
const EMPTY_QUAL = { jewelry_type: [] as string[], product_category: [] as string[], occasion: '', budget_range: '', purchase_timeline: '', customer_type: '', preferred_metal: '', preferred_contact_method: '', preferred_contact_time: '', preferred_language: '', has_investment_plan: '', wants_us_to_send_designs: '', has_existing_jewellery: '', design_preference: '', special_notes: '' };
const PRIORITY_COLORS: Record<string, string> = { hot: '#EF4444', warm: '#F59E0B', cold: '#3B82F6' };

// Validation helpers
const isNameValid = (n: string) => /^[A-Za-z\s\.\,\-\']+$/.test(n);

// pt.131 — WhatsApp click-to-chat link (UAE-aware) + open helper
const waLink = (phone?: string) => {
  let d = (phone || '').replace(/\D/g, '');
  if (!d) return '';
  if (d.startsWith('00')) d = d.slice(2);
  if (d.length === 10 && d.startsWith('0')) d = '971' + d.slice(1);
  else if (d.length === 9 && d.startsWith('5')) d = '971' + d;
  if (d.length < 8) return '';
  return 'https://wa.me/' + d;
};
const openWhatsApp = (phone?: string, text?: string) => { const l = waLink(phone); if (l) Linking.openURL(l + (text ? '?text=' + encodeURIComponent(text) : '')); };
// Cross-platform confirm/alert (RN Alert.alert is a no-op on react-native-web)
const uiConfirm = (title: string, message: string, onConfirm: () => void, onCancel?: () => void) => {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined') {
      if (window.confirm(message ? `${title}\n\n${message}` : title)) onConfirm();
      else if (onCancel) onCancel();
    }
  } else {
    Alert.alert(title, message, [{ text: 'Cancel', style: 'cancel', onPress: onCancel }, { text: 'OK', onPress: onConfirm }]);
  }
};
const uiAlert = (title: string, message?: string) => {
  if (Platform.OS === 'web') { if (typeof window !== 'undefined') window.alert(message ? `${title}\n\n${message}` : title); }
  else Alert.alert(title, message || '');
};
// Days a lead has been open (since created)
const leadAgeDays = (l: any) => {
  const c = l?.created_at || l?.updated_at;
  if (!c) return 0;
  const t = new Date(c).getTime();
  return isNaN(t) ? 0 : Math.max(0, Math.floor((Date.now() - t) / 86400000));
};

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
          testID={`crm-phone-code-${label.toLowerCase().replace(/\s/g, '-')}`}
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
        testID={`crm-date-${label.toLowerCase().replace(/[\s\/()]/g, '-')}`}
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
        testID={`crm-time-${label.toLowerCase().replace(/[\s\/()]/g, '-')}`}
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

// ===== QUALIFICATION FORM (create-lead jewelry qualification) =====
function QualForm({ config, value, onChange }: { config: any; value: any; onChange: (q: any) => void }) {
  const opts = config?.options || {};
  const toggleMulti = (field: string, v: string) => {
    const arr = Array.isArray(value[field]) ? [...value[field]] : [];
    const i = arr.indexOf(v); if (i >= 0) arr.splice(i, 1); else arr.push(v);
    onChange({ ...value, [field]: arr });
  };
  const setOne = (field: string, v: string) => onChange({ ...value, [field]: value[field] === v ? '' : v });
  const rowMulti = (field: string, label: string) => (
    <View key={field}>
      <Text style={styles.formLabel}>{label}</Text>
      <View style={styles.chipRow}>
        {(opts[field] || []).map((o: string) => {
          const on = (value[field] || []).indexOf(o) >= 0;
          return (<TouchableOpacity key={o} onPress={() => toggleMulti(field, o)} style={[styles.chip, on && styles.chipActive]}><Text style={[styles.chipText, on && { color: '#fff' }]}>{o}</Text></TouchableOpacity>);
        })}
      </View>
    </View>
  );
  const rowOne = (field: string, label: string) => (
    <View key={field}>
      <Text style={styles.formLabel}>{label}</Text>
      <View style={styles.chipRow}>
        {(opts[field] || []).map((o: string) => {
          const on = value[field] === o;
          return (<TouchableOpacity key={o} onPress={() => setOne(field, o)} style={[styles.chip, on && styles.chipActive]}><Text style={[styles.chipText, on && { color: '#fff' }]}>{o}</Text></TouchableOpacity>);
        })}
      </View>
    </View>
  );
  return (
    <View style={styles.qualBox}>
      <Text style={styles.qualHeader}>Jewelry Qualification</Text>
      {rowMulti('jewelry_type', 'Jewelry Type')}
      {rowMulti('product_category', 'Product Category')}
      {rowOne('budget_range', 'Budget Range')}
      {rowOne('purchase_timeline', 'Purchase Timeline')}
      {rowOne('customer_type', 'Customer Type')}
      {rowOne('occasion', 'Occasion')}
      {rowOne('preferred_metal', 'Preferred Metal')}
      {rowOne('preferred_contact_time', 'Preferred Time to Contact')}
      {rowOne('preferred_contact_method', 'Preferred Contact Method')}
      {rowOne('preferred_language', 'Language')}
      {rowOne('has_investment_plan', 'Investment Plan?')}
      {rowOne('wants_us_to_send_designs', 'Wants Us to Send Designs?')}
      <Text style={styles.formLabel}>Special Notes</Text>
      <TextInput style={[styles.formInput, { height: 50 }]} value={value.special_notes} onChangeText={(v) => onChange({ ...value, special_notes: v })} multiline placeholder="Any specific requirement…" />
    </View>
  );
}

export default function CRMPage() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [tab, setTab] = useState<TabKey>('dashboard');
  const [crmAccess, setCrmAccess] = useState<'full' | 'wishing'>('full');
  // pt.396 — store head: view-only, FILTERED Contacts + Occasions only (mirrors the portal)
  const [storeHead, setStoreHead] = useState(false);
  const [storeBranches, setStoreBranches] = useState<string[]>([]);
  const [contactsFilterRequired, setContactsFilterRequired] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboard, setDashboard] = useState<any>(null);
  const [leads, setLeads] = useState<any[]>([]);
  const [contacts, setContacts] = useState<any[]>([]);
  const [config, setConfig] = useState<any>(null);
  const [followUps, setFollowUps] = useState<any>(null);
  const [stale, setStale] = useState<any>(null);
  const [storeIdle, setStoreIdle] = useState<any[]>([]);
  const [occasions, setOccasions] = useState<any>(null);
  const [missed, setMissed] = useState<any>(null);
  const [wisherLb, setWisherLb] = useState<any>(null);
  const [nudge, setNudge] = useState<any>(null);
  const [callOutcome, setCallOutcome] = useState<{ contactId: string; otype: string; name: string } | null>(null);
  const [occNeedsOnly, setOccNeedsOnly] = useState(false);
  const [occVipOnly, setOccVipOnly] = useState(false);
  const [showBulkWish, setShowBulkWish] = useState(false);
  const [bulkStore, setBulkStore] = useState('');
  const [bulkIdx, setBulkIdx] = useState(0);
  // Customer import (branch-wise, dedup) modal fields
  const [importBranch, setImportBranch] = useState('');
  const [importMonth, setImportMonth] = useState('');
  const [importBusy, setImportBusy] = useState(false);
  const [importResult, setImportResult] = useState('');
  const [importReport, setImportReport] = useState<any[]>([]);
  // Contacts server-side search + paging
  const CONTACT_PAGE = 50;
  const [contactsTotal, setContactsTotal] = useState(0);
  const [contactSearch, setContactSearch] = useState('');
  const [contactOccasion, setContactOccasion] = useState('');
  const [contactSegment, setContactSegment] = useState('');
  const [contactSort, setContactSort] = useState('recent');
  const [contactSkip, setContactSkip] = useState(0);
  const contactSearchTimer = React.useRef<any>(null);
  // Bulk-clear customers (managers/admins)
  const [showClearModal, setShowClearModal] = useState(false);
  const [clearMode, setClearMode] = useState<'branch' | 'all'>('branch');
  const [clearBranch, setClearBranch] = useState('');
  const [clearConfirm, setClearConfirm] = useState('');
  const [clearBusy, setClearBusy] = useState(false);
  const [clearResult, setClearResult] = useState('');
  const [staleDays, setStaleDays] = useState(14);
  const [showLeadModal, setShowLeadModal] = useState(false);
  const [showContactModal, setShowContactModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState<'leads' | 'contacts' | null>(null);
  const [contactDetail, setContactDetail] = useState<any>(null);
  const [leadForm, setLeadForm] = useState({ title: '', contact_name: '', contact_phone: '', whatsapp_number: '', stage: 'mql', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '', next_follow_up: '', branch: '', assigned_to: '', assigned_to_name: '' });
  const [qualForm, setQualForm] = useState<any>({ ...EMPTY_QUAL });
  const [detailLead, setDetailLead] = useState<any>(null);
  const [transferBranch, setTransferBranch] = useState('');
  const [transferAssignee, setTransferAssignee] = useState<any>(null);
  const [detailLinkText, setDetailLinkText] = useState('');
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
  const [lbPeriod, setLbPeriod] = useState<'month' | 'quarter'>('month');
  const [lbOffset, setLbOffset] = useState(0);
  const [showWaModal, setShowWaModal] = useState(false);
  const [waText, setWaText] = useState('');

  // pt.139 — VIP leaderboard + spend milestones + VIP outreach + unmatched cleanup
  const [milestones, setMilestones] = useState<any>(null);
  const [vipLb, setVipLb] = useState<any>(null);
  const [vipLbMonth, setVipLbMonth] = useState<string>('');
  const [offerModal, setOfferModal] = useState(false);
  const [offerQueue, setOfferQueue] = useState<any[]>([]);
  const [offerIdx, setOfferIdx] = useState(0);
  const [offerText, setOfferText] = useState('');
  const [unmatchedModal, setUnmatchedModal] = useState(false);
  const [unmatched, setUnmatched] = useState<any[]>([]);
  const [unmatchedSkip, setUnmatchedSkip] = useState(0);
  const [unmatchedTotal, setUnmatchedTotal] = useState(0);
  const [unmatchedLoading, setUnmatchedLoading] = useState(false);
  // pt.140 — tier alerts, campaign log, auto-match, milestone follow-up
  const [tierChanges, setTierChanges] = useState<any>(null);
  const [followupsDue, setFollowupsDue] = useState<any>(null);
  const [offerCampaign, setOfferCampaign] = useState<any>(null);
  const [offerTab, setOfferTab] = useState<'send' | 'log' | 'analytics'>('send');
  const [offerAnalytics, setOfferAnalytics] = useState<any>(null);
  const [autoLinkPct, setAutoLinkPct] = useState(90);
  const [autoLinking, setAutoLinking] = useState(false);
  const [followupModal, setFollowupModal] = useState<{ id: string; name: string } | null>(null);
  const [followupNote, setFollowupNote] = useState('');
  const [followupDate, setFollowupDate] = useState('');

  const load = useCallback(async () => {
    const eid = user?.employee_id || '';
    const q = eid ? `employee_id=${encodeURIComponent(eid)}` : '';
    try {
      // pt.149 — resolve CRM access level first (full vs wishing-only) to gate tabs.
      let accessLevel: 'full' | 'wishing' = 'full';
      let isStoreHead = false;
      try {
        const accRes = await api.get(`/crm/access${q ? '?' + q : ''}`);
        accessLevel = accRes.data?.wishing_only ? 'wishing' : 'full';
        isStoreHead = !!accRes.data?.store_head;
        setStoreBranches(accRes.data?.store_branches || []);
      } catch { accessLevel = 'full'; }
      setCrmAccess(accessLevel);
      setStoreHead(isStoreHead);
      if (accessLevel === 'wishing') setTab('occasions');
      else if (isStoreHead) setTab(t => (t === 'occasions' ? t : 'contacts'));

      const [configRes, occRes] = await Promise.all([
        api.get('/crm/config'),
        api.get(`/crm/occasions?days=7${q ? '&' + q : ''}`),
      ]);
      setConfig(configRes.data);
      if (configRes.data?.score_cutoffs) _scoreCutoffs = configRes.data.score_cutoffs;
      setOccasions(occRes.data);
      try { const mRes = await api.get(`/crm/occasions/missed?days=3${q ? '&' + q : ''}`); setMissed(mRes.data); } catch { setMissed(null); }
      try { const wlRes = await api.get(`/crm/wisher-leaderboard${q ? '?' + q : ''}`); setWisherLb(wlRes.data); } catch { setWisherLb(null); }
      try { const nRes = await api.get(`/crm/wisher-nudge${q ? '?' + q : ''}`); setNudge(nRes.data); } catch { setNudge(null); }

      // Wishing-only executives get ONLY the Occasions view — skip the
      // dashboard / leads / contacts directory fetches entirely (also avoids the
      // 403 the directory endpoint now returns for them).
      if (accessLevel !== 'full') { setLoading(false); setRefreshing(false); return; }

      if (isStoreHead) {
        // store heads: Contacts (filter-first) + Occasions only — no dashboard / leads fetches
        const [contactsRes, brRes] = await Promise.all([
          api.get(`/crm/contacts?limit=${CONTACT_PAGE}&skip=0${q ? '&' + q : ''}`),
          api.get('/branches'),
        ]);
        setContacts(contactsRes.data.contacts || []);
        setContactsTotal(contactsRes.data.total || 0);
        setContactsFilterRequired(!!contactsRes.data.filter_required);
        setContactSkip(0);
        setBranches(Array.isArray(brRes.data) ? brRes.data : []);
        setLoading(false); setRefreshing(false);
        return;
      }

      const [dashRes, fuRes, staleRes] = await Promise.all([
        api.get(`/crm/dashboard${q ? '?' + q : ''}`),
        api.get(`/crm/follow-ups${q ? '?' + q : ''}`),
        api.get(`/crm/stale-leads?days=${staleDays}${q ? '&' + q : ''}`),
      ]);
      setDashboard(dashRes.data);
      setFollowUps(fuRes.data);
      setStale(staleRes.data);

      const [leadsRes, contactsRes, brRes] = await Promise.all([
        api.get(`/crm/leads?limit=200${q ? '&' + q : ''}`),
        api.get(`/crm/contacts?limit=${CONTACT_PAGE}&skip=0${q ? '&' + q : ''}`),
        api.get('/branches'),
      ]);
      setLeads(leadsRes.data.leads || []);
      setContacts(contactsRes.data.contacts || []);
      setContactsTotal(contactsRes.data.total || 0);
      setContactSkip(0);
      setBranches(Array.isArray(brRes.data) ? brRes.data : []);

      // pt.130 — idle-lead alerts (untouched 3+ days); pt.132 — store-idle nudge
      try {
        const [alertRes, idleRes] = await Promise.all([
          api.get(`/crm/stale-leads?days=3${q ? '&' + q : ''}`),
          api.get(`/crm/store-idle${q ? '?' + q : ''}`),
        ]);
        setIdleAlerts(alertRes.data?.stale || []);
        setStoreIdle(idleRes.data?.leads || []);
      } catch { setIdleAlerts([]); setStoreIdle([]); }
      try {
        const [msRes, vlbRes] = await Promise.all([
          api.get(`/crm/milestones${q ? '?' + q : ''}`),
          api.get(`/crm/vip-leaderboard${q ? '?' + q : ''}`),
        ]);
        setMilestones(msRes.data);
        setVipLb(vlbRes.data);
      } catch { setMilestones(null); setVipLb(null); }
      try { const tc = await api.get(`/crm/tier-changes${q ? '?' + q : ''}`); setTierChanges(tc.data); } catch { setTierChanges(null); }
      try { const fd = await api.get(`/crm/followups-due${q ? '?' + q : ''}`); setFollowupsDue(fd.data); } catch { setFollowupsDue(null); }
    } catch { /* silent */ }
    setLoading(false);
    setRefreshing(false);
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);
  // pt.131 — leaderboard month/quarter switch (loads independently of the main list)
  const loadLeaderboard = useCallback(async () => {
    try {
      const res = await api.get(`/crm/leaderboard?employee_id=${encodeURIComponent(user?.employee_id || '')}&period=${lbPeriod}&offset=${lbOffset}`);
      setLeaderboard(res.data || null);
    } catch { setLeaderboard(null); }
  }, [user?.employee_id, lbPeriod, lbOffset]);
  useEffect(() => { loadLeaderboard(); }, [loadLeaderboard]);
  const navPeriod = (delta: number) => setLbOffset(o => Math.min(0, o + delta));
  const setPeriod = (p: 'month' | 'quarter') => { setLbPeriod(p); setLbOffset(0); };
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
        stage: leadForm.stage || 'mql',
        qualification: qualForm,
        next_follow_up: leadForm.next_follow_up || null,
        branch: leadForm.branch || '', created_by: user?.employee_id,
        created_by_name: user?.name,
        assigned_to: leadForm.assigned_to || '',
        assigned_to_name: leadForm.assigned_to_name || '',
      });
      setShowLeadModal(false);
      setLeadForm({ title: '', contact_name: '', contact_phone: '', whatsapp_number: '', stage: 'mql', source: 'Walk-in', priority: 'warm', product_interest: '', estimated_value: '', notes: '', next_follow_up: '', branch: '', assigned_to: '', assigned_to_name: '' });
      setQualForm({ ...EMPTY_QUAL });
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
    setLeadForm(f => ({ ...f, whatsapp_number: '', stage: 'mql', branch: b, assigned_to: '', assigned_to_name: '' }));
    setQualForm({ ...EMPTY_QUAL });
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
      contact_name: '', contact_phone: phone, whatsapp_number: phone, stage: 'mql', source: 'WhatsApp', priority: 'warm',
      product_interest: requirement, estimated_value: '', notes: waText.trim(),
      next_follow_up: '', branch: b, assigned_to: '', assigned_to_name: '',
    });
    setQualForm({ ...EMPTY_QUAL });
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
      await api.put(`/crm/leads/${leadId}`, { stage: newStage, updated_by: user?.employee_id, updated_by_name: user?.name });
      load();
      if (detailLead && detailLead.lead_id === leadId) refreshDetail(leadId);
    } catch { /* silent */ }
  };

  // ---- lead detail: refresh, transfer to store, store-stage, attachments ----
  const refreshDetail = async (leadId: string) => {
    try { const r = await api.get(`/crm/leads/${leadId}`); setDetailLead(r.data); } catch { /* silent */ }
  };
  const openLeadDetail = (lead: any) => {
    setDetailLead(lead);
    setTransferBranch(lead.branch || '');
    setTransferAssignee(lead.assigned_to ? { employee_id: lead.assigned_to, name: lead.assigned_to_name } : null);
    setDetailLinkText('');
    if (lead.branch) loadLeadStaff(lead.branch);
    refreshDetail(lead.lead_id);
  };
  const transferLead = async (leadId: string, branch: string, assignedTo: string, assignedName: string) => {
    if (!branch) { Alert.alert('Store required', 'Pick a store to transfer this lead to.'); return; }
    if (!assignedTo) { Alert.alert('Owner required', 'Pick a store executive to own this lead.'); return; }
    try {
      await api.put(`/crm/leads/${leadId}/transfer`, { branch, assigned_to: assignedTo, assigned_to_name: assignedName, updated_by: user?.employee_id, updated_by_name: user?.name });
      await refreshDetail(leadId); load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Transfer failed'); }
  };
  const setStoreStage = async (leadId: string, storeStage: string) => {
    try {
      await api.put(`/crm/leads/${leadId}/store-stage`, { store_stage: storeStage, updated_by: user?.employee_id });
      await refreshDetail(leadId); load();
    } catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };
  const addLeadLink = async (leadId: string, url: string) => {
    if (!url.trim()) return;
    try { await api.post(`/crm/leads/${leadId}/links`, { url: url.trim() }); await refreshDetail(leadId); load(); }
    catch (e: any) { Alert.alert('Error', e?.message || 'Failed'); }
  };
  const uploadLeadPhoto = (leadId: string) => {
    try {
      const input = document.createElement('input');
      input.type = 'file'; input.accept = 'image/*';
      input.onchange = async (e: any) => {
        const file = e.target.files?.[0]; if (!file) return;
        const fd = new FormData();
        fd.append('file', file);
        fd.append('added_by', user?.employee_id || '');
        fd.append('added_by_name', user?.name || '');
        try {
          const base = (api.defaults && api.defaults.baseURL) ? api.defaults.baseURL : '';
          const res = await fetch(`${base}/crm/leads/${leadId}/attachments`, { method: 'POST', body: fd });
          if (!res.ok) { const d = await res.json().catch(() => ({})); Alert.alert('Error', d.detail || 'Upload failed'); return; }
          await refreshDetail(leadId); load();
        } catch (err: any) { Alert.alert('Error', err?.message || 'Upload failed'); }
      };
      input.click();
    } catch { Alert.alert('Not supported', 'Photo upload is available on the web portal / browser.'); }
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
  // pt.606 — a customer shared in Nishka Chat opens straight on its card
  const { contact: sharedContact } = useLocalSearchParams<{ contact?: string }>();
  useEffect(() => { if (sharedContact) openContactDetail(String(sharedContact)); }, [sharedContact]);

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

  // Customer import (branch-wise, dedup) — opens a modal to pick store + month first.
  const openContactsImport = () => {
    const now = new Date();
    setImportMonth(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`);
    setImportBranch('');
    setImportResult('');
    setShowImportModal('contacts');
  };

  const doImportContacts = () => {
    if (Platform.OS !== 'web') { Alert.alert('Info', 'Import is available on web only'); return; }
    if (!importBranch) { setImportResult('Please select a store.'); return; }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.xlsx,.xls,.csv';
    input.onchange = async (e: any) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const formData = new FormData();
      formData.append('file', file);
      setImportBusy(true); setImportResult('Uploading & processing…');
      try {
        const url = `/crm/import/contacts?created_by=${encodeURIComponent(user?.employee_id || '')}&branch=${encodeURIComponent(importBranch)}&source_month=${encodeURIComponent(importMonth)}&replace=true`;
        const res = await api.post(url, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
        const d = res.data;
        setImportResult(`Imported ${d.created} customer${d.created === 1 ? '' : 's'}. ${d.replaced ? d.replaced + ' replaced · ' : ''}${d.existing || 0} duplicate${(d.existing || 0) === 1 ? '' : 's'} skipped · ${d.phone_missing || 0} without a valid phone (of ${d.total_rows || 0} rows).`);
        setImportReport(d.report || []);
        load();
      } catch (err: any) { setImportResult('Import failed: ' + (err?.response?.data?.detail || err?.message || 'error')); }
      finally { setImportBusy(false); }
    };
    input.click();
  };

  const openClearModal = () => { setClearMode('branch'); setClearBranch(''); setClearConfirm(''); setClearResult(''); setShowClearModal(true); };
  const doClear = async () => {
    const body: any = { employee_id: user?.employee_id };
    if (clearMode === 'branch') {
      if (!clearBranch) { setClearResult('Please select a store.'); return; }
      body.branch = clearBranch;
    } else {
      if (clearConfirm.trim() !== 'YES-CLEAR-ALL') { setClearResult('Type YES-CLEAR-ALL to confirm.'); return; }
      body.confirm = clearConfirm.trim();
    }
    setClearBusy(true); setClearResult('Deleting…');
    try {
      const res = await api.post('/crm/contacts/clear', body);
      const d = res.data;
      setClearResult(`Deleted ${d.deleted} customer${d.deleted === 1 ? '' : 's'} (${d.scope}).`);
      load();
    } catch (err: any) { setClearResult('Failed: ' + (err?.response?.data?.detail || err?.message || 'error')); }
    finally { setClearBusy(false); }
  };

  const downloadImportReport = () => {
    if (Platform.OS !== 'web' || !importReport.length) return;
    const headers = ['Row', 'Name', 'Phone (source)', 'Phone (cleaned)', 'Identity No', 'National ID', 'Status', 'Reason'];
    const esc = (v: any) => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"';
    const lines = [headers.join(',')].concat(importReport.map((r: any) => [r.row, esc(r.name), esc(r.phone), r.cleaned_phone || '', r.identity_no || '', r.national_id || '', r.status || '', esc(r.reason)].join(',')));
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'crm_import_report_' + new Date().toISOString().slice(0, 10) + '.csv';
    a.click(); URL.revokeObjectURL(url);
  };

  const loadContactsPage = async (skip = 0, search = contactSearch, occ = contactOccasion, seg = contactSegment, srt = contactSort) => {
    const params = new URLSearchParams();
    params.set('limit', String(CONTACT_PAGE));
    params.set('skip', String(skip));
    if (user?.employee_id) params.set('employee_id', user.employee_id);
    if (search) params.set('search', search);
    if (occ) params.set('occasion', occ);
    if (seg) params.set('segment', seg);
    if (srt) params.set('sort', srt);
    try {
      const res = await api.get(`/crm/contacts?${params.toString()}`);
      setContacts(res.data.contacts || []);
      setContactsTotal(res.data.total || 0);
      setContactsFilterRequired(!!res.data.filter_required);
      setContactSkip(skip);
    } catch { /* silent */ }
  };
  const onContactSearch = (v: string) => {
    setContactSearch(v);
    if (contactSearchTimer.current) clearTimeout(contactSearchTimer.current);
    contactSearchTimer.current = setTimeout(() => loadContactsPage(0, v, contactOccasion, contactSegment, contactSort), 350);
  };
  const setOccasionFilter = (occ: string) => {
    const next = contactOccasion === occ ? '' : occ;
    setContactOccasion(next);
    loadContactsPage(0, contactSearch, next, contactSegment, contactSort);
  };
  const setSegmentFilter = (seg: string) => {
    const next = contactSegment === seg ? '' : seg;
    setContactSegment(next);
    loadContactsPage(0, contactSearch, contactOccasion, next, contactSort);
  };
  const setSortOption = (srt: string) => {
    setContactSort(srt);
    loadContactsPage(0, contactSearch, contactOccasion, contactSegment, srt);
  };

  // pt.139 — VIP leaderboard month nav
  const loadVipLb = async (month?: string) => {
    const eid = user?.employee_id || '';
    const parts: string[] = [];
    if (eid) parts.push(`employee_id=${encodeURIComponent(eid)}`);
    if (month) parts.push(`month=${month}`);
    try { const r = await api.get(`/crm/vip-leaderboard${parts.length ? '?' + parts.join('&') : ''}`); setVipLb(r.data); if (month) setVipLbMonth(month); } catch { /* silent */ }
  };
  const navVipLbMonth = (delta: number) => {
    const m = vipLb?.month; if (!m) return;
    const [y, mo] = m.split('-').map((x: string) => parseInt(x, 10));
    const dt = new Date(y, mo - 1 + delta, 1);
    if (dt > new Date()) return;
    loadVipLb(`${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`);
  };

  // pt.139/140 — VIP outreach guided queue + campaign log
  const openVipOffer = async () => {
    const eid = user?.employee_id || '';
    try {
      const [camp, sr] = await Promise.all([
        api.get(`/crm/offer-campaign${eid ? '?employee_id=' + encodeURIComponent(eid) : ''}`),
        api.get('/crm/settings'),
      ]);
      if ((camp.data?.vip_total || 0) === 0) { uiAlert('No VIP customers', 'No VIP customers in your view yet.'); return; }
      setOfferCampaign(camp.data);
      setOfferText(sr.data?.offer_template || '');
      const pending = (camp.data.pending || []).filter((c: any) => c.phone);
      setOfferQueue(pending); setOfferIdx(0); setOfferTab('send'); setOfferAnalytics(null); setOfferModal(true);
    } catch { /* silent */ }
  };
  const offerMsgFor = (c: any) => {
    const first = ((c?.name || '').trim().split(/\s+/)[0] || '');
    const cap = first ? first.charAt(0) + first.slice(1).toLowerCase() : '';
    return (offerText || '').replace(/\{name\}/g, cap);
  };
  const sendOffer = async (c: any) => {
    openWhatsApp(c.phone, offerMsgFor(c));
    try { await api.post('/crm/contacts/offer-sent', { contact_id: c.contact_id, employee_id: user?.employee_id }); } catch { /* silent */ }
    setTimeout(() => setOfferIdx(i => i + 1), 300);
  };
  const toggleReplied = async (cid: string, replied: boolean) => {
    try {
      await api.post('/crm/contacts/offer-replied', { contact_id: cid, employee_id: user?.employee_id, replied });
      const eid = user?.employee_id || '';
      const camp = await api.get(`/crm/offer-campaign${eid ? '?employee_id=' + encodeURIComponent(eid) : ''}`);
      setOfferCampaign(camp.data);
      setOfferAnalytics(null);
    } catch { /* silent */ }
  };
  const loadOfferAnalytics = async () => {
    setOfferTab('analytics');
    if (offerAnalytics) return;
    try {
      const eid = user?.employee_id || '';
      const r = await api.get(`/crm/campaign-analytics?months=12${eid ? '&employee_id=' + encodeURIComponent(eid) : ''}`);
      setOfferAnalytics(r.data);
    } catch { /* silent */ }
  };

  // pt.140 — tier-change alerts
  const ackTierChanges = async (eventKey?: string) => {
    try {
      await api.post('/crm/tier-changes/ack', eventKey ? { employee_id: user?.employee_id, event_key: eventKey } : { employee_id: user?.employee_id, all: true });
      const eid = user?.employee_id || '';
      const tc = await api.get(`/crm/tier-changes${eid ? '?employee_id=' + encodeURIComponent(eid) : ''}`);
      setTierChanges(tc.data);
    } catch { /* silent */ }
  };

  // pt.141 — complete a follow-up reminder
  const followupDone = async (cid: string) => {
    try { await api.post(`/crm/contacts/${cid}/followup-done`, { employee_id: user?.employee_id }); load(); } catch { /* silent */ }
  };

  // pt.140 — milestone follow-up
  const saveFollowup = async () => {
    if (!followupModal || !followupNote.trim()) { uiAlert('Note required', 'Please enter a follow-up note.'); return; }
    try {
      await api.post(`/crm/contacts/${followupModal.id}/followup`, { employee_id: user?.employee_id, note: followupNote.trim(), date: followupDate });
      setFollowupModal(null); setFollowupNote(''); setFollowupDate('');
      load();
    } catch (e: any) { uiAlert('Error', e?.response?.data?.detail || 'Failed to save'); }
  };

  // pt.140 — auto-link strong matches
  const autoLink = async () => {
    setAutoLinking(true);
    const eid = user?.employee_id || '';
    try {
      const pre = await api.post('/crm/contacts/auto-link', { employee_id: eid, preview: true, threshold: autoLinkPct });
      setAutoLinking(false);
      if (!pre.data.count) { uiAlert('No strong matches', `No customers have a ${autoLinkPct}%+ confident match right now.`); return; }
      const sample = (pre.data.sample || []).slice(0, 5).map((s: any) => `• ${s.name} → ${s.sales_name} (${s.match_pct}%)`).join('\n');
      uiConfirm(`Link ${pre.data.count} customer(s)?`, `${pre.data.count} customer(s) have a ${autoLinkPct}%+ match. Link them all as aliases (keeping their real names)?\n\n${sample}${pre.data.count > 5 ? '\n…and more' : ''}`, async () => {
        try {
          const c = await api.post('/crm/contacts/auto-link', { employee_id: eid, preview: false, threshold: autoLinkPct });
          uiAlert('Done', `Linked ${c.data.linked} customer(s)${c.data.tier_upgrades ? ` · ${c.data.tier_upgrades} new VIP/Elite` : ''}.`);
          loadUnmatched(0);
        } catch (e: any) { uiAlert('Error', e?.response?.data?.detail || 'Failed'); }
      });
    } catch (e: any) { setAutoLinking(false); uiAlert('Error', e?.response?.data?.detail || 'Failed'); }
  };

  // pt.140 — unmatched cleanup
  const openUnmatched = () => { setUnmatchedModal(true); loadUnmatched(0); };
  const loadUnmatched = async (skip = 0) => {
    setUnmatchedLoading(true);
    const eid = user?.employee_id || '';
    try {
      const r = await api.get(`/crm/contacts/unmatched?skip=${skip}&limit=15${eid ? '&employee_id=' + encodeURIComponent(eid) : ''}`);
      setUnmatched(r.data.contacts || []); setUnmatchedTotal(r.data.total || 0); setUnmatchedSkip(skip);
    } catch { setUnmatched([]); setUnmatchedTotal(0); }
    setUnmatchedLoading(false);
  };
  const linkSales = async (cid: string, salesName: string, mode: string) => {
    try { await api.post(`/crm/contacts/${cid}/link-sales`, { employee_id: user?.employee_id, sales_name: salesName, mode }); loadUnmatched(unmatchedSkip); }
    catch (e: any) { uiAlert('Error', e?.response?.data?.detail || 'Failed to link'); }
  };
  const dismissUnmatched = async (cid: string) => {
    try { await api.post(`/crm/contacts/${cid}/dismiss-unmatched`, { employee_id: user?.employee_id, ignored: true }); loadUnmatched(unmatchedSkip); } catch { /* silent */ }
  };

  const markWished = async (contactId: string, otype: string, wished: boolean, channel: string) => {
    try {
      const res = await api.post('/crm/occasions/wish', { contact_id: contactId, occasion_type: otype, employee_id: user?.employee_id, wished, channel });
      const upd = (arr: any[]) => (arr || []).map((it: any) => (it.contact_id === contactId && it.occasion_type === otype) ? { ...it, wished: res.data.wished, wished_by_name: res.data.by_name || '', attempt_count: res.data.wished ? 0 : it.attempt_count } : it);
      setOccasions((prev: any) => {
        if (!prev) return prev;
        const today = upd(prev.today);
        return { ...prev, today, upcoming: upd(prev.upcoming), today_wished: today.filter((i: any) => i.wished).length, today_pending: today.filter((i: any) => !i.wished).length };
      });
      // A wished customer drops out of the missed catch-up list.
      setMissed((prev: any) => prev ? { ...prev, missed: (prev.missed || []).filter((it: any) => !(it.contact_id === contactId && it.occasion_type === otype && res.data.wished)) } : prev);
    } catch (e) { /* silent */ }
  };
  // pt.149 — 3-way call outcome. Opens the dialer, then the parent shows a modal
  // (Reached / No answer / Cancel). 'no_answer' logs a "tried, didn't connect"
  // attempt so the customer isn't lost; the WhatsApp Wish stays as a fallback.
  const openCallOutcome = (x: any) => {
    Linking.openURL('tel:' + (x.phone || '').replace(/[^\d+]/g, ''));
    setTimeout(() => setCallOutcome({ contactId: x.contact_id, otype: x.occasion_type, name: x.name || 'this customer' }), 400);
  };
  const markCallAttempt = async (contactId: string, otype: string, outcome: string) => {
    setCallOutcome(null);
    try {
      const res = await api.post('/crm/occasions/call-attempt', { contact_id: contactId, occasion_type: otype, employee_id: user?.employee_id, outcome });
      const upd = (arr: any[]) => (arr || []).map((it: any) => {
        if (it.contact_id !== contactId || it.occasion_type !== otype) return it;
        if (outcome === 'reached') return { ...it, wished: true, wished_by_name: res.data.by_name || '', attempt_count: 0, attempt_outcome: '' };
        return { ...it, attempt_count: res.data.attempt_count || ((it.attempt_count || 0) + 1), attempt_outcome: 'no_answer' };
      });
      setOccasions((prev: any) => {
        if (!prev) return prev;
        const today = upd(prev.today);
        return { ...prev, today, upcoming: upd(prev.upcoming), today_wished: today.filter((i: any) => i.wished).length, today_pending: today.filter((i: any) => !i.wished).length };
      });
      setMissed((prev: any) => {
        if (!prev) return prev;
        if (outcome === 'reached') return { ...prev, missed: (prev.missed || []).filter((it: any) => !(it.contact_id === contactId && it.occasion_type === otype)) };
        return { ...prev, missed: upd(prev.missed) };
      });
    } catch (e) { /* silent */ }
  };
  const bulkPending = (): any[] => ((occasions?.today || []) as any[]).filter((x) => !x.wished && x.phone && (!bulkStore || (x.branch || '') === bulkStore));
  const openBulkWish = () => { setBulkStore(''); setBulkIdx(0); setShowBulkWish(true); };
  const bulkSend = async () => {
    const q = bulkPending();
    if (!q.length) return;
    const idx = Math.min(bulkIdx, q.length - 1);
    const x = q[idx];
    openWhatsApp(x.phone, x.wish_message);
    // pt.148 — Gate: only mark wished after the sender confirms it went out.
    uiConfirm('Confirm wish', `Did you send the wish to ${x.name || 'this customer'} on WhatsApp?`,
      () => { markWished(x.contact_id, x.occasion_type, true, 'whatsapp'); },
      () => { setBulkIdx(idx + 1); });
  };

  if (loading) {
    return (<SafeAreaView style={styles.container}><View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View></SafeAreaView>);
  }

  const eid = user?.employee_id;
  const _crmRole = String((user as any)?.role || '').toLowerCase();
  const canManage = !!((user as any)?.is_admin || (user as any)?.crm_view_all || ['superadmin', 'admin', 'coo', 'md', 'chairman', 'ceo', 'hr', 'manager'].includes(_crmRole));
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
            <Text style={styles.headerSub}>Customer Relationship Management</Text>
          </View>
          {/* Import buttons — full-access CRM only (directors / CRM heads); never for view-only store heads (pt.396) */}
          {crmAccess === 'full' && !storeHead && (
            <TouchableOpacity style={styles.importBtn} onPress={openContactsImport} testID="import-contacts-btn">
              <Ionicons name="cloud-upload-outline" size={16} color={Colors.primary} />
              <Text style={styles.importBtnText}>Import</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>

      <View style={styles.tabBar}>
        {TABS.filter(t => (crmAccess === 'full' || t.key === 'occasions') && (!storeHead || t.key === 'contacts' || t.key === 'occasions')).map(t => (
          <TouchableOpacity key={t.key} onPress={() => setTab(t.key)} style={[styles.tabItem, tab === t.key && styles.tabItemActive]} testID={`crm-tab-${t.key}`}>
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
        {tab === 'dashboard' && <DashboardView data={dashboard} followUps={followUps} idleAlerts={idleAlerts} storeIdle={storeIdle} leaderboard={leaderboard} leads={leads} lbPeriod={lbPeriod} lbOffset={lbOffset} onSetPeriod={setPeriod} onNavPeriod={navPeriod} onGoFollowUps={() => setTab('follow-ups')} onOpenLead={openLeadDetail} occasions={occasions} onGoOccasions={() => setTab('occasions')} onMarkWished={markWished} milestones={milestones} vipLb={vipLb} onNavVipLbMonth={navVipLbMonth} tierChanges={tierChanges} onAckTier={ackTierChanges} onLogFollowup={(id: string, name: string) => { setFollowupModal({ id, name }); setFollowupNote(''); setFollowupDate(''); }} followupsDue={followupsDue} onFollowupDone={followupDone} />}

        {tab === 'leads' && (
          <View style={styles.section}>
            <View style={styles.sectionHeaderRow}>
              <Text style={styles.sectionTitle}>Leads Pipeline</Text>
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <TouchableOpacity style={styles.waBtn} onPress={openWhatsAppQuickAdd} testID="crm-wa-quickadd-btn">
                  <Ionicons name="logo-whatsapp" size={14} color="#fff" />
                  <Text style={styles.waBtnText}>From WhatsApp</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.importSmallBtn} onPress={() => handleImport('leads')} testID="import-leads-btn">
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
                    <Text style={[styles.pillText, stageFilter === s && styles.pillTextActive]}>{stageLabel(s)} ({count})</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
            {filteredLeads.map(lead => (
              <LeadCard key={lead.lead_id} lead={lead} onStageChange={updateLeadStage} stages={config?.lead_stages || []}
                onSetFollowUp={(id: string) => { setFollowUpForm({ lead_id: id, date: '', time: '', note: '' }); setShowFollowUpModal(true); }} onAssign={openAssign} onOpenDetail={openLeadDetail} />
            ))}
            {filteredLeads.length === 0 && <Text style={styles.emptyText}>No leads found</Text>}
            <TouchableOpacity style={styles.fab} onPress={openLeadModal} testID="crm-add-lead">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>
          </View>
        )}

        {tab === 'contacts' && (
          <View style={styles.section}>
            {storeHead && (
              <View style={styles.storeHeadBanner} testID="crm-store-head-banner">
                <Ionicons name="storefront" size={14} color="#F59E0B" />
                <Text style={styles.storeHeadText}>Store head view — {storeBranches.join(', ')}. View-only: pick Birthday / Anniversary / Next 7 days / VIP / Buyers or search to see customers.</Text>
              </View>
            )}
            <View style={styles.contactSearchRow}>
              <Ionicons name="search" size={16} color={Colors.textSecondary} />
              <TextInput
                style={styles.contactSearchInput}
                value={contactSearch}
                onChangeText={onContactSearch}
                placeholder="Search name, phone, email, ID…"
                placeholderTextColor={Colors.textSecondary}
                testID="crm-contact-search"
              />
              {contactSearch ? (
                <TouchableOpacity onPress={() => onContactSearch('')} testID="crm-contact-search-clear"><Ionicons name="close-circle" size={16} color={Colors.textSecondary} /></TouchableOpacity>
              ) : null}
            </View>
            <View style={styles.occFilterRow}>
              {[['birthday', 'Birthday'], ['anniversary', 'Anniversary'], ['upcoming', 'Next 7 days']].map(([k, lbl]) => {
                const on = contactOccasion === k;
                return (
                  <TouchableOpacity key={k} onPress={() => setOccasionFilter(k)} style={[styles.occFilterChip, on && styles.occFilterChipOn]} testID={`crm-contact-occasion-${k}`}>
                    <Text style={[styles.occFilterChipText, on && { color: '#fff' }]}>{lbl}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <View style={styles.occFilterRow}>
              {[['vip', '⭐ VIP'], ['buyers', 'Buyers'], ['unmatched', 'Unmatched']].map(([k, lbl]) => {
                const on = contactSegment === k;
                return (
                  <TouchableOpacity key={k} onPress={() => setSegmentFilter(k)} style={[styles.segChip, on && styles.segChipOn]} testID={`crm-contact-segment-${k}`}>
                    <Text style={[styles.segChipText, on && { color: '#fff' }]}>{lbl}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.sortRow} contentContainerStyle={{ gap: 6, paddingRight: 12 }}>
              <Text style={styles.sortLabel}>Sort</Text>
              {[['recent', 'Recent'], ['value', 'Highest value'], ['visits', 'Most visits'], ['name', 'Name A–Z'], ['country', 'Country']].map(([k, lbl]) => {
                const on = contactSort === k;
                return (
                  <TouchableOpacity key={k} onPress={() => setSortOption(k)} style={[styles.sortChip, on && styles.sortChipOn]} testID={`crm-contact-sort-${k}`}>
                    <Text style={[styles.sortChipText, on && { color: '#fff' }]}>{lbl}</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
            {!storeHead && <View style={styles.crmActionRow}>
              <TouchableOpacity onPress={openVipOffer} style={styles.vipOfferBtn} testID="crm-vip-offer-btn">
                <Ionicons name="gift" size={14} color="#B45309" />
                <Text style={styles.vipOfferBtnTxt}>VIP Offer</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={openUnmatched} style={styles.fixMatchBtn} testID="crm-fix-matches-btn">
                <Ionicons name="git-network" size={14} color="#4361EE" />
                <Text style={styles.fixMatchBtnTxt}>Fix matches</Text>
              </TouchableOpacity>
            </View>}
            {canManage && !storeHead && (
              <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <Text style={styles.contactTotalText} testID="crm-contact-count">{contactsTotal} customers</Text>
                {false && (/* pt.586 — "clear all customers" switched off for good */
                <TouchableOpacity onPress={openClearModal} style={styles.clearBtn} testID="crm-clear-contacts">
                  <Ionicons name="trash-outline" size={14} color="#EF4444" />
                  <Text style={styles.clearBtnText}>Clear customers</Text>
                </TouchableOpacity>)}
              </View>
            )}
            {(!canManage || storeHead) && <Text style={styles.contactTotalText} testID="crm-contact-count">{contactsTotal} customers{contactsFilterRequired ? ' on record' : ''}</Text>}
            {contactsFilterRequired && (
              <View style={styles.filterRequiredBox} testID="crm-filter-required">
                <Ionicons name="funnel-outline" size={18} color="#9D174D" />
                <Text style={styles.filterRequiredTitle}>Choose a filter to see your store's customers</Text>
                <Text style={styles.filterRequiredText}>Birthday · Anniversary · Next 7 days · VIP · Buyers — or type a name / phone. Only the filtered list is shown.</Text>
              </View>
            )}
            {contacts.map(c => (
              <TouchableOpacity key={c.contact_id} style={styles.contactCard} onPress={() => openContactDetail(c.contact_id)} testID={`contact-${c.contact_id}`}>
                <View style={styles.contactAvatar}><Ionicons name="person" size={20} color={Colors.primary} /></View>
                <View style={{ flex: 1 }}>
                  <View style={styles.contactNameRow}>
                    <Text style={styles.contactName}>{c.name}</Text>
                    {c.vip_tier ? (
                      <View style={styles.vipBadge} testID={`crm-vip-badge-${c.contact_id}`}>
                        <Text style={styles.vipBadgeText}>★ {c.vip_tier}</Text>
                      </View>
                    ) : null}
                  </View>
                  {c.phone ? <Text style={styles.contactMeta}>{c.phone}</Text> : null}
                  {c.branch ? <Text style={styles.contactBranch}>{c.branch}{c.nationality ? ' · ' + c.nationality : ''}</Text> : null}
                  {c.total_value > 0 ? <Text style={styles.contactValue}>AED {Number(c.total_value).toLocaleString()} · {c.total_purchases || 0} visit{(c.total_purchases || 0) === 1 ? '' : 's'}</Text> : null}
                </View>
                <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
              </TouchableOpacity>
            ))}
            {contacts.length === 0 && !contactsFilterRequired && <Text style={styles.emptyText}>No customers found</Text>}
            {contactsTotal > CONTACT_PAGE && !contactsFilterRequired && (
              <View style={styles.pagerRow}>
                <TouchableOpacity disabled={contactSkip <= 0} onPress={() => loadContactsPage(Math.max(0, contactSkip - CONTACT_PAGE))} style={[styles.pagerBtn, contactSkip <= 0 && styles.pagerBtnOff]} testID="crm-contact-prev">
                  <Text style={[styles.pagerBtnText, contactSkip <= 0 && { color: '#B0B0C0' }]}>‹ Prev</Text>
                </TouchableOpacity>
                <Text style={styles.pagerLabel}>{contactsTotal ? contactSkip + 1 : 0}–{Math.min(contactSkip + CONTACT_PAGE, contactsTotal)} of {contactsTotal}</Text>
                <TouchableOpacity disabled={contactSkip + CONTACT_PAGE >= contactsTotal} onPress={() => loadContactsPage(contactSkip + CONTACT_PAGE)} style={[styles.pagerBtn, (contactSkip + CONTACT_PAGE >= contactsTotal) && styles.pagerBtnOff]} testID="crm-contact-next">
                  <Text style={[styles.pagerBtnText, (contactSkip + CONTACT_PAGE >= contactsTotal) && { color: '#B0B0C0' }]}>Next ›</Text>
                </TouchableOpacity>
              </View>
            )}
            {!storeHead && <TouchableOpacity style={styles.fab} onPress={() => setShowContactModal(true)} testID="crm-add-contact">
              <Ionicons name="add" size={28} color="#fff" />
            </TouchableOpacity>}
          </View>
        )}

        {tab === 'occasions' && <OccasionsView data={occasions} onMark={markWished} needsOnly={occNeedsOnly} onToggleNeeds={() => setOccNeedsOnly(v => !v)} onBulkWish={openBulkWish} vipOnly={occVipOnly} onToggleVip={() => setOccVipOnly(v => !v)} missed={missed} onCallOutcome={openCallOutcome} wisherLb={wisherLb} nudge={nudge} />}

        {tab === 'follow-ups' && <FollowUpsView data={followUps} stale={stale} staleDays={staleDays} onChangeStaleDays={changeStaleDays} onSetFollowUp={(id: string) => { setFollowUpForm({ lead_id: id, date: '', time: '', note: '' }); setShowFollowUpModal(true); }} onStageChange={updateLeadStage} stages={config?.lead_stages || []} onAssign={openAssign} />}

        <View style={{ height: 80 }} />
      </ScrollView>

      {/* Contact Detail Modal */}
      <ContactDetailModal detail={contactDetail} onClose={() => setContactDetail(null)} />

      {/* pt.139 — VIP Offer guided outreach queue */}
      <Modal visible={offerModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '85%' }]} testID="crm-vip-offer-modal">
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>⭐ VIP Offer Outreach</Text>
              <TouchableOpacity onPress={() => setOfferModal(false)} testID="crm-vip-offer-close"><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <ScrollView>
              {offerCampaign && (
                <View style={styles.offerStatsRow} testID="crm-offer-stats">
                  <View style={[styles.offerStat, { backgroundColor: '#F0FDF4' }]}><Text style={[styles.offerStatNum, { color: '#16A34A' }]}>{offerCampaign.sent_count}</Text><Text style={styles.offerStatLbl}>Messaged</Text></View>
                  <View style={[styles.offerStat, { backgroundColor: '#EFF6FF' }]}><Text style={[styles.offerStatNum, { color: '#2563EB' }]}>{offerCampaign.replied_count}</Text><Text style={styles.offerStatLbl}>Replied</Text></View>
                  <View style={[styles.offerStat, { backgroundColor: '#FEF3C7' }]}><Text style={[styles.offerStatNum, { color: '#B45309' }]}>{offerCampaign.pending_count}</Text><Text style={styles.offerStatLbl}>Pending</Text></View>
                </View>
              )}
              <View style={styles.offerTabRow}>
                <TouchableOpacity onPress={() => setOfferTab('send')} style={[styles.offerTab, offerTab === 'send' && styles.offerTabOn]} testID="crm-offer-tab-send"><Text style={[styles.offerTabTxt, offerTab === 'send' && { color: '#fff' }]}>Send ({offerQueue.length})</Text></TouchableOpacity>
                <TouchableOpacity onPress={() => setOfferTab('log')} style={[styles.offerTab, offerTab === 'log' && styles.offerTabOn]} testID="crm-offer-tab-log"><Text style={[styles.offerTabTxt, offerTab === 'log' && { color: '#fff' }]}>Log</Text></TouchableOpacity>
                <TouchableOpacity onPress={loadOfferAnalytics} style={[styles.offerTab, offerTab === 'analytics' && styles.offerTabOn]} testID="crm-offer-tab-analytics"><Text style={[styles.offerTabTxt, offerTab === 'analytics' && { color: '#fff' }]}>Analytics</Text></TouchableOpacity>
              </View>
              {offerTab === 'send' ? (
                <>
                  <Text style={styles.formLabel}>Offer message ({'{name}'} = first name)</Text>
                  <TextInput style={[styles.formInput, { height: 84, textAlignVertical: 'top' }]} value={offerText} onChangeText={setOfferText} multiline placeholder="Offer message…" testID="crm-vip-offer-text" />
                  {offerQueue.length === 0 ? (
                    <View style={styles.offerDone}><Ionicons name="checkmark-circle" size={28} color="#16A34A" /><Text style={styles.offerDoneTxt}>Every VIP has been messaged this month. Nice work!</Text></View>
                  ) : offerIdx >= offerQueue.length ? (
                    <View style={styles.offerDone}><Ionicons name="checkmark-circle" size={28} color="#16A34A" /><Text style={styles.offerDoneTxt}>All done — reached {offerQueue.length} VIP customers!</Text></View>
                  ) : (
                    (() => {
                      const c = offerQueue[offerIdx];
                      return (
                        <View style={styles.offerCard} testID="crm-vip-offer-card">
                          <Text style={styles.offerCounter}>Customer {offerIdx + 1} of {offerQueue.length} pending</Text>
                          <View style={styles.contactNameRow}>
                            <Text style={styles.offerName}>{c.name}</Text>
                            <View style={styles.vipBadge}><Text style={styles.vipBadgeText}>★ {c.vip_tier || 'VIP'}</Text></View>
                          </View>
                          <Text style={styles.offerMeta}>{c.phone} · {c.branch || '—'}</Text>
                          <Text style={styles.offerValue}>{crmMoney(c.total_value)} lifetime</Text>
                          <View style={styles.offerPreview}><Text style={styles.offerPreviewTxt}>{offerMsgFor(c)}</Text></View>
                          <View style={{ flexDirection: 'row', gap: 8 }}>
                            <TouchableOpacity style={styles.offerSendBtn} onPress={() => sendOffer(c)} testID="crm-vip-offer-send">
                              <Ionicons name="logo-whatsapp" size={16} color="#fff" />
                              <Text style={styles.offerSendTxt}>Send & next</Text>
                            </TouchableOpacity>
                            <TouchableOpacity style={styles.offerSkipBtn} onPress={() => setOfferIdx(i => i + 1)} testID="crm-vip-offer-skip">
                              <Text style={styles.offerSkipTxt}>Skip</Text>
                            </TouchableOpacity>
                          </View>
                        </View>
                      );
                    })()
                  )}
                </>
              ) : offerTab === 'log' ? (
                <View testID="crm-offer-log">
                  {[['replied', '✓ Replied', '#2563EB', true], ['sent', 'Messaged — awaiting reply', '#16A34A', true], ['pending', 'Not yet messaged', '#B45309', false]].map(([key, label, color, withReply]: any) => {
                    const list = (offerCampaign?.[key] || []).slice(0, 40);
                    if (!list.length) return null;
                    return (
                      <View key={key}>
                        <Text style={[styles.offerLogGroup, { color }]}>{label} ({(offerCampaign?.[key] || []).length})</Text>
                        {list.map((c: any) => (
                          <View key={c.contact_id} style={styles.offerLogRow} testID={`crm-offer-log-${c.contact_id}`}>
                            <View style={{ flex: 1 }}>
                              <Text style={styles.offerLogName} numberOfLines={1}>{c.name} <Text style={styles.offerLogTier}>{c.vip_tier || 'VIP'}</Text></Text>
                              <Text style={styles.offerLogMeta}>{c.offer?.by_name ? 'by ' + c.offer.by_name : ''}{c.offer?.replied ? ' · replied' : ''}</Text>
                            </View>
                            {withReply && (c.offer?.replied ? (
                              <TouchableOpacity onPress={() => toggleReplied(c.contact_id, false)} style={styles.unreplyBtn} testID={`crm-offer-unreply-${c.contact_id}`}><Text style={styles.unreplyTxt}>Undo</Text></TouchableOpacity>
                            ) : (
                              <TouchableOpacity onPress={() => toggleReplied(c.contact_id, true)} style={styles.replyBtn} testID={`crm-offer-reply-${c.contact_id}`}><Text style={styles.replyTxt}>Mark replied</Text></TouchableOpacity>
                            ))}
                          </View>
                        ))}
                      </View>
                    );
                  })}
                </View>
              ) : (
                <View testID="crm-offer-analytics">
                  {(() => {
                    const a = offerAnalytics;
                    if (!a) return <View style={styles.offerDone}><Text style={styles.offerDoneTxt}>Loading analytics…</Text></View>;
                    if (!a.months || !a.months.length) return <View style={styles.offerDone} testID="crm-analytics-empty"><Ionicons name="bar-chart-outline" size={26} color="#94A3B8" /><Text style={styles.offerDoneTxt}>No campaign activity yet. Once you message VIPs, each month's reply-rate and revenue will show here.</Text></View>;
                    return (
                      <>
                        <View style={styles.offerStatsRow} testID="crm-analytics-summary">
                          <View style={[styles.offerStat, { backgroundColor: '#EFF6FF' }]}><Text style={[styles.offerStatNum, { color: '#2563EB' }]}>{a.overall_reply_rate}%</Text><Text style={styles.offerStatLbl}>Reply rate</Text></View>
                          <View style={[styles.offerStat, { backgroundColor: '#F0FDF4' }]}><Text style={[styles.offerStatNum, { color: '#16A34A', fontSize: 13 }]}>{crmMoney(a.total_revenue)}</Text><Text style={styles.offerStatLbl}>Revenue</Text></View>
                        </View>
                        {a.months.slice().reverse().map((m: any) => {
                          const rr = m.reply_rate || 0;
                          const rrColor = rr >= 50 ? '#16A34A' : (rr >= 25 ? '#B45309' : '#DC2626');
                          return (
                            <View key={m.month} style={styles.analyticsRow} testID={`crm-analytics-row-${m.month}`}>
                              <Text style={styles.analyticsMonth}>{crmMonthLabel(m.month)}</Text>
                              <Text style={styles.analyticsCell}>{m.messaged} msg · {m.replied} rep</Text>
                              <Text style={[styles.analyticsRate, { color: rrColor }]} testID={`crm-analytics-reply-rate-${m.month}`}>{rr}%</Text>
                              <Text style={styles.analyticsRev} testID={`crm-analytics-revenue-${m.month}`}>{crmMoney(m.revenue)}</Text>
                            </View>
                          );
                        })}
                        <Text style={styles.analyticsFoot}>Revenue = net sales from messaged VIPs during that campaign month.</Text>
                      </>
                    );
                  })()}
                </View>
              )}
              <View style={{ height: 30 }} />
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* pt.139 — Unmatched Cleanup: link customers to sales records */}
      <Modal visible={unmatchedModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '88%' }]} testID="crm-unmatched-modal">
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Unmatched Customers</Text>
              <TouchableOpacity onPress={() => setUnmatchedModal(false)} testID="crm-unmatched-close"><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <ScrollView>
              <Text style={styles.offerHint}>These customers have no purchases linked from the sales upload — usually a small name difference. Pick the correct sales record to link their spend, or mark as no match.</Text>
              <View style={styles.autoLinkBar}>
                <Ionicons name="flash" size={15} color="#4361EE" />
                <Text style={styles.autoLinkLbl}>Auto-link at</Text>
                <View style={styles.autoLinkPctRow}>
                  {[95, 90, 85, 80].map(p => (
                    <TouchableOpacity key={p} onPress={() => setAutoLinkPct(p)} style={[styles.autoLinkPct, autoLinkPct === p && styles.autoLinkPctOn]} testID={`crm-autolink-pct-${p}`}>
                      <Text style={[styles.autoLinkPctTxt, autoLinkPct === p && { color: '#fff' }]}>{p}%+</Text>
                    </TouchableOpacity>
                  ))}
                </View>
                <TouchableOpacity onPress={autoLink} disabled={autoLinking} style={styles.autoLinkBtn} testID="crm-autolink-btn">
                  <Text style={styles.autoLinkBtnTxt}>{autoLinking ? '…' : 'Auto-link all'}</Text>
                </TouchableOpacity>
              </View>
              {unmatchedLoading ? (
                <ActivityIndicator color={Colors.primary} style={{ marginVertical: 20 }} />
              ) : unmatched.length === 0 ? (
                <Text style={styles.offerDoneTxt}>Nothing left to review — every customer is linked or dismissed. 🎉</Text>
              ) : (
                <>
                  <Text style={styles.unmatchedCount}>{unmatchedTotal} unmatched · showing {unmatchedSkip + 1}–{unmatchedSkip + unmatched.length}</Text>
                  {unmatched.map(c => (
                    <View key={c.contact_id} style={styles.unmatchedRow} testID={`crm-unmatched-row-${c.contact_id}`}>
                      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.unmatchedName}>{c.name}</Text>
                          <Text style={styles.unmatchedMeta}>{c.phone || '—'} · {c.branch || '—'}{c.nationality ? ' · ' + c.nationality : ''}</Text>
                        </View>
                        <TouchableOpacity onPress={() => dismissUnmatched(c.contact_id)} style={styles.noMatchBtn} testID={`crm-unmatched-dismiss-${c.contact_id}`}>
                          <Text style={styles.noMatchTxt}>No match</Text>
                        </TouchableOpacity>
                      </View>
                      {(c.suggestions && c.suggestions.length) ? c.suggestions.map((s: any, si: number) => (
                        <View key={si} style={styles.suggestRow}>
                          <View style={{ flex: 1 }}>
                            <Text style={styles.suggestName}>{s.sales_name} <Text style={styles.suggestPct}>{s.match_pct}%</Text></Text>
                            <Text style={styles.suggestVal}>{crmMoney(s.total_value)} · {s.visits} visit(s)</Text>
                          </View>
                          <TouchableOpacity onPress={() => linkSales(c.contact_id, s.sales_name, 'alias')} style={styles.linkBtn} testID={`crm-unmatched-link-${c.contact_id}-${si}`}>
                            <Text style={styles.linkBtnTxt}>Link</Text>
                          </TouchableOpacity>
                          <TouchableOpacity onPress={() => uiConfirm('Rename customer?', `Rename this customer to "${s.sales_name}"?`, () => linkSales(c.contact_id, s.sales_name, 'rename'))} style={styles.renameBtn} testID={`crm-unmatched-rename-${c.contact_id}-${si}`}>
                            <Text style={styles.renameBtnTxt}>Rename</Text>
                          </TouchableOpacity>
                        </View>
                      )) : <Text style={styles.suggestNone}>No likely sales match found — mark as no match.</Text>}
                    </View>
                  ))}
                  <View style={styles.pagerRow}>
                    <TouchableOpacity disabled={unmatchedSkip <= 0} onPress={() => loadUnmatched(Math.max(0, unmatchedSkip - 15))} style={[styles.pagerBtn, unmatchedSkip <= 0 && styles.pagerBtnOff]} testID="crm-unmatched-prev"><Text style={styles.pagerBtnText}>‹ Prev</Text></TouchableOpacity>
                    <TouchableOpacity disabled={unmatchedSkip + 15 >= unmatchedTotal} onPress={() => loadUnmatched(unmatchedSkip + 15)} style={[styles.pagerBtn, (unmatchedSkip + 15 >= unmatchedTotal) && styles.pagerBtnOff]} testID="crm-unmatched-next"><Text style={styles.pagerBtnText}>Next ›</Text></TouchableOpacity>
                  </View>
                </>
              )}
              <View style={{ height: 30 }} />
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* pt.140 — Milestone follow-up log */}
      <Modal visible={!!followupModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '60%' }]} testID="crm-followup-modal">
            <View style={styles.modalHeader}>
              <View style={{ flex: 1 }}>
                <Text style={styles.modalTitle}>Log follow-up</Text>
                <Text style={styles.offerMeta}>{followupModal?.name}</Text>
              </View>
              <TouchableOpacity onPress={() => setFollowupModal(null)} testID="crm-followup-close"><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={styles.formLabel}>Note</Text>
            <TextInput style={[styles.formInput, { height: 74, textAlignVertical: 'top' }]} value={followupNote} onChangeText={setFollowupNote} multiline placeholder="e.g. Call about the new bridal collection" testID="crm-followup-note" />
            <Text style={styles.formLabel}>Reminder date (optional, YYYY-MM-DD)</Text>
            <TextInput style={styles.formInput} value={followupDate} onChangeText={setFollowupDate} placeholder="2026-08-20" testID="crm-followup-date" />
            <TouchableOpacity style={styles.followupSaveBtn} onPress={saveFollowup} testID="crm-followup-save">
              <Text style={styles.followupSaveTxt}>Save follow-up</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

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

      {/* Customer Import Modal — branch-wise, dedup by phone / Identity or National ID */}
      <Modal visible={showImportModal === 'contacts'} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}><Ionicons name="cloud-upload-outline" size={18} color={Colors.primary} /> Import Customers</Text>
              <TouchableOpacity onPress={() => setShowImportModal(null)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>Upload a store's customer Excel/CSV. Re-importing REPLACES all existing customers for the selected store, so you can fix your sheet and upload again anytime. Duplicates (same phone or Identity/National ID) are skipped, phones are auto-cleaned, and a Special Day that equals the DOB is ignored.</Text>
            <Text style={styles.formLabel}>Store / Branch *</Text>
            <View style={styles.chipRow}>
              {branches.filter((b: any) => b.is_active !== false).map((b: any) => {
                const on = importBranch === b.branch_id;
                return (
                  <TouchableOpacity key={b.branch_id} onPress={() => setImportBranch(b.branch_id)} style={[styles.chip, on && styles.chipActive]} testID={`import-branch-${b.branch_id}`}>
                    <Text style={[styles.chipText, on && { color: '#fff' }]}>{b.name}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={styles.formLabel}>Source month</Text>
            <TextInput style={styles.formInput} value={importMonth} onChangeText={setImportMonth} placeholder="YYYY-MM" testID="import-month" />
            {importResult ? (
              <Text testID="import-result" style={{ fontSize: 12, marginTop: 10, fontWeight: '600', color: importResult.startsWith('Imported') ? '#059669' : (importResult.includes('failed') || importResult.startsWith('Please')) ? '#DC2626' : Colors.textSecondary }}>{importResult}</Text>
            ) : null}
            {importReport.length > 0 && Platform.OS === 'web' ? (
              <DownloadOnly><TouchableOpacity onPress={downloadImportReport} style={styles.reportDlBtn} testID="import-report-dl">
                <Ionicons name="download-outline" size={14} color="#4361EE" />
                <Text style={styles.reportDlText}>Download report ({importReport.length} rows)</Text>
              </TouchableOpacity></DownloadOnly>
            ) : null}
            <TouchableOpacity style={[styles.submitBtn, importBusy && { opacity: 0.6 }]} disabled={importBusy} onPress={doImportContacts} testID="import-submit">
              <Text style={styles.submitBtnText}>{importBusy ? 'Importing…' : 'Choose File & Import'}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Clear Customers Modal — bulk delete (all or one store) */}
      <Modal visible={showClearModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}><Ionicons name="trash-outline" size={18} color="#EF4444" /> Clear Customers</Text>
              <TouchableOpacity onPress={() => setShowClearModal(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>Permanently delete customers from the directory. This cannot be undone.</Text>
            <View style={styles.chipRow}>
              <TouchableOpacity onPress={() => setClearMode('branch')} style={[styles.chip, clearMode === 'branch' && styles.chipActive]} testID="crm-clear-mode-branch">
                <Text style={[styles.chipText, clearMode === 'branch' && { color: '#fff' }]}>A specific store</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => setClearMode('all')} style={[styles.chip, clearMode === 'all' && { backgroundColor: '#EF4444', borderColor: '#EF4444' }]} testID="crm-clear-mode-all">
                <Text style={[styles.chipText, clearMode === 'all' && { color: '#fff' }]}>ALL customers</Text>
              </TouchableOpacity>
            </View>
            {clearMode === 'branch' ? (
              <>
                <Text style={styles.formLabel}>Store / Branch</Text>
                <View style={styles.chipRow}>
                  {branches.filter((b: any) => b.is_active !== false).map((b: any) => {
                    const on = clearBranch === b.branch_id;
                    return (
                      <TouchableOpacity key={b.branch_id} onPress={() => setClearBranch(b.branch_id)} style={[styles.chip, on && styles.chipActive]} testID={`crm-clear-branch-${b.branch_id}`}>
                        <Text style={[styles.chipText, on && { color: '#fff' }]}>{b.name}</Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              </>
            ) : (
              <>
                <Text style={styles.formLabel}>Type YES-CLEAR-ALL to confirm</Text>
                <TextInput style={styles.formInput} value={clearConfirm} onChangeText={setClearConfirm} placeholder="Type the phrase above…" autoCapitalize="characters" testID="crm-clear-confirm" />
              </>
            )}
            {clearResult ? <Text testID="crm-clear-result" style={{ fontSize: 12, marginTop: 10, fontWeight: '600', color: clearResult.startsWith('Deleted') ? '#059669' : '#DC2626' }}>{clearResult}</Text> : null}
            <TouchableOpacity style={[styles.submitBtn, { backgroundColor: '#EF4444' }, clearBusy && { opacity: 0.6 }]} disabled={clearBusy} onPress={doClear} testID="crm-clear-submit">
              <Text style={styles.submitBtnText}>{clearBusy ? 'Deleting…' : 'Delete'}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>


      {/* Bulk Wish — guided one-at-a-time queue for today's pending greetings */}
      {/* pt.149 — Call outcome (Reached / No answer / Cancel) */}
      <Modal visible={!!callOutcome} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: undefined }]} testID="crm-call-outcome-modal">
            <Text style={styles.modalTitle}><Ionicons name="call" size={16} color="#3B82F6" /> Call {callOutcome?.name}</Text>
            <Text style={{ fontSize: 13, color: Colors.textSecondary, marginTop: 6, marginBottom: 16 }}>Calling doesn't mark the wish — tap the green <Text style={{ fontWeight: '800', color: Colors.textPrimary }}>Mark</Text> tick once you've actually wished them. If the call didn't connect, log it below.</Text>
            <TouchableOpacity onPress={() => callOutcome && markCallAttempt(callOutcome.contactId, callOutcome.otype, 'no_answer')} style={styles.callNoAnswerBtn} testID="crm-call-noanswer">
              <Ionicons name="close-circle" size={15} color="#C2410C" /><Text style={styles.callNoAnswerText}>No answer / didn't connect</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={() => setCallOutcome(null)} style={styles.callCancelBtn} testID="crm-call-cancel">
              <Text style={styles.callCancelText}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>


      <Modal visible={showBulkWish} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent} testID="crm-bulk-wish-modal">
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}><Ionicons name="logo-whatsapp" size={18} color="#128C7E" /> Bulk Wish — Today</Text>
              <TouchableOpacity onPress={() => setShowBulkWish(false)}><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 10 }}>WhatsApp opens one chat at a time. Pick a store, then send each greeting — after you confirm you sent it, we mark them wished and move to the next.</Text>
            {(() => {
              const todayAll: any[] = (occasions?.today || []).filter((x: any) => !x.wished && x.phone);
              const storeCounts: Record<string, number> = {};
              todayAll.forEach((x: any) => { const b = x.branch || '—'; storeCounts[b] = (storeCounts[b] || 0) + 1; });
              const q = bulkPending();
              const idx = Math.min(bulkIdx, Math.max(0, q.length - 1));
              const cur = q[idx];
              return (
                <>
                  <View style={styles.chipRow}>
                    <TouchableOpacity onPress={() => { setBulkStore(''); setBulkIdx(0); }} style={[styles.chip, bulkStore === '' && styles.chipActive]} testID="crm-bulk-store-all">
                      <Text style={[styles.chipText, bulkStore === '' && { color: '#fff' }]}>All stores</Text>
                    </TouchableOpacity>
                    {Object.keys(storeCounts).sort().map((s) => (
                      <TouchableOpacity key={s} onPress={() => { setBulkStore(s); setBulkIdx(0); }} style={[styles.chip, bulkStore === s && styles.chipActive]} testID={`crm-bulk-store-${s}`}>
                        <Text style={[styles.chipText, bulkStore === s && { color: '#fff' }]}>{s} ({storeCounts[s]})</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                  {q.length === 0 || !cur ? (
                    <View style={{ alignItems: 'center', padding: 20 }} testID="crm-bulk-done">
                      <Ionicons name="checkmark-circle" size={30} color="#16A34A" />
                      <Text style={{ color: '#16A34A', fontWeight: '700', marginTop: 8, textAlign: 'center' }}>All caught up — no pending greetings{bulkStore ? ' for ' + bulkStore : ''}.</Text>
                    </View>
                  ) : (
                    <>
                      <View style={styles.bulkCard}>
                        <Text style={{ fontSize: 12, color: '#15803D', fontWeight: '700', marginBottom: 4 }} testID="crm-bulk-progress">Customer {idx + 1} of {q.length} pending</Text>
                        <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 4 }}>
                          <Text style={{ fontWeight: '800', fontSize: 15, color: Colors.textPrimary }}>{cur.name}</Text>
                          {cur.vip_tier === 'Elite' ? (<View style={[styles.occTier, { backgroundColor: '#FEF3C7', borderColor: '#FCD34D' }]}><Ionicons name="ribbon" size={9} color="#B45309" /><Text style={[styles.occTierTxt, { color: '#B45309' }]}>Elite</Text></View>) : cur.vip_tier === 'VIP' ? (<View style={[styles.occTier, { backgroundColor: '#EDE9FE', borderColor: '#C4B5FD' }]}><Ionicons name="star" size={9} color="#6D28D9" /><Text style={[styles.occTierTxt, { color: '#6D28D9' }]}>VIP</Text></View>) : null}
                          {cur.total_value > 0 ? (<View style={[styles.occTier, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]}><Ionicons name="wallet" size={9} color="#047857" /><Text style={[styles.occTierTxt, { color: '#047857' }]}>AED {Number(cur.total_value).toLocaleString()} · {cur.total_purchases || 0} visit{(cur.total_purchases || 0) === 1 ? '' : 's'}</Text></View>) : null}
                        </View>
                        <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 6 }}>{cur.branch || '—'} · {cur.occasion_type === 'birthday' ? 'Birthday' : 'Anniversary'}{cur.is_priority_wish ? '  •  Priority greeting' : ''}</Text>
                        <Text style={styles.bulkMsg}>{cur.wish_message}</Text>
                      </View>
                      <View style={{ flexDirection: 'row', gap: 8 }}>
                        <TouchableOpacity onPress={() => setBulkIdx(idx + 1)} style={styles.bulkSkipBtn} testID="crm-bulk-skip"><Text style={styles.bulkSkipText}>Skip</Text></TouchableOpacity>
                        <TouchableOpacity onPress={bulkSend} style={styles.bulkSendBtn} testID="crm-bulk-send"><Ionicons name="logo-whatsapp" size={14} color="#fff" /><Text style={styles.bulkSendText}>Open &amp; confirm →</Text></TouchableOpacity>
                      </View>
                    </>
                  )}
                </>
              );
            })()}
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
              <TextInput style={styles.formInput} value={leadForm.title} onChangeText={v => setLeadForm({ ...leadForm, title: v })} placeholder="e.g. Gold necklace inquiry" testID="lead-title" />
              <Text style={styles.formLabel}>Contact Name *</Text>
              <TextInput style={styles.formInput} value={leadForm.contact_name} onChangeText={v => setLeadForm({ ...leadForm, contact_name: v })} autoCapitalize="characters" testID="lead-contact-name" />
              <CrmPhoneInput label="Contact Phone" value={leadForm.contact_phone} onChange={v => setLeadForm({ ...leadForm, contact_phone: v })} />
              <CrmPhoneInput label="WhatsApp Number" value={leadForm.whatsapp_number} onChange={v => setLeadForm({ ...leadForm, whatsapp_number: v })} />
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
              <Text style={styles.formLabel}>Status</Text>
              <View style={styles.chipRow}>
                {(config?.lead_stages || []).map((s: string) => (
                  <TouchableOpacity key={s} onPress={() => setLeadForm({ ...leadForm, stage: s })} style={[styles.chip, leadForm.stage === s && { backgroundColor: STAGE_COLORS[s], borderColor: STAGE_COLORS[s] }]} testID={`lead-stage-${s}`}>
                    <Text style={[styles.chipText, leadForm.stage === s && { color: '#fff' }]}>{stageLabel(s)}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.formLabel}>Store</Text>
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
              <QualForm config={config} value={qualForm} onChange={setQualForm} />
              <Text style={styles.formLabel}>Notes</Text>
              <TextInput style={[styles.formInput, { height: 60 }]} value={leadForm.notes} onChangeText={v => setLeadForm({ ...leadForm, notes: v })} multiline />
            </ScrollView>
            <TouchableOpacity style={styles.submitBtn} onPress={createLead} testID="submit-lead">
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
            <TextInput style={styles.formInput} value={contactForm.name} onChangeText={v => setContactForm({ ...contactForm, name: v })} autoCapitalize="characters" testID="contact-name" />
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
            <TouchableOpacity style={styles.submitBtn} onPress={createContact} testID="submit-contact">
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
            <TouchableOpacity style={styles.submitBtn} onPress={setFollowUp} testID="submit-followup">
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

      {/* Lead Detail Modal — qualification, store hand-off, store progress, designs */}
      <Modal visible={!!detailLead} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '90%' }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle} numberOfLines={1}>{detailLead?.title || 'Lead'}</Text>
              <TouchableOpacity onPress={() => setDetailLead(null)} testID="crm-detail-close"><Ionicons name="close" size={24} color={Colors.textSecondary} /></TouchableOpacity>
            </View>
            {detailLead && (
            <ScrollView nestedScrollEnabled>
              {/* Score + status */}
              <View style={styles.detailTopRow}>
                <View style={[styles.detailScore, { borderColor: scoreColor(detailLead.lead_score || 0) }]}>
                  <Text style={[styles.detailScoreNum, { color: scoreColor(detailLead.lead_score || 0) }]}>{detailLead.lead_score || 0}</Text>
                  <Text style={styles.detailScoreLbl}>{detailLead.lead_score_override ? 'Manual' : 'Auto'} score</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={[styles.stageBadge, { backgroundColor: STAGE_COLORS[detailLead.stage] || '#888', alignSelf: 'flex-start' }]}><Text style={styles.stageBadgeText}>{STAGE_FULL[detailLead.stage] || detailLead.stage}</Text></View>
                  <Text style={styles.detailMeta}>{detailLead.contact_name}{detailLead.contact_phone ? ` · ${detailLead.contact_phone}` : ''}</Text>
                  <Text style={styles.detailMeta}>Owner: {detailLead.assigned_to_name || 'Unassigned'}{detailLead.branch ? ` · ${detailLead.branch}` : ''}</Text>
                  <Text style={styles.detailMeta}>Source: {detailLead.source || '-'}</Text>
                </View>
              </View>

              {/* Change status */}
              <Text style={styles.detailSectionTitle}>Change Status</Text>
              <View style={styles.chipRow}>
                {(config?.lead_stages || []).filter((s: string) => s !== detailLead.stage).map((s: string) => (
                  <TouchableOpacity key={s} onPress={() => updateLeadStage(detailLead.lead_id, s)} style={[styles.stageChip, { borderColor: STAGE_COLORS[s] }]} testID={`crm-detail-stage-${s}`}>
                    <Text style={[styles.stageChipText, { color: STAGE_COLORS[s] }]}>{stageLabel(s)}</Text>
                  </TouchableOpacity>
                ))}
              </View>

              {/* Transfer to store */}
              <Text style={styles.detailSectionTitle}><Ionicons name="storefront-outline" size={13} color={Colors.primary} /> Store Hand-off {detailLead.transfer?.transferred ? '· Transferred' : '· Not transferred'}</Text>
              {detailLead.transfer?.transferred && (
                <Text style={styles.detailMeta}>To {detailLead.transfer.transferred_to_branch || detailLead.branch}{detailLead.transfer.transferred_by_name ? ` by ${detailLead.transfer.transferred_by_name}` : ''} · {fmtDateDMY(detailLead.transfer.transferred_at)}</Text>
              )}
              <Text style={styles.detailMini}>Store</Text>
              <View style={styles.chipRow}>
                {branches.map((b: any) => (
                  <TouchableOpacity key={b.branch_id} onPress={() => { setTransferBranch(b.branch_id); setTransferAssignee(null); loadLeadStaff(b.branch_id); }} style={[styles.chip, transferBranch === b.branch_id && styles.chipActive]} testID={`crm-transfer-branch-${b.branch_id}`}>
                    <Text style={[styles.chipText, transferBranch === b.branch_id && { color: '#fff' }]}>{b.name}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={styles.detailMini}>Store Executive</Text>
              {leadStaffLoading ? <Text style={styles.detailMeta}>Loading staff…</Text> : (
                <View style={styles.chipRow}>
                  {leadStaff.map((s: any) => (
                    <TouchableOpacity key={s.employee_id} onPress={() => setTransferAssignee(s)} style={[styles.chip, transferAssignee?.employee_id === s.employee_id && styles.chipActive]} testID={`crm-transfer-assignee-${s.employee_id}`}>
                      <Text style={[styles.chipText, transferAssignee?.employee_id === s.employee_id && { color: '#fff' }]}>{s.name}</Text>
                    </TouchableOpacity>
                  ))}
                  {leadStaff.length === 0 && <Text style={styles.detailMeta}>Pick a store to load staff.</Text>}
                </View>
              )}
              <TouchableOpacity style={styles.transferBtn} onPress={() => transferLead(detailLead.lead_id, transferBranch, transferAssignee?.employee_id, transferAssignee?.name)} testID="crm-transfer-confirm">
                <Ionicons name="swap-horizontal" size={15} color="#fff" />
                <Text style={styles.transferBtnText}>{detailLead.transfer?.transferred ? 'Re-transfer to Store' : 'Transfer to Store'}</Text>
              </TouchableOpacity>

              {/* Store progress */}
              <Text style={styles.detailSectionTitle}>Store Progress</Text>
              <View style={styles.chipRow}>
                {STORE_STAGE_ORDER.map((ss) => {
                  const on = detailLead.store_stage === ss;
                  return (
                    <TouchableOpacity key={ss} onPress={() => setStoreStage(detailLead.lead_id, ss)} style={[styles.chip, on && { backgroundColor: '#10B981', borderColor: '#10B981' }]} testID={`crm-store-stage-${ss}`}>
                      <Text style={[styles.chipText, on && { color: '#fff' }]}>{STORE_STAGE_LABELS[ss]}</Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              {/* Qualification */}
              {detailLead.qualification && (
                <>
                  <Text style={styles.detailSectionTitle}>Jewelry Qualification</Text>
                  {(() => {
                    const q = detailLead.qualification || {};
                    const rows: [string, string][] = [];
                    const push = (l: string, v: any) => { const val = Array.isArray(v) ? v.join(', ') : v; if (val) rows.push([l, String(val)]); };
                    push('Jewelry Type', q.jewelry_type); push('Product', q.product_category); push('Budget', q.budget_range);
                    push('Timeline', q.purchase_timeline); push('Customer', q.customer_type); push('Occasion', q.occasion);
                    push('Metal', q.preferred_metal); push('Purity', q.preferred_purity); push('Contact time', q.preferred_contact_time);
                    push('Contact via', q.preferred_contact_method); push('Language', q.preferred_language);
                    push('Investment plan', q.has_investment_plan); push('Wants designs', q.wants_us_to_send_designs);
                    push('Design pref', q.design_preference); push('Notes', q.special_notes);
                    return rows.length ? rows.map(([l, v]) => (
                      <View key={l} style={styles.qualDetailRow}><Text style={styles.qualDetailKey}>{l}</Text><Text style={styles.qualDetailVal}>{v}</Text></View>
                    )) : <Text style={styles.detailMeta}>No qualification captured yet.</Text>;
                  })()}
                </>
              )}

              {/* Attachments */}
              <Text style={styles.detailSectionTitle}><Ionicons name="images-outline" size={13} color={Colors.primary} /> Customer Designs</Text>
              <View style={styles.attachThumbRow}>
                {(detailLead.attachments || []).map((a: any) => (
                  <TouchableOpacity key={a.attachment_id} onPress={() => Linking.openURL(authedUrl(attUrl(a.url)))} testID={`crm-attach-${a.attachment_id}`}>
                    <Image source={{ uri: authedUrl(attUrl(a.url)) }} style={styles.attachThumb} />
                  </TouchableOpacity>
                ))}
                {(detailLead.design_links || []).map((u: string, i: number) => (
                  <TouchableOpacity key={'lnk' + i} onPress={() => Linking.openURL(u)} style={styles.linkChip} testID={`crm-attach-link-${i}`}>
                    <Ionicons name="link-outline" size={13} color="#4361EE" />
                    <Text style={styles.linkChipText} numberOfLines={1}>{u.replace(/^https?:\/\//, '')}</Text>
                  </TouchableOpacity>
                ))}
                {!(detailLead.attachments || []).length && !(detailLead.design_links || []).length && <Text style={styles.detailMeta}>No photos or links yet.</Text>}
              </View>
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 6 }}>
                <TouchableOpacity style={styles.uploadBtn} onPress={() => uploadLeadPhoto(detailLead.lead_id)} testID="crm-upload-photo">
                  <Ionicons name="cloud-upload-outline" size={14} color="#fff" />
                  <Text style={styles.uploadBtnText}>Upload Photo</Text>
                </TouchableOpacity>
              </View>
              <View style={{ flexDirection: 'row', gap: 8, marginTop: 8, alignItems: 'center' }}>
                <TextInput style={[styles.formInput, { flex: 1, marginBottom: 0 }]} value={detailLinkText} onChangeText={setDetailLinkText} placeholder="Paste design link (URL)" testID="crm-detail-link-input" />
                <TouchableOpacity style={styles.addLinkBtn} onPress={() => { addLeadLink(detailLead.lead_id, detailLinkText); setDetailLinkText(''); }} testID="crm-detail-add-link">
                  <Text style={styles.uploadBtnText}>Add</Text>
                </TouchableOpacity>
              </View>

              {/* Status history */}
              {(detailLead.status_history || []).length > 0 && (
                <>
                  <Text style={styles.detailSectionTitle}>Status History</Text>
                  {(detailLead.status_history || []).slice().reverse().map((h: any, i: number) => (
                    <View key={i} style={styles.histRow}>
                      <Text style={styles.histTo}>{h.to_label || h.to_stage}{h.from_label ? `  ← ${h.from_label}` : ''}</Text>
                      <Text style={styles.histMeta}>{(h.changed_by_name || h.changed_by || '')} · {fmtDateDMY(h.changed_at)}{h.reason ? ` · ${h.reason}` : ''}</Text>
                    </View>
                  ))}
                </>
              )}
              <View style={{ height: 20 }} />
            </ScrollView>
            )}
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

// ===== DASHBOARD =====
function OccasionRow({ x, onMark, onCallOutcome }: { x: any; onMark?: (id: string, otype: string, wished: boolean, channel: string) => void; onCallOutcome?: (x: any) => void }) {
  const isB = x.occasion_type === 'birthday';
  const col = isB ? '#8B5CF6' : '#EC4899';
  return (
    <View style={[styles.occRow, x.wished && { backgroundColor: '#F0FDF4' }]} testID={`crm-occasion-row-${x.contact_id}`}>
      <View style={{ flex: 1 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap' }}>
          <Text style={styles.occName} numberOfLines={1}>{x.name || '-'}</Text>
          {x.vip_tier === 'Elite' ? (
            <View style={[styles.occTier, { backgroundColor: '#FEF3C7', borderColor: '#FCD34D' }]} testID="crm-tier-elite"><Ionicons name="ribbon" size={9} color="#B45309" /><Text style={[styles.occTierTxt, { color: '#B45309' }]}>Elite</Text></View>
          ) : x.vip_tier === 'VIP' ? (
            <View style={[styles.occTier, { backgroundColor: '#EDE9FE', borderColor: '#C4B5FD' }]} testID="crm-tier-vip"><Ionicons name="star" size={9} color="#6D28D9" /><Text style={[styles.occTierTxt, { color: '#6D28D9' }]}>VIP</Text></View>
          ) : null}
          {x.total_value > 0 ? (
            <View style={[styles.occTier, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID={`crm-spend-chip-${x.contact_id}`}><Ionicons name="wallet" size={9} color="#047857" /><Text style={[styles.occTierTxt, { color: '#047857' }]}>AED {Number(x.total_value).toLocaleString()} · {x.total_purchases || 0} visit{(x.total_purchases || 0) === 1 ? '' : 's'}</Text></View>
          ) : null}
          {x.is_priority_wish ? (
            <View style={[styles.occTier, { backgroundColor: '#FDF2F8', borderColor: '#FBCFE8' }]} testID={`crm-priority-tag-${x.contact_id}`}><Ionicons name="sparkles" size={9} color="#BE185D" /><Text style={[styles.occTierTxt, { color: '#BE185D' }]}>Priority</Text></View>
          ) : null}
          {!x.wished && x.attempt_count > 0 ? (
            <View style={[styles.occTier, { backgroundColor: '#FFF7ED', borderColor: '#FED7AA' }]} testID={`crm-tried-tag-${x.contact_id}`}><Ionicons name="close-circle" size={9} color="#C2410C" /><Text style={[styles.occTierTxt, { color: '#C2410C' }]}>Tried {x.attempt_count}× · no answer</Text></View>
          ) : null}
        </View>
        {x.wished ? <Text style={styles.occWished} numberOfLines={1}>✓ Wished{x.wished_by_name ? ' by ' + x.wished_by_name : ''}</Text> : null}
        <Text style={styles.occMeta} numberOfLines={1}>{x.branch || '—'}{x.nationality ? ' · ' + x.nationality : (x.city ? ' · ' + x.city : '')}{x.phone ? ' · ' : ''}{x.phone ? <Text style={styles.occPhoneHidden}>tap Call/Wish to reveal</Text> : null}</Text>
      </View>
      <View style={[styles.occBadge, { backgroundColor: col + '22' }]}>
        <Ionicons name={isB ? 'gift' : 'heart'} size={11} color={col} />
        <Text style={[styles.occBadgeText, { color: col }]}>{isB ? 'Birthday' : 'Anniversary'}</Text>
      </View>
      <View style={{ alignItems: 'flex-end', marginLeft: 8, minWidth: 58 }}>
        <Text style={[styles.occWhen, { color: x.days_until === 0 ? '#DC2626' : '#B45309' }]}>{x.when}</Text>
        {x.phone ? (
          <View style={{ flexDirection: 'row', gap: 4, marginTop: 4 }}>
            <TouchableOpacity onPress={() => { if (onCallOutcome) { onCallOutcome(x); } else { Linking.openURL('tel:' + (x.phone || '').replace(/[^\d+]/g, '')); } }} style={styles.occCallBtn} testID={`crm-occasion-call-${x.contact_id}`}>
              <Ionicons name="call" size={11} color="#fff" />
              <Text style={styles.occWishText}>Call</Text>
            </TouchableOpacity>
            <TouchableOpacity onPress={() => { openWhatsApp(x.phone, x.wish_message); }} style={styles.occWishBtn} testID={`crm-occasion-wa-${x.contact_id}`}>
              <Ionicons name="logo-whatsapp" size={11} color="#fff" />
              <Text style={styles.occWishText}>Wish</Text>
            </TouchableOpacity>
          </View>
        ) : null}
        <TouchableOpacity onPress={() => onMark && onMark(x.contact_id, x.occasion_type, !x.wished, 'manual')} style={[styles.occMarkBtn, x.wished && styles.occMarkBtnOn]} testID={`crm-occasion-wished-${x.contact_id}`}>
          <Ionicons name="checkmark" size={11} color={x.wished ? '#fff' : '#16A34A'} />
          <Text style={[styles.occMarkText, x.wished && { color: '#fff' }]}>{x.wished ? 'Wished' : 'Mark'}</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

function OccasionsPanel({ data, onViewAll, onMark }: { data: any; onViewAll: () => void; onMark?: any }) {
  const today = data?.today || [];
  const up = data?.upcoming || [];
  if (today.length === 0 && up.length === 0) return null;
  const rows = today.concat(up).slice(0, 5);
  const extra = (today.length + up.length) - rows.length;
  return (
    <View style={styles.occPanel} testID="crm-occasions-panel">
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <Ionicons name="gift" size={18} color="#A855F7" />
          <Text style={styles.occTitle}>Reach out today</Text>
        </View>
        <TouchableOpacity onPress={onViewAll} testID="crm-occasions-viewall"><Text style={styles.occViewAll}>View all →</Text></TouchableOpacity>
      </View>
      <Text style={styles.occSub}>Customer birthdays & anniversaries today and the next 7 days — send a wish.</Text>
      {rows.map((x: any, i: number) => <OccasionRow key={`${x.contact_id}-${x.occasion_type}-${i}`} x={x} onMark={onMark} />)}
      {extra > 0 && <Text style={styles.occMore}>+{extra} more</Text>}
    </View>
  );
}

function WishingReportCard({ today }: { today: any[] }) {
  if (!today || !today.length) return null;
  const stores: Record<string, { total: number; wished: number; pending: number; wishers: Record<string, number> }> = {};
  today.forEach((x: any) => {
    const b = x.branch || '—';
    const s = stores[b] || (stores[b] = { total: 0, wished: 0, pending: 0, wishers: {} });
    s.total++;
    if (x.wished) { s.wished++; const w = x.wished_by_name || '—'; s.wishers[w] = (s.wishers[w] || 0) + 1; }
    else s.pending++;
  });
  const branches = Object.keys(stores).sort();
  const totWished = today.filter((x: any) => x.wished).length;
  return (
    <View style={styles.wishRptCard} testID="crm-wishing-report-card">
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 8 }}>
        <View style={{ flex: 1, paddingRight: 8 }}>
          <Text style={styles.wishRptTitle}><Ionicons name="clipboard" size={15} color="#9D174D" /> Daily Wishing Report</Text>
          <Text style={styles.wishRptSub}>Did we wish everyone today? By store. Directors also get this by email each evening.</Text>
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <Text style={styles.wishRptBig} testID="crm-wish-total">{totWished}/{today.length}</Text>
          <Text style={styles.wishRptBigLbl}>WISHED</Text>
        </View>
      </View>
      {branches.map((b) => {
        const s = stores[b];
        const pct = s.total ? Math.round(s.wished / s.total * 100) : 0;
        const col = pct >= 90 ? '#16A34A' : (pct >= 50 ? '#D97706' : '#DC2626');
        const wishers = Object.keys(s.wishers).map((k) => `${k} (${s.wishers[k]})`).join(', ');
        return (
          <View key={b} style={styles.wishRptRow} testID={`crm-wish-store-${b.replace(/\s+/g, '_')}`}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <Text style={styles.wishRptStore}>{b}{s.pending === 0 ? ' ✓' : ''}</Text>
              <Text style={[styles.wishRptCount, { color: col }]}>{s.wished}/{s.total} · {pct}%{s.pending ? ` · ${s.pending} pending` : ''}</Text>
            </View>
            <View style={styles.wishRptBarBg}><View style={[styles.wishRptBarFill, { width: `${pct}%`, backgroundColor: col }]} /></View>
            {wishers ? <Text style={styles.wishRptWishers}>Wished by: {wishers}</Text> : null}
          </View>
        );
      })}
    </View>
  );
}

function WisherLeaderboard({ data }: { data: any }) {
  const rows = data?.wishers || [];
  if (!rows.length) return null;
  return (
    <View style={styles.wisherCard} testID="crm-wisher-lb-card">
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', marginBottom: 4 }}>
        <Text style={styles.wisherTitle}><Ionicons name="trophy" size={13} color="#D4AF37" /> Wisher Leaderboard · {crmMonthLabel(data?.month)}</Text>
        <Text style={styles.wisherSub}>{data?.totals?.on_time || 0} on-time of {data?.totals?.wished || 0}</Text>
      </View>
      {rows.map((r: any) => (
        <View key={r.by || r.rank} style={styles.wisherRow} testID={`crm-wisher-row-${r.by || r.rank}`}>
          <Text style={styles.wisherRank}>{r.rank === 1 ? '🥇' : r.rank === 2 ? '🥈' : r.rank === 3 ? '🥉' : '#' + r.rank}</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.wisherName} numberOfLines={1}>{r.by_name}</Text>
            {r.branches && r.branches.length ? <Text style={styles.wisherBranch} numberOfLines={1}>{r.branches.join(', ')}</Text> : null}
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <View style={styles.wisherPill}><Text style={styles.wisherPillTxt}>{r.on_time} on-time</Text></View>
            <Text style={styles.wisherMeta}>{r.total} total · {r.on_time_pct}%{r.late > 0 ? ` · ${r.late} late` : ''}</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

function OccasionsView({ data, onMark, needsOnly, onToggleNeeds, onBulkWish, vipOnly, onToggleVip, missed, onCallOutcome, wisherLb, nudge }: { data: any; onMark?: any; needsOnly?: boolean; onToggleNeeds?: () => void; onBulkWish?: () => void; vipOnly?: boolean; onToggleVip?: () => void; missed?: any; onCallOutcome?: (x: any) => void; wisherLb?: any; nudge?: any }) {
  const today = data?.today || [];
  const up = data?.upcoming || [];
  const wished = data?.today_wished || 0;
  const pending = data?.today_pending ?? today.length;
  const vipF = (arr: any[]) => vipOnly ? arr.filter((x: any) => (x.vip_tier || '').trim()) : arr;
  const todayShown = vipF(needsOnly ? today.filter((x: any) => !x.wished) : today);
  const upShown = vipF(up);
  const missedShown = vipF((missed?.missed || []) as any[]);
  return (
    <View style={styles.section} testID="crm-occasions-view">
      {nudge?.total > 0 && (nudge?.escalation_active || nudge?.nudge_active) ? (
        <View style={nudge?.escalation_active ? styles.escBanner : styles.nudgeBanner} testID={nudge?.escalation_active ? 'crm-wisher-escalation' : 'crm-wisher-nudge'}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 7, marginBottom: 4 }}>
            <Ionicons name={nudge?.escalation_active ? 'alert-circle' : 'notifications'} size={15} color={nudge?.escalation_active ? '#B91C1C' : '#B45309'} />
            <Text style={nudge?.escalation_active ? styles.escTitle : styles.nudgeTitle}>
              {nudge?.escalation_active
                ? `Escalation — ${nudge.total} VIP/Elite still unwished at 6 PM`
                : `Wisher nudge — ${nudge.total} VIP/Elite still to wish today`}
            </Text>
          </View>
          <Text style={nudge?.escalation_active ? styles.escSub : styles.nudgeSub}>
            {nudge?.escalation_active ? 'Store directors have been alerted. ' : ''}Please reach out before end of day: {(nudge.items || []).slice(0, 6).map((x: any) => x.name).join(', ')}{(nudge.items || []).length > 6 ? ` +${nudge.items.length - 6} more` : ''}
          </Text>
        </View>
      ) : null}
      <View style={styles.occHeaderCard}>
        <Text style={styles.occTitle}><Ionicons name="gift" size={16} color="#A855F7" /> Reach out today</Text>
        <Text style={styles.occSub}>Numbers stay hidden — tap Call or Wish to reach them. Calling/WhatsApp never marks the wish; tap the green Mark tick only once you've actually wished them.</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 8, flexWrap: 'wrap' }}>
          <Text style={{ fontSize: 12, fontWeight: '700', color: '#16A34A' }} testID="crm-occ-wished-count">{wished} wished</Text>
          <Text style={{ fontSize: 12, fontWeight: '700', color: '#DC2626' }} testID="crm-occ-pending-count">{pending} pending</Text>
          <TouchableOpacity onPress={onToggleVip} style={[styles.occFilterChip, vipOnly && { backgroundColor: '#FEF3C7', borderColor: '#B45309' }]} testID="crm-occ-vip-toggle">
            <Ionicons name="ribbon" size={11} color={vipOnly ? '#B45309' : '#64748B'} />
            <Text style={[styles.occFilterChipText, vipOnly && { color: '#B45309' }]}>{vipOnly ? 'VIP/Elite ✓' : 'VIP/Elite only'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={onToggleNeeds} style={[styles.occFilterChip, needsOnly && { backgroundColor: '#FEF2F2', borderColor: '#DC2626' }]} testID="crm-occ-needs-toggle">
            <Text style={[styles.occFilterChipText, needsOnly && { color: '#DC2626' }]}>{needsOnly ? 'Needs greeting ✓' : 'Needs greeting only'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={onBulkWish} style={styles.bulkWishBtn} testID="crm-bulk-wish-btn">
            <Ionicons name="logo-whatsapp" size={13} color="#fff" />
            <Text style={styles.bulkWishText}>Bulk Wish</Text>
          </TouchableOpacity>
        </View>
      </View>
      <WishingReportCard today={today} />
      <WisherLeaderboard data={wisherLb} />
      {missedShown.length > 0 ? (
        <View style={styles.missedCard} testID="crm-missed-card">
          <Text style={styles.missedTitle}><Ionicons name="time" size={13} color="#B45309" /> Missed — wish belatedly ({missedShown.length})</Text>
          <Text style={styles.missedSub}>Birthdays/anniversaries in the last few days no one wished yet.</Text>
          {missedShown.map((x: any, i: number) => <OccasionRow key={`m${x.contact_id}${i}`} x={x} onMark={onMark} onCallOutcome={onCallOutcome} />)}
        </View>
      ) : null}
      <Text style={styles.occSectionLabel}>Today ({todayShown.length}{needsOnly ? ' pending' : ''}{vipOnly ? ' VIP/Elite' : ''})</Text>
      {todayShown.length === 0 ? <Text style={styles.emptyText}>{vipOnly && today.length ? 'No VIP/Elite customers to wish today.' : (needsOnly && today.length ? 'All done — everyone today has been wished! 🎉' : 'No birthdays or anniversaries today.')}</Text> : todayShown.map((x: any, i: number) => <OccasionRow key={`t${x.contact_id}${i}`} x={x} onMark={onMark} onCallOutcome={onCallOutcome} />)}
      <Text style={[styles.occSectionLabel, { marginTop: 16 }]}>Next 7 days ({upShown.length}{vipOnly ? ' VIP/Elite' : ''})</Text>
      {upShown.length === 0 ? <Text style={styles.emptyText}>{vipOnly && up.length ? 'No VIP/Elite customers coming up in the next 7 days.' : 'Nothing coming up in the next 7 days.'}</Text> : upShown.map((x: any, i: number) => <OccasionRow key={`u${x.contact_id}${i}`} x={x} onMark={onMark} onCallOutcome={onCallOutcome} />)}
      <View style={{ height: 60 }} />
    </View>
  );
}

function crmMoney(v: number) { return 'AED ' + Math.round(v || 0).toLocaleString(); }
function crmMonthLabel(m?: string) { if (!m) return ''; const p = m.split('-'); const names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']; return (names[parseInt(p[1], 10) - 1] || '') + ' ' + p[0]; }

function VipLeaderboardPanel({ lb, onNavMonth }: { lb: any; onNavMonth?: (d: number) => void }) {
  if (!lb || !(lb.stores && lb.stores.length)) return null;
  return (
    <View style={styles.vipLbCard} testID="crm-vip-lb-panel">
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexWrap: 'wrap', gap: 6 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <Ionicons name="trophy" size={18} color="#D4AF37" />
          <Text style={styles.vipLbTitle}>Store VIP Leaderboard</Text>
        </View>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <TouchableOpacity onPress={() => onNavMonth && onNavMonth(-1)} style={styles.vipLbNavBtn} testID="crm-viplb-prev"><Text style={styles.vipLbNavTxt}>‹</Text></TouchableOpacity>
          <Text style={styles.vipLbMonth} testID="crm-viplb-month">{crmMonthLabel(lb.month)}</Text>
          <TouchableOpacity onPress={() => onNavMonth && onNavMonth(1)} style={styles.vipLbNavBtn} testID="crm-viplb-next"><Text style={styles.vipLbNavTxt}>›</Text></TouchableOpacity>
        </View>
      </View>
      <Text style={styles.vipLbSub}>Ranked by new-active VIPs in {crmMonthLabel(lb.month)}, then all-time VIP count.</Text>
      {lb.stores.map((s: any, i: number) => (
        <View key={s.branch} style={styles.vipLbRow} testID={`crm-viplb-store-${(s.branch || '').replace(/\s+/g, '_')}`}>
          <Text style={styles.vipLbRank}>{i + 1}</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.vipLbStore}>{s.branch || '—'}</Text>
            <Text style={styles.vipLbMeta}>{s.vip_count} VIP · {s.elite_count} Elite · {crmMoney(s.total_value)}</Text>
          </View>
          <View style={[styles.vipLbMonthBadge, s.month_count > 0 ? { backgroundColor: '#16A34A' } : { backgroundColor: '#E5E7EB' }]}>
            <Text style={[styles.vipLbMonthBadgeTxt, s.month_count > 0 ? { color: '#fff' } : { color: '#6B7280' }]}>+{s.month_count}</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

function MilestonesPanel({ ms, onLogFollowup }: { ms: any; onLogFollowup?: (id: string, name: string) => void }) {
  if (!ms || !(ms.milestones && ms.milestones.length)) return null;
  return (
    <View style={styles.milestoneCard} testID="crm-milestones-panel">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 6 }}>
        <Ionicons name="ribbon" size={18} color="#059669" />
        <Text style={styles.milestoneTitle}>{ms.total} near the next VIP tier</Text>
      </View>
      <Text style={styles.milestoneSub}>Within {crmMoney(ms.gap)} of the next tier — one more purchase gets them there.</Text>
      {ms.milestones.slice(0, 6).map((m: any) => (
        <View key={m.contact_id} style={styles.milestoneRow} testID={`crm-milestone-row-${m.contact_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.milestoneName} numberOfLines={1}>{m.name}{m.has_followup ? '  ✓' : ''}</Text>
            <Text style={styles.milestoneMeta} numberOfLines={1}>{crmMoney(m.total_value)} → {m.next_tier} · {crmMoney(m.gap)} to go</Text>
          </View>
          <TouchableOpacity onPress={() => onLogFollowup && onLogFollowup(m.contact_id, m.name)} style={styles.followupBtn} testID={`crm-followup-btn-${m.contact_id}`}>
            <Ionicons name="clipboard" size={15} color="#065F46" />
          </TouchableOpacity>
          {m.phone ? (
            <TouchableOpacity onPress={() => openWhatsApp(m.phone, '')} style={styles.milestoneWaBtn} testID={`crm-milestone-wa-${m.contact_id}`}>
              <Ionicons name="logo-whatsapp" size={16} color="#fff" />
            </TouchableOpacity>
          ) : null}
        </View>
      ))}
      {ms.milestones.length > 6 && <Text style={styles.milestoneMore}>+{ms.milestones.length - 6} more</Text>}
    </View>
  );
}

function FollowupsDuePanel({ fd, onDone }: { fd: any; onDone?: (id: string) => void }) {
  if (!fd || !(fd.due && fd.due.length)) return null;
  return (
    <View style={styles.followDueCard} testID="crm-followups-due-panel">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 6 }}>
        <Ionicons name="notifications" size={18} color="#2563EB" />
        <Text style={styles.followDueTitle}>{fd.total} follow-up{fd.total > 1 ? 's' : ''} due today</Text>
      </View>
      <Text style={styles.followDueSub}>Reminders you set — reach out, then mark done.</Text>
      {fd.due.slice(0, 8).map((m: any) => (
        <View key={m.contact_id} style={styles.followDueRow} testID={`crm-followup-due-${m.contact_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.followDueName} numberOfLines={1}>{m.name}</Text>
            {m.note ? <Text style={styles.followDueNote} numberOfLines={1}>{m.note}</Text> : null}
            <Text style={[styles.followDueDate, m.overdue && { color: '#DC2626' }]}>{m.overdue ? 'Overdue · ' : ''}{m.next_followup}</Text>
          </View>
          {m.phone ? (
            <TouchableOpacity onPress={() => openWhatsApp(m.phone, '')} style={styles.followDueWa} testID={`crm-followup-wa-${m.contact_id}`}>
              <Ionicons name="logo-whatsapp" size={16} color="#fff" />
            </TouchableOpacity>
          ) : null}
          <TouchableOpacity onPress={() => onDone && onDone(m.contact_id)} style={styles.followDueDone} testID={`crm-followup-done-${m.contact_id}`}>
            <Text style={styles.followDueDoneTxt}>Done</Text>
          </TouchableOpacity>
        </View>
      ))}
      {fd.due.length > 8 && <Text style={styles.milestoneMore}>+{fd.due.length - 8} more</Text>}
    </View>
  );
}

function TierChangesPanel({ tc, onAck }: { tc: any; onAck?: (key?: string) => void }) {
  if (!tc || !(tc.changes && tc.changes.length)) return null;
  return (
    <View style={styles.tierCard} testID="crm-tier-changes-panel">
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flex: 1 }}>
          <Ionicons name="trending-up" size={18} color="#DB2777" />
          <Text style={styles.tierTitle}>{tc.changes.length} new tier upgrade{tc.changes.length > 1 ? 's' : ''}</Text>
        </View>
        <TouchableOpacity onPress={() => onAck && onAck()} style={styles.tierAckAll} testID="crm-tier-ack-all"><Text style={styles.tierAckAllTxt}>Dismiss all</Text></TouchableOpacity>
      </View>
      <Text style={styles.tierSub}>Customers who crossed into a higher tier after the latest sales upload.</Text>
      {tc.changes.slice(0, 10).map((e: any) => (
        <View key={e.event_key} style={styles.tierRow} testID={`crm-tier-change-${e.contact_id}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.tierName} numberOfLines={1}>{e.name}</Text>
            <Text style={styles.tierMeta}>{e.branch || '—'} · {e.from_tier || '—'} → {e.to_tier} · {crmMoney(e.value)}</Text>
          </View>
          <TouchableOpacity onPress={() => onAck && onAck(e.event_key)} testID={`crm-tier-dismiss-${e.contact_id}`} style={styles.tierDismiss}><Ionicons name="close" size={16} color="#9D174D" /></TouchableOpacity>
        </View>
      ))}
    </View>
  );
}

function DashboardView({ data, followUps, idleAlerts, storeIdle, leaderboard, leads, lbPeriod, lbOffset, onSetPeriod, onNavPeriod, onGoFollowUps, onOpenLead, occasions, onGoOccasions, onMarkWished, milestones, vipLb, onNavVipLbMonth, tierChanges, onAckTier, onLogFollowup, followupsDue, onFollowupDone }: { data: any; followUps: any; idleAlerts: any[]; storeIdle: any[]; leaderboard: any; leads: any[]; lbPeriod: 'month' | 'quarter'; lbOffset: number; onSetPeriod: (p: 'month' | 'quarter') => void; onNavPeriod: (d: number) => void; onGoFollowUps: () => void; onOpenLead?: (lead: any) => void; occasions?: any; onGoOccasions?: () => void; onMarkWished?: any; milestones?: any; vipLb?: any; onNavVipLbMonth?: (d: number) => void; tierChanges?: any; onAckTier?: (key?: string) => void; onLogFollowup?: (id: string, name: string) => void; followupsDue?: any; onFollowupDone?: (id: string) => void }) {
  if (!data) return null;
  const overdueCount = followUps?.total_overdue || 0;
  const todayCount = followUps?.total_today || 0;
  const idle = idleAlerts || [];
  const sIdle = storeIdle || [];
  const stores = leaderboard?.stores || [];
  const people = leaderboard?.salespeople || [];
  // pt.131 — lead aging buckets from open leads
  const openLeads = (leads || []).filter((l: any) => !isTerminalStage(l.stage));
  const ageBuckets = [
    { key: 'fresh', label: 'Fresh', sub: '0–2d', color: '#10B981', min: 0, max: 2 },
    { key: 'watch', label: 'Watch', sub: '3–7d', color: '#F59E0B', min: 3, max: 7 },
    { key: 'aging', label: 'Aging', sub: '8–14d', color: '#F97316', min: 8, max: 14 },
    { key: 'cold', label: 'Going Cold', sub: '15+d', color: '#EF4444', min: 15, max: 999999 },
  ].map(b => ({ ...b, items: openLeads.filter((l: any) => { const d = leadAgeDays(l); return d >= b.min && d <= b.max; }).sort((a: any, c: any) => leadAgeDays(c) - leadAgeDays(a)) }));
  return (
    <View style={styles.section}>
      <View style={styles.statsRow} testID="crm-dashboard-stats">
        <View style={[styles.statCard, { borderLeftColor: '#3B82F6' }]}><Text style={styles.statVal}>{data.total_leads}</Text><Text style={styles.statLabel}>Total Leads</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#F59E0B' }]}><Text style={styles.statVal}>{data.open_leads}</Text><Text style={styles.statLabel}>Open</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#10B981' }]}><Text style={styles.statVal}>{data.won_leads}</Text><Text style={styles.statLabel}>Won</Text></View>
        <View style={[styles.statCard, { borderLeftColor: '#8B5CF6' }]}><Text style={styles.statVal}>{data.total_contacts}</Text><Text style={styles.statLabel}>Contacts</Text></View>
      </View>

      {/* Customer Master — "Reach out today" occasions panel */}
      {onGoOccasions && <OccasionsPanel data={occasions} onViewAll={onGoOccasions} onMark={onMarkWished} />}

      {/* pt.140 — Tier change alerts */}
      <TierChangesPanel tc={tierChanges} onAck={onAckTier} />

      {/* pt.141 — Follow-up reminders due */}
      <FollowupsDuePanel fd={followupsDue} onDone={onFollowupDone} />

      {/* pt.139 — Store VIP leaderboard */}
      <VipLeaderboardPanel lb={vipLb} onNavMonth={onNavVipLbMonth} />

      {/* pt.139 — Spend milestones */}
      <MilestonesPanel ms={milestones} onLogFollowup={onLogFollowup} />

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

      {/* pt.132 — Store-Idle Nudge: transferred leads stuck at a store step */}
      {sIdle.length > 0 && (
        <View style={styles.storeIdleCard} testID="crm-store-idle-alert">
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
            <Ionicons name="storefront" size={20} color="#EA580C" />
            <Text style={styles.storeIdleTitle}>{sIdle.length} lead{sIdle.length > 1 ? 's' : ''} going cold at a store</Text>
            {sIdle.filter((l: any) => l.escalated).length > 0 && (
              <View style={styles.overduePill} testID="crm-store-overdue-count"><Text style={styles.overduePillText}>{sIdle.filter((l: any) => l.escalated).length} OVERDUE</Text></View>
            )}
          </View>
          <Text style={styles.idleAlertSub}>Stuck at one store step past its limit — move them forward. OVERDUE leads (past twice the limit) auto-notify the store director.</Text>
          {sIdle.slice(0, 5).map((l: any) => (
            <TouchableOpacity key={l.lead_id} style={[styles.idleRow, l.escalated && styles.idleRowEscalated]} testID={`crm-store-idle-row-${l.lead_id}`} onPress={() => onOpenLead && onOpenLead(l)}>
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <Text style={styles.idleName} numberOfLines={1}>{l.title || l.contact_name}</Text>
                  {l.escalated && <View style={styles.overdueBadge} testID={`crm-overdue-badge-${l.lead_id}`}><Text style={styles.overdueBadgeText}>OVERDUE</Text></View>}
                </View>
                <Text style={styles.idleMeta} numberOfLines={1}>{l.store_stage_label || '-'} · {l.branch || '—'} · {l.assigned_to_name || 'Unassigned'}</Text>
              </View>
              <View style={[styles.storeIdleDaysBadge, l.escalated && { backgroundColor: '#DC2626' }]}><Text style={styles.idleDaysText}>{l.idle_days}d</Text><Text style={styles.storeIdleLimit}>limit {l.idle_threshold}d</Text></View>
            </TouchableOpacity>
          ))}
          {sIdle.length > 5 && <Text style={styles.storeIdleMore}>+{sIdle.length - 5} more</Text>}
        </View>
      )}

      {/* Follow-up Alert */}
      {(overdueCount > 0 || todayCount > 0) && (
        <TouchableOpacity style={styles.followUpAlert} onPress={onGoFollowUps} testID="followup-alert">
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

      {/* pt.130/131 — Leaderboard with Month/Quarter switch */}
      <View style={styles.lbHeaderRow}>
        <Ionicons name="trophy" size={18} color="#D4AF37" />
        <Text style={[styles.sectionTitle, { flex: 1 }]}>Leaderboard · Won</Text>
      </View>
      <View style={styles.lbControls}>
        <View style={styles.lbToggle}>
          {(['month', 'quarter'] as const).map(p => (
            <TouchableOpacity key={p} onPress={() => onSetPeriod(p)} style={[styles.lbToggleBtn, lbPeriod === p && styles.lbToggleBtnActive]} testID={`crm-lb-${p}`}>
              <Text style={[styles.lbToggleText, lbPeriod === p && { color: '#fff' }]}>{p === 'month' ? 'Month' : 'Quarter'}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <View style={styles.lbNav}>
          <TouchableOpacity onPress={() => onNavPeriod(-1)} style={styles.lbNavBtn} testID="crm-lb-prev"><Ionicons name="chevron-back" size={16} color={Colors.text} /></TouchableOpacity>
          <Text style={styles.lbNavLabel} testID="crm-lb-label">{leaderboard?.label || leaderboard?.month || '—'}</Text>
          <TouchableOpacity onPress={() => onNavPeriod(1)} disabled={lbOffset >= 0} style={[styles.lbNavBtn, lbOffset >= 0 && { opacity: 0.4 }]} testID="crm-lb-next"><Ionicons name="chevron-forward" size={16} color={Colors.text} /></TouchableOpacity>
        </View>
      </View>
      {stores.length === 0 ? (
        <Text style={styles.emptyText}>No leads won in this period.</Text>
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

      {/* pt.131 — Lead Aging Board: open leads by how long they've been open */}
      <View style={[styles.lbHeaderRow, { marginTop: 18 }]}>
        <Ionicons name="hourglass-outline" size={18} color="#F59E0B" />
        <Text style={styles.sectionTitle}>Lead Aging</Text>
      </View>
      {openLeads.length === 0 ? (
        <Text style={styles.emptyText}>No open leads.</Text>
      ) : (
        <View style={styles.ageRow}>
          {ageBuckets.map(b => (
            <View key={b.key} style={[styles.ageCol, { borderTopColor: b.color }]} testID={`crm-aging-col-${b.key}`}>
              <Text style={[styles.ageCount, { color: b.color }]}>{b.items.length}</Text>
              <Text style={styles.ageLabel}>{b.label}</Text>
              <Text style={styles.ageSub}>{b.sub}</Text>
            </View>
          ))}
        </View>
      )}
      {ageBuckets.filter(b => (b.key === 'aging' || b.key === 'cold') && b.items.length > 0).map(b => (
        <View key={'list-' + b.key} style={{ marginTop: 8 }}>
          <Text style={[styles.lbGroupLabel, { color: b.color }]}>{b.label} ({b.sub})</Text>
          {b.items.slice(0, 6).map((l: any) => (
            <View key={l.lead_id} style={styles.idleRow} testID={`crm-aging-lead-${l.lead_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={styles.idleName} numberOfLines={1}>{l.title || l.contact_name}</Text>
                <Text style={styles.idleMeta} numberOfLines={1}>{(l.assigned_to_name || 'Unassigned')} · {l.branch || '—'}</Text>
              </View>
              <View style={[styles.idleDaysBadge, { backgroundColor: b.color }]}><Text style={styles.idleDaysText}>{leadAgeDays(l)}d open</Text></View>
            </View>
          ))}
        </View>
      ))}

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
          <Text style={styles.pipelineStage}>{STAGE_FULL[stage] || stageLabel(stage)}</Text>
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
function PurchaseTrend({ pt }: { pt: any }) {
  if (!pt || !(pt.monthly && pt.monthly.length)) return null;
  const months = pt.monthly || [];
  const maxV = Math.max(...months.map((m: any) => m.value || 0), 0);
  const mlabels = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];
  const ty = pt.this_year || 0, ly = pt.last_year || 0;
  const delta = ly > 0 ? Math.round(((ty - ly) / ly) * 100) : (ty > 0 ? 100 : 0);
  const dcol = delta >= 0 ? '#16A34A' : '#DC2626';
  return (
    <View style={styles.trendBox} testID="crm-purchase-trend">
      <Text style={styles.trendTitle}>Purchase Trend ({pt.monthly_year || ''})</Text>
      <View style={styles.trendBars}>
        {months.map((m: any, i: number) => {
          const v = m.value || 0;
          const h = maxV > 0 ? Math.max(3, Math.round((Math.max(v, 0) / maxV) * 56)) : 3;
          return (
            <View key={i} style={styles.trendBarCol}>
              <View style={[styles.trendBar, { height: h, backgroundColor: v > 0 ? Colors.primary : '#E5E7EB' }]} />
              <Text style={styles.trendBarLabel}>{mlabels[i]}</Text>
            </View>
          );
        })}
      </View>
      <View style={styles.trendStatsRow}>
        <View style={styles.trendStat}><Text style={styles.trendStatLbl}>{pt.this_year_label || 'This yr'}</Text><Text style={styles.trendStatVal}>AED {Math.round(ty).toLocaleString()}</Text></View>
        <View style={styles.trendStat}><Text style={styles.trendStatLbl}>{pt.last_year_label || 'Last yr'}</Text><Text style={styles.trendStatVal}>AED {Math.round(ly).toLocaleString()}</Text></View>
        <View style={styles.trendStat}><Text style={styles.trendStatLbl}>YoY</Text><Text style={[styles.trendStatVal, { color: dcol }]}>{delta >= 0 ? '+' : ''}{delta}%</Text></View>
      </View>
    </View>
  );
}

function ContactDetailModal({ detail, onClose }: { detail: any; onClose: () => void }) {
  if (!detail) return null;
  const c = detail.contact || {};
  const ps = detail.purchase_summary || {};
  return (
    <Modal visible={!!detail} transparent animationType="slide">
      <View style={styles.modalOverlay}>
        <View style={[styles.modalContent, { maxHeight: '85%' }]}>
          <View style={styles.modalHeader}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flex: 1 }}>
              <Text style={styles.modalTitle}>{c.name}</Text>
              {c.vip_tier ? <View style={styles.vipBadge} testID="crm-detail-vip-badge"><Text style={styles.vipBadgeText}>★ {c.vip_tier}</Text></View> : null}
            </View>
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
                <View style={styles.purchaseSummary} testID="purchase-summary">
                  <View style={styles.purchaseStat}><Text style={styles.purchaseStatVal}>{ps.total_purchases}</Text><Text style={styles.purchaseStatLabel}>Purchases</Text></View>
                  <View style={styles.purchaseStat}><Text style={[styles.purchaseStatVal, { color: '#10B981' }]}>AED {ps.total_value?.toLocaleString()}</Text><Text style={styles.purchaseStatLabel}>Total Value</Text></View>
                </View>
                {ps.branches?.length > 0 && <Text style={styles.purchaseMeta}>Branches: {ps.branches.join(', ')}</Text>}
                {Object.keys(ps.categories || {}).length > 0 && <Text style={styles.purchaseMeta}>Categories: {Object.entries(ps.categories).map(([k, v]) => `${k} (${v})`).join(', ')}</Text>}

                <PurchaseTrend pt={detail.purchase_trend} />

                {/* Purchase list */}
                {(detail.purchase_history || []).slice(0, 15).map((p: any, i: number) => (
                  <View key={i} style={styles.purchaseRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.purchaseDate}>{fmtDateDMY(p.date)} | {p.branch}</Text>
                      <Text style={styles.purchaseInv}>{p.items} item(s) · {p.gross_wt}gm{p.categories?.length ? ' · ' + p.categories.join(', ') : ''}</Text>
                    </View>
                    <Text style={styles.purchaseAmount}>AED {p.total_amount?.toLocaleString()}</Text>
                  </View>
                ))}
              </>
            ) : (
              <Text style={styles.emptyText}>No purchase history found</Text>
            )}

            {/* pt.141 — VIP offer history */}
            {(c.offer_history || []).length > 0 && (
              <View testID="crm-c-offer-history">
                <Text style={[styles.sectionTitle, { marginTop: 12 }]}>VIP Offer History</Text>
                {(c.offer_history || []).slice(0, 8).map((o: any, i: number) => (
                  <View key={i} style={styles.offerHistRow}>
                    <Text style={styles.offerHistWhen}>{(o.at || '').slice(0, 10)} · {o.by_name || ''}</Text>
                    <Text style={[styles.offerHistStatus, { color: o.replied ? '#2563EB' : '#16A34A' }]}>{o.replied ? '✓ replied' : 'sent'}</Text>
                  </View>
                ))}
              </View>
            )}

            {/* pt.141 — follow-ups logged */}
            {(c.followups || []).length > 0 && (
              <View testID="crm-c-followups">
                <Text style={[styles.sectionTitle, { marginTop: 12 }]}>Follow-ups</Text>
                {(c.followups || []).slice(0, 6).map((f: any, i: number) => (
                  <View key={i} style={styles.followHistRow}>
                    <Text style={styles.followHistNote}>{f.note}</Text>
                    <Text style={styles.followHistMeta}>{(f.at || '').slice(0, 10)} · {f.by_name || ''}{f.date ? ' · reminder ' + f.date : ''}</Text>
                  </View>
                ))}
              </View>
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
function LeadCard({ lead, onStageChange, stages, onSetFollowUp, showFollowUpDate, onAssign, onOpenDetail }: { lead: any; onStageChange: (id: string, stage: string) => void; stages: string[]; onSetFollowUp?: (id: string) => void; showFollowUpDate?: boolean; onAssign?: (lead: any) => void; onOpenDetail?: (lead: any) => void }) {
  const [expanded, setExpanded] = useState(false);
  const stageColor = STAGE_COLORS[lead.stage] || '#888';
  const priorityColor = PRIORITY_COLORS[lead.priority] || '#888';
  const ownerLabel = lead.assigned_to_name || lead.assigned_to || 'Unassigned';

  return (
    <View style={[styles.leadCard, { borderLeftColor: stageColor }]} testID={`lead-${lead.lead_id}`}>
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
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
              {typeof lead.lead_score === 'number' && (
                <View style={[styles.scoreBadge, { backgroundColor: scoreColor(lead.lead_score) + '22' }]} testID={`lead-score-${lead.lead_id}`}><Text style={[styles.scoreBadgeText, { color: scoreColor(lead.lead_score) }]}>{lead.lead_score}{lead.lead_score_override ? '*' : ''}</Text></View>
              )}
              <View style={[styles.stageBadge, { backgroundColor: stageColor }]}><Text style={styles.stageBadgeText}>{stageLabel(lead.stage)}</Text></View>
            </View>
            <View style={[styles.priorityBadge, { backgroundColor: priorityColor + '20', borderColor: priorityColor }]}><Text style={[styles.priorityBadgeText, { color: priorityColor }]}>{lead.priority?.toUpperCase()}</Text></View>
            {lead.store_stage ? <Text style={styles.storeStageText}>{STORE_STAGE_LABELS[lead.store_stage] || lead.store_stage}</Text> : null}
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
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {waLink(lead.contact_phone) ? (
              <TouchableOpacity style={styles.waLeadBtn} onPress={() => openWhatsApp(lead.contact_phone)} testID={`crm-wa-reply-${lead.lead_id}`}>
                <Ionicons name="logo-whatsapp" size={13} color="#fff" />
                <Text style={styles.assignBtnText}>WhatsApp</Text>
              </TouchableOpacity>
            ) : null}
            <TouchableOpacity style={styles.assignBtn} onPress={() => onAssign(lead)} testID={`crm-assign-btn-${lead.lead_id}`}>
              <Ionicons name="person-add-outline" size={13} color="#fff" />
              <Text style={styles.assignBtnText}>Assign owner</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {expanded && (
        <View style={styles.leadExpanded}>
          <Text style={styles.leadExpandedLabel}>Source: {lead.source} | Branch: {lead.branch || '-'}</Text>
          {lead.next_follow_up && <Text style={styles.leadExpandedLabel}>Follow-up: {fmtDateDMY(lead.next_follow_up)}</Text>}
          {lead.notes ? <Text style={styles.leadExpandedLabel}>Notes: {lead.notes}</Text> : null}

          <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
            {waLink(lead.contact_phone) ? (
              <TouchableOpacity style={[styles.actionChip, { borderColor: '#25D366' }]} onPress={() => openWhatsApp(lead.contact_phone)} testID={`crm-wa-reply-exp-${lead.lead_id}`}>
                <Ionicons name="logo-whatsapp" size={14} color="#25D366" />
                <Text style={{ fontSize: 11, color: '#128C7E', fontWeight: '600' }}>WhatsApp</Text>
              </TouchableOpacity>
            ) : null}
            {onSetFollowUp && (
              <TouchableOpacity style={styles.actionChip} onPress={() => onSetFollowUp(lead.lead_id)} testID={`followup-btn-${lead.lead_id}`}>
                <Ionicons name="alarm-outline" size={14} color={Colors.primary} />
                <Text style={{ fontSize: 11, color: Colors.primary, fontWeight: '600' }}>Follow-up</Text>
              </TouchableOpacity>
            )}
            {onOpenDetail && (
              <TouchableOpacity style={styles.actionChip} onPress={() => onOpenDetail(lead)} testID={`crm-detail-btn-${lead.lead_id}`}>
                <Ionicons name="reader-outline" size={14} color={Colors.primary} />
                <Text style={{ fontSize: 11, color: Colors.primary, fontWeight: '600' }}>Details</Text>
              </TouchableOpacity>
            )}
          </View>

          <Text style={[styles.leadExpandedLabel, { marginTop: 8, fontWeight: '600' }]}>Move to:</Text>
          <View style={styles.chipRow}>
            {stages.filter(s => s !== lead.stage).map(s => (
              <TouchableOpacity key={s} onPress={() => onStageChange(lead.lead_id, s)} style={[styles.stageChip, { borderColor: STAGE_COLORS[s] }]}>
                <Text style={[styles.stageChipText, { color: STAGE_COLORS[s] }]}>{stageLabel(s)}</Text>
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
  storeHeadBanner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#1A1A2E', borderRadius: 10, padding: 10, marginBottom: 10 },
  storeHeadText: { flex: 1, fontSize: 11.5, color: '#FFF', fontWeight: '600' },
  filterRequiredBox: { alignItems: 'center', gap: 4, padding: 18, borderRadius: 10, borderWidth: 1, borderStyle: 'dashed', borderColor: '#CBD5E1', backgroundColor: '#F8FAFC', marginBottom: 10 },
  filterRequiredTitle: { fontSize: 13, fontWeight: '800', color: '#1E293B', textAlign: 'center' },
  filterRequiredText: { fontSize: 11.5, color: '#64748B', textAlign: 'center' },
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
  contactValue: { fontSize: 12, color: '#059669', fontWeight: '700', marginTop: 3 },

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
  occPanel: { backgroundColor: '#FDF4FF', borderWidth: 1, borderColor: '#F0D9FA', borderRadius: 14, padding: 14, marginBottom: 16 },
  occTitle: { fontSize: 15, fontWeight: '800', color: '#7E22CE' },
  occViewAll: { fontSize: 12, fontWeight: '700', color: '#A855F7' },
  occSub: { fontSize: 11, color: '#6B21A8', marginBottom: 10 },
  occMore: { fontSize: 12, fontWeight: '700', color: '#7E22CE', marginTop: 6 },
  occHeaderCard: { backgroundColor: '#FDF4FF', borderWidth: 1, borderColor: '#F0D9FA', borderRadius: 14, padding: 14, marginBottom: 12 },
  occSectionLabel: { fontSize: 12, fontWeight: '800', textTransform: 'uppercase', color: Colors.textSecondary, marginBottom: 6 },
  occRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1E8EC' },
  occName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  occMeta: { fontSize: 11, color: Colors.textSecondary },
  occPhoneHidden: { fontSize: 11, color: '#B8A0AC', fontStyle: 'italic' },
  nudgeBanner: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderLeftWidth: 4, borderLeftColor: '#F59E0B', borderRadius: 12, padding: 12, marginBottom: 12 },
  nudgeTitle: { fontSize: 13, fontWeight: '800', color: '#B45309' },
  nudgeSub: { fontSize: 12, color: '#92400E', lineHeight: 16 },
  escBanner: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderLeftWidth: 4, borderLeftColor: '#DC2626', borderRadius: 12, padding: 12, marginBottom: 12 },
  escTitle: { fontSize: 13, fontWeight: '800', color: '#B91C1C' },
  escSub: { fontSize: 12, color: '#991B1B', lineHeight: 16 },
  occBadge: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, marginLeft: 6 },
  occBadgeText: { fontSize: 10, fontWeight: '700' },
  occWhen: { fontSize: 12, fontWeight: '700' },
  occWishBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#25D366', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, marginTop: 4 },
  occCallBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#3B82F6', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, marginTop: 4 },
  clearBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8, borderWidth: 1, borderColor: '#EF4444' },
  clearBtnText: { color: '#EF4444', fontSize: 12, fontWeight: '700' },
  contactSearchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, marginBottom: 10 },
  contactSearchInput: { flex: 1, fontSize: 14, color: Colors.textPrimary, padding: 0 },
  occFilterRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 10 },
  occFilterChip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  occFilterChipOn: { backgroundColor: '#A855F7', borderColor: '#A855F7' },
  occFilterChipText: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  segChip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  segChipOn: { backgroundColor: '#C04365', borderColor: '#C04365' },
  segChipText: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  sortRow: { flexDirection: 'row', marginBottom: 10 },
  sortLabel: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary, alignSelf: 'center', marginRight: 4, textTransform: 'uppercase' },
  sortChip: { paddingHorizontal: 11, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  sortChipOn: { backgroundColor: '#1A1A2E', borderColor: '#1A1A2E' },
  sortChipText: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  contactNameRow: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  vipBadge: { backgroundColor: '#D4AF37', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  vipBadgeText: { fontSize: 10, fontWeight: '800', color: '#4A2F00' },
  trendBox: { backgroundColor: '#F8FAFC', borderRadius: 12, padding: 12, marginTop: 10, marginBottom: 6, borderWidth: 1, borderColor: Colors.border },
  trendTitle: { fontSize: 12, fontWeight: '800', color: '#334155', marginBottom: 10 },
  trendBars: { flexDirection: 'row', alignItems: 'flex-end', height: 72, gap: 3, marginBottom: 10 },
  trendBarCol: { flex: 1, alignItems: 'center', justifyContent: 'flex-end', gap: 3 },
  trendBar: { width: '70%', borderTopLeftRadius: 3, borderTopRightRadius: 3 },
  trendBarLabel: { fontSize: 8, color: '#94A3B8' },
  trendStatsRow: { flexDirection: 'row', gap: 8 },
  trendStat: { flex: 1, backgroundColor: '#fff', borderRadius: 8, padding: 8, borderWidth: 1, borderColor: Colors.border },
  trendStatLbl: { fontSize: 9, color: '#94A3B8', textTransform: 'uppercase', fontWeight: '700' },
  trendStatVal: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  crmActionRow: { flexDirection: 'row', gap: 8, marginBottom: 10 },
  vipOfferBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8, borderWidth: 1, borderColor: '#F1D08A', backgroundColor: '#FFFBEB' },
  vipOfferBtnTxt: { fontSize: 12, fontWeight: '700', color: '#B45309' },
  fixMatchBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8, borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#EEF2FF' },
  fixMatchBtnTxt: { fontSize: 12, fontWeight: '700', color: '#4361EE' },
  vipLbCard: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCE7B0', borderRadius: 12, padding: 14, marginBottom: 16 },
  vipLbTitle: { fontSize: 15, fontWeight: '800', color: '#92400E' },
  vipLbNavBtn: { paddingHorizontal: 9, paddingVertical: 3, borderWidth: 1, borderColor: '#F1D08A', borderRadius: 6, backgroundColor: '#fff' },
  vipLbNavTxt: { fontSize: 14, fontWeight: '700', color: '#92400E' },
  vipLbMonth: { fontSize: 12, fontWeight: '700', color: '#92400E', minWidth: 66, textAlign: 'center' },
  vipLbSub: { fontSize: 11, color: '#92400E', marginBottom: 8 },
  vipLbRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#FCE7B0' },
  vipLbRank: { fontSize: 14, fontWeight: '800', color: '#B45309', width: 18 },
  vipLbStore: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  vipLbMeta: { fontSize: 11, color: '#94A3B8' },
  vipLbMonthBadge: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 2 },
  vipLbMonthBadgeTxt: { fontSize: 11, fontWeight: '800' },
  milestoneCard: { backgroundColor: '#EFFDF5', borderWidth: 1, borderColor: '#BBF7D0', borderRadius: 12, padding: 14, marginBottom: 16 },
  milestoneTitle: { fontSize: 15, fontWeight: '800', color: '#065F46' },
  milestoneSub: { fontSize: 11, color: '#047857', marginBottom: 8 },
  milestoneRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#C6F0D6' },
  milestoneName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  milestoneMeta: { fontSize: 11, color: '#94A3B8' },
  milestoneTierTxt: { fontSize: 12, fontWeight: '700', color: '#065F46' },
  milestoneGapTxt: { fontSize: 11, fontWeight: '800', color: '#DC2626' },
  milestoneWaBtn: { backgroundColor: '#25D366', borderRadius: 6, padding: 6 },
  milestoneMore: { fontSize: 12, fontWeight: '700', color: '#065F46', marginTop: 6 },
  offerHint: { fontSize: 12, color: Colors.textSecondary, marginBottom: 10 },
  offerDone: { alignItems: 'center', paddingVertical: 24, gap: 8 },
  offerDoneTxt: { fontSize: 14, fontWeight: '700', color: '#16A34A', textAlign: 'center' },
  offerCard: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 14, backgroundColor: Colors.background, marginTop: 8 },
  offerCounter: { fontSize: 12, color: Colors.textSecondary, marginBottom: 6 },
  offerName: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  offerMeta: { fontSize: 12, color: Colors.textSecondary, marginBottom: 2 },
  offerValue: { fontSize: 12, color: '#059669', fontWeight: '700', marginBottom: 10 },
  offerPreview: { backgroundColor: '#F0FDF4', borderWidth: 1, borderColor: '#BBF7D0', borderRadius: 8, padding: 10, marginBottom: 12 },
  offerPreviewTxt: { fontSize: 13, color: '#166534' },
  offerSendBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#25D366', borderRadius: 8, paddingVertical: 11 },
  offerSendTxt: { fontSize: 13, fontWeight: '700', color: '#fff' },
  offerSkipBtn: { paddingHorizontal: 18, paddingVertical: 11, borderRadius: 8, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  offerSkipTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  unmatchedCount: { fontSize: 12, color: Colors.textSecondary, marginBottom: 8 },
  unmatchedRow: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 12, marginBottom: 10 },
  unmatchedName: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  unmatchedMeta: { fontSize: 11, color: '#94A3B8' },
  noMatchBtn: { paddingHorizontal: 10, paddingVertical: 5, borderWidth: 1, borderColor: Colors.border, borderRadius: 6, backgroundColor: '#fff' },
  noMatchTxt: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  suggestRow: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.background, borderRadius: 8, padding: 8, marginTop: 6 },
  suggestName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  suggestPct: { fontSize: 10, fontWeight: '700', color: '#4361EE' },
  suggestVal: { fontSize: 11, color: '#059669', fontWeight: '700' },
  linkBtn: { backgroundColor: '#C04365', borderRadius: 6, paddingHorizontal: 12, paddingVertical: 6 },
  linkBtnTxt: { fontSize: 11, fontWeight: '700', color: '#fff' },
  renameBtn: { borderWidth: 1, borderColor: '#C04365', borderRadius: 6, paddingHorizontal: 10, paddingVertical: 6 },
  renameBtnTxt: { fontSize: 11, fontWeight: '700', color: '#C04365' },
  suggestNone: { fontSize: 12, color: '#94A3B8', fontStyle: 'italic', marginTop: 4 },
  tierCard: { backgroundColor: '#FDF2F8', borderWidth: 1, borderColor: '#FBCFE8', borderRadius: 12, padding: 14, marginBottom: 16 },
  tierTitle: { fontSize: 15, fontWeight: '800', color: '#9D174D' },
  tierSub: { fontSize: 11, color: '#9D174D', marginBottom: 8 },
  tierAckAll: { paddingHorizontal: 10, paddingVertical: 4, borderWidth: 1, borderColor: '#F9A8D4', borderRadius: 6, backgroundColor: '#fff' },
  tierAckAllTxt: { fontSize: 11, fontWeight: '700', color: '#9D174D' },
  tierRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#FBCFE8' },
  tierName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  tierMeta: { fontSize: 11, color: '#94A3B8' },
  tierDismiss: { padding: 4 },
  followupBtn: { backgroundColor: '#D1FAE5', borderRadius: 6, padding: 6 },
  offerStatsRow: { flexDirection: 'row', gap: 8, marginBottom: 10 },
  offerStat: { flex: 1, borderRadius: 8, padding: 8, alignItems: 'center' },
  offerStatNum: { fontSize: 16, fontWeight: '800' },
  offerStatLbl: { fontSize: 9, color: '#64748B', textTransform: 'uppercase', fontWeight: '700' },
  offerTabRow: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  occTier: { flexDirection: 'row', alignItems: 'center', gap: 2, borderWidth: 1, borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, marginLeft: 6 },
  occTierTxt: { fontSize: 9.5, fontWeight: '800' },
  missedCard: { backgroundColor: '#FFFDF7', borderWidth: 1, borderColor: '#FDE68A', borderLeftWidth: 4, borderLeftColor: '#F59E0B', borderRadius: 12, padding: 12, marginBottom: 14 },
  missedTitle: { fontSize: 13, fontWeight: '800', color: '#B45309', textTransform: 'uppercase' },
  missedSub: { fontSize: 11, color: '#94A3B8', marginTop: 2, marginBottom: 6 },
  wisherCard: { backgroundColor: '#FaF5FF', borderWidth: 1, borderColor: '#E9D5FF', borderLeftWidth: 4, borderLeftColor: '#A855F7', borderRadius: 12, padding: 12, marginBottom: 14 },
  wisherTitle: { fontSize: 13, fontWeight: '800', color: '#7E22CE', textTransform: 'uppercase' },
  wisherSub: { fontSize: 11, color: '#94A3B8' },
  wisherRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#F1E8EC' },
  wisherRank: { width: 30, fontSize: 15, fontWeight: '800', color: '#7E22CE' },
  wisherName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  wisherBranch: { fontSize: 11, color: '#94A3B8' },
  wisherPill: { backgroundColor: '#F3E8FF', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 2 },
  wisherPillTxt: { fontSize: 11, fontWeight: '800', color: '#7E22CE' },
  wisherMeta: { fontSize: 11, color: '#64748B', marginTop: 2 },
  callReachedBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#16A34A', paddingVertical: 12, borderRadius: 9, marginBottom: 8 },
  callReachedText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  callNoAnswerBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FED7AA', paddingVertical: 12, borderRadius: 9, marginBottom: 8 },
  callNoAnswerText: { color: '#C2410C', fontWeight: '800', fontSize: 13 },
  callCancelBtn: { alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: '#E5E7EB', paddingVertical: 10, borderRadius: 9 },
  callCancelText: { color: '#64748B', fontWeight: '700', fontSize: 13 },
  wishRptCard: { backgroundColor: '#fff', borderRadius: 12, padding: 14, marginBottom: 14, borderLeftWidth: 4, borderLeftColor: '#9D174D', shadowColor: '#000', shadowOpacity: 0.05, shadowRadius: 6, elevation: 1 },
  wishRptTitle: { fontSize: 14, fontWeight: '800', color: '#9D174D' },
  wishRptSub: { fontSize: 11, color: '#94A3B8', marginTop: 2 },
  wishRptBig: { fontSize: 20, fontWeight: '800', color: '#9D174D' },
  wishRptBigLbl: { fontSize: 9, fontWeight: '700', color: '#94A3B8', letterSpacing: 0.5 },
  wishRptRow: { marginTop: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 8 },
  wishRptStore: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  wishRptCount: { fontSize: 12, fontWeight: '700' },
  wishRptBarBg: { height: 7, backgroundColor: '#F3F4F6', borderRadius: 5, overflow: 'hidden', marginTop: 5 },
  wishRptBarFill: { height: 7, borderRadius: 5 },
  wishRptWishers: { fontSize: 10, color: '#64748B', marginTop: 4 },
  analyticsRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  analyticsMonth: { flex: 1.2, fontSize: 12, fontWeight: '700', color: '#1A1A2E' },
  analyticsCell: { flex: 1.6, fontSize: 11, color: '#64748B' },
  analyticsRate: { flex: 0.8, fontSize: 12, fontWeight: '800', textAlign: 'right' },
  analyticsRev: { flex: 1.4, fontSize: 11, fontWeight: '700', color: '#16A34A', textAlign: 'right' },
  analyticsFoot: { fontSize: 10, color: '#94A3B8', marginTop: 8 },
  offerTab: { flex: 1, paddingVertical: 8, borderRadius: 8, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff', alignItems: 'center' },
  offerTabOn: { backgroundColor: '#C04365', borderColor: '#C04365' },
  offerTabTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  offerLogGroup: { fontSize: 12, fontWeight: '800', marginTop: 8, marginBottom: 2 },
  offerLogRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  offerLogName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  offerLogTier: { fontSize: 9, fontWeight: '800', color: '#B45309' },
  offerLogMeta: { fontSize: 11, color: '#94A3B8' },
  replyBtn: { backgroundColor: '#2563EB', borderRadius: 6, paddingHorizontal: 10, paddingVertical: 5 },
  replyTxt: { fontSize: 11, fontWeight: '700', color: '#fff' },
  unreplyBtn: { borderWidth: 1, borderColor: Colors.border, borderRadius: 6, paddingHorizontal: 10, paddingVertical: 5 },
  unreplyTxt: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  autoLinkBar: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap', backgroundColor: '#EEF2FF', borderWidth: 1, borderColor: '#C7D2FE', borderRadius: 10, padding: 10, marginBottom: 12 },
  autoLinkLbl: { fontSize: 12, fontWeight: '700', color: '#3730A3' },
  autoLinkPctRow: { flexDirection: 'row', gap: 4 },
  autoLinkPct: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#fff' },
  autoLinkPctOn: { backgroundColor: '#4361EE', borderColor: '#4361EE' },
  autoLinkPctTxt: { fontSize: 11, fontWeight: '700', color: '#4361EE' },
  autoLinkBtn: { backgroundColor: '#4361EE', borderRadius: 6, paddingHorizontal: 12, paddingVertical: 6 },
  autoLinkBtnTxt: { fontSize: 12, fontWeight: '700', color: '#fff' },
  followupSaveBtn: { backgroundColor: '#065F46', borderRadius: 8, paddingVertical: 12, alignItems: 'center', marginTop: 14 },
  followupSaveTxt: { fontSize: 14, fontWeight: '700', color: '#fff' },
  followDueCard: { backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 12, padding: 14, marginBottom: 16 },
  followDueTitle: { fontSize: 15, fontWeight: '800', color: '#1E40AF' },
  followDueSub: { fontSize: 11, color: '#1D4ED8', marginBottom: 8 },
  followDueRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#DBEAFE' },
  followDueName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  followDueNote: { fontSize: 11, color: '#64748B' },
  followDueDate: { fontSize: 11, fontWeight: '700', color: '#2563EB' },
  followDueWa: { backgroundColor: '#25D366', borderRadius: 6, padding: 6 },
  followDueDone: { backgroundColor: '#2563EB', borderRadius: 6, paddingHorizontal: 12, paddingVertical: 6 },
  followDueDoneTxt: { fontSize: 11, fontWeight: '700', color: '#fff' },
  offerHistRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  offerHistWhen: { fontSize: 12, color: '#475569' },
  offerHistStatus: { fontSize: 12, fontWeight: '700' },
  followHistRow: { paddingVertical: 5, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  followHistNote: { fontSize: 13, color: '#1A1A2E' },
  followHistMeta: { fontSize: 11, color: '#94A3B8' },
  contactTotalText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600', marginBottom: 8 },
  pagerRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 14, marginTop: 12, marginBottom: 4 },
  pagerBtn: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  pagerBtnOff: { backgroundColor: '#F3F4F6' },
  pagerBtnText: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  pagerLabel: { fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  reportDlBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', marginTop: 10, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 8, backgroundColor: '#EEF2FF' },
  reportDlText: { color: '#4361EE', fontSize: 12, fontWeight: '700' },
  occWishText: { color: '#fff', fontSize: 10, fontWeight: '700' },
  occWished: { color: '#16A34A', fontSize: 11, fontWeight: '700', marginTop: 1 },
  occMarkBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, borderWidth: 1, borderColor: '#16A34A', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, marginTop: 4 },
  occMarkBtnOn: { backgroundColor: '#16A34A' },
  occMarkText: { color: '#16A34A', fontSize: 10, fontWeight: '700' },
  bulkWishBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#25D366', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8 },
  bulkWishText: { color: '#fff', fontSize: 12, fontWeight: '800' },
  bulkCard: { backgroundColor: '#F0FDF4', borderWidth: 1, borderColor: '#BBF7D0', borderRadius: 10, padding: 14, marginBottom: 12 },
  bulkMsg: { fontSize: 12, color: '#334155', backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, padding: 8 },
  bulkSkipBtn: { paddingHorizontal: 16, paddingVertical: 11, borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB' },
  bulkSkipText: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  bulkSendBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#25D366', paddingVertical: 11, borderRadius: 8 },
  bulkSendText: { color: '#fff', fontSize: 13, fontWeight: '800' },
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
  lbControls: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8, flexWrap: 'wrap', gap: 8 },
  lbToggle: { flexDirection: 'row', borderRadius: 8, overflow: 'hidden', borderWidth: 1, borderColor: Colors.border },
  lbToggleBtn: { paddingHorizontal: 14, paddingVertical: 6, backgroundColor: '#fff' },
  lbToggleBtnActive: { backgroundColor: Colors.primary },
  lbToggleText: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  lbNav: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  lbNavBtn: { width: 30, height: 30, borderRadius: 8, borderWidth: 1, borderColor: Colors.border, alignItems: 'center', justifyContent: 'center', backgroundColor: '#fff' },
  lbNavLabel: { fontSize: 13, fontWeight: '800', color: Colors.text, minWidth: 78, textAlign: 'center' },
  ageRow: { flexDirection: 'row', gap: 8, marginBottom: 4 },
  ageCol: { flex: 1, backgroundColor: '#F8FAFC', borderRadius: 10, borderTopWidth: 3, paddingVertical: 10, paddingHorizontal: 6, alignItems: 'center' },
  ageCount: { fontSize: 22, fontWeight: '800' },
  ageLabel: { fontSize: 11, fontWeight: '800', color: Colors.text, marginTop: 2, textAlign: 'center' },
  ageSub: { fontSize: 9, color: Colors.textSecondary, marginTop: 1 },
  waLeadBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#25D366', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  lbGroupLabel: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', marginTop: 6, marginBottom: 4 },
  lbRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  lbRank: { width: 20, fontSize: 13, fontWeight: '800', color: '#D4AF37', textAlign: 'center' },
  lbName: { flex: 1, fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  lbCount: { fontSize: 12, fontWeight: '700', color: '#10B981', minWidth: 52, textAlign: 'right' },
  lbValue: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, minWidth: 92, textAlign: 'right' },

  // Lead score + store-stage badges
  scoreBadge: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 999 },
  scoreBadgeText: { fontSize: 11, fontWeight: '800' },
  storeStageText: { fontSize: 10, color: '#64748B', marginTop: 3, fontWeight: '600' },

  // Qualification form
  qualBox: { backgroundColor: '#F8FAFC', borderRadius: 10, borderWidth: 1, borderColor: '#EEF2F7', padding: 10, marginTop: 6, marginBottom: 6 },
  qualHeader: { fontSize: 13, fontWeight: '800', color: Colors.primary, marginBottom: 4 },

  // Lead detail modal
  detailTopRow: { flexDirection: 'row', gap: 12, marginBottom: 10 },
  detailScore: { width: 74, borderWidth: 2, borderRadius: 12, alignItems: 'center', justifyContent: 'center', paddingVertical: 8 },
  detailScoreNum: { fontSize: 24, fontWeight: '800' },
  detailScoreLbl: { fontSize: 9, color: Colors.textSecondary },
  detailMeta: { fontSize: 12, color: Colors.textSecondary, marginTop: 3 },
  detailSectionTitle: { fontSize: 13, fontWeight: '800', color: Colors.text, marginTop: 14, marginBottom: 6 },
  detailMini: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary, marginTop: 6, marginBottom: 3 },
  transferBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 10, marginTop: 10 },
  transferBtnText: { color: '#fff', fontSize: 13, fontWeight: '700' },
  qualDetailRow: { flexDirection: 'row', paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  qualDetailKey: { width: 110, fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  qualDetailVal: { flex: 1, fontSize: 12, color: Colors.text },
  attachThumbRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 4 },
  attachThumb: { width: 64, height: 64, borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB' },
  linkChip: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#EEF2FF', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, maxWidth: 180 },
  linkChipText: { fontSize: 12, color: '#4361EE', maxWidth: 140 },
  uploadBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#334155', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  uploadBtnText: { color: '#fff', fontSize: 12, fontWeight: '700' },
  addLinkBtn: { backgroundColor: '#4361EE', borderRadius: 8, paddingHorizontal: 16, paddingVertical: 12, alignItems: 'center', justifyContent: 'center' },
  histRow: { paddingVertical: 5, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  histTo: { fontSize: 12, fontWeight: '700', color: Colors.text },
  histMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },

  // Store-idle nudge panel
  storeIdleCard: { backgroundColor: '#FFF7ED', borderWidth: 1, borderColor: '#FED7AA', borderRadius: 12, padding: 14, marginBottom: 16 },
  storeIdleTitle: { fontSize: 15, fontWeight: '800', color: '#9A3412' },
  storeIdleDaysBadge: { backgroundColor: '#EA580C', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3, alignItems: 'center' },
  storeIdleLimit: { fontSize: 8, color: '#FFE4CC', marginTop: 1 },
  storeIdleMore: { fontSize: 12, color: '#9A3412', fontWeight: '700', marginTop: 6 },
  overduePill: { backgroundColor: '#DC2626', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 2 },
  overduePillText: { color: '#fff', fontSize: 11, fontWeight: '800' },
  overdueBadge: { backgroundColor: '#DC2626', borderRadius: 4, paddingHorizontal: 6, paddingVertical: 1 },
  overdueBadgeText: { color: '#fff', fontSize: 9, fontWeight: '800' },
  idleRowEscalated: { backgroundColor: '#FEF2F2', borderLeftWidth: 3, borderLeftColor: '#DC2626', borderRadius: 6 },
});
