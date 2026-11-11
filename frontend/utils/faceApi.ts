// pt.502 — face-api.js is loaded on demand (the static web build has no <script> tag for it, so face registration said
// "Face detection library not loaded"). One shared promise; a failed download can be retried.
import { Platform } from 'react-native';

export const FACE_MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.14/model';
const SRC = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.14/dist/face-api.js';
let pending: Promise<any> | null = null;

export function loadFaceApi(): Promise<any> {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return Promise.reject(new Error('Face registration works in the web browser'));
  const w = window as any;
  if (w.faceapi) return Promise.resolve(w.faceapi);
  if (!pending) {
    pending = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = SRC;
      s.async = true;
      s.onload = () => (w.faceapi ? resolve(w.faceapi) : reject(new Error('Face detection library not loaded')));
      s.onerror = () => reject(new Error('Could not download the face detection library — check the internet connection and tap Try Again'));
      document.head.appendChild(s);
    }).catch((e) => { pending = null; throw e; });
  }
  return pending;
}

export async function loadFaceModels(): Promise<any> {
  const fa = await loadFaceApi();
  if (!fa.nets.ssdMobilenetv1.isLoaded) {
    await fa.nets.ssdMobilenetv1.loadFromUri(FACE_MODEL_URL);
    await fa.nets.faceLandmark68Net.loadFromUri(FACE_MODEL_URL);
    await fa.nets.faceRecognitionNet.loadFromUri(FACE_MODEL_URL);
  }
  return fa;
}
