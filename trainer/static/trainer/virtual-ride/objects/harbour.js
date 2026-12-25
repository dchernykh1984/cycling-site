'use strict';
/* A fishing shelter: breakwaters of dumped rock, lm.moles, [{ pts: [[latitude, longitude], ...], w, h }, ...], each along its
   line from the shore to its end, w metres wide at the water and h over it, of the colours lm.rock; a quay's concrete
   lm.quay, its outlines, lm.concrete, HARBOUR_QUAY_M over the water; boats moored side by side across the lines lm.moor,
   [[from, to, how many], ...], each of one of lm.boats' colours with its awning; the rubble cone of a light at lm.light.
   lm.basin is the water it shelters and the bay beside it, as the coast runs on the map: the land there, tens of metres to a
   cell, is laid below the sea (a pad). */
const HARBOUR_QUAY_M = 1.2, HARBOUR_DEEP_M = 3, HARBOUR_STEP_M = 3, HARBOUR_SHORE = .12, HARBOUR_UNDER_M = .6;
addObject('harbour', (G, lm, T, { figure }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // on the sea's own level
  const at = p => { const q = xzOf(T, p); return [q.x - lm.x, q.z - lm.z]; };
  figure(k => {
    lm.quay.forEach(ring => k.slab(ring.map(p => { const [x, z] = at(p); return [x, -z]; }), HARBOUR_QUAY_M + HARBOUR_DEEP_M, lm.concrete, 0, (HARBOUR_QUAY_M - HARBOUR_DEEP_M) / 2, 0, 0, -Math.PI / 2));
    lm.moor.forEach(([a, b, n], row) => {
      const [x0, z0] = at(a), [x1, z1] = at(b), across = Math.atan2(x1 - x0, z1 - z0) + Math.PI / 2;
      for (let i = 0; i < n; i++) {
        const f = (i + .5) / n, size = .8 + .45 * hash2(i, row), L = 7 * size, w = 2.4 * size, ry = across + (hash2(row, i) - .5) * .3, x = x0 + (x1 - x0) * f, z = z0 + (z1 - z0) * f, c = lm.boats[Math.floor(hash2(i + 3, row) * lm.boats.length)];
        const on = (a) => [x + Math.sin(ry) * a, z + Math.cos(ry) * a];
        k.slab([[-w / 2, -L / 2], [w / 2, -L / 2], [w / 2, L * .15], [0, L / 2], [-w / 2, L * .15]].map(([u, v]) => [u, -v]), 1.1, c, x, .45, z, ry, -Math.PI / 2);
        k.box(w * .7, 1.3, L * .28, '#f2f2ee', ...[on(-L * .05)].flatMap(([u, v]) => [u, 1, v]), ry);
        const [ax, az] = on(-L * .28); k.box(w * .95, .08, L * .42, c === lm.boats[0] ? lm.boats[1] : lm.boats[0], ax, 2.5, az, ry); k.cyl(.04, .04, 1.6, '#8f979b', ax, .95, az, 4);
      }
    });
    if (lm.light) { const [x, z] = at(lm.light); k.cone(1.2, 5, lm.rock[1], x, lm.moles[0].h - .5, z, 5); }
  });
  const P = [], C = [], c = new THREE.Color(), tones = lm.rock.map(r => new THREE.Color(r));
  lm.moles.forEach(({ pts, w, h }) => {
    const line = along(pts.map(p => xzOf(T, p)), HARBOUR_STEP_M), last = line.length - 1, prof = [[-.5, -HARBOUR_DEEP_M / h], [-.42, .1], [-.2, .85], [.2, .85], [.42, .1], [.5, -HARBOUR_DEEP_M / h]];
    // its section every few metres, its rocks' corners pushed about; the first and the last drawn in and down: a mole's rounded ends
    const rows = line.map((p, i) => {
      const a = line[Math.max(0, i - 1)], b = line[Math.min(last, i + 1)], l = Math.hypot(b.x - a.x, b.z - a.z) || 1, nx = -(b.z - a.z) / l, nz = (b.x - a.x) / l, end = !i || i === last;
      return prof.map(([u, v], j) => { const r = (hash2(i, j) - .5) * 1.1, s = u * w * (end ? .35 : 1) + r; return [p.x + nx * s - lm.x, v * h * (end && v > 0 ? .5 : 1) + (hash2(j, i) - .5) * .9, p.z + nz * s - lm.z]; });
    });
    for (let i = 0; i < last; i++) for (let j = 0; j + 1 < prof.length; j++) [[rows[i][j], rows[i + 1][j], rows[i][j + 1]], [rows[i][j + 1], rows[i + 1][j], rows[i + 1][j + 1]]].forEach((tri, t) => {
      c.copy(tones[Math.floor(hash2(i * 2 + t, j) * tones.length)]).multiplyScalar(.85 + .3 * hash2(j, i * 2 + t)); tri.forEach(q => { P.push(...q); C.push(c.r, c.g, c.b); });
    });
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })));
}, (lm, T) => ({ ring: lm.basin.map(p => { const q = xzOf(T, p); return [q.x, q.z]; }), y: -HARBOUR_DEEP_M, level: -HARBOUR_UNDER_M, slope: HARBOUR_SHORE, margin: 1 }));
