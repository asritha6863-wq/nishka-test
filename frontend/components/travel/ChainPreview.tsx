/** pt.363 — "Who will approve" strip on the New Travel Request form: per traveler the line chain → Operations Head → Travel desk.
 *  pt.364 — `mode="ground"` (local travel: chain → Accounts, no Ops Head) · chain gaps → "Ask HR to fix" (WhatsApp + in-app to HR with a one-tap link). */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, ActivityIndicator, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { TRAVEL_BLUE, notify } from './shared';

const first = (n?: string) => (n || '').split(' ')[0];
const STEP: Record<string, { color: string; mark: string }> = { approved: { color: '#16A34A', mark: '✓ ' }, skipped: { color: '#9CA3AF', mark: '↷ ' }, pending: { color: Colors.textPrimary, mark: '' } };

function Step({ name, label, status, note, testID }: { name: string; label: string; status: string; note?: string; testID: string }) {
  const s = STEP[status] || STEP.pending;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }} testID={testID}>
      <Text style={{ fontSize: 12, fontWeight: '700', color: s.color }}>{s.mark}{name} <Text style={{ fontWeight: '500', color: Colors.textSecondary }}>({label})</Text></Text>
      {!!note && <Ionicons name="information-circle-outline" size={12} color="#9CA3AF" />}
    </View>
  );
}

function Gaps({ t, hr, onAsked }: { t: any; hr: string; onAsked: (eid: string, at: string) => void }) {
  const [busy, setBusy] = useState(false);
  const ask = async () => {
    setBusy(true);
    try { const r = await api.post('/travel/chain-fix', { employee_id: t.employee_id }); if (r.data.sent) { onAsked(t.employee_id, new Date().toISOString()); notify('HR asked', `${hr || 'HR'} got a WhatsApp with a one-tap link to ${first(t.name)}'s record.`); } else notify('Not sent', r.data.detail); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not ask HR'); } finally { setBusy(false); }
  };
  return (
    <View style={{ backgroundColor: '#FEF3C7', borderRadius: 10, padding: 8, gap: 6 }} testID={`chain-gap-${t.employee_id}`}>
      <Text style={{ fontSize: 12, color: '#92400E', fontWeight: '700' }}>Approval chain incomplete for {first(t.name)}: {t.gaps.join('; ')}</Text>
      {t.fix_requested_at ? <Text style={{ fontSize: 11.5, color: '#92400E' }} testID={`chain-gap-asked-${t.employee_id}`}>HR was asked today — the chain will complete once the record is fixed.</Text>
        : <TouchableOpacity onPress={ask} disabled={busy} style={{ alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#B45309', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 }} testID={`chain-gap-ask-hr-${t.employee_id}`}>
          <Ionicons name="construct-outline" size={13} color="#fff" /><Text style={{ color: '#fff', fontWeight: '800', fontSize: 12 }}>{busy ? 'Asking…' : `Ask HR${hr ? ` (${hr})` : ''} to fix`}</Text>
        </TouchableOpacity>}
    </View>
  );
}

export function ChainPreview({ ids, mode = 'air' }: { ids: string[]; mode?: string }) {
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const key = ids.join(',');
  useEffect(() => {
    if (!key) { setData(null); return; }
    const n = ++seq.current;
    setBusy(true);
    const t = setTimeout(async () => {
      try { const r = await api.get(`/travel/approval-preview?travelers=${encodeURIComponent(key)}&mode=${mode}`); if (n === seq.current) setData(r.data); }
      catch { if (n === seq.current) setData(null); }
      finally { if (n === seq.current) setBusy(false); }
    }, 350);
    return () => clearTimeout(t);
  }, [key, mode]);
  if (!key) return null;
  const ground = data?.mode === 'ground';
  const ops = (data?.ops_people || []).map((p: any) => first(p.name)).join(' / ');
  const desk = (data?.desk_people || []).map((p: any) => first(p.name)).join(' / ');
  const hr = (data?.hr_people || []).map((p: any) => first(p.name)).join(' / ');
  const onAsked = (eid: string, at: string) => setData((d: any) => ({ ...d, travelers: d.travelers.map((t: any) => (t.employee_id === eid ? { ...t, fix_requested_at: at } : t)) }));
  return (
    <View style={{ backgroundColor: '#EFF6FF', borderRadius: 12, padding: 10, gap: 8 }} testID="chain-preview">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="git-branch-outline" size={15} color={TRAVEL_BLUE} />
        <Text style={{ flex: 1, fontSize: 12.5, fontWeight: '800', color: TRAVEL_BLUE }}>Who will approve</Text>
        {busy && <ActivityIndicator size="small" color={TRAVEL_BLUE} testID="chain-preview-loading" />}
      </View>
      {data?.travelers?.map((t: any) => (
        <View key={t.employee_id} style={{ gap: 3 }} testID={`chain-preview-${t.employee_id}`}>
          {data.travelers.length > 1 && <Text style={{ fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary }}>{t.name}</Text>}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 4 }}>
            {t.chain.length === 0 && <Text style={{ fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic' }} testID={`chain-preview-none-${t.employee_id}`}>No line approver above</Text>}
            {t.chain.map((c: any, i: number) => (
              <React.Fragment key={c.employee_id}>
                {i > 0 && <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />}
                <Step name={first(c.name)} label={c.label.toLowerCase()} status={c.status} note={c.auto} testID={`chain-preview-step-${t.employee_id}-${i}`} />
              </React.Fragment>
            ))}
            {!ground && <>
              {t.chain.length > 0 && <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />}
              <Step name={ops || 'Operations Head'} label={data.ops_auto ? 'Operations Head · raised by them' : 'Operations Head'} status={data.ops_auto ? 'approved' : 'pending'} testID={`chain-preview-ops-${t.employee_id}`} />
            </>}
            {(t.chain.length > 0 || !ground) && <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />}
            <Step name={desk || (ground ? 'Accounts' : 'Travel desk')} label={ground ? 'accounts · settles your claim' : 'travel desk'} status="pending" testID={`chain-preview-desk-${t.employee_id}`} />
          </View>
          {t.chain.filter((c: any) => c.auto).map((c: any) => <Text key={c.employee_id} style={{ fontSize: 11, color: '#6B7280' }}>↳ {first(c.name)}: {c.auto}</Text>)}
          {t.gaps?.length > 0 && <Gaps t={t} hr={hr} onAsked={onAsked} />}
        </View>
      ))}
      {!!data?.note && <Text style={{ fontSize: 11, color: '#6B7280' }} testID="chain-preview-note">{data.note}</Text>}
    </View>
  );
}
