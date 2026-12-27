import { lampLit } from './lamplight.js';

// Trees on medium and high (issue #618, FR-DSK-005, T041): the web's trees where they stand. On medium their crowns are
// drawn in detail -- a broadleaf's as clumps of leaves, a poplar's tall and knobbly, a spruce's in drooping tiers -- each
// kind's shapes made from a fixed seed; on high they are real trees' pictures, their branches, leaves and needles seen
// (SLICED below). What a route's data plants besides -- pines, olives, bushes, rocks -- is pictures and stones on both
// (GROWN). Every rider sees the same trees; their places and sizes stay the web's.
const SEED = 618;

// a small seeded value noise in three dimensions, for lumps that look the same on every computer
function noise3(x, y, z) {
  const h = (a, b, c) => { const s = Math.sin(a * 127.1 + b * 311.7 + c * 74.7 + SEED) * 43758.5453; return s - Math.floor(s); };
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), xf = x - xi, yf = y - yi, zf = z - zi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf), w = zf * zf * (3 - 2 * zf);
  const lerp = (a, b, t) => a + (b - a) * t;
  const c = (dx, dy, dz) => h(xi + dx, yi + dy, zi + dz);
  return lerp(lerp(lerp(c(0, 0, 0), c(1, 0, 0), u), lerp(c(0, 1, 0), c(1, 1, 0), u), v),
    lerp(lerp(c(0, 0, 1), c(1, 0, 1), u), lerp(c(0, 1, 1), c(1, 1, 1), u), v), w);
}

// one geometry of many, its normals worked out anew
function merged(THREE, parts) {
  const positions = parts.flatMap(g => Array.from((g.index ? g.toNonIndexed() : g).attributes.position.array));
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  g.computeVertexNormals();
  return g;
}

// a lump of leaves: a sphere pushed in and out by the noise
function lump(THREE, radius, at, rough, detail = 2) {
  const g = new THREE.IcosahedronGeometry(radius, detail), p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const n = v.clone().normalize(), k = 1 + rough * (noise3(n.x * 2.1 + at.x, n.y * 2.1 + at.y, n.z * 2.1 + at.z) - 0.5) * 2;
    v.multiplyScalar(k).add(at); p.setXYZ(i, v.x, v.y, v.z);
  }
  return g;
}

// each kind's crowns, in the web's own frame: a unit crown standing on y = 0 (js/world.js addTrees scales and places
// it). Three of each kind -- no wood is one tree over and over: a broadleaf round, tall or spreading; a poplar smooth,
// knobbly or forked at its top; a spruce of six tiers, of five wide ones or of seven narrow
export function crowns(THREE) {
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const round = merged(THREE, [
    lump(THREE, 0.62, V(0, 1.0, 0), 0.22), lump(THREE, 0.45, V(0.42, 0.85, 0.18), 0.25), lump(THREE, 0.45, V(-0.4, 0.9, -0.2), 0.25),
    lump(THREE, 0.42, V(0.1, 0.78, -0.45), 0.25), lump(THREE, 0.4, V(-0.15, 0.8, 0.45), 0.25), lump(THREE, 0.38, V(0.05, 1.45, 0.05), 0.25),
  ]);
  const tall = merged(THREE, [
    lump(THREE, 0.5, V(0, 0.85, 0), 0.24), lump(THREE, 0.46, V(0.08, 1.3, -0.05), 0.24), lump(THREE, 0.36, V(-0.05, 1.72, 0.04), 0.26),
    lump(THREE, 0.34, V(0.36, 0.95, 0.2), 0.28), lump(THREE, 0.34, V(-0.34, 1.05, -0.22), 0.28),
  ]);
  const spreading = merged(THREE, [
    lump(THREE, 0.55, V(0, 0.95, 0), 0.22), lump(THREE, 0.46, V(0.62, 0.9, 0.1), 0.26), lump(THREE, 0.46, V(-0.6, 0.92, -0.12), 0.26),
    lump(THREE, 0.42, V(0.12, 0.9, 0.6), 0.26), lump(THREE, 0.42, V(-0.1, 0.88, -0.6), 0.26), lump(THREE, 0.34, V(0.3, 1.3, -0.25), 0.28), lump(THREE, 0.32, V(-0.32, 1.28, 0.24), 0.28),
  ]);
  const poplars = [
    lump(THREE, 1, V(0, 1, 0), 0.16, 3),
    merged(THREE, [lump(THREE, 0.92, V(0, 0.95, 0), 0.3, 3), lump(THREE, 0.5, V(0.25, 1.5, 0.1), 0.3, 2)]),
    merged(THREE, [lump(THREE, 0.9, V(0, 0.9, 0), 0.2, 3), lump(THREE, 0.45, V(-0.3, 1.55, 0), 0.25, 2), lump(THREE, 0.45, V(0.3, 1.6, 0.05), 0.25, 2)]),
  ];
  // a spruce: tiers of open cones narrowing to its top, each a little over the one under it
  const spruce = (count, wide, sides) => {
    const tiers = [];
    for (let k = 0; k < count; k++) {
      const r = wide * (1 - k * 0.9 / count), h = 1.9 / count, y = k * 0.9 / count;
      const cone = new THREE.ConeGeometry(r, h, sides, 1, true); cone.translate(0, y + h / 2, 0);
      tiers.push(cone);
    }
    const top = new THREE.ConeGeometry(0.16, 0.18, 7); top.translate(0, 0.98, 0); tiers.push(top);
    return merged(THREE, tiers);
  };
  return { IcosahedronGeometry: [round, tall, spreading], SphereGeometry: poplars, ConeGeometry: [spruce(6, 1, 9), spruce(5, 1.12, 8), spruce(7, 0.86, 9)] };
}
// which of a kind's crowns a tree wears: by where it stands, the same for every rider
export const crownOf = (x, z, kinds) => Math.abs(Math.floor(x * 7.3 + z * 13.7)) % kinds;

// On high a tree near the camera is a tree: a real one's branches, leaves and needles (Poly Haven's models, CC0, put
// together and drawn in thin upright slabs from three sides by scripts/virtual_ride/bake_trees.py; the pictures and
// their sources are desktop/page/textures/trees/). Each picture stands where its slab was cut, so the tree has depth
// from any side at twelve squares. reach: how far the tree reaches from its trunk for each metre it stands. trunk: where a
// leaning tree's trunk stands off its pictures' middle, back from the first side it is seen from and to the right of it,
// in shares of its half width: stood by its middle, a big one by the road had its trunk in the lane (2026-12-25).
export const SLICED = {
  ConeGeometry: [{ file: 'spruce_a', reach: 3.166 / 16.611 }, { file: 'spruce_b', reach: 2.638 / 15.76 }],
  IcosahedronGeometry: [{ file: 'broadleaf_a', reach: 2.497 / 3.347, trunk: [-0.03, 0.37] }, { file: 'broadleaf_b', reach: 4.282 / 7.127 }],
  SphereGeometry: [{ file: 'poplar', reach: 1.855 / 19.5 }],
};
// The web's frame of each kind's crown (js/world.js addTrees), in metres of a tree's size: its unit across and up, how
// high over the ground it starts (the trunk under it), how many units tall it is; turns: the web turns a broadleaf any
// way and stands a spruce and a poplar all one way -- those are turned here
export const FRAMES = {
  ConeGeometry: { across: 2.6, up: 15, foot: 1.2, top: 1, turns: [0, 1.3] },
  IcosahedronGeometry: { across: 3.4, up: 3, foot: 2, top: 2, turns: [0] },
  SphereGeometry: { across: 1.7, up: 8.5, foot: 2.2, top: 2, turns: [0, 0.9, 2.2] },
};
// The kinds a route's data plants (js/roadside.js GROWS), on medium and high alike (issue #741): pictures by the same
// baker, each standing in the web's frame of its kind, its leaves of that kind's colour in the mean -- a tree far off,
// still the web's, and one near by are of one colour. A vineyard's piece of a row is drawn along it and across it
// (rowOf); a rock or a stone is a boulder (rockShape). cuts: one with a trunk seen bare, or a dense crown, is whole in each of its
// pictures, the three crossing at the trunk: cut into two slabs as the others are, it stood there twice, its cut side dark
export const GROWN = {
  pine: [{ file: 'pine_a', reach: 3.196 / 9.861, cuts: 1 }, { file: 'pine_b', reach: 3.427 / 10.637, cuts: 1 }],
  blackpine: [{ file: 'blackpine_a', reach: 3.966 / 12.801, cuts: 1 }, { file: 'blackpine_b', reach: 3.523 / 12.825, cuts: 1 }],
  cypress: [{ file: 'cypress', reach: 0.96 / 10.284, cuts: 1 }],
  elm: [{ file: 'elm_a', reach: 4.16 / 12.765, cuts: 1 }, { file: 'elm_b', reach: 4.537 / 12.364, cuts: 1 }],
  olive: [{ file: 'olive', reach: 2.686 / 4.869, cuts: 1, trunk: [-0.11, -0.09] }],
  citrus: [{ file: 'citrus', reach: 1.916 / 2.872, cuts: 1 }],
  palm: [{ file: 'palm_date', reach: 2.751 / 8.443, cuts: 1 }, { file: 'palm_fan', reach: 2.531 / 8.199, cuts: 1 }],
  bush: [{ file: 'bush_a', reach: 1.148 / 1.006 }, { file: 'bush_b', reach: 1.219 / 1.098 }],
  vine: [{ file: 'vine', row: true }],
  rock: [{ boulders: 4 }],
  stone: [{ boulders: 4 }],
};
// one of these stands in its picture so many metres off for each metre it is tall, SLICED_M at most: from there on it is a
// few pixels, the web's shape of its colour
export const GROWN_SEEN = { medium: 60, high: 130 };
export const frameOf = kind => FRAMES[kind] || { ...GROWS[kind], top: 1, turns: [0] }; // the web turns each of them its own way
export const SIDES = 3, SLABS = 2;
// no wider than this over the web's crown: a tree stands by a road and a wall where the web's crown fits
const WIDEST = 1.3, SLAB_OFF = 0.35;
// A tree's slabs in the web's frame of its crown, its foot on the ground under it: for each side and slab a square, its
// picture's part of the sheet, and normals leaning out and up from the trunk so the whole is lit as one crown. Both
// faces of a square are drawn with the one normal (two triangles each way): seen from behind it is not dark.
export function slabs(kind, reach, turn = 0, cuts = SLABS, trunk = [0, 0]) {
  const f = frameOf(kind);
  return slabsOf(Math.min(WIDEST, (f.foot + f.top * f.up) * reach / f.across), -f.foot / f.up, f.top, turn, cuts, trunk);
}
// the same from the ground up in any frame: wide either way from the trunk, from bottom to top
export function slabsOf(wide, bottom, top, turn = 0, cuts = SLABS, [back, aside] = [0, 0]) {
  const position = [], uv = [], normal = [], index = [], c = Math.cos(turn), s = Math.sin(turn);
  const toX = (aside * s - back * c) * wide, toZ = (aside * c + back * s) * wide; // its trunk over its spot
  for (let side = 0; side < SIDES; side++) {
    const a = side * Math.PI / SIDES + turn, way = [Math.cos(a), -Math.sin(a)], right = [-Math.sin(a), -Math.cos(a)];
    for (let slab = 0; slab < cuts; slab++) {
      const off = wide * (1 - (2 * slab + 1) / cuts) * 2 * SLAB_OFF, first = position.length / 3;
      [[-1, 0], [1, 0], [1, 1], [-1, 1]].forEach(([u, v]) => {
        const x = way[0] * off + right[0] * wide * u, z = way[1] * off + right[1] * wide * u;
        position.push(x + toX, v ? top : bottom, z + toZ);
        uv.push((side + (u + 1) / 2) / SIDES, (slab + v) / cuts);
        // through the trunk itself they lean up at the foot too: level there, a bright line ran up a cypress's middle
        const out = v ? 0.6 : 1, lift = v ? 0.9 : cuts > 1 ? 0.1 : 0.6, len = Math.hypot(x / wide * out, lift, z / wide * out);
        normal.push(x / wide * out / len, lift / len, z / wide * out / len);
      });
      index.push(first, first + 1, first + 2, first, first + 2, first + 3, first, first + 2, first + 1, first, first + 3, first + 2);
    }
  }
  return { position, uv, normal, index, wide, bottom, top };
}
// A piece of a vineyard's row in the web's frame of it (js/roadside.js GROW_SHAPES.row: VINE_M along z): its near half and
// its far one along it, and the bushes of each metre of it across it -- the three rows of its sheet, from below
export function rowOf(across, long) {
  const position = [], uv = [], normal = [], index = [], half = long / 2 / across, HALF_OFF = 0.5;
  const square = (corners, [u0, u1], row, face) => {
    const first = position.length / 3;
    corners.forEach(([x, z], k) => [0, 1].forEach(v => {
      position.push(x, v, z); uv.push(k ? u1 : u0, (row + v) / 3);
      const out = v ? 0.5 : 0.8, len = Math.hypot(out, v ? 0.9 : 0.3);
      normal.push(face[0] * out / len, (v ? 0.9 : 0.3) / len, face[1] * out / len);
    }));
    index.push(first, first + 2, first + 3, first, first + 3, first + 1, first, first + 3, first + 2, first, first + 1, first + 3); // both its faces
  };
  [1, -1].forEach((side, k) => square([[side * HALF_OFF, half], [side * HALF_OFF, -half]], [0, 1], k, [side, 0]));
  for (let k = 0; k < long; k++) {
    const z = (k + 0.5 - long / 2) / across, wide = 0.5 / across;
    square([[wide, z], [-wide, z]], [k / long, (k + 1) / long], 2, [0, k * 2 < long ? -1 : 1]);
  }
  return { position, uv, normal, index, wide: half, bottom: 0, top: 1 };
}
// A tree's own colour is its leaves' alone, its bark as light and as dark with it but of its own brown or grey: a wood
// given a colour of its own had olive green trunks (2026-12-25). A leaf is told from bark by how much greener than grey
// it is, of its light: bark is under 0.035, leaves are from 0.08 on (scripts/virtual_ride/bake_trees.py LEAF).
export const LEAF = [0.035, 0.065];
export const leafTinted = fragment => fragment.replace('#include <color_fragment>', [
  '#if defined( USE_COLOR )',
  '  {',
  '    float light = diffuseColor.r + diffuseColor.g + diffuseColor.b;',
  `    float leaf = smoothstep(${LEAF[0].toFixed(3)}, ${LEAF[1].toFixed(3)}, (3.0 * diffuseColor.g - light) / max(light, 0.03));`,
  '    diffuseColor.rgb *= mix(vec3(dot(vColor.rgb, vec3(0.3, 0.59, 0.11))), vColor.rgb, leaf);',
  '  }',
  '#endif'].join('\n'));
// Of a tree whole on three squares one is seen now and then along its face, its crown squeezed into a dark strip up the
// tree's middle: turned so far from the eye it falls apart, bit by bit, and the two others stand for the tree. EDGE_ON: how
// squarely it is seen, by the compass alone -- a tree is looked down on too --, gone at the first and whole from the second.
export const EDGE_ON = [0.12, 0.3];
export const edgeless = fragment => fragment.replace('#include <alphatest_fragment>', [
  '  {',
  '    vec3 up = viewMatrix[1].xyz, look = vViewPosition - up * dot(vViewPosition, up);',
  '    float squarely = abs(dot(normalize(cross(dFdx(vViewPosition), dFdy(vViewPosition))), normalize(look)));',
  '    float bit = fract(sin(dot(floor(vMapUv * 90.0), vec2(12.9898, 78.233))) * 43758.5453);',
  `    if (smoothstep(${EDGE_ON[0].toFixed(3)}, ${EDGE_ON[1].toFixed(3)}, squarely) < bit) discard;`,
  '  }',
  '  #include <alphatest_fragment>'].join('\n'));
// A planted rock: a boulder broken flat on many sides and worn between them, as wide, as tall and as deep as the web's
// lump it stands in place of; next() gives 0 to 1
export function rockShape(THREE, next) {
  const ball = new THREE.IcosahedronGeometry(1, 6).attributes.position, v = new THREE.Vector3(), own = next() * 50;
  const breaks = Array.from({ length: 14 }, () => ({ way: new THREE.Vector3(next() - 0.5, next() - 0.5, next() - 0.5).normalize(), off: 0.55 + 0.3 * next() }));
  const points = new Map(), position = [], index = []; // a point its faces share, so that light runs over an edge as over a worn one
  for (let i = 0; i < ball.count; i++) {
    const key = v.fromBufferAttribute(ball, i).toArray().map(c => c.toFixed(3)).join();
    if (!points.has(key)) {
      const out = breaks.reduce((r, { way, off }) => (way.dot(v) > off / r ? off / way.dot(v) : r), 1);
      v.multiplyScalar(out * (1 + 0.14 * (noise3(v.x * 5 + own, v.y * 5, v.z * 5) - 0.5)));
      points.set(key, points.size); position.push(v.x, v.y, v.z);
    }
    index.push(points.get(key));
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(position, 3)); g.setIndex(index); g.computeBoundingBox();
  const { min, max } = g.boundingBox, size = max.clone().sub(min);
  g.translate(-(min.x + max.x) / 2, -min.y, -(min.z + max.z) / 2).scale(2 / size.x, 1.1 / size.y, 1.6 / size.z).translate(0, -0.1, 0);
  g.computeVertexNormals();
  return g;
}
// A planted kind's leaves are its picture's by the web's colour of one over the kind's own, and darker: a picture takes the
// sun on the whole of itself, the web's shape on half. At 1 a pine stood twice as light as its far neighbours and an olive
// lighter than dry grass; a sunlit pine is half as light as its road (a photo of the road to Stavros tis Psokas).
export const PLANTED_LIGHT = 0.65;
export const ownTint = ([r, g, b], [r0, g0, b0]) => [r / r0, g / g0, b / b0].map(v => v * PLANTED_LIGHT);
// A kids' map's trees that are real ones (trainer/static/trainer/virtual-ride/fairy/plants.js: a fir of three cones, a dark
// forest's, an oak of five balls): which baked trees stand for each, how tall and how wide at most in the plant's own
// metres, and the colour they lean to -- a dark forest's fir all but black
export const KIDS = {
  fir: { of: 'ConeGeometry', tall: 7, wide: 2.3, tint: [1, 1, 1] },
  darkfir: { of: 'ConeGeometry', tall: 7.7, wide: 2.5, tint: [0.42, 0.5, 0.46] },
  oak: { of: 'IcosahedronGeometry', tall: 7.2, wide: 3.6, tint: [0.82, 1.22, 0.6] }, // greener: a kids' meadow is
  // the other trees of the kids' maps, each a few balls on a trunk on the web (the maintainer, 2026-12-13: real trees
  // on the real routes, sets of balls here): a birch and an apple tree light and green, an acacia low and yellowed, a
  // jungle's tree tall and dark, a eucalyptus as wide as the web's, its crown over bare stems (the maintainer,
  // 2026-12-24: a poplar's narrow column, it looked like a cactus)
  birch: { of: 'IcosahedronGeometry', tall: 8.4, wide: 3.2, tint: [1, 1.28, 0.7] },
  apple: { of: 'IcosahedronGeometry', tall: 5.2, wide: 3.6, tint: [0.9, 1.2, 0.62] },
  acacia: { of: 'IcosahedronGeometry', tall: 5.6, wide: 5.2, tint: [1, 1.05, 0.5] },
  jungletree: { of: 'IcosahedronGeometry', tall: 12, wide: 5.4, tint: [0.6, 1, 0.55] },
  eucalyptus: { of: 'IcosahedronGeometry', tall: 8.4, wide: 2.1, tint: [0.84, 1, 0.86] },
  // and the ones in blossom, whose leaves are no green at all: a cherry tree and a candy tree, each the web's own pink
  // (bloom: their leaves' green taken out, the tree's colour in its place)
  sakura: { of: 'IcosahedronGeometry', tall: 6.2, wide: 3.8, bloom: true, tint: [1, 0.72, 0.84] },
  candytree: { of: 'IcosahedronGeometry', tall: 6.6, wide: 3.4, bloom: true, tint: [1, 0.62, 0.82] },
};
// a baked tree's leaves are their own green: the web's colour of a tree only leans it, darker or yellower; one darker than
// the web's own darkest crown, a spruce's (js/world.js addTrees), darkens it as much: a route's own ("leaves", js/maps.js),
// whose spruces stand all but black on their mountain
const LIGHT = 1.15, DARKEST = 0.22;
export function leaning([r, g, b], by = 0.45) {
  const most = Math.max(r, g, b, 1e-6), light = LIGHT * Math.min(1, most / DARKEST);
  return [r, g, b].map(v => (1 - by + by * v / most) * light);
}

// Only the trees near the camera get the detailed crowns: a city's thousands of them in detail drew 15 million
// triangles (Granfondo, 29 frames a second, 2026-12-12). The rest keep the web's own crowns and cast no shadow; who is
// near is worked out anew every REPART_M the camera moves. A baked tree is twelve squares: those stand much further.
// On high to 1200 m: at 600 m a tree was seen turning from the web's cone into a tree (the maintainer, 2026-12-13).
export const NEAR_M = 200, SLICED_M = 1200, REPART_M = 40, CUT = 0.4;
const TREE_LAMP = 2.5; // a lamp's pool's light on a tree's own colour, as the lamps' real lights had it near them

export function startTrees() {
  const THREE = window.THREE;
  let built = null, shapes = null, sliced = null, sets = [], at = null, waiting = 0, lost = false, asked = null, growing = 0;
  const grown = {}; // the planted kinds' pictures and stones, each kind's once a world plants it
  const shapeOf = s => {
    const shape = new THREE.BufferGeometry();
    shape.setAttribute('position', new THREE.Float32BufferAttribute(s.position, 3)); shape.setAttribute('uv', new THREE.Float32BufferAttribute(s.uv, 2));
    shape.setAttribute('normal', new THREE.Float32BufferAttribute(s.normal, 3)); shape.setIndex(s.index);
    // the tree's foot under its crown's origin, for the lamps' pools to be kept near the ground it stands on (lamplight.js)
    shape.setAttribute('lampFootY', new THREE.Float32BufferAttribute(new Float32Array(s.position.length / 3).fill(s.bottom), 1));
    return shape;
  };
  // A kids' map's firs and oaks as the baked trees, where the web's stand and as it turns and sizes them, shown and hidden
  // with their stretch of the road as the web's are (fair.chunks); every other one of a stretch the kind's other tree
  const kids = [], kidsShapes = {}, blossoms = new WeakMap();
  // a baked tree's picture with its leaves' green taken out -- how light each leaf is kept, its colour left to the
  // tree's own (a cherry's pink) -- and its trunk as it is
  const blooming = material => {
    if (!blossoms.has(material)) {
      const m = material.clone();
      m.onBeforeCompile = shader => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>',
          // a leaf: no redder than it is green, its shade kept and lifted -- blossom is light -- under the tree's own colour
          '#include <map_fragment>\n\tfloat leafGreen = clamp((diffuseColor.g - diffuseColor.r * .93) * 14.0, 0.0, 1.0);\n\tdiffuseColor.rgb = mix(diffuseColor.rgb * vec3(1.0, .82, .78), vec3(min(1.25, .78 + diffuseColor.g * 1.5)), leafGreen);');
      };
      m.customProgramCacheKey = () => 'tree-bloom-2';
      lampLit(THREE, m, { albedo: true, strength: TREE_LAMP }); // its own copy: lit as the tree it was made from
      blossoms.set(material, m);
    }
    return blossoms.get(material);
  };
  const kidsTrees = () => {
    const done = new Set(); // a kind's figure may be several meshes sharing their places: its trees stand once
    scenery.traverse(o => {
      const k = o.isInstancedMesh && o.name === 'plants' && KIDS[o.userData.kind];
      if (!k || !o.visible && o.userData.baked) return;
      const chunk = world.fair.chunks.find(c => c.meshes.includes(o));
      if (!chunk) return;
      const once = chunk.meshes.find(m => m.isInstancedMesh && m.name === 'plants' && m.userData.kind === o.userData.kind);
      if (done.has(once) || once !== o) { chunk.meshes = chunk.meshes.filter(m => m !== o); o.visible = false; o.userData.baked = true; return; }
      done.add(o);
      const pictures = sliced[k.of].filter((t, i, all) => all.findIndex(u => u.material === t.material) === i), tint = k.tint.map(v => v * LIGHT);
      // the web's own colour of each tree, where it paints them one by one (a candy tree's pinks): a tree in blossom takes it
      const painted = k.bloom ? chunk.meshes.find(m => m.isInstancedMesh && m.userData.kind === o.userData.kind && m.instanceColor) : null, own = new THREE.Color();
      const stands = pictures.map((t, which) => {
        const key = o.userData.kind + which;
        kidsShapes[key] ||= shapeOf(slabsOf(Math.min(k.wide, k.tall * t.reach), 0, k.tall, 0, SLABS, t.trunk));
        const tree = new THREE.InstancedMesh(kidsShapes[key], k.bloom ? blooming(t.material) : t.material, o.count);
        let n = 0;
        for (let i = which; i < o.count; i += pictures.length) {
          tree.instanceMatrix.array.set(o.instanceMatrix.array.subarray(16 * i, 16 * i + 16), 16 * n);
          if (painted) tree.setColorAt(n++, own.fromArray(painted.instanceColor.array, 3 * i).multiplyScalar(LIGHT));
          else tree.setColorAt(n++, own.setRGB(tint[0], tint[1], tint[2]));
        }
        tree.count = n; tree.name = 'kidsTrees'; tree.frustumCulled = false; tree.castShadow = true; tree.customDepthMaterial = t.depth; tree.visible = o.visible;
        o.parent.add(tree); kids.push(tree);
        return tree;
      });
      chunk.meshes = chunk.meshes.filter(m => m !== o).concat(stands);
      o.visible = false; o.userData.baked = true;
    });
  };
  // a baked picture on its squares, and in their shadow: { material, depth }; done(true) where it did not come. whole: each
  // of its squares shows the whole tree; low: it stands in the headlight's beam, and is lit by it
  const picture = (file, done, { whole = false, low = false } = {}) => {
    const map = new THREE.TextureLoader().load(new URL(`./textures/trees/${file}.webp`, import.meta.url).href, () => done(false),
      undefined, () => { console.warn(`trees: ${file}.webp did not load, the trees keep their plain crowns`); done(true); });
    map.anisotropy = 4;
    const material = new THREE.MeshLambertMaterial({ map, alphaTest: CUT });
    material.onBeforeCompile = shader => { shader.fragmentShader = leafTinted(whole ? edgeless(shader.fragmentShader) : shader.fragmentShader); };
    material.customProgramCacheKey = () => (whole ? 'tree-leaves-whole' : 'tree-leaves');
    // a street lamp's light on it by how near it stands, no real light's: lit as flat squares by the lamps and by
    // the headlight's beam, each square showed as a lit rectangle in the dark (the maintainer, 2026-12-19)
    lampLit(THREE, material, { albedo: true, strength: TREE_LAMP, beam: low });
    return { material, depth: new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: CUT }) }; // its shadow its leaves', not its squares'
  };
  // the baked trees, once their pictures have come: { kind: [{ shape, material, depth, reach }] }
  const bake = () => {
    const out = {};
    for (const kind of Object.keys(SLICED)) {
      out[kind] = [];
      SLICED[kind].forEach(({ file, reach, trunk }) => {
        waiting++;
        // a picture that does not come is said, and the trees stay the medium preset's crowns: waited for without end, no
        // tree was dressed at all
        // -- once: after the first loss the plain crowns are built, and no later picture, come or lost, builds them anew
        // over the same world (its trees near the camera, already moved to their crowns, were lost to the second build)
        const drawn = picture(file, missing => { waiting--; if (!lost) { lost = missing; built = null; } });
        FRAMES[kind].turns.forEach(turn => out[kind].push({ shape: shapeOf(slabs(kind, reach, turn, SLABS, trunk)), ...drawn, reach, trunk }));
      });
    }
    return out;
  };
  // the same for a kind a route's data plants, asked for when a world first has it; a kind whose picture did not come
  // keeps the web's shape
  const plant = kind => {
    if (grown[kind] || !GROWN[kind]) return;
    const kinds = grown[kind] = [];
    GROWN[kind].forEach(({ file, reach, cuts, trunk, row, boulders }) => {
      if (boulders) {
        const next = rng(SEED), material = new THREE.MeshLambertMaterial();
        window.appSoil.rock(material);
        for (let k = 0; k < boulders; k++) kinds.push({ shape: rockShape(THREE, next), material });
        return;
      }
      growing++;
      const drawn = picture(file, missing => { growing--; if (missing) kinds.missing = true; }, { whole: cuts === 1, low: !GROWS[kind].trunk });
      kinds.push({ shape: shapeOf(row ? rowOf(GROWS[kind].across, VINE_M) : slabs(kind, reach, 0, cuts, trunk)), ...drawn });
    });
  };
  appHooks.frame.push(() => {
    const high = quality() === 'high' && !lost;
    if (high && !sliced) sliced = bake();
    if (asked !== world) {
      asked = world;
      if (world && scenery && quality() !== 'low') scenery.traverse(o => { if (o.name === 'grown') plant(o.userData.grows); });
    }
    if ((high && waiting) || growing) return; // the web's trees stand until the pictures have come
    if (built !== world) {
      // the last world's near crowns: the web frees its scenery's shapes, not their instances' buffers
      sets.forEach(({ nears }) => nears.forEach(near => near.dispose()));
      kids.splice(0).forEach(tree => tree.dispose());
      built = world; sets = []; at = null;
      if (!world || quality() === 'low' || !scenery) return; // medium and high (FR-DSK-005)
      if (high && world.fair) kidsTrees();
      shapes ||= crowns(THREE);
      const found = [];
      scenery.traverse(o => {
        const planted = o.name === 'grown' && grown[o.userData.grows];
        if (planted ? !planted.missing : o.isInstancedMesh && o.material === treeMat && shapes[o.geometry.type]) found.push(o);
      });
      sets = found.map(far => {
        const grows = far.name === 'grown' && GROWS[far.userData.grows], n = far.count, plain = far.instanceMatrix.array.slice();
        const kinds = grows ? grown[far.userData.grows] : high ? sliced[far.geometry.type] : shapes[far.geometry.type].map(shape => ({ shape }));
        const nears = kinds.map(({ shape, material, depth }) => {
          const near = new THREE.InstancedMesh(shape, material || far.material, n);
          if (far.instanceColor) near.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3);
          near.count = 0; near.name = 'crownsNear'; near.castShadow = true; near.receiveShadow = !depth; near.visible = false;
          if (depth) near.customDepthMaterial = depth;
          far.parent.add(near);
          return near;
        });
        far.castShadow = false;
        // a baked tree has its own trunk: the web's under it is found by where it stands, and put away with the crown
        const trunks = high || grows ? far.parent.children.find(o => o.name === (grows ? 'stems' : 'trunks') && o.isInstancedMesh) : null, own = new Int32Array(n).fill(-1);
        if (trunks) {
          trunks.userData.plain ||= trunks.instanceMatrix.array.slice();
          const where = new Map(), t = trunks.userData.plain;
          for (let k = 0; k < trunks.count; k++) where.set(t[16 * k + 12] + ',' + t[16 * k + 14], k);
          for (let i = 0; i < n; i++) { const k = where.get(plain[16 * i + 12] + ',' + plain[16 * i + 14]); if (k != null) own[i] = k; }
        }
        // how far off each stands as it is near by: a planted one by how tall it is, its crown's height the matrix's own
        const each = grows ? GROWN_SEEN[quality()] * (grows.foot + grows.up) / grows.up : 0;
        let reach = high ? SLICED_M : NEAR_M;
        if (grows) { reach = 0; for (let i = 0; i < n; i++) reach = Math.max(reach, Math.min(SLICED_M, each * plain[16 * i + 5])); }
        const kindOwn = grows && kinds[0].depth && new THREE.Color(grows.c).toArray();
        return { far, nears, plain, trunks, own, reach, each, tinted: kindOwn ? c => ownTint(c, kindOwn) : high && !grows ? c => leaning(c) : c => c };
      });
    }
    if (!sets.length) return;
    const c = camera.position;
    if (at && Math.hypot(c.x - at.x, c.z - at.z) < REPART_M) return;
    at = { x: c.x, z: c.z };
    sets.forEach(({ far, nears, plain, trunks, own, reach, each, tinted }) => {
      // a long route's cell (js/roadside.js inCells) none of whose trees is near or was: nothing to sort nor to send
      const ball = far.boundingSphere;
      if (ball && !nears.some(near => near.count) && Math.hypot(ball.center.x - at.x, ball.center.z - at.z) > ball.radius + reach) return;
      const fm = far.instanceMatrix.array, filled = nears.map(() => 0), tm = trunks && trunks.instanceMatrix.array, tp = trunks && trunks.userData.plain;
      for (let i = 0; i < far.count; i++) {
        const x = plain[16 * i + 12], z = plain[16 * i + 14], dx = x - at.x, dz = z - at.z, row = plain.subarray(16 * i, 16 * i + 16), k = own[i];
        const seen = each ? Math.min(SLICED_M, each * row[5]) : reach, close = dx * dx + dz * dz < seen * seen;
        if (close) {
          const which = crownOf(x, z, nears.length), near = nears[which], put = filled[which]++;
          near.instanceMatrix.array.set(row, 16 * put);
          if (near.instanceColor) {
            const tint = far.instanceColor.array.subarray(3 * i, 3 * i + 3);
            near.instanceColor.array.set(tinted(tint), 3 * put);
          }
          fm.fill(0, 16 * i, 16 * i + 16); // drawn near instead: a zero scale here
        } else fm.set(row, 16 * i);
        if (k >= 0) { if (close) tm.fill(0, 16 * k, 16 * k + 16); else tm.set(tp.subarray(16 * k, 16 * k + 16), 16 * k); }
      }
      far.instanceMatrix.needsUpdate = true;
      if (trunks) trunks.instanceMatrix.needsUpdate = true;
      // only the near trees drawn go to the graphics card: their buffers are sized for every tree, and sent whole each
      // REPART_M they took a frame of 80 ms with a wider scenery's trees (2026-12-19)
      nears.forEach((near, which) => {
        near.count = filled[which]; near.visible = filled[which] > 0;
        if (!filled[which]) return; // none to send: a range of none is read by WebGL 2 as the whole buffer (review)
        near.instanceMatrix.clearUpdateRanges(); near.instanceMatrix.addUpdateRange(0, 16 * filled[which]); near.instanceMatrix.needsUpdate = true;
        if (near.instanceColor) { near.instanceColor.clearUpdateRanges(); near.instanceColor.addUpdateRange(0, 3 * filled[which]); near.instanceColor.needsUpdate = true; }
        near.computeBoundingSphere();
      });
    });
  });
}
