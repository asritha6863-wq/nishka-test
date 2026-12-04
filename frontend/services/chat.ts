/** pt.606 — Nishka Chat API + shared types. */
import { Platform } from 'react-native';
import { api, authedUrl } from './api';

export type Kind = 'dm' | 'group' | 'auto' | 'channel';
export interface Room {
  room_id: string; kind: Kind; name: string; subtitle: string; other_id?: string | null; members_count: number;
  last_message?: { text: string; sender_name: string; at: string; important?: boolean; system?: boolean } | null;
  last_message_at?: string; muted: boolean; unread: number; can_post: boolean; mentioned?: boolean;
}
export interface Attachment { file_id: string; kind: 'image' | 'doc' | 'voice'; name: string; mime: string; size: number }
export interface Share { kind: 'ticket' | 'po' | 'customer'; id: string; title: string; subtitle?: string }
export interface Msg {
  message_id: string; room_id: string; sender_id: string; sender_name: string; text: string; created_at: string;
  reply_to?: { message_id: string; sender_name: string; text: string } | null; attachments?: Attachment[]; share?: Share | null;
  important?: boolean; deleted?: boolean; system?: boolean; read_count?: number; read_total?: number; pending?: boolean; mentions?: Person[] | null; mention_all?: boolean; seen_count?: number; seen_total?: number;
}
export interface Person { employee_id: string; name: string }   // pt.608 — chat knows a colleague by name and employee ID only

export const fileUrl = (id: string) => authedUrl(`${api.defaults.baseURL}/chat/files/${id}`);

export async function uploadChatFile(roomId: string, uri: string, name: string, type: string): Promise<Attachment> {
  const fd = new FormData();
  fd.append('room_id', roomId);
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    fd.append('file', new File([blob], name, { type: type || blob.type || 'application/octet-stream' }));
  } else {
    fd.append('file', { uri, name, type: type || 'application/octet-stream' } as any);
  }
  return (await api.post('/chat/files', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d })).data;
}

export const shareRoute = (s: Share) => (s.kind === 'ticket' ? `/tickets/${s.id}` : s.kind === 'po' ? `/procurement/${s.id}` : `/crm?contact=${encodeURIComponent(s.id)}`);

export const hhmm = (iso?: string) => {
  if (!iso) return '';
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

export const dayLabel = (iso?: string) => {
  if (!iso) return '';
  const d = new Date(iso);
  const t = new Date();
  const y = new Date(); y.setDate(t.getDate() - 1);
  if (d.toDateString() === t.toDateString()) return 'Today';
  if (d.toDateString() === y.toDateString()) return 'Yesterday';
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
};

export const listTime = (iso?: string) => (dayLabel(iso) === 'Today' ? hhmm(iso) : dayLabel(iso));

export const initials = (name?: string) => (name || '').replace(/[^A-Za-z0-9 ]/g, ' ').split(' ').filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase() || '?';

export const KIND_ICON: Record<Kind, string> = { dm: 'person', group: 'people', auto: 'storefront', channel: 'megaphone' };
