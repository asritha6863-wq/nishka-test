/* pt.353 — shared bits for the Travel section: /api/travel/me context, status pills, small helpers */
import React, { createContext, useContext, useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { Plane, ClipboardList, Receipt, Settings as SettingsIcon, CalendarDays, BarChart3, BedDouble } from 'lucide-react';
import { get, post, API_BASE } from '../api';
import { EMBED } from '../api';

const Ctx = createContext(null);

export function TravelProvider({ children }) {
  const [me, setMe] = useState(null);
  const [error, setError] = useState('');
  const reload = () => get('/api/travel/me').then((m) => { setMe(m); setError(''); }).catch((e) => setError(e?.detail || 'Could not load the travel profile'));
  useEffect(() => { reload(); }, []);
  return <Ctx.Provider value={{ me, caps: me?.caps || {}, error, reload }}>{children}</Ctx.Provider>;
}
export const useTravel = () => useContext(Ctx) || { me: null, caps: {}, error: '', reload: () => {} };

export const TSTATUS = {
  draft: { label: 'Draft', cls: 'bg-ink/5 text-ink/60' },
  pending_line_manager: { label: 'Pending line manager', cls: 'bg-sky-soft text-sky' },
  pending_operations_head: { label: 'Pending Operations Head', cls: 'bg-brand-soft text-brand-deep' },
  sent_back: { label: 'Sent back', cls: 'bg-amber-soft text-amber' },
  rejected: { label: 'Rejected', cls: 'bg-rust-soft text-rust' },
  approved: { label: 'Approved — travel & claim', cls: 'bg-moss-soft text-moss' },
  with_travel_desk: { label: 'With travel desk', cls: 'bg-sky-soft text-sky' },
  options_sent: { label: 'Options sent', cls: 'bg-amber-soft text-amber' },
  option_selected: { label: 'Option selected', cls: 'bg-moss-soft text-moss' },
  pending_reapproval: { label: 'Pending re-approval', cls: 'bg-brand-soft text-brand-deep' },
  booked: { label: 'Booked', cls: 'bg-moss-soft text-moss' },
  bill_submitted: { label: 'Bill submitted', cls: 'bg-amber-soft text-amber' },
  paid: { label: 'Paid · closed', cls: 'bg-ink text-white' },
  cancelled: { label: 'Cancelled', cls: 'bg-ink/5 text-ink/60' },
  hotel_requested: { label: 'Booking request with the hotel', cls: 'bg-sky-soft text-sky' },
  hotel_confirmed: { label: 'Hotel confirmed — Accounts to pay', cls: 'bg-brand-soft text-brand-deep' },
  payment_sent: { label: 'Paid — awaiting hotel confirmation', cls: 'bg-amber-soft text-amber' },
};

/* pt.510 — every travel upload takes the same documents the server accepts (phones send photos, e-mails, Word / Excel too) */
export const DOC_ACCEPT = '.pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.eml,.msg,.doc,.docx,.xls,.xlsx,.txt,application/pdf,image/*,message/rfc822';
export const DOC_MAX_MB = 20;
export const fileProblem = (file) => (!file ? 'No file chosen' : !file.size ? 'That file is empty' : file.size > DOC_MAX_MB * 1024 * 1024 ? `${file.name} is larger than ${DOC_MAX_MB} MB` : '');
export const tstatus = (s) => TSTATUS[s] || { label: String(s || '—').replace(/_/g, ' '), cls: 'bg-ink/5 text-ink/60' };
export const TBadge = ({ status, testId }) => <span className={`pill ${tstatus(status).cls}`} data-testid={testId || `tbadge-${status}`}>{tstatus(status).label}</span>;

export const PART = { not_required: { label: 'not needed', cls: 'bg-ink/5 text-ink/40' }, pending: { label: 'pending', cls: 'bg-amber-soft text-amber' }, options_sent: { label: 'options sent', cls: 'bg-sky-soft text-sky' }, booked: { label: 'booked', cls: 'bg-moss-soft text-moss' } };
export const PartPill = ({ status, label }) => { const p = PART[status] || PART.pending; return <span className={`pill ${p.cls}`}>{label} · {p.label}</span>; };

export const CABIN = { economy: 'Economy', premium_economy: 'Premium economy', business: 'Business', first: 'First' };
export const route = (r) => r?.route || `${r.from_city}${r.from_airport ? ` (${r.from_airport})` : ''} → ${r.to_city}${r.to_airport ? ` (${r.to_airport})` : ''}`;
export const GROUND_MODE = { taxi: 'Taxi', company_car: 'Company car', rental: 'Rental car', train: 'Train', bus: 'Bus / metro', other: 'Other' };
export const first = (n) => String(n || '').split(' ')[0];
export const hoursText = (h) => (h == null ? '—' : h < 48 ? `${Math.round(h)} h` : `${(h / 24).toFixed(1)} d`);

export const SlaPill = ({ sla }) => {
  if (!sla || sla.limit_hours == null) return null;
  return <span className={`pill ${sla.breached ? 'bg-rust-soft text-rust' : 'bg-ink/5 text-ink/60'}`} title={`Waiting ${hoursText(sla.hours)} · SLA ${sla.limit_hours} h`}>{sla.breached ? '⏳ ' : ''}{hoursText(sla.hours)}</span>;
};

/* open a travel file in a new tab with a short-lived download token */
export async function openTravelFile(fileId, download = false) {
  const { download_token } = await post('/api/auth/download-token', { path_prefix: '/api/travel/' });
  window.open(`${API_BASE}/api/travel/files/${fileId}?_tk=${encodeURIComponent(download_token)}${download ? '&download=1' : ''}`, '_blank', 'noopener');
}
export async function openTravelExport(path) {
  const { download_token } = await post('/api/auth/download-token', { path_prefix: '/api/travel/' });
  window.open(`${API_BASE}${path}${path.includes('?') ? '&' : '?'}_tk=${encodeURIComponent(download_token)}`, '_blank', 'noopener');
}

const SUB = [
  { to: '/travel', label: 'Travel desk', icon: Plane, end: true },
  { to: '/travel/requests', label: 'Requests', icon: ClipboardList },
  { to: '/travel/calendar', label: 'Calendar', icon: CalendarDays },
  { to: '/travel/accounts', label: 'Bills & Accounts', icon: Receipt, caps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/reports', label: 'Spend', icon: BarChart3, caps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/hotels', label: 'Hotels', icon: BedDouble, caps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/settings', label: 'Settings', icon: SettingsIcon, caps: ['admin', 'ops_head', 'desk', 'accounts'] },
];

/* In the embedded portal the left nav carries these; standalone shows them as a tab strip */
export function TravelSubnav() {
  const { caps } = useTravel();
  if (EMBED) return null;
  return (
    <div className="inline-flex flex-wrap gap-1 p-1 rounded-full bg-paper-2 mb-5" data-testid="travel-subnav">
      {SUB.filter((s) => !s.caps || s.caps.some((c) => caps[c])).map((s) => (
        <NavLink key={s.to} to={s.to} end={s.end} data-testid={`travel-subnav-${s.label.toLowerCase().replace(/[^a-z]+/g, '-')}`}
          className={({ isActive }) => `flex items-center gap-1.5 px-4 py-1.5 rounded-full text-[12.5px] font-bold transition-colors ${isActive ? 'bg-white text-brand-deep shadow-sm' : 'text-ink/55 hover:text-ink'}`}>
          <s.icon size={14} /> {s.label}
        </NavLink>
      ))}
    </div>
  );
}
