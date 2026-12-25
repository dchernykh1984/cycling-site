'use strict';
/* A round sports hall under a low dome. Or one as OpenStreetMap outlines it (lm.outline, [[latitude, longitude], ...]):
   its walls of glass, lm.c, between dark bands, lm.h metres to its eaves and leaning out lm.lean metres to there, and a
   smooth roof, lm.roof its colour, that rises lm.rise metres more to each of lm.domes, a place a hall. */
const ARENA_BAND = '#2b3644', ARENA_EAVE_M = 1; // its bands' colour; how far the roof's edge stands out over the walls
addObject('arena', (G, lm, T, { lam, cyl, sink }) => {
  if (lm.outline) { arenaByOutline(G, lm, T, sink); return; }
  cyl(38, 38, 16, 0xd8d4c8, 0, -1, 0, 32); cyl(38.6, 38.6, 4, 0x3a4550, 0, 9, 0, 32);
  const d = new THREE.Mesh(new THREE.SphereGeometry(38, 32, 10, 0, Math.PI * 2, 0, Math.PI / 2), lam(0xbfc4c8)); d.scale.y = .22; d.position.y = 15; G.add(d);
});
function arenaByOutline(G, lm, T, sink) {
  const here = p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; }, domes = lm.domes.map(here);
  let o = lm.outline.map(here); if (Math.hypot(o[0][0] - o[o.length - 1][0], o[0][1] - o[o.length - 1][1]) < 1e-3) o.pop();
  if (o.reduce((s, p, i) => { const q = o[(i + 1) % o.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0) > 0) o = o.reverse(); // the way round that turns its faces outwards
  const n = o.length, out = o.map((p, i) => { const a = o[(i + n - 1) % n], b = o[(i + 1) % n], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [-(b[1] - a[1]) / l, (b[0] - a[0]) / l]; });
  const over = o.map(p => domes.reduce((a, b) => Math.hypot(b[0] - p[0], b[1] - p[1]) < Math.hypot(a[0] - p[0], a[1] - p[1]) ? b : a)); // the dome each corner is nearest to
  const { h, lean, rise } = lm, wall = (y, m = 0) => o.map((p, i) => [p[0] + out[i][0] * (lean * Math.max(0, y / h) + m), y, p[1] + out[i][1] * (lean * Math.max(0, y / h) + m)]);
  const roof = f => wall(h, ARENA_EAVE_M).map(([x, , z], i) => [x + (over[i][0] - x) * f, h + rise * Math.sin(f * Math.PI / 2), z + (over[i][1] - z) * f]);
  const rows = [[wall(-2 - sink)], [wall(h * .3), lm.c], [wall(h * .37), ARENA_BAND], [wall(h * .64), lm.c], [wall(h * .71), ARENA_BAND], [wall(h - 1), lm.c], [wall(h - 1, ARENA_EAVE_M), lm.roof], ...[0, .25, .55, 1].map(f => [roof(f), lm.roof])];
  const P = [], C = [], c = new THREE.Color();
  rows.slice(1).forEach(([top, colour], r) => { const foot = rows[r][0]; c.set(colour); for (let i = 0; i < n; i++) { const j = (i + 1) % n; [foot[i], foot[j], top[j], foot[i], top[j], top[i]].forEach(p => { P.push(...p); C.push(c.r, c.g, c.b); }); } });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true })));
}
