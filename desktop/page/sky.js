// The desktop app's real sky (issue #618, FR-DSK-030, FR-DSK-034): the sun, and the moon in its phase, where they stand
// over the route's place at a moment, the light and the sky's colours by the sun's height. The web keeps its fixed sky.
import { asAddedLight } from './glow.js';
import * as Astronomy from './vendor/astronomy-engine/2.1.19/astronomy.js';

const D2R = Math.PI / 180;

// The sun and the moon over a place at a moment: heights and bearings in degrees (bearing from the north, through the
// east), and the moon's lit share (0 new, 1 full) and its phase angle (0 new, 180 full)
export function skyAt(date, lat, lon) {
  const time = Astronomy.MakeTime(date), here = new Astronomy.Observer(lat, lon, 0);
  const seen = body => {
    const eq = Astronomy.Equator(body, time, here, true, true);
    const hor = Astronomy.Horizon(time, here, eq.ra, eq.dec, 'normal');
    return { alt: hor.altitude, az: hor.azimuth };
  };
  const moon = seen(Astronomy.Body.Moon);
  return {
    sun: seen(Astronomy.Body.Sun),
    moon: { ...moon, lit: Astronomy.Illumination(Astronomy.Body.Moon, time).phase_fraction, phase: Astronomy.MoonPhase(time) },
  };
}

// A height and a bearing as a direction in the scene: x east, y up, z south (js/track.js proj)
export function directionOf(alt, az) {
  const a = alt * D2R, b = az * D2R;
  return { x: Math.cos(a) * Math.sin(b), y: Math.sin(a), z: -Math.cos(a) * Math.cos(b) };
}

const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// How lit the scene is by the sun's height and the moon (each 0..1 of the day's own): a night a little lighter than
// life, the headlight still worth having (the maintainer, 2026-12-11)
export function lightOf({ sun, moon }) {
  const day = smooth(-8, 8, sun.alt), moonUp = smooth(-1, 8, moon.alt) * (1 - day);
  return {
    day,
    dusk: smooth(-10, -1, sun.alt) * (1 - smooth(2, 12, sun.alt)), // the glow at the horizon round sunrise and sunset
    sun: smooth(-1, 6, sun.alt), // the sun's own light, gone once it sets
    warm: 1 - smooth(4, 20, sun.alt), // its colour, warmer as it nears the horizon
    hemi: 0.2 + 0.8 * day, // the sky's light, a fifth of the day's at night
    moon: 0.16 * moon.lit * moonUp, // moonlight, at most a sixth of the sun's
    glow: smooth(-3, 2, sun.alt), // the sun's disc in the sky
  };
}

// ---- the stars (T032, without a catalogue or a picture: no real constellations) ----

// How far the sky of stars has turned over a place: the local sidereal time as an angle, radians, by the Earth's turn
// since noon of 1 January 2000 (J2000) -- one turn in 23 h 56 min
export function siderealAngle(date, lon) {
  const days = (date.getTime() - Date.UTC(2000, 0, 1, 12)) / 86400000;
  const hours = 18.697374558 + 24.06570982441908 * days + lon / 15;
  return ((hours % 24 + 24) % 24) / 24 * 2 * Math.PI;
}
// The turn that brings a star's place among the stars -- a unit vector, x to the spring point, z to the sky's north
// pole -- into the scene (x east, y up, z south) at a sidereal angle and a latitude (radians): its rows, x then y then z
export function skyTurn(sidereal, lat) {
  const cl = Math.cos(sidereal), sl = Math.sin(sidereal), cp = Math.cos(lat), sp = Math.sin(lat);
  return [[-sl, cl, 0], [cp * cl, cp * sl, sp], [sp * cl, sp * sl, -cp]];
}
// The stars: for each its place among the stars (a unit vector), its size in pixels and how warm it is (0 blue white to
// 1 orange) -- the same on every computer; four in ten of them in a band round the sky, the Milky Way's
export function starField(count = 2600, seed = 618) {
  let h = seed >>> 0; const next = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; };
  const out = new Float32Array(count * 5), pole = [0.4838, -0.7470, 0.4560]; // the band's own pole, as the Milky Way's lies
  for (let i = 0; i < count; i++) {
    let x, y, z;
    do { x = next() * 2 - 1; y = next() * 2 - 1; z = next() * 2 - 1; } while (x * x + y * y + z * z > 1 || x * x + y * y + z * z < 1e-4);
    if (i % 5 < 2) { // into the band: its height over the band's plane drawn in
      const up = x * pole[0] + y * pole[1] + z * pole[2], keep = 0.16 * (next() + next() - 1);
      x += pole[0] * (keep - up); y += pole[1] * (keep - up); z += pole[2] * (keep - up);
    }
    const r = Math.hypot(x, y, z), bright = Math.pow(next(), 6); // few bright, most faint
    out.set([x / r, y / r, z / r, 1 + bright * 2.4 + (i % 5 < 2 ? 0 : 0.25), next()], i * 5);
  }
  return out;
}
// how much of the stars shows by the sun's height and the moon: none by day, all on a moonless night
export const starsShown = ({ sun, moon }) => (1 - smooth(-12, -4, sun.alt)) * (1 - 0.55 * moon.lit * smooth(-1, 20, moon.alt));

// ---- drawing it, in the page ----

const PALETTES = {
  dusk: { top: 0x34457a, hor: 0xe39a6a, bot: 0x4a3f45 },
  night: { top: 0x050913, hor: 0x111a2c, bot: 0x07090f },
  moonlit: { top: 0x0c1630, hor: 0x24324e, bot: 0x0b0f18 },
  // a kids' map's night, deep space's (deep-space.js): a violet black the moon does not lighten
  deep: { top: 0x040310, hor: 0x0d0a1e, bot: 0x05040a },
};
const SUN_LOW = 0xff9a55, MOON_LIGHT = 0xa8c0ff, MOON_DISTANCE = 900, MOON_RADIUS = 14, EVERY_MS = 2000;

// the clouds' colour by the light, [r, g, b] 0 to 1: white by day, dim grey at night, and at sunrise and sunset lit from
// below by the low sun -- rose and gold, as the sky's own glow is then (the web's are white all day)
const CLOUD_GLOW = [1, 0.62, 0.42];
export function cloudColour(light) {
  const grey = 0.12 + 0.88 * Math.max(light.day, light.dusk * 0.7), warm = Math.min(1, light.dusk * 1.1) * (1 - 0.5 * light.day);
  return CLOUD_GLOW.map(g => grey * (1 - warm) + Math.min(1, grey * 1.15) * g * warm);
}

// the route's place: the ridden course's origin, else the chosen route's
export function place() {
  return world && world.T && world.T.origin ? world.T.origin : chosenPlace();
}
// the chosen route's place, its own origin or its map's: in the menu after a ride the world is still the last route's
export function chosenPlace() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0];
  return r.origin || mapOf(r).origin;
}

// clock.now(): the moment the sky shows -- now, or a chosen one (FR-DSK-030)
export function startSky(clock = { now: () => new Date() }) {
  const THREE = window.THREE;
  // the web's sky and light, the day's palette
  const day = { top: sky.material.uniforms.top.value.clone(), hor: sky.material.uniforms.hor.value.clone(), bot: sky.material.uniforms.bot.value.clone(),
    fog: scene.fog.color.clone(), sun: sun.color.clone(), sunI: sun.intensity, up: sun.position.y / sun.position.length(), hemiI: hemi.intensity };
  const pal = Object.fromEntries(Object.entries(PALETTES).map(([k, p]) => [k, { top: new THREE.Color(p.top), hor: new THREE.Color(p.hor), bot: new THREE.Color(p.bot) }]));
  const trueSun = new THREE.Vector3(), moonDir = new THREE.Vector3();
  const moonLight = new THREE.DirectionalLight(MOON_LIGHT, 0); scene.add(moonLight);
  // the moon: lit by the sun from where it truly is, below the horizon too, so it shows its real phase
  const moon = new THREE.Mesh(new THREE.SphereGeometry(MOON_RADIUS, 32, 16), new THREE.ShaderMaterial({
    // added to the sky, not drawn over it: its dark side is the sky itself, as a day's pale moon shows (a black disc at noon).
    // Opaque, so it is drawn right after the sky (renderOrder) and the land, the houses and the riders cover it; as a
    // transparent one it came after them all and showed through a ridge (review, 2026-12-12)
    depthWrite: false, depthTest: false, fog: false, transparent: false, blending: THREE.AdditiveBlending,
    uniforms: { sunDir: { value: trueSun }, show: { value: 0 } },
    vertexShader: 'varying vec3 vN; void main(){ vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    // its light carried by its alpha, the colour added the same: so much of the disc is marked a light as it shines,
    // not the sky behind its dark side (glow.js)
    fragmentShader: 'uniform vec3 sunDir; uniform float show; varying vec3 vN; void main(){ float l=max(dot(normalize(vN),normalize(sunDir)),0.); gl_FragColor=vec4(.93,.92,.86,min(1.,(l+.025)*show)); }',
  }));
  asAddedLight(moon.material); // a light: it glows at night (glow.js)
  moon.renderOrder = -9; moon.frustumCulled = false; scene.add(moon);
  // the stars: points added to the sky as the moon is, right after it and before the land, which covers them; turned
  // with the Earth, dimmed to nothing towards the horizon's haze
  const field = starField(), points = new THREE.BufferGeometry(), starAt = new Float32Array(field.length / 5 * 3), starLook = new Float32Array(field.length / 5 * 2);
  for (let i = 0; i < field.length / 5; i++) { starAt.set(field.subarray(i * 5, i * 5 + 3), i * 3); starLook.set(field.subarray(i * 5 + 3, i * 5 + 5), i * 2); }
  points.setAttribute('position', new THREE.BufferAttribute(starAt, 3)); points.setAttribute('look', new THREE.BufferAttribute(starLook, 2));
  const stars = new THREE.Points(points, new THREE.ShaderMaterial({
    depthWrite: false, depthTest: false, fog: false, transparent: false, blending: THREE.AdditiveBlending,
    uniforms: { show: { value: 0 }, turn: { value: new THREE.Matrix3() }, pixels: { value: Math.min(window.devicePixelRatio || 1, 2) } },
    vertexShader: 'attribute vec2 look; uniform mat3 turn; uniform float pixels; varying vec2 vLook; varying float vUp; void main(){ vec3 d = turn * position; vLook = look; vUp = d.y; gl_Position = projectionMatrix * viewMatrix * vec4(cameraPosition + d * 800.0, 1.0); gl_PointSize = look.x * pixels; }',
    fragmentShader: 'uniform float show; varying vec2 vLook; varying float vUp; void main(){ float r = length(gl_PointCoord - .5) * 2.0; float a = (1.0 - smoothstep(.2, 1.0, r)) * show * smoothstep(.02, .22, vUp) * min(1.0, .35 + vLook.x * .3); gl_FragColor = vec4(mix(vec3(.82, .88, 1.0), vec3(1.0, .82, .62), vLook.y * vLook.y) * a, 1.0); }',
  }));
  stars.renderOrder = -8; stars.frustumCulled = false; stars.name = 'stars'; scene.add(stars);
  const top = new THREE.Color(), hor = new THREE.Color(), bot = new THREE.Color(), c = new THREE.Color();
  let at = 0, light = null, last = null, built = null;

  function apply() {
    const { lat, lon } = place(), seen = skyAt(clock.now(), lat, lon);
    light = lightOf(seen); last = seen;
    const s = directionOf(seen.sun.alt, seen.sun.az), m = directionOf(seen.moon.alt, seen.moon.az);
    trueSun.set(s.x, s.y, s.z); moonDir.set(m.x, m.y, m.z);
    const rows = skyTurn(siderealAngle(clock.now(), lon), lat * D2R);
    stars.material.uniforms.turn.value.set(...rows[0], ...rows[1], ...rows[2]);
    stars.material.uniforms.show.value = starsShown(seen);
    // the sky: night, lighter under a high bright moon, then dusk's glow, then the day's own
    const moonlit = Math.min(1, seen.moon.lit * smooth(-1, 20, seen.moon.alt));
    top.copy(pal.night.top).lerp(pal.moonlit.top, moonlit); hor.copy(pal.night.hor).lerp(pal.moonlit.hor, moonlit); bot.copy(pal.night.bot).lerp(pal.moonlit.bot, moonlit);
    if (world && world.fair) { top.copy(pal.deep.top); hor.copy(pal.deep.hor); bot.copy(pal.deep.bot); }
    top.lerp(pal.dusk.top, light.dusk); hor.lerp(pal.dusk.hor, light.dusk); bot.lerp(pal.dusk.bot, light.dusk);
    top.lerp(day.top, light.day); hor.lerp(day.hor, light.day); bot.lerp(day.bot, light.day);
    const u = sky.material.uniforms;
    u.top.value.copy(top); u.hor.value.copy(hor); u.bot.value.copy(bot); u.sunDir.value.copy(trueSun);
    if (u.glow) u.glow.value = light.glow;
    scene.fog.color.copy(hor).lerp(day.fog, light.day);
    // the lights: the sun from where it is, warmer low; the sky's; the moon's
    // a kids' map's ground never lit more than by the web's sun, some 36 degrees up: from about 40 its pinks, creams and
    // sands burnt to one white, their grain with them (audit, 2026-12-24)
    sun.position.copy(trueSun); sun.intensity = day.sunI * light.sun * (world && world.fair ? Math.min(1, day.up / Math.max(s.y, .01)) : 1); sun.color.copy(day.sun).lerp(c.set(SUN_LOW), light.warm);
    hemi.intensity = day.hemiI * light.hemi;
    moonLight.position.copy(moonDir); moonLight.intensity = day.sunI * light.moon;
    moon.material.uniforms.show.value = seen.moon.alt > -2 ? 1 - light.day * 0.85 : 0;
    // what the scene's lights do not light -- the clouds, a face printed with words (printed(), js/helpers.js) -- dimmed
    // with the sky; a glow stays alight
    const clouds = cloudColour(light), faces = Math.max(light.day, 0.18 + light.moon);
    const dim = m => { if (m.userData.printed) m.color.setScalar(faces); };
    if (scenery) scenery.traverse(o => {
      if (!o.isMesh) return;
      if (o.name === 'sky' || o.name === 'cirrus') o.material.color.setRGB(clouds[0], clouds[1], clouds[2]);
      else if (Array.isArray(o.material)) o.material.forEach(dim); else dim(o.material);
    });
    // a kids' map's clouds share their glowing material with its lava and stars: each cloud gets a copy of its own to dim
    const kids = scenery && scenery.getObjectByName('clouds');
    if (kids) kids.traverse(o => {
      if (!o.isMesh) return;
      if (!o.userData.ownMaterial) { o.material = o.material.clone(); o.userData.ownMaterial = true; }
      o.material.color.setRGB(clouds[0], clouds[1], clouds[2]);
    });
  }

  appHooks.frame.push(() => {
    // and at once on another world: a kids' map's night dome left on a real map's countdown, or the other way (review)
    if (Date.now() - at > EVERY_MS || !light || world !== built) { at = Date.now(); built = world; apply(); }
    moon.position.copy(camera.position).addScaledVector(moonDir, MOON_DISTANCE);
    moon.lookAt(camera.position);
  });
  // turn: the stars' own, for what turns with them (deep-space.js)
  return { clock, apply: () => { at = Date.now(); apply(); }, light: () => light, seen: () => last, sunDirection: () => trueSun, turn: stars.material.uniforms.turn };
}
