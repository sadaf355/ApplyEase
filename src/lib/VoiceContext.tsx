import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAnnounce } from '../components/Announcer';
import { KEYS } from './storage';
import { isSubmitPhrase, parseYesNo } from './voiceGrammar';

export type VoiceStatus = 'idle' | 'listening' | 'heard' | 'not-understood' | 'confirming';

type VoiceState = {
  supported: boolean;
  enabled: boolean;
  setEnabled: (value: boolean) => void;
  listening: boolean;
  transcript: string;
  status: VoiceStatus;
  error: string;
  /** A low-confidence phrase waiting for "yes" or "no". Never set for submit phrases. */
  pending: string | null;
  start: () => void;
  stop: () => void;
  clear: () => void;
  confirmPending: () => void;
  rejectPending: () => void;
};

const VoiceContext = createContext<VoiceState | null>(null);
const LOW_CONFIDENCE = 0.75;
const PENDING_TIMEOUT_MS = 20000;

const readEnabled = (): boolean => {
  try { return localStorage.getItem(KEYS.voice) !== 'off'; } catch { return true; }
};
const writeEnabled = (value: boolean) => {
  try { localStorage.setItem(KEYS.voice, value ? 'on' : 'off'); } catch { /* private mode: keep the in-memory value */ }
};

export function VoiceProvider({ children }: { children: ReactNode }) {
  // Spoken-state announcements live here (once), not in every VoiceControl on the page.
  const announce = useAnnounce();
  const Recognition = typeof window !== 'undefined' ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition : undefined;
  const supported = !!Recognition;
  const [enabled, setEnabledState] = useState(readEnabled);
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [status, setStatus] = useState<VoiceStatus>('idle');
  const [error, setError] = useState('');
  const [pending, setPending] = useState<string | null>(null);
  const recognition = useRef<any>(null);
  const pendingRef = useRef<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const clearPending = useCallback(() => {
    clearTimeout(timer.current);
    pendingRef.current = null;
    setPending(null);
  }, []);

  const accept = useCallback((text: string) => {
    setTranscript(text);
    setStatus('heard');
    announce(`Heard: ${text}`);
  }, [announce]);

  const confirmPending = useCallback(() => {
    const text = pendingRef.current;
    if (!text) return;
    clearPending();
    accept(text);
  }, [accept, clearPending]);

  const rejectPending = useCallback(() => {
    if (!pendingRef.current) return;
    clearPending();
    setStatus('idle');
    announce('Okay, discarded. Please say it again.');
  }, [announce, clearPending]);

  const hold = useCallback((text: string) => {
    clearTimeout(timer.current);
    pendingRef.current = text;
    setPending(text);
    setStatus('confirming');
    announce(`Did you say: ${text}? Say yes or no, or use the buttons.`, 'assertive');
    timer.current = setTimeout(() => {
      if (pendingRef.current !== text) return;
      clearPending();
      setStatus('idle');
      announce('Voice confirmation timed out. Nothing was done.');
    }, PENDING_TIMEOUT_MS);
  }, [announce, clearPending]);

  const handleResult = useCallback((text: string, confidence: number) => {
    if (pendingRef.current) {
      const answer = parseYesNo(text);
      if (answer === 'yes') { confirmPending(); return; }
      if (answer === 'no') { rejectPending(); return; }
      clearPending(); // anything else is a fresh utterance
    }
    if (!text) {
      setStatus('not-understood');
      announce('Not understood', 'assertive');
      return;
    }
    const lowConfidence = confidence > 0 && confidence < LOW_CONFIDENCE;
    if (!lowConfidence) { accept(text); return; }
    if (isSubmitPhrase(text)) {
      setStatus('not-understood');
      announce('I did not catch that clearly. Nothing was submitted. Please say it again.', 'assertive');
      return;
    }
    hold(text);
  }, [accept, announce, clearPending, confirmPending, hold, rejectPending]);

  const stop = useCallback(() => {
    try { recognition.current?.stop(); } catch { /* already stopped */ }
  }, []);

  const start = useCallback(() => {
    if (!enabled) return;
    if (!Recognition) {
      const message = 'Voice recognition is not available in this browser. Keyboard input remains available.';
      setError(message);
      setStatus('not-understood');
      announce(message, 'assertive');
      return;
    }
    try { recognition.current?.abort(); } catch { /* nothing running */ }
    setError('');
    setTranscript('');
    setStatus('listening');
    const r = new Recognition();
    r.lang = (typeof navigator !== 'undefined' && navigator.language) || 'en-US';
    r.interimResults = false;
    r.maxAlternatives = 1;
    r.continuous = false;
    r.onstart = () => { setListening(true); setStatus('listening'); announce('Listening'); };
    r.onresult = (e: any) => {
      const result = e.results?.[0]?.[0];
      handleResult(String(result?.transcript || '').trim(), Number(result?.confidence ?? 0));
    };
    r.onerror = (e: any) => {
      const message = e.error === 'not-allowed' ? 'Microphone permission was not granted.' : `Voice recognition could not complete (${e.error}).`;
      setError(message);
      setStatus('not-understood');
      announce(message, 'assertive');
    };
    r.onend = () => {
      setListening(false);
      setStatus((s) => (s === 'listening' ? 'idle' : s));
    };
    recognition.current = r;
    try { r.start(); } catch { setListening(false); }
  }, [Recognition, announce, enabled, handleResult]);

  const clear = useCallback(() => {
    setTranscript('');
    setStatus('idle');
    clearPending();
  }, [clearPending]);

  const setEnabled = useCallback((value: boolean) => {
    setEnabledState(value);
    writeEnabled(value);
    if (!value) {
      try { recognition.current?.abort(); } catch { /* nothing running */ }
      clearPending();
      setListening(false);
      setTranscript('');
      setStatus('idle');
    }
    announce(value ? 'Voice commands turned on.' : 'Voice commands turned off.');
  }, [announce, clearPending]);

  useEffect(() => () => {
    clearTimeout(timer.current);
    try { recognition.current?.abort(); } catch { /* nothing running */ }
  }, []);

  const value = useMemo<VoiceState>(
    () => ({ supported, enabled, setEnabled, listening, transcript, status, error, pending, start, stop, clear, confirmPending, rejectPending }),
    [supported, enabled, setEnabled, listening, transcript, status, error, pending, start, stop, clear, confirmPending, rejectPending],
  );
  return <VoiceContext.Provider value={value}>{children}</VoiceContext.Provider>;
}

export function useVoice(): VoiceState {
  const value = useContext(VoiceContext);
  if (!value) throw new Error('useVoice must be used inside VoiceProvider');
  return value;
}
