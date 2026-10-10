/** pt.345/346 — draw a signature with finger / stylus / mouse (web pointer events + native PanResponder; PNG rendered server-side).
 *  Pen pressure drives the stroke width on a stylus; mouse / finger get speed-based thickness (faster = thinner), like a real pen. */
import React, { useMemo, useRef, useState } from 'react';
import { Modal, View, Text, StyleSheet, TouchableOpacity, PanResponder, ActivityIndicator, LayoutChangeEvent, useWindowDimensions, Platform } from 'react-native';
import Svg, { Path, Line } from 'react-native-svg';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

export type Pt = { x: number; y: number; w: number };
type Live = Pt & { t: number };

const PEN = { base: 3.2, min: 1.3, max: 5.4 };
const k1 = (v: number) => Math.round(v * 10) / 10;
export const penWidth = (prev: Live | null, now: { x: number; y: number; t: number }, pointerType?: string, pressure?: number): number => {
  let w: number;
  if (pointerType === 'pen' && pressure && pressure > 0) w = PEN.base * (0.4 + 1.4 * pressure);
  else if (!prev) w = PEN.base;
  else { const v = Math.hypot(now.x - prev.x, now.y - prev.y) / Math.max(1, now.t - prev.t); w = PEN.base * (1.35 - Math.min(v, 2) * 0.45); }
  w = Math.max(PEN.min, Math.min(PEN.max, w));
  if (prev) w = prev.w + (w - prev.w) * 0.3;
  return k1(w);
};
/** consecutive points with (almost) the same width share one <Path>; the joint point is repeated so runs connect */
export const toRuns = (s: Pt[]): { d: string; w: number }[] => {
  const out: { pts: Pt[]; w: number }[] = [];
  s.forEach((p, i) => {
    const w = Math.round((p.w || PEN.base) * 2) / 2;
    const cur = out[out.length - 1];
    if (!cur || cur.w !== w) out.push({ w, pts: i ? [s[i - 1], p] : [p] });
    else cur.pts.push(p);
  });
  return out.map((r) => ({ w: r.w, d: r.pts.length === 1 ? `M${r.pts[0].x} ${r.pts[0].y} L${r.pts[0].x + 0.1} ${r.pts[0].y}` : r.pts.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join(' ') }));
};

function Ink({ stroke, prefix }: { stroke: Pt[]; prefix: string }) {
  return <>{toRuns(stroke).map((r, i) => <Path key={`${prefix}-${i}`} d={r.d} stroke="#14142B" strokeWidth={r.w} fill="none" strokeLinecap="round" strokeLinejoin="round" />)}</>;
}

export function SignaturePad({ visible, onCancel, onSave, saving = false, title = 'Draw your signature', subtitle }: { visible: boolean; onCancel: () => void; onSave: (strokes: Pt[][], width: number, height: number) => void; saving?: boolean; title?: string; subtitle?: string }) {
  const { width: winW } = useWindowDimensions();
  const [strokes, setStrokes] = useState<Pt[][]>([]);
  const [live, setLive] = useState<Pt[]>([]);
  const liveRef = useRef<Live[]>([]);
  const boxRef = useRef<any>(null);
  const size = useRef({ w: 0, h: 0 });
  const padW = Math.min(winW - 32, 720), padH = Math.round(padW * 0.42);

  const strip = (pts: Live[]): Pt[] => pts.map(({ x, y, w }) => ({ x, y, w }));
  const begin = (p: { x: number; y: number }, type?: string, pressure?: number) => { const now = { ...p, t: Date.now() }; liveRef.current = [{ ...now, w: penWidth(null, now, type, pressure) }]; setLive(strip(liveRef.current)); };
  const extend = (p: { x: number; y: number }, type?: string, pressure?: number) => {
    if (!liveRef.current.length) return;
    const prev = liveRef.current[liveRef.current.length - 1]; const now = { ...p, t: Date.now() };
    liveRef.current = [...liveRef.current, { ...now, w: penWidth(prev, now, type, pressure) }]; setLive(strip(liveRef.current));
  };
  const end = () => { const pts = strip(liveRef.current); liveRef.current = []; setLive([]); if (pts.length) setStrokes((s) => [...s, pts]); };

  const pan = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: () => true,
    onPanResponderGrant: (e) => begin({ x: k1(e.nativeEvent.locationX), y: k1(e.nativeEvent.locationY) }, 'touch', e.nativeEvent.force),
    onPanResponderMove: (e) => extend({ x: k1(e.nativeEvent.locationX), y: k1(e.nativeEvent.locationY) }, 'touch', e.nativeEvent.force),
    onPanResponderRelease: end,
    onPanResponderTerminate: end,
  }), []);

  // web: pointer events give mouse + touch + pen (with pressure) and capture; native: PanResponder
  const xy = (e: any): { x: number; y: number } => {
    const ne = e.nativeEvent || e;
    const rect = boxRef.current?.getBoundingClientRect?.();
    if (rect && ne.clientX != null) return { x: k1(ne.clientX - rect.left), y: k1(ne.clientY - rect.top) };
    return { x: k1(ne.locationX), y: k1(ne.locationY) };
  };
  const handlers: any = Platform.OS === 'web' ? {
    onPointerDown: (e: any) => { e.preventDefault?.(); try { e.target?.setPointerCapture?.(e.nativeEvent?.pointerId); } catch { /* ignore */ } begin(xy(e), e.nativeEvent?.pointerType, e.nativeEvent?.pressure); },
    onPointerMove: (e: any) => { if (liveRef.current.length) { e.preventDefault?.(); extend(xy(e), e.nativeEvent?.pointerType, e.nativeEvent?.pressure); } },
    onPointerUp: end, onPointerCancel: end, onPointerLeave: end,
  } : pan.panHandlers;

  const onLayout = (e: LayoutChangeEvent) => { size.current = { w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height }; };
  const reset = () => { setStrokes([]); setLive([]); liveRef.current = []; };
  const points = strokes.reduce((n, s) => n + s.length, 0);

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onCancel}>
      <View style={styles.backdrop}>
        <View style={[styles.sheet, { width: padW + 32 }]} testID="signature-pad">
          <Text style={styles.title}>{title}</Text>
          <Text style={styles.hint}>{subtitle || 'Finger, stylus or mouse. Press harder or slow down for a thicker line. Sign large — it is shrunk to fit the box on the PO.'}</Text>
          <View ref={boxRef} style={[styles.canvas, { width: padW, height: padH }, Platform.OS === 'web' ? ({ touchAction: 'none', cursor: 'crosshair', userSelect: 'none' } as any) : null]} onLayout={onLayout} {...handlers} testID="signature-pad-canvas">
            <Svg width={padW} height={padH}>
              <Line x1={16} y1={padH - 28} x2={padW - 16} y2={padH - 28} stroke="#E5E7EB" strokeWidth={1} strokeDasharray="6 6" />
              {strokes.map((s, i) => <Ink key={i} stroke={s} prefix={`s${i}`} />)}
              {live.length > 0 && <Ink stroke={live} prefix="live" />}
            </Svg>
            {!strokes.length && !live.length && <Text style={styles.placeholder} pointerEvents="none">Sign here</Text>}
          </View>
          <View style={styles.row}>
            <TouchableOpacity style={styles.ghost} onPress={() => setStrokes((s) => s.slice(0, -1))} disabled={!strokes.length || saving} testID="signature-pad-undo"><Ionicons name="arrow-undo-outline" size={15} color="#374151" /><Text style={styles.ghostTxt}>Undo</Text></TouchableOpacity>
            <TouchableOpacity style={styles.ghost} onPress={reset} disabled={!strokes.length || saving} testID="signature-pad-clear"><Ionicons name="trash-outline" size={15} color="#374151" /><Text style={styles.ghostTxt}>Clear</Text></TouchableOpacity>
            <View style={{ flex: 1 }} />
            <TouchableOpacity style={styles.ghost} onPress={onCancel} disabled={saving} testID="signature-pad-cancel"><Text style={styles.ghostTxt}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={[styles.btn, (points < 6 || saving) && { opacity: 0.5 }]} disabled={points < 6 || saving} onPress={() => onSave(strokes, size.current.w || padW, size.current.h || padH)} testID="signature-pad-save">
              {saving ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark" size={16} color="#fff" /><Text style={styles.btnTxt}>Save signature</Text></>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(20,20,43,0.55)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  sheet: { backgroundColor: '#fff', borderRadius: 18, padding: 16, maxWidth: '100%' },
  title: { fontSize: 17, fontWeight: '800', color: '#14142B' },
  hint: { fontSize: 12, color: '#6B7280', marginTop: 2, marginBottom: 10 },
  canvas: { backgroundColor: '#FFFFFF', borderRadius: 12, borderWidth: 1.5, borderColor: '#D1D5DB', overflow: 'hidden', alignSelf: 'center' },
  placeholder: { position: 'absolute', top: '42%', alignSelf: 'center', width: '100%', textAlign: 'center', color: '#D1D5DB', fontSize: 22, fontWeight: '700' },
  row: { flexDirection: 'row', gap: 8, marginTop: 12, alignItems: 'center', flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  ghostTxt: { color: '#374151', fontWeight: '700', fontSize: 13 },
});
