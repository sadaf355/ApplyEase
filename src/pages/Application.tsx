import { ArrowLeft, ArrowRight, LockKeyhole, Mic, Save, ShieldCheck } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { useAnnounce } from '../components/Announcer';
import ErrorSummary from '../components/ErrorSummary';
import ResumeUpload from '../components/ResumeUpload';
import VoiceControl from '../components/VoiceControl';
import { ApplicationRoute, useApplication } from '../lib/ApplicationContext';
import { useShortcutAction } from '../lib/KeyboardShortcutsContext';
import { isVoiceCommand, normalizeSpeech } from '../lib/voiceGrammar';
import { AnswerMap, fileIdKey, getWizardSteps, parseStep, validateAnswer } from '../lib/wizard';

function StepRouter() {
  const { step } = useParams();
  const { job } = useApplication();
  const steps = getWizardSteps(job);
  const n = parseStep(step, steps);
  if (n === null) return <Navigate to={`/apply/${job.id}/1`} replace />;
  return <StepView key={n} step={n} />;
}

function StepView({ step }: { step: number }) {
  const nav = useNavigate();
  const announce = useAnnounce();
  const app = useApplication();
  const steps = getWizardSteps(app.job);
  const total = steps.length;
  const current = steps[step - 1];
  const [value, setValueRaw] = useState(app.answers[current.key] || '');
  const [error, setError] = useState('');
  // Resuming in a new browser: the saved answer arrives from the server after the first render.
  // Adopt it unless the person has already started typing, so it is never overwritten by an empty field.
  const edited = useRef(false);
  const setValue = useCallback((next: string | ((previous: string) => string)) => {
    edited.current = true;
    setValueRaw(next);
  }, []);
  const stored = app.answers[current.key] || '';
  useEffect(() => {
    if (!edited.current) setValueRaw(stored);
  }, [stored]);
  // File questions also carry the id of the uploaded file under a companion key.
  const fileKey = fileIdKey(current.key);
  const [fileId, setFileId] = useState(app.answers[fileKey] || '');
  const storedFileId = app.answers[fileKey] || '';
  useEffect(() => {
    if (!edited.current) setFileId(storedFileId);
  }, [storedFileId]);
  const patch = (v: string): AnswerMap => (current.type === 'file' ? { [current.key]: v, [fileKey]: fileId } : { [current.key]: v });
  const [replaceNextDictation, setReplaceNextDictation] = useState(false);
  const latest = useRef({ value, app, patch });
  latest.current = { value, app, patch };

  useEffect(() => {
    announce(`Step ${step} of ${total}. ${current.label}`);
  }, [step, total, current.label, announce]);

  useEffect(() => {
    if (value === (app.answers[current.key] || '') && (current.type !== 'file' || fileId === (app.answers[fileKey] || ''))) return;
    const t = setTimeout(() => app.commit(patch(value)), 500);
    return () => clearTimeout(t);
  }, [value, fileId, app, current.key, current.type, fileKey]);

  useEffect(() => {
    const flush = () => {
      const { value: v, app: a, patch: p } = latest.current;
      const changes = p(v);
      if (Object.entries(changes).some(([k, x]) => x !== (a.answers[k] || ''))) a.commit(changes);
    };
    window.addEventListener('pagehide', flush);
    return () => { window.removeEventListener('pagehide', flush); flush(); };
  }, []);

  const focusAnswer = useCallback(() => {
    document.getElementById('wizard-answer')?.focus();
    (document.querySelector('.choice input') as HTMLElement | null)?.focus();
  }, []);

  const goNext = useCallback(() => {
    const message = validateAnswer(current, value, fileId);
    if (message) {
      setError(message);
      focusAnswer();
      return;
    }
    const answer = value.trim();
    if (step === total) {
      app.commit(patch(answer), step);
      nav(`/apply/${app.job.id}/review`);
    } else {
      app.commit(patch(answer), step + 1);
      nav(`/apply/${app.job.id}/${step + 1}`);
    }
  }, [app, current, focusAnswer, nav, step, total, value, fileId]);

  const goBack = useCallback(() => {
    if (step === 1) {
      nav(`/jobs/${app.job.id}`);
      return;
    }
    app.commit(patch(value.trim()), step - 1);
    nav(`/apply/${app.job.id}/${step - 1}`);
  }, [app, current.key, nav, step, value, fileId]);

  const save = useCallback(() => {
    app.commit(patch(value), step);
    announce('Draft saved.');
  }, [app, current.key, value, step, announce, fileId]);

  const goReview = useCallback(() => {
    app.commit(patch(value), step);
    nav(`/apply/${app.job.id}/review`);
  }, [app, current.key, nav, step, value, fileId]);

  useShortcutAction('next', goNext);
  useShortcutAction('back', goBack);
  useShortcutAction('save', save);
  useShortcutAction('review', goReview);

  const onVoice = useCallback((text: string) => {
    if (isVoiceCommand(text)) return; // "next", "save draft", … are commands, not part of the answer
    if (current.type === 'choice') {
      const spoken = normalizeSpeech(text);
      const match = (current.choices || []).find((choice) => normalizeSpeech(choice) === spoken);
      if (match) { setValue(match); setError(''); announce(`Selected ${match}.`); }
      else announce(`Say one of: ${(current.choices || []).join(', ')}.`, 'assertive');
      return;
    }
    if (current.type === 'file') {
      announce('This question needs a file. Use the Choose file button.', 'assertive');
      return;
    }
    setValue((previous) => replaceNextDictation ? text : previous ? `${previous} ${text}` : text);
    setReplaceNextDictation(false);
    setError('');
  }, [replaceNextDictation, setValue, current, announce]);

  const describedBy = error ? 'question-hint wizard-error-summary' : 'question-hint';

  return (
    <div className="page">
      <Link to={`/jobs/${app.job.id}`} className="back-link"><ArrowLeft size={16} /> Back to job</Link>
      <div className="wizard-shell">
        <div className="wizard-progress">
          <span>Application</span>
          <strong>Step {step} of {total}</strong>
          <div aria-hidden="true">{steps.map((_, i) => <i key={i} className={i < step ? 'filled' : ''} />)}</div>
        </div>

        <section className="wizard-card" aria-labelledby="wizard-heading">
          <p className="eyebrow">{current.type === 'choice' ? 'One choice' : 'One question'} · autosaved</p>
          <h1 id="wizard-heading">{current.label}</h1>
          <p id="question-hint">{current.hint}</p>

          {current.type === 'file' ? (
            <ResumeUpload inputId="wizard-file" fileName={value} fileId={fileId} describedBy={describedBy} onChange={(file) => { setValue(file.name); setFileId(file.id); setError(''); }} />
          ) : current.type === 'choice' ? (
            <>
            <fieldset className="choice-group" aria-describedby={describedBy}>
              <legend className="sr-only">{current.label}</legend>
              {(current.choices || []).map((choice) => <label key={choice} className={'choice ' + (value === choice ? 'selected' : '')}><input type="radio" name={current.key} checked={value === choice} onChange={() => { setValue(choice); setError(''); }} /><span>{choice}</span></label>)}
            </fieldset>
            <div className="dictation-options"><VoiceControl onTranscript={onVoice} /></div>
            </>
          ) : (
            <>
              <label className="sr-only" htmlFor="wizard-answer">{current.label}</label>
              {current.type === 'textarea' || current.type === 'note' ? (
                <textarea id="wizard-answer" className="big-input textarea" value={value} onChange={(e) => { setValue(e.target.value); setError(''); }} aria-describedby={describedBy} aria-invalid={!!error} />
              ) : (
                <input id="wizard-answer" className="big-input" type={current.type} autoComplete={current.autoComplete} value={value} onChange={(e) => { setValue(e.target.value); setError(''); }} aria-describedby={describedBy} aria-invalid={!!error} />
              )}
              <div className="dictation-options">
                <VoiceControl onTranscript={onVoice} />
                <label><input type="checkbox" checked={replaceNextDictation} onChange={(e) => setReplaceNextDictation(e.target.checked)} /> Replace existing text with next dictation</label>
              </div>
            </>
          )}

          <ErrorSummary items={error ? [{ label: current.label, message: error }] : []} />

          <div className="saved"><Save size={15} /> {app.savedAt ? `Saved automatically at ${new Date(app.savedAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : 'Your answers save automatically as you type.'}</div>
          <div className="wizard-actions">
            <button className="btn secondary" type="button" onClick={goBack}>{step === 1 ? 'Cancel' : 'Back'}</button>
            <button className="btn primary" type="button" onClick={goNext}>{step === total ? 'Review application' : <><span>Next</span><ArrowRight size={16} /></>}</button>
          </div>
        </section>

        <aside className="wizard-trust">
          <div><ShieldCheck /><strong>You're in control</strong></div><p>Nothing is submitted while you're filling this application.</p>
          <div><LockKeyhole /><strong>Private by default</strong></div><p>Your accessibility preferences stay separate from optional disclosure.</p>
          <div><Mic /><strong>Voice is optional</strong></div><p>Spoken answers are shown for review before they are saved.</p>
        </aside>
      </div>
    </div>
  );
}

export default function Application() { return <ApplicationRoute><StepRouter /></ApplicationRoute>; }
