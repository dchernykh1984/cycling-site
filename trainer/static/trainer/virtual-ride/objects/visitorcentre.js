'use strict';
/* A visitor centre in the mountains, as Ayusai's is (the maintainer's photographs, 2026-12-13): three low houses of
   dark timber under single-pitch roofs of grey metal, joined in a row, the two at its ends standing forward of the
   one between them; tall glass in their fronts and gables; a deck of boards in the yard between them, a fire bowl of
   stacked logs on it. It fronts the route's road. Its sizes are read off the photographs, not measured.
   Boards laid from the road's side lead to its yard.
   lm.bears, [latitude, longitude]: the carved wooden bears that stand by it (OpenStreetMap's "Three Bears") -- one
   upright, as tall as two people, and two cubs, on a slab of stone. The sight spreads over the land: its houses stand
   on the ground levelled for them (the pad), the bears on the land where they are. */
const WALK_MAX_M = 80; // no boardwalk is laid further than this
const CENTRE = { wings: [[-16, 12, 16, 4.1, 6.4], [16.5, 11, 13, 3.9, 5.8]], hall: [22, 8, 3.5, 4.3], deck: [21, 8.5], foot: 2.2, margin: 5 };
addObject('visitorcentre', (G, lm, T, { lam, land }) => {
  G.userData.spread = true;
  // its front to the road: the way from it to the route there
  const o = sampleAt(T, lm.s, {}), fx = o.x - lm.x, fz = o.z - lm.z;
  G.rotation.y = Math.atan2(fx, fz);
  // its floor over the highest of the land as drawn under its houses and yard -- the land's planes lie metres off its
  // shape, and set by that the yard lay under the grass -- its walls going down to the lowest
  {
    const c = Math.cos(G.rotation.y), n = Math.sin(G.rotation.y), under = [];
    for (let x = -23; x <= 23; x += 11.5) for (let z = -8; z <= 9; z += 8.5) under.push(land(lm.x + x * c + z * n, lm.z - x * n + z * c));
    G.position.y = Math.max(...under) + 0.12;
    G.userData.deep = G.position.y - Math.min(...under) + 0.6;
  }
  const BOARDS_M = 3.2; // sixteen boards of the picture across so many metres of a wall
  const foot = Math.max(CENTRE.foot, G.userData.deep);
  const boards = () => {
    const tex = canvasTex(256, 256, (c, cw, ch) => {
      // boards upright, each its own brown, a dark gap between two
      const n = 16, next = rng(31);
      for (let i = 0; i < n; i++) {
        const v = 0.78 + next() * 0.34; c.fillStyle = `rgb(${Math.round(92 * v)},${Math.round(64 * v)},${Math.round(44 * v)})`;
        c.fillRect(i * cw / n, 0, cw / n, ch);
        c.fillStyle = 'rgba(30,18,10,0.55)'; c.fillRect(i * cw / n, 0, 1.5, ch);
      }
      for (let k = 0; k < 220; k++) { c.fillStyle = `rgba(${next() < 0.5 ? '20,12,6' : '150,120,90'},0.10)`; c.fillRect(next() * cw, next() * ch, 1, 6 + next() * 30); }
    });
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    return new THREE.MeshLambertMaterial({ map: tex });
  };
  const glass = (cols, rows) => new THREE.MeshLambertMaterial({ map: canvasTex(64 * cols, 64 * rows, (c, cw, ch) => {
    // panes dark, the sky's light down them, in dark frames
    const sky = c.createLinearGradient(0, 0, 0, ch); sky.addColorStop(0, '#7d95a8'); sky.addColorStop(0.5, '#3c4a57'); sky.addColorStop(1, '#232b33');
    c.fillStyle = sky; c.fillRect(0, 0, cw, ch);
    c.fillStyle = '#1c1a18';
    for (let i = 0; i <= cols; i++) c.fillRect(Math.min(cw - 5, i * 64 - 2.5), 0, 5, ch);
    for (let j = 0; j <= rows; j++) c.fillRect(0, Math.min(ch - 5, j * 64 - 2.5), cw, 5);
  }) });
  const metal = lam(0x6f747a), dark = lam(0x2a2623), timber = boards();
  // the deck's boards, weathered, laid along the row
  const plank = new THREE.MeshLambertMaterial({ map: canvasTex(256, 256, (c, cw, ch) => {
    const next = rng(7);
    for (let i = 0; i < 20; i++) { const v = 0.82 + next() * 0.3; c.fillStyle = `rgb(${Math.round(128 * v)},${Math.round(106 * v)},${Math.round(82 * v)})`; c.fillRect(0, i * ch / 20, cw, ch / 20); c.fillStyle = 'rgba(40,28,18,0.5)'; c.fillRect(0, i * ch / 20, cw, 1.5); }
  }) });
  const put = (mesh, x, y, z) => { mesh.position.set(x, y, z); G.add(mesh); return mesh; };
  // a house under a single pitch: w along the row, d deep, its eaves lowAt high at the front and highAt at the back --
  // its roof seen from the road
  const house = (x, z, w, d, lowAt, highAt) => {
    const side = new THREE.Shape([[-d / 2, -foot], [d / 2, -foot], [d / 2, lowAt], [-d / 2, highAt]].map(p => new THREE.Vector2(p[0], p[1])));
    const shape = new THREE.ExtrudeGeometry(side, { depth: w, bevelEnabled: false }), at = shape.attributes.position, nm = shape.attributes.normal, uv = shape.attributes.uv;
    // its boards upright on every wall: across a wall by where a point is along it -- along the row on its long
    // walls, across the row on its gables -- and up it by its height; an extruded shape's own places for a picture
    // run along its outline in metres, the boards a centimetre wide and lying
    for (let i = 0; i < at.count; i++) uv.setXY(i, (Math.abs(nm.getZ(i)) > 0.5 ? at.getX(i) : at.getZ(i)) / BOARDS_M, at.getY(i) / BOARDS_M);
    const body = new THREE.Mesh(shape, timber);
    body.rotation.y = -Math.PI / 2; put(body, x + w / 2, 0, z); // its profile across the row, its length along it
    // the roof: a slab along the pitch, out over the walls
    const run = Math.hypot(d, highAt - lowAt), roof = new THREE.Mesh(new THREE.BoxGeometry(w + 1, 0.22, run + 1.2), metal);
    roof.rotation.x = Math.atan2(highAt - lowAt, d); put(roof, x, (lowAt + highAt) / 2 + 0.16, z);
    return { front: z + d / 2 };
  };
  const [hw, hd, hLow, hHigh] = CENTRE.hall;
  house(0, -hd / 2, hw, hd, hLow, hHigh);
  put(new THREE.Mesh(new THREE.BoxGeometry(hw - 3, 2.6, 0.12), glass(9, 2)), 0, 1.45, 0.08); // the hall's glass onto the yard
  CENTRE.wings.forEach(([x, w, d, low, high], k) => {
    const at = house(x, d / 2 - hd, w, d, low, high);
    // tall glass in its front, a door's dark frame in it, and a window to the yard in its inner side
    put(new THREE.Mesh(new THREE.BoxGeometry(w - 2.4, low - 0.9, 0.12), glass(5, 2)), x, (low - 0.9) / 2 + 0.35, at.front + 0.08);
    put(new THREE.Mesh(new THREE.BoxGeometry(1.3, 2.3, 0.2), dark), x - w / 4, 1.15, at.front + 0.1);
    const inner = put(new THREE.Mesh(new THREE.BoxGeometry(d * 0.45, 2.3, 0.12), glass(4, 2)), x + (k ? -1 : 1) * (w / 2 + 0.08), 1.5, at.front - d * 0.3);
    inner.rotation.y = Math.PI / 2;
  });
  // the yard's deck of boards, a step over the ground, and the fire bowl: split logs stacked in a ring, their ends out
  const [dw, dd] = CENTRE.deck;
  put(new THREE.Mesh(new THREE.BoxGeometry(dw, 0.3 + foot, dd), plank), 0, (0.3 - foot) / 2, dd / 2 + 0.1);
  const log = new THREE.CylinderGeometry(0.09, 0.09, 0.5, 6), wood = lam(0xb98d5e), bowl = new THREE.InstancedMesh(log, wood, 3 * 22), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler();
  for (let row = 0; row < 3; row++) for (let i = 0; i < 22; i++) {
    const a = (i + row * 0.5) / 22 * Math.PI * 2;
    M.compose(new THREE.Vector3(Math.sin(a) * 0.95, 0.4 + row * 0.19, dd / 2 + Math.cos(a) * 0.95), Q.setFromEuler(E.set(Math.PI / 2, 0, -a, 'ZYX')), new THREE.Vector3(1, 1, 1));
    bowl.setMatrixAt(row * 22 + i, M);
  }
  G.add(bowl);
  put(new THREE.Mesh(new THREE.CylinderGeometry(1.25, 1.25, 0.08, 20), dark), 0, 0.99, dd / 2);
  // Boardwalks (the maintainer, 2026-12-13: boards laid from the road lead to the centre): one from the road's side
  // straight to the yard's deck, one from the bears along to it. Each lies a hand over the land it crosses, its boards
  // across it. A point of the sight's own frame out in the world, and back:
  const turn = G.rotation.y, cos = Math.cos(turn), sin = Math.sin(turn);
  const out = (x, z) => [lm.x + x * cos + z * sin, lm.z - x * sin + z * cos], back = (wx, wz) => [(wx - lm.x) * cos - (wz - lm.z) * sin, (wx - lm.x) * sin + (wz - lm.z) * cos];
  const walk = (from, to, wide) => {
    const long = Math.hypot(to[0] - from[0], to[1] - from[1]), n = Math.max(2, Math.ceil(long / 1.5)), ax = (to[1] - from[1]) / long * wide / 2, az = -(to[0] - from[0]) / long * wide / 2;
    const P = [], U = [], I = [];
    for (let i = 0; i <= n; i++) {
      const x = from[0] + (to[0] - from[0]) * i / n, z = from[1] + (to[1] - from[1]) * i / n, [wx, wz] = out(x, z);
      // onto the deck at its end: no lower than the deck's own boards there
      const y = Math.max(land(wx, wz) - G.position.y + 0.22, i === n ? to[2] ?? -Infinity : -Infinity);
      P.push(x - ax, y, z - az, x + ax, y, z + az); U.push(0, long * i / n / 2.6, wide / 2.6, long * i / n / 2.6);
      if (i) { const k = 2 * i; I.push(k - 2, k, k - 1, k, k + 1, k - 1); }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.setIndex(I); g.computeVertexNormals();
    const boardwalk = new THREE.Mesh(g, walked); G.add(boardwalk);
  };
  const walked = plank.clone(); walked.map = plank.map.clone(); walked.map.wrapS = walked.map.wrapT = THREE.RepeatWrapping; walked.map.rotation = Math.PI / 2; walked.side = THREE.DoubleSide;
  const toRoad = Math.hypot(fx, fz) - (T.route.width || 7) / 2 - 1.2;
  // from a road that passes by it: a sight is drawn for a route up to 1.3 km off, and no boards run that far
  if (toRoad > dd + 2 && toRoad < WALK_MAX_M) walk([0, toRoad], [0, dd + 0.1, 0.31], 2.4);
  // the bears, where they stand: carved of one wood, weathered grey
  if (lm.bears) {
    const q = proj(lm.bears[0], lm.bears[1], T.origin), B = new THREE.Group(), [bx, bz] = back(q.x, q.z);
    // in the sight's own turned frame, on the land there, facing the road as the houses do
    B.position.set(bx, land(q.x, q.z) - G.position.y, bz);
    G.add(B);
    // and the boards from them to the yard: round the near house's outer corner and along its front -- a straight
    // line to the deck ran through the house wherever the bears stand behind its front (review, 2026-12-13)
    const side = Math.sign(bx || 1), ahead = Math.max(...CENTRE.wings.map(([, , d]) => d)) - CENTRE.hall[1] + 2.5, far = Math.hypot(bx, bz);
    if (far > 26 && far < WALK_MAX_M) {
      // out to the side first where they stand behind the houses, within their width: then round the corner
      const from = [bx - side * 2.4, bz + 1.5], aside = Math.abs(from[0]) < 25 && from[1] < ahead ? [[side * 25, from[1]]] : [];
      const turns = [from, ...aside, [side * 25, ahead], [side * (dw / 2 - 1.2), ahead], [side * (dw / 2 - 1.2), dd + 0.1, 0.31]];
      for (let i = 1; i < turns.length; i++) walk(turns[i - 1], turns[i], 1.8);
    }
    const carved = new THREE.MeshLambertMaterial({ map: canvasTex(128, 128, (c, cw, ch) => {
      c.fillStyle = '#8b7d6c'; c.fillRect(0, 0, cw, ch);
      const next = rng(17); // the chisel's strokes, short, down the grain
      for (let k = 0; k < 500; k++) { c.fillStyle = next() < 0.5 ? 'rgba(52,44,36,0.28)' : 'rgba(190,178,160,0.22)'; c.fillRect(next() * cw, next() * ch, 1.5, 4 + next() * 10); }
    }) });
    const part = (g, x, y, z, rx = 0, rz = 0, to = B) => { const m = new THREE.Mesh(g, carved); m.position.set(x, y, z); m.rotation.set(rx, 0, rz); to.add(m); return m; };
    const ball = (r, sx = 1, sy = 1, sz = 1) => new THREE.SphereGeometry(r, 14, 10).scale(sx, sy, sz);
    const limb = (r0, r1, h) => new THREE.CylinderGeometry(r1, r0, h, 10);
    const turned = pts => new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), 14);
    const head = (to, r, x, y, z) => {
      part(ball(r, 1, 0.95, 1.05), x, y, z, 0, 0, to); part(limb(r * 0.5, r * 0.36, r * 0.9), x, y - r * 0.12, z + r * 0.95, Math.PI / 2, 0, to); // its muzzle
      part(ball(r * 0.16), x, y - r * 0.05, z + r * 1.42, 0, 0, to).material = dark; // its nose
      [-1, 1].forEach(k => part(ball(r * 0.3, 1, 1, 0.6), x + k * r * 0.68, y + r * 0.78, z - r * 0.05, 0, 0, to));
    };
    // the slab of stone they stand on
    part(new THREE.DodecahedronGeometry(1.9, 1).scale(1, 0.16, 0.78), 0.3, 0.05, 0).material = lam(0x8d8a84);
    // the bear upright, roaring, its paws held before its chest
    const up = new THREE.Group(); up.position.set(-0.6, 0.3, 0); B.add(up);
    [-1, 1].forEach(k => { part(limb(0.3, 0.25, 1.05), k * 0.34, 0.52, 0, 0, 0, up); part(ball(0.3, 1, 0.5, 1.35), k * 0.34, 0.1, 0.12, 0, 0, up); });
    part(turned([[0, 0.85], [0.5, 0.9], [0.66, 1.3], [0.62, 1.8], [0.5, 2.2], [0.3, 2.45], [0, 2.5]]), 0, 0, 0, 0, 0, up);
    [-1, 1].forEach(k => { part(limb(0.2, 0.16, 0.85), k * 0.56, 1.95, 0.32, -1.05, k * 0.12, up); part(ball(0.19, 1, 0.8, 1.2), k * 0.5, 1.72, 0.74, 0, 0, up); });
    head(up, 0.38, 0, 2.72, 0.1);
    // a cub on all fours beside it, and one sitting
    const cub = new THREE.Group(); cub.position.set(1.15, 0.3, 0.25); cub.rotation.y = -0.5; B.add(cub);
    part(ball(0.36, 0.95, 0.9, 1.5), 0, 0.62, 0, 0, 0, cub);
    [[-0.2, 0.36], [0.2, 0.36], [-0.2, -0.36], [0.2, -0.36]].forEach(([x, z]) => part(limb(0.13, 0.11, 0.5), x, 0.25, z, 0, 0, cub));
    head(cub, 0.25, 0, 0.82, 0.55);
    const sat = new THREE.Group(); sat.position.set(1.6, 0.3, -0.75); sat.rotation.y = 0.6; B.add(sat);
    part(turned([[0, 0], [0.34, 0.05], [0.4, 0.35], [0.3, 0.7], [0.18, 0.88], [0, 0.9]]), 0, 0, 0, 0, 0, sat);
    [-1, 1].forEach(k => { part(limb(0.1, 0.09, 0.42), k * 0.26, 0.5, 0.2, -0.9, 0, sat); part(ball(0.13, 1, 0.7, 1.4), k * 0.22, 0.1, 0.36, 0, 0, sat); });
    head(sat, 0.22, 0, 1.06, 0.05);
  }
}, (lm, T) => {
  // the ground levelled under its houses and its yard, turned as it stands
  const o = sampleAt(T, lm.s, {}), fx = o.x - lm.x, fz = o.z - lm.z, L = Math.hypot(fx, fz) || 1, ux = fz / L, uz = -fx / L, vx = fx / L, vz = fz / L;
  const at = (a, b) => [lm.x + ux * a + vx * b, lm.z + uz * a + vz * b];
  return { ring: [at(-23, -9), at(23, -9), at(23, 10), at(-23, 10)], y: terrainH(T, lm.x, lm.z) + 0.1, margin: CENTRE.margin };
});
