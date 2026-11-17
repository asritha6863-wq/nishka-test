import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { confirmDialog, showAlert } from '../../utils/dialog';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { REASON_COLORS } from './ReasonTypeModal';

// pt.535 — emergency cover requests: staff answer (accept / "I can cover" / decline), the manager picks a volunteer or cancels
export type Cover = { cover_ref: string; branch: string; date: string; absent_id: string; absent_name: string; shift_label: string; reason_type: string; reason_label: string; note?: string; mode: string;
  status: string; volunteers?: { employee_id: string; name: string }[]; accepted_by_name?: string; requested_by_name?: string; can: Record<string, boolean> };

const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); };
const MODE: Record<string, string> = { volunteers: 'manager picks from volunteers', first: 'first to accept gets it', pick: 'one colleague asked' };
const STATUS: Record<string, [string, string]> = { open: ['#B45309', 'looking for cover'], asked: ['#B45309', 'waiting for the colleague'], covered: ['#047857', 'covered · roster updated'], declined: ['#B91C1C', 'declined — ask someone else'], cancelled: ['#64748B', 'cancelled'], expired: ['#64748B', 'expired'] };

export function CoverList({ covers, employeeId, onChanged, manage, title }: { covers: Cover[]; employeeId: string; onChanged: () => void; manage?: boolean; title?: string }) {
  if (!covers.length) return null;
  const go = async (cv: Cover, action: string, body: any = {}) => {
    try { const r = (await api.post(`/duty-roster/covers/${cv.cover_ref}/${action}`, { employee_id: employeeId, ...body })).data; if (r?.volunteered) showAlert('Thank you', 'The manager has been told you can cover — you will hear if you are picked.'); onChanged(); }
    catch (e: any) { const d = e?.response?.data?.detail; showAlert('Not possible', typeof d === 'string' ? d : 'Please try again'); onChanged(); }
  };
  const accept = async (cv: Cover) => {
    const msg = cv.mode === 'volunteers' ? 'The manager picks one of the colleagues who offered.' : 'The roster changes at once — you get the shift.';
    if (await confirmDialog(cv.mode === 'volunteers' ? 'Offer to cover?' : 'Take this shift?', msg, cv.mode === 'volunteers' ? 'I can cover' : 'Accept')) go(cv, 'accept');
  };
  return (
    <View style={styles.card} testID="cover-list">
      {!!title && <Text style={styles.title}>{title}</Text>}
      {covers.map((cv) => {
        const st = STATUS[cv.status] || ['#64748B', cv.status]; const rc = REASON_COLORS[cv.reason_type] || ['#F1F5F9', '#334155'];
        return (
          <View key={cv.cover_ref} style={styles.row} testID={`cover-row-${cv.cover_ref}`}>
            <Text style={styles.head}>{manage ? `${cv.absent_name} absent` : `Cover ${cv.absent_name}`} · {dd(cv.date)}{manage ? '' : ` · ${cv.branch}`}</Text>
            <Text style={styles.sub}>{cv.shift_label}</Text>
            <View style={styles.tags}>
              <View style={[styles.tag, { backgroundColor: rc[0] }]}><Text style={[styles.tagText, { color: rc[1] }]}>{cv.reason_label}</Text></View>
              <Text style={styles.mode}>{MODE[cv.mode] || cv.mode}</Text>
            </View>
            {!!cv.note && <Text style={styles.sub}>{cv.note}</Text>}
            <Text style={[styles.status, { color: st[0] }]} testID={`cover-status-${cv.cover_ref}`}>{st[1]}{cv.status === 'covered' && cv.accepted_by_name ? ` — ${cv.accepted_by_name}` : ''}{!manage && cv.can.volunteered ? ' · you offered' : ''}</Text>
            {manage && cv.mode === 'volunteers' && cv.status === 'open' && (
              <View style={{ marginTop: 6 }}>
                <Text style={styles.sub}>{(cv.volunteers || []).length ? 'Can cover — tap to pick:' : 'No volunteer yet.'}</Text>
                <View style={styles.actions}>{(cv.volunteers || []).map((v) => cv.can.choose && (
                  <TouchableOpacity key={v.employee_id} style={[styles.btn, { backgroundColor: '#047857' }]} onPress={async () => { if (await confirmDialog(`${v.name} covers?`, 'The roster changes and they are told at once.', 'Pick')) go(cv, 'choose', { cover_id: v.employee_id }); }} testID={`cover-choose-${cv.cover_ref}-${v.employee_id}`}><Text style={styles.btnText}>Pick {v.name.split(' ')[0]}</Text></TouchableOpacity>
                ))}</View>
              </View>
            )}
            <View style={styles.actions}>
              {cv.can.accept && <TouchableOpacity style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => accept(cv)} testID={`cover-accept-${cv.cover_ref}`}><Text style={styles.btnText}>{cv.mode === 'volunteers' ? 'I can cover' : 'Accept'}</Text></TouchableOpacity>}
              {cv.can.decline && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => go(cv, 'decline')} testID={`cover-decline-${cv.cover_ref}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Can't</Text></TouchableOpacity>}
              {manage && cv.can.cancel && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={async () => { if (await confirmDialog('Cancel this cover request?', 'The absence stays on the roster.', 'Cancel request')) go(cv, 'cancel'); }} testID={`cover-cancel-${cv.cover_ref}`}><Text style={[styles.btnText, { color: '#64748B' }]}>Cancel request</Text></TouchableOpacity>}
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#FDE68A', padding: 12, marginBottom: 14 },
  title: { fontSize: 13, fontWeight: '800', color: '#92400E', marginBottom: 4 },
  row: { paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  head: { fontSize: 13.5, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 12, color: '#475569', marginTop: 2, lineHeight: 17 },
  tags: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  tag: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  tagText: { fontSize: 11, fontWeight: '800' },
  mode: { fontSize: 11, color: '#64748B', fontWeight: '600' },
  status: { fontSize: 11.5, fontWeight: '800', marginTop: 5 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 8, flexWrap: 'wrap' },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 7, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
