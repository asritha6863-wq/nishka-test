/**
 * pt.462 — Voice for Nishka AI: tap the mic → record → transcribe (backend, OpenAI gpt-4o-mini-transcribe) →
 * the caller sends the question → the answer is spoken back (backend TTS, token-signed mp3 URL).
 * State machine: idle | listening | transcribing | speaking. The mic is never open while the assistant speaks.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import {
  RecordingPresets, createAudioPlayer, getRecordingPermissionsAsync, requestRecordingPermissionsAsync,
  setAudioModeAsync, useAudioRecorder, useAudioRecorderState,
} from 'expo-audio';
import { api } from '../services/api';

export type VoiceState = 'idle' | 'listening' | 'transcribing' | 'speaking';

const SILENCE_MS = 2200;       // pause that ends a spoken question (after speech was heard)
const ARM_IGNORE_MS = 400;     // ignore metering right after record()
const MAX_TURN_MS = 60000;     // watchdog — never stay in listening
const player = createAudioPlayer(null, { updateInterval: 250 });

const backendBase = () => String(api.defaults.baseURL || '').replace(/\/api\/?$/, '');

export function useAssistantVoice(onTranscript: (text: string) => void) {
  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, isMeteringEnabled: true });
  const rec = useAudioRecorderState(recorder, 100);
  const [state, setState] = useState<VoiceState>('idle');
  const [error, setError] = useState<string | null>(null);
  const stateRef = useRef<VoiceState>('idle');
  const preparing = useRef(false);
  const turn = useRef(0);
  const armedAt = useRef(0);
  const floor = useRef<number | null>(null);
  const samples = useRef<number[]>([]);
  const heardSpeech = useRef(false);
  const lastLoud = useRef(0);
  const watchdog = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopRef = useRef<() => Promise<void>>(async () => {});

  const go = (s: VoiceState) => { stateRef.current = s; setState(s); };

  useEffect(() => { setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false }).catch(() => {}); }, []);

  // silence detection — only when metering is a real number (web gives undefined → tap to stop)
  useEffect(() => {
    if (stateRef.current !== 'listening' || typeof rec.metering !== 'number') return;
    const now = Date.now();
    if (now - armedAt.current < ARM_IGNORE_MS) return;
    // noise floor = running minimum of what the mic hears (adapts even if the user starts talking at once)
    samples.current.push(rec.metering);
    const minSeen = Math.min(...samples.current.slice(-80));
    floor.current = floor.current === null ? minSeen : Math.min(floor.current, minSeen);
    if (now - armedAt.current < ARM_IGNORE_MS + 500) return;   // ~0.5 s of calibration first
    const gate = Math.max(floor.current + 12, -55);
    if (rec.metering > gate) { heardSpeech.current = true; lastLoud.current = now; }
    else if (heardSpeech.current && now - lastLoud.current > SILENCE_MS) { void stopRef.current(); }
  }, [rec.metering]);

  const stopPlayback = useCallback(() => {
    try { player.pause(); } catch {}
    if (stateRef.current === 'speaking') go('idle');
  }, []);

  const stop = useCallback(async () => {
    if (stateRef.current !== 'listening') return;
    if (watchdog.current) { clearTimeout(watchdog.current); watchdog.current = null; }
    const myTurn = ++turn.current;
    go('transcribing');
    try {
      await recorder.stop();
      await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false }).catch(() => {});
      const uri = recorder.uri;
      if (!uri) throw new Error('No recording was captured');
      const form = new FormData();
      if (Platform.OS === 'web') {
        const blob = await (await fetch(uri)).blob();
        if (blob.size < 2048) { setError('Too short — hold the mic and speak your question'); go('idle'); return; }
        form.append('audio', blob, 'question.webm');
      } else {
        const { File } = await import('expo-file-system');
        const f = new File(uri);
        if ((f.size || 0) < 2048) { setError('Too short — tap the mic and speak your question'); go('idle'); return; }
        form.append('audio', f as any, 'question.m4a');
      }
      form.append('language', 'en');
      const res = await fetch(`${backendBase()}/api/ai/voice/transcribe`, { method: 'POST', body: form });
      const data = await res.json().catch(() => ({}));
      if (myTurn !== turn.current) return;
      if (!res.ok) throw new Error(data.detail || `Transcription failed (${res.status})`);
      const text = String(data.text || '').trim();
      if (!text) { setError("Didn't catch that — please try again"); go('idle'); return; }
      go('idle');
      onTranscript(text);
    } catch (e: any) {
      setError(e?.message || 'Could not understand the recording');
      go('idle');
    }
  }, [recorder, onTranscript]);
  stopRef.current = stop;

  const start = useCallback(async () => {
    if (preparing.current || stateRef.current === 'listening') return;
    preparing.current = true;
    setError(null);
    try {
      stopPlayback();
      let perm = await getRecordingPermissionsAsync();
      if (!perm.granted) perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) { setError('Microphone permission is needed to ask by voice'); return; }
      await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      armedAt.current = Date.now(); floor.current = null; samples.current = []; heardSpeech.current = false; lastLoud.current = Date.now();
      go('listening');
      watchdog.current = setTimeout(() => { void stopRef.current(); }, MAX_TURN_MS);
    } catch (e: any) {
      setError(e?.message || 'Could not start the microphone');
      go('idle');
    } finally { preparing.current = false; }
  }, [recorder, stopPlayback]);

  const toggle = useCallback(() => { if (stateRef.current === 'listening') void stop(); else void start(); }, [start, stop]);

  const speak = useCallback(async (text: string) => {
    if (!text?.trim()) return;
    setError(null);
    try {
      stopPlayback();
      const r = await api.post('/ai/voice/speak', { text }, { timeout: 60000 });
      const url = `${backendBase()}${r.data.url}`;
      await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: false }).catch(() => {});
      player.replace({ uri: url });
      go('speaking');
      player.play();
      await new Promise<void>((resolve) => {
        const sub = player.addListener('playbackStatusUpdate', (st: any) => {
          if (st.didJustFinish || (!st.playing && st.currentTime > 0 && st.duration > 0 && st.currentTime >= st.duration - 0.05)) { sub.remove(); resolve(); }
        });
        setTimeout(() => { try { sub.remove(); } catch {} resolve(); }, 120000);
      });
    } catch (e: any) {
      setError(e?.response?.data?.detail || e?.message || 'Could not play the answer');
    } finally { if (stateRef.current === 'speaking') go('idle'); }
  }, [stopPlayback]);

  useEffect(() => () => {
    if (watchdog.current) clearTimeout(watchdog.current);
    try { if (recorder.isRecording) recorder.stop().catch(() => {}); } catch {}
    try { player.pause(); } catch {}
  }, [recorder]);

  return { state, error, clearError: () => setError(null), toggle, stop, speak, stopPlayback, metering: rec.metering };
}
