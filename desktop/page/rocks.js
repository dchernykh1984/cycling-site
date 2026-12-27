// A mountain road's stones and snow on medium and high (issue #618, T045): where the web paints the land one brown,
// then one white (js/world.js ROCK_FROM_M, SNOW_FROM_M), boulders and scree lie on it, thicker with the height, and
// drifts of snow from some way under the snow line, as the maintainer's photos of the way to the Cosmostation show: grey
// fields of stones, big boulders by the road, snow lying in patches before it lies whole, stones through it above. Laid
// by a seed of the route's own: the same for every rider. Their places and sizes are a guess from the photos.
const STEP_M = 14, REACH_M = 130, FAR_M = 480, CLEAR_M = 4.5, DRIFTS_UNDER_M = 260, STRETCH_M = 500, SEEN_M = 3000;
const ROCK_TINTS = [0xa39f97, 0x8f897f, 0xb0a99d, 0x857f76, 0x9b9184], SNOW = 0xf2f5f8, SKY_FILL = 0x3c4654;
// by a spot of the road, on each side: so many beside it (within NEAR_M), so many up the slope
const PER_SPOT = { medium: [16, 12], high: [40, 30] }, NEAR_M = 26, BOULDER = 0.6;
// none past the land's edge: it is drawn 1.6 km beyond the route (js/world.js), a stone further out hung in the air
const EDGE_M = 1500;
// how far up the slope a spot's far stones -- outcrops, patches of snow, seen across the valley -- lie: one from
// REACH_M to FAR_M, as on the web's scale, and on past it `wide` times as far (appHooks.wide, the maintainer,
// 2026-12-18), short of the land's edge, OUTER_THICK as thick there. The scree near the road stays as it is.
export function bands(wide, thick = OUTER_THICK) {
  const far = Math.max(FAR_M, Math.min(FAR_M * wide, EDGE_M));
  return { far, past: Math.round(thick * (far - FAR_M) / (FAR_M - REACH_M)) };
}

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

// how much deeper than on the level a stone r in size lies where the land falls away under it, a slope's or a bank's
// edge: past the third of it sunk already. A boulder where that is steeper than the web's own lie on (js/roadside.js
// ROCK_LIES), 45 degrees, lies nowhere (null): above Big Almaty Lake they hung in the air over the road (review, 2026-12-26)
export function sunkBy(ground, x, y, z, r) {
  const d = 0.7 * r, fall = y - Math.min(ground(x + d, z), ground(x - d, z), ground(x, z + d), ground(x, z - d));
  return r >= BOULDER && fall > d ? null : Math.max(0, fall - 0.35 * r);
}

// the land as it is drawn (js/world.js groundOf, the land's own grid): its plane between the grid's points lies metres off
// the shape terrainH gives, and a stone set by that one hung in the air
export function drawnLand(land) {
  if (land.userData.ground) return land.userData.ground; // a land cut finer by its road (js/land.js)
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
// the ground as drawn at a point, (x, z) => its height: the land, or the fills by the road -- its banks and cuttings
// (js/world.js addFills) -- where they lie over it; the land's own shape where the land is no even grid
export function drawnGround(T) {
  let land = null, fills = null;
  scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && o.name === 'fills') fills = o; });
  const drawn = (land && drawnLand(land)) || ((x, z) => terrainH(T, x, z)), slopes = fills && topOf(fills);
  return (x, z) => { const y = drawn(x, z), over = slopes ? slopes(x, z) : null; return over != null && over > y ? over : y; };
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
// a drift's height by its half-width: a fifth of it, and a wide patch far up the slope four metres at most
export const driftHeight = r => Math.min(4, Math.max(0.3, r * 0.2));
// How much lower a drift lies so all its rim is under the land: laid along the slope at its middle, on land that bends
// its rim stood off the slope, up to 9 m on the Cosmostation's descent, and the hollow dome was seen through from under
// it (review, 2026-12-18). rim: the rim's points' heights over the land under each, a point a metre of it; null where
// it would have to sink
// past most of its height -- such a spot gets no drift.
export const RIM_UNDER_M = 0.05;
export function rimDrop(rim, high) {
  const drop = Math.max(0, Math.max(...rim) + RIM_UNDER_M);
  return drop > high * 0.6 ? null : drop;
}
// A route that says where its snow lies has it drawn on its slopes (soil.js, land.snow): there a drift lies by the road
// alone and where the land is all but level -- on a steep slope, and far up one, each stood out as a white oval.
// up: how far the land there faces up, 1 where it is level
const LEVEL = 0.95;
export const driftLies = (up, far, drawn) => !drawn || (!far && up > LEVEL);
// stones lie in fields, not evenly: how thick here, 0.1 to 1, the same for every rider
export const fieldAt = (x, z) => 0.1 + 0.9 * (0.5 + 0.5 * Math.sin(x / 41 + 1.3) * Math.cos(z / 57 - 0.4)) * (0.6 + 0.4 * Math.sin((x + z) / 19));

export function startRocks() {
  const THREE = window.THREE;
  if (quality() === 'low') return { count: () => 0 };
  let built = null, count = 0, stretches = [], looked = 0;
  appHooks.frame.push(() => {
    if (built !== world) {
      // the last world's instances freed: the web frees its scenery's shapes and materials, not their instances' buffers
      stretches.forEach(g => g.traverse(o => { if (o.isInstancedMesh) o.dispose(); }));
      built = world; count = 0; stretches = [];
      if (!world || !world.T || world.fair || !scenery) return;
      const laid = lay(world.T);
      if (laid) { scenery.add(laid.group); count = laid.count; stretches = laid.group.children; }
    }
    // a stretch far from the camera is not drawn at all: at the climb's foot its top's stones cost nothing
    if (!stretches.length || Date.now() - looked < 1000) return;
    looked = Date.now();
    for (const g of stretches) g.visible = g.userData.at.distanceTo(camera.position) < SEEN_M;
  });

  function lay(T) {
    const limits = { rockFrom: ROCK_FROM_M, rockWhole: ROCK_WHOLE_M, snowFrom: SNOW_FROM_M, snowWhole: SNOW_WHOLE_M };
    // by the road its banks and cuttings lie over the land (js/world.js addFills): a stone stands on whichever is on top
    const ground = drawnGround(T);
    const next = rng(Math.round(T.L) * 31 + 7), o = {}, seen = new Set();
    const roads = roadsNear(T, T.route.roads), wet = wetAt(T);
    const parts = new Map(); // a stretch of the road's stones and drifts, STRETCH_M of it, by its number
    const part = s0 => { const k = Math.floor(s0 / STRETCH_M); if (!parts.has(k)) parts.set(k, { small: [], big: [], domes: [] }); return parts.get(k); };
    const drawn = !!(T.route.land && T.route.land.snow);
    const half = (T.route.width || 8) / 2, [beside, beyond] = PER_SPOT[quality()] || PER_SPOT.medium, per = beside + beyond;
    const { far: farM, past } = bands(appHooks.wide || 1);
    for (let s = 0; s < T.L; s += STEP_M) {
      sampleAt(T, s, o);
      if (o.y < limits.rockFrom - 150) continue;
      // a road ridden out and back is one road, its land strewn once: the web's own mark of a stretch ridden again
      // (T.again), and a place met twice at any rate
      if (T.again && T.again[Math.min(T.N - 1, Math.round(s / T.L * (T.N - 1)))]) continue;
      const cell = Math.round(o.x / STEP_M) + ',' + Math.round(o.z / STEP_M);
      if (seen.has(cell)) continue;
      seen.add(cell);
      const { small, big, domes } = part(s);
      for (const side of [-1, 1]) {
        for (let k = 0; k < per + 1 + past; k++) {
          const far = k >= per; // one a spot far up the slope, large: an outcrop or a patch of snow seen across the valley
          const off = k > per ? FAR_M + next() * (farM - FAR_M) : far ? REACH_M + next() * (FAR_M - REACH_M) : k < beside ? half + CLEAR_M + next() * NEAR_M : half + CLEAR_M + NEAR_M + next() ** 1.5 * (REACH_M - NEAR_M);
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
          // what is meant for up the slope no nearer any bend of the road than there: by a serpentine's next bend a patch of
          // snow 30 m across lay on the shoulder's slope (review, 2026-12-19) and outcrops as big as a house stood at the
          // roadside, where the maintainer's film of the way down has none (2026-12-28)
          if (far && routeGap(T, x, z) < half + (k > per ? FAR_M : REACH_M)) continue;
          const y = ground(x, z), share = sharesAt(y, limits);
          if (stone) {
            if (pick >= share.rock * (far ? 0.7 : fieldAt(x, z))) continue;
            const sunk = sunkBy(ground, x, y, z, r);
            if (sunk !== null) (r < BOULDER ? small : big).push({ x, y: y - sunk, z, r, turn, tint });
          } else if (pick < share.drift * (share.drift > 0.97 ? 0.25 : 1)) {
            const n = slopeOf(ground, x, z);
            if (driftLies(n.y, far, drawn)) domes.push({ x, y, z, r, turn, n });
          }
        }
      }
    }
    if (!parts.size) return null;
    const group = new THREE.Group(); group.name = 'stones';
    const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color(), spin = new THREE.Quaternion();
    const stone = new THREE.MeshLambertMaterial({ flatShading: true }), lit = quality() === 'high';
    // scree of twenty faces, boulders of eighty: thousands of the first cost what hundreds of the second do
    const shapes = [[0, 3], [1, 4]].map(([detail, kinds]) => Array.from({ length: kinds }, () => stoneShape(THREE, next, detail)));
    // a drift: a low dome lying along the slope, the sky's blue in its shade (the material's emissive), as the snow banks'
    const dome = new THREE.SphereGeometry(1, 14, 5, 0, Math.PI * 2, 0, Math.PI / 2), snow = new THREE.MeshLambertMaterial({ color: SNOW, emissive: SKY_FILL, emissiveIntensity: 0.3 });
    let total = 0;
    parts.forEach(({ small, big, domes }) => {
      const stretch = new THREE.Group(), box = new THREE.Box3();
      [small, big].forEach((list, size) => shapes[size].forEach((shape, n) => {
        const mine = list.filter((_, i) => i % shapes[size].length === n);
        if (!mine.length) return;
        const mesh = new THREE.InstancedMesh(shape, stone, mine.length);
        mine.forEach((r, i) => {
          // sunk a third into the land
          mesh.setMatrixAt(i, M.compose(P.set(r.x, r.y + r.r * 0.12, r.z), Q.setFromAxisAngle(up, r.turn), S.setScalar(r.r)));
          mesh.setColorAt(i, tint.set(ROCK_TINTS[r.tint])); box.expandByPoint(P);
        });
        mesh.name = 'stones'; mesh.castShadow = lit && size === 1; mesh.receiveShadow = lit; mesh.computeBoundingSphere();
        stretch.add(mesh);
      }));
      // each drift as high as a fifth of its width, a wide patch no higher than a rider's knee by much, laid along the
      // slope and lowered till its whole rim is under the land (rimDrop): a spot whose land bends too much gets none
      const laid = [], rim = new THREE.Vector3();
      domes.forEach(d => {
        Q.setFromUnitVectors(up, d.n).multiply(spin.setFromAxisAngle(up, d.turn));
        const high = driftHeight(d.r);
        S.set(d.r, high, d.r * 0.62); P.set(d.x, d.y, d.z).addScaledVector(d.n, -0.3 * high);
        const over = [];
        // a point a metre of the rim, 24 at least: 24 alone missed the land's creases -- its grid's edges, the land sunk
        // under the road -- and a rim stood 0.4 m over one (review)
        const points = Math.max(24, Math.ceil(2 * Math.PI * d.r));
        for (let k = 0; k < points; k++) {
          const a = k / points * Math.PI * 2;
          rim.set(Math.cos(a), 0, Math.sin(a)).multiply(S).applyQuaternion(Q).add(P);
          over.push(rim.y - ground(rim.x, rim.z));
        }
        const drop = rimDrop(over, high);
        if (drop !== null) laid.push(M.clone().compose(P.clone().setY(P.y - drop), Q.clone(), S.clone()));
      });
      if (laid.length) {
        const mesh = new THREE.InstancedMesh(dome, snow, laid.length);
        laid.forEach((m, i) => { mesh.setMatrixAt(i, m); box.expandByPoint(P.setFromMatrixPosition(m)); });
        mesh.name = 'drifts'; mesh.receiveShadow = lit; mesh.computeBoundingSphere();
        stretch.add(mesh);
      }
      if (!stretch.children.length) return;
      stretch.userData.at = box.getCenter(new THREE.Vector3());
      group.add(stretch); total += small.length + big.length + domes.length;
    });
    return total ? { group, count: total } : null;
  }
  // which way the land faces at a point: up, leant with its slope
  function slopeOf(ground, x, z) {
    const d = 2;
    return new THREE.Vector3(ground(x - d, z) - ground(x + d, z), 2 * d, ground(x, z - d) - ground(x, z + d)).normalize();
  }
  return { count: () => count };
}
