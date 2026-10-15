/** pt.370 — Early taxi bills: on an approved local trip the traveler snaps bills right away (before the claim opens on the travel date);
 *  each bill is read (OCR) and becomes a pre-filled claim line with the receipt already attached. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { st, notify, confirmAsk, openFile, postFile, snapPhoto, Amt, Pill, ddmmyyyy, TRAVEL_BLUE } from './shared';

export function BillsCard({ d, reload }: { d: any; reload: () => void }) {
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const show = d?.travel_mode === 'ground' && ['approved', 'paid'].includes(d?.status);
  const load = useCallback(async () => { if (!show) return; try { const r = await api.get(`/travel/requests/${d.trip_id}/bills`); setData(r.data); } catch { /* keep */ } }, [d.trip_id, d.status, show]);
  useEffect(() => { load(); }, [load, d.updated_at]);
  if (!show || !data) return null;
  const bills: any[] = data.bills || [];
  if (!bills.length && !data.can_add) return null;
  const upload = async (uri: string, name: string, type: string) => {
    setBusy(true);
    try { await postFile(`/travel/requests/${d.trip_id}/bills`, uri, name, type); await load(); reload(); }
    catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not attach the bill'); }
    finally { setBusy(false); }
  };
  const snap = async () => { try { const p = await snapPhoto(); if (p) await upload(p.uri, p.name, p.type); } catch { notify('Camera', 'Could not open the camera.'); } };
  const pick = async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: ['image/*', 'application/pdf'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    await upload(a.uri, a.name || 'bill', a.mimeType || 'application/octet-stream');
  };
  const remove = async (f: any) => {
    if (!(await confirmAsk(`Remove ${f.name}?`))) return;
    try { await api.delete(`/travel/requests/${d.trip_id}/bills/${f.file_id}`); await load(); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not remove'); }
  };
  return (
    <View style={st.card} testID="bills-card">
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><Text style={[st.section, { flex: 1 }]}>Taxi bills{bills.length ? ` · ${bills.length}` : ''}</Text>{busy && <ActivityIndicator size="small" color={TRAVEL_BLUE} />}</View>
      {bills.map((f) => {
        const o = f.ocr || {};
        return (
          <View key={f.file_id} style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderBottomWidth: 0.5, borderBottomColor: Colors.border }} testID={`bill-${f.file_id}`}>
            <TouchableOpacity onPress={() => openFile(f.file_id)} style={{ width: 36, height: 36, borderRadius: 8, backgroundColor: '#EEF2FF', alignItems: 'center', justifyContent: 'center' }} testID={`bill-${f.file_id}-open`}>
              <Ionicons name="receipt-outline" size={18} color={TRAVEL_BLUE} />
            </TouchableOpacity>
            <View style={{ flex: 1, gap: 1 }}>
              <Text style={{ fontSize: 12.5, color: Colors.textPrimary, fontWeight: '700' }} numberOfLines={1}>{o.merchant || f.name}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' }}>
                {o.ok ? <Amt v={o.amount} cur={o.currency || d.currency} size={12} bold={false} /> : <Text style={st.hint}>{o.note || 'Not read yet'}</Text>}
                {!!o.date && <Text style={st.hint}>· {ddmmyyyy(o.date)}</Text>}
                {o.ok && <Text style={st.hint}>· read from the bill</Text>}
              </View>
            </View>
            {f.used ? <Pill text="in claim" color="#16A34A" testID={`bill-${f.file_id}-used`} /> : data.can_add && (
              <TouchableOpacity onPress={() => remove(f)} testID={`bill-${f.file_id}-remove`}><Ionicons name="trash-outline" size={16} color="#DC2626" /></TouchableOpacity>
            )}
          </View>
        );
      })}
      {data.can_add && (
        <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
          <TouchableOpacity style={[st.btn, { flex: 1, paddingVertical: 9 }]} onPress={snap} disabled={busy} testID="bill-snap"><Ionicons name="camera-outline" size={16} color="#fff" /><Text style={st.btnTxt}>Snap a bill</Text></TouchableOpacity>
          <TouchableOpacity style={[st.btnGhost, { paddingVertical: 8 }]} onPress={pick} disabled={busy} testID="bill-upload"><Ionicons name="attach-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Upload</Text></TouchableOpacity>
        </View>
      )}
      <Text style={st.hint} testID="bills-hint">
        {data.claim_opens ? `${data.claim_opens}. Bills you attach now are read automatically and become pre-filled lines in that claim.` : data.unused ? `${data.unused} bill(s) ready — they appear as pre-filled lines when you file the claim. We'll remind you each evening until it is filed${data.nudge?.count ? ` (reminded ${data.nudge.count}×)` : ''}.` : 'Attach taxi bills as you go; they become claim lines with the receipt attached.'}
      </Text>
    </View>
  );
}
