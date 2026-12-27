'use strict';
/* A village's mosque as OpenStreetMap outlines it (lm.outline, [[latitude, longitude], ...]): its hall's walls lm.h metres
   tall (8 unless given) of lm.c under a gable of tiles lm.roof, a window or a door of lm.shutters every few metres of its
   longer walls, and a minaret lm.minaret metres tall (26 unless given) and as slim for its height, with its balcony and a
   pointed cap of lm.dome, at lm.minaretAt, [latitude, longitude], or at the hall's corner nearest the route.
   A great one under domes, by its data in metres of its own frame, its front at +z:
     blocks [[x, z, wide, deep, h], ...]   its walls lm.c, the hall first: the great dome stands over its middle on a drum
                              with a ring of windows, within its walls
     domes [[x, z, r], ...]   small domes, each on the roof of the highest block there
     dome { r, up, c }        the great one, r across its foot and `up` high; every roof is of its tiles
     tower [x, z, top]        its minaret: a shaft, a balcony, a lantern of columns under a cap
     house [x, z, wide, deep, h, roof]     a house in its yard, longer than wide, under a gable of `roof` */
const MOSQUE_MINARET_M = 26, MOSQUE_LONG_M = 6, MOSQUE_BAY_M = 2.8, MOSQUE_GLASS = '#5f6b72', MOSQUE_GOLD = '#d9b44a', MOSQUE_PLINTH = '#b7c7b2';
const MOSQUE_DRUM_M = 3.8, MOSQUE_WINDOWS_M = 4.3, MOSQUE_ROWS = [2.2, 6.5], HOUSE_ROWS = [.9, 3.1]; // a window every so many metres of a wall, the rows' sills over the ground
// a dome's outline from its foot, r across and `up` high, fuller a little over its foot than at it
const mosqueDome = (r, up) => [[1, 0], [1.04, .1], [1.05, .2], [1.03, .32], [.98, .44], [.9, .56], [.79, .68], [.65, .79], [.48, .88], [.3, .95], [.12, .99], [0, 1]].map(([a, b]) => [a * r, b * up]);
function greatMosque(k, lm, sink) {
  const low = -sink - .3, wall = lm.c || '#f1ede3', tile = lm.dome.c, blocks = lm.blocks, [hx, hz, hw, , top] = blocks[0], { r, up } = lm.dome;
  const over = ([x, z, w, d], px, pz, m = 0) => Math.abs(px - x) <= w / 2 + m && Math.abs(pz - z) <= d / 2 + m;
  const arch = (w, h, n = 5) => [[-w / 2, 0], [w / 2, 0], ...Array.from({ length: n + 1 }, (_, i) => [w / 2 * Math.cos(Math.PI * i / n), h - w / 2 + w / 2 * Math.sin(Math.PI * i / n)])];
  const pane = (x, y, z, ry, shape, out = .06) => k.slab(shape, 0, MOSQUE_GLASS, x + Math.sin(ry) * out, y, z + Math.cos(ry) * out, ry);
  // a window every few metres of each side of a block, a row to a storey, the upper row arched; none behind another block
  const windows = (own, rows) => [0, 1, 2, 3].forEach(side => {
    const [x, z, w, d, h] = own, ry = side * Math.PI / 2, sx = Math.sin(ry), sz = Math.cos(ry), long = side % 2 ? d : w, out = (side % 2 ? w : d) / 2, n = Math.max(1, Math.round(long / MOSQUE_WINDOWS_M));
    for (let i = 0; i < n; i++) for (const y of rows) {
      const a = ((i + .5) / n - .5) * long, px = x + sx * out + sz * a, pz = z + sz * out - sx * a, tall = rows === MOSQUE_ROWS ? 2 : 1.4;
      if (y + tall + .3 > h || blocks.some(b => b !== own && y < b[4] && over(b, px + sx * .3, pz + sz * .3, .3))) continue;
      pane(px, y, pz, ry, rows === MOSQUE_ROWS && (y > rows[0] || h < rows[1]) ? arch(1.3, tall + .3) : [[-.65, 0], [.65, 0], [.65, tall], [-.65, tall]]);
    }
  });
  // in tiles laid by turns, a lighter and a darker one: LatheGeometry's squares go up from its foot, one strip after another
  const domed = (x, y, z, r, up, seg) => {
    const line = mosqueDome(r, up), rows = line.length - 1, c = k.lathe(line, tile, x, y, z, seg).attributes.color;
    for (let i = 0; i < c.count; i++) { const q = Math.floor(i / 6), f = (Math.floor(q / rows) + q % rows) % 2 ? .92 : 1.06; c.setXYZ(i, c.getX(i) * f, c.getY(i) * f, c.getZ(i) * f); }
  };
  const crescent = (x, y, z, s) => { k.cyl(.05 * s, .07 * s, 1.5 * s, MOSQUE_GOLD, x, y, z, 6); k.ball(.2 * s, MOSQUE_GOLD, x, y + .5 * s, z); k.torus(.36 * s, .08 * s, MOSQUE_GOLD, x, y + 1.85 * s, z, Math.PI * 1.45, 0, 0, Math.PI * .78); };
  blocks.forEach(own => {
    const [x, z, w, d, h] = own;
    k.box(w, h - low, d, wall, x, low, z); k.box(w + .12, .7 - low, d + .12, MOSQUE_PLINTH, x, low, z); k.box(w + .7, .3, d + .7, tile, x, h - .1, z); // its eaves
    windows(own, MOSQUE_ROWS);
  });
  // the great dome's drum: its windows between two skirts of tiles
  const foot = top + MOSQUE_DRUM_M;
  k.lathe([[Math.min(hw / 2, r + 1.1), top + .1], [r + .2, top + 1.2]], tile, hx, 0, hz, 32); k.cyl(r, r, MOSQUE_DRUM_M, wall, hx, top, hz, 32); k.lathe([[r, foot - .9], [r + .5, foot - .7], [r + .5, foot - .4], [r, foot]], tile, hx, 0, hz, 32);
  for (let i = 0; i < 20; i++) { const a = i * Math.PI / 10; pane(hx + Math.sin(a) * r, top + 1.4, hz + Math.cos(a) * r, a, arch(.8, 1.4), .04); }
  domed(hx, foot, hz, r, up, 40); crescent(hx, foot + up - .1, hz, 1.2);
  lm.domes.forEach(([x, z, q]) => { const y = Math.max(...blocks.filter(b => over(b, x, z)).map(b => b[4])); k.cyl(q, q, .4, wall, x, y, z, 16); domed(x, y + .4, z, q, q * 1.05, 16); });
  const [mx, mz, high] = lm.tower, hall = high * .66, lantern = high * .17, cap = hall + 1.9 + lantern; // the balcony's floor, the columns' height, the cap's foot
  k.cyl(1.05, 1.25, hall - low, wall, mx, low, mz, 8); k.cyl(1.75, 1.05, .8, wall, mx, hall - .8, mz, 8); k.cyl(1.75, 1.75, .9, wall, mx, hall, mz, 8);
  for (let i = 0; i < 8; i++) { const a = (i + .5) * Math.PI / 4; k.cyl(.14, .14, lantern, wall, mx + Math.sin(a) * 1.05, hall + .9, mz + Math.cos(a) * 1.05, 6); }
  k.cyl(1.25, 1.25, .7, wall, mx, cap - 1, mz, 8); k.cyl(1.3, 1.55, .3, tile, mx, cap - .3, mz, 8); domed(mx, cap, mz, 1.25, high - cap, 12); crescent(mx, high - .1, mz, .8);
  if (!lm.house) return;
  const [x, z, w, d, h, roof] = lm.house, e = .45, eaves = h - e * .48, ridge = h + w * .24;
  k.slab([[-w / 2, low], [w / 2, low], [w / 2, h], [0, ridge], [-w / 2, h]], d, wall, x, 0, z); windows(lm.house, HOUSE_ROWS);
  k.slab([[-w / 2 - e, eaves], [0, ridge], [w / 2 + e, eaves], [w / 2 + e, eaves + .2], [0, ridge + .2], [-w / 2 - e, eaves + .2]], d + 2 * e, roof, x, 0, z);
}
addObject('mosque', (G, lm, T, { lam, cyl, figure, sink }) => {
  if (lm.blocks) { // its walls are solid: one the sun just grazes threw ripples of shade on itself in the app
    figure(k => greatMosque(k, lm, sink)).traverse(o => { if (o.isMesh) o.material.shadowSide = THREE.BackSide; }); return;
  }
  const at = p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; };
  let ring = lm.outline.map(at);
  if (ring.length > 2 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]) ring.pop();
  let area = 0; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; area += p[0] * q[1] - q[0] * p[1]; });
  if (area > 0) ring = ring.reverse(); // the walls' faces outwards, as js/osm.js draws a building
  const H = lm.h || 8, walls = lm.c || '#f1ede3', c = new THREE.Color(walls), pos = [], col = [], base = -2 - sink;
  const push = (x, y, z) => { pos.push(x, y, z); col.push(c.r, c.g, c.b); };
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length];
    push(p[0], base, p[1]); push(q[0], base, q[1]); push(q[0], H, q[1]);
    push(p[0], base, p[1]); push(q[0], H, q[1]); push(p[0], H, p[1]);
  });
  THREE.ShapeUtils.triangulateShape(ring.map(p => new THREE.Vector2(p[0], p[1])), []).forEach(t => t.slice().reverse().forEach(k => push(ring[k][0], H, ring[k][1])));
  pitchedRoof(ring, Math.abs(area) / 2, H, (p, n) => { c.set(gableWall(n) ? walls : lm.roof); push(...p); });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true })));
  const dome = lam(lm.dome || 0x2f8fa8), gold = lam(0xd9b44a);
  figure(k => ring.forEach((p, i) => { // a bay each few metres of its longer walls: a window, the middle one a door
    const q = ring[(i + 1) % ring.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]), n = L < MOSQUE_LONG_M ? 0 : Math.floor(L / MOSQUE_BAY_M);
    for (let j = 0; j < n; j++) { const f = (j + .5) / n, door = j === n >> 1; k.box(door ? 1.3 : 1, door ? 2.3 : 1.5, .14, lm.shutters, p[0] + (q[0] - p[0]) * f, door ? .05 : 1.1, p[1] + (q[1] - p[1]) * f, -Math.atan2(q[1] - p[1], q[0] - p[0])); }
  }));
  // the minaret where the map has it, or at the hall's corner nearest the route
  const o = sampleAt(T, lm.s, {}), rx = o.x - lm.x, rz = o.z - lm.z;
  const [mx, mz] = lm.minaretAt ? at(lm.minaretAt) : ring.reduce((a, p) => Math.hypot(p[0] - rx, p[1] - rz) < Math.hypot(a[0] - rx, a[1] - rz) ? p : a);
  const M = lm.minaret || MOSQUE_MINARET_M, k = M / MOSQUE_MINARET_M, white = lam(walls);
  cyl(1.4 * k, 1.6 * k, M * .7, white, mx, 0, mz, 12);
  cyl(2.1 * k, 1.5 * k, .9 * k, white, mx, M * .7, mz, 12);
  cyl(1.1 * k, 1.2 * k, M * .18, white, mx, M * .7 + .9 * k, mz, 12);
  cyl(.05, 1.25 * k, M * .12, dome, mx, M * .88 + .9 * k, mz, 12);
  cyl(.06, .06, 1.6 * k, gold, mx, M + .9 * k, mz, 6);
});
