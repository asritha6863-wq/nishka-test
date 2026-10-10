/** pt.345 — draw a signature with finger / stylus (works on web + native via react-native-svg + PanResponder; PNG rendered server-side). */
import React, { useMemo, useRef, useState } from 'react';
import { Modal, View, Text, StyleSheet, TouchableOpacity, PanResponder, ActivityIndicator, LayoutChangeEvent, useWindowDimensions, Platform } from 'react-native';
import Svg, { Path, Line } from 'react-native-svg';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';

type Pt = { x: number; y: number };

const toPath = (s: Pt[]) => (s.length === 1 ? `M${s[0].x} ${s[0].y} L${s[0].x + 0.1} ${s[0].y}` : s.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' '));

export function SignaturePad({ visible, onCancel, onSave, saving = false }: { visible: boolean; onCancel: () => void; onSave: (strokes: Pt[][], width: number, height: number) => void; saving?: boolean }) {
  const { width: winW } = useWindowDimensions();
  const [strokes, setStrokes] = useState<Pt[][]>([]);
  const [live, setLive] = useState<Pt[]>([]);
  const liveRef = useRef<Pt[]>([]);
  const boxRef = useRef<any>(null);
  const size = useRef({ w: 0, h: 0 });
  const padW = Math.min(winW - 32, 720), padH = Math.round(padW * 0.42);

  const begin = (p: Pt) => { liveRef.current = [p]; setLive([p]); };
  const extend = (p: Pt) => { if (!liveRef.current.length) return; liveRef.current = [...liveRef.current, p]; setLive(liveRef.current); };
  const end = () => { const pts = liveRef.current; liveRef.current = []; setLive([]); if (pts.length) setStrokes((s) => [...s, pts]); };

  const pan = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: () => true,
    onPanResponderGrant: (e) => begin({ x: e.nativeEvent.locationX, y: e.nativeEvent.locationY }),
    onPanResponderMove: (e) => extend({ x: e.nativeEvent.locationX, y: e.nativeEvent.locationY }),
    onPanResponderRelease: end,
    onPanResponderTerminate: end,
  }), []);

  // web: pointer events give mouse + touch + pen with capture; native: PanResponder
  const xy = (e: any): Pt => {
    const ne = e.nativeEvent || e;
    const rect = boxRef.current?.getBoundingClientRect?.();
    const k = (v: number) => Math.round(v * 10) / 10;
    if (rect && ne.clientX != null) return { x: k(ne.clientX - rect.left), y: k(ne.clientY - rect.top) };
    return { x: k(ne.locationX), y: k(ne.locationY) };
  };
  const handlers: any = Platform.OS === 'web' ? {
    onPointerDown: (e: any) => { e.preventDefault?.(); try { e.target?.setPointerCapture?.(e.nativeEvent?.pointerId); } catch { /* ignore */ } begin(xy(e)); },
    onPointerMove: (e: any) => { if (liveRef.current.length) { e.preventDefault?.(); extend(xy(e)); } },
    onPointerUp: end, onPointerCancel: end, onPointerLeave: end,
  } : pan.panHandlers;

  const onLayout = (e: LayoutChangeEvent) => { size.current = { w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height }; };
  const reset = () => { setStrokes([]); setLive([]); liveRef.current = []; };
  const points = strokes.reduce((n, s) => n + s.length, 0);

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onCancel}>
      <View style={styles.backdrop}>
        <View style={[styles.sheet, { width: padW + 32 }]} testID="signature-pad">
          <Text style={styles.title}>Draw your signature</Text>
          <Text style={styles.hint}>Use your finger or a stylus. Sign large — it is shrunk to fit the box on the PO.</Text>
          <View ref={boxRef} style={[styles.canvas, { width: padW, height: padH }, Platform.OS === 'web' ? ({ touchAction: 'none', cursor: 'crosshair', userSelect: 'none' } as any) : null]} onLayout={onLayout} {...handlers} testID="signature-pad-canvas">
            <Svg width={padW} height={padH}>
              <Line x1={16} y1={padH - 28} x2={padW - 16} y2={padH - 28} stroke="#E5E7EB" strokeWidth={1} strokeDasharray="6 6" />
              {strokes.map((s, i) => <Path key={i} d={toPath(s)} stroke="#14142B" strokeWidth={3.2} fill="none" strokeLinecap="round" strokeLinejoin="round" />)}
              {live.length > 0 && <Path d={toPath(live)} stroke="#14142B" strokeWidth={3.2} fill="none" strokeLinecap="round" strokeLinejoin="round" />}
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
