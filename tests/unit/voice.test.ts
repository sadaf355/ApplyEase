import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { isSubmitPhrase, isVoiceCommand, normalizeSpeech, parseVoiceCommand, parseYesNo } from '../../src/lib/voiceGrammar';

describe('voice grammar', () => {
  it('recognizes the fixed commands, with punctuation and case ignored', () => {
    for (const phrase of ['next', 'Next.', 'save draft', 'Read this question', 'search for data analyst', 'open result 2', 'submit', 'Confirm submit!', 'continue', 'apply', 'read my answers', 'help']) {
      assert.ok(isVoiceCommand(phrase), phrase);
    }
  });

  it('treats ordinary sentences as dictation, not commands', () => {
    for (const phrase of ['I enjoy working with data', 'open result', 'the next step is learning SQL', 'go to the moon', 'read result', '']) {
      assert.ok(!isVoiceCommand(phrase), phrase);
    }
  });

  it('parses searches and results, including spoken numbers', () => {
    assert.deepEqual(parseVoiceCommand('Search for data analyst.'), { type: 'search', query: 'data analyst' });
    assert.deepEqual(parseVoiceCommand('search jobs for UX research'), { type: 'search', query: 'ux research' });
    assert.deepEqual(parseVoiceCommand('open result two'), { type: 'open-result', index: 2 });
    assert.deepEqual(parseVoiceCommand('Open result 3.'), { type: 'open-result', index: 3 });
    assert.deepEqual(parseVoiceCommand('read result first'), { type: 'read-result', index: 1 });
    assert.equal(parseVoiceCommand('open result zero'), null);
  });

  it('parses navigation commands', () => {
    assert.deepEqual(parseVoiceCommand('go to jobs'), { type: 'navigate', to: '/jobs', label: 'jobs' });
    assert.equal((parseVoiceCommand('open my profile') as { to: string }).to, '/profile');
    assert.equal((parseVoiceCommand('show applications') as { to: string }).to, '/applications');
    assert.equal((parseVoiceCommand('go to accessibility settings') as { to: string }).to, '/accessibility');
  });

  it('maps wizard and review commands', () => {
    assert.equal(parseVoiceCommand('continue')?.type, 'next');
    assert.equal(parseVoiceCommand('go back')?.type, 'back');
    assert.equal(parseVoiceCommand('review my application')?.type, 'review');
    assert.equal(parseVoiceCommand('start application')?.type, 'apply');
    assert.equal(parseVoiceCommand('what can I say')?.type, 'help');
  });

  it('knows which phrases submit, so they are never confirmed with "yes"', () => {
    assert.ok(isSubmitPhrase('submit'));
    assert.ok(isSubmitPhrase('Confirm submit.'));
    assert.ok(!isSubmitPhrase('save draft'));
    assert.ok(!isSubmitPhrase('submit my feelings to the void'));
  });

  it('understands yes and no, and nothing else', () => {
    for (const phrase of ['yes', 'Yeah.', 'yes please', "that's right"]) assert.equal(parseYesNo(phrase), 'yes', phrase);
    for (const phrase of ['no', 'Nope!', 'cancel', "that's wrong"]) assert.equal(parseYesNo(phrase), 'no', phrase);
    for (const phrase of ['maybe', 'search for jobs', '']) assert.equal(parseYesNo(phrase), null, phrase);
  });

  it('normalizes punctuation and apostrophes', () => {
    assert.equal(normalizeSpeech('  Go Back!  '), 'go back');
    assert.equal(normalizeSpeech("That's right."), 'thats right');
  });
});
