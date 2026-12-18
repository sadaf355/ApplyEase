import { AlertCircle, Mic, MicOff, Volume2 } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useVoice } from '../lib/VoiceContext';

export default function VoiceControl({ onTranscript, hotkey = false, showConfirm = false }: { onTranscript?: (text: string) => void; hotkey?: boolean; showConfirm?: boolean }) {
  const v = useVoice();
  const last = useRef('');
  // Always call the latest handler (it may depend on fresh state, e.g. "voice confirmation armed").
  const handler = useRef(onTranscript);
  handler.current = onTranscript;

  useEffect(() => {
    // The transcript is cleared at the start of each utterance, so saying "next" twice works.
    if (!v.transcript) { last.current = ''; return; }
    if (v.transcript === last.current) return;
    last.current = v.transcript;
    if (v.status === 'heard') handler.current?.(v.transcript);
  }, [v.transcript, v.status]);

  const start = () => v.start();
  const stop = () => v.stop();

  useEffect(() => {
    if (!hotkey) return;
    const down = (e: KeyboardEvent) => { if (e.altKey && e.key.toLowerCase() === 'v' && !v.listening) { e.preventDefault(); start(); } };
    const up = (e: KeyboardEvent) => { if (e.altKey && e.key.toLowerCase() === 'v' && v.listening) { e.preventDefault(); stop(); } };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => { window.removeEventListener('keydown', down); window.removeEventListener('keyup', up); };
  }, [hotkey, v.listening]);

  if (!v.enabled) {
    return (
      <section className="voice-control" aria-label="Voice input">
        <div className="voice-main">
          <div><strong>Voice input is off</strong><span>Turn it on to dictate answers or use voice commands.</span></div>
          <button type="button" className="btn secondary" onClick={() => v.setEnabled(true)}>Turn voice on</button>
        </div>
      </section>
    );
  }

  return (
    <section className={'voice-control ' + (v.listening ? 'listening' : '')} aria-label="Voice input">
      <div className="voice-main">
        <button
          type="button"
          className={'voice-button ' + (v.listening ? 'active' : '')}
          onPointerDown={start}
          onPointerUp={stop}
          onPointerCancel={stop}
          onPointerLeave={() => { if (v.listening) stop(); }}
          onKeyDown={(e) => { if ((e.key === ' ' || e.key === 'Enter') && !v.listening) { e.preventDefault(); start(); } }}
          onKeyUp={(e) => { if ((e.key === ' ' || e.key === 'Enter') && v.listening) { e.preventDefault(); stop(); } }}
          aria-label={v.listening ? 'Release to stop listening' : 'Hold to speak'}
        >{v.listening ? <MicOff /> : <Mic />}</button>
        <div>
          <strong>{v.listening ? 'Listening' : v.status === 'heard' ? 'Heard' : v.status === 'confirming' ? 'Please confirm' : v.status === 'not-understood' ? 'Not understood' : 'Voice input'}</strong>
          <span>{v.listening ? 'Hold the button while you speak.' : 'Hold the microphone to speak.'}</span>
        </div>
        <span className="voice-status">{v.supported ? 'Available' : 'Keyboard fallback'}</span>
      </div>
      {v.transcript && <div className="voice-transcript"><Volume2 size={15} /><span>“{v.transcript}”</span></div>}
      {v.pending && showConfirm && (
        <div className="voice-confirm" role="group" aria-label="Confirm what you said">
          <span>Did you say “{v.pending}”?</span>
          <button type="button" className="btn secondary" onClick={v.confirmPending}>Yes, use it</button>
          <button type="button" className="btn secondary" onClick={v.rejectPending}>No, discard</button>
        </div>
      )}
      {v.status === 'not-understood' && !v.error && <div className="voice-error" role="status"><AlertCircle size={15} />Not understood. Please try again.</div>}
      {v.error && <div className="voice-error" role="alert"><AlertCircle size={15} />{v.error}</div>}
    </section>
  );
}
