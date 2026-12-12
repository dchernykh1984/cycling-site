// A circuit's grandstand on high (issue #618, T046): a building the map marks a stand (kind: "stand", a rectangle) is
// drawn in place of the web's block as the maintainer's photos of the Sokol Racetrack show its own -- a dark concrete
// base towards the track, rows of seats rising from it in red and white sections with grey aisles, and a glazed floor
// along its back -- and the track in front of it carries its light blue line. The rows' size, the sections' length and
// the line's place are guesses from the photos.
const BASE_M = 5, ROW_RISE_M = .45, ROW_DEPTH_M = .8, BACK_M = 3, AISLE_EVERY_M = 24, SECTION_M = 72;
const LINE_IN_M = 1.6, LINE_WIDE_M = 1.1;
const SEATS = ['#c4303d', '#dde5ee'], CONCRETE = 0x4a505a, GLASS = 0x5d7487, LINE = 0x648b98; // the photo's #9bd7ec in full sun: the scene's sun lights it to that

export function startStands() {
  if (quality() !== 'high') return;
  // taken out of the buildings the web draws, before any world is built; a stand that is no rectangle stays a block
  ROUTES.forEach(r => {
    const stands = (r.buildings || []).filter(b => b.kind === 'stand' && corners(b.pts).length === 4);
    if (!stands.length) return;
    r.stands = stands; r.buildings = r.buildings.filter(b => !stands.includes(b));
  });
  let built = null;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    if (!world || !scenery || !world.T.route.stands) return;
    world.T.route.stands.forEach(b => scenery.add(standOf(world.T, b)));
  });
}

// a footprint's corners, a closing point dropped
const corners = pts => (pts.length > 1 && pts[0][0] === pts[pts.length - 1][0] && pts[0][1] === pts[pts.length - 1][1] ? pts.slice(0, -1) : pts);

function standOf(T, b) {
  const THREE = window.THREE, G = new THREE.Group(); G.name = 'stand';
  const c = corners(b.pts).map(p => xzOf(T, p));
  // its front: the long side nearest the track; the rows rise from it towards the back
  const sides = [0, 1, 2, 3].map(i => ({ a: c[i], b: c[(i + 1) % 4], back: c[(i + 3) % 4] }))
    .map(s => ({ ...s, len: Math.hypot(s.b.x - s.a.x, s.b.z - s.a.z), gap: routeGap(T, (s.a.x + s.b.x) / 2, (s.a.z + s.b.z) / 2) }));
  const front = sides.filter(s => s.len >= Math.max(...sides.map(t => t.len)) * .5).sort((p, q) => p.gap - q.gap)[0];
  const L = front.len, ux = (front.b.x - front.a.x) / L, uz = (front.b.z - front.a.z) / L;
  let dx = front.back.x - front.a.x, dz = front.back.z - front.a.z; const D = Math.hypot(dx, dz); dx /= D; dz /= D;
  const y0 = terrainH(T, (c[0].x + c[2].x) / 2, (c[0].z + c[2].z) / 2) - .5, top = y0 + .5 + b.h;
  const rows = Math.max(1, Math.floor((b.h - BASE_M - BACK_M) / ROW_RISE_M)), depth = Math.min(ROW_DEPTH_M, (D - 2) / rows);
  const at = (u, d, y) => [front.a.x + ux * u + dx * d, y, front.a.z + uz * u + dz * d];
  // the seats: one texture along the stand, its sections and aisles by the metre
  const seatTex = canvasTex(1024, 16, (g, w, h) => {
    for (let x = 0; x < w; x++) {
      const m = x / w * SECTION_M * 2;
      g.fillStyle = m % AISLE_EVERY_M < 1.2 ? '#9a9c9e' : SEATS[Math.floor(m / SECTION_M) % 2];
      g.fillRect(x, 0, 1, h);
    }
    g.fillStyle = 'rgba(0,0,0,.28)'; g.fillRect(0, 0, w, h * .3); // the seats' backs' shade on the step
  });
  seatTex.wrapS = THREE.RepeatWrapping;
  const P = [], UV = [], I = [], quad = (p, q, r, s, u0, u1) => {
    const k = P.length / 3; P.push(...p, ...q, ...r, ...s); UV.push(u0, 0, u1, 0, u1, 1, u0, 1); I.push(k, k + 1, k + 2, k, k + 2, k + 3);
  };
  const reps = L / (SECTION_M * 2);
  for (let k = 0; k < rows; k++) {
    const d0 = k * depth, d1 = d0 + depth, y = y0 + .5 + BASE_M + k * ROW_RISE_M;
    quad(at(0, d0, y), at(L, d0, y), at(L, d1, y), at(0, d1, y), 0, reps); // the step and its seats
    quad(at(0, d1, y), at(L, d1, y), at(L, d1, y + ROW_RISE_M), at(0, d1, y + ROW_RISE_M), 0, reps); // the riser
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(UV, 2)); g.setIndex(I); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ map: seatTex, side: THREE.DoubleSide })));
  // the concrete: its base wall to the first row, its two ends, the floor behind the rows and its glazing
  const C = [], CI = [], wall = pts => { const k = C.length / 3; pts.forEach(p => C.push(...p)); for (let i = 1; i + 1 < pts.length; i++) CI.push(k, k + i, k + i + 1); };
  const rowsEnd = rows * depth, yRows = y0 + .5 + BASE_M + rows * ROW_RISE_M;
  wall([at(0, 0, y0), at(L, 0, y0), at(L, 0, y0 + .5 + BASE_M), at(0, 0, y0 + .5 + BASE_M)]);
  for (const u of [0, L]) {
    const end = [at(u, 0, y0)];
    for (let k = 0; k < rows; k++) end.push(at(u, k * depth, y0 + .5 + BASE_M + k * ROW_RISE_M), at(u, (k + 1) * depth, y0 + .5 + BASE_M + k * ROW_RISE_M));
    end.push(at(u, rowsEnd, top), at(u, D, top), at(u, D, y0));
    wall(end);
  }
  wall([at(0, D, y0), at(L, D, y0), at(L, D, top), at(0, D, top)]);
  wall([at(0, rowsEnd, top), at(L, rowsEnd, top), at(L, D, top), at(0, D, top)]);
  const cg = new THREE.BufferGeometry(); cg.setAttribute('position', new THREE.Float32BufferAttribute(C, 3)); cg.setIndex(CI); cg.computeVertexNormals();
  G.add(new THREE.Mesh(cg, new THREE.MeshLambertMaterial({ color: CONCRETE, side: THREE.DoubleSide })));
  const glass = new THREE.BufferGeometry(), GP = [...at(0, rowsEnd, yRows), ...at(L, rowsEnd, yRows), ...at(L, rowsEnd, top - .4), ...at(0, rowsEnd, top - .4)];
  glass.setAttribute('position', new THREE.Float32BufferAttribute(GP, 3)); glass.setIndex([0, 1, 2, 0, 2, 3]); glass.computeVertexNormals();
  G.add(new THREE.Mesh(glass, new THREE.MeshPhongMaterial({ color: GLASS, side: THREE.DoubleSide, shininess: 80, specular: 0x666666 })));
  G.add(lineBefore(T, front));
  G.traverse(o => { o.castShadow = o.receiveShadow = !!o.isMesh; });
  return G;
}

// the light blue line on the track before the stand, LINE_IN_M inside its edge on the stand's side
function lineBefore(T, front) {
  const THREE = window.THREE, W = T.route.width, o = {}, P = [], I = [];
  // where along the lap it runs, every 5 m of its front; one over a loop's start counted on past its end
  const n = Math.max(2, Math.ceil(front.len / 5)), at = s => ((s % T.L) + T.L) % T.L;
  let ss = Array.from({ length: n + 1 }, (_, k) => routeNearest(T, front.a.x + (front.b.x - front.a.x) * k / n, front.a.z + (front.b.z - front.a.z) * k / n).s);
  if (Math.max(...ss) - Math.min(...ss) > T.L / 2) ss = ss.map(s => (s < T.L / 2 ? s + T.L : s));
  const s0 = Math.min(...ss), s1 = Math.max(...ss);
  sampleAt(T, at((s0 + s1) / 2), o);
  const mid = { x: (front.a.x + front.b.x) / 2, z: (front.a.z + front.b.z) / 2 }, side = Math.sign((mid.x - o.x) * o.rx + (mid.z - o.z) * o.rz) || 1;
  for (let s = s0; s <= s1; s += 2) {
    sampleAt(T, at(s), o);
    const k = P.length / 3, d0 = W / 2 - LINE_IN_M - LINE_WIDE_M, d1 = W / 2 - LINE_IN_M, y = o.y + roadLiftAt(T, at(s)) + .02; // on the road as drawn
    P.push(o.x + o.rx * d0 * side, y, o.z + o.rz * d0 * side, o.x + o.rx * d1 * side, y, o.z + o.rz * d1 * side);
    if (s > s0) I.push(k - 2, k - 1, k, k - 1, k + 1, k);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I); g.computeVertexNormals();
  const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: LINE, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  m.name = 'standLine';
  return m;
}
