import React, { useEffect, useRef, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Location from 'expo-location';
import { api } from '../../services/api';

type Props = { employeeId: string; branch: string; pin: { latitude: number; longitude: number; radius_meters?: number } | null; onSaved: () => void };
type Fix = { latitude: number; longitude: number; accuracy: number; count: number };

const RADII = [50, 100, 150];

// pt.446 — the store manager stands inside the shop and pins it: we watch the phone's GPS for up to 60 s and keep the best fix
export const PinStoreCard = ({ employeeId, branch, pin, onSaved }: Props) => {
  const [open, setOpen] = useState(!pin);
  const [fix, setFix] = useState<Fix | null>(null);
  const [watching, setWatching] = useState(false);
  const [radius, setRadius] = useState(pin?.radius_meters ? Math.round(pin.radius_meters) : 100);
  const [msg, setMsg] = useState('');
  const [saving, setSaving] = useState(false);
  const sub = useRef<Location.LocationSubscription | null>(null);
  const timer = useRef<any>(null);

  const stop = () => { sub.current?.remove(); sub.current = null; if (timer.current) clearTimeout(timer.current); setWatching(false); };
  useEffect(() => () => stop(), []);

  const start = async () => {
    setMsg(''); setFix(null);
    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== 'granted') { setMsg('Allow Location for Nishka One, then try again.'); return; }
    setWatching(true);
    let best: Fix | null = null;
    sub.current = await Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 2000, distanceInterval: 0 }, (p) => {
      const acc = p.coords.accuracy ?? 999;
      const n = (best?.count || 0) + 1;
      if (!best || acc <= best.accuracy) best = { latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: acc, count: n };
      else best = { ...best, count: n };
      setFix({ ...best });
      if (acc <= 10 && n >= 4) stop();
    });
    timer.current = setTimeout(stop, 60000);
  };

  const save = async () => {
    if (!fix) return;
    setSaving(true); setMsg('');
    try {
      const r = await api.post('/attendance/branch-locations/pin-here', { employee_id: employeeId, branch, latitude: fix.latitude, longitude: fix.longitude, accuracy_m: fix.accuracy, radius_meters: radius });
      setMsg(`Saved — ${r.data.branch} pinned, ${Math.round(r.data.radius_meters)} m radius. Staff can punch in from here now.`);
      stop(); onSaved();
    } catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not save the pin.'); }
    finally { setSaving(false); }
  };

  const good = !!fix && fix.accuracy <= 40;
  return (
    <View style={styles.card} testID="pin-store-card">
      <TouchableOpacity onPress={() => setOpen(!open)} style={styles.head} testID="pin-store-toggle">
        <Ionicons name="pin-outline" size={18} color="#B45309" />
        <Text style={styles.title}>{pin ? `${branch} is pinned (${Math.round(pin.radius_meters || 50)} m)` : `${branch} has no GPS pin — pin it from inside the shop`}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color="#92400E" />
      </TouchableOpacity>
      {open && (
        <View style={{ gap: 8 }}>
          <Text style={styles.help}>Stand at the shop entrance (inside a mall GPS is weakest deep inside — the doorway is best). Tap Start and wait until the accuracy reads ±30 m or better; the app keeps the best reading. Pick a radius: 100 m suits a mall unit, 50 m a street shop.</Text>
          <View style={styles.row}>
            {RADII.map((r) => <TouchableOpacity key={r} onPress={() => setRadius(r)} style={[styles.chip, radius === r && styles.chipOn]} testID={`pin-store-radius-${r}`}><Text style={[styles.chipText, radius === r && { color: '#fff' }]}>{r} m</Text></TouchableOpacity>)}
          </View>
          <View style={styles.row}>
            <TouchableOpacity onPress={watching ? stop : start} style={[styles.btn, styles.btnOutline]} testID="pin-store-start"><Text style={[styles.btnText, { color: '#92400E' }]}>{watching ? 'Stop' : fix ? 'Read again' : 'Start reading GPS'}</Text></TouchableOpacity>
            <TouchableOpacity disabled={!good || saving} onPress={save} style={[styles.btn, (!good || saving) && { opacity: 0.45 }]} testID="pin-store-save"><Text style={styles.btnText}>{saving ? 'Saving…' : pin ? 'Move pin here' : 'Save pin here'}</Text></TouchableOpacity>
          </View>
          {!!fix && <Text style={[styles.acc, { color: good ? '#047857' : '#B45309' }]} testID="pin-store-accuracy">{watching ? 'Reading… ' : ''}best ±{Math.round(fix.accuracy)} m after {fix.count} reading{fix.count > 1 ? 's' : ''}{good ? ' — good enough to save' : ' — wait for ±40 m or better'}</Text>}
          {!fix && watching && <Text style={styles.acc} testID="pin-store-accuracy">Waiting for the first GPS reading…{Platform.OS === 'web' ? ' (browser location)' : ''}</Text>}
          {!!msg && <Text style={styles.msg} testID="pin-store-msg">{msg}</Text>}
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginBottom: 12, gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 13, fontWeight: '700', color: '#92400E' },
  help: { fontSize: 12, color: '#78350F', lineHeight: 17 },
  row: { flexDirection: 'row', gap: 8, flexWrap: 'wrap' },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D' },
  chipOn: { backgroundColor: '#B45309', borderColor: '#B45309' },
  chipText: { fontSize: 12, fontWeight: '700', color: '#92400E' },
  btn: { flex: 1, backgroundColor: '#B45309', borderRadius: 10, paddingVertical: 10, alignItems: 'center' },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FCD34D' },
  btnText: { color: '#fff', fontWeight: '700', fontSize: 13 },
  acc: { fontSize: 12, fontWeight: '700', color: '#92400E' },
  msg: { fontSize: 12, color: '#1F2937', fontWeight: '600' },
});
