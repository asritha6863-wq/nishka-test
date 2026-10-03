import React from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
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
  branchEmployees: any[];
  attendedBy: string;
  setAttendedBy: (v: string) => void;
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
  lastEntryFlash, hasUndone, rushStatus, todayLoggers, branchEmployees, attendedBy, setAttendedBy,
  isManager, isBranchMgmt, isOperational, isDirector, isManagerLevel,
  recordEntry, undoLastEntry, initHourEntries,
  setShowBulkEntry, setShowAssignLogger, setShowSetTarget, setTargetInput, loadTodayLoggers,
}) => {
  const s = shiftSummary;
  const numpadKeys = ['1','2','3','4','5','6','7','8','9','C','0','<'];
  const isBasicEmployee = !isManager && !isBranchMgmt && !isOperational && !isDirector && !isManagerLevel;

  const canUndoTime = liveFeed.length > 0 && liveFeed[0].employee_id === user?.employee_id && !hasUndone && (() => {
    try {
      const entryTime = new Date(liveFeed[0].timestamp).getTime();
      return (Date.now() - entryTime) < 60000;
    } catch { return false; }
  })();

  return (
    <View style={{ flex: 1 }} data-testid="live-counter-view">
      {lastEntryFlash ? (
        <View style={liveStyles.flashBanner} data-testid="entry-flash">
          <Ionicons name="checkmark-circle" size={16} color="#FFF" />
          <Text style={liveStyles.flashText}>{lastEntryFlash} recorded</Text>
        </View>
      ) : null}

      {/* pt.312 — management tools up top (user request): Bulk hourly upload, Assign today's logger, Set target.
          Managers, store/zonal directors and HO/COO roles; plain staff see nothing here. */}
      {(isOperational || isManagerLevel || isDirector || isBranchMgmt) && (
        <View style={toolStyles.row} testID="entry-tools" data-testid="entry-tools">
          {(isOperational || isManagerLevel || isDirector) && (
            <TouchableOpacity style={[toolStyles.btn, { backgroundColor: '#EEF2FF', borderColor: '#C7D2FE' }]} onPress={() => { initHourEntries(); setShowBulkEntry(true); }} testID="btn-bulk-entry" data-testid="btn-bulk-entry">
              <Ionicons name="grid-outline" size={18} color={WColors.primary} />
              <View style={{ flex: 1 }}>
                <Text style={[toolStyles.title, { color: WColors.primary }]}>Bulk entry</Text>
                <Text style={toolStyles.sub}>Hour-by-hour counts for a full day</Text>
              </View>
            </TouchableOpacity>
          )}
          {(isBranchMgmt || isOperational) && (
            <TouchableOpacity style={[toolStyles.btn, { backgroundColor: '#FEF3C7', borderColor: '#FDE68A' }]} onPress={() => { loadTodayLoggers(); setShowAssignLogger(true); }} testID="btn-assign-logger" data-testid="btn-assign-logger">
              <Ionicons name="person-add-outline" size={18} color="#B45309" />
              <View style={{ flex: 1 }}>
                <Text style={[toolStyles.title, { color: '#B45309' }]}>Assign logger</Text>
                <Text style={toolStyles.sub}>Who logs walk-ins today{todayLoggers?.length ? ` · ${todayLoggers.length} assigned` : ''}</Text>
              </View>
            </TouchableOpacity>
          )}
        </View>
      )}

      <View style={liveStyles.summaryBanner} testID="shift-summary-banner" data-testid="shift-summary-banner">
        <View style={liveStyles.summaryRow}>
          <View style={liveStyles.summaryItem}>
            <Text style={liveStyles.summaryVal}>{s?.total_groups || 0}</Text>
            <Text style={liveStyles.summaryLabel}>Total Groups</Text>
          </View>
          <View style={liveStyles.summaryDivider} />
          <View style={liveStyles.summaryItem}>
            <Text style={liveStyles.summaryVal}>{s?.total_customers || 0}</Text>
            <Text style={liveStyles.summaryLabel}>Total People</Text>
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
        <View style={liveStyles.targetBar} testID="target-progress" data-testid="target-progress">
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
            <TouchableOpacity onPress={() => { setTargetInput(String(s.target.daily_target)); setShowSetTarget(true); }} style={{ marginTop: 4 }} testID="btn-edit-target" data-testid="btn-edit-target">
              <Text style={{ fontSize: 11, color: WColors.info, fontWeight: '600' }}>Edit Target</Text>
            </TouchableOpacity>
          )}
        </View>
      ) : !isBasicEmployee && Array.isArray(s?.targets_breakdown) ? (
        <View style={liveStyles.targetBar} testID="targets-breakdown" data-testid="targets-breakdown">
          <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.text, marginBottom: 8 }}>Daily Targets by Store</Text>
          {s.targets_breakdown.length === 0 ? (
            <Text style={{ fontSize: 12, color: WColors.textLight }}>No store targets set yet. Each store's manager/director sets that store's daily target from their own branch view.</Text>
          ) : s.targets_breakdown.map((t: any) => {
            const pct = Math.min(t.percentage, 100);
            const col = t.percentage >= 100 ? '#10B981' : t.percentage >= 70 ? WColors.accent : WColors.primary;
            return (
              <View key={t.branch} style={{ marginBottom: 8 }} testID={`target-row-${t.branch}`} data-testid={`target-row-${t.branch}`}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginBottom: 3 }}>
                  <Text style={{ fontSize: 12, fontWeight: '600', color: WColors.text }}>{t.branch}</Text>
                  {t.target_set === false
                    ? <Text style={{ fontSize: 11, color: WColors.textLight }}>no target set</Text>
                    : <Text style={{ fontSize: 12, fontWeight: '700', color: col }}>{t.current}/{t.daily_target} · {pct.toFixed(0)}%</Text>}
                </View>
                {t.target_set !== false && (
                  <View style={liveStyles.progressTrack}>
                    <View style={[liveStyles.progressFill, { width: `${pct}%`, backgroundColor: col }]} />
                  </View>
                )}
              </View>
            );
          })}
        </View>
      ) : !isBasicEmployee && (isBranchMgmt || isOperational) ? (
        <TouchableOpacity style={liveStyles.setTargetBtn} onPress={() => setShowSetTarget(true)} testID="btn-set-target" data-testid="btn-set-target">
          <Ionicons name="flag-outline" size={16} color={WColors.primary} />
          <Text style={{ fontSize: 13, fontWeight: '600', color: WColors.primary, marginLeft: 6 }}>Set Daily Target</Text>
        </TouchableOpacity>
      ) : null}

      <View style={liveStyles.displayArea} data-testid="counter-display">
        <Text style={liveStyles.displayNumber} data-testid="counter-value">{counterValue || '0'}</Text>
      </View>

      {/* pt.107 — tag the staff member who attended this group (for per-staff conversion) */}
      {(branchEmployees?.length || 0) > 0 && (
        <View style={{ marginBottom: 10 }} testID="attended-by-selector">
          <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.textLight, marginBottom: 6, marginLeft: 2 }}>ATTENDED BY</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, paddingRight: 8 }}>
            <TouchableOpacity
              onPress={() => setAttendedBy('')}
              style={{ paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: attendedBy === '' ? WColors.primary : '#E2E8F0', backgroundColor: attendedBy === '' ? WColors.primary : '#fff' }}
              testID="attended-by-none"
            >
              <Text style={{ fontSize: 12, fontWeight: '700', color: attendedBy === '' ? '#fff' : WColors.textLight }}>Not tagged</Text>
            </TouchableOpacity>
            {branchEmployees.map((emp: any) => {
              const sel = attendedBy === emp.employee_id;
              return (
                <TouchableOpacity
                  key={emp.employee_id}
                  onPress={() => setAttendedBy(sel ? '' : emp.employee_id)}
                  style={{ paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: sel ? WColors.primary : '#E2E8F0', backgroundColor: sel ? WColors.primary : '#fff' }}
                  testID={`attended-by-${emp.employee_id}`}
                >
                  <Text style={{ fontSize: 12, fontWeight: '700', color: sel ? '#fff' : WColors.text }} numberOfLines={1}>{(emp.name || emp.employee_id).split(' ')[0]}</Text>
                </TouchableOpacity>
              );
            })}
          </ScrollView>
        </View>
      )}

      <View style={liveStyles.categoryRow}>
        <TouchableOpacity style={[liveStyles.categoryBtn, { backgroundColor: '#10B981' }, counterSaving && { opacity: 0.6 }]} onPress={() => recordEntry('purchase')} disabled={counterSaving} activeOpacity={0.7} data-testid="btn-purchase">
          <Ionicons name="cart" size={18} color="#FFF" />
          <Text style={liveStyles.categoryBtnText}>SALES</Text>
          <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[liveStyles.categoryBtn, { backgroundColor: '#3B82F6' }, counterSaving && { opacity: 0.6 }]} onPress={() => recordEntry('scheme')} disabled={counterSaving} activeOpacity={0.7} data-testid="btn-scheme">
          <Ionicons name="wallet" size={18} color="#FFF" />
          <Text style={liveStyles.categoryBtnText}>SCHEME</Text>
          <Text style={liveStyles.categoryBtnSub}>{counterValue || '1'} {parseInt(counterValue || '1') === 1 ? 'person' : 'people'}</Text>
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
        <View style={{ flex: 1, flexDirection: 'row', justifyContent: 'flex-end', gap: 6, flexWrap: 'wrap' }}>
          {liveFeed.slice(0, 2).map((entry, i) => (
            <View key={entry.id} style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: i === 0 ? '#F0FDF4' : '#F9FAFB', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6 }} testID={`feed-entry-${i}`}>
              <View style={[liveStyles.feedDot, { backgroundColor: entry.category === 'purchase' ? '#10B981' : '#3B82F6', marginRight: 4, width: 6, height: 6, borderRadius: 3 }]} />
              <Text style={{ fontSize: 11, fontWeight: '600', color: WColors.text }}>{entry.group_size}</Text>
              {entry.attended_by_name ? (
                <Text style={{ fontSize: 10, color: WColors.accent, marginLeft: 4, fontWeight: '700' }} numberOfLines={1}>{entry.attended_by_name.split(' ')[0]}</Text>
              ) : null}
              <Text style={{ fontSize: 10, color: WColors.textLight, marginLeft: 3 }}>{formatTimestamp(entry.timestamp)}</Text>
              {i === 0 && !hasUndone && (
                <TouchableOpacity onPress={undoLastEntry} style={{ marginLeft: 5, padding: 1 }} testID="feed-quick-undo" accessibilityLabel="Undo last walk-in">
                  <Ionicons name="close-circle" size={15} color="#EF4444" />
                </TouchableOpacity>
              )}
            </View>
          ))}
        </View>
      </View>

      {!isBasicEmployee && todayLoggers.length > 0 && (
        <View style={liveStyles.loggerBar} data-testid="today-loggers">
          <Ionicons name="person-circle-outline" size={14} color={WColors.accent} />
          <Text style={liveStyles.loggerBarText}>
            Today's loggers: {todayLoggers.map((l: any) => l.name?.split(' ')[0]).join(', ')}
          </Text>
        </View>
      )}
    </View>
  );
};

const toolStyles = StyleSheet.create({
  row: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  btn: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, paddingVertical: 10, borderRadius: 12, borderWidth: 1 },
  title: { fontSize: 13, fontWeight: '800' },
  sub: { fontSize: 10.5, color: '#64748B', marginTop: 1 },
});
