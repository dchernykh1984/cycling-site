import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { crownOf, crowns } from '../page/trees.js';

test('each kind has three crowns, the same on every computer, standing on the ground as the web\'s does', () => {
  const a = crowns(THREE), b = crowns(THREE);
  for (const kind of ['IcosahedronGeometry', 'SphereGeometry', 'ConeGeometry']) {
    assert.equal(a[kind].length, 3, kind);
    a[kind].forEach((crown, n) => {
      assert.deepEqual(Array.from(crown.attributes.position.array), Array.from(b[kind][n].attributes.position.array), `${kind} ${n}`);
      crown.computeBoundingBox();
      assert.ok(crown.boundingBox.min.y > -0.05 && crown.boundingBox.max.y < 2.3, `${kind} ${n}: ${crown.boundingBox.min.y} to ${crown.boundingBox.max.y}`);
    });
    // no two of a kind the same shape
    assert.notEqual(a[kind][0].attributes.position.count + a[kind][0].attributes.position.array[7], a[kind][1].attributes.position.count + a[kind][1].attributes.position.array[7]);
  }
});

test('a tree wears the crown of its place: the same on every pass, all three among a wood\'s trees', () => {
  assert.equal(crownOf(120.5, -340.2, 3), crownOf(120.5, -340.2, 3));
  const worn = new Set();
  for (let i = 0; i < 60; i++) worn.add(crownOf(i * 3.7, i * -5.1, 3));
  assert.deepEqual([...worn].sort(), [0, 1, 2]);
});

test('a baked tree stands in the web\'s frame of its crown: on the ground under its trunk, to the crown\'s top, each slab its own part of the sheet', async () => {
  const { FRAMES, SIDES, SLABS, SLICED, leaning, slabs } = await import('../page/trees.js');
  const { existsSync } = await import('node:fs');
  for (const kind of Object.keys(SLICED)) {
    for (const { file, reach } of SLICED[kind]) {
      assert.ok(existsSync(new URL(`../page/textures/trees/${file}.webp`, import.meta.url)), file);
      const s = slabs(kind, reach), f = FRAMES[kind], ys = s.position.filter((_, i) => i % 3 === 1);
      assert.equal(s.position.length / 3, SIDES * SLABS * 4);
      assert.equal(Math.min(...ys), -f.foot / f.up); // the ground: the trunk's foot, under the crown's frame
      assert.equal(Math.max(...ys), f.top);
      assert.ok(s.wide <= 1.3 && s.wide > 0.5, `${file}: ${s.wide} wide`);
      // every corner within the sheet, the slabs' parts apart: side by side across, slab over slab up
      for (let k = 0; k < SIDES * SLABS; k++) {
        const side = Math.floor(k / SLABS), slab = k % SLABS, us = [0, 1, 2, 3].map(c => s.uv[(k * 4 + c) * 2]), vs = [0, 1, 2, 3].map(c => s.uv[(k * 4 + c) * 2 + 1]);
        assert.ok(Math.min(...us) >= side / SIDES - 1e-9 && Math.max(...us) <= (side + 1) / SIDES + 1e-9);
        assert.ok(Math.min(...vs) >= slab / SLABS - 1e-9 && Math.max(...vs) <= (slab + 1) / SLABS + 1e-9);
      }
      // each square drawn from both its faces; every normal a unit, none pointing down
      assert.equal(s.index.length, SIDES * SLABS * 12);
      for (let i = 0; i < s.normal.length; i += 3) {
        assert.ok(Math.abs(Math.hypot(s.normal[i], s.normal[i + 1], s.normal[i + 2]) - 1) < 1e-9);
        assert.ok(s.normal[i + 1] > 0);
      }
    }
    // a turned tree is the same tree turned: as tall, as wide
    const a = slabs(kind, SLICED[kind][0].reach), b = slabs(kind, SLICED[kind][0].reach, 1.3);
    assert.equal(a.wide, b.wide);
    assert.notDeepEqual(a.position, b.position);
  }
  // the web's colour only leans a baked tree's own: a dark green and a light one differ little, a grey leaves it as it is
  const dark = leaning([0.1, 0.2, 0.12]), grey = leaning([0.3, 0.3, 0.3]);
  assert.ok(dark[1] > dark[0] && dark[0] > 0.6 * dark[1]);
  assert.ok(grey[0] === grey[1] && grey[1] === grey[2]);
  // but one darker than the web's own spruces, a route's own leaves' (the Cosmostation's), darkens the picture as much
  const night = leaning([0.05, 0.1, 0.06]);
  assert.ok(Math.abs(night[1] / dark[1] - 0.5) < 1e-9 && leaning([0.1, 0.23, 0.1])[1] === grey[1]);
});

test('a leaning tree stands by its trunk, however it is turned: its pictures moved all one way, lit as before', async () => {
  const { SLICED, slabsOf } = await import('../page/trees.js');
  const [back, aside] = SLICED.IcosahedronGeometry.find(t => t.trunk).trunk, wide = 1.3;
  for (const turn of [0, 1.1]) {
    const plain = slabsOf(wide, -0.5, 2, turn), by = slabsOf(wide, -0.5, 2, turn, 2, [back, aside]);
    // where the trunk is in the pictures: back from the first side seen from, to the right of it
    const x = (back * Math.cos(turn) - aside * Math.sin(turn)) * wide, z = (-back * Math.sin(turn) - aside * Math.cos(turn)) * wide;
    plain.position.forEach((v, i) => assert.ok(Math.abs(v - [x, 0, z][i % 3] - by.position[i]) < 1e-9, `${turn} ${i}`));
    assert.deepEqual([by.normal, by.uv], [plain.normal, plain.uv]);
  }
});

test('a kids\' map\'s fir and oak stand from the ground up as baked trees no wider than their own', async () => {
  const { KIDS, SLICED, slabsOf } = await import('../page/trees.js');
  for (const [kind, k] of Object.entries(KIDS)) {
    assert.ok(SLICED[k.of], kind);
    const s = slabsOf(Math.min(k.wide, k.tall * SLICED[k.of][0].reach), 0, k.tall), ys = s.position.filter((_, i) => i % 3 === 1);
    assert.equal(Math.min(...ys), 0);
    assert.equal(Math.max(...ys), k.tall);
    assert.ok(s.wide <= k.wide);
  }
  // the web's eucalyptus reaches 1.9 m from its trunk (fairy/plants.js): not a poplar's narrow column in its place
  const gum = KIDS.eucalyptus;
  assert.ok(Math.min(gum.wide, gum.tall * SLICED[gum.of][0].reach) >= 1.9);
});

test('on high the baked trees stand to 1200 m, twice the 600 m a tree was seen changing at', async () => {
  const { SLICED_M, NEAR_M } = await import('../page/trees.js');
  assert.ok(SLICED_M >= 1200 && SLICED_M > NEAR_M);
});

// the web's own kinds (js/roadside.js GROWS), read from its file as the page reads it
const { GROWS, VINE_M, CROWN_LEANS } = await (async () => {
  const { runInNewContext } = await import('node:vm'), { readFileSync } = await import('node:fs');
  return runInNewContext(readFileSync(new URL('../../trainer/static/trainer/virtual-ride/js/roadside.js', import.meta.url), 'utf8') + '\n;({ GROWS, VINE_M, CROWN_LEANS })');
})();
const ys = position => position.filter((_, i) => i % 3 === 1);

test('every kind a route\'s data plants has its own pictures or boulders, the pictures carried by the app and light', async () => {
  const { GROWN } = await import('../page/trees.js'), { statSync } = await import('node:fs');
  assert.deepEqual(Object.keys(GROWN).sort(), Object.keys(GROWS).sort(), 'a kind added to GROWS needs its picture: scripts/virtual_ride/bake_trees.py, GROWN');
  for (const [kind, list] of Object.entries(GROWN)) {
    assert.ok(list.length, kind);
    for (const { file, boulders } of list) assert.ok(boulders > 1 || statSync(new URL(`../page/textures/trees/${file}.webp`, import.meta.url)).size < 700000, `${kind}: ${file}`);
  }
});

test('a planted tree stands from the ground to its kind\'s top, no wider than fits; one with a bare trunk whole on squares crossing at the trunk', async () => {
  const { GROWN, SIDES, SLABS, slabs } = await import('../page/trees.js');
  globalThis.GROWS = GROWS;
  for (const [kind, list] of Object.entries(GROWN)) {
    for (const { file, reach, cuts } of list.filter(t => t.reach)) {
      const s = slabs(kind, reach, 0, cuts), g = GROWS[kind], y = ys(s.position);
      assert.ok(Math.abs(Math.min(...y) * g.up + g.foot) < 1e-9 && Math.max(...y) === 1, `${file}: ${Math.min(...y)} to ${Math.max(...y)}`);
      assert.ok(s.wide <= 1.3 && s.wide > 0.8, `${file}: ${s.wide} wide`);
      assert.equal(s.position.length / 12, SIDES * (cuts || SLABS), file);
      assert.ok(s.uv.every(v => v >= 0 && v <= 1), file);
      assert.ok(kind === 'bush' || cuts === 1, `${file}: its trunk would stand there twice`);
      // each square of an uncut one goes through the trunk, which stands at nought
      if (cuts === 1) for (let k = 0; k < s.position.length; k += 12) assert.ok(Math.abs(s.position[k] + s.position[k + 3]) < 1e-9 && Math.abs(s.position[k + 2] + s.position[k + 5]) < 1e-9, file);
    }
  }
  delete globalThis.GROWS;
});

// js/roadside.js offShoulders keeps the leaves at the riders' heads so far off the asphalt: one on a serpentine's slope,
// its trunk at its crown's side, hid the rider for twenty metres (review, 2026-12-26)
test('no crown is drawn farther out from its stem than the web keeps it off the road', async () => {
  const { GROWN, SLICED, slabs } = await import('../page/trees.js');
  globalThis.GROWS = GROWS;
  for (const [kind, list] of Object.entries({ ...SLICED, ...GROWN })) {
    for (const { file, reach, cuts, trunk } of list.filter(t => t.reach)) {
      const { position: p } = slabs(kind, reach, 0, cuts, trunk), out = p.map((x, i) => i % 3 ? 0 : Math.abs(x)).concat(p.map((z, i) => i % 3 === 2 ? Math.abs(z) : 0));
      assert.ok(Math.max(...out) <= CROWN_LEANS, `${file}: ${Math.max(...out)}`);
    }
  }
  delete globalThis.GROWS;
});

test('a vineyard\'s piece of a row is as long as the web\'s, drawn along it and across it from the ground up, its next piece meeting it', async () => {
  const { rowOf } = await import('../page/trees.js');
  const { across, up, foot } = GROWS.vine, s = rowOf(across, VINE_M), zs = s.position.filter((_, i) => i % 3 === 2);
  assert.deepEqual([foot, Math.min(...ys(s.position)), Math.max(...ys(s.position))], [0, 0, 1]);
  assert.ok(up > 1 && Math.abs((Math.max(...zs) - Math.min(...zs)) * across - VINE_M) < 1e-9);
  assert.equal(s.position.length / 12, 2 + VINE_M);
  assert.equal(s.index.length, 12 * (2 + VINE_M)); // from both its faces
  assert.ok(s.uv.every(v => v >= 0 && v <= 1));
  for (let i = 0; i < s.normal.length; i += 3) assert.ok(Math.abs(Math.hypot(s.normal[i], s.normal[i + 1], s.normal[i + 2]) - 1) < 1e-9 && s.normal[i + 1] > 0);
});

test('a planted rock is a boulder in the web\'s lump\'s own box, the same on every computer, no two alike', async () => {
  const { rockShape } = await import('../page/trees.js');
  const from = seed => { let a = seed; return () => (a = (a * 16807) % 2147483647) / 2147483647; };
  const one = rockShape(THREE, from(7)), same = rockShape(THREE, from(7)), other = rockShape(THREE, from(8));
  one.computeBoundingBox();
  const { min, max } = one.boundingBox, near = (a, b) => assert.ok(Math.abs(a - b) < 1e-5, `${a} for ${b}`);
  [[min.x, -1], [max.x, 1], [min.y, -0.1], [max.y, 1], [min.z, -0.8], [max.z, 0.8]].forEach(([a, b]) => near(a, b)); // GROW_SHAPES.rock
  assert.deepEqual(Array.from(one.attributes.position.array), Array.from(same.attributes.position.array));
  assert.notDeepEqual(Array.from(one.attributes.position.array), Array.from(other.attributes.position.array));
});

test('a tree\'s own colour is its leaves\' alone: its bark stays brown or grey', async () => {
  const { LEAF, PLANTED_LIGHT: light, leafTinted, ownTint } = await import('../page/trees.js');
  const { fragmentShader } = THREE.ShaderLib.lambert, tinted = leafTinted(fragmentShader);
  assert.ok(fragmentShader.includes('#include <color_fragment>') && !tinted.includes('#include <color_fragment>'));
  assert.ok(tinted.indexOf('vColor.rgb, leaf)') > tinted.indexOf('#include <map_fragment>')); // told by the picture's own colour
  assert.ok(LEAF[0] < LEAF[1] && tinted.includes(`smoothstep(${LEAF[0].toFixed(3)}, ${LEAF[1].toFixed(3)}`));
  // a planted kind's picture is of its kind's colour already: one without a colour of its own is left as it is
  assert.deepEqual(ownTint([0.2, 0.4, 0.1], [0.2, 0.4, 0.1]), [light, light, light]);
  assert.deepEqual(ownTint([0.4, 0.2, 0.1], [0.2, 0.4, 0.1]), [2 * light, 0.5 * light, light]);
});

// the page as trees.js finds it, a wood of a route's data in it: each { k, x, far, s } of `list`, a kind's trees near the
// road and those far off it two meshes of its own, the trunks of the near ones a third (js/roadside.js addGrown)
async function wood(preset, list, { lost = [], where = { x: 0, z: 0 } } = {}) {
  const { startTrees } = await import('../page/trees.js');
  const scenery = new THREE.Group(), cell = new THREE.Group(), m = new THREE.Matrix4(), material = new THREE.MeshLambertMaterial();
  scenery.add(cell);
  const mesh = (name, all, place) => {
    const im = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), material, all.length); im.name = name;
    all.forEach((t, i) => { place(t, i, im); }); im.computeBoundingSphere(); cell.add(im); return im;
  };
  const of = Map.groupBy(list, t => t.k + (t.far ? ' far' : ''));
  const grown = [...of.values()].map(all => {
    const g = GROWS[all[0].k], im = mesh('grown', all, (t, i, im) => {
      im.setMatrixAt(i, m.makeScale(g.across * (t.s || 1), g.up * (t.s || 1), g.across * (t.s || 1)).setPosition(t.x, g.foot * (t.s || 1), 0)); im.setColorAt(i, new THREE.Color(t.c || g.c));
    });
    im.userData.grows = all[0].k; return im;
  });
  const near = list.filter(t => GROWS[t.k].trunk && !t.far), stems = near.length ? mesh('stems', near, (t, i, im) => im.setMatrixAt(i, m.makeScale(1, GROWS[t.k].trunk, 1).setPosition(t.x, 0, 0))) : null;
  const loaded = [], dressed = [], said = [], warn = console.warn;
  class TextureLoader { load(url, done, _, fail) { const file = url.split('/').pop().replace('.webp', ''); loaded.push(file); setImmediate(lost.includes(file) ? fail : done); return new THREE.Texture(); } }
  Object.assign(globalThis, {
    quality: () => preset, appHooks: { frame: [] }, world: {}, scenery, camera: { position: { ...where } }, treeMat: new THREE.MeshLambertMaterial(), GROWS, VINE_M,
    rng: seed => { let a = seed; return () => (a = (a * 16807) % 2147483647) / 2147483647; },
    window: { THREE: { ...THREE, TextureLoader }, appSoil: { rock: x => dressed.push(x) } },
  });
  console.warn = text => said.push(text);
  startTrees();
  const frame = () => appHooks.frame.forEach(f => f());
  frame();
  const early = cell.children.filter(o => o.name === 'crownsNear').length;
  await new Promise(done => setImmediate(() => setImmediate(done)));
  frame();
  console.warn = warn;
  return { cell, grown, stems, loaded, dressed, said, early, frame, nears: cell.children.filter(o => o.name === 'crownsNear'), done: () => ['quality', 'appHooks', 'world', 'scenery', 'camera', 'treeMat', 'GROWS', 'VINE_M', 'rng', 'window'].forEach(k => delete globalThis[k]) };
}
const heights = im => Array.from({ length: im.count }, (_, i) => im.instanceMatrix.array[16 * i + 5]);

test('a planted wood near the camera stands in its pictures, near the road and far from it alike, the web\'s crowns and trunks under them put away; far off it is the web\'s', async () => {
  for (const preset of ['medium', 'high']) {
    const w = await wood(preset, [{ k: 'pine', x: 20 }, { k: 'pine', x: 5000 }, { k: 'pine', x: 200, far: true, s: 1.2 }, { k: 'pine', x: 5200, far: true }]);
    assert.equal(w.early, 0, 'the web\'s trees stand until the pictures have come');
    assert.ok(w.loaded.includes('pine_a') && w.loaded.includes('pine_b') && !w.loaded.includes('olive'), 'only what this world plants is loaded');
    assert.deepEqual(w.grown.map(im => heights(im).map(h => h > 0)), [[false, true], [false, true]], preset);
    assert.deepEqual(heights(w.stems).map(h => h > 0), [false, true]);
    const shown = w.nears.filter(o => o.visible);
    assert.deepEqual(shown.map(o => o.count).reduce((a, b) => a + b), 2);
    shown.forEach(o => assert.ok(o.castShadow && o.customDepthMaterial && o.material.alphaTest > 0));
    // each where the web's stood and of its size; a tree of no colour of its own as its picture is
    assert.deepEqual(shown.map(o => [o.instanceMatrix.array[12], +o.instanceMatrix.array[5].toFixed(3)]).sort((a, b) => a[0] - b[0]), [[20, 6], [200, 7.2]]);
    shown.forEach(o => Array.from(o.instanceColor.array.slice(0, 3)).forEach(c => assert.ok(Math.abs(c - o.instanceColor.array[0]) < 1e-6)));
    // ridden on to the others: these take their pictures, the first are the web's again
    camera.position.x = 5000; w.frame();
    assert.deepEqual(w.grown.map(im => heights(im).map(h => h > 0)), [[true, false], [true, false]]);
    assert.deepEqual(heights(w.stems).map(h => h > 0), [true, false]);
    w.done();
  }
});

test('of a tree whole on its three squares the one turned edge-on to the eye falls apart, two always drawn; a bush in slabs keeps its own, and is lit by the headlight', async () => {
  const { EDGE_ON, SIDES } = await import('../page/trees.js'), { REAL_LIGHTS } = await import('../page/lamplight.js');
  const w = await wood('high', [{ k: 'cypress', x: 10 }, { k: 'bush', x: 10 }]);
  const drawn = k => {
    const { material } = w.nears.find(o => o.visible && Math.abs(o.instanceMatrix.array[5] - GROWS[k].up) < 1e-3), shader = { ...THREE.ShaderLib.lambert, uniforms: {} };
    material.onBeforeCompile(shader);
    return { key: material.customProgramCacheKey(), edge: shader.fragmentShader.indexOf('dFdx(vViewPosition)'), cut: shader.fragmentShader.indexOf('#include <alphatest_fragment>'), lit: REAL_LIGHTS.map(line => shader.fragmentShader.includes(line)) };
  };
  const whole = drawn('cypress'), slabbed = drawn('bush');
  assert.ok(whole.edge > 0 && whole.edge < whole.cut && slabbed.edge < 0 && slabbed.cut > 0);
  assert.notEqual(whole.key, slabbed.key, 'two programs: three.js would draw both by the first');
  assert.deepEqual([whole.lit, slabbed.lit], [[false, false], [false, true]], 'a crown stands over the beam, a bush in it');
  for (let deg = 0; deg < 180; deg++) {
    const squarely = Array.from({ length: SIDES }, (_, side) => Math.abs(Math.cos((deg - side * 180 / SIDES) * Math.PI / 180))).sort((a, b) => a - b);
    assert.ok(EDGE_ON[0] < EDGE_ON[1] && squarely[1] > EDGE_ON[1], `${deg} ${squarely}`);
  }
  w.done();
});

test('a low bush takes its picture nearer than a tall pine; a rock is a boulder with the grain of rock; low draws none of them', async () => {
  const { GROWN_SEEN } = await import('../page/trees.js');
  const far = GROWN_SEEN.high * (GROWS.bush.foot + GROWS.bush.up) + 20;
  const w = await wood('high', [{ k: 'bush', x: 10, c: '#7a4a3a' }, { k: 'bush', x: far }, { k: 'pine', x: far }, { k: 'rock', x: 15 }]);
  assert.deepEqual(w.grown.map(im => heights(im).map(h => h > 0)), [[false, true], [false], [false]]);
  assert.equal(w.stems.count, 1);
  assert.equal(w.dressed.length, 1);
  const rock = w.nears.find(o => o.visible && o.material === w.dressed[0]);
  assert.ok(rock && rock.receiveShadow && !rock.customDepthMaterial);
  // a bush of a colour of its own: its leaves' tint is that colour over the kind's
  const bush = w.nears.find(o => o.visible && o.count === 1 && o.instanceMatrix.array[12] === 10), [r, g] = bush.instanceColor.array;
  assert.ok(r / g > 1.5, `${r} ${g}`);
  w.done();
  const low = await wood('low', [{ k: 'bush', x: 10 }]);
  assert.deepEqual([low.loaded, low.nears.length, heights(low.grown[0])[0] > 0], [[], 0, true]);
  low.done();
});

test('a planted kind whose picture did not come keeps the web\'s shape, and it is said; the others take theirs', async () => {
  const w = await wood('medium', [{ k: 'olive', x: 10 }, { k: 'cypress', x: 15 }], { lost: ['olive'] });
  assert.ok(w.said.some(text => text.includes('olive.webp')));
  assert.deepEqual(w.grown.map(im => heights(im)[0] > 0), [true, false]);
  assert.deepEqual(heights(w.stems).map(h => h > 0), [true, false]);
  w.done();
});

test('the makers of the models the trees are drawn from are credited in the app', async () => {
  const { readFileSync } = await import('node:fs');
  const baker = readFileSync(new URL('../../scripts/virtual_ride/bake_trees.py', import.meta.url), 'utf8'), credits = readFileSync(new URL('../CREDITS.txt', import.meta.url), 'utf8');
  const models = [...baker.match(/SHA256 = \{([^}]*)\}/)[1].matchAll(/"([a-z0-9_]+)": "[0-9a-f]{64}"/g)].map(m => m[1]);
  assert.ok(models.length >= 6);
  models.forEach(id => assert.ok(credits.includes(`https://polyhaven.com/a/${id}:`), id));
});
