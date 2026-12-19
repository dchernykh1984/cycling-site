// A far ridge's shade on medium and high (the maintainer, 2026-12-19): where the sun's disc is behind the land
// kilometres off -- the ridge across the valley at sunset --, its light is taken from the land and from all on it, the
// edge as soft as the sun is wide. The near shadows (post.js, high alone) are cast within SHADOW.reach of the rider;
// this is the land's own, from FAR_SUN.from out to FAR_SUN.reach, worked out on a field round the rider and read by
// every lit material: its sun, the first directional light, times what of its disc a point sees.
import { drawnLand, landGrid } from './rocks.js';

// side: the field's square round the rider, metres, of cells a side; from, reach: the land looked at on the way to the
// sun, its first step and how it grows, never past grid, the heights' own cells -- grown on, its steps passed over a
// ridge's top 5 km off and shaded nothing; disc: the sun's width; turn, move: how far the sun turns (every 24 s or so),
// the rider rides, before the field is worked out anew; rows: the field's rows worked out a frame -- three cost a frame
// on high 2.5 ms (152 fps to 116 uncapped), one 0.8
export const FAR_SUN = {
  side: 12000, cells: 192, from: 150, reach: 20000, step: 50, growth: 1.04, grid: 100, disc: 0.53 * Math.PI / 180,
  turn: 0.1 * Math.PI / 180, move: 2000, rows: 1, sweepMs: 500,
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

// the world's ground as drawn, (x, z) => its height: the land within its grid, the far range's relief past it (drawn
// lower with the earth's curve, js/world.js addRelief), none where neither is
function groundAt(T, land) {
  const near = land && drawnLand(land), g = land && landGrid(land);
  const [xa, xb, za, zb] = g ? [Math.min(g.x0, g.x1), Math.max(g.x0, g.x1), Math.min(g.z0, g.z1), Math.max(g.z0, g.z1)] : [0, -1, 0, -1];
  return (x, z) => {
    if (near && x >= xa && x <= xb && z >= za && z <= zb) return near(x, z);
    const far = typeof reliefAt === 'function' ? reliefAt(T, x, z) : null;
    return far == null ? null : far - (x * x + z * z) / (2 * EARTH_R) * REFRACTION;
  };
}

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
const FRAGMENT_HEAD = `uniform sampler2D farSunMap;
uniform vec4 farSunBox;
uniform float farSunOn;
varying vec2 vFarSunXZ;
float farSunSeen() {
  vec2 uv = ( vFarSunXZ - farSunBox.xy ) * farSunBox.zw;
  if ( farSunOn < 0.5 || uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0 ) return 1.0;
  return texture2D( farSunMap, uv ).r;
}
`;
export const SUN_INFO = 'getDirectionalLightInfo( directionalLight, directLight );';
// sh: a lit material's shader as onBeforeCompile gives it; uniforms: the field's, shared by every material; lights:
// three's lights_fragment_begin. The sun is the first directional light: the first casting a shadow on high, the first
// put into the scene (js/render.js) on medium, before the moon's (sky.js).
export function patchShader(sh, uniforms, lights) {
  Object.assign(sh.uniforms, { farSunMap: uniforms.map, farSunBox: uniforms.box, farSunOn: uniforms.on });
  sh.vertexShader = 'varying vec2 vFarSunXZ;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>' + VERTEX_PLACE);
  const seen = lights.replace(SUN_INFO, `${SUN_INFO}\n\t\t#if ( UNROLLED_LOOP_INDEX == 0 )\n\t\tdirectLight.color *= farSunSeen();\n\t\t#endif`);
  sh.fragmentShader = FRAGMENT_HEAD + sh.fragmentShader.replace('#include <lights_fragment_begin>', seen);
}

export function startFarSun(sky) {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const n = FAR_SUN.cells, data = new Uint8Array(n * n).fill(255);
  const map = new THREE.DataTexture(data, n, n, THREE.RedFormat, THREE.UnsignedByteType);
  map.magFilter = map.minFilter = THREE.LinearFilter; map.wrapS = map.wrapT = THREE.ClampToEdgeWrapping; map.needsUpdate = true;
  const uniforms = { map: { value: map }, box: { value: new THREE.Vector4(0, 0, 0, 0) }, on: { value: 0 } };
  const lit = m => m && m.lights !== false && (m.isMeshLambertMaterial || m.isMeshStandardMaterial || m.isMeshPhongMaterial || m.isMeshToonMaterial);
  const hooked = new WeakSet(), defaultKey = THREE.Material.prototype.customProgramCacheKey;
  // a lit material reads the field: its own hook first, its program kept apart from the same material's without it
  const hook = m => {
    if (!lit(m) || hooked.has(m)) return;
    hooked.add(m);
    const prior = m.onBeforeCompile, ownKey = m.customProgramCacheKey !== defaultKey ? m.customProgramCacheKey.bind(m) : null, priorText = prior.toString();
    m.onBeforeCompile = function (sh, renderer) { prior.call(this, sh, renderer); patchShader(sh, uniforms, THREE.ShaderChunk.lights_fragment_begin); };
    m.customProgramCacheKey = () => (ownKey ? ownKey() : priorText) + '|farSun';
    m.needsUpdate = true;
  };
  let built = null, ground = null, field = null, job = null, sweptAt = 0;
  const work = new Uint8Array(n * n);
  // the field anew round (cx, cz) for the sun as it stands: a few rows a frame, shown once whole
  const start = (cx, cz, sun) => {
    const reach = FAR_SUN.side / 2 + FAR_SUN.reach, cells = Math.ceil(2 * reach / FAR_SUN.grid) + 1;
    const heights = lazyGrid(ground, cx - reach, cz - reach, FAR_SUN.grid, cells), cell = FAR_SUN.side / n;
    const x0 = cx - FAR_SUN.side / 2, z0 = cz - FAR_SUN.side / 2, s = { x: sun.x, y: sun.y, z: sun.z };
    return { cx, cz, sun: s, x0, z0, row: 0, step: () => {
      for (let r = 0; r < FAR_SUN.rows && job.row < n; r++, job.row++) {
        for (let i = 0; i < n; i++) work[job.row * n + i] = Math.round(255 * sunSeen(heights, x0 + (i + 0.5) * cell, z0 + (job.row + 0.5) * cell, s));
      }
      return job.row >= n;
    } };
  };
  appHooks.frame.push(() => {
    if (built !== world) { built = world; field = null; job = null; uniforms.on.value = 0; ground = null; }
    if (!world || !world.T || !scenery || typeof playerAvatar === 'undefined') return;
    if (Date.now() - sweptAt > FAR_SUN.sweepMs) { sweptAt = Date.now(); scene.traverse(o => { if (o.isMesh) [].concat(o.material).forEach(hook); }); }
    const sun = sky.sunDirection();
    if (sun.y < -0.02) { uniforms.on.value = 0; return; } // the sun down: nothing to take its light from
    if (!ground) { let land = null; scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; }); ground = groundAt(world.T, land); }
    const at = playerAvatar.g.position;
    const stale = !field || Math.acos(Math.min(1, sun.x * field.sun.x + sun.y * field.sun.y + sun.z * field.sun.z)) > FAR_SUN.turn
      || Math.hypot(at.x - field.cx, at.z - field.cz) > FAR_SUN.move;
    if (!job && stale) job = start(at.x, at.z, sun);
    if (job && job.step()) {
      data.set(work); map.needsUpdate = true;
      uniforms.box.value.set(job.x0, job.z0, 1 / FAR_SUN.side, 1 / FAR_SUN.side);
      field = job; job = null; uniforms.on.value = 1;
    }
  });
  return { on: () => uniforms.on.value > 0, uniforms, seenAt: (x, z) => {
    if (!field) return 1;
    const i = Math.floor((x - field.x0) / (FAR_SUN.side / n)), j = Math.floor((z - field.z0) / (FAR_SUN.side / n));
    return i < 0 || j < 0 || i >= n || j >= n ? 1 : data[j * n + i] / 255;
  } };
}
