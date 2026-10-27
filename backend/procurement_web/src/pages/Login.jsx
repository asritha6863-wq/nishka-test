import React, { useState } from 'react';
import { Lock, User, ArrowRight, Loader2, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../auth';
import { UnlockWithCode } from '../components/UnlockWithCode';

export default function Login() {
  const { login } = useAuth();
  const [id, setId] = useState('');
  const [pw, setPw] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [err, setErr] = useState('');
  const [locked, setLocked] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setErr(''); setBusy(true);
    try { await login(id, pw); } catch (ex) { setErr(ex.detail || 'Sign-in failed'); if (ex.status === 423) setLocked(true); } finally { setBusy(false); }
  };

  return (
    <div className="min-h-full grid lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-ink text-white p-12 relative overflow-hidden">
        <div className="absolute -right-32 -top-32 w-[520px] h-[520px] rounded-full bg-brand/30 blur-3xl" />
        <div className="absolute -left-20 bottom-0 w-[380px] h-[380px] rounded-full bg-sky/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <img src="/api/portal-assets/img/nishka-icon-512.png" alt="" className="w-10 h-10 rounded-xl" />
          <span className="font-extrabold tracking-tight">Nishka One · ERP</span>
        </div>
        <div className="relative max-w-md rise">
          <div className="section-title !text-brand mb-3">Procurement</div>
          <h1 className="text-[40px] leading-[1.05] font-extrabold tracking-tight">Requisition to payment, one clean chain.</h1>
          <p className="text-white/60 mt-4 leading-relaxed">Store managers raise it. Procurement sources it. Finance approves it. COO signs off above threshold. Goods received, invoices matched three ways — every step audited.</p>
          <div className="grid grid-cols-3 gap-3 mt-8 text-[12px]">
            {['Requisitions & approvals', 'Quotation comparison', 'PO · GRN · 3-way match'].map((t, i) => (
              <div key={t} className={`rise rise-${i + 1} rounded-xl bg-white/[0.06] border border-white/10 p-3 font-semibold`}>{t}</div>
            ))}
          </div>
        </div>
        <div className="relative text-[12px] text-white/40">© {new Date().getFullYear()} Nishka Jewellery · UAE</div>
      </div>
      <div className="flex items-center justify-center p-8">
        <form onSubmit={submit} className="w-full max-w-sm rise" data-testid="login-form">
          <div className="lg:hidden flex items-center gap-3 mb-8">
            <img src="/api/portal-assets/img/nishka-icon-512.png" alt="" className="w-10 h-10 rounded-xl" />
            <span className="font-extrabold">Nishka Procurement</span>
          </div>
          <h2 className="text-2xl font-extrabold tracking-tight">Sign in</h2>
          <p className="text-[13px] text-ink/55 mt-1 mb-6">Use your Nishka One employee ID and password.</p>
          <label className="block mb-3">
            <span className="label">Employee ID</span>
            <div className="relative"><User size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" />
              <input data-testid="login-id" className="input pl-9" value={id} onChange={(e) => setId(e.target.value)} placeholder="e.g. 007" autoFocus autoComplete="username" /></div>
          </label>
          <label className="block mb-5">
            <span className="label">Password</span>
            <div className="relative"><Lock size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" />
              <input data-testid="login-password" type={showPw ? 'text' : 'password'} className="input pl-9 pr-10" value={pw} onChange={(e) => setPw(e.target.value)} placeholder="••••••••" autoComplete="current-password" />
              <button type="button" className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-md text-ink/40 hover:text-ink/70" onClick={() => setShowPw((v) => !v)} aria-label={showPw ? 'Hide password' : 'Show password'} title={showPw ? 'Hide password' : 'Show password'} data-testid="login-password-toggle">{showPw ? <EyeOff size={16} /> : <Eye size={16} />}</button></div>
          </label>
          {err && <div className="mb-4 rounded-xl bg-rust-soft text-rust px-4 py-2.5 text-[13px]" data-testid="login-error">{err}</div>}
          {locked && <UnlockWithCode employeeId={id} onUnlocked={() => { setErr(''); }} />}
          <button type="submit" disabled={busy || !id || !pw} className="btn-primary w-full justify-center py-3" data-testid="login-submit">
            {busy ? <Loader2 size={16} className="animate-spin" /> : <ArrowRight size={16} />} Enter Procurement
          </button>
          <p className="text-[11.5px] text-ink/40 mt-6 leading-relaxed">Same account as the Nishka One app and admin portal. Access inside procurement depends on your role and the approvers configured in Settings.</p>
        </form>
      </div>
    </div>
  );
}
