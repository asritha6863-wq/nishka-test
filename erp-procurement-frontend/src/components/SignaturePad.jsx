import React, { useLayoutEffect, useRef, useState } from 'react';
import { Undo2, Trash2, Check } from 'lucide-react';
import { Modal } from '../ui';

/* pt.345 — draw a signature with mouse / finger / pen; strokes are rendered to PNG by the backend (/users/{id}/signature/draw) */
export function SignaturePad({ open, onClose, onSave, saving = false, title = 'Draw your signature' }) {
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
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = '#E5E7EB'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(16, h - 28); ctx.lineTo(w - 16, h - 28); ctx.stroke(); ctx.restore();
    ctx.lineWidth = 3.2; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#14142B';
    strokesRef.current.concat(liveRef.current ? [liveRef.current] : []).forEach((s) => {
      ctx.beginPath(); s.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      if (s.length === 1) ctx.lineTo(s[0].x + 0.1, s[0].y);
      ctx.stroke();
    });
  };
  const pt = (e) => { const r = cvRef.current.getBoundingClientRect(); const k = (v) => Math.round(v * 10) / 10; return { x: k((e.clientX - r.left) * (size.w / r.width)), y: k((e.clientY - r.top) * (size.h / r.height)) }; };
  const down = (e) => { e.preventDefault(); try { cvRef.current.setPointerCapture(e.pointerId); } catch { /* ignore */ } liveRef.current = [pt(e)]; setDrawing(true); redraw(); };
  const move = (e) => { if (!liveRef.current) return; e.preventDefault(); liveRef.current.push(pt(e)); redraw(); };
  const up = () => { if (!liveRef.current) return; strokesRef.current.push(liveRef.current); liveRef.current = null; setDrawing(false); setPoints(strokesRef.current.reduce((n, s) => n + s.length, 0)); redraw(); };
  const undo = () => { strokesRef.current.pop(); setPoints(strokesRef.current.reduce((n, s) => n + s.length, 0)); redraw(); };
  const clear = () => { strokesRef.current = []; setPoints(0); redraw(); };

  return (
    <Modal open={open} onClose={saving ? undefined : onClose} title={title} width="max-w-3xl" testId="signature-pad">
      <p className="text-[12.5px] text-ink/60 -mt-2 mb-3">Use the mouse, your finger or a pen. Sign large — it is shrunk to fit the box on the purchase order.</p>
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
