/**
 * The fixed voice command grammar. Anything that matches is a command, not text:
 * dictation fields ignore it, and the command bar / confirm page handle it.
 * Deliberately small and exact: a phrase either is a command or it is not.
 */
export type VoiceCommand =
  | { type: 'search'; query: string }
  | { type: 'open-result' | 'read-result'; index: number }
  | { type: 'navigate'; to: string; label: string }
  | { type: 'next' | 'back' | 'review' | 'save' | 'read-question' | 'read-answers' | 'read-page' | 'apply' | 'help' | 'submit' | 'confirm-submit' };

export const VOICE_HELP =
  'You can say: search for, followed by a job. Open result, followed by a number. Read result, followed by a number. ' +
  'Go to jobs, dashboard, applications, profile, accessibility or settings. Apply. Next. Back. Review. Save draft. ' +
  'Read this question. Read my answers. Read this page. To submit, say submit, then confirm submit.';

const NUMBER_WORDS: Record<string, number> = {
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
  first: 1, second: 2, third: 3, fourth: 4, fifth: 5,
};

const ROUTES: Array<{ names: string[]; to: string; label: string }> = [
  { names: ['jobs', 'job search', 'find jobs', 'search jobs'], to: '/jobs', label: 'jobs' },
  { names: ['dashboard', 'home'], to: '/dashboard', label: 'your dashboard' },
  { names: ['applications', 'application tracker', 'tracker'], to: '/applications', label: 'your applications' },
  { names: ['profile'], to: '/profile', label: 'your profile' },
  { names: ['accessibility', 'accessibility center', 'accessibility settings'], to: '/accessibility', label: 'accessibility settings' },
  { names: ['settings'], to: '/settings', label: 'settings' },
  { names: ['import job', 'import a job'], to: '/jobs/import', label: 'job import' },
];

const SIMPLE: Record<string, VoiceCommand['type']> = {
  next: 'next', 'go next': 'next', continue: 'next', 'next question': 'next',
  back: 'back', 'go back': 'back', previous: 'back', 'previous question': 'back',
  review: 'review', 'review application': 'review', 'review my application': 'review',
  save: 'save', 'save draft': 'save',
  'read this question': 'read-question', 'read question': 'read-question', 'read the question': 'read-question',
  'read my answers': 'read-answers', 'read answers': 'read-answers', 'read back my answers': 'read-answers',
  'read this page': 'read-page', 'read page': 'read-page',
  apply: 'apply', 'apply now': 'apply', 'start application': 'apply', 'continue application': 'apply', 'view receipt': 'apply',
  help: 'help', 'voice help': 'help', 'what can i say': 'help',
  submit: 'submit', 'submit application': 'submit',
  'confirm submit': 'confirm-submit', 'confirm submission': 'confirm-submit',
};

export function normalizeSpeech(raw: string): string {
  return raw.trim().toLowerCase().replace(/[.!?,]+$/, '').replace(/['’]/g, '');
}

function toNumber(word: string): number | null {
  if (/^\d+$/.test(word)) return Number(word);
  return NUMBER_WORDS[word] ?? null;
}

export function parseVoiceCommand(raw: string): VoiceCommand | null {
  const text = normalizeSpeech(raw);
  if (!text) return null;
  let m = text.match(/^search(?: jobs)? for (.+)$/);
  if (m) return { type: 'search', query: m[1] };
  m = text.match(/^(?:open|select) result (\w+)$/);
  if (m) {
    const n = toNumber(m[1]);
    return n && n > 0 ? { type: 'open-result', index: n } : null;
  }
  m = text.match(/^read result (\w+)$/);
  if (m) {
    const n = toNumber(m[1]);
    return n && n > 0 ? { type: 'read-result', index: n } : null;
  }
  m = text.match(/^(?:go to|open|show) (?:my |the )?(.+)$/);
  if (m) {
    const route = ROUTES.find((r) => r.names.includes(m![1]));
    if (route) return { type: 'navigate', to: route.to, label: route.label };
  }
  const simple = SIMPLE[text];
  return simple ? ({ type: simple } as VoiceCommand) : null;
}

export function isVoiceCommand(raw: string): boolean {
  return parseVoiceCommand(raw) !== null;
}

/** Submitting is never confirmed through the "did you say…?" path: it must be heard clearly the first time. */
export function isSubmitPhrase(raw: string): boolean {
  const type = parseVoiceCommand(raw)?.type;
  return type === 'submit' || type === 'confirm-submit';
}

const YES = new Set(['yes', 'yeah', 'yep', 'yup', 'yes please', 'correct', 'right', 'that is right', 'that is correct', 'thats right', 'thats correct']);
const NO = new Set(['no', 'nope', 'nah', 'wrong', 'cancel', 'not that', 'that is wrong', 'thats wrong', 'no thanks']);

export function parseYesNo(raw: string): 'yes' | 'no' | null {
  const text = normalizeSpeech(raw);
  if (YES.has(text)) return 'yes';
  if (NO.has(text)) return 'no';
  return null;
}
