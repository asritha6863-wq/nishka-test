import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  Platform,
  TextInput,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { SchemeUploadCheck } from '../../components/hr/SchemeUploadCheck';
import { Ionicons } from '@expo/vector-icons';

import { BackButton } from '../../components/BackButton';

interface EmployeeSummary {
  employee_id: string;
  employee_name: string;
  store_branch: string;
  total_schemes: number;
  total_first_installments: number;
  gross_incentive: number;
  pending: number;
  eligible: number;
  negative: number;
  paid: number;
  net_payable: number;
  balance_to_pay: number;
}

interface DashboardTotals {
  total_employees: number;
  total_schemes: number;
  total_first_installments: number;
  total_gross_incentive: number;
  total_pending: number;
  total_eligible: number;
  total_negative: number;
  total_paid: number;
  total_balance: number;
}

interface SchemeRecord {
  id: string;
  employee_id: string;
  employee_name: string;
  customer_name: string;
  scheme_type: string;
  invoice_number: string;
  invoice_date: string;
  first_installment_amount: number;
  installments_paid: number;
  scheme_status: string;
  status: string;
  incentive_amount: number;
  net_amount: number;
  days_elapsed: number;
  conditions_met: boolean;
}

export default function SchemeIncentives() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'dashboard' | 'records' | 'upload' | 'bulk-pay'>('dashboard');
  const [employees, setEmployees] = useState<EmployeeSummary[]>([]);
  const [totals, setTotals] = useState<DashboardTotals | null>(null);
  const [records, setRecords] = useState<SchemeRecord[]>([]);
  const [selectedEmployee, setSelectedEmployee] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<any>(null);
  const [check, setCheck] = useState<{ file: any; data: any } | null>(null);   // pt.599 — check first, then Save
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [paymentData, setPaymentData] = useState({ 
    employee_id: '', 
    amount: '', 
    notes: '',
    incentive_type: 'scheme' // scheme, sales, bonus, manual, other
  });
  const [filterStatus, setFilterStatus] = useState<string>('all');
  const [showEmployeeReport, setShowEmployeeReport] = useState(false);
  const [employeeReport, setEmployeeReport] = useState<any>(null);
  const [loadingReport, setLoadingReport] = useState(false);
  
  // Bulk Payment States
  const [pendingByBranch, setPendingByBranch] = useState<any>(null);
  const [selectedBranch, setSelectedBranch] = useState<string | null>(null);
  const [selectedPayments, setSelectedPayments] = useState<{[key: string]: number}>({});
  const [bulkPaymentRef, setBulkPaymentRef] = useState('');
  const [bulkPaymentDate, setBulkPaymentDate] = useState(new Date().toISOString().split('T')[0]);
  const [processingBulkPayment, setProcessingBulkPayment] = useState(false);

  const canAccess = ['hr', 'coo', 'superadmin', 'chairman'].includes(user?.role || '');

  const loadDashboard = useCallback(async () => {
    try {
      setLoading(true);
      const response = await api.get('/scheme-incentives/dashboard');
      setEmployees(response.data.employees || []);
      setTotals(response.data.totals || null);
    } catch (error) {
      console.error('Error loading dashboard:', error);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadRecords = useCallback(async (employeeId?: string) => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (employeeId) params.append('employee_id', employeeId);
      const response = await api.get(`/scheme-incentives?${params.toString()}`);
      setRecords(response.data || []);
    } catch (error) {
      console.error('Error loading records:', error);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadEmployeeReport = useCallback(async (employeeId: string) => {
    try {
      setLoadingReport(true);
      const response = await api.get(`/scheme-incentives/employee-report/${employeeId}`);
      setEmployeeReport(response.data);
      setShowEmployeeReport(true);
    } catch (error) {
      console.error('Error loading employee report:', error);
      Alert.alert('Error', 'Failed to load employee report');
    } finally {
      setLoadingReport(false);
    }
  }, []);

  // Load pending payments by branch for bulk payment
  const loadPendingByBranch = useCallback(async () => {
    try {
      setLoading(true);
      const response = await api.get('/scheme-incentives/pending-by-branch');
      setPendingByBranch(response.data);
      
      // Auto-select all employees with pending balance
      const newSelected: {[key: string]: number} = {};
      response.data.branches?.forEach((branch: any) => {
        branch.employees?.forEach((emp: any) => {
          newSelected[emp.employee_id] = emp.balance_to_pay;
        });
      });
      setSelectedPayments(newSelected);
    } catch (error) {
      console.error('Error loading pending by branch:', error);
    } finally {
      setLoading(false);
    }
  }, []);

  const toggleEmployeeSelection = (employeeId: string, balance: number) => {
    setSelectedPayments(prev => {
      if (prev[employeeId]) {
        const { [employeeId]: _, ...rest } = prev;
        return rest;
      } else {
        return { ...prev, [employeeId]: balance };
      }
    });
  };

  const selectAllInBranch = (branch: any) => {
    setSelectedPayments(prev => {
      const newSelected = { ...prev };
      branch.employees?.forEach((emp: any) => {
        newSelected[emp.employee_id] = emp.balance_to_pay;
      });
      return newSelected;
    });
  };

  const deselectAllInBranch = (branch: any) => {
    setSelectedPayments(prev => {
      const newSelected = { ...prev };
      branch.employees?.forEach((emp: any) => {
        delete newSelected[emp.employee_id];
      });
      return newSelected;
    });
  };

  const processBulkPayment = async () => {
    if (Object.keys(selectedPayments).length === 0) {
      Alert.alert('Error', 'Please select at least one employee');
      return;
    }
    if (!bulkPaymentRef.trim()) {
      Alert.alert('Error', 'Please enter payment reference number');
      return;
    }

    try {
      setProcessingBulkPayment(true);
      const payments = Object.entries(selectedPayments).map(([employee_id, amount]) => ({
        employee_id,
        amount
      }));

      const response = await api.post('/scheme-incentives/bulk-payment', {
        payments,
        payment_date: bulkPaymentDate,
        reference_number: bulkPaymentRef,
        payment_method: 'Bank Transfer',
        notes: `Bulk payment for ${payments.length} employees`,
        recorded_by: user?.employee_id || 'HR'
      });

      Alert.alert(
        'Success',
        `Processed ${response.data.payments_processed} payments\nTotal: ${response.data.total_amount_paid} AED`,
        [{ text: 'OK', onPress: () => {
          setBulkPaymentRef('');
          setSelectedPayments({});
          loadPendingByBranch();
          loadDashboard();
        }}]
      );
    } catch (error) {
      console.error('Error processing bulk payment:', error);
      Alert.alert('Error', 'Failed to process bulk payment');
    } finally {
      setProcessingBulkPayment(false);
    }
  };

  const downloadPaymentTemplate = async () => {
    try {
      const branchParam = selectedBranch ? `?branch_id=${encodeURIComponent(selectedBranch)}` : '';
      const url = `/scheme-incentives/payment-template${branchParam}`;
      Alert.alert('Download', `Template URL: ${url}\n\nUse browser to download directly.`);
    } catch (error) {
      console.error('Error downloading template:', error);
    }
  };

  useEffect(() => {
    if (canAccess) {
      loadDashboard();
    }
  }, [canAccess, loadDashboard]);

  const handleDownloadTemplate = async () => {
    try {
      const baseUrl = process.env.EXPO_PUBLIC_BACKEND_URL || '';
      const url = `${baseUrl}/api/scheme-incentives/template`;
      if (Platform.OS === 'web') {
        window.open(url, '_blank');
      } else {
        Alert.alert('Download', 'Template download is available on web version');
      }
    } catch (error) {
      Alert.alert('Error', 'Failed to download template');
    }
  };

  const postReport = async (file: any, preview: boolean) => {
    const formData = new FormData();
    formData.append('file', file);
    const baseUrl = process.env.EXPO_PUBLIC_BACKEND_URL || '';
    // pt.380 — accepts the POS "INSTALLMENT REPORT" export as-is (auto-detected) or the legacy template.
    const response = await fetch(`${baseUrl}/api/scheme-incentives/upload?uploaded_by=${user?.employee_id}${preview ? '&preview=true' : ''}`, { method: 'POST', body: formData });
    const result = await response.json();
    if (!response.ok) throw new Error(result?.detail || `Upload failed (${response.status})`);
    return result;
  };

  const saveReport = async (file: any) => {
    setUploading(true);
    try {
      const result = await postReport(file, false);
      setCheck(null);
      setUploadResult(result);
      if (result.success) loadDashboard();
    } catch (error: any) {
      setUploadResult({ success: false, error: error?.message || 'Upload failed' });
    } finally {
      setUploading(false);
    }
  };

  const handleFileUpload = async (event: any) => {
    if (Platform.OS !== 'web') return;
    const file = event.target.files[0];
    if (!file) return;
    setUploading(true);
    setUploadResult(null);
    setCheck(null);
    try {
      const result = await postReport(file, true);
      if (result.legacy_template) { setUploading(false); await saveReport(file); return; }
      setCheck({ file, data: result });
    } catch (error: any) {
      setUploadResult({ success: false, error: error?.message || 'Upload failed' });
    } finally {
      setUploading(false);
      if (event?.target) event.target.value = '';
    }
  };

  const handleRecordPayment = async () => {
    if (!paymentData.employee_id || !paymentData.amount) {
      Alert.alert('Error', 'Please fill employee ID and amount');
      return;
    }
    
    try {
      await api.post('/scheme-incentives/payment', {
        employee_id: paymentData.employee_id,
        amount: parseFloat(paymentData.amount),
        payment_date: new Date().toISOString().split('T')[0],
        paid_by: user?.employee_id,
        notes: paymentData.notes,
        incentive_type: paymentData.incentive_type
      });
      
      const typeLabel = paymentData.incentive_type.charAt(0).toUpperCase() + paymentData.incentive_type.slice(1);
      Alert.alert('Success', `${typeLabel} incentive of ${paymentData.amount} AED recorded for ${paymentData.employee_id}`);
      setShowPaymentModal(false);
      setPaymentData({ employee_id: '', amount: '', notes: '', incentive_type: 'scheme' });
      loadDashboard();
    } catch (error) {
      Alert.alert('Error', 'Failed to record payment');
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Eligible': return Colors.success;
      case 'Pending': return Colors.warning;
      case 'Negative': return Colors.error;
      default: return Colors.textSecondary;
    }
  };

  const filteredRecords = records.filter(r => 
    filterStatus === 'all' || r.status === filterStatus
  );

  if (!canAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Scheme Incentives</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.textSecondary} />
          <Text style={styles.accessDeniedText}>Access Denied</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Scheme Incentives</Text>
        <TouchableOpacity onPress={() => router.push('/scheme/payouts' as any)} style={[styles.addPaymentBtn, { marginRight: 6, backgroundColor: '#9D174D' }]} testID="si-payouts-link">
          <Ionicons name="calendar-outline" size={20} color={Colors.white} />
        </TouchableOpacity>
        <TouchableOpacity 
          onPress={() => {
            setPaymentData({ employee_id: '', amount: '', notes: '', incentive_type: 'manual' });
            setShowPaymentModal(true);
          }} 
          style={styles.addPaymentBtn}
        >
          <Ionicons name="cash-outline" size={20} color={Colors.white} />
        </TouchableOpacity>
      </View>

      {/* Tabs */}
      <View style={styles.tabsContainer}>
        {(['dashboard', 'records', 'upload', 'bulk-pay'] as const).map((tab) => (
          <TouchableOpacity
            key={tab}
            style={[styles.tab, activeTab === tab && styles.tabActive]}
            onPress={() => {
              setActiveTab(tab);
              if (tab === 'records') loadRecords(selectedEmployee || undefined);
              if (tab === 'bulk-pay') loadPendingByBranch();
            }}
          >
            <Text style={[styles.tabText, activeTab === tab && styles.tabTextActive]}>
              {tab === 'dashboard' ? 'Dashboard' : tab === 'records' ? 'Records' : tab === 'upload' ? 'Upload' : 'Bulk Pay'}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {loading ? (
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
          {/* Dashboard Tab */}
          {activeTab === 'dashboard' && (
            <>
              {/* Summary Cards */}
              {totals && (
                <View style={styles.summaryGrid}>
                  <View style={[styles.summaryCard, { backgroundColor: Colors.primary + '15' }]}>
                    <Text style={styles.summaryValue}>{totals.total_schemes}</Text>
                    <Text style={styles.summaryLabel}>Total Schemes</Text>
                  </View>
                  <View style={[styles.summaryCard, { backgroundColor: Colors.success + '15' }]}>
                    <Text style={[styles.summaryValue, { color: Colors.success }]}>
                      {totals.total_gross_incentive.toLocaleString()} AED
                    </Text>
                    <Text style={styles.summaryLabel}>Gross Incentive</Text>
                  </View>
                  <View style={[styles.summaryCard, { backgroundColor: Colors.warning + '15' }]}>
                    <Text style={[styles.summaryValue, { color: Colors.warning }]}>
                      {totals.total_pending.toLocaleString()} AED
                    </Text>
                    <Text style={styles.summaryLabel}>Pending</Text>
                  </View>
                  <View style={[styles.summaryCard, { backgroundColor: Colors.info + '15' }]}>
                    <Text style={[styles.summaryValue, { color: Colors.info }]}>
                      {totals.total_eligible.toLocaleString()} AED
                    </Text>
                    <Text style={styles.summaryLabel}>Eligible</Text>
                  </View>
                  <View style={[styles.summaryCard, { backgroundColor: Colors.error + '15' }]}>
                    <Text style={[styles.summaryValue, { color: Colors.error }]}>
                      -{totals.total_negative.toLocaleString()} AED
                    </Text>
                    <Text style={styles.summaryLabel}>Deductions</Text>
                  </View>
                  <View style={[styles.summaryCard, { backgroundColor: '#4CAF50' + '15' }]}>
                    <Text style={[styles.summaryValue, { color: '#4CAF50' }]}>
                      {totals.total_balance.toLocaleString()} AED
                    </Text>
                    <Text style={styles.summaryLabel}>Balance to Pay</Text>
                  </View>
                </View>
              )}

              {/* Employee List */}
              <Text style={styles.sectionTitle}>Employee Summary</Text>
              {employees.length === 0 ? (
                <View style={styles.emptyState}>
                  <Ionicons name="document-text-outline" size={48} color={Colors.textSecondary} />
                  <Text style={styles.emptyText}>No scheme data yet</Text>
                  <Text style={styles.emptySubtext}>Upload scheme data to see incentive calculations</Text>
                </View>
              ) : (
                employees.map((emp) => (
                  <TouchableOpacity
                    key={emp.employee_id}
                    style={styles.employeeCard}
                    onPress={() => loadEmployeeReport(emp.employee_id)}
                    onLongPress={() => {
                      setSelectedEmployee(emp.employee_id);
                      setActiveTab('records');
                      loadRecords(emp.employee_id);
                    }}
                  >
                    <View style={styles.employeeHeader}>
                      <View>
                        <Text style={styles.employeeName}>{emp.employee_name}</Text>
                        <Text style={styles.employeeId}>{emp.employee_id} • {emp.store_branch || '-'}</Text>
                      </View>
                      <TouchableOpacity 
                        style={styles.viewReportBtn}
                        onPress={() => loadEmployeeReport(emp.employee_id)}
                      >
                        <Ionicons name="document-text-outline" size={16} color={Colors.primary} />
                        <Text style={styles.viewReportBtnText}>Report</Text>
                      </TouchableOpacity>
                    </View>
                    <View style={styles.schemeBadge}>
                      <Text style={styles.schemeBadgeText}>{emp.total_schemes} schemes</Text>
                    </View>
                    <View style={styles.employeeStats}>
                    </View>
                    <View style={styles.employeeStats}>
                      <View style={styles.statItem}>
                        <Text style={styles.statLabel}>First Install.</Text>
                        <Text style={styles.statValue}>{emp.total_first_installments.toLocaleString()}</Text>
                      </View>
                      <View style={styles.statItem}>
                        <Text style={styles.statLabel}>Gross</Text>
                        <Text style={[styles.statValue, { color: Colors.success }]}>
                          {emp.gross_incentive.toLocaleString()}
                        </Text>
                      </View>
                      <View style={styles.statItem}>
                        <Text style={styles.statLabel}>Pending</Text>
                        <Text style={[styles.statValue, { color: Colors.warning }]}>
                          {emp.pending.toLocaleString()}
                        </Text>
                      </View>
                      <View style={styles.statItem}>
                        <Text style={styles.statLabel}>Paid</Text>
                        <Text style={[styles.statValue, { color: Colors.info }]}>
                          {emp.paid.toLocaleString()}
                        </Text>
                      </View>
                      <View style={styles.statItem}>
                        <Text style={styles.statLabel}>Balance</Text>
                        <Text style={[styles.statValue, { color: '#4CAF50', fontWeight: '700' }]}>
                          {emp.balance_to_pay.toLocaleString()}
                        </Text>
                      </View>
                    </View>
                    {emp.negative > 0 && (
                      <View style={styles.negativeWarning}>
                        <Ionicons name="warning" size={14} color={Colors.error} />
                        <Text style={styles.negativeWarningText}>
                          -{emp.negative.toLocaleString()} AED deductions from early closures
                        </Text>
                      </View>
                    )}
                  </TouchableOpacity>
                ))
              )}
            </>
          )}

          {/* Records Tab */}
          {activeTab === 'records' && (
            <>
              {/* Filter */}
              <View style={styles.filterRow}>
                <Text style={styles.filterLabel}>Filter by Status:</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  {['all', 'Eligible', 'Pending', 'Negative'].map((status) => (
                    <TouchableOpacity
                      key={status}
                      style={[styles.filterChip, filterStatus === status && styles.filterChipActive]}
                      onPress={() => setFilterStatus(status)}
                    >
                      <Text style={[styles.filterChipText, filterStatus === status && styles.filterChipTextActive]}>
                        {status === 'all' ? 'All' : status}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </ScrollView>
              </View>

              {selectedEmployee && (
                <TouchableOpacity 
                  style={styles.clearFilter}
                  onPress={() => {
                    setSelectedEmployee(null);
                    loadRecords();
                  }}
                >
                  <Text style={styles.clearFilterText}>
                    Showing: {selectedEmployee} • Tap to show all
                  </Text>
                </TouchableOpacity>
              )}

              {filteredRecords.length === 0 ? (
                <View style={styles.emptyState}>
                  <Ionicons name="list-outline" size={48} color={Colors.textSecondary} />
                  <Text style={styles.emptyText}>No records found</Text>
                </View>
              ) : (
                filteredRecords.map((record) => (
                  <View key={record.id || record.invoice_number} style={styles.recordCard}>
                    <View style={styles.recordHeader}>
                      <View>
                        <Text style={styles.recordInvoice}>{record.invoice_number}</Text>
                        <Text style={styles.recordCustomer}>{record.customer_name}</Text>
                      </View>
                      <View style={[styles.statusBadge, { backgroundColor: getStatusColor(record.status) + '20' }]}>
                        <Text style={[styles.statusBadgeText, { color: getStatusColor(record.status) }]}>
                          {record.status}
                        </Text>
                      </View>
                    </View>
                    <View style={styles.recordDetails}>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Employee:</Text>
                        <Text style={styles.recordValue}>{record.employee_name} ({record.employee_id})</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Scheme:</Text>
                        <Text style={styles.recordValue}>{record.scheme_type}</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Invoice Date:</Text>
                        <Text style={styles.recordValue}>{record.invoice_date}</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>1st Installment:</Text>
                        <Text style={styles.recordValue}>{record.first_installment_amount} AED</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Installments Paid:</Text>
                        <Text style={styles.recordValue}>{record.installments_paid} / 3 min</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Days Elapsed:</Text>
                        <Text style={styles.recordValue}>{record.days_elapsed} / 90 min</Text>
                      </View>
                      <View style={styles.recordRow}>
                        <Text style={styles.recordLabel}>Incentive (5%):</Text>
                        <Text style={[styles.recordValue, { fontWeight: '700', color: getStatusColor(record.status) }]}>
                          {record.status === 'Negative' ? '-' : ''}{record.incentive_amount} AED
                        </Text>
                      </View>
                    </View>
                    {!record.conditions_met && record.status !== 'Negative' && (
                      <View style={styles.conditionsNote}>
                        <Ionicons name="time-outline" size={14} color={Colors.warning} />
                        <Text style={styles.conditionsNoteText}>
                          Waiting for conditions: {record.installments_paid < 3 ? '3 installments' : ''} 
                          {record.installments_paid < 3 && record.days_elapsed < 90 ? ' & ' : ''}
                          {record.days_elapsed < 90 ? '90 days' : ''}
                        </Text>
                      </View>
                    )}
                  </View>
                ))
              )}
            </>
          )}

          {/* Upload Tab */}
          {activeTab === 'upload' && (
            <View style={styles.uploadSection}>
              <View style={styles.uploadCard}>
                <Ionicons name="cloud-upload-outline" size={48} color={Colors.primary} />
                <Text style={styles.uploadTitle}>Upload Scheme Data</Text>
                <Text style={styles.uploadSubtitle}>
                  Upload the POS "INSTALLMENT REPORT" export as-is (Customer · Scheme Name · Sale Person · Inst. Amt. · Invoice No. · Status · Branch Name). Re-upload any time — existing enrolments are refreshed by Invoice No. The old template still works.
                </Text>
                
                <TouchableOpacity style={styles.templateBtn} onPress={handleDownloadTemplate}>
                  <Ionicons name="download-outline" size={20} color={Colors.primary} />
                  <Text style={styles.templateBtnText}>Download Template</Text>
                </TouchableOpacity>

                {Platform.OS === 'web' && (
                  <View style={styles.uploadInputWrapper}>
                    <input
                      type="file"
                      accept=".xlsx,.xls"
                      onChange={handleFileUpload}
                      style={{ display: 'none' }}
                      id="file-upload"
                    />
                    <label htmlFor="file-upload" style={{ cursor: 'pointer', width: '100%' }}>
                      <View style={styles.uploadBtn}>
                        {uploading ? (
                          <ActivityIndicator size="small" color={Colors.white} />
                        ) : (
                          <>
                            <Ionicons name="cloud-upload" size={20} color={Colors.white} />
                            <Text style={styles.uploadBtnText}>{check ? 'Pick another file' : 'Select & Check File'}</Text>
                          </>
                        )}
                      </View>
                    </label>
                  </View>
                )}

                {check ? (
                  <SchemeUploadCheck d={check.data} busy={uploading} onSave={() => saveReport(check.file)} onCancel={() => setCheck(null)} />
                ) : null}

                {uploadResult && (
                  <View style={[styles.uploadResult, { 
                    backgroundColor: uploadResult.success ? Colors.success + '15' : Colors.error + '15' 
                  }]}>
                    <Ionicons 
                      name={uploadResult.success ? "checkmark-circle" : "close-circle"} 
                      size={24} 
                      color={uploadResult.success ? Colors.success : Colors.error} 
                    />
                    <View style={styles.uploadResultContent}>
                      <Text style={[styles.uploadResultTitle, { 
                        color: uploadResult.success ? Colors.success : Colors.error 
                      }]}>
                        {uploadResult.success ? 'Upload Successful!' : 'Upload Failed'}
                      </Text>
                      {uploadResult.success ? (
                        <>
                          <Text style={styles.uploadResultText} testID="scheme-upload-summary">
                            {uploadResult.rows != null ? `${uploadResult.rows} rows · ` : ''}Added: {uploadResult.records_added ?? uploadResult.added ?? 0} • Updated: {uploadResult.records_updated ?? uploadResult.updated ?? 0}
                            {uploadResult.pending != null ? ` • Pending: ${uploadResult.pending}` : ''}
                            {uploadResult.withdrawn != null ? ` • Fund withdraw: ${uploadResult.withdrawn}` : ''}
                            {uploadResult.closed ? ` • Fund transfer (closed): ${uploadResult.closed}` : ''}
                            {uploadResult.completed ? ` • Completed: ${uploadResult.completed}` : ''}
                            {uploadResult.overdue_pos ? ` • Overdue (POS): ${uploadResult.overdue_pos}` : ''}
                          </Text>
                          {uploadResult.queued ? (
                            <Text style={[styles.uploadResultText, { color: Colors.warning }]} testID="scheme-upload-queued">
                              Large report — {uploadResult.changed + uploadResult.added} changed rows are still being written in the background (about {uploadResult.eta_seconds || 60} s). Figures below are from the file; refresh the targets / customers screens in a minute.
                            </Text>
                          ) : null}
                          {uploadResult.joining_from ? (
                            <Text style={styles.uploadResultText}>Joining dates {uploadResult.joining_from.split('-').reverse().join('/')} → {uploadResult.joining_to?.split('-').reverse().join('/')}</Text>
                          ) : null}
                          {uploadResult.overdue != null ? (
                            <Text style={[styles.uploadResultText, { color: uploadResult.overdue > 0 ? Colors.error : Colors.success }]} testID="scheme-upload-overdue">
                              {uploadResult.overdue > 0
                                ? `${uploadResult.overdue} customer${uploadResult.overdue > 1 ? 's' : ''} with an overdue instalment${uploadResult.overdue_three_months_plus ? ` (${uploadResult.overdue_three_months_plus} unpaid 3+ months)` : ''} — salespeople are nudged daily on WhatsApp.`
                                : 'No overdue instalments as of this report.'}
                            </Text>
                          ) : null}
                          {(uploadResult.unmatched || []).length > 0 ? (
                            <Text style={[styles.uploadResultText, { color: Colors.warning }]} testID="scheme-upload-unmatched">
                              {uploadResult.unmatched.length} seller name{uploadResult.unmatched.length > 1 ? 's' : ''} not linked to an employee ({uploadResult.unmatched.slice(0, 4).map((u: any) => u.name).join(', ')}{uploadResult.unmatched.length > 4 ? '…' : ''}) — link them in Salesperson Linking and re-upload.
                            </Text>
                          ) : null}
                        </>
                      ) : (
                        <Text style={styles.uploadResultText}>{uploadResult.error || 'Unknown error'}</Text>
                      )}
                    </View>
                  </View>
                )}
              </View>

              {/* Instructions */}
              <View style={styles.instructionsCard}>
                <Text style={styles.instructionsTitle}>Incentive Rules</Text>
                <View style={styles.rule}>
                  <Ionicons name="checkmark-circle" size={16} color={Colors.success} />
                  <Text style={styles.ruleText}>5% of first installment (if ≥ 100 AED)</Text>
                </View>
                <View style={styles.rule}>
                  <Ionicons name="time" size={16} color={Colors.warning} />
                  <Text style={styles.ruleText}>Minimum 3 installments required</Text>
                </View>
                <View style={styles.rule}>
                  <Ionicons name="calendar" size={16} color={Colors.warning} />
                  <Text style={styles.ruleText}>90 days from invoice date required</Text>
                </View>
                <View style={styles.rule}>
                  <Ionicons name="close-circle" size={16} color={Colors.error} />
                  <Text style={styles.ruleText}>Early closure = Negative incentive (deducted)</Text>
                </View>
              </View>
            </View>
          )}

          <View style={{ height: 40 }} />
        </ScrollView>
      )}

      {/* Bulk Payment Tab */}
      {activeTab === 'bulk-pay' && (
        <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
          {/* Summary Card */}
          {pendingByBranch?.summary && (
            <View style={[styles.card, { backgroundColor: Colors.primary + '10', marginBottom: 16 }]}>
              <View style={styles.bulkSummaryRow}>
                <View style={styles.bulkSummaryStat}>
                  <Text style={styles.bulkSummaryValue}>{pendingByBranch.summary.total_branches}</Text>
                  <Text style={styles.bulkSummaryLabel}>Branches</Text>
                </View>
                <View style={styles.bulkSummaryStat}>
                  <Text style={styles.bulkSummaryValue}>{pendingByBranch.summary.total_employees_with_balance}</Text>
                  <Text style={styles.bulkSummaryLabel}>Employees</Text>
                </View>
                <View style={styles.bulkSummaryStat}>
                  <Text style={[styles.bulkSummaryValue, { color: Colors.error }]}>
                    {pendingByBranch.summary.grand_total_balance.toLocaleString()} AED
                  </Text>
                  <Text style={styles.bulkSummaryLabel}>Total Pending</Text>
                </View>
              </View>
            </View>
          )}

          {/* Payment Info */}
          <View style={[styles.card, { marginBottom: 16 }]}>
            <Text style={styles.cardTitle}>Payment Details</Text>
            <View style={{ flexDirection: 'row', gap: 12 }}>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Payment Date</Text>
                <TextInput
                  style={styles.input}
                  value={bulkPaymentDate}
                  onChangeText={setBulkPaymentDate}
                  placeholder="DD/MM/YYYY"
                  placeholderTextColor={Colors.textSecondary}
                />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Reference Number *</Text>
                <TextInput
                  style={styles.input}
                  value={bulkPaymentRef}
                  onChangeText={setBulkPaymentRef}
                  placeholder="TXN-2026-001"
                  placeholderTextColor={Colors.textSecondary}
                />
              </View>
            </View>
          </View>

          {/* Selected Summary */}
          {Object.keys(selectedPayments).length > 0 && (
            <View style={[styles.card, { backgroundColor: Colors.success + '10', marginBottom: 16 }]}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
                <View>
                  <Text style={styles.selectedCountText}>
                    {Object.keys(selectedPayments).length} employees selected
                  </Text>
                  <Text style={styles.selectedAmountText}>
                    Total: {Object.values(selectedPayments).reduce((a, b) => a + b, 0).toLocaleString()} AED
                  </Text>
                </View>
                <TouchableOpacity
                  style={[styles.bulkPayBtn, processingBulkPayment && { opacity: 0.7 }]}
                  onPress={processBulkPayment}
                  disabled={processingBulkPayment}
                >
                  {processingBulkPayment ? (
                    <ActivityIndicator size="small" color={Colors.white} />
                  ) : (
                    <>
                      <Ionicons name="cash-outline" size={20} color={Colors.white} />
                      <Text style={styles.bulkPayBtnText}>Process Payment</Text>
                    </>
                  )}
                </TouchableOpacity>
              </View>
            </View>
          )}

          {/* Branch List */}
          {pendingByBranch?.branches?.map((branch: any) => (
            <View key={branch.branch} style={[styles.card, { marginBottom: 12 }]}>
              <View style={styles.branchHeader}>
                <View>
                  <Text style={styles.branchName}>{branch.branch}</Text>
                  <Text style={styles.branchSubtext}>
                    {branch.employee_count} employees • {branch.total_balance.toLocaleString()} AED
                  </Text>
                </View>
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <TouchableOpacity
                    style={styles.selectAllBtn}
                    onPress={() => selectAllInBranch(branch)}
                  >
                    <Ionicons name="checkbox-outline" size={16} color={Colors.primary} />
                    <Text style={styles.selectAllBtnText}>All</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={styles.deselectAllBtn}
                    onPress={() => deselectAllInBranch(branch)}
                  >
                    <Ionicons name="square-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.deselectAllBtnText}>None</Text>
                  </TouchableOpacity>
                </View>
              </View>

              {/* Employee List */}
              {branch.employees?.map((emp: any) => (
                <TouchableOpacity
                  key={emp.employee_id}
                  style={[
                    styles.bulkEmployeeRow,
                    selectedPayments[emp.employee_id] && styles.bulkEmployeeRowSelected
                  ]}
                  onPress={() => toggleEmployeeSelection(emp.employee_id, emp.balance_to_pay)}
                >
                  <View style={styles.bulkCheckbox}>
                    {selectedPayments[emp.employee_id] ? (
                      <Ionicons name="checkbox" size={22} color={Colors.primary} />
                    ) : (
                      <Ionicons name="square-outline" size={22} color={Colors.border} />
                    )}
                  </View>
                  <View style={styles.bulkEmployeeInfo}>
                    <Text style={styles.bulkEmployeeName}>{emp.employee_name}</Text>
                    <Text style={styles.bulkEmployeeId}>{emp.employee_id}</Text>
                  </View>
                  <View style={styles.bulkEmployeeAmount}>
                    <Text style={styles.bulkAmountValue}>{emp.balance_to_pay.toLocaleString()} AED</Text>
                    <Text style={styles.bulkAmountLabel}>Balance Due</Text>
                  </View>
                </TouchableOpacity>
              ))}
            </View>
          ))}

          {(!pendingByBranch?.branches || pendingByBranch.branches.length === 0) && (
            <View style={styles.emptyState}>
              <Ionicons name="checkmark-circle" size={48} color={Colors.success} />
              <Text style={styles.emptyStateText}>No pending payments!</Text>
              <Text style={styles.emptyStateSubtext}>All eligible incentives have been paid.</Text>
            </View>
          )}

          <View style={{ height: 40 }} />
        </ScrollView>
      )}

      {/* Payment Modal */}
      <Modal visible={showPaymentModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Record Incentive Payment</Text>
              <TouchableOpacity onPress={() => setShowPaymentModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            {/* Incentive Type Selector */}
            <Text style={styles.inputLabel}>Incentive Type</Text>
            <View style={styles.incentiveTypeContainer}>
              {[
                { key: 'scheme', label: 'Scheme', icon: 'diamond-outline' },
                { key: 'sales', label: 'Sales', icon: 'trending-up-outline' },
                { key: 'bonus', label: 'Bonus', icon: 'gift-outline' },
                { key: 'manual', label: 'Manual', icon: 'create-outline' },
              ].map((type) => (
                <TouchableOpacity
                  key={type.key}
                  style={[
                    styles.incentiveTypeBtn,
                    paymentData.incentive_type === type.key && styles.incentiveTypeBtnActive
                  ]}
                  onPress={() => setPaymentData({ ...paymentData, incentive_type: type.key })}
                >
                  <Ionicons 
                    name={type.icon as any} 
                    size={18} 
                    color={paymentData.incentive_type === type.key ? Colors.white : Colors.primary} 
                  />
                  <Text style={[
                    styles.incentiveTypeBtnText,
                    paymentData.incentive_type === type.key && styles.incentiveTypeBtnTextActive
                  ]}>
                    {type.label}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
            
            <Text style={styles.inputLabel}>Employee ID</Text>
            <TextInput
              style={styles.input}
              value={paymentData.employee_id}
              onChangeText={(text) => setPaymentData({ ...paymentData, employee_id: text })}
              placeholder="e.g., EMP001"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Amount (AED)</Text>
            <TextInput
              style={styles.input}
              value={paymentData.amount}
              onChangeText={(text) => setPaymentData({ ...paymentData, amount: text })}
              placeholder="e.g., 100"
              placeholderTextColor={Colors.textSecondary}
              keyboardType="numeric"
            />
            
            <Text style={styles.inputLabel}>Notes / Reason</Text>
            <TextInput
              style={[styles.input, { height: 80 }]}
              value={paymentData.notes}
              onChangeText={(text) => setPaymentData({ ...paymentData, notes: text })}
              placeholder="e.g., Cash incentive for March sales target"
              placeholderTextColor={Colors.textSecondary}
              multiline
            />
            
            <TouchableOpacity style={styles.savePaymentBtn} onPress={handleRecordPayment}>
              <Ionicons name="checkmark-circle-outline" size={20} color={Colors.white} />
              <Text style={styles.savePaymentBtnText}>Record Payment</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Employee Report Modal */}
      <Modal visible={showEmployeeReport} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxWidth: 600, maxHeight: '90%' }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Employee Report</Text>
              <TouchableOpacity onPress={() => setShowEmployeeReport(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            {loadingReport ? (
              <View style={{ padding: 40, alignItems: 'center' }}>
                <ActivityIndicator size="large" color={Colors.primary} />
              </View>
            ) : employeeReport ? (
              <ScrollView showsVerticalScrollIndicator={false}>
                {/* Employee Info */}
                <View style={styles.reportHeader}>
                  <Text style={styles.reportEmployeeName}>{employeeReport.employee_name}</Text>
                  <Text style={styles.reportEmployeeId}>
                    {employeeReport.employee_id} • {employeeReport.store_branch || '-'}
                  </Text>
                </View>

                {/* Summary Stats */}
                <View style={styles.reportSummary}>
                  <View style={styles.reportStatRow}>
                    <View style={styles.reportStatItem}>
                      <Text style={styles.reportStatValue}>{employeeReport.summary.total_schemes}</Text>
                      <Text style={styles.reportStatLabel}>Total Schemes</Text>
                    </View>
                    <View style={styles.reportStatItem}>
                      <Text style={[styles.reportStatValue, { color: Colors.success }]}>
                        {employeeReport.summary.active_schemes}
                      </Text>
                      <Text style={styles.reportStatLabel}>Active</Text>
                    </View>
                    <View style={styles.reportStatItem}>
                      <Text style={[styles.reportStatValue, { color: Colors.info }]}>
                        {employeeReport.summary.completed_schemes}
                      </Text>
                      <Text style={styles.reportStatLabel}>Completed</Text>
                    </View>
                    <View style={styles.reportStatItem}>
                      <Text style={[styles.reportStatValue, { color: Colors.error }]}>
                        {employeeReport.summary.early_closures}
                      </Text>
                      <Text style={styles.reportStatLabel}>Early Closures</Text>
                    </View>
                  </View>
                </View>

                {/* Financial Summary */}
                <Text style={styles.reportSectionTitle}>Financial Summary</Text>
                <View style={styles.reportFinancials}>
                  <View style={styles.reportFinRow}>
                    <Text style={styles.reportFinLabel}>Total First Installments:</Text>
                    <Text style={styles.reportFinValue}>
                      {employeeReport.summary.total_first_installments.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={styles.reportFinRow}>
                    <Text style={styles.reportFinLabel}>Gross Incentive (5%):</Text>
                    <Text style={[styles.reportFinValue, { color: Colors.success }]}>
                      {employeeReport.summary.gross_incentive.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={styles.reportFinRow}>
                    <Text style={styles.reportFinLabel}>Pending (Conditions not met):</Text>
                    <Text style={[styles.reportFinValue, { color: Colors.warning }]}>
                      {employeeReport.summary.pending_amount.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={styles.reportFinRow}>
                    <Text style={styles.reportFinLabel}>Eligible for Payment:</Text>
                    <Text style={[styles.reportFinValue, { color: Colors.info }]}>
                      {employeeReport.summary.eligible_amount.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={styles.reportFinRow}>
                    <Text style={styles.reportFinLabel}>Deductions (Early Closures):</Text>
                    <Text style={[styles.reportFinValue, { color: Colors.error }]}>
                      -{employeeReport.summary.negative_deductions.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={[styles.reportFinRow, { borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8, marginTop: 8 }]}>
                    <Text style={[styles.reportFinLabel, { fontWeight: '700' }]}>Already Paid:</Text>
                    <Text style={styles.reportFinValue}>
                      {employeeReport.summary.total_paid.toLocaleString()} AED
                    </Text>
                  </View>
                  <View style={[styles.reportFinRow, { backgroundColor: '#4CAF50' + '20', padding: 12, borderRadius: 8, marginTop: 8 }]}>
                    <Text style={[styles.reportFinLabel, { fontWeight: '700', color: '#4CAF50' }]}>Balance to Pay:</Text>
                    <Text style={[styles.reportFinValue, { fontWeight: '700', color: '#4CAF50', fontSize: 18 }]}>
                      {employeeReport.summary.balance_to_pay.toLocaleString()} AED
                    </Text>
                  </View>
                </View>

                {/* Scheme Types */}
                <Text style={styles.reportSectionTitle}>By Scheme Type</Text>
                <View style={styles.reportTypes}>
                  <View style={styles.reportTypeItem}>
                    <Ionicons name="diamond-outline" size={24} color="#D4AF37" />
                    <Text style={styles.reportTypeName}>Golden Bonanza</Text>
                    <Text style={styles.reportTypeCount}>
                      {employeeReport.schemes_by_type['Golden Bonanza'] || 0}
                    </Text>
                  </View>
                  <View style={styles.reportTypeItem}>
                    <Ionicons name="trending-up-outline" size={24} color="#4CAF50" />
                    <Text style={styles.reportTypeName}>Golden Future</Text>
                    <Text style={styles.reportTypeCount}>
                      {employeeReport.schemes_by_type['Golden Future'] || 0}
                    </Text>
                  </View>
                </View>

                {/* Monthly Breakdown */}
                {employeeReport.schemes_by_month && employeeReport.schemes_by_month.length > 0 && (
                  <>
                    <Text style={styles.reportSectionTitle}>Monthly Breakdown</Text>
                    <View style={styles.reportMonthly}>
                      {employeeReport.schemes_by_month.slice(0, 6).map((month: any) => (
                        <View key={month.month} style={styles.reportMonthRow}>
                          <Text style={styles.reportMonthName}>{month.month}</Text>
                          <Text style={styles.reportMonthSchemes}>{month.count} schemes</Text>
                          <Text style={styles.reportMonthAmount}>
                            {month.first_installments.toLocaleString()} AED
                          </Text>
                        </View>
                      ))}
                    </View>
                  </>
                )}

                {/* Payment History */}
                {employeeReport.payments && employeeReport.payments.length > 0 && (
                  <>
                    <Text style={styles.reportSectionTitle}>Payment History</Text>
                    <View style={styles.reportPayments}>
                      {employeeReport.payments.map((payment: any, index: number) => (
                        <View key={index} style={styles.reportPaymentRow}>
                          <View>
                            <Text style={styles.reportPaymentDate}>{payment.payment_date}</Text>
                            {payment.notes && <Text style={styles.reportPaymentNotes}>{payment.notes}</Text>}
                          </View>
                          <Text style={styles.reportPaymentAmount}>
                            {payment.amount.toLocaleString()} AED
                          </Text>
                        </View>
                      ))}
                    </View>
                  </>
                )}

                {/* Actions */}
                <View style={styles.reportActions}>
                  <TouchableOpacity
                    style={styles.reportPayBtn}
                    onPress={() => {
                      setShowEmployeeReport(false);
                      setPaymentData({ 
                        employee_id: employeeReport.employee_id, 
                        amount: employeeReport.summary.balance_to_pay.toString(),
                        notes: '',
                        incentive_type: 'scheme'
                      });
                      setShowPaymentModal(true);
                    }}
                  >
                    <Ionicons name="cash-outline" size={20} color={Colors.white} />
                    <Text style={styles.reportPayBtnText}>Record Payment</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={styles.reportViewRecordsBtn}
                    onPress={() => {
                      setShowEmployeeReport(false);
                      setSelectedEmployee(employeeReport.employee_id);
                      setActiveTab('records');
                      loadRecords(employeeReport.employee_id);
                    }}
                  >
                    <Ionicons name="list-outline" size={20} color={Colors.primary} />
                    <Text style={styles.reportViewRecordsBtnText}>View All Records</Text>
                  </TouchableOpacity>
                </View>

                <View style={{ height: 20 }} />
              </ScrollView>
            ) : null}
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
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  addPaymentBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: Colors.success,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tabsContainer: {
    flexDirection: 'row',
    backgroundColor: Colors.cardBackground,
    paddingHorizontal: 16,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    gap: 8,
  },
  tab: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    backgroundColor: Colors.background,
    alignItems: 'center',
  },
  tabActive: {
    backgroundColor: Colors.primary,
  },
  tabText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  tabTextActive: {
    color: Colors.white,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  accessDeniedText: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  summaryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginBottom: 20,
  },
  summaryCard: {
    width: '48%',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  summaryValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.primary,
    marginBottom: 4,
  },
  summaryLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  emptyState: {
    alignItems: 'center',
    padding: 40,
  },
  emptyText: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 12,
  },
  emptySubtext: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
    textAlign: 'center',
  },
  employeeCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 12,
  },
  employeeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  schemeBadge: {
    backgroundColor: Colors.primary + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  schemeBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
  },
  employeeStats: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  statItem: {
    flex: 1,
    minWidth: '18%',
    alignItems: 'center',
  },
  statLabel: {
    fontSize: 10,
    color: Colors.textSecondary,
    marginBottom: 2,
  },
  statValue: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  negativeWarning: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    padding: 8,
    backgroundColor: Colors.error + '10',
    borderRadius: 8,
    gap: 6,
  },
  negativeWarningText: {
    fontSize: 11,
    color: Colors.error,
  },
  filterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
    gap: 8,
  },
  filterLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  filterChip: {
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 16,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  filterChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterChipText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  filterChipTextActive: {
    color: Colors.white,
  },
  clearFilter: {
    backgroundColor: Colors.primary + '15',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
  },
  clearFilterText: {
    fontSize: 12,
    color: Colors.primary,
    textAlign: 'center',
  },
  recordCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  recordHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 12,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  recordInvoice: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  recordCustomer: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusBadgeText: {
    fontSize: 11,
    fontWeight: '600',
  },
  recordDetails: {
    gap: 6,
  },
  recordRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  recordLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  recordValue: {
    fontSize: 12,
    color: Colors.textPrimary,
  },
  conditionsNote: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    padding: 8,
    backgroundColor: Colors.warning + '10',
    borderRadius: 8,
    gap: 6,
  },
  conditionsNoteText: {
    fontSize: 11,
    color: Colors.warning,
    flex: 1,
  },
  uploadSection: {
    gap: 16,
  },
  uploadCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: Colors.border,
    borderStyle: 'dashed',
  },
  uploadTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 12,
  },
  uploadSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
    textAlign: 'center',
  },
  templateBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 8,
    marginTop: 16,
    gap: 8,
  },
  templateBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  uploadInputWrapper: {
    width: '100%',
    marginTop: 16,
  },
  uploadBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    borderRadius: 8,
    gap: 8,
  },
  uploadBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.white,
  },
  uploadResult: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 16,
    borderRadius: 12,
    marginTop: 16,
    width: '100%',
    gap: 12,
  },
  uploadResultContent: {
    flex: 1,
  },
  uploadResultTitle: {
    fontSize: 14,
    fontWeight: '600',
  },
  uploadResultText: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  instructionsCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  instructionsTitle: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  rule: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
    gap: 8,
  },
  ruleText: {
    fontSize: 13,
    color: Colors.textSecondary,
    flex: 1,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    width: '100%',
    maxWidth: 400,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 20,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  inputLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  input: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  savePaymentBtn: {
    backgroundColor: Colors.success,
    flexDirection: 'row',
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
    gap: 8,
  },
  savePaymentBtnText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: '600',
  },
  // Incentive Type Selector Styles
  incentiveTypeContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 16,
  },
  incentiveTypeBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    backgroundColor: Colors.white,
    gap: 6,
  },
  incentiveTypeBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  incentiveTypeBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.primary,
  },
  incentiveTypeBtnTextActive: {
    color: Colors.white,
  },
  
  // View Report Button
  viewReportBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    gap: 4,
  },
  viewReportBtnText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
  },
  
  // Employee Report Modal Styles
  reportHeader: {
    alignItems: 'center',
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    marginBottom: 16,
  },
  reportEmployeeName: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  reportEmployeeId: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  reportSummary: {
    backgroundColor: Colors.background,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  reportStatRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  reportStatItem: {
    alignItems: 'center',
  },
  reportStatValue: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.primary,
  },
  reportStatLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  reportSectionTitle: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
    marginTop: 8,
  },
  reportFinancials: {
    backgroundColor: Colors.background,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  reportFinRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  reportFinLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  reportFinValue: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  reportTypes: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 16,
  },
  reportTypeItem: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.background,
    padding: 12,
    borderRadius: 12,
    gap: 8,
  },
  reportTypeName: {
    flex: 1,
    fontSize: 12,
    color: Colors.textSecondary,
  },
  reportTypeCount: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  reportMonthly: {
    backgroundColor: Colors.background,
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
  },
  reportMonthRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  reportMonthName: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
    width: 80,
  },
  reportMonthSchemes: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  reportMonthAmount: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.success,
  },
  reportPayments: {
    backgroundColor: Colors.background,
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
  },
  reportPaymentRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  reportPaymentDate: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  reportPaymentNotes: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  reportPaymentAmount: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.success,
  },
  reportActions: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 8,
  },
  reportPayBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.success,
    paddingVertical: 12,
    borderRadius: 8,
    gap: 8,
  },
  reportPayBtnText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: '600',
  },
  reportViewRecordsBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary + '15',
    paddingVertical: 12,
    borderRadius: 8,
    gap: 8,
  },
  reportViewRecordsBtnText: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: '600',
  },
  // Bulk Payment Styles
  bulkSummaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  bulkSummaryStat: {
    alignItems: 'center',
  },
  bulkSummaryValue: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.primary,
  },
  bulkSummaryLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  selectedCountText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  selectedAmountText: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.success,
    marginTop: 4,
  },
  bulkPayBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.success,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 8,
    gap: 8,
  },
  bulkPayBtnText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: '600',
  },
  branchHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingBottom: 12,
    marginBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  branchName: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  branchSubtext: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  selectAllBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
    gap: 4,
  },
  selectAllBtnText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.primary,
  },
  deselectAllBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.backgroundLight,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
    gap: 4,
  },
  deselectAllBtnText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  bulkEmployeeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    paddingHorizontal: 8,
    marginBottom: 4,
    borderRadius: 8,
    backgroundColor: Colors.backgroundLight,
  },
  bulkEmployeeRowSelected: {
    backgroundColor: Colors.primary + '10',
    borderWidth: 1,
    borderColor: Colors.primary + '30',
  },
  bulkCheckbox: {
    marginRight: 12,
  },
  bulkEmployeeInfo: {
    flex: 1,
  },
  bulkEmployeeName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  bulkEmployeeId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  bulkEmployeeAmount: {
    alignItems: 'flex-end',
  },
  bulkAmountValue: {
    fontSize: 15,
    fontWeight: '700',
    color: Colors.error,
  },
  bulkAmountLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyStateText: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 16,
  },
  emptyStateSubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
});
