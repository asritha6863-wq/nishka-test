import React, { useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Animated, PanResponder, Switch } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

// pt.421 — bulk weekly-off board: drag a name into Mon–Thu (or tap a name, then tap a column). Locked names only move for HR.
export type BoardStaff = { employee_id: string; name: string; designation?: string; weekly_off?: string | null; weekly_off_set_by?: string | null };
type Rect = { x: number; y: number; w: number; h: number };
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const shortName = (n: string) => { const p = n.replace(/\(TEST\)/i, '').trim().split(/\s+/); return p.length > 1 ? `${p[0]} ${p[1][0]}.` : p[0]; };

function Chip({ s, col, locked, staged, selected, canDrag, onTap, onDrop, onHover, measure }: { s: BoardStaff; col: string; locked: boolean; staged: boolean; selected: boolean; canDrag: boolean; onTap: () => void; onDrop: (dow: string | null) => void; onHover: (col: string | null) => void; measure: () => Promise<Record<string, Rect>> }) {
  const pan = useRef(new Animated.ValueXY()).current;
  const [drag, setDrag] = useState(false);
  const rects = useRef<Record<string, Rect>>({});
  const hover = useRef<string | null>(null);
  const latest = useRef({ col, canDrag, onDrop, onTap, onHover, measure }); latest.current = { col, canDrag, onDrop, onTap, onHover, measure }; // responder is created once → read live props
  const hitAt = (x: number, y: number) => (Object.entries(rects.current).find(([, r]) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h) || [null])[0];
  const responder = useRef(PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onPanResponderGrant: () => { latest.current.measure().then((r) => { rects.current = r; }); },
    onPanResponderMove: (_e, g) => {
      if (!latest.current.canDrag) return;
      if (Math.abs(g.dx) > 4 || Math.abs(g.dy) > 4) setDrag(true);
      pan.setValue({ x: g.dx, y: g.dy });
      const h = hitAt(g.moveX, g.moveY); // pt.423 — live strip preview while hovering a column
      if (h !== hover.current) { hover.current = h; latest.current.onHover(h); }
    },
    onPanResponderRelease: (_e, g) => {
      const moved = Math.abs(g.dx) > 6 || Math.abs(g.dy) > 6;
      pan.setValue({ x: 0, y: 0 }); setDrag(false); hover.current = null; latest.current.onHover(null);
      if (!moved) { latest.current.onTap(); return; }
      const hit = hitAt(g.moveX, g.moveY);
      if (hit && hit !== latest.current.col) latest.current.onDrop(hit === 'pool' ? null : hit); // locked / view-only → the parent shows why
    },
    onPanResponderTerminate: () => { pan.setValue({ x: 0, y: 0 }); setDrag(false); hover.current = null; latest.current.onHover(null); },
  })).current;
  return (
    <Animated.View {...responder.panHandlers} style={[styles.chip, locked && styles.chipLocked, staged && styles.chipStaged, selected && styles.chipSelected, drag && styles.chipDrag, { transform: pan.getTranslateTransform() }]} testID={`dr-board-chip-${s.employee_id}`}>
      <Text style={styles.chipText} numberOfLines={1}>{shortName(s.name)}</Text>
      {locked && <Ionicons name="lock-closed" size={10} color="#94A3B8" />}
    </Animated.View>
  );
}

export function WeeklyOffBoard({ staff, days, canSet, canChange, staged, instant, onInstant, onAssign, onSaveStaged, busy, minHeadcount = 0, thinShare = 0.6 }: { staff: BoardStaff[]; days: string[]; canSet: boolean; canChange: boolean; staged: Record<string, string>; instant: boolean; onInstant: (v: boolean) => void; onAssign: (s: BoardStaff, dow: string | null) => void; onSaveStaged: () => void; busy: boolean; minHeadcount?: number; thinShare?: number }) {
  const [selected, setSelected] = useState<string | null>(null);
  const selectedAt = useRef(0);
  const colRefs = useRef<Record<string, any>>({});
  const measure = () => new Promise<Record<string, Rect>>((resolve) => {
    const out: Record<string, Rect> = {}; const keys = ['pool', ...days]; let left = keys.length;
    keys.forEach((k) => { const v = colRefs.current[k]; if (!v) { if (--left === 0) resolve(out); return; } v.measureInWindow((x: number, y: number, w: number, h: number) => { out[k] = { x, y, w, h }; if (--left === 0) resolve(out); }); });
  });
  const colOf = (s: BoardStaff) => staged[s.employee_id] || s.weekly_off || 'pool';
  const pick = (s: BoardStaff) => { selectedAt.current = Date.now(); setSelected((cur) => (cur === s.employee_id ? null : s.employee_id)); };
  const dropSelected = (dow: string | null) => { if (Date.now() - selectedAt.current < 150) return; /* the chip tap's click also bubbles to its column */ const s = staff.find((x) => x.employee_id === selected); setSelected(null); if (s && colOf(s) !== (dow || 'pool')) onAssign(s, dow); };
  const stagedCount = Object.keys(staged).length;
  const [preview, setPreview] = useState<{ eid: string; col: string } | null>(null); // dragged chip hovering a column
  const colsNow = staff.map(colOf);
  const colsPreview = preview ? staff.map((s) => (s.employee_id === preview.eid ? preview.col : colOf(s))) : colsNow;
  const strip = computeWeekStrip(colsPreview, minHeadcount, thinShare);
  const stripNow = preview ? computeWeekStrip(colsNow, minHeadcount, thinShare) : strip;
  const previewName = preview ? staff.find((s) => s.employee_id === preview.eid) : undefined;
  const projected = (dow: string) => { const sel = staff.find((x) => x.employee_id === selected); if (!sel || colOf(sel) === dow) return null; return computeWeekStrip(staff.map((s) => (s.employee_id === sel.employee_id ? dow : colOf(s))), minHeadcount, thinShare).days[dow]; };
  const chip = (s: BoardStaff) => {
    const locked = !!s.weekly_off && !canChange;
    return <Chip key={s.employee_id} s={s} col={colOf(s)} locked={locked} staged={!!staged[s.employee_id]} selected={selected === s.employee_id} canDrag={!busy && (s.weekly_off ? canChange : canSet)} onTap={() => pick(s)} onDrop={(dow) => onAssign(s, dow)} onHover={(c) => setPreview(c && c !== colOf(s) ? { eid: s.employee_id, col: c } : null)} measure={measure} />;
  };
  return (
    <View testID="dr-board">
      <View style={styles.toolbar}>
        <Text style={styles.hint}>{selected ? 'Now tap a day column to place them' : 'Drag a name into a day — or tap a name, then tap the day.'}</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}><Text style={styles.small}>Save each drop</Text><Switch value={instant} onValueChange={onInstant} testID="dr-board-instant" /></View>
      </View>
      {!instant && stagedCount > 0 && <TouchableOpacity disabled={busy} onPress={onSaveStaged} style={[styles.saveBtn, busy && { opacity: 0.5 }]} testID="dr-board-save"><Text style={styles.saveText}>{busy ? 'Saving…' : `Save ${stagedCount} weekly off${stagedCount === 1 ? '' : 's'}`}</Text></TouchableOpacity>}
      <TouchableOpacity activeOpacity={0.9} onPress={() => selected && dropSelected(null)} testID="dr-board-pool">
        <View ref={(v) => { colRefs.current.pool = v; }} style={[styles.pool, selected && styles.colTarget]}>
          <Text style={styles.colTitle}>Not set · {staff.filter((s) => colOf(s) === 'pool').length}</Text>
          <View style={styles.wrap}>{staff.filter((s) => colOf(s) === 'pool').map(chip)}{staff.every((s) => colOf(s) !== 'pool') && <Text style={styles.small}>Everyone has a weekly off.</Text>}</View>
        </View>
      </TouchableOpacity>
      <View style={styles.cols}>
        {days.map((d) => (
          <TouchableOpacity key={d} activeOpacity={0.9} style={{ flex: 1 }} onPress={() => selected && dropSelected(d)} testID={`dr-board-col-${d}`}>
            <View ref={(v) => { colRefs.current[d] = v; }} style={[styles.col, selected && styles.colTarget, strip.days[d]?.thin && styles.colThin, preview?.col === d && styles.colHover]} testID={preview?.col === d ? `dr-board-col-${d}-hover` : undefined}>
              <Text style={[styles.colTitle, strip.days[d]?.thin && { color: '#B45309' }]}>{cap(d)} · {staff.filter((s) => colOf(s) === d).length}{(() => { const pj = selected ? projected(d) : null; return pj ? <Text style={{ color: pj.thin ? '#B45309' : '#64748B', fontWeight: '700' }} testID={`dr-board-col-${d}-projected`}> → {pj.on} on floor{pj.thin ? ' · thin' : ''}</Text> : null; })()}</Text>
              {staff.filter((s) => colOf(s) === d).map(chip)}
            </View>
          </TouchableOpacity>
        ))}
      </View>
      <WeekStrip strip={strip} total={staff.length} preview={preview && previewName ? { name: shortName(previewName.name), col: preview.col, before: stripNow } : null} />
    </View>
  );
}

// pt.422 — tiny 7-day strip: who is left on the floor each weekday once the weekly offs are placed (thin = under the store minimum or under 60 % of the fullest day)
export const WEEK = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
export function computeWeekStrip(cols: string[], minHeadcount = 0, thinShare = 0.6) {
  const total = cols.length;
  const off: Record<string, number> = {};
  cols.forEach((c) => { if (c !== 'pool') off[c] = (off[c] || 0) + 1; });
  const avail = Object.fromEntries(WEEK.map((d) => [d, total - (off[d] || 0)]));
  const max = Math.max(0, ...Object.values(avail));
  const days: Record<string, { on: number; off: number; thin: boolean; why: string }> = {};
  WEEK.forEach((d) => {
    const on = avail[d];
    const underMin = minHeadcount > 0 && on < minHeadcount;
    const underShare = max > 0 && on < Math.ceil(max * thinShare) && on < max;
    days[d] = { on, off: off[d] || 0, thin: total > 0 && (underMin || underShare), why: underMin ? `under the store minimum of ${minHeadcount}` : underShare ? `under ${Math.round(thinShare * 100)}% of the fullest day (${max})` : '' };
  });
  const thin = WEEK.filter((d) => days[d].thin);
  return { days, max, thin, total };
}

function WeekStrip({ strip, total, preview }: { strip: ReturnType<typeof computeWeekStrip>; total: number; preview?: { name: string; col: string; before: ReturnType<typeof computeWeekStrip> } | null }) {
  if (!total) return null;
  const first = strip.thin[0];
  const newlyThin = preview ? strip.thin.filter((d) => !preview.before.thin.includes(d)) : [];
  return (
    <View style={[styles.strip, preview && styles.stripPreview]} testID="dr-board-strip">
      {preview && <Text style={[styles.stripPreviewLbl, newlyThin.length ? { color: '#B45309' } : null]} testID="dr-board-strip-preview">If {preview.name} goes to {preview.col === 'pool' ? 'Not set' : cap(preview.col)}{newlyThin.length ? ` → ${newlyThin.map(cap).join(', ')} turns thin` : strip.thin.length ? '' : ' → still no thin day'}</Text>}
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: 4, height: 44 }}>
        {WEEK.map((d) => {
          const x = strip.days[d]; const h = strip.max ? Math.max(4, Math.round((x.on / strip.max) * 36)) : 4;
          return (
            <View key={d} style={{ flex: 1, alignItems: 'center' }} testID={`dr-board-strip-${d}`}>
              <Text style={[styles.stripNum, x.thin && { color: '#B45309' }]}>{x.on}</Text>
              <View style={[styles.stripBar, { height: h, backgroundColor: x.thin ? '#F59E0B' : x.off ? '#64748B' : '#CBD5E1' }]} />
            </View>
          );
        })}
      </View>
      <View style={{ flexDirection: 'row', gap: 4, marginTop: 2 }}>{WEEK.map((d) => <Text key={d} style={[styles.stripLbl, strip.days[d].thin && { color: '#B45309', fontWeight: '800' }]}>{cap(d)}</Text>)}</View>
      <Text style={styles.stripSum} testID="dr-board-strip-summary">{first ? `${cap(first)}${strip.thin.length > 1 ? ` +${strip.thin.length - 1}` : ''} thin: ${strip.days[first].on} of ${total} on the floor — ${strip.days[first].why}` : `On the floor each day: ${strip.max === Math.min(...WEEK.map((d) => strip.days[d].on)) ? strip.max : `${Math.min(...WEEK.map((d) => strip.days[d].on))}–${strip.max}`} of ${total} · no thin day`}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  toolbar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 8 },
  hint: { flex: 1, fontSize: 12, color: '#475569', lineHeight: 16 },
  small: { fontSize: 11, color: '#64748B' },
  saveBtn: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 11, alignItems: 'center', marginBottom: 10 },
  saveText: { color: '#fff', fontWeight: '800', fontSize: 13.5 },
  pool: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 10, marginBottom: 10, minHeight: 70 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  cols: { flexDirection: 'row', gap: 6 },
  col: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 6, minHeight: 220, gap: 6 },
  colTarget: { borderColor: Colors.primary, borderStyle: 'dashed', borderWidth: 1.5 },
  colThin: { backgroundColor: '#FFFBEB', borderColor: '#F59E0B' },
  colHover: { borderColor: Colors.primary, borderWidth: 2, backgroundColor: '#F5F3FF' },
  stripPreview: { borderColor: Colors.primary, borderStyle: 'dashed' },
  stripPreviewLbl: { fontSize: 11, fontWeight: '800', color: Colors.primary, marginBottom: 6 },
  strip: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 10, marginTop: 10 },
  stripNum: { fontSize: 10, fontWeight: '800', color: '#475569', marginBottom: 2 },
  stripBar: { width: '70%', borderRadius: 3 },
  stripLbl: { flex: 1, textAlign: 'center', fontSize: 9.5, color: '#94A3B8', fontWeight: '700' },
  stripSum: { fontSize: 11, color: '#475569', marginTop: 6, lineHeight: 15 },
  colTitle: { fontSize: 11, fontWeight: '800', color: '#64748B', textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 6, borderWidth: 1, borderColor: '#E2E8F0', maxWidth: '100%' },
  chipLocked: { backgroundColor: '#F8FAFC' },
  chipStaged: { borderStyle: 'dashed', borderColor: Colors.primary, backgroundColor: '#F5F3FF' },
  chipSelected: { borderColor: Colors.primary, backgroundColor: '#EDE9FE', borderWidth: 1.5 },
  chipDrag: { zIndex: 50, elevation: 6, shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 6, opacity: 0.9 },
  chipText: { fontSize: 11.5, fontWeight: '700', color: '#1E293B', flexShrink: 1 },
});
