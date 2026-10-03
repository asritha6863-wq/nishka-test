/** pt.308 — asset detail: facts, value, warranty, history + IT actions (hand over / return / repair / retire / edit) */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Modal, TextInput, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api, authedUrl, refreshDownloadToken } from '../../services/api';
import { Asset, ASSET_TEAL, STATUS_COLORS, TYPE_ICONS, fmtAED, ddmmyyyy, notify, openPdf, apiBase, appOrigin } from '../../components/assets/shared';
import { PeoplePicker, Person } from '../../components/assets/PeoplePicker';
import { AssetFilesCard } from '../../components/assets/AssetFilesCard';
import { DamageReportModal } from '../../components/assets/DamageReportModal';

type Act = 'return' | 'repair' | 'retire' | null;
const ACT_META: Record<string, { title: string; label: string; color: string; needNote: boolean; hint: string }> = {
  return: { title: 'Return to stock', label: 'Return', color: '#2563EB', needNote: false, hint: 'Condition on return (optional)' },
  repair: { title: 'Repair', label: 'Repair', color: '#9333EA', needNote: false, hint: 'What is wrong / what was fixed (optional)' },
  retire: { title: 'Retire asset', label: 'Retire', color: '#6B7280', needNote: true, hint: 'Reason (required) — beyond repair, sold, lost, stolen…' },
};

function Fact({ k, v, testID }: { k: string; v?: string | number | null; testID?: string }) {
  if (v === undefined || v === null || v === '') return null;
  return <View style={styles.fact}><Text style={styles.factK}>{k}</Text><Text style={styles.factV} testID={testID}>{String(v)}</Text></View>;
}

export default function AssetDetail() {
  const router = useRouter();
  const { asset_id, scan } = useLocalSearchParams<{ asset_id: string; scan?: string }>();
  const [a, setA] = useState<Asset | null>(null);
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState<'handover' | 'transfer' | null>(null);
  const [act, setAct] = useState<Act>(null);
  const [note, setNote] = useState('');
  const [qrUrl, setQrUrl] = useState<string | null>(null);
  const [scanned, setScanned] = useState(false);
  const [damage, setDamage] = useState(false);
  const load = useCallback(async () => { try { const r = await api.get(`/assets/${asset_id}`); setA(r.data); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Not found'); } }, [asset_id]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!a) return;
    let alive = true;
    refreshDownloadToken().then(() => { if (alive) setQrUrl(authedUrl(`${apiBase()}/assets/${a.asset_id}/qr.png?base=${encodeURIComponent(appOrigin())}`)); });
    return () => { alive = false; };
  }, [a?.asset_id]);
  // Scan-to-Act: arriving from the scanner opens the right picker straight away
  useEffect(() => {
    if (!a || scan !== '1' || scanned) return;
    setScanned(true);
    if (!a.can_manage) return;
    if (a.status === 'in_stock' || a.status === 'pending_receipt') setPick('handover');
    else if (a.status === 'assigned') setPick('transfer');
  }, [a?.asset_id, scan]);

  const post = async (path: string, body: any, ok: string) => {
    setBusy(true);
    try { const r = await api.post(`/assets/${asset_id}/${path}`, body); setA(r.data); notify('Done', ok); setAct(null); setNote(''); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed'); } finally { setBusy(false); }
  };
  const handOver = (p: Person) => {
    const mode = pick; setPick(null);
    if (mode === 'transfer') post('transfer', { to_employee_id: p.employee_id }, `${a?.tag} transferred to ${p.name} — they confirm receipt in My Assets.`);
    else post('assign', { to_employee_id: p.employee_id }, `${a?.tag} handed to ${p.name} — they confirm receipt in My Assets.`);
  };

  if (!a) return <SafeAreaView style={styles.container}><ActivityIndicator color={ASSET_TEAL} style={{ marginTop: 60 }} /></SafeAreaView>;
  const p = a.purchase || {};
  const canHand = a.can_manage && (a.status === 'in_stock' || a.status === 'pending_receipt');
  const canTransfer = a.can_manage && a.status === 'assigned';
  const canReturn = a.can_manage && ['assigned', 'pending_receipt', 'in_repair'].includes(a.status);
  const canRepair = a.can_manage && !['retired', 'lost'].includes(a.status);
  const canRetire = a.can_manage && !['retired', 'lost'].includes(a.status);

  return (
    <SafeAreaView style={styles.container} testID="asset-detail">
      <View style={styles.header}>
        <BackButton testID="asset-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle} testID="asset-detail-tag">{a.tag}</Text>
          <Text style={styles.headerSub}>{[a.type_label, a.brand, a.model].filter(Boolean).join(' · ')}</Text>
        </View>
        {a.can_manage && <TouchableOpacity onPress={() => router.push(`/it-assets/new?id=${a.asset_id}` as any)} style={styles.editBtn} testID="asset-edit-btn"><Ionicons name="create-outline" size={18} color={ASSET_TEAL} /></TouchableOpacity>}
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        <View style={[styles.hero, { borderColor: (STATUS_COLORS[a.status] || '#999') + '66' }]}>
          <Ionicons name={TYPE_ICONS[a.type] || 'cube-outline'} size={28} color={ASSET_TEAL} />
          <View style={{ flex: 1 }}>
            <Text style={[styles.status, { color: STATUS_COLORS[a.status] || Colors.textSecondary }]} testID="asset-detail-status">{a.status_label}</Text>
            {a.assigned_to && <Text style={styles.who}>With {a.assigned_to.name} · {a.assigned_to.department || ''}</Text>}
            {a.pending_handover && <Text style={styles.who}>Handed to {a.pending_handover.to.name} by {a.pending_handover.by.name} — awaiting confirmation</Text>}
            {!a.assigned_to && !a.pending_handover && <Text style={styles.who}>{a.location || a.branch || 'IT store'}</Text>}
          </View>
        </View>

        {a.can_confirm && (
          <TouchableOpacity style={[styles.bigBtn, { backgroundColor: '#16A34A' }]} onPress={() => post('confirm-receipt', { note: '' }, `${a.tag} is now registered to you.`)} disabled={busy} testID="asset-confirm-btn">
            <Ionicons name="checkmark-circle" size={20} color="#fff" /><Text style={styles.bigBtnTxt}>Confirm I received this</Text>
          </TouchableOpacity>
        )}

        {(a as any).damage_ticket && a.status === 'in_repair' && (
          <TouchableOpacity style={styles.damageBanner} onPress={() => router.push(`/tickets/${(a as any).damage_ticket.ticket_id}` as any)} testID="asset-damage-banner">
            <Ionicons name="warning" size={18} color="#B45309" />
            <View style={{ flex: 1 }}>
              <Text style={styles.damageT}>Damage reported — ticket {(a as any).damage_ticket.ticket_number}</Text>
              <Text style={styles.damageS} numberOfLines={2}>{(a as any).damage_ticket.description} · {ddmmyyyy((a as any).damage_ticket.at)} · IT is on it</Text>
            </View>
            <Ionicons name="chevron-forward" size={16} color="#B45309" />
          </TouchableOpacity>
        )}
        {(a as any).can_report_damage && (
          <TouchableOpacity style={[styles.bigBtn, { backgroundColor: '#B45309' }]} onPress={() => setDamage(true)} disabled={busy} testID="asset-report-damage-btn">
            <Ionicons name="warning-outline" size={20} color="#fff" /><Text style={styles.bigBtnTxt}>Report damage</Text>
          </TouchableOpacity>
        )}

        {a.can_manage && (
          <View style={styles.actions}>
            {canHand && <TouchableOpacity style={[styles.actBtn, { backgroundColor: ASSET_TEAL }]} onPress={() => setPick('handover')} disabled={busy} testID="asset-handover-btn"><Ionicons name="hand-right-outline" size={16} color="#fff" /><Text style={styles.actTxt}>{a.status === 'pending_receipt' ? 'Re-assign' : 'Hand over'}</Text></TouchableOpacity>}
            {canTransfer && <TouchableOpacity style={[styles.actBtn, { backgroundColor: '#0E7490' }]} onPress={() => setPick('transfer')} disabled={busy} testID="asset-transfer-btn"><Ionicons name="swap-horizontal-outline" size={16} color="#fff" /><Text style={styles.actTxt}>Transfer</Text></TouchableOpacity>}
            {canReturn && <TouchableOpacity style={[styles.actBtn, { backgroundColor: ACT_META.return.color }]} onPress={() => setAct('return')} disabled={busy} testID="asset-return-btn"><Ionicons name="arrow-undo-outline" size={16} color="#fff" /><Text style={styles.actTxt}>Return</Text></TouchableOpacity>}
            {canRepair && <TouchableOpacity style={[styles.actBtn, { backgroundColor: ACT_META.repair.color }]} onPress={() => setAct('repair')} disabled={busy} testID="asset-repair-btn"><Ionicons name="construct-outline" size={16} color="#fff" /><Text style={styles.actTxt}>{a.status === 'in_repair' ? 'Repair done' : 'Send to repair'}</Text></TouchableOpacity>}
            {canRetire && <TouchableOpacity style={[styles.actBtn, { backgroundColor: ACT_META.retire.color }]} onPress={() => setAct('retire')} disabled={busy} testID="asset-retire-btn"><Ionicons name="archive-outline" size={16} color="#fff" /><Text style={styles.actTxt}>Retire</Text></TouchableOpacity>}
          </View>
        )}

        <View style={styles.card} testID="asset-qr-card">
          <Text style={styles.cardTitle}>QR sticker</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
            {qrUrl ? <Image source={{ uri: qrUrl }} style={styles.qr} resizeMode="contain" testID="asset-qr-image" /> : <View style={[styles.qr, { alignItems: 'center', justifyContent: 'center' }]}><ActivityIndicator color={ASSET_TEAL} /></View>}
            <View style={{ flex: 1, gap: 8 }}>
              <Text style={styles.qrHint}>Scanning the sticker opens this page — {a.tag}. Print on a 62×29 mm roll label or on an A4 sheet (Avery L7159, 24 per page).</Text>
              {a.can_manage && (
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  <TouchableOpacity style={styles.qrBtn} onPress={() => openPdf(`/assets/labels.pdf?layout=roll&ids=${a.asset_id}`)} testID="asset-print-label-roll"><Ionicons name="print-outline" size={14} color={ASSET_TEAL} /><Text style={styles.qrBtnTxt}>Roll label</Text></TouchableOpacity>
                  <TouchableOpacity style={styles.qrBtn} onPress={() => openPdf(`/assets/labels.pdf?layout=a4&ids=${a.asset_id}`)} testID="asset-print-label-a4"><Ionicons name="document-outline" size={14} color={ASSET_TEAL} /><Text style={styles.qrBtnTxt}>A4 sheet</Text></TouchableOpacity>
                </View>
              )}
            </View>
          </View>
        </View>
        <AssetFilesCard assetId={a.asset_id} files={(a as any).files || []} canPhoto={!!(a as any).can_add_photo} canInvoice={!!(a as any).can_add_invoice} onChange={load} />
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Identity</Text>
          <Fact k="Type" v={a.type_label} /><Fact k="Brand" v={a.brand} /><Fact k="Model" v={a.model} /><Fact k="Serial no" v={a.serial} testID="asset-serial" /><Fact k="IMEI" v={a.imei} />
          <Fact k="SIM number" v={a.sim_number} /><Fact k="Phone number" v={a.phone_number} /><Fact k="Specs" v={a.specs} /><Fact k="Condition" v={a.condition} />
          <Fact k="Branch" v={a.branch} /><Fact k="Location" v={a.location} /><Fact k="Notes" v={a.notes} />
        </View>
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Value & warranty</Text>
          <Fact k="Purchased" v={p.date ? ddmmyyyy(p.date) : '—'} /><Fact k="Cost" v={fmtAED(p.cost)} testID="asset-cost" />
          <Fact k="Age" v={a.age_years != null ? `${a.age_years} yrs` : '—'} />
          <Fact k="Depreciation" v={a.depreciation_rate != null ? `${a.depreciation_rate} % / yr · ${a.depreciation_method === 'reducing_balance' ? 'reducing balance' : 'straight-line'}${a.depreciation_pct != null ? ' (asset override)' : ''}` : undefined} testID="asset-depreciation" />
          <Fact k="Book value today" v={fmtAED(a.book_value)} testID="asset-book-value" />
          <Fact k="Supplier" v={p.supplier} /><Fact k="Invoice" v={p.invoice_no} /><Fact k="PO / PR" v={[p.po_number, p.pr_number].filter(Boolean).join(' / ')} />
          <Fact k="Warranty until" v={p.warranty_until ? `${ddmmyyyy(p.warranty_until)} · ${a.warranty_status}${a.warranty_days_left != null && a.warranty_days_left >= 0 ? ` (${a.warranty_days_left} days left)` : ''}` : 'Not recorded'} />
        </View>
        <View style={styles.card} testID="asset-history">
          <Text style={styles.cardTitle}>History</Text>
          {(a.history || []).slice().reverse().map((h, i) => (
            <View key={i} style={styles.hist}>
              <Text style={styles.histAction}>{h.action.replace(/_/g, ' ')} <Text style={styles.histBy}>· {h.by?.name}</Text></Text>
              <Text style={styles.histMeta}>{ddmmyyyy(h.at)} {new Date(h.at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' })}{h.note ? ` — ${h.note}` : ''}</Text>
            </View>
          ))}
        </View>
      </ScrollView>

      <PeoplePicker visible={!!pick} onClose={() => setPick(null)} onPick={handOver} title={pick === 'transfer' ? `Transfer ${a.tag} to` : 'Hand over to'} />
      <DamageReportModal asset={a} visible={damage} onClose={() => setDamage(false)} onDone={(n) => { setDamage(false); notify('Reported to IT', `Ticket ${n} raised with your photo — ${a.tag} is now marked In repair.`); load(); }} />
      <Modal visible={!!act} transparent animationType="fade" onRequestClose={() => setAct(null)}>
        <View style={styles.overlay}>
          <View style={styles.modal} testID="asset-action-modal">
            <Text style={styles.modalTitle}>{act ? ACT_META[act].title : ''} · {a.tag}</Text>
            <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder={act ? ACT_META[act].hint : ''} placeholderTextColor={Colors.textDisabled} multiline testID="asset-action-note" />
            <View style={{ flexDirection: 'row', gap: 8, justifyContent: 'flex-end' }}>
              <TouchableOpacity style={styles.ghost} onPress={() => { setAct(null); setNote(''); }}><Text style={{ color: Colors.textSecondary, fontWeight: '700' }}>Back</Text></TouchableOpacity>
              <TouchableOpacity style={[styles.confirm, { backgroundColor: act ? ACT_META[act].color : ASSET_TEAL, opacity: act && ACT_META[act].needNote && !note.trim() ? 0.5 : 1 }]} disabled={busy || (!!act && ACT_META[act].needNote && !note.trim())}
                onPress={() => act && post(act, { note }, `${a.tag} ${act === 'return' ? 'returned to stock' : act === 'retire' ? 'retired' : a.status === 'in_repair' ? 'back from repair' : 'sent for repair'}.`)} testID="asset-action-confirm">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={{ color: '#fff', fontWeight: '800' }}>Confirm</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  editBtn: { padding: 8, borderRadius: 999, backgroundColor: ASSET_TEAL + '15' },
  hero: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, borderWidth: 1 },
  status: { fontSize: 15, fontWeight: '800' },
  who: { fontSize: 12.5, color: Colors.textSecondary, marginTop: 2 },
  bigBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 12, paddingVertical: 14 },
  bigBtnTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  actBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10 },
  actTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border, gap: 6 },
  cardTitle: { fontSize: 13, fontWeight: '800', color: ASSET_TEAL, marginBottom: 4, textTransform: 'uppercase', letterSpacing: 0.5 },
  fact: { flexDirection: 'row', gap: 10 },
  factK: { width: 110, fontSize: 12.5, color: Colors.textSecondary },
  factV: { flex: 1, fontSize: 13, color: Colors.textPrimary, fontWeight: '600' },
  qr: { width: 96, height: 96, borderRadius: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  qrHint: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16 },
  qrBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, borderWidth: 1, borderColor: ASSET_TEAL + '66', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 },
  qrBtnTxt: { color: ASSET_TEAL, fontWeight: '700', fontSize: 12 },
  damageBanner: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12 },
  damageT: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  damageS: { fontSize: 11.5, color: '#B45309', marginTop: 2 },
  hist: { paddingVertical: 6, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: Colors.border },
  histAction: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, textTransform: 'capitalize' },
  histBy: { fontSize: 12, fontWeight: '500', color: Colors.textSecondary, textTransform: 'none' },
  histMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 20 },
  modal: { backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 18, gap: 12 },
  modalTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 70, fontSize: 14, color: Colors.textPrimary, textAlignVertical: 'top' },
  ghost: { paddingHorizontal: 14, paddingVertical: 10 },
  confirm: { paddingHorizontal: 18, paddingVertical: 10, borderRadius: 10 },
});
