// The land's cover on medium and high (issue #618, T042): where the web's land is one flat colour, a lawn of grass
// tufts with a flower here and there on a mountain's green land, low withered grass on the steppe, and on a kids' map
// grass on its meadows and a darker floor under its woods. Each tuft stands in its place by the place itself: the
// same for every rider and on every pass. Off the road and its shoulders, the roads that meet it, the water and a
// sight's ground; a town's ground keeps the web's (its green lies under yards and cross streets alike).
// Drawn in rings round the camera, reaching far ahead of it and a little behind: thick tufts near, wider and fewer
// further out, where they read as the land's texture -- each ring laid again as the camera moves on its own measure.
import { drawnLand, landGrid, topOf } from './rocks.js';

const SHOULDER_M = 2.5, CLEAR_M = 0.4, BLADES = 6, BEHIND = 0.4;
const TURNED = Math.cos(35 * Math.PI / 180); // the camera turned this far from where a ring was laid: laid anew
// a kids' road's verge is grass itself: its cover comes up to the road's own edge
const FAIR_CLEAR_M = 0.5;
// a ring: its cells' size, how far ahead it reaches, how far the camera moves before it is laid again, its tufts' size
// and whether flowers stand in it
export const RINGS = {
  medium: [{ cell: 0.6, reach: 20, move: 4, size: 1, flowers: true }, { cell: 1.4, reach: 60, move: 10, size: 2.1 }],
  high: [{ cell: 0.5, reach: 26, move: 4, size: 1, flowers: true }, { cell: 1.1, reach: 75, move: 9, size: 2, flowers: true }, { cell: 2.4, reach: 190, move: 22, size: 3.8 }],
};

// a number 0 to 1 that belongs to a cell of the land: the same on every computer
export function cellRandom(i, j, salt = 0) {
  let h = (Math.imul(i, 374761393) + Math.imul(j, 668265263) + Math.imul(salt + 1, 2147483647)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
// how green a colour of the land is, 0 to 1: green leading red and blue, and not pale (snow, sand); grass grows as
// thick as this
export function greenOf(r, g, b) {
  if (r + g + b >= 1.9) return 0;
  return Math.min(1, Math.max(0, Math.min((g - r * 1.04) / (g * 0.12 + 1e-9), (g - b * 1.1) / (g * 0.12 + 1e-9))));
}
export const isGrass = (r, g, b) => greenOf(r, g, b) > 0;
// how near the route's points lie to a place, by the route's own grid (js/track.js routeGap's): Infinity when none is
// within a cell of it -- the cover asks only whether the road is by, and routeGap's answer for far places costs a
// walk of the whole route
export function gapNear(grid, cell, X, Z, x, z) {
  const cx = Math.floor(x / cell), cz = Math.floor(z / cell);
  let best = Infinity;
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const i of grid.get((cx + a) + ',' + (cz + b)) || []) best = Math.min(best, Math.hypot(X[i] - x, Z[i] - z));
  return best;
}
// how far a place counts as being from the camera: its distance ahead of it, and more than its distance behind and
// beside -- the rings reach their whole length down the road the rider looks along, BEHIND of it at the rider's back
export function reachOf(dx, dz, fx, fz) {
  const d = Math.hypot(dx, dz);
  if (!d) return 0;
  const ahead = (dx * fx + dz * fz) / d; // 1 straight ahead, -1 behind
  return d / (BEHIND + (1 - BEHIND) * (0.5 + 0.5 * ahead));
}
// what grows on a land of this colour: { grow: how thick, 0 to 1; tint: the tufts' colour; tall: [least, most] metres;
// flowers: the share of tufts with a flower by them } -- or null where nothing does.
//   a mountain's land ('gorge'): a lawn on its green, as thick as it is green;
//   the steppe: low withered grass on all of it, paler and yellower than the land;
//   a kids' map: a lawn on its green, a low dark floor under its woods (a dark land), nothing on sand, snow or sweets
export function coverOf(kind, [r, g, b]) {
  const green = greenOf(r, g, b), sum = r + g + b;
  // the steppe's own colour a shade darker and greyer: withered, not sown
  if (kind === 'steppe') return sum >= 1.9 ? null : { grow: 0.5, tint: [r * 0.9, g * 0.88, b * 0.84], tall: [0.1, 0.19], flowers: 0.004 };
  if (kind === 'fair' && !green) {
    // under a wood: the land dark and no brighter in red than a tree's shade
    return sum < 0.75 && r < 0.36 ? { grow: 0.45, tint: [r * 1.25 + 0.02, g * 1.3 + 0.03, b * 1.1], tall: [0.12, 0.26], flowers: 0 } : null;
  }
  if (!green) return null;
  // a wood's floor on a kids' map (its green dark): lower, with hardly a flower
  if (kind === 'fair' && sum < 0.8) return { grow: 0.8 * green, tint: [r * 1.1, g * 1.12, b], tall: [0.14, 0.24], flowers: 0.006 };
  return { grow: 0.85 * green, tint: [r * 1.06, g * 1.1, b * 0.92], tall: [0.22, 0.3], flowers: kind === 'fair' ? 0.05 : 0.025 };
}
// a flower's colour by its place: daisies most, some yellow, a few violet
export const FLOWERS = [0xf6f4ea, 0xf6f4ea, 0xf2d23c, 0xf2d23c, 0xa87ad8];

export function startGrass() {
  const THREE = window.THREE, rings = RINGS[quality()];
  if (!rings) return { count: () => 0 };
  // a tuft: a few blades from one foot, each a narrow leaf leaning its own way, darker at the foot
  const tuft = (() => {
    const P = [], C = [], next = rng(11);
    for (let k = 0; k < BLADES; k++) {
      const a = k / BLADES * Math.PI + next() * 0.6, lean = 0.15 + next() * 0.35, tall = 0.8 + next() * 0.3, w = 0.07;
      const cx = Math.cos(a), cz = Math.sin(a), tip = [cz * lean, tall, -cx * lean];
      // each leaf twice, facing either way: drawn from both sides with one light on both (a two-sided material turns
      // the back's light away, and half the tufts stood black)
      P.push(-cx * w, 0, -cz * w, cx * w, 0, cz * w, tip[0], tip[1], tip[2], cx * w, 0, cz * w, -cx * w, 0, -cz * w, tip[0], tip[1], tip[2]);
      for (let face = 0; face < 2; face++) C.push(0.84, 0.86, 0.78, 0.84, 0.86, 0.78, 1.06, 1.1, 0.94);
    }
    return lit(P, C);
  })();
  // a flower: a thin stem and a head of six petals lying open to the sky, its heart a shade darker
  const flower = (() => {
    const P = [], C = [], stem = [0.36, 0.5, 0.26];
    P.push(-0.012, 0, 0, 0.012, 0, 0, 0, 1, 0, 0.012, 0, 0, -0.012, 0, 0, 0, 1, 0);
    for (let k = 0; k < 6; k++) C.push(...stem);
    for (let k = 0; k < 6; k++) {
      const a0 = k / 6 * Math.PI * 2, a1 = (k + 1) / 6 * Math.PI * 2, r = 0.2;
      P.push(0, 1, 0, Math.cos(a0) * r, 1.02, Math.sin(a0) * r, Math.cos(a1) * r, 1.02, Math.sin(a1) * r, 0, 1, 0, Math.cos(a1) * r, 1.02, Math.sin(a1) * r, Math.cos(a0) * r, 1.02, Math.sin(a0) * r);
      for (let face = 0; face < 2; face++) C.push(0.72, 0.6, 0.3, 1, 1, 1, 1, 1, 1);
    }
    return lit(P, C);
  })();
  // lit as the land under it is: its leaves' own faces, edge on to the sun, stood black on a bright slope
  function lit(P, C) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(Array.from({ length: P.length / 3 }, () => [0, 1, 0]).flat(), 3));
    return g;
  }
  const wind = { value: 0 }, swaying = () => {
    const m = new THREE.MeshLambertMaterial({ vertexColors: true });
    m.onBeforeCompile = shader => {
      shader.uniforms.grassWind = wind;
      // the blade's top swings with the wind, its foot stands: by its height in the tuft
      shader.vertexShader = 'uniform float grassWind;\n' + shader.vertexShader.replace('#include <begin_vertex>',
        '#include <begin_vertex>\n\t#ifdef USE_INSTANCING\n\tfloat sway = sin(grassWind + instanceMatrix[3][0] * 0.7 + instanceMatrix[3][2] * 0.9) * 0.16 * position.y;\n\ttransformed.x += sway; transformed.z += sway * 0.6;\n\t#endif');
    };
    m.customProgramCacheKey = () => 'grass-wind';
    return m;
  };
  const blades = swaying(), petals = swaying();
  let built = null, laid = [], kind = null, ground = null, grid = null, colours = null, count = 0, roads = null, wet = null, sights = [], ponds = [];
  const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color(), look = new THREE.Vector3(), ahead = new THREE.Vector3();

  // the land's own colour at a point, between its grid's corners as the land itself is painted: taken from the nearest
  // corner, the grass ended along the grid's straight lines where the land's green fades
  const landColour = (x, z) => {
    const fx = (x - grid.x0) / (grid.x1 - grid.x0) * grid.nx, fz = (z - grid.z0) / (grid.z1 - grid.z0) * grid.nz;
    if (!(fx >= 0 && fz >= 0 && fx <= grid.nx && fz <= grid.nz)) return null;
    const i = Math.min(grid.nx - 1, Math.floor(fx)), j = Math.min(grid.nz - 1, Math.floor(fz)), u = fx - i, v = fz - j, w = grid.nx + 1;
    const at = (n, k) => (k === 0 ? colours.getX(n) : k === 1 ? colours.getY(n) : colours.getZ(n));
    return [0, 1, 2].map(k => (at(i + w * j, k) * (1 - u) + at(i + 1 + w * j, k) * u) * (1 - v) + (at(i + w * (j + 1), k) * (1 - u) + at(i + 1 + w * (j + 1), k) * u) * v);
  };
  // one ring's tufts, and its flowers, laid round where the camera stands and looks
  function lay(T, n) {
    const ring = rings[n], inner = n ? rings[n - 1].reach : 0, last = n === rings.length - 1, { mesh, blooms } = laid[n], most = mesh.instanceMatrix.count;
    const cam = camera.position, half = (T.route.width || 8) / 2, c = ring.cell, salt = n * 10, clear = kind === 'fair' ? FAIR_CLEAR_M : SHOULDER_M + CLEAR_M;
    camera.getWorldDirection(look); look.y = 0; if (look.lengthSq() < 1e-6) look.set(0, 0, 1); look.normalize();
    const i0 = Math.floor((cam.x - ring.reach) / c), i1 = Math.ceil((cam.x + ring.reach) / c), j0 = Math.floor((cam.z - ring.reach) / c), j1 = Math.ceil((cam.z + ring.reach) / c);
    let k = 0, f = 0;
    for (let i = i0; i < i1 && k < most; i++) for (let j = j0; j < j1 && k < most; j++) {
      const x = (i + cellRandom(i, j, salt + 1)) * c, z = (j + cellRandom(i, j, salt + 2)) * c, far = reachOf(x - cam.x, z - cam.z, look.x, look.z);
      if (far < inner || far >= ring.reach) continue;
      const colour = landColour(x, z), cover = colour && coverOf(kind, colour), grows = cellRandom(i, j, salt);
      if (!cover || grows > cover.grow) continue;
      if (gapNear(T.grid, ROUTE_CELL, T.X, T.Z, x, z) < half + clear) continue;
      // out of the water and a kids' pond at any distance; near the camera alone off the roads that meet the route and a sight's ground
      if (wet(x, z) || ponds.some(l => Math.hypot(l.x - x, l.z - z) < l.r)) continue;
      if (!last && (roads(x, z, 1.5) || sights.some(l => Math.hypot(l.x - x, l.z - z) < l.r))) continue;
      const y = ground(x, z) - 0.02;
      // none pops into being as the rider comes: the furthest ring's tufts grow out of the land towards its edge
      const tall = (cover.tall[0] + (cover.tall[1] - cover.tall[0]) * cellRandom(i, j, salt + 3)) * (last ? Math.min(1, (ring.reach - far) / (ring.reach * 0.25)) : 1);
      mesh.setMatrixAt(k, M.compose(P.set(x, y, z), Q.setFromAxisAngle(up, cellRandom(i, j, salt + 4) * 6.283), S.set(tall * 1.7 * ring.size, tall * (1 + 0.35 * (ring.size - 1)), tall * 1.7 * ring.size)));
      const shade = 0.96 + 0.1 * cellRandom(i, j, salt + 5);
      mesh.setColorAt(k, tint.setRGB(Math.min(1, cover.tint[0] * shade), Math.min(1, cover.tint[1] * shade), Math.min(1, cover.tint[2] * shade)));
      k++;
      if (blooms && f < blooms.instanceMatrix.count && cellRandom(i, j, salt + 6) < cover.flowers) {
        blooms.setMatrixAt(f, M.compose(P.set(x + 0.08, y, z + 0.05), Q.identity(), S.set(0.3, tall * 1.25 + 0.06, 0.3)));
        blooms.setColorAt(f, tint.set(FLOWERS[Math.floor(cellRandom(i, j, salt + 7) * FLOWERS.length)]));
        f++;
      }
    }
    mesh.count = k; mesh.instanceMatrix.needsUpdate = true; if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    if (blooms) { blooms.count = f; blooms.instanceMatrix.needsUpdate = true; if (blooms.instanceColor) blooms.instanceColor.needsUpdate = true; }
  }
  appHooks.placed.push(() => {
    if (built !== world) {
      // the last world's instances: the web frees its scenery's shapes, not their instances' buffers
      laid.forEach(({ mesh, blooms }) => { mesh.dispose(); if (blooms) blooms.dispose(); });
      built = world; laid = []; count = 0;
      if (!world || !world.T || !scenery) return;
      const T = world.T;
      kind = world.fair ? 'fair' : T.route.scenery === 'gorge' || T.route.scenery === 'steppe' ? T.route.scenery : null;
      if (!kind) return;
      let land = null; const over = []; // what lies over the land by the road: its banks and cuttings, a kids' road's verges
      scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && (o.name === 'fills' || (world.fair && o.name === 'shoulders'))) over.push(topOf(o)); });
      grid = land && landGrid(land);
      if (!grid || !land.geometry.attributes.color) return;
      routeGap(T, 0, 0); // lays the route's grid
      roads = roadsNear(T, T.route.roads); wet = wetAt(T);
      sights = (mapOf(T.route).landmarks || []).filter(l => l.lat != null && l.lon != null).map(l => Object.assign(proj(l.lat, l.lon, T.origin), { r: (l.r || 8) + 2 }));
      ponds = world.fair && world.fair.ponds ? world.fair.ponds.map(p => ({ x: p.x, z: p.z, r: p.r + 0.5 })) : [];
      const drawn = drawnLand(land);
      ground = (x, z) => { let y = drawn(x, z); for (const top of over) { const v = top(x, z); if (v != null && v > y) y = v; } return y; };
      colours = land.geometry.attributes.color;
      laid = rings.map((ring, n) => {
        // as many as its ring can hold: the ring's cells, ahead and behind
        const inner = n ? rings[n - 1].reach : 0, most = Math.ceil(Math.PI * (ring.reach * ring.reach - inner * inner * 0.5) / (ring.cell * ring.cell) * 0.75);
        const mesh = new THREE.InstancedMesh(tuft, blades, most);
        mesh.name = 'grass'; mesh.frustumCulled = false; mesh.receiveShadow = quality() === 'high' && n === 0; mesh.count = 0;
        mesh.setColorAt(0, tint.set(0xffffff));
        scenery.add(mesh);
        let blooms = null;
        if (ring.flowers) {
          blooms = new THREE.InstancedMesh(flower, petals, Math.ceil(most * 0.06) + 8);
          blooms.name = 'flowers'; blooms.frustumCulled = false; blooms.count = 0; blooms.setColorAt(0, tint.set(0xffffff));
          scenery.add(blooms);
        }
        return { mesh, blooms, at: null };
      });
    }
    if (!laid.length) return;
    wind.value = performance.now() / 700;
    const cam = camera.position;
    camera.getWorldDirection(ahead); ahead.y = 0; if (ahead.lengthSq() < 1e-6) ahead.set(0, 0, 1); ahead.normalize();
    // each ring anew once the camera has moved its own measure: the far one seldom, the near one often -- and one ring a
    // frame at most, the nearest due first
    for (let n = 0; n < laid.length; n++) {
      const ring = laid[n];
      // or has turned: a ring reaches further ahead than behind, so after a turn back its far edge stood in view
      if (ring.at && Math.hypot(cam.x - ring.at.x, cam.z - ring.at.z) <= rings[n].move && ring.at.lx * ahead.x + ring.at.lz * ahead.z >= TURNED) continue;
      ring.at = { x: cam.x, z: cam.z, lx: ahead.x, lz: ahead.z }; lay(world.T, n);
      count = laid.reduce((sum, { mesh }) => sum + mesh.count, 0);
      break;
    }
  });
  return { count: () => count, flowers: () => laid.reduce((sum, { blooms }) => sum + (blooms ? blooms.count : 0), 0) };
}
