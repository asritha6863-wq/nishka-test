/** pt.311 — holder flags damage: photo (required) + description → Helpdesk ticket with the photo, asset → In repair */
import React, { useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput, Image, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { Asset, ASSET_TEAL, notify } from './shared';

type Picked = { uri: string; name: string; type: string };

export const DamageReportModal = ({ asset, visible, onClose, onDone }: { asset: Asset; visible: boolean; onClose: () => void; onDone: (ticketNumber: string) => void }) => {
  const [desc, setDesc] = useState('');
  const [photo, setPhoto] = useState<Picked | null>(null);
  const [busy, setBusy] = useState(false);

  const pick = async (source: 'camera' | 'library') => {
    try {
      if (Platform.OS !== 'web') {
        const { status } = source === 'camera' ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (status !== 'granted') { notify('Permission', 'Camera / photo permission is needed.'); return; }
      }
      const r = source === 'camera' && Platform.OS !== 'web' ? await ImagePicker.launchCameraAsync({ quality: 0.7 }) : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ImagePicker.MediaTypeOptions.Images, quality: 0.7 });
      if (!r.canceled && r.assets?.[0]) setPhoto({ uri: r.assets[0].uri, name: (r.assets[0] as any).fileName || `damage_${Date.now()}.jpg`, type: r.assets[0].mimeType || 'image/jpeg' });
    } catch { notify('Error', 'Could not open the camera / photo library.'); }
  };

  const submit = async () => {
    if (!photo) { notify('Photo needed', 'Please add a photo of the damage.'); return; }
    if (desc.trim().length < 5) { notify('Describe it', 'Please describe what happened in a few words.'); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      if (Platform.OS === 'web') { const blob = await (await fetch(photo.uri)).blob(); fd.append('file', new File([blob], photo.name, { type: photo.type || blob.type })); }
      else fd.append('file', { uri: photo.uri, name: photo.name, type: photo.type } as any);
      fd.append('description', desc.trim());
      const r = await api.post(`/assets/${asset.asset_id}/damage`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (d: any) => d });
      setDesc(''); setPhoto(null);
      onDone(r.data?.ticket?.ticket_number || '');
    } catch (e: any) { notify('Could not report', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(false); }
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet} testID="damage-modal">
          <View style={styles.head}>
            <Ionicons name="warning-outline" size={20} color="#B45309" />
            <Text style={styles.title}>Report damage — {asset.tag}</Text>
            <TouchableOpacity onPress={onClose} testID="damage-close"><Ionicons name="close" size={20} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <Text style={styles.sub}>IT gets a Helpdesk ticket with your photo straight away and the {asset.type_label?.toLowerCase() || 'asset'} is marked “In repair”.</Text>
          <Text style={styles.label}>What happened?</Text>
          <TextInput style={styles.input} value={desc} onChangeText={setDesc} placeholder="e.g. Screen cracked after a fall, keyboard keys not working…" placeholderTextColor="#94A3B8" multiline testID="damage-description" />
          <Text style={styles.label}>Photo of the damage <Text style={{ color: '#DC2626' }}>*</Text></Text>
          <View style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
            {photo ? <Image source={{ uri: photo.uri }} style={styles.thumb} resizeMode="cover" testID="damage-photo-preview" /> : <View style={[styles.thumb, { alignItems: 'center', justifyContent: 'center' }]}><Ionicons name="image-outline" size={26} color="#94A3B8" /></View>}
            <View style={{ flex: 1, gap: 8 }}>
              {Platform.OS !== 'web' && <TouchableOpacity style={styles.pickBtn} onPress={() => pick('camera')} testID="damage-camera"><Ionicons name="camera-outline" size={15} color={ASSET_TEAL} /><Text style={styles.pickTxt}>Take photo</Text></TouchableOpacity>}
              <TouchableOpacity style={styles.pickBtn} onPress={() => pick('library')} testID="damage-photo"><Ionicons name="images-outline" size={15} color={ASSET_TEAL} /><Text style={styles.pickTxt}>{photo ? 'Change photo' : Platform.OS === 'web' ? 'Choose photo' : 'From gallery'}</Text></TouchableOpacity>
            </View>
          </View>
          <TouchableOpacity style={[styles.submit, { opacity: busy ? 0.6 : 1 }]} onPress={submit} disabled={busy} testID="damage-submit">
            {busy ? <ActivityIndicator color="#fff" /> : <Ionicons name="send-outline" size={16} color="#fff" />}<Text style={styles.submitTxt}>Send to IT</Text>
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.55)', justifyContent: 'center', padding: 16 },
  sheet: { backgroundColor: '#fff', borderRadius: 16, padding: 16, gap: 10, maxWidth: 520, width: '100%', alignSelf: 'center' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 12.5, color: Colors.textSecondary },
  label: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.4, marginTop: 4 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 80, fontSize: 14, color: Colors.textPrimary, textAlignVertical: 'top' },
  thumb: { width: 92, height: 92, borderRadius: 10, backgroundColor: '#F1F5F9', borderWidth: 1, borderColor: Colors.border },
  pickBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: ASSET_TEAL + '66', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8 },
  pickTxt: { color: ASSET_TEAL, fontWeight: '700', fontSize: 12.5 },
  submit: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#B45309', borderRadius: 10, paddingVertical: 12, marginTop: 6 },
  submitTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
});
