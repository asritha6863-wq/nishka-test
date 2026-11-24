// pt.594 — BEFORE / AFTER screenshots, required to finish every ticket: take a photo, pick one, or paste (Ctrl+V) on a computer.
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Image, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import Colors from '../../constants/Colors';
import { Pending, uploadPending } from './CommentImages';

type Which = 'before' | 'after';
export type FixValue = { before?: Pending; after?: Pending };
const say = (m: string) => (Platform.OS === 'web' ? window.alert(m) : Alert.alert('Screenshot', m));
const toDataUrl = (blob: Blob) => new Promise<string>((ok, bad) => { const r = new FileReader(); r.onloadend = () => ok(String(r.result)); r.onerror = bad; r.readAsDataURL(blob); });

export function useFixPhotos(active: boolean) {
  const [value, setValue] = useState<FixValue>({});
  useEffect(() => {
    if (Platform.OS !== 'web' || !active || typeof document === 'undefined') return;
    const onPaste = async (e: ClipboardEvent) => {
      const f = Array.from(e.clipboardData?.items || []).find((i) => i.type.startsWith('image/'))?.getAsFile();
      if (!f) return;
      e.preventDefault();
      const dataUrl = await toDataUrl(f);
      const p = { name: `screenshot-${Date.now()}.png`, type: f.type || 'image/png', uri: dataUrl, dataUrl };
      setValue((v) => (!v.before ? { ...v, before: p } : !v.after ? { ...v, after: p } : (say('Both screenshots are added — remove one to paste a new one'), v)));
    };
    document.addEventListener('paste', onPaste as any);
    return () => document.removeEventListener('paste', onPaste as any);
  }, [active]);
  const set = (w: Which, p?: Pending) => setValue((v) => ({ ...v, [w]: p }));
  const pick = async (w: Which, camera = false) => {
    if (camera) {
      const { status } = await ImagePicker.requestCameraPermissionsAsync();
      if (status !== 'granted') return say('Allow the camera to take the photo');
      const r = await ImagePicker.launchCameraAsync({ quality: 0.7 });
      const a = r.canceled ? null : r.assets?.[0];
      if (a) set(w, { name: a.fileName || `${w}-${Date.now()}.jpg`, type: a.mimeType || 'image/jpeg', uri: a.uri });
      return;
    }
    const res = await DocumentPicker.getDocumentAsync({ type: ['image/*'], copyToCacheDirectory: true });
    const a = res.canceled ? null : res.assets?.[0];
    if (!a) return;
    const type = a.mimeType || 'image/jpeg';
    set(w, Platform.OS === 'web' ? { name: a.name, type, uri: a.uri, dataUrl: await toDataUrl(await (await fetch(a.uri)).blob()) } : { name: a.name, type, uri: a.uri });
  };
  return { value, pick, remove: (w: Which) => set(w, undefined), clear: () => setValue({}), ready: !!(value.before && value.after) };
}

export async function uploadFixPhotos(ticketId: string, uploaderId: string, v: FixValue) {
  const [b] = await uploadPending(ticketId, uploaderId, [{ ...v.before!, name: `BEFORE-${v.before!.name}` }]);
  const [a] = await uploadPending(ticketId, uploaderId, [{ ...v.after!, name: `AFTER-${v.after!.name}` }]);
  if (!b || !a) throw new Error('Could not upload the screenshots — please try again');
  return { before_photo: b.attachment_id, after_photo: a.attachment_id };
}

function Slot({ w, p, onPick, onRemove }: { w: Which; p?: Pending; onPick: (w: Which, camera?: boolean) => void; onRemove: (w: Which) => void }) {
  const col = w === 'before' ? '#B45309' : '#047857';
  return (
    <View style={s.slot} testID={`fix-photo-${w}`}>
      <Text style={[s.lbl, { color: col }]}>{w.toUpperCase()} *</Text>
      {p ? (
        <View>
          <Image source={{ uri: p.uri }} style={s.img} testID={`fix-photo-${w}-img`} />
          <TouchableOpacity style={s.x} onPress={() => onRemove(w)} testID={`fix-photo-${w}-remove`}><Ionicons name="close" size={14} color="#fff" /></TouchableOpacity>
        </View>
      ) : (
        <View style={s.empty}>
          {Platform.OS !== 'web' && (
            <TouchableOpacity style={s.btn} onPress={() => onPick(w, true)} testID={`fix-photo-${w}-camera`}><Ionicons name="camera-outline" size={16} color={Colors.primary} /><Text style={s.btnTxt}>Take photo</Text></TouchableOpacity>
          )}
          <TouchableOpacity style={s.btn} onPress={() => onPick(w)} testID={`fix-photo-${w}-pick`}><Ionicons name="image-outline" size={16} color={Colors.primary} /><Text style={s.btnTxt}>{Platform.OS === 'web' ? 'Choose' : 'Gallery'}</Text></TouchableOpacity>
        </View>
      )}
    </View>
  );
}

export function FixPhotos({ fix }: { fix: ReturnType<typeof useFixPhotos> }) {
  return (
    <View style={s.wrap} testID="fix-photos">
      <Text style={s.title}>Before & after screenshots</Text>
      <Text style={s.hint}>Both are required — the store sees them in the confirmation e-mail.{Platform.OS === 'web' ? ' You can also paste them here (Ctrl+V): first paste = before, second = after.' : ''}</Text>
      <View style={s.row}>
        <Slot w="before" p={fix.value.before} onPick={fix.pick} onRemove={fix.remove} />
        <Slot w="after" p={fix.value.after} onPick={fix.pick} onRemove={fix.remove} />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { marginTop: 4, marginBottom: 12 },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  hint: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, marginBottom: 8 },
  row: { flexDirection: 'row', gap: 10 },
  slot: { flex: 1 },
  lbl: { fontSize: 11, fontWeight: '800', letterSpacing: 0.8, marginBottom: 4 },
  img: { width: '100%', height: 110, borderRadius: 8, backgroundColor: '#F3F4F6' },
  x: { position: 'absolute', top: 4, right: 4, backgroundColor: 'rgba(0,0,0,0.6)', borderRadius: 10, padding: 3 },
  empty: { height: 110, borderWidth: 1.5, borderStyle: 'dashed', borderColor: '#D1D5DB', borderRadius: 8, alignItems: 'center', justifyContent: 'center', gap: 6 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 5, paddingHorizontal: 10, borderRadius: 999, backgroundColor: '#FDF2F5' },
  btnTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
});
