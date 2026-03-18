import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface SOPStep {
  step_no: number;
  step_title: string;
  step_description: string;
  attachment_url?: string;
}

interface SOP {
  sop_code: string;
  title: string;
  category: string;
  department: string;
  country_scope: string;
  description: string;
  steps: SOPStep[];
  roles_applicable: string[];
  status: string;
  version: string;
  created_at: string;
  updated_at?: string;
}

export default function SOPDetailPage() {
  const router = useRouter();
  const { sop_code } = useLocalSearchParams<{ sop_code: string }>();
  const user = useAuthStore((state) => state.user);
  const [sop, setSOP] = useState<SOP | null>(null);
  const [loading, setLoading] = useState(true);
  const [acknowledging, setAcknowledging] = useState(false);
  const [isAcknowledged, setIsAcknowledged] = useState(false);
  const [expandedSteps, setExpandedSteps] = useState<number[]>([]);

  useEffect(() => {
    loadSOP();
    checkAcknowledgment();
  }, [sop_code]);

  const loadSOP = async () => {
    try {
      const response = await api.get(`/sops/${sop_code}`);
      setSOP(response.data);
      // Expand first step by default
      if (response.data.steps?.length > 0) {
        setExpandedSteps([1]);
      }
    } catch (error) {
      console.error('Failed to load SOP:', error);
      Alert.alert('Error', 'Failed to load SOP details');
    } finally {
      setLoading(false);
    }
  };

  const checkAcknowledgment = async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/sops/acknowledgments/${user.employee_id}`);
      const acks = response.data;
      setIsAcknowledged(acks.some((a: any) => a.sop_code === sop_code));
    } catch (error) {
      console.error('Failed to check acknowledgment:', error);
    }
  };

  const handleAcknowledge = async () => {
    if (!user?.employee_id || !sop_code) return;
    
    setAcknowledging(true);
    try {
      await api.post('/sops/acknowledge', {
        employee_id: user.employee_id,
        sop_code: sop_code
      });
      setIsAcknowledged(true);
      Alert.alert('Success', 'SOP acknowledged successfully! This has been recorded.');
    } catch (error) {
      console.error('Failed to acknowledge SOP:', error);
      Alert.alert('Error', 'Failed to acknowledge SOP');
    } finally {
      setAcknowledging(false);
    }
  };

  const toggleStep = (stepNo: number) => {
    setExpandedSteps(prev => 
      prev.includes(stepNo) 
        ? prev.filter(s => s !== stepNo)
        : [...prev, stepNo]
    );
  };

  const getCategoryColor = (category: string) => {
    const colors: Record<string, string> = {
      store_operations: '#4CAF50',
      sales: '#2196F3',
      inventory: '#FF9800',
      security: '#F44336',
      finance: '#9C27B0',
      hr: '#E91E63',
      customer_service: '#00BCD4',
    };
    return colors[category] || Colors.primary;
  };

  const getCategoryIcon = (category: string) => {
    const icons: Record<string, string> = {
      store_operations: 'storefront-outline',
      sales: 'cart-outline',
      inventory: 'cube-outline',
      security: 'shield-checkmark-outline',
      finance: 'cash-outline',
      hr: 'people-outline',
      customer_service: 'heart-outline',
    };
    return icons[category] || 'document-outline';
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading SOP...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!sop) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
            <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
          </TouchableOpacity>
          <Text style={styles.headerTitle}>SOP Not Found</Text>
        </View>
        <View style={styles.errorContainer}>
          <Ionicons name="alert-circle-outline" size={64} color={Colors.error} />
          <Text style={styles.errorText}>This SOP could not be found.</Text>
          <TouchableOpacity style={styles.backBtn} onPress={() => router.back()}>
            <Text style={styles.backBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  const categoryColor = getCategoryColor(sop.category);

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <View style={styles.headerContent}>
          <Text style={styles.sopCode}>{sop.sop_code}</Text>
          <Text style={styles.headerTitle} numberOfLines={1}>{sop.title}</Text>
        </View>
        {/* Edit button for HR/Admin */}
        {['hr', 'superadmin', 'coo'].includes(user?.role || '') && (
          <View style={styles.adminButtons}>
            <TouchableOpacity 
              onPress={() => router.push(`/hr/sop-report?sop_code=${sop.sop_code}`)}
              style={styles.reportButton}
              testID="view-report-button"
            >
              <Ionicons name="stats-chart-outline" size={22} color={Colors.primary} />
            </TouchableOpacity>
            <TouchableOpacity 
              onPress={() => router.push(`/hr/sop-edit?sop_code=${sop.sop_code}`)}
              style={styles.editButton}
              testID="edit-sop-button"
            >
              <Ionicons name="create-outline" size={22} color={Colors.primary} />
            </TouchableOpacity>
          </View>
        )}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* SOP Info Card */}
        <View style={styles.infoCard}>
          <View style={styles.infoHeader}>
            <View style={[styles.categoryIcon, { backgroundColor: categoryColor + '20' }]}>
              <Ionicons name={getCategoryIcon(sop.category) as any} size={28} color={categoryColor} />
            </View>
            <View style={styles.infoMeta}>
              <View style={[styles.categoryBadge, { backgroundColor: categoryColor + '20' }]}>
                <Text style={[styles.categoryBadgeText, { color: categoryColor }]}>
                  {sop.category.replace('_', ' ')}
                </Text>
              </View>
              <View style={styles.metaRow}>
                <Ionicons name="business-outline" size={14} color={Colors.textSecondary} />
                <Text style={styles.metaText}>{sop.department}</Text>
              </View>
              <View style={styles.metaRow}>
                <Ionicons name="globe-outline" size={14} color={Colors.textSecondary} />
                <Text style={styles.metaText}>{sop.country_scope}</Text>
              </View>
            </View>
          </View>
          
          <Text style={styles.sopTitle}>{sop.title}</Text>
          <Text style={styles.sopDescription}>{sop.description}</Text>
          
          <View style={styles.infoBadges}>
            <View style={styles.infoBadge}>
              <Ionicons name="document-text-outline" size={16} color={Colors.textSecondary} />
              <Text style={styles.infoBadgeText}>Version {sop.version}</Text>
            </View>
            <View style={[styles.infoBadge, sop.status === 'active' && styles.activeBadge]}>
              <Ionicons 
                name={sop.status === 'active' ? 'checkmark-circle' : 'pause-circle'} 
                size={16} 
                color={sop.status === 'active' ? Colors.success : Colors.textSecondary} 
              />
              <Text style={[
                styles.infoBadgeText,
                sop.status === 'active' && { color: Colors.success }
              ]}>
                {sop.status.charAt(0).toUpperCase() + sop.status.slice(1)}
              </Text>
            </View>
          </View>

          {/* Applicable Roles */}
          {sop.roles_applicable?.length > 0 && (
            <View style={styles.rolesSection}>
              <Text style={styles.rolesLabel}>Applicable to:</Text>
              <View style={styles.rolesContainer}>
                {sop.roles_applicable.map((role, idx) => (
                  <View key={idx} style={styles.roleBadge}>
                    <Text style={styles.roleBadgeText}>{role}</Text>
                  </View>
                ))}
              </View>
            </View>
          )}
        </View>

        {/* Steps Section */}
        <View style={styles.stepsSection}>
          <Text style={styles.sectionTitle}>
            Procedure Steps ({sop.steps?.length || 0})
          </Text>
          
          {sop.steps?.map((step, index) => (
            <TouchableOpacity 
              key={step.step_no}
              style={styles.stepCard}
              onPress={() => toggleStep(step.step_no)}
              activeOpacity={0.8}
            >
              <View style={styles.stepHeader}>
                <View style={[styles.stepNumber, { backgroundColor: categoryColor }]}>
                  <Text style={styles.stepNumberText}>{step.step_no}</Text>
                </View>
                <Text style={styles.stepTitle}>{step.step_title}</Text>
                <Ionicons 
                  name={expandedSteps.includes(step.step_no) ? 'chevron-up' : 'chevron-down'} 
                  size={20} 
                  color={Colors.textSecondary} 
                />
              </View>
              
              {expandedSteps.includes(step.step_no) && (
                <View style={styles.stepContent}>
                  <Text style={styles.stepDescription}>{step.step_description}</Text>
                  {step.attachment_url && (
                    <TouchableOpacity style={styles.attachmentLink}>
                      <Ionicons name="attach" size={16} color={Colors.primary} />
                      <Text style={styles.attachmentText}>View Attachment</Text>
                    </TouchableOpacity>
                  )}
                </View>
              )}
            </TouchableOpacity>
          ))}
        </View>

        {/* Acknowledgment Section */}
        <View style={styles.acknowledgmentSection}>
          {isAcknowledged ? (
            <View style={styles.acknowledgedCard}>
              <Ionicons name="checkmark-circle" size={32} color={Colors.success} />
              <View style={styles.acknowledgedContent}>
                <Text style={styles.acknowledgedTitle}>SOP Acknowledged</Text>
                <Text style={styles.acknowledgedText}>
                  You have read and understood this SOP.
                </Text>
              </View>
            </View>
          ) : (
            <View style={styles.acknowledgeCard}>
              <Text style={styles.acknowledgeTitle}>Acknowledge this SOP</Text>
              <Text style={styles.acknowledgeText}>
                By clicking below, you confirm that you have read and understood this Standard Operating Procedure.
              </Text>
              <TouchableOpacity 
                style={[styles.acknowledgeBtn, acknowledging && styles.acknowledgeBtnDisabled]}
                onPress={handleAcknowledge}
                disabled={acknowledging}
              >
                {acknowledging ? (
                  <ActivityIndicator size="small" color={Colors.white} />
                ) : (
                  <>
                    <Ionicons name="checkmark-circle-outline" size={20} color={Colors.white} />
                    <Text style={styles.acknowledgeBtnText}>I Acknowledge</Text>
                  </>
                )}
              </TouchableOpacity>
            </View>
          )}
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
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
    color: Colors.textSecondary,
    fontSize: 14,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
    marginRight: 8,
  },
  headerContent: {
    flex: 1,
  },
  sopCode: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
    textTransform: 'uppercase',
  },
  headerTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  adminButtons: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  reportButton: {
    padding: 8,
  },
  editButton: {
    padding: 8,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  errorContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  errorText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
    marginBottom: 24,
  },
  backBtn: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 8,
  },
  backBtnText: {
    color: Colors.white,
    fontWeight: '600',
  },
  // Info Card
  infoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  infoHeader: {
    flexDirection: 'row',
    marginBottom: 16,
  },
  categoryIcon: {
    width: 56,
    height: 56,
    borderRadius: 14,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 14,
  },
  infoMeta: {
    flex: 1,
    justifyContent: 'center',
  },
  categoryBadge: {
    alignSelf: 'flex-start',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
    marginBottom: 6,
  },
  categoryBadgeText: {
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 4,
    gap: 6,
  },
  metaText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  sopTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 10,
  },
  sopDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    lineHeight: 22,
    marginBottom: 16,
  },
  infoBadges: {
    flexDirection: 'row',
    gap: 12,
  },
  infoBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: Colors.background,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
  },
  activeBadge: {
    backgroundColor: Colors.success + '15',
  },
  infoBadgeText: {
    fontSize: 12,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  rolesSection: {
    marginTop: 16,
    paddingTop: 16,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  rolesLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  rolesContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  roleBadge: {
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: 12,
  },
  roleBadgeText: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '500',
    textTransform: 'capitalize',
  },
  // Steps Section
  stepsSection: {
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  stepCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  stepHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
  },
  stepNumber: {
    width: 28,
    height: 28,
    borderRadius: 14,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
  },
  stepNumberText: {
    color: Colors.white,
    fontSize: 13,
    fontWeight: '700',
  },
  stepTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  stepContent: {
    paddingHorizontal: 14,
    paddingBottom: 14,
    paddingTop: 0,
    marginLeft: 40,
  },
  stepDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    lineHeight: 22,
  },
  attachmentLink: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    gap: 6,
  },
  attachmentText: {
    fontSize: 13,
    color: Colors.primary,
    fontWeight: '500',
  },
  // Acknowledgment Section
  acknowledgmentSection: {
    marginBottom: 20,
  },
  acknowledgedCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.success + '15',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.success + '30',
  },
  acknowledgedContent: {
    marginLeft: 14,
    flex: 1,
  },
  acknowledgedTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.success,
  },
  acknowledgedText: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  acknowledgeCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 20,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  acknowledgeTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  acknowledgeText: {
    fontSize: 13,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 16,
  },
  acknowledgeBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.success,
    paddingHorizontal: 24,
    paddingVertical: 14,
    borderRadius: 10,
    gap: 8,
  },
  acknowledgeBtnDisabled: {
    opacity: 0.6,
  },
  acknowledgeBtnText: {
    color: Colors.white,
    fontSize: 15,
    fontWeight: '600',
  },
});
