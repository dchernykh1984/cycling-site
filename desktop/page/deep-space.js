// A kids' map's night sky as deep space (the maintainer, 2026-12-16): clouds of glowing gas, the galaxy's band with its
// lanes of dust and its bright heart, far galaxies and stars of many colours -- over the kids' maps alone and in the
// desktop app alone, coming out as night falls, as the stars do (sky.js). A real map keeps its real sky.
// The picture is made once, on the graphics card, into the six faces of a cube the sky then looks up every frame: its
// clouds worked out afresh every frame would cost a slow card a frame's whole time.

import { directionOf } from './sky.js';

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// how much of deep space shows by the sun's height and the moon: none by day, all once the sun is 12 degrees down; a high
// full moon pales it less than it does the real stars -- the picture is the night's show
export const deepShown = ({ sun, moon }) => (1 - smooth(-12, -4, sun.alt)) * (1 - 0.3 * moon.lit * smooth(-1, 20, moon.alt));

// the galaxy's band: its pole, the stars' own (sky.js starField), so the stars crowd where its glow is
export const POLE = [0.4838, -0.7470, 0.4560];
// its bright heart, on the band
const HEART = (() => { const a = [0.8, 0.3, -0.36], k = a[0] * POLE[0] + a[1] * POLE[1] + a[2] * POLE[2], v = a.map((x, i) => x - k * POLE[i]), r = Math.hypot(...v); return v.map(x => x / r); })();

// The stars of deep space: for each its place (a unit vector), its size in pixels and its colour's place in COLOURS (0 to
// 1) -- the same on every computer; half of them in the band, some five in a hundred large, with a halo and rays
export function deepStars(count = 4200, seed = 1216) {
  let h = seed >>> 0; const next = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; };
  const out = new Float32Array(count * 5);
  for (let i = 0; i < count; i++) {
    let x, y, z;
    do { x = next() * 2 - 1; y = next() * 2 - 1; z = next() * 2 - 1; } while (x * x + y * y + z * z > 1 || x * x + y * y + z * z < 1e-4);
    if (i % 2 === 0) { // into the band
      const up = x * POLE[0] + y * POLE[1] + z * POLE[2], keep = 0.12 * (next() + next() - 1);
      x += POLE[0] * (keep - up); y += POLE[1] * (keep - up); z += POLE[2] * (keep - up);
    }
    const r = Math.hypot(x, y, z), bright = Math.pow(next(), 9); // most small
    out.set([x / r, y / r, z / r, 1.2 + bright * 9, next()], i * 5);
  }
  return out;
}

// the colours of its stars: blue white, white, gold, orange, red, and a kids' rose and sea green
const COLOURS = 'vec3 starColour(float k) { return k < .3 ? vec3(.72, .82, 1.) : k < .55 ? vec3(1.) : k < .7 ? vec3(1., .92, .7) : k < .8 ? vec3(1., .74, .5) : k < .88 ? vec3(1., .55, .45) : k < .95 ? vec3(1., .6, .88) : vec3(.6, 1., .9); }';

// far galaxies: where each lies, how it is tipped, its size (radians) and the colour of its arms
function galaxies(count = 9, seed = 77) {
  let h = seed >>> 0; const next = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; };
  const out = [];
  for (let i = 0; i < count; i++) {
    const z = next() * 1.6 - 0.6, a = next() * Math.PI * 2, r = Math.sqrt(1 - z * z), c = [r * Math.cos(a), z, r * Math.sin(a)];
    // two axes across it: u, and v shortened by its tip
    const t = Math.abs(c[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
    let u = [t[1] * c[2] - t[2] * c[1], t[2] * c[0] - t[0] * c[2], t[0] * c[1] - t[1] * c[0]];
    const ul = Math.hypot(...u); u = u.map(x => x / ul);
    const v = [c[1] * u[2] - c[2] * u[1], c[2] * u[0] - c[0] * u[2], c[0] * u[1] - c[1] * u[0]];
    const turn = next() * Math.PI, tip = 0.25 + next() * 0.75, size = 0.025 + next() * 0.04;
    const uu = u.map((x, k) => Math.cos(turn) * x + Math.sin(turn) * v[k]), vv = v.map((x, k) => (-Math.sin(turn) * u[k] + Math.cos(turn) * x) / tip);
    out.push({ c, u: uu.map(x => x / size), v: vv.map(x => x / size), arms: [[0.55, 0.7, 1], [1, 0.62, 0.85], [0.7, 0.95, 1], [1, 0.85, 0.6]][i % 4] });
  }
  return out;
}

const v3 = a => `vec3(${a.map(x => x.toFixed(5)).join(', ')})`;
// the picture, worked out for a direction of the sky
export function pictureShader() {
  const far = galaxies().map(g => `col += galaxy(d, ${v3(g.c)}, ${v3(g.u)}, ${v3(g.v)}, ${v3(g.arms)});`).join('\n  ');
  return `varying vec3 vDir;
float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1., 0., 0.)), f.x), mix(hash(i + vec3(0., 1., 0.)), hash(i + vec3(1., 1., 0.)), f.x), f.y),
    mix(mix(hash(i + vec3(0., 0., 1.)), hash(i + vec3(1., 0., 1.)), f.x), mix(hash(i + vec3(0., 1., 1.)), hash(i + vec3(1., 1., 1.)), f.x), f.y), f.z); }
float fbm(vec3 p) { float v = 0., a = .5; for (int i = 0; i < 6; i++) { v += a * noise(p); p = p * 2.03 + vec3(3.1, 1.7, 5.3); a *= .5; } return v; }
vec3 galaxy(vec3 d, vec3 c, vec3 u, vec3 v, vec3 arms) {
  if (dot(d, c) < .99) return vec3(0.);
  vec2 p = vec2(dot(d, u), dot(d, v)); float r = length(p), a = atan(p.y, p.x);
  float spiral = .5 + .5 * cos(2. * a - 6. * log(r + .06));
  return arms * exp(-r * 2.4) * (.25 + .75 * spiral * smoothstep(.05, .35, r)) * .7 + vec3(1., .92, .8) * exp(-r * r * 30.) * .9;
}
void main() {
  vec3 d = normalize(vDir);
  float h = dot(d, ${v3(POLE)}), band = exp(-h * h / .035);
  vec3 q = d * 1.6;
  vec3 w = vec3(fbm(q + vec3(1.3, 0., 0.)), fbm(q + vec3(0., 4.7, 2.1)), fbm(q + vec3(6.2, 1.9, 0.)));
  float n = fbm(q * 1.9 + 2.6 * w), fine = fbm(q * 6. + 2. * w);
  // clouds of glowing gas where the twisted noise rises -- rose, violet, sea blue and a fiery orange by region -- with
  // brighter rims, the more of them near the band
  vec3 tint = mix(vec3(.42, .3, 1.), vec3(1., .22, .58), smoothstep(.35, .6, w.x));
  tint = mix(tint, vec3(.1, .8, .95), smoothstep(.5, .75, w.y) * .9);
  tint = mix(tint, vec3(1., .45, .2), smoothstep(.62, .8, w.z) * .7);
  float cloud = pow(smoothstep(.34, .95, n), 1.4), rim = smoothstep(.55, .62, n) * (1. - smoothstep(.62, .75, n));
  vec3 col = tint * (cloud * (.35 + .9 * fine) + rim * .25 + smoothstep(.2, .7, n) * .07) * (.35 + .65 * smoothstep(0., .8, band + .5 * w.z));
  // dark lanes of dust across them and the band
  float dust = smoothstep(.52, .72, fbm(q * 3.4 + 3. * w + 7.));
  col *= 1. - .75 * dust;
  // the band: a grain of stars too far to tell apart, warm at its heart
  float heart = exp(-pow(acos(clamp(dot(d, ${v3(HEART)}), -1., 1.)) / .38, 2.)), grain = fbm(q * 14. + w);
  col += mix(vec3(.45, .45, .9), vec3(1., .82, .58), heart) * band * (.1 + .35 * fine) * (.4 + .8 * grain) * (.5 + 1.4 * heart) * (1. - .9 * dust);
  // a sheen: deep space is never quite black
  col += vec3(.015, .01, .035) * (.5 + n);
  ${far}
  gl_FragColor = vec4(min(col, vec3(1.)), 1.);
}`;
}

export function startDeepSpace(sky, face = 1024) {
  const THREE = window.THREE;
  const cube = new THREE.WebGLCubeRenderTarget(face, { generateMipmaps: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false }); // its making tests no depth: six 1024 px depth buffers, 24 MB, kept for nothing (review)
  let made = false;
  // made once, the first time deep space shows -- that frame takes longer, once (review: the countdown's first, not the
  // build's, as it said); a kids' map ridden by day makes none
  const make = () => {
    const stage = new THREE.Scene(), ball = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 48), new THREE.ShaderMaterial({
      side: THREE.BackSide, depthTest: false, depthWrite: false,
      vertexShader: 'varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: pictureShader(),
    }));
    stage.add(ball);
    new THREE.CubeCamera(0.1, 10, cube).update(renderer, stage);
    ball.geometry.dispose(); ball.material.dispose();
    made = true;
  };
  const turn = sky.turn; // the stars' own turn, the picture turns with them -- not by the name 'stars', a kids' map's prizes' too
  const show = { value: 0 }, moonDir = { value: new THREE.Vector3(0, -1, 0) }, pixels = { value: Math.min(window.devicePixelRatio || 1, 2) };
  // the picture: a ball round the camera, added to the sky after it and before the moon and the stars (renderOrder);
  // dimmed to nothing towards the horizon's haze, and none of it on the moon's disc, whose dark side is the sky's
  const space = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), new THREE.ShaderMaterial({
    depthWrite: false, depthTest: false, fog: false, transparent: false, blending: THREE.AdditiveBlending, side: THREE.BackSide,
    uniforms: { space: { value: cube.texture }, turn, show, moonDir },
    vertexShader: 'varying vec3 vWorld; void main(){ vWorld = position; gl_Position = projectionMatrix * viewMatrix * vec4(cameraPosition + position * 850.0, 1.0); }',
    fragmentShader: `uniform samplerCube space; uniform mat3 turn; uniform float show; uniform vec3 moonDir; varying vec3 vWorld;
void main(){ vec3 w = normalize(vWorld); vec3 c = textureCube(space, w * turn).rgb;
  float m = smoothstep(${(14 / 900).toFixed(5)}, ${(14 / 900 * 1.15).toFixed(5)}, acos(clamp(dot(w, moonDir), -1., 1.)));
  gl_FragColor = vec4(c * show * smoothstep(-.02, .2, w.y) * m, 1.); }`,
  }));
  space.renderOrder = -9.5; space.frustumCulled = false; space.name = 'deep space'; space.visible = false; scene.add(space);
  // its stars, of many colours, the brightest with a halo and four rays
  const field = deepStars(), points = new THREE.BufferGeometry(), at = new Float32Array(field.length / 5 * 3), look = new Float32Array(field.length / 5 * 2);
  for (let i = 0; i < field.length / 5; i++) { at.set(field.subarray(i * 5, i * 5 + 3), i * 3); look.set(field.subarray(i * 5 + 3, i * 5 + 5), i * 2); }
  points.setAttribute('position', new THREE.BufferAttribute(at, 3)); points.setAttribute('look', new THREE.BufferAttribute(look, 2));
  const stars = new THREE.Points(points, new THREE.ShaderMaterial({
    depthWrite: false, depthTest: false, fog: false, transparent: false, blending: THREE.AdditiveBlending,
    uniforms: { show, turn, pixels, moonDir },
    // none on the moon's disc, which hides what lies behind it (review)
    vertexShader: `attribute vec2 look; uniform mat3 turn; uniform float pixels; uniform vec3 moonDir; varying vec2 vLook; varying float vUp; void main(){ vec3 d = turn * position; vLook = look; vUp = d.y; gl_Position = projectionMatrix * viewMatrix * vec4(cameraPosition + d * 800.0, 1.0); gl_PointSize = dot(d, moonDir) > ${Math.cos(14 / 900 * 1.15).toFixed(7)} ? 0.0 : look.x * pixels; }`,
    fragmentShader: `${COLOURS} uniform float show; varying vec2 vLook; varying float vUp;
void main(){ vec2 p = gl_PointCoord - .5; float r = length(p) * 2.; vec2 c = abs(p) * 2.;
  float big = smoothstep(3., 7., vLook.x);
  float a = (1. - smoothstep(.1, .55, r)) + exp(-r * r * 5.) * .35 * big + (exp(-c.x * 16.) * exp(-c.y * 2.2) + exp(-c.y * 16.) * exp(-c.x * 2.2)) * .8 * big;
  a *= show * smoothstep(.02, .22, vUp) * min(1., .45 + vLook.x * .2);
  gl_FragColor = vec4(starColour(vLook.y) * a, 1.); }`,
  }));
  stars.renderOrder = -8.5; stars.frustumCulled = false; stars.name = 'deep space stars'; stars.visible = false; scene.add(stars);

  appHooks.frame.push(() => {
    const seen = sky.seen(), kids = !!(world && world.fair);
    show.value = kids && seen ? deepShown(seen) : 0;
    if (show.value > 0.001 && !made) make();
    space.visible = stars.visible = show.value > 0.001;
    if (seen && space.visible) { const m = directionOf(seen.moon.alt, seen.moon.az); moonDir.value.set(m.x, m.y, m.z); }
  });
  return { shown: () => show.value, made: () => made };
}
