/** pt.353 — approvals + history of one travel request */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';
import { st, Pill, CurText, dateTime, hoursText, TRAVEL_BLUE } from './shared';

const ACTION: Record<string, string> = { created: 'Created', submitted: 'Submitted', edited: 'Edited', line_approved: 'Line manager approved', traveler_removed: 'Traveler removed', to_operations_head: 'To Operations Head', approved: 'Approved by Operations Head', ground_approved: 'Approved — local travel (line approvals complete)', rejected: 'Rejected', sent_back: 'Sent back', withdrawn: 'Withdrawn',
  options_sent: 'Options sent', option_selected: 'Option selected', option_selected_on_behalf: 'Option selected by the desk', reapproved: 'Selection re-approved', selection_declined: 'Selection declined', alternatives_requested: 'Alternatives requested', booked: 'Booking recorded',
  file_added: 'Document added', file_removed: 'Document removed', details_confirmed: 'Passport details confirmed', change_recorded: 'Change recorded', change_requested: 'Change requested', cancelled: 'Cancelled', bill_submitted: 'Bill submitted', bill_returned: 'Bill returned', bill_paid: 'Bill paid', closed: 'Closed',
  claim_submitted: 'Expense claim submitted', claim_approved: 'Expense claim approved', claim_returned: 'Expense claim returned', claim_rejected: 'Expense claim rejected', claim_settled: 'Expense claim paid', trip_pack: 'Trip pack downloaded', profile_synced: 'Passport details synced',
  escalated: 'Escalated to the Operations Head', chain_fix_requested: 'HR asked to fix the approval chain' };
const STAGE: Record<string, string> = { line_manager: 'Line manager', operations_head: 'Operations Head', reapproval: 'Re-approval' };
const TONE: Record<string, string> = { approve: '#16A34A', reject: '#DC2626', send_back: '#D97706', remove: '#DC2626' };

export function Timeline({ d }: { d: any }) {
  const [all, setAll] = useState(false);
  const history = [...(d.history || [])].reverse();
  const shown = all ? history : history.slice(0, 6);
  return (
    <>
      <View style={st.card} testID="trip-approvals">
        <Text style={st.section}>Approvals</Text>
        {!d.approvals?.length && <Text style={st.hint}>No decisions yet.</Text>}
        {(d.approvals || []).map((a: any, i: number) => (
          <View key={i} style={{ paddingVertical: 4, gap: 2, borderBottomWidth: i < d.approvals.length - 1 ? 0.5 : 0, borderBottomColor: Colors.border }} testID={`approval-${i}`}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}><Pill text={a.action} color={TONE[a.action] || '#6B7280'} /><Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>{STAGE[a.stage] || a.stage}{a.traveler ? ` · ${(d.travelers || []).find((t: any) => t.employee_id === a.traveler)?.name || a.traveler}` : ''}</Text></View>
            <Text style={st.hint}>{a.by?.name} · {dateTime(a.at)}{a.comment ? ` — ${a.comment}` : ''}{a.auto ? ' (auto)' : ''}</Text>
          </View>
        ))}
      </View>
      <View style={st.card} testID="trip-timeline">
        <Text style={st.section}>Timeline</Text>
        <Text style={st.hint}>Submitted {dateTime(d.submitted_at)} · at this stage {hoursText(d.sla?.hours)}</Text>
        {shown.map((h: any, i: number) => (
          <View key={i} style={{ paddingVertical: 4, gap: 1, borderBottomWidth: i < shown.length - 1 ? 0.5 : 0, borderBottomColor: Colors.border }} testID={`history-${i}`}>
            <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}><Text style={{ fontWeight: '800' }}>{h.action === 'approved' && d.travel_mode === 'ground' ? 'Approved' : ACTION[h.action] || String(h.action).replace(/_/g, ' ')}</Text> <Text style={{ color: Colors.textSecondary }}>· {h.by?.name} · {dateTime(h.at)}</Text></Text>
            {!!h.note && <CurText text={h.note} style={{ fontSize: 12, color: Colors.textSecondary }} />}
          </View>
        ))}
        {history.length > 6 && <TouchableOpacity onPress={() => setAll((s) => !s)} testID="timeline-toggle"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 12.5 }}>{all ? 'Show less' : `Show all ${history.length} entries`}</Text></TouchableOpacity>}
      </View>
    </>
  );
}
