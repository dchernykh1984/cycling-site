import { asLight } from './glow.js';
import { drawnLand, topOf } from './rocks.js';

// The rider's headlight (issue #618, FR-DSK-033): on, off, or auto -- lit while the sun is under 2 degrees, out above 4,
// the gap keeping it from flickering at dusk -- chosen in the setup and switched with L during a ride. The web has none.
export const AUTO_ON_DEG = 2, AUTO_OFF_DEG = 4;
export const MODES = ['auto', 'on', 'off'];
// the others' lamps lit as real lights: the nearest few, the rest a glow
const OTHERS_LIT = 3;

export function headlightLit(mode, sunAlt, wasLit) {
  if (mode === 'on') return true;
  if (mode === 'off') return false;
  return sunAlt < AUTO_ON_DEG ? true : sunAlt > AUTO_OFF_DEG ? false : wasLit;
}

// A bike's lamp as the good ones throw their light (the maintainer, 2026-12-13: a cone lit one pool before the wheel):
// the road lit evenly from the wheel on and across its whole width with the verges, further off a narrower spot with
// a low light beside it, and nothing over an edge that comes down to the lamp's own height at the far end -- the
// trees and the sky stay dark, and a rider coming the other way is not dazzled.
// The light is a wide cone with its shape laid into it as a picture (beamPicture). It is thrown from over the lamp
// (BEAM.up, BEAM.ahead), not from it: light sent from a metre up strikes the road at so low an angle that whatever
// stands up in its way -- a trunk, a wheel ahead -- takes forty times the road's share, and burns white.
const BEAM = { color: 0xfff4e0, intensity: 30, reach: 130, angle: 58 * Math.PI / 180, penumbra: 0.1, decay: 0.6, pitch: 42 * Math.PI / 180, up: 2, ahead: 1 };
// the beam's top edge: nothing over it, and whole only EDGE_SOFT_DEG under it -- whole a third of a degree off it, it ran
// across a bank or a verge rising into it as a hard straight line, a lit triangle under it (the maintainer, 2026-12-19);
// softer still, the far spot down the road, two and a half degrees under, lost its light
const LAMP_M = 1, FAR_M = 80, RAD = Math.PI / 180, EDGE_SOFT_DEG = 1;
const step = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
// how wide the road is lit at a place, its middle's 1: `d` metres from the lamp, `side` degrees off the bike's line --
// its whole width and the verges by the bike, a narrower spot far off with a low light beside it
export function roadLit(d, side) {
  const wide = 52 - 38 * step(8, 60, d), off = Math.abs(side);
  return Math.max(1 - step(wide * 0.55, wide, off), 0.3 * (1 - step(24, 46, off)));
}
// The far light is at most FAR_SHARE times what goes to the road NEAR_M off: the road is lit evenly to some 13 m and
// less beyond -- a bank or a trunk that stands square in the far light's way takes it whole, and with more it burnt
// white (the picture has no way to know what the light will meet)
const FAR_SHARE = 6, NEAR_M = 3;
const gainAt = slant => slant ** (1 + BEAM.decay) / (LAMP_M + BEAM.up);
const MOST_GAIN = FAR_SHARE * gainAt(Math.hypot(NEAR_M - BEAM.ahead, LAMP_M + BEAM.up));
// how bright the light is in a direction: `down` degrees under the bike's level, `side` degrees off its line, as its
// source over the lamp sees them. What it takes to light a level road evenly: the light falls off with the distance
// (BEAM.decay) and strikes the road at an angle, both made up for as far as FAR_SHARE lets
export function beamAt(down, side) {
  const high = LAMP_M + BEAM.up, edge = Math.atan(BEAM.up / FAR_M) / RAD; // the edge: from the source down to the lamp's height at the far end
  const under = step(edge, edge + EDGE_SOFT_DEG, down);
  if (!under) return 0;
  // where this direction meets a level road: from the source, then from the lamp behind it
  const out = Math.min(FAR_M, high / Math.tan(Math.max(down, 0.01) * RAD)), fore = out * Math.cos(side * RAD) + BEAM.ahead, across = out * Math.sin(side * RAD);
  // nothing behind the front wheel
  return under * step(0.5, 1.4, fore) * roadLit(Math.hypot(fore, across), Math.atan2(across, fore) / RAD) * Math.min(gainAt(Math.hypot(out, high)), MOST_GAIN);
}
// The light dimmed for what stands in the far light's way: a bank at a hairpin, a rise in the road, met `m` metres off
// by the far light's rays, takes the whole of it and would burn white -- so the lamp gives less, as an eye narrows:
// whole from WATCH.full metres, a third at the nearest
const WATCH = { down: 2.4 * RAD, sides: [-24, -12, 0, 12, 24].map(a => a * RAD), steps: [6, 9, 13, 18, 24, 32], full: 34, least: 0.3, clear: 0.15 };
export const dimmedFor = m => Math.min(1, Math.max(WATCH.least, (m / WATCH.full) ** 0.8));
// the picture for the cone: size by size numbers, row 0 the cone's lowest, the brightest of them 1
const SIZE = 512;
export function beamPicture(size = SIZE) {
  const data = new Float32Array(size * size), reach = Math.tan(BEAM.angle), sp = Math.sin(BEAM.pitch), cp = Math.cos(BEAM.pitch);
  let most = 0;
  for (let j = 0; j < size; j++) for (let i = 0; i < size; i++) {
    // this point's direction: across and up in the cone's own frame, turned by the pitch into the bike's
    const x = ((i + 0.5) / size * 2 - 1) * reach, y = ((j + 0.5) / size * 2 - 1) * reach, up = y * cp - sp, ahead = y * sp + cp;
    most = Math.max(most, data[j * size + i] = beamAt(-Math.atan2(up, Math.hypot(x, ahead)) / RAD, Math.atan2(x, ahead) / RAD));
  }
  return data.map(v => v / most);
}

// where a bike carries its lamp, in its rider's own frame: on the handlebar's front (js/riders.js: the bar at .94 up, .5
// ahead) -- and where a frame's work puts it: once the riders stand where the frame draws them (appHooks.placed). Set
// from where they stood the frame before, it fell behind by the speed's step -- at 60 km/h into the rider's neck, which
// lit up
const ON_BAR = { x: 0, y: 0.97, z: 0.6 };
export const nextMode = mode => MODES[(MODES.indexOf(mode) + 1) % MODES.length];

export function startHeadlight(sky) {
  const THREE = window.THREE;
  // as half floats: the wheel's share of the light is a few thousandths of the far spot's
  const shape = beamPicture(), halves = new Uint16Array(SIZE * SIZE * 4);
  for (let k = 0; k < shape.length; k++) halves.fill(THREE.DataUtils.toHalfFloat(shape[k]), k * 4, k * 4 + 4);
  const picture = new THREE.DataTexture(halves, SIZE, SIZE, THREE.RGBAFormat, THREE.HalfFloatType);
  picture.magFilter = picture.minFilter = THREE.LinearFilter; picture.needsUpdate = true;
  const spot = () => { const b = new THREE.SpotLight(BEAM.color, 0, BEAM.reach, BEAM.angle, BEAM.penumbra, BEAM.decay), aim = new THREE.Object3D(); b.map = picture; b.target = aim; scene.add(b, aim); return b; };
  // a lamp at `at` on a bike pointing `dir`: its light thrown from over it and a little ahead, the cone pitched down
  // from the bike's own level -- up a climb with it (the cone's top stays the world's: no bike leans that far)
  const rise = new THREE.Vector3(), flat = new THREE.Vector3();
  const aimed = (b, at, dir) => {
    // the bike's up: square to its line, in the plane the line and the world's up make
    flat.set(-dir.x * dir.y, 1 - dir.y * dir.y, -dir.z * dir.y).normalize(); rise.copy(flat);
    b.position.copy(at).addScaledVector(rise, BEAM.up).addScaledVector(dir, BEAM.ahead);
    b.target.position.copy(b.position).addScaledVector(dir, Math.cos(BEAM.pitch) * 10).addScaledVector(rise, -Math.sin(BEAM.pitch) * 10);
  };
  const beam = spot();
  // the land as it is drawn round the road, banks and cuttings over it: what the far light may meet
  let landOf = null, ground = null;
  const groundAt = () => {
    if (landOf === world) return ground;
    landOf = world; ground = null;
    if (!world || !scenery) return null;
    let land = null; const over = [];
    scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && o.name === 'fills') over.push(topOf(o)); });
    const drawn = land && drawnLand(land);
    if (drawn) ground = (x, z) => { let y = drawn(x, z); for (const top of over) { const v = top(x, z); if (v != null && v > y) y = v; } return y; };
    return ground;
  };
  // how far off the far light's rays first meet the land: Infinity over a level road
  const ray = new THREE.Vector3(), right = new THREE.Vector3(), probe = new THREE.Vector3();
  const metAt = (from, dir, up, land) => {
    let met = Infinity;
    right.crossVectors(dir, up);
    for (const side of WATCH.sides) {
      ray.copy(dir).multiplyScalar(Math.cos(WATCH.down) * Math.cos(side)).addScaledVector(right, Math.cos(WATCH.down) * Math.sin(side)).addScaledVector(up, -Math.sin(WATCH.down));
      for (const m of WATCH.steps) {
        if (m >= met) break;
        probe.copy(from).addScaledVector(ray, m);
        const y = land(probe.x, probe.z);
        if (y != null && y > probe.y - WATCH.clear) { met = m; break; }
      }
    }
    return met;
  };
  let dim = 1, dimAt = performance.now();
  // a lamp is drawn only while it is lit, and then it is a light: it glows on high (glow.js)
  const shining = { value: 1 }, lampMaterial = () => asLight(new THREE.MeshBasicMaterial({ color: 0xfff6dc }), shining);
  const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.035, 12, 8), lampMaterial());
  scene.add(lamp);
  const look = new THREE.Vector3();
  // a figure's lamp on its bar, in the world, and the way its bike points along the ground
  const onBar = (g, at) => { g.updateMatrixWorld(); return at.set(ON_BAR.x, ON_BAR.y, ON_BAR.z).applyMatrix4(g.matrixWorld); };
  const heading = (g, dir) => dir.set(0, 0, 1).transformDirection(g.matrixWorld); // up a climb as the bike is
  let lit = false;
  const mode = () => (MODES.includes(settings.headlight) ? settings.headlight : 'auto');
  const words = value => $(`#headlight option[value="${value}"]`).textContent;
  // the button beside the view's shows which it is, and says so
  const show = value => { $('#headlight').value = value; $('#btnLight').dataset.mode = value; $('#btnLight').setAttribute('aria-label', t('headlight.now', { mode: words(value) })); };
  const choose = value => { settings.headlight = value; saveSettings(); show(value); };
  show(mode());
  appHooks.filled.push(() => show(mode())); // an account's copy of the settings, arriving later
  $('#headlight').addEventListener('change', e => choose(e.target.value));
  $('#headlightField').classList.remove('hidden'); $('#btnLight').classList.remove('hidden');
  // the button, and L (and the key it is on a Russian keyboard) during a ride, go round auto, on and off, saying which
  const turn = () => { const next = nextMode(mode()); choose(next); toast(t('headlight.now', { mode: words(next) })); };
  $('#btnLight').addEventListener('click', turn);
  window.addEventListener('keydown', e => {
    if ((e.key !== 'l' && e.key !== 'L' && e.key !== 'д' && e.key !== 'Д') || (phase !== 'race' && phase !== 'countdown')) return;
    if (Watch.who) return; // another rider watched, the watcher's own bike is not worked (js/watch.js)
    turn();
  });
  appHooks.frame.push(() => {
    const seen = sky.seen(), riding = phase === 'race' || phase === 'countdown';
    lit = riding && headlightLit(mode(), seen ? seen.sun.alt : 90, lit);
    beam.intensity = lit ? BEAM.intensity * dim : 0; lamp.visible = lit && playerAvatar.g.visible;
  });
  appHooks.placed.push(() => {
    if (!lit) return;
    // from the handlebar, the way the bike points: along its road, up a climb with it
    onBar(playerAvatar.g, lamp.position); aimed(beam, lamp.position, heading(playerAvatar.g, look));
    // dimmed for a bank in the far light's way, over a quarter of a second: no flicker as the road winds
    const land = groundAt(), now = performance.now(), want = land ? dimmedFor(metAt(beam.position, look, rise, land)) : 1;
    dim += (want - dim) * Math.min(1, (now - dimAt) / 250); dimAt = now;
  });
  // the others' lamps (T057): as their app says, else -- a web page's rider -- on auto by the same sun; a glow on each,
  // a real light on the nearest few
  // on low, only the glows: three.js works every light into every lit pixel, at noon too (the rider's own beam stays)
  const theirs = new Map(), beams = Array.from({ length: quality() === 'low' ? 0 : OTHERS_LIT }, spot);
  const lamps = []; // the lit lamps of a frame, the same list each frame
  appHooks.placed.push(() => {
    const seen = sky.seen(), sunAlt = seen ? seen.sun.alt : 90, riding = phase === 'race' || phase === 'countdown';
    lamps.length = 0;
    for (const b of bots) {
      if (!b.remote) continue;
      let lamp = theirs.get(b.uid);
      if (!lamp) { lamp = { mesh: new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 6), lampMaterial()), lit: false, dir: new THREE.Vector3() }; scene.add(lamp.mesh); theirs.set(b.uid, lamp); }
      lamp.lit = riding && headlightLit(b.headlight === 'on' || b.headlight === 'off' ? b.headlight : 'auto', sunAlt, lamp.lit);
      const model = riderModels.get(b);
      lamp.mesh.visible = lamp.lit && !!model && model.g.visible;
      // the rider watched (js/watch.js), at whose eyes the camera stands and whose figure gives way to the bars: their
      // beam lights the road on before them as one's own does, its lamp unseen -- on medium and high: on low no other
      // rider's beam lights, theirs neither, only one's own
      if (!lamp.mesh.visible && !(lamp.lit && model && b === Watch.who)) continue;
      // on their bar, their beam the way their bike points
      onBar(model.g, lamp.mesh.position); heading(model.g, lamp.dir);
      lamp.at = lamp.mesh.position; lamps.push(lamp);
    }
    for (const [uid, lamp] of theirs) if (!bots.some(b => b.remote && b.uid === uid)) { scene.remove(lamp.mesh); lamp.mesh.geometry.dispose(); lamp.mesh.material.dispose(); theirs.delete(uid); }
    lamps.sort((a, b) => a.at.distanceToSquared(camera.position) - b.at.distanceToSquared(camera.position));
    beams.forEach((beam, i) => {
      const lamp = lamps[i];
      beam.intensity = lamp ? BEAM.intensity : 0;
      if (!lamp) return;
      aimed(beam, lamp.at, lamp.dir);
    });
  });
  return { lit: () => lit, lamp: () => lamp.position, dim: () => dim };
}
