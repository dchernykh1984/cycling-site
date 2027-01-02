import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { endsOf, startSideRoads } from '../page/sideroads.js';

// the page's own: a side road's bank is one on the web and in the app
const page = readFileSync(new URL('../../trainer/static/trainer/virtual-ride/js/surroundings.js', import.meta.url), 'utf8');
const from = page.indexOf('const SIDE_VERGE_M'), body = page.slice(from, page.indexOf('\n}\n', from) + 3);
const { sideBank, SIDE_VERGE_M, SIDE_BANK_SLOPES, SIDE_BANK_M, SIDE_BANK_LEAST_M, SIDE_BANK_UNDER_M } = new Function(`${body} return { sideBank, SIDE_VERGE_M, SIDE_BANK_SLOPES, SIDE_BANK_M, SIDE_BANK_LEAST_M, SIDE_BANK_UNDER_M };`)();

test('a road\'s edge over the land gets a bank down to it: further out the higher it stands, its foot under the land', () => {
  // level land at 100, the edge 3 m over it
  const flat = () => 100, { verge, foot } = sideBank({ x: 10, y: 103, z: 5 }, [1, 0], flat);
  assert.ok(Math.abs(verge.x - 10 - SIDE_VERGE_M) < 1e-9 && verge.y < 103 && verge.y > 102.9 && verge.z === 5);
  assert.ok(Math.abs(foot.x - verge.x - (verge.y - 100) * SIDE_BANK_SLOPES[0]) < 1e-6);
  assert.equal(foot.y, 100 - SIDE_BANK_UNDER_M);
  // an edge lying on the land: a short bank, its foot under the land all the same
  const low = sideBank({ x: 0, y: 100.02, z: 0 }, [0, 1], flat);
  assert.ok(Math.abs(low.foot.z - low.verge.z - SIDE_BANK_LEAST_M) < 1e-9 && low.foot.y < 100);
});

test('across a slope the bank runs on until it meets the falling land, steeper where it would run on too far, and stops at the next road', () => {
  // the land falls 0.3 m a metre the way out: a bank of 1 in 1.6 meets it further out than on the level
  const slope = x => 100 - 0.3 * x, { verge, foot } = sideBank({ x: 0, y: 101, z: 0 }, [1, 0], slope);
  assert.ok(foot.x - verge.x > (verge.y - slope(verge.x)) * SIDE_BANK_SLOPES[0] && foot.y < slope(foot.x));
  // a hillside as steep as that bank: a steeper one, that comes down to it near the road
  const hill = x => 100 - 0.62 * x, near = sideBank({ x: 0, y: 102, z: 0 }, [1, 0], hill);
  assert.ok(near.foot.x - near.verge.x < SIDE_BANK_M && Math.abs(near.foot.y + SIDE_BANK_UNDER_M - hill(near.foot.x)) < 1e-9);
  // a cliff: no further than its longest; and no further than to another road
  const cliff = sideBank({ x: 0, y: 200, z: 0 }, [1, 0], () => 0);
  assert.ok(Math.abs(cliff.foot.x - cliff.verge.x - SIDE_BANK_M) < 1e-9);
  const stopped = sideBank({ x: 0, y: 104, z: 0 }, [1, 0], () => 100, () => false, x => x > 3);
  assert.ok(stopped.foot.x < 4 && stopped.foot.y < 100);
  // an edge under the land (a road cut into it): the foot no higher than the verge
  const cut = sideBank({ x: 0, y: 99, z: 0 }, [1, 0], () => 100);
  assert.ok(cut.foot.y <= cut.verge.y);
});

test('no bank stands over a cutting: where its verge or its foot would, the road keeps its bare edge', () => {
  const edge = { x: 0, y: 103, z: 0 }, flat = () => 100, free = sideBank(edge, [1, 0], flat, () => false);
  assert.ok(free.foot.x > 4);
  assert.deepEqual(sideBank(edge, [1, 0], flat, x => x > 4), { verge: edge, foot: edge }); // the foot alone over it
  assert.deepEqual(sideBank(edge, [1, 0], flat, x => x > 0.2 && x < 1), { verge: edge, foot: edge }); // the verge
});

test('a road stopping over the land is closed at its two ends, from edge to edge down to the feet of its banks, facing out', () => {
  // a road along x, 6 m wide, 2 m over the land, its sections 5 m apart
  const section = x => [-1, 1].flatMap(k => [[x, 10, 3 * k], [x, 9.96, 3.45 * k], [x, 9.96, 3.45 * k], [x, 7.75, 6.7 * k]]).flat();
  const P = [0, 5, 10].flatMap(section), C = P.map((_, i) => i), own = P.length / 3, I = endsOf(P, C, 0, 16);
  assert.equal(P.length, C.length);
  const at = n => P.slice(3 * n, 3 * n + 3), area = { 0: 0, 10: 0 };
  for (let t = 0; t < I.length; t += 3) {
    const [a, b, c] = [0, 1, 2].map(k => at(I[t + k]));
    assert.ok(Math.min(I[t], I[t + 1], I[t + 2]) >= own, 'points of its own');
    assert.ok(a[0] === b[0] && b[0] === c[0] && (a[0] === 0 || a[0] === 10), 'across the road at its end');
    // twice the triangle's area along x: out of the road at either end
    const nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]);
    assert.ok(a[0] === 0 ? nx < 0 : nx > 0, `turned out at ${a[0]}`);
    area[a[0]] += Math.abs(nx) / 2;
  }
  // the whole end: the verge's strip under the road, the bank's trapeze under it
  const whole = (6 + 6.9) / 2 * 0.04 + (6.9 + 13.4) / 2 * 2.21;
  for (const end of [0, 10]) assert.ok(Math.abs(area[end] - whole) < 1e-9, `${area[end]} of ${whole} at ${end}`);
  assert.deepEqual(C.slice(3 * own, 3 * own + 3), [0, 1, 2]); // in the colours of the points they stand at
});

test('an unpaved road keeps its own colour and gets no lines: its width is told below nought; an old asphalt of its own colour has them worn off', async () => {
  const js = readFileSync(new URL('../../trainer/static/trainer/virtual-ride/js/surroundings.js', import.meta.url), 'utf8');
  const wide = { track: 3.5, street: 6, worn: 5 }, P = [], strips = [];
  for (const [k, w] of Object.values(wide).entries()) { // three roads side by side, three rows of two points each
    strips.push({ at: P.length / 3, n: 3, w, c: k ? undefined : '#75684f', a: k === 2 ? '#7d776c' : undefined });
    for (const z of [0, 10, 20]) P.push(40 * k - w / 2, 0.1, z, 40 * k + w / 2, 0.1, z);
  }
  const roads = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(P, 3)), new THREE.MeshLambertMaterial());
  const land = new THREE.Mesh(new THREE.PlaneGeometry(200, 200, 4, 4).rotateX(-Math.PI / 2)); land.name = 'land'; land.userData.ground = () => 0;
  roads.name = 'roads'; roads.userData.strips = strips; const grained = [];
  Object.assign(globalThis, {
    window: { THREE: { ...THREE, TextureLoader: class { load(url, done) { setImmediate(done); return new THREE.Texture(); } } }, appSoil: { ground: m => grained.push(m) } },
    quality: () => 'high', appHooks: { frame: [] }, litFromAbove: m => m, faceUp: () => {}, overHole: () => false, sideBank, bankStops: () => () => false, wideHalf: () => 3.5, routeNearest: () => ({ d: 100, s: 0 }),
    roadColours: new Function('THREE', `${js.match(/^const roadColours = .*$/m)[0]} return roadColours;`)(THREE),
    scenery: new THREE.Group().add(land, roads), world: { T: { route: { scenery: 'gorge' } } },
  });
  startSideRoads();
  await new Promise(done => setImmediate(() => setImmediate(done)));
  appHooks.frame.forEach(f => f());
  const { lane, color } = roads.geometry.attributes, at = i => new THREE.Color().fromBufferAttribute(color, i).getHexString();
  assert.deepEqual([0, 6, 12].map(i => [Number(lane.getY(i).toFixed(2)), at(i)]), [[-3.5, '75684f'], [6, '5c5e61'], [5, '7d776c']]);
  // half way along: how far its lines are from its end, where they stop -- the worn one is told it ends all along
  assert.deepEqual([8, 14].map(i => lane.getZ(i)), [10, 0]);
  // a paved one's white lines are painted over that colour: before it, they were multiplied by the asphalt's grey
  const shader = { ...THREE.ShaderLib.lambert };
  roads.material.onBeforeCompile(shader);
  const coloured = shader.fragmentShader.indexOf('#include <color_fragment>');
  assert.ok(coloured > 0 && shader.fragmentShader.indexOf('max(sideLine, midLine)') > coloured);
  // its banks have the ground's grain (soil.js) on a land in its route's own colours alone
  const banks = () => scenery.children.filter(m => m.name === 'roadBanks').at(-1).material;
  assert.notEqual(banks(), grained[0]);
  roads.geometry.deleteAttribute('lane'); globalThis.world = { T: { route: { scenery: 'gorge', land: {} } } };
  appHooks.frame.forEach(f => f());
  assert.equal(banks(), grained[0]);
});
