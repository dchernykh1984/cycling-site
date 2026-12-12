// A mountain road's stones and snow on medium and high (issue #618, T045): where the web paints the land one brown,
// then one white (js/world.js ROCK_FROM_M, SNOW_FROM_M), boulders and scree lie on it, thicker with the height, and
// drifts of snow from some way under the snow line, as the maintainer's photos of the way to the Cosmostation show: grey
// fields of stones, big boulders by the road, snow lying in patches before it lies whole, stones through it above. Laid
// by a seed of the route's own: the same for every rider. Their places and sizes are a guess from the photos.
const STEP_M = 14, REACH_M = 130, FAR_M = 480, CLEAR_M = 4.5, DRIFTS_UNDER_M = 260;
const ROCK_TINTS = [0xa39f97, 0x8f897f, 0xb0a99d, 0x857f76, 0x9b9184], SNOW = 0xf2f5f8, SKY_FILL = 0x3c4654;
// by a spot of the road, on each side: so many beside it (within NEAR_M), so many up the slope
const PER_SPOT = { medium: [16, 12], high: [40, 30] }, NEAR_M = 26;

// how thick the stones and the drifts lie at a height, each 0 to 1: stones from where the grass thins, fewer where the
// snow lies whole (they stand through it); drifts from under the snow line, whole above it
export function sharesAt(y, { rockFrom, rockWhole, snowFrom, snowWhole }) {
  const clamp01 = v => Math.min(1, Math.max(0, v));
  const snow = clamp01((y - (snowFrom - DRIFTS_UNDER_M)) / (snowWhole - (snowFrom - DRIFTS_UNDER_M)));
  return { rock: clamp01((y - rockFrom) / (rockWhole - rockFrom)) * (1 - 0.65 * clamp01((y - snowFrom) / (snowWhole - snowFrom))), drift: snow };
}

// a stone: a ball of flat faces pushed in and out by its own seed, wider than tall; next() gives 0 to 1
export function stoneShape(THREE, next, detail = 1) {
  const ball = new THREE.IcosahedronGeometry(1, detail), at = ball.attributes.position, moved = new Map();
  for (let i = 0; i < at.count; i++) {
    const key = [at.getX(i), at.getY(i), at.getZ(i)].map(v => v.toFixed(3)).join();
    if (!moved.has(key)) moved.set(key, 0.72 + 0.5 * next());
    const k = moved.get(key);
    at.setXYZ(i, at.getX(i) * k, at.getY(i) * k * 0.72, at.getZ(i) * k);
  }
  ball.computeVertexNormals(); // its faces flat: the ball's points are not shared between them
  return ball;
}

// the land as it is drawn (js/world.js groundOf, the land's own grid): its plane between the grid's points lies metres off
// the shape terrainH gives, and a stone set by that one hung in the air
export function drawnLand(land) {
  const grid = landGrid(land), at = land.geometry.attributes.position;
  return grid && groundOf(at, grid.x0, grid.z0, grid.x1, grid.z1, grid.nx, grid.nz);
}
// the land's grid: its corners and how many cells it has each way, or null when it is no even grid
export function landGrid(land) {
  const at = land.geometry.attributes.position;
  let row = 1;
  while (row < at.count && at.getZ(row) === at.getZ(0)) row++;
  if (row < 2 || at.count % row) return null;
  return { x0: at.getX(0), z0: at.getZ(0), x1: at.getX(row - 1), z1: at.getZ(at.count - 1), nx: row - 1, nz: at.count / row - 1 };
}
// the top of a mesh over a point (js/world.js surfaceOf): (x, z) => its height there, or null where it does not reach
export function topOf(mesh) {
  const g = mesh.geometry, at = g.attributes.position;
  return surfaceOf(at.array, g.index ? g.index.array : Array.from({ length: at.count }, (_, i) => i));
}
// how far a thing's middle keeps from the road's middle: the road's half, the clear strip and the thing's own reach --
// a stone's radius by the most its shape stands out (stoneShape), a drift's by its longer half
export const STONE_OUT = 1.22;
export const keepOff = (half, reach) => half + CLEAR_M + reach;
// stones lie in fields, not evenly: how thick here, 0.1 to 1, the same for every rider
export const fieldAt = (x, z) => 0.1 + 0.9 * (0.5 + 0.5 * Math.sin(x / 41 + 1.3) * Math.cos(z / 57 - 0.4)) * (0.6 + 0.4 * Math.sin((x + z) / 19));

export function startRocks() {
  const THREE = window.THREE;
  if (quality() === 'low') return { count: () => 0 };
  let built = null, count = 0;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world; count = 0;
    if (!world || !world.T || world.fair || !scenery) return;
    const laid = lay(world.T);
    if (laid) { scenery.add(laid.group); count = laid.count; }
  });

  function lay(T) {
    const limits = { rockFrom: ROCK_FROM_M, rockWhole: ROCK_WHOLE_M, snowFrom: SNOW_FROM_M, snowWhole: SNOW_WHOLE_M };
    let land = null, fills = null; scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && o.name === 'fills') fills = o; });
    const drawn = (land && drawnLand(land)) || ((x, z) => terrainH(T, x, z)), slopes = fills && topOf(fills);
    // by the road its banks and cuttings lie over the land (js/world.js addFills): a stone stands on whichever is on top
    const ground = (x, z) => { const y = drawn(x, z), over = slopes ? slopes(x, z) : null; return over != null && over > y ? over : y; };
    const next = rng(Math.round(T.L) * 31 + 7), o = {}, seen = new Set();
    const roads = roadsNear(T, T.route.roads), wet = wetAt(T);
    const small = [], big = [], domes = [];
    const half = (T.route.width || 8) / 2, [beside, beyond] = PER_SPOT[quality()] || PER_SPOT.medium, per = beside + beyond;
    for (let s = 0; s < T.L; s += STEP_M) {
      sampleAt(T, s, o);
      if (o.y < limits.rockFrom - 150) continue;
      // a road ridden out and back is one road: its land strewn once
      const cell = Math.round(o.x / STEP_M) + ',' + Math.round(o.z / STEP_M);
      if (seen.has(cell)) continue;
      seen.add(cell);
      for (const side of [-1, 1]) {
        for (let k = 0; k < per + 1; k++) {
          const far = k === per; // one a spot far up the slope, large: an outcrop or a patch of snow seen across the valley
          const off = far ? REACH_M + next() * (FAR_M - REACH_M) : k < beside ? half + CLEAR_M + next() * NEAR_M : half + CLEAR_M + NEAR_M + next() ** 1.5 * (REACH_M - NEAR_M);
          const along = (next() - 0.5) * STEP_M, pick = next(), size = next(), turn = next() * Math.PI * 2, kind = next(), tint = Math.floor(next() * ROCK_TINTS.length);
          const x = o.x + o.rx * off * side + o.rz * along, z = o.z + o.rz * off * side - o.rx * along;
          const stone = kind < (far ? 0.5 : 0.8);
          // most are scree, some as big as a wheel, a few boulders taller than a rider; far up the slope, outcrops; snow
          // in patches under the snow line, low swells where it lies whole
          const r = !stone ? (far ? 12 + 22 * size : 1.8 + 5 * size) : far ? 4 + 7 * size : size < 0.86 ? 0.14 + 0.5 * size : size < 0.985 ? 0.6 + 8 * (size - 0.86) : 1.8 + 60 * (size - 0.985);
          const reach = stone ? r * STONE_OUT : r;
          // off the road by its own size -- this stretch's and any other's, a serpentine's next bend --, off the roads
          // that meet it, out of the water
          if (routeGap(T, x, z) < keepOff(half, reach) || roads(x, z, reach + 1) || wet(x, z)) continue;
          const y = ground(x, z), share = sharesAt(y, limits);
          if (stone) {
            if (pick >= share.rock * (far ? 0.7 : fieldAt(x, z))) continue;
            (r < 0.6 ? small : big).push({ x, y, z, r, turn, tint });
          } else if (pick < share.drift * (share.drift > 0.97 ? 0.25 : 1)) {
            domes.push({ x, y, z, r, turn, n: slopeOf(ground, x, z) });
          }
        }
      }
    }
    if (!small.length && !big.length && !domes.length) return null;
    const group = new THREE.Group(); group.name = 'stones';
    const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color(), spin = new THREE.Quaternion();
    const stone = new THREE.MeshLambertMaterial({ flatShading: true }), lit = quality() === 'high';
    // scree of twenty faces, boulders of eighty: thousands of the first cost what hundreds of the second do
    [[small, 0, 3], [big, 1, 4]].forEach(([list, detail, kinds]) => {
      for (let n = 0; n < kinds; n++) {
        const mine = list.filter((_, i) => i % kinds === n);
        if (!mine.length) continue;
        const mesh = new THREE.InstancedMesh(stoneShape(THREE, next, detail), stone, mine.length);
        mine.forEach((r, i) => {
          // sunk a third into the land
          mesh.setMatrixAt(i, M.compose(P.set(r.x, r.y + r.r * 0.12, r.z), Q.setFromAxisAngle(up, r.turn), S.setScalar(r.r)));
          mesh.setColorAt(i, tint.set(ROCK_TINTS[r.tint]));
        });
        mesh.name = 'stones'; mesh.castShadow = lit && detail === 1; mesh.receiveShadow = lit; mesh.frustumCulled = false;
        group.add(mesh);
      }
    });
    if (domes.length) {
      // a drift: a low dome lying along the slope, the sky's blue in its shade (the material's emissive), as the snow banks'
      const dome = new THREE.SphereGeometry(1, 14, 5, 0, Math.PI * 2, 0, Math.PI / 2), snow = new THREE.MeshLambertMaterial({ color: SNOW, emissive: SKY_FILL, emissiveIntensity: 0.3 });
      const mesh = new THREE.InstancedMesh(dome, snow, domes.length);
      domes.forEach((d, i) => {
        Q.setFromUnitVectors(up, d.n).multiply(spin.setFromAxisAngle(up, d.turn));
        // its rim under the land all round, on a slope too
        mesh.setMatrixAt(i, M.compose(P.set(d.x, d.y - 0.1 * d.r * 0.2 - 0.05, d.z).addScaledVector(d.n, -0.04 * d.r), Q, S.set(d.r, Math.min(1.4, d.r * 0.2), d.r * 0.62)));
      });
      mesh.name = 'drifts'; mesh.receiveShadow = lit; mesh.frustumCulled = false;
      group.add(mesh);
    }
    return { group, count: small.length + big.length + domes.length };
  }
  // which way the land faces at a point: up, leant with its slope
  function slopeOf(ground, x, z) {
    const d = 2;
    return new THREE.Vector3(ground(x - d, z) - ground(x + d, z), 2 * d, ground(x, z - d) - ground(x, z + d)).normalize();
  }
  return { count: () => count };
}
