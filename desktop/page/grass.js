// The land's cover on medium and high (issue #618, T042): where the web's land is one flat colour, a lawn of grass
// tufts with a flower here and there on a mountain's green land, low withered grass on the steppe, and on a kids' map
// grass on its meadows and a darker floor under its woods. Each tuft stands in its place by the place itself: the
// same for every rider and on every pass. Off the road and its shoulders, the roads that meet it, the water and a
// sight's ground; a town's ground keeps the web's (its green lies under yards and cross streets alike).
// Laid in layers of square tiles round the camera: thick tufts near, wider and fewer further out, where they read as
// the land's texture. A tile is laid once, as the camera comes near it, and stays as it is until the camera has left
// it behind; how tall its tufts stand is the graphics card's work, by how far each is from the camera -- growing out
// of the land at a layer's far edge and sinking into it where the nearer layer takes over. Nothing comes or goes at
// once (the maintainer, 2026-12-13: laid again in rings every few metres, the grass came and went as he rode).
import { drawnLand, landGrid, topOf } from './rocks.js';

const SHOULDER_M = 2.5, CLEAR_M = 0.4, BLADES = 6;
// a kids' road's verge is grass itself: its cover comes up to the road's own edge
const FAIR_CLEAR_M = 0.5;
// a route with a land of its own says how wide its shoulders are (js/roadside.js): its grass begins past them
const OWN_CLEAR_M = 0.25, OWN_REACH_M = 9;
// a layer: its cells' size, how many cells a tile of it is across, how far from the camera it is seen, its tufts' size
// and whether flowers stand in it
export const LAYERS = {
  medium: [{ cell: 0.6, per: 16, to: 22, size: 1, flowers: true }, { cell: 1.4, per: 20, to: 62, size: 2.1 }],
  // on high seen to 400 m: at 200 m its last tufts were seen coming up out of the land (the maintainer, 2026-12-13)
  high: [{ cell: 0.5, per: 20, to: 28, size: 1, flowers: true }, { cell: 1.1, per: 24, to: 80, size: 2, flowers: true }, { cell: 2.4, per: 25, to: 200, size: 3.8 }, { cell: 4.6, per: 24, to: 400, size: 6.4 }],
};
const BLEND = 0.3; // the last share of a layer's reach, over which its tufts sink and the next layer's rise
const BUILD_MS = 2.5; // a frame lays tiles for so long, the nearest first: the rest wait for the next
// where a layer's tufts stand, metres from the camera: [rising from, whole from, whole to, gone by]
export function bandOf(layers, n) {
  const to = layers[n].to;
  return n ? [layers[n - 1].to * (1 - BLEND), layers[n - 1].to, to * (1 - BLEND), to] : [-1, 0, to * (1 - BLEND), to];
}
// how tall a tuft stands by its distance from the camera, 0 to 1 (the shader's own sum, for the tests)
export function grownAt(band, far) {
  const step = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  return step(band[0], band[1], far) * (1 - step(band[2], band[3], far));
}
// the tiles of side metres a camera at (x, z) needs: [i, j, its nearest point, its furthest], the nearest first -- those with a point nearer
// than `to` and one further than `from` (a tile wholly inside a far layer's empty middle is not needed)
export function tilesNear(x, z, side, from, to) {
  const out = [];
  for (let i = Math.floor((x - to) / side); i <= Math.floor((x + to) / side); i++) for (let j = Math.floor((z - to) / side); j <= Math.floor((z + to) / side); j++) {
    const x0 = i * side, z0 = j * side;
    const near = Math.hypot(x - Math.min(Math.max(x, x0), x0 + side), z - Math.min(Math.max(z, z0), z0 + side));
    const far = Math.hypot(Math.max(x - x0, x0 + side - x), Math.max(z - z0, z0 + side - z));
    if (near < to && far > from) out.push([i, j, near, far]);
  }
  return out.sort((a, b) => a[2] - b[2]);
}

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
// how near the route's points lie to a place, near being those in the cells round it (js/track.js nearSamples): Infinity
// when there are none -- the cover asks only whether the road is by, and routeGap's answer for far places costs a walk
// of the whole route
export const gapNear = (near, X, Z, x, z) => near.reduce((best, i) => Math.min(best, Math.hypot(X[i] - x, Z[i] - z)), Infinity);
// the route's asphalt beside its own road, where grass came up through it (review, 2026-12-26): the circles a road ridden
// there and back turns on, as places, and a dual road's other half (O: js/roadside.js otherOf, edge(i) its own half's
// edge there), as roads a few of the track's points long -- with the roads that meet it, by their data and as they are
// drawn, led on to it or cut by a tunnel's walls -- a dirt track as drawn alone, grass grows where one is left out --, and
// the sights' grounds, all that grass keeps off
const PIECE = 4;
export function asphaltOf(T, circles, O, edge, sights) {
  const mid = i => { const off = edge(i) + O.gap[i] + O.w[i] / 2; return { x: T.X[i] + T.TZ[i] * off, z: T.Z[i] - T.TX[i] * off }; }, roads = [];
  for (let i = 0; O && i + PIECE < T.N; i += PIECE) if (O.w[i] && O.w[i + PIECE]) roads.push({ w: Math.max(O.w[i], O.w[i + PIECE]), q: [mid(i), mid(i + PIECE)] });
  return { roads: (T.route.roads || []).filter(r => !r.c).concat(T.roadsDrawn || [], roads), places: sights.concat(circles.map(({ x, z, r }) => ({ x, z, r: r + OWN_CLEAR_M }))) };
}
// what grows on a land of this colour: { grow: how thick, 0 to 1; tint: the tufts' colour; tall: [least, most] metres;
// flowers: the share of tufts with a flower by them } -- or null where nothing does.
//   a mountain's land ('gorge'): a lawn on its green, as thick as it is green;
//   a land in a route's own colours ('own'): the mountain's lawn on its green, withered grass on its straw, nothing on
//   grey rock and bare earth;
//   the steppe: low withered grass on all of it, paler and yellower than the land;
//   a kids' map: a lawn on its green, a low dark floor under its woods (a dark green), nothing on sand, snow, sweets
//   or burnt land (a dark land with no green in it: the Fire Fields grew grass, the maintainer, 2026-12-13)
export function coverOf(kind, [r, g, b]) {
  const green = greenOf(r, g, b), sum = r + g + b;
  // the steppe's own colour a shade darker and greyer: withered, not sown
  if (kind === 'steppe') return sum >= 1.9 ? null : { grow: 0.5, tint: [r * 0.9, g * 0.88, b * 0.84], tall: [0.1, 0.19], flowers: 0.004 };
  if (kind === 'own' && green < 0.35) {
    const straw = Math.min(1, Math.max(0, ((r + g) / 2 - b - 0.1) / 0.08)) * (g > r * 0.86 ? 1 : 0); // red earth has none
    return straw && sum < 1.9 ? { grow: 0.55 * straw, tint: [r * 1.02, g, b * 0.88], tall: [0.14, 0.32], flowers: 0.004 } : null;
  }
  if (!green) return null;
  // a wood's floor on a kids' map (its green dark): lower, with hardly a flower
  if (kind === 'fair' && sum < 0.8) return { grow: 0.8 * green, tint: [r * 1.1, g * 1.12, b], tall: [0.14, 0.24], flowers: 0.006 };
  return { grow: 0.85 * green, tint: [r * 1.06, g * 1.1, b * 0.92], tall: [0.22, 0.3], flowers: kind === 'fair' ? 0.05 : 0.025 };
}
// a flower's colour by its place: daisies most, some yellow, a few violet
export const FLOWERS = [0xf6f4ea, 0xf6f4ea, 0xf2d23c, 0xf2d23c, 0xa87ad8];

// what grows on a route's land, null for nothing: a kids' map's meadow, whatever its land is drawn with; else, by a gorge
// or a steppe, as the land's own colours have it ("own") or the scenery
export const growthOf = (fair, scenery, owned) => (fair ? 'fair' : scenery !== 'gorge' && scenery !== 'steppe' ? null : owned ? 'own' : scenery);

export function startGrass() {
  const THREE = window.THREE, layers = LAYERS[quality()];
  if (!layers) return { count: () => 0 };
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
  // a layer's material: its tufts as tall as their distance from the camera says (bandOf), swaying in the wind
  const wind = { value: 0 }, eye = { value: new THREE.Vector2() }, swaying = n => {
    const m = new THREE.MeshLambertMaterial({ vertexColors: true }), band = { value: new THREE.Vector4(...bandOf(layers, n)) };
    m.onBeforeCompile = shader => {
      Object.assign(shader.uniforms, { grassWind: wind, grassEye: eye, grassBand: band });
      // grown from its foot, which stands: the blade's top swings with the wind by its height in the tuft
      shader.vertexShader = 'uniform float grassWind;\nuniform vec2 grassEye;\nuniform vec4 grassBand;\n' + shader.vertexShader.replace('#include <begin_vertex>',
        '#include <begin_vertex>\n\t#ifdef USE_INSTANCING\n\tfloat grassFar = distance(vec2(instanceMatrix[3][0], instanceMatrix[3][2]), grassEye);\n\ttransformed *= smoothstep(grassBand.x, grassBand.y, grassFar) * (1.0 - smoothstep(grassBand.z, grassBand.w, grassFar));\n\tfloat sway = sin(grassWind + instanceMatrix[3][0] * 0.7 + instanceMatrix[3][2] * 0.9) * 0.16 * transformed.y;\n\ttransformed.x += sway; transformed.z += sway * 0.6;\n\t#endif');
    };
    m.customProgramCacheKey = () => 'grass-grown';
    return m;
  };
  const blades = layers.map((_, n) => swaying(n)), petals = layers.map((_, n) => swaying(n));
  // each layer's tiles by their place ('i,j': { mesh, blooms } or an empty one's null) and the meshes it has to spare
  let built = null, tiles = [], spare = [], waiting = true, settled = false, late = 0, kind = null, ground = null, grid = null, colours = null, roads = null, wet = null, sights = [], ponds = [], half = 4, clear = 0;
  let owned = null; // a land in a route's own colours, drawn finer by its road (js/land.js): what it says of itself
  const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color(), seen = { x: Infinity, z: Infinity };

  // the land's own colour at a point, between its grid's corners as the land itself is painted: taken from the nearest
  // corner, the grass ended along the grid's straight lines where the land's green fades
  const landColour = (x, z) => {
    if (owned) return owned.colour(x, z, tint).toArray();
    const fx = (x - grid.x0) / (grid.x1 - grid.x0) * grid.nx, fz = (z - grid.z0) / (grid.z1 - grid.z0) * grid.nz;
    if (!(fx >= 0 && fz >= 0 && fx <= grid.nx && fz <= grid.nz)) return null;
    const i = Math.min(grid.nx - 1, Math.floor(fx)), j = Math.min(grid.nz - 1, Math.floor(fz)), u = fx - i, v = fz - j, w = grid.nx + 1;
    const at = (n, k) => (k === 0 ? colours.getX(n) : k === 1 ? colours.getY(n) : colours.getZ(n));
    return [0, 1, 2].map(k => (at(i + w * j, k) * (1 - u) + at(i + 1 + w * j, k) * u) * (1 - v) + (at(i + w * (j + 1), k) * (1 - u) + at(i + 1 + w * (j + 1), k) * u) * v);
  };
  // a layer's mesh for one tile, with its flowers': one it has to spare, or a new one
  function fresh(n) {
    if (spare[n].length) return spare[n].pop();
    const layer = layers[n], most = layer.per * layer.per, mesh = new THREE.InstancedMesh(tuft, blades[n], most);
    mesh.name = 'grass'; mesh.receiveShadow = quality() === 'high' && n === 0; mesh.boundingSphere = new THREE.Sphere();
    mesh.setColorAt(0, tint.set(0xffffff));
    let blooms = null;
    if (layer.flowers) {
      blooms = new THREE.InstancedMesh(flower, petals[n], Math.ceil(most * 0.06) + 8);
      blooms.name = 'flowers'; blooms.boundingSphere = mesh.boundingSphere; blooms.setColorAt(0, tint.set(0xffffff));
    }
    return { mesh, blooms };
  }
  // one tile's tufts and flowers, where they stand whatever the camera does; null for a tile nothing grows on
  function lay(T, n, ti, tj) {
    const layer = layers[n], c = layer.cell, salt = n * 10, tile = fresh(n), { mesh, blooms } = tile;
    let k = 0, f = 0, low = Infinity, high = -Infinity;
    for (let i = ti * layer.per; i < (ti + 1) * layer.per; i++) for (let j = tj * layer.per; j < (tj + 1) * layer.per; j++) {
      const x = (i + cellRandom(i, j, salt + 1)) * c, z = (j + cellRandom(i, j, salt + 2)) * c;
      const colour = landColour(x, z), cover = colour && coverOf(kind, colour), grows = cellRandom(i, j, salt);
      if (!cover || grows > cover.grow) continue;
      const gap = gapNear(nearSamples(T, x, z), T.X, T.Z, x, z);
      if (owned ? gap < half + OWN_REACH_M && owned.past(x, z) < OWN_CLEAR_M : gap < half + clear) continue;
      // out of the water and a kids' pond, off the roads that meet the route and a sight's ground: at any distance,
      // or a tuft far off on a side road went as the rider came
      if (wet(x, z) || ponds.some(l => Math.hypot(l.x - x, l.z - z) < l.r)) continue;
      if (roads(x, z, 1.5) || onSquare(world.T, x, z, 0, true) || sights.some(l => Math.hypot(l.x - x, l.z - z) < l.r)) continue;
      const y = ground(x, z) - 0.02, tall = cover.tall[0] + (cover.tall[1] - cover.tall[0]) * cellRandom(i, j, salt + 3);
      mesh.setMatrixAt(k, M.compose(P.set(x, y, z), Q.setFromAxisAngle(up, cellRandom(i, j, salt + 4) * 6.283), S.set(tall * 1.7 * layer.size, tall * (1 + 0.35 * (layer.size - 1)), tall * 1.7 * layer.size)));
      const shade = 0.96 + 0.1 * cellRandom(i, j, salt + 5);
      mesh.setColorAt(k, tint.setRGB(Math.min(1, cover.tint[0] * shade), Math.min(1, cover.tint[1] * shade), Math.min(1, cover.tint[2] * shade)));
      k++; low = Math.min(low, y); high = Math.max(high, y);
      if (blooms && f < blooms.instanceMatrix.count && cellRandom(i, j, salt + 6) < cover.flowers) {
        blooms.setMatrixAt(f, M.compose(P.set(x + 0.08, y, z + 0.05), Q.identity(), S.set(0.3, tall * 1.25 + 0.06, 0.3)));
        blooms.setColorAt(f, tint.set(FLOWERS[Math.floor(cellRandom(i, j, salt + 7) * FLOWERS.length)]));
        f++;
      }
    }
    if (!k) { spare[n].push(tile); return null; }
    const side = layer.per * c;
    // drawn while any of it is in view: the tile's own square and the heights its tufts stand at
    mesh.boundingSphere.set(P.set((ti + 0.5) * side, (low + high) / 2, (tj + 0.5) * side), Math.hypot(side * 0.75, (high - low) / 2 + 2));
    mesh.count = k; mesh.instanceMatrix.needsUpdate = true; mesh.instanceColor.needsUpdate = true; scenery.add(mesh);
    if (blooms) { blooms.count = f; blooms.instanceMatrix.needsUpdate = true; blooms.instanceColor.needsUpdate = true; blooms.visible = f > 0; scenery.add(blooms); }
    return tile;
  }
  const leave = (n, tile) => { if (!tile) return; scenery.remove(tile.mesh); if (tile.blooms) scenery.remove(tile.blooms); spare[n].push(tile); };
  appHooks.placed.push(() => {
    if (built !== world) {
      // the last world's instances: the web frees its scenery's shapes, not their instances' buffers
      tiles.forEach(layer => layer.forEach(tile => { if (tile) { tile.mesh.dispose(); if (tile.blooms) tile.blooms.dispose(); } }));
      spare.forEach(list => list.forEach(({ mesh, blooms }) => { mesh.dispose(); if (blooms) blooms.dispose(); }));
      built = world; tiles = []; spare = [];
      if (!world || !world.T || !scenery) return;
      const T = world.T;
      kind = growthOf(world.fair, T.route.scenery); if (!kind) return;
      let land = null; const over = []; // what lies over the land by the road: its banks and cuttings, a kids' road's verges
      scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && (o.name === 'fills' || (world.fair && o.name === 'shoulders'))) over.push(topOf(o)); });
      grid = land && landGrid(land);
      if (!grid || !land.geometry.attributes.color) return;
      routeGap(T, 0, 0); // lays the route's grid
      const seen = (mapOf(T.route).landmarks || []).filter(l => l.lat != null && l.lon != null).map(l => Object.assign(proj(l.lat, l.lon, T.origin), { r: (l.r || 8) + 2 }));
      const off = asphaltOf(T, turningCircles(T, T.route), otherOf(T), i => edgeOn(T, 0, i), seen);
      roads = roadsNear(T, off.roads); sights = off.places; wet = wetAt(T);
      owned = land.userData.colour ? land.userData : null; kind = growthOf(world.fair, T.route.scenery, owned);
      ponds = world.fair && world.fair.ponds ? world.fair.ponds.map(p => ({ x: p.x, z: p.z, r: p.r + 0.5 })) : [];
      const drawn = drawnLand(land);
      ground = (x, z) => { let y = drawn(x, z); for (const top of over) { const v = top(x, z); if (v != null && v > y) y = v; } return y; };
      colours = land.geometry.attributes.color;
      half = (T.route.width || 8) / 2; clear = kind === 'fair' ? FAIR_CLEAR_M : SHOULDER_M + CLEAR_M;
      tiles = layers.map(() => new Map()); spare = layers.map(() => []); waiting = true; settled = false;
    }
    if (!tiles.length) return;
    wind.value = performance.now() / 700;
    const cam = camera.position, since = performance.now();
    eye.value.set(cam.x, cam.z);
    // the tiles are looked over once the camera has moved half a metre, or while some still wait to be laid
    if (!waiting && Math.hypot(cam.x - seen.x, cam.z - seen.z) < 0.5) return;
    seen.x = cam.x; seen.z = cam.z; waiting = false;
    let laid = 0;
    for (let n = 0; n < layers.length; n++) {
      const layer = layers[n], side = layer.per * layer.cell, band = bandOf(layers, n), have = tiles[n];
      // laid half a tile before it is seen, kept until the camera is a tile past it: no tile comes or goes in view
      const want = tilesNear(cam.x, cam.z, side, band[0], band[3] + side * 0.5), keep = new Set(tilesNear(cam.x, cam.z, side, band[0] - side, band[3] + side * 1.5).map(([i, j]) => i + ',' + j));
      for (const [key, tile] of have) if (!keep.has(key)) { leave(n, tile); have.delete(key); }
      for (const [i, j, near, far] of want) {
        const key = i + ',' + j;
        if (have.has(key)) continue;
        // the nearest first, as many as the frame's share of time takes -- one at least; a tile already in its
        // layer's reach is laid whatever the time, or its tufts would come all at once a frame later
        if (laid && near >= band[3] && performance.now() - since > BUILD_MS) { waiting = true; break; }
        if (settled && near < band[3] - 1 && far > band[0] + 1) late++; // some of it already stood in view
        have.set(key, lay(world.T, n, i, j)); laid++;
      }
    }
    if (!waiting) settled = true; // the world's first tiles are laid, in view as they are: from now on none should be
  });
  const sum = of => tiles.reduce((all, layer) => { for (const tile of layer.values()) if (tile) all += of(tile); return all; }, 0);
  return { count: () => sum(tile => tile.mesh.count), flowers: () => sum(tile => (tile.blooms ? tile.blooms.count : 0)), tiles: () => tiles.map(layer => layer.size), late: () => late }; // late: tiles laid when already in view, 0 on a ride
}
