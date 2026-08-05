import React from 'react';
import { View, Text, ScrollView, ActivityIndicator, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors } from './constants';
import { styles } from './styles';

const STORE_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21];
const categoryColors: Record<string, string> = { STAFFING: '#3B82F6', BREAKS: '#10B981', CONVERSION: '#F59E0B', PATTERN: '#8B5CF6', ACTION: '#EF4444', ANALYSIS: '#6B7280' };
const priorityColors: Record<string, string> = { HIGH: '#EF4444', MEDIUM: '#F59E0B', LOW: '#10B981' };

interface InsightsViewProps {
  heatmapData: any;
  aiInsights: any;
  insightsLoading: boolean;
  onRefresh?: () => void;
}

export const InsightsView: React.FC<InsightsViewProps> = ({ heatmapData, aiInsights, insightsLoading, onRefresh }) => (
  <View>
    <View style={styles.chartContainer}>
      <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
        <Ionicons name="grid-outline" size={16} color={WColors.primary} />
        <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0 }]}>Peak Hours Heatmap</Text>
      </View>
      <Text style={{ fontSize: 10, color: WColors.textLight, marginBottom: 10 }}>Average footfall (people) by day & hour (darker = busier)</Text>
      {heatmapData?.grid ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          <View>
            <View style={{ flexDirection: 'row', marginLeft: 40 }}>
              {STORE_HOURS.map(h => (
                <Text key={h} style={{ width: 32, fontSize: 8, textAlign: 'center', color: WColors.textLight }}>
                  {h > 12 ? `${h-12}P` : h === 12 ? '12P' : `${h}A`}
                </Text>
              ))}
            </View>
            {heatmapData.grid.map((row: any) => (
              <View key={row.day} style={{ flexDirection: 'row', alignItems: 'center', marginVertical: 1 }}>
                <Text style={{ width: 38, fontSize: 10, fontWeight: '600', color: WColors.text }}>{row.day}</Text>
                {STORE_HOURS.map((h: number) => {
                  const cell = row.hours[h];
                  const avg = cell?.avg_walk_ins || 0;
                  const intensity = heatmapData.max_avg > 0 ? avg / heatmapData.max_avg : 0;
                  const bg = intensity === 0 ? '#F3F4F6' : intensity < 0.25 ? '#DBEAFE' : intensity < 0.5 ? '#93C5FD' : intensity < 0.75 ? '#3B82F6' : '#1E3A8A';
                  const txtColor = intensity > 0.5 ? '#FFF' : WColors.text;
                  return (
                    <View key={h} style={{ width: 30, height: 24, margin: 1, borderRadius: 3, backgroundColor: bg, justifyContent: 'center', alignItems: 'center' }}>
                      <Text style={{ fontSize: 7, color: txtColor, fontWeight: intensity > 0.5 ? '700' : '400' }}>{avg > 0 ? Math.round(avg) : ''}</Text>
                    </View>
                  );
                })}
              </View>
            ))}
            <View style={{ flexDirection: 'row', marginTop: 8, marginLeft: 40, alignItems: 'center' }}>
              <Text style={{ fontSize: 9, color: WColors.textLight, marginRight: 6 }}>Low</Text>
              {['#F3F4F6', '#DBEAFE', '#93C5FD', '#3B82F6', '#1E3A8A'].map((c, i) => (
                <View key={i} style={{ width: 20, height: 10, backgroundColor: c, borderRadius: 2, marginRight: 2 }} />
              ))}
              <Text style={{ fontSize: 9, color: WColors.textLight, marginLeft: 4 }}>High</Text>
            </View>
          </View>
        </ScrollView>
      ) : <ActivityIndicator size="small" color={WColors.primary} />}
      {heatmapData?.top_peaks?.length > 0 && (
        <View style={{ marginTop: 12 }}>
          <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.text, marginBottom: 4 }}>Top Peak Slots</Text>
          {heatmapData.top_peaks.map((p: any, i: number) => (
            <View key={i} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 3 }}>
              <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: i === 0 ? '#EF4444' : i === 1 ? '#F59E0B' : '#3B82F6', justifyContent: 'center', alignItems: 'center' }}>
                <Text style={{ color: '#FFF', fontSize: 9, fontWeight: '700' }}>{i + 1}</Text>
              </View>
              <Text style={{ fontSize: 12, marginLeft: 8, color: WColors.text }}>
                <Text style={{ fontWeight: '700' }}>{p.day} {p.hour}</Text> — avg {p.avg} footfall
              </Text>
            </View>
          ))}
        </View>
      )}
    </View>

    <View style={[styles.chartContainer, { borderLeftWidth: 3, borderLeftColor: '#8B5CF6' }]}>
      <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
        <Ionicons name="sparkles" size={16} color="#8B5CF6" />
        <Text style={[styles.chartTitle, { marginLeft: 6, marginBottom: 0, color: '#8B5CF6' }]}>AI Staffing Insights</Text>
        <View style={{ flex: 1 }} />
        {onRefresh && (
          <TouchableOpacity
            onPress={onRefresh}
            disabled={insightsLoading}
            style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#F5F3FF', borderColor: '#DDD6FE', borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, opacity: insightsLoading ? 0.5 : 1 }}
            testID="ai-insights-refresh"
          >
            <Ionicons name="refresh" size={13} color="#8B5CF6" />
            <Text style={{ fontSize: 11, fontWeight: '700', color: '#8B5CF6' }}>Refresh</Text>
          </TouchableOpacity>
        )}
      </View>
      {aiInsights && !insightsLoading && aiInsights.cached && (
        <Text style={{ fontSize: 9.5, color: WColors.textLight, marginBottom: 6 }}>Saved analysis — tap Refresh to re-run with the latest data.</Text>
      )}
      {insightsLoading ? (
        <View style={{ padding: 20, alignItems: 'center' }}>
          <ActivityIndicator size="small" color="#8B5CF6" />
          <Text style={{ fontSize: 11, color: WColors.textLight, marginTop: 6 }}>Analyzing patterns with AI...</Text>
        </View>
      ) : aiInsights?.insights?.length > 0 ? (
        aiInsights.insights.map((ins: any, i: number) => (
          <View key={i} style={{ paddingVertical: 8, borderBottomWidth: i < aiInsights.insights.length - 1 ? 0.5 : 0, borderBottomColor: '#E5E7EB' }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 4 }}>
              <View style={{ paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, backgroundColor: (categoryColors[ins.category] || '#6B7280') + '20', marginRight: 6 }}>
                <Text style={{ fontSize: 9, fontWeight: '700', color: categoryColors[ins.category] || '#6B7280' }}>{ins.category}</Text>
              </View>
              <View style={{ paddingHorizontal: 5, paddingVertical: 1, borderRadius: 3, backgroundColor: (priorityColors[ins.priority] || '#6B7280') + '20' }}>
                <Text style={{ fontSize: 8, fontWeight: '700', color: priorityColors[ins.priority] || '#6B7280' }}>{ins.priority}</Text>
              </View>
            </View>
            <Text style={{ fontSize: 12, color: WColors.text, lineHeight: 18 }}>{ins.recommendation}</Text>
            {ins.time_context && (
              <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 3 }}>
                <Ionicons name="time-outline" size={11} color={WColors.textLight} />
                <Text style={{ fontSize: 10, color: WColors.textLight, marginLeft: 4 }}>{ins.time_context}</Text>
              </View>
            )}
          </View>
        ))
      ) : <Text style={styles.noData}>No insights available. Add more walk-in data for AI analysis.</Text>}
    </View>
  </View>
);
