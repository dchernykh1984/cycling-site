'use strict';
/* ---------------- Камера ---------------- */
const cam = { q: new THREE.Quaternion(), init: false, yaw: 0, pitch: 0, dist: 7, oyaw: .6, opitch: .25 };
const _p0 = {}, _p1 = {}, _m4 = new THREE.Matrix4(), _v1 = new THREE.Vector3(), _v2 = new THREE.Vector3(), _qd = new THREE.Quaternion(), _e = new THREE.Euler(0, 0, 0, 'YXZ');
let viewMode = 'fpv';
// The views a ride cycles through (the maintainer, 2026-12-03): first person, a camera close behind, the far one
const VIEWS = ['fpv', 'near', 'chase'];
const VIEW_WORDS = { fpv: () => t('view.toFirst'), near: () => t('view.toNear'), chase: () => t('view.toFar') };
// A camera behind the rider, at a grown-up's size: how far back, how high over the road, how far ahead it looks. The
// near one is half as far from the rider's middle (1.1 m up) as the far one: half as far back, half as high over it
const RIDER_MIDDLE_M = 1.1;
const BEHIND = { chase: { back: 6.5, up: 2.3, ahead: 7 } };
BEHIND.near = { back: BEHIND.chase.back / 2, up: RIDER_MIDDLE_M + (BEHIND.chase.up - RIDER_MIDDLE_M) / 2, ahead: BEHIND.chase.ahead };
const nextView = v => VIEWS[(VIEWS.indexOf(v) + 1) % VIEWS.length];
const _p2 = {}, _v3 = new THREE.Vector3();
function setFov(f) { if (Math.abs(camera.fov - f) > .01) { camera.fov = f; camera.updateProjectionMatrix(); } }
function updateCamera(dt, cad, speed) {
  const T = world.T, vm = me.vis || me, o = riderPos(vm, _p0), a = sampleAt(T, vm.s + 9, _p1); // where the rider is drawn (js/pack.js)
  me.phase += (cad / 60) * Math.PI * 2 * dt;
  const sw = look.sway, ph = me.phase, rough = Math.min(1, speed / 12);
  // (the maintainer, 2026-11-29) The camera at the rider's own height: the figure's eyes in first person, the same framing
  // of it from behind and round it -- each of its distances scaled as the figure is (figureSize, race.js)
  const k = (playerAvatar.ch && playerAvatar.ch.size) || 1;
  if (photo && cam.mode === 'orbit') {
    const c = _v1.set(o.px, o.py + k, o.pz), d = cam.dist * k;
    camera.position.set(c.x + Math.sin(cam.oyaw) * Math.cos(cam.opitch) * d, c.y + Math.sin(cam.opitch) * d, c.z + Math.cos(cam.oyaw) * Math.cos(cam.opitch) * d);
    camera.lookAt(c); playerAvatar.g.visible = true; bars.visible = false; setFov(look.fov);
  } else if (!photo && BEHIND[viewMode]) {
    // вид сзади, ближний или дальний: камера едет за гонщиком по той же полосе
    const c = BEHIND[viewMode];
    playerAvatar.g.visible = true; bars.visible = false; setFov(Math.min(look.fov, 78));
    const b = sampleAt(T, vm.s - c.back * k, _p2), f = sampleAt(T, vm.s + c.ahead * k, _p1);
    const bl = laneOf(vm, b, vm.s - c.back * k), fl = laneOf(vm, f, vm.s + c.ahead * k);
    _v3.set(b.x + b.rx * bl, Math.max(b.y, o.y) + c.up * k + (Math.random() - .5) * .01 * rough * sw, b.z + b.rz * bl);
    if (!cam.cinit) { camera.position.copy(_v3); cam.cinit = true; } else camera.position.lerp(_v3, 1 - Math.exp(-dt * 6));
    _v2.set(f.x + f.rx * fl, f.y + 1.05 * k, f.z + f.rz * fl);
    camera.lookAt(_v2);
  } else {
    const bob = (Math.sin(ph * 2) * .012 + (Math.random() - .5) * .006 * rough) * sw;
    const lat = Math.sin(ph) * .025 * sw * (cad > 0 ? 1 : 0);
    playerAvatar.g.visible = false; bars.visible = true; setFov(look.fov);
    camera.position.set(o.px + o.rx * lat, o.py + look.h * k + bob, o.pz + o.rz * lat);
    const al = laneOf(vm, a, vm.s + 9);
    _v2.set(a.x + a.rx * al, a.y + look.h * k - .25, a.z + a.rz * al); // as far down the road at any height
    _m4.lookAt(camera.position, _v2, camera.up); _qd.setFromRotationMatrix(_m4);
    if (!cam.init) { cam.q.copy(_qd); cam.init = true; } else cam.q.slerp(_qd, 1 - Math.exp(-dt * 5));
    camera.quaternion.copy(cam.q);
    _e.set(cam.pitch + Math.sin(ph * 2 + 1) * .006 * sw, cam.yaw, Math.sin(ph) * .018 * sw * (cad > 0 ? 1 : 0));
    _qd.setFromEuler(_e); camera.quaternion.multiply(_qd);
    bars.rotation.z = -Math.sin(ph) * .02 * sw;
  }
  playerAvatar.g.position.set(o.px, o.py, o.pz); playerAvatar.g.rotation.y = riderHeading(vm); playerAvatar.g.rotation.x = -Math.atan(gradeAt(T, vm.s));
  poseRider(playerAvatar, me.phase);
  sky.position.copy(camera.position);
}
function setView(v, quiet) {
  viewMode = VIEWS.includes(v) ? v : 'chase'; cam.cinit = false; cam.init = false;
  $('#btnView').setAttribute('aria-label', VIEW_WORDS[nextView(viewMode)]()); // what a press turns to
  // the view chosen last, in a ride or on the setup page, is the one the next ride starts in: switched in a ride, it
  // was forgotten, the next one starting in the setup page's (the maintainer, 2026-12-04)
  if (settings.view !== viewMode) { settings.view = viewMode; $('#view').value = viewMode; saveSettings(); }
  if (!quiet) toast(VIEW_WORDS[viewMode]());
}
function setPhotoCam(mode) {
  cam.mode = mode;
  if (mode === 'orbit') { const o = sampleAt(world.T, me.s, {}); cam.oyaw = Math.atan2(-o.tx, -o.tz) + .55; cam.opitch = .22; cam.dist = 6; }
  document.querySelectorAll('#camSeg button').forEach(x => x.setAttribute('aria-pressed', x.dataset.cam === mode ? 'true' : 'false'));
}
function applyLook(name) {
  const L = LOOKS[name] || LOOKS.bodycam; Object.assign(look, L); look.name = name;
  camera.fov = look.fov; camera.updateProjectionMatrix(); syncPhotoUI();
}
