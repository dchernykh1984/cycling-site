import assert from 'node:assert/strict';
import { test } from 'node:test';

import { Pace, STEPS, usual } from '../page/pace.js';

// a ride whose frames take as long as `takes` says, by the step drawn at and the seconds since it began: the steps it goes through
function ridden(pace, seconds, takes, from = 0) {
  const steps = [pace.step];
  for (let at = 0; at < seconds * 1000;) {
    at += takes(pace.step, at / 1000); pace.frame(from + at, true);
    if (pace.step !== steps.at(-1)) steps.push(pace.step);
  }
  return steps;
}
// the same with the menu before it and the world built on its first frame, as the app has it on a Mac's M1 on low (ms)
function begun(pace, seconds, takes) {
  const first = [1266, 3113, 11, 10, 17, 16, 17, 16, 313];
  pace.frame(1000, false);
  return ridden(pace, seconds, (step, at) => first.shift() ?? takes(step, at), 1000);
}

test('a frame\'s time is the usual one, whatever a few pieces of road took to build', () => {
  assert.equal(usual([40, 40, 40, 40, 40, 40, 40, 40, 40, 900]), 40);
  assert.equal(usual([...Array(30).fill(33), ...Array(8).fill(250)]), 33); // a ride's first seconds
  assert.equal(usual([30, 50, 30, 50, 30, 50, 30, 50, 30, 50]), 40); // a screen's turns: neither 30 nor 50
  assert.equal(usual([1200, 1200, 9000, 1200, 1200]), 1200); // the processor's, one of them a new thing's first
});

test('a card that keeps up is left its whole picture, however long the world before the ride took', () => {
  // 60 and 30 frames a second, and what screens of 50, 75 and 24 Hz show of a ride that keeps up with them
  for (const ms of [17, 33.4, 40, 41.7]) assert.deepEqual(begun(new Pace(), 60, () => ms), [0], `${ms} ms`);
});

test('a picture too dear for its card is made cheaper till the ride runs, and no further', () => {
  const costs = [100, 60, 48, 31, 19];
  assert.deepEqual(begun(new Pace(), 60, step => costs[step]), [0, 1, 2, 3]);
  assert.deepEqual(ridden(new Pace(), 600, step => 2300 - step * 300), [0, 1, 2, 3, 4]); // drawn by the processor: as cheap as it goes, and there it stays
  assert.equal(STEPS.length, 5);
});

test('a card that smooths for next to nothing is given a smaller picture all the same', () => {
  const costs = [60, 57, 37, 31, 24];
  assert.deepEqual(begun(new Pace(), 200, step => costs[step]), [0, 1, 2]);
});

test('steps that have not helped are taken back: it is not the card that holds the ride up', () => {
  assert.deepEqual(begun(new Pace(), 60, () => 60), [0, 1, 2, 0]);
});

test('steps hidden by a dearer place come to meanwhile are tried again a minute on, and stay', () => {
  let dear = 1;
  const takes = step => { if (step) dear = 4; return [60, 30, 20, 13, 8][step] * dear; };
  assert.deepEqual(begun(new Pace(), 60, takes), [0, 1, 2, 0]);
  dear = 1;
  assert.deepEqual(begun(new Pace(), 120, takes), [0, 1, 2, 0, 1, 2, 3, 4]);
});

test('a ride is looked at anew, whatever the one before it or a pause left: a step not judged yet, or a minute\'s rest', () => {
  const pace = new Pace();
  assert.deepEqual(ridden(pace, 5, () => 60), [0, 1]);
  pace.frame(5500, false);
  assert.equal(pace.step, 0);
  assert.deepEqual(ridden(pace, 12, () => 60, 6000), [0, 1, 2, 0]); // at rest from here
  pace.frame(18500, false);
  assert.deepEqual(ridden(pace, 12, step => [90, 40][step], 19000), [0, 1]);
});
