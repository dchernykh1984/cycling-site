// The rider's hands in the app's first person (the maintainer, 2026-12-14: round gloves read as a drop bar's horns,
// and the figure's own hands, made to be seen from a few metres, are mittens before the eyes): a hand in a cycling
// glove with its fingers cut short, closed round the bar the bike is held by -- a flat bar's grip, a road bike's hood,
// its drop, a time trial's tip -- the back of the glove smooth with its strap, the fingers' last joints bare, the
// forearm narrowing to the wrist and coming in from the frame's lower corner, as a rider sees their own hands. The web
// and the lower presets keep the page's round gloves (js/render.js makeBars).

const FINGERS = [ // [where along the bar, radius, the first joint's length, the second's, the last's]
  [0.03, 0.0086, 0.044, 0.026, 0.021], // index
  [0.0095, 0.009, 0.047, 0.029, 0.023], // middle
  [-0.0105, 0.0085, 0.044, 0.027, 0.022], // ring
  [-0.0295, 0.0075, 0.035, 0.021, 0.019], // little
];
const RAD = Math.PI / 180, ARM_M = 0.34;
export const unit = v => { const l = Math.hypot(...v); return v.map(x => x / l); };
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a.reduce((sum, v, k) => sum + v * b[k], 0);
// a point round the bar: `along` it, `away` from its axis, at `deg` from the back of the hand toward the fingers' way
const round = (along, away, deg) => [along, away * Math.cos(deg * RAD), away * Math.sin(deg * RAD)];
const lerp = (a, b, t) => a.map((v, k) => v + (b[k] - v) * t);
const toward = (a, way, m) => a.map((v, k) => v + way[k] * m);
// a point at least `least` from the bar's axis, moved straight out from it if it was nearer
const outOf = (p, least) => { const d = Math.hypot(p[1], p[2]); return d >= least ? p : [p[0], p[1] * least / d, p[2] * least / d]; };

// A right hand closed round a bar, in the bar's frame: the bar along x through 0 -- its index finger's end +x --, the
// back of the hand +y, the fingers going over the bar toward +z and round under it; metres. A piece is a limb { part,
// a, b, r, r2 } -- round, from a (its radius r) to b (r2) -- or a lump { part, at, axes: [x, y, z] }, a ball stretched
// along those half-axes. part: glove (its back, palm and the fingers' first joints), pad (its padding over the
// knuckles), skin (what it leaves bare), strap (its tab on the back of the hand), arm (the forearm, skin or a long
// sleeve).
// r: the bar's radius where the hand holds it; wrist: where the wrist is (a flat bar's grip runs across the arm, a
// hood or a drop along it); arm: the forearm's way from the wrist, a unit vector
export function fist(r, wrist, arm) {
  const pieces = [], limb = (part, a, b, ra, rb = ra) => pieces.push({ part, a, b, r: ra, r2: rb });
  const knuckles = FINGERS.map(([x]) => round(x, r + KNUCKLES_AT, -26));
  FINGERS.forEach(([x, f, , second, last], i) => {
    // the finger lies on the bar from its knuckle, round it: its first joint in the glove, the others bare
    const at = r + f;
    let deg = 66;
    const middle = round(x, at, deg); deg += (second / at) / RAD;
    const end = round(x, at, deg); deg += (last / at) / RAD;
    limb('glove', knuckles[i], middle, f + 0.0012, f);
    limb('skin', middle, end, f * 0.97, f * 0.93);
    limb('skin', end, round(x, at, deg), f * 0.93, f * 0.86);
  });
  // the back of the hand: from the knuckles to the wrist, smooth, a little arched; the palm under it against the bar
  const knuckleLine = lerp(knuckles[0], knuckles[3], 0.5), along = unit(knuckles[0].map((v, k) => v - knuckles[3][k]));
  const length = unit(wrist.map((v, k) => v - knuckleLine[k])), side = unit(cross(along, length));
  const back = side[1] < 0 ? side.map(v => -v) : side; // the back of the hand's side: +y
  const lump = (at, a, b, c) => pieces.push({ part: 'glove', at, axes: [along.map(v => v * a), back.map(v => v * b), length.map(v => v * c)] });
  lump(toward(lerp(knuckleLine, wrist, 0.45), back, -0.004), 0.047, 0.017, 0.052);
  lump(toward(lerp(knuckleLine, wrist, 0.5), back, -0.019), 0.043, 0.016, 0.047);
  // the knuckles under the glove's padding, a shade lighter, as a cycling glove's back has it
  knuckles.forEach((k, i) => { const s = i === 3 ? 0.9 : 1; pieces.push({ part: 'pad', at: toward(k, back, -0.001), axes: [along.map(v => v * 0.0112 * s), back.map(v => v * 0.0072 * s), length.map(v => v * 0.0095 * s)] }); });
  // the thumb from the palm's index side round under the bar, its last joint bare
  // its root on the palm's side of the bar, never in it: a long wrist (a hood's) would bring it round into the bar
  const thumbRoot = outOf(lerp(wrist, round(0.036, r + 0.008, -92), 0.62), r + 0.0145);
  limb('glove', thumbRoot, round(0.045, r + 0.0115, -130), 0.0135, 0.0108);
  limb('glove', round(0.045, r + 0.0115, -130), round(0.041, r + 0.0095, -176), 0.0106, 0.0098);
  limb('skin', round(0.041, r + 0.0095, -176), round(0.035, r + 0.0088, -218), 0.0096, 0.0086);
  // the cuff at the wrist, and its tab on the back of the hand, a flat patch in the kit's colour
  limb('glove', toward(wrist, arm, -0.01), toward(wrist, arm, 0.032), 0.024, 0.025); // snug, as a glove's cuff is
  pieces.push({ part: 'strap', at: toward(lerp(wrist, knuckleLine, 0.3), back, 0.0205), axes: [along.map(v => v * 0.026), back.map(v => v * 0.0035), length.map(v => v * 0.016)] });
  // the forearm, narrow at the wrist, on out of the frame
  limb('arm', toward(wrist, arm, 0.028), toward(wrist, arm, ARM_M), 0.0225, 0.036);
  return pieces;
}

// How a right hand holds each kind of bar, in the frame before the eyes (riders.js beforeEyes: x right, y up, z toward
// the eyes): along the bar toward the index finger's end, the back of the hand, how far under the place it is held
// (riders.js handOn) the bar's middle is, the bar's radius there (scripts/virtual_ride/build_bike.py), where the wrist
// is in the hand's own frame -- a flat bar's grip runs across the arm, a hood or a drop along it
export const GRIPS = {
  flat: { along: [-1, 0, 0], back: [0, 1, 0], under: 0.02, r: 0.017, wrist: [0.004, 0.047, -0.086] },
  hoods: { along: [0, -0.22, -1], back: [0.42, 1, 0], under: 0.024, r: 0.017, wrist: [-0.084, 0.044, -0.01] },
  drops: { along: [0, 0.12, -1], back: [0.65, 1, 0], under: 0.03, r: 0.013, wrist: [-0.084, 0.04, -0.01] },
  aero: { along: [0, 0.3, -0.95], back: [0.6, 0.8, 0], under: 0.012, r: 0.011, wrist: [-0.08, 0.035, -0.01] },
};
// The forearm goes on from the hand as a wrist lets it (the maintainer, 2026-12-14: a wrist bent square to the arm,
// as none bends): along the back of the hand, from the knuckles through the wrist, turned out by the elbows' spread
// and a little down -- before the eyes, the right arm's
export const ARM_TURN = [0.3, -0.4, 0];
const KNUCKLES_AT = 0.02; // how far over the bar's axis the knuckles ride, beyond its radius
// the forearm's way for a hand's frame and grip, before the eyes: the wrist straight
export function armWay({ x, y, z, grip }) {
  const knuckle = [0, grip.r + KNUCKLES_AT, 0], line = unit(grip.wrist.map((v, k) => v - knuckle[k]));
  const before = [0, 1, 2].map(k => x[k] * line[0] + y[k] * line[1] + z[k] * line[2]);
  return unit(before.map((v, k) => v + ARM_TURN[k]));
}
// the right hand's frame for a seat: x along the bar, y the back of the hand, z the fingers' way, each a unit vector,
// y made square to x
export function handFrame(seat) {
  const grip = GRIPS[seat] || GRIPS.hoods, x = unit(grip.along);
  const y = unit(grip.back.map((v, k) => v - dot(grip.back, x) * x[k]));
  return { x, y, z: cross(x, y), grip };
}

// Both hands before the eyes: the right one at `right` (the place it holds, before the eyes), the left its mirror,
// in the kit's colours -- glove, skin, strap (the kit's own), arm (skin or a long sleeve) -- as three.js shapes
export function makeHands(THREE, seat, right, colours) {
  const frame = handFrame(seat), { x, y, z, grip } = frame, out = armWay(frame);
  // the arm's way in the hand's own frame: the frame's axes are square to each other, so its rows turn it back
  const pieces = fist(grip.r, grip.wrist, [x, y, z].map(axis => dot(axis, out)));
  // a glove's fabric with a sheen that shows its shape, even a black one; its padding a shade lighter
  const colour = { ...colours, pad: new THREE.Color(colours.glove).lerp(new THREE.Color(0x9aa0a6), 0.28) };
  const made = Object.fromEntries(['glove', 'pad', 'skin', 'strap', 'arm'].map(part => [part, new THREE.MeshStandardMaterial({ color: colour[part], roughness: part === 'skin' || part === 'arm' ? 0.62 : 0.5, metalness: 0 })]));
  const at = right.map((v, k) => v - y[k] * grip.under);
  const hand = new THREE.Group(), up = new THREE.Vector3(0, 1, 0), from = new THREE.Vector3(), to = new THREE.Vector3();
  const add = (geometry, part) => { const mesh = new THREE.Mesh(geometry, made[part]); mesh.renderOrder = 5; mesh.name = part; hand.add(mesh); return mesh; };
  for (const piece of pieces) {
    if (piece.axes) { // a lump: a ball stretched along its half-axes
      const ball = add(new THREE.SphereGeometry(1, 20, 14), piece.part);
      ball.matrixAutoUpdate = false;
      ball.matrix.makeBasis(...piece.axes.map(a => new THREE.Vector3(...a))).setPosition(...piece.at);
      continue;
    }
    from.set(...piece.a); to.set(...piece.b);
    const length = from.distanceTo(to), way = to.clone().sub(from).normalize();
    // a limb: a cone from one radius to the other, a ball at each end
    const tube = add(new THREE.CylinderGeometry(piece.r2, piece.r, length, 16, 1, true), piece.part);
    tube.position.copy(from).add(to).multiplyScalar(0.5); tube.quaternion.setFromUnitVectors(up, way);
    add(new THREE.SphereGeometry(piece.r, 16, 10), piece.part).position.copy(from);
    add(new THREE.SphereGeometry(piece.r2, 16, 10), piece.part).position.copy(to);
  }
  hand.matrixAutoUpdate = false; hand.matrix.makeBasis(new THREE.Vector3(...x), new THREE.Vector3(...y), new THREE.Vector3(...z)).setPosition(...at);
  const left = new THREE.Group(), both = new THREE.Group();
  left.add(hand.clone()); left.scale.set(-1, 1, 1); // the mirror: the left hand
  both.add(hand, left); both.name = 'own hands';
  both.userData.made = Object.values(made);
  return both;
}
