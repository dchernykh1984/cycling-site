// Smoke and flame on high (issue #618; the maintainer, 2026-12-13: a volcano's smoke was balls standing still, a
// dragon's flame a cone): puffs that are born, rise, swell, thin and are born again -- soft squares turned to the
// camera, ragged at their edges, each on its own turn of one clock. A puff's whole life is worked out by the graphics
// card from that clock and the puff's own numbers: nothing is moved from here frame by frame, and a thousand puffs
// cost what one does. Smoke is lit by the day and goes dark with it, a fire's glow under it; a flame shines of itself.
import { TILE, noiseTile } from './clouds.js';
import { asAddedLight } from './glow.js';

const STACK_PUFFS = 30; // over a chimney at once: one follows another so near that they are one plume

// where a puff is in its life, 0 (born) to 1 (gone), at a time: each a turn of `life` seconds, begun at its own moment
export const ageAt = (time, life, phase) => ((time / life + phase) % 1 + 1) % 1;
// how much of itself a puff shows through its life: in at once, whole a while, thinning from `from` to nothing
export function shownAt(age, from = 0.45) {
  const step = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  return step(0, 0.08, age) * (1 - step(from, 1, age));
}
// a puff's own numbers by its place in the list: when it is born (phase, evenly through the life), two that are
// anyone's guess, and its size -- the same list on every computer
export function puffSeeds(count, seed = 1) {
  let h = seed >>> 0; const next = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; };
  const out = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) out.set([(i + next() * 0.6) / count, next(), next(), 0.75 + 0.5 * next()], i * 4);
  return out;
}

export function startPuffs() {
  const THREE = window.THREE;
  if (quality() !== 'high') return null;
  const noise = new THREE.DataTexture(noiseTile(TILE, 31), TILE, TILE, THREE.RedFormat);
  noise.wrapS = noise.wrapT = THREE.RepeatWrapping; noise.magFilter = noise.minFilter = THREE.LinearFilter; noise.needsUpdate = true;
  const clock = { value: 0 }, day = { value: 1 }, start = performance.now();
  const square = new THREE.BufferGeometry();
  square.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
  appHooks.frame.push(() => {
    clock.value = (performance.now() - start) / 1000;
    const light = window.appSky && window.appSky.light();
    day.value = light ? Math.max(light.day, light.dusk * 0.5, 0.12) : 1;
  });
  const vertex = [
    '#include <common>', '#include <logdepthbuf_pars_vertex>',
    'attribute vec3 origin; attribute vec4 seed;',
    'uniform float clock, life, wander, size0, size1; uniform vec3 rise;',
    'varying vec2 vUv; varying float vAge; varying vec2 vSeed; varying float vDepth;',
    'void main(){',
    '  float age = fract(clock / life + seed.x);',
    '  vUv = position.xy; vAge = age; vSeed = seed.yz;',
    // from its vent on its way, a little to one side and the other as it goes, each puff its own way
    '  vec3 at = origin + rise * (age * life) * (.8 + .4 * seed.z);',
    '  at += vec3(sin(seed.y * 40.0 + age * 5.0), .15 * sin(seed.z * 31.0 + age * 3.0), cos(seed.z * 40.0 + age * 4.0)) * wander * age;',
    '  vec4 mvPosition = modelViewMatrix * vec4(at, 1.0);',
    // as large as the thing it rises from is drawn: a fire on a dragon the web grows and shrinks
    '  float grown = length(modelMatrix[0].xyz);',
    '  mvPosition.xy += position.xy * mix(size0, size1, age) * seed.w * grown;',
    '  vDepth = -mvPosition.z;',
    '  gl_Position = projectionMatrix * mvPosition;',
    '#include <logdepthbuf_vertex>', '}',
  ].join('\n');
  const fragment = lit => [
    '#include <logdepthbuf_pars_fragment>',
    'uniform sampler2D noise; uniform vec3 young, old, under, fogCol; uniform float clock, day, dense, fade, fogDensity;',
    'varying vec2 vUv; varying float vAge; varying vec2 vSeed; varying float vDepth;',
    'void main(){',
    '  float r = length(vUv); if (r > 1.0) discard;',
    '#include <logdepthbuf_fragment>',
    // ragged at its edge by the noise, which turns over slowly as the puff ages
    '  float big = texture2D(noise, vUv * .3 + vSeed + vAge * .22).r, fine = texture2D(noise, vUv * 1.1 + vSeed.yx * 1.7 - vAge * .35).r;',
    '  float body = 1.0 - r + (big - .5) * .7 + (fine - .5) * .3;',
    '  float a = smoothstep(.08, .6, body) * smoothstep(0.0, .08, vAge) * (1.0 - smoothstep(fade, 1.0, vAge)) * dense;',
    '  if (a < .004) discard;',
    '  vec3 col = mix(young, old, smoothstep(0.0, .7, vAge));',
    lit
      // smoke: lit from above, darker under and in its folds; by the day's light, a fire's glow under it while it is young
      ? '  col *= (.62 + .38 * clamp(vUv.y * .6 + (big - .5) * 1.2 + .5, 0.0, 1.0)) * day; col += under * (1.0 - smoothstep(0.0, .35, vAge)) * (1.0 - day * .7);'
      // flame: brightest in its heart
      : '  col *= .75 + .5 * smoothstep(.2, .8, body);',
    lit ? '  float f = 1.0 - exp(-fogDensity * fogDensity * vDepth * vDepth); col = mix(col, fogCol, clamp(f, 0.0, 1.0) * .6);' : '',
    '  gl_FragColor = vec4(col, a);',
    '}',
  ].join('\n');
  // Puffs from the places `origins` [x, y, z, ...] (in the frame of what they are added to), `each` of them a place.
  // look: { life (s), rise [x, y, z] metres a second, wander (m to the side by its end), size [born, gone] (m, its
  // half), young, old (colours), under (a glow beneath, at night), dense (0 to 1), fade (the age its thinning begins),
  // flame: true for one that shines of itself }
  function puffs(origins, each, look, seed = 1) {
    const places = origins.length / 3, count = places * each, seeds = puffSeeds(each, seed);
    const from = new Float32Array(count * 3), own = new Float32Array(count * 4);
    for (let p = 0; p < places; p++) for (let i = 0; i < each; i++) {
      const n = p * each + i;
      from.set(origins.slice(p * 3, p * 3 + 3), n * 3);
      // each place its puffs at other moments than the next place's
      own.set([(seeds[i * 4] + p * 0.37) % 1, (seeds[i * 4 + 1] + p * 0.61) % 1, (seeds[i * 4 + 2] + p * 0.13) % 1, seeds[i * 4 + 3]], n * 4);
    }
    const shape = new THREE.InstancedBufferGeometry();
    shape.setAttribute('position', square.attributes.position);
    shape.setAttribute('origin', new THREE.InstancedBufferAttribute(from, 3)); shape.setAttribute('seed', new THREE.InstancedBufferAttribute(own, 4));
    shape.instanceCount = count;
    const colour = c => new THREE.Color(c);
    const material = new THREE.ShaderMaterial({
      uniforms: {
        noise: { value: noise }, clock, day, life: { value: look.life }, rise: { value: new THREE.Vector3(...look.rise) }, wander: { value: look.wander || 0 },
        size0: { value: look.size[0] }, size1: { value: look.size[1] }, young: { value: colour(look.young) }, old: { value: colour(look.old) },
        under: { value: colour(look.under || 0) }, dense: { value: look.dense ?? 0.8 }, fade: { value: look.fade ?? 0.45 },
        fogCol: { value: scene.fog.color }, fogDensity: { value: scene.fog.density },
      },
      vertexShader: vertex, fragmentShader: fragment(!look.flame), transparent: true, depthWrite: false,
      blending: look.flame ? THREE.AdditiveBlending : THREE.NormalBlending,
    });
    if (look.flame) asAddedLight(material); // a flame is a light: it glows at night (glow.js)
    const mesh = new THREE.Mesh(shape, material);
    mesh.name = look.flame ? 'flame' : 'smoke'; mesh.frustumCulled = false; mesh.renderOrder = look.flame ? 4 : 3;
    return mesh;
  }
  // what smokes on the web, a chimney's mouths in the wind (its userData.smoke, objects/chimneys.js), smokes in puffs
  // here, the web's balls put away
  let built = null;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    if (!world || !scenery) return;
    const found = []; scenery.traverse(o => { if (o.userData.smoke) found.push(o); });
    for (const G of found) {
      const { mouths, wind, life, up, size, c } = G.userData.smoke, r = Math.max(...mouths.map(m => m[3]));
      G.children.forEach(o => { if (o.name === 'smoke') o.visible = false; });
      G.add(puffs(mouths.flatMap(m => m.slice(0, 3)), STACK_PUFFS, { life, rise: [wind[0], up / life, wind[1]], wander: r * 2, size: size.map(v => v * r), young: c, old: 0xdcdad6, dense: 0.7, fade: 0.25 }, 11));
    }
  });
  return { puffs };
}
