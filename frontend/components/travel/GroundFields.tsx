/** pt.364 — local / ground travel fields (taxi, Dubai → Abu Dhabi, within Dubai, within India): mode · route · date/time · estimated fare · link to a main trip */
import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';
import { DateInput } from '../DateInput';
import { api } from '../../services/api';
import { st, Field, Row, Chips, Toggle, CurName, CurText, TRAVEL_BLUE } from './shared';

const In = (props: any) => <TextInput {...props} style={st.input} placeholderTextColor={Colors.textDisabled} />;

export function GroundFields({ f, set, me }: { f: any; set: (k: string) => (v: any) => void; me: any }) {
  const [trips, setTrips] = useState<any[]>([]);
  useEffect(() => { api.get('/travel/my').then((r) => setTrips((r.data?.mine || []).filter((t: any) => t.travel_mode !== 'ground' && !['paid', 'rejected', 'cancelled', 'draft'].includes(t.status)))).catch(() => {}); }, []);
  return (
    <View style={st.card} testID="ground-fields">
      <Text style={st.section}>Local travel</Text>
      <Field label="How" required><Chips options={me.ground_modes || []} value={f.ground_mode} onChange={set('ground_mode')} testID="ground-mode" /></Field>
      <Toggle label="Within one city (e.g. around Dubai / around Mumbai)" value={f.within_city} onChange={set('within_city')} testID="ground-within-city" />
      <Row>
        <Field label={f.within_city ? 'City' : 'From'} required><In value={f.from_city} onChangeText={set('from_city')} placeholder="Dubai" testID="travel-from-city" /></Field>
        {!f.within_city && <Field label="To" required><In value={f.to_city} onChangeText={set('to_city')} placeholder="Abu Dhabi" testID="travel-to-city" /></Field>}
      </Row>
      <Row>
        <Field label="Date" required><DateInput style={st.input} value={f.depart_date} onChangeISO={set('depart_date')} placeholderTextColor={Colors.textDisabled} testID="travel-depart" /></Field>
        <Field label="Return (if another day)"><DateInput style={st.input} value={f.return_date} onChangeISO={set('return_date')} placeholderTextColor={Colors.textDisabled} testID="travel-return" /></Field>
      </Row>
      <Field label="Time"><In value={f.time_window} onChangeText={set('time_window')} placeholder="09:00 – back by 18:00" testID="travel-time-window" /></Field>
      <Field label="Estimated fare" required hint="you pay and claim it with the receipts after the trip"><In value={f.budget_estimate} onChangeText={set('budget_estimate')} keyboardType="decimal-pad" placeholder="0" testID="travel-budget" /></Field>
      <Field label="Currency of the fare" hint={f.currency !== 'AED' ? <CurText text={me.fx_text?.[f.currency]} style={st.hint} /> : undefined}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }} testID="ground-currency">
          {(me.currencies || []).map((c: any) => (
            <TouchableOpacity key={c.code} onPress={() => set('currency')(c.code)} style={[st.chip, f.currency === c.code && st.chipOn]} testID={`currency-${c.code}`}>
              <CurName cur={c.code} size={12.5} color={f.currency === c.code ? '#fff' : TRAVEL_BLUE} />
            </TouchableOpacity>
          ))}
        </View>
      </Field>
      {trips.length > 0 && (
        <Field label="Part of a trip? (optional)">
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {trips.slice(0, 6).map((t: any) => (
              <TouchableOpacity key={t.trip_id} onPress={() => set('link_to')(f.link_to === t.trip_id ? null : t.trip_id)} style={[st.chip, f.link_to === t.trip_id && st.chipOn]} testID={`ground-link-${t.number}`}>
                <Text style={{ fontSize: 12, fontWeight: '700', color: f.link_to === t.trip_id ? '#fff' : TRAVEL_BLUE }}>{t.number} · {t.route || `${t.from_city} → ${t.to_city}`}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </Field>
      )}
    </View>
  );
}
