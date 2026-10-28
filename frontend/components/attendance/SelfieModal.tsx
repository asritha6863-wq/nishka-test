import React from 'react';
import { Modal, View, Text, TouchableOpacity, ActivityIndicator, StyleSheet, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import type { SelfieStep } from './usePunch';

type Props = { visible: boolean; step: SelfieStep; videoRef: React.MutableRefObject<HTMLVideoElement | null>; onClose: () => void; onVerify: () => void };

/** pt.448 — selfie / face-match sheet used by the Attendance screen and the home punch card (web only — the camera is a <video>). */
export const SelfieModal = ({ visible, step, videoRef, onClose, onVerify }: Props) => {
  if (Platform.OS !== 'web') return null;
  return (
    <Modal visible={visible} transparent animationType="slide" data-testid="selfie-modal">
      <View style={styles.overlay}>
        <View style={styles.content}>
          <View style={styles.header}>
            <Text style={styles.title}>Face Verification</Text>
            <TouchableOpacity onPress={onClose} data-testid="close-selfie-modal" testID="close-selfie-modal">
              <Ionicons name="close" size={24} color={Colors.textPrimary} />
            </TouchableOpacity>
          </View>
          <Text style={styles.sub}>Look at the camera and tap "Verify & Check In"</Text>
          <View style={styles.video}>
            <video ref={(el: any) => { videoRef.current = el; }} style={{ width: '100%', maxWidth: 360, borderRadius: 12, transform: 'scaleX(-1)' }} playsInline muted autoPlay />
          </View>
          {step === 'matching' ? (
            <View style={styles.matching}><ActivityIndicator size="small" color={Colors.primary} /><Text style={styles.matchingText}>Verifying face...</Text></View>
          ) : (
            <TouchableOpacity style={styles.verify} onPress={onVerify} data-testid="verify-checkin-btn" testID="verify-checkin-btn">
              <Ionicons name="shield-checkmark" size={20} color="#FFF" />
              <Text style={styles.verifyText}>Verify & Check In</Text>
            </TouchableOpacity>
          )}
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.6)', justifyContent: 'center', alignItems: 'center', padding: 20 },
  content: { backgroundColor: Colors.cardBackground, borderRadius: 20, padding: 24, width: '100%', maxWidth: 420, alignItems: 'center' },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', width: '100%', marginBottom: 8 },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center', marginBottom: 16 },
  video: { width: '100%', alignItems: 'center', borderRadius: 12, overflow: 'hidden' },
  matching: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 16 },
  matchingText: { fontSize: 15, color: Colors.primary, fontWeight: '600' },
  verify: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginTop: 16, backgroundColor: '#059669', paddingVertical: 14, paddingHorizontal: 20, borderRadius: 12, width: '100%' },
  verifyText: { color: '#FFF', fontSize: 15, fontWeight: '700' },
});
