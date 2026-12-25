'use strict';
/* A filling station: its canopy as OpenStreetMap outlines it (lm.outline, [[latitude, longitude], ...]) FUEL_ROOF_M
   over the ground, its edge in the brand's colour lm.c, on pillars over two pump islands; and by the road, at the
   outline's corner nearest the route, its pylon with the name (lm.sign) on both faces. A station with lm.arches is of
   another make, fuelOnArches below. */
const FUEL_ROOF_M = 5.2;
addObject('fuel', (G, lm, T, { lam, box, cyl, sink, land }) => {
  if (lm.arches) { fuelOnArches(G, lm, T, land); return; }
  let ring = lm.outline.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; });
  if (ring.length > 2 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]) ring.pop();
  const brand = lam(lm.c || 0x1f5fa8), white = lam(0xf2f2ef);
  // the roof: the outline lifted, its slab white and its edge the brand's
  const shape = new THREE.Shape(ring.map(p => new THREE.Vector2(p[0], -p[1])));
  const slab = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: .9, bevelEnabled: false }), [white, brand]);
  slab.rotation.x = -Math.PI / 2; slab.position.y = FUEL_ROOF_M; G.add(slab);
  // pillars and pumps along the outline's long axis
  const cx = ring.reduce((a, p) => a + p[0], 0) / ring.length, cz = ring.reduce((a, p) => a + p[1], 0) / ring.length;
  const far = ring.reduce((a, p) => Math.hypot(p[0] - cx, p[1] - cz) > Math.hypot(a[0] - cx, a[1] - cz) ? p : a);
  const ax = far[0] - cx, az = far[1] - cz, al = Math.hypot(ax, az) || 1, ux = ax / al, uz = az / al, turn = Math.atan2(ux, uz);
  [-.45, .45].forEach(k => {
    const x = cx + ux * al * k, z = cz + uz * al * k;
    cyl(.35, .35, FUEL_ROOF_M, white, x, 0, z, 10);
    const island = box(1.2, .25, 5, 0xbfbfbf, x, 0, z); island.rotation.y = turn;
    [-1.3, 1.3].forEach(d => { const pump = box(.7, 1.8, .9, brand, x + ux * d, .25, z + uz * d); pump.rotation.y = turn; });
  });
  // the pylon by the road, the name on both faces
  const o = sampleAt(T, lm.s, {}), rx = o.x - lm.x, rz = o.z - lm.z;
  const [px, pz] = ring.reduce((a, p) => Math.hypot(p[0] - rx, p[1] - rz) < Math.hypot(a[0] - rx, a[1] - rz) ? p : a);
  const tex = canvasTex(512, 1024, (c, w, h) => {
    c.fillStyle = '#' + new THREE.Color(lm.c || 0x1f5fa8).getHexString(); c.fillRect(0, 0, w, h);
    c.fillStyle = '#ffffff'; c.textAlign = 'center'; c.textBaseline = 'middle';
    let size = 120; c.font = '700 ' + size + 'px Golos Text, sans-serif';
    const sign = written(lm.sign);
    while (c.measureText(sign).width > w * .9 && size > 20) { size *= .92; c.font = '700 ' + size + 'px Golos Text, sans-serif'; }
    c.fillText(sign, w / 2, h * .2);
    c.fillStyle = '#f4f4f0'; for (let k = 0; k < 4; k++) c.fillRect(w * .12, h * (.38 + k * .14), w * .76, h * .1);
  });
  const face = new THREE.MeshBasicMaterial({ map: tex });
  const pylon = new THREE.Mesh(new THREE.BoxGeometry(2.2, 6.4 + sink, .5), [brand, brand, brand, brand, face, face]);
  pylon.position.set(px, (6.4 - sink) / 2, pz); G.add(pylon);
  pylon.rotation.y = Math.atan2(o.tx, o.tz); // across the road: a face to the riders coming each way
});
// A long thin wedge of a canopy (lm.outline, four corners, its first side the road's), white, lm.wedge [thick at the
// road's side, thick at the back] through, its back and its last end of the colour lm.end, a line of the brand's lm.c along
// its foot with the name; over lm.arches frames like an upside-down U, white outside and the brand's colour within, a pump
// either side of each. Behind it the shop (lm.shop: outline, its first side the front, h, c its cladding, band the
// strip over its glass); by the road (lm.stele, the place) the prices on a slab lm.tall tall and a white pole bent over the
// road with a plain round plate.
const FUEL_STATION = { white: 0xf0f1ee, grey: 0xb4b8ba, glass: 0x24323b, dark: 0x14301f, pale: 0x9fc9a8, frame: .55, corner: 1.1, pole: 7.2, plate: .72 };
function fuelOnArches(G, lm, T, land) {
  const { at, part } = sightParts(G, lm, T, land), S = FUEL_STATION, roof = planOf(lm.outline.map(at)), { L, W } = roof, y = lm.roof || FUEL_ROOF_M, [thin, thick] = lm.wedge;
  const words = (w, h, tall, ink, back) => new THREE.Mesh(new THREE.PlaneGeometry(w, h), printed(new THREE.MeshBasicMaterial({ map: canvasTex(512, Math.round(512 * h / w), (c, cw, ch) => {
    c.fillStyle = back; c.fillRect(0, 0, cw, ch); c.fillStyle = ink; c.textAlign = 'center'; c.textBaseline = 'middle'; let size = ch * tall; c.font = '600 ' + size + 'px Golos Text, sans-serif';
    size *= Math.min(1, cw * .92 / c.measureText(written(lm.sign)).width); c.font = '600 ' + size + 'px Golos Text, sans-serif'; c.fillText(written(lm.sign), cw / 2, ch / 2);
  }) })));
  const canopy = part('canopy', roof, roof.turn, (k, root) => {
    k.slab([[-W / 2, 0], [W / 2, 0], [W / 2, thick], [-W / 2, thin]], L, S.white, 0, y, 0, Math.PI / 2); // its thin side to the road
    k.slab([[-W / 2, .02], [W / 2, .02], [W / 2, thick + .03], [-W / 2, thin + .03]], .08, lm.end, L / 2 + .03, y, 0, Math.PI / 2); k.box(L + .1, thick, .08, lm.end, 0, y + .02, -W / 2 - .03);
    k.box(L + .06, .14, .1, lm.c, 0, y - .04, W / 2 + .02);
    for (let i = 0; i < lm.arches; i++) {
      const x = L * ((i + .5) / lm.arches - .5), z1 = W / 2 - .7, z0 = -W / 2 + .7, r = S.corner, bend = 1 - Math.SQRT1_2;
      const frame = o => [[z0 + o, -root], [z0 + o, y - r], [z0 + o + (r - o) * bend, y - o - (r - o) * bend], [z0 + r, y - o], [z1 - r, y - o], [z1 - o - (r - o) * bend, y - o - (r - o) * bend], [z1 - o, y - r], [z1 - o, -root]];
      [[.14, S.white, S.frame, .3], [.36, lm.c, S.frame - .06, .16]].forEach(([o, c, wide, d]) => frame(o).reduce((a, b) => { k.bar([x, a[1], a[0]], [x, b[1], b[0]], wide, d, c); return b; }));
      k.box(1.3, .18 + root, 4.6, S.grey, x, -root, 0);
      [-1.4, 1.4].forEach(z => { k.box(.55, 1.75, .95, S.white, x, .18, z); k.box(.6, .45, .8, S.glass, x, 1.25, z); k.box(.62, .16, 1, lm.c, x, 1.93, z); });
    }
  });
  const name = words(4.6, thin + .3, .8, new THREE.Color(lm.c).getStyle(), '#f0f1ee'); name.position.set(L / 2 - 4.5, y + (thin + .3) / 2 + .12, W / 2 + .06); canopy.add(name);
  const shop = planOf(lm.shop.outline.map(at));
  part('shop', shop, shop.turn, (k, root) => {
    const { h, c, band } = lm.shop, l = shop.L, d = shop.W;
    k.box(l, h + root, d, c, 0, -root, 0); k.box(l * .62, h - 1.6, .1, S.glass, 0, .1, d / 2 + .02); for (let x = -l * .31; x <= l * .311; x += l * .62 / 8) k.box(.12, h - 1.5, .16, S.white, x, .1, d / 2 + .06);
    k.box(l - .4, 1, .5, band, 0, h - 1.35, d / 2 + .1); k.box(l + .7, .4, d + .5, lm.c, 0, h - .3, .2); [-1, 1].forEach(s => k.box(.45, h + root, 1.1, lm.c, s * (l / 2 + .12), -root, d / 2)); // the brand's frame round its front
  });
  // the prices: a slab across the road, white over green; beside it, on the road's side, the pole
  const s = at(lm.stele), o = sampleAt(T, routeNearest(T, lm.x + s.x, lm.z + s.z).s, {}), turn = Math.atan2(o.tx, o.tz), side = Math.sign((o.x - lm.x - s.x) * Math.cos(turn) - (o.z - lm.z - s.z) * Math.sin(turn)) || 1;
  const stele = part('stele', s, turn, (k, root) => {
    const h = lm.tall, x = side * 1.05, p = [[x, -root], [x, S.pole - 1.6], [x + side * .25, S.pole - .6], [x + side * .85, S.pole + .3], [x + side * 1.55, S.pole + .75]];
    k.box(1.5, h * .7 + root, .32, S.dark, 0, -root, 0); k.box(1.5, h * .3, .32, S.white, 0, h * .7, 0);
    [-1, 1].forEach(q => { for (let i = 0; i < 6; i++) { k.box(1.2, h * .075, .02, 0x0b1a11, 0, h * (.06 + i * .102), q * .165); k.box(.62, h * .036, .02, S.pale, .2 * q, h * (.08 + i * .102), q * .18); } });
    p.reduce((a, b) => { k.bar([a[0], a[1], 0], [b[0], b[1], 0], .26, .26, S.white); return b; });
    const [px, py] = [x + side * 2, S.pole + .95]; k.cyl(S.plate, S.plate, .16, lm.c, px, py, -.08, 18, Math.PI / 2); k.cyl(S.plate * .72, S.plate * .72, .2, S.white, px, py, -.1, 18, Math.PI / 2);
  });
  [0, Math.PI].forEach(a => { const m = words(1.36, .5, .62, new THREE.Color(lm.c).getStyle(), '#f0f1ee'); m.position.set(0, lm.tall * .87, Math.cos(a) * .17); m.rotation.y = a; stele.add(m); });
}
