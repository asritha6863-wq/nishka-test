import React, { useCallback, useRef, useState } from 'react';
import { Modal, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import Colors from '../constants/Colors';
import { Aed } from './Aed';

// Confirm dialog that can show a money figure with the Dirham sign (window.confirm / Alert.alert are text-only).
export interface ConfirmSheetOpts {
  title: string;
  lead: string;
  amount?: number;
  tail?: string;
  note?: { ok: boolean; text: string } | null;
  confirmLabel?: string;
  cancelLabel?: string;
}

const money = (n: number) => Number(n || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const ConfirmSheet: React.FC<{ opts: ConfirmSheetOpts | null; onClose: (ok: boolean) => void }> = ({ opts, onClose }) => {
  if (!opts) return null;
  return (
    <Modal visible transparent animationType="fade" onRequestClose={() => onClose(false)}>
      <View style={s.overlay}>
        <View style={s.card} testID="confirm-sheet">
          <Text style={s.title} testID="confirm-sheet-title">{opts.title}</Text>
          <Text style={s.body} testID="confirm-sheet-lead">{opts.lead}</Text>
          {opts.amount !== undefined ? (
            <Aed amount={opts.amount} size={24} bold color={Colors.deepPlum} format={money} style={s.amount} testID="confirm-sheet-amount" />
          ) : null}
          {opts.tail ? <Text style={s.body} testID="confirm-sheet-tail">{opts.tail}</Text> : null}
          {opts.note ? (
            <Text style={[s.note, opts.note.ok ? s.noteOk : s.noteWarn]} testID="confirm-sheet-note">{opts.note.text}</Text>
          ) : null}
          <View style={s.actions}>
            <TouchableOpacity style={[s.btn, s.btnGhost]} onPress={() => onClose(false)} testID="confirm-sheet-cancel">
              <Text style={s.btnGhostText}>{opts.cancelLabel || 'Cancel'}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[s.btn, s.btnPrimary]} onPress={() => onClose(true)} testID="confirm-sheet-ok">
              <Text style={s.btnPrimaryText}>{opts.confirmLabel || 'OK'}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

export function useConfirmSheet() {
  const [opts, setOpts] = useState<ConfirmSheetOpts | null>(null);
  const resolver = useRef<((v: boolean) => void) | null>(null);
  const confirm = useCallback((o: ConfirmSheetOpts) => new Promise<boolean>((resolve) => { resolver.current = resolve; setOpts(o); }), []);
  const close = useCallback((ok: boolean) => { resolver.current?.(ok); resolver.current = null; setOpts(null); }, []);
  return { confirm, element: <ConfirmSheet opts={opts} onClose={close} /> };
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(17,24,39,0.55)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  card: { width: '100%', maxWidth: 420, backgroundColor: '#FFF', borderRadius: 14, padding: 20, gap: 10 },
  title: { fontSize: 17, fontWeight: '800', color: Colors.deepPlum },
  body: { fontSize: 14, color: '#374151', lineHeight: 20 },
  amount: { marginVertical: 4 },
  note: { fontSize: 12, lineHeight: 17, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, overflow: 'hidden' },
  noteOk: { backgroundColor: '#ECFDF5', color: '#065F46' },
  noteWarn: { backgroundColor: '#FFFBEB', color: '#78350F' },
  actions: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 6 },
  btn: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: 8, minWidth: 100, alignItems: 'center' },
  btnGhost: { backgroundColor: '#F3F4F6' },
  btnGhostText: { color: Colors.textPrimary, fontWeight: '600', fontSize: 13 },
  btnPrimary: { backgroundColor: '#92400E' },
  btnPrimaryText: { color: '#FFF', fontWeight: '700', fontSize: 13 },
});

export default ConfirmSheet;
