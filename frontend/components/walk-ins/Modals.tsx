import React from 'react';
import { View, Text, ScrollView, TouchableOpacity, TextInput, Modal, ActivityIndicator, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { WColors, formatHour } from './constants';
import { styles } from './styles';
import { DateInput } from '../DateInput';

interface BulkEntryModalProps {
  visible: boolean;
  onClose: () => void;
  entryBranch: string;
  entryDate: string;
  setEntryDate: (v: string) => void;
  hourEntries: { hour: number; walkIns: string; conversions: string }[];
  setHourEntries: (v: any) => void;
  onSave: () => void;
  saving: boolean;
  onBranchPick: () => void;
  preview?: any;  // pt.315 — existing hours (live keypad hours are protected)
}

export const BulkEntryModal: React.FC<BulkEntryModalProps> = ({
  visible, onClose, entryBranch, entryDate, setEntryDate,
  hourEntries, setHourEntries, onSave, saving, onBranchPick, preview,
}) => {
  const byHour: Record<number, any> = Object.fromEntries(((preview?.hours as any[]) || []).map((h: any) => [h.hour_slot, h]));
  const liveLoggers = Array.from(new Set((((preview?.hours as any[]) || []).flatMap((h: any) => (h.live_loggers || []).map((l: any) => l.name || l.employee_id)))));
  return (
  <Modal visible={visible} transparent animationType="slide">
    <View style={styles.modalOverlay}>
      <View style={[styles.modalContent, { maxHeight: '85%' }]}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <Text style={styles.modalTitle}>Bulk Entry (Historical)</Text>
          <TouchableOpacity onPress={onClose} data-testid="close-bulk"><Ionicons name="close" size={24} color={WColors.textLight} /></TouchableOpacity>
        </View>
        <View style={{ flexDirection: 'row', marginBottom: 12 }}>
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 11, fontWeight: '600', color: WColors.text, marginBottom: 4 }}>Branch</Text>
            <TouchableOpacity style={styles.pickerBtn} onPress={onBranchPick}>
              <Text style={{ fontSize: 13, color: WColors.text }}>{entryBranch || 'Select'}</Text>
              <Ionicons name="chevron-down" size={16} color={WColors.textLight} />
            </TouchableOpacity>
          </View>
          <View style={{ flex: 1, marginLeft: 10 }}>
            <Text style={{ fontSize: 11, fontWeight: '600', color: WColors.text, marginBottom: 4 }}>Date</Text>
            <DateInput style={styles.input} value={entryDate} onChangeISO={setEntryDate} testID="bulk-entry-date" />
            <Text style={{ fontSize: 9, color: WColors.textLight, marginTop: 2 }}>DD/MM/YYYY</Text>
          </View>
        </View>
        {preview?.has_live ? (
          <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FEF3C7', borderColor: '#F59E0B', borderWidth: 1, borderRadius: 8, padding: 10, marginBottom: 10 }} testID="bulk-live-guard" data-testid="bulk-live-guard">
            <Ionicons name="warning" size={16} color="#B45309" />
            <Text style={{ flex: 1, fontSize: 11.5, color: '#92400E', lineHeight: 16 }}>
              <Text style={{ fontWeight: '800' }}>Live keypad counts exist</Text> for {preview.live_hours.length} hour{preview.live_hours.length === 1 ? '' : 's'} on this day ({preview.live_total_customers} people in {preview.live_total_groups} groups{liveLoggers.length ? ` · logged by ${liveLoggers.join(', ')}` : ''}). Hours marked <Text style={{ fontWeight: '800' }}>LIVE</Text> below will ask for confirmation before being overwritten.
            </Text>
          </View>
        ) : preview && preview.hours?.length ? (
          <Text style={{ fontSize: 11, color: WColors.textLight, marginBottom: 8 }} testID="bulk-existing-note" data-testid="bulk-existing-note">{preview.hours.length} hour{preview.hours.length === 1 ? '' : 's'} already saved for this day (shown in grey) — new numbers replace them.</Text>
        ) : null}
        <ScrollView style={{ flex: 1 }}>
          <View style={{ backgroundColor: WColors.primary, flexDirection: 'row', padding: 10, borderRadius: 8 }}>
            <Text style={{ flex: 1.2, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Time</Text>
            <Text style={{ flex: 1, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Walk-Ins</Text>
            <Text style={{ flex: 1, fontSize: 11, fontWeight: '700', color: '#FFF', textAlign: 'center' }}>Purchases</Text>
          </View>
          {hourEntries.map((entry, idx) => {
            const ex = byHour[entry.hour];
            const live = !!ex && ex.source === 'keypad';
            return (
            <View style={{ flexDirection: 'row', alignItems: 'center', padding: 8, borderBottomWidth: 0.5, borderBottomColor: '#E5E7EB', backgroundColor: live ? '#FFFBEB' : idx % 2 === 0 ? '#F9FAFB' : '#FFF' }} key={entry.hour} testID={`bulk-row-${entry.hour}`} data-testid={`bulk-row-${entry.hour}`}>
              <View style={{ flex: 1.2 }}>
                <Text style={{ fontSize: 12, fontWeight: '600', color: WColors.text }}>{formatHour(entry.hour)}</Text>
                {ex ? <Text style={{ fontSize: 9.5, color: live ? '#B45309' : WColors.textLight, fontWeight: live ? '800' : '500' }} testID={`bulk-existing-${entry.hour}`} data-testid={`bulk-existing-${entry.hour}`}>{live ? `LIVE ${ex.live_customers} · ${ex.live_groups} grp` : `has ${ex.walk_in_count}${ex.entered_by_name ? ` · ${String(ex.entered_by_name).split(' ')[0]}` : ''}`}</Text> : null}
              </View>
              <TextInput
                style={{ flex: 1, backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: live ? '#F59E0B' : '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 8, textAlign: 'center', fontSize: 13, marginHorizontal: 4 }}
                value={entry.walkIns} keyboardType="numeric" placeholder={ex ? String(ex.walk_in_count) : '0'} placeholderTextColor={ex ? '#9CA3AF' : undefined}
                onChangeText={(v) => { const u = [...hourEntries]; u[idx].walkIns = v.replace(/[^0-9]/g, ''); setHourEntries(u); }}
              />
              <TextInput
                style={{ flex: 1, backgroundColor: '#F9FAFB', borderWidth: 1, borderColor: live ? '#F59E0B' : '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 8, textAlign: 'center', fontSize: 13, marginHorizontal: 4 }}
                value={entry.conversions} keyboardType="numeric" placeholder={ex ? String(ex.conversion_count) : '0'} placeholderTextColor={ex ? '#9CA3AF' : undefined}
                onChangeText={(v) => { const u = [...hourEntries]; u[idx].conversions = v.replace(/[^0-9]/g, ''); setHourEntries(u); }}
              />
            </View>
          ); })}
        </ScrollView>
        <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: WColors.success, padding: 14, borderRadius: 10, marginTop: 12 }} onPress={onSave} disabled={saving} testID="bulk-save" data-testid="bulk-save">
          {saving ? <ActivityIndicator color="#FFF" /> : (
            <><Ionicons name="checkmark-circle" size={18} color="#FFF" /><Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>Save Bulk Data</Text></>
          )}
        </TouchableOpacity>
      </View>
    </View>
  </Modal>
  );
};

interface BranchPickerModalProps {
  visible: boolean;
  onClose: () => void;
  branches: string[];
  onSelect: (b: string) => void;
  showAllOption?: boolean;
}

export const BranchPickerModal: React.FC<BranchPickerModalProps> = ({ visible, onClose, branches, onSelect, showAllOption }) => (
  <Modal visible={visible} transparent animationType="slide">
    <View style={styles.modalOverlay}>
      <View style={styles.modalContent}>
        <Text style={styles.modalTitle}>Select Branch</Text>
        {showAllOption && (
          <TouchableOpacity style={styles.branchOption} onPress={() => onSelect('')}>
            <Text style={[styles.branchOptionText, { color: WColors.info }]}>All Branches</Text>
          </TouchableOpacity>
        )}
        <ScrollView style={{ maxHeight: 400 }}>
          {branches.map(b => (
            <TouchableOpacity key={b} style={styles.branchOption} onPress={() => onSelect(b)}>
              <Text style={styles.branchOptionText}>{b}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
        <TouchableOpacity style={styles.modalClose} onPress={onClose}><Text style={styles.modalCloseText}>Cancel</Text></TouchableOpacity>
      </View>
    </View>
  </Modal>
);

interface AssignLoggerModalProps {
  visible: boolean;
  onClose: () => void;
  todayLoggers: any[];
  branchEmployees: any[];
  selectedLoggers: string[];
  setSelectedLoggers: (v: any) => void;
  onAssign: () => void;
}

export const AssignLoggerModal: React.FC<AssignLoggerModalProps> = ({
  visible, onClose, todayLoggers, branchEmployees, selectedLoggers, setSelectedLoggers, onAssign,
}) => (
  <Modal visible={visible} transparent animationType="slide">
    <View style={styles.modalOverlay}>
      <View style={[styles.modalContent, { maxHeight: '70%' }]}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <Text style={styles.modalTitle}>Assign Walk-In Loggers</Text>
          <TouchableOpacity onPress={onClose} data-testid="close-assign"><Ionicons name="close" size={24} color={WColors.textLight} /></TouchableOpacity>
        </View>
        <Text style={{ fontSize: 11, color: WColors.textLight, marginBottom: 10 }}>Select 1-3 employees to log walk-ins today. Only assigned loggers can enter data.</Text>
        {todayLoggers.length > 0 && (
          <View style={{ backgroundColor: '#F0FDF4', padding: 8, borderRadius: 6, marginBottom: 10 }}>
            <Text style={{ fontSize: 11, fontWeight: '600', color: '#166534' }}>Current: {todayLoggers.map((l: any) => l.name).join(', ')}</Text>
          </View>
        )}
        <ScrollView style={{ flex: 1, marginBottom: 12 }}>
          {branchEmployees.filter(e => !['chairman', 'md', 'coo', 'superadmin', 'hr'].includes(e.role)).map(emp => {
            const isSelected = selectedLoggers.includes(emp.employee_id);
            return (
              <TouchableOpacity key={emp.employee_id}
                style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 0.5, borderBottomColor: '#F3F4F6', backgroundColor: isSelected ? '#EEF2FF' : 'transparent', paddingHorizontal: 8, borderRadius: 6, marginBottom: 2 }}
                onPress={() => {
                  if (isSelected) setSelectedLoggers((prev: string[]) => prev.filter((id: string) => id !== emp.employee_id));
                  else if (selectedLoggers.length < 3) setSelectedLoggers((prev: string[]) => [...prev, emp.employee_id]);
                  else Alert.alert('Limit', 'Maximum 3 loggers per day');
                }}>
                <View style={{ width: 22, height: 22, borderRadius: 11, marginRight: 10, backgroundColor: isSelected ? WColors.primary : '#E5E7EB', alignItems: 'center', justifyContent: 'center' }}>
                  {isSelected && <Ionicons name="checkmark" size={14} color="#FFF" />}
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={{ fontSize: 13, fontWeight: '600', color: WColors.text }}>{emp.name}</Text>
                  <Text style={{ fontSize: 10, color: WColors.textLight }}>{emp.employee_id} - {emp.role}</Text>
                </View>
              </TouchableOpacity>
            );
          })}
        </ScrollView>
        <Text style={{ fontSize: 10, color: WColors.textLight, textAlign: 'center', marginBottom: 8 }}>{selectedLoggers.length}/3 selected</Text>
        <TouchableOpacity
          style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: selectedLoggers.length > 0 ? WColors.primary : '#D1D5DB', padding: 14, borderRadius: 10 }}
          onPress={onAssign} disabled={!selectedLoggers.length}>
          <Ionicons name="checkmark-circle" size={18} color="#FFF" />
          <Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>Assign {selectedLoggers.length} Logger{selectedLoggers.length !== 1 ? 's' : ''}</Text>
        </TouchableOpacity>
      </View>
    </View>
  </Modal>
);

interface SetTargetModalProps {
  visible: boolean;
  onClose: () => void;
  targetInput: string;
  setTargetInput: (v: string) => void;
  onSave: () => void;
  branchLabel?: string | null;
}

export const SetTargetModal: React.FC<SetTargetModalProps> = ({ visible, onClose, targetInput, setTargetInput, onSave, branchLabel }) => (
  <Modal visible={visible} transparent animationType="fade">
    <View style={styles.modalOverlay}>
      <View style={[styles.modalContent, { maxHeight: 280 }]}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <Text style={styles.modalTitle}>{branchLabel ? `Walk-in Target · ${branchLabel}` : 'Set Daily Target'}</Text>
          <TouchableOpacity onPress={onClose} data-testid="close-target" testID="close-target"><Ionicons name="close" size={24} color={WColors.textLight} /></TouchableOpacity>
        </View>
        <Text style={{ fontSize: 12, color: WColors.textLight, marginBottom: 12 }}>Set the daily walk-in groups target for {branchLabel || 'your branch'}. Progress resets each day.</Text>
        <TextInput
          style={{ borderWidth: 1.5, borderColor: '#E5E7EB', borderRadius: 10, fontSize: 28, fontWeight: '700', textAlign: 'center', paddingVertical: 14, marginBottom: 16, color: WColors.primary }}
          value={targetInput} onChangeText={(v) => setTargetInput(v.replace(/[^0-9]/g, ''))}
          keyboardType="numeric" placeholder="50" placeholderTextColor="#D1D5DB" data-testid="target-input" testID="target-input"
        />
        <TouchableOpacity
          style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: targetInput ? WColors.primary : '#D1D5DB', padding: 14, borderRadius: 10 }}
          onPress={onSave} disabled={!targetInput} data-testid="btn-save-target" testID="btn-save-target">
          <Ionicons name="flag" size={18} color="#FFF" />
          <Text style={{ color: '#FFF', fontSize: 14, fontWeight: '700', marginLeft: 6 }}>Save Target</Text>
        </TouchableOpacity>
      </View>
    </View>
  </Modal>
);
