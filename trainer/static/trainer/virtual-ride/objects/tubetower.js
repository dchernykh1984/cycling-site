'use strict';
/* A TV tower of a steel tube, as Kok-Tobe's stands -- its lighting project's elevation (sheet AL.2696.KM 3) and photos
   on Wikimedia Commons, 2026-12-21; a lattice mast it never was (the maintainer: "not worked out"): a shaft 13.5 m
   across over a foot 18 m, rings at 39, 44, 127, 161, 215 and 231 m, a pod of two tiers at 173-181 m and a smaller one
   with its windows' band at 239-253 m, over them the antenna striped red and white, lm.h tall in all (372 m unless
   given). One surface turned round its axis, coloured by height; a line up its axis keeps it seen however far it
   stands, as the lattice's lines did. A low round house at its foot. */
addObject('tubetower', (G, lm, T, { lam, cyl, sink }) => {
  const H = lm.h || 372, k = H / 372, base = lm.hill === false ? 0 : -60, deep = lm.hill === false ? sink : 0;
  // on its hill the land of the map's relief is the hill, the tower's foot 60 m under the sight's height; a cone under
  // it, inside the relief where it has the hill, keeps the foot on ground where it would not
  if (lm.hill !== false) { const hill = new THREE.Mesh(new THREE.ConeGeometry(700, 230, 24, 1), lam(0x667a4c)); hill.position.y = -175; G.add(hill); }
  const SHAFT = 0xd8dbde, RING = 0xf0f1f2, BAND = 0x56616c, FOOT = 0xc8ccd0, RED = 0xc4452c, WHITE = 0xefefef;
  // [radius, height, colour] up the tower; a colour changes where two points stand a few centimetres apart
  const prof = [[9.4, 0, FOOT], [8.9, 37.4, FOOT], [10, 38.4, RING], [10, 39.6, RING], [7, 40, SHAFT], [6.8, 43, SHAFT], [9.6, 43.4, RING],
    [9.6, 44.6, RING], [6.75, 45, SHAFT], [6.75, 125.6, SHAFT], [9, 126.3, RING], [9, 127.4, RING], [6.75, 127.7, SHAFT],
    [6.75, 160.3, SHAFT], [9, 161, RING], [9, 162.1, RING], [6.75, 162.4, SHAFT], [6.75, 172.4, SHAFT], [11.2, 173.2, RING],
    [11.8, 174.4, SHAFT], [13.3, 177.9, SHAFT], [13.3, 178, BAND], [13.3, 179.3, BAND], [12.6, 179.5, RING], [12.6, 181, RING],
    [4.8, 181.4, SHAFT], [4.8, 213.4, SHAFT], [7.5, 214.3, RING], [7.5, 215.1, RING], [4.8, 215.4, SHAFT], [4.8, 229.5, SHAFT],
    [7.5, 230.4, RING], [7.5, 231.2, RING], [4.8, 231.5, SHAFT], [4.8, 238.4, SHAFT], [8.6, 239.2, RING], [10, 240.4, RING],
    [10, 240.6, BAND], [10, 244.8, BAND], [9.3, 245.4, RING], [10, 246.1, RING], [10, 246.3, BAND], [10, 251.2, BAND],
    [10, 251.4, RING], [8.8, 252.4, RING], [2.3, 253.2, RING]];
  // the antenna, red and white by 8 m stripes, tapering, with its two platforms
  const radius = y => y < 286.4 ? 2.2 - .3 * (y - 253.2) / 33.2 : y < 312.8 ? 1.9 - .4 * (y - 286.4) / 26.4 : y < 366 ? 1.5 - (y - 312.8) / 53.2 : .5 - .5 * (y - 366) / 6;
  const stripe = y => Math.floor((y - 253.2) / 8) % 2 ? WHITE : RED, ant = [[radius(253.25), 253.25, RED]];
  for (let y = 261.2; y < 372; y += 8) ant.push([radius(y), y - .02, stripe(y - .1)], [radius(y), y + .02, stripe(y + .1)]);
  [[286.4, 3.75], [312.8, 3]].forEach(([y, r]) => ant.push([radius(y), y, stripe(y)], [r, y + .2, RING], [r, y + 1, RING], [radius(y + 1.2), y + 1.2, stripe(y + 1.2)]));
  ant.push([radius(371.4), 371.4, stripe(371.4)], [0, 372, stripe(371.9)]);
  prof.push(...ant.sort((a, b) => a[1] - b[1]));
  const pts = prof.map(([r, y], i) => new THREE.Vector2(r * k, i ? base + y * k : base - deep));
  const g = new THREE.LatheGeometry(pts, 24), n = pts.length, col = new THREE.Color(), c = [];
  for (let v = 0; v < g.attributes.position.count; v++) { col.setHex(prof[v % n][2]); c.push(col.r, col.g, col.b); }
  g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3));
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true })));
  const line = new THREE.BufferGeometry(), top = base + 253.2 * k;
  line.setAttribute('position', new THREE.Float32BufferAttribute([0, base - deep, 0, 0, top, 0, 0, top, 0, 0, base + H, 0], 3));
  line.setAttribute('color', new THREE.Float32BufferAttribute([.85, .86, .87, .85, .86, .87, .77, .27, .17, .77, .27, .17], 3));
  G.add(new THREE.LineSegments(line, new THREE.LineBasicMaterial({ vertexColors: true })));
  // the house round its foot: two floors, its roof a terrace
  cyl(34 * k, 34 * k, 11 * k, 0xe4e1da, 0, base, 0, 24); cyl(26 * k, 30 * k, 5 * k, 0xd2cfc8, 0, base + 11 * k, 0, 24);
});
