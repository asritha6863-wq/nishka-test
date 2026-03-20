// Shared Form Components and Styles
// This file contains reusable components and styles for form-related pages
import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  ActivityIndicator,
} from 'react-native';
import { Colors } from '../../constants/Colors';
import { Ionicons } from '@expo/vector-icons';

// ============ Status Utilities ============
export const getStatusColor = (status: string) => {
  switch (status?.toLowerCase()) {
    case 'published': return Colors.success;
    case 'draft': return '#9E9E9E';
    case 'pending_approval': return Colors.warning;
    case 'approved': return '#8BC34A';
    case 'rejected': return Colors.error;
    case 'pending_manager_review': return '#F59E0B';
    case 'pending_director_review': return '#3B82F6';
    case 'pending_coo_review': return '#8B5CF6';
    case 'completed': return Colors.success;
    default: return Colors.textSecondary;
  }
};

export const getStatusLabel = (status: string) => {
  switch (status?.toLowerCase()) {
    case 'draft': return 'Draft';
    case 'pending_approval': return 'Pending Approval';
    case 'approved': return 'Approved';
    case 'published': return 'Published';
    case 'rejected': return 'Rejected';
    case 'pending_manager_review': return 'Pending Manager';
    case 'pending_director_review': return 'Pending Director';
    case 'pending_coo_review': return 'Pending COO';
    case 'completed': return 'Completed';
    default: return status || 'Unknown';
  }
};

export const getFormTypeIcon = (formType: string) => {
  switch (formType?.toLowerCase()) {
    case 'assessment': return 'clipboard-outline';
    case 'survey': return 'stats-chart-outline';
    case 'feedback': return 'chatbubble-outline';
    case 'review': return 'star-outline';
    default: return 'document-text-outline';
  }
};

// ============ Shared Components ============

// Status Badge Component
export const StatusBadge: React.FC<{ status: string; size?: 'small' | 'medium' | 'large' }> = ({ 
  status, 
  size = 'medium' 
}) => {
  const fontSize = size === 'small' ? 9 : size === 'large' ? 13 : 11;
  const padding = size === 'small' ? 4 : size === 'large' ? 10 : 6;
  
  return (
    <View style={[
      styles.statusBadge,
      { 
        backgroundColor: getStatusColor(status) + '20',
        paddingHorizontal: padding + 4,
        paddingVertical: padding,
      }
    ]}>
      <View style={[styles.statusDot, { backgroundColor: getStatusColor(status) }]} />
      <Text style={[
        styles.statusText, 
        { color: getStatusColor(status), fontSize }
      ]}>
        {getStatusLabel(status)}
      </Text>
    </View>
  );
};

// Form Card Component
export const FormCard: React.FC<{
  form: any;
  onPress?: () => void;
  onEdit?: () => void;
  onPublish?: () => void;
  onViewResponses?: () => void;
  showActions?: boolean;
  userRole?: string;
}> = ({ form, onPress, onEdit, onPublish, onViewResponses, showActions = true, userRole }) => {
  const questionCount = form.questions?.length || form.question_count || 0;
  
  return (
    <TouchableOpacity 
      style={styles.formCard} 
      onPress={onPress}
      activeOpacity={0.7}
      data-testid={`form-card-${form.form_id}`}
    >
      <View style={styles.formCardHeader}>
        <View style={styles.formIconContainer}>
          <Ionicons 
            name={getFormTypeIcon(form.form_type)} 
            size={24} 
            color={Colors.primary} 
          />
        </View>
        <View style={styles.formCardInfo}>
          <Text style={styles.formTitle} numberOfLines={1}>{form.title}</Text>
          <Text style={styles.formMeta}>
            {form.form_type?.toUpperCase()} • {questionCount} Questions
          </Text>
        </View>
        <StatusBadge status={form.status} />
      </View>
      
      {form.description && (
        <Text style={styles.formDescription} numberOfLines={2}>
          {form.description}
        </Text>
      )}
      
      {showActions && (
        <View style={styles.formActions}>
          {onEdit && form.status === 'draft' && (
            <TouchableOpacity 
              style={[styles.actionBtn, styles.editBtn]}
              onPress={(e) => { e.stopPropagation(); onEdit(); }}
            >
              <Ionicons name="create-outline" size={14} color={Colors.white} />
              <Text style={styles.actionBtnText}>Edit</Text>
            </TouchableOpacity>
          )}
          {onPublish && (form.status === 'approved' || (form.status === 'draft' && userRole === 'superadmin')) && (
            <TouchableOpacity 
              style={[styles.actionBtn, styles.publishBtn]}
              onPress={(e) => { e.stopPropagation(); onPublish(); }}
            >
              <Ionicons name="send-outline" size={14} color={Colors.white} />
              <Text style={styles.actionBtnText}>Publish</Text>
            </TouchableOpacity>
          )}
          {onViewResponses && form.status === 'published' && (
            <TouchableOpacity 
              style={[styles.actionBtn, styles.responsesBtn]}
              onPress={(e) => { e.stopPropagation(); onViewResponses(); }}
            >
              <Ionicons name="list-outline" size={14} color={Colors.white} />
              <Text style={styles.actionBtnText}>Responses</Text>
            </TouchableOpacity>
          )}
        </View>
      )}
    </TouchableOpacity>
  );
};

// Loading Spinner
export const FormLoader: React.FC<{ message?: string }> = ({ message = 'Loading...' }) => (
  <View style={styles.loaderContainer}>
    <ActivityIndicator size="large" color={Colors.primary} />
    <Text style={styles.loaderText}>{message}</Text>
  </View>
);

// Empty State
export const FormEmptyState: React.FC<{ 
  title: string; 
  subtitle?: string; 
  icon?: string;
  action?: { label: string; onPress: () => void };
}> = ({ title, subtitle, icon = 'document-text-outline', action }) => (
  <View style={styles.emptyState}>
    <Ionicons name={icon as any} size={64} color={Colors.textDisabled} />
    <Text style={styles.emptyTitle}>{title}</Text>
    {subtitle && <Text style={styles.emptySubtitle}>{subtitle}</Text>}
    {action && (
      <TouchableOpacity style={styles.emptyAction} onPress={action.onPress}>
        <Text style={styles.emptyActionText}>{action.label}</Text>
      </TouchableOpacity>
    )}
  </View>
);

// Message Toast
export const MessageToast: React.FC<{
  type: 'success' | 'error' | 'info';
  message: string;
  onClose?: () => void;
}> = ({ type, message, onClose }) => {
  const bgColor = type === 'success' ? Colors.success : type === 'error' ? Colors.error : Colors.info;
  
  return (
    <View style={[styles.toast, { backgroundColor: bgColor }]}>
      <Ionicons 
        name={type === 'success' ? 'checkmark-circle' : type === 'error' ? 'alert-circle' : 'information-circle'} 
        size={20} 
        color={Colors.white} 
      />
      <Text style={styles.toastText}>{message}</Text>
      {onClose && (
        <TouchableOpacity onPress={onClose}>
          <Ionicons name="close" size={20} color={Colors.white} />
        </TouchableOpacity>
      )}
    </View>
  );
};

// Page Header
export const FormPageHeader: React.FC<{
  title: string;
  subtitle?: string;
  onBack?: () => void;
  rightAction?: React.ReactNode;
}> = ({ title, subtitle, onBack, rightAction }) => (
  <View style={styles.pageHeader}>
    {onBack && (
      <TouchableOpacity onPress={onBack} style={styles.backBtn}>
        <Ionicons name="arrow-back" size={24} color={Colors.text} />
      </TouchableOpacity>
    )}
    <View style={styles.headerTitleContainer}>
      <Text style={styles.pageTitle}>{title}</Text>
      {subtitle && <Text style={styles.pageSubtitle}>{subtitle}</Text>}
    </View>
    {rightAction && <View style={styles.headerRight}>{rightAction}</View>}
  </View>
);

// ============ Shared Styles ============
const styles = StyleSheet.create({
  // Status Badge
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 12,
    gap: 4,
  },
  statusDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  statusText: {
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  
  // Form Card
  formCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  formCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  formIconContainer: {
    width: 44,
    height: 44,
    borderRadius: 10,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
  },
  formCardInfo: {
    flex: 1,
  },
  formTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.text,
  },
  formMeta: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  formDescription: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 8,
    lineHeight: 18,
  },
  formActions: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  actionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 6,
  },
  actionBtnText: {
    color: Colors.white,
    fontSize: 12,
    fontWeight: '600',
  },
  editBtn: {
    backgroundColor: Colors.info,
  },
  publishBtn: {
    backgroundColor: Colors.success,
  },
  responsesBtn: {
    backgroundColor: Colors.primary,
  },
  
  // Loader
  loaderContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 40,
  },
  loaderText: {
    marginTop: 12,
    fontSize: 14,
    color: Colors.textSecondary,
  },
  
  // Empty State
  emptyState: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 40,
    minHeight: 300,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.text,
    marginTop: 16,
  },
  emptySubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 8,
    maxWidth: 280,
  },
  emptyAction: {
    marginTop: 20,
    backgroundColor: Colors.primary,
    paddingHorizontal: 20,
    paddingVertical: 10,
    borderRadius: 8,
  },
  emptyActionText: {
    color: Colors.white,
    fontWeight: '600',
  },
  
  // Toast
  toast: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: 12,
    borderRadius: 8,
    marginHorizontal: 16,
    marginBottom: 16,
  },
  toastText: {
    flex: 1,
    color: Colors.white,
    fontSize: 14,
  },
  
  // Page Header
  pageHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.white,
  },
  backBtn: {
    marginRight: 12,
    padding: 4,
  },
  headerTitleContainer: {
    flex: 1,
  },
  pageTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.text,
  },
  pageSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  headerRight: {
    marginLeft: 12,
  },
});

export default styles;
