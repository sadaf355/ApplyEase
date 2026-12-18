export type ReadMode = 'screen' | 'keyboard' | 'voice' | 'mixed';

/**
 * Read text aloud. Screen-reader users already have speech, so for them the text goes to the
 * live region instead of a second voice talking over their own.
 */
export function readAloud(
  text: string,
  mode: ReadMode,
  announce: (message: string, politeness?: 'polite' | 'assertive') => void,
  notice = 'Reading aloud.',
): void {
  if (mode === 'screen' || typeof window === 'undefined' || !('speechSynthesis' in window)) {
    announce(text, 'assertive');
    return;
  }
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
  announce(notice);
}
