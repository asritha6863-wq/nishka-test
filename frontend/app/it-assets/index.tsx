/** pt.308 — Assets module home: totals · per type · per employee · register with filters/search · import / export */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { Asset, ASSET_TEAL, STATUS_COLORS, downloadFile, openPdf, notify } from '../../components/assets/shared';
import { AssetRow } from '../../components/assets/AssetRow';
import { Totals, TypeGrid, PeopleList, ValuationCard, Summary } from '../../components/assets/AssetSummary';
import { DigestCard } from '../../components/assets/DigestCard';
import { DownloadOnly } from '../../components/DownloadOnly';

const STATUS_CHIPS = [
  { key: null, label: 'All' }, { key: 'in_stock', label: 'In stock' }, { key: 'assigned', label: 'Assigned' }, { key: 'pending_receipt', label: 'Awaiting receipt' },
  { key: 'in_repair', label: 'In repair' }, { key: 'retired', label: 'Retired' },
];

export default function AssetsHome() {
  const router = useRouter();
  const params = useLocalSearchParams<{ holder?: string; type?: string }>();
  const [me, setMe] = useState<any>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [rows, setRows] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [type, setType] = useState<string | null>(params.type || null);
  const [status, setStatus] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [employee, setEmployee] = useState<string | null>(params.holder || null);
  const [exporting, setExporting] = useState(false);

  const load = useCallback(async () => {
    try {
      const [m, s, l] = await Promise.all([
        api.get('/assets/me'), api.get('/assets/summary'),
        api.get('/assets', { params: { type: type || undefined, status: status || undefined, holder: employee || undefined, q: q || undefined, sort: employee ? 'type' : 'tag' } }),
      ]);
      setMe(m.data); setSummary(s.data); setRows(l.data?.assets || []);
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load assets'); }
    finally { setLoading(false); setRefreshing(false); }
  }, [type, status, employee, q]);
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t); }, [load, q]);

  const manage = !!me?.caps?.manage;
  const exportXlsx = async () => {
    setExporting(true);
    try { await downloadFile('/assets/export.xlsx', 'Nishka_IT_Assets.xlsx'); } catch (e: any) { notify('Error', e?.message || 'Export failed'); } finally { setExporting(false); }
  };
  const personName = employee ? (rows[0]?.assigned_to?.name || summary?.by_person.find((p) => p.employee_id === employee)?.name || employee) : null;

  return (
    <SafeAreaView style={styles.container} testID="assets-screen">
      <View style={styles.header}>
        <BackButton testID="assets-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>IT Assets</Text>
          <Text style={styles.headerSub}>Laptops, desktops, mobiles, SIMs, cameras — who has what, what it's worth</Text>
        </View>
        {(manage || me?.caps?.view_all) && (
          <TouchableOpacity style={styles.gear} onPress={() => router.push('/it-assets/scan' as any)} testID="assets-scan-btn">
            <Ionicons name="scan-outline" size={18} color={ASSET_TEAL} />
          </TouchableOpacity>
        )}
        {(manage || me?.caps?.view_all) && (
          <TouchableOpacity style={styles.gear} onPress={() => router.push('/it-assets/settings' as any)} testID="assets-settings-btn">
            <Ionicons name="settings-outline" size={18} color={ASSET_TEAL} />
          </TouchableOpacity>
        )}
        {manage && (
          <TouchableOpacity style={styles.newBtn} onPress={() => router.push('/it-assets/new' as any)} testID="assets-new-btn">
            <Ionicons name="add" size={18} color="#fff" /><Text style={styles.newTxt}>Add</Text>
          </TouchableOpacity>
        )}
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {loading && !summary ? <ActivityIndicator color={ASSET_TEAL} style={{ marginTop: 40 }} /> : summary && (
          <>
            <Totals s={summary} />
            <TypeGrid s={summary} active={type} onPick={(t) => { setType(t); setEmployee(null); }} />
            {!employee && <ValuationCard s={summary} onSettings={manage || me?.caps?.view_all ? () => router.push('/it-assets/settings' as any) : undefined} />}
            {!employee && <PeopleList s={summary} />}
            {(manage || me?.caps?.view_all) && !employee && <DigestCard manage={manage} />}
            {(manage || me?.caps?.view_all) && (
              <View style={styles.tools}>
                {manage && <TouchableOpacity style={styles.tool} onPress={() => router.push('/it-assets/import' as any)} testID="assets-import-btn"><Ionicons name="cloud-upload-outline" size={16} color={ASSET_TEAL} /><Text style={styles.toolTxt}>Import Excel</Text></TouchableOpacity>}
                <DownloadOnly><TouchableOpacity style={styles.tool} onPress={exportXlsx} disabled={exporting} testID="assets-export-btn">
                  {exporting ? <ActivityIndicator size="small" color={ASSET_TEAL} /> : <Ionicons name="download-outline" size={16} color={ASSET_TEAL} />}<Text style={styles.toolTxt}>Export Excel</Text>
                </TouchableOpacity></DownloadOnly>
              </View>
            )}
          </>
        )}
        <View style={styles.list} testID="assets-list">
          <View style={styles.listHead}>
            <Text style={styles.listTitle}>{employee ? `${personName}'s assets` : 'Register'} <Text style={styles.listCount}>({rows.length})</Text></Text>
            <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center' }}>
              {employee && <TouchableOpacity onPress={() => setEmployee(null)} testID="assets-clear-person"><Text style={{ color: ASSET_TEAL, fontWeight: '700', fontSize: 12 }}>Everyone</Text></TouchableOpacity>}
              {me?.caps?.view_all && rows.length > 0 && (
                <TouchableOpacity onPress={() => openPdf(`/assets/labels.pdf?layout=a4&ids=${rows.map((a) => a.asset_id).join(',')}`)} style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }} testID="assets-print-labels">
                  <Ionicons name="qr-code-outline" size={14} color={ASSET_TEAL} /><Text style={{ color: ASSET_TEAL, fontWeight: '700', fontSize: 12 }}>Print {rows.length} label{rows.length === 1 ? '' : 's'}</Text>
                </TouchableOpacity>
              )}
            </View>
          </View>
          <View style={styles.search}>
            <Ionicons name="search" size={16} color={Colors.textSecondary} />
            <TextInput style={styles.searchInput} value={q} onChangeText={setQ} placeholder="Tag, serial, IMEI, SIM, model, person…" placeholderTextColor={Colors.textDisabled} testID="assets-search" />
            {!!q && <TouchableOpacity onPress={() => setQ('')}><Ionicons name="close-circle" size={16} color={Colors.textDisabled} /></TouchableOpacity>}
          </View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
            {STATUS_CHIPS.map((c) => (
              <TouchableOpacity key={String(c.key)} style={[styles.chip, status === c.key && { backgroundColor: c.key ? STATUS_COLORS[c.key] : ASSET_TEAL, borderColor: 'transparent' }]} onPress={() => setStatus(c.key)} testID={`assets-status-${c.key || 'all'}`}>
                <Text style={[styles.chipTxt, status === c.key && { color: '#fff' }]}>{c.label}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          {rows.length === 0 ? (
            <Text style={styles.empty} testID="assets-empty">{loading ? 'Loading…' : manage ? 'No assets match. Add one or import your existing register from Excel.' : 'No assets to show.'}</Text>
          ) : rows.map((a) => <AssetRow key={a.asset_id} a={a} />)}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: ASSET_TEAL, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 8 },
  gear: { padding: 8, borderRadius: 999, backgroundColor: ASSET_TEAL + '12' },
  newTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  tools: { flexDirection: 'row', gap: 8 },
  tool: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.cardBackground, borderRadius: 12, paddingVertical: 11, borderWidth: 1, borderColor: ASSET_TEAL + '55' },
  toolTxt: { color: ASSET_TEAL, fontWeight: '700', fontSize: 13 },
  list: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  listHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingTop: 12 },
  listTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  listCount: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, margin: 12, marginBottom: 6, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8 },
  searchInput: { flex: 1, fontSize: 13.5, color: Colors.textPrimary, padding: 0 },
  chips: { gap: 6, paddingHorizontal: 12, paddingBottom: 8 },
  chip: { paddingHorizontal: 11, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.background },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  empty: { textAlign: 'center', color: Colors.textSecondary, padding: 20, fontSize: 13, lineHeight: 18 },
});
