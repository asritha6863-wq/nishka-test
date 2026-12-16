import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, Platform, Linking } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { api } from '../services/api';

/** PUBLIC page: no login. /careers = full page. /careers?embed=1 = no header/footer, for an <iframe> on the company website. */
const INK = '#36121B', ROSE = '#C04365', MUTED = '#6f5a60', LINE = '#ead7dc';

type Job = { slug: string; title: string; department: string; location: string; openings: number; min_years: number; languages: string[]; summary: string; posted_days_ago: number };

const posted = (d: number) => (d <= 0 ? 'Posted today' : d === 1 ? 'Posted 1 day ago' : `Posted ${d} days ago`);

export default function Careers() {
  const router = useRouter();
  const { embed } = useLocalSearchParams<{ embed?: string }>();
  const isEmbed = embed === '1';
  const [jobs, setJobs] = useState<Job[]>([]);
  const [filters, setFilters] = useState<{ departments: string[]; locations: string[] }>({ departments: [], locations: [] });
  const [q, setQ] = useState('');
  const [dept, setDept] = useState('');
  const [loc, setLoc] = useState('');
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');

  const load = useCallback(async (query = q, d = dept, l = loc) => {
    try {
      setErr('');
      const r = await api.get('/public/careers/jobs', { params: { q: query || undefined, department: d || undefined, location: l || undefined } });
      setJobs(r.data.items);
    } catch { setErr('We could not load the positions. Please try again.'); } finally { setLoading(false); }
  }, [q, dept, loc]);

  useEffect(() => { api.get('/public/careers/filters').then(r => setFilters(r.data)).catch(() => {}); load('', '', ''); }, []);

  const apply = (slug: string) => {
    const path = `/apply/${slug}`;
    if (isEmbed) {                         // inside the company website: open the form in a new tab
      if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(`${window.location.origin}${path}`, '_blank', 'noopener');
      else Linking.openURL(path);
    } else router.push(path as any);
  };

  return (
    <ScrollView style={[s.page, isEmbed && s.pageEmbed]} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
      {!isEmbed && (
        <View style={s.hero}>
          <Text style={s.brand}>NISHKA</Text>
          <Text style={s.tag}>MOMENTOUS JEWELLERY</Text>
          <Text style={s.h1}>Careers</Text>
          <Text style={s.lead}>Join the team behind the brand. See where we are hiring.</Text>
        </View>
      )}
      <View style={s.wrap}>
        <TextInput style={s.search} placeholder="Search by job title, department or place" placeholderTextColor="#a38d94" value={q} onChangeText={setQ}
          onSubmitEditing={() => load(q, dept, loc)} returnKeyType="search" testID="careers-search" />
        {filters.departments.length > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.chips}>
            <Chip label="All departments" on={!dept} onPress={() => { setDept(''); load(q, '', loc); }} />
            {filters.departments.map(d => <Chip key={d} label={d} on={dept === d} onPress={() => { setDept(d); load(q, d, loc); }} />)}
          </ScrollView>
        )}
        {filters.locations.length > 1 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.chips}>
            <Chip label="All locations" on={!loc} onPress={() => { setLoc(''); load(q, dept, ''); }} />
            {filters.locations.map(l => <Chip key={l} label={l} on={loc === l} onPress={() => { setLoc(l); load(q, dept, l); }} />)}
          </ScrollView>
        )}

        {loading && <ActivityIndicator color={ROSE} style={{ marginTop: 40 }} />}
        {!!err && <Text style={s.err}>{err}</Text>}
        {!loading && !err && jobs.length === 0 && <Text style={s.empty} testID="careers-empty">No open positions right now.</Text>}
        {jobs.map(j => (
          <View key={j.slug} style={s.card} testID={`job-${j.slug}`}>
            <Text style={s.title}>{j.title}</Text>
            <Text style={s.meta}>{j.department}{j.location ? `  ·  ${j.location}` : ''}</Text>
            <View style={s.tags}>
              <Text style={s.tag2}>{j.openings} {j.openings === 1 ? 'opening' : 'openings'}</Text>
              {j.min_years > 0 && <Text style={s.tag2}>{j.min_years}+ years</Text>}
              {j.languages.length > 0 && <Text style={s.tag2}>{j.languages.join(', ')}</Text>}
            </View>
            {!!j.summary && <Text style={s.sum}>{j.summary}</Text>}
            <View style={s.foot}>
              <Text style={s.posted}>{posted(j.posted_days_ago)}</Text>
              <TouchableOpacity style={s.btn} onPress={() => apply(j.slug)} testID={`apply-${j.slug}`}><Text style={s.btnTxt}>Apply</Text></TouchableOpacity>
            </View>
          </View>
        ))}
      </View>
      {!isEmbed && <Text style={s.footer}>© Nishka Jewellery. We keep your details private and use them only for hiring.</Text>}
    </ScrollView>
  );
}

const Chip = ({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) => (
  <TouchableOpacity style={[s.chip, on && s.chipOn]} onPress={onPress}><Text style={[s.chipTxt, on && { color: '#fff' }]}>{label}</Text></TouchableOpacity>
);

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#FBF7F7' }, pageEmbed: { backgroundColor: 'transparent' },
  content: { paddingBottom: 40 },
  hero: { backgroundColor: INK, paddingVertical: 36, paddingHorizontal: 20, alignItems: 'center' },
  brand: { color: '#fff', fontSize: 28, fontWeight: '800', letterSpacing: 6 }, tag: { color: '#D98CA0', fontSize: 11, letterSpacing: 3, marginTop: 2 },
  h1: { color: '#fff', fontSize: 30, fontWeight: '700', marginTop: 18 }, lead: { color: '#f3c3d0', marginTop: 6, textAlign: 'center' },
  wrap: { width: '100%', maxWidth: 820, alignSelf: 'center', padding: 16 },
  search: { backgroundColor: '#fff', borderWidth: 1, borderColor: LINE, borderRadius: 10, padding: 12, fontSize: 15, color: INK },
  chips: { marginTop: 10, flexGrow: 0 },
  chip: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: LINE, backgroundColor: '#fff', marginRight: 8 },
  chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: LINE, padding: 16, marginTop: 14 },
  title: { fontSize: 19, fontWeight: '700', color: INK }, meta: { color: MUTED, marginTop: 3 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  tag2: { backgroundColor: '#F8E8EC', color: ROSE, fontSize: 12, fontWeight: '600', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  sum: { color: INK, marginTop: 10, lineHeight: 20 },
  foot: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14 },
  posted: { color: MUTED, fontSize: 12 },
  btn: { backgroundColor: ROSE, paddingHorizontal: 22, paddingVertical: 10, borderRadius: 8 }, btnTxt: { color: '#fff', fontWeight: '700' },
  empty: { textAlign: 'center', color: MUTED, marginTop: 50, fontSize: 16 }, err: { color: '#C62828', marginTop: 20, textAlign: 'center' },
  footer: { textAlign: 'center', color: MUTED, fontSize: 12, marginTop: 30, paddingHorizontal: 20 },
});
