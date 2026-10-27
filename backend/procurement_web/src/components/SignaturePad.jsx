import React, { useLayoutEffect, useRef, useState } from 'react';
import { Undo2, Trash2, Check } from 'lucide-react';
import { Modal } from '../ui';

/* pt.345/346 — draw a signature with mouse / finger / pen; strokes (x, y, w) are rendered to PNG by the backend.
   Pen pressure drives the width on a stylus; mouse / finger get speed-based thickness (faster = thinner), like a real pen. */
const PEN = { base: 3.2, min: 1.3, max: 5.4 };
const k1 = (v) => Math.round(v * 10) / 10;
export function penWidth(prev, now, pointerType, pressure) {
  let w;
  if (pointerType === 'pen' && pressure > 0) w = PEN.base * (0.4 + 1.4 * pressure);
  else if (!prev) w = PEN.base;
  else { const v = Math.hypot(now.x - prev.x, now.y - prev.y) / Math.max(1, now.t - prev.t); w = PEN.base * (1.35 - Math.min(v, 2) * 0.45); }
  w = Math.max(PEN.min, Math.min(PEN.max, w));
  if (prev) w = prev.w + (w - prev.w) * 0.3;
  return k1(w);
}
/* consecutive points with (almost) the same width share one canvas path; the joint point is repeated so runs connect */
export function toRuns(stroke) {
  const out = [];
  stroke.forEach((p, i) => {
    const w = Math.round((p.w || PEN.base) * 2) / 2;
    const cur = out[out.length - 1];
    if (!cur || cur.w !== w) out.push({ w, pts: i ? [stroke[i - 1], p] : [p] });
    else cur.pts.push(p);
  });
  return out;
}
export function paintStrokes(ctx, strokes, w, h, { guide = true } = {}) {
  ctx.clearRect(0, 0, w, h);
  if (guide) { ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = '#E5E7EB'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(16, h - 28); ctx.lineTo(w - 16, h - 28); ctx.stroke(); ctx.restore(); }
  ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#14142B';
  strokes.forEach((s) => toRuns(s).forEach((r) => {
    ctx.lineWidth = r.w; ctx.beginPath();
    r.pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
    if (r.pts.length === 1) ctx.lineTo(r.pts[0].x + 0.1, r.pts[0].y);
    ctx.stroke();
  }));
}

export function SignaturePad({ open, onClose, onSave, saving = false, title = 'Draw your signature', subtitle }) {
  const wrapRef = useRef(null);
  const cvRef = useRef(null);
  const strokesRef = useRef([]);
  const liveRef = useRef(null);
  const [size, setSize] = useState({ w: 640, h: 269 });
  const [points, setPoints] = useState(0);
  const [drawing, setDrawing] = useState(false);

  useLayoutEffect(() => {
    if (!open) return;
    strokesRef.current = []; liveRef.current = null; setPoints(0); setDrawing(false);
    const w = Math.max(280, Math.min(wrapRef.current?.clientWidth || 640, 720));
    setSize({ w, h: Math.round(w * 0.42) });
  }, [open]);

  useLayoutEffect(() => { if (open) redraw(); }, [open, size]); // eslint-disable-line react-hooks/exhaustive-deps

  const redraw = () => {
    const cv = cvRef.current; if (!cv) return;
    const dpr = window.devicePixelRatio || 1; const { w, h } = size;
    if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const ctx = cv.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    paintStrokes(ctx, strokesRef.current.concat(liveRef.current ? [liveRef.current] : []), w, h);
  };
  const pt = (e) => {
    const r = cvRef.current.getBoundingClientRect();
    const now = { x: k1((e.clientX - r.left) * (size.w / r.width)), y: k1((e.clientY - r.top) * (size.h / r.height)), t: e.timeStamp || performance.now() };
    const prev = liveRef.current ? liveRef.current[liveRef.current.length - 1] : null;
    return { ...now, w: penWidth(prev, now, e.pointerType, e.pressure) };
  };
  const strip = (pts) => pts.map(({ x, y, w }) => ({ x, y, w }));
  const down = (e) => { e.preventDefault(); try { cvRef.current.setPointerCapture(e.pointerId); } catch { /* ignore */ } liveRef.current = [pt(e)]; setDrawing(true); redraw(); };
  const move = (e) => { if (!liveRef.current) return; e.preventDefault(); liveRef.current.push(pt(e)); redraw(); };
  const up = () => { if (!liveRef.current) return; strokesRef.current.push(strip(liveRef.current)); liveRef.current = null; setDrawing(false); setPoints(strokesRef.current.reduce((n, s) => n + s.length, 0)); redraw(); };
  const undo = () => { strokesRef.current.pop(); setPoints(strokesRef.current.reduce((n, s) => n + s.length, 0)); redraw(); };
  const clear = () => { strokesRef.current = []; setPoints(0); redraw(); };

  return (
    <Modal open={open} onClose={saving ? undefined : onClose} title={title} width="max-w-3xl" testId="signature-pad">
      <p className="text-[12.5px] text-ink/60 -mt-2 mb-3">{subtitle || 'Mouse, finger or pen — press harder or slow down for a thicker line. Sign large; it is shrunk to fit the box on the purchase order.'}</p>
      <div ref={wrapRef} className="relative w-full">
        <canvas ref={cvRef} data-testid="signature-pad-canvas" style={{ width: size.w, height: size.h, touchAction: 'none', cursor: 'crosshair' }} className="block mx-auto rounded-xl border-[1.5px] border-ink/15 bg-white select-none"
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={up} />
        {!points && !drawing && <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-[22px] font-extrabold text-ink/15" data-testid="signature-pad-placeholder">Sign here</div>}
      </div>
      <div className="flex flex-wrap items-center gap-2 mt-3">
        <button type="button" className="btn-ghost btn-sm" onClick={undo} disabled={!points || saving} data-testid="signature-pad-undo"><Undo2 size={14} /> Undo</button>
        <button type="button" className="btn-ghost btn-sm" onClick={clear} disabled={!points || saving} data-testid="signature-pad-clear"><Trash2 size={14} /> Clear</button>
        <span className="flex-1" />
        <button type="button" className="btn-ghost" onClick={onClose} disabled={saving} data-testid="signature-pad-cancel">Cancel</button>
        <button type="button" className="btn-primary" onClick={() => onSave(strokesRef.current, size.w, size.h)} disabled={points < 6 || saving} data-testid="signature-pad-save"><Check size={15} /> {saving ? 'Saving…' : 'Save signature'}</button>
      </div>
    </Modal>
  );
}
