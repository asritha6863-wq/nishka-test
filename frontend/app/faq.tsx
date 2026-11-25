import React, { useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView } from 'react-native';
import { router } from 'expo-router';
import { Colors } from '../constants/Colors';
import { BackButton } from '../components/BackButton';

const FAQ_DATA = [
  {
    category: 'General',
    items: [
      { q: 'What is Nishka One?', a: 'Nishka One is the Simply Seamless hub for Nishka Jewellery. It manages employee performance, assessments, SOPs, helpdesk tickets, and more.' },
      { q: 'How do I login to the app?', a: 'Use your Employee ID and password. If you cannot login, contact your HR department (Employee 110) or the admin.' },
      { q: 'Who do I contact for technical issues?', a: 'For technical issues with the app, contact the HR department or raise a helpdesk ticket from the Helpdesk module.' },
    ]
  },
  {
    category: 'Performance & Assessment',
    items: [
      { q: 'How are performance scores calculated?', a: 'Performance scores are based on the assessment forms filled by your managers and reviewers. Each form has weighted sections that contribute to your overall score.' },
      { q: 'How often are assessments conducted?', a: 'Assessments are conducted quarterly as part of regular performance check-ins. Your manager will notify you when an assessment is due.' },
      { q: 'Can I see my own assessment results?', a: 'Yes, once your assessment is completed and approved, you can view your scores and feedback in the Score Dashboard module.' },
    ]
  },
  {
    category: 'Leave & Attendance',
    items: [
      { q: 'How do I apply for leave?', a: 'Leave requests can be submitted through the HR Hub module. Select your leave type, dates, and submit for approval.' },
      { q: 'What is the leave approval process?', a: 'Leave requests go through your direct manager for approval. In case of extended leave, additional approval from the department head may be required.' },
    ]
  },
  {
    category: 'SOPs & Training',
    items: [
      { q: 'What are SOPs?', a: 'Standard Operating Procedures (SOPs) are documented processes that outline how specific tasks should be performed. All employees are required to read and acknowledge relevant SOPs.' },
      { q: 'How do I acknowledge an SOP?', a: 'Open the SOP from the SOP Hub, read it completely, and click the Acknowledge button at the bottom.' },
    ]
  },
  {
    category: 'Helpdesk',
    items: [
      { q: 'How do I raise a helpdesk ticket?', a: 'Go to the Helpdesk module from the home screen, tap "Create Ticket", fill in the details and submit. You will be notified of updates.' },
      { q: 'How long does it take to resolve a ticket?', a: 'Resolution time depends on the priority and SLA settings. Critical issues are addressed within 4 hours, high priority within 8 hours, and standard tickets within 24-48 hours.' },
    ]
  },
];

export default function FAQScreen() {
  const [expandedCat, setExpandedCat] = useState<string | null>('General');
  const [expandedQ, setExpandedQ] = useState<string | null>(null);

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView style={styles.scroll}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>FAQ</Text>
          <Text style={styles.subtitle}>Frequently Asked Questions</Text>
        </View>

        <TouchableOpacity style={[styles.categoryCard, styles.categoryHeader]} onPress={() => router.push('/help/tutorials' as any)} testID="faq-tutorials-link">
          <Text style={styles.categoryTitle}>Step-by-step guides for your modules</Text>
          <Text style={styles.chevron}>{'>'}</Text>
        </TouchableOpacity>

        {FAQ_DATA.map(cat => (
          <View key={cat.category} style={styles.categoryCard}>
            <TouchableOpacity
              style={styles.categoryHeader}
              onPress={() => setExpandedCat(expandedCat === cat.category ? null : cat.category)}
            >
              <Text style={styles.categoryTitle}>{cat.category}</Text>
              <Text style={styles.chevron}>{expandedCat === cat.category ? '-' : '+'}</Text>
            </TouchableOpacity>

            {expandedCat === cat.category && cat.items.map((item, idx) => (
              <View key={idx} style={styles.qaItem}>
                <TouchableOpacity
                  style={styles.questionRow}
                  onPress={() => setExpandedQ(expandedQ === `${cat.category}-${idx}` ? null : `${cat.category}-${idx}`)}
                >
                  <Text style={styles.questionText}>{item.q}</Text>
                  <Text style={styles.qChevron}>{expandedQ === `${cat.category}-${idx}` ? '-' : '+'}</Text>
                </TouchableOpacity>
                {expandedQ === `${cat.category}-${idx}` && (
                  <Text style={styles.answerText}>{item.a}</Text>
                )}
              </View>
            ))}
          </View>
        ))}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { flex: 1 },
  header: { padding: 20, paddingTop: 12 },
  backBtn: { marginBottom: 12 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  categoryCard: { backgroundColor: Colors.cardBackground, marginHorizontal: 16, marginBottom: 12, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  categoryHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16 },
  categoryTitle: { fontSize: 18, fontWeight: '700', color: Colors.primary },
  chevron: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  qaItem: { borderTopWidth: 1, borderTopColor: Colors.border, paddingHorizontal: 16 },
  questionRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 14 },
  questionText: { flex: 1, fontSize: 15, fontWeight: '600', color: Colors.textPrimary, marginRight: 12 },
  qChevron: { fontSize: 18, color: Colors.textSecondary },
  answerText: { fontSize: 14, color: Colors.textSecondary, lineHeight: 22, paddingBottom: 14 },
});
