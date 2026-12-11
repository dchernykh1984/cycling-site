// The rider's headlight (issue #618, FR-DSK-033): on, off, or auto -- lit while the sun is under 2 degrees, out above 4,
// the gap keeping it from flickering at dusk -- chosen in the setup and switched with L during a ride. The web has none.
export const AUTO_ON_DEG = 2, AUTO_OFF_DEG = 4;
export const MODES = ['auto', 'on', 'off'];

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
  return { lit: () => lit };
}
