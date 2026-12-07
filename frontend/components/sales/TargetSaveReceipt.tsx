// pt.622 — what was saved, shown on the page itself (no browser pop-up): each person with the amount now in the database.
import React from 'react';
import { Modal, View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export type ReceiptRow = { name: string; branch?: string; gp?: number; gpWas?: number; scheme?: number; schemeWas?: number };
export type Receipt = { kind: 'saved' | 'error' | 'info'; title: string; sub?: string; rows?: ReceiptRow[]; notes?: string[] };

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
          <TouchableOpacity style={[s.done, { backgroundColor: tone }]} onPress={onClose} testID="est-receipt-done">
            <Text style={s.doneText}>{receipt.kind === 'saved' ? 'Done' : 'OK'}</Text>
          </TouchableOpacity>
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
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  name: { fontSize: 13, fontWeight: '700', color: '#111827' },
  branch: { fontSize: 11, color: '#6B7280', marginTop: 1 },
  amt: { alignItems: 'flex-end', marginBottom: 2 },
  amtNow: { fontSize: 13, fontWeight: '800', color: '#111827' },
  amtWas: { fontSize: 11, color: '#6B7280' },
  note: { fontSize: 12, color: '#92400E', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, marginTop: 8, lineHeight: 17 },
  done: { marginTop: 14, borderRadius: 999, paddingVertical: 11, alignItems: 'center' },
  doneText: { color: '#fff', fontWeight: '800', fontSize: 14 },
});

export default TargetSaveReceipt;
