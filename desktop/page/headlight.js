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

// a bike's lamp: its cone about 48 degrees across, soft at the edge, reaching some 60 m; bright enough that a night
// ride sees the road ahead plainly (the maintainer, 2026-12-11)
// falling off with distance more slowly than a bare bulb's square: the road ahead lit, not a pool at the wheel
const BEAM = { color: 0xfff4e0, intensity: 180, reach: 80, angle: 0.34, penumbra: 0.6, decay: 1.3, ahead: 30, height: 1.05 };

// where a bike carries its lamp, in its rider's own frame: on the handlebar's front (js/riders.js: the bar at .94 up, .5
// ahead) -- and where a frame's work puts it: once the riders stand where the frame draws them (appHooks.placed). Set
// from where they stood the frame before, it fell behind by the speed's step -- at 60 km/h into the rider's neck, which
// lit up
const ON_BAR = { x: 0, y: 0.97, z: 0.6 };
export const nextMode = mode => MODES[(MODES.indexOf(mode) + 1) % MODES.length];

export function startHeadlight(sky) {
  const THREE = window.THREE;
  const beam = new THREE.SpotLight(BEAM.color, 0, BEAM.reach, BEAM.angle, BEAM.penumbra, BEAM.decay), target = new THREE.Object3D();
  beam.target = target; scene.add(beam, target);
  const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.035, 12, 8), new THREE.MeshBasicMaterial({ color: 0xfff6dc }));
  scene.add(lamp);
  const look = new THREE.Vector3();
  // a figure's lamp on its bar, in the world, and the way its bike points along the ground
  const onBar = (g, at) => { g.updateMatrixWorld(); return at.set(ON_BAR.x, ON_BAR.y, ON_BAR.z).applyMatrix4(g.matrixWorld); };
  const heading = (g, dir) => { dir.set(0, 0, 1).transformDirection(g.matrixWorld); dir.y = 0; return dir.normalize(); };
  let lit = false;
  const mode = () => (MODES.includes(settings.headlight) ? settings.headlight : 'auto');
  const words = value => $(`#headlight option[value="${value}"]`).textContent;
  // the button beside the view's shows which it is, and says so
  const show = value => { $('#headlight').value = value; $('#btnLight').dataset.mode = value; $('#btnLight').setAttribute('aria-label', t('headlight.now', { mode: words(value) })); };
  const choose = value => { settings.headlight = value; saveSettings(); show(value); };
  show(mode());
  $('#headlight').addEventListener('change', e => choose(e.target.value));
  $('#headlightField').classList.remove('hidden'); $('#btnLight').classList.remove('hidden');
  // the button, and L (and the key it is on a Russian keyboard) during a ride, go round auto, on and off, saying which
  const turn = () => { const next = nextMode(mode()); choose(next); toast(t('headlight.now', { mode: words(next) })); };
  $('#btnLight').addEventListener('click', turn);
  window.addEventListener('keydown', e => {
    if ((e.key !== 'l' && e.key !== 'L' && e.key !== 'д' && e.key !== 'Д') || (phase !== 'race' && phase !== 'countdown')) return;
    turn();
  });
  appHooks.frame.push(() => {
    const seen = sky.seen(), riding = phase === 'race' || phase === 'countdown';
    lit = riding && headlightLit(mode(), seen ? seen.sun.alt : 90, lit);
    beam.intensity = lit ? BEAM.intensity : 0; lamp.visible = lit && playerAvatar.g.visible;
  });
  appHooks.placed.push(() => {
    if (!lit) return;
    // from the handlebar, down the road the camera looks along
    camera.getWorldDirection(look); look.y = 0; look.normalize();
    onBar(playerAvatar.g, beam.position); lamp.position.copy(beam.position);
    target.position.copy(beam.position).addScaledVector(look, BEAM.ahead); target.position.y -= BEAM.height;
  });
  // the others' lamps (T057): as their app says, else -- a web page's rider -- on auto by the same sun; a glow on each,
  // a real light on the nearest few
  // on low, only the glows: three.js works every light into every lit pixel, at noon too (the rider's own beam stays)
  const theirs = new Map(), beams = Array.from({ length: quality() === 'low' ? 0 : OTHERS_LIT }, () => {
    const b = new THREE.SpotLight(BEAM.color, 0, BEAM.reach, BEAM.angle, BEAM.penumbra, BEAM.decay), aim = new THREE.Object3D();
    b.target = aim; scene.add(b, aim); return b;
  });
  const lamps = []; // the lit lamps of a frame, the same list each frame
  appHooks.placed.push(() => {
    const seen = sky.seen(), sunAlt = seen ? seen.sun.alt : 90, riding = phase === 'race' || phase === 'countdown';
    lamps.length = 0;
    for (const b of bots) {
      if (!b.remote) continue;
      let lamp = theirs.get(b.uid);
      if (!lamp) { lamp = { mesh: new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 6), new THREE.MeshBasicMaterial({ color: 0xfff6dc })), lit: false, dir: new THREE.Vector3() }; scene.add(lamp.mesh); theirs.set(b.uid, lamp); }
      lamp.lit = riding && headlightLit(b.headlight === 'on' || b.headlight === 'off' ? b.headlight : 'auto', sunAlt, lamp.lit);
      const model = riderModels.get(b);
      lamp.mesh.visible = lamp.lit && !!model && model.g.visible;
      if (!lamp.mesh.visible) continue;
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
      beam.position.copy(lamp.at); beam.target.position.copy(lamp.at).addScaledVector(lamp.dir, BEAM.ahead); beam.target.position.y -= BEAM.height;
    });
  });
  return { lit: () => lit, lamp: () => lamp.position };
}
