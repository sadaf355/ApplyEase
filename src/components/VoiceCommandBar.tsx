import { useLocation, useNavigate } from 'react-router-dom';
import VoiceControl from './VoiceControl';
import { useAnnounce } from './Announcer';
import { useAccessibility } from '../lib/AccessibilityContext';
import { useVoice } from '../lib/VoiceContext';
import { emitVoice } from '../lib/voiceBus';
import { parseVoiceCommand, VOICE_HELP } from '../lib/voiceGrammar';

const shortcut = (action: string) => document.dispatchEvent(new CustomEvent('applyease:shortcut', { detail: { action } }));

function describeCard(card: Element): string {
  const title = card.querySelector('h3')?.textContent?.trim() || 'Job';
  const rest = Array.from(card.querySelectorAll('p, .job-meta, small')).map((el) => el.textContent?.trim()).filter(Boolean).slice(0, 3);
  return [title, ...rest].join('. ');
}

export default function VoiceCommandBar() {
  const navigate = useNavigate();
  const location = useLocation();
  const announce = useAnnounce();
  const { mode } = useAccessibility();
  const voice = useVoice();

  const command = (raw: string) => {
    const cmd = parseVoiceCommand(raw);
    if (!cmd) {
      // A page with an answer field treats other speech as dictation, so stay quiet there.
      const dictating = !!document.querySelector('.dictation-options, .choice-group');
      if (mode === 'voice' && !dictating) announce('Not understood. Say help to hear what you can say.', 'assertive');
      return;
    }
    switch (cmd.type) {
      case 'search':
        navigate(`/jobs?query=${encodeURIComponent(cmd.query)}`);
        announce(`Searching jobs for ${cmd.query}`);
        return;
      case 'open-result': {
        const links = Array.from(document.querySelectorAll<HTMLAnchorElement>('.job-card .text-action'));
        if (links[cmd.index - 1]) links[cmd.index - 1].click();
        else announce(`There is no result ${cmd.index}.`, 'assertive');
        return;
      }
      case 'read-result': {
        const card = document.querySelectorAll('.job-card')[cmd.index - 1];
        announce(card ? describeCard(card) : `There is no result ${cmd.index}.`, card ? 'polite' : 'assertive');
        return;
      }
      case 'navigate':
        navigate(cmd.to);
        announce(`Opening ${cmd.label}`);
        return;
      case 'next':
      case 'review':
      case 'save':
        shortcut(cmd.type);
        return;
      case 'back':
        if (location.pathname.startsWith('/apply/')) shortcut('back');
        else navigate(-1);
        return;
      case 'apply': {
        const primary = document.querySelector<HTMLElement>('[data-primary-action]');
        if (primary) primary.click();
        else announce('There is no application to start on this page. Open a job first.', 'assertive');
        return;
      }
      case 'read-question':
        announce(document.querySelector('#wizard-heading')?.textContent?.trim() || 'There is no active question.');
        return;
      case 'read-answers':
        if (!emitVoice('read-answers')) announce('Open the review page first, then say read my answers.', 'assertive');
        return;
      case 'read-page': {
        const heading = document.querySelector('h1')?.textContent?.trim();
        const intro = document.querySelector('.page-sub')?.textContent?.trim();
        announce([heading || 'This page', intro].filter(Boolean).join('. '));
        return;
      }
      case 'help':
        announce(VOICE_HELP, 'assertive');
        return;
      case 'submit':
      case 'confirm-submit':
        // On the confirmation page the page itself handles these, with its own read-back.
        if (!location.pathname.endsWith('/confirm')) announce('Say continue to reach the confirmation page first. Nothing has been submitted.', 'assertive');
        return;
    }
  };

  return (
    <div className="voice-command-bar" aria-label="Voice commands">
      <button type="button" className="btn secondary voice-toggle" aria-pressed={voice.enabled} onClick={() => voice.setEnabled(!voice.enabled)}>
        Voice commands: {voice.enabled ? 'on' : 'off'}
      </button>
      {voice.enabled && <VoiceControl onTranscript={command} hotkey showConfirm />}
    </div>
  );
}
