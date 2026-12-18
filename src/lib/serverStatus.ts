/**
 * Tracks whether the API is answering. Free hosting puts the server to sleep when idle, so the first request after a
 * quiet spell can take up to a minute. Instead of a silent spinner we tell people what is happening.
 */
export type ServerState = 'idle' | 'waking' | 'ready' | 'down';

export const WAKE_AFTER_MS = 3000;

let state: ServerState = 'idle';
let pending = 0;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

function set(next: ServerState) {
  if (next === state) return;
  state = next;
  listeners.forEach((listener) => listener());
}

export const getServerState = (): ServerState => state;

export function subscribeServerState(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** A request began. If nothing has answered after WAKE_AFTER_MS, the server is probably waking up. */
export function requestStarted() {
  pending += 1;
  if (!timer && state !== 'waking') {
    timer = setTimeout(() => {
      timer = undefined;
      if (pending > 0) set('waking');
    }, WAKE_AFTER_MS);
  }
}

/** A request ended. `reachedServer` is false only for network failures. */
export function requestFinished(reachedServer: boolean) {
  pending = Math.max(0, pending - 1);
  if (reachedServer) {
    if (timer) {
      clearTimeout(timer);
      timer = undefined;
    }
    set('ready');
  } else if (pending === 0 && timer) {
    clearTimeout(timer);
    timer = undefined;
  }
}

export function markServerDown() {
  set('down');
}

/** Test helper: back to a clean slate. */
export function resetServerState() {
  if (timer) clearTimeout(timer);
  timer = undefined;
  pending = 0;
  state = 'idle';
}
