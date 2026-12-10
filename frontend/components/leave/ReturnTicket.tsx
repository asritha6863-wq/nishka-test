/** pt.635 — the return ticket on a leave request. HR may ask for it while the request waits for approval ('ask + remind daily' or
 *  'ask once'); it is never mandatory. The person uploads it from My Leaves (also after approval). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Platform, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { postFile } from '../assets/AssetFilesCard';
import { showAlert } from '../../utils/dialog';
import { pick } from './LeaveDocs';

export type ReturnTicketState = { asked: boolean; asked_at?: string | null; asked_by_name?: string | null; remind?: boolean; uploaded?: boolean; can_ask?: boolean };

const dmy = (iso?: string | null) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : ''; };

export function ReturnTicket({ tid, leaveId, rt, canUpload, who, onChanged }: { tid: string; leaveId: string; rt?: ReturnTicketState | null; canUpload?: boolean; who?: string; onChanged: () => void }) {
  const [busy, setBusy] = useState('');
  if (!rt || (!rt.asked && !rt.can_ask)) return null;
  const fail = (title: string, e: any) => showAlert(title, e?.response?.data?.detail || 'Please try again.');
  const ask = async (remind: boolean) => {
    setBusy(remind ? 'remind' : 'once');
    try { await api.post(`/leave/${encodeURIComponent(leaveId)}/return-ticket`, { remind }); onChanged(); }
    catch (e: any) { fail('Not asked', e); } finally { setBusy(''); }
  };
  const upload = async (source: 'camera' | 'file') => {
    try {
      const p = await pick(source);
      if (!p) return;
      setBusy('up');
      await postFile(`/leave/files?leave_id=${encodeURIComponent(leaveId)}&kind=return_ticket`, p.uri, p.name, p.type);
      onChanged();
    } catch (e: any) { fail('Upload failed', e); } finally { setBusy(''); }
  };
  if (!rt.asked) {
    return (
      <View style={s.box} testID={tid}>
        <Text style={s.txt}>Need the return ticket? Ask {who || 'the employee'} for it. It is not mandatory and does not hold up the approval.</Text>
        <View style={s.row}>
          <TouchableOpacity style={s.btn} disabled={!!busy} onPress={() => ask(true)} testID={`${tid}-ask-remind`}>
            {busy === 'remind' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="notifications-outline" size={15} color="#fff" />}
            <Text style={s.btnTxt}>Ask + remind daily</Text>
          </TouchableOpacity>
          <TouchableOpacity style={[s.btn, s.btnAlt]} disabled={!!busy} onPress={() => ask(false)} testID={`${tid}-ask-once`}>
            {busy === 'once' ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="paper-plane-outline" size={15} color={Colors.primary} />}
            <Text style={[s.btnTxt, { color: Colors.primary }]}>Ask once</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }
  return (
    <View style={s.box} testID={tid}>
      <View style={s.line}>
        <Ionicons name="airplane-outline" size={16} color="#1D4ED8" />
        <Text style={s.txt} testID={`${tid}-asked`}>
          Return ticket asked by {rt.asked_by_name || 'HR'}{rt.asked_at ? ` on ${dmy(rt.asked_at)}` : ''}. It is not mandatory — the leave can be approved without it.
        </Text>
      </View>
      <Text style={[s.state, { color: rt.uploaded ? '#047857' : '#92400E' }]} testID={`${tid}-state`}>{rt.uploaded ? 'Uploaded' : 'Not uploaded yet'}</Text>
      {canUpload && !rt.uploaded && (
        <View style={s.row}>
          {Platform.OS !== 'web' && (
            <TouchableOpacity style={s.btn} disabled={!!busy} onPress={() => upload('camera')} testID={`${tid}-camera`}>
              <Ionicons name="camera-outline" size={15} color="#fff" /><Text style={s.btnTxt}>Take photo</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={[s.btn, Platform.OS !== 'web' && s.btnAlt]} disabled={!!busy} onPress={() => upload('file')} testID={`${tid}-upload`}>
            {busy === 'up' ? <ActivityIndicator size="small" color={Platform.OS !== 'web' ? Colors.primary : '#fff'} /> : <Ionicons name="attach" size={15} color={Platform.OS !== 'web' ? Colors.primary : '#fff'} />}
            <Text style={[s.btnTxt, Platform.OS !== 'web' && { color: Colors.primary }]}>{busy === 'up' ? 'Uploading…' : 'Upload return ticket'}</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: 8, backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 10, padding: 10 },
  line: { flexDirection: 'row', gap: 6, alignItems: 'flex-start' },
  txt: { flex: 1, fontSize: 12.5, color: '#1E3A8A', lineHeight: 18 },
  state: { fontSize: 12, fontWeight: '800' },
  row: { flexDirection: 'row', gap: 8, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, borderWidth: 1, borderColor: Colors.primary, borderRadius: 999, paddingHorizontal: 13, paddingVertical: 8 },
  btnAlt: { backgroundColor: '#fff' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 12.5 },
});
