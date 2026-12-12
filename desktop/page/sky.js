// The desktop app's real sky (issue #618, FR-DSK-030, FR-DSK-034): the sun, and the moon in its phase, where they stand
// over the route's place at a moment, the light and the sky's colours by the sun's height. The web keeps its fixed sky.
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

// ---- drawing it, in the page ----

const PALETTES = {
  dusk: { top: 0x34457a, hor: 0xe39a6a, bot: 0x4a3f45 },
  night: { top: 0x050913, hor: 0x111a2c, bot: 0x07090f },
  moonlit: { top: 0x0c1630, hor: 0x24324e, bot: 0x0b0f18 },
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
    fog: scene.fog.color.clone(), sun: sun.color.clone(), sunI: sun.intensity, hemiI: hemi.intensity };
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
    fragmentShader: 'uniform vec3 sunDir; uniform float show; varying vec3 vN; void main(){ float l=max(dot(normalize(vN),normalize(sunDir)),0.); gl_FragColor=vec4(vec3(.93,.92,.86)*(l+.025)*show,1.); }',
  }));
  moon.renderOrder = -9; moon.frustumCulled = false; scene.add(moon);
  const top = new THREE.Color(), hor = new THREE.Color(), bot = new THREE.Color(), c = new THREE.Color();
  let at = 0, light = null, last = null;

  function apply() {
    const { lat, lon } = place(), seen = skyAt(clock.now(), lat, lon);
    light = lightOf(seen); last = seen;
    const s = directionOf(seen.sun.alt, seen.sun.az), m = directionOf(seen.moon.alt, seen.moon.az);
    trueSun.set(s.x, s.y, s.z); moonDir.set(m.x, m.y, m.z);
    // the sky: night, lighter under a high bright moon, then dusk's glow, then the day's own
    const moonlit = Math.min(1, seen.moon.lit * smooth(-1, 20, seen.moon.alt));
    top.copy(pal.night.top).lerp(pal.moonlit.top, moonlit); hor.copy(pal.night.hor).lerp(pal.moonlit.hor, moonlit); bot.copy(pal.night.bot).lerp(pal.moonlit.bot, moonlit);
    top.lerp(pal.dusk.top, light.dusk); hor.lerp(pal.dusk.hor, light.dusk); bot.lerp(pal.dusk.bot, light.dusk);
    top.lerp(day.top, light.day); hor.lerp(day.hor, light.day); bot.lerp(day.bot, light.day);
    const u = sky.material.uniforms;
    u.top.value.copy(top); u.hor.value.copy(hor); u.bot.value.copy(bot); u.sunDir.value.copy(trueSun);
    if (u.glow) u.glow.value = light.glow;
    scene.fog.color.copy(hor).lerp(day.fog, light.day);
    // the lights: the sun from where it is, warmer low; the sky's; the moon's
    sun.position.copy(trueSun); sun.intensity = day.sunI * light.sun; sun.color.copy(day.sun).lerp(c.set(SUN_LOW), light.warm);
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
    if (Date.now() - at > EVERY_MS || !light) { at = Date.now(); apply(); }
    moon.position.copy(camera.position).addScaledVector(moonDir, MOON_DISTANCE);
    moon.lookAt(camera.position);
  });
  return { clock, apply: () => { at = Date.now(); apply(); }, light: () => light, seen: () => last, sunDirection: () => trueSun };
}
