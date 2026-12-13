import assert from 'node:assert/strict';
import { test } from 'node:test';

import { QuietSearch, chosenAtOnce, foundQuietly, searchNames, stickAtOnce } from '../lib/devices.js';

test('a remembered device the page reconnects by name is taken at once; anything else is the member\'s choice', () => {
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a'], 'KICKR'), 'a');
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a']), null); // a search for any sensor: never at once
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a'], 'HRM-Pro'), null);
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }, { id: 'b', name: 'KICKR' }], ['a'], 'KICKR'), null);
  assert.equal(chosenAtOnce([{ id: 'c', name: 'KICKR' }], ['a'], 'KICKR'), null);
  assert.equal(chosenAtOnce([], ['a'], 'KICKR'), null);
});

test('a single ANT+ stick is taken at once', () => {
  assert.equal(stickAtOnce([{ deviceId: 'u1' }]), 'u1');
  assert.equal(stickAtOnce([{ deviceId: 'u1' }, { deviceId: 'u2' }]), null);
});

test('the app\'s own search takes the one device of a name asked for; of several, the one it remembers; else it goes on looking', () => {
  const meter = { id: 'm1', name: 'Stages 30183' }, strap = { id: 'h1', name: 'HRM-Pro:123' }, other = { id: 'x', name: 'KICKR 1' };
  assert.equal(foundQuietly([other, meter], [], ['Stages 30183']), 'm1'); // never chosen in the app: by its name, the member's own word
  assert.equal(foundQuietly([other], [], ['Stages 30183']), null);
  // the account's spelling of the name, a space and a letter's case apart: the same device
  assert.equal(foundQuietly([other, meter], [], ['stages  30183 ']), 'm1');
  assert.equal(foundQuietly([{ id: 'n', name: null }], [], ['Stages 30183']), null); // one that tells no name
  assert.equal(foundQuietly([], ['m1'], ['Stages 30183']), null);
  // two of the names asked for in reach: the first asked for now, the other with the next search
  assert.equal(foundQuietly([strap, meter], [], ['Stages 30183', 'HRM-Pro:123']), 'm1');
  assert.equal(foundQuietly([strap], [], ['Stages 30183', 'HRM-Pro:123']), 'h1');
  // two devices of one name (a neighbour's): the remembered one alone; neither remembered, none -- the member chooses
  const twin = { id: 'm2', name: 'Stages 30183' };
  assert.equal(foundQuietly([meter, twin], ['m2'], ['Stages 30183']), 'm2');
  assert.equal(foundQuietly([meter, twin], [], ['Stages 30183']), null);
  assert.equal(foundQuietly([meter, twin, strap], [], ['Stages 30183', 'HRM-Pro:123']), 'h1'); // the next name is plain
});

test('a search is asked for by names alone: up to eight strings of a name\'s length', () => {
  assert.deepEqual(searchNames(['a', '', 7, null, 'b'.repeat(101), 'c']), ['a', 'c']);
  assert.deepEqual(searchNames('Stages'), []);
  assert.equal(searchNames(Array.from({ length: 12 }, (_, i) => `d${i}`)).length, 8);
});

test('a quiet search is its own page\'s request alone: another page\'s, or a request with no search running, goes to the chooser', () => {
  const quiet = new QuietSearch(), page = {}, other = {}, meter = { id: 'm1', name: 'Stages 30183' }, answers = [], taken = [];
  assert.equal(quiet.request(page, [meter], [], id => answers.push(id)), false); // no search: the member's own chooser
  const search = quiet.start(page, ['Stages 30183']);
  assert.ok(search && quiet.busy);
  assert.equal(quiet.start(other, ['x']), null); // one at a time
  assert.equal(quiet.request(other, [meter], [], id => answers.push(`other ${id}`)), false); // another window's: its own chooser
  // nothing of the name yet: kept waiting, unseen; then the device comes -- taken once, and remembered
  assert.equal(quiet.request(page, [], [], id => answers.push(`first ${id}`)), true);
  assert.deepEqual(answers, []);
  assert.equal(quiet.request(page, [meter], [], id => answers.push(`second ${id}`), id => taken.push(id)), true);
  assert.deepEqual([answers, taken], [['second m1'], ['m1']]);
  // answered, and a request still comes from that page: refused, no chooser shown for it
  assert.equal(quiet.request(page, [meter], [], id => answers.push(`late "${id}"`)), true);
  assert.equal(answers[1], 'late ""');
  quiet.end(search, ''); // a timer after the answer changes nothing
  assert.equal(answers.length, 2);
  quiet.free(search);
  assert.equal(quiet.busy, false);
});

test('a quiet search ends with none found when its time is up, when its page searches itself or loads anew -- and only its own page ends it', () => {
  const quiet = new QuietSearch(), page = {}, other = {}, answers = [];
  const search = quiet.start(page, ['HRM']);
  quiet.request(page, [], [], id => answers.push(`a "${id}"`));
  quiet.drop(other); // another window's own search is no word to this one
  assert.ok(quiet.busy);
  assert.deepEqual(answers, []);
  quiet.drop(page); // the member's own search, or the page loading anew
  assert.deepEqual(answers, ['a ""']);
  assert.equal(quiet.busy, false);
  assert.equal(quiet.request(page, [], [], () => answers.push('chooser')), false); // its next request is its own again
  // a search with no names -- the page's own devices asleep, reached while it runs -- takes none and runs its time
  const waking = quiet.start(page, []);
  assert.equal(quiet.request(page, [{ id: 'm1', name: 'Stages 30183' }], ['m1'], id => answers.push(`w "${id}"`)), true);
  assert.equal(answers.length, 1);
  quiet.end(waking, ''); quiet.free(waking);
  assert.equal(answers[1], 'w ""');
  // time up before any request came: nothing to answer, and nothing thrown; an answer that throws -- its page gone -- neither
  const second = quiet.start(page, ['HRM']);
  quiet.end(second, '');
  quiet.free(second);
  const third = quiet.start(page, ['HRM']);
  quiet.request(page, [], [], () => { throw new Error('the page is gone'); });
  quiet.end(third, '');
  quiet.free(search); // an older search let go of late leaves the one running be
  assert.ok(quiet.busy);
});
