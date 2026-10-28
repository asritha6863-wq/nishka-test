import { useRef, useState } from 'react';
import { Platform } from 'react-native';
import { attendanceAPI } from '../../services/api';
import { getFreshLocation, getCurrentLocation } from '../LocationGate';

declare const faceapi: any;
const MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.14/model';

export type SelfieStep = 'camera' | 'matching' | 'done';

// Fresh GPS fix at tap time; falls back to the last known fix, throws a friendly error when none
export const getGPS = async (): Promise<{ latitude: number; longitude: number }> => {
  try {
    return await getFreshLocation();
  } catch (e: any) {
    const loc = getCurrentLocation();
    if (loc) return { latitude: loc.latitude, longitude: loc.longitude };
    throw new Error(e?.message || 'Location access is required to punch in. Please enable GPS.');
  }
};

type Opts = { employeeId?: string; enabled: boolean; disabledReason?: string; needSelfie: boolean; onDone: () => Promise<any> | void };

/** pt.448 — one punch-in / punch-out flow (GPS + selfie / face match when required) shared by the Attendance screen and the home card. */
export function usePunch({ employeeId, enabled, disabledReason, needSelfie, onDone }: Opts) {
  const [checkingIn, setCheckingIn] = useState(false);
  const [checkingOut, setCheckingOut] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [showSelfieModal, setShowSelfieModal] = useState(false);
  const [selfieStep, setSelfieStep] = useState<SelfieStep>('camera');
  const selfieVideoRef = useRef<HTMLVideoElement | null>(null);
  const selfieStreamRef = useRef<MediaStream | null>(null);

  const stopSelfieCamera = () => {
    selfieStreamRef.current?.getTracks().forEach((t) => t.stop());
    selfieStreamRef.current = null;
  };
  const closeSelfie = () => { stopSelfieCamera(); setShowSelfieModal(false); };

  const openSelfieModal = async () => {
    setShowSelfieModal(true); setSelfieStep('camera'); setActionError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: 480, height: 360 } });
      selfieStreamRef.current = stream;
      setTimeout(() => { if (selfieVideoRef.current) { selfieVideoRef.current.srcObject = stream; selfieVideoRef.current.play(); } }, 300);
    } catch {
      setActionError('Camera access denied'); setShowSelfieModal(false);
    }
  };

  const doCheckInWithFace = async () => {
    setSelfieStep('matching');
    try {
      const video = selfieVideoRef.current;
      if (!video || typeof faceapi === 'undefined') throw new Error('Camera not ready');
      if (!faceapi.nets.ssdMobilenetv1.isLoaded) {
        await faceapi.nets.ssdMobilenetv1.loadFromUri(MODEL_URL);
        await faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL);
        await faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL);
      }
      const detection = await faceapi.detectSingleFace(video).withFaceLandmarks().withFaceDescriptor();
      if (!detection) { setActionError('No face detected. Please look at the camera and try again.'); setSelfieStep('camera'); return; }
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth; canvas.height = video.videoHeight;
      canvas.getContext('2d')!.drawImage(video, 0, 0);
      const selfieImage = canvas.toDataURL('image/jpeg', 0.6);
      closeSelfie();
      setCheckingIn(true);
      const gps = await getGPS();
      await attendanceAPI.checkIn({ employee_id: employeeId!, ...gps, face_descriptor: Array.from(detection.descriptor), selfie_image: selfieImage });
      await onDone();
      setSelfieStep('done');
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || error?.message || 'Check-in failed');
    } finally {
      setCheckingIn(false); stopSelfieCamera();
    }
  };

  const handleCheckIn = async () => {
    if (!employeeId) return;
    setActionError(null);
    if (!enabled) { setActionError(disabledReason || 'Mobile punch-in is not enabled for your account.'); return; }
    if (needSelfie && Platform.OS === 'web') { openSelfieModal(); return; }
    setCheckingIn(true);
    try {
      const gps = await getGPS();
      await attendanceAPI.checkIn({ employee_id: employeeId, ...gps });
      await onDone();
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || error?.message || 'Check-in failed');
    } finally { setCheckingIn(false); }
  };

  const handleCheckOut = async () => {
    if (!employeeId) return;
    setCheckingOut(true); setActionError(null);
    try {
      const gps = await getGPS().catch(() => ({} as any));
      await attendanceAPI.checkOut({ employee_id: employeeId, ...gps });
      await onDone();
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || 'Check-out failed');
    } finally { setCheckingOut(false); }
  };

  return { checkingIn, checkingOut, actionError, setActionError, showSelfieModal, selfieStep, selfieVideoRef, handleCheckIn, handleCheckOut, doCheckInWithFace, closeSelfie, stopSelfieCamera };
}
