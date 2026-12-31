// The riders on high (issue #618, FR-DSK-040, T049): near the camera a rider is a figure on a road bike -- a man's or a
// woman's, in the kit the page paints (js/riders.js: the jersey's, sleeves', shorts' and shins' pictures, laid on the
// figure as the page lays them on its own), its legs turning the cranks, its wheels rolling. The models are
// desktop/page/models/ (scripts/virtual_ride/build_bike.py and build_rider.py; their makers in CREDITS.txt). Further
// off, and below high, a rider is the page's own figure: a pack of many is drawn as light as before. So is a ghost
// or a rider away made before the models came. A kit's picture in the list is the model, as the turning figure.
import { makeScreen, secondLine } from './computer.js';
import { GRIPS, cross, handFrame, makeHands, unit } from './hands.js';

export const NEAR_M = 90;
// a race's number: how far up the back from its small to the neck's foot, how far out of it
const BIB_UP = 0.42, BIB_OUT = 0.1;
// The page's turn of the cranks (poseRider: at 0 the right foot is at the top) as the share of the figure's one turn
export const turnOf = phase => ((phase / (2 * Math.PI)) % 1 + 1) % 1;
// the cranks' angle about the bike's axle for a phase: the model's stand with the right pedal forward, a quarter on
export const crankAt = phase => phase - Math.PI / 2;
// The shorts' two legs are one part in a figure's file, and so are the sleeves. Where a kit's right one has a picture of its
// own -- a word on that leg alone (ch.rightLegWord), a flag on the outside of either arm (ch.sleeveFlag) -- it is made a
// part of its own, its material by this name
export const RIGHT = { thigh: 'thighRight', sleeve: 'sleeveRight' };
// its triangles, [the rest, the right one's] as lists of corners, told apart by x at rest: the figure stands facing +z, its
// right side at x < 0. Nearer the middle than RIGHT_FROM_M is the strip that closes the shorts between the legs: left with
// the rest, or its triangles, as wide as the whole picture, showed a line of the leg's word over the saddle
export const RIGHT_FROM_M = 0.05;
export function rightApart(index, x) {
  const parts = [[], []];
  for (let i = 0; i < index.length; i += 3) parts[(x(index[i]) + x(index[i + 1]) + x(index[i + 2])) / 3 < -RIGHT_FROM_M ? 1 : 0].push(index[i], index[i + 1], index[i + 2]);
  return parts;
}
// Down the back a figure's file lays the jersey's picture by the angle round the body: near the spine it is squeezed, to a
// half between the shoulders, to a sixth at the waist, and a strip of ornament there ran out in a wedge. A kit drawn for the
// width of its back (ch.trueBack) is laid by the metres across it, JERSEY_M of them the whole picture's width -- a little
// less than round the page's own figure, or the word went over a woman's sides --, going over to the file's way toward the
// sides (BACK_M: from, to). A point's place across the picture, u, for its place across the back at rest, x metres to the
// rider's left
export const JERSEY_M = 0.9, BACK_M = [0.09, 0.13];
export function acrossBack(u, x) {
  const t = Math.min(1, Math.max(0, (Math.abs(x) - BACK_M[0]) / (BACK_M[1] - BACK_M[0]))), off = 0.5 - u;
  return u + (off - Math.round(off) - x / JERSEY_M) * (1 - t * t * (3 - 2 * t));
}
// what each of the models' materials is in a rider's colours (ch, js/kits.js): a colour, or the page's picture of it
export function paints(ch) {
  const skin = ch.skin, top = ch.sleeve || ch.a, sleeve = ch.sleeveTex ? 'sleeveTex' : top, shorts = ch.legBand || ch.legStripe || ch.legText || ch.lace ? 'legTex' : ch.bib || 0x16191d;
  return {
    frame: ch.bike, dark: 0x1c1f23, metal: 0xb9bec4, rim: ch.rim || 0xb9bec4, tyre: 0x151618,
    skin, jersey: 'jerseyTex', sleeve, [RIGHT.sleeve]: sleeve, forearm: ch.longSleeve ? top : skin, glove: 0x1c1f23,
    thigh: shorts, [RIGHT.thigh]: ch.rightLegWord ? 'legTex' : shorts, shin: ch.sock ? 'shinTex' : skin, shoe: ch.shoe,
    helmet: ch.helmet, glass: ch.glass || 0x0d0f12, hair: ch.hairC || 0x3a2416,
  };
}
// what the code asks of the models by name (a model built anew with other names fails the test, not a ride): the
// bike's parts that turn, the bones a race's number is hung between
export const BIKE_PARTS = { crank: 'crank', pedals: ['pedalL', 'pedalR'], wheels: ['wheelRear', 'wheelFront'], seat: 'seat' }, BACK_BONES = ['lumbar1', 'neck1'];
// a figure's file says how far up its tube the bike's saddle goes for its legs (build_rider.py: a longer post comes with it)
export const SADDLE = 'saddle';
export const LIMB_TURN = 0.5; // how far round a limb its picture is turned on the model (see dressed)
const KIT_SCALE = 2; // the kit's pictures as fine as kits.js paints them
// The bike and the seat by the kind of bike a rider chose (the page's BIKE_TYPES; the maintainer, 2026-12-13: a bike
// for each type, the rider seated for it): [the bike's file, the seat]. A road or gravel bike's rider holds the drops,
// the back as high as on the hoods ("drops-high": the riders held the hoods while the eyes held the drops, the
// maintainer, 2026-12-15), an aero road bike's the drops with the back lower, a time trial's lies on its bars, a flat
// bar's sits up: a figure for each flat bar ("flat-mtb", "flat-fs"), their bars standing up to 3 cm apart -- one figure
// for the three held the air over two of them (the maintainer, 2026-12-15). One who chose none -- every other rider of
// a ride, whose bike the page does not say -- rides the road bike.
// The third: how far its tyres stand taller than the road bike's, metres -- the bike and its rider lifted by as much,
// or a fat tyre ran sunk in the road (scripts/virtual_ride/build_bike.py KINDS).
export const BIKES = {
  road: ['bike', 'drops-high', 0], aero: ['bike_aero', 'drops', 0], tt: ['bike_tt', 'aero', 0], gravel: ['bike_gravel', 'drops-high', 0.005],
  hybrid: ['bike_hybrid', 'flat', 0.005], mtb: ['bike_mtb', 'flat-mtb', 0.01], fs: ['bike_fs', 'flat-fs', 0.012],
};
export const looksOf = kind => BIKES[kind] || BIKES.road;
// The bars before the eyes in first person (the maintainer, 2026-12-14): the chosen bike's own -- a drop bar, a time
// trial's base bar and extensions, a flat bar -- in the place of the page's drop bar (js/render.js makeBars), the
// hands where the rider of that bike holds it. Every bike is the road bike drawn over, its stem kept (build_bike.py):
// the stem's clamp stands where the page's bar has its middle.
export const BARS = 'bars', BARS_NEAR = 'barsNear'; // the riders' bars, and the same kept whole for the eyes (build_bike.py)
// In the app's first person the bars stand this much higher before the eyes than the page's (the maintainer,
// 2026-12-14): at the page's height the bar itself fell under the route's profile at the screen's foot, the hands
// all that showed -- and those are hands of their own, closed round this bar (hands.js). And the bars with the hands
// on them are tipped toward the eyes by BARS_TILT radians: the eyes before them stand far lower over the bar than a
// rider's do, and saw along the forearms, which hid the backs of the hands; tipped, they are seen from above, as a
// rider sees their own
export const BARS_LIFT_M = 0.09, BARS_TILT = 0.3;
// and raised or lowered for a seat (the maintainer, 2026-12-15): the bar and a short piece of its stem in sight, the
// hands where the seat holds it -- in the drops a little higher, their hands under the route's profile otherwise; a
// time trial's lower, its base bar and pads by the profile -- standing high, its arms filled half the frame
export const SEAT_RAISE_M = { drops: 0.02, aero: -0.13 };
// and lowered as the lens widens past the ride's own (js/render.js LOOKS.clean, 72 degrees): a wider one, the photo
// mode's of before 2026-12-16, showed the whole stem under the bar (the maintainer, 2026-12-15); by the tangent of half
// its angle
export const REST_FOV = 72, LENS_LOWER_M = 0.118;
export const liftFor = fov => BARS_LIFT_M - LENS_LOWER_M * (Math.tan(fov * Math.PI / 360) - Math.tan(REST_FOV * Math.PI / 360));
// the seat first person holds the bar in, for the seat a bike asks (BIKES) where it is another: a road or gravel bike's
// in the drops as the aero road bike's are (GRIPS.drops) -- hands on the hoods looked poor before the eyes (the
// maintainer, 2026-12-15) --, a mountain bike's flat bar as a hybrid's
export const OWN_SEAT = { 'drops-high': 'drops', 'flat-mtb': 'flat', 'flat-fs': 'flat' };
// a bar's radius at its clamp, metres (31.8 mm across)
export const BAR_R = 0.0159;
// the computer that much higher than the page has it, over the bar as the maintainer's own stands
export const COMPUTER_UP_M = 0.015;
// The computer's mount before the eyes, as the maintainer's own is (2026-12-15: the page's computer, lifted with the
// deck's tip, stood in the air, and two bands either side of the stem were not theirs): one, on the stem's faceplate
// in the middle, an arm up from it and forward to a cradle under the computer, the computer over the stem. `under`:
// the computer's box in the deck, whose middle the bar's axis runs through (clampOf), along x
// its pieces, metres: the foot [wide, high, deep] and how far before the bar's axis it stands, the arm [wide, thick]
// and how far before the computer's middle it reaches, the cradle [wide, thick, deep]
const MOUNT = { foot: [0.03, 0.026, 0.006], footBefore: 0.011, arm: [0.02, 0.006], armShort: 0.012, cradle: [0.034, 0.004, 0.036] };
export function makeMount(THREE, material, under) {
  const g = new THREE.Group(), add = (w, h, d, y, z, tilt = 0) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material); m.position.set(0, y, z); m.rotation.x = tilt; m.renderOrder = 5; g.add(m);
  };
  const { foot, arm, cradle } = MOUNT, face = -(BAR_R + MOUNT.footBefore), middle = (under.min.z + under.max.z) / 2, top = under.min.y;
  add(...foot, 0, face); // its foot on the faceplate
  // the arm, from the foot's upper half up to under the cradle
  const from = [foot[1] / 4, face - foot[2] / 2], to = [top - cradle[1] - arm[1] / 2, middle + MOUNT.armShort], long = Math.hypot(to[0] - from[0], to[1] - from[1]);
  add(arm[0], arm[1], long, (from[0] + to[0]) / 2, (from[1] + to[1]) / 2, Math.atan2(to[0] - from[0], from[1] - to[1]));
  add(cradle[0], cradle[1], cradle[2], top - cradle[1] / 2, middle); // the cradle, its top against the computer
  g.name = 'mount';
  return g;
}
// the page's bars' parts the first person's own stand in for (js/render.js makeBars)
export const PAGE_BARS = ['bar', 'hand', 'computer', 'tyre'];
// the clamp among a bar's points [[x, y, z], ...] in the bike's frame: over the stem, a little under its top, at its
// front -- found as build_bike.py finds it
// -- and across, the bar's middle: a bar's model stands a centimetre to one side of x = 0 with its stem, and the
// computer before the eyes stood beside the stem (the maintainer, 2026-12-15)
export function clampOf(points) {
  const xs = points.map(p => p[0]), stem = points.filter(p => Math.abs(p[0]) < 0.03), y = Math.max(...stem.map(p => p[1])) - 0.02;
  return [(Math.min(...xs) + Math.max(...xs)) / 2, y, Math.max(...stem.filter(p => Math.abs(p[1] - y) < 0.03).map(p => p[2])) - 0.015];
}
// a place on the bike as the page's bars hold it before the eyes: the bike's front away from them, its clamp at the bars'
// middle
export const beforeEyes = (p, clamp) => [clamp[0] - p[0], p[1] - clamp[1], clamp[2] - p[2]];
// Where the right hand holds a bar, in the bike's frame (y up, its front +z), first person's and the figures' alike
// (scripts/virtual_ride/build_rider.py runs these): a flat bar's grip and a time trial's tip as the bike marks them, a
// drop bar's drop DROP_HOLD_M before its end -- nearer, the hands held the bar's very ends (the maintainer,
// 2026-12-15) --, then set on the bar's own axis there as its surface shows it (onBar)
export const DROP_HOLD_M = 0.07;
const mean = list => [0, 1, 2].map(k => list.reduce((sum, p) => sum + p[k], 0) / list.length);
const spanOf = (list, k) => list.reduce(([lo, hi], p) => [Math.min(lo, p[k]), Math.max(hi, p[k])], [Infinity, -Infinity]);
// a way before the eyes in the bike's frame, and back (beforeEyes turns the bike half round)
export const turned = v => [-v[0], v[1], -v[2]];
// a mesh's surface as points about `step` apart, the same each time -- a straight tube's corners are at its ends alone:
// its corners [[x, y, z], ...] and its triangles' corners by number
export function surfaceOf(corners, index, step = 0.003) {
  let seed = 618;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647, out = [];
  for (let i = 0; i < index.length; i += 3) {
    const [a, b, c] = [0, 1, 2].map(k => corners[index[i + k]]), ab = b.map((v, k) => v - a[k]), ac = c.map((v, k) => v - a[k]);
    for (let n = Math.ceil(Math.hypot(...cross(ab, ac)) / 2 / step / step); n > 0; n--) {
      let u = random(), v = random();
      if (u + v > 1) { u = 1 - u; v = 1 - v; }
      out.push(a.map((w, k) => w + ab[k] * u + ac[k] * v));
    }
  }
  return out;
}
// the right hand's place on a bar, { at: the bar's middle under it, along: the way toward the index finger }, as the
// bike marks it: a mark is on its +x side, its left, the right hand's its mirror through the bar's middle
export function holdOn(seat, surface, marks = {}) {
  const [lo, hi] = spanOf(surface, 0), middle = (lo + hi) / 2, { x, y, grip } = handFrame(seat), along = turned(x);
  const mark = marks[seat === 'flat' ? 'grip' : 'tip'];
  if (seat !== 'drops' && mark) return { at: [2 * middle - mark[0], mark[1], mark[2]].map((v, k) => v - turned(y)[k] * grip.under), along };
  // a drop: its end the rearmost of its lowest stretch, then forward by DROP_HOLD_M, the middle of its tube there
  const right = surface.filter(p => p[0] < middle), bottom = spanOf(right, 1)[0], low = right.filter(p => p[1] < bottom + 0.02);
  const drop = mean(low)[0], z = spanOf(low, 2)[0] + DROP_HOLD_M;
  const slice = right.filter(p => Math.abs(p[0] - drop) < 0.04 && Math.abs(p[2] - z) < 0.005), floor = spanOf(slice, 1)[0];
  // a drop shorter than that, or a hole in its mesh: its lowest stretch, on the bar still -- not a place of no numbers,
  // where the hands vanished (review, 2026-12-15)
  return { at: mean(slice.length ? slice.filter(p => p[1] < floor + 0.032) : low), along };
}
// a hold set on the bar itself: the middle of the bar's surface a little behind it and a little before it, the bar's
// way from the one to the other -- a time trial's tip is marked on its extension's turned-up end, and a glove set by
// the mark closed round the air beside it (the maintainer, 2026-12-15)
export function onBar(surface, { at, along }) {
  for (let pass = 0; pass < 2; pass++) {
    const ahead = [], behind = [];
    for (const p of surface) {
      const d = p.map((v, k) => v - at[k]), on = d.reduce((sum, v, k) => sum + v * along[k], 0);
      if (Math.abs(on) < 0.03 && Math.hypot(...d.map((v, k) => v - on * along[k])) < 0.03) (on > 0 ? ahead : behind).push(p);
    }
    if (Math.min(ahead.length, behind.length) <= 20) break;
    const a = mean(ahead), b = mean(behind);
    ({ at, along } = { at: a.map((v, k) => (v + b[k]) / 2), along: unit(a.map((v, k) => v - b[k])) });
  }
  return { at, along };
}
// where the right hand holds this bar: on the bar's own way -- in first person but where its grip is held as set
// (GRIPS fixed); a figure's follows every bar, its forearm its own (`follow`)
export function gripOn(seat, surface, marks = {}, follow = !GRIPS[seat]?.fixed) {
  const hold = holdOn(seat, surface, marks);
  return follow ? onBar(surface, hold) : hold;
}
// both hands before the eyes, [right, left], from one of them (gripOn, before the eyes) and the bar's points: the other
// its mirror through this bar's middle -- the bars differ by millimetres, and a hand mirrored through another middle
// held the air beside its drop (the maintainer, 2026-12-15)
export function bothHands(hand, points, clamp) {
  const xs = points.map(p => p[0]), middle = clamp[0] - (Math.min(...xs) + Math.max(...xs)) / 2; // turned before the eyes
  const other = [2 * middle - hand[0], hand[1], hand[2]];
  return hand[0] > other[0] ? [hand, other] : [other, hand];
}
// a figure's file: the man's or the woman's, in a seat (the drops' are the first ones made, under their plain names)
export const figureFile = (female, seat) => `rider_${female ? 'f' : 'm'}${seat === 'drops' ? '' : `_${seat}`}`;

export function startRiders() {
  const THREE = window.THREE;
  if (quality() !== 'high' || typeof window.makeRider !== 'function') return { on: () => false };
  let ready = null, clone = null, fetched = null;
  const asked = {}, models = {}, grips = {}, pageMake = window.makeRider, pagePose = window.poseRider, pageBib = window.setBib, pageFree = window.freeRiderModel, pageDrop = window.dropKitRider;
  let failed = false, pictures = 0, pictured = '', stale = false;
  // the page's own view of a kit's picture, kept: the app's comes nearer from it for the bike shown (framePictures)
  const pageView = typeof KIT_THUMB_VIEW !== 'undefined' ? { from: [...KIT_THUMB_VIEW.from], at: [...KIT_THUMB_VIEW.at] } : null;
  Promise.all([import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/SkeletonUtils.js')]).then(([gltf, skeletons]) => {
    clone = skeletons.clone;
    const loader = new gltf.GLTFLoader();
    // a file of the models, fetched once: a figure's pictures are canvases on the page, their top at the top -- the
    // models' own layout is glTF's, upside down to that
    fetched = file => (asked[file] ||= loader.loadAsync(new URL(`./models/${file}.glb`, import.meta.url).href).then(got => {
      if (file.startsWith('rider_')) got.scene.traverse(o => { if (o.isSkinnedMesh && o.geometry.attributes.uv) { const uv = o.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i)); } });
      models[file] = got;
    }));
    // the road bike and its riders first: every rider's until another kind's files have come
    const [bike, seat] = looksOf();
    return Promise.all([bike, figureFile(false, seat), figureFile(true, seat)].map(fetched));
  }).then(() => {
    ready = true;
    if (typeof playerAvatar !== 'undefined' && playerAvatar) setPlayerChar(settings.char); // the rider's own figure, made before the models came; the others at their next pose
    framePictures(); // the kits' pictures drawn before the models came are the page's figures
  }).catch(e => console.error('riders: the models did not load', e));

  const finer = make => {
    const plain = window.canvasTex;
    window.canvasTex = (w, h, draw) => plain(w * KIT_SCALE, h * KIT_SCALE, g => { g.scale(KIT_SCALE, KIT_SCALE); draw(g, w, h); });
    try { return make(); } finally { window.canvasTex = plain; }
  };
  const dressed = (ch, made) => {
    const of = paints(ch);
    return name => {
      if (!made.has(name)) {
        const paint = of[name];
        if (typeof paint === 'string') {
          const map = finer(() => window[paint](ch, Object.values(RIGHT).includes(name))); map.wrapS = THREE.RepeatWrapping;
          // round a limb the model's picture begins at its front, the page's at its back, where its seam is hidden:
          // turned half way round, as the jersey's own picture already is (js/riders.js jerseyTex)
          if (paint !== 'jerseyTex') map.offset.x = LIMB_TURN;
          made.set(name, new THREE.MeshLambertMaterial({ map }));
        }
        else made.set(name, new THREE.MeshLambertMaterial({ color: paint != null ? paint : 0x888888 }));
      }
      return made.get(name);
    };
  };
  // the shapes a kit needs otherwise than a figure's file has them, made once for a file: a right leg or sleeve apart, the
  // jersey laid true across the back
  const cuts = new WeakMap(), partOf = (figure, name) => { let part = null; figure.traverse(o => { if (o.isMesh && o.material.name === name) part = o; }); return part; };
  const cutOf = (mesh, make) => { if (!cuts.has(mesh.geometry)) cuts.set(mesh.geometry, make(mesh.geometry)); return cuts.get(mesh.geometry); };
  const shape = (attributes, index) => { const g = new THREE.BufferGeometry(); g.attributes = attributes; return g.setIndex(index); };
  const partRight = (figure, name) => {
    const both = partOf(figure, name), right = both.clone();
    [both.geometry, right.geometry] = cutOf(both, ({ attributes, index }) => rightApart(index.array, i => attributes.position.getX(i)).map(own => shape(attributes, own)));
    right.material = new THREE.MeshLambertMaterial({ name: RIGHT[name] });
    both.parent.add(right);
  };
  const layBack = figure => {
    const jersey = partOf(figure, 'jersey');
    jersey.geometry = cutOf(jersey, ({ attributes, index }) => {
      const uv = attributes.uv.clone();
      for (let i = 0; i < uv.count; i++) if (attributes.normal.getZ(i) < 0) uv.setX(i, acrossBack(uv.getX(i), attributes.position.getX(i)));
      return shape({ ...attributes, uv }, index);
    });
  };
  // the figure and its bike for a rider's colours, in the page's frame of a rider
  const real = ch => {
    // its kind of bike and the seat for it, once their files are here: asked for now, the road bike's meanwhile, and
    // the rider's own figure made anew when they come
    let [bikeFile, sits, taller] = looksOf(ch.bikeKind);
    if (!models[bikeFile] || !models[figureFile(ch.female, sits)]) {
      Promise.all([bikeFile, figureFile(ch.female, sits)].map(fetched)).then(() => {
        if (typeof playerAvatar !== 'undefined' && playerAvatar && playerAvatar.ch === ch) setPlayerChar(settings.char);
        // and the menu's turning figure, made of a character of its own: it kept the road bike (review, 2026-12-13)
        if (typeof prev !== 'undefined' && prev && prev.model && prev.model.ch === ch) setPreview(settings.char);
      }).catch(e => console.error('riders: a bike\'s models did not load', e));
      [bikeFile, sits, taller] = looksOf();
    }
    const made = new Map(), g = new THREE.Group(), material = dressed(ch, made), bike = models[bikeFile].scene.clone(true), who = models[figureFile(ch.female, sits)], figure = clone(who.scene);
    if (ch.rightLegWord) partRight(figure, 'thigh');
    if (ch.sleeveFlag) partRight(figure, 'sleeve');
    if (ch.trueBack) layBack(figure);
    const near = bike.getObjectByName(BARS_NEAR); if (near) near.removeFromParent(); // the first person's bars alone: every rider near draws the light ones
    for (const part of [bike, figure]) part.traverse(o => { if (o.isMesh) { o.material = material(o.material.name); o.frustumCulled = !o.isSkinnedMesh; } });
    g.add(bike, figure); g.position.y = taller;
    // the saddle as high as this figure's legs ask: the bike's own stands for a rider far shorter
    const lift = figure.getObjectByName(SADDLE), seat = bike.getObjectByName(BIKE_PARTS.seat);
    if (lift && seat) seat.position.add(lift.position);
    const mixer = new THREE.AnimationMixer(figure), clip = who.animations[0];
    mixer.clipAction(clip).play(); mixer.setTime(0); g.updateMatrixWorld(true);
    // the small of the back, and the way out of it: where a race's number hangs (the torso keeps still as the legs turn)
    const bones = {}; figure.traverse(o => { if (o.isBone) bones[o.name.replace(/_\d+$/, '')] = o; });
    const low = bones[BACK_BONES[0]].getWorldPosition(new THREE.Vector3()), high = bones[BACK_BONES[1]].getWorldPosition(new THREE.Vector3());
    const spine = high.clone().sub(low).normalize(), out = new THREE.Vector3(0, spine.z, -spine.y);
    const named = name => bike.getObjectByName(name);
    return { g, taller, mixer, made, figure, long: clip.duration, crank: named(BIKE_PARTS.crank), pedals: BIKE_PARTS.pedals.map(named).filter(Boolean), wheels: BIKE_PARTS.wheels.map(named).filter(Boolean),
      back: { at: low.lerp(high, BIB_UP).addScaledVector(out, BIB_OUT), out }, plates: [] };
  };
  // what a rider's model took of the graphics card, given back when the rider goes: its kit's pictures and colours,
  // its skeleton's own picture of bones (the shapes are every rider's, kept)
  const free = m => {
    m.mixer.stopAllAction(); m.mixer.uncacheRoot(m.figure);
    m.made.forEach(material => { if (material.map) material.map.dispose(); material.dispose(); });
    m.figure.traverse(o => { if (o.isSkinnedMesh) o.skeleton.dispose(); });
  };
  // The model put beside the page's figure of a rider: the figure under a group of its own, one of the two shown by
  // how near the camera is. A model that cannot be made -- a file built anew without what the code asks of it --
  // leaves the page's figure, said once.
  const upgrade = R => {
    if (failed) return;
    let model;
    try { model = real(R.ch); } catch (e) {
      failed = true; console.error('riders: the model could not be made, the page\'s figures stay', e);
      // and the kits' pictures theirs, in the page's own view: nearer, it cut their heads -- the list being drawn too, its
      // camera made before this picture's rider (review); an open list drawn again at the menu's next frame, not here,
      // where it may be half drawn (review)
      if (pageView) {
        for (const end of ['from', 'at']) KIT_THUMB_VIEW[end] = [...pageView[end]];
        kitThumbs.clear(); stale = true;
        if (typeof kitThumbGL !== 'undefined' && kitThumbGL) { kitThumbGL.c.position.set(...pageView.from); kitThumbGL.c.lookAt(...pageView.at); }
      }
      return;
    }
    const far = new THREE.Group(); [...R.g.children].forEach(o => far.add(o));
    R.g.add(far, model.g); far.visible = false;
    R.real = Object.assign(model, { far });
    if (R.bibPlate) hang(R); // a number given before the model came
  };
  window.makeRider = function (ch) {
    const R = pageMake.call(this, ch);
    if (ready) upgrade(R);
    return R;
  };
  // The kits' pictures show the bike and the seat the turning figure has, once that bike and both its figures are here:
  // the view brought as much nearer as the man's model sits lower than the page's figure, measured -- 0.82 of it on a
  // time trial bike, as high upright on a mountain bike (2026-12-19); one ratio for every bike cut the upright heads.
  // Pictures on another bike, or the page's figures drawn before the models came, are drawn again: they kept the road
  // bike under a turning figure on another (review).
  const framePictures = () => {
    if (!pageView || !ready || failed) return;
    const [bike, sits] = looksOf(settings.bikeType), files = [bike, figureFile(false, sits), figureFile(true, sits)];
    if (!files.every(f => models[f])) { Promise.all(files.map(fetched)).then(framePictures).catch(e => console.error('riders: a bike\'s models did not load', e)); return; }
    const look = `${bike}/${sits}`;
    if (look === pictured) return;
    const m = makeRider(Object.assign(kitted(PLAYER_CH, ownKit()), { female: false, size: 1 }));
    if (!m.real) return; // a model that cannot be made: the page's figures, in the page's view
    poseRider(m, 0);
    const top = o => new THREE.Box3().setFromObject(o, true).max.y, near = top(m.real.g) / top(m.real.far);
    pageDrop(m);
    for (const end of ['from', 'at']) KIT_THUMB_VIEW[end] = pageView[end].map(v => v * near);
    pictured = look; kitThumbs.clear(); stale = true; drawPictures();
  };
  // the list drawn again where it is open, in the menu alone: in a ride, at the menu's first frame -- all its pictures at
  // once would stall the ride
  const drawPictures = () => {
    if (phase !== 'menu') return;
    stale = false;
    const list = document.getElementById('kitPick');
    if (list && !list.classList.contains('hidden')) renderKits();
  };
  // a kit's picture in the list is the model on its bike, as the turning figure over the list -- the page's own figures
  // stood there (the maintainer, 2026-12-19). The page draws it (js/kits.js kitThumb) and gives back what it drew: the
  // model's own pictures here, its shapes every rider's, kept -- given back, the turning figure and every next picture
  // loaded them anew
  if (typeof pageDrop === 'function') window.dropKitRider = function (m) {
    if (m.real) pictures++;
    return pageDrop.call(this, m);
  };
  // whichever figure the page gives back -- a rider's gone, a picture's, the menu's and the rider's own as a kit is chosen
  // (js/riders.js) --, the app's own model comes out of it first: the page gives back the shapes, and the model's are
  // every rider's
  if (typeof pageFree === 'function') window.freeRiderModel = function (m) {
    if (m.real) { m.real.g.removeFromParent(); free(m.real); }
    return pageFree.call(this, m);
  };
  const pagePreview = window.setPreview;
  if (typeof pagePreview === 'function') window.setPreview = function (id) {
    const out = pagePreview.call(this, id);
    framePictures(); // another bike chosen: the kits' pictures on it
    return out;
  };
  // whether the page has changed a rider's own figure's look -- a ghost's see-through, one away and grey: such a
  // rider keeps the page's figure, whose look the page goes on changing
  const changed = R => { let yes = false; R.g.traverse(o => { if (o.isMesh && (o.userData.own || (o.material && o.material.opacity < 1))) yes = true; }); return yes; };
  const at = new THREE.Vector3();
  // crank: the page's phase of the pedals -- not the page's own phase, the menu's or a ride's, which it hid here (review)
  window.poseRider = function (R, crank, s) {
    // a rider made before the models came gets its model now, once
    if (R && !R.real && ready && !R.asked) { R.asked = true; if (!changed(R)) upgrade(R); }
    if (stale && phase === 'menu' && typeof prev !== 'undefined' && prev && R === prev.model) drawPictures(); // back from a ride
    const m = R && R.real;
    if (!m) return pagePose.call(this, R, crank, s);
    // in another picture than the ride's -- the menu's turning figure -- always the model
    const near = !R.g.parent || R.g.parent !== scene || R.g.getWorldPosition(at).distanceTo(camera.position) < NEAR_M;
    m.g.visible = near; m.far.visible = !near;
    if (!near) return pagePose.call(this, R, crank, s);
    m.mixer.setTime(turnOf(crank) * m.long * 0.9999);
    const turn = crankAt(crank);
    if (m.crank) m.crank.rotation.x = turn;
    m.pedals.forEach(p => { p.rotation.x = -turn; }); // a pedal stays level under its foot
    const rolled = wheelTurn(R, crank, s, WHEEL_M + m.taller); // js/riders.js: by the road under them
    m.wheels.forEach(w => { w.rotation.x = rolled; });
  };
  // a race's number on the model's back as on the page's figure's: one plate with each of the two
  const hang = R => {
    const m = R.real, plate = R.bibPlate, own = plate.clone();
    m.far.add(plate); // the page's, where the page put it: with the page's figure
    own.position.copy(m.back.at); own.lookAt(m.back.at.clone().add(m.back.out));
    m.g.add(own); m.plates.push(own);
  };
  window.setBib = function (model, bib) {
    const m = model && model.real;
    if (m) { m.plates.splice(0).forEach(p => p.parent && p.parent.remove(p)); if (model.bibPlate) model.g.add(model.bibPlate); } // the last one back where the page takes it from
    pageBib.call(this, model, bib);
    if (m && model.bibPlate) hang(model);
  };
  // the bars before the eyes, as the rider's own bike is (BARS): its file's bar in the page's bars in place of the
  // page's drop bar, held by the rider's own hands (hands.js) in place of the page's round gloves, with a copy of
  // the page's computer on a mount (makeMount), the whole lifted BARS_LIFT_M (and SEAT_RAISE_M) and tipped
  // BARS_TILT; the page's drop bar, round gloves, computer and tyre out of sight. Until the first bike's file has
  // come, the page's bars; after a change of bike, the last one's until the new one's has come. Bars that cannot be
  // put there -- a file built anew otherwise -- leave the page's, said once.
  let shownBars = null, shownFor = null, clamp = null, barsFailed = false, cockpit = null, pageY = null, liftedY = null, mount = null, screen = null, screenFailed = false;
  const barMaterial = new THREE.MeshStandardMaterial({ color: 0x1b1d20, roughness: 0.55, metalness: 0.3 }); // as the page's bars
  const barPoints = file => {
    const scene = models[file].scene, bar = scene.getObjectByName(BARS_NEAR) || scene.getObjectByName(BARS), at = bar.geometry.attributes.position, v = new THREE.Vector3(), out = [];
    models[file].scene.updateMatrixWorld(true);
    for (let i = 0; i < at.count; i++) out.push(v.fromBufferAttribute(at, i).applyMatrix4(bar.matrixWorld).toArray());
    return { bar, out };
  };
  // the matrix that puts a place on the bike before the eyes (beforeEyes): the bike's front away from them, its clamp
  // at the bars' middle
  const eyes = () => new THREE.Matrix4().makeRotationY(Math.PI).multiply(new THREE.Matrix4().makeTranslation(-clamp[0], -clamp[1], -clamp[2]));
  // the rider's hands on this bar, in the kit's colours (hands.js): [right, left] where the bike is held (bothHands)
  const ownHands = (ch, seat, [right, left], frame) => {
    const kit = paints(ch);
    return makeHands(THREE, seat, right, { glove: kit.glove, skin: kit.skin, strap: ch.mark || ch.a || kit.glove, arm: kit.forearm }, left, frame);
  };
  const dropCockpit = () => {
    bars.children.filter(o => o.name === 'own deck').forEach(o => bars.remove(o));
    if (cockpit && cockpit.hands) { cockpit.hands.traverse(o => { if (o.isMesh) o.geometry.dispose(); }); cockpit.hands.userData.made.forEach(m => m.dispose()); }
    cockpit = null;
  };
  const ownBars = () => {
    const ch = playerAvatar.ch, [file, bikeSeat] = looksOf(ch.bikeKind), seat = OWN_SEAT[bikeSeat] || bikeSeat;
    if (!models[file] || !models[looksOf()[0]]) return;
    clamp ||= clampOf(barPoints(looksOf()[0]).out); // the road bike's: every bike keeps its stem
    const { bar, out } = barPoints(file), marks = {};
    for (const name of ['grip', 'tip']) { const o = models[file].scene.getObjectByName(name); if (o) marks[name] = o.getWorldPosition(new THREE.Vector3()).toArray(); }
    const own = new THREE.Mesh(bar.geometry, barMaterial);
    own.matrixAutoUpdate = false; own.matrix.copy(eyes()).multiply(bar.matrixWorld);
    own.name = 'own bar'; own.renderOrder = 5;
    dropCockpit();
    // where the hands hold this bar, once a bar and seat: its surface takes some 25 ms to lay out
    const held = grips[`${file} ${seat}`] ||= gripOn(seat, surfaceOf(out, bar.geometry.index ? bar.geometry.index.array : out.map((_, i) => i)), marks);
    const hands = ownHands(ch, seat, bothHands(beforeEyes(held.at, clamp), out, clamp), handFrame(seat, turned(held.along))), deck = new THREE.Group();
    // the page's computer with them, on its mount; the page's own drop bar, round gloves and computer out of sight
    const computer = bars.children.filter(o => o.name === 'computer').map(o => Object.assign(o.clone(), { visible: true })), under = new THREE.Box3();
    computer.forEach(o => { o.position.y += COMPUTER_UP_M; });
    // its screen showing the ride (computer.js), in the HUD's own font
    screen ||= makeScreen(THREE, getComputedStyle(document.querySelector('#vSpeed')).fontFamily);
    computer.filter(o => o.geometry.type === 'PlaneGeometry').forEach(o => { o.material = screen.material; });
    computer.forEach(o => { o.updateMatrix(); o.geometry.computeBoundingBox(); under.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrix)); });
    deck.add(own, hands, ...computer, mount ||= makeMount(THREE, barMaterial, under));
    deck.rotation.x = BARS_TILT; deck.position.y = SEAT_RAISE_M[seat] || 0; deck.name = 'own deck';
    bars.add(deck);
    cockpit = { hands, deck };
    bars.children.forEach(o => { if (PAGE_BARS.includes(o.name)) o.visible = false; });
    shownBars = file; shownFor = ch;
  };
  const pageBars = () => {
    dropCockpit();
    bars.children.forEach(o => { if (PAGE_BARS.includes(o.name)) o.visible = true; });
  };
  // the bars lifted while the bike's own stand there (liftFor the lens of the moment): on top of the place the page
  // gives them, which it sets anew at every resize of the window
  const lift = on => {
    if (liftedY === null || bars.position.y !== liftedY) pageY = bars.position.y;
    bars.position.y = pageY + (on ? liftFor(camera.fov) : 0); liftedY = bars.position.y;
  };
  appHooks.frame.push(() => {
    if (!ready || typeof playerAvatar === 'undefined' || !playerAvatar || !playerAvatar.ch || typeof bars === 'undefined') return;
    if (!barsFailed && (looksOf(playerAvatar.ch.bikeKind)[0] !== shownBars || playerAvatar.ch !== shownFor)) {
      try { ownBars(); } catch (e) { barsFailed = true; pageBars(); console.error('riders: the bike\'s bars could not be put before the eyes, the page\'s stay', e); }
    }
    lift(!!shownBars && !barsFailed);
    if (cockpit && screen && !screenFailed) { // the computer's numbers, the HUD's own
      const text = id => document.querySelector(id).textContent;
      // a hook that throws stops the frame for good (js/loop.js): a screen that cannot be drawn stays as it is, said once
      try { screen.draw(text('#vSpeed'), secondLine({ mode: Sensors.mode(), power: text('#vPower'), hr: Sensors.reading('hr') != null ? text('#vHR') : null, cad: Sensors.crank() != null ? text('#vCad') : null, seconds: raceT })); }
      catch (e) { screenFailed = true; console.error('riders: the computer\'s screen could not be drawn, it stays as it is', e); }
    }
  });
  return { on: () => !!ready, pictures: () => pictures, pictured: () => pictured, bars: () => shownBars, deck: () => (cockpit ? cockpit.deck : null), screen: () => (screen ? screen.shown() : '') };
}
