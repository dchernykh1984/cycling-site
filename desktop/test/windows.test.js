import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { buildingsOf, FRONT, HOME_LIT, litHome, startWindows } from '../page/windows.js';

// a wall as the page packs it: two points at its foot, its top, its foot again, its top twice
const wall = (foot, top, x = 0) => [[x, foot, 0], [x + 5, foot, 0], [x + 5, top, 0], [x, foot, 0], [x + 5, top, 0], [x, top, 0]];
const roof = (top, x = 0) => [[x, top, 0], [x + 5, top, 0], [x + 5, top, 5]];
const packed = parts => {
  const position = [], normal = [];
  parts.forEach(([points, up]) => points.forEach(p => { position.push(...p); normal.push(up ? 0 : 1, up ? 1 : 0, 0); }));
  return [position, normal];
};

test('every point of a map\'s buildings knows its building\'s foot, its roof\'s edge and a number of its own', () => {
  const [position, normal] = packed([[wall(98, 110), false], [wall(98, 110), false], [roof(110), true], [wall(40, 95, 60), false], [roof(95, 60), true]]);
  const b = buildingsOf(position, normal), at = i => Array.from(b.subarray(i * 3, i * 3 + 3));
  for (let i = 0; i < 12; i++) assert.deepEqual(at(i).slice(0, 2), [98, 110], `wall point ${i}`);
  for (let i = 12; i < 15; i++) assert.deepEqual(at(i).slice(0, 2), [110, 110], `roof point ${i}`);
  for (let i = 15; i < 21; i++) assert.deepEqual(at(i).slice(0, 2), [40, 95]);
  // one number for all of a building, its roof too, another for the next; each from 1 up to 2: 0 is no building
  const first = at(0)[2], second = at(15)[2];
  for (let i = 0; i < 15; i++) assert.equal(at(i)[2], first);
  for (let i = 15; i < 24; i++) assert.equal(at(i)[2], second);
  assert.notEqual(first, second);
  assert.ok(first >= 1 && first < 2 && second >= 1 && second < 2);
});

// (the maintainer, 2026-12-26: one place looks the same on every route that passes it)
test('a building\'s number is its place\'s, whatever stands before it in the list', () => {
  const house = x => [[wall(98, 110, x), false], [roof(110, x), true]], numbers = parts => buildingsOf(...packed(parts)).filter((v, i) => i % 27 === 2);
  const [a, b, c] = numbers([...house(0), ...house(60), ...house(130)]);
  assert.deepEqual(Array.from(numbers([...house(130), ...house(0)])), [c, a]);
  assert.equal(new Set([a, b, c]).size, 3);
});

// (review, 2026-12-27: a kiosk told grey stood of brick on medium and high)
test('a house whose colour the route tells is known by its number, the one it has else and one more', () => {
  const house = x => [[wall(98, 110, x), false], [roof(110, x), true]], packing = packed([...house(0), ...house(60)]);
  const at = told => { const b = buildingsOf(...packing, told); return [b[2], b[8 * 3 + 2], b[9 * 3 + 2]]; }; // the first's wall and roof, the second's wall
  const [a, , b] = at(), [first, itsRoof, second] = at(new Set([9]));
  assert.deepEqual([first, itsRoof], [a, a]);
  assert.ok(second >= 2 && second < 3 && Math.abs(second - b - 1) < 1e-6);
});

// (2026-12-27: Al-Farabi's cream blocks of flats stood as blue glass)
test('a tower is of glass unless the route tells a wall for it, redder than blue', () => {
  const rule = /float tower = (.*?), panels/.exec(FRONT)[1].replaceAll('wall.', 'w.');
  const step = (a, b) => (b < a ? 0 : 1), tower = new Function('step', 'bKnown', 'bTold', 'vBuild', 'w', `return ${rule}`);
  const of = (colour, told, high = 60) => { const v = parseInt(colour, 16); return tower(step, 1, told, { x: 700, y: 700 + high }, { r: (v >> 16) / 255, b: (v & 255) / 255 }); };
  assert.equal(of('d9cba4', 1), 0);
  assert.equal(of('d9cba4', 0), 1);
  assert.equal(of('b4b6c5', 1), 1);
  assert.equal(of('b4b6c5', 1, 40), 0);
});

// (issue #802: the gorge's cafes and sheds, 3 m high, had slits for windows, cut by the cap)
test('a house of any height has its windows whole between its plinth and its cap', () => {
  const rule = /float slack = .*?fl = fract\(y0 \/ fh\);/.exec(FRONT)[0].replaceAll('float ', 'let ');
  const at = new Function('vBuild', 'vWP', `const { min, max, floor } = Math, bKnown = 1, fract = v => v - floor(v);
    const step = (a, b) => +(b >= a), clamp = (v, a, b) => min(b, max(a, v)), mix = (a, b, k) => a + (b - a) * k;
    let fl; ${rule} return { inWindow: fl >= .2 && fl <= .7 && !cap && !plinth, whole: .5 * fh };`);
  for (let high = 2.5; high < 30; high += 0.1) { // over the land; the page sinks its foot 1.5 m into it
    const windows = []; let begun = null;
    for (let y = 0; y <= high + 0.01; y += 0.01) {
      const { inWindow, whole } = at({ x: -1.5, y: high }, { y });
      if (inWindow && begun == null) begun = y;
      if (!inWindow && begun != null) { windows.push((y - begun) / whole); begun = null; }
    }
    assert.ok(windows.length && windows.every(part => part > 0.95), `${high.toFixed(1)} m: ${windows}`);
  }
});

test('points that are no building of the page\'s are left unknown', () => {
  // a slanted face: its normal neither level nor up
  const position = [0, 0, 0, 1, 0, 0, 1, 1, 1], normal = [0, 0.3, 0.9, 0, 0.3, 0.9, 0, 0.3, 0.9];
  assert.deepEqual(Array.from(buildingsOf(position, normal)), new Array(9).fill(0));
});

// (the maintainer's ticket 812: three thousand houses by the sea, each window a picture of its own)
test('at night a light comes into the glass of a third of a village\'s windows, over what the page does to them', () => {
  const calls = [], material = { onBeforeCompile: () => calls.push('page') }, night = { value: 0.7 }, { lambert } = THREE.ShaderLib;
  const shader = { uniforms: {}, vertexShader: lambert.vertexShader, fragmentShader: lambert.fragmentShader };
  litHome(material, night); material.onBeforeCompile(shader);
  assert.deepEqual([calls, shader.uniforms.uNight, material.needsUpdate], [['page'], night, true]);
  assert.match(shader.vertexShader, /vLit = step\(0\.70, fract\(sin\(dot\(instanceMatrix\[3\]/);
  assert.match(shader.fragmentShader, /<emissivemap_fragment>\s+totalEmissiveRadiance \+= [^;]+ \* vLit \* step\(sampledDiffuseColor\.r, \.5\) \* uNight/);
  assert.ok(THREE.ShaderChunk.map_fragment.includes('vec4 sampledDiffuseColor')); // the glass told from its white frame
  assert.ok(HOME_LIT.includes('pane') && !HOME_LIT.includes('door'));
});

// (review, 2027-01-02: the ribs of a kids' tunnel are of glass by name and of the material half that route is drawn with;
// without a picture to read, its program broke, and the palms, the lighthouse and the gulls were shadows alone)
test('a window\'s light goes to the pictures of windows alone, not to all that is of glass by name', () => {
  const at = (name, material) => Object.assign(new THREE.InstancedMesh(new THREE.BoxGeometry(), material, 1), { name });
  const pane = new THREE.MeshLambertMaterial({ map: new THREE.Texture() }), ribs = new THREE.MeshLambertMaterial(), scenery = new THREE.Scene().add(at('glass', ribs), at('glass', pane));
  const globals = { window: { THREE }, quality: () => 'high', buildingMat: new THREE.MeshLambertMaterial(), osmMat: new THREE.MeshLambertMaterial(), appHooks: { frame: [] }, world: {}, scenery };
  Object.assign(globalThis, globals);
  startWindows({ light: () => null }); appHooks.frame.forEach(hook => hook());
  Object.keys(globals).forEach(name => delete globalThis[name]);
  assert.equal(pane.customProgramCacheKey(), 'home-lit');
  assert.notEqual(ribs.customProgramCacheKey(), 'home-lit');
});
