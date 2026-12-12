// Trees on medium and high (issue #618, FR-DSK-005, T041): the web's trees where they stand, their crowns drawn in
// detail -- a broadleaf's as clumps of leaves, a poplar's tall and knobbly, a spruce's in drooping tiers -- each kind
// one shape made from a fixed seed, so every rider sees the same trees. Their places, sizes and colours stay the web's.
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

// Only the trees near the camera get the detailed crowns: a city's thousands of them in detail drew 15 million
// triangles (Granfondo, 29 frames a second, 2026-12-12). The rest keep the web's own crowns and cast no shadow; who is
// near is worked out anew every REPART_M the camera moves
const NEAR_M = 200, REPART_M = 40;

export function startTrees() {
  const THREE = window.THREE;
  let built = null, shapes = null, sets = [], at = null;
  appHooks.frame.push(() => {
    if (built !== world) {
      // the last world's near crowns: the web frees its scenery's shapes, not their instances' buffers
      sets.forEach(({ nears }) => nears.forEach(near => near.dispose()));
      built = world; sets = []; at = null;
      if (!world || quality() === 'low' || !scenery) return; // medium and high (FR-DSK-005)
      shapes ||= crowns(THREE);
      const found = [];
      scenery.traverse(o => { if (o.isInstancedMesh && o.material === treeMat && shapes[o.geometry.type]) found.push(o); });
      sets = found.map(far => {
        const n = far.count, plain = far.instanceMatrix.array.slice();
        const nears = shapes[far.geometry.type].map(shape => {
          const near = new THREE.InstancedMesh(shape, far.material, n);
          if (far.instanceColor) near.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(n * 3), 3);
          near.count = 0; near.name = 'crownsNear'; near.castShadow = near.receiveShadow = true;
          far.parent.add(near);
          return near;
        });
        far.castShadow = false;
        return { far, nears, plain };
      });
    }
    if (!sets.length) return;
    const c = camera.position;
    if (at && Math.hypot(c.x - at.x, c.z - at.z) < REPART_M) return;
    at = { x: c.x, z: c.z };
    sets.forEach(({ far, nears, plain }) => {
      const fm = far.instanceMatrix.array, filled = nears.map(() => 0);
      for (let i = 0; i < far.count; i++) {
        const x = plain[16 * i + 12], z = plain[16 * i + 14], dx = x - at.x, dz = z - at.z, row = plain.subarray(16 * i, 16 * i + 16);
        if (dx * dx + dz * dz < NEAR_M * NEAR_M) {
          const which = crownOf(x, z, nears.length), near = nears[which], k = filled[which]++;
          near.instanceMatrix.array.set(row, 16 * k);
          if (near.instanceColor) near.instanceColor.array.set(far.instanceColor.array.subarray(3 * i, 3 * i + 3), 3 * k);
          fm.fill(0, 16 * i, 16 * i + 16); // drawn near instead: a zero scale here
        } else fm.set(row, 16 * i);
      }
      far.instanceMatrix.needsUpdate = true;
      nears.forEach((near, which) => {
        near.count = filled[which]; near.instanceMatrix.needsUpdate = true;
        if (near.instanceColor) near.instanceColor.needsUpdate = true;
        near.computeBoundingSphere();
      });
    });
  });
}
