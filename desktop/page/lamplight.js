// The street lamps' pools of light worked out where they fall, pixel by pixel (the maintainer, 2026-12-19: triangles and
// squares under every lamp, a pool's edge in steps). A pool was a mesh of 2.3 m cells laid over the ground a hand up,
// and every kerb, bank and bump between its points rose through it and cut it along its triangles. Now the ground's and
// the roads' own colour has the nearest POOLS lamps' light added where they lie (lamps.js says which and where), as the
// lit sheet added it: brightest under the lamp, 0.35 of that by 0.45 of the way out, nothing at the rim.
//
// A tree's picture -- flat squares round its trunk on high (trees.js) -- takes the same light on its colour instead of
// the lamps' and the headlight's real lights: lit by those as flat squares, each square showed in the dark as a lit
// rectangle, its edge the beam's.
export const POOLS = 64;
const POOL_MID = 0.45, POOL_NEAR = 0.9, POOL_AT_MID = 0.35; // the pool's picture: its brightness under the lamp and at POOL_MID of the way out
const POOL_DY_M = [3, 6]; // nothing far over or under the lamp's road: a river under a bridge, a wall's top

// how much light a pool adds r of the way from its middle to its rim (0..1): as the old pool's picture had it
export function poolShare(r) {
  if (!(r < 1)) return 0;
  return r < POOL_MID ? POOL_NEAR + (POOL_AT_MID - POOL_NEAR) * r / POOL_MID : POOL_AT_MID * (1 - (r - POOL_MID) / (1 - POOL_MID));
}

// The pools nearest (x, z), n at most, nearest first: each [x, y, z, half] -- its middle, its road's level, its reach
export function nearestPools(pools, x, z, n = POOLS) {
  return pools.map(p => [(p.x - x) ** 2 + (p.z - z) ** 2, p]).sort((a, b) => a[0] - b[0]).slice(0, n).map(([, p]) => p);
}

const GLSL = `
#define LAMP_POOLS ${POOLS}
uniform vec4 lampPoolAt[LAMP_POOLS];
uniform float lampPoolGlow;
varying vec3 vLampAt;
vec3 lampPoolLight(vec3 at) {
  vec3 sum = vec3(0.0);
  if (lampPoolGlow <= 0.0) return sum;
  for (int i = 0; i < LAMP_POOLS; i++) {
    vec4 p = lampPoolAt[i];
    if (p.w <= 0.0) break; // the rest of the list is empty
    vec2 d = at.xz - p.xz;
    float r = length(d) / p.w;
    if (r >= 1.0) continue;
    float a = r < ${POOL_MID.toFixed(2)} ? mix(${POOL_NEAR.toFixed(2)}, ${POOL_AT_MID.toFixed(2)}, r / ${POOL_MID.toFixed(2)}) : ${POOL_AT_MID.toFixed(2)} * (1.0 - (r - ${POOL_MID.toFixed(2)}) / ${(1 - POOL_MID).toFixed(2)});
    vec3 c = r < ${POOL_MID.toFixed(2)} ? mix(vec3(1.0, 0.839, 0.627), vec3(1.0, 0.784, 0.549), r / ${POOL_MID.toFixed(2)}) : mix(vec3(1.0, 0.784, 0.549), vec3(1.0, 0.745, 0.51), (r - ${POOL_MID.toFixed(2)}) / ${(1 - POOL_MID).toFixed(2)});
    sum += c * a * (1.0 - smoothstep(${POOL_DY_M[0].toFixed(1)}, ${POOL_DY_M[1].toFixed(1)}, abs(at.y - p.y)));
  }
  return sum * lampPoolGlow;
}
`;

let shared = null;
// the pools' places and how much they glow, shared by every material lit by them: lamps.js sets them
export function lampPoolUniforms(THREE) {
  shared ||= { lampPoolAt: { value: Array.from({ length: POOLS }, () => new THREE.Vector4(0, 0, 0, 0)) }, lampPoolGlow: { value: 0 } };
  return shared;
}

// light on a material as a pool lies on it: added to the ground's and the roads' light, or (albedo) on a tree's colour,
// its lamps' and headlight's own lights left out. Once a material; its program built anew.
const lit = new WeakMap();
export function lampLit(THREE, material, { albedo = false, strength = 1 } = {}) {
  if (!material || lit.has(material)) return;
  lit.set(material, true);
  const uniforms = lampPoolUniforms(THREE), before = material.onBeforeCompile;
  const key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
  material.onBeforeCompile = (shader, renderer) => {
    if (before) before.call(material, shader, renderer);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = `varying vec3 vLampAt;\n${shader.vertexShader}`.replace('#include <project_vertex>', [
      '#include <project_vertex>',
      '  { vec4 lampAt = vec4(transformed, 1.0);',
      '  #ifdef USE_INSTANCING',
      '    lampAt = instanceMatrix * lampAt;',
      '  #endif',
      '    vLampAt = (modelMatrix * lampAt).xyz; }',
    ].join('\n'));
    let f = `${GLSL}\n${shader.fragmentShader}`;
    // the lighting's own text with its point and spot lights' parts left out: three.js writes their numbers in for
    // their names, so a #define of its own cannot
    if (albedo) f = f.replace('#include <lights_fragment_begin>', THREE.ShaderChunk.lights_fragment_begin
      .replace('#if ( NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )', '#if 0')
      .replace('#if ( NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )', '#if 0'));
    shader.fragmentShader = f.replace('#include <opaque_fragment>', albedo
      ? `outgoingLight += diffuseColor.rgb * lampPoolLight(vLampAt) * ${strength.toFixed(2)};\n#include <opaque_fragment>`
      : `outgoingLight += lampPoolLight(vLampAt) * ${strength.toFixed(2)};\n#include <opaque_fragment>`);
  };
  material.customProgramCacheKey = () => `${key}|lamp-pools-${albedo ? 'albedo' : 'added'}-${strength}`;
  material.needsUpdate = true;
}
