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

export function startHeadlight(sky) {
  const THREE = window.THREE;
  const beam = new THREE.SpotLight(BEAM.color, 0, BEAM.reach, BEAM.angle, BEAM.penumbra, BEAM.decay), target = new THREE.Object3D();
  beam.target = target; scene.add(beam, target);
  const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.035, 12, 8), new THREE.MeshBasicMaterial({ color: 0xfff6dc }));
  scene.add(lamp);
  const look = new THREE.Vector3();
  let lit = false;
  const mode = () => (MODES.includes(settings.headlight) ? settings.headlight : 'auto');
  const choose = value => { settings.headlight = value; saveSettings(); $('#headlight').value = value; };
  $('#headlight').value = mode();
  $('#headlight').addEventListener('change', e => choose(e.target.value));
  $('#headlightField').classList.remove('hidden');
  // L (and the key it is on a Russian keyboard) goes round auto, on and off during a ride, saying which
  window.addEventListener('keydown', e => {
    if ((e.key !== 'l' && e.key !== 'L' && e.key !== 'д' && e.key !== 'Д') || (phase !== 'race' && phase !== 'countdown')) return;
    const next = MODES[(MODES.indexOf(mode()) + 1) % MODES.length];
    choose(next); toast($('#headlightField label').textContent.replace(/\s*\(.*\)$/, '') + ': ' + $(`#headlight option[value="${next}"]`).textContent);
  });
  appHooks.frame.push(() => {
    const seen = sky.seen(), riding = phase === 'race' || phase === 'countdown';
    lit = riding && headlightLit(mode(), seen ? seen.sun.alt : 90, lit);
    beam.intensity = lit ? BEAM.intensity : 0; lamp.visible = lit && playerAvatar.g.visible;
    if (!lit) return;
    // from the handlebar, down the road the camera looks along
    camera.getWorldDirection(look); look.y = 0; look.normalize();
    beam.position.copy(playerAvatar.g.position).addScaledVector(look, 0.55); beam.position.y += BEAM.height;
    target.position.copy(beam.position).addScaledVector(look, BEAM.ahead); target.position.y -= BEAM.height;
    lamp.position.copy(beam.position);
  });
  // the others' lamps (T057): as their app says, else -- a web page's rider -- on auto by the same sun; a glow on each,
  // a real light on the nearest few
  // on low, only the glows: three.js works every light into every lit pixel, at noon too (the rider's own beam stays)
  const theirs = new Map(), beams = Array.from({ length: quality() === 'low' ? 0 : OTHERS_LIT }, () => {
    const b = new THREE.SpotLight(BEAM.color, 0, BEAM.reach, BEAM.angle, BEAM.penumbra, BEAM.decay), aim = new THREE.Object3D();
    b.target = aim; scene.add(b, aim); return b;
  });
  const ahead = {}, here = {}, lamps = []; // the lit lamps of a frame, the same list each frame
  appHooks.frame.push(() => {
    const seen = sky.seen(), sunAlt = seen ? seen.sun.alt : 90, riding = phase === 'race' || phase === 'countdown';
    lamps.length = 0;
    for (const b of bots) {
      if (!b.remote) continue;
      let lamp = theirs.get(b.uid);
      if (!lamp) { lamp = { mesh: new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 6), new THREE.MeshBasicMaterial({ color: 0xfff6dc })), lit: false }; scene.add(lamp.mesh); theirs.set(b.uid, lamp); }
      lamp.lit = riding && headlightLit(b.headlight === 'on' || b.headlight === 'off' ? b.headlight : 'auto', sunAlt, lamp.lit);
      const model = riderModels.get(b);
      lamp.mesh.visible = lamp.lit && !!model && model.g.visible;
      if (!lamp.mesh.visible) continue;
      // their front: along the road from where they are drawn
      const s = b.vis ? b.vis.s : b.s;
      sampleAt(world.T, s, here); sampleAt(world.T, s + 2, ahead);
      look.set(ahead.x - here.x, 0, ahead.z - here.z).normalize();
      lamp.mesh.position.copy(model.g.position).addScaledVector(look, 0.55); lamp.mesh.position.y += BEAM.height;
      (lamp.dir ||= new THREE.Vector3()).copy(look); lamp.at = lamp.mesh.position; lamps.push(lamp);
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
  return { lit: () => lit };
}
