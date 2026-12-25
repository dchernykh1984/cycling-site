// The street lamps' pools of light worked out where they fall, pixel by pixel (the maintainer, 2026-12-19: triangles and
// squares under every lamp, a pool's edge in steps). A pool was a mesh of 2.3 m cells laid over the ground a hand up,
// and every kerb, bank and bump between its points rose through it and cut it along its triangles. Now the ground's and
// the roads' own colour has the nearest POOLS lamps' light added where they lie (lamps.js says which and where), as the
// lit sheet added it: brightest under the lamp, 0.35 of that by 0.45 of the way out, nothing at the rim.
//
// A tree's picture -- flat squares round its trunk on high (trees.js) -- takes the same light on its colour instead of
// the lamps' and the headlight's real lights: lit by those as flat squares, each square showed in the dark as a lit
// rectangle, its edge the beam's. A bush or a vine, no taller than the beam, keeps the headlight's (beam): without it one
// at the road's edge stood black on lit ground (2026-12-25).
export const POOLS = 64;
// the pool's picture as the old pool had it, stop by stop: how far out (0 under the lamp, 1 its rim), how bright, its
// colour -- what the shaders add and what this file's poolShare gives are made from these alone
export const POOL_STOPS = [[0, 0.9, [1, 0.839, 0.627]], [0.45, 0.35, [1, 0.784, 0.549]], [1, 0, [1, 0.745, 0.51]]];
const POOL_DY_M = [3, 6]; // nothing far over or under the lamp's road: a river under a bridge, a wall's top
const INCLUDE = '#include <lights_fragment_begin>';
// the street lamps' part of three.js's lighting, then the headlights'
export const REAL_LIGHTS = ['#if ( NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )', '#if ( NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )'];

// how much light a pool adds r of the way from its middle to its rim (0..1), between its stops
export function poolShare(r) {
  if (!(r < 1)) return 0;
  const k = POOL_STOPS.findIndex(([at]) => at > r), [r0, a0] = POOL_STOPS[k - 1], [r1, a1] = POOL_STOPS[k];
  return a0 + (a1 - a0) * (r - r0) / (r1 - r0);
}

// The pools nearest (x, z), n at most, nearest first: each [x, y, z, half] -- its middle, its road's level, its reach
export function nearestPools(pools, x, z, n = POOLS) {
  return pools.map(p => [(p.x - x) ** 2 + (p.z - z) ** 2, p]).sort((a, b) => a[0] - b[0]).slice(0, n).map(([, p]) => p);
}

const num = v => v.toFixed(3), vec3 = c => `vec3(${c.map(num).join(', ')})`;
// a pool's brightness a and colour c r of the way out, between POOL_STOPS
export const STOPS_GLSL = POOL_STOPS.slice(1).map(([r1, a1, c1], k) => {
  const [r0, a0, c0] = POOL_STOPS[k];
  return `if (r < ${num(r1)}) { float t = (r - ${num(r0)}) / ${num(r1 - r0)}; a = mix(${num(a0)}, ${num(a1)}, t); c = mix(${vec3(c0)}, ${vec3(c1)}, t); }`;
}).join(' else ');
export const GLSL = `
#define LAMP_POOLS ${POOLS}
uniform vec4 lampPoolAt[LAMP_POOLS];
uniform float lampPoolGlow;
varying vec3 vLampAt;
varying float vLampFoot;
// the pools' light at a place; level: the height its pools are kept near -- the ground's own, a tree's foot
vec3 lampPoolLight(vec3 at, float level) {
  vec3 sum = vec3(0.0);
  if (lampPoolGlow <= 0.0) return sum;
  for (int i = 0; i < LAMP_POOLS; i++) {
    vec4 p = lampPoolAt[i];
    if (p.w <= 0.0) break; // the rest of the list is empty
    vec2 d = at.xz - p.xz;
    float r2 = dot(d, d);
    if (r2 >= p.w * p.w) continue; // most of them, at once
    float r = sqrt(r2) / p.w, a = 0.0;
    vec3 c = vec3(0.0);
    ${STOPS_GLSL}
    sum += c * a * (1.0 - smoothstep(${POOL_DY_M[0].toFixed(1)}, ${POOL_DY_M[1].toFixed(1)}, abs(level - p.y)));
  }
  return sum * lampPoolGlow;
}
`;

// Whether a pool reaches a tree at all, asked at its squares' corners: no point between them stands further from its foot
// than they do. Asked by every pixel, the pools of a town miles off took 2 ms a frame in a wood at night (2026-12-25)
export const NEAR_GLSL = `float wide = distance(vLampAt.xz, lampFoot.xz);
    for (int i = 0; i < ${POOLS}; i++) { vec4 p = lampPoolAt[i]; if (p.w <= 0.0) break; if (distance(p.xz, lampFoot.xz) < p.w + wide) vLampNear = 1.0; }`;

// A lit material's fragment text without its point and spot lights' parts (beam: the headlights' left): the lighting's
// own text written in first where it is still an include. The far ridge's shade (farsun.js) works on the text as written
// in too, so the two come in either order: each replacing the include, the one after found nothing and was dropped
// unseen (review)
export function withoutRealLights(fragment, lighting, beam = false) {
  const text = fragment.includes(INCLUDE) ? fragment.replace(INCLUDE, lighting) : fragment;
  return (beam ? REAL_LIGHTS.slice(0, 1) : REAL_LIGHTS).reduce((t, line) => t.replace(line, '#if 0'), text);
}

let shared = null;
// the pools' places and how much they glow, shared by every material lit by them: lamps.js sets them
export function lampPoolUniforms(THREE) {
  shared ||= { lampPoolAt: { value: Array.from({ length: POOLS }, () => new THREE.Vector4(0, 0, 0, 0)) }, lampPoolGlow: { value: 0 } };
  return shared;
}

// light on a material as a pool lies on it: added to the ground's and the roads' light, or (albedo) on a tree's colour,
// its lamps' and headlight's own lights left out (beam: the lamps' alone). Once a material; its program built anew.
const lit = new WeakMap();
export function lampLit(THREE, material, { albedo = false, strength = 1, beam = false } = {}) {
  if (!material || lit.has(material)) return;
  lit.set(material, true);
  const uniforms = lampPoolUniforms(THREE), before = material.onBeforeCompile;
  const key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
  material.onBeforeCompile = (shader, renderer) => {
    if (before) before.call(material, shader, renderer);
    Object.assign(shader.uniforms, uniforms);
    // where each point is, and its thing's foot: a tree is lit by the pools round the ground it stands on, its crown
    // too -- kept near the pixel's own height, a crown more than 6 m over the road took none (review, 2026-12-19). A
    // tree's foot is its shape's own (trees.js lampFootY): a real map's crown stands over its origin, a kids' at it
    const foot = albedo ? `attribute float lampFootY;\nuniform vec4 lampPoolAt[${POOLS}];\nvarying float vLampNear;\n` : '';
    shader.vertexShader = `${foot}varying vec3 vLampAt;\nvarying float vLampFoot;\n${shader.vertexShader}`.replace('#include <project_vertex>', [
      '#include <project_vertex>',
      `  { vec4 lampAt = vec4(transformed, 1.0), lampFoot = vec4(0.0, ${albedo ? 'lampFootY' : '0.0'}, 0.0, 1.0);`,
      '  #ifdef USE_INSTANCING',
      '    lampAt = instanceMatrix * lampAt; lampFoot = instanceMatrix * lampFoot;',
      '  #endif',
      '    vLampAt = (modelMatrix * lampAt).xyz; lampFoot = modelMatrix * lampFoot; vLampFoot = lampFoot.y;',
      albedo ? `    vLampNear = 0.0; ${NEAR_GLSL} }` : '  }',
    ].join('\n'));
    let f = `${GLSL}${albedo ? 'varying float vLampNear;' : ''}\n${shader.fragmentShader}`;
    // without its point and spot lights: three.js writes their numbers in for their names, so a #define cannot
    if (albedo) f = withoutRealLights(f, THREE.ShaderChunk.lights_fragment_begin, beam);
    shader.fragmentShader = f.replace('#include <opaque_fragment>', albedo
      // a crown over the lamp's head less as it rises, as the lamp's own light left it: whole to 9 m, 0.3 by 20 m
      ? `if (vLampNear > 0.0) outgoingLight += diffuseColor.rgb * lampPoolLight(vLampAt, vLampFoot) * (1.0 - 0.7 * smoothstep(9.0, 20.0, vLampAt.y - vLampFoot)) * ${strength.toFixed(2)};\n#include <opaque_fragment>`
      : `outgoingLight += lampPoolLight(vLampAt, vLampAt.y) * ${strength.toFixed(2)};\n#include <opaque_fragment>`);
  };
  material.customProgramCacheKey = () => `${key}|lamp-pools-${albedo ? 'albedo' : 'added'}-${strength}${beam ? '-beam' : ''}`;
  material.needsUpdate = true;
}
