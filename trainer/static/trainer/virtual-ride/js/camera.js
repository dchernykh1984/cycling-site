'use strict';
/* ---------------- Камера ---------------- */
const cam = { q: new THREE.Quaternion(), init: false, share: 0 };
const _p0 = {}, _p1 = {}, _m4 = new THREE.Matrix4(), _v1 = new THREE.Vector3(), _v2 = new THREE.Vector3(), _qd = new THREE.Quaternion(), _e = new THREE.Euler(0, 0, 0, 'YXZ');
let viewMode = 'fpv';
// The views a ride cycles through (the maintainer, 2026-12-03): first person, a camera close behind, the far one --
// and first person in two (2026-12-14): swaying as a rider's head does at the pedals, and held steady, none of it
const VIEWS = ['fpv', 'steady', 'near', 'chase'];
const VIEW_WORDS = { fpv: () => t('view.toFirst'), steady: () => t('view.toSteady'), near: () => t('view.toNear'), chase: () => t('view.toFar') };
const firstPerson = v => v === 'fpv' || v === 'steady';
// A camera behind the rider, at a grown-up's size: how far back, how high over the road, how far ahead it looks. The
// near one is half as far from the rider's middle (1.1 m up) as the far one: half as far back, half as high over it
const RIDER_MIDDLE_M = 1.1;
const BEHIND = { chase: { back: 6.5, up: 2.3, ahead: 7 } };
BEHIND.near = { back: BEHIND.chase.back / 2, up: RIDER_MIDDLE_M + (BEHIND.chase.up - RIDER_MIDDLE_M) / 2, ahead: BEHIND.chase.ahead };
const TURN_LOOK_M = 1.5; // and how far ahead of a rider turning round (js/turn-round.js)
const nextView = v => VIEWS[(VIEWS.indexOf(v) + 1) % VIEWS.length];
const _p2 = {}, _v3 = new THREE.Vector3();
// A behind view's camera trails its place as a camera following the rider would, speed / CHASE_RATE m behind it; a new
// view starts so trailed. A switch flies the camera from where it was to where the new view keeps it, eased, over
// VIEW_FLY_S: put at its place without its trailing, it fell back after the cut, read as a jerk toward the rider and away
// again (the maintainer, 2026-12-06). The pose it leaves rides on with the rider, turned as they turn: left standing,
// the world stopped flowing past at the press. Within VIEW_FLY_BODY_M of the figure's eyes, scaled as the figure is
// -- in first person, and on the way into it or out of it -- the bars show in place of the figure: its head stands
// before the eyes, and out of first person it filled the view at the press.
const CHASE_RATE = 6, VIEW_FLY_S = .6, VIEW_FLY_BODY_M = 1;
const _lp = new THREE.Vector3(), _lq = new THREE.Quaternion(), _m5 = new THREE.Matrix4(), _fp = new THREE.Vector3();
const _yq = new THREE.Quaternion(), _up = new THREE.Vector3(0, 1, 0), _eye = new THREE.Vector3();
cam.follow = new THREE.Vector3(); cam.from = null;
function setFov(f) { if (Math.abs(camera.fov - f) > .01) { camera.fov = f; camera.updateProjectionMatrix(); } }
// cad, speed: the page's own rider's, whose figure is posed here whomever the camera rides with
function updateCamera(dt, cad, speed) {
  const T = world.T, own = me.vis || me;
  me.phase += (cad / 60) * Math.PI * 2 * dt;
  // the rider in view (js/watch.js): the camera rides with the one watched -- their place, their pedals, their speed
  const R = inView(), watched = R !== me, vm = R.vis || R, o = riderPos(vm, _p0), near = turning(vm); // where the rider is drawn (js/pack.js)
  const head = riderHeading(vm);
  if (watched) { cad = drawnCad(R.cad, R.P); speed = R.v; }
  // the steady first person sways not at all: no bob, no lean to either side, no roll. In a bend its eyes stay upright over
  // the wheels, and the bars alone lean (the maintainer, 2027-01-01); the swaying one's world leans by its share of the
  // bike's angle, half of it (2026-12-31)
  const steady = viewMode === 'steady', sw = steady ? 0 : look.sway, ph = R.phase, rough = Math.min(1, speed / 12);
  const lean = leanOf(vm), over = steady ? 0 : lean, share = viewMode === 'fpv' ? .5 : 0;
  // (the maintainer, 2026-11-29) The camera at the rider's own height: the figure's eyes in first person, the same framing
  // of it from behind and round it -- each of its distances scaled as the figure is (figureSize, race.js)
  const ch = watched ? R.ch : playerAvatar.ch, k = (ch && ch.size) || 1, h = look.h * k;
  // the eyes, over to the inside of a bend with the figure's. shortcut: the steady view's stay over the wheels, and one riding
  // close by on a bend's outside leans up to them, their helmet under the bars at the limit; hide such a one if it bothers
  _eye.set(o.px + o.rx * h * Math.sin(over), o.py + h * Math.cos(over), o.pz + o.rz * h * Math.sin(over));
  if (BEHIND[viewMode]) {
    // вид сзади, ближний или дальний: камера едет за гонщиком по той же полосе
    const c = BEHIND[viewMode];
    // turning round, it looks at the rider themselves: what lies 7 m ahead of them is behind its back by then
    const b = riderPos(vm, _p2, vm.s - c.back * k), f = riderPos(vm, _p1, vm.s + (c.ahead - (c.ahead - TURN_LOOK_M) * near) * k);
    _v3.set(b.px, Math.max(b.y, o.y) + c.up * k + (Math.random() - .5) * .01 * rough * sw, b.pz);
    if (!cam.cinit) { cam.follow.set(_v3.x - b.tx * speed / CHASE_RATE, _v3.y, _v3.z - b.tz * speed / CHASE_RATE); cam.cinit = true; } else cam.follow.lerp(_v3, 1 - Math.exp(-dt * CHASE_RATE));
    _v2.set(f.px, f.y + 1.05 * k, f.pz);
    _lp.copy(cam.follow); _m5.lookAt(_lp, _v2, camera.up); _lq.setFromRotationMatrix(_m5);
    flyTo(dt, Math.min(look.fov, 78), o, head, k, share);
  } else {
    const bob = (Math.sin(ph * 2) * .012 + (Math.random() - .5) * .006 * rough) * sw;
    const lat = Math.sin(ph) * .025 * sw * (cad > 0 ? 1 : 0);
    _lp.set(_eye.x + o.rx * lat, _eye.y + bob, _eye.z + o.rz * lat);
    const a = riderPos(vm, _p1, vm.s + 9 - 5 * near);
    _v2.set(a.px, a.y + h - .25, a.pz); // as far down the road at any height
    _m4.lookAt(_lp, _v2, camera.up); _qd.setFromRotationMatrix(_m4);
    if (!cam.init) { cam.q.copy(_qd); cam.init = true; } else cam.q.slerp(_qd, 1 - Math.exp(-dt * 5));
    _e.set(Math.sin(ph * 2 + 1) * .006 * sw, 0, Math.sin(ph) * .018 * sw * (cad > 0 ? 1 : 0) - lean * share);
    _lq.copy(cam.q).multiply(_qd.setFromEuler(_e));
    flyTo(dt, look.fov, o, head, k, share);
  }
  bars.rotation.z = -Math.sin(ph) * .02 * sw - lean * (1 - cam.share); // the rest of the bike's lean
  // the own figure where its rider is: on the road as any other's while another is watched
  placeFigure(playerAvatar.g, own);
  poseRider(playerAvatar, me.phase, own.s);
  sky.position.copy(camera.position);
}
// the camera put at the view's pose (_lp, _lq, fov) -- or, flying there after a switch, eased between the pose it left,
// carried on with the rider (o, facing head), and that one; the figure shown, or the bars within reach of its eyes
// (its size k); share: of the bike's lean, what the camera leans by there
function flyTo(dt, fov, o, head, k, share) {
  const f = cam.from;
  let e = 1;
  if (f) { f.t += dt; const u = Math.min(1, f.t / VIEW_FLY_S); e = u * u * (3 - 2 * u); if (u >= 1) cam.from = null; }
  if (e < 1) {
    _yq.setFromAxisAngle(_up, head);
    camera.position.lerpVectors(_fp.copy(f.p).applyQuaternion(_yq).add(_v1.set(o.px, o.py, o.pz)), _lp, e);
    camera.quaternion.copy(_yq).multiply(f.q).slerp(_lq, e); setFov(f.fov + (fov - f.fov) * e);
  } else { camera.position.copy(_lp); camera.quaternion.copy(_lq); setFov(fov); }
  cam.share = f ? f.share + (share - f.share) * e : share;
  const inHead = camera.position.distanceTo(_eye) < VIEW_FLY_BODY_M * k;
  // the figure of the rider in view, its head before the eyes, gives way to the bars; one's own, while another is
  // watched, is on the road as any other (js/watch.js)
  const watched = Watch.who && riderModels.get(Watch.who);
  if (watched) { watched.g.visible = !inHead; playerAvatar.g.visible = true; } else playerAvatar.g.visible = !inHead;
  // shortcut: watching, the bars before the eyes -- the desktop app's bike, hands and computer too -- are the watcher's
  // own bike's: the site sends no rider's bike; send it with the fields #714 adds if the watched one's is wanted
  bars.visible = inHead;
}
// the camera's pose as the rider carries it: its place from theirs and its turn from the way they face
function poseOnRider() {
  const R = inView(), vm = R.vis || R, o = riderPos(vm, {}), q = new THREE.Quaternion().setFromAxisAngle(_up, -riderHeading(vm));
  const p = camera.position.clone().sub(_v1.set(o.px, o.py, o.pz)).applyQuaternion(q);
  return { p, q: q.multiply(camera.quaternion), fov: camera.fov, share: cam.share, t: 0 };
}
function setView(v, quiet) {
  // a press flies the camera from where it is, mid-flight too; a quiet one (a ride's start, the menu) puts it there, and
  // so does one in a pause: its frames pass no time, and a flight stood still till the ride went on
  cam.from = quiet || paused || !camera || !world ? null : poseOnRider();
  viewMode = VIEWS.includes(v) ? v : 'chase'; cam.cinit = false; cam.init = false;
  $('#btnView').setAttribute('aria-label', VIEW_WORDS[nextView(viewMode)]()); // what a press turns to
  // the view chosen last, in a ride or on the setup page, is the one the next ride starts in: switched in a ride, it
  // was forgotten, the next one starting in the setup page's (the maintainer, 2026-12-04)
  if (settings.view !== viewMode) { settings.view = viewMode; $('#view').value = viewMode; saveSettings(); }
  if (!quiet) toast(VIEW_WORDS[viewMode]());
}
function applyLook(name) {
  const L = LOOKS[name] || LOOKS.bodycam; Object.assign(look, L); look.name = name;
  camera.fov = look.fov; camera.updateProjectionMatrix();
}
