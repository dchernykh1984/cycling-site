import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { test } from 'node:test';

import { instantIn, skyClock } from '../page/clock.js';

const tzlookup = createRequire(import.meta.url)('../page/vendor/tz-lookup/11.8.0/tz.js');

test('a route\'s zone comes from its coordinates', () => {
  assert.equal(tzlookup(43.24, 76.95), 'Asia/Almaty');
  assert.equal(tzlookup(52.52, 13.4), 'Europe/Berlin');
});

test('a local date and time is the instant it is there, a clock moved for summer too', () => {
  assert.equal(new Date(instantIn('2026-12-20T19:00', 'Asia/Almaty')).toISOString(), '2026-12-20T14:00:00.000Z');
  assert.equal(new Date(instantIn('2026-07-01T12:00', 'Europe/Berlin')).toISOString(), '2026-07-01T10:00:00.000Z');
  assert.equal(new Date(instantIn('2026-01-01T12:00', 'Europe/Berlin')).toISOString(), '2026-01-01T11:00:00.000Z');
  assert.equal(instantIn('not a time', 'Asia/Almaty'), null);
});

test('a chosen moment goes on with the ride, and a ride together shows the route\'s real time', () => {
  let wall = 1_000_000, together = false;
  const clock = skyClock({ mode: 'at', local: '2026-12-20T19:00', zone: 'Asia/Almaty' }, { together: () => together, siteNow: () => 5e12, wallNow: () => wall });
  assert.equal(clock.now().toISOString(), '2026-12-20T14:00:00.000Z');
  wall += 60_000;
  assert.equal(clock.now().toISOString(), '2026-12-20T14:01:00.000Z');
  together = true;
  assert.equal(clock.now().getTime(), 5e12);
  assert.equal(skyClock({ mode: 'now' }, { wallNow: () => 42 }).now().getTime(), 42);
});
