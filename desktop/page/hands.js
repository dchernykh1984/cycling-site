// The rider's hands in the app's first person (the maintainer, 2026-12-14: round gloves read as a drop bar's horns,
// and the figure's own hands, made to be seen from a few metres, are mittens before the eyes): a hand in a cycling
// glove with its fingers cut short, closed round the bar the bike is held by -- a flat bar's grip, a drop bar's drop,
// a time trial's tip -- the back of the glove smooth with its strap, the fingers' last joints bare, the
// forearm narrowing to the wrist and coming in from the frame's lower corner, as a rider sees their own hands. The web
// and the lower presets keep the page's round gloves (js/render.js makeBars).

const FINGERS = [ // [where along the bar, radius, the first joint's length, the second's, the last's]
  [0.03, 0.0086, 0.044, 0.026, 0.021], // index
  [0.0095, 0.009, 0.047, 0.029, 0.023], // middle
  [-0.0105, 0.0085, 0.044, 0.027, 0.022], // ring
  [-0.0295, 0.0075, 0.035, 0.021, 0.019], // little
];
// ARM_M: the forearm's length, as far as the elbow -- far enough to leave the frame past the eyes at the widest lens
const RAD = Math.PI / 180, ARM_M = 1;
// where the knuckles ride: so far over the bar's axis beyond its radius, so many degrees toward the arm from its top
const KNUCKLES_AT = 0.02, KNUCKLES_DEG = -26;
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
// sleeve); the cuff's limb is marked cuff.
// r: the bar's radius where the hand holds it; wrist: where the wrist is (a flat bar's grip runs across the arm, a
// drop along it); arm: the forearm's way from the wrist, a unit vector; upper: where the elbow is, { at: metres from
// the wrist, way: the upper arm's, a unit vector }, or none -- the forearm then on out of the frame
export function fist(r, wrist, arm, upper = null) {
  const pieces = [], limb = (part, a, b, ra, rb = ra) => pieces[pieces.push({ part, a, b, r: ra, r2: rb }) - 1];
  const knuckles = FINGERS.map(([x]) => round(x, r + KNUCKLES_AT, KNUCKLES_DEG));
  FINGERS.forEach(([x, f, , second, last], i) => {
    // the finger lies on the bar from its knuckle, round it: its first joint in the glove, the others bare. Each joint
    // is straight, a chord of the round it lies on: its ends set out by the chord's sag, so its middle lies on the bar
    // too, not in it
    const on = r + f, sag = Math.max(second, last) / on / 2, at = on / Math.cos(sag);
    let deg = 66;
    const middle = round(x, at, deg); deg += (second / on) / RAD;
    const end = round(x, at, deg); deg += (last / on) / RAD;
    // the first joint over the bar's top in two, round it, from the knuckle riding high
    const over = round(x, at, 18);
    limb('glove', knuckles[i], over, f + 0.0012, f + 0.0006);
    limb('glove', over, middle, f + 0.0006, f);
    limb('skin', middle, end, f * 0.97, f * 0.93);
    limb('skin', end, round(x, at, deg), f * 0.93, f * 0.86);
  });
  // the back of the hand: from the knuckles to the wrist, smooth, a little arched; the palm under it against the bar
  // its axes square and right-handed -- across it, its back's way (+y made square to its length), its length --: from
  // the knuckles' row they fell flat where the wrist lies on along the bar (a drop's, a time trial's tip), a rod in place of a
  // hand's back, and a left-handed set turned a ball inside out (review, 2026-12-15)
  const knuckleLine = lerp(knuckles[0], knuckles[3], 0.5), length = unit(wrist.map((v, k) => v - knuckleLine[k]));
  const back = unit([0, 1, 0].map((v, k) => v - length[1] * length[k])), across = cross(back, length);
  const lump = (at, a, b, c) => pieces.push({ part: 'glove', at, axes: [across.map(v => v * a), back.map(v => v * b), length.map(v => v * c)] });
  lump(toward(lerp(knuckleLine, wrist, 0.45), back, -0.004), 0.047, 0.017, 0.052);
  lump(toward(lerp(knuckleLine, wrist, 0.5), back, -0.019), 0.043, 0.016, 0.047);
  // the knuckles under the glove's padding, a shade lighter, as a cycling glove's back has it
  knuckles.forEach((k, i) => { const s = i === 3 ? 0.9 : 1; pieces.push({ part: 'pad', at: toward(k, back, -0.001), axes: [across.map(v => v * 0.0112 * s), back.map(v => v * 0.0072 * s), length.map(v => v * 0.0095 * s)] }); });
  // the thumb from the palm's index side round under the bar, its last joint bare
  // its root on the palm's side of the bar, never in it: a long wrist (a drop's) would bring it round into the bar
  const thumbRoot = outOf(lerp(wrist, round(0.036, r + 0.008, -92), 0.62), r + 0.018);
  // its ball round the bar's side on the way to the first joint, not across the bar
  const ball = outOf(lerp(thumbRoot, round(0.045, r + 0.0125, -130), 0.5), r + 0.0155);
  limb('glove', thumbRoot, ball, 0.0135, 0.0122);
  limb('glove', ball, round(0.045, r + 0.0125, -130), 0.0122, 0.0108);
  limb('glove', round(0.045, r + 0.0125, -130), round(0.041, r + 0.0108, -176), 0.0106, 0.0098);
  limb('skin', round(0.041, r + 0.0108, -176), round(0.035, r + 0.0098, -218), 0.0096, 0.0086);
  // the cuff at the wrist, and its tab on the back of the hand, a flat patch in the kit's colour
  limb('glove', toward(wrist, arm, -0.01), toward(wrist, arm, 0.032), 0.024, 0.025).cuff = true; // snug, as a glove's cuff is
  pieces.push({ part: 'strap', at: toward(lerp(wrist, knuckleLine, 0.3), back, 0.0205), axes: [across.map(v => v * 0.026), back.map(v => v * 0.0035), length.map(v => v * 0.016)] });
  // the forearm, narrow at the wrist, on out of the frame
  if (!upper) { limb('arm', toward(wrist, arm, 0.028), toward(wrist, arm, ARM_M), 0.0225, 0.042); return pieces; }
  // to the elbow, and the upper arm from it on out of the frame
  const elbow = toward(wrist, arm, upper.at);
  limb('arm', toward(wrist, arm, 0.028), elbow, 0.0225, 0.034);
  limb('arm', elbow, toward(elbow, upper.way, ARM_M), 0.035, 0.048);
  return pieces;
}

// How a right hand holds each kind of bar, in the frame before the eyes (riders.js beforeEyes: x right, y up, z toward
// the eyes): along the bar toward the index finger's end -- where the hand then follows the bar's own way there
// (riders.js onBar) --, the back of the hand, how far under the bike's mark of the place (riders.js holdOn) the bar's
// middle is, the bar's radius there (scripts/virtual_ride/build_bike.py), where the wrist is in the hand's own frame
// -- a flat bar's grip runs across the arm, a drop along it. No hood: hands on the hoods looked poor before the eyes,
// and a drop bar is held in its drops there (riders.js OWN_SEAT; the maintainer, 2026-12-15). `fixed`: first person
// holds the bar in this frame, not the bar's own way -- a time trial's forearm lies on its pad by it, and turned up its
// extension's bend the forearm went under the pad (the figures follow the bend: their forearms are their own)
export const GRIPS = {
  flat: { along: [-1, 0, 0], back: [0, 1, 0], under: 0.02, r: 0.017, wrist: [0.004, 0.047, -0.086] },
  drops: { along: [0, 0.12, -1], back: [0.65, 1, 0], r: 0.013, wrist: [-0.084, 0.04, -0.01] },
  aero: { along: [0, 0.3, -0.95], back: [0.6, 0.8, 0], under: 0.012, r: 0.011, wrist: [-0.08, 0.035, -0.01], turn: [0.06, 0.44, 0], elbow: 0.32, upper: [0.2, -0.23, 0.95], fixed: true },
};
// The forearm goes on from the hand as a wrist lets it (the maintainer, 2026-12-14: a wrist bent square to the arm,
// as none bends): along the back of the hand, from the knuckles through the wrist, turned out by the elbows' spread
// and a little down -- before the eyes, the right arm's. A grip's own `turn` in its place: a time trial's forearm lies
// on its pad, which stands as high as the tips (bike_tt), so it rises a little to it, the wrist bent down to the tip --
// turned down, the arms went under the pads (the maintainer, 2026-12-15). Its elbow on the pad's back, `elbow` metres
// from the wrist, the upper arm from it down out of the frame (`upper`, before the eyes): on straight, the forearm
// came up to the eyes and filled the frame
export const ARM_TURN = [0.3, -0.4, 0];
// the forearm's way for a hand's frame and grip, before the eyes: on from the knuckles' row through the wrist, turned
// by ARM_TURN or the grip's own turn
export function armWay({ x, y, z, grip }) {
  const knuckle = round(0, grip.r + KNUCKLES_AT, KNUCKLES_DEG), line = unit(grip.wrist.map((v, k) => v - knuckle[k]));
  const before = [0, 1, 2].map(k => x[k] * line[0] + y[k] * line[1] + z[k] * line[2]);
  return unit(before.map((v, k) => v + (grip.turn || ARM_TURN)[k]));
}
// the right hand's frame for a seat: x along the bar -- the grip's own way, or `along`, the bar's where the hand holds it
// (riders.js onBar) --, y the back of the hand, z the fingers' way, each a unit vector, y made square to x
export function handFrame(seat, along) {
  const grip = GRIPS[seat] || GRIPS.drops, x = unit(along || grip.along);
  const y = unit(grip.back.map((v, k) => v - dot(grip.back, x) * x[k]));
  return { x, y, z: cross(x, y), grip };
}

// a seat's right hand as fist() builds it: the arm's ways turned into the hand's own frame -- its axes are square to
// each other, so its rows turn them back
export function handPieces(seat, frame = handFrame(seat)) {
  const { x, y, z, grip } = frame, own = v => [x, y, z].map(axis => dot(axis, v));
  return fist(grip.r, grip.wrist, own(armWay(frame)), grip.upper ? { at: grip.elbow, way: own(unit(grip.upper)) } : null);
}

// shapes of points and normals as one, the same kind (non-indexed)
function joined(THREE, list) {
  const out = new THREE.BufferGeometry();
  for (const name of ['position', 'normal']) {
    const all = new Float32Array(list.reduce((n, g) => n + g.attributes[name].array.length, 0));
    let at = 0;
    for (const g of list) { all.set(g.attributes[name].array, at); at += g.attributes[name].array.length; }
    out.setAttribute(name, new THREE.BufferAttribute(all, 3));
  }
  list.forEach(g => g.dispose());
  return out;
}

// Both hands before the eyes: the right one at `right` (the place it holds, before the eyes), the left its mirror at
// `left` -- a bar's model stands a centimetre off its stem, so the left is no mirror of the right through the stem --,
// in the kit's colours -- glove, skin, strap (the kit's own), arm (skin or a long sleeve) -- as three.js shapes
// the rider's hands, the right one in `frame` round the bar's middle at `right`, the left its mirror round `left`
export function makeHands(THREE, seat, right, colours, left = [-right[0], right[1], right[2]], frame = handFrame(seat)) {
  const { x, y, z } = frame, pieces = handPieces(seat, frame);
  // a glove's fabric with a sheen that shows its shape, even a black one; its padding a shade lighter
  const colour = { ...colours, pad: new THREE.Color(colours.glove).lerp(new THREE.Color(0x9aa0a6), 0.28) };
  const made = Object.fromEntries(['glove', 'pad', 'skin', 'strap', 'arm'].map(part => [part, new THREE.MeshStandardMaterial({ color: colour[part], roughness: part === 'skin' || part === 'arm' ? 0.62 : 0.5, metalness: 0 })]));
  // each part's pieces as one shape: a hand is five meshes, not sixty
  const shapes = {}, up = new THREE.Vector3(0, 1, 0), from = new THREE.Vector3(), to = new THREE.Vector3(), m = new THREE.Matrix4(), q = new THREE.Quaternion();
  const put = (part, geometry) => (shapes[part] ||= []).push(geometry.toNonIndexed().applyMatrix4(m));
  for (const piece of pieces) {
    if (piece.axes) { // a lump: a ball stretched along its half-axes
      m.makeBasis(...piece.axes.map(a => new THREE.Vector3(...a))).setPosition(...piece.at);
      put(piece.part, new THREE.SphereGeometry(1, 20, 14));
      continue;
    }
    from.set(...piece.a); to.set(...piece.b);
    // a limb: a cone from one radius to the other, a ball at each end
    q.setFromUnitVectors(up, to.clone().sub(from).normalize());
    m.compose(from.clone().add(to).multiplyScalar(0.5), q, new THREE.Vector3(1, 1, 1));
    put(piece.part, new THREE.CylinderGeometry(piece.r2, piece.r, from.distanceTo(to), 16, 1, true));
    m.makeTranslation(from.x, from.y, from.z); put(piece.part, new THREE.SphereGeometry(piece.r, 16, 10));
    m.makeTranslation(to.x, to.y, to.z); put(piece.part, new THREE.SphereGeometry(piece.r2, 16, 10));
  }
  const hand = new THREE.Group();
  for (const [part, list] of Object.entries(shapes)) {
    const mesh = new THREE.Mesh(joined(THREE, list), made[part]);
    mesh.renderOrder = 5; mesh.name = part; hand.add(mesh);
  }
  hand.matrixAutoUpdate = false; hand.matrix.makeBasis(new THREE.Vector3(...x), new THREE.Vector3(...y), new THREE.Vector3(...z)).setPosition(...right);
  const mirror = new THREE.Group(), both = new THREE.Group();
  mirror.add(hand.clone()); mirror.scale.set(-1, 1, 1); // the mirror: the left hand, moved to its own place
  mirror.position.set(left[0] + right[0], left[1] - right[1], left[2] - right[2]);
  both.add(hand, mirror); both.name = 'own hands';
  both.userData.made = Object.values(made);
  return both;
}
