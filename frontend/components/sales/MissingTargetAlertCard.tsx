// pt.488 — HR / owner: the "staff GP targets still empty" WhatsApp to Store Directors on the 3rd (status · on/off · preview · send to me).
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Switch } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

const when = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');

export const MissingTargetAlertCard: React.FC<{ employeeId: string }> = ({ employeeId }) => {
  const [st, setSt] = useState<any>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [preview, setPreview] = useState<any[] | null>(null);
  const [note, setNote] = useState('');
  const [hrPreview, setHrPreview] = useState<any>(null);

  const load = useCallback(() => {
    api.get('/sales-dashboard/targets/missing-alert/status', { params: { employee_id: employeeId }, timeout: 90000 }).then((r) => setSt(r.data)).catch(() => setSt(null));
  }, [employeeId]);
  useEffect(() => { load(); }, [load]);

  const run = async (mode: 'preview' | 'me') => {
    setBusy(mode); setNote('');
    try {
      const r = await api.post('/sales-dashboard/targets/missing-alert/run', null, { params: { employee_id: employeeId, dry_run: mode === 'preview', only_me: mode === 'me' }, timeout: 120000 });
      if (mode === 'preview') setPreview(r.data?.messages || []);
      else setNote(r.data?.whatsapp_sent?.length ? 'Sent to your WhatsApp and bell.' : 'Sent to your bell (no WhatsApp number on your profile, or preview mode).');
    } catch (e: any) { setNote(e?.response?.data?.detail || 'Could not run.'); }
    finally { setBusy(null); }
  };

  const toggle = async (v: boolean) => {
    const r = await api.put('/sales-dashboard/targets/missing-alert/settings', { enabled: v }, { params: { employee_id: employeeId } }).catch(() => null);
    if (r) setSt((x: any) => ({ ...x, config: r.data }));
  };

  // pt.622 — the daily note to HR (from the 4th, same hour): on / off + today's note without sending
  const toggleHr = async (v: boolean) => {
    const r = await api.put('/sales-dashboard/targets/missing-alert/settings', { hr_daily: v }, { params: { employee_id: employeeId } }).catch(() => null);
    if (r) setSt((x: any) => ({ ...x, config: r.data }));
  };
  const previewHr = async () => {
    setBusy('hr');
    try {
      const r = await api.post('/sales-dashboard/targets/missing-alert/hr-run', null, { params: { employee_id: employeeId, dry_run: true }, timeout: 120000 });
      setHrPreview(r.data);
    } catch (e: any) { setHrPreview({ error: e?.response?.data?.detail || 'Could not load.' }); }
    finally { setBusy(null); }
  };

  if (!st) return null;
  const cfg = st.config || {};
  const nth = (d: number) => `${d}${d === 1 ? 'st' : d === 2 ? 'nd' : d === 3 ? 'rd' : 'th'}`;
  const stores = Object.entries(st.stores || {}) as [string, number][];
  return (
    <View style={s.card} testID="missing-alert-card">
      <View style={s.head}>
        <Ionicons name="logo-whatsapp" size={16} color="#15803D" />
        <Text style={s.title}>WhatsApp to Store Directors</Text>
        <Switch value={!!cfg.enabled} onValueChange={toggle} testID="missing-alert-toggle" />
      </View>
      <Text style={s.sub} testID="missing-alert-schedule">
        {cfg.enabled ? `On the ${cfg.day}${cfg.day === 1 ? 'st' : cfg.day === 2 ? 'nd' : cfg.day === 3 ? 'rd' : 'th'} of every month at ${String(cfg.hour_uae).padStart(2, '0')}:00 UAE` : 'Switched off'} — each director gets the names of their staff with no GP target.
      </Text>
      <Text style={s.sub} testID="missing-alert-now">
        {st.label}: {st.staff_missing ? `${st.staff_missing} staff missing — ${stores.map(([b, n]) => `${b} ${n}`).join(' · ')}` : 'every staff member has a GP target'}
      </Text>
      {cfg.last_sent ? <Text style={s.meta}>Last sent {when(cfg.last_sent.at)} for {cfg.last_sent.month} · {cfg.last_sent.directors} director(s)</Text> : null}
      <View style={s.btns}>
        <TouchableOpacity style={s.ghost} onPress={() => run('preview')} disabled={!!busy} testID="missing-alert-preview">
          {busy === 'preview' ? <ActivityIndicator size="small" color="#15803D" /> : <Text style={s.ghostText}>Preview messages</Text>}
        </TouchableOpacity>
        <TouchableOpacity style={s.ghost} onPress={() => run('me')} disabled={!!busy} testID="missing-alert-send-me">
          {busy === 'me' ? <ActivityIndicator size="small" color="#15803D" /> : <Text style={s.ghostText}>Send to me</Text>}
        </TouchableOpacity>
      </View>
      {note ? <Text style={s.note} testID="missing-alert-note">{note}</Text> : null}
      {preview && (
        <View testID="missing-alert-preview-list">
          {preview.length === 0 ? <Text style={s.meta}>Nobody would be messaged.</Text> : preview.map((m: any) => (
            <View key={m.employee_id} style={s.msg} testID={`missing-alert-msg-${m.employee_id}`}>
              <Text style={s.msgTo}>{m.name} ({m.employee_id}){m.has_mobile ? '' : ' · no WhatsApp number — bell only'}</Text>
              <Text style={s.msgText}>{m.text}</Text>
            </View>
          ))}
        </View>
      )}
      <View style={s.hr} testID="hr-note-box">
        <View style={s.head}>
          <Ionicons name="notifications-outline" size={16} color="#15803D" />
          <Text style={s.title}>Daily note to HR and Store Directors</Text>
          <Switch value={!!cfg.hr_daily} onValueChange={toggleHr} testID="hr-note-toggle" />
        </View>
        <Text style={s.sub} testID="hr-note-schedule">
          {cfg.hr_daily ? `Every day from the ${nth(cfg.hr_from_day)} at ${String(cfg.hour_uae).padStart(2, '0')}:00 UAE while somebody has no GP target` : 'Switched off'} — bell, WhatsApp and e-mail. HR gets every store with the reasons given; each Store Director gets their own store. It stops by itself once nobody is missing.
        </Text>
        {cfg.hr_last ? <Text style={s.meta} testID="hr-note-last">Last run {when(cfg.hr_last.at)} · {cfg.hr_last.staff_missing ? `${cfg.hr_last.staff_missing} staff missing · ${cfg.hr_last.told} told` : 'nobody missing, nothing sent'}</Text> : null}
        <View style={s.btns}>
          <TouchableOpacity style={s.ghost} onPress={previewHr} disabled={!!busy} testID="hr-note-preview">
            {busy === 'hr' ? <ActivityIndicator size="small" color="#15803D" /> : <Text style={s.ghostText}>Preview today's note</Text>}
          </TouchableOpacity>
        </View>
        {hrPreview && (
          <View style={s.msg} testID="hr-note-preview-box">
            {hrPreview.error ? <Text style={s.msgText}>{hrPreview.error}</Text> : !hrPreview.staff_missing ? <Text style={s.msgText}>Nobody is missing — no note would be sent.</Text> : (
              <>
                <Text style={s.msgTo} testID="hr-note-preview-to">To: {(hrPreview.to || []).map((p: any) => `${p.name} (${p.employee_id})${p.whatsapp ? '' : ' · no WhatsApp number'}${p.email ? '' : ' · no e-mail'}`).join(', ') || 'nobody has the HR role'}</Text>
                <Text style={s.msgText} testID="hr-note-preview-text">{hrPreview.text}</Text>
                <Text style={[s.msgTo, { marginTop: 8 }]} testID="hr-note-preview-directors">
                  Store Directors (own store only): {(hrPreview.directors || []).map((d: any) => `${d.name} (${d.employee_id}) — ${Object.entries(d.stores || {}).map(([b, n]) => `${b} ${n}`).join(', ')}${d.whatsapp ? '' : ' · no WhatsApp number'}${d.email ? '' : ' · no e-mail'}`).join(' · ') || 'none'}
                </Text>
                {(hrPreview.no_director || []).length > 0 && <Text style={s.msgText} testID="hr-note-preview-nodir">No Store Director is named for {(hrPreview.no_director || []).join(', ')}.</Text>}
              </>
            )}
          </View>
        )}
      </View>
    </View>
  );
};

const s = StyleSheet.create({
  card: { backgroundColor: '#F0FDF4', borderColor: '#BBF7D0', borderWidth: 1, borderRadius: 12, padding: 12, marginBottom: 12 },
  hr: { borderTopWidth: 1, borderTopColor: '#BBF7D0', marginTop: 12, paddingTop: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { flex: 1, fontSize: 14, fontWeight: '800', color: '#14532D' },
  sub: { fontSize: 12, color: '#166534', marginTop: 4 },
  meta: { fontSize: 11, color: '#6B7280', marginTop: 4 },
  btns: { flexDirection: 'row', gap: 8, marginTop: 10 },
  ghost: { flex: 1, borderWidth: 1, borderColor: '#15803D', borderRadius: 999, paddingVertical: 8, alignItems: 'center' },
  ghostText: { color: '#15803D', fontWeight: '700', fontSize: 12 },
  note: { fontSize: 12, color: '#14532D', fontWeight: '600', marginTop: 8 },
  msg: { backgroundColor: '#fff', borderRadius: 8, padding: 8, marginTop: 8, borderWidth: 1, borderColor: '#DCFCE7' },
  msgTo: { fontSize: 11, fontWeight: '800', color: '#14532D', marginBottom: 2 },
  msgText: { fontSize: 12, color: '#1F2937', lineHeight: 17 },
});

export default MissingTargetAlertCard;
