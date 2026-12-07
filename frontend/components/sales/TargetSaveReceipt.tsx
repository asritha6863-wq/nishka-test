// pt.622 — what was saved, shown on the page itself (no browser pop-up): each person with the amount now in the database.
import React from 'react';
import { Modal, View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { formatDateTimeDDMMYYYY } from '../../utils/dateFormat';

export type ReceiptRow = { name: string; branch?: string; gp?: number; gpWas?: number; scheme?: number; schemeWas?: number };
export type Receipt = { kind: 'saved' | 'error' | 'info'; title: string; sub?: string; message?: string; rows?: ReceiptRow[]; notes?: string[]; ask?: { yes: string; onYes: () => void } };

type SavedRow = { employee_name: string; branch: string; gp_target_amount: number; gp_was: number; gp_sent: boolean; scheme_target_amount: number; scheme_was: number; scheme_sent: boolean };

// The answer of POST /sales-dashboard/targets/employee/bulk → the receipt (what the server now holds, and what it refused).
export const receiptFromSave = (data: any, monthLabel: string, extra: string[] = []): Receipt => {
  const rows: ReceiptRow[] = ((data?.saved || []) as SavedRow[]).map((r) => ({
    name: r.employee_name, branch: r.branch,
    ...(r.gp_sent ? { gp: r.gp_target_amount, gpWas: r.gp_was } : {}),
    ...(r.scheme_sent ? { scheme: r.scheme_target_amount, schemeWas: r.scheme_was } : {}),
  }));
  const locked: string[] = data?.skipped_locked || [];
  const closed: string[] = data?.skipped_closed || [];
  const unmatched = ((data?.warnings || []) as { kind: string; name: string }[]).filter((w) => w.kind === 'unmatched');
  const notes = [
    ...extra,
    locked.length > 0 ? `${locked.length} row(s) not saved — outside your branch scope: ${locked.slice(0, 4).join(', ')}` : '',
    closed.length > 0 ? `${closed.length} row(s) not saved — ${closed[0].split(': ').slice(1).join(': ')}` : '',
    unmatched.length > 0 ? `${unmatched.length} name(s) not found in Employee Management (saved by name only, will not link to bills): ${unmatched.slice(0, 4).map((w) => w.name).join(', ')}` : '',
  ].filter(Boolean);
  return rows.length
    ? { kind: 'saved', title: `Saved — ${rows.length} ${rows.length === 1 ? 'person' : 'people'}`, sub: `${monthLabel} · ${formatDateTimeDDMMYYYY(data?.saved_at || new Date().toISOString())}`, rows, notes }
    : { kind: 'info', title: 'Nothing was saved', sub: monthLabel, notes };
};

const aed = (n?: number) => `AED ${Math.round(n || 0).toLocaleString('en-US')}`;
const TONE = { saved: '#15803D', error: '#B91C1C', info: '#B45309' };
const ICON = { saved: 'checkmark-circle', error: 'alert-circle', info: 'information-circle' } as const;

const Amount: React.FC<{ label: string; now: number; was?: number; testID: string }> = ({ label, now, was, testID }) => (
  <View style={s.amt}>
    <Text style={s.amtNow} testID={testID}>{label} {aed(now)}</Text>
    <Text style={s.amtWas}>{was === undefined || Math.round(was) === Math.round(now) ? 'unchanged' : was > 0 ? `was ${aed(was)}` : 'new'}</Text>
  </View>
);

export const TargetSaveReceipt: React.FC<{ receipt: Receipt | null; onClose: () => void }> = ({ receipt, onClose }) => {
  if (!receipt) return null;
  const tone = TONE[receipt.kind];
  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <View style={s.backdrop}>
        <View style={s.card} testID="est-receipt">
          <View style={s.head}>
            <Ionicons name={ICON[receipt.kind]} size={26} color={tone} />
            <View style={{ flex: 1 }}>
              <Text style={[s.title, { color: tone }]} testID="est-receipt-title">{receipt.title}</Text>
              {receipt.sub ? <Text style={s.sub} testID="est-receipt-sub">{receipt.sub}</Text> : null}
            </View>
          </View>
          <ScrollView style={s.list}>
            {receipt.message ? <Text style={s.message} testID="est-receipt-message">{receipt.message}</Text> : null}
            {(receipt.rows || []).map((r) => (
              <View key={r.name} style={s.row} testID={`est-receipt-row-${r.name}`}>
                <View style={{ flex: 1 }}>
                  <Text style={s.name}>{r.name}</Text>
                  {r.branch ? <Text style={s.branch}>{r.branch}</Text> : null}
                </View>
                <View>
                  {r.gp !== undefined && <Amount label="GP target" now={r.gp} was={r.gpWas} testID={`est-receipt-gp-${r.name}`} />}
                  {r.scheme !== undefined && <Amount label="Scheme" now={r.scheme} was={r.schemeWas} testID={`est-receipt-scheme-${r.name}`} />}
                </View>
              </View>
            ))}
            {(receipt.notes || []).map((n, i) => (
              <Text key={i} style={s.note} testID={`est-receipt-note-${i}`}>{n}</Text>
            ))}
          </ScrollView>
          {receipt.ask ? (
            <View style={s.askRow}>
              <TouchableOpacity style={s.cancel} onPress={onClose} testID="est-ask-cancel">
                <Text style={s.cancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[s.done, s.yes, { backgroundColor: tone }]} onPress={receipt.ask.onYes} testID="est-ask-yes">
                <Text style={s.doneText}>{receipt.ask.yes}</Text>
              </TouchableOpacity>
            </View>
          ) : (
            <TouchableOpacity style={[s.done, { backgroundColor: tone }]} onPress={onClose} testID="est-receipt-done">
              <Text style={s.doneText}>{receipt.kind === 'saved' ? 'Done' : 'OK'}</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>
    </Modal>
  );
};

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(17,24,39,0.45)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  card: { width: '100%', maxWidth: 520, maxHeight: '86%', backgroundColor: '#fff', borderRadius: 16, padding: 18 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 10 },
  title: { fontSize: 17, fontWeight: '800' },
  sub: { fontSize: 12, color: '#6B7280', marginTop: 2 },
  list: { flexGrow: 0 },
  message: { fontSize: 13.5, color: '#1F2937', lineHeight: 20, marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  name: { fontSize: 13, fontWeight: '700', color: '#111827' },
  branch: { fontSize: 11, color: '#6B7280', marginTop: 1 },
  amt: { alignItems: 'flex-end', marginBottom: 2 },
  amtNow: { fontSize: 13, fontWeight: '800', color: '#111827' },
  amtWas: { fontSize: 11, color: '#6B7280' },
  note: { fontSize: 12, color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, marginTop: 8, lineHeight: 17 },
  done: { marginTop: 14, borderRadius: 999, paddingVertical: 11, alignItems: 'center' },
  doneText: { color: '#fff', fontWeight: '800', fontSize: 14 },
  askRow: { flexDirection: 'row', gap: 10 },
  yes: { flex: 1 },
  cancel: { flex: 1, marginTop: 14, borderRadius: 999, paddingVertical: 11, alignItems: 'center', borderWidth: 1, borderColor: '#D1D5DB' },
  cancelText: { color: '#374151', fontWeight: '700', fontSize: 14 },
});

export default TargetSaveReceipt;
