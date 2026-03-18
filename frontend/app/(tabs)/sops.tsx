import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface SOP {
  id: string;
  sop_code: string;
  title: string;
  category: string;
  department: string;
  country_scope: string;
  description: string;
  status: string;
  version: string;
  created_at: string;
  acknowledged?: boolean;
}

const CATEGORIES = [
  { key: 'all', label: 'All', icon: 'grid-outline' },
  { key: 'store_operations', label: 'Store Ops', icon: 'storefront-outline' },
  { key: 'sales', label: 'Sales', icon: 'cart-outline' },
  { key: 'inventory', label: 'Inventory', icon: 'cube-outline' },
  { key: 'security', label: 'Security', icon: 'shield-checkmark-outline' },
  { key: 'finance', label: 'Finance', icon: 'cash-outline' },
  { key: 'hr', label: 'HR', icon: 'people-outline' },
  { key: 'customer_service', label: 'Customer', icon: 'heart-outline' },
];

export default function SOPsTab() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');

  const [acknowledgments, setAcknowledgments] = useState<string[]>([]);

  useEffect(() => {
    if (user?.role) {
      loadSOPs();
      loadAcknowledgments();
    }
  }, [user?.role]);

  const loadAcknowledgments = async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/sops/acknowledgments/${user.employee_id}`);
      const ackCodes = response.data.map((ack: any) => ack.sop_code);
      setAcknowledgments(ackCodes);
    } catch (error) {
      console.error('Failed to load acknowledgments:', error);
    }
  };

  const loadSOPs = async () => {
    try {
      const response = await api.get('/sops');
      // Filter SOPs based on user role
      const userRole = user?.role || 'employee';
      const isAdmin = ['hr', 'superadmin', 'coo'].includes(userRole);
      
      const filteredByRole = response.data.filter((sop: any) => {
        // Admins can see all SOPs
        if (isAdmin) return true;
        
        // Regular users only see active SOPs applicable to their role
        const isActive = sop.status === 'active';
        const isApplicable = sop.roles_applicable?.includes(userRole) || 
                            sop.roles_applicable?.includes('all');
        return isActive && isApplicable;
      });
      
      setSOPs(filteredByRole);
    } catch (error) {
      console.error('Failed to load SOPs:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadSOPs();
  };

  const filteredSOPs = sops.filter(sop => {
    const matchesSearch = sop.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
                          sop.sop_code.toLowerCase().includes(searchQuery.toLowerCase()) ||
                          sop.description.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = selectedCategory === 'all' || sop.category === selectedCategory;
    
    // For non-admin users, hide acknowledged SOPs
    const userRole = user?.role || 'employee';
    const isAdmin = ['hr', 'superadmin', 'coo'].includes(userRole);
    const isAcknowledged = acknowledgments.includes(sop.sop_code);
    const hideAcknowledged = !isAdmin && isAcknowledged;
    
    return matchesSearch && matchesCategory && !hideAcknowledged;
  });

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
          <Text style={styles.loadingText}>Loading SOPs...</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Check if user is admin
  const isAdmin = ['hr', 'superadmin', 'coo'].includes(user?.role || '');

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <Text style={styles.headerTitle}>Standard Operating Procedures</Text>
          <Text style={styles.headerSubtitle}>
            {filteredSOPs.length} SOPs available
          </Text>
        </View>
        {isAdmin && (
          <TouchableOpacity 
            style={styles.createBtn}
            onPress={() => router.push('/hr/sop-edit')}
          >
            <Ionicons name="add-circle" size={24} color={Colors.white} />
          </TouchableOpacity>
        )}
      </View>

      {/* Search Bar */}
      <View style={styles.searchContainer}>
        <Ionicons name="search-outline" size={20} color={Colors.textSecondary} />
        <TextInput
          style={styles.searchInput}
          placeholder="Search SOPs..."
          placeholderTextColor={Colors.textSecondary}
          value={searchQuery}
          onChangeText={setSearchQuery}
        />
        {searchQuery ? (
          <TouchableOpacity onPress={() => setSearchQuery('')}>
            <Ionicons name="close-circle" size={20} color={Colors.textSecondary} />
          </TouchableOpacity>
        ) : null}
      </View>

      {/* Category Filters */}
      <ScrollView 
        horizontal 
        showsHorizontalScrollIndicator={false}
        style={styles.categoryScroll}
        contentContainerStyle={styles.categoryContainer}
      >
        {CATEGORIES.map((cat) => (
          <TouchableOpacity
            key={cat.key}
            style={[
              styles.categoryChip,
              selectedCategory === cat.key && styles.categoryChipActive
            ]}
            onPress={() => setSelectedCategory(cat.key)}
          >
            <Ionicons 
              name={cat.icon as any} 
              size={16} 
              color={selectedCategory === cat.key ? Colors.white : Colors.primary} 
            />
            <Text style={[
              styles.categoryChipText,
              selectedCategory === cat.key && styles.categoryChipTextActive
            ]}>
              {cat.label}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {/* SOP List */}
      <ScrollView
        style={styles.sopList}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        {filteredSOPs.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="document-outline" size={64} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No SOPs found</Text>
            <Text style={styles.emptySubtext}>Try adjusting your search or filters</Text>
          </View>
        ) : (
          filteredSOPs.map((sop) => (
            <TouchableOpacity
              key={sop.id}
              style={styles.sopCard}
              onPress={() => router.push(`/sop/${sop.sop_code}`)}
            >
              <View style={[styles.sopIconContainer, { backgroundColor: getCategoryColor(sop.category) + '20' }]}>
                <Ionicons 
                  name={getCategoryIcon(sop.category) as any} 
                  size={24} 
                  color={getCategoryColor(sop.category)} 
                />
              </View>
              <View style={styles.sopContent}>
                <View style={styles.sopHeader}>
                  <Text style={styles.sopCode}>{sop.sop_code}</Text>
                  {sop.acknowledged && (
                    <View style={styles.acknowledgedBadge}>
                      <Ionicons name="checkmark-circle" size={14} color={Colors.success} />
                    </View>
                  )}
                </View>
                <Text style={styles.sopTitle}>{sop.title}</Text>
                <Text style={styles.sopDescription} numberOfLines={2}>
                  {sop.description}
                </Text>
                <View style={styles.sopMeta}>
                  <View style={[styles.categoryBadge, { backgroundColor: getCategoryColor(sop.category) + '20' }]}>
                    <Text style={[styles.categoryBadgeText, { color: getCategoryColor(sop.category) }]}>
                      {sop.category.replace('_', ' ')}
                    </Text>
                  </View>
                  <Text style={styles.sopVersion}>v{sop.version}</Text>
                </View>
              </View>
              <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
            </TouchableOpacity>
          ))
        )}
        <View style={{ height: 20 }} />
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
    justifyContent: 'space-between',
    padding: 20,
    paddingBottom: 12,
  },
  headerLeft: {
    flex: 1,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  createBtn: {
    backgroundColor: Colors.primary,
    width: 44,
    height: 44,
    borderRadius: 22,
    justifyContent: 'center',
    alignItems: 'center',
    shadowColor: Colors.primary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 6,
    elevation: 4,
  },
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 20,
    paddingHorizontal: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
    height: 48,
    gap: 10,
  },
  searchInput: {
    flex: 1,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  categoryScroll: {
    maxHeight: 56,
    marginTop: 12,
  },
  categoryContainer: {
    paddingHorizontal: 20,
    gap: 8,
  },
  categoryChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    backgroundColor: Colors.white,
    gap: 6,
  },
  categoryChipActive: {
    backgroundColor: Colors.primary,
  },
  categoryChipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.primary,
  },
  categoryChipTextActive: {
    color: Colors.white,
  },
  sopList: {
    flex: 1,
    paddingHorizontal: 20,
    paddingTop: 16,
  },
  sopCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopIconContainer: {
    width: 48,
    height: 48,
    borderRadius: 12,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 14,
  },
  sopContent: {
    flex: 1,
  },
  sopHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  sopCode: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
    textTransform: 'uppercase',
  },
  acknowledgedBadge: {
    marginLeft: 4,
  },
  sopTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 4,
  },
  sopDescription: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
    lineHeight: 18,
  },
  sopMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    gap: 10,
  },
  categoryBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  categoryBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  sopVersion: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 16,
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
});
