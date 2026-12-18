import { useSyncExternalStore } from 'react';
import { getServerState, subscribeServerState } from '../lib/serverStatus';

/** A polite live region that explains slow first requests. The region always exists so screen readers announce changes. */
export default function ServerStatus() {
  const state = useSyncExternalStore(subscribeServerState, getServerState, getServerState);
  return (
    <div className="server-status-region" role="status">
      {state === 'waking' && (
        <div className="server-status">
          <span className="pulse-dot" aria-hidden="true" />
          <span>Waking up the server. This demo runs on free hosting that sleeps when idle, so the first request can take up to a minute.</span>
        </div>
      )}
      {state === 'down' && (
        <div className="server-status down">
          <span>The server could not be reached. Check your connection and try again in a minute.</span>
        </div>
      )}
    </div>
  );
}
