import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  View, Text, StyleSheet, TouchableOpacity, ActivityIndicator,
  ScrollView, Platform, Alert,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

declare const faceapi: any;

const MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.14/model';

type Step = 'loading' | 'ready' | 'detecting' | 'blink_check' | 'capturing' | 'preview' | 'submitting' | 'done' | 'error';

export default function FaceRegisterScreen() {
  const router = useRouter();
  const { user } = useAuthStore();
  const employeeId = user?.employee_id || '';

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const animFrameRef = useRef<number>(0);

  const [step, setStep] = useState<Step>('loading');
  const [message, setMessage] = useState('Loading face detection models...');
  const [blinkCount, setBlinkCount] = useState(0);
  const [faceStatus, setFaceStatus] = useState<any>(null);
  const [capturedImage, setCapturedImage] = useState<string | null>(null);
  const [capturedDescriptor, setCapturedDescriptor] = useState<number[] | null>(null);
  const [error, setError] = useState('');

  const requiredBlinks = 3;
  const earThreshold = 0.25;
  const blinkCountRef = useRef(0);
  const wasBlinkingRef = useRef(false);

  // Check existing face registration status
  useEffect(() => {
    if (employeeId) {
      api.get(`/attendance/face-status/${employeeId}`).then(r => {
        setFaceStatus(r.data);
      }).catch(() => {});
    }
  }, [employeeId]);

  // Load face-api models
  useEffect(() => {
    if (Platform.OS !== 'web') {
      setStep('error');
      setError('Face registration is only available on web browser');
      return;
    }

    const loadModels = async () => {
      try {
        // Wait for face-api.js to be available from CDN
        let attempts = 0;
        while (typeof faceapi === 'undefined' && attempts < 30) {
          await new Promise(r => setTimeout(r, 500));
          attempts++;
        }
        if (typeof faceapi === 'undefined') {
          throw new Error('Face detection library not loaded');
        }

        setMessage('Loading face detection models...');
        await faceapi.nets.ssdMobilenetv1.loadFromUri(MODEL_URL);
        await faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL);
        await faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL);
        setStep('ready');
        setMessage('Models loaded. Tap "Start Camera" to begin.');
      } catch (e: any) {
        setStep('error');
        setError(e.message || 'Failed to load face detection');
      }
    };
    loadModels();

    return () => {
      stopCamera();
    };
  }, []);

  const stopCamera = () => {
    if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop());
      streamRef.current = null;
    }
  };

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: 480, height: 360 },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      blinkCountRef.current = 0;
      wasBlinkingRef.current = false;
      setBlinkCount(0);
      setStep('detecting');
      setMessage('Position your face in the frame');
      detectLoop();
    } catch (e: any) {
      setStep('error');
      setError('Camera access denied. Please allow camera permission.');
    }
  };

  // Eye Aspect Ratio for blink detection
  const getEAR = (landmarks: any, eyeIndices: number[]) => {
    const pts = eyeIndices.map(i => landmarks.positions[i]);
    const v1 = Math.hypot(pts[1].x - pts[5].x, pts[1].y - pts[5].y);
    const v2 = Math.hypot(pts[2].x - pts[4].x, pts[2].y - pts[4].y);
    const h = Math.hypot(pts[0].x - pts[3].x, pts[0].y - pts[3].y);
    return (v1 + v2) / (2.0 * h);
  };

  const detectLoop = async () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;

    if (video.readyState < 2) {
      animFrameRef.current = requestAnimationFrame(detectLoop);
      return;
    }

    const detection = await faceapi
      .detectSingleFace(video)
      .withFaceLandmarks()
      .withFaceDescriptor();

    const ctx = canvas.getContext('2d')!;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (detection) {
      // Draw face box
      const box = detection.detection.box;
      ctx.strokeStyle = Colors.success;
      ctx.lineWidth = 3;
      ctx.strokeRect(box.x, box.y, box.width, box.height);

      // Check blinks
      const leftEAR = getEAR(detection.landmarks, [36, 37, 38, 39, 40, 41]);
      const rightEAR = getEAR(detection.landmarks, [42, 43, 44, 45, 46, 47]);
      const avgEAR = (leftEAR + rightEAR) / 2;

      if (avgEAR < earThreshold) {
        if (!wasBlinkingRef.current) {
          wasBlinkingRef.current = true;
          blinkCountRef.current += 1;
          setBlinkCount(blinkCountRef.current);
        }
      } else {
        wasBlinkingRef.current = false;
      }

      if (blinkCountRef.current >= requiredBlinks) {
        // Liveness verified — capture reference
        setStep('capturing');
        setMessage('Liveness verified! Capturing your face...');

        // Capture frame as image
        const captureCanvas = document.createElement('canvas');
        captureCanvas.width = video.videoWidth;
        captureCanvas.height = video.videoHeight;
        const cctx = captureCanvas.getContext('2d')!;
        cctx.drawImage(video, 0, 0);
        const imageData = captureCanvas.toDataURL('image/jpeg', 0.8);

        setCapturedImage(imageData);
        setCapturedDescriptor(Array.from(detection.descriptor));
        stopCamera();
        setStep('preview');
        setMessage('Face captured successfully! Review and submit.');
        return;
      }

      setStep('blink_check');
      setMessage(`Blink your eyes (${blinkCountRef.current}/${requiredBlinks})`);
    } else {
      ctx.fillStyle = 'rgba(244,67,54,0.1)';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      setMessage('No face detected - look at the camera');
    }

    animFrameRef.current = requestAnimationFrame(detectLoop);
  };

  const submitRegistration = async () => {
    if (!capturedDescriptor || !capturedImage) return;
    setStep('submitting');
    setMessage('Submitting for HR approval...');
    try {
      await api.post('/attendance/face-register', {
        employee_id: employeeId,
        face_descriptor: capturedDescriptor,
        reference_image: capturedImage,
      });
      setStep('done');
      setMessage('Face registration submitted! Awaiting HR approval.');
    } catch (e: any) {
      setStep('error');
      setError(e?.response?.data?.detail || 'Submission failed');
    }
  };

  const retryCapture = () => {
    setCapturedImage(null);
    setCapturedDescriptor(null);
    blinkCountRef.current = 0;
    setBlinkCount(0);
    setStep('ready');
    setMessage('Tap "Start Camera" to begin again.');
  };

  if (faceStatus?.status === 'approved') {
    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.center}>
        <View style={styles.statusCard}>
          <View style={[styles.statusIcon, { backgroundColor: '#E8F5E9' }]}>
            <Ionicons name="checkmark-circle" size={48} color={Colors.success} />
          </View>
          <Text style={styles.statusTitle}>Face Already Registered</Text>
          <Text style={styles.statusText}>
            Your face is verified and approved. You can use face check-in.
          </Text>
          <TouchableOpacity style={styles.btnSecondary} onPress={retryCapture} data-testid="re-register-btn">
            <Text style={styles.btnSecondaryText}>Re-register Face</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.btnOutline} onPress={() => router.back()} data-testid="back-btn">
            <Text style={styles.btnOutlineText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  if (faceStatus?.status === 'pending') {
    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.center}>
        <View style={styles.statusCard}>
          <View style={[styles.statusIcon, { backgroundColor: '#FFF3E0' }]}>
            <Ionicons name="time" size={48} color={Colors.pending} />
          </View>
          <Text style={styles.statusTitle}>Pending HR Approval</Text>
          <Text style={styles.statusText}>
            Your face registration is being reviewed by HR. Please wait for approval.
          </Text>
          <TouchableOpacity style={styles.btnSecondary} onPress={retryCapture} data-testid="re-register-pending-btn">
            <Text style={styles.btnSecondaryText}>Re-submit Registration</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.btnOutline} onPress={() => router.back()} data-testid="back-pending-btn">
            <Text style={styles.btnOutlineText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} data-testid="face-register-back">
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Face Registration</Text>
        <View style={{ width: 24 }} />
      </View>

      {/* Instructions */}
      <View style={styles.instructionCard}>
        <Ionicons name="shield-checkmark" size={28} color={Colors.primary} />
        <Text style={styles.instructionTitle}>Liveness Verification</Text>
        <Text style={styles.instructionText}>
          Like banking KYC, you need to verify your identity by blinking your eyes {requiredBlinks} times while looking at the camera.
        </Text>
      </View>

      {/* Camera area */}
      {Platform.OS === 'web' && (
        <View style={styles.cameraContainer}>
          {(step === 'loading' || step === 'ready' || step === 'detecting' || step === 'blink_check' || step === 'capturing') && (
            <View style={styles.cameraWrapper} data-testid="camera-wrapper">
              <video
                ref={(el: any) => { videoRef.current = el; }}
                style={{
                  width: '100%',
                  maxWidth: 480,
                  borderRadius: 16,
                  transform: 'scaleX(-1)',
                  display: step === 'loading' || step === 'ready' ? 'none' : 'block',
                }}
                playsInline
                muted
              />
              <canvas
                ref={(el: any) => { canvasRef.current = el; }}
                style={{
                  position: 'absolute',
                  top: 0,
                  left: 0,
                  width: '100%',
                  maxWidth: 480,
                  borderRadius: 16,
                  transform: 'scaleX(-1)',
                  pointerEvents: 'none',
                  display: step === 'loading' || step === 'ready' ? 'none' : 'block',
                }}
              />
            </View>
          )}

          {/* Preview captured image */}
          {step === 'preview' && capturedImage && (
            <View style={styles.previewContainer} data-testid="face-preview">
              <img
                src={capturedImage}
                style={{
                  width: '100%',
                  maxWidth: 480,
                  borderRadius: 16,
                  transform: 'scaleX(-1)',
                }}
              />
            </View>
          )}
        </View>
      )}

      {/* Status message */}
      <View style={styles.messageBox}>
        {(step === 'loading' || step === 'submitting') && (
          <ActivityIndicator size="small" color={Colors.primary} style={{ marginBottom: 8 }} />
        )}
        <Text style={[
          styles.messageText,
          step === 'error' && { color: Colors.error },
          step === 'done' && { color: Colors.success },
        ]}>
          {step === 'error' ? error : message}
        </Text>

        {/* Blink progress */}
        {(step === 'blink_check' || step === 'detecting') && (
          <View style={styles.blinkProgress}>
            {Array.from({ length: requiredBlinks }).map((_, i) => (
              <View
                key={i}
                style={[
                  styles.blinkDot,
                  i < blinkCount && styles.blinkDotActive,
                ]}
              />
            ))}
          </View>
        )}
      </View>

      {/* Action buttons */}
      <View style={styles.actionButtons}>
        {step === 'ready' && (
          <TouchableOpacity style={styles.btnPrimary} onPress={startCamera} data-testid="start-camera-btn">
            <Ionicons name="camera" size={20} color="#fff" />
            <Text style={styles.btnPrimaryText}>Start Camera</Text>
          </TouchableOpacity>
        )}

        {step === 'preview' && (
          <>
            <TouchableOpacity style={styles.btnPrimary} onPress={submitRegistration} data-testid="submit-face-btn">
              <Ionicons name="cloud-upload" size={20} color="#fff" />
              <Text style={styles.btnPrimaryText}>Submit for Approval</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.btnSecondary} onPress={retryCapture} data-testid="retry-capture-btn">
              <Text style={styles.btnSecondaryText}>Retake</Text>
            </TouchableOpacity>
          </>
        )}

        {step === 'done' && (
          <TouchableOpacity style={styles.btnPrimary} onPress={() => router.back()} data-testid="done-back-btn">
            <Text style={styles.btnPrimaryText}>Back to Attendance</Text>
          </TouchableOpacity>
        )}

        {step === 'error' && (
          <TouchableOpacity style={styles.btnSecondary} onPress={retryCapture} data-testid="retry-error-btn">
            <Text style={styles.btnSecondaryText}>Try Again</Text>
          </TouchableOpacity>
        )}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flexGrow: 1, justifyContent: 'center', alignItems: 'center', padding: 20 },
  scrollContent: { paddingBottom: 40 },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    padding: 16, paddingTop: 20, backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  instructionCard: {
    backgroundColor: Colors.cardBackground, margin: 16, padding: 20,
    borderRadius: 16, alignItems: 'center', gap: 8,
    borderWidth: 1, borderColor: Colors.border,
  },
  instructionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  instructionText: {
    fontSize: 14, color: Colors.textSecondary, textAlign: 'center', lineHeight: 20,
  },
  cameraContainer: { alignItems: 'center', marginHorizontal: 16 },
  cameraWrapper: { position: 'relative' as any, width: '100%', maxWidth: 480 },
  previewContainer: { width: '100%', maxWidth: 480 },
  messageBox: {
    alignItems: 'center', marginVertical: 16, marginHorizontal: 16,
    padding: 16, backgroundColor: Colors.cardBackground, borderRadius: 12,
    borderWidth: 1, borderColor: Colors.border,
  },
  messageText: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary, textAlign: 'center' },
  blinkProgress: { flexDirection: 'row', gap: 12, marginTop: 12 },
  blinkDot: {
    width: 20, height: 20, borderRadius: 10,
    backgroundColor: Colors.border, borderWidth: 2, borderColor: Colors.dustyLavender,
  },
  blinkDotActive: { backgroundColor: Colors.success, borderColor: Colors.success },
  actionButtons: { alignItems: 'center', gap: 12, marginHorizontal: 16 },
  btnPrimary: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8,
    backgroundColor: Colors.primary, paddingVertical: 14, paddingHorizontal: 32,
    borderRadius: 12, width: '100%', maxWidth: 400,
  },
  btnPrimaryText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  btnSecondary: {
    paddingVertical: 12, paddingHorizontal: 32, borderRadius: 12,
    backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.primary,
    width: '100%', maxWidth: 400, alignItems: 'center',
  },
  btnSecondaryText: { color: Colors.primary, fontSize: 15, fontWeight: '600' },
  btnOutline: {
    paddingVertical: 12, paddingHorizontal: 32, borderRadius: 12,
    marginTop: 8, width: '100%', maxWidth: 400, alignItems: 'center',
  },
  btnOutlineText: { color: Colors.textSecondary, fontSize: 15, fontWeight: '500' },
  statusCard: {
    backgroundColor: Colors.cardBackground, padding: 32, borderRadius: 20,
    alignItems: 'center', gap: 12, maxWidth: 400, width: '100%',
    borderWidth: 1, borderColor: Colors.border,
  },
  statusIcon: { width: 80, height: 80, borderRadius: 40, justifyContent: 'center', alignItems: 'center' },
  statusTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  statusText: { fontSize: 14, color: Colors.textSecondary, textAlign: 'center', lineHeight: 20 },
});
