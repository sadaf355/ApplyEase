import assert from 'node:assert/strict';
import { afterEach, describe, it, mock } from 'node:test';
import { getServerState, markServerDown, requestFinished, requestStarted, resetServerState, subscribeServerState, WAKE_AFTER_MS } from '../../src/lib/serverStatus';

describe('server status (cold starts on free hosting)', () => {
  afterEach(() => {
    mock.timers.reset();
    resetServerState();
  });

  it('stays quiet when the server answers quickly', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    requestStarted();
    mock.timers.tick(WAKE_AFTER_MS - 1);
    requestFinished(true);
    mock.timers.tick(WAKE_AFTER_MS * 2);
    assert.equal(getServerState(), 'ready');
  });

  it('says the server is waking when nothing has answered for a few seconds, then clears', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    const seen: string[] = [];
    const unsubscribe = subscribeServerState(() => seen.push(getServerState()));
    requestStarted();
    mock.timers.tick(WAKE_AFTER_MS);
    assert.equal(getServerState(), 'waking');
    requestFinished(true);
    assert.equal(getServerState(), 'ready');
    unsubscribe();
    assert.deepEqual(seen, ['waking', 'ready']);
  });

  it('does not announce anything for a failed request that is the only one pending', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    requestStarted();
    requestFinished(false);
    mock.timers.tick(WAKE_AFTER_MS * 2);
    assert.equal(getServerState(), 'idle');
  });

  it('can be marked down after retries run out', () => {
    markServerDown();
    assert.equal(getServerState(), 'down');
  });
});
