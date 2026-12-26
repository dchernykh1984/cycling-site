'use strict';
/* A restaurant on two floors by the road, laid from its data. Its plan is lm.outline, [[latitude, longitude], ...], walked with
   the house on the left, the road's lm.front sides first. The ground floor is a blank wall lm.h metres high of the colour
   lm.c, with piers along its side lm.piers, a lamp between two, and the name on the side lm.letters names ({ text, side, at: its middle,
   metres along it, w: metres long, c: its ink }) under a row of peaks. Over it a floor of glass (lm.floor: h, c its frames'
   colour, glass, curtain, roof) stands lm.floor.back metres in from the road behind a railed balcony, under a flat roof with
   a deep edge and round lamps beneath it. lm.wing ({ outline, h }): a lower one on the ground, all glass, under a roof alike.
   lm.walls, its yard's: [{ pts, h, gates: [[from, to], ...] }], a gate of bars from so many metres along it to so many;
   lm.umbrellas, their places. It all stands level with the road, on ground laid level under it (a pad). */
const RESTAURANT = { slab: .22, edge: .9, over: .4, rails: 6, rail: 1.05, bay: 2.6, pier: 1.3, wall: .25, white: 0xf1efe8, bars: .24 };
const restaurantLevel = (lm, T) => sampleAt(T, routeNearest(T, lm.x, lm.z).s, {}).y - .05;
// a ring's sides: where each begins, its length, its way (ux, uz), the way out of the house (nx, nz) and the turn that lays a box along it, its +z out
function planSides(ring) {
  return ring.map((a, i) => {
    const b = ring[(i + 1) % ring.length], L = Math.hypot(b.x - a.x, b.z - a.z), ux = (b.x - a.x) / L, uz = (b.z - a.z) / L;
    return { a, L, ux, uz, nx: -uz, nz: ux, turn: Math.atan2(-uz, ux), on: (u, out) => [a.x + ux * u - uz * out, a.z + uz * u + ux * out] };
  });
}
// the ring with each of its sides moved out by by(its number) metres, in where that is below nought
function planMoved(sides, by) {
  return sides.map((s, i) => {
    const j = (i + sides.length - 1) % sides.length, r = sides[j], [rx, rz] = r.on(0, by(j)), [sx, sz] = s.on(0, by(i)), across = r.ux * s.uz - r.uz * s.ux;
    const t = Math.abs(across) < .05 ? 0 : ((sx - rx) * s.uz - (sz - rz) * s.ux) / across;
    return Math.abs(across) < .05 ? { x: sx, z: sz } : { x: rx + r.ux * t, z: rz + r.uz * t };
  });
}
addObject('restaurant', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), R = RESTAURANT, F = lm.floor, foot = { x: 0, y: restaurantLevel(lm, T), z: 0 };
  const sides = planSides(lm.outline.map(at)), front = i => i < lm.front, top = lm.h + R.slab;
  // a ring as a slab from one height to another
  const prism = (k, ring, low, high, c) => k.slab(ring.map(p => [p.x, p.z]), high - low, c, 0, (low + high) / 2, 0, 0, Math.PI / 2);
  // walls of glass from the floor up, a frame, two leaves and a curtain to a bay
  const glazed = (k, ring, y, h) => {
    prism(k, ring, y, y + h, F.c);
    planSides(ring).forEach(s => { const n = Math.max(1, Math.round(s.L / R.bay)), w = s.L / n; for (let i = 0; i < n; i++) [[.5, w - .3, F.glass, .03], [.5, .07, F.c, .06], [.2, w * .16, F.curtain, .05]].forEach(([f, wide, c, out]) => { const [x, z] = s.on(w * (i + f), out); k.box(wide, h - .35, .04, c, x, y + .1, z, s.turn); }); });
  };
  const roof = (k, ring, y, edge) => { prism(k, ring, y, y + edge, F.roof); prism(k, planMoved(planSides(ring), () => -.12), y - .06, y, F.under); };
  const house = part('restaurant', foot, 0, (k, root) => {
    prism(k, sides.map(s => s.a), -root, lm.h, lm.c); prism(k, planMoved(sides, () => .08), lm.h, top, F.c);
    const p = sides[lm.piers], n = Math.round(p.L / R.pier);
    for (let i = 0; i <= n; i++) { const [x, z] = p.on(clamp(p.L * i / n, .2, p.L - .2), .03); k.box(.36, lm.h + root, .3, lm.c, x, -root, z, p.turn); if (i < n && i % 2) { const [u, v] = p.on(p.L * (i + .5) / n, .06); k.box(.14, .22, .12, F.c, u, lm.h - .75, v, p.turn); } }
    glazed(k, planMoved(sides, i => front(i) ? -F.back : -.15), top, F.h);
    sides.filter((s, i) => front(i)).forEach(s => { // the balcony: its rails, its posts, the lamps over it
      for (let i = 1; i <= R.rails; i++) { const [x, z] = s.on(s.L / 2, -.05); k.box(s.L, .05, .05, F.c, x, top + R.rail * i / R.rails - .05, z, s.turn); }
      const m = Math.max(1, Math.round(s.L / 3.4)); for (let i = 0; i <= m; i++) { const [x, z] = s.on(clamp(s.L * i / m, .08, s.L - .08), -.08); k.box(.16, F.h, .16, F.c, x, top, z, s.turn); }
      k.glow(() => { for (let i = 0; i < m; i++) { const [x, z] = s.on(s.L * (i + .5) / m, -F.back * .55); k.cyl(.48, .48, .05, R.white, x, top + F.h - .12, z, 14); } });
    });
    roof(k, planMoved(sides, () => R.over), top + F.h, R.edge);
  });
  if (lm.wing) part('restaurant', foot, 0, (k, root) => {
    const ring = lm.wing.outline.map(at), own = planSides(ring), y = lm.wing.h; prism(k, planMoved(own, () => -.5), -root, .1, F.c); glazed(k, planMoved(own, () => -.5), 0, y);
    own.forEach(s => { const [x, z] = s.on(.1, -.1); k.box(.16, y + root, .16, F.c, x, -root, z, s.turn); }); roof(k, planMoved(own, () => R.over), y, R.edge * .75);
  });
  (lm.walls || []).forEach(({ pts, h, gates = [] }) => part('yard', foot, 0, (k, root) => pts.map(at).reduce((a, b) => {
    const [s] = planSides([a, b]), stops = [0, ...gates.flat(), s.L];
    for (let i = 0; i + 1 < stops.length; i++) {
      const w = stops[i + 1] - stops[i], mid = stops[i] + w / 2, [x, z] = s.on(mid, 0); if (w < .05) continue;
      if (i % 2) for (let y = .12; y < h - .05; y += R.bars) k.box(w, .1, .05, F.c, x, y, z, s.turn); // a gate
      else { k.box(w, h + root, R.wall, lm.c, x, -root, z, s.turn); k.box(w + .06, .1, R.wall + .1, F.c, x, h, z, s.turn); }
    }
    return b;
  })));
  if (lm.umbrellas) part('yard', foot, 0, k => lm.umbrellas.map(at).forEach(p => { k.cyl(.04, .04, 2.6, F.c, p.x, 0, p.z, 6); k.cone(1.9, .55, R.white, p.x, 2.35, p.z, 4); }));
  // the name, dark on the wall, a row of peaks over it
  const { text, side, at: along, w, c } = lm.letters, s = sides[side], h = w * .6, face = canvasTex(512, 307, (x, cw, ch) => {
    x.fillStyle = c; x.textAlign = 'center'; x.textBaseline = 'alphabetic'; let size = ch * .62; const type = () => { x.font = '800 ' + size + 'px Golos Text, sans-serif'; }; type();
    size *= Math.min(1, cw * .96 / x.measureText(written(text)).width); type(); x.fillText(written(text), cw / 2, ch * .94);
    x.beginPath(); [[.3, .42], [.4, .22], [.44, .28], [.52, .06], [.6, .25], [.64, .2], [.72, .42], [.62, .36], [.52, .42], [.42, .36]].forEach(([u, v], i) => x[i ? 'lineTo' : 'moveTo'](cw * u, ch * v)); x.closePath(); x.fill();
  });
  const name = new THREE.Mesh(new THREE.PlaneGeometry(w, h), printed(new THREE.MeshBasicMaterial({ map: face, alphaTest: .4 }))), [x, z] = s.on(along, .04);
  name.position.set(x, lm.h * .52, z); name.rotation.y = s.turn; house.add(name);
}, (lm, T) => ({ ring: lm.ground.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), y: restaurantLevel(lm, T) - .1, margin: 1 }));
