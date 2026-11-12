/** pt.353 — shared bits for the Travel module (Expo): colours, types, status labels, money with the currency sign, pickers */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, Modal, FlatList, ActivityIndicator, Platform, Linking } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api, authedUrl } from '../../services/api';
import { DirhamSymbol } from '../DirhamSymbol';

export const TRAVEL_BLUE = '#1D4ED8';

export const STATUS_LABEL: Record<string, string> = {
  draft: 'Draft', pending_line_manager: 'Pending line manager', pending_operations_head: 'Pending Operations Head', sent_back: 'Sent back', rejected: 'Rejected',
  with_travel_desk: 'With travel desk', options_sent: 'Options sent — choose', option_selected: 'Option selected', pending_reapproval: 'Pending re-approval', booked: 'Booked',
  bill_submitted: 'Bill with Accounts', paid: 'Paid · closed', cancelled: 'Cancelled', approved: 'Approved — travel & claim',
  hotel_requested: 'Booking request with the hotel', hotel_confirmed: 'Hotel confirmed — Accounts to pay', payment_sent: 'Paid — awaiting hotel confirmation',
};
export const STATUS_COLOR: Record<string, string> = {
  draft: '#6B7280', pending_line_manager: '#0369A1', pending_operations_head: '#B45309', sent_back: '#D97706', rejected: '#DC2626', with_travel_desk: '#0369A1', options_sent: '#D97706',
  option_selected: '#16A34A', pending_reapproval: '#B45309', booked: '#16A34A', bill_submitted: '#7C3AED', paid: '#111827', cancelled: '#6B7280', approved: '#16A34A',
  hotel_requested: '#0369A1', hotel_confirmed: '#7C3AED', payment_sent: '#B45309',
};
export const CABIN: Record<string, string> = { economy: 'Economy', premium_economy: 'Premium economy', business: 'Business', first: 'First' };

export const notify = (title: string, msg: string) => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.alert(msg);
  else { const { Alert } = require('react-native'); Alert.alert(title, msg); }
};
export const confirmAsk = async (msg: string): Promise<boolean> => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') return window.confirm(msg);
  const { Alert } = require('react-native');
  return new Promise((res) => Alert.alert('Please confirm', msg, [{ text: 'Cancel', style: 'cancel', onPress: () => res(false) }, { text: 'OK', onPress: () => res(true) }]));
};
export const promptText = async (msg: string): Promise<string | null> => {
  if (Platform.OS === 'web' && typeof window !== 'undefined') return window.prompt(msg);
  return new Promise((res) => {
    const { Alert } = require('react-native');
    Alert.prompt ? Alert.prompt('Comment', msg, (t: string) => res(t)) : res('');
  });
};
export const apiBase = () => String(api.defaults.baseURL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
export const openFile = (fileId: string) => {
  const u = authedUrl(`${apiBase()}/travel/files/${fileId}`);
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(u, '_blank', 'noopener'); else Linking.openURL(u).catch(() => {});
};
export const ddmmyyyy = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (isNaN(d.getTime())) return iso;
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
};
export const fmt2 = (v: any) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const CUR_SIGN: Record<string, string> = { INR: '₹', USD: '$' };
export const CUR_NAME: Record<string, string> = { AED: 'UAE Dirham', INR: 'Indian Rupee', USD: 'US Dollar' };

/** Amount with its currency sign — AED = the official Dirham logo, INR = ₹, USD = $ (never the code) */
export const Amt = ({ v, cur = 'AED', size = 14, color = Colors.textPrimary, bold = true, testID }: { v: any; cur?: string; size?: number; color?: string; bold?: boolean; testID?: string }) => (
  <View style={{ flexDirection: 'row', alignItems: 'baseline' }} testID={testID}>
    {cur === 'AED' ? <DirhamSymbol size={size} color={color} style={{ marginRight: size * 0.18 }} /> : <Text style={{ fontSize: size, color, fontWeight: bold ? '800' : '500' }}>{CUR_SIGN[cur] || `${cur} `}</Text>}
    <Text style={{ fontSize: size, color, fontWeight: bold ? '800' : '500', fontVariant: ['tabular-nums'] }}>{fmt2(v)}</Text>
  </View>
);

/** Currency sign + name, e.g. [Đ] UAE Dirham — for "Currency" rows (never the bare code) */
export const CurName = ({ cur, size = 13, color = Colors.textPrimary, testID }: { cur: string; size?: number; color?: string; testID?: string }) => (
  <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4 }} testID={testID}>
    {cur === 'AED' ? <DirhamSymbol size={size} color={color} /> : <Text style={{ fontSize: size, color, fontWeight: '800' }}>{CUR_SIGN[cur] || cur}</Text>}
    <Text style={{ fontSize: size, color, fontWeight: '600' }}>{CUR_NAME[cur] || cur}</Text>
  </View>
);

/** Free text from the backend ("AED 1,234.00", "1 AED = 26.00 INR", "above the USD 1,500.00 limit") → every code becomes its sign */
export const CurText = ({ text, style, testID }: { text: any; style?: any; testID?: string }) => {
  const flat = StyleSheet.flatten(style) || {};
  const size = flat.fontSize || 13;
  const color = flat.color || Colors.textPrimary;
  const s = String(text ?? '').replace(/(\d[\d,.]*)\s*(AED|INR|USD)\b/g, '$2 $1');
  const parts = s.split(/(AED|INR|USD)\s*/);
  return (
    <Text style={style} testID={testID}>
      {parts.map((p, i) => (p === 'AED' ? <DirhamSymbol key={i} size={size} color={color} /> : p === 'INR' || p === 'USD' ? CUR_SIGN[p] : p))}
    </Text>
  );
};

export type Snap = { uri: string; name: string; type: string };

/** pt.509 — multipart POST: text fields + an optional file (web File / native uri) as `file` */
export async function postForm(path: string, fields: Record<string, any>, snap?: Snap | null) {
  const fd = new FormData();
  if (snap) {
    if (Platform.OS === 'web') { const blob = await (await fetch(snap.uri)).blob(); fd.append('file', new File([blob], snap.name, { type: snap.type || blob.type || 'application/octet-stream' })); }
    else fd.append('file', { uri: snap.uri, name: snap.name, type: snap.type || 'application/octet-stream' } as any);
  }
  Object.entries(fields || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') fd.append(k, String(v)); });
  return (await api.post(path, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d })).data;
}

/** Upload one file (web File / native uri) as multipart `file` */
export async function postFile(path: string, uri: string, name: string, type: string, extra?: Record<string, string>) {
  return postForm(path, extra || {}, { uri, name, type });
}

const MIME_EXT: Record<string, string> = { 'application/pdf': 'pdf', 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/heic': 'heic', 'image/heif': 'heif', 'message/rfc822': 'eml',
  'application/vnd.ms-outlook': 'msg', 'application/msword': 'doc', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx', 'application/vnd.ms-excel': 'xls',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx', 'text/plain': 'txt' };
const withExt = (name: string, type: string) => (/\.[a-z0-9]{2,5}$/i.test(name) ? name : `${name}.${MIME_EXT[type] || 'jpg'}`);

/** pt.509 — attach any document: a file (PDF, Word, Excel, e-mail…), a photo from the gallery, or the camera. Names always carry an extension. */
export async function pickDoc(source: 'file' | 'photo' | 'camera'): Promise<Snap | null> {
  if (source === 'camera') return snapPhoto();
  if (source === 'photo' && Platform.OS !== 'web') {
    const ImagePicker = await import('expo-image-picker');
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) { notify('Photos', 'Allow access to your photos to attach one.'); return null; }
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.7 });
    if (r.canceled || !r.assets?.[0]) return null;
    const a = r.assets[0]; const type = a.mimeType || 'image/jpeg';
    return { uri: a.uri, name: withExt((a as any).fileName || `photo_${Date.now()}`, type), type };
  }
  const DocumentPicker = await import('expo-document-picker');
  const r = await DocumentPicker.getDocumentAsync({ type: source === 'photo' ? 'image/*' : '*/*', multiple: false, copyToCacheDirectory: true });
  if (r.canceled || !r.assets?.[0]) return null;
  const a = r.assets[0]; const type = a.mimeType || 'application/octet-stream';
  return { uri: a.uri, name: withExt(a.name || `file_${Date.now()}`, type), type };
}

/** File · Photo · Camera buttons — every travel upload uses these (the old picker only allowed PDF / images from Files, so phone gallery photos and e-mails could not be attached). */
export function AttachButtons({ onPick, busy, testID, label = 'Choose file' }: { onPick: (s: Snap) => void; busy?: boolean; testID: string; label?: string }) {
  const go = async (src: 'file' | 'photo' | 'camera') => { try { const sn = await pickDoc(src); if (sn) onPick(sn); } catch (e: any) { notify('Attach', e?.message || 'Could not open the picker'); } };
  const opts: [string, any, string][] = [['file', 'document-attach-outline', busy ? 'Uploading…' : label], ['photo', 'images-outline', 'Photo'], ['camera', 'camera-outline', 'Camera']];
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }} testID={testID}>
      {opts.map(([k, icon, l]) => (
        <TouchableOpacity key={k} style={[st.btnGhost, { flexGrow: 1, opacity: busy ? 0.6 : 1 }]} onPress={() => go(k as any)} disabled={busy} testID={`${testID}-${k}`}>
          <Ionicons name={icon} size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{l}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}
/** pt.368 — take a receipt photo: native camera on the phone app; on the web (PWA on a phone) a file input with `capture` opens the camera directly. */
export async function snapPhoto(): Promise<Snap | null> {
  if (Platform.OS === 'web') {
    return new Promise((resolve) => {
      const input = document.createElement('input');
      input.type = 'file'; input.accept = 'image/*'; (input as any).capture = 'environment'; input.style.display = 'none';
      input.onchange = () => { const f = input.files?.[0]; input.remove(); resolve(f ? { uri: URL.createObjectURL(f), name: f.name || `receipt_${Date.now()}.jpg`, type: f.type || 'image/jpeg' } : null); };
      (input as any).oncancel = () => { input.remove(); resolve(null); };
      document.body.appendChild(input); input.click();
    });
  }
  const ImagePicker = await import('expo-image-picker');
  const { status } = await ImagePicker.requestCameraPermissionsAsync();
  if (status !== 'granted') { notify('Camera', 'Camera permission is needed to snap a receipt.'); return null; }
  const r = await ImagePicker.launchCameraAsync({ quality: 0.6 });
  if (r.canceled || !r.assets?.[0]) return null;
  const a = r.assets[0];
  return { uri: a.uri, name: (a as any).fileName || `receipt_${Date.now()}.jpg`, type: a.mimeType || 'image/jpeg' };
}

/** Bottom sheet with one comment box — `onSubmit(comment)`; comment required when `need` */
export function CommentSheet({ visible, title, hint, need = false, submitLabel = 'Confirm', danger = false, onClose, onSubmit, testID = 'comment-sheet' }:
  { visible: boolean; title: string; hint?: string; need?: boolean; submitLabel?: string; danger?: boolean; onClose: () => void; onSubmit: (c: string) => Promise<void> | void; testID?: string }) {
  const [c, setC] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => { if (visible) { setC(''); setErr(''); } }, [visible]);
  const go = async () => {
    if (need && c.trim().length < 3) { setErr('Please add a comment (at least 3 characters)'); return; }
    setBusy(true); setErr('');
    try { await onSubmit(c.trim()); onClose(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Something went wrong'); } finally { setBusy(false); }
  };
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={st.sheet} testID={testID}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
            <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{title}</Text>
            <TouchableOpacity onPress={onClose} testID={`${testID}-close`}><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          {!!hint && <Text style={{ fontSize: 12.5, color: Colors.textSecondary, marginBottom: 8 }}>{hint}</Text>}
          <Text style={st.label}>{need ? 'Comment (required)' : 'Comment (optional)'}</Text>
          <TextInput style={[st.input, { minHeight: 70, textAlignVertical: 'top', marginTop: 4 }]} value={c} onChangeText={setC} multiline autoFocus placeholderTextColor={Colors.textDisabled} testID={`${testID}-comment`} />
          {!!err && <Text style={{ color: '#DC2626', fontSize: 12.5, marginTop: 6 }} testID={`${testID}-error`}>{err}</Text>}
          <TouchableOpacity style={[danger ? st.btnDanger : st.btn, { marginTop: 12 }]} onPress={go} disabled={busy} testID={`${testID}-submit`}>
            <Text style={danger ? st.btnDangerTxt : st.btnTxt}>{busy ? 'Saving…' : submitLabel}</Text>
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

export const hoursText = (h?: number | null) => (h == null ? '—' : h < 48 ? `${Math.round(h)} h` : `${(h / 24).toFixed(1)} d`);
/** pt.511 — reply times under an hour in minutes (same as the portal) */
export const replyTime = (h?: number | null) => (h == null ? '—' : h < 1 ? `${Math.round(h * 60)} min` : hoursText(h));
export const PART_LABEL: Record<string, string> = { not_required: 'not needed', pending: 'pending', options_sent: 'options sent', booked: 'booked' };
export const PART_COLOR: Record<string, string> = { not_required: '#9CA3AF', pending: '#D97706', options_sent: '#0369A1', booked: '#16A34A' };
export const routeText = (r: any) => r?.route || `${r.from_city}${r.from_airport ? ` (${r.from_airport})` : ''} → ${r.to_city}${r.to_airport ? ` (${r.to_airport})` : ''}`;
export const GROUND_MODE: Record<string, string> = { taxi: 'Taxi', company_car: 'Company car', rental: 'Rental car', train: 'Train', bus: 'Bus / metro', other: 'Other' };
export const dateTime = (iso?: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return `${ddmmyyyy(iso)} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

export const Pill = ({ text, color = TRAVEL_BLUE, testID }: { text: string; color?: string; testID?: string }) => (
  <View style={[st.pill, { backgroundColor: color + '1A', borderColor: color + '55' }]} testID={testID}><Text style={[st.pillTxt, { color }]}>{text}</Text></View>
);
export const StatusPill = ({ status, testID }: { status: string; testID?: string }) => <Pill text={STATUS_LABEL[status] || status} color={STATUS_COLOR[status] || '#6B7280'} testID={testID} />;

const RowCtx = React.createContext(false);
/** Two-up (or more) fields on one line — Fields inside a Row share the width; stacked Fields keep their own height (never `flex: 1` in a column). */
export const Row = ({ children, style, testID }: { children: React.ReactNode; style?: any; testID?: string }) => (
  <RowCtx.Provider value={true}><View style={[st.two, style]} testID={testID}>{children}</View></RowCtx.Provider>
);
export const Field = ({ label, children, hint, required }: { label: string; children: React.ReactNode; hint?: React.ReactNode; required?: boolean }) => {
  const inRow = React.useContext(RowCtx);
  return (
    <RowCtx.Provider value={false}>
      <View style={[{ gap: 4, minWidth: 140 }, inRow && { flex: 1 }]}><Text style={st.label}>{label}{required ? ' *' : ''}</Text>{children}{!!hint && (typeof hint === 'string' ? <Text style={st.hint}>{hint}</Text> : hint)}</View>
    </RowCtx.Provider>
  );
};
export const Chips = ({ options, value, onChange, testID }: { options: Array<{ key: string; label: string }>; value: string; onChange: (k: string) => void; testID?: string }) => (
  <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
    {options.map((o) => (
      <TouchableOpacity key={o.key} onPress={() => onChange(o.key)} style={[st.chip, value === o.key && st.chipOn]} testID={testID ? `${testID}-${o.key}` : undefined}>
        <Text style={[st.chipTxt, value === o.key && { color: '#fff' }]}>{o.label}</Text>
      </TouchableOpacity>
    ))}
  </View>
);
export const Toggle = ({ label, value, onChange, testID }: { label: string; value: boolean; onChange: (v: boolean) => void; testID?: string }) => (
  <TouchableOpacity onPress={() => onChange(!value)} style={st.toggle} testID={testID}>
    <Ionicons name={value ? 'checkbox' : 'square-outline'} size={20} color={value ? TRAVEL_BLUE : Colors.textSecondary} />
    <Text style={{ fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>{label}</Text>
  </TouchableOpacity>
);

export interface Person { employee_id: string; name: string; department?: string; designation?: string; branch_id?: string; grade?: string }

export function PeoplePicker({ visible, onClose, onPick, title = 'Add traveler', exclude = [] }: { visible: boolean; onClose: () => void; onPick: (p: Person) => void; title?: string; exclude?: string[] }) {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Person[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!visible || q.trim().length < 2) { setRows([]); return; }
    const t = setTimeout(async () => {
      setLoading(true);
      try { const r = await api.get('/travel/people', { params: { q } }); setRows((r.data?.people || []).filter((p: Person) => !exclude.includes(p.employee_id))); } catch { setRows([]); } finally { setLoading(false); }
    }, 250);
    return () => clearTimeout(t);
  }, [q, visible]);
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={st.sheet} testID="travel-people-picker">
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
            <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary }}>{title}</Text>
            <TouchableOpacity onPress={onClose} testID="travel-people-close"><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          <TextInput style={st.input} value={q} onChangeText={setQ} placeholder="Search name or employee ID (2+ letters)" placeholderTextColor={Colors.textDisabled} autoFocus testID="travel-people-search" />
          {loading ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginVertical: 12 }} /> : (
            <FlatList data={rows} keyExtractor={(p) => p.employee_id} style={{ maxHeight: 360 }} keyboardShouldPersistTaps="handled"
              renderItem={({ item }) => (
                <TouchableOpacity style={st.row} onPress={() => onPick(item)} testID={`travel-people-pick-${item.employee_id}`}>
                  <View style={{ flex: 1 }}><Text style={{ fontSize: 14, fontWeight: '600', color: Colors.textPrimary }}>{item.name}</Text><Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>{item.employee_id} · {item.designation || item.department || '—'}{item.grade ? ` · ${item.grade}` : ''}</Text></View>
                  <Ionicons name="chevron-forward" size={16} color={Colors.textDisabled} />
                </TouchableOpacity>
              )}
              ListEmptyComponent={<Text style={{ textAlign: 'center', color: Colors.textSecondary, paddingVertical: 16, fontSize: 13 }}>{q.trim().length < 2 ? 'Type to search' : 'No one matches'}</Text>} />
          )}
        </View>
      </View>
    </Modal>
  );
}

export const st = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  section: { fontSize: 12.5, fontWeight: '800', color: TRAVEL_BLUE, textTransform: 'uppercase', letterSpacing: 0.5 },
  label: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  hint: { fontSize: 11, color: Colors.textDisabled },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, backgroundColor: Colors.cardBackground },
  two: { flexDirection: 'row', gap: 10, flexWrap: 'wrap' },
  chip: { paddingHorizontal: 11, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: TRAVEL_BLUE + '55', backgroundColor: Colors.cardBackground },
  chipOn: { backgroundColor: TRAVEL_BLUE, borderColor: TRAVEL_BLUE },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: TRAVEL_BLUE },
  toggle: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6 },
  pill: { alignSelf: 'flex-start', paddingHorizontal: 9, paddingVertical: 3, borderRadius: 999, borderWidth: 1 },
  pillTxt: { fontSize: 11, fontWeight: '800' },
  btn: { backgroundColor: TRAVEL_BLUE, borderRadius: 12, paddingVertical: 13, alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 6 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 14.5 },
  btnGhost: { borderWidth: 1, borderColor: TRAVEL_BLUE + '66', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 6, backgroundColor: Colors.cardBackground },
  btnGhostTxt: { color: TRAVEL_BLUE, fontWeight: '800', fontSize: 13.5 },
  btnDanger: { borderWidth: 1, borderColor: '#DC262666', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center', flexDirection: 'row', justifyContent: 'center', gap: 6, backgroundColor: '#FEF2F2' },
  btnDangerTxt: { color: '#DC2626', fontWeight: '800', fontSize: 13.5 },
  kv: { flexDirection: 'row', gap: 10, paddingVertical: 4, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  k: { width: 120, fontSize: 12.5, color: Colors.textSecondary },
  v: { flex: 1, fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.cardBackground, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 28, maxHeight: '92%' },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  warn: { backgroundColor: '#FFF7ED', borderColor: '#FDBA74', borderWidth: 1, borderRadius: 10, padding: 10 },
  warnTxt: { color: '#9A3412', fontSize: 12.5, fontWeight: '600' },
  info: { backgroundColor: '#EFF6FF', borderColor: '#BFDBFE', borderWidth: 1, borderRadius: 10, padding: 10 },
  infoTxt: { color: '#1E3A8A', fontSize: 12.5, fontWeight: '600' },
});

export const KV = ({ k, v, testID }: { k: string; v: React.ReactNode; testID?: string }) => (v === null || v === undefined || v === '' ? null : (
  <View style={st.kv} testID={testID}><Text style={st.k}>{k}</Text>{typeof v === 'string' || typeof v === 'number' ? <Text style={st.v}>{v}</Text> : <View style={{ flex: 1 }}>{v}</View>}</View>
));
