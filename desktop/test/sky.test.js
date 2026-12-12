import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as Astronomy from '../page/vendor/astronomy-engine/2.1.19/astronomy.js';
import { chosenPlace, cloudColour, directionOf, lightOf, place, skyAt } from '../page/sky.js';

const ALMATY = { lat: 43.24, lon: 76.95 };

test('the sun stands south at the place\'s noon in winter, low, and is under the horizon at midnight', () => {
  // 2026-12-21: Almaty's solar noon about 06:50 UTC, the sun about 23 degrees up
  const noon = skyAt(new Date('2026-12-21T06:50:00Z'), ALMATY.lat, ALMATY.lon).sun;
  assert.ok(Math.abs(noon.az - 180) < 3, noon.az);
  assert.ok(noon.alt > 21 && noon.alt < 25, noon.alt);
  assert.ok(skyAt(new Date('2026-12-21T18:50:00Z'), ALMATY.lat, ALMATY.lon).sun.alt < -60);
});

test('the moon is full when the almanac says so, and new at its new moon', () => {
  const full = Astronomy.SearchMoonPhase(180, Astronomy.MakeTime(new Date('2026-12-01T00:00:00Z')), 40).date;
  const fresh = Astronomy.SearchMoonPhase(0, Astronomy.MakeTime(new Date('2026-12-01T00:00:00Z')), 40).date;
  assert.ok(skyAt(full, ALMATY.lat, ALMATY.lon).moon.lit > 0.99);
  assert.ok(skyAt(fresh, ALMATY.lat, ALMATY.lon).moon.lit < 0.01);
});

test('a height and a bearing point the scene\'s way: north is -z, east +x, up +y', () => {
  const close = (v, w) => assert.deepEqual(Object.values(v).map(n => Math.round(n * 1000) / 1000 + 0), w); // + 0: no -0
  close(directionOf(0, 0), [0, 0, -1]);
  close(directionOf(0, 90), [1, 0, 0]);
  close(directionOf(0, 180), [0, 0, 1]);
  close(directionOf(90, 0), [0, 1, 0]);
});

test('the day is the web\'s own light; a night keeps a fifth of the sky\'s, the moon adds its own', () => {
  const noon = lightOf({ sun: { alt: 40 }, moon: { alt: -10, lit: 0 } });
  assert.deepEqual([noon.day, noon.sun, noon.hemi, noon.moon, noon.glow], [1, 1, 1, 0, 1]);
  const dark = lightOf({ sun: { alt: -30 }, moon: { alt: -10, lit: 0 } });
  assert.deepEqual([dark.day, dark.sun, dark.hemi, dark.moon], [0, 0, 0.2, 0]);
  assert.ok(lightOf({ sun: { alt: -30 }, moon: { alt: 40, lit: 1 } }).moon > 0.15);
  assert.ok(lightOf({ sun: { alt: -4 }, moon: { alt: -10, lit: 0 } }).dusk > 0.5);
});

test('the sky in the menu after a ride keeps the ridden world\'s place, the setup\'s day the route chosen next', () => {
  // the page's globals the sky reads: a ride's world left from route A, route B chosen in the menu since
  globalThis.ROUTES = [{ id: 'a', origin: { lat: 43.24, lon: 76.95 } }, { id: 'b', origin: { lat: 51.5, lon: -0.12 } }];
  globalThis.mapOf = () => ({});
  globalThis.world = { T: { origin: ROUTES[0].origin } };
  globalThis.routeSel = 'b';
  assert.deepEqual([place(), chosenPlace()], [ROUTES[0].origin, ROUTES[1].origin]);
});

test('the clouds are white by day, dim at night, and rose and gold while the sun is at the horizon', () => {
  const noon = cloudColour(lightOf({ sun: { alt: 40 }, moon: { alt: -10, lit: 0 } }));
  assert.ok(noon.every(v => v > 0.97), String(noon));
  const night = cloudColour(lightOf({ sun: { alt: -30 }, moon: { alt: -10, lit: 0 } }));
  assert.ok(night.every(v => v < 0.2) && Math.abs(night[0] - night[2]) < 0.01, String(night));
  const set = cloudColour(lightOf({ sun: { alt: -3 }, moon: { alt: -10, lit: 0 } }));
  assert.ok(set[0] > set[1] && set[1] > set[2] && set[0] - set[2] > 0.15, String(set));
});
