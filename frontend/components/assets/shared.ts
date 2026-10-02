/** pt.308 — shared bits for the IT Asset module */
import { Platform, Linking } from 'react-native';
import { api, authedUrl } from '../../services/api';

export const ASSET_TEAL = '#0F766E';

export interface Asset {
  asset_id: string; tag: string; type: string; type_label: string; brand?: string; model?: string; serial?: string; imei?: string; sim_number?: string; phone_number?: string;
  specs?: string; condition?: string; branch?: string; location?: string; status: string; status_label: string; is_license?: boolean; seats?: number | null;
  assigned_to?: { employee_id: string; name: string; department?: string } | null;
  pending_handover?: { to: { employee_id: string; name: string }; by: { employee_id: string; name: string }; at: string; note?: string; from?: { employee_id: string; name: string } | null } | null;
  purchase?: { date?: string | null; cost?: number; supplier?: string; invoice_no?: string; po_number?: string; pr_number?: string; warranty_until?: string | null };
  age_years?: number | null; useful_life_years?: number | null; depreciation_pct?: number | null; depreciation_rate?: number; depreciation_method?: string;
  book_value?: number; schedule?: Array<{ year: number; value: number; projected: boolean }>;
  warranty_status?: string; warranty_days_left?: number; purchase_date_display?: string;
  notes?: string; ticket_id?: string | null; history?: Array<{ at: string; by: { name: string }; action: string; note: string }>;
  can_manage?: boolean; can_confirm?: boolean;
}

export const STATUS_COLORS: Record<string, string> = {
  in_stock: '#2563EB', pending_receipt: '#D97706', assigned: '#16A34A', in_repair: '#9333EA', retired: '#6B7280', lost: '#DC2626',
};

export const TYPE_ICONS: Record<string, any> = {
  laptop: 'laptop-outline', desktop: 'desktop-outline', monitor: 'tv-outline', mobile: 'phone-portrait-outline', sim: 'card-outline', tablet: 'tablet-portrait-outline',
  camera: 'videocam-outline', printer: 'print-outline', pos: 'calculator-outline', network: 'wifi-outline', license: 'key-outline', other: 'cube-outline',
};

export const fmtAED = (n?: number | null) => `AED ${Number(n || 0).toLocaleString('en-AE', { maximumFractionDigits: 0 })}`;

export const ddmmyyyy = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
};

export const apiBase = () => String(api.defaults.baseURL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
export const appOrigin = () => (Platform.OS === 'web' && typeof window !== 'undefined' ? window.location.origin : String(api.defaults.baseURL || '').replace(/\/api\/?$/, ''));

/** Open an authenticated PDF (labels) in a new tab for printing; falls back to the device browser. */
export const openPdf = (path: string) => {
  const url = authedUrl(`${apiBase()}${path}${path.includes('?') ? '&' : '?'}base=${encodeURIComponent(appOrigin())}`);
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url).catch(() => {});
};

/** Download an authenticated file (fetch is patched to carry the Bearer token on web). */
export async function downloadFile(path: string, fallbackName: string) {
  const url = `${apiBase()}${path}`;
  if (Platform.OS === 'web' && typeof window !== 'undefined') {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const cd = res.headers.get('content-disposition') || '';
    const fn = cd.match(/filename="([^"]+)"/)?.[1] || fallbackName;
    const bu = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = bu; a.download = fn;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(bu), 5000);
  } else {
    await Linking.openURL(url);
  }
}

export const notify = (title: string, msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(msg);
  else { const { Alert } = require('react-native'); Alert.alert(title, msg); }
};
export const downloadXlsx = downloadFile;
