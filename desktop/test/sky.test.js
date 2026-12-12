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

test('the stars turn with the Earth: the pole star stands in the north as high as the latitude, a star on the meridian due south', async () => {
  const { siderealAngle, skyTurn } = await import('../page/sky.js');
  const at = (rows, e) => rows.map(r => r[0] * e[0] + r[1] * e[1] + r[2] * e[2]);
  const lat = 43.2 * Math.PI / 180, sidereal = 1.234, rows = skyTurn(sidereal, lat);
  const pole = at(rows, [0, 0, 1]); // x east, y up, z south
  assert.ok(Math.abs(pole[0]) < 1e-12 && Math.abs(pole[1] - Math.sin(lat)) < 1e-12 && Math.abs(pole[2] + Math.cos(lat)) < 1e-12);
  // a star on the sky's equator whose right ascension is the sidereal angle: on the meridian, south, at 90 degrees less the latitude
  const south = at(rows, [Math.cos(sidereal), Math.sin(sidereal), 0]);
  assert.ok(Math.abs(south[0]) < 1e-12 && Math.abs(south[1] - Math.cos(lat)) < 1e-12 && Math.abs(south[2] - Math.sin(lat)) < 1e-12);
  // six sidereal hours on, it has gone to the west (x east: negative) and set to the horizon
  const west = at(skyTurn(sidereal + Math.PI / 2, lat), [Math.cos(sidereal), Math.sin(sidereal), 0]);
  assert.ok(west[0] < -0.999 && Math.abs(west[1]) < 1e-9);
  // the sky of stars turns once in 23 h 56 min 4 s: a day on, it is nearly four minutes of the turn further
  const a = siderealAngle(new Date('2026-06-21T18:00:00Z'), 76.9), b = siderealAngle(new Date('2026-06-22T18:00:00Z'), 76.9);
  assert.ok(Math.abs((b - a) / (2 * Math.PI) * 86400 - 236.56) < 0.5, `${(b - a) / (2 * Math.PI) * 86400} s`);
  // at Greenwich at noon of 1 January 2000 it stood at 18.697 hours
  assert.ok(Math.abs(siderealAngle(new Date(Date.UTC(2000, 0, 1, 12)), 0) / (2 * Math.PI) * 24 - 18.697374558) < 1e-6);
});

test('the stars are the same on every computer, a band of them round the sky, and show at night alone', async () => {
  const { starField, starsShown } = await import('../page/sky.js');
  const a = starField(500), b = starField(500);
  assert.deepEqual(Array.from(a), Array.from(b));
  for (let i = 0; i < 500; i++) {
    assert.ok(Math.abs(Math.hypot(a[i * 5], a[i * 5 + 1], a[i * 5 + 2]) - 1) < 1e-5); // a place on the sky
    assert.ok(a[i * 5 + 3] >= 1 && a[i * 5 + 3] <= 3.7 && a[i * 5 + 4] >= 0 && a[i * 5 + 4] < 1);
  }
  const night = { sun: { alt: -30 }, moon: { alt: -20, lit: 0.5 } };
  assert.equal(starsShown(night), 1);
  assert.equal(starsShown({ ...night, sun: { alt: 10 } }), 0); // by day none
  assert.ok(starsShown({ sun: { alt: -30 }, moon: { alt: 40, lit: 1 } }) < 0.5); // a full moon high up washes them out
});
