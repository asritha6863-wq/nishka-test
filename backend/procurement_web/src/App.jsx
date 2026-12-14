import React, { useEffect, useState } from 'react';
import { Routes, Route, Navigate, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { LayoutDashboard, ClipboardList, Inbox, Building2, FileText, PackageCheck, Receipt, Boxes, Settings as SettingsIcon, BookOpen, History, LogOut, Menu, ShieldAlert, PauseCircle, PenLine } from 'lucide-react';
import { useAuth } from './auth';
import { get, EMBED, postToPortal, currentModule } from './api';
import { Spinner } from './ui';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Approvals from './pages/Approvals';
import Requisitions from './pages/Requisitions';
import RequisitionForm from './pages/RequisitionForm';
import RequisitionDetail from './pages/RequisitionDetail';
import Suppliers from './pages/Suppliers';
import Subscriptions from './pages/Subscriptions';
import SupplierDetail from './pages/SupplierDetail';
import PurchaseOrders from './pages/PurchaseOrders';
import PurchaseOrderDetail from './pages/PurchaseOrderDetail';
import QuoteScan from './pages/QuoteScan';
import Grns from './pages/Grns';
import Invoices from './pages/Invoices';
import PaymentsBoard from './pages/PaymentsBoard';
import PaymentBoard from './pages/PaymentBoard';
import InvoiceDetail from './pages/InvoiceDetail';
import Inventory from './pages/Inventory';
import Settings from './pages/Settings';
import ErpGuide from './pages/ErpGuide';
import Audit from './pages/Audit';
import ReorderHolds from './pages/ReorderHolds';
import MySignature from './pages/MySignature';
import BackDatedReport from './pages/BackDatedReport';
import ImportPOs from './pages/ImportPOs';
import { TravelProvider, useTravel } from './travel/shared';
import TravelDesk from './travel/TravelDesk';
import TravelRequests from './travel/TravelRequests';
import TravelRequestDetail from './travel/TravelRequestDetail';
import TravelAccounts from './travel/TravelAccounts';
import TravelSettings from './travel/TravelSettings';
import TravelCalendar from './travel/TravelCalendar';
import TravelReports from './travel/TravelReports';
import InboundGuide from './travel/InboundGuide';
import TravelHotels from './travel/TravelHotels';
import { Plane, CalendarDays, BarChart3, ScanLine, BedDouble, Wallet, CalendarClock, Globe2, Hourglass, Repeat } from 'lucide-react';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/approvals', label: 'Approvals', icon: Inbox, badge: true },
  { to: '/requisitions', label: 'Requisitions', icon: ClipboardList },
  { to: '/purchase-orders', label: 'Purchase Orders', icon: FileText },
  { to: '/import-pos', label: 'Import POs', icon: Globe2, caps: ['__import'], show: (me) => !!me?.can_import_dash },  // pt.556
  { to: '/quote-scan', label: 'Scan quotation → PO', icon: ScanLine, caps: ['quote_scanner'] },
  { to: '/grns', label: 'Goods Receipts', icon: PackageCheck },
  { to: '/invoices', label: 'Supplier Invoices', icon: Receipt },
  { to: '/payments-board', label: 'Paid vs unpaid', icon: Wallet, caps: ['__board'], show: (me) => !!me?.can_payments_board },
  { to: '/payments-calendar', label: 'Payment calendar', icon: CalendarDays, caps: ['__board'], show: (me) => !!me?.can_payments_board },
  { to: '/payment-board', label: 'Payment board', icon: Hourglass, caps: ['__board'], show: (me) => !!me?.can_payments_board },  // pt.567 — asked / approved payments, days waiting
  { to: '/suppliers', label: 'Suppliers', icon: Building2 },
  { to: '/subscriptions', label: 'Subscriptions', icon: Repeat },  // pt.645 — apps / services paid every month
  { to: '/inventory', label: 'Inventory', icon: Boxes },
  { to: '/back-dated', label: 'Back-dated POs', icon: CalendarClock, caps: ['__backdate'], show: (me) => !!me?.can_back_date_report },  // pt.550
  { to: '/holds', label: 'Reorder Holds', icon: PauseCircle, caps: ['admin', 'procurement', 'finance'] },
  { to: '/audit', label: 'Audit Trail', icon: History },
  { to: '/erp-guide', label: 'JewelStep API Guide', icon: BookOpen },
  { to: '/settings', label: 'Settings', icon: SettingsIcon, caps: ['admin', 'procurement', 'finance'], show: (me) => !!me?.can_edit_setup_templates },
];
// pt.353 — Travel section (desk / Accounts / admin on the web; requesters & approvers use the Nishka One app)
const TRAVEL_NAV = [
  { to: '/travel', label: 'Travel desk', icon: Plane, end: true },
  { to: '/travel/requests', label: 'Travel requests', icon: ClipboardList },
  { to: '/travel/calendar', label: 'Trip calendar', icon: CalendarDays },
  { to: '/travel/accounts', label: 'Travel bills', icon: Receipt, tcaps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/reports', label: 'Travel spend', icon: BarChart3, tcaps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/hotels', label: 'Hotels', icon: BedDouble, tcaps: ['accounts', 'admin', 'desk', 'ops_head'] },
  { to: '/travel/settings', label: 'Travel settings', icon: SettingsIcon, tcaps: ['settings'] },
];

function Sidebar({ inboxCount, open, onClose }) {
  const { me, caps, logout } = useAuth();
  const { caps: tcaps } = useTravel();
  const roleTags = ['admin', 'coo', 'finance', 'procurement'].filter((c) => caps[c]);
  return (
    <aside className={`fixed inset-y-0 left-0 z-40 w-[248px] bg-ink text-white flex flex-col transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`} data-testid="sidebar">
      <div className="px-5 pt-6 pb-4 border-b border-white/10">
        <div className="flex items-center gap-3">
          <img src="/api/portal-assets/img/nishka-icon-512.png" alt="" className="w-9 h-9 rounded-xl" />
          <div>
            <div className="font-extrabold tracking-tight leading-tight">Nishka Procurement</div>
            <div className="text-[11px] text-white/45 tracking-wide">Nishka One · ERP</div>
          </div>
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-0.5">
        {NAV.filter((n) => (Array.isArray(me?.pages) ? me.pages.includes(n.to) : (!n.caps || n.caps.some((c) => caps[c]) || (n.show && n.show(me))))).map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} onClick={onClose} data-testid={`nav-${n.label.toLowerCase().replace(/[^a-z]+/g, '-')}`}
            className={({ isActive }) => `flex items-center gap-3 px-3 py-2.5 rounded-xl text-[13.5px] font-semibold transition-colors ${isActive ? 'bg-brand text-white shadow-[0_8px_20px_-8px_rgba(192,67,101,.9)]' : 'text-white/65 hover:bg-white/[0.07] hover:text-white'}`}>
            <n.icon size={17} /><span className="flex-1">{n.label}</span>
            {n.badge && inboxCount > 0 && <span className="text-[10.5px] font-extrabold bg-white text-brand-deep rounded-full px-1.5 py-0.5 min-w-[20px] text-center" data-testid="nav-inbox-count">{inboxCount}</span>}
          </NavLink>
        ))}
        <div className="section-title !text-white/35 px-3 pt-4 pb-1">Travel</div>
        {TRAVEL_NAV.filter((n) => !n.tcaps || n.tcaps.some((c) => tcaps[c])).map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} onClick={onClose} data-testid={`nav-${n.label.toLowerCase().replace(/[^a-z]+/g, '-')}`}
            className={({ isActive }) => `flex items-center gap-3 px-3 py-2.5 rounded-xl text-[13.5px] font-semibold transition-colors ${isActive ? 'bg-sky text-white' : 'text-white/65 hover:bg-white/[0.07] hover:text-white'}`}>
            <n.icon size={17} /><span className="flex-1">{n.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="px-4 py-4 border-t border-white/10">
        <div className="text-[13px] font-bold truncate" data-testid="sidebar-user-name">{me?.name || '—'}</div>
        <div className="text-[11px] text-white/45 truncate">{me?.employee_id} · {(me?.role || '').replace(/_/g, ' ')} {me?.branch_id ? `· ${me.branch_id}` : ''}</div>
        <div className="flex flex-wrap gap-1 mt-2">
          {roleTags.map((t) => <span key={t} className="pill bg-white/10 text-white/80 uppercase" data-testid={`cap-${t}`}>{t}</span>)}
          {!roleTags.length && <span className="pill bg-white/10 text-white/80 uppercase" data-testid="cap-requester">requester</span>}
        </div>
        <NavLink to="/my-signature" onClick={onClose} className={({ isActive }) => `mt-3 flex items-center gap-2 text-[12.5px] ${isActive ? 'text-white' : 'text-white/60 hover:text-white'}`} data-testid="nav-my-signature"><PenLine size={14} /> My signature</NavLink>
        <button onClick={() => logout()} className="mt-2 flex items-center gap-2 text-[12.5px] text-white/60 hover:text-white" data-testid="logout-btn"><LogOut size={14} /> Sign out</button>
        <BuildLine />
      </div>
    </aside>
  );
}

/* pt.437 — which build of these screens is running (so "production is behind the preview" is visible at a glance) */
const BUILD_AT = typeof __BUILD_AT__ === 'string' ? __BUILD_AT__ : '';
const fmtBuild = (iso) => { const d = new Date(iso); return isNaN(+d) ? '—' : d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }); };
let _buildInfo = null;
function useBuildInfo() {
  const [info, setInfo] = useState(_buildInfo);
  useEffect(() => { if (_buildInfo) return; get('/api/procurement-portal/build-info').then((d) => { _buildInfo = d; setInfo(d); }).catch(() => {}); }, []);
  return info;
}
function BuildLine() {
  const info = useBuildInfo();
  return (
    <div className="mt-3 text-[10.5px] text-white/35 leading-4" data-testid="sidebar-build" title="When these procurement screens were built · the backend's live commit">
      Build {fmtBuild(BUILD_AT)}{info?.commit ? ` · api ${info.commit}` : ''}{info?.env === 'production' ? ' · live' : info?.env === 'preview' ? ' · preview' : ''}
    </div>
  );
}
function BuildBanner() {
  const info = useBuildInfo();
  if (!info?.stale) return null;
  return (
    <div className="mb-4 rounded-xl border border-amber/40 bg-amber/10 px-4 py-2.5 text-[12.5px] text-ink flex items-start gap-2" data-testid="build-stale-banner">
      <ShieldAlert size={16} className="text-amber shrink-0 mt-0.5" />
      <div><b>These procurement screens are older than the saved code.</b> The bundle served here was built {fmtBuild(info.built_at)} from an earlier version of the source — the backend rebuilds them on its next start / deploy (Render build command <code>bash build.sh</code>) — redeploy the backend so every new feature shows up.</div>
    </div>
  );
}

/* pt.564 — a page that is not open for this person (job default or their own ticked list) — also when opened from a link */
const PAGE_ROUTES = [...NAV.map((n) => n.to), '/my-signature'];
const guardKey = (path) => {
  const parts = path.split('/');
  if (path === '/' || parts[1] === 'travel' || (parts[2] && parts[2] !== 'new')) return path === '/' ? '/' : null;   // detail pages follow the record's own rights
  return PAGE_ROUTES.includes('/' + parts[1]) ? '/' + parts[1] : null;
};
function NoAccess({ route }) {
  const n = NAV.find((x) => x.to === route) || (route === '/my-signature' ? { label: 'My signature' } : null);
  return (
    <div className="card max-w-lg p-7 rise" data-testid="page-no-access">
      <div className="section-title mb-1">Procurement</div>
      <h2 className="text-lg font-extrabold">{n ? n.label : 'This page'} is not open for you</h2>
      <p className="text-ink/60 mt-2 text-[13px]">Ask an admin to tick it for you — Procurement → Settings → Page access, or Permission Center → Employee Overrides.</p>
      <NavLink to="/" className="btn-primary mt-5 inline-flex" data-testid="page-no-access-home">Go to the dashboard</NavLink>
    </div>
  );
}

function Shell() {
  const { me } = useAuth();
  const [inboxCount, setInboxCount] = useState(0);
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const nav = useNavigate();
  useEffect(() => { get('/api/procurement/approvals/inbox').then((d) => setInboxCount(d.count || 0)).catch(() => {}); }, [loc.pathname]);
  // pt.274 — keep the portal shell in step: active section, inbox badge, and route commands from its sidebar.
  useEffect(() => { postToPortal({ type: 'proc:route', route: loc.pathname }); }, [loc.pathname]);
  useEffect(() => { postToPortal({ type: 'proc:inbox', count: inboxCount }); }, [inboxCount]);
  useEffect(() => {
    if (!EMBED) return undefined;
    const onMsg = (ev) => {
      if (ev.origin !== window.location.origin) return;
      const d = ev.data || {};
      if (d.type === 'proc:navigate' && typeof d.route === 'string') nav(d.route);
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [nav]);
  return (
    <div className={EMBED ? 'min-h-full' : 'min-h-full lg:pl-[248px]'} data-testid={EMBED ? 'proc-embedded-shell' : 'proc-standalone-shell'}>
      {!EMBED && <Sidebar inboxCount={inboxCount} open={open} onClose={() => setOpen(false)} />}
      {!EMBED && open && <div className="fixed inset-0 z-30 bg-ink/40 lg:hidden" onClick={() => setOpen(false)} />}
      {!EMBED && (
        <div className="lg:hidden sticky top-0 z-20 flex items-center gap-3 px-4 py-3 bg-paper/90 backdrop-blur border-b border-ink/10">
          <button onClick={() => setOpen(true)} className="p-2 rounded-lg hover:bg-ink/5" data-testid="menu-btn"><Menu size={20} /></button>
          <span className="font-extrabold">Nishka Procurement</span>
        </div>
      )}
      <main className={EMBED ? 'px-1 py-1 max-w-[1400px]' : 'px-5 sm:px-8 py-7 max-w-[1400px]'}>
        <BuildBanner />
        {(() => { const k = loc.pathname === '/quote-scan' && new URLSearchParams(loc.search).get('pr_id') ? null : guardKey(loc.pathname); return Array.isArray(me?.pages) && k && !me.pages.includes(k) && (k !== '/' || loc.pathname === '/'); })() ? <NoAccess route={guardKey(loc.pathname)} /> : <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/requisitions" element={<Requisitions />} />
          <Route path="/requisitions/new" element={<RequisitionForm />} />
          <Route path="/requisitions/:id/edit" element={<RequisitionForm />} />
          <Route path="/requisitions/:id" element={<RequisitionDetail />} />
          <Route path="/purchase-orders" element={<PurchaseOrders />} />
          <Route path="/purchase-orders/:id" element={<PurchaseOrderDetail />} />
          <Route path="/import-pos" element={<ImportPOs />} />
          <Route path="/quote-scan" element={<QuoteScan />} />
          <Route path="/grns" element={<Grns />} />
          <Route path="/invoices" element={<Invoices />} />
          <Route path="/payments-board" element={<PaymentsBoard />} />
          <Route path="/payments-calendar" element={<PaymentsBoard />} />
          <Route path="/payment-board" element={<PaymentBoard />} />
          <Route path="/invoices/:id" element={<InvoiceDetail />} />
          <Route path="/suppliers" element={<Suppliers />} />
          <Route path="/suppliers/:id" element={<SupplierDetail />} />
          <Route path="/subscriptions" element={<Subscriptions />} />
          <Route path="/inventory" element={<Inventory />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/back-dated" element={<BackDatedReport />} />
          <Route path="/holds" element={<ReorderHolds />} />
          <Route path="/erp-guide" element={<ErpGuide />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/my-signature" element={<MySignature />} />
          <Route path="/travel" element={<TravelDesk />} />
          <Route path="/travel/requests" element={<TravelRequests />} />
          <Route path="/travel/requests/:id" element={<TravelRequestDetail />} />
          <Route path="/travel/accounts" element={<TravelAccounts />} />
          <Route path="/travel/calendar" element={<TravelCalendar />} />
          <Route path="/travel/reports" element={<TravelReports />} />
          <Route path="/travel/hotels" element={<TravelHotels />} />
          <Route path="/travel/settings" element={<TravelSettings />} />
          <Route path="/travel/settings/inbound-guide" element={<InboundGuide />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>}
      </main>
    </div>
  );
}

function EmbedGate({ error, onRetry }) {
  return (
    <div className="h-full flex items-center justify-center p-8" data-testid="embed-gate">
      <div className="card max-w-md w-full p-7 text-center rise">
        <div className="mx-auto w-11 h-11 rounded-2xl bg-brand-soft text-brand flex items-center justify-center mb-3"><ShieldAlert size={22} /></div>
        <div className="section-title mb-1">Procurement</div>
        <h2 className="text-lg font-extrabold">{error ? "Couldn't load your procurement profile" : 'Your Nishka One session has ended'}</h2>
        <p className="text-ink/60 mt-2 text-[13px]" data-testid="embed-gate-msg">{error || 'Sign in to Nishka One again to continue.'}</p>
        {error && <button className="btn-primary mt-5" onClick={onRetry} data-testid="embed-retry-btn">Retry</button>}
      </div>
    </div>
  );
}

export default function App() {
  const { user, me, loading, authError, retry } = useAuth();
  // pt.502 — never a second "Signing you in…" screen: the session is the Nishka One one; this only shows the first time
  if (loading) return <div className="h-full flex items-center justify-center" data-testid="proc-opening"><Spinner label={currentModule() === 'travel' ? 'Opening Travel…' : 'Opening Procurement…'} /></div>;
  if (!user || !me) return EMBED || authError ? <EmbedGate error={authError} onRetry={retry} /> : <Login />;
  return <TravelProvider><Shell /></TravelProvider>;
}
