'use strict';
/* A gondola lift: its two stations, its pylons and two cables along lm.line -- OpenStreetMap's way, [[latitude,
   longitude], ...], its first the station the sight stands at and its last the other -- and lm.cabins cabins going round
   them at lm.speed metres a second, up on the right and down on the left, turning inside the stations: where each is at
   the site's time, the same for every rider (userData.tick, js/loop.js; the maintainer, 2026-12-26). Each part stands on
   the land under it (kit.land). With lm.chairs in place of cabins it is a chair lift: so many open chairs, lm.seat their
   boards' colour, over low pylons of lm.steel, and for its stations a box lm.box on two steel legs over the wheel the
   cable turns round; the chairs hang still -- a ski lift out of its season. lm.station: its first station as it is built and
   not a box (Medeu's), on a terrace `deck` metres over the road by it. */
const CABLECAR_CABIN_M = 9, CABLECAR_CHAIR_M = 5;
// lm.station: terraces, a ring of places each, behind walls of rough stone with two rows of small windows; tower, a slab of
// floors: the middles of its end by the road and of its other, its top falling from the one to the other, and its width;
// hall, the foot of the sloping panes along the tower; round, a round roof on columns: its middle and its radius. Beside the
// tower the gallery the cabins go in and out of. Answers how high its cables hang there
const CABLE_STATION = { deck: 8, tower: [19, 15.5], hall: 8, lean: .28, round: 7.6, cable: 7.5, gallery: 19, blank: 12,
  stone: ['#b5ab97', '#a69c88', '#c3baa6'], joint: '#8b8474', mint: 0xa5cab4, white: 0xf1f1ec, dark: 0x2d3a42, panes: [0x86a3b3, 0x93aebc], roof: 0x5d6164, paving: 0xa9a59b, wall: 0xcfd3d2 };
function cableStation(G, lm, T, land, line) {
  const S = lm.station, K = CABLE_STATION, parts = [], P = [], U = [], at = p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; };
  const deck = sampleAt(T, routeNearest(T, lm.x, lm.z).s, {}).y - G.position.y + K.deck, put = (g, c) => parts.push([g, c]);
  const flat = (ring, y, c) => put(blockOf(ring, y - .2, y), c);
  // a pane w by h in the wall from a to b, t metres along it, its foot at y, a hand before it
  const pane = ([ax, az], [bx, bz], t, y, w, h, c) => { const L = Math.hypot(bx - ax, bz - az), ux = (bx - ax) / L, uz = (bz - az) / L; put(new THREE.PlaneGeometry(w, h).rotateY(Math.atan2(-uz, ux)).translate(ax + ux * t - uz * .07, y + h / 2, az + uz * t + ux * .07), c); };
  S.terraces.forEach((r, i) => {
    const ring = r.map(at), top = deck - i * .05; if (ring.reduce((s, [x, z], k) => { const q = ring[(k + 1) % ring.length]; return s + x * q[1] - q[0] * z; }, 0) > 0) ring.reverse();
    flat(ring, top, K.paving);
    ring.forEach((a, k) => {
      const b = ring[(k + 1) % ring.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]), foot = Math.min(...[a, b].map(([x, z]) => land(lm.x + x, lm.z + z) - G.position.y)) - 2, y = top + 1; // its parapet
      [[a, foot], [b, foot], [b, y], [a, foot], [b, y], [a, y]].forEach(([[x, z], h], n) => { P.push(x, h, z); U.push((n % 3 && n !== 5 ? L : 0) / STONE_TILE_M, h / STONE_TILE_M); });
      for (let t = 2; t < L - 1; t += 4) { pane(a, b, t, deck - 2.6, 1, 1.1, K.dark); pane(a, b, t, deck - 6.6, 1.1, 2.1, K.dark); }
    });
  });
  const wall = new THREE.BufferGeometry(); wall.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); wall.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); wall.computeVertexNormals();
  const stone = stoneWall(K.stone, K.joint).clone(); stone.side = THREE.DoubleSide; // its parapet from the terrace too
  const terrace = new THREE.Mesh(wall, stone); terrace.name = 'terrace'; G.add(terrace);
  const [a, b] = S.tower.ends.map(at), w = S.tower.w, L = Math.hypot(b[0] - a[0], b[1] - a[1]), ux = (b[0] - a[0]) / L, uz = (b[1] - a[1]) / L, [ha, hb] = K.tower;
  put(slabOf(a, b, w, deck - 1, deck + ha, deck + hb), K.mint);
  [1, -1].forEach(k => {
    const side = ([x, z]) => [x - uz * k * w / 2, z + ux * k * w / 2], ends = k > 0 ? [side(a), side(b)] : [side(b), side(a)];
    for (let t = K.blank; t < L - 1; t += 2.7) for (let y = 1.6; y + 2 < ha + (hb - ha) * t / L; y += 2.9) pane(...ends, k > 0 ? t : L - t, deck + y, 1.7, 1.15, K.dark);
  });
  const foot = S.hall.map(at), mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], head = foot.map(p => p.map((v, i) => v + (mid[i] - v) * K.lean)), up = deck + K.hall, quad = [];
  flat(head, up, K.roof);
  foot.slice(1).forEach((q, i) => {
    const p = foot[i], to = (k, v) => [0, 1].map(j => { const f = [p, q].map((e, n) => e[j] + (head[i + n][j] - e[j]) * v); return f[0] + (f[1] - f[0]) * k; });
    for (let c = 0; c < 2; c++) for (let r = 0; r < 3; r++) {
      const at3 = (k, v) => { const [x, z] = to((c + k) / 2, (r + v) / 3); return [x, deck + K.hall * (r + v) / 3, z]; }, g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute([at3(0, 0), at3(1, 0), at3(1, 1), at3(0, 0), at3(1, 1), at3(0, 1)].flat(), 3)); quad.push([g, K.panes[(c + r + i) % 2]]);
    }
  });
  const glass = wholeOf(quad); glass.material.side = THREE.DoubleSide; G.add(glass);
  const [rx, rz] = at(S.round.at), R = S.round.r, drum = (r, h, y, c, x = rx, z = rz, n = 40) => put(new THREE.CylinderGeometry(r, r, h, n).translate(x, y + h / 2, z), c);
  drum(R, .9, deck + K.round, K.white); drum(R - .8, .1, deck + K.round + .86, K.roof); drum(R * .55, K.round, deck, K.dark);
  for (let k = 0; k < 12; k++) drum(.2, K.round, deck, K.white, rx + Math.cos(k * Math.PI / 6) * (R - 1.6), rz + Math.sin(k * Math.PI / 6) * (R - 1.6), 8);
  // the gallery, a floor's width along the cables' way out, its mouth at the end they leave by
  const d = line, turn = Math.atan2(d.x, d.z), far = K.gallery / 2 + 3.5, box = (w, h, l, y, k, c) => put(new THREE.BoxGeometry(w, h, l).translate(0, y + h / 2, k).rotateY(turn), c);
  box(8.4, K.cable + 1.2, K.gallery, deck - .5, 3.5, K.wall); box(8.8, .5, K.gallery + 1, deck + K.cable + .7, 3.5, K.white);
  box(7.8, 6, .1, deck + K.cable - 6, far, K.dark);
  G.add(wholeOf(parts)); return deck + K.cable;
}
const CABLECAR_SIDE_M = 2.6, CABLECAR_MPS = 5; // half the way between its two cables; a gondola's usual speed, Medeu-Shymbulak's
addObject('cablecar', (G, lm, T, { lam, box, cyl, figure, land }) => {
  G.userData.spread = true; // its parts stand each on its own land, the stations and the pylons (userData.stands)
  // the land under a part: the lowest under its footprint, r metres every way, so it stands on a slope
  const low = (x, z, r) => Math.min(...[[0, 0], [r, r], [r, -r], [-r, r], [-r, -r]].map(([a, b]) => land(x + a, z + b))) - G.position.y;
  const last = lm.line.length - 1, chairs = lm.chairs, grey = lam(chairs ? lm.steel : 0x9ba0a4);
  const pts = lm.line.map((p, i) => { const q = proj(p[0], p[1], T.origin); return { x: q.x - lm.x, z: q.z - lm.z, g: low(q.x, q.z, i === 0 || i === last ? 14 : 1.2) }; });
  pts.forEach((p, i) => { p.top = p.g + (i === 0 || i === last ? chairs ? CABLECAR_CHAIR_M : CABLECAR_CABIN_M : (lm.pylon || 26)); });
  const dir = (i) => { const a = pts[Math.max(0, i - 1)], b = pts[Math.min(last, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1; return { x: (b.x - a.x) / L, z: (b.z - a.z) / L }; };
  if (lm.station) pts[0].top = cableStation(G, lm, T, land, dir(0));
  // the stations, long along the line; the pylons, tapering to a cross-beam that carries both cables
  (lm.station ? [last] : [0, last]).forEach(i => {
    const d = dir(i);
    if (chairs) {
      const { x, z, g } = pts[i], turn = Math.atan2(d.x, d.z), put = (m, a) => { m.position.x += d.x * a; m.position.z += d.z * a; m.rotation.y = turn; return m; };
      [-2.6, 2.6].forEach(a => { put(box(.7, CABLECAR_CHAIR_M + .5, .7, grey, x, g - .5, z), a).userData.stands = true; });
      put(box(.8, .5, 8, grey, x, g + CABLECAR_CHAIR_M, z), 0); put(box(2.6, 2.3, 6, lam(lm.box), x, g + CABLECAR_CHAIR_M + .5, z), 0);
      cyl(2.6, 2.6, .18, grey, x, g + CABLECAR_CHAIR_M - .3, z, 12);
      return;
    }
    const st = box(12, 10, 26, 0xd9d4c8, pts[i].x, pts[i].g - .5, pts[i].z), roof = box(15, 1, 30, 0x6e7377, pts[i].x, pts[i].g + 9.5, pts[i].z);
    st.rotation.y = roof.rotation.y = Math.atan2(d.x, d.z); st.userData.stands = true;
    const k = i ? -13 : 13; box(9, 5.6, .4, 0x2a2f33, pts[i].x + d.x * k, pts[i].g + 3.2, pts[i].z + d.z * k).rotation.y = st.rotation.y; // the opening its cabins go in and out by
  });
  for (let i = 1; i < last; i++) {
    const p = pts[i], d = dir(i);
    cyl(chairs ? .2 : .45, chairs ? .3 : 1.1, p.top - p.g, grey, p.x, p.g - .3, p.z, 6).userData.stands = true;
    const beam = box(6.4, chairs ? .25 : .7, chairs ? .25 : .7, grey, p.x, p.top - .4, p.z); beam.rotation.y = Math.atan2(d.x, d.z);
  }
  // two cables 5.2 m apart, sagging between their supports; the cabins spread along the way up and the way down
  const wires = [], spots = [];
  for (const side of [-CABLECAR_SIDE_M, CABLECAR_SIDE_M]) {
    const line = [];
    for (let i = 0; i < last; i++) {
      const a = pts[i], b = pts[i + 1], da = dir(i), db = dir(i + 1), span = Math.hypot(b.x - a.x, b.z - a.z), sag = Math.min(30, span * .035);
      for (let k = 0; k <= 12; k++) {
        const f = k / 12, nx = (da.z * (1 - f) + db.z * f) * side, nz = -(da.x * (1 - f) + db.x * f) * side;
        line.push(new THREE.Vector3(a.x + (b.x - a.x) * f + nx, a.top + (b.top - a.top) * f - sag * 4 * f * (1 - f), a.z + (b.z - a.z) * f + nz));
      }
    }
    for (let i = 0; i + 1 < line.length; i++) wires.push(line[i], line[i + 1]);
    spots.push(line);
  }
  const g = new THREE.BufferGeometry().setFromPoints(wires);
  G.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x3b3e42 })));
  if (chairs) {
    figure(k => { // a hanger, a board to sit on and one behind it, away from where it goes
      for (let i = 0; i < chairs; i++) {
        const line = spots[i % 2], j = Math.min(line.length - 2, Math.round((i + .5) / chairs * (line.length - 1))), { x, y, z } = line[j], d = dir(Math.floor(j / 13)), way = Math.atan2(d.x, d.z), back = i % 2 ? .28 : -.28;
        k.box(.08, 2, .08, 0x3b3e42, x, y - 2, z, way); k.box(1.7, .1, .5, lm.seat, x, y - 2.1, z, way); k.box(1.7, .6, .1, lm.seat, x + d.x * back, y - 1.95, z + d.z * back, way);
      }
    });
    return;
  }
  // the way round: up the one cable, half a turn past the upper station, down the other and half a turn past the lower
  const half = (i, k) => Array.from({ length: 7 }, (_, j) => {
    const a = (j + 1) / 8 * Math.PI, d = dir(i), c = Math.cos(a) * CABLECAR_SIDE_M * k, f = Math.sin(a) * CABLECAR_SIDE_M * k;
    return new THREE.Vector3(pts[i].x - d.z * c + d.x * f, pts[i].top, pts[i].z + d.x * c + d.z * f);
  });
  const way = [...spots[0], ...half(last, 1), ...spots[1].reverse(), ...half(0, -1), spots[0][0]], far = [0];
  for (let i = 1; i < way.length; i++) far.push(far[i - 1] + way[i].distanceTo(way[i - 1]));
  // a cabin, its windows all round, on its hanger under the cable; all of them one mesh of instances
  const n = lm.cabins || 16, one = fairyFigure(k => {
    k.box(2.2, 2.4, 2.4, 0xc8372f, 0, -4.2, 0); k.box(2.28, .8, 2.48, 0x2d3a45, 0, -3.4, 0); k.cyl(.06, .06, 1.8, 0x3b3e42, 0, -1.9, 0, 4);
  }, null, fairyMaterials()).children[0];
  const cabins = new THREE.InstancedMesh(one.geometry, one.material, n), M = new THREE.Matrix4(), total = far[far.length - 1];
  cabins.name = 'cabins'; cabins.frustumCulled = false; G.add(cabins); // its bounds are not worked out anew as they go
  G.userData.tick = t => {
    for (let k = 0; k < n; k++) {
      const s = (k / n * total + t * (lm.speed || CABLECAR_MPS)) % total;
      let lo = 0, hi = far.length - 1;
      while (hi - lo > 1) { const m = (lo + hi) >> 1; if (far[m] <= s) lo = m; else hi = m; }
      const a = way[lo], b = way[hi], f = (s - far[lo]) / (far[hi] - far[lo] || 1);
      M.makeRotationY(Math.atan2(b.x - a.x, b.z - a.z)).setPosition(a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f, a.z + (b.z - a.z) * f);
      cabins.setMatrixAt(k, M);
    }
    cabins.instanceMatrix.needsUpdate = true;
  };
  G.userData.tick(0);
});
