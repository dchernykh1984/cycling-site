// Grass by the road on medium and high (issue #618, T042): tufts of blades round the rider on a mountain's or a
// steppe's green land, swaying in the wind -- where the web's land is one flat green. They grow where the land is
// painted green, thinner as its green fades (none on rock, snow or sand), off the road and its shoulders, off the roads
// that meet it, out of the water and off a sight's ground, each in its place by the place itself: the same tufts stand
// there for every rider and on every pass. A town's ground keeps the web's: its green lies under yards and cross
// streets the land's colour does not tell apart. Only those near the camera are drawn, laid again as it moves on.
import { drawnLand, landGrid, topOf } from './rocks.js';

const CELL_M = 0.5, REACH_M = { medium: 22, high: 36 }, MOVE_M = 4, SHOULDER_M = 2.5, CLEAR_M = 0.4, BLADES = 6;
// where grass grows: a route's scenery (js/world.js: a town's shoulders are pavements five metres wide)
const GRASSY = new Set(['gorge', 'steppe']);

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
// within a cell of it -- the grass asks only whether the road is by, and routeGap's answer for far places costs a
// walk of the whole route
export function gapNear(grid, cell, X, Z, x, z) {
  const cx = Math.floor(x / cell), cz = Math.floor(z / cell);
  let best = Infinity;
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const i of grid.get((cx + a) + ',' + (cz + b)) || []) best = Math.min(best, Math.hypot(X[i] - x, Z[i] - z));
  return best;
}

export function startGrass() {
  const THREE = window.THREE, reach = REACH_M[quality()];
  if (!reach) return { count: () => 0 };
  const side = Math.ceil(reach * 2 / CELL_M), most = side * side;
  // a tuft: a few blades from one foot, each a narrow leaf leaning its own way, darker at the foot
  const tuft = (() => {
    const P = [], C = [], next = rng(11);
    for (let k = 0; k < BLADES; k++) {
      const a = k / BLADES * Math.PI + next() * 0.6, lean = 0.15 + next() * 0.35, tall = 0.65 + next() * 0.6, w = 0.07;
      const cx = Math.cos(a), cz = Math.sin(a), tip = [cz * lean, tall, -cx * lean];
      // each leaf twice, facing either way: drawn from both sides with one light on both (a two-sided material turns
      // the back's light away, and half the tufts stood black)
      P.push(-cx * w, 0, -cz * w, cx * w, 0, cz * w, tip[0], tip[1], tip[2], cx * w, 0, cz * w, -cx * w, 0, -cz * w, tip[0], tip[1], tip[2]);
      for (let face = 0; face < 2; face++) C.push(0.8, 0.84, 0.72, 0.8, 0.84, 0.72, 1.1, 1.16, 0.92);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    // lit as the land under it is: its leaves' own faces, edge on to the sun, stood black on a bright slope
    g.setAttribute('normal', new THREE.Float32BufferAttribute(Array.from({ length: P.length / 3 }, () => [0, 1, 0]).flat(), 3));
    return g;
  })();
  const wind = { value: 0 }, blades = new THREE.MeshLambertMaterial({ vertexColors: true });
  blades.onBeforeCompile = shader => {
    shader.uniforms.grassWind = wind;
    // the blade's top swings with the wind, its foot stands: by its height in the tuft
    shader.vertexShader = 'uniform float grassWind;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\n\t#ifdef USE_INSTANCING\n\tfloat sway = sin(grassWind + instanceMatrix[3][0] * 0.7 + instanceMatrix[3][2] * 0.9) * 0.16 * position.y;\n\ttransformed.x += sway; transformed.z += sway * 0.6;\n\t#endif');
  };
  blades.customProgramCacheKey = () => 'grass-wind';
  let built = null, mesh = null, ground = null, grid = null, colours = null, laidAt = null, count = 0, roads = null, wet = null, sights = [];
  const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color();

  // the land's own colour at a point, between its grid's corners as the land itself is painted: taken from the nearest
  // corner, the grass ended along the grid's straight lines where the land's green fades
  const landColour = (x, z) => {
    const fx = (x - grid.x0) / (grid.x1 - grid.x0) * grid.nx, fz = (z - grid.z0) / (grid.z1 - grid.z0) * grid.nz;
    if (!(fx >= 0 && fz >= 0 && fx <= grid.nx && fz <= grid.nz)) return null;
    const i = Math.min(grid.nx - 1, Math.floor(fx)), j = Math.min(grid.nz - 1, Math.floor(fz)), u = fx - i, v = fz - j, w = grid.nx + 1;
    const at = (n, k) => (k === 0 ? colours.getX(n) : k === 1 ? colours.getY(n) : colours.getZ(n));
    return [0, 1, 2].map(k => (at(i + w * j, k) * (1 - u) + at(i + 1 + w * j, k) * u) * (1 - v) + (at(i + w * (j + 1), k) * (1 - u) + at(i + 1 + w * (j + 1), k) * u) * v);
  };
  function lay(T) {
    const cx = Math.round(camera.position.x / CELL_M), cz = Math.round(camera.position.z / CELL_M), half = (T.route.width || 8) / 2;
    let n = 0;
    for (let i = cx - side / 2; i < cx + side / 2; i++) for (let j = cz - side / 2; j < cz + side / 2; j++) {
      const grows = cellRandom(i, j);
      if (grows > 0.85) continue;
      const x = (i + cellRandom(i, j, 1)) * CELL_M, z = (j + cellRandom(i, j, 2)) * CELL_M, far = Math.hypot(x - camera.position.x, z - camera.position.z);
      if (far > reach) continue;
      const c = landColour(x, z);
      // as thick as the land is green; off the road and its shoulder, the roads that meet it, the water, a sight's ground
      if (!c || grows > 0.85 * greenOf(c[0], c[1], c[2])) continue;
      if (gapNear(T.grid, ROUTE_CELL, T.X, T.Z, x, z) < half + SHOULDER_M + CLEAR_M || roads(x, z, 1.5) || wet(x, z) || sights.some(l => Math.hypot(l.x - x, l.z - z) < l.r)) continue;
      // smaller towards the edge of what is drawn: none pops into being as the rider comes
      const tall = (0.2 + 0.3 * cellRandom(i, j, 3)) * Math.min(1, (reach - far) / (reach * 0.3));
      mesh.setMatrixAt(n, M.compose(P.set(x, ground(x, z) - 0.02, z), Q.setFromAxisAngle(up, cellRandom(i, j, 4) * 6.283), S.set(tall * 1.8, tall, tall * 1.8)));
      // the land's green, a little lighter and yellower here and there
      const k = 0.92 + 0.22 * cellRandom(i, j, 5);
      mesh.setColorAt(n, tint.setRGB(Math.min(1, c[0] * k * 1.08), Math.min(1, c[1] * k), Math.min(1, c[2] * k * 0.8)));
      if (++n >= most) break;
    }
    mesh.count = count = n; mesh.instanceMatrix.needsUpdate = true; if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }
  appHooks.placed.push(() => {
    if (built !== world) {
      built = world; laidAt = null; count = 0;
      // the last world's instances: the web frees its scenery's shapes, not their instances' buffers
      if (mesh) { mesh.dispose(); mesh = null; }
      if (!world || !world.T || world.fair || !scenery || !GRASSY.has(world.T.route.scenery)) return;
      const T = world.T;
      routeGap(T, 0, 0); // lays the route's grid
      roads = roadsNear(T, T.route.roads); wet = wetAt(T);
      sights = (mapOf(T.route).landmarks || []).filter(l => l.lat != null && l.lon != null).map(l => Object.assign(proj(l.lat, l.lon, T.origin), { r: (l.r || 8) + 2 }));
      let land = null, fills = null; scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && o.name === 'fills') fills = o; });
      grid = land && landGrid(land);
      if (!grid || !land.geometry.attributes.color) return;
      const drawn = drawnLand(land), slopes = fills && topOf(fills);
      ground = (x, z) => { const y = drawn(x, z), over = slopes ? slopes(x, z) : null; return over != null && over > y ? over : y; };
      colours = land.geometry.attributes.color;
      mesh = new THREE.InstancedMesh(tuft, blades, most);
      mesh.name = 'grass'; mesh.frustumCulled = false; mesh.receiveShadow = quality() === 'high'; mesh.count = 0;
      mesh.setColorAt(0, tint.set(0xffffff));
      scenery.add(mesh);
    }
    if (!mesh) return;
    wind.value = performance.now() / 700;
    if (!laidAt || Math.hypot(camera.position.x - laidAt.x, camera.position.z - laidAt.z) > MOVE_M) { laidAt = { x: camera.position.x, z: camera.position.z }; lay(world.T); }
  });
  return { count: () => count };
}
