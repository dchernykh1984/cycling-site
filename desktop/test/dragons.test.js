import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { ANIMALS, PARTS, acrossOf, birdBody, breathe, featherPieces, fitted, partOf, placed, posedEvery, posing, startDragons, wingPieces, wingRoot, winged } from '../page/dragons.js';

test('a dragon plays the leader, the sleeper or a flyer by what it does, a hatchling the baby, any other animal its own figure', () => {
  assert.equal(partOf('dragon', 'fly', true), 'leader');
  assert.equal(partOf('dragon', 'sleep', false), 'sleeper');
  assert.equal(partOf('dragon', 'fly', false), 'flyer');
  assert.equal(partOf('babydragon', 'walk', false), 'baby');
  assert.equal(partOf('babydragon', 'stand', false), 'baby');
  assert.equal(partOf('ringbear', 'swim', false), null);
});

test('an animal the pack has a model of plays it whatever it does, its kind\'s models taking turns; the others keep the web\'s figures', () => {
  for (const kind of Object.keys(ANIMALS)) {
    assert.equal(partOf(kind, 'walk', false), kind);
    assert.equal(partOf(kind, 'sleep', false), kind);
    assert.deepEqual(PARTS[kind], ANIMALS[kind]);
  }
  assert.equal(ANIMALS.horse.length, 2); // a brown one and a white one
  assert.equal(ANIMALS.cat.length, 2); // a cat and a kitten
  // a flier's wings beat, a walker rocks: none of them needs a clip of its own
  assert.ok(ANIMALS.butterfly.every(m => m.flap) && ANIMALS.penguin[0].sway > 0 && !ANIMALS.penguin[0].clip);
  assert.equal(ANIMALS.eagle[0].clip, 'eagle_flyA'); // an eagle's wings beat in its own clip
  for (const kind of ['elf', 'ringbear']) assert.equal(partOf(kind, 'walk', false), null);
});

test('the volcano\'s leader is a giant, twice as large as its figure and its fire with it; a sleeper smaller than its own', () => {
  // (the maintainer, 2026-12-14) wear() sizes a model by its part's size over its figure's length
  assert.equal(PARTS.leader[0].size, 2);
  assert.ok(PARTS.sleeper[0].size < 1);
  for (const part of ['flyer', 'baby']) assert.ok(PARTS[part].every(spec => !spec.size), part);
  // and breathe() its fire, out of the model's mouth: as long as the web's figure's times the part's size, whatever
  // the model's own scale -- a figure the web made 9 times its size, a model 3 times its file's to fill it
  globalThis.window = { THREE };
  for (const size of [1, 2]) {
    const figure = new THREE.Group(), wrap = new THREE.Group(), model = new THREE.Group(), head = new THREE.Bone(), a = { fire: new THREE.Group() };
    figure.scale.setScalar(9); wrap.scale.setScalar(3 * size);
    head.name = 'Head_06'; head.position.set(0, 1, 2);
    figure.add(wrap); wrap.add(model); model.add(head);
    breathe(a, model, { ...PARTS.leader[0], size }, figure);
    assert.equal(a.fire.parent.parent, head);
    assert.ok(Math.abs(a.fire.getWorldScale(new THREE.Vector3()).x - 9 * size) < 1e-9, `${size}`);
  }
  delete globalThis.window;
});

test('every part plays a model the creatures pack ships', () => {
  const sources = JSON.parse(readFileSync(new URL('../packs/sources.json', import.meta.url), 'utf8'));
  const models = new Set(sources.packs.creatures.files.map(f => f.name));
  for (const [part, choices] of Object.entries(PARTS)) for (const spec of choices) assert.ok(models.has(spec.file), `${part}: ${spec.file}`);
});

test('the creatures pack is asked for on every ride with dragons, kept or not, so an older one is replaced', () => {
  for (const keeps of [false, true]) {
    const asked = [];
    // the page's globals dragons.js reads, as the app's page has them; a kept pack's leader file left out, so nothing loads
    globalThis.quality = () => 'high';
    globalThis.appHooks = { frame: [] };
    globalThis.window = {
      THREE: { MeshBasicMaterial: class {} },
      desktop: { asset: (pack, file) => (keeps && file === PARTS.baby[0].file ? `app://trainer/packs/${pack}/${file}` : null), fetchPacks: ids => asked.push(ids) },
    };
    startDragons();
    globalThis.world = { fair: { animals: [{ g: {}, kind: 'dragon', move: 'fly', leader: true }] } };
    for (const hook of appHooks.frame) hook(0.016);
    assert.deepEqual(asked, [['creatures']], keeps ? 'kept' : 'none kept');
  }
});

// A bee as its model is built (Poly's bumblebee, 2026-12-19): a body across the middle, six legs hanging on its sides,
// feelers from its head across its middle line, and a flat wing above it on each side -- each a piece of its own
const quad = (x0, x1, y, z0 = -1, z1 = 1) => [[x0, y, z0, x1, y, z0, x1, y, z1], [x0, y, z0, x1, y, z1, x0, y, z1]];
const BEE = {
  // its top and bottom joined by a side's triangle, and a flank face above its middle wholly on its right and out to
  // its side, joined to its top at a corner: alone, it would be a wing
  body: [...quad(-1, 1, 1), ...quad(-1, 1, -1), [-1, 1, -1, -1, -1, -1, -1, -1, 1], [1, 1, -1, 4.5, 1.2, -1, 4.5, 1.2, 0.5]],
  // the third out to the model's side below its middle: the middle alone keeps it still (review)
  legs: [[2, -1.5, 0, 3, -2, 0, 2.5, -3, 0], [-2, -1.5, 0, -3, -2, 0, -2.5, -3, 0], [3, -1.5, 0, 4.8, -2, 0, 4, -3, 0]],
  feelers: [[-0.1, 0.8, 2, 2, 0.9, 2, 2, 0.7, 2.5]],
  wings: [...quad(1.5, 5, 1.6), ...quad(-5, -1.5, 1.6)],
};

test("a bee's wings are cut whole, its legs and feelers and body left on it (the maintainer and their son, 2026-12-19)", () => {
  const faces = [...BEE.body, ...BEE.legs, ...BEE.feelers, ...BEE.wings], pos = new Float32Array(faces.flat());
  const wing = faces.length - BEE.wings.length; // the wings' first face's number
  const { left, right } = wingPieces(pos, -5, 5, 0);
  const byNumber = list => [...list].sort((a, b) => a - b);
  assert.deepEqual(byNumber(right), [wing, wing + 1]);
  assert.deepEqual(byNumber(left), [wing + 2, wing + 3]);
});

test("a bee's legs beat no more with its wings: no piece below the middle nor across the body's line is a wing", () => {
  // the legs wholly to the sides, the feelers above the middle: neither is cut
  const pos = new Float32Array([...BEE.legs, ...BEE.feelers].flat());
  assert.deepEqual(wingPieces(pos, -5, 5, 0), { left: [], right: [] });
  assert.ok(ANIMALS.bee.every(m => m.pieces && m.flap)); // both bees' wings cut whole; the other fliers as before
  assert.ok(['butterfly', 'bird', 'swallow'].every(k => ANIMALS[k].every(m => !m.pieces)));
  assert.equal(ANIMALS.parrot[0].pieces, 'feathers'); // a bird's feathers, cut whole by their middles
});

test("a piece of a bee wholly to one side above its middle that stops short of its side -- an eye -- is no wing (review)", () => {
  const eye = [[1, 1.5, 0, 2, 1.5, 0, 1.5, 2, 0]], pos = new Float32Array([...eye, ...BEE.wings].flat());
  const { left, right } = wingPieces(pos, -5, 5, 0);
  const byNumber = list => [...list].sort((a, b) => a - b);
  assert.deepEqual([byNumber(left), byNumber(right)], [[3, 4], [1, 2]]); // the wings alone, the eye left on the head
});

test("a wing raised in its file beats on its root, at its inner end's height -- not its box's middle (review)", () => {
  // the right wing from its root at (1.5, 1.6) up and out to (5, 4.6): its box's middle 1.5 too high
  const wing = new Float32Array([1.5, 1.6, -1, 5, 4.6, -1, 5, 4.6, 1, 1.5, 1.6, -1, 5, 4.6, 1, 1.5, 1.6, 1]);
  const [x, y, z] = wingRoot(wing, true);
  assert.deepEqual([x, y, z].map(v => Math.round(v * 100) / 100), [1.5, 1.6, 0]);
  const mirrored = wing.map((v, i) => (i % 3 === 0 ? -v : v));
  assert.equal(wingRoot(mirrored, false)[0], -1.5);
});

// a model as the app stands one, each mesh its faces in a row
function meshes(...each) {
  const turned = new THREE.Group();
  for (const faces of each) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(faces.flat()), 3));
    turned.add(new THREE.Mesh(geometry, new THREE.MeshBasicMaterial()));
  }
  return turned;
}
// the bee standing in a model as the app stands one, its faces in one mesh
const beeModel = parts => meshes(parts.flat());
const facesOf = g => g.children.reduce((n, m) => n + m.geometry.attributes.position.count / 3, 0);

test("a bee's wings beat on their roots, the rest of it in its body: the cut as the app makes it (review)", () => {
  const turned = beeModel([BEE.body, BEE.legs, BEE.feelers, BEE.wings]);
  const [left, right] = winged(THREE, turned, 10, true, 'bee.glb');
  assert.deepEqual([facesOf(left), facesOf(right)], [2, 2]);
  const kept = turned.children.filter(o => o !== left && o !== right);
  assert.equal(kept.reduce((n, m) => n + m.geometry.attributes.position.count / 3, 0), BEE.body.length + BEE.legs.length + BEE.feelers.length);
  const near = v => v.toArray().map(c => Math.round(c * 1000) / 1000); // a float32 corner's 1.6 is 1.6000000238
  assert.deepEqual(near(left.position), [-1.5, 1.6, 0]);
  assert.deepEqual(near(right.position), [1.5, 1.6, 0]);
  // the wing drawn where it was: its corners moved by its root, the group put back on it
  const tip = new THREE.Vector3().fromBufferAttribute(right.children[0].geometry.attributes.position, 1).add(right.position);
  assert.deepEqual(near(tip), [5, 1.6, -1]);
});

test('a bee with a wing piece on one side alone is cut as any flier, said once for its file (review)', t => {
  const said = t.mock.method(console, 'warn', () => {});
  for (let k = 0; k < 2; k++) {
    const turned = beeModel([BEE.body, BEE.legs, BEE.feelers, BEE.wings.slice(0, 2)]);
    const [left, right] = winged(THREE, turned, 10, true, 'one-winged.glb');
    // the old cut: faces past a thin middle, its legs among them, on the body's line
    assert.ok(facesOf(left) > 0 && facesOf(right) > 2);
    assert.deepEqual([left.position.toArray(), right.position.toArray()], [[0, 0, 0], [0, 0, 0]]);
  }
  assert.equal(said.mock.callCount(), 1);
});

// A bird of feathers, as the parrot's model is built: a body along its line, its largest piece, x and y from -1 to 1;
// wing feathers above it, each a piece of its own, out to each side -- the innermost crossing into the body's thin
// middle; and small feathers of its coat past the thin middle: one low on its flank, one high on its back
const FEATHERS = {
  body: [[-1, -1, -3, 1, -1, -3, 1, 1, 3], [-1, -1, -3, 1, 1, 3, -1, 1, 3], [-1, 1, 3, 1, 1, 3, 0, 1, -3], [-1, -1, -3, 0, 1, -3, -1, 1, 3]],
  // its first face alone in the body's middle (its own middle at x 0.17), joined to the second at a corner
  right: [[-0.3, 0.8, 0, 0.5, 0.8, 0, 0.3, 0.9, 1], [0.5, 0.8, 0, 6, 1.2, 0, 6, 1.2, 1]],
  left: [[-0.2, 0.8, 0, -3, 1, 0, -3, 1, 1], [-3, 1, 0, -6, 1.2, 0, -6, 1.2, 1]],
  flank: [[2, -0.8, 0, 3, -0.8, 0, 2.5, -0.6, 1], [3, -0.8, 0, 2.5, -0.6, 1, 3.2, -0.7, 1]],
  // its middle at x 0.78, y 0.88: past the thin middle and over the line, within the body's side
  back: [[0.5, 0.8, -1, 0.9, 0.8, -1, 0.7, 1, -2], [0.9, 0.8, -1, 0.7, 1, -2, 0.95, 0.9, -2]],
};

test("a bird's feathers beat whole with their side, its body and its coat's feathers left on it (review, 2026-12-19)", () => {
  const pos = new Float32Array([...FEATHERS.body, ...FEATHERS.right, ...FEATHERS.left, ...FEATHERS.flank, ...FEATHERS.back].flat());
  const body = birdBody([pos], 12e-6);
  assert.deepEqual(body, { left: -1, right: 1, line: 0.5 }); // its sides; a quarter of its height over its middle
  const { left, right } = featherPieces(pos, -6, 6, body);
  // each feather whole by its middle, the face in the body's thin middle with its own; the body's faces stay, the
  // flank's feather under the line and the back's within the body's side
  assert.deepEqual([[...left].sort((a, b) => a - b), [...right].sort((a, b) => a - b)], [[6, 7], [4, 5]]);
});

test("a flier lying askew in its file is turned inside its model, its wings cut across its body (review, 2026-12-19)", () => {
  // the parrot's head at its file's +x: turned inside a quarter the other way it faces the figure's +z, as the web's
  // parrot does; outside, a quarter the first way, it flew backwards with its head and tail cut as wings
  const parrot = ANIMALS.parrot[0], model = new THREE.Group(), turned = placed(THREE, model, parrot);
  turned.updateMatrixWorld(true);
  const round = v => v.toArray().map(c => Math.round(c * 1e6) / 1e6);
  // in the frame its wings are cut in (the outer group's own): its head ahead, its wings across
  assert.deepEqual(round(new THREE.Vector3(1, 0, 0).applyMatrix4(model.matrix)), [0, 0, 1]);
  assert.deepEqual(round(new THREE.Vector3(0, 0, 1).applyMatrix4(model.matrix)), [-1, 0, 0]);
  assert.equal(turned.rotation.y, 0);
  // the bee's wing roots lie 27.3 degrees off its file's x: turned inside, across its body; the bumblebee straight
  const bee = ANIMALS.bee.find(m => m.file === 'bee.glb'), across = new THREE.Vector3(0.0615, 0, -0.0318).applyEuler(new THREE.Euler(0, bee.skew, 0));
  assert.ok(Math.abs(across.z) < 0.001 && across.x > 0, across.toArray().join());
  assert.equal(ANIMALS.bee.find(m => m.file === 'bumblebee.glb').skew, undefined);
});

test("a bird with wing feathers on one side alone is cut as any flier, said once for its file (review)", t => {
  const said = t.mock.method(console, 'warn', () => {});
  for (let k = 0; k < 2; k++) {
    const turned = meshes([...FEATHERS.body, ...FEATHERS.flank, ...FEATHERS.right]);
    const [left, right] = winged(THREE, turned, 12, 'feathers', 'one-sided-bird.glb');
    // the old cut by faces past a thin middle: a body's face on the left; the feather's outer face and the flank's two
    assert.deepEqual([facesOf(left), facesOf(right)], [1, 3]);
    assert.deepEqual([left.position.toArray(), right.position.toArray()], [[0, 0, 0], [0, 0, 0]]);
  }
  assert.equal(said.mock.callCount(), 1);
});

test("a flier stands in its figure as the app stands it: the parrot's head ahead of it, its wings across (review)", () => {
  // the parrot's file: its head at +x, its tail at -x, its wings out along z -- stood in a figure 2 long along z
  const parrot = meshes([[10, 0, 0, -10, 0, 0, 0, 1, 0], [0, 0, -8, 0, 0, 8, 0, 1, 0]]);
  const figure = new THREE.Box3(new THREE.Vector3(4, 0, -1), new THREE.Vector3(6, 2, 1));
  const { wrap } = fitted(THREE, parrot, ANIMALS.parrot[0], figure);
  wrap.updateMatrixWorld(true);
  const at = (x, y, z) => new THREE.Vector3(x, y, z).applyMatrix4(parrot.children[0].matrixWorld).toArray().map(c => Math.round(c * 1e6) / 1e6);
  // the head at the figure's front (+z, as the web's figures face), over its middle; a wing's tip out to its side
  assert.deepEqual(at(10, 0, 0), [5, 0, 1]);
  assert.deepEqual(at(-10, 0, 0), [5, 0, -1]);
  assert.deepEqual(at(0, 0, 8), [4.2, 0, 0]);
});

test("a flier askew in its file is as large as its figure, measured on its own corners (review)", () => {
  // a flat diamond 10 long and 2 wide, turned as the bee is: its meshes' turned boxes are larger than it is
  const model = meshes([[-5, 0, 0, 0, 0, 1, 5, 0, 0], [-5, 0, 0, 5, 0, 0, 0, 0, -1], [-5, 0, 0, 0, 0.5, 0, 5, 0, 0]]);
  const figure = new THREE.Box3(new THREE.Vector3(-1, 0, -1), new THREE.Vector3(1, 2, 1));
  const { wrap } = fitted(THREE, model, ANIMALS.bee.find(m => m.file === 'bee.glb'), figure);
  wrap.updateMatrixWorld(true);
  const size = new THREE.Box3().setFromObject(wrap, true).getSize(new THREE.Vector3());
  assert.ok(Math.abs(Math.max(size.x, size.y, size.z) - 2) < 1e-6, size.toArray().join());
});

test("a bird's feathers beat on its body's line: the cut as the app makes it, its body in a mesh of its own, its groups not moved to a root", t => {
  const said = t.mock.method(console, 'warn', () => {});
  // its body and a flank's feather in one mesh, its wing feathers in another, as the parrot's materials part them: the
  // wings' line is its body's, not the largest feather's of their own mesh
  const turned = meshes([...FEATHERS.body, ...FEATHERS.flank, ...FEATHERS.back], [...FEATHERS.right, ...FEATHERS.left]);
  const [left, right] = winged(THREE, turned, 12, 'feathers', 'parrot.glb');
  assert.deepEqual([facesOf(left), facesOf(right)], [2, 2]);
  assert.deepEqual([left.position.toArray(), right.position.toArray()], [[0, 0, 0], [0, 0, 0]]);
  assert.equal(said.mock.callCount(), 0);
});

test('a model is posed every frame while it is big enough on the screen to be seen to move, else every fourth', () => {
  // a dragon's figure is some 9.2 m across at scale 1: an ordinary one at 1.4 to 2.2, 13 to 20 m
  assert.equal(posedEvery(600, 9.2 * 2.2), 1); // 600 m off: it evened out only within 250 m (the maintainer)
  assert.equal(posedEvery(2500, 9.2 * 1.4), 4); // at the far end of its drawing: some four pixels, its time made up
  assert.equal(posedEvery(1500, 9.2 * 7), 1); // a volcano's giant from the road
  assert.equal(posedEvery(1700, 9.2 * 16 * 2), 1); // their leader, its model twice its figure
  assert.equal(posedEvery(300, 1.2), 4); // a bird 300 m off: too small to be seen stutter
  assert.equal(posedEvery(50, 1.2), 1);
});

test('a model posed every fourth frame is posed with four frames\' time, and waits between', () => {
  const dt = 1 / 60;
  assert.equal(posing(5, 600, 20, dt), dt); // near enough: every frame, a frame's time
  assert.equal(posing(5, 2500, 13, dt), null); // far: it waits...
  assert.equal(posing(8, 2500, 13, dt), 4 * dt); // ...and is posed with the four frames' time, its pace kept
  const bee = PARTS.bee[0].flap[1], butterfly = PARTS.butterfly[0].flap[1];
  assert.equal(posing(5, 100, 0.7, dt, bee), dt); // a bee far off: every frame, its wings not seen beating backwards
  assert.equal(posing(5, 100, 0.7, dt, butterfly), null); // a butterfly's slower wings: every fourth frame will do
});

test('a model is as large as its figure\'s largest measure times its part\'s own size', () => {
  const figure = { x: 7.86, y: 4.59, z: 9.24 }; // the web's dragon figure at scale 1
  assert.equal(acrossOf(figure, {}), 9.24);
  assert.equal(acrossOf(figure, { size: 2 }), 18.48); // the volcano's leader: its model twice its figure
  assert.ok(Math.abs(acrossOf(figure, { size: 0.6 }) - 5.544) < 1e-9); // the sleeper
});
