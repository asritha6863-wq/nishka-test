/** pt.363 — "Who will approve" strip on the New Travel Request form: per traveler the line chain → Operations Head → Travel desk */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { TRAVEL_BLUE } from './shared';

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

export function ChainPreview({ ids }: { ids: string[] }) {
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const key = ids.join(',');
  useEffect(() => {
    if (!key) { setData(null); return; }
    const n = ++seq.current;
    setBusy(true);
    const t = setTimeout(async () => {
      try { const r = await api.get(`/travel/approval-preview?travelers=${encodeURIComponent(key)}`); if (n === seq.current) setData(r.data); }
      catch { if (n === seq.current) setData(null); }
      finally { if (n === seq.current) setBusy(false); }
    }, 350);
    return () => clearTimeout(t);
  }, [key]);
  if (!key) return null;
  const ops = (data?.ops_people || []).map((p: any) => first(p.name)).join(' / ');
  const desk = (data?.desk_people || []).map((p: any) => first(p.name)).join(' / ');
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
            {t.chain.length > 0 && <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />}
            <Step name={ops || 'Operations Head'} label={data.ops_auto ? 'Operations Head · raised by them' : 'Operations Head'} status={data.ops_auto ? 'approved' : 'pending'} testID={`chain-preview-ops-${t.employee_id}`} />
            <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />
            <Step name={desk || 'Travel desk'} label="travel desk" status="pending" testID={`chain-preview-desk-${t.employee_id}`} />
          </View>
          {t.chain.filter((c: any) => c.auto).map((c: any) => <Text key={c.employee_id} style={{ fontSize: 11, color: '#6B7280' }}>↳ {first(c.name)}: {c.auto}</Text>)}
        </View>
      ))}
      {!!data?.note && <Text style={{ fontSize: 11, color: '#6B7280' }} testID="chain-preview-note">{data.note}</Text>}
    </View>
  );
}
