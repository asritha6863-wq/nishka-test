/** pt.348 — Stock Turn (app) drill-down: product-type rows under a category, karat rows under a type,
 *  each with its turn pill and a "Target 1.10× · −85% trailing" note. pt.349 — goal admins tap the
 *  target (or the pencil) to set / clear a type or karat target, optionally for every store. */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, Modal, TextInput, Switch, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';

const HEALTH: Record<string, { bg: string; fg: string }> = {
  green: { bg: '#DCFCE7', fg: '#15803D' },
  amber: { bg: '#FEF9C3', fg: '#A16207' },
  red: { bg: '#FEE2E2', fg: '#B91C1C' },
};

export function TargetNote({ row, annF, annSfx, testID, small }: { row: any; annF: number; annSfx: string; testID: string; small?: boolean }) {
  if (row.target === null || row.target === undefined) return null;
  const noTurn = row.turn === null || row.turn === undefined;
  const gap = row.gap_pct === null || row.gap_pct === undefined ? null : Number(row.gap_pct);
  const trailing = !noTurn && gap !== null && gap < 0;
  const color = noTurn ? '#94A3B8' : trailing ? '#B91C1C' : '#15803D';
  const tgt = Number(row.target * annF).toFixed(2) + annSfx;
  const gapTxt = noTurn ? ' · no turn yet' : gap === null ? '' : ` · ${gap > 0 ? '+' : gap < 0 ? '−' : ''}${Math.abs(gap)}%${trailing ? ' trailing' : ' ✓'}`;
  return (
    <Text style={[s.note, small && { fontSize: 9 }, { color }]} numberOfLines={1} testID={testID}>
      ◎ Target {tgt}{gapTxt}
    </Text>
  );
}

function TurnPill({ row, annF, annSfx, testID, small }: { row: any; annF: number; annSfx: string; testID: string; small?: boolean }) {
  if (row.turn === null || row.turn === undefined) return <Text style={[s.dash, small && { fontSize: 11 }]} testID={testID}>—</Text>;
  const hc = HEALTH[row.health] || { bg: '#F1F5F9', fg: '#4338CA' };
  return (
    <Text style={[s.pill, small && s.pillSmall, { backgroundColor: hc.bg, color: hc.fg }]} testID={testID}>
      {Number(row.turn * annF).toFixed(2)}{annSfx}
    </Text>
  );
}

export type EditTarget = { branch: string; code: string; category: string; type: string; typeLabel: string; karat?: string; current: number | null };

/** pt.349 — set / clear one type or karat target (PUT …/settings/targets/cell). */
export function TargetEditModal({ edit, eid, onClose, onSaved }: { edit: EditTarget | null; eid: string; onClose: () => void; onSaved: () => void }) {
  const [val, setVal] = useState('');
  const [allStores, setAllStores] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  React.useEffect(() => { setVal(edit && edit.current != null ? String(edit.current) : ''); setAllStores(false); setErr(''); }, [edit]);
  if (!edit) return null;
  const save = async (clear = false) => {
    const num = clear ? null : parseFloat(val);
    if (!clear && (isNaN(num as number) || (num as number) <= 0)) { setErr('Enter a turn target above 0 (e.g. 1.5).'); return; }
    setBusy(true); setErr('');
    try {
      await api.put('/sales-dashboard/stock-turn/settings/targets/cell', { branch: edit.branch, code: edit.code, type: edit.type || null, karat: edit.karat || null, value: num, all_stores: allStores }, { params: { employee_id: eid } });
      onSaved(); onClose();
    } catch (e: any) { setErr(e?.response?.data?.detail || e?.message || 'Could not save'); }
    finally { setBusy(false); }
  };
  const where = edit.type ? `${edit.branch} › ${edit.category} › ${edit.typeLabel}${edit.karat ? ' · ' + edit.karat : ''}` : `${edit.branch} › ${edit.category}`;
  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <View style={s.overlay}>
        <View style={s.sheet} testID="st-target-edit-modal">
          <Text style={s.sheetTitle}>{edit.karat ? 'Karat target' : edit.type ? 'Type target' : 'Store × category target'}</Text>
          <Text style={s.sheetSub} testID="st-target-edit-where">{where}</Text>
          <TextInput
            value={val} onChangeText={setVal} keyboardType="decimal-pad" placeholder={edit.current != null ? String(edit.current) : 'e.g. 1.5'} placeholderTextColor="#94A3B8"
            style={s.input} autoFocus testID="st-target-edit-input"
          />
          <Text style={s.hint}>{edit.type ? 'Turn target (× per period). A karat with no target falls back to the type target, then the category target.' : 'Turn target (× per period) for this store and category — colours the category row and is the fallback for its types and karats. No target = the global goal colours apply.'}</Text>
          <View style={s.switchRow}>
            <Switch value={allStores} onValueChange={setAllStores} testID="st-target-edit-all" trackColor={{ true: '#A78BFA', false: '#CBD5E1' }} thumbColor={Platform.OS === 'android' ? (allStores ? '#7C3AED' : '#fff') : undefined} />
            <Text style={s.switchTxt}>Apply to every store ({edit.category}{edit.type ? ' › ' + edit.typeLabel : ''}{edit.karat ? ' · ' + edit.karat : ''})</Text>
          </View>
          {err ? <Text style={s.err} testID="st-target-edit-err">{err}</Text> : null}
          <View style={s.btnRow}>
            <TouchableOpacity style={[s.btn, s.btnGhost]} onPress={onClose} disabled={busy} testID="st-target-edit-cancel"><Text style={[s.btnTxt, { color: '#64748B' }]}>Cancel</Text></TouchableOpacity>
            {edit.current != null ? (
              <TouchableOpacity style={[s.btn, s.btnClear]} onPress={() => save(true)} disabled={busy} testID="st-target-edit-clear"><Text style={[s.btnTxt, { color: '#B91C1C' }]}>Clear</Text></TouchableOpacity>
            ) : null}
            <TouchableOpacity style={[s.btn, s.btnSave]} onPress={() => save(false)} disabled={busy} testID="st-target-edit-save">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={[s.btnTxt, { color: '#fff' }]}>Save</Text>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

export function StvTypeRows({ branch, cat, annF, annSfx, fmt, canEdit, eid, onSaved }: { branch: string; cat: any; annF: number; annSfx: string; fmt: (n: number) => string; canEdit?: boolean; eid?: string; onSaved?: () => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [edit, setEdit] = useState<EditTarget | null>(null);
  const types = cat.types || [];
  if (!types.length) return <Text style={s.emptyTxt}>No product-type split for this line.</Text>;
  const pencil = (onPress: () => void, testID: string) => canEdit ? (
    <TouchableOpacity onPress={onPress} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID={testID} style={{ marginLeft: 4 }}>
      <Ionicons name="pencil" size={11} color="#7C3AED" />
    </TouchableOpacity>
  ) : null;
  return (
    <View testID={`st-value-types-${branch}-${cat.code}`}>
      {types.map((t: any) => {
        const empty = !t.has_stock && !t.has_sales;
        const karats = t.karats || [];
        const isOpen = !!open[t.type];
        const editType = () => setEdit({ branch, code: cat.code, category: cat.category, type: t.type, typeLabel: t.label, current: t.target ?? null });
        return (
          <View key={t.type}>
            <TouchableOpacity
              style={[s.row, empty && { opacity: 0.6 }]}
              onPress={() => karats.length && setOpen((o) => ({ ...o, [t.type]: !o[t.type] }))}
              activeOpacity={0.7}
              testID={`st-value-type-row-${branch}-${cat.code}-${t.type}`}
            >
              <View style={{ flex: 2, flexDirection: 'row', alignItems: 'flex-start' }}>
                <Ionicons name={karats.length ? (isOpen ? 'chevron-down' : 'chevron-forward') : 'remove-outline'} size={12} color="#A78BFA" style={{ marginTop: 2, marginRight: 4 }} />
                <View style={{ flex: 1 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <Text style={[s.label, empty && { color: '#94A3B8' }]} numberOfLines={1}>
                      {t.label}{!t.has_stock ? <Text style={s.noStock}>  no stock</Text> : null}
                    </Text>
                    {pencil(editType, `st-value-type-edit-${branch}-${cat.code}-${t.type}`)}
                  </View>
                  <TargetNote row={t} annF={annF} annSfx={annSfx} testID={`st-value-type-target-${branch}-${cat.code}-${t.type}`} />
                </View>
              </View>
              <Text style={[s.num, { flex: 1.3 }]} numberOfLines={1}>{t.has_sales ? fmt(t.sale_metric) : '—'}</Text>
              <Text style={[s.num, { flex: 1.3 }]} numberOfLines={1}>{t.has_stock ? fmt(t.avg_stock) : '—'}</Text>
              <View style={{ flex: 1.2, alignItems: 'flex-end' }}>
                <TurnPill row={t} annF={annF} annSfx={annSfx} testID={`st-value-type-turn-${branch}-${cat.code}-${t.type}`} small />
              </View>
            </TouchableOpacity>
            {isOpen && karats.map((k: any) => {
              const kEmpty = !k.has_stock && !k.has_sales;
              const editKarat = () => setEdit({ branch, code: cat.code, category: cat.category, type: t.type, typeLabel: t.label, karat: k.karat, current: k.target ?? null });
              return (
                <View key={k.karat} style={[s.row, s.karatRow, kEmpty && { opacity: 0.6 }]} testID={`st-value-karat-row-${branch}-${cat.code}-${t.type}-${k.karat}`}>
                  <View style={{ flex: 2 }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <Text style={[s.karatLabel, kEmpty && { color: '#94A3B8' }]} numberOfLines={1}>
                        ◆ {k.karat}{!k.has_stock ? <Text style={s.noStock}>  no stock</Text> : null}
                      </Text>
                      {pencil(editKarat, `st-value-karat-edit-${branch}-${cat.code}-${t.type}-${k.karat}`)}
                    </View>
                    <TargetNote row={k} annF={annF} annSfx={annSfx} testID={`st-value-karat-target-${branch}-${cat.code}-${t.type}-${k.karat}`} small />
                  </View>
                  <Text style={[s.num, s.numSmall, { flex: 1.3 }]} numberOfLines={1}>{k.has_sales ? fmt(k.sale_metric) : '—'}</Text>
                  <Text style={[s.num, s.numSmall, { flex: 1.3 }]} numberOfLines={1}>{k.has_stock ? fmt(k.avg_stock) : '—'}</Text>
                  <View style={{ flex: 1.2, alignItems: 'flex-end' }}>
                    <TurnPill row={k} annF={annF} annSfx={annSfx} testID={`st-value-karat-turn-${branch}-${cat.code}-${t.type}-${k.karat}`} small />
                  </View>
                </View>
              );
            })}
          </View>
        );
      })}
      {canEdit && eid ? <TargetEditModal edit={edit} eid={eid} onClose={() => setEdit(null)} onSaved={() => onSaved && onSaved()} /> : null}
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, paddingLeft: 18, paddingRight: 12, borderTopWidth: 1, borderTopColor: '#F1F5F9', backgroundColor: '#FBFAFF' },
  karatRow: { paddingLeft: 40, backgroundColor: '#FCFCFF' },
  label: { fontSize: 12, fontWeight: '600', color: '#475569' },
  karatLabel: { fontSize: 11, fontWeight: '700', color: '#64748B' },
  noStock: { fontSize: 9, fontWeight: '700', color: '#B45309' },
  note: { fontSize: 10, fontWeight: '800', marginTop: 1 },
  num: { fontSize: 12, color: '#475569', textAlign: 'right' },
  numSmall: { fontSize: 11, color: '#64748B' },
  dash: { fontSize: 12, color: '#9CA3AF', fontWeight: '700' },
  pill: { fontSize: 12, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, overflow: 'hidden' },
  pillSmall: { fontSize: 11, paddingHorizontal: 7 },
  emptyTxt: { fontSize: 11, color: '#94A3B8', paddingVertical: 6, paddingLeft: 18 },
  overlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  sheet: { width: '100%', maxWidth: 420, backgroundColor: '#fff', borderRadius: 16, padding: 18 },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: '#1A1A2E' },
  sheetSub: { fontSize: 12, color: '#7C3AED', fontWeight: '700', marginTop: 2, marginBottom: 12 },
  input: { borderWidth: 1, borderColor: '#DDD6FE', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 18, fontWeight: '800', color: '#1A1A2E', backgroundColor: '#FAF5FF' },
  hint: { fontSize: 11, color: '#64748B', marginTop: 6, lineHeight: 15 },
  switchRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 12 },
  switchTxt: { flex: 1, fontSize: 12, color: '#334155', fontWeight: '600' },
  err: { color: '#B91C1C', fontSize: 12, marginTop: 8, fontWeight: '700' },
  btnRow: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8, marginTop: 16 },
  btn: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: 10, minWidth: 72, alignItems: 'center' },
  btnGhost: { backgroundColor: '#F1F5F9' },
  btnClear: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA' },
  btnSave: { backgroundColor: '#7C3AED' },
  btnTxt: { fontSize: 13, fontWeight: '800' },
});
