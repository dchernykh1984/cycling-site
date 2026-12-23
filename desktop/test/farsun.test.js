import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { FAR_SUN, FAR_SUN_UNIFORMS, SUN_INFO, hookMaterial, lazyGrid, patchShader, startFarSun, sunSeen } from '../page/farsun.js';

const { ShaderChunk, ShaderLib } = THREE;

// a plain with a ridge across it: 500 m high from x = 2200 to 2800 m, its sides falling 1 in 2
const ridge = x => Math.max(0, Math.min(500, 500 - (Math.abs(x - 2500) - 300) * 0.5));
const plain = (x, z) => ridge(x);
// the way to a sun 5 degrees up, over the ridge (+x)
const deg = Math.PI / 180, low = { x: Math.cos(5 * deg), y: Math.sin(5 * deg), z: 0 };

test("a far ridge between a point and a low sun shades it, a point far enough off sees the sun past it (2026-12-19)", () => {
  assert.equal(sunSeen(plain, 0, 0, low), 0, '2.2 km off, the ridge stands 13 degrees up');
  assert.equal(sunSeen(plain, -12000, 0, low), 1, '14.2 km off, 2 degrees up');
  // where the ridge's top stands as high as the sun: the disc half seen, the edge a band as wide as the sun is
  const edge = 2200 - 500 / Math.tan(5 * deg);
  const half = sunSeen(plain, edge, 0, low);
  assert.ok(half > 0.2 && half < 0.8, `half the disc at the edge: ${half}`);
  assert.ok(sunSeen(plain, edge - 450, 0, low) > half && sunSeen(plain, edge + 450, 0, low) < half, 'more of it further off');
});

test("a sun behind the point or overhead is seen whole, and a point with no ground under it is left lit", () => {
  const behind = { x: -low.x, y: low.y, z: 0 };
  assert.equal(sunSeen(plain, 0, 0, behind), 1);
  assert.equal(sunSeen(plain, 0, 0, { x: 0, y: 1, z: 0 }), 1);
  assert.equal(sunSeen(() => null, 0, 0, low), 1);
  // a ridge past the land looked at, past FAR_SUN.reach, shades nothing
  assert.equal(sunSeen(x => (Math.abs(x - FAR_SUN.reach - 3000) < 1000 ? 9000 : 0), 0, 0, low), 1);
});

test('the heights grid works out a node once, when first asked, and lies between its nodes', () => {
  let asked = 0;
  const at = lazyGrid((x, z) => { asked++; return x + 2 * z; }, 0, 0, 100, 10);
  assert.equal(at(150, 250), 150 + 500);
  assert.equal(asked, 4);
  at(160, 260);
  assert.equal(asked, 4, 'the same four nodes');
  assert.equal(at(-1, 0), null);
  assert.equal(at(950, 0), null, 'past the last node');
  const holed = lazyGrid((x, z) => (x === 100 ? null : 1), 0, 0, 100, 4);
  assert.equal(holed(50, 50), null, 'a node with no ground');
});

test("every lit material's sun is taken as much as the field says, the moon's light left alone", () => {
  // three's chunk names the light once, in its loop over the directional lights: a newer three moving it fails here
  assert.equal(ShaderChunk.lights_fragment_begin.split(SUN_INFO).length - 1, 1);
  for (const kind of ['lambert', 'phong', 'standard']) {
    const sh = { uniforms: {}, vertexShader: ShaderLib[kind].vertexShader, fragmentShader: ShaderLib[kind].fragmentShader };
    patchShader(sh, ShaderChunk.lights_fragment_begin);
    assert.equal(sh.uniforms.farSunMap1, FAR_SUN_UNIFORMS.farSunMap1, 'one field for every material');
    assert.ok(sh.vertexShader.includes('#include <project_vertex>\nvec4 farSunWorld'), kind);
    assert.ok(!sh.fragmentShader.includes('#include <lights_fragment_begin>'), kind);
    const loop = sh.fragmentShader.slice(sh.fragmentShader.indexOf('for ( int i = 0; i < NUM_DIR_LIGHTS'));
    assert.ok(loop.indexOf('#if ( UNROLLED_LOOP_INDEX == 0 )\n\t\tdirectLight.color *= farSunAt( vFarSunXZ );') > loop.indexOf(SUN_INFO), kind);
  }
});

test("a material hooked keeps its own hook, called as itself, and a program of its own (review)", () => {
  const hooked = new WeakSet(), shader = () => ({ uniforms: {}, vertexShader: ShaderLib.lambert.vertexShader, fragmentShader: ShaderLib.lambert.fragmentShader });
  const plain = new THREE.MeshLambertMaterial(), unhooked = new THREE.MeshLambertMaterial();
  const own = new THREE.MeshLambertMaterial();
  own.onBeforeCompile = function (sh) { sh.marked = this; };
  const keyed = new THREE.MeshStandardMaterial();
  keyed.customProgramCacheKey = () => 'its own';
  assert.ok(hookMaterial(plain, THREE, hooked) && hookMaterial(own, THREE, hooked) && hookMaterial(keyed, THREE, hooked));
  assert.equal(hookMaterial(plain, THREE, hooked), false, 'once');
  assert.equal(hookMaterial(new THREE.MeshBasicMaterial(), THREE, hooked), false, 'no light, no shade');
  const sh = shader();
  own.onBeforeCompile(sh);
  assert.equal(sh.marked, own, 'its own hook, with itself for this');
  assert.ok(sh.fragmentShader.includes('farSunAt( vFarSunXZ )'), 'and the shade');
  const keys = [plain, own, keyed, unhooked].map(m => m.customProgramCacheKey());
  assert.equal(new Set(keys).size, 4, keys.join(' / '));
  assert.equal(keys[2], 'its own|farSun');
});

test("a lake's and a river's glint of the sun are taken in a far ridge's shade too (review)", () => {
  for (const file of ['water.js', 'streams.js']) {
    const code = readFileSync(new URL(`../page/${file}`, import.meta.url), 'utf8');
    assert.ok(code.includes('...FAR_SUN_UNIFORMS') && code.includes('FIELD_GLSL') && code.includes('farSunAt(vWP.xz)'), file);
  }
});

test('the app starts the shade with its sky', () => {
  const app = readFileSync(new URL('../page/app.js', import.meta.url), 'utf8');
  assert.ok(app.includes("import { startFarSun } from './farsun.js';") && /^window\.appFarSun = startFarSun\(window\.appSky\);/m.test(app));
});

// a low sun `up` degrees high, in the east (+x) or the west (-1)
const sunAt = (up, east = 1) => ({ x: east * Math.cos(up * deg), y: Math.sin(up * deg), z: 0 });

// startFarSun as the page runs it (js/loop.js): the page's globals stood in for -- the far range's relief the ridge --,
// a field of 32 cells a side, the clock the test's own: `step` milliseconds a reading, so a field takes frames as on a
// slow computer, none a whole field a frame
function startPage(t, { step = 0 } = {}) {
  const clock = { now: 0, step };
  t.mock.method(performance, 'now', () => (clock.now += clock.step));
  const sun = sunAt(5);
  Object.assign(globalThis, {
    window: globalThis, THREE, quality: () => 'high', appHooks: { frame: [], placed: [] }, scene: new THREE.Scene(),
    renderer: { properties: { get: () => ({}) } }, world: { T: {} }, scenery: new THREE.Group(),
    playerAvatar: { g: { position: { x: 0, z: 0 } } }, farReliefAt: (T, x) => ridge(x),
  });
  // the figure of the rider in view, as the page's js/watch.js gives it: one's own, nobody watched
  globalThis.figureInView = () => globalThis.playerAvatar;
  // the shared uniforms as a page starts with them, whatever the test before left: a loop waiting for the shade began
  // with it on and ran no frame
  FAR_SUN_UNIFORMS.farSunOn.value = 0;
  FAR_SUN_UNIFORMS.farSunMix.value = 1;
  const cells = FAR_SUN.cells;
  FAR_SUN.cells = 32;
  const shade = startFarSun({ sunDirection: () => sun });
  FAR_SUN.cells = cells;
  const frame = () => { appHooks.frame.forEach(hook => hook(1 / 60)); appHooks.placed.forEach(hook => hook()); };
  // what the newer field holds of the sun in its first row's cell i: its middle at x = -12000 + (i + 0.5) * 750 m
  const seen = i => FAR_SUN_UNIFORMS.farSunMap1.value.image.data[i];
  return { clock, sun, shade, frame, seen };
}

test("a field is shown though the sun moves on while it is worked out, as on a slow computer (review)", t => {
  const page = startPage(t, { step: 0.25 }); // some four cells a frame: the field's 1024 in some 250 frames
  let frames = 0, up = 5;
  for (; frames < 3000 && !page.shade.on(); frames++) { up += 0.001; Object.assign(page.sun, sunAt(up)); page.frame(); }
  assert.ok(page.shade.on(), `no field after ${frames} frames`);
  assert.ok(up - 5 > FAR_SUN.turn / deg, `the sun turned ${up - 5} degrees meanwhile, past the step a field is renewed at`);
});

test("a field begun for a sun that jumped -- the sky's time changed -- is begun again for the sun as it stands", t => {
  const page = startPage(t, { step: 0.25 });
  for (let f = 0; f < 50; f++) page.frame(); // the low eastern sun's field begun
  assert.equal(page.shade.on(), false);
  Object.assign(page.sun, sunAt(5, -1)); // the sun low in the west
  for (let f = 0; f < 3000 && !page.shade.on(); f++) page.frame();
  assert.equal(page.seen(16), 255, 'west of the ridge, in the western sun');
  assert.equal(page.seen(22), 0, 'east of the ridge, in its shade');
});

test("a field worked out for a sun since jumped shades nothing at once, the new one fading in from none (review)", t => {
  const page = startPage(t, { step: 0.25 });
  for (let f = 0; f < 3000 && !page.shade.on(); f++) page.frame(); // the low sun's field: the valley in the ridge's shade
  Object.assign(page.sun, sunAt(60)); // the sky's clock taken from the site, a group ride's: the sun high at once
  page.frame();
  assert.equal(page.shade.on(), false, "the low sun's shade lies on under the high sun");
  for (let f = 0; f < 3000 && !page.shade.on(); f++) page.frame();
  assert.equal(page.shade.on(), true);
  assert.deepEqual(FAR_SUN_UNIFORMS.farSunBox0.value, [0, 0, 0, 0], 'the new field fades in from none');
  assert.equal(page.seen(16), 255, 'the high sun seen past the ridge');
});

test('below the horizon the field shades nothing, and shades again a sun come back where it was', t => {
  const page = startPage(t);
  Object.assign(page.sun, sunAt(-0.9)); // on the horizon's line, its light not yet gone
  page.frame();
  assert.equal(page.shade.on(), true);
  const kept = Array.from(FAR_SUN_UNIFORMS.farSunMap1.value.image.data);
  Object.assign(page.sun, sunAt(-1.5)); // down, nearer the field's sun than a jump
  page.frame();
  assert.equal(page.shade.on(), false);
  Object.assign(page.sun, sunAt(-0.9)); // the sky's time set back
  page.frame();
  assert.equal(page.shade.on(), true);
  assert.deepEqual(Array.from(FAR_SUN_UNIFORMS.farSunMap1.value.image.data), kept);
});

test('a field renewed as the sun goes on keeps the shade on, the old field fading out (review)', t => {
  const page = startPage(t, { step: 0.25 });
  for (let f = 0; f < 3000 && !page.shade.on(); f++) page.frame();
  const first = FAR_SUN_UNIFORMS.farSunMap1.value, box = FAR_SUN_UNIFORMS.farSunBox1.value;
  page.clock.now += FAR_SUN.fadeMs; // its fading in over
  Object.assign(page.sun, sunAt(5.2)); // past the step a field is renewed at, short of a jump
  let frames = 0;
  for (; frames < 3000 && FAR_SUN_UNIFORMS.farSunMap1.value === first; frames++) {
    page.frame();
    assert.equal(page.shade.on(), true, `the shade off ${frames} frames into the renewal`);
  }
  assert.notEqual(FAR_SUN_UNIFORMS.farSunMap1.value, first, 'the field renewed');
  assert.equal(FAR_SUN_UNIFORMS.farSunBox0.value, box, 'the old field the one fading out');
});

test('a new field fades in over its seconds, and none is begun till the last one has (review)', t => {
  const page = startPage(t);
  page.frame(); // the first field, round the rider at 0
  playerAvatar.g.position.x = 4000; // ridden on past FAR_SUN.move
  page.clock.now += FAR_SUN.fadeMs / 2;
  page.frame();
  assert.equal(FAR_SUN_UNIFORMS.farSunMix.value, 0.5);
  assert.equal(FAR_SUN_UNIFORMS.farSunBox1.value[0], -FAR_SUN.side / 2, 'still the first field');
  page.clock.now += FAR_SUN.fadeMs / 2;
  page.frame();
  const boxes = [FAR_SUN_UNIFORMS.farSunBox0.value[0], FAR_SUN_UNIFORMS.farSunBox1.value[0]];
  assert.deepEqual(boxes, [-FAR_SUN.side / 2, 4000 - FAR_SUN.side / 2], 'the first field the older, the new round the rider');
  assert.equal(FAR_SUN_UNIFORMS.farSunMix.value, 0, 'the new one fading in');
});

test("what a module started after the shade adds on a world's first frame is hooked before that frame is drawn (review)", t => {
  const page = startPage(t);
  const late = new THREE.MeshLambertMaterial();
  appHooks.frame.push(() => { if (!scene.children.length) scene.add(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), late)); });
  page.frame(); // the frame hooks, then the placed ones: js/loop.js draws the frame after both
  assert.ok(late.customProgramCacheKey().endsWith('|farSun'));
});
