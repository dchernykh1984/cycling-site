// The riders' bikes as machines (scripts/virtual_ride/build_bike.py; issue #803: the cassette wobbled as the wheels turned,
// and the maintainer asked for the whole bike to be gone over): what turns turns about its own axle, what stands still
// stands clear of the tyres, a wheel is whole from both sides, and nothing hangs in the air.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { BIKES, BIKE_PARTS } from '../page/riders.js';

const ROAD_RADIUS_M = 0.34; // a road bike's wheel, tyre and all: the page's rider rides one (js/riders.js)
const FILES = [...new Set(Object.values(BIKES).map(([file]) => file))];
const READS = { 5121: ['readUInt8', 1], 5123: ['readUInt16LE', 2], 5125: ['readUInt32LE', 4], 5126: ['readFloatLE', 4] };

// a bike's part by its name: where it stands in the bike's frame, and its triangles, [[corner, corner, corner], ...] of
// [x, y, z] from there -- x the rider's left, y up, z ahead -- each with its material's name. A pedal rides on the crank
const parts = new Map();
const partOf = (file, name) => {
  const key = `${file} ${name}`;
  if (parts.has(key)) return parts.get(key);
  const data = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)), long = data.readUInt32LE(12), gltf = JSON.parse(data.subarray(20, 20 + long).toString('utf8')), bin = data.subarray(28 + long);
  const list = (index, width) => {
    const a = gltf.accessors[index], view = gltf.bufferViews[a.bufferView], [read, size] = READS[a.componentType], from = (view.byteOffset || 0) + (a.byteOffset || 0), step = view.byteStride || size * width;
    return Array.from({ length: a.count }, (_, i) => Array.from({ length: width }, (__, k) => bin[read](from + i * step + k * size)));
  };
  const node = gltf.nodes.find(n => n.name === name), over = gltf.nodes.find(n => (n.children || []).includes(gltf.nodes.indexOf(node)));
  assert.ok(node && !node.rotation && !node.scale, key);
  const at = [0, 1, 2].map(k => (node.translation || [0, 0, 0])[k] + ((over && over.translation) || [0, 0, 0])[k]), faces = [];
  for (const p of gltf.meshes[node.mesh].primitives) {
    const points = list(p.attributes.POSITION, 3), corners = list(p.indices, 1);
    for (let i = 0; i < corners.length; i += 3) faces.push(Object.assign([0, 1, 2].map(k => points[corners[i + k][0]]), { material: gltf.materials[p.material].name }));
  }
  parts.set(key, { at, faces });
  return parts.get(key);
};
// a part's loose pieces: the triangles that hold together by their corners
const mark = p => p.map(v => Math.round(v * 2e4)).join();
const piecesOf = faces => {
  const top = new Map(), find = a => { while (top.get(a) !== a) a = top.get(a); return a; };
  for (const face of faces) { const [a, ...rest] = face.map(mark); for (const m of [a, ...rest]) if (!top.has(m)) top.set(m, m); for (const m of rest) top.set(find(m), find(a)); }
  const pieces = new Map();
  for (const face of faces) { const own = find(mark(face[0])); if (!pieces.has(own)) pieces.set(own, []); pieces.get(own).push(face); }
  return [...pieces.values()];
};
const box = faces => { const lo = [9, 9, 9], hi = [-9, -9, -9]; for (const face of faces) for (const p of face) p.forEach((v, k) => { lo[k] = Math.min(lo[k], v); hi[k] = Math.max(hi[k], v); }); return { lo, hi, mid: lo.map((v, k) => (v + hi[k]) / 2), size: lo.map((v, k) => hi[k] - v) }; };
// places a few millimetres apart all over a triangle
const over = ([a, b, c], step = 0.004) => {
  const long = Math.max(...[[a, b], [b, c], [c, a]].map(([p, q]) => Math.hypot(...p.map((v, k) => v - q[k])))), n = Math.max(1, Math.ceil(long / step)), out = [];
  for (let i = 0; i <= n; i++) for (let j = 0; j <= n - i; j++) out.push(a.map((v, k) => (v * i + b[k] * j + c[k] * (n - i - j)) / n));
  return out;
};
const from = (part, to) => part.faces.map(face => face.map(p => p.map((v, k) => v + part.at[k] - to[k])));
const mm = v => `${(1000 * v).toFixed(1)} mm`;

test('what turns on a bike turns about its own middle: the cassette stood 6.7 mm ahead of the axle and went round in a circle, the chainring 2.8 mm off the cranks\' (#803)', () => {
  for (const file of FILES) for (const [name, least] of [[BIKE_PARTS.wheels[0], 12], [BIKE_PARTS.wheels[1], 2], [BIKE_PARTS.crank, 1]]) {
    // the round pieces about the axle, wider than 3 cm: cogs, flanges, discs, rims, tyres, the ring
    const round = piecesOf(partOf(file, name).faces).map(box).filter(({ mid, size }) => size[1] > 0.03 && Math.abs(size[1] - size[2]) < 0.05 * size[1] && Math.hypot(mid[1], mid[2]) < 0.3 * size[1]);
    assert.ok(round.length >= least, `${file}'s ${name}: ${round.length} round pieces`);
    for (const { mid, size } of round) assert.ok(Math.hypot(mid[1], mid[2]) < 0.0016, `${file}'s ${name}: a piece ${mm(size[1])} across goes round ${mm(Math.hypot(mid[1], mid[2]))} off its axle`);
  }
});

test('a pedal is whole on its spindle: its cage\'s near plate went round with the crank\'s arm, across the pedal (#803)', () => {
  for (const file of FILES) {
    const crank = box(partOf(file, BIKE_PARTS.crank).faces);
    assert.ok(Math.max(crank.hi[0], -crank.lo[0]) < 0.066, `${file}: the crank reaches ${mm(crank.lo[0])} to ${mm(crank.hi[0])} across`);
    for (const name of BIKE_PARTS.pedals) {
      const { size } = box(partOf(file, name).faces); // as wide as a foot's ball asks, both its plates with it
      assert.ok(size[0] > 0.09 && size[2] > 0.06, `${file}'s ${name}: ${size.map(mm)}`);
    }
  }
});

test('a wheel\'s tyre, rim and disc are bodies closed all round: a deep rim and a time trial\'s disc were seen from the right alone, and through a thinned tyre one saw between its shells (#803)', () => {
  for (const [kind, [file]] of Object.entries(BIKES)) for (const name of BIKE_PARTS.wheels) {
    // turned pieces: as wide as the wheel all but its spokes and its hub
    const whole = piecesOf(partOf(file, name).faces).filter(piece => box(piece).size[1] > 0.5), deep = kind === 'aero' || kind === 'tt';
    assert.equal(whole.length, deep ? 3 : 2, `${file}'s ${name}: its tyre, its rim${deep ? ' and what is deep of it' : ''}`);
    for (const piece of whole) {
      const edges = new Map(); // each edge gone along once each way: closed, and every face outward or every face in
      for (const face of piece) { const at = face.map(mark); at.forEach((a, k) => { const edge = `${a} ${at[(k + 1) % 3]}`; edges.set(edge, (edges.get(edge) || 0) + 1); }); }
      for (const [edge, times] of edges) { const [a, b] = edge.split(' '); assert.ok(times === 1 && edges.get(`${b} ${a}`) === 1, `${file}'s ${name}, ${piece[0].material}: an open edge at ${edge}`); }
      // outward: its volume by its faces is more than none
      const volume = piece.reduce((sum, [a, b, c]) => sum + (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6, 0);
      assert.ok(volume > 0, `${file}'s ${name}, ${piece[0].material}: its faces look in`);
    }
    if (kind === 'tt' && name === BIKE_PARTS.wheels[0]) for (const piece of piecesOf(partOf(file, name).faces)) { const { size } = box(piece); assert.ok(size[1] > 0.5 || Math.max(...size) < 0.14, `${file}'s disc has a spoke through it: ${size.map(mm)}`); }
  }
});

test('nothing that stands still goes through a tyre: fat tyres ran through the stays, the fork and the brakes (#803)', () => {
  for (const file of FILES) for (const wheel of BIKE_PARTS.wheels) {
    const { at, faces } = partOf(file, wheel), tyre = box(faces.filter(f => f.material === 'tyre')), half = tyre.size[0] / 2, ring = tyre.size[1] / 2 - half;
    for (const still of ['frame', 'parts']) for (const face of from(partOf(file, still), at)) {
      if (face.every(p => Math.hypot(p[1], p[2]) < ring - half) || face.every(p => Math.abs(p[0]) > half && p[0] * face[0][0] > 0)) continue;
      for (const p of over(face)) { const deep = half - Math.hypot(Math.hypot(p[1], p[2]) - ring, p[0]); assert.ok(deep < 0.0015, `${file}'s ${still} stands ${mm(deep)} deep in the tyre of ${wheel}, at ${p.map(mm)} from its axle`); }
    }
  }
});

test('a bike and its rider stand as much taller as its tyres are than a road bike\'s: sunk in the road or over it otherwise', () => {
  for (const [kind, [file, , taller]] of Object.entries(BIKES)) for (const wheel of BIKE_PARTS.wheels) {
    const { at, faces } = partOf(file, wheel), radius = box(faces.filter(f => f.material === 'tyre')).size[1] / 2;
    assert.ok(Math.abs(at[1] - ROAD_RADIUS_M) < 0.0005 && Math.abs(radius - ROAD_RADIUS_M - taller) < 0.0005, `${kind}: its axle ${mm(at[1])} up, its wheel ${mm(radius)}, lifted ${mm(taller)}`);
  }
});

test('no bike leant into a bend as far as a rider leans puts a pedal on the road (#783)', () => {
  const [, most] = /LEAN_MAX = (\d+) \* Math\.PI \/ 180/.exec(readFileSync(new URL('../../trainer/static/trainer/virtual-ride/js/pack.js', import.meta.url), 'utf8'));
  for (const [kind, [file, , taller]] of Object.entries(BIKES)) for (const name of BIKE_PARTS.pedals) {
    const axle = partOf(file, BIKE_PARTS.crank).at, { at, faces } = partOf(file, name), low = axle[1] + taller - Math.hypot(at[1] - axle[1], at[2] - axle[2]); // the spindle at its lowest
    const down = Math.min(...faces.flat().map(p => Math.atan2(low + p[1], Math.abs(at[0] + p[0])) * 180 / Math.PI));
    assert.ok(down > +most, `${kind}: its ${name} is on the road at ${down.toFixed(1)} degrees, a rider leans as far as ${most}`);
  }
});

test('a fork with travel hangs from the frame\'s head by its crown, a shock reaches both its tubes: they ended in the air (#803)', () => {
  const near = (p, faces, reach) => faces.some(face => over(face, 0.01).some(q => Math.hypot(...q.map((v, k) => v - p[k])) < reach));
  for (const kind of ['mtb', 'fs']) {
    const [file] = BIKES[kind], frame = from(partOf(file, 'frame'), [0, 0, 0]), small = piecesOf(partOf(file, 'parts').faces), uppers = small.filter(piece => piece[0].material === 'metal').map(box);
    assert.equal(uppers.length, 2, `${kind}: the fork's two uppers`);
    const crown = small.filter(piece => piece[0].material !== 'metal').find(piece => { const { lo, hi, size } = box(piece); return size[0] > 0.1 && uppers.every(u => lo[0] < u.mid[0] && hi[0] > u.mid[0] && lo[1] < u.hi[1] && hi[1] > u.hi[1] - 0.01); });
    assert.ok(crown, `${kind}: a crown over both uppers`);
    const { mid } = box(crown);
    assert.ok(near(mid, frame, 0.045), `${kind}: the crown under the frame's head`);
  }
  const frame = from(partOf('bike_fs', 'frame'), [0, 0, 0]), ends = [[0, 0.5, -0.108], [0, 0.765, 0.005]], small = from(partOf('bike_fs', 'parts'), [0, 0, 0]);
  for (const end of ends) assert.ok(near(end, small, 0.024) && near(end, frame, 0.03), `the shock's end at ${end} is on the shock and by a tube`);
});
