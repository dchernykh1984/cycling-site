import { lampLit } from './lamplight.js';

// Trees on medium and high (issue #618, FR-DSK-005, T041): the web's trees where they stand. On medium their crowns are
// drawn in detail -- a broadleaf's as clumps of leaves, a poplar's tall and knobbly, a spruce's in drooping tiers -- each
// kind's shapes made from a fixed seed; on high they are real trees' pictures, their branches, leaves and needles seen
// (SLICED below). Every rider sees the same trees; their places and sizes stay the web's.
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
// from any side at twelve squares. reach: how far the tree reaches from its trunk for each metre it stands.
export const SLICED = {
  ConeGeometry: [{ file: 'spruce_a', reach: 3.166 / 16.611 }, { file: 'spruce_b', reach: 2.638 / 15.76 }],
  IcosahedronGeometry: [{ file: 'broadleaf_a', reach: 2.497 / 3.347 }, { file: 'broadleaf_b', reach: 4.282 / 7.127 }],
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
export const SIDES = 3, SLABS = 2;
// no wider than this over the web's crown: a tree stands by a road and a wall where the web's crown fits
const WIDEST = 1.3, SLAB_OFF = 0.35;
// A tree's slabs in the web's frame of its crown, its foot on the ground under it: for each side and slab a square, its
// picture's part of the sheet, and normals leaning out and up from the trunk so the whole is lit as one crown. Both
// faces of a square are drawn with the one normal (two triangles each way): seen from behind it is not dark.
export function slabs(kind, reach, turn = 0) {
  const f = FRAMES[kind];
  return slabsOf(Math.min(WIDEST, (f.foot + f.top * f.up) * reach / f.across), -f.foot / f.up, f.top, turn);
}
// the same from the ground up in any frame: wide either way from the trunk, from bottom to top
export function slabsOf(wide, bottom, top, turn = 0) {
  const position = [], uv = [], normal = [], index = [];
  for (let side = 0; side < SIDES; side++) {
    const a = side * Math.PI / SIDES + turn, way = [Math.cos(a), -Math.sin(a)], right = [-Math.sin(a), -Math.cos(a)];
    for (let slab = 0; slab < SLABS; slab++) {
      const off = wide * (1 - (2 * slab + 1) / SLABS) * 2 * SLAB_OFF, first = position.length / 3;
      [[-1, 0], [1, 0], [1, 1], [-1, 1]].forEach(([u, v]) => {
        const x = way[0] * off + right[0] * wide * u, z = way[1] * off + right[1] * wide * u;
        position.push(x, v ? top : bottom, z);
        uv.push((side + (u + 1) / 2) / SIDES, (slab + v) / SLABS);
        const out = v ? 0.6 : 1, len = Math.hypot(x / wide * out, v ? 0.9 : 0.1, z / wide * out);
        normal.push(x / wide * out / len, (v ? 0.9 : 0.1) / len, z / wide * out / len);
      });
      index.push(first, first + 1, first + 2, first, first + 2, first + 3, first, first + 2, first + 1, first, first + 3, first + 2);
    }
  }
  return { position, uv, normal, index, wide, bottom, top };
}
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
// a baked tree's leaves are their own green: the web's colour of a tree only leans it, darker or yellower
export function leaning([r, g, b], by = 0.45) {
  const most = Math.max(r, g, b, 1e-6);
  return [r, g, b].map(v => (1 - by + by * v / most) * LIGHT);
}
const LIGHT = 1.15;

// Only the trees near the camera get the detailed crowns: a city's thousands of them in detail drew 15 million
// triangles (Granfondo, 29 frames a second, 2026-12-12). The rest keep the web's own crowns and cast no shadow; who is
// near is worked out anew every REPART_M the camera moves. A baked tree is twelve squares: those stand much further.
// On high to 1200 m: at 600 m a tree was seen turning from the web's cone into a tree (the maintainer, 2026-12-13).
export const NEAR_M = 200, SLICED_M = 1200, REPART_M = 40, CUT = 0.4;
const TREE_LAMP = 2.5; // a lamp's pool's light on a tree's own colour, as the lamps' real lights had it near them

export function startTrees() {
  const THREE = window.THREE;
  let built = null, shapes = null, sliced = null, sets = [], at = null, waiting = 0, lost = false;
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
        kidsShapes[key] ||= shapeOf(slabsOf(Math.min(k.wide, k.tall * t.reach), 0, k.tall));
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
  // the baked trees, once their pictures have come: { kind: [{ shape, material, depth, reach }] }
  const bake = () => {
    const out = {};
    for (const kind of Object.keys(SLICED)) {
      out[kind] = [];
      SLICED[kind].forEach(({ file, reach }) => {
        waiting++;
        // a picture that does not come is said, and the trees stay the medium preset's crowns: waited for without end, no
        // tree was dressed at all
        // -- once: after the first loss the plain crowns are built, and no later picture, come or lost, builds them anew
        // over the same world (its trees near the camera, already moved to their crowns, were lost to the second build)
        const map = new THREE.TextureLoader().load(new URL(`./textures/trees/${file}.webp`, import.meta.url).href, () => { waiting--; if (!lost) built = null; },
          undefined, () => { waiting--; console.warn(`trees: ${file}.webp did not load, the trees keep their plain crowns`); if (!lost) { lost = true; built = null; } });
        map.anisotropy = 4;
        const material = new THREE.MeshLambertMaterial({ map, alphaTest: CUT });
        // a street lamp's light on it by how near it stands, no real light's: lit as flat squares by the lamps and by
        // the headlight's beam, each square showed as a lit rectangle in the dark (the maintainer, 2026-12-19)
        lampLit(THREE, material, { albedo: true, strength: TREE_LAMP });
        const depth = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: CUT }); // its shadow its leaves', not its squares'
        FRAMES[kind].turns.forEach(turn => out[kind].push({ shape: shapeOf(slabs(kind, reach, turn)), material, depth, reach }));
      });
    }
    return out;
  };
  appHooks.frame.push(() => {
    const high = quality() === 'high' && !lost;
    if (high && !sliced) sliced = bake();
    if (high && waiting) return; // the web's trees stand until the pictures have come
    if (built !== world) {
      // the last world's near crowns: the web frees its scenery's shapes, not their instances' buffers
      sets.forEach(({ nears }) => nears.forEach(near => near.dispose()));
      kids.splice(0).forEach(tree => tree.dispose());
      built = world; sets = []; at = null;
      if (!world || quality() === 'low' || !scenery) return; // medium and high (FR-DSK-005)
      if (high && world.fair) kidsTrees();
      shapes ||= crowns(THREE);
      const found = [];
      scenery.traverse(o => { if (o.isInstancedMesh && o.material === treeMat && shapes[o.geometry.type]) found.push(o); });
      sets = found.map(far => {
        const n = far.count, plain = far.instanceMatrix.array.slice(), kinds = high ? sliced[far.geometry.type] : shapes[far.geometry.type].map(shape => ({ shape }));
        const nears = kinds.map(({ shape, material, depth }) => {
          const near = new THREE.InstancedMesh(shape, material || far.material, n);
          if (far.instanceColor) near.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3);
          near.count = 0; near.name = 'crownsNear'; near.castShadow = true; near.receiveShadow = !material;
          if (depth) near.customDepthMaterial = depth;
          far.parent.add(near);
          return near;
        });
        far.castShadow = false;
        // a baked tree has its own trunk: the web's under it is found by where it stands, and put away with the crown
        const trunks = high ? far.parent.children.find(o => o.name === 'trunks' && o.isInstancedMesh) : null, own = new Int32Array(n).fill(-1);
        if (trunks) {
          trunks.userData.plain ||= trunks.instanceMatrix.array.slice();
          const where = new Map(), t = trunks.userData.plain;
          for (let k = 0; k < trunks.count; k++) where.set(t[16 * k + 12] + ',' + t[16 * k + 14], k);
          for (let i = 0; i < n; i++) { const k = where.get(plain[16 * i + 12] + ',' + plain[16 * i + 14]); if (k != null) own[i] = k; }
        }
        return { far, nears, plain, trunks, own, reach: high ? SLICED_M : NEAR_M, baked: high };
      });
    }
    if (!sets.length) return;
    const c = camera.position;
    if (at && Math.hypot(c.x - at.x, c.z - at.z) < REPART_M) return;
    at = { x: c.x, z: c.z };
    sets.forEach(({ far, nears, plain, trunks, own, reach, baked }) => {
      const fm = far.instanceMatrix.array, filled = nears.map(() => 0), tm = trunks && trunks.instanceMatrix.array, tp = trunks && trunks.userData.plain;
      for (let i = 0; i < far.count; i++) {
        const x = plain[16 * i + 12], z = plain[16 * i + 14], dx = x - at.x, dz = z - at.z, row = plain.subarray(16 * i, 16 * i + 16), k = own[i];
        const close = dx * dx + dz * dz < reach * reach;
        if (close) {
          const which = crownOf(x, z, nears.length), near = nears[which], put = filled[which]++;
          near.instanceMatrix.array.set(row, 16 * put);
          if (near.instanceColor) {
            const tint = far.instanceColor.array.subarray(3 * i, 3 * i + 3);
            near.instanceColor.array.set(baked ? leaning(tint) : tint, 3 * put);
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
        near.count = filled[which];
        if (!filled[which]) return; // none to send: a range of none is read by WebGL 2 as the whole buffer (review)
        near.instanceMatrix.clearUpdateRanges(); near.instanceMatrix.addUpdateRange(0, 16 * filled[which]); near.instanceMatrix.needsUpdate = true;
        if (near.instanceColor) { near.instanceColor.clearUpdateRanges(); near.instanceColor.addUpdateRange(0, 3 * filled[which]); near.instanceColor.needsUpdate = true; }
        near.computeBoundingSphere();
      });
    });
  });
}
