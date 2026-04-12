import React from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, Platform, Vibration } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { BarChart } from 'react-native-gifted-charts';
import { WColors, formatTimestamp } from './constants';
import { liveStyles } from './styles';

interface EntryViewProps {
  user: any;
  counterValue: string;
  setCounterValue: (v: string | ((p: string) => string)) => void;
  liveFeed: any[];
  shiftSummary: any;
  counterSaving: boolean;
  lastEntryFlash: string;
  hasUndone: boolean;
  rushStatus: any;
  todayLoggers: any[];
  isManager: boolean;
  isBranchMgmt: boolean;
  isOperational: boolean;
  isDirector: boolean;
  isManagerLevel: boolean;
  recordEntry: (category: 'purchase' | 'scheme') => void;
  undoLastEntry: () => void;
  initHourEntries: () => void;
  setShowBulkEntry: (v: boolean) => void;
  setShowAssignLogger: (v: boolean) => void;
  setShowSetTarget: (v: boolean) => void;
  setTargetInput: (v: string) => void;
  loadTodayLoggers: () => void;
}

export const EntryView: React.FC<EntryViewProps> = ({
  user, counterValue, setCounterValue, liveFeed, shiftSummary, counterSaving,
  lastEntryFlash, hasUndone, rushStatus, todayLoggers,
  isManager, isBranchMgmt, isOperational, isDirector, isManagerLevel,
  recordEntry, undoLastEntry, initHourEntries,
  setShowBulkEntry, setShowAssignLogger, setShowSetTarget, setTargetInput, loadTodayLoggers,
}) => {
  const s = shiftSummary;
  const numpadKeys = ['1','2','3','4','5','6','7','8','9','C','0','<'];
  const isRush = rushStatus?.is_rush;
  const staff = rushStatus?.staff;
  const isBasicEmployee = !isManager && !isBranchMgmt && !isOperational && !isDirector && !isManagerLevel;

  const canUndoTime = liveFeed.length > 0 && liveFeed[0].employee_id === user?.employee_id && !hasUndone && (() => {
    try {
      const entryTime = new Date(liveFeed[0].timestamp).getTime();
      return (Date.now() - entryTime) < 60000;
    } catch { return false; }
  })();

  return (
    <View style={{ flex: 1 }} data-testid="live-counter-view">
      {isRush && (
        <View style={liveStyles.rushBanner} data-testid="rush-indicator">
          <Ionicons name="warning" size={16} color="#FFF" />
          <Text style={liveStyles.rushText}>
            {rushStatus.rush.label} — {rushStatus.rush.groups} groups in {rushStatus.rush.window} min
          </Text>
        </View>
      )}

      {!isBasicEmployee && staff && (
        <View style={liveStyles.staffBar} data-testid="staff-bar">
          <Ionicons name="people" size={14} color={WColors.primary} />
          <Text style={liveStyles.staffText}>
            Staff: <Text style={{ fontWeight: '800' }}>{staff.checked_in}</Text>/{staff.total_assigned} present
          </Text>
          {isRush && staff.checked_in < 3 && (
            <View style={liveStyles.staffAlert}>
              <Text style={liveStyles.staffAlertText}>Low staff!</Text>
            </View>
          )}
        </View>
      )}

      {lastEntryFlash ? (
        <View style={liveStyles.flashBanner} data-testid="entry-flash">
          <Ionicons name="checkmark-circle" size={16} color="#FFF" />
          <Text style={liveStyles.flashText}>{lastEntryFlash} recorded</Text>
        </View>
      ) : null}

      <View style={liveStyles.summaryBanner} data-testid="shift-summary-banner">
        <View style={liveStyles.summaryRow}>
          <View style={liveStyles.summaryItem}>
            <Text style={liveStyles.summaryVal}>{s?.total_groups || 0}</Text>
            <Text style={liveStyles.summaryLabel}>Groups</Text>
          </View>
          <View style={liveStyles.summaryDivider} />
          <View style={liveStyles.summaryItem}>
            <Text style={liveStyles.summaryVal}>{s?.total_customers || 0}</Text>
            <Text style={liveStyles.summaryLabel}>People</Text>
          </View>
          <View style={liveStyles.summaryDivider} />
          <View style={liveStyles.summaryItem}>
            <Text style={[liveStyles.summaryVal, { color: '#10B981' }]}>{s?.purchase?.groups || 0}/{s?.purchase?.customers || 0}</Text>
            <Text style={liveStyles.summaryLabel}>Sales</Text>
          </View>
          <View style={liveStyles.summaryDivider} />
          <View style={liveStyles.summaryItem}>
            <Text style={[liveStyles.summaryVal, { color: '#3B82F6' }]}>{s?.scheme?.groups || 0}/{s?.scheme?.customers || 0}</Text>
            <Text style={liveStyles.summaryLabel}>Scheme</Text>
          </View>
        </View>
      </View>

      {!isBasicEmployee && s?.target ? (
        <View style={liveStyles.targetBar} data-testid="target-progress">
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
            <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.text }}>
              Daily Target: {s.target.current}/{s.target.daily_target} groups
            </Text>
            <Text style={{ fontSize: 22, fontWeight: '800', color: s.target.percentage >= 100 ? '#10B981' : s.target.percentage >= 70 ? WColors.accent : WColors.primary }}>
              {Math.min(s.target.percentage, 100).toFixed(0)}%
            </Text>
          </View>
          <View style={liveStyles.progressTrack}>
            <View style={[liveStyles.progressFill, {
              width: `${Math.min(s.target.percentage, 100)}%`,
              backgroundColor: s.target.percentage >= 100 ? '#10B981' : s.target.percentage >= 70 ? WColors.accent : WColors.primary,
            }]} />
          </View>
          {(isBranchMgmt || isOperational) && (
            <TouchableOpacity onPress={() => { setTargetInput(String(s.target.daily_target)); setShowSetTarget(true); }} style={{ marginTop: 4 }} data-testid="btn-edit-target">
              <Text style={{ fontSize: 11, color: WColors.info, fontWeight: '600' }}>Edit Target</Text>
            </TouchableOpacity>
          )}
        </View>
      ) : !isBasicEmployee && (isBranchMgmt || isOperational) ? (
        <TouchableOpacity style={liveStyles.setTargetBtn} onPress={() => setShowSetTarget(true)} data-testid="btn-set-target">
          <Ionicons name="flag-outline" size={16} color={WColors.primary} />
          <Text style={{ fontSize: 13, fontWeight: '600', color: WColors.primary, marginLeft: 6 }}>Set Daily Target</Text>
        </TouchableOpacity>
      ) : null}

      <View style={liveStyles.displayArea} data-testid="counter-display">
        <Text style={liveStyles.displayNumber} data-testid="counter-value">{counterValue || '0'}</Text>
      </View>

      <View style={liveStyles.categoryRow}>
        <TouchableOpacity style={[liveStyles.categoryBtn, { backgroundColor: '#10B981' }]} onPress={() => recordEntry('purchase')} disabled={counterSaving} activeOpacity={0.7} data-testid="btn-purchase">
          {counterSaving ? <ActivityIndicator color="#FFF" size="small" /> : (
            <>
              <Ionicons name="cart" size={20} color="#FFF" />
              <Text style={liveStyles.categoryBtnText}>SALES</Text>
              <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
            </>
          )}
        </TouchableOpacity>
        <TouchableOpacity style={[liveStyles.categoryBtn, { backgroundColor: '#3B82F6' }]} onPress={() => recordEntry('scheme')} disabled={counterSaving} activeOpacity={0.7} data-testid="btn-scheme">
          {counterSaving ? <ActivityIndicator color="#FFF" size="small" /> : (
            <>
              <Ionicons name="wallet" size={20} color="#FFF" />
              <Text style={liveStyles.categoryBtnText}>SCHEME</Text>
              <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
            </>
          )}
        </TouchableOpacity>
      </View>

      <View style={liveStyles.numpad} data-testid="numpad">
        {numpadKeys.map((key) => (
          <TouchableOpacity
            key={key}
            style={[liveStyles.numKey, key === 'C' && { backgroundColor: '#FEE2E2' }, key === '<' && { backgroundColor: '#FEF3C7' }]}
            activeOpacity={0.6}
            onPress={() => {
              if (key === 'C') setCounterValue('');
              else if (key === '<') setCounterValue((prev: string) => prev.slice(0, -1));
              else {
                setCounterValue((prev: string) => {
                  const newVal = prev + key;
                  return parseInt(newVal) <= 99 ? newVal : prev;
                });
              }
            }}
            data-testid={`numkey-${key === '<' ? 'back' : key}`}
          >
            <Text style={[liveStyles.numKeyText, key === 'C' && { color: WColors.danger }, key === '<' && { color: WColors.warning }]}>
              {key === '<' ? '\u232B' : key}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <View style={liveStyles.actionRow}>
        <TouchableOpacity style={[liveStyles.undoBtn, (!canUndoTime) && { opacity: 0.4 }]} onPress={undoLastEntry} disabled={!canUndoTime} data-testid="btn-undo">
          <Ionicons name="arrow-undo" size={16} color={canUndoTime ? WColors.danger : '#D1D5DB'} />
          <Text style={[liveStyles.undoBtnText, { color: canUndoTime ? WColors.danger : '#D1D5DB' }]}>
            {hasUndone ? 'Undone' : 'Undo'}
          </Text>
        </TouchableOpacity>
        <View style={{ flex: 1, flexDirection: 'row', justifyContent: 'flex-end', gap: 6 }}>
          {liveFeed.slice(0, 2).map((entry, i) => (
            <View key={entry.id} style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: i === 0 ? '#F0FDF4' : '#F9FAFB', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 }}>
              <View style={[liveStyles.feedDot, { backgroundColor: entry.category === 'purchase' ? '#10B981' : '#3B82F6', marginRight: 4, width: 6, height: 6, borderRadius: 3 }]} />
              <Text style={{ fontSize: 11, fontWeight: '600', color: WColors.text }}>{entry.group_size}</Text>
              <Text style={{ fontSize: 10, color: WColors.textLight, marginLeft: 3 }}>{formatTimestamp(entry.timestamp)}</Text>
            </View>
          ))}
        </View>
        {isBranchMgmt && (
          <TouchableOpacity style={[liveStyles.bulkBtn, { marginLeft: 6 }]} onPress={() => { initHourEntries(); setShowBulkEntry(true); }} data-testid="btn-bulk-entry">
            <Ionicons name="grid-outline" size={14} color={WColors.primary} />
            <Text style={[liveStyles.bulkBtnText, { fontSize: 10 }]}>Bulk</Text>
          </TouchableOpacity>
        )}
        {isBranchMgmt && (
          <TouchableOpacity style={[liveStyles.bulkBtn, { backgroundColor: '#FEF3C7', marginLeft: 4 }]} onPress={() => { loadTodayLoggers(); setShowAssignLogger(true); }} data-testid="btn-assign-logger">
            <Ionicons name="person-add-outline" size={14} color="#B45309" />
            <Text style={[liveStyles.bulkBtnText, { color: '#B45309', fontSize: 10 }]}>Assign</Text>
          </TouchableOpacity>
        )}
      </View>

      {!isBasicEmployee && todayLoggers.length > 0 && (
        <View style={liveStyles.loggerBar} data-testid="today-loggers">
          <Ionicons name="person-circle-outline" size={14} color={WColors.accent} />
          <Text style={liveStyles.loggerBarText}>
            Today's loggers: {todayLoggers.map((l: any) => l.name?.split(' ')[0]).join(', ')}
          </Text>
        </View>
      )}

      {!isBasicEmployee && isManager && s?.employees?.length > 0 && (
        <View style={liveStyles.leaderboard} data-testid="employee-leaderboard">
          <Text style={liveStyles.feedTitle}>Employee Stats Today</Text>
          {s.employees.map((emp: any, i: number) => (
            <View style={liveStyles.leaderRow} key={emp.employee_id}>
              <View style={liveStyles.leaderRank}>
                <Text style={liveStyles.leaderRankText}>{i + 1}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={liveStyles.leaderName}>{emp.employee_name}</Text>
                <Text style={liveStyles.leaderDetail}>
                  {emp.groups} groups, {emp.customers} people
                  {emp.purchase_customers > 0 && <Text style={{ color: '#10B981' }}>{' | '}{emp.purchase_customers} sales</Text>}
                  {emp.scheme_customers > 0 && <Text style={{ color: '#3B82F6' }}>{' | '}{emp.scheme_customers} scheme</Text>}
                </Text>
              </View>
            </View>
          ))}
        </View>
      )}

      {!isBasicEmployee && s?.hourly && s.hourly.some((h: any) => h.groups > 0) && (
        <View style={[liveStyles.feedSection, { marginBottom: 12 }]} data-testid="hourly-chart">
          <Text style={liveStyles.feedTitle}>Hourly Groups</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <BarChart
              data={s.hourly.filter((h: any) => h.groups > 0).map((h: any) => ({
                value: h.groups, label: h.label, frontColor: '#3B82F6',
                topLabelComponent: () => <Text style={{ fontSize: 10, color: WColors.text, marginBottom: 2, fontWeight: '700' }}>{h.groups}</Text>,
              }))}
              barWidth={32} spacing={14} noOfSections={4}
              maxValue={Math.ceil(Math.max(...s.hourly.map((h: any) => h.groups), 1) * 1.3)}
              yAxisThickness={1} xAxisThickness={1}
              xAxisLabelTextStyle={{ fontSize: 10, color: WColors.textLight }}
              yAxisTextStyle={{ fontSize: 10, color: WColors.textLight }}
              isAnimated barBorderRadius={4} height={140}
            />
          </ScrollView>
        </View>
      )}
    </View>
  );
};
