import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

/** pt.599 — the scheme report check shown before saving: newest paid date, the date it is saved as, last report, counts, warnings. */
const D = (s?: string | null) => (s ? String(s).slice(0, 10).split('-').reverse().join('/') : '—');
const N = (n?: number | null) => Number(n || 0).toLocaleString('en-US');

export const SchemeUploadCheck = ({ d, busy, onSave, onCancel }: { d: any; busy: boolean; onSave: () => void; onCancel: () => void }) => {
  const p = d.previous;
  const status = Object.entries(d.by_status || {}).sort((a: any, b: any) => b[1] - a[1]).map(([k, v]) => `${k} ${N(v as number)}`).join(' · ');
  const rows: [string, string, string?][] = [
    ['Newest paid date in the file', D(d.newest_paid_date), 'scheme-check-newest'],
    ['Report will be saved as of', D(d.report_as_of), 'scheme-check-asof'],
    ['Last report uploaded', p ? `as of ${D(p.report_as_of)} · ${p.filename || ''}` : 'none yet', 'scheme-check-prev'],
    ['Rows', `${N(d.rows)} · new ${N(d.added)} · changed ${N(d.changed)} · unchanged ${N(d.unchanged)}`],
    ['Paid since the last report', `${N(d.paid_progress)} customers${d.paid_progress_amount ? ` · AED ${N(d.paid_progress_amount)}` : ''}`],
    ['Joining dates', `${D(d.joining_from)} → ${D(d.joining_to)}`],
    ['Status in the file', status || '—'],
  ];
  return (
    <View style={styles.card} testID="scheme-check">
      <Text style={styles.title}>Check before saving — {d.filename}</Text>
      {rows.map(([k, v, t]) => (
        <View key={k} style={styles.row}>
          <Text style={styles.k}>{k}</Text>
          <Text style={styles.v} testID={t}>{v}</Text>
        </View>
      ))}
      {(d.checks || []).length ? (
        <View style={styles.warn} testID="scheme-check-warnings">
          {d.checks.map((c: string, i: number) => <Text key={i} style={styles.warnText}>⚠ {c}</Text>)}
        </View>
      ) : null}
      <View style={styles.btns}>
        <TouchableOpacity style={[styles.btn, styles.save, busy && { opacity: 0.5 }]} disabled={busy} onPress={onSave} testID="scheme-check-save">
          {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="save-outline" size={17} color="#fff" /><Text style={styles.saveText}>Save report</Text></>}
        </TouchableOpacity>
        <TouchableOpacity style={[styles.btn, styles.cancel]} disabled={busy} onPress={onCancel} testID="scheme-check-cancel">
          <Text style={styles.cancelText}>Cancel</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  card: { marginTop: 14, borderWidth: 1.5, borderColor: Colors.primary, borderRadius: 14, padding: 14, backgroundColor: '#FFF7FA', gap: 6 },
  title: { fontSize: 14.5, fontWeight: '800', color: Colors.primaryDark, marginBottom: 4 },
  row: { flexDirection: 'row', gap: 10, flexWrap: 'wrap' },
  k: { width: 190, fontSize: 12.5, color: Colors.textSecondary },
  v: { flex: 1, minWidth: 160, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  warn: { marginTop: 6, backgroundColor: '#FEF3C7', borderRadius: 10, padding: 10, gap: 4 },
  warnText: { fontSize: 12.5, color: '#92400E', lineHeight: 18 },
  btns: { flexDirection: 'row', gap: 10, marginTop: 10 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 11, paddingHorizontal: 18, borderRadius: 999 },
  save: { backgroundColor: Colors.primary },
  saveText: { color: '#fff', fontWeight: '800', fontSize: 14 },
  cancel: { borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  cancelText: { color: Colors.primaryDark, fontWeight: '800', fontSize: 14 },
});
