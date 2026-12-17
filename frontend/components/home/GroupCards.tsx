/** The cards that used to sit on Home, now on the module page they belong to. Each keeps the condition it had on Home;
 *  most also hide themselves when they have nothing to show or the server refuses (403). */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import UI from '../../constants/ui';
import { useT } from '../../i18n';
import { CardId } from '../../constants/moduleGroups';
import { SecurityTodayCard } from '../SecurityTodayCard';
import { DeliveryTickBoardCard } from '../DeliveryTickBoardCard';
import { EscalationBoardCard } from './EscalationBoardCard';
import { LeadershipAlertsCard } from '../LeadershipAlertsCard';
import { MyDutyCard } from '../MyDutyCard';
import { MyAssetsCard } from '../assets/MyAssetsCard';
import { PrivateAnswersHomeCard } from '../forms/PrivateAnswersHomeCard';
import { FormProgressHomeCard } from '../forms/FormProgressHomeCard';
import { RouteQueueHomeCard } from '../forms/RouteQueueHomeCard';
import { MyRequisitionsCard } from '../MyRequisitionsCard';
import { SignaturesPendingCard } from '../SignaturesPendingCard';
import { SpendCard } from '../SpendCard';
import { DeptBudgetCard } from './DeptBudgetCard';
import { MyConversionCard } from '../MyConversionCard';
import { MyReadStreakCard } from '../MyReadStreakCard';
import { LicenceRenewalsCard } from './LicenceRenewalsCard';

type Access = { user: any; hasModule: (k: string) => boolean };

function HrStats() {
  const router = useRouter();
  const { t } = useT();
  const [d, setD] = useState<any>(null);
  useEffect(() => { api.get('/dashboard/hr').then((r) => setD(r.data)).catch(() => setD(null)); }, []);
  if (!d) return null;
  const rows: [string, number, string][] = [['Employees', d.employee_stats?.total || 0, '/hr/users'], ['Branches', d.organization?.branches || 0, '/hr/branches'],
    ['Active forms', d.assessment_stats?.published_forms || 0, '/hr/forms']];
  return (
    <View style={s.stats} testID="group-card-hrstats">
      {rows.map(([l, v, r]) => (
        <TouchableOpacity key={l} style={s.stat} onPress={() => router.push(r as any)}>
          <Text style={s.statVal}>{v}</Text><Text style={s.statL}>{t(l)}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

function one(id: CardId, a: Access): React.ReactNode {
  const { user, hasModule } = a;
  const eid = String(user?.employee_id || '');
  const owner = eid === '007' || user?.role === 'superadmin';   // pt.500 — these boards: 007 and the SuperAdmin account only
  switch (id) {
    case 'security': return owner && hasModule('security-log') ? <SecurityTodayCard /> : null;
    case 'delivery': return owner && hasModule('whatsapp-delivery') ? <DeliveryTickBoardCard /> : null;
    case 'escalation': return owner && hasModule('tickets') && hasModule('escalation_board') ? <EscalationBoardCard /> : null;
    case 'leadership': return owner && hasModule('profit-warnings') ? <LeadershipAlertsCard /> : null;
    case 'duty': return hasModule('my-duty') ? <MyDutyCard /> : null;
    case 'assets': return <MyAssetsCard />;
    case 'forms': return (<>
      {!!eid && <PrivateAnswersHomeCard />}
      {!['employee', 'staff'].includes(user?.role || '') && <FormProgressHomeCard />}
      <RouteQueueHomeCard employeeId={user?.employee_id} />
    </>);
    case 'hrstats': return ['hr', 'superadmin'].includes(user?.role || '') && hasModule('hrms') ? <HrStats /> : null;
    case 'requisitions': return hasModule('procurement') ? <MyRequisitionsCard /> : null;
    case 'signatures': return eid ? <SignaturesPendingCard employeeId={eid} /> : null;
    case 'spend': return hasModule('procurement') ? <SpendCard /> : null;
    case 'budget': return <DeptBudgetCard />;
    case 'conversion': return <MyConversionCard />;
    case 'streak': return <MyReadStreakCard />;
    case 'licences': return eid ? <LicenceRenewalsCard /> : null;
  }
  return null;
}

export function GroupCards({ ids, access }: { ids: CardId[]; access: Access }) {
  return (
    <View style={s.wrap}>
      {ids.map((id) => { const c = one(id, access); return c ? <View key={id} testID={`group-card-${id}`}>{c}</View> : null; })}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: 12, marginTop: 16 },
  stats: { flexDirection: 'row', backgroundColor: UI.tile, borderRadius: 14, borderWidth: 1, borderColor: UI.tileBorder, paddingVertical: 14 },
  stat: { flex: 1, alignItems: 'center' },
  statVal: { fontSize: 24, fontWeight: '800', color: UI.ink },
  statL: { fontSize: 12.5, color: UI.muted, marginTop: 2 },
});
