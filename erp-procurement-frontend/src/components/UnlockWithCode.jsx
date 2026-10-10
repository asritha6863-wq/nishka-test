import React, { useState } from 'react';
import { KeyRound, MessageCircle, Mail, Loader2 } from 'lucide-react';
import { api } from '../api';

/** pt.345 — locked out → get a 6-digit code (WhatsApp or e-mail) → lock cleared → sign in with the password */
export function UnlockWithCode({ employeeId, onUnlocked }) {
  const [step, setStep] = useState('idle');  // idle | pick | code | done
  const [channel, setChannel] = useState('');
  const [info, setInfo] = useState(null);
  const [code, setCode] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const request = async (ch) => {
    setBusy(true); setMsg('');
    try {
      const r = await api('/api/auth/unlock/request', { method: 'POST', body: { employee_id: employeeId.trim(), channel: ch }, auth: false });
      setChannel(ch); setInfo(r); setStep('code'); setCode('');
      setMsg(r.dev_otp ? `Preview mode — code: ${r.dev_otp}` : '');
    } catch (e) { setMsg(e.detail || 'Could not send the code'); } finally { setBusy(false); }
  };
  const verify = async () => {
    setBusy(true); setMsg('');
    try {
      const r = await api('/api/auth/unlock/verify', { method: 'POST', body: { employee_id: employeeId.trim(), code: code.trim() }, auth: false });
      setStep('done'); setMsg(r.message); onUnlocked?.();
    } catch (e) { setMsg(e.detail || 'Incorrect code'); } finally { setBusy(false); }
  };
  if (step === 'done') return <div className="mb-4 rounded-xl bg-moss-soft text-moss px-4 py-2.5 text-[13px] font-semibold" data-testid="unlock-done">✓ {msg}</div>;
  return (
    <div className="mb-4 rounded-xl bg-amber-soft/70 border border-amber/40 px-4 py-3 text-[13px]" data-testid="unlock-box">
      {step === 'idle' && <button type="button" className="font-bold text-amber inline-flex items-center gap-1.5" onClick={() => setStep('pick')} data-testid="unlock-code-btn"><KeyRound size={14} /> Locked out? Unlock myself with a code</button>}
      {step === 'pick' && (
        <>
          <div className="font-bold text-ink/80 mb-2">Send a 6-digit unlock code to my…</div>
          <div className="flex gap-2 flex-wrap">
            <button type="button" className="btn-ghost" disabled={busy || !employeeId.trim()} onClick={() => request('whatsapp')} data-testid="unlock-channel-whatsapp"><MessageCircle size={14} /> WhatsApp (mobile on file)</button>
            <button type="button" className="btn-ghost" disabled={busy || !employeeId.trim()} onClick={() => request('email')} data-testid="unlock-channel-email"><Mail size={14} /> E-mail on file</button>
          </div>
          {!employeeId.trim() && <div className="text-ink/50 mt-1">Enter your Employee ID above first.</div>}
        </>
      )}
      {step === 'code' && (
        <>
          <div className="font-bold text-ink/80 mb-2">Code sent by {channel === 'email' ? 'e-mail' : 'WhatsApp'} to <span className="num">{info?.masked}</span> · valid 5 min</div>
          <div className="flex gap-2 items-center">
            <input className="input w-36 text-center tracking-[0.3em] num" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} placeholder="••••••" data-testid="unlock-code-input" autoFocus />
            <button type="button" className="btn-primary" disabled={busy || code.length !== 6} onClick={verify} data-testid="unlock-code-verify">{busy ? <Loader2 size={14} className="animate-spin" /> : 'Unlock'}</button>
            <button type="button" className="text-ink/50 hover:text-ink text-[12px]" disabled={busy} onClick={() => request(channel)} data-testid="unlock-code-resend">Resend</button>
          </div>
        </>
      )}
      {msg && <div className={`mt-2 ${/Preview mode/.test(msg) ? 'text-ink/60' : 'text-rust'}`} data-testid="unlock-msg">{msg}</div>}
    </div>
  );
}
