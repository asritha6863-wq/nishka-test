/** pt.515 — Best pick (flights: shortest journey, then first reply · hotels: cheapest, then best guest rating, then fastest reply)
 *  + who we are still waiting for (reminded after N office hours) — top of the Desk tools card. */
import React from 'react';
import { View, Text } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { dateTime } from '../shared';

const money = (v: number, cur: string) => `${cur || 'AED'} ${Number(v || 0).toLocaleString('en-US', { maximumFractionDigits: 2 })}`;

function Pick({ icon, label, p, extra, testID }: any) {
  const sub = [p.sub, p.duration && `journey ${p.duration}`, p.stops != null && (p.stops ? `${p.stops} stop${p.stops > 1 ? 's' : ''}` : 'non-stop'), p.breakfast && 'breakfast'].filter(Boolean).join(' · ');
  return (
    <View style={{ borderWidth: 1, borderColor: '#A7F3D0', backgroundColor: '#ECFDF5', borderRadius: 12, padding: 10, gap: 3 }} testID={testID}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
        <Ionicons name={icon} size={13} color="#047857" />
        <Text style={{ fontSize: 10.5, fontWeight: '800', color: '#047857', letterSpacing: 0.6 }}>{label.toUpperCase()}</Text>
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
        <Text style={{ fontSize: 14, fontWeight: '800', color: Colors.textPrimary, flex: 1 }} testID={`${testID}-title`}>{p.title}</Text>
        {p.total > 0 && <Text style={{ fontSize: 14, fontWeight: '800', color: Colors.textPrimary }} testID={`${testID}-total`}>{money(p.total, p.currency)}</Text>}
      </View>
      {!!sub && <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{sub}</Text>}
      <Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>from <Text style={{ fontWeight: '700' }}>{p.source}</Text>{p.at ? ` · ${dateTime(p.at)}` : ''}</Text>
      <View style={{ alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#047857', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, marginTop: 2 }}>
        <Ionicons name="trophy" size={10} color="#fff" />
        <Text style={{ fontSize: 10.5, fontWeight: '700', color: '#fff' }} testID={`${testID}-why`}>{p.why}</Text>
      </View>
      {extra}
    </View>
  );
}

function Waiting({ rows, hours }: any) {
  return (
    <View style={{ borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 10, gap: 4 }} testID="desk-waiting">
      <Text style={{ fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary }}>⏳ Waiting for a reply <Text style={{ fontWeight: '500', color: Colors.textSecondary }}>· reminder after {hours} office hours</Text></Text>
      {rows.map((w: any, i: number) => (
        <Text key={`${w.kind}-${w.name}`} style={{ fontSize: 12, color: Colors.textSecondary }} testID={`desk-waiting-${i}`}>
          <Text style={{ fontWeight: '800', color: Colors.textPrimary }}>{w.kind === 'hotel' ? '🏨' : '✈'} {w.name}</Text> · asked {dateTime(w.asked_at)} · {w.office_hours} office h
          {w.reminded_at ? <Text style={{ color: '#B45309', fontWeight: '700' }}> · reminded {dateTime(w.reminded_at)}</Text> : null}
        </Text>
      ))}
    </View>
  );
}

export function BestPick({ ctx }: { ctx: any }) {
  const bp = ctx?.best_pick || {};
  const waiting = ctx?.waiting || [];
  if (!bp.flight && !bp.hotel && !waiting.length) return null;
  const ch = bp.flight?.cheapest;
  return (
    <View style={{ gap: 8 }} testID="desk-best-pick">
      {bp.flight && <Pick icon="airplane" label={`Best flight · of ${bp.flight.count}`} p={bp.flight.best} testID="best-flight"
        extra={ch ? <Text style={{ fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 }} testID="best-flight-cheapest">Cheapest: <Text style={{ fontWeight: '700' }}>{ch.title}</Text> {money(ch.total, ch.currency)}{ch.duration ? ` · ${ch.duration}` : ''} · {ch.source}</Text> : null} />}
      {bp.hotel && <Pick icon="bed" label={`Best hotel · of ${bp.hotel.count}`} p={bp.hotel.best} testID="best-hotel" />}
      {waiting.length > 0 && <Waiting rows={waiting} hours={ctx.reply_nudge_hours} />}
    </View>
  );
}
