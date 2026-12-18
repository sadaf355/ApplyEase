import { useEffect } from 'react';

const EVENT = 'applyease:voice';

/** Ask whichever page is listening to do something. Returns false when no page handled it. */
export function emitVoice(type: string): boolean {
  const detail = { type, handled: false };
  document.dispatchEvent(new CustomEvent(EVENT, { detail }));
  return detail.handled;
}

export function useVoiceAction(type: string, handler: () => void) {
  useEffect(() => {
    const listener = (event: Event) => {
      const detail = (event as CustomEvent).detail as { type: string; handled: boolean };
      if (detail?.type !== type) return;
      detail.handled = true;
      handler();
    };
    document.addEventListener(EVENT, listener);
    return () => document.removeEventListener(EVENT, listener);
  }, [type, handler]);
}
