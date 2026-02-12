import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Colors } from '../../constants/Colors';

// This is a UI MOCKUP/PREVIEW screen to show the side-by-side comparison design
// This screen demonstrates the proposed UI design for assessment comparison

interface RatingRowProps {
  label: string;
  selfRating: number;
  reviewerRating: number;
  maxRating: number;
}

const RatingRow = ({ label, selfRating, reviewerRating, maxRating }: RatingRowProps) => {
  const difference = reviewerRating - selfRating;
  const getDifferenceColor = () => {
    if (difference > 0) return Colors.success;
    if (difference < 0) return Colors.error;
    return Colors.textSecondary;
  };

  return (
    <View style={styles.ratingRow}>
      <View style={styles.ratingLabel}>
        <Text style={styles.ratingLabelText}>{label}</Text>
        <Text style={styles.maxRatingText}>/ {maxRating}</Text>
      </View>
      <View style={styles.ratingsContainer}>
        {/* Self Rating */}
        <View style={styles.ratingBox}>
          <Text style={styles.ratingValue}>{selfRating}</Text>
        </View>
        
        {/* Reviewer Rating */}
        <View style={[styles.ratingBox, styles.reviewerBox]}>
          <Text style={styles.ratingValue}>{reviewerRating}</Text>
        </View>
        
        {/* Difference Indicator */}
        <View style={[styles.differenceBox, { backgroundColor: getDifferenceColor() + '20' }]}>
          <Text style={[styles.differenceText, { color: getDifferenceColor() }]}>
            {difference > 0 ? '+' : ''}{difference}
          </Text>
        </View>
      </View>
    </View>
  );
};

export default function ComparisonPreview() {
  // Sample data for the mockup
  const mockData = {
    employee: {
      name: 'Rahul Sharma',
      employee_id: 'EMP001',
      department: 'Retail',
      branch: 'Mumbai Central',
    },
    assessment: {
      form_title: 'Monthly Performance Review - May 2025',
      period: 'May 2025',
      status: 'Reviewed',
    },
    ratings: {
      quantitative: [
        { label: 'Gold Jewellery Sales', selfRating: 12, reviewerRating: 14, maxRating: 15 },
        { label: 'Studded Jewellery Sales', selfRating: 13, reviewerRating: 11, maxRating: 15 },
        { label: 'Investment Scheme', selfRating: 10, reviewerRating: 10, maxRating: 15 },
        { label: 'Converting Sales', selfRating: 14, reviewerRating: 13, maxRating: 15 },
        { label: 'After Sales Service', selfRating: 8, reviewerRating: 9, maxRating: 10 },
      ],
      qualitative: [
        { label: 'Team Player', selfRating: 8, reviewerRating: 9, maxRating: 10 },
        { label: 'Behavior', selfRating: 9, reviewerRating: 8, maxRating: 10 },
        { label: 'Communication', selfRating: 7, reviewerRating: 8, maxRating: 10 },
      ],
    },
    totals: {
      selfTotal: 81,
      reviewerTotal: 82,
      maxTotal: 100,
    },
    comments: {
      self: 'I have worked hard this month to improve my sales performance. I believe I have exceeded targets in most areas.',
      reviewer: 'Good performance overall. Rahul has shown improvement in customer service. Continue focusing on studded jewellery sales.',
    },
  };

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.white} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Assessment Comparison</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView style={styles.scrollView} showsVerticalScrollIndicator={false}>
        {/* Employee Info Card */}
        <View style={styles.infoCard}>
          <View style={styles.employeeInfo}>
            <View style={styles.avatar}>
              <Text style={styles.avatarText}>{mockData.employee.name.charAt(0)}</Text>
            </View>
            <View style={styles.employeeDetails}>
              <Text style={styles.employeeName}>{mockData.employee.name}</Text>
              <Text style={styles.employeeId}>{mockData.employee.employee_id} • {mockData.employee.branch}</Text>
            </View>
          </View>
          <View style={styles.assessmentInfo}>
            <Text style={styles.formTitle}>{mockData.assessment.form_title}</Text>
            <View style={styles.statusBadge}>
              <Text style={styles.statusText}>{mockData.assessment.status}</Text>
            </View>
          </View>
        </View>

        {/* Legend */}
        <View style={styles.legendContainer}>
          <View style={styles.legendItem}>
            <View style={[styles.legendDot, { backgroundColor: Colors.primary }]} />
            <Text style={styles.legendText}>Self Rating</Text>
          </View>
          <View style={styles.legendItem}>
            <View style={[styles.legendDot, { backgroundColor: Colors.gold }]} />
            <Text style={styles.legendText}>Reviewer Rating</Text>
          </View>
          <View style={styles.legendItem}>
            <View style={[styles.legendDot, { backgroundColor: Colors.info }]} />
            <Text style={styles.legendText}>Difference</Text>
          </View>
        </View>

        {/* Column Headers */}
        <View style={styles.columnHeaders}>
          <Text style={styles.columnHeaderLabel}>Criteria</Text>
          <View style={styles.columnHeaderRatings}>
            <Text style={[styles.columnHeaderText, { color: Colors.primary }]}>Self</Text>
            <Text style={[styles.columnHeaderText, { color: Colors.gold }]}>Review</Text>
            <Text style={[styles.columnHeaderText, { color: Colors.info }]}>Diff</Text>
          </View>
        </View>

        {/* Quantitative Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Ionicons name="bar-chart" size={20} color={Colors.gold} />
            <Text style={styles.sectionTitle}>Quantitative Metrics (70 marks)</Text>
          </View>
          <View style={styles.ratingsCard}>
            {mockData.ratings.quantitative.map((item, index) => (
              <RatingRow
                key={index}
                label={item.label}
                selfRating={item.selfRating}
                reviewerRating={item.reviewerRating}
                maxRating={item.maxRating}
              />
            ))}
          </View>
        </View>

        {/* Qualitative Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Ionicons name="people" size={20} color={Colors.gold} />
            <Text style={styles.sectionTitle}>Qualitative Metrics (30 marks)</Text>
          </View>
          <View style={styles.ratingsCard}>
            {mockData.ratings.qualitative.map((item, index) => (
              <RatingRow
                key={index}
                label={item.label}
                selfRating={item.selfRating}
                reviewerRating={item.reviewerRating}
                maxRating={item.maxRating}
              />
            ))}
          </View>
        </View>

        {/* Total Score Summary */}
        <View style={styles.totalCard}>
          <Text style={styles.totalLabel}>TOTAL SCORE</Text>
          <View style={styles.totalScores}>
            <View style={styles.totalScoreItem}>
              <Text style={styles.totalScoreLabel}>Your Rating</Text>
              <Text style={[styles.totalScoreValue, { color: Colors.primary }]}>
                {mockData.totals.selfTotal}
              </Text>
            </View>
            <View style={styles.totalDivider} />
            <View style={styles.totalScoreItem}>
              <Text style={styles.totalScoreLabel}>Final Score</Text>
              <Text style={[styles.totalScoreValue, { color: Colors.gold }]}>
                {mockData.totals.reviewerTotal}
              </Text>
            </View>
          </View>
          <Text style={styles.outOfText}>out of {mockData.totals.maxTotal}</Text>
        </View>

        {/* Comments Section */}
        <View style={styles.commentsSection}>
          <Text style={styles.commentsSectionTitle}>Comments</Text>
          
          <View style={styles.commentCard}>
            <View style={styles.commentHeader}>
              <Ionicons name="person" size={18} color={Colors.primary} />
              <Text style={[styles.commentTitle, { color: Colors.primary }]}>Your Comments</Text>
            </View>
            <Text style={styles.commentText}>{mockData.comments.self}</Text>
          </View>

          <View style={styles.commentCard}>
            <View style={styles.commentHeader}>
              <Ionicons name="checkmark-circle" size={18} color={Colors.gold} />
              <Text style={[styles.commentTitle, { color: Colors.gold }]}>Reviewer's Feedback</Text>
            </View>
            <Text style={styles.commentText}>{mockData.comments.reviewer}</Text>
          </View>
        </View>

        {/* MOCKUP Notice */}
        <View style={styles.mockupNotice}>
          <Ionicons name="information-circle" size={20} color={Colors.info} />
          <Text style={styles.mockupText}>
            This is a UI MOCKUP showing how the side-by-side comparison will look.
            The actual data will come from the assessment API.
          </Text>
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
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.white,
  },
  placeholder: {
    width: 44,
  },
  scrollView: {
    flex: 1,
    paddingHorizontal: 16,
  },
  infoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  avatar: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.white,
  },
  employeeDetails: {
    marginLeft: 12,
  },
  employeeName: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.white,
  },
  employeeId: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  assessmentInfo: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  formTitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    flex: 1,
  },
  statusBadge: {
    backgroundColor: Colors.success + '20',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  statusText: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.success,
  },
  legendContainer: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 20,
    marginTop: 16,
    marginBottom: 8,
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  legendDot: {
    width: 12,
    height: 12,
    borderRadius: 6,
  },
  legendText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  columnHeaders: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    marginTop: 8,
  },
  columnHeaderLabel: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.textSecondary,
    textTransform: 'uppercase',
  },
  columnHeaderRatings: {
    flexDirection: 'row',
    gap: 16,
  },
  columnHeaderText: {
    fontSize: 12,
    fontWeight: 'bold',
    width: 40,
    textAlign: 'center',
  },
  section: {
    marginTop: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.gold,
  },
  ratingsCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  ratingRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  ratingLabel: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 4,
  },
  ratingLabelText: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
  maxRatingText: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  ratingsContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  ratingBox: {
    width: 40,
    height: 36,
    borderRadius: 8,
    backgroundColor: Colors.primary + '30',
    alignItems: 'center',
    justifyContent: 'center',
  },
  reviewerBox: {
    backgroundColor: Colors.gold + '30',
  },
  ratingValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.white,
  },
  differenceBox: {
    width: 40,
    height: 36,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  differenceText: {
    fontSize: 14,
    fontWeight: 'bold',
  },
  totalCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    marginTop: 24,
    borderWidth: 2,
    borderColor: Colors.gold,
    alignItems: 'center',
  },
  totalLabel: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.textSecondary,
    letterSpacing: 1,
    marginBottom: 16,
  },
  totalScores: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  totalScoreItem: {
    alignItems: 'center',
    paddingHorizontal: 24,
  },
  totalScoreLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  totalScoreValue: {
    fontSize: 36,
    fontWeight: 'bold',
  },
  totalDivider: {
    width: 2,
    height: 50,
    backgroundColor: Colors.border,
  },
  outOfText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  commentsSection: {
    marginTop: 24,
  },
  commentsSectionTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.white,
    marginBottom: 12,
  },
  commentCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  commentHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 8,
  },
  commentTitle: {
    fontSize: 14,
    fontWeight: 'bold',
  },
  commentText: {
    fontSize: 14,
    color: Colors.textSecondary,
    lineHeight: 20,
  },
  mockupNotice: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: Colors.info + '15',
    borderRadius: 12,
    padding: 16,
    marginTop: 24,
    borderWidth: 1,
    borderColor: Colors.info + '40',
  },
  mockupText: {
    flex: 1,
    fontSize: 12,
    color: Colors.info,
    lineHeight: 18,
  },
});
