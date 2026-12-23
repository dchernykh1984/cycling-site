// A far ridge's shade on medium and high (the maintainer, 2026-12-19): where the sun's disc is behind the land
// kilometres off -- the ridge across the valley at sunset --, its light is taken from the land and from all on it, the
// edge as soft as the sun is wide. The near shadows (post.js, high alone) are cast within SHADOW.reach of the rider;
// this is the land's own, from FAR_SUN.from out to FAR_SUN.reach, worked out on a field round the rider and read by
// every lit material -- its sun, the first directional light, times what of its disc a point sees -- and by the
// water's own glint (water.js, streams.js).
import { drawnLand, landGrid } from './rocks.js';

// side: the field's square round the rider, metres, of cells a side -- at 12 km its edge stood as a straight seam on
// the slopes 6 km off at a low sun, and it fades out over its outer `edge` share (review); from, reach: the land looked
// at on the way to the sun, its first step and how it grows, never past grid, the heights' own cells -- grown on, its
// steps passed over a ridge's top 5 km off and shaded nothing; disc: the sun's width; turn, move: how far the sun turns
// (some 24 s), the rider rides, before the field is worked out anew; budgetMs: its work a frame -- three rows at once
// cost a frame on high 2.5 ms, a strip's first heights up to 9 ms (review); fadeMs: a new field taking the old one's
// place, never at once: its soft edge stepped by a fifth of the sun's light every 24 s (review); jump: how far the sun
// moves on while a field is worked out before it is begun again -- the sky's time changed; at turn, a field whose work
// outlasts the sun's course of 24 s, as on a slow computer, was begun again for ever and never shown (review)
export const FAR_SUN = {
  side: 24000, cells: 256, edge: 0.08, from: 150, reach: 20000, step: 50, growth: 1.04, grid: 100,
  disc: 0.53 * Math.PI / 180, turn: 0.1 * Math.PI / 180, jump: Math.PI / 180, move: 3000, budgetMs: 1, fadeMs: 3000,
  sweepMs: 500,
};

// What of the sun's disc a point sees past the land toward it, 0 to 1: the land's highest angle on the way against
// the sun's, half the disc seen where they meet. heightAt (x, z) => the ground's height, or null where none is drawn;
// sun: the unit way to the sun.
export function sunSeen(heightAt, x, z, sun, opts = FAR_SUN) {
  const flat = Math.hypot(sun.x, sun.z), h0 = heightAt(x, z);
  if (flat < 1e-6 || h0 == null) return 1;
  const ux = sun.x / flat, uz = sun.z / flat, sunAngle = Math.atan2(sun.y, flat);
  let top = -Infinity;
  for (let d = opts.from, step = opts.step; d <= opts.reach; d += step, step = Math.min(step * opts.growth, opts.grid)) {
    const h = heightAt(x + ux * d, z + uz * d);
    if (h != null) top = Math.max(top, Math.atan2(h - h0, d));
  }
  return Math.min(1, Math.max(0, (sunAngle - top) / opts.disc + 0.5));
}

// Heights on a grid of `cell` metres from (x0, z0), n a side, each worked out once when first asked for: fn (x, z) =>
// the height, or null. Gives (x, z) => the height between its four nodes, null off the grid or by a node with none.
export function lazyGrid(fn, x0, z0, cell, n) {
  const v = new Float32Array(n * n).fill(NaN), NONE = -1e9;
  const node = (i, j) => {
    const k = j * n + i;
    if (Number.isNaN(v[k])) { const h = fn(x0 + i * cell, z0 + j * cell); v[k] = h == null ? NONE : h; }
    return v[k];
  };
  return (x, z) => {
    const fx = (x - x0) / cell, fz = (z - z0) / cell, i = Math.floor(fx), j = Math.floor(fz);
    if (i < 0 || j < 0 || i >= n - 1 || j >= n - 1) return null;
    const a = node(i, j), b = node(i + 1, j), c = node(i, j + 1), d = node(i + 1, j + 1);
    if (a === NONE || b === NONE || c === NONE || d === NONE) return null;
    const tx = fx - i, tz = fz - j;
    return (a * (1 - tx) + b * tx) * (1 - tz) + (c * (1 - tx) + d * tx) * tz;
  };
}

// the world's ground as drawn, (x, z) => its height: the land within its grid, the far range's relief past it as drawn
// (js/world.js farReliefAt: its own grid, lower with the earth's curve), none where neither is
function groundAt(T, land) {
  const near = land && drawnLand(land), g = land && landGrid(land);
  const [xa, xb, za, zb] = g ? [Math.min(g.x0, g.x1), Math.max(g.x0, g.x1), Math.min(g.z0, g.z1), Math.max(g.z0, g.z1)] : [0, -1, 0, -1];
  return (x, z) => (near && x >= xa && x <= xb && z >= za && z <= zb ? near(x, z) : typeof farReliefAt === 'function' ? farReliefAt(T, x, z) : null);
}

// The field as every shader reads it: two fields, the older fading into the newer (farSunMix), each its texture and
// its box [x0, z0, 1/side, 1/side] -- a box of no size none --, and whether the sun is up to be shaded at all. Made
// once, shared by every material; startFarSun gives them their values.
export const FAR_SUN_UNIFORMS = {
  farSunMap0: { value: null }, farSunBox0: { value: [0, 0, 0, 0] }, farSunMap1: { value: null }, farSunBox1: { value: [0, 0, 0, 0] },
  farSunMix: { value: 1 }, farSunOn: { value: 0 },
};
// what of the sun a point at (x, z) on the ground sees, for any shader: 1 off the fields, fading to 1 over their edge
export const FIELD_GLSL = `uniform sampler2D farSunMap0;
uniform sampler2D farSunMap1;
uniform vec4 farSunBox0;
uniform vec4 farSunBox1;
uniform float farSunMix;
uniform float farSunOn;
float farSunField( sampler2D map, vec4 box, vec2 xz ) {
  vec2 uv = ( xz - box.xy ) * box.zw;
  if ( box.z <= 0.0 || uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0 ) return 1.0;
  float edge = min( min( uv.x, uv.y ), min( 1.0 - uv.x, 1.0 - uv.y ) );
  return mix( 1.0, texture2D( map, uv ).r, smoothstep( 0.0, ${FAR_SUN.edge.toFixed(3)}, edge ) );
}
float farSunAt( vec2 xz ) {
  if ( farSunOn < 0.5 ) return 1.0;
  return mix( farSunField( farSunMap0, farSunBox0, xz ), farSunField( farSunMap1, farSunBox1, xz ), farSunMix );
}
`;

// the shader's part: each point's place on the ground, and the sun's light times what of it the field says it sees
const VERTEX_PLACE = `
vec4 farSunWorld = vec4( transformed, 1.0 );
#ifdef USE_BATCHING
  farSunWorld = batchingMatrix * farSunWorld;
#endif
#ifdef USE_INSTANCING
  farSunWorld = instanceMatrix * farSunWorld;
#endif
vFarSunXZ = ( modelMatrix * farSunWorld ).xz;`;
export const SUN_INFO = 'getDirectionalLightInfo( directionalLight, directLight );';
// sh: a lit material's shader as onBeforeCompile gives it; lights: three's lights_fragment_begin. The sun is the first
// directional light: the first casting a shadow on high, the first put into the scene (js/render.js) on medium, before
// the moon's (sky.js).
export function patchShader(sh, lights) {
  Object.assign(sh.uniforms, FAR_SUN_UNIFORMS);
  sh.vertexShader = 'varying vec2 vFarSunXZ;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>' + VERTEX_PLACE);
  // the lighting's text written in where it is still an include, then its sun's line: another patch of the same text
  // (lamplight.js, a baked tree's) may have written it in first, and a replace of the include found nothing (review)
  const include = '#include <lights_fragment_begin>', text = sh.fragmentShader.includes(include) ? sh.fragmentShader.replace(include, lights) : sh.fragmentShader;
  sh.fragmentShader = FIELD_GLSL + 'varying vec2 vFarSunXZ;\n' + text.replace(SUN_INFO, `${SUN_INFO}\n\t\t#if ( UNROLLED_LOOP_INDEX == 0 )\n\t\tdirectLight.color *= farSunAt( vFarSunXZ );\n\t\t#endif`);
}

// A lit material made to read the field: its own hook first, with itself for `this`; its program kept apart from the
// same material's without the field. Gives whether it was hooked now (never twice, never a material not lit).
export function hookMaterial(m, THREE, hooked) {
  const lit = m && m.lights !== false && (m.isMeshLambertMaterial || m.isMeshStandardMaterial || m.isMeshPhongMaterial || m.isMeshToonMaterial);
  if (!lit || hooked.has(m)) return false;
  hooked.add(m);
  const prior = m.onBeforeCompile, priorText = prior.toString();
  const ownKey = m.customProgramCacheKey !== THREE.Material.prototype.customProgramCacheKey ? m.customProgramCacheKey.bind(m) : null;
  m.onBeforeCompile = function (sh, renderer) { prior.call(this, sh, renderer); patchShader(sh, THREE.ShaderChunk.lights_fragment_begin); };
  m.customProgramCacheKey = () => (ownKey ? ownKey() : priorText) + '|farSun';
  return true;
}

export function startFarSun(sky) {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const n = FAR_SUN.cells, U = FAR_SUN_UNIFORMS, cell = FAR_SUN.side / n;
  const texture = () => {
    const t = new THREE.DataTexture(new Uint8Array(n * n).fill(255), n, n, THREE.RedFormat, THREE.UnsignedByteType);
    t.magFilter = t.minFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true;
    return t;
  };
  U.farSunMap0.value = texture(); U.farSunMap1.value = texture();
  const hooked = new WeakSet();
  // a material compiled before it was hooked is compiled again; one not drawn yet only once, with the field
  const sweep = () => scene.traverse(o => {
    if (!o.isMesh) return;
    [].concat(o.material).forEach(m => { if (hookMaterial(m, THREE, hooked) && renderer.properties.get(m).currentProgram) m.needsUpdate = true; });
  });
  let built = null, ground = null, field = null, job = null, sweptAt = 0, fadeAt = -Infinity, heights = null;
  const work = new Uint8Array(n * n);
  const turned = (a, b, by = FAR_SUN.turn) => Math.acos(Math.min(1, a.x * b.x + a.y * b.y + a.z * b.z)) > by;
  // the field anew round (cx, cz) for the sun as it stands, its heights kept while its middle stays: worked out for a
  // millisecond a frame, shown once whole
  const start = (cx, cz, sun) => {
    const reach = FAR_SUN.side / 2 + FAR_SUN.reach;
    if (!heights || heights.cx !== cx || heights.cz !== cz) heights = { cx, cz, at: lazyGrid(ground, cx - reach, cz - reach, FAR_SUN.grid, Math.ceil(2 * reach / FAR_SUN.grid) + 1) };
    return { cx, cz, sun: { x: sun.x, y: sun.y, z: sun.z }, x0: cx - FAR_SUN.side / 2, z0: cz - FAR_SUN.side / 2, k: 0 };
  };
  const step = j => {
    const until = performance.now() + FAR_SUN.budgetMs;
    do {
      const i = j.k % n, r = Math.floor(j.k / n);
      work[j.k] = Math.round(255 * sunSeen(heights.at, j.x0 + (i + 0.5) * cell, j.z0 + (r + 0.5) * cell, j.sun));
      j.k++;
    } while (j.k < n * n && performance.now() < until);
    return j.k >= n * n;
  };
  // the newer field becomes the older, the one worked out the newer: the older's texture filled anew
  // stale: whether the field on screen was worked out for a sun since jumped, by the sun as it stands -- the frame
  // hook's own rule, so a field shading nothing never comes back whole at a renewal's end (review)
  const show = (j, stale) => {
    const older = U.farSunMap1.value, newer = U.farSunMap0.value;
    newer.image.data.set(work); newer.needsUpdate = true;
    // the old field fades out, unless it shades nothing: the new one fades in from none then
    U.farSunMap0.value = older; U.farSunBox0.value = field && !stale ? U.farSunBox1.value : [0, 0, 0, 0];
    U.farSunMap1.value = newer; U.farSunBox1.value = [j.x0, j.z0, 1 / FAR_SUN.side, 1 / FAR_SUN.side];
    U.farSunMix.value = 0; fadeAt = performance.now(); field = j;
  };
  appHooks.frame.push(() => {
    if (built !== world) {
      built = world; field = null; job = null; ground = null; heights = null; sweptAt = 0;
      U.farSunOn.value = 0; U.farSunMix.value = 1; U.farSunBox0.value = [0, 0, 0, 0]; U.farSunBox1.value = [0, 0, 0, 0];
    }
    if (!world || !world.T || !scenery || typeof playerAvatar === 'undefined') return;
    U.farSunMix.value = Math.min(1, (performance.now() - fadeAt) / FAR_SUN.fadeMs);
    const sun = sky.sunDirection();
    // a field worked out for a sun since jumped -- the sky's time changed, a group ride's clock taken -- shades nothing,
    // at once: a sunset's shade lay over the valley at noon till the new field was whole (review)
    const stale = field && turned(sun, field.sun, FAR_SUN.jump);
    // the sun down: nothing to take its light from; the field kept, shading a sun come back where it was
    U.farSunOn.value = sun.y >= -0.02 && field && !stale ? 1 : 0;
    if (sun.y < -0.02) { job = null; return; }
    if (!ground) { let land = null; scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; }); ground = groundAt(world.T, land); }
    const at = figureInView().g.position; // round the rider in view: the one watched, else one's own (js/watch.js)
    // a field begun for a sun since jumped -- the sky's time changed -- is begun again
    if (job && turned(sun, job.sun, FAR_SUN.jump)) job = null;
    const far = !field || Math.hypot(at.x - field.cx, at.z - field.cz) > FAR_SUN.move;
    if (!job && (far || turned(sun, field.sun)) && (U.farSunMix.value >= 1 || stale)) job = start(far ? at.x : field.cx, far ? at.z : field.cz, sun);
    if (job && step(job)) { show(job, stale); job = null; U.farSunOn.value = 1; }
  });
  // after every module's frame hook, before the frame is drawn: what they add on a new world's first frame is hooked
  // before its first compiling, once -- from the frame hook, those started after this one were compiled twice (review)
  appHooks.placed.push(() => {
    if (Date.now() - sweptAt > FAR_SUN.sweepMs) { sweptAt = Date.now(); sweep(); }
  });
  return { on: () => U.farSunOn.value > 0 };
}
