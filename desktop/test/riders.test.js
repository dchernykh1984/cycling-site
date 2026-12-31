import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { GRIPS, armWay, handFrame, handPieces, unit } from '../page/hands.js';
import { BACK_M, BARS, BARS_NEAR, BARS_TILT, BAR_R, BIKES, COMPUTER_UP_M, BIKE_PARTS, JERSEY_M, LIMB_TURN, NUMBER, OWN_SEAT, RIGHT, SADDLE, acrossBack, beforeEyes, bothHands, clampOf, crankAt, figureFile, gripOn, looksOf, makeMount, paints, rightApart, surfaceOf, turnOf, turned } from '../page/riders.js';

// a model's own list of what it holds: the JSON at the head of its file
const holds = file => {
  const data = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)), long = data.readUInt32LE(12);
  return JSON.parse(data.subarray(20, 20 + long).toString('utf8'));
};

test('the models the app carries hold what the code asks of them by name: the parts that turn, the bones, the kit\'s materials, a turn of the cranks', () => {
  const dressed = Object.keys(paints({ a: 1, bike: 2, skin: 3, helmet: 4, shoe: 5 }));
  // every kind of bike, and a figure of each sex for the seat it asks
  const bikes = new Set(Object.values(BIKES).map(([file]) => file)), seats = new Set(Object.values(BIKES).map(([, seat]) => seat));
  for (const file of bikes) {
    const bike = holds(file), names = new Set(bike.nodes.map(n => n.name));
    for (const part of [BIKE_PARTS.crank, ...BIKE_PARTS.pedals, ...BIKE_PARTS.wheels, BIKE_PARTS.seat]) assert.ok(names.has(part), `${file}'s ${part}`);
    for (const m of bike.materials) assert.ok(dressed.includes(m.name), `${file}'s material ${m.name} has a colour`);
  }
  for (const file of [...seats].flatMap(seat => [figureFile(false, seat), figureFile(true, seat)])) {
    const rider = holds(file);
    assert.ok(rider.nodes.some(n => n.name === NUMBER), `${file}: its sheet for a race's number`);
    assert.equal(rider.animations.length, 1, `${file}: its one turn of the cranks`);
    assert.equal(rider.skins.length, 1);
    for (const m of rider.materials) assert.ok(dressed.includes(m.name), `${file}'s material ${m.name} has a colour`);
    // the kit's pictures have their places on the figure
    for (const part of ['jersey', 'sleeve', 'thigh', 'shin']) assert.ok(rider.materials.some(m => m.name === part), `${file}'s ${part}`);
    // its saddle goes up the seat's tube -- up, and back a little -- by what its legs ask, no more than a hand and a half
    const lift = rider.nodes.find(n => n.name === SADDLE);
    assert.ok(lift && lift.translation, `${file}: how far its saddle goes up`);
    assert.ok(lift.translation[1] > 0.02 && lift.translation[1] < 0.16 && lift.translation[2] < 0 && Math.abs(lift.translation[0]) < 1e-6, `${file}: ${lift.translation}`);
  }
});

// a model's points and their places in a picture, for the parts of one material: [[x, y, z, u, v], ...]
const points = (file, material) => {
  const data = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)), long = data.readUInt32LE(12), gltf = JSON.parse(data.subarray(20, 20 + long).toString('utf8'));
  const bin = data.subarray(20 + long + 8), which = gltf.materials.findIndex(m => m.name === material), out = [];
  const read = (index, width) => {
    const a = gltf.accessors[index], view = gltf.bufferViews[a.bufferView], step = view.byteStride || width * 4, from = (view.byteOffset || 0) + (a.byteOffset || 0);
    return Array.from({ length: a.count }, (_, i) => Array.from({ length: width }, (__, k) => bin.readFloatLE(from + i * step + k * 4)));
  };
  for (const mesh of gltf.meshes) for (const p of mesh.primitives) if (p.material === which) { const at = read(p.attributes.POSITION, 3), uv = read(p.attributes.TEXCOORD_0, 2); at.forEach((xyz, i) => out.push([...xyz, ...uv[i]])); }
  return out;
};

test('round a limb the models\' pictures begin at its front, which the code turns to the back as the page has it; a jersey\'s begins at the chest', () => {
  assert.equal(LIMB_TURN, 0.5);
  const seam = u => Math.abs(u - Math.round(u)) < 0.04, mean = list => list.reduce((sum, v) => sum + v, 0) / list.length;
  for (const file of ['rider_m', 'rider_f']) {
    for (const part of ['thigh', 'shin', 'sleeve', 'jersey']) {
      // the model stands facing +z as it was dressed: the points on the picture's seam lie in front of the part's middle
      for (const side of [-1, 1]) {
        const own = points(file, part).filter(p => p[0] * side > 0), on = own.filter(p => seam(p[3]));
        assert.ok(on.length > 3, `${file} ${part}: its seam has points`);
        assert.ok(mean(on.map(p => p[2])) > mean(own.map(p => p[2])), `${file} ${part} ${side}: the seam at the front`);
      }
    }
  }
});

test('the page\'s turn of the cranks is the figure\'s: a share of one turn, the same a whole turn on and for a turn back', () => {
  assert.equal(turnOf(0), 0);
  assert.ok(Math.abs(turnOf(Math.PI) - 0.5) < 1e-12);
  assert.ok(Math.abs(turnOf(Math.PI * 5) - 0.5) < 1e-9);
  assert.ok(Math.abs(turnOf(-Math.PI / 2) - 0.75) < 1e-12);
  // the model's cranks stand with the right pedal forward: at the page's 0, the right foot at the top, a quarter back
  assert.equal(crankAt(Math.PI / 2), 0);
  assert.equal(crankAt(0), -Math.PI / 2);
});

test('a rider\'s colours dress the model as they dress the page\'s figure', () => {
  const plain = paints({ a: 0xff6600, bike: 0x111111, skin: 0xe0b090, helmet: 0xffffff, shoe: 0xeeeeee });
  assert.equal(plain.jersey, 'jerseyTex'); // the page's own picture, whatever the kit
  assert.equal(plain.sleeve, 0xff6600); // a plain sleeve in the jersey's colour
  assert.equal(plain.forearm, 0xe0b090); // short sleeves: the forearm bare
  assert.equal(plain.shin, 0xe0b090); // no socks: the shin bare
  assert.equal(plain.thigh, 0x16191d); // plain shorts
  assert.equal(plain.frame, 0x111111);
  assert.equal(plain.glove, 0x1c1f23); // dark until the rider chooses a colour (#803)
  const kit = paints({ a: 0x0000ff, sleeve: 0x00ff00, sleeveTex: true, longSleeve: true, sock: 0xffffff, legBand: 0xff0000, bib: 0x222222, skin: 0xe0b090, rim: 0x333333, hairC: 0x101010, glove: 0xa8d03c });
  assert.equal(kit.sleeve, 'sleeveTex');
  assert.equal(kit.forearm, 0x00ff00); // a long sleeve down to the glove
  assert.equal(kit.shin, 'shinTex');
  assert.equal(kit.thigh, 'legTex');
  assert.equal(kit.rim, 0x333333); // the rims in the kit's colour, the spokes and cranks metal
  assert.equal(kit.metal, 0xb9bec4);
  assert.equal(kit.hair, 0x101010);
  assert.equal(kit.glove, 0xa8d03c);
  // a right leg and a right sleeve apart are the left ones' like, but the leg of a kit with a word on that one alone
  for (const worn of [plain, kit]) assert.deepEqual([worn[RIGHT.sleeve], worn[RIGHT.thigh]], [worn.sleeve, worn.thigh]);
  const word = paints({ a: 1, bib: 0x222222, rightLegWord: 'Almaty' });
  assert.deepEqual([word.thigh, word[RIGHT.thigh]], [0x222222, 'legTex']);
});

// every figure's file, and the mesh of it in one material, as the file has it
const FIGURES = [...new Set(Object.values(BIKES).flatMap(([, seat]) => [figureFile(false, seat), figureFile(true, seat)]))];
const partOf = async (file, name) => { let part = null; (await load(file)).scene.traverse(o => { if (o.isMesh && o.material.name === name) part = o.geometry; }); return part; };

test('a right leg and a right sleeve are cut off a figure whole, and nothing in the place of the leg\'s word or the arm\'s flag is left behind or drawn wide over the saddle (Almaty\'s team, 2027-01-01)', async () => {
  // where they are drawn, in points of the 128 x 128 picture (js/riders.js legTex, sleeveTex): from, to across, from, to down
  for (const file of FIGURES) for (const [name, [x0, x1, y0, y1]] of [['thigh', [86, 106, 30, 90]], ['sleeve', [74, 118, 42, 68]]]) {
    const { attributes: { position, uv }, index } = await partOf(file, name), [rest, right] = rightApart(index.array, i => position.getX(i));
    assert.equal(rest.length + right.length, index.count, `${file} ${name}: every triangle in one of the two`);
    assert.ok(right.every(i => position.getX(i) < 0), `${file} ${name}: the right one's all on its side`);
    const shows = corners => {
      const u = corners.map(i => (uv.getX(i) + LIMB_TURN) * 128), v = corners.map(i => uv.getY(i) * 128), wide = Math.max(...u) - Math.min(...u);
      return Math.max(...v) > y0 && Math.min(...v) < y1 && [-128, 0, 128].some(turn => Math.max(...u) + turn > x0 && Math.min(...u) + turn < x1) ? [wide] : [];
    };
    const triangles = list => list.flatMap((_, k) => (k % 3 ? [] : [list.slice(k, k + 3)])), drawn = triangles(right).flatMap(shows);
    assert.ok(drawn.length > 20 && Math.max(...drawn) < 32, `${file} ${name}: ${drawn.length} triangles show it, the widest ${Math.max(...drawn).toFixed()} points`);
    // the rest of that side's: the strip between the legs, seen over the saddle, plain in the left one's picture
    assert.ok(triangles(rest).every(t => t.reduce((sum, i) => sum + position.getX(i), 0) / 3 > -0.06), `${file} ${name}: no triangle of the right one left behind`);
  }
});

test('a back laid true has its picture by the metres across it, its spine kept, its sides as the file has them, and folds nowhere under what is drawn (Almaty\'s team, 2027-01-01)', async () => {
  const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} for ${b}`);
  for (const turn of [-1, 0, 1]) { // a point past the picture's seam keeps its turn round the body
    near(acrossBack(0.5 + turn, 0), 0.5 + turn);
    near(acrossBack(0.47 + turn, 0.045), 0.5 - 0.045 / JERSEY_M + turn); // squeezed toward the spine in the file
    near(acrossBack(0.53 + turn, -BACK_M[0]), 0.5 + BACK_M[0] / JERSEY_M + turn);
    near(acrossBack(0.38 + turn, BACK_M[1]), 0.38 + turn);
  }
  for (const file of FIGURES) {
    const { attributes: { position, normal, uv }, index } = await partOf(file, 'jersey');
    const now = i => (normal.getZ(i) < 0 ? acrossBack(uv.getX(i), position.getX(i)) : uv.getX(i)), down = i => uv.getY(i) * 256;
    let folded = 0;
    for (let k = 0; k < index.count; k += 3) {
      const [a, b, c] = [0, 1, 2].map(j => index.getX(k + j)), area = u => (u(b) - u(a)) * (down(c) - down(a)) - (u(c) - u(a)) * (down(b) - down(a));
      if (Math.max(down(a), down(b), down(c)) > 16 && area(now) * area(i => uv.getX(i)) < 0) folded++; // the collar's own row is plain
    }
    assert.equal(folded, 0, `${file}: triangles folded over`);
  }
});

test('a rider rides the bike of the kind chosen, seated for it; one whose kind is not said, the road bike in its drops', () => {
  assert.deepEqual(looksOf('tt'), ['bike_tt', 'aero', 0]);
  assert.deepEqual(looksOf('mtb').slice(0, 2), ['bike_mtb', 'flat-mtb']);
  assert.deepEqual(looksOf(), ['bike', 'drops-high', 0]);
  // a fat tyre stands taller, its bike lifted by as much (bikes.test.js measures by how much), a road bike's by none
  assert.ok(looksOf('fs')[2] >= looksOf('mtb')[2] && looksOf('mtb')[2] > looksOf('gravel')[2]);
  assert.deepEqual(looksOf('a kind to come'), looksOf('road'));
  assert.equal(figureFile(true, 'drops'), 'rider_f');
  assert.equal(figureFile(false, 'flat'), 'rider_m_flat');
  // each of the page's kinds of bike has its own (data/riders.js BIKE_TYPES)
  const page = readFileSync(new URL('../../trainer/static/trainer/virtual-ride/data/riders.js', import.meta.url), 'utf8');
  const kinds = [...page.slice(page.indexOf('const BIKE_TYPES = {')).split('};')[0].matchAll(/^\s+(\w+): \{ name:/gm)].map(m => m[1]);
  assert.ok(kinds.length >= 7);
  for (const kind of kinds) assert.ok(BIKES[kind], kind);
  // a time trial's bike carries where its pads and tips are, a flat bar's where its grip is: the riders were seated by them
  assert.ok(holds('bike_tt').nodes.some(n => n.name === 'pad') && holds('bike_tt').nodes.some(n => n.name === 'tip'));
  assert.ok(holds('bike_mtb').nodes.some(n => n.name === 'grip'));
});

// a bike's bars as its file has them, in the bike's frame: their points, and the places it marks for the hands
const barsOf = (file, name = BARS_NEAR) => {
  const data = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)), long = data.readUInt32LE(12), gltf = JSON.parse(data.subarray(20, 20 + long).toString('utf8'));
  const bin = data.subarray(20 + long + 8), node = gltf.nodes.find(n => n.name === name), points = [];
  assert.ok(node && !node.rotation && !node.scale, `${file}: its bars stand in the bike's frame`);
  // one mesh of one part, as riders.js takes it (bar.geometry): a bar of two materials loads as a group, and a bike
  // rebuilt so fails here, not in a ride
  assert.ok(node.mesh != null && !(node.children || []).length && gltf.meshes[node.mesh].primitives.length === 1, `${file}: its bars are one part`);
  const shift = node.translation || [0, 0, 0], index = [];
  for (const p of gltf.meshes[node.mesh].primitives) {
    const a = gltf.accessors[p.attributes.POSITION], view = gltf.bufferViews[a.bufferView], step = view.byteStride || 12, from = (view.byteOffset || 0) + (a.byteOffset || 0);
    const corners = gltf.accessors[p.indices], its = gltf.bufferViews[corners.bufferView], at = (its.byteOffset || 0) + (corners.byteOffset || 0), wide = corners.componentType === 5125;
    for (let i = 0; i < corners.count; i++) index.push(points.length + (wide ? bin.readUInt32LE(at + i * 4) : bin.readUInt16LE(at + i * 2)));
    for (let i = 0; i < a.count; i++) points.push([0, 1, 2].map(k => bin.readFloatLE(from + i * step + k * 4) + shift[k]));
  }
  const marks = Object.fromEntries(gltf.nodes.filter(n => ['grip', 'tip'].includes(n.name)).map(n => [n.name, n.translation]));
  const triangles = gltf.meshes[node.mesh].primitives.reduce((n, p) => n + gltf.accessors[p.indices].count / 3, 0);
  return { points, index, marks, triangles };
};
// where first person's right hand holds a bike's bar, as the app sets it (riders.js gripOn): its middle and way there
const heldOn = (file, seat) => { const { points, index, marks } = barsOf(file); return gripOn(seat, surfaceOf(points, index), marks); };

test('a figure is seated on its own bars: two kinds of bike share one only where their bars are the same, its hands gloves closed round them on its hands\' bones (the maintainer, 2026-12-15)', () => {
  const bySeat = {};
  for (const [file, seat] of Object.values(BIKES)) (bySeat[seat] ||= new Set()).add(file);
  for (const [seat, files] of Object.entries(bySeat)) {
    const [first, ...others] = [...files].map(file => barsOf(file, BARS).points);
    // the flat bars stand up to 3 cm apart: a figure seated on one held the air over the others' grips
    for (const other of others) assert.deepEqual(other, first, `${seat}: one figure for bars that differ`);
  }
  // the figure's own open hands are gone: a glove closed round the bar (hands.js, as before the eyes) rides on each hand
  for (const seat of Object.keys(bySeat)) for (const female of [false, true]) {
    const file = figureFile(female, seat), { nodes } = holds(file);
    for (const side of ['R', 'L']) {
      const glove = nodes.findIndex(n => n.name === `glove${side}`), on = nodes.find(n => (n.children || []).includes(glove));
      assert.ok(glove >= 0 && on && on.name.startsWith(`hand.${side}`), `${file}: its glove ${side} on ${on && on.name}`);
    }
  }
});

test('each figure was seated on its bike\'s bars as they are now: a bar changed after it, or a figure seated on another bike, holds the air (review, 2026-12-15)', () => {
  const seated = JSON.parse(readFileSync(new URL('../page/models/figures.json', import.meta.url), 'utf8'));
  for (const [kind, [bikeFile, seat]] of Object.entries(BIKES)) for (const female of [false, true]) {
    const file = figureFile(female, seat), note = seated[file], { points } = barsOf(bikeFile, BARS);
    assert.ok(note && Object.values(BIKES).some(([bike, its]) => bike === note.bike && its === seat), `${file}: the bike it was seated on`);
    for (const k of [0, 1, 2]) {
      const along = points.map(p => p[k]);
      assert.ok(Math.abs(Math.min(...along) - note.bars[0][k]) < 0.002 && Math.abs(Math.max(...along) - note.bars[1][k]) < 0.002, `${file} on ${bikeFile} (${kind}): these are not the bars it was seated on -- rebuild it (build_rider.py)`);
    }
  }
});

test('each figure\'s fist closed where the app\'s rule holds its bar: a rule changed without its figures rebuilt leaves them holding the bar another way than the eyes do (review, 2026-12-15)', () => {
  const seated = JSON.parse(readFileSync(new URL('../page/models/figures.json', import.meta.url), 'utf8'));
  for (const [kind, [bikeFile, seat]] of Object.entries(BIKES)) {
    const { points, index, marks } = barsOf(bikeFile, BARS), { at } = gripOn(OWN_SEAT[seat] || seat, surfaceOf(points, index), marks, true);
    for (const female of [false, true]) {
      const file = figureFile(female, seat), off = Math.hypot(...at.map((v, k) => v - seated[file].hold[k]));
      assert.ok(off < 0.005, `${file} on ${bikeFile} (${kind}): its fist ${(100 * off).toFixed(1)} cm from where the rule holds the bar -- rebuild it (build_rider.py)`);
    }
  }
});

// a model as the app loads it. The app's addons import three.js from where app:// serves it; under node, from the
// vendored copy these tests use
const three = new URL('../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js', import.meta.url).href;
registerHooks({ resolve: (specifier, context, next) => next(specifier.endsWith('/vendor/three/0.187.0/three.module.min.js') ? three : specifier, context) });
const { GLTFLoader } = await import('../page/vendor/three-addons/0.187.0/loaders/GLTFLoader.js');
const load = file => new Promise((done, fail) => { const b = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)); new GLTFLoader().parse(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), '', done, fail); });

test('either glove of every figure closes round its own bike\'s bar as the app loads them: the bar runs through the fist (the maintainer, 2026-12-15)', async () => {
  const mean = list => list.reduce((sum, p) => sum.add(p), new THREE.Vector3()).divideScalar(list.length);
  let seed = 618;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (const [bikeFile, seat] of Object.values(BIKES)) {
    const bike = await load(bikeFile), bar = bike.scene.getObjectByName(BARS), at = bar.geometry.attributes.position, index = bar.geometry.index, surface = [];
    bike.scene.updateMatrixWorld(true);
    // the bar's surface, a point every 2 mm or so: a straight tube's corners are at its ends only
    for (let i = 0; i < index.count; i += 3) {
      const [a, b, c] = [0, 1, 2].map(k => new THREE.Vector3().fromBufferAttribute(at, index.getX(i + k)).applyMatrix4(bar.matrixWorld)), ab = b.sub(a), ac = c.sub(a);
      for (let k = Math.ceil(ab.clone().cross(ac).length() / 2 / 4e-6); k > 0; k--) { let u = random(), v = random(); if (u + v > 1) { u = 1 - u; v = 1 - v; } surface.push(a.clone().addScaledVector(ab, u).addScaledVector(ac, v)); }
    }
    for (const female of [false, true]) {
      const file = figureFile(female, seat), who = await load(file), mixer = new THREE.AnimationMixer(who.scene);
      mixer.clipAction(who.animations[0]).play();
      mixer.update(0); // the turn's start, as the app first draws it
      who.scene.updateMatrixWorld(true);
      for (const side of ['R', 'L']) {
        const glove = [];
        who.scene.getObjectByName(`glove${side}`).traverse(o => { if (o.isMesh) for (let i = 0; i < o.geometry.attributes.position.count; i++) glove.push(new THREE.Vector3().fromBufferAttribute(o.geometry.attributes.position, i).applyMatrix4(o.matrixWorld)); });
        // the bar by the glove: the middle of its surface there, and the way that surface runs (its widest spread)
        const near = surface.filter(p => p.distanceTo(mean(glove)) < 0.06), middle = mean(near);
        let way = new THREE.Vector3(1, 0.3, 0.2);
        for (let k = 0; k < 40; k++) way = near.reduce((sum, p) => { const d = p.clone().sub(middle); return sum.addScaledVector(d, d.dot(way)); }, new THREE.Vector3()).normalize();
        const across = new THREE.Vector3(...(Math.abs(way.y) < 0.9 ? [0, 1, 0] : [1, 0, 0])).cross(way).normalize(), round = way.clone().cross(across), sides = new Set();
        // the glove all round the bar's axis there, within a finger's reach of the bar
        for (const p of glove) {
          const off = p.clone().sub(middle), along = off.dot(way);
          off.addScaledVector(way, -along);
          if (Math.abs(along) < 0.03 && off.length() < 0.045) sides.add(Math.floor((Math.atan2(off.dot(round), off.dot(across)) + Math.PI) / (Math.PI / 4)) % 8);
        }
        assert.equal(sides.size, 8, `${file} on ${bikeFile}: its glove ${side} round the bar on ${sides.size} sides of 8`);
      }
    }
  }
});

test('a bike carries its bars twice: light for every rider near, whole for the eyes -- a drop bar thinned to 4% was all holes up close', () => {
  for (const [kind, [file]] of Object.entries(BIKES)) {
    const light = barsOf(file, BARS).triangles, whole = barsOf(file).triangles;
    assert.ok(light < 6000, `${kind}: the riders' bars ${light} triangles`);
    assert.ok(whole > light * 2, `${kind}: the eyes' bars ${whole} against ${light}`);
  }
  assert.ok(barsOf(looksOf('road')[0]).triangles > 12000); // the drop bar whole: the hoods, the levers, the tape
});

test('in first person an arm ends behind the camera\'s near plane, so at any lens no stump of an arm is in sight', () => {
  // the eyes before the bars: the page's place for them (js/render.js onResize, (0, -0.36, -0.5) from the camera),
  // the deck tipped BARS_TILT about the bars' middle (its lift moves y alone); the camera's near plane 0.15 m before it
  const clamp = clampOf(barsOf(looksOf('road')[0]).points), cos = Math.cos(BARS_TILT), sin = Math.sin(BARS_TILT);
  for (const [kind, [file, bikeSeat]] of Object.entries(BIKES)) {
    const seat = OWN_SEAT[bikeSeat] || bikeSeat;
    const held = heldOn(file, seat), right = beforeEyes(held.at, clamp), frame = handFrame(seat, turned(held.along));
    const arm = handPieces(seat, frame).filter(p => p.part === 'arm').at(-1); // the arm's last limb
    const end = [0, 1, 2].map(k => right[k] + frame.x[k] * arm.b[0] + frame.y[k] * arm.b[1] + frame.z[k] * arm.b[2]);
    const camZ = -0.5 + end[1] * sin + end[2] * cos; // the deck's tip turns y into z (its raise moves y alone)
    assert.ok(camZ > -0.15, `${kind}: the forearm ends ${(-camZ).toFixed(2)} m before the eyes`);
    // in the frame the hand is turned to on this bar (review, 2026-12-15): the wrist bent as a wrist goes, the forearm
    // toward the eyes, the right arm to the right and down out of the frame (hands.test.js holds the grips' own frames)
    const pieces = handPieces(seat, frame), pads = pieces.filter(p => p.part === 'pad'), cuff = pieces.find(p => p.cuff);
    const knuckles = [0, 1, 2].map(k => pads.reduce((sum, p) => sum + p.at[k], 0) / pads.length), forearm = pieces.find(p => p.part === 'arm');
    const hand = unit(cuff.a.map((v, k) => v - knuckles[k])), along = unit(forearm.b.map((v, k) => v - forearm.a[k]));
    const bend = Math.acos(hand.reduce((sum, v, k) => sum + v * along[k], 0)) * 180 / Math.PI, way = armWay(frame);
    assert.ok(bend < 35, `${kind}: the wrist bent ${bend.toFixed(0)} degrees`);
    assert.ok(way[2] > 0.5 && way[1] * cos - way[2] * sin < 0 && way[0] > 0, `${kind}: the forearm's way ${way}`);
  }
});

test('in first person the bars are the chosen bike\'s, clamped where the page has its bar\'s middle, held as its rider holds them, a drop bar in its drops', () => {
  // every bike keeps the road bike's stem: one clamp for them all
  const clamp = clampOf(barsOf(looksOf('road')[0]).points);
  const held = {};
  for (const [kind, [file, bikeSeat]] of Object.entries(BIKES)) {
    const { points } = barsOf(file), seat = OWN_SEAT[bikeSeat] || bikeSeat;
    clampOf(points).forEach((v, k) => assert.ok(Math.abs(v - clamp[k]) < (k ? 0.001 : 0.005), `${kind}: its clamp ${clampOf(points)}`));
    const hand = heldOn(file, seat).at;
    held[kind] = beforeEyes(hand, clamp);
    // a hand on the bar: within a hand's breadth of one of its points (a tube's points are at its ends alone)
    assert.ok(points.some(p => Math.hypot(p[0] - hand[0], p[1] - hand[1], p[2] - hand[2]) < 0.1), `${kind}: the hand ${hand} is on the bar`);
  }
  // the clamp at the bars' middle, the bike's front away from the eyes (-z), its left to the left (-x)
  assert.deepEqual(beforeEyes(clamp, clamp).map(v => Math.abs(v)), [0, 0, 0]);
  assert.deepEqual(beforeEyes([clamp[0] + 0.1, clamp[1] + 0.2, clamp[2] + 0.3], clamp).map(v => +v.toFixed(3)), [-0.1, 0.2, -0.3]);
  // a drop bar in its drops, under its top (the maintainer, 2026-12-15: the hoods looked poor); a flat bar held wider
  // than a drop bar; a time trial's hands out ahead of them all, near the middle
  for (const drops of ['road', 'gravel', 'aero']) assert.ok(held[drops][1] < -0.06, `${drops}: ${held[drops]}`);
  for (const flat of ['hybrid', 'mtb', 'fs']) assert.ok(Math.abs(held[flat][0]) > Math.abs(held.road[0]) + 0.05, flat);
  assert.ok(Object.entries(held).every(([kind, at]) => kind === 'tt' || at[2] > held.tt[2] + 0.1) && Math.abs(held.tt[0]) < 0.1, JSON.stringify(held));
  assert.deepEqual(held.gravel, held.road); // drawn over the road bike's bar
});

test('in first person the computer stands over the stem on one mount, as the maintainer\'s own: on the faceplate, up under the computer', () => {
  // (the maintainer, 2026-12-15) the page's computer, lifted with the deck's tip, stood in the air beside the stem
  const under = new THREE.Box3(new THREE.Vector3(-0.0275, 0.014 + COMPUTER_UP_M, -0.1025), new THREE.Vector3(0.0275, 0.026 + COMPUTER_UP_M, -0.0175)); // js/render.js makeBars
  const mount = makeMount(THREE, new THREE.MeshBasicMaterial(), under), box = new THREE.Box3().setFromObject(mount);
  const parts = mount.children.map(o => new THREE.Box3().setFromObject(o)), inside = under.clone().expandByScalar(-0.0015);
  assert.equal(mount.name, 'mount');
  assert.ok(Math.abs(box.min.x + box.max.x) < 1e-9 && box.max.x < 0.02, JSON.stringify(box)); // one, in the middle
  assert.ok(box.max.z < -BAR_R && box.max.z > -BAR_R - 0.01, JSON.stringify(box)); // its foot against the faceplate before the bar
  // up to the computer's underside past its middle, none of it into the computer
  assert.ok(parts.some(p => Math.abs(p.max.y - under.min.y) < 1e-9 && p.min.z < (under.min.z + under.max.z) / 2), JSON.stringify(parts));
  assert.ok(parts.every(p => !p.intersectsBox(inside)), JSON.stringify(parts));
  mount.traverse(o => o.geometry?.dispose());
});

test('in first person each hand holds its own side of the bar as far in from its end as the other: a bar\'s model stands off its stem', () => {
  // (the maintainer, 2026-12-15) the right hand, mirrored through the stem, held the air beside its drop
  const clamp = clampOf(barsOf(looksOf('road')[0]).points);
  for (const [kind, [file, bikeSeat]] of Object.entries(BIKES)) {
    const { points } = barsOf(file), seat = OWN_SEAT[bikeSeat] || bikeSeat, xs = points.map(p => beforeEyes(p, clamp)[0]);
    const [right, left] = bothHands(beforeEyes(heldOn(file, seat).at, clamp), points, clamp);
    assert.ok(right[0] > 0 && left[0] < 0, `${kind}: ${right} ${left}`);
    assert.ok(Math.abs((Math.max(...xs) - right[0]) - (left[0] - Math.min(...xs))) < 1e-9, `${kind}: ${right} ${left}`);
  }
});

test('in the drops a hand holds the tube toward its hook, along it, the bar\'s end out behind its fingers -- not the bar\'s very end (the maintainer, 2026-12-15)', () => {
  const dot = (a, b) => a.reduce((sum, v, k) => sum + v * b[k], 0);
  for (const kind of ['road', 'gravel', 'aero']) {
    const [file, bikeSeat] = looksOf(kind), seat = OWN_SEAT[bikeSeat] || bikeSeat, { points, index } = barsOf(file), surface = surfaceOf(points, index);
    const { at, along } = gripOn(seat, surface), frame = handFrame(seat, turned(along)), [y, z] = [turned(frame.y), turned(frame.z)];
    const offs = surface.map(p => { const d = p.map((v, k) => v - at[k]), on = dot(d, along); return { on, off: d.map((v, k) => v - on * along[k]) }; });
    // the tube goes on behind the hand past its little finger (3.7 cm from its middle) by 2.5 cm and more
    const behind = Math.min(...offs.filter(o => Math.hypot(...o.off) < 0.035).map(o => o.on));
    assert.ok(behind < -0.062, `${kind}: the bar ends ${(-100 * behind).toFixed(1)} cm behind the hand's middle`);
    // and the hand no further up than the hook's foot: the index finger on the drop, not on the hook rising before it
    assert.ok(behind > -0.095, `${kind}: the bar ends ${(-100 * behind).toFixed(1)} cm behind the hand's middle: up the hook`);
    // and runs through the fist: round its middle on every side but a gap, within its fingers
    const sides = new Set(offs.filter(o => Math.abs(o.on) < 0.01 && Math.hypot(...o.off) < GRIPS[seat].r + 0.006).map(o => Math.floor((Math.atan2(dot(o.off, z), dot(o.off, y)) + Math.PI) / (Math.PI / 4)) % 8));
    assert.ok(sides.size >= 6, `${kind}: the bar round the fist on ${sides.size} sides of 8`);
  }
});

test('a drop too short for its hold, or a hole in its mesh there, still has its hands on the bar (review, 2026-12-15)', () => {
  const { points, index } = barsOf(looksOf('road')[0]), surface = surfaceOf(points, index), whole = gripOn('drops', surface).at;
  // the surface where the hand holds taken away: a slab of the bar across the drop there
  const holed = surface.filter(p => Math.abs(p[2] - whole[2]) > 0.012), { at } = gripOn('drops', holed);
  assert.ok(at.every(Number.isFinite), `${at}`);
  assert.ok(holed.some(p => Math.hypot(...p.map((v, k) => v - at[k])) < 0.03), `${at}: on the bar`);
});

test('on a time trial bike the forearms lie on its pads, not under them (the maintainer, 2026-12-15)', () => {
  const clamp = clampOf(barsOf(looksOf('road')[0]).points), { points, marks } = barsOf(looksOf('tt')[0]), tip = marks.tip;
  // the pad on the tip's side: the bar's highest stretch outboard of the extension, well behind the tip
  const pad = points.filter(p => Math.sign(p[0]) === Math.sign(tip[0]) && Math.abs(p[0]) > Math.abs(tip[0]) + 0.015 && p[2] < tip[2] - 0.2 && p[2] > clamp[2] && p[1] > tip[1] - 0.05);
  const top = Math.max(...pad.map(p => p[1])), z = beforeEyes(pad.find(p => p[1] === top), clamp)[2], height = top - clamp[1];
  // that hand as built, mirrored as makeHands mirrors it, and its forearm where it passes over the pad
  const held = heldOn(looksOf('tt')[0], 'aero'), at = beforeEyes(held.at, clamp), frame = handFrame('aero', turned(held.along));
  const arm = handPieces('aero', frame).find(p => p.part === 'arm'); // the forearm
  const put = p => [0, 1, 2].map(k => at[k] + frame.x[k] * p[0] + frame.y[k] * p[1] + frame.z[k] * p[2]), a = put(arm.a), b = put(arm.b);
  const t = (z - a[2]) / (b[2] - a[2]), under = a[1] + (b[1] - a[1]) * t - (arm.r + (arm.r2 - arm.r) * t);
  assert.ok(Math.abs(under - height) < 0.012, `the forearm's underside ${under.toFixed(3)} against the pad's top ${height.toFixed(3)}`);
  // the elbow on the pad's back, the arm bent only past it: bent on the pad, the arms looked broken (the maintainer)
  const back = Math.max(...points.filter(p => Math.sign(p[0]) === Math.sign(tip[0]) && Math.abs(p[0]) > Math.abs(tip[0]) + 0.015 && p[1] > top - 0.03).map(p => beforeEyes(p, clamp)[2]));
  assert.ok(b[2] > back - 0.01, `the elbow at ${b[2].toFixed(3)}, the pad's back at ${back.toFixed(3)}`);
});

test('a bike\'s wheels go round in the bike\'s own plane, their tyres on its middle: laid over by its frame\'s lean, they ran as buckled ones (the maintainer, 2026-12-24)', async () => {
  for (const file of new Set(Object.values(BIKES).map(([bike]) => bike))) {
    const { scene } = await load(file);
    scene.updateMatrixWorld(true);
    for (const name of BIKE_PARTS.wheels) {
      const wheel = scene.getObjectByName(name), axle = wheel.getWorldPosition(new THREE.Vector3()), tyre = [];
      wheel.traverse(o => { if (o.isMesh && o.material.name === 'tyre') for (let i = 0; i < o.geometry.attributes.position.count; i++) tyre.push(new THREE.Vector3().fromBufferAttribute(o.geometry.attributes.position, i).applyMatrix4(o.matrixWorld).sub(axle)); });
      const mean = pick => tyre.reduce((sum, p) => sum + pick(p), 0) / tyre.length, x = mean(p => p.x);
      // how the tyre's points go across as they go up and along: the lean of its plane
      const leans = ['y', 'z'].map(k => mean(p => (p.x - x) * p[k]) / mean(p => p[k] * p[k])), lean = THREE.MathUtils.radToDeg(Math.hypot(...leans));
      assert.ok(lean < 0.15 && Math.abs(axle.x + x) < 0.001, `${file}: ${name} leans ${lean.toFixed(2)} degrees, its tyre ${(1000 * (axle.x + x)).toFixed(1)} mm off the middle`);
    }
  }
});

test('a rider\'s shorts are whole over the saddle, whatever the legs do: seen from behind, no slot between the buttocks and nothing seen through (the maintainer, 2026-12-24)', async () => {
  const STEP = 0.004, ACROSS = 9, UP = 26; // a place every 4 mm, 3.6 cm to either side of the middle, 10 cm up
  for (const [bikeFile, seat] of new Map(Object.values(BIKES).map(looks => [looks[1], looks])).values()) for (const female of [false, true]) {
    const file = figureFile(female, seat), bike = await load(bikeFile), who = await load(file), mixer = new THREE.AnimationMixer(who.scene), clip = who.animations[0];
    mixer.clipAction(clip).play();
    bike.scene.updateMatrixWorld(true);
    const saddle = new THREE.Box3().setFromObject(bike.scene.getObjectByName(BIKE_PARTS.seat)).max.y + who.scene.getObjectByName(SADDLE).position.y;
    for (const share of [0, 0.25, 0.5, 0.75]) {
      mixer.setTime(share * clip.duration);
      who.scene.updateMatrixWorld(true);
      const seen = Array.from({ length: UP + 1 }, () => new Array(2 * ACROSS + 1).fill(Infinity)); // how far back the skin is, there
      who.scene.traverse(o => {
        if (!o.isSkinnedMesh) return;
        o.skeleton.update();
        const { position: at } = o.geometry.attributes, { index } = o.geometry;
        const p = Array.from({ length: at.count }, (_, i) => o.applyBoneTransform(i, new THREE.Vector3().fromBufferAttribute(at, i)).applyMatrix4(o.matrixWorld)).map(v => [v.x / STEP + ACROSS, (v.y - saddle) / STEP, v.z]);
        for (let i = 0; i < index.count; i += 3) {
          const [a, b, c] = [0, 1, 2].map(k => p[index.getX(i + k)]), area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
          if (!area) continue;
          for (let row = Math.max(0, Math.ceil(Math.min(a[1], b[1], c[1]))); row <= Math.min(UP, Math.max(a[1], b[1], c[1])); row++) for (let col = Math.max(0, Math.ceil(Math.min(a[0], b[0], c[0]))); col <= Math.min(2 * ACROSS, Math.max(a[0], b[0], c[0])); col++) {
            const u = ((b[0] - col) * (c[1] - row) - (c[0] - col) * (b[1] - row)) / area, v = ((c[0] - col) * (a[1] - row) - (a[0] - col) * (c[1] - row)) / area;
            if (u >= 0 && v >= 0 && u + v <= 1) seen[row][col] = Math.min(seen[row][col], u * a[2] + v * b[2] + (1 - u - v) * c[2]);
          }
        }
      });
      // a place deeper than what stands to both sides of it lies in a slot
      const deep = Math.max(...seen.map(row => Math.max(...row.map((z, k) => z - Math.max(Math.min(...row.slice(0, k + 1)), Math.min(...row.slice(k)))))));
      assert.ok(deep < 0.01, `${file} at ${share} of a turn: a slot ${(100 * deep).toFixed(1)} cm deep over its saddle`);
    }
  }
});

// a figure as the app first draws it, on its bike: the triangles of its skin's parts as [a, b, c], each point carried by its
// bones, and where a bone begins
const posed = async (file, ...parts) => {
  const who = await load(file), mixer = new THREE.AnimationMixer(who.scene), out = [], bones = {};
  mixer.clipAction(who.animations[0]).play(); mixer.setTime(0); who.scene.updateMatrixWorld(true);
  who.scene.traverse(o => {
    if (o.isBone) bones[o.name.replace(/_\d+$/, '')] = o.getWorldPosition(new THREE.Vector3());
    if (!o.isSkinnedMesh || !parts.includes(o.material.name)) return;
    o.skeleton.update();
    const { position: at } = o.geometry.attributes, p = Array.from({ length: at.count }, (_, i) => o.applyBoneTransform(i, new THREE.Vector3().fromBufferAttribute(at, i)).applyMatrix4(o.matrixWorld));
    for (let i = 0; i < o.geometry.index.count; i += 3) out.push([0, 1, 2].map(k => p[o.geometry.index.getX(i + k)]));
  });
  return { scene: who.scene, triangles: out, bones };
};

test('a rider\'s back is rounded a little from the saddle to the neck and hollow nowhere, the small of it neither (the maintainer, 2026-12-30)', async () => {
  for (const file of FIGURES) {
    const { triangles, bones } = await posed(file, 'jersey', 'thigh', 'skin'), from = bones.thighL.clone().setX(0), up = bones.neck1.clone().setX(0).sub(from), long = up.length();
    up.normalize();
    const out = new THREE.Vector3(0, up.z, -up.y), outline = new Array(19).fill(-Infinity); // over the line from the hips to the neck, each twentieth of it
    for (const t of triangles) {
      const cut = [0, 1, 2].map(k => [t[k], t[(k + 1) % 3]]).filter(([a, b]) => a.x > 0 !== b.x > 0).map(([a, b]) => a.clone().lerp(b, a.x / (a.x - b.x)).sub(from)).map(p => [p.dot(up) / long * 20 - 1, p.dot(out)]);
      if (cut.length < 2 || cut[0][0] === cut[1][0]) continue;
      const [[a, high], [b, other]] = cut.sort((p, q) => p[0] - q[0]);
      for (let k = Math.max(0, Math.ceil(a)); k <= Math.min(18, b); k++) outline[k] = Math.max(outline[k], high + (other - high) * (k - a) / (b - a));
    }
    // how far over the straight line from the outline's one end to its other
    const over = outline.map((h, k) => 100 * (h - outline[0] - (outline[18] - outline[0]) * k / 18)).slice(1, -1);
    assert.ok(Math.min(...over) > 0.2 && Math.max(...over) > 2 && Math.max(...over) < 6, `${file}: cm over the straight line, from the saddle up: ${over.map(v => v.toFixed(1)).join(' ')}`);
  }
});

test('a woman\'s hair hangs behind her, over her back: tied for an upright head, it went through the neck and stood out on her chest (#803)', async () => {
  for (const file of FIGURES.filter(name => name.startsWith('rider_f'))) {
    const { scene, bones } = await posed(file), hair = new THREE.Box3().setFromObject(scene.getObjectByName('hair'));
    assert.ok(hair.min.y > bones.neck1.y && hair.max.z < bones.head.z, `${file}: down to ${(100 * (hair.min.y - bones.neck1.y)).toFixed(1)} cm over the neck's foot, forward to ${(100 * (hair.max.z - bones.head.z)).toFixed(1)} cm before the head's joint`);
  }
});

test('a race\'s number lies on the back as it bends, whole and the right way up, under the team\'s name: a flat plate stood off it, sank in it by its corners or was read upside down (#803)', async () => {
  for (const file of FIGURES) {
    const { scene, triangles } = await posed(file, 'jersey'), sheet = scene.getObjectByName(NUMBER), { position: at, uv } = sheet.geometry.attributes, { index } = sheet.geometry;
    const p = Array.from({ length: at.count }, (_, i) => new THREE.Vector3().fromBufferAttribute(at, i).applyMatrix4(sheet.matrixWorld)), box = new THREE.Box3().setFromPoints(p).expandByScalar(0.03);
    const back = triangles.filter(t => t.some(v => box.containsPoint(v))), ray = new THREE.Ray(), hit = new THREE.Vector3(), off = [];
    for (let i = 0; i < index.count; i += 3) {
      const [a, b, c] = [0, 1, 2].map(k => p[index.getX(i + k)]), out = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
      for (const [u, v] of [[0.33, 0.33], [0.1, 0.1], [0.8, 0.1], [0.1, 0.8], [0.5, 0.5], [0, 0.5], [0.5, 0]]) {
        const from = a.clone().multiplyScalar(1 - u - v).addScaledVector(b, u).addScaledVector(c, v).addScaledVector(out, 0.05);
        ray.set(from, out.clone().negate());
        const near = Math.min(...back.map(t => (ray.intersectTriangle(...t, false, hit) ? hit.distanceTo(from) : Infinity)));
        off.push(near - 0.05);
      }
    }
    assert.ok(Math.min(...off) > 0.001 && Math.max(...off) < 0.015, `${file}: ${(1000 * Math.min(...off)).toFixed(1)} to ${(1000 * Math.max(...off)).toFixed(1)} mm off the back`);
    // its picture's top (glTF's 0) nearer the head than its foot, its left toward the rider's left, as one behind reads it
    const mean = pick => { const own = p.filter((_, i) => pick(uv.getX(i), uv.getY(i))); return own.reduce((sum, v) => sum.add(v), new THREE.Vector3()).divideScalar(own.length); };
    const head = scene.getObjectByName('helmet').getWorldPosition(new THREE.Vector3());
    assert.ok(mean((u, v) => v < 0.01).distanceTo(head) < mean((u, v) => v > 0.99).distanceTo(head) - 0.1, `${file}: its top toward the head`);
    assert.ok(mean(u => u < 0.01).x > 0.08 && mean(u => u > 0.99).x < -0.08, `${file}: its left on the rider's left`);
  }
});
