// pt.593 — screenshots in ticket comments: paste (Ctrl+V) on a computer, or pick / take a photo on the phone; shown as thumbnails.
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api, authedUrl, openAuthedUrl, refreshDownloadToken } from '../../services/api';

export type Pending = { name: string; type: string; uri: string; dataUrl?: string };
export type CommentAtt = { attachment_id: string; filename: string; content_type?: string };
const MAX = 5;
const say = (m: string) => (Platform.OS === 'web' ? window.alert(m) : Alert.alert('Screenshot', m));

const toDataUrl = (blob: Blob) => new Promise<string>((ok, bad) => { const r = new FileReader(); r.onloadend = () => ok(String(r.result)); r.onerror = bad; r.readAsDataURL(blob); });

/** Collects pasted / picked images while the comment box is open. */
export function usePendingImages(active: boolean) {
  const [items, setItems] = useState<Pending[]>([]);
  const add = (p: Pending) => setItems((cur) => (cur.length >= MAX ? (say(`At most ${MAX} screenshots per comment`), cur) : [...cur, p]));
  useEffect(() => {
    if (Platform.OS !== 'web' || !active || typeof document === 'undefined') return;
    const onPaste = async (e: ClipboardEvent) => {
      const files = Array.from(e.clipboardData?.items || []).filter((i) => i.type.startsWith('image/')).map((i) => i.getAsFile()).filter(Boolean) as File[];
      if (!files.length) return;
      e.preventDefault();
      for (const f of files) {
        const dataUrl = await toDataUrl(f);
        add({ name: f.name && f.name !== 'image.png' ? f.name : `screenshot-${Date.now()}.png`, type: f.type || 'image/png', uri: dataUrl, dataUrl });
      }
    };
    document.addEventListener('paste', onPaste as any);
    return () => document.removeEventListener('paste', onPaste as any);
  }, [active]);
  const pick = async () => {
    const res = await DocumentPicker.getDocumentAsync({ type: ['image/*'], copyToCacheDirectory: true, multiple: true });
    if (res.canceled) return;
    for (const a of res.assets || []) {
      const type = a.mimeType || 'image/jpeg';
      if (Platform.OS === 'web') add({ name: a.name, type, uri: a.uri, dataUrl: await toDataUrl(await (await fetch(a.uri)).blob()) });
      else add({ name: a.name, type, uri: a.uri });
    }
  };
  const remove = (i: number) => setItems((cur) => cur.filter((_, k) => k !== i));
  return { items, pick, remove, clear: () => setItems([]) };
}

/** Uploads the pending images as ticket attachments → the list a comment carries. */
export async function uploadPending(ticketId: string, uploaderId: string, items: Pending[]): Promise<CommentAtt[]> {
  const out: CommentAtt[] = [];
  for (const p of items) {
    let r;
    if (p.dataUrl) {
      r = await api.post(`/tickets/${ticketId}/attachments/base64?uploaded_by=${uploaderId}`, { filename: p.name, content_type: p.type, base64_data: p.dataUrl.split(',')[1] || '' });
    } else {
      const fd = new FormData();
      fd.append('file', { uri: p.uri, type: p.type, name: p.name } as any);
      r = await api.post(`/tickets/${ticketId}/attachments?uploaded_by=${uploaderId}`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
    }
    if (r.data?.attachment?.attachment_id) out.push(r.data.attachment);
  }
  return out;
}

export function PendingImages({ items, onPick, onRemove }: { items: Pending[]; onPick: () => void; onRemove: (i: number) => void }) {
  return (
    <View style={s.wrap} testID="comment-images-pending">
      <View style={s.row}>
        {items.map((p, i) => (
          <View key={i} style={s.thumbBox}>
            <Image source={{ uri: p.uri }} style={s.thumb} testID={`comment-image-pending-${i}`} />
            <TouchableOpacity style={s.x} onPress={() => onRemove(i)} testID={`comment-image-remove-${i}`}><Ionicons name="close" size={14} color="#fff" /></TouchableOpacity>
          </View>
        ))}
      </View>
      <TouchableOpacity style={s.add} onPress={onPick} testID="comment-add-screenshot">
        <Ionicons name="image-outline" size={18} color={Colors.primary} />
        <Text style={s.addText}>{Platform.OS === 'web' ? 'Add screenshot — or paste it here (Ctrl+V)' : 'Add screenshot or photo'}</Text>
      </TouchableOpacity>
    </View>
  );
}

export function CommentThumbs({ ticketId, attachments }: { ticketId: string; attachments?: CommentAtt[] }) {
  const [, setTick] = useState(0);
  const imgs = (attachments || []).filter((a) => a.attachment_id && (a.content_type || '').startsWith('image/'));
  useEffect(() => { if (imgs.length) refreshDownloadToken().then(() => setTick((n) => n + 1)); }, [imgs.length]);
  if (!imgs.length) return null;
  const base = `${api.defaults.baseURL?.replace(/\/api$/, '')}/api/tickets/${ticketId}/attachments`;
  return (
    <View style={s.row} testID="comment-images">
      {imgs.map((a, i) => (
        <TouchableOpacity key={a.attachment_id} onPress={() => openAuthedUrl(`${base}/${a.attachment_id}`, true)} testID={`comment-image-${i}`}>
          <Image source={{ uri: authedUrl(`${base}/${a.attachment_id}`) }} style={s.shot} resizeMode="cover" />
        </TouchableOpacity>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { marginTop: 10, gap: 8 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 6 },
  thumbBox: { position: 'relative' },
  thumb: { width: 72, height: 72, borderRadius: 8, borderWidth: 1, borderColor: Colors.border },
  x: { position: 'absolute', top: -6, right: -6, width: 22, height: 22, borderRadius: 11, backgroundColor: '#B91C1C', alignItems: 'center', justifyContent: 'center' },
  add: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 10, borderWidth: 1, borderStyle: 'dashed', borderColor: Colors.primary },
  addText: { color: Colors.primary, fontWeight: '700', fontSize: 13 },
  shot: { width: 120, height: 90, borderRadius: 8, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#F8FAFC' },
});
