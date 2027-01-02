'use strict';
/* A skating rink on the floor of a valley: its ice as OpenStreetMap outlines it (lm.ice, [[latitude, longitude], ...],
   a speed skater's oval and the field inside it), the oval's lanes drawn on it, the stands rising round it in rows
   of seats to an outer wall, and floodlight masts where the map has them (lm.masts). lm.front: what stands before it to
   the road, as Medeu's (rinkFront). */
// A lattice mast's metres: its height, its width at the foot and at the top, its panels. The front: a white slab tower with the
// place's name down it, both ways; a row of flagpoles on the wall from it to a white curved panel with a relief of our own,
// on blocks; the wall itself in square relief panels; below it a gallery under a flat roof, its plan a ring of places; and at the other end
// an entry tower, its windows one brown strip, from which a wall comes down to the land
const RINK_MAST = { h: 35, wide: [3, 1.4], panels: 6, steel: 0x9aa0a4 };
const RINK_FRONT = { tower: [5, 51, 2.4], poles: 13, pole: 12, panel: 11, gallery: 6, entry: [6, 15, 5], white: 0xf1f1ec, pale: 0xd8d2c3, beige: 0xc9b795, grey: 0xc4c2bb, brown: 0x6d4a35, dark: 0x2f3437, red: '#c3262e',
  name: { ru: ['МЕДЕУ', 'КАТОК'], kk: ['МЕДЕУ', 'МҰЗ АЙДЫНЫ'], en: ['MEDEU', 'ICE RINK'] } };
function rinkFront(G, lm, T, { figure, land }, top, edge, squares) {
  const F = lm.front, K = RINK_FRONT, at = p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; }, parts = [], foot = ([x, z]) => land(lm.x + x, lm.z + z) - G.position.y - 1;
  const ring = F.gallery.map(at); parts.push([blockOf(ring, -1.5, K.gallery - 1), K.pale], [blockOf(ring, K.gallery - 1, K.gallery), K.beige]);
  // the panel: an arc from a to b, its middle out to the road by a tenth of its length
  const [a, b] = F.panel.map(at), L = Math.hypot(b[0] - a[0], b[1] - a[1]), ux = (b[0] - a[0]) / L, uz = (b[1] - a[1]) / L, k0 = -uz * a[0] + ux * a[1] > 0 ? 1 : -1, low = top + 1.6;
  const arc = (u, out) => { const bow = L * .1 * 4 * u * (1 - u) + out; return [a[0] + ux * L * u - uz * k0 * bow, a[1] + uz * L * u + ux * k0 * bow]; }, N = 12, us = Array.from({ length: N + 1 }, (_, i) => i / N);
  parts.push([blockOf([...us.map(u => arc(u, .4)), ...us.map(u => arc(1 - u, -.4))], low, low + K.panel), K.white]);
  const [ex, ez] = at(F.entry[0]), wall = at(F.entry[1]); parts.push([slabOf([ex, ez], wall, .8, Math.min(foot([ex, ez]), foot(wall)), 11, 3), K.pale]);
  const m = wholeOf(parts); m.name = 'front'; G.add(m);
  const [tx, tz] = at(F.tower), road = sampleAt(T, routeNearest(T, lm.x + tx, lm.z + tz).s, {}), turn = F.way * -Math.PI / 180 + Math.PI, [w, h, d] = K.tower;
  figure(k => {
    k.box(w, h + 2, d, K.white, tx, -2, tz, turn); for (let y = 2.5; y < h; y += 2.5) k.box(w + .06, .1, d + .06, K.grey, tx, y, tz, turn); // its slabs' joints
    edge([tx, tz], a, K.poles).forEach(([x, z]) => k.cyl(.07, .11, K.pole + 1, K.white, x, top - 1, z, 6));
    const [px, pz] = at(F.pole); k.cyl(.08, .14, 21, K.white, px, foot([px, pz]), pz, 6);
    [.14, .38, .62, .86].forEach(u => { const [x, z] = arc(u, -.2); k.box(2.6, low + .1, 1.6, K.pale, x, 0, z, Math.atan2(-uz * k0, ux * k0)); });
    // the relief: waves across two thirds of it, and a sun
    const on = (u, v) => { const [x, z] = arc(u, .55); return [x, low + v, z]; };
    for (let r = 0; r < 4; r++) for (let i = 0; i < 20; i++) { const p = j => { const u = .12 + .6 * j / 20; return on(u, 2.4 + r * 1.3 + Math.sin(j * .55 + r) * .7); }; k.bar(p(i), p(i + 1), .22, .22, K.dark); }
    for (let i = 0; i < 16; i++) { const p = j => on(.84 + Math.cos(j * Math.PI / 8) * 1.7 / L, 7 + Math.sin(j * Math.PI / 8) * 1.7); k.bar(p(i), p(i + 1), .3, .3, K.dark); }
    const [ew, eh, ed] = K.entry, face = Math.atan2(road.x - lm.x - ex, road.z - lm.z - ez);
    k.box(ew, eh + 2, ed, K.pale, ex, -2, ez, face); k.box(ew + 1, .5, ed + 1, K.brown, ex, eh, ez, face); k.box(ew - 1, 1.6, ed - 1, K.pale, ex, eh + .5, ez, face); k.box(ew + .4, .4, ed + .4, K.brown, ex, eh + 2.1, ez, face);
    k.box(2.2, 11, .3, K.brown, ex + Math.sin(face) * ed / 2, 1, ez + Math.cos(face) * ed / 2, face);
    for (let y = 1.6; y < 11; y += 2.6) k.box(1.5, 1.9, .1, K.dark, ex + Math.sin(face) * (ed / 2 + .18), y, ez + Math.cos(face) * (ed / 2 + .18), face);
  });
  const words = printed(new THREE.MeshBasicMaterial({ alphaTest: .5, map: canvasTex(128, 512, (g, W, H) => {
    g.clearRect(0, 0, W, H); g.fillStyle = K.red; g.textAlign = 'center'; g.textBaseline = 'middle';
    written(K.name).forEach((word, i) => { const px = i ? 40 : 76; g.font = `900 ${px}px Golos Text, sans-serif`; [...word].forEach((c, j) => g.fillText(c, W * (i ? .8 : .32), px * (.62 + j * (i ? 1.12 : 1.16)))); });
  }) }));
  [0, Math.PI].forEach(back => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w - .6, (w - .6) * 4), words), f = turn + back; m.position.set(tx + Math.sin(f) * (d / 2 + .08), h - 1 - (w - .6) * 2, tz + Math.cos(f) * (d / 2 + .08)); m.rotation.y = f; G.add(m); });
  squares([tx, tz], [ex, ez], K.gallery + .4, top - .5);
}
const RINK_DEPTH = 20, rinkLevel = (lm, T) => nearest(T, lm.x, lm.z).y - 1; // the ice lies on the valley's floor
addObject('rink', (G, lm, T, { cyl, box, sink, figure, land }) => {
  G.position.y = rinkLevel(lm, T);
  let ring = lm.ice.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; });
  if (ring.length > 2 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]) ring.pop();
  let area = 0; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; area += p[0] * q[1] - q[0] * p[1]; });
  if (area < 0) ring = ring.reverse(); // one way round, so "out" is the same side all along
  const n = ring.length, cx = ring.reduce((s, p) => s + p[0], 0) / n, cz = ring.reduce((s, p) => s + p[1], 0) / n;
  // each point's way out of the ice: the mean of its two edges' outward normals
  const out = ring.map((p, i) => {
    const a = ring[(i + n - 1) % n], b = ring[(i + 1) % n], ex = b[0] - a[0], ez = b[1] - a[1], l = Math.hypot(ex, ez) || 1;
    return [ez / l, -ex / l];
  });
  if ((ring[0][0] - cx) * out[0][0] + (ring[0][1] - cz) * out[0][1] < 0) out.forEach(o => { o[0] = -o[0]; o[1] = -o[1]; });
  const at = (i, d) => [ring[i][0] + out[i][0] * d, ring[i][1] + out[i][1] * d];
  const mesh = (pos, idx, colors, mat) => {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    if (colors) g.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
    g.setIndex(idx); g.computeVertexNormals(); const m = new THREE.Mesh(g, mat); G.add(m); return m;
  };
  // the ice and the oval's lanes: a red and a blue line four and eight metres in from its edge
  const flat = (pts, y) => { const tris = THREE.ShapeUtils.triangulateShape(pts.map(p => new THREE.Vector2(p[0], p[1])), []), pos = []; pts.forEach(p => pos.push(p[0], y, p[1])); return { pos, idx: tris.flat() }; };
  const ice = flat(ring, .35); mesh(ice.pos, ice.idx, null, new THREE.MeshLambertMaterial({ color: 0xe9f4fb, side: THREE.DoubleSide }));
  [[-4, 0xc8372f], [-8, 0x2a63b0]].forEach(([d, c]) => {
    const pts = []; for (let i = 0; i <= n; i++) { const p = at(i % n, d); pts.push(new THREE.Vector3(p[0], .4, p[1])); }
    G.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: c })));
  });
  // the stands: rows rising from the ice's barrier to the outer wall, blue and red seats in turn
  const ROWS = 8, DEPTH = RINK_DEPTH, RISE = 12, pos = [], col = [], idx = [], c = new THREE.Color(), seat = [0x2a63b0, 0xc8372f];
  for (let k = 0; k < ROWS; k++) { // a row of its own colour: its two edges' points apart from the next row's
    c.setHex(seat[k % 2]);
    for (const e of [k, k + 1]) for (let i = 0; i < n; i++) { const p = at(i, 2 + DEPTH * e / ROWS); pos.push(p[0], 1.2 + RISE * e / ROWS, p[1]); col.push(c.r, c.g, c.b); }
    const o = 2 * k * n;
    for (let i = 0; i < n; i++) { const a = o + i, b = o + (i + 1) % n; idx.push(a, b, b + n, a, b + n, a + n); }
  }
  mesh(pos, idx, col, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }));
  // the outer wall, from under the ground to the top row; the barrier round the ice
  const wall = [], wi = [], top = 1.2 + RISE, foot = -3 - sink;
  for (let i = 0; i < n; i++) { const p = at(i, 2 + DEPTH); wall.push(p[0], top, p[1], p[0], foot, p[1]); }
  for (let i = 0; i < n; i++) { const a = 2 * i, b = 2 * ((i + 1) % n); wi.push(a, b, a + 1, b, b + 1, a + 1); }
  mesh(wall, wi, null, new THREE.MeshLambertMaterial({ color: 0xb8b4aa, side: THREE.DoubleSide }));
  const rail = [], ri = [];
  for (let i = 0; i < n; i++) { const p = at(i, 1); rail.push(p[0], 1.4, p[1], p[0], .3, p[1]); }
  for (let i = 0; i < n; i++) { const a = 2 * i, b = 2 * ((i + 1) % n); ri.push(a, b, a + 1, b, b + 1, a + 1); }
  mesh(rail, ri, null, new THREE.MeshLambertMaterial({ color: 0xf2f2ee, side: THREE.DoubleSide }));
  if (lm.front) {
    // the outer wall from a place to another, the shorter way round, d metres off the ice, as so many points evenly along it
    const edge = (p, q, count, d = DEPTH + 1.2) => {
      const near = ([x, z]) => ring.reduce((best, r, i) => Math.hypot(r[0] - x, r[1] - z) < Math.hypot(ring[best][0] - x, ring[best][1] - z) ? i : best, 0), i0 = near(p), on = (near(q) - i0 + n) % n, way = on > n / 2 ? -1 : 1;
      const line = Array.from({ length: (way > 0 ? on : n - on) + 1 }, (_, i) => at((i0 + way * i + n * 2) % n, d)), far = [0]; line.forEach((r, i) => { if (i) far.push(far[i - 1] + Math.hypot(r[0] - line[i - 1][0], r[1] - line[i - 1][1])); });
      return Array.from({ length: count || Math.round(far[far.length - 1] / 3) + 1 }, (_, i, all) => { const s = far[far.length - 1] * i / ((count || Math.round(far[far.length - 1] / 3) + 1) - 1), j = Math.max(1, far.findIndex(f => f >= s - 1e-6)), f = (s - far[j - 1]) / (far[j] - far[j - 1]); return [0, 1].map(k => line[j - 1][k] + (line[j][k] - line[j - 1][k]) * f); });
    };
    rinkFront(G, lm, T, { figure, land }, top, edge, (p, q, y0, y1) => { // the wall in square panels, each a shade off the next
      const line = edge(p, q, 0, 2 + DEPTH + .1), rows = Math.round((y1 - y0) / 3), h = (y1 - y0) / rows, P = [], C = [], I = [];
      line.slice(1).forEach((b, i) => { for (let r = 0; r < rows; r++) {
        const a = line[i], v = P.length / 3; c.set((i + r) % 2 ? 0xc4c2bb : 0xaeaca5);
        [[.04, .05], [.96, .05], [.96, .95], [.04, .95]].forEach(([u, w]) => { P.push(a[0] + (b[0] - a[0]) * u, y0 + h * (r + w), a[1] + (b[1] - a[1]) * u); C.push(c.r, c.g, c.b); }); I.push(v, v + 1, v + 2, v, v + 2, v + 3);
      } });
      mesh(P, I, C, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }));
    });
  }
  if (lm.masts) {
    const K = RINK_MAST;
    figure(k => lm.masts.forEach(p => {
      const q = proj(p[0], p[1], T.origin), x = q.x - lm.x, z = q.z - lm.z, y0 = land(q.x, q.z) - G.position.y - 1, half = y => (K.wide[0] + (K.wide[1] - K.wide[0]) * y / K.h) / 2;
      for (let i = 0; i < K.panels; i++) for (const [u, v, s, t] of [[-1, -1, 1, -1], [1, -1, 1, 1], [1, 1, -1, 1], [-1, 1, -1, -1]]) {
        const [lo, hi] = [i, i + 1].map(j => K.h * j / K.panels), on = (u, v, y) => [x + u * half(y), y0 + y, z + v * half(y)];
        k.bar(on(u, v, lo), on(u, v, hi), .22, .22, K.steel); k.bar(on(u, v, lo), on(s, t, hi), .1, .1, K.steel); k.bar(on(s, t, lo), on(u, v, hi), .1, .1, K.steel);
      }
      k.box(5, 3.6, .5, 0xf4f1e6, x, y0 + K.h - .4, z, Math.atan2(cx - x, cz - z));
    }));
    return;
  }
  // floodlights over the four corners, their lamps turned to the ice
  [.125, .375, .625, .875].forEach(f => {
    const i = Math.floor(f * n) % n, p = at(i, DEPTH + 8);
    cyl(.5, .9, 44, 0x8d9296, p[0], foot + 3, p[1], 8);
    const lamp = box(8, 4, 1.2, 0xf4f1e6, p[0], 44, p[1]);
    lamp.rotation.y = Math.atan2(cx - p[0], cz - p[1]); lamp.rotation.x = -.35;
  });
}, (lm, T) => ({ ring: lm.ice.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), y: rinkLevel(lm, T) - .3, margin: RINK_DEPTH + 25 }));
