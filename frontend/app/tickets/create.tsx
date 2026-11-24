import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Image,
  Platform,
  Switch,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { EscalationPlanStrip } from '../../components/tickets/EscalationPlanStrip';
import { PaymentCorrectionForm, emptyPaymentCorrection, paymentCorrectionMissing, PaymentCorrectionValue } from '../../components/tickets/PaymentCorrectionForm';
import { BackButton } from '../../components/BackButton';
import { EmployeePicker, Person } from '../../components/EmployeePicker';
import { KycRequestForm, emptyKyc, kycMissing, KycValue } from '../../components/tickets/KycRequestForm';
import { SimDetailsForm, emptySim, simMissing, simPayload, SimValue } from '../../components/tickets/SimDetailsForm';
import { DeviceKindPicker, kindLabel } from '../../components/tickets/DeviceKindPicker';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';


interface TicketType {
  code: string;
  name: string;
  priority: string;
  sla_hours: number;
  category?: string;
  category_name?: string;
  for_whom_required?: boolean; // pt.516 — mistakes · cash/card corrections · laptop & system needs: the staff member must be picked
  mistake?: boolean;
}

interface Category {
  name: string;
  icon: string;
  color: string;
  types: TicketType[];
}

interface Attachment {
  name: string;
  uri: string;
  type: string;
  size?: number;
  base64?: string;
}

export default function CreateTicketPage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuthStore();
  
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [categories, setCategories] = useState<Record<string, Category>>({});
  const [stores, setStores] = useState<any[]>([]);
  const [userBranch, setUserBranch] = useState<any>(null);
  
  // Form state
  const [step, setStep] = useState(1); // 1: Category, 2: Type, 3: Details
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [selectedType, setSelectedType] = useState<TicketType | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [storeId, setStoreId] = useState(user?.branch_id || '');
  const [deviceName, setDeviceName] = useState('');
  const [emergency, setEmergency] = useState(false);
  const [isTest, setIsTest] = useState(false);   // pt.586 — SuperAdmin / 007: TEST-… number, left out of reports
  const [pm, setPm] = useState<PaymentCorrectionValue>(emptyPaymentCorrection()); // pt.329 — ITH017 structured form
  const isPm = selectedType?.code === 'ITH017';
  // pt.333 — "Request new laptop / mobile / device" (ITH018): device chips + for whom; Repair-or-Buy defaults to buy on the server
  const isSoftwareReq = selectedType?.code === 'ITH020';   // pt.588 — software / subscription is its own type (device flow, kind = software)
  const isDeviceReq = selectedType?.code === 'ITH018' || isSoftwareReq;
  const me: Person | null = user ? { employee_id: user.employee_id, name: user.name, designation: (user as any).designation, branch_id: user.branch_id } : null;
  const [forEmployee, setForEmployee] = useState<Person | null>(null);
  const [deviceKinds, setDeviceKinds] = useState<string[]>([]);   // pt.573 — one or more devices
  const [deviceSplit, setDeviceSplit] = useState(false);   // several devices: one ticket (default) or a ticket each
  const reqKinds = isSoftwareReq ? ['software'] : deviceKinds;
  const hasSim = !isSoftwareReq && deviceKinds.includes('sim');
  const [sim, setSim] = useState<SimValue>(emptySim());   // pt.559
  const needsFor = !!selectedType?.for_whom_required;
  const isKyc = selectedType?.code === 'ITH019'; // pt.516 — Marketing customer-details request
  const [kyc, setKyc] = useState<KycValue>(emptyKyc());
  const canKyc = !!user && (String((user as any).department || '').toUpperCase().includes('MARKETING') || user.role === 'superadmin' || ['064', '005', '007'].includes(user.employee_id) || !!(user as any).is_test_account);
  const canTest = user?.role === 'superadmin' || user?.employee_id === '007';
  const canFlagEmergency = !!user?.role && ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'coo', 'md', 'chairman', 'superadmin', 'hr'].includes(user.role);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [createdTicketId, setCreatedTicketId] = useState<string | null>(null);
  const [createdPlan, setCreatedPlan] = useState<any>(null);
  const [successMessage, setSuccessMessage] = useState('');

  // Fixed compression quality
  const compressionValue = 0.6;
  
  // Error state for validation (Alert.alert may be blocked in iframe/web)
  const [formError, setFormError] = useState('');

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user) {
      loadData();
    }
  }, [authLoading, user]);

  const loadData = async () => {
    try {
      const [catRes, storeRes] = await Promise.all([
        api.get('/ticket-categories'),
        api.get('/branches'),
      ]);
      setCategories(catRes.data);
      const branchList = storeRes.data || [];
      setStores(branchList);
      
      // Set default store from user's branch
      if (user?.branch_id) {
        setStoreId(user.branch_id);
        // Find the user's branch details
        const branch = branchList.find((b: any) => b.branch_id === user.branch_id);
        if (branch) {
          setUserBranch(branch);
        }
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  // Pick image from camera - with option for multiple captures
  const pickFromCamera = async () => {
    try {
      const { status } = await ImagePicker.requestCameraPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('Permission Required', 'Camera permission is needed to take photos');
        return;
      }

      // Loop for multiple photo capture
      let continueCapturing = true;
      while (continueCapturing) {
        const result = await ImagePicker.launchCameraAsync({
          mediaTypes: ImagePicker.MediaTypeOptions.Images,
          allowsEditing: false, // Disable editing for faster multi-capture
          quality: compressionValue,
          base64: true, // Get base64 for web compatibility
        });

        if (!result.canceled && result.assets[0]) {
          const asset = result.assets[0];
          const newAttachment: Attachment = {
            name: `photo_${Date.now()}.jpg`,
            uri: asset.uri,
            type: 'image/jpeg',
            base64: asset.base64,
          };
          setAttachments(prev => [...prev, newAttachment]);
          
          // Ask if user wants to take another photo
          await new Promise<void>((resolve) => {
            Alert.alert(
              'Photo Added',
              'Do you want to take another photo?',
              [
                { text: 'Yes, Take More', onPress: () => resolve() },
                { text: 'Done', onPress: () => { continueCapturing = false; resolve(); } },
              ]
            );
          });
        } else {
          continueCapturing = false;
        }
      }
    } catch (error) {
      console.error('Camera error:', error);
      Alert.alert('Error', 'Failed to access camera');
    }
  };

  // Pick images from gallery - multiple selection enabled
  const pickFromGallery = async () => {
    try {
      const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('Permission Required', 'Gallery permission is needed to select photos');
        return;
      }

      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images,
        allowsMultipleSelection: true,
        selectionLimit: 10, // Allow up to 10 images
        quality: compressionValue,
        base64: true,
      });

      if (!result.canceled && result.assets.length > 0) {
        const newAttachments = result.assets.map((asset, index) => ({
          name: `image_${Date.now()}_${index}.jpg`,
          uri: asset.uri,
          type: 'image/jpeg',
          base64: asset.base64,
        }));
        setAttachments(prev => [...prev, ...newAttachments]);
        Alert.alert('Success', `${result.assets.length} image(s) added`);
      }
    } catch (error) {
      console.error('Gallery error:', error);
      Alert.alert('Error', 'Failed to access gallery');
    }
  };

  // Pick PDF document - reads as base64 for web compatibility
  const pickDocument = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf'],
        copyToCacheDirectory: true,
      });

      if (!result.canceled && result.assets && result.assets[0]) {
        const doc = result.assets[0];
        let base64Data: string | undefined;

        // On web, read the file as base64 using fetch + blob
        if (Platform.OS === 'web' && doc.uri) {
          try {
            const response = await fetch(doc.uri);
            const blob = await response.blob();
            base64Data = await new Promise<string>((resolve, reject) => {
              const reader = new FileReader();
              reader.onloadend = () => {
                const result = reader.result as string;
                // Extract base64 part after the data URL prefix
                const base64 = result.split(',')[1] || result;
                resolve(base64);
              };
              reader.onerror = reject;
              reader.readAsDataURL(blob);
            });
          } catch (e) {
            console.error('Failed to read PDF as base64:', e);
          }
        }

        const newAttachment: Attachment = {
          name: doc.name,
          uri: doc.uri,
          type: doc.mimeType || 'application/pdf',
          size: doc.size,
          base64: base64Data,
        };
        setAttachments([...attachments, newAttachment]);
      }
    } catch (error) {
      console.error('Document picker error:', error);
      Alert.alert('Error', 'Failed to select document');
    }
  };

  // Remove attachment
  const removeAttachment = (index: number) => {
    const updated = [...attachments];
    updated.splice(index, 1);
    setAttachments(updated);
  };

  // Show attachment options
  const showAttachmentOptions = () => {
    Alert.alert(
      'Add Attachment',
      'Choose how you want to add an attachment',
      [
        { text: 'Take Photo', onPress: pickFromCamera },
        { text: 'Choose from Gallery', onPress: pickFromGallery },
        { text: 'Select PDF', onPress: pickDocument },
        { text: 'Cancel', style: 'cancel' },
      ]
    );
  };

  const selectCategory = (catKey: string) => {
    setSelectedCategory(catKey);
    setSelectedType(null);
    setStep(2);
  };

  const selectType = (type: TicketType) => {
    setSelectedType(type);
    setTitle(type.code === 'ITH020' ? '' : type.name);   // pt.588 — software: the user writes which one
    setStep(3);
  };

  // pt.539 — cash / card (payment-mode) differences go on IT's payment-mode form, never under Finance (same words as the server check)
  const PM_WORDS = /\b(cash\s*(?:[/&,+-]|and|to|or)?\s*card|card\s*(?:[/&,+-]|and|to|or)?\s*cash|payment[\s-]*mode|pay[\s-]*mode|mode\s+of\s+payment|wrong\s+(?:payment\s+)?mode)\b/i;
  const pmBlocked = selectedCategory === 'finance' && PM_WORDS.test(`${title} ${description}`);
  const goPmForm = () => {
    const pmType = categories?.it_hardware?.types.find((t) => t.code === 'ITH017');
    if (!pmType) return;
    setSelectedCategory('it_hardware');
    selectType(pmType);
  };


  const goBack = () => {
    if (createdTicketId) { // pt.506 — after creating, one tap leaves the form (the steps are not screens to walk back through)
      if (router.canGoBack()) router.back(); else router.replace('/modules/tickets-hub');
    } else if (step === 3) {
      setStep(2);
    } else if (step === 2) {
      setStep(1);
      setSelectedCategory(null);
    } else {
      router.back();
    }
  };

  const submitTicket = async () => {
    setFormError('');
    if (needsFor && !forEmployee) {
      setFormError(`Pick the staff member this ticket is for — “${selectedType?.name}” cannot be raised without choosing who it concerns.`);
      return;
    }
    if (isKyc) {
      const missing = [...kycMissing(kyc), ...(!storeId ? ['Store'] : [])];
      if (missing.length) { setFormError(`Please fill in: ${missing.join(', ')}`); return; }
    } else if (isPm) {
      const missing = [...paymentCorrectionMissing(pm), ...(!storeId ? ['Store'] : [])];
      if (missing.length) { setFormError(`Please fill in: ${missing.join(', ')}`); return; }
    } else if (isDeviceReq) {
      const missing = [...(!reqKinds.length ? ['Device type'] : []), ...(hasSim ? simMissing(sim) : []), ...(!forEmployee ? ['For whom'] : []), ...(!storeId ? ['Store'] : [])];
      if (missing.length) { setFormError(`Please fill in: ${missing.join(', ')}`); return; }
    } else if (!selectedType || !title || !description || !storeId) {
      const missing = [];
      if (!title) missing.push('Title');
      if (!description) missing.push('Description');
      if (!storeId) missing.push('Store');
      setFormError(`Please fill in: ${missing.join(', ')}`);
      return;
    }
    if (!selectedType) return;
    
    setSubmitting(true);
    try {
      // Create ticket first — pt.573: several devices raised "a ticket each" → one POST per device (attachments go on the first)
      const groups = isDeviceReq && !isSoftwareReq && deviceSplit && deviceKinds.length > 1 ? deviceKinds.map((k) => [k]) : [reqKinds];
      const ownTitle = !!title.trim() && title.trim() !== selectedType.name;
      const body = (kinds: string[]) => ({
        title: isDeviceReq && groups.length > 1 && ownTitle ? `${title.trim()} — ${kindLabel(kinds[0])}` : title,
        description,
        category: selectedCategory,
        type_code: selectedType.code,
        store_id: storeId,
        device_name: deviceName || null,
        emergency: canFlagEmergency && emergency && !isPm,
        payment_correction: isPm ? { invoice_no: pm.invoice_no.trim(), invoice_date: pm.invoice_date, amount: Number(pm.amount), wrong_mode: pm.wrong_mode, correct_mode: pm.correct_mode, reason: pm.reason.trim() } : undefined,
        for_employee: forEmployee && !isKyc ? { employee_id: forEmployee.employee_id } : undefined,
        kyc_request: isKyc ? kyc : undefined,
        device_kind: isDeviceReq ? kinds[0] : undefined,
        device_kinds: isDeviceReq ? kinds : undefined,
        sim_details: isDeviceReq && kinds.includes('sim') ? simPayload(sim) : undefined,
        is_test: canTest && isTest ? true : undefined,
      });
      const response = await api.post(`/tickets?created_by=${user?.employee_id}`, body(groups[0]));
      const more: string[] = [];
      for (const g of groups.slice(1)) {
        const r2 = await api.post(`/tickets?created_by=${user?.employee_id}`, body(g));
        if (r2.data?.ticket?.ticket_id) more.push(r2.data.ticket.ticket_id);
      }
      
      if (response.data.success) {
        const ticketId = response.data.ticket.ticket_id;
        let uploadedCount = 0;
        let failedCount = 0;
        
        // Upload attachments if any using base64 endpoint
        if (attachments.length > 0) {
          for (const attachment of attachments) {
            try {
              if (attachment.base64) {
                // Use base64 upload for images/PDFs with base64 data
                await api.post(`/tickets/${ticketId}/attachments/base64?uploaded_by=${user?.employee_id}`, {
                  filename: attachment.name,
                  content_type: attachment.type,
                  base64_data: attachment.base64,
                });
                uploadedCount++;
              } else if (Platform.OS !== 'web') {
                // For native mobile only: use FormData
                const formData = new FormData();
                formData.append('file', {
                  uri: attachment.uri,
                  type: attachment.type,
                  name: attachment.name,
                } as any);
                
                await api.post(`/tickets/${ticketId}/attachments?uploaded_by=${user?.employee_id}`, formData, {
                  headers: {
                    'Content-Type': 'multipart/form-data',
                  },
                });
                uploadedCount++;
              } else {
                // Web fallback: try to read as base64 via fetch
                try {
                  const resp = await fetch(attachment.uri);
                  const blob = await resp.blob();
                  const base64 = await new Promise<string>((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onloadend = () => {
                      const result = reader.result as string;
                      resolve(result.split(',')[1] || result);
                    };
                    reader.onerror = reject;
                    reader.readAsDataURL(blob);
                  });
                  await api.post(`/tickets/${ticketId}/attachments/base64?uploaded_by=${user?.employee_id}`, {
                    filename: attachment.name,
                    content_type: attachment.type,
                    base64_data: base64,
                  });
                  uploadedCount++;
                } catch (e) {
                  console.error('Web attachment fallback error:', e);
                  failedCount++;
                }
              }
            } catch (uploadError) {
              console.error('Attachment upload error:', uploadError);
              failedCount++;
            }
          }
        }
        
        let message = `Ticket ${ticketId} has been created successfully.`;
        if (response.data.ticket?.status === 'assigned') {
          message = `Ticket ${ticketId} has been created and assigned directly.`;
        } else if (response.data.ticket?.status === 'pending_approval') {
          message = `Ticket ${ticketId} has been created and sent for approval.`;
        }
        if (more.length) {
          message = `Tickets ${[ticketId, ...more].join(', ')} have been created — one for each device${response.data.ticket?.status === 'pending_approval' ? ', sent for approval together' : ''}.`;
        }
        if (uploadedCount > 0) {
          message += ` ${uploadedCount} attachment(s) uploaded${more.length ? ` to ${ticketId}` : ''}.`;
        }
        if (failedCount > 0) {
          message += ` ${failedCount} attachment(s) failed to upload.`;
        }
        
        // Show success state instead of Alert
        setCreatedTicketId(ticketId);
        setCreatedPlan(response.data.ticket?.escalation_plan || null);
        setSuccessMessage(message);
      }
    } catch (error: any) {
      console.error('Ticket creation error:', error);
      const errMsg = error.response?.data?.detail || 'Failed to create ticket. Please try again.';
      setFormError(errMsg);
    } finally {
      setSubmitting(false);
    }
  };

  const getPriorityColor = (priority: string) => {
    const colors: Record<string, string> = {
      critical: '#EF4444',
      high: '#F97316',
      medium: '#EAB308',
      low: '#3B82F6',
    };
    return colors[priority] || '#6B7280';
  };

  // Show loading while auth is being hydrated
  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading...'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Don't render anything if user not loaded (will redirect)
  if (!user) {
    return null;
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton onPress={goBack} />
        <Text style={styles.headerTitle}>
          {createdTicketId ? 'Ticket Created' : step === 1 ? 'Select Category' : step === 2 ? 'Select Issue Type' : 'Ticket Details'}
        </Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Progress */}
      {!createdTicketId && <View style={styles.progressContainer}>
        <View style={styles.progressBar}>
          <View style={[styles.progressFill, { width: `${(step / 3) * 100}%` }]} />
        </View>
        <Text style={styles.progressText}>Step {step} of 3</Text>
      </View>}

      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 100 }}>
        {/* Success Screen */}
        {createdTicketId ? (
          <View style={styles.stepContent}>
            <View style={{ alignItems: 'center', paddingVertical: 40 }}>
              <View style={{ width: 80, height: 80, borderRadius: 40, backgroundColor: '#10B98120', alignItems: 'center', justifyContent: 'center', marginBottom: 20 }}>
                <Ionicons name="checkmark-circle" size={50} color="#10B981" />
              </View>
              <Text style={{ fontSize: 22, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 }}>Ticket Created!</Text>
              <Text style={{ fontSize: 14, color: Colors.textSecondary, textAlign: 'center', lineHeight: 20, paddingHorizontal: 20 }}>{successMessage}</Text>
              <EscalationPlanStrip plan={createdPlan} testID="ticket-plan-success" />
              
              <View style={{ flexDirection: 'row', gap: 12, marginTop: 30, width: '100%' }}>
                <TouchableOpacity
                  style={{ flex: 1, backgroundColor: Colors.primary, paddingVertical: 14, borderRadius: 10, alignItems: 'center' }}
                  onPress={() => router.replace(`/tickets/${createdTicketId}`)}
                  testID="view-created-ticket-btn"
                >
                  <Text style={{ color: '#fff', fontWeight: '600', fontSize: 15 }}>View Ticket</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={{ flex: 1, backgroundColor: '#F3F4F6', paddingVertical: 14, borderRadius: 10, alignItems: 'center' }}
                  onPress={() => {
                    setCreatedTicketId(null);
                    setSuccessMessage('');
                    setStep(1);
                    setSelectedCategory(null);
                    setSelectedType(null);
                    setTitle('');
                    setDescription('');
                    setDeviceName('');
                    setAttachments([]);
                  }}
                  testID="create-another-ticket-btn"
                >
                  <Text style={{ color: Colors.textPrimary, fontWeight: '600', fontSize: 15 }}>Create Another</Text>
                </TouchableOpacity>
              </View>
            </View>
          </View>
        ) : (
        <>
        {/* Step 1: Category Selection */}
        {step === 1 && (
          <View style={styles.stepContent}>
            <Text style={styles.stepTitle}>What type of issue are you facing?</Text>
            <View style={styles.categoryGrid}>
              {Object.entries(categories).map(([key, cat]) => (
                <TouchableOpacity
                  key={key}
                  style={styles.categoryCard}
                  onPress={() => selectCategory(key)}
                  testID={`category-${key}`}
                >
                  <View style={[styles.categoryIcon, { backgroundColor: `${cat.color}20` }]}>
                    <Ionicons name={cat.icon as any} size={28} color={cat.color} />
                  </View>
                  <Text style={styles.categoryName}>{cat.name}</Text>
                  <Text style={styles.categoryCount}>{cat.types.length} issue types</Text>
                </TouchableOpacity>
              ))}
            </View>
          </View>
        )}

        {/* Step 2: Type Selection */}
        {step === 2 && selectedCategory && categories[selectedCategory] && (
          <View style={styles.stepContent}>
            <View style={styles.selectedCategoryBadge}>
              <Ionicons 
                name={categories[selectedCategory].icon as any} 
                size={16} 
                color={categories[selectedCategory].color} 
              />
              <Text style={styles.selectedCategoryText}>{categories[selectedCategory].name}</Text>
            </View>
            
            <Text style={styles.stepTitle}>Select the specific issue</Text>
            
            {/* pt.538 — cash / card difference raised under Finance → the payment-mode correction form (IT owner, Finance kept informed) */}
            {selectedCategory === 'finance' && !!categories.it_hardware?.types.find((t) => t.code === 'ITH017') && (
              <TouchableOpacity style={[styles.typeCard, { borderColor: '#F59E0B', borderWidth: 1.5 }]} onPress={goPmForm} testID="type-finance-cash-card-difference">
                <View style={styles.typeInfo}>
                  <Text style={styles.typeName}>Cash / card difference (wrong payment mode)</Text>
                  <Text style={styles.typeCode}>Handled by IT in JewelStep · Finance kept informed</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color="#B45309" />
              </TouchableOpacity>
            )}
            {categories[selectedCategory].types.filter((type) => type.code !== 'ITH019' || canKyc).map((type) => (
              <TouchableOpacity
                key={type.code}
                style={styles.typeCard}
                onPress={() => selectType(type)}
                testID={`type-${type.code}`}
              >
                <View style={styles.typeInfo}>
                  <Text style={styles.typeName}>{type.name}</Text>
                  <Text style={styles.typeCode}>{type.code}</Text>
                </View>
                <View style={styles.typeRight}>
                  <View style={[styles.priorityBadge, { backgroundColor: `${getPriorityColor(type.priority)}20` }]}>
                    <Text style={[styles.priorityText, { color: getPriorityColor(type.priority) }]}>
                      {type.priority.toUpperCase()}
                    </Text>
                  </View>
                  <Text style={styles.slaText}>SLA: {type.sla_hours}h</Text>
                </View>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {/* Step 3: Details */}
        {step === 3 && selectedType && (
          <View style={styles.stepContent}>
            {/* Selected Type Summary */}
            <View style={styles.selectedSummary}>
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Category:</Text>
                <Text style={styles.summaryValue}>{categories[selectedCategory!]?.name}</Text>
              </View>
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Issue Type:</Text>
                <Text style={styles.summaryValue}>{selectedType.name}</Text>
              </View>
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Priority:</Text>
                <View style={[styles.priorityBadge, { backgroundColor: `${getPriorityColor(selectedType.priority)}20` }]}>
                  <Text style={[styles.priorityText, { color: getPriorityColor(selectedType.priority) }]}>
                    {selectedType.priority.toUpperCase()}
                  </Text>
                </View>
              </View>
            </View>

            {/* pt.329 — payment-mode correction: structured form replaces title / description */}
            {isPm && <PaymentCorrectionForm value={pm} onChange={setPm} storeId={storeId} />}
            {/* pt.333 — device request: what + for whom; IT gets it with "Replace (buy)" already set and sends it to Procurement */}
            {isDeviceReq && (
              <View style={styles.deviceBox} testID="ticket-device-request">
                {isSoftwareReq
                  ? <Text style={styles.fieldHint} testID="ticket-software-note">Software / subscription — write which one in the title (e.g. "Kiro Pro subscription") and why it is needed below. Your manager approves → IT checks it → Procurement buys the licence in your name → IT sets it up.</Text>
                  : <DeviceKindPicker kinds={deviceKinds} onChange={setDeviceKinds} split={deviceSplit} onSplit={setDeviceSplit} hide={['software']} />}
                {!isSoftwareReq && <Text style={styles.fieldHint} testID="ticket-device-hint">Your store manager approves the need → IT checks it (spare device or buy) → it goes to Procurement as a purchase request in your name → when it arrives IT sets it up and hands it over to the person below.</Text>}
                {hasSim && <SimDetailsForm value={sim} onChange={setSim} />}
              </View>
            )}
            {isKyc && <KycRequestForm value={kyc} onChange={setKyc} stores={stores} />}
            {!isKyc && (
              <EmployeePicker value={forEmployee} onChange={setForEmployee} me={me} required={needsFor} testID="ticket-for"
                label={selectedType.mistake ? 'Staff member concerned' : needsFor ? 'For whom' : 'For whom (optional)'}
                hint={selectedType.mistake ? 'Required — pick the staff member who made the entry (it counts in the mistakes report). Use “For me” only if it was you.'
                  : isDeviceReq ? 'Required — who will use the device. Tap “For me” if it is for you.'
                    : needsFor ? 'Required — pick the staff member this is for. Tap “For me” if it is for you.'
                      : 'Leave as is when the issue is yours; pick a colleague when you are raising it for them.'} />
            )}
            {/* Form Fields */}
            {!isPm && !isKyc && <View style={styles.formSection}>
              <Text style={styles.fieldLabel}>{isSoftwareReq ? 'Which software / subscription?' : isDeviceReq ? 'Title (optional — filled in for you)' : 'Title *'}</Text>
              <TextInput
                style={styles.input}
                value={title}
                onChangeText={setTitle}
                placeholder={isSoftwareReq ? 'e.g. Kiro Pro subscription' : 'Brief description of the issue'}
                placeholderTextColor={Colors.textDisabled}
                testID="ticket-title-input"
              />
            </View>}

            {!isPm && !isKyc && <View style={styles.formSection}>
              <Text style={styles.fieldLabel}>{isDeviceReq ? 'Why is it needed? (optional)' : 'Description *'}</Text>
              <TextInput
                style={[styles.input, styles.textArea]}
                value={description}
                onChangeText={setDescription}
                placeholder={isSoftwareReq ? 'e.g. Needed for AI-assisted coding on the app project; monthly plan is enough.' : isDeviceReq ? 'e.g. The laptop in the store cabin is dead; needed for daily reports and JewelStep.' : "Provide detailed information about the issue. Include any error messages, what you were doing when it happened, and what you've already tried."}
                placeholderTextColor={Colors.textDisabled}
                multiline
                numberOfLines={5}
                textAlignVertical="top"
                testID="ticket-description-input"
              />
            </View>}

            {/* Store/Branch - Auto-selected based on user's branch */}
            {/* Only show store selection for users without a branch (like super admins/COO) */}
            {userBranch ? (
              <View style={styles.formSection}>
                <Text style={styles.fieldLabel}>Your Store</Text>
                <View style={styles.lockedBranchCard}>
                  <View style={styles.lockedBranchInfo}>
                    <Ionicons name="storefront" size={20} color={Colors.primary} />
                    <View style={styles.lockedBranchText}>
                      <Text style={styles.lockedBranchName}>{userBranch.name}</Text>
                      <Text style={styles.lockedBranchLocation}>{userBranch.location || 'Auto-selected from your profile'}</Text>
                    </View>
                  </View>
                  <View style={styles.autoSelectBadge}>
                    <Ionicons name="checkmark-circle" size={16} color="#10B981" />
                    <Text style={styles.autoSelectText}>Auto</Text>
                  </View>
                </View>
              </View>
            ) : (
              <View style={styles.formSection}>
                <Text style={styles.fieldLabel}>Store/Branch</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.storeScroll}>
                  {stores.map((store) => (
                    <TouchableOpacity
                      key={store.branch_id}
                      style={[styles.storeChip, storeId === store.branch_id && styles.storeChipActive]}
                      onPress={() => setStoreId(store.branch_id)}
                      testID={`ticket-store-${store.branch_id}`}
                    >
                      <Text style={[styles.storeChipText, storeId === store.branch_id && styles.storeChipTextActive]}>
                        {store.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </ScrollView>
              </View>
            )}

            <View style={styles.formSection}>
              <Text style={styles.fieldLabel}>Device/Equipment (Optional)</Text>
              <TextInput
                style={styles.input}
                value={deviceName}
                onChangeText={setDeviceName}
                placeholder="e.g., POS Counter 2, Printer Station 1"
                placeholderTextColor={Colors.textDisabled}
              />
            </View>

            {/* pt.324 — Emergency flag: managers / directors only */}
            {canFlagEmergency && !isPm && (
              <TouchableOpacity style={[styles.emergencyCard, emergency && styles.emergencyCardOn]} onPress={() => setEmergency((v) => !v)} activeOpacity={0.8} testID="ticket-emergency-toggle" data-testid="ticket-emergency-toggle" accessibilityRole="switch" accessibilityState={{ checked: emergency }}>
                <View style={{ flex: 1 }}>
                  <Text style={[styles.emergencyTitle, emergency && { color: '#B91C1C' }]} testID="ticket-emergency-title">{emergency ? 'Emergency — ON' : 'Emergency'}</Text>
                  <Text style={styles.emergencyHint}>
                    {emergency
                      ? 'Must be resolved within 1 day. Still open on day 2 → Level 2 is informed; day 3 → Level 3.'
                      : 'Store cannot bill / trade safely? Flag it — IT gets 1 day and it escalates faster.'}
                  </Text>
                </View>
                <Switch value={emergency} onValueChange={setEmergency} trackColor={{ true: '#FCA5A5', false: '#D1D5DB' }} thumbColor={emergency ? '#B91C1C' : '#fff'} />
              </TouchableOpacity>
            )}

            {/* pt.586 — test ticket: own TEST-… series, alerts go out marked [TEST], never counted in reports / dashboards */}
            {canTest && (
              <TouchableOpacity style={[styles.emergencyCard, isTest && { borderColor: '#7C3AED', backgroundColor: '#F5F3FF' }]} onPress={() => setIsTest((v) => !v)} activeOpacity={0.8} testID="ticket-test-toggle" data-testid="ticket-test-toggle" accessibilityRole="switch" accessibilityState={{ checked: isTest }}>
                <View style={{ flex: 1 }}>
                  <Text style={[styles.emergencyTitle, isTest && { color: '#6D28D9' }]} testID="ticket-test-title">{isTest ? 'This is a test ticket — ON' : 'This is a test ticket'}</Text>
                  <Text style={styles.emergencyHint}>
                    {isTest
                      ? 'Numbered TEST-…, alerts go out marked [TEST], and it never counts in reports or the dashboard.'
                      : 'Testing a flow? Mark it so it gets a TEST-… number and stays out of reports.'}
                  </Text>
                </View>
                <Switch value={isTest} onValueChange={setIsTest} trackColor={{ true: '#C4B5FD', false: '#D1D5DB' }} thumbColor={isTest ? '#6D28D9' : '#fff'} />
              </TouchableOpacity>
            )}

            {/* Attachments Section */}
            <View style={styles.formSection}>
              <Text style={styles.fieldLabel}>Attachments (Optional)</Text>
              <Text style={styles.fieldHint}>Add photos or PDF documents to help explain the issue</Text>
              
              {/* Attachment previews */}
              {attachments.length > 0 && (
                <View style={styles.attachmentsList}>
                  {attachments.map((attachment, index) => (
                    <View key={index} style={styles.attachmentItem}>
                      {attachment.type.startsWith('image/') ? (
                        <Image source={{ uri: attachment.uri }} style={styles.attachmentThumbnail} />
                      ) : (
                        <View style={styles.pdfThumbnail}>
                          <Ionicons name="document-text" size={24} color={Colors.primary} />
                        </View>
                      )}
                      <Text style={styles.attachmentName} numberOfLines={1}>{attachment.name}</Text>
                      <TouchableOpacity
                        style={styles.removeAttachmentBtn}
                        onPress={() => removeAttachment(index)}
                      >
                        <Ionicons name="close-circle" size={22} color="#EF4444" />
                      </TouchableOpacity>
                    </View>
                  ))}
                </View>
              )}

              {/* Add attachment buttons */}
              <View style={styles.attachmentButtons}>
                <TouchableOpacity style={styles.attachmentButton} onPress={pickFromCamera}>
                  <Ionicons name="camera-outline" size={22} color={Colors.primary} />
                  <Text style={styles.attachmentButtonText}>Camera</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.attachmentButton} onPress={pickFromGallery}>
                  <Ionicons name="images-outline" size={22} color={Colors.primary} />
                  <Text style={styles.attachmentButtonText}>Gallery</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.attachmentButton} onPress={pickDocument}>
                  <Ionicons name="document-outline" size={22} color={Colors.primary} />
                  <Text style={styles.attachmentButtonText}>PDF</Text>
                </TouchableOpacity>
              </View>
            </View>

            {/* pt.539 — cash / card (payment-mode) differences cannot be raised under Finance */}
            {pmBlocked && (
              <View style={styles.pmBlock} testID="ticket-pm-blocked">
                <Ionicons name="hand-left-outline" size={18} color="#B45309" />
                <View style={{ flex: 1 }}>
                  <Text style={styles.pmBlockTitle}>Cash / card difference? Use the payment-mode form</Text>
                  <Text style={styles.pmBlockText}>Wrong payment mode (cash / card / Tabby) is corrected by IT in JewelStep — Finance is kept informed. It cannot be sent under Finance.</Text>
                  <TouchableOpacity style={styles.pmBlockBtn} onPress={goPmForm} testID="ticket-pm-redirect"><Text style={styles.pmBlockBtnText}>Open the payment-mode form</Text></TouchableOpacity>
                </View>
              </View>
            )}

            {/* Error Banner */}
            {formError ? (
              <View style={styles.errorBanner} testID="ticket-form-error">
                <Ionicons name="alert-circle" size={18} color="#EF4444" />
                <Text style={styles.errorText}>{formError}</Text>
              </View>
            ) : null}

            {/* Submit Button */}
            <TouchableOpacity
              style={[styles.submitButton, (submitting || pmBlocked) && styles.submitButtonDisabled]}
              onPress={submitTicket}
              disabled={submitting || pmBlocked}
              testID="ticket-submit-btn"
            >
              {submitting ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <>
                  <Ionicons name="send" size={20} color="#fff" />
                  <Text style={styles.submitButtonText}>Submit Ticket</Text>
                </>
              )}
            </TouchableOpacity>
            
            <Text style={styles.submitHint}>
              {user?.role && ['manager', 'director', 'hod', 'coo', 'md', 'chairman', 'superadmin', 'hr'].includes(user.role)
                ? 'Your ticket will be directly assigned to the relevant department.'
                : user?.branch_id === 'HO'
                  ? 'Your ticket will be sent to your Department Head for approval before being assigned.'
                  : 'Your ticket will be sent to your Branch Manager/Director for approval before being assigned.'}
            </Text>
          </View>
        )}
        </>
        )}
      </ScrollView>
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
  progressContainer: {
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
  },
  progressBar: {
    height: 4,
    backgroundColor: Colors.border,
    borderRadius: 2,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: Colors.primary,
    borderRadius: 2,
  },
  progressText: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 6,
    textAlign: 'center',
  },
  content: {
    flex: 1,
  },
  stepContent: {
    padding: 16,
  },
  stepTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  categoryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  categoryCard: {
    width: '47%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  categoryIcon: {
    width: 56,
    height: 56,
    borderRadius: 28,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  categoryName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  categoryCount: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  selectedCategoryBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    backgroundColor: Colors.cardBackground,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 16,
    gap: 6,
  },
  selectedCategoryText: {
    fontSize: 13,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  typeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  typeInfo: {
    flex: 1,
  },
  typeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  typeCode: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  typeRight: {
    alignItems: 'flex-end',
  },
  priorityBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  priorityText: {
    fontSize: 10,
    fontWeight: '700',
  },
  slaText: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  selectedSummary: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  summaryLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
    width: 90,
  },
  summaryValue: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
    flex: 1,
  },
  formSection: {
    marginBottom: 18,
  },
  fieldLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  textArea: {
    minHeight: 120,
    textAlignVertical: 'top',
  },
  storeScroll: {
    flexDirection: 'row',
  },
  storeChip: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  storeChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  storeChipText: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  storeChipTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  pmBlock: { flexDirection: 'row', gap: 10, backgroundColor: '#FFFBEB', borderWidth: 1.5, borderColor: '#F59E0B', borderRadius: 12, padding: 12, marginBottom: 12 },
  pmBlockTitle: { fontSize: 14, fontWeight: '800', color: '#92400E' },
  pmBlockText: { fontSize: 12.5, color: '#92400E', marginTop: 3, lineHeight: 17 },
  pmBlockBtn: { alignSelf: 'flex-start', backgroundColor: '#B45309', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, marginTop: 8 },
  pmBlockBtnText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 16,
    borderRadius: 12,
    gap: 8,
    marginTop: 10,
  },
  submitButtonDisabled: {
    opacity: 0.6,
  },
  submitButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  submitHint: {
    fontSize: 12,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 12,
    lineHeight: 18,
  },
  emergencyCard: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderRadius: 12, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#FAFAFA', marginBottom: 20 },
  emergencyCardOn: { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  emergencyTitle: { fontSize: 14, fontWeight: '700', color: Colors.text },
  emergencyHint: { fontSize: 12, color: Colors.textSecondary, marginTop: 3, lineHeight: 17 },
  // Locked branch styles
  lockedBranchCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: `${Colors.primary}10`,
    borderWidth: 1,
    borderColor: `${Colors.primary}30`,
    borderRadius: 12,
    padding: 14,
  },
  lockedBranchInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  lockedBranchText: {
    gap: 2,
  },
  lockedBranchName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  lockedBranchLocation: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  autoSelectBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: '#D1FAE5',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
  },
  autoSelectText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#059669',
  },
  // Attachment styles
  deviceBox: { marginBottom: 4 },
  deviceChips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
  fieldHint: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 12,
    marginTop: -4,
  },
  attachmentsList: {
    marginBottom: 12,
  },
  attachmentItem: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 10,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 10,
  },
  attachmentThumbnail: {
    width: 48,
    height: 48,
    borderRadius: 8,
    backgroundColor: Colors.border,
  },
  pdfThumbnail: {
    width: 48,
    height: 48,
    borderRadius: 8,
    backgroundColor: `${Colors.primary}15`,
    alignItems: 'center',
    justifyContent: 'center',
  },
  attachmentName: {
    flex: 1,
    fontSize: 14,
    color: Colors.textPrimary,
  },
  removeAttachmentBtn: {
    padding: 4,
  },
  attachmentButtons: {
    flexDirection: 'row',
    gap: 10,
  },
  attachmentButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 10,
    paddingVertical: 12,
    gap: 6,
  },
  attachmentButtonText: {
    fontSize: 13,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FEE2E2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 10,
    padding: 12,
    marginBottom: 8,
    gap: 8,
  },
  errorText: {
    fontSize: 14,
    color: '#DC2626',
    fontWeight: '500',
    flex: 1,
  },
});
