/** pt.606 — a voice note in a chat bubble: play / pause with a progress bar. */
import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { fileUrl } from '../../services/chat';

const mmss = (s: number) => `${Math.floor((s || 0) / 60)}:${String(Math.floor((s || 0) % 60)).padStart(2, '0')}`;

export function VoicePlayer({ fileId, mine, testID }: { fileId: string; mine: boolean; testID?: string }) {
  const player = useAudioPlayer({ uri: fileUrl(fileId) });
  const st = useAudioPlayerStatus(player);
  const pct = st.duration ? Math.min(1, (st.currentTime || 0) / st.duration) : 0;
  const toggle = () => {
    if (st.playing) { player.pause(); return; }
    if (st.duration && st.currentTime >= st.duration - 0.2) player.seekTo(0);
    player.play();
  };
  const c = mine ? '#fff' : '#C04365';
  return (
    <View style={s.row} testID={testID}>
      <TouchableOpacity onPress={toggle} style={[s.btn, { borderColor: c }]} testID={testID ? `${testID}-play` : undefined}>
        <Ionicons name={st.playing ? 'pause' : 'play'} size={16} color={c} />
      </TouchableOpacity>
      <View style={[s.track, { backgroundColor: mine ? 'rgba(255,255,255,0.35)' : '#F3C3D0' }]}>
        <View style={[s.fill, { width: `${pct * 100}%`, backgroundColor: c }]} />
      </View>
      <Text style={[s.time, { color: mine ? 'rgba(255,255,255,0.85)' : '#967E84' }]}>{mmss(st.playing || st.currentTime ? st.currentTime : st.duration)}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, minWidth: 190, paddingVertical: 2 },
  btn: { width: 32, height: 32, borderRadius: 16, borderWidth: 1.5, alignItems: 'center', justifyContent: 'center' },
  track: { flex: 1, height: 4, borderRadius: 2, overflow: 'hidden' },
  fill: { height: 4, borderRadius: 2 },
  time: { fontSize: 11, minWidth: 32, textAlign: 'right' },
});
