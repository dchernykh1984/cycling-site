// The kids' maps' dragons and other animals on high (issue #618, FR-DSK-040, T040): animated models from the creatures pack
// (scripts/virtual_ride/creatures_pack.py) in place of the web's figures. The web moves each figure as it always has --
// its loops, its sleep, its walks, its eggs; the model rides inside it, sized to it, its animation chosen by what it
// does. The volcano's leader breathes the web's own fire, moved to its model's mouth. Without the pack, the web's own.

// what plays for each part a dragon has: a model, its clip, a stretch of it played to and fro, how fast, and whether
// its own travel is taken out (the European's flight flies off, the figure already flies)
export const PARTS = {
  // the volcano's leader a giant (the maintainer, 2026-12-14): twice as large as its figure, and its fire with it
  leader: [{ file: 'flint-maw.glb', clip: 'Take 001', range: [4.3, 8.3], pingpong: true, speed: 2.6, head: 'Head', size: 2 }],
  flyer: [{ file: 'flying-dragon.glb', clip: 'Take 001' }, { file: 'european-dragon.glb', clip: 'Fly', inPlace: true }],
  // sitting, a lying figure's length made it a giant: smaller than its figure (size)
  sleeper: [{ file: 'european-dragon.glb', clip: 'Idle Sit', speed: 0.6, size: 0.6 }],
  baby: [{ file: 'baby-dragon.glb', clip: 'Take 001' }],
};
// The kids' maps' other animals that have a model in the pack (as Poly Pizza gives them): each kind its own part --
// Quaternius's (CC0) with a walk or a hop of their own, played as the web moves the figure; where a kind has several,
// they take turns. The rest keep the web's figures.
export const ANIMALS = {
  frog: [{ file: 'frog.glb', clip: 'FrogArmature|Frog_Jump' }],
  horse: [{ file: 'horse.glb', clip: 'Walk' }, { file: 'white-horse.glb', clip: 'Walk' }],
  zebra: [{ file: 'zebra.glb', clip: 'Armature|Walk' }],
  // Models that stand still in their files (Poly by Google's, CC BY 3.0; the maintainer, 2026-12-13: the web's figures
  // of balls and cones read as far too plain): the web moves the figure, the model rides in it and is given a little
  // life here -- it rocks and bobs as it walks (sway, bob: of a radian, of its height), a flier's wings beat (flap:
  // how far, radians, and how fast, radians a second). turn: what brings its file's front round to the figure's;
  // skew: the same for a flier, done inside the model before its wings are cut, so they are cut across its body and
  // beat along its line -- turned outside, a bird lying along its file's x was cut along its length and beat its head
  // and tail (review, 2026-12-19); tint: the colour its light parts are painted (a bear of one colour made a polar
  // bear).
  elephant: [{ file: 'elephant.glb', turn: Math.PI, sway: 0.03, bob: 0.012 }],
  giraffe: [{ file: 'giraffe.glb', sway: 0.025, bob: 0.01 }],
  camel: [{ file: 'camel.glb', sway: 0.035, bob: 0.015 }],
  penguin: [{ file: 'penguin.glb', sway: 0.16, bob: 0.02 }],
  panda: [{ file: 'panda.glb', sway: 0.05, bob: 0.02 }],
  bear: [{ file: 'bear.glb', sway: 0.05, bob: 0.02 }],
  polarbear: [{ file: 'bear-plain.glb', turn: -Math.PI / 2, tint: 0xf3f5f7, sway: 0.05, bob: 0.02 }],
  kangaroo: [{ file: 'kangaroo.glb' }],
  hedgehog: [{ file: 'hedgehog.glb', sway: 0.06, bob: 0.03 }],
  ladybug: [{ file: 'ladybug.glb', turn: Math.PI, sway: 0.05, bob: 0.02 }],
  butterfly: [{ file: 'butterfly.glb', flap: [0.55, 13] }, { file: 'butterfly-orange.glb', flap: [0.8, 15] }],
  // a bee's wings are pieces of their own, cut whole (pieces): the faces past a thin middle took its legs, feelers and
  // the sides of its body too, all beating with its wings (the maintainer and their son, 2026-12-19: "jerky", "grass
  // sticking out of its chin")
  // the bee lies 27 degrees askew in its file: it flew a little sideways, its wings beating off its body's line
  bee: [{ file: 'bee.glb', skew: -0.477, flap: [0.5, 70], pieces: true }, { file: 'bumblebee.glb', flap: [0.45, 70], pieces: true }],
  cat: [{ file: 'cat.glb', sway: 0.04, bob: 0.02 }, { file: 'kitten.glb', sway: 0.04, bob: 0.02 }],
  bunny: [{ file: 'rabbit.glb', turn: Math.PI }],
  mouse: [{ file: 'mouse.glb', sway: 0.05, bob: 0.03 }],
  snail: [{ file: 'snail.glb' }],
  duck: [{ file: 'duck.glb', sway: 0.05 }, { file: 'mallard.glb', sway: 0.05 }],
  crab: [{ file: 'crab.glb', sway: 0.07, bob: 0.03 }],
  // its head at its file's +x: turned a quarter the other way it flew backwards; its feathers are pieces of their own,
  // each beating whole with its side (pieces: 'feathers')
  parrot: [{ file: 'parrot-flying.glb', skew: -Math.PI / 2, flap: [0.4, 10], pieces: 'feathers' }],
  // an eagle flying in its own clip (Google Data Arts Team's); a gull for the small birds and over a pond; a gummy bear
  eagle: [{ file: 'eagle.glb', clip: 'eagle_flyA' }],
  bird: [{ file: 'seagull.glb', flap: [0.35, 9] }],
  swallow: [{ file: 'seagull.glb', flap: [0.35, 11] }],
  gummybear: [{ file: 'gummybear.glb', sway: 0.06, bob: 0.03 }],
};
Object.assign(PARTS, ANIMALS);
// which part a web animal plays: by its kind and what it does; null for one that keeps the web's figure
export function partOf(kind, move, leader) {
  if (kind === 'babydragon') return 'baby';
  if (ANIMALS[kind]) return kind;
  if (kind !== 'dragon') return null;
  return leader ? 'leader' : move === 'sleep' ? 'sleeper' : 'flyer';
}
const BABY_HOP = 0.08, FAR_EVERY = 4, LOOK_EVERY = 30; // a walking baby's bob, of its size; far ones posed every few frames
// a model posed every frame while it is across at least this share of its distance: some seven pixels of a screen
// 1080 high at the ride's 72-degree lens -- smaller, its movement is not seen to stutter
const NEAR_ANGLE = 0.01;

// How often a model is posed (size: how far it is across, metres): every frame while it looks big enough to be seen to
// move (NEAR_ANGLE), else every FAR_EVERY frames, its time made up then. Posed so only within 250 m whatever its size,
// a dragon of 13-20 m flapped at a quarter of the frames from 250 m on, and the volcano's giants and their leader --
// 52 to 366 m across, 0.7 to 1.7 km off -- always (the maintainer, 2026-12-19: it evened out as they came nearer)
export const posedEvery = (distance, size) => (size >= NEAR_ANGLE * distance ? 1 : FAR_EVERY);

// The time a model is posed with this frame, or null while it waits: a frame's at every frame, FAR_EVERY frames' at
// each FAR_EVERY-th -- its time made up, a far bird's wings beating at their own pace, not a quarter of it (review).
// Wings beating faster (pace: radians a second) than half a turn between two such poses are posed every frame: a bee's,
// at 70, seemed to beat backwards at a third of their pace (review)
export function posing(frame, distance, size, dt, pace = 0) {
  const every = pace * dt * FAR_EVERY > Math.PI ? 1 : posedEvery(distance, size);
  return frame % every ? null : dt * every;
}

// How far a model is across at its figure's scale of 1, metres: its figure's largest measure (size: the figure's box's
// size), times its part's own size -- the volcano's leader is twice its figure, the sleeper 0.6 of it
export const acrossOf = (size, spec) => Math.max(size.x, size.y, size.z) * (spec.size || 1);
const WING_SAMPLES = 16; // moments of a clip looked at for the wing tip that beats the most

// The pieces of a mesh: its faces joined at their corners, each piece its faces' numbers. pos: the faces' corners in a
// row, nine numbers a face; near: how close two corners lie to be one.
function piecesOf(pos, near) {
  const n = pos.length / 9, root = Array.from({ length: n }, (_, i) => i), first = new Map();
  const find = i => { while (root[i] !== i) i = root[i] = root[root[i]]; return i; };
  for (let f = 0; f < n; f++) for (let k = 0; k < 9; k += 3) {
    const key = Math.round(pos[f * 9 + k] / near) + ',' + Math.round(pos[f * 9 + k + 1] / near) + ',' + Math.round(pos[f * 9 + k + 2] / near);
    const was = first.get(key);
    if (was == null) first.set(key, f); else root[find(f)] = find(was);
  }
  const pieces = new Map();
  for (let f = 0; f < n; f++) { const r = find(f); if (!pieces.has(r)) pieces.set(r, []); pieces.get(r).push(f); }
  return [...pieces.values()];
}

// A bee's wings: the pieces of a mesh -- faces joined at their corners -- that lie wholly to one side of its body,
// above the model's middle and out to its side; its legs hang below, its head's and feelers' pieces cross its middle
// line, its eyes stop short of its sides (review); a model with a fore and a hind wing a side, the hind one short of the
// side, would beat its forewings alone -- neither bee has one. pos: the faces' corners in a row, nine numbers a face, in the
// model's own axes; from, to: the model's least and greatest x; middle: its middle height. Gives each side's faces by
// their numbers.
export function wingPieces(pos, from, to, middle) {
  const wide = to - from, body = wide * 0.035, out = { left: [], right: [] };
  for (const faces of piecesOf(pos, wide * 1e-6)) {
    let x0 = Infinity, x1 = -Infinity, y = 0;
    for (const f of faces) for (let k = 0; k < 9; k += 3) { const x = pos[f * 9 + k]; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y += pos[f * 9 + k + 1]; }
    if (y / (faces.length * 3) <= middle) continue;
    if (x0 > body && x1 >= to - 0.1 * wide) out.right.push(...faces);
    else if (x1 < -body && x0 <= from + 0.1 * wide) out.left.push(...faces);
  }
  return out;
}

// A still model in its figure's frame: turned inside by its part's skew, outside by its turn (PARTS); gives the
// outer group, the one its wings are cut in.
export function placed(THREE, model, spec) {
  const turned = new THREE.Group();
  model.rotation.y = spec.skew || 0;
  turned.rotation.y = spec.turn || 0;
  turned.add(model);
  return turned;
}

// A bird's body: the largest piece of all its meshes -- its sides, and its wings' line a quarter of its height over its
// middle. The parrot's body is coated in small feathers past its thin middle, which stay on it now: cut by the thin
// middle alone, those under the line (its flanks) and those within its sides (its back, on one side alone) beat,
// sliding over it (review). poses: each mesh's corners as featherPieces' pos; near: how close two corners lie to be
// one. Gives { left, right, line }.
export function birdBody(poses, near) {
  let most = [], at = null;
  for (const pos of poses) for (const faces of piecesOf(pos, near)) if (faces.length > most.length) { most = faces; at = pos; }
  const lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
  for (const f of most) for (let k = 0; k < 9; k += 3) for (const a of [0, 1]) { lo[a] = Math.min(lo[a], at[f * 9 + k + a]); hi[a] = Math.max(hi[a], at[f * 9 + k + a]); }
  return { left: lo[0], right: hi[0], line: (lo[1] + hi[1]) / 2 + (hi[1] - lo[1]) / 4 };
}

// A still model stood in its figure's box (a Box3): turned as its part says (placed), as large as the figure times its
// part's size, its feet on the figure's floor, its middle over the figure's. Gives its outer group, its turned group
// and its size before the scale; null for a figure of no size (a model of no size is only kept from a division by nought).
export function fitted(THREE, model, spec, figure) {
  const turned = placed(THREE, model, spec), wrap = new THREE.Group();
  wrap.add(turned); wrap.updateMatrixWorld(true);
  const own = new THREE.Box3().setFromObject(turned, true), size = own.getSize(new THREE.Vector3()), had = figure.getSize(new THREE.Vector3());
  const scale = (spec.size || 1) * Math.max(had.x, had.y, had.z) / Math.max(size.x, size.y, size.z, 1e-6);
  if (!(scale > 0 && Number.isFinite(scale))) return null;
  const mid = own.getCenter(new THREE.Vector3());
  turned.position.set(-mid.x, -own.min.y, -mid.z);
  wrap.scale.setScalar(scale);
  wrap.position.set((figure.min.x + figure.max.x) / 2, figure.min.y, (figure.min.z + figure.max.z) / 2);
  return { wrap, turned, size };
}

// A bird's wings of feathers, each a piece of its own: every piece whose middle lies beyond its body's side and over
// its wings' line (birdBody), with that side, whole -- cut by faces, the body's sides beat and a feather crossing the
// middle tore in two. pos, from, to: as wingPieces'; body: birdBody's. Gives each side's faces by their numbers.
export function featherPieces(pos, from, to, body) {
  const out = { left: [], right: [] };
  for (const faces of piecesOf(pos, (to - from) * 1e-6)) {
    let x = 0, y = 0;
    for (const f of faces) for (let k = 0; k < 9; k += 3) { x += pos[f * 9 + k]; y += pos[f * 9 + k + 1]; }
    x /= faces.length * 3; y /= faces.length * 3;
    if (!(y > body.line)) continue;
    if (x > body.right) out.right.push(...faces); else if (x < body.left) out.left.push(...faces);
  }
  return out;
}

// Where a whole wing beats on: its inner end, at the height and depth of its own corners there -- a wing raised in its
// file had the middle of its box well over its root, and its root slid in and out of the body at every beat (review).
// pos: the wing's corners, three numbers each; right: whether it is the right one, its inner end at its least x.
export function wingRoot(pos, right) {
  let x0 = Infinity, x1 = -Infinity;
  for (let i = 0; i < pos.length; i += 3) { x0 = Math.min(x0, pos[i]); x1 = Math.max(x1, pos[i]); }
  // the middle of the corners there, each counted once however many faces share it
  const inner = right ? x0 : x1, near = 0.05 * (x1 - x0), lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
  for (let i = 0; i < pos.length; i += 3) {
    if (Math.abs(pos[i] - inner) > near) continue;
    for (const k of [0, 1]) { lo[k] = Math.min(lo[k], pos[i + 1 + k]); hi[k] = Math.max(hi[k], pos[i + 1 + k]); }
  }
  return [inner, (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2];
}

// what a position attribute holds as plain numbers, three a corner: read through the attribute, whatever its array is
const corners = at => { const out = new Float32Array(at.count * 3); for (let i = 0; i < at.count; i++) { out[i * 3] = at.getX(i); out[i * 3 + 1] = at.getY(i); out[i * 3 + 2] = at.getZ(i); } return out; };
// the files whose wings were looked for as pieces and not found, said once each
const warned = new Set();

// A flier's wings: what of the model lies to each side of its body, each on a hinge along the body's line; where
// its wings are pieces of their own (pieces), those pieces alone, each side on a hinge at its wing's root
export function winged(THREE, turned, wide, pieces, file = '') {
  const left = new THREE.Group(), right = new THREE.Group(), body = wide * 0.035, meshes = [];
  turned.updateMatrixWorld(true);
  const back = new THREE.Matrix4().copy(turned.matrixWorld).invert();
  turned.traverse(o => { if (o.isMesh) meshes.push(o); });
  // its points where the model stands turned, each face a part of its own
  const shapes = meshes.map(mesh => (mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry.clone()).applyMatrix4(new THREE.Matrix4().multiplyMatrices(back, mesh.matrixWorld)));
  const all = new THREE.Box3();
  shapes.forEach(s => { s.computeBoundingBox(); all.union(s.boundingBox); });
  const poses = pieces ? shapes.map(s => corners(s.attributes.position)) : [];
  // a bird's feathers beat beyond its body, the largest piece of any of its meshes
  const bird = pieces === 'feathers' ? birdBody(poses, (all.max.x - all.min.x) * 1e-6) : null;
  const found = pieces ? poses.map(pos => (pieces === 'feathers' ? featherPieces(pos, all.min.x, all.max.x, bird)
    : wingPieces(pos, all.min.x, all.max.x, (all.min.y + all.max.y) / 2))) : null;
  // a side without a wing piece: cut as any flier's, said in the console -- its legs beat again
  const whole = found && found.some(c => c.left.length) && found.some(c => c.right.length);
  if (found && !whole && !warned.has(file)) { warned.add(file); console.warn(`${file}: a flier whose wings are pieces has none on a side, cut as any flier's`); }
  meshes.forEach((mesh, j) => {
    const shape = shapes[j], at = shape.attributes.position, sides = [[], [], []];
    if (whole) {
      const side = new Map([...found[j].left.map(f => [f, 0]), ...found[j].right.map(f => [f, 2])]);
      for (let f = 0; f < at.count / 3; f++) sides[side.get(f) ?? 1].push(f * 3);
    } else for (let f = 0; f < at.count; f += 3) {
      const x = (at.getX(f) + at.getX(f + 1) + at.getX(f + 2)) / 3;
      sides[x < -body ? 0 : x > body ? 2 : 1].push(f);
    }
    const part = faces => {
      const cut = new THREE.BufferGeometry();
      for (const [name, attr] of Object.entries(shape.attributes)) {
        const size = attr.itemSize, out = new Float32Array(faces.length * 3 * size);
        faces.forEach((f, i) => { for (let k = 0; k < 3 * size; k++) out[i * 3 * size + k] = attr.array[f * size + k]; });
        cut.setAttribute(name, new THREE.BufferAttribute(out, size, attr.normalized));
      }
      const made = new THREE.Mesh(cut, mesh.material); made.castShadow = made.receiveShadow = true;
      return made;
    };
    if (sides[0].length) left.add(part(sides[0]));
    if (sides[2].length) right.add(part(sides[2]));
    const middle = part(sides[1]);
    mesh.parent.remove(mesh); turned.add(middle);
  });
  // a whole wing beats on its root (wingRoot) -- on the body's line, it swung round the body; a bird's feathers on
  // the body's line, as a bird's wing does
  if (whole && pieces === true) [left, right].forEach((g, i) => {
    const [x, y, z] = wingRoot(Float32Array.from(g.children.flatMap(m => Array.from(corners(m.geometry.attributes.position)))), i === 1);
    g.children.forEach(m => m.geometry.translate(-x, -y, -z));
    g.position.set(x, y, z);
  });
  turned.add(left, right);
  return [left, right];
}

export function startDragons() {
  const THREE = window.THREE;
  if (quality() !== 'high') return;
  // the loader and the skeletons' copier fetched with the first model, on high alone, where the models are drawn
  let clone = null, addons = null;
  const loader = () => (addons ||= Promise.all([
    import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/SkeletonUtils.js'),
  ]).then(([gltf, skeletons]) => { clone = skeletons.clone; return new gltf.GLTFLoader(); }));
  const loaded = new Map(), hidden = new THREE.MeshBasicMaterial({ visible: false });
  const load = file => {
    if (!loaded.has(file)) {
      const url = window.desktop.asset('creatures', file);
      // one the kept pack lacks is not remembered as missing: a newer pack fetched during this ride has it for the next
      if (!url) return Promise.resolve(null);
      // a file that fails leaves the web's figure, and says why
      loaded.set(file, loader().then(l => l.loadAsync(url)).then(lit).catch(e => { console.warn(`creatures: ${file}:`, e); return null; }));
    }
    return loaded.get(file);
  };
  // the scene's own lighting on them, as the page's creatures have it, and the page's colours read as they are
  const lit = gltf => {
    gltf.scene.updateMatrixWorld(true); // its bones where its file stands them: its bounds measured on them
    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      const m = o.material, keep = t => { if (t) t.colorSpace = THREE.NoColorSpace; return t || null; };
      o.material = new THREE.MeshPhongMaterial({
        map: keep(m.map), normalMap: keep(m.normalMap), emissiveMap: keep(m.emissiveMap), emissive: m.emissiveMap ? 0xffffff : 0x000000,
        color: m.color, side: m.side, shininess: 18, specular: new THREE.Color(0x222222), vertexColors: m.vertexColors, // a model painted point by point
        flatShading: !o.geometry.attributes.normal, // one whose file gives no normals is lit by its faces, as its loader had it
        // a see-through part stays one: the baby's eyes' glass, made opaque, hid its eyes
        transparent: m.transparent, opacity: m.opacity, depthWrite: m.depthWrite, alphaTest: m.alphaTest,
      });
      o.castShadow = o.receiveShadow = true;
      // left out of a view, and of the shadows', it is not in: by a sphere twice its pose's in the file, since a moving
      // skin leaves those bounds -- drawn everywhere, the volcano's fell to 43 frames a second
      if (o.isSkinnedMesh) { o.computeBoundingSphere(); o.boundingSphere.radius *= 2; }
    });
    return gltf;
  };
  let built = null, riding = [], frame = 0, dressed = new WeakSet(), turns = {}, asked = false;
  appHooks.frame.push(dt => {
    if (built !== world) { built = world; riding = []; dressed = new WeakSet(); turns = {}; asked = false; }
    // the world's animals as they come: the web makes them through its first moments, a hatchling when its egg opens
    if (world && world.fair && frame % LOOK_EVERY === 0) dress(world);
    frame++;
    for (const r of riding) {
      if (!r.g.visible || !r.g.parent) continue;
      const t = posing(frame, r.g.position.distanceTo(camera.position), r.across * r.g.scale.x, dt, r.wings ? r.spec.flap[1] : 0);
      if (t === null) continue;
      if (r.still) { alive(r, t); continue; }
      if (r.baby) { // a baby walking bobs as it goes; standing, it looks round as its clip has it
        const moved = r.last ? Math.hypot(r.g.position.x - r.last.x, r.g.position.z - r.last.z) : 0;
        r.walk += moved; r.model.position.y = r.y0 + (moved > 1e-4 ? Math.abs(Math.sin(r.walk * 6)) * BABY_HOP * r.size : 0);
        r.last ||= {}; r.last.x = r.g.position.x; r.last.z = r.g.position.z;
      }
      r.mixer.update(t);
    }
  });

  // every dragon and animal of the world that has a model, and every baby its eggs hatch, each with its part's model
  // once it has loaded: those not yet dressed
  function dress(w) {
    const animals = w.fair.animals.map(a => ({ g: a.g, part: partOf(a.kind, a.move, a.leader), a }));
    const eggs = w.fair.eggs && w.fair.eggs.kind === 'babydragon' ? w.fair.eggs.babies.map(g => ({ g, part: 'baby', a: null })) : [];
    const cast = [...animals, ...eggs].filter(one => one.part && one.g && !dressed.has(one.g));
    if (!cast.length) return;
    // asked for on every ride here, as the surfaces' is: a computer without the pack, or with an older one, gets the
    // manifest's for the next ride; without one, this ride keeps the web's figures
    if (!asked) { asked = true; window.desktop.fetchPacks(['creatures']); }
    if (!window.desktop.asset('creatures', PARTS.baby[0].file)) return;
    for (const one of cast) {
      dressed.add(one.g);
      const choices = PARTS[one.part], spec = choices[(turns[one.part] = (turns[one.part] ?? -1) + 1) % choices.length]; // a part of several models: each of its animals the next one
      load(spec.file).then(gltf => { if (gltf && built === w) (gltf.animations.length ? wear : stand)(one, spec, gltf); });
    }
  }

  function wear({ g, a }, spec, gltf) {
    const figure = box(g), model = clone(gltf.scene), wrap = new THREE.Group();
    wrap.add(model); model.updateMatrixWorld(true);
    const own = new THREE.Box3().setFromObject(model), size = own.getSize(new THREE.Vector3());
    const scale = (spec.size || 1) * (figure.max.z - figure.min.z) / Math.max(size.z, 1e-6); // as long as the web's figure, head to tail
    if (!(scale > 0 && Number.isFinite(scale))) return; // a model or a figure without a length: the web's figure stays
    wrap.scale.setScalar(scale);
    const mid = own.getCenter(new THREE.Vector3());
    model.position.set(-mid.x, -own.min.y, -mid.z); // its middle over the figure's, its feet on the figure's
    wrap.position.set((figure.min.x + figure.max.x) / 2, figure.min.y, (figure.min.z + figure.max.z) / 2);
    g.traverse(o => { if (o.isMesh && !o.userData.dragonModel && !inFire(o, a)) o.material = hidden; });
    model.traverse(o => { o.userData.dragonModel = true; });
    g.add(wrap); g.updateMatrixWorld(true);
    // its mouth found as it stands bound, before any clip moves its bones
    if (a && a.fire && spec.head) breathe(a, model, spec, g);
    const mixer = new THREE.AnimationMixer(model), clip = clipOf(gltf, spec), action = mixer.clipAction(clip);
    if (spec.pingpong) action.setLoop(THREE.LoopPingPong, Infinity);
    action.timeScale = spec.speed || 1; action.play();
    if (a) a.wing = wingTip(model, mixer, clip); // its wings' beat heard as its clip beats them (sounds.js), not the figure's
    mixer.setTime(((a ? a.ph : 0) * 7.3) % clip.duration); // each its own moment: a flock flapped as one
    riding.push({ g, mixer, model, baby: !a || a.kind === 'babydragon', y0: model.position.y, walk: 0, last: null, size: size.y, across: acrossOf(figure.getSize(new THREE.Vector3()), spec) });
  }

  // A model that stands still in its file, in the web's figure: turned to face the figure's way, as large as the
  // figure's largest measure, its feet on the figure's. A flier's wings are cut from it to beat; one of a single
  // colour is painted.
  function stand({ g, a }, spec, gltf) {
    const model = gltf.scene.clone(true), figure = box(g), fit = fitted(THREE, model, spec, figure);
    if (!fit) return;
    const { wrap, turned, size } = fit;
    if (spec.tint != null) model.traverse(o => {
      // its light parts alone: a bear's eyes and nose stay dark
      if (!o.isMesh) return;
      const c = o.material.color;
      if (c.r + c.g + c.b > 0.3) { o.material = o.material.clone(); o.material.color.set(spec.tint); }
    });
    const wings = spec.flap ? winged(THREE, turned, size.x, spec.pieces, spec.file) : null;
    g.traverse(o => { if (o.isMesh && !o.userData.dragonModel) o.material = hidden; });
    wrap.traverse(o => { o.userData.dragonModel = true; });
    g.add(wrap); g.updateMatrixWorld(true);
    riding.push({ g, still: true, model: turned, wings, spec, y0: turned.position.y, tall: size.y, long: Math.max(size.z, size.x), walk: 0, beat: (a ? a.ph : 0) * 7.3, last: null, across: acrossOf(figure.getSize(new THREE.Vector3()), spec) });
    // its wings' beat heard as they beat (sounds.js): the right one's turn, up as it opens (alive), the left's its mirror
    if (a && wings) a.wing = () => wings[1].rotation.z;
  }
  // The tip of a model's wing as its clip beats it, for its beat to be heard as it is drawn (sounds.js wingUp): of its
  // nodes named a wing -- a tail's fins apart -- the one that rises and falls the most through the clip, sampled before
  // it plays; how high it stands in the model's own frame, whatever way the model flies. null for one without wings
  function wingTip(model, mixer, clip) {
    const nodes = [], v = new THREE.Vector3();
    model.traverse(o => { if (/wing/i.test(o.name) && !/tail/i.test(o.name)) nodes.push(o); });
    if (!nodes.length) return null;
    const lo = nodes.map(() => Infinity), hi = nodes.map(() => -Infinity);
    for (let k = 0; k < WING_SAMPLES; k++) {
      mixer.setTime(k * clip.duration / WING_SAMPLES); model.updateMatrixWorld(true);
      nodes.forEach((o, i) => { const y = model.worldToLocal(o.getWorldPosition(v)).y; lo[i] = Math.min(lo[i], y); hi[i] = Math.max(hi[i], y); });
    }
    let best = 0;
    nodes.forEach((_, i) => { if (hi[i] - lo[i] > hi[best] - lo[best]) best = i; });
    const tip = nodes[best];
    return () => model.worldToLocal(tip.getWorldPosition(v)).y;
  }
  // A still model's life this frame: its wings' beat; its walk's rock and bob, by the way its figure has gone
  function alive(r, dt) {
    const moved = r.last ? Math.hypot(r.g.position.x - r.last.x, r.g.position.z - r.last.z) : 0, scale = r.g.scale.x || 1;
    r.last ||= {}; r.last.x = r.g.position.x; r.last.z = r.g.position.z;
    if (r.wings) {
      r.beat += dt * r.spec.flap[1];
      const open = Math.sin(r.beat) * r.spec.flap[0];
      r.wings[0].rotation.z = -open; r.wings[1].rotation.z = open;
      return;
    }
    if (!r.spec.sway && !r.spec.bob) return;
    // a step every 0.6 of its length gone; standing, it settles upright
    r.walk += moved / scale;
    const going = moved > 1e-4 ? 1 : 0, step = r.walk / (r.long * 0.6) * Math.PI;
    r.model.rotation.z = Math.sin(step) * (r.spec.sway || 0) * going;
    r.model.position.y = r.y0 + Math.abs(Math.sin(step)) * (r.spec.bob || 0) * r.tall * going;
  }

  // the clip a part plays: its stretch to and fro, or its travel taken out
  function clipOf(gltf, spec) {
    let clip = gltf.animations.find(c => c.name === spec.clip) || gltf.animations[0];
    if (spec.range) clip = THREE.AnimationUtils.subclip(clip, `${clip.name}-${spec.range}`, Math.round(spec.range[0] * 30), Math.round(spec.range[1] * 30), 30);
    if (spec.inPlace) {
      const roots = new Set(); gltf.scene.traverse(o => { if (o.isBone && !(o.parent && o.parent.isBone)) roots.add(o.name); });
      clip = clip.clone(); clip.tracks = clip.tracks.filter(t => !(t.name.endsWith('.position') && roots.has(t.name.slice(0, -'.position'.length))));
    }
    return clip;
  }

  // the web's figure's bounds in its own frame: its meshes as they stand, the fire and the Zs left out
  function box(g) {
    const keep = { p: g.position.clone(), q: g.quaternion.clone(), s: g.scale.clone() };
    g.position.set(0, 0, 0); g.quaternion.identity(); g.scale.set(1, 1, 1); g.updateMatrixWorld(true);
    const b = new THREE.Box3();
    g.traverse(o => { if (o.isMesh && !o.isSprite && o.name !== 'fire' && !(o.parent && o.parent.name === 'fire')) b.expandByObject(o); });
    g.position.copy(keep.p); g.quaternion.copy(keep.q); g.scale.copy(keep.s); g.updateMatrixWorld(true);
    return b;
  }
  const inFire = (o, a) => { for (let p = o; p; p = p.parent) if (p.name === 'fire' || (a && p === a.fire)) return true; return false; };
}

// the leader's fire out of its model's mouth: the foremost point of what its head bone carries, the flame along the
// head's way and as long as the web's times the model's own size over its figure's (its tick scales the fire; a
// group between keeps the rest of the model's scale off it)
export function breathe(a, model, { head: headName, size = 1 }, g) {
  const THREE = window.THREE;
  // a bone whose name begins so: Flint Maw's file has an empty node named Head beside its bone Head_06
  let head = null; model.traverse(o => { if (!head && o.isBone && o.name.startsWith(headName)) head = o; });
  if (!head) return;
  model.updateMatrixWorld(true);
  const mouth = foremost(model, head) || head.getWorldPosition(new THREE.Vector3());
  const local = head.worldToLocal(mouth.clone()), hold = new THREE.Group();
  hold.position.copy(local);
  hold.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), local.clone().normalize());
  const headScale = head.getWorldScale(new THREE.Vector3()).x, figureScale = g.getWorldScale(new THREE.Vector3()).x;
  hold.scale.setScalar(figureScale * size / headScale);
  head.add(hold); hold.add(a.fire); a.fire.position.set(0, 0, 0);
  flame(a.fire);
}
// The fire as a flame (puffs.js): bright puffs streaming out of the mouth, swelling and reddening as they go, in the
// place of the web's cones and balls -- the web still says when it burns and how long it reaches (its tick grows
// and shrinks the fire's own frame, which the flame is drawn in)
const FLAME = { life: 0.55, rise: [0, 0, 12.5], wander: 1.3, size: [0.3, 1.7], young: 0xfff0a8, old: 0xff3408, dense: 0.9, fade: 0.3, flame: true };
function flame(fire) {
  const kit = window.appPuffs;
  if (!kit || fire.userData.flame) return;
  fire.children.forEach(c => { c.visible = false; });
  fire.userData.flame = kit.puffs([0, 0, 0], 40, FLAME, 9);
  fire.add(fire.userData.flame);
}
// the vertex furthest forward (+z, the model's own front) of those mostly carried by the bone, where its skin puts
// it now, in world space
function foremost(model, bone) {
  const THREE = window.THREE;
  let best = null, front = -Infinity; const v = new THREE.Vector3();
  model.traverse(o => {
    if (!o.isSkinnedMesh) return;
    const at = o.skeleton.bones.indexOf(bone), p = o.geometry.attributes.position, si = o.geometry.attributes.skinIndex, sw = o.geometry.attributes.skinWeight;
    if (at < 0 || !si) return;
    for (let i = 0; i < p.count; i++) {
      let w = 0; for (let k = 0; k < 4; k++) if (si.getComponent(i, k) === at) w += sw.getComponent(i, k);
      if (w < 0.5) continue;
      v.fromBufferAttribute(p, i); o.applyBoneTransform(i, v); v.applyMatrix4(o.matrixWorld);
      const z = model.worldToLocal(v.clone()).z;
      if (z > front) { front = z; best = v.clone(); }
    }
  });
  return best;
}
